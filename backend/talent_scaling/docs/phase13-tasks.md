# Phase 13 task board: resolved-slot talent symbol links

Status: complete, closed 2026-12-20. Phase 12 is complete and closed at
`b3eefbf` ([`phase12-report.md`](phase12-report.md)). Base:
`talent-scaling-extraction` branch tip containing this board (on top of
`b3eefbf`). Commit these phase-13 docs on the branch tip before creating card
worktrees; use the current branch tip for every worktree. Closeout report:
[`phase13-report.md`](phase13-report.md).

Playbook: [`orchestrator.md`](orchestrator.md). Plan:
[`phase13-plan.md`](phase13-plan.md). Triage:
[`phase13-triage.md`](phase13-triage.md). Unmapped backlog:
[`unmapped-backlog.md`](unmapped-backlog.md).

This is the talent-scaling subproject. Do not use the builder board or
dispatch `builder-*` children. Do not edit wiki pages, do not push, do not
commit generated artifacts, do not run the engine.

## Baseline and artifacts

Frozen ts5-f6 combined projection: `3,763` slots = **phase-12 final measured
`3263 ok / 53 no_annotation / 19 needs_manual / 0 unsupported / 342 literal /
86 variable`**; base `2,675` = `2332 / 21 / 19 / 0 / 243 / 60`; mapped pagegen
`1,303/1,303`; all pagegen `1,437/1,488`; base pagegen `1,011/1,040`. Only
`51` unmapped talents (`72` blockers) remain tracked in
[`unmapped-backlog.md`](unmapped-backlog.md). No engine rerun is needed.

Private snapshots: `/tmp/opencode/phase12-current-export` and pinned wiki cache
`/tmp/opencode/phase12-wiki-cache-8a2b5aa4/talents` (from commit `8a2b5aa4`).
The live wiki cache repo is externally dirty/advanced and must not be edited.

Measured phase-13 link scope: `Extension` = `37` slots / `34` mapped pages;
`Resilience` = `10` slots / `10` mapped pages; total `47` slots / `44` pages.
`T_STONE_FORTRESS` raw prose contains `"Resilience of the Dwarves"` and must
remain unlinked. Details/per-slot list are in
[`phase13-triage.md`](phase13-triage.md).

## Decisions and rules

- **D1 — Explicit map only.** `Extension` -> `[[Extension (talent)|Extension]]`;
  `Resilience` -> `[[Resilience (talent)|Resilience]]`. No arbitrary talent
  name/prose auto-linking; unmapped tokens unchanged.
- **D2 — Resolved slot text only.** Link in pagegen slot substitution, never in
  raw description prose/templates, notes, existing notes, or raw records;
  `T_STONE_FORTRESS` prose stays bare.
- **D3 — Protect constructs/idempotence.** Mask templates/links/placeholders/
  `<noinclude>` during replacement; deterministic/idempotent; preserve P12-1/
  P11-5 behavior.
- **D4 — Buckets/pagegen preserved.** Expected D6 counts unchanged (see
  baseline). No tracked artifacts, engine run, wiki edits, or push.
- **D5 — Triage/closeout evidence.** Card appends outcome to triage; P13-2
  measures links/scans and closes docs without code edits.

## Card P13-1 — resolved-slot talent symbol links — **done**

Commit: `5728a01`. Outcome: explicit `wikitext.TALENT_SYMBOL_TITLES` map and
masked/idempotent `link_talent_symbols` applied only to resolved slot text in
`pagegen._render`; raw prose/templates/links/placeholders/`<noinclude>`,
records, notes, and existing notes preserved; mapped generated desc has
exactly `47` aliases on `44` pages (`Extension` `37`/`34`, `Resilience`
`10`/`10`), `T_STONE_FORTRESS` raw prose stays bare, 0 malformed/other/raw-
prose links or existing scan regressions; D4 buckets/pagegen unchanged; 951
tests OK (6 skipped).

Depends: phase-13 docs committed.

Target: implement the explicit symbol→wiki-title link map and boundary helper
for resolved slot text; apply it in `pagegen._render` before description
normalization. Emit `[[Extension (talent)|Extension]]` and
`[[Resilience (talent)|Resilience]]` for mapped symbols in resolved slot text
only. Protect templates/links/placeholders/`<noinclude>`; keep output
deterministic/idempotent; preserve raw records/notes/prose and all existing
whitespace/markup guarantees. Add focused tests for `T_STOP`/`T_WEAPON_MANIFOLD`
(`Extension`), `T_WAR_HOUND`/other summon rows (`Resilience`), protected
constructs, longer-word/unmapped tokens, `T_STONE_FORTRESS` prose exclusion,
raw immutability, and repeated-call idempotence. Update old pagegen
expectations that encoded bare symbols.

