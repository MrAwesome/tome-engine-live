"""Command-line orchestration for the talent scaling extractor."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import platform
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Mapping, Sequence

from . import export as export_module
from . import probe as probe_module
from . import record as record_module
from . import scorecard as scorecard_module
from . import validate as validate_module

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
BACKEND_LUA_DIR = BACKEND_DIR / "lua"
SCALING_DIR = BACKEND_DIR / "talent_scaling"
SCALING_LUA_DIR = SCALING_DIR / "lua"
DEFAULT_OUT = SCALING_DIR / ".artifacts/phase1a"
ADJUDICATION_PATH = BACKEND_DIR / "fixtures/scaling/phase0/adjudication.json"
PHASE1_ADJUDICATION_PATH = BACKEND_DIR / "fixtures/scaling/phase1/adjudication.json"
PHASE0_GRID = "phase0"
BASELINE_GRID = "baseline"
DEFAULT_GRID = BASELINE_GRID
PROTOTYPE_TALENTS = [
    "T_THICK_SKIN",
    "T_ARMOUR_TRAINING",
    "T_THUNDERCLAP",
    "T_DUAL_STRIKE",
    "T_FLURRY",
    "T_FLAME",
    "T_KINETIC_LEECH",
    "T_THERMAL_LEECH",
    "T_THROW_BOMB",
    "T_EARTHEN_MISSILES",
]
EXCLUDED_TALENTS = {
    "T_ATTACK": {
        "reason_code": "hidden_always",
        "reason_detail": "first pass does not apply the T_ATTACK carve-out",
    }
}


def _player(stats: int = 40, psi: int = 40, level: int = 25) -> dict[str, Any]:
    return {
        "level": level,
        "max_life": 400,
        "life": 400,
        "stats": {
            "str": stats,
            "dex": stats,
            "mag": stats,
            "wil": stats,
            "cun": stats,
            "con": stats,
        },
        "inc_stats": {},
        "resists": {},
        "resists_cap": {},
        "resists_pen": {},
        "inc_damage": {},
        "damage_affinity": {},
        "flat_damage_armor": {},
        "descriptor": {},
        "psi": psi,
    }


def _derived(psi: int = 40, powers: int = 100, *, phase0: bool = False) -> dict[str, Any]:
    derived = {
        "physicalpower": powers,
        "spellpower": powers,
        "mindpower": powers,
        "steampower": powers,
        "physical_crit": 10,
        "spell_crit": 10,
        "mind_crit": 10,
        "physical_save": 20,
        "spell_save": 20,
        "mental_save": 20,
        "psi": psi,
        "max_psi": 100,
        "paradox": 100,
        "max_paradox": 300,
    }
    if not phase0:
        derived.update({"steam": 0, "max_steam": 100, "shield_block": 0})
    return derived


def _phase0_axes() -> list[tuple[str, dict[str, Any]]]:
    return [
        ("baseline", {"effective_level": 3.0, "raw_level": 3.0, "mastery": 1.3, "stats": 40, "psi": 40, "powers": 100}),
        ("level1", {"effective_level": 1.0, "raw_level": 1.0, "mastery": 1.3, "stats": 40, "psi": 40, "powers": 100}),
        ("level5", {"effective_level": 5.0, "raw_level": 5.0, "mastery": 1.3, "stats": 40, "psi": 40, "powers": 100}),
        ("mastery10", {"effective_level": 3.0, "raw_level": 3.0, "mastery": 1.0, "stats": 40, "psi": 40, "powers": 100}),
        ("stats-low", {"effective_level": 3.0, "raw_level": 3.0, "mastery": 1.3, "stats": 10, "psi": 40, "powers": 100}),
        ("stats-high", {"effective_level": 3.0, "raw_level": 3.0, "mastery": 1.3, "stats": 100, "psi": 40, "powers": 100}),
        ("powers-high", {"effective_level": 3.0, "raw_level": 3.0, "mastery": 1.3, "stats": 40, "psi": 40, "powers": 150}),
        ("psi-low", {"effective_level": 3.0, "raw_level": 3.0, "mastery": 1.3, "stats": 40, "psi": 10, "powers": 100}),
        ("psi-high", {"effective_level": 3.0, "raw_level": 3.0, "mastery": 1.3, "stats": 40, "psi": 90, "powers": 100}),
    ]


def _semantic_context(context: Mapping[str, Any]) -> dict[str, Any]:
    return {
        key: copy.deepcopy(value)
        for key, value in context.items()
        if key
        not in (
            "context_id",
            "pass",
            "record_key",
            "plain_key",
            "context_hash",
            "record",
            "plain",
        )
    }


def _context_hash(context: Mapping[str, Any]) -> str:
    payload = _semantic_context(context)
    return record_module.sha256_bytes(record_module.canonical_dumps(payload).encode("utf-8"))


def _context_run_id(grid: str, contexts: Sequence[Mapping[str, Any]]) -> str:
    payload = {
        "grid": grid,
        "contexts": [_semantic_context(context) for context in contexts],
    }
    digest = record_module.sha256_bytes(record_module.canonical_dumps(payload).encode("utf-8"))
    return f"{grid}:{digest[:16]}"


def _finalize_contexts(
    grid: str,
    contexts: list[dict[str, Any]],
    run_id: str | None = None,
) -> list[dict[str, Any]]:
    run_id = run_id or _context_run_id(grid, contexts)
    for context in contexts:
        context["context_hash"] = _context_hash(context)
        context_id = str(context["context_id"])
        context["record_key"] = f"record:{run_id}:{context_id}"
        context["plain_key"] = f"plain:{run_id}:{context_id}"
    return contexts


def build_contexts(grid: str = DEFAULT_GRID, run_id: str | None = None) -> list[dict[str, Any]]:
    """Build the Phase 0 or Phase 1 baseline one-factor-at-a-time grid."""
    if grid == PHASE0_GRID:
        contexts = []
        for context_id, axis in _phase0_axes():
            context = {
                "context_id": context_id,
                "pass": PHASE0_GRID,
                "effective_level": axis["effective_level"],
                "raw_level": axis["raw_level"],
                "mastery": axis["mastery"],
                "player": _player(stats=axis["stats"], psi=axis["psi"]),
                "derived": _derived(psi=axis["psi"], powers=axis["powers"], phase0=True),
                "talents": {},
            }
            contexts.append(context)
        return _finalize_contexts(PHASE0_GRID, contexts, run_id=run_id)

    if grid != BASELINE_GRID:
        raise ValueError(f"unknown context grid: {grid!r}")

    baseline = {
        "context_id": "baseline",
        "pass": BASELINE_GRID,
        "effective_level": 2.0,
        "raw_level": 2.0,
        "mastery": 1.15,
        "player": _player(stats=40, psi=40),
        "derived": _derived(psi=40, powers=50),
        "talents": {},
    }
    contexts: list[dict[str, Any]] = [baseline]

    def variant(context_id: str, **fields: Any) -> dict[str, Any]:
        context = copy.deepcopy(baseline)
        context["context_id"] = context_id
        for key, value in fields.items():
            if key in ("player", "derived", "talents"):
                context[key] = copy.deepcopy(value)
            else:
                context[key] = value
        return context

    for level in (1.0, 3.0, 5.0):
        contexts.append(variant(f"effective-{int(level)}", effective_level=level))
    # Half levels separate floor() from round() on continuous talent-level
    # curves: combatTalentScale interpolates with power 0.5
    # (game/modules/tome/class/interface/Combat.lua:1544).  Without them the
    # argument's fractional part never crosses 0.5 in this grid.
    for level in (1.5, 2.5, 3.5, 4.5):
        contexts.append(variant(f"effective-{level}", effective_level=level))
    for level in (0.0, 1.0, 5.0):
        contexts.append(variant(f"raw-{int(level)}", raw_level=level))
    for mastery in (1.0, 1.3):
        contexts.append(variant(f"mastery-{mastery:.1f}", mastery=mastery))
    for stat in ("str", "dex", "mag", "wil", "cun", "con"):
        for value in (10, 100):
            player = _player(stats=40, psi=40)
            player["stats"][stat] = value
            contexts.append(variant(f"{stat}-{value}", player=player))
    for power in ("physicalpower", "spellpower", "mindpower"):
        derived = _derived(psi=40, powers=50)
        derived[power] = 100
        contexts.append(variant(f"{power}-100", derived=derived))
    # Player level is an input to the display in its own right: some talents
    # multiply by an expression of ``self.level`` (for example
    # game/modules/tome/data/talents/celestial/dirge.lua:275), so a constant
    # outer scale is only provably constant if this axis is present.
    for level in (1, 10, 50):
        player = _player(stats=40, psi=40, level=level)
        contexts.append(variant(f"player-level-{level}", player=player))
    # Stress contexts expose clamps: a ratio that looks constant can be
    # ``min(call, cap)`` if the cap never binds on the ordinary grid.
    contexts.append(
        variant("stress-powers", derived=_derived(psi=40, powers=1000))
    )
    contexts.append(
        variant("stress-stats", player=_player(stats=200, psi=40))
    )
    return _finalize_contexts(BASELINE_GRID, contexts, run_id=run_id)


def _observations_from_contexts(contexts: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    observations: list[dict[str, Any]] = []
    for context in contexts:
        events = (context.get("record") or {}).get("events") or {}
        observations.extend(events.get("observations") or [])
    return observations


def _slot_varies(slot: Mapping[str, Any], context_ids: Sequence[str]) -> bool:
    values = slot.get("values") or {}
    present = [str(values[context_id]) for context_id in context_ids if context_id in values]
    return len(set(present)) > 1


def _set_resource(context: dict[str, Any], name: str, value: int) -> None:
    """Change one resource value while leaving its paired maximum pinned."""
    player = context.setdefault("player", {})
    derived = context.setdefault("derived", {})
    player[name] = value
    derived[name] = value


def build_targeted_contexts(
    talent_id: str,
    baseline_contexts: Sequence[Mapping[str, Any]],
    observations: Sequence[Mapping[str, Any]],
    slots: Sequence[Mapping[str, Any]],
    *,
    cap: int = 20,
) -> list[dict[str, Any]]:
    """Generate the targeted pass from observation-only accessor records.

    Axes that pass one did not observe are skipped.  The result is capped at
    ``cap`` contexts and excludes semantic duplicates of pass one.
    """
    base = next(
        (context for context in baseline_contexts if context.get("context_id") == "baseline"),
        baseline_contexts[0] if baseline_contexts else None,
    )
    if base is None:
        return []
    base_semantic = _semantic_context(base)
    pass_one_hashes = {_context_hash(context) for context in baseline_contexts}
    seen = set(pass_one_hashes)
    targeted: list[dict[str, Any]] = []

    def add(label: str, mutate: Any) -> None:
        if len(targeted) >= cap:
            return
        context = copy.deepcopy(base_semantic)
        context["context_id"] = f"{talent_id}:{label}"
        context["pass"] = "targeted"
        mutate(context)
        digest = _context_hash(context)
        if digest in seen:
            return
        seen.add(digest)
        targeted.append(context)

    observed = {str(item.get("fn")) for item in observations}
    resource_specs = {
        "paradox": ("getParadox", "getMaxParadox", 300),
        "psi": ("getPsi", "getMaxPsi", 100),
        "steam": ("getSteam", "getMaxSteam", 100),
        "shield_block": ("getShieldBlock", None, 100),
    }
    for name, (value_fn, max_fn, high) in resource_specs.items():
        if value_fn not in observed and (max_fn is None or max_fn not in observed):
            continue
        add(f"resource-{name}-low", lambda context, name=name: _set_resource(context, name, 0))
        add(f"resource-{name}-high", lambda context, name=name, high=high: _set_resource(context, name, high))

    referenced: list[str] = []
    for item in observations:
        if str(item.get("fn")) not in ("getTalentLevel", "getTalentLevelRaw"):
            continue
        args = item.get("args") or []
        if not args:
            continue
        talent = args[0]
        if isinstance(talent, str) and talent.startswith("T_") and talent != talent_id and talent not in referenced:
            referenced.append(talent)
    for ref in referenced[:4]:
        def set_ref(context: dict[str, Any], ref: str = ref, level: int = 0) -> None:
            context["talents"] = {ref: level}
        add(f"ref-{ref}-0", lambda context, ref=ref: set_ref(context, ref, 0))
        add(f"ref-{ref}-5", lambda context, ref=ref: set_ref(context, ref, 5))

    axis_groups = [
        ("effective", ["baseline", "effective-1", "effective-3", "effective-5"], "effective_level", 4.0),
        ("raw", ["baseline", "raw-0", "raw-1", "raw-5"], "raw_level", 3.0),
        ("mastery", ["baseline", "mastery-1.0", "mastery-1.3"], "mastery", 1.2),
    ]
    for stat in ("str", "dex", "mag", "wil", "cun", "con"):
        axis_groups.append(
            (stat, ["baseline", f"{stat}-10", f"{stat}-100"], stat, 55)
        )
    for power in ("physicalpower", "spellpower", "mindpower"):
        axis_groups.append(
            (power, ["baseline", f"{power}-100"], power, 75)
        )

    for axis, context_ids, field, interior in axis_groups:
        if not any(_slot_varies(slot, context_ids) for slot in slots):
            continue
        if field in ("effective_level", "raw_level", "mastery"):
            add(
                f"interior-{axis}",
                lambda context, field=field, interior=interior: context.__setitem__(field, interior),
            )
        elif field in ("str", "dex", "mag", "wil", "cun", "con"):
            def set_stat(context: dict[str, Any], field: str = field, interior: Any = interior) -> None:
                context.setdefault("player", {}).setdefault("stats", {})[field] = interior
            add(f"interior-{axis}", set_stat)
        else:
            def set_power(context: dict[str, Any], field: str = field, interior: Any = interior) -> None:
                context.setdefault("derived", {})[field] = interior
            add(f"interior-{axis}", set_power)
    return targeted


def _load_adjudication() -> dict[str, Any] | None:
    try:
        return json.loads(ADJUDICATION_PATH.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except json.JSONDecodeError as exc:
        raise SystemExit(f"{ADJUDICATION_PATH} is not valid JSON: {exc}") from exc


def _git(root: Path, *args: str) -> str | None:
    try:
        result = subprocess.run(
            ["git", "-C", str(root), *args],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    return result.stdout.strip() or None


def _engine_identity(
    root: Path,
    hello: Mapping[str, Any],
    addons: Sequence[probe_module.Addon] = (),
    skipped_addons: Sequence[Mapping[str, Any]] = (),
    identity_root: Path | None = None,
) -> dict[str, Any]:
    engine = hello.get("engine") or {}
    source = identity_root or root
    identity: dict[str, Any] = {
        "root": str(source),
        "version": engine.get("version"),
        "git_tag": _git(source, "describe", "--tags", "--always", "--dirty"),
        "commit": _git(source, "rev-parse", "HEAD"),

        "lua_version": engine.get("lua_version"),
        "luajit_version": engine.get("luajit_version"),
        "talent_count": engine.get("talent_count"),
        "addons": [addon.manifest_entry() for addon in addons],
    }
    if skipped_addons:
        identity["addons_skipped"] = [dict(item) for item in skipped_addons]
    return identity


def _talent_origin(
    meta: Mapping[str, Any],
    addons: Sequence[probe_module.Addon],
) -> tuple[str, str | None]:
    """Return ``(source_kind, addon_id)`` from engine metadata.

    Primary source is the engine-provided category origin: the module loader
    stamps each talent type with its source tag
    (``game/modules/tome/data/talents.lua:43-53``), which the probe forwards as
    ``addon_id`` (``backend/talent_scaling/lua/probe.lua:talent_source``).  An
    allowlisted short name means DLC; ``@vanilla@`` or absence means base.

    ``t._dlc`` (``backend/lua/tip/engine.lua:255``) is kept only as a secondary
    hint for older records.  It is nil in practice: ``tip.util.getDlc``
    (``backend/lua/tip/utils.lua:159-169``) matches ``source[2] == 'dlc'``, while
    addon data mounts at ``/data-<short>/``.  A base talent patched by an addon
    (``T_STONE_FORTRESS``) keeps the vanilla tag and is reported as base.
    Nothing here infers origin from the talent id.
    """
    by_key = {addon.addon_key: addon.short_name for addon in addons}
    by_dir = {addon.dir_name: addon.short_name for addon in addons}
    by_short = {addon.short_name: addon.short_name for addon in addons}

    def resolve(value: Any) -> str | None:
        if not value:
            return None
        text = str(value)
        candidates = [text]
        if text.startswith("tome-"):
            candidates.append(text[len("tome-") :])
        for candidate in candidates:
            for mapping in (by_key, by_dir, by_short):
                if candidate in mapping:
                    return mapping[candidate]
        return None

    addon_id = resolve(meta.get("addon_id"))
    if addon_id:
        return "dlc", addon_id
    addon_id = resolve(meta.get("dlc"))
    if addon_id:
        return "dlc", addon_id
    return "base", None


def _build_talent_record(
    talent_id: str,
    name: str | None,
    contexts: Sequence[Mapping[str, Any]],
    *,
    detail: str = "full",
    source: str = "base",
    source_kind: str | None = None,
    addon_id: str | None = None,
    context_hashes: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    slots = record_module.classify_slots(talent_id, contexts)
    parity = record_module.parity_for_talent(contexts)
    rendered_contexts = [
        context
        for context in contexts
        if (context.get("record") or {}).get("ok")
        and ((context.get("record") or {}).get("talent") or {}).get("description")
    ]
    rendered = bool(rendered_contexts)
    status = record_module.talent_status(rendered, slots)
    warnings: list[str] = []
    for context in contexts:
        talent = (context.get("record") or {}).get("talent") or {}
        for warning in talent.get("warnings") or []:
            if warning not in warnings:
                warnings.append(warning)
    calls: dict[str, Any] = {}
    formats: dict[str, Any] = {}
    observations: dict[str, Any] = {}
    texts: dict[str, Any] = {}
    errors: dict[str, Any] = {}
    for context in contexts:
        context_id = str(context.get("context_id"))
        record = context.get("record") or {}
        plain = context.get("plain") or {}
        events = record.get("events") or {}
        calls[context_id] = events.get("calls") or []
        formats[context_id] = events.get("formats") or []
        observations[context_id] = events.get("observations") or []
        texts[context_id] = {
            "record": (record.get("talent") or {}).get("description"),
            "plain": (plain.get("talent") or {}).get("description"),
        }
        if record.get("error") or plain.get("error"):
            errors[context_id] = {
                "record": record.get("error"),
                "plain": plain.get("error"),
            }
    record = {
        "talent_id": talent_id,
        "name": name,
        "source": source,
        "source_kind": source_kind or ("base" if source == "base" else "dlc"),
        "dlc_id": None,
        "addon_id": addon_id,
        "rendered_talent_id": talent_id,
        "status": status,
        "contexts": [str(context.get("context_id")) for context in contexts],
        "calls": calls,
        "formats": formats,
        "observations": observations,
        "texts": texts,
        "errors": errors,
        "slots": slots,
        "parity": parity,
        "warnings": warnings,
    }
    if detail == "summary":
        for key in ("calls", "formats", "observations", "texts"):
            record.pop(key, None)
        hashes = context_hashes or {}
        record["context_hashes"] = {
            str(context.get("context_id")): hashes.get(str(context.get("context_id")))
            for context in contexts
        }
    return record


def _coverage_row_for_talent(
    record: Mapping[str, Any],
    contexts: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    rendered = any(
        (context.get("record") or {}).get("ok")
        and ((context.get("record") or {}).get("talent") or {}).get("description")
        for context in contexts
    )
    status = str(record["status"])
    return record_module.coverage_row(
        talent_id=str(record["talent_id"]),
        name=record.get("name"),
        source=str(record.get("source") or "base"),
        status=status,
        reason_code=None if status in ("rendered", "rendered_partial") else "render_error",
        reason_detail=None if status in ("rendered", "rendered_partial") else "render or extraction failed",
        rendered=rendered,
        slots=record.get("slots") or [],
        warnings=record.get("warnings") or [],
        source_kind=record.get("source_kind"),
        addon_id=record.get("addon_id"),
    )


def _coverage_row_for_excluded(
    talent_id: str,
    meta: Mapping[str, Any] | None,
    *,
    source_kind: str = "base",
    addon_id: str | None = None,
) -> dict[str, Any]:
    info = EXCLUDED_TALENTS.get(talent_id, {"reason_code": "unknown", "reason_detail": None})
    return record_module.coverage_row(
        talent_id=talent_id,
        name=(meta or {}).get("name"),
        source="base",
        status="excluded",
        reason_code=info["reason_code"],
        reason_detail=info["reason_detail"],
        rendered=False,
        slots=[],
        source_kind=source_kind,
        addon_id=addon_id,
    )


def _write_outputs(
    *,
    out_dir: Path,
    coverage_rows: Sequence[Mapping[str, Any]],
    talent_records: Sequence[Mapping[str, Any]],
    manifest_base: Mapping[str, Any],
    contexts: Sequence[Mapping[str, Any]] = (),
    targeted_contexts: Mapping[str, Sequence[Mapping[str, Any]]] | None = None,
    grid: str | None = None,
    run_id: str | None = None,
) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    coverage_bytes = "".join(record_module.canonical_line(row) for row in coverage_rows).encode("utf-8")
    phase0_bytes = "".join(record_module.canonical_line(row) for row in talent_records).encode("utf-8")
    contexts_payload = {
        "grid": grid,
        "run_id": run_id,
        "contexts": list(contexts),
        "targeted": {str(key): list(value) for key, value in (targeted_contexts or {}).items()},
    }
    contexts_bytes = record_module.canonical_line(contexts_payload).encode("utf-8")
    (out_dir / "coverage.jsonl").write_bytes(coverage_bytes)
    (out_dir / "phase0.jsonl").write_bytes(phase0_bytes)
    (out_dir / "contexts.json").write_bytes(contexts_bytes)

    counts = record_module.reconcile_coverage(coverage_rows)
    excluded_rows = [
        {
            "talent_id": row["talent_id"],
            "status": row["status"],
            "reason_code": row["reason_code"],
            "reason_detail": row["reason_detail"],
        }
        for row in coverage_rows
        if row.get("status") == "excluded"
    ]
    slot_summary = record_module.summarize_slots(talent_records)
    slot_status: dict[str, int] = {}
    slot_reasons: dict[str, int] = {}
    for record in talent_records:
        for slot in record.get("slots", []):
            status = str(slot.get("status"))
            slot_status[status] = slot_status.get(status, 0) + 1
            reason = slot.get("reason_code")
            if reason:
                slot_reasons[str(reason)] = slot_reasons.get(str(reason), 0) + 1
    parity = {
        "contexts": sum(int(record.get("parity", {}).get("contexts", 0)) for record in talent_records),
        "matched": sum(int(record.get("parity", {}).get("matched", 0)) for record in talent_records),
        "mismatched": [
            {"talent_id": record.get("talent_id"), "contexts": record.get("parity", {}).get("mismatched")}
            for record in talent_records
            if not record.get("parity", {}).get("equal")
        ],
    }
    context_hashes = {str(context.get("context_id")): context.get("context_hash") for context in contexts}
    targeted_hashes = {
        str(talent): {
            str(context.get("context_id")): context.get("context_hash")
            for context in talent_contexts
        }
        for talent, talent_contexts in (targeted_contexts or {}).items()
    }
    grid_hash = record_module.sha256_bytes(
        record_module.canonical_dumps(
            {"pass_one": context_hashes, "targeted": targeted_hashes}
        ).encode("utf-8")
    )
    manifest = {
        **manifest_base,
        "counts": counts,
        "excluded_rows": excluded_rows,
        "slots": {
            **slot_summary,
            "by_status": dict(sorted(slot_status.items())),
            "by_reason_code": dict(sorted(slot_reasons.items())),
        },
        "parity": parity,
        "contexts": {
            "grid": grid,
            "run_id": run_id,
            "passes": {
                "pass_one": {
                    "context_count": len(contexts),
                    "context_hashes": context_hashes,
                },
                "targeted": {
                    "context_count": sum(len(value) for value in targeted_hashes.values()),
                    "context_hashes": targeted_hashes,
                },
            },
            "context_count": len(contexts),
            "context_hashes": context_hashes,
            "grid_hash": grid_hash,
            "targeted": targeted_hashes,
            "targeted_count": sum(len(value) for value in targeted_hashes.values()),
        },
        "hashes": {
            "coverage.jsonl": record_module.sha256_bytes(coverage_bytes),
            "phase0.jsonl": record_module.sha256_bytes(phase0_bytes),
            "contexts.json": record_module.sha256_bytes(contexts_bytes),
        },
        "protocol_version": record_module.PROTOCOL_VERSION,
        "files": {
            "coverage": "coverage.jsonl",
            "phase0": "phase0.jsonl",
            "contexts": "contexts.json",
            "manifest": "manifest.json",
        },
    }
    manifest_bytes = record_module.canonical_line(manifest).encode("utf-8")
    (out_dir / "manifest.json").write_bytes(manifest_bytes)
    return manifest


def _select_all_candidates(
    entries: Sequence[Mapping[str, Any]],
    limit: int | None = None,
) -> tuple[list[Mapping[str, Any]], list[str], dict[str, Any]]:
    """Select visible candidates deterministically and publish enumerate totals."""
    ids = [str(entry.get("id")) for entry in entries if entry.get("id") is not None]
    if len(ids) != len(set(ids)):
        raise ValueError("enumerate returned duplicate talent ids")
    visible = sorted(
        (
            entry
            for entry in entries
            if entry.get("visible")
            and str(entry.get("id")) not in EXCLUDED_TALENTS
        ),
        key=lambda entry: str(entry.get("id")),
    )
    selected_entries = visible[:limit] if limit is not None else visible
    selected = [str(entry["id"]) for entry in selected_entries]
    candidate_ids = sorted(set(selected) | set(EXCLUDED_TALENTS))
    reasons: dict[str, int] = {}
    for entry in entries:
        if not entry.get("visible"):
            reason = str(entry.get("reason") or "unknown")
            reasons[reason] = reasons.get(reason, 0) + 1
    summary = {
        "total": len(entries),
        "visible": len(visible),
        "not_visible": len(entries) - len(visible),
        "not_visible_by_reason": dict(sorted(reasons.items())),
        "selected": len(selected),
        "limit": limit,
    }
    return selected_entries, candidate_ids, summary


def _first_error(record: Mapping[str, Any]) -> str | None:
    for errors in (record.get("errors") or {}).values():
        if not isinstance(errors, Mapping):
            continue
        for key in ("record", "plain"):
            if errors.get(key):
                return str(errors[key])
    return None


class _JsonlStream:
    """Append-only canonical JSONL writer with byte and hash accounting."""

    def __init__(self, path: Path):
        self.path = path
        self.handle = path.open("wb")
        self.digest = hashlib.sha256()
        self.bytes = 0
        self.lines = 0

    def write(self, row: Mapping[str, Any]) -> None:
        data = record_module.canonical_line(row).encode("utf-8")
        self.handle.write(data)
        self.digest.update(data)
        self.bytes += len(data)
        self.lines += 1

    def close(self) -> None:
        if self.handle is not None:
            self.handle.flush()
            self.handle.close()
            self.handle = None

    def info(self) -> dict[str, Any]:
        return {
            "bytes": self.bytes,
            "sha256": self.digest.hexdigest(),
            "lines": self.lines,
        }


def _write_manifest_file(out_dir: Path, manifest: Mapping[str, Any]) -> None:
    (out_dir / "manifest.json").write_bytes(
        record_module.canonical_line(manifest).encode("utf-8")
    )


def _progress_line(
    *,
    done: int,
    total: int,
    started: float,
    failures: int,
    stream: Any,
) -> None:
    elapsed = max(time.perf_counter() - started, 1e-9)
    rate = done / elapsed
    eta = (total - done) / rate if rate > 0 else 0.0
    print(
        f"progress: {done}/{total} talents, "
        f"{elapsed:.1f}s elapsed, ETA {eta:.1f}s, {failures} failures",
        file=stream,
        flush=True,
    )


def _extract_all_with_probe(
    *,
    probe: probe_module.LuaProbe,
    hello: Mapping[str, Any],
    tome_root: Path,
    out_dir: Path,
    contexts: Sequence[Mapping[str, Any]],
    run_id: str,
    grid: str,
    detail: str,
    limit: int | None,
    command: str,
    luajit: str,
    started: float,
    deterministic_pairs: bool = False,
    addons: Sequence[probe_module.Addon] = (),
    skipped_addons: Sequence[Mapping[str, Any]] = (),
    identity_root: Path | None = None,
    stderr: Any = None,
) -> dict[str, Any]:
    """Render the full candidate set while writing append-only artifacts."""
    stderr = stderr if stderr is not None else sys.stderr
    out_dir.mkdir(parents=True, exist_ok=True)
    enumerated = probe.enumerate_talents()
    if not enumerated.get("ok", True):
        raise probe_module.ProbeError(
            f"enumerate failed: {enumerated.get('error')!r}"
        )
    entries = list(enumerated.get("talents") or [])
    expected = (hello.get("engine") or {}).get("talent_count")
    if expected is not None and len(entries) != int(expected):
        raise probe_module.ProbeError(
            "enumerate returned %d talents, engine reports %d"
            % (len(entries), int(expected))
        )
    entries_by_id = {str(entry.get("id")): entry for entry in entries}
    selected_entries, candidate_ids, enumerate_summary = _select_all_candidates(
        entries, limit
    )
    selected = [str(entry["id"]) for entry in selected_entries]
    total = len(candidate_ids)
    context_hashes = {
        str(context.get("context_id")): context.get("context_hash")
        for context in contexts
    }
    manifest: dict[str, Any] = {
        "complete": False,
        "status": "running",
        "engine": _engine_identity(
            tome_root, hello, addons, skipped_addons, identity_root
        ),
        "runtime": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "luajit": luajit,
        },
        "command": command,
        "selected_talents": selected,
        "candidate_ids": candidate_ids,
        "excluded_talents": EXCLUDED_TALENTS,
        "context_grid": grid,
        "context_ids": [str(context.get("context_id")) for context in contexts],
        "determinism": {"sorted_pairs": bool(deterministic_pairs)},
        "enumerate": enumerate_summary,
        "files": {
            "coverage": "coverage.jsonl",
            "phase1": "phase1.jsonl",
            "contexts": "contexts.jsonl",
            "manifest": "manifest.json",
        },
    }
    _write_manifest_file(out_dir, manifest)

    phase1_stream = _JsonlStream(out_dir / "phase1.jsonl")
    coverage_stream = _JsonlStream(out_dir / "coverage.jsonl")
    contexts_stream = _JsonlStream(out_dir / "contexts.jsonl")
    counts = {
        "candidate_count": 0,
        "rendered": 0,
        "rendered_partial": 0,
        "excluded": 0,
        "failed": 0,
        "unsupported": 0,
        "unstable": 0,
    }
    slot_summary = {"found": 0, "correlated": 0, "sampled": 0, "static_text": 0}
    slot_status: dict[str, int] = {}
    slot_reasons: dict[str, int] = {}
    parity = {"contexts": 0, "matched": 0, "mismatched": []}
    excluded_rows: list[dict[str, Any]] = []
    targeted_count = 0

    def record_coverage(row: Mapping[str, Any]) -> None:
        coverage_stream.write(row)
        counts["candidate_count"] += 1
        counts[str(row["status"])] += 1
        if row.get("status") == "excluded":
            excluded_rows.append(
                {
                    "talent_id": row["talent_id"],
                    "status": row["status"],
                    "reason_code": row["reason_code"],
                    "reason_detail": row["reason_detail"],
                }
            )

    def record_talent(record: Mapping[str, Any]) -> None:
        phase1_stream.write(record)
        for slot in record.get("slots") or []:
            slot_summary["found"] += 1
            status = str(slot.get("status"))
            slot_status[status] = slot_status.get(status, 0) + 1
            reason = slot.get("reason_code")
            if reason:
                slot_reasons[str(reason)] = slot_reasons.get(str(reason), 0) + 1
            if status == "correlated":
                slot_summary["correlated"] += 1
            elif status == "static" and slot.get("kind") == "text":
                slot_summary["static_text"] += 1
            else:
                slot_summary["sampled"] += 1
        talent_parity = record.get("parity") or {}
        parity["contexts"] += int(talent_parity.get("contexts", 0))
        parity["matched"] += int(talent_parity.get("matched", 0))
        if talent_parity and not talent_parity.get("equal", True):
            parity["mismatched"].append(
                {
                    "talent_id": record.get("talent_id"),
                    "contexts": talent_parity.get("mismatched"),
                }
            )

    try:
        for done, talent_id in enumerate(candidate_ids, start=1):
            meta = entries_by_id.get(talent_id) or {}
            source = str(meta.get("source") or "base")
            source_kind, addon_id = _talent_origin(meta, addons)
            if talent_id in EXCLUDED_TALENTS:
                row = _coverage_row_for_excluded(
                    talent_id,
                    meta,
                    source_kind=source_kind,
                    addon_id=addon_id,
                )
                record_coverage(row)
                contexts_stream.write(
                    {
                        "talent_id": talent_id,
                        "grid": grid,
                        "run_id": run_id,
                        "contexts": [],
                        "targeted": [],
                        "excluded": True,
                    }
                )
            else:
                try:
                    response = probe.extract(
                        talent_id,
                        contexts,
                        deterministic_pairs=deterministic_pairs,
                    )
                    pass_one = list(response.get("contexts") or [])
                    combined = list(pass_one)
                    targeted: list[dict[str, Any]] = []
                    if grid != PHASE0_GRID and pass_one and response.get("ok", True):
                        pass_one_slots = record_module.classify_slots(talent_id, pass_one)
                        observations = _observations_from_contexts(pass_one)
                        targeted = build_targeted_contexts(
                            talent_id,
                            contexts,
                            observations,
                            pass_one_slots,
                        )
                        if targeted:
                            targeted = _finalize_contexts(
                                BASELINE_GRID,
                                targeted,
                                run_id=f"{run_id}:{talent_id}",
                            )
                            try:
                                targeted_response = probe.extract(
                                    talent_id,
                                    targeted,
                                    deterministic_pairs=deterministic_pairs,
                                )
                                combined.extend(targeted_response.get("contexts") or [])
                            except probe_module.ProbeError:
                                targeted = []
                    talent_hashes = dict(context_hashes)
                    for context in targeted:
                        talent_hashes[str(context.get("context_id"))] = context.get(
                            "context_hash"
                        )
                    record = _build_talent_record(
                        talent_id,
                        meta.get("name"),
                        combined,
                        detail=detail,
                        source=source,
                        source_kind=source_kind,
                        addon_id=addon_id,
                        context_hashes=talent_hashes,
                    )
                    row = _coverage_row_for_talent(record, combined)
                    error_detail = _first_error(record) or response.get("error")
                    if row["status"] == "failed" and error_detail:
                        row = record_module.coverage_row(
                            talent_id=talent_id,
                            name=meta.get("name"),
                            source=source,
                            status="failed",
                            reason_code="render_error",
                            reason_detail=str(error_detail),
                            rendered=False,
                            slots=record.get("slots") or [],
                            warnings=record.get("warnings") or [],
                            source_kind=source_kind,
                            addon_id=addon_id,
                        )
                    targeted_count += len(targeted)
                    record_talent(record)
                    record_coverage(row)
                    contexts_stream.write(
                        {
                            "talent_id": talent_id,
                            "grid": grid,
                            "run_id": run_id,
                            "contexts": list(contexts),
                            "targeted": targeted,
                        }
                    )
                except Exception as exc:  # keep one bad talent from aborting the run
                    error = f"{type(exc).__name__}: {exc}"
                    record = {
                        "talent_id": talent_id,
                        "name": meta.get("name"),
                        "source": source,
                        "source_kind": source_kind,
                        "dlc_id": None,
                        "addon_id": addon_id,
                        "rendered_talent_id": talent_id,
                        "status": "failed",
                        "contexts": [],
                        "errors": {"fatal": error},
                        "slots": [],
                        "parity": {
                            "contexts": 0,
                            "matched": 0,
                            "mismatched": [],
                            "equal": True,
                        },
                        "warnings": [],
                    }
                    if detail == "summary":
                        record["context_hashes"] = {}
                    record_talent(record)
                    record_coverage(
                        record_module.coverage_row(
                            talent_id=talent_id,
                            name=meta.get("name"),
                            source=source,
                            status="failed",
                            reason_code="render_error",
                            reason_detail=error,
                            rendered=False,
                            slots=[],
                            source_kind=source_kind,
                            addon_id=addon_id,
                        )
                    )
                    contexts_stream.write(
                        {
                            "talent_id": talent_id,
                            "grid": grid,
                            "run_id": run_id,
                            "contexts": [],
                            "targeted": [],
                            "error": error,
                        }
                    )
            if done % 50 == 0:
                _progress_line(
                    done=done,
                    total=total,
                    started=started,
                    failures=counts["failed"],
                    stream=stderr,
                )
    finally:
        phase1_stream.close()
        coverage_stream.close()
        contexts_stream.close()

    status_total = sum(
        counts[status]
        for status in (
            "rendered",
            "rendered_partial",
            "excluded",
            "failed",
            "unsupported",
            "unstable",
        )
    )
    reconciled = (
        counts["candidate_count"] == total
        and counts["candidate_count"] == status_total
        and coverage_stream.info()["lines"] == total
    )
    if not reconciled:
        raise RuntimeError(
            "coverage reconciliation failed: "
            f"candidate_count={counts['candidate_count']} "
            f"total={total} status_total={status_total}"
        )
    counts["reconciled"] = True
    artifacts = {
        "coverage.jsonl": coverage_stream.info(),
        "phase1.jsonl": phase1_stream.info(),
        "contexts.jsonl": contexts_stream.info(),
    }
    manifest.update(
        {
            "complete": True,
            "status": "complete",
            "counts": counts,
            "excluded_rows": excluded_rows,
            "slots": {
                **slot_summary,
                "by_status": dict(sorted(slot_status.items())),
                "by_reason_code": dict(sorted(slot_reasons.items())),
            },
            "parity": parity,
            "contexts": {
                "grid": grid,
                "run_id": run_id,
                "passes": {
                    "pass_one": {
                        "context_count": len(contexts),
                        "context_hashes": context_hashes,
                    },
                    "targeted": {
                        "context_count": targeted_count,
                    },
                },
                "context_count": len(contexts),
                "context_hashes": context_hashes,
                "targeted_count": targeted_count,
                "artifact": "contexts.jsonl",
            },
            "artifacts": artifacts,
            "hashes": {
                name: info["sha256"] for name, info in artifacts.items()
            },
            "reconciliation": {
                "candidate_count": counts["candidate_count"],
                "status_total": status_total,
                "rendered": counts["rendered"] + counts["rendered_partial"],
                "excluded": counts["excluded"],
                "failed": counts["failed"],
                "coverage_rows": coverage_stream.info()["lines"],
                "reconciled": reconciled,
            },
            "runtime": {
                **manifest["runtime"],
                "duration_seconds": round(time.perf_counter() - started, 3),
            },
        }
    )
    # The manifest reports its own byte size too.  Iterate to a fixed point
    # because adding the field changes the serialized length by a few digits.
    for _ in range(8):
        size = len(record_module.canonical_line(manifest).encode("utf-8"))
        if manifest["artifacts"].get("manifest.json", {}).get("bytes") == size:
            break
        manifest["artifacts"]["manifest.json"] = {"bytes": size}
    _write_manifest_file(out_dir, manifest)
    return manifest


def run_extract_all(
    *,
    tome_root: Path,
    out_dir: Path,
    luajit: str,
    startup_timeout: float,
    request_timeout: float,
    command: str,
    grid: str = DEFAULT_GRID,
    limit: int | None = None,
    detail: str = "summary",
    deterministic_pairs: bool = False,
    addons: Sequence[probe_module.Addon] = (),
    skipped_addons: Sequence[Mapping[str, Any]] = (),
    identity_root: Path | None = None,
) -> dict[str, Any]:
    """Render every visible candidate with streaming output."""
    started = time.perf_counter()
    out_dir = out_dir.expanduser()
    runtime_dir = out_dir / "runtime"
    version_dir, version = probe_module.prepare_runtime(
        tome_root, runtime_dir, addons=addons
    )
    contexts = build_contexts(grid)
    run_id = _context_run_id(grid, contexts)
    stderr_path = out_dir / "probe.stderr.log"
    stderr_handle = stderr_path.open("ab")
    try:
        with probe_module.LuaProbe(
            runtime_dir=version_dir.parent,
            version=version,
            backend_lua_dir=BACKEND_LUA_DIR,
            scaling_lua_dir=SCALING_LUA_DIR,
            luajit=luajit,
            startup_timeout=startup_timeout,
            request_timeout=request_timeout,
            stderr=stderr_handle,
        ) as probe:
            hello = probe.hello()
            return _extract_all_with_probe(
                probe=probe,
                hello=hello,
                tome_root=tome_root,
                out_dir=out_dir,
                contexts=contexts,
                run_id=run_id,
                grid=grid,
                detail=detail,
                limit=limit,
                deterministic_pairs=deterministic_pairs,
                addons=addons,
                skipped_addons=skipped_addons,
                identity_root=identity_root,
                command=command,
                luajit=luajit,
                started=started,
                stderr=sys.stderr,
            )
    finally:
        stderr_handle.close()


def run_extract(
    *,
    talents: Sequence[str],
    tome_root: Path,
    out_dir: Path,
    luajit: str,
    startup_timeout: float,
    request_timeout: float,
    command: str,
    grid: str = DEFAULT_GRID,
    deterministic_pairs: bool = False,
    addons: Sequence[probe_module.Addon] = (),
    skipped_addons: Sequence[Mapping[str, Any]] = (),
    identity_root: Path | None = None,
) -> dict[str, Any]:
    started = time.perf_counter()
    selected = []
    for talent in talents:
        talent = str(talent).upper()
        if talent and talent not in selected:
            selected.append(talent)

    out_dir = out_dir.expanduser()
    runtime_dir = out_dir / "runtime"
    version_dir, version = probe_module.prepare_runtime(
        tome_root, runtime_dir, addons=addons
    )
    contexts = build_contexts(grid)
    run_id = _context_run_id(grid, contexts)
    adjudication = _load_adjudication()

    stderr_path = out_dir / "probe.stderr.log"
    stderr_handle = stderr_path.open("ab")
    talent_records: list[dict[str, Any]] = []
    coverage_rows: list[dict[str, Any]] = []
    targeted_by_talent: dict[str, list[dict[str, Any]]] = {}
    meta_by_id: dict[str, Any] = {}
    try:
        with probe_module.LuaProbe(
            runtime_dir=version_dir.parent,
            version=version,
            backend_lua_dir=BACKEND_LUA_DIR,
            scaling_lua_dir=SCALING_LUA_DIR,
            luajit=luajit,
            startup_timeout=startup_timeout,
            request_timeout=request_timeout,
            stderr=stderr_handle,
        ) as probe:
            hello = probe.hello()
            meta_response = probe.talent_meta(list(selected) + list(EXCLUDED_TALENTS))
            meta_by_id = {
                str(item.get("id")): item for item in meta_response.get("talents") or []
            }
            for talent_id in selected:
                meta = meta_by_id.get(talent_id) or {}
                source = str(meta.get("source") or "base")
                source_kind, addon_id = _talent_origin(meta, addons)
                try:
                    response = probe.extract(
                        talent_id,
                        contexts,
                        deterministic_pairs=deterministic_pairs,
                    )
                except probe_module.ProbeError as exc:
                    response = {
                        "ok": False,
                        "error": str(exc),
                        "talent_id": talent_id,
                        "contexts": [
                            {
                                "context_id": context["context_id"],
                                "record": {"ok": False, "error": str(exc)},
                                "plain": {"ok": False, "error": str(exc)},
                            }
                            for context in contexts
                        ],
                    }
                pass_one = list(response.get("contexts") or [])
                combined = list(pass_one)
                targeted: list[dict[str, Any]] = []
                if grid != PHASE0_GRID and pass_one and response.get("ok", True):
                    pass_one_slots = record_module.classify_slots(talent_id, pass_one)
                    observations = _observations_from_contexts(pass_one)
                    targeted = build_targeted_contexts(
                        talent_id,
                        contexts,
                        observations,
                        pass_one_slots,
                    )
                    if targeted:
                        targeted = _finalize_contexts(
                            BASELINE_GRID,
                            targeted,
                            run_id=f"{run_id}:{talent_id}",
                        )
                        try:
                            targeted_response = probe.extract(
                                talent_id,
                                targeted,
                                deterministic_pairs=deterministic_pairs,
                            )
                            combined.extend(targeted_response.get("contexts") or [])
                        except probe_module.ProbeError:
                            targeted = []
                    if targeted:
                        targeted_by_talent[talent_id] = targeted
                talent_record = _build_talent_record(
                    talent_id,
                    meta.get("name"),
                    combined,
                    source=source,
                    source_kind=source_kind,
                    addon_id=addon_id,
                )
                talent_records.append(talent_record)
                coverage_rows.append(_coverage_row_for_talent(talent_record, combined))
    finally:
        stderr_handle.close()

    for talent_id in EXCLUDED_TALENTS:
        coverage_rows.append(_coverage_row_for_excluded(talent_id, meta_by_id.get(talent_id)))

    talent_records.sort(key=lambda item: str(item.get("talent_id")))
    coverage_rows.sort(key=lambda item: str(item.get("talent_id")))

    try:
        hello = probe.hello()
    except Exception:
        hello = {}
    manifest_base = {
        "engine": _engine_identity(
            tome_root, hello, addons, skipped_addons, identity_root
        ),
        "runtime": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "luajit": luajit,
            "duration_seconds": round(time.perf_counter() - started, 3),
        },
        "command": command,
        "selected_talents": selected,
        "candidate_ids": sorted(set(selected) | set(EXCLUDED_TALENTS)),
        "excluded_talents": EXCLUDED_TALENTS,
        "context_grid": grid,
        "context_ids": [context["context_id"] for context in contexts],
        "determinism": {"sorted_pairs": bool(deterministic_pairs)},
    }
    if adjudication is not None:
        fixture_talents = adjudication.get("talents") or {}
        if isinstance(fixture_talents, Mapping):
            fixture_ids = {str(key) for key in fixture_talents}
        else:
            fixture_ids = {str(item.get("talent_id")) for item in fixture_talents}
        selected_ids = {str(item.get("talent_id")) for item in talent_records}
        # The Phase 0 fixture only covers its own talent set; scoring an
        # arbitrary --talent selection against it produces meaningless
        # precision (every correlated slot becomes "unexpected").
        if selected_ids and selected_ids <= fixture_ids:
            manifest_base["adjudication"] = record_module.adjudication_metrics(
                talent_records, adjudication
            )
    manifest = _write_outputs(
        out_dir=out_dir,
        coverage_rows=coverage_rows,
        talent_records=talent_records,
        manifest_base=manifest_base,
        contexts=contexts,
        targeted_contexts=targeted_by_talent,
        grid=grid,
        run_id=run_id,
    )
    return manifest


def _positive_int(value: str) -> int:
    try:
        parsed = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be a positive integer") from exc
    if parsed <= 0:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return parsed


def resolve_deterministic_pairs(flag: bool | None, extract_all: bool) -> bool:
    """Sorted ``pairs`` is the default for full-index runs, opt-in otherwise."""
    if flag is None:
        return bool(extract_all)
    return bool(flag)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Extract engine-validated talent scaling annotations."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    extract = subparsers.add_parser("extract", help="render selected talents and write artifacts")
    selection = extract.add_mutually_exclusive_group()
    selection.add_argument(
        "--talent",
        action="append",
        default=[],
        help="talent id to render (repeatable; defaults to the Phase 0 prototype set)",
    )
    selection.add_argument(
        "--all",
        action="store_true",
        help="enumerate and render every visible base-game talent with streaming output",
    )
    extract.add_argument(
        "--tome-root",
        default=os.environ.get("TOME_ROOT", str(probe_module.DEFAULT_TOME_ROOT)),
        help="ToME source tree (default: $TOME_ROOT or ~/t-engine4)",
    )
    extract.add_argument(
        "--out",
        default=str(DEFAULT_OUT),
        help=f"artifact directory (default: {DEFAULT_OUT})",
    )
    extract.add_argument(
        "--contexts",
        choices=(PHASE0_GRID, BASELINE_GRID),
        default=DEFAULT_GRID,
        help="context grid (default: baseline; phase0 keeps the Phase 0 9-context grid)",
    )
    extract.add_argument(
        "--limit",
        type=_positive_int,
        default=None,
        help="with --all, render only the first N visible candidates (smoke runs)",
    )
    extract.add_argument(
        "--detail",
        choices=("summary", "full"),
        default=None,
        help="with --all, summary drops per-context evidence (default: summary)",
    )
    determinism = extract.add_mutually_exclusive_group()
    determinism.add_argument(
        "--deterministic-pairs",
        dest="deterministic_pairs",
        action="store_true",
        default=None,
        help="sort pairs() iteration during rendering (default: on for --all)",
    )
    determinism.add_argument(
        "--no-deterministic-pairs",
        dest="deterministic_pairs",
        action="store_false",
        help="keep the engine's native pairs() order (iterated lists may reorder per run)",
    )
    extract.add_argument(
        "--addons",
        action="store_true",
        help="opt in to the four official DLCs via a generated overlay (default: base only)",
    )
    extract.add_argument(
        "--addons-source",
        default=None,
        help="directory holding the official DLC addon directories (default: <tome-root>/game/addons)",
    )
    extract.add_argument(
        "--overlay-root",
        default=None,
        help="generated overlay root for --addons (default: <out>/source-overlay)",
    )
    extract.add_argument("--luajit", default=os.environ.get("LUAJIT", "luajit"))
    extract.add_argument("--startup-timeout", type=float, default=180.0)
    extract.add_argument("--request-timeout", type=float, default=120.0)
    adjudicate = subparsers.add_parser(
        "adjudicate", help="compare artifacts with an independent adjudication fixture"
    )
    adjudicate.add_argument(
        "--artifacts",
        required=True,
        help="artifact directory containing phase0.jsonl and manifest.json",
    )
    adjudicate.add_argument(
        "--adjudication",
        default=str(PHASE1_ADJUDICATION_PATH),
        help=f"adjudication fixture (default: {PHASE1_ADJUDICATION_PATH})",
    )
    adjudicate.add_argument(
        "--out",
        default=None,
        help="report directory (default: the artifact directory)",
    )
    export = subparsers.add_parser(
        "export", help="project artifacts onto wiki scaling templates"
    )
    export.add_argument(
        "--artifacts",
        required=True,
        help="artifact directory containing the jsonl records",
    )
    export.add_argument(
        "--out",
        required=True,
        help="directory for talents.json and slots.json",
    )
    export.add_argument(
        "--talents",
        required=True,
        help="comma-separated talent ids to export",
    )
    export.add_argument(
        "--context",
        default="baseline",
        help="discovery context used for the description (default: baseline)",
    )
    score = subparsers.add_parser(
        "scorecard", help="measure deterministic coverage of an export"
    )
    score.add_argument(
        "--export",
        required=True,
        help="export directory containing talents.json and slots.json",
    )
    score.add_argument(
        "--manifest",
        required=True,
        help="sample manifest written by select_talent_scaling_sample.py",
    )
    score.add_argument(
        "--wiki-root",
        default=os.environ.get(
            "TOME_WIKI_CACHE", "~/code/tome-wiki-updates/talents"
        ),
        help="cached wiki pages for the page-match column (default: $TOME_WIKI_CACHE)",
    )
    score.add_argument(
        "--out",
        default=None,
        help="output directory (default: the export directory)",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    parser = build_parser()
    args = parser.parse_args(raw_argv)

    if args.command == "adjudicate":
        artifacts_dir = Path(args.artifacts).expanduser()
        if not artifacts_dir.is_absolute():
            artifacts_dir = (Path.cwd() / artifacts_dir).resolve()
        adjudication_path = Path(args.adjudication).expanduser()
        if not adjudication_path.is_absolute():
            adjudication_path = (Path.cwd() / adjudication_path).resolve()
        out_dir = Path(args.out).expanduser() if args.out else artifacts_dir
        if not out_dir.is_absolute():
            out_dir = (Path.cwd() / out_dir).resolve()
        report, report_path = validate_module.run(
            artifacts_dir=artifacts_dir,
            adjudication_path=adjudication_path,
            out_dir=out_dir,
        )
        counts = report["counts"]
        attribution_precision = report.get(
            "attribution_precision", report.get("precision")
        )
        status_precision = report.get("status_precision")
        recall = report["recall"]
        attribution_text = (
            "n/a" if attribution_precision is None else f"{attribution_precision:.4f}"
        )
        status_text = "n/a" if status_precision is None else f"{status_precision:.4f}"
        recall_text = "n/a" if recall is None else f"{recall:.4f}"
        wrong_ids = ", ".join(
            f"{item['talent_id']}:{item['ordinal']}"
            for item in report["wrong_attributions"]
        ) or "none"
        policy_ids = ", ".join(
            f"{item['talent_id']}:{item['ordinal']}:{item['reason']}"
            for item in report["policy_disagreement"]["slots"]
        ) or "none"
        print(
            f"adjudication: attribution precision {attribution_text}, "
            f"status precision {status_text}, recall {recall_text}, "
            f"matched {counts['matched']}/{counts['actual_correlated']} actual, "
            f"{counts['matched']}/{counts['expected_correlated']} expected"
        )
        print(
            f"wrong attributions: {counts['wrong_attributions']} ({wrong_ids})"
        )
        print(
            f"policy disagreements: {counts['policy_disagreements']} ({policy_ids})"
        )
        print(
            f"status agreement: {report['status_agreement']['matched']}/{report['status_agreement']['checked']}; "
            f"token agreement: {report['token_agreement']['matched']}/{report['token_agreement']['checked']}; "
            f"unresolved: {report['unresolved']['count']}; "
            f"warnings: {counts['warnings']}"
        )
        print(f"parity: {report['parity']['matched']}/{report['parity']['contexts']}")
        print(f"wrote {report_path}")
        return 0 if attribution_precision is not None and recall is not None else 1

    if args.command == "export":
        artifacts_dir = Path(args.artifacts).expanduser()
        if not artifacts_dir.is_absolute():
            artifacts_dir = (Path.cwd() / artifacts_dir).resolve()
        out_dir = Path(args.out).expanduser()
        if not out_dir.is_absolute():
            out_dir = (Path.cwd() / out_dir).resolve()
        talent_ids = [
            item.strip().upper() for item in args.talents.split(",") if item.strip()
        ]
        rows = export_module.load_rows(artifacts_dir)
        payload = export_module.build_export(
            rows, talent_ids, context_id=args.context
        )
        talents_path, slots_path = export_module.write_export(payload, out_dir)
        ok = sum(1 for item in payload["slots"].values() if item.get("status") == "ok")
        manual = sum(
            1 for item in payload["slots"].values() if item.get("status") == "needs_manual"
        )
        silent = sum(
            1 for item in payload["slots"].values() if item.get("status") == "no_annotation"
        )
        print(
            f"exported {len(payload['talents'])} talents, "
            f"{len(payload['slots'])} slots: {ok} ok, {manual} need manual fields, "
            f"{silent} no annotation"
        )
        print(f"wrote {talents_path} and {slots_path}")
        return 0

    if args.command == "scorecard":
        export_dir = Path(args.export).expanduser()
        if not export_dir.is_absolute():
            export_dir = (Path.cwd() / export_dir).resolve()
        wiki_root = Path(args.wiki_root).expanduser()
        out_dir = Path(args.out).expanduser() if args.out else export_dir
        if not out_dir.is_absolute():
            out_dir = (Path.cwd() / out_dir).resolve()
        manifest = scorecard_module.load_manifest(Path(args.manifest).expanduser())
        report = scorecard_module.build_report(export_dir, manifest, wiki_root)
        json_path, md_path = scorecard_module.write_report(report, manifest, out_dir)
        totals = report["totals"]
        print(
            f"scaling slots: {totals['ok']}/{totals['scaling']} complete "
            f"({totals['percent']}%), {totals['clean_talents']}/{totals['talents']} talents complete, "
            f"page match {totals['page_match']}/{totals['page_ok']}"
        )
        print(f"wrote {json_path} and {md_path}")
        return 0

    if args.command != "extract":
        parser.error(f"unknown command: {args.command}")

    if args.all and args.talent:
        parser.error("--all and --talent are mutually exclusive")
    if args.detail is not None and not args.all:
        parser.error("--detail requires --all")
    if args.limit is not None and not args.all:
        parser.error("--limit requires --all")

    tome_root = Path(args.tome_root).expanduser().resolve()
    identity_root = tome_root
    out_dir = Path(args.out).expanduser()
    if not out_dir.is_absolute():
        out_dir = (Path.cwd() / out_dir).resolve()
    command = " ".join([Path(sys.argv[0]).as_posix(), *raw_argv])

    addons: list[probe_module.Addon] = []
    skipped_addons: list[Mapping[str, Any]] = []
    if args.addons:
        addons_source = (
            Path(args.addons_source).expanduser()
            if args.addons_source
            else probe_module.default_addons_source(tome_root)
        )
        overlay_root = (
            Path(args.overlay_root).expanduser()
            if args.overlay_root
            else out_dir / "source-overlay"
        )
        overlay_root = overlay_root.resolve()
        tome_root, addons, skipped_addons = probe_module.build_addon_overlay(
            tome_root, addons_source, overlay_root
        )
        if not addons:
            parser.error(
                f"--addons found no allowlisted DLCs under {addons_source}; "
                "refusing to run an empty DLC extraction"
            )

    # Sorted iteration is the default for full-index runs: it makes the
    # artifacts byte-reproducible, and the measured cost is under 4 ms per
    # candidate (docs/deterministic-pairs.md).  Selected-talent runs keep the
    # engine's native order unless the flag is passed explicitly.
    deterministic_pairs = resolve_deterministic_pairs(
        args.deterministic_pairs, bool(args.all)
    )

    if args.all:
        manifest = run_extract_all(
            tome_root=tome_root,
            out_dir=out_dir,
            luajit=args.luajit,
            startup_timeout=args.startup_timeout,
            request_timeout=args.request_timeout,
            command=command,
            grid=args.contexts,
            limit=args.limit,
            detail=args.detail or "summary",
            deterministic_pairs=deterministic_pairs,
            addons=addons,
            skipped_addons=skipped_addons,
            identity_root=identity_root,
        )
    else:
        talents = args.talent or PROTOTYPE_TALENTS
        manifest = run_extract(
            talents=talents,
            tome_root=tome_root,
            out_dir=out_dir,
            luajit=args.luajit,
            startup_timeout=args.startup_timeout,
            request_timeout=args.request_timeout,
            command=command,
            grid=args.contexts,
            deterministic_pairs=deterministic_pairs,
            addons=addons,
            skipped_addons=skipped_addons,
            identity_root=identity_root,
        )

    counts = manifest["counts"]
    slots = manifest["slots"]
    parity = manifest["parity"]
    print(f"engine: {manifest['engine'].get('git_tag')} ({manifest['engine'].get('commit')})")
    manifest_addons = manifest["engine"].get("addons") or []
    if manifest_addons:
        print(
            f"addons: {len(manifest_addons)} loaded"
            + (
                f" ({len(manifest['engine'].get('addons_skipped') or [])} skipped)"
                if manifest["engine"].get("addons_skipped")
                else ""
            )
        )
        for addon in manifest_addons:
            print(
                "  "
                f"[{addon['load_index']}] {addon['addon_id']} "
                f"key={addon['addon_key']} "
                f"module={addon['module_version']} "
                f"addon={addon['addon_version']} "
                f"hash={addon['content_hash']}"
            )

    print(
        "coverage: "
        f"{counts['candidate_count']} candidates = "
        f"{counts['rendered']} rendered + "
        f"{counts['rendered_partial']} rendered_partial + "
        f"{counts['excluded']} excluded + "
        f"{counts['failed']} failed + "
        f"{counts['unsupported']} unsupported + "
        f"{counts['unstable']} unstable"
    )
    print(
        f"slots: {slots['found']} found, {slots['correlated']} correlated, "
        f"{slots['sampled']} sampled, {slots['static_text']} static text"
    )
    print(
        f"contexts: {manifest['contexts']['context_count']} baseline + "
        f"{manifest['contexts']['targeted_count']} targeted"
    )
    print(f"record-only parity: {parity['matched']}/{parity['contexts']}")
    if "adjudication" in manifest:
        adj = manifest["adjudication"]
        print(
            "adjudication: precision %.3f, recall %.3f, resolution %.3f"
            % (adj["precision"], adj["recall"], adj["resolution_accuracy"])
        )
    print(f"wrote {out_dir}")
    return 0
