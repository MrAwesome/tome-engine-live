"""Call correlation and coverage bookkeeping for the Phase 0 prototype.

The Lua probe records concrete outer primitive calls, observation-only reads,
and ``tformat`` events with sentinel-derived spans.  This module is pure Python:
it infers the small transform set from call results to formatted arguments,
correlates each format slot across contexts, and emits coverage rows that
satisfy ``docs/render-scope.md``.

No engine objects cross this boundary; everything here is JSON-safe.
"""

from __future__ import annotations

import hashlib
import json
import math
from typing import Any, Iterable, Mapping, Sequence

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


def apply_transform(name: str, value: float) -> float:
    return TRANSFORMS[name](value)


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
                "calls": list(events.get("calls") or []),
                "formats": list(events.get("formats") or []),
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


def _format_slot_entries(context_maps: Sequence[Mapping[str, Any]]) -> dict[tuple[int, int], list[dict[str, Any]]]:
    entries: dict[tuple[int, int], list[dict[str, Any]]] = {}
    for context in context_maps:
        for format_event in context["formats"]:
            format_ordinal = int(format_event.get("ordinal", 0))
            args = format_event.get("args") or []
            spans = format_event.get("spans") or []
            for index, arg_value in enumerate(args, start=1):
                arg_value = _exact_arg_value(format_event, index, arg_value)
                try:
                    span = spans[index - 1]
                except (IndexError, TypeError):
                    span = None
                key = (format_ordinal, index)
                entries.setdefault(key, []).append(
                    {
                        "context_id": context["context_id"],
                        "calls": context["calls"],
                        "format": format_event,
                        "arg_index": index,
                        "arg_value": arg_value,
                        "span": span or {},
                    }
                )
    return entries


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


def _numeric_slot(entries: Sequence[Mapping[str, Any]], all_context_ids: Sequence[str]) -> dict[str, Any]:
    values = [entry["arg_value"] for entry in entries]
    spans_unique = all(bool((entry.get("span") or {}).get("unique")) for entry in entries)
    present_ids = [entry["context_id"] for entry in entries]
    base = {
        "kind": "numeric",
        "context_ids": present_ids,
        "values": {entry["context_id"]: (entry.get("span") or {}).get("token") for entry in entries},
        "arg_values": {entry["context_id"]: entry["arg_value"] for entry in entries},
        "span_unique": spans_unique,
        "call": None,
        "transform": None,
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

    candidate_sets = [_call_candidates(entry) for entry in entries]
    common = set.intersection(*candidate_sets) if candidate_sets else set()
    if len(common) == 1:
        fn, ordinal, transform = next(iter(common))
        return {
            **base,
            "status": "correlated",
            "reason_code": None,
            "reason_detail": None,
            "call": {"fn": fn, "ordinal": ordinal},
            "transform": [transform],
        }
    if len(common) > 1:
        functions = {item[0] for item in common}
        ordinals = {(item[0], item[1]) for item in common}
        reason = "ambiguous_transform" if len(ordinals) == 1 else "ambiguous_call"
        return {
            **base,
            "status": "sampled",
            "reason_code": reason,
            "reason_detail": "more than one call/transform reproduces the formatted argument",
        }

    if all(close(value, values[0]) for value in values[1:]):
        return {
            **base,
            "status": "sampled",
            "reason_code": "assumed_static",
            "reason_detail": "numeric slot is constant on the discovery grid; staticness is not proven",
        }

    constant_ratios = _constant_ratio_calls(entries)
    if constant_ratios:
        ratios = sorted({round(ratio, 12) for _fn, _ordinal, ratio in constant_ratios})
        if len(ratios) == 1:
            detail = f"constant {ratios[0]:.6g}x transform is outside the supported set"
        else:
            joined = ", ".join(f"{ratio:.6g}x" for ratio in ratios)
            detail = f"constant transforms outside the supported set: {joined}"
        # Duplicate calls can share one unsupported ratio (for example, two
        # identical damage calls in one sentence).  The blocker is the
        # transform, not call ambiguity, so keep transform_unsupported and only
        # name a call when it is unique.
        call = None
        if len(constant_ratios) == 1:
            fn, ordinal, _ratio = constant_ratios[0]
            call = {"fn": fn, "ordinal": ordinal}
        return {
            **base,
            "status": "sampled",
            "reason_code": "transform_unsupported",
            "reason_detail": detail,
            "call": call,
        }

    has_calls = all(entry["calls"] for entry in entries)
    return {
        **base,
        "status": "sampled",
        "reason_code": "no_transform_fit" if has_calls else "conditional_value",
        "reason_detail": "no single recorded call plus allowed transform reproduced the value",
    }


def _text_slot(entries: Sequence[Mapping[str, Any]], all_context_ids: Sequence[str]) -> dict[str, Any]:
    values = [entry["arg_value"] for entry in entries]
    present_ids = [entry["context_id"] for entry in entries]
    base = {
        "kind": "text",
        "context_ids": present_ids,
        "values": {entry["context_id"]: entry["arg_value"] for entry in entries},
        "arg_values": {entry["context_id"]: entry["arg_value"] for entry in entries},
        "span_unique": False,
        "call": None,
        "transform": None,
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
    for ordinal, (format_ordinal, arg_index) in enumerate(sorted(slot_entries), start=1):
        entries = slot_entries[(format_ordinal, arg_index)]
        numeric = all(_is_number(entry["arg_value"]) for entry in entries)
        slot = _numeric_slot(entries, context_ids) if numeric else _text_slot(entries, context_ids)
        slot.update(
            {
                "slot_id": f"{talent_id}:{ordinal - 1}",
                "format_ordinal": format_ordinal,
                "arg_index": arg_index,
                "format": entries[0]["format"].get("format"),
                "caller": entries[0]["format"].get("caller"),
            }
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
) -> dict[str, Any]:
    resolved = sum(1 for slot in slots if slot.get("status") in ("correlated", "static"))
    unresolved = len(slots) - resolved
    return {
        "talent_id": talent_id,
        "name": name,
        "source": source,
        "dlc_id": None,
        "addon_id": None,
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


def adjudication_metrics(
    records: Sequence[Mapping[str, Any]],
    adjudication: Mapping[str, Any],
) -> dict[str, Any]:
    """Compare correlated slots with the hand-written adjudication fixture."""
    expected_by_talent = adjudication.get("talents") or {}
    actual_correlated = 0
    expected_correlated = 0
    correct = 0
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
                same_call = expected_correlated_here and item.get("call") == {
                    "fn": expected_item.get("fn"),
                    "ordinal": expected_item.get("ordinal"),
                }
                same_transform = expected_correlated_here and list(item.get("transform") or []) == list(
                    expected_item.get("transform") or []
                )
                if same_call and same_transform:
                    correct += 1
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

    precision = (correct / actual_correlated) if actual_correlated else 1.0
    recall = (correct / expected_correlated) if expected_correlated else 1.0
    return {
        "actual_correlated": actual_correlated,
        "expected_correlated": expected_correlated,
        "correct": correct,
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
