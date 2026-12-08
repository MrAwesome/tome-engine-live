# Phase 4 task board

Status: B3, B4, and C3 complete; phase 4 code cards are done. Publication and
the wiki `Template:Ctl` edit remain out of scope. Base:
`talent-scaling-extraction` after the phase-3 closeout (`4305e31`). Starting
point: [`phase3-report.md`](phase3-report.md) section 8. Playbook:
[`orchestrator.md`](orchestrator.md). Previous board:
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
- Contexts may resolve a slot only when its prior reason is a verification gap
  (`no_transform_fit`, `stat_derived_arguments`). `conditional_value`,
  `transform_unsupported`, and `ambiguous_*` keep their sampled status even if an
  expression happens to fit the grid. The sample benchmark therefore reads
  326/332, not 332/332.
- B4 acceptance uses `--detail full` because summary artifacts omit calls; the
  publication corpus still needs a decision between full detail and targeted x
  evidence in summary.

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

Outcome (merged `11c5052`): +17 `ok` slots (base 14, DLC 3), all
`sampled` -> `ok`. Clamps `clampmin` 4 base/1 DLC; `subfrom:100` 6 base/0 DLC;
`mul100` + `subfrom:100` 4 base/2 DLC; `clampmax` 0. Of the 17, 10 are
`composite_arithmetic` and 7 are `accessor_return_unrecorded` slots recovered by
the same allowlist. The 141 composite rows end at 10 `ok`, 102
`no_transform_fit` (arithmetic wraps an unrecorded helper/accessor), 21
`conditional_value`, 5 `ambiguous_composition`, 2 `ambiguous_call`, 1
`transform_unsupported`. Plain multiply/divide recovered nothing new: the 89
primary-subset rows either already resolve or wrap unrecorded helpers. Zero
existing `ok` fragments changed; `T_DREAM_CRUSHER:3` stays
`no_transform_fit`.

Evidence rule (user decision 2026-12-08): `subfrom:100` is accepted on exact
all-context reproduction plus an integer constant and a reviewer-verified
talent-local citation (the 12 slots are tabulated in `record.py`); clamps also
require an observed endpoint crossing. The numeric guard cannot enforce the
citation table, so any future accepted `subfrom` slot needs the same citation
review; the rest fail closed with the prior sampled reason.

## Card B4 — recover the missing `x` input for manual `cl`/`cs`

Depends: B3 merged (`11c5052`). Merged at `2cc683b`.

Target: up to 166 `needs_manual` slots (base 158, DLC 8; `cl` 86, `cs` 80), all
`x` with reason `no_contexts`. Root cause confirmed during board refresh:
`export.load_rows` only reads `contexts.json`, but `extract --all` writes
`contexts.jsonl`, so `xexpr.resolve` returns `no_contexts` before it ever
looks at the source. Separately, `xexpr.source_path` resolves base source
strings (`@1.7.6/data/...`) but not DLC strings (`@1.7.6/data-<addon>/...`).

Attempt a source-expression candidate for `x` only if it reproduces every
recorded context; otherwise leave the slot manual with a precise reason. Do not
special-case talents and do not bypass the `stat_derived_arguments` guard.
Sources: `Combat.lua:1521` (`combatLimit`), `Combat.lua:1505` (`combatScale`).

Write only:

- `backend/talent_scaling/export.py`
- `backend/talent_scaling/xexpr.py`
- `backend/test_talent_scaling.py`
- scratch/JSON under `/tmp/opencode/ts4-b4/` (not git)

Do not change `backend/talent_scaling/lua/`, the CLI, `record.py`, `wiki.py`,
fixtures, or generated artifacts.

Do:

- Load contexts from `contexts.jsonl` as well as `contexts.json`. Aggregate by
  `context_id`; if the same id appears with different hashes, fail closed for
  the affected slots and report it.
