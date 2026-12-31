"""Project engine-validated slots onto wiki scaling templates.

The wiki does not describe scaling in prose.  It has one template per engine
scaling function (see ``docs/wiki-templates.md``); a talent description carries
the rendered range plus a superscript link to the ``Scaling`` page.

This module turns one correlated slot into one wikitext fragment.  It is pure:
no I/O, no engine calls.  The recorded ``call`` supplies the function and its
arguments, ``transform`` supplies the arithmetic the talent wraps around the
call, and reviewed ``conditions`` supply notes.

Transform policy (agreed 2026-12-02):

- pure display-unit factors (``mul100``, ``div100``, ``mul10``, ...) fold into
  the template parameters of templates whose parameters are the displayed
  value;
- every other factor is written visibly around the fragment, because folding it
  would claim a call the talent never made;
- ``floor``/``ceil``/``round`` are recorded but never rendered: no live page
  marks them and ``Scaling`` states that no convention exists.

A slot may carry a short pipeline (``["div10", "ceil"]``).  The chain is
evaluated left to right; rounding steps are recorded in ``rounding`` and only
the remaining affine steps reach the fragment, so a composition renders as its
template plus the arithmetic the reader would see.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Mapping, Sequence

from . import expr as expr_module
from . import record as record_module
from . import xexpr as xexpr_module

# ``call.fn`` -> template name.  One engine function, one template; the wiki
# documents exactly these fourteen.
TEMPLATE_BY_FN: dict[str, str] = {
    "combatTalentScale": "cts",
    "combatTalentLimit": "ctl",
    "combatLimit": "cl",
    "combatScale": "cs",
    "combatStatScale": "css",
    "combatStatLimit": "csl",
    "combatTalentIntervalDamage": "ctid",
    "combatTalentMindDamage": "ctmd",
    "combatTalentPhysicalDamage": "ctpd",
    "combatTalentSpellDamage": "ctspd",
    "combatTalentSteamDamage": "ctstmd",
    "combatTalentStatDamage": "ctstd",
    "combatTalentWeaponDamage": "ctwd",
}

# Parameter positions whose value is the displayed quantity, so a pure unit
# factor can be folded into them.  Damage and interval functions are excluded:
# their parameters feed a curve (``^1.04`` or ``rescaleDamage``) and scaling the
# parameters does not scale the result.
FOLDABLE: dict[str, tuple[int, ...]] = {
    # gtl: the two level endpoints are the displayed talent levels, so a pure
    # unit factor scales them (`{{gtl|10|50|raw}}` for a mul10 wrapper).
    "gtl": (0, 1),
    "cts": (0, 1),
    "ctl": (0, 1, 2),
    "css": (1, 2),
    "csl": (1, 2, 3),
    # cl: x, limit, y_low, x_low, y_high, x_high.  Limit and the two y values
    # are percentages; x_low/x_high are raw inputs (e.g. 500 Strength).
    "cl": (1, 2, 4),
    "cs": (1, 3),
    "ctwd": (0, 1),
}

UNIT_FACTORS: dict[str, float] = {
    "mul10": 10.0,
    "div10": 0.1,
    "mul100": 100.0,
    "div100": 0.01,
    "mul1000": 1000.0,
    "div1000": 0.001,
}

ROUNDING = ("floor", "ceil", "round")

# A5a literal channel, reused by the A2 static review.  A literal is plain
# display text with a source citation, never a wiki template.
LITERAL_STATUS = "literal"

# Parameters the template actually reads, in ``_params`` order.  Positions that
# are context inputs (``combatScale`` x, damage-function spellpower override,
# ``combatTalentStatDamage`` no-dr) are excluded: they vary between discovery
# contexts without changing the template.
USED_PARAM_INDEX: dict[str, tuple[int, ...]] = {
    "cts": (0, 1, 2, 3, 4, 5),
    "ctl": (0, 1, 2, 3, 4),
    "cs": (1, 2, 3, 4, 5, 6, 7),
    "cl": (1, 2, 3, 4, 5),
    "css": (0, 1, 2, 3, 4, 5),
    "csl": (0, 1, 2, 3),
    "ctid": (0, 1, 2, 3),
    "ctmd": (0, 1),
    "ctpd": (0, 1),
    "ctspd": (0, 1),
    "ctstmd": (0, 1),
    "ctstd": (0, 1, 2),
    "ctwd": (0, 1, 2),
    "gtl": (0, 1),
}


def _template_args_usable(slot: Mapping[str, Any], template: str) -> bool:
    """False when an argument the template reads moved between contexts."""
    unstable = set(slot.get("call_args_unstable") or [])
    if not unstable:
        # Older artifacts only stored the boolean.
        return bool(slot.get("call_args_stable", True))
    if -1 in unstable:
        return False
    args = slot.get("call_args") or []
    offset = 1 if args and isinstance(args[0], str) and args[0].startswith("T_") else 0
    used = USED_PARAM_INDEX.get(template, ())
    return not any(index + offset in unstable for index in used)


def _is_nil(value: Any) -> bool:
    return isinstance(value, Mapping) and bool(value.get("__nil"))


def _literal_evidence_ok(
    slot: Mapping[str, Any], review: Mapping[str, Any]
) -> bool:
    """Check optional discovery-evidence corroboration for a literal row.

    ``T_LIVING_LIGHTNING:3`` spells ``Max Life * 0.2`` using the approved
    ``Max Life`` label; the formula needs the discovery grid's ``max_life``
    value to corroborate the recorded token (``energy-alchemy.lua:203-213``).
    Missing or inconsistent discovery evidence fails closed.
    """
    expected = review.get("require_discovery_token")
    if expected is None:
        return True
    values = slot.get("values")
    if not isinstance(values, Mapping) or not values or "baseline" not in values:
        return False
    if any(str(token) != str(expected) for token in values.values()):
        return False
    arg_values = slot.get("arg_values")
    if not isinstance(arg_values, Mapping) or not arg_values:
        return False
    try:
        target = float(expected)
    except (TypeError, ValueError):
        return False
    for value in arg_values.values():
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return False
        if abs(float(value) - target) > 1e-9:
            return False
    return True


def _num(value: Any) -> str:
    """Format one template parameter without trailing float noise."""
    if value is None or _is_nil(value):
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str):
        return value
    number = float(value)
    if number.is_integer():
        return str(int(number))
    return f"{number:.4f}".rstrip("0").rstrip(".")


def _params(slot: Mapping[str, Any]) -> list[Any] | None:
    args = slot.get("call_args")
    if not isinstance(args, list):
        return None
    # Talent-based functions take the talent table as their first argument; the
    # recorder stores its id string.
    if args and isinstance(args[0], str) and args[0].startswith("T_"):
        return args[1:]
    return args


def _template_call(name: str, params: Sequence[str]) -> str:
    return "{{" + name + "|" + "|".join(str(item) for item in params) + "}}"


def _cts(params: Sequence[Any]) -> tuple[list[str], list[str]]:
    """``combatTalentScale(t, low, high, power, add, shift, raw)``."""
    low, high = _num(params[0]), _num(params[1])
    power = None if len(params) <= 2 or _is_nil(params[2]) else params[2]
    add = None if len(params) <= 3 or _is_nil(params[3]) else params[3]
    shift = None if len(params) <= 4 or _is_nil(params[4]) else params[4]
    raw = bool(params[5]) if len(params) > 5 and params[5] else False
    extra = [value for value in (add, shift) if value not in (None, 0, 0.0)]
    has_power = power not in (None, 0.5)
    add_text = f"{_num(add)}A" if add not in (None, 0, 0.0) else ""
    shift_text = f"{_num(shift)}S" if shift not in (None, 0, 0.0) else ""
    if not extra and not has_power and not raw:
        return [low, high], []
    if not extra and not has_power and raw:
        # Documented short form: ``{{cts|4|15|raw}}``.
        return [low, high, "raw"], []
    # ``raw`` is parameter 6.  Every unused optional before it stays as an
    # empty positional parameter, otherwise ``add``-only plus ``raw`` would
    # put ``raw`` in the shift slot.
    out = [low, high]
    if has_power:
        out.append(_num(power))
    else:
        out.append("")
    if add_text:
        out.append(add_text)
    elif shift_text or raw:
        out.append("")
    if shift_text:
        out.append(shift_text)
    elif raw:
        out.append("")
    if raw:
        out.append("raw")
    return out, []


def _ctl(params: Sequence[Any]) -> tuple[list[str], list[str]]:
    """``combatTalentLimit(t, limit, low, high, raw, mastery)``.

    The mastery override goes in a fifth parameter (``Template:Ctl`` extension
    agreed 2026-12-02; the wiki edit is queued for the mass edit).  ``raw``
    keeps its position, so a mastery without ``raw`` leaves a blank fourth
    parameter.
    """
    limit = _num(params[0]) if len(params) > 0 else ""
    low = _num(params[1]) if len(params) > 1 else ""
    high = _num(params[2]) if len(params) > 2 else ""
    raw = bool(params[3]) if len(params) > 3 and params[3] else False
    mastery = None if len(params) <= 4 or _is_nil(params[4]) else params[4]
    out = [limit, low, high]
    if raw:
        out.append("raw")
    if mastery is not None and mastery not in (1, 1.0):
        if not raw:
            out.append("")
        out.append(_num(mastery))
    return out, []


def _cs_like(params: Sequence[Any], name: str) -> tuple[list[str], list[str]]:
    """``combatScale``/``combatLimit`` take a free-text x expression first."""
    values = [_num(item) for item in params]
    if name == "cl":
        # x, limit, y_low, x_low, y_high, x_high
        out = ["<x>"] + values[1:6]
    else:
        # x, y_low, x_low, y_high, x_high, power, add, shift
        out = ["<x>"] + values[1:5]
        if len(values) > 5 and values[5] not in ("", "0.5"):
            out.append(values[5])
        if len(values) > 6 and values[6] not in ("", "0"):
            out.extend(["", f"{values[6]}A"])
        if len(values) > 7 and values[7] not in ("", "0"):
            out.extend(["", "", f"{values[7]}S"])
    return out, ["x"], None


def _stat_name(value: Any) -> str:
    text = _num(value)
    return text[:1].upper() + text[1:] if text else text


def _render_args(
    name: str, slot: Mapping[str, Any]
) -> tuple[list[str] | None, list[str], str | None]:
    """Return ``(template_params, manual_fields, reason)`` for one slot."""
    params = _params(slot)
    if params is None:
        return None, [], "call arguments were not recorded"
    if name == "cts":
        out, manual = _cts(params)
        return out, manual, None
    if name == "ctl":
        out, _ = _ctl(params)
        return out, [], None
    if name == "cs":
        return _cs_like(params, "cs")
    if name == "cl":
        return _cs_like(params, "cl")
    if name == "css":
        # stat, low, high, power, add, shift
        out = [_stat_name(params[0]), _num(params[1]), _num(params[2])]
        if len(params) > 3 and not _is_nil(params[3]):
            out.append(_num(params[3]))
        return out, [], None
    if name == "csl":
        # stat, limit, low, high
        out = [_stat_name(params[0]), _num(params[1]), _num(params[2]), _num(params[3])]
        return out, [], None
    if name == "ctid":
        # stat, min, max, stat_weight
        out = [_stat_name(params[0]), _num(params[1]), _num(params[2])]
        if len(params) > 3 and params[3] not in (None, 0.5, 0.5):
            out.append(_num(params[3]))
        return out, [], None
    if name in ("ctmd", "ctpd", "ctspd", "ctstmd"):
        out = [_num(params[0]), _num(params[1])]
        return out, [], None
    if name == "ctstd":
        out = [_stat_name(params[0]), _num(params[1]), _num(params[2])]
        return out, [], None
    if name == "ctwd":
        out = [_num(params[0]), _num(params[1])]
        if len(params) > 2 and not _is_nil(params[2]):
            out.append(_num(params[2]))
        return out, [], None
    return None, [], f"no wiki template for {name}"


def _fold_unit(name: str, params: list[str], factor: float) -> list[str]:
    foldable = FOLDABLE.get(name, ())
    out = list(params)
    for index in foldable:
        if index >= len(out):
            continue
        try:
            out[index] = _num(float(out[index]) * factor)
        except (TypeError, ValueError):
            continue
    # The percent sign is not part of the value.  The engine format string
    # already prints it (`%%`), so it stays in the sentence; putting it inside
    # the parameter too would render `212%%`.  Live pages fold it into the
    # parameter and drop it from the prose, which renders identically.
    return out


def _transform_chain(slot: Mapping[str, Any]) -> list[str]:
    """Return the slot's transform pipeline, left to right."""
    transforms = slot.get("transform")
    if isinstance(transforms, str):
        chain = [transforms]
    else:
        chain = [str(item) for item in (transforms or []) if item]
    return chain or ["identity"]


def _rounding_claim(chain: Sequence[str]) -> str | list[str] | None:
    """Name the rounding step(s) a composed slot records."""
    ops = [name for name in chain if name in ROUNDING]
    if not ops:
        return None
    return ops[0] if len(ops) == 1 else ops


def _unit_wrapper(transform: str) -> tuple[str, str]:
    factor = UNIT_FACTORS[transform]
    if factor < 1:
        return "div", _num(1.0 / factor)
    return "mul", _num(factor)


def _compose_fragment(
    template: str, params: Sequence[str], chain: Sequence[str]
) -> tuple[list[str], str]:
    """Render a short pipeline as template parameters plus visible arithmetic."""
    folded = list(params)
    wrappers: list[tuple[str, str]] = []
    for transform in chain:
        if transform == "identity" or transform in ROUNDING:
            continue
        if transform in UNIT_FACTORS:
            if template in FOLDABLE and not wrappers:
                folded = _fold_unit(template, folded, UNIT_FACTORS[transform])
            else:
                wrappers.append(_unit_wrapper(transform))
            continue
        wrapper = _wrapper(transform)
        if wrapper is not None:
            wrappers.append(wrapper)
    fragment = _template_call(template, folded)
    for wrapper in wrappers:
        fragment = _apply_wrapper(fragment, *wrapper)
    return folded, fragment


def _wrapper(transform: str) -> tuple[str, str] | None:
    """Return ``(kind, operand)`` for a structural transform."""
    if transform.startswith(record_module.SCALE_TRANSFORM_PREFIX):
        spelling = transform[len(record_module.SCALE_TRANSFORM_PREFIX) :]
        factor = record_module.scale_factor(transform)
        if factor is None or factor == 1.0:
            return None
        if "/" in spelling:
            numerator, denominator = spelling.split("/", 1)
            if numerator == "1":
                return "div", denominator
            return "mul", _num(factor)
        return "mul", _num(factor)
    if transform.startswith(record_module.OFFSET_TRANSFORM_PREFIX):
        offset = record_module.offset_value(transform)
        if offset is None or offset == 0:
            return None
        return "add", _num(offset)
    if transform == "neg":
        return "neg", ""
    bound = record_module.subfrom_value(transform)
    if bound is not None:
        return "subfrom", _num(bound)
    bound = record_module.clampmin_value(transform)
    if bound is not None:
        return "min", _num(bound)
    bound = record_module.clampmax_value(transform)
    if bound is not None:
        return "max", _num(bound)
    return None


def _apply_wrapper(fragment: str, kind: str, operand: str) -> str:
    if kind == "div":
        return f"({fragment} / {operand})"
    if kind == "mul":
        return f"({fragment} * {operand})"
    if kind == "add":
        if operand.startswith("-"):
            return f"({operand[1:]} - {fragment})"
        return f"{operand} + {fragment}"
    if kind == "neg":
        return f"-({fragment})"
    if kind == "subfrom":
        return f"{operand} - {fragment}"
    if kind == "min":
        return f"min({operand}, {fragment})"
    if kind == "max":
        return f"max({operand}, {fragment})"
    return fragment


def _range_from_values(
    slot: Mapping[str, Any], fn: str
) -> tuple[str, str] | None:
    values = slot.get("arg_values") or {}
    if fn == "getTalentLevelRaw":
        # ``getTalentLevelRaw`` returns the stored talent level, which only the
        # ``raw-N`` contexts vary (``game/engines/default/engine/interface/
        # ActorTalents.lua:906``).  ``raw-0`` is deliberately excluded: 0 means
        # untrained and is outside the documented 1-5 talent-level range, so the
        # template endpoints are the recorded level-1 and level-5 contexts.  The
        # recorded arg values are post-transform, so the slot's transform must
        # reproduce them from 1 and 5; a mismatch means this is not the plain
        # accessor shape and the slot must fail closed.
        low = values.get("raw-1")
        high = values.get("raw-5")
        if not isinstance(low, (int, float)) or not isinstance(high, (int, float)):
            return None
        try:
            chain = _transform_chain(slot)
            if not record_module.close(record_module.apply_chain(chain, 1), low):
                return None
            if not record_module.close(record_module.apply_chain(chain, 5), high):
                return None
        except (KeyError, TypeError, ValueError):
            return None
        return _num(1), _num(5)
    # ``getTalentLevel`` applies mastery (``ActorTalents.lua:913``), so its
    # params are the effective-level endpoints already recorded by the
    # effective-1/effective-5 contexts.
    low = values.get("effective-1")
    high = values.get("effective-5")
    if not isinstance(low, (int, float)) or not isinstance(high, (int, float)):
        return None
    return _num(low), _num(high)


def _merge_review_notes(
    base: Mapping[str, Any], review: Mapping[str, Any]
) -> list[dict[str, Any]]:
    return list(base.get("notes") or []) + list(review.get("notes") or [])


def _notes(slot: Mapping[str, Any]) -> list[dict[str, Any]]:
    notes: list[dict[str, Any]] = []
    for item in slot.get("conditions") or []:
        if not isinstance(item, Mapping):
            continue
        conditions = item["conditions"] if "conditions" in item else [item]
        for condition in conditions or []:
            notes.append(
                {
                    "text": condition.get("detail"),
                    "kind": condition.get("kind"),
                    "evidence": condition.get("evidence"),
                    "source": "source_reviewed",
                }
            )
    return notes


# A2 source review (2026-12-09).  The phase-5 discovery grid left these
# slots ``assumed_static``.  Reading the talent source separates a true
# constant from a value that depends on equipment, learned state, or talent
# level.  A literal is the rendered display value (for example ``1.00`` for a
# ``%0.2f`` directive), not a template fragment.  The review applies only to
# the exact slot id and only while the slot is still ``assumed_static``, so a
# future correlated or differently-sampled slot is never overridden.  F4
# (2026-12-14) replaces the Defiling Touch level-scaling reason with its exact
# literal and promotes Time Stop to the PM/Extension carrier below.  The
# Balance/Block/Dig reason-only rows anchor the reviewed variable text and still
# carry no literal.
SOURCE_PROVEN_STATIC: dict[str, dict[str, Any]] = {
    # Source-proven constants: a literal return, fixed radius, or fixed duration.
    "T_EMERGENCY_STEAM_PURGE:0": {
        "literal": {
            "text": "3",
            "source": "game/addons/tome-orcs/tome-orcs/data/talents/steam/engineering.lua:29",
        },
    },
    "T_GESTURE_OF_MALICE:1": {
        "literal": {
            "text": "5",
            "source": "game/modules/tome/data/talents/cursed/gestures.lua:217",
        },
    },
    "T_GOLEM_DESTRUCT:0": {
        "literal": {
            "text": "4",
            "source": "game/modules/tome/data/talents/spells/golem.lua:437",
        },
    },
    "T_PSYCHOMETRY:1": {
        "literal": {
            "text": "200",
            "source": "game/modules/tome/data/talents/psionic/mentalism.lua:29",
        },
    },
    "T_RESOLVE:1": {
        "literal": {
            "text": "1.00",
            "source": "game/modules/tome/data/talents/gifts/antimagic.lua:30",
        },
    },
    "T_SELF_SACRIFICE:0": {
        "literal": {
            "text": "2",
            "source": "game/modules/tome/data/talents/cursed/self-hatred.lua:31",
        },
    },
    "T_TIME_STOP:1": {
        "literal": {
            "text": "100",
            "source": "game/modules/tome/data/talents/chronomancy/speed-control.lua:101",
        },
    },
    # Phase 6 cohort v2 static literals (P6-1, 2026-12-15).  Each row is a
    # source-proven constant; the shared guard below still requires the exact
    # slot id plus ``assumed_static``, so foreign reasons fail closed.
    "T_ANARCHIC_WALK:0": {
        "literal": {
            "text": "8",
            "source": (
                "game/addons/tome-cults/tome-cults/data/talents/demented/"
                "beyond-sanity.lua:66,93-95"
            ),
        },
    },
    "T_ARROW_STITCHING:1": {
        "literal": {
            "text": "50",
            "source": (
                "game/modules/tome/data/talents/chronomancy/"
                "bow-threading.lua:34,117-124"
            ),
        },
    },
    "T_BACKLASH:0": {
        "literal": {
            "text": "10",
            "source": (
                "game/modules/tome/data/talents/psionic/"
                "discharge.lua:148,176-181"
            ),
        },
    },
    "T_BLADE_FLURRY:1": {
        "literal": {
            "text": "100",
            "source": (
                "game/modules/tome/data/talents/cunning/"
                "lethality.lua:101,137-139"
            ),
        },
    },
    "T_CONTINGENCY:1": {
        "literal": {
            "text": "50",
            "source": (
                "game/modules/tome/data/talents/chronomancy/"
                "chronomancy.lua:88,151-160"
            ),
        },
    },
    "T_CONTROLLED_CHAOS:1": {
        "literal": {
            "text": "10",
            "source": (
                "game/addons/tome-cults/tome-cults/data/talents/demented/"
                "beyond-sanity.lua:148,157-161"
            ),
        },
    },
    "T_DARK_REIGN:0": {
        "literal": {
            "text": "20",
            "source": (
                "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/talents/"
                "corruptions/doom-covenant.lua:29,47-53"
            ),
        },
    },
    "T_DAUNTING_PRESENCE:0": {
        "literal": {
            "text": "6",
            "source": (
                "game/modules/tome/data/talents/techniques/"
                "conditioning.lua:109,133-139"
            ),
        },
    },
    "T_DEFILED_BLOOD:0": {
        "literal": {
            "text": "10",
            "source": (
                "game/addons/tome-cults/tome-cults/data/talents/demented/"
                "horrific-body.lua:138,154-159"
            ),
        },
    },
    "T_DESTROY_MAGIC:0": {
        "literal": {
            "text": "8",
            "source": "game/modules/tome/data/talents/misc/objects.lua:385,429-432",
        },
    },
    "T_DIRGE_OF_PESTILENCE:1": {
        "literal": {
            "text": "5",
            "source": (
                "game/modules/tome/data/talents/celestial/"
                "dirge.lua:163,205-208"
            ),
        },
    },
    "T_GHOUL:1": {
        "literal": {
            "text": "50",
            "source": "game/modules/tome/data/talents/undeads/ghoul.lua:27,35-36",
        },
    },
    "T_GLACIAL_VAPOUR:1": {
        "literal": {
            "text": "8",
            "source": "game/modules/tome/data/talents/spells/water.lua:87,108-112",
        },
    },
    "T_HEALING_INVERSION:0": {
        "literal": {
            "text": "4",
            "source": (
                "game/modules/tome/data/talents/corruptions/"
                "vile-life.lua:136,155-157"
            ),
        },
    },
    "T_HOPE_WANES:0": {
        "literal": {
            "text": "8",
            "source": (
                "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/talents/"
                "corruptions/oppression.lua:226-228,247-248"
            ),
        },
    },
    "T_HURRICANE_THROW:1": {
        "literal": {
            "text": "1",
            "source": (
                "game/modules/tome/data/talents/techniques/"
                "grappling.lua:263-265,337-339"
            ),
        },
    },
    "T_ICE_CLAW:1": {
        "literal": {
            "text": "3",
            "source": "game/modules/tome/data/talents/gifts/cold-drake.lua:31,71-75",
        },
    },
    "T_MIND_LINK:1": {
        "literal": {
            "text": "14",
            "source": (
                "game/modules/tome/data/talents/psionic/"
                "mentalism.lua:241,290-295"
            ),
        },
    },
    "T_MIRROR_WALL:0": {
        "literal": {
            "text": "3",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/celestial/"
                "reflection.lua:148-149,246-250"
            ),
        },
    },
    "T_RECKLESS_STRIKE:1": {
        "literal": {
            "text": "25",
            "source": (
                "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/talents/"
                "corruptions/brutality.lua:140,188"
            ),
        },
    },
    "T_RETHREAD:1": {
        "literal": {
            "text": "3",
            "source": (
                "game/modules/tome/data/talents/chronomancy/"
                "timeline-threading.lua:38,113-116"
            ),
        },
    },
    "T_ROCKET_POD:0": {
        "literal": {
            "text": "2",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                "artillery.lua:35,81-82"
            ),
        },
    },
    "T_ROCKSWALLOW:0": {
        "literal": {
            "text": "20",
            "source": (
                "game/modules/tome/data/talents/gifts/"
                "earthen-vines.lua:149,174-177"
            ),
        },
    },
    "T_ROCKWALK:0": {
        "literal": {
            "text": "20",
            "source": (
                "game/modules/tome/data/talents/gifts/"
                "earthen-vines.lua:103,134-137"
            ),
        },
    },
    "T_STARSCAPE:0": {
        "literal": {
            "text": "8",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/celestial/"
                "void.lua:166,180-185"
            ),
        },
    },
    "T_TEMPEST_OF_METAL:0": {
        "literal": {
            "text": "30",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                "butchery.lua:84,101-106"
            ),
        },
    },
    "T_VILE_TRANSPLANT:1": {
        "literal": {
            "text": "18",
            "source": (
                "game/modules/tome/data/talents/corruptions/"
                "vile-life.lua:175,211-215"
            ),
        },
    },
    "T_WING_BUFFET:0": {
        "literal": {
            "text": "3",
            "source": "game/modules/tome/data/talents/gifts/fire-drake.lua:41,76-82",
        },
    },
    "T_ATROPHY:1": {
        "literal": {
            "text": "10",
            "source": (
                "game/addons/tome-cults/tome-cults/data/talents/demented/"
                "chronophage.lua:37,129-132"
            ),
        },
    },
    # Phase 7 cohort v3 static literals (P7-1, 2026-12-16).  Each row is a
    # source-proven constant; the shared guard below still requires the exact
    # slot id plus ``assumed_static``, so foreign reasons fail closed.
    "T_BLOOD_PACT:0": {
        "literal": {
            "text": "10",
            "source": (
                "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/talents/corruptions/"
                "doom-covenant.lua:126,146,148"
            ),
        },
    },
    "T_CACOPHONY:0": {
        "literal": {
            "text": "10",
            "source": (
                "game/addons/tome-cults/tome-cults/data/talents/demented/"
                "madness.lua:192,220-226"
            ),
        },
    },
    "T_CORPSELIGHT:0": {
        "literal": {
            "text": "3",
            "source": "game/modules/tome/data/talents/spells/grave.lua:116,128-137",
        },
    },
    "T_DIGEST:1": {
        "literal": {
            "text": "20",
            "source": (
                "game/addons/tome-cults/tome-cults/data/talents/demented/"
                "slow-death.lua:32,73-78"
            ),
        },
    },
    "T_DIRTY_FIGHTING:2": {
        "literal": {
            "text": "4",
            "source": "game/modules/tome/data/talents/cunning/dirty.lua:37,51-58",
        },
    },
    "T_EVASION:2": {
        "literal": {
            "text": "4",
            "source": "game/modules/tome/data/talents/techniques/mobility.lua:217,231-236",
        },
    },
    "T_FAN_OF_KNIVES:1": {
        "literal": {
            "text": "5",
            "source": "game/modules/tome/data/talents/techniques/throwing-knives.lua:229,273",
        },
    },
    "T_FINAL_SUNBEAM:2": {
        "literal": {
            "text": "15",
            "source": "game/modules/tome/data/talents/celestial/darkside.lua:142,179",
        },
    },
    "T_GELID_HOST:1": {
        "literal": {
            "text": "4",
            "source": "game/modules/tome/data/talents/spells/rime-wraith.lua:87,110",
        },
    },
    "T_GORESPLOSION:0": {
        "literal": {
            "text": "5",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                "sawmaiming.lua:186,221"
            ),
        },
    },
    "T_HOLD_THE_GROUND:1": {
        "literal": {
            "text": "12",
            "source": (
                "game/modules/tome/data/talents/misc/races.lua:747,768; game/modules/tome/"
                "class/Actor.lua:6865-6894"
            ),
        },
    },
    "T_HYMN_NOCTURNALIST:2": {
        "literal": {
            "text": "5.0",
            "source": "game/modules/tome/data/talents/celestial/hymns.lua:468,527",
        },
    },
    "T_INFERNO:1": {
        "literal": {
            "text": "5",
            "source": "game/modules/tome/data/talents/spells/fire.lua:195,225-228",
        },
    },
    "T_INNER_POWER:2": {
        "literal": {
            "text": "10",
            "source": (
                "game/modules/tome/data/talents/spells/enhancement.lua:161,192-195; game/"
                "modules/tome/class/Actor.lua:6865-6915"
            ),
        },
    },
    "T_LUCENT_WRATH:1": {
        "literal": {
            "text": "2",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/celestial/"
                "sol.lua:153,192-197"
            ),
        },
    },
    "T_MINDWAVE:0": {
        "literal": {
            "text": "5",
            "source": "game/addons/tome-orcs/tome-orcs/data/talents/misc/races.lua:99,116-121",
        },
    },
    "T_MIRROR_SELF:2": {
        "literal": {
            "text": "50",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/celestial/"
                "reflection.lua:362,423-428"
            ),
        },
    },
    "T_OBLITERATING_SMASH:0": {
        "literal": {
            "text": "3",
            "source": (
                "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/talents/corruptions/"
                "wrath.lua:32,56-60"
            ),
        },
    },
    "T_PANIC:0": {
        "literal": {
            "text": "4",
            "source": "game/modules/tome/data/talents/cursed/fears.lua:266,295-299",
        },
    },
    "T_PRECISE_STRIKES:0": {
        "literal": {
            "text": "10",
            "source": (
                "game/modules/tome/data/talents/techniques/"
                "combat-techniques.lua:111,123-125"
            ),
        },
    },
    "T_RECLAIM:2": {
        "literal": {
            "text": "25",
            "source": "game/modules/tome/data/talents/gifts/eyals-fury.lua:33,46-50",
        },
    },
    "T_REPROACH:1": {
        "literal": {
            "text": "3",
            "source": (
                "game/modules/tome/data/talents/cursed/punishments.lua:28,35,61-66; game/"
                "engines/default/engine/interface/ActorTalents.lua:1049-1052"
            ),
        },
    },
    "T_ROSEBLOOM:0": {
        "literal": {
            "text": "20",
            "source": "game/modules/tome/data/talents/cursed/crimson-templar.lua:192,262-270",
        },
    },
    "T_SAND_BREATH:2": {
        "literal": {
            "text": "3",
            "source": "game/modules/tome/data/talents/gifts/sand-drake.lua:193,218-223",
        },
    },
    "T_SCOUNDREL:2": {
        "literal": {
            "text": "4",
            "source": "game/modules/tome/data/talents/cunning/scoundrel.lua:62,103-109",
        },
    },
    "T_SELF_JUDGEMENT:2": {
        "literal": {
            "text": "40",
            "source": "game/modules/tome/data/talents/cursed/self-hatred.lua:163,197-203",
        },
    },
    "T_SEVERED_THREADS:0": {
        "literal": {
            "text": "15",
            "source": (
                "game/addons/tome-cults/tome-cults/data/talents/demented/"
                "chronophage.lua:142,145-150"
            ),
        },
    },
    "T_SMOKESCREEN:0": {
        "literal": {
            "text": "2",
            "source": "game/modules/tome/data/talents/cunning/artifice.lua:510,584-585",
        },
    },
    "T_SOLAR_ORB:2": {
        "literal": {
            "text": "28",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/celestial/"
                "sol.lua:33,52,102-103; game/engines/default/engine/interface/"
                "ActorTalents.lua:1049-1052"
            ),
        },
    },
    "T_STATIC_SHOT:0": {
        "literal": {
            "text": "2",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                "gunner-training.lua:123,177-182"
            ),
        },
    },
    "T_TELEPORT:2": {
        "literal": {
            "text": "15",
            "source": "game/modules/tome/data/talents/spells/conveyance.lua:182,281-282",
        },
    },
    "T_THOUGHT_FORMS:2": {
        "literal": {
            "text": "10",
            "source": "game/modules/tome/data/talents/psionic/thought-forms.lua:479,504-510",
        },
    },
    "T_TRANSCENDENT_TELEKINESIS:0": {
        "literal": {
            "text": "5",
            "source": "game/modules/tome/data/talents/psionic/kinetic-mastery.lua:30,52",
        },
    },
    "T_TWILIGHT_SURGE:2": {
        "literal": {
            "text": "5",
            "source": (
                "game/modules/tome/data/talents/celestial/star-fury.lua:115,133,136; game/"
                "engines/default/engine/interface/ActorTalents.lua:1056-1059"
            ),
        },
    },
    "T_WORMHOLE:0": {
        "literal": {
            "text": "10",
            "source": (
                "game/modules/tome/data/talents/chronomancy/"
                "spacetime-weaving.lua:137,236,240; game/engines/default/engine/interface/"
                "ActorTalents.lua:1049-1052"
            ),
        },
    },
    "T_WORM_THAT_STABS:0": {
        "literal": {
            "text": "10",
            "source": (
                "game/addons/tome-cults/tome-cults/data/talents/demented/"
                "friend-of-the-worm.lua:451,515"
            ),
        },
    },
    "T_ACCELERATE:0": {
        "literal": {
            "text": "4",
            "source": (
                "game/addons/tome-cults/tome-cults/data/talents/demented/"
                "timethief.lua:32,62,68; game/engines/default/engine/interface/"
                "ActorTalents.lua:1056-1059"
            ),
        },
    },
    "T_AGONY:0": {
        "literal": {
            "text": "5",
            "source": "game/modules/tome/data/talents/cursed/punishments.lua:276,301,306",
        },
    },
    "T_BLACK_MONOLITH:1": {
        "literal": {
            "text": "1",
            "source": (
                "game/addons/tome-cults/tome-cults/data/talents/demented/"
                "void.lua:207,281; game/engines/default/engine/interface/"
                "ActorTalents.lua:1056-1059"
            ),
        },
    },
    "T_BLINDSIDE:0": {
        "literal": {
            "text": "6",
            "source": (
                "game/modules/tome/data/talents/cursed/strife.lua:244,277; game/engines/"
                "default/engine/interface/ActorTalents.lua:1049-1052"
            ),
        },
    },
    # Phase 8 cohort v4 static literals (P8-1, 2026-12-17).  Each row is a
    # source-proven constant; the shared guard below requires the exact slot
    # id plus the row's guard reason (``assumed_static`` default), so foreign
    # reasons and existing ``ok`` slots fail closed.  ``T_CRUSADE:3``'s raw
    # discovery reason is the stale ``ambiguous_call``; ``guardian.lua:198``
    # returns the direct constant ``1``.
    "T_BLOOD_BOIL:0": {
        "literal": {
            "text": "10",
            "source": (
                "game/modules/tome/data/talents/corruptions/"
                "blood.lua:128,159-161"
            ),
        },
    },
    "T_CAUSTIC_MIRE:0": {
        "literal": {
            "text": "3",
            "source": (
                "game/modules/tome/data/talents/spells/"
                "acid-alchemy.lua:85,116-120"
            ),
        },
    },
    "T_CHARGED_SHIELD:0": {
        "literal": {
            "text": "40",
            "source": (
                "game/modules/tome/data/talents/psionic/"
                "absorption.lua:26-28,319-320,325"
            ),
        },
    },
    "T_CORONA:1": {
        "literal": {
            "text": "6",
            "source": (
                "game/modules/tome/data/talents/celestial/"
                "eclipse.lua:76,129,133"
            ),
        },
    },
    "T_CRUSADE:3": {
        "from_reason": "ambiguous_call",
        "literal": {
            "text": "1",
            "source": (
                "game/modules/tome/data/talents/celestial/"
                "guardian.lua:198,223-227"
            ),
        },
    },
    "T_DARK_WHISPERS:0": {
        "literal": {
            "text": "3",
            "source": (
                "game/addons/tome-cults/tome-cults/data/talents/demented/"
                "madness.lua:31,61-65"
            ),
        },
    },
    "T_DIG:1": {
        "literal": {
            "text": "10",
            "source": (
                "game/modules/tome/data/talents/spells/earth.lua:31,71-75"
            ),
        },
    },
    "T_DUCK_AND_DODGE:1": {
        "literal": {
            "text": "50",
            "source": (
                "game/modules/tome/data/talents/misc/races.lua:605,614,617-618"
            ),
        },
    },
    "T_FLARE:1": {
        "literal": {
            "text": "2",
            "source": (
                "game/modules/tome/data/talents/techniques/"
                "marksmanship.lua:82,112-118"
            ),
        },
    },
    "T_GRAVITY_WELL:0": {
        "literal": {
            "text": "4",
            "source": (
                "game/modules/tome/data/talents/chronomancy/"
                "gravity.lua:233,264,267"
            ),
        },
    },
    "T_KINETIC_SHIELD:0": {
        "literal": {
            "text": "40",
            "source": (
                "game/modules/tome/data/talents/psionic/"
                "absorption.lua:26-28,187-195"
            ),
        },
    },
    "T_LIGHTNING_WEB:0": {
        "literal": {
            "text": "4",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                "magnetism.lua:272,298-307"
            ),
        },
    },
    "T_MATERIALIZE_BARRIER:0": {
        "literal": {
            "text": "3",
            "source": (
                "game/modules/tome/data/talents/chronomancy/"
                "matter.lua:171,251-258"
            ),
        },
    },
    "T_MIND_BLAST:0": {
        "literal": {
            "text": "10",
            "source": (
                "game/modules/tome/data/talents/celestial/"
                "twilight.lua:164,183-187"
            ),
        },
    },
    "T_NEBULA_SPEAR:1": {
        "literal": {
            "text": "4",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/celestial/"
                "void.lua:28,100-104"
            ),
        },
    },
    "T_PSIONIC_DISRUPTION:1": {
        "literal": {
            "text": "5",
            "source": (
                "game/addons/tome-possessors/data/talents/psionic/"
                "battle-psionics.lua:78,140"
            ),
        },
    },
    "T_REABSORB:2": {
        "literal": {
            "text": "3",
            "source": (
                "game/modules/tome/data/talents/gifts/ooze.lua:158,169"
            ),
        },
    },
    "T_REACTIVE_ARMOR:2": {
        "literal": {
            "text": "25",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                "demolition.lua:116,144,146,150"
            ),
        },
    },
    "T_REALITY_FRACTURE:3": {
        "literal": {
            "text": "3",
            "source": (
                "game/addons/tome-cults/tome-cults/data/talents/demented/"
                "rift.lua:35,184,188-189"
            ),
        },
    },
    "T_RETCH:0": {
        "literal": {
            "text": "10",
            "source": (
                "game/modules/tome/data/talents/undeads/ghoul.lua:108,132,136"
            ),
        },
    },
    "T_SAVAGE_HUNTER:1": {
        "literal": {
            "text": "4",
            "source": (
                "game/modules/tome/data/talents/cursed/predator.lua:70,242; "
                "game/engines/default/engine/interface/ActorTalents.lua:1056-1060"
            ),
        },
    },
    "T_SLAM:1": {
        "literal": {
            "text": "2",
            "source": (
                "game/modules/tome/data/talents/cursed/"
                "rampage.lua:159-160,217,219-220"
            ),
        },
    },
    "T_SLASH:3": {
        "literal": {
            "text": "15",
            "source": (
                "game/modules/tome/data/talents/cursed/slaughter.lua:42-44,74-81"
            ),
        },
    },
    "T_TERMINUS:1": {
        "literal": {
            "text": "10",
            "source": (
                "game/addons/tome-cults/tome-cults/data/talents/demented/"
                "chronophage.lua:180,222,225"
            ),
        },
    },
    "T_THERMAL_SHIELD:0": {
        "literal": {
            "text": "40",
            "source": (
                "game/modules/tome/data/talents/psionic/"
                "absorption.lua:26-28,254,260"
            ),
        },
    },
    "T_TRANSCENDENT_ELECTROKINESIS:0": {
        "literal": {
            "text": "5",
            "source": (
                "game/modules/tome/data/talents/psionic/"
                "charged-mastery.lua:31,44,53"
            ),
        },
    },
    "T_TRANSCENDENT_PYROKINESIS:0": {
        "literal": {
            "text": "5",
            "source": (
                "game/modules/tome/data/talents/psionic/"
                "thermal-mastery.lua:31,44,53"
            ),
        },
    },
    "T_TYRANT:2": {
        "literal": {
            "text": "2",
            "source": (
                "game/modules/tome/data/talents/cursed/fears.lua:247,254"
            ),
        },
    },
    "T_WARDEN_S_FOCUS:0": {
        "literal": {
            "text": "120",
            "source": (
                "game/modules/tome/data/talents/chronomancy/"
                "guardian.lua:179,204,207-209"
            ),
        },
    },
    "T_WAR_HOUND:3": {
        "literal": {
            "text": "15",
            "source": (
                "game/modules/tome/data/talents/gifts/"
                "summon-melee.lua:111-118,176,181"
            ),
        },
    },
    "T_BONEYARD:0": {
        "literal": {
            "text": "5",
            "source": (
                "game/modules/tome/data/talents/spells/"
                "eradication.lua:28,32,54,64,68"
            ),
        },
    },
    "T_CELESTIAL_SURGE:0": {
        "literal": {
            "text": "50",
            "source": (
                "game/modules/tome/data/talents/celestial/"
                "circles.lua:183,211,215"
            ),
        },
    },
    "T_CORPSE_EXPLOSION:2": {
        "literal": {
            "text": "2",
            "source": (
                "game/modules/tome/data/talents/spells/"
                "master-of-flesh.lua:255,267,272"
            ),
        },
    },
    "T_FIERY_TORMENT:1": {
        "literal": {
            "text": "5",
            "source": (
                "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/talents/"
                "corruptions/torture.lua:164,181-190"
            ),
        },
    },
    "T_SPATIAL_TETHER:1": {
        "literal": {
            "text": "15",
            "source": (
                "game/modules/tome/data/talents/chronomancy/"
                "spacetime-folding.lua:259,384-392"
            ),
        },
    },
    "T_TENDRILS_ERUPTION:3": {
        "literal": {
            "text": "20",
            "source": (
                "game/addons/tome-cults/tome-cults/data/talents/demented/"
                "tentacles.lua:186,227-235"
            ),
        },
    },
    "T_HALO_OF_RUIN:0": {
        "literal": {
            "text": "2",
            "source": (
                "game/addons/tome-cults/tome-cults/data/talents/demented/"
                "nether.lua:302,317-323"
            ),
        },
    },
    "T_HEAVY_WEAPONS:0": {
        "literal": {
            "text": "5",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                "heavy-weapons.lua:34,64-81"
            ),
        },
    },
    "T_DARK_VISION:0": {
        "literal": {
            "text": "10",
            "source": (
                "game/modules/tome/data/talents/cursed/"
                "darkness.lua:364,372,375-376"
            ),
        },
    },
    "T_DECAYING_GROUNDS:0": {
        "literal": {
            "text": "5",
            "source": (
                "game/addons/tome-cults/tome-cults/data/talents/demented/"
                "scourge-drake.lua:80,101-103"
            ),
        },
    },
    "T_EXPLOSION_EXPERT:1": {
        "literal": {
            "text": "0",
            "source": (
                "game/modules/tome/data/talents/spells/"
                "explosives.lua:186-187,197"
            ),
        },
    },
    "T_GLOOM:1": {
        "literal": {
            "text": "3",
            "source": (
                "game/modules/tome/data/talents/cursed/"
                "gloom.lua:45-47,122,127"
            ),
        },
    },
    "T_HIDEOUS_VISIONS:0": {
        "literal": {
            "text": "10",
            "source": (
                "game/addons/tome-cults/tome-cults/data/talents/demented/"
                "madness.lua:75,154,157-159"
            ),
        },
    },
    "T_HIDEOUS_VISIONS:1": {
        "literal": {
            "text": "3",
            "source": (
                "game/addons/tome-cults/tome-cults/data/talents/demented/"
                "madness.lua:76,155,157-159"
            ),
        },
    },
    "T_MASS_HYSTERIA:0": {
        "literal": {
            "text": "1",
            "source": (
                "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/talents/"
                "corruptions/oppression.lua:117-119,130,146"
            ),
        },
    },
    "T_MASS_HYSTERIA:1": {
        "literal": {
            "text": "10",
            "source": (
                "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/talents/"
                "corruptions/oppression.lua:114-116,129,146"
            ),
        },
    },
    "T_MASTER_MARKSMAN:2": {
        "literal": {
            "text": "15",
            "source": (
                "game/modules/tome/data/talents/techniques/"
                "marksmanship.lua:40-43,48,50-52"
            ),
        },
    },
    # D7 (2026-12-17): no shipped setter for positive_at_rest or
    # negative_at_rest exists in base or the four DLC trees (only
    # ``energies.lua:70-112,122-125`` and ``Actor.lua:577-586`` read the
    # attrs, and ``timed_effects/magical.lua:1594`` sets only
    # ``positive_at_rest_disable``).  Both display values therefore use the
    # latent ``(attr or 0)`` default and emit static ``0``.
    "T_POLARIZATION:0": {
        "literal": {
            "text": "0",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/celestial/"
                "energies.lua:122-125; game/modules/tome/class/Actor.lua:577-586"
            ),
        },
    },
    "T_POLARIZATION:1": {
        "literal": {
            "text": "0",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/celestial/"
                "energies.lua:122-125; game/modules/tome/class/Actor.lua:577-586"
            ),
        },
    },
    "T_QUANTUM_TUNNELLING:0": {
        "literal": {
            "text": "10",
            "source": (
                "game/addons/tome-cults/tome-cults/data/talents/demented/"
                "rift.lua:201,252,255-257"
            ),
        },
    },
    # Phase 7 cohort v3 special base literal + note (P7-4, 2026-12-16).  D3:
    # ``getInsomniaPower`` returns the exact base ``20`` without ``T_SANDMAN``
    # and ``20 - combatTalentLimit(T_SANDMAN, 12, 4, 10)`` when Sandman is
    # known (``slumber.lua:33-38,72-78,108``).  The base value stays the
    # literal and the Sandman-dependent reduction stays in ``notes``, outside
    # ``desc=``; the bucket stays ``literal``.
    "T_SLUMBER:2": {
        "literal": {
            "text": "20",
            "source": (
                "game/modules/tome/data/talents/psionic/slumber.lua:"
                "33-38,72-78,108"
            ),
        },
        "notes": [
            {
                "text": (
                    "When Sandman (`T_SANDMAN`) is known, the value is "
                    "`20 - combatTalentLimit(T_SANDMAN, 12, 4, 10)` "
                    "(game/modules/tome/data/talents/psionic/"
                    "slumber.lua:33-38,108)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/psionic/"
                    "slumber.lua:33-38,72-78,108"
                ),
            }
        ],
    },
    # Phase 8 cohort v4 special base literal + note rows (P8-4, 2026-12-17).
    # D5 follows the phase-7 ``T_SLUMBER:2`` precedent: the reviewed base
    # value is the literal and the conditional modifier stays in ``notes``,
    # outside ``desc=``.
    "T_SLEEP:3": {
        "literal": {
            "text": "20",
            "source": (
                "game/modules/tome/data/talents/psionic/dreaming.lua:"
                "34-39,93,97; game/modules/tome/data/talents/psionic/"
                "slumber.lua:108"
            ),
        },
        "notes": [
            {
                "text": (
                    "When Sandman (`T_SANDMAN`) is known, the value is "
                    "`20 - combatTalentLimit(T_SANDMAN, 12, 4, 10)` "
                    "(game/modules/tome/data/talents/psionic/"
                    "dreaming.lua:34-39,93,97; game/modules/tome/data/"
                    "talents/psionic/slumber.lua:108)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/psionic/dreaming.lua:"
                    "34-39,93,97; game/modules/tome/data/talents/psionic/"
                    "slumber.lua:108"
                ),
            }
        ],
    },
    "T_FRAGMENTATION_SHOT:4": {
        "literal": {
            "text": "20",
            "source": (
                "game/modules/tome/data/talents/techniques/"
                "archery.lua:294-301,315-324; "
                "game/modules/tome/data/talents/techniques/"
                "marksmanship.lua:134; "
                "game/modules/tome/data/talents/techniques/sniper.lua:166"
            ),
        },
        "notes": [
            {
                "text": (
                    "Baseline without Aim or Trueshot is 20; active Aim "
                    "(`isTalentActive(T_AIM)`) adds `getMarkChance(T_AIM)` and "
                    "active Trueshot (`EFF_TRUESHOT`) adds "
                    "`chance * getMarkChance(T_TRUESHOT) / 100` "
                    "(game/modules/tome/data/talents/techniques/"
                    "archery.lua:294-301,315-324; game/modules/tome/data/"
                    "talents/techniques/marksmanship.lua:134; "
                    "game/modules/tome/data/talents/techniques/"
                    "sniper.lua:166)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/techniques/"
                    "archery.lua:294-301,315-324; "
                    "game/modules/tome/data/talents/techniques/"
                    "marksmanship.lua:134; "
                    "game/modules/tome/data/talents/techniques/"
                    "sniper.lua:166"
                ),
            }
        ],
    },
    # Dynamic/equipment/state-dependent slots: stay sampled with a precise
    # reason instead of a guessed literal.
    "T_BALANCE:2": {
        "reason": "state_dependent",
        "detail": (
            "solipsism threshold accumulates from on_learn and other talents "
            "(game/modules/tome/data/talents/psionic/solipsism.lua:44,78; "
            "displayed at :101)"
        ),
    },
    "T_BLOCK:0": {
        "reason": "equipment_state",
        "detail": (
            "block value is combatShieldBlock() from the equipped shield "
            "(game/modules/tome/data/talents/misc/objects.lua:276)"
        ),
    },
    "T_DEFILING_TOUCH:1": {
        "literal": {
            "text": (
                "(1 - combatTalentLimit(max(1, Talent Level - 4), 0, 0.95, "
                "0.55)) * 100"
            ),
            "source": (
                "game/modules/tome/data/talents/cursed/cursed-aura.lua:42-43; "
                "game/modules/tome/data/talents/cursed/cursed-aura.lua:274"
            ),
        },
    },
    "T_DIG_OBJECT:0": {
        "reason": "equipment_state",
        "detail": (
            "best digger speed comes from the best inventory item, with a "
            "fallback of 100 "
            "(game/modules/tome/data/talents/misc/objects.lua:496-500,539)"
        ),
    },
    "T_PUSH_KICK:0": {
        "reason": "state_dependent",
        "detail": (
            "damage adds getStrikingStyle(), which changes while Striking "
            "Stance is active "
            "(game/modules/tome/data/talents/techniques/unarmed-discipline.lua:39; "
            "game/modules/tome/data/talents/techniques/techniques.lua:272-279)"
        ),
    },
    "T_PSYCHOMETRY:2": {
        "reason": "equipment_state",
        "detail": (
            "current bonus sums material level over qualifying worn objects "
            "(game/modules/tome/data/talents/psionic/mentalism.lua:30-41)"
        ),
    },
    "T_LIFE_SUPPORT:0": {
        "reason": "equipment_state",
        "detail": (
            "efficiency comes from inscription data power plus inc_stat "
            "(game/addons/tome-orcs/tome-orcs/data/talents/steam/other.lua:115-117)"
        ),
    },
    "T_LIFE_SUPPORT:1": {
        "reason": "equipment_state",
        "detail": (
            "cooldown mod comes from inscription data "
            "(game/addons/tome-orcs/tome-orcs/data/talents/steam/other.lua:115-117)"
        ),
    },
    "T_SHOCKWAVE_BOMB:0": {
        "reason": "equipment_state",
        "detail": (
            "damage is 1 only without an alchemist gem; with ammo it uses the "
            "gem power and Spellpower "
            "(game/modules/tome/data/talents/spells/explosives.lua:291-293)"
        ),
    },
    "T_THROW_BOMB:0": {
        "reason": "equipment_state",
        "detail": (
            "damage is 1 only without an alchemist gem; with ammo it uses the "
            "gem power and Spellpower "
            "(game/modules/tome/data/talents/spells/explosives.lua:140-143)"
        ),
    },
    # Phase 6 cohort v2 variable-text rows (P6-5, 2026-12-15).  These six
    # slots are ``assumed_static`` in the discovery grid; translate that reason
    # to the precise state dependency so the variable guard below matches.
    "T_BARRIER:0": {
        "reason": "state_dependent",
        "detail": (
            "duration is getDuration() plus the actor's shield_dur attribute "
            "via getShieldDuration() "
            "(game/modules/tome/data/talents/celestial/light.lua:105,111-116; "
            "game/modules/tome/class/Actor.lua:8423-8425)"
        ),
    },
    "T_BONE_ARMOUR:1": {
        "reason": "state_dependent",
        "detail": (
            "duration is getDuration() plus the actor's shield_dur attribute "
            "via getShieldDuration() "
            "(game/modules/tome/data/talents/undeads/skeleton.lua:47-49,54-57; "
            "game/modules/tome/class/Actor.lua:8423-8425)"
        ),
    },
    "T_FORCEFIELD:1": {
        "reason": "state_dependent",
        "detail": (
            "drain is max_psi * forcefield_timer / 20 while active and 0.0 "
            "when inactive "
            "(game/modules/tome/data/talents/psionic/"
            "absorption.lua:352-354,387-391)"
        ),
    },
    "T_FURNACE_VENT:1": {
        "reason": "state_dependent",
        "detail": (
            "damage is the 10-Molten-Point damage times active Molten Point "
            "stacks / 10 "
            "(game/addons/tome-orcs/tome-orcs/data/talents/steam/"
            "furnace.lua:120,137-145)"
        ),
    },
    "T_SHED_SKIN:0": {
        "reason": "state_dependent",
        "detail": (
            "duration is getDuration() plus the actor's shield_dur attribute "
            "via getShieldDuration() "
            "(game/addons/tome-cults/tome-cults/data/talents/demented/"
            "horrific-body.lua:32,50-53; "
            "game/modules/tome/class/Actor.lua:8423-8425)"
        ),
    },
    "T_AGILE_GUNNER:2": {
        "reason": "state_dependent",
        "detail": (
            "current bonus is min(visible foes in radius, getMax) * 20 while "
            "the sustain is active and 0 when inactive "
            "(game/addons/tome-orcs/tome-orcs/data/talents/steam/"
            "elusiveness.lua:65-83,93-99)"
        ),
    },
    # Phase 7 cohort v3 variable-text rows (P7-5, 2026-12-16).  These ten
    # slots are ``assumed_static`` in the discovery grid; translate that reason
    # to the precise state/equipment dependency so the variable guard matches.
    "T_BREATH_CONTROL:2": {
        "reason": "state_dependent",
        "detail": (
            "current block value is getBlock(t) * getCombo(), depending on "
            "physical power and active combo points "
            "(game/modules/tome/data/talents/techniques/"
            "unarmed-discipline.lua:138,140,150-154)"
        ),
    },
    "T_CAUSTIC_GOLEM:2": {
        "reason": "state_dependent",
        "detail": (
            "damage uses the existing alchemy golem's damDesc(ACID, getDamage) "
            "and is 0 without a golem "
            "(game/modules/tome/data/talents/spells/"
            "acid-alchemy.lua:58,65-72)"
        ),
    },
    "T_GESTURE_OF_POWER:2": {
        "reason": "state_dependent",
        "detail": (
            "current chance is bounded combatMindCrit() from stats, gear, and "
            "the Gesture of Power bonus "
            "(game/modules/tome/data/talents/cursed/gestures.lua:248-252; "
            "game/modules/tome/class/interface/Combat.lua:1894-1903)"
        ),
    },
    "T_HASTE_OF_THE_DOOMED:0": {
        "reason": "state_dependent",
        "detail": (
            "range is 4, or 5 when the control_haste_doom fixedart attr is "
            "set (game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/"
            "talents/misc/races.lua:40,89-95)"
        ),
    },
    "T_ICE_ARMOUR:2": {
        "reason": "state_dependent",
        "detail": (
            "damage uses the existing alchemy golem's damDesc(COLD, getDamage) "
            "and is 0 without a golem "
            "(game/modules/tome/data/talents/spells/"
            "frost-alchemy.lua:58,65-72)"
        ),
    },
    "T_LEAVES_TIDE:2": {
        "reason": "equipment_state",
        "detail": (
            "multiplier is get_mindstar_power_mult(self, 40): 1 without "
            "psiblades else 1 + 0.02 * (main.dam + off.dam) "
            "(game/modules/tome/data/talents/gifts/"
            "mindstar-mastery.lua:20-26,142-149)"
        ),
    },
    "T_NATURE_S_EQUILIBRIUM:2": {
        "reason": "equipment_state",
        "detail": (
            "multiplier is get_mindstar_power_mult(self, 40): 1 without "
            "psiblades else 1 + 0.02 * (main.dam + off.dam) "
            "(game/modules/tome/data/talents/gifts/"
            "mindstar-mastery.lua:20-26,199-203)"
        ),
    },
    "T_NULLMAIL:2": {
        "reason": "state_dependent",
        "detail": (
            "duration is getShieldDuration(4), i.e. 4 plus the actor's "
            "shield_dur attribute "
            "(game/addons/tome-cults/tome-cults/data/talents/demented/"
            "void.lua:153,172-178; "
            "game/modules/tome/class/Actor.lua:8423-8425)"
        ),
    },
    "T_OSMOSIS_SHIELD:1": {
        "reason": "equipment_state",
        "detail": (
            "absorb is 5 + combatShieldBlock() * combatTalentLimit(t, 50, 15, "
            "40) / 100 and returns 0 only when combatShieldBlock() is nil (no "
            "equipped shield/combat block); a numeric block value of 0 is "
            "truthy in Lua and gives 5 + 0 = 5, so baseline 5 has block 0 "
            "with an equipped shield/combat block "
            "(game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/talents/"
            "corruptions/doom-shield.lua:36-40,78-85; "
            "game/modules/tome/class/interface/Combat.lua:2575-2600)"
        ),
    },
    "T_POWER_IS_MONEY:2": {
        "reason": "state_dependent",
        "detail": (
            "current saves are bound(money / getGold, 0, getMaxSaves), with "
            "getGold = combatTalentLimit(t, 40, 85, 60, false, 1.0) "
            "(game/modules/tome/data/talents/misc/races.lua:515-525)"
        ),
    },
    # Phase 8 cohort v4 variable-text rows (P8-5, 2026-12-17).  These seven
    # slots are ``assumed_static`` in the discovery grid; translate that reason
    # to the precise state/equipment dependency so the variable guard matches.
    "T_DEFLECTION:3": {
        "reason": "state_dependent",
        "detail": (
            "current critical damage is live self.combat_critical_power or 0, "
            "which includes this talent's passive combat_critical_power bonus "
            "(game/modules/tome/data/talents/cursed/force-of-will.lua:226-234)"
        ),
    },
    "T_DRAKE-INFUSED_BLOOD:5": {
        "reason": "state_dependent",
        "detail": (
            "kill count is live self.krog_kills or 0, incremented on "
            "qualifying kills and reset when changing aspect "
            "(game/addons/tome-cults/tome-cults/data/talents/misc/"
            "races.lua:238-245,273-275,296)"
        ),
    },
    "T_DUAL_WEAPON_DEFENSE:3": {
        "reason": "equipment_state",
        "detail": (
            "parry damage is getDamageChange from equipped offhand weapon "
            "damage and offhand multipliers, 0 without a suitable dual-wield "
            "weapon (game/modules/tome/data/talents/techniques/"
            "dualweapon.lua:59-66,88; game/modules/tome/class/interface/"
            "Combat.lua:1844-1868,2626-2641)"
        ),
    },
    "T_ELDRITCH_INFUSION:3": {
        "reason": "equipment_state",
        "detail": (
            "current bonus is getPowerBonus times main shield material_level "
            "plus half the offhand material_level, 0 with no shields "
            "(game/modules/tome/data/talents/spells/"
            "eldritch-shield.lua:77-85,110-111,121,124)"
        ),
    },
    "T_ELDRITCH_STONE:0": {
        "reason": "state_dependent",
        "detail": (
            "duration is getShieldDuration(7) = 7 + shield_dur "
            "(game/modules/tome/data/talents/gifts/"
            "earthen-power.lua:107,119,122,127; "
            "game/modules/tome/class/Actor.lua:8423-8425)"
        ),
    },
    "T_BLACK_HOLE:5": {
        "reason": "state_dependent",
        "detail": (
            "current entropy is 0 unless Entropic Wasting is active, otherwise "
            "(eff.power * eff.dur) * combatTalentScale(t, 5, 15) / 100 "
            "(game/addons/tome-cults/tome-cults/data/talents/demented/"
            "entropy.lua:217,219-233)"
        ),
    },
    "T_QUANTUM_TUNNELLING:1": {
        "reason": "state_dependent",
        "detail": (
            "duration is getShieldDuration(4) = 4 + shield_dur "
            "(game/addons/tome-cults/tome-cults/data/talents/demented/"
            "rift.lua:203,253,255-257; "
            "game/modules/tome/class/Actor.lua:8423-8425)"
        ),
    },
    # Phase 9 cohort v5 variable-text rows I (P9-6, 2026-12-18).  These nine
    # slots are ``assumed_static`` in the discovery grid; translate that reason
    # to the precise state/equipment dependency so the variable guard matches.
    "T_STRAFE:1": {
        "reason": "equipment_state",
        "detail": (
            "reload count is getReload from equipped steamgun and ammo "
            "capacity (game/addons/tome-orcs/tome-orcs/data/talents/steam/"
            "gunslinging.lua:28-35,83-89)"
        ),
    },
    "T_STRAFE:2": {
        "reason": "equipment_state",
        "detail": (
            "reload count is getReload from equipped steamgun and ammo "
            "capacity with turns = getNb(t) + 1 "
            "(game/addons/tome-orcs/tome-orcs/data/talents/steam/"
            "gunslinging.lua:28-35,83-89)"
        ),
    },
    "T_WILLFUL_STRIKE:3": {
        "reason": "state_dependent",
        "detail": (
            "current critical damage is live self.combat_critical_power or 0 "
            "(game/modules/tome/data/talents/cursed/force-of-will.lua:143)"
        ),
    },
    "T_BLAST:4": {
        "reason": "state_dependent",
        "detail": (
            "current critical damage is live self.combat_critical_power or 0 "
            "(game/modules/tome/data/talents/cursed/force-of-will.lua:314)"
        ),
    },
    "T_GESTURE_OF_PAIN:3": {
        "reason": "equipment_state",
        "detail": (
            "bonus damage sums equipped MAINHAND/OFFHAND mindstar damage * 2 "
            "(game/modules/tome/data/talents/cursed/gestures.lua:78-89,199,206)"
        ),
    },
    "T_GESTURE_OF_PAIN:4": {
        "reason": "equipment_state",
        "detail": (
            "bonus critical chance sums equipped MAINHAND/OFFHAND mindstar "
            "physical critical without the * 2 factor "
            "(game/modules/tome/data/talents/cursed/gestures.lua:90-102,200,206)"
        ),
    },
    "T_INCINERATING_BLOWS:1": {
        "reason": "state_dependent",
        "detail": (
            "proc chance is 25 + 10 * is_destroyer in Destroyer form, 100 "
            "with raging_flame_mult, else 25 "
            "(game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/talents/"
            "corruptions/torture.lua:44-52,70,91,97; "
            "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/talents/"
            "corruptions/wrath.lua:180,204; "
            "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/talents/"
            "corruptions/heart-of-fire.lua:41,57)"
        ),
    },
    "T_SKIRMISHER_THROAT_SMASHER:2": {
        "reason": "equipment_state",
        "detail": (
            "range is getTalentRange(t) = archery_range(self) from the "
            "equipped archery weapon "
            "(game/modules/tome/data/talents/cunning/called-shots.lua:136,"
            "178-183; game/modules/tome/class/interface/Archery.lua:42-52)"
        ),
    },
    "T_PLASMA_BOLT:1": {
        "reason": "state_dependent",
        "detail": (
            "darkness damage is damDesc(DARKNESS, combatTalentSpellDamage"
            "(t, 50, 270) * negpart) with current positive/negative energy "
            "and fatigue dependent getNegPart "
            "(game/addons/tome-orcs/tome-orcs/data/talents/celestial/"
            "energies.lua:170,172-192,217)"
        ),
    },
    "T_PLASMA_BOLT:3": {
        "reason": "state_dependent",
        "detail": (
            "movement slow is 100 * min(combatTalentSpellDamage(t, 0.15, "
            "0.95), 0.5) * negpart with current positive/negative energy and "
            "fatigue dependent getNegPart "
            "(game/addons/tome-orcs/tome-orcs/data/talents/celestial/"
            "energies.lua:171-192,215,217)"
        ),
    },
    "T_DISRUPTION_SHIELD:2": {
        "reason": "state_dependent",
        "detail": (
            "maximum energy storage depends on max mana and active sustain "
            "costs (game/modules/tome/data/talents/spells/"
            "arcane.lua:159-167,337-347)"
        ),
    },
    "T_DISRUPTION_SHIELD:3": {
        "reason": "state_dependent",
        "detail": (
            "radius is 10 while Aether Avatar is active and 5 otherwise "
            "(game/modules/tome/data/talents/spells/arcane.lua:155,337-347)"
        ),
    },
    "T_DISRUPTION_SHIELD:5": {
        "reason": "state_dependent",
        "detail": (
            "current shield power is live self.disruption_shield_power or 0 "
            "(game/modules/tome/data/talents/spells/arcane.lua:345-347)"
        ),
    },
    "T_DISRUPTION_SHIELD:6": {
        "reason": "state_dependent",
        "detail": (
            "current stored energy is live self.disruption_shield_storage or "
            "0 (game/modules/tome/data/talents/spells/arcane.lua:346-347)"
        ),
    },
    "T_UNSEEN_FORCE:8": {
        "reason": "state_dependent",
        "detail": (
            "current critical damage bonus is live "
            "self.combat_critical_power or 0 "
            "(game/modules/tome/data/talents/cursed/force-of-will.lua:367)"
        ),
    },
    # Phase 9 cohort v5 static literals I (P9-1, 2026-12-18).  Each row is a
    # source-proven constant from the cited talent info/display line; the
    # shared guard still requires the exact slot id plus ``assumed_static``, so
    # foreign reasons and existing ``ok`` slots fail closed.  The three summon
    # Constitution slots are correlated ``getTalentMastery`` observations whose
    # recorded call is a mis-correlation; ``incStats(..., true).con`` is the
    # constant 10 shown by the info line, so their guard names ``unsupported``
    # and the correlated-observation branch verifies the exact call shape.
    "T_RECKLESS_CHARGE:0": {
        "literal": {
            "text": "35",
            "source": (
                "game/modules/tome/data/talents/cursed/"
                "slaughter.lua:173-174,268"
            ),
        },
    },
    "T_RECKLESS_CHARGE:1": {
        "literal": {
            "text": "70",
            "source": (
                "game/modules/tome/data/talents/cursed/"
                "slaughter.lua:173-174,268"
            ),
        },
    },
    "T_SKIRMISHER_BOMBARDMENT:0": {
        "literal": {
            "text": "20",
            "source": (
                "game/modules/tome/data/talents/techniques/"
                "skirmisher-slings.lua:190-191,199-200"
            ),
        },
    },
    "T_SKIRMISHER_BOMBARDMENT:1": {
        "literal": {
            "text": "3",
            "source": (
                "game/modules/tome/data/talents/techniques/"
                "skirmisher-slings.lua:187-188,199-200"
            ),
        },
    },
    "T_SUPERCHARGE_GOLEM:1": {
        "literal": {
            "text": "7",
            "source": (
                "game/modules/tome/data/talents/spells/"
                "advanced-golemancy.lua:86,122-126"
            ),
        },
    },
    "T_ACIDFIRE:0": {
        "literal": {
            "text": "4",
            "source": (
                "game/modules/tome/data/talents/gifts/"
                "eyals-fury.lua:92,159-162"
            ),
        },
    },
    "T_ACIDFIRE:1": {
        "literal": {
            "text": "5",
            "source": (
                "game/modules/tome/data/talents/gifts/"
                "eyals-fury.lua:99,159-162"
            ),
        },
    },
    "T_BATHE_IN_LIGHT:0": {
        "literal": {
            "text": "2",
            "source": (
                "game/modules/tome/data/talents/celestial/"
                "light.lua:60,82-86,91"
            ),
        },
    },
    "T_BONE_SPEAR:1": {
        "literal": {
            "text": "20",
            "source": (
                "game/modules/tome/data/talents/corruptions/"
                "bone.lua:32,57-58"
            ),
        },
    },
    "T_BONE_SPEAR:2": {
        "literal": {
            "text": "100",
            "source": (
                "game/modules/tome/data/talents/corruptions/"
                "bone.lua:32,57-58"
            ),
        },
    },
    "T_CREEPING_DARKNESS:1": {
        "literal": {
            "text": "3",
            "source": (
                "game/modules/tome/data/talents/cursed/"
                "darkness.lua:164,348,352-353"
            ),
        },
    },
    "T_DREAD_END:0": {
        "literal": {
            "text": "10",
            "source": (
                "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/"
                "talents/corruptions/doom-covenant.lua:65,104,110"
            ),
        },
    },
    "T_DREAD_END:1": {
        "literal": {
            "text": "8",
            "source": (
                "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/"
                "talents/corruptions/doom-covenant.lua:68,105,110"
            ),
        },
    },
    "T_DREAM_CRUSHER:2": {
        "literal": {
            "text": "30",
            "source": (
                "game/modules/tome/data/talents/psionic/"
                "dream-smith.lua:196,225-231"
            ),
        },
    },
    "T_FEARFEAST:0": {
        "literal": {
            "text": "10",
            "source": (
                "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/"
                "talents/corruptions/oppression.lua:157-159,207-208"
            ),
        },
    },
    "T_FEARFEAST:3": {
        "literal": {
            "text": "4.0",
            "source": (
                "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/"
                "talents/corruptions/oppression.lua:168-170,207-208"
            ),
        },
    },
    "T_LASH_OUT:2": {
        "literal": {
            "text": "15",
            "source": (
                "game/addons/tome-cults/tome-cults/data/talents/demented/"
                "tentacles.lua:96,162,166"
            ),
        },
    },
    "T_LASH_OUT:3": {
        "literal": {
            "text": "5",
            "source": (
                "game/addons/tome-cults/tome-cults/data/talents/demented/"
                "tentacles.lua:97,163,166"
            ),
        },
    },
    "T_OVERRUN:3": {
        "literal": {
            "text": "30",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                "mecharachnid.lua:713,776-777"
            ),
        },
    },
    "T_RIMEBARK:3": {
        "from_reason": "unsupported",
        "literal": {
            "text": "10",
            "source": (
                "game/modules/tome/data/talents/gifts/"
                "summon-distance.lua:666,734,739"
            ),
        },
    },
    "T_RITCH_FLAMESPITTER:3": {
        "from_reason": "unsupported",
        "literal": {
            "text": "10",
            "source": (
                "game/modules/tome/data/talents/gifts/"
                "summon-distance.lua:423,490,495"
            ),
        },
    },
    "T_SHADOW_VEIL:0": {
        "literal": {
            "text": "3",
            "source": (
                "game/modules/tome/data/talents/cunning/"
                "ambush.lua:162,188-192,198"
            ),
        },
    },
    "T_SHADOW_VEIL:1": {
        "literal": {
            "text": "7",
            "source": (
                "game/modules/tome/data/talents/cunning/"
                "ambush.lua:164,188-192,198"
            ),
        },
    },
    "T_SPIDER:3": {
        "from_reason": "unsupported",
        "literal": {
            "text": "10",
            "source": (
                "game/modules/tome/data/talents/gifts/"
                "summon-utility.lua:251-257,322,327"
            ),
        },
    },
    "T_SUPERNOVA:1": {
        "literal": {
            "text": "6",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/celestial/"
                "cosmic.lua:169,193,195,198"
            ),
        },
    },
    "T_WILLFUL_STRIKE:1": {
        "literal": {
            "text": "2",
            "source": (
                "game/modules/tome/data/talents/cursed/"
                "force-of-will.lua:35-37,138-143"
            ),
        },
    },
    "T_BLAST:2": {
        "literal": {
            "text": "2",
            "source": (
                "game/modules/tome/data/talents/cursed/"
                "force-of-will.lua:253-255,307-314"
            ),
        },
    },
    "T_DARKEST_LIGHT:0": {
        "literal": {
            "text": "10",
            "source": (
                "game/modules/tome/data/talents/celestial/eclipse.lua:148"
            ),
        },
    },
    "T_DARKEST_LIGHT:4": {
        "literal": {
            "text": "5",
            "source": (
                "game/modules/tome/data/talents/celestial/eclipse.lua:155"
            ),
        },
    },
    "T_DESOLATE_WASTE:0": {
        "literal": {
            "text": "25",
            "source": (
                "game/modules/tome/data/talents/spells/"
                "glacial-waste.lua:183,203-208"
            ),
        },
    },
    "T_ERUPTING_DARKNESS:1": {
        "literal": {
            "text": "7",
            "source": (
                "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/"
                "talents/corruptions/doom-covenant.lua:159,256-262"
            ),
        },
    },
    "T_ERUPTING_DARKNESS:2": {
        "literal": {
            "text": "5",
            "source": (
                "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/"
                "talents/corruptions/doom-covenant.lua:164,256-262"
            ),
        },
    },
    "T_HORRIFYING_BLOWS:1": {
        "literal": {
            "text": "8",
            "source": (
                "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/"
                "talents/corruptions/oppression.lua:69-71,90,95-96"
            ),
        },
    },
    "T_NIGHTMARE:0": {
        "literal": {
            "text": "7",
            "source": (
                "game/modules/tome/data/talents/psionic/"
                "nightmare.lua:30,77-78,83,86"
            ),
        },
    },
    "T_RAMPAGE:0": {
        "literal": {
            "text": "5",
            "source": (
                "game/modules/tome/data/talents/cursed/"
                "rampage.lua:29-31,85-86,91,95"
            ),
        },
    },
    "T_RAMPAGE:1": {
        "literal": {
            "text": "8",
            "source": (
                "game/modules/tome/data/talents/cursed/"
                "rampage.lua:32-34,85-87,91,95"
            ),
        },
    },
    "T_SPLATTER_SIGILS:2": {
        "literal": {
            "text": "2",
            "source": (
                "game/modules/tome/data/talents/cursed/"
                "crimson-templar.lua:126-131,136"
            ),
        },
    },
    "T_SPLATTER_SIGILS:4": {
        "literal": {
            "text": "5",
            "source": (
                "game/modules/tome/data/talents/cursed/"
                "crimson-templar.lua:95,126-136"
            ),
        },
    },
    "T_SUNBURST:1": {
        "literal": {
            "text": "10",
            "source": (
                "game/modules/tome/data/talents/celestial/"
                "sunlight.lua:198,237-238"
            ),
        },
    },
    "T_SUNBURST:4": {
        "literal": {
            "text": "4",
            "source": (
                "game/modules/tome/data/talents/celestial/"
                "sunlight.lua:204,237-238"
            ),
        },
    },
    "T_SUN_FLARE:1": {
        "literal": {
            "text": "4",
            "source": (
                "game/modules/tome/data/talents/celestial/"
                "sunlight.lua:88,107-117"
            ),
        },
    },
    "T_SUN_FLARE:4": {
        "literal": {
            "text": "4",
            "source": (
                "game/modules/tome/data/talents/celestial/"
                "sunlight.lua:90,107-117"
            ),
        },
    },
    "T_VITALITY:2": {
        "literal": {
            "text": "8",
            "source": (
                "game/modules/tome/data/talents/techniques/"
                "conditioning.lua:31,38-46"
            ),
        },
    },
    "T_VITALITY:4": {
        "literal": {
            "text": "15",
            "source": (
                "game/modules/tome/data/talents/techniques/"
                "conditioning.lua:26,38-46"
            ),
        },
    },
    "T_EXPOSE_WEAKNESS:1": {
        "literal": {
            "text": "3",
            "source": (
                "game/modules/tome/data/talents/cunning/"
                "lethality.lua:59,75-82"
            ),
        },
    },
    "T_EXPOSE_WEAKNESS:4": {
        "literal": {
            "text": "30",
            "source": (
                "game/modules/tome/data/talents/cunning/"
                "lethality.lua:57,75-82"
            ),
        },
    },
    "T_STONESHIELD:4": {
        "literal": {
            "text": "30",
            "source": (
                "game/modules/tome/data/talents/gifts/"
                "earthen-power.lua:40,42-48"
            ),
        },
    },
    "T_ELEMENTAL_HARMONY:0": {
        "literal": {
            "text": "5",
            "source": (
                "game/modules/tome/data/talents/gifts/"
                "harmony.lua:72,87-101"
            ),
        },
    },
    "T_ELEMENTAL_HARMONY:1": {
        "literal": {
            "text": "5",
            "source": (
                "game/modules/tome/data/talents/gifts/"
                "harmony.lua:72,87-101"
            ),
        },
    },
    "T_INCINERATING_BLOWS:4": {
        "literal": {
            "text": "3",
            "source": (
                "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/"
                "talents/corruptions/torture.lua:56-58,89-103"
            ),
        },
    },
    "T_INSTILL_FEAR:0": {
        "literal": {
            "text": "2",
            "source": (
                "game/modules/tome/data/talents/cursed/"
                "fears.lua:29,184-197"
            ),
        },
    },
    "T_INSTILL_FEAR:3": {
        "literal": {
            "text": "8",
            "source": (
                "game/modules/tome/data/talents/cursed/"
                "fears.lua:31-33,184-197"
            ),
        },
    },
    "T_CLINCH:0": {
        "literal": {
            "text": "100",
            "source": (
                "game/modules/tome/data/talents/techniques/"
                "grappling.lua:71,98-107"
            ),
        },
    },
    "T_CLINCH:1": {
        "literal": {
            "text": "5",
            "source": (
                "game/modules/tome/data/talents/techniques/"
                "grappling.lua:67,98-107"
            ),
        },
    },
    # Phase 9 cohort v5 static literals II (P9-2, 2026-12-18).  Each row is a
    # source-proven constant, nested full-description constant, or base+note
    # row from the cited source; the shared guard still requires the exact
    # slot id plus its reviewed reason, so foreign reasons and existing ``ok``
    # slots fail closed.  ``T_NIGHTMARE:4`` and ``T_SCATTER_SHOT:3`` follow the
    # phase-7/8 D5 base-plus-note precedent: the baseline literal stays in
    # ``literal`` and the conditional modifier stays in ``notes``, outside
    # ``desc=``.
    "T_SCATTER_SHOT:3": {
        "literal": {
            "text": "20",
            "source": (
                "game/modules/tome/data/talents/techniques/"
                "archery.lua:348-355,409-412; "
                "game/modules/tome/data/talents/techniques/"
                "marksmanship.lua:134; "
                "game/modules/tome/data/talents/techniques/sniper.lua:166"
            ),
        },
        "notes": [
            {
                "text": (
                    "Baseline without Aim or Trueshot is 20; active Aim "
                    "(`isTalentActive(T_AIM)`) adds `getMarkChance(T_AIM)` and "
                    "active Trueshot (`EFF_TRUESHOT`) adds "
                    "`chance * getMarkChance(T_TRUESHOT) / 100` "
                    "(game/modules/tome/data/talents/techniques/"
                    "archery.lua:348-355,409-412; game/modules/tome/data/"
                    "talents/techniques/marksmanship.lua:134; "
                    "game/modules/tome/data/talents/techniques/"
                    "sniper.lua:166)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/techniques/"
                    "archery.lua:348-355,409-412; "
                    "game/modules/tome/data/talents/techniques/"
                    "marksmanship.lua:134; "
                    "game/modules/tome/data/talents/techniques/sniper.lua:166"
                ),
            }
        ],
    },
    "T_DESOLATE_WASTE:4": {
        "literal": {
            "text": "4.0",
            "source": (
                "game/modules/tome/data/talents/spells/"
                "glacial-waste.lua:183,208"
            ),
        },
    },
    "T_NIGHTMARE:4": {
        "literal": {
            "text": "20",
            "source": (
                "game/modules/tome/data/talents/psionic/"
                "nightmare.lua:33-38,82,86; "
                "game/modules/tome/data/talents/psionic/slumber.lua:108"
            ),
        },
        "notes": [
            {
                "text": (
                    "When Sandman (`T_SANDMAN`) is known, the value is "
                    "`20 - combatTalentLimit(T_SANDMAN, 12, 4, 10)` "
                    "(game/modules/tome/data/talents/psionic/"
                    "nightmare.lua:33-38,82,86; game/modules/tome/data/"
                    "talents/psionic/slumber.lua:108)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/psionic/"
                    "nightmare.lua:33-38,82,86; "
                    "game/modules/tome/data/talents/psionic/slumber.lua:108"
                ),
            }
        ],
    },
    "T_SHIVGOROTH_FORM:3": {
        "from_reason": "unsupported",
        "literal": {
            "text": "100",
            "source": (
                "game/modules/tome/data/talents/spells/water.lua:"
                "198,206,211-225; game/modules/tome/class/Actor.lua:6809"
            ),
        },
    },
    "T_VOLCANIC_ROCK:0": {
        "literal": {
            "text": "200",
            "source": (
                "game/modules/tome/data/talents/spells/deeprock.lua:73,76; "
                "game/modules/tome/data/talents/misc/npcs.lua:1546; "
                "game/modules/tome/class/Actor.lua:6790"
            ),
        },
    },
    "T_VOLCANIC_ROCK:4": {
        "literal": {
            "text": "100",
            "source": (
                "game/modules/tome/data/talents/spells/deeprock.lua:73,76; "
                "game/modules/tome/data/talents/misc/npcs.lua:1539; "
                "game/modules/tome/class/Actor.lua:6809"
            ),
        },
    },
    # The frozen ``%d%%`` display token of ``combatScale(1, -0.5, 1, 2.5, 10,
    # 0.25) * 100`` is ``-49`` (not algebraically ``-50``); keep the observed
    # truncation token exactly (called-shots.lua:138-140,178-183).
    "T_SKIRMISHER_THROAT_SMASHER:1": {
        "from_reason": "unverified_x",
        "literal": {
            "text": "-49",
            "source": (
                "game/modules/tome/data/talents/cunning/"
                "called-shots.lua:138-140,178-183"
            ),
        },
    },
    "T_CLINCH:4": {
        "literal": {
            "text": "6",
            "source": (
                "game/modules/tome/data/talents/techniques/"
                "grappling.lua:69,98-107"
            ),
        },
    },
    "T_DISEASED_TONGUE:0": {
        "literal": {
            "text": "100",
            "source": (
                "game/addons/tome-cults/tome-cults/data/talents/demented/"
                "disfigured-face.lua:34,78-89"
            ),
        },
    },
    "T_DISEASED_TONGUE:1": {
        "literal": {
            "text": "6",
            "source": (
                "game/addons/tome-cults/tome-cults/data/talents/demented/"
                "disfigured-face.lua:35,78-89"
            ),
        },
    },
    "T_DISEASED_TONGUE:4": {
        "literal": {
            "text": "10",
            "source": (
                "game/addons/tome-cults/tome-cults/data/talents/demented/"
                "disfigured-face.lua:36,78-89"
            ),
        },
    },
    "T_HARASS_PREY:0": {
        "literal": {
            "text": "35",
            "source": (
                "game/modules/tome/data/talents/cursed/"
                "endless-hunt.lua:105-107,159-167"
            ),
        },
    },
    "T_HARASS_PREY:1": {
        "literal": {
            "text": "67",
            "source": (
                "game/modules/tome/data/talents/cursed/"
                "endless-hunt.lua:105-107,159-167"
            ),
        },
    },
    "T_HARASS_PREY:4": {
        "literal": {
            "text": "2",
            "source": (
                "game/modules/tome/data/talents/cursed/"
                "endless-hunt.lua:111-113,159-167"
            ),
        },
    },
    "T_HEIGHTEN_FEAR:0": {
        "literal": {
            "text": "8",
            "source": (
                "game/modules/tome/data/talents/cursed/"
                "fears.lua:212-214,225-234"
            ),
        },
    },
    "T_HEIGHTEN_FEAR:1": {
        "literal": {
            "text": "4",
            "source": (
                "game/modules/tome/data/talents/cursed/"
                "fears.lua:215-217,225-234"
            ),
        },
    },
    "T_HEIGHTEN_FEAR:4": {
        "literal": {
            "text": "8",
            "source": (
                "game/modules/tome/data/talents/cursed/"
                "fears.lua:31-33,226-233"
            ),
        },
    },
    "T_PLASMA_BOLT:2": {
        "literal": {
            "text": "1",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/celestial/"
                "energies.lua:162,211-217"
            ),
        },
    },
    "T_SKIRMISHER_THE_ETERNAL_WARRIOR:2": {
        "literal": {
            "text": "3",
            "source": (
                "game/modules/tome/data/talents/techniques/"
                "tireless-combatant.lua:204-206,232-239"
            ),
        },
    },
    "T_SKIRMISHER_THE_ETERNAL_WARRIOR:3": {
        "literal": {
            "text": "5",
            "source": (
                "game/modules/tome/data/talents/techniques/"
                "tireless-combatant.lua:207-209,232-239"
            ),
        },
    },
    # ``getMult(self, t, true)`` returns 1.2; ``(1.2 - 1) * 100`` formats as
    # ``19`` under Lua's ``%d`` truncation (frozen display token, not 20).
    "T_SKIRMISHER_THE_ETERNAL_WARRIOR:4": {
        "literal": {
            "text": "19",
            "source": (
                "game/modules/tome/data/talents/techniques/"
                "tireless-combatant.lua:210-216,236-239"
            ),
        },
    },
    "T_WEAKNESS:1": {
        "literal": {
            "text": "3",
            "source": (
                "game/modules/tome/data/talents/cursed/"
                "gloom.lua:138-140,145-153"
            ),
        },
    },
    "T_WEAKNESS:3": {
        "literal": {
            "text": "2",
            "source": (
                "game/modules/tome/data/talents/cursed/"
                "gloom.lua:142-143,145-153"
            ),
        },
    },
    "T_BOULDER_ROCK:3": {
        "literal": {
            "text": "100",
            "source": (
                "game/modules/tome/data/talents/spells/deeprock.lua:89,92; "
                "game/modules/tome/data/talents/misc/npcs.lua:1154,1181; "
                "game/modules/tome/class/Actor.lua:6809"
            ),
        },
    },
    "T_BOULDER_ROCK:7": {
        "literal": {
            "text": "1",
            "source": (
                "game/modules/tome/data/talents/spells/deeprock.lua:89,92; "
                "game/modules/tome/data/talents/misc/npcs.lua:1160,1181"
            ),
        },
    },
    "T_CHARGED_AURA:1": {
        "literal": {
            "text": "0.5",
            "source": (
                "game/modules/tome/data/talents/psionic/"
                "projection.lua:27-29,536,542"
            ),
        },
    },
    "T_CHARGED_AURA:3": {
        "literal": {
            "text": "0.5",
            "source": (
                "game/modules/tome/data/talents/psionic/"
                "projection.lua:27-29,537,542"
            ),
        },
    },
    "T_CHARGED_AURA:4": {
        "literal": {
            "text": "6",
            "source": (
                "game/modules/tome/data/talents/psionic/"
                "projection.lua:389,424-426,538,542"
            ),
        },
    },
    "T_POISON_STORM:0": {
        "literal": {
            "text": "4",
            "source": (
                "game/modules/tome/data/talents/corruptions/"
                "blight.lua:160,207-217"
            ),
        },
    },
    "T_TWILIT_ECHOES:1": {
        "literal": {
            "text": "0.10",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/celestial/"
                "void.lua:133,150-154"
            ),
        },
    },
    "T_TWILIT_ECHOES:2": {
        "literal": {
            "text": "3",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/celestial/"
                "void.lua:131,146,154"
            ),
        },
    },
    "T_TWILIT_ECHOES:5": {
        "literal": {
            "text": "3",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/celestial/"
                "void.lua:131,146,154"
            ),
        },
    },
    "T_STALK:0": {
        "literal": {
            "text": "40",
            "source": (
                "game/modules/tome/data/talents/cursed/"
                "endless-hunt.lua:42-44,84-91"
            ),
        },
    },
    "T_STALK:3": {
        "literal": {
            "text": "0.50",
            "source": (
                "game/modules/tome/data/talents/cursed/"
                "endless-hunt.lua:45-48,82-91"
            ),
        },
    },
    "T_STALK:9": {
        "literal": {
            "text": "1.50",
            "source": (
                "game/modules/tome/data/talents/cursed/"
                "endless-hunt.lua:45-48,82-91"
            ),
        },
    },
    "T_AURA_OF_SILENCE:0": {
        "literal": {
            "text": "3",
            "source": (
                "game/modules/tome/data/talents/gifts/"
                "antimagic.lua:75,111,117"
            ),
        },
    },
    "T_AURA_OF_SILENCE:1": {
        "literal": {
            "text": "3",
            "source": (
                "game/modules/tome/data/talents/gifts/"
                "antimagic.lua:74,110-111,117"
            ),
        },
    },
    "T_AURA_OF_SILENCE:2": {
        "literal": {
            "text": "6",
            "source": (
                "game/modules/tome/data/talents/gifts/"
                "antimagic.lua:76,112,117"
            ),
        },
    },
    "T_MUTATED_HAND:6": {
        "literal": {
            "text": "30",
            "source": (
                "game/addons/tome-cults/tome-cults/data/talents/demented/"
                "tentacles.lua:36,67,80"
            ),
        },
    },
    "T_MUTATED_HAND:8": {
        "literal": {
            "text": "10",
            "source": (
                "game/addons/tome-cults/tome-cults/data/talents/demented/"
                "tentacles.lua:38,80"
            ),
        },
    },
    "T_HEAVY_WEAPON_EXPERTISE:5": {
        "literal": {
            "text": "4",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                "heavy-weapons.lua:621,781,788"
            ),
        },
    },
    "T_KINETIC_AURA:1": {
        "literal": {
            "text": "0.5",
            "source": (
                "game/modules/tome/data/talents/psionic/"
                "projection.lua:27-29,249,258"
            ),
        },
    },
    "T_KINETIC_AURA:3": {
        "literal": {
            "text": "0.5",
            "source": (
                "game/modules/tome/data/talents/psionic/"
                "projection.lua:27-29,249,258"
            ),
        },
    },
    "T_KINETIC_AURA:4": {
        "literal": {
            "text": "6",
            "source": (
                "game/modules/tome/data/talents/psionic/"
                "projection.lua:145,181-183,250,258"
            ),
        },
    },
    "T_KINETIC_AURA:5": {
        "literal": {
            "text": "6",
            "source": (
                "game/modules/tome/data/talents/psionic/"
                "projection.lua:164,254,258"
            ),
        },
    },
    "T_THERMAL_AURA:1": {
        "literal": {
            "text": "0.5",
            "source": (
                "game/modules/tome/data/talents/psionic/"
                "projection.lua:27-29,369,378"
            ),
        },
    },
    "T_THERMAL_AURA:3": {
        "literal": {
            "text": "0.5",
            "source": (
                "game/modules/tome/data/talents/psionic/"
                "projection.lua:27-29,369,378"
            ),
        },
    },
    "T_THERMAL_AURA:4": {
        "literal": {
            "text": "6",
            "source": (
                "game/modules/tome/data/talents/psionic/"
                "projection.lua:269,310-311,370,378"
            ),
        },
    },
    "T_THERMAL_AURA:5": {
        "literal": {
            "text": "6",
            "source": (
                "game/modules/tome/data/talents/psionic/"
                "projection.lua:293,367,378"
            ),
        },
    },
    "T_UNSEEN_FORCE:4": {
        "literal": {
            "text": "5",
            "source": (
                "game/modules/tome/data/talents/cursed/"
                "force-of-will.lua:326,367"
            ),
        },
    },
    "T_UNSEEN_FORCE:6": {
        "literal": {
            "text": "2",
            "source": (
                "game/modules/tome/data/talents/cursed/"
                "force-of-will.lua:331-333,367"
            ),
        },
    },
    "T_WEAPON_MANIFOLD:3": {
        "literal": {
            "text": "30",
            "source": (
                "game/modules/tome/data/talents/chronomancy/"
                "temporal-combat.lua:276,286,291"
            ),
        },
    },
    "T_WEAPON_MANIFOLD:11": {
        "literal": {
            "text": "30",
            "source": (
                "game/modules/tome/data/talents/chronomancy/"
                "temporal-combat.lua:275,288,291"
            ),
        },
    },
    # Phase 10 cohort v6 static literals (P10-1, 2026-12-18).  Each row is a
    # source-proven constant from the cited source; the shared guard still
    # requires the exact slot id plus ``assumed_static``, so foreign reasons
    # and existing ``ok`` slots fail closed.  ``T_THROWING_KNIVES:0`` and
    # ``T_THROWING_KNIVES:2`` keep their constant 70/50 stat weights in
    # ``literal`` and carry the Lethality stat-label dependency only in
    # ``notes``, outside ``desc=``.  ``T_GLYPHS:10`` lives in the exact-literal
    # map below because its frozen slot is a correlated observation.
    "T_GLYPHS:0": {
        "literal": {
            "text": "10",
            "source": "game/modules/tome/data/talents/celestial/glyphs.lua:32",
        },
    },
    "T_GLYPHS:2": {
        "literal": {
            "text": "4",
            "source": "game/modules/tome/data/talents/celestial/glyphs.lua:42",
        },
    },
    "T_GLYPHS:7": {
        "literal": {
            "text": "2",
            "source": "game/modules/tome/data/talents/celestial/glyphs.lua:61",
        },
    },
    "T_THROWING_KNIVES:0": {
        "literal": {
            "text": "70",
            "source": (
                "game/modules/tome/data/talents/techniques/"
                "throwing-knives.lua:35,61-62,183-188,210-212"
            ),
        },
        "notes": [
            {
                "text": (
                    "The 70% stat weight is the constant `dex=0.7 * 100` in "
                    "`dammod = {dex=0.7, str=0.5}`; knowing `T_LETHALITY` "
                    "changes the second stat label from Str to Cun "
                    "(`dammod = {dex=0.7, cun=0.5}`) without changing the "
                    "numeric weights 70% and 50% (game/modules/tome/data/"
                    "talents/techniques/throwing-knives.lua:35,61-63,"
                    "183-188,210-212)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/techniques/"
                    "throwing-knives.lua:35,61-62,183-188,210-212"
                ),
            }
        ],
    },
    "T_THROWING_KNIVES:2": {
        "literal": {
            "text": "50",
            "source": (
                "game/modules/tome/data/talents/techniques/"
                "throwing-knives.lua:35,61-63,183-188,210-212"
            ),
        },
        "notes": [
            {
                "text": (
                    "The 50% stat weight is the constant `str=0.5 * 100` in "
                    "`dammod = {dex=0.7, str=0.5}`; knowing `T_LETHALITY` "
                    "changes the second stat label from Str to Cun "
                    "(`dammod = {dex=0.7, cun=0.5}`) without changing the "
                    "numeric weights 70% and 50% (game/modules/tome/data/"
                    "talents/techniques/throwing-knives.lua:35,61-63,"
                    "183-188,210-212)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/techniques/"
                    "throwing-knives.lua:35,61-63,183-188,210-212"
                ),
            }
        ],
    },
    "T_THROWING_KNIVES:5": {
        "literal": {
            "text": "2",
            "source": (
                "game/modules/tome/data/talents/techniques/"
                "throwing-knives.lua:138,199-212"
            ),
        },
    },
}


# A4-SQRT source review (2026-12-10).  The eleven weapon-mastery and Psiblades
# slots are all ``conditional_value`` in the discovery grid because the getter
# lives on the talent table rather than in a recorded call.  Reading the source
# gives the displayed formula exactly: ``getPercentInc = sqrt(getTalentLevel/5)
# / 1.5`` printed as ``100*inc`` (``techniques/combat-training.lua:184,189`` and
# the sling/staff/unarmed/guardian/butchery peers), while Psiblades prints four
# separate fields (``gifts/mindstar-mastery.lua:37-41,74``).  As with
# ``SOURCE_PROVEN_STATIC``, the review is keyed by the exact slot id and never
# overrides a correlated slot.  ``T_UNARMED_MASTERY:1`` (``self.level * 0.5``)
# is no longer sampled here: the 2026-12-10 decision approved the plain
# ``Character Level`` label, so F2c-2 emits it through the reviewed conditional
# literal channel.
SOURCE_REVIEWED_SQRT: dict[str, dict[str, Any]] = {
    "T_WEAPONS_MASTERY:0": {
        "literal": {
            "text": "100 * sqrt(Talent Level / 5) / 1.5",
            "source": "game/modules/tome/data/talents/techniques/combat-training.lua:184",
        },
    },
    "T_KNIFE_MASTERY:0": {
        "literal": {
            "text": "100 * sqrt(Talent Level / 5) / 1.5",
            "source": "game/modules/tome/data/talents/techniques/combat-training.lua:202",
        },
    },
    "T_SLING_MASTERY:0": {
        "literal": {
            "text": "100 * sqrt(Talent Level / 5) / 1.5",
            "source": "game/modules/tome/data/talents/techniques/sling.lua:27",
        },
    },
    "T_STAFF_MASTERY:0": {
        "literal": {
            "text": "100 * sqrt(Talent Level / 5) / 1.5",
            "source": "game/modules/tome/data/talents/spells/staff-combat.lua:100",
        },
    },
    "T_UNARMED_MASTERY:0": {
        "literal": {
            "text": "(100 * sqrt(Talent Level / 5) / 1.5)",
            "source": "game/modules/tome/data/talents/techniques/unarmed-training.lua:67",
        },
    },
    "T_STRENGTH_OF_PURPOSE:0": {
        "literal": {
            "text": "100 * sqrt(Talent Level / 5) / 1.5",
            "source": "game/modules/tome/data/talents/chronomancy/guardian.lua:29",
        },
    },
    "T_STEAMSAW_MASTERY:0": {
        "literal": {
            "text": "100 * sqrt(Talent Level / 5) / 1.5",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                "butchery.lua:27"
            ),
        },
    },
    "T_PSIBLADES:0": {
        "literal": {
            "text": "1.076 + 0.324 * sqrt(Talent Level)",
            "source": "game/modules/tome/data/talents/gifts/mindstar-mastery.lua:38",
        },
    },
    "T_PSIBLADES:1": {
        "literal": {
            "text": "0.65 + 0.51 * sqrt(Talent Level)",
            "source": "game/modules/tome/data/talents/gifts/mindstar-mastery.lua:39",
        },
    },
    "T_PSIBLADES:2": {
        "literal": {
            "text": "1.076 + 0.324 * sqrt(Talent Level)",
            "source": "game/modules/tome/data/talents/gifts/mindstar-mastery.lua:37",
        },
    },
    "T_PSIBLADES:3": {
        "literal": {
            "text": "100 * sqrt(Talent Level / 5) / 1.5",
            "source": "game/modules/tome/data/talents/gifts/mindstar-mastery.lua:41",
        },
    },
}


# A4-COND-a/A4-COND-b source review (2026-12-10).  All twenty-five CONDITIONAL
# rows were read.  A4-COND-a covered the twenty A4-SR-COND rows; A4-COND-b
# read the remaining five (``T_ENTROPY:0``, ``T_MILITANT_MIND:0``,
# ``T_SHADOW_WARRIORS:2/4``, ``T_SLING_MASTERY:1``).  Twenty-two are direct
# talent-local display formulas with no recorded call, so they use the A5a
# literal channel.  ``T_BALANCE:2`` reaches its reviewed variable text through
# its ``SOURCE_PROVEN_STATIC`` reason; Time Stop and Entropy are resolved by the
# PM/Extension carriers above.  F4 (2026-12-14) removed the ``T_ENTROPY:0``
# reason blocker so its exact PM/Extension carrier could resolve it.  This map
# never overrides a correlated slot and only applies while the slot's current
# reason matches
# ``from_reason`` (default ``conditional_value``), so a re-bucketed slot fails
# closed.  No new template is introduced.  F2c-2 adds ``T_FEED:0`` from the
# 2026-12-13 accessor review and ``T_UNARMED_MASTERY:1``, which guards the
# A4-SQRT blocker reason ``character_level_atom_unavailable`` plus the current
# ``conditional_value`` discovery reason now that the plain ``Character Level``
# label is approved (2026-12-10 decision).
SOURCE_REVIEWED_CONDITIONAL: dict[str, dict[str, Any]] = {
    "T_BALANCE:0": {
        "literal": {
            "text": "min(10 + 10 * Talent Level, 100)",
            "source": "game/modules/tome/data/talents/psionic/solipsism.lua:73",
        },
    },
    "T_BALANCE:1": {
        "literal": {
            "text": "min(10 + 10 * Talent Level, 100)",
            "source": "game/modules/tome/data/talents/psionic/solipsism.lua:73",
        },
    },
    "T_BLENDED_THREADS:0": {
        "literal": {
            "text": "ceil(Talent Level)",
            "source": (
                "game/modules/tome/data/talents/chronomancy/"
                "threaded-combat.lua:156"
            ),
        },
    },
    "T_BLOOM_HEAL:0": {
        "literal": {
            "text": "7 + Willpower * 0.5",
            "source": "game/modules/tome/data/talents/misc/objects.lua:359",
        },
    },
    "T_BODIES_RESERVE:0": {
        "literal": {
            "text": "min(15, ceil(2 * Talent Level) + 1)",
            "source": (
                "game/addons/tome-possessors/data/talents/psionic/"
                "body-snatcher.lua:28"
            ),
        },
    },
    "T_COMPACT_STEAM_TANK:0": {
        "literal": {
            "text": "floor(5 * Talent Level)",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                "physics.lua:87"
            ),
        },
    },
    "T_DIMENSIONAL_SHIFT:0": {
        "literal": {
            "text": "ceil(Talent Level)",
            "source": (
                "game/modules/tome/data/talents/chronomancy/"
                "spacetime-weaving.lua:99"
            ),
        },
    },
    "T_DREAM_WALK:0": {
        "literal": {
            "text": "max(0, 7 - floor(Talent Level))",
            "source": "game/modules/tome/data/talents/psionic/dreaming.lua:152",
        },
    },
    "T_GOLEM_PORTAL:0": {
        "literal": {
            "text": "min(100, 15 * Raw Talent Level + 25)",
            "source": "game/modules/tome/data/talents/spells/golemancy.lua:485",
        },
    },
    "T_JINXED_TOUCH:0": {
        "literal": {
            "text": (
                "1 (Raw Talent Level 0-1), 2 (Raw Talent Level 2-3), "
                "3 (Raw Talent Level 4+)"
            ),
            "source": (
                "game/addons/tome-cults/tome-cults/data/talents/demented/"
                "calamity.lua:37-46"
            ),
        },
    },
    "T_JINXED_TOUCH:1": {
        "literal": {
            "text": (
                "1 (Raw Talent Level 0-2), 1.5 (Raw Talent Level 3-4), "
                "2 (Raw Talent Level 5+)"
            ),
            "source": (
                "game/addons/tome-cults/tome-cults/data/talents/demented/"
                "calamity.lua:28-36"
            ),
        },
    },
    "T_MASTER_SUMMONER:0": {
        "literal": {
            "text": "min(30, max(5, Raw Talent Level / 15 * 100))",
            "source": (
                "game/modules/tome/data/talents/gifts/summon-advanced.lua:30"
            ),
        },
    },
    "T_MECHARACHNID_CHASSIS:0": {
        "literal": {
            "text": "Raw Talent Level * 3",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                "mecharachnid.lua:658"
            ),
        },
    },
    "T_MILITANT_MIND:0": {
        "literal": {
            "text": "2 * Talent Level",
            "source": "game/modules/tome/data/talents/misc/races.lua:631",
        },
    },
    "T_PREORDAIN:0": {
        "literal": {
            "text": "min(7, 1 + Talent Level)",
            "source": (
                "game/addons/tome-cults/tome-cults/data/talents/demented/"
                "calamity.lua:83"
            ),
        },
    },
    "T_PSIONIC_DUPLICATION:0": {
        "literal": {
            "text": "ceil(Talent Level) + 1",
            "source": (
                "game/addons/tome-possessors/data/talents/psionic/"
                "body-snatcher.lua:218-222"
            ),
        },
    },
    "T_FEED:0": {
        "literal": {
            "text": "sqrt(Talent Level) * 2 + Mindpower * 0.02",
            "source": "game/modules/tome/data/talents/cursed/dark-sustenance.lua:32-33",
        },
    },
    "T_PSYCHOMETRY:0": {
        "literal": {
            "text": "1.1539 * Talent Level",
            "source": "game/modules/tome/data/talents/psionic/mentalism.lua:28",
        },
    },
    "T_SHADOW_WARRIORS:2": {
        "literal": {
            "text": "Raw Talent Level",
            "source": "game/modules/tome/data/talents/cursed/shadows.lua:486",
        },
    },
    "T_SHADOW_WARRIORS:4": {
        "literal": {
            "text": "max(3, 8 - Raw Talent Level)",
            "source": "game/modules/tome/data/talents/cursed/shadows.lua:525",
        },
    },
    "T_SLING_MASTERY:1": {
        "literal": {
            "text": "floor(Talent Level / 2)",
            "source": "game/modules/tome/data/talents/techniques/sling.lua:29",
        },
    },
    "T_STEP_UP:0": {
        "literal": {
            "text": "min(100, 20 * Raw Talent Level)",
            "source": (
                "game/modules/tome/data/talents/techniques/"
                "battle-tactics.lua:52"
            ),
        },
    },
    "T_UNARMED_MASTERY:1": {
        # ``self.level * 0.5`` at ``unarmed-training.lua:73`` (display
        # ``%0.1f`` at :74-75).  The A4-SQRT blocker named
        # ``character_level_atom_unavailable``; the current discovery row
        # spells the same gap ``conditional_value``.  Guard both exact
        # reasons so a re-bucketed or correlated slot stays closed.
        "from_reason": (
            "character_level_atom_unavailable",
            "conditional_value",
        ),
        "literal": {
            "text": "0.5 * Character Level",
            "source": "game/modules/tome/data/talents/techniques/unarmed-training.lua:73",
        },
    },
    "T_VILE_POISONS:0": {
        "literal": {
            "text": "(20 * Talent Level)",
            "source": "game/modules/tome/data/talents/cunning/poisons.lua:285",
        },
    },
}


# F2a exact literals from the F1/A4-SR-COMP source review (2026-12-10).  Each
# slot was ``conditional_value`` in the discovery grid because the getter is a
# talent-local display formula with no recorded call.  The F1 review read the
# exact expression, so the value is emitted through the A5a plain-literal
# channel with the F1 source line.  The map is keyed by the exact slot id and
# applies only while the slot's current reason matches its guard (normally
# ``conditional_value``; the F3 Shaloren row uses ``unsupported``), so a
# correlated, ``ok``, or re-bucketed slot is never overridden.  No new
# template is introduced.
SOURCE_REVIEWED_EXACT_LITERALS: dict[str, dict[str, Any]] = {
    "T_GESTURE_OF_MALICE:0": {
        "literal": {
            "text": "min(30, (sqrt(Talent Level) - 0.5) * 12)",
            "source": "game/modules/tome/data/talents/cursed/gestures.lua:220",
        },
    },
    "T_GOLEM_ARMOUR:1": {
        "literal": {
            "text": "Combat Training Mastery * (Raw Talent Level * 1.4 - 4.2)",
            "source": "game/modules/tome/data/talents/spells/golem.lua:470",
        },
    },
    "T_GOLEM_ARMOUR:2": {
        "literal": {
            "text": "Combat Training Mastery * (Raw Talent Level * 5 - 15)",
            "source": "game/modules/tome/data/talents/spells/golem.lua:469",
        },
    },
    "T_GOLEM_ARMOUR:3": {
        "literal": {
            "text": "Combat Training Mastery * (Raw Talent Level * 1.9 - 5.7)",
            "source": "game/modules/tome/data/talents/spells/golem.lua:471",
        },
    },
    "T_GOLEM_DESTRUCT:1": {
        "literal": {
            "text": "50 + 10 * Golem Level",
            "source": "game/modules/tome/data/talents/spells/golem.lua:449",
        },
    },
    "T_MOLTEN_METAL:0": {
        "literal": {
            "text": "10 + 7 * Talent Level",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/steam/furnace.lua:62"
            ),
        },
    },
    "T_SLOW_MOTION:0": {
        "literal": {
            "text": "min(90, 15 + (Dexterity / 10) * Talent Level)",
            "source": (
                "game/modules/tome/data/talents/techniques/field-control.lua:130"
            ),
        },
    },
    # F3 hard tail (2026-12-13).  The slot is ``correlated`` in the discovery
    # grid, but the generic template rejects its unstable first argument; the
    # user decision 2026-12-10 is the exact source-read literal, not a sampled
    # discovery-context value.
    "T_SHALOREN_SPEED:0": {
        "from_reason": "unsupported",
        "literal": {
            "text": (
                "100 * combatStatScale(max(Dexterity, Magic), 0.1, 0.476)"
            ),
            "source": (
                "game/modules/tome/data/talents/misc/races.lua:173; "
                "game/modules/tome/class/interface/Combat.lua:1574-1589"
            ),
        },
    },
    # Phase 6 cohort v2 exact plain literals (P6-2, 2026-12-15).  Each row is
    # an exact closed formula from the cited source, emitted through the
    # plain-literal channel with an exact-id and reason guard so foreign
    # reasons fail closed.  Discovered ``expression_unverified`` slots still
    # spell the pre-verification reason ``no_transform_fit`` in raw rows, so
    # both spellings are accepted for those exact ids.  ``T_ELDRITCH_BLOW:0``
    # is the unstable-argument ``combatTalentWeaponDamage`` call whose source
    # formula is exact: ``eldritch-shield.lua:43,62`` calls
    # ``combatTalentWeaponDamage(t, 0.6, (100 + combatTalentSpellDamage(t,
    # 50, 300)) / 100)`` and formats ``100 * ...`` with ``%d%%`` (truncate).
    # ``T_DYNAMIC_RECHARGE:1`` is the closed piecewise constant from
    # ``energy-alchemy.lua:57,73-76``.
    "T_BOW_MASTERY:0": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "literal": {
            "text": "100 * sqrt(Talent Level / 5) / 1.5",
            "source": (
                "game/modules/tome/data/talents/techniques/bow.lua:27,34-39"
            ),
        },
    },
    "T_SKIRMISHER_SLING_SUPREMACY:0": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "literal": {
            "text": "100 * sqrt(Talent Level / 5) / 1.5",
            "source": (
                "game/modules/tome/data/talents/techniques/"
                "skirmisher-slings.lua:26,33-38"
            ),
        },
    },
    "T_STEAMGUN_MASTERY:0": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "literal": {
            "text": "100 * sqrt(Talent Level / 5) / 1.5",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                "gunner-training.lua:28,35-40"
            ),
        },
    },
    "T_AUTOLOADER:2": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "literal": {
            "text": "100 * sqrt(Talent Level / 5) / 1.5",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                "gadgets.lua:32,54-65"
            ),
        },
    },
    "T_CLOAK_GESTURE:0": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "literal": {
            "text": "floor(Talent Level / 2) * 2 + 3",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                "avoidance.lua:59,113-117"
            ),
        },
    },
    "T_DYNAMIC_RECHARGE:1": {
        "from_reason": "assumed_static",
        "literal": {
            "text": "Talent Level <= 6 ? 1 : 2",
            "source": (
                "game/modules/tome/data/talents/spells/"
                "energy-alchemy.lua:57,73-76"
            ),
        },
    },
    "T_ELDRITCH_BLOW:0": {
        "from_reason": (
            "unsupported",
            "call arguments differ between discovery contexts",
        ),
        "literal": {
            "text": (
                "floor(100 * combatTalentWeaponDamage(t, 0.6, "
                "(100 + combatTalentSpellDamage(t, 50, 300)) / 100))"
            ),
            "source": (
                "game/modules/tome/data/talents/spells/"
                "eldritch-shield.lua:43,62"
            ),
        },
    },
    "T_PULSE_DETONATOR:1": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "literal": {
            "text": "floor(Talent Level / 2) * 2 + 1",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                "automation.lua:29,48-50"
            ),
        },
    },
    "T_SHARED_INSANITY:1": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "literal": {
            "text": "floor(Raw Talent Level / 2)",
            "source": (
                "game/addons/tome-cults/tome-cults/data/talents/demented/"
                "friend-of-the-worm.lua:528,544-548"
            ),
        },
    },
    "T_THALOREN_WRATH:0": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "literal": {
            "text": "6 + 0.6 * max(Willpower, Constitution)",
            "source": (
                "game/modules/tome/data/talents/misc/races.lua:321,327-329"
            ),
        },
    },
    # Phase 6 cohort v2 special row (P6-4, 2026-12-15), D3: Spinning Backhand
    # is an unstable-argument ``combatScale`` slot whose exact source formula
    # (``pugilism.lua:167-168,257-262``) nests ``combatTalentScale`` inside the
    # ``cs`` x input.  The plain-literal channel spells the engine helpers
    # directly so no wiki template is nested inside the ``{{cs}}`` x parameter.
    "T_SPINNING_BACKHAND:1": {
        "from_reason": "unverified_x",
        "literal": {
            "text": (
                "100 * combatScale(ceil(2 + combatTalentScale(t, 2.2, 4.3))"
                " - 1, 0.15, 1, 0.50, 5)"
            ),
            "source": (
                "game/modules/tome/data/talents/techniques/"
                "pugilism.lua:167-168,257-262"
            ),
        },
    },
    # Phase 7 cohort v3 exact plain literals (P7-2, 2026-12-16).  Each row is
    # an exact closed formula from the cited source, emitted through the
    # plain-literal channel with an exact-id and reason guard so foreign
    # reasons fail closed.  Discovered ``expression_unverified`` slots still
    # spell the pre-verification reason ``no_transform_fit`` in raw rows, so
    # both spellings are accepted for those exact ids.  ``T_SLIME_ROOTS:1`` is
    # a correlated observation of ``getTalentRadius`` whose source radius is
    # exact (``slime.lua:138-140``) and whose generic path reports the
    # observation unsupported; the guard matches only that exact id, call kind,
    # and observation name.
    "T_FIERY_HANDS:2": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "literal": {
            "text": "Talent Level / 3",
            "source": (
                "game/modules/tome/data/talents/spells/enhancement.lua:85,102-108"
            ),
        },
    },
    "T_SHOCK_HANDS:2": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "literal": {
            "text": "Talent Level / 3",
            "source": (
                "game/modules/tome/data/talents/spells/enhancement.lua:128,145-151"
            ),
        },
    },
    "T_PSYSHOT:0": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "literal": {
            "text": "100 * sqrt(Talent Level / 5) / 1.5",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                "psytech-gunnery.lua:32,57-62"
            ),
        },
    },
    "T_SLIME_ROOTS:1": {
        "from_reason": "unsupported",
        "call_fn": "getTalentRadius",
        "literal": {
            "text": "min(4, max(1, 4 - Talent Level / 2))",
            "source": (
                "game/modules/tome/data/talents/gifts/slime.lua:138-140,176-181; "
                "game/engines/default/engine/utils.lua:2418-2422"
            ),
        },
    },
    "T_SPELLCRAFT:0": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "literal": {
            "text": "100 * min(0.3, max(0.05, Raw Talent Level / 15))",
            "source": (
                "game/modules/tome/data/talents/spells/meta.lua:129,145-149; "
                "game/engines/default/engine/utils.lua:2418-2422"
            ),
        },
    },
    # Phase 8 cohort v4 exact plain literals (P8-2, 2026-12-17).  Each row is
    # an exact closed formula from the cited source, emitted through the
    # plain-literal channel with an exact-id and reason guard so foreign
    # reasons fail closed.  Discovered ``expression_unverified`` slots still
    # spell the pre-verification reason ``no_transform_fit`` in raw rows, so
    # both spellings are accepted for those exact ids.  ``T_LIVING_LIGHTNING:3``
    # is the discovery ``assumed_static`` row; it reuses the approved ``Max
    # Life`` label and fails closed unless the recorded discovery grid carries
    # the ``max_life=400`` evidence (token/argument 80) for ``Max Life * 0.2``
    # (``energy-alchemy.lua:203-213``).
    "T_FEARSCAPE_SHIFT:3": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "literal": {
            "text": "min(10, floor(7.5 + Raw Talent Level / 2))",
            "source": (
                "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/talents/"
                "corruptions/fearfire.lua:38,84-87"
            ),
        },
    },
    "T_ICE_WALL:0": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "literal": {
            "text": "3 + floor(Talent Level / 2) * 2",
            "source": (
                "game/modules/tome/data/talents/gifts/cold-drake.lua:137,200-205"
            ),
        },
    },
    "T_HATEFUL_WHISPER:4": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "literal": {
            "text": "min(40, 15 * sqrt(Talent Level))",
            "source": (
                "game/modules/tome/data/talents/cursed/punishments.lua:94-96,132-142"
            ),
        },
    },
    "T_LIVING_LIGHTNING:3": {
        "from_reason": "assumed_static",
        "require_discovery_token": "80",
        "literal": {
            "text": "Max Life * 0.2",
            "source": (
                "game/modules/tome/data/talents/spells/energy-alchemy.lua:203-213"
            ),
        },
    },
    "T_METATEMPORAL_SPINNER:4": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "literal": {
            "text": "100 * sqrt(Talent Level / 5) / 1.5",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/spells/"
                "occult-technomancy.lua:37,105-114"
            ),
        },
    },
    "T_MASTER_MARKSMAN:0": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "literal": {
            "text": "100 * sqrt(Talent Level / 5) / 1.5",
            "source": (
                "game/modules/tome/data/talents/techniques/marksmanship.lua:33,46,49-52"
            ),
        },
    },
    # Phase 8 cohort v4 special plain literal (P8-4, 2026-12-17).  D4: this
    # correlated ``combatLimit`` has an unstable ``x`` argument, so the exact
    # engine helper notation stays plain text rather than nesting
    # ``{{ctmd}}`` inside ``{{cl}}``'s ``x`` parameter.  The
    # reviewed-correlated guard matches only this exact id, call function, and
    # unstable-argument shape (``psychic-assault.lua:75,77,104,108``).
    "T_PSYCHIC_LOBOTOMY:2": {
        "from_reason": "unverified_x",
        "call_fn": "combatLimit",
        "literal": {
            "text": (
                "combatLimit(combatTalentMindDamage(t, 10, 50), 50, 0, 0, "
                "34.7, 34.7)"
            ),
            "source": (
                "game/modules/tome/data/talents/psionic/"
                "psychic-assault.lua:75,77,104,108"
            ),
        },
    },
    # Phase 9 cohort v5 exact plain literals (P9-3, 2026-12-18).  Each row is
    # an exact closed formula from the cited source, emitted through the
    # plain-literal channel with an exact-id and reason guard so foreign
    # reasons and existing ``ok`` slots fail closed.  Discovered
    # ``expression_unverified`` slots still spell the pre-verification reason
    # ``no_transform_fit`` in raw rows, so both spellings are accepted for
    # those exact ids.  Piecewise/conditional branches stay explicit and
    # helper formulas keep the engine's plain helper notation with no wiki
    # template markup inside the literal.
    "T_DREAM_CRUSHER:3": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "literal": {
            "text": "100 * sqrt(Talent Level / 5) / 1.5",
            "source": (
                "game/modules/tome/data/talents/psionic/"
                "dream-smith.lua:197,229-231"
            ),
        },
    },
    "T_LUCKDRINKER:1": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "literal": {
            "text": (
                "1 (Raw Talent Level 1), 2 (Raw Talent Levels 2-3), "
                "3 (Raw Talent Levels 4-5)"
            ),
            "source": (
                "game/addons/tome-cults/tome-cults/data/talents/demented/"
                "calamity.lua:107-115,119,122"
            ),
        },
    },
    "T_LUCKDRINKER:2": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "literal": {
            "text": (
                "1 (Raw Talent Levels 1-2), 1.5 (Raw Talent Levels 3-4), "
                "2 (Raw Talent Level 5)"
            ),
            "source": (
                "game/addons/tome-cults/tome-cults/data/talents/demented/"
                "calamity.lua:98-106,120,122"
            ),
        },
    },
    "T_OVERRUN:2": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "literal": {
            "text": "(100 * sqrt(Talent Level / 5) / 1.5)",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                "mecharachnid.lua:714,777"
            ),
        },
    },
    "T_HORRIFYING_BLOWS:3": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "literal": {
            "text": "1.25 if effective Talent Level >= 3 else 0",
            "source": (
                "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/"
                "talents/corruptions/oppression.lua:53-59,91,98"
            ),
        },
    },
    "T_STONESHIELD:5": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "literal": {
            "text": "100 * sqrt(Talent Level / 5) / 1.5",
            "source": (
                "game/modules/tome/data/talents/gifts/"
                "earthen-power.lua:41,48"
            ),
        },
    },
    "T_SHIVGOROTH_FORM:6": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "literal": {
            "text": "5 + combatSpellpower(0.05) + getTalentLevel(t)",
            "source": (
                "game/modules/tome/data/talents/spells/water.lua:198,206,225; "
                "game/modules/tome/class/Actor.lua:6717-6726"
            ),
        },
    },
    "T_SOLIPSISM:3": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "literal": {
            "text": "100 * (1 - 1 / (1 + (1 + Character Level) / 80))",
            "source": (
                "game/modules/tome/data/talents/psionic/"
                "solipsism.lua:32,35,61,63"
            ),
        },
    },
    "T_CHARGE_LEECH:4": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "literal": {
            "text": "combatTalentLimit(1.5 * Talent Level, 100, 25, 50)",
            "source": (
                "game/modules/tome/data/talents/psionic/"
                "voracity.lua:172-175,209,212"
            ),
        },
    },
    "T_THERMAL_LEECH:2": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "literal": {
            "text": "ceil(combatTalentScale(1.5 * Talent Level, 1.3, 3.2))",
            "source": (
                "game/modules/tome/data/talents/psionic/"
                "voracity.lua:112-115,139-143"
            ),
        },
    },
    "T_DEEPROCK_FORM:1": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "literal": {
            "text": (
                "floor(combatLimit(combatTalentSpellDamage(t, 10, 150), "
                "30, 5, 0, 15.3, 103))"
            ),
            "source": (
                "game/modules/tome/data/talents/spells/deeprock.lua:32,57,60"
            ),
        },
    },
    "T_MUTATED_HAND:7": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "literal": {
            "text": "100 * sqrt(Talent Level / 5) / 1.5",
            "source": (
                "game/addons/tome-cults/tome-cults/data/talents/demented/"
                "tentacles.lua:37,68,80"
            ),
        },
    },
    "T_TRAP_MASTERY:0": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "literal": {
            "text": "min(3, max(1, Raw Talent Level))",
            "source": (
                "game/modules/tome/data/talents/cunning/traps.lua:566,657,665; "
                "game/engines/default/engine/utils.lua:2418-2422"
            ),
        },
    },
    "T_UNSEEN_FORCE:2": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "literal": {
            "text": "combatTalentScale(Talent Level, 25, 150) % 100",
            "source": (
                "game/modules/tome/data/talents/cursed/"
                "force-of-will.lua:343-344,362-364,367"
            ),
        },
    },
    # Phase 10 cohort v6 exact plain literal (P10-1, 2026-12-18).  D2:
    # ``T_GLYPHS:10`` is ``getTwilightKnockback`` returning 1
    # (``glyphs.lua:62,343,353,357``), not the mis-correlated artifact
    # ``getTalentRange`` observation (which returns 10, ``glyphs.lua:32``) or
    # its ``div10`` transform; the reviewed-correlated guard matches only this
    # exact id and a ``getTalentRange`` observation, and foreign calls fail
    # closed.
    "T_GLYPHS:10": {
        "from_reason": "unsupported",
        "call_fn": "getTalentRange",
        "literal": {
            "text": "1",
            "source": (
                "game/modules/tome/data/talents/celestial/"
                "glyphs.lua:32,62,343,353,357"
            ),
        },
    },
    # Phase 10 cohort v6 Destroyer raw-level literals (P10-4, 2026-12-18).
    # D4: ``getDestroy = util.bound(self:getTalentLevelRaw(t), 1, 5)``
    # (``wrath.lua:177,185``; ``utils.lua:2418-2422``) is expanded to the
    # exact ``min(5, max(1, Raw Talent Level))`` bound in each display
    # formula; ceilings and the ``0.4`` float stay verbatim.  Each row accepts
    # both the rendered ``expression_unverified`` reason and the raw
    # pre-verification ``no_transform_fit`` spelling, and foreign reasons or
    # existing ``ok`` slots fail closed.
    "T_DESTROYER:3": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "literal": {
            "text": "ceil(min(5, max(1, Raw Talent Level)) / 3)",
            "source": (
                "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/"
                "talents/corruptions/wrath.lua:177,185,200; "
                "game/engines/default/engine/utils.lua:2418-2422"
            ),
        },
    },
    "T_DESTROYER:5": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "literal": {
            "text": "3 + ceil(min(5, max(1, Raw Talent Level)) / 2)",
            "source": (
                "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/"
                "talents/corruptions/wrath.lua:177,185,201; "
                "game/engines/default/engine/utils.lua:2418-2422"
            ),
        },
    },
    "T_DESTROYER:6": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "literal": {
            "text": "ceil(min(5, max(1, Raw Talent Level)) / 4)",
            "source": (
                "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/"
                "talents/corruptions/wrath.lua:177,185,202; "
                "game/engines/default/engine/utils.lua:2418-2422"
            ),
        },
    },
    "T_DESTROYER:7": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "literal": {
            "text": "ceil(min(5, max(1, Raw Talent Level)) / 2)",
            "source": (
                "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/"
                "talents/corruptions/wrath.lua:177,185,203; "
                "game/engines/default/engine/utils.lua:2418-2422"
            ),
        },
    },
    "T_DESTROYER:9": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "literal": {
            "text": "min(5, max(1, Raw Talent Level)) * 0.4",
            "source": (
                "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/"
                "talents/corruptions/wrath.lua:177,185,205; "
                "game/engines/default/engine/utils.lua:2418-2422"
            ),
        },
    },
}


# F2b-1 plain composite literals from the F2b review (2026-12-10).  All six
# slots were ``conditional_value`` or ``expression_unverified`` in the
# discovery grid because each getter is a talent-local display formula with no
# recorded call.  The F2b review read the exact expression in the pinned 1.7.6
# source, so the value is emitted through the A5a plain-literal channel.  The
# map is keyed by the exact slot id and applies only while the slot's current
# reason matches ``from_reason``; an ``ok``, correlated, or re-bucketed slot is
# never overridden.  No new template is introduced.
SOURCE_REVIEWED_COMPOSITE_LITERALS: dict[str, dict[str, Any]] = {
    "T_RUINED_EARTH:0": {
        "literal": {
            "text": "min(8, 2 + floor(Talent Level))",
            "source": "game/modules/tome/data/talents/cursed/cursed-aura.lua:312",
        },
    },
    "T_RUINED_EARTH:1": {
        "literal": {
            "text": "min(8, 3 + floor(Talent Level))",
            "source": "game/modules/tome/data/talents/cursed/cursed-aura.lua:317",
        },
    },
    "T_RUINED_EARTH:2": {
        "literal": {
            "text": "floor(min(60, 22 + (sqrt(Talent Level) - 1) * 23))",
            "source": "game/modules/tome/data/talents/cursed/cursed-aura.lua:320",
        },
    },
    "T_SANCTUARY:0": {
        # ``expression_unverified`` is the rendered reason; raw discovery
        # slots still spell it ``no_transform_fit`` before verify_expression
        # renames them.
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "literal": {
            "text": "floor(min(35, sqrt(Talent Level) * 11))",
            "source": "game/modules/tome/data/talents/cursed/gloom.lua:199",
        },
    },
    "T_SHADOW_WARRIORS:0": {
        "literal": {
            "text": "floor((sqrt(Talent Level) - 0.5) * 23)",
            "source": "game/modules/tome/data/talents/cursed/shadows.lua:482",
        },
    },
    "T_SHADOW_WARRIORS:1": {
        "literal": {
            "text": "floor((sqrt(Talent Level) - 0.5) * 35)",
            "source": "game/modules/tome/data/talents/cursed/shadows.lua:479",
        },
    },
}


# F2a carriers from the F1/A4-SR-COMP source review (2026-12-10).  Unlike the
# literals, these three slots keep an existing wiki template; only the
# talent-local arithmetic around it was missing.  The map is keyed by the exact
# slot id and applies only while the slot's current reason is unchanged, so a
# correlated, ``ok``, or re-bucketed slot is never overridden.
#
# The two expression rows are ``expression_unverified`` in the rendered
# combined export.  Raw discovery rows still spell that pre-resolution reason
# ``no_transform_fit`` (``verify_expression`` renames it after a failed
# context-only search), so both spellings are accepted for those exact ids;
# ``ambiguous_transform`` is never passed through ``verify_expression``.
SOURCE_REVIEWED_CARRIERS: dict[str, dict[str, Any]] = {
    "T_ASSEMBLE:0": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "max(1, Character Level + {{cs|Talent Level|-6|0.9|2|5}})",
        "template": "cs",
        "args": ["Talent Level", "-6", "0.9", "2", "5"],
        # The floor belongs to the inner {{cs}} term; the outer max(1, ...)
        # is integer-preserving and is not a second floor.
        "rounding": "floor",
        "source": (
            "game/modules/tome/data/talents/spells/master-of-bones.lua:445; "
            "game/modules/tome/data/talents/spells/master-of-bones.lua:498"
        ),
    },
    "T_OGRE_WRATH:0": {
        "from_reason": "ambiguous_transform",
        "fragment": "{{css|Str|5|12}}",
        "template": "css",
        "args": ["Str", "5", "12"],
        "rounding": "floor",
        "source": (
            "game/modules/tome/data/talents/misc/races.lua:1081; "
            "game/modules/tome/data/talents/misc/races.lua:1096"
        ),
    },
    "T_WORM_THAT_WALKS:0": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "(60 + {{ctspd|15|450}}) / 7",
        "template": "ctspd",
        "args": ["15", "450"],
        "rounding": None,
        "source": (
            "game/addons/tome-cults/tome-cults/data/talents/demented/"
            "friend-of-the-worm.lua:348; "
            "game/addons/tome-cults/tome-cults/data/talents/demented/"
            "friend-of-the-worm.lua:425-438"
        ),
    },
}


# F2b-2 composite ``cl``/``ctl`` carriers from the F2b review (2026-12-10).
# These four slots are talent-local display formulas that wrap an existing wiki
# template in extra arithmetic, so the template is kept and the surrounding
# expression is emitted as the fragment.  The map is keyed by the exact slot id
# and applies only while the slot's current reason matches ``from_reason``; an
# ``ok``, correlated, or re-bucketed slot is never overridden.
#
# The three expression rows are ``expression_unverified`` in the rendered
# combined export.  Raw discovery rows still spell that pre-resolution reason
# ``no_transform_fit`` (``verify_expression`` renames it after a failed
# context-only search), so both spellings are accepted for those exact ids.
# ``T_SHADOW_WARRIORS:3`` is gated by the engine's ``getTalentLevelRaw(t) > 0``
# branch, which the discovery grid records as ``conditional_value``.
SOURCE_REVIEWED_COMPOSITE_CARRIERS: dict[str, dict[str, Any]] = {
    "T_FEED_STRENGTHS:0": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": (
            "1 - {{cl|sqrt(Talent Level) * 14 + Mindpower * 0.15"
            "|100|0|0|40|40}} / 100"
        ),
        "template": "cl",
        "args": ["sqrt(Talent Level) * 14 + Mindpower * 0.15", "100", "0", "0", "40", "40"],
        "rounding": None,
        "source": (
            "game/modules/tome/data/talents/cursed/dark-sustenance.lua:188-189; "
            "game/modules/tome/data/talents/cursed/dark-sustenance.lua:191-195"
        ),
    },
    "T_REALITY_SMEARING:0": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "(100 - {{ctl|80|15|65}}) / 100",
        "template": "ctl",
        "args": ["80", "15", "65"],
        "rounding": None,
        "source": (
            "game/modules/tome/data/talents/chronomancy/flux.lua:55; "
            "game/modules/tome/data/talents/chronomancy/flux.lua:91-96"
        ),
    },
    "T_SELF_SACRIFICE:1": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "Max Life / ceil({{ctl|50|10|20}})",
        "template": "ctl",
        "args": ["50", "10", "20"],
        "rounding": None,
        "source": (
            "game/modules/tome/data/talents/cursed/self-hatred.lua:28-30; "
            "game/modules/tome/data/talents/cursed/self-hatred.lua:56-61"
        ),
    },
    "T_SHADOW_WARRIORS:3": {
        "from_reason": "conditional_value",
        "fragment": "floor({{cl|sqrt(Talent Level)|100|7|1|15.65|2.23}})",
        "template": "cl",
        "args": ["sqrt(Talent Level)", "100", "7", "1", "15.65", "2.23"],
        "rounding": "floor",
        "source": (
            "game/modules/tome/data/talents/cursed/shadows.lua:491-497; "
            "game/modules/tome/data/talents/cursed/shadows.lua:520-526"
        ),
    },
}


# F2b-3 ``cts``/``ctstmd`` composite carriers from the F2b review (2026-12-10).
# Five talent-local display formulas that wrap one or two existing wiki templates
# in extra arithmetic; the fragment keeps every template call and the surrounding
# expression, so pagegen substitutes the whole resolved text unchanged.  The map
# is keyed by the exact slot id and applies only while the slot's current reason
# matches ``from_reason``; an ``ok``, correlated, or re-bucketed slot fails
# closed.  Where two templates appear, ``template`` lists both names and ``args``
# lists each template's parameters in order.
#
# The three expression rows are ``expression_unverified`` in the rendered
# combined export; the raw discovery rows still spell that pre-resolution reason
# ``no_transform_fit`` (``verify_expression`` renames it only after a failed
# context-only search), so both spellings are accepted for those exact ids.
SOURCE_REVIEWED_CTS_CARRIERS: dict[str, dict[str, Any]] = {
    "T_DIRGE_OF_FAMINE:0": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "floor({{cts|2|6|0.75}} * sqrt(Character Level))",
        "template": "cts",
        "args": ["2", "6", "0.75"],
        "rounding": "floor",
        "source": (
            "game/modules/tome/data/talents/celestial/dirge.lua:63; "
            "game/modules/tome/data/talents/celestial/dirge.lua:87-90"
        ),
    },
    "T_EMERGENCY_STEAM_PURGE:1": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": (
            "{{ctstmd|20|330}} * "
            "({{cs|min(Steam, 50)|15|0|50|50|1}} / 50)"
        ),
        "template": ["ctstmd", "cs"],
        "args": [
            ["20", "330"],
            ["min(Steam, 50)", "15", "0", "50", "50", "1"],
        ],
        "rounding": None,
        "source": (
            "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
            "engineering.lua:30-31; "
            "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
            "engineering.lua:50-54"
        ),
    },
    "T_EMERGENCY_STEAM_PURGE:2": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": (
            "floor({{cts|2|4.5}} * "
            "{{cs|min(Steam, 50)|15|0|50|50|1}} / 50)"
        ),
        "template": ["cts", "cs"],
        "args": [
            ["2", "4.5"],
            ["min(Steam, 50)", "15", "0", "50", "50", "1"],
        ],
        "rounding": "floor",
        "source": (
            "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
            "engineering.lua:30; "
            "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
            "engineering.lua:32; "
            "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
            "engineering.lua:54"
        ),
    },
    "T_WEAPON_OF_LIGHT:0": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "7 + Spellpower * 0.092 * {{cts|1|7}}",
        "template": "cts",
        "args": ["1", "7"],
        "rounding": None,
        "source": (
            "game/modules/tome/data/talents/celestial/combat.lua:72; "
            "game/modules/tome/data/talents/celestial/combat.lua:108-115"
        ),
    },
    "T_WEAPON_OF_LIGHT:1": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "floor(7 + Spellpower * 0.092 * {{cts|1|7}})",
        "template": "cts",
        "args": ["1", "7"],
        "rounding": "floor",
        "source": (
            "game/modules/tome/data/talents/celestial/combat.lua:72-74; "
            "game/modules/tome/data/talents/celestial/combat.lua:108-115"
        ),
    },
}


# F2b-4 nested ``cts`` + ``ctstd`` carriers from the F2b review (2026-12-10).
# Both slots are the display value of a ``math.ceil`` wrapper around a
# talent-scale term plus a stat-damage term, so the fragment keeps the two
# existing wiki templates and the surrounding ``ceil``.  The map is keyed by
# the exact slot id and applies only while the slot's current reason matches
# ``from_reason``; an ``ok``, correlated, or re-bucketed slot fails closed.
#
# The rows are ``expression_unverified`` in the rendered combined export; the
# raw discovery rows still spell that pre-resolution reason
# ``no_transform_fit`` (``verify_expression`` renames it only after a failed
# context-only search), so both spellings are accepted for these exact ids.
SOURCE_REVIEWED_NESTED_CARRIERS: dict[str, dict[str, Any]] = {
    "T_UNIFIED_BODY:0": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "ceil({{cts|1.5|7.5|0.75}} + {{ctstd|Cun|2|10}})",
        "template": ["cts", "ctstd"],
        "args": [
            ["1.5", "7.5", "0.75"],
            ["Cun", "2", "10"],
        ],
        "rounding": "ceil",
        "source": (
            "game/modules/tome/data/talents/techniques/unarmed-training.lua:83; "
            "game/modules/tome/data/talents/techniques/unarmed-training.lua:94-97"
        ),
    },
    "T_UNIFIED_BODY:1": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "ceil({{cts|1.5|7.5|0.75}} + {{ctstd|Dex|5|25}})",
        "template": ["cts", "ctstd"],
        "args": [
            ["1.5", "7.5", "0.75"],
            ["Dex", "5", "25"],
        ],
        "rounding": "ceil",
        "source": (
            "game/modules/tome/data/talents/techniques/unarmed-training.lua:84; "
            "game/modules/tome/data/talents/techniques/unarmed-training.lua:94-97"
        ),
    },
}


# F2c-1 ``max(ctmd, ctpd)`` accessor carriers from the F2c review
# (2026-12-13).  Antimagic Shield, Mana Clash, and Resolve all display the
# shared ``combatTalentPhysicalMindDamage`` helper, which is
# ``max(combatTalentMindDamage(t, b, s), combatTalentPhysicalDamage(t, b, s))``
# (``gifts/antimagic.lua:20-21``).  Both damage helpers rescale non-linearly
# with talent level (``class/interface/Combat.lua:2152-2158``, ``:1771-1777``,
# ``:1467-1471``), so the fragment preserves both existing wiki template calls
# plus the outer ``floor`` that Lua ``%d`` truncation performs on the recorded
# non-negative values.  The map is keyed by the exact slot id and applies only
# while the slot's current reason matches ``from_reason``; an ``ok``,
# correlated, or re-bucketed slot fails closed.
#
# The rows are ``expression_unverified`` in the rendered combined export; the
# raw discovery rows still spell that pre-resolution reason
# ``no_transform_fit`` (``verify_expression`` renames it only after a failed
# context-only search), so both spellings are accepted for these exact ids.
#
# Antimagic Shield's ``getMax`` multiplies by ``1 + shieldmult`` only when the
# ``T_TRICKY_DEFENSES`` prodigy is known (``gifts/antimagic.lua:133-138``);
# ``shieldmult`` is ``combatStatScale("cun", 0.1, 0.5)`` (``uber/cun.lua:77``).
# The recorded contexts have no prodigy, so the fragment is the exact base
# value and the multiplier stays in ``notes`` rather than ``fragment``/``desc=``.
SOURCE_REVIEWED_F2C_CARRIERS: dict[str, dict[str, Any]] = {
    "T_ANTIMAGIC_SHIELD:0": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "floor(max({{ctmd|20|85}}, {{ctpd|20|85}}))",
        "template": ["ctmd", "ctpd"],
        "args": [
            ["20", "85"],
            ["20", "85"],
        ],
        "rounding": "floor",
        "source": (
            "game/modules/tome/data/talents/gifts/antimagic.lua:20-21; "
            "game/modules/tome/data/talents/gifts/antimagic.lua:133-138; "
            "game/modules/tome/data/talents/uber/cun.lua:77"
        ),
        "notes": [
            {
                "text": (
                    "Base value is exact without the `T_TRICKY_DEFENSES` "
                    "prodigy; if it is known, multiply by "
                    "`1 + combatStatScale(Cun, 0.1, 0.5)`."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/gifts/antimagic.lua:133-138; "
                    "game/modules/tome/data/talents/uber/cun.lua:77"
                ),
            }
        ],
    },
    "T_MANA_CLASH:0": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "floor(max({{ctmd|10|460}}, {{ctpd|10|460}}))",
        "template": ["ctmd", "ctpd"],
        "args": [
            ["10", "460"],
            ["10", "460"],
        ],
        "rounding": "floor",
        "source": (
            "game/modules/tome/data/talents/gifts/antimagic.lua:20-21; "
            "game/modules/tome/data/talents/gifts/antimagic.lua:194; "
            "game/modules/tome/data/talents/gifts/antimagic.lua:219-230"
        ),
    },
    "T_MANA_CLASH:1": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "floor(max({{ctmd|10|460}}, {{ctpd|10|460}}) / 2)",
        "template": ["ctmd", "ctpd"],
        "args": [
            ["10", "460"],
            ["10", "460"],
        ],
        "rounding": "floor",
        "source": (
            "game/modules/tome/data/talents/gifts/antimagic.lua:20-21; "
            "game/modules/tome/data/talents/gifts/antimagic.lua:194; "
            "game/modules/tome/data/talents/gifts/antimagic.lua:222; "
            "game/modules/tome/data/talents/gifts/antimagic.lua:226-230"
        ),
    },
    "T_MANA_CLASH:2": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "floor(max({{ctmd|10|460}}, {{ctpd|10|460}}) / 4)",
        "template": ["ctmd", "ctpd"],
        "args": [
            ["10", "460"],
            ["10", "460"],
        ],
        "rounding": "floor",
        "source": (
            "game/modules/tome/data/talents/gifts/antimagic.lua:20-21; "
            "game/modules/tome/data/talents/gifts/antimagic.lua:194; "
            "game/modules/tome/data/talents/gifts/antimagic.lua:223-224; "
            "game/modules/tome/data/talents/gifts/antimagic.lua:226-230"
        ),
    },
    "T_RESOLVE:0": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "floor(5 + max({{ctmd|15|30}}, {{ctpd|15|30}}))",
        "template": ["ctmd", "ctpd"],
        "args": [
            ["15", "30"],
            ["15", "30"],
        ],
        "rounding": "floor",
        "source": (
            "game/modules/tome/data/talents/gifts/antimagic.lua:31; "
            "game/modules/tome/data/talents/gifts/antimagic.lua:49-57"
        ),
    },
}


# Phase 6 cohort v2 routine existing-template carriers (P6-3, 2026-12-15).
# Every row keeps the existing wiki template(s) and adds only the talent-local
# arithmetic around them.  The map is keyed by the exact slot id and applies
# only while the slot's current reason matches ``from_reason``; an ``ok``,
# correlated, or re-bucketed slot fails closed.  Expression rows accept both
# the rendered ``expression_unverified`` reason and the raw pre-verification
# ``no_transform_fit`` spelling.  ``T_DARK_TORRENT:1`` is the correlated
# unstable-``combatScale`` slot whose ``x`` is the sum of the four referenced
# raw talent levels (``darkness.lua:140-153,430-435``); its raw and rendered
# spellings are ``no_transform_fit`` / ``no_source_candidate``.
#
# ``T_MECHARACHNID:0`` uses ``combatTalentSteamDamage`` verified at
# ``tome-orcs/superload/mod/class/interface/Combat.lua:100-105`` (the same
# Steampower/rescaleDamage shape as the existing ``ctstmd`` template).
# ``T_SOLAR_WIND:1`` uses ``getSlowFromSpeed`` verified inline at
# ``celestial/sol.lua:120``.  ``T_ARCANE_POWER:1`` keeps the sustained
# ``display_resist`` snapshot in ``notes`` rather than in ``desc=``.
SOURCE_REVIEWED_COHORT_V2_CARRIERS: dict[str, dict[str, Any]] = {
    "T_ARCANE_CUNNING:1": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "trunc(Cunning * {{cts|20|40|0.75}} / 100)",
        "template": "cts",
        "args": ["20", "40", "0.75"],
        "rounding": "floor",
        "source": (
            "game/modules/tome/data/talents/techniques/"
            "magical-combat.lua:190,191-195"
        ),
    },
    "T_ARCANE_POWER:1": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "trunc(5 + {{ctspd|10|500}} / 18)",
        "template": "ctspd",
        "args": ["10", "500"],
        "rounding": "floor",
        "source": (
            "game/modules/tome/data/talents/spells/arcane.lua:83,99-102"
        ),
        "notes": [
            {
                "text": (
                    "While Arcane Power is sustained, the displayed arcane "
                    "resistance uses the `display_resist` value snapshotted "
                    "at activation (`self.sustain_talents[t.id].display_resist`) "
                    "rather than recomputing it from current Spellpower."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/spells/arcane.lua:87-88,99-102"
                ),
            }
        ],
    },
    "T_AUGMENT_DESPAIR:1": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "max({{ctspd|15|120}}, {{ctmd|15|120}})",
        "template": ["ctspd", "ctmd"],
        "args": [
            ["15", "120"],
            ["15", "120"],
        ],
        "rounding": None,
        "source": (
            "game/addons/tome-cults/tome-cults/data/talents/demented/"
            "scourge-drake.lua:120,146-149"
        ),
    },
    "T_DARK_TORRENT:1": {
        "from_reason": ("no_source_candidate", "no_transform_fit"),
        "fragment": (
            "floor({{cs|Raw Talent Level of Creeping Darkness"
            " + Raw Talent Level of Dark Vision"
            " + Raw Talent Level of Dark Torrent"
            " + Raw Talent Level of Dark Tendrils|5|1|40|20}})"
        ),
        "template": "cs",
        "args": [
            (
                "Raw Talent Level of Creeping Darkness"
                " + Raw Talent Level of Dark Vision"
                " + Raw Talent Level of Dark Torrent"
                " + Raw Talent Level of Dark Tendrils"
            ),
            "5",
            "1",
            "40",
            "20",
        ],
        "rounding": "floor",
        "source": (
            "game/modules/tome/data/talents/cursed/darkness.lua:140-153,430-435"
        ),
    },
    "T_FATEBREAKER:1": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "floor({{cts|5|20}} + {{ctspd|20|350}} / 100)",
        "template": ["cts", "ctspd"],
        "args": [
            ["5", "20"],
            ["20", "350"],
        ],
        "rounding": "floor",
        "source": (
            "game/addons/tome-cults/tome-cults/data/talents/demented/"
            "calamity.lua:140,155-156"
        ),
    },
    "T_FROM_BELOW_IT_DEVOURS:0": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "floor({{css|Con|70|800}} * (1 + Talent Level / 5))",
        "template": "css",
        "args": ["Con", "70", "800"],
        "rounding": "floor",
        "source": (
            "game/addons/tome-cults/tome-cults/data/talents/misc/"
            "races.lua:109,173-176"
        ),
    },
    "T_INFECTIOUS_MIASMA:0": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "max({{ctspd|15|40}}, {{ctmd|15|40}})",
        "template": ["ctspd", "ctmd"],
        "args": [
            ["15", "40"],
            ["15", "40"],
        ],
        "rounding": None,
        "source": (
            "game/addons/tome-orcs/tome-orcs/data/talents/spells/"
            "undead-drake.lua:78,100-102"
        ),
    },
    "T_MECHARACHNID:0": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "floor((60 + {{ctstmd|15|450}}) / 7)",
        "template": "ctstmd",
        "args": ["15", "450"],
        "rounding": "floor",
        "source": (
            "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
            "mecharachnid.lua:417,485-488; "
            "game/addons/tome-orcs/tome-orcs/superload/mod/class/interface/"
            "Combat.lua:100-105"
        ),
    },
    "T_RAZE:0": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "max({{ctspd|10|20}}, {{ctmd|10|20}})",
        "template": ["ctspd", "ctmd"],
        "args": [
            ["10", "20"],
            ["10", "20"],
        ],
        "rounding": None,
        "source": (
            "game/addons/tome-orcs/tome-orcs/data/talents/spells/"
            "undead-drake.lua:29,55-58"
        ),
    },
    "T_SHADOW_CUNNING:1": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "trunc(Cunning * {{cts|20|40|0.75}} / 100)",
        "template": "cts",
        "args": ["20", "40", "0.75"],
        "rounding": "floor",
        "source": (
            "game/modules/tome/data/talents/cunning/shadow-magic.lua:65-70"
        ),
    },
    "T_SHADOW_FEED:0": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "{{ctl|1|0.45|0.8}} * (1 + {{cts|2.2|15}} / 100)",
        "template": ["ctl", "cts"],
        "args": [
            ["1", "0.45", "0.8"],
            ["2.2", "15"],
        ],
        "rounding": None,
        "source": (
            "game/modules/tome/data/talents/cunning/shadow-magic.lua:84-85,101-105"
        ),
    },
    "T_SMOKE_BOMB:1": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": (
            "ceil(floor({{cs|0.03 * Spellpower * Talent Level|2|0|10|8}}) / 3)"
        ),
        "template": "cs",
        "args": ["0.03 * Spellpower * Talent Level", "2", "0", "10", "8"],
        "rounding": "ceil",
        "source": (
            "game/modules/tome/data/talents/spells/fire-alchemy.lua:61,107-112"
        ),
    },
    "T_SOLAR_WIND:1": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": (
            "floor(100 - 100 / (2 - 1 / (1 + {{ctspd|20|120}} / 100)))"
        ),
        "template": "ctspd",
        "args": ["20", "120"],
        "rounding": "floor",
        "source": (
            "game/addons/tome-orcs/tome-orcs/data/talents/celestial/"
            "sol.lua:119-121,135-139"
        ),
    },
    "T_AMPLIFICATION:2": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": (
            "100 * {{cl|Character Level|0|0.5|1|0.2|50}}"
            " * (1 + {{cts|0.15|0.5|0.75}})"
        ),
        "template": ["cl", "cts"],
        "args": [
            ["Character Level", "0", "0.5", "1", "0.2", "50"],
            ["0.15", "0.5", "0.75"],
        ],
        "rounding": None,
        "source": (
            "game/modules/tome/data/talents/psionic/feedback.lua:70-73,87-92; "
            "game/modules/tome/data/talents/misc/misc.lua:112-116"
        ),
    },
    "T_AEGIS:2": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "100 / (20 + {{ctspd|1|40}})",
        "template": "ctspd",
        "args": ["1", "40"],
        "rounding": None,
        "source": (
            "game/modules/tome/data/talents/spells/aegis.lua:134,171-178"
        ),
    },
    # Phase 6 cohort v2 special rows (P6-4, 2026-12-15).
    "T_BERSERKER:1": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "{{cs|0.07 * Str * Talent Level|5|0|40|35}}",
        "template": "cs",
        "args": ["0.07 * Str * Talent Level", "5", "0", "40", "35"],
        "rounding": "floor",
        "source": (
            "game/modules/tome/data/talents/techniques/2hweapon.lua:72,101-105"
        ),
    },
    "T_BERSERKER_RAGE:1": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "{{cs|0.07 * Str * Talent Level|5|0|40|35}}",
        "template": "cs",
        "args": ["0.07 * Str * Talent Level", "5", "0", "40", "35"],
        "rounding": "floor",
        "source": (
            "game/modules/tome/data/talents/techniques/"
            "strength-of-the-berserker.lua:71,137-142"
        ),
    },
    "T_CRUSHING_HOLD:1": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "Talent Level >= 5 ? trunc({{ctpd|0.05|0.45}} * 100) : 0",
        "template": "ctpd",
        "args": ["0.05", "0.45"],
        "rounding": "floor",
        "source": (
            "game/modules/tome/data/talents/techniques/grappling.lua:120-126,140-148"
        ),
        "notes": [
            {
                "text": (
                    "The slowdown is 0 below Talent Level 5 and equals "
                    "`trunc(combatTalentPhysicalDamage(t, 0.05, 0.45) * 100)` "
                    "at Talent Level 5 or higher "
                    "(game/modules/tome/data/talents/techniques/"
                    "grappling.lua:122-126)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/techniques/"
                    "grappling.lua:122-126"
                ),
            }
        ],
    },
    "T_DEVICE_MASTERY:1": {
        "from_reason": "unverified_x",
        "fragment": (
            "floor(max(0, {{cs|0.25 * Cunning * Talent Level"
            "|10|3.75|90|125|0.25}}))"
        ),
        "template": "cs",
        "args": ["0.25 * Cunning * Talent Level", "10", "3.75", "90", "125", "0.25"],
        "rounding": "floor",
        "source": (
            "game/modules/tome/data/talents/cunning/survival.lua:63-69,70-73"
        ),
        "notes": [
            {
                "text": (
                    "The base disarm power is exact without the additive "
                    "`disarm_bonus` attribute; the displayed value adds "
                    "`self:attr(\"disarm_bonus\") or 0` "
                    "(game/modules/tome/data/talents/cunning/survival.lua:64)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/cunning/"
                    "survival.lua:63-69"
                ),
            }
        ],
    },
    "T_MIND_INJECTION:1": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "floor(140 - {{ctl|60|5|45}})",
        "template": "ctl",
        "args": ["60", "5", "45"],
        "rounding": "floor",
        "source": (
            "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
            "thoughts-of-iron.lua:175,203-204"
        ),
    },
    "T_TAKE_DOWN:1": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": (
            "floor({{ctpd|10|400}} * "
            "(1 + sqrt(Talent Level of Unarmed Mastery / 5) / 1.5))"
        ),
        "template": "ctpd",
        "args": ["10", "400"],
        "rounding": "floor",
        "source": (
            "game/modules/tome/data/talents/techniques/grappling.lua:166,239-244; "
            "game/modules/tome/data/talents/techniques/techniques.lua:282-286"
        ),
    },
}


# Phase 7 cohort v3 routine existing-template carriers (P7-3, 2026-12-16).
# Every row keeps the existing wiki template(s) plus only the talent-local
# arithmetic around them.  The map is keyed by the exact slot id and applies
# only while the slot's current reason matches ``from_reason``; an ``ok``,
# correlated, or re-bucketed slot fails closed.  Expression rows accept both
# the rendered ``expression_unverified`` reason and the raw pre-verification
# ``no_transform_fit`` spelling.  ``T_BULLSEYE:2`` is the ``ambiguous_call``
# cooldown-reduction term (``archery.lua:672,701-706``).
# ``T_DARK_TENDRILS:2`` reuses the exact ``T_DARK_TORRENT:1`` fragment over the
# same sum of four raw talent levels (``darkness.lua:140-153,473-478``); its raw
# and rendered spellings are ``no_transform_fit`` / ``no_source_candidate``.
# The four summon durations keep the documented ``Resilience`` symbol
# (``summon-augmentation.lua:135``) rather than baking the recorded ``-1``
# corner.  ``T_STOP:2`` reuses the existing PM/Extension clamp
# (``chronomancer.lua:188-202``).
SOURCE_REVIEWED_COHORT_V3_CARRIERS: dict[str, dict[str, Any]] = {
    "T_BIOFEEDBACK:3": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": (
            "10 * min(1, {{ctl|0.1|0.85|0.5}})"
            " * {{cs|Willpower * Talent Level|0|0|2.5|500|0.75}}"
        ),
        "template": ["ctl", "cs"],
        "args": [
            ["0.1", "0.85", "0.5"],
            ["Willpower * Talent Level", "0", "0", "2.5", "500", "0.75"],
        ],
        "rounding": None,
        "source": (
            "game/modules/tome/data/talents/psionic/feedback.lua:27-36; "
            "game/modules/tome/class/interface/Combat.lua:1505-1511,1606-1621"
        ),
    },
    "T_BULLSEYE:2": {
        "from_reason": "ambiguous_call",
        "fragment": "floor({{ctl|5|2|4.5}})",
        "template": "ctl",
        "args": ["5", "2", "4.5"],
        "rounding": "floor",
        "source": (
            "game/modules/tome/data/talents/techniques/archery.lua:672,701-706"
        ),
    },
    "T_CALL_OF_THE_CRYPT:1": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "max(1, Character Level + {{cs|Talent Level|-6|0.9|2|5}})",
        "template": "cs",
        "args": ["Talent Level", "-6", "0.9", "2", "5"],
        "rounding": "floor",
        "source": (
            "game/modules/tome/data/talents/spells/master-of-bones.lua:"
            "180-212,278-285"
        ),
    },
    "T_DARK_TENDRILS:2": {
        "from_reason": ("no_source_candidate", "no_transform_fit"),
        "fragment": (
            "floor({{cs|Raw Talent Level of Creeping Darkness"
            " + Raw Talent Level of Dark Vision"
            " + Raw Talent Level of Dark Torrent"
            " + Raw Talent Level of Dark Tendrils|5|1|40|20}})"
        ),
        "template": "cs",
        "args": [
            (
                "Raw Talent Level of Creeping Darkness"
                " + Raw Talent Level of Dark Vision"
                " + Raw Talent Level of Dark Torrent"
                " + Raw Talent Level of Dark Tendrils"
            ),
            "5",
            "1",
            "40",
            "20",
        ],
        "rounding": "floor",
        "source": (
            "game/modules/tome/data/talents/cursed/darkness.lua:140-153,473-478"
        ),
    },
    "T_DIRGE_ACOLYTE:0": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "floor({{cts|2|6|0.75}} * sqrt(Character Level))",
        "template": "cts",
        "args": ["2", "6", "0.75"],
        "rounding": "floor",
        "source": (
            "game/modules/tome/data/talents/celestial/dirge.lua:63,248-260"
        ),
    },
    "T_FIRE_DRAKE:0": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "floor({{cs|Talent Level|2|0|7|5}}) + Resilience",
        "template": "cs",
        "args": ["Talent Level", "2", "0", "7", "5"],
        "rounding": "floor",
        "source": (
            "game/modules/tome/data/talents/gifts/summon-distance.lua:822,896-902; "
            "game/modules/tome/data/talents/gifts/summon-augmentation.lua:135"
        ),
    },
    "T_HYDRA:0": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "floor({{cs|Talent Level|5|0|10|5}}) + Resilience",
        "template": "cs",
        "args": ["Talent Level", "5", "0", "10", "5"],
        "rounding": "floor",
        "source": (
            "game/modules/tome/data/talents/gifts/summon-distance.lua:543,617-623; "
            "game/modules/tome/data/talents/gifts/summon-augmentation.lua:135"
        ),
    },
    "T_JELLY:0": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "floor({{cs|Talent Level|5|0|10|5}}) + Resilience",
        "template": "cs",
        "args": ["Talent Level", "5", "0", "10", "5"],
        "rounding": "floor",
        "source": (
            "game/modules/tome/data/talents/gifts/summon-melee.lua:219,296-302; "
            "game/modules/tome/data/talents/gifts/summon-augmentation.lua:135"
        ),
    },
    "T_STOP:2": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "max(1, ceil(floor(ceil({{cts|2.3|4.3}}) * PM) * Extension))",
        "template": "cts",
        "args": ["2.3", "4.3"],
        "rounding": None,
        "source": (
            "game/modules/tome/data/talents/chronomancy/stasis.lua:87,112-118; "
            "game/modules/tome/data/talents/chronomancy/chronomancer.lua:188-202"
        ),
    },
    "T_TAKE_A_BITE:0": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": (
            "max({{css|Str|50|150}}, {{css|Dex|50|150}},"
            " {{css|Mag|50|150}})"
        ),
        "template": ["css", "css", "css"],
        "args": [
            ["Str", "50", "150"],
            ["Dex", "50", "150"],
            ["Mag", "50", "150"],
        ],
        "rounding": None,
        "source": (
            "game/addons/tome-cults/tome-cults/data/talents/misc/"
            "races.lua:381,407-412; "
            "game/modules/tome/class/interface/Combat.lua:1574-1594"
        ),
    },
    "T_TRAP_LAUNCHER:1": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "(1 - {{cl|Talent Level|0.5|1|0|0.8|5}}) * 100",
        "template": "cl",
        "args": ["Talent Level", "0.5", "1", "0", "0.8", "5"],
        "rounding": None,
        "source": (
            "game/modules/tome/data/talents/cunning/traps.lua:762-766; "
            "game/modules/tome/class/interface/Combat.lua:1521-1534"
        ),
    },
    "T_TURTLE:0": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "floor({{cs|Talent Level|5|0|10|5}}) + Resilience",
        "template": "cs",
        "args": ["Talent Level", "5", "0", "10", "5"],
        "rounding": "floor",
        "source": (
            "game/modules/tome/data/talents/gifts/summon-utility.lua:119,207-213; "
            "game/modules/tome/data/talents/gifts/summon-augmentation.lua:135"
        ),
    },
    # Phase 7 cohort v3 special/decision carriers (P7-4, 2026-12-16).  D1:
    # Metalstar's radius is ``ceil(combatTalentScale(t, 3, 7))`` (with the
    # ``tl <= 0 -> 0.1`` clamp) and Bloodstar prints twice that radius as its
    # plain-text ``Talent Level of Metalstar`` label
    # (``mechstar.lua:31,67,76-81``; ``Combat.lua:1544-1547``).  D2: plain
    # ``Defense`` labels ``combatDefense()`` in Pace Yourself's ``cs`` and
    # Trained Reactions' ``cl`` (``tireless-combatant.lua:101-103,121-129``;
    # ``mobility.lua:303-305,354-364``; ``Combat.lua:1277-1284,1505-1510,
    # 1521-1534,1606-1621``).  D1: Trap Priming's stealth chance uses
    # ``trap_effectiveness`` with Trap Priming's 12/60 mastery endpoints plus
    # Trap Launcher's ``trapStealth`` = ``min(25, Talent Level)``
    # (``traps.lua:82-85,102-106,763,777,817-850``).
    "T_BLOODSTAR:2": {
        "from_reason": "ambiguous_composition",
        "fragment": "2 * ceil({{cs|max(Talent Level of Metalstar, 0.1)|3|1|7|5}})",
        "template": "cs",
        "args": ["max(Talent Level of Metalstar, 0.1)", "3", "1", "7", "5"],
        "rounding": "ceil",
        "source": (
            "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
            "mechstar.lua:31,67,76-81; "
            "game/modules/tome/class/interface/Combat.lua:1544-1547"
        ),
    },
    "T_SKIRMISHER_PACE_YOURSELF:1": {
        "from_reason": "unverified_x",
        "fragment": "{{cs|Defense * Talent Level|5|10|30|550}}",
        "template": "cs",
        "args": ["Defense * Talent Level", "5", "10", "30", "550"],
        "rounding": None,
        "source": (
            "game/modules/tome/data/talents/techniques/"
            "tireless-combatant.lua:101-103,121-129; "
            "game/modules/tome/class/interface/Combat.lua:1277-1284,1505-1510"
        ),
    },
    "T_TRAINED_REACTIONS:2": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": (
            "100 * max(0.1, {{ctl|0.8|0.25|0.6}})"
            " * {{cl|Defense|1|0.25|0|0.55|50}}"
        ),
        "template": ["ctl", "cl"],
        "args": [
            ["0.8", "0.25", "0.6"],
            ["Defense", "1", "0.25", "0", "0.55", "50"],
        ],
        "rounding": None,
        "source": (
            "game/modules/tome/data/talents/techniques/"
            "mobility.lua:303-305,354-364; "
            "game/modules/tome/class/interface/Combat.lua:"
            "1277-1284,1521-1534,1606-1621"
        ),
    },
    "T_TRAP_PRIMING:3": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": (
            "min(100, {{trap|12|60|Cun}} * 10"
            " + min(25, Talent Level of Trap Launcher))"
        ),
        "template": "trap",
        "args": ["12", "60", "Cun"],
        "rounding": None,
        "source": (
            "game/modules/tome/data/talents/cunning/"
            "traps.lua:82-85,102-106,763,777,817-850"
        ),
    },
}


# Phase 8 cohort v4 routine existing-template carriers (P8-3, 2026-12-17).
# Every row keeps the existing wiki template(s) plus only the talent-local
# arithmetic around them.  The map is keyed by the exact slot id and applies
# only while the slot's current reason matches ``from_reason``; an ``ok``,
# correlated, or re-bucketed slot fails closed.  Expression rows accept both
# the rendered ``expression_unverified`` reason and the raw pre-verification
# ``no_transform_fit`` spelling.  ``T_DARK_VISION:2`` is the correlated
# unstable-``combatScale`` slot over the same four raw talent levels as
# ``T_DARK_TORRENT:1`` / ``T_DARK_TENDRILS:2``
# (``darkness.lua:140-153,374-376``); its raw and rendered spellings are
# ``no_transform_fit`` / ``no_source_candidate``.  ``T_CALL_OF_THE_MAUSOLEUM:1``
# and ``T_DREAD:0`` reuse the ``T_CALL_OF_THE_CRYPT:1`` shape; ``T_MINOTAUR:0``
# keeps the documented ``Resilience`` symbol (``summon-augmentation.lua:135``)
# rather than baking the recorded ``-1`` corner.  ``T_PREDATOR:3`` keeps the
# ``* 50`` constant from ``getTypeKillMax``; ``T_UPGRADE:2`` keeps the inner
# ``floor`` around ``cts``; ``T_DECAYING_GROUNDS:1`` reuses the phase-6/7
# ``max(ctspd, ctmd)`` damage carrier.
SOURCE_REVIEWED_COHORT_V4_CARRIERS: dict[str, dict[str, Any]] = {
    "T_AUGMENTATION:1": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "ceil({{cts|0.1|0.3}} * Willpower)",
        "template": "cts",
        "args": ["0.1", "0.3"],
        "rounding": "ceil",
        "source": (
            "game/modules/tome/data/talents/psionic/psi-fighting.lua:"
            "78,81-82,104-110"
        ),
    },
    "T_AUGMENTATION:2": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "ceil({{cts|0.1|0.3}} * Cunning)",
        "template": "cts",
        "args": ["0.1", "0.3"],
        "rounding": "ceil",
        "source": (
            "game/modules/tome/data/talents/psionic/psi-fighting.lua:"
            "78,81-82,104-110"
        ),
    },
    "T_CALL_OF_THE_MAUSOLEUM:1": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "max(1, Character Level + {{cs|Talent Level|-6|0.9|2|5}})",
        "template": "cs",
        "args": ["Talent Level", "-6", "0.9", "2", "5"],
        "rounding": "floor",
        "source": (
            "game/modules/tome/data/talents/spells/master-of-flesh.lua:134,242"
        ),
    },
    "T_DARK_VISION:2": {
        "from_reason": ("no_source_candidate", "no_transform_fit"),
        "fragment": (
            "floor({{cs|Raw Talent Level of Creeping Darkness"
            " + Raw Talent Level of Dark Vision"
            " + Raw Talent Level of Dark Torrent"
            " + Raw Talent Level of Dark Tendrils|5|1|40|20}})"
        ),
        "template": "cs",
        "args": [
            (
                "Raw Talent Level of Creeping Darkness"
                " + Raw Talent Level of Dark Vision"
                " + Raw Talent Level of Dark Torrent"
                " + Raw Talent Level of Dark Tendrils"
            ),
            "5",
            "1",
            "40",
            "20",
        ],
        "rounding": "floor",
        "source": (
            "game/modules/tome/data/talents/cursed/darkness.lua:140-153,374-376"
        ),
    },
    "T_DECAYING_GROUNDS:1": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "max({{ctspd|15|40}}, {{ctmd|15|40}})",
        "template": ["ctspd", "ctmd"],
        "args": [
            ["15", "40"],
            ["15", "40"],
        ],
        "rounding": None,
        "source": (
            "game/addons/tome-cults/tome-cults/data/talents/demented/"
            "scourge-drake.lua:79,100-103; "
            "game/modules/tome/data/talents.lua:100-142"
        ),
    },
    "T_DREAD:0": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "max(1, Character Level + {{cs|Talent Level|-6|0.9|2|5}})",
        "template": "cs",
        "args": ["Talent Level", "-6", "0.9", "2", "5"],
        "rounding": "floor",
        "source": (
            "game/modules/tome/data/talents/spells/dreadmaster.lua:"
            "122,156-165; game/modules/tome/data/talents.lua:92-94"
        ),
    },
    "T_EXPLOSIVE_SHOT:12": {
        "from_reason": "ambiguous_call",
        "fragment": "{{ctl|4|1|2.5}}",
        "template": "ctl",
        "args": ["4", "1", "2.5"],
        "rounding": None,
        "source": (
            "game/modules/tome/data/talents/techniques/munitions.lua:302,379-393"
        ),
    },
    "T_ILLUMINATION:0": {
        "from_reason": "ambiguous_composition",
        "fragment": "ceil(15 + {{ctspd|1|100}})",
        "template": "ctspd",
        "args": ["1", "100"],
        "rounding": "ceil",
        "source": (
            "game/modules/tome/data/talents/celestial/radiance.lua:171,179-184"
        ),
    },
    "T_MINOTAUR:0": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "floor({{cs|Talent Level|2|0|7|5}}) + Resilience",
        "template": "cs",
        "args": ["Talent Level", "2", "0", "7", "5"],
        "rounding": "floor",
        "source": (
            "game/modules/tome/data/talents/gifts/summon-melee.lua:339,411-417; "
            "game/modules/tome/data/talents/gifts/summon-augmentation.lua:135"
        ),
    },
    "T_PREDATOR:3": {
        "from_reason": "transform_unsupported",
        "fragment": "{{cts|0.09|0.6}} * 50",
        "template": "cts",
        "args": ["0.09", "0.6"],
        "rounding": None,
        "source": (
            "game/modules/tome/data/talents/cursed/predator.lua:33,35,57"
        ),
    },
    "T_STONE_VINES:4": {
        "from_reason": "ambiguous_composition",
        "fragment": "floor({{cts|4.5|6.5}}) + 4",
        "template": "cts",
        "args": ["4.5", "6.5"],
        "rounding": "floor",
        "source": (
            "game/modules/tome/data/talents/gifts/earthen-vines.lua:"
            "30,31,52,66-74"
        ),
    },
    "T_UPGRADE:2": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "100 + 3 * floor({{cts|20|100}})",
        "template": "cts",
        "args": ["20", "100"],
        "rounding": "floor",
        "source": (
            "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
            "turrets.lua:717,727-734"
        ),
    },
}


# Phase 8 cohort v4 special existing-template carriers (P8-4, 2026-12-17).
# Every row is keyed by the exact slot id and applies only while the slot's
# current reason matches ``from_reason``; an ``ok``, correlated, or re-bucketed
# slot fails closed.  ``T_TIDAL_WAVE:0`` is the correlated
# ``getTalentRadius`` observation whose exact source radius is
# ``1 + 0.5 * getDuration`` with ``getDuration = 3 +
# combatTalentSpellDamage(t, 5, 5)`` (``water.lua:127-129,134,155-163``;
# ``ActorTalents.lua:1056-1059``); its reviewed-correlated guard matches only
# this exact id, call function, and observation kind.  ``T_DEPLOY_TURRET:1``
# keeps the source ``math.floor`` around ``combatTalentSteamDamage`` that the
# cached page omits (``turrets.lua:40,42,76,82``; ``Combat.lua:100-105``).
# ``T_EXPLOSION_EXPERT:2`` uses the documented ``{{cts|2|6|raw}}`` spelling
# inside the exact ``minmax`` log formula (``explosives.lua:177,179,186-191,
# 193-198``).
SOURCE_REVIEWED_COHORT_V4_SPECIAL_CARRIERS: dict[str, dict[str, Any]] = {
    "T_DEPLOY_TURRET:1": {
        "from_reason": "ambiguous_composition",
        "fragment": "5 + floor({{ctstmd|5|50}})",
        "template": "ctstmd",
        "args": ["5", "50"],
        "rounding": "floor",
        "source": (
            "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
            "turrets.lua:40,42,76,82; "
            "game/addons/tome-orcs/tome-orcs/superload/mod/class/interface/"
            "Combat.lua:100-105"
        ),
    },
    "T_EXPLOSION_EXPERT:2": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": (
            "100 * log10((2 * max(1, floor({{cts|2|6|raw}})) + 1)^1.94) "
            "/ (6 - min(Raw Talent Level, 5))"
        ),
        "template": "cts",
        "args": ["2", "6", "raw"],
        "rounding": "floor",
        "source": (
            "game/modules/tome/data/talents/spells/explosives.lua:"
            "177,179,186-191,193-198"
        ),
    },
    "T_TIDAL_WAVE:0": {
        "from_reason": "unsupported",
        "fragment": "1 + 0.5 * (3 + {{ctspd|5|5}})",
        "template": "ctspd",
        "args": ["5", "5"],
        "rounding": None,
        "source": (
            "game/modules/tome/data/talents/spells/water.lua:127-129,134,"
            "155-163; game/engines/default/engine/interface/"
            "ActorTalents.lua:1056-1059"
        ),
    },
}


# Phase 9 cohort v5 routine existing-template carriers (P9-4, 2026-12-18).
# Every row keeps the existing wiki template(s) plus only the talent-local
# arithmetic around them.  The map is keyed by the exact slot id and applies
# only while the slot's current reason matches ``from_reason``; an ``ok``,
# correlated, or re-bucketed slot fails closed.  Expression rows accept both
# the rendered reason and the raw pre-verification ``no_transform_fit``
# spelling, and ``T_DEEPROCK_FORM:4``/``:6`` also keep their rendered
# ``expression_source_unavailable`` spelling.  The four summon durations keep
# the documented ``Resilience`` symbol (``summon-augmentation.lua:135``)
# rather than baking the recorded ``-1`` corner; ``cts`` log powers keep the
# literal ``log`` third parameter, and the repeated templates in
# ``T_BATHE_IN_LIGHT:2`` and ``T_POISON_STORM:4``/``:6`` list one entry per
# call in source order.
SOURCE_REVIEWED_COHORT_V5_CARRIERS: dict[str, dict[str, Any]] = {
    "T_SUPERCHARGE_GOLEM:0": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "(60 + {{ctspd|15|450}}) / 7",
        "template": "ctspd",
        "args": ["15", "450"],
        "rounding": None,
        "source": (
            "game/modules/tome/data/talents/spells/"
            "advanced-golemancy.lua:86,121-126"
        ),
    },
    "T_BATHE_IN_LIGHT:2": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": (
            "100 * (0.75 * {{ctspd|4|80}}) / (0.75 * {{ctspd|4|80}} + 50)"
        ),
        "template": ["ctspd", "ctspd"],
        "args": [["4", "80"], ["4", "80"]],
        "rounding": None,
        "source": (
            "game/modules/tome/data/talents/celestial/light.lua:64,83-91"
        ),
    },
    "T_HAYMAKER:2": {
        "from_reason": "unverified_x",
        "fragment": "{{cl|Talent Level|0.5|0|0|0.2|10}} * 100",
        "template": "cl",
        "args": ["Talent Level", "0.5", "0", "0", "0.2", "10"],
        "rounding": None,
        "source": (
            "game/modules/tome/data/talents/techniques/"
            "finishing-moves.lua:216-218,260,265; "
            "game/modules/tome/class/interface/Combat.lua:1521-1534"
        ),
    },
    "T_HAYMAKER:3": {
        "from_reason": "unverified_x",
        "fragment": "{{cl|Talent Level + 5|0.5|0|0|0.2|10}} * 100",
        "template": "cl",
        "args": ["Talent Level + 5", "0.5", "0", "0", "0.2", "10"],
        "rounding": None,
        "source": (
            "game/modules/tome/data/talents/techniques/"
            "finishing-moves.lua:215-218,261,265; "
            "game/modules/tome/class/interface/Combat.lua:1521-1534"
        ),
    },
    "T_RIMEBARK:0": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "floor({{cs|Talent Level|5|0|10|5}}) + Resilience",
        "template": "cs",
        "args": ["Talent Level", "5", "0", "10", "5"],
        "rounding": "floor",
        "source": (
            "game/modules/tome/data/talents/gifts/summon-distance.lua:"
            "660,739-740; game/modules/tome/data/talents/gifts/"
            "summon-augmentation.lua:135"
        ),
    },
    "T_RITCH_FLAMESPITTER:0": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "floor({{cs|Talent Level|5|0|10|5}}) + Resilience",
        "template": "cs",
        "args": ["Talent Level", "5", "0", "10", "5"],
        "rounding": "floor",
        "source": (
            "game/modules/tome/data/talents/gifts/summon-distance.lua:"
            "426,495-496; game/modules/tome/data/talents/gifts/"
            "summon-augmentation.lua:135"
        ),
    },
    "T_SCATTER_SHOT:0": {
        "from_reason": "ambiguous_composition",
        "fragment": "2 + floor({{ctl|8|3.5|5.5}})",
        "template": "ctl",
        "args": ["8", "3.5", "5.5"],
        "rounding": "floor",
        "source": (
            "game/modules/tome/data/talents/techniques/"
            "archery.lua:338,405-412"
        ),
    },
    "T_SPIDER:0": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "floor({{cs|Talent Level|5|0|10|5}}) + Resilience",
        "template": "cs",
        "args": ["Talent Level", "5", "0", "10", "5"],
        "rounding": "floor",
        "source": (
            "game/modules/tome/data/talents/gifts/summon-utility.lua:"
            "249,327-328; game/modules/tome/data/talents/gifts/"
            "summon-augmentation.lua:135"
        ),
    },
    "T_TRICK_SHOT:0": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "max(1, floor({{cts|0.8|4.5|log}}))",
        "template": "cts",
        "args": ["0.8", "4.5", "log"],
        "rounding": "floor",
        "source": (
            "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
            "gunslinging.lua:185,253-254"
        ),
    },
    "T_GRAND_ARRIVAL:3": {
        "from_reason": "ambiguous_composition",
        "fragment": "max(1, floor({{cts|0.3|2.7|log}}))",
        "template": "cts",
        "args": ["0.3", "2.7", "log"],
        "rounding": "floor",
        "source": (
            "game/modules/tome/data/talents/gifts/summon-advanced.lua:68,86"
        ),
    },
    "T_GRAND_ARRIVAL:8": {
        "from_reason": "ambiguous_call",
        "fragment": "floor({{cts|1.3|3.7|log}})",
        "template": "cts",
        "args": ["1.3", "3.7", "log"],
        "rounding": "floor",
        "source": (
            "game/modules/tome/data/talents/gifts/"
            "summon-advanced.lua:65,73,86"
        ),
    },
    "T_SOLIPSISM:2": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": (
            "100 - (100 - {{ctl|50|3|11}})"
            " / (1 + (1 + Character Level) / 80)"
        ),
        "template": "ctl",
        "args": ["50", "3", "11"],
        "rounding": None,
        "source": (
            "game/modules/tome/data/talents/psionic/"
            "solipsism.lua:31-36,57,61,63"
        ),
    },
    "T_POISON_STORM:4": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "150 * {{cts|15|40}} / ({{cts|15|40}} + 50)",
        "template": ["cts", "cts"],
        "args": [["15", "40"], ["15", "40"]],
        "rounding": None,
        "source": (
            "game/modules/tome/data/talents/corruptions/"
            "blight.lua:168-173,209-217"
        ),
    },
    "T_POISON_STORM:6": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "50 * {{cts|15|40}} / ({{cts|15|40}} + 26)",
        "template": ["cts", "cts"],
        "args": [["15", "40"], ["15", "40"]],
        "rounding": None,
        "source": (
            "game/modules/tome/data/talents/corruptions/"
            "blight.lua:168-173,209-217"
        ),
    },
    "T_AURA_OF_SILENCE:3": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "max({{ctmd|1|110}}, {{ctpd|1|110}})",
        "template": ["ctmd", "ctpd"],
        "args": [["1", "110"], ["1", "110"]],
        "rounding": None,
        "source": (
            "game/modules/tome/data/talents/gifts/antimagic.lua:"
            "19-21,77,111-117; game/modules/tome/class/interface/"
            "Combat.lua:2152-2158,1771-1777"
        ),
    },
    "T_DEEPROCK_FORM:4": {
        "from_reason": ("expression_source_unavailable", "no_transform_fit"),
        "fragment": "{{ctl|100|6.6|13}}",
        "template": "ctl",
        "args": ["100", "6.6", "13"],
        "rounding": None,
        "source": (
            "game/modules/tome/data/talents/spells/deeprock.lua:34,58,60"
        ),
    },
    "T_DEEPROCK_FORM:6": {
        "from_reason": ("expression_source_unavailable", "no_transform_fit"),
        "fragment": "{{cts|7.3|11.5|0.75}}",
        "template": "cts",
        "args": ["7.3", "11.5", "0.75"],
        "rounding": None,
        "source": (
            "game/modules/tome/data/talents/spells/deeprock.lua:35,58,60"
        ),
    },
    "T_SPLIT:1": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "80 - floor({{ctl|40|5|20}})",
        "template": "ctl",
        "args": ["40", "5", "20"],
        "rounding": "floor",
        "source": (
            "game/addons/tome-cults/tome-cults/data/talents/demented/"
            "timethief.lua:187-188,307-314"
        ),
    },
    "T_SPLIT:2": {
        "from_reason": "ambiguous_composition",
        "fragment": "40 + floor({{ctl|40|5|20}})",
        "template": "ctl",
        "args": ["40", "5", "20"],
        "rounding": "floor",
        "source": (
            "game/addons/tome-cults/tome-cults/data/talents/demented/"
            "timethief.lua:188,301,307-314"
        ),
    },
    "T_SPLIT:3": {
        "from_reason": "ambiguous_composition",
        "fragment": "20 + floor({{ctl|40|5|20}})",
        "template": "ctl",
        "args": ["40", "5", "20"],
        "rounding": "floor",
        "source": (
            "game/addons/tome-cults/tome-cults/data/talents/demented/"
            "timethief.lua:188,239,307-314"
        ),
    },
    "T_SPLIT:4": {
        "from_reason": "ambiguous_composition",
        "fragment": "40 + floor({{ctl|40|5|20}})",
        "template": "ctl",
        "args": ["40", "5", "20"],
        "rounding": "floor",
        "source": (
            "game/addons/tome-cults/tome-cults/data/talents/demented/"
            "timethief.lua:188,301,307-314"
        ),
    },
}


# Phase 9 cohort v5 special existing-template carriers (P9-5, 2026-12-18).
# Every row is keyed by the exact slot id and applies only while the slot's
# current reason matches ``from_reason``; an ``ok``, correlated, or re-bucketed
# slot fails closed.  ``T_CREEPING_DARKNESS:3`` reuses the reviewed four-raw-
# level ``cs`` fragment from ``T_DARK_VISION:2`` (``darkness.lua:140-153,
# 348-353``).  The two Shadow Mages rows keep the source conditional gates:
# ``Talent Level >= 3`` around the raw ``gtl`` and ``floor(Talent Level) >= 3``
# around the ``cl`` chance (``shadows.lua:543-559,598-602``;
# ``Combat.lua:1521``).  ``T_WEAKNESS:4`` uses the approved plain-text Gloom
# sibling labels (``gloom.lua:29-32,150,153``), and ``T_BOULDER_ROCK:5``
# resolves the nested Throw Boulder at ``2 * Raw Talent Level`` with the
# Strength label (``deeprock.lua:89,92``; ``npcs.lua:1167,1181``).  The six
# ``{{trap}}`` rows reuse the existing trap template and carry the phase-6
# Trap Priming endpoints note (``traps.lua:84,102-106,564,665,763,777`` and
# ``:102-106,1860,1948-1960``); Trap Launcher's ``trapStealth`` is
# ``min(25, Talent Level)`` and is 0 when unlearned (``traps.lua:763``;
# ``ActorTalents.lua:1216-1227``).
_TRAP_PRIMING_ENDPOINTS_NOTE: dict[str, Any] = {
    "text": (
        "When Trap Priming is the controlling trap mastery talent "
        "(Trap Priming procs or `turn_procs.trap_mastery_tid`), "
        "the mastery endpoints are 12/60 instead of Trap Mastery's "
        "25/100 (game/modules/tome/data/talents/cunning/"
        "traps.lua:97-105,564,777)."
    ),
    "kind": "state_dependent",
    "evidence": None,
    "source": "source_reviewed",
    "source_ref": (
        "game/modules/tome/data/talents/cunning/traps.lua:97-105,564,777"
    ),
}


SOURCE_REVIEWED_COHORT_V5_SPECIAL_CARRIERS: dict[str, dict[str, Any]] = {
    "T_CREEPING_DARKNESS:3": {
        "from_reason": ("no_source_candidate", "no_transform_fit"),
        "fragment": (
            "floor({{cs|Raw Talent Level of Creeping Darkness"
            " + Raw Talent Level of Dark Vision"
            " + Raw Talent Level of Dark Torrent"
            " + Raw Talent Level of Dark Tendrils|5|1|40|20}})"
        ),
        "template": "cs",
        "args": [
            (
                "Raw Talent Level of Creeping Darkness"
                " + Raw Talent Level of Dark Vision"
                " + Raw Talent Level of Dark Torrent"
                " + Raw Talent Level of Dark Tendrils"
            ),
            "5",
            "1",
            "40",
            "20",
        ],
        "rounding": "floor",
        "source": (
            "game/modules/tome/data/talents/cursed/darkness.lua:140-153,348-353"
        ),
    },
    "T_SHADOW_MAGES:3": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "Talent Level >= 3 ? {{gtl|1|5|raw}} : 0",
        "template": "gtl",
        "args": ["1", "5", "raw"],
        "rounding": None,
        "source": (
            "game/modules/tome/data/talents/cursed/shadows.lua:553-559,598-602"
        ),
    },
    "T_SHADOW_MAGES:4": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": (
            "floor(Talent Level) >= 3 ? "
            "{{cl|sqrt(Talent Level)|100|7|1|15.65|2.23}} : 0"
        ),
        "template": "cl",
        "args": ["sqrt(Talent Level)", "100", "7", "1", "15.65", "2.23"],
        "rounding": None,
        "source": (
            "game/modules/tome/data/talents/cursed/shadows.lua:543-549,598-602; "
            "game/modules/tome/class/interface/Combat.lua:1521"
        ),
    },
    "T_WEAKNESS:4": {
        "from_reason": ("no_source_candidate", "no_transform_fit"),
        "fragment": (
            "{{cs|Talent Level of Gloom + Talent Level of Weakness"
            " + Talent Level of Mindrot + Talent Level of Sanctuary"
            "|1|1|40|20|0.7}}"
        ),
        "template": "cs",
        "args": [
            (
                "Talent Level of Gloom + Talent Level of Weakness"
                " + Talent Level of Mindrot + Talent Level of Sanctuary"
            ),
            "1",
            "1",
            "40",
            "20",
            "0.7",
        ],
        "rounding": None,
        "source": (
            "game/modules/tome/data/talents/cursed/gloom.lua:29-32,150,153"
        ),
    },
    "T_BOULDER_ROCK:5": {
        "from_reason": "unverified_x",
        "fragment": "{{cs|Strength * (2 * Raw Talent Level)|12|0|262|500}}",
        "template": "cs",
        "args": ["Strength * (2 * Raw Talent Level)", "12", "0", "262", "500"],
        "rounding": None,
        "source": (
            "game/modules/tome/data/talents/spells/deeprock.lua:89,92; "
            "game/modules/tome/data/talents/misc/npcs.lua:1167,1181"
        ),
    },
    "T_TRAP_MASTERY:3": {
        "from_reason": ("no_source_candidate", "no_transform_fit"),
        "fragment": (
            "max(1, {{cs|Talent Level * Cunning|10|3.75|75|125|0.25}})"
        ),
        "template": "cs",
        "args": [
            "Talent Level * Cunning",
            "10",
            "3.75",
            "75",
            "125",
            "0.25",
        ],
        "rounding": None,
        "source": (
            "game/modules/tome/data/talents/cunning/traps.lua:"
            "73,102-106,565,665"
        ),
    },
    "T_TRAP_MASTERY:4": {
        "from_reason": ("no_source_candidate", "no_transform_fit"),
        "fragment": (
            "1.25 * max(1, {{cs|Talent Level * Cunning"
            "|10|3.75|75|125|0.25}})"
        ),
        "template": "cs",
        "args": [
            "Talent Level * Cunning",
            "10",
            "3.75",
            "75",
            "125",
            "0.25",
        ],
        "rounding": None,
        "source": (
            "game/modules/tome/data/talents/cunning/traps.lua:73,565,636,665"
        ),
    },
    "T_TRAP_MASTERY:6": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": (
            "min(100, 10 * {{trap|25|100|Cun}}"
            " + min(25, Talent Level of Trap Launcher))"
        ),
        "template": "trap",
        "args": ["25", "100", "Cun"],
        "rounding": None,
        "source": (
            "game/modules/tome/data/talents/cunning/traps.lua:"
            "84,102-106,564,665,763,777"
        ),
        "notes": [_TRAP_PRIMING_ENDPOINTS_NOTE],
    },
    "T_PURGING_TRAP:0": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "(25 + {{trap|25|100|Wil}} * 25)",
        "template": "trap",
        "args": ["25", "100", "Wil"],
        "rounding": None,
        "source": (
            "game/modules/tome/data/talents/cunning/traps.lua:"
            "102-106,1860,1948-1960"
        ),
        "notes": [_TRAP_PRIMING_ENDPOINTS_NOTE],
    },
    "T_PURGING_TRAP:1": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "((25 + {{trap|25|100|Wil}} * 25) / 2)",
        "template": "trap",
        "args": ["25", "100", "Wil"],
        "rounding": None,
        "source": (
            "game/modules/tome/data/talents/cunning/traps.lua:"
            "102-106,1860,1948-1960"
        ),
        "notes": [_TRAP_PRIMING_ENDPOINTS_NOTE],
    },
    "T_PURGING_TRAP:2": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "((25 + {{trap|25|100|Wil}} * 25) / 4)",
        "template": "trap",
        "args": ["25", "100", "Wil"],
        "rounding": None,
        "source": (
            "game/modules/tome/data/talents/cunning/traps.lua:"
            "102-106,1860,1948-1960"
        ),
        "notes": [_TRAP_PRIMING_ENDPOINTS_NOTE],
    },
    "T_PURGING_TRAP:3": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "((25 + {{trap|25|100|Wil}} * 25) / 4)",
        "template": "trap",
        "args": ["25", "100", "Wil"],
        "rounding": None,
        "source": (
            "game/modules/tome/data/talents/cunning/traps.lua:"
            "102-106,1860,1948-1960"
        ),
        "notes": [_TRAP_PRIMING_ENDPOINTS_NOTE],
    },
    "T_PURGING_TRAP:4": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "(25 + {{trap|25|100|Wil}} * 25)",
        "template": "trap",
        "args": ["25", "100", "Wil"],
        "rounding": None,
        "source": (
            "game/modules/tome/data/talents/cunning/traps.lua:"
            "102-106,1860,1948-1960"
        ),
        "notes": [_TRAP_PRIMING_ENDPOINTS_NOTE],
    },
}


# Phase 10 cohort v6 Destroyer existing-template carriers (P10-4, 2026-12-18).
# D4: ``T_DESTROYER:1`` is ``getPower = 5 + math.ceil(
# combatTalentSpellDamage(t, 6, 30))`` and ``:2`` is the tooltip's capped
# percentage ``math.min(math.ceil(getPower / 40 * 100), 100)``
# (``wrath.lua:178,185-202``; ``wrath.lua:178,199``).  Both keep the existing
# ``ctspd`` template with args ``6,30`` and the exact nested ceiling spelling.
# The map is keyed by the exact slot id and applies only while the slot's
# current reason matches ``from_reason``; an ``ok``, correlated, or
# re-bucketed slot fails closed.  ``T_DESTROYER:1`` is
# ``ambiguous_composition``; ``T_DESTROYER:2`` is ``expression_unverified``
# and also accepts the raw pre-verification ``no_transform_fit`` spelling.
SOURCE_REVIEWED_COHORT_V6_CARRIERS: dict[str, dict[str, Any]] = {
    "T_DESTROYER:1": {
        "from_reason": "ambiguous_composition",
        "fragment": "5 + ceil({{ctspd|6|30}})",
        "template": "ctspd",
        "args": ["6", "30"],
        "rounding": "ceil",
        "source": (
            "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/"
            "talents/corruptions/wrath.lua:178,185-202"
        ),
    },
    "T_DESTROYER:2": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "min(100, ceil((5 + ceil({{ctspd|6|30}})) / 40 * 100))",
        "template": "ctspd",
        "args": ["6", "30"],
        "rounding": "ceil",
        "source": (
            "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/"
            "talents/corruptions/wrath.lua:178,199"
        ),
    },
}


# F2b-5 symbolic paradox-modifier / Extension carriers from the F2b review
# (2026-12-10), extended by F4 (2026-12-14) with Time Stop and Entropy.  Each
# slot's ``getDuration`` is exactly
# ``getExtensionModifier(t, floor(<talent-scale term>))``; the helper
# (chronomancer.lua:188-202) floors the value times the paradox modifier,
# rounds that up times the Extension power, then clamps at one.  The approved
# symbolic labels ``PM`` / ``Extension`` keep the live modifier values exact
# instead of baking the recorded 0.5 / 1 corner into the page text.  The map is
# keyed by the exact slot id and applies only while the slot's current reason
# matches ``from_reason``; an ``ok``, correlated, or re-bucketed slot fails
# closed.
SOURCE_REVIEWED_PM_EXTENSION_CARRIERS: dict[str, dict[str, Any]] = {
    "T_SEE_THE_THREADS:0": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "max(1, ceil(floor(floor({{cts|4|16}}) * PM) * Extension))",
        "template": "cts",
        "args": ["4", "16"],
        "rounding": None,
        "source": (
            "game/modules/tome/data/talents/chronomancy/chronomancy.lua:172; "
            "game/modules/tome/data/talents/chronomancy/chronomancy.lua:204-212; "
            "game/modules/tome/data/talents/chronomancy/chronomancer.lua:188-202"
        ),
    },
    "T_STATIC_HISTORY:0": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "max(1, ceil(floor(floor(1 + {{cts|1|7}}) * PM) * Extension))",
        "template": "cts",
        "args": ["1", "7"],
        "rounding": None,
        "source": (
            "game/modules/tome/data/talents/chronomancy/stasis.lua:129; "
            "game/modules/tome/data/talents/chronomancy/stasis.lua:137-142; "
            "game/modules/tome/data/talents/chronomancy/chronomancer.lua:188-202"
        ),
    },
    "T_TWIST_FATE:0": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "max(1, ceil(floor(floor({{cts|1|6}}) * PM) * Extension))",
        "template": "cts",
        "args": ["1", "6"],
        "rounding": None,
        "source": (
            "game/modules/tome/data/talents/chronomancy/flux.lua:157; "
            "game/modules/tome/data/talents/chronomancy/flux.lua:190-215; "
            "game/modules/tome/data/talents/chronomancy/chronomancer.lua:188-202"
        ),
    },
    # F4: Time Stop's duration is
    # ``getExtensionModifier(t, floor(combatTalentLimit(t, 4, 1, 3)))`` and
    # Entropy's is ``getExtensionModifier(t, floor(combatTalentScale(t, 1, 7)))``.
    # The inner terms stay in the existing ``ctl`` / ``cts`` templates; the
    # helper's PM and Extension multipliers stay symbolic.
    "T_TIME_STOP:0": {
        "from_reason": "assumed_static",
        "fragment": "max(1, ceil(floor(floor({{ctl|4|1|3}}) * PM) * Extension))",
        "template": "ctl",
        "args": ["4", "1", "3"],
        "rounding": None,
        "source": (
            "game/modules/tome/data/talents/chronomancy/speed-control.lua:102; "
            "game/modules/tome/data/talents/chronomancy/chronomancer.lua:188-202"
        ),
    },
    "T_ENTROPY:0": {
        "from_reason": "no_transform_fit",
        "fragment": "max(1, ceil(floor(floor({{cts|1|7}}) * PM) * Extension))",
        "template": "cts",
        "args": ["1", "7"],
        "rounding": None,
        "source": (
            "game/modules/tome/data/talents/chronomancy/energy.lua:176; "
            "game/modules/tome/data/talents/chronomancy/chronomancer.lua:188-202"
        ),
    },
    # Phase 6 cohort v2 special PM / Extension rows (P6-4, 2026-12-15).
    "T_CELERITY:1": {
        "from_reason": "assumed_static",
        "fragment": "max(1, ceil(floor(floor({{cts|1|2}}) * PM) * Extension))",
        "template": "cts",
        "args": ["1", "2"],
        "rounding": None,
        "source": (
            "game/modules/tome/data/talents/chronomancy/"
            "speed-control.lua:27,36-39; "
            "game/modules/tome/data/talents/chronomancy/"
            "chronomancer.lua:188-202"
        ),
    },
    "T_TIME_DILATION:1": {
        "from_reason": "assumed_static",
        "fragment": "max(1, ceil(floor(floor({{cts|1|2}}) * PM) * Extension))",
        "template": "cts",
        "args": ["1", "2"],
        "rounding": None,
        "source": (
            "game/modules/tome/data/talents/chronomancy/"
            "speed-control.lua:50,59-63; "
            "game/modules/tome/data/talents/chronomancy/"
            "chronomancer.lua:188-203"
        ),
    },
    "T_TIME_SKIP:1": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": (
            "max(1, ceil(floor((2 + ceil({{cts|0.3|2.3}})) * PM) * Extension))"
        ),
        "template": "cts",
        "args": ["0.3", "2.3"],
        "rounding": None,
        "source": (
            "game/modules/tome/data/talents/chronomancy/"
            "timetravel.lua:134,215-219; "
            "game/modules/tome/data/talents/chronomancy/"
            "chronomancer.lua:188-203"
        ),
    },
    "T_TURN_BACK_THE_CLOCK:1": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "2 + ceil({{ctspd|15|150|PM}} / 15)",
        "template": "ctspd",
        "args": ["15", "150", "PM"],
        "rounding": "ceil",
        "source": (
            "game/modules/tome/data/talents/chronomancy/"
            "age-manipulation.lua:32-33,44-48"
        ),
    },
    "T_WEAPON_FOLDING:0": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "7 + Spellpower * PM * 0.092 * {{cts|1|7}}",
        "template": "cts",
        "args": ["1", "7"],
        "rounding": None,
        "source": (
            "game/modules/tome/data/talents/chronomancy/"
            "temporal-combat.lua:200,214-219; "
            "game/modules/tome/data/talents/chronomancy/"
            "chronomancer.lua:173-185"
        ),
        "notes": [
            {
                "text": (
                    "The base value uses the Paradox Modifier `PM`. If the "
                    "`T_EMPOWER` sustain is active on Weapon Folding, "
                    "`getParadoxSpellpower` adds Empower's power "
                    "(`combatTalentLimit(t, 1, 0.125, 0.55)`) to `PM` "
                    "(game/modules/tome/data/talents/chronomancy/"
                    "chronomancer.lua:173-184; "
                    "game/modules/tome/data/talents/chronomancy/"
                    "spellbinding.lua:23-33)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/chronomancy/"
                    "chronomancer.lua:173-185; "
                    "game/modules/tome/data/talents/chronomancy/"
                    "spellbinding.lua:23-33"
                ),
            }
        ],
    },
}


# Phase 11 P11-2 (2026-12-19): source-faithful exact expression fragments.
# The generic grid fit cannot distinguish a source call from a proportional
# sibling call (or an endpoint-only reference coincidence), so these exact
# slot ids emit the transcribed engine source formula with its citation.
# They apply only while the slot's current reason matches ``from_reason``;
# foreign ids, reasons, correlated slots, and existing ``ok`` rows fail
# closed.  No new template is introduced; the call arguments and coefficients
# stay exactly as the source spells them.
SOURCE_REVIEWED_EXPRESSION_CARRIERS: dict[str, dict[str, Any]] = {
    "T_WAR_HOUND:1": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": (
            "15 + 2 * Mindpower * {{cts|0.2|1|0.75}} + {{cts|2|10|0.75}}"
        ),
        "template": "cts",
        "args": ["0.2", "1", "0.75"],
        "rounding": None,
        "source": "game/modules/tome/data/talents/gifts/summon-melee.lua:114-115",
    },
    "T_WAR_HOUND:2": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": (
            "15 + Mindpower * {{cts|0.2|1|0.75}} + {{cts|2|10|0.75}}"
        ),
        "template": "cts",
        "args": ["0.2", "1", "0.75"],
        "rounding": None,
        "source": "game/modules/tome/data/talents/gifts/summon-melee.lua:114-115",
    },
    "T_MINOTAUR:1": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": (
            "25 + 2.1 * Mindpower * {{cts|0.2|1|0.75}} + {{cts|2|10|0.75}}"
        ),
        "template": "cts",
        "args": ["0.2", "1", "0.75"],
        "rounding": None,
        "source": "game/modules/tome/data/talents/gifts/summon-melee.lua:343-344",
    },
    "T_MINOTAUR:3": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": (
            "10 + 1.8 * Mindpower * {{cts|0.2|1|0.75}} + {{cts|2|10|0.75}}"
        ),
        "template": "cts",
        "args": ["0.2", "1", "0.75"],
        "rounding": None,
        "source": "game/modules/tome/data/talents/gifts/summon-melee.lua:343-344",
    },
    "T_SPIDER:1": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "15 + 2 * Mindpower * {{cts|0.2|1|0.75}}",
        "template": "cts",
        "args": ["0.2", "1", "0.75"],
        "rounding": None,
        "source": (
            "game/modules/tome/data/talents/gifts/summon-utility.lua:253-255"
        ),
    },
    # Same proportional-call reassignment shape (same proof applies).
    "T_STONE_GOLEM:1": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": (
            "15 + 2 * Mindpower * {{cts|0.2|1|0.75}} + {{cts|2|10|0.75}}"
        ),
        "template": "cts",
        "args": ["0.2", "1", "0.75"],
        "rounding": None,
        "source": "game/modules/tome/data/talents/gifts/summon-melee.lua:462-463",
    },
    "T_STONE_GOLEM:3": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": (
            "15 + 1.9 * Mindpower * {{cts|0.2|1|0.75}} + {{cts|2|10|0.75}}"
        ),
        "template": "cts",
        "args": ["0.2", "1", "0.75"],
        "rounding": None,
        "source": "game/modules/tome/data/talents/gifts/summon-melee.lua:462-463",
    },
    "T_HYDRA:1": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "15 + 1.6 * Mindpower * {{cts|0.2|1|0.75}}",
        "template": "cts",
        "args": ["0.2", "1", "0.75"],
        "rounding": None,
        "source": "game/modules/tome/data/talents/gifts/summon-distance.lua:547",
    },
    "T_JELLY:1": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "10 + 1.6 * Mindpower * {{cts|0.2|1|0.75}}",
        "template": "cts",
        "args": ["0.2", "1", "0.75"],
        "rounding": None,
        "source": "game/modules/tome/data/talents/gifts/summon-melee.lua:223-224",
    },
    "T_TURTLE:1": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "15 + 2.1 * Mindpower * {{cts|0.2|1|0.75}}",
        "template": "cts",
        "args": ["0.2", "1", "0.75"],
        "rounding": None,
        "source": (
            "game/modules/tome/data/talents/gifts/summon-utility.lua:121-125"
        ),
    },
    # Endpoint/reference-only coincidence: the source uses the referenced
    # talent's combatTalentLimit directly (acrobatics.lua:22-24,35,197,262), so
    # this exact row preserves the verified 30 - ctl formula while the generic
    # reference-only fit fails closed.
    "T_SKIRMISHER_TRAINED_REACTIONS:2": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "30 - {{ctl|18|3|10}}",
        "template": "ctl",
        "args": ["18", "3", "10"],
        "rounding": None,
        "source": (
            "game/modules/tome/data/talents/techniques/acrobatics.lua:"
            "22-24,35,191-197,262"
        ),
    },
    # ``getHaste`` is ``math.min(0.5, combatTalentSpellDamage(t, 0.1, 0.4))``
    # and info prints it as ``* 100`` (``celestial/sun.lua:193,204``).  The
    # constant-grid discovery character cannot distinguish the display *100
    # from a spurious ``0.25 * Max Life`` product, so this exact source form
    # pins the call, the display factor and the min cap.
    "T_SUNCLOAK:0": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "fragment": "min(50, {{ctspd|10|40}})",
        "template": "ctspd",
        "args": ["10", "40"],
        "rounding": None,
        "source": (
            "game/modules/tome/data/talents/celestial/sun.lua:193,204"
        ),
    },
}


# Phase 11 P11-3 (2026-12-19): reviewed source-backed notation for the 22
# non-canonical ``ctwd`` rows and the unparenthesized percent/unit formulas.
# Each row is exact-id guarded and shape-checked against the recorded call
# arguments/transform (or sampled reason); a missing exact id (for example a
# shifted slot ordinal after a new 2.0 format event) may use the same row only
# when the exact talent id and correlated call shape match one reviewed row
# uniquely; sampled reason-only rows stay exact-id only.  Foreign talent ids,
# altered shapes/reasons, and ambiguous shapes fall through to the existing
# fail-closed paths.  No new template is added:
# genuine percentage ``ctwd`` rows use the wiki percentage parameter convention
# with the remaining structural factor kept visible, while misattributed
# ``ctwd`` fragments are routed to their exact source literal/variable/formula.
SOURCE_REVIEWED_NOTATION_CARRIERS: dict[str, dict[str, Any]] = {
    # -- Genuine percentage-style ctwd formulas (source lines cited) --------
    "T_BLINDSIDE:1": {
        "source_status": "correlated",
        "call_fn": "combatTalentWeaponDamage",
        "call_args": ["T_BLINDSIDE", 0.7, 1.9],
        "transform": ["scale:30"],
        "result_status": "ok",
        "fragment": "({{ctwd|70|190}} * 0.3)",
        "template": "ctwd",
        "args": ["70", "190"],
        "rounding": None,
        "source": "game/modules/tome/data/talents/cursed/strife.lua:274-277",
    },
    "T_CALLED_SHOTS:2": {
        "source_status": "correlated",
        "call_fn": "combatTalentWeaponDamage",
        "call_args": ["T_CALLED_SHOTS", 0.4, 1.0],
        "transform": ["scale:25"],
        "result_status": "ok",
        "fragment": "({{ctwd|40|100}} * 0.25)",
        "template": "ctwd",
        "args": ["40", "100"],
        "rounding": None,
        "source": (
            "game/modules/tome/data/talents/techniques/archery.lua:"
            "593-595,654-660"
        ),
    },
    "T_HAYMAKER:1": {
        "source_status": "correlated",
        "call_fn": "combatTalentWeaponDamage",
        "call_args": ["T_HAYMAKER", 1.2, 3.0],
        "transform": ["scale:200"],
        "result_status": "ok",
        "fragment": "({{ctwd|120|300}} * 2)",
        "template": "ctwd",
        "args": ["120", "300"],
        "rounding": None,
        "source": (
            "game/modules/tome/data/talents/techniques/finishing-moves.lua:"
            "214,257-265"
        ),
    },
    "T_OFFHAND_JAB:1": {
        "source_status": "correlated",
        "call_fn": "combatTalentWeaponDamage",
        "call_args": ["T_OFFHAND_JAB", 1.0, 1.5],
        "transform": ["scale:125"],
        "result_status": "ok",
        "fragment": "({{ctwd|100|150}} * 1.25)",
        "template": "ctwd",
        "args": ["100", "150"],
        "rounding": None,
        "source": (
            "game/modules/tome/data/talents/techniques/dualweapon.lua:"
            "167,203-208"
        ),
    },
    "T_PINCER_STRIKE:0": {
        "source_status": "correlated",
        "call_fn": "combatTalentWeaponDamage",
        "call_args": ["T_PINCER_STRIKE", 0.4, 1.0],
        "transform": ["scale:200"],
        "result_status": "ok",
        "fragment": "({{ctwd|40|100}} * 2)",
        "template": "ctwd",
        "args": ["40", "100"],
        "rounding": None,
        "source": (
            "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
            "mecharachnid.lua:832,857-862"
        ),
    },
    "T_TENDRILS_ERUPTION:4": {
        "source_status": "correlated",
        "call_fn": "combatTalentWeaponDamage",
        "call_args": ["T_TENDRILS_ERUPTION", 1.8, 3.0],
        "transform": ["scale:150"],
        "result_status": "ok",
        "fragment": "({{ctwd|180|300}} * 1.5)",
        "template": "ctwd",
        "args": ["180", "300"],
        "rounding": None,
        "source": (
            "game/addons/tome-cults/tome-cults/data/talents/demented/"
            "tentacles.lua:185,227-235"
        ),
    },
    "T_TINKER_SAW_SHELL:1": {
        "source_status": "correlated",
        "call_fn": "combatTalentWeaponDamage",
        "call_args": ["T_TINKER_SAW_SHELL", 0.5, 3.0],
        "transform": ["scale:50"],
        "result_status": "ok",
        "fragment": "({{ctwd|50|300}} * 0.5)",
        "template": "ctwd",
        "args": ["50", "300"],
        "rounding": None,
        "source": (
            "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
            "other.lua:1554,1563-1567"
        ),
    },
    # Warp Mines detection is ``max(1, trapPower) * 0.8`` where trapPower wraps
    # ``combatScale`` in ``math.max(1, ...)`` (spacetime-folding.lua:217,235).
    # The raw call/transform cannot express the unobserved clamp, so pin the
    # source form without outer parentheses (the sentence already supplies them).
    "T_WARP_MINES:2": {
        "source_status": "correlated",
        "call_fn": "combatScale",
        "call_args": [12, 0, 0, 75, 75],
        "transform": ["scale:4/5"],
        "result_status": "ok",
        "fragment": (
            "max(1, {{cs|Talent Level * 0.15 * Mag|0|0|75|75}}) * 0.8"
        ),
        "template": "cs",
        "args": ["Talent Level * 0.15 * Mag", "0", "0", "75", "75"],
        "rounding": None,
        "source": (
            "game/modules/tome/data/talents/chronomancy/"
            "spacetime-folding.lua:217,235"
        ),
    },
    "T_VOLLEY:2": {
        "source_status": "correlated",
        "call_fn": "combatTalentWeaponDamage",
        "call_args": ["T_VOLLEY", 0.6, 1.4],
        "transform": ["scale:75"],
        "result_status": "ok",
        "fragment": "({{ctwd|60|140}} * 0.75)",
        "template": "ctwd",
        "args": ["60", "140"],
        "rounding": None,
        "source": (
            "game/modules/tome/data/talents/techniques/archery.lua:"
            "509-511,572-577"
        ),
    },
    # -- Misattributed non-ctwd rows corrected to exact source forms --------
    "T_CONCUSSIVE_PUNCH:1": {
        "source_status": "correlated",
        "call_fn": "combatTalentWeaponDamage",
        "call_args": ["T_CONCUSSIVE_PUNCH", 0.6, 1.5],
        "transform": ["floor"],
        "result_status": "variable",
        "variable": "1 + active combo points",
        "source": (
            "game/modules/tome/data/talents/techniques/finishing-moves.lua:"
            "94,124-128; game/modules/tome/class/interface/Combat.lua:2742-2748"
        ),
        "notes": [
            {
                "text": (
                    "The displayed radius is 1 + getCombo(); getCombo reads "
                    "active combo points and the baseline has no combo "
                    "(game/modules/tome/data/talents/techniques/"
                    "finishing-moves.lua:94,124-128; "
                    "game/modules/tome/class/interface/Combat.lua:2742-2748)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/techniques/"
                    "finishing-moves.lua:94,124-128; "
                    "game/modules/tome/class/interface/Combat.lua:2742-2748"
                ),
            }
        ],
    },
    "T_DEATH_DANCE_ASSAULT:0": {
        "source_status": "correlated",
        "call_fn": "combatTalentWeaponDamage",
        "call_args": ["T_DEATH_DANCE_ASSAULT", 1.4, 2.1],
        "transform": ["round"],
        "result_status": "literal",
        "literal": "2",
        "source": (
            "game/modules/tome/data/talents/techniques/2h-assault.lua:"
            "122,158-160"
        ),
    },
    "T_DEMON_SEED_METEOR_SLAM:0": {
        "source_status": "correlated",
        "call_fn": "combatTalentWeaponDamage",
        "call_args": ["T_DEMON_SEED_METEOR_SLAM", 1.5, 2.2],
        "transform": ["round"],
        "result_status": "literal",
        "literal": "2",
        "source": (
            "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/talents/"
            "corruptions/demon-seeds.lua:1065,1137-1140"
        ),
    },
    "T_FUMIGATE:1": {
        "source_status": "correlated",
        "call_fn": "combatTalentWeaponDamage",
        "call_args": ["T_FUMIGATE", 1.0, 1.8],
        "transform": ["floor"],
        "result_status": "variable",
        "variable": "equal to your equipped steamgun's range",
        "source": (
            "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
            "chemical-warfare.lua:139,208-214; "
            "game/modules/tome/class/interface/Archery.lua:42-53"
        ),
        "notes": [
            {
                "text": (
                    "The displayed radius is getTalentRadius(t) = "
                    "steamgun_range = archery_range(self), which depends on "
                    "the equipped archery weapon's range and returns 1 with no "
                    "weapon (game/addons/tome-orcs/tome-orcs/data/talents/"
                    "steam/chemical-warfare.lua:139,208-214; "
                    "game/modules/tome/class/interface/Archery.lua:42-53)."
                ),
                "kind": "equipment_state",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                    "chemical-warfare.lua:139,208-214; "
                    "game/modules/tome/class/interface/Archery.lua:42-53"
                ),
            }
        ],
    },
    "T_LIGHTNING_WEB:3": {
        "source_status": "correlated",
        "call_fn": "combatTalentWeaponDamage",
        "call_args": ["T_LIGHTNING_WEB", 0.2, 0.6],
        "transform": ["floor"],
        "result_status": "variable",
        "variable": "a shield-block-dependent value",
        "source": (
            "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
            "magnetism.lua:274,298-307; "
            "game/modules/tome/class/interface/Combat.lua:2575-2600"
        ),
        "notes": [
            {
                "text": (
                    "The displayed block amount is combatShieldBlock() * "
                    "combatTalentLimit(t, 100, 15, 50) / 100; it depends on "
                    "the equipped shield's block value and returns 0 without "
                    "a shield (game/addons/tome-orcs/tome-orcs/data/talents/"
                    "steam/magnetism.lua:274,298-307; "
                    "game/modules/tome/class/interface/Combat.lua:2575-2600)."
                ),
                "kind": "equipment_state",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                    "magnetism.lua:274,298-307; "
                    "game/modules/tome/class/interface/Combat.lua:2575-2600"
                ),
            }
        ],
    },
    "T_PIERCING_TENTACLE:0": {
        "source_status": "correlated",
        "call_fn": "combatTalentWeaponDamage",
        "call_args": ["T_PIERCING_TENTACLE", 1.1, 1.7],
        "transform": ["floor"],
        "result_status": "literal",
        "literal": "1",
        "source": (
            "game/addons/tome-cults/tome-cults/data/talents/demented/"
            "writhing-body.lua:130,164-168; "
            "game/engines/default/engine/interface/ActorTalents.lua:1049-1053"
        ),
    },
    "T_PSY_WORM:2": {
        "source_status": "correlated",
        "call_fn": "combatTalentWeaponDamage",
        "call_args": ["T_PSY_WORM", 0.5, 1.1],
        "transform": ["round"],
        "result_status": "literal",
        "literal": "1",
        "source": (
            "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
            "dread.lua:138,148-153"
        ),
    },
    "T_SKIRMISHER_BASH_AND_SMASH:1": {
        "source_status": "correlated",
        "call_fn": "combatTalentWeaponDamage",
        "call_args": ["T_SKIRMISHER_BASH_AND_SMASH", 1.0, 2.0],
        "transform": ["scale:7/4", "floor"],
        "result_status": "literal",
        "literal": "Talent Level >= 3 ? 3 : 2",
        "source": (
            "game/modules/tome/data/talents/techniques/buckler-training.lua:"
            "89-95,163-168"
        ),
    },
    "T_TENDRILS_ERUPTION:0": {
        "source_status": "correlated",
        "call_fn": "combatTalentWeaponDamage",
        "call_args": ["T_TENDRILS_ERUPTION", 1.8, 3.0],
        "transform": ["ceil"],
        "result_status": "literal",
        "literal": "3",
        "source": (
            "game/addons/tome-cults/tome-cults/data/talents/demented/"
            "tentacles.lua:180,227-235"
        ),
    },
    "T_UPPERCUT:1": {
        "source_status": "correlated",
        "call_fn": "combatTalentWeaponDamage",
        "call_args": ["T_UPPERCUT", 1.1, 1.8],
        "transform": ["scale:7/3", "floor"],
        "result_status": "ok",
        "fragment": "2 + ceil({{cts|1|5}} * 0.25)",
        "template": "cts",
        "args": ["1", "5"],
        "rounding": "ceil",
        "source": (
            "game/modules/tome/data/talents/techniques/finishing-moves.lua:"
            "36,64-71"
        ),
    },
    "T_WARBORN:2": {
        "source_status": "correlated",
        "call_fn": "combatTalentWeaponDamage",
        "call_args": ["T_WARBORN", 1.5, 3.0],
        "transform": ["ceil"],
        "result_status": "literal",
        "literal": "3",
        "source": (
            "game/addons/tome-cults/tome-cults/data/talents/misc/"
            "races.lua:341,361-364"
        ),
    },
    # -- Unparenthesized percent/unit formulas ------------------------------
    "T_ALCHEMIST_PROTECTION:0": {
        "source_status": "sampled",
        "from_reason": ("no_transform_fit", "expression_unverified"),
        "result_status": "ok",
        "fragment": "(20 * Raw Talent Level)",
        "source": "game/modules/tome/data/talents/spells/explosives.lua:164-168",
    },
    "T_BELLOWING_ROAR:1": {
        "source_status": "sampled",
        "from_reason": ("no_transform_fit", "expression_unverified"),
        "result_status": "ok",
        "fragment": "(6 * Talent Level + 20)",
        "source": "game/modules/tome/data/talents/gifts/fire-drake.lua:116-122",
    },
    "T_CONGEAL_TIME:0": {
        "source_status": "sampled",
        "from_reason": ("no_transform_fit", "expression_unverified"),
        "result_status": "ok",
        "fragment": "(8 * Talent Level)",
        "source": (
            "game/modules/tome/data/talents/spells/temporal.lua:34-35,47-51"
        ),
    },
    "T_DETONATE:11": {
        "source_status": "sampled",
        "from_reason": ("no_transform_fit", "expression_unverified"),
        "result_status": "ok",
        "fragment": "(7.7 * Talent Level + 15)",
        "source": (
            "game/modules/tome/data/talents/gifts/summon-augmentation.lua:"
            "79,109-124"
        ),
    },
    "T_DISPLACEMENT_SHIELD:0": {
        "source_status": "sampled",
        "from_reason": ("no_transform_fit", "expression_unverified"),
        "result_status": "ok",
        "fragment": "(5 * Talent Level + 40)",
        "source": (
            "game/modules/tome/data/talents/spells/conveyance.lua:296,312-320"
        ),
    },
    "T_FORCE_SHIELD:0": {
        "source_status": "sampled",
        "from_reason": ("no_transform_fit", "expression_unverified"),
        "result_status": "ok",
        "fragment": "(100 - 6 * Raw Talent Level)",
        "source": (
            "game/addons/tome-possessors/data/talents/psionic/"
            "psychic-blows.lua:208,238-242"
        ),
    },
    "T_HURRICANE:0": {
        "source_status": "sampled",
        "from_reason": ("no_transform_fit", "expression_unverified"),
        "result_status": "ok",
        "fragment": "(5 * Talent Level + 30)",
        "source": "game/modules/tome/data/talents/spells/storm.lua:115,135-144",
    },
    "T_PROBABILITY_TRAVEL:1": {
        "source_status": "sampled",
        "from_reason": ("no_transform_fit", "expression_unverified"),
        "result_status": "ok",
        "fragment": "(450 - 50 * Raw Talent Level)",
        "source": (
            "game/modules/tome/data/talents/spells/conveyance.lua:347-353"
        ),
    },
    "T_SPELLCRAFT:1": {
        "source_status": "sampled",
        "from_reason": ("no_transform_fit", "expression_unverified"),
        "result_status": "ok",
        "fragment": "(20 * Raw Talent Level)",
        "source": "game/modules/tome/data/talents/spells/meta.lua:128,142-148",
    },
    "T_TEMPEST:2": {
        "source_status": "sampled",
        "from_reason": ("no_transform_fit", "expression_unverified"),
        "result_status": "ok",
        "fragment": "(9 * Talent Level)",
        "source": "game/modules/tome/data/talents/spells/storm.lua:159,182-188",
    },
    "T_TEMPEST:3": {
        "source_status": "sampled",
        "from_reason": ("no_transform_fit", "expression_unverified"),
        "result_status": "ok",
        "fragment": "(4.5 * Talent Level)",
        "source": "game/modules/tome/data/talents/spells/storm.lua:159,182-188",
    },
    "T_UTTERCOLD:2": {
        "source_status": "sampled",
        "from_reason": ("no_transform_fit", "expression_unverified"),
        "result_status": "ok",
        "fragment": "(20 * Raw Talent Level)",
        "source": "game/modules/tome/data/talents/spells/ice.lua:172,199-205",
    },
    "T_WILDFIRE:2": {
        "source_status": "sampled",
        "from_reason": ("no_transform_fit", "expression_unverified"),
        "result_status": "ok",
        "fragment": "(14 * Talent Level)",
        "source": "game/modules/tome/data/talents/spells/wildfire.lua:148,173-178",
    },
    "T_GOLEM_MOLTEN_SKIN:1": {
        "source_status": "sampled",
        "from_reason": ("no_transform_fit", "expression_unverified"),
        "result_status": "ok",
        "fragment": "(Talent Level + 5)",
        "source": "game/modules/tome/data/talents/spells/golem.lua:403,423-428",
    },
}


def _notation_args_equal(actual: Any, expected: Sequence[Any]) -> bool:
    if not isinstance(actual, (list, tuple)) or len(actual) != len(expected):
        return False
    for left, right in zip(actual, expected):
        if isinstance(right, (int, float)) and not isinstance(right, bool):
            if isinstance(left, bool) or not isinstance(left, (int, float)):
                return False
            if abs(float(left) - float(right)) > 1e-9:
                return False
        elif left != right:
            return False
    return True


def _reviewed_notation_guards(
    slot: Mapping[str, Any], review: Mapping[str, Any]
) -> bool:
    """Check the raw status and call/reason shape guards for one row."""
    source_status = review.get("source_status")
    if slot.get("status") != source_status:
        return False
    if source_status == "correlated":
        call = slot.get("call") or {}
        if call.get("fn") != review.get("call_fn") or call.get("kind") != "primitive":
            return False
        if not _notation_args_equal(slot.get("call_args"), review.get("call_args", ())):
            return False
        if _transform_chain(slot) != list(review.get("transform") or ()):
            return False
        return True
    reason = slot.get("reason_code") or slot.get("reason_detail")
    guards = review.get("from_reason") or ()
    if isinstance(guards, str):
        guards = (guards,)
    return reason in guards


def _find_reviewed_notation(
    slot_id: str, slot: Mapping[str, Any]
) -> Mapping[str, Any] | None:
    """Resolve the exact reviewed row, or a unique replaceable-ordinal match.

    Exact ids stay authoritative and fail closed if their shape changes.  If
    the exact id is absent (for example a shifted slot ordinal after a new
    format event), the same talent's correlated reviewed rows are matched by
    their raw status, call function/kind, call args, and transform.  Sampled
    reason-only rows do not have that call-shape guard and stay exact-id only.
    The fallback only applies when exactly one reviewed row matches, so
    ambiguous shared shapes fail closed.
    """
    if slot_id in SOURCE_REVIEWED_NOTATION_CARRIERS:
        review = SOURCE_REVIEWED_NOTATION_CARRIERS[slot_id]
        return review if _reviewed_notation_guards(slot, review) else None
    talent_id, separator, _ = slot_id.partition(":")
    if not separator:
        return None
    matches = [
        review
        for key, review in SOURCE_REVIEWED_NOTATION_CARRIERS.items()
        if key.partition(":")[0] == talent_id
        and review.get("source_status") == "correlated"
        and _reviewed_notation_guards(slot, review)
    ]
    if len(matches) == 1:
        return matches[0]
    return None


def _reviewed_notation(
    slot_id: str, slot: Mapping[str, Any], base: Mapping[str, Any]
) -> dict[str, Any] | None:
    """Apply an exact-id or unique-shape-guarded P11-3 notation disposition."""
    review = _find_reviewed_notation(slot_id, slot)
    if review is None:
        return None
    notes = list(base.get("notes") or []) + list(review.get("notes") or [])
    result_status = review.get("result_status")
    if result_status == "ok":
        return {
            **base,
            "status": "ok",
            "fragment": review["fragment"],
            "template": review.get("template"),
            "args": review.get("args"),
            "rounding": review.get("rounding"),
            "source": review["source"],
            "notes": notes,
            "reason": None,
        }
    if result_status == "literal":
        return {
            **base,
            "status": LITERAL_STATUS,
            "fragment": None,
            "template": None,
            "args": None,
            "literal": {"text": review["literal"], "source": review["source"]},
            "notes": notes,
            "reason": None,
        }
    if result_status == "variable":
        return {
            **base,
            "status": "variable",
            "fragment": None,
            "template": None,
            "args": None,
            "literal": None,
            "variable": {"text": review["variable"], "source": review["source"]},
            "source": review["source"],
            "notes": notes,
            "reason": None,
        }
    return None


# Phase 12 P12-2 (2026-12-19): reviewed parenthesization for loose arithmetic
# directly before ``%``/``points`` plus the reviewed ``T_MEDITATION:0/1``
# siblings.  Each row is exact-id and shape guarded (raw status, call fn/args,
# transform, rendered fragment/template/args/rounding); a foreign id, shape, or
# sampled reason falls through unchanged.  The arithmetic and template
# arguments are kept verbatim: only the already-rendered fragment is wrapped
# in parentheses.  ``source`` records the engine expression line for tests.
SOURCE_REVIEWED_LOOSE_PARENTHESES: dict[str, dict[str, Any]] = {
    "T_ALLOYED_MUNITIONS:6": {
        "source_status": "correlated",
        "call_fn": "combatTalentLimit",
        "call_args": ["T_ALLOYED_MUNITIONS", 25, 5, 15],
        "call_args_stable": True,
        "transform": ["offset:5"],
        "fragment": "5 + {{ctl|25|5|15}}",
        "template": "ctl",
        "args": ["25", "5", "15"],
        "source": "game/modules/tome/data/talents/techniques/munitions.lua:431",
    },
    "T_BURNING_SACRIFICE:1": {
        "source_status": "correlated",
        "call_fn": "combatTalentScale",
        "call_args": ["T_BURNING_SACRIFICE", 25, 90, 0.75],
        "call_args_stable": True,
        "transform": ["ceil", "offset:100"],
        "fragment": "100 + {{cts|25|90|0.75}}",
        "template": "cts",
        "args": ["25", "90", "0.75"],
        "rounding": "ceil",
        "source": (
            "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/talents/"
            "corruptions/heart-of-fire.lua:29"
        ),
    },
    "T_CATALEPSY:2": {
        "source_status": "correlated",
        "call_fn": "combatTalentSpellDamage",
        "call_args": ["T_CATALEPSY", 0, 50],
        "call_args_stable": True,
        "transform": ["offset:100"],
        "fragment": "100 + {{ctspd|0|50}}",
        "template": "ctspd",
        "args": ["0", "50"],
        "source": "game/modules/tome/data/talents/corruptions/plague.lua:209",
    },
    "T_CLARITY:1": {
        "source_status": "correlated",
        "call_fn": "combatTalentLimit",
        "call_args": ["T_CLARITY", 0, 0.85, 0.6],
        "call_args_stable": True,
        "transform": ["mul100", "subfrom:100"],
        "fragment": "100 - {{ctl|0|85|60}}",
        "template": "ctl",
        "args": ["0", "85", "60"],
        "source": "game/modules/tome/data/talents/psionic/solipsism.lua:137",
    },
    "T_DUAL_WEAPON_MASTERY:0": {
        "source_status": "correlated",
        "call_fn": "combatTalentLimit",
        "call_args": ["T_DUAL_WEAPON_MASTERY", 1, 0.6, 0.85],
        "call_args_stable": True,
        "transform": ["mul100", "subfrom:100"],
        "fragment": "100 - {{ctl|100|60|85}}",
        "template": "ctl",
        "args": ["100", "60", "85"],
        "source": "game/modules/tome/data/talents/techniques/duelist.lua:69",
    },
    "T_DUCK_AND_DODGE:0": {
        "source_status": "sampled",
        "reason_code": "no_transform_fit",
        "fragment": "15 - Raw Talent Level",
        "template": None,
        "args": None,
        "source": "game/modules/tome/data/talents/misc/races.lua:604",
    },
    "T_ENTROPIC_GIFT:0": {
        "source_status": "correlated",
        "call_fn": "combatTalentScale",
        "call_args": ["T_ENTROPIC_GIFT", 70, 120],
        "call_args_stable": True,
        "transform": ["offset:40"],
        "fragment": "40 + {{cts|70|120}}",
        "template": "cts",
        "args": ["70", "120"],
        "source": (
            "game/addons/tome-cults/tome-cults/data/talents/demented/"
            "entropy.lua:38"
        ),
    },
    "T_EXOTIC_MUNITIONS:4": {
        "source_status": "correlated",
        "call_fn": "combatTalentLimit",
        "call_args": ["T_EXOTIC_MUNITIONS", 25, 5, 15],
        "call_args_stable": True,
        "transform": ["offset:5"],
        "fragment": "5 + {{ctl|25|5|15}}",
        "template": "ctl",
        "args": ["25", "5", "15"],
        "source": "game/modules/tome/data/talents/techniques/munitions.lua:44",
    },
    "T_FRANTIC_SUMMONING:0": {
        "source_status": "correlated",
        "call_fn": "combatTalentLimit",
        "call_args": ["T_FRANTIC_SUMMONING", 85, 35, 65],
        "call_args_stable": True,
        "transform": ["subfrom:100"],
        "fragment": "100 - {{ctl|85|35|65}}",
        "template": "ctl",
        "args": ["85", "35", "65"],
        "source": (
            "game/modules/tome/data/talents/gifts/summon-utility.lua:349"
        ),
    },
    "T_GOLEM_MOLTEN_SKIN:2": {
        "source_status": "correlated",
        "call_fn": "combatTalentSpellDamage",
        "call_args": ["T_GOLEM_MOLTEN_SKIN", 12, 60],
        "call_args_stable": True,
        "transform": ["offset:30"],
        "fragment": "30 + {{ctspd|12|60}}",
        "template": "ctspd",
        "args": ["12", "60"],
        "source": "game/modules/tome/data/talents/spells/golem.lua:428",
    },
    "T_HAYMAKER:2": {
        "source_status": "correlated",
        "call_fn": "combatLimit",
        "call_args_stable": False,
        "call_args_unstable": [0],
        "transform": ["mul100"],
        "fragment": "{{cl|Talent Level|0.5|0|0|0.2|10}} * 100",
        "template": "cl",
        "args": ["Talent Level", "0.5", "0", "0", "0.2", "10"],
        "source": (
            "game/modules/tome/data/talents/techniques/finishing-moves.lua:"
            "216-218,260,265; game/modules/tome/class/interface/Combat.lua:"
            "1521-1534"
        ),
    },
    "T_HAYMAKER:3": {
        "source_status": "correlated",
        "call_fn": "combatLimit",
        "call_args_stable": False,
        "call_args_unstable": [0],
        "transform": ["mul100"],
        "fragment": "{{cl|Talent Level + 5|0.5|0|0|0.2|10}} * 100",
        "template": "cl",
        "args": ["Talent Level + 5", "0.5", "0", "0", "0.2", "10"],
        "source": (
            "game/modules/tome/data/talents/techniques/finishing-moves.lua:"
            "215-218,261,265; game/modules/tome/class/interface/Combat.lua:"
            "1521-1534"
        ),
    },
    "T_LOCK_ON:0": {
        "source_status": "correlated",
        "call_fn": "combatTalentScale",
        "call_args": ["T_LOCK_ON", 40, 120],
        "call_args_stable": True,
        "transform": ["floor", "offset:40"],
        "fragment": "40 + {{cts|40|120}}",
        "template": "cts",
        "args": ["40", "120"],
        "rounding": "floor",
        "source": (
            "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
            "artillery.lua:118"
        ),
    },
    "T_MEDITATION:2": {
        "source_status": "correlated",
        "call_fn": "combatTalentMindDamage",
        "call_args": ["T_MEDITATION", 12, 30],
        "call_args_stable": True,
        "transform": ["offset:5"],
        "fragment": "5 + {{ctmd|12|30}}",
        "template": "ctmd",
        "args": ["12", "30"],
        "source": "game/modules/tome/data/talents/gifts/call.lua:80",
    },
    "T_MIND_INJECTION:0": {
        "source_status": "correlated",
        "call_fn": "combatTalentScale",
        "call_args": ["T_MIND_INJECTION", 10, 50],
        "call_args_stable": True,
        "transform": ["floor", "offset:60"],
        "fragment": "60 + {{cts|10|50}}",
        "template": "cts",
        "args": ["10", "50"],
        "rounding": "floor",
        "source": (
            "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
            "thoughts-of-iron.lua:174"
        ),
    },
    "T_PHANTASMAL_SHIELD:0": {
        "source_status": "correlated",
        "call_fn": "combatTalentSpellDamage",
        "call_args": ["T_PHANTASMAL_SHIELD", 1, 16],
        "call_args_stable": True,
        "transform": ["offset:5"],
        "fragment": "5 + {{ctspd|1|16}}",
        "template": "ctspd",
        "args": ["1", "16"],
        "source": "game/modules/tome/data/talents/spells/phantasm.lua:76",
    },
    "T_PHASE_PULSE:1": {
        "source_status": "correlated",
        "call_fn": "combatTalentScale",
        "call_args": ["T_PHASE_PULSE", 2, 10],
        "call_args_stable": True,
        "transform": ["floor", "offset:2"],
        "fragment": "2 + {{cts|2|10}}",
        "template": "cts",
        "args": ["2", "10"],
        "rounding": "floor",
        "source": (
            "game/modules/tome/data/talents/chronomancy/"
            "spacetime-weaving.lua:259"
        ),
    },
    "T_PREMONITION:0": {
        "source_status": "correlated",
        "call_fn": "combatTalentSpellDamage",
        "call_args": ["T_PREMONITION", 2, 25],
        "call_args_stable": True,
        "transform": ["offset:10"],
        "fragment": "10 + {{ctspd|2|25}}",
        "template": "ctspd",
        "args": ["2", "25"],
        "source": "game/modules/tome/data/talents/spells/divination.lua:126",
    },
    "T_REPROACH:2": {
        "source_status": "correlated",
        "call_fn": "combatTalentLimit",
        "call_args": ["T_REPROACH", 0.95, 0.7, 0.85],
        "call_args_stable": True,
        "transform": ["mul100", "subfrom:100"],
        "fragment": "100 - {{ctl|95|70|85}}",
        "template": "ctl",
        "args": ["95", "70", "85"],
        "source": "game/modules/tome/data/talents/cursed/punishments.lua:63",
    },
    "T_RESONANT_FOCUS:0": {
        "source_status": "correlated",
        "call_fn": "combatTalentScale",
        "call_args": ["T_RESONANT_FOCUS", 10, 40],
        "call_args_stable": True,
        "transform": ["offset:60"],
        "fragment": "60 + {{cts|10|40}}",
        "template": "cts",
        "args": ["10", "40"],
        "source": (
            "game/modules/tome/data/talents/psionic/"
            "finer-energy-manipulations.lua:177"
        ),
    },
    "T_SAWWHEELS:0": {
        "source_status": "correlated",
        "call_fn": "combatTalentSteamDamage",
        "call_args": ["T_SAWWHEELS", 50, 320],
        "call_args_stable": True,
        "transform": ["offset:100"],
        "fragment": "100 + {{ctstmd|50|320}}",
        "template": "ctstmd",
        "args": ["50", "320"],
        "source": (
            "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
            "battlefield-management.lua:61"
        ),
    },
    "T_SET_UP:2": {
        "source_status": "correlated",
        "call_fn": "combatTalentStatDamage",
        "call_args": ["T_SET_UP", "cun", 1, 25],
        "call_args_stable": True,
        "transform": ["offset:5"],
        "fragment": "5 + {{ctstd|Cun|1|25}}",
        "template": "ctstd",
        "args": ["Cun", "1", "25"],
        "source": "game/modules/tome/data/talents/cunning/tactical.lua:128",
    },
    "T_SKATE:1": {
        "source_status": "correlated",
        "call_fn": "combatTalentLimit",
        "call_args": ["T_SKATE", 1, 0.55, 0.85],
        "call_args_stable": True,
        "transform": ["mul100", "subfrom:100"],
        "fragment": "100 - {{ctl|100|55|85}}",
        "template": "ctl",
        "args": ["100", "55", "85"],
        "source": (
            "game/modules/tome/data/talents/psionic/"
            "augmented-mobility.lua:32"
        ),
    },
    "T_SKIRMISHER:0": {
        "source_status": "correlated",
        "call_fn": "combatTalentStatDamage",
        "call_args": ["T_SKIRMISHER", "con", 3, 10],
        "call_args_stable": True,
        "transform": ["offset:5"],
        "fragment": "5 + {{ctstd|Con|3|10}}",
        "template": "ctstd",
        "args": ["Con", "3", "10"],
        "source": "game/modules/tome/data/talents/misc/races.lua:779",
    },
    "T_SLIME_SPIT:2": {
        "source_status": "correlated",
        "call_fn": "combatTalentLimit",
        "call_args": ["T_SLIME_SPIT", 100, 45, 70],
        "call_args_stable": True,
        "transform": ["subfrom:100"],
        "fragment": "100 - {{ctl|100|45|70}}",
        "template": "ctl",
        "args": ["100", "45", "70"],
        "source": "game/modules/tome/data/talents/gifts/slime.lua:46",
    },
    "T_STEADY_SHOT:1": {
        "source_status": "correlated",
        "call_fn": "combatTalentScale",
        "call_args": ["T_STEADY_SHOT", 2, 10],
        "call_args_stable": True,
        "transform": ["floor", "offset:20"],
        "fragment": "20 + {{cts|2|10}}",
        "template": "cts",
        "args": ["2", "10"],
        "rounding": "floor",
        "source": "game/modules/tome/data/talents/techniques/archery.lua:155",
    },
    "T_THICK_FUR:0": {
        "source_status": "correlated",
        "call_fn": "combatTalentScale",
        "call_args": ["T_THICK_FUR", 3, 20],
        "call_args_stable": True,
        "transform": ["offset:10"],
        "fragment": "10 + {{cts|3|20}}",
        "template": "cts",
        "args": ["3", "20"],
        "source": (
            "game/addons/tome-orcs/tome-orcs/data/talents/misc/races.lua:54"
        ),
    },
    "T_THICK_FUR:1": {
        "source_status": "correlated",
        "call_fn": "combatTalentScale",
        "call_args": ["T_THICK_FUR", 3, 10],
        "call_args_stable": True,
        "transform": ["offset:10"],
        "fragment": "10 + {{cts|3|10}}",
        "template": "cts",
        "args": ["3", "10"],
        "source": (
            "game/addons/tome-orcs/tome-orcs/data/talents/misc/races.lua:55"
        ),
    },
    "T_THROWING_KNIVES:14": {
        "source_status": "correlated",
        "call_fn": "combatTalentScale",
        "call_args": ["T_PRECISE_AIM", 7, 20],
        "call_args_stable": True,
        "transform": ["offset:150"],
        "fragment": "150 + {{cts|7|20}}",
        "template": "cts",
        "args": ["7", "20"],
        "source": (
            "game/modules/tome/data/talents/techniques/"
            "throwing-knives.lua:58"
        ),
    },
    "T_TRICK_SHOT:2": {
        "source_status": "correlated",
        "call_fn": "combatTalentLimit",
        "call_args": ["T_TRICK_SHOT", 1, 0.65, 0.88],
        "call_args_stable": True,
        "transform": ["mul100", "subfrom:100"],
        "fragment": "100 - {{ctl|100|65|88}}",
        "template": "ctl",
        "args": ["100", "65", "88"],
        "source": (
            "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
            "gunslinging.lua:254"
        ),
    },
    "T_TRICK_SHOT:4": {
        "source_status": "correlated",
        "call_fn": "combatTalentLimit",
        "call_args": ["T_TRICK_SHOT", 1, 0.56, 0.85],
        "call_args_stable": True,
        "transform": ["mul100", "subfrom:100"],
        "fragment": "100 - {{ctl|100|56|85}}",
        "template": "ctl",
        "args": ["100", "56", "85"],
        "source": (
            "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
            "gunslinging.lua:249"
        ),
    },
    "T_WARDEN_S_CALL:1": {
        "source_status": "correlated",
        "call_fn": "combatTalentLimit",
        "call_args": ["T_WARDEN_S_CALL", 95, 60, 80],
        "call_args_stable": True,
        "transform": ["subfrom:100"],
        "fragment": "100 - {{ctl|95|60|80}}",
        "template": "ctl",
        "args": ["95", "60", "80"],
        "source": (
            "game/modules/tome/data/talents/chronomancy/"
            "threaded-combat.lua:274"
        ),
    },
    "T_ARROW_THREADING:0": {
        "source_status": "correlated",
        "call_fn": "combatTalentLimit",
        "call_args": ["T_ARROW_THREADING", 12, 0, 6],
        "call_args_stable": True,
        "transform": ["offset:1"],
        "fragment": "1 + {{ctl|12|0|6}}",
        "template": "ctl",
        "args": ["12", "0", "6"],
        "source": (
            "game/modules/tome/data/talents/chronomancy/"
            "bow-threading.lua:290"
        ),
    },
    "T_CHARGED_SHIELD:2": {
        "source_status": "correlated",
        "call_fn": "combatTalentMindDamage",
        "call_args": ["T_CHARGED_SHIELD", 40, 50],
        "call_args_stable": True,
        "transform": ["subfrom:100"],
        "fragment": "100 - {{ctmd|40|50}}",
        "template": "ctmd",
        "args": ["40", "50"],
        "source": "game/modules/tome/data/talents/psionic/absorption.lua:35",
    },
    "T_CHARGED_SHIELD:3": {
        "source_status": "correlated",
        "call_fn": "combatTalentScale",
        "call_args": ["T_CHARGED_SHIELD", 0.3, 1],
        "call_args_stable": True,
        "transform": ["offset:2"],
        "fragment": "2 + {{cts|0.3|1}}",
        "template": "cts",
        "args": ["0.3", "1"],
        "source": "game/modules/tome/data/talents/psionic/absorption.lua:31",
    },
    "T_DART_LAUNCHER:1": {
        "source_status": "correlated",
        "call_fn": "combatTalentStatDamage",
        "call_args": ["T_DART_LAUNCHER", "cun", 15, 180],
        "call_args_stable": True,
        "transform": ["offset:15"],
        "fragment": "15 + {{ctstd|Cun|15|180}}",
        "template": "ctstd",
        "args": ["Cun", "15", "180"],
        "source": "game/modules/tome/data/talents/cunning/artifice.lua:621",
    },
    "T_KINETIC_SHIELD:2": {
        "source_status": "correlated",
        "call_fn": "combatTalentMindDamage",
        "call_args": ["T_KINETIC_SHIELD", 40, 50],
        "call_args_stable": True,
        "transform": ["subfrom:100"],
        "fragment": "100 - {{ctmd|40|50}}",
        "template": "ctmd",
        "args": ["40", "50"],
        "source": "game/modules/tome/data/talents/psionic/absorption.lua:35",
    },
    "T_KINETIC_SHIELD:3": {
        "source_status": "correlated",
        "call_fn": "combatTalentScale",
        "call_args": ["T_KINETIC_SHIELD", 0.3, 1],
        "call_args_stable": True,
        "transform": ["offset:2"],
        "fragment": "2 + {{cts|0.3|1}}",
        "template": "cts",
        "args": ["0.3", "1"],
        "source": "game/modules/tome/data/talents/psionic/absorption.lua:31",
    },
    "T_THERMAL_SHIELD:2": {
        "source_status": "correlated",
        "call_fn": "combatTalentMindDamage",
        "call_args": ["T_THERMAL_SHIELD", 40, 50],
        "call_args_stable": True,
        "transform": ["subfrom:100"],
        "fragment": "100 - {{ctmd|40|50}}",
        "template": "ctmd",
        "args": ["40", "50"],
        "source": "game/modules/tome/data/talents/psionic/absorption.lua:35",
    },
    "T_THERMAL_SHIELD:3": {
        "source_status": "correlated",
        "call_fn": "combatTalentScale",
        "call_args": ["T_THERMAL_SHIELD", 0.3, 1],
        "call_args_stable": True,
        "transform": ["offset:2"],
        "fragment": "2 + {{cts|0.3|1}}",
        "template": "cts",
        "args": ["0.3", "1"],
        "source": "game/modules/tome/data/talents/psionic/absorption.lua:31",
    },
    "T_MEDITATION:0": {
        "source_status": "sampled",
        "reason_code": "no_transform_fit",
        "fragment": "0.1 * {{ctmd|20|120}} + 2",
        "template": "ctmd",
        "args": ["20", "120"],
        "source": "game/modules/tome/data/talents/gifts/call.lua:36",
    },
    "T_MEDITATION:1": {
        "source_status": "correlated",
        "call_fn": "combatTalentMindDamage",
        "call_args": ["T_MEDITATION", 10, 40],
        "call_args_stable": True,
        "transform": ["offset:5"],
        "fragment": "5 + {{ctmd|10|40}}",
        "template": "ctmd",
        "args": ["10", "40"],
        "source": "game/modules/tome/data/talents/gifts/call.lua:79",
    },
    # Quick50 follow-up (2026-12-26): ``getDam`` is
    # ``5 + combatTalentSpellDamage(t, 10, 250) / 10`` (deeprock.lua:70), which
    # is displayed as ``0.1 * {{ctspd|10|250}} + 5`` before the sentence percent.
    "T_VOLCANIC_ROCK:10": {
        "source_status": "sampled",
        "reason_code": "no_transform_fit",
        "fragment": "0.1 * {{ctspd|10|250}} + 5",
        "template": "ctspd",
        "args": ["10", "250"],
        "source": "game/modules/tome/data/talents/spells/deeprock.lua:70",
    },
}


def _parenthesis_args_equal(actual: Any, expected: Any) -> bool:
    if expected is None:
        return actual is None
    if not isinstance(actual, (list, tuple)) or not isinstance(
        expected, (list, tuple)
    ):
        return False
    return list(actual) == list(expected)


def _apply_reviewed_parentheses(
    slot_id: str, slot: Mapping[str, Any], result: Mapping[str, Any]
) -> Mapping[str, Any]:
    """Wrap one reviewed rendered fragment in parentheses, or fail closed."""
    review = SOURCE_REVIEWED_LOOSE_PARENTHESES.get(slot_id)
    if review is None or not isinstance(result, Mapping):
        return result
    if slot.get("kind") != "numeric" or result.get("status") != "ok":
        return result
    source_status = review.get("source_status")
    if slot.get("status") != source_status:
        return result
    if source_status == "correlated":
        if slot.get("reason_code") or slot.get("reason_detail"):
            return result
        call = slot.get("call") or {}
        if (
            call.get("fn") != review.get("call_fn")
            or call.get("kind") != "primitive"
        ):
            return result
        if "call_args" in review and not _notation_args_equal(
            slot.get("call_args"), review["call_args"]
        ):
            return result
        if "call_args_stable" in review and (
            slot.get("call_args_stable") is not review["call_args_stable"]
        ):
            return result
        if "call_args_unstable" in review:
            unstable = slot.get("call_args_unstable")
            if not isinstance(unstable, list) or unstable != list(
                review["call_args_unstable"]
            ):
                return result
        try:
            chain = _transform_chain(slot)
        except (TypeError, ValueError):
            return result
        if chain != list(review.get("transform") or ()):
            return result
    else:
        if (
            slot.get("call") is not None
            or slot.get("call_args") is not None
            or slot.get("transform") not in (None, [], ())
        ):
            return result
        reason = slot.get("reason_code") or slot.get("reason_detail")
        if reason != review.get("reason_code"):
            return result
    if result.get("fragment") != review.get("fragment"):
        return result
    if result.get("template") != review.get("template"):
        return result
    if not _parenthesis_args_equal(result.get("args"), review.get("args")):
        return result
    if result.get("rounding") != review.get("rounding"):
        return result
    wrapped = dict(result)
    wrapped["fragment"] = f"({result['fragment']})"
    return wrapped


# F2d variable text (2026-12-13), extended by F3 and F4 (2026-12-14).  The
# equipment/state slots below cannot be expressed as a fixed formula: the
# displayed value changes with the worn inscription, active Molten Points,
# material levels, the active stance, the loaded alchemist gem, the accumulated
# solipsism threshold, the equipped shield, or the best available digger.  User
# decision 2026-12-13: emit descriptive plain text per slot and keep the exact
# dependency plus ``path:line`` in the preserved note, outside ``desc=``; no new
# wiki template.  As with the other reviewed maps, a row applies only while the
# slot's current reason matches ``from_reason`` and never overrides a correlated
# or already-resolved slot.
SOURCE_REVIEWED_VARIABLE: dict[str, dict[str, Any]] = {
    "T_LIFE_SUPPORT:0": {
        "from_reason": "equipment_state",
        "variable": {
            "text": "inscription-dependent",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                "other.lua:115-117"
            ),
        },
        "notes": [
            {
                "text": (
                    "Efficiency comes from the equipped inscription's power "
                    "plus inc_stat "
                    "(game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                    "other.lua:115-117)."
                ),
                "kind": "equipment_state",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                    "other.lua:115-117"
                ),
            }
        ],
    },
    "T_LIFE_SUPPORT:1": {
        "from_reason": "equipment_state",
        "variable": {
            "text": "inscription-dependent",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                "other.lua:115-117"
            ),
        },
        "notes": [
            {
                "text": (
                    "Cooldown modifier comes from the equipped inscription "
                    "(game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                    "other.lua:115-117)."
                ),
                "kind": "equipment_state",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                    "other.lua:115-117"
                ),
            }
        ],
    },
    "T_MOLTEN_METAL:1": {
        "from_reason": ("conditional_value", "state_dependent"),
        "variable": {
            "text": "stack-dependent",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                "furnace.lua:62,69-72,97"
            ),
        },
        "notes": [
            {
                "text": (
                    "The current reduction efficiency depends on active "
                    "Molten Points (up to 10), which are removed on rest or "
                    "run; the displayed value is state-dependent, not a fixed "
                    "formula "
                    "(game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                    "furnace.lua:62,69-72,97)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                    "furnace.lua:62,69-72,97"
                ),
            }
        ],
    },
    "T_PSYCHOMETRY:2": {
        "from_reason": "equipment_state",
        "variable": {
            "text": "the total material level of worn objects",
            "source": (
                "game/modules/tome/data/talents/psionic/mentalism.lua:30-41"
            ),
        },
        "notes": [
            {
                "text": (
                    "The current bonus sums the material level of qualifying "
                    "worn objects "
                    "(game/modules/tome/data/talents/psionic/mentalism.lua:30-41)."
                ),
                "kind": "equipment_state",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/psionic/mentalism.lua:30-41"
                ),
            }
        ],
    },
    "T_PUSH_KICK:0": {
        "from_reason": "state_dependent",
        "variable": {
            "text": "stance-dependent",
            "source": (
                "game/modules/tome/data/talents/techniques/"
                "unarmed-discipline.lua:39; "
                "game/modules/tome/data/talents/techniques/techniques.lua:272-279"
            ),
        },
        "notes": [
            {
                "text": (
                    "Damage adds getStrikingStyle(), which changes while "
                    "Striking Stance is active "
                    "(game/modules/tome/data/talents/techniques/"
                    "unarmed-discipline.lua:39; "
                    "game/modules/tome/data/talents/techniques/"
                    "techniques.lua:272-279)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/techniques/"
                    "unarmed-discipline.lua:39; "
                    "game/modules/tome/data/talents/techniques/"
                    "techniques.lua:272-279"
                ),
            }
        ],
    },
    "T_SHOCKWAVE_BOMB:0": {
        "from_reason": "equipment_state",
        "variable": {
            "text": "gem-dependent",
            "source": (
                "game/modules/tome/data/talents/spells/explosives.lua:291-293"
            ),
        },
        "notes": [
            {
                "text": (
                    "Damage is 1 only without an alchemist gem; with ammo it "
                    "uses the gem power and Spellpower "
                    "(game/modules/tome/data/talents/spells/"
                    "explosives.lua:291-293)."
                ),
                "kind": "equipment_state",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/spells/"
                    "explosives.lua:291-293"
                ),
            }
        ],
    },
    "T_THROW_BOMB:0": {
        "from_reason": "equipment_state",
        "variable": {
            "text": "a gem-dependent amount of",
            "source": (
                "game/modules/tome/data/talents/spells/explosives.lua:140-143"
            ),
        },
        "notes": [
            {
                "text": (
                    "Damage is 1 only without an alchemist gem; with ammo it "
                    "uses the gem power and Spellpower "
                    "(game/modules/tome/data/talents/spells/"
                    "explosives.lua:140-143)."
                ),
                "kind": "equipment_state",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/spells/"
                    "explosives.lua:140-143"
                ),
            }
        ],
    },
    # F4 tail (2026-12-14).  These three rows stay reason-only in
    # ``SOURCE_PROVEN_STATIC`` so the variable guard can translate their
    # ``assumed_static`` discovery reason into the precise state/equipment reason
    # here.  They carry descriptive text only; no formula and no literal.
    "T_BALANCE:2": {
        "from_reason": "state_dependent",
        "variable": {
            "text": "the accumulated solipsism threshold",
            "source": (
                "game/modules/tome/data/talents/psionic/solipsism.lua:44,78,101"
            ),
        },
        "notes": [
            {
                "text": (
                    "The threshold accumulates from learning Solipsism/Balance "
                    "and is not a fixed talent-local constant "
                    "(game/modules/tome/data/talents/psionic/"
                    "solipsism.lua:44,78,101)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/psionic/"
                    "solipsism.lua:44,78,101"
                ),
            }
        ],
    },
    "T_BLOCK:0": {
        "from_reason": "equipment_state",
        "variable": {
            "text": "a shield-dependent amount",
            "source": "game/modules/tome/data/talents/misc/objects.lua:276",
        },
        "notes": [
            {
                "text": (
                    "The block value is combatShieldBlock() from the equipped "
                    "shield (game/modules/tome/data/talents/misc/objects.lua:276)."
                ),
                "kind": "equipment_state",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/misc/objects.lua:276"
                ),
            }
        ],
    },
    "T_DIG_OBJECT:0": {
        "from_reason": "equipment_state",
        "variable": {
            "text": "a number of turns set by the best available digger",
            "source": (
                "game/modules/tome/data/talents/misc/objects.lua:496-500,539"
            ),
        },
        "notes": [
            {
                "text": (
                    "The duration comes from the best digger in your inventory, "
                    "with a fallback of 100 "
                    "(game/modules/tome/data/talents/misc/objects.lua:496-500,539)."
                ),
                "kind": "equipment_state",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/misc/objects.lua:496-500,539"
                ),
            }
        ],
    },
    # F3 hard tail (2026-12-13).  The inner ``combatScale`` x is deterministic,
    # but the displayed value is the stubbed ``rng.avg`` result, so only
    # descriptive text and the preserved note are emitted; no formula and no
    # distribution claim.
    "T_ANOMALY_DISPLACEMENT_SHIELD:0": {
        "from_reason": "stubbed_randomness",
        "variable": {
            "text": "a randomized value",
            "source": (
                "game/modules/tome/data/talents/chronomancy/"
                "anomalies.lua:28-31,272"
            ),
        },
        "notes": [
            {
                "text": (
                    "The value is drawn from stubbed randomness; "
                    "getAnomalyDamage wraps the deterministic combatScale "
                    "result in rng.avg(dam / 3, dam, 3), so it is not a fixed "
                    "formula "
                    "(game/modules/tome/data/talents/chronomancy/"
                    "anomalies.lua:28-31,272)."
                ),
                "kind": "stubbed_randomness",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/chronomancy/"
                    "anomalies.lua:28-31,272"
                ),
            }
        ],
    },
    "T_ANOMALY_FLAWED_DESIGN:1": {
        "from_reason": "stubbed_randomness",
        "variable": {
            "text": "a randomized value",
            "source": (
                "game/modules/tome/data/talents/chronomancy/"
                "anomalies.lua:39-42,1356"
            ),
        },
        "notes": [
            {
                "text": (
                    "The value is drawn from stubbed randomness; "
                    "getAnomalyEffectPower wraps the deterministic combatScale "
                    "result in ceil(rng.avg(dam / 2, dam, 3)), so it is not a "
                    "fixed formula "
                    "(game/modules/tome/data/talents/chronomancy/"
                    "anomalies.lua:39-42,1356)."
                ),
                "kind": "stubbed_randomness",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/chronomancy/"
                    "anomalies.lua:39-42,1356"
                ),
            }
        ],
    },
    # Cohort v2 variable-text tail (P6-5, 2026-12-15).  These six slots stay
    # reason-guarded; their discovery ``assumed_static`` reason is translated
    # through ``SOURCE_PROVEN_STATIC`` to ``state_dependent`` above.
    "T_BARRIER:0": {
        "from_reason": "state_dependent",
        "variable": {
            "text": "a shield-duration-dependent number of",
            "source": (
                "game/modules/tome/data/talents/celestial/light.lua:105,111-116; "
                "game/modules/tome/class/Actor.lua:8423-8425"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed duration is getShieldDuration(getDuration()), "
                    "i.e. 10 plus the actor's shield_dur attribute "
                    "(game/modules/tome/data/talents/celestial/"
                    "light.lua:105,111-116; "
                    "game/modules/tome/class/Actor.lua:8423-8425)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/celestial/"
                    "light.lua:105,111-116; "
                    "game/modules/tome/class/Actor.lua:8423-8425"
                ),
            }
        ],
    },
    "T_BONE_ARMOUR:1": {
        "from_reason": "state_dependent",
        "variable": {
            "text": "a shield-duration-dependent number of",
            "source": (
                "game/modules/tome/data/talents/undeads/"
                "skeleton.lua:47-49,54-57; "
                "game/modules/tome/class/Actor.lua:8423-8425"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed duration is getShieldDuration(getDuration()), "
                    "i.e. 10 plus the actor's shield_dur attribute "
                    "(game/modules/tome/data/talents/undeads/"
                    "skeleton.lua:47-49,54-57; "
                    "game/modules/tome/class/Actor.lua:8423-8425)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/undeads/"
                    "skeleton.lua:47-49,54-57; "
                    "game/modules/tome/class/Actor.lua:8423-8425"
                ),
            }
        ],
    },
    "T_FORCEFIELD:1": {
        "from_reason": "state_dependent",
        "variable": {
            "text": "active-state-dependent",
            "source": (
                "game/modules/tome/data/talents/psionic/"
                "absorption.lua:352-354,387-391"
            ),
        },
        "notes": [
            {
                "text": (
                    "The drain is max_psi * forcefield_timer / 20 while the "
                    "sustain is active and 0.0 when inactive "
                    "(game/modules/tome/data/talents/psionic/"
                    "absorption.lua:352-354,387-391)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/psionic/"
                    "absorption.lua:352-354,387-391"
                ),
            }
        ],
    },
    "T_FURNACE_VENT:1": {
        "from_reason": "state_dependent",
        "variable": {
            "text": "stack-dependent",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                "furnace.lua:120,137-145"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed damage is the 10-Molten-Point damage times "
                    "active Molten Point stacks / 10, or 0 without the effect "
                    "(game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                    "furnace.lua:120,137-145)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                    "furnace.lua:120,137-145"
                ),
            }
        ],
    },
    "T_SHED_SKIN:0": {
        "from_reason": "state_dependent",
        "variable": {
            "text": "a shield-duration-dependent number of",
            "source": (
                "game/addons/tome-cults/tome-cults/data/talents/demented/"
                "horrific-body.lua:32,50-53; "
                "game/modules/tome/class/Actor.lua:8423-8425"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed duration is getShieldDuration(getDuration()), "
                    "i.e. 7 plus the actor's shield_dur attribute "
                    "(game/addons/tome-cults/tome-cults/data/talents/demented/"
                    "horrific-body.lua:32,50-53; "
                    "game/modules/tome/class/Actor.lua:8423-8425)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/addons/tome-cults/tome-cults/data/talents/demented/"
                    "horrific-body.lua:32,50-53; "
                    "game/modules/tome/class/Actor.lua:8423-8425"
                ),
            }
        ],
    },
    "T_AGILE_GUNNER:2": {
        "from_reason": "state_dependent",
        "variable": {
            "text": "sustain-and-foe-dependent",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                "elusiveness.lua:65-83,93-99"
            ),
        },
        "notes": [
            {
                "text": (
                    "The current bonus is min(visible foes in radius, getMax) "
                    "* 20 while the sustain is active and 0 when inactive; "
                    "getMax is floor(combatTalentScale(t, 3, 8)) "
                    "(game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                    "elusiveness.lua:65-83,93-99)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                    "elusiveness.lua:65-83,93-99"
                ),
            }
        ],
    },
    # Cohort v3 variable-text rows (P7-5, 2026-12-16).  Each row is exact-id
    # and reason-guarded; the state/equipment dependency stays in the note,
    # outside ``desc=``.
    "T_BREATH_CONTROL:2": {
        "from_reason": "state_dependent",
        "variable": {
            "text": "combo-point-dependent",
            "source": (
                "game/modules/tome/data/talents/techniques/"
                "unarmed-discipline.lua:138,140,150-154"
            ),
        },
        "notes": [
            {
                "text": (
                    "The current block value is getBlock(t) * getCombo(), where "
                    "getBlock uses combatTalentPhysicalDamage(t, 30, 200) and "
                    "getCombo reads active combo points; the baseline 0 has no "
                    "combo "
                    "(game/modules/tome/data/talents/techniques/"
                    "unarmed-discipline.lua:138,140,150-154)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/techniques/"
                    "unarmed-discipline.lua:138,140,150-154"
                ),
            }
        ],
    },
    "T_CAUSTIC_GOLEM:2": {
        "from_reason": "state_dependent",
        "variable": {
            "text": "a golem-dependent amount of",
            "source": (
                "game/modules/tome/data/talents/spells/"
                "acid-alchemy.lua:58,65-72"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed damage is self.alchemy_golem and "
                    "self.alchemy_golem:damDesc(engine.DamageType.ACID, "
                    "t.getDamage(self, t)) or 0, with getDamage = "
                    "combatTalentSpellDamage(t, 5, 120); it requires an "
                    "existing alchemy golem, and baseline 0 has no golem "
                    "(game/modules/tome/data/talents/spells/"
                    "acid-alchemy.lua:58,65-72)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/spells/"
                    "acid-alchemy.lua:58,65-72"
                ),
            }
        ],
    },
    "T_GESTURE_OF_POWER:2": {
        "from_reason": "state_dependent",
        "variable": {
            "text": "character-dependent",
            "source": (
                "game/modules/tome/data/talents/cursed/"
                "gestures.lua:248-252; "
                "game/modules/tome/class/interface/Combat.lua:1894-1903"
            ),
        },
        "notes": [
            {
                "text": (
                    "The current chance is self:combatMindCrit(), bounded to "
                    "0-100 from combat_mindcrit, combat_generic_crit, Cunning, "
                    "Luck, and Gesture of Power's getMindCritChange when "
                    "known; baseline 10 is one discovery character, not a "
                    "constant "
                    "(game/modules/tome/data/talents/cursed/"
                    "gestures.lua:248-252; "
                    "game/modules/tome/class/interface/Combat.lua:1894-1903)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/cursed/"
                    "gestures.lua:248-252; "
                    "game/modules/tome/class/interface/Combat.lua:1894-1903"
                ),
            }
        ],
    },
    "T_HASTE_OF_THE_DOOMED:0": {
        "from_reason": "state_dependent",
        "variable": {
            "text": "a fixedart-dependent number of",
            "source": (
                "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/"
                "talents/misc/races.lua:40,89-95"
            ),
        },
        "notes": [
            {
                "text": (
                    "The range is self:attr(\"control_haste_doom\") and 5 or "
                    "4; the source comment says a fixedart sets "
                    "control_haste_doom, but the attr-setting fixedart was not "
                    "located in shipped source, so baseline 4 is not a "
                    "constant "
                    "(game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/"
                    "talents/misc/races.lua:40,89-95)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/"
                    "talents/misc/races.lua:40,89-95"
                ),
            }
        ],
    },
    "T_ICE_ARMOUR:2": {
        "from_reason": "state_dependent",
        "variable": {
            "text": "a golem-dependent amount of",
            "source": (
                "game/modules/tome/data/talents/spells/"
                "frost-alchemy.lua:58,65-72"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed damage is self.alchemy_golem and "
                    "self.alchemy_golem:damDesc(engine.DamageType.COLD, "
                    "t.getDamage(self, t)) or 0, with getDamage = "
                    "combatTalentSpellDamage(t, 5, 70); it requires an "
                    "existing alchemy golem, and baseline 0 has no golem "
                    "(game/modules/tome/data/talents/spells/"
                    "frost-alchemy.lua:58,65-72)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/spells/"
                    "frost-alchemy.lua:58,65-72"
                ),
            }
        ],
    },
    "T_LEAVES_TIDE:2": {
        "from_reason": "equipment_state",
        "variable": {
            "text": "depends on your psiblades",
            "source": (
                "game/modules/tome/data/talents/gifts/"
                "mindstar-mastery.lua:20-26,142-149"
            ),
        },
        "notes": [
            {
                "text": (
                    "The multiplier is get_mindstar_power_mult(self, 40): 1 "
                    "without two active psiblades, otherwise 1 + "
                    "(main.combat.dam + off.combat.dam) * 0.8 / 40; baseline "
                    "1.00 has no active psiblades "
                    "(game/modules/tome/data/talents/gifts/"
                    "mindstar-mastery.lua:20-26,142-149)."
                ),
                "kind": "equipment_state",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/gifts/"
                    "mindstar-mastery.lua:20-26,142-149"
                ),
            }
        ],
    },
    "T_NATURE_S_EQUILIBRIUM:2": {
        "from_reason": "equipment_state",
        "variable": {
            "text": "depends on your psiblades",
            "source": (
                "game/modules/tome/data/talents/gifts/"
                "mindstar-mastery.lua:20-26,199-203"
            ),
        },
        "notes": [
            {
                "text": (
                    "The multiplier is get_mindstar_power_mult(self, 40): 1 "
                    "without two active psiblades, otherwise 1 + "
                    "(main.combat.dam + off.combat.dam) * 0.8 / 40; the %2.f "
                    "format suppresses the fraction and pads width, and "
                    "baseline 1 has no active psiblades "
                    "(game/modules/tome/data/talents/gifts/"
                    "mindstar-mastery.lua:20-26,199-203)."
                ),
                "kind": "equipment_state",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/gifts/"
                    "mindstar-mastery.lua:20-26,199-203"
                ),
            }
        ],
    },
    "T_NULLMAIL:2": {
        "from_reason": "state_dependent",
        "variable": {
            "text": "a shield-duration-dependent number of",
            "source": (
                "game/addons/tome-cults/tome-cults/data/talents/demented/"
                "void.lua:153,172-178; "
                "game/modules/tome/class/Actor.lua:8423-8425"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed duration is getShieldDuration(4), i.e. 4 "
                    "plus the actor's shield_dur attribute via "
                    "Actor:getShieldDuration "
                    "(game/addons/tome-cults/tome-cults/data/talents/demented/"
                    "void.lua:153,172-178; "
                    "game/modules/tome/class/Actor.lua:8423-8425)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/addons/tome-cults/tome-cults/data/talents/demented/"
                    "void.lua:153,172-178; "
                    "game/modules/tome/class/Actor.lua:8423-8425"
                ),
            }
        ],
    },
    "T_OSMOSIS_SHIELD:1": {
        "from_reason": "equipment_state",
        "variable": {
            "text": "a shield-block-dependent value",
            "source": (
                "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/talents/"
                "corruptions/doom-shield.lua:36-40,78-85; "
                "game/modules/tome/class/interface/Combat.lua:2575-2600"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed absorb is getAbsorb = 5 + "
                    "combatShieldBlock() * combatTalentLimit(t, 50, 15, 40) / "
                    "100; it returns 0 only when combatShieldBlock() is nil "
                    "(no equipped shield/combat block), while a numeric block "
                    "value of 0 is truthy in Lua and gives 5 + 0 = 5, so "
                    "baseline 5 has block 0 with an equipped shield/combat "
                    "block; there is no explicit floor "
                    "(game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/"
                    "talents/corruptions/doom-shield.lua:36-40,78-85; "
                    "game/modules/tome/class/interface/Combat.lua:2575-2600)."
                ),
                "kind": "equipment_state",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/"
                    "talents/corruptions/doom-shield.lua:36-40,78-85; "
                    "game/modules/tome/class/interface/Combat.lua:2575-2600"
                ),
            }
        ],
    },
    "T_POSSESS:1": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "variable": {
            "text": "spellpower-dependent",
            "source": (
                "game/addons/tome-possessors/data/talents/psionic/"
                "possession.lua:167-168,217-233; "
                "game/modules/tome/class/interface/Combat.lua:"
                "1467-1471,1544-1565,1822-1827"
            ),
        },
        "notes": [
            {
                "text": (
                    "The per-turn damage is damDesc(MIND, "
                    "combatTalentSpellDamage(t, 25, 400) / "
                    "ceil(combatTalentScale(t, 5, 10))); combatTalentSpellDamage "
                    "uses Spellpower, talent level, and rescaleDamage(dam) = "
                    "dam ^ 1.04, so baseline 28.12 is one character "
                    "(game/addons/tome-possessors/data/talents/psionic/"
                    "possession.lua:167-168,217-233; "
                    "game/modules/tome/class/interface/Combat.lua:"
                    "1467-1471,1544-1565,1822-1827)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/addons/tome-possessors/data/talents/psionic/"
                    "possession.lua:167-168,217-233; "
                    "game/modules/tome/class/interface/Combat.lua:"
                    "1467-1471,1544-1565,1822-1827"
                ),
            }
        ],
    },
    "T_POWER_IS_MONEY:2": {
        "from_reason": "state_dependent",
        "variable": {
            "text": "a gold-dependent amount",
            "source": (
                "game/modules/tome/data/talents/misc/races.lua:515-525"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed current saves are util.bound(self.money / "
                    "t.getGold(self, t), 0, t.getMaxSaves(self, t)), with "
                    "getGold = combatTalentLimit(t, 40, 85, 60, false, 1.0); "
                    "it depends on carried gold, baseline 0 has zero gold, and "
                    "there is no explicit floor before %d "
                    "(game/modules/tome/data/talents/misc/races.lua:515-525)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/misc/races.lua:515-525"
                ),
            }
        ],
    },
    "T_SKULLCRACKER:0": {
        "from_reason": ("unsupported", "no wiki template for rescaleDamage"),
        "variable": {
            "text": "a headgear-dependent amount of",
            "source": (
                "game/modules/tome/data/talents/techniques/"
                "thuggery.lua:35-48,71-78; "
                "game/modules/tome/class/interface/Combat.lua:1467-1471"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed damage is damDesc(PHYSICAL, "
                    "rescaleDamage(str / 1.5 * power * talented_mod)): "
                    "headgear adds 15 + getPriceFlags() * 0.3 * "
                    "sqrt(getPowerRank() + 1) * (metallic and 1 or 0.5) * "
                    "(skullcracker_mult or 1), power = "
                    "(sqrt(max(combat_dam + add, 1) / 10) - 1) * 0.8 + 1, "
                    "talented_mod = sqrt((talent_level + (head material_level "
                    "or 1)) / 10) + 1, and rescaleDamage(dam) = dam ^ 1.04; it "
                    "depends on headgear quality, Strength, and physical "
                    "damage bonuses "
                    "(game/modules/tome/data/talents/techniques/"
                    "thuggery.lua:35-48,71-78; "
                    "game/modules/tome/class/interface/Combat.lua:1467-1471)."
                ),
                "kind": "equipment_state",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/techniques/"
                    "thuggery.lua:35-48,71-78; "
                    "game/modules/tome/class/interface/Combat.lua:1467-1471"
                ),
            }
        ],
    },
    # Cohort v4 variable-text rows (P8-5, 2026-12-17).  Each row is exact-id
    # and reason-guarded; the state/equipment dependency stays in the note,
    # outside ``desc=``.
    "T_DEFLECTION:3": {
        "from_reason": "state_dependent",
        "variable": {
            "text": "character-dependent",
            "source": (
                "game/modules/tome/data/talents/cursed/"
                "force-of-will.lua:226-234"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed current critical damage is "
                    "self.combat_critical_power or 0, which includes this "
                    "talent's passive combat_critical_power bonus from "
                    "t.critpower(self, t) and depends on character stats and "
                    "gear; baseline 0 is one discovery character, not a "
                    "constant "
                    "(game/modules/tome/data/talents/cursed/"
                    "force-of-will.lua:226-234)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/cursed/"
                    "force-of-will.lua:226-234"
                ),
            }
        ],
    },
    "T_DRAKE-INFUSED_BLOOD:5": {
        "from_reason": "state_dependent",
        "variable": {
            "text": "kill-count-dependent",
            "source": (
                "game/addons/tome-cults/tome-cults/data/talents/misc/"
                "races.lua:238-245,273-275,296"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed count is self.krog_kills or 0, incremented "
                    "on qualifying kills in callbackOnKill and reset to 0 when "
                    "changing drake aspect; baseline 0 has no kills "
                    "(game/addons/tome-cults/tome-cults/data/talents/misc/"
                    "races.lua:238-245,273-275,296)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/addons/tome-cults/tome-cults/data/talents/misc/"
                    "races.lua:238-245,273-275,296"
                ),
            }
        ],
    },
    "T_DUAL_WEAPON_DEFENSE:3": {
        "from_reason": "equipment_state",
        "variable": {
            "text": "equipment-dependent",
            "source": (
                "game/modules/tome/data/talents/techniques/"
                "dualweapon.lua:59-66,88; "
                "game/modules/tome/class/interface/Combat.lua:1844-1868,"
                "2626-2641"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed parry damage is getDamageChange(self, t) = "
                    "combatScale(dam, 5, 10, 50, 250), where dam = "
                    "combatDamage(weapon.combat) * "
                    "getOffHandMult(weapon.combat) for the equipped offhand "
                    "weapon and returns 0 without a suitable dual-wield "
                    "weapon; it depends on equipped offhand weapon damage and "
                    "offhand multipliers, and baseline 0 has no suitable "
                    "offhand "
                    "(game/modules/tome/data/talents/techniques/"
                    "dualweapon.lua:59-66,88; "
                    "game/modules/tome/class/interface/Combat.lua:1844-1868,"
                    "2626-2641)."
                ),
                "kind": "equipment_state",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/techniques/"
                    "dualweapon.lua:59-66,88; "
                    "game/modules/tome/class/interface/Combat.lua:1844-1868,"
                    "2626-2641"
                ),
            }
        ],
    },
    "T_GESTURE_OF_GUARDING:0": {
        "from_reason": ("no_transform_fit", "expression_unverified"),
        "variable": {
            "text": "hand-damage-dependent",
            "source": (
                "game/modules/tome/data/talents/cursed/"
                "gestures.lua:20-40,262-267,301-306; "
                "game/modules/tome/class/interface/Combat.lua:1687"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed deflect amount is "
                    "trunc(getGuardPercent(t) * best free-hand combatDamage / "
                    "100), where getGuardPercent = "
                    "combatTalentLimit(t,80,25,45) and the best free-hand "
                    "combatDamage is the maximum combatDamage of the free or "
                    "mindstar main/offhand hands "
                    "(game/modules/tome/class/interface/Combat.lua:1687); it "
                    "depends on the character's free-hand melee damage, and "
                    "baseline 5 is one discovery character "
                    "(game/modules/tome/data/talents/cursed/"
                    "gestures.lua:20-40,262-267,301-306; "
                    "game/modules/tome/class/interface/Combat.lua:1687)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/cursed/"
                    "gestures.lua:20-40,262-267,301-306; "
                    "game/modules/tome/class/interface/Combat.lua:1687"
                ),
            }
        ],
    },
    "T_ELDRITCH_INFUSION:3": {
        "from_reason": "equipment_state",
        "variable": {
            "text": "shield-tier-dependent",
            "source": (
                "game/modules/tome/data/talents/spells/"
                "eldritch-shield.lua:77-85,110-111,121,124"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed current bonus is getPowerBonus(self, t) = "
                    "combatTalentScale(t, 5, 10) * (main shield material_level "
                    "+ 0.5 * offhand material_level), 0 with no equipped "
                    "shields; it depends on the equipped shield material "
                    "levels and baseline 0 has no shields "
                    "(game/modules/tome/data/talents/spells/"
                    "eldritch-shield.lua:77-85,110-111,121,124)."
                ),
                "kind": "equipment_state",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/spells/"
                    "eldritch-shield.lua:77-85,110-111,121,124"
                ),
            }
        ],
    },
    "T_ELDRITCH_STONE:0": {
        "from_reason": "state_dependent",
        "variable": {
            "text": "a shield-duration-dependent number of",
            "source": (
                "game/modules/tome/data/talents/gifts/"
                "earthen-power.lua:107,119,122,127; "
                "game/modules/tome/class/Actor.lua:8423-8425"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed duration is getShieldDuration(7) = 7 + "
                    "shield_dur, i.e. 7 plus the actor's shield_dur attribute "
                    "via Actor:getShieldDuration "
                    "(game/modules/tome/data/talents/gifts/"
                    "earthen-power.lua:107,119,122,127; "
                    "game/modules/tome/class/Actor.lua:8423-8425)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/gifts/"
                    "earthen-power.lua:107,119,122,127; "
                    "game/modules/tome/class/Actor.lua:8423-8425"
                ),
            }
        ],
    },
    "T_BLACK_HOLE:5": {
        "from_reason": "state_dependent",
        "variable": {
            "text": "entropy-dependent",
            "source": (
                "game/addons/tome-cults/tome-cults/data/talents/demented/"
                "entropy.lua:217,219-233"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed current entropy is 0 unless Entropic "
                    "Wasting (EFF_ENTROPIC_WASTING) is active, in which case "
                    "it is (eff.power * eff.dur) * combatTalentScale(t, 5, "
                    "15) / 100; it depends on the active effect's power and "
                    "duration and baseline 0 has no active Entropic Wasting "
                    "(game/addons/tome-cults/tome-cults/data/talents/"
                    "demented/entropy.lua:217,219-233)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/addons/tome-cults/tome-cults/data/talents/demented/"
                    "entropy.lua:217,219-233"
                ),
            }
        ],
    },
    "T_QUANTUM_TUNNELLING:1": {
        "from_reason": "state_dependent",
        "variable": {
            "text": "a shield-duration-dependent number of",
            "source": (
                "game/addons/tome-cults/tome-cults/data/talents/demented/"
                "rift.lua:203,253,255-257; "
                "game/modules/tome/class/Actor.lua:8423-8425"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed duration is getShieldDuration(4) = 4 + "
                    "shield_dur, i.e. 4 plus the actor's shield_dur attribute "
                    "via Actor:getShieldDuration "
                    "(game/addons/tome-cults/tome-cults/data/talents/"
                    "demented/rift.lua:203,253,255-257; "
                    "game/modules/tome/class/Actor.lua:8423-8425)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/addons/tome-cults/tome-cults/data/talents/demented/"
                    "rift.lua:203,253,255-257; "
                    "game/modules/tome/class/Actor.lua:8423-8425"
                ),
            }
        ],
    },
    # Cohort v5 variable-text rows I (P9-6, 2026-12-18).  Each row is exact-id
    # and reason-guarded; the state/equipment dependency and exact formula
    # stay in the note, outside ``desc=``.  Texts that land directly before a
    # fixed ``%`` or ``(`` keep a trailing space so the surrounding pagegen
    # sentence reads cleanly.
    "T_STRAFE:1": {
        "from_reason": "equipment_state",
        "variable": {
            "text": "a lower reload count set by your steamguns and ammo capacity",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                "gunslinging.lua:28-35,83-89"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed reload count is getReload(self, t, turns) = "
                    "floor(min(cap, combatTalentLimit(t, 8, 1.5, 5) + "
                    "combatTalentLimit(turns, cap/2, cap/20, cap/5))) with "
                    "turns = 1 and cap = ammo.combat.capacity or 20; it "
                    "requires an equipped steamgun and ammo (Strafe requires "
                    "dual steamguns), returns 0 without them, and baseline 0 "
                    "has no steamguns "
                    "(game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                    "gunslinging.lua:28-35,83-89)."
                ),
                "kind": "equipment_state",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                    "gunslinging.lua:28-35,83-89"
                ),
            }
        ],
    },
    "T_STRAFE:2": {
        "from_reason": "equipment_state",
        "variable": {
            "text": "an upper reload count set by your steamguns and the capacity of your",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                "gunslinging.lua:28-35,83-89"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed reload count is getReload(self, t, turns) = "
                    "floor(min(cap, combatTalentLimit(t, 8, 1.5, 5) + "
                    "combatTalentLimit(turns, cap/2, cap/20, cap/5))) with "
                    "turns = getNb(t) + 1, getNb = floor(combatTalentLimit("
                    "t, 8, 1.5, 3.6)) and cap = ammo.combat.capacity or 20; "
                    "it requires an equipped steamgun and ammo (Strafe "
                    "requires dual steamguns), returns 0 without them, and "
                    "baseline 0 has no steamguns "
                    "(game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                    "gunslinging.lua:28-35,83-89)."
                ),
                "kind": "equipment_state",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                    "gunslinging.lua:28-35,83-89"
                ),
            }
        ],
    },
    "T_THERMAL_BALANCE:0": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "variable": {
            "text": "current-Psi-dependent",
            "source": (
                "game/modules/tome/data/talents/psionic/"
                "thermal-mastery.lua:163,169-171,184-192"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed fire damage is damDesc(FIRE, dam * "
                    "getPsi() / getMaxPsi() * 2), where dam = "
                    "combatTalentMindDamage(t, 50, 150); it depends on "
                    "current Psi, max Psi, Mindpower, and fire damage "
                    "modifiers, so the baseline value is not a constant "
                    "(game/modules/tome/data/talents/psionic/"
                    "thermal-mastery.lua:163,169-171,184-192)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/psionic/"
                    "thermal-mastery.lua:163,169-171,184-192"
                ),
            }
        ],
    },
    "T_THERMAL_BALANCE:1": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "variable": {
            "text": "current-Psi-dependent",
            "source": (
                "game/modules/tome/data/talents/psionic/"
                "thermal-mastery.lua:163,169-171,184-192"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed cold damage is damDesc(COLD, dam * "
                    "(getMaxPsi() - getPsi()) / getMaxPsi()), where dam = "
                    "combatTalentMindDamage(t, 50, 150); it depends on "
                    "current Psi, max Psi, Mindpower, and cold damage "
                    "modifiers, so the baseline value is not a constant "
                    "(game/modules/tome/data/talents/psionic/"
                    "thermal-mastery.lua:163,169-171,184-192)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/psionic/"
                    "thermal-mastery.lua:163,169-171,184-192"
                ),
            }
        ],
    },
    "T_CALL_OF_THE_OOZE:0": {
        "from_reason": "ambiguous_call",
        "variable": {
            "text": "a number of oozes set by Mitosis and the summon cap",
            "source": (
                "game/modules/tome/data/talents/gifts/ooze.lua:36,181,187,245"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed count is min(checkMaxSummon(self, true) "
                    "max, callTalent(T_MITOSIS, \"getMax\"), max(1, "
                    "floor(combatTalentScale(t, 0.5, 2.5)))); Mitosis getMax "
                    "is min(checkMaxSummon(self, true) max, max(1, "
                    "floor(combatTalentLimit(t, 6, 1.1, 4.1)))); it depends "
                    "on the runtime summon cap and Mitosis level, and "
                    "baseline 1 is not a constant "
                    "(game/modules/tome/data/talents/gifts/ooze.lua:36,181,187,245)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/gifts/ooze.lua:36,181,187,245"
                ),
            }
        ],
    },
    "T_CALL_OF_THE_OOZE:1": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "variable": {
            "text": "an amount set by your Mitosis level and maximum",
            "source": (
                "game/modules/tome/data/talents/gifts/ooze.lua:"
                "33-35,182-183,245"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed life is callTalent(T_MITOSIS, "
                    "\"getMaxHP\") * combatTalentLimit(t, 1, 0.46, 0.7), "
                    "where Mitosis getMaxHP = 50 + "
                    "combatTalentMindDamage(t, 30, 250) + max_life * "
                    "combatTalentLimit(t, 0.25, 0.035, 0.125); it depends on "
                    "Mitosis level, Mindpower, and maximum life, and the "
                    "baseline value is not a constant "
                    "(game/modules/tome/data/talents/gifts/ooze.lua:"
                    "33-35,182-183,245)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/gifts/ooze.lua:"
                    "33-35,182-183,245"
                ),
            }
        ],
    },
    "T_SUPERNOVA:3": {
        "from_reason": "unverified_x",
        "variable": {
            "text": "a negative-energy-dependent number of",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/celestial/"
                "cosmic.lua:175,194-198"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed pin duration is floor(combatScale("
                    "getTalentLevel(t) * getNegative(), 2, 0, 8, 1000)); it "
                    "depends on current negative energy and talent level, and "
                    "baseline contexts show 2 rather than a constant "
                    "(game/addons/tome-orcs/tome-orcs/data/talents/celestial/"
                    "cosmic.lua:175,194-198)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/addons/tome-orcs/tome-orcs/data/talents/celestial/"
                    "cosmic.lua:175,194-198"
                ),
            }
        ],
    },
    "T_WILLFUL_STRIKE:3": {
        "from_reason": "state_dependent",
        "variable": {
            "text": "your live critical damage bonus ",
            "source": (
                "game/modules/tome/data/talents/cursed/force-of-will.lua:143"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed current critical damage is "
                    "self.combat_critical_power or 0, which includes "
                    "equipment, talents, and passives; baseline 0 is not a "
                    "constant "
                    "(game/modules/tome/data/talents/cursed/"
                    "force-of-will.lua:143)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/cursed/"
                    "force-of-will.lua:143"
                ),
            }
        ],
    },
    "T_BLAST:4": {
        "from_reason": "state_dependent",
        "variable": {
            "text": "your live critical damage bonus ",
            "source": (
                "game/modules/tome/data/talents/cursed/force-of-will.lua:314"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed current critical damage is "
                    "self.combat_critical_power or 0, which includes "
                    "equipment, talents, and passives; baseline 0 is not a "
                    "constant "
                    "(game/modules/tome/data/talents/cursed/"
                    "force-of-will.lua:314)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/cursed/"
                    "force-of-will.lua:314"
                ),
            }
        ],
    },
    "T_GESTURE_OF_PAIN:3": {
        "from_reason": "equipment_state",
        "variable": {
            "text": "a mindstar-dependent amount of",
            "source": (
                "game/modules/tome/data/talents/cursed/"
                "gestures.lua:78-89,199,206"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed bonus damage is getBonusDamage = sum over "
                    "equipped MAINHAND/OFFHAND mindstars of "
                    "(weapon.combat.dam or 1) * 2, and 0 with no equipped "
                    "mindstar; baseline 0 has no mindstar "
                    "(game/modules/tome/data/talents/cursed/"
                    "gestures.lua:78-89,199,206)."
                ),
                "kind": "equipment_state",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/cursed/"
                    "gestures.lua:78-89,199,206"
                ),
            }
        ],
    },
    "T_GESTURE_OF_PAIN:4": {
        "from_reason": "equipment_state",
        "variable": {
            "text": "a mindstar-dependent amount of",
            "source": (
                "game/modules/tome/data/talents/cursed/"
                "gestures.lua:90-102,200,206"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed bonus critical chance is getBonusCritical "
                    "= sum over equipped MAINHAND/OFFHAND mindstars of "
                    "(weapon.combat.physcrit or 1) without the * 2 factor, "
                    "and 0 with no equipped mindstar; baseline 0 has no "
                    "mindstar "
                    "(game/modules/tome/data/talents/cursed/"
                    "gestures.lua:90-102,200,206)."
                ),
                "kind": "equipment_state",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/cursed/"
                    "gestures.lua:90-102,200,206"
                ),
            }
        ],
    },
    "T_TRICK_SHOT:3": {
        "from_reason": "ambiguous_call",
        "variable": {
            "text": "a value set by your equipped steamguns ",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                "gunslinging.lua:187,247-249,254; "
                "game/modules/tome/class/interface/Combat.lua:1391"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed accuracy is accy * (1 - "
                    "combatTalentLimit(t, 1, 0.56, 0.85)), where accy = "
                    "combatAttackRanged(main, ammo) for dual-wielded "
                    "steamguns, and 0 without dual-wielded steamguns; "
                    "baseline 0 has no dual steamguns "
                    "(game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                    "gunslinging.lua:187,247-249,254; "
                    "game/modules/tome/class/interface/Combat.lua:1391)."
                ),
                "kind": "equipment_state",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                    "gunslinging.lua:187,247-249,254; "
                    "game/modules/tome/class/interface/Combat.lua:1391"
                ),
            }
        ],
    },
    "T_INCINERATING_BLOWS:1": {
        "from_reason": "state_dependent",
        "variable": {
            "text": "form-dependent ",
            "source": (
                "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/"
                "talents/corruptions/torture.lua:44-52,70,91,97; "
                "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/"
                "talents/corruptions/wrath.lua:180,204; "
                "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/"
                "talents/corruptions/heart-of-fire.lua:41,57"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed proc chance is 25 + 10 * is_destroyer "
                    "while in Destroyer form, 100 while raging_flame_mult is "
                    "active, and 25 otherwise; baseline 25 is without "
                    "Destroyer or Raging Flames "
                    "(game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/"
                    "talents/corruptions/torture.lua:44-52,70,91,97; "
                    "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/"
                    "talents/corruptions/wrath.lua:180,204; "
                    "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/"
                    "talents/corruptions/heart-of-fire.lua:41,57)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/"
                    "talents/corruptions/torture.lua:44-52,70,91,97; "
                    "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/"
                    "talents/corruptions/wrath.lua:180,204; "
                    "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/"
                    "talents/corruptions/heart-of-fire.lua:41,57"
                ),
            }
        ],
    },
    "T_KINETIC_LEECH:3": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "variable": {
            "text": "current-Psi-dependent",
            "source": (
                "game/modules/tome/data/talents/psionic/"
                "voracity.lua:42-45,77-83"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed stamina drain is combatTalentMindDamage("
                    "t, 5, 45) * max(0.5, 1.5 - currentPsi/maxPsi); it "
                    "depends on current Psi, max Psi, and Mindpower, so the "
                    "baseline value is not a constant "
                    "(game/modules/tome/data/talents/psionic/"
                    "voracity.lua:42-45,77-83)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/psionic/"
                    "voracity.lua:42-45,77-83"
                ),
            }
        ],
    },
    "T_KINETIC_LEECH:5": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "variable": {
            "text": "current-Psi-dependent",
            "source": (
                "game/modules/tome/data/talents/psionic/"
                "voracity.lua:38-41,79-83"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed Psi leech is combatTalentScale(t, 10, 20) "
                    "* max(0.5, 1.5 - currentPsi/maxPsi); it depends on "
                    "current Psi and max Psi, so the baseline value is not a "
                    "constant "
                    "(game/modules/tome/data/talents/psionic/"
                    "voracity.lua:38-41,79-83)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/psionic/"
                    "voracity.lua:38-41,79-83"
                ),
            }
        ],
    },
    "T_SKIRMISHER_THROAT_SMASHER:2": {
        "from_reason": "equipment_state",
        "variable": {
            "text": "your equipped launcher's reach",
            "source": (
                "game/modules/tome/data/talents/cunning/called-shots.lua:"
                "136,178-183; game/modules/tome/class/interface/"
                "Archery.lua:42-52"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed range is getTalentRange(t) = "
                    "archery_range(self), which comes from the equipped "
                    "archery weapon and range bonuses (baseline 10); it "
                    "depends on the equipped archery weapon, not a constant "
                    "(game/modules/tome/data/talents/cunning/"
                    "called-shots.lua:136,178-183; game/modules/tome/class/"
                    "interface/Archery.lua:42-52)."
                ),
                "kind": "equipment_state",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/cunning/called-shots.lua:"
                    "136,178-183; game/modules/tome/class/interface/"
                    "Archery.lua:42-52"
                ),
            }
        ],
    },
    "T_SKIRMISHER_THROAT_SMASHER:3": {
        "from_reason": "unverified_x",
        "variable": {
            "text": "a bonus based on your equipped launcher's range ",
            "source": (
                "game/modules/tome/data/talents/cunning/"
                "called-shots.lua:136-140,178-183"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed maximum-range bonus is 100 * combatScale("
                    "archery_range(self), -0.5, 1, 2.5, 10, 0.25); it depends "
                    "on the equipped archery weapon's range, and baseline 250 "
                    "is not a constant "
                    "(game/modules/tome/data/talents/cunning/"
                    "called-shots.lua:136-140,178-183)."
                ),
                "kind": "equipment_state",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/cunning/"
                    "called-shots.lua:136-140,178-183"
                ),
            }
        ],
    },
    "T_PLASMA_BOLT:1": {
        "from_reason": "state_dependent",
        "variable": {
            "text": "current-energy-dependent",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/celestial/"
                "energies.lua:170,172-192,217"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed darkness damage is damDesc(DARKNESS, "
                    "combatTalentSpellDamage(t, 50, 270) * negpart), where "
                    "negpart = getNegPart(self, t) is piecewise: base_cost = "
                    "raw_cost * (100 + combatFatigue()) / 100 with raw_cost = "
                    "25, pos = getPositive(), neg = getNegative(); it returns "
                    "0 if neg <= 0, 1 if getMaxPositive() <= 0, "
                    "1 / (1 + pos / neg) if pos + neg <= base_cost, "
                    "otherwise blend * blend * (1 / (1 + pos / neg) - tmp2) "
                    "+ tmp2 with blend = cos(pi / 2 * (pos + neg - base_cost) "
                    "/ (getMaxPositive() + getMaxNegative() - base_cost)) and "
                    "tmp2 = 1 / (1 + pos * getMaxNegative() / neg / "
                    "getMaxPositive()); it depends on current positive and "
                    "negative energy, fatigue, maximum energies, and "
                    "Spellpower, and baseline 0.00 is not a constant "
                    "(game/addons/tome-orcs/tome-orcs/data/talents/celestial/"
                    "energies.lua:170,172-192,217)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/addons/tome-orcs/tome-orcs/data/talents/celestial/"
                    "energies.lua:170,172-192,217"
                ),
            }
        ],
    },
    # Cohort v5 variable-text rows II (P9-7, 2026-12-18).  Each row is
    # exact-id and reason-guarded; the state/equipment dependency and exact
    # formula stay in the note, outside ``desc=``.  Each variable text is
    # chosen to read cleanly inside the surrounding fixed sentence, including
    # before a fixed ``%`` or ``(max ...)`` parenthetical, without inventing
    # placeholder tokens or using trailing spaces.
    "T_PLASMA_BOLT:3": {
        "from_reason": "state_dependent",
        "variable": {
            "text": "a current-energy-dependent value",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/celestial/"
                "energies.lua:171-192,215,217"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed movement slow is 100 * min("
                    "combatTalentSpellDamage(t, 0.15, 0.95), 0.5) * negpart, "
                    "using the same piecewise getNegPart(self, t) state as "
                    "T_PLASMA_BOLT:1; it depends on current positive and "
                    "negative energy, fatigue, maximum energies, and "
                    "Spellpower, so baseline 0 is not a constant "
                    "(game/addons/tome-orcs/tome-orcs/data/talents/celestial/"
                    "energies.lua:171-192,215,217)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/addons/tome-orcs/tome-orcs/data/talents/celestial/"
                    "energies.lua:171-192,215,217"
                ),
            }
        ],
    },
    "T_SOLIPSISM:5": {
        "from_reason": "ambiguous_call",
        "variable": {
            "text": "a learned-talent-based value",
            "source": (
                "game/modules/tome/data/talents/psionic/"
                "solipsism.lua:44,58,63"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed solipsism threshold is "
                    "(self.solipsism_threshold or 0) * 100; the threshold "
                    "accumulates from learning Solipsism, Balance, and other "
                    "talents, and baseline 0 is not a constant "
                    "(game/modules/tome/data/talents/psionic/"
                    "solipsism.lua:44,58,63)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/psionic/"
                    "solipsism.lua:44,58,63"
                ),
            }
        ],
    },
    "T_CHARGE_LEECH:0": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "variable": {
            "text": "current-Psi-dependent",
            "source": (
                "game/modules/tome/data/talents/psionic/"
                "voracity.lua:168-171,209,212"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed lightning damage is damDesc(LIGHTNING, "
                    "combatTalentMindDamage(t, 20, 130) * max(0.5, 1.5 - "
                    "currentPsi/maxPsi)); it depends on current Psi, max Psi, "
                    "Mindpower, and lightning damage modifiers, so the "
                    "baseline value is not a constant "
                    "(game/modules/tome/data/talents/psionic/"
                    "voracity.lua:168-171,209,212)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/psionic/"
                    "voracity.lua:168-171,209,212"
                ),
            }
        ],
    },
    "T_CHARGE_LEECH:5": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "variable": {
            "text": "current-Psi-dependent",
            "source": (
                "game/modules/tome/data/talents/psionic/"
                "voracity.lua:164-167,210,212"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed Psi leech is combatTalentScale(t, 10, 20) "
                    "* max(0.5, 1.5 - currentPsi/maxPsi); it depends on "
                    "current Psi and max Psi, so the baseline value is not a "
                    "constant (game/modules/tome/data/talents/psionic/"
                    "voracity.lua:164-167,210,212)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/psionic/"
                    "voracity.lua:164-167,210,212"
                ),
            }
        ],
    },
    "T_THERMAL_LEECH:3": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "variable": {
            "text": "current-Psi-dependent",
            "source": (
                "game/modules/tome/data/talents/psionic/"
                "voracity.lua:108-111,139-143"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed cold damage is damDesc(COLD, "
                    "combatTalentMindDamage(t, 20, 130) * max(0.5, 1.5 - "
                    "currentPsi/maxPsi)); it depends on current Psi, max Psi, "
                    "Mindpower, and cold damage modifiers, so the baseline "
                    "value is not a constant "
                    "(game/modules/tome/data/talents/psionic/"
                    "voracity.lua:108-111,139-143)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/psionic/"
                    "voracity.lua:108-111,139-143"
                ),
            }
        ],
    },
    "T_THERMAL_LEECH:5": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "variable": {
            "text": "current-Psi-dependent",
            "source": (
                "game/modules/tome/data/talents/psionic/"
                "voracity.lua:104-107,141-143"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed Psi leech is combatTalentScale(t, 10, 20) "
                    "* max(0.5, 1.5 - currentPsi/maxPsi); it depends on "
                    "current Psi and max Psi, so the baseline value is not a "
                    "constant (game/modules/tome/data/talents/psionic/"
                    "voracity.lua:104-107,141-143)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/psionic/"
                    "voracity.lua:104-107,141-143"
                ),
            }
        ],
    },
    "T_DISRUPTION_SHIELD:2": {
        "from_reason": "state_dependent",
        "variable": {
            "text": "a mana- and sustain-dependent value, capped at the",
            "source": (
                "game/modules/tome/data/talents/spells/"
                "arcane.lua:159-167,337-347"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed maximum energy storage is getMaxDamage = "
                    "min(max_mana + sum(sustain_mana), "
                    "combatTalentLimit(t,1200,400,1000)) * 2, where max_mana "
                    "is self.max_mana and sustain_mana sums active "
                    "self.sustain_talents costs; it depends on your total "
                    "mana pool and active sustained mana costs, so baseline "
                    "200 is not a constant "
                    "(game/modules/tome/data/talents/spells/"
                    "arcane.lua:159-167,337-347)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/spells/"
                    "arcane.lua:159-167,337-347"
                ),
            }
        ],
    },
    "T_DISRUPTION_SHIELD:3": {
        "from_reason": "state_dependent",
        "variable": {
            "text": "5 (10 while Aether Avatar is active)",
            "source": (
                "game/modules/tome/data/talents/spells/"
                "arcane.lua:155,337-347"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed radius is hasEffect(EFF_AETHER_AVATAR) and "
                    "10 or 5; it is 10 while Aether Avatar is active and 5 "
                    "otherwise, so baseline 5 is not a constant "
                    "(game/modules/tome/data/talents/spells/"
                    "arcane.lua:155,337-347)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/spells/"
                    "arcane.lua:155,337-347"
                ),
            }
        ],
    },
    "T_DISRUPTION_SHIELD:5": {
        "from_reason": "state_dependent",
        "variable": {
            "text": "a live value that decreases as the shield absorbs hits",
            "source": (
                "game/modules/tome/data/talents/spells/"
                "arcane.lua:345-347"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed current shield power is "
                    "self.disruption_shield_power or 0; it is live runtime "
                    "shield power depleted by hits, so baseline 0 is not a "
                    "constant (game/modules/tome/data/talents/spells/"
                    "arcane.lua:345-347)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/spells/"
                    "arcane.lua:345-347"
                ),
            }
        ],
    },
    "T_DISRUPTION_SHIELD:6": {
        "from_reason": "state_dependent",
        "variable": {
            "text": "a live value that dissipates outside of combat",
            "source": (
                "game/modules/tome/data/talents/spells/"
                "arcane.lua:346-347"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed current stored energy is "
                    "self.disruption_shield_storage or 0; it is live runtime "
                    "stored energy that dissipates out of combat, so "
                    "baseline 0 is not a constant "
                    "(game/modules/tome/data/talents/spells/"
                    "arcane.lua:346-347)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/spells/"
                    "arcane.lua:346-347"
                ),
            }
        ],
    },
    "T_HEAVY_WEAPON_EXPERTISE:0": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "variable": {
            "text": "a Flame Jet-dependent value",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                "heavy-weapons.lua:604,606-611,776,784"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed Flamethrower damage percentage is ftdam = "
                    "(T_FLAME_JET.getDamage(self, flamethrower) * (1 + "
                    "combatTalentLimit(t,100,20,50)/100)) * 100; it depends "
                    "on the player's T_FLAME_JET level and mastery and this "
                    "talent's level, so the baseline value is not a constant "
                    "(game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                    "heavy-weapons.lua:604,606-611,776,784)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                    "heavy-weapons.lua:604,606-611,776,784"
                ),
            }
        ],
    },
    "T_HEAVY_WEAPON_EXPERTISE:3": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "variable": {
            "text": "a Stormstrike-dependent value",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                "heavy-weapons.lua:604,614-619,779,785"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed Shockstaff damage percentage is sdam = "
                    "(T_STORMSTRIKE.getDamage(self, shockstaff) * (1 + "
                    "combatTalentLimit(t,100,20,50)/100)) * 100; it depends "
                    "on the player's T_STORMSTRIKE level and mastery and "
                    "this talent's level, so the baseline value is not a "
                    "constant (game/addons/tome-orcs/tome-orcs/data/talents/"
                    "steam/heavy-weapons.lua:604,614-619,779,785)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                    "heavy-weapons.lua:604,614-619,779,785"
                ),
            }
        ],
    },
    "T_HEAVY_WEAPON_EXPERTISE:6": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "variable": {
            "text": "a Flechette Burst-dependent value",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                "heavy-weapons.lua:604,622-627,780,786"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed Boltgun damage percentage is bdam = "
                    "(T_FLECHETTE_BURST.getDamage(self, boltgun) * (1 + "
                    "combatTalentLimit(t,100,20,50)/100) / 2.5) * 100; it "
                    "depends on the player's T_FLECHETTE_BURST level and "
                    "mastery and this talent's level, so the baseline value "
                    "is not a constant "
                    "(game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                    "heavy-weapons.lua:604,622-627,780,786)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                    "heavy-weapons.lua:604,622-627,780,786"
                ),
            }
        ],
    },
    "T_UNSEEN_FORCE:8": {
        "from_reason": "state_dependent",
        "variable": {
            "text": "a live critical damage bonus",
            "source": (
                "game/modules/tome/data/talents/cursed/"
                "force-of-will.lua:367"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed current critical damage bonus is "
                    "self.combat_critical_power or 0; sheet critical power "
                    "depends on equipment, talents, and passives, so baseline "
                    "0 is not a constant "
                    "(game/modules/tome/data/talents/cursed/"
                    "force-of-will.lua:367)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/cursed/"
                    "force-of-will.lua:367"
                ),
            }
        ],
    },
    "T_WEAPON_MANIFOLD:1": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "variable": {
            "text": "a Paradox Spellpower-dependent amount of",
            "source": (
                "game/modules/tome/data/talents/chronomancy/"
                "temporal-combat.lua:273,291-292; "
                "game/modules/tome/data/talents/chronomancy/"
                "chronomancer.lua:154-185"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed Fold Fate temporal damage is damDesc("
                    "TEMPORAL, 7 + getParadoxSpellpower(self, t, 0.092) * "
                    "combatTalentScale(t, 1, 7)); it depends on current "
                    "Paradox and Spellpower state through "
                    "getParadoxSpellpower(self, t, mod, add) = "
                    "combatSpellpower(mod * pm, add) with "
                    "getParadoxModifier bounded 0.5..1.5 and a possible "
                    "Empower bonus, plus talent level, so the baseline value "
                    "is not a constant "
                    "(game/modules/tome/data/talents/chronomancy/"
                    "temporal-combat.lua:273,291-292; "
                    "game/modules/tome/data/talents/chronomancy/"
                    "chronomancer.lua:154-185)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/chronomancy/"
                    "temporal-combat.lua:273,291-292; "
                    "game/modules/tome/data/talents/chronomancy/"
                    "chronomancer.lua:154-185"
                ),
            }
        ],
    },
    "T_WEAPON_MANIFOLD:5": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "variable": {
            "text": "half of a Paradox Spellpower-dependent amount of",
            "source": (
                "game/modules/tome/data/talents/chronomancy/"
                "temporal-combat.lua:273,291-292; "
                "game/modules/tome/data/talents/chronomancy/"
                "chronomancer.lua:154-185"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed Fold Warp physical damage is damDesc("
                    "PHYSICAL, (7 + getParadoxSpellpower(self, t, 0.092) * "
                    "combatTalentScale(t, 1, 7)) / 2); it is half of the Fold "
                    "Fate damage and depends on current Paradox and "
                    "Spellpower state through getParadoxSpellpower(self, t, "
                    "mod, add) = combatSpellpower(mod * pm, add) with "
                    "getParadoxModifier bounded 0.5..1.5 and a possible "
                    "Empower bonus, plus talent level, so the baseline value "
                    "is not a constant "
                    "(game/modules/tome/data/talents/chronomancy/"
                    "temporal-combat.lua:273,291-292; "
                    "game/modules/tome/data/talents/chronomancy/"
                    "chronomancer.lua:154-185)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/chronomancy/"
                    "temporal-combat.lua:273,291-292; "
                    "game/modules/tome/data/talents/chronomancy/"
                    "chronomancer.lua:154-185"
                ),
            }
        ],
    },
    "T_WEAPON_MANIFOLD:6": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "variable": {
            "text": "half of a Paradox Spellpower-dependent amount of",
            "source": (
                "game/modules/tome/data/talents/chronomancy/"
                "temporal-combat.lua:273,291-292; "
                "game/modules/tome/data/talents/chronomancy/"
                "chronomancer.lua:154-185"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed Fold Warp temporal damage is damDesc("
                    "TEMPORAL, (7 + getParadoxSpellpower(self, t, 0.092) * "
                    "combatTalentScale(t, 1, 7)) / 2); it is half of the Fold "
                    "Fate damage and depends on current Paradox and "
                    "Spellpower state through getParadoxSpellpower(self, t, "
                    "mod, add) = combatSpellpower(mod * pm, add) with "
                    "getParadoxModifier bounded 0.5..1.5 and a possible "
                    "Empower bonus, plus talent level, so the baseline value "
                    "is not a constant "
                    "(game/modules/tome/data/talents/chronomancy/"
                    "temporal-combat.lua:273,291-292; "
                    "game/modules/tome/data/talents/chronomancy/"
                    "chronomancer.lua:154-185)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/chronomancy/"
                    "temporal-combat.lua:273,291-292; "
                    "game/modules/tome/data/talents/chronomancy/"
                    "chronomancer.lua:154-185"
                ),
            }
        ],
    },
    "T_WEAPON_MANIFOLD:9": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "variable": {
            "text": "a Paradox Spellpower-dependent amount of",
            "source": (
                "game/modules/tome/data/talents/chronomancy/"
                "temporal-combat.lua:273,291-292; "
                "game/modules/tome/data/talents/chronomancy/"
                "chronomancer.lua:154-185"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed Fold Gravity physical damage is damDesc("
                    "PHYSICAL, 7 + getParadoxSpellpower(self, t, 0.092) * "
                    "combatTalentScale(t, 1, 7)); it depends on current "
                    "Paradox and Spellpower state through "
                    "getParadoxSpellpower(self, t, mod, add) = "
                    "combatSpellpower(mod * pm, add) with "
                    "getParadoxModifier bounded 0.5..1.5 and a possible "
                    "Empower bonus, plus talent level, so the baseline value "
                    "is not a constant "
                    "(game/modules/tome/data/talents/chronomancy/"
                    "temporal-combat.lua:273,291-292; "
                    "game/modules/tome/data/talents/chronomancy/"
                    "chronomancer.lua:154-185)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/chronomancy/"
                    "temporal-combat.lua:273,291-292; "
                    "game/modules/tome/data/talents/chronomancy/"
                    "chronomancer.lua:154-185"
                ),
            }
        ],
    },
    # Phase 10 cohort v6 Glyphs conditional damage rows (P10-2, 2026-12-18).
    # D1: the four damage slots read ``dam`` from ``getGlyphDam``, which is
    # ``0`` unless ``T_GLYPHS_OF_FURY`` is known; with Fury it delegates to
    # ``T_GLYPHS_OF_FURY.getTriggerDam = combatTalentSpellDamage(t_fury,1,100)``
    # and prints ``damDesc`` LIGHT/DARKNESS values (full, or ``dam/2`` for the
    # two Twilight fields) (glyphs.lua:51-58,339,351-357,369).  Each row is
    # exact-id and ``assumed_static`` guarded; the dependency and formula stay
    # in ``notes`` outside ``desc=``, with descriptive text only in the
    # sentence.
    "T_GLYPHS:3": {
        "from_reason": "assumed_static",
        "variable": {
            "text": "a Glyphs of Fury-dependent amount of",
            "source": (
                "game/modules/tome/data/talents/celestial/"
                "glyphs.lua:51-58,339,351,369"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed sunlight glyph light damage comes from "
                    "getGlyphDam, which is 0 without T_GLYPHS_OF_FURY and "
                    "otherwise dam = T_GLYPHS_OF_FURY."
                    "getTriggerDam = combatTalentSpellDamage(t_fury,1,100); "
                    "the tooltip prints damDesc(self, DamageType.LIGHT, "
                    "dam), so baseline damage is 0 "
                    "(game/modules/tome/data/talents/celestial/"
                    "glyphs.lua:51-58,339,351,369)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/celestial/"
                    "glyphs.lua:51-58,339,351,369"
                ),
            }
        ],
    },
    "T_GLYPHS:5": {
        "from_reason": "assumed_static",
        "variable": {
            "text": "a Glyphs of Fury-dependent amount of",
            "source": (
                "game/modules/tome/data/talents/celestial/"
                "glyphs.lua:51-58,339,352,369"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed moonlight glyph darkness damage comes "
                    "from getGlyphDam, which is 0 without T_GLYPHS_OF_FURY "
                    "and otherwise dam = T_GLYPHS_OF_FURY."
                    "getTriggerDam = combatTalentSpellDamage(t_fury,1,100); "
                    "the tooltip prints damDesc(self, DamageType.DARKNESS, "
                    "dam), so baseline damage is 0 "
                    "(game/modules/tome/data/talents/celestial/"
                    "glyphs.lua:51-58,339,352,369)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/celestial/"
                    "glyphs.lua:51-58,339,352,369"
                ),
            }
        ],
    },
    "T_GLYPHS:8": {
        "from_reason": "assumed_static",
        "variable": {
            "text": "half of a Glyphs of Fury-dependent amount of",
            "source": (
                "game/modules/tome/data/talents/celestial/"
                "glyphs.lua:51-58,339,353,369"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed twilight glyph light damage comes from "
                    "getGlyphDam, which is 0 without T_GLYPHS_OF_FURY and "
                    "otherwise dam = T_GLYPHS_OF_FURY."
                    "getTriggerDam = combatTalentSpellDamage(t_fury,1,100); "
                    "the tooltip halves it as dam/2 and prints "
                    "damDesc(self, DamageType.LIGHT, dam/2), so baseline "
                    "damage is 0 (game/modules/tome/data/talents/celestial/"
                    "glyphs.lua:51-58,339,353,369)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/celestial/"
                    "glyphs.lua:51-58,339,353,369"
                ),
            }
        ],
    },
    "T_GLYPHS:9": {
        "from_reason": "assumed_static",
        "variable": {
            "text": "half of a Glyphs of Fury-dependent amount of",
            "source": (
                "game/modules/tome/data/talents/celestial/"
                "glyphs.lua:51-58,339,353,369"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed twilight glyph darkness damage comes "
                    "from getGlyphDam, which is 0 without T_GLYPHS_OF_FURY "
                    "and otherwise dam = T_GLYPHS_OF_FURY."
                    "getTriggerDam = combatTalentSpellDamage(t_fury,1,100); "
                    "the tooltip halves it as dam/2 and prints "
                    "damDesc(self, DamageType.DARKNESS, dam/2), so baseline "
                    "damage is 0 (game/modules/tome/data/talents/celestial/"
                    "glyphs.lua:51-58,339,353,369)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/celestial/"
                    "glyphs.lua:51-58,339,353,369"
                ),
            }
        ],
    },
    # Phase 10 cohort v6 Throwing Knives runtime variable rows (P10-3,
    # 2026-12-18).  D3: the four Effective Throwing Knife Stats fields come
    # from live combat helpers over the synthetic ``knives(self)`` combat
    # table: minimum/maximum damage are combatDamage(knives) and
    # combatDamage(knives) * 1.4 (throwing-knives.lua:29,136,170-176;
    # Combat.lua:1467-1471,1648-1704), accuracy is combatAttack(knives)
    # (throwing-knives.lua:54-59,170-172;
    # Combat.lua:1362-1370,1374-1388,1477-1500), and crit chance is
    # combatCrit(knives) (throwing-knives.lua:57,140,177,285-289;
    # Combat.lua:1445-1459).  Each row is exact-id and reason-guarded; the
    # live dependency and formula stay in ``notes`` outside ``desc=``.
    "T_THROWING_KNIVES:8": {
        "from_reason": ("unsupported", "no wiki template for rescaleDamage"),
        "call_fn": "rescaleDamage",
        "variable": {
            "text": "a live character-dependent minimum",
            "source": (
                "game/modules/tome/data/talents/techniques/"
                "throwing-knives.lua:24-63,136,170-176; "
                "game/modules/tome/class/interface/Combat.lua:"
                "1467-1471,1648-1704"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed minimum damage is combatDamage(knives): "
                    "knives() sets dam = 0 + T_THROWING_KNIVES.getBaseDamage"
                    "(self, t) with getBaseDamage = combatTalentLimit(t, 72, "
                    "10, 42) and dammod = {dex=0.7, str=0.5}, where knowing "
                    "T_LETHALITY moves the 0.5 weight from str to cun in "
                    "getDammod; combatDamage computes getDammod, talented_mod "
                    "= 1 + combatTrainingPercentInc(weapon) (Dagger Mastery), "
                    "power = combatDamagePower, phys = "
                    "combatPhysicalpower(nil, weapon), statmod = "
                    "rescaleCombatStats(totstat, 45, 1/3), and returns "
                    "rescaleDamage(0.3 * (phys + statmod) * power * "
                    "talented_mod) with rescaleDamage(dam) = dam ^ 1.04; it "
                    "depends on live stats, physical power, Dagger Mastery, "
                    "and Lethality/talent state, and baseline 55 is not a "
                    "constant (game/modules/tome/data/talents/techniques/"
                    "throwing-knives.lua:24-63,136,170-176; "
                    "game/modules/tome/class/interface/Combat.lua:"
                    "1467-1471,1648-1704)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/techniques/"
                    "throwing-knives.lua:24-63,136,170-176; "
                    "game/modules/tome/class/interface/Combat.lua:"
                    "1467-1471,1648-1704"
                ),
            }
        ],
    },
    "T_THROWING_KNIVES:9": {
        "from_reason": ("unsupported", "no wiki template for rescaleDamage"),
        "call_fn": "rescaleDamage",
        "variable": {
            "text": "a live character-dependent maximum",
            "source": (
                "game/modules/tome/data/talents/techniques/"
                "throwing-knives.lua:29,136,170-176; "
                "game/modules/tome/class/interface/Combat.lua:"
                "1467-1471,1648-1704"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed maximum damage is combatDamage(knives) * "
                    "1.4: knives() sets damrange = 1.4, and knivesInfo prints "
                    "dmg * damrange with dmg = self:combatDamage(combat) and "
                    "damrange = combat.damrange or 1.1; it uses the same live "
                    "combatDamage formula as the minimum (0.3 * (phys + "
                    "statmod) * power * talented_mod then rescaleDamage(dam) "
                    "= dam ^ 1.04, with live stats, physical power, Dagger "
                    "Mastery, and T_LETHALITY state), multiplied by the exact "
                    "1.4, and baseline 55 is not a constant "
                    "(game/modules/tome/data/talents/techniques/"
                    "throwing-knives.lua:29,136,170-176; "
                    "game/modules/tome/class/interface/Combat.lua:"
                    "1467-1471,1648-1704)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/techniques/"
                    "throwing-knives.lua:29,136,170-176; "
                    "game/modules/tome/class/interface/Combat.lua:"
                    "1467-1471,1648-1704"
                ),
            }
        ],
    },
    "T_THROWING_KNIVES:10": {
        "from_reason": (
            "unsupported",
            "no wiki template for rescaleCombatStats",
        ),
        "call_fn": "rescaleCombatStats",
        "variable": {
            "text": "a live character-dependent accuracy",
            "source": (
                "game/modules/tome/data/talents/techniques/"
                "throwing-knives.lua:54-59,170-172; "
                "game/modules/tome/class/interface/Combat.lua:"
                "1362-1370,1374-1388,1477-1500"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed accuracy is combatAttack(knives): when "
                    "T_THROWING_KNIVES is known knives() sets atk = 0 + "
                    "self:combatAttack(), and knivesInfo calls "
                    "self:combatAttack(combat); combatAttack(weapon) computes "
                    "combatAttackBase(weapon) = 4 + self.combat_atk + "
                    "T_WEAPON_COMBAT.getAttack + (weapon.atk or 0) + (ammo "
                    "and ammo.atk or 0) + (self:getLck() - 50) * 0.4 plus "
                    "Form and Function/Umbral Agility/hit_penalty_2h "
                    "adjustments, adds live stats (self:getDex(100, true) - "
                    "10 unless psi/wil/mag/callbackOnCombatAttack overrides), "
                    "applies dazed /2 and scoured /1.2, and returns "
                    "rescaleCombatStats(d) with interval = 20, step = 1 "
                    "(floor of the convex hull); it depends on live stats, "
                    "accuracy modifiers, and weapon/talent state, and "
                    "baseline 40 is not a constant "
                    "(game/modules/tome/data/talents/techniques/"
                    "throwing-knives.lua:54-59,170-172; "
                    "game/modules/tome/class/interface/Combat.lua:"
                    "1362-1370,1374-1388,1477-1500)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/techniques/"
                    "throwing-knives.lua:54-59,170-172; "
                    "game/modules/tome/class/interface/Combat.lua:"
                    "1362-1370,1374-1388,1477-1500"
                ),
            }
        ],
    },
    "T_THROWING_KNIVES:13": {
        "from_reason": (
            "unsupported",
            "no wiki template for observation getTalentMastery",
        ),
        "call_fn": "getTalentMastery",
        "variable": {
            "text": "a live character-dependent crit chance",
            "source": (
                "game/modules/tome/data/talents/techniques/"
                "throwing-knives.lua:57,140,177,285-289; "
                "game/modules/tome/class/interface/Combat.lua:1445-1459"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed crit chance is combatCrit(knives): knives() "
                    "sets physcrit = 0 + T_THROWING_KNIVES.getBaseCrit(self, "
                    "t) + T_PRECISE_AIM.getCrit(self, t2), with getBaseCrit = "
                    "combatTalentScale(t, 2, 5) and Precise Aim getCrit = "
                    "combatTalentScale(t, 3, 15) (when Precise Aim is "
                    "learned), and combatCrit(weapon) adds self.combat_physcrit "
                    "+ (self.combat_generic_crit or 0) + (self:getCun() - 10) "
                    "* 0.3 + (self:getLck() - 50) * 0.30 + (weapon.physcrit "
                    "or 1) plus Lethality addcrit and Arcane Might 0.25 * "
                    "self.combat_spellcrit, clamped by math.max(crit, 0); it "
                    "depends on getBaseCrit, T_PRECISE_AIM.getCrit when "
                    "known, live cunning/luck/crit state, and crit modifiers, "
                    "and the artifact getTalentMastery/mul10 observation is "
                    "not the formula, so baseline +10 is not a constant "
                    "(game/modules/tome/data/talents/techniques/"
                    "throwing-knives.lua:57,140,177,285-289; "
                    "game/modules/tome/class/interface/Combat.lua:"
                    "1445-1459)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/techniques/"
                    "throwing-knives.lua:57,140,177,285-289; "
                    "game/modules/tome/class/interface/Combat.lua:"
                    "1445-1459"
                ),
            }
        ],
    },
    # Phase 11 P11-2 (2026-12-19): the Steamgun Turret's third display argument is
    # ``self:getTalentLevel(self.T_DEPLOY_TURRET)`` formatted ``%0.2f``
    # (game/addons/tome-orcs/tome-orcs/data/talents/steam/turrets.lua:240-242),
    # not a combatTalentWeaponDamage expression.  The old
    # ``10 * {{ctwd|1|1.5}} - 10`` fit only coincides at Deploy Turret levels
    # 0 and 5 (recorded baseline 0.00, reference 5.00).  Emit reviewed
    # variable text and keep the exact dependency + citation in notes.
    "T_STEAMGUN_TURRET:2": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "variable": {
            "text": "a Deploy Turret-level-dependent amount of",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                "turrets.lua:240-242"
            ),
        },
        "notes": [
            {
                "text": (
                    "The displayed Steamgun Mastery is "
                    "self:getTalentLevel(self.T_DEPLOY_TURRET) printed as %0.2f; "
                    "the recorded baseline is 0.00 and the reference Deploy "
                    "Turret level 5 is 5.00.  The recorded "
                    "combatTalentWeaponDamage call only coincides at those "
                    "endpoints, so the expression fit is not used "
                    "(game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                    "turrets.lua:240-242)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                    "turrets.lua:240-242"
                ),
            }
        ],
    },
}

# Phase 11 P11-1 (2026-12-19) source review of static text slots whose engine
# baseline leaks a live-state sentinel or baseline default.  Each row is
# exact-id and baseline-text guarded: foreign ids, kinds, statuses, reasons, or
# baseline values fail closed and keep the old unmarked behavior.  The
# reviewed display text replaces only the slot argument; the precise engine
# behavior and citation stay in notes outside ``desc=``.  ``T_WARD:0`` is a
# reviewed baseline-``None`` keep (``objects.lua:225-233``: no active wards is
# the legitimate default) and therefore has no entry here.
SOURCE_REVIEWED_TEXT: dict[str, dict[str, Any]] = {
    "T_BLOCK:1": {
        "from_baseline": "error!",
        "variable": {
            "text": "equipped shield-dependent bonuses",
            "source": (
                "game/modules/tome/data/talents/misc/objects.lua:277-345"
            ),
        },
        "notes": [
            {
                "text": (
                    "Without a shield, getBlockedTypes returns the sentinel "
                    "\"error!\" and info formats it after Current Bonuses: "
                    "(game/modules/tome/data/talents/misc/objects.lua:277-345; "
                    "return at :294, formatted at :344). With a shield, the "
                    "line lists damage types whose resistance adds 50% block "
                    "value, or \"None\" when none qualify; "
                    "spellplated/reflective/bloodruned shield properties "
                    "append separate bonus sentences "
                    "(game/modules/tome/data/talents/misc/objects.lua:296-345)."
                ),
                "kind": "equipment_state",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/misc/objects.lua:277-345"
                ),
            }
        ],
    },
    "T_CONTINGENCY:2": {
        "from_baseline": "None",
        "variable": {
            "text": "the selected spell",
            "source": (
                "game/modules/tome/data/talents/chronomancy/"
                "chronomancy.lua:151-160"
            ),
        },
        "notes": [
            {
                "text": (
                    "The active Contingency effect stores the selected spell "
                    "and info prints its name; while the sustain is inactive "
                    "the engine prints None "
                    "(game/modules/tome/data/talents/chronomancy/"
                    "chronomancy.lua:151-160)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/chronomancy/"
                    "chronomancy.lua:151-160"
                ),
            }
        ],
    },
    "T_DEFILING_TOUCH:0": {
        "from_baseline": "None",
        "variable": {
            "text": "the active cursed aura",
            "source": (
                "game/modules/tome/data/talents/cursed/cursed-aura.lua:"
                "121-128,259-275"
            ),
        },
        "notes": [
            {
                "text": (
                    "getCursedAuraName returns None when no cursed aura is "
                    "selected, otherwise the active curse effect description; "
                    "info prints that value in the chosen-curse slot "
                    "(game/modules/tome/data/talents/cursed/cursed-aura.lua:"
                    "121-128,259-275)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/cursed/cursed-aura.lua:"
                    "121-128,259-275"
                ),
            }
        ],
    },
    "T_EMPOWER:1": {
        "from_baseline": "None",
        "variable": {
            "text": "the selected spell",
            "source": (
                "game/modules/tome/data/talents/chronomancy/"
                "spellbinding.lua:48-56"
            ),
        },
        "notes": [
            {
                "text": (
                    "The active Empower sustain stores the selected "
                    "chronomancy spell and info prints its name; while the "
                    "sustain is inactive the engine prints None "
                    "(game/modules/tome/data/talents/chronomancy/"
                    "spellbinding.lua:48-56)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/chronomancy/"
                    "spellbinding.lua:48-56"
                ),
            }
        ],
    },
    "T_EXTENSION:1": {
        "from_baseline": "None",
        "variable": {
            "text": "the selected spell",
            "source": (
                "game/modules/tome/data/talents/chronomancy/"
                "spellbinding.lua:85-93"
            ),
        },
        "notes": [
            {
                "text": (
                    "The active Extension sustain stores the selected "
                    "chronomancy spell and info prints its name; while the "
                    "sustain is inactive the engine prints None "
                    "(game/modules/tome/data/talents/chronomancy/"
                    "spellbinding.lua:85-93)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/chronomancy/"
                    "spellbinding.lua:85-93"
                ),
            }
        ],
    },
    "T_GRAND_ORATION:1": {
        "from_baseline": "None",
        "variable": {
            "text": "the selected prophecy",
            "source": (
                "game/addons/tome-cults/tome-cults/data/talents/demented/"
                "doom.lua:324-332"
            ),
        },
        "notes": [
            {
                "text": (
                    "The active Grand Oration sustain stores the selected "
                    "prophecy and info prints its name; while the sustain is "
                    "inactive the engine prints None "
                    "(game/addons/tome-cults/tome-cults/data/talents/demented/"
                    "doom.lua:324-332)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/addons/tome-cults/tome-cults/data/talents/demented/"
                    "doom.lua:324-332"
                ),
            }
        ],
    },
    "T_MATRIX:1": {
        "from_baseline": "None",
        "variable": {
            "text": "the selected spell",
            "source": (
                "game/modules/tome/data/talents/chronomancy/"
                "spellbinding.lua:122-130"
            ),
        },
        "notes": [
            {
                "text": (
                    "The active Matrix sustain stores the selected chronomancy "
                    "spell and info prints its name; while the sustain is "
                    "inactive the engine prints None "
                    "(game/modules/tome/data/talents/chronomancy/"
                    "spellbinding.lua:122-130)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/chronomancy/"
                    "spellbinding.lua:122-130"
                ),
            }
        ],
    },
    "T_QUICKEN:1": {
        "from_baseline": "None",
        "variable": {
            "text": "the selected spell",
            "source": (
                "game/modules/tome/data/talents/chronomancy/"
                "spellbinding.lua:159-167"
            ),
        },
        "notes": [
            {
                "text": (
                    "The active Quicken sustain stores the selected "
                    "chronomancy spell and info prints its name; while the "
                    "sustain is inactive the engine prints None "
                    "(game/modules/tome/data/talents/chronomancy/"
                    "spellbinding.lua:159-167)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/chronomancy/"
                    "spellbinding.lua:159-167"
                ),
            }
        ],
    },
    "T_REVELATION:3": {
        "from_baseline": "None",
        "variable": {
            "text": "the selected prophecy",
            "source": (
                "game/addons/tome-cults/tome-cults/data/talents/demented/"
                "doom.lua:410-423"
            ),
        },
        "notes": [
            {
                "text": (
                    "The active Revelation sustain stores the selected prophecy "
                    "and info prints its name; while the sustain is inactive "
                    "the engine prints None "
                    "(game/addons/tome-cults/tome-cults/data/talents/demented/"
                    "doom.lua:410-423)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/addons/tome-cults/tome-cults/data/talents/demented/"
                    "doom.lua:410-423"
                ),
            }
        ],
    },
    "T_TWIST_FATE:1": {
        "from_baseline": "None",
        "variable": {
            "text": "the held anomaly",
            "source": (
                "game/modules/tome/data/talents/chronomancy/flux.lua:190-209"
            ),
        },
        "notes": [
            {
                "text": (
                    "The active Twist Fate effect stores the held anomaly and "
                    "info prints its name; t_name defaults to None while no "
                    "anomaly is held, and the following info string is the "
                    "held anomaly's description "
                    "(game/modules/tome/data/talents/chronomancy/"
                    "flux.lua:190-209)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/chronomancy/"
                    "flux.lua:190-209"
                ),
            }
        ],
    },
    "T_TWOFOLD_CURSE:1": {
        "from_baseline": "None",
        "variable": {
            "text": "the selected prophecy",
            "source": (
                "game/addons/tome-cults/tome-cults/data/talents/demented/"
                "doom.lua:370-377"
            ),
        },
        "notes": [
            {
                "text": (
                    "The active Twofold Curse sustain stores the selected "
                    "prophecy and info prints its name; while the sustain is "
                    "inactive the engine prints None "
                    "(game/addons/tome-cults/tome-cults/data/talents/demented/"
                    "doom.lua:370-377)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/addons/tome-cults/tome-cults/data/talents/demented/"
                    "doom.lua:370-377"
                ),
            }
        ],
    },
    # P13-1 Throw Bomb damage-type review (2026-12-26).  ``computeDamage``
    # selects the damage type from the active Acid/Lightning/Frost/Fire
    # Infusion (physical when none is active), while info defaults to fire only
    # when no alchemist ammo is equipped (``spells/explosives.lua:44-56,140-147``).
    # The baseline ``fire`` text argument is therefore state-dependent and must
    # not be emitted as an unconditional damage type.
    "T_THROW_BOMB:1": {
        "from_baseline": "fire",
        "variable": {
            "text": "infusion-dependent",
            "source": (
                "game/modules/tome/data/talents/spells/explosives.lua:44-56,"
                "140-147"
            ),
        },
        "notes": [
            {
                "text": (
                    "The damage type is selected by computeDamage from the "
                    "active Acid, Lightning, Frost or Fire Infusion (physical "
                    "otherwise); the baseline fire type is only the no-ammo "
                    "info default "
                    "(game/modules/tome/data/talents/spells/explosives.lua:"
                    "44-56,140-147)."
                ),
                "kind": "equipment_state",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/spells/explosives.lua:"
                    "44-56,140-147"
                ),
            }
        ],
    },
}


def _reviewed_text_slot(
    talent_id: str, slot: Mapping[str, Any]
) -> dict[str, Any] | None:
    """Return the exact reviewed text-slot disposition, or fail closed."""
    slot_id = str(slot.get("slot_id") or "")
    review = SOURCE_REVIEWED_TEXT.get(slot_id)
    if review is None:
        return None
    if slot_id.split(":", 1)[0] != talent_id:
        return None
    if slot.get("kind") != "text" or slot.get("status") != "static":
        return None
    if slot.get("reason_code") or slot.get("reason_detail"):
        return None
    # Text slots carry no recorded call or transform.  Reject any foreign
    # call-shape metadata instead of letting an exact id override it.
    if (
        slot.get("call") is not None
        or slot.get("transform") is not None
        or slot.get("arg_transform") is not None
    ):
        return None
    if slot.get("transform_candidates") not in (None, [], ()):
        return None
    if any(
        slot.get(field) is not None
        for field in ("call_args", "call_args_stable", "call_args_unstable")
    ):
        return None
    expected = review.get("from_baseline")
    mappings = [
        mapping
        for field in ("arg_values", "values")
        for mapping in (slot.get(field),)
        if isinstance(mapping, Mapping)
    ]
    if not mappings or not any("baseline" in mapping for mapping in mappings):
        return None
    if any(
        value != expected
        for mapping in mappings
        for value in mapping.values()
    ):
        return None
    return {
        "slot_id": slot_id,
        "talent_id": talent_id,
        "call": None,
        "transform": [],
        "notes": _notes(slot) + list(review.get("notes") or []),
        "evidence": {
            "baseline": next(
                mapping.get("baseline")
                for mapping in mappings
                if "baseline" in mapping
            )
        },
        "status": "variable",
        "fragment": None,
        "template": None,
        "args": None,
        "literal": None,
        "variable": dict(review["variable"]),
        "source": review["variable"]["source"],
        "reason": None,
    }


def render_slot(talent_id: str, slot: Mapping[str, Any]) -> dict[str, Any] | None:
    """Render one slot as a wiki fragment, or explain why it cannot be."""
    rendered = _render_slot(talent_id, slot)
    if rendered is None:
        return None
    slot_id = str(slot.get("slot_id") or rendered.get("slot_id") or f"{talent_id}:?")
    return _apply_reviewed_parentheses(slot_id, slot, rendered)


def _render_slot(talent_id: str, slot: Mapping[str, Any]) -> dict[str, Any] | None:
    """Render one slot before exact reviewed parenthesization."""
    if slot.get("kind") != "numeric":
        if slot.get("kind") == "text":
            return _reviewed_text_slot(talent_id, slot)
        return None
    slot_id = str(slot.get("slot_id") or f"{talent_id}:?")
    chain = _transform_chain(slot)
    declared = slot.get("transform")
    if isinstance(declared, str):
        declared = [declared]
    base = {
        "slot_id": slot_id,
        "talent_id": talent_id,
        "call": slot.get("call"),
        "transform": list(declared or []),
        "notes": _notes(slot),
        "evidence": {
            key: (slot.get("arg_values") or {}).get(key)
            for key in ("effective-1", "effective-3", "effective-5", "baseline")
        },
    }
    # The 14 trap-effectiveness slots are a closed, reviewed set.  The generic
    # renderer cannot fit them (``trap_effectiveness`` is a talent-local helper,
    # traps.lua:102-105), so map the exact slot id to its source local term.
    # Unknown ids keep the old reason and never reach the template.
    trap = _trap_slot(talent_id, slot)
    if trap is not None:
        trap_notes = trap.get("notes")
        result = {**base, **trap}
        if trap_notes:
            result["notes"] = base["notes"] + list(trap_notes)
        return result
    notation = _reviewed_notation(slot_id, slot, base)
    if notation is not None:
        return notation
    # F3 hard tail (2026-12-13).  Both rows start ``correlated`` in the
    # discovery grid, but the generic path cannot display them: the anomaly
    # slot is the closed stubbed-randomness set ``xexpr`` already names
    # (xexpr.py:92-106), and the Shaloren call arguments are unstable, which
    # the generic path reports as ``unsupported`` (wiki.py:2015-2023).
    # Supply the reviewed guard reason only for those exact shapes; every
    # other correlated slot keeps its old path.
    reviewed_correlated = False
    reviewed_reason = None
    if (
        slot.get("status") == "correlated"
        and not (slot.get("reason_code") or slot.get("reason_detail"))
    ):
        anomaly = SOURCE_REVIEWED_VARIABLE.get(slot_id)
        exact_review = SOURCE_REVIEWED_EXACT_LITERALS.get(slot_id)
        cohort_carrier = (
            SOURCE_REVIEWED_COHORT_V2_CARRIERS.get(slot_id)
            or SOURCE_REVIEWED_COHORT_V3_CARRIERS.get(slot_id)
            or SOURCE_REVIEWED_COHORT_V4_CARRIERS.get(slot_id)
            or SOURCE_REVIEWED_COHORT_V5_CARRIERS.get(slot_id)
            or SOURCE_REVIEWED_COHORT_V5_SPECIAL_CARRIERS.get(slot_id)
            or SOURCE_REVIEWED_COHORT_V6_CARRIERS.get(slot_id)
        )
        special_carrier = SOURCE_REVIEWED_COHORT_V4_SPECIAL_CARRIERS.get(slot_id)
        static_review = SOURCE_PROVEN_STATIC.get(slot_id)
        call_fn = str((slot.get("call") or {}).get("fn") or "")
        # A correlated unsupported ``rescaleDamage`` slot cannot render a
        # template, but its reviewed variable row still applies when the exact
        # id's guard names ``unsupported``; other correlated calls fail closed.
        correlated_variable = SOURCE_REVIEWED_VARIABLE.get(slot_id)
        correlated_variable_reason = (
            correlated_variable.get("from_reason")
            if correlated_variable is not None
            else None
        )
        correlated_variable_guards = (
            correlated_variable_reason
            if isinstance(correlated_variable_reason, (list, tuple, set))
            else (correlated_variable_reason,)
        )
        if (
            correlated_variable is not None
            and call_fn == "rescaleDamage"
            and (slot.get("call") or {}).get("kind") == "primitive"
            and correlated_variable.get("call_fn", "rescaleDamage")
            == "rescaleDamage"
            and "unsupported" in correlated_variable_guards
        ):
            reviewed_reason = "unsupported"
            reviewed_correlated = True
        elif (
            # P10-3 / D3: ``T_THROWING_KNIVES:10`` is a correlated
            # ``rescaleCombatStats`` primitive whose reviewed variable row
            # carries the live accuracy formula.  Only the exact id, call
            # function, and primitive shape reach it; foreign calls fail
            # closed.
            correlated_variable is not None
            and call_fn == "rescaleCombatStats"
            and (slot.get("call") or {}).get("kind") == "primitive"
            and correlated_variable.get("call_fn") == "rescaleCombatStats"
            and "unsupported" in correlated_variable_guards
        ):
            reviewed_reason = "unsupported"
            reviewed_correlated = True
        elif (
            # P9-6: correlated ``combatScale`` primitives whose free-text x
            # leaves the generic renderer at ``needs_manual/unverified_x``
            # still reach their reviewed variable rows through the exact id
            # and ``unverified_x`` guard; foreign call shapes fail closed.
            correlated_variable is not None
            and call_fn == "combatScale"
            and (slot.get("call") or {}).get("kind") == "primitive"
            and "unverified_x" in correlated_variable_guards
        ):
            reviewed_reason = "unverified_x"
            reviewed_correlated = True
        elif (
            anomaly is not None
            and anomaly.get("from_reason") == "stubbed_randomness"
            and slot_id in xexpr_module.STUBBED_RANDOMNESS_X_SLOTS
            and call_fn in ("combatScale", "combatLimit")
        ):
            reviewed_reason = "stubbed_randomness"
            reviewed_correlated = True
        elif exact_review is not None and call_fn == "combatStatScale":
            from_reason = exact_review.get("from_reason")
            guards = (
                from_reason
                if isinstance(from_reason, (list, tuple, set))
                else (from_reason,)
            )
            if "unsupported" in guards:
                reviewed_reason = "unsupported"
                reviewed_correlated = True
        elif (
            exact_review is not None
            and call_fn == "combatTalentWeaponDamage"
            and slot.get("call_args_stable") is False
        ):
            from_reason = exact_review.get("from_reason")
            guards = (
                from_reason
                if isinstance(from_reason, (list, tuple, set))
                else (from_reason,)
            )
            if "call arguments differ between discovery contexts" in guards:
                reviewed_reason = (
                    "call arguments differ between discovery contexts"
                )
                reviewed_correlated = True
        elif (
            exact_review is not None
            and call_fn == "combatScale"
            and exact_review.get("call_fn", "combatScale") == "combatScale"
            and slot.get("call_args_stable") is False
        ):
            from_reason = exact_review.get("from_reason")
            guards = (
                from_reason
                if isinstance(from_reason, (list, tuple, set))
                else (from_reason,)
            )
            if "unverified_x" in guards:
                reviewed_reason = "unverified_x"
                reviewed_correlated = True
        elif (
            exact_review is not None
            and call_fn == "combatLimit"
            and exact_review.get("call_fn") == "combatLimit"
            and slot.get("call_args_stable") is False
        ):
            from_reason = exact_review.get("from_reason")
            guards = (
                from_reason
                if isinstance(from_reason, (list, tuple, set))
                else (from_reason,)
            )
            if "unverified_x" in guards:
                reviewed_reason = "unverified_x"
                reviewed_correlated = True
        elif (
            exact_review is not None
            and call_fn == "getTalentRadius"
            and exact_review.get("call_fn") == "getTalentRadius"
            and (slot.get("call") or {}).get("kind") == "observation"
        ):
            from_reason = exact_review.get("from_reason")
            guards = (
                from_reason
                if isinstance(from_reason, (list, tuple, set))
                else (from_reason,)
            )
            if "unsupported" in guards:
                reviewed_reason = "unsupported"
                reviewed_correlated = True
        elif (
            # P10-1 / D2: ``T_GLYPHS:10`` is a correlated ``getTalentRange``
            # observation mis-correlated from the talent range (10) rather than
            # the source ``getTwilightKnockback`` (1)
            # (glyphs.lua:32,62,343,353,357).  Only the exact id and
            # observation call shape reach its reviewed literal; foreign calls
            # fail closed.
            exact_review is not None
            and call_fn == "getTalentRange"
            and exact_review.get("call_fn") == "getTalentRange"
            and (slot.get("call") or {}).get("kind") == "observation"
        ):
            from_reason = exact_review.get("from_reason")
            guards = (
                from_reason
                if isinstance(from_reason, (list, tuple, set))
                else (from_reason,)
            )
            if "unsupported" in guards:
                reviewed_reason = "unsupported"
                reviewed_correlated = True
        elif (
            special_carrier is not None
            and call_fn == "getTalentRadius"
            and (slot.get("call") or {}).get("kind") == "observation"
        ):
            from_reason = special_carrier.get("from_reason")
            guards = (
                from_reason
                if isinstance(from_reason, (list, tuple, set))
                else (from_reason,)
            )
            if "unsupported" in guards:
                reviewed_reason = "unsupported"
                reviewed_correlated = True
        elif (
            # P9-1: the three summon Constitution slots are correlated
            # ``getTalentMastery`` observations that mis-correlate the static
            # ``con = 10`` from ``incStats`` (summon-distance.lua:423,490,495,
            # 666,734,739; summon-utility.lua:251-257,322,327).  Only the exact
            # id and observation shape resolve to the reviewed unsupported
            # static reason; every other correlated call keeps its old path.
            static_review is not None
            and call_fn == "getTalentMastery"
            and (slot.get("call") or {}).get("kind") == "observation"
        ):
            from_reason = static_review.get("from_reason")
            guards = (
                from_reason
                if isinstance(from_reason, (list, tuple, set))
                else (from_reason,)
            )
            if "unsupported" in guards:
                reviewed_reason = "unsupported"
                reviewed_correlated = True
        elif (
            # P10-3 / D3: ``T_THROWING_KNIVES:13`` is a correlated
            # ``getTalentMastery`` observation that mis-correlates the
            # displayed ``+10`` crit chance; the reviewed variable row carries
            # the live combatCrit(knives) formula.  Only the exact id and
            # observation call shape reach it; foreign calls fail closed.
            correlated_variable is not None
            and call_fn == "getTalentMastery"
            and (slot.get("call") or {}).get("kind") == "observation"
            and correlated_variable.get("call_fn") == "getTalentMastery"
            and "unsupported" in correlated_variable_guards
        ):
            reviewed_reason = "unsupported"
            reviewed_correlated = True
        elif (
            # P9-2: ``T_SKIRMISHER_THROAT_SMASHER:1`` is a correlated
            # ``combatScale`` primitive whose free-text ``x`` (range=1) leaves
            # the generic renderer at ``needs_manual/unverified_x``.  Only the
            # exact id plus its reviewed ``unverified_x`` reason may reach the
            # static literal; every other call shape fails closed.
            static_review is not None
            and call_fn == "combatScale"
            and (slot.get("call") or {}).get("kind") == "primitive"
        ):
            from_reason = static_review.get("from_reason")
            guards = (
                from_reason
                if isinstance(from_reason, (list, tuple, set))
                else (from_reason,)
            )
            if "unverified_x" in guards:
                reviewed_reason = "unverified_x"
                reviewed_correlated = True
        elif (
            cohort_carrier is not None
            and call_fn in ("combatScale", "combatLimit")
            and slot.get("call_args_stable") is False
        ):
            from_reason = cohort_carrier.get("from_reason")
            guards = (
                from_reason
                if isinstance(from_reason, (list, tuple, set))
                else (from_reason,)
            )
            for candidate_reason in ("no_source_candidate", "unverified_x"):
                if candidate_reason in guards:
                    reviewed_reason = candidate_reason
                    reviewed_correlated = True
                    break
    if slot.get("status") != "correlated" or reviewed_correlated:
        reason = slot.get("reason_code") or slot.get("reason_detail")
        if reviewed_correlated:
            reason = reviewed_reason
        conditional_review = SOURCE_REVIEWED_CONDITIONAL.get(slot_id)
        if conditional_review is not None:
            from_reason = conditional_review.get(
                "from_reason", "conditional_value"
            )
            guards = (
                from_reason
                if isinstance(from_reason, (list, tuple, set))
                else (from_reason,)
            )
        else:
            guards = ()
        if conditional_review is not None and reason in guards:
            literal = conditional_review.get("literal")
            if literal is None:
                return {
                    **base,
                    "status": "no_annotation",
                    "fragment": None,
                    "template": None,
                    "args": None,
                    "reason": conditional_review["reason"],
                    "reason_detail": conditional_review.get("detail"),
                }
            return {
                **base,
                "status": LITERAL_STATUS,
                "fragment": None,
                "template": None,
                "args": None,
                "literal": dict(literal),
                "notes": _merge_review_notes(base, conditional_review),
                "reason": None,
            }
        exact_review = SOURCE_REVIEWED_EXACT_LITERALS.get(slot_id)
        if exact_review is not None:
            from_reason = exact_review.get("from_reason", "conditional_value")
            guards = (
                from_reason
                if isinstance(from_reason, (list, tuple, set))
                else (from_reason,)
            )
            if reason in guards:
                literal = exact_review.get("literal")
                if literal is not None and _literal_evidence_ok(slot, exact_review):
                    return {
                        **base,
                        "status": LITERAL_STATUS,
                        "fragment": None,
                        "template": None,
                        "args": None,
                        "literal": dict(literal),
                        "notes": _merge_review_notes(base, exact_review),
                        "reason": None,
                    }
        composite_review = SOURCE_REVIEWED_COMPOSITE_LITERALS.get(slot_id)
        if composite_review is not None:
            from_reason = composite_review.get("from_reason", "conditional_value")
            guards = (
                from_reason
                if isinstance(from_reason, (list, tuple, set))
                else (from_reason,)
            )
            if reason in guards:
                literal = composite_review.get("literal")
                if literal is not None:
                    return {
                        **base,
                        "status": LITERAL_STATUS,
                        "fragment": None,
                        "template": None,
                        "args": None,
                        "literal": dict(literal),
                        "notes": _merge_review_notes(base, composite_review),
                        "reason": None,
                    }
        carrier_review = SOURCE_REVIEWED_CARRIERS.get(slot_id)
        if carrier_review is not None:
            from_reason = carrier_review.get("from_reason")
            guards = (
                from_reason
                if isinstance(from_reason, (list, tuple, set))
                else (from_reason,)
            )
            if reason in guards:
                return {
                    **base,
                    "status": "ok",
                    "fragment": carrier_review["fragment"],
                    "template": carrier_review["template"],
                    "args": list(carrier_review["args"]),
                    "rounding": carrier_review["rounding"],
                    "source": carrier_review["source"],
                    "reason": None,
                }
        composite_carrier = SOURCE_REVIEWED_COMPOSITE_CARRIERS.get(slot_id)
        if composite_carrier is not None:
            from_reason = composite_carrier.get("from_reason")
            guards = (
                from_reason
                if isinstance(from_reason, (list, tuple, set))
                else (from_reason,)
            )
            if reason in guards:
                return {
                    **base,
                    "status": "ok",
                    "fragment": composite_carrier["fragment"],
                    "template": composite_carrier["template"],
                    "args": list(composite_carrier["args"]),
                    "rounding": composite_carrier["rounding"],
                    "source": composite_carrier["source"],
                    "reason": None,
                }
        nested_carrier = SOURCE_REVIEWED_NESTED_CARRIERS.get(slot_id)
        if nested_carrier is not None:
            from_reason = nested_carrier.get("from_reason")
            guards = (
                from_reason
                if isinstance(from_reason, (list, tuple, set))
                else (from_reason,)
            )
            if reason in guards:
                template = nested_carrier["template"]
                args = nested_carrier["args"]
                return {
                    **base,
                    "status": "ok",
                    "fragment": nested_carrier["fragment"],
                    "template": (
                        list(template) if isinstance(template, list) else template
                    ),
                    "args": [
                        list(item) if isinstance(item, list) else item for item in args
                    ],
                    "rounding": nested_carrier["rounding"],
                    "source": nested_carrier["source"],
                    "reason": None,
                }
        pm_extension_carrier = SOURCE_REVIEWED_PM_EXTENSION_CARRIERS.get(slot_id)
        if pm_extension_carrier is not None:
            from_reason = pm_extension_carrier.get("from_reason")
            guards = (
                from_reason
                if isinstance(from_reason, (list, tuple, set))
                else (from_reason,)
            )
            if reason in guards:
                return {
                    **base,
                    "status": "ok",
                    "fragment": pm_extension_carrier["fragment"],
                    "template": pm_extension_carrier["template"],
                    "args": list(pm_extension_carrier["args"]),
                    "rounding": pm_extension_carrier["rounding"],
                    "source": pm_extension_carrier["source"],
                    "notes": base["notes"]
                    + list(pm_extension_carrier.get("notes") or []),
                    "reason": None,
                }
        cts_carrier = SOURCE_REVIEWED_CTS_CARRIERS.get(slot_id)
        if cts_carrier is not None:
            from_reason = cts_carrier.get("from_reason")
            guards = (
                from_reason
                if isinstance(from_reason, (list, tuple, set))
                else (from_reason,)
            )
            if reason in guards:
                template = cts_carrier["template"]
                args = cts_carrier["args"]
                return {
                    **base,
                    "status": "ok",
                    "fragment": cts_carrier["fragment"],
                    "template": (
                        list(template) if isinstance(template, list) else template
                    ),
                    "args": [
                        list(item) if isinstance(item, list) else item for item in args
                    ],
                    "rounding": cts_carrier["rounding"],
                    "source": cts_carrier["source"],
                    "reason": None,
                }
        f2c_carrier = SOURCE_REVIEWED_F2C_CARRIERS.get(slot_id)
        if f2c_carrier is not None:
            from_reason = f2c_carrier.get("from_reason")
            guards = (
                from_reason
                if isinstance(from_reason, (list, tuple, set))
                else (from_reason,)
            )
            if reason in guards:
                template = f2c_carrier["template"]
                args = f2c_carrier["args"]
                return {
                    **base,
                    "status": "ok",
                    "fragment": f2c_carrier["fragment"],
                    "template": (
                        list(template) if isinstance(template, list) else template
                    ),
                    "args": [
                        list(item) if isinstance(item, list) else item for item in args
                    ],
                    "rounding": f2c_carrier["rounding"],
                    "source": f2c_carrier["source"],
                    "notes": base["notes"]
                    + list(f2c_carrier.get("notes") or []),
                    "reason": None,
                }
        cohort_carrier = (
            SOURCE_REVIEWED_COHORT_V2_CARRIERS.get(slot_id)
            or SOURCE_REVIEWED_COHORT_V3_CARRIERS.get(slot_id)
            or SOURCE_REVIEWED_COHORT_V4_CARRIERS.get(slot_id)
            or SOURCE_REVIEWED_COHORT_V4_SPECIAL_CARRIERS.get(slot_id)
            or SOURCE_REVIEWED_COHORT_V5_CARRIERS.get(slot_id)
            or SOURCE_REVIEWED_COHORT_V5_SPECIAL_CARRIERS.get(slot_id)
            or SOURCE_REVIEWED_COHORT_V6_CARRIERS.get(slot_id)
        )
        if cohort_carrier is not None:
            from_reason = cohort_carrier.get("from_reason")
            guards = (
                from_reason
                if isinstance(from_reason, (list, tuple, set))
                else (from_reason,)
            )
            if reason in guards:
                template = cohort_carrier["template"]
                args = cohort_carrier["args"]
                return {
                    **base,
                    "status": "ok",
                    "fragment": cohort_carrier["fragment"],
                    "template": (
                        list(template) if isinstance(template, list) else template
                    ),
                    "args": [
                        list(item) if isinstance(item, list) else item for item in args
                    ],
                    "rounding": cohort_carrier["rounding"],
                    "source": cohort_carrier["source"],
                    "notes": base["notes"]
                    + list(cohort_carrier.get("notes") or []),
                    "reason": None,
                }
        expression_carrier = SOURCE_REVIEWED_EXPRESSION_CARRIERS.get(slot_id)
        if expression_carrier is not None:
            from_reason = expression_carrier.get("from_reason")
            guards = (
                from_reason
                if isinstance(from_reason, (list, tuple, set))
                else (from_reason,)
            )
            if reason in guards:
                return {
                    **base,
                    "status": "ok",
                    "fragment": expression_carrier["fragment"],
                    "template": expression_carrier["template"],
                    "args": list(expression_carrier["args"]),
                    "rounding": expression_carrier["rounding"],
                    "source": expression_carrier["source"],
                    "notes": base["notes"]
                    + list(expression_carrier.get("notes") or []),
                    "reason": None,
                }
        # ``SOURCE_PROVEN_STATIC`` reclassifies an ``assumed_static`` slot to
        # its precise dynamic reason (``equipment_state`` / ``state_dependent``)
        # without a fragment.  The F2d guard runs against that resolved reason,
        # so those seven rows match while a literal static review still wins.
        variable_reason = reason
        static_review = SOURCE_PROVEN_STATIC.get(slot_id)
        if (
            static_review is not None
            and reason == "assumed_static"
            and static_review.get("literal") is None
        ):
            variable_reason = static_review.get("reason")
        variable_review = SOURCE_REVIEWED_VARIABLE.get(slot_id)
        if variable_review is not None:
            from_reason = variable_review.get("from_reason")
            guards = (
                from_reason
                if isinstance(from_reason, (list, tuple, set))
                else (from_reason,)
            )
            if variable_reason in guards:
                return {
                    **base,
                    "status": "variable",
                    "fragment": None,
                    "template": None,
                    "args": None,
                    "literal": None,
                    "variable": dict(variable_review["variable"]),
                    "source": variable_review["variable"]["source"],
                    "notes": base["notes"]
                    + list(variable_review.get("notes") or []),
                    "reason": None,
                }
        sqrt_review = SOURCE_REVIEWED_SQRT.get(slot_id)
        if sqrt_review is not None:
            literal = sqrt_review.get("literal")
            if literal is not None:
                return {
                    **base,
                    "status": LITERAL_STATUS,
                    "fragment": None,
                    "template": None,
                    "args": None,
                    "literal": dict(literal),
                    "notes": _merge_review_notes(base, sqrt_review),
                    "reason": None,
                }
            return {
                **base,
                "status": "no_annotation",
                "fragment": None,
                "template": None,
                "args": None,
                "reason": sqrt_review["reason"],
                "reason_detail": sqrt_review.get("detail"),
            }
        review = SOURCE_PROVEN_STATIC.get(slot_id)
        if review is not None:
            from_reason = review.get("from_reason", "assumed_static")
            guards = (
                from_reason
                if isinstance(from_reason, (list, tuple, set))
                else (from_reason,)
            )
            if reason in guards:
                literal = review.get("literal")
                if literal is not None:
                    return {
                        **base,
                        "status": LITERAL_STATUS,
                        "fragment": None,
                        "template": None,
                        "args": None,
                        "literal": dict(literal),
                        "notes": _merge_review_notes(base, review),
                        "reason": None,
                    }
                return {
                    **base,
                    "status": "no_annotation",
                    "fragment": None,
                    "template": None,
                    "args": None,
                    "reason": review["reason"],
                    "reason_detail": review.get("detail"),
                }
        return {
            **base,
            "status": "no_annotation",
            "fragment": None,
            "template": None,
            "args": None,
            "reason": reason,
        }

    call = slot.get("call") or {}
    fn = str(call.get("fn") or "")
    rounding = _rounding_claim(chain)

    if call.get("kind") == "observation":
        if fn in ("getTalentLevel", "getTalentLevelRaw"):
            measured = _range_from_values(slot, fn)
            if measured is None:
                return {
                    **base,
                    "status": "needs_manual",
                    "fragment": None,
                    "template": "gtl",
                    "args": None,
                    "reason": "no measured talent-level endpoints",
                }
            params = [measured[0], measured[1]]
            if fn == "getTalentLevelRaw":
                params.append("raw")
            # Raw endpoints are pre-transform, so fold the recorded unit
            # wrapper into them exactly like the primitive templates do.  The
            # effective axis is already recorded post-transform
            # (``getTalentLevel`` applies mastery, ActorTalents.lua:913), so it
            # must not be folded a second time.
            fold_chain = chain if fn == "getTalentLevelRaw" else ["identity"]
            folded, fragment = _compose_fragment("gtl", params, fold_chain)
            return {
                **base,
                "status": "ok",
                "template": "gtl",
                "args": folded,
                "fragment": fragment,
                "rounding": rounding,
            }
        return {
            **base,
            "status": "unsupported",
            "fragment": None,
            "template": None,
            "args": None,
            "reason": f"no wiki template for observation {fn}",
        }

    template = TEMPLATE_BY_FN.get(fn)
    if template is None:
        return {
            **base,
            "status": "unsupported",
            "fragment": None,
            "template": None,
            "args": None,
            "reason": f"no wiki template for {fn}",
        }
    if not _template_args_usable(slot, template):
        return {
            **base,
            "status": "unsupported",
            "fragment": None,
            "template": template,
            "args": None,
            "reason": "call arguments differ between discovery contexts",
        }

    params, manual, reason = _render_args(template, slot)
    if params is None:
        return {
            **base,
            "status": "needs_manual",
            "fragment": None,
            "template": template,
            "args": None,
            "reason": reason,
        }

    # Fold only pure unit conversions, and only where the parameters are the
    # displayed value.  A one-step claim keeps the original path; a short chain
    # records its rounding and renders the remaining arithmetic visibly.
    if len(chain) == 1:
        folded = list(params)
        for unit, factor in UNIT_FACTORS.items():
            if chain[0] == unit:
                folded = _fold_unit(template, folded, factor)
                break
        fragment = _template_call(template, folded)
        wrapper = _wrapper(chain[0])
        if wrapper is not None:
            fragment = _apply_wrapper(fragment, *wrapper)
    else:
        folded, fragment = _compose_fragment(template, params, chain)

    result = {
        **base,
        "status": "needs_manual" if manual else "ok",
        "template": template,
        "args": folded,
        "fragment": fragment,
        "rounding": rounding,
    }
    if manual:
        result["manual_fields"] = manual
        result["reason"] = reason or "template requires a free-text field"
    return result


# ---------------------------------------------------------------------------
# Trap effectiveness template (A6, approved 2026-12-10)
#
# ``trap_effectiveness`` (traps.lua:102-105) is
#
#     (1 + getTrapMastery/100) * combatStatScale(stat, 1, 5)
#
# where ``getTrapMastery`` is ``combatTalentScale`` over the controlling
# mastery talent (Trap Mastery ``traps.lua:564`` or Trap Priming ``:777``).
# The wiki template covers that helper only.  The talent-local linear term
# (``20 + 10 * effectiveness`` and friends) stays visible around the fragment,
# like every other transform, because three of the fourteen slots divide the
# base by 3 or 10 before display.  Folding it into template parameters would
# force fractional coefficients onto those three slots.
#
# ``trap`` is deliberately absent from ``TEMPLATE_BY_FN``: no recorded call
# maps to it, so ``render_slot`` can never emit it for an ordinary slot.
TRAP_TEMPLATE = "trap"
TRAP_EFFECTIVENESS_SOURCE = (
    "game/modules/tome/data/talents/cunning/traps.lua:102-105"
)


def _trap_failure(reason: str) -> dict[str, Any]:
    return {
        "status": "no_annotation",
        "template": None,
        "args": None,
        "fragment": None,
        "reason": reason,
        "source": TRAP_EFFECTIVENESS_SOURCE,
    }


def _trap_number(value: Any, field: str) -> tuple[float | None, str | None]:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None, f"{field} is not a number"
    number = float(value)
    if not math.isfinite(number):
        return None, f"{field} is not finite"
    return number, None


def _trap_rounding(value: Any) -> tuple[str | list[str] | None, str | None]:
    if value is None:
        return None, None
    if isinstance(value, str):
        ops: list[Any] = [value]
    elif isinstance(value, (list, tuple)):
        ops = list(value)
    else:
        return None, "rounding must be a string or a list"
    if not ops:
        return None, "rounding is empty"
    for op in ops:
        if not isinstance(op, str) or op not in ROUNDING:
            return None, f"rounding {op!r} is not one of {', '.join(ROUNDING)}"
    return (ops[0] if len(ops) == 1 else ops), None


def render_trap_fragment(
    mastery_low: Any,
    mastery_high: Any,
    stat: Any,
    coefficient: Any = 1,
    offset: Any = 0,
    divisor: Any = 1,
    rounding: Any = None,
    mode: Any = None,
    parenthesize: bool = True,
) -> dict[str, Any]:
    """Render one trap-effectiveness value against the ``trap`` template.

    ``mastery_low``/``mastery_high`` are the ``getTrapMastery`` endpoints (the
    values at mastery levels 1 and 5: 25/100 for Trap Mastery, 12/60 for Trap
    Priming) and ``stat`` is the engine stat name (``cun`` for all fourteen
    in-scope slots).  The template is ``{{trap|low|high|Stat}}``; the local
    linear term is composed here so every slot spelling stays canonical::

        (offset + coefficient * {{trap|...}}) / divisor

    ``divisor`` is display arithmetic, not a template parameter.  Three slots
    divide the base by 3 or 10 (``traps.lua:1543,1638,2214``); keeping the
    division visible avoids fractional coefficients.  Rounding is recorded but
    not rendered, as on every other template.

    ``mode="duration"`` selects the optional fourth parameter for the one
    non-linear slot: ``{{trap|low|high|Stat|duration}}``.  The template renders
    ``1 + floor(2 * sqrt((1 + low/100) * stat))`` over the same effectiveness
    range (``traps.lua:1192``).  Duration mode accepts no local term: any
    coefficient, offset, divisor, or rounding is rejected so the slot stays
    exact.

    Any missing or invalid parameter returns ``no_annotation`` with a precise
    reason and no fragment.  This function never guesses an endpoint.
    """
    low, reason = _trap_number(mastery_low, "mastery_low")
    if reason is not None:
        return _trap_failure(reason)
    high, reason = _trap_number(mastery_high, "mastery_high")
    if reason is not None:
        return _trap_failure(reason)
    if low <= 0 or high <= 0:
        return _trap_failure("mastery endpoints must be positive")
    if low >= high:
        return _trap_failure("mastery_low must be below mastery_high")
    if not isinstance(stat, str) or not stat.strip():
        return _trap_failure("stat is missing")
    label = expr_module.STAT_LABELS.get(stat.strip().lower())
    if label is None:
        return _trap_failure(f"unknown stat {stat!r}")
    mode_value: str | None = None
    if mode is not None:
        if not isinstance(mode, str) or mode.strip().lower() != "duration":
            return _trap_failure(f"unknown trap mode {mode!r}")
        mode_value = "duration"
    coefficient_value, reason = _trap_number(coefficient, "coefficient")
    if reason is not None:
        return _trap_failure(reason)
    if coefficient_value <= 0:
        return _trap_failure("coefficient must be positive")
    offset_value, reason = _trap_number(offset, "offset")
    if reason is not None:
        return _trap_failure(reason)
    divisor_value, reason = _trap_number(divisor, "divisor")
    if reason is not None:
        return _trap_failure(reason)
    if divisor_value <= 0:
        return _trap_failure("divisor must be positive")
    rounding_value, reason = _trap_rounding(rounding)
    if reason is not None:
        return _trap_failure(reason)

    if mode_value == "duration":
        if (
            coefficient_value != 1
            or offset_value != 0
            or divisor_value != 1
            or rounding_value is not None
        ):
            return _trap_failure(
                "duration mode accepts no local coefficient, offset, divisor, "
                "or rounding"
            )
        args = [_num(low), _num(high), label, "duration"]
        return {
            "status": "ok",
            "template": TRAP_TEMPLATE,
            "args": args,
            "fragment": _template_call(TRAP_TEMPLATE, args),
            "rounding": None,
            "local": {"coefficient": 1.0, "offset": 0.0, "divisor": 1.0},
            "source": TRAP_EFFECTIVENESS_SOURCE,
        }

    args = [_num(low), _num(high), label]
    call = _template_call(TRAP_TEMPLATE, args)
    term = call if coefficient_value == 1 else f"{call} * {_num(coefficient_value)}"
    if offset_value == 0:
        body = term
    elif offset_value > 0:
        body = f"{_num(offset_value)} + {term}"
    else:
        body = f"{term} - {_num(-offset_value)}"
    if divisor_value != 1:
        if offset_value == 0 and coefficient_value == 1:
            fragment = f"({call} / {_num(divisor_value)})"
        else:
            fragment = f"(({body}) / {_num(divisor_value)})"
    elif offset_value == 0 and coefficient_value == 1:
        fragment = call
    elif parenthesize:
        fragment = f"({body})"
    else:
        fragment = body
    return {
        "status": "ok",
        "template": TRAP_TEMPLATE,
        "args": args,
        "fragment": fragment,
        "rounding": rounding_value,
        "local": {
            "coefficient": coefficient_value,
            "offset": offset_value,
            "divisor": divisor_value,
        },
        "source": TRAP_EFFECTIVENESS_SOURCE,
    }


# A4-TRAP (2026-12-10): the 13 linear trap-effectiveness slots recovered from
# the closed 14-slot set.  Each entry is the exact local term around
# ``{{trap|25|100|Cun}}`` from 1.7.6 ``game/modules/tome/data/talents/cunning/
# traps.lua``.  ``source`` cites the ``getDamage``/``getPower`` line that applies
# the coefficient and offset; ``display_source`` cites the ``tformat`` line for
# the three slots whose displayed value divides the base.  The mapping is
# deliberately exact: an id not listed here cannot select the template.
TRAP_SLOTS: dict[str, dict[str, Any]] = {
    "T_SPRINGRAZOR_TRAP:0": {
        "mastery_low": 25,
        "mastery_high": 100,
        "stat": "cun",
        "coefficient": 25,
        "offset": 0,
        "divisor": 1,
        "rounding": None,
        "source": "game/modules/tome/data/talents/cunning/traps.lua:873",
    },
    "T_SPRINGRAZOR_TRAP:1": {
        "mastery_low": 25,
        "mastery_high": 100,
        "stat": "cun",
        "coefficient": 3,
        "offset": 0,
        "divisor": 1,
        "rounding": "floor",
        "source": "game/modules/tome/data/talents/cunning/traps.lua:875",
    },
    "T_BEAR_TRAP:0": {
        "mastery_low": 25,
        "mastery_high": 100,
        "stat": "cun",
        "coefficient": 10,
        "offset": 20,
        "divisor": 1,
        "rounding": None,
        "source": "game/modules/tome/data/talents/cunning/traps.lua:951",
    },
    "T_BEAR_TRAP:1": {
        "mastery_low": 25,
        "mastery_high": 100,
        "stat": "cun",
        "coefficient": 10,
        "offset": 20,
        "divisor": 1,
        "rounding": None,
        "source": "game/modules/tome/data/talents/cunning/traps.lua:951",
    },
    "T_DRAGONSFIRE_TRAP:0": {
        "mastery_low": 25,
        "mastery_high": 100,
        "stat": "cun",
        "coefficient": 18,
        "offset": 10,
        "divisor": 3,
        "rounding": None,
        "source": "game/modules/tome/data/talents/cunning/traps.lua:1576",
        "display_source": "game/modules/tome/data/talents/cunning/traps.lua:1639",
    },
    "T_DRAGONSFIRE_TRAP:1": {
        "mastery_low": 25,
        "mastery_high": 100,
        "stat": "cun",
        "coefficient": 18,
        "offset": 10,
        "divisor": 2,
        "rounding": None,
        "source": "game/modules/tome/data/talents/cunning/traps.lua:1576",
        "display_source": "game/modules/tome/data/talents/cunning/traps.lua:1639",
    },
    "T_EXPLOSION_TRAP:0": {
        "mastery_low": 25,
        "mastery_high": 100,
        "stat": "cun",
        "coefficient": 35,
        "offset": 30,
        "divisor": 1,
        "rounding": None,
        "source": "game/modules/tome/data/talents/cunning/traps.lua:1984",
    },
    "T_FLASH_BANG_TRAP:0": {
        "mastery_low": 25,
        "mastery_high": 100,
        "stat": "cun",
        "coefficient": 25,
        "offset": 25,
        "divisor": 1,
        "rounding": None,
        "source": "game/modules/tome/data/talents/cunning/traps.lua:1193",
    },
    "T_FREEZING_TRAP:0": {
        "mastery_low": 25,
        "mastery_high": 100,
        "stat": "cun",
        "coefficient": 15,
        "offset": 10,
        "divisor": 1,
        "rounding": None,
        "source": "game/modules/tome/data/talents/cunning/traps.lua:1486",
    },
    "T_FREEZING_TRAP:1": {
        "mastery_low": 25,
        "mastery_high": 100,
        "stat": "cun",
        "coefficient": 15,
        "offset": 10,
        "divisor": 3,
        "rounding": None,
        "source": "game/modules/tome/data/talents/cunning/traps.lua:1486",
        "display_source": "game/modules/tome/data/talents/cunning/traps.lua:1544",
    },
    "T_NIGHTSHADE_TRAP:0": {
        "mastery_low": 25,
        "mastery_high": 100,
        "stat": "cun",
        "coefficient": 35,
        "offset": 20,
        "divisor": 1,
        "rounding": None,
        "source": "game/modules/tome/data/talents/cunning/traps.lua:2175",
    },
    "T_NIGHTSHADE_TRAP:1": {
        "mastery_low": 25,
        "mastery_high": 100,
        "stat": "cun",
        "coefficient": 35,
        "offset": 20,
        "divisor": 10,
        "rounding": None,
        "source": "game/modules/tome/data/talents/cunning/traps.lua:2175",
        "display_source": "game/modules/tome/data/talents/cunning/traps.lua:2216",
    },
    "T_POISON_GAS_TRAP:0": {
        "mastery_low": 25,
        "mastery_high": 100,
        "stat": "cun",
        "coefficient": 25,
        "offset": 10,
        "divisor": 1,
        "rounding": None,
        # The engine sentence already wraps this slot in parentheses
        # (``(%0.2f nature damage over 5 turns)``); adding another wrapper at
        # render time produces ``((...))``.
        "parenthesize": False,
        "source": "game/modules/tome/data/talents/cunning/traps.lua:1407",
    },
    # Phase 6 cohort v2 trap-template extension (P6-4, 2026-12-15).
    "T_DISARMING_TRAP:0": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "mastery_low": 25,
        "mastery_high": 100,
        "stat": "cun",
        "coefficient": 30,
        "offset": 10,
        "divisor": 1,
        "rounding": None,
        "source": (
            "game/modules/tome/data/talents/cunning/traps.lua:1013,1051-1053"
        ),
        "notes": [
            {
                "text": (
                    "When Trap Priming is the controlling trap mastery talent "
                    "(Trap Priming procs or `turn_procs.trap_mastery_tid`), "
                    "the mastery endpoints are 12/60 instead of Trap Mastery's "
                    "25/100 (game/modules/tome/data/talents/cunning/"
                    "traps.lua:97-105,564,777)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/cunning/traps.lua:97-105,564,777"
                ),
            }
        ],
    },
    "T_GRAVITIC_TRAP:0": {
        "from_reason": ("expression_unverified", "no_transform_fit"),
        "mastery_low": 25,
        "mastery_high": 100,
        "stat": "mag",
        "coefficient": 10,
        "offset": 10,
        "divisor": 1,
        "rounding": None,
        "source": (
            "game/modules/tome/data/talents/cunning/"
            "traps.lua:102-106,1667,1763-1767"
        ),
        "notes": [
            {
                "text": (
                    "When Trap Priming is the controlling trap mastery talent "
                    "(Trap Priming procs or `turn_procs.trap_mastery_tid`), "
                    "the mastery endpoints are 12/60 instead of Trap Mastery's "
                    "25/100 (game/modules/tome/data/talents/cunning/"
                    "traps.lua:97-105,564,777)."
                ),
                "kind": "state_dependent",
                "evidence": None,
                "source": "source_reviewed",
                "source_ref": (
                    "game/modules/tome/data/talents/cunning/traps.lua:97-105,564,777"
                ),
            }
        ],
    },
}

# The fourteenth slot is the Flash Bang duration.  A4-TRAPb extends the trap
# contract with the optional fourth parameter: the template renders
# ``1 + floor(2 * sqrt((1 + low/100) * stat))`` over the same effectiveness
# range (``game/modules/tome/data/talents/cunning/traps.lua:1192``).  The local
# term is empty; coefficient/offset/divisor/rounding are rejected so the slot
# stays exact.
TRAP_DURATION_SLOTS: dict[str, dict[str, Any]] = {
    "T_FLASH_BANG_TRAP:1": {
        "mastery_low": 25,
        "mastery_high": 100,
        "stat": "cun",
        "source": "game/modules/tome/data/talents/cunning/traps.lua:1192",
    }
}

_TRAP_REQUIRED_FIELDS = (
    "mastery_low",
    "mastery_high",
    "stat",
    "coefficient",
    "offset",
    "divisor",
    "source",
)
_TRAP_DURATION_REQUIRED_FIELDS = (
    "mastery_low",
    "mastery_high",
    "stat",
    "source",
)


def _trap_spec_problem(
    spec: Any,
    required: tuple[str, ...] = _TRAP_REQUIRED_FIELDS,
) -> str | None:
    if not isinstance(spec, Mapping):
        return "trap slot mapping is missing"
    missing = [field for field in required if field not in spec]
    if missing:
        return f"trap slot mapping missing {', '.join(missing)}"
    source = spec.get("source")
    if not isinstance(source, str) or not source.strip():
        return "trap slot mapping has no source citation"
    return None


def _trap_slot(
    talent_id: str, slot: Mapping[str, Any]
) -> dict[str, Any] | None:
    """Render one reviewed trap slot, or explain why it fails closed.

    Returns ``None`` for every slot outside the closed A4-TRAP/A4-TRAPb set so
    the generic renderer keeps its existing behaviour.  An already-correlated
    slot also returns ``None``: the reviewed mapping must not replace an
    existing ``ok`` fit.
    """
    slot_id = str(slot.get("slot_id") or "")
    if not slot_id or not slot_id.startswith(f"{talent_id}:"):
        return None
    if slot.get("status") == "correlated":
        return None
    duration = TRAP_DURATION_SLOTS.get(slot_id)
    if duration is not None:
        problem = _trap_spec_problem(duration, _TRAP_DURATION_REQUIRED_FIELDS)
        if problem is not None:
            return _trap_failure(problem)
        rendered = render_trap_fragment(
            duration["mastery_low"],
            duration["mastery_high"],
            duration["stat"],
            mode="duration",
        )
        if rendered.get("status") != "ok":
            return rendered
        return {**rendered, "local_source": duration["source"]}
    spec = TRAP_SLOTS.get(slot_id)
    if spec is None:
        return None
    from_reason = spec.get("from_reason")
    if from_reason is not None:
        guards = (
            from_reason
            if isinstance(from_reason, (list, tuple, set))
            else (from_reason,)
        )
        slot_reason = slot.get("reason_code") or slot.get("reason_detail")
        if slot_reason not in guards:
            return None
    problem = _trap_spec_problem(spec)
    if problem is not None:
        return _trap_failure(problem)
    rendered = render_trap_fragment(
        spec["mastery_low"],
        spec["mastery_high"],
        spec["stat"],
        coefficient=spec["coefficient"],
        offset=spec["offset"],
        divisor=spec["divisor"],
        rounding=spec.get("rounding"),
        parenthesize=spec.get("parenthesize", True),
    )
    if rendered.get("status") != "ok":
        return rendered
    result = {**rendered, "local_source": spec["source"]}
    display_source = spec.get("display_source")
    if display_source is not None:
        result["local_display_source"] = display_source
    notes = spec.get("notes")
    if notes:
        result["notes"] = list(notes)
    return result


# ---------------------------------------------------------------------------
# Compound expressions
#
# A sampled slot whose value is a bounded expression over one or two recorded
# calls (for example ``100 + 70 * combatTalentScale(...)`` or ``c1 + c2``) can
# still become a complete annotation.  ``expr`` fits and verifies the shape on
# every discovery context; this module only supplies the wiki spelling for a
# call leaf and projects the fixture-shaped result back onto the slot.

EXPRESSION_CALL_FNS = frozenset(TEMPLATE_BY_FN)

# A sampled slot is worth a compound-expression attempt whether the one-call
# transform model found no fit, only a transform it cannot name, or a slot that
# some discovery context did not format.  The expression is emitted only after
# it re-verifies against every context where the slot was recorded; otherwise
# the slot keeps the precise reason it already had.
EXPRESSION_REASONS = frozenset(
    {
        "no_transform_fit",
        "transform_unsupported",
        "context_variant",
        "no_recorded_call",
        "conditional_value",
        "stat_derived_arguments",
    }
)

# The card only allows a call-free arithmetic annotation when the slot was
# already judged call-free.  Other sampled reasons may still earn a call-backed
# expression, but never a context-only one, even if the atoms happen to fit.
CONTEXT_ONLY_REASONS = frozenset({"no_recorded_call", "conditional_value"})


def _call_fragment(fn: str, args: Sequence[Any]) -> tuple[str, str, list[str]] | None:
    """Return ``(text, template, params)`` for one recorded call, or ``None``.

    ``combatScale``/``combatLimit`` need a free-text ``x`` input that this
    module cannot recover from a result value, so their ``<x>`` form is
    rejected here (``xexpr`` and ``expr`` own that path).
    """
    template = TEMPLATE_BY_FN.get(fn)
    if template is None:
        return None
    params, manual, _reason = _render_args(template, {"call_args": list(args)})
    if params is None or manual:
        return None
    text = _template_call(template, params)
    if "<x>" in text:
        return None
    return text, template, params


def _render_x_call(fn: str, args: Sequence[Any], x_text: str) -> str | None:
    """Render a ``combatScale``/``combatLimit`` call with a verified x text."""
    template = TEMPLATE_BY_FN.get(fn)
    if template is None:
        return None
    params, manual, _reason = _render_args(template, {"call_args": list(args)})
    if params is None or not params or params[0] != "<x>":
        return None
    if [field for field in manual if field != "x"]:
        # ``x`` is exactly the field this function supplies; any other free-text
        # field still makes the fragment incomplete.
        return None
    params = list(params)
    params[0] = x_text
    return _template_call(template, params)


def _render_template_call(fn: str, params: Sequence[Any]) -> str | None:
    """Render one template from already-resolved positional parameters.

    ``params`` may mix numbers and free-text fragments (for example a nested
    ``{{css}}``), which is how a stat-derived call argument is written.
    """
    template = TEMPLATE_BY_FN.get(fn)
    if template is None:
        return None
    values, manual, _reason = _render_args(template, {"call_args": list(params)})
    if values is None or manual:
        return None
    return _template_call(template, values)


def _render_folded_call(
    fn: str, args: Sequence[Any], coefficient: Any
) -> str | None:
    """Render a call with an exact unit factor folded into its parameters.

    Only ``combatTalentWeaponDamage`` is accepted: its wiki parameters are
    documented percentages, so the 100 that turns the engine fraction into the
    displayed percentage belongs in the parameters.  Every other template keeps
    the factor visible.
    """
    if fn != "combatTalentWeaponDamage":
        return None
    template = TEMPLATE_BY_FN.get(fn)
    if template is None:
        return None
    factor = None
    for candidate in UNIT_FACTORS.values():
        if float(coefficient) == candidate:
            factor = candidate
            break
    if factor is None:
        return None
    params, manual, _reason = _render_args(template, {"call_args": list(args)})
    if params is None or manual:
        return None
    return _template_call(template, _fold_unit(template, list(params), factor))


def _apply_verified(
    result: dict[str, Any],
    evidence: dict[str, Any],
    resolution: Any,
) -> dict[str, Any] | None:
    """Project a verified expression back onto the slot, or return ``None``.

    A call-free arithmetic expression becomes the fragment itself.  A
    call-backed one keeps the primary call's template for the review object,
    but reports ``args`` only when the recorded call spelling actually appears
    in the fragment: a free-text ``x``, a folded percentage or nested
    stat-scale markup is a different parameterization.
    """
    if resolution.expression is None:
        return None
    if not resolution.calls:
        evidence["expression"] = resolution.expression
        evidence["expression_depth"] = resolution.depth
        evidence["expression_atoms"] = resolution.atoms
        result.update(
            {
                "status": "ok",
                "fragment": resolution.expression,
                "template": None,
                "args": None,
                "call": None,
                "evidence": evidence,
                "rounding": None,
            }
        )
        result.pop("reason", None)
        result.pop("manual_fields", None)
        return result
    primary = resolution.calls[0]
    fragment = _call_fragment(str(primary["fn"]), primary["args"])
    template = None
    params: list[Any] | None = None
    include_args = False
    if fragment is not None:
        primary_text, template, params = fragment
        labelled = False
        if (
            primary_text.endswith("}}")
            and primary_text[:-2] + "|PM}}" in resolution.expression
            and list(params)[-1:] != ["PM"]
        ):
            # Only mirror a label that is attached to this exact primary call.
            # A PM label on a different call in a multi-call expression must
            # not be moved onto the first template.
            params = list(params) + ["PM"]
            labelled = True
        include_args = labelled or primary_text in resolution.expression
    else:
        # A free-text ``x`` has no complete call spelling; the verified
        # expression already carries the template.
        template = TEMPLATE_BY_FN.get(str(primary["fn"]))
    if template is None:
        return None
    evidence["expression"] = resolution.expression
    evidence["expression_depth"] = resolution.depth
    evidence["expression_calls"] = resolution.calls
    evidence["expression_atoms"] = resolution.atoms
    result.update(
        {
            "status": "ok",
            "fragment": resolution.expression,
            "template": template,
            "args": params if include_args else None,
            "call": {
                "fn": primary["fn"],
                "kind": "primitive",
                "source": primary.get("source"),
                "line": primary.get("line"),
            },
            "evidence": evidence,
            "rounding": None,
        }
    )
    result.pop("reason", None)
    result.pop("manual_fields", None)
    return result


def verify_expression(
    talent_id: str,
    rendered: Mapping[str, Any],
    slot: Mapping[str, Any],
    row: Mapping[str, Any],
    contexts: Mapping[str, Mapping[str, Any]] | None,
    source_root: Path | None = None,
) -> dict[str, Any]:
    """Attach a verified compound expression to a sampled slot, or a reason.

    Slots the one-call-plus-transform model could not explain, could only explain
    with an unnamed transform, or that one discovery context did not format are
    attempted.  A verified expression becomes an ``ok`` fragment; everything
    else keeps the slot sampled and records its precise expression reason in the
    evidence without replacing the original reason.  Context-only arithmetic is
    limited to ``CONTEXT_ONLY_REASONS``; other reasons need a recorded call.
    """
    result = dict(rendered)
    prior_reason = result.get("reason")
    if result.get("status") != "no_annotation" or prior_reason not in EXPRESSION_REASONS:
        return result
    if not contexts:
        return result
    evidence = dict(result.get("evidence") or {})

    def render_call(fn: str, args: Sequence[Any]) -> str | None:
        fragment = _call_fragment(fn, args)
        return None if fragment is None else fragment[0]

    def resolve(allow_no_call: bool):
        return expr_module.resolve(
            slot,
            row,
            contexts,
            render_call=render_call,
            render_x_call=_render_x_call,
            render_template_call=_render_template_call,
            render_folded_call=_render_folded_call,
            accept_call=lambda fn, _args: fn in EXPRESSION_CALL_FNS,
            source_root=source_root,
            allow_no_call=allow_no_call,
        )

    resolution = resolve(prior_reason in CONTEXT_ONLY_REASONS)
    if (
        prior_reason == "no_transform_fit"
        and not resolution.verified
        and not resolution.calls
        and resolution.reason in (
            expr_module.REASON_NO_CALL,
            expr_module.REASON_UNVERIFIED,
        )
    ):
        # ``no_transform_fit`` is the pre-resolution spelling of a slot whose
        # own argument has no recorded call.  The conservative pass may still
        # see unrelated calls aligned elsewhere in the talent (or a call that
        # its exactness guard rejects); either way the slot-level absence is
        # what the context-only card allows, so retry once with that path.
        resolution = resolve(True)
    evidence["expression_checked"] = resolution.checked
    if resolution.verified:
        applied = _apply_verified(result, evidence, resolution)
        if applied is not None:
            slot_id = str(slot.get("slot_id") or applied.get("slot_id") or "")
            return _apply_reviewed_parentheses(slot_id, slot, applied)

    evidence["expression_reason"] = resolution.reason
    if resolution.detail:
        evidence["expression_detail"] = resolution.detail
    if resolution.candidate:
        evidence["expression_candidate"] = resolution.candidate
    if prior_reason == "no_transform_fit":
        result["reason"] = resolution.reason
    result["evidence"] = evidence
    return result


def verify_x_expression(
    talent_id: str,
    rendered: Mapping[str, Any],
    slot: Mapping[str, Any],
    row: Mapping[str, Any],
    contexts: Mapping[str, Mapping[str, Any]] | None,
    source_root: Path | None = None,
) -> dict[str, Any]:
    """Fill a still-missing free-text ``x`` from a verified expression.

    ``xexpr`` reads the getter source first and stays the preferred path.  This
    runs afterwards only for a ``needs_manual`` slot that still carries
    ``<x>``, and only accepts a call-backed resolution from ``expr``: a
    context atom or displayed-slot expression with the recorded x argument
    verified in every discovery context.  A failed attempt leaves the slot
    untouched.
    """
    result = dict(rendered)
    fragment = result.get("fragment")
    if (
        result.get("status") != "needs_manual"
        or not isinstance(fragment, str)
        or "<x>" not in fragment
        or not contexts
    ):
        return result

    def render_call(fn: str, args: Sequence[Any]) -> str | None:
        call = _call_fragment(fn, args)
        return None if call is None else call[0]

    resolution = expr_module.resolve(
        slot,
        row,
        contexts,
        render_call=render_call,
        render_x_call=_render_x_call,
        render_template_call=_render_template_call,
        render_folded_call=_render_folded_call,
        accept_call=lambda fn, _args: fn in EXPRESSION_CALL_FNS,
        source_root=source_root,
        allow_no_call=False,
    )
    if not resolution.verified or not resolution.calls:
        return result
    evidence = dict(result.get("evidence") or {})
    evidence["expression_checked"] = resolution.checked
    applied = _apply_verified(result, evidence, resolution)
    if applied is None:
        return result
    slot_id = str(slot.get("slot_id") or applied.get("slot_id") or "")
    return _apply_reviewed_parentheses(slot_id, slot, applied)
