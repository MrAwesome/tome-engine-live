"""Hand-reviewed runtime conditions for measured scale factors.

Every entry in :data:`CONDITION_ENTRIES` was checked against the ToME 1.7.6
engine source.  Nothing here is inferred at runtime: the recorder only attaches
a matching entry to a slot.  A slot key is ``(talent_id, transform, call_fn)``
plus an optional exact ``slot_hint`` (the slot id), so matching is a dictionary
lookup with no engine calls, text scans, or regular expressions.

``conditions`` is structured data.  The renderer must not fold it into the
description text; the extracted ``texts`` stay byte-identical.
"""

from __future__ import annotations

from typing import Any, Mapping

# Reviewed table.  Each entry names one measured transform/call pair and the
# runtime state the tooltip lacks.  ``evidence`` points at the engine source
# line used for the review, relative to the ToME root.
CONDITION_ENTRIES: tuple[dict[str, Any], ...] = (
    {
        "talent_id": "T_ARMOUR_TRAINING",
        "transform": "scale:3/2",
        "call_fn": "combatTalentScale",
        "conditions": [
            {
                "kind": "equipment",
                "detail": (
                    "requires heavy body armour; light, cloth, or no body "
                    "armour gives a zero factor"
                ),
                "evidence": (
                    "game/modules/tome/data/talents/techniques/"
                    "combat-training.lua:47"
                ),
            },
            {
                "kind": "equipment",
                "detail": (
                    "heavy body armour gives 1.5x; massive armour doubles the "
                    "factor to 2x"
                ),
                "evidence": (
                    "game/modules/tome/data/talents/techniques/"
                    "combat-training.lua:53"
                ),
            },
        ],
        "note": (
            "ArmorEffect gates the measured scale; the tooltip baseline does "
            "not carry the body-armour subtype."
        ),
    },
    {
        "talent_id": "T_TRAINED_REACTIONS",
        "transform": "scale:12",
        "call_fn": "combatTalentLimit",
        "conditions": [
            {
                "kind": "resource",
                "detail": (
                    "stamina cost assumes 0% fatigue and rises with fatigue"
                ),
                "evidence": (
                    "game/modules/tome/data/talents/techniques/mobility.lua:306"
                ),
            },
        ],
        "note": (
            "getStamina multiplies by 1 + combatFatigue()/100; the tooltip "
            "baseline has no fatigue input."
        ),
    },
)


def _build_index() -> dict[tuple[str, str, str], list[dict[str, Any]]]:
    index: dict[tuple[str, str, str], list[dict[str, Any]]] = {}
    for entry in CONDITION_ENTRIES:
        key = (entry["talent_id"], entry["transform"], entry["call_fn"])
        index.setdefault(key, []).append(entry)
    return index


_INDEX = _build_index()


def conditions_for_slot(
    talent_id: str, slot: Mapping[str, Any]
) -> list[dict[str, Any]]:
    """Return reviewed conditions for ``slot``, or an empty list.

    The lookup is a single dictionary access per slot transform.  A table entry
    only matches the same talent id, transform name, and primitive/observation
    call function; entries with ``slot_hint`` additionally require that exact
    slot id.
    """
    call = slot.get("call")
    if not isinstance(call, Mapping):
        return []
    call_fn = call.get("fn")
    transforms = slot.get("transform")
    if not isinstance(call_fn, str) or not isinstance(transforms, (list, tuple)):
        return []
    slot_id = slot.get("slot_id")
    matched: list[dict[str, Any]] = []
    for transform in transforms:
        entries = _INDEX.get((talent_id, str(transform), call_fn))
        if not entries:
            continue
        for entry in entries:
            hint = entry.get("slot_hint")
            if hint is not None and hint != slot_id:
                continue
            matched.extend(dict(condition) for condition in entry["conditions"])
    return matched
