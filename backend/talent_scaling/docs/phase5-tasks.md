# Phase 5 task board: deterministic generation for the remaining 75 pages

Status: active. P0 is merged at `e745eaf` and verified by the full base + DLC
export. A1 triage, A5a, A2, A3a, A3b, A6, A4-TRAP, A4-TRAPb, A5c, A4-SQRT,
A4-SR-COND, A4-COND-a, A4-COND-b, A5d, F1/A4-SR-COMP, F2a,
F2a-carriers, F2b-review, F2b-1, F2b-2, F2b-3, F2b-4, F2b-5, F2c-review,
F2c-1, F2c-2, F2d, F3, F4, F5, and F6 are complete. All 75 cohort pages
assemble with notes separated from `desc=`; publication is blocked on
`Template:Trap` and a publication decision. User decisions for Character Level,
PM/Extension, Unarmed, anomaly randomness, Shaloren Speed, variable text, and the
notes rule are resolved. Phase 4 closed at `d350b69`;
phase-5 scope was set by the user on 2026-12-09. The remaining formula/content
work is planned in [`phase5-formula-plan.md`](phase5-formula-plan.md).

Base: `talent-scaling-extraction` at `e745eaf` (P0 merged on top of `d872a87`).
Starting point: [`phase4-page-parity.md`](phase4-page-parity.md),
[`phase4-tasks.md`](phase4-tasks.md), the B4 export at
`/tmp/opencode/ts4-b4/combined-full-after4/`, the C3 audit at
`/tmp/opencode/ts4-c3/audit.json`, and `/tmp/talents-count.txt`.

P0 verification corpus:
`/tmp/opencode/ts5-p0/{base-full,combined-full}/` (full detail, 0 failures),
`/tmp/opencode/ts5-p0/audit.json`, and `/tmp/opencode/ts5-p0/wikidiff.diff`
(copied to `/tmp/wikidiff.diff`; the B4 version is `/tmp/wikidiff-b4.diff`).

A2/A5a projection corpus:
`/tmp/opencode/ts5-a2/{base-full,combined-full}/` and
`/tmp/opencode/ts5-a2/audit.json` (re-projected from the P0 artifacts with the
new literal channel; no engine rerun). A5a assembly scratch is under
`/tmp/opencode/ts5-a5a/`.

A3a projection corpus:
`/tmp/opencode/ts5-a3a/{base-full,combined-full}/` and
`/tmp/opencode/ts5-a3a/audit.json`.

A3b projection corpus:
`/tmp/opencode/ts5-a3b/{base-full,combined-full}/` and
`/tmp/opencode/ts5-a3b/audit.json`.

Full engine rerun checkpoint (2026-12-10, branch `656b633`):
`/tmp/opencode/ts5-a7-rerun/{base-full,combined-full}/`, generated overlay
`/tmp/opencode/ts5-a7-rerun/overlay/`, and projected exports
`/tmp/opencode/ts5-a7-rerun/{base-export,combined-export}/`. Both runs had 0
failures; `phase1.jsonl` hashes match P0 exactly.

2026-12-12 artifact refresh: a host restart wiped `/tmp/opencode`. The current
durable corpus is `backend/talent_scaling/.artifacts/ts5-post-f2b2/`; both full
runs again had 0 failures, and the combined projection reconciles at `3161 ok /
502 no_annotation / 39 needs_manual / 14 unsupported / 53 literal` over
`1488` talents / `3769` slots. Projected at the F4 merge (`6a4a50a`) the same
corpus gives `3178 ok / 472 no_annotation / 37 needs_manual / 13 unsupported /
57 literal / 12 variable`, with 75-page pagegen at `75/75`. Use this tree for
all new cards; `/tmp/opencode` paths below are historical.

Playbook: [`orchestrator.md`](orchestrator.md).

This board belongs to the talent-scaling subproject. Do not use the builder
task board or dispatch `builder-*` children.

## Decisions

- **All 75 mapped pages with no `ok` slots are in scope.** No page is "leave
  as-is." `desc=` will be generated deterministically and then remain static on
  the wiki.
- **Preserve behaviour notes.** Notes currently embedded in `desc=` move to a
  separate notes area. Generated `desc=` carries the in-game description and
  scaling text only.
- **Engine output is the source of truth.** Exact-only still applies: a sampled
  slot with a precise reason beats a fitted formula.
- **New wiki templates are allowed within reason.** Prefer an existing
  `cl`/`cs` free-text `x` or a literal first. Add a template only when a
  recurring, stable value cannot be expressed by the existing fourteen.
- **Trap template approved (2026-12-10).** The 14 trap-effectiveness slots
  across 8 pages use a new `{{trap|mastery_low|mastery_high|stat}}` template;
  the talent-local linear term stays visible outside it. The Flash Bang
  duration gets an optional duration mode (`{{trap|...|duration}}`), also
  approved. The wiki-side template edit is queued, not applied from this repo.
- **Character Level label approved (2026-12-10).** Plain `Character Level` is
  used in literals for `T_DIRGE_OF_FAMINE:0` and `T_UNARMED_MASTERY:1`.
- **Extension-state formulas approved (2026-12-10).** The three F2b extension
  rows, plus `T_TIME_STOP:0` and `T_ENTROPY:0`, use the exact expanded
  `ceil(floor(floor(value) * PM) * Extension)` form instead of staying sampled.
- **Unarmed literal approved (2026-12-10).** `T_UNARMED_MASTERY:1` is
  `0.5 * Character Level` through the plain-literal channel.
- **Anomaly randomness approved (2026-12-10).** The two stubbed-randomness
  anomaly slots use variable text plus a note; no numeric formula or
  distribution claim.
- **Shaloren Speed approved (2026-12-10).** Emit
  `100 * combatStatScale(max(Dexterity, Magic), 0.1, 0.476)` as an exact
  literal; the unsupported verdict is stale argument aggregation, not
  randomness.
- **Antimagic Shield approved (2026-12-13).** Emit the exact base formula
  `floor(max(ctmd(20,85), ctpd(20,85)))` plus a preserved note for the
  `T_TRICKY_DEFENSES` multiplier; not variable text, not sampled.
- **Do not publish or edit wiki pages from this repo.** Generated pages and
  artifacts stay private until a separate publication step.
- **Full-detail export is required.** Summary export drops per-context calls.
- **P0 must land before phase-5 measurements.** The ordinal-argument bug below
  can make an `ok` fragment disagree with its own evidence.

## Starting counts

The 75 are disjoint from the 48 formula-review pages, 10 excluded-shape-only
pages, and 156 unmapped talents. All 75 are mapped to a wiki cache page but have
no directly publishable `ok` slot.

| Group | Pages | Slots | Current state |
| --- | ---: | ---: | --- |
| All-static pages | 8 | 10 | `assumed_static` only |
| All-no-annotation pages | 57 | 90 | 49 `conditional_value`, 33 `expression_unverified`, 7 `assumed_static`, 1 `ambiguous_transform` |
| All-manual pages | 7 | 13 | 7 `no_source_candidate`, 6 `unverified_x` |
| Mixed pages | 2 | 6 | 4 no-annotation (3 `expression_unverified`, 1 `assumed_static`), 2 manual |
| Unsupported page | 1 | 1 | `call arguments differ between discovery contexts` |
| **Total** | **75** | **120** | |

Slot-level totals across those pages: **18 static**, **86 sampled**, **15
manual**, **1 unsupported**. The static slots span 15 pages, not only the 8
all-static pages.

Representative pages: `T_BALANCE`, `T_BLOCK`, `T_DIMENSIONAL_SHIFT`,
`T_ANTIMAGIC_SHIELD`, `T_BEAR_TRAP`, `T_CLEAVE`,
`T_EMERGENCY_STEAM_PURGE`, `T_ANOMALY_TEMPORAL_STORM`, `T_SHALOREN_SPEED`.

## Start here

0. Read the card and its dependencies before dispatch.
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
4. Compare against the B4 export and the C3 audit. Do not silently replace
   `/tmp/opencode/ts4-b4/` or `/tmp/opencode/ts4-c3/`.
5. Reconcile every bucket before closing a card:
   `ok + static + sampled + manual + conditional + unsupported` equals the
   slot total.

## Card P0 — ordinal precedence in argument recovery

Depends: none. **Prerequisite for every phase-5 measurement.**

Target: `T_GUARDIAN_OF_THE_WOOD:2`. The export renders `{{cts|3|10}}` for all
resistances, but the wiki `{{cts|2|6.5%}}` is correct. Source has two
`combatTalentScale` calls on the same line: `getBResist` uses `3, 10`
(`data/talents/misc/races.lua:361`) and `getAllResist` uses `2, 6.5`
(`races.lua:362`), both formatted at `races.lua:371`. Both helpers are
tail-called, so the probe records the same caller source/line for each call.
`record.py:_matched_call` currently prefers that source/line match over the
exact ordinal, so slot `:2` receives the first call's arguments.

This is a general bug for multiple same-`fn` calls sharing one caller
source/line, including tail-called helpers and one-line multi-call expressions.
Guardian is the confirmed instance; blast radius is not yet measured.

Write only:

- `backend/talent_scaling/record.py`
- `backend/test_talent_scaling.py`
- scratch under `/tmp/opencode/ts5-p0/` (not git)

Do not change the probe, trace recorder, audit, fixtures, or generated
artifacts. If the fix needs probe changes, stop and report; that is a separate
card.

Do:

- Make `_matched_call` prefer an exact `ordinal` match. Use caller
  source/line only when no exact ordinal exists, or when the ordinal match is
  not unique.
- Keep the existing per-context stability checks and the fail-closed behavior
  when no candidate matches.
- Add regression tests:
  - two same-`fn` calls on one caller line with different args select by
    ordinal, not by first source/line match;
  - the Guardian shape returns `2, 6.5` for the second call;
  - a genuinely unstable context still fails closed;
  - existing single-call and distinct-line behavior is unchanged.
- Do not change `ok` fragments other than the ordinal-recovery fix.
- Do not commit generated export files.

Acceptance:

- Targeted unit suite passes:
  `python3 -m unittest discover -s backend -p 'test_talent_scaling.py' -v`.
- Add a regression that fails on the current code and passes after the fix.
- Report the number of existing tests and any skipped tests.
- Pinned source tree clean; no generated artifact in git.
- Leave `T_GUARDIAN_OF_THE_WOOD:2` evidence and code path in the handoff.

Return: commit hash, changed symbols with file:line, test result, whether a
full export was run, and any card split needed.

Outcome (merged `e745eaf`, branch `ts5-p0-ordinal`): `_matched_call` now
prefers a unique exact ordinal and falls back to caller source/line only when
the ordinal is absent or not unique. It returns `None` when neither
disambiguates, so `_call_arguments` fails closed.

- File: `backend/talent_scaling/record.py:_matched_call` (around line 1304).
- Tests: `OrdinalArgumentRecoveryTests` in `backend/test_talent_scaling.py`
  (four tests: same-line ordinal selection, Guardian two-resist shape, unstable
  arguments fail closed, single-call/distinct-line behavior unchanged).
- Acceptance: `python3 -m unittest discover -s backend -p
  'test_talent_scaling.py'` -> 297 tests, OK, 2 skipped on merged main (3 in the
  worktree). The four new tests fail on the old code.
- Review: approved. Residual duplicate-ordinal ambiguity is synthetic-only and
  after the fix the common failure mode is fail-closed; the real gate is the
  full export `ok`-fragment diff.
- Full export: base-only `1041` candidates / `2792` slots and base + DLC `1489`
  candidates / `3918` slots, 0 failures each. Export projection keeps the
  previous totals: base `2212 ok / 403 no_annotation / 50 needs_manual / 14
  unsupported`; combined `3127 / 576 / 52 / 14`.
- Blast radius: base `75` `ok -> ok` fragment corrections and combined `119`,
  all at same-function multi-call sites sharing one caller line. No bucket
  changes. Every base change was checked against its baseline call site.
- Guardian: `T_GUARDIAN_OF_THE_WOOD:2` now exports `{{cts|2|6.5}}`; slot `:1`
  stays `{{cts|3|10}}`.
