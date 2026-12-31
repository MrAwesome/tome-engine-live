"""Production snapshot replay for ``POST /builder/snapshot``.

The module validates the contract ``CharacterDoc``, asks the Lua worker
(``{"op": "builder_snapshot", ...}`` -> ``backend/lua/builder_state.lua``) to
replay it, and normalises the reply into the contract ``Snapshot``.

Routing is deliberately not implemented here.  The integration owner wires
``SnapshotService.handle`` (or ``handle_snapshot``) into the ``/builder/snapshot``
POST branch; see ``SnapshotResponse`` for the exact status/body/header shape.

The Lua replay is the authority for engine state.  This module owns everything
that must not depend on Lua table order or on a single JSON encoder:

* validation of request shape before the worker is touched,
* contract field names and types,
* zero-based ``warnings[].opIndex`` (Lua's ``ipairs`` index is one-based),
* permanent-item names/carrier stats from ``backend/data/permanent_items.json``,
* canonical response bytes, so identical documents replay identically.
"""

from __future__ import annotations

import copy
import hashlib
import json
import math
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Mapping, MutableMapping, Sequence

SCHEMA = 1

DATA_DIR = Path(__file__).with_name("data")
PERMANENT_ITEMS_PATH = DATA_DIR / "permanent_items.json"

ORIGINS = frozenset({"preset", "new", "vault", "saved"})
STATS = ("str", "dex", "mag", "wil", "cun", "con", "lck")
STAT_KEYS = frozenset(STATS)
SEXES = frozenset({"Male", "Female"})
CAMPAIGNS = frozenset({"Maj'Eyal", "Orcs"})
TOGGLE_NAMES = frozenset({"christmas", "writhing_ring", "adept_passive_fix"})
HEART_STATES = frozenset({"none", "corrupted", "eaten", "corrupted_eaten"})
OVERRIDE_TARGETS = frozenset({"derived", "effective_levels", "mastery", "player"})
PLAYER_ATTRIBUTE_FIELDS = frozenset(
    {
        "life",
        "max_life",
        "life_regen",
        "healing_factor",
        "healing_factor_max",
        "global_speed",
        "movement_speed",
        "combat_physspeed",
        "combat_spellspeed",
        "combat_mindspeed",
        "lite",
        "sight",
        "infravision",
        "stealth",
        "invisible",
        "see_stealth",
        "see_invisible",
        "esp_range",
        "mana_regen",
        "stamina_regen",
        "psi_regen",
        "equilibrium_regen",
        "vim_regen",
        "positive_regen",
        "negative_regen",
        "hate_regen",
        "paradox_regen",
        "soul_regen",
        "steam_regen",
        "insanity_regen",
        "air_regen",
    }
)
POOL_MODES = frozenset({"computed", "manual"})
POOL_KEYS = ("stats", "class", "generic", "category", "prodigy")
PERMANENT_ACTIONS = frozenset(
    {
        "heart",
        "corrupted_heart",
        "corrupt_heart",
        "wyrm_bile",
        "elixir_focus",
        "elixir_foundations",
        "elixir_brawn",
        "elixir_stoneskin",
        "elixir_fox",
        "elixir_avoidance",
        "elixir_precision",
        "elixir_mysticism",
        "elixir_savior",
        "elixir_mastery",
        "elixir_explosive_force",
        "elixir_serendipity",
        "antimagic",
        "antimagic_adept",
        "orb_undeath",
        "orb_dragon",
        "orb_elements",
        "orb_destruction",
    }
)

MAX_LEVEL = 100
MAX_TALENT_LEVEL = 1000
MAX_OPS = 4096
MAX_ROLLS = 64
MAX_TEXT_LENGTH = 200
MAX_ABS_NUMBER = 1_000_000
MAX_CACHE = 128

CACHE_CONTROL = "no-store"


class SnapshotError(RuntimeError):
    """A typed error that can be returned through the builder error envelope."""

    status = 500

    def __init__(self, message: str, code: str = "snapshot_error", status: int | None = None) -> None:
        super().__init__(message)
        self.code = code
        if status is not None:
            self.status = status

    def as_response(self) -> dict[str, str]:
        return {"error": str(self), "code": self.code}


