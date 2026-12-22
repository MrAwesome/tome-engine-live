#!/usr/bin/env python3
"""Validate builder fixtures against the shapes in ``docs/builder-contract.md``.

Standard library only, like the rest of ``backend/``.

Usage::

    python3 backend/tools/validate_fixtures.py --check

``--check`` validates every JSON fixture under ``backend/fixtures/`` and
``frontend/fixtures/``. Placeholder ``.gitkeep`` files are ignored. A fixture
whose filename has no registered schema is reported as a ``warn`` line and
does not fail the run.

Exit codes: ``0`` all valid, ``1`` at least one fixture is invalid, ``2`` bad
command line or unreadable fixture directory.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Callable, Iterable

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURE_DIRS = (REPO_ROOT / "backend" / "fixtures", REPO_ROOT / "frontend" / "fixtures")

CAMPAIGNS = {"Maj'Eyal", "Orcs"}
PRESETS = {"early", "mid", "late"}
SEXES = {"Male", "Female"}
ORIGINS = {"preset", "new", "vault", "saved"}
STATS = {"str", "dex", "mag", "wil", "cun", "con", "lck"}
SOURCE_KINDS = {
    "class",
    "race",
    "optional-escort",
    "optional-quest",
    "optional-prodigy",
    "optional-trainer",
    "optional-campaign",
}
PERMANENT_ACTIONS = {
    "heart",
    "corrupted_heart",
    "corrupt_heart",
    "wyrm_bile",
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
    "antimagic",
    "antimagic_adept",
    "orb_undeath",
    "orb_dragon",
    "orb_elements",
    "orb_destruction",
}
CHARACTER_OPS = {
    "learn_talent",
    "unlearn_talent",
    "set_talent",
    "learn_category",
    "unlearn_category",
    "set_mastery",
    "reset_category",
    "set_stat",
    "set_level",
    "set_identity",
    "set_campaign",
    "toggle",
    "permanent_action",
    "set_override",
    "clear_override",
    "set_pool_mode",
}
TOGGLE_NAMES = {"christmas", "writhing_ring", "adept_passive_fix"}
OVERRIDE_TARGETS = {"derived", "effective_levels", "mastery", "player"}
PLAYER_ATTRIBUTE_FIELDS = {
    "life", "max_life", "life_regen", "healing_factor", "healing_factor_max",
    "global_speed", "movement_speed", "combat_physspeed", "combat_spellspeed",
    "combat_mindspeed", "lite", "sight", "infravision", "stealth", "invisible",
    "see_stealth", "see_invisible", "esp_range", "mana_regen", "stamina_regen",
    "psi_regen", "equilibrium_regen", "vim_regen", "positive_regen",
    "negative_regen", "hate_regen", "paradox_regen", "soul_regen",
    "steam_regen", "insanity_regen", "air_regen",
}
POOL_MODES = {"computed", "manual"}
TALENT_MODES = {"activated", "sustained", "passive"}


class Checker:
    """Collects ``path: message`` problems for one fixture file."""

    def __init__(self, label: str) -> None:
        self.label = label
        self.errors: list[tuple[str, str]] = []

    # -- primitives -----------------------------------------------------
    def fail(self, path: str, message: str) -> None:
        self.errors.append((path or "$", message))

    def _wrong(self, path: str, expected: str, value) -> None:
        self.fail(path, f"expected {expected}, got {type(value).__name__}")

    def obj(self, value, path: str, *, required: bool = True) -> dict | None:
        if value is None and not required:
            return None
        if not isinstance(value, dict):
            self._wrong(path, "object", value)
            return None
        return value

    def arr(self, value, path: str, *, required: bool = True) -> list | None:
        if value is None and not required:
            return None
        if not isinstance(value, list):
            self._wrong(path, "array", value)
            return None
        return value

    def string(self, mapping: dict, key: str, path: str, *, enum=None, optional=False) -> str | None:
        if key not in mapping:
            if not optional:
                self.fail(f"{path}.{key}", "missing required string")
            return None
        value = mapping[key]
        if not isinstance(value, str):
            self._wrong(f"{path}.{key}", "string", value)
            return None
        if enum is not None and value not in enum:
            self.fail(f"{path}.{key}", f"unknown value {value!r}; expected one of {sorted(enum)}")
        return value

    def number(self, mapping: dict, key: str, path: str, *, optional=False) -> float | None:
        if key not in mapping:
            if not optional:
                self.fail(f"{path}.{key}", "missing required number")
            return None
        value = mapping[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            self._wrong(f"{path}.{key}", "number", value)
            return None
        return value

    def boolean(self, mapping: dict, key: str, path: str, *, optional=False) -> bool | None:
        if key not in mapping:
            if not optional:
                self.fail(f"{path}.{key}", "missing required boolean")
            return None
        value = mapping[key]
        if not isinstance(value, bool):
            self._wrong(f"{path}.{key}", "boolean", value)
            return None
        return value

    def number_map(self, value, path: str) -> None:
        mapping = self.obj(value, path)
        if mapping is None:
            return
        for key, item in mapping.items():
            if isinstance(item, bool) or not isinstance(item, (int, float)):
                self._wrong(f"{path}.{key}", "number", item)

    def string_array(self, mapping: dict, key: str, path: str, *, optional=False) -> list | None:
        if key not in mapping:
            if not optional:
                self.fail(f"{path}.{key}", "missing required array")
            return None
        values = self.arr(mapping[key], f"{path}.{key}")
        if values is None:
            return None
        for index, item in enumerate(values):
            if not isinstance(item, str):
                self._wrong(f"{path}.{key}[{index}]", "string", item)
        return values

    def enum(self, mapping: dict, key: str, path: str, allowed: set[str], *, optional=False) -> str | None:
        return self.string(mapping, key, path, enum=allowed, optional=optional)


def check_engine(check: Checker, value, path: str = "engine") -> None:
    engine = check.obj(value, path)
    if engine is None:
        return
    check.string(engine, "version", path)
    check.string(engine, "dlcHash", path)
    check.string_array(engine, "dlcs", path)


def check_engine_identity(check: Checker, doc: dict, path: str) -> None:
    check_engine(check, doc.get("engine"), f"{path}.engine")


def check_schema(check: Checker, doc: dict, path: str) -> None:
    schema = doc.get("schema")
    if schema != 1 or isinstance(schema, bool):
        check.fail(f"{path}.schema", f"expected the literal 1, got {schema!r}")


def _check_talents_types(check: Checker, value, path: str) -> None:
    mapping = check.obj(value, path)
    if mapping is None:
        return
    for key, entry in mapping.items():
        entry_path = f"{path}.{key}"
        item = check.obj(entry, entry_path)
        if item is None:
            continue
        check.boolean(item, "known", entry_path)
        check.number(item, "mastery", entry_path)


def _check_descriptor_choices(check: Checker, value, path: str) -> None:
    mapping = check.obj(value, path, required=False)
    if mapping is None:
        return
    for key, choices in mapping.items():
        inner = check.obj(choices, f"{path}.{key}")
        if inner is None:
            continue
        for choice_key, choice in inner.items():
            if not isinstance(choice, str):
                check._wrong(f"{path}.{key}.{choice_key}", "string", choice)


def _check_power_source(check: Checker, value, path: str) -> None:
    mapping = check.obj(value, path, required=False)
    if mapping is None:
        return
    for key, flag in mapping.items():
        if not isinstance(flag, bool):
            check._wrong(f"{path}.{key}", "boolean", flag)


def check_character_op(check: Checker, value, path: str) -> None:
    op = check.obj(value, path)
    if op is None:
        return
    name = check.enum(op, "op", path, CHARACTER_OPS)
    if name is None:
        return

    if name in {"learn_talent", "unlearn_talent", "set_talent", "learn_category", "unlearn_category", "set_mastery", "reset_category"}:
        check.string(op, "id", path)
    if name in {"learn_talent", "unlearn_talent"}:
        check.number(op, "level", path, optional=True)
        check.boolean(op, "free", path, optional=True)
    if name == "set_talent":
        check.number(op, "raw", path)
    if name == "learn_category":
        check.boolean(op, "free", path, optional=True)
    if name == "set_mastery":
        check.number(op, "mastery", path)
    if name == "set_stat":
        check.enum(op, "stat", path, STATS)
        check.number(op, "value", path)
        check.enum(op, "field", path, {"stats", "inc_stats"})
    if name == "set_level":
        check.number(op, "level", path)
    if name == "set_identity":
        for key in ("race", "subrace", "class", "subclass"):
            check.string(op, key, path)
        check.enum(op, "sex", path, SEXES)
    if name == "set_campaign":
        check.enum(op, "world", path, CAMPAIGNS)
        check.string(op, "difficulty", path)
        check.string(op, "permadeath", path)
    if name == "toggle":
        check.enum(op, "name", path, TOGGLE_NAMES)
        check.boolean(op, "value", path)
    if name == "permanent_action":
        check.enum(op, "action", path, PERMANENT_ACTIONS)
        rolls = check.arr(op.get("roll"), f"{path}.roll", required=False)
        if rolls is not None:
            for index, roll in enumerate(rolls):
                if isinstance(roll, bool) or not isinstance(roll, (int, float)):
                    check._wrong(f"{path}.roll[{index}]", "number", roll)
    if name in {"set_override", "clear_override"}:
        check.enum(op, "target", path, OVERRIDE_TARGETS)
        check.string(op, "id", path)
        if op.get("target") == "player":
            check.enum(op, "id", path, PLAYER_ATTRIBUTE_FIELDS)
        if name == "set_override":
            check.number(op, "value", path)
    if name == "set_pool_mode":
        check.enum(op, "mode", path, POOL_MODES)
        manual = check.obj(op.get("values"), f"{path}.values", required=False)
        if manual is not None:
            for key, item in manual.items():
                if isinstance(item, bool) or not isinstance(item, (int, float)):
                    check._wrong(f"{path}.values.{key}", "number", item)


def check_character_doc(check: Checker, value, path: str = "$") -> None:
    doc = check.obj(value, path)
    if doc is None:
        return
    check_schema(check, doc, path)

    base_path = f"{path}.identity"
    identity = check.obj(doc.get("identity"), base_path)
    if identity is not None:
        for key in ("race", "subrace", "class", "subclass"):
            check.string(identity, key, base_path)
        check.enum(identity, "sex", base_path, SEXES)

    campaign_path = f"{path}.campaign"
    campaign = check.obj(doc.get("campaign"), campaign_path)
    if campaign is not None:
        check.enum(campaign, "world", campaign_path, CAMPAIGNS)
        check.string(campaign, "difficulty", campaign_path)
        check.string(campaign, "permadeath", campaign_path)

    check.string(doc, "id", path)
    check.string(doc, "name", path)
    check.enum(doc, "origin", path, ORIGINS)
    check.number(doc, "level", path)

    base = check.obj(doc.get("base"), f"{path}.base")
    if base is not None:
        check.number_map(base.get("stats"), f"{path}.base.stats")
        check.number_map(base.get("inc_stats"), f"{path}.base.inc_stats")
        check.number_map(base.get("talents"), f"{path}.base.talents")
        check.number(base, "healing_factor", f"{path}.base", optional=True)
        _check_talents_types(check, base.get("talents_types"), f"{path}.base.talents_types")
        check.string_array(base, "permanent_items", f"{path}.base")

    ops = check.arr(doc.get("ops"), f"{path}.ops")
    if ops is not None:
        for index, op in enumerate(ops):
            check_character_op(check, op, f"{path}.ops[{index}]")

    overrides_path = f"{path}.overrides"
    overrides = check.obj(doc.get("overrides"), overrides_path)
    if overrides is not None:
        check.number_map(overrides.get("derived"), f"{overrides_path}.derived")
        check.number_map(overrides.get("effective_levels"), f"{overrides_path}.effective_levels")
        check.number_map(overrides.get("mastery"), f"{overrides_path}.mastery")
        if "player" in overrides:
            check.number_map(overrides.get("player"), f"{overrides_path}.player")
            for key in (overrides.get("player") or {}):
                if key not in PLAYER_ATTRIBUTE_FIELDS:
                    check.fail(f"{overrides_path}.player.{key}", "unknown player attribute")

    pools_path = f"{path}.pools"
    pools = check.obj(doc.get("pools"), pools_path)
    if pools is not None:
        check.enum(pools, "mode", pools_path, POOL_MODES)
        manual = check.obj(pools.get("manual"), f"{pools_path}.manual", required=False)
        if manual is not None:
            for key, item in manual.items():
                if isinstance(item, bool) or not isinstance(item, (int, float)):
                    check._wrong(f"{pools_path}.manual.{key}", "number", item)

    toggles_path = f"{path}.toggles"
    toggles = check.obj(doc.get("toggles"), toggles_path)
    if toggles is not None:
        for key in (
            "adept",
            "adept_passive_fix",
            "antimagic",
            "antimagic_adept",
            "christmas",
            "writhing_ring",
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
        ):
            check.boolean(toggles, key, toggles_path)
        check.enum(toggles, "heart", toggles_path, {"none", "corrupted", "eaten", "corrupted_eaten"})

    meta_path = f"{path}.meta"
    meta = check.obj(doc.get("meta"), meta_path)
    if meta is not None:
        check.string(meta, "createdAt", meta_path)
        check.string(meta, "updatedAt", meta_path)
        check.string(meta, "engineVersion", meta_path)
        check.string_array(meta, "dlcs", meta_path)

    vault_path = f"{path}.vault"
    vault = check.obj(doc.get("vault"), vault_path, required=False)
    if vault is not None:
        check.string(vault, "url", vault_path)
        check.string(vault, "raw_label", vault_path)
        check.string(vault, "game_version", vault_path)
        check.string_array(vault, "addons", vault_path)
        check.string(vault, "imported_at", vault_path)


def check_snapshot(check: Checker, value, path: str = "$") -> None:
    doc = check.obj(value, path)
    if doc is None:
        return
    check_schema(check, doc, path)
    check_engine_identity(check, doc, path)
    check.string(doc, "contextKey", path)

    context_path = f"{path}.context"
    context = check.obj(doc.get("context"), context_path)
    if context is not None:
        check.obj(context.get("player"), f"{context_path}.player")
        check.obj(context.get("derived"), f"{context_path}.derived")

    known_path = f"{path}.known"
    known = check.obj(doc.get("known"), known_path)
    if known is not None:
        check.number_map(known.get("talents"), f"{known_path}.talents")
        _check_talents_types(check, known.get("categories"), f"{known_path}.categories")

    check.number_map(doc.get("effectiveLevels"), f"{path}.effectiveLevels")

    pools_path = f"{path}.pools"
    pools = check.obj(doc.get("pools"), pools_path)
    if pools is not None:
        for key in ("stats", "class", "generic", "category", "prodigy"):
            check.number(pools, key, pools_path)
        check.boolean(pools, "manualApplied", pools_path)
        check.number_map(pools.get("sources"), f"{pools_path}.sources")

    prodigies_path = f"{path}.prodigies"
    prodigies = check.obj(doc.get("prodigies"), prodigies_path)
    if prodigies is not None:
        check.string_array(prodigies, "known", prodigies_path)
        if "ringGranted" in prodigies and prodigies["ringGranted"] is not None:
            if not isinstance(prodigies["ringGranted"], str):
                check._wrong(f"{prodigies_path}.ringGranted", "string or null", prodigies["ringGranted"])
        check.number(prodigies, "points", prodigies_path)
        slots = check.obj(prodigies.get("slots"), f"{prodigies_path}.slots")
        if slots is not None:
            for key in ("level25", "level42", "christmas", "ring"):
                check.boolean(slots, key, f"{prodigies_path}.slots")

    items_path = f"{path}.items"
    items = check.obj(doc.get("items"), items_path)
    if items is not None:
        permanent = check.arr(items.get("permanent"), f"{items_path}.permanent")
        if permanent is not None:
            for index, item_value in enumerate(permanent):
                item_path = f"{items_path}.permanent[{index}]"
                item = check.obj(item_value, item_path)
                if item is None:
                    continue
                check.string(item, "id", item_path)
                check.string(item, "name", item_path)
                check.number_map(item.get("carrierStats"), f"{item_path}.carrierStats")

    warnings = check.arr(doc.get("warnings"), f"{path}.warnings")
    if warnings is not None:
        for index, warning_value in enumerate(warnings):
            warning_path = f"{path}.warnings[{index}]"
            warning = check.obj(warning_value, warning_path)
            if warning is None:
                continue
            check.string(warning, "code", warning_path)
            check.string(warning, "message", warning_path)
            check.number(warning, "opIndex", warning_path, optional=True)
            check.string(warning, "talentId", warning_path, optional=True)
            check.string(warning, "categoryId", warning_path, optional=True)


def _check_category(check: Checker, value, path: str) -> None:
    category = check.obj(value, path)
    if category is None:
        return
    check.string(category, "id", path)
    check.string(category, "name", path)
    check.string(category, "type", path)
    check.boolean(category, "generic", path)
    check.number(category, "min_lev", path, optional=True)
    check.string(category, "description", path)
    check.string_array(category, "talentIds", path)
    masteries = check.arr(category.get("commonMasteries"), f"{path}.commonMasteries")
    if masteries is not None:
        for index, mastery in enumerate(masteries):
            if isinstance(mastery, bool) or not isinstance(mastery, (int, float)):
                check._wrong(f"{path}.commonMasteries[{index}]", "number", mastery)
    kinds = check.string_array(category, "sourceKinds", path)
    if kinds is not None:
        for index, kind in enumerate(kinds):
            if kind not in SOURCE_KINDS:
                check.fail(f"{path}.sourceKinds[{index}]", f"unknown source kind {kind!r}")


def _check_birth_choice(check: Checker, value, path: str) -> None:
    choice = check.obj(value, path)
    if choice is None:
        return
    check.string(choice, "name", path)
    check.number_map(choice.get("stats"), f"{path}.stats")
    check.number_map(choice.get("inc_stats"), f"{path}.inc_stats")
    check.number_map(choice.get("talents"), f"{path}.talents")
    _check_talents_types(check, choice.get("talents_types"), f"{path}.talents_types")
    _check_talents_types(
        check, choice.get("unlockable_talents_types"), f"{path}.unlockable_talents_types"
    )
    check.boolean(choice, "undead", path, optional=True)
    _check_power_source(check, choice.get("power_source"), f"{path}.power_source")
    _check_descriptor_choices(check, choice.get("descriptorChoices"), f"{path}.descriptorChoices")


def check_catalog(check: Checker, value, path: str = "$") -> None:
    doc = check.obj(value, path)
    if doc is None:
        return
    check_schema(check, doc, path)
    check_engine_identity(check, doc, path)
    check.string(doc, "generatedAt", path)

    campaigns = check.arr(doc.get("campaigns"), f"{path}.campaigns")
    if campaigns is not None:
        for index, value_item in enumerate(campaigns):
            item_path = f"{path}.campaigns[{index}]"
            item = check.obj(value_item, item_path)
            if item is None:
                continue
            check.enum(item, "id", item_path, CAMPAIGNS)
            check.string(item, "displayName", item_path)
            check.string_array(item, "difficulties", item_path)
            check.string_array(item, "permadeaths", item_path)
            check.boolean(item, "isDefault", item_path)

    for group in ("races", "classes"):
        entries = check.arr(doc.get(group), f"{path}.{group}")
        if entries is None:
            continue
        for index, value_item in enumerate(entries):
            item_path = f"{path}.{group}[{index}]"
            item = check.obj(value_item, item_path)
            if item is None:
                continue
            check.string(item, "name", item_path)
            subclasses = check.arr(item.get("subraces" if group == "races" else "subclasses"), f"{item_path}.subclasses")
            if subclasses is not None:
                for sub_index, sub_value in enumerate(subclasses):
                    _check_birth_choice(check, sub_value, f"{item_path}.subclasses[{sub_index}]")

    categories = check.arr(doc.get("categories"), f"{path}.categories")
    if categories is not None:
        for index, value_item in enumerate(categories):
            _check_category(check, value_item, f"{path}.categories[{index}]")

    talents = check.arr(doc.get("talents"), f"{path}.talents")
    if talents is not None:
        for index, value_item in enumerate(talents):
            item_path = f"{path}.talents[{index}]"
            item = check.obj(value_item, item_path)
            if item is None:
                continue
            check.string(item, "id", item_path)
            check.string(item, "name", item_path)
            check.string(item, "categoryId", item_path)
            check.number(item, "tier", item_path)
            check.number(item, "points", item_path)
            check.string(item, "image", item_path, optional=True)
            check.boolean(item, "generic", item_path)
            check.boolean(item, "hidden", item_path)
            check.boolean(item, "levelup_screen_break_line", item_path, optional=True)
            check.string_array(item, "sourceKinds", item_path)

    prodigies = check.arr(doc.get("prodigies"), f"{path}.prodigies")
    if prodigies is not None:
        for index, value_item in enumerate(prodigies):
            item_path = f"{path}.prodigies[{index}]"
            item = check.obj(value_item, item_path)
            if item is None:
                continue
            check.string(item, "id", item_path)
            check.string(item, "name", item_path)
            check.string(item, "categoryId", item_path)
            check.string(item, "description", item_path)
            check.string(item, "image", item_path, optional=True)
            check.string_array(item, "grantedTalents", item_path, optional=True)
            check.string_array(item, "grantedCategories", item_path, optional=True)
            check.string(item, "classEvolution", item_path, optional=True)

    optional = check.arr(doc.get("optionalCategories"), f"{path}.optionalCategories")
    if optional is not None:
        for index, value_item in enumerate(optional):
            item_path = f"{path}.optionalCategories[{index}]"
            item = check.obj(value_item, item_path)
            if item is None:
                continue
            check.string(item, "id", item_path)
            check.string(item, "name", item_path)
            check.enum(item, "source", item_path, SOURCE_KINDS)
            for campaign_index, campaign in enumerate(check.string_array(item, "campaigns", item_path) or []):
                if campaign not in CAMPAIGNS:
                    check.fail(f"{item_path}.campaigns[{campaign_index}]", f"unknown campaign {campaign!r}")
            check.string(item, "eligibility", item_path, optional=True)
            check.string(item, "description", item_path)

    items = check.arr(doc.get("permanentItems"), f"{path}.permanentItems")
    if items is not None:
        for index, value_item in enumerate(items):
            item_path = f"{path}.permanentItems[{index}]"
            item = check.obj(value_item, item_path)
            if item is None:
                continue
            check.string(item, "id", item_path)
            check.string(item, "name", item_path)
            check.string(item, "icon", item_path, optional=True)
            check.number_map(item.get("carrierStats"), f"{item_path}.carrierStats")
            check.string(item, "source", item_path)

    actions = check.arr(doc.get("permanentActions"), f"{path}.permanentActions")
    if actions is not None:
        for index, value_item in enumerate(actions):
            item_path = f"{path}.permanentActions[{index}]"
            item = check.obj(value_item, item_path)
            if item is None:
                continue
            check.enum(item, "id", item_path, PERMANENT_ACTIONS)
            check.string(item, "name", item_path)
            check.enum(item, "kind", item_path, {"consumable", "quest", "antimagic"})
            check.string(item, "description", item_path)
            check.string(item, "icon", item_path, optional=True)
            check.string(item, "logLine", item_path, optional=True)
            check.string(item, "eligibility", item_path, optional=True)


def check_preset_index(check: Checker, value, path: str = "$") -> None:
    doc = check.obj(value, path)
    if doc is None:
        return
    check_schema(check, doc, path)
    check_engine_identity(check, doc, path)
    check.enum(doc, "preset", path, PRESETS)
    check.boolean(doc, "adept", path)
    if "context" in doc:
        context = check.obj(doc["context"], f"{path}.context")
        if context is not None:
            check.obj(context.get("player"), f"{path}.context.player")
            check.obj(context.get("derived"), f"{path}.context.derived")
    categories = check.arr(doc.get("categories"), f"{path}.categories")
    if categories is not None:
        for index, value_item in enumerate(categories):
            item_path = f"{path}.categories[{index}]"
            item = check.obj(value_item, item_path)
            if item is None:
                continue
            check.string(item, "id", item_path)
            check.string(item, "name", item_path)
            check.string(item, "type", item_path)
            check.boolean(item, "generic", item_path)
            check.number(item, "talentCount", item_path)
            check.string(item, "bundle", item_path)


def check_preset_category(check: Checker, value, path: str = "$") -> None:
    doc = check.obj(value, path)
    if doc is None:
        return
    check_schema(check, doc, path)
    check_engine_identity(check, doc, path)
    check.enum(doc, "preset", path, PRESETS)
    check.boolean(doc, "adept", path)
    _check_category(check, doc.get("category"), f"{path}.category")

    talents = check.arr(doc.get("talents"), f"{path}.talents")
    if talents is not None:
        for index, value_item in enumerate(talents):
            item_path = f"{path}.talents[{index}]"
            item = check.obj(value_item, item_path)
            if item is None:
                continue
            check.string(item, "id", item_path)
            check.string(item, "name", item_path)
            check.string(item, "image", item_path, optional=True)
            check.number(item, "points", item_path)
            check.number(item, "mastery", item_path)
            check.number(item, "rawLevel", item_path)
            check.number(item, "effectiveLevel", item_path)
            check.string(item, "description", item_path)
            if "warnings" in item:
                warnings = check.arr(item["warnings"], f"{item_path}.warnings")
                if warnings is not None:
                    for warning_index, warning in enumerate(warnings):
                        if not isinstance(warning, str):
                            check._wrong(f"{item_path}.warnings[{warning_index}]", "string", warning)
            if "masteryVariants" in item:
                variants = check.arr(
                    item["masteryVariants"], f"{item_path}.masteryVariants"
                )
                if variants is not None:
                    for variant_index, variant_value in enumerate(variants):
                        variant_path = f"{item_path}.masteryVariants[{variant_index}]"
                        variant = check.obj(variant_value, variant_path)
                        if variant is None:
                            continue
                        check.number(variant, "mastery", variant_path)
                        check.number(variant, "effectiveLevel", variant_path)
                        check.string(variant, "description", variant_path)
                        if "warnings" in variant:
                            variant_warnings = check.arr(
                                variant["warnings"], f"{variant_path}.warnings"
                            )
                            if variant_warnings is not None:
                                for warning_index, warning in enumerate(
                                    variant_warnings
                                ):
                                    if not isinstance(warning, str):
                                        check._wrong(
                                            f"{variant_path}.warnings[{warning_index}]",
                                            "string",
                                            warning,
                                        )


def _check_random_character(check: Checker, value, path: str) -> None:
    doc = check.obj(value, path)
    if doc is None:
        return
    for key in ("race", "subrace", "class", "subclass", "name", "difficulty", "permadeath"):
        check.string(doc, key, path)
    check.enum(doc, "sex", path, SEXES)
    check.enum(doc, "campaign", path, CAMPAIGNS)


def check_random_character(check: Checker, value, path: str = "$") -> None:
    if isinstance(value, list):
        for index, item in enumerate(value):
            _check_random_character(check, item, f"{path}[{index}]")
    else:
        _check_random_character(check, value, path)


def check_vault(check: Checker, value, path: str = "$") -> None:
    doc = check.obj(value, path)
    if doc is None:
        return
    check.string(doc, "url", path, optional=True)
    check.obj(doc.get("player"), f"{path}.player")
    check.obj(doc.get("derived"), f"{path}.derived")

    character = check.obj(doc.get("character"), f"{path}.character", required=False)
    if character is not None:
        check.string(character, "name", f"{path}.character", optional=True)
        check.string(character, "raw_label", f"{path}.character", optional=True)
        check.boolean(character, "undead", f"{path}.character", optional=True)
        check.boolean(character, "antimagic_adept", f"{path}.character", optional=True)

    talents = check.arr(doc.get("talents"), f"{path}.talents")
    if talents is not None:
        for index, value_item in enumerate(talents):
            item_path = f"{path}.talents[{index}]"
            item = check.obj(value_item, item_path)
            if item is None:
                continue
            check.string(item, "name", item_path)
            if item.get("id") is not None:
                check.string(item, "id", item_path)
            check.string_array(item, "ids", item_path, optional=True)
            for key in ("category", "section", "source"):
                check.string(item, key, item_path, optional=True)
            for key in ("raw_level", "effective_level", "mastery"):
                check.number(item, key, item_path, optional=True)

    categories = check.arr(doc.get("talent_categories"), f"{path}.talent_categories")
    if categories is not None:
        for index, value_item in enumerate(categories):
            item_path = f"{path}.talent_categories[{index}]"
            item = check.obj(value_item, item_path)
            if item is None:
                continue
            check.string(item, "name", item_path)
            check.boolean(item, "known", item_path, optional=True)
            check.number(item, "mastery", item_path, optional=True)
            nested = check.arr(item.get("talents"), f"{item_path}.talents", required=False)
            if nested is not None:
                for nested_index, nested_value in enumerate(nested):
                    nested_path = f"{item_path}.talents[{nested_index}]"
                    nested_item = check.obj(nested_value, nested_path)
                    if nested_item is None:
                        continue
                    check.string(nested_item, "name", nested_path)
                    if nested_item.get("id") is not None:
                        check.string(nested_item, "id", nested_path)
                    check.number(nested_item, "raw_level", nested_path, optional=True)
                    check.number(nested_item, "effective_level", nested_path, optional=True)

    if "warnings" in doc:
        warnings = check.arr(doc["warnings"], f"{path}.warnings")
        if warnings is not None:
            for index, warning in enumerate(warnings):
                if not isinstance(warning, str):
                    check._wrong(f"{path}.warnings[{index}]", "string", warning)


# Ordered: the first matching pattern wins.
SCHEMAS: tuple[tuple[re.Pattern[str], str, Callable[[Checker, object], None]], ...] = (
    (re.compile(r"^catalog(?:[-_.].*)?\.json$"), "catalog", check_catalog),
    (re.compile(r"^snapshot[-_.].*\.json$"), "snapshot", check_snapshot),
    (re.compile(r"^snapshot\.json$"), "snapshot", check_snapshot),
    (re.compile(r"^preset[-_].*category.*\.json$"), "preset-category", check_preset_category),
    (re.compile(r"^preset[-_].*\.json$"), "preset-index", check_preset_index),
    (re.compile(r"^random[-_]character.*\.json$"), "random-character", check_random_character),
    (re.compile(r"^vault[-_].*\.json$"), "vault", check_vault),
    (re.compile(r"^character[-_].*\.json$"), "character-doc", check_character_doc),
)


def schema_for(filename: str) -> tuple[str, Callable[[Checker, object], None]] | None:
    for pattern, name, validator in SCHEMAS:
        if pattern.match(filename):
            return name, validator
    return None


def validate_file(path: Path) -> tuple[list[str], list[str], str | None]:
    """Return (errors, warnings, schema name) for one fixture file."""
    errors: list[str] = []
    warnings: list[str] = []
    label = path.name

    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as exc:
        return [f"{label}:$: could not read file: {exc}"], warnings, None
    try:
        value = json.loads(raw)
    except json.JSONDecodeError as exc:
        return [f"{label}:$: invalid JSON: {exc.msg} (line {exc.lineno}, column {exc.colno})"], warnings, None

    detected = schema_for(path.name)
    if detected is None:
        warnings.append(f"{label}:$: unknown fixture name; no schema registered, skipped")
        return errors, warnings, None

    schema_name, validator = detected
    check = Checker(label)
    validator(check, value)
    for error_path, message in check.errors:
        errors.append(f"{label}:{error_path}: {message}")
    return errors, warnings, schema_name


def iter_fixtures(dirs: Iterable[Path]) -> list[Path]:
    files: list[Path] = []
    for directory in dirs:
        if not directory.is_dir():
            continue
        for entry in sorted(directory.rglob("*")):
            if not entry.is_file():
                continue
            if entry.name.startswith("."):
                continue
            if entry.suffix.lower() != ".json":
                continue
            files.append(entry)
    return files


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--check",
        action="store_true",
        help="validate every fixture (the only supported mode)",
    )
    parser.add_argument(
        "--dir",
        action="append",
        default=None,
        metavar="PATH",
        help="fixture directory to scan; defaults to backend/fixtures and frontend/fixtures",
    )
    args = parser.parse_args(argv)

    dirs = [Path(item).expanduser().resolve() for item in args.dir] if args.dir else list(FIXTURE_DIRS)
    missing = [directory for directory in dirs if not directory.is_dir()]
    if missing and not args.dir:
        missing = []
    for directory in missing:
        print(f"error: fixture directory not found: {directory}", file=sys.stderr)
    if missing:
        return 2

    files = iter_fixtures(dirs)
    errors: list[str] = []
    warnings: list[str] = []
    validated = 0

    for path in files:
        file_errors, file_warnings, schema_name = validate_file(path)
        errors.extend(file_errors)
        warnings.extend(file_warnings)
        if schema_name is not None:
            validated += 1

    for warning in warnings:
        print(f"warn: {warning}")
    for error in errors:
        print(error)

    location = ", ".join(str(directory.relative_to(REPO_ROOT)) if directory.is_relative_to(REPO_ROOT) else str(directory) for directory in dirs)
    if errors:
        print(f"FAIL: {len(errors)} problem(s) in {len(files)} fixture file(s) ({location})")
        return 1
    print(f"OK: {validated} fixture(s) validated, {len(warnings)} warning(s) ({location})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
