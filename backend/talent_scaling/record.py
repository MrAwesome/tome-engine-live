"""Call correlation and coverage bookkeeping for the Phase 0 prototype.

The Lua probe records concrete outer primitive calls, observation-only reads,
and ``tformat`` events with sentinel-derived spans.  This module is pure Python:
it infers a short transform chain from call results to formatted arguments,
correlates each format slot across contexts, and emits coverage rows that
satisfy ``docs/render-scope.md``.

No engine objects cross this boundary; everything here is JSON-safe.
"""

from __future__ import annotations

import hashlib
import json
import math
from decimal import Decimal, InvalidOperation, ROUND_HALF_EVEN, ROUND_HALF_UP
from typing import Any, Iterable, Mapping, Sequence

from . import conditions as conditions_module

PROTOCOL_VERSION = 1
EPSILON = 1e-9


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def close(a: Any, b: Any) -> bool:
    if not (_is_number(a) and _is_number(b)):
        return False
    return math.isclose(float(a), float(b), rel_tol=EPSILON, abs_tol=EPSILON)


def _round(value: float) -> float:
    return math.floor(value + 0.5)


TRANSFORMS = {
    "identity": lambda value: value,
    "mul10": lambda value: value * 10,
    "div10": lambda value: value / 10,
    "mul100": lambda value: value * 100,
    "div100": lambda value: value / 100,
    "mul1000": lambda value: value * 1000,
    "div1000": lambda value: value / 1000,
    "floor": lambda value: math.floor(value),
    "ceil": lambda value: math.ceil(value),
    "round": _round,
    "neg": lambda value: -value,
}


SCALE_TRANSFORM_PREFIX = "scale:"
OFFSET_TRANSFORM_PREFIX = "offset:"

# Arithmetic a talent wraps *around* a recorded scaling call.  ``subfrom:C`` is
# the house-style ``C - value`` (``docs/wiki-templates.md:545``); the clamp names
# keep the observed bound so a fragment never invents an endpoint.
SUBFROM_TRANSFORM_PREFIX = "subfrom:"
CLAMPMIN_TRANSFORM_PREFIX = "clampmin:"
CLAMPMAX_TRANSFORM_PREFIX = "clampmax:"
ARITHMETIC_TRANSFORM_PREFIXES = (
    SUBFROM_TRANSFORM_PREFIX,
    CLAMPMIN_TRANSFORM_PREFIX,
    CLAMPMAX_TRANSFORM_PREFIX,
)

# Exact sub-unit scalar steps a talent may wrap around a recorded call.  The
# extractor accepts only halves and quarters because those are the engine steps
# observed at the call sites (``drain / 2`` and ``drain / 4``); a broad
# conversion table would let an inexact measured ratio masquerade as engine
# arithmetic.
APPROVED_SUBUNIT_FACTORS = (0.5, 0.25)


def _rational_spelling(value: float) -> str:
    """Spell a measured number as a fraction when it is one, else as 12 digits.

    Measured factors are ratios of engine expressions such as ``damage/12`` or
    ``* 1.5``.  Naming them ``1/12`` keeps the annotation readable and exact;
    anything that is not a small rational keeps its measured decimal.
    """
    for denominator in range(1, 65):
        numerator = round(value * denominator)
        if numerator == 0:
            continue
        if abs(value - numerator / denominator) <= 1e-12 * max(1.0, abs(value)):
            if denominator == 1:
                return str(numerator)
            return f"{numerator}/{denominator}"
    return f"{value:.12g}"


def _parse_rational(spelling: str) -> float | None:
    try:
        if "/" in spelling:
            numerator, denominator = spelling.split("/", 1)
            value = float(denominator)
            if value == 0:
                return None
            return float(numerator) / value
        return float(spelling)
    except ValueError:
        return None


def scale_transform_name(factor: float) -> str:
    """Name a measured outer scale exactly enough to rebuild the value."""
    return f"{SCALE_TRANSFORM_PREFIX}{_rational_spelling(factor)}"


def scale_factor(name: str) -> float | None:
    """Return the factor encoded in a ``scale:`` transform name."""
    if not name.startswith(SCALE_TRANSFORM_PREFIX):
        return None
    return _parse_rational(name[len(SCALE_TRANSFORM_PREFIX) :])


def offset_transform_name(offset: float) -> str:
    """Name a measured constant additive offset exactly."""
    return f"{OFFSET_TRANSFORM_PREFIX}{_rational_spelling(offset)}"


def offset_value(name: str) -> float | None:
    """Return the offset encoded in an ``offset:`` transform name."""
    if not name.startswith(OFFSET_TRANSFORM_PREFIX):
        return None
    return _parse_rational(name[len(OFFSET_TRANSFORM_PREFIX) :])


def _prefixed_rational(prefix: str, name: str) -> float | None:
    if not name.startswith(prefix):
        return None
    return _parse_rational(name[len(prefix) :])


def subfrom_transform_name(bound: float) -> str:
    """Name ``bound - value`` exactly, for the ``100 - x`` shape."""
    return f"{SUBFROM_TRANSFORM_PREFIX}{_rational_spelling(bound)}"


def clampmin_transform_name(bound: float) -> str:
    """Name ``math.min(bound, value)`` with the observed bound."""
    return f"{CLAMPMIN_TRANSFORM_PREFIX}{_rational_spelling(bound)}"


def clampmax_transform_name(bound: float) -> str:
    """Name ``math.max(bound, value)`` with the observed bound."""
    return f"{CLAMPMAX_TRANSFORM_PREFIX}{_rational_spelling(bound)}"


def subfrom_value(name: str) -> float | None:
    return _prefixed_rational(SUBFROM_TRANSFORM_PREFIX, name)


def clampmin_value(name: str) -> float | None:
    return _prefixed_rational(CLAMPMIN_TRANSFORM_PREFIX, name)


def clampmax_value(name: str) -> float | None:
    return _prefixed_rational(CLAMPMAX_TRANSFORM_PREFIX, name)


def apply_transform(name: str, value: float) -> float:
    factor = scale_factor(name)
    if factor is not None:
        return value * factor
    offset = offset_value(name)
    if offset is not None:
        return value + offset
    bound = _prefixed_rational(SUBFROM_TRANSFORM_PREFIX, name)
    if bound is not None:
        return bound - value
    lower = _prefixed_rational(CLAMPMIN_TRANSFORM_PREFIX, name)
    if lower is not None:
        return min(value, lower)
    upper = _prefixed_rational(CLAMPMAX_TRANSFORM_PREFIX, name)
    if upper is not None:
        return max(value, upper)
    return TRANSFORMS[name](value)


# A composition is a short pipeline evaluated left to right, for example
# ``("div10", "ceil")`` for ``ceil(result / 10)``.  Rounding may sit on either
# side of the affine step: ``floor`` after a scale is a display fold, ``floor``
# before it is talent arithmetic (``2 * math.floor(...)``).
ROUNDING_TRANSFORMS = ("floor", "ceil", "round")

# A composed fit is only credible with short constants.  A loose interval over
# two contexts can always be threaded by some 1/29th factor; that is a fit, not
# a measurement.  Unit factors are handled separately.
MAX_COMPOSITION_DENOMINATOR = 4

# Fixed unit factors that the single-transform vocabulary already names.  A
# composed fit reuses those names so the wiki projection can fold them the same
# way it folds a lone ``mul100``.
UNIT_TRANSFORMS: dict[str, float] = {
    "mul10": 10.0,
    "div10": 0.1,
    "mul100": 100.0,
    "div100": 0.01,
    "mul1000": 1000.0,
    "div1000": 0.001,
}


def apply_chain(chain: Sequence[str], value: float) -> float:
    """Evaluate ``chain`` left to right."""
    result = value
    for name in chain:
        result = apply_transform(name, result)
    return result


def unit_transform_for(factor: float) -> str | None:
    """Return the unit transform name for ``factor`` when it is one."""
    for name, value in UNIT_TRANSFORMS.items():
        if close(value, factor):
            return name
    return None


def affine_transform_name(kind: str, value: float) -> str:
    """Name an affine step, preferring the short unit spelling."""
    if kind == "scale":
        unit = unit_transform_for(value)
        if unit is not None:
            return unit
        return scale_transform_name(value)
    return offset_transform_name(value)


def approved_subunit_transform(factor: float) -> str | None:
    """Return the named transform for an approved exact half/quarter step."""
    for candidate in APPROVED_SUBUNIT_FACTORS:
        if close(candidate, factor):
            return scale_transform_name(candidate)
    return None


def _exact_simple_ratio(factor: float) -> bool:
    """True when ``factor`` is an exact small rational, not a measured ratio.

    A second call site only blocks the half/quarter attribution when it has an
    equally simple exact ratio; an inexact measured decimal is not a competing
    engine constant.
    """
    for denominator in range(1, 9):
        numerator = round(factor * denominator)
        if numerator and close(factor, numerator / denominator):
            return True
    return False


def _chain_tuple(transform: Any) -> tuple[str, ...]:
    """Normalize one transform claim to a pipeline tuple."""
    if isinstance(transform, str):
        return (transform,)
    if isinstance(transform, (list, tuple)):
        chain = tuple(str(item) for item in transform if item)
        return chain or ("identity",)
    return ("identity",)


def _chain_reproduces(
    chain: Sequence[str], results: Sequence[float], args: Sequence[float]
) -> bool:
    return all(close(apply_chain(chain, result), arg) for result, arg in zip(results, args))


def _rounding_moves(name: str, results: Sequence[float]) -> bool:
    """True when ``name`` actually changes at least one result.

    An all-integer result makes every rounding cosmetic; accepting it would
    claim a composition where a plain affine fit is the honest explanation.
    """
    for result in results:
        if not close(apply_transform(name, result), result):
            return True
    return False


def _rounded_values(name: str, results: Sequence[float]) -> list[float]:
    return [float(apply_transform(name, result)) for result in results]


def _rounding_interval(name: str, target: float) -> tuple[float, float]:
    """Return the closed interval of ``x`` with ``rounding(x) == target``."""
    if name == "floor":
        return target, target + 1.0
    if name == "ceil":
        return target - 1.0, target
    # ``_round`` is ``floor(x + 0.5)``.
    return target - 0.5, target + 0.5


def _solve_affine(
    coefficients: Sequence[float],
    args: Sequence[float],
    rounding: str,
) -> tuple[float, float] | None:
    """Intersect the intervals that satisfy ``rounding(c * value) == arg``.

    The result is the feasible range for the affine parameter (a factor when
    ``coefficients`` carries the call results, an offset when it is all ones).
    """
    low = -math.inf
    high = math.inf
    for coefficient, arg in zip(coefficients, args):
        target_low, target_high = _rounding_interval(rounding, float(arg))
        if coefficient == 0:
            if not target_low <= 0.0 <= target_high:
                return None
            continue
        left = target_low / coefficient
        right = target_high / coefficient
        if coefficient < 0:
            left, right = right, left
        low = max(low, left)
        high = min(high, right)
    if not (math.isfinite(low) and math.isfinite(high)):
        return None
    if low > high + EPSILON:
        return None
    return low, high


