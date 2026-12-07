#!/usr/bin/env bash
# Mirror this checkout to the VPS deployment, rebuild the images, and restart
# the Compose stack. ToME sources and doll images are provisioned separately by
# scripts/setup-vps.sh and are intentionally left untouched.
set -euo pipefail

# shellcheck source=scripts/vps-env.sh
. "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/vps-env.sh"

DO_BUILD=1
DO_RESTART=1
DRY_RUN=0

usage() {
    cat <<'EOF'
Usage: scripts/sync-vps.sh [options]

Copy the working tree (including uncommitted and untracked source files) to the
VPS, update .env, rebuild images, and restart the stack.

Options:
      --no-build     Skip rebuilding the Docker images
      --no-restart   Skip starting/recreating containers
  -n, --dry-run      Show rsync changes without copying or restarting
  -h, --help         Show this help

The deployment constants come from .env (see .env.example).
EOF
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --no-build) DO_BUILD=0; shift ;;
        --no-restart) DO_RESTART=0; shift ;;
        -n|--dry-run) DRY_RUN=1; shift ;;
        -h|--help) usage; exit 0 ;;
        *) echo "unknown option: $1" >&2; usage >&2; exit 2 ;;
    esac
done

if ! vps_ssh true; then
    echo "Cannot SSH to $SSH_TARGET" >&2
    exit 1
fi

rsync_args=(
    -a --delete
    -e "$RSYNC_SSH"
    --exclude='.git/'
    --exclude='.env'
    --exclude='t-engine4/'
    --exclude='*.tar.zstd'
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
if (( DRY_RUN )); then
    rsync_args+=(--dry-run --itemize-changes)
fi

echo "Syncing $REPO_ROOT -> $SSH_TARGET:$VPS_DIR ..."
vps_rsync "${rsync_args[@]}" "$REPO_ROOT/" "$SSH_TARGET:$VPS_DIR/"

if (( DRY_RUN )); then
    echo "Dry run complete; no changes made."
    exit 0
fi

vps_rsync "$ENV_FILE" "$SSH_TARGET:$VPS_DIR/.env"
vps_ssh "chmod 600 $(printf '%q' "$VPS_DIR/.env")"

if (( DO_BUILD )); then
    if (( DO_RESTART )); then
        echo "Building images and restarting containers ..."
        vps_compose "up -d --build --remove-orphans"
    else
        echo "Building images ..."
        vps_compose "build"
    fi
elif (( DO_RESTART )); then
    echo "Restarting containers without rebuilding ..."
    vps_compose "up -d --no-build --remove-orphans"
fi

if (( DO_RESTART )); then
    echo "Waiting for backend ..."
    if ! vps_wait_http "http://$BIND_ADDR:$BACKEND_PORT/health" 240; then
        echo "Backend did not become healthy; inspect: ssh $SSH_TARGET 'docker logs tome-live-backend'" >&2
        exit 1
    fi
    echo "Waiting for frontend ..."
    if ! vps_wait_http "http://$BIND_ADDR:$FRONTEND_PORT/healthz" 60; then
        echo "Frontend did not become healthy; inspect: ssh $SSH_TARGET 'docker logs tome-live-frontend'" >&2
        exit 1
    fi
fi

echo "Frontend: http://$BIND_ADDR:$FRONTEND_PORT/"
echo "Backend:  http://$BIND_ADDR:$BACKEND_PORT/health"