- Contexts also unlock context-dependent expressions that `wiki.verify_expression`
  could not check in the `--all` pipeline, because that pipeline previously
  passed `contexts=None`. The 92-talent sample pipeline writes `contexts.json`
  and was already context-aware. Accept the resulting `sampled` -> `ok` moves as
  part of this bug fix, report them separately with the prior sampled reason,
  and require the existing all-context verification. Do not suppress them by
  gating `wiki.verify_expression`; that would regress the sample export.
- Resolve DLC source strings to the addon source tree (the `--addons-source`
  directories or the generated overlay), keeping the path-escape rejection and
  base-string behaviour intact.
- Keep the existing candidate/verification path: every context must reproduce,
  ambiguous and unverifiable candidates stay manual with their reason.
- Tests: jsonl aggregation, duplicate-id handling, DLC source resolution, base
  resolution unchanged, and one slot that must stay manual.

Acceptance:

- 0 slots with reason `no_contexts` in both base and base+DLC exports.
- Report `needs_manual` -> `ok` and `sampled` -> `ok` counts separately per
  scope. Every moved slot must pass the existing all-context verification; no
  bucket moves for any other reason.
- Leftover manual reasons (`no_source_candidate`, `ambiguous_x_candidate`,
  unverifiable codes) with counts.
- Bucket identity in both scopes; zero existing `ok` fragment changes;
  base-subset parity; full runs 0 failures; pinned tree clean.
- The sample export must keep its prior coverage except for reason-preserved
  slots; with the reason gate this is 326/332, 0 manual (see Outcome).
- Report the 8 DLC manual slots separately: recovered or precise reason.

Return: commit hash, per-scope manual->ok counts, leftover reasons, bucket
totals, and any source string that still does not resolve.

Outcome (merged `2cc683b`): acceptance used `--detail full` because summary
artifacts omit per-context calls. Base `1885/219/401/158/2/14` ->
`2212/219/182/50/2/14`; combined `2752/327/508/166/2/14` ->
`3127/327/247/52/2/14`. Manual -> `ok` 108 base / 114 combined; sampled ->
`ok` 219/261, restricted to prior reasons `no_transform_fit` (218/260) and
`stat_derived_arguments` (1/1). `conditional_value`, `transform_unsupported`,
and `ambiguous_*` slots do not move. Zero existing `ok` fragments changed; base
subset parity 2679/2679; 0 `no_contexts`; 0 extraction failures.

Leftover manual: base 50 (`no_source_candidate` 35 from `=[C]` callers,
`unverified_x` 15); combined 52 (`35` / `17`). The 8 DLC manual slots split
6 recovered, 2 `unverified_x`: `T_EMERGENCY_STEAM_PURGE:3`
(`math.min(self:getSteam(), 50)`) and `T_SUPERNOVA:3`
(`self:getTalentLevel(t) * self:getNegative()`).

The sample scorecard intentionally moves 332 -> 326: six slots previously
accepted through the sample pipeline (`contexts.json`) carry prior
`conditional_value` (`T_BLENDED_THREADS:0`, `T_DIMENSIONAL_SHIFT:0`,
`T_GOLEM_ARMOUR:1/2/3`) or `transform_unsupported` (`T_PREDATOR:3`) and now stay
sampled. No other sample slot changed.

Follow-up: the full-index `--detail summary` path still drops calls, so these
recoveries require full-detail artifacts for export. Decide whether the
publication corpus uses full detail or whether summary should retain targeted
`cl`/`cs` x evidence.

## Card C3 — page-parity re-audit on the B4 export

Depends: B4 merged (`2cc683b`). The `Template:Ctl` wiki edit is **not** a
dependency for the audit: the audit is read-only against the local cache, and
the 2026-12-07 decision already assumes the fifth mastery parameter works. The
edit only gates publishing mastery fragments. Read-only.

Re-run the C1 audit (`/tmp/opencode/ts3-c1/audit.py`, cache mapping, and its
0.5% tolerance rule) against the B4 export instead of the frozen phase-2
export. Inputs:

- `/tmp/opencode/ts4-b4/combined-full-after4/{slots,talents}.json` (3,769
  slots, 3,127 `ok`)
