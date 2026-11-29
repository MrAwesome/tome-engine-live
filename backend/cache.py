"""Thread-safe shared caches and contract cache-key builders.

The Lua worker's in-process cache becomes N separate caches as soon as a
worker pool exists.  This module is the canonical Python-side cache: one LRU
shared by every HTTP thread, keyed with the fields in
``docs/builder-contract.md`` section "Cache keys".

Key helpers:

* :func:`catalog_key` -- ``version + dlcHash``.
* :func:`preset_key` -- ``version + dlcHash + preset + adept + categoryId``.
* :func:`snapshot_key` -- SHA-256 of the canonical ``CharacterDoc``.
* :func:`talent_key` -- SHA-256 of ``version + dlcHash + contextKey +
  talentId + mastery + rawLevel + effectiveLevel + showPoints + adept +
  rendererOptions``.

Values are not copied.  Callers that hand mutable values to consumers (for
example ``SnapshotService``) keep their existing ``deepcopy`` behavior.
"""

from __future__ import annotations

import hashlib
import json
import threading
from collections import OrderedDict
from typing import Any, Callable, Hashable, Mapping


_MISSING = object()


def canonical_json(value: Any) -> str:
    """Return deterministic JSON suitable for hashing and cache keys."""

    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


def _canonical_number(value: Any) -> Any:
    """Normalise integral floats so ``1`` and ``1.0`` share a cache key."""

    if isinstance(value, bool):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def _require_text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{field} must be a non-empty string")
    return value


def catalog_key(version: str, dlc_hash: str) -> str:
    """Catalog/index key: ``version + dlcHash``."""

    return canonical_json(
        {
            "kind": "catalog",
            "version": _require_text(version, "version"),
            "dlcHash": _require_text(dlc_hash, "dlc_hash"),
        }
    )


def preset_key(
    version: str,
    dlc_hash: str,
    preset: str,
    adept: bool,
    category_id: str | None,
) -> str:
    """Preset-bundle key from the contract."""

    return canonical_json(
        {
            "kind": "preset",
            "version": _require_text(version, "version"),
            "dlcHash": _require_text(dlc_hash, "dlc_hash"),
            "preset": _require_text(preset, "preset"),
            "adept": bool(adept),
            "categoryId": category_id,
        }
    )


def snapshot_key(character_doc: Any) -> str:
    """Snapshot key: SHA-256 of canonical ``CharacterDoc`` JSON."""

    return hashlib.sha256(canonical_json(character_doc).encode("utf-8")).hexdigest()


def talent_key(
    *,
    version: str,
    dlc_hash: str,
    talent_id: str,
    context_key: str | None = None,
    mastery: int | float | None = None,
    raw_level: int | float | None = None,
    effective_level: int | float | None = None,
    show_points: bool = False,
    adept: bool = False,
    renderer_options: Mapping[str, Any] | None = None,
) -> str:
    """Rendered-talent key from the contract.

    ``context_key`` is the Python-computed hash of canonical ``player`` plus
    ``derived`` already produced by ``server._context_key``.  ``renderer_options``
    is canonicalised as a whole, so mapping insertion order does not matter.
    """

    material = {
        "kind": "talent",
        "version": _require_text(version, "version"),
        "dlcHash": _require_text(dlc_hash, "dlc_hash"),
        "contextKey": context_key,
        "talentId": _require_text(talent_id, "talent_id"),
        "mastery": _canonical_number(mastery),
        "rawLevel": _canonical_number(raw_level),
        "effectiveLevel": _canonical_number(effective_level),
        "showPoints": bool(show_points),
        "adept": bool(adept),
        "rendererOptions": renderer_options if renderer_options is not None else {},
    }
    return hashlib.sha256(canonical_json(material).encode("utf-8")).hexdigest()