- Page parity: comparable pages `1201`; zero-mismatch `675 -> 728`; formula
  pages `48 -> 31`; formula instances `62 -> 44`; confirmed pages `674 -> 727`.
  The `75` no-`ok` pages are unchanged.
- Audit caveat: the first combined projection used the pinned root as
  `source_root`, so 23 DLC expression slots falsely failed with
  `expression_source_unavailable`. The verified combined export uses
  `/tmp/opencode/ts5-p0/overlay`; discard the first pass.
- Follow-up: dispatch A1 against the verified export. Keep the source-root
  requirement in A2 and A7: base uses the pinned root, DLC uses the overlay.

## Card A1 — root-cause triage for all 75 pages

Depends: P0 merged. Read-only over the export, source, and wiki cache.

Write only:

- `backend/talent_scaling/docs/phase5-triage.md`
- scratch under `/tmp/opencode/ts5-a1/` (not git)

Do:

- Classify every one of the 120 slots, not just every page. Use one row per
  slot with: talent id, slot id, status, reason, current fragment, engine
  function/helper, source file:line if known, root-cause class, proposed
  deterministic route, and whether an existing template can carry it.
- Root-cause classes must distinguish at least: static proof needed, missing
  `x` source expression, unobserved accessor/helper, conditional value,
  composite arithmetic, string composition, stubbed randomness, unsupported
  template shape, and extraction instability.
- Group slots by shared helper/function and by common source pattern. Report
  cluster sizes. The purpose is to find fixes that cover several pages, not 120
  one-off patches.
- Check every proposed expression against the engine source; do not propose a
  fitted expression.
- List pages that need a new template, and for each state why the existing
  fourteen cannot express the value and how often the pattern recurs.
- Reconcile: 120 slots = 18 static + 86 sampled + 15 manual + 1 unsupported.
- Do not edit code, fixtures, artifacts, or wiki pages.

Acceptance:

- Every slot has exactly one root-cause class and one proposed route.
- Counts reconcile to 75 pages / 120 slots and the four status buckets.
- Each proposed extraction batch names its target slot count, shared cause, and
  likely write set.
- The triage separates work that can use existing templates from work that
  needs a new one; a new-template proposal includes recurrence count.
- No wiki or code edits.

Return: document path, per-class counts, cluster table, recommended card split
in dependency order, and the three highest-yield batches.

Outcome (merged `cebe86b`): [`phase5-triage.md`](phase5-triage.md) has 120
per-slot rows and reconciles `75 / 120 / 18 static / 86 sampled / 15 manual /
1 unsupported`.

- Root causes: `9 STATIC`, `7 DYNAMIC`, `25 CONDITIONAL`, `35 ACCESSOR`,
  `29 COMPOSITE`, `11 MISSING_X`, `2 RANDOM`, `2 INSTABILITY`; `0 STRING`,
  `0 SHAPE`.
- Confirmed clusters: trap effectiveness (14 slots / 8 pages), anomaly
  `Paradox Spellpower` x (11 / 6), weapon-mastery and Psiblades sqrt (12 / 8),
  `max(ctmd, ctpd)` (5 / 3), conditional no-call formulas (22 sampled + 2
  static), and composite/accessor (17).
- `42` slots are in an explicit source-review batch (`A4-SR`); their class and
  route are assigned, but the route is "read the cited source, then emit via
  the named carrier" rather than an asserted formula. Finish that review before
  writing A4-COND/A4-COMP fragments.
- Highest-yield batches: `A4-COMP` 29, `A4-COND` 25, `A4-TRAP` 14,
  `A4-SQRT` 12; together 80/120 slots.
- Only new-template candidate: trap effectiveness (14 slots, 8 pages). The
  sqrt clusters and anomaly atom use the literal/free-text channel.
- Recommended order: `A5a` literal representation first; `A2` is done; `A3a`
  anomaly x and `A3b` composite x follow; `A5b` handles notes migration; `A6`
  trap-template decision gates `A4-TRAP`.
- Two stubbed-randomness slots stay sampled with a documented reason.

## Card A2 — prove and emit static literals

Depends: P0 merged, A1 triage.

Target: the 18 `assumed_static` slots across 15 pages. These values were
constant on the discovery grid, but staticness is not yet proven.

Write only:

- `backend/talent_scaling/record.py`
- `backend/talent_scaling/wiki.py`
- `backend/test_talent_scaling.py`
- `backend/talent_scaling/docs/phase5-triage.md` (append measured outcome)
- scratch/JSON under `/tmp/opencode/ts5-a2/` (not git)

Do:

- Prove staticness from the talent source first: a literal constant, a fixed
  radius/duration, or a value with no level/state input is a source proof.
  Record the citation. Add stronger discovery contexts only when the source
  leaves a candidate ambiguous.
- For a source-proven literal, emit `status: "literal"` with `literal.text` and
  `literal.source` using the A5a channel. A literal is plain generated
  description text, not a new scaling template.
- Keep all existing `ok`, `static`, `sampled`, `manual`, and `unsupported`
  buckets unchanged outside the reviewed static targets.
- Fail closed with a precise reason when the source shows a hidden condition,
  equipment/state input, or level scaling.
- Tests: source-proven constant emits the literal; a value that moves stays
  sampled; dynamic/equipment slots keep a precise reason; existing static text
  slots are unchanged.

Acceptance:

- Before/after bucket counts for every scope.
- Every moved slot is `sampled`/`assumed_static` -> emitted literal.
- The 18 targets are accounted for individually: emitted, still sampled with
  reason, or moved to a named follow-up.
- Targeted unit tests pass. Full sample and full base + DLC runs are a QA
  follow-up before A7; do not run the engine in this card.
- Pinned tree clean; wiki cache untouched.

Return: commit hash, per-scope literal counts, remaining static slots with
reasons, bucket totals, source citations, and any contexts added.

Outcome (merged `da2a442`): all 18 targets accounted for.

- `7` source-proven literals: `T_EMERGENCY_STEAM_PURGE:0` (`3`),
  `T_GESTURE_OF_MALICE:1` (`5`), `T_GOLEM_DESTRUCT:0` (`4`),
  `T_PSYCHOMETRY:1` (`200`), `T_RESOLVE:1` (`1.00`),
  `T_SELF_SACRIFICE:0` (`2`), `T_TIME_STOP:1` (`100`).
- `11` retained sampled with precise reasons: `equipment_state` 7,
  `state_dependent` 3, `level_scaling` 1.
- A2 did not override the A1 provisional class for `T_DEFILING_TOUCH:1`
  (level scaling), `T_PUSH_KICK:0` (Striking Stance state), or `T_TIME_STOP:0`
  (Extension state).
- Tests: `316` pass, 3 skipped.
- Projection: base `literal 0 -> 6`, combined `0 -> 7`; `ok`,
  `needs_manual`, and `unsupported` unchanged. The 75-page scope is now
  `0 ok / 7 literal / 97 sampled / 15 manual / 1 unsupported`.
- Page parity is unchanged (A2 targets had no comparable `ok` slots):
  728 zero-mismatch, 31 formula pages, 44 formula instances.
- Full export checks: `/tmp/opencode/ts5-a2/{base-full,combined-full}/`,
  audit `/tmp/opencode/ts5-a2/audit.json`.
- No engine rerun; the P0 full-detail artifacts were re-projected with the
  updated `wiki.py`.

## Card A3a — anomaly `Paradox Spellpower` x

Depends: P0 merged, A1 triage, A2/A5a merged.

Target: the 11 anomaly `needs_manual` slots on 6 pages. Nine are `MISSING_X`
and should use the existing free-text atom `Paradox Spellpower`; two are
`RANDOM` (`T_ANOMALY_DISPLACEMENT_SHIELD:0`,
`T_ANOMALY_FLAWED_DESIGN:1`) and stay sampled with a precise stubbed-randomness
reason.

Write only:

- `backend/talent_scaling/xexpr.py`
- `backend/talent_scaling/expr.py`
- `backend/test_talent_scaling.py`
- `backend/talent_scaling/docs/phase5-triage.md` (append measured outcome)
- scratch/JSON under `/tmp/opencode/ts5-a3a/` (not git)

Do:

- Derive only from the engine source expression or an observed value; every
  context must reproduce before acceptance.
- Register `Paradox Spellpower` exactly as the wiki uses it; do not invent a
  new template.
- Keep the two `rng.avg` slots sampled with a precise reason.
- If an expression needs a new template, stop and hand it to A6; do not widen
  the template set in this card.
- Tests: source-derived anomaly success, DLC/source resolution if relevant,
  ambiguity fails closed, and the two random slots remain sampled.

Acceptance:

- All 11 targets reported individually as recovered or still sampled with
  reason.
- The nine recoverable slots pass all-context verification and emit the
  existing `Paradox Spellpower` atom.
- No other bucket moves for an unrelated reason.
- Targeted tests pass; full base + DLC runs are QA follow-up.
- Pinned tree clean.

Return: commit hash, per-scope manual -> ok counts, leftover reasons, bucket
totals, and any template dependency handed to A6.

Outcome (merged `c6d864d`): 9 anomaly slots recovered with the existing
`Paradox Spellpower` atom; the two `rng.avg` slots remain `needs_manual` with
`stubbed_randomness`.

- Full projection: base `ok 2221`, `literal 6`, `no_annotation 397`,
  `needs_manual 41`, `unsupported 14`; combined `ok 3136`, `literal 7`,
  `no_annotation 569`, `needs_manual 43`, `unsupported 14`.
- Original 75-page cohort: `9 ok / 7 literal / 97 sampled / 6 manual / 1
  unsupported`.
- Current no-`ok` pages: `75 -> 70`; one anomaly page
  (`T_ANOMALY_DISPLACEMENT_SHIELD`) still has only a random slot.
- Page parity: zero-mismatch `728 -> 730`, confirmed `727 -> 729`, formula
  pages `31 -> 32`, formula instances `44 -> 45`. The new comparable page
  `T_ANOMALY_REARRANGE` uses the page's `Spellpower`; ours is the exact
  `Paradox Spellpower`.
- Tests: `322` pass, 3 skipped. No engine run; P0 artifacts were re-projected.
- Corpus: `/tmp/opencode/ts5-a3a/{base-full,combined-full}/` and
  `/tmp/opencode/ts5-a3a/audit.json`.
- Follow-up: A3b covers the remaining 4 composite/manual slots; the two random
  anomaly slots stay sampled.

## Card A3b — composite/manual `x` slots

Depends: A3a merged.

Target: the remaining 4 `needs_manual` slots: `T_CLEAVE:0/1`
(`getHateMultiplier` plus a runtime hate argument), `T_EMERGENCY_STEAM_PURGE:3`
(`math.min(self:getSteam(), 50)`), and `T_SANCTUARY:1`
(`gloomTalentsMindpower`).

Write only:

- `backend/talent_scaling/xexpr.py`
- `backend/talent_scaling/expr.py`
- `backend/talent_scaling/record.py`
- `backend/test_talent_scaling.py`
- `backend/talent_scaling/docs/phase5-triage.md` (append measured outcome)
- scratch/JSON under `/tmp/opencode/ts5-a3b/` (not git)

Do:

- Derive only from source or an observed value; every context must reproduce.
- Do not fit Cleave hate; express the exact hate endpoints or leave it manual
  with a precise reason.
- Add a steam/gloom atom only if it is already observed and stable.
- If a new template is needed, stop and hand it to A6.
- Tests: source-derived success, ambiguity fail-closed, and one slot that must
  remain manual.

Acceptance:

- All 4 targets reported individually as recovered or still manual with
  reason.
- No other bucket moves; targeted tests pass; full runs are QA follow-up.
- Pinned tree clean.

Return: commit hash, recovered/leftover counts, reasons, and any A6 dependency.

Outcome (merged `7b15c05`): all 4 targets recovered with existing free-text `x`;
no new template.

- `T_CLEAVE:0` -> `{{cl|Talent Level * Str * 0.5|...}}` (hate 0);
  `T_CLEAVE:1` -> `{{cl|Talent Level * Str * 1|...}}` (hate 100).
