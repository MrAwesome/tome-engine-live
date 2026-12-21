#!/usr/bin/env bash
# Mirror this checkout's working tree into a Codespace, then rebuild the
# frontend and restart the API so the Codespace site matches local changes.
#
# Source-only files are copied. Ignored/generated paths (node_modules, dist,
# .runtime, test output, and the legacy frontend/public/images/gfx-* dump) are
# left alone; the frontend build is run in the Codespace after syncing.
set -euo pipefail

LOCAL_ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)

origin_url=$(git -C "$LOCAL_ROOT" remote get-url origin)
REPO=${REPO:-$(printf '%s\n' "$origin_url" \
    | sed -E 's#^git@github.com:##; s#^https://github.com/##; s#\.git$##')}
CODESPACE=${CODESPACE:-}
REMOTE_DIR=${REMOTE_DIR:-/workspaces/$(basename "$LOCAL_ROOT")}
DO_BUILD=1
DO_RESTART=1
DRY_RUN=0

usage() {
    cat <<'EOF'
Usage: scripts/sync-codespace.sh [options]

Copy this working tree (including uncommitted and untracked source files) to a
Codespace, then optionally rebuild the frontend and restart the backend.

Options:
  -c, --codespace NAME  Codespace name (default: first one for REPO)
      --remote-dir PATH Remote checkout path (default: /workspaces/<dirname>)
      --no-build        Skip `npm ci && npm run build`
      --no-restart      Skip restarting backend/server.py
  -n, --dry-run         Show rsync changes without copying or rebuilding
      --help            Show this help

Environment:
  REPO       GitHub repo (default: origin remote)
  CODESPACE  Same as --codespace
  REMOTE_DIR Same as --remote-dir
EOF
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        -c|--codespace)
            CODESPACE=$2
            shift 2
            ;;
        --remote-dir)
            REMOTE_DIR=$2
            shift 2
            ;;
        --no-build)
            DO_BUILD=0
            shift
            ;;
        --no-restart)
            DO_RESTART=0
            shift
            ;;
        -n|--dry-run)
            DRY_RUN=1
            shift
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        *)
            echo "unknown option: $1" >&2
            usage >&2
            exit 2
            ;;
    esac
done

if [[ -z "$REPO" || "$REPO" == "$origin_url" ]]; then
    echo "Could not derive GitHub repo from origin; set REPO=owner/name" >&2
    exit 1
fi

if [[ -z "$CODESPACE" ]]; then
    CODESPACE=$(gh codespace list --json name,repository \
        --jq "[.[] | select(.repository == \"$REPO\") | .name][0] // \"\"")
fi
if [[ -z "$CODESPACE" ]]; then
    echo "No Codespace found for $REPO; run scripts/init-codespace.sh first" >&2
    exit 1
fi

state=$(gh codespace list --json name,state \
    --jq ".[] | select(.name == \"$CODESPACE\") | .state")
if [[ "$state" == "Shutdown" || "$state" == "Stopped" ]]; then
    echo "Starting $CODESPACE ..."
    gh api --method POST "/user/codespaces/$CODESPACE/start" >/dev/null
fi

ssh_config=$(mktemp)
trap 'rm -f "$ssh_config"' EXIT
gh codespace ssh -c "$CODESPACE" --config >"$ssh_config"
ssh_host=$(awk '/^Host /{print $2; exit}' "$ssh_config")
if [[ -z "$ssh_host" ]]; then
    echo "Could not read SSH host for $CODESPACE" >&2
    exit 1
fi

rsync_args=(
    -a --no-owner --no-group --delete
    -e "ssh -F $ssh_config"
    --exclude='.git/'
    --exclude='frontend/node_modules/'
    --exclude='frontend/dist/'
    --exclude='frontend/coverage/'
    --exclude='frontend/playwright-report/'
    --exclude='frontend/test-results/'
    --exclude='backend/.runtime/'
    --exclude='__pycache__/'
    --exclude='*.pyc'
    --exclude='frontend/public/images/gfx-*'
)
if [[ "$DRY_RUN" -eq 1 ]]; then
    rsync_args+=(--dry-run --itemize-changes)
fi

echo "Syncing $LOCAL_ROOT -> $CODESPACE:$REMOTE_DIR ..."
rsync "${rsync_args[@]}" "$LOCAL_ROOT/" "$ssh_host:$REMOTE_DIR/"

if [[ "$DRY_RUN" -eq 1 ]]; then
    echo "Dry run complete; no changes made."
    exit 0
fi

# Old Codespaces may still have the legacy prebuild doll dump. New builds
# refuse to run while it exists, so remove only that generated tree.
gh codespace ssh -c "$CODESPACE" -- bash -eu <<EOF
cd "$REMOTE_DIR"
rm -rf frontend/public/images/gfx-*
EOF

if [[ "$DO_BUILD" -eq 1 ]]; then
    echo "Building frontend in $CODESPACE ..."
    gh codespace ssh -c "$CODESPACE" -- bash -eu <<EOF
cd "$REMOTE_DIR/frontend"
if [ -f package-lock.json ]; then
    npm ci
else
    npm install
fi
npm run build
EOF
fi

if [[ "$DO_RESTART" -eq 1 ]]; then
    echo "Restarting backend in $CODESPACE ..."
    gh codespace ssh -c "$CODESPACE" -- bash -eu <<EOF
cd "$REMOTE_DIR"
if [ ! -f backend/.runtime/images/gfx-tome/shockbolt/player/human_male/base_01.png ]; then
    echo "Generating backend doll images (avatars would 404 without them) ..."
    python3 scripts/sync-images.py --player-only --dest backend/.runtime/images
fi
cd backend
pkill -f '[p]ython3 server.py' || true
sleep 1
setsid nohup ./start.sh >/tmp/tome-engine.log 2>&1 </dev/null &
for _ in \$(seq 1 30); do
    if curl -fsS http://127.0.0.1:8000/health >/dev/null 2>&1; then
        echo "backend is healthy"
        exit 0
    fi
    sleep 2
done
echo "backend did not become healthy; see /tmp/tome-engine.log" >&2
exit 1
EOF
fi

echo "Done: https://$CODESPACE-8000.app.github.dev/"
