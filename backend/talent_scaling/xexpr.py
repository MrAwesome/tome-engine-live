"""Recover the free-text ``x`` argument of ``combatScale``/``combatLimit``.

Those two filesystem primitives take a raw input expression as their first
argument (``x``), so the wiki template cannot invent it.  The recorder stores
the call's rendered value in every discovery context and the source location
of the call, but a ``return self:combatScale(...)`` is a Lua tail call: the
recorded line then points at the caller of the getter, not at the getter
itself.  This module therefore scans the containing ``newTalent`` block for
the call, parses the first argument, and *verifies* it against the values the
engine actually passed in every recorded context.

An expression is emitted only when every checked context reproduces the
recorded ``x`` exactly (relative tolerance 1e-9).  Anything else stays
``needs_manual`` with reason ``unverified_x`` and the parsed candidate in the
evidence -- a plausible formula is never substituted for a verified one.
"""

from __future__ import annotations

import json
import math
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Sequence

# ``record.calls[*].caller.source`` is ``@<version>/<path>`` relative to the
# module root (``game/modules/tome``).  Engine frames use ``@<version>/mod/...``
# which resolves under the same module root.
DEFAULT_TOME_ROOT = Path(
    "/home/glenn/code/t-engine4-worktrees/tome-1.7.6"
)
SOURCE_DIR = Path("game/modules/tome")
STAT_NAMES = {
    "str": "Str",
    "dex": "Dex",
    "mag": "Mag",
    "wil": "Will",
    "cun": "Cun",
    "con": "Con",
}
DAMAGE_TEMPLATES = {
    "combatTalentSpellDamage": ("ctspd", False),
    "combatTalentMindDamage": ("ctmd", False),
    "combatTalentPhysicalDamage": ("ctpd", False),
    "combatTalentSteamDamage": ("ctstmd", False),
    "combatTalentStatDamage": ("ctstd", True),
    "combatTalentIntervalDamage": ("ctid", True),
    "combatTalentWeaponDamage": ("ctwd", False),
}
TOLERANCE = 1e-9
MAX_SOURCE_BYTES = 4 * 1024 * 1024

# The wiki spells ``getParadoxSpellpower(self, t)`` as this free-text atom; it is
# not a template.  The nine deterministic anomaly slots below are the only ones
# this card recovers.  Source: ``getParadoxSpellpower`` at
# ``game/modules/tome/data/talents/chronomancy/chronomancer.lua:173-184``.
PARADOX_SPELLPOWER_FN = "getParadoxSpellpower"
PARADOX_SPELLPOWER_ATOM = "Paradox Spellpower"

# ``getParadoxModifier``: ``sqrt(paradox / 300)`` at or above the 300 optimum,
# ``paradox / 300`` below it, bounded to 0.5..1.5
# (``chronomancy/chronomancer.lua:154-162``).
PARADOX_OPTIMUM = 300.0
PARADOX_MODIFIER_MIN = 0.5
PARADOX_MODIFIER_MAX = 1.5

# The recorded ``derived.spellpower`` is ``combatSpellpower()`` at mod 1.  With
# the anomalies' two-argument call (no ``mod``/``add``, and no Empower because
# the talent id is never ``T_EMPOWER``), ``getParadoxSpellpower`` is
# ``combatSpellpower(PM)`` = ``PM * derived.spellpower``
# (``chronomancer.lua:173-184``; ``class/interface/Combat.lua:1815-1820``).
PARADOX_SPELLPOWER_X_SLOTS = frozenset(
    {
        "T_ANOMALY_FLAWED_DESIGN:0",
        "T_ANOMALY_GRAVITY_PULL:0",
        "T_ANOMALY_REARRANGE:0",
        "T_ANOMALY_TELEPORT:0",
        "T_ANOMALY_TELEPORT:1",
        "T_ANOMALY_TEMPORAL_STORM:0",
        "T_ANOMALY_TEMPORAL_STORM:1",
        "T_ANOMALY_TEMPORAL_STORM:2",
        "T_ANOMALY_TEMPORAL_STORM:3",
    }
)

# These two slots display ``rng.avg`` results from ``getAnomalyDamage`` /
# ``getAnomalyEffectPower`` (``data/talents/chronomancy/anomalies.lua:28-31,
# :39-42``).  The inner ``combatScale`` x is deterministic, but the displayed
# value is not, so the slot stays sampled rather than claiming the inner value.
STUBBED_RANDOMNESS_X_SLOTS = {
    "T_ANOMALY_DISPLACEMENT_SHIELD:0": {
        "detail": (
            "getAnomalyDamage wraps combatScale in rng.avg(dam / 3, dam, 3)"
        ),
        "source": "game/modules/tome/data/talents/chronomancy/anomalies.lua:28-31",
    },
    "T_ANOMALY_FLAWED_DESIGN:1": {
        "detail": (
            "getAnomalyEffectPower wraps combatScale in "
            "ceil(rng.avg(dam / 2, dam, 3))"
        ),
        "source": "game/modules/tome/data/talents/chronomancy/anomalies.lua:39-42",
    },
}

# ``getHateMultiplier(self, min, max, bonus, hate)`` interpolates linearly from
# ``min`` at hate 0 to ``max`` at hate 100; ``bonus`` is the cursed-weapon
# equipment branch (``cursed/cursed.lua:193-203``).  A talent ``info`` that
# displays one endpoint can be written exactly with that endpoint's coefficient;
# this module only substitutes the two source endpoints, never a fitted hate.
HATE_MULTIPLIER_FN = "getHateMultiplier"
HATE_ENDPOINTS = (0.0, 100.0)

# ``self:getSteam()`` reads the current steam pool.  The discovery context
# records it as ``derived.steam``; a missing value fails closed rather than
# assuming a pool.  The wiki spells it as the free-text atom ``Steam``.
STEAM_ATOM = "Steam"

# ``gloomTalentsMindpower`` sums the effective levels of the four Gloom talents
# (``cursed/gloom.lua:29-31``).  The wiki already names that sum as free text on
# the Sanctuary and Gloom pages (``cursed/gloom.lua:44,123,127``); use it only
# for the explicitly registered slots so a generic helper scan cannot move
# neighbouring Gloom talents.
GLOOM_TALENT_LEVELS_ATOM = "(Total Talent Levels in {{c|Gloom}} category)"
GLOOM_TALENT_IDS = ("T_GLOOM", "T_WEAKNESS", "T_MINDROT", "T_SANCTUARY")
GLOOM_X_SLOTS = frozenset({"T_SANCTUARY:1", "T_GLOOM:2"})


class Unverifiable(Exception):
    """The expression needs engine state this module does not model.

    ``code`` lets the caller keep a precise reason (for example a floored stat
    accessor that cannot be written faithfully) instead of the generic
    ``unverified_x``.
    """

    def __init__(self, message: str = "", code: str = "unverified_x"):
        super().__init__(message)
        self.code = code


@dataclass
class Candidate:
    expression: str
    source: str
    line: int


@dataclass
class Resolution:
    verified: bool
    reason: str | None
    expression: str | None = None
    candidate: Candidate | None = None
    checked: int = 0
    candidates: list[Candidate] = field(default_factory=list)
    detail: str | None = None


# ---------------------------------------------------------------------------
# Context loading