class SnapshotValidationError(SnapshotError):
    """The request does not satisfy the contract ``CharacterDoc`` shape."""

    status = 400

    def __init__(self, message: str) -> None:
        super().__init__(message, "invalid_request")


class SnapshotEngineError(SnapshotError):
    """The worker failed or returned a shape that is not a contract Snapshot."""

    status = 503

    def __init__(self, message: str, code: str = "snapshot_error", status: int | None = None) -> None:
        super().__init__(message, code, status)


class SnapshotTimeoutError(SnapshotEngineError):
    """The worker did not answer within the configured timeout."""

    status = 504

    def __init__(self, message: str = "worker timed out") -> None:
        super().__init__(message, "timeout", 504)


class SnapshotDataError(SnapshotEngineError):
    """A static builder data file cannot be read."""

    def __init__(self, message: str) -> None:
        super().__init__(message, "snapshot_data_error")


@dataclass(frozen=True)
class SnapshotResponse:
    """One HTTP-ready ``/builder/snapshot`` response.

    ``body`` is canonical JSON.  Write it verbatim (do not re-encode the parsed
    document) so repeated calls for the same character are byte-identical.
    """

    status: int
    body: bytes
    document: Mapping[str, Any] | None

    @property
    def headers(self) -> dict[str, str]:
        return {
            "Content-Type": "application/json; charset=utf-8",
            "Cache-Control": CACHE_CONTROL,
            "Access-Control-Allow-Origin": "*",
            "X-Content-Type-Options": "nosniff",
            "Content-Length": str(len(self.body)),
        }


def canonical_json(value: Any) -> bytes:
    """Deterministic bytes shared by the fixture and the endpoint."""

    text = json.dumps(
        value,
        ensure_ascii=False,
        allow_nan=False,
        indent=2,
        sort_keys=True,
    )
    return (text + "\n").encode("utf-8")


# ---------------------------------------------------------------------------
# Request validation
# ---------------------------------------------------------------------------


def _fail(where: str, message: str) -> None:
    raise SnapshotValidationError(f"{where}: {message}")


def _require_object(value: Any, where: str, *, default: Any = None) -> dict[str, Any]:
    if value is None and default is not None:
        return copy.deepcopy(default)
    if not isinstance(value, Mapping):
        _fail(where, "expected an object")
    return dict(value)


def _require_list(value: Any, where: str, *, default: Any = None) -> list[Any]:
    if value is None and default is not None:
        return list(default)
    if not isinstance(value, list):
        _fail(where, "expected an array")
    return value


def _require_string(
    value: Any,
    where: str,
    *,
    nonempty: bool = True,
    choices: frozenset[str] | None = None,
) -> str:
    if not isinstance(value, str):
        _fail(where, "expected a string")
    if nonempty and not value:
        _fail(where, "must not be empty")
    if len(value) > MAX_TEXT_LENGTH:
        _fail(where, f"must be at most {MAX_TEXT_LENGTH} characters")
    if choices is not None and value not in choices:
        _fail(where, f"unknown value {value!r}; expected one of {sorted(choices)}")
    return value


def _require_number(
    value: Any,
    where: str,
    *,
    minimum: float | None = None,
    maximum: float | None = None,
) -> float | int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        _fail(where, "expected a number")
    if not math.isfinite(value):
        _fail(where, "must be finite")
    if abs(value) > MAX_ABS_NUMBER:
        _fail(where, f"must be within +/-{MAX_ABS_NUMBER}")
    if minimum is not None and value < minimum:
        _fail(where, f"must be >= {minimum}")
    if maximum is not None and value > maximum:
        _fail(where, f"must be <= {maximum}")
    return value


def _require_integer(
    value: Any,
    where: str,
    *,
    minimum: int | None = None,
    maximum: int | None = None,
) -> int:
    number = _require_number(value, where, minimum=minimum, maximum=maximum)
    if int(number) != number:
        _fail(where, "expected an integer")
    return int(number)


def _require_bool(value: Any, where: str) -> bool:
    if not isinstance(value, bool):
        _fail(where, "expected a boolean")
    return value


