#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

exec python3 player_characters_server.py "$@"