class Contexts(dict):
    """``context_id -> context`` plus the ids that appeared with two hashes.

    A conflicting id is kept (first value) so callers can still see the shape,
    but every slot whose recorded calls reference it fails closed in
    :func:`resolve`.
    """

    def __init__(self, *args: Any, **kwargs: Any):
        super().__init__(*args, **kwargs)
        self.conflicts: set[str] = set()


def _absorb_payload(contexts: Contexts, payload: Mapping[str, Any]) -> None:
    entries: list[Mapping[str, Any]] = list(payload.get("contexts") or [])
    targeted = payload.get("targeted") or {}
    if isinstance(targeted, Mapping):
        for group in targeted.values():
            entries.extend(group or [])
    else:
        entries.extend(targeted)
    for context in entries:
        context_id = str(context["context_id"])
        existing = contexts.get(context_id)
        if existing is None:
            contexts[context_id] = dict(context)
            continue
        old_hash = existing.get("context_hash")
        new_hash = context.get("context_hash")
        if not old_hash or not new_hash or old_hash != new_hash:
            contexts.conflicts.add(context_id)


def load_contexts(path: Path) -> Contexts:
    """Return ``context_id -> context`` from ``contexts.json`` or ``.jsonl``.

    ``extract --all`` writes one JSON object per talent to ``contexts.jsonl``;
    ``--talent`` runs write a single ``contexts.json``.  Both repeat the same
    discovery grid, so entries are aggregated by id.
    """
    path = path.expanduser()
    contexts = Contexts()
    if path.suffix == ".jsonl":
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                _absorb_payload(contexts, json.loads(line))
    else:
        _absorb_payload(contexts, json.loads(path.read_text(encoding="utf-8")))
    return contexts


def merge_contexts(target: Contexts, source: Mapping[str, Any]) -> Contexts:
    """Merge a loaded context map into ``target``, preserving conflicts."""
    for context_id, context in source.items():
        existing = target.get(context_id)
        if existing is None:
            target[context_id] = context
            continue
        old_hash = existing.get("context_hash")
        new_hash = context.get("context_hash")
        if not old_hash or not new_hash or old_hash != new_hash:
            target.conflicts.add(context_id)
    target.conflicts.update(getattr(source, "conflicts", set()))
    return target


# ---------------------------------------------------------------------------
# Paradox spellpower
#
# ``getParadoxSpellpower(self, t)`` = ``self:combatSpellpower(PM)``
# (``chronomancy/chronomancer.lua:173-184``).  ``derived.spellpower`` is the
# recorded ``combatSpellpower()`` at mod 1, so the anomalies' two-argument call
# is ``PM * derived.spellpower`` (``class/interface/Combat.lua:1815-1820``).
# Both the paradox pair and spellpower must be present; a missing input fails
# closed instead of assuming a value.


def _paradox_modifier(context: Mapping[str, Any]) -> float | None:
    derived = context.get("derived") or {}
    paradox = _number(derived.get("paradox"))
    maximum = _number(derived.get("max_paradox"))
    if paradox is None or maximum is None:
        return None
    if paradox >= PARADOX_OPTIMUM:
        modifier = math.sqrt(paradox / PARADOX_OPTIMUM)
    else:
        modifier = paradox / PARADOX_OPTIMUM
    return min(max(modifier, PARADOX_MODIFIER_MIN), PARADOX_MODIFIER_MAX)


def _paradox_spellpower(context: Mapping[str, Any]) -> float | None:
    derived = context.get("derived") or {}
    spellpower = _number(derived.get("spellpower"))
    modifier = _paradox_modifier(context)
    if spellpower is None or modifier is None:
        return None
    return spellpower * modifier


def _is_paradox_call(node: Any) -> bool:
    return (
        isinstance(node, tuple)
        and node[0] == "call"
        and node[1] == ("name", PARADOX_SPELLPOWER_FN)
    )


def _paradox_arguments_ok(arguments: Sequence[Any]) -> bool:
    """Only the exact two-argument anomaly form has the free-text atom."""
    return len(arguments) == 2 and list(arguments) == [
        ("name", "self"),
        ("name", "t"),
    ]


# ---------------------------------------------------------------------------
# Source lookup


def source_root(explicit: Path | None = None) -> Path:
    if explicit is not None:
        return explicit.expanduser()
    return Path(os.environ.get("TOME_ROOT") or DEFAULT_TOME_ROOT).expanduser()


def _checked_source(
    candidate: Path, boundary: Path, parts: Sequence[str]
) -> Path | None:
    """Return ``candidate`` if it is an in-tree, non-symlinked regular file."""
    current = boundary
    for part in parts:
        current = current / part
        if current.is_symlink():
            return None
    try:
        resolved = candidate.resolve(strict=True)
        resolved.relative_to(boundary)
    except (OSError, ValueError):
        return None
    if not resolved.is_file():
        return None
    try:
        if resolved.stat().st_size > MAX_SOURCE_BYTES:
            return None
    except OSError:
        return None
    return resolved


def _relative_parts(tail: str) -> tuple[str, ...] | None:
    """Split a source tail, rejecting absolute paths and ``..`` escapes."""
    path = Path(tail)
    if path.is_absolute():
        return None
    parts = path.parts
    if not parts or any(part in ("", "..") for part in parts):
        return None
    return parts


def _module_source_path(tail: str, root: Path) -> Path | None:
    parts = _relative_parts(tail)
    if parts is None:
        return None
    module = root / SOURCE_DIR
    try:
        # The generated overlay links game/modules to the pinned tree; resolve
        # that trusted root before rejecting symlinks below it.
        module_real = module.resolve(strict=True)
    except OSError:
        return None
    if not module_real.is_dir():
        return None
    return _checked_source(module_real / tail, module_real, parts)


def _addon_source_path(tail: str, root: Path) -> Path | None:
    """Resolve ``@1.7.6/data-<addon>/...`` to ``game/addons``.

    Addons live either directly under the container
    (``game/addons/tome-possessors/data``) or one module directory down
    (``game/addons/tome-cults/tome-cults/data``).  The overlay links each
    container to its source directory; that link is trusted, every component
    below it is not.
    """
    if not tail.startswith("data-") or "/" not in tail:
        return None
    folder, rest = tail.split("/", 1)
    suffix = folder[len("data-"):]
    parts = _relative_parts(rest)
    if (
        not suffix
        or suffix in (".", "..")
        or "/" in suffix
        or "\\" in suffix
        or not parts
    ):
        return None
    addons_root = root / "game" / "addons"
    for container_name in (f"tome-{suffix}", suffix):
        try:
            container = (addons_root / container_name).resolve(strict=True)
        except OSError:
            continue
        if not container.is_dir():
            continue
        for inner in (None, f"tome-{suffix}", suffix):
            base = container if inner is None else container / inner
            walk = tuple(part for part in (inner, "data") if part) + parts
            resolved = _checked_source(base / "data" / rest, container, walk)
            if resolved is not None:
                return resolved
    return None


def source_path(source: str, root: Path) -> Path | None:
    """Resolve ``@1.7.6/<tree>/...`` below the TOME_ROOT, rejecting escapes.

    Base records use ``data/...`` below ``game/modules/tome``; DLC records use
    ``data-<addon>/...`` below ``game/addons``.
    """
    if not source.startswith("@"):
        return None
    relative = source[1:]
    if "/" not in relative:
        return None
    _, tail = relative.split("/", 1)
    root_real = root.expanduser().resolve()
    if tail.startswith("data-"):
        return _addon_source_path(tail, root_real)
    return _module_source_path(tail, root_real)