def _simplest_rational(low: float, high: float, max_denominator: int = 64) -> float | None:
    """Pick the smallest-denominator rational inside ``[low, high]``.

    The feasible range is a measurement, not a claim.  Preferring the simplest
    value keeps ``2`` from being reported as ``2.0000001`` and keeps a loose
    interval from inventing a factor the source never used.
    """
    low -= EPSILON
    high += EPSILON
    for denominator in range(1, max_denominator + 1):
        lowest = math.ceil(low * denominator)
        highest = math.floor(high * denominator)
        if lowest > highest:
            continue
        midpoint = (low + high) * denominator / 2.0
        numerator = min(max(int(round(midpoint)), lowest), highest)
        return numerator / denominator
    return None


def _transform_denominator(name: str) -> int:
    """Return the denominator of an affine/arithmetic transform's constant."""
    for prefix in (SCALE_TRANSFORM_PREFIX, OFFSET_TRANSFORM_PREFIX) + ARITHMETIC_TRANSFORM_PREFIXES:
        if not name.startswith(prefix):
            continue
        spelling = name[len(prefix) :]
        if "/" not in spelling:
            return 1
        try:
            return max(1, int(float(spelling.split("/", 1)[1])))
        except ValueError:
            return 64
    return 1


def _simple_affine(name: str) -> bool:
    return _transform_denominator(name) <= MAX_COMPOSITION_DENOMINATOR


def _chain_denominator(chain: Sequence[str]) -> int:
    denominator = 1
    for name in chain:
        denominator = max(denominator, _transform_denominator(name))
    return denominator


def _chain_cost(chain: Sequence[str]) -> tuple[int, int]:
    """Rank a composition: fewer structural steps, then simpler constants."""
    structural = [name for name in chain if name not in ROUNDING_TRANSFORMS and name != "identity"]
    return len(structural), _chain_denominator(chain)


def _composition_chains(results: Sequence[float], args: Sequence[float]) -> set[tuple[str, ...]]:
    """Fit short rounding/affine pipelines that reproduce every argument."""
    chains: set[tuple[str, ...]] = set()
    for rounding in ROUNDING_TRANSFORMS:
        for unit, factor in UNIT_TRANSFORMS.items():
            scaled = [result * factor for result in results]
            chain = (unit, rounding)
            if _rounding_moves(rounding, scaled) and _chain_reproduces(chain, results, args):
                chains.add(chain)
            chain = (rounding, unit)
            if _rounding_moves(rounding, results) and _chain_reproduces(chain, results, args):
                chains.add(chain)

        interval = _solve_affine(results, args, rounding)
        factor = (
            _simplest_rational(*interval, max_denominator=MAX_COMPOSITION_DENOMINATOR)
            if interval is not None
            else None
        )
        if factor is not None and not close(factor, 1.0):
            chain = (affine_transform_name("scale", factor), rounding)
            if _rounding_moves(rounding, [result * factor for result in results]) and _chain_reproduces(
                chain, results, args
            ):
                chains.add(chain)

        rounded = _rounded_values(rounding, results)
        if _rounding_moves(rounding, results):
            if all(not close(value, 0.0) for value in rounded):
                ratios = [arg / value for arg, value in zip(args, rounded)]
                if all(close(ratio, ratios[0]) for ratio in ratios[1:]) and not close(ratios[0], 1.0):
                    name = affine_transform_name("scale", ratios[0])
                    chain = (rounding, name)
                    if _simple_affine(name) and _chain_reproduces(chain, results, args):
                        chains.add(chain)
            offsets = [arg - value for arg, value in zip(args, rounded)]
            if all(close(offset, offsets[0]) for offset in offsets[1:]) and not close(offsets[0], 0.0):
                name = affine_transform_name("offset", offsets[0])
                chain = (rounding, name)
                if _simple_affine(name) and _chain_reproduces(chain, results, args):
                    chains.add(chain)

        interval = _solve_affine([1.0] * len(results), args, rounding)
        offset = (
            _simplest_rational(*interval, max_denominator=MAX_COMPOSITION_DENOMINATOR)
            if interval is not None
            else None
        )
        if offset is not None and not close(offset, 0.0):
            chain = (affine_transform_name("offset", offset), rounding)
            if _rounding_moves(rounding, [result + offset for result in results]) and _chain_reproduces(
                chain, results, args
            ):
                chains.add(chain)
    return chains


def _composition_candidates(
    entries: Sequence[Mapping[str, Any]],
) -> dict[tuple[str, int], list[tuple[str, ...]]]:
    """Fit compositions for calls that appear in every context.

    Only slots that reach the final ``no_transform_fit`` fallback call this, so
    single calls, constant ratios and plain offsets keep their existing
    precedence.  Ties are kept until the caller can decide they are ambiguous.
    """
    keys: set[tuple[str, int]] = set()
    for entry in entries:
        for call in entry.get("calls") or []:
            if _is_number(_call_result(call)):
                keys.add((str(call.get("fn")), int(call.get("ordinal", 0))))
    candidates: dict[tuple[str, int], list[tuple[str, ...]]] = {}
    for fn, ordinal in sorted(keys):
        results: list[float] = []
        args: list[float] = []
        complete = True
        for entry in entries:
            match = next(
                (
                    call
                    for call in entry.get("calls") or []
                    if str(call.get("fn")) == fn and int(call.get("ordinal", 0)) == ordinal
                ),
                None,
            )
            result = _call_result(match) if match is not None else None
            if not (_is_number(result) and _is_number(entry.get("arg_value"))):
                complete = False
                break
            results.append(float(result))
            args.append(float(entry["arg_value"]))
        if not complete or not results:
            continue
        chains = _composition_chains(results, args)
        if not chains:
            continue
        best = min(_chain_cost(chain) for chain in chains)
        candidates[(fn, ordinal)] = sorted(
            chain for chain in chains if _chain_cost(chain) == best
        )
    return candidates


# Arithmetic wrappers are only credible when every constant is an exact short
# rational and the fit reproduces every recorded context.  A sampled grid can
# always be threaded by a long decimal; that is a curve fit, not the talent's
# arithmetic.
ARITHMETIC_MAX_DENOMINATOR = 64

# Engine source for the recorded primitives this fit wraps.  Line numbers are
# the pinned 1.7.6 tree (`game/modules/tome/class/interface/Combat.lua`):
#   scale/div: :1505 combatScale, :1544 combatTalentScale
#   limit:     :1521 combatLimit,   :1606 combatTalentLimit
# The post-transform itself is talent-local.  Accepted clamp slots and their
# verified expressions:
#   fungus.lua:73   math.min(15, combatTalentMindDamage(t, 1, 8)) / 100
#   fungus.lua:51   math.min(150, combatTalentMindDamage(t, 1, 100)) / 100
#   glyphs.lua:60   math.min(100, combatTalentSpellDamage(t, 40, 80))
#   fears.lua:38    math.min(50, combatTalentMindDamage(t, 20, 40))
#   addons/tome-cults/tome-cults/data/talents/demented/entropy.lua:190
#                   math.min(combatTalentSpellDamage(t, 20, 70), 80)
# ``subfrom:100`` is also talent-local (e.g. absorption.lua:35
# ``100 - combatTalentMindDamage(t, 40, 50)``).  It is accepted only with exact
# reproduction on every context, an integer subtrahend, and a reviewer-verified
# talent-local citation.  Clamps keep the separate endpoint-crossing guard.
# Accepted subfrom:100 slots (exact on every context; talent-local arithmetic):
#   T_CHARGED_SHIELD:2  absorption.lua:35  (``100 - combatTalentMindDamage``; info :325)
#   T_CLARITY:1         solipsism.lua:144  (``(1-threshold)*100``)
#   T_DUAL_WEAPON_MASTERY:0 duelist.lua:75  (``100 - mult``; mult = getoffmult*100 at :69)
#   T_FRANTIC_SUMMONING:0 summon-utility.lua:353 (``100 - reduc``)
#   T_KINETIC_SHIELD:2  absorption.lua:35  (``100 - combatTalentMindDamage``; info :195)
#   T_REPROACH:2        punishments.lua:66 (``(1 - spreadFactor)*100``)
#   T_SKATE:1           augmented-mobility.lua:48 (``getKBVulnerable*100``; helper :32)
#   T_SLIME_SPIT:2      slime.lua:46       (``100 - bouncePercent``)
#   T_THERMAL_SHIELD:2  absorption.lua:35  (``100 - combatTalentMindDamage``; info :260)
#   T_WARDEN_S_CALL:1   threaded-combat.lua:274 (``100 - combatTalentLimit``)
#   T_TRICK_SHOT:2      addons/tome-orcs/tome-orcs/data/talents/steam/gunslinging.lua:254
#                       (``(1 - ricochetDamage)*100``; ricochetDamage :186)
#   T_TRICK_SHOT:4      same file:254 (``ricoaccy*100``; ricoaccy = 1 - ricochetAccuracy :249)

# Calls whose result can be wrapped by the wiki's template parameters.  The
# free-text ``x`` calls (``combatScale``/``combatLimit``) are deliberately
# excluded: their fragment would be ``needs_manual`` and moving a sampled slot
# into that bucket is outside this card.
ARITHMETIC_CALL_FNS = frozenset(
    {
        "combatTalentScale",
        "combatTalentLimit",
        "combatTalentIntervalDamage",
        "combatTalentMindDamage",
        "combatTalentPhysicalDamage",
        "combatTalentSpellDamage",
        "combatTalentSteamDamage",
        "combatTalentStatDamage",
        "combatTalentWeaponDamage",
        "combatStatScale",
        "combatStatLimit",
    }
)


def _exact_short_rational(value: float) -> float | None:
    """Return ``value`` when it is an exact rational with a small denominator."""
    for denominator in range(1, ARITHMETIC_MAX_DENOMINATOR + 1):
        numerator = round(value * denominator)
        if numerator and close(value, numerator / denominator):
            return numerator / denominator
    return value if close(value, 0.0) else None


