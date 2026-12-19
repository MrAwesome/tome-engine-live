# Phase 12 task board: generated-output follow-up polish

Status: complete, closed 2026-12-20. Phase 11 is complete and closed at
`c3da024` ([`phase11-report.md`](phase11-report.md)). Base:
`talent-scaling-extraction` branch tip containing this board (on top of
`c3da024`). Commit these phase-12 docs on the branch tip before creating card
worktrees; use the current branch tip for every worktree. Closeout report:
[`phase12-report.md`](phase12-report.md).

Playbook: [`orchestrator.md`](orchestrator.md). Plan:
[`phase12-plan.md`](phase12-plan.md). Triage:
[`phase12-triage.md`](phase12-triage.md). Unmapped backlog:
[`unmapped-backlog.md`](unmapped-backlog.md).

This is the talent-scaling subproject. Do not use the builder board or
dispatch `builder-*` children. Do not edit wiki pages, do not push, do not
commit generated artifacts, do not run the engine. All cards share
`backend/test_talent_scaling.py` and/or the rendering pipeline, so execute
serially in the order below.

## Baseline and artifacts

Frozen extraction: `backend/talent_scaling/.artifacts/ts5-f6/combined-full`
(1,488 talents / 3,763 slots; **phase-11 final measured `3263 ok / 53
no_annotation / 19 needs_manual / 0 unsupported / 342 literal / 86
variable`**), overlay `.artifacts/ts5-f6/overlay`; base artifacts beside them
(`2,675` slots; phase-11 final measured `2332 ok / 21 no_annotation / 19
needs_manual / 0 unsupported / 243 literal / 60 variable`). All `1,303`
mapped pages assemble; all-talent pagegen is `1,437/1,488`; base pagegen is
`1,011/1,040`. Only `51` unmapped talents (`72` blockers) remain, tracked in
[`unmapped-backlog.md`](unmapped-backlog.md). No engine rerun is needed.

Private phase-11 snapshot: `/tmp/opencode/phase11-current-export`; previous
quick diff: `/tmp/opencode/phase11-quick-talents-wiki.diff`.

Measured follow-up defect scope: `984/1,303` generated pages have adjacent
nonblank lines (768 cached pages have paragraph/`<br />` separation where
generated has no blank line); `40` mapped slots / `34` pages have loose
arithmetic directly before `%`/`points` (plus reviewed `T_MEDITATION:0/1`);
`104` italic `''* item''` occurrences on `6` pages; residual
`T_DUCK_AND_DODGE:0` `15 - Raw Talent Level%`. Details and per-slot lists are
in [`phase12-triage.md`](phase12-triage.md).

## Decisions and rules

- **D1 — Unmapped backlog tracked, out of scope.** Do not annotate or infer
  pages for the `51` talents / `72` blockers.
- **D2 — Single newlines need visible wiki separation.** Normalize
  nonblank-line separators in generated descriptions to blank-line
  paragraphs (or existing explicit wiki line-break/list syntax) without
  rewriting prose or notes; deterministic/idempotent; existing P11-4/P11-5
  guarantees stay.
- **D3 — Parenthesize loose arithmetic only for reviewed rows.** Use exact-id,
  shape, and reason guards; keep exact math/source provenance and statuses;
  no argument folding/rescaling or guessed formulas. Include `T_DUCK` residual
  and reviewed `T_MEDITATION:0/1`.
- **D4 — Italic `* item` paragraphs become wiki lists.** Six pages / 104
  occurrences: contiguous `* ''item''` lines preserving item text/order and
  templates; no new templates.
- **D5 — Boundary-only normalization.** Raw recorded descriptions, slot
  records, notes, and frozen artifacts untouched. No wiki edits, no push, no
  engine run, no tracked artifacts.
- **D6 — Exact-only fail-closed and measured counts.** Expected final counts
  are unchanged from phase 11: combined `3,763 = 3263 ok / 53 no_annotation /
  19 needs_manual / 0 unsupported / 342 literal / 86 variable`; base `2,675 =
  2332 / 21 / 19 / 0 / 243 / 60`; mapped pagegen `1,303/1,303`; all pagegen
  `1,437/1,488`; base `1,011/1,040`. Record any reviewed status/bucket delta
  instead of forcing counts. Private evidence under `/tmp/opencode/`.

## Card P12-1 — line/paragraph normalization — **done**

Commit: `6c4d756`. Outcome: boundary-only `wikitext.normalize_whitespace`
converts single newlines between adjacent nonblank description lines to
blank-line paragraphs while preserving contiguous wiki list lines and an
explicit trailing `<br>`; templates/placeholders/links/`<noinclude>` masked
during splitting and restored verbatim; raw records/notes unchanged; mapped
adjacent-defect pages `984 -> 0` (`16` contiguous-list/`<br>` exception pages
with `67` pairs); buckets/pagegen unchanged; 934 tests OK (6 skipped).

