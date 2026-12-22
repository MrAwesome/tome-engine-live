"""Tests for the production builder snapshot endpoint.

The unit tests use a fake worker and the checked-in fixture.  One optional
integration test drives the real Lua worker when ``TOME_ENGINE_TESTS=1`` and a
prepared ``backend/.runtime`` tree is present; it proves the replay restores
``game.player`` and that ``T_FLAME`` still renders afterwards.
"""

from __future__ import annotations

import copy
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

import builder_snapshot  # noqa: E402

FIXTURE_PATH = BACKEND_DIR / "fixtures" / "snapshot-late.json"
RUNTIME_DIR = BACKEND_DIR / ".runtime"
WORKER_PATH = BACKEND_DIR / "lua" / "worker.lua"


def load_fixture() -> dict:
    return json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))


def character_doc() -> dict:
    return {
        "schema": 1,
        "id": "00000000-0000-4000-8000-000000000003",
        "name": "Snapshot Tester",
        "origin": "new",
        "identity": {
            "race": "Human",
            "subrace": "Cornac",
            "class": "Adventurer",
            "subclass": "Adventurer",
            "sex": "Female",
        },
        "campaign": {
            "world": "Maj'Eyal",
            "difficulty": "Insane",
            "permadeath": "Roguelike",
        },
        "level": 50,
        "base": {
            "stats": {"str": 12, "dex": 12, "mag": 12, "wil": 12, "cun": 12, "con": 12},
            "inc_stats": {},
            "talents": {"T_SHOOT": 1},
            "talents_types": {
                "technique/combat-training": {"known": True, "mastery": 1.0}
            },
            "permanent_items": [],
        },
        "ops": [],
        "overrides": {"derived": {}, "effective_levels": {}, "mastery": {}},
        "pools": {"mode": "computed", "manual": {}},
        "toggles": {
            "adept": False,
            "adept_passive_fix": True,
            "antimagic": False,
            "antimagic_adept": False,
            "christmas": False,
            "writhing_ring": False,
            "heart": "none",
            "elixir_focus": False,
            "elixir_foundations": False,
            "elixir_brawn": False,
            "elixir_stoneskin": False,
            "elixir_fox": False,
            "elixir_avoidance": False,
            "elixir_precision": False,
            "elixir_mysticism": False,
            "elixir_savior": False,
            "elixir_mastery": False,
            "elixir_explosive_force": False,
            "elixir_serendipity": False,
        },
    }


class FakeWorker:
    def __init__(self, result: dict, *, code: str = "snapshot_error", error: str = "boom") -> None:
        self.result = result
        self.code = code
        self.error = error
        self.requests: list[dict] = []
        self.fail = False

    def __call__(self, request: dict) -> dict:
        self.requests.append(copy.deepcopy(request))
        if self.fail:
            return {"ok": False, "error": self.error, "code": self.code}
        return {"ok": True, "result": copy.deepcopy(self.result)}


class ValidationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.doc = character_doc()

    def test_accepts_the_contract_character(self) -> None:
        clean = builder_snapshot.validate_character_doc(self.doc)
        self.assertEqual(clean["schema"], 1)
        self.assertEqual(clean["level"], 50)
        self.assertEqual(clean["base"]["talents"], {"T_SHOOT": 1})

    def test_schema_must_be_one(self) -> None:
        doc = copy.deepcopy(self.doc)
        doc["schema"] = 2
        with self.assertRaises(builder_snapshot.SnapshotValidationError):
            builder_snapshot.validate_character_doc(doc)

    def test_level_is_bounded_and_integral(self) -> None:
        for level in (0, -1, 101, 12.5, "12", True):
            doc = copy.deepcopy(self.doc)
            doc["level"] = level
            with self.assertRaises(builder_snapshot.SnapshotValidationError):
                builder_snapshot.validate_character_doc(doc)

    def test_identity_and_campaign_enums(self) -> None:
        doc = copy.deepcopy(self.doc)
        doc["identity"]["sex"] = "Other"
        with self.assertRaises(builder_snapshot.SnapshotValidationError):
            builder_snapshot.validate_character_doc(doc)

        doc = copy.deepcopy(self.doc)
        doc["campaign"]["world"] = "Other"
        with self.assertRaises(builder_snapshot.SnapshotValidationError):
            builder_snapshot.validate_character_doc(doc)

    def test_unknown_stat_key_is_rejected(self) -> None:
        doc = copy.deepcopy(self.doc)
        doc["base"]["stats"]["luck"] = 1
        with self.assertRaises(builder_snapshot.SnapshotValidationError):
            builder_snapshot.validate_character_doc(doc)

    def test_base_keeps_optional_healing_factor(self) -> None:
        doc = copy.deepcopy(self.doc)
        doc["base"]["healing_factor"] = 1.25
        clean = builder_snapshot.validate_character_doc(doc)
        self.assertEqual(clean["base"]["healing_factor"], 1.25)

        doc["base"]["healing_factor"] = True
        with self.assertRaises(builder_snapshot.SnapshotValidationError):
            builder_snapshot.validate_character_doc(doc)

    def test_player_override_accepts_known_attributes(self) -> None:
        doc = copy.deepcopy(self.doc)
        doc["overrides"]["player"] = {"life_regen": 1.5, "max_life": 900}
        doc["ops"] = [
            {"op": "set_override", "target": "player", "id": "life_regen", "value": 2},
            {"op": "clear_override", "target": "player", "id": "life_regen"},
        ]
        clean = builder_snapshot.validate_character_doc(doc)
        self.assertEqual(
            clean["overrides"]["player"], {"life_regen": 1.5, "max_life": 900}
        )
        self.assertEqual(clean["ops"][0]["target"], "player")

    def test_player_override_rejects_unknown_attributes(self) -> None:
        doc = copy.deepcopy(self.doc)
        doc["overrides"]["player"] = {"not_an_attribute": 1}
        with self.assertRaises(builder_snapshot.SnapshotValidationError):
            builder_snapshot.validate_character_doc(doc)

        doc = copy.deepcopy(self.doc)
        doc["ops"] = [
            {"op": "set_override", "target": "player", "id": "not_an_attribute", "value": 1}
        ]
        with self.assertRaises(builder_snapshot.SnapshotValidationError):
            builder_snapshot.validate_character_doc(doc)

    def test_op_shapes_are_checked(self) -> None:
        bad_ops = [
            "not an object",
            {"op": "unknown"},
            {"op": "set_stat", "stat": "luck", "value": 1, "field": "stats"},
            {"op": "set_talent", "id": "T_FLAME", "raw": -1},
            {"op": "set_mastery", "id": "spell/fire", "mastery": "1.3"},
            {"op": "permanent_action", "action": "not_an_action"},
            {"op": "set_pool_mode", "mode": "manual", "values": {"nope": 1}},
        ]
        for op in bad_ops:
            doc = copy.deepcopy(self.doc)
            doc["ops"] = [op]
            with self.subTest(op=op):
                with self.assertRaises(builder_snapshot.SnapshotValidationError):
                    builder_snapshot.validate_character_doc(doc)

    def test_all_twelve_elixir_actions_are_accepted(self) -> None:
        elixirs = [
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
        ]
        self.assertEqual(set(elixirs), {
            action for action in builder_snapshot.PERMANENT_ACTIONS
            if action.startswith("elixir_")
        })
        doc = copy.deepcopy(self.doc)
        doc["ops"] = [{"op": "permanent_action", "action": action} for action in elixirs]
        clean = builder_snapshot.validate_character_doc(doc)
        self.assertEqual([op["action"] for op in clean["ops"]], elixirs)

    def test_unknown_talent_ids_are_not_rejected(self) -> None:
        doc = copy.deepcopy(self.doc)
        doc["ops"] = [
            {"op": "learn_category", "id": "not/a-category"},
            {"op": "learn_talent", "id": "T_NOT_A_TALENT", "level": 1},
        ]
        clean = builder_snapshot.validate_character_doc(doc)
        self.assertEqual(clean["ops"][1]["id"], "T_NOT_A_TALENT")


class SnapshotFixtureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.fixture = load_fixture()
        cls.permanent_items = builder_snapshot.load_permanent_items()

    def test_fixture_is_canonical_and_idempotent(self) -> None:
        snapshot = builder_snapshot.normalise_snapshot(
            self.fixture, permanent_items=self.permanent_items
        )
        self.assertEqual(builder_snapshot.canonical_json(snapshot), FIXTURE_PATH.read_bytes())

    def test_empty_engine_maps_normalise_to_empty_objects(self) -> None:
        snapshot = copy.deepcopy(self.fixture)
        snapshot["known"]["categories"] = []
        snapshot["known"]["talents"] = []
        snapshot["effectiveLevels"] = []
        out = builder_snapshot.normalise_snapshot(
            snapshot, permanent_items=self.permanent_items
        )
        self.assertEqual(out["known"]["categories"], {})
        self.assertEqual(out["known"]["talents"], {})
        self.assertEqual(out["effectiveLevels"], {})

    def test_fixture_has_contract_pool_and_warning_fields(self) -> None:
        pools = self.fixture["pools"]
        for key in ("stats", "class", "generic", "category", "prodigy"):
            self.assertIsInstance(pools[key], int, key)
        self.assertFalse(pools["manualApplied"])
        self.assertEqual(pools["sources"]["stats"], 160)
        # Five points in Wing Buffet, one category learned, one mastery bump,
        # and the Adept prodigy are all paid for.
        self.assertEqual(pools["class"], 63 - 5)
        self.assertEqual(pools["category"], 3 - 2)
        self.assertEqual(pools["prodigy"], 2 - 1)
        self.assertIn("ringGranted", self.fixture["prodigies"])
        self.assertIsNone(self.fixture["prodigies"]["ringGranted"])

    def test_permanent_items_are_enriched_and_sorted(self) -> None:
        snapshot = copy.deepcopy(self.fixture)
        snapshot["items"]["permanent"] = [
            {"id": "ZZZ_UNKNOWN", "name": "ZZZ_UNKNOWN", "carrierStats": {}},
            {"id": "ORB_UNDEATH", "name": "ORB_UNDEATH", "carrierStats": {}},
        ]
        out = builder_snapshot.normalise_snapshot(
            snapshot, permanent_items=self.permanent_items
        )
        items = out["items"]["permanent"]
        self.assertEqual([item["id"] for item in items], ["ORB_UNDEATH", "ZZZ_UNKNOWN"])
        self.assertEqual(items[0]["name"], "Orb of Undeath (Orb of Command)")
        self.assertEqual(items[0]["carrierStats"], {"dex": 6})
        self.assertEqual(items[1]["carrierStats"], {})


class SnapshotServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture = load_fixture()
        self.worker = FakeWorker(self.fixture)
        self.service = builder_snapshot.SnapshotService(
            self.worker, permanent_items=builder_snapshot.load_permanent_items()
        )
        self.doc = character_doc()

    def test_two_calls_are_byte_identical_and_cached(self) -> None:
        first = self.service.handle({"character": self.doc})
        second = self.service.handle({"character": self.doc})
        self.assertEqual(first.status, 200)
        self.assertEqual(first.body, second.body)
        self.assertEqual(first.body, builder_snapshot.canonical_json(self.fixture))
        self.assertEqual(len(self.worker.requests), 1)
        self.assertEqual(self.worker.requests[0]["op"], "builder_snapshot")

    def test_unknown_ids_warn_with_zero_based_op_index(self) -> None:
        self.doc["ops"] = [
            {"op": "learn_category", "id": "not/a-category"},
            {"op": "learn_talent", "id": "T_NOT_A_TALENT", "level": 1},
        ]
        raw = copy.deepcopy(self.fixture)
        raw["warnings"] = [
            {
                "code": "category_unknown",
                "message": "unknown talent category not/a-category",
                "opIndex": 1,
                "categoryId": "not/a-category",
            },
            {
                "code": "talent_unknown",
                "message": "unknown talent T_NOT_A_TALENT",
                "opIndex": 2,
                "talentId": "T_NOT_A_TALENT",
            },
        ]
        self.worker.result = raw

        response = self.service.handle({"character": self.doc})
        self.assertEqual(response.status, 200)
        warnings = response.document["warnings"]
        self.assertEqual([warning["opIndex"] for warning in warnings], [0, 1])
        self.assertEqual(warnings[0]["code"], "category_unknown")
        self.assertEqual(warnings[1]["talentId"], "T_NOT_A_TALENT")
        self.assertEqual(self.worker.requests[0]["character"]["ops"][1]["id"], "T_NOT_A_TALENT")

    def test_request_wrapper_is_required(self) -> None:
        self.assertEqual(self.service.handle({}).status, 400)
        self.assertEqual(self.service.handle({"character": 3}).status, 400)

    def test_worker_failure_maps_to_503_and_bad_request_to_400(self) -> None:
        self.worker.fail = True
        self.assertEqual(self.service.handle({"character": self.doc}).status, 503)

        self.worker.code = "bad_request"
        self.assertEqual(self.service.handle({"character": self.doc}).status, 400)

    def test_worker_timeout_maps_to_504(self) -> None:
        def timeout(_request: dict) -> dict:
            raise TimeoutError("slow")

        service = builder_snapshot.SnapshotService(
            timeout, permanent_items=builder_snapshot.load_permanent_items()
        )
        self.assertEqual(service.handle({"character": self.doc}).status, 504)

    def test_worker_exception_maps_to_503(self) -> None:
        def broken(_request: dict) -> dict:
            raise RuntimeError("pipe closed")

        service = builder_snapshot.SnapshotService(
            broken, permanent_items=builder_snapshot.load_permanent_items()
        )
        response = service.handle({"character": self.doc})
        self.assertEqual(response.status, 503)
        self.assertIn(b"pipe closed", response.body)

    def test_manual_pools_are_forwarded(self) -> None:
        self.doc["pools"] = {
            "mode": "manual",
            "manual": {"stats": 7, "class": 3, "category": 0},
        }
        self.service.handle({"character": self.doc})
        forwarded = self.worker.requests[0]["character"]["pools"]
        self.assertEqual(forwarded["mode"], "manual")
        self.assertEqual(forwarded["manual"], {"stats": 7, "class": 3, "category": 0})

    def test_handle_snapshot_returns_a_json_mapping(self) -> None:
        status, body = builder_snapshot.handle_snapshot({"character": self.doc}, self.service)
        self.assertEqual(status, 200)
        self.assertEqual(body["schema"], 1)


