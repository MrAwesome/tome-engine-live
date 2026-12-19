# Phase 11 closeout report

Status: complete, closed 2026-12-19. Phase 11 repaired generated-wiki output
defects over the frozen `ts5-f6` artifacts. No engine extraction was rerun; no
wiki page was edited, no artifact was tracked, and nothing was pushed.

Board: [`phase11-tasks.md`](phase11-tasks.md). Plan:
[`phase11-plan.md`](phase11-plan.md). Triage:
[`phase11-triage.md`](phase11-triage.md). Unmapped backlog:
[`unmapped-backlog.md`](unmapped-backlog.md).

## Measured baseline and final state

Combined projection over the frozen `ts5-f6` `combined-full` rows with the
`ts5-f6` overlay source root; base projection uses the same renderer with the
pinned `tome-1.7.6` source root. No engine run.

| Measure | Phase-10 end | Phase-11 final |
| --- | ---: | ---: |
| Combined slots | 3,763 | **3,763** |
| Combined buckets | 3274 ok / 53 no_annotation / 19 needs_manual / 0 unsupported / 335 literal / 82 variable | **3263 ok / 53 no_annotation / 19 needs_manual / 0 unsupported / 342 literal / 86 variable** |
| Base slots | 2,675 | **2,675** |
| Base buckets | 2335 ok / 21 no_annotation / 19 needs_manual / 0 unsupported / 241 literal / 59 variable | **2332 ok / 21 no_annotation / 19 needs_manual / 0 unsupported / 243 literal / 60 variable** |
| Mapped pages assembling | 1,303/1,303 | **1,303/1,303** |
| All-talent pagegen | 1,437/1,488 | **1,437/1,488** |
| Base pagegen | 1,011/1,040 | **1,011/1,040** |
| Unmapped failing backlog | 51 talents / 72 blockers | **51 talents / 72 blockers** (deferred, tracked) |

Measured bucket deltas (all buckets reconcile; totals unchanged at 3,763 and
2,675):

- **Combined vs phase 10:** `ok 3274→3263 (-11)`, `literal 335→342 (+7)`,
  `variable 82→86 (+4)`; `no_annotation`, `needs_manual`, and `unsupported`
  unchanged, total delta `0`.
- **Combined vs P11-2:** `ok 3273→3263 (-10)`, `literal 335→342 (+7)`,
  `variable 83→86 (+3)`; total delta `0`.
- **Base vs phase 10:** `ok 2335→2332 (-3)`, `literal 241→243 (+2)`,
  `variable 59→60 (+1)`; other buckets unchanged, total delta `0`.

All movement is accounted for by reviewed routes: P11-2 moved
`T_STEAMGUN_TURRET:2` `ok→variable` (`variable +1`); P11-3 moved ten source-
checked false-correlation rows from `ok` to exact `literal`/`variable` outputs
(`ok -10`, `literal +7`, `variable +3`), while `T_UPPERCUT:1` stayed `ok` with
its source-faithful `cts` replacement. Combined nets to the figures above; base
contains three of the P11-3 moves (`ok -3`, `literal +2`, `variable +1`) and no
P11-2 move. The earlier plan/P11-2 expected final counts (`3273/335/83` and
`2335/241/59`) were provisional; the reviewed P11-3 reclassifications and the
measured actuals above are the final phase-11 counts, now recorded in the plan,
triage, and board.

## Merged cards and fixes

Phase-11 card commits are on the branch history (base includes
`fa4da68/a126407`, `e07972c/040a604`, `0d39f71`, `7d85a66`, `3ccd76b/16ce606`,
and progress docs `94db50a`, `bf5640b`; P11-6 is the docs closeout commit):