- `T_EMERGENCY_STEAM_PURGE:3` -> `({{cs|min(Steam, 50)|...}} * 2)`.
- `T_SANCTUARY:1` -> `{{cs|(Total Talent Levels in {{c|Gloom}}
  category)|1|1|40|20|0.7}}`.
- Full projection: base `ok 2224`, `literal 6`, `no_annotation 397`,
  `needs_manual 38`, `unsupported 14`; combined `ok 3140`, `literal 7`,
  `no_annotation 569`, `needs_manual 39`, `unsupported 14`.
- Original 75-page cohort: `13 ok / 7 literal / 97 sampled / 2 manual / 1
  unsupported`; the two manual slots are the anomaly `rng.avg` pair.
- Current no-`ok` pages: `70 -> 67`.
- Page parity: comparable `1206 -> 1209`, zero-mismatch `730`, confirmed `729`,
  formula pages `32`, formula instances `45`, updatable `440 -> 443`.
- Tests: `328` pass, 3 skipped. No engine run; P0 artifacts re-projected.
- Corpus: `/tmp/opencode/ts5-a3b/{base-full,combined-full}/` and
  `/tmp/opencode/ts5-a3b/audit.json`.
- Follow-up: A6 trap-template design is approved by the user (2026-12-10);
  A4-TRAP follows A6.

## Card A4 — sampled extraction batches

Depends: P0 merged, A1 triage. Dispatch one card per shared root cause, in
yield order. This card is a template; A1 fills in the concrete target list,
write set, and acceptance count.

Target: the 86 sampled slots on 60 pages, split into clusters such as conditional
values, unobserved accessors/helpers, composite arithmetic, and stubbed
randomness. Do not create one card per talent.

Write only: the files named by the A1 cluster card. Do not widen to a shared
file or the probe without escalating.

Do:

- Fix one shared cause at a time. A cluster must cover at least three pages or
  be explicitly justified as high-value.
- Add observation wrappers only when the wrapper returns the original value
  unchanged; never proxy.
- Keep composite arithmetic, string composition, and stubbed randomness
  sampled with their precise reason unless the observation itself can prove the
  value.
- Require all-context reproduction; no sample-only fits.
- Add regression tests for the cluster and one failure case.
- Re-run the 92-talent sample, then the full base + DLC extraction with unique
  output directories.

Acceptance per batch:

- Target slots are accounted for individually: moved to `ok`/literal or left
  sampled with the same or more precise reason.
- Bucket identity in both scopes; every moved slot has a cited engine source.
- Zero existing `ok` fragment changes outside the reviewed batch.
- Full runs 0 failures; base-subset parity; pinned tree clean.
- Report the cluster's added pages and remaining slots.

Return: commit hash, cluster size, before/after buckets, citations, and next
cluster.

### A4-TRAP outcome

Merged `8a125bd`. The 14-slot trap cluster is mapped to the approved
`{{trap|25|100|Cun}}` contract; 13 linear slots emit `ok`, and
`T_FLASH_BANG_TRAP:1` stays sampled as `non_linear_trap_effectiveness`
(`1 + floor(2*sqrt(eff))`, `traps.lua:1192`).

- Base full: `ok 2224 -> 2237`, `no_annotation 397 -> 384`; other buckets
  unchanged.
- Base + DLC: `ok 3140 -> 3153`, `no_annotation 569 -> 556`; other buckets
  unchanged.
- Original 75-page cohort: `13 ok / 7 literal / 97 sampled / 2 manual / 1
  unsupported` -> `26 ok / 7 literal / 84 sampled / 2 manual / 1 unsupported`.
- The eight trap pages leave the no-`ok` set; one Flash Bang duration remains
  sampled.
- Tests: 345 pass, 3 skipped. No engine run; P0 artifacts re-projected.
- Corpus: `/tmp/opencode/ts5-a4-trap/`.
- Follow-up: `Template:Trap` must land before publication. A page-parity
  re-audit is QA follow-up; the current audit family set has no `trap` family.
  The user approved extending the template for the Flash Bang duration on
  2026-12-10; A4-TRAPb covers it.

## Card A4-TRAPb — Flash Bang duration extension

Depends: A4-TRAP merged. **User approved a `{{trap}}` duration extension on
2026-12-10.**

Target: `T_FLASH_BANG_TRAP:1`, duration `1 + floor(2*sqrt(eff))`
(`cunning/traps.lua:1192`), where `eff` is the existing `{{trap|25|100|Cun}}`
value.

Write only:

- `backend/talent_scaling/wiki.py`
- `backend/talent_scaling/docs/wiki-templates.md`
- `backend/talent_scaling/docs/phase5-triage.md` (append outcome)
- `backend/test_talent_scaling.py`
- scratch under `/tmp/opencode/ts5-a4-trapb/` (not git)

Do:

- Extend the trap contract with the smallest optional duration mode, for
  example `{{trap|25|100|Cun|duration}}`, rendering
  `1 + floor(2*sqrt((1 + low/100) * stat range))`.
- Keep the 3-parameter linear contract unchanged.
- Emit `T_FLASH_BANG_TRAP:1` as `ok` using the same `render_trap_fragment`
  entry point; no new template page.
- Update the queued `Template:Trap` edit with the optional duration parameter,
  its exact rendering, and fail-closed behavior.
- Tests: linear calls unchanged; duration mode renders the exact formula;
  invalid extra parameters fail closed; only the Flash Bang slot moves.

Acceptance:

- `python3 -m unittest discover -s backend -p 'test_talent_scaling.py'` passes.
- All 14 trap slots are now `ok` (13 linear + 1 duration).
- Projection confirms only the Flash Bang slot moves from the A4-TRAP export.
- No engine run, no wiki edit, no commit.

Return: commit hash, contract, projected counts, and updated queued wiki edit.

Outcome (merged `ef6be6d`): `{{trap|25|100|Cun|duration}}` renders
`3–7`; all 14 trap slots are now `ok`.

- Projection from the A4-TRAP export: only `T_FLASH_BANG_TRAP:1` moves; all
  non-trap slots unchanged.
- Combined projection: `ok 3153 -> 3154`, `no_annotation 556 -> 555`; other
  buckets unchanged. Original cohort: `27 ok / 7 literal / 83 sampled / 2
  manual / 1 unsupported`.
- Tests: `349` pass, 3 skipped. No engine run, no wiki edit.
- Queued `Template:Trap` edit now includes the optional duration parameter and
  its fail-closed rules.
- Follow-up: `Template:Trap` must land before publication; A4-COMP/A4-COND are
  the next sampling batches.

### A4-SQRT outcome

Merged `8af8857`. Eleven of the 12 weapon-mastery/Psiblades slots emit literal
formulas; `T_UNARMED_MASTERY:1` remains sampled as
`character_level_atom_unavailable` (exact value `0.5 * character level`).

- Literals: `100 * sqrt(Talent Level / 5) / 1.5` for Weapons, Knife, Sling,
  Staff, Unarmed:0, Strength of Purpose, Steamsaw; `1.076 + 0.324 *
  sqrt(Talent Level)` for Psiblades:0/2; `0.65 + 0.51 * sqrt(Talent Level)` for
  Psiblades:1; the percent form for Psiblades:3.
- Projection from P0 artifacts (no engine): combined `no_annotation 555 -> 544`,
  `literal 7 -> 18`; all other buckets unchanged. Original cohort:
  `27 ok / 7 -> 18 literal / 83 -> 72 sampled / 2 manual / 1 unsupported`.
- Only the 11 literal slots and the Unarmed:1 reason change.
- Tests: `363` pass, 3 skipped.
- Follow-up: a small literal follow-up can replace the Unarmed:1 sampled reason
  with `0.5 * Character Level` if the presentation is accepted; A4-COND/A4-COMP
  remain.

### A4-SR-COND source review

Depends: A1 triage. Read-only data card before A4-COND writes formulas.

Target: the 20 `CONDITIONAL` slots marked `†` in `phase5-triage.md`:
`T_BALANCE:0/1/2`, `T_BLENDED_THREADS:0`, `T_BLOOM_HEAL:0`,
`T_BODIES_RESERVE:0`, `T_COMPACT_STEAM_TANK:0`, `T_DIMENSIONAL_SHIFT:0`,
`T_DREAM_WALK:0`, `T_GOLEM_PORTAL:0`, `T_JINXED_TOUCH:0/1`,
`T_MASTER_SUMMONER:0`, `T_MECHARACHNID_CHASSIS:0`, `T_PREORDAIN:0`,
`T_PSIONIC_DUPLICATION:0`, `T_PSYCHOMETRY:0`, `T_STEP_UP:0`,
`T_TIME_STOP:0`, `T_VILE_POISONS:0`.

Write only:
- `backend/talent_scaling/docs/phase5-triage.md`
- scratch under `/tmp/opencode/ts5-a4-sr-cond/` (not git)

Do:
- Read each talent's `info`/helper source. Replace the provisional `†` row with
  one exact formula, source `path:line`, and a deterministic route:
  literal, existing template, or precise state-dependent reason.
- Do not assert a formula without reading it. Do not fit.
- Keep the status counts and 120-slot reconciliation unchanged.
- Group the 20 into concrete A4-COND sub-batches with target counts and likely
  write sets.
- No code, fixture, artifact, or wiki edits.

Acceptance:
- All 20 rows have a source-read route; no `†` remains in this subset.
- Counts reconcile to 20 slots; no other row changes.
- A4-COND has a concrete sub-batch split.
- No code or wiki edits.

Return: document diff summary, per-route counts, and the A4-COND split.

### A4-COND-a — reviewed conditional slots

Depends: A4-SR-COND merged, A5c merged.

Target: the 20 reviewed CONDITIONAL slots. Emit 18 plain-text literals and
leave the two state-dependent slots (`T_BALANCE:2`, `T_TIME_STOP:0`) sampled
with their existing precise reasons. The five unread CONDITIONAL slots
(`T_ENTROPY:0`, `T_MILITANT_MIND:0`, `T_SHADOW_WARRIORS:2/4`,
`T_SLING_MASTERY:1`) are a follow-up, not this card.

Write only:

- `backend/talent_scaling/wiki.py`
- `backend/talent_scaling/docs/phase5-triage.md` (append outcome)
- `backend/test_talent_scaling.py`
- scratch under `/tmp/opencode/ts5-a4-cond-a/` (not git)

Do:

- Use the A5a literal channel, keyed by exact slot id. Plain display text with
  a `path:line` source; no new template.
- Use the exact formulas and sub-batch split from A4-SR-COND. Do not re-fit.
- Keep the two state-dependent slots sampled and every non-target row
  unchanged.
- Tests: each literal formula, piecewise Jinxed Touch, stat-atom Bloom Heal,
  export placeholder + pagegen substitution for one literal, and the two
  sampled slots unchanged.
- Project from the P0 artifacts; report exact slot movement.

Acceptance:

- `python3 -m unittest discover -s backend -p 'test_talent_scaling.py'`
  passes.
- All 20 targets accounted for: 18 literal or sampled with reason.
- Only target slots move; no engine run, no wiki edit, no commit.

Return: commit hash, per-slot outcome, projected counts, and any follow-up.

Outcome (merged `ee549be`): 18 reviewed CONDITIONAL slots emit plain-text
literals; `T_BALANCE:2` and `T_TIME_STOP:0` remain sampled with their existing
`state_dependent` reasons.

- Combined projection: `no_annotation 544 -> 526`, `literal 18 -> 36`; `ok`,
  `needs_manual`, and `unsupported` unchanged. Original cohort:
  `27 ok / 18 -> 36 literal / 72 -> 54 sampled / 2 manual / 1 unsupported`.
- Only the 18 target slots move; placeholders `2950 -> 2968`.
- Tests: `371` pass, 3 skipped. No engine run, no wiki edit.
- Follow-up: A4-COND-b source-reads the five remaining CONDITIONAL slots
  (`T_ENTROPY:0`, `T_MILITANT_MIND:0`, `T_SHADOW_WARRIORS:2/4`,
  `T_SLING_MASTERY:1`); A4-COMP remains.

### A4-COND-b — remaining conditional slots

Depends: A4-COND-a merged.

Target: `T_ENTROPY:0`, `T_MILITANT_MIND:0`, `T_SHADOW_WARRIORS:2/4`,
`T_SLING_MASTERY:1`.

