#!/usr/bin/env bash
# Shared configuration for scripts/setup-vps.sh and scripts/sync-vps.sh.
# Source this file; do not execute it.
set -euo pipefail

REPO_ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
ENV_FILE=${ENV_FILE:-$REPO_ROOT/.env}

if [[ ! -f "$ENV_FILE" ]]; then
    echo "Missing $ENV_FILE; copy .env.example to .env and edit it." >&2
    exit 1
fi

set -a
# shellcheck disable=SC1090
. "$ENV_FILE"
set +a

: "${VPS_HOST:?VPS_HOST is required}"
: "${VPS_SSH_USER:?VPS_SSH_USER is required}"
: "${VPS_SSH_PORT:=22}"
: "${VPS_DIR:?VPS_DIR is required}"
: "${BIND_ADDR:?BIND_ADDR is required}"
: "${ALLOW_CIDR:=10.9.0.0/24}"
: "${FRONTEND_PORT:?FRONTEND_PORT is required}"
: "${BACKEND_PORT:?BACKEND_PORT is required}"
: "${VITE_BASE_PATH:=/}"
: "${VITE_API_BASE:=http://$BIND_ADDR:$BACKEND_PORT}"
: "${VITE_IMAGE_BASE:=http://$BIND_ADDR:$BACKEND_PORT}"
: "${TOME_ROOT:=$VPS_DIR/t-engine4}"
: "${TOME_VERSION:=1.7.6}"
: "${TOME_WORKERS:=1}"
: "${TOME_TARBALL:=$HOME/te4-plus-dlc.tar.zstd}"

case "$VPS_DIR" in
    /*) ;;
    *) echo "VPS_DIR must be an absolute path: $VPS_DIR" >&2; exit 1 ;;
esac
for value in "$VPS_HOST" "$VPS_SSH_USER" "$VPS_DIR" "$BIND_ADDR"; do
    if [[ "$value" == *[[:space:]]* ]]; then
        echo "Refusing whitespace in deployment setting: $value" >&2
        exit 1
    fi
done
for port in "$VPS_SSH_PORT" "$FRONTEND_PORT" "$BACKEND_PORT"; do
    if [[ ! "$port" =~ ^[0-9]+$ ]]; then
        echo "Invalid port: $port" >&2
        exit 1
    fi
done

SSH_TARGET="$VPS_SSH_USER@$VPS_HOST"
SSH_OPTS=(-p "$VPS_SSH_PORT")
RSYNC_SSH="ssh -p $VPS_SSH_PORT"

vps_ssh() {
    ssh "${SSH_OPTS[@]}" "$SSH_TARGET" "$@"
}

vps_rsync() {
    rsync -e "$RSYNC_SSH" "$@"
}

vps_compose() {
    vps_ssh "cd $(printf '%q' "$VPS_DIR") && docker compose --env-file .env -p tome-live $*"
}

vps_wait_http() {
    local url=$1
    local timeout=${2:-240}
    local deadline=$((SECONDS + timeout))
    while (( SECONDS < deadline )); do
        if vps_ssh "curl -fsS --max-time 4 $(printf '%q' "$url") >/dev/null"; then
            return 0
        fi
        sleep 3
    done
    return 1
}
