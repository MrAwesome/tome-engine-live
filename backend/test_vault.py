#!/usr/bin/env python3
"""Tests for the te4.org character vault importer."""

from __future__ import annotations

import json
import sys
import unittest
from http import HTTPStatus
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

import server  # noqa: E402
import vault  # noqa: E402

FIXTURES_DIR = BACKEND_DIR / "fixtures"
VAULT_EXAMPLE_PATH = FIXTURES_DIR / "vault-example.json"
VAULT_SHEET_FIXTURES = FIXTURES_DIR / "vault"
WINNER_EN_PATH = VAULT_SHEET_FIXTURES / "winner-en-oozemancer.html"
WINNER_JP_PATH = VAULT_SHEET_FIXTURES / "winner-jp-shadowblade.html"
WINNER_RU_PATH = VAULT_SHEET_FIXTURES / "winner-ru-bulwark.html"
VAULT_EXAMPLE_URL = (
    "https://te4.org/characters/369201/tome/"
    "557d72bc-495b-40d3-99df-549c70d55a15"
)


SAMPLE_HTML = """
<html><body>
<div id="title-container"><h2>Debuffy the level 13 Doomelf Wyrmic by
<a href="/users/gleesus">Gleesus</a></h2></div>
<div class="chardoll">
<img src="/images/gfx-tome/shockbolt/player/elf_female/base_shadow_01.png" />
<img src="/images/gfx-tome/shockbolt/player/elf_female/cloak_behind_07.png" />
<img src="/images/gfx-ashes/shockbolt/player/elf_female/demonic_01.png" />
<img src="/images/gfx-tome/shockbolt/player/elf_female/feet_06.png" />
<img src="/images/gfx-tome/shockbolt/player/elf_female/lower_body_16.png" />
<img src="/images/gfx-tome/shockbolt/player/elf_female/upper_body_25.png" />
<img src="/images/gfx-tome/shockbolt/player/elf_female/cloak_shoulder_07.png" />
<img src="/images/gfx-tome/shockbolt/player/elf_female/hair_shalore_03.png" />
<img src="/images/gfx-tome/shockbolt/player/elf_female/head_03.png" />
<img src="/images/gfx-ashes/shockbolt/player/elf_female/horns_01.png" />
<img src="/images/gfx-tome/shockbolt/player/elf_female/hands_02.png" />
<img src="/images/gfx-tome/shockbolt/player/elf_female/shotbag_02.png" />
<img src="/images/gfx-tome/shockbolt/player/elf_female/right_hand_02_02.png" />
<img src="/images/gfx-tome/shockbolt/player/elf_female/left_hand_10_01.png" />
</div>
<div class="charsheet">
<h4>Character</h4>
<table>
<tr><td>Game</td><td>Tales of Maj'Eyal: Age of Ascendancy 1.7.6</td></tr>
<tr><td>Addons</td><td>
  <div class='addon qtip-link'><div class='qtip-tooltip'>description
    <a href='https://te4.org/games/addons/tome/zomnibus' class='bb-url'>ZOmnibus Addon Pack</a>
  </div></div><a href='/games/addons/tome/test-addon'>Test Addon 1.2.3</a>
</td></tr>
<tr><td>Campaign</td><td>Maj'Eyal</td></tr>
<tr><td>Mode</td><td>Insane Roguelike</td></tr>
<tr><td>Sex</td><td>Female</td></tr>
<tr><td>Race</td><td>Doomelf</td></tr>
<tr><td>Class</td><td>Wyrmic</td></tr>
<tr><td>Level / Exp</td><td>13 / 93%</td></tr>
<tr><td>Size</td><td>較大</td></tr>
<tr><td>Antimagic</td><td>Follower</td></tr>
</table>
</div>
<div class="charsheet">
<h4>Primary Stats</h4>
<table>
<tr><td>Strength</td><td>19 (base 19)</td></tr>
<tr><td>Dexterity</td><td>13.5 (base 10)</td></tr>
<tr><td>Constitution</td><td>12 (base 11)</td></tr>
<tr><td>Magic</td><td>20 (base 14)</td></tr>
<tr><td>Willpower</td><td>39 (base 34)</td></tr>
<tr><td>Cunning</td><td>22 (base 20)</td></tr>
</table>
</div>
<div class="charsheet">
<h4>Resources</h4>
<table>
<tr><td>Life</td><td>436/500</td></tr>
<tr><td>Insanity</td><td>30/100</td></tr>
<tr><td>Healing Factor</td><td>1.0191526171258</td></tr>
<tr><td>Regeneration</td><td>3.79</td></tr>
<tr><td>Weird Addon Pool</td><td>7</td></tr>
</table>
</div>
<div class="charsheet">
<h4>Speed</h4>
<table>
<tr><td>Attack</td><td>0%</td></tr>
<tr><td>Movement</td><td>+22.6%</td></tr>
<tr><td>Global</td><td>+100%</td></tr>
</table>
</div>
<div class="charsheet">
<h4>Vision</h4>
<table>
<tr><td>Sight</td><td>10</td></tr>
<tr><td>Lite</td><td>-997</td></tr>
<tr><td>ESP Kinds</td><td>animal/canine</td></tr>
</table>
</div>
<div class="charsheet">
<h4>Offense: Mainhand</h4>
<table>
<tr><td>Damage</td><td>22</td></tr>
<tr><td>Accuracy</td><td>41</td></tr>
<tr><td>Crit Chance</td><td>11%</td></tr>
<tr><td>APR</td><td>10</td></tr>
</table>
</div>
<div class="charsheet">
<h4>Offense: Spell</h4>
<table>
<tr><td>Spellpower</td><td>22</td></tr>
<tr><td>Crit Chance</td><td>7%</td></tr>
</table>
</div>
<div class="charsheet">
<h4>Offense: Mind</h4>
<table>
<tr><td>Mindpower</td><td>41</td></tr>
<tr><td>Crit Chance</td><td>4%</td></tr>
</table>
</div>
<div class="charsheet">
<h4>Offense: Damage Bonus</h4>
<table>
<tr><td>火焰</td><td>+21%</td></tr>
<tr><td>All</td><td>+4%</td></tr>
<tr><td>Void</td><td>+5%</td></tr>
</table>
</div>
<div class="charsheet">
<h4>Offense: Damage Penetration</h4>
<table>
<tr><td>Fire</td><td>+5%</td></tr>
</table>
</div>
<div class="charsheet">
<h4>Defense: Base</h4>
<table>
<tr><td>Armour (hardiness)</td><td>69.2 (87.9%)</td></tr>
<tr><td>Defense</td><td>5</td></tr>
<tr><td>Ranged Defense</td><td>5</td></tr>
<tr><td>Fatigue</td><td>23</td></tr>
<tr><td>Physical Save</td><td>21</td></tr>
<tr><td>Spell Save</td><td>23</td></tr>
<tr><td>Mental Save</td><td>23</td></tr>
</table>
</div>
<div class="charsheet">
<h4>Defense: Resistances</h4>
<table>
<tr><td>火焰</td><td>+ 26%( 70%)</td></tr>
<tr><td>All</td><td>+  3%( 70%)</td></tr>
<tr><td>Void</td><td>+ 10%( 70%)</td></tr>
</table>
</div>
<div class="charsheet">
<h4>Equipment</h4>
<table>
<tr><td>On feet</td><td><div class='qtip-link'><div class='qtip-tooltip'>
<span>Test boots<br />Phys.pwr +3 (+2 eff.)<br />Armour +3<br /></span>
</div></div></td></tr>
<tr><td>In main hand</td><td><div class='qtip-link'><div class='qtip-tooltip'>
<span>Test weapon<br />物理强度：+6<br />Spellpower: +50<br /></span>
</div></div></td></tr>
<tr><td>Around waist</td><td><div class='qtip-link'><div class='qtip-tooltip'>
<span>Test belt<br />Physical power is great but this line is prose.<br />Phys. power: +0<br /></span>
</div></div></td></tr>
</table>
</div>
<div class="charsheet">
<h4>Class Talents</h4>
<table class="talents">
<tr><td><strong>Wild-gift / Fire drake aspect</strong></td><td>1.30</td></tr>
<tr><td><ul><li class='qtip-link'><div class='qtip-tooltip'>
  Fire Drake Aspect<br />Effective talent level: </span><span>2.0<br />
  Description: Breathe fire at your foes.<br />
</div>Fire Breath</li></ul></td><td>2/5</td></tr>
<tr><td><ul><li class='qtip-link'><div class='qtip-tooltip'>
  Stunning Blow<br />Effective talent level: </span><span>0.0<br />
  Description: Hit an enemy to stun it.<br />
</div>Stunning Blow</li></ul></td><td>0/5</td></tr>
<tr><td><ul><li class='qtip-link'><div class='qtip-tooltip'>
  Mystery<br />Effective talent level: </span><span>1.0<br />
  Description: This name is not in the talent map.<br />
</div>Unresolved Mystery</li></ul></td><td>1/5</td></tr>
</table>
</div>
<div class="charsheet">
<h4>Generic Talents</h4>
<table class="talents">
<tr><td><strong>Technique / Combat training</strong></td><td>1.10</td></tr>
<tr><td><ul><li class='qtip-link'><div class='qtip-tooltip'>
  Thick Skin<br />Effective talent level: </span><span>3.5<br />
  Description: Your skin becomes more resilient.<br />
</div>Thick Skin</li></ul></td><td>3/5</td></tr>
</table>
</div>
</body></html>
"""