Write only:
- `backend/talent_scaling/wiki.py`
- `backend/talent_scaling/docs/phase5-triage.md` (append outcome)
- `backend/test_talent_scaling.py`
- scratch under `/tmp/opencode/ts5-a4-cond-b/` (not git)

Do:
- Read each source and classify exact literal vs precise sampled reason.
- Use the A5a literal channel for exact formulas; no new template.
- Keep every non-target row unchanged.
- Tests: each literal, one fail-closed case if applicable, and pagegen
  substitution for one literal.
- Project from the P0 artifacts; report exact movement.

Acceptance:
- `python3 -m unittest discover -s backend -p 'test_talent_scaling.py'`
  passes.
- All five targets accounted for individually.
- No engine run, no wiki edit, no commit.

Return: commit hash, per-slot outcome, projected counts.

Outcome (merged `e4336be`): all five remaining CONDITIONAL slots are accounted
for.

- Literals: `T_MILITANT_MIND:0` `2 * Talent Level`, `T_SHADOW_WARRIORS:2`
  `Raw Talent Level`, `T_SHADOW_WARRIORS:4` `max(3, 8 - Raw Talent Level)`,
  `T_SLING_MASTERY:1` `floor(Talent Level / 2)`.
- `T_ENTROPY:0` stays sampled as `state_dependent`
  (`getExtensionModifier`/paradox/Extension).
- Combined projection: `no_annotation 526 -> 522`, `literal 36 -> 40`; other
  buckets unchanged. Original cohort: `27 ok / 40 literal / 50 sampled / 2
  manual / 1 unsupported`.
- Pagegen assembles `T_MILITANT_MIND` and `T_SLING_MASTERY`; Shadow Warriors
  still fails closed on sampled companions; Entropy has no placeholder.
- Tests: `380` pass, 3 skipped. No engine run, no wiki edit.
- Follow-up: A4-COMP is the last large sampled cluster; A4-SR-COMP has 20
  source-review rows.

## Card A5a — literal representation and deterministic `desc=` skeleton

Depends: P0 merged, A1 triage. First card after A1.

Target: define the channel that carries proven literal formulas (the sqrt,
conditional, and anomaly clusters) and assemble a reproducible `desc=` from the
in-game description plus resolved slot fragments. Notes migration is A5b so
this card stays small.

Write only:

- `backend/talent_scaling/pagegen.py` (new module; orchestrator approves this
  name)
- `backend/talent_scaling/docs/wiki-templates.md` (only if a representation is
  added)
- `backend/talent_scaling/docs/phase5-triage.md` (append design decision)
- `backend/test_talent_scaling.py`
- scratch under `/tmp/opencode/ts5-a5/` (not git)

Do:

- Build `desc=` from `talents.json` description text and the resolved slot
  records. Do not copy existing wiki prose into `desc=`.
- Define one explicit literal representation: plain formula text, not a new
  wiki template. It must carry a source citation and be distinguishable from a
  sampled slot. If a literal cannot be proven, fail closed; never guess.
- Define the unresolved-slot behavior. An unresolved slot must fail the
  assembly rather than disappear.
- Make output deterministic and byte-stable across repeated runs.
- Do not migrate notes yet, do not edit wiki pages, do not publish.
- Tests: repeated generation is byte-identical; a missing slot fails closed; a
  literal renders as plain text; a sampled slot is rejected; existing template
  fragments render unchanged; a literal cannot be confused with a template.

Acceptance:

- A sample of target pages has a generated `desc=` in scratch.
- Repeated runs are byte-identical.
- Every scaling value in a generated `desc=` is either a resolved fragment or a
  proven literal with a citation; no silent deletion.
- No wiki edits, no committed generated pages.
- The representation is documented well enough for A4-SQRT, A4-COND, and A4-SR
  to emit into it.

Return: commit hash, module path, literal record shape, output format, and any
case that still needs a wiki-side template change.

## Card A5b — notes migration and page assembly integration

Depends: A5a merged.

Target: extract the existing behaviour notes out of wiki `desc=` text and keep
them separate from generated `desc=`, then produce the final page assembly.

Write only:

- `backend/talent_scaling/pagegen.py`
- `backend/talent_scaling/docs/wiki-templates.md` (only if needed)
- `backend/talent_scaling/docs/phase5-triage.md` (append measured outcome)
- `backend/test_talent_scaling.py`
- scratch under `/tmp/opencode/ts5-a5b/` (not git)

Do:

- Preserve notes verbatim where possible; emit them in a separate field or
  section. Do not duplicate them inside generated `desc=`.
- Keep generated `desc=` deterministic and byte-stable.
- Publish nothing; do not edit wiki pages.
- Tests: a note is moved, not duplicated; repeated output is byte-identical; a
  missing note does not drop scaling text; a missing slot still fails closed.

Acceptance:

- A sample of target pages has before/after `desc=` plus separated notes in
  scratch.
- Repeated runs are byte-identical.
- No note is lost or duplicated.
- No wiki edits, no committed generated pages.

Return: commit hash, note-migration rules, sample paths, and any remaining
manual note decision.

## Card A5c — literal placeholders in the export

Depends: A5a merged.

Target: `export.build_description()` currently emits `#slot{...}` placeholders
only for correlated slots. A5a literals cannot reach generated `desc=` until
the exporter marks their exact spans too. Add that integration before A4-SQRT
and A4-COND start emitting literals.

Write only:

- `backend/talent_scaling/export.py`
- `backend/test_talent_scaling.py`
- `backend/talent_scaling/docs/phase5-triage.md` (append outcome)
- scratch under `/tmp/opencode/ts5-a5c/` (not git)

Do:

- Precompute the rendered slot result before rebuilding the description, or
  pass an explicit literal-placeholder map into `build_description`.
- Emit a placeholder for a slot that renders as `status: "literal"` at its
  recorded format ordinal/argument index, using the same span identity as
  correlated slots.
- Keep correlated placeholders and all existing `talents.json` output
  unchanged when no literal is present.
- Do not emit placeholders for `no_annotation`, `needs_manual`, or
  `unsupported` slots. A sampled slot with no literal must keep its old
  behavior.
- Preserve layout verification and byte-stable output.
- Tests: a literal slot gets a placeholder; a correlated slot is unchanged; a
  sampled non-literal slot gets none; a missing span fails closed; repeated
  output is identical.
- Project against the A3b export or a small fixture; no engine run.

Acceptance:

- `python3 -m unittest discover -s backend -p 'test_talent_scaling.py'`
  passes.
- Existing export artifacts are byte-identical where no literal exists.
- A literal slot can flow from `phase1.jsonl` through `slots.json` into
  `pagegen.render_description()` without a manual patch.
- No engine run, no wiki edit, no commit.

Return: commit hash, placeholder rule, test result, and any residual blocker
for A4-SQRT/A4-COND.

Outcome (merged `1d04e63`): literal slots now mark their exact format spans.

- Rule: `wiki.render_slot` status `literal` plus positive
  `format_ordinal`/`arg_index` emits `#slot{...}`; sampled and unsupported
  slots emit none. Missing spans still fail closed in `pagegen`.
- Combined projection: slot buckets unchanged (`3154 ok / 555 no_annotation /
  39 manual / 14 unsupported / 7 literal`); 7 literal talents gain
  placeholders, total `2932 -> 2939`; all non-literal descriptions unchanged.
- Tests: `354` pass, 3 skipped. No engine run, no wiki edit.
- The seven A2 literal pages still have other sampled slots, so full pagegen
  remains fail-closed on those existing gaps. A4-SQRT/A4-COND are unblocked.

### A5d — placeholders for every resolved slot

Depends: A5c merged. Triggered by the 2026-12-10 full engine rerun.

Target: `export.build_description` still marks only raw `correlated` slots and
A5c literals. Slots recovered from sampled status to `ok` (trap, composite,
accessor) have no placeholder, so `pagegen` fails with "talent lists this slot
but the description has no placeholder". The 75-page cohort currently assembles
27/75; the missing placeholders are the largest blocker.

Write only:
- `backend/talent_scaling/export.py`
- `backend/talent_scaling/docs/phase5-triage.md` (append outcome)
- `backend/test_talent_scaling.py`
- scratch under `/tmp/opencode/ts5-a5d/` (not git)

Do:
- Generalize `_literal_placeholders` to every rendered slot that `pagegen`
  accepts: `ok`, `needs_manual`, and `literal`, with a positive
  `format_ordinal`/`arg_index`.
- Keep raw correlated placeholders unchanged and deduplicate the same span.
- Do not mark `no_annotation`, `unsupported`, or static/text slots.
- Keep the correlated-only output byte-identical when no recovered slot exists.
- Tests: a trap `ok` slot gets a placeholder; `T_BEAR_TRAP` assembles; a literal
  and correlated slot are unchanged; sampled/unsupported still get none; a
  `needs_manual` fragment with `<x>` still fails closed in pagegen; repeated
  output deterministic.
- Project from `/tmp/opencode/ts5-a7-rerun/combined-export` (no engine run) and
  report pagegen coverage on the 75-page cohort before/after.

Acceptance:
- `python3 -m unittest discover -s backend -p 'test_talent_scaling.py'`
  passes.
- `T_BEAR_TRAP` descriptions carry two placeholders and assemble with the trap
  fragments.
- 75-page pagegen coverage rises from the measured 27; report the exact new
  count and remaining blockers.
- Slot bucket counts unchanged; no engine run, no wiki edit, no commit.

Return: commit hash, placeholder rule, coverage delta, tests.

Outcome (merged `3577dd8`): every pagegen-resolved slot now marks its span.

- Rule: after the full render/verify pass, status `ok`, `needs_manual`, or
  `literal` with a positive span emits `#slot{...}`; correlated spans are not
  overwritten, identical spans deduplicate, and sampled/unsupported/static
  slots stay unmarked.
- Buckets unchanged (`3154 ok / 522 no_annotation / 39 needs_manual / 14
  unsupported / 40 literal`); `slots.json` byte-identical. `202` talents gain
  placeholders, `2972 -> 3247`; three layouts upgrade `approx -> token_order`.
- 75-page pagegen coverage: `27/75 -> 35/75`; the eight trap pages now assemble.
- Remaining `40`: `37` pages carry a sampled slot with no formula, `2` have
  `<x>` in a manual fragment, `1` is the unsupported argument-aggregation slot.
- Tests: `387` pass, 3 skipped. No engine run, no wiki edit.
- Follow-up: A4-SR-COMP/A4-COMP recover the remaining sampled slots; the two
  `<x>` and one unsupported stay explicit.

## Card A6 — trap-effectiveness template review

Depends: A1 triage. **User approved a new trap template on 2026-12-10**
(`Add trap template`).

Target: the 14 trap-effectiveness slots across 8 pages. The shared value is
`(1 + getTrapMastery/100) * combatStatScale(Cun, 1, 5)` plus the talent-local
linear term (`cunning/traps.lua:102-105`, mastery at `:564`, `:777`). The
existing `cl`/`cs` free-text `x` can carry it, but the same formula repeats on
8 pages and a stable template is cleaner.

Write only:

- `backend/talent_scaling/wiki.py`
- `backend/talent_scaling/docs/wiki-templates.md`
- `backend/test_talent_scaling.py`
- scratch under `/tmp/opencode/ts5-a6/` (not git)

Do:

- Define the smallest template contract that expresses the shared trap
  effectiveness and the local term. Prefer an existing template only if it is
  genuinely cleaner than a new one now that the user has approved the addition.
- Define the template name, parameter order, house style, rendering, and
  fail-closed behavior. Use a short name consistent with the existing family.
- Recurrence table: 14 slots / 8 pages, with two non-trivial examples.
- The actual wiki template edit is out of scope; document the exact queued
  change. Do not silently change existing template output.
- Do not implement A4-TRAP slot recovery in this card; just the representation
  and contract.

Acceptance:

- A cited rationale, recurrence table, parameter contract, and regression
  tests.
- Zero changes to existing template output unless explicitly reviewed.
- No wiki edits, no generated pages.
- A4-TRAP has a concrete parameter list and can emit against the new template.

