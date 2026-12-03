"""Bounded compound-expression recovery for sampled scaling slots.

The one-call-plus-transform model in :mod:`record` explains most numeric slots.
The remainder are values a talent computes from one or two recorded calls plus
context inputs (``100 + 70 * combatTalentScale(...)``, ``c1 + c2``,
``Cun * combatTalentLimit(...)``).  This module fits that shape and *verifies*
it before anything is emitted.

Budget (approved 2026-12-02):

- at most :data:`MAX_CALLS` distinct recorded call sites;
- at most :data:`MAX_BASE_TERMS` additive terms plus one constant;
- expression depth at most :data:`MAX_DEPTH`, where an n-ary ``+``/``*`` counts
  as one level (so ``15 + 2 * Mindpower * c1 + c2`` is depth 2);
- coefficients are small, terminating rationals (:data:`MAX_COEFF_NUMERATOR`,
  :data:`MAX_COEFF_DENOMINATOR`), because the text must be written exactly.

Every candidate is evaluated on *every* discovery context where the slot and
its calls were recorded, using the unrounded argument value and the recorded
call results.  Only a unique best candidate is emitted.  Otherwise the slot
keeps a precise reason:

- ``no_recorded_call`` - no recorded call is needed: context inputs alone
  reproduce the value, so no call can be credited;
- ``expression_out_of_budget`` - a wider search (three terms or deeper nesting)
  reproduces the value, but not within the budget;
- ``expression_external_helper`` - the call is wrapped by an engine helper whose
  argument is not recorded (hate, paradox), so no constant is faithful;
- ``expression_source_unavailable`` - the call site cannot be read, so the
  helper scan cannot clear it (this fails closed, never open);
- ``expression_unverified`` - nothing verified uniquely (ambiguous, no fit, or a
  coefficient/call the wiki text cannot spell).

The fit is a measurement, not a proof for character states outside the discovery
grid.  Emitted text is always the arithmetic actually written to the wiki.
"""

from __future__ import annotations

import itertools
import math
import re
from dataclasses import dataclass, field
from decimal import Decimal, localcontext
from fractions import Fraction
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from . import xexpr as source_module

TOLERANCE = 1e-9
MAX_DEPTH = 2
MAX_CALLS = 2
MAX_BASE_TERMS = 2
MAX_COEFF_NUMERATOR = 100
MAX_COEFF_DENOMINATOR = 64
WIDE_MAX_DEPTH = 4
WIDE_MAX_TERMS = 3
WIDE_MAX_NUMERATOR = 100
WIDE_MAX_DENOMINATOR = 16

STAT_LABELS = {
    "str": "Str",
    "dex": "Dex",
    "mag": "Mag",
    "wil": "Will",
    "cun": "Cun",
    "con": "Con",
}

# ``ActorStats:getStat`` clamps a normal stat into
# ``stats_def[stat].min .. stats_def[stat].max`` before any scaling
# (``game/engines/default/engine/interface/ActorStats.lua:123``), and ToME
# defines all six stats with min 1 and max 100
# (``game/modules/tome/load.lua:183-188``).  Discovery contexts may carry a raw
# stress value above the cap, but the engine reads the clamped one, so the
# verification atom must match the accessor.
STAT_MIN = 1.0
STAT_MAX = 100.0

POWER_LABELS = {
    "mindpower": "Mindpower",
    "spellpower": "Spellpower",
    "physicalpower": "Physical Power",
    "steampower": "Steampower",
    "mind_crit": "Mind Crit",
    "spell_crit": "Spell Crit",
    "physical_crit": "Physical Crit",
}

# Reasons that mean "keep the slot sampled" and their order of specificity.
REASON_NO_CALL = "no_recorded_call"
REASON_OUT_OF_BUDGET = "expression_out_of_budget"
REASON_EXTERNAL_HELPER = "expression_external_helper"
REASON_SOURCE_UNAVAILABLE = "expression_source_unavailable"
REASON_UNVERIFIED = "expression_unverified"

# Engine helpers that multiply a recorded result by a character input which is
# not part of the discovery grid.  ``getHateMultiplier`` reads the cursed hate
# pool (``cursed/slaughter.lua:36``) and ``getExtensionModifier`` reads paradox
# (``chronomancy/chronomancer.lua:188``).  Baking their output into a constant
# would make the wiki text wrong for every other input value, so an expression
# that uses such a call is rejected rather than emitted.
EXTERNAL_INPUT_HELPERS = ("getHateMultiplier", "getExtensionModifier")


class Unrepresentable(Exception):
    """The candidate cannot be written as exact wiki arithmetic."""


@dataclass(frozen=True)
class CallSeries:
    """One recorded call site, aligned across discovery contexts."""

    fn: str
    source: str | None
    line: int | None
    position: int
    args: tuple
    values: Mapping[str, float]
    stable_args: bool

    @property
    def key(self) -> tuple:
        return (self.fn, self.source, self.line, self.position)


