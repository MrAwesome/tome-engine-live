"""Measure extractor output against the independent adjudication fixture.

The comparison is deliberately ordinal: the adjudication fixture describes
display slots in order, and the artifact slots are matched by that same ordinal.
A missing artifact slot is a recall miss; it is never fuzzy-matched to a later
slot.  Only printf tokens and statuses are scored here.  The hand-written
``expected_expression`` text is retained in the report for review, not parsed as
Lua.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Mapping, Sequence

from . import record as record_module

REPORT_NAME = "adjudication-report.json"
ARTIFACT_NAME = "phase0.jsonl"

_CONVERSION_RE = re.compile(
    r"%(?:%|[-+ #0]*\d*(?:\.\d+)?(?:[hlL])?[diouxXeEfFgGcrsa])"
)
_UNRESOLVED_STATUS = "unresolved"
_UNRESOLVED_TOKEN = "%s"


def normalize_token(token: Any) -> str | None:
    """Normalize a printf token for comparison.

    The Lua span probe records only the directive (``%d``), while the
    adjudication fixture writes the directive plus an adjacent literal percent
    (``%d%%``).  ``observed_token`` reconstructs that literal from the format
    string.  This helper also drops the optional zero-padding flag before a
    precision (``%0.2f`` -> ``%.2f``), ignores redundant whitespace, and treats
    ``%i`` as ``%d`` so ordinary formatting variants do not create false
    disagreements.
    """
    if token is None:
        return None
    text = re.sub(r"\s+", " ", str(token)).strip()
    text = re.sub(r"%0\.", "%.", text)
    text = text.replace("%i", "%d")
    return text


def _conversion_matches(format_string: str) -> list[re.Match[str]]:
    return [match for match in _CONVERSION_RE.finditer(format_string) if match.group(0) != "%%"]


def observed_token(slot: Mapping[str, Any], fallback_ordinal: int = 1) -> str | None:
    """Return the artifact's token template for one slot.

    ``display.spec`` holds the directive alone.  When the slot retains the full
    ``format`` string, the directive is paired with an immediately following
    ``%%`` so ``%d%%`` in the fixture can be compared without treating the
    literal percent as a mismatch.  If the format string is unavailable, the
    directive is used as-is.
    """
    display = slot.get("display") or {}
    spec = display.get("spec")
    format_string = slot.get("format")
    if not format_string:
        return normalize_token(spec)

    arg_index = slot.get("arg_index")
    try:
        index = int(arg_index)
    except (TypeError, ValueError):
        index = int(fallback_ordinal)
    conversions = _conversion_matches(str(format_string))
    if not 1 <= index <= len(conversions):
        return normalize_token(spec)
    match = conversions[index - 1]
    token = match.group(0)
    if str(format_string)[match.end() : match.end() + 2] == "%%":
        token += "%%"
    return normalize_token(token)


def _is_unresolved(expected: Mapping[str, Any]) -> bool:
    status = str(expected.get("expected_status") or expected.get("status") or "")
    token = str(expected.get("expected_token") or expected.get("token") or "")
    return status == _UNRESOLVED_STATUS or token.strip() == _UNRESOLVED_TOKEN


def _expected_ordinal(slot: Mapping[str, Any], index: int) -> int:
    try:
        return int(slot["ordinal"])
    except (KeyError, TypeError, ValueError):
        return index + 1


def _actual_ordinal(slot: Mapping[str, Any], index: int) -> int:
    slot_id = str(slot.get("slot_id") or "")
    match = re.search(r":(\d+)$", slot_id)
    if match:
        return int(match.group(1)) + 1
    return index + 1


def _actual_slots(record: Mapping[str, Any] | None) -> dict[int, Mapping[str, Any]]:
    if not record:
        return {}
    slots = list(record.get("slots") or [])
    ordered = sorted(
        enumerate(slots),
        key=lambda item: (_actual_ordinal(item[1], item[0]), item[0]),
    )
    return {_actual_ordinal(slot, index): slot for index, slot in ordered}


def _expected_block(slot: Mapping[str, Any] | None) -> dict[str, Any] | None:
    if slot is None:
        return None
    return {
        "status": slot.get("expected_status") or slot.get("status"),
        "token": slot.get("expected_token") or slot.get("token"),
        "expression": slot.get("expected_expression") or slot.get("expression"),
    }


def _actual_block(slot: Mapping[str, Any] | None) -> dict[str, Any] | None:
    if slot is None:
        return None
    return {
        "status": slot.get("status"),
        "token": observed_token(slot),
        "call": slot.get("call"),
        "transform": slot.get("transform"),
    }


def _load_records(artifacts_dir: Path) -> tuple[Path, list[dict[str, Any]]]:
    path = artifacts_dir / ARTIFACT_NAME
    if not path.exists():
        raise FileNotFoundError(f"missing artifact record file: {path}")
    records = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            records.append(json.loads(line))
    return path, records


def _load_manifest(artifacts_dir: Path) -> dict[str, Any] | None:
    path = artifacts_dir / "manifest.json"
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _fixture_talents(adjudication: Mapping[str, Any]) -> list[dict[str, Any]]:
    talents = adjudication.get("talents") or []
    if isinstance(talents, Mapping):
        return [{"talent_id": key, **value} for key, value in talents.items()]
    return list(talents)


def _parity(records: Sequence[Mapping[str, Any]], manifest: Mapping[str, Any] | None) -> dict[str, Any]:
    if manifest and isinstance(manifest.get("parity"), Mapping):
        parity = manifest["parity"]
        matched = int(parity.get("matched") or 0)
        contexts = int(parity.get("contexts") or 0)
        mismatched = parity.get("mismatched") or []
        return {
            "matched": matched,
            "contexts": contexts,
            "mismatched": len(mismatched),
            "equal": contexts > 0 and matched == contexts and not mismatched,
        }
    matched = sum(int(record.get("parity", {}).get("matched") or 0) for record in records)
    contexts = sum(int(record.get("parity", {}).get("contexts") or 0) for record in records)
    return {
        "matched": matched,
        "contexts": contexts,
        "mismatched": 0,
        "equal": contexts > 0 and matched == contexts,
    }


def build_report(
    *,
    artifacts_dir: Path,
    adjudication: Mapping[str, Any],
    adjudication_path: Path | None = None,
) -> dict[str, Any]:
    """Compare one artifact directory with an adjudication fixture."""
    artifacts_dir = Path(artifacts_dir)
    artifact_path, records = _load_records(artifacts_dir)
    record_by_talent = {str(record.get("talent_id")): record for record in records}
    manifest = _load_manifest(artifacts_dir)

    expected_correlated = 0
    actual_correlated = 0
    matched = 0
    expected_slots_count = 0
    actual_slots_count = 0
    wrong: list[dict[str, Any]] = []
    missed: list[dict[str, Any]] = []
    status_checked = 0
    status_matched = 0
    status_mismatches: list[dict[str, Any]] = []
    token_checked = 0
    token_matched = 0
    token_mismatches: list[dict[str, Any]] = []
    unresolved_slots: list[dict[str, Any]] = []

    for talent in _fixture_talents(adjudication):
        talent_id = str(talent.get("talent_id"))
        expected_slots = list(talent.get("slots") or talent.get("expected_slots") or [])
        expected_slots_count += len(expected_slots)
        expected_by_ordinal = {
            _expected_ordinal(slot, index): slot for index, slot in enumerate(expected_slots)
        }
        actual_by_ordinal = _actual_slots(record_by_talent.get(talent_id))
        actual_slots_count += len(actual_by_ordinal)
        max_ordinal = max([*expected_by_ordinal, *actual_by_ordinal], default=0)

        for ordinal in range(1, max_ordinal + 1):
            expected = expected_by_ordinal.get(ordinal)
            actual = actual_by_ordinal.get(ordinal)
            if expected is not None and _is_unresolved(expected):
                unresolved_slots.append(
                    {
                        "talent_id": talent_id,
                        "ordinal": ordinal,
                        "expected": _expected_block(expected),
                        "actual": _actual_block(actual),
                    }
                )
                continue

            if expected is not None:
                status_checked += 1
                token_checked += 1
                expected_status = str(expected.get("expected_status") or expected.get("status") or "")
                actual_status = str(actual.get("status") or "") if actual else None
                expected_token = normalize_token(
                    expected.get("expected_token") or expected.get("token")
                )
                actual_token = observed_token(actual, ordinal) if actual else None
                status_agrees = actual is not None and actual_status == expected_status
                token_agrees = actual is not None and actual_token == expected_token
                if status_agrees:
                    status_matched += 1
                else:
                    status_mismatches.append(
                        {
                            "talent_id": talent_id,
                            "ordinal": ordinal,
                            "expected": expected_status,
                            "actual": actual_status,
                        }
                    )
                if token_agrees:
                    token_matched += 1
                else:
                    token_mismatches.append(
                        {
                            "talent_id": talent_id,
                            "ordinal": ordinal,
                            "expected": expected_token,
                            "actual": actual_token,
                        }
                    )

                if expected_status == "correlated":
                    expected_correlated += 1
                    if actual is not None and actual_status == "correlated" and token_agrees:
                        matched += 1
                    else:
                        reason = "missing_slot"
                        if actual is None:
                            reason = "missing_slot"
                        elif actual_status != "correlated":
                            reason = "not_correlated"
                        elif not token_agrees:
                            reason = "token_mismatch"
                        missed.append(
                            {
                                "talent_id": talent_id,
                                "ordinal": ordinal,
                                "expected": _expected_block(expected),
                                "actual": _actual_block(actual),
                                "reason": reason,
                            }
                        )

            if actual is not None and str(actual.get("status") or "") == "correlated":
                if expected is None:
                    actual_correlated += 1
                    wrong.append(
                        {
                            "talent_id": talent_id,
                            "ordinal": ordinal,
                            "expected": None,
                            "actual": _actual_block(actual),
                            "reason": "unexpected_slot",
                        }
                    )
                    continue
                actual_correlated += 1
                expected_status = str(expected.get("expected_status") or expected.get("status") or "")
                expected_token = normalize_token(
                    expected.get("expected_token") or expected.get("token")
                )
                token_agrees = observed_token(actual, ordinal) == expected_token
                if expected_status != "correlated":
                    reason = f"expected_{expected_status}"
                elif not token_agrees:
                    reason = "token_mismatch"
                else:
                    continue
                wrong.append(
                    {
                        "talent_id": talent_id,
                        "ordinal": ordinal,
                        "expected": _expected_block(expected),
                        "actual": _actual_block(actual),
                        "reason": reason,
                    }
                )

    precision = (matched / actual_correlated) if actual_correlated else None
    recall = (matched / expected_correlated) if expected_correlated else None
    parity = _parity(records, manifest)
    report = {
        "schema": "talent-scaling-adjudication-report",
        "schema_version": 1,
        "adjudication": {
            "path": str(adjudication_path) if adjudication_path is not None else None,
            "sha256": (
                record_module.sha256_bytes(Path(adjudication_path).read_bytes())
                if adjudication_path is not None
                else None
            ),
        },
        "artifacts": {
            "path": str(artifacts_dir),
            "record_file": str(artifact_path),
            "records": len(records),
            "manifest": manifest is not None,
        },
        "counts": {
            "expected_slots": expected_slots_count,
            "actual_slots": actual_slots_count,
            "expected_correlated": expected_correlated,
            "actual_correlated": actual_correlated,
            "matched": matched,
            "wrong_attributions": len(wrong),
            "missed_correlated": len(missed),
            "unresolved": len(unresolved_slots),
            "status_checked": status_checked,
            "status_matched": status_matched,
            "token_checked": token_checked,
            "token_matched": token_matched,
        },
        "precision": precision,
        "recall": recall,
        "wrong_attributions": wrong,
        "missed_correlated": missed,
        "status_agreement": {
            "checked": status_checked,
            "matched": status_matched,
            "mismatches": status_mismatches,
        },
        "token_agreement": {
            "checked": token_checked,
            "matched": token_matched,
            "mismatches": token_mismatches,
        },
        "unresolved": {
            "count": len(unresolved_slots),
            "slots": unresolved_slots,
        },
        "parity": parity,
        "notes": [
            "adjudication expectations are independent of extractor code and output",
            "slots are matched by per-talent ordinal; missing artifact slots are recall misses",
            "tokens compare normalized printf directives; unresolved/%s expectations are reported separately",
            "precision = matched / actual correlated; recall = matched / expected correlated",
        ],
    }
    return record_module.json_safe(report)


def write_report(report: Mapping[str, Any], out_dir: Path) -> Path:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / REPORT_NAME
    payload = record_module.canonical_dumps(record_module.json_safe(report)) + "\n"
    path.write_text(payload, encoding="utf-8")
    return path


def run(
    *,
    artifacts_dir: Path,
    adjudication_path: Path,
    out_dir: Path,
) -> tuple[dict[str, Any], Path]:
    adjudication = json.loads(Path(adjudication_path).read_text(encoding="utf-8"))
    report = build_report(
        artifacts_dir=Path(artifacts_dir),
        adjudication=adjudication,
        adjudication_path=Path(adjudication_path),
    )
    return report, write_report(report, Path(out_dir))
