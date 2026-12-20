# Phase 13 plan: resolved-slot talent symbol links

Status: complete, closed 2026-12-20. Follows phase 12 complete and closed at
`b3eefbf` in [`phase12-report.md`](phase12-report.md). Base for all phase-13
cards is the `talent-scaling-extraction` branch tip containing this plan and
board (on top of `b3eefbf`). Closeout report:
[`phase13-report.md`](phase13-report.md).

Board: [`phase13-tasks.md`](phase13-tasks.md). Triage:
[`phase13-triage.md`](phase13-triage.md). Unmapped backlog:
[`unmapped-backlog.md`](unmapped-backlog.md).

## Purpose

The generated descriptions currently leave two helper symbols that are actual
talent names as bare text: `Extension` and `Resilience`. In the wiki-formatted
description they should render as links to the corresponding talent pages:

```text
[[Extension (talent)|Extension]]
[[Resilience (talent)|Resilience]]
```

The page titles come from the pinned wiki-cache metadata (`wiki_title`); both
pages currently exist. This phase applies the link conversion only to
**resolved slot text** at the pagegen boundary, so formula symbols are linked
while raw description prose stays untouched. In particular, `T_STONE_FORTRESS`
prose `"Resilience of the Dwarves"` must remain plain text and must not link to
the Resilience talent.

Phases 1-12 produced frozen annotations and repaired mapped-page output. This
phase adds only display links in generated descriptions; it does not annotate
the unmapped backlog, edit wiki pages, publish, add templates, rerun the
engine, or broaden into general talent-name/prose linking.

## Starting point

Private frozen artifacts (gitignored):
`backend/talent_scaling/.artifacts/ts5-f6/{combined-full,base-full,overlay,base-export,combined-export}`.
Combined `phase1.jsonl` hash `79a92e66…b11e`, base hash `9209a05f…385c`.
Phase-12 snapshot: `/tmp/opencode/phase12-current-export`; pinned wiki cache
snapshot: `/tmp/opencode/phase12-wiki-cache-8a2b5aa4/talents` from read-only
commit `8a2b5aa4`.

| Measure | Phase-12 final / phase-13 start |
| --- | ---: |
| Mapped pages assembling | 1,303 / 1,303 |
| All-talent pagegen | 1,437 / 1,488 |
| Combined slots | 3,763 = 3263 ok / 53 no_annotation / 19 needs_manual / 0 unsupported / 342 literal / 86 variable |
| Base slots | 2,675 = 2332 ok / 21 no_annotation / 19 needs_manual / 0 unsupported / 243 literal / 60 variable |
| Base pagegen | 1,011 / 1,040 |
| Mapped generated desc pages containing wiki links | 0 |
| Unmapped failing backlog | 51 talents / 72 blockers ([`unmapped-backlog.md`](unmapped-backlog.md)) |

Measured affected scope over the mapped pages:

| Symbol | Slots | Occurrences | Mapped pages | Wiki title | Link form |
| --- | ---: | ---: | ---: | --- | --- |
| `Extension` | 37 | 37 | 34 | `Extension (talent)` | `[[Extension (talent)|Extension]]` |
| `Resilience` | 10 | 10 | 10 | `Resilience (talent)` | `[[Resilience (talent)|Resilience]]` |
| **Total** | **47** | **47** | **44** | | |

`T_STONE_FORTRESS` has one additional bare `Resilience` occurrence in raw
description prose (`Resilience of the Dwarves`); it is not a slot and is
excluded from linking. Both target wiki pages exist in the pinned cache
snapshot.

## Scope

In scope:

- an explicit, deterministic symbol → wiki-title map for the current
  resolved-slot talent symbols (`Extension`, `Resilience`);
- a boundary helper that masks protected templates/links/placeholders/
  `<noinclude>` blocks, replaces whole-word mapped symbols with
  `[[Title|Symbol]]`, and restores protected text verbatim;
- call the helper only on resolved slot text in `pagegen._render` (before
  `wikitext.normalize_description`), leaving raw descriptions, slot records,
  notes, `existing_notes`, and prose untouched;
- focused pinned tests for the affected pages/symbols, protected constructs,
  false-positive prose exclusion, idempotence/determinism, and raw-record
  immutability;
- measured link/scan evidence and closeout documentation.

Out of scope:

- automatic linking of arbitrary talent names, common words, prose mentions,
  or the `T_STONE_FORTRESS` `"Resilience of the Dwarves"` phrase;
- linking non-talent symbols (`PM`, `Range`, `Talent Level`, stats, etc.) or
  creating/editing wiki pages/templates;
- the `51` unmapped talents / `72` blockers in
  [`unmapped-backlog.md`](unmapped-backlog.md), publication, `Template:Trap`,
  or general page-parity/formula review.

## Decisions and rules

- **D1 — Explicit symbol map only, current two symbols.** Map `Extension` to
  page title `Extension (talent)` and `Resilience` to `Resilience (talent)`,
  emitting `[[Extension (talent)|Extension]]` and
  `[[Resilience (talent)|Resilience]]`. Titles are verified from pinned cache
  `metadata.json` (`wiki_title`). Unmapped symbols and substrings inside
  longer words stay unchanged; no guessing or mass talent-name matching.
- **D2 — Resolved slot text only.** Apply linking in `pagegen._render` to each
  resolved slot's text before insertion into the description. Never apply to
  the raw description template/prose, notes, existing notes, or recorded
  artifacts. `T_STONE_FORTRESS` `"Resilience of the Dwarves"` must remain bare.
- **D3 — Protect wiki constructs and stay idempotent.** Mask templates, links,
  placeholders, and `<noinclude>` blocks while replacing whole-word symbols;
  restore verbatim. Already-linked output and normalization calls remain
  deterministic/idempotent. Existing P12-1 newline and P11-5 markup guarantees
  remain intact.
- **D4 — Preserve records, buckets, and counts.** Raw slot fragments/records,
  notes, statuses, and frozen artifacts remain unchanged. Expected D6 counts
  remain combined `3,763 = 3263 ok / 53 no_annotation / 19 needs_manual / 0
  unsupported / 342 literal / 86 variable`; base `2,675 = 2332 / 21 / 19 / 0 /
  243 / 60`; mapped pagegen `1,303/1,303`; all pagegen `1,437/1,488`; base
  pagegen `1,011/1,040`. Record any measured delta rather than forcing counts.
- **D5 — Private evidence; no publication.** No wiki edits, engine run,
  tracked artifacts, or pushes. Only reviewed docs and tests are committed.

## Cards

One implementation card, then independent QA/reviewer and orchestrator
closeout evidence. All writes stay within the card's allowed set.

| Card | Target | Primary write set |
| --- | --- | --- |
| P13-1 | Link resolved-slot talent symbols `Extension` / `Resilience` | `pagegen.py`, `wikitext.py`, `test_talent_scaling.py`, triage append |
| P13-2 | QA/evidence and closeout documentation | docs only + private `/tmp/opencode` evidence |

Acceptance details are in [`phase13-tasks.md`](phase13-tasks.md).
