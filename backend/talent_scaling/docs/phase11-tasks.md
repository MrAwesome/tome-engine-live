# Phase 11 task board: generated wiki output repair

Status: complete, closed 2026-12-19 in
[`phase11-report.md`](phase11-report.md); created 2026-12-19. Phase 10 is
closed at `9566a3c` ([`phase10-report.md`](phase10-report.md)). Base:
`talent-scaling-extraction` branch tip containing this board (on top of
`9566a3c`). Commit these phase-11 docs on the branch tip before creating card
worktrees; use the current branch tip for every worktree.

Playbook: [`orchestrator.md`](orchestrator.md). Plan:
[`phase11-plan.md`](phase11-plan.md). Triage:
[`phase11-triage.md`](phase11-triage.md). Closeout:
[`phase11-report.md`](phase11-report.md). Unmapped backlog:
[`unmapped-backlog.md`](unmapped-backlog.md).

This is the talent-scaling subproject. Do not use the builder board or
dispatch `builder-*` children. Do not edit wiki pages, do not push, do not
commit generated artifacts, do not run the engine. All cards share
`backend/test_talent_scaling.py` and/or the rendering pipeline, so execute
serially in the order below.

## Baseline and artifacts

Frozen extraction: `backend/talent_scaling/.artifacts/ts5-f6/combined-full`
(1,488 talents / 3,763 slots; phase-10 baseline `3274 ok / 53 no_annotation /
19 needs_manual / 0 unsupported / 335 literal / 82 variable`; **phase-11
final measured `3263 ok / 53 no_annotation / 19 needs_manual / 0 unsupported /
342 literal / 86 variable`**), overlay `.artifacts/ts5-f6/overlay`; base
artifacts beside them (`2,675` slots; phase-10 baseline `2335 ok / 21
no_annotation / 19 needs_manual / 0 unsupported / 241 literal / 59 variable`;
**phase-11 final measured `2332 ok / 21 no_annotation / 19 needs_manual / 0
unsupported / 243 literal / 60 variable`**; base pagegen `1011/1040`). All
`1,303` mapped pages assemble; all-talent pagegen is `1,437/1,488`; only `51`
unmapped talents (`72` blockers) remain, tracked in
[`unmapped-backlog.md`](unmapped-backlog.md). Reviewed phase-11 delta vs phase
10: combined `ok -11`, `literal +7`, `variable +4`; base `ok -3`, `literal
+2`, `variable +1` (P11-2 `T_STEAMGUN_TURRET:2` `ok→variable`; P11-3
source-faithful false-correlation reclassifications).

Private current-renderer snapshot (not committed):
`/tmp/opencode/phase11-current-export/{slots,talents}.json`; quick sample:
`/tmp/opencode/quick-talents-wiki.diff` (seed `20261218`, 10 each 1.7.6 /
no-version / outdated; 28 changed, 2 unchanged).

Measured defect scope: `1` `error!` text page; `11` baseline `None` current-state
pages; `274` expression slots / `201` talents with `6` confirmed bad slots;
`22` non-canonical `ctwd` fragments; `14` unparenthesized percent occurrences;
`928` pages with tabs; `130` pages `<p>`; `86` pages spans; `17` pages lists;
`21` pages entities. Details and per-slot rows are in `phase11-triage.md`.
No engine rerun is needed.

## Decisions and rules

- **D1 — Unmapped backlog tracked, out of scope.** `unmapped-backlog.md` lists
  all `51` talents / `72` blockers and why they wait on page mapping. Do not
  annotate or infer pages.
- **D2 — No baseline sentinel/state text leaks.** `T_BLOCK:1` must emit no
  `error!`; use reviewed variable/baseline text + note from
  `misc/objects.lua:277-345`. Review the `11` `None` current-state rows with
  the same exact-id discipline; no blanket None replacement. A generated-desc
  guard/test forbids `error!`.
- **D3 — Source-faithful formulas outrank grid-simple fits.**
  `T_STEAMGUN_TURRET:2` is `self:getTalentLevel(self.T_DEPLOY_TURRET)`
  (`tome-orcs/.../steam/turrets.lua:240-242`), so use reviewed variable text
  `a Deploy Turret-level-dependent amount of` + note and move it `ok→variable`.
  Restore source arguments/coefficients for `T_WAR_HOUND:1/2`,
  `T_MINOTAUR:1/3`, `T_SPIDER:1`; add a fail-closed guard for coincidental
  endpoint/reference fits.
- **D4 — Percentage-style `ctwd` and unambiguous arithmetic.** Review all `22`
  non-canonical `ctwd` rows; fix `T_HAYMAKER:1` and the reviewed fractional
  rows, keep approved `T_WAVE_OF_POWER:1` (and `T_FIERY_GRASP:1` only if
  source-verified); add parentheses around multi-token arithmetic before
  `%`/units. No new template; no raw fractional `ctwd` mixed with visible
  unit factors without review.