| Card | Commit(s) | Result |
| --- | --- | --- |
| P11-1 baseline text/state repair | `fa4da68`, `a126407` | All `12` static text rows reviewed; `11` converted to reviewed variable/source-note text in `wiki.SOURCE_REVIEWED_TEXT` (`T_BLOCK:1` no-shield `error!` + ten live-state `None` rows, with source notes such as `misc/objects.lua:277-345`); `T_WARD:0` baseline `None` intentionally kept as legitimate (`misc/objects.lua:225-233`); generated-desc `error!` guard added; buckets unchanged; 722 tests (3 skipped). |
| P11-2 source-faithful formulas + false-fit guard | `e07972c`, `040a604` | `T_STEAMGUN_TURRET:2` reviewed variable text `a Deploy Turret-level-dependent amount of` (`steam/turrets.lua:240-242`) moves `ok→variable`; `T_WAR_HOUND:1/2`, `T_MINOTAUR:1/3`, `T_SPIDER:1` restored source call arguments/coefficients (`gifts/summon-melee.lua:114-115,343-344`; `gifts/summon-utility.lua:253-255`); same-proof source carriers kept `ok`; false-fit guard rejects reference-only and proportional-reassignment fits, including context-only and division paths; combined `3273/.../83 variable`; 733 tests. |
| P11-3 `ctwd`/formula notation normalization | `0d39f71` | All `22` non-canonical `ctwd` rows source-dispositioned: `8` genuine percentage rewrites, `2` approved keeps (`T_FIERY_GRASP:1` exact `65|139.5` from `corruptions/brutality.lua:79,118-123`; `T_WAVE_OF_POWER:1` carrier `celestial/combat.lua:128,133,137`), `11` false-correlation rows corrected (including `T_UPPERCUT:1` source `cts`), and P11-2 `T_STEAMGUN_TURRET:2` untouched; `14` percent cases + `T_GOLEM_MOLTEN_SKIN` unit case parenthesized; reviewed deltas vs P11-2 recorded above; 740 tests. |
| P11-4 whitespace normalization | `7d85a66` | Pure deterministic `wikitext.normalize_whitespace` wired at `pagegen._render` after placeholder substitution and sentinel guard; line endings, tabs, trailing/leading indentation, indentation-only lines, and blank-line runs normalized while preserving templates/placeholders/links/notes/paragraphs; raw records unchanged; buckets/pagegen unchanged; 747 tests. |
| P11-5 engine markup normalization | `3ccd76b`, `16ce606` | `wikitext.normalize_markup`/`normalize_description` convert engine `<p>`, `<ul>/<li>`, known entities, and doubled/nested style spans to existing wiki syntax; malformed/unbalanced spans strip fail-closed; decoded unknown tags stay literal and post-normalize guards re-check unresolved markers/placeholders; templates/placeholders/links/noinclude/notes preserved; buckets/pagegen unchanged; 754 tests. |
| P11-6 QA and closeout | this docs commit | Full suite/measurements/scans/quick diff below; docs closeout; no code/fixture/artifact/wiki edits. |

## Decisions actually taken

- **D1 — Unmapped backlog stays out of scope and tracked.** The `51` failing
  talents / `72` blockers in [`unmapped-backlog.md`](unmapped-backlog.md) were
  not annotated or page-inferred; no page-mapping decision was made.
- **D2 — No baseline sentinel/state leaks.** All `12` static text rows were
  reviewed: `11` were converted to reviewed variable/source-note text
  (`T_BLOCK:1` no-shield `error!` plus ten live-state `None` rows), while
  `T_WARD:0` baseline `None` was intentionally kept because no active wards is
  the legitimate default (`game/modules/tome/data/talents/misc/objects.lua:225-233`).
  `T_BLOCK:1` renders `Current Bonuses:  equipped shield-dependent bonuses`
  with the source note outside `desc=`; its no-shield sentinel is
  `getBlockedTypes` returning `"error!"`
  (`game/modules/tome/data/talents/misc/objects.lua:277-294`, formatted
  `:344`). The ten converted live-state rows emit reviewed variable text (`the
  selected spell`, `the selected prophecy`, `the active cursed aura`, `the held
  anomaly`) with exact source notes. Text slots stay outside numeric slot
  buckets, so counts do not move.
- **D3 — Source-faithful formulas outrank grid-simple fits.**
  `T_STEAMGUN_TURRET:2` uses `self:getTalentLevel(self.T_DEPLOY_TURRET)` printed
  `%0.2f` (`game/addons/tome-orcs/tome-orcs/data/talents/steam/turrets.lua:240-242`)
  and becomes reviewed variable text + note. The five summon rows keep the
  source `combatTalentScale` arguments/coefficients while remaining numerically
  equal. The fail-closed guard in `expr.py` rejects expressions whose target
  only moves in reference/endpoint contexts or rescales a recorded call with a
  proportional sibling, including context-only and division forms; only exact
  reviewed rows may emit `ok`.
- **D4 — Percentage `ctwd` notation and unambiguous arithmetic.** Genuine
  `ctwd` rows use percentage-style parameters with explicit structural factors
  (`{{ctwd|120|300}} * 2` etc); `T_FIERY_GRASP:1` remains the only non-integer
  approved `ctwd` (`{{ctwd|65|139.5}}`), and `T_WAVE_OF_POWER:1` keeps its
  documented carrier. `11` false `ctwd` correlations were replaced with source
  literal/variable/`cts` forms rather than wrong percentage folds. The `14`
  percent cases and `T_GOLEM_MOLTEN_SKIN:1` unit case get visible parentheses.
  No new template was added.
