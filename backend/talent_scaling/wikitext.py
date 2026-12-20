"""Pure normalization helpers for generated wiki description text.

Phase 11 D5 normalizes engine output at the pagegen/wiki boundary only.  Raw
recorded descriptions, slot records, templates, placeholders, links, notes
(``notes``/``existing_notes``), and prose stay untouched.

The module has two deterministic, idempotent stages:

``normalize_markup``
    Convert the engine's HTML-ish markup (``<p>`` paragraphs, ``<ul>/<li>``
    lists, paired ``<span>`` style wrappers, and the known HTML entities) to
    existing wiki syntax while masking templates, placeholders, links, and
    ``<noinclude>`` blocks so their text is never interpreted as markup.

``normalize_whitespace``
    P11-4 whitespace normalization plus P12-1 line-boundary normalization:
    nonblank description lines separated by a single newline become visible
    blank-line paragraphs, unless both lines are contiguous wiki list lines or
    the previous line already ends in an explicit ``<br>`` break.  P12-3
    italic ``''* item''`` pseudo-list lines become bullet lines ``* ''item''``
    and consecutive entries coalesce into one contiguous wiki list.

``normalize_description``
    Both stages in order; ``pagegen`` calls this once at the description
    boundary.

``link_talent_symbols``
    Phase 13 explicit map from resolved-slot talent symbols to wiki links.
    Applied only to resolved slot text in ``pagegen._render``; raw prose,
    templates, links, placeholders, notes, and ``<noinclude>`` blocks are
    never rewritten.
"""

from __future__ import annotations

import re

_TAB_RUN_RE = re.compile(r"\t+")

# HTML entities observed in the engine's recorded descriptions.  Keep this an
# explicit map so unknown entities are not silently rewritten.
_ENTITY_MAP = {
    "&hellip;": "\u2026",
    "&mdash;": "\u2014",
    "&lt;": "<",
    "&gt;": ">",
}
_ENTITY_RE = re.compile("|".join(re.escape(key) for key in _ENTITY_MAP))

_NOINCLUDE_RE = re.compile(r"<noinclude\b[^>]*>.*?</noinclude\s*>", re.I | re.S)
_SLOT_RE = re.compile(r"#slot\{[^{}]*\}")
_TAG_RE = re.compile(r"<(/?)([A-Za-z][A-Za-z0-9]*)([^>]*)>", re.S)
_ATTR_RE = re.compile(
    r"""([A-Za-z_:][-A-Za-z0-9_:.]*)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'=<>`]+))"""
)
_HEX_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
_NAMED_COLOR_RE = re.compile(r"^[A-Za-z]+$")
_MASK_RE = re.compile(r"\x01WIKI(\d+)\x02")
_BLOCK_TAGS = frozenset({"p", "ul", "li"})
_ENGINE_TAGS = frozenset({"p", "ul", "li", "span"})
_BLOCK_TEXT_SEP = "\n\n"
_WIKI_LIST_LINE_RE = re.compile(r"^[*#:;]")
_EXPLICIT_BR_END_RE = re.compile(r"<br\s*/?>$", re.I)

# Phase 13 D1: explicit resolved-slot talent symbols and their pinned wiki
# titles (metadata.json ``wiki_title`` from the pinned wiki cache).  Only these
# exact symbols are linked; no general talent-name or prose matching.
TALENT_SYMBOL_TITLES = {
    "Extension": "Extension (talent)",
    "Resilience": "Resilience (talent)",
}
_TALENT_SYMBOL_RE = re.compile(
    r"(?<![A-Za-z0-9_])("
    + "|".join(re.escape(symbol) for symbol in sorted(TALENT_SYMBOL_TITLES))
    + r")(?![A-Za-z0-9_])"
)


def link_talent_symbols(text: str) -> str:
    """Link mapped resolved-slot talent symbols deterministically.

    Templates, links, placeholders, and ``<noinclude>`` blocks are masked
    while whole-word mapped symbols are replaced with ``[[Title|Symbol]]``
    and then restored verbatim.  Unmapped symbols, substrings inside longer
    words, and already-linked text stay unchanged, so repeated calls are
    idempotent.
    """
    if not isinstance(text, str):
        raise TypeError("link_talent_symbols expects a str")
    masked, store = _mask_protected(text)

    def replace(match: re.Match[str]) -> str:
        symbol = match.group(1)
        return f"[[{TALENT_SYMBOL_TITLES[symbol]}|{symbol}]]"

    linked = _TALENT_SYMBOL_RE.sub(replace, masked)
    return _restore_protected(linked, store)


