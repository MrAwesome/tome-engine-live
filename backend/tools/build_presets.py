#!/usr/bin/env python3
"""Generate the preset bundle fixtures described by ``docs/builder-contract.md``.

The renderer needs a live ToME engine, so this tool runs a small Lua probe from
``backend/.runtime`` and then assembles the JSON with
``backend/builder_presets.py``.  Only the checked-in late fixtures are written
by default::

    $ TOME_ROOT=~/t-engine4 python3 backend/tools/build_presets.py

Use ``--out-dir`` plus ``--contexts`` to generate the adept variants into a
temporary directory for review without adding extra fixtures::

    $ python3 backend/tools/build_presets.py --out-dir /tmp/presets \
        --contexts late,late-adept

The output is canonical JSON (sorted keys, two-space indent) and repeated runs
are byte-identical.  No server or long-lived worker is started.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Mapping

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
LUA_DIR = BACKEND_DIR / "lua"
FIXTURE_DIR = BACKEND_DIR / "fixtures"
SNAPSHOT = FIXTURE_DIR / "snapshot-late.json"

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import builder_presets  # noqa: E402  (path setup has to happen first)
import data_version  # noqa: E402

# The probe deliberately mirrors the catalog shape: one entry per engine
# talent type plus rendered descriptions for spell/fire.  Both late variants
# use the checked-in late snapshot as the character context; only the Adept
# toggle differs, which is the property the fixture verification asserts.
PROBE_LUA = r"""
local backend = assert(os.getenv('TOME_BACKEND'), 'TOME_BACKEND is not set')
package.path = backend .. '/?.lua;' .. backend .. '/lib/?.lua;' .. package.path
local json = require 'lib.json4lua.json.json'
local function stderr(...)
    local parts = {}
    for i = 1, select('#', ...) do parts[#parts + 1] = tostring(select(i, ...)) end
    io.stderr:write(table.concat(parts, '\t') .. '\n')
end
print = stderr
require 'tip.engine'
local descriptions = require 'tome_descriptions'
local Actor = require 'mod.class.Actor'
local Birther = require 'engine.Birther'

local snapshot_path = assert(os.getenv('TOME_SNAPSHOT'))
local f = assert(io.open(snapshot_path, 'rb'))
local snapshot = json.decode(f:read('*a'))
f:close()

local function sorted_keys(t)
    local out = {}
    for k in pairs(t or {}) do out[#out + 1] = k end
    table.sort(out)
    return out
end

-- Which birth trees expose each category, and the masteries they can grant.
local source = { class = {}, race = {} }
local masteries = {}
local function add(kind, cat, entry)
    if type(cat) ~= 'string' then return end
    source[kind][cat] = true
    local bonus = type(entry) == 'table' and tonumber(entry[2]) or 0
    masteries[cat] = masteries[cat] or {}
    masteries[cat][1.0] = true
    masteries[cat][1.0 + (bonus or 0)] = true
end
for _, kind in ipairs({ 'class', 'subclass' }) do
    for _, d in ipairs(Birther.birth_descriptor_def[kind] or {}) do
        if type(d.talents_types) == 'table' then for cat, entry in pairs(d.talents_types) do add('class', cat, entry) end end
        if type(d.unlockable_talents_types) == 'table' then for cat, entry in pairs(d.unlockable_talents_types) do add('class', cat, entry) end end
    end
end
for _, kind in ipairs({ 'race', 'subrace' }) do
    for _, d in ipairs(Birther.birth_descriptor_def[kind] or {}) do
        if type(d.talents_types) == 'table' then for cat, entry in pairs(d.talents_types) do add('race', cat, entry) end end
        if type(d.unlockable_talents_types) == 'table' then for cat, entry in pairs(d.unlockable_talents_types) do add('race', cat, entry) end end
    end
end

local index = descriptions.list({})
local by_cat = {}
for _, item in ipairs(index) do
    local cat = item.type[1]
    by_cat[cat] = by_cat[cat] or {}
    by_cat[cat][#by_cat[cat] + 1] = item
end

local categories = {}
for _, cat in ipairs(sorted_keys(by_cat)) do
    local def = Actor.talents_types_def[cat]
    local items = by_cat[cat]
    table.sort(items, function(a, b)
        if a.type[2] ~= b.type[2] then return a.type[2] < b.type[2] end
        return a.id < b.id
    end)
    local ids = {}
    for _, item in ipairs(items) do ids[#ids + 1] = item.id end
    local kinds = {}
    for _, kind in ipairs({ 'class', 'race' }) do
        if source[kind][cat] then kinds[#kinds + 1] = kind end
    end
    local commons = {}
    for _, v in ipairs(sorted_keys(masteries[cat] or { [1.0] = true })) do commons[#commons + 1] = v end
    if #commons == 0 then commons = { 1.0 } end
    categories[#categories + 1] = {
        id = cat,
        name = (def and def.name) or cat,
        type = (def and def.category) or cat:gsub('/.*', ''),
        generic = def and def.generic and true or false,
        description = (def and def.description) or '',
        talentIds = ids,
        commonMasteries = commons,
        sourceKinds = kinds,
    }
end

local sf = nil
for _, c in ipairs(categories) do if c.id == 'spell/fire' then sf = c end end
assert(sf, 'spell/fire category missing')

-- The bundled sample is a five-point talent in spell/fire using the highest
-- mastery the birth trees can grant that category.
local mastery = 1.0
for _, m in ipairs(sf.commonMasteries) do if m > mastery then mastery = m end end
local talents = {}
for _, id in ipairs(sf.talentIds) do
    talents[#talents + 1] = { id = id, mastery = mastery, raw_level = 5 }
end

local out = { categories = categories, spellFire = sf, results = {} }
for _, variant in ipairs({ { name = 'late', adept = false }, { name = 'late-adept', adept = true } }) do
    local results, err = descriptions.describe_many({
        player = snapshot.context.player,
        derived = snapshot.context.derived,
        adept = variant.adept,
        talents = talents,
    })
    assert(results, tostring(err))
    out.results[variant.name] = {
        mastery = mastery,
        rawLevel = 5,
        results = results,
    }
end

local encoded = json.encode(out, { sort_keys = true })
local out_path = assert(os.getenv('TOME_PROBE_OUT'))
local handle = assert(io.open(out_path, 'wb'))
handle:write(encoded)
handle:close()
stderr(('wrote probe %s (%d bytes)'):format(out_path, #encoded))
"""


def _load_snapshot(path: Path) -> dict[str, Any]:
    try:
        snapshot = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise SystemExit(
            f"missing {path}; run the snapshot spike (T0.3) first"
        ) from None
    except json.JSONDecodeError as exc:
        raise SystemExit(f"{path} is not valid JSON: {exc}") from None
    engine = snapshot.get("engine")
    if not isinstance(engine, dict):
        raise SystemExit(f"{path} has no engine identity")
    for key in ("version", "dlcHash", "dlcs"):
        if key not in engine:
            raise SystemExit(f"{path} engine identity is missing {key!r}")
    return snapshot


def _runtime_is_ready(runtime_dir: Path, version: str, dlcs: list[str]) -> bool:
    version_dir = runtime_dir / version
    for name in ("engine", "mod", "data", "thirdparty"):
        if not (version_dir / name).exists():
            return False
    versions = runtime_dir / "versions.lua"
    try:
        text = versions.read_text(encoding="utf-8")
    except OSError:
        return False
    return all(dlc in text for dlc in dlcs)


def _prepare_engine(root: Path, version: str, engine: Mapping[str, Any]) -> Path:
    """Validate the source tree and make ``backend/.runtime`` usable."""
    import server  # stdlib-only module; importing does not start a server

    # The checked-in trees are sometimes tagged ahead of init.lua's version
    # table; the fixture identity comes from the snapshot, not the checkout.
    detected = server.detect_version(root)
    if detected != version:
        print(
            f"note: {root} reports {detected}; using fixture identity {version}",
            file=sys.stderr,
        )

    addons = [key for key, _ in server.discover_addons(root)]
    expected = list(engine["dlcs"])
    if sorted(addons) != sorted(expected):
        raise SystemExit(
            "DLC set does not match the snapshot engine identity:\n"
            f"  snapshot: {sorted(expected)}\n"
            f"  source:   {sorted(addons)}\n"
            "Regenerate the late snapshot or point --tome-root at the matching tree."
        )

    if not _runtime_is_ready(server.RUNTIME_DIR, version, expected):
        server.prepare_runtime(root, version)
    return server.RUNTIME_DIR


def _run_probe(
    *,
    runtime_dir: Path,
    version: str,
    snapshot_path: Path,
    luajit: str,
    verbose: bool,
) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="tome-presets-") as tmp:
        tmp_dir = Path(tmp)
        probe = tmp_dir / "probe.lua"
        output = tmp_dir / "probe.json"
        probe.write_text(PROBE_LUA, encoding="utf-8")

        env = os.environ.copy()
        env["TOME_VERSION"] = version
        env["TOME_BACKEND"] = str(LUA_DIR)
        env["TOME_SNAPSHOT"] = str(snapshot_path)
        env["TOME_PROBE_OUT"] = str(output)

        try:
            proc = subprocess.run(
                [luajit, str(probe)],
                cwd=str(runtime_dir),
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=300,
            )
        except FileNotFoundError:
            raise SystemExit(f"{luajit!r} is not installed or not on PATH") from None
        except subprocess.TimeoutExpired:
            raise SystemExit("Lua probe timed out after 300 seconds") from None

        if verbose and proc.stderr:
            sys.stderr.write(proc.stderr)
        if proc.returncode != 0:
            tail = "\n".join(proc.stderr.splitlines()[-20:])
            raise SystemExit(f"Lua probe failed (exit {proc.returncode}):\n{tail}")
        if not output.exists():
            tail = "\n".join(proc.stderr.splitlines()[-20:])
            raise SystemExit(f"Lua probe produced no output:\n{tail}")

        try:
            return json.loads(output.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise SystemExit(f"Lua probe wrote invalid JSON: {exc}") from None


def _talent_rows(results: list[Mapping[str, Any]]) -> list[dict[str, Any]]:
    rows = []
    for result in results:
        talent_id = result.get("id", "<unknown>")
        if not result.get("ok"):
            raise SystemExit(
                f"renderer failed for {talent_id}: {result.get('error', 'unknown error')}"
            )
        talent = result.get("talent")
        if not isinstance(talent, dict):
            raise SystemExit(f"renderer returned no talent object for {talent_id}")
        row: dict[str, Any] = {
            "id": talent.get("id", talent_id),
            "name": talent["name"],
            "points": talent["points"],
            "mastery": talent["mastery"],
            "rawLevel": talent["raw_level"],
            "effectiveLevel": talent["effective_level"],
            "description": talent["description"],
        }
        if talent.get("image"):
            row["image"] = talent["image"]
        if talent.get("warnings"):
            row["warnings"] = list(talent["warnings"])
        rows.append(row)
    rows.sort(key=lambda item: item["id"])
    return rows


def _index_categories(probe: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    """Drop engine pseudo-types that violate the contract id shape.

    ``data/talents/misc/tutorial.lua`` registers ``newTalentType{type =
    "tutorial"}``.  It is a hidden tutorial-only type with no ``/``, while the
    contract defines category IDs as ``<school>/<tree>``.
    """
    categories = list(probe["categories"])
    skipped = [category["id"] for category in categories if "/" not in category["id"]]
    if skipped:
        print(
            "skipped non-buildable category id(s) without '/': "
            + ", ".join(sorted(skipped))
        )
    return [category for category in categories if "/" in category["id"]]


def _build(
    *,
    probe: Mapping[str, Any],
    engine: Mapping[str, Any],
    categories: list[Mapping[str, Any]],
    context: str,
) -> tuple[dict[str, Any], dict[str, Any]]:
    preset, adept = builder_presets.parse_context(context)
    index = builder_presets.make_index(
        engine=engine,
        preset=preset,
        adept=adept,
        categories=categories,
    )
    category = builder_presets.make_category(
        engine=engine,
        preset=preset,
        adept=adept,
        category=probe["spellFire"],
        talents=_talent_rows(probe["results"][context]["results"]),
    )
    return index, category


def _flame_difference(late: Mapping[str, Any], adept: Mapping[str, Any]) -> str:
    late_talents = {talent["id"]: talent for talent in late["talents"]}
    adept_talents = {talent["id"]: talent for talent in adept["talents"]}
    if "T_FLAME" not in late_talents or "T_FLAME" not in adept_talents:
        raise SystemExit("spell/fire sample is missing T_FLAME")
    before = late_talents["T_FLAME"]
    after = adept_talents["T_FLAME"]
    changed = []
    if before["effectiveLevel"] != after["effectiveLevel"]:
        changed.append(
            f"effectiveLevel {before['effectiveLevel']} -> {after['effectiveLevel']}"
        )
    if before["description"] != after["description"]:
        changed.append("description")
    if before["points"] != after["points"]:
        changed.append("points")
    if not changed:
        raise SystemExit("late-adept does not differ from late on T_FLAME")
    return ", ".join(changed)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--tome-root",
        default=os.environ.get("TOME_ROOT", "~/t-engine4"),
        help="ToME source tree (default: $TOME_ROOT or ~/t-engine4)",
    )
    parser.add_argument(
        "--version",
        default=os.environ.get("TOME_VERSION"),
        help="engine version directory to use (default: snapshot engine version)",
    )
    parser.add_argument(
        "--snapshot",
        default=str(SNAPSHOT),
        help="snapshot fixture that supplies the character context",
    )
    parser.add_argument(
        "--out-dir",
        default=str(FIXTURE_DIR),
        help="where to write fixtures (default: backend/fixtures)",
    )
    parser.add_argument(
        "--contexts",
        default="late",
        help="comma-separated preset contexts to write (default: late)",
    )
    parser.add_argument("--luajit", default=os.environ.get("LUAJIT", "luajit"))
    parser.add_argument("--verbose", action="store_true", help="show engine chatter")
    args = parser.parse_args(argv)

    root = Path(args.tome_root).expanduser().resolve()
    snapshot_path = Path(args.snapshot).expanduser().resolve()
    out_dir = Path(args.out_dir).expanduser().resolve()
    data_version.ensure_output_allowed(
        "build_presets",
        data_version.engine_version(root),
        [out_dir],
        [FIXTURE_DIR],
    )
    snapshot = _load_snapshot(snapshot_path)
    engine = snapshot["engine"]
    version = args.version or engine["version"]
    if version != engine["version"]:
        parser.error(
            f"--version {version!r} does not match the snapshot engine "
            f"version {engine['version']!r}"
        )

    contexts = [part.strip() for part in args.contexts.split(",") if part.strip()]
    if not contexts:
        parser.error("--contexts must name at least one preset context")
    for context in contexts:
        try:
            builder_presets.parse_context(context)
        except ValueError as exc:
            parser.error(str(exc))

    runtime_dir = _prepare_engine(root, version, engine)
    probe = _run_probe(
        runtime_dir=runtime_dir,
        version=version,
        snapshot_path=snapshot_path,
        luajit=args.luajit,
        verbose=args.verbose,
    )

    categories = _index_categories(probe)
    late_index, late_category = _build(
        probe=probe, engine=engine, categories=categories, context="late"
    )
    adept_index, adept_category = _build(
        probe=probe, engine=engine, categories=categories, context="late-adept"
    )
    difference = _flame_difference(late_category, adept_category)
    print(f"late-adept differs on T_FLAME: {difference}")

    built = {"late": (late_index, late_category), "late-adept": (adept_index, adept_category)}
    out_dir.mkdir(parents=True, exist_ok=True)

    written = []
    total_raw = 0
    total_gzip = 0
    for context in contexts:
        index, category = built[context]
        preset, adept = builder_presets.parse_context(context)
        files = (
            (
                out_dir / builder_presets.fixture_basename(preset, adept),
                index,
            ),
            (
                out_dir
                / builder_presets.fixture_basename(preset, adept, "spell/fire"),
                category,
            ),
        )
        for path, document in files:
            data = builder_presets.canonical_json(document)
            path.write_bytes(data)
            gzip_size = builder_presets.gzip_size(data)
            total_raw += len(data)
            total_gzip += gzip_size
            written.append((path, len(data), gzip_size))

    for path, raw, gzip_size in written:
        print(f"{path}: raw={raw} gzip={gzip_size}")
    print(f"total: raw={total_raw} gzip={total_gzip}")

    layout = builder_presets.url_layout()
    key = builder_presets.engine_key(engine)
    bundle = builder_presets.bundle_relpath("spell/fire")
    print("URL layout:")
    for context in contexts:
        print(f"  [{context}]")
        print(f"    index: {layout['index'].format(context=context, engineKey=key)}")
        print(
            "    category: "
            + layout["category"].format(
                context=context, bundle=bundle, engineKey=key
            )
        )
    print(f"  bundle template: {layout['bundle']}")
    print(f"  engineKey: {key}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
