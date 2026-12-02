#!/usr/bin/env python3
"""Select a stratified talent sample for scaling-compatibility measurement.

The wiki cache stores one directory per page with ``metadata.json`` and the
page wikitext.  This tool reads that cache plus the local ToME source tree and
writes a reproducible manifest: one talent per (page-version bucket, scaling
family) cell, chosen deterministically so a rerun produces the same list.

Usage::

    python3 backend/tools/select_talent_scaling_sample.py \
      --wiki-root ~/code/tome-wiki-updates/talents \
      --out backend/talent_scaling/fixtures/sample-v1.json

The manifest is the input to ``extract_talent_scaling.py `` and to the
scorecard.  Generated artifacts stay private; only this list is committed.
"""

from __future__ import annotations

import argparse
import collections
import json
import os
import re
import sys
from datetime import date
from pathlib import Path
from typing import Any, Iterable

TEMPLATE_RE = re.compile(r"\{\{\s*(ct\w+|cs|csl|css|cl|gtl)\s*\|", re.I)

FAMILY_BY_TEMPLATE = {
    "cts": "scale",
    "css": "stat",
    "csl": "stat",
    "ctstd": "stat",
    "ctid": "interval",
    "ctwd": "weapon",
    "cs": "free_x",
    "cl": "free_x",
    "ctl": "limit",
    "ctmd": "damage",
    "ctpd": "damage",
    "ctspd": "damage",
    "ctstmd": "damage",
    "gtl": "level",
}

# Talents used for the first two hand reviews; keep the benchmark independent.
USED_V0 = [
    "T_ARMOUR_TRAINING",
    "T_RAMPAGE",
    "T_DANGER_SENSE",
    "T_DOOM_SPIRAL",
    "T_GNAW",
    "T_REABSORB",
    "T_ANOMALY_TEMPORAL_STORM",
    "T_DIRGE_ADEPT",
    "T_HEIGHTENED_SENSES",
    "T_IMPALE",
    "T_GRAND_ARRIVAL",
    "T_CLEAVE",
    "T_STALK",
    "T_MINOTAUR",
    "T_SPATIAL_TETHER",
    "T_TEMPORAL_HOUNDS",
    "T_SINGULARITY_ARROW",
    "T_EXPLOSIVE_SHOT",
    "T_LAST_STAND",
    "T_CUNNING_TOOLS",
    "T_BERSERKER_RAGE",
    "T_CHILL_OF_THE_TOMB",
    "T_MYSTICAL_CUNNING",
    "T_CIRCLE_OF_WARDING",
    "T_INSTILL_FEAR",
]


def version_bucket(version: str) -> str:
    if version == "none":
        return "none"
    parts = version.split(".")
    if not all(part.isdigit() for part in parts):
        return "other"
    parsed = tuple(int(part) for part in parts)
    if parsed < (1, 6):
        return "1.4-1.5"
    if parsed < (1, 7):
        return "1.6"
    if parsed < (1, 7, 5):
        return "1.7.0-1.7.4"
    return "1.7.5-1.7.6"


def page_version(page_text: str) -> str:
    match = re.search(r"game_version\s*=\s*([^\n}|]+)", page_text)
    return match.group(1).strip() if match else "none"


def family_of(templates: Iterable[str]) -> str:
    counts = collections.Counter(templates)
    dominant = counts.most_common(1)[0][0]
    return FAMILY_BY_TEMPLATE.get(dominant, "other")


def build_catalog(wiki_root: Path) -> list[dict[str, Any]]:
    catalog: list[dict[str, Any]] = []
    for metadata_path in sorted(wiki_root.glob("*/metadata.json")):
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        talent_id = metadata.get("talent_id")
        if not talent_id:
            continue
        if metadata.get("addon_id"):
            continue
        source_file = str(metadata.get("source_file") or "")
        if not source_file.startswith("game/modules/tome/"):
            continue
        if metadata.get("source_match_status") != "matched":
            continue
        page_path = metadata_path.parent / "page"
        try:
            page_text = page_path.read_text(encoding="utf-8", errors="replace")
        except FileNotFoundError:
            continue
        templates = [match.lower() for match in TEMPLATE_RE.findall(page_text)]
        if not templates:
            continue
        version = page_version(page_text)
        catalog.append(
            {
                "talent_id": talent_id,
                "page_version": version,
                "version_bucket": version_bucket(version),
                "family": family_of(templates),
                "page_title": metadata.get("wiki_title"),
                "template_count": len(templates),
                "source_file": source_file,
                "source_start_line": metadata.get("source_start_line"),
                "source_release": metadata.get("source_release"),
                "wiki_dir": metadata_path.parent.name,
            }
        )
    return catalog


def select(
    catalog: list[dict[str, Any]],
    exclude: set[str],
    per_cell: int,
) -> list[dict[str, Any]]:
    cells: dict[tuple[str, str], list[dict[str, Any]]] = collections.defaultdict(list)
    for entry in catalog:
        if entry["talent_id"] in exclude:
            continue
        release = str(entry.get("source_release") or "")
        if not (release.startswith("1.7") or release.startswith("tome-1.7")):
            continue
        cells[(entry["version_bucket"], entry["family"])].append(entry)
    chosen: list[dict[str, Any]] = []
    for key in sorted(cells):
        ranked = sorted(
            cells[key],
            key=lambda item: (-item["template_count"], item["talent_id"]),
        )
        chosen.extend(ranked[:per_cell])
    return sorted(chosen, key=lambda item: (item["version_bucket"], item["family"], item["talent_id"]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--wiki-root",
        default=os.environ.get(
            "TOME_WIKI_CACHE", "~/code/tome-wiki-updates/talents"
        ),
        help="cached wiki pages with metadata.json (default: $TOME_WIKI_CACHE)",
    )
    parser.add_argument(
        "--out",
        default="backend/talent_scaling/fixtures/sample-v1.json",
        help="manifest path",
    )
    parser.add_argument("--per-cell", type=int, default=3)
    parser.add_argument(
        "--exclude",
        default="",
        help="comma-separated extra talent ids to exclude",
    )
    args = parser.parse_args(argv)

    wiki_root = Path(args.wiki_root).expanduser()
    catalog = build_catalog(wiki_root)
    exclude = set(USED_V0)
    exclude.update(item.strip().upper() for item in args.exclude.split(",") if item.strip())
    chosen = select(catalog, exclude, args.per_cell)

    manifest = {
        "version": 1,
        "generated": date.today().isoformat(),
        "wiki_root": str(wiki_root),
        "per_cell": args.per_cell,
        "excluded": sorted(exclude),
        "talents": chosen,
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    cells = collections.Counter(
        (item["version_bucket"], item["family"]) for item in chosen
    )
    print(f"catalog {len(catalog)} pages, selected {len(chosen)} talents in {len(cells)} cells")
    for (bucket, family), count in sorted(cells.items()):
        print(f"  {bucket:15s} {family:10s} {count}")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