class VaultUrlTests(unittest.TestCase):
    def test_valid_url_is_canonicalised(self):
        result = vault.parse_vault_url(
            "https://te4.org/characters/369201/tome/"
            "557D72BC-495B-40D3-99DF-549C70D55A15/"
        )
        self.assertEqual(result.user_id, "369201")
        self.assertEqual(result.character_id, "557d72bc-495b-40d3-99df-549c70d55a15")
        self.assertEqual(
            result.url,
            "https://te4.org/characters/369201/tome/"
            "557d72bc-495b-40d3-99df-549c70d55a15",
        )

    def test_rejects_unsafe_or_wrong_urls(self):
        bad = [
            123,
            "",
            "http://te4.org/characters/1/tome/557d72bc-495b-40d3-99df-549c70d55a15",
            "https://evil.example/characters/1/tome/557d72bc-495b-40d3-99df-549c70d55a15",
            "https://user:pass@te4.org/characters/1/tome/557d72bc-495b-40d3-99df-549c70d55a15",
            "https://te4.org:444/characters/1/tome/557d72bc-495b-40d3-99df-549c70d55a15",
            "https://te4.org/characters/1/tome/557d72bc-495b-40d3-99df-549c70d55a15?x=1",
            "https://te4.org/characters/1/tome/557d72bc-495b-40d3-99df-549c70d55a15#x",
            "https://te4.org/characters/1/tome/not-a-uuid",
            "https://te4.org/characters/1/tome/%2e%2e",
        ]
        for raw in bad:
            with self.subTest(raw=raw):
                with self.assertRaises(vault.VaultError):
                    vault.parse_vault_url(raw)