def _keeps_single_line_break(previous: str, current: str) -> bool:
    """Return whether an adjacent nonblank line boundary stays a single newline.

    Contiguous wiki list lines (``*``/``#``/``:``/``;``) form one list block and
    an explicit trailing ``<br>`` already supplies visible separation.  Every
    other nonblank-line boundary becomes a paragraph blank line because
    MediaWiki collapses a lone newline to whitespace.
    """
    if _WIKI_LIST_LINE_RE.match(previous) and _WIKI_LIST_LINE_RE.match(current):
        return True
    return bool(_EXPLICIT_BR_END_RE.search(previous))


def _italic_pseudo_list_item(text: str) -> str | None:
    """Return the item text of an italic ``''* item''`` pseudo-list paragraph.

    Engine source paragraphs styled as ``<span style="font-style: italic">* item
    </span>`` render as ``''* item''``.  Only an exact italic wrapper whose
    content starts with the bullet marker ``* `` and has non-empty item text is
    converted; any other markup (bold/italic combinations, color-wrapped text,
    plain prose with a leading ``*``, empty items) fails closed unchanged.
    """
    stripped = text.strip(" \t")
    if not stripped or "\n" in stripped or "\r" in stripped:
        return None
    if not stripped.startswith("''") or not stripped.endswith("''"):
        return None
    if stripped.startswith("'''"):
        return None
    inner = stripped[2:-2]
    if not inner.startswith("* "):
        return None
    item = inner[2:]
    if not item.strip():
        return None
    return item


def normalize_whitespace(text: str) -> str:
    """Return deterministic, idempotent whitespace-normalized wiki text.

    - normalize CRLF and lone CR line endings to LF;
    - replace tabs with a single space (leading indentation is then stripped);
    - strip leading/trailing horizontal whitespace from every line;
    - turn indentation-only lines into blank lines;
    - convert a single newline between adjacent nonblank lines into a
      blank-line paragraph, preserving contiguous wiki list lines and existing
      explicit ``<br>`` line breaks;
    - collapse blank-line runs to one blank line, preserving intentional
      paragraph separation;
    - trim leading/trailing blank lines;
    - mask templates, placeholders, links, and ``<noinclude>`` blocks while
      splitting lines so their contents (including multiline constructs) are
      restored verbatim.
    """
    if not isinstance(text, str):
        raise TypeError("normalize_whitespace expects a str")
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    masked, store = _mask_protected(normalized)
    masked = _TAB_RUN_RE.sub(" ", masked)
    lines: list[str] = []
    previous_nonblank_pseudo = False
    for raw_line in masked.split("\n"):
        line = raw_line.strip(" ")
        if not line:
            if lines and lines[-1] != "":
                lines.append("")
            continue
        pseudo_item = _italic_pseudo_list_item(line)
        if pseudo_item is not None:
            line = f"* ''{pseudo_item}''"
            if (
                lines
                and lines[-1] == ""
                and previous_nonblank_pseudo
                and len(lines) >= 2
            ):
                lines.pop()
        if lines and lines[-1] != "" and not _keeps_single_line_break(
            lines[-1], line
        ):
            lines.append("")
        lines.append(line)
        previous_nonblank_pseudo = pseudo_item is not None
    while lines and lines[-1] == "":
        lines.pop()
    restored = _restore_protected("\n".join(lines), store)
    return restored


def _mask_balanced(text: str, opener: str, closer: str, store: list[str]) -> str:
    """Replace balanced ``opener``/``closer`` regions with inert tokens."""
    width = len(opener)
    out: list[str] = []
    index = 0
    length = len(text)
    while index < length:
        start = text.find(opener, index)
        if start < 0:
            out.append(text[index:])
            break
        out.append(text[index:start])
        depth = 1
        cursor = start + width
        while cursor < length and depth:
            next_open = text.find(opener, cursor)
            next_close = text.find(closer, cursor)
            if next_close < 0:
                break
            if 0 <= next_open < next_close:
                depth += 1
                cursor = next_open + width
            else:
                depth -= 1
                cursor = next_close + width
        if depth:
            # Unbalanced opener: preserve it literally rather than guessing.
            out.append(text[start:])
            break
        store.append(text[start:cursor])
        out.append(f"\x01WIKI{len(store) - 1}\x02")
        index = cursor
    return "".join(out)


def _mask_protected(text: str) -> tuple[str, list[str]]:
    """Mask templates, links, placeholders, and noinclude blocks."""
    store: list[str] = []

    def mask_match(match: re.Match[str]) -> str:
        store.append(match.group(0))
        return f"\x01WIKI{len(store) - 1}\x02"

    masked = _NOINCLUDE_RE.sub(mask_match, text)
    masked = _mask_balanced(masked, "{{", "}}", store)
    masked = _mask_balanced(masked, "[[", "]]", store)
    masked = _SLOT_RE.sub(mask_match, masked)
    return masked, store