Depends: phase-12 docs committed.

Target: fix single-newline collapse in generated `desc=` for the `984`
affected mapped pages while preserving existing paragraph blocks, lists,
templates, placeholders, links, notes, and intentional separation. Extend
`wikitext.py`/pagegen boundary normalization so nonblank line boundaries
produce visible wiki separation; keep deterministic/idempotent behavior and
update P11-4/P11-5 tests. Add focused tests for `T_BLOCK`,
`T_GOLEM_MOLTEN_SKIN`, `T_KINETIC_SHIELD`, `T_MEDITATION`, `T_FACELESS`,
`T_WAR_HOUND`, template/placeholder/note preservation, and idempotence.

Allowed write only: `backend/talent_scaling/wikitext.py`,
`backend/talent_scaling/pagegen.py`, `backend/test_talent_scaling.py`, and
optionally append the P12-1 outcome to
`backend/talent_scaling/docs/phase12-triage.md`.

Acceptance: full unit suite passes; combined/base projections and pagegen
match D6; mapped generated desc scan has `0` adjacent nonblank-line pages
(reviewed exceptions explicitly listed if any); existing raw-tag/entity/
whitespace/non-idempotence scans stay `0`; templates/placeholders/notes/
links/paragraph separation preserved; no tracked artifacts; commit once with
`fix(talent-scaling): normalize generated line breaks`.

## Card P12-2 — loose arithmetic parentheses — **done**

Commit: `15bcd4f`. Outcome: exact-id/status/call/args/transform/fragment/
template/rounding guards wrap the reviewed `42` rows (40 measured + reviewed
`T_MEDITATION:0/1`); only rendered fragments gain outer parentheses; math,
template args, rounding, provenance/notes, and statuses stay unchanged;
fail-closed guard probe `540/540`; mapped simple/unreviewed loose-arithmetic
scan `40 -> 0`, while the `35` pre-existing complex multi-op/function/
template-product expressions stay unchanged and are reviewed as out-of-scope
for P12-2; buckets/pagegen unchanged; 939 tests OK (6 skipped).

Depends: P12-1 merged.

Target: parenthesize the `40` mapped slots with loose template arithmetic
directly before `%`/`points`, plus the two reviewed `T_MEDITATION:0/1` siblings
and residual `T_DUCK_AND_DODGE:0`, using exact-id/shape/reason guards; preserve
exact existing arithmetic/templates and all statuses (`ok`). Review the full
row list in `phase12-triage.md`; do not change unrelated formulas or source
arguments. Add focused source/guard tests and append P12-2 outcome to triage.

Allowed write only: `backend/talent_scaling/wiki.py`,
`backend/talent_scaling/expr.py`, `backend/talent_scaling/record.py`,
`backend/test_talent_scaling.py`, and optionally append the P12-2 outcome to
`backend/talent_scaling/docs/phase12-triage.md`.

Acceptance: full unit suite passes; combined/base projection and pagegen
match D6; generalized loose-arithmetic scan over mapped desc has `0`
unreviewed hits (including `T_DUCK` residual and template-bearing forms);
all target rows source/guard tested; no status/bucket delta unless recorded
in triage; no tracked artifacts; commit once with
`fix(talent-scaling): parenthesize loose template arithmetic`.

## Card P12-3 — italic pseudo-lists — **done**

Commit: `6ec4ee4`. Outcome: exact italic `''* item''` wrapper conversion in
`wikitext.normalize_markup`/`normalize_whitespace` emits contiguous `* ''item''`
list lines and coalesces blank-separated consecutive entries while preserving
item text/order, protected templates/links/placeholders, entities, paragraph
separation, notes, and raw records; non-exact shapes fail closed unchanged;
mapped pseudo-list hits `104` items / `6` pages -> `0`; scans clean;
buckets/pagegen unchanged; 943 tests OK (6 skipped).

Depends: P12-2 merged.

Target: convert the `6` mapped pages' `104` italic `''* item''` pseudo-list
entries into contiguous wiki bullet lines `* ''item''`, preserving item
content/order, templates, paragraph breaks around lists, and notes. Add pinned
tests for `T_MECHANICAL`, `T_CHEMISTRY`, `T_ELECTRICITY`, `T_EXPLOSIVES`,
`T_SMITH`, `T_THERAPEUTICS`, generic nested/entity/template cases, and update
triage. Keep P11-5 markup normalization and P12-1 line/paragraph behavior
idempotent.