def _number_map(
    value: Any,
    where: str,
    *,
    allowed_keys: frozenset[str] | None = None,
) -> dict[str, float | int]:
    mapping = _require_object(value, where)
    result: dict[str, float | int] = {}
    for key, raw in mapping.items():
        if not isinstance(key, str) or not key:
            _fail(where, "keys must be non-empty strings")
        if len(key) > MAX_TEXT_LENGTH:
            _fail(f"{where}.{key}", "key is too long")
        if allowed_keys is not None and key not in allowed_keys:
            _fail(f"{where}.{key}", "not a contract stat")
        result[key] = _require_number(raw, f"{where}.{key}")
    return result


def _validate_talents_types(value: Any, where: str) -> dict[str, dict[str, Any]]:
    mapping = _require_object(value, where)
    result: dict[str, dict[str, Any]] = {}
    for key, entry in mapping.items():
        _require_string(key, f"{where} key")
        item = _require_object(entry, f"{where}.{key}")
        result[key] = {
            "known": _require_bool(item.get("known"), f"{where}.{key}.known"),
            "mastery": _require_number(item.get("mastery"), f"{where}.{key}.mastery", minimum=0),
        }
    return result


def _validate_op(value: Any, index: int) -> dict[str, Any]:
    where = f"ops[{index}]"
    op = _require_object(value, where)
    name = _require_string(op.get("op"), f"{where}.op")
    out: dict[str, Any] = {"op": name}

    def ident(field: str = "id") -> str:
        out[field] = _require_string(op.get(field), f"{where}.{field}")
        return out[field]

    if name in {"learn_talent", "unlearn_talent"}:
        ident()
        if "level" in op and op["level"] is not None:
            out["level"] = _require_integer(
                op["level"], f"{where}.level", minimum=1, maximum=MAX_TALENT_LEVEL
            )
        if "free" in op and op["free"] is not None:
            out["free"] = _require_bool(op["free"], f"{where}.free")
    elif name == "set_talent":
        ident()
        out["raw"] = _require_integer(
            op.get("raw"), f"{where}.raw", minimum=0, maximum=MAX_TALENT_LEVEL
        )
    elif name in {"learn_category", "unlearn_category", "reset_category"}:
        ident()
        if name == "learn_category" and "free" in op and op["free"] is not None:
            out["free"] = _require_bool(op["free"], f"{where}.free")
    elif name == "set_mastery":
        ident()
        out["mastery"] = _require_number(
            op.get("mastery"), f"{where}.mastery", minimum=0, maximum=MAX_ABS_NUMBER
        )
    elif name == "set_stat":
        out["stat"] = _require_string(op.get("stat"), f"{where}.stat", choices=STAT_KEYS)
        out["value"] = _require_number(op.get("value"), f"{where}.value")
        out["field"] = _require_string(
            op.get("field"), f"{where}.field", choices=frozenset({"stats", "inc_stats"})
        )
    elif name == "set_level":
        out["level"] = _require_integer(
            op.get("level"), f"{where}.level", minimum=1, maximum=MAX_LEVEL
        )
    elif name == "set_identity":
        for field in ("race", "subrace", "class", "subclass"):
            out[field] = _require_string(op.get(field), f"{where}.{field}")
        out["sex"] = _require_string(op.get("sex"), f"{where}.sex", choices=SEXES)
    elif name == "set_campaign":
        out["world"] = _require_string(op.get("world"), f"{where}.world", choices=CAMPAIGNS)
        out["difficulty"] = _require_string(op.get("difficulty"), f"{where}.difficulty")
        out["permadeath"] = _require_string(op.get("permadeath"), f"{where}.permadeath")
    elif name == "toggle":
        out["name"] = _require_string(op.get("name"), f"{where}.name", choices=TOGGLE_NAMES)
        out["value"] = _require_bool(op.get("value"), f"{where}.value")
    elif name == "permanent_action":
        out["action"] = _require_string(
            op.get("action"), f"{where}.action", choices=PERMANENT_ACTIONS
        )
        if "roll" in op and op["roll"] is not None:
            rolls = _require_list(op["roll"], f"{where}.roll")
            if len(rolls) > MAX_ROLLS:
                _fail(f"{where}.roll", f"at most {MAX_ROLLS} values")
            out["roll"] = [
                _require_number(value, f"{where}.roll[{roll_index}]")
                for roll_index, value in enumerate(rolls)
            ]
    elif name in {"set_override", "clear_override"}:
        out["target"] = _require_string(
            op.get("target"), f"{where}.target", choices=OVERRIDE_TARGETS
        )
        ident()
        if out["target"] == "player" and out["id"] not in PLAYER_ATTRIBUTE_FIELDS:
            _fail(f"{where}.id", f"unknown player attribute {out['id']!r}")
        if name == "set_override":
            out["value"] = _require_number(op.get("value"), f"{where}.value")
    elif name == "set_pool_mode":
        out["mode"] = _require_string(op.get("mode"), f"{where}.mode", choices=POOL_MODES)
        if "values" in op and op["values"] is not None:
            values = _number_map(op["values"], f"{where}.values")
            for key in values:
                if key not in POOL_KEYS:
                    _fail(f"{where}.values.{key}", "not a contract pool")
            out["values"] = values
    else:
        _fail(f"{where}.op", f"unknown op {name!r}")
    return out


