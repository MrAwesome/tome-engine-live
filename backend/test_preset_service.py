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
                "id": "spell/ice",
                "name": "ice",
                "type": "spell",
                "generic": False,
                "description": "Freeze things.",
                "talentIds": ["T_ICE"],
                "commonMasteries": [1.0],
                "sourceKinds": ["class"],
            },
            {
                "id": "spell/repeat",
                "name": "repeat",
                "type": "spell",
                "generic": False,
                "description": "Repeated talent ids.",
                "talentIds": ["T_FLAME", "T_FLAME"],
                "commonMasteries": [1.0],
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
            {"id": "T_ICE", "name": "Ice", "points": 5, "tier": 1},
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
            adept = bool(request.get("adept"))
            results = []
            for item in request.get("talents", []):
                talent_id = item["id"]
                mastery = item["mastery"]
                raw_level = item["raw_level"]
                effective_level = raw_level * mastery
                if adept:
                    effective_level = (raw_level + 1.5) * mastery
                suffix = "-adept" if adept else ""
                talent = {
                    "id": talent_id,
                    "name": talent_id.title(),
                    "points": 5,
                    "mastery": mastery,
                    "raw_level": raw_level,
                    "effective_level": effective_level,
                    "description": f"<p>{talent_id}@{mastery}{suffix}</p>",
                }
                if talent_id == "T_FIREFLASH" and mastery == 1.3:
                    talent["warnings"] = [f"warning@{mastery}"]
                results.append({"id": talent_id, "ok": True, "talent": talent})
            return {"ok": True, "results": results}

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

    def _describe_requests(self) -> list[dict[str, Any]]:
        return [
            request for request in self.requests if request.get("op") == "describe_many"
        ]

    def test_index_uses_catalog_engine_and_skips_pseudo_types(self) -> None:
        result = self.service.get("early/index.json")
        index = json.loads(result.body)
        self.assertEqual(result.status, 200)
        self.assertEqual(index["preset"], "early")
        self.assertFalse(index["adept"])
        self.assertEqual(index["engine"]["version"], "1.7.6")
        self.assertEqual(
            [entry["id"] for entry in index["categories"]],
            ["spell/fire", "spell/ice", "spell/repeat"],
        )
        self.assertEqual(index["categories"][0]["talentCount"], 2)
        self.assertEqual(
            index["categories"][0]["bundle"], "category/spell-fire.json"
        )
        self.assertEqual(index["context"]["player"]["level"], 10)
        self.assertEqual(index["context"]["player"]["stats"]["str"], 10)

    def test_context_document_exposes_the_preset_render_context(self) -> None:
        result = self.service.get("mid/context.json")
        document = json.loads(result.body)
        self.assertEqual(result.status, 200)
        self.assertEqual(document["schema"], 1)
        self.assertEqual(document["preset"], "mid")
        self.assertFalse(document["adept"])
        self.assertEqual(document["engine"]["version"], "1.7.6")
        self.assertEqual(document["context"]["player"]["level"], 25)
        self.assertEqual(document["context"]["player"]["stats"]["str"], 50)
        self.assertEqual(document["context"]["derived"]["spellpower"], 25)

    def test_adept_context_renders_with_adept_flag(self) -> None:
        result = self.service.get("late-adept/category/spell-fire.json")
        document = json.loads(result.body)
        self.assertTrue(document["adept"])
        self.assertEqual(document["preset"], "late")
        self.assertEqual(document["talents"][0]["mastery"], 1.3)
        describe = self._describe_requests()
        self.assertTrue(describe[-1]["adept"])
        self.assertEqual(describe[-1]["player"]["level"], 50)
        self.assertEqual(describe[-1]["player"]["stats"]["str"], 100)

    def test_each_preset_uses_its_own_level_and_stat_context(self) -> None:
        early = json.loads(self.service.get("early/category/spell-fire.json").body)
        mid = json.loads(self.service.get("mid/category/spell-fire.json").body)
        self.assertEqual(early["preset"], "early")
        self.assertEqual(mid["preset"], "mid")

        describe = self._describe_requests()
        self.assertEqual(len(describe), 4)
        for request in describe[:2]:
            self.assertEqual(request["player"]["level"], 10)
            self.assertEqual(request["player"]["stats"]["str"], 10)
        for request in describe[2:]:
            self.assertEqual(request["player"]["level"], 25)
            self.assertEqual(request["player"]["stats"]["str"], 50)

    def test_single_mastery_category_has_no_variants(self) -> None:
        document = json.loads(self.service.get("late/category/spell-ice.json").body)
        self.assertEqual(len(document["talents"]), 1)
        talent = document["talents"][0]
        self.assertEqual(talent["mastery"], 1.0)
        self.assertEqual(talent["effectiveLevel"], 5.0)
        self.assertNotIn("masteryVariants", talent)
        self.assertEqual(len(self._describe_requests()), 1)

    def test_repeated_talent_ids_produce_one_row(self) -> None:
        document = json.loads(self.service.get("late/category/spell-repeat.json").body)
        self.assertEqual([talent["id"] for talent in document["talents"]], ["T_FLAME"])
        request = self._describe_requests()[-1]
        ids = [talent["id"] for talent in request["talents"]]
        self.assertEqual(ids, ["T_FLAME"])

    def test_multi_mastery_variants_are_sorted_and_mirror_highest(self) -> None:
        document = json.loads(self.service.get("late/category/spell-fire.json").body)
        talents = {talent["id"]: talent for talent in document["talents"]}
        self.assertEqual(len(talents), 2)

        flame = talents["T_FLAME"]
        self.assertEqual([variant["mastery"] for variant in flame["masteryVariants"]], [1.0, 1.3])
        self.assertEqual(flame["mastery"], 1.3)
        self.assertEqual(flame["effectiveLevel"], 6.5)
        self.assertEqual(flame["description"], "<p>T_FLAME@1.3</p>")
        self.assertEqual(
            [variant["description"] for variant in flame["masteryVariants"]],
            ["<p>T_FLAME@1.0</p>", "<p>T_FLAME@1.3</p>"],
        )

        fireflash = talents["T_FIREFLASH"]
        self.assertEqual(fireflash["warnings"], ["warning@1.3"])
        self.assertNotIn("warnings", fireflash["masteryVariants"][0])
        self.assertEqual(fireflash["masteryVariants"][1]["warnings"], ["warning@1.3"])

    def test_adept_effective_levels_and_descriptions(self) -> None:
        document = json.loads(
            self.service.get("late-adept/category/spell-fire.json").body
        )
        talent = document["talents"][0]
        self.assertEqual(talent["mastery"], 1.3)
        self.assertEqual(talent["effectiveLevel"], 8.45)
        self.assertIn("-adept", talent["description"])
        variants = talent["masteryVariants"]
        self.assertEqual(variants[0]["effectiveLevel"], 6.5)
        self.assertEqual(variants[1]["effectiveLevel"], 8.45)
        self.assertTrue(all("-adept" in variant["description"] for variant in variants))

    def test_one_request_per_mastery_and_one_row_per_talent(self) -> None:
        document = json.loads(self.service.get("late/category/spell-fire.json").body)
        describe = self._describe_requests()
        self.assertEqual([request["talents"][0]["mastery"] for request in describe], [1.0, 1.3])
        for request in describe:
            ids = [talent["id"] for talent in request["talents"]]
            self.assertEqual(ids, ["T_FLAME", "T_FIREFLASH"])
            self.assertEqual(len(ids), len(set(ids)))

        ids = [talent["id"] for talent in document["talents"]]
        self.assertEqual(ids, ["T_FLAME", "T_FIREFLASH"])
        self.assertEqual(len(ids), len(set(ids)))
        for talent in document["talents"]:
            self.assertEqual(talent["rawLevel"], 5)
            self.assertEqual(
                [variant["mastery"] for variant in talent["masteryVariants"]],
                [1.0, 1.3],
            )

    def test_category_is_cached_and_honours_etag(self) -> None:
        first = self.service.get("mid/category/spell-fire.json")
        second = self.service.get("mid/category/spell-fire.json")
        self.assertEqual(first.etag, second.etag)
        self.assertIs(first, second)
        self.assertEqual(len(self._describe_requests()), 2)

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
            self.service.get("late/category/spell-wind.json")
        with self.assertRaises(PresetNotFound):
            self.service.get("late/other.json")


if __name__ == "__main__":
    unittest.main()
