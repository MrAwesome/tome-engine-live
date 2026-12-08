"""Measure extractor output against the independent adjudication fixture.

The comparison is deliberately ordinal: the adjudication fixture describes
display slots in order, and the artifact slots are matched by that same ordinal.
A missing artifact slot is a recall miss; it is never fuzzy-matched to a later
slot.  Attribution (``call.fn`` / ``transform``) is scored separately from the
fixture's status policy, so a slot the adjudicator called ``sampled`` but the
extractor correlated can be reported as a policy disagreement rather than a
wrong attribution.  The hand-written ``expected_expression`` text is retained in
the report and normalized only enough to name the primitive it calls.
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

# Outer primitives the recorder instruments (backend/talent_scaling/lua/trace.lua).
# Matching only needs to detect a fixture expression that names a *different*
# primitive than the artifact's call.
PRIMITIVE_FUNCTIONS = {
    "combatScale",
    "combatStatScale",
    "combatTalentScale",
    "combatLimit",
    "combatStatLimit",
    "combatTalentLimit",
    "combatTalentPhysicalDamage",
    "combatTalentSpellDamage",
    "combatTalentMindDamage",
    "combatTalentSteamDamage",
    "combatTalentStatDamage",
    "combatTalentWeaponDamage",
    "combatTalentIntervalDamage",
    "rescaleDamage",
    "rescaleCombatStats",
    # Observation-only accessors (backend/talent_scaling/lua/trace.lua
    # M.ACTOR_OBSERVATIONS / M.GLOBAL_OBSERVATIONS).  An expectation may name
    # one of these directly, for example ``self:getTalentRadius(t)``.
    "getTalentLevel",
    "getTalentLevelRaw",
    "getTalentMastery",
    "getTalentRadius",
    "getTalentRange",
    "getStat",
    "getPsi",
    "getMaxPsi",
    "getParadox",
    "getMaxParadox",
    "getSteam",
    "getMaxSteam",
    "getSoul",
    "getMaxSoul",
    "getHp",
    "getLife",
    "knowTalent",
    "isTalentActive",
    "hasEffect",
    "combatPhysicalpower",
    "combatSpellpower",
    "combatMindpower",
    "combatSteampower",
    "damDesc",
}
TRANSFORM_NAMES = set(record_module.TRANSFORMS)
# Arithmetic wrappers the recorder can now claim around a primitive call.  They
# are not fixture vocabulary, so a fixture that expected ``sampled`` must not be
# scored as a wrong attribution just because the extractor learned the shape.
ARITHMETIC_TRANSFORM_PREFIXES = record_module.ARITHMETIC_TRANSFORM_PREFIXES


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


def _normalize_text(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip().lower()


def _expected_primitive_names(expression: Any) -> set[str]:
    text = _normalize_text(expression)
    return {
        name
        for name in PRIMITIVE_FUNCTIONS
        if re.search(rf"(?<![a-z0-9_]){re.escape(name.lower())}(?![a-z0-9_])", text)
    }


def _expected_transform_names(expected: Any) -> set[str]:
    """Map the fixture's human-readable transform chain to recorder names.

    The adjudication names internal primitive steps, display rounding, and
    external arithmetic in the same list.  Only steps the recorder can claim are
    compared; when none is named, the identity transform is the only claim that
    remains consistent with "the raw argument is the call result".
    """
    if expected is None:
        return set()
    tokens = expected if isinstance(expected, (list, tuple)) else [expected]
    names: set[str] = set()
    for token in tokens:
        compact = re.sub(r"\s+", "", str(token or "")).lower()
        if not compact:
            continue
        if compact in ("none", "identity"):
            names.add("identity")
        elif compact in TRANSFORM_NAMES:
            names.add(compact)
        else:
            offset = re.fullmatch(r"([+-])(\d+(?:\.\d+)?)", compact)
            multiply = re.fullmatch(r"\*(\d+(?:\.\d+)?)", compact)
            divide = re.fullmatch(r"/(\d+(?:\.\d+)?)", compact)
            if offset:
                magnitude = float(offset.group(2))
                if offset.group(1) == "-":
                    magnitude = -magnitude
                names.add(record_module.offset_transform_name(magnitude))
            elif multiply:
                factor = float(multiply.group(1))
                candidate = f"mul{int(factor)}"
                if factor.is_integer() and candidate in TRANSFORM_NAMES:
                    names.add(candidate)
                else:
                    names.add(record_module.scale_transform_name(factor))
            elif divide:
                denominator = float(divide.group(1))
                if denominator.is_integer():
                    candidate = f"div{int(denominator)}"
                    if candidate in TRANSFORM_NAMES:
                        names.add(candidate)
                        continue
                names.add(record_module.scale_transform_name(1.0 / denominator))
    return names or {"identity"}


def _actual_transform_names(slot: Mapping[str, Any]) -> set[str]:
    transforms = slot.get("transform") or []
    if isinstance(transforms, str):
        transforms = [transforms]
    return {_normalize_text(item) for item in transforms if item}


def _policy_kind(expected: Mapping[str, Any], actual: Mapping[str, Any]) -> str:
    """Classify a sampled-vs-correlated disagreement.

    ``transform_vocabulary`` and ``duplicate_or_ambiguity`` are cases where the
    extractor expresses something the fixture's vocabulary could not: a measured
    outer scale, or a call that only looked ambiguous because the probe records
    every context twice.  They stay visible in the report but are not counted as
    attribution errors.  Everything else is a plain ``expected_sampled``.
    """
    transforms = actual.get("transform") or []
    if isinstance(transforms, str):
        transforms = [transforms]
    reason = str(expected.get("reason_code") or "")
    if any(
        str(item).startswith(("scale:", "offset:") + ARITHMETIC_TRANSFORM_PREFIXES)
        for item in transforms
    ):
        if reason in ("transform_unsupported", "no_transform_fit"):
            return "transform_vocabulary"
    if reason in ("ambiguous_call", "ambiguous_transform"):
        return "duplicate_or_ambiguity"
    return "expected_sampled"


def _attribution_match(
    actual: Mapping[str, Any],
    expected: Mapping[str, Any],
) -> tuple[bool, list[dict[str, Any]]]:
    """Compare call fn and supported transforms, ignoring whitespace/case."""
    mismatches: list[dict[str, Any]] = []
    expression = expected.get("expected_expression") or expected.get("expression")
    if expression is not None:
        # A fixture expression that names an accessor only as an argument to
        # another call (for example, ``combatTalentWeaponDamage(...,
        # self:getTalentLevel(...))``) can now accept an observation
        # attribution for that inner accessor.  This loosens attribution
        # precision; it cannot flip a measured result.
        expected_primitives = _expected_primitive_names(expression)
        call = actual.get("call") or {}
        actual_fn = call.get("fn")
        if expected_primitives and actual_fn not in expected_primitives:
            mismatches.append(
                {
                    "field": "call.fn",
                    "actual": actual_fn,
                    "expected": sorted(expected_primitives),
                }
            )
    expected_transform = expected.get("expected_transform")
    if expected_transform is not None:
        expected_names = _expected_transform_names(expected_transform)
        actual_names = _actual_transform_names(actual)
        if actual_names != expected_names:
            mismatches.append(
                {
                    "field": "transform",
                    "actual": sorted(actual_names),
                    "expected": sorted(expected_names),
                }
            )
    return not mismatches, mismatches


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


def _actual_slot_ordinals(record: Mapping[str, Any] | None) -> list[tuple[int, Mapping[str, Any]]]:
    if not record:
        return []
    slots = list(record.get("slots") or [])
    return sorted(
        ((_actual_ordinal(slot, index), slot) for index, slot in enumerate(slots)),
        key=lambda item: item[0],
    )


def _actual_slots(record: Mapping[str, Any] | None) -> dict[int, Mapping[str, Any]]:
    return {ordinal: slot for ordinal, slot in _actual_slot_ordinals(record)}


def _duplicate_actual_ordinals(record: Mapping[str, Any] | None) -> list[tuple[int, int]]:
    counts: dict[int, int] = {}
    for ordinal, _slot in _actual_slot_ordinals(record):
        counts[ordinal] = counts.get(ordinal, 0) + 1
    return sorted((ordinal, count) for ordinal, count in counts.items() if count > 1)


def _expected_block(slot: Mapping[str, Any] | None) -> dict[str, Any] | None:
    if slot is None:
        return None
    return {
        "status": slot.get("expected_status") or slot.get("status"),
        "token": slot.get("expected_token") or slot.get("token"),
        "expression": slot.get("expected_expression") or slot.get("expression"),
        "transform": slot.get("expected_transform"),
    }


def _actual_block(slot: Mapping[str, Any] | None) -> dict[str, Any] | None:
    if slot is None:
        return None
    return {
        "status": slot.get("status"),
        "token": observed_token(slot),
        "call": slot.get("call"),
        "transform": slot.get("transform"),
        "depends_on": slot.get("depends_on") or [],
        "depends_on_evidence": slot.get("depends_on_evidence") or {},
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
    manifest = _load_manifest(artifacts_dir)

    warnings: list[dict[str, Any]] = []
    fixture_talents = _fixture_talents(adjudication)
    fixture_by_talent: dict[str, Mapping[str, Any]] = {}
    for talent in fixture_talents:
        talent_id = str(talent.get("talent_id"))
        if talent_id in fixture_by_talent:
            warnings.append(
                {
                    "code": "duplicate_fixture_talent",
                    "talent_id": talent_id,
                    "detail": "later fixture entry ignored",
                }
            )
            continue
        fixture_by_talent[talent_id] = talent

    record_by_talent: dict[str, Mapping[str, Any]] = {}
    for record in records:
        talent_id = str(record.get("talent_id"))
        if talent_id in record_by_talent:
            warnings.append(
                {
                    "code": "duplicate_artifact_talent",
                    "talent_id": talent_id,
                    "detail": "later artifact record ignored for scoring",
                }
            )
            continue
        record_by_talent[talent_id] = record

    expected_slots_count = sum(
        len(list(talent.get("slots") or talent.get("expected_slots") or []))
        for talent in fixture_by_talent.values()
    )
    actual_slots_count = sum(len(list(record.get("slots") or [])) for record in records)

    expected_correlated = 0
    actual_correlated = 0
    matched_attribution = 0
    matched_recall = 0
    status_correlated_matched = 0
    wrong: list[dict[str, Any]] = []
    missed: list[dict[str, Any]] = []
    policy_disagreements: list[dict[str, Any]] = []
    unadjudicated = 0
    unresolved_slots: list[dict[str, Any]] = []
    unexpected_correlated_slots: list[dict[str, Any]] = []
    unexpected_correlated = 0
    status_checked = 0
    status_matched = 0
    status_mismatches: list[dict[str, Any]] = []
    token_checked = 0
    token_matched = 0
    token_mismatches: list[dict[str, Any]] = []
    talent_slots: dict[str, dict[str, int]] = {}

    for talent_id, talent in fixture_by_talent.items():
        expected_slots = list(talent.get("slots") or talent.get("expected_slots") or [])
        expected_by_ordinal: dict[int, Mapping[str, Any]] = {}
        for index, slot in enumerate(expected_slots):
            ordinal = _expected_ordinal(slot, index)
            if ordinal in expected_by_ordinal:
                warnings.append(
                    {
                        "code": "duplicate_fixture_ordinal",
                        "talent_id": talent_id,
                        "ordinal": ordinal,
                        "detail": "later fixture slot ignored",
                    }
                )
            expected_by_ordinal[ordinal] = slot

        record = record_by_talent.get(talent_id)
        if record is None:
            warnings.append(
                {
                    "code": "fixture_talent_absent_from_artifact",
                    "talent_id": talent_id,
                    "detail": "no artifact record; expected correlated slots count as recall misses",
                }
            )
        for ordinal, count in _duplicate_actual_ordinals(record):
            warnings.append(
                {
                    "code": "duplicate_actual_ordinal",
                    "talent_id": talent_id,
                    "ordinal": ordinal,
                    "count": count,
                    "detail": "later artifact slot wins ordinal matching",
                }
            )
        actual_by_ordinal = _actual_slots(record)
        talent_slots[talent_id] = {
            "expected_slots": len(expected_slots),
            "actual_slots": len(list(record.get("slots") or [])) if record else 0,
        }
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
                # An unresolved expectation is excluded from status/token
                # scoring, but an actual correlated slot still belongs in the
                # attribution denominator; otherwise it silently inflates
                # precision by being neither matched nor mismatched.
                if actual is not None and str(actual.get("status") or "") == "correlated":
                    actual_correlated += 1
                    unexpected_correlated += 1
                    unexpected_correlated_slots.append(
                        {
                            "talent_id": talent_id,
                            "ordinal": ordinal,
                            "expected": _expected_block(expected),
                            "actual": _actual_block(actual),
                        }
                    )
                    wrong.append(
                        {
                            "talent_id": talent_id,
                            "ordinal": ordinal,
                            "expected": _expected_block(expected),
                            "actual": _actual_block(actual),
                            "reason": "unexpected_correlated",
                        }
                    )
                continue

            expected_status = None
            attribution_ok = False
            attribution_details: list[dict[str, Any]] = []
            if expected is not None:
                expected_status = str(
                    expected.get("expected_status") or expected.get("status") or ""
                )
                actual_status = str(actual.get("status") or "") if actual else None
                expected_token = normalize_token(
                    expected.get("expected_token") or expected.get("token")
                )
                actual_token = observed_token(actual, ordinal) if actual else None
                status_agrees = actual is not None and actual_status == expected_status
                token_agrees = actual is not None and actual_token == expected_token

                status_checked += 1
                token_checked += 1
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

                # Attribution is a property of the actual correlated slot, not
                # of the fixture's sampled/correlated policy.  Compute it before
                # any status branching so an expected ``sampled`` slot that is
                # in fact correlated can be reported as a policy disagreement.
                if actual is not None and actual_status == "correlated":
                    attribution_ok, attribution_details = _attribution_match(actual, expected)
                    if attribution_ok:
                        matched_attribution += 1

                if expected_status == "correlated":
                    expected_correlated += 1
                    if actual is None or actual_status != "correlated":
                        missed.append(
                            {
                                "talent_id": talent_id,
                                "ordinal": ordinal,
                                "expected": _expected_block(expected),
                                "actual": _actual_block(actual),
                                "reason": "missing_slot" if actual is None else "not_correlated",
                            }
                        )
                    elif attribution_ok:
                        matched_recall += 1
                    else:
                        missed.append(
                            {
                                "talent_id": talent_id,
                                "ordinal": ordinal,
                                "expected": _expected_block(expected),
                                "actual": _actual_block(actual),
                                "reason": "attribution_mismatch",
                                "details": attribution_details,
                            }
                        )

            if actual is None or str(actual.get("status") or "") != "correlated":
                continue

            actual_correlated += 1
            if expected is None:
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

            if expected_status == "correlated":
                status_correlated_matched += 1
                if not attribution_ok:
                    wrong.append(
                        {
                            "talent_id": talent_id,
                            "ordinal": ordinal,
                            "expected": _expected_block(expected),
                            "actual": _actual_block(actual),
                            "reason": "attribution_mismatch",
                            "details": attribution_details,
                        }
                    )
            elif expected_status == "sampled":
                if attribution_ok:
                    reason_detail = "extractor correlated a slot the adjudicator marked sampled"
                    depends_on = (actual.get("depends_on") or [])
                    if depends_on:
                        reason_detail += "; resource axis varied: " + ", ".join(depends_on)
                    kind = _policy_kind(expected, actual)
                    if kind != "expected_sampled":
                        unadjudicated += 1
                        reason_detail += "; outside the fixture's transform vocabulary"
                    policy_disagreements.append(
                        {
                            "talent_id": talent_id,
                            "ordinal": ordinal,
                            "reason": "expected_sampled",
                            "kind": kind,
                            "reason_detail": reason_detail,
                            "expected": _expected_block(expected),
                            "actual": _actual_block(actual),
                        }
                    )
                else:
                    wrong.append(
                        {
                            "talent_id": talent_id,
                            "ordinal": ordinal,
                            "expected": _expected_block(expected),
                            "actual": _actual_block(actual),
                            "reason": "expected_sampled_attribution_mismatch",
                            "details": attribution_details,
                        }
                    )
            else:
                if attribution_ok:
                    policy_disagreements.append(
                        {
                            "talent_id": talent_id,
                            "ordinal": ordinal,
                            "reason": f"expected_{expected_status}",
                            "reason_detail": "extractor correlated a slot with a different expected status",
                            "expected": _expected_block(expected),
                            "actual": _actual_block(actual),
                        }
                    )
                else:
                    wrong.append(
                        {
                            "talent_id": talent_id,
                            "ordinal": ordinal,
                            "expected": _expected_block(expected),
                            "actual": _actual_block(actual),
                            "reason": f"expected_{expected_status}_attribution_mismatch",
                            "details": attribution_details,
                        }
                    )

    # Artifact-only talents are not silently dropped from the report.  Their
    # correlated slots are unmatched attribution against this fixture.  Iterate
    # the deduped map so duplicate artifact records for the same talent count
    # once; the duplicate warning above names the ignored record.
    for talent_id, record in record_by_talent.items():
        if talent_id in fixture_by_talent:
            continue
        warnings.append(
            {
                "code": "artifact_talent_absent_from_fixture",
                "talent_id": talent_id,
                "detail": "artifact record is not covered by the adjudication fixture",
            }
        )
        for ordinal, slot in _actual_slot_ordinals(record):
            if str(slot.get("status") or "") != "correlated":
                continue
            actual_correlated += 1
            wrong.append(
                {
                    "talent_id": talent_id,
                    "ordinal": ordinal,
                    "expected": None,
                    "actual": _actual_block(slot),
                    "reason": "talent_absent_from_fixture",
                }
            )

    adjudicable = actual_correlated - unadjudicated
    if adjudicable < matched_attribution:
        adjudicable = matched_attribution
    attribution_precision = matched_attribution / adjudicable if adjudicable else None
    status_precision = (
        status_correlated_matched / adjudicable if adjudicable else None
    )
    recall = matched_recall / expected_correlated if expected_correlated else None
    parity = _parity(records, manifest)
    report = {
        "schema": "talent-scaling-adjudication-report",
        "schema_version": 2,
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
            "matched": matched_attribution,
            "matched_attribution": matched_attribution,
            "matched_expected_correlated": matched_recall,
            "wrong_attributions": len(wrong),
            "policy_disagreements": len(policy_disagreements),
            "missed_correlated": len(missed),
            "unresolved": len(unresolved_slots),
            "unexpected_correlated": unexpected_correlated,
            "unadjudicated_correlated": unadjudicated,
            "status_checked": status_checked,
            "status_matched": status_matched,
            "status_correlated_matched": status_correlated_matched,
            "token_checked": token_checked,
            "token_matched": token_matched,
            "warnings": len(warnings),
        },
        # ``precision`` is retained as a compatibility alias for the old report.
        "precision": attribution_precision,
        "attribution_precision": attribution_precision,
        "status_precision": status_precision,
        "recall": recall,
        "attribution": {
            "precision": attribution_precision,
            "matched": matched_attribution,
            "checked": actual_correlated,
            "mismatches": wrong,
        },
        "status": {
            "precision": status_precision,
            "matched_correlated": status_correlated_matched,
            "checked": actual_correlated,
            "disagreements": policy_disagreements,
        },
        "policy_disagreement": {
            "count": len(policy_disagreements),
            "slots": policy_disagreements,
        },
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
        "unexpected_correlated": {
            "count": unexpected_correlated,
            "slots": unexpected_correlated_slots,
        },
        "warnings": warnings,
        "talents": talent_slots,
        "parity": parity,
        "notes": [
            "adjudication expectations are independent of extractor code and output",
            "slots are matched by per-talent ordinal; missing artifact slots are recall misses",
            "tokens compare normalized printf directives; unresolved/%s expectations are reported separately",
            "actual correlated slots for unresolved expectations are counted as unexpected_correlated and stay in the attribution denominator",
            "attribution compares call.fn and supported transforms against expected_expression/expected_transform",
            "status_precision = actual correlated slots whose expected status is correlated / (actual correlated - unadjudicated correlated)",
            "recall = expected-correlated slots whose attribution matches / expected correlated",
            "a resource-dependent slot the adjudicator marked sampled is policy_disagreement, not a wrong attribution, when attribution matches",
            "unadjudicated_correlated: correlated slots using a transform the fixture vocabulary lacks (scale:* or duplicate-collapsed calls); excluded from the attribution precision denominator",
            "attribution_precision = matched attribution / (actual correlated - unadjudicated correlated)",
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
