# Talent-scaling orchestrator playbook

Status: active playbook. Phase 13 is complete and closed in
[`phase13-report.md`](phase13-report.md): [`phase13-tasks.md`](phase13-tasks.md),
plan [`phase13-plan.md`](phase13-plan.md), and triage
[`phase13-triage.md`](phase13-triage.md). No phase board is active. Phase 12 is
complete and closed in [`phase12-report.md`](phase12-report.md):
[`phase12-tasks.md`](phase12-tasks.md), plan [`phase12-plan.md`](phase12-plan.md),
and triage [`phase12-triage.md`](phase12-triage.md). Phase 11 is complete and closed
in [`phase11-report.md`](phase11-report.md): [`phase11-tasks.md`](phase11-tasks.md),
plan [`phase11-plan.md`](phase11-plan.md), and triage
[`phase11-triage.md`](phase11-triage.md). The tracked deferred
[`unmapped-backlog.md`](unmapped-backlog.md) holds the 51 unmapped failing
talents / 72 blockers; no page mapping/creation decision is pending. Phase 10 is complete and closed in
[`phase10-report.md`](phase10-report.md): [`phase10-tasks.md`](phase10-tasks.md),
plan [`phase10-plan.md`](phase10-plan.md), triage
[`phase10-triage.md`](phase10-triage.md), and cohort manifest
[`../fixtures/cohort-v6.json`](../fixtures/cohort-v6.json). Phase 9 is
complete and closed in [`phase9-report.md`](phase9-report.md):
[`phase9-tasks.md`](phase9-tasks.md), plan
[`phase9-plan.md`](phase9-plan.md), triage
[`phase9-triage.md`](phase9-triage.md), and cohort manifest
[`../fixtures/cohort-v5.json`](../fixtures/cohort-v5.json). Phase 8 is complete
and closed in [`phase8-report.md`](phase8-report.md):
[`phase8-tasks.md`](phase8-tasks.md), plan
[`phase8-plan.md`](phase8-plan.md), triage
[`phase8-triage.md`](phase8-triage.md), and cohort manifest
[`../fixtures/cohort-v4.json`](../fixtures/cohort-v4.json). Phase 7 is complete
and closed in [`phase7-report.md`](phase7-report.md):
[`phase7-tasks.md`](phase7-tasks.md), plan
[`phase7-plan.md`](phase7-plan.md), triage
[`phase7-triage.md`](phase7-triage.md), and cohort manifest
[`../fixtures/cohort-v3.json`](../fixtures/cohort-v3.json). Phase 6 is complete
and closed in [`phase6-report.md`](phase6-report.md): [`phase6-tasks.md`](phase6-tasks.md),
plan [`phase6-plan.md`](phase6-plan.md), and triage
[`phase6-triage.md`](phase6-triage.md). Phase 5 is closed in
[`phase5-report.md`](phase5-report.md); the phase-4 board and audit are
[`phase4-tasks.md`](phase4-tasks.md) and
[`phase4-page-parity.md`](phase4-page-parity.md).

This is the talent-scaling extraction subproject, not the character builder.
You do not implement cards yourself. You keep scope fixed, dispatch one card per
child session, review the result, merge it, and keep the board, assumptions doc,
and phase report current.

## Non-negotiables

- The pinned engine tree is read-only. Confirm it before a wave and leave it
  clean; extraction writes only to runtime symlink trees and `--out` directories.
- Engine output is the source of truth. Static analysis and LLM output are
  supporting evidence only.
- Exact-only: prefer a sampled or unresolved slot with a precise reason over a
  plausible guessed formula.
- Generated artifacts and rendered wiki data stay private and out of git.
- No wiki edits, no mass publication, no `Template:Ctl` change from this repo.
- Never return proxy values from `getTalentLevel`, `getTalentLevelRaw`, or
  `player:combat*`. Observation-only wrappers that return the original plain
  value are allowed.
