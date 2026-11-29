"""Random character generation for the builder.

The HTTP layer is intentionally thin: this module exposes the pure
``random_character()`` function plus ``handle_random_character()``, which maps
validation errors onto the builder error envelope (``{"error", "code"}``) and a
400 status.

Names come from ``backend/data/name_pools.json``.  Those pools were generated
offline from the ToME name grammars; ``NameGenerator2`` is not called at request
time (the tip worker stubs ``fs.open``).
"""

from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any, Mapping
from urllib.parse import parse_qs

DEFAULT_CAMPAIGN = "Maj'Eyal"
DEFAULT_DIFFICULTY = "Normal"
DEFAULT_PERMADEATH = "Adventure"

# Adventurer is the "pick anything" class and Wanderer is its random-subclass
# counterpart.  "None" is the internal class used by the Runic Golem
# descriptor, and the tutorial class is not an ordinary run choice.
EXCLUDED_CLASSES = frozenset({"Adventurer", "None", "Tutorial Adventurer"})
EXCLUDED_SUBCLASSES = frozenset({"Wanderer"})

SEXES = ("Male", "Female")

CATALOG_PATH = Path(__file__).resolve().parent / "fixtures" / "catalog.json"
NAME_POOLS_PATH = Path(__file__).resolve().parent / "data" / "name_pools.json"


class RandomCharacterError(ValueError):
    """A validation error that can be returned as a builder error response."""

    status = 400

    def __init__(self, message: str, code: str = "invalid_request") -> None:
        super().__init__(message)
        self.code = code

    def as_response(self) -> dict[str, str]:
        return {"error": str(self), "code": self.code}


def canonical_json(value: Any) -> str:
    """Canonical JSON form used by the checked-in fixture."""

    return json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def load_catalog(path: Path | str | None = None) -> dict[str, Any]:
    with Path(path or CATALOG_PATH).open(encoding="utf-8") as handle:
        return json.load(handle)


def load_name_pools(path: Path | str | None = None) -> dict[str, Any]:
    with Path(path or NAME_POOLS_PATH).open(encoding="utf-8") as handle:
        return json.load(handle)


def _descriptor_allows(choices: Mapping[str, str] | None, value: str) -> bool:
    """Apply a ToME descriptor choice table to one value.

    Descriptor choice tables map a value to ``allow``/``disallow`` and use
    ``__ALL__`` as the fallback.  A missing table means everything is allowed.
    """

    if not choices:
        return True
    fallback = choices.get("__ALL__", "allow")
    return choices.get(value, fallback) == "allow"


def _campaign_allows(campaign: Mapping[str, Any], kind: str, value: str) -> bool:
    # The catalog may grow campaign-level descriptor choices later; supporting
    # them here keeps generation correct as soon as they are exported.
    return _descriptor_allows(campaign.get("descriptorChoices", {}).get(kind), value)


def _resolve_campaign(
    catalog: Mapping[str, Any], campaign_id: str | None
) -> Mapping[str, Any]:
    campaigns = list(catalog.get("campaigns") or [])
    if not campaigns:
        raise RandomCharacterError("catalog has no campaigns", "catalog_invalid")

    if not campaign_id:
        for campaign in campaigns:
            if campaign.get("isDefault"):
                return campaign
        for campaign in campaigns:
            if campaign.get("id") == DEFAULT_CAMPAIGN:
                return campaign
        return campaigns[0]

    for campaign in campaigns:
        if campaign.get("id") == campaign_id:
            return campaign
    raise RandomCharacterError(
        f"unknown campaign: {campaign_id}", "unknown_campaign"
    )


def _default_choice(values: list[str], preferred: str) -> str:
    if preferred in values:
        return preferred
    for value in values:
        if value != "Tutorial":
            return value
    return values[0] if values else preferred


def _allowed_sexes(
    campaign: Mapping[str, Any], subrace: Mapping[str, Any]
) -> list[str]:
    choices = subrace.get("descriptorChoices") or {}
    return [
        sex
        for sex in SEXES
        if _campaign_allows(campaign, "sex", sex)
        and _descriptor_allows(choices.get("sex"), sex)
    ]


def _valid_combinations(catalog: Mapping[str, Any], campaign: Mapping[str, Any]) -> list[dict[str, str]]:
    combinations: list[dict[str, str]] = []
    races = sorted(catalog.get("races") or [], key=lambda race: race.get("name", ""))
    classes = sorted(
        catalog.get("classes") or [], key=lambda class_: class_.get("name", "")
    )

    for race in races:
        race_name = race.get("name")
        race_choices = race.get("descriptorChoices") or {}
        if not race_name or not _campaign_allows(campaign, "race", race_name):
            continue
        if not _descriptor_allows(race_choices.get("race"), race_name):
            continue

        for subrace in sorted(
            race.get("subraces") or [], key=lambda item: item.get("name", "")
        ):
            subrace_name = subrace.get("name")
            if not subrace_name:
                continue
            if not _campaign_allows(campaign, "subrace", subrace_name):
                continue
            choices = subrace.get("descriptorChoices") or {}
            if not _descriptor_allows(choices.get("subrace"), subrace_name):
                continue
            sexes = _allowed_sexes(campaign, subrace)
            if not sexes:
                continue

            for class_ in classes:
                class_name = class_.get("name")
                if not class_name or class_name in EXCLUDED_CLASSES:
                    continue
                if not _campaign_allows(campaign, "class", class_name):
                    continue
                if not _descriptor_allows(choices.get("class"), class_name):
                    continue
                class_choices = class_.get("descriptorChoices") or {}
                if not _descriptor_allows(class_choices.get("class"), class_name):
                    continue

                for subclass in sorted(
                    class_.get("subclasses") or [],
                    key=lambda item: item.get("name", ""),
                ):
                    subclass_name = subclass.get("name")
                    if not subclass_name or subclass_name in EXCLUDED_SUBCLASSES:
                        continue
                    if not _campaign_allows(campaign, "subclass", subclass_name):
                        continue
                    if not _descriptor_allows(choices.get("subclass"), subclass_name):
                        continue
                    subclass_choices = subclass.get("descriptorChoices") or {}
                    if not _descriptor_allows(
                        subclass_choices.get("subclass"), subclass_name
                    ):
                        continue

                    for sex in sexes:
                        combinations.append(
                            {
                                "race": race_name,
                                "subrace": subrace_name,
                                "class": class_name,
                                "subclass": subclass_name,
                                "sex": sex,
                            }
                        )

    return combinations


