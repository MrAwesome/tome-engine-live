#!/usr/bin/env python3
"""Generate ``docs/interesting-statistics.md`` from builder fixtures.

The report is derived entirely from generated data:

* ``frontend/fixtures/catalog.json`` — categories, talents, prodigies,
  optional categories, permanent items/actions.
* ``backend/data/category_masteries.json`` — authoritative common masteries.

Usage::

    python3 backend/scan_stats.py
    python3 backend/scan_stats.py --check

``--check`` renders the report in memory and exits non-zero when the checked-in
file differs. The default command rewrites the file with LF line endings.

Standard library only, like the rest of ``backend/``. No engine or worker is
needed. All collections are sorted and no run timestamp is emitted, so rerunning
the command produces byte-identical output.
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Iterable

import data_version

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CATALOG = REPO_ROOT / "frontend" / "fixtures" / "catalog.json"
DEFAULT_MASTERIES = REPO_ROOT / "backend" / "data" / "category_masteries.json"
DEFAULT_OUTPUT = REPO_ROOT / "docs" / "interesting-statistics.md"

MARKUP_RE = re.compile(r"#(?:\{[a-z_]+\}|[A-Za-z_]+)#")
MISSING = "\u2014"


class Report:
    """Accumulates table helpers and deterministic warnings."""

    def __init__(self) -> None:
        self.warnings: set[str] = set()

    def warn(self, message: str) -> None:
        self.warnings.add(message)

    def sorted_warnings(self) -> list[str]:
        return sorted(self.warnings)


def md_cell(value: Any) -> str:
    """Return a single-line table cell with pipe characters escaped."""
    text = str(value).replace("\r\n", " ").replace("\r", " ").replace("\n", " ")
    return text.replace("|", "\\|").strip()


def code(value: Any) -> str:
    """Return a Markdown code span for an identifier."""
    text = str(value).replace("`", "'")
    return f"`{text}`"


def display_name(value: Any) -> str:
    """Strip engine colour markup from a display name, keeping the text."""
    return MARKUP_RE.sub("", str(value)).strip()


def table(headers: Iterable[str], rows: Iterable[Iterable[Any]]) -> str:
    header_cells = [md_cell(header) for header in headers]
    lines = [
        "| " + " | ".join(header_cells) + " |",
        "| " + " | ".join("---" for _ in header_cells) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(md_cell(cell) for cell in row) + " |")
    return "\n".join(lines)


def fmt_mastery(value: float) -> str:
    if abs(value - round(value)) < 1e-9:
        return f"{value:.1f}"
    text = f"{value:.4f}".rstrip("0").rstrip(".")
    return text or "0"


def fmt_mean(values: list[int]) -> str:
    if not values:
        return "0.00"
    return f"{statistics.fmean(values):.2f}"


def fmt_median(values: list[int]) -> str:
    if not values:
        return "0"
    value = statistics.median(values)
    if abs(value - round(value)) < 1e-9:
        return str(int(round(value)))
    return f"{value:.1f}"


def read_json(path: Path, report: Report, label: str) -> dict[str, Any]:
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise SystemExit(f"error: cannot read {label} ({path}): {exc}") from exc
    try:
        value = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise SystemExit(
            f"error: invalid JSON in {label} ({path}): {exc.msg} "
            f"(line {exc.lineno}, column {exc.colno})"
        ) from exc
    if not isinstance(value, dict):
        report.warn(f"{label}: top-level value is not an object; ignored")
        return {}
    return value


def as_list(value: Any, report: Report, label: str) -> list[Any]:
    if value is None:
        return []
    if not isinstance(value, list):
        report.warn(f"{label}: expected an array; ignored")
        return []
    return value


def as_dict(value: Any, report: Report, label: str) -> dict[str, Any]:
    if value is None:
        return {}
    if not isinstance(value, dict):
        report.warn(f"{label}: expected an object; ignored")
        return {}
    return value


def numeric_values(value: Any, report: Report, label: str) -> list[float]:
    if not isinstance(value, list):
        report.warn(f"{label}: expected an array of numbers; ignored")
        return []
    values: list[float] = []
    for index, item in enumerate(value):
        if isinstance(item, bool) or not isinstance(item, (int, float)):
            report.warn(f"{label}[{index}]: expected a number; ignored")
            continue
        values.append(float(item))
    return values


def campaign_label(campaigns: list[str]) -> str:
    return ", ".join(campaigns) if campaigns else MISSING


def build_report(
    catalog_path: Path,
    masteries_path: Path,
) -> tuple[str, list[str]]:
    report = Report()
    catalog = read_json(catalog_path, report, "catalog")
    masteries_doc = read_json(masteries_path, report, "category_masteries")

    # -- catalog collections -------------------------------------------------
    campaigns = [
        item
        for item in as_list(catalog.get("campaigns"), report, "catalog.campaigns")
        if isinstance(item, dict)
    ]
    campaign_ids = sorted(
        {str(item["id"]) for item in campaigns if isinstance(item.get("id"), str)}
    )
    if not campaign_ids:
        report.warn("catalog.campaigns: no campaign ids found")

    categories_raw = [
        item
        for item in as_list(catalog.get("categories"), report, "catalog.categories")
        if isinstance(item, dict)
    ]
    categories_by_id: dict[str, dict[str, Any]] = {}
    for category in categories_raw:
        category_id = category.get("id")
        if not isinstance(category_id, str) or not category_id:
            report.warn("catalog.categories: entry without a string id; ignored")
            continue
        if category_id in categories_by_id:
            report.warn(f"catalog.categories: duplicate category id {category_id}")
            continue
        categories_by_id[category_id] = category

    talents_raw = [
        item
        for item in as_list(catalog.get("talents"), report, "catalog.talents")
        if isinstance(item, dict)
    ]
    talent_ids = {
        str(item["id"])
        for item in talents_raw
        if isinstance(item.get("id"), str)
    }
    for item in talents_raw:
        if not isinstance(item.get("id"), str):
            report.warn("catalog.talents: entry without a string id; ignored")

    prodigies_raw = [
        item
        for item in as_list(catalog.get("prodigies"), report, "catalog.prodigies")
        if isinstance(item, dict)
    ]
    prodigies = [item for item in prodigies_raw if isinstance(item.get("id"), str)]
    if len(prodigies) != len(prodigies_raw):
        report.warn("catalog.prodigies: entries without a string id; ignored")

    # -- optional category metadata (from the generated catalog) --------------
    optional_by_id: dict[str, dict[str, Any]] = {}

    def add_optional(entries: list[Any], label: str) -> None:
        for index, entry in enumerate(entries):
            if not isinstance(entry, dict):
                report.warn(f"{label}[{index}]: expected an object; ignored")
                continue
            category_id = entry.get("id")
            if not isinstance(category_id, str) or not category_id:
                report.warn(f"{label}[{index}]: missing string id; ignored")
                continue
            source = entry.get("source")
            if not isinstance(source, str) or not source:
                report.warn(f"{label}.{category_id}: missing source; ignored")
                source = ""
            raw_campaigns = entry.get("campaigns")
            campaigns_value: list[str] = []
            if not isinstance(raw_campaigns, list):
                report.warn(f"{label}.{category_id}: missing campaigns; ignored")
            else:
                for campaign in raw_campaigns:
                    if not isinstance(campaign, str):
                        report.warn(
                            f"{label}.{category_id}: non-string campaign; ignored"
                        )
                        continue
                    if campaign not in campaign_ids:
                        report.warn(
                            f"{label}.{category_id}: unknown campaign {campaign!r}"
                        )
                        continue
                    campaigns_value.append(campaign)
            normalized = {
                "id": category_id,
                "source": source,
                "campaigns": sorted(set(campaigns_value)),
            }
            existing = optional_by_id.get(category_id)
            if existing is None:
                optional_by_id[category_id] = normalized
            elif (
                existing["source"] != normalized["source"]
                or existing["campaigns"] != normalized["campaigns"]
            ):
                report.warn(
                    f"optional category {category_id}: duplicate entry differs"
                )

    add_optional(
        as_list(catalog.get("optionalCategories"), report, "catalog.optionalCategories"),
        "catalog.optionalCategories",
    )

    for category_id in sorted(optional_by_id):
        if category_id not in categories_by_id:
            report.warn(
                f"optional category {category_id}: not present in catalog categories"
            )

    def campaigns_for(category_id: str) -> list[str]:
        optional = optional_by_id.get(category_id)
        if optional is not None:
            return list(optional["campaigns"])
        if category_id not in categories_by_id:
            return list(campaign_ids)
        return list(campaign_ids)

    # -- category masteries --------------------------------------------------
    masteries_raw = as_dict(
        masteries_doc.get("masteries"), report, "category_masteries.masteries"
    )
    for category_id in sorted(masteries_raw):
        if category_id not in categories_by_id:
            report.warn(
                f"category_masteries.{category_id}: not present in catalog categories"
            )

    category_masteries: dict[str, list[float]] = {}
    mastery_from_map = 0
    mastery_from_catalog = 0
    mastery_missing = 0
    for category_id in sorted(categories_by_id):
        category = categories_by_id[category_id]
        values: list[float] = []
        source = "unresolved"
        if category_id in masteries_raw:
            values = numeric_values(
                masteries_raw[category_id],
                report,
                f"category_masteries.{category_id}",
            )
            if values:
                source = "category_masteries"
        if not values:
            values = numeric_values(
                category.get("commonMasteries"),
                report,
                f"catalog.categories.{category_id}.commonMasteries",
            )
            if values:
                source = "catalog.commonMasteries"
        if source == "category_masteries":
            mastery_from_map += 1
        elif source == "catalog.commonMasteries":
            mastery_from_catalog += 1
        else:
            mastery_missing += 1
            report.warn(
                f"category {category_id}: no mastery values in category_masteries or catalog"
            )
        category_masteries[category_id] = sorted(set(values))

    # -- category sizes and validation --------------------------------------
    category_sizes: dict[str, int] = {}
    category_talents: dict[str, list[str]] = {}
    for category_id in sorted(categories_by_id):
        category = categories_by_id[category_id]
        raw_ids = as_list(
            category.get("talentIds"),
            report,
            f"catalog.categories.{category_id}.talentIds",
        )
        ids = []
        for talent_id in raw_ids:
            if not isinstance(talent_id, str) or not talent_id:
                report.warn(
                    f"catalog.categories.{category_id}.talentIds: non-string id; ignored"
                )
                continue
            ids.append(talent_id)
            if talent_id not in talent_ids:
                report.warn(
                    f"category {category_id}: unknown talent id {talent_id}"
                )
        unique_ids = sorted(set(ids))
        if len(unique_ids) != len(ids):
            report.warn(f"category {category_id}: duplicate talent ids")
        category_talents[category_id] = unique_ids
        category_sizes[category_id] = len(unique_ids)

    # -- category counts by type --------------------------------------------
    type_counts: dict[str, dict[str, Any]] = {}
    for category_id in sorted(categories_by_id):
        category = categories_by_id[category_id]
        category_type = category.get("type")
        if not isinstance(category_type, str) or not category_type:
            category_type = "unknown"
            report.warn(f"category {category_id}: missing type; counted as unknown")
        generic_value = category.get("generic")
        if not isinstance(generic_value, bool):
            report.warn(f"category {category_id}: missing boolean generic")
            generic_value = False
        bucket = type_counts.setdefault(
            category_type,
            {"categories": 0, "class": 0, "generic": 0, "talents": 0, "sources": set()},
        )
        bucket["categories"] += 1
        bucket["class" if not generic_value else "generic"] += 1
        bucket["talents"] += category_sizes[category_id]
        for kind in as_list(
            category.get("sourceKinds"),
            report,
            f"catalog.categories.{category_id}.sourceKinds",
        ):
            if isinstance(kind, str) and kind:
                bucket["sources"].add(kind)
            else:
                report.warn(
                    f"catalog.categories.{category_id}.sourceKinds: non-string value; ignored"
                )

    category_count_rows = []
    for category_type in sorted(type_counts):
        bucket = type_counts[category_type]
        category_count_rows.append(
            [
                category_type,
                bucket["categories"],
                bucket["class"],
                bucket["generic"],
                bucket["talents"],
                ", ".join(sorted(bucket["sources"])) or MISSING,
            ]
        )
    total_categories = sum(bucket["categories"] for bucket in type_counts.values())
    total_class = sum(bucket["class"] for bucket in type_counts.values())
    total_generic = sum(bucket["generic"] for bucket in type_counts.values())
    total_talents_in_categories = sum(
        bucket["talents"] for bucket in type_counts.values()
    )
    category_count_rows.append(
        [
            "**Total**",
            total_categories,
            total_class,
            total_generic,
            total_talents_in_categories,
            MISSING,
        ]
    )

    # -- mastery distribution ------------------------------------------------
    groups: list[tuple[str, set[str]]] = [
        ("all", set(categories_by_id)),
        (
            "class",
            {
                category_id
                for category_id in categories_by_id
                if categories_by_id[category_id].get("generic") is False
            },
        ),
        (
            "generic",
            {
                category_id
                for category_id in categories_by_id
                if categories_by_id[category_id].get("generic") is True
            },
        ),
    ]
    for campaign in campaign_ids:
        groups.append(
            (
                campaign,
                {
                    category_id
                    for category_id in categories_by_id
                    if campaign in campaigns_for(category_id)
                },
            )
        )

    mastery_values = sorted(
        {
            mastery
            for values in category_masteries.values()
            for mastery in values
        }
    )
    mastery_rows = []
    for mastery in mastery_values:
        row = [fmt_mastery(mastery)]
        for _, members in groups:
            row.append(
                sum(
                    1
                    for category_id in members
                    if mastery in category_masteries.get(category_id, [])
                )
            )
        mastery_rows.append(row)
    mastery_headers = ["Mastery"] + [
        f"{label} ({len(members)})" for label, members in groups
    ]

    # -- category sizes ------------------------------------------------------
    all_sizes = [category_sizes[category_id] for category_id in sorted(category_sizes)]
    bucket_counts = Counter()
    for size in all_sizes:
        if size == 0:
            bucket_counts["0"] += 1
        elif size <= 3:
            bucket_counts["1-3"] += 1
        elif size == 4:
            bucket_counts["4"] += 1
        elif size == 5:
            bucket_counts["5"] += 1
        elif size <= 8:
            bucket_counts["6-8"] += 1
        else:
            bucket_counts["9+"] += 1
    size_bucket_order = ["0", "1-3", "4", "5", "6-8", "9+"]
    size_bucket_rows = [
        [bucket, bucket_counts[bucket]]
        for bucket in size_bucket_order
        if bucket_counts[bucket] or bucket == "0"
    ]
    size_bucket_rows.append(["**Total**", len(all_sizes)])

    size_type_rows = []
    for category_type in sorted(type_counts):
        ids = [
            category_id
            for category_id in sorted(categories_by_id)
            if (categories_by_id[category_id].get("type") or "unknown") == category_type
        ]
        sizes = [category_sizes[category_id] for category_id in ids]
        size_type_rows.append(
            [
                category_type,
                len(ids),
                sum(sizes),
                fmt_mean(sizes),
                fmt_median(sizes),
                min(sizes) if sizes else 0,
                max(sizes) if sizes else 0,
            ]
        )

    largest_rows = []
    largest = sorted(
        categories_by_id,
        key=lambda category_id: (-category_sizes[category_id], category_id),
    )[:10]
    for category_id in largest:
        category = categories_by_id[category_id]
        category_type = category.get("type")
        category_type = category_type if isinstance(category_type, str) else "unknown"
        generic_value = category.get("generic")
        kind = "generic" if generic_value is True else "class"
        largest_rows.append(
            [
                code(category_id),
                category_type,
                kind,
                campaign_label(campaigns_for(category_id)),
                category_sizes[category_id],
            ]
        )

    # -- optional sources ----------------------------------------------------
    optional_source_counts: dict[str, dict[str, Any]] = {}
    optional_rows = []
    for category_id in sorted(optional_by_id):
        entry = optional_by_id[category_id]
        source = entry["source"] or "unknown"
        bucket = optional_source_counts.setdefault(
            source,
            {"categories": 0, "campaigns": Counter()},
        )
        bucket["categories"] += 1
        for campaign in entry["campaigns"]:
            bucket["campaigns"][campaign] += 1

        category = categories_by_id.get(category_id)
        if category is None:
            talent_count = MISSING
            mastery_text = MISSING
        else:
            talent_count = category_sizes.get(category_id, 0)
            values = category_masteries.get(category_id, [])
            mastery_text = ", ".join(fmt_mastery(value) for value in values) or MISSING
        optional_rows.append(
            [
                code(category_id),
                source,
                campaign_label(entry["campaigns"]),
                talent_count,
                mastery_text,
            ]
        )

    optional_source_rows = []
    for source in sorted(optional_source_counts):
        bucket = optional_source_counts[source]
        optional_source_rows.append(
            [
                source,
                bucket["categories"],
                *[bucket["campaigns"].get(campaign, 0) for campaign in campaign_ids],
            ]
        )

    # -- prodigies -----------------------------------------------------------
    prodigy_category_counts: dict[str, dict[str, Any]] = {}
    prodigy_rows = []
    for prodigy in sorted(prodigies, key=lambda item: str(item.get("id"))):
        prodigy_id = str(prodigy["id"])
        category_id = prodigy.get("categoryId")
        category_id = category_id if isinstance(category_id, str) else ""
        if not category_id:
            report.warn(f"prodigy {prodigy_id}: missing categoryId")
        elif category_id not in categories_by_id:
            report.warn(f"prodigy {prodigy_id}: unknown category {category_id}")

        granted_talents = sorted(
            {
                str(talent_id)
                for talent_id in as_list(
                    prodigy.get("grantedTalents"),
                    report,
                    f"catalog.prodigies.{prodigy_id}.grantedTalents",
                )
                if isinstance(talent_id, str) and talent_id
            }
        )
        granted_categories = sorted(
            {
                str(granted_id)
                for granted_id in as_list(
                    prodigy.get("grantedCategories"),
                    report,
                    f"catalog.prodigies.{prodigy_id}.grantedCategories",
                )
                if isinstance(granted_id, str) and granted_id
            }
        )
        for talent_id in granted_talents:
            if talent_id not in talent_ids:
                report.warn(
                    f"prodigy {prodigy_id}: granted talent {talent_id} not in catalog"
                )
        for granted_id in granted_categories:
            if granted_id not in categories_by_id:
                report.warn(
                    f"prodigy {prodigy_id}: granted category {granted_id} not in catalog"
                )

        bucket = prodigy_category_counts.setdefault(
            category_id or "unknown",
            {"count": 0, "grantedTalents": 0, "grantedCategories": 0},
        )
        bucket["count"] += 1
        bucket["grantedTalents"] += len(granted_talents)
        bucket["grantedCategories"] += len(granted_categories)

        prodigy_rows.append(
            [
                display_name(prodigy.get("name", prodigy_id)) or code(prodigy_id),
                code(category_id) if category_id else MISSING,
                campaign_label(campaigns_for(category_id)) if category_id else MISSING,
                ", ".join(code(talent_id) for talent_id in granted_talents) or MISSING,
                ", ".join(code(category_id) for category_id in granted_categories)
                or MISSING,
            ]
        )

    prodigy_category_rows = []
    for category_id in sorted(prodigy_category_counts):
        bucket = prodigy_category_counts[category_id]
        prodigy_category_rows.append(
            [
                code(category_id),
                campaign_label(campaigns_for(category_id)) if category_id != "unknown" else MISSING,
                bucket["count"],
                bucket["grantedTalents"],
                bucket["grantedCategories"],
            ]
        )

    # -- catalog inventory ---------------------------------------------------
    races = [
        item
        for item in as_list(catalog.get("races"), report, "catalog.races")
        if isinstance(item, dict)
    ]
    classes = [
        item
        for item in as_list(catalog.get("classes"), report, "catalog.classes")
        if isinstance(item, dict)
    ]
    subraces = sum(
        len(as_list(race.get("subraces"), report, "catalog.races.subraces"))
        for race in races
    )
    subclasses = sum(
        len(as_list(item.get("subclasses"), report, "catalog.classes.subclasses"))
        for item in classes
    )
    permanent_items = as_list(
        catalog.get("permanentItems"), report, "catalog.permanentItems"
    )
    permanent_actions = as_list(
        catalog.get("permanentActions"), report, "catalog.permanentActions"
    )
    inventory_rows = [
        ["Campaigns", len(campaign_ids)],
        ["Races", len(races)],
        ["Subraces", subraces],
        ["Classes", len(classes)],
        ["Subclasses", subclasses],
        ["Categories", len(categories_by_id)],
        ["Talents", len(talent_ids)],
        ["Prodigies", len(prodigies)],
        ["Optional categories", len(optional_by_id)],
        ["Permanent items", len(permanent_items)],
        ["Permanent actions", len(permanent_actions)],
    ]

    # -- document ------------------------------------------------------------
    lines: list[str] = []
    lines.append("# Interesting statistics")
    lines.append("")
    lines.append(
        "Generated by `python3 backend/scan_stats.py`. Do not edit this file by hand; "
        "rerun the generator instead."
    )
    lines.append("")
    lines.append("## Sources")
    lines.append("")
    lines.append(
        table(
            ["Input", "Purpose"],
            [
                [code("frontend/fixtures/catalog.json"), "Categories, talents, prodigies, optional sources"],
                [code("backend/data/category_masteries.json"), "Common category masteries"],
            ],
        )
    )
    lines.append("")
    lines.append(
        f"Engine `{catalog.get('engine', {}).get('version', 'unknown') if isinstance(catalog.get('engine'), dict) else 'unknown'}`; "
        f"DLCs: {', '.join(sorted(str(dlc) for dlc in (catalog.get('engine', {}).get('dlcs', []) if isinstance(catalog.get('engine'), dict) else []))) or MISSING}."
    )
    lines.append(
        f"Mastery sources: {mastery_from_map} categories from `category_masteries.json`, "
        f"{mastery_from_catalog} from `catalog.commonMasteries`, "
        f"{mastery_missing} unresolved."
    )
    lines.append(
        "Names have engine colour markup removed for display; identifiers are raw."
    )
    lines.append("")

    lines.append("## Catalog inventory")
    lines.append("")
    lines.append(table(["Item", "Count"], inventory_rows))
    lines.append("")

    lines.append("## Category counts")
    lines.append("")
    lines.append(
        "Class means `generic: false`; generic means `generic: true`. "
        "Talents counts talent entries, not unique talents."
    )
    lines.append("")
    lines.append(
        table(
            ["Type", "Categories", "Class", "Generic", "Talents", "Source kinds"],
            category_count_rows,
        )
    )
    lines.append("")

    lines.append("## Mastery distribution")
    lines.append("")
    lines.append(
        "Each row counts categories that list that common mastery. Campaign columns "
        "count categories available in that campaign: optional categories use their "
        "declared campaign list, all other categories are available everywhere."
    )
    lines.append("")
    lines.append(table(mastery_headers, mastery_rows))
    lines.append("")

    lines.append("## Category sizes")
    lines.append("")
    lines.append(table(["Talents in category", "Categories"], size_bucket_rows))
    lines.append("")
    lines.append(
        table(
            ["Type", "Categories", "Talents", "Mean", "Median", "Min", "Max"],
            size_type_rows,
        )
    )
    lines.append("")
    lines.append("Largest categories, tie-broken by category id:")
    lines.append("")
    lines.append(
        table(
            ["Category", "Type", "Class/Generic", "Campaigns", "Talents"],
            largest_rows,
        )
    )
    lines.append("")

    lines.append("## Optional sources")
    lines.append("")
    lines.append(
        table(
            ["Source", "Categories", *campaign_ids],
            optional_source_rows,
        )
    )
    lines.append("")
    lines.append(table(
        ["Category", "Source", "Campaigns", "Talents", "Masteries"],
        optional_rows,
    ))
    lines.append("")

    lines.append("## Prodigies")
    lines.append("")
    lines.append(
        f"{len(prodigies)} prodigies across {len(prodigy_category_counts)} prodigy categories."
    )
    lines.append("")
    lines.append(
        table(
            [
                "Prodigy category",
                "Campaigns",
                "Prodigies",
                "Granted talents",
                "Granted categories",
            ],
            prodigy_category_rows,
        )
    )
    lines.append("")
    lines.append(
        table(
            ["Prodigy", "Category", "Campaigns", "Granted talents", "Granted categories"],
            prodigy_rows,
        )
    )
    lines.append("")

    lines.append("## Warnings")
    lines.append("")
    warnings = report.sorted_warnings()
    if warnings:
        for warning in warnings:
            lines.append(f"- {warning}")
    else:
        lines.append("None.")
    lines.append("")

    return "\n".join(lines), warnings


def relative_to_repo(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(REPO_ROOT))
    except ValueError:
        return str(path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--catalog",
        type=Path,
        default=DEFAULT_CATALOG,
        help="catalog fixture (default: frontend/fixtures/catalog.json)",
    )
    parser.add_argument(
        "--masteries",
        type=Path,
        default=DEFAULT_MASTERIES,
        help="category masteries data (default: backend/data/category_masteries.json)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help="Markdown output (default: docs/interesting-statistics.md)",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="exit non-zero if the output file differs from a fresh render",
    )
    args = parser.parse_args(argv)

    text, warnings = build_report(args.catalog, args.masteries)
    payload = text.encode("utf-8")

    if not args.check:
        data_version.ensure_output_allowed(
            "scan_stats",
            data_version.catalog_engine_version(args.catalog),
            [args.output],
            [DEFAULT_OUTPUT],
        )

    if args.check:
        try:
            existing = args.output.read_bytes()
        except OSError as exc:
            print(f"error: cannot read {args.output}: {exc}", file=sys.stderr)
            return 1
        if existing != payload:
            print(
                f"FAIL: {relative_to_repo(args.output)} is stale; "
                "rerun python3 backend/scan_stats.py",
                file=sys.stderr,
            )
            return 1
        print(f"OK: {relative_to_repo(args.output)} is up to date")
        return 0

    try:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_bytes(payload)
    except OSError as exc:
        print(f"error: cannot write {args.output}: {exc}", file=sys.stderr)
        return 1

    print(
        f"wrote {relative_to_repo(args.output)} "
        f"({len(warnings)} warning(s))"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
