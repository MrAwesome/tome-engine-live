#!/usr/bin/env python3
"""Tiny REST API in front of a permanently-loaded ToME engine worker."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import mimetypes
import os
import re
import select
import shutil
import signal
import subprocess
import sys
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from builder_catalog import CatalogService
from builder_random import handle_random_character
from builder_snapshot import SnapshotService
from preset_service import PresetError, PresetService
from worker_pool import WorkerPool, WorkerPoolError
from player_characters import (
    DEFAULT_LIMIT as DEFAULT_CHARACTER_LIMIT,
    DEFAULT_TIMEOUT as DEFAULT_CHARACTER_TIMEOUT,
    CharactersError,
    list_characters,
)
from vault import VaultError, load_vault

BACKEND_DIR = Path(__file__).resolve().parent
LUA_DIR = BACKEND_DIR / "lua"
RUNTIME_DIR = BACKEND_DIR / ".runtime"
FRONTEND_DIST_DIR = Path(
    os.environ.get("FRONTEND_DIR", str(BACKEND_DIR.parent / "frontend" / "dist"))
).expanduser().resolve()
# Backwards-compatible name for the configured primary static root.
FRONTEND_DIR = FRONTEND_DIST_DIR
# Doll layers live on the backend; the frontend build never copies `gfx-*`.
DOLL_IMAGES_DIR = Path(
    os.environ.get("DOLL_IMAGES_DIR", str(RUNTIME_DIR / "images"))
).expanduser().resolve()
IMMUTABLE_CACHE_CONTROL = "public, max-age=31536000, immutable"

STATIC_MIME_TYPES = {
    ".css": "text/css; charset=utf-8",
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
    ".webmanifest": "application/manifest+json",
}

MAX_REQUEST_BYTES = 1 << 20
MAX_BATCH_TALENTS = 200
# Bounds for values that are forwarded to the permanently-loaded engine.  The
# engine is Lua (double arithmetic), so finite-but-absurd numbers can overflow
# formulas, produce gigantic output, or drive loops that assume a sane level.
MAX_ABS_NUMBER = 1_000_000_000.0
MAX_LEVEL = 1000
MAX_TALENT_ID_LENGTH = 64
MAX_TEXT_LENGTH = 100
MAX_QUERY_LENGTH = 100
MAX_LIST_LIMIT = 1000
MAX_LIST_OFFSET = 1_000_000
MAX_WORKER_LINE_BYTES = 16 * 1024 * 1024


def static_root() -> Path | None:
    """Serve the built builder UI, else nothing."""
    if FRONTEND_DIR.is_dir():
        return FRONTEND_DIR
    return None


DAMAGE_TYPES = {
    "PHYSICAL", "ARCANE", "FIRE", "COLD", "LIGHTNING", "ACID",
    "NATURE", "BLIGHT", "LIGHT", "DARKNESS", "MIND", "TEMPORAL",
}

PLAYER_STAT_FIELDS = {"str", "dex", "mag", "wil", "cun", "con", "lck"}

PLAYER_SCALAR_FIELDS = {
    "level", "life", "max_life", "life_regen",
    "mana_regen", "stamina_regen", "psi_regen", "equilibrium_regen",
    "vim_regen", "positive_regen", "negative_regen", "hate_regen",
    "paradox_regen", "soul_regen", "steam_regen", "insanity_regen",
    "air_regen",
    "global_speed", "movement_speed",
    "combat_physspeed", "combat_spellspeed", "combat_mindspeed",
    "combat_physcrit", "combat_spellcrit", "combat_mindcrit",
    "combat_atk", "combat_atk_ranged", "combat_apr",
    "combat_dam", "combat_damrange",
    "combat_def", "combat_def_ranged",
    "combat_armor", "combat_armor_hardiness",
    "combat_physresist", "combat_spellresist", "combat_mentalresist",
    "combat_spellpower", "combat_mindpower",
    "combat_generic_power", "combat_generic_crit",
    "combat_spell_friendlyfire", "combat_crit_reduction",
    "fatigue", "min_fatigue",
    "healing_factor", "healing_factor_max",
    "size_category", "rank",
    "sight", "lite", "infravision",
    "stealth", "see_stealth", "invisible", "see_invisible", "esp_range",
    "spell_cooldown_reduction",
    "mana", "max_mana", "stamina", "max_stamina",
    "equilibrium", "max_equilibrium",
    "vim", "max_vim", "positive", "max_positive",
    "negative", "max_negative", "hate", "max_hate",
    "paradox", "max_paradox", "psi", "max_psi",
    "feedback", "max_feedback", "insanity", "max_insanity",
    "steam", "max_steam", "soul", "max_soul",
    "air", "max_air",
    "fortress_energy", "max_fortress_energy",
}

PLAYER_BOOL_FIELDS = {"forbid_arcane"}
PLAYER_STRING_FIELDS = {"type", "subtype"}

PLAYER_DAMAGE_TABLES = {
    "resists", "resists_cap", "resists_pen", "inc_damage",
    "damage_affinity", "flat_damage_armor",
}
PLAYER_STAT_TABLES = {"stats", "inc_stats"}
PLAYER_DESCRIPTOR_FIELDS = {
    "subclass", "subrace", "class_evolution", "world",
    "difficulty", "permadeath", "sex",
}

DERIVED_SCALAR_FIELDS = {
    "spellpower", "mindpower", "physicalpower", "steampower",
    "attack", "attack_ranged",
    "spell_crit", "mind_crit", "physical_crit",
    "physical_save", "spell_save", "mental_save",
    "armor", "armor_hardiness", "defense", "ranged_defense", "fatigue",
    "shield_block",
    "mana", "max_mana", "stamina", "max_stamina",
    "equilibrium", "max_equilibrium",
    "vim", "max_vim", "positive", "max_positive",
    "negative", "max_negative", "hate", "max_hate",
    "paradox", "max_paradox", "psi", "max_psi",
    "feedback", "max_feedback", "insanity", "max_insanity",
    "steam", "max_steam", "soul", "max_soul",
}

DERIVED_DAMAGE_TABLES = {
    "resists", "resist_pen", "damage_increase", "damage_affinity",
}


class RequestError(ValueError):
    def __init__(self, message: str, status: HTTPStatus = HTTPStatus.BAD_REQUEST):
        super().__init__(message)
        self.status = status


def _as_mapping(value, path: str) -> dict:
    if not isinstance(value, dict):
        raise RequestError(f"{path} must be an object")
    return value


def _number(value, path: str) -> int | float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise RequestError(f"{path} must be a number")
    try:
        number = float(value)
    except OverflowError as exc:
        raise RequestError(
            f"{path} must be within +/-{MAX_ABS_NUMBER:g}"
        ) from exc
    if not math.isfinite(number):
        raise RequestError(f"{path} must be finite")
    if abs(number) > MAX_ABS_NUMBER:
        raise RequestError(
            f"{path} must be within +/-{MAX_ABS_NUMBER:g}"
        )
    return value


def _optional_number(value, path: str) -> int | float | None:
    return None if value is None else _number(value, path)


def _bounded_text(value, path: str, max_length: int, *, allow_empty: bool = True) -> str:
    if not isinstance(value, str):
        raise RequestError(f"{path} must be a string")
    if len(value) > max_length:
        raise RequestError(f"{path} must be at most {max_length} characters")
    if any(ord(char) < 0x20 or ord(char) == 0x7F for char in value):
        raise RequestError(f"{path} must not contain control characters")
    if not allow_empty and not value:
        raise RequestError(f"{path} must be a non-empty string")
    return value


def _talent_id(value, path: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise RequestError(f"{path} must be a non-empty string")
    return _bounded_text(
        value.strip(), path, MAX_TALENT_ID_LENGTH, allow_empty=False
    )


def _query_value(query: dict, name: str) -> str | None:
    values = query.get(name)
    if not values:
        return None
    if len(values) > 1:
        raise RequestError(f"{name} must be specified at most once")
    return values[0]


def _query_text(query: dict, name: str, max_length: int = MAX_QUERY_LENGTH) -> str | None:
    raw = _query_value(query, name)
    return None if raw is None else _bounded_text(raw, name, max_length)


def _query_int(
    query: dict,
    name: str,
    default: int | None,
    minimum: int,
    maximum: int,
) -> int | None:
    raw = _query_value(query, name)
    if raw is None:
        return default
    text = _bounded_text(raw, name, 20)
    try:
        value = int(text)
    except ValueError as exc:
        raise RequestError(f"{name} must be an integer") from exc
    if not minimum <= value <= maximum:
        raise RequestError(f"{name} must be between {minimum} and {maximum}")
    return value


def _query_mastery(query: dict) -> int | float | None:
    raw = _query_value(query, "mastery")
    if raw is None:
        return None
    text = _bounded_text(raw, "mastery", 32)
    try:
        value = _number(float(text), "mastery")
    except ValueError as exc:
        raise RequestError("mastery must be a number") from exc
    if value <= 0 or value > 10:
        raise RequestError("mastery must be greater than 0 and at most 10")
    return value


def _expand_dotted(mapping: dict, path: str) -> dict:
    """Expand one level of dotted keys, e.g. resists.FIRE -> resists.FIRE."""
    out: dict = {}
    for key, value in mapping.items():
        if not isinstance(key, str) or not key:
            raise RequestError(f"{path} keys must be non-empty strings")
        if "." not in key:
            out[key] = value

    for key, value in mapping.items():
        if "." not in key:
            continue
        table_name, child = key.split(".", 1)
        if not table_name or not child or "." in child:
            raise RequestError(f"{path}.{key} must be a two-level dotted key")
        existing = out.get(table_name)
        if existing is None:
            existing = {}
            out[table_name] = existing
        elif not isinstance(existing, dict):
            raise RequestError(f"{path}.{key} conflicts with {path}.{table_name}")
        if child in existing:
            raise RequestError(f"duplicate field: {path}.{key}")
        existing[child] = value
    return out


def _damage_table(value, path: str) -> dict:
    raw = _as_mapping(value, path)
    out = {}
    for key, val in raw.items():
        if not isinstance(key, str):
            raise RequestError(f"{path} keys must be strings")
        norm = "all" if key.lower() == "all" else key.upper()
        if norm != "all" and norm not in DAMAGE_TYPES:
            raise RequestError(
                f"{path}.{key} is not a known damage type; expected all or one of "
                + ", ".join(sorted(DAMAGE_TYPES))
            )
        if norm in out:
            raise RequestError(f"duplicate field: {path}.{norm}")
        out[norm] = _number(val, f"{path}.{key}")
    return out


def _stat_table(value, path: str) -> dict:
    raw = _as_mapping(value, path)
    out = {}
    for key, val in raw.items():
        if not isinstance(key, str) or key.lower() not in PLAYER_STAT_FIELDS:
            raise RequestError(f"{path}.{key} is not a known stat")
        norm = key.lower()
        out[norm] = _number(val, f"{path}.{key}")
    return out


def _descriptor_table(value, path: str) -> dict:
    raw = _as_mapping(value, path)
    out = {}
    for key, val in raw.items():
        if key not in PLAYER_DESCRIPTOR_FIELDS:
            raise RequestError(f"{path}.{key} is not a known descriptor field")
        out[key] = _bounded_text(val, f"{path}.{key}", MAX_TEXT_LENGTH)
    return out


def _normalize_player(value) -> dict:
    if value is None:
        return {}
    raw = _expand_dotted(_as_mapping(value, "player"), "player")
    out: dict = {}
    unknown = []

    for key, val in raw.items():
        if key in PLAYER_STAT_FIELDS:
            out.setdefault("stats", {})[key] = _number(val, f"player.{key}")
        elif key in PLAYER_SCALAR_FIELDS:
            value = _number(val, f"player.{key}")
            if key == "level" and not 0 <= value <= MAX_LEVEL:
                raise RequestError(f"player.level must be between 0 and {MAX_LEVEL}")
            out[key] = value
        elif key in PLAYER_BOOL_FIELDS:
            if not isinstance(val, bool):
                raise RequestError(f"player.{key} must be a boolean")
            out[key] = val
        elif key in PLAYER_STRING_FIELDS:
            out[key] = _bounded_text(val, f"player.{key}", MAX_TEXT_LENGTH)
        elif key in PLAYER_DAMAGE_TABLES:
            out[key] = _damage_table(val, f"player.{key}")
        elif key in PLAYER_STAT_TABLES:
            out[key] = _stat_table(val, f"player.{key}")
        elif key == "descriptor":
            out[key] = _descriptor_table(val, "player.descriptor")
        else:
            unknown.append(key)

    if unknown:
        raise RequestError("unknown player field(s): " + ", ".join(sorted(unknown)))
    return out


def _normalize_derived(value) -> dict:
    if value is None:
        return {}
    raw = _expand_dotted(_as_mapping(value, "derived"), "derived")
    out: dict = {}
    unknown = []

    for key, val in raw.items():
        if key in DERIVED_SCALAR_FIELDS:
            out[key] = _number(val, f"derived.{key}")
        elif key in DERIVED_DAMAGE_TABLES:
            out[key] = _damage_table(val, f"derived.{key}")
        else:
            unknown.append(key)

    if unknown:
        raise RequestError("unknown derived field(s): " + ", ".join(sorted(unknown)))
    return out


def _talent_options(item: dict, defaults: dict, path: str, adept: bool = False) -> dict:
    item = _as_mapping(item, path)
    allowed = {"id", "talent", "mastery", "effective_level", "raw_level"}
    unknown = set(item) - allowed
    if unknown:
        raise RequestError(f"unknown {path} field(s): " + ", ".join(sorted(unknown)))

    talent_id = item.get("id", item.get("talent"))
    talent_id = _talent_id(talent_id, f"{path}.id")

    mastery = _optional_number(item.get("mastery", defaults.get("mastery")), f"{path}.mastery")
    if mastery is None:
        mastery = 1.0
    if mastery <= 0 or mastery > 10:
        raise RequestError(f"{path}.mastery must be greater than 0 and at most 10")

    effective = _optional_number(
        item.get("effective_level", defaults.get("effective_level")),
        f"{path}.effective_level",
    )
    raw = _optional_number(
        item.get("raw_level", defaults.get("raw_level")),
        f"{path}.raw_level",
    )
    if effective is None and raw is None:
        effective = 1.0
    if effective is None:
        effective = raw * mastery
    if raw is None:
        raw = effective / mastery
    if adept and item.get("effective_level", defaults.get("effective_level")) is None:
        effective = (raw + 1.5) * mastery
    if effective < 0 or effective > 1000:
        raise RequestError(f"{path}.effective_level must be between 0 and 1000")
    if raw < 0 or raw > 1000:
        raise RequestError(f"{path}.raw_level must be between 0 and 1000")

    return {
        "id": talent_id.strip().upper(),
        "mastery": mastery,
        "effective_level": effective,
        "raw_level": raw,
    }


def _context_key(player: dict, derived: dict, character_name: str = "") -> str:
    canonical = json.dumps(
        {"player": player, "derived": derived, "character_name": character_name},
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _prepare_character_request(payload: dict, single_id: str | None = None) -> dict:
    payload = _as_mapping(payload, "request body")
    allowed = {
        "player",
        "derived",
        "mastery",
        "effective_level",
        "raw_level",
        "show_points",
        "adept",
        "character_name",
    }
    if single_id is None:
        allowed.add("talents")
    unknown = set(payload) - allowed
    if unknown:
        raise RequestError("unknown request field(s): " + ", ".join(sorted(unknown)))

    show_points = payload.get("show_points", False)
    if not isinstance(show_points, bool):
        raise RequestError("show_points must be a boolean")

    adept = payload.get("adept", False)
    if not isinstance(adept, bool):
        raise RequestError("adept must be a boolean")

    character_name = _bounded_text(
        payload.get("character_name", ""),
        "character_name",
        MAX_TEXT_LENGTH,
    )

    player = _normalize_player(payload.get("player"))
    derived = _normalize_derived(payload.get("derived"))
    defaults = {
        "mastery": payload.get("mastery"),
        "effective_level": payload.get("effective_level"),
        "raw_level": payload.get("raw_level"),
    }

    if single_id is not None:
        item = dict(defaults)
        item["id"] = single_id
        talents = [_talent_options(item, {}, "talent", adept)]
    else:
        raw_talents = payload.get("talents")
        if not isinstance(raw_talents, list) or not raw_talents:
            raise RequestError("talents must be a non-empty array")
        if len(raw_talents) > MAX_BATCH_TALENTS:
            raise RequestError(
                f"at most {MAX_BATCH_TALENTS} talents may be requested at once",
                HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
            )
        talents = [
            _talent_options(item, defaults, f"talents[{index}]", adept)
            for index, item in enumerate(raw_talents)
        ]

    return {
        "player": player,
        "derived": derived,
        "context_key": _context_key(player, derived, character_name),
        "character_name": character_name,
        "show_points": show_points,
        "adept": adept,
        "talents": talents,
    }


def _vault_response(sheet) -> dict:
    """Return the complete vault response, including builder fields."""
    return sheet.to_response()


def _vault_url_from_body(body: dict) -> object:
    body = _as_mapping(body, "request body")
    unknown = set(body) - {"url"}
    if unknown:
        raise RequestError("unknown request field(s): " + ", ".join(sorted(unknown)))
    if "url" not in body:
        raise RequestError("url is required")
    return body["url"]


def detect_version(root: Path) -> str:
    init = root / "game/modules/tome/init.lua"
    try:
        text = init.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        raise SystemExit(f"Unable to read ToME version from {init}") from exc

    match = re.search(r"^\s*version\s*=\s*\{([^}]*)\}", text, re.MULTILINE)
    if not match:
        raise SystemExit(f"Unable to determine ToME version from {init}")
    parts = [p.strip() for p in match.group(1).split(",") if p.strip()]
    if not parts:
        raise SystemExit(f"Unable to determine ToME version from {init}")
    return ".".join(parts)


def parse_lua_string(text: str, field: str) -> str | None:
    match = re.search(rf"^\s*{field}\s*=\s*(['\"])(.*?)\1", text, re.MULTILINE)
    return match.group(2) if match else None


def parse_lua_version(text: str, field: str) -> str | None:
    match = re.search(rf"^\s*{field}\s*=\s*\{{([^}}]*)\}}", text, re.MULTILINE)
    if not match:
        return None
    parts = [p.strip() for p in match.group(1).split(",") if p.strip()]
    return ".".join(parts) if parts else None


def _doll_image_file(relative: str) -> Path | None:
    """Resolve a doll layer across packs.

    DLC packs only ship their own overrides, so a layer such as
    ``gfx-ashes/.../base_shadow_01.png`` is usually a base-game file. Try the
    requested pack first (so DLC overrides win), then ``gfx-tome`` and the other
    installed packs. This mirrors the frontend's per-image pack fallback and
    keeps the browser from probing dozens of 404s.
    """
    root = DOLL_IMAGES_DIR
    requested, _, rest = relative.partition("/")
    if not rest:
        return None

    pack_order = [requested]
    if requested != "gfx-tome":
        pack_order.append("gfx-tome")
    try:
        installed = sorted(
            entry.name
            for entry in root.iterdir()
            if entry.is_dir() and entry.name.startswith("gfx-")
        )
    except OSError:
        installed = []
    pack_order.extend(name for name in installed if name not in pack_order)

    for pack in pack_order:
        pack_root = (root / pack).resolve()
        candidate = (pack_root / rest).resolve()
        try:
            candidate.relative_to(pack_root)
        except ValueError:
            continue
        if candidate.is_file():
            return candidate
    return None


def discover_addons(root: Path) -> list[tuple[str, Path]]:
    """Find ToME addons and return (versioned key, addon source directory)."""
    addons_dir = root / "game/addons"
    if not addons_dir.is_dir():
        return []

    candidates = set(addons_dir.glob("*/init.lua"))
    candidates.update(addons_dir.glob("*/*/init.lua"))

    found: dict[str, tuple[str, Path]] = {}
    for init in sorted(candidates):
        try:
            text = init.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if not re.search(r'^\s*for_module\s*=\s*["\']tome["\']', text, re.MULTILINE):
            continue
        short_name = parse_lua_string(text, "short_name")
        version = parse_lua_version(text, "addon_version") or parse_lua_version(text, "version")
        if not short_name or not version:
            continue
        key = f"{short_name}-{version}"
        found[key] = (key, init.parent)
    return [found[k] for k in sorted(found)]


def engine_identity(version: str, root: Path) -> dict[str, object]:
    """Return the same engine identity the Lua catalog/snapshot render."""
    dlcs = [key for key, _ in discover_addons(root)]
    payload = version + "\n" + "\n".join(dlcs)
    hash_value = 5381
    for byte in payload.encode("utf-8"):
        hash_value = (hash_value * 33 + byte) % 4294967296
    return {"version": version, "dlcs": dlcs, "dlcHash": f"{hash_value:08x}"}


def prepare_runtime(root: Path, version: str) -> tuple[Path, list[str]]:
    required = [
        root / "game/engines/default/engine",
        root / "game/modules/tome",
        root / "game/modules/tome/data",
        root / "game/thirdparty",
    ]
    missing = [str(p) for p in required if not p.exists()]
    if missing:
        raise SystemExit(
            "ToME source tree is incomplete under %s:\n  %s"
            % (root, "\n  ".join(missing))
        )

    RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
    version_dir = RUNTIME_DIR / version
    dlc_dir = RUNTIME_DIR / "dlc"

    if version_dir.is_symlink() or version_dir.is_file():
        version_dir.unlink()
    elif version_dir.exists():
        shutil.rmtree(version_dir)
    if dlc_dir.is_symlink() or dlc_dir.is_file():
        dlc_dir.unlink()
    elif dlc_dir.exists():
        shutil.rmtree(dlc_dir)
    version_dir.mkdir(parents=True)
    dlc_dir.mkdir(parents=True)

    links = {
        "engine": root / "game/engines/default/engine",
        "mod": root / "game/modules/tome",
        "data": root / "game/modules/tome/data",
        "thirdparty": root / "game/thirdparty",
    }
    for name, target in links.items():
        os.symlink(target, version_dir / name)

    addons = discover_addons(root)
    for key, src in addons:
        os.symlink(src, dlc_dir / f"tome-{key}")

    # The original tometips engine expects a generated versions.lua.
    lines = [
        f"latest_version = {version!r}",
        "versions = {}",
        f"versions[{version!r}] = {{",
    ]
    for key, _ in addons:
        lines.append(f"  {key!r},")
    lines.extend(["}", ""])
    (RUNTIME_DIR / "versions.lua").write_text("\n".join(lines), encoding="utf-8")

    return version_dir, [key for key, _ in addons]


class LineReader:
    """Unbuffered line reader over a pipe.

    Using os.read() avoids TextIOWrapper read-ahead, which makes select() and
    readline() disagree about whether a complete line is already buffered.
    """

    def __init__(self, fd: int):
        self.fd = fd
        self.buf = b""

    def readline(self, timeout: float) -> str:
        deadline = time.monotonic() + timeout
        while b"\n" not in self.buf:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError(f"Lua worker did not answer within {timeout:.1f}s")
            ready, _, _ = select.select([self.fd], [], [], remaining)
            if not ready:
                continue
            chunk = os.read(self.fd, 65536)
            if not chunk:
                if self.buf:
                    line, self.buf = self.buf, b""
                    return line.decode("utf-8", errors="replace")
                return ""
            self.buf += chunk
            if len(self.buf) > MAX_WORKER_LINE_BYTES:
                self.buf = b""
                raise RuntimeError(
                    f"Lua worker response exceeded {MAX_WORKER_LINE_BYTES} bytes"
                )
        line, self.buf = self.buf.split(b"\n", 1)
        return line.decode("utf-8", errors="replace")


class LuaWorker:
    def __init__(self, root: Path, version: str, luajit: str, timeout: float = 120.0):
        self.root = root
        self.version = version
        self.luajit = luajit
        self.timeout = timeout
        self.proc: subprocess.Popen[bytes] | None = None
        self.reader: LineReader | None = None
        self.lock = threading.Lock()
        self.start_lock = threading.Lock()

    def start(self) -> None:
        if self.proc is not None and self.proc.poll() is None:
            return
        with self.start_lock:
            if self.proc is not None and self.proc.poll() is None:
                return

            env = os.environ.copy()
            env["TOME_VERSION"] = self.version
            env["TOME_BACKEND"] = str(LUA_DIR)

            print(f"Starting Lua worker (ToME {self.version}, root {self.root}) ...", flush=True)
            self.proc = subprocess.Popen(
                [self.luajit, str(LUA_DIR / "worker.lua")],
                cwd=str(RUNTIME_DIR),
                env=env,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=None,
                bufsize=0,
            )
            assert self.proc.stdout is not None
            self.reader = LineReader(self.proc.stdout.fileno())

            deadline = time.monotonic() + self.timeout
            while True:
                if self.proc.poll() is not None:
                    raise RuntimeError(f"Lua worker exited during startup (code {self.proc.returncode})")
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    self.proc.kill()
                    raise RuntimeError("timed out waiting for Lua worker startup")
                line = self.reader.readline(remaining)
                if line == "":
                    raise RuntimeError("Lua worker closed stdout during startup")
                if line == "READY":
                    break
                # Engine startup chatter goes to stdout before the marker.
                print(line, file=sys.stderr, flush=True)

            print("Lua worker ready.", flush=True)

    def request(self, payload: dict, timeout: float | None = None) -> dict:
        self.start()
        timeout = timeout or self.timeout
        with self.lock:
            if self.proc is None or self.proc.poll() is not None or self.reader is None:
                raise RuntimeError("Lua worker is not running")
            assert self.proc.stdin is not None
            try:
                self.proc.stdin.write(json.dumps(payload, separators=(",", ":")).encode("utf-8") + b"\n")
                self.proc.stdin.flush()
            except (BrokenPipeError, OSError) as exc:
                raise RuntimeError(f"Lua worker pipe failed: {exc}") from exc

            line = self.reader.readline(timeout)
            if line == "":
                raise RuntimeError("Lua worker exited while handling request")
            try:
                return json.loads(line)
            except json.JSONDecodeError as exc:
                raise RuntimeError(f"invalid JSON from Lua worker: {line!r}") from exc

    def close(self) -> None:
        proc = self.proc
        if proc is None:
            return
        try:
            if proc.stdin:
                proc.stdin.close()
            proc.wait(timeout=5)
        except Exception:
            proc.kill()


class ApiHandler(BaseHTTPRequestHandler):
    server_version = "tome-engine-live/0.1"
    protocol_version = "HTTP/1.1"

    @property
    def worker(self) -> LuaWorker | WorkerPool:
        return self.server.worker  # type: ignore[attr-defined]

    def log_message(self, fmt: str, *args) -> None:
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    def send_json(self, status: int, data: dict) -> None:
        body = json.dumps(data, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self) -> None:  # noqa: N802
        self.send_response(HTTPStatus.NO_CONTENT)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def read_json_body(self) -> dict:
        length_header = self.headers.get("Content-Length")
        if length_header is None:
            raise RequestError("Content-Length is required")
        try:
            length = int(length_header)
        except ValueError as exc:
            raise RequestError("Content-Length must be an integer") from exc
        if length < 0:
            raise RequestError("Content-Length must be non-negative")
        if length > MAX_REQUEST_BYTES:
            raise RequestError(
                f"request body too large; maximum is {MAX_REQUEST_BYTES} bytes",
                HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
            )
        data = self.rfile.read(length)
        if len(data) != length:
            raise RequestError("request body was truncated")
        try:
            payload = json.loads(data.decode("utf-8"))
        except RecursionError as exc:
            raise RequestError("JSON body is nested too deeply") from exc
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise RequestError(f"invalid JSON body: {exc}") from exc
        return _as_mapping(payload, "request body")

    def serve_static(self, path: str, *, spa_fallback: bool = False) -> bool:
        """Serve a file from the built UI.

        ``spa_fallback`` serves ``index.html`` for extensionless paths so hash
        routes and future path routes still boot the app.
        """
        root = static_root()
        if root is None:
            return False

        relative = "index.html" if path == "/" else unquote(path.lstrip("/"))
        if not relative:
            relative = "index.html"

        try:
            candidate = (root / relative).resolve()
            candidate.relative_to(root)
        except (OSError, ValueError):
            return False

        if candidate.is_dir():
            candidate = candidate / "index.html"
        if not candidate.is_file():
            if not spa_fallback or Path(relative).suffix:
                return False
            candidate = root / "index.html"
            if not candidate.is_file():
                return False

        content_type = STATIC_MIME_TYPES.get(candidate.suffix.lower())
        if not content_type:
            content_type = mimetypes.guess_type(candidate.name)[0] or "application/octet-stream"
        body = candidate.read_bytes()

        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)
        return True

    def serve_doll_image(self, path: str, *, head_only: bool = False) -> bool:
        """Serve a backend doll layer from ``DOLL_IMAGES_DIR``.

        Only ``/images/gfx-*`` paths are eligible; traversal is rejected. A
        layer missing from the requested DLC pack falls back to the base game
        (and then the other packs), matching the frontend's candidate order. A
        layer missing everywhere returns False so the caller can send a 404
        instead of the SPA fallback.
        """
        decoded = unquote(path)
        if not decoded.startswith("/images/gfx-"):
            return False
        relative = decoded[len("/images/") :]
        parts = relative.split("/")
        if not relative or any(part in {"", ".", ".."} for part in parts):
            return False

        root = DOLL_IMAGES_DIR
        try:
            (root / relative).resolve().relative_to(root)
        except (OSError, ValueError):
            return False
        candidate = _doll_image_file(relative)
        if candidate is None:
            return False

        content_type = STATIC_MIME_TYPES.get(candidate.suffix.lower())
        if not content_type:
            content_type = mimetypes.guess_type(candidate.name)[0] or "application/octet-stream"
        body = candidate.read_bytes()

        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", IMMUTABLE_CACHE_CONTROL)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        if not head_only:
            self.wfile.write(body)
        return True

    def do_HEAD(self) -> None:  # noqa: N802
        path = urlparse(self.path).path.rstrip("/") or "/"
        if path.startswith("/images/gfx-"):
            if self.serve_doll_image(path, head_only=True):
                return
            self.send_response(HTTPStatus.NOT_FOUND)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", "0")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            return
        self.send_response(HTTPStatus.METHOD_NOT_ALLOWED)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"

        try:
            if path == "/builder/snapshot":
                try:
                    payload = self.read_json_body()
                except RequestError as exc:
                    self.send_json(
                        exc.status,
                        {"error": str(exc), "code": "invalid_request"},
                    )
                    return
                response = self.server.snapshot.handle(payload)  # type: ignore[attr-defined]
                self.send_response(response.status)
                for header, value in response.headers.items():
                    self.send_header(header, value)
                self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
                self.send_header("Access-Control-Allow-Headers", "Content-Type")
                self.end_headers()
                self.wfile.write(response.body)
                return

            if path == "/builder" or path.startswith("/builder/"):
                # Builder routes are integration-owner owned; handlers land per
                # task card, so unimplemented paths use the contract 404 shape.
                self.send_json(
                    HTTPStatus.NOT_FOUND,
                    {"error": "not found", "code": "not_found"},
                )
            elif path == "/vault":
                sheet = load_vault(_vault_url_from_body(self.read_json_body()))
                self.send_json(HTTPStatus.OK, _vault_response(sheet))
            elif path == "/talents":
                payload = _prepare_character_request(self.read_json_body())
                response = self.worker.request({"op": "describe_many", **payload})
                if not response.get("ok"):
                    raise RuntimeError(response.get("error", "worker error"))
                self.send_json(HTTPStatus.OK, {"results": response.get("results", [])})
            elif path.startswith("/talents/"):
                talent_id = unquote(path[len("/talents/") :])
                payload = _prepare_character_request(self.read_json_body(), single_id=talent_id)
                response = self.worker.request({"op": "describe_many", **payload})
                if not response.get("ok"):
                    raise RuntimeError(response.get("error", "worker error"))
                results = response.get("results", [])
                if len(results) != 1:
                    raise RuntimeError("worker returned an unexpected batch result")
                result = results[0]
                if not result.get("ok"):
                    self.send_json(
                        HTTPStatus.NOT_FOUND,
                        {
                            "error": result.get("error", "unknown talent"),
                            "code": "not_found",
                        },
                    )
                else:
                    self.send_json(HTTPStatus.OK, result["talent"])
            else:
                self.send_json(HTTPStatus.NOT_FOUND, {"error": "not found", "code": "not_found"})
        except VaultError as exc:
            self.send_json(exc.status, {"error": str(exc), "code": exc.code})
        except RequestError as exc:
            self.send_json(
                exc.status, {"error": str(exc), "code": "invalid_request"}
            )
        except TimeoutError as exc:
            self.send_json(
                HTTPStatus.GATEWAY_TIMEOUT,
                {"error": str(exc), "code": "timeout"},
            )
        except WorkerPoolError as exc:
            self.send_json(exc.status, {"error": str(exc), "code": exc.code})
        except Exception as exc:
            self.send_json(
                HTTPStatus.SERVICE_UNAVAILABLE,
                {"error": str(exc), "code": "internal_error"},
            )

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        query = parse_qs(parsed.query)

        try:
            if path.startswith("/images/gfx-"):
                if self.serve_doll_image(path):
                    return
                self.send_json(
                    HTTPStatus.NOT_FOUND,
                    {"error": "not found", "code": "not_found"},
                )
                return

            if path == "/builder/random-character":
                unknown = set(query) - {"campaign"}
                if unknown:
                    raise RequestError(
                        "unknown query parameter(s): " + ", ".join(sorted(unknown))
                    )
                status, body = handle_random_character(query)
                self.send_json(status, body)
                return

            if path == "/builder/catalog":
                result = self.server.catalog.get(  # type: ignore[attr-defined]
                    if_none_match=self.headers.get("If-None-Match")
                )
                self.send_response(result.status)
                for header, value in result.headers.items():
                    self.send_header(header, value)
                self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
                self.end_headers()
                if result.body:
                    self.wfile.write(result.body)
                return

            if path.startswith("/builder/presets/"):
                relative = path[len("/builder/presets/") :]
                try:
                    result = self.server.presets.get(  # type: ignore[attr-defined]
                        relative,
                        if_none_match=self.headers.get("If-None-Match"),
                    )
                except PresetError as exc:
                    self.send_json(exc.status, {"error": str(exc), "code": exc.code})
                    return
                self.send_response(result.status)
                for header, value in result.headers.items():
                    self.send_header(header, value)
                self.send_header("Access-Control-Allow-Headers", "Content-Type")
                self.end_headers()
                if result.body:
                    self.wfile.write(result.body)
                return

            if path == "/builder" or path.startswith("/builder/"):
                # Builder route dispatch entry; feature handlers are not wired
                # yet, so every /builder/* request gets the contract 404.
                self.send_json(
                    HTTPStatus.NOT_FOUND,
                    {"error": "not found", "code": "not_found"},
                )
                return

            static_paths = {
                "/index.html",
                "/app.js",
                "/styles.css",
                "/favicon.svg",
                "/favicon.ico",
                "/manifest.webmanifest",
            }
            if path == "/" or path in static_paths or path.startswith("/assets/"):
                if self.serve_static(path):
                    return

            if path == "/":
                self.send_json(
                    HTTPStatus.OK,
                    {
                        "service": "tome-engine-live",
                        "endpoints": [
                            "GET /health",
                            "GET /talents?q=fire&type=spell",
                            "GET /talents/{id}?mastery=1.3",
                            "POST /talents/{id}",
                            "POST /talents",
                            "GET /categories",
                            "GET /vault?url=https://te4.org/characters/...",
                            "POST /vault",
                            "GET /players/{username}/characters?limit=10",
                        ],
                    },
                )
            elif path == "/health":
                pool = getattr(self.server, "pool", None)
                pool_health = pool.health() if pool is not None else {}
                try:
                    response = self.worker.request({"op": "stats"})
                except Exception as exc:
                    if not pool_health:
                        raise
                    pool_health["stats_error"] = str(exc)
                else:
                    if not response.get("ok"):
                        raise RuntimeError(response.get("error", "worker error"))
                    pool_health.update(response.get("stats", {}))
                pool_health.update(
                    {
                        "version": self.server.version,  # type: ignore[attr-defined]
                        "engine": self.server.engine,  # type: ignore[attr-defined]
                        "tome_root": str(self.server.tome_root),  # type: ignore[attr-defined]
                        "uptime_s": round(time.monotonic() - self.server.started_at, 1),  # type: ignore[attr-defined]
                    }
                )
                if pool_health.get("status") in {"unavailable", "closed"}:
                    self.send_json(HTTPStatus.SERVICE_UNAVAILABLE, pool_health)
                else:
                    self.send_json(HTTPStatus.OK, pool_health)
            elif path == "/vault":
                unknown = set(query) - {"url"}
                if unknown:
                    raise RequestError(
                        "unknown query parameter(s): " + ", ".join(sorted(unknown))
                    )
                urls = query.get("url", [])
                if len(urls) != 1:
                    raise RequestError("exactly one url query parameter is required")
                sheet = load_vault(urls[0])
                self.send_json(HTTPStatus.OK, _vault_response(sheet))
            elif path == "/categories":
                response = self.worker.request({"op": "categories"})
                if not response.get("ok"):
                    raise RuntimeError(response.get("error", "worker error"))
                self.send_json(HTTPStatus.OK, {"categories": response["categories"]})
            elif path.startswith("/players/") and path.endswith("/characters"):
                unknown = set(query) - {"limit"}
                if unknown:
                    raise RequestError(
                        "unknown query parameter(s): " + ", ".join(sorted(unknown))
                    )
                username = unquote(path[len("/players/") : -len("/characters")])
                limits = query.get("limit", [str(DEFAULT_CHARACTER_LIMIT)])
                if len(limits) != 1:
                    raise RequestError("limit must be specified at most once")
                listing = list_characters(
                    username,
                    limits[0],
                    timeout=self.server.characters_timeout,  # type: ignore[attr-defined]
                )
                self.send_json(HTTPStatus.OK, listing.to_dict())
            elif path == "/talents":
                payload = {"op": "list"}
                q = _query_text(query, "q")
                type_prefix = _query_text(query, "type")
                if q:
                    payload["q"] = q
                if type_prefix:
                    payload["type"] = type_prefix
                response = self.worker.request(payload)
                if not response.get("ok"):
                    raise RuntimeError(response.get("error", "worker error"))
                talents = response.get("talents", [])

                offset = _query_int(query, "offset", 0, 0, MAX_LIST_OFFSET)
                limit = _query_int(query, "limit", None, 0, MAX_LIST_LIMIT)
                total = len(talents)
                if limit is not None:
                    talents = talents[offset : offset + limit]
                else:
                    talents = talents[offset:]
                self.send_json(
                    HTTPStatus.OK,
                    {"count": len(talents), "total": total, "offset": offset, "talents": talents},
                )
            elif path.startswith("/talents/"):
                talent_id = _talent_id(
                    unquote(path[len("/talents/") :]), "talent id"
                )
                mastery = _query_mastery(query)
                response = self.worker.request(
                    {"op": "describe", "id": talent_id, "mastery": mastery}
                )
                if not response.get("ok"):
                    self.send_json(
                        HTTPStatus.NOT_FOUND,
                        {
                            "error": response.get("error", "unknown talent"),
                            "code": "not_found",
                        },
                    )
                else:
                    self.send_json(HTTPStatus.OK, response["talent"])
            else:
                if self.serve_static(path, spa_fallback=True):
                    return
                self.send_json(HTTPStatus.NOT_FOUND, {"error": "not found", "code": "not_found"})
        except VaultError as exc:
            self.send_json(exc.status, {"error": str(exc), "code": exc.code})
        except CharactersError as exc:
            self.send_json(
                exc.status, {"error": str(exc), "code": "characters_error"}
            )
        except RequestError as exc:
            self.send_json(
                exc.status, {"error": str(exc), "code": "invalid_request"}
            )
        except TimeoutError as exc:
            self.send_json(
                HTTPStatus.GATEWAY_TIMEOUT,
                {"error": str(exc), "code": "timeout"},
            )
        except WorkerPoolError as exc:
            self.send_json(exc.status, {"error": str(exc), "code": exc.code})
        except Exception as exc:
            self.send_json(
                HTTPStatus.SERVICE_UNAVAILABLE,
                {"error": str(exc), "code": "internal_error"},
            )


class ApiServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    worker: LuaWorker | WorkerPool
    pool: WorkerPool
    version: str
    engine: dict[str, object]
    tome_root: Path
    started_at: float
    characters_timeout: float
    catalog: CatalogService
    snapshot: SnapshotService
    presets: PresetService


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default=os.environ.get("HOST", "0.0.0.0"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8000")))
    parser.add_argument("--tome-root", default=os.environ.get("TOME_ROOT", "~/t-engine4"))
    parser.add_argument("--version", default=os.environ.get("TOME_VERSION"))
    parser.add_argument("--luajit", default=os.environ.get("LUAJIT", "luajit"))
    parser.add_argument("--startup-timeout", type=float, default=float(os.environ.get("STARTUP_TIMEOUT", "120")))
    parser.add_argument(
        "--characters-timeout",
        type=float,
        default=float(os.environ.get("CHARACTERS_TIMEOUT", str(DEFAULT_CHARACTER_TIMEOUT))),
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    root = Path(args.tome_root).expanduser().resolve()
    if not root.is_dir():
        raise SystemExit(f"ToME source tree not found: {root}")
    version = args.version or detect_version(root)
    prepare_runtime(root, version)

    workers = max(1, int(os.environ.get("TOME_WORKERS", "1")))
    worker = WorkerPool(
        lambda: LuaWorker(root, version, args.luajit, timeout=args.startup_timeout),
        size=workers,
        acquire_timeout=args.startup_timeout,
    )

    server = ApiServer((args.host, args.port), ApiHandler)
    server.worker = worker
    server.pool = worker
    server.version = version
    server.engine = engine_identity(version, root)
    server.tome_root = root
    server.started_at = time.monotonic()
    server.characters_timeout = args.characters_timeout
    data_dir = os.environ.get("TOME_BUILDER_DATA_DIR") or None
    server.catalog = CatalogService(worker.request, data_dir=data_dir)
    server.snapshot = SnapshotService(worker.request, data_dir=data_dir)
    server.presets = PresetService(
        worker.request,
        lambda: server.catalog.get().body,
    )

    def shutdown(signum, frame):  # noqa: ARG001
        print("Shutting down ...", flush=True)
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)

    print(f"Listening on http://{args.host}:{args.port}", flush=True)
    try:
        server.serve_forever()
    finally:
        server.server_close()
        worker.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