def _block_bounds(
    lines: Sequence[str], line: int, *, allow_preamble: bool = False
) -> tuple[int, int]:
    """Find the ``newTalent`` table containing a 1-based source line.

    Anomaly helpers such as ``getAnomalyRadius`` are defined above the first
    ``newTalent`` (``data/talents/chronomancy/anomalies.lua:45-56``).  Only a
    caller that explicitly opts in may scan that preamble; every other slot
    keeps the previous behaviour (no candidate before the first talent).
    """
    starts = [
        index for index, text in enumerate(lines) if text.lstrip().startswith("newTalent{")
    ]
    if not starts:
        return 0, len(lines)
    target = max(0, line - 1)
    if allow_preamble and target < starts[0]:
        return 0, starts[0]
    start = starts[0]
    for candidate in starts:
        if candidate <= target:
            start = candidate
        else:
            return start, candidate
    return start, len(lines)


def _split_top_level(text: str) -> list[str]:
    parts: list[str] = []
    depth = 0
    quote: str | None = None
    current: list[str] = []
    for char in text:
        if quote:
            current.append(char)
            if char == quote:
                quote = None
            continue
        if char in "\"'":
            quote = char
            current.append(char)
            continue
        if char in "([{":
            depth += 1
        elif char in ")]}":
            depth -= 1
        if char == "," and depth == 0:
            parts.append("".join(current).strip())
            current = []
            continue
        current.append(char)
    parts.append("".join(current).strip())
    return parts


def _matching_paren(text: str, open_index: int) -> int | None:
    depth = 0
    for index in range(open_index, len(text)):
        char = text[index]
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if depth == 0:
                return index
    return None


def first_argument(text: str, fn: str) -> list[tuple[str, int]]:
    """Return ``(first_argument, offset)`` for every ``fn(...)`` in ``text``."""
    pattern = re.compile(r"(?<![\w.])" + re.escape(fn) + r"\s*\(")
    found: list[tuple[str, int]] = []
    for match in pattern.finditer(text):
        open_index = text.index("(", match.start())
        close_index = _matching_paren(text, open_index)
        if close_index is None:
            continue
        arguments = _split_top_level(text[open_index + 1 : close_index])
        if not arguments or not arguments[0]:
            continue
        found.append((" ".join(arguments[0].split()), match.start()))
    return found


def _strip_comments(line: str) -> str:
    marker = line.find("--")
    return line if marker < 0 else line[:marker]


def _local_definitions(lines: Sequence[str], call_line: int, block_start: int) -> dict[str, str]:
    """Collect ``local name = expr`` bindings in the enclosing Lua function."""
    function_start = block_start
    for index in range(call_line - 1, block_start - 1, -1):
        text = _strip_comments(lines[index])
        if re.search(r"(?:^|\s)function\s*\(", text) or "= function" in text:
            function_start = index
            break
    definitions: dict[str, str] = {}
    pattern = re.compile(r"^\s*local\s+([A-Za-z_]\w*)\s*=\s*(.+?)\s*$")
    for index in range(function_start, call_line):
        match = pattern.match(_strip_comments(lines[index]))
        if match:
            definitions[match.group(1)] = match.group(2).rstrip(",")
    return definitions


def _statement_end(lines: Sequence[str], start: int, end: int) -> int:
    """Return the last physical line of the statement beginning at ``start``."""
    depth = 0
    seen = False
    for index in range(start, end):
        line = _strip_comments(lines[index])
        depth += line.count("(") - line.count(")")
        if "(" in line:
            seen = True
        if seen and depth <= 0:
            return index
    return start


def _function_end(lines: Sequence[str], start: int, end: int) -> int:
    if re.search(r"\bend\s*,?\s*$", _strip_comments(lines[start])):
        return start
    for index in range(start + 1, end):
        if re.match(r"^\s*end\b", _strip_comments(lines[index])):
            return index
    return start


def _definition_region(
    lines: Sequence[str], name: str, start: int, end: int
) -> tuple[int, int] | None:
    """Locate ``name = function`` inside the talent block."""
    pattern = re.compile(r"^\s*" + re.escape(name) + r"\s*=\s*function\b")
    for index in range(start, end):
        if pattern.search(lines[index]):
            return index, _function_end(lines, index, end)
    return None


def _function_definition(
    lines: Sequence[str], name: str
) -> tuple[int, int] | None:
    """Locate a unique file-level function definition for a tail-call helper.

    ``gloomTalentsMindpower`` is declared ``local function`` above the first
    ``newTalent`` (``cursed/gloom.lua:29``), so the talent-block scan in
    :func:`_definition_region` cannot see it.  Only a unique definition is used;
    duplicates fail closed instead of choosing one.
    """
    patterns = (
        re.compile(r"^\s*local\s+function\s+" + re.escape(name) + r"\s*\("),
        re.compile(r"^\s*function\s+" + re.escape(name) + r"\s*\("),
        re.compile(r"^\s*" + re.escape(name) + r"\s*=\s*function\b"),
    )
    found: list[tuple[int, int]] = []
    for index, line in enumerate(lines):
        clean = _strip_comments(line)
        if any(pattern.search(clean) for pattern in patterns):
            found.append((index, _function_end(lines, index, len(lines))))
    return found[0] if len(found) == 1 else None


def _caller_regions(
    lines: Sequence[str],
    line: int,
    fn: str,
    start: int,
    end: int,
    *,
    allow_tail_helpers: bool = False,
) -> list[tuple[int, int]]:
    """Return the narrow source regions that can hold the recorded call.

    A non-tail call appears on the recorded line (or its continuation).  When
    Lua elided the getter frame, the recorded line names the talent getter, so
    the getter's own definition is the only other region worth reading.  A
    registered tail-call helper is scanned only when ``allow_tail_helpers`` is
    set; unregistered slots keep the old candidate set.
    """
    index = line - 1
    if not start <= index < end:
        return []
    statement_end = _statement_end(lines, index, end)
    statement = "\n".join(lines[index : statement_end + 1])
    regions: list[tuple[int, int]] = []
    if re.search(r"(?<![\w.])" + re.escape(fn) + r"\s*\(", statement):
        regions.append((index, statement_end))
    names = set(re.findall(r"\bt\s*\.\s*([A-Za-z_]\w*)\s*\(", statement))
    for name in sorted(names):
        region = _definition_region(lines, name, start, end)
        if region and region not in regions:
            regions.append(region)
    if allow_tail_helpers:
        helper_names = set(
            re.findall(r"(?<![\w.])([A-Za-z_]\w*)\s*\(", statement)
        )
        for name in sorted(helper_names):
            if name in {"if", "for", "while", "return", "function", "local"}:
                continue
            region = _function_definition(lines, name)
            if region and region not in regions:
                regions.append(region)
    if not regions:
        regions.append((index, min(index + 2, end - 1)))
    return regions