@dataclass
class Resolution:
    verified: bool
    reason: str | None = None
    expression: str | None = None
    detail: str | None = None
    depth: int = 0
    checked: int = 0
    calls: list[dict[str, Any]] = field(default_factory=list)
    atoms: list[str] = field(default_factory=list)
    candidate: str | None = None

    @property
    def calls_used(self) -> int:
        return len(self.calls)


# ---------------------------------------------------------------------------
# Context inputs and recorded calls


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _context_atoms(context: Mapping[str, Any]) -> dict[str, tuple[str, float]]:
    """Return ``id -> (wiki label, value)`` for the numeric context inputs."""
    player = context.get("player") or {}
    derived = context.get("derived") or {}
    atoms: dict[str, tuple[str, float]] = {
        "talent_level": ("Talent Level", float(context.get("effective_level") or 0)),
        "raw_talent_level": ("Raw Talent Level", float(context.get("raw_level") or 0)),
        "mastery": ("Talent Mastery", float(context.get("mastery") or 1)),
        "player_level": ("Player Level", float(player.get("level") or 1)),
        "max_life": ("Max Life", float(player.get("max_life") or 0)),
        "life": ("Life", float(player.get("life") or 0)),
    }
    for stat, label in STAT_LABELS.items():
        value = (player.get("stats") or {}).get(stat)
        if isinstance(value, (int, float)):
            # Verify with the value ``getStat`` actually returns; the raw
            # discovery context can exceed the engine cap.
            atoms[stat] = (label, min(max(float(value), STAT_MIN), STAT_MAX))
    for field, label in POWER_LABELS.items():
        value = derived.get(field)
        if isinstance(value, (int, float)):
            atoms[field] = (label, float(value))
    return atoms


def _args_equal(left: Sequence[Any], right: Sequence[Any]) -> bool:
    if len(left) != len(right):
        return False
    for a, b in zip(left, right):
        if isinstance(a, str) or isinstance(b, str):
            if a != b:
                return False
            continue
        number_a, number_b = _number(a), _number(b)
        if number_a is None or number_b is None:
            if a != b:
                return False
            continue
        if abs(number_a - number_b) > TOLERANCE * max(1.0, abs(number_a), abs(number_b)):
            return False
    return True


def call_series(
    row: Mapping[str, Any],
    context_ids: Sequence[str],
    accept: Callable[[str, Sequence[Any]], bool] | None = None,
) -> list[CallSeries]:
    """Align recorded calls by call site, then by ordinal within the site.

    Recorder ordinals shift between contexts, but the order of two calls at one
    source line is stable.  A site whose call count differs in any context is
    dropped rather than mis-aligned.
    """
    grouped: dict[tuple[str, str | None, int | None], dict[str, list[Mapping[str, Any]]]] = {}
    for context_id in context_ids:
        for call in (row.get("calls") or {}).get(context_id) or []:
            fn = str(call.get("fn") or "")
            if not fn or _number(call.get("result")) is None:
                continue
            args = tuple(call.get("args") or [])
            if accept is not None and not accept(fn, args):
                continue
            caller = call.get("caller") or {}
            site = (fn, caller.get("source"), caller.get("line"))
            grouped.setdefault(site, {}).setdefault(context_id, []).append(call)

    series: list[CallSeries] = []
    for (fn, source, line), by_context in sorted(
        grouped.items(), key=lambda item: (str(item[0][0]), str(item[0][1]), int(item[0][2] or 0))
    ):
        if any(context_id not in by_context for context_id in context_ids):
            continue
        counts = {len(by_context[context_id]) for context_id in context_ids}
        if len(counts) != 1:
            continue
        count = counts.pop()
        for position in range(count):
            ordered = {
                context_id: sorted(
                    by_context[context_id], key=lambda item: int(item.get("ordinal") or 0)
                )[position]
                for context_id in context_ids
            }
            values = {
                context_id: float(_number(ordered[context_id].get("result")))
                for context_id in context_ids
            }
            args = tuple(ordered[context_ids[0]].get("args") or [])
            stable = all(
                _args_equal(args, tuple(ordered[context_id].get("args") or []))
                for context_id in context_ids
            )
            series.append(
                CallSeries(
                    fn=fn,
                    source=source,
                    line=line,
                    position=position,
                    args=args,
                    values=values,
                    stable_args=stable,
                )
            )
    return series


# ---------------------------------------------------------------------------
# Linear fitting


def _close(expected: float, actual: float) -> bool:
    return abs(expected - actual) <= TOLERANCE * max(1.0, abs(expected), abs(actual))


