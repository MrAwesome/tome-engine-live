# Phase 3 task board

Status: not started. Base: `talent-scaling-extraction` at `b550691` (the
phase-3 plan commit; the plan text's `696fd31` is the pre-plan code baseline).
Plan: [`phase3-plan.md`](phase3-plan.md). Playbook:
[`orchestrator.md`](orchestrator.md).

This board belongs to the talent-scaling subproject. Do not use
`docs/builder-tasks.md` or dispatch `builder-*` children.

## Start here

0. Commit the orchestration docs (this board, `orchestrator.md`, agent files)
   before creating card worktrees, so each child sees the board at the same
   commit. Until then, children can read the board from the main workspace.
1. Confirm the pinned source and clean tree:

   ```sh
   export TOME_ROOT=/home/glenn/code/t-engine4-worktrees/tome-1.7.6
   git -C "$TOME_ROOT" describe --tags --always --dirty
   git -C "$TOME_ROOT" rev-parse HEAD
   ```

   Expected: `tome-1.7.6`, commit `624a67329f`, no dirty suffix.

2. Create one worktree per card and move its child into it.
3. Wave 1: A1 and B1 in parallel. Their write sets are disjoint; B1 must label
   the provisional DLC artifacts as provisional.
4. Wave 2: A2 after A1 merges. B2 only after B1 review and a user-picked target.
5. Wave 3: C1 only after B2 merges and with an explicit wiki-batch go-ahead;
   C2 is wiki-side, not repo work.

Do not run two full engine extractions concurrently. Give every run a unique
`--out` under `/tmp/opencode/` or `backend/talent_scaling/.artifacts/`.

## Decisions (2026-12-07)

The orchestrator treats these as settled; do not re-ask them.

1. **DLC layout:** every DLC run uses a generated overlay root under
   `/tmp/opencode/` that symlinks `engine`/`mod`/`data` and exposes the four DLC
   directories under `game/addons`. The pinned `tome-1.7.6` worktree stays
   untouched. This supersedes the older decision to copy addons into the
   worktree.
2. **Allowlist:** all four official DLCs (`ashes-urhrok`, `cults`, `orcs`,
   `possessors`). `possessors` records `addon_version: null`.
3. **Origin metadata:** per-talent `source_kind` + `addon_id` only; no source
   file/line index in phase 3.
4. **Priority:** B2 coverage after B1. C1 waits for B2 and a wiki-batch
   go-ahead.

## Status

- [ ] A1 — DLC runtime and manifest support
- [ ] A2 — freeze the supported DLC baseline
- [ ] B1 — full-index gap report (read-only)
- [ ] B2 — recovery spike (gated; needs B1 review + user target)
- [ ] C1 — page parity audit (gated; needs user go-ahead)
- [ ] C2 — `Template:Ctl` mastery dependency (queued; wiki-side, no repo card)

## Handoff format (10 lines maximum)

```text
TASK: <card id>
FILES: <changed paths>
ACCEPT: <command> -> pass|fail
DELTAS: <candidate/slot/bucket deltas vs the named baseline>
DEVIATIONS: <scope/spec deviations or "none">
FOLLOW-UP: <owner/card or "none">
```

## Card A1 — DLC runtime and manifest support

Depends: none.
Detail: [`phase3-plan.md`](phase3-plan.md) → Workstream A → Card A1.

Write only:

- `backend/talent_scaling/probe.py`
- `backend/talent_scaling/cli.py`
- `backend/talent_scaling/lua/probe.lua`
- `backend/talent_scaling/record.py`
- `backend/test_talent_scaling.py`

Do not edit the pinned engine tree, `backend/server.py`, shared renderer files,
or any generated artifact in git.

DLC smoke run uses the overlay root, not a modified pinned tree: the four
addons are discovered under `<overlay>/game/addons`, with `possessors`
recording `addon_version: null`.

Acceptance:

- `python3 -m unittest discover -s backend -p 'test_*.py'` passes.
- Base-only extraction still reports 1,041 candidates and the existing buckets.
- DLC smoke run sees four addons, 2,094 engine talents, and 1,488 visible
  talents.
- Full DLC run has 0 failures and 100% record-only parity; the base subset is
  identical to the base-only run.
- The pinned `tome-1.7.6` worktree is still clean (`git status --porcelain`
  empty).

Return: commit hash, test count, addon keys/hashes, base bucket comparison, DLC
counts, and any deviation.

## Card A2 — freeze the supported DLC baseline

Depends: A1 merged.
Detail: [`phase3-plan.md`](phase3-plan.md) → Workstream A → Card A2.

Write only:

- `backend/talent_scaling/docs/render-scope.md`
- `backend/talent_scaling/docs/assumptions-and-open-questions.md`
- `backend/talent_scaling/docs/wiki-templates.md` only if a DLC template note is
  actually needed

Do not change extractor code in this card.

Acceptance:

- Base-only and base + DLC runs complete with 0 failures and full parity.
- The base subset is unchanged from the pre-DLC baseline.
- DLC-only counts are recorded; movement from the provisional run is explained.
- Docs contain the reproducible overlay layout, commands, and artifact paths.

Return: commands, commit hash, base comparison, DLC/combined totals, doc paths.

## Card B1 — full-index gap report (read-only analysis)

Depends: A2 frozen artifacts, or the provisional artifacts explicitly labelled
provisional when run in wave 1.
Detail: [`phase3-plan.md`](phase3-plan.md) → Workstream B → Card B1.

Write only:

- `backend/talent_scaling/docs/phase3-gap-report.md`
- optional JSON under `/tmp/opencode/` (not git)

Do not change source code, fixtures, or committed artifacts.

Acceptance:

- `sampled` + `manual` + `unsupported` + `static` + `conditional` + `ok` equals
  the export slot total.
- Every sampled slot has exactly one shape and one precise reason.
- The report separates "publishable now" from "needs more work" and recommends
  at most three evidence-based fixes.

Return: report path, reconciled counts, top three recommendations, and any
bucket that could not be classified.

## Card B2 — recovery spike (gated on B1 shape)

B2 is the chosen priority after B1. Do not start until B1 is reviewed; the card
target still comes from B1's recommendation, not from this plan. The
orchestrator writes the card before dispatch, using B1's recommendation and
source citations.

The card must:

- implement exactly one high-yield shape from B1;
- cite the engine source for every new transform or accessor;
- verify the emitted fragment against the full recorded context grid;
- preserve all existing OK slots and the conditional/static buckets;
- fail closed on unknown helpers;
- add regression tests and run the 92-talent sample plus the full base + DLC
  index;
- report added slots, changed slots, and any new sampled reasons.

Return: commit hash, test count, slot deltas, changed statuses, and deviations.

## Card C1 — page parity audit (read-only, gated)

Gated: starts only after B2 merges and the user gives a wiki-batch go-ahead.
Do not start from the plan alone.
Detail: [`phase3-plan.md`](phase3-plan.md) → Workstream C → Card C1.

Write only:

- `backend/talent_scaling/docs/phase3-page-parity.md`

Do not edit wiki pages or generated wiki text.

Return: report path, mismatch classes, pages updatable without a template change,
and pages blocked on `Template:Ctl`.

## Card C2 — `Template:Ctl` mastery dependency (queued)

Wiki-side task, not a repository card. Keep the exporter unchanged unless the
agreed template syntax changes. Test only under `User:Gleesus`; do not publish
mastery fragments until the template change lands.

## Phase acceptance

Phase 3 is complete when:

- DLC loading is committed, allowlisted, version-gated, hash-recorded, and
  reproducible;
- base-only and base + DLC full runs are frozen with 0 failures and full parity;
- the base subset is unchanged by DLC loading;
- the gap report reconciles every slot and names an evidence-based next target;
- page parity and `Template:Ctl` remain explicitly gated, not silently started.