def _candidates(
    row: Mapping[str, Any],
    fn: str,
    recorded: Sequence[Mapping[str, Any]],
    root: Path,
    *,
    allow_preamble: bool = False,
    allow_tail_helpers: bool = False,
) -> list[Candidate]:
    seen: dict[str, Candidate] = {}
    for call in recorded:
        caller = call.get("caller") or {}
        source = str(caller.get("source") or "")
        line = int(caller.get("line") or 0)
        path = source_path(source, root)
        if path is None:
            continue
        relative = source.split("/", 1)[1]
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        start, end = _block_bounds(lines, line, allow_preamble=allow_preamble)
        for region_start, region_end in _caller_regions(
            lines,
            line,
            fn,
            start,
            end,
            allow_tail_helpers=allow_tail_helpers,
        ):
            region = "\n".join(lines[region_start : region_end + 1])
            for expression, offset in first_argument(region, fn):
                candidate_line = region_start + region[:offset].count("\n") + 1
                if expression in seen:
                    continue
                definitions = _local_definitions(lines, candidate_line, start)
                text = expression
                for name in sorted(definitions, key=len, reverse=True):
                    text = re.sub(
                        r"(?<![\w.])" + re.escape(name) + r"(?![\w])",
                        f"({definitions[name]})",
                        text,
                    )
                seen[expression] = Candidate(
                    expression=text,
                    source=relative,
                    line=candidate_line,
                )
    return list(seen.values())


# ---------------------------------------------------------------------------
# Expression parser (the subset used by talent arguments)


_TOKEN = re.compile(
    r"\s*(?:"
    r"(?P<number>(?:\d+\.\d*|\.\d+|\d+)(?:[eE][+-]?\d+)?)"
    r"|(?P<string>\"[^\"]*\"|'[^']*')"
    r"|(?P<name>[A-Za-z_]\w*)"
    r"|(?P<op>[+\-*/^(),:\[\].])"
    r")"
)


def _tokenize(text: str) -> list[tuple[str, str]]:
    tokens: list[tuple[str, str]] = []
    position = 0
    while position < len(text):
        match = _TOKEN.match(text, position)
        if not match:
            if text[position:].strip() == "":
                break
            raise Unverifiable(f"cannot tokenize {text[position:]!r}")
        kind = (
            "number"
            if match.group("number")
            else "string"
            if match.group("string")
            else "name"
            if match.group("name")
            else "op"
        )
        tokens.append((kind, match.group(kind)))
        position = match.end()
    return tokens


class _Parser:
    def __init__(self, tokens: list[tuple[str, str]]):
        self.tokens = tokens
        self.index = 0

    def peek(self) -> tuple[str, str] | None:
        return self.tokens[self.index] if self.index < len(self.tokens) else None

    def take(self, value: str | None = None) -> tuple[str, str]:
        token = self.peek()
        if token is None or (value is not None and token[1] != value):
            raise Unverifiable("unexpected end of expression")
        self.index += 1
        return token

    def parse(self) -> Any:
        node = self.additive()
        if self.peek() is not None:
            raise Unverifiable("trailing tokens")
        return node

    def additive(self) -> Any:
        node = self.multiplicative()
        while (token := self.peek()) and token[1] in ("+", "-"):
            self.take()
            node = ("bin", token[1], node, self.multiplicative())
        return node

    def multiplicative(self) -> Any:
        node = self.unary()
        while (token := self.peek()) and token[1] in ("*", "/"):
            self.take()
            node = ("bin", token[1], node, self.unary())
        return node

    def unary(self) -> Any:
        token = self.peek()
        if token and token[1] in ("-", "+"):
            self.take()
            return ("un", token[1], self.unary())
        return self.power()

    def power(self) -> Any:
        node = self.postfix(self.primary())
        token = self.peek()
        if token and token[1] == "^":
            self.take()
            node = ("bin", "^", node, self.unary())
        return node

    def postfix(self, node: Any) -> Any:
        while (token := self.peek()) and token[1] == "[":
            self.take("[")
            index = self.additive()
            self.take("]")
            node = ("index", node, index)
        return node

    def primary(self) -> Any:
        token = self.peek()
        if token is None:
            raise Unverifiable("unexpected end of expression")
        kind, value = token
        if kind == "number":
            self.take()
            return ("num", float(value))
        if kind == "string":
            self.take()
            return ("str", value[1:-1])
        if value == "(":
            self.take("(")
            node = self.additive()
            self.take(")")
            return node
        if kind != "name":
            raise Unverifiable(f"unexpected token {value!r}")
        self.take()
        node: Any = ("name", value)
        if self.peek() and self.peek()[1] == ".":
            self.take(".")
            name = self.take()[1]
            node = ("field", node, name)
            if self.peek() and self.peek()[1] == "(":
                node = ("call", node, self.arguments())
        elif self.peek() and self.peek()[1] == ":":
            self.take(":")
            name = self.take()[1]
            node = ("method", node, name, self.arguments())
        elif self.peek() and self.peek()[1] == "(":
            node = ("call", node, self.arguments())
        return node

    def arguments(self) -> list[Any]:
        self.take("(")
        arguments: list[Any] = []
        if self.peek() and self.peek()[1] == ")":
            self.take(")")
            return arguments
        while True:
            arguments.append(self.additive())
            token = self.take()
            if token[1] == ")":
                return arguments
            if token[1] != ",":
                raise Unverifiable("bad argument separator")


def parse(text: str) -> Any:
    return _Parser(_tokenize(text)).parse()


# ---------------------------------------------------------------------------
# Evaluation


def _number(value: Any) -> float | None:
    return float(value) if isinstance(value, (int, float)) else None


class _Env:
    def __init__(
        self,
        context: Mapping[str, Any],
        talent_id: str,
        calls: Sequence[Mapping[str, Any]],
        locals_map: Mapping[str, str] | None = None,
        *,
        allow_paradox: bool = False,
        hate_endpoint: float | None = None,
    ):
        self.context = context
        self.talent_id = talent_id
        self.calls = calls
        self.locals_map = dict(locals_map or {})
        self.local_nodes: dict[str, Any] = {}
        self.allow_paradox = allow_paradox
        self.hate_endpoint = hate_endpoint

    def local(self, name: str) -> Any:
        if name not in self.local_nodes:
            if name not in self.locals_map:
                raise Unverifiable(f"unknown local {name}")
            self.local_nodes[name] = parse(self.locals_map[name])
        return self.local_nodes[name]

    def stat(self, name: str, scale: Any = None, raw: bool = False) -> float:
        stats = (self.context.get("player") or {}).get("stats") or {}
        value = float(stats.get(name, 10))
        value = min(max(value, 1.0), 100.0)
        if scale is not None:
            scaled = value * float(scale) / 100.0
            value = scaled if raw else math.floor(scaled)
        return value

    def derived(self, name: str) -> float:
        return float((self.context.get("derived") or {}).get(name, 0))

    def recorded(self, fn: str, arguments: Sequence[Any]) -> float:
        wanted = [_scalar(argument) for argument in arguments]
        for call in self.calls:
            if call.get("fn") != fn:
                continue
            if _arguments_equal(call.get("args") or [], wanted):
                value = _number(call.get("result"))
                if value is None:
                    raise Unverifiable(f"{fn} result is not numeric")
                return value
        raise Unverifiable(f"no recorded {fn} call for {wanted!r}")