class VaultErrorTests(unittest.TestCase):
    def test_status_maps_to_stable_code(self):
        cases = [
            (HTTPStatus.BAD_REQUEST, "invalid_vault_url"),
            (HTTPStatus.NOT_FOUND, "vault_not_found"),
            (HTTPStatus.BAD_GATEWAY, "vault_upstream_error"),
            (HTTPStatus.GATEWAY_TIMEOUT, "timeout"),
            (HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "vault_error"),
            (HTTPStatus.INTERNAL_SERVER_ERROR, "vault_error"),
        ]
        for status, expected in cases:
            with self.subTest(status=status):
                exc = vault.VaultError("boom", status)
                self.assertEqual(exc.code, expected)
                self.assertEqual(exc.status, status)
                self.assertEqual(str(exc), "boom")

    def test_code_can_be_overridden(self):
        exc = vault.VaultError(
            "boom", HTTPStatus.BAD_GATEWAY, code="custom_code"
        )
        self.assertEqual(exc.code, "custom_code")
        self.assertEqual(exc.status, HTTPStatus.BAD_GATEWAY)
        self.assertEqual(str(exc), "boom")

    def test_defaults_to_bad_request_code(self):
        exc = vault.VaultError("boom")
        self.assertEqual(exc.status, HTTPStatus.BAD_REQUEST)
        self.assertEqual(exc.code, "invalid_vault_url")