- **D5 — Normalize engine output at pagegen/wiki boundary only.** Keep raw
  recorded descriptions and slot records. Normalize whitespace and engine
  markup to existing wiki syntax; preserve templates, placeholders, notes,
  links, and intentional paragraph breaks. Never add new templates or edit
  prose beyond mechanical markup/whitespace conversion.
- **D6 — Exact-only/fail-closed preservation.** Exact-id/reason guards stay
  fail-closed; notes stay outside `desc=`; no tracked generated artifacts, no
  wiki page edits, no push, no engine run. Provisional expected buckets were
  combined `3,273 ok / 53 no_annotation / 19 needs_manual / 0 unsupported / 335
  literal / 83 variable` over `3,763` and base `2,335 ok / 21 no_annotation /
  19 needs_manual / 0 unsupported / 241 literal / 59 variable` over `2,675`.
  **Measured final actuals:** combined `3,263 ok / 53 no_annotation / 19
  needs_manual / 0 unsupported / 342 literal / 86 variable` over `3,763`; base
  `2,332 ok / 21 no_annotation / 19 needs_manual / 0 unsupported / 243 literal
  / 60 variable` over `2,675`; mapped pagegen `1,303/1,303`; all pagegen
  `1,437/1,488`; base pagegen `1,011/1,040`. See
  [`phase11-report.md`](phase11-report.md).

## Card P11-1 — baseline text/state repair — **done**

Commits: `fa4da68`, `a126407`. Outcome: all `12` static text rows reviewed;
`11` converted to reviewed variable/source-note text (`T_BLOCK:1` `error!` +
ten live-state `None` rows); `T_WARD:0` baseline `None` intentionally kept;
mapped `error!` 0; buckets/pagegen unchanged; 722 tests (3 skipped).

Depends: phase-11 docs committed.

Target: eliminate `T_BLOCK:1` `error!` baseline sentinel; review/fix the `11`
`None` current-state static text rows in `phase11-triage.md` and record each
disposition; add a generated-desc guard/test that forbids `error!` and
foreign/non-reviewed text leaks. Read: plan D2/D6, triage P11-1, `export.py`,
`wiki.py`, `pagegen.py`, `test_talent_scaling.py`, and cited source
`game/modules/tome/data/talents/misc/objects.lua:277-345` plus the other 11
source paths as needed. Do not blindly replace `None` strings; preserve
baseline state if reviewed.

Write only: `backend/talent_scaling/export.py`,
`backend/talent_scaling/wiki.py`, `backend/talent_scaling/pagegen.py`,
`backend/test_talent_scaling.py`, and optionally append the P11-1 outcome to
`backend/talent_scaling/docs/phase11-triage.md`.

Acceptance: unit tests pass; mapped desc scan has `error!` count `0`; all `12`
text rows have a recorded disposition/test; bucket counts unchanged from
phase 10 (`3274 ok / 53 no_annotation / 19 needs_manual / 0 unsupported / 335
literal / 82 variable`, total 3763); mapped pagegen `1,303/1,303`; all pagegen
`1,437/1,488`; base unchanged; no tracked artifacts. Commit once:
`fix(talent-scaling): repair baseline state text`.

## Card P11-2 — source-faithful formulas and false-fit guard — **done**

Commits: `e07972c`, `040a604`. Outcome: `T_STEAMGUN_TURRET:2` reviewed variable
row; five summon rows restored source-faithful; same-proof source carriers
kept `ok`; false-fit guard hardened incl. context-only/division paths; combined
`3,273 ok / ... / 83 variable`, base unchanged; mapped 1,303/1,303; all
1,437/1,488; 733 tests (3 skipped).

Depends: P11-1.

Target: fix six triage rows in `phase11-triage.md`: `T_STEAMGUN_TURRET:2`
reviewed variable row (`ok→variable`); source-faithful fragments for
`T_WAR_HOUND:1/2`, `T_MINOTAUR:1/3`, `T_SPIDER:1`; add a regression guard/test
against the false endpoint/reference expression fit shape. Read: plan D3/D6,
triage P11-2, `expr.py`, `wiki.py`, `export.py`, tests, and cited summon/turret
source lines. Do not change other expression slots unless the same proof
applies; preserve foreign guards and existing rows.

Write only: `backend/talent_scaling/expr.py`,
`backend/talent_scaling/wiki.py`, `backend/talent_scaling/export.py`,
`backend/test_talent_scaling.py`, and optionally append the P11-2 outcome to
`backend/talent_scaling/docs/phase11-triage.md`.