def validate_character_doc(value: Any) -> dict[str, Any]:
    """Validate and normalise a contract ``CharacterDoc`` for replay.

    Unknown talent/category IDs are intentionally *not* rejected here: the
    engine owns that registry, so missing IDs become op warnings in the
    snapshot instead of a 400.  Only the request shape is checked.
    """

    doc = _require_object(value, "character")

    schema = doc.get("schema")
    if isinstance(schema, bool) or schema != SCHEMA:
        _fail("character.schema", f"expected the literal {SCHEMA}")

    out: dict[str, Any] = {"schema": SCHEMA}

    if "id" in doc:
        out["id"] = _require_string(doc["id"], "character.id")
    if "name" in doc:
        out["name"] = _require_string(doc["name"], "character.name", nonempty=False)
    if "origin" in doc:
        out["origin"] = _require_string(doc["origin"], "character.origin", choices=ORIGINS)

    identity = _require_object(doc.get("identity"), "character.identity")
    out["identity"] = {}
    for field in ("race", "subrace", "class", "subclass"):
        out["identity"][field] = _require_string(
            identity.get(field), f"character.identity.{field}"
        )
    out["identity"]["sex"] = _require_string(
        identity.get("sex"), "character.identity.sex", choices=SEXES
    )

    campaign = _require_object(doc.get("campaign"), "character.campaign")
    out["campaign"] = {
        "world": _require_string(campaign.get("world"), "character.campaign.world", choices=CAMPAIGNS),
        "difficulty": _require_string(campaign.get("difficulty"), "character.campaign.difficulty"),
        "permadeath": _require_string(campaign.get("permadeath"), "character.campaign.permadeath"),
    }

    out["level"] = _require_integer(
        doc.get("level"), "character.level", minimum=1, maximum=MAX_LEVEL
    )

    base_in = _require_object(doc.get("base"), "character.base")
    base: dict[str, Any] = {
        "stats": _number_map(base_in.get("stats", {}), "character.base.stats", allowed_keys=STAT_KEYS),
        "inc_stats": _number_map(
            base_in.get("inc_stats", {}), "character.base.inc_stats", allowed_keys=STAT_KEYS
        ),
        "talents": _number_map(base_in.get("talents", {}), "character.base.talents"),
        "talents_types": _validate_talents_types(
            base_in.get("talents_types", {}), "character.base.talents_types"
        ),
    }
    for talent_id, raw in base["talents"].items():
        if raw < 0:
            _fail(f"character.base.talents.{talent_id}", "must be >= 0")
    if "healing_factor" in base_in:
        base["healing_factor"] = _require_number(
            base_in["healing_factor"], "character.base.healing_factor"
        )
    permanent_in = _require_list(
        base_in.get("permanent_items", []), "character.base.permanent_items"
    )
    base["permanent_items"] = [
        _require_string(item, f"character.base.permanent_items[{index}]")
        for index, item in enumerate(permanent_in)
    ]
    out["base"] = base

    ops_in = _require_list(doc.get("ops"), "character.ops")
    if len(ops_in) > MAX_OPS:
        _fail("character.ops", f"at most {MAX_OPS} operations")
    out["ops"] = [_validate_op(op, index) for index, op in enumerate(ops_in)]

    overrides_in = _require_object(doc.get("overrides", {}), "character.overrides")
    out["overrides"] = {
        "derived": _number_map(overrides_in.get("derived", {}), "character.overrides.derived"),
        "effective_levels": _number_map(
            overrides_in.get("effective_levels", {}), "character.overrides.effective_levels"
        ),
        "mastery": _number_map(overrides_in.get("mastery", {}), "character.overrides.mastery"),
        "player": _number_map(
            overrides_in.get("player", {}),
            "character.overrides.player",
            allowed_keys=PLAYER_ATTRIBUTE_FIELDS,
        ),
    }

    pools_in = _require_object(doc.get("pools", {}), "character.pools")
    pools_mode = _require_string(
        pools_in.get("mode", "computed"), "character.pools.mode", choices=POOL_MODES
    )
    manual = _number_map(pools_in.get("manual", {}), "character.pools.manual")
    for key in manual:
        if key not in POOL_KEYS:
            _fail(f"character.pools.manual.{key}", "not a contract pool")
    out["pools"] = {"mode": pools_mode, "manual": manual}

    toggles_in = _require_object(doc.get("toggles", {}), "character.toggles")
    toggles: dict[str, Any] = {}
    for key in (
        "adept",
        "adept_passive_fix",
        "antimagic",
        "antimagic_adept",
        "christmas",
        "writhing_ring",
        "elixir_focus",
        "elixir_foundations",
        "elixir_brawn",
        "elixir_stoneskin",
        "elixir_fox",
        "elixir_avoidance",
        "elixir_precision",
        "elixir_mysticism",
        "elixir_savior",
        "elixir_mastery",
        "elixir_explosive_force",
        "elixir_serendipity",
    ):
        if key in toggles_in:
            toggles[key] = _require_bool(toggles_in[key], f"character.toggles.{key}")
    if "heart" in toggles_in:
        toggles["heart"] = _require_string(
            toggles_in["heart"], "character.toggles.heart", choices=HEART_STATES
        )
    out["toggles"] = toggles

    return out