@unittest.skipUnless(
    os.environ.get("TOME_ENGINE_TESTS") == "1",
    "set TOME_ENGINE_TESTS=1 with a prepared backend/.runtime to run the engine test",
)
class EngineSnapshotTests(unittest.TestCase):
    """Real worker: snapshot replay must leave the renderer usable."""

    @classmethod
    def setUpClass(cls) -> None:
        if not RUNTIME_DIR.is_dir():
            raise unittest.SkipTest(f"missing {RUNTIME_DIR}; run backend/start.sh once")
        env = os.environ.copy()
        env["TOME_VERSION"] = env.get("TOME_VERSION", "1.7.6")
        env["TOME_BACKEND"] = str(BACKEND_DIR / "lua")
        cls.proc = subprocess.Popen(
            [env.get("LUAJIT", "luajit"), str(WORKER_PATH)],
            cwd=str(RUNTIME_DIR),
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            bufsize=1,
        )
        assert cls.proc.stdout is not None
        while True:
            line = cls.proc.stdout.readline()
            if line == "":
                raise RuntimeError("worker exited during startup")
            if line.strip() == "READY":
                break

    @classmethod
    def tearDownClass(cls) -> None:
        if cls.proc.poll() is None:
            cls.proc.terminate()
            try:
                cls.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                cls.proc.kill()

    @classmethod
    def request(cls, payload: dict) -> dict:
        assert cls.proc.stdin is not None and cls.proc.stdout is not None
        cls.proc.stdin.write(json.dumps(payload, separators=(",", ":")) + "\n")
        cls.proc.stdin.flush()
        line = cls.proc.stdout.readline()
        if not line:
            raise RuntimeError("worker exited while handling request")
        return json.loads(line)

    def assert_flame_renders(self) -> None:
        response = self.request({"op": "describe", "id": "T_FLAME", "mastery": 1.3})
        self.assertTrue(response.get("ok"), response)
        self.assertEqual(response["talent"]["id"], "T_FLAME")

    def test_unknown_ids_warn_and_flame_still_renders(self) -> None:
        doc = character_doc()
        doc["ops"] = [
            {"op": "learn_category", "id": "not/a-category"},
            {"op": "learn_talent", "id": "T_NOT_A_TALENT", "level": 1},
        ]
        service = builder_snapshot.SnapshotService(
            self.request, permanent_items=builder_snapshot.load_permanent_items()
        )
        response = service.handle({"character": doc})
        self.assertEqual(response.status, 200, response.body)
        warnings = response.document["warnings"]
        self.assertEqual([warning["code"] for warning in warnings],
                         ["category_unknown", "talent_unknown"])
        self.assertEqual([warning["opIndex"] for warning in warnings], [0, 1])
        self.assert_flame_renders()

    def test_base_healing_factor_reaches_the_snapshot_context(self) -> None:
        doc = character_doc()
        doc["base"]["healing_factor"] = 1.25
        service = builder_snapshot.SnapshotService(
            self.request, permanent_items=builder_snapshot.load_permanent_items()
        )
        response = service.handle({"character": doc})
        self.assertEqual(response.status, 200, response.body)
        self.assertEqual(
            response.document["context"]["player"]["healing_factor"], 1.25
        )
        self.assert_flame_renders()

    def test_raw_player_attribute_overrides_reach_the_snapshot_context(self) -> None:
        doc = character_doc()
        doc["ops"] = [
            {"op": "set_override", "target": "player", "id": "life_regen", "value": 1.5},
            {"op": "set_override", "target": "player", "id": "max_life", "value": 900},
            {"op": "set_override", "target": "player", "id": "mana_regen", "value": 2},
        ]
        service = builder_snapshot.SnapshotService(
            self.request, permanent_items=builder_snapshot.load_permanent_items()
        )
        response = service.handle({"character": doc})
        self.assertEqual(response.status, 200, response.body)
        player = response.document["context"]["player"]
        self.assertEqual(player["life_regen"], 1.5)
        self.assertEqual(player["max_life"], 900)
        self.assertEqual(player["mana_regen"], 2)
        self.assert_flame_renders()

    def test_permanent_actions_update_pools_and_context(self) -> None:
        doc = character_doc()
        doc["ops"] = [
            {"op": "permanent_action", "action": "heart"},
            {"op": "permanent_action", "action": "wyrm_bile", "roll": [1, 0, 0, 0, 0, 0]},
            {"op": "permanent_action", "action": "elixir_focus"},
            {"op": "permanent_action", "action": "elixir_foundations"},
            {"op": "permanent_action", "action": "elixir_brawn"},
            {"op": "permanent_action", "action": "elixir_stoneskin"},
            {"op": "permanent_action", "action": "orb_undeath"},
        ]
        service = builder_snapshot.SnapshotService(
            self.request, permanent_items=builder_snapshot.load_permanent_items()
        )
        response = service.handle({"character": doc})
        self.assertEqual(response.status, 200, response.body)
        snapshot = response.document
        self.assertEqual(snapshot["pools"]["sources"]["stats"], 163)
        self.assertEqual(snapshot["pools"]["sources"]["class"], 66)
        self.assertEqual(snapshot["pools"]["sources"]["generic"], 47)
        self.assertEqual(snapshot["pools"]["sources"]["category"], 4)
        self.assertEqual(snapshot["context"]["player"]["stats"]["str"], 13)
        self.assertEqual(snapshot["context"]["player"]["inc_stats"]["str"], 3)
        self.assertEqual(snapshot["context"]["player"]["inc_stats"]["dex"], 6)
        self.assertEqual(snapshot["context"]["player"]["combat_armor"], 4)
        self.assertTrue(snapshot["known"]["categories"]["wild-gift/harmony"]["known"])
        self.assertIn("ORB_UNDEATH", [
            item["id"] for item in snapshot["items"]["permanent"]
        ])
        self.assert_flame_renders()

    def test_twelve_elixirs_apply_once_and_duplicates_are_noops(self) -> None:
        elixirs = [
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
        ]
        doc = character_doc()
        doc["ops"] = [
            {"op": "permanent_action", "action": action}
            for action in elixirs + elixirs
        ]
        service = builder_snapshot.SnapshotService(
            self.request, permanent_items=builder_snapshot.load_permanent_items()
        )
        response = service.handle({"character": doc})
        self.assertEqual(response.status, 200, response.body)
        snapshot = response.document
        player = snapshot["context"]["player"]
        self.assertEqual(snapshot["pools"]["sources"]["stats"], 164)
        self.assertEqual(snapshot["pools"]["sources"]["class"], 65)
        self.assertEqual(snapshot["pools"]["sources"]["generic"], 46)
        self.assertEqual(player["inc_stats"]["str"], 3)
        self.assertEqual(player["inc_stats"]["con"], 3)
        self.assertEqual(player["inc_stats"]["dex"], 3)
        self.assertEqual(player["inc_stats"]["cun"], 3)
        self.assertEqual(player["inc_stats"]["mag"], 3)
        self.assertEqual(player["inc_stats"]["wil"], 3)
        self.assertEqual(player["inc_stats"]["lck"], 5)
        self.assertEqual(player["combat_armor"], 4)
        self.assertEqual(player["combat_def"], 6)
        self.assertEqual(player["combat_physcrit"], 4)
        self.assertEqual(player["combat_spellcrit"], 4)
        self.assertEqual(player["combat_physresist"], 4)
        self.assertEqual(player["combat_spellresist"], 4)
        self.assertEqual(player["combat_mentalresist"], 4)
        self.assert_flame_renders()

    def test_replay_is_deterministic_and_error_path_restores_player(self) -> None:
        doc = character_doc()
        doc["ops"] = [
            {"op": "learn_category", "id": "wild-gift/fire-drake"},
            {"op": "learn_talent", "id": "T_WING_BUFFET", "level": 5},
        ]
        service = builder_snapshot.SnapshotService(
            self.request, permanent_items=builder_snapshot.load_permanent_items()
        )
        first = service.snapshot_bytes(doc)
        service.invalidate()
        second = service.snapshot_bytes(doc)
        self.assertEqual(first, second)

        # Force a Lua-side build error; handle() must restore game.player even
        # though Python validation never sees this request.
        broken = self.request(
            {"op": "builder_snapshot", "character": {"schema": 1, "base": 5}}
        )
        self.assertFalse(broken.get("ok"))
        self.assert_flame_renders()


if __name__ == "__main__":
    unittest.main()
