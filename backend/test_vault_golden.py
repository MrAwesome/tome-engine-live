#!/usr/bin/env python3
"""Golden accuracy tests for checked-in real te4.org vault pages.

The expected values here are scraped from the same HTML fixture by a small
test-local parser, not produced by ``vault.py``.  This keeps the assertion
independent of the mapping tables and section parser under test.

Run with the rest of the backend suite::

    python3 -m unittest discover -s backend -p 'test_*.py'
"""

from __future__ import annotations

import html
import re
import sys
import unicodedata
import unittest
from html.parser import HTMLParser
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

import server  # noqa: E402
import vault  # noqa: E402
import vault_goldens  # noqa: E402


_NUMBER_RE = re.compile(
    r"[-+]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][-+]?[0-9]+)?"
)
_TITLE_RE = re.compile(r"<title[^>]*>(?P<title>.*?)</title>", re.IGNORECASE | re.DOTALL)
_AUTHOR_RE = re.compile(r"\s+by\s+.*$", re.IGNORECASE)
_NAME_RE = re.compile(
    r"^(?P<name>.+?)\s+the\s+level\s+[0-9]+\b", re.IGNORECASE
)
_GAME_VERSION_RE = re.compile(r"\b[0-9]+\.[0-9]+(?:\.[0-9]+)?\b")
_BASE_STAT_RE = re.compile(r"\(\s*base\s+([+-]?[0-9]+(?:\.[0-9]+)?)", re.IGNORECASE)

_STAT_LABELS = {
    "strength": "str",
    "dexterity": "dex",
    "constitution": "con",
    "magic": "mag",
    "willpower": "wil",
    "cunning": "cun",
    "luck": "lck",
}

_RESOURCE_LABELS = {
    "life": "life",
    "mana": "mana",
    "stamina": "stamina",
    "equilibrium": "equilibrium",
    "vim": "vim",
    "positive": "positive",
    "positive energy": "positive",
    "negative": "negative",
    "negative energy": "negative",
    "hate": "hate",
    "paradox": "paradox",
    "psi": "psi",
    "feedback": "feedback",
    "insanity": "insanity",
    "steam": "steam",
    "soul": "soul",
    "souls": "soul",
    "air": "air",
    "fortress energy": "fortress_energy",
}

_RESOURCE_PASSTHROUGH = {
    "healing factor": "healing_factor",
    "regeneration": "life_regen",
    "life regen": "life_regen",
}

_SPEED_LABELS = {
    "mental": "combat_mindspeed",
    "attack": "combat_physspeed",
    "movement": "movement_speed",
    "spell": "combat_spellspeed",
    "global": "global_speed",
}

_VISION_LABELS = {
    "sight": "sight",
    "lite": "lite",
    "infravision": "infravision",
    "see stealth": "see_stealth",
    "see invisible": "see_invisible",
    "stealth": "stealth",
    "esp range": "esp_range",
}

_DEFENSE_LABELS = {
    "defense": "defense",
    "ranged defense": "ranged_defense",
    "fatigue": "fatigue",
    "physical save": "physical_save",
    "spell save": "spell_save",
    "mental save": "mental_save",
}

_DAMAGE_LABELS = {
    "acid": "ACID",
    "arcane": "ARCANE",
    "blight": "BLIGHT",
    "cold": "COLD",
    "darkness": "DARKNESS",
    "fire": "FIRE",
    "light": "LIGHT",
    "lightning": "LIGHTNING",
    "mind": "MIND",
    "nature": "NATURE",
    "physical": "PHYSICAL",
    "temporal": "TEMPORAL",
    "all": "all",
    # Localised labels present in the checked-in real pages.
    "精神": "MIND",
    "暗黒": "DARKNESS",
    "腐敗": "BLIGHT",
    "物理": "PHYSICAL",
    "火炎": "FIRE",
    "時空": "TEMPORAL",
    "光": "LIGHT",
    "自然": "NATURE",
    "神秘": "ARCANE",
    "冷気": "COLD",
    "電撃": "LIGHTNING",
    "闪电": "LIGHTNING",
    "枯萎": "BLIGHT",
    "寒冷": "COLD",
    "暗影": "DARKNESS",
    "酸性": "ACID",
    "火焰": "FIRE",
    "奥术": "ARCANE",
    "光系": "LIGHT",
    "时空": "TEMPORAL",
}

_SIZE_LABELS = {
    "tiny": 1,
    "small": 2,
    "medium": 3,
    "big": 4,
    "huge": 5,
    "gargantuan": 6,
    # Localised size rows in the checked-in real pages.
    "中等": 3,
    "標準": 3,
}

