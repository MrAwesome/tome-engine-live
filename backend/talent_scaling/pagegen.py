"""Deterministic assembly of one wiki page ``desc=`` from export records.

The input is one ``talents.json`` record plus the ``slots.json`` records it
references.  The description already carries ``#slot{TALENT:ordinal}``
placeholders (``export.py``); this module only substitutes the resolved value
for each placeholder and links the explicit resolved-slot talent symbol map
(``wikitext.link_talent_symbols``).  It never copies wiki prose and never fits
a formula.

Three resolved representations are accepted:

``fragment``
    An ordinary slot whose ``status`` is ``ok`` or ``needs_manual``.  Its
    ``fragment`` is engine-derived wikitext; mapped resolved-slot talent
    symbols are linked at insertion (raw records stay unchanged).  A fragment
    that still contains ``<x>`` or another slot placeholder is rejected, so a
    half-resolved slot cannot disappear into the page.

``literal``
    A proven formula emitted as plain text, never as a new wiki template::

        {
          "slot_id": "T_KNIFE_MASTERY:0",
          "status": "literal",
          "literal": {
            "text": "100 * sqrt(Talent Level / 5) / 1.5",
            "source": "data/talents/techniques/combat-training.lua:184"
          }
        }

    ``literal.text`` is display text; ``literal.source`` is the engine
    ``path:line`` citation the reviewer used.  The literal status is distinct
    from sampled/unresolved slots, and template markup is forbidden inside the
    text so a literal cannot masquerade as an existing template fragment.

``variable``
    A source-reviewed equipment/state dependency rendered as descriptive plain
    text, never as a new wiki template::

        {
          "slot_id": "T_SHOCKWAVE_BOMB:0",
          "status": "variable",
          "variable": {
            "text": "gem-dependent",
            "source": "data/talents/spells/explosives.lua:291-293"
          }
        }

    ``variable.text`` is display text; ``variable.source`` is the engine
    ``path:line`` citation the reviewer used, and the precise dependency stays
    in the slot notes outside ``desc=``.  Template markup, ``<x>``, and
    ``#slot`` placeholders are rejected inside the text.

Everything else fails closed with :class:`PageAssemblyError`: a placeholder
without a slot, a slot without a fragment, a sampled or unsupported slot, a
literal without text or source, or a leftover unresolved placeholder.

Notes are separate from ``desc=``.  A resolved slot may carry reviewed
``notes`` records; :func:`assemble_page` aggregates them from the slots actually
used in the description, in first-appearance order, deduplicated by
``(text, source_ref)``.  Those notes never enter the rendered description.  An
existing ``===Notes===`` section on the wiki page is preserved verbatim in the
``existing_notes`` field instead of being merged into ``desc=``.
"""

from __future__ import annotations

import json
import re
from typing import Any, Mapping

from . import wikitext

PLACEHOLDER_RE = re.compile(r"#slot\{([^{}]+)\}")
# A variable-status replacement is prose, not a numeric token, so an adjacent
# literal percent suffix belongs to the missing numeric slot and is consumed
# with it.  Numeric fragments still keep the suffix.
PLACEHOLDER_SUFFIX_RE = re.compile(r"#slot\{([^{}]+)\}(%)?")
UNRESOLVED_MARKER = "<x>"
LITERAL_STATUS = "literal"
VARIABLE_STATUS = "variable"
FRAGMENT_STATUSES = frozenset({"ok", "needs_manual"})
SAMPLED_STATUSES = frozenset({"no_annotation", "unsupported"})
NOTES_HEADING_RE = re.compile(r"^(={2,4})\s*Notes\s*\1\s*$")
# Phase 11 D2: the engine's no-shield Block sentinel must never reach a
# generated description, even when an unreviewed/foreign text slot stays raw.
FORBIDDEN_DESC_SENTINEL = "error!"


class PageAssemblyError(ValueError):
    """A slot cannot be resolved into a deterministic ``desc=``.

    ``slot_id`` and ``reason`` are kept separate so a caller can report the
    exact failure without parsing the message.
    """

    def __init__(self, slot_id: str, reason: str):
        self.slot_id = slot_id
        self.reason = reason
        super().__init__(f"{slot_id}: {reason}")


def notes_section(page_text: str) -> str | None:
    """Return the wiki page's existing ``===Notes===`` section verbatim.

    The returned text starts at the notes heading (``==Notes==`` through
    ``=== Notes ===``) and stops before the next heading or page footer (a line
    starting with ``==``, ``<noinclude``, or ``[[Category:``), if any.  Its
    content is never stripped or rewritten.  ``None`` means the page has no
    notes section yet.
    """
    lines = page_text.splitlines(keepends=True)
    start = None
    for index, line in enumerate(lines):
        if NOTES_HEADING_RE.match(line.rstrip("\r\n").strip()):
            start = index
            break
    if start is None:
        return None
    end = len(lines)
    for index in range(start + 1, len(lines)):
        stripped = lines[index].strip()
        if stripped.startswith("==") or stripped.startswith("<noinclude"):
            end = index
            break
        if stripped.startswith("[[Category:"):
            end = index
            break
    return "".join(lines[start:end])