Allowed write only:
- `backend/talent_scaling/pagegen.py`
- `backend/talent_scaling/wikitext.py`
- `backend/test_talent_scaling.py`
- optionally append the P13-1 outcome to
  `backend/talent_scaling/docs/phase13-triage.md`.

Acceptance: `python3 -m unittest discover -s backend -p 'test_*.py'` passes
(>=943 OK, 6 skipped); frozen combined/base projections and pagegen match D4;
mapped generated desc link scan shows exactly `47` links across `44` pages
(`37` `Extension` links/34 pages and `10` `Resilience` links/10 pages), all
well-formed, no bare mapped symbol in resolved-slot text, and `0` links in raw
description prose (including `T_STONE_FORTRESS` Resilience prose); existing
raw-tag/entity/tab/CR/blank-run/non-idempotence/placeholder scans stay `0`;
templates/notes/existing_notes preserved; no tracked artifacts; commit once:
`feat(talent-scaling): link resolved-slot talent symbols`.

## Card P13-2 — QA/evidence and closeout — **done**

Commit: docs closeout (this docs commit). Outcome: full suite `951` tests OK
(`6` skipped), `test_talent_scaling.py` `776` tests OK (`3` skipped); frozen
`ts5-f6` combined/base projections match D4 exactly (zero bucket deltas;
combined `3,763 = 3263 ok / 53 no_annotation / 19 needs_manual / 0
unsupported / 342 literal / 86 variable`; base `2,675 = 2332 / 21 / 19 / 0 /
243 / 60`; mapped pagegen `1,303/1,303`; all pagegen `1,437/1,488`; base
`1,011/1,040`). Mapped generated-desc link scan over the `1,303` pages with the
pinned `8a2b5aa4` cache snapshot: exactly `47` links on `44` pages (`Extension`
`37`/`34`; `Resilience` `10`/`10`), exact aliases, `0` malformed/other links,
`0` bare mapped symbol in resolved-slot text, `0` raw-prose links;
`T_STONE_FORTRESS` prose `"Resilience of the Dwarves"` remains bare; raw
tags/known+any entities/tabs/CR/blank-runs/non-idempotence/placeholders/
unresolved `<x>`/edge whitespace/`error!` all `0`; templates `1,244` pages,
notes `88` pages / `115` notes, `existing_notes` `11` pages preserved; raw
records and slot fragments unchanged. Worktree commit `5728a01` changes only
`pagegen.py`, `wikitext.py`, `test_talent_scaling.py`, and triage; pinned
`tome-1.7.6` clean at `624a6732`; frozen phase-1 hashes unchanged; no tracked
artifacts; wiki cache untouched. Report: [`phase13-report.md`](phase13-report.md).
Remaining: `51` unmapped / `72` blockers, `Template:Trap` publication gate, and
broad parity/formula backlog; no active phase board.

Depends: P13-1 merged.

Target: independently re-measure link scope/scans, full suite, frozen D6
projection/pagegen, and clean checks; write `phase13-report.md`; update
phase13 plan/tasks/triage statuses and outcomes; add dated assumptions/decision
entry and update README/orchestrator pointer to phase 13 complete/closed with
no active phase board. Record raw vs generated link evidence, preserved
counts/scans, exact affected slots/pages, and remaining backlog/publication
gates. Do not edit code, tests, fixtures, artifacts, or wiki cache.

Allowed write only: `backend/talent_scaling/docs/phase13-report.md` (new),
`phase13-plan.md`, `phase13-tasks.md`, `phase13-triage.md`,
`assumptions-and-open-questions.md`, `README.md`, `orchestrator.md`, plus
private scratch/evidence under `/tmp/opencode/`.

Acceptance: full suite passes (>=943 OK, 6 skipped); D4 counts/pagegen exact;
mapped links exactly `47/44` with expected aliases and no malformed/unexpected
links; raw prose false positive remains bare; raw/tag/entity/whitespace/
non-idempotence/notes scans clean; tracked tree/pinned source clean; docs
reconcile; commit once:
`docs(talent-scaling): close phase 13 talent symbol links`.

## Handoff format

Return at most 10 lines: TASK, STATUS, COMMIT, FILES, ACCEPT, COUNTS/DELTAS,
SCANS/EVIDENCE, SCOPE/CLEAN, FOLLOW-UP.
