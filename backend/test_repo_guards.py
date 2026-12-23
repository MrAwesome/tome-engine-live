"""Tests for repository commit guards."""

from __future__ import annotations

import importlib.util
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
GUARD_SCRIPT = REPO_ROOT / "scripts" / "check-unreleased-dlc.py"


def load_guard():
    spec = importlib.util.spec_from_file_location("check_unreleased_dlc", GUARD_SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class UnreleasedDlcGuardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.guard = load_guard()

    def test_blocked_bytes_are_not_literal_in_guard_source(self) -> None:
        source = GUARD_SCRIPT.read_text(encoding="utf-8").lower()
        for term in self.guard.FORBIDDEN_BYTES:
            self.assertNotIn(term.decode("ascii"), source)

    def test_blocks_restricted_content_and_paths(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            content = Path(tmp) / "content.txt"
            content.write_bytes(b"prefix-" + self.guard.FORBIDDEN_BYTES[0] + b"-suffix")
            result = subprocess.run(
                [sys.executable, str(GUARD_SCRIPT), str(content)],
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("blocked:", result.stderr)

            named_dir = Path(tmp) / self.guard.FORBIDDEN_BYTES[1].decode("ascii")
            named_dir.mkdir()
            named_file = named_dir / "clean.txt"
            named_file.write_text("clean", encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(GUARD_SCRIPT), str(named_file)],
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(result.returncode, 0)

    def test_allows_clean_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            clean = Path(tmp) / "clean.txt"
            clean.write_text("unrelated content\n", encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(GUARD_SCRIPT), str(clean)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
