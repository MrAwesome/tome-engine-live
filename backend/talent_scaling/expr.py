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

Four further closed shapes are accepted when the source form cannot be
recovered from a single call:

- a product of two calls recorded at *the same source line* (``100 *
  combatTalentWeaponDamage * combatTalentLimit``); a pure unit factor folds into
  a documented percentage template only, and the fold is checked against the
  exact coefficient the grid fitted;
- a free-text ``x`` for ``combatScale``/``combatLimit``, built from one context
  atom or an atom times either a small rational or one *referenced displayed
  slot* (``Talent Level``, ``Talent Level * 2``, ``Talent Level * Range``); the
  recorded x argument is verified in every context and the referenced slot must
  be registered as a named symbol;
- a ``combatTalentScale`` whose low/high parameters are themselves
  ``combatStatScale`` calls (``T_PRECISE_STRIKES:2``), parameterized from the
  recorded stat rather than baked from the grid;
- a sum with a cross-talent input kept as a named symbol (``Resilience`` =
  ``floor(combatTalentLimit(T_RESILIENCE, 6, 2, 5))``), whose value comes from
  the recorded call in every context rather than a baked ``-1``.

Context-only slots may also be a bounded *math* shape over one context input
(``min(10, floor(2 * Talent Level + 5))``, ``floor(2.2 * √(Talent Level) + 3)``).
That grammar is still closed: one atom, an optional ``floor``/``ceil``/``√``
step, a small rational scale and offset, and an optional one-sided or two-sided
integer clamp.  A clamp is only written when the unclamped body actually crosses
it in a recorded context; a bound the data never reaches is not an annotation,
just a guess.  The same exactness rule applies: no tolerance, no fit that only
works on a subset.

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

# Engine helpers that wrap a recorded result in a character input which is not
# part of the discovery grid.  ``getHateMultiplier`` reads the cursed hate pool
# (``cursed/cursed.lua:193``) and ``getExtensionModifier`` reads paradox
# (``chronomancy/chronomancer.lua:188``).  Both are expanded below when their
# input can be named faithfully; an unknown helper, a missing context input, or
# an unrecorded arbitrary input still fails closed.
EXTERNAL_INPUT_HELPERS = ("getHateMultiplier", "getExtensionModifier")

# The wiki exposes the paradox modifier as the ``PM`` symbol.  The engine reads
# the current paradox through ``getParadoxModifier``
# (``chronomancy/chronomancer.lua:154``): ``sqrt(paradox / 300)`` at or above
# the 300 optimum, ``paradox / 300`` below it, bounded to 0.5..1.5.  The
# divisor is the literal optimum, not ``max_paradox``; the recorded
# ``max_paradox`` is still required so a context that lacks the resource pair
# fails closed instead of silently assuming a paradox value.
PARADOX_OPTIMUM = 300.0
PARADOX_MODIFIER_MIN = 0.5
PARADOX_MODIFIER_MAX = 1.5

# ``getExtensionModifier`` multiplies by ``Extension``, which is 1 when the
# Extension talent is not active.  No discovery context activates it, so the
# formula keeps the symbol and verifies it at 1; a context that records any
# other value fails closed.
EXTENSION_INACTIVE = 1.0

# Context atoms supplied only to helper expansions.  They are deliberately
# hidden from the generic fit: adding a new atom to that search could change a
# slot that did not use a helper.
HELPER_ATOM_IDS = frozenset({"paradox_modifier", "extension_modifier"})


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


def paradox_modifier(context: Mapping[str, Any]) -> float | None:
    """Return ``getParadoxModifier`` for a context, or ``None`` when unrecorded.

    Source: ``game/modules/tome/data/talents/chronomancy/chronomancer.lua:154``.
    Both ``paradox`` and ``max_paradox`` must be present: a context missing the
    resource pair fails closed rather than assuming a paradox value.
    """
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
    modifier = paradox_modifier(context)
    if modifier is not None:
        atoms["paradox_modifier"] = ("PM", modifier)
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
    if kind in ("add", "mul", "min", "max"):
        return 1 + max((_node_depth(child) for child in node[1]), default=0)
    if kind == "div":
        return 1 + max(_node_depth(node[1]), _node_depth(node[2]))
    if kind == "neg":
        # Subtraction is part of the additive level, not a nested operator.
        return _node_depth(node[1])
    if kind in ("floor", "ceil", "sqrt"):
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
    if kind == "call_call":
        first, second = term[1], term[2]
        return (
            "mul",
            [
                _call_node(series[first], None),
                _call_node(series[second], None),
            ],
        )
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
    if kind == "sqrt":
        return f"√({_render(node[1], call_text)})"
    if kind in ("min", "max"):
        arguments = ", ".join(_render(child, call_text) for child in node[1])
        return f"{kind}({arguments})"
    if kind == "div":
        return f"{_render(node[1], call_text)} / {_render(node[2], call_text)}"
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