Acceptance: unit tests pass; generated fragments for the five summon slots
match source call arguments/coefficients in triage; `T_STEAMGUN_TURRET:2` has
reviewed variable text/note and exact guard; false-fit test fails closed;
combined buckets `ok 3274→3273`, `variable 82→83`, other buckets unchanged
(total 3763); base buckets unchanged; mapped pagegen `1,303/1,303`; all pagegen
`1,437/1,488`; no tracked artifacts. Commit once:
`fix(talent-scaling): repair expression formulas`.

## Card P11-3 — `ctwd` and formula notation normalization — **done**

Commit: `0d39f71`. Outcome: all 22 `ctwd` rows source-dispositioned (8 genuine
percentage rewrites, 2 approved keeps, P11-2 variable untouched, 11
false-correlation rows corrected to source literal/variable/`cts` forms); 14
percent + `T_GOLEM_MOLTEN_SKIN` unit cases parenthesized. Reviewed deltas vs
P11-2: combined `ok -10, literal +7, variable +3` -> `3,263 ok / 53
no_annotation / 19 needs_manual / 0 unsupported / 342 literal / 86 variable`;
base `ok -3, literal +2, variable +1` -> `2,332 / 21 / 19 / 0 / 243 / 60`;
pagegen unchanged; 740 tests (3 skipped).

Depends: P11-2.

Target: review all `22` non-canonical `ctwd` rows in triage; fix `T_HAYMAKER:1`
and source-verified fractional rows using percentage-style `ctwd` parameters
and exact arithmetic; preserve `T_WAVE_OF_POWER:1`; handle the `14`
unparenthesized percent occurrences and `T_GOLEM_MOLTEN_SKIN` unit case with
parentheses/approved notation. Read: plan D4/D6, triage P11-3,
`docs/wiki-templates.md`, `wiki.py`, `expr.py`, `record.py`, tests, and cited
source expressions. Keep exact math/source provenance; no new template.

Write only: `backend/talent_scaling/wiki.py`,
`backend/talent_scaling/expr.py`, `backend/talent_scaling/record.py`,
`backend/test_talent_scaling.py`, and optionally append the P11-3 outcome to
`backend/talent_scaling/docs/phase11-triage.md`.

Acceptance: unit tests pass; all 22 `ctwd` rows have source-verified disposition
(no unreviewed fractional/raw-unit rows remain); unparenthesized percent scan
clean or each remaining case explicitly approved in triage; combined/base
buckets and pagegen unchanged from P11-2 targets; no tracked artifacts. Commit
once: `fix(talent-scaling): normalize template formula notation`.

## Card P11-4 — whitespace normalization — **done**

Commit: `7d85a66`. Outcome: pure deterministic `wikitext.normalize_whitespace`
wired at pagegen description boundary; mapped tabs/trailing spaces/CR/blank-line
runs/idempotence issues all 0 while preserving templates/placeholders/links/
notes/paragraph separation; markup untouched for P11-5; combined/base buckets
and pagegen unchanged; 747 tests (3 skipped).

Depends: P11-3.

Target: implement deterministic whitespace normalization for generated wiki
descriptions at the pagegen boundary, preferably in new
`backend/talent_scaling/wikitext.py` called by `pagegen.py`: line endings,
leading tabs/indentation, trailing spaces, indentation-only lines, blank-line
runs, preserve intentional paragraph separation. Tests cover idempotence,
templates/placeholders/notes untouched, and representative examples with tabs.
Read: plan D5/D6, triage P11-4/P11-5, `pagegen.py`, tests, and quick-diff
examples (`T_BLOCK`, `T_WAR_HOUND`, `T_FACELESS`, `T_LIFE_TAP`).

Write only: `backend/talent_scaling/pagegen.py`,
`backend/talent_scaling/wikitext.py` (new), `backend/test_talent_scaling.py`,
and optionally append the P11-4 outcome to
`backend/talent_scaling/docs/phase11-triage.md`.

Acceptance: unit tests pass; generated desc whitespace scans meet targets
(no leading tabs/trailing spaces; deterministic/idempotent output; paragraph
separation preserved); templates/placeholders/notes unchanged; buckets/pagegen
unchanged; base unchanged; no tracked artifacts. Commit once:
`fix(talent-scaling): normalize generated whitespace`.

## Card P11-5 — engine markup to wiki markup — **done**

Commits: `3ccd76b`, `16ce606`. Outcome: `wikitext.py` converts engine `<p>`
paragraphs, `<ul>/<li>` wiki lists, known entities, nested/doubled
italic/bold/color spans to existing wiki syntax; malformed/unbalanced spans
strip fail-closed; entity decoding/tokenization idempotence and post-normalize
`<x>` guards hardened; mapped raw tags/entities/tabs/trailing/blank-runs/
non-idempotence all 0; templates/placeholders/links/notes/paragraphs preserved;
buckets `3,263/53/19/0/342/86` combined and `2,332/21/19/0/243/60` base
unchanged; pagegen unchanged; 754 tests (3 skipped).

