#!/usr/bin/env python3
"""Generate ``backend/data/prodigy_grants.json`` from ToME prodigy sources.

The scan is intentionally source-based: it reads the ``uberTalent{...}`` blocks
under ``game/modules/tome/data/talents/uber`` and extracts the talents and
talent categories a prodigy grants to its owner.  Two details are handled
explicitly:

* ``learnAndMaster(self, "category", ...)`` is the helper used by Fallen; it
  counts as a category grant even though it is not a bare ``learnTalentType``.
* Temporal Form grants its five anomalies from the ``TEMPORAL_FORM`` timed
  effect, so effect blocks referenced by a prodigy are followed and their
  ``self:learnTalent`` calls are folded back into the prodigy.

Grants that target another actor (summons or party members) are not character
grants.  They are excluded and recorded in ``warnings`` instead of being
dropped silently.

Run from the repository root::

    python3 -m backend.scan_prodigies --engine-root ~/code/t-engine4

The output is canonical JSON: sorted object keys, sorted lists, UTF-8, one
trailing newline.  No timestamps or local paths are written, so two scans are
byte-identical.

``--strip-catalog`` post-processes the generated catalog fixtures after the
engine spike: every generated string loses its ToME colour markup, and both
fixture copies are rewritten from the same canonical bytes so they stay
identical.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Iterable, Iterator

import data_version

SCHEMA = 1
DATA_FILENAME = "prodigy_grants.json"

_REPO_BACKEND = Path(__file__).resolve().parent
DEFAULT_OUTPUT = _REPO_BACKEND / "data" / DATA_FILENAME
CATALOG_PATHS = (
    _REPO_BACKEND / "fixtures" / "catalog.json",
    _REPO_BACKEND.parent / "frontend" / "fixtures" / "catalog.json",
)

# Engine markup: #GOLD#text#LAST#, #{italic}#text#{normal}#, and #RRGGBB#.
MARKUP_RE = re.compile(r"#(?:\{[a-z_]+\}|[0-9A-Fa-f]{6}|[A-Za-z_][A-Za-z0-9_]*)#")

_NAME_FIELD = re.compile(r'(?m)^\s*name\s*=\s*"([^"]*)"')
_ANY_QUOTED_FIELD = {
    "short_name": re.compile(r'\bshort_name\s*=\s*"([^"]*)"'),
}

_SELF_TALENT = re.compile(
    r"\bself\s*:\s*learnTalent\s*\(\s*self\.(T_[A-Za-z0-9_]+)"
)
_SELF_CATEGORY = re.compile(
    r'\bself\s*:\s*learnTalentType\s*\(\s*"([^"]+)"'
)
_LEARN_AND_MASTER = re.compile(
    r'\bt\s*\.\s*learnAndMaster\s*\(\s*self\s*,\s*"([^"]+)"'
)
_LEARN_CALL = re.compile(
    r"\b(?P<recv>[A-Za-z_][A-Za-z0-9_.]*)\s*:\s*"
    r"(?P<method>learnTalent(?:Type)?)\s*\("
)
_EFFECT_REF = re.compile(r"\bself\.EFF_([A-Z0-9_]+)")


def talent_id(name: str, short_name: str | None = None) -> str:
    """Mirror ``ActorTalents:newTalent`` ID generation.

    The engine uses ``(short_name or name):upper():gsub("[ ']", "_")``.
    """
    base = short_name or name
    return "T_" + re.sub(r"[ ']", "_", base.upper())


def _strip_comments(line: str) -> str:
    """Remove a Lua ``--`` comment while preserving quoted strings."""
    out: list[str] = []
    quote: str | None = None
    i = 0
    while i < len(line):
        char = line[i]
        if quote is not None:
            out.append(char)
            if char == "\\" and i + 1 < len(line):
                out.append(line[i + 1])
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
        if char == "-" and line[i : i + 2] == "--":
            break
        out.append(char)
        i += 1
    return "".join(out)


def _code_only(line: str) -> str:
    """Remove comments and quoted strings, for brace counting only."""
    out: list[str] = []
    quote: str | None = None
    i = 0
    while i < len(line):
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
        if char == "-" and line[i : i + 2] == "--":
            break
        out.append(char)
        i += 1
    return "".join(out)


def iter_blocks(text: str, opener: str, *, source: str = "<lua>") -> Iterator[str]:
    """Yield balanced ``opener{...}`` blocks from Lua source.

    Blocks in ToME data start at the beginning of a line and are closed by a
    top-level ``}``.  Counting braces is safer than relying on that layout.
    """
    lines = text.splitlines()
    index = 0
    while index < len(lines):
        if not lines[index].lstrip().startswith(opener):
            index += 1
            continue

        depth = 0
        start = index
        for end in range(index, len(lines)):
            code = _code_only(lines[end])
            depth += code.count("{") - code.count("}")
            if depth <= 0:
                yield "\n".join(lines[start : end + 1])
                index = end + 1
                break
        else:
            raise ValueError(f"{source}: unterminated {opener} block at line {start + 1}")


def _quoted_field(block: str, field: str) -> str | None:
    pattern = _ANY_QUOTED_FIELD.get(field) or re.compile(
        rf'\b{re.escape(field)}\s*=\s*"([^"]*)"'
    )
    match = pattern.search(block)
    return match.group(1) if match else None


def extract_grants(
    text: str,
) -> tuple[set[str], set[str], Counter[tuple[str, str]], set[str]]:
    """Return ``(talents, categories, non_self_calls, effect_refs)``."""
    talents: set[str] = set()
    categories: set[str] = set()
    non_self: Counter[tuple[str, str]] = Counter()
    effects: set[str] = set()

    for raw_line in text.splitlines():
        line = _strip_comments(raw_line)

        talents.update(_SELF_TALENT.findall(line))
        categories.update(_SELF_CATEGORY.findall(line))
        categories.update(_LEARN_AND_MASTER.findall(line))
        effects.update(_EFFECT_REF.findall(line))

        for match in _LEARN_CALL.finditer(line):
            recipient = match.group("recv")
            if recipient != "self":
                non_self[(match.group("method"), recipient)] += 1

    return talents, categories, non_self, effects


def _find_effect_blocks(
    effect_dirs: Iterable[Path], wanted: set[str]
) -> dict[str, str]:
    """Return ``{effect name: block}`` for the requested effect names."""
    found: dict[str, str] = {}
    for effect_dir in effect_dirs:
        if not effect_dir.is_dir():
            continue
        for path in sorted(effect_dir.glob("*.lua")):
            text = path.read_text(encoding="utf-8")
            for block in iter_blocks(text, "newEffect{", source=str(path)):
                name = _NAME_FIELD.search(block)
                if not name:
                    continue
                effect_name = name.group(1)
                if effect_name in wanted and effect_name not in found:
                    found[effect_name] = block
    return found


def _engine_root(default: Path | None = None) -> Path:
    env = os.environ.get("TOME_ROOT")
    if env:
        return Path(env).expanduser()
    candidates = [Path.home() / "t-engine4", Path.home() / "code" / "t-engine4"]
    for candidate in candidates:
        if _uber_dir(candidate).is_dir():
            return candidate
    return default or candidates[0]


def _uber_dir(root: Path) -> Path:
    return root / "game" / "modules" / "tome" / "data" / "talents" / "uber"


def _effect_dir(root: Path) -> Path:
    return root / "game" / "modules" / "tome" / "data" / "timed_effects"


def _uber_dirs(root: Path) -> list[Path]:
    """Base and DLC prodigy directories, base first."""
    dirs = [_uber_dir(root)]
    addons = root / "game" / "addons"
    if addons.is_dir():
        for addon in sorted(addons.iterdir()):
            if addon.is_dir():
                dirs.extend(sorted(addon.rglob("talents/uber")))
    unique: list[Path] = []
    seen: set[Path] = set()
    for path in dirs:
        if not path.is_dir():
            continue
        resolved = path.resolve()
        if resolved not in seen:
            seen.add(resolved)
            unique.append(path)
    return unique


def _effect_dirs(root: Path) -> list[Path]:
    dirs = [_effect_dir(root)]
    addons = root / "game" / "addons"
    if addons.is_dir():
        for addon in sorted(addons.iterdir()):
            if addon.is_dir():
                dirs.extend(sorted(addon.rglob("timed_effects")))
    unique: list[Path] = []
    seen: set[Path] = set()
    for path in dirs:
        if not path.is_dir():
            continue
        resolved = path.resolve()
        if resolved not in seen:
            seen.add(resolved)
            unique.append(path)
    return unique


def scan_engine(engine_root: Path | str) -> dict[str, Any]:
    """Scan a ToME engine checkout and return the canonical data structure."""
    root = Path(engine_root)
    uber_dirs = _uber_dirs(root)
    if not uber_dirs:
        raise FileNotFoundError(f"prodigy directory not found under {root}")

    blocks: dict[str, str] = {}
    block_sources: dict[str, str] = {}
    for uber_dir in uber_dirs:
        for path in sorted(uber_dir.glob("*.lua")):
            text = path.read_text(encoding="utf-8")
            for block in iter_blocks(text, "uberTalent{", source=str(path)):
                name = _NAME_FIELD.search(block)
                if not name:
                    raise ValueError(f"{path}: prodigy block without a name")
                prodigy = talent_id(name.group(1), _quoted_field(block, "short_name"))
                if prodigy in blocks:
                    raise ValueError(f"duplicate prodigy id {prodigy} ({block_sources[prodigy]}, {path})")
                blocks[prodigy] = block
                block_sources[prodigy] = str(path)

    direct: dict[str, tuple[set[str], set[str]]] = {}
    effect_refs: dict[str, set[str]] = {}
    warnings: list[str] = []

    for prodigy, block in blocks.items():
        talents, categories, non_self, effects = extract_grants(block)
        direct[prodigy] = (talents, categories)
        effect_refs[prodigy] = effects
        for (method, recipient), count in sorted(non_self.items()):
            warnings.append(
                f"{prodigy}: skipped {count} {method} call(s) targeting "
                f"other actors ({recipient})"
            )

    wanted = {name for names in effect_refs.values() for name in names}
    effect_blocks = _find_effect_blocks(_effect_dirs(root), wanted)

    for prodigy in blocks:
        for effect in sorted(effect_refs[prodigy]):
            block = effect_blocks.get(effect)
            if block is None:
                warnings.append(
                    f"{prodigy}: effect {effect} not found; effect grants unavailable"
                )
                continue
            talents, categories, non_self, nested = extract_grants(block)
            direct[prodigy][0].update(talents)
            direct[prodigy][1].update(categories)
            if nested:
                warnings.append(
                    f"{prodigy}: effect {effect} references nested effects "
                    f"({', '.join(sorted(nested))}); not followed"
                )
            for (method, recipient), count in sorted(non_self.items()):
                warnings.append(
                    f"{prodigy}: skipped {count} {method} call(s) inside "
                    f"effect {effect} targeting other actors ({recipient})"
                )

    prodigies: dict[str, dict[str, list[str]]] = {}
    for prodigy in sorted(blocks):
        talents, categories = direct[prodigy]
        prodigies[prodigy] = {
            "grantedTalents": sorted(talents),
            "grantedCategories": sorted(categories),
        }

    return {
        "schema": SCHEMA,
        "prodigies": prodigies,
        "warnings": sorted(warnings),
    }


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


def strip_markup(value: Any) -> Any:
    """Return ``value`` with ToME colour markup removed from every string."""
    if isinstance(value, str):
        return MARKUP_RE.sub("", value)
    if isinstance(value, list):
        return [strip_markup(item) for item in value]
    if isinstance(value, dict):
        return {key: strip_markup(item) for key, item in value.items()}
    return value


def write_catalog_fixtures(paths: Iterable[Path | str] = CATALOG_PATHS) -> None:
    """Strip colour markup from the catalog and rewrite every fixture copy.

    The first path is the source.  All copies are written from the same
    canonical bytes so the backend and frontend fixtures stay identical.
    """
    destinations = [Path(path) for path in paths]
    if not destinations:
        raise ValueError("no catalog fixture paths supplied")
    catalog = json.loads(destinations[0].read_text(encoding="utf-8"))
    payload = canonical_json(strip_markup(catalog))
    for path in destinations:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)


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
    parser.add_argument(
        "--strip-catalog",
        action="store_true",
        help="strip ToME colour markup from catalog fixtures and rewrite them",
    )
    parser.add_argument(
        "--catalog",
        action="append",
        type=Path,
        default=None,
        help="catalog fixture path for --strip-catalog (repeatable); "
        "defaults to both checked-in copies",
    )
    args = parser.parse_args(list(argv) if argv is not None else None)

    if args.strip_catalog:
        catalogs = args.catalog or list(CATALOG_PATHS)
        data_version.ensure_output_allowed(
            "scan_prodigies --strip-catalog",
            data_version.catalog_engine_version(catalogs[0]),
            catalogs,
            [
                _REPO_BACKEND / "fixtures",
                _REPO_BACKEND.parent / "frontend" / "fixtures",
            ],
        )
        write_catalog_fixtures(catalogs)
        return 0

    root = args.engine_root or _engine_root()
    output = args.output or DEFAULT_OUTPUT
    data_version.ensure_output_allowed(
        "scan_prodigies",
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