def _solve(rows: Sequence[Sequence[float]], targets: Sequence[float]) -> list[float] | None:
    """Least-squares normal equations, solved by Gaussian elimination."""
    size = len(rows[0])
    matrix = [[0.0] * size for _ in range(size)]
    vector = [0.0] * size
    for row, target in zip(rows, targets):
        for i in range(size):
            vector[i] += row[i] * target
            for j in range(size):
                matrix[i][j] += row[i] * row[j]
    for column in range(size):
        pivot = max(range(column, size), key=lambda index: abs(matrix[index][column]))
        if abs(matrix[pivot][column]) < 1e-12:
            return None
        matrix[column], matrix[pivot] = matrix[pivot], matrix[column]
        vector[column], vector[pivot] = vector[pivot], vector[column]
        for lower in range(column + 1, size):
            factor = matrix[lower][column] / matrix[column][column]
            for index in range(column, size):
                matrix[lower][index] -= factor * matrix[column][index]
            vector[lower] -= factor * vector[column]
    solution = [0.0] * size
    for column in range(size - 1, -1, -1):
        remainder = vector[column] - sum(
            matrix[column][index] * solution[index] for index in range(column + 1, size)
        )
        solution[column] = remainder / matrix[column][column]
    return solution


def _simple(value: float, max_numerator: int, max_denominator: int) -> Fraction | None:
    if not math.isfinite(value):
        return None
    fraction = Fraction(value).limit_denominator(max_denominator)
    if abs(float(fraction) - value) > 1e-9 * max(1.0, abs(value)):
        return None
    if abs(fraction.numerator) > max_numerator or fraction == 0:
        return None
    return fraction


def _fit(
    terms: Sequence[Mapping[str, float]],
    context_ids: Sequence[str],
    targets: Mapping[str, float],
    offset: bool,
    max_numerator: int,
    max_denominator: int,
) -> tuple[list[Fraction], Fraction] | None:
    rows = [
        [term[context_id] for term in terms] + ([1.0] if offset else [])
        for context_id in context_ids
    ]
    solution = _solve(rows, [targets[context_id] for context_id in context_ids])
    if solution is None:
        return None
    coefficients = [
        _simple(value, max_numerator, max_denominator) for value in solution[: len(terms)]
    ]
    intercept = (
        _simple(solution[len(terms)], max_numerator, max_denominator)
        if offset
        else Fraction(0)
    )
    if any(coefficient is None for coefficient in coefficients) or intercept is None:
        return None
    for context_id in context_ids:
        predicted = sum(
            float(coefficient) * term[context_id]
            for coefficient, term in zip(coefficients, terms)
        ) + (float(intercept) if offset else 0.0)
        if not _close(targets[context_id], predicted):
            return None
    return coefficients, intercept  # type: ignore[return-value]


# ---------------------------------------------------------------------------
# Expression nodes


Node = tuple


def _node_depth(node: Node) -> int:
    kind = node[0]
    if kind in ("num", "call", "atom"):
        return 0
    if kind in ("add", "mul"):
        return 1 + max((_node_depth(child) for child in node[1]), default=0)
    if kind == "neg":
        # Subtraction is part of the additive level, not a nested operator.
        return _node_depth(node[1])
    if kind in ("floor", "ceil"):
        return 1 + _node_depth(node[1])
    return 99


def _call_node(series: CallSeries, rounding: str | None) -> Node:
    node: Node = ("call", series.key, series.fn, tuple(series.args))
    if rounding:
        node = (rounding, node)
    return node


def _base_term(term: tuple, series: list[CallSeries], atom_labels: Mapping[str, str]) -> Node:
    kind = term[0]
    if kind == "call":
        return _call_node(series[term[1]], term[2])
    if kind == "atom_call":
        atom_id, index = term[1], term[2]
        return ("mul", [("atom", atom_id, atom_labels[atom_id]), _call_node(series[index], None)])
    if kind == "atom_atom":
        first, second = term[1], term[2]
        return (
            "mul",
            [
                ("atom", first, atom_labels[first]),
                ("atom", second, atom_labels[second]),
            ],
        )
    if kind == "atom":
        return ("atom", term[1], atom_labels[term[1]])
    if kind == "atom_round":
        atom_id, rounding = term[1], term[2]
        return (rounding, ("atom", atom_id, atom_labels[atom_id]))
    raise Unrepresentable(f"unknown base term {kind}")