class VaultParserTests(unittest.TestCase):
    def setUp(self):
        self.sheet = vault.parse_vault_html(SAMPLE_HTML, url="https://te4.org/test")

    def test_character_metadata(self):
        self.assertEqual(self.sheet.player["level"], 13)
        self.assertEqual(self.sheet.player["size_category"], 4)
        self.assertTrue(self.sheet.player["forbid_arcane"])
        self.assertEqual(
            self.sheet.descriptor,
            {
                "world": "Maj'Eyal",
                "difficulty": "Insane",
                "permadeath": "Roguelike",
                "sex": "Female",
                "subrace": "Doomelf",
                "subclass": "Wyrmic",
            },
        )
        self.assertEqual(self.sheet.metadata["game_version"], "1.7.6")
        self.assertEqual(self.sheet.addons, ["Test Addon 1.2.3"])

    def test_title_yields_bare_name_and_raw_label(self):
        self.assertEqual(self.sheet.name, "Debuffy")
        self.assertEqual(
            self.sheet.raw_label,
            "Debuffy the level 13 Doomelf Wyrmic",
        )
        self.assertFalse(self.sheet.undead)
        self.assertFalse(self.sheet.antimagic_adept)

    def test_browser_title_is_the_raw_label_fallback(self):
        sheet = vault.parse_vault_html(
            """
            <html><head>
            <title>Bluff the level 38 Cornac Rogue by Gleesus | Tales of Maj'Eyal</title>
            </head><body>
            <div class="charsheet"><h4>Character</h4><table>
            <tr><td>Race</td><td>Cornac</td></tr>
            <tr><td>Class</td><td>Rogue</td></tr>
            </table></div></body></html>
            """
        )
        self.assertEqual(sheet.name, "Bluff")
        self.assertEqual(sheet.raw_label, "Bluff the level 38 Cornac Rogue")
        self.assertFalse(sheet.undead)

    def test_undead_is_best_effort_from_the_race_subrace(self):
        sheet = vault.parse_vault_html(
            """
            <div class="charsheet"><h4>Character</h4><table>
            <tr><td>Race</td><td>Skeleton</td></tr>
            <tr><td>Class</td><td>Archmage</td></tr>
            </table></div>
            """
        )
        self.assertTrue(sheet.undead)

    def test_antimagic_adept_is_detected_from_the_talent_row(self):
        sheet = vault.parse_vault_html(
            """
            <div class="charsheet"><h4>Generic Talents</h4><table>
            <tr><td><strong>Wild-gift / Other</strong></td><td>1.00</td></tr>
            <tr><td><ul><li class='qtip-link'><div class='qtip-tooltip'>
            Antimagic Adept<br />Effective talent level: 1.0<br />
            Description: Mana Clash removes sustains.<br />
            </div>Antimagic Adept</li></ul></td><td>1/1</td></tr>
            </table></div>
            """
        )
        self.assertTrue(sheet.antimagic_adept)

    def test_base_contains_canonical_characterdoc_seed_fields(self):
        self.assertEqual(
            self.sheet.base,
            {
                "stats": {
                    "str": 19,
                    "dex": 13,
                    "con": 12,
                    "mag": 20,
                    "wil": 39,
                    "cun": 22,
                },
                "base_stats": {
                    "str": 19,
                    "dex": 10,
                    "con": 11,
                    "mag": 14,
                    "wil": 34,
                    "cun": 20,
                },
                "inc_stats": {},
                "talents": {
                    "T_FIRE_BREATH": 2,
                    "T_THICK_SKIN": 3,
                },
                "talents_types": {
                    "Wild-gift / Fire drake aspect": {"known": True, "mastery": 1.3},
                    "Technique / Combat training": {"known": True, "mastery": 1.1},
                },
                "permanent_items": [],
                "healing_factor": 1.0191526171258,
            },
        )

    def test_chardoll_layers_preserve_vault_order_and_dlc_prefixes(self):
        self.assertEqual(
            self.sheet.icon_layers,
            [
                "/images/gfx-tome/shockbolt/player/elf_female/base_shadow_01.png",
                "/images/gfx-tome/shockbolt/player/elf_female/cloak_behind_07.png",
                "/images/gfx-ashes/shockbolt/player/elf_female/demonic_01.png",
                "/images/gfx-tome/shockbolt/player/elf_female/feet_06.png",
                "/images/gfx-tome/shockbolt/player/elf_female/lower_body_16.png",
                "/images/gfx-tome/shockbolt/player/elf_female/upper_body_25.png",
                "/images/gfx-tome/shockbolt/player/elf_female/cloak_shoulder_07.png",
                "/images/gfx-tome/shockbolt/player/elf_female/hair_shalore_03.png",
                "/images/gfx-tome/shockbolt/player/elf_female/head_03.png",
                "/images/gfx-ashes/shockbolt/player/elf_female/horns_01.png",
                "/images/gfx-tome/shockbolt/player/elf_female/hands_02.png",
                "/images/gfx-tome/shockbolt/player/elf_female/shotbag_02.png",
                "/images/gfx-tome/shockbolt/player/elf_female/right_hand_02_02.png",
                "/images/gfx-tome/shockbolt/player/elf_female/left_hand_10_01.png",
            ],
        )

    def test_chardoll_keeps_only_safe_local_images(self):
        sheet = vault.parse_vault_html(
            """
            <div class="chardoll">
            <img src="/images/gfx-orcs/shockbolt/player/orc_male/base_01.png" />
            <img src="https://te4.org/images/gfx-cults/shockbolt/player/human_male/base_01.png" />
            <img src="https://example.com/images/gfx-tome/nope.png" />
            <img src="data:image/png;base64,nope" />
            <img src="/images/../secret.png" />
            <img src="/images/%2e%2e/secret.png" />
            <img src="/not-images/gfx-tome/nope.png" />
            </div>
            <div class="charsheet"><h4>Character</h4><table>
            <tr><td>Race</td><td>Orc</td></tr>
            </table></div>
            """
        )
        self.assertEqual(
            sheet.icon_layers,
            [
                "/images/gfx-orcs/shockbolt/player/orc_male/base_01.png",
                "/images/gfx-cults/shockbolt/player/human_male/base_01.png",
            ],
        )

    def test_stats_resources_and_speeds(self):
        self.assertEqual(
            self.sheet.player["stats"],
            {"str": 19, "dex": 13, "con": 12, "mag": 20, "wil": 39, "cun": 22},
        )
        self.assertEqual(self.sheet.player["life"], 436)
        self.assertEqual(self.sheet.player["max_life"], 500)
        self.assertEqual(self.sheet.player["insanity"], 30)
        self.assertEqual(self.sheet.player["max_insanity"], 100)
        self.assertAlmostEqual(self.sheet.player["healing_factor"], 1.0191526171258)
        self.assertAlmostEqual(self.sheet.base["healing_factor"], 1.0191526171258)
        self.assertAlmostEqual(self.sheet.player["movement_speed"], 1.226)
        self.assertEqual(self.sheet.player["global_speed"], 1.0)
        self.assertEqual(self.sheet.player["lite"], -997)

    def test_derived_combat_values_and_localised_damage_types(self):
        self.assertEqual(self.sheet.derived["attack"], 41)
        self.assertEqual(self.sheet.derived["physical_crit"], 11)
        self.assertEqual(self.sheet.derived["spell_crit"], 7)
        self.assertEqual(self.sheet.derived["mind_crit"], 4)
        self.assertEqual(self.sheet.derived["armor"], 69.2)
        self.assertEqual(self.sheet.derived["armor_hardiness"], 87.9)
        self.assertEqual(self.sheet.derived["damage_increase"]["FIRE"], 21)
        self.assertEqual(self.sheet.derived["damage_increase"]["all"], 4)
        self.assertEqual(self.sheet.derived["resists"]["FIRE"], 26)
        self.assertEqual(self.sheet.player["resists_cap"]["FIRE"], 70)

    def test_equipment_physical_power_is_summed_and_rescaled(self):
        self.assertEqual(self.sheet.player["combat_dam"], 9)
        self.assertEqual(self.sheet.derived["physicalpower"], 24)

    def test_str_only_physical_power_fallback(self):
        sheet = vault.parse_vault_html(
            """
            <div class="charsheet"><h4>Primary Stats</h4><table>
            <tr><td>Strength</td><td>10</td></tr>
            </table></div>
            """
        )
        self.assertEqual(sheet.derived["physicalpower"], 10)
        self.assertNotIn("combat_dam", sheet.player)

    def test_unknown_addon_values_are_warnings_not_failures(self):
        self.assertIn("ignored unknown resource: 'Weird Addon Pool'", self.sheet.warnings)
        self.assertIn("ignored unknown damage type: 'Void'", self.sheet.warnings)
        self.assertNotIn("Weird Addon Pool", self.sheet.player)

    def test_talents_are_extracted_with_category_and_levels(self):
        talents = {talent["name"]: talent for talent in self.sheet.talents}
        self.assertEqual(
            list(talents),
            ["Fire Breath", "Stunning Blow", "Unresolved Mystery", "Thick Skin"],
        )

        fire = talents["Fire Breath"]
        self.assertEqual(fire["id"], "T_FIRE_BREATH")
        self.assertEqual(fire["ids"], ["T_FIRE_BREATH"])
        self.assertEqual(fire["category"], "Wild-gift / Fire drake aspect")
        self.assertEqual(fire["section"], "Class Talents")
        self.assertEqual(fire["source"], "class")
        self.assertEqual(fire["raw_level"], 2)
        self.assertEqual(fire["effective_level"], 2.0)
        self.assertEqual(fire["mastery"], 1.3)

        thick = talents["Thick Skin"]
        self.assertEqual(thick["id"], "T_THICK_SKIN")
        self.assertEqual(thick["section"], "Generic Talents")
        self.assertEqual(thick["source"], "generic")
        self.assertEqual(thick["category"], "Technique / Combat training")
        self.assertEqual(thick["mastery"], 1.1)
        self.assertEqual(thick["raw_level"], 3)
        self.assertEqual(thick["effective_level"], 3.5)

    def test_ambiguous_and_unknown_talent_names(self):
        talents = {talent["name"]: talent for talent in self.sheet.talents}

        ambiguous = talents["Stunning Blow"]
        self.assertIsNone(ambiguous["id"])
        self.assertEqual(
            ambiguous["ids"],
            ["T_STUNNING_BLOW", "T_STUNNING_BLOW_ASSAULT"],
        )

        unknown = talents["Unresolved Mystery"]
        self.assertIsNone(unknown["id"])
        self.assertEqual(unknown["ids"], [])
        self.assertFalse(
            any("Unresolved Mystery" in warning for warning in self.sheet.warnings)
        )

    def test_talent_categories_include_rows_without_talents(self):
        self.assertEqual(
            self.sheet.talent_categories,
            [
                {
                    "name": "Wild-gift / Fire drake aspect",
                    "known": True,
                    "section": "Class Talents",
                    "source": "class",
                    "mastery": 1.3,
                    "talents": [
                        {
                            "name": "Fire Breath",
                            "id": "T_FIRE_BREATH",
                            "raw_level": 2,
                            "effective_level": 2.0,
                        },
                        {
                            "name": "Stunning Blow",
                            "id": None,
                            "raw_level": 0,
                            "effective_level": 0.0,
                        },
                        {
                            "name": "Unresolved Mystery",
                            "id": None,
                            "raw_level": 1,
                            "effective_level": 1.0,
                        },
                    ],
                },
                {
                    "name": "Technique / Combat training",
                    "known": True,
                    "section": "Generic Talents",
                    "source": "generic",
                    "mastery": 1.1,
                    "talents": [
                        {
                            "name": "Thick Skin",
                            "id": "T_THICK_SKIN",
                            "raw_level": 3,
                            "effective_level": 3.5,
                        }
                    ],
                },
            ],
        )

    def test_raw_talent_level_ignores_non_five_denominator(self):
        sheet = vault.parse_vault_html(
            """
            <div class="charsheet"><h4>Class Talents</h4><table>
            <tr><td><strong>Technique / Two-handed assault</strong></td><td>1.30</td></tr>
            <tr><td><ul><li class='qtip-link'><div class='qtip-tooltip'>
            Stunning Blow<br />Effective talent level: 0.0<br />
            Description: Hit an enemy.<br /></div>Stunning Blow</li></ul></td><td>4/7</td></tr>
            </table></div>
            """
        )
        self.assertEqual(sheet.talents[0]["raw_level"], 4)
        self.assertEqual(sheet.talents[0]["mastery"], 1.3)

    def test_talent_name_matching_is_case_and_whitespace_normalized(self):
        sheet = vault.parse_vault_html(
            """
            <div class="charsheet"><h4>class talents</h4><table>
            <tr><td><strong>Wild-gift / Fire drake aspect</strong></td><td>1.30</td></tr>
            <tr><td><ul><li class='qtip-link'><div class='qtip-tooltip'>
            Effective talent level: 2.0<br />Description: case test
            </div>  fire   breath  </li></ul></td><td>2/5</td></tr>
            </table></div>
            """
        )
        self.assertEqual(sheet.talents[0]["id"], "T_FIRE_BREATH")
        self.assertEqual(sheet.talents[0]["name"], "fire breath")
        self.assertEqual(sheet.talents[0]["section"], "class talents")
        self.assertEqual(sheet.talents[0]["source"], "class")

    def test_malformed_talent_row_warns_and_is_skipped(self):
        sheet = vault.parse_vault_html(
            """
            <div class="charsheet"><h4>Class Talents</h4><table>
            <tr><td><strong>Technique / Two-handed assault</strong></td><td>1.30</td></tr>
            <tr><td><ul><li class='qtip-link'><div class='qtip-tooltip'>
            Effective talent level: 1.0<br />Description: no display name
            </div></li></ul></td><td>1/5</td></tr>
            </table></div>
            """
        )
        self.assertEqual(sheet.talents, [])
        self.assertEqual(len(sheet.talent_categories), 1)
        self.assertTrue(
            any("malformed talent row" in warning for warning in sheet.warnings)
        )

    def test_output_is_accepted_by_talent_request_normalisers(self):
        # The same normalisers used by POST /talents and POST /talents/{id}.
        server._normalize_player(self.sheet.player)
        server._normalize_derived(self.sheet.derived)
        self.assertEqual(
            self.sheet.to_talent_request(),
            {"player": self.sheet.player, "derived": self.sheet.derived},
        )

    def test_missing_sections_are_not_fatal(self):
        sheet = vault.parse_vault_html(
            """
            <div class="charsheet"><h4>Character</h4><table>
            <tr><td>Level / Exp</td><td>1 / 0%</td></tr>
            <tr><td>Size</td><td>small</td></tr>
            </table></div>
            """
        )
        self.assertEqual(sheet.player, {"level": 1, "size_category": 2})
        self.assertEqual(sheet.derived, {})
        self.assertEqual(sheet.talents, [])
        self.assertEqual(sheet.talent_categories, [])

    def test_non_sheet_page_is_rejected(self):
        with self.assertRaises(vault.VaultError):
            vault.parse_vault_html("<html><body>not a character</body></html>")


