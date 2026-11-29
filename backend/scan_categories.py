#!/usr/bin/env python3
"""Generate optional builder categories and category mastery lists.

The scan is source-based and stdlib-only.  It reads birth descriptors, literal
``learnTalentType`` / ``setTalentTypeMastery`` / ``learnAndMaster`` calls, the
escort reward table, and ``newTalentType`` metadata from the base game and the
installed DLC trees.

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

SCHEMA = 1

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
STARTING_BIRTH_BLOCK_RE = re.compile(r"\btalents_types\s*=\s*\{")
BIRTH_ENTRY_RE = re.compile(
    r'\["([^"]+)"\]\s*=\s*\{([^{}]*)\}', re.DOTALL
)
NUMBER_RE = re.compile(r"(?<![A-Za-z0-9_.])([0-9]+(?:\.[0-9]+)?)")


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


def _birth_masteries(text: str) -> Iterator[tuple[str, float]]:
    for block in _iter_blocks(text, BIRTH_BLOCK_RE):
        for match in BIRTH_ENTRY_RE.finditer(block):
            category, value = match.group(1), match.group(2)
            if "true" not in value and "known" not in value:
                continue
            numbers = [float(item) for item in NUMBER_RE.findall(value)]
            mastery = 1.0
            if numbers:
                bonus = numbers[0]
                mastery = bonus if bonus > 1 else 1.0 + bonus
            yield category, mastery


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

        if "/birth/" in path.as_posix():
            birth_categories.update(_starting_birth_categories(text))
            for category, mastery in _birth_masteries(text):
                # Unlockable birth trees are optional; starting trees are
                # filtered from the optional list by ``birth_categories``.
                _add(grants, category, "optional-campaign", campaign, mastery)
            continue

        for category in LEARN_TYPE_RE.findall(text):
            _add(grants, category, source, campaign, 1.0)
        for category, mastery in SET_MASTERY_RE.findall(text):
            _add(grants, category, source, campaign, float(mastery))
        for category in LEARN_AND_MASTER_RE.findall(text):
            _add(grants, category, source, campaign, 1.0)

        if source == "optional-escort":
            for block in _iter_blocks(text, TYPES_BLOCK_RE):
                for category, mastery in TYPES_ENTRY_RE.findall(block):
                    _add(grants, category, source, campaign, float(mastery))

    categories = []
    masteries: dict[str, list[float]] = {}
    for category in sorted(grants):
        entry = grants[category]
        masteries[category] = sorted(entry["masteries"])
        if category in birth_categories and entry["sources"] <= {"optional-campaign"}:
            continue
        source = min(entry["sources"], key=lambda item: SOURCE_PRIORITY[item])
        meta = metadata.get(category, {})
        categories.append(
            {
                "id": category,
                "name": meta.get("name", category),
                "source": source,
                "campaigns": sorted(entry["campaigns"]),
                "description": meta.get("description", ""),
            }
        )

    return (
        {"schema": SCHEMA, "categories": categories},
        {"schema": SCHEMA, "masteries": masteries},
    )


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
        default=Path(__file__).resolve().parent / "data",
        help="output directory (default: backend/data)",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="do not write; exit 1 if an output file is out of date",
    )
    args = parser.parse_args(list(argv) if argv is not None else None)

    optional, masteries = scan_engine(args.engine_root)
    outputs = {
        args.output_dir / "optional_categories.json": optional,
        args.output_dir / "category_masteries.json": masteries,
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