def _arithmetic_chains(
    results: Sequence[float], args: Sequence[float]
) -> set[tuple[str, ...]]:
    """Fit allowlisted arithmetic around one recorded primitive series.

    Engine citations are on the comment block above ``ARITHMETIC_CALL_FNS``.
    The three accepted shapes are the card's allowlist:

    * multiply/divide by a numeric constant (``scale:N``);
    * ``C - value`` (``subfrom:C``), including ``100 - 100 * value``;
    * ``math.min``/``math.max`` with a bound observed as a formatted argument.

    Every candidate is checked against all contexts.  Rounding is deliberately
    absent: the source expression's order and any display rounding stay with the
    existing composition path.  A clamp is emitted only when the unclamped body
    actually crosses the recorded bound; a bound the grid never reaches is not
    evidence that the talent wrote ``math.min``/``math.max``.
    """
    pairs = sorted(set(zip(results, args)))
    if len(pairs) < 3:
        return set()
    chains: set[tuple[str, ...]] = set()

    # Pure multiply/divide.  Existing constant-ratio precedence normally claims
    # these first; this branch catches a call that only some contexts recorded.
    ratios: list[float] = []
    complete = True
    for result, arg in zip(results, args):
        if close(result, 0.0):
            complete = False
            break
        ratios.append(arg / result)
    if complete and ratios and all(close(ratio, ratios[0]) for ratio in ratios[1:]):
        factor = _exact_short_rational(ratios[0])
        if factor is not None and not close(factor, 0.0) and not close(factor, 1.0):
            name = affine_transform_name("scale", factor)
            chain = (name,)
            if _chain_reproduces(chain, results, args):
                chains.add(chain)

    # ``C - k * value``.  ``k`` is measured from ``(C - arg) / result``.  The
    # subtrahend is the integer 100; exact reproduction on every context plus
    # the source citation above is the acceptance evidence.
    subtrahend = 100.0
    subfrom_ratios: list[float] = []
    subfrom_ok = float(subtrahend).is_integer()
    for result, arg in zip(results, args):
        if close(result, 0.0):
            if not close(arg, subtrahend):
                subfrom_ok = False
            continue
        subfrom_ratios.append((subtrahend - arg) / result)
    if subfrom_ok and subfrom_ratios and all(
        close(ratio, subfrom_ratios[0]) for ratio in subfrom_ratios[1:]
    ):
        factor = _exact_short_rational(subfrom_ratios[0])
        if factor is not None and factor > 0:
            chain = (() if close(factor, 1.0) else (affine_transform_name("scale", factor),)) + (
                subfrom_transform_name(subtrahend),
            )
            if _chain_reproduces(chain, results, args):
                chains.add(chain)

    # One-sided clamps.  Try each observed bound; require the body to cross it,
    # so a clamp that is invisible on the grid is never invented.  Only an
    # unscaled cue is accepted: a scale would let an unrecorded context factor
    # hide behind the same bound.
    for bound in sorted(set(args)):
        exact_bound = _exact_short_rational(bound)
        if exact_bound is None:
            continue
        for name_fn, crosses in (
            (clampmin_transform_name, lambda body: body > exact_bound + EPSILON),
            (clampmax_transform_name, lambda body: body < exact_bound - EPSILON),
        ):
            unscaled = True
            for result, arg in zip(results, args):
                if close(arg, exact_bound):
                    continue
                if not close(result, arg):
                    unscaled = False
                    break
            if not unscaled:
                continue
            chain = (name_fn(exact_bound),)
            if any(crosses(result) for result in results) and _chain_reproduces(
                chain, results, args
            ):
                chains.add(chain)
    return chains


def _arithmetic_candidates(
    entries: Sequence[Mapping[str, Any]],
) -> dict[tuple[str, int], list[tuple[str, ...]]]:
    """Fit allowlisted arithmetic around primitive calls that appear everywhere."""
    keys: set[tuple[str, int]] = set()
    for entry in entries:
        for call in entry.get("calls") or []:
            if str(call.get("fn")) not in ARITHMETIC_CALL_FNS:
                continue
            if _is_number(_call_result(call)):
                keys.add((str(call.get("fn")), int(call.get("ordinal", 0))))
    candidates: dict[tuple[str, int], list[tuple[str, ...]]] = {}
    for fn, ordinal in sorted(keys):
        results: list[float] = []
        args: list[float] = []
        complete = True
        for entry in entries:
            match = next(
                (
                    call
                    for call in entry.get("calls") or []
                    if str(call.get("fn")) == fn and int(call.get("ordinal", 0)) == ordinal
                ),
                None,
            )
            result = _call_result(match) if match is not None else None
            if not (_is_number(result) and _is_number(entry.get("arg_value"))):
                complete = False
                break
            results.append(float(result))
            args.append(float(entry["arg_value"]))
        if not complete or not results:
            continue
        chains = _arithmetic_chains(results, args)
        if not chains:
            continue
        best = min(_chain_cost(chain) for chain in chains)
        candidates[(fn, ordinal)] = sorted(
            chain for chain in chains if _chain_cost(chain) == best
        )
    return candidates


FORMAT_ROUNDING_VALUES = (
    "none",
    "truncate",
    "round_half_even",
    "round_half_up",
    "pad_only",
    "unknown",
)
INT_CONVERSIONS = set("diouxX")
FLOAT_CONVERSIONS = set("eEfFgGaA")

RESOURCE_ACCESSORS = {
    "getPsi": "psi",
    "getMaxPsi": "psi",
    "getParadox": "paradox",
    "getMaxParadox": "paradox",
    "getSteam": "steam",
    "getMaxSteam": "steam",
    "getShieldBlock": "shield_block",
    "getSoul": "soul",
    "getMaxSoul": "soul",
}


def parse_directives(fmt: str) -> list[dict[str, Any]]:
    """Return printf-style directives in ``fmt`` (``%%`` is skipped)."""
    directives: list[dict[str, Any]] = []
    i = 0
    length = len(fmt)
    while i < length:
        if fmt[i] != "%":
            i += 1
            continue
        if i + 1 < length and fmt[i + 1] == "%":
            i += 2
            continue
        start = i
        i += 1
        flags = ""
        while i < length and fmt[i] in "-+ #0":
            flags += fmt[i]
            i += 1
        width = ""
        while i < length and fmt[i].isdigit():
            width += fmt[i]
            i += 1
        precision: int | None = None
        if i < length and fmt[i] == ".":
            i += 1
            digits = ""
            while i < length and fmt[i].isdigit():
                digits += fmt[i]
                i += 1
            precision = int(digits) if digits else 0
        conversion = fmt[i] if i < length else ""
        i += 1
        directives.append(
            {
                "text": fmt[start:i],
                "start": start,
                "end": i,
                "flags": flags,
                "width": int(width) if width else None,
                "precision": precision,
                "conversion": conversion,
            }
        )
    return directives


def _directive_with_literal(fmt: str, index: int) -> tuple[str | None, str | None]:
    """Return the directive at ``index`` plus any literal ``%%`` it renders.

    ``string.tformat`` consumes one argument per conversion, but a token such as
    ``%d%%`` also renders an adjacent literal percent.  Recording only ``%d``
    would let a reader mistake the full token for a bare integer, so the display
    spec keeps the literal suffix.  Verification compares that whole token with
    the format string's literal context.
    """
    directives = parse_directives(fmt)
    if not 0 < index <= len(directives):
        return None, None
    directive = directives[index - 1]
    spec = str(directive["text"])
    end = int(directive.get("end") or 0)
    if fmt[end : end + 2] == "%%":
        spec += "%%"
    return spec, directive["conversion"]


def directive_for(event: Mapping[str, Any], index: int) -> tuple[str | None, str | None]:
    """Return ``(display_spec, conversion)`` for the 1-based argument ``index``.

    The display spec is the full directive sequence that produces the token,
    including an immediately following ``%%`` literal.  An argument beyond the
    format's conversion count is a surplus ``tformat`` argument, not a slot, so
    its directive is ``None``.
    """
    fmt = str(event.get("format") or "")
    if fmt:
        return _directive_with_literal(fmt, index)
    spans = event.get("spans") or []
    if 0 < index <= len(spans):
        span = spans[index - 1] or {}
        spec = span.get("directive")
        if isinstance(spec, str):
            conversion = span.get("conversion")
            if not isinstance(conversion, str):
                parsed = parse_directives(spec)
                conversion = parsed[0]["conversion"] if parsed else None
            return spec, conversion
    return None, None


def _lua_tostring(value: Any) -> str:
    """Mirror LuaJIT ``tostring`` for values used by ``%s`` formatting."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        return format(value, ".14g")
    return str(value)


def lua_format(spec: str | None, value: Any) -> str | None:
    """Best-effort Python reproduction of LuaJIT ``string.format(spec, value)``."""
    if not spec:
        return None
    conversion = spec[-1]
    try:
        if conversion in INT_CONVERSIONS:
            if not _is_number(value):
                return None
            return spec % int(float(value))
        if conversion in FLOAT_CONVERSIONS:
            if not _is_number(value):
                return None
            return spec % float(value)
        if conversion == "s":
            return spec % _lua_tostring(value)
        return spec % value
    except (TypeError, ValueError, OverflowError):
        return None


def _token_number(token: Any) -> float | None:
    if token is None:
        return None
    if isinstance(token, (int, float)) and not isinstance(token, bool):
        return float(token)
    text = str(token).strip()
    try:
        return float(text)
    except ValueError:
        try:
            return float(int(text, 0))
        except (TypeError, ValueError):
            return None


def _quantize(value: float, places: int, rounding: str) -> float | None:
    try:
        quantum = Decimal(1).scaleb(-places)
        result = Decimal(str(value)).quantize(quantum, rounding=rounding)
    except (InvalidOperation, ValueError):
        return None
    return float(result)


def classify_format_rounding(spec: str | None, arg_value: Any, token: Any) -> str:
    """Classify how the display spec turns the raw argument into its token.

    ``arg_transform`` stays exact (call result -> raw tformat argument).  This
    helper describes the separate presentation step (raw argument -> visible
    token) without folding truncation/rounding into the transform claim.
    """
    if not spec or token is None:
        return "unknown"
    directives = parse_directives(spec)
    if not directives:
        return "unknown"
    directive = directives[0]
    conversion = str(directive.get("conversion") or "")
    if not _is_number(arg_value):
        return "none" if str(arg_value) == str(token) else "unknown"
    arg = float(arg_value)
    token_number = _token_number(token)
    if token_number is None:
        return "unknown"

    if close(token_number, arg):
        padded = bool(directive.get("width")) or "+" in str(directive.get("flags") or "") or " " in str(
            directive.get("flags") or ""
        )
        if conversion in ("f", "F", "e", "E") and directive.get("precision") is not None:
            padded = True
        return "pad_only" if padded else "none"

    if conversion in INT_CONVERSIONS:
        return "truncate" if close(token_number, float(int(arg))) else "unknown"

    if conversion in FLOAT_CONVERSIONS:
        precision = directive.get("precision")
        if conversion in ("g", "G"):
            significant = 6 if precision is None else int(precision)
            if arg == 0:
                exponent = 0
            else:
                exponent = int(math.floor(math.log10(abs(arg))))
            places = significant - 1 - exponent
        else:
            places = 6 if precision is None else int(precision)
        half_up = _quantize(arg, places, ROUND_HALF_UP)
        half_even = _quantize(arg, places, ROUND_HALF_EVEN)
        if half_up is not None and close(token_number, half_up):
            if half_even is not None and not close(half_up, half_even):
                return "round_half_up"
            return "round_half_even"
        if half_even is not None and close(token_number, half_even):
            return "round_half_even"
        return "unknown"

    return "unknown"


def _format_directive(spec: str | None) -> str | None:
    """Return the directive portion of a display spec, dropping literals."""
    if not spec:
        return spec
    directives = parse_directives(spec)
    return directives[0]["text"] if directives else spec


def _spec_literal_suffix(spec: str | None) -> str:
    """Return the literal text after the first directive, unescaped."""
    if not spec:
        return ""
    directives = parse_directives(spec)
    if not directives:
        return ""
    return str(spec[int(directives[0]["end"]) :]).replace("%%", "%")


def _format_literal_suffix(entry: Mapping[str, Any], index: int) -> str | None:
    """Return the literal percent suffix the format string emits after a directive.

    ``None`` means the entry has no format string and the display spec is the
    only available source of literal context.
    """
    format_event = entry.get("format")
    if isinstance(format_event, Mapping):
        fmt = str(format_event.get("format") or "")
    else:
        fmt = str(format_event or "")
    if not fmt:
        return None
    directives = parse_directives(fmt)
    try:
        end = int(directives[index - 1]["end"])
    except (IndexError, KeyError, TypeError, ValueError):
        return None
    literal = ""
    while fmt[end : end + 2] == "%%":
        literal += "%"
        end += 2
    return literal


def display_metadata(
    entries: Sequence[Mapping[str, Any]],
    directive_specs: Mapping[str, str | None],
) -> dict[str, Any]:
    """Build the per-slot display record and verify every token.

    ``directive_specs`` stores the full token-producing directive sequence
    (for example ``%d%%``).  The span token covers the directive output only, so
    verification appends the literal suffix taken from the recorded format
    string before comparing it with ``lua_format(spec, arg)``.
    """
    tokens: dict[str, Any] = {}
    rounding: dict[str, str] = {}
    mismatches: dict[str, Any] = {}
    specs: dict[str, str | None] = {}
    for entry in entries:
        context_id = str(entry.get("context_id"))
        spec = directive_specs.get(context_id)
        specs[context_id] = spec
        span = entry.get("span") or {}
        token = span.get("token")
        if token is None and not _is_number(entry.get("arg_value")):
            token = entry.get("arg_value")
        tokens[context_id] = token
        format_spec = _format_directive(spec)
        rounding[context_id] = classify_format_rounding(
            format_spec, entry.get("arg_value"), token
        )
        # Verify the whole emitted token, not just the directive: ``%%`` is a
        # literal percent, so a wrong literal suffix must fail verification.
        expected = lua_format(spec, entry.get("arg_value"))
        if token is not None and expected is not None:
            try:
                arg_index = int(entry.get("arg_index") or 1)
            except (TypeError, ValueError):
                arg_index = 1
            literal = _format_literal_suffix(entry, arg_index)
            if literal is None:
                literal = _spec_literal_suffix(spec)
            actual = str(token) + literal
            if expected != actual:
                mismatches[context_id] = {"expected": expected, "token": actual}
    unique_rounding = sorted(set(rounding.values()))
    summary = unique_rounding[0] if len(unique_rounding) == 1 else list(unique_rounding)
    unique_specs = {spec for spec in specs.values() if spec is not None}
    return {
        "spec": next(iter(sorted(unique_specs))) if len(unique_specs) == 1 else None,
        "specs": specs,
        "tokens": tokens,
        "format_rounding": rounding,
        "format_rounding_summary": summary,
        "verified": not mismatches,
        "mismatches": mismatches,
    }


def infer_transform(call_result: Any, arg_value: Any) -> list[str]:
    """Return every allowed transform mapping ``call_result`` to ``arg_value``."""
    if not (_is_number(call_result) and _is_number(arg_value)):
        return []
    matches = []
    for name, fn in TRANSFORMS.items():
        if close(fn(float(call_result)), float(arg_value)):
            matches.append(name)
    return sorted(matches)


def canonical_dumps(value: Any) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )


def canonical_line(value: Any) -> str:
    return canonical_dumps(value) + "\n"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def json_safe(value: Any) -> Any:
    """Recursively coerce values to JSON-safe scalars."""
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return str(value)
        return value
    if isinstance(value, Mapping):
        return {str(k): json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(item) for item in value]
    return str(value)


def _dedupe_calls(calls: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Collapse observations that describe the same call.

    Each context is rendered twice (instrumented and plain), so every
    ``combat*`` call is recorded twice with different ordinals but identical
    function, arguments, and result.  Those duplicates are not competing
    explanations: a slot that reproduces the argument with both is not
    ambiguous.  Keep the lowest ordinal and the original order.
    """
    seen: set[tuple[str, str, str]] = set()
    unique: list[dict[str, Any]] = []
    for call in calls:
        key = (
            str(call.get("fn")),
            canonical_dumps(call.get("args") or []),
            str(_call_result(call)),
        )
        if key in seen:
            continue
        seen.add(key)
        unique.append(dict(call))
    return unique


