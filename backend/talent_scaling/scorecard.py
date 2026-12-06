#!/usr/bin/env python3
"""Measure how many slots the exporter resolves without human input.

The unit of measurement is a *scaling slot*: a numeric span in a talent
description that is not a constant.  A slot is:

- ``ok`` — a complete fragment was produced (no free-text field);
- ``needs_manual`` — a fragment exists but one field is missing (``x``,
  mastery);
- ``unsupported`` — the call was recognised but cannot be expressed;
- ``sampled`` — the displayed value did not correlate with a recorded call.

``assumed_static`` slots are excluded from the denominator: they are constant
text such as "5 turns" and need no template.  ``conditional`` slots are also
excluded: their numeric span only appears outside the canonical baseline
description, so the page has no clause to annotate.

The page-match column is a sanity check, not a score: the cached wiki page may
predate the 1.7.6 source.  It compares the template name and parameters,
ignoring percent placement and treating ``<x>`` as a wildcard.
"""

from __future__ import annotations

import collections
import json
import re
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

TEMPLATE_RE = re.compile(r"\{\{([^{}|]+)\|([^{}]*)\}\}")
SCALING_TEMPLATES = {
    "cts",
    "ctl",
    "cl",
    "cs",
    "css",
    "csl",
    "ctid",
    "ctmd",
    "ctpd",
    "ctspd",
    "ctstmd",
    "ctstd",
    "ctwd",
    "gtl",
}
DESC_RE = re.compile(r"\|\s*desc\s*=(.*?)\n\}\}", re.S)


def normalize_param(value: str) -> str:
    text = value.strip().replace(",", ".").replace("%", "")
    try:
        text = f"{float(text):.6f}".rstrip("0").rstrip(".")
    except ValueError:
        pass
    return text


def fragment_template(fragment: str | None) -> tuple[str, list[str]] | None:
    if not fragment:
        return None
    match = TEMPLATE_RE.search(fragment)
    if not match:
        return None
    return (
        match.group(1).strip().lower(),
        [normalize_param(item) for item in match.group(2).split("|")],
    )


def page_templates(page_text: str) -> collections.Counter:
    desc = DESC_RE.search(page_text)
    body = desc.group(1) if desc else page_text
    available: collections.Counter = collections.Counter()
    for match in TEMPLATE_RE.finditer(body):
        name = match.group(1).strip().lower()
        if name not in SCALING_TEMPLATES:
            continue
        params = tuple(normalize_param(item) for item in match.group(2).split("|"))
        available[(name, params)] += 1
    return available


def templates_match(
    ours: tuple[str, Sequence[str]], page: tuple[str, Sequence[str]]
) -> bool:
    if ours[0] != page[0] or len(ours[1]) != len(page[1]):
        return False
    return all(
        left == "<x>" or right == "<x>" or left == right
        for left, right in zip(ours[1], page[1])
    )


def _slot_bucket(slot: Mapping[str, Any]) -> str:
    status = slot.get("status")
    if status == "ok":
        return "ok"
    if status == "needs_manual":
        return "needs_manual"
    if status == "unsupported":
        return "unsupported"
    if status == "no_annotation":
        if slot.get("reason") == "assumed_static":
            return "static"
        if slot.get("reason") == "conditional_fragment":
            return "conditional"
        return "sampled"
    return "sampled"


