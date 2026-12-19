# Phase 12 closeout report

Status: complete, closed 2026-12-20. Phase 12 repaired generated-wiki
follow-up output defects over the frozen `ts5-f6` artifacts. No engine
extraction was rerun; no wiki page was edited, no artifact was tracked, and
nothing was published or pushed.

Board: [`phase12-tasks.md`](phase12-tasks.md). Plan:
[`phase12-plan.md`](phase12-plan.md). Triage:
[`phase12-triage.md`](phase12-triage.md). Unmapped backlog:
[`unmapped-backlog.md`](unmapped-backlog.md).

Phase-12 QA/evidence used the pinned read-only wiki-cache commit `8a2b5aa4`
extracted to `/tmp/opencode/phase12-wiki-cache-8a2b5aa4/talents`. The working
cache at `/home/glenn/code/tome-wiki-updates` was dirty and externally advanced
to `80b40850`; it was not modified, reset, or cleaned.

## Measured baseline and final state

Combined projection over the frozen `ts5-f6` `combined-full` rows with the
`ts5-f6` `overlay` source root; base projection uses the same renderer with the
pinned `tome-1.7.6` source root. No engine run.

| Measure | Phase-11 final / phase-12 start | Phase-12 final |
| --- | ---: | ---: |
| Combined slots | 3,763 | **3,763** |
| Combined buckets | 3263 ok / 53 no_annotation / 19 needs_manual / 0 unsupported / 342 literal / 86 variable | **3263 ok / 53 no_annotation / 19 needs_manual / 0 unsupported / 342 literal / 86 variable** |
| Base slots | 2,675 | **2,675** |
| Base buckets | 2332 ok / 21 no_annotation / 19 needs_manual / 0 unsupported / 243 literal / 60 variable | **2332 ok / 21 no_annotation / 19 needs_manual / 0 unsupported / 243 literal / 60 variable** |
| Mapped pages assembling | 1,303/1,303 | **1,303/1,303** |
| All-talent pagegen | 1,437/1,488 | **1,437/1,488** |
| Base pagegen | 1,011/1,040 | **1,011/1,040** |
| Unmapped failing backlog | 51 talents / 72 blockers | **51 talents / 72 blockers** (deferred, tracked) |

Bucket deltas are zero and totals reconcile:

- **Combined vs phase 11:** `ok 3263→3263 (0)`, `literal 342→342 (0)`,
  `variable 86→86 (0)`, `no_annotation 53→53 (0)`, `needs_manual 19→19 (0)`,
  `unsupported 0→0 (0)`; total delta `0`.
- **Base vs phase 11:** `ok 2332→2332 (0)`, `literal 243→243 (0)`,
  `variable 60→60 (0)`, `no_annotation 21→21 (0)`, `needs_manual 19→19 (0)`,
  `unsupported 0→0 (0)`; total delta `0`.

All phase-12 changes are boundary-only rendering/parenthesization routes over
the frozen rows; no slot status or bucket moved. The final measured counts
match decision D6 exactly.

## Merged cards and fixes

Phase-12 card commits are on the branch history (progress docs `c21fb94`,
`f80a3fa`, `7bf3d7b`; P12-4 is this docs closeout commit):

| Card | Commit(s) | Result |
| --- | --- | --- |
| P12-1 line/paragraph normalization | `6c4d756` | Boundary-only `wikitext.normalize_whitespace` converts adjacent nonblank generated description lines separated by a single newline to blank-line paragraphs while preserving contiguous wiki list lines and an explicit trailing `<br>`; templates/placeholders/links/`<noinclude>` masked during line splitting and restored verbatim; raw records/notes unchanged; mapped adjacent-defect pages `984 -> 0`; buckets/pagegen unchanged; 934 tests OK (6 skipped). |
| P12-2 loose-arithmetic parentheses | `15bcd4f` | Exact-id/status/call/args/transform/fragment/template/rounding-guarded `SOURCE_REVIEWED_LOOSE_PARENTHESES` wraps all `42` reviewed rows (the `40` measured simple/template arithmetic slots plus reviewed `T_MEDITATION:0/1`, including `T_DUCK_AND_DODGE:0` and `T_HAYMAKER:2/3`); only rendered fragments gain outer parentheses, preserving math/templates/args/rounding/provenance/notes/status; simple/unreviewed loose-arithmetic scan `40 -> 0`; `35` pre-existing complex multi-op/function/template-product rows unchanged and out of scope; buckets/pagegen unchanged; 939 tests OK (6 skipped). |
| P12-3 italic pseudo-lists | `6ec4ee4` | Exact italic `''* item''` pseudo-list paragraphs convert to contiguous wiki bullet lines `* ''item''` while preserving item order/text, protected templates/links/placeholders/`<noinclude>`, entities, paragraph separation, notes, and raw records; non-exact/empty/bold/colored shapes fail closed unchanged; mapped `''* ` hits `104` items / `6` pages -> `0`; buckets/pagegen unchanged; 943 tests OK (6 skipped). |
| P12-4 QA, evidence, and closeout | this docs commit | Full suite/projections/generalized scans/fresh quick diff below; docs closeout only; no code, test, fixture, artifact, or wiki change. |

