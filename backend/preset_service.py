"""HTTP-ready preset bundle service.

`backend/builder_presets.py` owns the document shapes and URL layout; this
module owns the runtime side that the app shell needs: build an index from the
live catalog, render one category with the worker on demand, and cache both
behind immutable ETags.

Routing is still the integration owner's job. `PresetService.get` accepts the
request path below `/builder/presets/` and returns a `PresetResult` whose
headers can be written by the HTTP handler.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Mapping

import builder_presets
from builder_catalog import canonical_json, etag_for

CACHE_CONTROL = "public, max-age=31536000, immutable"
SNAPSHOT_PATH = Path(__file__).with_name("fixtures") / "snapshot-late.json"
PRESET_LEVELS = {"early": 10, "mid": 25, "late": 50}
PRESET_STATS = {"early": 10, "mid": 50, "late": 100}
PRESET_TALENT_LEVEL = 5


class PresetError(RuntimeError):
    """Base error with an HTTP status and contract error code."""

    def __init__(self, message: str, status: int = 404, code: str = "not_found") -> None:
        super().__init__(message)
        self.status = status
        self.code = code


class PresetNotFound(PresetError):
    pass


class PresetRenderError(PresetError):
    def __init__(self, message: str) -> None:
        super().__init__(message, 503, "preset_render_error")


@dataclass(frozen=True)
class PresetResult:
    status: int
    body: bytes
    etag: str
    headers: Mapping[str, str]


def _response_headers(body: bytes, etag: str, status: int = 200) -> dict[str, str]:
    return {
        "Content-Type": "application/json; charset=utf-8",
        "Content-Length": str(len(body)),
        "Cache-Control": CACHE_CONTROL,
        "ETag": etag,
        "Access-Control-Allow-Origin": "*",
        "X-Content-Type-Options": "nosniff",
        "Access-Control-Allow-Methods": "GET, OPTIONS" if status != 304 else "GET, OPTIONS",
    }


def _etag_matches(header: str | None, etag: str) -> bool:
    if not header:
        return False
    return etag in {part.strip() for part in header.split(",")}


class PresetService:
    """Build and cache preset indexes and category bundles."""

    def __init__(
        self,
        worker_request: Callable[[dict[str, Any]], Mapping[str, Any]],
        catalog_body: Callable[[], bytes],
        *,
        snapshot_path: str | Path | None = None,
    ) -> None:
        self._worker_request = worker_request
        self._catalog_body = catalog_body
        self._snapshot_path = Path(snapshot_path) if snapshot_path else SNAPSHOT_PATH
        self._catalog: Mapping[str, Any] | None = None
        self._snapshot: Mapping[str, Any] | None = None
        self._contexts: dict[str, Mapping[str, Any]] = {}
        self._cache: dict[tuple[str, str | None], PresetResult] = {}

    # -- public API -----------------------------------------------------

    def get(
        self,
        relative_path: str,
        *,
        if_none_match: str | None = None,
    ) -> PresetResult:
        """Serve an index, context, or category path relative to ``/builder/presets/``."""
        parts = [part for part in relative_path.split("/") if part]
        if len(parts) == 2 and parts[1] == "index.json":
            context = parts[0]
            key = (context, None)
            return self._cached(key, lambda: self._index_document(context), if_none_match)
        if len(parts) == 2 and parts[1] == "context.json":
            context = parts[0]
            key = (context, "__context__")
            return self._cached(
                key, lambda: self._context_document(context), if_none_match
            )
        if len(parts) == 3 and parts[1] == "category" and parts[2].endswith(".json"):
            context = parts[0]
            slug = parts[2][: -len(".json")]
            key = (context, slug)
            return self._cached(
                key,
                lambda: self._category_document(context, slug),
                if_none_match,
            )
        raise PresetNotFound("preset path not found")

    # -- documents ------------------------------------------------------

    def _cached(
        self,
        key: tuple[str, str | None],
        build: Callable[[], dict[str, Any]],
        if_none_match: str | None,
    ) -> PresetResult:
        cached = self._cache.get(key)
        if cached is None:
            body = canonical_json(build())
            etag = etag_for(body)
            cached = PresetResult(
                status=200,
                body=body,
                etag=etag,
                headers=_response_headers(body, etag),
            )
            self._cache[key] = cached
        if _etag_matches(if_none_match, cached.etag):
            return PresetResult(
                status=304,
                body=b"",
                etag=cached.etag,
                headers=_response_headers(b"", cached.etag, status=304),
            )
        return cached

    def _index_document(self, context: str) -> dict[str, Any]:
        try:
            preset, adept = builder_presets.parse_context(context)
        except ValueError as exc:
            raise PresetNotFound(str(exc)) from None
        catalog = self._catalog_document()
        categories = [
            category
            for category in catalog.get("categories", ())
            if isinstance(category, Mapping) and "/" in str(category.get("id", ""))
        ]
        return builder_presets.make_index(
            engine=catalog["engine"],
            preset=preset,
            adept=adept,
            categories=categories,
            context=self._preset_context(preset),
        )

    def _context_document(self, context: str) -> dict[str, Any]:
        try:
            preset, adept = builder_presets.parse_context(context)
        except ValueError as exc:
            raise PresetNotFound(str(exc)) from None
        catalog = self._catalog_document()
        return {
            "schema": builder_presets.SCHEMA,
            "engine": catalog["engine"],
            "preset": preset,
            "adept": adept,
            "context": dict(self._preset_context(preset)),
        }

    def _category_document(self, context: str, slug: str) -> dict[str, Any]:
        try:
            preset, adept = builder_presets.parse_context(context)
        except ValueError as exc:
            raise PresetNotFound(str(exc)) from None
        catalog = self._catalog_document()
        categories = [
            category
            for category in catalog.get("categories", ())
            if isinstance(category, Mapping) and "/" in str(category.get("id", ""))
        ]
        slugs = builder_presets.ensure_unique_slugs(
            str(category["id"]) for category in categories
        )
        category = next(
            (item for item in categories if slugs[str(item["id"])] == slug),
            None,
        )
        if category is None:
            raise PresetNotFound(f"unknown preset category slug {slug!r}")

        talent_ids = [str(talent_id) for talent_id in category.get("talentIds", ())]
        # Exactly one row per talent id, in catalog order.
        unique_ids = list(dict.fromkeys(talent_ids))
        common = category.get("commonMasteries") or [1.0]
        masteries = sorted({float(value) for value in common})
        context_block = self._preset_context(preset)
        rendered_by_mastery = {
            mastery: self._describe_mastery(
                unique_ids,
                mastery,
                context_block,
                adept,
            )
            for mastery in masteries
        }

        catalog_talents = {
            str(talent["id"]): talent
            for talent in catalog.get("talents", ())
            if isinstance(talent, Mapping)
        }
        highest = masteries[-1]
        rendered = []
        for talent_id in unique_ids:
            variants = [
                self._mastery_variant(
                    rendered_by_mastery[mastery].get(talent_id),
                    mastery,
                    adept,
                )
                for mastery in masteries
            ]
            top = variants[-1]
            reference = rendered_by_mastery[highest].get(talent_id)
            talent = reference.get("talent") if isinstance(reference, Mapping) else None
            catalog_talent = catalog_talents.get(talent_id, {})
            if isinstance(talent, Mapping):
                name = str(talent.get("name", talent_id))
                points = int(talent.get("points", catalog_talent.get("points", 5)))
                raw_level = int(talent.get("raw_level", PRESET_TALENT_LEVEL))
            else:
                name = str(catalog_talent.get("name", talent_id))
                points = int(catalog_talent.get("points", 5))
                raw_level = PRESET_TALENT_LEVEL
            row = {
                "id": talent_id,
                "name": name,
                "points": points,
                "mastery": highest,
                "rawLevel": PRESET_TALENT_LEVEL,
                "effectiveLevel": self._effective_level(raw_level, highest, adept),
                "description": top["description"],
            }
            if isinstance(talent, Mapping) and talent.get("image"):
                row["image"] = str(talent["image"])
            if top.get("warnings"):
                row["warnings"] = list(top["warnings"])
            if len(variants) > 1:
                row["masteryVariants"] = variants
            rendered.append(row)

        return builder_presets.make_category(
            engine=catalog["engine"],
            preset=preset,
            adept=adept,
            category=category,
            talents=rendered,
        )

    def _describe_mastery(
        self,
        talent_ids: list[str],
        mastery: float,
        context_block: Mapping[str, Any],
        adept: bool,
    ) -> dict[str, Mapping[str, Any]]:
        """Render one ``describe_many`` request for a single mastery value."""
        request = {
            "op": "describe_many",
            "player": context_block.get("player") or {},
            "derived": context_block.get("derived") or {},
            "adept": adept,
            "talents": [
                {
                    "id": talent_id,
                    "mastery": mastery,
                    "raw_level": PRESET_TALENT_LEVEL,
                }
                for talent_id in talent_ids
            ],
        }
        envelope = self._worker_request(request)
        if not isinstance(envelope, Mapping) or not envelope.get("ok"):
            error = (
                envelope.get("error", "worker error")
                if isinstance(envelope, Mapping)
                else "worker returned a non-object response"
            )
            raise PresetRenderError(str(error))
        results: dict[str, Mapping[str, Any]] = {}
        for item in envelope.get("results", ()):
            if not isinstance(item, Mapping):
                continue
            talent_id = str(item.get("id", ""))
            results.setdefault(talent_id, item)
        return results

    @staticmethod
    def _effective_level(raw_level: int, mastery: float, adept: bool) -> float:
        # The renderer adds 1.5 * mastery when effective_level is omitted and
        # the context is Adept; non-Adept contexts are plain raw * mastery.
        bonus = 1.5 if adept else 0.0
        return round((raw_level + bonus) * mastery, 6)

    def _mastery_variant(
        self,
        item: Mapping[str, Any] | None,
        mastery: float,
        adept: bool,
    ) -> dict[str, Any]:
        talent = item.get("talent") if isinstance(item, Mapping) else None
        if not isinstance(item, Mapping) or not item.get("ok") or not isinstance(
            talent, Mapping
        ):
            error = (
                item.get("error", "renderer returned no result")
                if isinstance(item, Mapping)
                else "renderer returned no result"
            )
            return {
                "mastery": mastery,
                "effectiveLevel": self._effective_level(
                    PRESET_TALENT_LEVEL, mastery, adept
                ),
                "description": "",
                "warnings": [str(error)],
            }
        variant_mastery = float(talent.get("mastery", mastery))
        raw_level = int(talent.get("raw_level", PRESET_TALENT_LEVEL))
        variant = {
            "mastery": variant_mastery,
            "effectiveLevel": self._effective_level(raw_level, variant_mastery, adept),
            "description": str(talent.get("description", "")),
        }
        if talent.get("warnings"):
            variant["warnings"] = [str(value) for value in talent["warnings"]]
        return variant

    # -- source documents ----------------------------------------------

    def _catalog_document(self) -> Mapping[str, Any]:
        if self._catalog is None:
            try:
                document = json.loads(self._catalog_body().decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise PresetRenderError(f"catalog is not valid JSON: {exc}") from None
            if not isinstance(document, Mapping) or not isinstance(
                document.get("engine"), Mapping
            ):
                raise PresetRenderError("catalog is missing its engine identity")
            self._catalog = document
        return self._catalog

    def _preset_context(self, preset: str) -> Mapping[str, Any]:
        """Build one level/stat context per preset and cache it.

        Preset browsing must not create a character in the client. Internally a
        synthetic document is replayed once so descriptions use derived powers
        that match the preset's level and stats instead of sharing the late
        fixture.
        """
        cached = self._contexts.get(preset)
        if cached is not None:
            return cached

        level = PRESET_LEVELS[preset]
        stat = PRESET_STATS[preset]
        document = {
            "schema": 1,
            "id": f"00000000-0000-4000-8000-0000000000{level:02d}",
            "name": f"{preset.title()} preset",
            "origin": "preset",
            "identity": {
                "race": "Human",
                "subrace": "Cornac",
                "class": "Adventurer",
                "subclass": "Adventurer",
                "sex": "Female",
            },
            "campaign": {
                "world": "Maj'Eyal",
                "difficulty": "Insane",
                "permadeath": "Roguelike",
            },
            "level": level,
            "base": {
                "stats": {
                    "str": stat,
                    "dex": stat,
                    "mag": stat,
                    "wil": stat,
                    "cun": stat,
                    "con": stat,
                },
                "inc_stats": {},
                "talents": {},
                "talents_types": {},
                "permanent_items": [],
            },
            "ops": [],
            "overrides": {"derived": {}, "effective_levels": {}, "mastery": {}},
            "pools": {"mode": "computed", "manual": {}},
            "toggles": {
                "adept": False,
                "adept_passive_fix": True,
                "antimagic": False,
                "antimagic_adept": False,
                "christmas": False,
                "writhing_ring": False,
                "heart": "none",
                "elixir_focus": False,
                "elixir_foundations": False,
                "elixir_brawn": False,
                "elixir_stoneskin": False,
            },
        }
        envelope = self._worker_request(
            {"op": "builder_snapshot", "character": document}
        )
        if not isinstance(envelope, Mapping) or not envelope.get("ok"):
            # Keep preset browsing usable if the snapshot op is unavailable;
            # the checked-in late context is the next-best deterministic seed.
            return self._snapshot_context()
        result = envelope.get("result")
        context = result.get("context") if isinstance(result, Mapping) else None
        if not isinstance(context, Mapping):
            return self._snapshot_context()
        self._contexts[preset] = context
        return context

    def _snapshot_context(self) -> Mapping[str, Any]:
        snapshot = self._snapshot_document()
        return snapshot.get("context") or {}

    def _snapshot_document(self) -> Mapping[str, Any]:
        if self._snapshot is None:
            try:
                document = json.loads(self._snapshot_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                raise PresetRenderError(f"preset snapshot is unavailable: {exc}") from None
            if not isinstance(document, Mapping) or not isinstance(
                document.get("context"), Mapping
            ):
                raise PresetRenderError("preset snapshot has no character context")
            self._snapshot = document
        return self._snapshot

    def invalidate(self) -> None:
        self._catalog = None
        self._snapshot = None
        self._contexts.clear()
        self._cache.clear()


__all__ = [
    "CACHE_CONTROL",
    "PRESET_LEVELS",
    "PRESET_STATS",
    "PRESET_TALENT_LEVEL",
    "PresetError",
    "PresetNotFound",
    "PresetRenderError",
    "PresetResult",
    "PresetService",
]