def _scalar(node: Any) -> Any:
    if node[0] == "num":
        return node[1]
    if node[0] == "str":
        return node[1]
    if node[0] == "name" and node[1] == "t":
        return "<talent>"
    if node[0] == "name" and node[1] == "self":
        return "<self>"
    raise Unverifiable("non-scalar argument")


def _arguments_equal(recorded: Sequence[Any], wanted: Sequence[Any]) -> bool:
    if len(recorded) != len(wanted):
        return False
    for left, right in zip(recorded, wanted):
        if isinstance(left, Mapping) and left.get("__nil"):
            left = None
        if isinstance(right, str) and right == "<talent>":
            if not isinstance(left, str) or not left.startswith("T_"):
                return False
            continue
        if isinstance(left, str) or isinstance(right, str):
            if left != right:
                return False
            continue
        number_left, number_right = _number(left), _number(right)
        if number_left is None or number_right is None:
            return False
        if abs(number_left - number_right) > TOLERANCE * max(1.0, abs(number_left)):
            return False
    return True


def _string_arg(node: Any) -> str | None:
    # The recorder stores a stat argument as a bare string; the parser sees
    # either a quoted literal or an identifier depending on the call site.
    if node[0] == "str":
        return str(node[1])
    if node[0] == "name":
        return str(node[1])
    return None


def _eval(node: Any, env: _Env) -> float:
    kind = node[0]
    if kind == "num":
        return float(node[1])
    if kind == "str":
        raise Unverifiable("string is not numeric")
    if kind == "name":
        name = node[1]
        if name == "self":
            raise Unverifiable("bare self")
        if name == "t":
            raise Unverifiable("bare t")
        return _eval(env.local(name), env)
    if kind == "field":
        obj, name = node[1], node[2]
        if obj == ("name", "self") and name == "level":
            return float((env.context.get("player") or {}).get("level", 1))
        raise Unverifiable(f"field {name}")
    if kind == "index":
        raise Unverifiable("index")
    if kind == "un":
        value = _eval(node[2], env)
        return -value if node[1] == "-" else value
    if kind == "bin":
        left = _eval(node[2], env)
        right = _eval(node[3], env)
        if node[1] == "+":
            return left + right
        if node[1] == "-":
            return left - right
        if node[1] == "*":
            return left * right
        if node[1] == "/":
            return left / right
        return left ** right
    if kind == "method":
        return _eval_method(node[1], node[2], node[3], env)
    if kind == "call":
        fn = node[1]
        if _is_paradox_call(node):
            if not env.allow_paradox or not _paradox_arguments_ok(node[2]):
                raise Unverifiable("global call")
            value = _paradox_spellpower(env.context)
            if value is None:
                raise Unverifiable("paradox spellpower unavailable")
            return value
        if _is_call_named(node, HATE_MULTIPLIER_FN):
            return _hate_multiplier_value(node, env)
        if fn[0] != "field":
            raise Unverifiable("global call")
        owner, name = fn[1], fn[2]
        if owner != ("name", "math"):
            raise Unverifiable(f"call {name}")
        values = [_eval(argument, env) for argument in node[2]]
        if name == "max":
            return max(values)
        if name == "min":
            return min(values)
        if name == "floor":
            return math.floor(values[0])
        if name == "ceil":
            return math.ceil(values[0])
        if name == "abs":
            return abs(values[0])
        if name == "sqrt":
            return math.sqrt(values[0])
        raise Unverifiable(f"math.{name}")
    raise Unverifiable("unknown node")


def _steam_value(context: Mapping[str, Any]) -> float:
    value = _number((context.get("derived") or {}).get("steam"))
    if value is None:
        raise Unverifiable("steam is not recorded", code="steam_unavailable")
    return value


def _referenced_talent_level(node: Any, env: _Env) -> float | None:
    """Return ``getTalentLevel(self.T_X)`` for a referenced talent, or ``None``.

    ``getTalentLevel`` is ``raw_level * mastery`` (``ActorTalents.lua:913-921``).
    The discovery context stores the referenced raw levels in ``talents`` and the
    current talent's final level in ``effective_level``.  A referenced talent
    absent from the map is level 0, as the engine's ``getTalentLevelRaw``.
    """
    if not (
        isinstance(node, tuple)
        and node[0] == "field"
        and node[1] == ("name", "self")
    ):
        return None
    talent = str(node[2])
    if talent == env.talent_id:
        return float(env.context.get("effective_level", 0))
    raw = (env.context.get("talents") or {}).get(talent)
    if raw is None:
        return 0.0
    return float(raw) * float(env.context.get("mastery", 1))


def _gloom_talent_levels(context: Mapping[str, Any], talent_id: str) -> float:
    """Sum the effective levels of the four Gloom talents for registered slots."""
    total = float(context.get("effective_level", 0))
    talents = context.get("talents") or {}
    mastery = float(context.get("mastery", 1))
    for referenced in GLOOM_TALENT_IDS:
        if referenced == talent_id:
            continue
        raw = talents.get(referenced)
        if raw is not None:
            total += float(raw) * mastery
    return total


def _is_call_named(node: Any, fn: str) -> bool:
    return (
        isinstance(node, tuple)
        and node[0] == "call"
        and node[1] == ("name", fn)
    )


def _literal_node(node: Any) -> float | None:
    return float(node[1]) if isinstance(node, tuple) and node[0] == "num" else None


def _hate_explicit_endpoint(node: Any) -> float | None:
    args = node[2]
    return _literal_node(args[4]) if len(args) >= 5 else None


def _hate_multiplier_value(node: Any, env: _Env) -> float:
    """Evaluate one ``getHateMultiplier`` call at a source endpoint.

    Only the literal endpoint form with the cursed-weapon bonus disabled is
    accepted.  An unrecorded ``hate`` name is allowed because the caller tries
    the two source endpoints (0 and 100) and keeps a formula only when exactly
    one reproduces every context.
    """
    args = node[2]
    if len(args) < 5:
        raise Unverifiable("getHateMultiplier arguments")
    if args[3] != ("name", "false"):
        raise Unverifiable(
            "getHateMultiplier cursed-weapon bonus", code="equipment_state"
        )
    minimum = _literal_node(args[1])
    maximum = _literal_node(args[2])
    if minimum is None or maximum is None:
        raise Unverifiable("getHateMultiplier endpoints")
    explicit = _hate_explicit_endpoint(node)
    if env.hate_endpoint is None and explicit is None:
        raise Unverifiable("getHateMultiplier hate is not recorded")
    if (
        env.hate_endpoint is not None
        and explicit is not None
        and not _matches(float(explicit), float(env.hate_endpoint))
    ):
        raise Unverifiable("getHateMultiplier hate mismatch")
    endpoint = env.hate_endpoint if env.hate_endpoint is not None else explicit
    fraction = min(float(endpoint) / 100.0, 1.0)
    return minimum + (maximum - minimum) * fraction


def _collect_calls_named(node: Any, fn: str, found: list[Any]) -> None:
    if not isinstance(node, tuple):
        return
    if _is_call_named(node, fn):
        found.append(node)
        return
    for child in node[1:]:
        if isinstance(child, tuple):
            _collect_calls_named(child, fn, found)
        elif isinstance(child, list):
            for item in child:
                _collect_calls_named(item, fn, found)