## Decisions actually taken

- **D1 — Unmapped backlog stays deferred and tracked.** The `51` failing
  talents / `72` blockers in [`unmapped-backlog.md`](unmapped-backlog.md) were
  not annotated, inferred, or page-mapped.
- **D2 — Single newlines between nonblank generated lines get visible wiki
  separation.** `wikitext.normalize_whitespace` converts nonblank line
  boundaries to blank-line paragraphs while preserving contiguous wiki list
  lines and explicit `<br>` breaks; templates/placeholders/links/notes and
  intentional paragraph blocks stay intact. Idempotent and deterministic.
- **D3 — Exact reviewed loose arithmetic is parenthesized.** The `42` reviewed
  rows (measured `32` `%` + `8` `points` slots plus `T_MEDITATION:0/1`;
  including the `T_DUCK_AND_DODGE:0` residual) wrap their exact existing
  expression; exact guards fail closed on foreign ids/shapes/reasons. No
  argument folding, rescaling, new templates, or guessed formulas. The `35`
  pre-existing complex multi-op/function/template-product rows are unchanged
  and out of scope.
- **D4 — Italic `* item` pseudo-lists become wiki lists.** The six affected
  pages' `104` items convert to contiguous `* ''item''` lines, preserving item
  text/order and templates; no prose edits and no new template.
- **D5 — Normalize only at the pagegen/wiki boundary.** Raw recorded
  descriptions, slot records, notes, `existing_notes`, and frozen artifacts
  stay untouched. P11-4/P11-5 whitespace/markup guarantees remain; no raw
  engine tags/entities/tabs/trailing spaces/blank-line runs and no collapsing
  of intentional paragraphs.
- **D6 — Exact-only, status/bucket preservation, private evidence.** Counts
  match the expected combined/base buckets and pagegen totals above; private
  evidence is under `/tmp/opencode/`; no tracked artifacts, engine run, wiki
  edit, publication, or push.

## Defect scans before and after

Baseline counts are from phase-12 triage / phase-11 final over the `1,303`
mapped rendered descriptions; after counts are measured by P12-4 over the
current renderer and frozen `ts5-f6` rows with the pinned `8a2b5aa4` cache
snapshot (`/tmp/opencode/phase12-measure.py`,
`/tmp/opencode/phase12-scans.log`).

| Defect scan | Before (phase-12 start) | After (phase-12 final) |
| --- | ---: | ---: |
| Adjacent nonblank-line defect pages | `984/1,303` | **0** |
| Allowed contiguous-list/`<br>` exception pairs | `16` pages / `67` pairs (P12-1) | **22 pages / 165 pairs** (`16`/`67` pre-existing + `6` P12-3 bullet-list pages / `98` pairs) |
| Italic `''* ` pseudo-list occurrences / pages | `104` / `6` | **0 / 0**; six pages' contiguous bullet lists preserve `104` items (`T_MECHANICAL` 14, `T_CHEMISTRY` 13, `T_ELECTRICITY` 16, `T_EXPLOSIVES` 19, `T_SMITH` 25, `T_THERAPEUTICS` 17) |
| Loose arithmetic slot-aware simple/unreviewed before `%`/`points` | `40` (`39` number/template + `1` pure arithmetic; `32` `%` + `8` `points` slots; `42` reviewed incl `T_MEDITATION:0/1`) | **0** |
| Pre-existing complex multi-op/function/template-product rows | `35` | **35 unchanged / out of scope** (same slots/fragments) |
| Raw engine `<p>/<span>/<ul>/<li>` tags | phase-11 final 0 | **0** (0 pages with any raw HTML tag) |
| Known/any engine entities (`&hellip;`, `&mdash;`, `&lt;`, `&gt;`) | phase-11 final 0 | **0 / 0** |
| Tabs / CR / blank-line runs | phase-11 final 0 / 0 / 0 | **0 / 0 / 0** |
| Non-idempotent mapped descriptions | phase-11 final 0 | **0** |
| `#slot{` placeholders / unresolved `<x>` | phase-11 final 0 / 0 | **0 / 0** |
| Trailing / leading / outer whitespace | phase-11 final 0 / 0 / 0 | **0 / 0 / 0** |
| Baseline `error!` text leak | phase-11 final 0 | **0** |
| Non-canonical `ctwd` dispositions | `22/22` phase-11 dispositions | **22/22 dispositions; only approved fractional `T_FIERY_GRASP:1` `{{ctwd|65|139.5}}`** |