Allowed write only: `backend/talent_scaling/wikitext.py`,
`backend/test_talent_scaling.py`, and optionally append the P12-3 outcome to
`backend/talent_scaling/docs/phase12-triage.md`.

Acceptance: full unit suite passes; combined/base projections and pagegen
match D6; mapped description scan has `0` `''* ` pseudo-list hits and `0`
raw tags/entities/whitespace/non-idempotence; templates/placeholders/notes/
paragraph separation preserved; no tracked artifacts; commit once with
`fix(talent-scaling): normalize italic pseudo-lists`.

## Card P12-4 — QA, evidence, and closeout — **done**

Commit: docs closeout (this docs commit). Outcome: full suite `943` tests OK
(`6` skipped), `test_talent_scaling.py` `768` tests OK (`3` skipped); frozen
`ts5-f6` combined/base projections match D6 exactly (zero bucket deltas;
combined `3,763 = 3263 ok / 53 no_annotation / 19 needs_manual / 0
unsupported / 342 literal / 86 variable`; base `2,675 = 2332 / 21 / 19 / 0 /
243 / 60`; mapped pagegen `1,303/1,303`; all pagegen `1,437/1,488`; base
`1,011/1,040`). Generalized scans using the pinned `8a2b5aa4` cache snapshot:
adjacent-defect pages `0` (`16` pre-existing exception pages / `67` pairs plus
`6` P12-3 bullet-list pages / `98` pairs = `22` pages / `165` pairs);
`''* ` hits `0` with `104` items preserved across the six bullet pages;
slot-aware simple/unreviewed loose arithmetic `0` (`40 -> 0`, `35` complex
rows unchanged/out of scope; raw desc-text regex counts reported separately);
raw tags/entities/tabs/CR/blank-runs/non-idempotence/placeholders/unresolved
`<x>`/edge whitespace `0`; `error!` `0`; templates `1,244` pages; notes `88`
pages / `115` notes; `existing_notes` `11` preserved; `22/22` `ctwd`
dispositions with only approved fractional `T_FIERY_GRASP:1`. Fresh quick diff
`/tmp/opencode/phase12-quick-talents-wiki.diff` (`22,572` bytes; sha256
`8ca46c51…b241efd`): same `30` selected pages, `27` changed / `3` unchanged
(`1.7.6` `8/2`, `no-version` `10/0`, `outdated` `9/1`), generated-side
adjacent/pseudo-list defects `0`. Pinned `tome-1.7.6` clean at `624a6732`;
frozen phase-1 hashes unchanged; no tracked artifacts or code/test/fixture/wiki
changes. Report: [`phase12-report.md`](phase12-report.md). Remaining: `51`
unmapped / `72` blockers, `Template:Trap` publication gate, and broad
parity/formula backlog.

Depends: P12-1, P12-2, P12-3 merged.

Target: run full unit suite, full frozen `ts5-f6` combined/base projection and
pagegen checks, all generalized defect scans (single-newline adjacency,
loose arithmetic, italic pseudo-lists, raw tags/entities/whitespace/
non-idempotence/notes/templates/links), and generate a fresh private 30-page
quick diff at `/tmp/opencode/phase12-quick-talents-wiki.diff` with the same
seed `20261218` / 10 each 1.7.6 / no-version / outdated convention. For loose
arithmetic, report the targeted P12-2 simple/unreviewed scan as `0` and
separately report the `35` pre-existing complex multi-op/function/
template-product expression rows as unchanged/out-of-scope. Write
`phase12-report.md` and update plan/triage/tasks/assumptions/README/
orchestrator to complete/closed; record before/after counts, scans, file
scope, evidence, and remaining backlog/publication gates. Do not edit code,
tests, fixtures, wiki pages, or artifacts.

Allowed write only: `backend/talent_scaling/docs/phase12-report.md`,
`phase12-plan.md`, `phase12-triage.md`, `phase12-tasks.md`,
`assumptions-and-open-questions.md`, `README.md`, `orchestrator.md`, plus
private scratch/evidence under `/tmp/opencode/`.

acceptance: full suite passes (`929+` expected, no new failures); measured
combined/base counts match D6; mapped pagegen `1,303/1,303`; all pagegen
`1,437/1,488`; base pagegen `1,011/1,040`; targeted generalized scans `0`
(and loose-arithmetic complex out-of-scope rows reported separately as
unchanged); fresh diff exists and is reported; docs links/statuses/counts
reconcile; no tracked artifacts; pinned `tome-1.7.6` clean. Commit once with
`docs(talent-scaling): close phase 12 output polish`.