def _is_gloom_sum(node: Any) -> bool:
    """Return whether ``node`` is exactly the four-talent Gloom level sum."""
    terms: list[Any] = []

    def flatten(current: Any) -> None:
        if (
            isinstance(current, tuple)
            and current[0] == "bin"
            and current[1] == "+"
        ):
            flatten(current[2])
            flatten(current[3])
        else:
            terms.append(current)

    flatten(node)
    if len(terms) != len(GLOOM_TALENT_IDS):
        return False
    seen: list[str] = []
    for term in terms:
        if not (
            isinstance(term, tuple)
            and term[0] == "method"
            and term[1] == ("name", "self")
            and term[2] == "getTalentLevel"
            and len(term[3]) == 1
        ):
            return False
        argument = term[3][0]
        if not (
            isinstance(argument, tuple)
            and argument[0] == "field"
            and argument[1] == ("name", "self")
            and argument[2] in GLOOM_TALENT_IDS
        ):
            return False
        seen.append(str(argument[2]))
    return sorted(seen) == sorted(GLOOM_TALENT_IDS)


def _eval_method(obj: Any, name: str, args: Sequence[Any], env: _Env) -> float:
    if obj != ("name", "self"):
        raise Unverifiable(f"{name} on non-self")
    if name == "getTalentLevel":
        if args:
            referenced = _referenced_talent_level(args[0], env)
            if referenced is not None:
                return referenced
            if args[0] in (("name", "t"), ("name", "self")):
                return float(env.context.get("effective_level", 0))
            raise Unverifiable("getTalentLevel argument")
        return float(env.context.get("effective_level", 0))
    if name == "getTalentLevelRaw":
        return float(env.context.get("raw_level", 0))
    if name in ("getTalentMastery", "getTalentTypeMastery"):
        return float(env.context.get("mastery", 1))
    if name in ("getStr", "getDex", "getMag", "getWil", "getCun", "getCon"):
        scale = _eval(args[0], env) if len(args) > 0 else None
        raw = len(args) > 1 and args[1] == ("name", "true")
        return env.stat(name[3:].lower(), scale, raw)
    if name == "getSteam":
        if args:
            raise Unverifiable("getSteam arguments")
        return _steam_value(env.context)
    if name == "getStat":
        stat = _string_arg(args[0]) if args else None
        if stat not in STAT_NAMES and stat is not None:
            raise Unverifiable(f"stat {stat}")
        scale = _eval(args[1], env) if len(args) > 1 else None
        raw = len(args) > 2 and args[2] == ("name", "true")
        return env.stat(stat or "str", scale, raw)
    if name in ("combatMindpower", "combatSpellpower", "combatPhysicalpower", "combatSteampower"):
        field = {
            "combatMindpower": "mindpower",
            "combatSpellpower": "spellpower",
            "combatPhysicalpower": "physicalpower",
            "combatSteampower": "steampower",
        }[name]
        mod = _eval(args[0], env) if args else 1.0
        return env.derived(field) * mod
    if name in DAMAGE_TEMPLATES:
        return env.recorded(name, args)
    if name == "rescaleDamage":
        value = _eval(args[0], env)
        return value if value <= 0 else value**1.04
    if name == "rescaleCombatStats":
        return _rescale_combat_stats(_eval(args[0], env))
    raise Unverifiable(f"accessor {name}")


def _rescale_combat_stats(value: float) -> float:
    result = value
    interval, step = 20, 1
    shift, tier, base = 1 + step, interval, interval
    while True:
        next_result = tier + (value - base) / shift
        if next_result < result:
            result = next_result
            base += interval * shift
            tier += interval
            shift += step
        else:
            return math.floor(result)


# ---------------------------------------------------------------------------
# Rendering


def _fmt(value: float) -> str:
    if float(value).is_integer():
        return str(int(value))
    return f"{value:.4f}".rstrip("0").rstrip(".")


def _num_text(value: float) -> str:
    """Format a number only when the text round-trips to the same value."""
    text = _fmt(value)
    if not _matches(float(value), float(text)):
        raise Unverifiable(
            "number cannot be written exactly", code="unrepresentable_number"
        )
    return text


def render(node: Any, env: _Env) -> tuple[str, int, Any]:
    """Return ``(text, precedence, emitted)``.

    ``emitted`` is the semantics of the text actually written to the wiki: the
    verifier evaluates it per context, so a constant baked from one context
    cannot pass even when the source expression was correct.
    """
    if _is_gloom_sum(node):
        return GLOOM_TALENT_LEVELS_ATOM, 100, ("gloom_levels",)
    kind = node[0]
    if kind == "num":
        return _num_text(node[1]), 100, ("num", node[1])
    if kind == "name":
        name = node[1]
        if name in env.locals_map:
            return render(env.local(name), env)
        raise Unverifiable(f"name {name}")
    if kind == "field":
        if node[1] == ("name", "self") and node[2] == "level":
            return "Player Level", 100, ("field_level",)
        raise Unverifiable("field")
    if kind == "index":
        raise Unverifiable("index")
    if kind == "un":
        text, precedence, emitted = render(node[2], env)
        if precedence <= 80:
            text = f"({text})"
        return f"-{text}", 80, ("un", node[1], emitted)
    if kind == "bin":
        op = node[1]
        left_text, left_prec, left = render(node[2], env)
        right_text, right_prec, right = render(node[3], env)
        if op == "^" and node[3] == ("num", 0.5):
            return f"√({left_text})", 100, ("sqrt", left)
        precedence = {"^": 90, "*": 70, "/": 70, "+": 50, "-": 50}[op]
        if left_prec < precedence or (op == "^" and left_prec == precedence):
            left_text = f"({left_text})"
        if right_prec <= precedence and op in ("-", "/"):
            right_text = f"({right_text})"
        return f"{left_text} {op} {right_text}", precedence, ("bin", op, left, right)
    if kind == "method":
        return _render_method(node[1], node[2], node[3], env)
    if kind == "call":
        fn = node[1]
        if _is_paradox_call(node):
            if not env.allow_paradox or not _paradox_arguments_ok(node[2]):
                raise Unverifiable("call")
            if _paradox_spellpower(env.context) is None:
                raise Unverifiable("paradox spellpower unavailable")
            return PARADOX_SPELLPOWER_ATOM, 100, ("paradox_spellpower",)
        if _is_call_named(node, HATE_MULTIPLIER_FN):
            value = _hate_multiplier_value(node, env)
            return _num_text(value), 100, ("num", value)
        if fn[0] == "field" and fn[2] in ("max", "min", "floor", "ceil", "abs", "sqrt"):
            rendered = [render(argument, env) for argument in node[2]]
            values = ", ".join(item[0] for item in rendered)
            return (
                f"{fn[2]}({values})",
                100,
                ("math", fn[2], [item[2] for item in rendered]),
            )
        raise Unverifiable("call")
    raise Unverifiable("unknown node")


