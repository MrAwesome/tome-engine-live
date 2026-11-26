#!/usr/bin/env bash
# Start/create a Codespace for this repo, upload the ToME tarball, and unpack it
# into ~/t-engine4 in the Codespace.
set -euo pipefail

REPO=${REPO:-MrAwesome/tome-engine-live}
TARBALL=${TARBALL:-$HOME/te4-plus-dlc.tar.zstd}
# `gh codespace create` cannot prompt for a machine in non-interactive use, so
# default to the standard 4-core box. Override with MACHINE=... if needed.
MACHINE=${MACHINE:-standardLinux32gb}
IDLE_TIMEOUT=${IDLE_TIMEOUT:-240m}

if [[ ! -f "$TARBALL" ]]; then
    echo "Tarball not found: $TARBALL" >&2
    exit 1
fi

find_codespace() {
    gh codespace list --json name,repository \
        --jq "[.[] | select(.repository == \"$REPO\") | .name][0] // \"\""
}

cs=${CODESPACE:-}
if [[ -z "$cs" ]]; then
    cs=$(find_codespace)
fi

if [[ -z "$cs" ]]; then
    echo "Creating Codespace for $REPO ..."
    create_args=(-R "$REPO" --idle-timeout "$IDLE_TIMEOUT")
    if [[ -n "$MACHINE" ]]; then
        create_args+=(-m "$MACHINE")
    fi
    gh codespace create "${create_args[@]}"
    cs=$(find_codespace)
fi

if [[ -z "$cs" ]]; then
    echo "Could not determine Codespace name." >&2
    exit 1
fi

state=$(gh codespace list --json name,state \
    --jq ".[] | select(.name == \"$cs\") | .state")

if [[ "$state" == "Shutdown" || "$state" == "Stopped" ]]; then
    echo "Starting $cs ..."
    gh api --method POST "/user/codespaces/$cs/start" >/dev/null
fi

echo "Waiting for $cs to accept SSH ..."
for _ in $(seq 1 60); do
    if gh codespace ssh -c "$cs" -- true >/dev/null 2>&1; then
        break
    fi
    sleep 5
done

if gh codespace ssh -c "$cs" -- 'test -f "$HOME/t-engine4/game/modules/tome/init.lua"' >/dev/null 2>&1; then
    echo "~/t-engine4 already exists in $cs; skipping upload."
else
    echo "Uploading $TARBALL to $cs ..."
    gh codespace cp -e -c "$cs" "$TARBALL" 'remote:~/te4-plus-dlc.tar.zstd'

    echo "Extracting into ~/t-engine4 ..."
    gh codespace ssh -c "$cs" -- '
        set -eu
        command -v zstd >/dev/null 2>&1 || { sudo apt-get update && sudo apt-get install -y zstd; }
        mkdir -p "$HOME/t-engine4"
        tar --zstd -xf "$HOME/te4-plus-dlc.tar.zstd" -C "$HOME/t-engine4"
        test -f "$HOME/t-engine4/game/modules/tome/init.lua"
        echo "Extracted ToME source into ~/t-engine4"
    '
fi

echo "Codespace ready: $cs"
echo "Next: gh codespace ssh -c $cs"
