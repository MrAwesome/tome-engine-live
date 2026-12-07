# Phase 3 plan: DLC support, gap triage, publication readiness

Status: planned; no implementation started
Last updated: 2026-12-07
Base code: `talent-scaling-extraction` at `696fd31` (Stealth conditional merge).
Start phase-3 worktrees from the commit that contains this plan; the board names
the exact base.

This is the orchestration plan for the next phase. It turns the provisional DLC
survey into supported, reproducible DLC extraction, then decides which remaining
gaps are worth fixing before any wiki publication work. It is not a wiki-edit
plan.

## Measured starting point

Base game, full index (`--all`, base only):

| Measure | Value |
| --- | ---: |
| Candidates / visible | 1,041 / 1,040 |
| Export slots | 2,679 |
| OK / scaling | 1,867 / 2,458 (76.0%) |
| Clean talents | 615 / 1,010 |
| Sampled / manual / unsupported | 419 / 158 / 14 |

Base + official DLC, provisional run (all four DLCs loaded):

| Measure | Base subset | DLC-only | Combined |
| --- | ---: | ---: | ---: |
| Talents with slots | 1,010 | 432 | 1,442 |
| Export slots | 2,679 | 1,090 | 3,769 |
| OK / scaling | 1,867 / 2,458 (76.0%) | 863 / 982 (87.9%) | 2,730 / 3,440 (79.4%) |
| Clean talents | 615 | 344 | 959 |
| Sampled | 419 | 111 | 530 |
| Manual | 158 | 8 | 166 |

The DLC numbers are provisional: they came from a temporary monkeypatch
(`/tmp/opencode/next-phase-2/run_dlc_extract.py`) and an overlay root, not from
committed extractor support. The committed probe is base-game only. The base
subset was bucket-identical to the base-only run, so DLC loading did not perturb
base results.

Remaining sampled reasons combined:

| Reason | Slots |
| --- | ---: |
| `no_transform_fit` | 447 |
| `conditional_value` | 60 |
| `ambiguous_composition` | 10 |
| `ambiguous_call` | 7 |
| `transform_unsupported` | 4 |
| `ambiguous_transform` | 1 |
| `stat_derived_arguments` | 1 |

## Phase goal

1. Make official DLC loading first-class, allowlisted, version-checked,
   hash-recorded, and reproducible from the repository.
2. Re-run base + DLC, freeze the new baseline, and prove the base subset is
   unchanged.
3. Produce a gap report for the remaining 530 sampled and 166 manual slots,
   split by shape and addon, with a short list of high-yield, source-faithful
   fixes.
4. Prepare publication decisions: page parity audit, `Template:Ctl` mastery
   dependency, and a reviewed batch plan.

## Non-goals

- No wiki edits from this repository. Template syntax tests remain limited to
  `https://te4.org/wiki/User:Gleesus`.
- No mass publication, no page rewrites, no `Template:Ctl` edit until the user
  approves the batch.
- No guessed formulas. Exact-only remains the rule; "approximately" is still
  deferred.
- No user addons. Only the four official DLCs are in scope.
- No changes to the runtime service, builder, shared renderer, or shared API.
- No full page-parity implementation until the user gives a go-ahead.
- No generated artifacts committed to git.

## Decisions already made

- DLC is first-class in principle; the provisional survey is not the supported
  interface.
- The 92-talent sample is a compatibility benchmark, not the deliverable. The
  full base + DLC index is the rollout target.
- Base-game extraction is stable enough to freeze as the regression baseline.
- Page parity and `Template:Ctl` remain queued, not started.

### 2026-12-07 decisions (user)

- DLC sources run from an overlay root under `/tmp/opencode/`, not from a copy
  inside the pinned `tome-1.7.6` worktree. This supersedes the older
  assumptions-log instruction to copy the addon directories into the worktree.
- The four-DLC allowlist is final for phase 3: `ashes-urhrok`, `cults`, `orcs`,
  and `possessors`. `possessors` records `addon_version: null`.
- Per-talent origin metadata is `source_kind` plus `addon_id` only. Do not build
  a per-talent source file/line index in phase 3.
- After B1, coverage (B2) is the priority. C1 starts only after B2 and an
  explicit wiki-batch go-ahead.

## Orchestrator rules

Use one card = one worktree = one child = one merge. Do not use the builder task
board; this is the talent-scaling subproject.

- Base worktrees on `b550691` (this plan commit) unless the user says otherwise.
- Engine runs are resource-heavy: one extraction per host at a time, unique
  `--out` directories, no shared runtime directories.
- The extractor must not edit the pinned `tome-1.7.6` worktree. Every DLC run
  uses a generated overlay root under `/tmp/opencode/` that symlinks
  `engine`/`mod`/`data` and exposes the four DLC directories under
  `game/addons`.
- QA and review are separate children. The orchestrator does not run the full
  acceptance suite or read full diffs.
- Merge in dependency order, immediately after review. Remove the worktree
  after merge.
