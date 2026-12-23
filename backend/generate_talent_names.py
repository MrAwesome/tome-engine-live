#!/usr/bin/env python3
"""Regenerate backend/talent_names.json from the local ToME source tree.

The heavy lifting happens in backend/lua/talent_name_map.lua, which loads the
engine, enumerates the public talent index, and parses the engine/module/DLC
locale files exactly the way engine/I18N.lua does.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import data_version
import server

DEFAULT_OUTPUT = server.BACKEND_DIR / "talent_names.json"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--tome-root",
        default=os.environ.get("TOME_ROOT", "~/t-engine4"),
        help="ToME source tree (default: $TOME_ROOT or ~/t-engine4)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help=f"output JSON file (default: {DEFAULT_OUTPUT})",
    )
    args = parser.parse_args(argv)
    root = Path(args.tome_root).expanduser().resolve()
    if not root.is_dir():
        raise SystemExit(f"ToME source tree not found: {root}")

    version = os.environ.get("TOME_VERSION") or server.detect_version(root)
    output = (args.output or DEFAULT_OUTPUT).expanduser().resolve()
    data_version.ensure_output_allowed(
        "generate_talent_names",
        version,
        [output],
        [DEFAULT_OUTPUT],
    )
    server.prepare_runtime(root, version)

    env = os.environ.copy()
    env["TOME_VERSION"] = version
    env["TOME_BACKEND"] = str(server.LUA_DIR)
    env["TOME_OUTPUT"] = str(output)

    luajit = os.environ.get("LUAJIT", "luajit")
    print(f"Generating talent name map for ToME {version} from {root} ...", flush=True)
    proc = subprocess.run(
        [luajit, str(server.LUA_DIR / "talent_name_map.lua")],
        cwd=str(server.RUNTIME_DIR),
        env=env,
    )
    return proc.returncode


if __name__ == "__main__":
    raise SystemExit(main())