def _fragment_text(slot_id: str, slot: Mapping[str, Any]) -> str:
    fragment = slot.get("fragment")
    if not isinstance(fragment, str) or not fragment.strip():
        raise PageAssemblyError(slot_id, "resolved slot has no fragment")
    if UNRESOLVED_MARKER in fragment:
        raise PageAssemblyError(
            slot_id, f"unresolved placeholder {UNRESOLVED_MARKER} in fragment"
        )
    if PLACEHOLDER_RE.search(fragment):
        raise PageAssemblyError(slot_id, "unresolved #slot placeholder in fragment")
    return fragment


def _literal_text(slot_id: str, slot: Mapping[str, Any]) -> tuple[str, str]:
    literal = slot.get("literal")
    if not isinstance(literal, Mapping):
        raise PageAssemblyError(slot_id, "literal slot has no literal record")
    text = literal.get("text")
    source = literal.get("source")
    if not isinstance(text, str) or not text.strip():
        raise PageAssemblyError(slot_id, "literal has no text")
    if not isinstance(source, str) or not source.strip():
        raise PageAssemblyError(slot_id, "literal has no source citation")
    if "{{" in text or "}}" in text:
        raise PageAssemblyError(
            slot_id, "literal text contains wiki template markup"
        )
    if UNRESOLVED_MARKER in text:
        raise PageAssemblyError(slot_id, "literal text contains <x>")
    if PLACEHOLDER_RE.search(text):
        raise PageAssemblyError(slot_id, "literal text contains a #slot placeholder")
    return text, source


def _variable_text(slot_id: str, slot: Mapping[str, Any]) -> dict[str, Any]:
    variable = slot.get("variable")
    if not isinstance(variable, Mapping):
        raise PageAssemblyError(slot_id, "variable slot has no variable record")
    text = variable.get("text")
    if not isinstance(text, str) or not text.strip():
        raise PageAssemblyError(slot_id, "variable has no text")
    if "{{" in text or "}}" in text:
        raise PageAssemblyError(
            slot_id, "variable text contains wiki template markup"
        )
    if UNRESOLVED_MARKER in text:
        raise PageAssemblyError(slot_id, "variable text contains <x>")
    if PLACEHOLDER_RE.search(text):
        raise PageAssemblyError(slot_id, "variable text contains a #slot placeholder")
    return {"slot_id": slot_id, "kind": "variable", "text": text}


def _resolve_slot(
    talent_id: str, slot_id: str, slots: Mapping[str, Mapping[str, Any]]
) -> dict[str, Any]:
    slot = slots.get(slot_id)
    if slot is None:
        raise PageAssemblyError(
            slot_id, f"missing slot referenced by {talent_id}"
        )
    status = str(slot.get("status") or "")
    if status == LITERAL_STATUS:
        text, source = _literal_text(slot_id, slot)
        return {
            "slot_id": slot_id,
            "kind": "literal",
            "text": text,
            "source": source,
        }
    if status == VARIABLE_STATUS:
        return _variable_text(slot_id, slot)
    if status in FRAGMENT_STATUSES:
        return {
            "slot_id": slot_id,
            "kind": "fragment",
            "status": status,
            "text": _fragment_text(slot_id, slot),
        }
    if status in SAMPLED_STATUSES:
        reason = slot.get("reason") or "no reason recorded"
        raise PageAssemblyError(
            slot_id, f"slot is {status} ({reason}); no literal formula"
        )
    raise PageAssemblyError(
        slot_id, f"slot has unsupported status {status or '<missing>'}"
    )


def _slot_map(
    talent: Mapping[str, Any], slots: Mapping[str, Mapping[str, Any]]
) -> Mapping[str, Mapping[str, Any]]:
    """Merge exported reviewed text dispositions with the numeric slot map.

    ``export.py`` keeps reviewed text slots outside the numeric ``slots``
    buckets so existing bucket counts stay unchanged; their records ride on the
    talent record under ``text_slots`` for pagegen resolution and notes.
    """
    talent_id = str(talent.get("talent_id") or "<unknown>")
    text_slots = talent.get("text_slots")
    if text_slots is None:
        return slots
    if not isinstance(text_slots, Mapping):
        raise PageAssemblyError(talent_id, "talent text_slots is not a mapping")
    merged: dict[str, Mapping[str, Any]] = dict(slots)
    for key, record in text_slots.items():
        slot_id = str(key)
        if slot_id in merged:
            raise PageAssemblyError(
                slot_id, "slot is present in both slots and text_slots"
            )
        if not isinstance(record, Mapping):
            raise PageAssemblyError(slot_id, "text slot record is not a mapping")
        if record.get("slot_id") not in (None, slot_id):
            raise PageAssemblyError(slot_id, "text slot record id does not match")
        merged[slot_id] = record
    return merged