Depends: P11-4.

Target: extend `wikitext.py`/pagegen normalization for engine markup:
`<p>` paragraphs, `<ul>/<li>` lists, known HTML entities, italic/bold/color
style spans and wrappers to existing wiki syntax (`''`, `'''`, `{{color|...}}`,
`*` lists, paragraph breaks). Preserve templates/placeholders/notes/links;
no new template; no raw engine tags/entities in generated desc. Add pinned
before/after and idempotence tests for `T_SAVAGE_HUNTER`, `T_TAKE_A_BITE`,
`T_MECHANICAL`, `T_ELEMENTAL_DISCORD`, `T_DEFILING_TOUCH`, plus generic markup
cases. Read: plan D5/D6, triage P11-5, `pagegen.py`, `wikitext.py`, tests, and
cached wiki house-style examples (`{{color|...}}`, `''italic''`, `*` lists).

Write only: `backend/talent_scaling/wikitext.py`,
`backend/talent_scaling/pagegen.py`, `backend/test_talent_scaling.py`, and
optionally append the P11-5 outcome to
`backend/talent_scaling/docs/phase11-triage.md`.

Acceptance: unit tests pass; raw `<p>/<span>/<ul>/<li>` and known entities
scans are `0` in mapped generated desc; whitespace targets remain met; templates,
placeholders, notes, and paragraph separation preserved; combined/base buckets
and pagegen unchanged; no tracked artifacts. Commit once:
`fix(talent-scaling): normalize engine wiki markup`.

## Card P11-6 — QA, before/after evidence, and closeout — **done**

Commit: docs closeout (`docs(talent-scaling): close phase 11 output repair`).
Outcome: full suite `929` tests OK (`6` skipped); `test_talent_scaling.py`
`754` OK (`3` skipped); combined `3,763` = `3,263 ok / 53 no_annotation / 19
needs_manual / 0 unsupported / 342 literal / 86 variable`; base `2,675` =
`2,332 ok / 21 no_annotation / 19 needs_manual / 0 unsupported / 243 literal /
60 variable`; mapped pagegen `1,303/1,303`; all-talent pagegen `1,437/1,488`;
base pagegen `1,011/1,040`; mapped scan `0` `error!`/raw tags/entities/tabs/
trailing/blank-runs/non-idempotence; `22/22` `ctwd` dispositions with only
approved fractional `T_FIERY_GRASP:1`; `14` percent + `T_GOLEM_MOLTEN_SKIN`
cases clean; fresh quick diff
`/tmp/opencode/phase11-quick-talents-wiki.diff` same 30 IDs, `28` changed /
`2` unchanged, defect cleanup verified; pinned `tome-1.7.6` clean; no tracked
artifacts; report and docs updated. Residual pre-existing
`T_DUCK_AND_DODGE:0` percent-adjacent arithmetic remains unfixed and is
recorded in report/triage as follow-up (outside reviewed 14-case set).

Depends: P11-5.

Target: run full unit suite; rebuild current combined/base projections from
frozen rows; run defect scans and full pagegen; generate a fresh 30-page
stratified quick diff at `/tmp/opencode/phase11-quick-talents-wiki.diff` for
before/after review; verify combined/base buckets, pagegen, no `error!`, no raw
markup/entity/tab leaks, reviewed `ctwd`/expression rows, no tracked artifacts,
pinned `tome-1.7.6` clean. Write `phase11-report.md`; update plan/triage/tasks
status and outcomes, assumptions for non-obvious rules, README, and
orchestrator pointer. Read only phase-11 docs, quick diff, frozen artifacts,
and cited test/report outputs. Do not edit code/tests/fixtures/wiki pages or
run engine.

Write only: `backend/talent_scaling/docs/phase11-report.md` (new),
`phase11-plan.md`, `phase11-triage.md`, `phase11-tasks.md`,
`assumptions-and-open-questions.md`, `README.md`, `orchestrator.md`.

Acceptance (measured final actuals): tests pass; combined `3,763` slots =
`3,263 ok / 53 no_annotation / 19 needs_manual / 0 unsupported / 342 literal /
86 variable`; base `2,675` slots = `2,332 ok / 21 no_annotation / 19
needs_manual / 0 unsupported / 243 literal / 60 variable`; mapped pagegen
`1,303/1,303`; all pagegen `1,437/1,488`; base pagegen `1,011/1,040`; defect
scans meet targets; docs scope respected; pinned tree clean; no tracked
artifacts. Commit once: `docs(talent-scaling): close phase 11 output repair`.

## Handoff format

Return at most 10 lines: TASK, COMMIT, DEFECTS/DELTAS, BUCKETS, PAGEGEN, TESTS,
SOURCES-DECISIONS, FOLLOW-UP.