- **D5 — Normalize engine markup/whitespace only at the pagegen boundary.**
  `pagegen._render` calls `wikitext.normalize_description` after placeholder
  substitution/sentinel checks (`backend/talent_scaling/pagegen.py:281`); raw
  recorded descriptions, slot records, notes, `existing_notes`, templates,
  placeholders, links, and `<noinclude>` remain untouched. Engine `<p>` blocks
  become paragraph breaks, `<ul>/<li>` become wiki `*` lines, spans become
  `{{color|...}}`/`''...''`/`'''...'''` or strip fail-closed when malformed,
  and the four observed entities decode before tokenization.
- **D6 — Exact-only/fail-closed preservation.** Guards remain exact-id and
  reason/shape-shaped; notes stay in `notes`/`existing_notes`, never `desc=`;
  generated artifacts stay private and untracked; no wiki edits, publication,
  push, or engine run occurred.

## Defect scans before and after

Baseline counts are from phase-11 triage over the `1,303` mapped rendered
descriptions; post-repair counts are measured by P11-6 over the current
renderer and frozen `ts5-f6` rows.

| Defect scan | Before (phase-10 end) | After (phase-11 final) |
| --- | ---: | ---: |
| Baseline `error!` text leak | 1 page (`T_BLOCK`) | **0** |
| Baseline `None` current-state rows | 11 pages / 11 static slots | **12 static text rows reviewed; 11 converted (`T_BLOCK:1` `error!` + ten live-state `None`); `T_WARD:0` `None` intentionally kept** |
| Raw engine `<p>/<p>` tags | 130 pages | **0** |
| Raw `<span>` tags | 86 pages | **0** |
| Raw `<ul>/<li>` tags | 17 pages | **0** |
| Known engine entities (`&hellip;`, `&mdash;`, `&lt;`, `&gt;`) | 21 pages | **0** |
| Pages with tabs / blank-line runs | 928 / 54 | **0 / 0** |
| Trailing spaces / CR / leading whitespace / outer whitespace | not separately measured | **0 / 0 / 0 / 0** |
| Non-idempotent mapped descriptions | not separately measured | **0** |
| Expression-synthesized defect slots (reviewed set) | 6 confirmed bad (274 expression rows) | **0 confirmed bad; source/guard tests pass** |
| Non-canonical `ctwd` rows | 22 / 257 | **22/22 dispositions; only fractional approved `T_FIERY_GRASP:1`** |
| Unparenthesized arithmetic before `%`/units (reviewed set) | 14 occurrences + `T_GOLEM_MOLTEN_SKIN` | **15 reviewed cases parenthesized/clean** |
| Leftover `#slot` / `<x>` in mapped desc | — | **0 / 0** |

Preservation checks over the `1,303` mapped descriptions: `175` have paragraph
separations, `1,244` carry template calls, `88` aggregate slot notes (`115`
total notes across the used-slots check), and `11` preserve cached
`existing_notes` verbatim; note aggregation matches used slots (including
P11-1 `text_slots`) and existing notes match the read-only cache. Pinned tests
cover templates/placeholders/links/`<noinclude>` preservation. The four
expression/source/guard suites (`Phase11P2ExpressionRepairTests`,
`Phase11P3NotationNormalizationTests`, `Phase11P4WhitespaceNormalizationTests`,
`Phase11P5EngineMarkupNormalizationTests`) pass in the full suite.

Residual scan finding (out of the reviewed 15-row list, not changed in this
docs-only card): `T_DUCK_AND_DODGE:0` is an existing `ok` expression fragment
`15 - Raw Talent Level` rendered directly before `%`, producing
`15 - Raw Talent Level%` in the description. Its source is
`math.max(10, (15 - getTalentLevelRaw) / 100)` printed `%d%%` in
`game/modules/tome/data/talents/misc/races.lua:604,616-618`, but the fragment
was not among the phase-11 reviewed notation rows; it remains an unfixed
follow-up source review/parenthesization item rather than a hidden rewrite. Recorded here and in
triage so the scan is not overstated as zero unparenthesized arithmetic across
all pre-existing rows.

## Quick diff evidence

Fresh private diff: `/tmp/opencode/phase11-quick-talents-wiki.diff`
(23,322 bytes; sha256 `33fbe208ddad9072adddc5e14044aaadeb7dd61c9ee4cc5556ac37a28ab41fd1`),
built from the current renderer snapshot
`/tmp/opencode/phase11-current-export` over frozen `combined-full` with the
overlay, using the documented selection convention: seed `20261218`, `10` each
from `1.7.6` / `no-version` / `outdated` mapped pages (`270` / `461` / `572`
pools). It selects the same `30` IDs as the phase-10 private file
`/tmp/opencode/quick-talents-wiki.diff`.

