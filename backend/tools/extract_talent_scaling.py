#!/usr/bin/env python3
"""Phase 0 talent scaling extraction CLI.

Usage::

    TOME_ROOT=/path/to/tome-source \
      python3 backend/tools/extract_talent_scaling.py extract \
        --talent T_THICK_SKIN --talent T_FLAME \
        --tome-root "$TOME_ROOT" \
        --out backend/talent_scaling/.artifacts/phase0

``extract`` loads the ToME engine once through a LuaJIT probe, records selected
outer scaling calls plus ``tformat`` events, and writes private artifacts under
``--out``.  It does not start the HTTP service or touch ``backend/.runtime``.

``adjudicate`` reads an artifact directory and compares it with an independent
adjudication fixture::

    python3 backend/tools/extract_talent_scaling.py adjudicate \
      --artifacts backend/talent_scaling/.artifacts/phase1-adjudicated \
      --adjudication backend/fixtures/scaling/phase1/adjudication.json \
      --out backend/talent_scaling/.artifacts/phase1-adjudicated
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from talent_scaling.cli import main  # noqa: E402  (path setup first)


if __name__ == "__main__":
    raise SystemExit(main())
