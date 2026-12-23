#!/usr/bin/env python3
"""Run local 2.0 compatibility checks without touching checked-in 1.7.6 data."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import builder_catalog  # noqa: E402
import builder_snapshot  # noqa: E402
import data_version  # noqa: E402
import server  # noqa: E402


def run(cmd: list[str], *, env: dict[str, str] | None = None, cwd: Path | None = None) -> None:
    display = " ".join(str(part) for part in cmd)
    print(f"$ {display}", flush=True)
    proc = subprocess.run(
        [str(part) for part in cmd],
        cwd=str(cwd or REPO_ROOT),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    if proc.returncode != 0:
        tail = "\n".join(proc.stdout.splitlines()[-40:])
        if tail:
            print(tail, file=sys.stderr)
        raise SystemExit(f"command failed ({proc.returncode}): {display}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--tome-root",
        default=os.environ.get("TOME_ROOT", "~/code/te4-sdlgpu"),
        help="2.0 ToME checkout to test locally (default: $TOME_ROOT or ~/code/te4-sdlgpu)",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=None,
        help="keep local generated outputs here instead of a temporary directory",
    )
    parser.add_argument(
        "--skip-tests",
        action="store_true",
        help="skip the backend unit-test run and only exercise data generation",
    )
    parser.add_argument(
        "--full-scaling",
        action="store_true",
        help="also run full base+DLC talent-scaling extraction into the temporary output",
    )
    args = parser.parse_args(argv)

    root = Path(args.tome_root).expanduser().resolve()
    if not (root / "game/modules/tome/init.lua").is_file():
        raise SystemExit(f"ToME checkout not found: {root}")
    version = server.detect_version(root)
    checked = data_version.checked_in_engine_version()
    if version == checked:
        raise SystemExit(
            f"{root} reports {version}, same as checked-in data; "
            "point --tome-root at the 2.0 test tree"
        )
    print(f"Local ToME {version} check against checked-in {checked} data")

    default_keep = args.out_dir is not None
    if args.out_dir is not None:
        out = args.out_dir.expanduser().resolve()
        out.mkdir(parents=True, exist_ok=True)
    else:
        temp = tempfile.TemporaryDirectory(prefix="tome-local-2.0-")
        out = Path(temp.name)
    try:
        env = os.environ.copy()
        env.update(
            {
                "TOME_ROOT": str(root),
                "TOME_VERSION": version,
                "TOME_BACKEND": str(server.LUA_DIR),
            }
        )

        if not args.skip_tests:
            run(
                [
                    sys.executable,
                    "-m",
                    "unittest",
                    "discover",
                    "-s",
                    "backend",
                    "-p",
                    "test_*.py",
                ],
                env=env,
            )

        server.prepare_runtime(root, version)
        if not args.skip_tests:
            engine_env = env.copy()
            engine_env["TOME_ENGINE_TESTS"] = "1"
            run(
                [
                    sys.executable,
                    "-m",
                    "unittest",
                    "backend.test_builder_snapshot",
                ],
                env=engine_env,
            )

        data_dir = out / "data"
        data_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(
            BACKEND_DIR / "data" / "permanent_items.json",
            data_dir / "permanent_items.json",
        )
        run(
            [
                sys.executable,
                "backend/scan_categories.py",
                "--engine-root",
                root,
                "--output-dir",
                data_dir,
                "--catalog",
                "backend/fixtures/catalog.json",
            ]
        )
        run(
            [
                sys.executable,
                "backend/scan_prodigies.py",
                "--engine-root",
                root,
                "--output",
                data_dir / "prodigy_grants.json",
            ]
        )
        run(
            [
                sys.executable,
                "backend/scan_dolls.py",
                "--engine-root",
                root,
                "--output",
                data_dir / "birth_dolls.json",
            ]
        )

        raw_catalog = out / "catalog-raw.json"
        catalog_env = env.copy()
        catalog_env["CATALOG_OUT"] = str(raw_catalog)
        run(
            [
                "luajit",
                str(BACKEND_DIR / "tools" / "spike_catalog.lua"),
            ],
            env=catalog_env,
            cwd=server.RUNTIME_DIR,
        )
        raw = json.loads(raw_catalog.read_text(encoding="utf-8"))
        data = builder_catalog.load_builder_data(data_dir)
        merged = builder_catalog.merge_catalog(
            raw, data, generated_at=raw["generatedAt"]
        )
        catalog_path = out / "catalog.json"
        catalog_path.write_bytes(builder_catalog.canonical_json(merged))

        run(
            [
                sys.executable,
                "backend/scan_prodigies.py",
                "--strip-catalog",
                "--catalog",
                catalog_path,
            ]
        )
        run(
            [
                sys.executable,
                "backend/scan_categories.py",
                "--engine-root",
                root,
                "--output-dir",
                data_dir,
                "--catalog",
                catalog_path,
            ]
        )
        run(
            [
                sys.executable,
                "backend/generate_talent_names.py",
                "--tome-root",
                root,
                "--output",
                out / "talent_names.json",
            ],
            env=env,
        )

        raw_snapshot = out / "snapshot-raw.json"
        snapshot_env = env.copy()
        snapshot_env["TOME_SNAPSHOT_OUT"] = str(raw_snapshot)
        run(
            [
                "luajit",
                str(BACKEND_DIR / "tools" / "spike_snapshot.lua"),
            ],
            env=snapshot_env,
            cwd=server.RUNTIME_DIR,
        )
        snapshot = builder_snapshot.normalise_snapshot(
            json.loads(raw_snapshot.read_text(encoding="utf-8")),
            permanent_items=builder_snapshot.load_permanent_items(
                data_dir / "permanent_items.json"
            ),
        )
        snapshot_path = out / "snapshot-late.json"
        snapshot_path.write_bytes(builder_snapshot.canonical_json(snapshot))

        builder_data = out / "builder-data"
        run(
            [
                sys.executable,
                "backend/tools/build_frontend_data.py",
                "--tome-root",
                root,
                "--out-dir",
                builder_data,
                "--contexts",
                "late,late-adept",
                "--snapshot",
                snapshot_path,
                "--data-dir",
                data_dir,
            ],
            env=env,
        )
        run(
            [
                sys.executable,
                "backend/tools/build_frontend_data.py",
                "--verify",
                "--out-dir",
                builder_data,
                "--contexts",
                "late,late-adept",
            ]
        )

        stats_path = out / "interesting-statistics.md"
        run(
            [
                sys.executable,
                "backend/scan_stats.py",
                "--catalog",
                catalog_path,
                "--masteries",
                data_dir / "category_masteries.json",
                "--output",
                stats_path,
            ]
        )
        run(
            [
                sys.executable,
                "backend/scan_stats.py",
                "--catalog",
                catalog_path,
                "--masteries",
                data_dir / "category_masteries.json",
                "--output",
                stats_path,
                "--check",
            ]
        )

        if args.full_scaling:
            run(
                [
                    sys.executable,
                    "backend/tools/extract_talent_scaling.py",
                    "extract",
                    "--all",
                    "--tome-root",
                    root,
                    "--addons",
                    "--out",
                    out / "scaling",
                ],
                env=env,
            )

        print(f"OK: local ToME {version} compatibility checks passed")
        if default_keep:
            print(f"outputs: {out}")
        else:
            print("outputs: temporary directory cleaned up")
        return 0
    finally:
        if not default_keep:
            temp.cleanup()


if __name__ == "__main__":
    raise SystemExit(main())
