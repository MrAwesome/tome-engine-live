"""Pure normalization helpers for generated wiki description text.

Phase 11 D5 normalizes engine output at the pagegen/wiki boundary only.  Raw
recorded descriptions, slot records, templates, placeholders, links, notes
(``notes``/``existing_notes``), and prose stay untouched.  P11-4 owns
whitespace only; the later markup card extends this module rather than adding
a second helper.
"""

from __future__ import annotations

import re

_TAB_RUN_RE = re.compile(r"\t+")


def normalize_whitespace(text: str) -> str:
    """Return deterministic, idempotent whitespace-normalized wiki text.

    - normalize CRLF and lone CR line endings to LF;
    - replace tabs with a single space (leading indentation is then stripped);
    - strip leading/trailing horizontal whitespace from every line;
    - turn indentation-only lines into blank lines;
    - collapse blank-line runs to one blank line, preserving intentional
      paragraph separation;
    - trim leading/trailing blank lines.
    """
    if not isinstance(text, str):
        raise TypeError("normalize_whitespace expects a str")
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    normalized = _TAB_RUN_RE.sub(" ", normalized)
    lines: list[str] = []
    for raw_line in normalized.split("\n"):
        line = raw_line.strip(" ")
        if line:
            lines.append(line)
        elif lines and lines[-1] != "":
            lines.append("")
    while lines and lines[-1] == "":
        lines.pop()
    return "\n".join(lines)