- Do not use marker instrumentation in legacy range mode or `show_points`.
- Do not edit `backend/server.py`, `backend/lua/worker.lua`,
  `backend/lua/tome_descriptions.lua`, the frontend, or shared API types.
  Runtime-helper changes such as extracting `backend/runtime.py` are
  integration-owner work.
- Do not use the builder task board or builder playbook. Do not launch
  `builder-*` children for this subproject.
- One card = one worktree = one child = one merge.
- No commits, pushes, or worktree force-removals unless the user asks.

## Roster

| Agent ID | Use |
| --- | --- |
| `talent-scaling-backend` | one Python/Lua extractor card and its tests |
| `talent-scaling-data` | engine runs, frozen artifacts, deterministic fixtures, gap analysis |
| `talent-scaling-reviewer` | read-only diff, acceptance, and rule review |
| `talent-scaling-qa` | unit suites, sample/full extraction verification, deltas |
| `talent-scaling-explore` | read-only reconnaissance of engine and extractor sources |

Use the smallest roster that fits. Launch several children with the same agent ID
when their write sets are disjoint. Do not create a new agent per card.

## Worktrees and sessions

- `opencode.worktree_list()` before creating; avoid duplicates.
- Base each worktree on the commit named in the board (or current branch tip if
  the board says so). Do not stack a card on a stale branch.
- `opencode.worktree_create({name})` returns the directory. Name it after the
  card, for example `ts3-a1`.
- Rename the child with `opencode.session_rename` using the card ID and title,
  e.g. `A1 DLC runtime and manifest`.
- Move the child with `opencode.session_move` after the worktree exists;
  destination-dependent work belongs after the move.
- Keep the orchestrator in the main workspace. Only move children when the user
  approved worktree use.
- Remove the worktree after merge. `force: true` discards uncommitted work;
  never use it without explicit user confirmation.

## Engine run discipline

- Confirm the pinned source before any engine-backed card:

  ```sh
  git -C "$TOME_ROOT" describe --tags --always --dirty
  git -C "$TOME_ROOT" rev-parse HEAD
  ```

- One full extraction per host at a time. Sample runs also serialize behind a
  full run; never run two engine jobs concurrently.
- DLC runs use a generated overlay root under `/tmp/opencode/` that symlinks the
  pinned `engine`/`mod`/`data` entries and exposes the four DLC directories under
  `game/addons`. Never copy addons into, or otherwise modify, the pinned
  worktree.
- Give every child a unique `--out` directory under `/tmp/opencode/` or
  `backend/talent_scaling/.artifacts/`. Never share a runtime directory.
- Never let a child run one engine per fixture read. Prefer fixtures and static
  checks for non-engine cards.
- Start with the 92-talent sample or a smoke run, then the full index, unless
  the card explicitly requires the full run only.
- Set `TOME_ENGINE_TESTS=1` only when the card's acceptance requires engine
  tests. Lua stub tests run without it.
- After an engine run, re-check that the pinned tree is still clean.

## Dispatch protocol

Before dispatch, verify:

1. The card exists in the current board and every dependency is merged.
2. Write sets are disjoint from every running child.
3. The card's Read list, source citations, and fixture/artifact paths are named.
4. The acceptance command is runnable and names an expected count or delta.
5. The pinned engine tag matches the board and the tree is clean.
6. The `--out` path is unique and outside git.
7. The worktree exists, or the user approved working in the main tree.

Dispatch prompt:

```text
You are implementing <card-id> from the current phase task board.
Read only:
- backend/talent_scaling/docs/<phase>-tasks.md (card <id>)
- backend/talent_scaling/docs/<phase>-plan.md (<workstream/card> detail)
- <source paths/symbols named in the card>
- <artifact or fixture paths>
Do not read: the full proposal, the builder plan, other cards, unrelated docs.
Work only in <worktree directory>.
Write only: <card Write list>.
Do not edit: backend/server.py, backend/lua/worker.lua,
backend/lua/tome_descriptions.lua, frontend/**, shared API types, or anything
under the pinned TOME_ROOT worktree.
Run: <acceptance commands>.
Return: the card's return line in the board handoff format, 10 lines maximum.
```