class LRUCache:
    """A bounded, thread-safe least-recently-used cache.

    ``get`` updates recency.  ``get_or_create`` coalesces concurrent misses for
    the same key so a burst of HTTP threads renders a talent once; if the
    creator raises, one waiter becomes the new creator.
    """

    def __init__(self, max_entries: int = 1024):
        self._max_entries = max(1, int(max_entries))
        self._data: OrderedDict[Hashable, Any] = OrderedDict()
        self._inflight: dict[Hashable, threading.Event] = {}
        self._lock = threading.Lock()
        self._hits = 0
        self._misses = 0
        self._evictions = 0

    @property
    def max_entries(self) -> int:
        return self._max_entries

    def __len__(self) -> int:
        with self._lock:
            return len(self._data)

    def contains(self, key: Hashable) -> bool:
        with self._lock:
            return key in self._data

    def get(self, key: Hashable, default: Any = None) -> Any:
        with self._lock:
            try:
                value = self._data.pop(key)
            except KeyError:
                self._misses += 1
                return default
            self._data[key] = value
            self._hits += 1
            return value

    def put(self, key: Hashable, value: Any) -> None:
        with self._lock:
            if key in self._data:
                del self._data[key]
            self._data[key] = value
            while len(self._data) > self._max_entries:
                self._data.popitem(last=False)
                self._evictions += 1

    def discard(self, key: Hashable) -> bool:
        with self._lock:
            return self._data.pop(key, _MISSING) is not _MISSING

    def clear(self) -> None:
        with self._lock:
            self._data.clear()

    def invalidate(self, predicate: Callable[[Hashable], bool] | None = None) -> int:
        """Drop all entries, or only keys matching ``predicate``."""

        with self._lock:
            if predicate is None:
                removed = len(self._data)
                self._data.clear()
                return removed
            doomed = [key for key in self._data if predicate(key)]
            for key in doomed:
                del self._data[key]
            return len(doomed)

    def get_or_create(
        self, key: Hashable, factory: Callable[[], Any]
    ) -> Any:
        """Return a cached value, or call ``factory`` once across threads."""

        while True:
            cached = self.get(key, _MISSING)
            if cached is not _MISSING:
                return cached

            creator = False
            with self._lock:
                cached = self._data.get(key, _MISSING)
                if cached is not _MISSING:
                    # Another thread completed between our get() and this lock.
                    self._data.move_to_end(key)
                    self._hits += 1
                    return cached

                event = self._inflight.get(key)
                if event is None:
                    event = threading.Event()
                    self._inflight[key] = event
                    creator = True

            if not creator:
                event.wait()
                continue

            try:
                value = factory()
            except BaseException:
                with self._lock:
                    self._inflight.pop(key, None)
                event.set()
                raise

            self.put(key, value)
            with self._lock:
                self._inflight.pop(key, None)
            event.set()
            return value

    def stats(self) -> dict[str, Any]:
        with self._lock:
            lookups = self._hits + self._misses
            return {
                "entries": len(self._data),
                "max_entries": self._max_entries,
                "hits": self._hits,
                "misses": self._misses,
                "hit_rate": round(self._hits / lookups, 4) if lookups else 0.0,
                "evictions": self._evictions,
                "inflight": len(self._inflight),
            }


class DescriptionCache:
    """Shared description-response cache used by the pool's HTTP adapters."""

    def __init__(self, max_entries: int = 1024):
        self.lru = LRUCache(max_entries=max_entries)

    def get(self, key: Hashable, default: Any = None) -> Any:
        return self.lru.get(key, default)

    def put(self, key: Hashable, value: Any) -> None:
        self.lru.put(key, value)

    def get_or_render(self, key: Hashable, render: Callable[[], Any]) -> Any:
        return self.lru.get_or_create(key, render)

    def invalidate(self, predicate: Callable[[Hashable], bool] | None = None) -> int:
        return self.lru.invalidate(predicate)

    def clear(self) -> None:
        self.lru.clear()

    def stats(self) -> dict[str, Any]:
        return self.lru.stats()

    @property
    def max_entries(self) -> int:
        return self.lru.max_entries

    def __len__(self) -> int:
        return len(self.lru)


__all__ = [
    "DescriptionCache",
    "LRUCache",
    "catalog_key",
    "canonical_json",
    "preset_key",
    "snapshot_key",
    "talent_key",
]
