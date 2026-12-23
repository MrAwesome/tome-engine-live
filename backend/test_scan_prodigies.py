"""Tests for the prodigy-grant scanner."""

from __future__ import annotations

import json
import os
import sys
import unittest
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

import data_version  # noqa: E402
import scan_prodigies  # noqa: E402

DATA_PATH = BACKEND_DIR / "data" / "prodigy_grants.json"


def checked_in_fixture_version() -> str:
    return data_version.checked_in_engine_version()


def engine_root() -> Path:
    configured = os.environ.get("TOME_ROOT")
    if configured:
        return Path(configured).expanduser()
    for candidate in (Path.home() / "t-engine4", Path.home() / "code" / "t-engine4"):
        if (candidate / "game/modules/tome/data/talents/uber").is_dir():
            return candidate
    return Path.home() / "t-engine4"


class CheckedInDataTests(unittest.TestCase):
    def test_known_grants_and_shape(self) -> None:
        data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
        prodigies = data["prodigies"]

        self.assertEqual(data["schema"], 1)
        self.assertEqual(len(prodigies), 62)
        self.assertEqual(
            prodigies["T_TEMPORAL_FORM"]["grantedTalents"],
            [
                "T_ANOMALY_FLAWED_DESIGN",
                "T_ANOMALY_GRAVITY_PULL",
                "T_ANOMALY_REARRANGE",
                "T_ANOMALY_TEMPORAL_STORM",
                "T_ANOMALY_WORMHOLE",
            ],
        )
        self.assertEqual(
            prodigies["T_TRICKS_OF_THE_TRADE"]["grantedCategories"],
            ["cunning/scoundrel", "cunning/stealth"],
        )
        self.assertEqual(prodigies["T_LICH"]["grantedCategories"], ["undead/lich"])
        self.assertEqual(prodigies["T_LICH"]["grantedTalents"], ["T_NEVERENDING_UNLIFE"])
        self.assertIn("T_MASTER_OF_DISASTERS", prodigies)
        self.assertNotIn("T_SWIFT_HANDS_EQUIP", prodigies)

        for entry in prodigies.values():
            self.assertEqual(entry["grantedTalents"], sorted(entry["grantedTalents"]))
            self.assertEqual(entry["grantedCategories"], sorted(entry["grantedCategories"]))


class EngineScanTests(unittest.TestCase):
    def setUp(self) -> None:
        root = engine_root()
        if not (root / "game/modules/tome/data/talents/uber").is_dir():
            self.skipTest(f"ToME engine not found at {root}")
        self.root = root

    def test_scan_matches_checked_in_data(self) -> None:
        fixture_version = checked_in_fixture_version()
        root_version = data_version.engine_version(self.root)
        if root_version != fixture_version:
            self.skipTest(
                f"checked-in prodigy data targets ToME {fixture_version}; "
                f"engine root {self.root} reports {root_version}"
            )
        scanned = scan_prodigies.scan_engine(self.root)
        current = json.loads(DATA_PATH.read_text(encoding="utf-8"))
        self.assertEqual(scanned, current)

    def test_scan_is_deterministic(self) -> None:
        first = scan_prodigies.canonical_json(scan_prodigies.scan_engine(self.root))
        second = scan_prodigies.canonical_json(scan_prodigies.scan_engine(self.root))
        self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main()
