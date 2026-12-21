#!/usr/bin/env python3
"""Fail the frontend build if stale doll images are sitting in public/.

Doll layers are backend-served from ``DOLL_IMAGES_DIR``; the frontend build must
never copy them. A stale ``frontend/public/images/gfx-*`` tree (left by an old
prebuild hook) would leak ~168 MiB into ``dist``, so refuse to build until it is
removed.
"""

from __future__ import annotations

import sys
from pathlib import Path

IMAGES_DIR = Path(__file__).resolve().parent.parent / "frontend" / "public" / "images"


def main() -> int:
    stale = sorted(IMAGES_DIR.glob("gfx-*")) if IMAGES_DIR.is_dir() else []
    if not stale:
        return 0
    names = ", ".join(path.name for path in stale)
    print(
        f"error: stale doll image tree(s) under {IMAGES_DIR}: {names}\n"
        "Doll layers are served by the backend from DOLL_IMAGES_DIR and must not "
        "be copied into the frontend build.\n"
        "Delete them and run: python3 ../scripts/sync-images.py --player-only "
        "--dest ../backend/.runtime/images",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
