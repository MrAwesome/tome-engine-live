#!/usr/bin/env python3
"""Generate ``backend/data/birth_dolls.json`` from ToME character-creation data.

The Birther assembles a "doll" for the preview pane: a body sprite plus the
starting equipment layers.  This scanner records the parts a renderer needs:

* per race/subrace, the doll spot table (``dolls_<spots>_female|male|all``),
  the sexless flag, and the base doll image set for each sex;
* per subclass, the class-icon slug and the image names of the starting kit,
  in the order ``Actor:updateModdableTile`` stacks them.

Source rules (verified against the engine, not re-derived here):

* ``game/modules/tome/dialogs/Birther.lua`` ``resetAttachementSpots``:
  ``"dolls_"..moddable_attachement_spots.."_female|male|all"``; a sexless
  descriptor always forces ``_all``.  The value comes from the subrace and
  falls back to the race.
* ``Birther.lua`` ``setSubclassIcon``: ``class-icons/`` + slug + ``_32_bg.png``,
  slug = name lowercased with every non ``[a-z0-9]`` replaced by ``_``;
  ``unknown_32_bg.png`` when the file is missing.
* ``game/modules/tome/data/gfx/shockbolt/attachements.lua`` (and addon copies
  under ``overload/data/gfx/shockbolt/``) hold the ``dolls.*`` spot tables and
  their ``base`` cell size.
* ``game/modules/tome/class/Actor.lua`` ``updateModdableTile`` fixes the layer
  order (shadow, base, weapon backs, feet, lower body, upper body, head, head
  underwear, hands, quiver, mainhand, offhand).  Hair, horns and the other
  cosmetic layers are selected during character creation and are deliberately
  outside this fixed race+class stack.
* Starting kits come from ``resolvers.equipbirth`` lists in
  ``data/birth/classes`` and the DLC ``data/birth`` descriptors; the
  ``Birther:fakeEquip`` probe fills only the first free slot (falling back to
  ``offslot``), so quick-swap-only items are not drawn.
* Object tiles come from ``game/modules/tome/resolvers.lua``
  ``resolvers.calc.moddable_tile`` and the orc
  ``resolvers.calc.orcs_moddable_tile`` (steamsaw front/back).  A literal
  ``moddable_tile`` string is used as-is (Rags of the Sanctuary).

Run from the repository root::

    python3 -m backend.scan_dolls --engine-root ~/code/t-engine4

The output is canonical JSON: sorted object keys, UTF-8, one trailing newline.
No timestamps or local paths are written, so two scans are byte-identical.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Any, Iterable, Iterator

import data_version

SCHEMA = 1
DATA_FILENAME = "birth_dolls.json"

_REPO_BACKEND = Path(__file__).resolve().parent
DEFAULT_OUTPUT = _REPO_BACKEND / "data" / DATA_FILENAME

# game/modules/tome/class/Actor.lua updateModdableTile (fixed race+class part).
LAYER_ORDER = [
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
]

DEFAULTS = {
    "shadow": "base_shadow_01.png",
    "base": "base_01.png",
    "lower_underwear": "lower_body_01.png",
    "upper_underwear": "upper_body_01.png",
    "icon_fallback": "unknown_32_bg.png",
}

# game/modules/tome/resolvers.lua resolvers.calc.moddable_tile
# plus addon data/resolvers.lua resolvers.calc.orcs_moddable_tile.
# Each value is a material-level list (index 0 = level 1); "%s" is replaced
# with "right"/"left" by Actor:updateModdableTile.
MODDABLE_TILE_SLOTS: dict[str, dict[str, list[str]]] = {
    "cloak": {
        "main": [
            "cloak_%s_07",
            "cloak_%s_08",
            "cloak_%s_08",
            "cloak_%s_09",
            "cloak_%s_09",
        ],
    },
    "massive": {
        "main": [
            "upper_body_20",
            "upper_body_21",
            "upper_body_22",
            "upper_body_24",
            "upper_body_23",
        ],
        "lower": [
            "lower_body_09",
            "lower_body_10",
            "lower_body_11",
            "lower_body_13",
            "lower_body_12",
        ],
    },
    "light": {
        "main": [
            "upper_body_29",
            "upper_body_30",
            "upper_body_31",
            "upper_body_32",
            "upper_body_33",
        ],
        "lower": [
            "lower_body_03",
            "lower_body_04",
            "lower_body_05",
            "lower_body_14",
            "lower_body_15",
        ],
    },
    "heavy": {
        "main": [
            "upper_body_25",
            "upper_body_11",
            "upper_body_26",
            "upper_body_28",
            "upper_body_27",
        ],
        "lower": [
            "lower_body_16",
            "lower_body_08",
            "lower_body_17",
            "lower_body_18",
            "lower_body_19",
        ],
    },
    "robe": {
        "main": [
            "upper_body_34",
            "upper_body_35",
            "upper_body_36",
            "upper_body_37",
            "upper_body_38",
        ],
    },
    "shield": {
        "main": [
            "%s_hand_10_01",
            "%s_hand_11_01",
            "%s_hand_11_02",
            "%s_hand_12_01",
            "%s_hand_12_02",
        ],
    },
    "staff": {
        "main": [
            "%s_hand_08_01",
            "%s_hand_08_03",
            "%s_hand_08_02",
            "%s_hand_08_04",
            "%s_hand_08_05",
        ],
    },
    "leather_boots": {
        "main": ["feet_04", "feet_10", "feet_10", "feet_11", "feet_11"],
    },
    "gloves": {
        "main": ["hands_02", "hands_02", "hands_08", "hands_08", "hands_09"],
    },
    "sword": {
        "main": [
            "%s_hand_04_01",
            "%s_hand_04_02",
            "%s_hand_04_03",
            "%s_hand_04_04",
            "%s_hand_04_05",
        ],
    },
    "2hsword": {
        "main": [
            "%s_2hsword_01",
            "%s_2hsword_02",
            "%s_2hsword_03",
            "%s_2hsword_04",
            "%s_2hsword_05",
        ],
    },
    "wizard_hat": {
        "main": ["head_21", "head_21", "head_22", "head_22", "head_23"],
    },
    "trident": {
        "main": [
            "%s_hand_13_01",
            "%s_hand_13_02",
            "%s_hand_13_03",
            "%s_hand_13_04",
            "%s_hand_13_05",
        ],
    },
    "whip": {
        "main": ["%s_hand_09"],
    },
    "mace": {
        "main": [
            "%s_hand_05_01",
            "%s_hand_05_02",
            "%s_hand_05_03",
            "%s_hand_05_04",
            "%s_hand_05_05",
        ],
    },
    "2hmace": {
        "main": [
            "%s_2hmace_01",
            "%s_2hmace_02",
            "%s_2hmace_03",
            "%s_2hmace_04",
            "%s_2hmace_05",
        ],
    },
    "axe": {
        "main": [
            "%s_hand_06_01",
            "%s_hand_06_02",
            "%s_hand_06_03",
            "%s_hand_06_04",
            "%s_hand_06_05",
        ],
    },
    "2haxe": {
        "main": [
            "%s_2haxe_01",
            "%s_2haxe_02",
            "%s_2haxe_03",
            "%s_2haxe_04",
            "%s_2haxe_05",
        ],
    },
    "bow": {
        "main": [
            "%s_hand_01_01",
            "%s_hand_01_02",
            "%s_hand_01_03",
            "%s_hand_01_04",
            "%s_hand_01_05",
        ],
    },
    "sling": {
        "main": [
            "%s_hand_02_01",
            "%s_hand_02_02",
            "%s_hand_02_03",
            "%s_hand_02_04",
            "%s_hand_02_05",
        ],
    },
    "dagger": {
        "main": [
            "%s_hand_03_01",
            "%s_hand_03_02",
            "%s_hand_03_03",
            "%s_hand_03_04",
            "%s_hand_03_05",
        ],
    },
    "mindstar": {
        "main": [
            "mindstar_mossy_%s_01",
            "mindstar_vines_%s_01",
            "mindstar_thorn_%s_01",
            "mindstar_pulsing_%s_01",
            "mindstar_living_%s_01",
        ],
    },
    "helm": {"main": ["head_05", "head_06", "head_08", "head_10", "head_09"]},
    "leather_cap": {
        "main": ["head_03", "head_03", "head_19", "head_19", "head_20"],
    },
    "mummy_wrapping": {
        "main": ["special/mummy_wrappings"],
    },
    "gauntlets": {
        "main": ["hands_03", "hands_04", "hands_05", "hands_07", "hands_06"],
    },
    "heavy_boots": {
        "main": ["feet_06", "feet_06", "feet_07", "feet_09", "feet_08"],
    },
    "quiver": {
        "main": ["quiver_01", "quiver_02", "quiver_03", "quiver_04", "quiver_05"],
    },
    "shotbag": {
        "main": [
            "shotbag_01",
            "shotbag_02",
            "shotbag_03",
            "shotbag_04",
            "shotbag_05",
        ],
    },
    "gembag": {
        "main": [
            "gembag_01",
            "gembag_02",
            "gembag_03",
            "gembag_04",
            "gembag_05",
        ],
    },
    "steamgun": {
        "main": [
            "%s_steamgun_front_iron",
            "%s_steamgun_front_steel",
            "%s_steamgun_front_dsteel",
            "%s_steamgun_front_stralite",
            "%s_steamgun_front_voratun",
        ],
        "back": [
            "%s_steamgun_back_iron",
            "%s_steamgun_back_steel",
            "%s_steamgun_back_dsteel",
            "%s_steamgun_back_stralite",
            "%s_steamgun_back_voratun",
        ],
    },
    "leather_hat": {
        "main": [
            "gunslinger_hat_rough",
            "gunslinger_hat_rough",
            "gunslinger_hat_hardened",
            "gunslinger_hat_rough",
            "gunslinger_hat_drakeskin",
        ],
    },
    "steamsaw": {
        "main": [
            "%s_steamsaw_front_iron",
            "%s_steamsaw_front_steel",
            "%s_steamsaw_front_dsteel",
            "%s_steamsaw_front_stralite",
            "%s_steamsaw_front_voratun",
        ],
        "back": [
            "%s_steamsaw_back_iron",
            "%s_steamsaw_back_steel",
            "%s_steamsaw_back_dsteel",
            "%s_steamsaw_back_stralite",
            "%s_steamsaw_back_voratun",
        ],
    },
}

_LONG_OPEN = re.compile(r"\[(=*)\[")
_LONG_COMMENT_OPEN = re.compile(r"--\[(=*)\[")

_RESOLVER_TILE = re.compile(
    r"resolvers\.(?P<fn>orcs_moddable_tile|moddable_tile)"
    r"\(\s*\"(?P<slot>[^\"]+)\"\s*\)"
)
_QUOTED = re.compile(r'^(?:_t)?"((?:[^"\\]|\\.)*)"$')
_ICON_SLUG = re.compile(r"[^a-z0-9]")

_RACE_PATCH = re.compile(
    r'getBirthDescriptor\(\s*"race"\s*,\s*"([^"]+)"\s*\)'
    r'\.descriptor_choices\.subrace'
    r'(?:\[\s*"([^"]+)"\s*\]|\.([A-Za-z0-9_]+))\s*=\s*"allow"'
)
_CLASS_PATCH = re.compile(
    r'getBirthDescriptor\(\s*"class"\s*,\s*"([^"]+)"\s*\)'
    r'\.descriptor_choices\.subclass'
    r'(?:\[\s*"([^"]+)"\s*\]|\.([A-Za-z0-9_]+))\s*=\s*"allow"'
)


# ---------------------------------------------------------------------------
# minimal Lua block reader (no engine execution)


def _strip_comments(text: str) -> str:
    out: list[str] = []
    quote: str | None = None
    long_end: str | None = None
    i = 0
    while i < len(text):
        if long_end is not None:
            if text.startswith(long_end, i):
                out.append(long_end)
                i += len(long_end)
                long_end = None
                continue
            out.append(text[i])
            i += 1
            continue
        char = text[i]
        if quote is not None:
            out.append(char)
            if char == "\\" and i + 1 < len(text):
                out.append(text[i + 1])
                i += 2
                continue
            if char == quote:
                quote = None
            i += 1
            continue
        if char in "\"'":
            quote = char
            out.append(char)
            i += 1
            continue
        if char == "[":
            match = _LONG_OPEN.match(text, i)
            if match:
                long_end = "]" + match.group(1) + "]"
                out.append(match.group(0))
                i = match.end()
                continue
        if char == "-" and text[i : i + 2] == "--":
            match = _LONG_COMMENT_OPEN.match(text, i)
            if match:
                long_end = "]" + match.group(1) + "]"
                close = text.find(long_end, match.end())
                i = len(text) if close == -1 else close + len(long_end)
                long_end = None
                continue
            newline = text.find("\n", i)
            if newline == -1:
                break
            i = newline
            continue
        out.append(char)
        i += 1
    return "".join(out)


def _code_only(line: str) -> str:
    """Remove comments and quoted/long strings, for brace counting only."""
    out: list[str] = []
    quote: str | None = None
    long_end: str | None = None
    i = 0
    while i < len(line):
        if long_end is not None:
            if line.startswith(long_end, i):
                i += len(long_end)
                long_end = None
                continue
            i += 1
            continue
        char = line[i]
        if quote is not None:
            if char == "\\" and i + 1 < len(line):
                i += 2
                continue
            if char == quote:
                quote = None
            i += 1
            continue
        if char in "\"'":
            quote = char
            i += 1
            continue
        if char == "[":
            match = _LONG_OPEN.match(line, i)
            if match:
                long_end = "]" + match.group(1) + "]"
                i = match.end()
                continue
        if char == "-" and line[i : i + 2] == "--":
            break
        out.append(char)
        i += 1
    return "".join(out)


def iter_blocks(text: str, opener: str, *, source: str = "<lua>") -> Iterator[str]:
    """Yield balanced ``opener...{...}`` blocks.

    ToME data writes some descriptors as ``newBirthDescriptor`` with the brace
    on the next line, so the reader waits for the first ``{`` before testing
    for the matching close.
    """
    lines = text.splitlines()
    index = 0
    while index < len(lines):
        if not lines[index].lstrip().startswith(opener):
            index += 1
            continue
        depth = 0
        seen_brace = False
        start = index
        for end in range(index, len(lines)):
            code = _code_only(lines[end])
            if "{" in code:
                seen_brace = True
            depth += code.count("{") - code.count("}")
            if seen_brace and depth <= 0:
                yield "\n".join(lines[start : end + 1])
                index = end + 1
                break
        else:
            raise ValueError(f"{source}: unterminated {opener} block at line {start + 1}")


def _split_top_level(inner: str) -> list[str]:
    """Split the inside of a Lua table into top-level entries."""
    parts: list[str] = []
    current: list[str] = []
    depth = 0
    quote: str | None = None
    i = 0
    while i < len(inner):
        char = inner[i]
        if quote is not None:
            current.append(char)
            if char == "\\" and i + 1 < len(inner):
                current.append(inner[i + 1])
                i += 2
                continue
            if char == quote:
                quote = None
            i += 1
            continue
        if char == "[":
            match = _LONG_OPEN.match(inner, i)
            if match:
                long_end = "]" + match.group(1) + "]"
                close = inner.find(long_end, match.end())
                if close == -1:
                    current.append(inner[i:])
                    break
                current.append(inner[i : close + len(long_end)])
                i = close + len(long_end)
                continue
            current.append(char)
        elif char in "\"'":
            quote = char
            current.append(char)
        elif char == "{":
            depth += 1
            current.append(char)
        elif char == "}":
            depth -= 1
            current.append(char)
        elif depth == 0 and char == ",":
            parts.append("".join(current))
            current = []
        elif depth == 0 and char == "\n":
            tentative = "".join(current).strip()
            if not tentative:
                current = []
            elif tentative.endswith("="):
                current.append(char)
            elif "function" in tentative and not tentative.endswith(("end", "end,")):
                current.append(char)
            else:
                parts.append(tentative)
                current = []
        else:
            current.append(char)
        i += 1
    parts.append("".join(current))
    return [part.strip() for part in parts if part.strip()]


def _table_inner(block: str) -> str:
    start = block.find("{")
    end = block.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError(f"no table body in block: {block[:60]!r}")
    return block[start + 1 : end]


def table_entries(block: str) -> dict[str, str]:
    """Return top-level ``key = value`` entries of a Lua table block."""
    entries: dict[str, str] = {}
    for part in _split_top_level(_table_inner(block)):
        match = re.match(
            r"^(?:\[\s*[\"']([^\"']+)[\"']\s*\]|([A-Za-z_][A-Za-z0-9_]*))\s*=\s*(.*)$",
            part,
            re.S,
        )
        if match:
            key = match.group(1) or match.group(2)
            entries[key] = match.group(3).strip()
    return entries


def _string(value: str | None) -> str | None:
    if value is None:
        return None
    match = _QUOTED.match(value.strip())
    return match.group(1) if match else None


def _truthy(value: str | None) -> bool:
    if value is None:
        return False
    value = value.strip()
    return value.startswith("1") or value == "true"


def _nested(entries: dict[str, str], key: str) -> dict[str, str]:
    raw = entries.get(key)
    if raw is None or not raw.strip().startswith("{"):
        return {}
    return table_entries(raw)


def _relative(root: Path, path: Path) -> str:
    return path.relative_to(root).as_posix()


# ---------------------------------------------------------------------------
# engine discovery


def _engine_root(default: Path | None = None) -> Path:
    env = os.environ.get("TOME_ROOT")
    if env:
        return Path(env).expanduser()
    candidates = [Path.home() / "t-engine4", Path.home() / "code" / "t-engine4"]
    for candidate in candidates:
        if (candidate / "game/modules/tome").is_dir():
            return candidate
    return default or candidates[0]


def _addon_dirs(root: Path, tail: str) -> list[Path]:
    dirs: list[Path] = []
    addons = root / "game" / "addons"
    if not addons.is_dir():
        return dirs
    for addon in sorted(addons.iterdir()):
        if addon.is_dir():
            dirs.extend(sorted(addon.rglob(tail)))
    unique: list[Path] = []
    seen: set[Path] = set()
    for path in dirs:
        resolved = path.resolve()
        if path.is_dir() and resolved not in seen:
            seen.add(resolved)
            unique.append(path)
    return unique


def _birth_dirs(root: Path) -> list[Path]:
    dirs = [root / "game/modules/tome/data/birth"]
    dirs.extend(_addon_dirs(root, "data/birth"))
    unique: list[Path] = []
    seen: set[Path] = set()
    for path in dirs:
        resolved = path.resolve()
        if path.is_dir() and resolved not in seen:
            seen.add(resolved)
            unique.append(path)
    return unique


def _object_dirs(root: Path) -> list[Path]:
    dirs = [root / "game/modules/tome/data/general/objects"]
    dirs.extend(_addon_dirs(root, "data/general/objects"))
    unique: list[Path] = []
    seen: set[Path] = set()
    for path in dirs:
        resolved = path.resolve()
        if path.is_dir() and resolved not in seen:
            seen.add(resolved)
            unique.append(path)
    return unique


def _icon_dirs(root: Path) -> list[Path]:
    dirs = [root / "game/modules/tome/data/gfx/class-icons"]
    dirs.extend(_addon_dirs(root, "data/gfx/class-icons"))
    unique: list[Path] = []
    seen: set[Path] = set()
    for path in dirs:
        resolved = path.resolve()
        if path.is_dir() and resolved not in seen:
            seen.add(resolved)
            unique.append(path)
    return unique


_MODDABLE_RESOLVER_DEF = re.compile(
    r"function\s+resolvers\.calc\.(?:moddable_tile|orcs_moddable_tile)\b"
)


def _resolver_source_files(root: Path) -> list[str]:
    """Return the core and addon resolver files that define doll slots."""
    core = root / "game/modules/tome/resolvers.lua"
    paths: list[Path] = [core] if core.is_file() else []
    addons = root / "game/addons"
    addon_paths: list[Path] = []
    if addons.is_dir():
        for addon in sorted(addons.iterdir()):
            if not addon.is_dir():
                continue
            for path in sorted(addon.rglob("data/resolvers.lua")):
                if not path.is_file():
                    continue
                text = path.read_text(encoding="utf-8", errors="replace")
                if _MODDABLE_RESOLVER_DEF.search(text):
                    addon_paths.append(path)
    paths.extend(sorted(addon_paths, key=lambda path: _relative(root, path)))
    unique: list[Path] = []
    seen: set[Path] = set()
    for path in paths:
        resolved = path.resolve()
        if resolved not in seen:
            seen.add(resolved)
            unique.append(path)
    return [_relative(root, path) for path in unique]


def _attachment_source_files(root: Path) -> list[str]:
    """Return core and addon ``dolls.*`` attachment tables in stable order."""
    core = root / "game/modules/tome/data/gfx/shockbolt/attachements.lua"
    paths: list[Path] = [core] if core.is_file() else []
    addon_paths: list[Path] = []
    for directory in _addon_dirs(root, "overload/data/gfx/shockbolt"):
        addon_paths.extend(sorted(directory.glob("attachements*.lua")))
    paths.extend(sorted(addon_paths, key=lambda path: _relative(root, path)))
    unique: list[Path] = []
    seen: set[Path] = set()
    for path in paths:
        resolved = path.resolve()
        if resolved not in seen:
            seen.add(resolved)
            unique.append(path)
    return [_relative(root, path) for path in unique]


# ---------------------------------------------------------------------------
# descriptor scanning


def _birth_files(root: Path) -> list[Path]:
    files: list[Path] = []
    for directory in _birth_dirs(root):
        files.extend(sorted(directory.rglob("*.lua")))
    unique: list[Path] = []
    seen: set[Path] = set()
    for path in files:
        resolved = path.resolve()
        if path.is_file() and resolved not in seen:
            seen.add(resolved)
            unique.append(path)
    return unique


def _descriptors(files: Iterable[Path]) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    for path in files:
        text = _strip_comments(path.read_text(encoding="utf-8"))
        for block in iter_blocks(text, "newBirthDescriptor", source=str(path)):
            entries = table_entries(block)
            kind = _string(entries.get("type"))
            name = _string(entries.get("name"))
            if kind is None or name is None:
                continue
            copy = _nested(entries, "copy")
            found.append(
                {
                    "path": path,
                    "block": block,
                    "kind": kind,
                    "name": name,
                    "entries": entries,
                    "copy": copy,
                    "choices": _nested(entries, "descriptor_choices"),
                }
            )
    return found


def _allowed(choices: dict[str, str], key: str) -> list[str]:
    table = _nested(choices, key)
    return sorted(name for name, value in table.items() if _string(value) == "allow")


def _patch_pairs(files: Iterable[Path], pattern: re.Pattern[str]) -> dict[str, set[str]]:
    patches: dict[str, set[str]] = {}
    for path in files:
        text = _strip_comments(path.read_text(encoding="utf-8"))
        for match in pattern.finditer(text):
            parent, quoted, bare = match.groups()
            child = quoted or bare
            if child:
                patches.setdefault(parent, set()).add(child)
    return patches


# ---------------------------------------------------------------------------
# objects and equipment


def _object_index(root: Path) -> tuple[dict[str, dict[str, str]], dict[str, dict[str, str]]]:
    by_define_as: dict[str, dict[str, str]] = {}
    by_name: dict[str, dict[str, str]] = {}
    for directory in _object_dirs(root):
        for path in sorted(directory.glob("*.lua")):
            text = _strip_comments(path.read_text(encoding="utf-8"))
            for block in iter_blocks(text, "newEntity", source=str(path)):
                entries = table_entries(block)
                define_as = _string(entries.get("define_as"))
                if define_as and define_as not in by_define_as:
                    by_define_as[define_as] = entries
                name = _string(entries.get("name"))
                if name and name not in by_name:
                    by_name[name] = entries
    return by_define_as, by_name


def _chain(
    entries: dict[str, str], by_define_as: dict[str, dict[str, str]]
) -> list[dict[str, str]]:
    chain: list[dict[str, str]] = []
    current: dict[str, str] | None = entries
    seen: set[int] = set()
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        chain.append(current)
        base = _string(current.get("base"))
        current = by_define_as.get(base) if base else None
    return chain


def _lookup(chain: list[dict[str, str]], key: str) -> str | None:
    for entries in chain:
        if key in entries:
            return entries[key]
    return None


def _pick(values: list[str], material_level: int) -> str:
    index = max(1, min(material_level, len(values))) - 1
    return values[index]


def _format_tile(tile: str, side: str) -> str:
    # Lua string.format ignores extra arguments; each entry has at most one %s.
    return tile.replace("%s", side, 1)


def _resolve_entity(
    entries: dict[str, str], by_define_as: dict[str, dict[str, str]]
) -> dict[str, Any]:
    chain = _chain(entries, by_define_as)
    material_raw = _lookup(chain, "material_level")
    material_level = 1
    if material_raw is not None:
        match = re.match(r"\d+", material_raw.strip())
        if match:
            material_level = int(match.group(0))

    slot = _string(_lookup(chain, "slot"))
    offslot = _string(_lookup(chain, "offslot"))

    main: str | None = None
    lower: str | None = None
    back: str | None = None

    tile_raw = _lookup(chain, "moddable_tile")
    if tile_raw is not None:
        resolver = _RESOLVER_TILE.search(tile_raw)
        if resolver:
            slot_name = resolver.group("slot")
            mapping = MODDABLE_TILE_SLOTS.get(slot_name)
            if mapping is None:
                raise KeyError(f"unmapped moddable_tile slot {slot_name!r}")
            if "main" in mapping:
                main = _pick(mapping["main"], material_level)
            if "lower" in mapping:
                lower = _pick(mapping["lower"], material_level)
            if "back" in mapping:
                back = _pick(mapping["back"], material_level)
        else:
            main = _string(tile_raw)

    explicit_lower = _string(_lookup(chain, "moddable_tile2")) or _string(
        _lookup(chain, "cults_tile2")
    )
    if explicit_lower:
        lower = explicit_lower

    explicit_back = _lookup(chain, "moddable_tile_back")
    if explicit_back is not None:
        back = _string(explicit_back) or back

    return {
        "slot": slot,
        "offslot": offslot,
        "material_level": material_level,
        "tile": main,
        "tile2": lower,
        "tile_back": back,
    }


def _equip(
    item_names: list[str],
    by_name: dict[str, dict[str, str]],
    by_define_as: dict[str, dict[str, str]],
    subclass: str,
    warnings: list[str],
) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    equipped: dict[str, dict[str, Any]] = {}
    records: list[dict[str, Any]] = []
    for item_name in item_names:
        entries = by_name.get(item_name)
        if entries is None:
            warnings.append(f"{subclass}: starting item not found: {item_name}")
            records.append(
                {
                    "name": item_name,
                    "slot": None,
                    "material_level": None,
                    "tile": None,
                    "tile2": None,
                    "tile_back": None,
                    "equipped": False,
                }
            )
            continue
        resolved = _resolve_entity(entries, by_define_as)
        slot = resolved["slot"]
        equipped_flag = False
        if slot is None:
            warnings.append(f"{subclass}: starting item has no slot: {item_name}")
        else:
            destination = slot
            if destination in equipped and resolved["offslot"]:
                destination = resolved["offslot"]
            if destination not in equipped:
                equipped[destination] = resolved
                equipped_flag = True
        records.append(
            {
                "name": item_name,
                "slot": slot,
                "material_level": resolved["material_level"],
                "tile": resolved["tile"],
                "tile2": resolved["tile2"],
                "tile_back": resolved["tile_back"],
                "equipped": equipped_flag,
            }
        )
    return equipped, records


def _image(tile: str) -> str:
    return tile if tile.endswith(".png") else tile + ".png"


def _equipment_layers(equipped: dict[str, dict[str, Any]]) -> list[dict[str, str]]:
    layers: list[dict[str, str]] = []

    mainhand = equipped.get("MAINHAND")
    offhand = equipped.get("OFFHAND")
    body = equipped.get("BODY")
    feet = equipped.get("FEET")
    head = equipped.get("HEAD")
    hands = equipped.get("HANDS")
    quiver = equipped.get("QUIVER")

    if mainhand and mainhand["tile_back"]:
        layers.append(
            {
                "role": "mainhand_back",
                "tile": _image(_format_tile(mainhand["tile_back"], "right")),
            }
        )
    if offhand and offhand["tile_back"]:
        layers.append(
            {
                "role": "offhand_back",
                "tile": _image(_format_tile(offhand["tile_back"], "left")),
            }
        )
    if feet and feet["tile"]:
        layers.append({"role": "feet", "tile": _image(feet["tile"])})
    if body and body["tile2"]:
        layers.append({"role": "body_lower", "tile": _image(body["tile2"])})
    if body and body["tile"]:
        layers.append({"role": "body_upper", "tile": _image(body["tile"])})
    if head and head["tile"]:
        layers.append({"role": "head", "tile": _image(head["tile"])})
    if hands and hands["tile"]:
        layers.append({"role": "hands", "tile": _image(hands["tile"])})
    if quiver and quiver["tile"]:
        layers.append({"role": "quiver", "tile": _image(quiver["tile"])})
    if mainhand and mainhand["tile"]:
        layers.append(
            {"role": "mainhand", "tile": _image(_format_tile(mainhand["tile"], "right"))}
        )
    if offhand and offhand["tile"]:
        layers.append(
            {"role": "offhand", "tile": _image(_format_tile(offhand["tile"], "left"))}
        )
    return layers


# ---------------------------------------------------------------------------
# doll stack assembly


def _sex_dir(tile: str | None, sex: str) -> str | None:
    if not tile:
        return None
    return "player/" + tile.replace("#sex#", sex)


def _race_layers(subrace: dict[str, Any], sex: str) -> list[str]:
    directory = _sex_dir(subrace["moddable_tile"][sex], sex)
    if directory is None:
        return []
    images = [f"{directory}/{DEFAULTS['shadow']}"]
    images.append(f"{directory}/{subrace['base_image']}")
    if not subrace["nude"]:
        images.append(f"{directory}/{subrace['lower_underwear']}")
        images.append(f"{directory}/{subrace['upper_underwear']}")
    if subrace["head_underwear"]:
        images.append(f"{directory}/{subrace['head_underwear']}")
    return images


def _full_stack(
    subrace: dict[str, Any],
    equipment_layers: list[dict[str, str]],
    sex: str,
) -> list[str]:
    directory = _sex_dir(subrace["moddable_tile"][sex], sex)
    if directory is None:
        return []
    equipment = {layer["role"]: layer["tile"] for layer in equipment_layers}
    images: list[str] = []
    for role in LAYER_ORDER:
        if role == "shadow":
            images.append(f"{directory}/{DEFAULTS['shadow']}")
        elif role == "base":
            images.append(f"{directory}/{subrace['base_image']}")
        elif role in equipment:
            images.append(f"{directory}/{equipment[role]}")
        elif role == "body_lower" and not subrace["nude"]:
            images.append(f"{directory}/{subrace['lower_underwear']}")
        elif role == "body_upper" and not subrace["nude"]:
            images.append(f"{directory}/{subrace['upper_underwear']}")
        elif (
            role == "head_underwear"
            and subrace["head_underwear"]
            and "head" not in equipment
        ):
            images.append(f"{directory}/{subrace['head_underwear']}")
    return images


# ---------------------------------------------------------------------------
# scan


def _subrace_entry(
    root: Path,
    child: dict[str, Any],
    race_spots: str | None,
    race_sexless: bool,
    race_copy: dict[str, str],
    warnings: list[str],
) -> dict[str, Any]:
    name = child["name"]
    copy = child["copy"]
    child_spots = _string(copy.get("moddable_attachement_spots"))
    child_sexless = _truthy(copy.get("moddable_attachement_spots_sexless"))
    if _string(child["entries"].get("moddable_attachement_spots")):
        child_spots = _string(child["entries"].get("moddable_attachement_spots"))
        child_sexless = child_sexless or _truthy(
            child["entries"].get("moddable_attachement_spots_sexless")
        )
    spots = child_spots or race_spots
    sexless = child_sexless or race_sexless
    tile = _string(copy.get("moddable_tile"))
    if tile is None:
        warnings.append(f"{name}: no moddable_tile; doll cannot be drawn")
    base = _string(copy.get("moddable_tile_base")) or DEFAULTS["base"]
    nude = _truthy(copy.get("moddable_tile_nude")) or _truthy(
        race_copy.get("moddable_tile_nude")
    )
    if spots:
        tables = (
            {"all": f"dolls_{spots}_all"}
            if sexless
            else {
                "female": f"dolls_{spots}_female",
                "male": f"dolls_{spots}_male",
            }
        )
    else:
        tables = {}
        warnings.append(f"{name}: no moddable_attachement_spots")
    entry: dict[str, Any] = {
        "source": _relative(root, child["path"]),
        "spots": spots,
        "sexless": sexless,
        "doll_tables": tables,
        "moddable_tile": {
            "female": tile.replace("#sex#", "female") if tile else None,
            "male": tile.replace("#sex#", "male") if tile else None,
        },
        "base_image": base,
        "nude": nude,
        "lower_underwear": _string(copy.get("moddable_tile_lower_underwear"))
        or DEFAULTS["lower_underwear"],
        "upper_underwear": _string(copy.get("moddable_tile_higher_underwear"))
        or DEFAULTS["upper_underwear"],
        "head_underwear": _string(copy.get("moddable_tile_head_underwear")),
        "base_images": {},
    }
    for sex in ("female", "male"):
        entry["base_images"][sex] = _race_layers(entry, sex)
    return entry


def scan_engine(engine_root: Path | str) -> dict[str, Any]:
    root = Path(engine_root)
    tome = root / "game/modules/tome"
    if not (tome / "data/birth").is_dir():
        raise FileNotFoundError(f"ToME birth data not found under {root}")

    warnings: list[str] = []
    files = _birth_files(root)
    descriptors = _descriptors(files)

    race_patches = _patch_pairs(files, _RACE_PATCH)
    class_patches = _patch_pairs(files, _CLASS_PATCH)

    races: dict[str, dict[str, Any]] = {}
    subraces: dict[str, dict[str, Any]] = {}
    for descriptor in descriptors:
        if descriptor["kind"] == "race":
            races[descriptor["name"]] = descriptor
        elif descriptor["kind"] == "subrace":
            subraces[descriptor["name"]] = descriptor

    membership: dict[str, set[str]] = {}
    for name, descriptor in races.items():
        membership[name] = set(_allowed(descriptor["choices"], "subrace"))
    for parent, children in race_patches.items():
        membership.setdefault(parent, set()).update(children)

    assigned: set[str] = set()
    race_dolls: dict[str, Any] = {}
    for race_name in sorted(races):
        race = races[race_name]
        children = sorted(membership.get(race_name, set()))
        race_spots = _string(race["entries"].get("moddable_attachement_spots"))
        race_sexless = _truthy(
            race["entries"].get("moddable_attachement_spots_sexless")
        )
        subrace_out: dict[str, Any] = {}
        for child_name in children:
            child = subraces.get(child_name)
            if child is None:
                warnings.append(
                    f"{race_name}: subrace {child_name} listed but not defined"
                )
                continue
            assigned.add(child_name)
            subrace_out[child_name] = _subrace_entry(
                root,
                child,
                race_spots,
                race_sexless,
                race["copy"],
                warnings,
            )
        race_dolls[race_name] = {
            "source": _relative(root, race["path"]),
            "spots": race_spots,
            "sexless": race_sexless,
            "doll_tables": (
                {"all": f"dolls_{race_spots}_all"}
                if race_spots and race_sexless
                else (
                    {
                        "female": f"dolls_{race_spots}_female",
                        "male": f"dolls_{race_spots}_male",
                    }
                    if race_spots
                    else {}
                )
            ),
            "subraces": subrace_out,
        }

    path_races = {race["path"]: race for race in races.values()}
    orphan_subraces: dict[str, Any] = {}
    for orphan in sorted(set(subraces) - assigned):
        child = subraces[orphan]
        parent = path_races.get(child["path"])
        orphan_subraces[orphan] = _subrace_entry(
            root,
            child,
            _string(parent["entries"].get("moddable_attachement_spots"))
            if parent
            else None,
            _truthy(parent["entries"].get("moddable_attachement_spots_sexless"))
            if parent
            else False,
            parent["copy"] if parent else {},
            warnings,
        )
        warnings.append(f"subrace {orphan} is not attached to any race")

    classes: dict[str, dict[str, Any]] = {}
    subclass_parent: dict[str, str] = {}
    subclass_blocks: dict[str, dict[str, Any]] = {}
    for descriptor in descriptors:
        if descriptor["kind"] == "class":
            classes[descriptor["name"]] = descriptor
        elif descriptor["kind"] == "subclass":
            subclass_blocks[descriptor["name"]] = descriptor
    for parent in sorted(classes):
        for child in _allowed(classes[parent]["choices"], "subclass"):
            subclass_parent.setdefault(child, parent)
    for parent in sorted(class_patches):
        for child in sorted(class_patches[parent]):
            subclass_parent.setdefault(child, parent)

    icon_names: set[str] = set()
    for directory in _icon_dirs(root):
        for path in sorted(directory.glob("*.png")):
            icon_names.add(path.name)

    class_icons: dict[str, Any] = {}
    for name in sorted(subclass_blocks):
        slug = _ICON_SLUG.sub("_", name.lower())
        icon32 = f"class-icons/{slug}_32_bg.png"
        fallback = f"{slug}_32_bg.png" not in icon_names
        if fallback:
            warnings.append(
                f"{name}: no class icon class-icons/{slug}_32_bg.png; "
                f"using {DEFAULTS['icon_fallback']}"
            )
            icon32 = f"class-icons/{DEFAULTS['icon_fallback']}"
        class_icons[name] = {
            "class": subclass_parent.get(name),
            "slug": slug,
            "image32": icon32,
            "image128": (
                f"class-icons/{slug}_128_bg.png"
                if not fallback
                else "class-icons/unknown_128_bg.png"
            ),
            "fallback": fallback,
        }

    by_define_as, by_name = _object_index(root)

    class_equipment: dict[str, Any] = {}
    equipment_by_subclass: dict[str, list[dict[str, str]]] = {}
    for name in sorted(subclass_blocks):
        block = subclass_blocks[name]["block"]
        item_names: list[str] = []
        for call in _equipbirth_calls(block):
            item_names.extend(re.findall(r'\bname\s*=\s*"([^"]+)"', call))
        equipped, records = _equip(item_names, by_name, by_define_as, name, warnings)
        layers = _equipment_layers(equipped)
        equipment_by_subclass[name] = layers
        class_equipment[name] = {
            "class": subclass_parent.get(name),
            "items": records,
            "layers": layers,
        }

    canonical_race = "Human"
    canonical_subrace = "Cornac"
    canonical = (
        race_dolls.get(canonical_race, {}).get("subraces", {}).get(canonical_subrace)
    )
    if canonical is None:
        warnings.append(
            f"canonical race {canonical_race}/{canonical_subrace} not found; "
            "stacks omitted"
        )
        stacks: dict[str, Any] = {}
    else:
        stacks = {}
        for name in sorted(subclass_blocks):
            layers = equipment_by_subclass[name]
            stacks[name] = {
                "race": canonical_race,
                "subrace": canonical_subrace,
                "female": _full_stack(canonical, layers, "female"),
                "male": _full_stack(canonical, layers, "male"),
            }

    sources = {
        "birther": "game/modules/tome/dialogs/Birther.lua",
        "actor_layers": "game/modules/tome/class/Actor.lua",
        "resolvers": _resolver_source_files(root),
        "attachments": _attachment_source_files(root),
        "race_files": sorted(
            {_relative(root, race["path"]) for race in races.values()}
            | {_relative(root, sub["path"]) for sub in subraces.values()}
        ),
        "class_files": sorted(
            {_relative(root, cls["path"]) for cls in classes.values()}
            | {_relative(root, sub["path"]) for sub in subclass_blocks.values()}
        ),
    }

    return {
        "schema": SCHEMA,
        "sources": sources,
        "defaults": {
            "shadow": DEFAULTS["shadow"],
            "base": DEFAULTS["base"],
            "lower_underwear": DEFAULTS["lower_underwear"],
            "upper_underwear": DEFAULTS["upper_underwear"],
            "icon_fallback": f"class-icons/{DEFAULTS['icon_fallback']}",
        },
        "layer_order": LAYER_ORDER,
        "race_dolls": race_dolls,
        "orphan_subraces": orphan_subraces,
        "class_icons": class_icons,
        "class_equipment": class_equipment,
        "stacks": stacks,
        "warnings": sorted(warnings),
    }


def _equipbirth_calls(block: str) -> list[str]:
    """Return the balanced text of every ``equipbirth{...}`` call."""
    calls: list[str] = []
    for match in re.finditer(r"equipbirth\s*\{", block):
        start = match.start()
        depth = 0
        i = match.end() - 1
        quote: str | None = None
        while i < len(block):
            char = block[i]
            if quote is not None:
                if char == "\\":
                    i += 2
                    continue
                if char == quote:
                    quote = None
            elif char in "\"'":
                quote = char
            elif char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    calls.append(block[start : i + 1])
                    break
            i += 1
    return calls


def canonical_json(value: Any) -> bytes:
    """Deterministic JSON bytes for checked-in data files."""
    text = json.dumps(
        value,
        ensure_ascii=False,
        allow_nan=False,
        indent=2,
        sort_keys=True,
    )
    return (text + "\n").encode("utf-8")


def write_data(path: Path | str, value: Any) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(canonical_json(value))


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--engine-root",
        type=Path,
        default=None,
        help="ToME engine checkout (default: $TOME_ROOT, ~/t-engine4, "
        "~/code/t-engine4)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help=f"output file (default: {DEFAULT_OUTPUT})",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="do not write; exit 1 if the output file is not current",
    )
    args = parser.parse_args(list(argv) if argv is not None else None)

    root = args.engine_root or _engine_root()
    output = args.output or DEFAULT_OUTPUT
    data_version.ensure_output_allowed(
        "scan_dolls",
        data_version.engine_version(root),
        [output],
        [DEFAULT_OUTPUT.parent],
    )
    payload = canonical_json(scan_engine(root))

    if args.check:
        try:
            current = output.read_bytes()
        except FileNotFoundError:
            print(f"missing: {output}", file=sys.stderr)
            return 1
        if current != payload:
            print(f"out of date: {output}", file=sys.stderr)
            return 1
        return 0

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
