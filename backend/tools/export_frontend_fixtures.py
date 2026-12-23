#!/usr/bin/env python3
"""Export the checked-in backend fixtures for frontend tests.

The frontend cannot load the ToME engine, so every fixture under
``backend/fixtures/`` that frontend tests need is copied to
``frontend/fixtures/`` as canonical JSON.  This is the shape
``docs/builder-contract.md`` §Fixtures describes.

Usage::

    python3 backend/tools/export_frontend_fixtures.py
    python3 backend/tools/export_frontend_fixtures.py --check

``--check`` does not write anything.  It regenerates the canonical bytes in
memory and exits ``0`` only when every checked-in frontend fixture matches.
Repeated generation is byte-identical (sorted keys, two-space indent, UTF-8,
one trailing newline).

Standard library only, like the rest of ``backend/``.  No server, worker, or
LuaJIT is started.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Iterable

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_FIXTURES = REPO_ROOT / "backend" / "fixtures"
FRONTEND_FIXTURES = REPO_ROOT / "frontend" / "fixtures"
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import data_version  # noqa: E402

# Source name -> frontend name.  Keep the contract names: frontend fixtures use
# the same filename patterns as the validator in backend/tools/validate_fixtures.py.
FIXTURES: tuple[tuple[str, str], ...] = (
    ("catalog.json", "catalog.json"),
    ("preset-late.json", "preset-late.json"),
    ("preset-late-category-spell-fire.json", "preset-late-category-spell-fire.json"),
    ("snapshot-late.json", "snapshot-late.json"),
    ("random-character.json", "random-character.json"),
    ("vault-example.json", "vault-example.json"),
)


def canonical_bytes(value: object) -> bytes:
    """Return the canonical fixture encoding used across the repository."""
    text = json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False)
    return (text + "\n").encode("utf-8")


def read_source(path: Path) -> object:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise SystemExit(f"missing fixture: {path}") from None
    except json.JSONDecodeError as exc:
        raise SystemExit(f"{path} is not valid JSON: {exc}") from None


def regenerate(src_dir: Path) -> list[tuple[str, bytes]]:
    """Return ``(destination, canonical bytes)`` for every exported fixture."""
    exports = []
    for source_name, destination_name in FIXTURES:
        value = read_source(src_dir / source_name)
        exports.append((destination_name, canonical_bytes(value)))
    return exports


def write_atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(
        dir=str(path.parent), prefix=f".{path.name}.", suffix=".tmp"
    )
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(data)
        # mkstemp creates 0600 files; keep checked-in fixtures world-readable.
        os.chmod(temporary, 0o644)
        os.replace(temporary, path)
    except BaseException:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise


def display(path: Path) -> str:
    try:
        return str(path.relative_to(REPO_ROOT))
    except ValueError:
        return str(path)


def unexpected_json(dest_dir: Path, expected: Iterable[str]) -> list[Path]:
    known = set(expected)
    if not dest_dir.is_dir():
        return []
    return sorted(
        path
        for path in dest_dir.iterdir()
        if path.is_file()
        and path.suffix.lower() == ".json"
        and not path.name.startswith(".")
        and path.name not in known
    )


def run_check(dest_dir: Path, exports: list[tuple[str, bytes]]) -> int:
    problems: list[str] = []
    for destination_name, expected in exports:
        path = dest_dir / destination_name
        try:
            actual = path.read_bytes()
        except FileNotFoundError:
            problems.append(f"missing: {display(path)}")
            continue
        if actual != expected:
            problems.append(f"stale: {display(path)}")
            continue
        print(f"ok: {display(path)} ({len(expected)} bytes)")

    for path in unexpected_json(dest_dir, (name for name, _ in exports)):
        problems.append(f"unexpected: {display(path)}")

    if problems:
        for problem in problems:
            print(problem, file=sys.stderr)
        print(
            f"FAIL: {len(problems)} fixture problem(s); "
            "run python3 backend/tools/export_frontend_fixtures.py",
            file=sys.stderr,
        )
        return 1

    print(f"OK: {len(exports)} frontend fixture(s) match")
    return 0


def run_export(dest_dir: Path, exports: list[tuple[str, bytes]]) -> int:
    total = 0
    for destination_name, data in exports:
        path = dest_dir / destination_name
        write_atomic(path, data)
        total += len(data)
        print(f"wrote: {display(path)} ({len(data)} bytes)")
    print(f"OK: {len(exports)} fixture(s), {total} bytes")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--check",
        action="store_true",
        help="compare checked-in frontend fixtures to regenerated bytes; write nothing",
    )
    parser.add_argument(
        "--src-dir",
        default=str(BACKEND_FIXTURES),
        help="backend fixture directory (default: backend/fixtures)",
    )
    parser.add_argument(
        "--out-dir",
        default=str(FRONTEND_FIXTURES),
        help="frontend fixture directory (default: frontend/fixtures)",
    )
    args = parser.parse_args(argv)

    src_dir = Path(args.src_dir).expanduser().resolve()
    dest_dir = Path(args.out_dir).expanduser().resolve()
    if not src_dir.is_dir():
        print(f"error: fixture directory not found: {src_dir}", file=sys.stderr)
        return 2

    if not args.check:
        data_version.ensure_output_allowed(
            "export_frontend_fixtures",
            data_version.catalog_engine_version(src_dir / "catalog.json"),
            [dest_dir],
            [FRONTEND_FIXTURES],
        )

    exports = regenerate(src_dir)
    if args.check:
        return run_check(dest_dir, exports)
    return run_export(dest_dir, exports)


if __name__ == "__main__":
    sys.exit(main())
