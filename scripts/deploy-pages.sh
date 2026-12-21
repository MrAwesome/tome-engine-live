#!/usr/bin/env bash
# Build the frontend and publish it into the separate GitHub Pages repo.
#
# The Pages site is https://mrawesome.github.io/tome-live/. It uses the Fly
# backend for the API and doll images; the static frontend is served by Pages.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PAGES_REPO="${PAGES_REPO:-$HOME/mrawesome.github.io}"
PAGES_REMOTE="${PAGES_REMOTE:-git@github.com:MrAwesome/mrawesome.github.io.git}"
PAGES_SUBDIR="${PAGES_SUBDIR:-tome-live}"
API_ORIGIN="${API_ORIGIN:-https://tome-live.fly.dev}"
BASE_PATH="${BASE_PATH:-/$PAGES_SUBDIR/}"
COMMIT=0
PUSH=0
BUILD=1

usage() {
    cat <<'EOF'
Usage: scripts/deploy-pages.sh [options]

Build frontend/dist with the Fly API origin and copy it into the separate
mrawesome.github.io Pages checkout under tome-live/.

Options:
  --commit          Commit the generated tome-live/ tree
  --push            Commit and push the Pages repo
  --no-build        Reuse the existing frontend/dist
  -h, --help        Show this help

Environment:
  PAGES_REPO        Local Pages checkout (default: ~/mrawesome.github.io)
  PAGES_REMOTE      Clone URL if PAGES_REPO is missing
  PAGES_SUBDIR      Pages subdirectory (default: tome-live)
  API_ORIGIN        Backend origin (default: https://tome-live.fly.dev)
  BASE_PATH         Vite base path (default: /<PAGES_SUBDIR>/)
EOF
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --commit) COMMIT=1; shift ;;
        --push) COMMIT=1; PUSH=1; shift ;;
        --no-build) BUILD=0; shift ;;
        -h|--help) usage; exit 0 ;;
        *) echo "unknown option: $1" >&2; usage >&2; exit 2 ;;
    esac
done

if [[ "$BASE_PATH" != /* ]]; then
    BASE_PATH="/$BASE_PATH"
fi
if [[ "$BASE_PATH" != */ ]]; then
    BASE_PATH="$BASE_PATH/"
fi

if [[ ! -d "$PAGES_REPO/.git" ]]; then
    echo "Cloning $PAGES_REMOTE to $PAGES_REPO"
    git clone "$PAGES_REMOTE" "$PAGES_REPO"
fi

if (( BUILD )); then
    (
        cd "$REPO_ROOT/frontend"
        VITE_BASE_PATH="$BASE_PATH" \
        VITE_API_BASE="$API_ORIGIN" \
        VITE_IMAGE_BASE="$API_ORIGIN" \
        npm run build
    )
fi

if [[ ! -d "$REPO_ROOT/frontend/dist" ]]; then
    echo "frontend/dist is missing; rerun without --no-build" >&2
    exit 1
fi

mkdir -p "$PAGES_REPO/$PAGES_SUBDIR"
rsync -a --delete "$REPO_ROOT/frontend/dist/" "$PAGES_REPO/$PAGES_SUBDIR/"

echo "Published to $PAGES_REPO/$PAGES_SUBDIR"
echo "Site: https://mrawesome.github.io/$PAGES_SUBDIR/"
echo "API:  $API_ORIGIN"

if (( COMMIT )); then
    git -C "$PAGES_REPO" add "$PAGES_SUBDIR"
    if git -C "$PAGES_REPO" diff --cached --quiet; then
        echo "No Pages changes to commit."
    else
        git -C "$PAGES_REPO" commit -m "Deploy ToME Live frontend"
    fi
fi

if (( PUSH )); then
    git -C "$PAGES_REPO" push origin HEAD
fi