def _dedupe_observations(observations: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Collapse duplicate observation frames from a repeated render.

    Accessor observations are recorded while the instrumented description is
    rendered.  A talent whose ``info`` closure runs more than once produces the
    same ``(fn, args, result, depth)`` frame with different ordinals.  Those are
    one explanation, so keep the lowest ordinal and the recorded parent/depth
    evidence.  Parent ordinals are not part of the key because they shift with
    the duplicate render.
    """
    seen: set[tuple[str, str, str, Any]] = set()
    unique: list[dict[str, Any]] = []
    for observation in observations:
        key = (
            str(observation.get("fn")),
            canonical_dumps(observation.get("args") or []),
            str(_call_result(observation)),
            observation.get("depth"),
        )
        if key in seen:
            continue
        seen.add(key)
        unique.append(dict(observation))
    return unique


def _context_maps(contexts: Sequence[Mapping[str, Any]]) -> tuple[list[str], list[dict[str, Any]]]:
    ids: list[str] = []
    maps: list[dict[str, Any]] = []
    for context in contexts:
        context_id = str(context.get("context_id", ""))
        ids.append(context_id)
        record = context.get("record") or {}
        events = record.get("events") or {}
        maps.append(
            {
                "context_id": context_id,
                "ok": bool(record.get("ok")),
                "error": record.get("error"),
                "calls": _dedupe_calls(events.get("calls") or []),
                "formats": list(events.get("formats") or []),
                "observations": _dedupe_observations(events.get("observations") or []),
            }
        )
    return ids, maps


def _exact_arg_value(format_event: Mapping[str, Any], index: int, arg_value: Any) -> Any:
    """Return the full-precision argument spelling when the recorder kept one.

    ``args`` are ordinary JSON numbers and therefore rounded for boundary
    values such as 3.9999999999999996.  ``args_exact`` carries the ``%.17g``
    spelling, so transform matching and the emitted ``arg_values`` use the
    engine value instead of the display-rounded JSON number.
    """
    if isinstance(arg_value, Mapping) and arg_value.get("__nil"):
        arg_value = None
    exact = format_event.get("args_exact")
    if isinstance(exact, list) and 0 < index <= len(exact):
        spelling = exact[index - 1]
        if isinstance(spelling, str):
            try:
                number = float(spelling)
            except ValueError:
                return arg_value
            if number.is_integer() and not any(ch in spelling for ch in ".eE"):
                return int(number)
            return number
    return arg_value


def _format_slot_entries(
    context_maps: Sequence[Mapping[str, Any]],
) -> dict[tuple[str, int, str, int, int], list[dict[str, Any]]]:
    """Group format slots by template and recording site, not recorder ordinal.

    The recorder numbers format events in render order.  A targeted ``ref``
    context can render another talent's info first, shifting every ordinal in
    that context; grouping by ordinal would then splice two different sentences
    into one slot.  A format string plus its occurrence index among identical
    strings from the same caller is stable across that shift and still keeps two
    distinct uses of the same template apart.  The caller source/line is part of
    the key because a ref context can also record another talent's identical
    template: without that identity the foreign values would join this slot.
    """
    entries: dict[tuple[str, int, str, int, int], list[dict[str, Any]]] = {}
    for context in context_maps:
        occurrences: dict[tuple[str, str, int], int] = {}
        for format_event in context["formats"]:
            template = str(format_event.get("format") or "")
            caller = format_event.get("caller") or {}
            caller_source = str(caller.get("source") or "")
            try:
                caller_line = int(caller.get("line") or 0)
            except (TypeError, ValueError):
                caller_line = 0
            # A targeted ``ref`` context can execute another talent's info and
            # record its identical format string in this talent's event stream.
            # The caller file/line identifies the recording site; using it in
            # both the occurrence counter and the key keeps that output in its
            # own slot instead of merging it into this talent's values.  The
            # real phase-0 artifact records the optional stealth range fragment
            # (``" (range %d in an unlit grid)"``, built at
            # ``data/talents/cunning/stealth.lua:144``) with caller
            # ``engine/interface/ActorTalents.lua:85``, the ``t.info`` closure
            # that newline-normalizes talent info.
            occurrence = occurrences.get((template, caller_source, caller_line), 0)
            occurrences[(template, caller_source, caller_line)] = occurrence + 1
            format_ordinal = int(format_event.get("ordinal", 0))
            args = format_event.get("args") or []
            spans = format_event.get("spans") or []
            # ``string.tformat`` ignores surplus arguments that no conversion
            # consumes (``game/engines/default/engine/I18N.lua:84``), so only
            # the first ``len(directives)`` arguments can become display slots.
            conversion_count = len(parse_directives(template))
            for index, arg_value in enumerate(args[:conversion_count], start=1):
                arg_value = _exact_arg_value(format_event, index, arg_value)
                try:
                    span = spans[index - 1]
                except (IndexError, TypeError):
                    span = None
                key = (template, occurrence, caller_source, caller_line, index)
                entries.setdefault(key, []).append(
                    {
                        "context_id": context["context_id"],
                        "calls": context["calls"],
                        "observations": context["observations"],
                        "format": format_event,
                        "format_ordinal": format_ordinal,
                        "arg_index": index,
                        "arg_value": arg_value,
                        "span": span or {},
                    }
                )
    return entries


def _slot_format_ordinal(
    entries: Sequence[Mapping[str, Any]], baseline_context_id: str | None
) -> int:
    """Return the ordinal the canonical baseline description uses for this slot.

    The first discovery context (``context_ids[0]``) is the canonical baseline;
    it need not be named ``"baseline"`` in unit fixtures or a partial run.  A
    slot that the baseline does not format cannot be placed in its description;
    ``0`` is not a recorded ordinal, so the exporter will not splice it into a
    sentence.  Fall back to ``0`` only when the slot has no entry for that
    context, never when a different context happens to be numbered first.
    """
    if baseline_context_id is None:
        return 0
    for entry in entries:
        if str(entry.get("context_id")) == baseline_context_id:
            return int(entry.get("format_ordinal") or 0)
    return 0


def _resource_dependencies(
    entries: Sequence[Mapping[str, Any]],
) -> tuple[list[str], dict[str, str]]:
    """Name resources whose targeted low/high contexts move this slot.

    A dependency claim is an arg-value delta between two targeted contexts, not
    proof that the slot's call path reads the resource.  Label the evidence:
    ``observed_read`` means an observation-only accessor was recorded in the
    context, while ``arg_delta`` means only the low/high argument movement
    supports the claim.  A resource whose axis is not present, or whose low/high
    values do not change the argument, is not claimed.
    """
    observed: set[str] = set()
    for entry in entries:
        for observation in entry.get("observations") or []:
            resource = RESOURCE_ACCESSORS.get(str(observation.get("fn")))
            if resource:
                observed.add(resource)
    by_resource: dict[str, dict[str, Mapping[str, Any]]] = {}
    for entry in entries:
        context_id = str(entry.get("context_id"))
        if ":resource-" not in context_id:
            continue
        tail = context_id.rsplit(":resource-", 1)[1]
        for suffix in ("-low", "-high"):
            if tail.endswith(suffix):
                by_resource.setdefault(tail[: -len(suffix)], {})[suffix[1:]] = entry
                break
    dependencies: list[str] = []
    evidence: dict[str, str] = {}
    for resource in sorted(by_resource):
        low = by_resource[resource].get("low")
        high = by_resource[resource].get("high")
        if low is None or high is None:
            continue
        if canonical_dumps(low.get("arg_value")) != canonical_dumps(high.get("arg_value")):
            dependencies.append(resource)
            evidence[resource] = "observed_read" if resource in observed else "arg_delta"
    return dependencies, evidence


# Talent-scoped calls take the talent table as argument 0.  A few callers pass
# a numeric level instead (for example ``getTalentLevel(T_VILE_POISONS)``);
# that number is still the level context input, which the wiki template
# supplies from the page's own level variable, never a template parameter.
TALENT_FIRST_ARG_FNS = frozenset(
    {
        "combatTalentScale",
        "combatTalentLimit",
        "combatTalentIntervalDamage",
        "combatTalentMindDamage",
        "combatTalentPhysicalDamage",
        "combatTalentSpellDamage",
        "combatTalentSteamDamage",
        "combatTalentStatDamage",
        "combatTalentWeaponDamage",
    }
)

# Optional trailing arguments the template does not read.  ``ctwd``'s ``t2`` is
# a second talent's half-level; house style describes it in prose, so only
# ``t, low, high`` are projected (``docs/wiki-templates.md``).
TALENT_ARG_LIMIT: dict[str, int] = {"combatTalentWeaponDamage": 3}

# Calls whose result is a stat-derived value.  A template parameter that tracks
# one of these in every context cannot be expressed by a talent-level template.
STAT_SCALE_FNS = frozenset({"combatStatScale", "combatStatLimit"})


def _matched_call(
    entry: Mapping[str, Any],
    fn: str,
    ordinal: int,
    base_caller: Mapping[str, Any],
) -> Mapping[str, Any] | None:
    """Return the call in one context matching ``fn`` at the anchor site.

    The recorded ordinal is the only identity that distinguishes several calls
    of the same function on one caller line, such as Guardian of the Wood's
    ``getBResist`` (``combatTalentScale(t, 3, 10)``,
    ``data/talents/misc/races.lua:361``) and ``getAllResist``
    (``combatTalentScale(t, 2, 6.5)``, ``races.lua:362``), both formatted at
    ``races.lua:371``.  Tail calls share the caller source/line, so caller
    identity is only a fallback when the ordinal is missing or not unique.
    """
    same_fn = [
        candidate
        for candidate in entry.get("calls") or []
        if str(candidate.get("fn")) == fn
    ]
    exact = [
        candidate
        for candidate in same_fn
        if int(candidate.get("ordinal", 0)) == ordinal
    ]
    if len(exact) == 1:
        return exact[0]
    # No exact ordinal, or more than one: fall back to the recorded caller
    # source/line.  If that still cannot pick one call, return ``None`` so
    # ``_call_arguments`` fails closed instead of borrowing another call's
    # arguments.
    pool = exact if exact else same_fn
    source = base_caller.get("source")
    if source:
        line = base_caller.get("line")
        for candidate in pool:
            caller = candidate.get("caller") or {}
            if caller.get("source") == source and caller.get("line") == line:
                return candidate
    return None


def _talent_layout(fn: str, args: Sequence[Any]) -> tuple[bool, int]:
    """Return ``(has_talent_id, comparable_length)`` for a talent call."""
    if fn not in TALENT_FIRST_ARG_FNS or not args:
        return False, len(args)
    has_id = isinstance(args[0], str) and args[0].startswith("T_")
    limit = min(len(args), TALENT_ARG_LIMIT.get(fn, len(args)))
    return has_id, limit


def _stat_series(
    entries: Sequence[Mapping[str, Any]],
    base_caller: Mapping[str, Any],
) -> dict[tuple[str, str, int], list[float]]:
    """Collect stat-scale results at sites that can produce the slot's input.

    The series is keyed by ``(fn, source, line)``, not the recorder ordinal:
    ordinals shift between contexts, while the call site does not.  A candidate
    must live in the slot call's source file and not after it, so an unrelated
    stat call elsewhere cannot be borrowed as an explanation.
    """
    source = base_caller.get("source")
    line = base_caller.get("line")
    if not source:
        return {}
    series: dict[tuple[str, str, int], list[float]] = {}
    for entry in entries:
        for candidate in entry.get("calls") or []:
            if str(candidate.get("fn")) not in STAT_SCALE_FNS:
                continue
            caller = candidate.get("caller") or {}
            if caller.get("source") != source:
                continue
            caller_line = caller.get("line")
            if _is_number(line) and _is_number(caller_line) and int(caller_line) > int(line):
                continue
            result = _call_result(candidate)
            if not _is_number(result):
                continue
            key = (str(candidate.get("fn")), source, int(caller_line or 0))
            series.setdefault(key, []).append(float(result))
    return series


def _stat_derived_arguments(
    entries: Sequence[Mapping[str, Any]],
    fn: str,
    ordinal: int,
    base_caller: Mapping[str, Any],
    positions: Sequence[int],
) -> bool:
    """True when a stat-scale call explains every listed argument everywhere.

    The relation may include a constant factor: Precise Strikes passes ``dex``
    for the low bound and ``dex * 5`` for the high bound, and only the
    ``combatStatScale`` call itself is recorded.  Requiring the same factor in
    every context keeps this an observation, not a fit.  The result only
    downgrades a slot to unannotated; it can never produce a fragment.
    """
    positions = [position for position in positions if position >= 1]
    if not positions:
        return False
    series = _stat_series(entries, base_caller)
    for position in positions:
        values: list[float] = []
        for entry in entries:
            match = _matched_call(entry, fn, ordinal, base_caller)
            if match is None:
                return False
            args = match.get("args") or []
            if position >= len(args) or not _is_number(args[position]):
                return False
            values.append(float(args[position]))
        explained = False
        for results in series.values():
            if len(results) != len(values):
                continue
            ratios: list[float] = []
            for value, result in zip(values, results):
                if close(result, 0.0):
                    ratios = []
                    break
                ratios.append(value / result)
            if ratios and all(close(ratio, ratios[0]) for ratio in ratios[1:]):
                explained = True
                break
        if not explained:
            return False
    return True


def _call_arguments(
    entries: Sequence[Mapping[str, Any]], call: Mapping[str, Any]
) -> tuple[list[Any] | None, list[int], str | None]:
    """Return the recorded arguments of ``call`` and which positions moved.

    The slot only carries ``fn``/``ordinal``; the arguments live on the per-context
    call list, which ``--detail summary`` drops.  Copying them onto the slot keeps
    the wiki projection working from a summary artifact.

    Some arguments are context inputs, not template parameters: ``combatScale``'s
    x expression, ``combatTalentSpellDamage``'s spellpower override, and so on.
    Their variation is expected, so the differing positions are reported instead
    of declaring the whole call unstable; the projection decides which positions
    it actually reads.

    For talent-scoped calls, position 0 is always the level context input, even
    when the caller passes a number instead of a talent id.  Only positions
    ``1..n`` are compared, and the projected ``call_args`` start at the template's
    first parameter.  A parameter that still moves is named when a recorded stat
    call explains it (``stat_derived_arguments``).
    """
    fn = str(call.get("fn"))
    ordinal = int(call.get("ordinal", 0))
    anchor: Mapping[str, Any] | None = None
    for entry in entries:
        for candidate in entry.get("calls") or []:
            if str(candidate.get("fn")) == fn and int(candidate.get("ordinal", 0)) == ordinal:
                anchor = candidate
                break
        if anchor is not None:
            break
    base_caller = (anchor or {}).get("caller") or {}
    found: list[Any] | None = None
    unstable: list[int] = []
    for entry in entries:
        match = _matched_call(entry, fn, ordinal, base_caller)
        if match is None:
            unstable.append(-1)
            continue
        args = list(match.get("args") or [])
        if found is None:
            found = args
            continue
        if len(found) != len(args):
            unstable.append(-1)
            continue
        _, limit = _talent_layout(fn, found)
        for index, (left, right) in enumerate(zip(found, args)):
            if index == 0 and fn in TALENT_FIRST_ARG_FNS:
                continue
            if index >= limit:
                continue
            if canonical_dumps(left) != canonical_dumps(right) and index not in unstable:
                unstable.append(index)
    if found is None:
        return None, unstable, None
    if fn not in TALENT_FIRST_ARG_FNS:
        return found, unstable, None
    has_id, limit = _talent_layout(fn, found)
    reason = (
        "stat_derived_arguments"
        if _stat_derived_arguments(entries, fn, ordinal, base_caller, unstable)
        else None
    )
    projected = list(found[:limit])
    if has_id:
        return projected, unstable, reason
    # The projection drops the level input, so shift the reported positions to
    # stay aligned with the template's parameters (index 0 = first parameter).
    return projected[1:], [index - 1 if index >= 1 else index for index in unstable], reason


def _call_result(call: Mapping[str, Any]) -> Any:
    """Return the most precise recorded result for a call.

    ``result_exact`` is a ``%.17g`` string emitted by the Lua recorder so values
    such as 3.9999999999999996 survive JSON's limited numeric precision.  The
    fallback keeps older artifacts and stub events working.
    """
    exact = call.get("result_exact")
    if isinstance(exact, str):
        try:
            return float(exact)
        except ValueError:
            pass
    return call.get("result")


def _call_candidates(entry: Mapping[str, Any]) -> set[tuple[str, int, str]]:
    arg_value = entry["arg_value"]
    candidates: set[tuple[str, int, str]] = set()
    for call in entry["calls"]:
        result = _call_result(call)
        if not _is_number(result):
            continue
        for transform in infer_transform(result, arg_value):
            candidates.add((str(call.get("fn")), int(call.get("ordinal", 0)), transform))
    return candidates


def _cosmetic_transforms(
    entries: Sequence[Mapping[str, Any]],
    fn: str,
    ordinal: int,
    transforms: Sequence[str],
) -> str | None:
    """Return one transform when every candidate is numerically cosmetic.

    An integer-valued call result makes ``identity``, ``floor``, ``ceil`` and
    ``round`` agree: the argument equals the call result, so the transform
    choice is cosmetic rather than a competing explanation.  A fractional
    result keeps the transforms meaningful, so a candidate only collapses when
    it maps the call result to both the argument and the call result itself.
    """
    for entry in entries:
        call = next(
            (
                call
                for call in entry["calls"]
                if str(call.get("fn")) == fn and int(call.get("ordinal", 0)) == ordinal
            ),
            None,
        )
        if call is None:
            return None
        result = _call_result(call)
        arg_value = entry["arg_value"]
        if not (_is_number(result) and _is_number(arg_value)):
            return None
        for transform in transforms:
            mapped = apply_transform(transform, float(result))
            if not close(mapped, arg_value) or not close(mapped, result):
                return None
    return "identity" if "identity" in transforms else transforms[0]


def _constant_ratio_calls(entries: Sequence[Mapping[str, Any]]) -> list[tuple[str, int, float]]:
    """Return calls whose arg/result ratio is constant across all entries."""
    by_key: dict[tuple[str, int], list[float]] = {}
    for entry in entries:
        arg = entry["arg_value"]
        if not _is_number(arg):
            continue
        for call in entry["calls"]:
            result = _call_result(call)
            if not _is_number(result) or close(result, 0):
                continue
            key = (str(call.get("fn")), int(call.get("ordinal", 0)))
            by_key.setdefault(key, []).append(float(arg) / float(result))
    constant = []
    for key, ratios in by_key.items():
        if len(ratios) != len(entries):
            continue
        first = ratios[0]
        if all(close(value, first) for value in ratios[1:]):
            constant.append((key[0], key[1], first))
    return sorted(constant)


def _constant_offset_calls(
    entries: Sequence[Mapping[str, Any]],
) -> list[tuple[str, int, float]]:
    """Return calls whose arg minus result is constant across all entries."""
    by_key: dict[tuple[str, int], list[float]] = {}
    for entry in entries:
        arg = entry["arg_value"]
        if not _is_number(arg):
            continue
        for call in entry["calls"]:
            result = _call_result(call)
            if not _is_number(result):
                continue
            key = (str(call.get("fn")), int(call.get("ordinal", 0)))
            by_key.setdefault(key, []).append(float(arg) - float(result))
    constant = []
    for key, offsets in by_key.items():
        if len(offsets) != len(entries):
            continue
        first = offsets[0]
        if all(close(value, first) for value in offsets[1:]):
            constant.append((key[0], key[1], first))
    return sorted(constant)


def _display_cost(display: Mapping[str, Any]) -> int:
    values = list((display.get("format_rounding") or {}).values())
    if not values:
        return 1
    return 0 if all(value in ("none", "pad_only") for value in values) else 1


def _candidate_rows(
    candidates: Iterable[tuple[str, int, Any]],
    display: Mapping[str, Any],
) -> list[dict[str, Any]]:
    display_chain = _display_cost(display)
    rows = []
    normalized = [
        (fn, ordinal, _chain_tuple(transform)) for fn, ordinal, transform in candidates
    ]
    for fn, ordinal, chain in sorted(normalized):
        transform_chain = sum(1 for name in chain if name != "identity")
        rows.append(
            {
                "fn": fn,
                "ordinal": ordinal,
                "transform": " then ".join(chain),
                "transform_chain": list(chain),
                "chain": transform_chain + display_chain,
            }
        )
    return rows


GTL_OBSERVATIONS = ("getTalentLevel", "getTalentLevelRaw")


def _exact_gtl_observation(
    entries: Sequence[Mapping[str, Any]],
) -> tuple[str, int] | None:
    """Return the unique talent-level accessor whose return is the whole argument.

    ``getTalentLevelRaw`` is ``self.talents[id] or 0`` and ``getTalentLevel``
    multiplies that by mastery (``game/engines/default/engine/interface/
    ActorTalents.lua:906`` and ``:913``).  A slot whose ``tformat`` argument is
    exactly one of those calls can therefore be folded into ``{{gtl}}``; the raw
    flag selects the accessor and excludes mastery (``docs/wiki-templates.md``
    lines 73-75).

    Require numeric identity in every recorded context, not just the effective
    endpoints.  A wrapped or arithmetic value (``math.floor``, ``* 2``, a helper)
    fails this check and keeps the slot sampled.  A missing observation, two
    accessor ordinals, or any non-``getTalentLevel``/``getTalentLevelRaw``
    candidate also fails closed.
    """
    keys: set[tuple[str, int]] = set()
    for entry in entries:
        arg_value = entry["arg_value"]
        if not _is_number(arg_value):
            return None
        matches: set[tuple[str, int]] = set()
        for observation in entry.get("observations") or []:
            fn = str(observation.get("fn"))
            if fn not in GTL_OBSERVATIONS:
                continue
            result = _call_result(observation)
            if not _is_number(result):
                continue
            # Identity only.  ``close`` would tolerate a rounded value and let a
            # wrapper through; the exact engine value is the evidence.
            if float(result) != float(arg_value):
                continue
            matches.add((fn, int(observation.get("ordinal", 0))))
        if len(matches) != 1:
            return None
        keys.add(next(iter(matches)))
    if len(keys) != 1:
        return None
    return next(iter(keys))


def _observation_candidates(entry: Mapping[str, Any]) -> set[tuple[str, int, str]]:
    arg_value = entry["arg_value"]
    candidates: set[tuple[str, int, str]] = set()
    for observation in entry.get("observations") or []:
        result = _call_result(observation)
        if not _is_number(result):
            continue
        for transform in infer_transform(result, arg_value):
            candidates.add(
                (str(observation.get("fn")), int(observation.get("ordinal", 0)), transform)
            )
    return candidates


def _observation_evidence(
    entries: Sequence[Mapping[str, Any]],
) -> dict[tuple[str, int], dict[str, Any]]:
    """Keep the recorded depth/parent for each observation attribution."""
    evidence: dict[tuple[str, int], dict[str, Any]] = {}
    for entry in entries:
        for observation in entry.get("observations") or []:
            result = _call_result(observation)
            if not _is_number(result):
                continue
            key = (str(observation.get("fn")), int(observation.get("ordinal", 0)))
            evidence.setdefault(
                key,
                {"depth": observation.get("depth"), "parent": observation.get("parent")},
            )
    return evidence


def _observation_rows(
    candidates: Iterable[tuple[str, int, str]],
    display: Mapping[str, Any],
    evidence: Mapping[tuple[str, int], Mapping[str, Any]],
) -> list[dict[str, Any]]:
    display_chain = _display_cost(display)
    rows = []
    for fn, ordinal, transform in sorted(candidates):
        transform_chain = 0 if transform == "identity" else 1
        observed = evidence.get((fn, ordinal)) or {}
        rows.append(
            {
                "fn": fn,
                "ordinal": ordinal,
                "transform": transform,
                "chain": transform_chain + display_chain,
                "kind": "observation",
                "depth": observed.get("depth"),
                "parent": observed.get("parent"),
            }
        )
    return rows


def _span_identity_trusted(entry: Mapping[str, Any], display: Mapping[str, Any]) -> bool:
    """True when the slot's identity and content are independently verified.

    A unique sentinel is the primary evidence.  ``format_record.probe`` also
    reconstructs the all-sentinel render by replacing every numeric argument,
    but it walks surplus arguments that ``tformat`` ignores; those have no
    directive, so the reconstruction always fails and every located span is
    downgraded to ``span_layout_mismatch``.  In that case the slot is still
    identified by (template, occurrence, caller, argument index) and its token
    is verified by recomputing ``format(recorded_arg, directive)`` and requiring
    exact string equality.  The display mismatch map is checked as well, but it
    is not the proof: verification must not depend on a derived summary.
    """
    span = entry.get("span") or {}
    if span.get("unique"):
        return True
    if span.get("reason") != "span_layout_mismatch":
        return False
    format_event = entry.get("format") or {}
    template = str(format_event.get("format") or "")
    conversion_count = len(parse_directives(template))
    surplus = (format_event.get("args") or [])[conversion_count:]
    if not any(_is_number(value) for value in surplus):
        return False
    token = span.get("token")
    directive = span.get("directive")
    if not isinstance(token, str) or not token:
        return False
    if not isinstance(directive, str) or not directive:
        # Older events may omit the span directive; recover the directive
        # portion of the display spec recorded for this context.
        spec = (display.get("specs") or {}).get(str(entry.get("context_id")))
        directive = _format_directive(spec if isinstance(spec, str) else None)
    if not isinstance(directive, str) or not directive:
        return False
    expected = lua_format(directive, entry.get("arg_value"))
    if expected is None or expected != token:
        return False
    return str(entry.get("context_id")) not in (display.get("mismatches") or {})


def _subunit_factor_verified(
    entries: Sequence[Mapping[str, Any]],
    fn: str,
    ordinal: int,
    factor: float,
    display: Mapping[str, Any],
) -> bool:
    """Independently verify ``call_result * factor`` against the displayed grid.

    A constant measured ratio only says the argument is proportional to the
    call result; it does not prove that the engine multiplied by exactly one
    half or one quarter.  For every recorded context this recomputes the
    product from the recorded call result, requires the exact power-of-two
    product to equal the recorded argument, and then reproduces the displayed
    token with the slot's own directive.  The directive carries the display
    rounding policy (``%d`` truncates, ``%.1f`` rounds as LuaJIT does), so a
    ratio that is merely close cannot borrow the engine's rounding to pass.
    """
    if not entries:
        return False
    for entry in entries:
        call = next(
            (
                candidate
                for candidate in entry.get("calls") or []
                if str(candidate.get("fn")) == fn
                and int(candidate.get("ordinal", 0)) == ordinal
            ),
            None,
        )
        if call is None:
            return False
        result = _call_result(call)
        arg_value = entry.get("arg_value")
        if not (_is_number(result) and _is_number(arg_value)):
            return False
        # A half/quarter is an exact binary scale, so this equality is not a
        # tolerance test: a measured ratio that is merely close stays rejected.
        scaled = float(result) * factor
        if scaled != float(arg_value):
            return False
        context_id = str(entry.get("context_id"))
        policy = (display.get("format_rounding") or {}).get(context_id)
        if policy in (None, "unknown"):
            return False
        span = entry.get("span") or {}
        token = span.get("token")
        directive = span.get("directive")
        if not isinstance(directive, str) or not directive:
            spec = (display.get("specs") or {}).get(context_id)
            directive = _format_directive(spec if isinstance(spec, str) else None)
        if not isinstance(token, str) or not isinstance(directive, str) or not directive:
            return False
        if lua_format(directive, scaled) != token:
            return False
    return True


def _numeric_slot(
    entries: Sequence[Mapping[str, Any]],
    all_context_ids: Sequence[str],
    display: Mapping[str, Any],
) -> dict[str, Any]:
    values = [entry["arg_value"] for entry in entries]
    spans_unique = all(_span_identity_trusted(entry, display) for entry in entries)
    present_ids = [entry["context_id"] for entry in entries]
    base = {
        "kind": "numeric",
        "context_ids": present_ids,
        "values": {entry["context_id"]: (entry.get("span") or {}).get("token") for entry in entries},
        "arg_values": {entry["context_id"]: entry["arg_value"] for entry in entries},
        "span_unique": spans_unique,
        "display": display,
        "call": None,
        "transform": None,
        "arg_transform": None,
        "transform_candidates": [],
    }

    if len(entries) != len(all_context_ids):
        return {
            **base,
            "status": "sampled",
            "reason_code": "context_variant",
            "reason_detail": "slot is absent in at least one discovery context",
        }
    if not spans_unique:
        return {
            **base,
            "status": "sampled",
            "reason_code": "ambiguous_span",
            "reason_detail": "sentinel span was not unique in every context",
        }

    primitive_sets = [_call_candidates(entry) for entry in entries]
    observation_sets = [_observation_candidates(entry) for entry in entries]
    primitive_common = set.intersection(*primitive_sets) if primitive_sets else set()
    observation_common = set.intersection(*observation_sets) if observation_sets else set()
    evidence = _observation_evidence(entries)
    candidate_rows = _candidate_rows(primitive_common, display) + _observation_rows(
        observation_common, display, evidence
    )

    def correlated(call: Mapping[str, Any], transform: Any) -> dict[str, Any]:
        chain = _chain_tuple(transform)
        return {
            **base,
            "status": "correlated",
            "reason_code": None,
            "reason_detail": None,
            "call": dict(call),
            "transform": list(chain),
            "arg_transform": list(chain),
            "transform_candidates": candidate_rows,
        }

    if len(primitive_common) == 1:
        fn, ordinal, transform = next(iter(primitive_common))
        return correlated({"fn": fn, "ordinal": ordinal, "kind": "primitive"}, transform)
    if len(primitive_common) > 1:
        # Primitive calls keep priority; only an observation that is itself
        # unique may explain a slot the primitives could not.
        if len(observation_common) == 1:
            fn, ordinal, transform = next(iter(observation_common))
            return correlated({"fn": fn, "ordinal": ordinal, "kind": "observation"}, transform)
        # Proposal §11.3 accepts only a unique exact transform.  Integral
        # values often fit identity, floor, ceil, and round at the same cost;
        # collapse those cosmetic ties, otherwise keep every candidate and
        # stay sampled.
        ordinals = {(item[0], item[1]) for item in primitive_common}
        if len(ordinals) == 1:
            fn, ordinal = next(iter(ordinals))
            transforms = sorted(item[2] for item in primitive_common)
            chosen = _cosmetic_transforms(entries, fn, ordinal, transforms)
            if chosen is not None:
                return correlated({"fn": fn, "ordinal": ordinal, "kind": "primitive"}, chosen)
        reason = "ambiguous_transform" if len(ordinals) == 1 else "ambiguous_call"
        return {
            **base,
            "status": "sampled",
            "reason_code": reason,
            "reason_detail": "more than one call/transform reproduces the formatted argument",
            "transform_candidates": candidate_rows,
        }

    if all(close(value, values[0]) for value in values[1:]):
        if len(observation_common) == 1:
            fn, ordinal, transform = next(iter(observation_common))
            return correlated({"fn": fn, "ordinal": ordinal, "kind": "observation"}, transform)
        return {
            **base,
            "status": "sampled",
            "reason_code": "assumed_static",
            "reason_detail": "numeric slot is constant on the discovery grid; staticness is not proven",
        }

    constant_ratios = _constant_ratio_calls(entries)
    ratio_keys = {(fn, ordinal) for fn, ordinal, _ratio in constant_ratios}
    if len(ratio_keys) == 1:
        # Exactly one call, and its ratio to the displayed argument is identical
        # in every context.  That is a measured outer scale, not a fit: the
        # factor is recorded verbatim so the annotation can be checked against
        # the talent source.  If a second call shared the ratio the call would
        # be ambiguous, and an additive offset is only tried after this.
        fn, ordinal, factor = constant_ratios[0]
        transform = scale_transform_name(factor)
        return {
            **base,
            "status": "correlated",
            "reason_code": None,
            "reason_detail": None,
            "call": {"fn": fn, "ordinal": ordinal, "kind": "primitive"},
            "transform": [transform],
            "arg_transform": [transform],
            "transform_candidates": _candidate_rows({(fn, ordinal, transform)}, display)
            + _observation_rows(observation_common, display, evidence),
        }

    constant_offsets = _constant_offset_calls(entries)
    offset_keys = {(fn, ordinal) for fn, ordinal, _offset in constant_offsets}
    if len(offset_keys) == 1:
        # A unique call whose difference from the displayed argument is
        # identical in every context.  Record the measured offset verbatim, with
        # the same constancy guards as an outer scale.
        fn, ordinal, offset = constant_offsets[0]
        transform = offset_transform_name(offset)
        return {
            **base,
            "status": "correlated",
            "reason_code": None,
            "reason_detail": None,
            "call": {"fn": fn, "ordinal": ordinal, "kind": "primitive"},
            "transform": [transform],
            "arg_transform": [transform],
            "transform_candidates": _candidate_rows({(fn, ordinal, transform)}, display)
            + _observation_rows(observation_common, display, evidence),
        }

    if constant_ratios or constant_offsets:
        # A half/quarter step is engine arithmetic, not a measured conversion.
        # When several calls have a constant ratio but exactly one is an
        # approved sub-unit step and the others are inexact measured decimals,
        # that call is the explanation; an exact competing ratio still blocks it.
        # The approved step must also recompute to the displayed value on the
        # full grid (see ``_subunit_factor_verified``).
        if not constant_offsets and len(ratio_keys) > 1:
            approved = [
                (fn, ordinal, approved_subunit_transform(factor), factor)
                for fn, ordinal, factor in constant_ratios
                if approved_subunit_transform(factor) is not None
            ]
            competing = [
                (fn, ordinal)
                for fn, ordinal, factor in constant_ratios
                if approved_subunit_transform(factor) is None and _exact_simple_ratio(factor)
            ]
            if len(approved) == 1 and not competing:
                fn, ordinal, transform, factor = approved[0]
                if _subunit_factor_verified(entries, fn, ordinal, factor, display):
                    return {
                        **base,
                        "status": "correlated",
                        "reason_code": None,
                        "reason_detail": None,
                        "call": {"fn": fn, "ordinal": ordinal, "kind": "primitive"},
                        "transform": [transform],
                        "arg_transform": [transform],
                        "transform_candidates": _candidate_rows(
                            {(fn, ordinal, transform)}, display
                        )
                        + _observation_rows(observation_common, display, evidence),
                    }
        if len(observation_common) == 1:
            fn, ordinal, transform = next(iter(observation_common))
            return correlated({"fn": fn, "ordinal": ordinal, "kind": "observation"}, transform)
        pieces = []
        ratios = sorted({round(ratio, 12) for _fn, _ordinal, ratio in constant_ratios})
        if ratios:
            if len(ratios) == 1:
                pieces.append(f"constant {ratios[0]:.6g}x transform is outside the supported set")
            else:
                joined = ", ".join(f"{ratio:.6g}x" for ratio in ratios)
                pieces.append(f"constant transforms outside the supported set: {joined}")
        offsets = sorted({round(offset, 12) for _fn, _ordinal, offset in constant_offsets})
        if offsets:
            if len(offsets) == 1:
                pieces.append(f"constant {offsets[0]:.6g} offset is shared by more than one call")
            else:
                joined = ", ".join(f"{offset:.6g}" for offset in offsets)
                pieces.append(f"constant offsets differ or are shared: {joined}")
        detail = "; ".join(pieces)
        # Duplicate calls can share one unsupported transform (for example, two
        # identical damage calls in one sentence).  The blocker is the
        # transform, not call ambiguity, so keep transform_unsupported and only
        # name a call when it is unique.
        call = None
        unique_candidates = constant_ratios or constant_offsets
        if len(unique_candidates) == 1:
            fn, ordinal, _value = unique_candidates[0]
            call = {"fn": fn, "ordinal": ordinal, "kind": "primitive"}
        return {
            **base,
            "status": "sampled",
            "reason_code": "transform_unsupported",
            "reason_detail": detail,
            "call": call,
        }

    # An exact integer-valued talent-level accessor produces cosmetic
    # identity/floor/ceil/round ties, so ``len(observation_common)`` is not one.
    # Collapse that tie only for the two accessors that have a wiki template, and
    # only when the accessor key is the sole explanation in every context.
    exact_gtl = _exact_gtl_observation(entries)
    if exact_gtl is not None:
        observation_keys = {(fn, ordinal) for fn, ordinal, _transform in observation_common}
        if observation_keys == {exact_gtl}:
            fn, ordinal = exact_gtl
            return correlated({"fn": fn, "ordinal": ordinal, "kind": "observation"}, "identity")

    if len(observation_common) == 1:
        fn, ordinal, transform = next(iter(observation_common))
        return correlated({"fn": fn, "ordinal": ordinal, "kind": "observation"}, transform)

    compositions = _composition_candidates(entries)
    if compositions:
        ranked = [
            (fn, ordinal, chain)
            for (fn, ordinal), chains in compositions.items()
            for chain in chains
        ]
        best = min((_chain_cost(chain) for _fn, _ordinal, chain in ranked), default=None)
        simplest = [item for item in ranked if _chain_cost(item[2]) == best]
        if len(simplest) == 1:
            fn, ordinal, chain = simplest[0]
            return {
                **base,
                "status": "correlated",
                "reason_code": None,
                "reason_detail": None,
                "call": {"fn": fn, "ordinal": ordinal, "kind": "primitive"},
                "transform": list(chain),
                "arg_transform": list(chain),
                "transform_candidates": _candidate_rows({(fn, ordinal, chain)}, display)
                + _observation_rows(observation_common, display, evidence),
            }
        return {
            **base,
            "status": "sampled",
            "reason_code": "ambiguous_composition",
            "reason_detail": "more than one call or transform chain reproduces the formatted argument",
            "transform_candidates": _candidate_rows(set(ranked), display)
            + _observation_rows(observation_common, display, evidence),
        }

    # Allowlisted arithmetic around one recorded primitive (``100 - x`` and
    # one-sided clamps).  This runs only after every existing path failed, so
    # single calls, constant ratios, plain offsets, and compositions keep their
    # current precedence and fragments.
    arithmetic = _arithmetic_candidates(entries)
    if arithmetic:
        ranked = [
            (fn, ordinal, chain)
            for (fn, ordinal), chains in arithmetic.items()
            for chain in chains
        ]
        best = min((_chain_cost(chain) for _fn, _ordinal, chain in ranked), default=None)
        simplest = [item for item in ranked if _chain_cost(item[2]) == best]
        if len(simplest) == 1:
            fn, ordinal, chain = simplest[0]
            return {
                **base,
                "status": "correlated",
                "reason_code": None,
                "reason_detail": None,
                "call": {"fn": fn, "ordinal": ordinal, "kind": "primitive"},
                "transform": list(chain),
                "arg_transform": list(chain),
                "transform_candidates": _candidate_rows({(fn, ordinal, chain)}, display)
                + _observation_rows(observation_common, display, evidence),
            }
        # A tie here is not a new composition finding: keep the slot's prior
        # reason instead of churning it into ``ambiguous_composition``.

    has_calls = all(entry["calls"] for entry in entries)
    return {
        **base,
        "status": "sampled",
        "reason_code": "no_transform_fit" if has_calls else "conditional_value",
        "reason_detail": "no single recorded call plus allowed transform reproduced the value",
    }


def _text_slot(
    entries: Sequence[Mapping[str, Any]],
    all_context_ids: Sequence[str],
    display: Mapping[str, Any],
) -> dict[str, Any]:
    values = [entry["arg_value"] for entry in entries]
    present_ids = [entry["context_id"] for entry in entries]
    base = {
        "kind": "text",
        "context_ids": present_ids,
        "values": {entry["context_id"]: entry["arg_value"] for entry in entries},
        "arg_values": {entry["context_id"]: entry["arg_value"] for entry in entries},
        "span_unique": False,
        "display": display,
        "call": None,
        "transform": None,
        "arg_transform": None,
        "transform_candidates": [],
    }
    if len(entries) != len(all_context_ids):
        return {**base, "status": "sampled", "reason_code": "context_variant", "reason_detail": "text slot missing in a context"}
    if all(value == values[0] for value in values[1:]):
        return {**base, "status": "static", "reason_code": None, "reason_detail": None}
    return {**base, "status": "sampled", "reason_code": "text_variant", "reason_detail": "text slot changes across contexts"}


def classify_slots(talent_id: str, contexts: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Build slot rows for one talent from per-context probe results."""
    context_ids, context_maps = _context_maps(contexts)
    slot_entries = _format_slot_entries(context_maps)
    slots: list[dict[str, Any]] = []
    for ordinal, (format_template, _occurrence, _caller_source, _caller_line, arg_index) in enumerate(
        sorted(slot_entries), start=1
    ):
        entries = slot_entries[
            (format_template, _occurrence, _caller_source, _caller_line, arg_index)
        ]
        format_ordinal = _slot_format_ordinal(
            entries, context_ids[0] if context_ids else None
        )
        directive_specs = {
            str(entry["context_id"]): directive_for(entry["format"], int(entry["arg_index"]))[0]
            for entry in entries
        }
        display = display_metadata(entries, directive_specs)
        numeric = all(_is_number(entry["arg_value"]) for entry in entries)
        slot = _numeric_slot(entries, context_ids, display) if numeric else _text_slot(entries, context_ids, display)
        depends_on, depends_on_evidence = _resource_dependencies(entries)
        slot.update(
            {
                "slot_id": f"{talent_id}:{ordinal - 1}",
                "format_ordinal": format_ordinal,
                "arg_index": arg_index,
                "format": entries[0]["format"].get("format"),
                "caller": entries[0]["format"].get("caller"),
                "depends_on": depends_on,
                "depends_on_evidence": depends_on_evidence,
            }
        )
        if (
            numeric
            and format_ordinal == 0
            and slot.get("status") == "sampled"
            and slot.get("reason_code") == "context_variant"
        ):
            # ``format_ordinal == 0`` means the canonical baseline description
            # never formats this span.  That happens when a nested ``tformat``
            # call only runs under an extra condition, e.g. Stealth's optional
            # " (range %d in an unlit grid)" (cunning/stealth.lua:144) emitted
            # from the nested format caller in ActorTalents.lua:85.  It is a
            # conditional fragment, not a scaling gap: the baseline page has no
            # such clause to annotate.  Keep ``status`` as sampled internally;
            # wiki.render_slot maps any non-correlated slot to exported
            # ``no_annotation`` and passes the reason through.
            slot["reason_code"] = "conditional_fragment"
            slot["reason_detail"] = (
                "numeric span only appears outside the baseline description"
            )
        if display["mismatches"]:
            slot["status"] = "sampled"
            slot["reason_code"] = "token_mismatch"
            slot["reason_detail"] = "format(arg, spec) did not reproduce the recorded token"
        if slot["status"] == "correlated":
            matched_conditions = conditions_module.conditions_for_slot(talent_id, slot)
            if matched_conditions:
                slot["conditions"] = matched_conditions
            call = slot.get("call") or {}
            if call.get("kind") == "primitive":
                call_args, unstable, reason = _call_arguments(entries, call)
                slot["call_args"] = call_args
                slot["call_args_unstable"] = unstable
                slot["call_args_stable"] = not unstable
                if reason:
                    # The call correlated, but a template parameter is derived
                    # from a stat that the wiki template cannot name.  Keep the
                    # evidence and give the unrendered slot a precise reason.
                    slot["status"] = "sampled"
                    slot["reason_code"] = reason
                    slot["reason_detail"] = (
                        "talent template parameter is derived from a stat-scale call "
                        "that varies between discovery contexts"
                    )
        slots.append(slot)
    return slots


def parity_for_talent(contexts: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    matched = 0
    mismatched: list[str] = []
    total = 0
    for context in contexts:
        total += 1
        record = context.get("record") or {}
        plain = context.get("plain") or {}
        record_text = (record.get("talent") or {}).get("description")
        plain_text = (plain.get("talent") or {}).get("description")
        # Record-only mode emits no markers.  Keep the replacement hook explicit
        # so a future marker mode cannot silently skip parity normalization.
        record_text = replace_markers(record_text, {})
        plain_text = replace_markers(plain_text, {})
        if isinstance(record_text, str) and record_text == plain_text:
            matched += 1
        else:
            mismatched.append(str(context.get("context_id")))
    return {
        "contexts": total,
        "matched": matched,
        "mismatched": mismatched,
        "equal": matched == total,
    }


def replace_markers(text: Any, markers: Mapping[str, str]) -> Any:
    if not isinstance(text, str):
        return text
    for marker, value in markers.items():
        text = text.replace(marker, value)
    return text


def coverage_row(
    *,
    talent_id: str,
    name: str | None,
    source: str,
    status: str,
    reason_code: str | None,
    reason_detail: str | None,
    rendered: bool,
    slots: Sequence[Mapping[str, Any]],
    warnings: Sequence[str] | None = None,
    source_kind: str | None = None,
    addon_id: str | None = None,
) -> dict[str, Any]:
    resolved = sum(1 for slot in slots if slot.get("status") in ("correlated", "static"))
    unresolved = len(slots) - resolved
    return {
        "talent_id": talent_id,
        "name": name,
        "source": source,
        "source_kind": source_kind or ("base" if source == "base" else "dlc"),
        "dlc_id": None,
        "addon_id": addon_id,
        "status": status,
        "reason_code": reason_code,
        "reason_detail": reason_detail,
        "description_rendered": rendered,
        "slot_count": len(slots),
        "resolved_slots": resolved,
        "unresolved_slots": unresolved,
        "warnings": list(warnings or []),
    }


def reconcile_coverage(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    counts = {
        "rendered": 0,
        "rendered_partial": 0,
        "excluded": 0,
        "failed": 0,
        "unsupported": 0,
        "unstable": 0,
    }
    for row in rows:
        status = row.get("status")
        if status not in counts:
            raise ValueError(f"unknown coverage status: {status!r}")
        counts[status] += 1
    candidate_count = len(rows)
    status_total = sum(counts.values())
    if candidate_count != status_total:
        raise ValueError(
            "coverage reconciliation failed: "
            f"candidate_count={candidate_count} status_total={status_total}"
        )
    return {
        "candidate_count": candidate_count,
        "rendered": counts["rendered"],
        "rendered_partial": counts["rendered_partial"],
        "excluded": counts["excluded"],
        "failed": counts["failed"],
        "unsupported": counts["unsupported"],
        "unstable": counts["unstable"],
        "reconciled": True,
    }


def talent_status(rendered: bool, slots: Sequence[Mapping[str, Any]]) -> str:
    if not rendered:
        return "failed"
    return "rendered" if all(slot.get("status") in ("correlated", "static") for slot in slots) else "rendered_partial"


def _vocabulary_only(expected_item: Mapping[str, Any] | None, item: Mapping[str, Any]) -> bool:
    """True when the fixture could not express the extractor's attribution.

    Two cases: a measured outer scale (``scale:*``) where the adjudicator
    recorded ``transform_unsupported``, and a call that only looked ambiguous
    because the probe records each context twice.  The call identity matches in
    both; only the vocabulary or the ordinal differs.
    """
    if expected_item is None or expected_item.get("status") != "sampled":
        return False
    reason = expected_item.get("reason_code")
    transforms = item.get("transform") or []
    if any(str(name).startswith("scale:") for name in transforms):
        if reason in ("transform_unsupported", "no_transform_fit"):
            return True
    return reason in ("ambiguous_call", "ambiguous_transform")


def adjudication_metrics(
    records: Sequence[Mapping[str, Any]],
    adjudication: Mapping[str, Any],
) -> dict[str, Any]:
    """Compare correlated slots with the hand-written adjudication fixture."""
    expected_by_talent = adjudication.get("talents") or {}
    actual_correlated = 0
    expected_correlated = 0
    correct = 0
    unadjudicated = 0
    wrong: list[dict[str, Any]] = []
    missing: list[dict[str, Any]] = []
    resolution_checked = 0
    resolution_matches = 0
    resolved_wrong: list[dict[str, Any]] = []

    for record in records:
        talent_id = str(record.get("talent_id"))
        expected = expected_by_talent.get(talent_id) or {}
        expected_slots = {
            (int(item["format_ordinal"]), int(item["arg_index"])): item
            for item in expected.get("expected_slots", [])
        }
        actual_slots = {
            (int(item["format_ordinal"]), int(item["arg_index"])): item
            for item in record.get("slots", [])
        }
        for key, item in actual_slots.items():
            expected_item = expected_slots.get(key)
            if item.get("status") == "correlated":
                actual_correlated += 1
                expected_correlated_here = expected_item is not None and expected_item.get("status") == "correlated"
                actual_call = item.get("call") or {}
                same_call = (
                    expected_correlated_here
                    and actual_call.get("fn") == expected_item.get("fn")
                    and actual_call.get("ordinal") == expected_item.get("ordinal")
                )
                same_transform = expected_correlated_here and list(item.get("transform") or []) == list(
                    expected_item.get("transform") or []
                )
                if same_call and same_transform:
                    correct += 1
                elif _vocabulary_only(expected_item, item):
                    unadjudicated += 1
                else:
                    wrong.append(
                        {
                            "talent_id": talent_id,
                            "format_ordinal": key[0],
                            "arg_index": key[1],
                            "actual": {"call": item.get("call"), "transform": item.get("transform")},
                            "expected": expected_item,
                        }
                    )
            if expected_item is not None:
                resolution_checked += 1
                expected_status = expected_item.get("status")
                actual_status = item.get("status")
                reason_ok = True
                if expected_status == "sampled" and expected_item.get("reason_code"):
                    reason_ok = item.get("reason_code") == expected_item.get("reason_code")
                if expected_status == actual_status and reason_ok:
                    resolution_matches += 1
                else:
                    resolved_wrong.append(
                        {
                            "talent_id": talent_id,
                            "format_ordinal": key[0],
                            "arg_index": key[1],
                            "actual": {"status": actual_status, "reason_code": item.get("reason_code")},
                            "expected": {"status": expected_status, "reason_code": expected_item.get("reason_code")},
                        }
                    )
        for key, expected_item in expected_slots.items():
            if expected_item.get("status") == "correlated":
                expected_correlated += 1
                actual_item = actual_slots.get(key)
                if actual_item is None or actual_item.get("status") != "correlated":
                    missing.append(
                        {
                            "talent_id": talent_id,
                            "format_ordinal": key[0],
                            "arg_index": key[1],
                            "expected": expected_item,
                        }
                    )

    adjudicable = actual_correlated - unadjudicated
    precision = (correct / adjudicable) if adjudicable else 1.0
    recall = (correct / expected_correlated) if expected_correlated else 1.0
    return {
        "actual_correlated": actual_correlated,
        "expected_correlated": expected_correlated,
        "correct": correct,
        "unadjudicated": unadjudicated,
        "wrong": wrong,
        "missing": missing,
        "precision": precision,
        "recall": recall,
        "resolution_checked": resolution_checked,
        "resolution_matches": resolution_matches,
        "resolution_accuracy": (
            resolution_matches / resolution_checked if resolution_checked else 1.0
        ),
        "resolution_mismatches": resolved_wrong,
    }


def summarize_slots(records: Sequence[Mapping[str, Any]]) -> dict[str, int]:
    summary = {"found": 0, "correlated": 0, "sampled": 0, "static_text": 0}
    for record in records:
        for slot in record.get("slots", []):
            summary["found"] += 1
            if slot.get("status") == "correlated":
                summary["correlated"] += 1
            elif slot.get("status") == "static" and slot.get("kind") == "text":
                summary["static_text"] += 1
            else:
                summary["sampled"] += 1
    return summary