def _render_method(obj: Any, name: str, args: Sequence[Any], env: _Env) -> tuple[str, int, Any]:
    if obj != ("name", "self"):
        raise Unverifiable("method on non-self")
    if name == "getTalentLevel":
        if args and isinstance(args[0], tuple) and args[0][0] == "field":
            # The four-talent Gloom sum is recognized as a whole by ``render``;
            # an individual referenced talent has no wiki atom.
            raise Unverifiable("referenced talent level has no wiki atom")
        return "Talent Level", 100, ("talent_level",)
    if name == "getTalentLevelRaw":
        return "Raw Talent Level", 100, ("raw_talent_level",)
    if name in ("getTalentMastery", "getTalentTypeMastery"):
        return "Talent Mastery", 100, ("mastery",)
    if name == "getSteam":
        if args:
            raise Unverifiable("getSteam arguments")
        _steam_value(env.context)
        return STEAM_ATOM, 100, ("steam",)
    if name in ("getStr", "getDex", "getMag", "getWil", "getCun", "getCon"):
        stat = name[3:].lower()
        if not args:
            return STAT_NAMES[stat], 100, ("stat", stat)
        scale = _eval(args[0], env)
        if len(args) > 1 and args[1] == ("name", "true"):
            factor = scale / 100.0
            return (
                f"{_num_text(factor)} * {STAT_NAMES[stat]}",
                70,
                ("stat_mul", stat, factor),
            )
        # The engine floors a scaled stat unless ``raw`` is true.  Keep the
        # original scale and the division in the text so the floor is faithful.
        return (
            f"floor({_num_text(scale)} * {STAT_NAMES[stat]} / 100)",
            100,
            ("stat_floor", stat, scale),
        )
    if name == "getStat":
        stat = _string_arg(args[0]) if args else "str"
        if stat not in STAT_NAMES:
            raise Unverifiable(f"stat {stat}")
        if len(args) > 1:
            scale = _eval(args[1], env)
            if len(args) > 2 and args[2] == ("name", "true"):
                factor = scale / 100.0
                return (
                    f"{_num_text(factor)} * {STAT_NAMES[stat]}",
                    70,
                    ("stat_mul", stat, factor),
                )
            return (
                f"floor({_num_text(scale)} * {STAT_NAMES[stat]} / 100)",
                100,
                ("stat_floor", stat, scale),
            )
        return STAT_NAMES[stat], 100, ("stat", stat)
    if name in ("combatMindpower", "combatSpellpower", "combatPhysicalpower", "combatSteampower"):
        field = {
            "combatMindpower": "mindpower",
            "combatSpellpower": "spellpower",
            "combatPhysicalpower": "physicalpower",
            "combatSteampower": "steampower",
        }[name]
        label = {
            "mindpower": "Mindpower",
            "spellpower": "Spellpower",
            "physicalpower": "Physical Power",
            "steampower": "Steampower",
        }[field]
        if not args:
            return label, 100, ("power", field, None)
        mod = _eval(args[0], env)
        return (
            f"{_num_text(mod)} * {label}",
            70,
            ("power", field, ("num", mod)),
        )
    template = DAMAGE_TEMPLATES.get(name)
    if template:
        template_name, wants_stat = template
        parts: list[str] = []
        if wants_stat:
            stat = _string_arg(args[1]) if len(args) > 1 else None
            if stat not in STAT_NAMES:
                raise Unverifiable("damage stat")
            parts.append(STAT_NAMES[stat])
            arguments = args[2:4]
        else:
            arguments = args[1:3]
        for argument in arguments:
            parts.append(_num_text(_eval(argument, env)))
        return (
            "{{" + template_name + "|" + "|".join(parts) + "}}",
            100,
            ("recorded", name, list(args)),
        )
    if name == "rescaleDamage":
        text, _, emitted = render(args[0], env)
        return f"({text} ^ 1.04)", 100, ("rescale_damage", emitted)
    if name == "rescaleCombatStats":
        raise Unverifiable("rescaleCombatStats has no faithful wiki spelling", code="unrepresentable_helper")
    raise Unverifiable(f"method {name}")


def _eval_emitted(node: Any, env: _Env) -> float:
    """Evaluate the formula as written, not the source expression."""
    kind = node[0]
    if kind == "num":
        return float(node[1])
    if kind == "paradox_spellpower":
        value = _paradox_spellpower(env.context)
        if value is None:
            raise Unverifiable("paradox spellpower unavailable")
        return value
    if kind == "steam":
        return _steam_value(env.context)
    if kind == "gloom_levels":
        return _gloom_talent_levels(env.context, env.talent_id)
    if kind == "bin":
        left = _eval_emitted(node[2], env)
        right = _eval_emitted(node[3], env)
        if node[1] == "+":
            return left + right
        if node[1] == "-":
            return left - right
        if node[1] == "*":
            return left * right
        if node[1] == "/":
            return left / right
        return left**right
    if kind == "un":
        value = _eval_emitted(node[2], env)
        return -value if node[1] == "-" else value
    if kind == "sqrt":
        return math.sqrt(_eval_emitted(node[1], env))
    if kind == "talent_level":
        return float(env.context.get("effective_level", 0))
    if kind == "raw_talent_level":
        return float(env.context.get("raw_level", 0))
    if kind == "mastery":
        return float(env.context.get("mastery", 1))
    if kind == "field_level":
        return float((env.context.get("player") or {}).get("level", 1))
    if kind == "stat":
        return env.stat(node[1])
    if kind == "stat_mul":
        return env.stat(node[1]) * float(node[2])
    if kind == "stat_floor":
        return math.floor(env.stat(node[1]) * float(node[2]) / 100.0)
    if kind == "power":
        mod = 1.0 if node[2] is None else _eval_emitted(node[2], env)
        return env.derived(node[1]) * mod
    if kind == "recorded":
        return env.recorded(node[1], node[2])
    if kind == "math":
        values = [_eval_emitted(argument, env) for argument in node[2]]
        name = node[1]
        if name == "max":
            return values[0] if len(values) == 1 else max(values)
        if name == "min":
            return values[0] if len(values) == 1 else min(values)
        if name == "floor":
            return math.floor(values[0])
        if name == "ceil":
            return math.ceil(values[0])
        if name == "abs":
            return abs(values[0])
        return math.sqrt(values[0])
    if kind == "rescale_damage":
        value = _eval_emitted(node[1], env)
        return value if value <= 0 else value**1.04
    raise Unverifiable("bad emitted node")


# ---------------------------------------------------------------------------
# Verification


def _matches(expected: float, actual: float) -> bool:
    return abs(expected - actual) <= TOLERANCE * max(1.0, abs(expected), abs(actual))


def _norm(expression: str) -> str:
    return " ".join(expression.replace("(", " ( ").replace(")", " ) ").split())


def _assignments(row: Mapping[str, Any], fn: str, ordinal: int) -> dict[str, list[Mapping[str, Any]]]:
    result: dict[str, list[Mapping[str, Any]]] = {}
    for context_id, calls in (row.get("calls") or {}).items():
        matches = [
            call for call in calls if call.get("fn") == fn and int(call.get("ordinal", 0)) == ordinal
        ]
        if matches:
            result[str(context_id)] = matches
    return result