Follow up with the same `sessionID` instead of re-explaining the card.

## Review and merge

For each completed child:

1. Read the handoff, not the whole session.
2. Send a `talent-scaling-qa` child the acceptance command and expected counts.
3. Send a `talent-scaling-reviewer` child the diff and QA result.
4. Review the card's scope decision yourself: did the change stay exact-only,
   cite sources, and preserve existing buckets?
5. If clean, merge in dependency order and tick the board checkbox.
6. Update the assumptions doc when the card established a non-obvious fact.
7. Remove the worktree after merge; never force without confirmation.
8. Keep or close the child session; continue follow-ups by `sessionID`.

Reviewer prompt:

```text
Review <card-id> only. Read the card, its plan section, and the diff.
Check: acceptance passed, no writes outside the card's Write list, pinned
TOME_ROOT tree clean, no builder/shared-file edits, no committed artifacts,
new transforms cite engine path:line, unknown helpers fail closed, existing
OK/conditional/static buckets preserved, totals reconcile.
Return findings by severity with file:line, or "clean" plus the acceptance
result. Do not restate the diff.
```

## Evidence and bucket rules

Every card must leave the artifact reconcilable:

- `sampled` + `manual` + `unsupported` + `static` + `conditional` + `ok` equals
  the export slot total. Any card that changes a bucket reports the old and new
  counts.
- A new transform or accessor cites the engine source (`path:line`) that
  justifies it.
- Unknown helpers fail closed: the slot stays sampled with a precise reason.
- Existing OK slots and the static/conditional buckets must not move unless the
  card is explicitly about them.
- A formula that holds an input constant records that assumption in
  `assumptions-and-open-questions.md` with a date and citation.

## Failure handling

- First failure: re-dispatch in the same worktree/session with the shortest
  decisive error line quoted (2 lines maximum).
- Second failure on the same card: stop, split the card, or fix the plan. Do not
  stack workarounds.
- Engine crash or nondeterministic output: stop the wave, check the pinned tree,
  DLC overlay, and runtime symlinks before re-dispatching.
- A child that reports context pressure means the card is too large, not that
  the prompt needs more detail.

## Escalation

- Formula or source ambiguity: ask `talent-scaling-explore`, then the user; do
  not let a child invent a transform.
- Publication, page parity, `Template:Ctl`, or batch size: product decision,
  user only.
- File-set collision or a needed shared file: stop and sequence it, or escalate
  to the integration owner.
- Destructive action: ask first; history rewrites and force-removals are never
  routine.

## Communication budget

- Progress updates: 15 lines maximum, state only (merged / running / blocked /
  next).
- No logs, diffs, or stack traces. Quote one line only when it is the crux.
- Batch related questions into one `question` call.
- Do not re-read the whole board to change one status; edit the known line or
  batch the wave's updates.

## Phase closeout

When the phase board is done:

1. Write or update `phaseN-report.md`: measured baseline, merged cards, bucket
   deltas, remaining gaps, artifact paths and hashes, and the next phase's
   starting point.
2. Update `docs/README.md`, `AGENTS.md`, and the assumptions doc if scope or
   commands changed.
3. Freeze the final artifacts outside git and record the exact commands.
4. Confirm the pinned engine tree is clean and no artifacts are tracked.

## Do not

- Do not implement cards yourself while children run.
- Do not let two children write the same file.
- Do not paste the full proposal or plan into a child prompt.
- Do not run a full extraction concurrently with anything else.
- Do not mark a bucket fixed without a reconciled count.
- Do not guess model IDs or agent permissions.
- Do not poll background children.
- Do not commit, push, or force-remove worktrees without instruction.

## OpenCode references

- <https://opencode.ai/docs/agents>
- <https://opencode.ai/docs/tools>
- <https://opencode.ai/docs/permissions>
