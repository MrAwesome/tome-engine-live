#!/usr/bin/env bash
# Build a self-contained backend image with the ToME tree and doll layers
# baked in. The result needs no bind mounts and can be pushed to any registry.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TOME_ROOT="${TOME_ROOT:-$HOME/t-engine4}"
DOLL_IMAGES_DIR="${DOLL_IMAGES_DIR:-$REPO_ROOT/backend/.runtime/images}"
TOME_VERSION="${TOME_VERSION:-}"
TAG="tome-live-backend:selfhosted"
OUTPUT=""
NO_CACHE=0
PLATFORM=""

usage() {
    cat <<'EOF'
Usage: scripts/build-backend-image.sh [options]

Build backend/Dockerfile.selfhosted with ToME sources and doll images baked in.

Options:
  --tag TAG          Image tag (default: tome-live-backend:selfhosted)
  --output FILE      Save an OCI/docker image tar instead of loading it locally
  --platform PLAT    Target platform (for example linux/amd64)
  --no-cache         Disable the build cache
  -h, --help         Show this help

Environment:
  TOME_ROOT          Extracted ToME tree (default: ~/t-engine4)
  DOLL_IMAGES_DIR    Generated gfx-* layers (default: backend/.runtime/images)
  TOME_VERSION       Override version detection (default: read from source)
EOF
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --tag)
            [[ $# -ge 2 ]] || { echo "--tag needs a value" >&2; exit 2; }
            TAG="$2"; shift 2 ;;
        --output)
            [[ $# -ge 2 ]] || { echo "--output needs a value" >&2; exit 2; }
            OUTPUT="$2"; shift 2 ;;
        --platform)
            [[ $# -ge 2 ]] || { echo "--platform needs a value" >&2; exit 2; }
            PLATFORM="$2"; shift 2 ;;
        --no-cache) NO_CACHE=1; shift ;;
        -h|--help) usage; exit 0 ;;
        *) echo "unknown option: $1" >&2; usage >&2; exit 2 ;;
    esac
done

TOME_ROOT="${TOME_ROOT/#\~/$HOME}"
DOLL_IMAGES_DIR="${DOLL_IMAGES_DIR/#\~/$HOME}"

required_tome_paths=(
    game/engines/default/engine
    game/modules/tome/init.lua
    game/modules/tome/data
    game/thirdparty
    game/addons
)
for path in "${required_tome_paths[@]}"; do
    if [[ ! -e "$TOME_ROOT/$path" ]]; then
        echo "ToME tree at $TOME_ROOT is missing $path (set TOME_ROOT)" >&2
        exit 1
    fi
done
if [[ ! -d "$DOLL_IMAGES_DIR" ]]; then
    echo "Doll images not found at $DOLL_IMAGES_DIR (set DOLL_IMAGES_DIR)" >&2
    echo "Generate them with: python3 scripts/sync-images.py --player-only --dest \"$DOLL_IMAGES_DIR\"" >&2
    exit 1
fi

if ! docker buildx version >/dev/null 2>&1; then
    echo "docker buildx is required" >&2
    exit 1
fi

args=(
    buildx build
    --file "$REPO_ROOT/backend/Dockerfile.selfhosted"
    --build-context "tome=$TOME_ROOT"
    --build-context "dolls=$DOLL_IMAGES_DIR"
    --tag "$TAG"
    "$REPO_ROOT/backend"
)

if [[ -n "$TOME_VERSION" ]]; then
    args+=(--build-arg "TOME_VERSION=$TOME_VERSION")
fi
if [[ -n "$PLATFORM" ]]; then
    args+=(--platform "$PLATFORM")
fi
if (( NO_CACHE )); then
    args+=(--no-cache)
fi
if [[ -n "$OUTPUT" ]]; then
    args+=(--output "type=docker,dest=$OUTPUT")
else
    args+=(--load)
fi

echo "Building $TAG from $TOME_ROOT"
docker "${args[@]}"

if [[ -n "$OUTPUT" ]]; then
    echo "Image written to $OUTPUT"
else
    echo "Run: docker run --rm -p 8000:8000 $TAG"
fi
