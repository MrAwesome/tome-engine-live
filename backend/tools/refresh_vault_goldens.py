#!/usr/bin/env python3
"""Refresh the real vault pages used by ``test_vault_golden``.

Fetches every URL in ``backend/vault_goldens.py`` through the same validated
fetcher as ``/vault``, parses it once to confirm the page still has a
character sheet, and rewrites the checked-in HTML fixture.

Usage::

    python3 backend/tools/refresh_vault_goldens.py
    python3 backend/tools/refresh_vault_goldens.py --stem erazi-yeek-oozemancer

The test itself never uses the network; only this maintenance tool does.
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

import vault  # noqa: E402
import vault_goldens  # noqa: E402


def write_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(
        dir=str(path.parent), prefix=f".{path.name}.", suffix=".tmp"
    )
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="") as stream:
            stream.write(text)
        os.chmod(temporary, 0o644)
        os.replace(temporary, path)
    except BaseException:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--stem",
        action="append",
        default=None,
        help="fixture stem to refresh; repeatable; defaults to every golden",
    )
    args = parser.parse_args(argv)

    known = dict(vault_goldens.GOLDENS)
    stems = args.stem or list(known)
    unknown = [stem for stem in stems if stem not in known]
    if unknown:
        print(f"unknown fixture stem(s): {', '.join(unknown)}", file=sys.stderr)
        return 2

    failures = 0
    for stem in stems:
        url = known[stem]
        try:
            parsed_url = vault.parse_vault_url(url)
            html_text = vault.fetch_vault_html(parsed_url)
            sheet = vault.parse_vault_html(html_text, url=parsed_url.url)
        except vault.VaultError as exc:
            failures += 1
            print(f"error: {stem}: {exc}", file=sys.stderr)
            continue

        path = vault_goldens.fixture_path(stem)
        write_atomic(path, html_text)
        warnings = f" ({len(sheet.warnings)} warning(s))" if sheet.warnings else ""
        print(f"wrote {path.relative_to(BACKEND_DIR.parent)}: {sheet.raw_label}{warnings}")

    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