def resolve(
    talent_id: str,
    slot: Mapping[str, Any],
    row: Mapping[str, Any],
    contexts: Mapping[str, Mapping[str, Any]] | None,
    *,
    root: Path | None = None,
) -> Resolution:
    """Verify the ``x`` expression for one slot; never guess."""
    call = slot.get("call") or {}
    fn = str(call.get("fn") or "")
    if fn not in ("combatScale", "combatLimit"):
        return Resolution(False, "not_an_x_slot")
    slot_id = str(slot.get("slot_id") or f"{talent_id}:?")
    if slot_id in STUBBED_RANDOMNESS_X_SLOTS:
        return Resolution(False, "stubbed_randomness")
    paradox_target = slot_id in PARADOX_SPELLPOWER_X_SLOTS
    if not contexts:
        return Resolution(False, "no_contexts")
    assignments = _assignments(row, fn, int(call.get("ordinal") or 0))
    if not assignments:
        return Resolution(False, "no_recorded_x")
    conflicts = getattr(contexts, "conflicts", set())
    if conflicts.intersection(assignments):
        return Resolution(False, "conflicting_context_hash")
    if any(
        context_id not in contexts or not (entries[0].get("args") or [])
        for context_id, entries in assignments.items()
    ):
        return Resolution(False, "incomplete_contexts")
    all_calls = {
        str(context_id): calls for context_id, calls in (row.get("calls") or {}).items()
    }
    calls = [entry for entries in assignments.values() for entry in entries]
    gloom_target = slot_id in GLOOM_X_SLOTS
    candidates = _candidates(
        row,
        fn,
        calls,
        source_root(root),
        allow_preamble=paradox_target,
        allow_tail_helpers=gloom_target,
    )
    if not candidates:
        return Resolution(False, "no_source_candidate")

    verified: list[tuple[Candidate, str, int, float | None]] = []
    render_codes: list[str] = []
    rendered_any = False
    saw_hate_calls = False
    for candidate in candidates:
        try:
            source_node = parse(candidate.expression)
        except Unverifiable as error:
            render_codes.append(error.code)
            continue
        if paradox_target and not _is_paradox_call(source_node):
            render_codes.append("unverified_x")
            continue
        hate_calls: list[Any] = []
        _collect_calls_named(source_node, HATE_MULTIPLIER_FN, hate_calls)
        saw_hate_calls = saw_hate_calls or bool(hate_calls)
        explicit = {
            value
            for call in hate_calls
            if (value := _hate_explicit_endpoint(call)) is not None
        }
        if explicit:
            endpoints: tuple[float | None, ...] = tuple(sorted(explicit))
        elif hate_calls:
            endpoints = HATE_ENDPOINTS
        else:
            endpoints = (None,)
        env_context = next((key for key in assignments if key in contexts), None)
        if env_context is None:
            continue
        for endpoint in endpoints:
            try:
                text, _, emitted = render(
                    source_node,
                    _Env(
                        contexts[env_context],
                        talent_id,
                        all_calls.get(env_context, []),
                        allow_paradox=paradox_target,
                        hate_endpoint=endpoint,
                    ),
                )
            except Unverifiable as error:
                render_codes.append(error.code)
                continue
            rendered_any = True
            matched = True
            checked = 0
            for context_id, entries in assignments.items():
                context = contexts.get(context_id)
                expected = entries[0].get("args") or []
                if context is None or not expected:
                    matched = False
                    break
                environment = _Env(
                    context,
                    talent_id,
                    all_calls.get(context_id, []),
                    allow_paradox=paradox_target,
                    hate_endpoint=endpoint,
                )
                try:
                    source_actual = _eval(source_node, environment)
                    emitted_actual = _eval_emitted(emitted, environment)
                except Unverifiable:
                    matched = False
                    break
                if not _matches(float(expected[0]), float(source_actual)):
                    matched = False
                    break
                if not _matches(float(expected[0]), float(emitted_actual)):
                    matched = False
                    break
                checked += 1
            if matched and checked:
                verified.append((candidate, text, checked, endpoint))

    distinct: dict[tuple[str, str], tuple[Candidate, str, int, float | None]] = {}
    for candidate, text, checked, endpoint in verified:
        distinct.setdefault((_norm(candidate.expression), text), (
            candidate,
            text,
            checked,
            endpoint,
        ))
    if len(distinct) == 1:
        candidate, text, checked, endpoint = next(iter(distinct.values()))
        detail = (
            f"getHateMultiplier at hate {_fmt(float(endpoint))}"
            if endpoint is not None
            else None
        )
        return Resolution(
            True, None, text, candidate, checked, candidates, detail=detail
        )
    if len(distinct) > 1:
        return Resolution(False, "ambiguous_x_candidate", None, None, 0, candidates)
    if not rendered_any and render_codes:
        reason = render_codes[0]
        return Resolution(False, reason, None, candidates[0], 0, candidates)
    if saw_hate_calls:
        return Resolution(
            False, "unverified_hate_endpoint", None, candidates[0], 0, candidates
        )
    return Resolution(False, "unverified_x", None, candidates[0], 0, candidates)

def verify_slot(
    talent_id: str,
    slot: Mapping[str, Any],
    row: Mapping[str, Any],
    contexts: Mapping[str, Mapping[str, Any]] | None,
    *,
    root: Path | None = None,
) -> dict[str, Any]:
    """Return a copy of a rendered slot with ``x`` recovered and verified."""
    rendered = dict(slot)
    fragment = rendered.get("fragment")
    if not isinstance(fragment, str) or "<x>" not in fragment:
        return rendered
    slot_id = str(rendered.get("slot_id") or f"{talent_id}:?")
    stubbed = STUBBED_RANDOMNESS_X_SLOTS.get(slot_id)
    if stubbed is not None:
        evidence = dict(rendered.get("evidence") or {})
        evidence["x_reason"] = "stubbed_randomness"
        evidence["x_randomness"] = dict(stubbed)
        rendered.update(
            {
                "status": "needs_manual",
                "reason": "stubbed_randomness",
                "evidence": evidence,
            }
        )
        return rendered
    evidence = dict(rendered.get("evidence") or {})
    resolution = resolve(talent_id, rendered, row, contexts, root=root)
    if resolution.verified and resolution.expression is not None:
        candidate = resolution.candidate
        evidence["x_expression"] = resolution.expression
        evidence["x_source"] = {
            "file": candidate.source if candidate else None,
            "line": candidate.line if candidate else None,
        }
        evidence["x_contexts"] = resolution.checked
        if resolution.detail:
            evidence["x_detail"] = resolution.detail
        args = list(rendered.get("args") or [])
        if args:
            args[0] = resolution.expression
        rendered.update(
            {
                "status": "ok",
                "args": args,
                "fragment": fragment.replace("<x>", resolution.expression),
                "evidence": evidence,
            }
        )
        rendered.pop("manual_fields", None)
        rendered.pop("reason", None)
        return rendered

    candidate = resolution.candidate
    evidence["x_candidate"] = {
        "expression": candidate.expression if candidate else None,
        "file": candidate.source if candidate else None,
        "line": candidate.line if candidate else None,
    }
    if resolution.candidates:
        evidence["x_candidates"] = [item.expression for item in resolution.candidates]
    x_reason = resolution.reason or "unverified_x"
    evidence["x_reason"] = x_reason
    previous_reason = rendered.get("reason")
    if previous_reason and previous_reason != "template requires a free-text field":
        # The wiki renderer already rejected the slot for a stronger reason;
        # keep it and record the x attempt in evidence only.
        reason = previous_reason
    else:
        reason = x_reason
    rendered.update(
        {
            "status": "needs_manual",
            "reason": reason,
            "evidence": evidence,
        }
    )
    return rendered