Preservation over the `1,303` mapped descriptions: `1,244` pages carry
templates (`{{...}}`) preserved; `1,106` have paragraph separation; `88` pages
carry `115` aggregate slot notes matching used slots (including `text_slots`);
`11` pages preserve cached `existing_notes` verbatim with zero note/existing-
notes mismatches. Raw desc-text regex counts are reported separately from the
slot-aware P12-2 scan: a naive simple-shape unparenthesized regex finds `15`
occurrences on `14` pages (parenthesized-included regex `17`/`16`) because it
matches sub-spans of the `35` pre-existing complex rows and the pre-existing
literal+slot `5 + {{ctl|50|15|40}}%` on `T_OSMOSIS_SHIELD`; the authoritative
slot-aware P12-2 simple/unreviewed scan is `0` (complex `35` unchanged).

## Quick diff evidence

Fresh private diff: `/tmp/opencode/phase12-quick-talents-wiki.diff`
(22,572 bytes; sha256 `8ca46c515c7baf4efd0f780a36746bb587ecc1c8f0814486aa4b6bbe0b241efd`),
built from the current-renderer snapshot `/tmp/opencode/phase12-current-export`
over frozen `combined-full` with the overlay against the pinned `8a2b5aa4`
cache snapshot. Selection convention is unchanged: seed `20261218`, `10` each
from `1.7.6` / `no-version` / `outdated` mapped pages (pools `270` / `461` /
`572`).

| Quick-diff measure | Phase-11 diff | Phase-12 diff |
| --- | ---: | ---: |
| Selected pages changed / unchanged | 28 / 2 | **27 / 3** |
| `1.7.6` bucket changed / unchanged | 8 / 2 | **8 / 2** |
| `no-version` bucket changed / unchanged | 10 / 0 | **10 / 0** |
| `outdated` bucket changed / unchanged | 10 / 0 | **9 / 1** |
| Generated-side adjacent nonblank-line defect pages / pairs | 19 / 45 | **0 / 0** |
| Generated-side italic `''* ` hits / pages | 14 / 1 | **0 / 0** |
| Generated-side raw tags / entities / tabs / `error!` / fractional `ctwd` | 0 / 0 / 0 / 0 / 0 | **0 / 0 / 0 / 0 / 0** |

Selected IDs (`bucket:T_ID`):
`1.7.6:T_SAVAGE_HUNTER`, `1.7.6:T_ANOMALY_WORMHOLE`,
`1.7.6:T_MAGNETIC_INVERSION`, `1.7.6:T_MECHANICAL`, `1.7.6:T_BLOCK`,
`1.7.6:T_MEDIC_TURRET`, `1.7.6:T_STEAMGUN_TURRET`,
`1.7.6:T_TAKE_A_BITE`, `1.7.6:T_FACELESS`, `1.7.6:T_LUCENT_WRATH`,
`no-version:T_GOLEM_MOLTEN_SKIN`, `no-version:T_KINETIC_SHIELD`,
`no-version:T_WAR_HOUND`, `no-version:T_HAYMAKER`, `no-version:T_SPIDER`,
`no-version:T_DESTROY_MAGIC`, `no-version:T_TEMPEST`,
`no-version:T_MINOTAUR`, `no-version:T_AETHER_BREACH`,
`no-version:T_CHROMATIC_FURY`, `outdated:T_LIFE_TAP`,
`outdated:T_MATTER_IS_ENERGY`, `outdated:T_ELEMENTAL_DISCORD`,
`outdated:T_MEDITATION`, `outdated:T_SEARING_LIGHT`, `outdated:T_ICE_CLAW`,
`outdated:T_STOP`, `outdated:T_NATURE_S_DEFIANCE`,
`outdated:T_FLYING_GRAPPLE`, `outdated:T_DECAYING_GUTS`.

