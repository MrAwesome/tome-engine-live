#!/usr/bin/env bash
# Print the path to a usable crane binary, installing it into the user cache
# if needed. crane appends image layers without a Docker daemon.
set -euo pipefail

VERSION="v0.22.1"
CACHE_DIR="${CRANE_CACHE_DIR:-$HOME/.cache/tome-live/bin}"
CRANE="${CRANE:-$CACHE_DIR/crane}"

if [[ -x "$CRANE" ]] && "$CRANE" version >/dev/null 2>&1; then
    printf '%s\n' "$CRANE"
    exit 0
fi

if [[ -n "${CRANE:-}" && "$CRANE" != "$CACHE_DIR/crane" ]]; then
    echo "CRANE=$CRANE is not executable or not working" >&2
    exit 1
fi

mkdir -p "$CACHE_DIR"

if command -v go >/dev/null 2>&1; then
    echo "Installing crane $VERSION into $CACHE_DIR ..." >&2
    GOBIN="$CACHE_DIR" go install \
        "github.com/google/go-containerregistry/cmd/crane@$VERSION"
    printf '%s\n' "$CRANE"
    exit 0
fi

case "$(uname -s)-$(uname -m)" in
    Linux-x86_64) asset="Linux_x86_64" ;;
    Linux-aarch64|Linux-arm64) asset="Linux_arm64" ;;
    Darwin-x86_64) asset="Darwin_x86_64" ;;
    Darwin-arm64) asset="Darwin_arm64" ;;
    *)
        echo "Unsupported platform for automatic crane install; install crane manually" >&2
        exit 1
        ;;
esac

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
base="https://github.com/google/go-containerregistry/releases/download/$VERSION"
archive="go-containerregistry_${asset}.tar.gz"

echo "Downloading crane $VERSION for $asset ..." >&2
curl -fsSL "$base/$archive" -o "$tmp/$archive"
curl -fsSL "$base/checksums.txt" -o "$tmp/checksums.txt"
(
    cd "$tmp"
    grep -E "[[:space:]]${archive}$" checksums.txt | sha256sum -c -
    tar -xzf "$archive" crane
    install -m 0755 crane "$CRANE"
)

printf '%s\n' "$CRANE"