def _restore_protected(text: str, store: list[str]) -> str:
    restored = text
    # Later masks can wrap earlier masks; restore in LIFO order.
    for index in range(len(store) - 1, -1, -1):
        restored = restored.replace(f"\x01WIKI{index}\x02", store[index])
    return restored


def _parse_attrs(raw: str) -> dict[str, str]:
    attrs: dict[str, str] = {}
    for match in _ATTR_RE.finditer(raw):
        name = match.group(1).lower()
        value = match.group(2)
        if value is None:
            value = match.group(3)
        if value is None:
            value = match.group(4) or ""
        attrs[name] = value
    return attrs


def _style_frame(attrs: dict[str, str]) -> tuple[str, str]:
    """Return the wiki prefix/suffix for one engine ``<span>`` wrapper.

    Engine style spans come as a styled outer span plus a duplicate
    ``tstr-*`` class wrapper; the class wrapper carries no style of its own and
    is stripped (empty frame).  Unsupported or malformed style values fall
    back to an empty frame rather than guessing a color.
    """
    style = attrs.get("style") or ""
    color: str | None = None
    italic = False
    bold = False
    for declaration in style.split(";"):
        if ":" not in declaration:
            continue
        name, value = declaration.split(":", 1)
        name = name.strip().lower()
        value = value.strip()
        lowered = value.lower()
        if name == "color":
            if _HEX_COLOR_RE.match(value) or _NAMED_COLOR_RE.match(value):
                color = value
        elif name == "font-style" and lowered in ("italic", "oblique"):
            italic = True
        elif name == "font-weight":
            if lowered in ("bold", "bolder"):
                bold = True
            elif lowered.isdigit() and int(lowered) >= 600:
                bold = True

    prefix = ""
    suffix = ""
    if color is not None:
        prefix += f"{{{{color|{color}|"
        suffix = "}}" + suffix
    if bold:
        prefix += "'''"
        suffix = "'''" + suffix
    if italic:
        prefix += "''"
        suffix = "''" + suffix
    return prefix, suffix


def _spans_balanced(tokens: list[tuple]) -> bool:
    depth = 0
    for token in tokens:
        if token[1] != "span":
            continue
        if token[0] == "open":
            depth += 1
        elif token[0] == "close":
            depth -= 1
            if depth < 0:
                return False
    return depth == 0


def _render_inline(tokens: list[tuple]) -> str:
    balanced = _spans_balanced(tokens)
    out: list[str] = []
    stack: list[str] = []
    for token in tokens:
        kind = token[0]
        if kind == "text":
            out.append(token[1])
        elif token[1] == "span":
            if not balanced:
                # Malformed/unbalanced span block: strip every wrapper without
                # inventing or auto-closing formatting.
                continue
            if kind == "open":
                prefix, suffix = _style_frame(token[2])
                out.append(prefix)
                stack.append(suffix)
            elif kind == "close":
                out.append(stack.pop())
        # Block tags inside inline content are transparent.
    return "".join(out)


def _tokenize(masked: str) -> list[tuple]:
    tokens: list[tuple] = []
    position = 0
    for match in _TAG_RE.finditer(masked):
        if match.start() > position:
            tokens.append(("text", masked[position : match.start()]))
        closing = bool(match.group(1))
        name = match.group(2).lower()
        if name not in _ENGINE_TAGS:
            # Unknown tags (including decoded ``<x>``) stay literal text so
            # normalization is idempotent and unresolved-marker guards can see
            # them.
            tokens.append(("text", match.group(0)))
        elif closing:
            tokens.append(("close", name))
        else:
            tokens.append(("open", name, _parse_attrs(match.group(3))))
        position = match.end()
    if position < len(masked):
        tokens.append(("text", masked[position:]))
    return tokens


def _parse_list(tokens: list[tuple], position: int) -> tuple[list[list[tuple]], int]:
    """Parse ``<ul>`` items, supporting nested lists inside ``<li>``."""
    items: list[list[tuple]] = []
    length = len(tokens)
    while position < length:
        token = tokens[position]
        if token[0] == "close" and token[1] == "ul":
            return items, position + 1
        if token[0] == "open" and token[1] == "li":
            position += 1
            parts: list[tuple] = []
            inline: list[tuple] = []
            while position < length:
                current = tokens[position]
                if current[0] == "close" and current[1] == "li":
                    position += 1
                    break
                if current[0] == "open" and current[1] == "ul":
                    if inline:
                        parts.append(("inline", inline))
                        inline = []
                    nested, position = _parse_list(tokens, position + 1)
                    parts.append(("list", nested))
                    continue
                if current[0] == "close" and current[1] == "ul":
                    # Unclosed item at list end; stop before the outer closer.
                    break
                if current[0] == "open" and current[1] == "li":
                    # A sibling item means this item was not explicitly closed.
                    if inline:
                        parts.append(("inline", inline))
                        inline = []
                    parts.append(("inline", []))
                    break
                inline.append(current)
                position += 1
            if inline:
                parts.append(("inline", inline))
            items.append(parts)
            continue
        position += 1
    return items, position


