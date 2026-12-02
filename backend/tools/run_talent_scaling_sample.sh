#!/usr/bin/env bash
# Run the full compatibility sample: extract, export, scorecard.
#
# Usage:
#   backend/tools/run_talent_scaling_sample.sh [manifest] [out-dir]
#
# Defaults:
#   manifest: backend/talent_scaling/fixtures/sample-v1.json
#   out-dir:  /tmp/opencode/sample-v1
#   engine:   $TOME_ROOT or the pinned 1.7.6 worktree
#
# The manifest is the only input; the engine and the wiki cache are read-only.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
MANIFEST="${1:-$REPO_ROOT/backend/talent_scaling/fixtures/sample-v1.json}"
OUT_DIR="${2:-/tmp/opencode/sample-v1}"
TOME_ROOT="${TOME_ROOT:-/home/glenn/code/t-engine4-worktrees/tome-1.7.6}"

cd "$REPO_ROOT/backend"

TALENT_FLAGS=()
TALENT_IDS=""
while IFS= read -r talent_id; do
  TALENT_FLAGS+=(--talent "$talent_id")
  TALENT_IDS="${TALENT_IDS:+$TALENT_IDS,}$talent_id"
done < <(python3 - "$MANIFEST" <<'PY'
import json
import sys

manifest = json.load(open(sys.argv[1], encoding="utf-8"))
for entry in manifest["talents"]:
    print(entry["talent_id"])
PY
)

if [ "${#TALENT_FLAGS[@]}" -eq 0 ]; then
  echo "manifest has no talents: $MANIFEST" >&2
  exit 1
fi

echo "extracting ${#TALENT_FLAGS[@]} talents -> $OUT_DIR/artifacts"
python3 tools/extract_talent_scaling.py extract \
  "${TALENT_FLAGS[@]}" \
  --tome-root "$TOME_ROOT" \
  --out "$OUT_DIR/artifacts"

echo "exporting -> $OUT_DIR"
python3 tools/extract_talent_scaling.py export \
  --artifacts "$OUT_DIR/artifacts" \
  --out "$OUT_DIR" \
  --talents "$TALENT_IDS"

echo "scoring"
python3 tools/extract_talent_scaling.py scorecard \
  --export "$OUT_DIR" \
  --manifest "$MANIFEST" \
  --out "$OUT_DIR"