def build_report(
    export_dir: Path,
    manifest: Mapping[str, Any],
    wiki_root: Path,
) -> dict[str, Any]:
    talents = json.loads((export_dir / "talents.json").read_text(encoding="utf-8"))
    slots = json.loads((export_dir / "slots.json").read_text(encoding="utf-8"))
    entries = {item["talent_id"]: item for item in manifest["talents"]}

    totals: collections.Counter = collections.Counter()
    by_family: dict[str, collections.Counter] = collections.defaultdict(
        collections.Counter
    )
    by_version: dict[str, collections.Counter] = collections.defaultdict(
        collections.Counter
    )
    rows: list[dict[str, Any]] = []

    for talent_id, record in sorted(talents.items()):
        meta = entries.get(talent_id, {})
        family = meta.get("family", "unknown")
        version = meta.get("version_bucket", "unknown")
        page_dir = meta.get("wiki_dir")

        page_text = ""
        if page_dir:
            try:
                page_text = (wiki_root / page_dir / "page").read_text(
                    encoding="utf-8", errors="replace"
                )
            except FileNotFoundError:
                page_text = ""
        available = page_templates(page_text)
        page_match = 0
        page_ok = 0

        talent_totals: collections.Counter = collections.Counter()
        for slot_id in record["slots"]:
            slot = slots.get(slot_id) or {}
            bucket = _slot_bucket(slot)
            talent_totals[bucket] += 1
            if bucket == "ok":
                page_ok += 1
                ours = fragment_template(slot.get("fragment"))
                if ours is not None:
                    for candidate, count in list(available.items()):
                        if count and templates_match(ours, candidate):
                            available[candidate] -= 1
                            page_match += 1
                            break

        scaling = (
            talent_totals["ok"]
            + talent_totals["needs_manual"]
            + talent_totals["unsupported"]
            + talent_totals["sampled"]
        )
        clean = scaling > 0 and talent_totals["ok"] == scaling
        row = {
            "talent_id": talent_id,
            "page_version": meta.get("page_version", "unknown"),
            "version_bucket": version,
            "family": family,
            "slots": sum(talent_totals.values()),
            "static": talent_totals["static"],
            "scaling": scaling,
            "ok": talent_totals["ok"],
            "needs_manual": talent_totals["needs_manual"],
            "unsupported": talent_totals["unsupported"],
            "sampled": talent_totals["sampled"],
            "conditional": talent_totals["conditional"],
            "page_ok": page_ok,
            "page_match": page_match,
            "complete": clean,
        }
        rows.append(row)
        for bucket in ("slots", "static", "scaling", "ok", "needs_manual", "unsupported", "sampled", "conditional"):
            totals[bucket] += row[bucket]
        by_family[family].update(talent_totals)
        by_version[version].update(talent_totals)
        if clean:
            totals["clean_talents"] += 1

    totals["talents"] = len(rows)
    totals["page_match"] = sum(row["page_match"] for row in rows)
    totals["page_ok"] = sum(row["page_ok"] for row in rows)

    def summary(counter: collections.Counter, name: str) -> dict[str, Any]:
        scaling = (
            counter["ok"]
            + counter["needs_manual"]
            + counter["unsupported"]
            + counter["sampled"]
        )
        return {
            "name": name,
            "scaling": scaling,
            "ok": counter["ok"],
            "needs_manual": counter["needs_manual"],
            "unsupported": counter["unsupported"],
            "sampled": counter["sampled"],
            "static": counter["static"],
            "conditional": counter["conditional"],
            "percent": round(100.0 * counter["ok"] / scaling, 1) if scaling else 0.0,
        }

    return {
        "totals": {
            "talents": totals["talents"],
            "clean_talents": totals["clean_talents"],
            "slots": totals["slots"],
            "static": totals["static"],
            "scaling": totals["scaling"],
            "ok": totals["ok"],
            "needs_manual": totals["needs_manual"],
            "unsupported": totals["unsupported"],
            "sampled": totals["sampled"],
            "conditional": totals["conditional"],
            "percent": round(100.0 * totals["ok"] / totals["scaling"], 1)
            if totals["scaling"]
            else 0.0,
            "page_match": totals["page_match"],
            "page_ok": totals["page_ok"],
            "page_percent": round(100.0 * totals["page_match"] / totals["page_ok"], 1)
            if totals["page_ok"]
            else 0.0,
        },
        "by_family": [summary(counter, name) for name, counter in sorted(by_family.items())],
        "by_version": [
            summary(counter, name) for name, counter in sorted(by_version.items())
        ],
        "talents": rows,
    }


def render_markdown(report: Mapping[str, Any], manifest: Mapping[str, Any]) -> str:
    totals = report["totals"]
    lines = [
        "# Scaling sample scorecard",
        "",
        f"Sample: {manifest.get('version')} · {totals['talents']} talents · "
        f"{totals['scaling']} scaling slots ({totals['static']} static, "
        f"{totals['conditional']} conditional excluded)",
        "",
        "## Totals",
        "",
        "| Measure | Value |",
        "| --- | --- |",
        f"| Complete fragments | {totals['ok']} / {totals['scaling']} ({totals['percent']}%) |",
        f"| Fully resolved talents | {totals['clean_talents']} / {totals['talents']} |",
        f"| Needs manual field | {totals['needs_manual']} |",
        f"| Unsupported | {totals['unsupported']} |",
        f"| Sampled / unidentified | {totals['sampled']} |",
        f"| Conditional fragments | {totals['conditional']} |",
        f"| Page-exact complete fragments | {totals['page_match']} / {totals['page_ok']} "
        f"({totals['page_percent']}%) |",
        "",
        "## By family",
        "",
        "| Family | Scaling | Complete | Manual | Unsupported | Sampled | Conditional | % |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for row in report["by_family"]:
        lines.append(
            f"| {row['name']} | {row['scaling']} | {row['ok']} | {row['needs_manual']} | "
            f"{row['unsupported']} | {row['sampled']} | {row['conditional']} | {row['percent']}% |"
        )
    lines.extend(
        [
            "",
            "## By page version",
            "",
            "| Version | Scaling | Complete | Manual | Unsupported | Sampled | Conditional | % |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for row in report["by_version"]:
        lines.append(
            f"| {row['name']} | {row['scaling']} | {row['ok']} | {row['needs_manual']} | "
            f"{row['unsupported']} | {row['sampled']} | {row['conditional']} | {row['percent']}% |"
        )
    lines.extend(
        [
            "",
            "## Talents",
            "",
            "| Talent | Version | Family | Scaling | Complete | Page match |",
            "| --- | --- | --- | ---: | ---: | ---: |",
        ]
    )
    for row in report["talents"]:
        marker = "yes" if row["complete"] else "no"
        lines.append(
            f"| {row['talent_id']} | {row['page_version']} | {row['family']} | "
            f"{row['scaling']} | {row['ok']}/{row['scaling']} ({marker}) | "
            f"{row['page_match']}/{row['page_ok']} |"
        )
    lines.append("")
    return "\n".join(lines)


def write_report(report: Mapping[str, Any], manifest: Mapping[str, Any], out_dir: Path) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / "scorecard.json"
    md_path = out_dir / "scorecard.md"
    json_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    md_path.write_text(render_markdown(report, manifest) + "\n", encoding="utf-8")
    return json_path, md_path


def load_manifest(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))
