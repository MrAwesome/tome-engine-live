"""Command-line orchestration for the Phase 0 talent scaling prototype."""

from __future__ import annotations

import argparse
import copy
import json
import os
import platform
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Mapping, Sequence

from . import probe as probe_module
from . import record as record_module

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
BACKEND_LUA_DIR = BACKEND_DIR / "lua"
SCALING_DIR = BACKEND_DIR / "talent_scaling"
SCALING_LUA_DIR = SCALING_DIR / "lua"
DEFAULT_OUT = SCALING_DIR / ".artifacts/phase0"
ADJUDICATION_PATH = BACKEND_DIR / "fixtures/scaling/phase0/adjudication.json"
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


def _player(stats: int = 40, psi: int = 40) -> dict[str, Any]:
    return {
        "level": 25,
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


def _derived(psi: int = 40, powers: int = 100) -> dict[str, Any]:
    return {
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


def build_contexts() -> list[dict[str, Any]]:
    """One-factor-at-a-time contexts around a fixed baseline.

    The Phase 0 grid is deliberately small.  It only needs enough variation to
    make identity/multiply/rounding transforms distinguishable and to exercise
    the psi/max_psi dependency in the leech talents.
    """

    axes = [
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
    contexts = []
    for context_id, axis in axes:
        contexts.append(
            {
                "context_id": context_id,
                "effective_level": axis["effective_level"],
                "raw_level": axis["raw_level"],
                "mastery": axis["mastery"],
                "player": _player(stats=axis["stats"], psi=axis["psi"]),
                "derived": _derived(psi=axis["psi"], powers=axis["powers"]),
                "record_key": f"record:phase0:{context_id}",
                "plain_key": f"plain:phase0:{context_id}",
            }
        )
    return contexts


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


def _engine_identity(root: Path, hello: Mapping[str, Any]) -> dict[str, Any]:
    engine = hello.get("engine") or {}
    return {
        "root": str(root),
        "version": engine.get("version"),
        "git_tag": _git(root, "describe", "--tags", "--always", "--dirty"),
        "commit": _git(root, "rev-parse", "HEAD"),
        "lua_version": engine.get("lua_version"),
        "luajit_version": engine.get("luajit_version"),
        "talent_count": engine.get("talent_count"),
    }


def _build_talent_record(
    talent_id: str,
    name: str | None,
    contexts: Sequence[Mapping[str, Any]],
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
    return {
        "talent_id": talent_id,
        "name": name,
        "source": "base",
        "dlc_id": None,
        "addon_id": None,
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
    )


def _coverage_row_for_excluded(talent_id: str, meta: Mapping[str, Any] | None) -> dict[str, Any]:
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
    )


def _write_outputs(
    *,
    out_dir: Path,
    coverage_rows: Sequence[Mapping[str, Any]],
    talent_records: Sequence[Mapping[str, Any]],
    manifest_base: Mapping[str, Any],
) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    coverage_bytes = "".join(record_module.canonical_line(row) for row in coverage_rows).encode("utf-8")
    phase0_bytes = "".join(record_module.canonical_line(row) for row in talent_records).encode("utf-8")
    (out_dir / "coverage.jsonl").write_bytes(coverage_bytes)
    (out_dir / "phase0.jsonl").write_bytes(phase0_bytes)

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
    parity = {
        "contexts": sum(int(record.get("parity", {}).get("contexts", 0)) for record in talent_records),
        "matched": sum(int(record.get("parity", {}).get("matched", 0)) for record in talent_records),
        "mismatched": [
            {"talent_id": record.get("talent_id"), "contexts": record.get("parity", {}).get("mismatched")}
            for record in talent_records
            if not record.get("parity", {}).get("equal")
        ],
    }
    manifest = {
        **manifest_base,
        "counts": counts,
        "excluded_rows": excluded_rows,
        "slots": slot_summary,
        "parity": parity,
        "hashes": {
            "coverage.jsonl": record_module.sha256_bytes(coverage_bytes),
            "phase0.jsonl": record_module.sha256_bytes(phase0_bytes),
        },
        "protocol_version": record_module.PROTOCOL_VERSION,
        "files": {
            "coverage": "coverage.jsonl",
            "phase0": "phase0.jsonl",
            "manifest": "manifest.json",
        },
    }
    manifest_bytes = record_module.canonical_line(manifest).encode("utf-8")
    (out_dir / "manifest.json").write_bytes(manifest_bytes)
    return manifest


def run_extract(
    *,
    talents: Sequence[str],
    tome_root: Path,
    out_dir: Path,
    luajit: str,
    startup_timeout: float,
    request_timeout: float,
    command: str,
) -> dict[str, Any]:
    started = time.perf_counter()
    selected = []
    for talent in talents:
        talent = str(talent).upper()
        if talent and talent not in selected:
            selected.append(talent)

    out_dir = out_dir.expanduser()
    runtime_dir = out_dir / "runtime"
    version_dir, version = probe_module.prepare_runtime(tome_root, runtime_dir)
    contexts = build_contexts()
    adjudication = _load_adjudication()

    stderr_path = out_dir / "probe.stderr.log"
    stderr_handle = stderr_path.open("ab")
    talent_records: list[dict[str, Any]] = []
    coverage_rows: list[dict[str, Any]] = []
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
                try:
                    response = probe.extract(talent_id, contexts)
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
                if not response.get("ok"):
                    response_contexts = response.get("contexts") or []
                    rendered_contexts = response_contexts
                else:
                    rendered_contexts = response.get("contexts") or []
                talent_record = _build_talent_record(
                    talent_id,
                    meta.get("name"),
                    rendered_contexts,
                )
                talent_records.append(talent_record)
                coverage_rows.append(_coverage_row_for_talent(talent_record, rendered_contexts))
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
        "engine": _engine_identity(tome_root, hello),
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
        "context_ids": [context["context_id"] for context in contexts],
    }
    if adjudication is not None:
        manifest_base["adjudication"] = record_module.adjudication_metrics(
            talent_records, adjudication
        )
    manifest = _write_outputs(
        out_dir=out_dir,
        coverage_rows=coverage_rows,
        talent_records=talent_records,
        manifest_base=manifest_base,
    )
    return manifest


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Extract engine-validated talent scaling annotations (Phase 0 prototype)."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    extract = subparsers.add_parser("extract", help="render selected talents and write artifacts")
    extract.add_argument(
        "--talent",
        action="append",
        default=[],
        help="talent id to render (repeatable; defaults to the Phase 0 prototype set)",
    )
    extract.add_argument(
        "--tome-root",
        default=os.environ.get("TOME_ROOT", str(probe_module.DEFAULT_TOME_ROOT)),
        help="ToME source tree (default: $TOME_ROOT or the pinned 1.7.6 worktree)",
    )
    extract.add_argument(
        "--out",
        default=str(DEFAULT_OUT),
        help=f"artifact directory (default: {DEFAULT_OUT})",
    )
    extract.add_argument("--luajit", default=os.environ.get("LUAJIT", "luajit"))
    extract.add_argument("--startup-timeout", type=float, default=180.0)
    extract.add_argument("--request-timeout", type=float, default=120.0)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    parser = build_parser()
    args = parser.parse_args(raw_argv)
    if args.command != "extract":
        parser.error(f"unknown command: {args.command}")

    talents = args.talent or PROTOTYPE_TALENTS
    tome_root = Path(args.tome_root).expanduser().resolve()
    out_dir = Path(args.out).expanduser()
    if not out_dir.is_absolute():
        out_dir = (Path.cwd() / out_dir).resolve()
    command = " ".join([Path(sys.argv[0]).as_posix(), *raw_argv])

    manifest = run_extract(
        talents=talents,
        tome_root=tome_root,
        out_dir=out_dir,
        luajit=args.luajit,
        startup_timeout=args.startup_timeout,
        request_timeout=args.request_timeout,
        command=command,
    )

    counts = manifest["counts"]
    slots = manifest["slots"]
    parity = manifest["parity"]
    print(f"engine: {manifest['engine'].get('git_tag')} ({manifest['engine'].get('commit')})")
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
    print(f"record-only parity: {parity['matched']}/{parity['contexts']}")
    if "adjudication" in manifest:
        adj = manifest["adjudication"]
        print(
            "adjudication: precision %.3f, recall %.3f, resolution %.3f"
            % (adj["precision"], adj["recall"], adj["resolution_accuracy"])
        )
    print(f"wrote {out_dir}")
    return 0