Return: commit hash, new template name/contract, affected talents, and the
queued wiki edit.

Outcome (merged `e83b5da`): `{{trap|mastery_low|mastery_high|stat}}` defined.

- Contract: `(1 + low/100) * 1` to `(1 + high/100) * 5`, with a superscript
  `trap:low–high,Stat`. `{{trap|25|100|Cun}}` renders `1.25–10`;
  `{{trap|12|60|Cun}}` renders `1.12–8`.
- `wiki.render_trap_fragment()` is the A4-TRAP entry point and fails closed on
  missing, blank, non-numeric, non-positive, reversed, or unknown parameters.
- Recurrence: 14 slots / 8 pages, 13 linear local terms and Flash Bang's
  non-linear duration.
- The template is absent from `TEMPLATE_BY_FN`, so no ordinary recorded call
  can select it.
- Queued wiki edit: create `Template:Trap` with the three-parameter contract;
  do not publish consumers until it lands.
- Tests: `336` pass, 3 skipped. No engine run, no wiki edit.

## Card A7 — full export, page parity, and phase closeout

Depends: P0 and all accepted A2–A6 cards, including A5a and A5b.

Write only:

- `backend/talent_scaling/docs/phase5-report.md` (new)
- `backend/talent_scaling/docs/phase5-triage.md` (final measured appendix)
- `backend/talent_scaling/docs/README.md`
- `backend/talent_scaling/docs/orchestrator.md` (current-board pointer only)
- scratch under `/tmp/opencode/ts5-a7/` (not git)

Do:

- Run one full base-only and one full base + DLC extraction with `--detail full`
  and unique output directories. Confirm 0 failures.
- Project the export with the correct source root: the pinned tree for base and
  the generated overlay for base + DLC. The `export` CLI has no source-root
  flag; call `build_export(..., source_root=...)` or add an explicit wrapper.
  Using the pinned root on the DLC artifacts falsely reports
  `expression_source_unavailable`.
- Reconcile every bucket; compare against the B4 export and the C3 audit.
- Re-run the page-parity audit against the new export and the same read-only wiki
  cache. Keep the C1/C3 comparison rules.
- Recompute the 75-page status: each page must be fully generated, or carry a
  precise documented reason for any remaining slot.
- Refresh `/tmp/wikidiff.diff`-style evidence only if requested; do not commit
  generated pages.
- Record artifact paths, hashes, commands, and the exact remaining gaps.
- Confirm pinned source tree clean and no generated artifacts tracked.

Acceptance:

- All 75 pages accounted for; no "leave as-is" page.
- Bucket identity in both scopes; base-subset parity.
- Page-parity counts reconcile with the new export; no fitted match is called
  correct.
- Phase report records the measured delta from B4, remaining slots, and the next
  starting point.
- No wiki edits, no publication, no committed artifacts.

Return: report path, final counts, artifact paths/hashes, remaining gaps, and
whether publication review can start.

## Wave log

- 2026-12-09: board created as a draft. P0 is the first dispatch. A1 is queued
  behind P0; A2–A4 depend on A1's cluster split. A5 can start after A1 defines
  slot representations. A6 is conditional on A1. A7 closes the phase.
- 2026-12-09: P0 reviewed, committed, rebased, and merged as `e745eaf` on top of
  `d872a87`. Guardian root cause is confirmed; the fix prefers exact ordinal and
  adds four regression tests. 297 tests pass, 2 skipped on merged main.
- 2026-12-09: P0 verified. Base and base + DLC full-detail exports have 0
  failures; status buckets are unchanged. The fix changes 75 base and 119
  combined `ok` fragments, all same-line multi-call sites. Guardian is correct.
  Page parity improved: 675 -> 728 zero-mismatch pages and 48 -> 31
  formula-diff pages. A1 can start.
- 2026-12-09: A1 merged as `cebe86b`. `phase5-triage.md` classifies all 120
  slots and reconciles 75 pages. Highest-yield work is A4-COMP (29), A4-COND
  (25), A4-TRAP (14), A4-SQRT (12). A5a is the next card; A5b follows for notes
  migration. A6 is the only template decision and gates A4-TRAP.
- 2026-12-09: A5a merged as `4754923`. Added `pagegen.py` and the plain-text
  literal channel (`status: literal`, `literal.text`, `literal.source`); sampled
  and unresolved slots fail closed. 306 tests passed at that point.
- 2026-12-09: A2 merged as `da2a442`. Seven source-proven static literals and
  eleven precise sampled reasons; `316` tests pass. Re-projected base/combined
  counts are `2212 ok / 397 no_annotation / 50 manual / 14 unsupported / 6
  literal` and `3127 / 569 / 52 / 14 / 7`. Page parity unchanged.
- 2026-12-09: A3a merged as `c6d864d`. Nine anomaly slots now emit
  `Paradox Spellpower`; the two `rng.avg` slots remain sampled. Combined
  projection is `3136 ok / 569 no_annotation / 43 manual / 14 unsupported / 7
  literal`; 75-page cohort is `9 ok / 7 literal / 97 sampled / 6 manual / 1
  unsupported`. No-`ok` pages are now 70, zero-mismatch pages 730.
- 2026-12-10: A3b merged as `7b15c05`. All four composite/manual `x` slots
  recovered; combined projection is `3140 ok / 569 no_annotation / 39 manual /
  14 unsupported / 7 literal`. Original cohort is `13 ok / 7 literal / 97
  sampled / 2 manual / 1 unsupported`; no-`ok` pages are 67. Tests 328 pass.
- 2026-12-10: user approved a new trap-effectiveness template. A6 then merged
  as `e83b5da` with `{{trap|mastery_low|mastery_high|stat}}`, the 14-slot
  recurrence table, fail-closed contract, and the queued `Template:Trap` edit.
  Tests 336 pass.
- 2026-12-10: A4-TRAP merged as `8a125bd`. Thirteen linear trap slots emit
  `ok`; Flash Bang's duration stays sampled as `non_linear_trap_effectiveness`.
  Combined projection is `3153 ok / 556 no_annotation / 39 manual / 14
  unsupported / 7 literal`; original cohort is `26 ok / 7 literal / 84 sampled
  / 2 manual / 1 unsupported`. Tests 345 pass. `Template:Trap` must land before
  publication. The two anomaly `rng.avg` slots remain the explicit sampled
  tail.
- 2026-12-10: user approved extending `{{trap}}` with an optional duration
  mode for `T_FLASH_BANG_TRAP:1`. A4-TRAPb merged as `ef6be6d`; all 14 trap
  slots are `ok`, combined projection is `3154 ok / 555 no_annotation / 39
  manual / 14 unsupported / 7 literal`, and tests are 349 pass. The queued
  `Template:Trap` edit includes the duration parameter.
- 2026-12-10: A5c added to the board. Literal slots cannot reach generated
  `desc=` until `export.build_description` emits their placeholders; A5c then
  merged as `1d04e63`, adding literal placeholders. Combined buckets are
  unchanged (`3154 ok / 555 no_annotation / 39 manual / 14 unsupported / 7
  literal`); 7 literal talents gain placeholders. Tests 354 pass.
- 2026-12-10: A4-SQRT merged as `8af8857`. Eleven mastery/Psiblades slots emit
  literal formulas; Unarmed:1 stays sampled pending a
  `0.5 * Character Level` literal decision. Combined projection is `3154 ok /
  544 no_annotation / 39 manual / 14 unsupported / 18 literal`; cohort is
  `27 ok / 18 literal / 72 sampled / 2 manual / 1 unsupported`. Tests 363 pass.
- 2026-12-10: A4-SR-COND added as the next data card: source-read the 20
  `†` CONDITIONAL rows, replace them with exact routes, and split A4-COND into
  smaller code batches. A4-SR-COND then merged as `c6b5d68`: 18 literal routes,
  2 state-dependent, 20 non-target `†` rows for A4-COMP.
- 2026-12-10: A4-COND-a merged as `ee549be`. 18 reviewed conditional slots
  emit literals; combined projection is `3154 ok / 526 no_annotation / 39
  manual / 14 unsupported / 36 literal`; cohort is `27 ok / 36 literal / 54
  sampled / 2 manual / 1 unsupported`. Tests 371 pass.
- 2026-12-10: A4-COND-b merged as `e4336be`. Four more conditional literals;
  Entropy stays `state_dependent`. Combined projection is `3154 ok / 522
  no_annotation / 39 manual / 14 unsupported / 40 literal`; cohort is `27 ok /
  40 literal / 50 sampled / 2 manual / 1 unsupported`. Tests 380 pass.
- 2026-12-10: full engine rerun at `656b633` passed. Base: 1041 candidates /
  0 failed / reconciled / 146.4 s; combined: 1489 / 0 failed / reconciled /
  213.1 s. Both `phase1.jsonl` hashes are identical to P0. Projected exports:
  base `2679 slots = 2238 ok / 358 no_annotation / 38 needs_manual / 14
  unsupported / 31 literal`; combined `3769 = 3154 ok / 522 no_annotation /
  39 needs_manual / 14 unsupported / 40 literal`. Pagegen on the 75-page cohort
  assembles 27/75; 45 failures are missing placeholders for recovered `ok`
  slots, not missing formulas.
- 2026-12-10: A5d added: emit placeholders for all pagegen-resolved slots
  (`ok`, `needs_manual`, `literal`), not only raw correlated and A5c literals.
  A5d merged as `3577dd8`; buckets and `slots.json` unchanged, 202 talents gain
  placeholders, and 75-page pagegen coverage rises `27/75 -> 35/75`. Tests 387
  pass. A4-SR-COMP/A4-COMP follow.

## Card F1 — A4-SR-COMP source review

Depends: A5d. Read-only source review; write only the triage doc.

Outcome (merged `0fa9927`): all 20 non-CONDITIONAL `†` rows are accounted for.

- **13 exact/literal:** 3 existing carriers (`T_ASSEMBLE:0`, `T_OGRE_WRATH:0`,
  `T_WORM_THAT_WALKS:0`), 7 new A5a literals (`T_GESTURE_OF_MALICE:0`,
  `T_GOLEM_ARMOUR:1/2/3`, `T_GOLEM_DESTRUCT:1`, `T_MOLTEN_METAL:0`,
  `T_SLOW_MOTION:0`), and 3 already-literal slots (`T_GOLEM_DESTRUCT:0`,
  `T_PSYCHOMETRY:1`, `T_TIME_STOP:1`).
- **7 sampled:** 5 equipment (`T_LIFE_SUPPORT:0/1`, `T_PSYCHOMETRY:2`,
  `T_SHOCKWAVE_BOMB:0`, `T_THROW_BOMB:0`) and 2 state (`T_MOLTEN_METAL:1`,
  `T_PUSH_KICK:0`).
- **0 instability:** `T_OGRE_WRATH:0` is exact via `css` plus recorded floor.
- User-confirmed labels: `Golem Level` for `T_GOLEM_DESTRUCT:1`;
  `Combat Training Mastery` for `T_GOLEM_ARMOUR:1/2/3`.
- Sub-batches: 6 carriers/static, 7 literals, 7 sampled reasons.
- No engine run, no code, no wiki edit. Tests: 387 pass, 3 skipped.
- Follow-up: F2a exact literals, F2a-carriers, F2b composite source-read, F2c
  accessors, F2d variable text.

## Card F2a — F1 exact literals

Depends: F1/A4-SR-COMP merged at `0fa9927`.

Target: emit the seven new source-reviewed plain literals from F1. The three
F1 carrier slots and the three already-literal slots are not in this card.

Write only:

- `backend/talent_scaling/wiki.py`
- `backend/talent_scaling/docs/phase5-triage.md` (append outcome)
- `backend/test_talent_scaling.py`
- scratch under `/tmp/opencode/ts5-f2a/` (not git)

Do:

