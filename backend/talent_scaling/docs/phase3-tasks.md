# Phase 3 task board

Status: complete. C2 is assumed working (2026-12-07); its wiki edit is deferred.
Base: `talent-scaling-extraction` at `b550691` (the phase-3 plan commit; the
plan text's `696fd31` is the pre-plan code baseline). Plan:
[`phase3-plan.md`](phase3-plan.md). Playbook:
[`orchestrator.md`](orchestrator.md). Closeout:
[`phase3-report.md`](phase3-report.md). Next phase board:
[`phase4-tasks.md`](phase4-tasks.md).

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
   C2 is wiki-side and assumed working, not repo work.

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

- [x] A1 — DLC runtime and manifest support — merge `fe2c952` (`3c12cd3`,
      `dcfffcb`); 438 tests, base buckets unchanged, DLC 4 addons / 2,094
      engine / 1,488 visible / 3,769 slots
- [x] A2 — freeze the supported DLC baseline — merge `e502f0d` (`1550ae3`);
      frozen at `/tmp/opencode/next-phase-2/final-dlc-{base,combined}`,
      base subset identical
- [x] B1 refresh — gap report re-run on the frozen baseline — merge `e3add91`
      (`1b742fe`); numbers unchanged, provisional wording removed
- [x] B2 — gtl accessor capture — merge `ad0aa2a` (`790d791`); +5 ok
      (base +4, DLC +1), 5 sampled recovered, 3 approved OK fragments corrected
      to `{{gtl|10|50|raw}}`
- [x] C1 — page parity audit (read-only) — merge `73083f6` (`07e49fb`); 1,286
      talents compared, 699 zero-mismatch, 5 Ctl-blocked, 40 formula-review
- [x] C2 — `Template:Ctl` mastery dependency — assumed working (2026-12-07);
      wiki edit deferred, exporter unchanged, re-audit after it lands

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

## Card B2 — recovery spike: gtl accessor capture

Status: target chosen 2026-12-07 by the user after B1 review. Scope narrowed
from the report's 302-slot accessor shape to what a wiki template can actually
encode: explorer measurement (`talent-scaling-explore`, 2026-12-07) showed only
`getTalentLevel` / `getTalentLevelRaw` map to a template (`{{gtl}}`,
`docs/wiki-templates.md:36`); radius/duration/power/summon/chance/dam/incStats
returns have no template and must stay sampled or unsupported, never static.

Depends: A1 merged (baseline extractor) and B1 reviewed; can run after A2's
frozen artifacts exist.

Write only:

- `backend/talent_scaling/record.py`
- `backend/talent_scaling/expr.py`
- `backend/talent_scaling/wiki.py`
- `backend/test_talent_scaling.py`

Do not edit `backend/server.py`, `backend/lua/**`, `frontend/**`, shared API
types, the pinned TOME_ROOT tree, or the phase docs.

Facts already established, do not re-derive:

- `trace.lua:40-64` already records `getTalentLevel` / `getTalentLevelRaw` reads
  with `fn/args/result/result_exact/caller/depth/parent`.
- `record.py:1594-1596` and `:1740-1742` correlate a unique observation into
  `slot.call`; `wiki.py:444-466` already emits
  `{{gtl|min|max[|raw]}}` for `kind == "observation"` with those two functions,
  and marks other observations `unsupported` with a precise reason.
- The remaining gap is correlation/capture, not the template: sampled slots
  whose `tformat` argument is exactly one of those accessors come out
  `no_transform_fit` / `call: null`. Explorers measured 15
  `getTalentLevelRaw` sub-callers and 36 `gtl`-family slots (report:76-77,93).
- Engine citations for the accessors:
  `game/engines/default/engine/interface/ActorTalents.lua:906`
  (`getTalentLevelRaw`), `:880`-region (`getTalentLevel`), and
  `game/modules/tome/data/talents.lua:43-53` for the origin tag (unchanged).

Do:

- Make the exact accessor call a first-class argument: when a slot's source
  expression is exactly a `getTalentLevel` / `getTalentLevelRaw` observation
  (no arithmetic, no discarded value, no other call in that argument), correlate
  the recorded per-context return values and emit the existing `{{gtl}}`
  fragment with `min`/`max` from the measured grid and `raw` only for
  `getTalentLevelRaw`.
- Keep the emitted fragment verified against every recorded context, not only
  the endpoints: a fragment that does not reproduce each context's value stays
  sampled with a precise reason.
- Fail closed: unknown accessors, wrapped values, arithmetic around the
  accessor, missing per-context evidence, or a non-integer range outside the
  documented `gtl` form stay sampled with the original reason code.
- Preserve every existing OK slot and the static/conditional/unsupported and
  `needs_manual` counts unless the card explicitly moves a sampled slot to OK.
- Add regression tests: exact-accessor slot becomes OK `gtl`; wrapped/arithmetic
  accessor stays sampled; `getTalentRadius` stays sampled/unsupported; unknown
  accessor fails closed; no proxy return values from the accessor.
- Run the 92-talent sample, then the full base + DLC index; report added slots,
  changed slots, new sampled reasons, and base-vs-DLC deltas.

Acceptance:

- `python3 -m unittest discover -s backend -p 'test_*.py'` passes.
- The sample and full base + DLC runs have 0 failures and full parity.
- Buckets reconcile: sampled + manual + unsupported + static + conditional + ok
  equals the export slot total; OK increases only by slots moved from sampled.
- Every new OK slot is `gtl` with a measured range and cited accessor.
- Pinned `tome-1.7.6` worktree clean.

Return: commit hash, test count, slot deltas, changed statuses, new sampled
reasons, and deviations.

## Card C1 — page parity audit (read-only, gated)

Gated: starts only after B2 merges and the user gives a wiki-batch go-ahead.
Do not start from the plan alone.
Detail: [`phase3-plan.md`](phase3-plan.md) → Workstream C → Card C1.

Write only:

- `backend/talent_scaling/docs/phase3-page-parity.md`

Do not edit wiki pages or generated wiki text.

Return: report path, mismatch classes, pages updatable without a template change,
and pages blocked on `Template:Ctl`.

## Card C2 — `Template:Ctl` mastery dependency (assumed working)

Wiki-side task, not a repository card. Per the 2026-12-07 decision, treat the
fifth positional mastery parameter as working and do not block any repo card on
it. Keep the exporter unchanged unless the agreed template syntax changes. When
the wiki edit is scheduled, test only under `User:Gleesus`, then re-run the C1
audit before publishing mastery fragments.

## Wave log

- 2026-12-07 wave 1: A1 and B1 dispatched from `acca12e`; B1 merged at
  `752616e` after QA reconciliation and reviewer sign-off, using the provisional
  DLC artifacts. A1 merged at `fe2c952` (`3c12cd3`, `dcfffcb`) after QA and
  reviewer sign-off.
- 2026-12-07 wave 2: A2 merged at `e502f0d` (frozen base+DLC baseline under
  `/tmp/opencode/next-phase-2/final-dlc-{base,combined}`); B1 refreshed on the
  frozen numbers at `e3add91`; B2 merged at `ad0aa2a` after the user approved
  the raw-axis gtl rule and the three corrected OK fragments.
- 2026-12-07 wave 3: C1 merged at `73083f6` (`61b7563`, `07e49fb`) after the
  user's wiki-batch go-ahead; read-only audit against the local wiki cache, no
  page edits. Phase closeout written in `phase3-report.md`. C2 stayed
  wiki-side.
- 2026-12-07 phase close: the user directed us to assume the `Template:Ctl`
  mastery parameter works and to treat the wiki edit as a deferred trivial
  change. No repo or exporter change; C2 is no longer a blocker. Phase 3 board
  closed; next phase board is `phase4-tasks.md`.

## Phase acceptance

Phase 3 is complete when:

- DLC loading is committed, allowlisted, version-gated, hash-recorded, and
  reproducible;
- base-only and base + DLC full runs are frozen with 0 failures and full parity;
- the base subset is unchanged by DLC loading;
- the gap report reconciles every slot and names an evidence-based next target;
- page parity and `Template:Ctl` remain explicitly gated, not silently started.