class VaultLocalizedSheetTests(unittest.TestCase):
    """Real winner sheets that exposed the missing localised damage labels.

    te4.org stores the charsheet in the uploading player's game locale.  The
    table headings stay English, but damage names are localised.  A missing
    alias used to drop the row and let the renderer fall back to the ``all``
    value for every elemental type.
    """

    def parse_fixture(self, path: Path) -> vault.VaultSheet:
        return vault.parse_vault_html(path.read_text(encoding="utf-8"))

    def test_english_winner_reads_the_vault_mindpower_and_maps(self):
        sheet = self.parse_fixture(WINNER_EN_PATH)
        self.assertEqual(sheet.derived["mindpower"], 86)
        self.assertEqual(
            sheet.derived["damage_increase"],
            {
                "ACID": 67,
                "PHYSICAL": 25,
                "COLD": 25,
                "all": 13,
                "LIGHTNING": 25,
                "LIGHT": 25,
                "TEMPORAL": 19,
                "FIRE": 25,
                "NATURE": 88,
            },
        )
        self.assertEqual(
            sheet.derived["resists"],
            {
                "ACID": 70,
                "BLIGHT": 70,
                "ARCANE": 70,
                "COLD": 57,
                "all": 43,
                "PHYSICAL": 54,
                "LIGHTNING": 70,
                "LIGHT": 53,
                "TEMPORAL": 56,
                "MIND": 51,
                "DARKNESS": 51,
                "FIRE": 57,
                "NATURE": 70,
            },
        )

    def test_japanese_winner_maps_every_damage_and_resist_row(self):
        sheet = self.parse_fixture(WINNER_JP_PATH)
        self.assertEqual(sheet.derived["mindpower"], 53)
        self.assertEqual(
            sheet.derived["damage_increase"],
            {
                "MIND": 16,
                "DARKNESS": 114,
                "all": 7,
                "BLIGHT": 43,
                "LIGHTNING": 22,
                "TEMPORAL": 32,
                "FIRE": 19,
                "ACID": 46,
                "LIGHT": 32,
                "ARCANE": 77,
                "NATURE": 47,
            },
        )
        self.assertEqual(
            sheet.derived["resists"],
            {
                "COLD": 66,
                "DARKNESS": 48,
                "all": 34,
                "PHYSICAL": 41,
                "LIGHTNING": 52,
                "TEMPORAL": 50,
                "FIRE": 47,
                "ACID": 42,
                "LIGHT": 48,
                "ARCANE": 62,
                "NATURE": 44,
            },
        )
        self.assertFalse(
            any("unknown damage type" in warning for warning in sheet.warnings)
        )

    def test_russian_winner_maps_every_damage_resist_and_pen_row(self):
        sheet = self.parse_fixture(WINNER_RU_PATH)
        self.assertEqual(sheet.derived["mindpower"], 57)
        self.assertEqual(
            sheet.derived["damage_increase"],
            {
                "DARKNESS": 21,
                "BLIGHT": 23,
                "ACID": 21,
                "PHYSICAL": 55,
                "NATURE": 55,
                "all": 15,
            },
        )
        self.assertEqual(
            sheet.derived["resists"],
            {
                "DARKNESS": 65,
                "FIRE": 40,
                "BLIGHT": 70,
                "LIGHTNING": 40,
                "MIND": 47,
                "COLD": 40,
                "LIGHT": 50,
                "TEMPORAL": 40,
                "ACID": 61,
                "NATURE": 57,
                "all": 29,
                "ARCANE": 36,
                "PHYSICAL": 59,
            },
        )
        self.assertEqual(
            sheet.derived["resist_pen"],
            {
                "DARKNESS": 5,
                "PHYSICAL": 10,
                "LIGHTNING": 25,
                "NATURE": 20,
                "MIND": 20,
                "all": 0,
            },
        )
        self.assertFalse(
            any("unknown damage type" in warning for warning in sheet.warnings)
        )

    def test_korean_fire_label_maps_in_both_tables(self):
        sheet = vault.parse_vault_html(
            """
            <div class="charsheet"><h4>Offense: Damage Bonus</h4><table>
            <tr><td>화염</td><td>+12%</td></tr>
            </table></div>
            <div class="charsheet"><h4>Defense: Resistances</h4><table>
            <tr><td>화염</td><td>+ 44%( 70%)</td></tr>
            </table></div>
            """
        )
        self.assertEqual(sheet.derived["damage_increase"], {"FIRE": 12})
        self.assertEqual(sheet.derived["resists"], {"FIRE": 44})
        self.assertFalse(
            any("unknown damage type" in warning for warning in sheet.warnings)
        )


