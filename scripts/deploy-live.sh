#!/usr/bin/env bash
# Default live deploy: Fly backend/same-origin app + GitHub Pages frontend.
#
# The Fly image is the existing self-contained base image with the working-tree
# backend and a freshly built frontend appended as one layer. This needs only
# flyctl and crane, not a local Docker daemon.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
FLY_APP="${FLY_APP:-tome-live}"
FLY_IMAGE="${FLY_IMAGE:-registry.fly.io/$FLY_APP:latest}"
FLY_PREV_IMAGE="${FLY_PREV_IMAGE:-registry.fly.io/$FLY_APP:previous}"
FLY_ORG="${FLY_ORG:-personal}"
API_ORIGIN="${API_ORIGIN:-https://$FLY_APP.fly.dev}"
API_ORIGIN="${API_ORIGIN%/}"
PAGES_REPO="${PAGES_REPO:-$HOME/mrawesome.github.io}"
PAGES_SUBDIR="${PAGES_SUBDIR:-tome-live}"
DEPLOY_FLY=1
DEPLOY_PAGES=1
STAGE_DIR=""

cleanup() {
    if [[ -n "$STAGE_DIR" ]]; then
        rm -rf "$STAGE_DIR"
    fi
}
trap cleanup EXIT

usage() {
    cat <<'EOF'
Usage: scripts/deploy-live.sh [options]

Deploy the working tree to the live test:
  1. build the same-origin frontend and deploy the Fly app;
  2. build the Pages frontend, commit it, and push the Pages repo;
  3. rebuild frontend/dist for same-origin local use.

Options:
      --no-fly       Skip the Fly deploy
      --no-pages     Skip the GitHub Pages deploy
  -h, --help         Show this help

Environment:
  FLY_APP           Fly app name (default: tome-live)
  FLY_IMAGE         Fly image tag (default: registry.fly.io/<app>:latest)
  FLY_PREV_IMAGE    Rollback tag (default: registry.fly.io/<app>:previous)
  FLY_ORG           Organization for app creation (default: personal)
  API_ORIGIN        Public backend origin (default: https://<app>.fly.dev)
  PAGES_REPO        Local Pages checkout (default: ~/mrawesome.github.io)
  PAGES_SUBDIR      Pages subdirectory (default: tome-live)
  FLYCTL            flyctl binary (default: flyctl or ~/.fly/bin/flyctl)
  CRANE             crane binary (default: cached download)
EOF
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --no-fly) DEPLOY_FLY=0; shift ;;
        --no-pages) DEPLOY_PAGES=0; shift ;;
        -h|--help) usage; exit 0 ;;
        *) echo "unknown option: $1" >&2; usage >&2; exit 2 ;;
    esac
done

if [[ -z "${FLYCTL:-}" ]]; then
    if command -v flyctl >/dev/null 2>&1; then
        FLYCTL="$(command -v flyctl)"
    elif [[ -x "$HOME/.fly/bin/flyctl" ]]; then
        FLYCTL="$HOME/.fly/bin/flyctl"
    else
        echo "flyctl not found; install flyctl or set FLYCTL" >&2
        exit 1
    fi
fi

build_fly_frontend() {
    (
        cd "$REPO_ROOT/frontend"
        VITE_BASE_PATH=/ \
        VITE_API_BASE='' \
        VITE_IMAGE_BASE='' \
        npm run build
    )
}

deploy_fly() {
    local crane stage digest
    crane="$("$REPO_ROOT/scripts/ensure-crane.sh")"

    if ! "$FLYCTL" status --app "$FLY_APP" >/dev/null 2>&1; then
        "$FLYCTL" apps create "$FLY_APP" --org "$FLY_ORG" --yes
    fi

    "$FLYCTL" auth docker >/dev/null

    STAGE_DIR="$(mktemp -d)"
    stage="$STAGE_DIR"

    mkdir -p "$stage/app/backend" "$stage/app/frontend"
    rsync -a \
        --exclude='.runtime/' \
        --exclude='__pycache__/' \
        --exclude='*.pyc' \
        --exclude='.pytest_cache/' \
        "$REPO_ROOT/backend/" "$stage/app/backend/"
    cp -a "$REPO_ROOT/frontend/dist" "$stage/app/frontend/dist"

    tar --owner=10001 --group=10001 --numeric-owner \
        -C "$stage" -cf "$stage/layer.tar" app

    if "$crane" digest "$FLY_IMAGE" >/dev/null 2>&1; then
        "$crane" tag "$FLY_IMAGE" previous >/dev/null
    fi

    echo "Appending working-tree backend and frontend to $FLY_IMAGE ..."
    if ! "$crane" append -b "$FLY_IMAGE" -f "$stage/layer.tar" \
        -t "$FLY_IMAGE" >/dev/null 2>"$stage/crane.log"; then
        cat "$stage/crane.log" >&2
        return 1
    fi

    digest="$("$crane" digest "$FLY_IMAGE")"
    echo "Deploying $FLY_IMAGE@$digest ..."
    "$FLYCTL" deploy "$REPO_ROOT" \
        --app "$FLY_APP" \
        --image "$FLY_IMAGE@$digest" \
        --ha=false \
        --yes

    for _ in $(seq 1 90); do
        if curl -fsS --max-time 5 "$API_ORIGIN/health" >/dev/null 2>&1; then
            echo "Fly healthy: $API_ORIGIN/health"
            return 0
        fi
        sleep 2
    done

    echo "Fly deploy finished but health did not become ready." >&2
    echo "Inspect: $FLYCTL logs --app $FLY_APP" >&2
    echo "Rollback: $FLYCTL deploy $REPO_ROOT --app $FLY_APP --image $FLY_PREV_IMAGE --ha=false --yes" >&2
    return 1
}

deploy_pages() {
    local base_path="/$PAGES_SUBDIR/"
    API_ORIGIN="$API_ORIGIN" \
    PAGES_REPO="$PAGES_REPO" \
    PAGES_SUBDIR="$PAGES_SUBDIR" \
    BASE_PATH="$base_path" \
    "$REPO_ROOT/scripts/deploy-pages.sh" --push
}

if (( DEPLOY_FLY )); then
    echo "==> Building Fly frontend"
    build_fly_frontend
    deploy_fly
fi

if (( DEPLOY_PAGES )); then
    echo "==> Building and publishing Pages frontend"
    if ! deploy_pages; then
        # Pages leaves a Pages-based dist; restore the same-origin build.
        build_fly_frontend >/dev/null
        exit 1
    fi
fi

# Leave frontend/dist usable by the local same-origin server.
build_fly_frontend >/dev/null

if (( DEPLOY_FLY )); then
    echo "Fly:   $API_ORIGIN/health"
fi
if (( DEPLOY_PAGES )); then
    echo "Pages: https://mrawesome.github.io/$PAGES_SUBDIR/"
fi