| Quick-diff measure | Old (`quick-talents-wiki.diff`) | New (`phase11-quick-talents-wiki.diff`) |
| --- | ---: | ---: |
| Selected pages changed / unchanged | 28 / 2 | **28 / 2** |
| `1.7.6` bucket changed / unchanged | 8 / 2 | **8 / 2** |
| Generated-side raw `<p>` occurrences (pages) | 66 (6) | **0 (0)** |
| Generated-side raw `<span>` occurrences (pages) | 64 (3) | **0 (0)** |
| Generated-side `<ul>/<li>` occurrences (pages) | 6 (1) | **0 (0)** |
| Generated-side known entities (pages) | 3 (2) | **0 (0)** |
| Generated-side tabs (pages) | 101 (18) | **0 (0)** |
| Generated-side `error!` (pages) | 1 (`T_BLOCK`) | **0** |
| Generated-side fractional `ctwd` (pages) | 2 (`T_STEAMGUN_TURRET`, `T_HAYMAKER`) | **0** |
| `10 * {{ctwd|1|1.5}} - 10` / old summon-formula defects | 1 / 3 | **0 / 0** |

Two section statuses changed between the files: `T_MAGNETIC_INVERSION` moved
`changed→unchanged` because raw `<p>` wrappers were normalized away to match
the cached description; `T_DECAYING_GUTS` moved `unchanged→changed` because
leading indentation tabs were normalized (the cached page retains stale tabs).
Other remaining changes are the expected stale-cache/source-version differences
documented in triage (`T_CHROMATIC_FURY`, `T_DESTROY_MAGIC`, etc.), not
regressions; `T_BLOCK` shows the reviewed shield text without `error!`,
`T_STEAMGUN_TURRET` shows the reviewed variable phrase, and the summon rows
show source-faithful formulas.

## Tests, measurements, and clean checks

Commands run in the phase-11 worktree; no engine run:

```sh
python3 -m unittest discover -s backend -p 'test_*.py'
# Ran 929 tests in 8.087s; OK (skipped=6)  [923 pass, 6 engine-gated skips]

python3 -m unittest discover -s backend -p 'test_talent_scaling.py'
# Ran 754 tests in 6.307s; OK (skipped=3)
```

Frozen projection/scan command (`/tmp/opencode/phase11-p6-measure.py`, no
engine; combined and base measured from frozen rows; current snapshot written
only under `/tmp/opencode/phase11-current-export`):

```text
combined: slots 3763 = {ok:3263, no_annotation:53, needs_manual:19, unsupported:0, literal:342, variable:86}
combined: all_pagegen 1437/1488; mapped_pagegen 1303/1303
base: slots 2675 = {ok:2332, no_annotation:21, needs_manual:19, unsupported:0, literal:243, variable:60}
base: all_pagegen 1011/1040
```

Clean checks:

```sh
git -C /home/glenn/code/t-engine4-worktrees/tome-1.7.6 describe --tags --always --dirty
# tome-1.7.6
git -C /home/glenn/code/t-engine4-worktrees/tome-1.7.6 rev-parse HEAD
# 624a67329fe2ad440c5b344785a9c73fcf22ae63
git -C /home/glenn/code/t-engine4-worktrees/tome-1.7.6 status --short
# empty
sha256sum backend/talent_scaling/.artifacts/ts5-f6/{combined-full,base-full}/phase1.jsonl
# combined 79a92e66e60c819a3ecc8ef0a47ad55b5fa8ea9f0acbe268cd8bd3266da2b11e
# base     9209a05f1a20f84f856d9d89bb82715edcaf8673e66eb6cffd189c164e8f385c
git ls-files backend/talent_scaling/.artifacts
# empty
```

The frozen artifacts quoted above live in the main checkout's gitignored
`.artifacts/ts5-f6` and were read only; hashes match phase 10. The worktree
contains no tracked artifacts. P11-6 wrote only the seven allowed phase-11 doc
files; no code, tests, fixtures, wiki pages, or frontend/shared files changed;
no engine ran; no wiki edit, publication, or push occurred.

## Remaining gaps and next starting point

- **Unmapped failing talents:** `51` talents / `72` blockers remain tracked in
  [`unmapped-backlog.md`](unmapped-backlog.md), deferred pending a page-mapping
  or page-creation decision. No annotations or inferred mappings were added.
- **Residual pre-existing notation:** `T_DUCK_AND_DODGE:0` (above) needs a
  source review/parenthesization follow-up if it is included in a future code
  card; it was outside the reviewed 15-row phase-11 notation set.
- **Broad page-parity / formula-review backlog** from phase 5 remains open and
  separate from this output-repair pass.
- **Publication gate:** `Template:Trap` remains a publication dependency; no
  wiki page edits or publication occurred. The `51` unmapped talents and the
  broader parity/formula-review backlog stay separate from publication.
- **No next phase board is active.** Phase 11 is complete/closed; start any
  next phase only with a new board/decision.
