"""Production catalog assembly for ``GET /builder/catalog``.

The Lua worker answers ``builder_catalog`` with the contract ``Catalog``
skeleton: engine identity, birth descriptors, categories, talents, and
prodigies.  This module merges the scanner outputs owned by other tasks and
serves the result with a stable ETag:

* ``backend/data/optional_categories.json`` (T1.4)
* ``backend/data/category_masteries.json`` (T1.4)
* ``backend/data/prodigy_grants.json`` (T1.10)
* ``backend/data/permanent_items.json`` (T1.3)

Routing is deliberately not implemented here.  The integration owner wires
``CatalogService.get`` into the ``/builder/catalog`` GET branch; see
``response_headers`` / ``CatalogResult`` for the exact response fields.
"""

from __future__ import annotations

import copy
import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Sequence

SCHEMA = 1

DATA_DIR = Path(__file__).with_name("data")
FIXTURE_PATH = Path(__file__).with_name("fixtures") / "catalog.json"

CAMPAIGNS = ("Maj'Eyal", "Orcs")

SOURCE_KIND_ORDER = (
    "class",
    "race",
    "optional-escort",
    "optional-quest",
    "optional-prodigy",
    "optional-trainer",
    "optional-campaign",
)

PERMANENT_ACTION_IDS = (
    "heart",
    "corrupt_heart",
    "corrupted_heart",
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
)

PERMANENT_ACTION_KINDS = ("consumable", "quest", "antimagic")

STAT_KEYS = ("str", "dex", "mag", "wil", "cun", "con", "lck")

CACHE_CONTROL = "public, max-age=300, must-revalidate"


class CatalogError(RuntimeError):
    """Raised when the worker or static catalog data cannot produce a catalog."""

    def __init__(self, message: str, code: str = "catalog_error") -> None:
        super().__init__(message)
        self.code = code


class CatalogDataError(CatalogError):
    """Raised when a ``backend/data`` catalog source is malformed."""

    def __init__(self, message: str) -> None:
        super().__init__(message, "catalog_data_error")


@dataclass(frozen=True)
class BuilderData:
    """Static scanner output merged into the engine catalog."""

    optional_categories: tuple[Mapping[str, Any], ...]
    category_masteries: Mapping[str, tuple[float, ...]]
    prodigy_grants: Mapping[str, Mapping[str, Any]]
    permanent_items: tuple[Mapping[str, Any], ...]
    permanent_actions: tuple[Mapping[str, Any], ...]


@dataclass(frozen=True)
class CatalogResult:
    """One HTTP-ready catalog response."""

    status: int
    body: bytes
    etag: str
    generated_at: str
    headers: Mapping[str, str]

    @property
    def not_modified(self) -> bool:
        return self.status == 304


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


def etag_for(body: bytes) -> str:
    """Strong ETag derived from the exact response bytes."""
    return '"' + hashlib.sha256(body).hexdigest() + '"'


def engine_key(engine: Mapping[str, Any]) -> str:
    """Return ``version:dlcHash`` for cache keys and ``?v=`` URLs."""
    version = engine.get("version")
    dlc_hash = engine.get("dlcHash")
    if not isinstance(version, str) or not version:
        raise CatalogError("engine.version is missing", "catalog_invalid")
    if not isinstance(dlc_hash, str) or not dlc_hash:
        raise CatalogError("engine.dlcHash is missing", "catalog_invalid")
    return f"{version}:{dlc_hash}"


def response_headers(body: bytes, etag: str, *, status: int = 200) -> dict[str, str]:
    """Headers the integration owner must copy onto the response."""
    headers = {
        "Content-Type": "application/json; charset=utf-8",
        "Cache-Control": CACHE_CONTROL,
        "ETag": etag,
        "Access-Control-Allow-Origin": "*",
        "X-Content-Type-Options": "nosniff",
        "Content-Length": str(len(body)) if status == 200 else "0",
    }
    return headers


