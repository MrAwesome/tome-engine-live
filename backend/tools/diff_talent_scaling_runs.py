#!/usr/bin/env python3
"""Diff two talent-scaling export runs by slot fingerprint.

Slot ids are assigned in render order, so re-running the extractor against
unchanged source can renumber every ``talent:ordinal`` id.  Pairing slots by id
therefore produces a large, fake diff.  This tool pairs slots by their recorded
call instead:

* slots with a recorded call use ``(talent_id, call.fn, call.source,
  call.line)``; arguments are compared as content so an annotation that
  replaces ``<x>`` with a real expression is one ``changed`` row;
* slots without a recorded call are paired by exact talent + slot ordinal, not
  by fingerprint bucket order, and are reported as *weak* matches.

Missing ``call.source``/``call.line`` are tolerated: when either side lacks
them for a talent/function pair, that pair is grouped without file metadata so
a later export adding it does not turn every slot into add/remove.

Fingerprints are not unique on their own: a talent can call the same function
with the same arguments more than once.  Duplicates are paired strongest
identity first: exact full content signature (args, evidence, fragment,
status, transform/rounding, ...), then exact source/line/args, then exact args,
then exact slot ordinal, and only then in ordinal order.  Content before
position keeps an overlapping pure rotation (``:1,:2,:3`` -> ``:2,:3,:4``)
reported as ``rotated`` while an unchanged duplicate still keeps its own
ordinal.

A pair whose payload is identical but whose slot id moved is reported as
``rotated`` rather than ``changed``.

Usage::

    python3 backend/tools/diff_talent_scaling_runs.py \
        --left path/to/old-export --right path/to/new-export \
        --out /tmp/rotation.md

The export directory must contain ``slots.json``.  ``scorecard.json`` is
optional; when present in both runs its headline totals are compared.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any, Mapping

SCORECARD_METRICS = (
    "complete",
    "needs_manual",
    "unsupported",
    "sampled",
    "page_match",
)
# ``scorecard.py`` stores complete fragments under ``ok``; accept ``complete``
# as well so hand-written or future scorecards work unchanged.
SCORECARD_KEYS = {"complete": ("complete", "ok")}
DIFF_VALUE_FIELDS = ("args", "evidence", "fragment")
CONTENT_FIELDS = (
    "args",
    "template",
    "status",
    "fragment",
    "evidence",
    "transform",
    "rounding",
    "notes",
    "manual_fields",
    "reason",
)


def _canonical(value: Any) -> Any:
    """Return a JSON-stable value with sorted mapping keys.

    ``json.dumps`` emits ``NaN``/``Infinity`` by default, which is not strict
    JSON.  Map non-finite floats to stable strings so exports containing them
    stay valid JSON.
    """
    if isinstance(value, Mapping):
        return {str(key): _canonical(value[key]) for key in sorted(value)}
    if isinstance(value, (list, tuple)):
        return [_canonical(item) for item in value]
    if isinstance(value, float):
        if value != value:  # NaN
            return "nan"
        if math.isinf(value):
            return "inf" if value > 0 else "-inf"
    return value


def _stable_key(value: Any) -> str:
    return json.dumps(
        _canonical(value), sort_keys=True, separators=(",", ":"), allow_nan=False
    )


def _slot_ordinal(slot_id: str, fallback: int) -> tuple[int, int, str]:
    suffix = slot_id.rsplit(":", 1)[-1]
    try:
        return (0, int(suffix), slot_id)
    except ValueError:
        return (1, fallback, slot_id)


def _template_id(entry: Mapping[str, Any]) -> Any:
    for key in ("template", "template_path", "template_id"):
        if entry.get(key) is not None:
            return entry[key]
    return None


def load_slots(export_dir: Path) -> list[dict[str, Any]]:
    path = export_dir / "slots.json"
    if not path.is_file():
        raise SystemExit(f"error: missing slots.json in {export_dir}")
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise SystemExit(f"error: cannot read {path}: {exc}") from exc

    if isinstance(raw, Mapping):
        items = list(raw.items())
    elif isinstance(raw, list):
        items = [(None, item) for item in raw]
    else:
        raise SystemExit(f"error: {path} must contain an object or array")

    slots: list[dict[str, Any]] = []
    for index, (slot_id, entry) in enumerate(items):
        if not isinstance(entry, Mapping):
            raise SystemExit(f"error: slot {slot_id!r} in {path} is not an object")
        slot = dict(entry)
        if slot_id is not None:
            slot.setdefault("slot_id", slot_id)
        if not slot.get("slot_id"):
            slot["slot_id"] = f"<unnamed:{index}>"
        slot["_order"] = index
        slots.append(slot)
    return slots


def _ordinal_token(entry: Mapping[str, Any]) -> tuple[int, Any]:
    """Return a comparable slot ordinal token from ``slot_id``."""
    suffix = str(entry.get("slot_id") or "").rsplit(":", 1)[-1]
    try:
        return (0, int(suffix))
    except ValueError:
        return (1, suffix)


def _call(entry: Mapping[str, Any]) -> Mapping[str, Any] | None:
    call = entry.get("call")
    if isinstance(call, Mapping) and call.get("fn"):
        return call
    return None


def _is_strong(entry: Mapping[str, Any]) -> bool:
    return _call(entry) is not None


def _raw_args(entry: Mapping[str, Any]) -> Any:
    """Return the args payload, accepting ``args`` or ``call.args``.

    Exports normally store arguments at the top level, but the extractor also
    accepts the call-nested shape.  Every consumer (pairing and diffing) uses
    this accessor so an args-only change cannot pair as identical while being
    reported unchanged.
    """
    raw_args = entry.get("args")
    call = entry.get("call")
    if raw_args is None and isinstance(call, Mapping):
        raw_args = call.get("args")
    return raw_args


def _entry_args(entry: Mapping[str, Any]) -> Any:
    return _canonical(_raw_args(entry) or [])


def fingerprint(entry: Mapping[str, Any]) -> tuple[str, bool, dict[str, Any]]:
    """Return ``(key, weak, description)`` for a slot.

    Strong identity deliberately excludes call arguments so an annotation that
    replaces ``<x>`` with a real expression is a *change*, not an add/remove
    pair.  No-call slots keep a weak fingerprint; they are paired by talent and
    slot ordinal instead of by fingerprint bucket order.
    """
    talent_id = entry.get("talent_id")
    call = _call(entry)
    args = _entry_args(entry)
    if call is not None:
        source = call.get("source")
        line = call.get("line")
        parts = [
            talent_id,
            call.get("fn"),
            "" if source is None else source,
            "" if line is None else line,
        ]
        description = {
            "kind": "call",
            "talent_id": talent_id,
            "fn": call.get("fn"),
            "source": source,
            "line": line,
            "args": args,
        }
        return _stable_key(parts), False, description

    template = _template_id(entry)
    parts = [talent_id, template, args]
    description = {
        "kind": "weak",
        "talent_id": talent_id,
        "template": template,
        "args": args,
    }
    return _stable_key(parts), True, description


def _content(entry: Mapping[str, Any]) -> dict[str, Any]:
    content = {field: _canonical(entry.get(field)) for field in CONTENT_FIELDS}
    # ``args`` may live under ``call.args``; normalize through the shared
    # accessor so pairing and diffing agree on its value.
    content["args"] = _entry_args(entry)
    return content


def _value_snapshot(entry: Mapping[str, Any], side: str) -> dict[str, Any]:
    snapshot: dict[str, Any] = {}
    for field in DIFF_VALUE_FIELDS:
        if field == "args":
            if _raw_args(entry) is not None:
                snapshot[field] = {side: _entry_args(entry)}
            continue
        if entry.get(field) is not None:
            snapshot[field] = {side: _canonical(entry.get(field))}
    return snapshot


def _compact_diff(
    left: Mapping[str, Any], right: Mapping[str, Any]
) -> tuple[dict[str, Any], list[str]]:
    """Return ``(field diff, changed field names)`` for a changed pair."""
    left_content = _content(left)
    right_content = _content(right)
    changed = [
        field
        for field in CONTENT_FIELDS
        if left_content[field] != right_content[field]
    ]
    values: dict[str, Any] = {}
    for field in DIFF_VALUE_FIELDS:
        before = left_content[field]
        after = right_content[field]
        if before != after:
            values[field] = {"left": before, "right": after}
    return values, changed


def _sort_group(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(
        entries,
        key=lambda entry: (
            _slot_ordinal(str(entry.get("slot_id")), entry.get("_order", 0)),
            entry.get("_order", 0),
        ),
    )


def _strong_bucket_key(
    left_slots: list[dict[str, Any]], right_slots: list[dict[str, Any]]
) -> Any:
    """Build the grouping key for calls, tolerating missing source/line.

    Baseline exports often omit ``call.source``/``call.line``.  When either
    side lacks them for a given ``(talent, fn)`` pair, group by that pair alone
    so a later export that adds file/line metadata does not turn every slot
    into an add/remove.
    """
    relaxed: set[tuple[Any, Any]] = set()
    for entry in (*left_slots, *right_slots):
        call = _call(entry)
        if call is None:
            continue
        if call.get("source") is None or call.get("line") is None:
            relaxed.add((entry.get("talent_id"), call.get("fn")))

    def key(entry: Mapping[str, Any]) -> tuple[Any, ...]:
        call = _call(entry)
        assert call is not None
        pair = (entry.get("talent_id"), call.get("fn"))
        if pair in relaxed:
            return ("call", *pair)
        return ("call", *pair, call.get("source"), call.get("line"))

    return key


def _match_strong_group(
    left_entries: list[dict[str, Any]], right_entries: list[dict[str, Any]]
) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    """Pair calls in one identity bucket.

    Within a bucket, slots sharing source/line/args are duplicates.  Pairing is
    ordered strongest-evidence first:

    1. exact full content signature (args, evidence, fragment, status,
       transform/rounding, ...), preferring identical ordinals inside a group;
    2. exact source/line/args;
    3. exact args alone;
    4. exact slot ordinal;
    5. deterministic ordinal order for whatever is left.

    Content before position is what keeps an overlapping pure rotation
    (``:1,:2,:3`` -> ``:2,:3,:4``) reported as ``rotated`` instead of
    ``changed``, while still letting an unchanged duplicate keep its own
    ordinal.  A differing arg list ends up as a ``changed`` row rather than as
    an add/remove pair.
    """
    left_free = _sort_group(left_entries)
    right_free = _sort_group(right_entries)
    pairs: list[tuple[dict[str, Any], dict[str, Any]]] = []

    def pair_group(
        left_group: list[dict[str, Any]],
        right_group: list[dict[str, Any]],
        prefer_ordinal: bool,
    ) -> None:
        left_sorted = _sort_group(left_group)
        right_sorted = _sort_group(right_group)
        if not prefer_ordinal:
            for left_entry, right_entry in zip(left_sorted, right_sorted):
                pairs.append((left_entry, right_entry))
            return

        # Take identical ordinals first; only leftovers fall back to order.
        right_by_ordinal: dict[Any, list[dict[str, Any]]] = {}
        for entry in right_sorted:
            right_by_ordinal.setdefault(_ordinal_token(entry), []).append(entry)
        matched: list[tuple[dict[str, Any], dict[str, Any]]] = []
        consumed: set[int] = set()
        for left_entry in left_sorted:
            candidates = right_by_ordinal.get(_ordinal_token(left_entry))
            if not candidates:
                continue
            right_entry = candidates.pop(0)
            matched.append((left_entry, right_entry))
            consumed.add(id(right_entry))
        paired_left = {id(left_entry) for left_entry, _ in matched}
        left_rest = [entry for entry in left_sorted if id(entry) not in paired_left]
        right_rest = [entry for entry in right_sorted if id(entry) not in consumed]
        matched.extend(zip(left_rest, right_rest))
        pairs.extend(matched)

    def take_pass(keyfunc: Any, prefer_ordinal: bool = True) -> None:
        left_groups: dict[Any, list[dict[str, Any]]] = {}
        right_groups: dict[Any, list[dict[str, Any]]] = {}
        for entry in left_free:
            left_groups.setdefault(keyfunc(entry), []).append(entry)
        for entry in right_free:
            right_groups.setdefault(keyfunc(entry), []).append(entry)
        consumed_left: set[int] = set()
        consumed_right: set[int] = set()
        for group_key in sorted(
            set(left_groups) | set(right_groups), key=_stable_key
        ):
            before = len(pairs)
            pair_group(
                left_groups.get(group_key, []),
                right_groups.get(group_key, []),
                prefer_ordinal,
            )
            for left_entry, right_entry in pairs[before:]:
                consumed_left.add(id(left_entry))
                consumed_right.add(id(right_entry))
        if consumed_left:
            left_free[:] = [
                entry for entry in left_free if id(entry) not in consumed_left
            ]
        if consumed_right:
            right_free[:] = [
                entry for entry in right_free if id(entry) not in consumed_right
            ]

    def full_key(entry: Mapping[str, Any]) -> str:
        call = _call(entry)
        assert call is not None
        return _stable_key((call.get("source"), call.get("line"), _entry_args(entry)))

    def args_key(entry: Mapping[str, Any]) -> str:
        return _stable_key(_entry_args(entry))

    def content_key(entry: Mapping[str, Any]) -> str:
        return _stable_key(_content(entry))

    # Strongest identity first: full content, then args, then position.  The
    # content pass makes the args/ordinal passes reachable only for genuinely
    # differing payloads instead of being shadowed by an earlier args pass.
    take_pass(content_key)
    take_pass(full_key)
    take_pass(args_key)
    take_pass(lambda entry: _ordinal_token(entry), prefer_ordinal=False)
    take_pass(lambda entry: "all", prefer_ordinal=False)
    return pairs


def diff_runs(left_dir: Path, right_dir: Path) -> dict[str, Any]:
    left_slots = load_slots(left_dir)
    right_slots = load_slots(right_dir)

    left_free: dict[int, dict[str, Any]] = {id(entry): entry for entry in left_slots}
    right_free: dict[int, dict[str, Any]] = {
        id(entry): entry for entry in right_slots
    }

    counts = {
        "added": 0,
        "removed": 0,
        "changed": 0,
        "unchanged": 0,
        "rotated": 0,
    }
    details: list[dict[str, Any]] = []
    weak_matches = 0

    def record_pair(
        left_entry: Mapping[str, Any], right_entry: Mapping[str, Any], weak: bool
    ) -> None:
        nonlocal weak_matches
        if weak:
            weak_matches += 1
        left_slot = str(left_entry.get("slot_id"))
        right_slot = str(right_entry.get("slot_id"))
        left_content = _content(left_entry)
        right_content = _content(right_entry)

        if left_content == right_content:
            if left_slot == right_slot:
                counts["unchanged"] += 1
            else:
                counts["rotated"] += 1
            return

        values, changed_fields = _compact_diff(left_entry, right_entry)
        counts["changed"] += 1
        reason = "value change: " + ", ".join(changed_fields)
        if weak:
            reason += " (weak fingerprint)"
        primary = (
            left_entry
            if _is_strong(left_entry) or not _is_strong(right_entry)
            else right_entry
        )
        details.append(
            {
                "talent_id": left_entry.get("talent_id")
                or right_entry.get("talent_id"),
                "left_slot_id": left_slot,
                "right_slot_id": right_slot,
                "status": "changed",
                "reason": reason,
                "weak": weak,
                "fingerprint": fingerprint(primary)[2],
                "changed_fields": changed_fields,
                "diff": values,
                "left_status": left_entry.get("status"),
                "right_status": right_entry.get("status"),
            }
        )

    # First pair calls by strong identity (args deliberately excluded).
    bucket_key = _strong_bucket_key(left_slots, right_slots)
    left_groups: dict[Any, list[dict[str, Any]]] = {}
    right_groups: dict[Any, list[dict[str, Any]]] = {}
    for entry in left_slots:
        if _is_strong(entry):
            left_groups.setdefault(bucket_key(entry), []).append(entry)
    for entry in right_slots:
        if _is_strong(entry):
            right_groups.setdefault(bucket_key(entry), []).append(entry)

    for group_key in sorted(set(left_groups) | set(right_groups), key=_stable_key):
        for left_entry, right_entry in _match_strong_group(
            left_groups.get(group_key, []), right_groups.get(group_key, [])
        ):
            record_pair(left_entry, right_entry, weak=False)
            left_free.pop(id(left_entry), None)
            right_free.pop(id(right_entry), None)

    # Pair remaining weak slots by exact talent + slot ordinal, never by list
    # order.  This also catches a no-call slot that gained a real call (or lost
    # one) at the same ordinal, which is a change rather than add/remove.
    left_by_ordinal = {
        (entry.get("talent_id"), _ordinal_token(entry)): entry
        for entry in left_free.values()
    }
    right_by_ordinal = {
        (entry.get("talent_id"), _ordinal_token(entry)): entry
        for entry in right_free.values()
    }

    for left_entry in sorted(
        (entry for entry in left_free.values() if not _is_strong(entry)),
        key=lambda entry: (
            str(entry.get("talent_id") or ""),
            _ordinal_token(entry),
            entry.get("_order", 0),
        ),
    ):
        ordinal_key = (left_entry.get("talent_id"), _ordinal_token(left_entry))
        right_entry = right_by_ordinal.get(ordinal_key)
        if right_entry is None or id(right_entry) not in right_free:
            continue
        record_pair(left_entry, right_entry, weak=True)
        left_free.pop(id(left_entry), None)
        right_free.pop(id(right_entry), None)
        left_by_ordinal.pop(ordinal_key, None)
        right_by_ordinal.pop(ordinal_key, None)

    for right_entry in sorted(
        (entry for entry in right_free.values() if not _is_strong(entry)),
        key=lambda entry: (
            str(entry.get("talent_id") or ""),
            _ordinal_token(entry),
            entry.get("_order", 0),
        ),
    ):
        ordinal_key = (right_entry.get("talent_id"), _ordinal_token(right_entry))
        left_entry = left_by_ordinal.get(ordinal_key)
        if left_entry is None or id(left_entry) not in left_free:
            continue
        record_pair(left_entry, right_entry, weak=True)
        left_free.pop(id(left_entry), None)
        right_free.pop(id(right_entry), None)
        left_by_ordinal.pop(ordinal_key, None)
        right_by_ordinal.pop(ordinal_key, None)

    for entry in sorted(
        left_free.values(),
        key=lambda item: (
            str(item.get("talent_id") or ""),
            _ordinal_token(item),
            item.get("_order", 0),
        ),
    ):
        counts["removed"] += 1
        weak = not _is_strong(entry)
        reason = "no matching fingerprint in right export"
        if weak:
            reason += " (weak fingerprint)"
        details.append(
            {
                "talent_id": entry.get("talent_id"),
                "left_slot_id": str(entry.get("slot_id")),
                "right_slot_id": None,
                "status": "removed",
                "reason": reason,
                "weak": weak,
                "fingerprint": fingerprint(entry)[2],
                "changed_fields": [],
                "diff": _value_snapshot(entry, "left"),
                "left_status": entry.get("status"),
                "right_status": None,
            }
        )

    for entry in sorted(
        right_free.values(),
        key=lambda item: (
            str(item.get("talent_id") or ""),
            _ordinal_token(item),
            item.get("_order", 0),
        ),
    ):
        counts["added"] += 1
        weak = not _is_strong(entry)
        reason = "no matching fingerprint in left export"
        if weak:
            reason += " (weak fingerprint)"
        details.append(
            {
                "talent_id": entry.get("talent_id"),
                "left_slot_id": None,
                "right_slot_id": str(entry.get("slot_id")),
                "status": "added",
                "reason": reason,
                "weak": weak,
                "fingerprint": fingerprint(entry)[2],
                "changed_fields": [],
                "diff": _value_snapshot(entry, "right"),
                "left_status": None,
                "right_status": entry.get("status"),
            }
        )

    details.sort(
        key=lambda row: (
            str(row.get("talent_id") or ""),
            row["status"],
            str(row.get("left_slot_id") or ""),
            str(row.get("right_slot_id") or ""),
            _stable_key(row.get("fingerprint")),
        )
    )

    return {
        "left": str(left_dir),
        "right": str(right_dir),
        "counts": {**counts, "weak_matches": weak_matches},
        "scorecard": compare_scorecards(left_dir, right_dir),
        "details": details,
    }


def _scorecard_total(export_dir: Path) -> dict[str, Any] | None:
    path = export_dir / "scorecard.json"
    if not path.is_file():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    totals = payload.get("totals")
    if not isinstance(totals, Mapping):
        return None
    return dict(totals)


def compare_scorecards(left_dir: Path, right_dir: Path) -> dict[str, Any]:
    left = _scorecard_total(left_dir)
    right = _scorecard_total(right_dir)
    if left is None or right is None:
        return {"available": False, "metrics": {}}

    metrics: dict[str, Any] = {}
    for metric in SCORECARD_METRICS:
        keys = SCORECARD_KEYS.get(metric, (metric,))
        left_value = _canonical(next((left[key] for key in keys if key in left), None))
        right_value = _canonical(
            next((right[key] for key in keys if key in right), None)
        )
        delta = None
        if isinstance(left_value, (int, float)) and isinstance(
            right_value, (int, float)
        ):
            delta = right_value - left_value
        metrics[metric] = {
            "left": left_value,
            "right": right_value,
            "delta": _canonical(delta),
        }
    return {"available": True, "metrics": metrics}


def render_markdown(result: Mapping[str, Any]) -> str:
    counts = result["counts"]
    lines = [
        "# Talent scaling run diff",
        "",
        f"Left: `{result['left']}`",
        f"Right: `{result['right']}`",
        "",
        "## Slots",
        "",
        "| Status | Count |",
        "| --- | ---: |",
    ]
    for status in ("added", "removed", "changed", "rotated", "unchanged"):
        lines.append(f"| {status} | {counts[status]} |")
    lines.append(f"| weak matches | {counts['weak_matches']} |")

    scorecard = result["scorecard"]
    if scorecard["available"]:
        lines.extend(
            [
                "",
                "## Scorecard totals",
                "",
                "| Measure | Left | Right | Delta |",
                "| --- | ---: | ---: | ---: |",
            ]
        )
        for metric in SCORECARD_METRICS:
            row = scorecard["metrics"][metric]
            lines.append(
                f"| {metric} | {row['left']} | {row['right']} | "
                f"{_format_delta(row['delta'])} |"
            )

    lines.extend(["", "## Details", ""])
    if not result["details"]:
        lines.append("No added, removed, or changed slots.")
    else:
        lines.extend(
            [
                "| Talent | Left slot | Right slot | Status | Reason | Diff |",
                "| --- | --- | --- | --- | --- | --- |",
            ]
        )
        for row in result["details"]:
            lines.append(
                "| {talent} | {left} | {right} | {status} | {reason} | {diff} |".format(
                    talent=_cell(row.get("talent_id")),
                    left=_cell(row.get("left_slot_id")),
                    right=_cell(row.get("right_slot_id")),
                    status=row["status"],
                    reason=_cell(row.get("reason")),
                    diff=_cell(_format_diff(row.get("diff"))),
                )
            )
    lines.append("")
    return "\n".join(lines)


def _cell(value: Any) -> str:
    if value is None:
        return "-"
    text = str(value).replace("|", "\\|").replace("\n", " ")
    return text if text else "-"


def _format_delta(value: Any) -> str:
    if value is None:
        return "-"
    if isinstance(value, (int, float)) and value > 0:
        return f"+{value}"
    return str(value)


def _format_diff(diff: Mapping[str, Any] | None) -> str:
    if not diff:
        return "-"
    parts: list[str] = []
    for field in DIFF_VALUE_FIELDS:
        if field not in diff:
            continue
        side = diff[field]
        if isinstance(side, Mapping) and ("left" in side or "right" in side):
            before = _short(side.get("left"))
            after = _short(side.get("right"))
            parts.append(f"{field}: {before} -> {after}")
        else:
            parts.append(f"{field}: {_short(side)}")
    return "; ".join(parts) if parts else "-"


def _short(value: Any) -> str:
    if value is None:
        return "-"
    text = _stable_key(value) if not isinstance(value, str) else value
    return text if len(text) <= 80 else text[:77] + "..."


def output_paths(out: Path) -> tuple[Path, Path]:
    if out.suffix == ".json":
        return out.with_suffix(".md"), out
    md_path = out if out.suffix == ".md" else out.with_suffix(".md")
    return md_path, out.with_suffix(".json")


def write_outputs(result: Mapping[str, Any], markdown: str, out: Path) -> tuple[Path, Path]:
    md_path, json_path = output_paths(out)
    for path in (md_path, json_path):
        path.parent.mkdir(parents=True, exist_ok=True)
    md_path.write_text(markdown + "\n", encoding="utf-8")
    json_path.write_text(
        json.dumps(result, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    return md_path, json_path


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Diff two talent-scaling export runs by slot fingerprint."
    )
    parser.add_argument("--left", required=True, type=Path, help="left export dir")
    parser.add_argument("--right", required=True, type=Path, help="right export dir")
    parser.add_argument(
        "--out",
        type=Path,
        help="write Markdown and JSON to this path (suffix selects primary format)",
    )
    parser.add_argument(
        "--json", action="store_true", help="print JSON instead of Markdown"
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    result = diff_runs(args.left, args.right)
    if args.out is not None:
        md_path, json_path = output_paths(args.out)
        result = {
            **result,
            "outputs": {"markdown": str(md_path), "json": str(json_path)},
        }
        write_outputs(result, render_markdown(result), args.out)
    if args.json:
        print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))
    else:
        print(render_markdown(result), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
