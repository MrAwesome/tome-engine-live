# Phase 12 plan: generated-output follow-up polish

Status: complete, closed 2026-12-20. Follows phase 11 complete and closed at
`c3da024` in [`phase11-report.md`](phase11-report.md). Base for all phase-12
cards is the `talent-scaling-extraction` branch tip containing this plan and
board (on top of `c3da024`). Closeout report:
[`phase12-report.md`](phase12-report.md).

Board: [`phase12-tasks.md`](phase12-tasks.md). Triage:
[`phase12-triage.md`](phase12-triage.md). Unmapped backlog:
[`unmapped-backlog.md`](unmapped-backlog.md).

## Purpose

Phase 11 repaired the mapped-page output defects exposed by the first
30-page quick diff, but another fresh-eyes read of
`/tmp/opencode/phase11-quick-talents-wiki.diff` exposed three remaining
generated-side defects:

1. single engine newlines survive as `\n`, which MediaWiki collapses to a
   space instead of paragraph/line separation;
2. template-bearing arithmetic before `%` and `points` is still
   unparenthesized (the phase-11 scan covered only the earlier literal
   `Talent Level` expressions);
3. engine paragraph entries styled as italic `* item` render as
   `''* item''` pseudo-lists rather than wiki bullet lists.

This phase normalizes those outputs at the pagegen/wiki boundary. It does not
resume annotation for the unmapped backlog, edit wiki pages, publish, add
wiki templates, rerun extraction, or broaden into general formula review.
The frozen `ts5-f6` rows remain the input; all checks are renderer/projection
tests over pinned artifacts and the local read-only wiki cache at commit
`8a2b5aa4`.

## Starting point

Private frozen artifacts (gitignored):
`backend/talent_scaling/.artifacts/ts5-f6/{base-full,combined-full,overlay,base-export,combined-export}`.
Combined `phase1.jsonl` hash `79a92e66…b11e`, base hash `9209a05f…385c`.
Private current-renderer snapshot from phase 11 is at
`/tmp/opencode/phase11-current-export`; quick diff at
`/tmp/opencode/phase11-quick-talents-wiki.diff`.

| Measure | Phase-11 final / phase-12 start |
| --- | ---: |
| Mapped pages assembling | 1,303 / 1,303 |
| All-talent pagegen | 1,437 / 1,488 |
| Combined slots | 3,763 = 3263 ok / 53 no_annotation / 19 needs_manual / 0 unsupported / 342 literal / 86 variable |
| Base slots | 2,675 = 2332 ok / 21 no_annotation / 19 needs_manual / 0 unsupported / 243 literal / 60 variable |
| Base pagegen | 1,011 / 1,040 |
| Unmapped failing backlog | 51 talents / 72 blockers ([`unmapped-backlog.md`](unmapped-backlog.md)) |

Fresh-eyes defect measurements over the `1,303` mapped pages (current
renderer, not committed scanner output):

| Defect class | Measured scope | Observed examples |
| --- | ---: | --- |
| Single-newline paragraph collapse | 984 / 1,303 generated pages have adjacent nonblank lines; 768 cached pages have paragraph/`<br />` separation while generated has no blank line | `T_BLOCK`, `T_GOLEM_MOLTEN_SKIN`, `T_KINETIC_SHIELD`, `T_MEDITATION`, `T_FACELESS`, `T_WAR_HOUND` |
| Loose arithmetic before `%`/`points` | 40 mapped slots / 34 pages (32 `%` + 8 `points`), plus reviewed siblings `T_MEDITATION:0/1` | `T_GOLEM_MOLTEN_SKIN:2` `30 + {{ctspd|12|60}}%`; `T_MEDITATION:2` `5 + {{ctmd|12|30}}%`; `T_KINETIC_SHIELD:2/3` `100 - {{ctmd|40|50}} points` / `2 + {{cts|0.3|1}} points`; residual `T_DUCK_AND_DODGE:0` `15 - Raw Talent Level%` |
| Italic pseudo-lists | 104 occurrences / 6 mapped pages | `''* Air Recycler''` (blank paragraphs, not wiki list lines) on `T_MECHANICAL`, `T_CHEMISTRY`, `T_ELECTRICITY`, `T_EXPLOSIVES`, `T_SMITH`, `T_THERAPEUTICS` |

The phase-11 scans missed these because they tested only raw engine
`<p>/<span>/<ul>/<li>` tags, literal `Talent Level` arithmetic patterns, and
whitespace character classes; they did not test MediaWiki rendering semantics
for single newlines or template-bearing arithmetic.

## Scope

In scope:

- deterministic single-newline to visible wiki paragraph/line separation at
  the pagegen/wiki boundary, preserving existing paragraph blocks, lists,
  templates, placeholders, links, notes, and intentional blank-line
  separation;
- exact-id/shape-guarded parentheses for the `40` mapped loose-arithmetic
  slots, the reviewed `T_MEDITATION:0/1` siblings, and the documented phase-11
  residual `T_DUCK_AND_DODGE:0`; exact math and source provenance stay
  unchanged;
- conversion of italic `* item` engine paragraphs to contiguous wiki list
  lines (`* ''item''`) on the six affected pages, with content/templates
  preserved;
- focused regression tests, generalized defect scans, a fresh private
  30-page quick diff, full unit/projection checks, and documentation
  closeout.

Out of scope:

- the 51 unmapped failing talents in
  [`unmapped-backlog.md`](unmapped-backlog.md) (keep tracked; no page mapping,
  annotation, or creation);
- wiki page edits, publication, pushes, new templates, or template changes
  (`Template:Trap` remains the separate publication gate);
