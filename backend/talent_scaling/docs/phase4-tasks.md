# Phase 4 task board

Status: not started. Base: `talent-scaling-extraction` after the phase-3
closeout (`4305e31`). Starting point: [`phase3-report.md`](phase3-report.md)
section 8. Playbook: [`orchestrator.md`](orchestrator.md). Previous board:
[`phase3-tasks.md`](phase3-tasks.md).

This board belongs to the talent-scaling subproject. Do not use
`docs/builder-tasks.md` or dispatch `builder-*` children.

## Start here

0. Commit board or doc edits before creating card worktrees, so each child sees
   the same base.
1. Confirm the pinned source and clean tree:

   ```sh
   export TOME_ROOT=/home/glenn/code/t-engine4-worktrees/tome-1.7.6
   git -C "$TOME_ROOT" describe --tags --always --dirty
   git -C "$TOME_ROOT" rev-parse HEAD
   ```

   Expected: `tome-1.7.6`, commit `624a67329f`, no dirty suffix.
2. Create one worktree per card and move its child into it.
3. Run one full engine extraction at a time. Give every run a unique `--out`
   under `/tmp/opencode/` or `backend/talent_scaling/.artifacts/`.
4. Compare against the frozen phase-3 artifacts in
   `/tmp/opencode/next-phase-2/final-dlc-{base,combined}` and their
   `final-dlc-sha256.json`.

## Decisions

- `Template:Ctl` mastery parameter is assumed working (2026-12-07 decision in
  `assumptions-and-open-questions.md`). Do not block a repo card on it. The
  wiki edit is deferred; re-run the page-parity audit after it lands.
- Exact-only formulas. A sampled slot with a precise reason beats a guessed
  formula. No `ok` slot may change bucket or fragment without an explicit,
  reviewed reason.
- Do not move `static`, `conditional`, or `unsupported` slots unless the card is
  about that bucket.
- Artifacts stay private. No wiki edits and no publication in this phase.

## Card B3 — arithmetic post-transforms around recorded primitives

Depends: none. First phase-4 card.

Target: the 141 `composite_arithmetic` sampled slots in
[`phase3-gap-report.md`](phase3-gap-report.md) (base 103, DLC 38). The primary
subset is multiply/divide scaling, 89 slots: multiply by 100 (`x * 100`,
`100 * x`) 65, divide by a numeric constant without a multiply-by-100 24.

Write only:

- `backend/talent_scaling/record.py`
- `backend/talent_scaling/wiki.py`
- `backend/talent_scaling/validate.py`
- `backend/test_talent_scaling.py`
- scratch/JSON under `/tmp/opencode/ts4-b3/` (not git)

Do not change `backend/talent_scaling/lua/`, the exporter CLI, fixtures, or
generated artifacts. If a transform cannot be expressed from already-recorded
values, leave the slot sampled and report it; do not widen the recorder.

Do:

- Implement allowlisted arithmetic transforms one at a time, in this order:
  1. multiply/divide by a numeric constant (the 89-slot subset),
  2. `100 - x`,
  3. `math.min` / `math.max` clamps.
- Cite the engine source for each transform: `Combat.lua:1544`
  (`combatTalentScale`), `Combat.lua:1606` (`combatTalentLimit`),
  `Combat.lua:1505` (`combatScale`), `Combat.lua:1521` (`combatLimit`), plus the
  exact talent-local expression that adds the arithmetic.
- Operation order and rounding must match the source expression. Verify every
  recorded context reproduces the formatted value; a transform that only fits
  the samples fails closed and stays sampled.
- Keep existing precedence: single calls, constant ratios, and plain offsets
  keep their current resolution. New transforms must not silently re-render an
  existing `ok` slot. List any `ok` fragment that changes and why; prefer zero.
- Keep the sampled reason when no recorded primitive exists. Do not move
  `static`, `conditional`, `needs_manual`, or `unsupported`.
- Add regression tests: accepted transform emits the expected wrapper/fold,
  wrong operation order is rejected, a clamp without recorded endpoints stays
  sampled, and existing scale/offset behaviour is unchanged.
- Run the 92-talent sample and full base + DLC extractions with unique output
  directories. Full runs must have 0 failures and base-subset parity.

Acceptance:

- Bucket identity holds in both scopes (`ok + static + sampled +
  needs_manual + conditional + unsupported` = slot total).
- Every moved slot is `sampled` -> `ok`; all other buckets are unchanged.
- Report per-transform added-slot counts (base/DLC), total added slots, and any
  slot left sampled with its reason.
- No unreviewed `ok` fragment change. Any reviewed change is listed explicitly.
- Tests pass; pinned source tree clean; wiki cache untouched.

Return: commit hash, per-transform counts, bucket totals before/after, cited
sources, and any transform left out with the reason.

## Card B4 — recover the missing `x` input for manual `cl`/`cs`

Depends: B3 merged. Not started.

Target: up to 166 `needs_manual` slots (base 158, DLC 8; `cl` 86, `cs` 80), all
`x` with reason `no_contexts`. Attempt a source-expression candidate for `x`
only if it reproduces every recorded context; otherwise leave the slot manual.
Do not bypass the `stat_derived_arguments` guard. Sources:
`Combat.lua:1521` (`combatLimit`) and `Combat.lua:1505` (`combatScale`).

Write set and acceptance to be filled in when B3 merges and the gap report is
re-checked.

## Card C3 — post-`Template:Ctl` page-parity re-audit

Depends: the `Template:Ctl` wiki edit landing. Not started. Read-only.

Re-run the C1 audit (`/tmp/opencode/ts3-c1/audit.py` and its cache mapping) once
the fifth mastery parameter is live, then update
[`phase3-page-parity.md`](phase3-page-parity.md) or a phase-4 successor. Do not
publish from the audit; publication remains a separate reviewed batch.

## Wave log

- 2026-12-07: board created. C2 assumed working; no repo change. B3 is the
  first dispatch. B4 and C3 are queued placeholders.

## Handoff format (10 lines maximum)

```text
TASK: <card id>
FILES: <paths changed, or "none">
ACCEPT: <command or check> -> <pass/fail + key numbers>
COUNTS: <ok/static/sampled/manual/conditional/unsupported before -> after>
DEVIATIONS: <anything not done as written, with the reason>
FOLLOW-UP: <next card or decision needed>
```
