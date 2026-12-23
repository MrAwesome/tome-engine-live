"""Tests for generated-data version guards."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import data_version  # noqa: E402


def write_init(root: Path, version: str) -> None:
    init = root / "game" / "modules" / "tome" / "init.lua"
    init.parent.mkdir(parents=True)
    init.write_text(f"version = {{{version.replace('.', ', ')}}}\n", encoding="utf-8")


class DataVersionTests(unittest.TestCase):
    def test_engine_version_reads_init_lua(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_init(root, "2.0.0")
            self.assertEqual(data_version.engine_version(root), "2.0.0")
            self.assertIsNone(data_version.engine_version(root / "missing"))

    def test_guard_blocks_checked_in_path_for_other_version(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "engine"
            write_init(root, "2.0.0")
            protected = Path(tmp) / "checked-in" / "data"
            with self.assertRaises(SystemExit):
                data_version.ensure_output_allowed(
                    "test-tool",
                    data_version.engine_version(root),
                    [protected / "output.json"],
                    [protected],
                )

    def test_guard_allows_temporary_output_for_other_version(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "engine"
            write_init(root, "2.0.0")
            protected = Path(tmp) / "checked-in"
            output = Path(tmp) / "local-out" / "output.json"
            data_version.ensure_output_allowed(
                "test-tool",
                data_version.engine_version(root),
                [output],
                [protected],
            )

    def test_checked_in_catalog_version_is_available(self) -> None:
        self.assertRegex(
            data_version.checked_in_engine_version(), r"^\d+\.\d+\.\d+$"
        )


if __name__ == "__main__":
    unittest.main()