def _render_list(items: list[list[tuple]], depth: int) -> list[str]:
    lines: list[str] = []
    marker = "*" * depth
    for parts in items:
        inline: list[tuple] = []
        emitted = False
        for kind, value in parts:
            if kind == "inline":
                inline.extend(value)
            else:
                if inline:
                    text = _render_inline(inline).strip()
                    if text:
                        lines.append(f"{marker}{text}")
                        emitted = True
                    inline = []
                lines.extend(_render_list(value, depth + 1))
                emitted = True
        if inline:
            text = _render_inline(inline).strip()
            if text:
                lines.append(f"{marker}{text}")
                emitted = True
        if not emitted:
            lines.append(marker)
    return lines


def normalize_markup(text: str) -> str:
    """Convert observed engine markup to existing wiki syntax.

    Deterministic and idempotent.  Protected templates, placeholders, links,
    and ``<noinclude>`` blocks are masked before parsing and restored
    verbatim.  Paragraph blocks become single blank-line-separated blocks;
    lists become ``*`` lines; paired style spans become ``{{color|...}}``,
    ``'''bold'''`` and ``''italic''``; known entities become literal
    characters.  Entities are decoded before tag tokenization so decoded tags
    are handled in the same pass and normalization stays idempotent; unknown
    tags such as ``<x>`` stay literal text for upstream fail-closed guards.
    A block with unbalanced span tags strips every span wrapper (no
    auto-closing or guessed formatting) rather than leaking raw tags.
    """
    if not isinstance(text, str):
        raise TypeError("normalize_markup expects a str")
    masked, store = _mask_protected(text)
    decoded = _ENTITY_RE.sub(lambda m: _ENTITY_MAP[m.group(0)], masked)
    tokens = _tokenize(decoded)

    blocks: list[tuple[bool, str]] = []
    position = 0
    length = len(tokens)

    def flush_inline(inline: list[tuple]) -> None:
        if not inline:
            return
        rendered = _render_inline(inline)
        if not rendered.strip():
            return
        pseudo_item = _italic_pseudo_list_item(rendered)
        if pseudo_item is not None:
            blocks.append((True, f"* ''{pseudo_item}''"))
        else:
            blocks.append((False, rendered))

    while position < length:
        token = tokens[position]
        if token[0] == "open" and token[1] == "p":
            position += 1
            inline: list[tuple] = []
            while position < length:
                current = tokens[position]
                if current[0] == "close" and current[1] == "p":
                    position += 1
                    break
                inline.append(current)
                position += 1
            flush_inline(inline)
            continue
        if token[0] == "open" and token[1] == "ul":
            items, position = _parse_list(tokens, position + 1)
            lines = _render_list(items, 1)
            if lines:
                blocks.append((False, "\n".join(lines)))
            continue
        if token[0] == "open" and token[1] == "li":
            items, position = _parse_list(tokens, position)
            lines = _render_list(items, 1)
            if lines:
                blocks.append((False, "\n".join(lines)))
            continue
        if token[0] == "close" and token[1] in _BLOCK_TAGS:
            position += 1
            continue

        inline = []
        while position < length:
            current = tokens[position]
            if current[0] == "open" and current[1] in _BLOCK_TAGS:
                break
            if current[0] == "close" and current[1] in _BLOCK_TAGS:
                break
            inline.append(current)
            position += 1
        flush_inline(inline)

    parts: list[str] = []
    for index, (is_pseudo_list, text) in enumerate(blocks):
        if index:
            previous_is_pseudo_list = blocks[index - 1][0]
            parts.append(
                "\n"
                if is_pseudo_list and previous_is_pseudo_list
                else _BLOCK_TEXT_SEP
            )
        parts.append(text)
    converted = "".join(parts)
    return _restore_protected(converted, store)


def normalize_description(text: str) -> str:
    """Apply engine markup conversion and whitespace normalization."""
    if not isinstance(text, str):
        raise TypeError("normalize_description expects a str")
    return normalize_whitespace(normalize_markup(text))
