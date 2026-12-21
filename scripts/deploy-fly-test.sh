#!/usr/bin/env bash
# Rebuild the self-contained backend base image and deploy it to Fly.io.
#
# Ordinary source changes use scripts/deploy-live.sh, which appends a small
# layer to the existing base and needs no Docker daemon. Use this script when
# the ToME/DLC tree, doll images, or backend/Dockerfile.selfhosted change.
# The image contains ToME + DLC source, so it is pushed to the private Fly
# registry. Fly is x86; cross-builds default to linux/amd64.
#
# Fly's Free plan without a credit card stops every Machine after 5 minutes of
# runtime. Add a card or upgrade to Pay As You Go for continuous operation.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
FLY_APP="${FLY_APP:-tome-live}"
FLY_REGION="${FLY_REGION:-iad}"
FLY_ORG="${FLY_ORG:-personal}"
FLY_IMAGE="${FLY_IMAGE:-registry.fly.io/$FLY_APP:latest}"
FLY_BASE_IMAGE="${FLY_BASE_IMAGE:-${FLY_IMAGE%:*}:backend}"
if [[ -z "${FLYCTL:-}" ]]; then
    if command -v flyctl >/dev/null 2>&1; then
        FLYCTL="$(command -v flyctl)"
    elif [[ -x "$HOME/.fly/bin/flyctl" ]]; then
        FLYCTL="$HOME/.fly/bin/flyctl"
    else
        FLYCTL="flyctl"
    fi
fi
TOME_ROOT="${TOME_ROOT:-$HOME/t-engine4}"
DOLL_IMAGES_DIR="${DOLL_IMAGES_DIR:-$REPO_ROOT/backend/.runtime/images}"
FRONTEND_DIR="${FRONTEND_DIR:-$REPO_ROOT/frontend/dist}"
PLATFORM="${PLATFORM:-linux/amd64}"
CREATE_APP=0
BUILD=1

usage() {
    cat <<'EOF'
Usage: scripts/deploy-fly-test.sh [options]

Build the self-contained backend image, push it to the private Fly registry,
and deploy the app named in fly.toml.

Options:
  --create          Create the Fly app if it does not exist
  --no-build        Reuse an existing local image
  -h, --help        Show this help

Environment:
  FLY_APP           Fly app name (default: tome-live)
  FLY_REGION        Primary region (default: iad)
  FLY_ORG           Organization for --create (default: personal)
  FLY_IMAGE         Final image tag (default: registry.fly.io/$FLY_APP:latest)
  FLY_BASE_IMAGE    Backend-only image tag (default: FLY_IMAGE with :backend)
  FLYCTL            flyctl binary (default: flyctl)
  TOME_ROOT         Extracted ToME tree (default: ~/t-engine4)
  DOLL_IMAGES_DIR   Generated gfx-* layers (default: backend/.runtime/images)
  FRONTEND_DIR      Built frontend dist (default: frontend/dist)
  PLATFORM          Build platform (default: linux/amd64)
EOF
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --create) CREATE_APP=1; shift ;;
        --no-build) BUILD=0; shift ;;
        -h|--help) usage; exit 0 ;;
        *) echo "unknown option: $1" >&2; usage >&2; exit 2 ;;
    esac
done

command -v "$FLYCTL" >/dev/null 2>&1 || {
    echo "$FLYCTL not found; install flyctl first" >&2
    exit 1
}
command -v docker >/dev/null 2>&1 || {
    echo "docker not found" >&2
    exit 1
}
docker buildx version >/dev/null 2>&1 || {
    echo "docker buildx is required" >&2
    exit 1
}

if ! "$FLYCTL" status --app "$FLY_APP" >/dev/null 2>&1; then
    if (( CREATE_APP )); then
        "$FLYCTL" apps create "$FLY_APP" --org "$FLY_ORG" --yes
    else
        echo "Fly app $FLY_APP does not exist; rerun with --create" >&2
        exit 1
    fi
fi

if (( BUILD )); then
    if [[ ! -d "$FRONTEND_DIR" ]]; then
        echo "frontend dist not found at $FRONTEND_DIR" >&2
        echo "Run: cd frontend && VITE_API_BASE= VITE_IMAGE_BASE= npm run build" >&2
        exit 1
    fi
    "$REPO_ROOT/scripts/build-backend-image.sh" \
        --tag "$FLY_BASE_IMAGE" \
        --platform "$PLATFORM"
    docker buildx build \
        --file "$REPO_ROOT/backend/Dockerfile.fly" \
        --build-arg "BASE_IMAGE=$FLY_BASE_IMAGE" \
        --tag "$FLY_IMAGE" \
        --platform "$PLATFORM" \
        --load \
        "$FRONTEND_DIR"
fi

"$FLYCTL" auth docker
docker push "$FLY_IMAGE"

"$FLYCTL" deploy "$REPO_ROOT" \
    --app "$FLY_APP" \
    --image "$FLY_IMAGE" \
    --ha=false \
    --yes

for _ in $(seq 1 60); do
    if curl -fsS --max-time 5 "https://$FLY_APP.fly.dev/health" >/dev/null 2>&1; then
        echo "Healthy: https://$FLY_APP.fly.dev/health"
        exit 0
    fi
    sleep 2
done

echo "Deployment finished but /health did not become ready" >&2
echo "Check: $FLYCTL logs --app $FLY_APP" >&2
exit 1