- Add an exact source-reviewed map keyed by slot id for:
  - `T_GESTURE_OF_MALICE:0` — `min(30, (sqrt(Talent Level) - 0.5) * 12)`
  - `T_GOLEM_ARMOUR:1` — `Combat Training Mastery * (Raw Talent Level * 1.4 - 4.2)`
  - `T_GOLEM_ARMOUR:2` — `Combat Training Mastery * (Raw Talent Level * 5 - 15)`
  - `T_GOLEM_ARMOUR:3` — `Combat Training Mastery * (Raw Talent Level * 1.9 - 5.7)`
  - `T_GOLEM_DESTRUCT:1` — `50 + 10 * Golem Level`
  - `T_MOLTEN_METAL:0` — `10 + 7 * Talent Level`
  - `T_SLOW_MOTION:0` — `min(90, 15 + (Dexterity / 10) * Talent Level)`
- Apply each only while the slot's current reason is `conditional_value`; never
  override a correlated, `ok`, or otherwise re-bucketed slot.
- Cite the exact source line in each literal record. Use the F1 outcome table.
- Use the A5a plain-literal channel. No new template, no `pagegen.py` or
  `export.py` change, no engine run.
- Tests: one literal per slot, one wrong-reason fail-closed case, and pagegen
  substitution for one literal.
- Project from `/tmp/opencode/ts5-a5d/combined-export` with
  `source_root=/tmp/opencode/ts5-a7-rerun/overlay` (no engine run).

Acceptance:

- `python3 -m unittest discover -s backend -p 'test_talent_scaling.py'` passes.
- Exactly seven slots move: `no_annotation 522 -> 515`, `literal 40 -> 47`;
  `ok`, `needs_manual`, and `unsupported` unchanged.
- Each affected page's pagegen result is reported.
- No engine run, no wiki edit, no generated artifact in git.

Return: commit hash, per-slot outcome, projected counts, and pagegen delta.

Outcome (merged `2b47295`): the seven literals are emitted through the A5a
channel with reason gating.

- All 7 targets move `no_annotation/conditional_value -> literal`:
  `T_GESTURE_OF_MALICE:0`, `T_GOLEM_ARMOUR:1/2/3`, `T_GOLEM_DESTRUCT:1`,
  `T_MOLTEN_METAL:0`, `T_SLOW_MOTION:0`.
- Combined projection: `no_annotation 522 -> 515`, `literal 40 -> 47`;
  `ok 3154`, `needs_manual 39`, `unsupported 14` unchanged.
- 75-page pagegen `35/75 -> 39/75`: Gesture of Malice, Golem Armour, Golem
  Destruction, and Slow Motion assemble; Molten Metal still fails on `:1`.
- Tests: 391 pass, 3 skipped. No engine run, no wiki edit.
- Follow-up: F2a-carriers.

## Card F2a-carriers — F1 existing carriers

Depends: F2a merged.

Target: resolve the three F1 slots that use an existing wiki template plus
talent-local arithmetic: `T_ASSEMBLE:0`, `T_OGRE_WRATH:0`, and
`T_WORM_THAT_WALKS:0`.

Write only:

- `backend/talent_scaling/wiki.py`
- `backend/talent_scaling/docs/phase5-triage.md` (append outcome)
- `backend/test_talent_scaling.py`
- scratch under `/tmp/opencode/ts5-f2a-carriers/` (not git)

Do:

- Add a `SOURCE_REVIEWED_CARRIERS` map keyed by exact slot id and guard each
  entry with its current reason:
  - `T_ASSEMBLE:0` (`expression_unverified`):
    `max(1, Character Level + {{cs|Talent Level|-6|0.9|2|5}})`;
    `template: cs`, `rounding: floor`;
    source `game/modules/tome/data/talents/spells/master-of-bones.lua:445`
    (`getLevel`) and `:498` (info).
  - `T_OGRE_WRATH:0` (`ambiguous_transform`): `{{css|Str|5|12}}`;
    `template: css`, `rounding: floor`;
    source `game/modules/tome/data/talents/misc/races.lua:1081` (`getduration`)
    and `:1096` (info).
  - `T_WORM_THAT_WALKS:0` (`expression_unverified`):
    `(60 + {{ctspd|15|450}}) / 7`; `template: ctspd`;
    source `game/addons/tome-cults/tome-cults/data/talents/demented/friend-of-the-worm.lua:348`
    (`getPower`) and `:425-438` (info); installed DLC is 1.7.4 over the 1.7.6
    base.
- Return `status: ok` with the fragment, template, args, rounding, and source.
  Do not use the literal channel; these carriers keep their templates.
- Do not change `pagegen.py`, `export.py`, `xexpr.py`, or any other map.
- Tests: each fragment/template/args/rounding/source, one wrong-reason
  fail-closed case, one pagegen substitution, and one export placeholder.
- Project from `/tmp/opencode/ts5-a5d/combined-export` with
  `source_root=/tmp/opencode/ts5-a7-rerun/overlay`.

Acceptance:

- `python3 -m unittest discover -s backend -p 'test_talent_scaling.py'` passes.
- Exactly three slots move: `no_annotation 515 -> 512`, `ok 3154 -> 3157`;
  `literal`, `needs_manual`, and `unsupported` unchanged.
- 75-page pagegen `39/75 -> 42/75`; list the three newly assembled pages.
- No engine run, no wiki edit, no generated artifact in git.

Return: commit hash, per-slot fragment, projected counts, pagegen delta, tests.

Outcome (merged `2a5c6ef`): all three carriers emit an existing template plus
the source-read arithmetic.

- `T_ASSEMBLE:0` `max(1, Character Level + {{cs|Talent Level|-6|0.9|2|5}})`;
  inner `cs` floor recorded.
- `T_OGRE_WRATH:0` `{{css|Str|5|12}}`; floor recorded.
- `T_WORM_THAT_WALKS:0` `(60 + {{ctspd|15|450}}) / 7`; no arithmetic rounding
  (the display `%d` truncation is format metadata).
- Combined projection: `no_annotation 515 -> 512`, `ok 3154 -> 3157`;
  `literal 47`, `needs_manual 39`, `unsupported 14` unchanged.
- 75-page pagegen `39/75 -> 42/75`: T_ASSEMBLE, T_OGRE_WRATH, and
  T_WORM_THAT_WALKS assemble.
- Tests: 396 pass, 3 skipped. No engine run, no wiki edit.
- Follow-up: F2b-review.

## Card F2b-review — remaining composite source review

Depends: F2a-carriers merged. Read-only source review; write only the triage
doc. This card does not emit code.

Targets (20 composite slots outside F1):

- `T_DIRGE_OF_FAMINE:0`
- `T_EMERGENCY_STEAM_PURGE:1/2`
- `T_FEED_STRENGTHS:0`
- `T_REALITY_SMEARING:0`
- `T_RUINED_EARTH:0/1/2`
- `T_SANCTUARY:0`
- `T_SEE_THE_THREADS:0`
- `T_SELF_SACRIFICE:1`
- `T_SHADOW_WARRIORS:0/1/3`
- `T_STATIC_HISTORY:0`
- `T_TWIST_FATE:0`
- `T_UNIFIED_BODY:0/1`
- `T_WEAPON_OF_LIGHT:0/1`

Do:

- Read each engine source and record the exact displayed formula, `path:line`,
  and the carrier: A5a literal, existing template plus literal, a named atom
  (`Character Level`, `Spellpower`, `Mindpower`, `Max Life`, `Extension`, `PM`),
  or a precise sampled reason.
- Mark any input that is not fixed by a discovery context (equipment, active
  sustains, paradox/Extension state) and do not emit a guessed substitute.
- Reconcile `20` slots and propose emission sub-batches that keep `wiki.py`
  writes serialized.
- Check the triage route against source; correct any stale route.
- No engine run, no code, no wiki edit.

Acceptance:

- All 20 slots accounted for individually.
- Every exact formula has a source citation and a carrier.
- Every sampled row names a concrete state/equipment dependency.
- The proposed sub-batch split sums to 20.
- Tests still pass; only the triage doc changes.

Return: commit hash, exact/literal/template/sampled counts, and the sub-batch
split.

Outcome (merged `7ef95a0`): the 20 remaining composite slots are source-read
and split for emission.

- **20 exact / 0 sampled:** 6 A5a literals, 11 existing-template carriers, and
  3 approved symbolic PM/Extension fragments.
- Formulas were reproduced at all four recorded contexts; A1 routes were
  corrected for Sanctuary, Emergency Steam Purge, Feed Strengths, Self
  Sacrifice, and line numbers.
- Sub-batches: 6 literals, 4 `cl`/`ctl`, 5 `cts`/`ctstmd`, 2 nested `ctstd`,
  and 3 PM/Extension fragments; 6+4+5+2+3 = 20.
- User decisions: symbolic PM/Extension approved; plain `Character Level`
  approved; Unarmed `0.5 * Character Level` approved.
- 10 of 13 affected pages close after the first four sub-batches; the final
  three close with the PM/Extension fragments.
- Tests: 396 pass, 3 skipped. No engine run, no code, no wiki edit.
- Follow-up: F2b-1.

## Card F2b-1 — plain composite literals

Depends: F2b-review merged.

Target: emit the six source-reviewed plain literals from the F2b review.

Write only:

- `backend/talent_scaling/wiki.py`
- `backend/talent_scaling/docs/phase5-triage.md` (append outcome)
- `backend/test_talent_scaling.py`
- scratch under `/tmp/opencode/ts5-f2b-1/` (not git)

Do:

- Add a source-reviewed literal map keyed by slot id:
  - `T_RUINED_EARTH:0` = `min(8, 2 + floor(Talent Level))`,
    `cursed-aura.lua:312`; guard `conditional_value`.
  - `T_RUINED_EARTH:1` = `min(8, 3 + floor(Talent Level))`,
    `cursed-aura.lua:317`; guard `conditional_value`.
  - `T_RUINED_EARTH:2` =
    `floor(min(60, 22 + (sqrt(Talent Level) - 1) * 23))`,
    `cursed-aura.lua:320`; guard `conditional_value`.
  - `T_SANCTUARY:0` = `floor(min(35, sqrt(Talent Level) * 11))`,
    `gloom.lua:199`; guard `expression_unverified`.
  - `T_SHADOW_WARRIORS:0` = `floor((sqrt(Talent Level) - 0.5) * 23)`,
    `shadows.lua:482`; guard `conditional_value`.
  - `T_SHADOW_WARRIORS:1` = `floor((sqrt(Talent Level) - 0.5) * 35)`,
    `shadows.lua:479`; guard `conditional_value`.
- Use the A5a plain-literal channel; no new template, no `pagegen.py`/`export.py`
  change, no engine run.
- Tests: each literal, one wrong-reason fail-closed case, one pagegen
  substitution, one export placeholder.
- Project from `/tmp/opencode/ts5-a5d/combined-export` with
  `source_root=/tmp/opencode/ts5-a7-rerun/overlay`.

Acceptance:

- `python3 -m unittest discover -s backend -p 'test_talent_scaling.py'` passes.
- `no_annotation 512 -> 506`, `literal 47 -> 53`; other buckets unchanged.
- 75-page pagegen `42/75 -> 44/75`: Ruined Earth and Sanctuary assemble;
  Shadow Warriors remains blocked on `:3`.
- No engine run, no wiki edit, no generated artifact in git.

Return: commit hash, per-slot outcome, counts, pagegen delta, tests.

Outcome (merged `bb735df`): six plain composite literals emitted with exact
source citations.

- All six move `no_annotation -> literal`: Ruined Earth `0/1/2`, Sanctuary `0`,
  Shadow Warriors `0/1`.
- Combined projection: `no_annotation 512 -> 506`, `literal 47 -> 53`;
  `ok 3157`, `needs_manual 39`, `unsupported 14` unchanged; placeholders
  `3257 -> 3263`.
- 75-page pagegen `42/75 -> 44/75`: Ruined Earth and Sanctuary assemble;
  Shadow Warriors remains blocked on `:3`.
- Tests: 402 pass, 3 skipped. No engine run, no wiki edit.
- Follow-up: F2b-2.

## Card F2b-2 — cl/ctl composite carriers

Depends: F2b-1 merged.

Target: emit the four `cl`/`ctl` composite carriers from the F2b review.

Write only:

- `backend/talent_scaling/wiki.py`
- `backend/talent_scaling/docs/phase5-triage.md` (append outcome)
- `backend/test_talent_scaling.py`
- scratch under `/tmp/opencode/ts5-f2b-2/` (not git)