- engine extraction reruns or changes to frozen `ts5-f6` artifacts;
- prose rewriting, English copyediting, source-version stale-cache
  differences, or broad formula review beyond the measured classes above;
- general parenthesization of all source formulas that are not attached to
  `%`/units or not listed in `phase12-triage.md`.

## Decisions and rules

- **D1 — Unmapped backlog stays deferred and tracked.**
  No annotation/inference for the `51` unmapped talents / `72` blockers in
  [`unmapped-backlog.md`](unmapped-backlog.md).
- **D2 — Single newlines between nonblank generated description lines must
  not collapse silently.** Normalize them to visible wiki separation at the
  pagegen/wiki boundary: blank-line paragraph separation by default, with
  existing explicit wiki line-break/list syntax preserved. Keep
  `normalize_whitespace` / `normalize_descriptions` deterministic and
  idempotent. Do not rewrite prose or touch notes/templates/placeholders.
  `T_BLOCK`, `T_GOLEM_MOLTEN_SKIN`, `T_KINETIC_SHIELD`, `T_MEDITATION`,
  `T_FACELESS`, and `T_WAR_HOUND` are the quick-diff witness cases; the full
  mapped scan must reach `0` adjacent-nonblank-line pages (or list explicit
  reviewed exceptions).
- **D3 — Loose template arithmetic gets visible parentheses.** For the
  measured rows (all in [`phase12-triage.md`](phase12-triage.md)), wrap the
  exact existing arithmetic expression in parentheses before `%`/`points` (and
  the reviewed `T_MEDITATION:0/1` expressions) using exact-id/shape/reason
  guards. Preserve exact math, template calls, notes, and current status
  (`ok`); do not fold or rescale arguments, add templates, or guess formulas.
  Include the phase-11 residual `T_DUCK_AND_DODGE:0` (`(15 - Raw Talent
  Level)%`). Every changed row gets a source-backed test.
- **D4 — Italic pseudo-lists become wiki lists.** Convert the six pages'
  italic `* item` paragraphs (`''* item''` after phase 11) into contiguous
  wiki bullet lines with italic item text (`* ''item''`), preserving item
  order/content and templates. No prose changes and no new template.
- **D5 — Normalize only at the pagegen/wiki boundary.** Raw recorded
  descriptions, slot records, notes, and frozen artifacts remain untouched.
  Existing P11-4 whitespace and P11-5 markup guarantees remain; no raw engine
  tags/entities/tabs/trailing spaces/blank-line runs and no collapse of
  intentional paragraphs.
- **D6 — Exact-only, status/bucket preservation, private evidence.** Expected
  buckets remain combined `3,763 = 3263 ok / 53 no_annotation / 19
  needs_manual / 0 unsupported / 342 literal / 86 variable`; base `2,675 =
  2332 / 21 / 19 / 0 / 243 / 60`; mapped pagegen `1,303/1,303`; all pagegen
  `1,437/1,488`; base pagegen `1,011/1,040`. If a reviewed source route
  changes a bucket/status, record the measured delta rather than forcing old
  counts. No tracked artifacts, no engine run, no wiki edits, no push.
  Evidence goes under `/tmp/opencode/` (including the fresh quick diff);
  assumptions/report updates happen on closeout.

## Cards

All cards share `backend/test_talent_scaling.py` and/or the rendering
pipeline; execute serially in this order.

| Card | Target | Primary write set |
| --- | --- | --- |
| P12-1 | Single-newline paragraph/line-break normalization | `wikitext.py`, `pagegen.py`, `test_talent_scaling.py`, triage append |
| P12-2 | Parenthesize measured loose template arithmetic + `T_DUCK` residual | `wiki.py`, `expr.py`, `record.py`, `test_talent_scaling.py`, triage append |
| P12-3 | Convert six italic `* item` pseudo-lists to wiki lists | `wikitext.py`, `test_talent_scaling.py`, triage append |
| P12-4 | Generalized QA scans, fresh quick diff, closeout docs | allowed phase-12/closeout docs only; private `/tmp/opencode` evidence |

Acceptance commands and per-card write sets are in
[`phase12-tasks.md`](phase12-tasks.md). No engine extraction is required.

## Closeout

Phase 12 closed 2026-12-20 with P12-1 `6c4d756`, P12-2 `15bcd4f`, P12-3
`6ec4ee4`, and the P12-4 docs closeout commit ([`phase12-report.md`](phase12-report.md)).
All D6 counts are unchanged: combined `3,763 = 3263 ok / 53 no_annotation /
19 needs_manual / 0 unsupported / 342 literal / 86 variable`; base `2,675 =
2332 / 21 / 19 / 0 / 243 / 60`; mapped pagegen `1,303/1,303`; all pagegen
`1,437/1,488`; base pagegen `1,011/1,040`. Zero bucket deltas; mapped
adjacent-defect pages `984 -> 0`, simple/unreviewed loose arithmetic `40 -> 0`
(`35` pre-existing complex rows unchanged/out of scope), italic pseudo-list
`104/6 pages -> 0` with `104` bullet items preserved; fresh quick diff at
`/tmp/opencode/phase12-quick-talents-wiki.diff` changed/unchanged `27/3`.
Pinned `tome-1.7.6` is clean at `624a6732`; frozen `ts5-f6` phase-1 hashes are
unchanged; no tracked artifacts. Remaining: `51` unmapped talents / `72`
blockers in [`unmapped-backlog.md`](unmapped-backlog.md), `Template:Trap`
publication gate, and the broad parity/formula-review backlog. No next phase
board is active.
