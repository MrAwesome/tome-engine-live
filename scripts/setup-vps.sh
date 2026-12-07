#!/usr/bin/env bash
# One-time provisioning for the private-interface VPS deployment.
#
# Copies the repository to VPS_DIR, uploads/extracts the ToME source tree when
# missing, generates the backend doll images, opens the two ports to the
# WireGuard subnet, and starts the Docker Compose stack.
set -euo pipefail

# shellcheck source=scripts/vps-env.sh
. "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/vps-env.sh"

FORCE_TOME=0
SKIP_TOME=0
SKIP_IMAGES=0
SKIP_FIREWALL=0
NO_START=0
DRY_RUN=0

usage() {
    cat <<'EOF'
Usage: scripts/setup-vps.sh [options]

Provision /srv/tome-live on the configured VPS and start the Compose stack.

Options:
  --force-tome       Re-upload and re-extract the ToME tarball
  --skip-tome        Require an existing ToME tree; do not upload one
  --skip-images      Do not generate backend doll images
  --skip-firewall    Do not add UFW rules for the two ports
  --no-start         Sync files but do not build/start containers
  -n, --dry-run      Show the rsync changes without copying or starting
  -h, --help         Show this help

Environment comes from .env (see .env.example). TOME_TARBALL defaults to
~/te4-plus-dlc.tar.zstd. The tarball is removed from the VPS after extraction
unless KEEP_TARBALL=1.
EOF
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --force-tome) FORCE_TOME=1; shift ;;
        --skip-tome) SKIP_TOME=1; shift ;;
        --skip-images) SKIP_IMAGES=1; shift ;;
        --skip-firewall) SKIP_FIREWALL=1; shift ;;
        --no-start) NO_START=1; shift ;;
        -n|--dry-run) DRY_RUN=1; shift ;;
        -h|--help) usage; exit 0 ;;
        *) echo "unknown option: $1" >&2; usage >&2; exit 2 ;;
    esac
done

if (( FORCE_TOME && SKIP_TOME )); then
    echo "--force-tome and --skip-tome cannot be combined" >&2
    exit 2
fi

echo "Target: $SSH_TARGET:$VPS_DIR (bind $BIND_ADDR)"
if ! vps_ssh true; then
    echo "Cannot SSH to $SSH_TARGET" >&2
    exit 1
fi

echo "Checking VPS prerequisites ..."
vps_ssh bash -s <<'EOF'
set -euo pipefail
if ! command -v docker >/dev/null 2>&1; then
    echo "Docker is not installed on the VPS" >&2
    exit 1
fi
if ! docker compose version >/dev/null 2>&1; then
    echo "Installing Docker Compose v2 ..."
    sudo apt-get update
    sudo apt-get install -y docker-compose-v2
fi
if ! command -v zstd >/dev/null 2>&1; then
    echo "Installing zstd ..."
    sudo apt-get update
    sudo apt-get install -y zstd
fi
if ! command -v curl >/dev/null 2>&1; then
    sudo apt-get update
    sudo apt-get install -y curl
fi
if ! docker info >/dev/null 2>&1; then
    echo "User cannot use Docker; add the account to the docker group and reconnect" >&2
    exit 1
fi
mkdir -p "$HOME"
EOF

vps_ssh "mkdir -p $(printf '%q' "$VPS_DIR")"

tome_exists() {
    vps_ssh "test -f $(printf '%q' "$VPS_DIR/t-engine4/game/modules/tome/init.lua")"
}

if (( FORCE_TOME )) || ! tome_exists; then
    if (( SKIP_TOME )); then
        echo "ToME tree missing on the VPS and --skip-tome was given" >&2
        exit 1
    fi
    if [[ ! -f "$TOME_TARBALL" ]]; then
        echo "ToME tarball not found: $TOME_TARBALL" >&2
        echo "Set TOME_TARBALL in .env or use --skip-tome." >&2
        exit 1
    fi
    if (( DRY_RUN )); then
        echo "Would upload $TOME_TARBALL to $SSH_TARGET:$VPS_DIR/te4-plus-dlc.tar.zstd"
    else
        echo "Uploading ToME source tarball (this can take a while) ..."
        vps_rsync --partial --progress "$TOME_TARBALL" \
            "$SSH_TARGET:$VPS_DIR/te4-plus-dlc.tar.zstd"
        echo "Extracting ToME source tree ..."
        vps_ssh bash -s <<EOF
set -euo pipefail
mkdir -p $(printf '%q' "$VPS_DIR/t-engine4")
tar --zstd -xf $(printf '%q' "$VPS_DIR/te4-plus-dlc.tar.zstd") \
    -C $(printf '%q' "$VPS_DIR/t-engine4")
test -f $(printf '%q' "$VPS_DIR/t-engine4/game/modules/tome/init.lua")
EOF
        if [[ "${KEEP_TARBALL:-0}" != "1" ]]; then
            vps_ssh "rm -f $(printf '%q' "$VPS_DIR/te4-plus-dlc.tar.zstd")"
        fi
    fi
fi

echo "Syncing repository ..."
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
vps_rsync "${rsync_args[@]}" "$REPO_ROOT/" "$SSH_TARGET:$VPS_DIR/"

if (( DRY_RUN )); then
    echo "Dry run complete; no changes made."
    exit 0
fi

vps_rsync "$ENV_FILE" "$SSH_TARGET:$VPS_DIR/.env"
vps_ssh "chmod 600 $(printf '%q' "$VPS_DIR/.env")"

if (( SKIP_IMAGES == 0 )); then
    if vps_ssh "test -f $(printf '%q' "$VPS_DIR/backend/.runtime/images/gfx-tome/shockbolt/player/human_male/base_01.png")"; then
        echo "Doll images already present."
    else
        echo "Generating backend doll images ..."
        vps_ssh "cd $(printf '%q' "$VPS_DIR") && TOME_ROOT=$(printf '%q' "$TOME_ROOT") python3 scripts/sync-images.py --player-only --tome-root $(printf '%q' "$TOME_ROOT") --dest backend/.runtime/images"
    fi
fi

if (( SKIP_FIREWALL == 0 )); then
    echo "Allowing $FRONTEND_PORT/$BACKEND_PORT from $ALLOW_CIDR ..."
    vps_ssh bash -s <<EOF || true
set -euo pipefail
if sudo -n ufw status 2>/dev/null | grep -q '^Status: active'; then
    sudo -n ufw allow from $(printf '%q' "$ALLOW_CIDR") to any port $(printf '%q' "$FRONTEND_PORT") proto tcp >/dev/null
    sudo -n ufw allow from $(printf '%q' "$ALLOW_CIDR") to any port $(printf '%q' "$BACKEND_PORT") proto tcp >/dev/null
else
    echo "UFW is not active; ports are still bound to $(printf '%q' "$BIND_ADDR")."
fi
EOF
fi

if (( NO_START )); then
    echo "Initial sync complete; --no-start left containers untouched."
    exit 0
fi

echo "Building and starting containers ..."
vps_compose "up -d --build --remove-orphans"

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

echo "Frontend: http://$BIND_ADDR:$FRONTEND_PORT/"
echo "Backend:  http://$BIND_ADDR:$BACKEND_PORT/health"