class VaultResponseTests(unittest.TestCase):
    def test_response_contains_ready_to_use_character_context(self):
        sheet = vault.parse_vault_html(SAMPLE_HTML, url="https://te4.org/test")
        response = server._vault_response(sheet)
        self.assertEqual(response["url"], "https://te4.org/test")
        self.assertEqual(response["character"]["level"], 13)
        self.assertEqual(response["character"]["race"], "Doomelf")
        self.assertEqual(response["player"]["level"], 13)
        self.assertEqual(response["derived"]["spellpower"], 22)
        self.assertEqual(
            response["icon_layers"][2],
            "/images/gfx-ashes/shockbolt/player/elf_female/demonic_01.png",
        )
        self.assertEqual(response["talents"][0]["name"], "Fire Breath")
        self.assertEqual(
            response["talent_categories"][0]["name"],
            "Wild-gift / Fire drake aspect",
        )
        self.assertIn("warnings", response)

    def test_response_builder_adds_enriched_fields(self):
        sheet = vault.parse_vault_html(SAMPLE_HTML, url=VAULT_EXAMPLE_URL)
        response = sheet.to_response()
        self.assertEqual(response["character"]["name"], "Debuffy")
        self.assertEqual(
            response["character"]["raw_label"],
            "Debuffy the level 13 Doomelf Wyrmic",
        )
        self.assertFalse(response["character"]["undead"])
        self.assertFalse(response["character"]["antimagic_adept"])
        self.assertEqual(response["base"]["talents"]["T_FIRE_BREATH"], 2)
        self.assertEqual(
            response["base"]["base_stats"],
            {"str": 19, "dex": 10, "con": 11, "mag": 14, "wil": 34, "cun": 20},
        )
        self.assertTrue(response["talent_categories"][0]["known"])
        self.assertEqual(
            response["talent_categories"][0]["talents"][0]["id"],
            "T_FIRE_BREATH",
        )

        # The existing response keys must keep their current values.
        legacy = server._vault_response(sheet)
        for key in ("url", "addons", "player", "derived", "talents",
                    "talent_categories", "warnings"):
            self.assertEqual(response[key], legacy[key])
        for key, value in legacy["character"].items():
            self.assertEqual(response["character"][key], value)

    def test_checked_in_fixture_matches_the_parser(self):
        fixture = json.loads(VAULT_EXAMPLE_PATH.read_text(encoding="utf-8"))
        sheet = vault.parse_vault_html(SAMPLE_HTML, url=VAULT_EXAMPLE_URL)
        self.assertEqual(fixture, sheet.to_response())


if __name__ == "__main__":
    unittest.main()
