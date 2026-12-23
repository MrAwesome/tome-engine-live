"""Tests for the birth-doll scanner."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

import data_version  # noqa: E402
import scan_dolls  # noqa: E402

DATA_PATH = BACKEND_DIR / "data" / "birth_dolls.json"


def checked_in_fixture_version() -> str:
    return data_version.checked_in_engine_version()


def engine_root() -> Path:
    configured = os.environ.get("TOME_ROOT")
    if configured:
        return Path(configured).expanduser()
    for candidate in (Path.home() / "t-engine4", Path.home() / "code" / "t-engine4"):
        if (candidate / "game/modules/tome/data/birth").is_dir():
            return candidate
    return Path.home() / "t-engine4"


class CheckedInDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.data = json.loads(DATA_PATH.read_text(encoding="utf-8"))

    def test_shape_and_layer_order(self) -> None:
        self.assertEqual(self.data["schema"], 1)
        self.assertEqual(
            self.data["layer_order"],
            [
                "shadow",
                "base",
                "mainhand_back",
                "offhand_back",
                "feet",
                "body_lower",
                "body_upper",
                "head",
                "head_underwear",
                "hands",
                "quiver",
                "mainhand",
                "offhand",
            ],
        )
        self.assertEqual(self.data["defaults"]["shadow"], "base_shadow_01.png")
        self.assertEqual(self.data["defaults"]["base"], "base_01.png")
        self.assertNotIn("/home/", json.dumps(self.data["sources"]))
        self.assertEqual(self.data["warnings"], sorted(self.data["warnings"]))

    def test_race_doll_tables(self) -> None:
        cornac = self.data["race_dolls"]["Human"]["subraces"]["Cornac"]
        self.assertEqual(cornac["spots"], "race_human")
        self.assertFalse(cornac["sexless"])
        self.assertEqual(
            cornac["doll_tables"],
            {
                "female": "dolls_race_human_female",
                "male": "dolls_race_human_male",
            },
        )
        self.assertEqual(
            cornac["base_images"]["female"],
            [
                "player/human_female/base_shadow_01.png",
                "player/human_female/base_01.png",
                "player/human_female/lower_body_01.png",
                "player/human_female/upper_body_01.png",
            ],
        )
        self.assertEqual(
            cornac["base_images"]["male"][0],
            "player/human_male/base_shadow_01.png",
        )

    def test_sexless_races_use_all_table(self) -> None:
        ghoul = self.data["race_dolls"]["Undead"]["subraces"]["Ghoul"]
        self.assertTrue(ghoul["sexless"])
        self.assertEqual(ghoul["doll_tables"], {"all": "dolls_race_ghoul_all"})
        golem = self.data["race_dolls"]["Construct"]["subraces"]["Runic Golem"]
        self.assertTrue(golem["sexless"])
        self.assertEqual(
            golem["doll_tables"], {"all": "dolls_race_runic_golem_all"}
        )
        for race in self.data["race_dolls"].values():
            for subrace in race["subraces"].values():
                if subrace["sexless"]:
                    self.assertEqual(list(subrace["doll_tables"]), ["all"])
                else:
                    self.assertEqual(
                        sorted(subrace["doll_tables"]), ["female", "male"]
                    )

    def test_class_icon_slugs(self) -> None:
        skirmisher = self.data["class_icons"]["Skirmisher"]
        self.assertEqual(skirmisher["slug"], "skirmisher")
        self.assertEqual(skirmisher["class"], "Rogue")
        self.assertFalse(skirmisher["fallback"])
        self.assertEqual(
            skirmisher["image32"], "class-icons/skirmisher_32_bg.png"
        )
        writhing = self.data["class_icons"]["Writhing One"]
        self.assertEqual(writhing["slug"], "writhing_one")
        self.assertEqual(
            writhing["image32"], "class-icons/writhing_one_32_bg.png"
        )
        empyreal = self.data["class_icons"]["Empyreal"]
        self.assertTrue(empyreal["fallback"])
        self.assertEqual(
            empyreal["image32"], "class-icons/unknown_32_bg.png"
        )

    def test_skirmisher_draws_shield_and_sling(self) -> None:
        stack = self.data["stacks"]["Skirmisher"]["female"]
        expected = [
            "player/human_female/base_shadow_01.png",
            "player/human_female/base_01.png",
            "player/human_female/lower_body_03.png",
            "player/human_female/upper_body_29.png",
            "player/human_female/shotbag_01.png",
            "player/human_female/right_hand_02_01.png",
            "player/human_female/left_hand_10_01.png",
        ]
        self.assertEqual(stack, expected)
        self.assertIn(
            "player/human_male/left_hand_10_01.png",
            self.data["stacks"]["Skirmisher"]["male"],
        )
        self.assertIn(
            "player/human_male/right_hand_02_01.png",
            self.data["stacks"]["Skirmisher"]["male"],
        )

    def test_kits_are_resolved(self) -> None:
        unresolved = [
            warning
            for warning in self.data["warnings"]
            if "starting item not found" in warning
            or "starting item has no slot" in warning
        ]
        self.assertEqual(unresolved, [])
        for name, kit in self.data["class_equipment"].items():
            for item in kit["items"]:
                self.assertIsNotNone(item["slot"], f"{name}: {item['name']}")
        self.assertEqual(self.data["class_equipment"]["Adventurer"]["items"], [])
        self.assertEqual(
            self.data["class_equipment"]["Skirmisher"]["layers"],
            [
                {"role": "body_lower", "tile": "lower_body_03.png"},
                {"role": "body_upper", "tile": "upper_body_29.png"},
                {"role": "quiver", "tile": "shotbag_01.png"},
                {"role": "mainhand", "tile": "right_hand_02_01.png"},
                {"role": "offhand", "tile": "left_hand_10_01.png"},
            ],
        )

    def test_orphan_subraces_are_kept(self) -> None:
        self.assertIn("Lich", self.data["orphan_subraces"])
        self.assertEqual(
            self.data["orphan_subraces"]["Lich"]["doll_tables"],
            {"all": "dolls_race_skeleton_all"},
        )

    def test_stack_order_matches_layer_order(self) -> None:
        order = self.data["layer_order"]
        self.assertEqual(order, scan_dolls.LAYER_ORDER)
        for name, stack in self.data["stacks"].items():
            tile_roles = {
                layer["tile"]: layer["role"]
                for layer in self.data["class_equipment"][name]["layers"]
            }
            for sex in ("female", "male"):
                indices = []
                for image in stack[sex]:
                    relative = image.split("/", 2)[2]
                    filename = relative.rsplit("/", 1)[-1]
                    if filename == "base_shadow_01.png":
                        role = "shadow"
                    elif filename == "base_01.png":
                        role = "base"
                    elif relative in tile_roles:
                        role = tile_roles[relative]
                    elif filename == "lower_body_01.png":
                        role = "body_lower"
                    elif filename == "upper_body_01.png":
                        role = "body_upper"
                    else:
                        self.fail(f"{name}/{sex}: unexpected image {image}")
                    indices.append(order.index(role))
                self.assertEqual(
                    indices, sorted(indices), f"{name}/{sex}: {stack[sex]}"
                )
                self.assertEqual(
                    len(indices), len(set(indices)), f"{name}/{sex}: duplicate layer"
                )
                self.assertEqual(stack[sex][0].rsplit("/", 1)[-1], "base_shadow_01.png")
                self.assertEqual(stack[sex][1].rsplit("/", 1)[-1], "base_01.png")

    def test_head_underwear_follows_head_and_precedes_hands(self) -> None:
        kruk = self.data["race_dolls"]["Yeti"]["subraces"]["Kruk Yeti"]
        self.assertEqual(kruk["head_underwear"], "fur_head.png")
        self.assertEqual(kruk["lower_underwear"], "fur_legs.png")
        self.assertEqual(kruk["upper_underwear"], "fur_body.png")
        female = kruk["base_images"]["female"]
        self.assertEqual(
            [image.rsplit("/", 1)[-1] for image in female],
            [
                "base_shadow_01.png",
                "base_01.png",
                "fur_legs.png",
                "fur_body.png",
                "fur_head.png",
            ],
        )


class EngineScanTests(unittest.TestCase):
    def setUp(self) -> None:
        root = engine_root()
        if not (root / "game/modules/tome/data/birth").is_dir():
            self.skipTest(f"ToME engine not found at {root}")
        self.root = root

    def require_checked_in_engine(self) -> None:
        fixture_version = checked_in_fixture_version()
        root_version = data_version.engine_version(self.root)
        if root_version != fixture_version:
            self.skipTest(
                f"checked-in birth data targets ToME {fixture_version}; "
                f"engine root {self.root} reports {root_version}"
            )

    def test_scan_matches_checked_in_data(self) -> None:
        self.require_checked_in_engine()
        scanned = scan_dolls.scan_engine(self.root)
        current = json.loads(DATA_PATH.read_text(encoding="utf-8"))
        self.assertEqual(scanned, current)

    def test_scan_is_deterministic(self) -> None:
        first = scan_dolls.canonical_json(scan_dolls.scan_engine(self.root))
        second = scan_dolls.canonical_json(scan_dolls.scan_engine(self.root))
        self.assertEqual(first, second)
        self.require_checked_in_engine()
        self.assertEqual(first, DATA_PATH.read_bytes())

    def test_new_2_0_starting_kits_use_new_slots(self) -> None:
        scanned = scan_dolls.scan_engine(self.root)
        layer_pairs = {
            (layer["role"], layer["tile"])
            for kit in scanned["class_equipment"].values()
            for layer in kit["layers"]
        }
        has_new_kits = {
            ("hands", "hands_02.png"),
            ("mainhand", "right_2hmace_01.png"),
        }
        if not has_new_kits.issubset(layer_pairs):
            self.skipTest("pre-2.0 tree has no new starting kits")
        unresolved = [
            warning
            for warning in scanned["warnings"]
            if "starting item not found" in warning
            or "starting item has no slot" in warning
        ]
        self.assertEqual(unresolved, [])
        for layer in sorted(has_new_kits):
            self.assertIn(layer, layer_pairs)


class HelperTests(unittest.TestCase):
    def test_all_moddable_tile_slots_resolve(self) -> None:
        cases = {
            "cloak": ("cloak_%s_07", None, None),
            "massive": ("upper_body_20", "lower_body_09", None),
            "leather_boots": ("feet_04", None, None),
            "gloves": ("hands_02", None, None),
            "wizard_hat": ("head_21", None, None),
            "trident": ("%s_hand_13_01", None, None),
            "whip": ("%s_hand_09", None, None),
            "2hmace": ("%s_2hmace_01", None, None),
            "leather_cap": ("head_03", None, None),
            "mummy_wrapping": ("special/mummy_wrappings", None, None),
            "gembag": ("gembag_01", None, None),
            "steamgun": (
                "%s_steamgun_front_iron",
                None,
                "%s_steamgun_back_iron",
            ),
            "leather_hat": ("gunslinger_hat_rough", None, None),
        }
        for slot, (main, lower, back) in cases.items():
            entries = {
                "moddable_tile": f'resolvers.moddable_tile("{slot}")',
                "slot": '"MAINHAND"',
            }
            if slot in ("steamgun", "leather_hat"):
                entries["moddable_tile"] = (
                    f'resolvers.orcs_moddable_tile("{slot}")'
                )
            resolved = scan_dolls._resolve_entity(entries, {})
            self.assertEqual(resolved["tile"], main, slot)
            self.assertEqual(resolved["tile2"], lower, slot)
            self.assertEqual(resolved["tile_back"], back, slot)

    def test_slot_material_levels_and_formatting(self) -> None:
        entries = {
            "moddable_tile": 'resolvers.moddable_tile("leather_cap")',
            "material_level": "5",
            "slot": '"HEAD"',
        }
        resolved = scan_dolls._resolve_entity(entries, {})
        self.assertEqual(resolved["tile"], "head_20")
        self.assertEqual(
            scan_dolls._format_tile("%s_hand_09", "left"), "left_hand_09"
        )

    def test_source_files_follow_flat_and_nested_addon_layouts(self) -> None:
        with tempfile.TemporaryDirectory(prefix="dolls-sources-") as tmp:
            root = Path(tmp)
            core = root / "game/modules/tome/resolvers.lua"
            core.parent.mkdir(parents=True)
            core.write_text(
                "function resolvers.calc.moddable_tile(t, e) end\n",
                encoding="utf-8",
            )
            core_attachments = (
                root / "game/modules/tome/data/gfx/shockbolt/attachements.lua"
            )
            core_attachments.parent.mkdir(parents=True)
            core_attachments.write_text("dolls = {}\n", encoding="utf-8")

            flat = root / "game/addons/tome-flat"
            (flat / "data").mkdir(parents=True)
            (flat / "data/resolvers.lua").write_text(
                "function resolvers.calc.orcs_moddable_tile(t, e) end\n",
                encoding="utf-8",
            )
            flat_attachments = flat / "overload/data/gfx/shockbolt"
            flat_attachments.mkdir(parents=True)
            (flat_attachments / "attachements-flat.lua").write_text(
                "dolls = {}\n", encoding="utf-8"
            )

            nested = root / "game/addons/tome-old/tome-old"
            (nested / "data").mkdir(parents=True)
            (nested / "data/resolvers.lua").write_text(
                "function resolvers.calc.moddable_tile(t, e) end\n",
                encoding="utf-8",
            )
            nested_attachments = nested / "overload/data/gfx/shockbolt"
            nested_attachments.mkdir(parents=True)
            (nested_attachments / "attachements-old.lua").write_text(
                "dolls = {}\n", encoding="utf-8"
            )

            wrapper = root / "game/addons/tome-wrapper/data"
            wrapper.mkdir(parents=True)
            (wrapper / "resolvers.lua").write_text(
                "function resolvers.calc.wrapper_replacer(t, e) end\n",
                encoding="utf-8",
            )

            self.assertEqual(
                scan_dolls._resolver_source_files(root),
                [
                    "game/modules/tome/resolvers.lua",
                    "game/addons/tome-flat/data/resolvers.lua",
                    "game/addons/tome-old/tome-old/data/resolvers.lua",
                ],
            )
            self.assertEqual(
                scan_dolls._attachment_source_files(root),
                [
                    "game/modules/tome/data/gfx/shockbolt/attachements.lua",
                    "game/addons/tome-flat/overload/data/gfx/shockbolt/"
                    "attachements-flat.lua",
                    "game/addons/tome-old/tome-old/overload/data/gfx/shockbolt/"
                    "attachements-old.lua",
                ],
            )

    def test_slug_matches_birther(self) -> None:
        self.assertEqual(
            scan_dolls._ICON_SLUG.sub("_", "Writhing One".lower()),
            "writhing_one",
        )
        self.assertEqual(
            scan_dolls._ICON_SLUG.sub("_", "Sun Paladin".lower()),
            "sun_paladin",
        )

    def test_tile_formatting(self) -> None:
        self.assertEqual(
            scan_dolls._format_tile("%s_hand_10_01", "left"), "left_hand_10_01"
        )
        self.assertEqual(scan_dolls._format_tile("shotbag_01", "left"), "shotbag_01")

    def test_truthy(self) -> None:
        self.assertTrue(scan_dolls._truthy("1"))
        self.assertTrue(scan_dolls._truthy("true"))
        self.assertFalse(scan_dolls._truthy("false"))
        self.assertFalse(scan_dolls._truthy(None))

    def test_full_stack_places_head_underwear_between_head_and_hands(self) -> None:
        subrace = {
            "moddable_tile": {"female": "human_female", "male": "human_male"},
            "base_image": "base_01.png",
            "nude": False,
            "lower_underwear": "lower_body_01.png",
            "upper_underwear": "upper_body_01.png",
            "head_underwear": "fur_head.png",
        }
        hands_only = [{"role": "hands", "tile": "hands_03.png"}]
        stack = scan_dolls._full_stack(subrace, hands_only, "female")
        names = [image.rsplit("/", 1)[-1] for image in stack]
        self.assertIn("fur_head.png", names)
        self.assertLess(names.index("fur_head.png"), names.index("hands_03.png"))
        self.assertGreater(names.index("fur_head.png"), names.index("upper_body_01.png"))

        with_head = [{"role": "head", "tile": "head_05.png"}]
        head_stack = scan_dolls._full_stack(subrace, with_head, "female")
        self.assertNotIn(
            "fur_head.png", [image.rsplit("/", 1)[-1] for image in head_stack]
        )

    def test_full_stack_keeps_contract_order(self) -> None:
        subrace = {
            "moddable_tile": {"female": "human_female", "male": "human_male"},
            "base_image": "base_01.png",
            "nude": False,
            "lower_underwear": "lower_body_01.png",
            "upper_underwear": "upper_body_01.png",
            "head_underwear": None,
        }
        layers = [
            {"role": "mainhand_back", "tile": "right_steamsaw_back_iron.png"},
            {"role": "offhand_back", "tile": "left_steamsaw_back_iron.png"},
            {"role": "feet", "tile": "feet_06.png"},
            {"role": "body_lower", "tile": "lower_body_16.png"},
            {"role": "body_upper", "tile": "upper_body_25.png"},
            {"role": "hands", "tile": "hands_03.png"},
            {"role": "quiver", "tile": "shotbag_01.png"},
            {"role": "mainhand", "tile": "right_hand_02_01.png"},
            {"role": "offhand", "tile": "left_hand_10_01.png"},
        ]
        names = [
            image.rsplit("/", 1)[-1]
            for image in scan_dolls._full_stack(subrace, layers, "female")
        ]
        self.assertEqual(
            names,
            [
                "base_shadow_01.png",
                "base_01.png",
                "right_steamsaw_back_iron.png",
                "left_steamsaw_back_iron.png",
                "feet_06.png",
                "lower_body_16.png",
                "upper_body_25.png",
                "hands_03.png",
                "shotbag_01.png",
                "right_hand_02_01.png",
                "left_hand_10_01.png",
            ],
        )


if __name__ == "__main__":
    unittest.main()
