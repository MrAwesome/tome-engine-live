"""Build the two review objects for the wiki export.

First-pass contract (decision log 2026-12-02):

1. ``talent_id -> description`` with every pagegen-resolved numeric span
   replaced by ``#slot{TALENT:ordinal}``.  A slot marked ``correlated`` in the
   record, or rendered as ``ok``, ``needs_manual``, ``literal``, or
   ``variable`` after the final verification pass, marks the same format
   span, so ``pagegen`` can substitute the proven fragment, literal, or
   descriptive variable text;
2. ``slot_id -> {fragment, notes, call, transform, evidence}``.

The description is rebuilt from the recorded format events rather than edited in
place, so a slot placeholder never depends on string search.  The rebuilt text
is compared with the engine description after stripping HTML; ``layout`` says
whether they matched.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from . import pagegen, wiki, xexpr

PLACEHOLDER = "#slot{{{slot_id}}}"

# D4 (phase-6 plan): a nested ``getSpellsList`` tformat is captured as its own
# format event, but its ``%d`` level has no top-level description span in the
# outer ``%s``.  Exclude the exact artifact slot from the exported/declared
# slots with an explicit reason; never guess a literal or variable value.
# D4 (phase-7 plan): Stealth's optional ``" (range %d in an unlit grid)"``
# nested clause is baseline-absent (``conditional_fragment``), not a top-level
# scaling slot; exclude that exact slot with the same fail-closed contract.
# D1-D2 (phase-8 plan): Dream Smith's Hammer has a nested ``descCombat`` stat
# line, and Exoskeleton's first life value is live runtime state; neither has
# a top-level scaling placeholder.  Exclude only those two exact slots.
# D1-D2 (phase-9 plan): Mutated Hand's nested ``descCombat`` stat line and
# Deeprock Form's baseline-absent conditional immunity clause likewise have no
# top-level scaling span.  Exclude only those two exact slots.
ARTIFACT_SLOT_EXCLUSIONS: dict[str, dict[str, str]] = {
    "T_AETHER_AVATAR:0": {
        "reason": "nested_format_artifact",
        "detail": (
            "nested getSpellsList tformat level number ('At level %d: %s') "
            "inside the outer %s; no top-level description span"
        ),
        "source": (
            "game/modules/tome/data/talents/spells/aether.lua:222-245,256-264"
        ),
    },
    "T_STEALTH:0": {
        "reason": "conditional_fragment_artifact",
        "detail": (
            "baseline-absent nested optional range clause "
            "(' (range %d in an unlit grid)') inside the outer %s; "
            "only appears when Soothing Darkness reduces the detection radius"
        ),
        "source": (
            "game/modules/tome/data/talents/cunning/stealth.lua:41-47,"
            "141-153,187-190; "
            "game/engines/default/engine/interface/ActorTalents.lua:85"
        ),
    },
    "T_DREAM_HAMMER:0": {
        "reason": "nested_format_artifact",
        "detail": (
            "inner descCombat '%d%% %s' stat line ('120% Wil') inside the "
            "outer %s; no top-level description span"
        ),
        "source": (
            "game/modules/tome/data/talents/psionic/dream-smith.lua:109-116; "
            "game/modules/tome/class/Object.lua:832,854"
        ),
    },
    "T_EXOSKELETON:0": {
        "reason": "runtime_state_artifact",
        "detail": (
            "first %d in 'Current exoskeleton life: %d/%d' is the live "
            "self.exoskeleton_absorb or 0 (spent shield life), not a scaling "
            "formula; baseline 0 is not a constant"
        ),
        "source": (
            "game/addons/tome-orcs/tome-orcs/data/talents/steam/gadgets.lua:"
            "130-146"
        ),
    },
    "T_MUTATED_HAND:0": {
        "reason": "nested_format_artifact",
        "detail": (
            "inner descCombat '%d%% %s' stat line ('100% Mag') inside the "
            "outer %s; no top-level description span"
        ),
        "source": (
            "game/addons/tome-cults/tome-cults/data/talents/demented/"
            "tentacles.lua:55-64,70-80; "
            "game/modules/tome/class/Object.lua:832,854"
        ),
    },
    "T_DEEPROCK_FORM:0": {
        "reason": "conditional_fragment_artifact",
        "detail": (
            "baseline-absent conditional Mountainhewn immunity clause inside "
            "the outer %s; no top-level description span"
        ),
        "source": (
            "game/modules/tome/data/talents/spells/deeprock.lua:52-54,60"
        ),
    },
}

_TOKEN = re.compile(
    r"%(?P<flags>[-+ 0#]*)(?P<width>\d*)(?:\.(?P<prec>\d+))?"
    r"(?P<conv>[diouxXeEfgGscq%])"
)
_TAG = re.compile(r"<[^>]+>")
_MARKUP = re.compile(
    r"<[^>]+>"
    r"|#[A-Za-z0-9_]+#"
    r"|&(?:#[0-9]+|#x[0-9A-Fa-f]+|[A-Za-z][A-Za-z0-9]+);"
)


def _value(event: Mapping[str, Any], index: int) -> Any:
    exact = event.get("args_exact") or []
    if 0 < index <= len(exact) and isinstance(exact[index - 1], str):
        try:
            return float(exact[index - 1])
        except ValueError:
            pass
    args = event.get("args") or []
    if 0 < index <= len(args):
        value = args[index - 1]
        if isinstance(value, Mapping) and value.get("__nil"):
            return None
        return value
    return None


def _format_value(value: Any, conversion: str, precision: str | None) -> str:
    if value is None:
        return ""
    if conversion in "diu":
        return str(int(float(value)))
    if conversion in "xX":
        return format(int(float(value)), conversion)
    if conversion in "eEfgG":
        return format(float(value), f".{precision or 6}{conversion}")
    if conversion == "s":
        return str(value)
    if conversion == "c":
        return chr(int(float(value)))
    return str(value)


def render_format(event: Mapping[str, Any], placeholders: Mapping[int, str]) -> str:
    """Render one ``tformat`` call, substituting placeholders by argument index."""
    fmt = str(event.get("format") or "")
    out: list[str] = []
    last = 0
    index = 0
    for match in _TOKEN.finditer(fmt):
        if match.group("conv") == "%":
            continue
        index += 1
        out.append(fmt[last : match.start()].replace("%%", "%"))
        placeholder = placeholders.get(index)
        if placeholder is not None:
            out.append(placeholder)
        else:
            out.append(
                _format_value(
                    _value(event, index), match.group("conv"), match.group("prec")
                )
            )
        last = match.end()
    out.append(fmt[last:].replace("%%", "%"))
    return "".join(out)


def _normalise(text: str) -> str:
    return " ".join(_TAG.sub(" ", text).split())


def _resolved_placeholders(
    rendered_slots: Sequence[tuple[Mapping[str, Any], Mapping[str, Any]]],
) -> dict[int, dict[int, str]]:
    """Map every pagegen-resolved slot to its recorded format span.

    A slot accepted by ``pagegen`` (``ok``, ``needs_manual``, ``literal``, or
    ``variable``) gets a placeholder.  A reviewed text disposition uses the
    same placeholder channel so its note stays attached to the resolved slot;
    unreviewed ``no_annotation``/``unsupported`` and static/text slots stay
    unmarked, so their description text is unchanged.  A slot without a
    positive ``format_ordinal``/``arg_index`` is left unmarked; the resulting
    missing placeholder fails closed in ``pagegen`` rather than guessing a
    span.  Identical spans are deduplicated; the first slot wins.
    """
    accepted = pagegen.FRAGMENT_STATUSES | {
        pagegen.LITERAL_STATUS,
        pagegen.VARIABLE_STATUS,
    }
    placeholders: dict[int, dict[int, str]] = {}
    for slot, rendered in rendered_slots:
        if rendered.get("status") not in accepted:
            continue
        ordinal = int(slot.get("format_ordinal") or 0)
        index = int(slot.get("arg_index") or 0)
        if ordinal <= 0 or index <= 0:
            continue
        placeholders.setdefault(ordinal, {}).setdefault(
            index, PLACEHOLDER.format(slot_id=rendered.get("slot_id"))
        )
    return placeholders


def build_description(
    row: Mapping[str, Any],
    context_id: str,
    literal_placeholders: Mapping[int, Mapping[int, str]] | None = None,
) -> dict[str, Any]:
    """Rebuild one description with placeholders and report layout confidence.

    ``literal_placeholders`` is the explicit ordinal -> argument-index map built
    from slots that the final render/verify pass resolved (``ok``,
    ``needs_manual``, ``literal``, or ``variable``).  It is merged with the
    correlated-slot map below, so both kinds use the same span identity.  A
    correlated span is never overwritten.  When the map is omitted or empty the
    output is exactly the correlated-slot rebuild.
    """
    events = sorted(
        row.get("formats", {}).get(context_id) or [],
        key=lambda event: int(event.get("ordinal", 0)),
    )
    by_ordinal: dict[int, dict[int, str]] = {}
    for slot in row.get("slots") or []:
        if str(slot.get("slot_id") or "") in ARTIFACT_SLOT_EXCLUSIONS:
            continue
        if slot.get("kind") != "numeric" or slot.get("status") != "correlated":
            continue
        ordinal = int(slot.get("format_ordinal", 0))
        index = int(slot.get("arg_index", 0))
        by_ordinal.setdefault(ordinal, {})[index] = PLACEHOLDER.format(
            slot_id=slot.get("slot_id")
        )
    for ordinal, entries in (literal_placeholders or {}).items():
        span = by_ordinal.setdefault(int(ordinal), {})
        for index, placeholder in entries.items():
            span.setdefault(int(index), placeholder)
    parts = [
        render_format(event, by_ordinal.get(int(event.get("ordinal", 0)), {}))
        for event in events
    ]
    rebuilt = "\n".join(parts)
    # Compare a value-only rebuild with the engine description, so layout
    # confidence is independent of the placeholders.
    plain_text = "\n".join(render_format(event, {}) for event in events)
    recorded = ((row.get("texts") or {}).get(context_id) or {}).get("record")
    if isinstance(recorded, str) and _normalise(plain_text) == _normalise(recorded):
        return {
            "text": rebuilt,
            "layout": "verified",
            "format_events": len(events),
            "placeholders": sum(len(item) for item in by_ordinal.values()),
        }
    if isinstance(recorded, str):
        text, replaced, total = _splice_recorded(recorded, events, by_ordinal)
        layout = "token_order" if total and replaced == total else "approx"
        return {
            "text": text,
            "layout": layout,
            "format_events": len(events),
            "placeholders": replaced,
        }
    return {
        "text": rebuilt,
        "layout": "approx",
        "format_events": len(events),
        "placeholders": sum(len(item) for item in by_ordinal.values()),
    }


def _visible_mask(text: str) -> list[bool]:
    """Return per-character visibility, masking HTML and engine markup.

    Recorded descriptions carry HTML tags/style attributes (`#6FFF83` in a
    color span) while formatted event text carries the engine's pseudo markup
    (`#6FFF83#...`).  Numeric tokens inside either markup are never the visible
    scaling span and must not be matched or counted by the splice.
    """
    mask = [True] * len(text)
    for match in _MARKUP.finditer(text):
        for position in range(match.start(), match.end()):
            mask[position] = False
    return mask


def _find_visible_token(text: str, token: str, start: int) -> int:
    """Find the first fully visible ``token`` at or after raw offset ``start``."""
    if not token:
        return -1
    mask = _visible_mask(text)
    position = max(0, start)
    while True:
        found = text.find(token, position)
        if found < 0:
            return -1
        end = found + len(token)
        if all(mask[index] for index in range(found, end)):
            return found
        position = found + 1


def _token_occurrence_before_span(
    event_text: str,
    spans: Sequence[Mapping[str, Any]],
    index: int,
    token: str,
) -> int:
    """Count token occurrences in the event text before directive ``index``.

    Recorded descriptions can contain the same literal token before the
    directive that produced it (for example ``At level 3 ... for 3 turns``).
    Span offsets are 1-based inclusive positions in the event's formatted
    output; mask earlier directive spans so their repeated tokens are not
    counted as literal context.  Only literal occurrences after the previous
    directive span boundary count, because ``_splice_recorded`` searches from
    the recorded cursor after that previous placeholder (a literal token
    before an earlier span is already behind the cursor).
    """
    if not 0 < index <= len(spans):
        return 0
    span = spans[index - 1] or {}
    start = span.get("start")
    finish = span.get("finish")
    if not isinstance(start, int) or not isinstance(finish, int):
        return 0
    if start < 1 or finish < start or start > len(event_text):
        return 0
    prefix = event_text[: start - 1]
    chars = list(prefix)
    visible = _visible_mask(prefix)
    for position in range(len(chars)):
        if not visible[position]:
            chars[position] = "\0"
    lower = 0
    for other_index, other in enumerate(spans, start=1):
        if other_index == index or not isinstance(other, Mapping):
            continue
        other_start = other.get("start")
        other_finish = other.get("finish")
        if (
            not isinstance(other_start, int)
            or not isinstance(other_finish, int)
            or other_finish >= start
            or other_start < 1
            or other_finish < other_start
        ):
            continue
        lower = max(lower, other_finish)
        for position in range(
            max(0, other_start - 1), min(len(chars), other_finish)
        ):
            chars[position] = "\0"
    return "".join(chars[lower:]).count(token)


def _splice_recorded(
    recorded: str,
    events: Sequence[Mapping[str, Any]],
    by_ordinal: Mapping[int, Mapping[int, str]],
) -> tuple[str, int, int]:
    """Replace span tokens in the engine text, in directive order.

    Used when the format rebuild and the recorded description differ (some
    talents concatenate text outside ``tformat``).  The span token is the exact
    string the engine printed; span offsets disambiguate repeated literal
    tokens, and a miss is reported instead of guessed.
    """
    text = recorded
    cursor = 0
    replaced = 0
    total = 0
    for event in events:
        placeholders = by_ordinal.get(int(event.get("ordinal", 0)), {})
        spans = event.get("spans") or []
        event_text = render_format(event, {})
        for index in sorted(placeholders):
            total += 1
            token = ""
            if 0 < index <= len(spans):
                token = str((spans[index - 1] or {}).get("token") or "")
            if not token:
                continue
            skip = _token_occurrence_before_span(event_text, spans, index, token)
            position = -1
            search_from = cursor
            for _ in range(skip + 1):
                found = _find_visible_token(text, token, search_from)
                if found < 0:
                    break
                position = found
                search_from = found + len(token)
            if position < 0:
                position = _find_visible_token(text, token, cursor)
            if position < 0:
                position = _find_visible_token(text, token, 0)
            if position < 0:
                continue
            placeholder = placeholders[index]
            text = text[:position] + placeholder + text[position + len(token) :]
            cursor = position + len(placeholder)
            replaced += 1
    return text, replaced, total


def build_export(
    rows: Iterable[Mapping[str, Any]],
    talent_ids: Sequence[str],
    context_id: str = "baseline",
    contexts: Mapping[str, Mapping[str, Any]] | None = None,
    source_root: Path | None = None,
) -> dict[str, Any]:
    wanted = {str(talent).upper() for talent in talent_ids}
    if contexts is None:
        contexts = getattr(rows, "contexts", None)
    talents: dict[str, Any] = {}
    slots: dict[str, Any] = {}
    for row in rows:
        talent_id = str(row.get("talent_id"))
        if wanted and talent_id not in wanted:
            continue
        # Render and verify first: a slot recovered from sampled to ``ok``
        # (trap, composite, expression, or ``x``) must mark its exact format
        # span, and the description must be rebuilt after the final status is
        # known without duplicating the renderer's decision.
        rendered_slots: list[tuple[Mapping[str, Any], dict[str, Any]]] = []
        text_slot_records: dict[str, dict[str, Any]] = {}
        excluded_slots: list[dict[str, str]] = []
        for slot in row.get("slots") or []:
            slot_id = str(slot.get("slot_id") or "")
            exclusion = ARTIFACT_SLOT_EXCLUSIONS.get(slot_id)
            if exclusion is not None:
                excluded_slots.append(
                    {
                        "slot_id": slot_id,
                        "reason": exclusion["reason"],
                        "detail": exclusion["detail"],
                        "source": exclusion["source"],
                    }
                )
                continue
            rendered = wiki.render_slot(talent_id, slot)
            if rendered is None:
                continue
            if slot.get("kind") == "text":
                # Phase 11 P11-1: reviewed text dispositions substitute the
                # exact format span and carry their notes through pagegen, but
                # stay outside the numeric slot map/buckets.  Unreviewed text
                # slots keep the old unchanged text behavior.
                rendered_slots.append((slot, rendered))
                text_slot_records[rendered["slot_id"]] = rendered
                continue
            # The sample pipeline was already context-aware.  A grid fit must
            # not override conditional or unsupported evidence, so only the
            # two reasons that mean "no call plus transform fit" may use it.
            expression_contexts = (
                contexts
                if rendered.get("status") == "no_annotation"
                and rendered.get("reason")
                in ("no_transform_fit", "stat_derived_arguments")
                else None
            )
            rendered = wiki.verify_expression(
                talent_id,
                rendered,
                slot,
                row,
                expression_contexts,
                source_root=source_root,
            )
            if "<x>" in str(rendered.get("fragment") or ""):
                rendered = xexpr.verify_slot(
                    talent_id, rendered, row, contexts, root=source_root
                )
            if "<x>" in str(rendered.get("fragment") or ""):
                rendered = wiki.verify_x_expression(
                    talent_id, rendered, slot, row, contexts, source_root=source_root
                )
            rendered_slots.append((slot, rendered))
        description = build_description(
            row,
            context_id,
            _resolved_placeholders(rendered_slots),
        )
        slot_ids: list[str] = []
        for slot, rendered in rendered_slots:
            if slot.get("kind") == "text":
                continue
            slots[rendered["slot_id"]] = rendered
            slot_ids.append(rendered["slot_id"])
        talents[talent_id] = {
            "talent_id": talent_id,
            "name": row.get("name"),
            "context": context_id,
            "layout": description["layout"],
            "format_events": description["format_events"],
            "placeholders": description["placeholders"],
            "description": description["text"],
            "slots": slot_ids,
        }
        if text_slot_records:
            talents[talent_id]["text_slots"] = text_slot_records
        if excluded_slots:
            talents[talent_id]["excluded_slots"] = excluded_slots
    return {
        "context": context_id,
        "talents": talents,
        "slots": slots,
    }


def write_export(payload: Mapping[str, Any], out_dir: Path) -> tuple[Path, Path]:
    out_dir = out_dir.expanduser()
    out_dir.mkdir(parents=True, exist_ok=True)
    talents_path = out_dir / "talents.json"
    slots_path = out_dir / "slots.json"
    talents_path.write_text(
        json.dumps(payload["talents"], indent=2, sort_keys=True, ensure_ascii=False)
        + "\n",
        encoding="utf-8",
    )
    slots_path.write_text(
        json.dumps(payload["slots"], indent=2, sort_keys=True, ensure_ascii=False)
        + "\n",
        encoding="utf-8",
    )
    return talents_path, slots_path


class ArtifactRows(list):
    """Artifact rows plus the discovery contexts stored beside them."""

    def __init__(self, rows: Iterable[Mapping[str, Any]], contexts=None):
        super().__init__(rows)
        self.contexts = contexts


def load_rows(artifacts_dir: Path) -> list[dict[str, Any]]:
    artifacts_dir = artifacts_dir.expanduser()
    preferred = [artifacts_dir / "phase1.jsonl", artifacts_dir / "phase0.jsonl"]
    path = next((item for item in preferred if item.exists()), None)
    if path is None:
        candidates = sorted(artifacts_dir.glob("*.jsonl"))
        if not candidates:
            raise FileNotFoundError(f"no jsonl artifact under {artifacts_dir}")
        path = candidates[0]
    rows = [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if rows and "slots" not in rows[0]:
        raise ValueError(f"{path} is not a talent record artifact")
    # ``extract --all`` writes ``contexts.jsonl``; one-talent runs write
    # ``contexts.json``.  Load whichever exist and aggregate by context id.
    contexts = xexpr.Contexts()
    found = False
    for name in ("contexts.jsonl", "contexts.json"):
        contexts_path = artifacts_dir / name
        if contexts_path.exists():
            xexpr.merge_contexts(contexts, xexpr.load_contexts(contexts_path))
            found = True
    return ArtifactRows(rows, contexts if found else None)