def _render(
    talent: Mapping[str, Any],
    slots: Mapping[str, Mapping[str, Any]],
    slot_map: Mapping[str, Mapping[str, Any]] | None = None,
) -> tuple[str, list[dict[str, Any]]]:
    talent_id = str(talent.get("talent_id") or "<unknown>")
    description = talent.get("description")
    if not isinstance(description, str):
        raise PageAssemblyError(talent_id, "talent has no description text")
    available = slot_map if slot_map is not None else _slot_map(talent, slots)

    used: list[dict[str, Any]] = []
    seen: set[str] = set()

    def replace(match: re.Match[str]) -> str:
        slot_id = match.group(1)
        resolved = _resolve_slot(talent_id, slot_id, available)
        if slot_id not in seen:
            seen.add(slot_id)
            used.append(resolved)
        suffix = match.group(2) or ""
        text = resolved["text"]
        if resolved["kind"] == "variable" and suffix:
            text = text.rstrip()
            suffix = ""
        return wikitext.link_talent_symbols(text) + suffix

    rendered = PLACEHOLDER_SUFFIX_RE.sub(replace, description)
    if PLACEHOLDER_RE.search(rendered):
        raise PageAssemblyError(talent_id, "description still has a #slot placeholder")
    if FORBIDDEN_DESC_SENTINEL in rendered:
        raise PageAssemblyError(
            talent_id,
            f"description contains forbidden sentinel {FORBIDDEN_DESC_SENTINEL!r}",
        )
    declared = talent.get("slots")
    if isinstance(declared, (list, tuple)):
        for slot_id in declared:
            if str(slot_id) not in seen:
                raise PageAssemblyError(
                    str(slot_id),
                    "talent lists this slot but the description has no placeholder",
                )
    normalized = wikitext.normalize_description(rendered)
    if UNRESOLVED_MARKER in normalized:
        raise PageAssemblyError(
            talent_id,
            f"description contains unresolved placeholder {UNRESOLVED_MARKER}",
        )
    if PLACEHOLDER_RE.search(normalized):
        raise PageAssemblyError(talent_id, "description still has a #slot placeholder")
    return normalized, used


def _collect_notes(
    used: list[dict[str, Any]], slots: Mapping[str, Mapping[str, Any]]
) -> list[dict[str, Any]]:
    """Aggregate reviewed slot notes in first-appearance order.

    Only slots actually substituted into the description contribute.  A note
    is carried as-is; duplicates are removed by ``(text, source_ref)`` so the
    same reviewed condition is not repeated from two slots.
    """
    notes: list[dict[str, Any]] = []
    seen: set[tuple[Any, Any]] = set()
    for resolved in used:
        slot = slots.get(resolved["slot_id"])
        if not isinstance(slot, Mapping):
            continue
        for note in slot.get("notes") or []:
            if not isinstance(note, Mapping):
                continue
            text = note.get("text")
            if not isinstance(text, str) or not text.strip():
                continue
            key = (text, note.get("source_ref"))
            if key in seen:
                continue
            seen.add(key)
            notes.append(note)
    return notes


def render_description(
    talent: Mapping[str, Any], slots: Mapping[str, Mapping[str, Any]]
) -> str:
    """Return the assembled ``desc=`` text for one talent record.

    Substitution is a single left-to-right pass in description order.  No slot
    is ever removed; every placeholder must resolve and every slot listed on
    the talent must have a placeholder, or the call raises
    :class:`PageAssemblyError`.
    """
    return _render(talent, slots)[0]


def assemble_page(
    talent: Mapping[str, Any],
    slots: Mapping[str, Mapping[str, Any]],
    existing_notes: str | None = None,
) -> dict[str, Any]:
    """Build the deterministic page record: desc plus the representation used.

    ``slots`` is ordered by first appearance in the description, which makes
    both the rendered text and its audit trail stable across runs.  Reviewed
    slot notes are returned separately in ``notes``; ``desc`` never gains note
    text.  ``existing_notes`` carries an existing wiki ``===Notes===`` section
    verbatim, or ``None`` when the page has none.
    """
    talent_id = str(talent.get("talent_id") or "<unknown>")
    slot_map = _slot_map(talent, slots)
    rendered, used = _render(talent, slots, slot_map=slot_map)
    return {
        "talent_id": talent_id,
        "name": talent.get("name"),
        "desc": rendered,
        "slots": used,
        "notes": _collect_notes(used, slot_map),
        "existing_notes": existing_notes,
    }


def page_json(
    talent: Mapping[str, Any],
    slots: Mapping[str, Mapping[str, Any]],
    existing_notes: str | None = None,
) -> str:
    """Serialize :func:`assemble_page` deterministically for review artifacts."""
    return (
        json.dumps(
            assemble_page(talent, slots, existing_notes=existing_notes),
            indent=2,
            sort_keys=True,
            ensure_ascii=False,
        )
        + "\n"
    )
