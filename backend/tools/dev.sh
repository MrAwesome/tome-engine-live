#!/usr/bin/env bash
# Start the Python service, and point at Vite when there is no dev build yet.
#
#   PORT=8010 TOME_ROOT=~/t-engine4 ./backend/tools/dev.sh
#
# Environment:
#   PORT         Python service port (default 8000)
#   TOME_ROOT    ToME source tree (default ~/t-engine4, read by server.py)
#   FRONTEND_DIR static override (default frontend/dist, read by server.py)
set -euo pipefail

cd "$(dirname "$0")/../.."

PORT="${PORT:-8000}"
export PORT

if [[ ! -d frontend/dist ]]; then
    cat <<EOF
frontend/dist is missing, so "/" will serve frontend-legacy/ as a fallback.
For the builder UI start Vite in a second terminal:

  (cd frontend && npm install && npm run dev)

Vite serves http://localhost:5173 and proxies /health, /talents, /categories,
/vault, /players, and /builder to the service on port ${PORT}.
EOF
    if [[ -n "${FRONTEND_DIR:-}" ]]; then
        echo "FRONTEND_DIR override is set to: ${FRONTEND_DIR}"
    fi
fi

exec ./backend/start.sh