- Do not push or open a PR without explicit instruction.
- If a card needs a shared file, sequence it before parallel work rather than
  merging two writers.
- If a formula is not source-faithful, leave the slot sampled with a precise
  reason. Do not hide it in the static bucket.
- Return format for implementation children: commit hash, test count, sample
  and full-index deltas, changed statuses, and any deviation, in ≤10 lines.

## Workstream A — first-class DLC support

### Card A1 — DLC runtime and manifest support

Depends: none.

Write only:

- `backend/talent_scaling/probe.py`
- `backend/talent_scaling/cli.py`
- `backend/talent_scaling/lua/probe.lua`
- `backend/talent_scaling/record.py`
- `backend/test_talent_scaling.py`

Read only:

- `backend/talent_scaling/docs/render-scope.md` (DLC inclusion)
- `backend/talent_scaling/docs/assumptions-and-open-questions.md` (DLC caveats)
- `backend/server.py:discover_addons` and `prepare_runtime` (reference
  implementation; do not import the server)
- `backend/talent_scaling/docs/proposal.md` §17.1 (manifest schema)

Do:

- Add an explicit opt-in for official addons, e.g. `--addons` with the default
  still base-only. Do not silently load `game/addons`.
- Discover addons under `<tome-root>/game/addons`, accepting both
  `addons/<dir>/init.lua` and `addons/<dir>/<dir>/init.lua`. For a DLC run,
  `<tome-root>` is the overlay root under `/tmp/opencode/`; the pinned
  `tome-1.7.6` tree stays untouched.
- Provide the overlay creation path in the extractor or CLI: symlink the pinned
  `engine`, `mod`, `data`, and `thirdparty` entries into the overlay root and
  expose the four DLC directories under `game/addons`. Tests use a fake source
  tree instead of a real overlay.
- Allowlist all four addons: `ashes-urhrok`, `cults`, `orcs`, and `possessors`.
  Ignore `for_module != "tome"` and unknown short names unless a future flag
  explicitly allows them.
- Version gate: use the addon's module `version` (for example `{1,7,4}`) and
  require it to be compatible with the engine version. Record both module
  `version` and `addon_version` when present. `possessors` has no
  `addon_version`; record `null` rather than inventing one.
- Create `runtime/dlc/tome-<short_name>-<version>` symlinks in sorted key order
  and write the matching `versions.lua` list. Record `load_index`.
- Record a deterministic addon `content_hash`: walk the addon directory, sort
  relative paths, hash the path plus file bytes, and store `sha256:<hex>`.
  Document the exact algorithm in the doc card or code docstring.
- Extend the manifest `engine` block with `addons: [...]` entries containing
  `addon_id`/`short_name`, `addon_key`, `dir_name`, `addon_version`,
  `module_version`, `content_hash`, and `load_index`. Keep old manifests valid;
  the field is additive.
- Add per-talent origin metadata: `source_kind` (`base`/`dlc`) and `addon_id`
  (`null` for base). Use `tip.dlc` / `t._dlc` from the engine; do not infer from
  the talent id. The probe enumerate response may carry the addon id. Do not add
  a per-talent source file/line index in phase 3.
- Add unit tests using a temporary fake source tree and fake addon init files:
  discovery, allowlist, version gate, sorted load order, symlinks, manifest
  fields, and base-only default. Do not require a real engine for these.
- Keep `T_ATTACK` excluded exactly as today.

Acceptance:

- `python3 -m unittest discover -s backend -p 'test_*.py'` passes.
- Base-only extraction still reports 1,041 candidates and the existing base
  buckets.
- A DLC smoke run sees the four addons, 2,094 engine talents, and 1,488 visible
  talents.
- A full DLC run has 0 failures, 100% record-only parity, and the base subset
  matches the base-only run exactly.

Return: commit hash, test count, addon keys/hashes, base bucket comparison, DLC
counts, and any deviation.

### Card A2 — freeze the supported DLC baseline

Depends: A1 merged.

Write only:

- `backend/talent_scaling/docs/render-scope.md`
- `backend/talent_scaling/docs/assumptions-and-open-questions.md`
- `backend/talent_scaling/docs/wiki-templates.md` only if a DLC template note is
  actually needed

Do not change extractor code in this card.

Do:

- Run base-only and base + DLC full extraction from the committed interface.
  DLC runs use the generated overlay root; record the exact overlay layout and
  commands.
- Freeze the artifacts outside git (for example
  `/tmp/opencode/next-phase-2/final-dlc-*`) and record the exact commands.
- Compare the base subset to the pre-DLC baseline; it must be identical in
  bucket counts and slot statuses.
- Update the DLC section with: allowlist, overlay expectation, version gate,
  hashes, load order, and the measured base/DLC/combined counts.
- State explicitly that the old provisional wrapper is superseded.

Acceptance:

- Both runs complete with 0 failures and full parity.
- Base subset is unchanged.
- DLC-only counts are recorded; any movement from the provisional run is
  explained.