`T_FLYING_GRAPPLE` moved `changed -> unchanged` as phase-12 cleanup brought the
generated description onto the cached text; the other selected witness pages
(`T_BLOCK`, `T_GOLEM_MOLTEN_SKIN`, `T_KINETIC_SHIELD`, `T_MEDITATION`,
`T_FACELESS`, `T_WAR_HOUND`, `T_HAYMAKER`, `T_MECHANICAL`,
`T_STEAMGUN_TURRET`) show the reviewed line-break, parentheses, and bullet-list
forms, with remaining changes being documented stale-cache/source-version
differences rather than defects.

## Tests, measurements, and clean checks

Commands run in the phase-12 worktree; no engine run:

```sh
python3 -m unittest discover -s backend -p 'test_*.py'
# Ran 943 tests in 8.289s; OK (skipped=6)

python3 -m unittest discover -s backend -p 'test_talent_scaling.py'
# Ran 768 tests in 6.748s; OK (skipped=3)
```

Frozen projection evidence (`/tmp/opencode/phase12-build-export.py`,
`/tmp/opencode/phase12-combined.log`, `/tmp/opencode/phase12-base.log`; current
snapshot `/tmp/opencode/phase12-current-export`):

```text
combined: talents 1488 slots 3763 buckets {'literal': 342, 'needs_manual': 19, 'no_annotation': 53, 'ok': 3263, 'variable': 86}
combined: all_pagegen 1437/1488
base: talents 1040 slots 2675 buckets {'literal': 243, 'needs_manual': 19, 'no_annotation': 21, 'ok': 2332, 'variable': 60}
base: all_pagegen 1011/1040
mapped_pagegen 1303/1303 failures 0
```

Clean checks:

```sh
git -C /home/glenn/code/t-engine4-worktrees/tome-1.7.6 describe --tags --always --dirty
# tome-1.7.6
git -C /home/glenn/code/t-engine4-worktrees/tome-1.7.6 rev-parse HEAD
# 624a67329fe2ad440c5b344785a9c73fcf22ae63
git -C /home/glenn/code/t-engine4-worktrees/tome-1.7.6 status --porcelain
# empty
sha256sum backend/talent_scaling/.artifacts/ts5-f6/{combined-full,base-full}/phase1.jsonl
# combined 79a92e66e60c819a3ecc8ef0a47ad55b5fa8ea9f0acbe268cd8bd3266da2b11e
# base     9209a05f1a20f84f856d9d89bb82715edcaf8673e66eb6cffd189c164e8f385c
git ls-files backend/talent_scaling/.artifacts
# empty
```

The worktree contains no tracked artifacts, and phase 12 changed no code,
tests, fixtures, wiki pages, or shared/runtime files outside its card commits.
The wiki cache working tree remained dirty/advanced externally at `80b40850`
and was not touched; all P12-4 cache reads used the pinned `8a2b5aa4` snapshot
under `/tmp/opencode/phase12-wiki-cache-8a2b5aa4`.

## Remaining gaps and next starting point

- **Unmapped failing talents:** `51` talents / `72` blockers remain tracked in
  [`unmapped-backlog.md`](unmapped-backlog.md), deferred pending a page-mapping
  or page-creation decision.
- **Pre-existing complex arithmetic:** the `35` complex multi-op/function/
  template-product rows in mapped descriptions remain unchanged and out of
  phase-12 scope; any future formula review can consider them separately.
- **Publication gate:** `Template:Trap` remains a publication dependency; no
  wiki page edits or publication occurred.
- **Broad page-parity / formula-review backlog** from phase 5 remains open and
  separate from this output-polish pass.
- **No next phase board is active.** Phase 12 is complete and closed; start
  any next phase only with a new board/decision.
