#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

if ! command -v luajit >/dev/null 2>&1 || ! luajit -e 'require "lpeg"' >/dev/null 2>&1; then
    echo "Installing LuaJIT and LPeg ..."
    sudo apt-get update
    sudo apt-get install -y luajit lua-lpeg
fi

exec python3 server.py "$@"
