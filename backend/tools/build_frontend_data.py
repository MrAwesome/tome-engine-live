#!/usr/bin/env python3
"""Generate the static builder data described by ``docs/builder-contract.md``.

The generator reuses the live catalog and preset services so the committed
static files stay byte-for-byte compatible with ``/builder/catalog`` and
``/builder/presets/*``.  It needs a ToME tree (and LuaJIT) only when generating
or checking data; ``--verify`` is pure Python.

Typical use::

    $ TOME_ROOT=~/t-engine4 python3 backend/tools/build_frontend_data.py \
        --out-dir frontend/public/builder-data --contexts late,late-adept
    $ python3 backend/tools/build_frontend_data.py --verify

Layout (relative to ``--out-dir``)::

    manifest.json
    catalog.json
    presets/<context>/index.json
    presets/<context>/category/<slug>.json

Determinism rules:

* Every file uses canonical JSON (sorted keys, two-space indent, UTF-8, one
  trailing newline).
* ``catalog.json`` always uses the fixed ``1970-01-01T00:00:00Z``; static data
  must not depend on wall-clock time or per-run environment values.
* ``manifest.dataVersion`` is SHA-256 over ``<relative path>\\0<file sha256>\\n``
  for every catalog/preset file sorted by relative path.  ``manifest.json`` is
  not hashed.  The same definition is used by ``--verify``.

Description canonicalization
----------------------------

A few engine descriptions iterate Lua hash tables, so their line order differs
between Lua processes even though the content is identical.  Static data must be
byte-identical across runs, so ``canonicalize_description`` sorts *only*
list-shaped passages whose order is display-only:

* effect-duration lines (``... effect durations -N turns``),
* consecutive ``* `` bullet lists (for example the tinker lists),
* consecutive ``Name:`` or ``Name (Subtitle)`` / description item pairs (for
  example Rogue's Tools and Master Artificer),
* the independent ``All ... criticals ...`` lines rendered from
  ``eye_of_the_tiger_data`` (Eye of the Tiger),
* the comma-separated values after ``Allowed spells:`` and ``Uses Stats:``.

Free prose, stat blocks, and any sequence whose order carries gameplay meaning
are never reordered.  The pass is idempotent and runs over the top-level
description plus every ``masteryVariants`` description before encoding.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
TOOLS_DIR = Path(__file__).resolve().parent
for _path in (BACKEND_DIR, TOOLS_DIR):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import builder_presets  # noqa: E402  (path setup has to happen first)
import data_version as data_version_guard  # noqa: E402
import validate_fixtures  # noqa: E402

DEFAULT_OUT_DIR = REPO_ROOT / "frontend" / "public" / "builder-data"
DEFAULT_CONTEXTS = "late,late-adept"
FIXED_GENERATED_AT = "1970-01-01T00:00:00Z"
MANIFEST_NAME = "manifest.json"
CATALOG_NAME = "catalog.json"


# ---------------------------------------------------------------------------
# Deterministic encoding and manifest helpers
# ---------------------------------------------------------------------------


def canonical_json(value: Any) -> bytes:
    return builder_presets.canonical_json(value)


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def data_version(files: Mapping[str, bytes]) -> str:
    """Return the deterministic SHA-256 identity for a generated dataset."""
    digest = hashlib.sha256()
    for relpath in sorted(files):
        if relpath == MANIFEST_NAME:
            continue
        digest.update(relpath.encode("utf-8"))
        digest.update(b"\0")
        digest.update(sha256_hex(files[relpath]).encode("ascii"))
        digest.update(b"\n")
    return digest.hexdigest()


def file_entry(relpath: str, data: bytes) -> dict[str, Any]:
    return {"path": relpath, "bytes": len(data), "sha256": sha256_hex(data)}


def parse_contexts(raw: str) -> list[str]:
    contexts = [part.strip() for part in str(raw).split(",") if part.strip()]
    if not contexts:
        raise ValueError("at least one preset context is required")
    for context in contexts:
        builder_presets.parse_context(context)
    return list(dict.fromkeys(contexts))


def catalog_categories(catalog: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    """Categories that have a buildable ``<school>/<tree>`` engine id."""
    return [
        category
        for category in catalog.get("categories", ())
        if isinstance(category, Mapping)
        and isinstance(category.get("id"), str)
        and "/" in category["id"]
    ]


# ---------------------------------------------------------------------------
# Description canonicalization
# ---------------------------------------------------------------------------
#
# Several talent descriptions iterate hash tables, so line order varies between
# Lua processes (``docs/character-model.md``).  The engine output is correct,
# but static data must be byte-identical across runs.  These helpers sort only
# the list-shaped passages whose order is display-only; free prose and any
# gameplay-ordered sequence are left untouched.

_LABELED_LISTS = ("Allowed spells", "Uses Stats")
_BULLET_PREFIX = "* "
_EFFECT_DURATION_MARKER = "effect durations -"
# "Hidden Blades (Assassinate)" style item titles; a short title, not a sentence.
_ITEM_TITLE_RE = re.compile(r"^[^.!?]{1,80} \([^()]+\)$")
# The four independent crit rules rendered from ``eye_of_the_tiger_data``.
_CRITICAL_RULE_RE = re.compile(
    r"^All \w+ criticals reduce the remaining cooldown of a random .+ talent by \d+\.\s*$"
)


def _paragraph_text(part: str) -> str:
    text = re.sub(r"<[^>]*>", "", part)
    return text.strip()


def _sort_labeled_list(part: str, label: str) -> str:
    """Sort the comma-separated values of one ``Label: a, b`` paragraph."""
    pattern = re.compile(
        r"^(<p>\s*" + re.escape(label) + r":\s*)(.*?)(\s*)$",
        re.DOTALL,
    )
    match = pattern.match(part)
    if match is None:
        return part
    body = match.group(2)
    if "<" in body:
        return part
    items = [item.strip() for item in body.split(",") if item.strip()]
    if len(items) < 2:
        return part
    return match.group(1) + ", ".join(sorted(items)) + match.group(3)


def _sort_matching_subruns(parts: list[str], predicate) -> None:
    """Sort maximal adjacent subruns of paragraphs that satisfy ``predicate``."""
    index = 0
    while index < len(parts):
        if not predicate(parts[index]):
            index += 1
            continue
        end = index + 1
        while end < len(parts) and predicate(parts[end]):
            end += 1
        if end - index > 1:
            parts[index:end] = sorted(parts[index:end], key=_paragraph_text)
        index = end


def _is_bullet(part: str) -> bool:
    return _paragraph_text(part).startswith(_BULLET_PREFIX)


def _is_effect_duration(part: str) -> bool:
    return _EFFECT_DURATION_MARKER in _paragraph_text(part)


def _is_critical_rule(part: str) -> bool:
    return _CRITICAL_RULE_RE.match(_paragraph_text(part)) is not None


def _is_item_title(part: str) -> bool:
    text = _paragraph_text(part)
    return text.endswith(":") or _ITEM_TITLE_RE.match(text) is not None


def _nonempty_runs(parts: list[str]) -> list[tuple[int, int]]:
    """Return ``(start, end)`` for each maximal run of non-empty paragraphs."""
    runs: list[tuple[int, int]] = []
    index = 0
    while index < len(parts):
        if not _paragraph_text(parts[index]):
            index += 1
            continue
        end = index + 1
        while end < len(parts) and _paragraph_text(parts[end]):
            end += 1
        runs.append((index, end))
        index = end
    return runs


def _sort_item_groups(parts: list[str]) -> None:
    """Sort adjacent ``Name:`` / description pairs separated by blank lines."""
    pairs: dict[int, tuple[int, int]] = {}
    for start, end in _nonempty_runs(parts):
        if end - start == 2 and _is_item_title(parts[start]):
            pairs[start] = (start, end)

    rebuilt: list[str] = []
    index = 0
    while index < len(parts):
        first = pairs.get(index)
        if first is None:
            rebuilt.append(parts[index])
            index += 1
            continue

        sequence = [first]
        last = first
        while True:
            cursor = last[1]
            while cursor < len(parts) and not _paragraph_text(parts[cursor]):
                cursor += 1
            following = pairs.get(cursor)
            if following is None:
                break
            sequence.append(following)
            last = following

        if len(sequence) == 1:
            rebuilt.extend(parts[first[0]:first[1]])
            index = first[1]
            continue

        separators: list[list[str]] = []
        previous_end = sequence[0][1]
        for group in sequence[1:]:
            separators.append(parts[previous_end:group[0]])
            previous_end = group[1]

        ordered = sorted(sequence, key=lambda group: _paragraph_text(parts[group[0]]))
        for position, group in enumerate(ordered):
            rebuilt.extend(parts[group[0]:group[1]])
            if position < len(separators):
                rebuilt.extend(separators[position])
        index = last[1]

    parts[:] = rebuilt


def canonicalize_description(html: str) -> str:
    """Return a deterministic version of one rendered talent description."""
    if not isinstance(html, str) or not html:
        return html
    parts = html.split("</p>")
    for label in _LABELED_LISTS:
        parts = [_sort_labeled_list(part, label) for part in parts]
    _sort_matching_subruns(parts, _is_bullet)
    _sort_matching_subruns(parts, _is_effect_duration)
    # ``eye_of_the_tiger_data`` renders its separator tabs after the final
    # entry, so whichever line ``pairs`` yielded last carried them.  Strip that
    # insignificant trailing whitespace before sorting.
    parts = [part.rstrip() if _is_critical_rule(part) else part for part in parts]
    _sort_matching_subruns(parts, _is_critical_rule)
    _sort_item_groups(parts)
    return "</p>".join(parts)


def canonicalize_category_document(document: Mapping[str, Any]) -> None:
    """Canonicalize top-level and mastery-variant descriptions in place."""
    if not isinstance(document, Mapping):
        return
    talents = document.get("talents")
    if not isinstance(talents, list):
        return
    for talent in talents:
        if not isinstance(talent, dict):
            continue
        description = talent.get("description")
        if isinstance(description, str):
            talent["description"] = canonicalize_description(description)
        variants = talent.get("masteryVariants")
        if isinstance(variants, list):
            for variant in variants:
                if not isinstance(variant, dict):
                    continue
                variant_description = variant.get("description")
                if isinstance(variant_description, str):
                    variant["description"] = canonicalize_description(variant_description)



_DESCRIPTION_ERROR_MARKER = "Error while processing"
_ALLOWED_TALENT_WARNING_PREFIXES = ("unknown talent: ",)


def description_error_problems(files: Mapping[str, bytes]) -> list[str]:
    """Return deterministic failures for swallowed engine render errors.

    ``tome_descriptions.lua`` turns an exception in a talent ``info`` function
    into an ``"Error while processing."`` description and a warning; a failed
    ``describe_many`` row carries an empty description plus a warning.  The
    only intentional preset warning is the raw internal-talent lookup fallback
    (``unknown talent: T_...``); every other warning is a render failure.
    """
    problems: list[str] = []
    for relpath in sorted(files):
        if not relpath.endswith(".json") or "/category/" not in relpath:
            continue
        try:
            document = json.loads(files[relpath].decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            continue
        if not isinstance(document, Mapping):
            continue
        talents = document.get("talents")
        if not isinstance(talents, list):
            continue
        for row in talents:
            if not isinstance(row, Mapping):
                continue
            talent_id = str(row.get("id", "<unknown>"))
            variants: list[Mapping[str, Any]] = [row]
            mastery_variants = row.get("masteryVariants")
            if isinstance(mastery_variants, list):
                variants.extend(
                    variant
                    for variant in mastery_variants
                    if isinstance(variant, Mapping)
                )
            for variant in variants:
                description = variant.get("description")
                if isinstance(description, str) and _DESCRIPTION_ERROR_MARKER in description:
                    problems.append(
                        f"{relpath}: talent {talent_id!r} rendered "
                        f"{_DESCRIPTION_ERROR_MARKER!r}"
                    )
                warnings = variant.get("warnings")
                if isinstance(warnings, list):
                    for warning in warnings:
                        text = str(warning)
                        if _DESCRIPTION_ERROR_MARKER in text or not any(
                            text.startswith(prefix)
                            for prefix in _ALLOWED_TALENT_WARNING_PREFIXES
                        ):
                            problems.append(
                                f"{relpath}: talent {talent_id!r} warning: {text}"
                            )
    return problems


# ---------------------------------------------------------------------------
# Assemble a complete dataset from already-rendered documents
# ---------------------------------------------------------------------------


def assemble_files(
    *,
    catalog: Mapping[str, Any],
    catalog_bytes: bytes,
    contexts: Sequence[str],
    indexes: Mapping[str, bytes],
    categories: Mapping[str, Mapping[str, bytes]],
) -> dict[str, bytes]:
    """Return ``{relative path: bytes}`` for a complete static data tree.

    ``indexes`` is keyed by context and ``categories`` by context then engine
    category id.  The preset service owns the document shapes; this function
    only validates cross-links and builds the manifest.
    """
    engine = catalog.get("engine")
    if not isinstance(engine, Mapping):
        raise ValueError("catalog is missing its engine identity")

    ordered_contexts = sorted(dict.fromkeys(contexts))
    if not ordered_contexts:
        raise ValueError("at least one preset context is required")

    catalog_categories_list = catalog_categories(catalog)
    visible_slugs = builder_presets.ensure_unique_slugs(
        str(category["id"]) for category in catalog_categories_list
    )

    files: dict[str, bytes] = {CATALOG_NAME: catalog_bytes}
    preset_manifest: dict[str, Any] = {}

    for context in ordered_contexts:
        builder_presets.parse_context(context)
        try:
            index_bytes = indexes[context]
        except KeyError:
            raise ValueError(f"missing index document for preset context {context!r}") from None
        index_document = json.loads(index_bytes.decode("utf-8"))
        if not isinstance(index_document, Mapping):
            raise ValueError(f"index document for {context!r} is not an object")
        if index_document.get("engine") != dict(engine):
            raise ValueError(f"index document for {context!r} has a different engine identity")
        index_entries = index_document.get("categories")
        if not isinstance(index_entries, list):
            raise ValueError(f"index document for {context!r} has no categories array")

        index_ids: list[str] = []
        for entry in index_entries:
            if not isinstance(entry, Mapping):
                raise ValueError(f"index document for {context!r} has a non-object category")
            category_id = entry.get("id")
            if not isinstance(category_id, str) or category_id not in visible_slugs:
                raise ValueError(
                    f"index document for {context!r} lists unknown category {category_id!r}"
                )
            expected_bundle = builder_presets.bundle_relpath(category_id)
            if entry.get("bundle") != expected_bundle:
                raise ValueError(
                    f"index category {category_id!r} in {context!r} has bundle "
                    f"{entry.get('bundle')!r}; expected {expected_bundle!r}"
                )
            if category_id in index_ids:
                raise ValueError(
                    f"index document for {context!r} repeats category {category_id!r}"
                )
            index_ids.append(category_id)

        missing = sorted(set(visible_slugs) - set(index_ids))
        extra = sorted(set(index_ids) - set(visible_slugs))
        if missing or extra:
            raise ValueError(
                f"index/catalog category mismatch in {context!r}: "
                f"missing={missing} extra={extra}"
            )

        context_categories = categories.get(context)
        if not isinstance(context_categories, Mapping):
            raise ValueError(f"missing category documents for preset context {context!r}")
        missing_docs = sorted(set(visible_slugs) - set(context_categories))
        extra_docs = sorted(set(context_categories) - set(visible_slugs))
        if missing_docs or extra_docs:
            raise ValueError(
                f"category document mismatch in {context!r}: "
                f"missing={missing_docs} extra={extra_docs}"
            )

        index_path = f"presets/{context}/index.json"
        files[index_path] = index_bytes
        category_manifest: dict[str, Any] = {}
        for category_id in sorted(visible_slugs):
            relpath = f"presets/{context}/{builder_presets.bundle_relpath(category_id)}"
            category_bytes = context_categories[category_id]
            files[relpath] = category_bytes
            category_manifest[category_id] = file_entry(relpath, category_bytes)

        preset_manifest[context] = {
            "index": file_entry(index_path, index_bytes),
            "categories": category_manifest,
        }

    manifest = {
        "schema": 1,
        "engine": dict(engine),
        "dataVersion": data_version(files),
        "catalog": file_entry(CATALOG_NAME, catalog_bytes),
        "presetContexts": ordered_contexts,
        "presets": preset_manifest,
    }
    files[MANIFEST_NAME] = canonical_json(manifest)
    return files


# ---------------------------------------------------------------------------
# Engine-backed generation
# ---------------------------------------------------------------------------


def generate_engine_files(
    *,
    tome_root: str | Path,
    contexts: Sequence[str],
    version: str | None = None,
    luajit: str = "luajit",
    snapshot_path: str | Path | None = None,
    data_dir: str | Path | None = None,
    verbose: bool = False,
) -> dict[str, bytes]:
    """Boot one Lua worker and render the complete static dataset."""
    import server
    from builder_catalog import CatalogService
    from preset_service import PresetService

    root = Path(tome_root).expanduser().resolve()
    detected = server.detect_version(root)
    engine_version = version or os.environ.get("TOME_VERSION") or detected
    if engine_version != detected:
        print(
            f"note: {root} reports {detected}; using requested version {engine_version}",
            file=sys.stderr,
        )

    server.prepare_runtime(root, engine_version)
    worker = server.LuaWorker(root, engine_version, luajit)
    try:
        generated_at = FIXED_GENERATED_AT
        catalog_service = CatalogService(
            worker.request,
            data_dir=data_dir,
            clock=lambda: generated_at,
        )
        preset_service = PresetService(
            worker.request,
            lambda: catalog_service.get().body,
            snapshot_path=snapshot_path,
        )

        catalog_bytes = catalog_service.get().body
        catalog = json.loads(catalog_bytes.decode("utf-8"))
        visible_categories = catalog_categories(catalog)

        ordered_contexts = sorted(dict.fromkeys(contexts))
        indexes: dict[str, bytes] = {}
        category_documents: dict[str, dict[str, bytes]] = {}
        for context in ordered_contexts:
            indexes[context] = preset_service.get(f"{context}/index.json").body
            context_documents: dict[str, bytes] = {}
            for category in visible_categories:
                category_id = str(category["id"])
                slug = builder_presets.category_slug(category_id)
                raw_document = preset_service.get(
                    f"{context}/category/{slug}.json"
                ).body
                category_document = json.loads(raw_document.decode("utf-8"))
                canonicalize_category_document(category_document)
                context_documents[category_id] = canonical_json(category_document)
            category_documents[context] = context_documents
            if verbose:
                print(
                    f"rendered {context}: {len(context_documents)} categories",
                    file=sys.stderr,
                )

        files = assemble_files(
            catalog=catalog,
            catalog_bytes=catalog_bytes,
            contexts=ordered_contexts,
            indexes=indexes,
            categories=category_documents,
        )
        problems = description_error_problems(files)
        if problems:
            preview = "; ".join(problems[:10])
            suffix = "" if len(problems) <= 10 else f" (+{len(problems) - 10} more)"
            raise ValueError(
                f"rendered descriptions contain {len(problems)} error(s): "
                f"{preview}{suffix}"
            )
        return files
    finally:
        worker.close()


# ---------------------------------------------------------------------------
# Writing and checking
# ---------------------------------------------------------------------------


def write_dataset(out_dir: str | Path, files: Mapping[str, bytes]) -> None:
    root = Path(out_dir).expanduser().resolve()
    for relpath, data in files.items():
        path = root / relpath
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


def json_files(root: Path) -> set[str]:
    return {
        path.relative_to(root).as_posix()
        for path in root.rglob("*.json")
        if path.is_file() and not path.name.startswith(".")
    }


def compare_trees(expected_dir: Path, actual_dir: Path) -> list[str]:
    expected = json_files(expected_dir)
    actual = json_files(actual_dir)
    problems: list[str] = []
    for relpath in sorted(expected):
        expected_bytes = (expected_dir / relpath).read_bytes()
        actual_path = actual_dir / relpath
        try:
            actual_bytes = actual_path.read_bytes()
        except FileNotFoundError:
            problems.append(f"{relpath}: missing (run the generator)")
            continue
        if actual_bytes != expected_bytes:
            problems.append(
                f"{relpath}: differs from regenerated bytes "
                f"(checked in {len(actual_bytes)}, regenerated {len(expected_bytes)})"
            )
    for relpath in sorted(actual - expected):
        problems.append(f"{relpath}: unexpected generated-data file")
    return problems


# ---------------------------------------------------------------------------
# Verification (no engine)
# ---------------------------------------------------------------------------


def _shape_problems(
    label: str,
    validator,
    document: Any,
) -> list[str]:
    check = validate_fixtures.Checker(label)
    validator(check, document, "$")
    return [f"{label}:{path}: {message}" for path, message in check.errors]


def _relative_path(value: Any) -> str | None:
    if not isinstance(value, str) or not value:
        return None
    path = Path(value)
    if path.is_absolute() or ".." in path.parts:
        return None
    return path.as_posix()


def _read_entry(
    out_dir: Path,
    entry: Any,
    label: str,
    problems: list[str],
) -> tuple[str, bytes] | None:
    if not isinstance(entry, Mapping):
        problems.append(f"{label}: expected an object with path/bytes/sha256")
        return None
    relpath = _relative_path(entry.get("path"))
    if relpath is None:
        problems.append(f"{label}.path: expected a safe relative path")
        return None
    path = out_dir / relpath
    try:
        data = path.read_bytes()
    except FileNotFoundError:
        problems.append(f"{relpath}: missing file referenced by {label}")
        return None
    expected_bytes = entry.get("bytes")
    if expected_bytes != len(data):
        problems.append(
            f"{relpath}: size mismatch (manifest {expected_bytes}, file {len(data)})"
        )
    expected_sha = entry.get("sha256")
    actual_sha = sha256_hex(data)
    if expected_sha != actual_sha:
        problems.append(
            f"{relpath}: sha256 mismatch (manifest {expected_sha}, file {actual_sha})"
        )
    return relpath, data


def _read_json_entry(
    out_dir: Path,
    entry: Any,
    label: str,
    problems: list[str],
) -> tuple[str, bytes, Any] | None:
    loaded = _read_entry(out_dir, entry, label, problems)
    if loaded is None:
        return None
    relpath, data = loaded
    try:
        document = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        problems.append(f"{relpath}: invalid JSON: {exc}")
        return None
    return relpath, data, document


def _engine_matches(
    document: Any,
    engine: Mapping[str, Any],
    label: str,
    problems: list[str],
) -> bool:
    if not isinstance(document, Mapping):
        return False
    if document.get("engine") != dict(engine):
        problems.append(
            f"{label}: engine identity does not match manifest.engine "
            f"({document.get('engine')!r})"
        )
        return False
    return True


def verify_dataset(
    out_dir: str | Path,
    contexts: Sequence[str],
) -> list[str]:
    """Return a list of actionable problems for a generated static tree."""
    root = Path(out_dir).expanduser().resolve()
    problems: list[str] = []
    tracked_paths: set[str] = {MANIFEST_NAME}

    manifest_path = root / MANIFEST_NAME
    try:
        manifest_bytes = manifest_path.read_bytes()
    except FileNotFoundError:
        return [f"{MANIFEST_NAME}: missing (run the generator first)"]
    try:
        manifest = json.loads(manifest_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        return [f"{MANIFEST_NAME}: invalid JSON: {exc}"]
    if not isinstance(manifest, Mapping):
        return [f"{MANIFEST_NAME}: expected a JSON object"]

    problems.extend(_shape_problems(MANIFEST_NAME, validate_fixtures.check_schema, manifest))
    problems.extend(
        _shape_problems(
            MANIFEST_NAME,
            lambda check, value, path: validate_fixtures.check_engine(
                check, value.get("engine"), f"{path}.engine"
            ),
            manifest,
        )
    )
    engine = manifest.get("engine")
    if not isinstance(engine, Mapping):
        return problems

    try:
        requested_contexts = list(dict.fromkeys(contexts))
    except TypeError:
        requested_contexts = []
    for context in requested_contexts:
        try:
            builder_presets.parse_context(context)
        except ValueError as exc:
            problems.append(f"--contexts: {exc}")

    catalog_loaded = _read_json_entry(root, manifest.get("catalog"), "manifest.catalog", problems)
    if catalog_loaded is not None:
        catalog_path, catalog_bytes, catalog = catalog_loaded
        tracked_paths.add(catalog_path)
        problems.extend(
            _shape_problems(catalog_path, validate_fixtures.check_catalog, catalog)
        )
        _engine_matches(catalog, engine, catalog_path, problems)

    declared_contexts = manifest.get("presetContexts")
    if not isinstance(declared_contexts, list) or not all(
        isinstance(item, str) for item in declared_contexts
    ):
        problems.append(f"{MANIFEST_NAME}.presetContexts: expected an array of strings")
        declared_contexts = []
    else:
        if len(set(declared_contexts)) != len(declared_contexts):
            problems.append(f"{MANIFEST_NAME}.presetContexts: duplicate context entries")
        for context in declared_contexts:
            try:
                builder_presets.parse_context(context)
            except ValueError as exc:
                problems.append(f"{MANIFEST_NAME}.presetContexts: {exc}")
        for context in requested_contexts:
            if context not in declared_contexts:
                problems.append(
                    f"{context}: requested context is missing from manifest.presetContexts"
                )

    presets = manifest.get("presets")
    if not isinstance(presets, Mapping):
        problems.append(f"{MANIFEST_NAME}.presets: expected an object")
        presets = {}
    if set(presets) != set(declared_contexts):
        problems.append(
            f"{MANIFEST_NAME}.presets: keys {sorted(presets)} do not match "
            f"presetContexts {sorted(declared_contexts)}"
        )

    catalog_categories_by_id: dict[str, Mapping[str, Any]] = {}
    if catalog_loaded is not None:
        catalog_document = catalog_loaded[2]
        if isinstance(catalog_document, Mapping):
            for category in catalog_categories(catalog_document):
                catalog_categories_by_id[str(category["id"])] = category
    try:
        visible_slugs = builder_presets.ensure_unique_slugs(catalog_categories_by_id)
    except ValueError as exc:
        problems.append(f"catalog.json: {exc}")
        visible_slugs = {}

    category_document_paths: set[str] = set()
    verified_files: dict[str, bytes] = {}
    if catalog_loaded is not None:
        verified_files[catalog_loaded[0]] = catalog_loaded[1]

    for context in declared_contexts:
        context_entry = presets.get(context)
        if not isinstance(context_entry, Mapping):
            problems.append(f"{MANIFEST_NAME}.presets.{context}: expected an object")
            continue
        try:
            preset, adept = builder_presets.parse_context(context)
        except ValueError:
            continue

        index_loaded = _read_json_entry(
            root,
            context_entry.get("index"),
            f"manifest.presets.{context}.index",
            problems,
        )
        index_ids: list[str] = []
        index_talent_counts: dict[str, int] = {}
        if index_loaded is not None:
            index_path, index_bytes, index_document = index_loaded
            tracked_paths.add(index_path)
            verified_files[index_path] = index_bytes
            problems.extend(
                _shape_problems(index_path, validate_fixtures.check_preset_index, index_document)
            )
            _engine_matches(index_document, engine, index_path, problems)
            if isinstance(index_document, Mapping):
                if index_document.get("preset") != preset:
                    problems.append(
                        f"{index_path}: preset {index_document.get('preset')!r} "
                        f"does not match context {context!r}"
                    )
                if index_document.get("adept") is not adept:
                    problems.append(
                        f"{index_path}: adept {index_document.get('adept')!r} "
                        f"does not match context {context!r}"
                    )
                entries = index_document.get("categories")
                if isinstance(entries, list):
                    for entry in entries:
                        if not isinstance(entry, Mapping):
                            continue
                        category_id = entry.get("id")
                        if not isinstance(category_id, str):
                            continue
                        index_ids.append(category_id)
                        count = entry.get("talentCount")
                        if isinstance(count, int) and not isinstance(count, bool):
                            index_talent_counts[category_id] = count
                        expected_bundle = builder_presets.bundle_relpath(category_id)
                        if entry.get("bundle") != expected_bundle:
                            problems.append(
                                f"{index_path}: category {category_id!r} bundle "
                                f"{entry.get('bundle')!r} should be {expected_bundle!r}"
                            )

        declared_categories = context_entry.get("categories")
        if not isinstance(declared_categories, Mapping):
            problems.append(
                f"{MANIFEST_NAME}.presets.{context}.categories: expected an object"
            )
            declared_categories = {}

        missing_from_index = sorted(set(declared_categories) - set(index_ids))
        extra_in_index = sorted(set(index_ids) - set(declared_categories))
        for category_id in missing_from_index:
            problems.append(
                f"{context}: manifest category {category_id!r} is missing from index.json"
            )
        for category_id in extra_in_index:
            problems.append(
                f"{context}: index category {category_id!r} is missing from the manifest"
            )

        expected_catalog_ids = set(visible_slugs)
        if expected_catalog_ids - set(index_ids):
            problems.append(
                f"{context}: catalog category/categories missing from index.json: "
                + ", ".join(sorted(expected_catalog_ids - set(index_ids)))
            )
        if set(index_ids) - expected_catalog_ids:
            problems.append(
                f"{context}: index.json has category/categories absent from catalog: "
                + ", ".join(sorted(set(index_ids) - expected_catalog_ids))
            )

        expected_context_files: set[str] = set()
        for category_id in sorted(set(declared_categories) | set(index_ids)):
            entry = declared_categories.get(category_id)
            if not isinstance(entry, Mapping):
                problems.append(
                    f"{MANIFEST_NAME}.presets.{context}.categories.{category_id}: "
                    "expected an object"
                )
                continue
            loaded = _read_json_entry(
                root,
                entry,
                f"manifest.presets.{context}.categories.{category_id}",
                problems,
            )
            if loaded is None:
                continue
            category_path, category_bytes, category_document = loaded
            tracked_paths.add(category_path)
            verified_files[category_path] = category_bytes
            category_document_paths.add(category_path)
            expected_context_files.add(category_path)
            expected_path = (
                f"presets/{context}/{builder_presets.bundle_relpath(category_id)}"
            )
            if category_path != expected_path:
                problems.append(
                    f"{category_path}: expected category bundle path {expected_path}"
                )
            problems.extend(
                _shape_problems(
                    category_path,
                    validate_fixtures.check_preset_category,
                    category_document,
                )
            )
            _engine_matches(category_document, engine, category_path, problems)
            if not isinstance(category_document, Mapping):
                continue
            if category_document.get("preset") != preset:
                problems.append(
                    f"{category_path}: preset {category_document.get('preset')!r} "
                    f"does not match context {context!r}"
                )
            if category_document.get("adept") is not adept:
                problems.append(
                    f"{category_path}: adept {category_document.get('adept')!r} "
                    f"does not match context {context!r}"
                )
            category_block = category_document.get("category")
            if not isinstance(category_block, Mapping):
                continue
            if category_block.get("id") != category_id:
                problems.append(
                    f"{category_path}: category id {category_block.get('id')!r} "
                    f"does not match manifest key {category_id!r}"
                )
            talent_ids = category_block.get("talentIds")
            talent_ids = talent_ids if isinstance(talent_ids, list) else []
            talent_ids = [item for item in talent_ids if isinstance(item, str)]
            talents = category_document.get("talents")
            talents = talents if isinstance(talents, list) else []
            row_ids = [
                item.get("id")
                for item in talents
                if isinstance(item, Mapping) and isinstance(item.get("id"), str)
            ]
            if len(row_ids) != len(set(row_ids)):
                problems.append(f"{category_path}: duplicate talent rows")
            missing_rows = sorted(set(talent_ids) - set(row_ids))
            extra_rows = sorted(set(row_ids) - set(talent_ids))
            if missing_rows:
                problems.append(
                    f"{category_path}: missing talent row(s): " + ", ".join(missing_rows)
                )
            if extra_rows:
                problems.append(
                    f"{category_path}: unexpected talent row(s): " + ", ".join(extra_rows)
                )
            if category_id in index_talent_counts:
                expected_count = index_talent_counts[category_id]
                if expected_count != len(talent_ids):
                    problems.append(
                        f"{category_path}: index talentCount {expected_count} "
                        f"does not match {len(talent_ids)} category talentIds"
                    )

            common = category_block.get("commonMasteries")
            if isinstance(common, list):
                masteries = sorted(
                    {
                        float(value)
                        for value in common
                        if isinstance(value, (int, float))
                        and not isinstance(value, bool)
                    }
                )
            else:
                masteries = [1.0]
            for item in talents:
                if not isinstance(item, Mapping):
                    continue
                talent_id = item.get("id", "<unknown>")
                variants = item.get("masteryVariants")
                if len(masteries) > 1:
                    if not isinstance(variants, list):
                        problems.append(
                            f"{category_path}: talent {talent_id!r} is missing "
                            "masteryVariants for a multi-mastery category"
                        )
                        continue
                    if len(variants) != len(masteries):
                        problems.append(
                            f"{category_path}: talent {talent_id!r} has "
                            f"{len(variants)} masteryVariants; expected {len(masteries)}"
                        )
                        continue
                    variant_masteries = [
                        float(variant.get("mastery"))
                        for variant in variants
                        if isinstance(variant, Mapping)
                        and isinstance(variant.get("mastery"), (int, float))
                        and not isinstance(variant.get("mastery"), bool)
                    ]
                    if variant_masteries != masteries:
                        problems.append(
                            f"{category_path}: talent {talent_id!r} masteryVariants "
                            f"order {variant_masteries} should be {masteries}"
                        )
                    elif item.get("mastery") != masteries[-1]:
                        problems.append(
                            f"{category_path}: talent {talent_id!r} top-level mastery "
                            f"{item.get('mastery')!r} should mirror {masteries[-1]!r}"
                        )
                elif "masteryVariants" in item:
                    problems.append(
                        f"{category_path}: talent {talent_id!r} has masteryVariants "
                        "for a single-mastery category"
                    )

        expected_files = {
            f"presets/{context}/{builder_presets.bundle_relpath(category_id)}"
            for category_id in set(declared_categories) | set(index_ids)
        }
        category_dir = root / "presets" / context / "category"
        actual_files = {
            path.relative_to(root).as_posix()
            for path in category_dir.glob("*.json")
            if path.is_file()
        }
        for relpath in sorted(expected_files - actual_files):
            problems.append(f"{relpath}: missing category bundle")
        for relpath in sorted(actual_files - expected_files):
            problems.append(f"{relpath}: orphan category bundle (not in index/manifest)")

    actual_paths = json_files(root)
    for relpath in sorted(actual_paths - tracked_paths):
        problems.append(f"{relpath}: orphan file (not listed in manifest)")

    problems.extend(description_error_problems(verified_files))

    declared_version = manifest.get("dataVersion")
    if not isinstance(declared_version, str) or not declared_version:
        problems.append(f"{MANIFEST_NAME}.dataVersion: missing or not a string")
    else:
        expected_version = data_version(verified_files)
        if declared_version != expected_version:
            problems.append(
                f"{MANIFEST_NAME}.dataVersion: {declared_version} does not match "
                f"recomputed {expected_version}"
            )

    return problems


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _report(files: Mapping[str, bytes], *, elapsed: float) -> None:
    raw = sum(len(data) for data in files.values())
    gzip_total = sum(builder_presets.gzip_size(data) for data in files.values())
    category_files = [relpath for relpath in files if relpath.endswith(".json") and "/category/" in relpath]
    variant_count = 0
    mastery_categories = 0
    largest = max(((len(data), relpath) for relpath, data in files.items()), default=(0, ""))
    for relpath in category_files:
        try:
            document = json.loads(files[relpath].decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            continue
        talents = document.get("talents") if isinstance(document, Mapping) else None
        if not isinstance(talents, list):
            continue
        in_category = 0
        for talent in talents:
            if isinstance(talent, Mapping) and isinstance(talent.get("masteryVariants"), list):
                in_category += len(talent["masteryVariants"])
                variant_count += len(talent["masteryVariants"])
        if in_category:
            mastery_categories += 1
    contexts = []
    try:
        manifest = json.loads(files[MANIFEST_NAME].decode("utf-8"))
        contexts = manifest.get("presetContexts", [])
    except (KeyError, UnicodeDecodeError, json.JSONDecodeError):
        pass
    print(f"contexts: {', '.join(contexts)}")
    print(f"files: {len(files)} (categories: {len(category_files)})")
    print(f"mastery categories: {mastery_categories}; mastery variants: {variant_count}")
    print(f"largest file: {largest[1]} ({largest[0]} bytes)")
    print(f"total raw: {raw} bytes; total gzip: {gzip_total} bytes")
    print(f"wall time: {elapsed:.1f}s")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Generate or verify the static builder data tree."
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--check",
        action="store_true",
        help="regenerate into a temporary directory and compare with --out-dir",
    )
    mode.add_argument(
        "--verify",
        action="store_true",
        help="verify --out-dir without starting the engine",
    )
    parser.add_argument(
        "--out-dir",
        default=os.environ.get("BUILDER_DATA_DIR", str(DEFAULT_OUT_DIR)),
        help=f"output directory (default: {DEFAULT_OUT_DIR})",
    )
    parser.add_argument(
        "--contexts",
        default=DEFAULT_CONTEXTS,
        help=f"comma-separated preset contexts (default: {DEFAULT_CONTEXTS})",
    )
    parser.add_argument(
        "--tome-root",
        default=os.environ.get("TOME_ROOT", "~/t-engine4"),
        help="ToME source tree (default: $TOME_ROOT or ~/t-engine4)",
    )
    parser.add_argument(
        "--version",
        default=os.environ.get("TOME_VERSION"),
        help="engine version directory (default: detect from the ToME tree)",
    )
    parser.add_argument(
        "--snapshot",
        default=None,
        help="preset snapshot fallback (default: backend/fixtures/snapshot-late.json)",
    )
    parser.add_argument(
        "--data-dir",
        default=os.environ.get("TOME_BUILDER_DATA_DIR"),
        help="builder data directory override for local version testing "
        "(default: backend/data)",
    )
    parser.add_argument("--luajit", default=os.environ.get("LUAJIT", "luajit"))
    parser.add_argument("--verbose", action="store_true", help="show generation progress")
    args = parser.parse_args(argv)

    try:
        contexts = parse_contexts(args.contexts)
    except ValueError as exc:
        parser.error(str(exc))

    out_dir = Path(args.out_dir).expanduser().resolve()

    if args.verify:
        problems = verify_dataset(out_dir, contexts)
        if problems:
            for problem in problems:
                print(f"FAIL: {problem}", file=sys.stderr)
            print(
                f"FAIL: {len(problems)} static-data problem(s) under {out_dir}",
                file=sys.stderr,
            )
            return 1
        print(f"OK: static data under {out_dir} is valid")
        return 0

    started = time.monotonic()
    data_version_guard.ensure_output_allowed(
        "build_frontend_data",
        args.version or data_version_guard.engine_version(args.tome_root),
        [out_dir],
        [DEFAULT_OUT_DIR],
    )
    try:
        files = generate_engine_files(
            tome_root=args.tome_root,
            contexts=contexts,
            version=args.version,
            luajit=args.luajit,
            snapshot_path=args.snapshot,
            data_dir=args.data_dir,
            verbose=args.verbose,
        )
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if args.check:
        with tempfile.TemporaryDirectory(prefix="builder-data-check-") as temporary:
            temporary_dir = Path(temporary)
            write_dataset(temporary_dir, files)
            problems = compare_trees(temporary_dir, out_dir)
        if problems:
            for problem in problems:
                print(f"FAIL: {problem}", file=sys.stderr)
            print(
                f"FAIL: {len(problems)} difference(s) under {out_dir}; "
                "run the generator to refresh",
                file=sys.stderr,
            )
            return 1
        print(f"OK: {len(files)} generated file(s) match {out_dir}")
        _report(files, elapsed=time.monotonic() - started)
        return 0

    write_dataset(out_dir, files)
    print(f"wrote {len(files)} file(s) under {out_dir}")
    _report(files, elapsed=time.monotonic() - started)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