_DESCRIPTOR_LABELS = {
    "campaign": "world",
    "race": "subrace",
    "class": "subclass",
    "sex": "sex",
}

_REQUIRED_SECTIONS = (
    "Character",
    "Primary Stats",
    "Resources",
    "Speed",
    "Vision",
    "Offense: Mainhand",
    "Offense: Spell",
    "Offense: Mind",
    "Offense: Damage Bonus",
    "Offense: Damage Penetration",
    "Defense: Base",
    "Defense: Resistances",
)


def _text(parts: list[str]) -> str:
    return " ".join("".join(parts).split())


def _label(value: str) -> str:
    return _text([unicodedata.normalize("NFKC", value)]).casefold()


def _numbers(value: str) -> list[int | float]:
    result: list[int | float] = []
    for match in _NUMBER_RE.finditer(value):
        token = match.group(0).replace(" ", "")
        number = float(token) if any(char in token for char in ".eE") else int(token)
        result.append(number)
    return result


def _number(value: str) -> int | float | None:
    values = _numbers(value)
    return values[0] if values else None


class _DisplayParser(HTMLParser):
    """Read raw ``h4``/table rows without importing the production parser."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.sections: list[tuple[str, list[list[str]]]] = []
        self._heading_parts: list[str] | None = None
        self._heading = ""
        self._rows: list[list[str]] | None = None
        self._row: list[str] | None = None
        self._cell_parts: list[str] | None = None
        self._table_depth = 0

    def handle_starttag(self, tag: str, attrs) -> None:  # noqa: ANN001
        tag = tag.casefold()
        if tag == "h4":
            self._heading_parts = []
        elif tag == "table":
            self._table_depth += 1
            if self._table_depth == 1 and self._heading:
                self._rows = []
        elif self._table_depth == 1 and self._rows is not None:
            if tag == "tr":
                self._row = []
            elif tag == "td" and self._row is not None:
                self._cell_parts = []
            elif tag == "br" and self._cell_parts is not None:
                self._cell_parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        tag = tag.casefold()
        if tag == "h4" and self._heading_parts is not None:
            self._heading = _text(self._heading_parts)
            self._heading_parts = None
        elif tag == "table":
            if self._table_depth == 1 and self._rows is not None:
                if self._heading:
                    self.sections.append((self._heading, self._rows))
                self._rows = None
                self._heading = ""
            self._table_depth = max(0, self._table_depth - 1)
        elif self._table_depth == 1 and self._rows is not None:
            if tag == "td" and self._cell_parts is not None:
                if self._row is not None:
                    self._row.append(_text(self._cell_parts))
                self._cell_parts = None
            elif tag == "tr" and self._row is not None:
                if self._row:
                    self._rows.append(self._row)
                self._row = None

    def handle_data(self, data: str) -> None:
        if self._cell_parts is not None:
            self._cell_parts.append(data)
        elif self._heading_parts is not None:
            self._heading_parts.append(data)


def _section_rows(
    sections: dict[str, list[list[str]]], heading: str
) -> list[list[str]]:
    return sections.get(_label(heading), [])


def _scrape_expected(html_text: str) -> dict:
    parser = _DisplayParser()
    parser.feed(html_text)
    parser.close()

    sections: dict[str, list[list[str]]] = {}
    for heading, rows in parser.sections:
        sections.setdefault(_label(heading), []).extend(rows)

    missing = [
        heading
        for heading in _REQUIRED_SECTIONS
        if _label(heading) not in sections
    ]
    if missing:
        raise AssertionError(
            "golden fixture is missing required section(s): "
            + ", ".join(missing)
        )

    title_match = _TITLE_RE.search(html_text)
    raw_label = ""
    if title_match:
        title = html.unescape(title_match.group("title"))
        raw_label = _AUTHOR_RE.sub("", title.split("|", 1)[0]).strip()
    name_match = _NAME_RE.match(raw_label)

    player: dict = {}
    derived: dict = {}
    descriptor: dict = {}
    metadata: dict = {}

    character_rows = _section_rows(sections, "Character")
    for row in character_rows:
        if len(row) < 2:
            continue
        label = _label(row[0])
        value = row[1]
        if label == "game":
            metadata["game"] = value
            version = _GAME_VERSION_RE.search(value)
            if version:
                metadata["game_version"] = version.group(0)
        elif label in _DESCRIPTOR_LABELS:
            descriptor[_DESCRIPTOR_LABELS[label]] = value
        elif label == "mode":
            metadata["mode"] = value
            bits = value.split(None, 1)
            if bits:
                descriptor["difficulty"] = bits[0]
            if len(bits) > 1:
                descriptor["permadeath"] = bits[1]
        elif label == "level / exp":
            level = _number(value)
            if level is not None:
                player["level"] = int(level)
        elif label == "size":
            size = _SIZE_LABELS.get(_label(value))
            if size is not None:
                player["size_category"] = size
        elif label == "antimagic" and "follower" in value.casefold():
            player["forbid_arcane"] = True

    if descriptor:
        player["descriptor"] = descriptor

    stats: dict = {}
    base_stats: dict = {}
    for row in _section_rows(sections, "Primary Stats"):
        if len(row) < 2:
            continue
        key = _STAT_LABELS.get(_label(row[0]))
        value = _number(row[1])
        if key is not None and value is not None:
            # Stats can be genuinely fractional in the raw JSON (fractional
            # curse power), but the sheet and importer display them with `%d`.
            stats[key] = int(value)
            base_match = _BASE_STAT_RE.search(row[1])
            if base_match is not None:
                base_stats[key] = int(float(base_match.group(1)))
    if stats:
        player["stats"] = stats

    for row in _section_rows(sections, "Resources"):
        if len(row) < 2:
            continue
        label = _label(row[0])
        values = _numbers(row[1])
        if not values:
            continue
        if label in _RESOURCE_PASSTHROUGH:
            player[_RESOURCE_PASSTHROUGH[label]] = values[0]
            continue
        key = _RESOURCE_LABELS.get(label)
        if key is None:
            continue
        current = values[0]
        player[key] = current
        if key != "life":
            derived[key] = current
        if len(values) > 1:
            maximum = values[1]
            player[f"max_{key}"] = maximum
            if key != "life":
                derived[f"max_{key}"] = maximum

    for row in _section_rows(sections, "Speed"):
        if len(row) < 2:
            continue
        key = _SPEED_LABELS.get(_label(row[0]))
        percent = _number(row[1])
        if key is None or percent is None:
            continue
        value = percent / 100.0 if key == "global_speed" else 1.0 + percent / 100.0
        player[key] = max(0.01, value)

    for row in _section_rows(sections, "Vision"):
        if len(row) < 2:
            continue
        key = _VISION_LABELS.get(_label(row[0]))
        value = _number(row[1])
        if key is not None and value is not None:
            player[key] = value

    for heading, rows in parser.sections:
        heading_key = _label(heading)
        if not heading_key.startswith("offense:"):
            continue
        for row in rows:
            if len(row) < 2:
                continue
            label = _label(row[0])
            value = _number(row[1])
            if value is None:
                continue
            if label == "physical power":
                derived["physicalpower"] = value
            elif label == "spellpower":
                derived["spellpower"] = value
            elif label == "mindpower":
                derived["mindpower"] = value
            elif label == "steampower":
                derived["steampower"] = value
            elif heading_key.startswith("offense: mainhand"):
                if label == "accuracy":
                    derived["attack"] = value
                elif label == "crit chance":
                    derived["physical_crit"] = value
                elif label == "apr":
                    player["combat_apr"] = value
            elif heading_key.startswith("offense: spell"):
                if label == "crit chance":
                    derived["spell_crit"] = value
            elif heading_key.startswith("offense: mind"):
                if label == "crit chance":
                    derived["mind_crit"] = value

    for heading, table in (
        ("Offense: Damage Bonus", ("inc_damage", "damage_increase")),
        ("Offense: Damage Penetration", ("resists_pen", "resist_pen")),
    ):
        for row in _section_rows(sections, heading):
            if len(row) < 2:
                continue
            kind = _DAMAGE_LABELS.get(_label(row[0]))
            value = _number(row[1])
            if kind is None:
                raise AssertionError(
                    f"golden fixture has an unmapped {heading} label: {row[0]!r}"
                )
            if value is None:
                continue
            player.setdefault(table[0], {})[kind] = value
            derived.setdefault(table[1], {})[kind] = value

    for row in _section_rows(sections, "Defense: Base"):
        if len(row) < 2:
            continue
        label = _label(row[0])
        values = _numbers(row[1])
        if not values:
            continue
        if label.startswith("armour") and "hardiness" in label:
            derived["armor"] = values[0]
            if len(values) > 1:
                derived["armor_hardiness"] = values[1]
        elif label in ("armour", "armor"):
            derived["armor"] = values[0]
        elif label in ("armour hardiness", "armor hardiness"):
            derived["armor_hardiness"] = values[0]
        elif label in _DEFENSE_LABELS:
            derived[_DEFENSE_LABELS[label]] = values[0]

    for row in _section_rows(sections, "Defense: Resistances"):
        if len(row) < 2:
            continue
        kind = _DAMAGE_LABELS.get(_label(row[0]))
        values = _numbers(row[1])
        if kind is None:
            raise AssertionError(
                f"golden fixture has an unmapped resistance label: {row[0]!r}"
            )
        if not values:
            continue
        player.setdefault("resists", {})[kind] = values[0]
        derived.setdefault("resists", {})[kind] = values[0]
        if len(values) > 1:
            player.setdefault("resists_cap", {})[kind] = values[1]

    return {
        "name": name_match.group("name").strip() if name_match else raw_label,
        "raw_label": raw_label,
        "player": player,
        "base_stats": base_stats,
        "derived": derived,
        "descriptor": descriptor,
        "metadata": metadata,
    }


def _assert_value(
    test: unittest.TestCase,
    expected,
    actual,
    path: str,
    *,
    allowed_extra: frozenset[str] = frozenset(),
) -> None:
    if isinstance(expected, dict):
        test.assertIsInstance(actual, dict, path)
        extra = set(actual) - set(expected)
        test.assertFalse(
            extra - allowed_extra,
            f"{path}: unexpected keys {sorted(extra - allowed_extra)}",
        )
        missing = set(expected) - set(actual)
        test.assertFalse(missing, f"{path}: missing keys {sorted(missing)}")
        for key in expected:
            _assert_value(test, expected[key], actual[key], f"{path}.{key}")
        return
    if isinstance(expected, float) or isinstance(actual, float):
        test.assertAlmostEqual(actual, expected, places=6, msg=path)
        return
    test.assertEqual(actual, expected, path)


class VaultGoldenTests(unittest.TestCase):
    def test_every_indexed_fixture_exists(self) -> None:
        for stem, _url in vault_goldens.GOLDENS:
            with self.subTest(fixture=stem):
                self.assertTrue(vault_goldens.fixture_path(stem).is_file())

    def test_vault_response_matches_values_scraped_from_the_same_page(self) -> None:
        for stem, url in vault_goldens.GOLDENS:
            with self.subTest(fixture=stem):
                html_text = vault_goldens.fixture_path(stem).read_text(
                    encoding="utf-8"
                )
                expected = _scrape_expected(html_text)

                sheet = vault.parse_vault_html(html_text, url=url)
                response = server._vault_response(sheet)

                self.assertEqual(response["url"], url)
                self.assertEqual(response["warnings"], [])
                self.assertEqual(response["character"]["name"], expected["name"])
                self.assertEqual(
                    response["character"]["raw_label"], expected["raw_label"]
                )
                self.assertEqual(
                    response["base"]["stats"],
                    expected["player"].get("stats", {}),
                    "imported base stats differ from the vault sheet",
                )
                self.assertEqual(
                    response["base"]["base_stats"],
                    expected["base_stats"],
                    "imported parenthesised base stats differ from the vault sheet",
                )

                # ``combat_dam`` is the equipment contribution used to
                # approximate physical power; it has no row in the vault
                # sheet.  ``physicalpower`` is the same approximation for pages
                # that do not display a physical-power row.  Both are checked
                # separately in test_vault.py, not against display values.
                _assert_value(
                    self,
                    expected["player"],
                    response["player"],
                    "player",
                    allowed_extra=frozenset({"combat_dam"}),
                )
                _assert_value(
                    self,
                    expected["derived"],
                    response["derived"],
                    "derived",
                    allowed_extra=frozenset({"physicalpower"}),
                )
                _assert_value(
                    self,
                    expected["descriptor"],
                    response["player"]["descriptor"],
                    "player.descriptor",
                )

                character = response["character"]
                self.assertEqual(
                    character["level"], expected["player"]["level"]
                )
                self.assertEqual(
                    character["size_category"],
                    expected["player"]["size_category"],
                )
                self.assertEqual(
                    character["race"], expected["descriptor"]["subrace"]
                )
                self.assertEqual(
                    character["class"], expected["descriptor"]["subclass"]
                )
                self.assertEqual(
                    character["campaign"], expected["descriptor"]["world"]
                )
                self.assertEqual(
                    character["difficulty"],
                    expected["descriptor"]["difficulty"],
                )
                self.assertEqual(
                    character["permadeath"],
                    expected["descriptor"]["permadeath"],
                )
                self.assertEqual(
                    character["sex"], expected["descriptor"]["sex"]
                )
                self.assertEqual(
                    character["game_version"],
                    expected["metadata"]["game_version"],
                )


if __name__ == "__main__":
    unittest.main()
