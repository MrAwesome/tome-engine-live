"""Tests for the optional-category and mastery scanner."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

import scan_categories  # noqa: E402


DATA_DIR = Path(__file__).with_name("data")
CATALOG_PATH = Path(__file__).with_name("fixtures") / "catalog.json"


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


class SyntheticEngineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        data = self.root / "game/modules/tome/data"

        write(
            data / "birth/classes/test.lua",
            """
            newBirthDescriptor{
                name = "Test",
                talents_types = {
                    ["technique/combat-training"] = {true, 0.1},
                },
                unlockable_talents_types = {
                    ["wild-gift/fungus"] = {false, 0.3},
                },
            }
            newBirthDescriptor{
                type = "subclass",
                name = "Archmage",
                talents_types = {
                    ["spell/storm"] = {false, 0.3},
                },
            }
            newBirthDescriptor{
                type = "subclass",
                name = "Rogue",
                talents_types = {
                    ["cunning/poisons"] = {false, 0.3},
                },
            }
            newBirthDescriptor{
                type = "subclass",
                name = "Marauder",
                talents_types = {
                    ["cunning/poisons"] = {false, 0.3},
                },
            }
            newBirthDescriptor{
                type = "subclass",
                name = "Shadowblade",
                talents_types = {
                    ["cunning/poisons"] = {false, 0.3},
                },
            }
            """,
        )
        write(
            data / "talents/gifts/gifts.lua",
            """
            newTalentType{ type="wild-gift/antimagic", name = _t("antimagic", "talent type"),
                description = _t"The way to combat magic." }
            newTalentType{ type="wild-gift/fungus", name = _t("fungus", "talent type"),
                description = _t"Fungal healing." }
            """,
        )
        write(
            data / "quests/antimagic.lua",
            """
            local function grant(p)
                p:learnTalentType("wild-gift/antimagic", true)
                p:setTalentTypeMastery("wild-gift/antimagic", 1.3)
            end
            """,
        )
        write(
            data / "chats/myssil.lua",
            """
            local function grant(player)
                player:learnTalentType("wild-gift/fungus", true)
            end
            """,
        )
        # Real chat shape: Rogue / Marauder|Shadowblade / else.  Poisons is
        # only granted in the ``else`` branch, which covers the complement of
        # the named subclasses (every other character).  All three named
        # classes own the tree, but that says nothing about the complement, so
        # the entry must still survive; the earlier union attribution dropped
        # it.
        write(
            data / "chats/assassin-lord.lua",
            """
            local function grant(p)
                if p.descriptor.subclass == "Rogue" then
                    p:learnTalentType("wild-gift/fungus", true)
                elseif p.descriptor.subclass == "Marauder" or p.descriptor.subclass == "Shadowblade" then
                    p:learnTalentType("wild-gift/fungus", true)
                else
                    p:learnTalentType("cunning/poisons", true)
                end
            end
            """,
        )
        write(
            data / "talents/uber/cun.lua",
            """
            newTalentType{ type="spell/thaumaturgy", name = _t("thaumaturgy", "talent type"),
                description = _t"The pinnacle of spellcasting." }
            newTalent{ name = "High Thaumaturgist", type = {"uber/cunning", 1},
                info = function(self, t) return "x" end,
                on_learn = function(self, t)
                    self:learnTalentType("spell/thaumaturgy", true)
                    self:learnTalentType("undead/lich", true)
                end,
            }
            """,
        )
        write(
            data / "talents/uber/wil-evolution.lua",
            """
            uberTalent{
                name = "Fallen Test",
                is_class_evolution = "Sun Paladin",
                on_learn = function(self, t)
                    t.learnAndMaster(self, "cursed/bloodstained", true, 1.3)
                    self:learnTalentType("celestial/dark-sun", true)
                end,
            }
            """,
        )
        write(
            data / "talents/uber/str-evolution.lua",
            """
            uberTalent{
                name = "Avatar Test",
                is_class_evolution = "Sun Paladin",
                on_learn = function(self, t)
                    self:applyBranding()
                end,
            }
            -- A grant after the last evolution table must not be attributed
            -- to it.
            local function later(p)
                p:learnTalentType("spell/later", true)
            end
            """,
        )
        write(
            self.root / "game/modules/tome/class/EscortRewards.lua",
            """
            function _M:listRewards()
                local reward_types = {
                    alchemy = {
                        types = {
                            ["spell/staff-combat"] = 1.0,
                        },
                    },
                }
                return reward_types
            end
            """,
        )
        # Class-guarded quest grant: Archmage already owns spell/storm, so this
        # must not become a campaign-wide optional category.
        write(
            self.root / "game/addons/tome-orcs/tome-orcs/data/quests/storm.lua",
            """
            local function grant(p)
                if p.descriptor.subclass == "Archmage" then
                    if p:knowTalentType("spell/storm") == nil then
                        p:learnTalentType("spell/storm", false)
                        p:setTalentTypeMastery("spell/storm", 1.3)
                    end
                end
            end
            """,
        )

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_known_samples_sources_and_campaigns(self) -> None:
        optional, masteries = scan_categories.scan_engine(self.root)
        by_id = {entry["id"]: entry for entry in optional["categories"]}

        self.assertEqual(by_id["wild-gift/antimagic"]["source"], "optional-quest")
        self.assertEqual(by_id["wild-gift/fungus"]["source"], "optional-trainer")
        self.assertEqual(by_id["cunning/poisons"]["source"], "optional-trainer")
        self.assertEqual(by_id["spell/thaumaturgy"]["source"], "optional-prodigy")
        self.assertEqual(by_id["spell/staff-combat"]["source"], "optional-escort")

        # A starting tree is not optional unless another source unlocks it.
        self.assertNotIn("technique/combat-training", by_id)
        self.assertIn("wild-gift/fungus", by_id)

        for entry in optional["categories"]:
            self.assertIn(entry["source"], scan_categories.SOURCE_ORDER)
            for campaign in entry["campaigns"]:
                self.assertIn(campaign, {"Maj'Eyal", "Orcs"})

        for values in masteries["masteries"].values():
            self.assertIn(1.0, values)

    def test_class_guarded_grants_are_skipped_with_a_warning(self) -> None:
        optional, masteries = scan_categories.scan_engine(self.root)
        by_id = {entry["id"]: entry for entry in optional["categories"]}

        self.assertNotIn("spell/storm", by_id)
        # The class-owned tree still carries the mastery, so nothing is lost.
        self.assertEqual(masteries["masteries"]["spell/storm"], [1.0, 1.3])
        self.assertIn(
            "ignored class-guarded grant: spell/storm in "
            "game/addons/tome-orcs/tome-orcs/data/quests/storm.lua",
            optional["warnings"],
        )
        self.assertEqual(optional["warnings"], sorted(optional["warnings"]))

    def test_else_branch_masks_the_guard(self) -> None:
        optional, _ = scan_categories.scan_engine(self.root)
        by_id = {entry["id"]: entry for entry in optional["categories"]}

        # ``else`` is the complement of Rogue/Marauder/Shadowblade.  All three
        # own poisons, which would have dropped the grant under union
        # attribution; the else branch masks the guard instead.
        self.assertEqual(by_id["cunning/poisons"]["source"], "optional-trainer")
        for warning in optional["warnings"]:
            self.assertNotIn("cunning/poisons", warning)

    def test_evolution_categories_carry_the_birth_descriptor(self) -> None:
        optional, _ = scan_categories.scan_engine(self.root)
        by_id = {entry["id"]: entry for entry in optional["categories"]}

        self.assertEqual(by_id["cursed/bloodstained"]["eligibility"], "Sun Paladin")
        self.assertEqual(by_id["celestial/dark-sun"]["eligibility"], "Sun Paladin")
        # A class evolution with no granted categories adds no eligibility.
        self.assertNotIn("eligibility", by_id["spell/thaumaturgy"])
        # Curated allowlist for the function-valued race evolution.
        self.assertEqual(by_id["undead/lich"]["eligibility"], "Lich")

    def test_grants_after_the_last_evolution_are_not_attributed(self) -> None:
        optional, _ = scan_categories.scan_engine(self.root)
        by_id = {entry["id"]: entry for entry in optional["categories"]}

        self.assertIn("spell/later", by_id)
        self.assertNotIn("eligibility", by_id["spell/later"])

    def test_scan_is_deterministic(self) -> None:
        first = scan_categories.scan_engine(self.root)
        second = scan_categories.scan_engine(self.root)
        self.assertEqual(
            scan_categories.canonical_json(first[0]),
            scan_categories.canonical_json(second[0]),
        )
        self.assertEqual(
            scan_categories.canonical_json(first[1]),
            scan_categories.canonical_json(second[1]),
        )


class InternalTalentScanTests(unittest.TestCase):
    def test_ids_referenced_by_categories_but_missing_from_talents(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "catalog.json"
            write(
                path,
                json.dumps(
                    {
                        "categories": [
                            {"id": "spell/fire", "talentIds": ["T_FLAME", "T_INTERNAL"]},
                            {"id": "misc/objects", "talentIds": ["T_OBJECT"]},
                        ],
                        "talents": [
                            {"id": "T_FLAME", "name": "Flame"},
                            {"id": "T_UNUSED", "name": "Unused"},
                        ],
                    }
                ),
            )
            result = scan_categories.scan_internal_talents(path)

        self.assertEqual(result["schema"], scan_categories.SCHEMA)
        self.assertEqual(result["talents"], ["T_INTERNAL", "T_OBJECT"])
        self.assertEqual(result["warnings"], [])


class CheckedInDataTests(unittest.TestCase):
    def test_checked_in_outputs_cover_known_samples(self) -> None:
        optional = json.loads(
            (DATA_DIR / "optional_categories.json").read_text(encoding="utf-8")
        )
        masteries = json.loads(
            (DATA_DIR / "category_masteries.json").read_text(encoding="utf-8")
        )

        by_id = {entry["id"]: entry for entry in optional["categories"]}
        for category in (
            "wild-gift/antimagic",
            "wild-gift/fungus",
            "cunning/poisons",
            "spell/thaumaturgy",
        ):
            self.assertIn(category, by_id)
            self.assertIn(1.0, masteries["masteries"][category])

        for values in masteries["masteries"].values():
            self.assertIn(1.0, values)
            self.assertEqual(values, sorted(set(values)))

        # The Archmage-only quest grant is dropped, but its class mastery is
        # carried over from birth data instead of disappearing silently.
        self.assertNotIn("spell/storm", by_id)
        self.assertEqual(masteries["masteries"]["spell/storm"], [1.0, 1.3])
        # A multi-subclass guard that not every named class owns keeps poisons.
        self.assertEqual(by_id["cunning/poisons"]["source"], "optional-trainer")

    def test_checked_in_evolution_eligibility(self) -> None:
        optional = json.loads(
            (DATA_DIR / "optional_categories.json").read_text(encoding="utf-8")
        )
        by_id = {entry["id"]: entry for entry in optional["categories"]}

        expected = {
            "cursed/bloodstained": "Sun Paladin",
            "cursed/crimson-templar": "Sun Paladin",
            "cursed/gloom": "Sun Paladin",
            "cursed/hatred": "Sun Paladin",
            "celestial/dark-sun": "Sun Paladin",
            "celestial/darkside": "Sun Paladin",
            "celestial/dirge": "Sun Paladin",
            "spell/thaumaturgy": "Archmage",
            "spell/galvanic-technomancy": "Archmage",
            "spell/occult-technomancy": "Archmage",
            "spell/terrene-technomancy": "Archmage",
            "steamtech/chemistry": "Archmage",
            "steamtech/physics": "Archmage",
            "undead/lich": "Lich",
            "golem/drolem": "Alchemist",
            "golem/glass": "Alchemist",
        }
        for category, descriptor in expected.items():
            self.assertEqual(by_id[category]["eligibility"], descriptor, category)

        # Class-guarded quest grant; the Archmage class tree already has it.
        self.assertNotIn("spell/storm", by_id)
        # Entries that no evolution grants stay ungated.
        self.assertNotIn("eligibility", by_id["wild-gift/antimagic"])

    def test_checked_in_internal_talents_match_the_catalog(self) -> None:
        catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
        known = {talent["id"] for talent in catalog["talents"]}
        referenced = {
            talent_id
            for category in catalog["categories"]
            for talent_id in category["talentIds"]
        }
        expected = sorted(referenced - known)

        data = json.loads(
            (DATA_DIR / "internal_talents.json").read_text(encoding="utf-8")
        )
        self.assertEqual(data["schema"], scan_categories.SCHEMA)
        self.assertEqual(data["talents"], expected)
        self.assertEqual(data["talents"], sorted(set(data["talents"])))
        # Regression guard only: 1.7.6 currently has 249 unresolved ids.
        self.assertEqual(len(expected), 249)
        self.assertEqual(data["warnings"], [])
        self.assertEqual(
            data["talents"], scan_categories.scan_internal_talents(CATALOG_PATH)["talents"]
        )


if __name__ == "__main__":
    unittest.main()