- Docs contain the reproducible command and the artifact paths.

Return: commands, commit hash, base comparison, DLC/combined totals, doc paths.

## Workstream B — full-index gap triage

### Card B1 — gap report (read-only analysis)

Depends: provisional full DLC artifacts for the draft; finalize after A2 freezes
the supported artifacts.

Write only:

- `backend/talent_scaling/docs/phase3-gap-report.md`
- optional JSON under `/tmp/opencode/next-phase-2/` (not git)

Do not change source code, fixtures, or generated artifacts in git.

Do:

- Use the frozen base + DLC export. For every sampled slot, assign one shape:
  - accessor/helper return not recorded (`getTalentRadius`, `getShieldAmount`,
    `getCun`, etc.)
  - composite arithmetic around a recorded primitive
  - string composition / non-numeric formatting
  - missing or non-standard `info` function
  - stubbed/nondeterministic helper (`rng.avg`, etc.)
  - other, with a precise reason
- Split counts by base vs DLC and by template family (`cts`, `ctl`, `ctspd`,
  `ctmd`, `ctwd`, `ctstd`, `css`, `gtl`, `ctpd`, `ctid`, `csl`, other).
- Split `needs_manual` by field/template cause; do not mix it with sampled.
- List the top 20 talents by remaining gap and the top 10 repeated shapes.
- Recommend at most three next fixes, each with an estimated slot count, source
  citations, and a risk note. Do not propose a fix that requires guessing.
- Keep every sampled slot accounted for; reconcile totals.

Acceptance:

- `sampled` + `manual` + `unsupported` + `static` + `conditional` + `ok` equals
  the export slot total.
- Every sampled slot has exactly one shape.
- The report separates "publishable now" from "needs more work" and does not
  recommend broad grammar widening without evidence.

Return: report path, reconciled counts, top three recommendations, and any
bucket that could not be classified.

### Card B2 — recovery spike (gated)

Do not start until B1 is reviewed and the user picks a target. The orchestrator
must not assume the target is "widen the grammar." B2 is the chosen priority
after B1 (2026-12-07); B1 still selects the shape.

The card must:

- implement exactly one high-yield shape from B1;
- cite the engine source for every new transform or accessor;
- verify the emitted fragment against the full recorded context grid;
- preserve all existing OK slots and the conditional/static buckets;
- fail closed on unknown helpers;
- add regression tests and run the 92-talent sample plus the full base + DLC
  index;
- report added slots, changed slots, and any new sampled reasons.

## Workstream C — publication readiness

### Card C1 — page parity audit (read-only, gated)

Depends: user go-ahead. Do not start from this plan alone.

Write only:

- `backend/talent_scaling/docs/phase3-page-parity.md`

Do:

- Use the 92-talent sample and, if practical, the full index. Classify every
  page mismatch as stale page, template-choice difference, missing page,
  formula/engine difference, or parser limitation.
- Separate "page is older than the engine" from "our fragment is wrong."
- Identify the pages that can be updated without a template change and the
  pages blocked on `Template:Ctl`.
- Do not edit wiki pages or generated wiki text.

### Card C2 — `Template:Ctl` mastery dependency (queued)

This remains a wiki-side task, not a repo task:

- append the fifth positional mastery parameter after the `raw` branch;
- test only under `User:Gleesus`;
- do not publish mastery fragments until it lands;
- keep the repo exporter unchanged unless the agreed template syntax changes.

## Wave order

1. **Wave 1:** A1 (DLC support) and B1 (gap report) may run in parallel because
   their write sets are disjoint. B1 uses the provisional artifacts and must
   label them provisional.
2. **Wave 2:** A2 after A1 merges; B1 refreshes its numbers against the frozen
   A2 artifacts; B2 only after B1 review and user target.
3. **Wave 3:** C1 only after B2 merges and with an explicit wiki-batch
   go-ahead; C2 when the wiki batch is scheduled.

Do not start A2 before A1 is merged. Do not start B2 while A1 or A2 is changing
the extractor. Do not run two full engine extractions concurrently.

## Phase acceptance

Phase 3 is complete when:

- DLC loading is committed, allowlisted, version-gated, hash-recorded, and
  reproducible;
- base-only and base + DLC full runs are frozen with 0 failures and full parity;
- the base subset is unchanged by DLC loading;
- the gap report reconciles every slot and gives an evidence-based next target;
- page parity and `Template:Ctl` remain explicitly gated, not silently started.

## Resolved decisions

All four questions below were answered by the user on 2026-12-07; see
[`phase3-tasks.md`](phase3-tasks.md#decisions-2026-12-07) for the short form.

1. DLC sources live in a generated overlay root under `/tmp/opencode/`. The
   pinned worktree is not modified.
2. The four-DLC allowlist is final; `possessors` is allowed with
   `addon_version: null`.
3. Per-talent origin metadata is `addon_id` only; no source file/line index.
4. B2 coverage is the next priority after B1; C1 waits for B2 and a wiki-batch
   go-ahead.
