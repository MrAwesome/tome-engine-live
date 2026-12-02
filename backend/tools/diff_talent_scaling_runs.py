#!/usr/bin/env python3
"""Diff two talent-scaling export runs by slot fingerprint.

Slot ids are assigned in render order, so re-running the extractor against
unchanged source can renumber every ``talent:ordinal`` id.  Pairing slots by id
therefore produces a large, fake diff.  This tool pairs slots by their recorded
call instead:

* slots with a recorded call use
  ``(talent_id, call.fn, call.source, call.line, tuple(args))``;
* slots without a recorded call fall back to
  ``(talent_id, template, tuple(args))`` and are reported as *weak* matches.

Fingerprints are not unique on their own: a talent can call the same function
with the same arguments more than once.  Duplicates are paired by slot ordinal
within the fingerprint bucket, so repeated calls are not collapsed into one
match.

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
    """Return a JSON-stable value with sorted mapping keys."""
    if isinstance(value, Mapping):
        return {str(key): _canonical(value[key]) for key in sorted(value)}
    if isinstance(value, (list, tuple)):
        return [_canonical(item) for item in value]
    if isinstance(value, float) and value != value:  # NaN
        return "nan"
    return value


def _stable_key(value: Any) -> str:
    return json.dumps(_canonical(value), sort_keys=True, separators=(",", ":"))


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


def fingerprint(entry: Mapping[str, Any]) -> tuple[str, bool, dict[str, Any]]:
    """Return ``(key, weak, description)`` for a slot."""
    talent_id = entry.get("talent_id")
    call = entry.get("call")
    raw_args = entry.get("args")
    if raw_args is None and isinstance(call, Mapping):
        raw_args = call.get("args")
    args = _canonical(raw_args or [])
    if isinstance(call, Mapping) and call.get("fn"):
        parts = [
            talent_id,
            call.get("fn"),
            call.get("source"),
            call.get("line"),
            args,
        ]
        description = {
            "kind": "call",
            "talent_id": talent_id,
            "fn": call.get("fn"),
            "source": call.get("source"),
            "line": call.get("line"),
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
    return {field: _canonical(entry.get(field)) for field in CONTENT_FIELDS}


def _value_snapshot(entry: Mapping[str, Any], side: str) -> dict[str, Any]:
    snapshot: dict[str, Any] = {}
    for field in DIFF_VALUE_FIELDS:
        if entry.get(field) is not None:
            snapshot[field] = {side: _canonical(entry.get(field))}
    return snapshot


def _compact_diff(
    left: Mapping[str, Any], right: Mapping[str, Any]
) -> tuple[dict[str, Any], list[str]]:
    """Return ``(field diff, changed field names)`` for a changed pair."""
    changed: list[str] = []
    values: dict[str, Any] = {}
    for field in CONTENT_FIELDS:
        if _canonical(left.get(field)) != _canonical(right.get(field)):
            changed.append(field)
    for field in DIFF_VALUE_FIELDS:
        before = _canonical(left.get(field))
        after = _canonical(right.get(field))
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


def diff_runs(left_dir: Path, right_dir: Path) -> dict[str, Any]:
    left_slots = load_slots(left_dir)
    right_slots = load_slots(right_dir)

    left_groups: dict[str, list[dict[str, Any]]] = {}
    right_groups: dict[str, list[dict[str, Any]]] = {}
    descriptions: dict[str, dict[str, Any]] = {}
    weak_keys: set[str] = set()

    for target, slots in ((left_groups, left_slots), (right_groups, right_slots)):
        for entry in slots:
            key, weak, description = fingerprint(entry)
            target.setdefault(key, []).append(entry)
            descriptions.setdefault(key, description)
            if weak:
                weak_keys.add(key)

    counts = {
        "added": 0,
        "removed": 0,
        "changed": 0,
        "unchanged": 0,
        "rotated": 0,
    }
    details: list[dict[str, Any]] = []
    weak_matches = 0

    for key in sorted(set(left_groups) | set(right_groups)):
        left_group = _sort_group(left_groups.get(key, []))
        right_group = _sort_group(right_groups.get(key, []))
        pairs = min(len(left_group), len(right_group))
        if pairs and key in weak_keys:
            weak_matches += pairs

        for index in range(pairs):
            left_entry = left_group[index]
            right_entry = right_group[index]
            left_slot = str(left_entry.get("slot_id"))
            right_slot = str(right_entry.get("slot_id"))
            left_content = _content(left_entry)
            right_content = _content(right_entry)
            weak = key in weak_keys

            if left_content == right_content:
                if left_slot == right_slot:
                    counts["unchanged"] += 1
                else:
                    counts["rotated"] += 1
                continue

            values, changed_fields = _compact_diff(left_entry, right_entry)
            counts["changed"] += 1
            reason = "value change: " + ", ".join(changed_fields)
            if weak:
                reason += " (weak fingerprint)"
            details.append(
                {
                    "talent_id": left_entry.get("talent_id")
                    or right_entry.get("talent_id"),
                    "left_slot_id": left_slot,
                    "right_slot_id": right_slot,
                    "status": "changed",
                    "reason": reason,
                    "weak": weak,
                    "fingerprint": descriptions[key],
                    "changed_fields": changed_fields,
                    "diff": values,
                    "left_status": left_entry.get("status"),
                    "right_status": right_entry.get("status"),
                }
            )

        for entry in left_group[pairs:]:
            counts["removed"] += 1
            slot_id = str(entry.get("slot_id"))
            reason = "no matching fingerprint in right export"
            if key in weak_keys:
                reason += " (weak fingerprint)"
            details.append(
                {
                    "talent_id": entry.get("talent_id"),
                    "left_slot_id": slot_id,
                    "right_slot_id": None,
                    "status": "removed",
                    "reason": reason,
                    "weak": key in weak_keys,
                    "fingerprint": descriptions[key],
                    "changed_fields": [],
                    "diff": _value_snapshot(entry, "left"),
                    "left_status": entry.get("status"),
                    "right_status": None,
                }
            )

        for entry in right_group[pairs:]:
            counts["added"] += 1
            slot_id = str(entry.get("slot_id"))
            reason = "no matching fingerprint in left export"
            if key in weak_keys:
                reason += " (weak fingerprint)"
            details.append(
                {
                    "talent_id": entry.get("talent_id"),
                    "left_slot_id": None,
                    "right_slot_id": slot_id,
                    "status": "added",
                    "reason": reason,
                    "weak": key in weak_keys,
                    "fingerprint": descriptions[key],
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
        left_value = next((left[key] for key in keys if key in left), None)
        right_value = next((right[key] for key in keys if key in right), None)
        delta = None
        if isinstance(left_value, (int, float)) and isinstance(
            right_value, (int, float)
        ):
            delta = right_value - left_value
        metrics[metric] = {
            "left": left_value,
            "right": right_value,
            "delta": delta,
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
        json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8"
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
        print(json.dumps(result, indent=2, sort_keys=True))
    else:
        print(render_markdown(result), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