def _pick(rng: random.Random, values: list[Any]) -> Any:
    if not values:
        raise RandomCharacterError("nothing to choose from", "catalog_invalid")
    return values[rng.randrange(len(values))]


def _name_for(
    name_pools: Mapping[str, Any], subrace: str, sex: str, rng: random.Random
) -> str:
    pools = name_pools.get("pools") or {}
    pool_key = (name_pools.get("subracePools") or {}).get(subrace, "default")
    pool = pools.get(pool_key)
    if not isinstance(pool, Mapping):
        pool = name_pools.get("default") or {}
    names = [name for name in pool.get(sex) or [] if isinstance(name, str) and name.strip()]
    if not names:
        fallback = name_pools.get("default") or {}
        names = [
            name
            for name in fallback.get(sex) or []
            if isinstance(name, str) and name.strip()
        ]
    if not names:
        raise RandomCharacterError(
            f"name pool for {subrace}/{sex} is empty", "name_pool_invalid"
        )
    return _pick(rng, names)


def random_character(
    campaign: str | None = None,
    *,
    rng: random.Random | None = None,
    catalog: Mapping[str, Any] | None = None,
    name_pools: Mapping[str, Any] | None = None,
) -> dict[str, str]:
    """Return a random valid character descriptor.

    ``rng`` may be any object exposing ``randrange(n)``; pass
    ``random.Random(seed)`` for deterministic output.  ``campaign`` defaults to
    the catalog's default campaign.  An unknown campaign raises
    :class:`RandomCharacterError` (status 400).
    """

    if rng is None:
        rng = random.SystemRandom()

    catalog_data = catalog if catalog is not None else load_catalog()
    pools = name_pools if name_pools is not None else load_name_pools()
    campaign_data = _resolve_campaign(catalog_data, campaign)
    campaign_id = str(campaign_data.get("id"))
    if not campaign_id:
        raise RandomCharacterError("default campaign has no id", "catalog_invalid")

    combinations = _valid_combinations(catalog_data, campaign_data)
    if not combinations:
        raise RandomCharacterError(
            f"campaign {campaign_id} has no valid race/class combinations",
            "catalog_invalid",
        )

    combo = _pick(rng, combinations)
    difficulties = list(campaign_data.get("difficulties") or [DEFAULT_DIFFICULTY])
    permadeaths = list(campaign_data.get("permadeaths") or [DEFAULT_PERMADEATH])

    return {
        **combo,
        "name": _name_for(pools, combo["subrace"], combo["sex"], rng),
        "campaign": campaign_id,
        "difficulty": _default_choice(difficulties, DEFAULT_DIFFICULTY),
        "permadeath": _default_choice(permadeaths, DEFAULT_PERMADEATH),
    }


def _campaign_parameter(params: Any) -> str | None:
    if params is None:
        return None
    if isinstance(params, str):
        values = parse_qs(params, keep_blank_values=True).get("campaign")
        return values[0] if values else None
    if isinstance(params, Mapping):
        value = params.get("campaign")
        if isinstance(value, (list, tuple)):
            value = value[0] if value else None
        return str(value) if value is not None else None
    raise RandomCharacterError("unsupported query parameter shape", "invalid_request")


def handle_random_character(
    params: Any = None,
    *,
    rng: random.Random | None = None,
    catalog: Mapping[str, Any] | None = None,
    name_pools: Mapping[str, Any] | None = None,
) -> tuple[int, dict[str, Any]]:
    """Return ``(status, body)`` for ``GET /builder/random-character``.

    Integration owner: wire this to the route without editing this module.
    ``params`` may be a query string or a mapping; only ``campaign`` is read.
    """

    try:
        campaign = _campaign_parameter(params)
        return 200, random_character(
            campaign,
            rng=rng,
            catalog=catalog,
            name_pools=name_pools,
        )
    except RandomCharacterError as error:
        return error.status, error.as_response()


def build_fixture(seed: int = 0) -> dict[str, str]:
    """Build the deterministic fixture payload used by tests and the docs."""

    return random_character(rng=random.Random(seed))


if __name__ == "__main__":  # pragma: no cover - convenience for humans
    print(canonical_json(build_fixture()), end="")
