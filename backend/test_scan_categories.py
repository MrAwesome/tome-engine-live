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
        write(
            data / "chats/assassin-lord.lua",
            """
            local function grant(p)
                p:learnTalentType("cunning/poisons", true)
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
                on_learn = function(self, t) self:learnTalentType("spell/thaumaturgy", true) end,
            }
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
        write(
            self.root / "game/addons/tome-orcs/tome-orcs/data/quests/storm.lua",
            """
            local function grant(p) p:learnTalentType("spell/storm", true) end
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
        self.assertEqual(by_id["spell/storm"]["campaigns"], ["Orcs"])

        # A starting tree is not optional unless another source unlocks it.
        self.assertNotIn("technique/combat-training", by_id)
        self.assertIn("wild-gift/fungus", by_id)

        for entry in optional["categories"]:
            self.assertIn(entry["source"], scan_categories.SOURCE_ORDER)
            for campaign in entry["campaigns"]:
                self.assertIn(campaign, {"Maj'Eyal", "Orcs"})

        for values in masteries["masteries"].values():
            self.assertIn(1.0, values)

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


class CheckedInDataTests(unittest.TestCase):
    def test_checked_in_outputs_cover_known_samples(self) -> None:
        optional = json.loads((DATA_DIR / "optional_categories.json").read_text(encoding="utf-8"))
        masteries = json.loads((DATA_DIR / "category_masteries.json").read_text(encoding="utf-8"))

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


if __name__ == "__main__":
    unittest.main()