Do:

- Add a source-reviewed carrier map keyed by slot id:
  - `T_FEED_STRENGTHS:0` —
    `1 - {{cl|sqrt(Talent Level) * 14 + Mindpower * 0.15|100|0|0|40|40}} / 100`;
    source `cursed/dark-sustenance.lua:188-189`, `:191-195`; guard
    `expression_unverified` (plus raw `no_transform_fit`).
  - `T_REALITY_SMEARING:0` — `(100 - {{ctl|80|15|65}}) / 100`;
    source `chronomancy/flux.lua:55`, `:91-96`; guard `expression_unverified`
    (plus raw `no_transform_fit`).
  - `T_SELF_SACRIFICE:1` — `Max Life / ceil({{ctl|50|10|20}})`;
    source `cursed/self-hatred.lua:28-30`, `:56-61`; guard
    `expression_unverified` (plus raw `no_transform_fit`).
  - `T_SHADOW_WARRIORS:3` —
    `floor({{cl|sqrt(Talent Level)|100|7|1|15.65|2.23}})`;
    source `cursed/shadows.lua:491-497`, `:520-526`; guard
    `conditional_value`.
- Return `status: ok` with fragment, template, args, rounding (`floor` only for
  Shadow Warriors `:3`), and source. No literal conversion of the template
  slots.
- Do not change `pagegen.py`, `export.py`, `xexpr.py`, or other maps.
- Tests: each fragment/template/args/rounding/source, one wrong-reason
  fail-closed case, one pagegen substitution, one export placeholder.
- Project from `/tmp/opencode/ts5-a5d/combined-export` with
  `source_root=/tmp/opencode/ts5-a7-rerun/overlay`.

Acceptance:

- `python3 -m unittest discover -s backend -p 'test_talent_scaling.py'` passes.
- `no_annotation 506 -> 502`, `ok 3157 -> 3161`; `literal`, `needs_manual`,
  and `unsupported` unchanged.
- 75-page pagegen `44/75 -> 48/75`: Feed Strengths, Reality Smearing, Self
  Sacrifice, and Shadow Warriors assemble.
- No engine run, no wiki edit, no generated artifact in git.

Return: commit hash, per-slot fragment, counts, pagegen delta, tests.

Outcome (merged `6377364`): four `cl`/`ctl` composite carriers emitted.

- `T_FEED_STRENGTHS:0`, `T_REALITY_SMEARING:0`, `T_SELF_SACRIFICE:1`, and
  `T_SHADOW_WARRIORS:3` move `no_annotation -> ok`.
- Combined projection: `no_annotation 506 -> 502`, `ok 3157 -> 3161`;
  `literal 53`, `needs_manual 39`, `unsupported 14` unchanged; placeholders
  `3263 -> 3267`.
- 75-page pagegen `44/75 -> 48/75`: Feed Strengths, Reality Smearing, Self
  Sacrifice, and Shadow Warriors assemble.
- Tests: 407 pass, 3 skipped. No engine run, no wiki edit.
- Follow-up: F2b-3.

## Card F2b-3 — cts/ctstmd composite carriers

Depends: F2b-2 merged.

Target: emit the five `cts`/`ctstmd` composite carriers from the F2b review.

Write only:

- `backend/talent_scaling/wiki.py`
- `backend/talent_scaling/docs/phase5-triage.md` (append outcome)
- `backend/test_talent_scaling.py`
- scratch under `/tmp/opencode/ts5-f2b-3/` (not git)

Do:

- Add a source-reviewed carrier map keyed by slot id:
  - `T_DIRGE_OF_FAMINE:0` —
    `floor({{cts|2|6|0.75}} * sqrt(Character Level))`; template `cts`,
    args `["2","6","0.75"]`, rounding `floor`;
    source `celestial/dirge.lua:63`, `:87-90`; guard
    `expression_unverified` plus raw `no_transform_fit`.
  - `T_EMERGENCY_STEAM_PURGE:1` —
    `{{ctstmd|20|330}} * ({{cs|min(Steam, 50)|15|0|50|50|1}} / 50)`;
    templates `ctstmd` + `cs`, rounding `None`;
    source `steam/engineering.lua:30-31`, `:50-54`; guard
    `expression_unverified` plus raw `no_transform_fit`.
  - `T_EMERGENCY_STEAM_PURGE:2` —
    `floor({{cts|2|4.5}} * {{cs|min(Steam, 50)|15|0|50|50|1}} / 50)`;
    templates `cts` + `cs`, rounding `floor`;
    source `engineering.lua:30`, `:32`, `:54`; guard `expression_unverified`
    plus raw `no_transform_fit`.
  - `T_WEAPON_OF_LIGHT:0` —
    `7 + Spellpower * 0.092 * {{cts|1|7}}`; template `cts`, rounding `None`;
    source `celestial/combat.lua:72`, `:108-115`; guard
    `expression_unverified` plus raw `no_transform_fit`.
  - `T_WEAPON_OF_LIGHT:1` —
    `floor(7 + Spellpower * 0.092 * {{cts|1|7}})`; template `cts`, rounding
    `floor`; source `celestial/combat.lua:72-74`, `:108-115`; guard
    `expression_unverified` plus raw `no_transform_fit`.
- Return `status: ok` with fragment/template/args/rounding/source. Do not use
  the literal channel for these template slots.
- Do not change `pagegen.py`, `export.py`, `xexpr.py`, or other maps.
- Tests: each fragment/template/args/rounding/source, one wrong-reason
  fail-closed case, one pagegen substitution, one export placeholder.
- Project from `backend/talent_scaling/.artifacts/ts5-post-f2b2/combined-export`
  with `source_root=backend/talent_scaling/.artifacts/ts5-post-f2b2/overlay`.

Acceptance:

- `python3 -m unittest discover -s backend -p 'test_talent_scaling.py'` passes.
- `no_annotation 502 -> 497`, `ok 3161 -> 3166`; `literal 53`, `needs_manual
  39`, `unsupported 14` unchanged.
- 75-page pagegen `48/75 -> 51/75`: Dirge of Famine, Emergency Steam Purge, and
  Weapon of Light assemble.
- No engine run, no wiki edit, no generated artifact in git.

Return: commit hash, per-slot fragment, counts, pagegen delta, tests.

Outcome (merged `ef76851`): five `cts`/`ctstmd` composite carriers emitted.

- `T_DIRGE_OF_FAMINE:0`, `T_EMERGENCY_STEAM_PURGE:1/2`, and
  `T_WEAPON_OF_LIGHT:0/1` move `no_annotation -> ok`.
- Combined projection: `no_annotation 502 -> 497`, `ok 3161 -> 3166`;
  `literal 53`, `needs_manual 39`, `unsupported 14` unchanged.
- 75-page pagegen `48/75 -> 51/75`: Dirge of Famine, Emergency Steam Purge, and
  Weapon of Light assemble.
- Tests: 412 pass, 3 skipped. No engine run, no wiki edit.
- Follow-up: F2b-4.

## Card F2b-4 — nested cts/ctstd carriers

Depends: F2b-3 merged.

Target: emit the two nested `cts` + `ctstd` carriers from the F2b review.

Write only:

- `backend/talent_scaling/wiki.py`
- `backend/talent_scaling/docs/phase5-triage.md` (append outcome)
- `backend/test_talent_scaling.py`
- scratch under `/tmp/opencode/ts5-f2b-4/` (not git)

Do:

- Add a source-reviewed carrier map keyed by slot id:
  - `T_UNIFIED_BODY:0` —
    `ceil({{cts|1.5|7.5|0.75}} + {{ctstd|Cun|2|10}})`; templates `cts` +
    `ctstd`, rounding `ceil`; source `techniques/unarmed-training.lua:83`,
    `:94-97`; guard `expression_unverified` plus raw `no_transform_fit`.
  - `T_UNIFIED_BODY:1` —
    `ceil({{cts|1.5|7.5|0.75}} + {{ctstd|Dex|5|25}})`; templates `cts` +
    `ctstd`, rounding `ceil`; source `unarmed-training.lua:84`, `:94-97`;
    guard `expression_unverified` plus raw `no_transform_fit`.
- Return `status: ok` with fragment/template/args/rounding/source. Do not use
  the literal channel for these template slots.
- Do not change `pagegen.py`, `export.py`, `xexpr.py`, or other maps.
- Tests: each fragment/template/args/rounding/source, one wrong-reason
  fail-closed case, one pagegen substitution, one export placeholder.
- Project from `backend/talent_scaling/.artifacts/ts5-post-f2b2/combined-export`
  with `source_root=backend/talent_scaling/.artifacts/ts5-post-f2b2/overlay`.

Acceptance:

- `python3 -m unittest discover -s backend -p 'test_talent_scaling.py'` passes.
- `no_annotation 497 -> 495`, `ok 3166 -> 3168`; `literal 53`, `needs_manual
  39`, `unsupported 14` unchanged.
- 75-page pagegen `51/75 -> 52/75`: Unified Body assembles.
- No engine run, no wiki edit, no generated artifact in git.

Return: commit hash, per-slot fragment, counts, pagegen delta, tests.

Outcome (merged `72b7425`): two nested `cts` + `ctstd` carriers emitted.

- `T_UNIFIED_BODY:0/1` move `no_annotation -> ok`.
- Combined projection: `no_annotation 497 -> 495`, `ok 3166 -> 3168`;
  `literal 53`, `needs_manual 39`, `unsupported 14` unchanged.
- 75-page pagegen `51/75 -> 52/75`: Unified Body assembles.
- Tests: 417 pass, 3 skipped. No engine run, no wiki edit.
- Follow-up: F2b-5.

## Card F2b-5 — PM/Extension carriers

Depends: F2b-4 merged.

Target: emit the three approved symbolic PM/Extension fragments from the F2b
review.

Write only:

- `backend/talent_scaling/wiki.py`
- `backend/talent_scaling/docs/phase5-triage.md` (append outcome)
- `backend/test_talent_scaling.py`
- scratch under `/tmp/opencode/ts5-f2b-5/` (not git)

Do:

- Add a source-reviewed carrier map keyed by slot id:
  - `T_SEE_THE_THREADS:0` —
    `max(1, ceil(floor(floor({{cts|4|16}}) * PM) * Extension))`;
    template `cts`, rounding `None`; source
    `chronomancy/chronomancy.lua:172`, `:204-212`; helper
    `chronomancy/chronomancer.lua:188-202`; guard `expression_unverified` plus
    raw `no_transform_fit`.
  - `T_STATIC_HISTORY:0` —
    `max(1, ceil(floor(floor(1 + {{cts|1|7}}) * PM) * Extension))`;
    template `cts`, rounding `None`; source `chronomancy/stasis.lua:129`,
    `:137-142`; helper `chronomancer.lua:188-202`; guard
    `expression_unverified` plus raw `no_transform_fit`.
  - `T_TWIST_FATE:0` —
    `max(1, ceil(floor(floor({{cts|1|6}}) * PM) * Extension))`;
    template `cts`, rounding `None`; source `chronomancy/flux.lua:157`,
    `:190-215`; helper `chronomancer.lua:188-202`; guard
    `expression_unverified` plus raw `no_transform_fit`.
- Return `status: ok` with fragment/template/args/rounding/source. Do not use
  the literal channel; the helper symbols stay in the fragment.
- Do not change `pagegen.py`, `export.py`, `xexpr.py`, or other maps.
- Tests: each fragment/template/args/source, one wrong-reason fail-closed case,
  one pagegen substitution, one export placeholder.
- Project from `backend/talent_scaling/.artifacts/ts5-post-f2b2/combined-export`
  with `source_root=backend/talent_scaling/.artifacts/ts5-post-f2b2/overlay`.

Acceptance:

- `python3 -m unittest discover -s backend -p 'test_talent_scaling.py'` passes.
- `no_annotation 495 -> 492`, `ok 3168 -> 3171`; `literal 53`, `needs_manual
  39`, `unsupported 14` unchanged.
- 75-page pagegen `52/75 -> 55/75`: See the Threads, Static History, and Twist
  Fate assemble.
- No engine run, no wiki edit, no generated artifact in git.