- `/tmp/opencode/ts4-b4/base-full-after4/{slots,talents}.json` (2,679 slots,
  2,212 `ok`)
- `/home/glenn/code/tome-wiki-updates/talents` (read-only; do not fetch the
  live wiki)
- `backend/talent_scaling/fixtures/sample-v1.json`

Write only `backend/talent_scaling/docs/phase4-page-parity.md` and scratch
under `/tmp/opencode/ts4-c3/`. Do not edit `phase3-page-parity.md`, code,
fixtures, or wiki pages.

Do:

- Keep the C1 comparison rules and mismatch classes so the two audits are
  comparable. Report the sample and full combined rows separately.
- Treat the 5-arg `ctl` mastery as supported: the five formerly blocked pages
  are `updatable, pending template edit`, not formula mismatches. Keep
  `T_RETCH` accounted for once.
- Report new publishable counts after B4, mismatch instances by class, and any
  formula/engine-review pages. Flag any page whose mismatch is caused by a B4
  recovery rather than staleness.
- Reconcile all denominators; no page is called correct on a fitted match.

Acceptance: a committed report with the updated coverage table, mismatch
classes, Ctl handling, and a publication-planning split; no wiki or code edits;
counts reconcile with the B4 export; a final cache refresh is still required
before publication.

Outcome (merged `9e496f5`): report at
[`phase4-page-parity.md`](phase4-page-parity.md). Comparable pages 1,201
(was 1,153); zero-mismatch 675, mismatch 526, instances 876 (stale 386,
template-choice 428, formula 62). Publishable now 1,149; after the Ctl edit
1,153. 48 pages need formula/engine review, with 9 new after B3/B4 and 2
substantive (`T_STONE_WALKING`, `T_WAVE_OF_POWER`). 163 of the 375 B4
recoveries are shapes outside the direct comparison; 61 stale instances are
recovery-caused. The audit needed no wiki edit; the `Template:Ctl` change only
gates publishing.

## Wave log

- 2026-12-07: board created. C2 assumed working; no repo change. B3 is the
  first dispatch. B4 and C3 are queued placeholders.
- 2026-12-08: C3 merged at `9e496f5` (worktree `ts4-c3`); read-only re-audit
  against the B4 export, no wiki edit. The card no longer waits on the
  `Template:Ctl` edit, because that edit gates publishing, not comparison.
  Comparable 1,201; publishable 1,149 now / 1,153 after Ctl; 48 formula pages.
- 2026-12-08: B4 merged at `2cc683b` (worktree `ts4-b4`) after QA and two
  reviewer rounds. Root cause: the `--all` pipeline wrote `contexts.jsonl`
  while `export.load_rows` read only `contexts.json`, so every `cl`/`cs` x slot
  reported `no_contexts` and no expression was context-verified. DLC source
  strings also had no resolver. Combined buckets `2752/327/508/166/2/14` ->
  `3127/327/247/52/2/14`; base `1885/219/401/158/2/14` ->
  `2212/219/182/50/2/14`. 468 tests (6 skipped in the worktree); sample 326/332
  with six reason-preserved slots; full-detail runs 0 failures; parity; pinned
  tree clean.
- 2026-12-08: B3 merged at `11c5052` (worktree `ts4-b3`) after QA and two
  reviewer rounds. Combined buckets `2735/525/166/327/2/14` ->
  `2752/508/166/327/2/14`; base `1871/415/158/219/2/14` ->
  `1885/401/158/219/2/14`. 457 unit tests (6 skipped in the worktree); sample
  332/332; full base and base+DLC 0 failures; base-subset parity 2679/2679;
  pinned tree clean. Reviewer's only open item was that the citation table is
  review evidence, not a runtime gate; recorded as a decision above.

## Handoff format (10 lines maximum)

```text
TASK: <card id>
FILES: <paths changed, or "none">
ACCEPT: <command or check> -> <pass/fail + key numbers>
COUNTS: <ok/static/sampled/manual/conditional/unsupported before -> after>
DEVIATIONS: <anything not done as written, with the reason>
FOLLOW-UP: <next card or decision needed>
```