def _decimal_text(value: Fraction) -> str:
    denominator = value.denominator
    reduced = denominator
    while reduced % 2 == 0:
        reduced //= 2
    while reduced % 5 == 0:
        reduced //= 5
    if reduced != 1:
        raise Unrepresentable(f"coefficient {value} has no exact decimal form")
    with localcontext() as decimal_context:
        decimal_context.prec = 40
        text = format(Decimal(value.numerator) / Decimal(denominator), "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    if text in ("", "-0"):
        text = "0"
    if Fraction(text) != value:
        raise Unrepresentable(f"coefficient {value} does not round-trip")
    return text


def _render(node: Node, call_text: Callable[[str, tuple], str]) -> str:
    kind = node[0]
    if kind == "num":
        return _decimal_text(node[1])
    if kind == "call":
        _, _key, fn, args = node
        return call_text(fn, args)
    if kind == "atom":
        return node[2]
    if kind == "neg":
        inner = _render(node[1], call_text)
        return f"-({inner})"
    if kind in ("floor", "ceil"):
        return f"{kind}({_render(node[1], call_text)})"
    if kind == "mul":
        factors = [_render(child, call_text) for child in node[1]]
        return " * ".join(factors)
    if kind == "add":
        parts: list[str] = []
        for child in node[1]:
            if child[0] == "neg":
                body = _render(child[1], call_text)
                parts.append(f"- {body}" if parts else f"-{body}")
            else:
                body = _render(child, call_text)
                parts.append(f"+ {body}" if parts else body)
        return " ".join(parts)
    raise Unrepresentable(f"unknown node {kind}")


def _add(terms: Sequence[Node], intercept: Fraction) -> Node:
    constant = ("num", abs(intercept)) if intercept else None
    if constant is not None and intercept < 0:
        constant = ("neg", constant)
    nodes: list[Node] = list(terms)
    if constant is not None:
        if len(nodes) == 1 and nodes[0][0] == "neg":
            # ``100 - c`` reads better than ``-c + 100`` and is the house style
            # for a complement.
            nodes.insert(0, constant)
        else:
            nodes.append(constant)
    if len(nodes) == 1:
        return nodes[0]
    return ("add", nodes)


def _scaled(coefficient: Fraction, node: Node) -> Node:
    if abs(coefficient) == 1:
        return node
    magnitude = abs(coefficient)
    multiplier: Node = ("num", magnitude)
    if node[0] == "mul":
        return ("mul", [multiplier] + list(node[1]))
    return ("mul", [multiplier, node])


def _signed(coefficient: Fraction, node: Node) -> Node:
    scaled = _scaled(coefficient, node)
    return ("neg", scaled) if coefficient < 0 else scaled


# ---------------------------------------------------------------------------
# Candidate search


@dataclass(frozen=True)
class Budget:
    max_terms: int = MAX_BASE_TERMS
    include_atoms: bool = False
    max_numerator: int = MAX_COEFF_NUMERATOR
    max_denominator: int = MAX_COEFF_DENOMINATOR
    max_depth: int = MAX_DEPTH
    max_calls: int = MAX_CALLS
    products: bool = True
    atom_pairs: bool = False
    rounding: bool = True
    atom_ceiling: bool = False


# Atoms that multiply a recorded call in the fitted shapes.  Levels, mastery
# and life totals are additive/intercept inputs; a product with them is either
# unidentifiable (frozen) or a known display helper, not a stat multiplier.
MULTIPLIER_ATOMS = (
    frozenset(STAT_LABELS) | frozenset(POWER_LABELS) | {"player_level"}
)

# The verified grammar only approves ``math.ceil`` for the effective talent
# level (Blended Threads / Dimensional Shift).  Rounding any other context
# input is an unverified formula, even when it happens to fit the grid.
CEILING_ATOMS = frozenset({"talent_level"})


def _base_terms(
    series: Sequence[CallSeries],
    atom_ids: Sequence[str],
    atom_values: Mapping[str, Mapping[str, float]],
    budget: Budget,
) -> list[tuple[tuple, Mapping[str, float]]]:
    terms: list[tuple[tuple, Mapping[str, float]]] = []
    for index, item in enumerate(series):
        terms.append((("call", index, None), item.values))
        if budget.rounding:
            for rounding in ("floor", "ceil"):
                terms.append(
                    (
                        ("call", index, rounding),
                        {
                            context_id: float(
                                math.floor(value) if rounding == "floor" else math.ceil(value)
                            )
                            for context_id, value in item.values.items()
                        },
                    )
                )
    if budget.include_atoms:
        for atom_id in atom_ids:
            terms.append((("atom", atom_id), atom_values[atom_id]))
    if budget.atom_ceiling:
        # A talent may ceiling a context input before displaying it
        # (``math.ceil(self:getTalentLevel(t))`` in Blended Threads and
        # Dimensional Shift).  Only the effective Talent Level is approved by
        # the verified grammar; ceiling any other context input would express
        # an unverified engine formula that merely coincides on the grid.  Only
        # add the ceiling when it moves a value: on an integer-valued level
        # every rounding is cosmetic and would tie with the plain atom, making
        # an otherwise unique fit ambiguous.  Floor is not added because no
        # approved slot needs it.
        for atom_id in atom_ids:
            if atom_id not in CEILING_ATOMS:
                continue
            raw = atom_values[atom_id]
            values = {
                context_id: float(math.ceil(value))
                for context_id, value in raw.items()
            }
            if not _varying(raw) or all(
                _close(values[context_id], raw[context_id]) for context_id in values
            ):
                continue
            terms.append((("atom_round", atom_id, "ceil"), values))
    if budget.products:
        for atom_id in atom_ids:
            if atom_id not in MULTIPLIER_ATOMS:
                continue
            for index, item in enumerate(series):
                terms.append(
                    (
                        ("atom_call", atom_id, index),
                        {
                            context_id: atom_values[atom_id][context_id] * item.values[context_id]
                            for context_id in item.values
                        },
                    )
                )
    if budget.atom_pairs:
        for first, second in itertools.combinations(atom_ids, 2):
            terms.append(
                (
                    ("atom_atom", first, second),
                    {
                        context_id: atom_values[first][context_id] * atom_values[second][context_id]
                        for context_id in atom_values[first]
                    },
                )
            )
    return terms


def _varying(values: Mapping[str, float]) -> bool:
    unique = {round(value, 12) for value in values.values()}
    return len(unique) > 1


def _calls_in(node: Node, found: set[tuple]) -> None:
    if node[0] == "call":
        found.add(node[1])
    for child in node[1] if node[0] in ("add", "mul") else ():
        _calls_in(child, found)
    if node[0] in ("floor", "ceil", "neg"):
        _calls_in(node[1], found)


@dataclass
class Candidate:
    rank: tuple
    text: str
    node: Node
    calls: list[CallSeries]
    atoms: list[str]
    depth: int
    intercept: Fraction
    terms: int


def _candidates(
    series: Sequence[CallSeries],
    atom_ids: Sequence[str],
    atom_labels: Mapping[str, str],
    atom_values: Mapping[str, Mapping[str, float]],
    context_ids: Sequence[str],
    targets: Mapping[str, float],
    budget: Budget,
    call_text: Callable[[str, tuple], str],
    require_call: bool,
) -> list[Candidate]:
    # The wiki text is the annotation, so two different call series may not
    # share one template spelling unless they agree in every context.
    text_by_args: dict[tuple, str] = {}
    text_owner: dict[str, CallSeries] = {}
    conflicts: set[str] = set()
    usable: list[CallSeries] = []
    for item in series:
        if not _varying(item.values) or not item.stable_args:
            continue
        key = (item.fn, item.args)
        try:
            text = call_text(item.fn, item.args)
        except Unrepresentable:
            continue
        text_by_args[key] = text
        owner = text_owner.get(text)
        if owner is not None and any(
            not _close(item.values[context_id], owner.values[context_id])
            for context_id in context_ids
        ):
            conflicts.add(text)
        else:
            text_owner.setdefault(text, item)
        usable.append(item)
    usable = [item for item in usable if text_by_args[(item.fn, item.args)] not in conflicts]

    def checked_text(fn: str, args: tuple) -> str:
        text = text_by_args.get((fn, args))
        if text is None or text in conflicts:
            raise Unrepresentable(f"{fn} has no faithful wiki spelling")
        return text

    atoms = [atom_id for atom_id in atom_ids if _varying(atom_values[atom_id])]
    terms = _base_terms(usable, atoms, atom_values, budget)
    # Keep the search bounded: duplicate call sites with identical values add
    # nothing, and atom products only matter for a second term.
    seen_values: set[tuple] = set()
    unique_terms: list[tuple[tuple, Mapping[str, float]]] = []
    for name, values in terms:
        signature = (name, tuple(round(value, 9) for value in values.values()))
        if signature in seen_values:
            continue
        seen_values.add(signature)
        unique_terms.append((name, values))

    candidates: list[Candidate] = []
    indices = range(len(unique_terms))
    for size in range(1, min(budget.max_terms, len(unique_terms)) + 1):
        for combination in itertools.combinations(indices, size):
            names = [unique_terms[index][0] for index in combination]
            if len(names) > 1 and any(name[0] == "atom_round" for name in names):
                # A ceiled context input is only approved as a lone term
                # (``ceil(Talent Level)``).  Combining it with the raw level
                # would express a different engine formula that happens to
                # coincide on the discovery grid.
                continue
            values = [unique_terms[index][1] for index in combination]
            if len({name for name in names}) != len(names):
                continue
            for offset in (False, True):
                fit = _fit(
                    values,
                    context_ids,
                    targets,
                    offset,
                    budget.max_numerator,
                    budget.max_denominator,
                )
                if fit is None:
                    continue
                coefficients, intercept = fit
                nodes = [
                    _signed(coefficient, _base_term(name, usable, atom_labels))
                    for coefficient, name in zip(coefficients, names)
                ]
                node = _add(nodes, intercept)
                depth = _node_depth(node)
                if depth > budget.max_depth:
                    continue
                found_calls: set[tuple] = set()
                _calls_in(node, found_calls)
                if require_call and not found_calls:
                    continue
                if len(found_calls) > budget.max_calls:
                    continue
                try:
                    text = _render(node, checked_text)
                except Unrepresentable:
                    continue
                used = [item for item in usable if item.key in found_calls]
                used_atoms: list[str] = []
                for name in names:
                    if name[0] == "atom_round":
                        atom_id = name[1]
                        if atom_id in atom_labels and atom_id not in used_atoms:
                            used_atoms.append(atom_id)
                    elif name[0] in ("atom", "atom_call", "atom_atom"):
                        for part in name[1:]:
                            if part in atom_labels and part not in used_atoms:
                                used_atoms.append(part)
                weight = sum(abs(coefficient.numerator) for coefficient in coefficients)
                rank = (
                    len(used),
                    len(used_atoms),
                    size,
                    0 if offset else 1,
                    sum(1 for name in names if name[0] == "call" and name[2]),
                    weight,
                    depth,
                )
                candidates.append(
                    Candidate(
                        rank=rank,
                        text=text,
                        node=node,
                        calls=used,
                        atoms=used_atoms,
                        depth=depth,
                        intercept=intercept,
                        terms=size,
                    )
                )
    return candidates


def _unique(candidates: Sequence[Candidate]) -> tuple[Candidate | None, bool]:
    if not candidates:
        return None, False
    best_rank = min(candidate.rank for candidate in candidates)
    best = [candidate for candidate in candidates if candidate.rank == best_rank]
    distinct: dict[str, Candidate] = {}
    for candidate in best:
        distinct.setdefault(candidate.text, candidate)
    if len(distinct) > 1:
        return None, True
    return next(iter(distinct.values())), False


# ---------------------------------------------------------------------------
# External-input helpers


_FUNCTION_START = re.compile(
    r"^\s*(?:local\s+)?function\s+[A-Za-z_]\w*(?:[.:][A-Za-z_]\w*)*\s*\("
    r"|^\s*function\s*\("
    r"|=\s*function\s*\("
)


def _enclosing_function(lines: Sequence[str], line: int) -> str | None:
    """Return the Lua function body containing a 1-based call line.

    Covers ``function name(``, ``function Class:method(``,
    ``local function name(``, anonymous ``function(`` and ``name = function(``.
    Returns ``None`` when no enclosing function can be established; callers
    must treat that as unknown, not as safe.
    """
    index = line - 1
    if index < 0 or index >= len(lines):
        return None
    start: int | None = None
    for candidate in range(index, -1, -1):
        if _FUNCTION_START.search(source_module._strip_comments(lines[candidate])):
            start = candidate
            break
    if start is None:
        return None
    end = source_module._function_end(lines, start, len(lines))
    if end < index:
        # The nearest start belongs to a function that already ended; the call
        # is in a form this scanner does not understand.
        return None
    return "\n".join(lines[start : end + 1])


def _external_helper(
    call: CallSeries, root: Path | None
) -> tuple[str, str | None]:
    """Classify one call site as ``clean``, ``helper`` or ``unavailable``.

    The scan fails closed: a missing location, an unreadable file, or an
    undetermined enclosing function is ``unavailable``, never ``clean``.
    """
    if not call.source or not call.line or int(call.line) < 1:
        return "unavailable", "recorded call has no source location"
    path = source_module.source_path(call.source, source_module.source_root(root))
    if path is None:
        return "unavailable", f"cannot read {call.source}"
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return "unavailable", f"cannot read {call.source}"
    body = _enclosing_function(lines, int(call.line))
    if body is None:
        return (
            "unavailable",
            f"no enclosing function at {call.source}:{call.line}",
        )
    for helper in EXTERNAL_INPUT_HELPERS:
        if re.search(r"\b" + re.escape(helper) + r"\s*\(", body):
            return "helper", helper
    return "clean", None


def _helper_guard(
    calls: Sequence[CallSeries], root: Path | None
) -> tuple[str, str, str] | None:
    """Return ``(state, fn, detail)`` for the first call that is not clean."""
    for call in calls:
        state, detail = _external_helper(call, root)
        if state == "helper":
            return "helper", call.fn, str(detail)
        if state == "unavailable":
            return "unavailable", call.fn, str(detail)
    return None


def _has_attributed_call(slot: Mapping[str, Any]) -> bool:
    """Return whether the slot's own argument is backed by a recorded call.

    The row-level call list is shared by every format slot in the talent, so it
    cannot attribute a call to this argument.  Only the slot-level data decides:
    the correlated call (or an unsupported-transform call) and any candidate
    that reproduces this slot's argument.
    """
    if slot.get("call"):
        return True
    return bool(slot.get("transform_candidates"))


# ---------------------------------------------------------------------------
# Public entry point


def resolve(
    slot: Mapping[str, Any],
    row: Mapping[str, Any],
    contexts: Mapping[str, Mapping[str, Any]] | None,
    *,
    render_call: Callable[[str, tuple], str | None] | None = None,
    accept_call: Callable[[str, Sequence[Any]], bool] | None = None,
    source_root: Path | None = None,
    allow_no_call: bool = False,
) -> Resolution:
    """Fit and verify a bounded expression for one sampled numeric slot.

    ``allow_no_call`` lets a context-only fit become a verified resolution, but
    only when the slot itself has no attributed engine call (``call`` is absent
    and there is no candidate for its own argument) and every grid context has
    the argument values the fit reads.  Unrelated calls elsewhere in the
    talent/context do not block: they belong to other format slots.  The
    default keeps the older behaviour (report ``no_recorded_call``) so callers
    that only want call-backed expressions cannot emit arithmetic the wiki does
    not show.
    """
    arg_values = slot.get("arg_values") or {}
    if not contexts:
        return Resolution(False, REASON_UNVERIFIED, detail="no discovery contexts")
    # Fail closed on coverage: the fit must see every context the slot was
    # recorded in, and every one of those contexts must carry the data the fit
    # reads.  Intersecting the three maps would silently turn a subset fit into
    # a full-grid verification whenever a context lacks a key.
    grid_ids = [str(context_id) for context_id in (row.get("contexts") or [])]
    seen_grid = set(grid_ids)
    for context_id in arg_values:
        text_id = str(context_id)
        if text_id not in seen_grid:
            seen_grid.add(text_id)
            grid_ids.append(text_id)
    if not grid_ids:
        return Resolution(False, REASON_UNVERIFIED, detail="no discovery contexts")
    missing_args = [
        context_id
        for context_id in grid_ids
        if context_id not in contexts or context_id not in arg_values
    ]
    if missing_args:
        return Resolution(
            False,
            REASON_UNVERIFIED,
            detail=(
                "incomplete discovery grid: no argument value for "
                + ", ".join(missing_args[:3])
            ),
            checked=len(grid_ids) - len(missing_args),
        )
    calls_by_context = row.get("calls") or {}
    missing_calls = [
        context_id for context_id in grid_ids if context_id not in calls_by_context
    ]
    if missing_calls:
        return Resolution(
            False,
            REASON_UNVERIFIED,
            detail=(
                "incomplete call record for the slot's grid: no call entry for "
                + ", ".join(missing_calls[:3])
            ),
            checked=len(grid_ids) - len(missing_calls),
        )
    context_ids = grid_ids
    if len(context_ids) < 3:
        return Resolution(False, REASON_UNVERIFIED, detail="fewer than three recorded contexts")
    targets: dict[str, float] = {}
    for context_id in context_ids:
        value = _number(arg_values[context_id])
        if value is None:
            return Resolution(False, REASON_UNVERIFIED, detail="non-numeric argument")
        targets[context_id] = value

    series = call_series(row, context_ids, accept_call)
    attributed = _has_attributed_call(slot)
    recorded_calls = any(calls_by_context.get(context_id) for context_id in context_ids)
    if not series and recorded_calls and not attributed:
        # Calls were recorded in the contexts but none align to a stable site.
        # Without a slot-level call (or candidate) the slot still cannot be
        # proven call-free, so keep the older fail-closed reason.  A slot with
        # unrelated but aligned calls elsewhere is handled below.
        return Resolution(
            False,
            REASON_NO_CALL,
            detail="no recorded call in the slot's contexts",
            checked=len(context_ids),
        )

    atom_by_context = {
        context_id: _context_atoms(contexts[context_id]) for context_id in context_ids
    }
    atom_ids = sorted(set.intersection(*[set(item) for item in atom_by_context.values()]))
    atom_labels = {
        atom_id: atom_by_context[context_ids[0]][atom_id][0] for atom_id in atom_ids
    }
    atom_values = {
        atom_id: {
            context_id: atom_by_context[context_id][atom_id][1] for context_id in context_ids
        }
        for atom_id in atom_ids
    }

    def render(fn: str, args: tuple) -> str:
        if render_call is not None:
            text = render_call(fn, args)
            if text is None:
                raise Unrepresentable(f"{fn} has no wiki template")
            return text
        raise Unrepresentable("no call renderer")

    # Context inputs alone can reproduce the value; never credit a call in that
    # case, because the call is then not identifiable from the observed grid.
    context_only = _candidates(
        [],
        atom_ids,
        atom_labels,
        atom_values,
        context_ids,
        targets,
        Budget(
            include_atoms=True,
            products=False,
            atom_pairs=True,
            rounding=False,
            atom_ceiling=True,
        ),
        render,
        require_call=False,
    )
    context_chosen, _ = _unique(context_only)
    if context_chosen is not None and not attributed:
        if allow_no_call:
            return Resolution(
                True,
                None,
                expression=context_chosen.text,
                depth=context_chosen.depth,
                checked=len(context_ids),
                atoms=list(context_chosen.atoms),
                candidate=context_chosen.text,
            )
        return Resolution(
            False,
            REASON_NO_CALL,
            detail=f"context inputs alone verify: {context_chosen.text}",
            checked=len(context_ids),
            atoms=list(context_chosen.atoms),
            candidate=context_chosen.text,
        )

    if not series:
        if context_chosen is not None:
            # A context-only formula that happens to mimic the grid is not an
            # annotation for a slot whose own argument has a recorded call.
            return Resolution(
                False,
                REASON_UNVERIFIED,
                detail=(
                    "context inputs alone verify but the slot records engine calls: "
                    f"{context_chosen.text}"
                ),
                checked=len(context_ids),
                atoms=list(context_chosen.atoms),
                candidate=context_chosen.text,
            )
        return Resolution(
            False,
            REASON_UNVERIFIED if attributed else REASON_NO_CALL,
            detail=(
                "recorded calls do not align to one stable site"
                if attributed
                else "no recorded call in the slot's contexts"
            ),
            checked=len(context_ids),
        )

    bounded = _candidates(
        series,
        atom_ids,
        atom_labels,
        atom_values,
        context_ids,
        targets,
        Budget(),
        render,
        require_call=True,
    )
    chosen, ambiguous = _unique(bounded)
    if chosen is not None:
        guarded = _helper_guard(chosen.calls, source_root)
        if guarded is not None:
            state, fn, detail = guarded
            if state == "helper":
                reason = REASON_EXTERNAL_HELPER
                message = f"{fn} is scaled by {detail}, whose input is not recorded"
            else:
                reason = REASON_SOURCE_UNAVAILABLE
                message = f"{fn}: {detail}"
            return Resolution(
                False,
                reason,
                detail=message,
                checked=len(context_ids),
                calls=[
                    {"fn": item.fn, "args": list(item.args)} for item in chosen.calls
                ],
                atoms=list(chosen.atoms),
                candidate=chosen.text,
            )
        return Resolution(
            True,
            None,
            expression=chosen.text,
            depth=chosen.depth,
            checked=len(context_ids),
            calls=[
                {
                    "fn": item.fn,
                    "args": list(item.args),
                    "source": item.source,
                    "line": item.line,
                }
                for item in chosen.calls
            ],
            atoms=list(chosen.atoms),
            candidate=chosen.text,
        )

    if not ambiguous:
        # A wider linear fit can show that the value is reproducible with a
        # third term, i.e. outside the approved budget.  It never emits.
        wide = _candidates(
            series,
            atom_ids,
            atom_labels,
            atom_values,
            context_ids,
            targets,
            Budget(
                max_terms=WIDE_MAX_TERMS,
                include_atoms=True,
                max_numerator=WIDE_MAX_NUMERATOR,
                max_denominator=WIDE_MAX_DENOMINATOR,
                max_depth=WIDE_MAX_DEPTH,
                max_calls=WIDE_MAX_TERMS,
                products=False,
                atom_pairs=False,
                rounding=False,
            ),
            render,
            require_call=True,
        )
        wide_chosen, _ = _unique(wide)
        if wide_chosen is not None:
            return Resolution(
                False,
                REASON_OUT_OF_BUDGET,
                detail=(
                    f"wider fit verifies ({wide_chosen.text}) at depth "
                    f"{wide_chosen.depth} with {wide_chosen.terms} terms"
                ),
                depth=wide_chosen.depth,
                checked=len(context_ids),
                calls=[
                    {"fn": item.fn, "args": list(item.args)}
                    for item in wide_chosen.calls
                ],
                atoms=list(wide_chosen.atoms),
                candidate=wide_chosen.text,
            )

    if context_chosen is not None and not ambiguous:
        return Resolution(
            False,
            REASON_UNVERIFIED,
            detail=(
                "context inputs alone verify but the slot records engine calls: "
                f"{context_chosen.text}"
            ),
            checked=len(context_ids),
            atoms=list(context_chosen.atoms),
            candidate=context_chosen.text,
        )
    detail = "ambiguous bounded expression" if ambiguous else "no bounded expression verified"
    return Resolution(
        False,
        REASON_UNVERIFIED,
        detail=detail,
        checked=len(context_ids),
        candidate=ambiguous and bounded[0].text or None,
    )