Return: commit hash, per-slot fragment, counts, pagegen delta, tests.

Outcome (merged `26172aa`): three PM/Extension fragments emitted.

- `T_SEE_THE_THREADS:0`, `T_STATIC_HISTORY:0`, `T_TWIST_FATE:0` move
  `no_annotation -> ok`.
- Combined projection: `no_annotation 495 -> 492`, `ok 3168 -> 3171`;
  `literal 53`, `needs_manual 39`, `unsupported 14` unchanged.
- 75-page pagegen `52/75 -> 55/75`: See the Threads, Static History, and Twist
  Fate assemble.
- Tests: 422 pass, 3 skipped. No engine run, no wiki edit.
- Follow-up: F2c-review.

## Card F2c-review — accessor source review

Depends: F2b-5 merged. Read-only source review; write only the triage doc.

Targets (7 accessor slots outside F1):

- `T_ANTIMAGIC_SHIELD:0`
- `T_FEED:0`
- `T_MANA_CLASH:0/1/2`
- `T_RESOLVE:0`
- `T_UNARMED_MASTERY:1`

Do:

- Read each engine source and record the exact displayed formula, `path:line`,
  carrier, and whether any state/equipment input changes the display.
- Check specifically: Antimagic Shield's `T_TRICKY_DEFENSES` multiplier, Mana
  Clash's `mindCrit` action vs `info` display, Resolve's crit note, Feed's
  Mindpower atom, and Unarmed's approved `0.5 * Character Level`.
- Do not emit a formula that depends on an unrecorded state; mark it sampled
  with the precise dependency.
- Reconcile exactly 7 slots and propose the emission split.
- No engine run, no code, no wiki edit.

Acceptance:

- All 7 slots accounted for individually.
- Every exact formula has a source citation and a carrier.
- Every sampled row names a concrete dependency.
- Tests still pass; only the triage doc changes.

Return: commit hash, exact/template/literal/sampled counts, and the split.

Outcome (merged `79d3eaa`): 7 exact, 0 sampled. Five existing-template rows
(`T_ANTIMAGIC_SHIELD:0`, `T_MANA_CLASH:0/1/2`, `T_RESOLVE:0`) and two A5a
literals (`T_FEED:0`, `T_UNARMED_MASTERY:1`). Antimagic Shield is the exact
base formula plus a preserved note for the `T_TRICKY_DEFENSES` multiplier (user
decision 2026-12-13); not variable text and not sampled. Tests 422 pass, 3
skipped. Full slot routes are in
[`phase5-triage.md`](phase5-triage.md#card-f2c-review-outcome-2026-12-13).

## Card F2c-1 — `max(ctmd, ctpd)` accessor carriers

Depends: F2c-review merged at `79d3eaa`.

Target: emit the five source-reviewed carriers `T_ANTIMAGIC_SHIELD:0`,
`T_MANA_CLASH:0/1/2`, and `T_RESOLVE:0` through a new exact-slot carrier map.
Keep both `ctmd`/`ctpd` calls and the outer `floor`; divide Mana Clash inside
the floor. Antimagic Shield's multiplier note stays in slot `notes`, outside
`fragment`/`desc=`. Fail closed on any other reason. Write only `wiki.py` and
`test_talent_scaling.py`.

Acceptance: tests pass; five slots `no_annotation -> ok` with no other bucket
movement; pagegen `55/75 -> 58/75` (Antimagic Shield, Mana Clash, Resolve).

Outcome (merged `f817ddd`): five carriers emitted.
- Combined projection: `ok 3171 -> 3176`, `no_annotation 492 -> 487`;
  `literal 53`, `needs_manual 39`, `unsupported 14` unchanged.
- 75-page pagegen `55/75 -> 58/75`.
- Antimagic Shield note carries `1 + combatStatScale(Cun, 0.1, 0.5)` and the
  `antimagic.lua:133-138` + `uber/cun.lua:77` refs; fragment stays base-only.
- Tests: 428 pass, 3 skipped. No engine run, no wiki edit.

## Card F2c-2 — accessor literals

Depends: F2c-1 merged at `f817ddd`.

Target: emit `T_FEED:0` (`sqrt(Talent Level) * 2 + Mindpower * 0.02`) and
`T_UNARMED_MASTERY:1` (`0.5 * Character Level`) through the reviewed literal
channel; remove the stale A4-SQRT blocker and its outdated comment. Guard the
Unarmed entry on both `character_level_atom_unavailable` and
`conditional_value`. Write only `wiki.py` and `test_talent_scaling.py`.

Acceptance: tests pass; two slots `no_annotation -> literal` with no other
bucket movement; pagegen `58/75 -> 60/75` (Feed, Unarmed Mastery).

Outcome (merged `9450a23`): both literals emitted.
- Combined projection: `no_annotation 487 -> 485`, `literal 53 -> 55`;
  `ok 3176`, `needs_manual 39`, `unsupported 14` unchanged.
- 75-page pagegen `58/75 -> 60/75`.
- `SOURCE_REVIEWED_SQRT` now has 11 rows; other literals unchanged.
- Tests: 433 pass, 3 skipped. No engine run, no wiki edit.
- Follow-up: F2d variable text (7 equipment/state slots), then F3 hard tail.

## Card F2d — variable-text channel

Depends: F2c-2 merged at `9450a23`.

Target: add `status: "variable"` as a resolved representation (descriptive plain
text per slot, no new wiki template), accept it in `pagegen.py`, mark its span
in `export.py`, and emit the 7 F1 equipment/state slots. The exact dependency
plus `path:line` stays in the slot `notes`, outside `desc=`. Write only
`wiki.py`, `pagegen.py`, `export.py`, `test_talent_scaling.py`.

Acceptance: tests pass; 7 slots `no_annotation -> variable`; pagegen
`60/75 -> 66/75` (Life Support, Molten Metal, Psychometry, Push Kick,
Shockwave Bomb, Throw Bomb).

Outcome (merged `92337cf`): channel + 7 rows emitted.
- Texts: Life Support `inscription-dependent` (0/1), Molten Metal
  `stack-dependent`, Psychometry `the total material level of worn objects`,
  Push Kick `stance-dependent`, Shockwave/Throw Bomb `gem-dependent`.
- Combined projection: `no_annotation 485 -> 478`, `variable +7`; other buckets
  unchanged.
- 75-page pagegen `60/75 -> 66/75`. Tests: 442 run, 3 skipped. No engine run,
  no wiki edit.

## Card F3 — hard tail

Depends: F2d merged at `92337cf`.

Target: two anomaly slots use the variable channel (`a randomized value`; note
records `rng.avg` stubbing and its `path:line`); `T_SHALOREN_SPEED:0` uses the
approved exact literal `100 * combatStatScale(max(Dexterity, Magic), 0.1,
0.476)`. Allow the reviewed maps to reach the exact ids even though raw
discovery marks them `correlated`, without changing any other correlated slot.
Write only `wiki.py` and `test_talent_scaling.py`.

Acceptance: tests pass; `needs_manual 39 -> 37`, `unsupported 14 -> 13`,
`literal 55 -> 56`, `variable 7 -> 9`; pagegen `66/75 -> 69/75`.

Outcome (merged `fa4cc8a`): all three slots emitted; bucket line exactly as
above; pagegen `69/75`; tests 450 run, 3 skipped. No engine run, no wiki edit.

## Card F4 — last six pages

Depends: F3 merged at `fa4cc8a`.

Target: close the six remaining cohort pages. Time Stop and Entropy use the
approved PM/Extension fragments; Defiling Touch uses its exact literal; Balance,
Block, and Dig use the variable channel. Remove the obsolete Entropy/Time Stop
blockers. Write only `wiki.py` and `test_talent_scaling.py`.

Acceptance: tests pass; `ok 3176 -> 3178`, `no_annotation 478 -> 472`, `literal
56 -> 57`, `variable 9 -> 12`; pagegen `69/75 -> 75/75`.

Outcome (merged `9af0e1b`, citation fix `6a4a50a`):
- Time Stop `max(1, ceil(floor(floor({{ctl|4|1|3}}) * PM) * Extension))`;
  Entropy `max(1, ceil(floor(floor({{cts|1|7}}) * PM) * Extension))`.
- Defiling Touch literal `(1 - combatTalentLimit(max(1, Talent Level - 4), 0,
  0.95, 0.55)) * 100`, source `cursed-aura.lua:42-43,274`.
- Balance `the accumulated solipsism threshold`; Block `a shield-dependent
  amount`; Dig `a number of turns set by the best available digger`.
- Combined projection `3178 ok / 472 no_annotation / 37 needs_manual / 13
  unsupported / 57 literal / 12 variable`; pagegen `75/75`; tests 457 run,
  3 skipped. No engine run, no wiki edit.
- Follow-up: F5 notes migration, then F6 final QA/parity/closeout.

## Card F5 — notes migration

Depends: F4 merged at `6a4a50a`.

Target: generated `desc=` carries engine text only. Reviewed slot notes are
aggregated into a separate page `notes` field, first-appearance order and
deduplicated by `(text, source_ref)`. An existing wiki `===Notes===` section is
preserved verbatim in `existing_notes`; no prose diffing. Write only
`pagegen.py`, `test_talent_scaling.py`, and `wiki-templates.md`.

Acceptance: tests pass; pagegen `75/75`; projection unchanged; all 75 `desc`
byte-identical to parent; notes appear only in the new fields; a Block sample
keeps its notes section and excludes the page footer.

Outcome (merged `2f0a58f`, fixes `337b130` and `dddcc47`):
- `assemble_page`/`page_json` return `notes` and `existing_notes`; `desc` is
  unchanged.
- 12 pages gain notes (13 records); no note text appears in `desc`.
- Notes heading parser accepts `==Notes==` through `=== Notes ===` and stops at
  the next heading, `<noinclude`, or `[[Category:` footer.
- Sample: `/tmp/opencode/ts5-f5/samples.json` (Block section preserved without
  the footer; Antimagic Shield has none).
- Tests: 467 run, 3 skipped. No engine run, no wiki edit, no committed pages.
- Follow-up: F6 final base + DLC QA, pagegen, `trap` parity, and closeout.

## Card F6 — final QA, parity, and closeout

Depends: F2-F5 merged.

Target: one full base-only and one full base + DLC extraction on the final
code; project with the correct source roots; reconcile buckets; pagegen all 75
pages; re-audit page parity with `trap` added; refresh `/tmp/wikidiff.diff`;
write the closeout report. Write `phase5-report.md`, triage appendix, README,
and the orchestrator current-board pointer only.

Acceptance: all 75 pages accounted for; 0 extraction failures; base subset
clean; 75/75 pagegen; parity counts reconcile; no wiki edit, publication, or
committed artifact.

Outcome (2026-12-14): complete. Report:
[`phase5-report.md`](phase5-report.md).
- Base 1,041 candidates / 0 failed; combined 1,489 / 0 failed; both
  `phase1.jsonl` hashes match `ts5-post-f2b2`.
- Combined buckets `3178 / 472 / 37 / 13 / 57 / 12`; base `2259 / 315 / 36 /
  13 / 47 / 9`; base subset 2,679/2,679 with 0 diffs.
- Pagegen 75/75; cohort 120 = 51 ok / 57 literal / 12 variable.
- Parity (with `trap`): 1,231 comparable pages, 656 zero-mismatch, 575
  mismatch, 1,098 instances; classes 137 stale / 706 template-choice / 40
  formula / 215 unknown-version; trap 14, all template-choice.
- `/tmp/wikidiff.diff`: 75 sections, 74 changed. Audit sha256
  `38e73408e94d0cf8e7af3b07f33a405eba3f0d605ceffbd6b5134ffa69587f7e`.
- Publication still blocked on `Template:Trap`; no wiki edit, no push.

## Handoff format (10 lines maximum)

```text
TASK: <card id>
FILES: <paths changed, or "none">
ACCEPT: <command or check> -> <pass/fail + key numbers>
COUNTS: <ok/static/sampled/manual/conditional/unsupported before -> after>
DEVIATIONS: <anything not done as written, with the reason>
FOLLOW-UP: <next card or decision needed>
```
