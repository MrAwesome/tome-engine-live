#!/usr/bin/env python3
"""Reject staged files whose path or content names the unreleased 2.0 addon."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

# Hex-encoded so the guard itself never contains the restricted names.
_FORBIDDEN_HEX = (
    "7461726579616c",
    "6c6f73746c616e64",
)
FORBIDDEN_BYTES = tuple(bytes.fromhex(value) for value in _FORBIDDEN_HEX)


def _staged_paths() -> list[bytes]:
    raw = subprocess.check_output(
        [
            "git",
            "diff",
            "--cached",
            "--name-only",
            "-z",
            "--diff-filter=ACMR",
        ]
    )
    return [item for item in raw.split(b"\0") if item]


def _staged_blob(path: bytes) -> bytes:
    return subprocess.check_output(
        ["git", "show", f":{os.fsdecode(path)}"]
    )


def scan_staged() -> list[str]:
    problems: list[str] = []
    for path in _staged_paths():
        lowered_path = path.lower()
        blob = _staged_blob(path).lower()
        for term in FORBIDDEN_BYTES:
            if term in lowered_path or term in blob:
                problems.append(os.fsdecode(path))
                break
    return problems


def scan_paths(paths: list[Path]) -> list[str]:
    problems: list[str] = []
    for path in paths:
        lowered_path = os.fsencode(str(path)).lower()
        try:
            content = path.read_bytes().lower()
        except OSError:
            content = b""
        for term in FORBIDDEN_BYTES:
            if term in lowered_path or term in content:
                problems.append(str(path))
                break
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--staged",
        action="store_true",
        help="check added/modified/copied/renamed files in the git index",
    )
    parser.add_argument(
        "paths",
        nargs="*",
        type=Path,
        help="files to scan directly (default with --staged: git index)",
    )
    args = parser.parse_args(argv)
    if args.paths:
        problems = scan_paths(args.paths)
    elif args.staged:
        problems = scan_staged()
    else:
        parser.error("pass --staged or one or more paths")

    if problems:
        for path in sorted(set(problems)):
            print(
                f"blocked: {path} references a restricted unreleased addon codename",
                file=sys.stderr,
            )
        print(
            "Remove the restricted reference or file; deleting leaked files is allowed.",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
