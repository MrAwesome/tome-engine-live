#!/usr/bin/env python3
"""Generate optional builder categories and category mastery lists.

The scan is source-based and stdlib-only.  It reads birth descriptors, literal
``learnTalentType`` / ``setTalentTypeMastery`` / ``learnAndMaster`` calls, the
escort reward table, and ``newTalentType`` metadata from the base game and the
installed DLC trees.

Three extra rules keep the optional list truthful:

* grants guarded by a ``descriptor.class``/``subclass`` comparison are
  skipped when every named class already owns the tree in birth data, so they
  are not campaign-wide optional sources (``spell/storm`` and the
  ``lightning-overload.lua`` Archmage guard); race/subrace guards are never
  dropped, and an ``else`` branch is never attributed to the named classes
  because it covers their complement;
* categories granted by an ``is_class_evolution`` talent carry the evolution's
  birth descriptor name in ``eligibility`` so the client can hide them from
  other classes;
* ``internal_talents.json`` lists catalog ids referenced by a category but
  absent from the talent list, i.e. entries whose display name cannot resolve.

Run from the repository root::

    TOME_ROOT=~/code/t-engine4 python3 backend/scan_categories.py

Outputs are canonical JSON (sorted keys and lists, UTF-8, one trailing
newline), so two scans are byte-identical.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Iterable, Iterator

import data_version

SCHEMA = 1
DEFAULT_OUTPUT_DIR = Path(__file__).resolve().parent / "data"

SOURCE_ORDER = (
    "optional-prodigy",
    "optional-quest",
    "optional-trainer",
    "optional-escort",
    "optional-campaign",
)
SOURCE_PRIORITY = {name: index for index, name in enumerate(SOURCE_ORDER)}

TALENT_TYPE_RE = re.compile(r"\bnewTalentType\s*\{")
TALENT_TYPE_FIELD_RE = re.compile(r'\btype\s*=\s*"([^"]+)"')
TALENT_TYPE_NAME_RE = re.compile(r'\bname\s*=\s*_t\(\s*"([^"]*)"')
TALENT_TYPE_DESCRIPTION_RE = re.compile(r'\bdescription\s*=\s*_t\s*(?:\(\s*)?"([^"]*)"')
TALENT_TYPE_GENERIC_RE = re.compile(r"\bgeneric\s*=\s*true\b")

LEARN_TYPE_RE = re.compile(r'\blearnTalentType\s*\(\s*"([^"]+)"')
SET_MASTERY_RE = re.compile(
    r'\bsetTalentTypeMastery\s*\(\s*"([^"]+)"\s*,\s*([0-9]+(?:\.[0-9]+)?)'
)
LEARN_AND_MASTER_RE = re.compile(r'\blearnAndMaster\s*\(\s*self\s*,\s*"([^"]+)"')
TYPES_BLOCK_RE = re.compile(r"\btypes\s*=\s*\{")
TYPES_ENTRY_RE = re.compile(r'\["([^"]+)"\]\s*=\s*([0-9]+(?:\.[0-9]+)?)')

BIRTH_BLOCK_RE = re.compile(
    r"\b(?:unlockable_talents_types|talents_types)\s*=\s*\{"
)
BIRTH_DESCRIPTOR_RE = re.compile(r"\bnewBirthDescriptor\s*\{")
BIRTH_NAME_RE = re.compile(r'\bname\s*=\s*"([^"]+)"')
STARTING_BIRTH_BLOCK_RE = re.compile(r"\btalents_types\s*=\s*\{")
BIRTH_ENTRY_RE = re.compile(
    r'\["([^"]+)"\]\s*=\s*\{([^{}]*)\}', re.DOTALL
)
NUMBER_RE = re.compile(r"(?<![A-Za-z0-9_.])([0-9]+(?:\.[0-9]+)?)")

UBER_TALENT_RE = re.compile(r"\buberTalent\s*\{")
EVOLUTION_CLASS_RE = re.compile(r'\bis_class_evolution\s*=\s*"([^"]+)"')
BIRTH_GUARD_RE = re.compile(
    r'\.descriptor\.(class|subclass|race|subrace)\s*==\s*"([^"]+)"'
)
LUA_KEYWORD_RE = re.compile(
    r"\b(?:if|elseif|else|then|end|function|do|repeat|until)\b"
)

# ``T_LICH`` is a race evolution whose ``is_race_evolution`` is a function, so
# the scan cannot prove the descriptor it grants.  Keep the curated cases here.
CURATED_EVOLUTION_ELIGIBILITY = {"undead/lich": "Lich"}

# Cosmetic golem variants are unlocked from the Alchemist birth descriptor but
# are granted at runtime by ``makeAlchemistGolem``, outside a class guard.  The
# scanner therefore cannot attribute them to Alchemist on its own.
CURATED_CLASS_GATED_CATEGORIES = {
    "golem/drolem": "Alchemist",
    "golem/glass": "Alchemist",
}


def _strip_comments(text: str) -> str:
    """Remove Lua line comments while preserving newlines and strings."""
    out: list[str] = []
    quote: str | None = None
    index = 0
    while index < len(text):
        char = text[index]
        if quote is not None:
            out.append(char)
            if char == "\\" and index + 1 < len(text):
                out.append(text[index + 1])
                index += 2
                continue
            if char == quote:
                quote = None
            index += 1
            continue
        if char in "\"'":
            quote = char
            out.append(char)
            index += 1
            continue
        if char == "-" and text[index : index + 2] == "--":
            end = text.find("\n", index)
            if end < 0:
                break
            out.append("\n")
            index = end + 1
            continue
        out.append(char)
        index += 1
    return "".join(out)


def _strip_strings(text: str) -> str:
    """Blank quoted strings so brace counting ignores braces inside them."""
    out: list[str] = []
    quote: str | None = None
    index = 0
    while index < len(text):
        char = text[index]
        if quote is not None:
            if char == "\\" and index + 1 < len(text):
                out.append("  ")
                index += 2
                continue
            if char == quote:
                quote = None
            out.append(" ")
            index += 1
            continue
        if char in "\"'":
            quote = char
            out.append(" ")
            index += 1
            continue
        out.append(char)
        index += 1
    return "".join(out)


def _iter_blocks(text: str, opener: re.Pattern[str]) -> Iterator[str]:
    """Yield balanced blocks that begin with ``opener``."""
    code = _strip_strings(text)
    for match in opener.finditer(code):
        start = match.start()
        brace = code.find("{", start)
        if brace < 0:
            continue
        depth = 0
        for index in range(brace, len(code)):
            if code[index] == "{":
                depth += 1
            elif code[index] == "}":
                depth -= 1
                if depth == 0:
                    yield text[start : index + 1]
                    break


def _blank_lua_strings(text: str) -> str:
    """Blank quoted and long-bracket strings, preserving every offset.

    ``_strip_strings`` predates the long strings used in talent ``info``
    functions and stops early on them.  Guard detection needs a code-only view
    that understands ``[[...]]`` / ``[==[...]==]`` as well.
    """
    out = list(text)
    index = 0
    length = len(text)
    while index < length:
        char = text[index]
        if char in "\"'":
            quote = char
            out[index] = " "
            index += 1
            while index < length:
                current = text[index]
                if current == "\\" and index + 1 < length:
                    out[index] = " "
                    out[index + 1] = " "
                    index += 2
                    continue
                out[index] = " "
                index += 1
                if current == quote:
                    break
            continue
        if char == "[":
            equals = index + 1
            while equals < length and text[equals] == "=":
                equals += 1
            if equals < length and text[equals] == "[":
                closer = "]" + "=" * (equals - index - 1) + "]"
                end = text.find(closer, equals + 1)
                if end < 0:
                    end = length
                stop = min(end + len(closer), length)
                for position in range(index, stop):
                    out[position] = " "
                index = stop
                continue
        index += 1
    return "".join(out)


def _condition_descriptors(condition: str) -> tuple[str, ...]:
    return tuple(
        dict.fromkeys(
            descriptor
            for field, descriptor in BIRTH_GUARD_RE.findall(condition)
            if field in ("class", "subclass")
        )
    )


def _guarded_spans(text: str) -> list[tuple[int, int, tuple[str, ...], bool]]:
    """Return ``(start, end, descriptors)`` for every ``if``/``elseif`` branch.

    ``text`` must already have Lua comments stripped (``_strip_comments``), so
    a commented-out guard cannot create a span.  Each branch body only carries
    the descriptor conditions of its own condition.  An ``else`` branch always
    masks the enclosing guard: it covers the complement of the named classes,
    which the scan cannot enumerate, so its grants must stay optional.  The
    last tuple element marks a masking ``else``.
    """
    code = _blank_lua_strings(text)
    tokens = list(LUA_KEYWORD_RE.finditer(code))
    spans: list[tuple[int, int, tuple[str, ...], bool]] = []
    stack: list[dict] = []

    def close_branch(frame: dict, position: int) -> None:
        current = frame.get("current")
        if current is None:
            return
        start = current["start"]
        if start <= position:
            spans.append(
                (start, position, current["descriptors"], current.get("masks", False))
            )

    def then_index(token_index: int) -> int | None:
        probe = token_index + 1
        while probe < len(tokens):
            word = tokens[probe].group(0)
            if word == "then":
                return probe
            if word in ("if", "elseif", "else", "end", "until"):
                return None
            probe += 1
        return None

    for index, token in enumerate(tokens):
        word = token.group(0)
        if word in ("if", "elseif"):
            found = then_index(index)
            if found is None:
                continue
            then_token = tokens[found]
            descriptors = _condition_descriptors(
                text[token.end() : then_token.start()]
            )
            if word == "if":
                frame = {"kind": "if", "branches": [], "current": None}
                current = {"start": then_token.end(), "descriptors": descriptors}
                frame["branches"].append(current)
                frame["current"] = current
                stack.append(frame)
            elif stack and stack[-1]["kind"] == "if":
                frame = stack[-1]
                close_branch(frame, token.start())
                current = {"start": then_token.end(), "descriptors": descriptors}
                frame["branches"].append(current)
                frame["current"] = current
        elif word == "else":
            if not stack or stack[-1]["kind"] != "if":
                continue
            frame = stack[-1]
            close_branch(frame, token.start())
            # ``else`` is the complement of the named branches.  Those classes
            # owning the tree says nothing about every other character, so the
            # branch is always unattributed and its grants stay optional.
            current = {"start": token.end(), "descriptors": (), "masks": True}
            frame["branches"].append(current)
            frame["current"] = current
        elif word == "end":
            if not stack:
                continue
            frame = stack.pop()
            if frame["kind"] == "if":
                close_branch(frame, token.start())
        elif word in ("function", "do", "repeat"):
            stack.append({"kind": "block"})
        elif word == "until":
            if stack and stack[-1]["kind"] == "block":
                stack.pop()
    return spans


def _innermost_guard_descriptors(
    position: int, spans: list[tuple[int, int, tuple[str, ...], bool]]
) -> tuple[str, ...]:
    containing = sorted(
        (span for span in spans if span[0] <= position < span[1]),
        key=lambda span: span[1] - span[0],
    )
    for _start, _end, descriptors, masks in containing:
        if descriptors:
            return descriptors
        if masks:
            # An ``else`` covers classes the scan cannot name; keep the grant.
            return ()
    return ()


def _birth_ownership(text: str) -> dict[str, dict[str, float]]:
    """Map subclass name -> category -> mastery from ``talents_types`` only.

    Presence counts even when the entry is ``{false, 0.3}``: that is how
    Archmage owns ``spell/storm`` without having it auto-known.
    ``unlockable_talents_types`` does not count as ownership here, because
    every Rogue-family subclass can unlock poisons; that is why the
    assassin-lord guard must keep the optional entry.
    """
    ownership: dict[str, dict[str, float]] = {}
    for block in _iter_blocks(text, BIRTH_DESCRIPTOR_RE):
        name_match = BIRTH_NAME_RE.search(block)
        if not name_match:
            continue
        table: dict[str, float] = {}
        for types_block in _iter_blocks(block, STARTING_BIRTH_BLOCK_RE):
            for match in BIRTH_ENTRY_RE.finditer(types_block):
                category, value = match.group(1), match.group(2)
                table[category] = max(table.get(category, 0.0), _value_mastery(value))
        if table:
            ownership[name_match.group(1)] = table
    return ownership


def _birth_category_masteries(text: str) -> dict[str, dict[str, float]]:
    """Map subclass name -> every birth-table category -> mastery.

    Unlike ``_birth_ownership`` this includes ``unlockable_talents_types``; it
    recovers the mastery a dropped class-guarded grant would otherwise lose.
    """
    masteries: dict[str, dict[str, float]] = {}
    for block in _iter_blocks(text, BIRTH_DESCRIPTOR_RE):
        name_match = BIRTH_NAME_RE.search(block)
        if not name_match:
            continue
        table = masteries.setdefault(name_match.group(1), {})
        for category, mastery in _birth_masteries(block, require_known=False):
            table[category] = max(table.get(category, 0.0), mastery)
    return masteries


def _drop_class_guarded_grant(
    category: str,
    position: int,
    guarded: list[tuple[int, int, tuple[str, ...], bool]],
    ownership: dict[str, dict[str, float]],
    birth_masteries: dict[str, dict[str, float]],
    dropped_masteries: dict[str, set[float]],
    warnings: set[str],
    label: str,
) -> bool:
    """Return True when the grant is class-only and the class already owns it.

    A multi-subclass guard keeps the category if any named subclass does not
    have it in its starting ``talents_types``.  When the grant is dropped its
    birth mastery is carried over so ``category_masteries.json`` does not lose
    an entry silently.
    """
    descriptors = _innermost_guard_descriptors(position, guarded)
    if not descriptors:
        return False
    if not all(
        descriptor in ownership and category in ownership[descriptor]
        for descriptor in descriptors
    ):
        return False
    warnings.add(f"ignored class-guarded grant: {category} in {label}")
    values = dropped_masteries.setdefault(category, {1.0})
    for descriptor in descriptors:
        mastery = birth_masteries.get(descriptor, {}).get(category)
        if mastery is not None:
            values.add(mastery)
    return True


def _balanced_table_end(code: str, open_index: int) -> int:
    depth = 0
    for index in range(open_index, len(code)):
        char = code[index]
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return index + 1
    return len(code)


def _evolution_eligibility(text: str) -> dict[str, str]:
    """Map categories granted by a class evolution to its birth descriptor."""
    result: dict[str, str] = {}
    code = _blank_lua_strings(text)
    for match in UBER_TALENT_RE.finditer(code):
        brace = code.find("{", match.start())
        if brace < 0:
            continue
        section = text[match.start() : _balanced_table_end(code, brace)]
        evolution = EVOLUTION_CLASS_RE.search(section)
        if not evolution:
            continue
        descriptor = evolution.group(1)
        for category in LEARN_TYPE_RE.findall(section):
            result[category] = descriptor
        for category in LEARN_AND_MASTER_RE.findall(section):
            result[category] = descriptor
    return result


def _data_roots(root: Path) -> list[Path]:
    roots: list[Path] = []
    base = root / "game" / "modules" / "tome" / "data"
    if base.is_dir():
        roots.append(base)
    addons = root / "game" / "addons"
    if addons.is_dir():
        for addon in sorted(addons.iterdir()):
            if not addon.is_dir():
                continue
            for candidate in sorted(addon.rglob("data")):
                if candidate.is_dir() and any(
                    (candidate / name).is_dir()
                    for name in ("talents", "quests", "chats", "birth", "zones")
                ):
                    roots.append(candidate)
    unique: list[Path] = []
    seen: set[Path] = set()
    for path in roots:
        resolved = path.resolve()
        if resolved not in seen:
            seen.add(resolved)
            unique.append(path)
    return unique


def _classify(path: Path) -> tuple[str, str]:
    value = path.as_posix()
    campaign = "Orcs" if "/tome-orcs/" in value else "Maj'Eyal"
    if "/talents/uber/" in value or "prodigy" in value:
        return "optional-prodigy", campaign
    if "/quests/" in value:
        return "optional-quest", campaign
    if "EscortRewards.lua" in value or "worldly-knowledge.lua" in value:
        return "optional-escort", campaign
    if "/chats/" in value:
        return "optional-trainer", campaign
    return "optional-campaign", campaign


def _add(
    grants: dict[str, dict],
    category: str,
    source: str,
    campaign: str,
    mastery: float,
) -> None:
    if not category or "/" not in category:
        return
    entry = grants.setdefault(
        category,
        {"sources": set(), "campaigns": set(), "masteries": {1.0}},
    )
    entry["sources"].add(source)
    entry["campaigns"].add(campaign)
    entry["masteries"].add(round(float(mastery), 2))


def _value_mastery(value: str) -> float:
    numbers = [float(item) for item in NUMBER_RE.findall(value)]
    if not numbers:
        return 1.0
    bonus = numbers[0]
    return bonus if bonus > 1 else 1.0 + bonus


def _birth_masteries(
    text: str, *, require_known: bool = True
) -> Iterator[tuple[str, float]]:
    for block in _iter_blocks(text, BIRTH_BLOCK_RE):
        for match in BIRTH_ENTRY_RE.finditer(block):
            category, value = match.group(1), match.group(2)
            if require_known and "true" not in value and "known" not in value:
                continue
            yield category, _value_mastery(value)


def _starting_birth_categories(text: str) -> set[str]:
    """Categories granted by the starting ``talents_types`` table."""
    result: set[str] = set()
    for block in _iter_blocks(text, STARTING_BIRTH_BLOCK_RE):
        for match in BIRTH_ENTRY_RE.finditer(block):
            value = match.group(2)
            if "true" in value or "known" in value:
                result.add(match.group(1))
    return result


def _new_talent_type_metadata(text: str) -> dict[str, dict]:
    result: dict[str, dict] = {}
    for block in _iter_blocks(text, TALENT_TYPE_RE):
        type_match = TALENT_TYPE_FIELD_RE.search(block)
        if not type_match:
            continue
        category = type_match.group(1)
        name_match = TALENT_TYPE_NAME_RE.search(block)
        description_match = TALENT_TYPE_DESCRIPTION_RE.search(block)
        result[category] = {
            "name": name_match.group(1) if name_match else category,
            "description": description_match.group(1) if description_match else "",
            "generic": bool(TALENT_TYPE_GENERIC_RE.search(block)),
        }
    return result


def scan_engine(engine_root: Path | str) -> tuple[dict, dict]:
    """Return ``(optional_categories, category_masteries)`` payloads."""
    root = Path(engine_root).expanduser()
    roots = _data_roots(root)
    if not roots:
        raise FileNotFoundError(f"ToME data tree not found under {root}")

    grants: dict[str, dict] = {}
    birth_categories: set[str] = set()
    metadata: dict[str, dict] = {}
    eligibility: dict[str, str] = {}
    warnings: set[str] = set()
    ownership: dict[str, dict[str, float]] = {}
    birth_masteries: dict[str, dict[str, float]] = {}
    dropped_masteries: dict[str, set[float]] = {}

    paths: list[Path] = []
    for data_root in roots:
        paths.extend(sorted(data_root.rglob("*.lua")))
    escort = root / "game" / "modules" / "tome" / "class" / "EscortRewards.lua"
    if escort.is_file():
        paths.append(escort)

    for path in paths:
        try:
            text = _strip_comments(path.read_text(encoding="utf-8"))
        except OSError:
            continue
        metadata.update(_new_talent_type_metadata(text))
        source, campaign = _classify(path)
        label = (
            path.relative_to(root).as_posix()
            if path.is_relative_to(root)
            else path.name
        )
        eligibility.update(_evolution_eligibility(text))

        if "/birth/" in path.as_posix():
            birth_categories.update(_starting_birth_categories(text))
            for name, table in _birth_ownership(text).items():
                known = ownership.setdefault(name, {})
                for category, mastery in table.items():
                    known[category] = max(known.get(category, 0.0), mastery)
            for name, table in _birth_category_masteries(text).items():
                known = birth_masteries.setdefault(name, {})
                for category, mastery in table.items():
                    known[category] = max(known.get(category, 0.0), mastery)
            for category, mastery in _birth_masteries(text):
                # Unlockable birth trees are optional; starting trees are
                # filtered from the optional list by ``birth_categories``.
                _add(grants, category, "optional-campaign", campaign, mastery)
            continue

        guarded = _guarded_spans(text)
        for match in LEARN_TYPE_RE.finditer(text):
            category = match.group(1)
            if _drop_class_guarded_grant(
                category,
                match.start(),
                guarded,
                ownership,
                birth_masteries,
                dropped_masteries,
                warnings,
                label,
            ):
                continue
            _add(grants, category, source, campaign, 1.0)
        for match in SET_MASTERY_RE.finditer(text):
            category = match.group(1)
            if _drop_class_guarded_grant(
                category,
                match.start(),
                guarded,
                ownership,
                birth_masteries,
                dropped_masteries,
                warnings,
                label,
            ):
                continue
            _add(grants, category, source, campaign, float(match.group(2)))
        for match in LEARN_AND_MASTER_RE.finditer(text):
            category = match.group(1)
            if _drop_class_guarded_grant(
                category,
                match.start(),
                guarded,
                ownership,
                birth_masteries,
                dropped_masteries,
                warnings,
                label,
            ):
                continue
            _add(grants, category, source, campaign, 1.0)

        if source == "optional-escort":
            for block in _iter_blocks(text, TYPES_BLOCK_RE):
                for category, mastery in TYPES_ENTRY_RE.findall(block):
                    _add(grants, category, source, campaign, float(mastery))

    orphan_masteries: dict[str, list[float]] = {}
    for category, values in dropped_masteries.items():
        if category in grants:
            grants[category]["masteries"].update(values)
            continue
        if len(values) <= 1:
            warnings.add(
                f"kept class-owned mastery for {category} without a birth source"
            )
        orphan_masteries[category] = sorted(values)

    for category, descriptor in CURATED_EVOLUTION_ELIGIBILITY.items():
        if category in grants:
            eligibility[category] = descriptor
        else:
            warnings.add(f"curated eligibility skipped: {category} is not optional")

    for category, descriptor in CURATED_CLASS_GATED_CATEGORIES.items():
        if category in grants:
            eligibility[category] = descriptor
        else:
            warnings.add(f"curated eligibility skipped: {category} is not optional")

    categories = []
    masteries: dict[str, list[float]] = {}
    for category in sorted(orphan_masteries):
        masteries[category] = orphan_masteries[category]
    for category in sorted(grants):
        entry = grants[category]
        masteries[category] = sorted(entry["masteries"])
        if category in birth_categories and entry["sources"] <= {"optional-campaign"}:
            continue
        source = min(entry["sources"], key=lambda item: SOURCE_PRIORITY[item])
        meta = metadata.get(category, {})
        item = {
            "id": category,
            "name": meta.get("name", category),
            "source": source,
            "campaigns": sorted(entry["campaigns"]),
            "description": meta.get("description", ""),
        }
        if category in eligibility:
            item["eligibility"] = eligibility[category]
        categories.append(item)

    return (
        {
            "schema": SCHEMA,
            "categories": categories,
            "warnings": sorted(warnings),
        },
        {"schema": SCHEMA, "masteries": masteries},
    )


def scan_internal_talents(catalog_path: Path | str) -> dict:
    """Return catalog ids referenced by a category but absent from ``talents[]``.

    That is equivalent to no resolved display name in the current catalog: the
    catalog falls back to the raw id.  The frontend filters them out of search
    and availability without needing engine access.
    """
    path = Path(catalog_path)
    try:
        catalog = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise FileNotFoundError(f"catalog fixture not found: {path}") from exc
    if not isinstance(catalog, dict):
        raise ValueError(f"catalog fixture is not an object: {path}")

    known = {
        entry["id"]
        for entry in catalog.get("talents", [])
        if isinstance(entry, dict) and isinstance(entry.get("id"), str)
    }
    referenced: set[str] = set()
    for category in catalog.get("categories", []):
        if not isinstance(category, dict):
            continue
        for talent_id in category.get("talentIds", []):
            if isinstance(talent_id, str):
                referenced.add(talent_id)

    return {
        "schema": SCHEMA,
        "talents": sorted(referenced - known),
        "warnings": [],
    }


def canonical_json(value: object) -> bytes:
    text = json.dumps(
        value,
        ensure_ascii=False,
        allow_nan=False,
        indent=2,
        sort_keys=True,
    )
    return (text + "\n").encode("utf-8")


def write_data(path: Path | str, value: object) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(canonical_json(value))


def default_engine_root() -> Path:
    env = os.environ.get("TOME_ROOT")
    if env:
        return Path(env).expanduser()
    for candidate in (Path.home() / "t-engine4", Path.home() / "code" / "t-engine4"):
        if (candidate / "game" / "modules" / "tome" / "data").is_dir():
            return candidate
    return Path.home() / "t-engine4"


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--engine-root",
        type=Path,
        default=default_engine_root(),
        help="ToME engine checkout (default: $TOME_ROOT or ~/t-engine4)",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="output directory (default: backend/data)",
    )
    parser.add_argument(
        "--catalog",
        type=Path,
        default=Path(__file__).resolve().parent / "fixtures" / "catalog.json",
        help="catalog fixture used for internal_talents.json",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="do not write; exit 1 if an output file is out of date",
    )
    args = parser.parse_args(list(argv) if argv is not None else None)
    output_dir = args.output_dir or DEFAULT_OUTPUT_DIR
    data_version.ensure_output_allowed(
        "scan_categories",
        data_version.engine_version(args.engine_root),
        [output_dir],
        [DEFAULT_OUTPUT_DIR],
    )

    optional, masteries = scan_engine(args.engine_root)
    outputs = {
        output_dir / "optional_categories.json": optional,
        output_dir / "category_masteries.json": masteries,
        output_dir / "internal_talents.json": scan_internal_talents(args.catalog),
    }
    if args.check:
        for path, value in outputs.items():
            try:
                current = path.read_bytes()
            except FileNotFoundError:
                print(f"missing: {path}", file=sys.stderr)
                return 1
            if current != canonical_json(value):
                print(f"out of date: {path}", file=sys.stderr)
                return 1
        return 0

    for path, value in outputs.items():
        write_data(path, value)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