# ---------------------------------------------------------------------------
# Reply normalisation
# ---------------------------------------------------------------------------


def load_permanent_items(path: str | Path | None = None) -> dict[str, dict[str, Any]]:
    """Return permanent item id -> ``{name, carrierStats}``.

    The catalog owns the display names and carrier stats; the Lua replay only
    knows the IDs from ``base.permanent_items`` and orb ``permanent_action`` ops.
    """

    source = Path(path) if path is not None else PERMANENT_ITEMS_PATH
    try:
        with source.open("r", encoding="utf-8") as handle:
            document = json.load(handle)
    except FileNotFoundError as exc:
        raise SnapshotDataError(f"missing snapshot data file: {source}") from exc
    except OSError as exc:
        raise SnapshotDataError(f"cannot read snapshot data file {source}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise SnapshotDataError(f"invalid JSON in {source}: {exc}") from exc

    if not isinstance(document, Mapping) or document.get("schema") != SCHEMA:
        raise SnapshotDataError("permanent_items.json: schema must be 1")
    items = document.get("permanentItems")
    if not isinstance(items, list):
        raise SnapshotDataError("permanent_items.json.permanentItems must be an array")

    result: dict[str, dict[str, Any]] = {}
    for index, raw in enumerate(items):
        where = f"permanent_items.json.permanentItems[{index}]"
        if not isinstance(raw, Mapping):
            raise SnapshotDataError(f"{where} must be an object")
        item_id = raw.get("id")
        name = raw.get("name")
        if not isinstance(item_id, str) or not item_id:
            raise SnapshotDataError(f"{where}.id must be a non-empty string")
        if not isinstance(name, str) or not name:
            raise SnapshotDataError(f"{where}.name must be a non-empty string")
        stats = raw.get("carrierStats", {})
        if not isinstance(stats, Mapping):
            raise SnapshotDataError(f"{where}.carrierStats must be an object")
        carrier: dict[str, float | int] = {}
        for stat, value in stats.items():
            if stat not in STAT_KEYS:
                raise SnapshotDataError(f"{where}.carrierStats.{stat} is not a contract stat")
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise SnapshotDataError(f"{where}.carrierStats.{stat} must be a number")
            carrier[stat] = value
        result[item_id] = {"name": name, "carrierStats": carrier}
    return result


def _engine_error(where: str, message: str) -> None:
    raise SnapshotEngineError(f"{where}: {message}", "snapshot_invalid")


def _engine_object(value: Any, where: str) -> dict[str, Any]:
    # json4lua encodes an empty Lua table as `[]`; the engine uses empty
    # tables for maps such as an empty category list. Treat only that exact
    # shape as an empty object; non-empty arrays are still rejected.
    if value == []:
        return {}
    if not isinstance(value, Mapping):
        _engine_error(where, "expected an object")
    return dict(value)


def _engine_list(value: Any, where: str) -> list[Any]:
    if not isinstance(value, list):
        _engine_error(where, "expected an array")
    return value


def _engine_string(value: Any, where: str) -> str:
    if not isinstance(value, str) or not value:
        _engine_error(where, "expected a non-empty string")
    return value


def _engine_number(value: Any, where: str) -> float | int:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        _engine_error(where, "expected a finite number")
    return value


def _engine_number_map(value: Any, where: str) -> dict[str, float | int]:
    mapping = _engine_object(value, where)
    result: dict[str, float | int] = {}
    for key, raw in mapping.items():
        if not isinstance(key, str) or not key:
            _engine_error(where, "keys must be non-empty strings")
        result[key] = _engine_number(raw, f"{where}.{key}")
    return result


def _engine_bool(value: Any, where: str) -> bool:
    if not isinstance(value, bool):
        _engine_error(where, "expected a boolean")
    return value


def _normalise_warning(value: Any, index: int) -> dict[str, Any]:
    where = f"snapshot.warnings[{index}]"
    warning = _engine_object(value, where)
    out: dict[str, Any] = {
        "code": _engine_string(warning.get("code"), f"{where}.code"),
        "message": _engine_string(warning.get("message"), f"{where}.message"),
    }
    if "opIndex" in warning and warning["opIndex"] is not None:
        raw = _engine_number(warning["opIndex"], f"{where}.opIndex")
        if int(raw) != raw or raw < 1:
            _engine_error(f"{where}.opIndex", "expected a positive integer")
        # Lua replays with ipairs (one-based); CharacterDoc.ops is JavaScript.
        out["opIndex"] = int(raw) - 1
    if warning.get("talentId") is not None:
        out["talentId"] = _engine_string(warning["talentId"], f"{where}.talentId")
    if warning.get("categoryId") is not None:
        out["categoryId"] = _engine_string(warning["categoryId"], f"{where}.categoryId")
    return out


def _normalise_permanent_items(
    value: Any,
    permanent_items: Mapping[str, Mapping[str, Any]] | None,
) -> list[dict[str, Any]]:
    raw_items = _engine_list(value, "snapshot.items.permanent")
    by_id: dict[str, dict[str, Any]] = {}
    for index, raw in enumerate(raw_items):
        where = f"snapshot.items.permanent[{index}]"
        item = _engine_object(raw, where)
        item_id = _engine_string(item.get("id"), f"{where}.id")
        catalog = permanent_items.get(item_id) if permanent_items is not None else None
        if catalog is not None:
            carrier = {
                stat: _engine_number(amount, f"{where}.carrierStats.{stat}")
                for stat, amount in catalog.get("carrierStats", {}).items()
            }
            name = str(catalog["name"])
        else:
            name = _engine_string(item.get("name", item_id), f"{where}.name")
            carrier = _engine_number_map(item.get("carrierStats", {}), f"{where}.carrierStats")
        by_id[item_id] = {"id": item_id, "name": name, "carrierStats": carrier}
    return [by_id[item_id] for item_id in sorted(by_id)]


def normalise_snapshot(
    value: Any,
    *,
    permanent_items: Mapping[str, Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Return a contract ``Snapshot`` from a raw ``builder_state.lua`` reply."""

    snapshot = _engine_object(value, "snapshot")
    schema = snapshot.get("schema")
    if isinstance(schema, bool) or schema != SCHEMA:
        _engine_error("snapshot.schema", f"expected the literal {SCHEMA}")

    raw_engine = _engine_object(snapshot.get("engine"), "snapshot.engine")
    engine = {
        "version": _engine_string(raw_engine.get("version"), "snapshot.engine.version"),
        "dlcs": sorted(
            {
                _engine_string(item, f"snapshot.engine.dlcs[{index}]")
                for index, item in enumerate(
                    _engine_list(raw_engine.get("dlcs", []), "snapshot.engine.dlcs")
                )
            }
        ),
        "dlcHash": _engine_string(raw_engine.get("dlcHash"), "snapshot.engine.dlcHash"),
    }

    context = _engine_object(snapshot.get("context"), "snapshot.context")
    player = _engine_object(context.get("player"), "snapshot.context.player")
    derived = _engine_object(context.get("derived"), "snapshot.context.derived")

    raw_known = _engine_object(snapshot.get("known"), "snapshot.known")
    raw_categories = _engine_object(
        raw_known.get("categories"), "snapshot.known.categories"
    )
    categories: dict[str, dict[str, Any]] = {}
    for key, raw in raw_categories.items():
        where = f"snapshot.known.categories.{key}"
        entry = _engine_object(raw, where)
        categories[key] = {
            "known": _engine_bool(entry.get("known"), f"{where}.known"),
            "mastery": _engine_number(entry.get("mastery"), f"{where}.mastery"),
        }

    raw_pools = _engine_object(snapshot.get("pools"), "snapshot.pools")
    pools: dict[str, Any] = {}
    for key in POOL_KEYS:
        pools[key] = _engine_number(raw_pools.get(key), f"snapshot.pools.{key}")
    pools["manualApplied"] = _engine_bool(
        raw_pools.get("manualApplied", False), "snapshot.pools.manualApplied"
    )
    pools["sources"] = _engine_number_map(
        raw_pools.get("sources", {}), "snapshot.pools.sources"
    )

    raw_prodigies = _engine_object(snapshot.get("prodigies"), "snapshot.prodigies")
    known_prodigies = {
        _engine_string(item, f"snapshot.prodigies.known[{index}]")
        for index, item in enumerate(
            _engine_list(raw_prodigies.get("known", []), "snapshot.prodigies.known")
        )
    }
    ring = raw_prodigies.get("ringGranted")
    prodigies = {
        "known": sorted(known_prodigies),
        "ringGranted": None
        if ring is None
        else _engine_string(ring, "snapshot.prodigies.ringGranted"),
        "points": _engine_number(raw_prodigies.get("points"), "snapshot.prodigies.points"),
        "slots": {},
    }
    raw_slots = _engine_object(raw_prodigies.get("slots"), "snapshot.prodigies.slots")
    for slot in ("level25", "level42", "christmas", "ring"):
        prodigies["slots"][slot] = _engine_bool(
            raw_slots.get(slot), f"snapshot.prodigies.slots.{slot}"
        )

    raw_items = _engine_object(snapshot.get("items"), "snapshot.items")

    warnings: list[dict[str, Any]] = []
    for index, raw in enumerate(
        _engine_list(snapshot.get("warnings", []), "snapshot.warnings")
    ):
        warnings.append(_normalise_warning(raw, index))

    return {
        "schema": SCHEMA,
        "engine": engine,
        "contextKey": _engine_string(snapshot.get("contextKey"), "snapshot.contextKey"),
        "context": {"player": player, "derived": derived},
        "known": {
            "talents": _engine_number_map(raw_known.get("talents"), "snapshot.known.talents"),
            "categories": categories,
        },
        "effectiveLevels": _engine_number_map(
            snapshot.get("effectiveLevels"), "snapshot.effectiveLevels"
        ),
        "pools": pools,
        "prodigies": prodigies,
        "items": {
            "permanent": _normalise_permanent_items(
                raw_items.get("permanent", []), permanent_items
            )
        },
        "warnings": warnings,
    }


# ---------------------------------------------------------------------------
# Service
# ---------------------------------------------------------------------------


class SnapshotService:
    """Replay validated characters through the worker and cache canonical bytes.

    ``worker_request`` is the existing ``LuaWorker.request`` callable; it must
    return the standard worker envelope (``{"ok": True, "result": {...}}``).
    """

    def __init__(
        self,
        worker_request: Callable[[dict[str, Any]], Mapping[str, Any]],
        *,
        permanent_items: Mapping[str, Mapping[str, Any]] | None = None,
        data_dir: str | Path | None = None,
        max_cache: int = MAX_CACHE,
    ) -> None:
        self._worker_request = worker_request
        if permanent_items is None:
            source = (
                Path(data_dir) / "permanent_items.json"
                if data_dir is not None
                else PERMANENT_ITEMS_PATH
            )
            permanent_items = load_permanent_items(source)
        self._permanent_items = permanent_items
        self._max_cache = max(1, max_cache)
        self._cache: OrderedDict[str, dict[str, Any]] = OrderedDict()

    def invalidate(self) -> None:
        """Drop cached snapshots (engine/DLC reload or worker restart)."""

        self._cache.clear()

    def snapshot(self, character: Any) -> dict[str, Any]:
        """Validate ``character`` and return a contract ``Snapshot``."""

        document = validate_character_doc(character)
        key = hashlib.sha256(canonical_json(document)).hexdigest()
        cached = self._cache.get(key)
        if cached is not None:
            self._cache.move_to_end(key)
            return copy.deepcopy(cached)

        try:
            envelope = self._worker_request(
                {"op": "builder_snapshot", "character": document}
            )
        except TimeoutError:
            raise SnapshotTimeoutError() from None
        except Exception as exc:  # worker pipes raise RuntimeError
            raise SnapshotEngineError(str(exc), "worker_error") from exc

        if not isinstance(envelope, Mapping):
            raise SnapshotEngineError("worker returned a non-object response", "worker_error")
        if not envelope.get("ok"):
            code = str(envelope.get("code") or "snapshot_error")
            status = 400 if code in {"bad_request", "invalid_request"} else 503
            raise SnapshotEngineError(
                str(envelope.get("error") or "worker error"), code, status
            )

        raw = envelope.get("result")
        if not isinstance(raw, Mapping):
            raise SnapshotEngineError("worker returned no snapshot", "worker_error")

        snapshot = normalise_snapshot(raw, permanent_items=self._permanent_items)
        self._cache[key] = copy.deepcopy(snapshot)
        while len(self._cache) > self._max_cache:
            self._cache.popitem(last=False)
        return snapshot

    def snapshot_bytes(self, character: Any) -> bytes:
        """Canonical response bytes for ``character``."""

        return canonical_json(self.snapshot(character))

    def handle(self, payload: Any) -> SnapshotResponse:
        """Return the HTTP-ready response for a parsed request body."""

        try:
            if not isinstance(payload, Mapping):
                raise SnapshotValidationError(
                    'request body must be {"character": CharacterDoc}'
                )
            if "character" not in payload:
                raise SnapshotValidationError(
                    'request body must be {"character": CharacterDoc}'
                )
            snapshot = self.snapshot(payload["character"])
            return SnapshotResponse(200, canonical_json(snapshot), snapshot)
        except SnapshotError as error:
            return SnapshotResponse(error.status, canonical_json(error.as_response()), None)


def handle_snapshot(payload: Any, service: SnapshotService) -> tuple[int, dict[str, Any]]:
    """``(status, body)`` convenience for route handlers that use ``send_json``."""

    response = service.handle(payload)
    if response.document is not None:
        return response.status, dict(response.document)
    return response.status, json.loads(response.body)


__all__ = [
    "CACHE_CONTROL",
    "MAX_CACHE",
    "SnapshotDataError",
    "SnapshotEngineError",
    "SnapshotError",
    "SnapshotResponse",
    "SnapshotService",
    "SnapshotTimeoutError",
    "SnapshotValidationError",
    "canonical_json",
    "handle_snapshot",
    "load_permanent_items",
    "normalise_snapshot",
    "validate_character_doc",
]
