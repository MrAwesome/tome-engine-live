"""Tests for the production builder catalog assembly."""

from __future__ import annotations

import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

import builder_catalog  # noqa: E402


FIXTURE_PATH = BACKEND_DIR / "fixtures" / "catalog.json"


def load_fixture() -> dict:
    return json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))


class FakeWorker:
    def __init__(self, catalog: dict, *, error: str | None = None) -> None:
        self.catalog = catalog
        self.error = error
        self.requests: list[dict] = []

    def __call__(self, request: dict) -> dict:
        self.requests.append(request)
        if self.error is not None:
            return {"ok": False, "error": self.error, "code": "engine_offline"}
        return {"ok": True, "result": copy.deepcopy(self.catalog)}


class DataFileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.data = builder_catalog.load_builder_data()

    def test_permanent_items_are_the_four_orbs(self) -> None:
        by_id = {item["id"]: item for item in self.data.permanent_items}
        self.assertEqual(
            set(by_id),
            {"ORB_UNDEATH", "ORB_DRAGON", "ORB_ELEMENTS", "ORB_DESTRUCTION"},
        )
        self.assertEqual(by_id["ORB_UNDEATH"]["carrierStats"], {"dex": 6.0})
        self.assertEqual(by_id["ORB_DRAGON"]["carrierStats"], {"cun": 6.0})
        self.assertEqual(by_id["ORB_ELEMENTS"]["carrierStats"], {"mag": 6.0})
        self.assertEqual(by_id["ORB_DESTRUCTION"]["carrierStats"], {"str": 6.0})

    def test_permanent_actions_cover_the_contract(self) -> None:
        ids = {action["id"] for action in self.data.permanent_actions}
        self.assertEqual(ids, set(builder_catalog.PERMANENT_ACTION_IDS))
        for action in self.data.permanent_actions:
            self.assertIn(action["kind"], builder_catalog.PERMANENT_ACTION_KINDS)
            self.assertTrue(action["description"])

    def test_all_twelve_brotherhood_elixirs_are_present(self) -> None:
        elixirs = {
            action["id"]
            for action in self.data.permanent_actions
            if action["id"].startswith("elixir_")
        }
        self.assertEqual(
            elixirs,
            {
                "elixir_focus",
                "elixir_foundations",
                "elixir_brawn",
                "elixir_stoneskin",
                "elixir_fox",
                "elixir_avoidance",
                "elixir_precision",
                "elixir_mysticism",
                "elixir_savior",
                "elixir_mastery",
                "elixir_explosive_force",
                "elixir_serendipity",
            },
        )
        for action in self.data.permanent_actions:
            if action["id"].startswith("elixir_"):
                self.assertEqual(action["kind"], "consumable")

    def test_missing_data_file_is_a_typed_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(builder_catalog.CatalogDataError):
                builder_catalog.load_builder_data(tmp)


class MergeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.fixture = load_fixture()
        cls.data = builder_catalog.load_builder_data()
        cls.catalog = builder_catalog.merge_catalog(
            cls.fixture, cls.data, generated_at=cls.fixture["generatedAt"]
        )
        cls.category_by_id = {
            category["id"]: category for category in cls.catalog["categories"]
        }
        cls.talent_ids = {talent["id"] for talent in cls.catalog["talents"]}

    def test_fixture_is_already_merged_and_canonical(self) -> None:
        body = builder_catalog.canonical_json(self.catalog)
        self.assertEqual(body, FIXTURE_PATH.read_bytes())

    def test_engine_identity_is_sorted_and_preserved(self) -> None:
        engine = self.catalog["engine"]
        self.assertEqual(engine["version"], "1.7.6")
        self.assertEqual(engine["dlcs"], sorted(engine["dlcs"]))
        self.assertEqual(builder_catalog.engine_key(engine), "1.7.6:56056ea6")

    def test_optional_categories_merge_into_categories(self) -> None:
        optional = {entry["id"]: entry for entry in self.catalog["optionalCategories"]}
        self.assertEqual(len(optional), 45)
        self.assertIn("wild-gift/antimagic", optional)
        self.assertEqual(optional["wild-gift/antimagic"]["source"], "optional-quest")
        self.assertIn(
            "optional-quest", self.category_by_id["wild-gift/antimagic"]["sourceKinds"]
        )
        self.assertIn(
            "optional-escort", self.category_by_id["celestial/chants"]["sourceKinds"]
        )

    def test_evolution_categories_carry_eligibility(self) -> None:
        optional = {entry["id"]: entry for entry in self.catalog["optionalCategories"]}
        self.assertEqual(optional["celestial/dark-sun"]["eligibility"], "Sun Paladin")
        self.assertEqual(optional["spell/thaumaturgy"]["eligibility"], "Archmage")
        self.assertEqual(optional["spell/galvanic-technomancy"]["eligibility"], "Archmage")
        self.assertEqual(optional["undead/lich"]["eligibility"], "Lich")
        # The Archmage-only quest grant is not a campaign-wide optional source.
        self.assertNotIn("spell/storm", optional)
        self.assertEqual(
            self.category_by_id["spell/storm"]["sourceKinds"], ["class"]
        )
        # Categories no evolution grants stay ungated.
        self.assertNotIn("eligibility", optional["wild-gift/antimagic"])

    def test_common_masteries_include_t14_values_and_one(self) -> None:
        self.assertEqual(
            self.category_by_id["celestial/chants"]["commonMasteries"],
            [1.0, 1.2, 1.3],
        )
        for category in self.catalog["categories"]:
            masteries = category["commonMasteries"]
            self.assertIn(1.0, masteries)
            self.assertEqual(masteries, sorted(set(masteries)))

    def test_prodigy_grants_merge_and_stay_resolvable(self) -> None:
        by_id = {prodigy["id"]: prodigy for prodigy in self.catalog["prodigies"]}
        fallen = by_id["T_FALLEN"]
        self.assertEqual(fallen["grantedTalents"], ["T_DIRGE_ACOLYTE", "T_SELF_SACRIFICE"])
        self.assertIn("celestial/dark-sun", fallen["grantedCategories"])
        self.assertNotIn("grantedTalents", by_id["T_ADEPT"])
        self.assertNotIn("grantedCategories", by_id["T_ADEPT"])
        self.assertEqual(by_id["T_HIGH_THAUMATURGIST"]["classEvolution"], "Archmage")
        self.assertEqual(by_id["T_FALLEN"]["classEvolution"], "Sun Paladin")
        # Race evolutions are not class-gated.
        self.assertNotIn("classEvolution", by_id["T_LICH"])
        for prodigy in self.catalog["prodigies"]:
            for talent_id in prodigy.get("grantedTalents", []):
                self.assertIn(talent_id, self.talent_ids)
            for category_id in prodigy.get("grantedCategories", []):
                self.assertIn(category_id, self.category_by_id)

    def test_all_four_orbs_present_with_carrier_stats(self) -> None:
        items = {item["id"]: item for item in self.catalog["permanentItems"]}
        self.assertEqual(
            set(items),
            {"ORB_UNDEATH", "ORB_DRAGON", "ORB_ELEMENTS", "ORB_DESTRUCTION"},
        )
        self.assertEqual(items["ORB_UNDEATH"]["carrierStats"], {"dex": 6.0})
        self.assertEqual(items["ORB_DRAGON"]["carrierStats"], {"cun": 6.0})
        self.assertEqual(items["ORB_ELEMENTS"]["carrierStats"], {"mag": 6.0})
        self.assertEqual(items["ORB_DESTRUCTION"]["carrierStats"], {"str": 6.0})

    def test_all_permanent_actions_present(self) -> None:
        ids = [action["id"] for action in self.catalog["permanentActions"]]
        self.assertEqual(sorted(ids), sorted(builder_catalog.PERMANENT_ACTION_IDS))

    def test_catalog_lists_twelve_elixir_actions(self) -> None:
        ids = [
            action["id"]
            for action in self.catalog["permanentActions"]
            if action["id"].startswith("elixir_")
        ]
        self.assertEqual(len(ids), 12)
        self.assertEqual(ids, sorted(ids))

    def test_stable_ordering(self) -> None:
        self.assertEqual(
            [entry["id"] for entry in self.catalog["campaigns"]], ["Maj'Eyal", "Orcs"]
        )
        for key in (
            "talents",
            "prodigies",
            "optionalCategories",
            "permanentItems",
            "permanentActions",
        ):
            ids = [entry["id"] for entry in self.catalog[key]]
            self.assertEqual(ids, sorted(ids), key)

        # Categories keep the engine's talent-type load order, which is the
        # order the in-game level-up and character sheets use.
        self.assertEqual(
            [entry["id"] for entry in self.catalog["categories"]][:3],
            ["base/class", "base/race", "inscriptions/infusions"],
        )
        combat = self.category_by_id["technique/combat-training"]
        self.assertEqual(
            combat["talentIds"][:3],
            ["T_THICK_SKIN", "T_ARMOUR_TRAINING", "T_LIGHT_ARMOUR_TRAINING"],
        )
        talents = {talent["id"]: talent for talent in self.catalog["talents"]}
        self.assertTrue(
            talents["T_LIGHT_ARMOUR_TRAINING"]["levelup_screen_break_line"]
        )
        # `no_unlearn_last` is absolute: the generated catalog must preserve it
        # for both class-granted and psionic talents.
        self.assertTrue(talents["T_ARMOUR_TRAINING"]["no_unlearn_last"])
        self.assertTrue(talents["T_SOLIPSISM"]["no_unlearn_last"])
        for key, child_key in (("races", "subraces"), ("classes", "subclasses")):
            names = [entry["name"] for entry in self.catalog[key]]
            self.assertEqual(names, sorted(names), key)
            for entry in self.catalog[key]:
                children = [child["name"] for child in entry[child_key]]
                self.assertEqual(children, sorted(children), f"{key}.{child_key}")
        for category in self.catalog["categories"]:
            source_names = list(category["sourceKinds"])
            expected = [
                kind
                for kind in builder_catalog.SOURCE_KIND_ORDER
                if kind in source_names
            ]
            self.assertEqual(source_names, expected)

    def test_empty_worker_maps_are_normalized(self) -> None:
        raw = copy.deepcopy(self.fixture)
        child = raw["races"][0]["subraces"][0]
        child["stats"] = []
        child["unlockable_talents_types"] = []
        child["descriptorChoices"] = []

        merged = builder_catalog.merge_catalog(
            raw, self.data, generated_at=self.fixture["generatedAt"]
        )
        child = merged["races"][0]["subraces"][0]
        self.assertEqual(child["stats"], {})
        self.assertEqual(child["unlockable_talents_types"], {})
        self.assertEqual(child["descriptorChoices"], {})

    def test_unknown_dlc_is_absent_without_dangling_references(self) -> None:
        reduced = copy.deepcopy(self.fixture)
        reduced["categories"] = [
            category
            for category in reduced["categories"]
            if category["id"] != "celestial/chants"
        ]
        merged = builder_catalog.merge_catalog(
            reduced, self.data, generated_at="2026-11-29T00:00:00Z"
        )
        optional = {entry["id"] for entry in merged["optionalCategories"]}
        self.assertNotIn("celestial/chants", optional)
        self.assertIn("wild-gift/antimagic", optional)
        self.assertEqual(len(merged["categories"]), len(reduced["categories"]))

    def test_unknown_grant_targets_are_dropped(self) -> None:
        reduced = copy.deepcopy(self.fixture)
        reduced["categories"] = [
            category
            for category in reduced["categories"]
            if category["id"] != "spell/thaumaturgy"
        ]
        merged = builder_catalog.merge_catalog(
            reduced, self.data, generated_at="2026-11-29T00:00:00Z"
        )
        prodigy = next(
            entry for entry in merged["prodigies"] if entry["id"] == "T_HIGH_THAUMATURGIST"
        )
        self.assertNotIn("grantedCategories", prodigy)

    def test_merge_is_idempotent(self) -> None:
        again = builder_catalog.merge_catalog(
            self.catalog, self.data, generated_at=self.catalog["generatedAt"]
        )
        self.assertEqual(builder_catalog.canonical_json(again), FIXTURE_PATH.read_bytes())


class ServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture = load_fixture()
        self.data = builder_catalog.load_builder_data()
        self.generated_at = self.fixture["generatedAt"]

    def test_repeated_calls_are_byte_identical(self) -> None:
        worker = FakeWorker(self.fixture)
        times = iter(["2026-11-29T00:00:00Z", "2027-01-01T00:00:00Z"])
        service = builder_catalog.CatalogService(
            worker, data_dir=None, clock=lambda: next(times)
        )
        first = service.get()
        second = service.get()
        self.assertEqual(first.body, second.body)
        self.assertEqual(first.etag, second.etag)
        self.assertEqual(first.status, 200)
        self.assertEqual(second.status, 200)
        self.assertEqual(len(worker.requests), 2)

    def test_fixture_matches_service_body(self) -> None:
        worker = FakeWorker(self.fixture)
        service = builder_catalog.CatalogService(
            worker, clock=lambda: self.generated_at
        )
        result = service.get()
        self.assertEqual(result.body, FIXTURE_PATH.read_bytes())
        self.assertEqual(
            result.etag,
            '"' + __import__("hashlib").sha256(result.body).hexdigest() + '"',
        )

    def test_etag_revalidation_returns_304(self) -> None:
        worker = FakeWorker(self.fixture)
        service = builder_catalog.CatalogService(
            worker, clock=lambda: self.generated_at
        )
        result = service.get()
        self.assertEqual(result.headers["Content-Length"], str(len(result.body)))
        for candidate in (result.etag, f"W/{result.etag}", result.etag + ", \"other\""):
            not_modified = service.get(if_none_match=candidate)
            self.assertEqual(not_modified.status, 304)
            self.assertEqual(not_modified.body, b"")
            self.assertEqual(not_modified.headers["Content-Length"], "0")
            self.assertEqual(not_modified.headers["ETag"], result.etag)
        self.assertEqual(service.get(if_none_match='"stale"').status, 200)

    def test_worker_failure_is_typed(self) -> None:
        service = builder_catalog.CatalogService(
            FakeWorker(self.fixture, error="worker down")
        )
        with self.assertRaises(builder_catalog.CatalogError) as raised:
            service.get()
        self.assertEqual(raised.exception.code, "engine_offline")

    def test_headers_are_cache_friendly(self) -> None:
        worker = FakeWorker(self.fixture)
        service = builder_catalog.CatalogService(
            worker, clock=lambda: self.generated_at
        )
        headers = service.get().headers
        self.assertEqual(headers["Cache-Control"], builder_catalog.CACHE_CONTROL)
        self.assertEqual(headers["Content-Type"], "application/json; charset=utf-8")
        self.assertEqual(headers["Access-Control-Allow-Origin"], "*")
        self.assertIn("max-age=300", headers["Cache-Control"])


if __name__ == "__main__":
    unittest.main()