# Atoms that multiply a recorded call in the fitted shapes.  Levels and mastery
# stay additive/intercept inputs; a product with them is either unidentifiable
# (frozen) or a known display helper.  Max Life is a genuine multiplier: Bone
# Armour and Mitosis scale a limit by ``self.max_life``.  A grid where max life
# is constant cannot tell that product from a baked coefficient, so the ranking
# below prefers the named atom over the equivalent literal.  An unproven
# constant-grid product must still fail closed: only the source-audited slots
# below may emit ``Max Life`` when the discovery grid holds it fixed.  The final
# three legacy rows were found by the 2026-12-26 audit to be coincidental
# constant-grid fits too, but are kept unchanged to avoid changing unrelated
# 1.7.6 output; they remain candidates for a separate source review.
CONSTANT_GRID_MAX_LIFE_SLOTS = frozenset(
    {
        # Source-backed ``self.max_life`` uses:
        # undeads/skeleton.lua:45,83; psionic/charged-mastery.lua:138;
        # misc/races.lua:467; techniques/weaponshield.lua:322;
        # gifts/ooze.lua:34; cursed/cursed-form.lua:35.
        "T_BONE_ARMOUR:0",
        "T_HEARTSTART:0",
        "T_HORROR_SHELL:0",
        "T_LAST_STAND:1",
        "T_LAST_STAND:2",
        "T_MITOSIS:0",
        "T_SKELETON_REASSEMBLE:0",
        "T_UNNATURAL_BODY:1",
        # Legacy coincidental fits preserved by this task's scope:
        "T_KINETIC_LEECH:2",
        "T_OOZEWALK:1",
        "T_PLASMA_BOLT:4",
    }
)
MULTIPLIER_ATOMS = (
    frozenset(STAT_LABELS)
    | frozenset(POWER_LABELS)
    | {"player_level", "max_life"}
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
        # A getter may multiply two calls recorded at the same source line
        # (Wave of Power's ``combatTalentWeaponDamage * combatTalentLimit``).
        # Pairing only same-site calls avoids crediting a product of two calls
        # that never appear in one expression; the arithmetic can coincide.
        for first, second in itertools.combinations(range(len(series)), 2):
            left, right = series[first], series[second]
            if left.source != right.source or left.line != right.line:
                continue
            values = {
                context_id: left.values[context_id] * right.values[context_id]
                for context_id in left.values
            }
            if not _varying(values):
                continue
            terms.append((("call_call", first, second), values))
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
    if node[0] == "div":
        _calls_in(node[1], found)
        _calls_in(node[2], found)
        return
    for child in node[1] if node[0] in ("add", "mul", "min", "max") else ():
        _calls_in(child, found)
    if node[0] in ("floor", "ceil", "sqrt", "neg"):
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


# A product of calls can be written in the wiki's display units when a pure
# unit factor sits outside it.  ``combatTalentWeaponDamage`` is documented as
# taking percentage parameters (``{{ctwd|100|170}}`` for engine ``1, 1.7`` and
# ``{{ctwd|100|170%}}`` on the Shield Pummel page), so the 100 that turns the
# weapon-damage fraction into the displayed percentage folds into that call and
# nowhere else.  Every other template keeps the factor visible: ``ctl``'s
# parameters are raw fractions despite also being a "limit".
PRODUCT_UNIT_FACTORS = frozenset({Fraction(10), Fraction(100), Fraction(1000)})
PERCENT_CALL_FNS = frozenset({"combatTalentWeaponDamage"})


def _folded_product_text(
    node: Node,
    names: Sequence[tuple],
    render_folded_call: Callable[[str, tuple, Fraction], str | None] | None,
    checked_text: Callable[[str, tuple], str],
) -> str | None:
    """Write ``factor * call * call`` with the factor folded into ``ctwd``.

    Only a one- or two-call product from a ``call_call`` term is eligible, the
    factor must be an exact unit factor the grid fitted, and exactly one call
    must be a documented percentage template.  The numeric node is unchanged,
    so full-grid verification still evaluates the fitted coefficient; this
    helper only decides the spelling.
    """
    if render_folded_call is None:
        return None
    if not any(name[0] == "call_call" for name in names):
        return None
    if node[0] != "mul":
        return None
    factors = list(node[1])
    numbers = [item for item in factors if item[0] == "num"]
    calls = [item for item in factors if item[0] == "call"]
    if len(numbers) != 1 or len(calls) != 2:
        return None
    coefficient = numbers[0][1]
    if coefficient not in PRODUCT_UNIT_FACTORS:
        return None
    percent = [item for item in calls if item[2] in PERCENT_CALL_FNS]
    if len(percent) != 1:
        # Folding into one of two percentage calls, or into none, would be a
        # spelling choice the grid cannot justify.
        return None
    folded = render_folded_call(percent[0][2], percent[0][3], coefficient)
    if folded is None:
        return None
    others = [item for item in calls if item is not percent[0]]
    pieces = [folded] + [checked_text(item[2], item[3]) for item in others]
    return " * ".join(pieces)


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
    render_folded_call: Callable[[str, tuple, Fraction], str | None] | None = None,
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
                folded = None
                try:
                    folded = _folded_product_text(
                        node, names, render_folded_call, checked_text
                    )
                except Unrepresentable:
                    folded = None
                if folded is not None:
                    text = folded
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
                # A constant max-life grid cannot distinguish ``Max Life * c``
                # from the same product's baked coefficient.  The named atom is
                # the honest spelling (Bone Armour, Mitosis), so prefer it before
                # the atom-count tie-break.
                max_life_product = 0 if any(
                    name[0] == "atom_call" and name[1] == "max_life"
                    for name in names
                ) else 1
                rank = (
                    len(used),
                    max_life_product,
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
# Bounded math shapes for context-only slots
#
# Some sampled slots are not expressions over a recorded call at all: the whole
# value is a short arithmetic function of one context input (talent level,
# mostly), for example ``min(10, floor(5 + 2 * Talent Level))`` or
# ``floor(2.2 * √(Talent Level) + 3)``.  The accepted family is deliberately
# closed.  One atom, at most one of ``floor(atom)`` / ``√(atom)`` as the base,
# an exact rational scale and offset, at most one outer ``floor``/``ceil``, and
# an optional one-sided or two-sided numeric clamp.  Nothing nests further.
#
# Two rules keep this honest:
#
# - a clamp bound is written only when the unclamped body actually crosses it
#   in a recorded context, so a level cap the grid never reaches is not baked
#   into the annotation;
# - every candidate is re-evaluated with the exact float semantics of the text
#   and must equal the recorded value in *every* context, not within a
#   tolerance.
#
# The fit is still a measurement: the same formula family could reproduce a
# different engine function on the grid (``Talent Level / 2`` and ``0.55 *
# Talent Level`` are indistinguishable for whole/half levels).  Ties are broken
# by the simplest exact rational and anything still ambiguous is not emitted.

MATH_MAX_DEPTH = 4
MATH_MAX_DENOMINATOR = 64
MATH_RATIONAL_TRIES = 24

# Rounding a context input is only approved for the effective talent level: the
# verified grammar already accepts ``ceil(Talent Level)`` for Blended Threads /
# Dimensional Shift, while ``ceil(Talent Mastery)`` merely coincides with a
# grid.  The math family keeps that rule: only this atom may be floored, ceiled
# or square-rooted; every other atom may only appear in an affine shape.
MATH_TRANSFORM_ATOMS = frozenset({"talent_level"})


def _math_value(node: Node, values: Mapping[str, float]) -> float:
    """Evaluate one bounded math node with the semantics of its wiki text."""
    kind = node[0]
    if kind == "num":
        return float(node[1])
    if kind == "atom":
        return float(values[node[1]])
    if kind == "neg":
        return -_math_value(node[1], values)
    if kind == "floor":
        return float(math.floor(_math_value(node[1], values)))
    if kind == "ceil":
        return float(math.ceil(_math_value(node[1], values)))
    if kind == "sqrt":
        inner = _math_value(node[1], values)
        if not math.isfinite(inner) or inner < 0:
            raise Unrepresentable("sqrt of a negative or non-finite value")
        return math.sqrt(inner)
    if kind in ("add", "mul", "min", "max"):
        arguments = [_math_value(child, values) for child in node[1]]
        if kind == "add":
            return sum(arguments)
        if kind == "mul":
            result = 1.0
            for argument in arguments:
                result *= argument
            return result
        if kind == "min":
            return min(arguments)
        return max(arguments)
    if kind == "div":
        right = _math_value(node[2], values)
        if right == 0:
            raise Unrepresentable("division by zero")
        return _math_value(node[1], values) / right
    raise Unrepresentable(f"unknown math node {kind}")


def _math_scaled(coefficient: Fraction, base: Node) -> Node:
    """Write ``coefficient * base`` with exact, house-style arithmetic."""
    if coefficient == 1:
        return base
    if coefficient == -1:
        return ("neg", base)
    magnitude = abs(coefficient)
    if magnitude.numerator == 1 and magnitude.denominator != 1:
        node: Node = ("div", base, ("num", Fraction(magnitude.denominator)))
    else:
        node = ("mul", [("num", magnitude), base])
    return ("neg", node) if coefficient < 0 else node


def _math_affine(coefficient: Fraction, base: Node, offset: Fraction) -> Node:
    if offset == 0:
        return _math_scaled(coefficient, base)
    if coefficient < 0 and offset > 0:
        # ``7 - floor(Talent Level)`` reads better than ``-floor(...) + 7``.
        return ("add", [("num", offset), ("neg", _math_scaled(-coefficient, base))])
    scaled = _math_scaled(coefficient, base)
    constant: Node = (
        ("num", offset) if offset > 0 else ("neg", ("num", -offset))
    )
    return ("add", [scaled, constant])


_TALENT_LEVEL: Node = ("atom", "talent_level", "Talent Level")

# Slots whose full getter expression has been read from the engine source and
# can be written literally.  The bounded fit below deliberately prefers the
# *simplest* shape that reproduces the discovery grid, which is not good enough
# here: ``floor(20 * √(Talent Level) + 5)`` equals the capped source only while
# the cap is unreached, and ``floor(Talent Level / 2)`` equals
# ``floor(0.55 * Talent Level)`` only on whole/half levels.  The wiki formula is
# read at any talent level, so a known source keeps its cap and constant even
# when the grid cannot show that they matter.  These nodes are still verified
# against every recorded context before emission; a mismatch fails closed.
SOURCE_FAITHFUL_FORMS: dict[str, tuple[str, Node]] = {
    "T_BECKON:1": (
        "cursed/endless-hunt.lua:184",
        (
            "min",
            [
                ("num", Fraction(55)),
                ("floor", _math_affine(Fraction(20), ("sqrt", _TALENT_LEVEL), Fraction(5))),
            ],
        ),
    ),
    "T_DOOMED_FOR_ETERNITY:0": (
        "undeads/lich.lua:324",
        (
            "min",
            [
                ("num", Fraction(4)),
                (
                    "max",
                    [
                        ("num", Fraction(1)),
                        ("floor", _math_scaled(Fraction(11, 20), _TALENT_LEVEL)),
                    ],
                ),
            ],
        ),
    ),
    "T_DREAMFORGE:0": (
        "psionic/dream-forge.lua:226",
        # Source: ``min(5, 1 + ceil(TL / 3))``.  Keep the constant outside the
        # ceil, as written, instead of folding it into the affine body.
        (
            "min",
            [
                ("num", Fraction(5)),
                (
                    "add",
                    [
                        ("num", Fraction(1)),
                        ("ceil", ("div", _TALENT_LEVEL, ("num", Fraction(3)))),
                    ],
                ),
            ],
        ),
    ),
    "T_GESTURE_OF_POWER:0": (
        "cursed/gestures.lua:240",
        ("floor", ("min", [("num", Fraction(20)), _math_scaled(Fraction(2), _TALENT_LEVEL)])),
    ),
    "T_GESTURE_OF_POWER:1": (
        "cursed/gestures.lua:245",
        (
            "floor",
            ("min", [("num", Fraction(14)), _math_scaled(Fraction(6, 5), _TALENT_LEVEL)]),
        ),
    ),
    "T_PANIC:1": (
        "cursed/fears.lua:269",
        (
            "add",
            [
                ("num", Fraction(3)),
                ("floor", _math_scaled(Fraction(11, 5), ("sqrt", _TALENT_LEVEL))),
            ],
        ),
    ),
    "T_WORM_WALK:0": (
        "corruptions/rot.lua:236",
        (
            "max",
            [
                ("num", Fraction(0)),
                ("add", [("num", Fraction(7)), ("neg", ("floor", _TALENT_LEVEL))]),
            ],
        ),
    ),
}


# The literal registry may nest one level deeper than the bounded fit (Beckon's
# ``min(55, floor(20 * √(Talent Level) + 5))`` is depth 5, one above
# ``MATH_MAX_DEPTH``), but it is still closed.  A registered form deeper than
# this is rejected before emission, so a future entry cannot smuggle in an
# arbitrarily deep expression tree just by being called "source".
SOURCE_MAX_DEPTH = 6


def _math_atoms(node: Node) -> list[str]:
    """Return the sorted context atoms a math node reads."""
    kind = node[0]
    if kind == "atom":
        return [node[1]]
    if kind in ("num", "call"):
        return []
    if kind in ("neg", "floor", "ceil", "sqrt"):
        return _math_atoms(node[1])
    if kind == "div":
        return sorted(set(_math_atoms(node[1])) | set(_math_atoms(node[2])))
    if kind in ("add", "mul", "min", "max"):
        found: set[str] = set()
        for child in node[1]:
            found.update(_math_atoms(child))
        return sorted(found)
    raise Unrepresentable(f"unknown math node {kind}")


def _source_faithful_resolution(
    slot: Mapping[str, Any],
    contexts: Mapping[str, Mapping[str, Any]],
    context_ids: Sequence[str],
    targets: Mapping[str, float],
) -> Resolution | None:
    """Verify and return a known source formula, or ``None`` when none applies.

    A known formula that does not reproduce every recorded value still wins the
    slot: the caller receives an unverified resolution with the source location
    in the detail, so the simplified fit is never emitted instead.
    """
    entry = SOURCE_FAITHFUL_FORMS.get(str(slot.get("slot_id") or ""))
    if entry is None:
        return None
    source, node = entry
    depth = _node_depth(node)
    if depth > SOURCE_MAX_DEPTH:
        return Resolution(
            False,
            REASON_UNVERIFIED,
            detail=(
                f"source formula {source} has depth {depth}, above the "
                f"source-faithful limit {SOURCE_MAX_DEPTH}"
            ),
        )
    atoms = _math_atoms(node)
    try:
        text = _render(node, lambda _fn, _args: "")
    except Unrepresentable as exc:
        return Resolution(
            False,
            REASON_UNVERIFIED,
            detail=f"source formula {source} cannot be written: {exc}",
            checked=0,
        )
    for context_id in context_ids:
        atoms_by_id = _context_atoms(contexts[context_id])
        missing = [atom_id for atom_id in atoms if atom_id not in atoms_by_id]
        if missing:
            return Resolution(
                False,
                REASON_UNVERIFIED,
                detail=(
                    f"source formula {source} needs {', '.join(missing)} "
                    f"in context {context_id}"
                ),
                candidate=text,
            )
        values = {atom_id: atoms_by_id[atom_id][1] for atom_id in atoms}
        try:
            actual = _math_value(node, values)
        except Unrepresentable as exc:
            return Resolution(
                False,
                REASON_UNVERIFIED,
                detail=f"source formula {source} cannot be evaluated: {exc}",
                candidate=text,
            )
        if actual != targets[context_id]:
            return Resolution(
                False,
                REASON_UNVERIFIED,
                detail=(
                    f"source formula {source} gives {actual:g} in context "
                    f"{context_id}, recorded {targets[context_id]:g}"
                ),
                candidate=text,
                checked=len(context_ids),
            )
    return Resolution(
        True,
        None,
        expression=text,
        depth=depth,
        checked=len(context_ids),
        atoms=atoms,
        candidate=text,
    )


# ---------------------------------------------------------------------------
# Call-backed source forms
#
# A few getters are short enough to transcribe literally but cannot be recovered
# uniquely from the grid:
#
# * ``T_LIVING_LIGHTNING:4`` is ``util.bound(50 + c/10, 50, 160)``.  The upper
#   bound is reached in the stress-power context, the lower one is not; the
#   generic clamp rule correctly refuses to write an unobserved bound, but the
#   source does have one.
# * ``T_LIVING_MUCUS:2`` is ``floor(max(1, c))`` and ``T_MITOSIS:2`` is
#   ``max(1, floor(c))``.  Both spellings reproduce the grid, so only the source
#   decides which wrapper sits inside the other.
#
# Each entry is a cited source location, the engine call it wraps, and a builder
# that receives that call's node.  The formula is still verified on every
# discovery context before emission; a missing call or any mismatch fails
# closed, and the slot never falls back to a simplified fit.
CALL_SOURCE_FORMS: dict[
    str, tuple[str, str, int, Callable[[Node], Node], str | None]
] = {
    "T_LIVING_LIGHTNING:4": (
        "spells/energy-alchemy.lua:151",
        "combatTalentSpellDamage",
        151,
        lambda call: (
            "min",
            [
                ("num", Fraction(160)),
                (
                    "max",
                    [
                        ("num", Fraction(50)),
                        ("add", [("num", Fraction(50)), ("div", call, ("num", Fraction(10)))]),
                    ],
                ),
            ],
        ),
        None,
    ),
    "T_LIVING_MUCUS:2": (
        "gifts/mucus.lua:185",
        "combatStatScale",
        185,
        lambda call: ("floor", ("max", [("num", Fraction(1)), call])),
        None,
    ),
    "T_MITOSIS:2": (
        "gifts/ooze.lua:36",
        "combatTalentLimit",
        36,
        lambda call: ("max", [("num", Fraction(1)), ("floor", call)]),
        None,
    ),
    "T_COMMAND_BREATHE:2": (
        "chronomancy/temporal-hounds.lua:401",
        "combatTalentSpellDamage",
        401,
        lambda call: (
            "add",
            [("num", Fraction(2)), ("ceil", ("div", call, ("num", Fraction(15))))],
        ),
        "PM",
    ),
    "T_VENOMOUS_STRIKE:3": (
        "cunning/poisons.lua:302,337",
        "combatTalentScale",
        302,
        lambda call: (
            "floor",
            ("mul", [("num", Fraction(3, 2)), ("floor", call)]),
        ),
        None,
    ),
}

CALL_SOURCE_MAX_DEPTH = 6


def _call_source_resolution(
    slot: Mapping[str, Any],
    series: Sequence[CallSeries],
    contexts: Mapping[str, Mapping[str, Any]],
    context_ids: Sequence[str],
    targets: Mapping[str, float],
    render_call: Callable[[str, tuple], str],
) -> Resolution | None:
    """Verify a cited call-backed source form, or fail closed.

    Returns ``None`` when the slot has no registered form or already carries a
    call of its own.  A registered slot whose call is missing, ambiguous or does
    not reproduce every recorded value returns an unverified resolution, so the
    caller can never substitute a different formula for the source one.
    """
    entry = CALL_SOURCE_FORMS.get(str(slot.get("slot_id") or ""))
    if entry is None or _has_attributed_call(slot):
        return None
    source, fn, line, build, label = entry
    matches = [item for item in series if item.fn == fn and item.line == line]
    if len(matches) != 1:
        return Resolution(
            False,
            REASON_UNVERIFIED,
            detail=(
                f"source formula {source} needs one recorded {fn} at line {line}"
            ),
        )
    call = matches[0]
    node = build(_call_node(call, None))
    depth = _node_depth(node)
    if depth > CALL_SOURCE_MAX_DEPTH:
        return Resolution(
            False,
            REASON_UNVERIFIED,
            detail=(
                f"source formula {source} has depth {depth}, above the "
                f"call-source limit {CALL_SOURCE_MAX_DEPTH}"
            ),
        )

    def entry_text(entry_fn: str, entry_args: tuple) -> str:
        text = render_call(entry_fn, entry_args)
        if text is None:
            raise Unrepresentable(f"{entry_fn} has no wiki template")
        if label and text.endswith("}}"):
            return text[:-2] + f"|{label}}}}}"
        return text

    try:
        text = _render(node, entry_text)
    except Unrepresentable as exc:
        return Resolution(
            False,
            REASON_UNVERIFIED,
            detail=f"source formula {source} cannot be written: {exc}",
        )
    for context_id in context_ids:
        atoms_by_id = _context_atoms(contexts[context_id])
        values = {atom_id: value for atom_id, (_label, value) in atoms_by_id.items()}
        call_values = {call.key: call.values[context_id]}
        try:
            actual = _helper_eval(node, values, call_values)
        except Unrepresentable as exc:
            return Resolution(
                False,
                REASON_UNVERIFIED,
                detail=f"source formula {source} cannot be evaluated: {exc}",
                candidate=text,
            )
        if not _association_close(targets[context_id], actual):
            return Resolution(
                False,
                REASON_UNVERIFIED,
                detail=(
                    f"source formula {source} gives {actual:g} in context "
                    f"{context_id}, recorded {targets[context_id]:g}"
                ),
                candidate=text,
                checked=len(context_ids),
            )
    return Resolution(
        True,
        None,
        expression=text,
        detail=source,
        depth=depth,
        checked=len(context_ids),
        calls=[
            {
                "fn": call.fn,
                "args": list(call.args),
                "source": call.source,
                "line": call.line,
            }
        ],
        candidate=text,
    )


def _math_constant(value: float | None) -> Fraction | None:
    """Return an exact small rational spelling for a clamp bound."""
    if value is None or not math.isfinite(value):
        return None
    fraction = Fraction(value).limit_denominator(MATH_MAX_DENOMINATOR)
    if float(fraction) != value:
        return None
    return fraction


def _math_rationals(
    low: float, high: float, max_denominator: int
) -> list[Fraction]:
    """Return a few simple exact rationals inside ``[low, high]``.

    Denominators ascend, so the first accepted candidate is the simplest one
    the interval allows.  Open boundaries are handled by verification: a
    boundary value that does not reproduce the grid is simply skipped.
    """
    if not (math.isfinite(low) and math.isfinite(high)) or low > high:
        return []
    low -= 1e-9
    high += 1e-9
    found: list[Fraction] = []
    for denominator in range(1, max_denominator + 1):
        lowest = math.ceil(low * denominator)
        highest = math.floor(high * denominator)
        if lowest > highest:
            continue
        # Prefer small absolute numerators (an offset of 0/1/2 before 3.5) and
        # still try every simple value a loose interval allows, so a candidate
        # like ``2 * level + 5`` is not skipped in favour of ``+ 5.5``.
        for numerator in sorted(
            range(lowest, highest + 1), key=lambda value: (abs(value), value)
        ):
            candidate = Fraction(numerator, denominator)
            if candidate not in found:
                found.append(candidate)
            if len(found) >= MATH_RATIONAL_TRIES:
                return found
    return found


def _math_bases(
    atom_id: str, label: str, values: Mapping[str, float]
) -> list[tuple[int, Mapping[str, float], Node]]:
    """Return the approved base steps for one atom, simplest first."""
    bases: list[tuple[int, Mapping[str, float], Node]] = [
        (0, values, ("atom", atom_id, label))
    ]
    floored = {
        context_id: float(math.floor(value)) for context_id, value in values.items()
    }
    if any(not _close(floored[key], values[key]) for key in values):
        bases.append((1, floored, ("floor", ("atom", atom_id, label))))
    if all(math.isfinite(value) and value >= 0 for value in values.values()):
        rooted = {
            context_id: math.sqrt(value) for context_id, value in values.items()
        }
        if any(not _close(rooted[key], values[key]) for key in values):
            bases.append((2, rooted, ("sqrt", ("atom", atom_id, label))))
    return bases


def _math_bounds(
    targets: Mapping[str, float],
    rounding: str | None,
    upper: float | None,
    lower: float | None,
) -> dict[str, tuple[float, float]]:
    """Return the interval the unclamped body must occupy in each context."""
    bounds: dict[str, tuple[float, float]] = {}
    for context_id, target in targets.items():
        if rounding is None:
            if upper is not None and target >= upper:
                bounds[context_id] = (upper, math.inf)
            elif lower is not None and target <= lower:
                bounds[context_id] = (-math.inf, lower)
            else:
                bounds[context_id] = (target, target)
        elif rounding == "floor":
            if upper is not None and target >= upper:
                bounds[context_id] = (upper, math.inf)
            elif lower is not None and target <= lower:
                bounds[context_id] = (-math.inf, target + 1.0)
            else:
                bounds[context_id] = (target, target + 1.0)
        else:  # ceil
            if upper is not None and target >= upper:
                bounds[context_id] = (upper - 1.0, math.inf)
            elif lower is not None and target <= lower:
                bounds[context_id] = (-math.inf, target)
            else:
                bounds[context_id] = (target - 1.0, target)
    return bounds


def _math_scale_interval(
    bases: Mapping[str, float], bounds: Mapping[str, tuple[float, float]]
) -> tuple[float, float]:
    """Eliminate the offset to get the feasible scale interval."""
    low, high = -math.inf, math.inf
    ids = list(bounds)
    for first in range(len(ids)):
        for second in range(first + 1, len(ids)):
            left_id, right_id = ids[first], ids[second]
            left_low, left_high = bounds[left_id]
            right_low, right_high = bounds[right_id]
            delta = bases[left_id] - bases[right_id]
            if delta == 0:
                if left_low > right_high + 1e-9:
                    return 1.0, -1.0
                continue
            candidate_low = left_low - right_high
            candidate_high = left_high - right_low
            if delta > 0:
                pair_low, pair_high = candidate_low / delta, candidate_high / delta
            else:
                pair_low, pair_high = candidate_high / delta, candidate_low / delta
            low = max(low, pair_low)
            high = min(high, pair_high)
            if low > high + 1e-9:
                return 1.0, -1.0
    return low, high


def _math_weight(value: Fraction) -> int:
    """Length of the simplest exact spelling of a coefficient."""
    magnitude = abs(value)
    try:
        return len(_decimal_text(magnitude))
    except Unrepresentable:
        return len(f"{magnitude.numerator}/{magnitude.denominator}")


def _math_fits(
    context_ids: Sequence[str],
    bases: Mapping[str, float],
    raw_values: Mapping[str, float],
    targets: Mapping[str, float],
    base_node: Node,
    atom_id: str,
    rounding: str | None,
    upper: float | None,
    lower: float | None,
    max_depth: int,
    base_order: int = 0,
) -> list[Candidate]:
    bounds = _math_bounds(targets, rounding, upper, lower)
    scale_low, scale_high = _math_scale_interval(bases, bounds)
    if not (math.isfinite(scale_low) and math.isfinite(scale_high)):
        return []
    upper_constant = _math_constant(upper)
    lower_constant = _math_constant(lower)
    if (upper is not None and upper_constant is None) or (
        lower is not None and lower_constant is None
    ):
        return []
    candidates: list[Candidate] = []
    for scale in _math_rationals(scale_low, scale_high, MAX_COEFF_DENOMINATOR):
        offset_low, offset_high = -math.inf, math.inf
        for context_id in context_ids:
            body_low, body_high = bounds[context_id]
            offset_low = max(offset_low, body_low - float(scale) * bases[context_id])
            offset_high = min(offset_high, body_high - float(scale) * bases[context_id])
        if offset_low > offset_high + 1e-9:
            continue
        for offset in _math_rationals(offset_low, offset_high, MAX_COEFF_DENOMINATOR):
            body = _math_affine(scale, base_node, offset)
            if rounding is not None:
                body = (rounding, body)
            node = body
            if upper is not None and lower is not None:
                node = (
                    "min",
                    [("num", upper_constant), ("max", [("num", lower_constant), body])],
                )
            elif upper is not None:
                node = ("min", [("num", upper_constant), body])
            elif lower is not None:
                node = ("max", [("num", lower_constant), body])
            depth = _node_depth(node)
            if depth > max_depth:
                continue
            if not _math_verifies(
                context_ids, raw_values, targets, body, node, upper, lower, atom_id
            ):
                continue
            try:
                text = _render(node, lambda _fn, _args: "")
            except Unrepresentable:
                continue
            candidates.append(
                Candidate(
                    rank=(
                        0 if rounding is not None or base_order else 1,
                        base_order,
                        _math_weight(scale) + _math_weight(offset),
                        scale.denominator + offset.denominator,
                        abs(scale.numerator) + abs(offset.numerator),
                        {"floor": 0, "ceil": 1}.get(rounding or "", 2),
                        (1 if upper is not None else 0)
                        + (1 if lower is not None else 0),
                        depth,
                    ),
                    text=text,
                    node=node,
                    calls=[],
                    atoms=[atom_id],
                    depth=depth,
                    intercept=offset,
                    terms=1,
                )
            )
            # The first accepted offset for this scale is the simplest one the
            # interval allows; a looser offset is not a better annotation.
            break
    return candidates


def _math_verifies(
    context_ids: Sequence[str],
    raw_values: Mapping[str, float],
    targets: Mapping[str, float],
    body: Node,
    node: Node,
    upper: float | None,
    lower: float | None,
    atom_id: str,
) -> bool:
    """Exact per-context check, including evidence for every written clamp."""
    over_upper = False
    under_lower = False
    for context_id in context_ids:
        values = {atom_id: raw_values[context_id]}
        try:
            raw = _math_value(body, values)
            actual = _math_value(node, values)
        except Unrepresentable:
            return False
        if actual != targets[context_id]:
            return False
        if upper is not None and raw > upper:
            over_upper = True
        if lower is not None and raw < lower:
            under_lower = True
    if upper is not None and not over_upper:
        # The clamp never changes a recorded value; writing it would be a guess
        # about characters outside the grid, not a measurement.
        return False
    if lower is not None and not under_lower:
        return False
    return True


def _math_candidates(
    atom_ids: Sequence[str],
    atom_labels: Mapping[str, str],
    atom_values: Mapping[str, Mapping[str, float]],
    context_ids: Sequence[str],
    targets: Mapping[str, float],
    max_depth: int = MATH_MAX_DEPTH,
) -> list[Candidate]:
    """Enumerate the closed math-shape family for context-only slots."""
    upper = max(targets.values())
    lower = min(targets.values())
    candidates: list[Candidate] = []
    for atom_id in atom_ids:
        values = atom_values[atom_id]
        if not all(math.isfinite(value) for value in values.values()):
            continue
        transformable = atom_id in MATH_TRANSFORM_ATOMS
        bases = (
            _math_bases(atom_id, atom_labels[atom_id], values)
            if transformable
            else [(0, values, ("atom", atom_id, atom_labels[atom_id]))]
        )
        for _base_order, base_values, base_node in bases:
            for rounding in (None, "floor", "ceil") if transformable else (None,):
                for clamp in ("none", "upper", "lower", "both"):
                    chosen_upper = upper if clamp in ("upper", "both") else None
                    chosen_lower = lower if clamp in ("lower", "both") else None
                    candidates.extend(
                        _math_fits(
                            context_ids,
                            base_values,
                            values,
                            targets,
                            base_node,
                            atom_id,
                            rounding,
                            chosen_upper,
                            chosen_lower,
                            max_depth,
                            _base_order,
                        )
                    )
    return candidates


def _call_explains(
    series: Sequence[CallSeries],
    context_ids: Sequence[str],
    targets: Mapping[str, float],
) -> bool:
    """True when a recorded call plus rounding/clamp already explains the grid.

    A context-only formula is not an annotation when the slot's value is just a
    recorded call rounded and bounded to the observed range (``max(1,
    floor(c6))``).  That is a call-backed explanation, so the math family must
    fail closed instead of claiming the value from talent level alone.
    """
    if not series:
        return False
    lower, upper = min(targets.values()), max(targets.values())
    for item in series:
        if any(
            not math.isfinite(item.values[context_id]) for context_id in context_ids
        ):
            continue
        for name, rounding in (
            ("identity", lambda value: value),
            ("floor", math.floor),
            ("ceil", math.ceil),
            ("round", lambda value: math.floor(value + 0.5)),
        ):
            for mode in ("none", "lower", "upper", "both"):
                matched = True
                for context_id in context_ids:
                    value = float(rounding(item.values[context_id]))
                    if mode in ("lower", "both"):
                        value = max(lower, value)
                    if mode in ("upper", "both"):
                        value = min(upper, value)
                    if not _close(value, targets[context_id]):
                        matched = False
                        break
                if matched:
                    return True
    return False


# ---------------------------------------------------------------------------
# Extended call-backed shapes
#
# The bounded search above stops at two terms, plain affine coefficients and a
# single ``floor``/``ceil`` around one call.  Four verified getters need a little
# more: three additive terms (Bone Armour), ``Max Life`` as a multiplier
# (Bone Armour, Mitosis), division inside a rounding step (Command Breathe) and
# a rounded call inside another rounding step (Venomous Strike).
#
# The extended search is deliberately closed and only runs after the bounded
# search found nothing:
#
# * at most three terms, each a call, a rounded call, a divided call, a context
#   atom or an atom * call product;
# * at most one outer ``floor``/``ceil`` and one optional clamp;
# * a clamp is written only when the unclamped body actually crosses it in a
#   recorded context;
# * a candidate is emitted only if it uses one of the new shapes.  Widening the
#   budget must not turn an unrelated slot into a plausible-looking three-term
#   fit.
#
# Every candidate is re-evaluated with IEEE arithmetic on every context and
# must match the recorded value; ``_association_close`` allows only the last-bit
# difference between the source's association and the text's.
EXTENDED_MAX_TERMS = 3
EXTENDED_MAX_DEPTH = 4
EXTENDED_MAX_CALLS = 2
EXTENDED_TERM_POOL_LIMIT = 80
EXTENDED_COMBINATION_LIMIT = 5000
EXTENDED_DIVISORS = (2, 3, 4, 5, 6, 8, 10, 12, 15, 16, 20)


def _usable_call_series(
    series: Sequence[CallSeries],
    context_ids: Sequence[str],
    call_text: Callable[[str, tuple], str],
) -> tuple[list[CallSeries], Callable[[str, tuple], str]]:
    """Return series whose template spelling is unique, and its text lookup.

    The bounded search keeps the extra ``stable_args`` requirement because it
    cannot explain an argument the template ignores.  Here a call whose recorded
    arguments move can still be usable when every parameter the template reads
    is fixed: the rendered text then agrees in every context, which is what the
    annotation claims.  A text shared by two sites with different values stays
    rejected.
    """
    text_by_args: dict[tuple, str] = {}
    owner: dict[str, CallSeries] = {}
    conflicts: set[str] = set()
    usable: list[CallSeries] = []
    for item in series:
        if not _varying(item.values):
            continue
        try:
            text = call_text(item.fn, item.args)
        except Unrepresentable:
            continue
        text_by_args[(item.fn, item.args)] = text
        previous = owner.get(text)
        if previous is not None and any(
            not _close(item.values[context_id], previous.values[context_id])
            for context_id in context_ids
        ):
            conflicts.add(text)
        else:
            owner.setdefault(text, item)
        usable.append(item)
    usable = [item for item in usable if text_by_args[(item.fn, item.args)] not in conflicts]

    def checked_text(fn: str, args: tuple) -> str:
        text = text_by_args.get((fn, args))
        if text is None or text in conflicts:
            raise Unrepresentable(f"{fn} has no faithful wiki spelling")
        return text

    return usable, checked_text


def _extended_terms(
    series: Sequence[CallSeries],
    atom_ids: Sequence[str],
    atom_labels: Mapping[str, str],
    atom_values: Mapping[str, Mapping[str, float]],
    include_divisors: bool,
) -> list[tuple[tuple, Mapping[str, float], Node]]:
    """Build the closed term family for the extended fit."""
    terms: list[tuple[tuple, Mapping[str, float], Node]] = []
    for index, item in enumerate(series):
        call = _call_node(item, None)
        terms.append((("call", index, None), item.values, call))
        for rounding in ("floor", "ceil"):
            rounded = {
                context_id: float(
                    math.floor(value) if rounding == "floor" else math.ceil(value)
                )
                for context_id, value in item.values.items()
            }
            if _varying(rounded):
                terms.append(
                    (("call", index, rounding), rounded, (rounding, call))
                )
        if not include_divisors:
            continue
        for divisor in EXTENDED_DIVISORS:
            divided = {
                context_id: value / divisor
                for context_id, value in item.values.items()
            }
            if not _varying(divided):
                continue
            node: Node = ("div", call, ("num", Fraction(divisor)))
            terms.append((("call_div", index, divisor, None), divided, node))
            for rounding in ("floor", "ceil"):
                rounded = {
                    context_id: float(
                        math.floor(value) if rounding == "floor" else math.ceil(value)
                    )
                    for context_id, value in divided.items()
                }
                terms.append(
                    (
                        ("call_div", index, divisor, rounding),
                        rounded,
                        (rounding, node),
                    )
                )
    for atom_id in atom_ids:
        values = atom_values[atom_id]
        if not _varying(values):
            continue
        terms.append(
            (
                ("atom", atom_id),
                values,
                ("atom", atom_id, atom_labels[atom_id]),
            )
        )
    for atom_id in atom_ids:
        if atom_id != "max_life":
            # The bounded search already covers stat and power products up to two
            # terms.  The extended pass adds the Max Life multiplier only; using
            # every multiplier here would multiply the term pool for no gain.
            continue
        atom_node: Node = ("atom", atom_id, atom_labels[atom_id])
        for index, item in enumerate(series):
            values = {
                context_id: atom_values[atom_id][context_id] * item.values[context_id]
                for context_id in item.values
            }
            if not _varying(values):
                continue
            terms.append(
                (
                    ("atom_call", atom_id, index),
                    values,
                    ("mul", [atom_node, _call_node(item, None)]),
                )
            )
    return terms


def _extended_candidates(
    series: Sequence[CallSeries],
    atom_ids: Sequence[str],
    atom_labels: Mapping[str, str],
    atom_values: Mapping[str, Mapping[str, float]],
    context_ids: Sequence[str],
    targets: Mapping[str, float],
    call_text: Callable[[str, tuple], str],
    include_divisors: bool,
    require_call: bool,
) -> list[Candidate]:
    """Search the extended family, returning the simplest verified size only."""
    usable, checked_text = _usable_call_series(series, context_ids, call_text)
    if not usable:
        return []
    terms = _extended_terms(
        usable, atom_ids, atom_labels, atom_values, include_divisors
    )
    seen: set[tuple] = set()
    unique_terms: list[tuple[tuple, Mapping[str, float], Node]] = []
    for name, values, node in terms:
        signature = (name, tuple(round(value, 9) for value in values.values()))
        if signature in seen:
            continue
        seen.add(signature)
        unique_terms.append((name, values, node))

    # The extended pass is a bonus, not a promise: a talent with many recorded
    # calls would make the three-term search intractable.  Fail closed rather
    # than spend unbounded time proving that no shape exists.  The per-size check
    # below keeps the cheaper sizes available for slots that need them.
    if len(unique_terms) > EXTENDED_TERM_POOL_LIMIT:
        return []

    all_atoms = {
        atom_id: {
            context_id: atom_values[atom_id][context_id] for context_id in context_ids
        }
        for atom_id in atom_ids
    }
    lower = min(targets.values())
    upper = max(targets.values())

    for size in range(1, min(EXTENDED_MAX_TERMS, len(unique_terms)) + 1):
        if math.comb(len(unique_terms), size) > EXTENDED_COMBINATION_LIMIT:
            break
        candidates: list[Candidate] = []
        for combination in itertools.combinations(range(len(unique_terms)), size):
            names = [unique_terms[index][0] for index in combination]
            if len({name for name in names}) != len(names):
                continue
            values = [unique_terms[index][1] for index in combination]
            nodes = [unique_terms[index][2] for index in combination]
            for offset in (False, True):
                fit = _fit(
                    values,
                    context_ids,
                    targets,
                    offset,
                    MAX_COEFF_NUMERATOR,
                    MAX_COEFF_DENOMINATOR,
                )
                if fit is None:
                    continue
                coefficients, intercept = fit
                body = _add(
                    [
                        _signed(coefficient, node)
                        for coefficient, node in zip(coefficients, nodes)
                    ],
                    intercept,
                )
                found_calls: set[tuple] = set()
                _calls_in(body, found_calls)
                if require_call and not found_calls:
                    continue
                if len(found_calls) > EXTENDED_MAX_CALLS:
                    continue
                used_series = [item for item in usable if item.key in found_calls]
                call_values_by_context = {
                    context_id: {
                        item.key: item.values[context_id] for item in used_series
                    }
                    for context_id in context_ids
                }
                for outer in (None, "floor", "ceil"):
                    rounded = body if outer is None else (outer, body)
                    for clamp in ("none", "lower", "upper", "both"):
                        chosen_lower = lower if clamp in ("lower", "both") else None
                        chosen_upper = upper if clamp in ("upper", "both") else None
                        if not _extended_clamp_crosses(
                            rounded,
                            context_ids,
                            all_atoms,
                            call_values_by_context,
                            chosen_lower,
                            chosen_upper,
                        ):
                            continue
                        node = rounded
                        if chosen_upper is not None and chosen_lower is not None:
                            node = (
                                "min",
                                [
                                    ("num", _math_constant(chosen_upper)),
                                    (
                                        "max",
                                        [
                                            ("num", _math_constant(chosen_lower)),
                                            node,
                                        ],
                                    ),
                                ],
                            )
                        elif chosen_upper is not None:
                            node = ("min", [("num", _math_constant(chosen_upper)), node])
                        elif chosen_lower is not None:
                            node = ("max", [("num", _math_constant(chosen_lower)), node])
                        depth = _node_depth(node)
                        if depth > EXTENDED_MAX_DEPTH:
                            continue
                        if not _extended_verifies(
                            node,
                            context_ids,
                            targets,
                            all_atoms,
                            call_values_by_context,
                        ):
                            continue
                        uses_max_life = any(
                            name[0] == "atom_call" and name[1] == "max_life"
                            for name in names
                        )
                        uses_division = any(name[0] == "call_div" for name in names)
                        if not (
                            uses_max_life
                            or uses_division
                            or outer is not None
                            or clamp != "none"
                        ):
                            # A plain three-term fit is the wide pass's job, not
                            # a new shape this search may emit.
                            continue
                        try:
                            text = _render(node, checked_text)
                        except Unrepresentable:
                            continue
                        used_atoms: list[str] = []
                        for name in names:
                            if name[0] in ("atom", "atom_call"):
                                atom_id = name[1]
                                if atom_id not in used_atoms:
                                    used_atoms.append(atom_id)
                        weight = sum(
                            abs(coefficient.numerator) for coefficient in coefficients
                        )
                        max_life_product = 0 if uses_max_life else 1
                        transform_cost = sum(
                            (1 if name[0] == "call_div" else 0)
                            + (1 if name[0] == "call" and name[2] else 0)
                            for name in names
                        )
                        candidates.append(
                            Candidate(
                                rank=(
                                    len(used_series),
                                    max_life_product,
                                    len(used_atoms),
                                    size,
                                    0 if offset else 1,
                                    0 if outer is None else 1,
                                    0 if clamp == "none" else 1,
                                    transform_cost,
                                    weight,
                                    depth,
                                ),
                                text=text,
                                node=node,
                                calls=used_series,
                                atoms=used_atoms,
                                depth=depth,
                                intercept=intercept,
                                terms=size,
                            )
                        )
        if candidates:
            return candidates
        if size == 1:
            # A rounded scale cannot be fitted against the rounded target: the
            # body lies in ``[target, target + 1)``.  The interval solver used by
            # the context-only math family handles exactly that shape, so run it
            # for a single term as well (Venomous Strike's
            # ``floor(1.5 * floor(c))``).
            for name, values, base_node in unique_terms:
                for outer in ("floor", "ceil"):
                    candidates.extend(
                        _extended_interval_fits(
                            name,
                            values,
                            base_node,
                            outer,
                            context_ids,
                            targets,
                            all_atoms,
                            usable,
                            checked_text,
                        )
                    )
                candidates.extend(
                    _extended_clamped_fits(
                        name,
                        values,
                        base_node,
                        context_ids,
                        targets,
                        all_atoms,
                        usable,
                        checked_text,
                    )
                )
            if candidates:
                return candidates
    return []


def _extended_interval_fits(
    name: tuple,
    values: Mapping[str, float],
    base_node: Node,
    outer: str,
    context_ids: Sequence[str],
    targets: Mapping[str, float],
    atoms: Mapping[str, Mapping[str, float]],
    usable: Sequence[CallSeries],
    checked_text: Callable[[str, tuple], str],
) -> list[Candidate]:
    """Fit ``outer(scale * term + offset)`` with target intervals.

    The ordinary fit compares against the already-rounded target, which cannot
    recover the scale.  Here each target contributes its rounding interval, the
    feasible scale interval is solved pairwise, and the first exact offset for
    each simple rational scale is kept.
    """
    bounds = _math_bounds(targets, outer, None, None)
    scale_low, scale_high = _math_scale_interval(values, bounds)
    if not (math.isfinite(scale_low) and math.isfinite(scale_high)):
        return []
    candidates: list[Candidate] = []
    for scale in _math_rationals(scale_low, scale_high, MAX_COEFF_DENOMINATOR):
        offset_low, offset_high = -math.inf, math.inf
        for context_id in context_ids:
            body_low, body_high = bounds[context_id]
            offset_low = max(
                offset_low, body_low - float(scale) * values[context_id]
            )
            offset_high = min(
                offset_high, body_high - float(scale) * values[context_id]
            )
        if offset_low > offset_high + 1e-9:
            continue
        for offset in _math_rationals(offset_low, offset_high, MAX_COEFF_DENOMINATOR):
            body = _math_affine(scale, base_node, offset)
            node: Node = (outer, body)
            depth = _node_depth(node)
            if depth > EXTENDED_MAX_DEPTH:
                continue
            found_calls: set[tuple] = set()
            _calls_in(node, found_calls)
            if not found_calls or len(found_calls) > EXTENDED_MAX_CALLS:
                continue
            used_series = [item for item in usable if item.key in found_calls]
            call_values_by_context = {
                context_id: {
                    item.key: item.values[context_id] for item in used_series
                }
                for context_id in context_ids
            }
            if not _extended_verifies(
                node, context_ids, targets, atoms, call_values_by_context
            ):
                continue
            try:
                text = _render(node, checked_text)
            except Unrepresentable:
                continue
            used_atoms = [atom_id for atom_id in _math_atoms(base_node)]
            candidates.append(
                Candidate(
                    rank=(
                        len(used_series),
                        0 if "max_life" in used_atoms else 1,
                        len(used_atoms),
                        1,
                        0 if offset == 0 else 1,
                        1,
                        1,
                        0,
                        _math_weight(scale) + _math_weight(offset),
                        depth,
                    ),
                    text=text,
                    node=node,
                    calls=used_series,
                    atoms=used_atoms,
                    depth=depth,
                    intercept=offset,
                    terms=1,
                )
            )
            break
    return candidates


def _extended_clamped_fits(
    name: tuple,
    values: Mapping[str, float],
    base_node: Node,
    context_ids: Sequence[str],
    targets: Mapping[str, float],
    atoms: Mapping[str, Mapping[str, float]],
    usable: Sequence[CallSeries],
    checked_text: Callable[[str, tuple], str],
) -> list[Candidate]:
    """Fit ``clamp(scale * term + offset)`` on the unclamped contexts.

    A clamped target equals the bound, so it cannot be used as an equality.
    The contexts strictly inside the clamp determine the affine body; every
    context is then re-checked with the clamp applied, and at least one must
    actually cross the bound.
    """
    lower = min(targets.values())
    upper = max(targets.values())
    candidates: list[Candidate] = []
    for clamp, chosen_lower, chosen_upper in (
        ("lower", lower, None),
        ("upper", None, upper),
        ("both", lower, upper),
    ):
        free_ids = [
            context_id
            for context_id in context_ids
            if (chosen_lower is None or targets[context_id] > chosen_lower)
            and (chosen_upper is None or targets[context_id] < chosen_upper)
        ]
        if len(free_ids) < 2:
            continue
        if (chosen_lower is not None and _math_constant(chosen_lower) is None) or (
            chosen_upper is not None and _math_constant(chosen_upper) is None
        ):
            continue
        for offset in (False, True):
            fit = _fit(
                [values],
                free_ids,
                targets,
                offset,
                MAX_COEFF_NUMERATOR,
                MAX_COEFF_DENOMINATOR,
            )
            if fit is None:
                continue
            coefficients, intercept = fit
            body = _add([_signed(coefficients[0], base_node)], intercept)
            if chosen_upper is not None and chosen_lower is not None:
                node: Node = (
                    "min",
                    [
                        ("num", _math_constant(chosen_upper)),
                        ("max", [("num", _math_constant(chosen_lower)), body]),
                    ],
                )
            elif chosen_upper is not None:
                node = ("min", [("num", _math_constant(chosen_upper)), body])
            else:
                node = ("max", [("num", _math_constant(chosen_lower)), body])
            depth = _node_depth(node)
            if depth > EXTENDED_MAX_DEPTH:
                continue
            found_calls: set[tuple] = set()
            _calls_in(node, found_calls)
            if not found_calls or len(found_calls) > EXTENDED_MAX_CALLS:
                continue
            used_series = [item for item in usable if item.key in found_calls]
            call_values_by_context = {
                context_id: {
                    item.key: item.values[context_id] for item in used_series
                }
                for context_id in context_ids
            }
            if not _extended_clamp_crosses(
                body,
                context_ids,
                atoms,
                call_values_by_context,
                chosen_lower,
                chosen_upper,
            ):
                continue
            if not _extended_verifies(
                node, context_ids, targets, atoms, call_values_by_context
            ):
                continue
            try:
                text = _render(node, checked_text)
            except Unrepresentable:
                continue
            used_atoms = [atom_id for atom_id in _math_atoms(base_node)]
            candidates.append(
                Candidate(
                    rank=(
                        len(used_series),
                        0 if "max_life" in used_atoms else 1,
                        len(used_atoms),
                        1,
                        0 if offset else 1,
                        0,
                        1,
                        _math_weight(coefficients[0]) + _math_weight(intercept),
                        depth,
                    ),
                    text=text,
                    node=node,
                    calls=used_series,
                    atoms=used_atoms,
                    depth=depth,
                    intercept=intercept,
                    terms=1,
                )
            )
    return candidates


def _extended_clamp_crosses(
    body: Node,
    context_ids: Sequence[str],
    atoms: Mapping[str, Mapping[str, float]],
    call_values_by_context: Mapping[str, Mapping[tuple, float]],
    lower: float | None,
    upper: float | None,
) -> bool:
    """True when a requested clamp actually changes a recorded value."""
    if lower is None and upper is None:
        return True
    if (lower is not None and _math_constant(lower) is None) or (
        upper is not None and _math_constant(upper) is None
    ):
        return False
    over_upper = False
    under_lower = False
    for context_id in context_ids:
        values = {atom_id: atoms[atom_id][context_id] for atom_id in atoms}
        try:
            actual = _helper_eval(body, values, call_values_by_context[context_id])
        except Unrepresentable:
            return False
        if upper is not None and actual > upper:
            over_upper = True
        if lower is not None and actual < lower:
            under_lower = True
    return (upper is None or over_upper) and (lower is None or under_lower)


def _extended_verifies(
    node: Node,
    context_ids: Sequence[str],
    targets: Mapping[str, float],
    atoms: Mapping[str, Mapping[str, float]],
    call_values_by_context: Mapping[str, Mapping[tuple, float]],
) -> bool:
    """Exact per-context check for an extended call expression."""
    for context_id in context_ids:
        values = {atom_id: atoms[atom_id][context_id] for atom_id in atoms}
        try:
            actual = _helper_eval(node, values, call_values_by_context[context_id])
        except Unrepresentable:
            return False
        if not _association_close(targets[context_id], actual):
            return False
    return True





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
# External-input helper expansion
#
# Two helper families can still be written exactly:
#
# * ``getHateMultiplier(self, min, max, bonus, hate)`` is a linear interpolation
#   from ``min`` at hate 0 to ``max`` at hate 100
#   (``cursed/cursed.lua:193``).  When a format slot shows one endpoint, the
#   fitted coefficient divided by the fitted intercept is that endpoint's
#   multiplier; the endpoint is named (0/100) and the formula is written with
#   the coefficient the endpoint produces.  No hate axis is invented.
# * ``getExtensionModifier(self, t, value)`` is
#   ``ceil(floor(value * PM) * Extension)`` (``chronomancy/chronomancer.lua:188``),
#   with ``value`` either a literal in the getter or a recorded call wrapped in
#   ``math.floor``.  ``PM`` is the recorded paradox modifier; ``Extension`` is
#   the named symbol, fixed at 1 because no discovery context activates it.
#
# A failed expansion returns ``None`` so the caller keeps the earlier reason
# byte-for-byte; only a full-grid verified formula replaces it.


def _helper_arguments(text: str, helper: str) -> list[list[str]]:
    """Return the top-level arguments of every ``helper(...)`` in ``text``."""
    pattern = re.compile(r"(?<![\w.])" + re.escape(helper) + r"\s*\(")
    found: list[list[str]] = []
    for match in pattern.finditer(text):
        open_index = text.find("(", match.start())
        close_index = source_module._matching_paren(text, open_index)
        if close_index is None:
            continue
        found.append(source_module._split_top_level(text[open_index + 1 : close_index]))
    return found


def _literal_fraction(text: str) -> Fraction | None:
    stripped = text.strip()
    if not re.fullmatch(r"-?\d+(?:\.\d+)?", stripped):
        return None
    try:
        return Fraction(stripped)
    except (ValueError, ZeroDivisionError):
        return None


def _helper_eval(
    node: Node,
    atoms: Mapping[str, float],
    call_values: Mapping[tuple, float],
) -> float:
    """Evaluate one helper formula node, including recorded call leaves."""
    kind = node[0]
    if kind == "num":
        return float(node[1])
    if kind == "atom":
        return float(atoms[node[1]])
    if kind == "call":
        if node[1] not in call_values:
            raise Unrepresentable("helper formula reads an unrecorded call")
        return float(call_values[node[1]])
    if kind == "neg":
        return -_helper_eval(node[1], atoms, call_values)
    if kind == "floor":
        return float(math.floor(_helper_eval(node[1], atoms, call_values)))
    if kind == "ceil":
        return float(math.ceil(_helper_eval(node[1], atoms, call_values)))
    if kind in ("add", "mul"):
        arguments = [_helper_eval(child, atoms, call_values) for child in node[1]]
        if kind == "add":
            return sum(arguments)
        result = 1.0
        for argument in arguments:
            result *= argument
        return result
    if kind in ("min", "max"):
        arguments = [_helper_eval(child, atoms, call_values) for child in node[1]]
        return min(arguments) if kind == "min" else max(arguments)
    if kind == "div":
        right = _helper_eval(node[2], atoms, call_values)
        if right == 0:
            raise Unrepresentable("division by zero")
        return _helper_eval(node[1], atoms, call_values) / right
    if kind == "sqrt":
        inner = _helper_eval(node[1], atoms, call_values)
        if not math.isfinite(inner) or inner < 0:
            raise Unrepresentable("sqrt of a negative or non-finite value")
        return math.sqrt(inner)
    raise Unrepresentable(f"unknown helper node {kind}")


def _association_close(expected: float, actual: float) -> bool:
    """Compare formula against record, allowing only IEEE association drift.

    ``100 + 30 * c`` and the engine's ``100 * (1 + 0.3 * c)`` are algebraically
    identical and differ only in the last bit.  Any real value difference (a
    changed endpoint, coefficient or context) is far above this bound.
    """
    return expected == actual or abs(expected - actual) <= 1e-12 * max(
        1.0, abs(expected), abs(actual)
    )


# ---------------------------------------------------------------------------
# Free-text x expressions and displayed-slot references
#
# ``combatScale``/``combatLimit`` take a raw x expression that no template
# parameter can carry.  The x argument is recorded in every discovery context,
# so it can be fitted like any other value: one context atom (``Talent Level``),
# an atom times a small exact rational (``Talent Level * 2``), or an atom times
# one *referenced displayed slot* (``Talent Level * Range``).  A displayed slot
# is only nameable through this registry: the same page already prints it, and
# a symbol is a promise to the reader about which number is meant.  Every
# candidate is checked against the recorded x in every context; an x that is
# constant on the grid, several surviving spellings, or a slot without a
# registered symbol all fail closed.
DISPLAY_SLOT_SYMBOLS: dict[str, str] = {
    # Wave of Power's range is its own displayed slot; "at the maximum range of
    # %d" prints the same value, and SecondStrikeChance multiplies the talent
    # level by it (celestial/combat.lua:128,133).
    "T_WAVE_OF_POWER:4": "Range",
}


def _series_arguments(
    series: CallSeries,
    row: Mapping[str, Any],
    context_ids: Sequence[str],
) -> dict[str, tuple] | None:
    """Return the recorded argument tuple at one call site, per context.

    ``CallSeries.args`` is the first context's tuple; an x argument moves across
    contexts, so the raw records are re-read in the same site/ordinal order that
    :func:`call_series` used.
    """
    calls_by_context = row.get("calls") or {}
    arguments: dict[str, tuple] = {}
    for context_id in context_ids:
        matches = [
            call
            for call in calls_by_context.get(context_id) or []
            if str(call.get("fn") or "") == series.fn
            and (call.get("caller") or {}).get("source") == series.source
            and (call.get("caller") or {}).get("line") == series.line
        ]
        matches.sort(key=lambda call: int(call.get("ordinal") or 0))
        if len(matches) <= series.position:
            return None
        arguments[context_id] = tuple(matches[series.position].get("args") or [])
    return arguments


def _display_slot_values(
    row: Mapping[str, Any], slot_id: str, context_ids: Sequence[str]
) -> dict[str, float] | None:
    """Return one other displayed numeric slot's recorded values, or ``None``."""
    for slot in row.get("slots") or []:
        if str(slot.get("slot_id") or "") != slot_id:
            continue
        if slot.get("kind") != "numeric":
            return None
        raw = slot.get("arg_values") or {}
        values: dict[str, float] = {}
        for context_id in context_ids:
            value = _number(raw.get(context_id))
            if value is None:
                return None
            values[context_id] = value
        return values
    return None


def _x_text_candidates(
    atom_values: Mapping[str, Mapping[str, float]],
    atom_labels: Mapping[str, str],
    x_values: Mapping[str, float],
    context_ids: Sequence[str],
    row: Mapping[str, Any],
    slot_id: str,
) -> list[tuple[tuple, str, list[str]]]:
    """Return ``(rank, text, atoms)`` for each x spelling that fits exactly."""
    found: list[tuple[tuple, str, list[str]]] = []
    for atom_id, values in atom_values.items():
        if not _varying(values):
            continue
        label = atom_labels[atom_id]
        if all(
            _association_close(x_values[context_id], values[context_id])
            for context_id in context_ids
        ):
            found.append(((0, 0), label, [atom_id]))
            continue
        ratios: list[float] = []
        usable = True
        for context_id in context_ids:
            atom = values[context_id]
            if atom == 0:
                usable = False
                break
            ratios.append(x_values[context_id] / atom)
        if not usable:
            continue
        if max(ratios) - min(ratios) > 1e-12 * max(1.0, max(abs(item) for item in ratios)):
            continue
        ratio = _simple(ratios[0], MAX_COEFF_NUMERATOR, MAX_COEFF_DENOMINATOR)
        if ratio is None or ratio <= 0 or ratio == 1:
            continue
        if not all(
            _association_close(x_values[context_id], values[context_id] * float(ratio))
            for context_id in context_ids
        ):
            continue
        found.append(
            ((1, _math_weight(ratio)), f"{label} * {_decimal_text(ratio)}", [atom_id])
        )
    for referenced_id, symbol in DISPLAY_SLOT_SYMBOLS.items():
        if referenced_id == slot_id:
            continue
        slot_values = _display_slot_values(row, referenced_id, context_ids)
        if slot_values is None:
            continue
        for atom_id, values in atom_values.items():
            if not _varying(values):
                continue
            if not all(
                _association_close(
                    x_values[context_id],
                    values[context_id] * slot_values[context_id],
                )
                for context_id in context_ids
            ):
                continue
            found.append(
                ((2, 0), f"{atom_labels[atom_id]} * {symbol}", [atom_id, referenced_id])
            )
    return found


def _x_call_resolution(
    slot: Mapping[str, Any],
    series: Sequence[CallSeries],
    row: Mapping[str, Any],
    contexts: Mapping[str, Mapping[str, Any]],
    context_ids: Sequence[str],
    targets: Mapping[str, float],
    render_x_call: Callable[[str, tuple, str], str | None] | None,
) -> Resolution | None:
    """Recover a free-text x for a combatScale/combatLimit slot, or fail closed."""
    if render_x_call is None:
        return None
    matches = [
        item
        for item in series
        if item.fn in ("combatScale", "combatLimit")
        and all(
            _association_close(item.values[context_id], targets[context_id])
            for context_id in context_ids
        )
    ]
    if not matches:
        return None
    if len(matches) > 1:
        return Resolution(
            False,
            REASON_UNVERIFIED,
            detail="more than one combatScale/combatLimit call reproduces the slot",
        )
    call = matches[0]
    arguments = _series_arguments(call, row, context_ids)
    if arguments is None:
        return Resolution(
            False,
            REASON_UNVERIFIED,
            detail=f"no recorded argument tuple at {call.source}:{call.line}",
        )
    first = arguments[context_ids[0]]
    tail = first[1:]
    if not all(_args_equal(tail, arguments[context_id][1:]) for context_id in context_ids):
        return Resolution(
            False,
            REASON_UNVERIFIED,
            detail="a template parameter other than x moves between contexts",
            calls=[{"fn": call.fn, "args": list(call.args)}],
        )
    x_values: dict[str, float] = {}
    for context_id in context_ids:
        value = _number(arguments[context_id][0]) if arguments[context_id] else None
        if value is None:
            return Resolution(
                False,
                REASON_UNVERIFIED,
                detail="x argument is not numeric",
                calls=[{"fn": call.fn, "args": list(call.args)}],
            )
        x_values[context_id] = value
    if not _varying(x_values):
        # A constant x is a source literal, not an annotation the grid can
        # attribute; do not invent one.
        return None

    atoms_by_context = {
        context_id: _context_atoms(contexts[context_id]) for context_id in context_ids
    }
    atom_ids = sorted(
        set.intersection(*[set(item) for item in atoms_by_context.values()])
    )
    atom_ids = [atom_id for atom_id in atom_ids if atom_id not in HELPER_ATOM_IDS]
    atom_labels = {
        atom_id: atoms_by_context[context_ids[0]][atom_id][0] for atom_id in atom_ids
    }
    atom_values = {
        atom_id: {
            context_id: atoms_by_context[context_id][atom_id][1]
            for context_id in context_ids
        }
        for atom_id in atom_ids
    }
    found = _x_text_candidates(
        atom_values,
        atom_labels,
        x_values,
        context_ids,
        row,
        str(slot.get("slot_id") or ""),
    )
    if not found:
        return Resolution(
            False,
            REASON_UNVERIFIED,
            detail=f"no faithful x expression for {call.fn}",
            calls=[{"fn": call.fn, "args": list(call.args)}],
        )
    best = min(item[0] for item in found)
    texts = {item[1] for item in found if item[0] == best}
    if len(texts) != 1:
        return Resolution(
            False,
            REASON_UNVERIFIED,
            detail="ambiguous x expression",
            candidate=" / ".join(sorted(texts)),
            calls=[{"fn": call.fn, "args": list(call.args)}],
        )
    chosen = next(item for item in found if item[1] in texts)
    x_text = chosen[1]
    text = render_x_call(call.fn, call.args, x_text)
    if text is None:
        return Resolution(
            False,
            REASON_UNVERIFIED,
            detail=f"no wiki template for {call.fn} x",
            calls=[{"fn": call.fn, "args": list(call.args)}],
        )
    return Resolution(
        True,
        None,
        expression=text,
        detail=f"x = {x_text}",
        depth=1,
        checked=len(context_ids),
        calls=[
            {
                "fn": call.fn,
                "args": list(call.args),
                "source": call.source,
                "line": call.line,
            }
        ],
        atoms=list(chosen[2]),
        candidate=text,
    )


# ---------------------------------------------------------------------------
# Named cross-talent inputs
#
# Summon durations add ``callTalent(T_RESILIENCE, "incDur")`` to a
# ``combatScale`` (gifts/summon-melee.lua:110,458).  ``incDur`` is
# ``floor(combatTalentLimit(t, 6, 2, 5))`` on another talent
# (gifts/summon-augmentation.lua:135); the discovery grid records that call in
# every context, including contexts that set Resilience to 0 and 5.  Writing a
# bare ``- 1`` would only describe the unlearned state, so the term is kept as
# the documented symbol ``Resilience`` and verified from the recorded call.
NAMED_INPUT_FORMS: dict[str, tuple[str, int]] = {
    "T_STONE_GOLEM:0": ("gifts/summon-melee.lua:458", 458),
    "T_WAR_HOUND:0": ("gifts/summon-melee.lua:110", 110),
}
RESILIENCE_SOURCE = "gifts/summon-augmentation.lua:135"
RESILIENCE_SYMBOL = "Resilience"
RESILIENCE_ARGS = ("T_RESILIENCE", 6, 2, 5)
RESILIENCE_LINE = 135


def _named_input_resolution(
    slot: Mapping[str, Any],
    series: Sequence[CallSeries],
    row: Mapping[str, Any],
    contexts: Mapping[str, Mapping[str, Any]],
    context_ids: Sequence[str],
    targets: Mapping[str, float],
    render_x_call: Callable[[str, tuple, str], str | None] | None,
) -> Resolution | None:
    """Verify a summon duration as ``floor(combatScale) + Resilience``."""
    entry = NAMED_INPUT_FORMS.get(str(slot.get("slot_id") or ""))
    if entry is None or render_x_call is None:
        return None
    source, line = entry
    scales = [
        item for item in series if item.fn == "combatScale" and item.line == line
    ]
    resilience = [
        item
        for item in series
        if item.fn == "combatTalentLimit"
        and item.line == RESILIENCE_LINE
        and tuple(item.args) == RESILIENCE_ARGS
    ]
    if len(scales) != 1 or len(resilience) != 1:
        return Resolution(
            False,
            REASON_UNVERIFIED,
            detail=(
                f"source formula {source} needs one combatScale at line {line} "
                f"and one Resilience combatTalentLimit at line {RESILIENCE_LINE}"
            ),
        )
    scale = scales[0]
    duration = resilience[0]
    arguments = _series_arguments(scale, row, context_ids)
    if arguments is None:
        return Resolution(
            False,
            REASON_UNVERIFIED,
            detail=f"no recorded arguments for {source}",
        )
    if not all(
        _args_equal(arguments[context_ids[0]][1:], arguments[context_id][1:])
        for context_id in context_ids
    ):
        return Resolution(
            False,
            REASON_UNVERIFIED,
            detail=f"combatScale parameters move between contexts at {source}",
        )
    checked = 0
    for context_id in context_ids:
        atoms = _context_atoms(contexts[context_id])
        level = atoms.get("talent_level")
        if level is None:
            return Resolution(
                False,
                REASON_UNVERIFIED,
                detail=f"no talent level in context {context_id}",
            )
        x_value = _number(arguments[context_id][0]) if arguments[context_id] else None
        if x_value is None or not _association_close(x_value, level[1]):
            return Resolution(
                False,
                REASON_UNVERIFIED,
                detail=f"combatScale x is not Talent Level in context {context_id}",
            )
        predicted = math.floor(scale.values[context_id]) + math.floor(
            duration.values[context_id]
        )
        if not _association_close(targets[context_id], predicted):
            return Resolution(
                False,
                REASON_UNVERIFIED,
                detail=(
                    f"source formula {source} gives {predicted:g} in context "
                    f"{context_id}, recorded {targets[context_id]:g}"
                ),
                checked=checked,
            )
        checked += 1
    text = render_x_call("combatScale", scale.args, "Talent Level")
    if text is None:
        return Resolution(
            False,
            REASON_UNVERIFIED,
            detail=f"no wiki template for combatScale at {source}",
        )
    expression = f"floor({text}) + {RESILIENCE_SYMBOL}"
    return Resolution(
        True,
        None,
        expression=expression,
        detail=(
            f"{source}; {RESILIENCE_SYMBOL} = "
            f"floor(combatTalentLimit(T_RESILIENCE, 6, 2, 5)) ({RESILIENCE_SOURCE})"
        ),
        depth=1,
        checked=checked,
        calls=[
            {
                "fn": item.fn,
                "args": list(item.args),
                "source": item.source,
                "line": item.line,
            }
            for item in (scale, duration)
        ],
        atoms=["talent_level"],
        candidate=expression,
    )


# ---------------------------------------------------------------------------
# Stat-derived call arguments
#
# Precise Strikes computes the crit range from Dexterity:
# ``dex = combatStatScale("dex", 10/25, 100/25, 0.75)`` and then
# ``combatTalentScale(t, dex, dex*5, 0.5, 4)``
# (techniques/combat-techniques.lua:106-107).  The low and high parameters are
# themselves stat scales, so baking the grid values would be wrong for every
# other Dexterity.  The template parameters keep nested ``{{css}}`` markup and
# the verifier recomputes ``combatStatScale`` from the recorded Dexterity in
# every context.
@dataclass(frozen=True)
class StatArgumentForm:
    source: str
    fn: str
    line: int
    stat: str
    low: tuple[Fraction, Fraction, Fraction]
    high_scale: Fraction
    tail: tuple[Fraction, Fraction]


STAT_ARGUMENT_FORMS: dict[str, StatArgumentForm] = {
    "T_PRECISE_STRIKES:2": StatArgumentForm(
        source="techniques/combat-techniques.lua:106-107",
        fn="combatTalentScale",
        line=107,
        stat="dex",
        low=(Fraction(2, 5), Fraction(4), Fraction(3, 4)),
        high_scale=Fraction(5),
        tail=(Fraction(1, 2), Fraction(4)),
    ),
}


def _combat_stat_scale(
    stat_value: float, low: float, high: float, power: float
) -> float:
    """The engine's ``combatStatScale`` for an already-clamped stat value."""
    low_adj = 10.0**power
    high_adj = 100.0**power
    slope = (high - low) / (high_adj - low_adj)
    base = low - slope * low_adj
    return slope * (stat_value**power) + base


def _stat_argument_resolution(
    slot: Mapping[str, Any],
    series: Sequence[CallSeries],
    row: Mapping[str, Any],
    contexts: Mapping[str, Mapping[str, Any]],
    context_ids: Sequence[str],
    targets: Mapping[str, float],
    render_template_call: Callable[[str, Sequence[Any]], str | None] | None,
) -> Resolution | None:
    """Verify a ``combatTalentScale`` whose arguments are stat scales."""
    form = STAT_ARGUMENT_FORMS.get(str(slot.get("slot_id") or ""))
    if form is None or render_template_call is None:
        return None
    matches = [
        item
        for item in series
        if item.fn == form.fn
        and item.line == form.line
        and all(
            _association_close(item.values[context_id], targets[context_id])
            for context_id in context_ids
        )
    ]
    if len(matches) != 1:
        return Resolution(
            False,
            REASON_UNVERIFIED,
            detail=f"source formula {form.source} needs one recorded {form.fn}",
        )
    call = matches[0]
    arguments = _series_arguments(call, row, context_ids)
    if arguments is None:
        return Resolution(
            False,
            REASON_UNVERIFIED,
            detail=f"no recorded arguments for {form.source}",
        )
    low_wanted, high_wanted, power = (float(value) for value in form.low)
    checked = 0
    for context_id in context_ids:
        atoms = _context_atoms(contexts[context_id])
        stat = atoms.get(form.stat)
        if stat is None:
            return Resolution(
                False,
                REASON_UNVERIFIED,
                detail=f"no {form.stat} value in context {context_id}",
            )
        low = _combat_stat_scale(stat[1], low_wanted, high_wanted, power)
        high = low * float(form.high_scale)
        args = arguments[context_id]
        if len(args) < 5:
            return Resolution(
                False,
                REASON_UNVERIFIED,
                detail=f"recorded arguments are too short at {form.source}",
            )
        if not _association_close(_number(args[1]) or 0.0, low):
            return Resolution(
                False,
                REASON_UNVERIFIED,
                detail=(
                    f"low argument in context {context_id} is not "
                    f"combatStatScale({form.stat}, ...)"
                ),
                checked=checked,
            )
        if not _association_close(_number(args[2]) or 0.0, high):
            return Resolution(
                False,
                REASON_UNVERIFIED,
                detail=(
                    f"high argument in context {context_id} is not "
                    f"{float(form.high_scale):g} * low"
                ),
                checked=checked,
            )
        tail = tuple(_number(value) for value in args[3:5])
        if tail != (float(form.tail[0]), float(form.tail[1])):
            return Resolution(
                False,
                REASON_UNVERIFIED,
                detail=f"power/add differ from {form.source} in context {context_id}",
                checked=checked,
            )
        checked += 1
    low_text = render_template_call(
        "combatStatScale", ["dex", low_wanted, high_wanted, power]
    )
    high_text = render_template_call(
        "combatStatScale",
        [
            "dex",
            low_wanted * float(form.high_scale),
            high_wanted * float(form.high_scale),
            power,
        ],
    )
    if low_text is None or high_text is None:
        return Resolution(
            False,
            REASON_UNVERIFIED,
            detail=f"no wiki template for the stat scale at {form.source}",
        )
    text = render_template_call(
        form.fn,
        [low_text, high_text, float(form.tail[0]), float(form.tail[1])],
    )
    if text is None:
        return Resolution(
            False,
            REASON_UNVERIFIED,
            detail=f"no wiki template for {form.fn} at {form.source}",
        )
    return Resolution(
        True,
        None,
        expression=text,
        detail=form.source,
        depth=2,
        checked=checked,
        calls=[
            {
                "fn": call.fn,
                "args": list(call.args),
                "source": call.source,
                "line": call.line,
            }
        ],
        atoms=[form.stat],
        candidate=text,
    )


def _row_sources(row: Mapping[str, Any], context_ids: Sequence[str]) -> list[str]:
    """Return the distinct talent source files named by the recorded calls."""
    sources: set[str] = set()
    for context_id in context_ids:
        for call in (row.get("calls") or {}).get(context_id) or []:
            source = (call.get("caller") or {}).get("source")
            if isinstance(source, str) and source.startswith("@"):
                sources.add(source)
    return sorted(sources)


def _helper_sites(
    row: Mapping[str, Any],
    context_ids: Sequence[str],
    helper: str,
    root: Path | None,
) -> list[tuple[str, int, list[str], str]]:
    """Return ``(source, line, args, path_text)`` for each helper call site."""
    found: list[tuple[str, int, list[str], str]] = []
    for source in _row_sources(row, context_ids):
        path = source_module.source_path(source, source_module.source_root(root))
        if path is None:
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        pattern = re.compile(r"(?<![\w.])" + re.escape(helper) + r"\s*\(")
        for match in pattern.finditer(text):
            line_start = text.rfind("\n", 0, match.start()) + 1
            prefix = text[line_start : match.start()]
            if "--" in prefix:
                continue
            open_index = text.find("(", match.start())
            close_index = source_module._matching_paren(text, open_index)
            if close_index is None:
                continue
            line = text.count("\n", 0, match.start()) + 1
            arguments = source_module._split_top_level(
                text[open_index + 1 : close_index]
            )
            found.append((source, line, arguments, text))
    return found


def _series_at_line(
    series: Sequence[CallSeries],
    source: str,
    fn: str,
    first_line: int,
    last_line: int,
) -> CallSeries | None:
    matches = [
        item
        for item in series
        if item.fn == fn
        and item.source == source
        and item.line is not None
        and first_line <= int(item.line) <= last_line
        and item.stable_args
    ]
    if len(matches) != 1:
        return None
    return matches[0]


def _extension_value(
    argument: str,
    source: str,
    line: int,
    series: Sequence[CallSeries],
) -> tuple[Node, CallSeries | None] | None:
    """Parse the ``value`` argument of ``getExtensionModifier``.

    Accepted forms are a numeric literal and a recorded engine call, with or
    without an enclosing ``math.floor``.  Anything else is unrecorded and
    fails closed.
    """
    text = " ".join(argument.split())
    literal = _literal_fraction(text)
    if literal is not None:
        return ("num", literal), None
    rounding: str | None = None
    body = text
    floor_match = re.fullmatch(r"math\.floor\s*\((.*)\)", text)
    if floor_match is not None:
        rounding = "floor"
        body = floor_match.group(1).strip()
    call_match = re.fullmatch(
        r"(?:self\s*:\s*)?([A-Za-z_]\w*)\s*\(.*\)", body
    )
    if call_match is None:
        return None
    fn = call_match.group(1)
    match = _series_at_line(series, source, fn, line, line)
    if match is None:
        return None
    node = _call_node(match, rounding)
    return node, match


def _extension_candidates(
    row: Mapping[str, Any],
    contexts: Mapping[str, Mapping[str, Any]],
    context_ids: Sequence[str],
    targets: Mapping[str, float],
    series: Sequence[CallSeries],
    render_call: Callable[[str, tuple], str],
    root: Path | None,
) -> tuple[list[tuple[str, list[dict[str, Any]], int]], str | None]:
    """Return verified extension formulas and an optional fail-closed detail."""
    sites = _helper_sites(row, context_ids, "getExtensionModifier", root)
    if not sites:
        return [], None
    modifiers: dict[str, float] = {}
    for context_id in context_ids:
        modifier = paradox_modifier(contexts[context_id])
        if modifier is None:
            return [], (
                "paradox modifier unavailable in context "
                f"{context_id}; getExtensionModifier cannot be parameterized"
            )
        extension = (contexts[context_id].get("derived") or {}).get(
            "extension_modifier", EXTENSION_INACTIVE
        )
        number = _number(extension)
        if number is None or not _association_close(number, EXTENSION_INACTIVE):
            return [], (
                f"Extension is active in context {context_id}; "
                "no verified formula covers that state"
            )
        modifiers[context_id] = modifier
    pm_atom: Node = ("atom", "paradox_modifier", "PM")
    extension_atom: Node = ("atom", "extension_modifier", "Extension")
    verified: list[tuple[str, list[dict[str, Any]], int]] = []
    for source, line, arguments, _text in sites:
        if len(arguments) < 3:
            continue
        value = _extension_value(arguments[2], source, line, series)
        if value is None:
            continue
        value_node, used = value
        node: Node = (
            "ceil",
            ("mul", [("floor", ("mul", [value_node, pm_atom])), extension_atom]),
        )
        matched = True
        for context_id in context_ids:
            atoms = {
                "paradox_modifier": modifiers[context_id],
                "extension_modifier": EXTENSION_INACTIVE,
            }
            call_values = (
                {} if used is None else {used.key: used.values[context_id]}
            )
            try:
                actual = _helper_eval(node, atoms, call_values)
            except Unrepresentable:
                matched = False
                break
            if actual != targets[context_id]:
                matched = False
                break
        if not matched:
            continue
        try:
            text = _render(node, render_call)
        except Unrepresentable:
            continue
        calls = (
            []
            if used is None
            else [
                {
                    "fn": used.fn,
                    "args": list(used.args),
                    "source": used.source,
                    "line": used.line,
                }
            ]
        )
        verified.append((text, calls, _node_depth(node)))
    return verified, None


def _extension_resolution(
    slot: Mapping[str, Any],
    row: Mapping[str, Any],
    contexts: Mapping[str, Mapping[str, Any]],
    context_ids: Sequence[str],
    targets: Mapping[str, float],
    series: Sequence[CallSeries],
    render_call: Callable[[str, tuple], str],
    root: Path | None,
) -> Resolution | None:
    """Try the generic ``getExtensionModifier`` expansion for one slot."""
    if "paradox" not in set(slot.get("depends_on") or []):
        return None
    candidates, detail = _extension_candidates(
        row, contexts, context_ids, targets, series, render_call, root
    )
    if detail is not None:
        return Resolution(False, REASON_EXTERNAL_HELPER, detail=detail)
    texts = {text for text, _calls, _depth in candidates}
    if len(texts) != 1:
        return None
    text, calls, depth = candidates[0]
    atoms = ["paradox_modifier", "extension_modifier"]
    return Resolution(
        True,
        None,
        expression=text,
        depth=depth,
        checked=len(context_ids),
        calls=calls,
        atoms=atoms,
        candidate=text,
    )


def _hate_endpoint_resolution(
    chosen: Candidate,
    context_ids: Sequence[str],
    targets: Mapping[str, float],
    render_call: Callable[[str, tuple], str],
    root: Path | None,
) -> Resolution | None:
    """Write one ``getHateMultiplier`` endpoint as exact visible arithmetic."""
    if len(chosen.calls) != 1:
        return None
    call = chosen.calls[0]
    if not call.source or not call.line:
        return None
    path = source_module.source_path(call.source, source_module.source_root(root))
    if path is None:
        return None
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return None
    body = _enclosing_function(lines, int(call.line))
    if body is None:
        return None
    occurrences = _helper_arguments(body, "getHateMultiplier")
    if len(occurrences) != 1 or len(occurrences[0]) < 3:
        return None
    arguments = occurrences[0]
    minimum = _literal_fraction(arguments[1])
    maximum = _literal_fraction(arguments[2])
    if minimum is None or maximum is None or minimum == maximum:
        return None
    fit = _fit(
        [call.values],
        context_ids,
        targets,
        True,
        MAX_COEFF_NUMERATOR,
        MAX_COEFF_DENOMINATOR,
    )
    if fit is None:
        return None
    coefficients, intercept = fit
    coefficient = coefficients[0]
    if intercept == 0:
        return None
    ratio = coefficient / intercept
    endpoints = (
        ("0", minimum),
        ("100", maximum),
    )
    matched = [
        (endpoint, value)
        for endpoint, value in endpoints
        if _association_close(float(ratio), float(value))
    ]
    if len(matched) != 1:
        return None
    endpoint, _value = matched[0]
    constant: Node = (
        ("num", intercept) if intercept > 0 else ("neg", ("num", -intercept))
    )
    node: Node = ("add", [constant, _scaled(coefficient, _call_node(call, None))])
    for context_id in context_ids:
        actual = float(intercept) + float(coefficient) * call.values[context_id]
        if not _association_close(targets[context_id], actual):
            return None
    try:
        text = _render(node, render_call)
    except Unrepresentable:
        return None
    return Resolution(
        True,
        None,
        expression=text,
        detail=f"getHateMultiplier at hate {endpoint}",
        depth=_node_depth(node),
        checked=len(context_ids),
        calls=[
            {
                "fn": call.fn,
                "args": list(call.args),
                "source": call.source,
                "line": call.line,
            }
        ],
        candidate=text,
    )


# ---------------------------------------------------------------------------
# False-fit guard for expression synthesis (Phase 11 P11-2)
#
# Two grid-only coincidences must never become an ``ok`` annotation without an
# exact source-reviewed row:
#
# * an affine fit whose target only moves in the reference contexts
#   (``<talent>:ref-<other_talent>-0/5``), where a call happens to recover the
#   referenced talent level at the two endpoints (``T_STEAMGUN_TURRET:2``:
#   ``10 * {{ctwd|1|1.5}} - 10`` reproduces ``getTalentLevel(T_DEPLOY_TURRET)``
#   only at Deploy Turret levels 0 and 5; the source at
#   ``game/addons/tome-orcs/tome-orcs/data/talents/steam/turrets.lua:240-242``
#   prints that level directly);
# * a scaled ``combatTalentScale`` term whose call has a proportional recorded
#   sibling (``{{cts|0.2|1|0.75}}`` and ``{{cts|2|10|0.75}}`` in
#   ``game/modules/tome/data/talents/gifts/summon-melee.lua:114-115,343-344``
#   and ``summon-utility.lua:253-255``).  The grid cannot tell which call the
#   source used, so a coefficient reassigned into the other call must fail
#   closed instead of emitting a rescaled argument list.
#
# The guard is deliberately about the fit shape, not a guessed source formula.
# Exact reviewed rows in ``wiki.py`` are the only route that may still emit
# those slots, and foreign ids/reasons/shapes keep their prior fail-closed path.


def _is_reference_context(context_id: str) -> bool:
    return context_id.startswith("ref-") or ":ref-" in context_id


def _scaled_call_keys(node: Node, scaled: bool = False) -> set[tuple]:
    """Return call keys multiplied by a numeric factor other than +/-1."""
    kind = node[0]
    if kind == "call":
        return {node[1]} if scaled else set()
    if kind == "num" or kind == "atom":
        return set()
    if kind == "mul":
        children = node[1]
        nonunit = any(
            child[0] == "num" and abs(child[1]) != 1 for child in children
        )
        found: set[tuple] = set()
        for child in children:
            found.update(_scaled_call_keys(child, scaled or nonunit))
        return found
    if kind in ("add", "min", "max"):
        found = set()
        for child in node[1]:
            found.update(_scaled_call_keys(child, scaled))
        return found
    if kind == "div":
        denominator_is_num = node[2][0] == "num"
        denominator_nonunit = (
            denominator_is_num and abs(node[2][1]) != 1
        )
        # A non-unit numeric denominator scales the numerator, and any call in
        # a non-numeric denominator (``num / call`` or ``call / call``) is a
        # reciprocal/ratio coefficient that can be reassigned across
        # proportional sibling calls.  Mark both sides when the denominator is
        # not a unit literal.
        numerator_scaled = (
            scaled or denominator_nonunit or not denominator_is_num
        )
        found = _scaled_call_keys(node[1], numerator_scaled)
        found.update(
            _scaled_call_keys(
                node[2], scaled or not denominator_is_num
            )
        )
        return found
    if kind in ("neg", "floor", "ceil", "sqrt"):
        return _scaled_call_keys(node[1], scaled)
    return set()


def _values_proportional(
    left: Mapping[str, float],
    right: Mapping[str, float],
    context_ids: Sequence[str],
) -> bool:
    """True when two call series differ by one non-unit constant factor."""
    ratio: float | None = None
    for context_id in context_ids:
        left_value = left[context_id]
        right_value = right[context_id]
        if abs(left_value) <= TOLERANCE or abs(right_value) <= TOLERANCE:
            if abs(left_value - right_value) > TOLERANCE:
                return False
            continue
        current = left_value / right_value
        if ratio is None:
            ratio = current
        elif abs(current - ratio) > 1e-9 * max(1.0, abs(current), abs(ratio)):
            return False
    if ratio is None or abs(ratio) <= 1e-9:
        return False
    return abs(ratio - 1.0) > 1e-9


def _false_fit_rejection(
    chosen: Candidate,
    series: Sequence[CallSeries],
    context_ids: Sequence[str],
    targets: Mapping[str, float],
) -> Resolution | None:
    """Return a fail-closed resolution when ``chosen`` has a false-fit shape."""
    reference_ids = [
        context_id for context_id in context_ids if _is_reference_context(context_id)
    ]
    other_ids = [
        context_id for context_id in context_ids if context_id not in reference_ids
    ]
    if reference_ids and other_ids:
        other_values = {round(targets[context_id], 9) for context_id in other_ids}
        reference_values = {
            round(targets[context_id], 9) for context_id in reference_ids
        }
        call_flat_outside = all(
            len({round(call.values[context_id], 9) for context_id in other_ids}) == 1
            for call in chosen.calls
        )
        if (
            len(other_values) == 1
            and len(reference_values) > 1
            and call_flat_outside
        ):
            return Resolution(
                False,
                REASON_UNVERIFIED,
                detail=(
                    "expression fit only varies in reference/endpoint contexts; "
                    "fail closed instead of emitting a coincidental formula"
                ),
                checked=len(context_ids),
                calls=[
                    {
                        "fn": call.fn,
                        "args": list(call.args),
                        "source": call.source,
                        "line": call.line,
                    }
                    for call in chosen.calls
                ],
                atoms=list(chosen.atoms),
                candidate=chosen.text,
            )

    scaled_keys = _scaled_call_keys(chosen.node)
    if scaled_keys:
        for key in scaled_keys:
            call = next(
                (item for item in series if item.key == key),
                None,
            )
            if call is None or call.fn != "combatTalentScale":
                continue
            for sibling in series:
                if sibling.key == call.key or sibling.fn != call.fn:
                    continue
                if not _values_proportional(
                    call.values, sibling.values, context_ids
                ):
                    continue
                return Resolution(
                    False,
                    REASON_UNVERIFIED,
                    detail=(
                        "expression fit reassigns combatTalentScale arguments or "
                        "coefficients across proportional recorded calls; "
                        "fail closed instead of emitting a rescaled call"
                    ),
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
    return None


# ---------------------------------------------------------------------------
# Public entry point


def _constant_max_life_rejection(
    slot: Mapping[str, Any],
    chosen: Candidate | None,
    atom_values: Mapping[str, Mapping[str, float]],
    context_ids: Sequence[str],
) -> Resolution | None:
    """Fail closed on a constant-grid ``Max Life`` product without review.

    With one fixed ``max_life`` value, ``Max Life * c`` is indistinguishable
    from a baked constant ``400 * c``.  The named atom is only safe for the
    source-audited slots above; any other shape keeps the slot sampled rather
    than emitting a spurious ``Max Life`` multiplier.
    """
    if chosen is None or "max_life" not in chosen.atoms:
        return None
    slot_id = str(slot.get("slot_id") or "")
    if slot_id in CONSTANT_GRID_MAX_LIFE_SLOTS:
        return None
    values = atom_values.get("max_life") or {}
    grid = [float(values[context_id]) for context_id in context_ids if context_id in values]
    if len(grid) != len(context_ids) or not grid:
        return None
    scale = max(1.0, max(abs(value) for value in grid))
    if max(grid) - min(grid) > TOLERANCE * scale:
        return None
    return Resolution(
        False,
        REASON_UNVERIFIED,
        detail=(
            "Max Life is constant on the discovery grid; an unproven "
            "Max Life product cannot be distinguished from a baked "
            "coefficient"
        ),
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


def resolve(
    slot: Mapping[str, Any],
    row: Mapping[str, Any],
    contexts: Mapping[str, Mapping[str, Any]] | None,
    *,
    render_call: Callable[[str, tuple], str | None] | None = None,
    render_x_call: Callable[[str, tuple, str], str | None] | None = None,
    render_template_call: Callable[[str, Sequence[Any]], str | None] | None = None,
    render_folded_call: Callable[[str, tuple, Fraction], str | None] | None = None,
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
        if value is None or not math.isfinite(value):
            return Resolution(
                False,
                REASON_UNVERIFIED,
                detail="non-finite argument",
                checked=len(context_ids),
            )
        targets[context_id] = value

    # A known context-only source form is deliberately gated behind
    # ``allow_no_call``.  Return that verdict before the generic searches: the
    # fit cannot beat a cited source, and running it first only repeats the
    # retry path that verify_expression already performs.
    slot_id = str(slot.get("slot_id") or "")
    if (
        not allow_no_call
        and slot_id in SOURCE_FAITHFUL_FORMS
        and not _has_attributed_call(slot)
    ):
        return Resolution(
            False,
            REASON_NO_CALL,
            detail=f"known source form {SOURCE_FAITHFUL_FORMS[slot_id][0]} needs the context-only gate",
            checked=len(context_ids),
        )

    # A known source expression outranks the fit: the fit may find a simpler
    # formula that only coincides on the recorded grid.  This path is still
    # call-free and full-grid, so it keeps the same gate as context-only math.
    if allow_no_call and not _has_attributed_call(slot):
        source_resolution = _source_faithful_resolution(
            slot, contexts, context_ids, targets
        )
        if source_resolution is not None:
            return source_resolution

    series = call_series(row, context_ids, accept_call)
    attributed = _has_attributed_call(slot)
    recorded_calls = any(calls_by_context.get(context_id) for context_id in context_ids)
    if (
        not series
        and recorded_calls
        and not attributed
        and not (allow_no_call and not attributed)
    ):
        # Conservative: unaligned context calls keep the slot sampled.  The
        # context-only path is still allowed to try the closed math family,
        # because the slot itself has no attributed call; the same guard still
        # applies when the caller did not opt into no-call emission.
        return Resolution(
            False,
            REASON_NO_CALL,
            detail="no recorded call in the slot's contexts",
            checked=len(context_ids),
        )

    # Closed, cited forms that the generic fit cannot represent.  Each returns
    # ``None`` when the slot is not its business and an unverified resolution
    # when it is but the grid does not verify, so a failed form never falls
    # through to a simpler expression.
    named_input = _named_input_resolution(
        slot,
        series,
        row,
        contexts,
        context_ids,
        targets,
        render_x_call,
    )
    if named_input is not None:
        return named_input
    stat_arguments = _stat_argument_resolution(
        slot,
        series,
        row,
        contexts,
        context_ids,
        targets,
        render_template_call,
    )
    if stat_arguments is not None:
        return stat_arguments
    x_expression = _x_call_resolution(
        slot,
        series,
        row,
        contexts,
        context_ids,
        targets,
        render_x_call,
    )
    if x_expression is not None:
        return x_expression

    atom_by_context = {
        context_id: _context_atoms(contexts[context_id]) for context_id in context_ids
    }
    atom_ids = sorted(set.intersection(*[set(item) for item in atom_by_context.values()]))
    # Helper atoms are resolved by their own expansion below.  Keeping them out
    # of the ordinary search means a talent that happens to read paradox cannot
    # change a slot that does not use the helper.
    atom_ids = [atom_id for atom_id in atom_ids if atom_id not in HELPER_ATOM_IDS]
    atom_labels = {
        atom_id: atom_by_context[context_ids[0]][atom_id][0] for atom_id in atom_ids
    }
    atom_values = {
        atom_id: {
            context_id: atom_by_context[context_id][atom_id][1] for context_id in context_ids
        }
        for atom_id in atom_ids
    }

    extension_resolution = None

    # A damage template that carries a paradox spellpower override cannot encode
    # the override numerically; the wiki convention is the ``PM`` superscript.
    # Only calls whose arguments actually move between contexts need the label
    # here: the stable-argument path still uses the ordinary template spelling.
    paradox_label_args = set()
    if "paradox" in set(slot.get("depends_on") or []):
        for item in series:
            if (
                item.fn == "combatTalentSpellDamage"
                and len(item.args) >= 3
                and not (
                    isinstance(item.args[2], Mapping) and item.args[2].get("__nil")
                )
                and not item.stable_args
            ):
                paradox_label_args.add((item.fn, item.args))

    def render(fn: str, args: tuple) -> str:
        if render_call is not None:
            text = render_call(fn, args)
            if text is None:
                raise Unrepresentable(f"{fn} has no wiki template")
            if (fn, args) in paradox_label_args and text.endswith("}}"):
                text = text[:-2] + "|PM}}"
            return text
        raise Unrepresentable("no call renderer")

    call_source_resolution = _call_source_resolution(
        slot,
        series,
        contexts,
        context_ids,
        targets,
        render_call=render_call or render,
    )
    if call_source_resolution is not None:
        return call_source_resolution

    extension_resolution = _extension_resolution(
        slot,
        row,
        contexts,
        context_ids,
        targets,
        series,
        render_call=render,
        root=source_root,
    )
    if extension_resolution is not None:
        if extension_resolution.verified:
            return extension_resolution
        # A missing paradox pair or an active Extension is a fail-closed helper
        # reason: the slot records that it reads paradox, so no other path may
        # silently substitute a formula.
        return extension_resolution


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
    context_chosen, context_ambiguous = _unique(context_only)
    if not context_only and allow_no_call and not attributed:
        # No ordinary linear/atom shape explains the value.  Try the closed
        # math family (clamp/round/sqrt) before giving up.  A value that a
        # recorded call already explains under an allowed rounding/clamp is
        # call-backed, so the context-only family fails closed.
        if not _call_explains(series, context_ids, targets):
            math_chosen, math_ambiguous = _unique(
                _math_candidates(
                    atom_ids, atom_labels, atom_values, context_ids, targets
                )
            )
            if math_chosen is not None:
                context_chosen = math_chosen
            elif math_ambiguous:
                context_ambiguous = True
    if context_chosen is not None and not attributed:
        if allow_no_call:
            false_fit = _false_fit_rejection(
                context_chosen, series, context_ids, targets
            )
            if false_fit is not None:
                return false_fit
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
        render_folded_call=render_folded_call,
    )
    chosen, ambiguous = _unique(bounded)
    if chosen is not None:
        false_fit = _false_fit_rejection(chosen, series, context_ids, targets)
        if false_fit is not None:
            return false_fit
        max_life_rejection = _constant_max_life_rejection(
            slot, chosen, atom_values, context_ids
        )
        if max_life_rejection is not None:
            return max_life_rejection
        guarded = _helper_guard(chosen.calls, source_root)
        if guarded is not None:
            state, fn, detail = guarded
            if state == "helper":
                if detail == "getHateMultiplier":
                    expanded = _hate_endpoint_resolution(
                        chosen, context_ids, targets, render, source_root
                    )
                    if expanded is not None and expanded.verified:
                        return expanded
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

    if chosen is None:
        # The bounded grammar had nothing.  Try the extended call shapes, first
        # without divisions (Bone Armour/Mitosis/Venomous Strike), then with them
        # (Command Breathe) only if the cheaper pass found no unique fit.
        extended_chosen = None
        for include_divisors in (False, True):
            extended = _extended_candidates(
                series,
                atom_ids,
                atom_labels,
                atom_values,
                context_ids,
                targets,
                render,
                include_divisors,
                True,
            )
            extended_chosen, _extended_ambiguous = _unique(extended)
            if extended_chosen is not None:
                break
        if extended_chosen is not None:
            false_fit = _false_fit_rejection(
                extended_chosen, series, context_ids, targets
            )
            if false_fit is not None:
                return false_fit
            max_life_rejection = _constant_max_life_rejection(
                slot, extended_chosen, atom_values, context_ids
            )
            if max_life_rejection is not None:
                return max_life_rejection
            # A call-backed extension must not pre-empt the context-only retry
            # that verify_expression performs for an unattributed slot.  If the
            # closed math family already explains the grid uniquely, keep that
            # path (it is the one the baseline emits) and report no call.
            if not allow_no_call and not attributed and not _call_explains(
                series, context_ids, targets
            ):
                math_chosen, _math_ambiguous = _unique(
                    _math_candidates(
                        atom_ids, atom_labels, atom_values, context_ids, targets
                    )
                )
                if math_chosen is not None:
                    return Resolution(
                        False,
                        REASON_NO_CALL,
                        detail=f"context inputs alone verify: {math_chosen.text}",
                        checked=len(context_ids),
                        atoms=list(math_chosen.atoms),
                        candidate=math_chosen.text,
                    )
            guarded = _helper_guard(extended_chosen.calls, source_root)
            if guarded is not None:
                state, fn, detail = guarded
                if state == "helper":
                    if detail == "getHateMultiplier":
                        expanded = _hate_endpoint_resolution(
                            extended_chosen, context_ids, targets, render, source_root
                        )
                        if expanded is not None and expanded.verified:
                            return expanded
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
                        {"fn": item.fn, "args": list(item.args)}
                        for item in extended_chosen.calls
                    ],
                    atoms=list(extended_chosen.atoms),
                    candidate=extended_chosen.text,
                )
            return Resolution(
                True,
                None,
                expression=extended_chosen.text,
                depth=extended_chosen.depth,
                checked=len(context_ids),
                calls=[
                    {
                        "fn": item.fn,
                        "args": list(item.args),
                        "source": item.source,
                        "line": item.line,
                    }
                    for item in extended_chosen.calls
                ],
                atoms=list(extended_chosen.atoms),
                candidate=extended_chosen.text,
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