def _load_json(path: Path) -> Any:
    try:
        with path.open("r", encoding="utf-8") as handle:
            return json.load(handle)
    except FileNotFoundError as exc:
        raise CatalogDataError(f"missing catalog data file: {path}") from exc
    except OSError as exc:
        raise CatalogDataError(f"cannot read catalog data file {path}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise CatalogDataError(f"invalid JSON in {path}: {exc}") from exc


def _require_mapping(value: Any, where: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise CatalogDataError(f"{where} must be an object")
    return value


def _require_list(value: Any, where: str) -> list[Any]:
    if not isinstance(value, list):
        raise CatalogDataError(f"{where} must be an array")
    return value


def _require_string(value: Any, where: str) -> str:
    if not isinstance(value, str) or not value:
        raise CatalogDataError(f"{where} must be a non-empty string")
    return value


def _number_map(value: Any, where: str) -> dict[str, float]:
    mapping = _require_mapping(value, where)
    result: dict[str, float] = {}
    for key, raw in mapping.items():
        if key not in STAT_KEYS:
            raise CatalogDataError(f"{where}.{key} is not a contract stat")
        if isinstance(raw, bool) or not isinstance(raw, (int, float)):
            raise CatalogDataError(f"{where}.{key} must be a number")
        result[key] = float(raw)
    return result


def _string_array(value: Any, where: str) -> list[str]:
    items = _require_list(value, where)
    result = []
    for index, item in enumerate(items):
        result.append(_require_string(item, f"{where}[{index}]"))
    return result


def _validate_optional_categories(raw: Any) -> tuple[Mapping[str, Any], ...]:
    document = _require_mapping(raw, "optional_categories.json")
    if document.get("schema") != SCHEMA:
        raise CatalogDataError("optional_categories.json: schema must be 1")
    entries = _require_list(document.get("categories"), "optional_categories.json.categories")
    result = []
    for index, item in enumerate(entries):
        where = f"optional_categories.json.categories[{index}]"
        entry = _require_mapping(item, where)
        source = entry.get("source")
        if source not in SOURCE_KIND_ORDER:
            raise CatalogDataError(f"{where}.source is not a contract SourceKind")
        campaigns = [campaign for campaign in _string_array(entry.get("campaigns"), f"{where}.campaigns") if campaign in CAMPAIGNS]
        item = {
            "id": _require_string(entry.get("id"), f"{where}.id"),
            "name": _require_string(entry.get("name"), f"{where}.name"),
            "source": source,
            "campaigns": campaigns,
            "description": _require_string(entry.get("description"), f"{where}.description"),
        }
        # Class-evolution categories name the birth descriptor that enables
        # them; the client hides them from every other class.
        if entry.get("eligibility") is not None:
            item["eligibility"] = _require_string(
                entry.get("eligibility"), f"{where}.eligibility"
            )
        result.append(item)
    return tuple(result)


def _validate_masteries(raw: Any) -> dict[str, tuple[float, ...]]:
    document = _require_mapping(raw, "category_masteries.json")
    if document.get("schema") != SCHEMA:
        raise CatalogDataError("category_masteries.json: schema must be 1")
    entries = _require_mapping(document.get("masteries"), "category_masteries.json.masteries")
    result: dict[str, tuple[float, ...]] = {}
    for category_id, values in entries.items():
        _require_string(category_id, "category_masteries.json.masteries key")
        items = _require_list(values, f"category_masteries.json.masteries[{category_id!r}]")
        clean = {1.0}
        for index, value in enumerate(items):
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise CatalogDataError(
                    f"category_masteries.json.masteries[{category_id!r}][{index}] must be a number"
                )
            clean.add(float(value))
        result[category_id] = tuple(sorted(clean))
    return result


def _validate_prodigy_grants(raw: Any) -> dict[str, Mapping[str, Any]]:
    document = _require_mapping(raw, "prodigy_grants.json")
    if document.get("schema") != SCHEMA:
        raise CatalogDataError("prodigy_grants.json: schema must be 1")
    entries = _require_mapping(document.get("prodigies"), "prodigy_grants.json.prodigies")
    result: dict[str, Mapping[str, Any]] = {}
    for prodigy_id, value in entries.items():
        _require_string(prodigy_id, "prodigy_grants.json.prodigies key")
        grant = _require_mapping(value, f"prodigy_grants.json.prodigies[{prodigy_id!r}]")
        result[prodigy_id] = {
            "grantedTalents": tuple(
                _string_array(
                    grant.get("grantedTalents", []),
                    f"prodigy_grants.json.prodigies[{prodigy_id!r}].grantedTalents",
                )
            ),
            "grantedCategories": tuple(
                _string_array(
                    grant.get("grantedCategories", []),
                    f"prodigy_grants.json.prodigies[{prodigy_id!r}].grantedCategories",
                )
            ),
        }
    return result


def _validate_permanent(raw: Any) -> tuple[tuple[Mapping[str, Any], ...], tuple[Mapping[str, Any], ...]]:
    document = _require_mapping(raw, "permanent_items.json")
    if document.get("schema") != SCHEMA:
        raise CatalogDataError("permanent_items.json: schema must be 1")

    items = []
    for index, value in enumerate(
        _require_list(document.get("permanentItems"), "permanent_items.json.permanentItems")
    ):
        where = f"permanent_items.json.permanentItems[{index}]"
        item = _require_mapping(value, where)
        clean = {
            "id": _require_string(item.get("id"), f"{where}.id"),
            "name": _require_string(item.get("name"), f"{where}.name"),
            "carrierStats": _number_map(item.get("carrierStats", {}), f"{where}.carrierStats"),
            "source": _require_string(item.get("source"), f"{where}.source"),
        }
        if item.get("icon") is not None:
            clean["icon"] = _require_string(item["icon"], f"{where}.icon")
        items.append(clean)

    actions = []
    seen_actions = set()
    for index, value in enumerate(
        _require_list(document.get("permanentActions"), "permanent_items.json.permanentActions")
    ):
        where = f"permanent_items.json.permanentActions[{index}]"
        action = _require_mapping(value, where)
        action_id = _require_string(action.get("id"), f"{where}.id")
        if action_id not in PERMANENT_ACTION_IDS:
            raise CatalogDataError(f"{where}.id {action_id!r} is not a contract action")
        if action_id in seen_actions:
            raise CatalogDataError(f"{where}.id {action_id!r} is duplicated")
        seen_actions.add(action_id)
        kind = action.get("kind")
        if kind not in PERMANENT_ACTION_KINDS:
            raise CatalogDataError(f"{where}.kind is not a contract kind")
        clean = {
            "id": action_id,
            "name": _require_string(action.get("name"), f"{where}.name"),
            "kind": kind,
            "description": _require_string(action.get("description"), f"{where}.description"),
        }
        for field in ("icon", "logLine", "eligibility"):
            if action.get(field) is not None:
                clean[field] = _require_string(action[field], f"{where}.{field}")
        actions.append(clean)

    missing = sorted(set(PERMANENT_ACTION_IDS) - seen_actions)
    if missing:
        raise CatalogDataError(
            "permanent_items.json: missing contract action(s): " + ", ".join(missing)
        )
    return tuple(items), tuple(actions)


def load_builder_data(data_dir: str | Path | None = None) -> BuilderData:
    """Load and validate every static source merged into the catalog."""
    base = Path(data_dir) if data_dir is not None else DATA_DIR
    optional = _validate_optional_categories(_load_json(base / "optional_categories.json"))
    masteries = _validate_masteries(_load_json(base / "category_masteries.json"))
    grants = _validate_prodigy_grants(_load_json(base / "prodigy_grants.json"))
    items, actions = _validate_permanent(_load_json(base / "permanent_items.json"))
    return BuilderData(
        optional_categories=optional,
        category_masteries=masteries,
        prodigy_grants=grants,
        permanent_items=items,
        permanent_actions=actions,
    )


def _sort_by(entries: Iterable[dict[str, Any]], key: str) -> list[dict[str, Any]]:
    return sorted(entries, key=lambda entry: entry[key])


def _sorted_unique(values: Iterable[Any]) -> list[Any]:
    return sorted(set(values))


def _source_kinds(values: Iterable[str]) -> list[str]:
    present = set(values)
    return [kind for kind in SOURCE_KIND_ORDER if kind in present]


def _normalise_engine(engine: Any) -> dict[str, Any]:
    mapping = _require_mapping(engine, "engine")
    version = _require_string(mapping.get("version"), "engine.version")
    dlc_hash = _require_string(mapping.get("dlcHash"), "engine.dlcHash")
    dlcs = _string_array(mapping.get("dlcs", []), "engine.dlcs")
    return {"version": version, "dlcs": sorted(dlcs), "dlcHash": dlc_hash}


BIRTH_MAP_FIELDS = (
    "stats",
    "inc_stats",
    "talents",
    "talents_types",
    "unlockable_talents_types",
)


def _normalise_empty_map(value: Any, where: str) -> dict[str, Any]:
    """json4lua encodes empty Lua maps as ``[]``; restore the object shape."""
    if value is None:
        return {}
    if isinstance(value, Mapping):
        return dict(value)
    if isinstance(value, list) and not value:
        return {}
    raise CatalogError(f"{where} must be an object", "catalog_invalid")


def _normalise_birth_choice(choice: dict[str, Any], where: str) -> dict[str, Any]:
    for field in BIRTH_MAP_FIELDS:
        choice[field] = _normalise_empty_map(choice.get(field), f"{where}.{field}")
    choices = _normalise_empty_map(
        choice.get("descriptorChoices"), f"{where}.descriptorChoices"
    )
    for key, value in choices.items():
        choices[key] = _normalise_empty_map(
            value, f"{where}.descriptorChoices[{key!r}]"
        )
    choice["descriptorChoices"] = choices
    if choice.get("power_source") is not None:
        choice["power_source"] = _normalise_empty_map(
            choice["power_source"], f"{where}.power_source"
        )
    return choice


def _normalise_masteries(values: Any) -> list[float]:
    if values is None:
        return [1.0]
    if not isinstance(values, Sequence) or isinstance(values, (str, bytes)):
        raise CatalogError("category.commonMasteries must be an array", "catalog_invalid")
    clean = {1.0}
    for value in values:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise CatalogError("category.commonMasteries values must be numbers", "catalog_invalid")
        clean.add(float(value))
    return sorted(clean)


def merge_catalog(
    engine_catalog: Mapping[str, Any],
    data: BuilderData | None = None,
    *,
    generated_at: str | None = None,
) -> dict[str, Any]:
    """Return the complete, deterministically ordered contract catalog.

    Entries in the static data that point at categories, talents, or prodigies
    absent from the loaded engine are skipped.  This is how a catalog built
    without one DLC stays valid instead of exposing dangling references.
    """
    if not isinstance(engine_catalog, Mapping):
        raise CatalogError("worker catalog result must be an object", "catalog_invalid")
    if data is None:
        data = load_builder_data()

    catalog = copy.deepcopy(dict(engine_catalog))
    catalog["schema"] = SCHEMA
    catalog["engine"] = _normalise_engine(catalog.get("engine"))

    if generated_at is not None:
        if not isinstance(generated_at, str) or not generated_at:
            raise CatalogError("generatedAt must be a non-empty string", "catalog_invalid")
        catalog["generatedAt"] = generated_at
    elif not isinstance(catalog.get("generatedAt"), str):
        raise CatalogError("generatedAt is missing", "catalog_invalid")

    campaigns = []
    for index, value in enumerate(_require_list(catalog.get("campaigns", []), "campaigns")):
        campaign = _require_mapping(value, f"campaigns[{index}]")
        if campaign.get("id") not in CAMPAIGNS:
            raise CatalogError("campaign.id is not a contract Campaign", "catalog_invalid")
        campaigns.append(dict(campaign))
    catalog["campaigns"] = _sort_by(campaigns, "id")

    for group, child_key in (("races", "subraces"), ("classes", "subclasses")):
        entries = []
        for index, value in enumerate(_require_list(catalog.get(group, []), group)):
            entry = dict(_require_mapping(value, f"{group}[{index}]"))
            children = []
            for child_index, child_value in enumerate(entry.get(child_key, [])):
                child = _normalise_birth_choice(
                    dict(
                        _require_mapping(
                            child_value,
                            f"{group}[{index}].{child_key}[{child_index}]",
                        )
                    ),
                    f"{group}[{index}].{child_key}[{child_index}]",
                )
                children.append(child)
            entry[child_key] = _sort_by(children, "name")
            entries.append(entry)
        catalog[group] = _sort_by(entries, "name")

    categories = []
    category_by_id: dict[str, dict[str, Any]] = {}
    for index, value in enumerate(_require_list(catalog.get("categories", []), "categories")):
        category = dict(_require_mapping(value, f"categories[{index}]"))
        category_id = _require_string(category.get("id"), f"categories[{index}].id")
        if category_id in category_by_id:
            raise CatalogError(f"duplicate category id {category_id!r}", "catalog_invalid")
        category["commonMasteries"] = _normalise_masteries(category.get("commonMasteries"))
        category["sourceKinds"] = _source_kinds(list(category.get("sourceKinds", [])))
        category_by_id[category_id] = category
        categories.append(category)

    talents = []
    talent_ids = set()
    for index, value in enumerate(_require_list(catalog.get("talents", []), "talents")):
        talent = dict(_require_mapping(value, f"talents[{index}]"))
        talent_id = _require_string(talent.get("id"), f"talents[{index}].id")
        talent_ids.add(talent_id)
        talents.append(talent)
    catalog["talents"] = _sort_by(talents, "id")

    optional_categories = []
    for entry in data.optional_categories:
        category_id = entry["id"]
        category = category_by_id.get(category_id)
        if category is None:
            continue
        category["sourceKinds"] = _source_kinds([*category["sourceKinds"], entry["source"]])
        item = {
            "id": category_id,
            "name": entry["name"],
            "source": entry["source"],
            "campaigns": list(entry["campaigns"]),
            "description": entry["description"],
        }
        if entry.get("eligibility") is not None:
            item["eligibility"] = entry["eligibility"]
        optional_categories.append(item)

    for category_id, category in category_by_id.items():
        masteries = set(category["commonMasteries"])
        masteries.update(data.category_masteries.get(category_id, ()))
        masteries.add(1.0)
        category["commonMasteries"] = sorted(masteries)

    # Preserve the worker's talent-type order; it mirrors
    # `ActorTalents.talents_types_def`, the order used in-game.
    catalog["categories"] = categories
    catalog["optionalCategories"] = _sort_by(optional_categories, "id")

    prodigies = []
    prodigy_by_id = {}
    for index, value in enumerate(_require_list(catalog.get("prodigies", []), "prodigies")):
        prodigy = dict(_require_mapping(value, f"prodigies[{index}]"))
        prodigy_id = _require_string(prodigy.get("id"), f"prodigies[{index}].id")
        prodigy_by_id[prodigy_id] = prodigy
        prodigies.append(prodigy)

    for prodigy_id, grant in data.prodigy_grants.items():
        prodigy = prodigy_by_id.get(prodigy_id)
        if prodigy is None:
            continue
        granted_talents = _sorted_unique(
            talent_id for talent_id in grant.get("grantedTalents", ()) if talent_id in talent_ids
        )
        granted_categories = _sorted_unique(
            category_id
            for category_id in grant.get("grantedCategories", ())
            if category_id in category_by_id
        )
        if granted_talents:
            prodigy["grantedTalents"] = granted_talents
        else:
            prodigy.pop("grantedTalents", None)
        if granted_categories:
            prodigy["grantedCategories"] = granted_categories
        else:
            prodigy.pop("grantedCategories", None)

    catalog["prodigies"] = _sort_by(prodigies, "id")
    catalog["permanentItems"] = _sort_by([dict(item) for item in data.permanent_items], "id")
    catalog["permanentActions"] = _sort_by([dict(item) for item in data.permanent_actions], "id")
    return catalog


def _utcnow() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _etag_matches(header: str | None, etag: str) -> bool:
    if not header:
        return False
    for raw in header.split(","):
        candidate = raw.strip()
        if candidate == "*":
            return True
        if candidate.startswith("W/"):
            candidate = candidate[2:].strip()
        if candidate == etag:
            return True
    return False


class CatalogService:
    """Cache one canonical catalog body per engine identity.

    ``worker_request`` is the existing ``LuaWorker.request`` callable.  It must
    return the standard worker envelope (``{"ok": True, "result": {...}}``).
    """

    def __init__(
        self,
        worker_request: Callable[[dict[str, Any]], Mapping[str, Any]],
        *,
        data_dir: str | Path | None = None,
        clock: Callable[[], str] | None = None,
    ) -> None:
        self._worker_request = worker_request
        self._data = load_builder_data(data_dir)
        self._clock = clock or _utcnow
        self._cache: dict[str, CatalogResult] = {}

    def invalidate(self) -> None:
        self._cache.clear()

    def get(self, *, if_none_match: str | None = None) -> CatalogResult:
        """Return a 200 catalog response or a 304 when the ETag matches."""
        envelope = self._worker_request({"op": "builder_catalog"})
        if not isinstance(envelope, Mapping):
            raise CatalogError("worker returned a non-object response", "catalog_invalid")
        if not envelope.get("ok"):
            raise CatalogError(
                str(envelope.get("error", "worker error")),
                str(envelope.get("code", "worker_error")),
            )
        raw = envelope.get("result")
        if not isinstance(raw, Mapping):
            raise CatalogError("worker returned no catalog", "catalog_invalid")

        identity = _normalise_engine(raw.get("engine"))
        key = engine_key(identity)
        cached = self._cache.get(key)
        if cached is None:
            merged = merge_catalog(raw, self._data, generated_at=self._clock())
            body = canonical_json(merged)
            etag = etag_for(body)
            cached = CatalogResult(
                status=200,
                body=body,
                etag=etag,
                generated_at=merged["generatedAt"],
                headers=response_headers(body, etag),
            )
            self._cache[key] = cached

        if _etag_matches(if_none_match, cached.etag):
            return CatalogResult(
                status=304,
                body=b"",
                etag=cached.etag,
                generated_at=cached.generated_at,
                headers=response_headers(b"", cached.etag, status=304),
            )
        return cached


__all__ = [
    "BuilderData",
    "CACHE_CONTROL",
    "CatalogDataError",
    "CatalogError",
    "CatalogResult",
    "CatalogService",
    "canonical_json",
    "engine_key",
    "etag_for",
    "load_builder_data",
    "merge_catalog",
    "response_headers",
]
