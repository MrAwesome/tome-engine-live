"""Tests for the preset bundle HTTP service."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

from preset_service import PresetNotFound, PresetService  # noqa: E402


def catalog_document() -> dict[str, Any]:
    return {
        "schema": 1,
        "engine": {
            "version": "1.7.6",
            "dlcs": ["tome-orcs-1.1.10"],
            "dlcHash": "abc123",
        },
        "categories": [
            {
                "id": "spell/fire",
                "name": "fire",
                "type": "spell",
                "generic": False,
                "description": "Burn things.",
                "talentIds": ["T_FLAME", "T_FIREFLASH"],
                "commonMasteries": [1.0, 1.3],
                "sourceKinds": ["class"],
            },
            {
                "id": "tutorial",
                "name": "tutorial",
                "type": "tutorial",
                "generic": False,
                "talentIds": ["T_TUTORIAL"],
                "commonMasteries": [1.0],
                "sourceKinds": [],
            },
        ],
        "talents": [
            {"id": "T_FLAME", "name": "Flame", "points": 5, "tier": 1},
            {"id": "T_FIREFLASH", "name": "Fireflash", "points": 5, "tier": 3},
        ],
    }


class PresetServiceTest(unittest.TestCase):
    def setUp(self) -> None:
        self.requests: list[dict[str, Any]] = []

        def worker(request: dict[str, Any]) -> dict[str, Any]:
            self.requests.append(request)
            if request.get("op") == "builder_snapshot":
                character = request["character"]
                return {
                    "ok": True,
                    "result": {
                        "context": {
                            "player": {
                                "level": character["level"],
                                "stats": character["base"]["stats"],
                            },
                            "derived": {"spellpower": character["level"]},
                        }
                    },
                }
            return {
                "ok": True,
                "results": [
                    {
                        "id": item["id"],
                        "ok": True,
                        "talent": {
                            "id": item["id"],
                            "name": item["id"].title(),
                            "points": 5,
                            "mastery": item["mastery"],
                            "raw_level": item["raw_level"],
                            "effective_level": item["raw_level"] * item["mastery"],
                            "description": f"<p>{item['id']}</p>",
                        },
                    }
                    for item in request.get("talents", [])
                ],
            }

        self.service = PresetService(
            worker,
            lambda: json.dumps(catalog_document()).encode("utf-8"),
            snapshot_path=self._snapshot_path(),
        )

    def _snapshot_path(self) -> Path:
        handle = tempfile.NamedTemporaryFile(
            "w", suffix=".json", delete=False, encoding="utf-8"
        )
        self.addCleanup(Path(handle.name).unlink, missing_ok=True)
        with handle:
            json.dump(
                {"context": {"player": {"level": 50}, "derived": {"spellpower": 12}}},
                handle,
            )
        return Path(handle.name)

    def test_index_uses_catalog_engine_and_skips_pseudo_types(self) -> None:
        result = self.service.get("early/index.json")
        index = json.loads(result.body)
        self.assertEqual(result.status, 200)
        self.assertEqual(index["preset"], "early")
        self.assertFalse(index["adept"])
        self.assertEqual(index["engine"]["version"], "1.7.6")
        self.assertEqual([entry["id"] for entry in index["categories"]], ["spell/fire"])
        self.assertEqual(index["categories"][0]["talentCount"], 2)
        self.assertEqual(
            index["categories"][0]["bundle"], "category/spell-fire.json"
        )

    def test_adept_context_renders_with_adept_flag(self) -> None:
        result = self.service.get("late-adept/category/spell-fire.json")
        document = json.loads(result.body)
        self.assertTrue(document["adept"])
        self.assertEqual(document["preset"], "late")
        self.assertEqual(document["talents"][0]["mastery"], 1.3)
        describe = [request for request in self.requests if request.get("op") == "describe_many"]
        self.assertTrue(describe[-1]["adept"])
        self.assertEqual(describe[-1]["player"]["level"], 50)
        self.assertEqual(describe[-1]["player"]["stats"]["str"], 100)

    def test_each_preset_uses_its_own_level_and_stat_context(self) -> None:
        early = json.loads(self.service.get("early/category/spell-fire.json").body)
        mid = json.loads(self.service.get("mid/category/spell-fire.json").body)
        self.assertEqual(early["preset"], "early")
        self.assertEqual(mid["preset"], "mid")

        describe = [request for request in self.requests if request.get("op") == "describe_many"]
        self.assertEqual(describe[0]["player"]["level"], 10)
        self.assertEqual(describe[0]["player"]["stats"]["str"], 10)
        self.assertEqual(describe[1]["player"]["level"], 25)
        self.assertEqual(describe[1]["player"]["stats"]["str"], 50)

    def test_category_is_cached_and_honours_etag(self) -> None:
        first = self.service.get("mid/category/spell-fire.json")
        second = self.service.get("mid/category/spell-fire.json")
        self.assertEqual(first.etag, second.etag)
        self.assertIs(first, second)

        not_modified = self.service.get(
            "mid/category/spell-fire.json",
            if_none_match=first.etag,
        )
        self.assertEqual(not_modified.status, 304)
        self.assertEqual(not_modified.body, b"")

    def test_unknown_paths_and_categories_are_not_found(self) -> None:
        with self.assertRaises(PresetNotFound):
            self.service.get("ancient/index.json")
        with self.assertRaises(PresetNotFound):
            self.service.get("late/category/spell-ice.json")
        with self.assertRaises(PresetNotFound):
            self.service.get("late/other.json")


if __name__ == "__main__":
    unittest.main()
