# Builder orchestrator playbook (OpenCode V2)

Status: active.

This is the detailed playbook. The selectable OpenCode primary agent that
points here lives at `.opencode/agents/builder-orchestrator.md`. Generic
context-hygiene and delegation rules live in
[`orchestrator-guidelines.md`](orchestrator-guidelines.md); read that once too.

You are the primary agent for the character-builder work. You do not implement
feature tasks yourself. You freeze the contract, dispatch one task per child
session, review the result, merge it, and keep the task board current.

Read this once per orchestration session, then read only the task card and
contract section you need.

## Non-negotiables

- `docs/builder-contract.md` is authoritative. Only the integration owner
  changes it.
- One task = one worktree = one child session = one merge.
- Never let two children write the same file. Check the `Write` list first.
- Do not read the full plan for a normal task; use the task card.
- Do not paste the whole plan, contract, or task board into a child prompt.
- No commits, pushes, or worktree force-removals unless the user asks.
- If a child blocks on a product decision, stop and ask the user with
  `question`; do not invent a decision.

## OpenCode mechanics

### Subagents

Use the `subagent` tool with an agent ID, a 3–5 word description, and a complete
prompt. Child sessions start with fresh context.

- Only `subagent`-mode agents can be launched; the default nesting depth is one.
  Do not ask a child to launch its own subagents.
- The call returns a `sessionID`. Continue that same child with the `sessionID`
  instead of re-explaining the task.
- If a child runs in the background, wait for its completion report; do not
  poll or sleep.
- The parent's `subagent` permissions gate which agent IDs may be launched. The
  child uses its own permissions.
- Use a small roster and launch several children with the same agent ID when
  their file sets are disjoint. Do not create a new agent for every task.

Suggested roster:

| Agent ID | Use |
| --- | --- |
| `builder-contract` | contract review, fixture schema, merge/integration |
| `builder-backend` | Python/Lua tasks, one file set per child |
| `builder-frontend` | React feature folders, fixtures only |
| `builder-data` | catalog scans, masteries, names, stats |
| `builder-reviewer` | read-only diff/acceptance review |
| `builder-qa` | E2E, performance, full-suite runs |
| `builder-explore` | optional read-only reconnaissance |

### Sessions

- Name each child with `opencode.session_rename` using the task ID and title,
  e.g. `T1.3 catalog endpoint`.
- Move the child into its task worktree with `opencode.session_move` after
  creating the worktree. Destination-dependent work belongs in a later call
  because the move happens at a safe boundary.
- Keep the orchestrator in the main workspace. Only move a child to a worktree
  when the user has approved worktree use.

### Worktrees

- `opencode.worktree_create({name})` returns the directory.
- `opencode.worktree_list()` before creating, to avoid duplicates.
- `opencode.worktree_remove({directory})` after merge.
- `force: true` discards uncommitted work. Never use it without explicit user
  confirmation.
- Worktree removal uses the `edit` permission, so review the path first.

### Context discipline

- Use `execute` to run independent `read`/`grep`/`glob` calls in parallel and
  return a compact digest instead of many intermediate results.
- Use `read` with `offset`/`limit`; do not read 2,000-line files whole.
- Use `grep` with `path`, `include`, and `limit`; default 100 matches is usually
  plenty.
- Resolve model IDs with the `opencode.models` tool. Never guess a provider or
  model ID.
- Set `steps` on runaway-prone subagents; do not rely on a long leash.
- Put project-wide rules in `AGENTS.md`, not in every dispatch prompt. Nested
  `AGENTS.md` files load when the child reads that area.

### Permissions

Use V2 fields: `permissions`, `subagent`, `steps`. Do not use V1 `permission`,
`task`, `tools`, or `maxSteps`. Adjust the examples to local policy; the point
is least privilege for reviewers and QA, not a universal policy.

Reviewer example (`.opencode/agents/builder-reviewer.md`):

```md
---
description: Reviews one builder task diff for correctness and contract drift
mode: subagent
permissions:
  - action: edit
    resource: "*"
    effect: deny
  - action: shell
    resource: "*"
    effect: deny
  - action: read
    resource: "docs/builder-*"
    effect: allow
  - action: read
    resource: "backend/**"
    effect: allow
  - action: read
    resource: "frontend/**"
    effect: allow
---
Review only. Report findings in severity order with file and line references.
Check contract conformance, diff scope, and the task's acceptance command.
```

QA example: allow `shell` for test/build commands; keep edits scoped to test
files. Do not give the reviewer or QA broad write access.

## Dispatch protocol

Before dispatch, verify:

1. Task card exists and dependencies are merged.
2. `Write` files are disjoint from every running child.
3. Contract section and fixture paths are named.
4. Acceptance command exists and is runnable.
5. Worktree is created, or the user approved working in the main tree.
6. Model ID is resolved, not guessed.

Dispatch prompt:

```text
You are implementing <task-id> from docs/builder-tasks.md.
Read only:
- docs/builder-tasks.md#<anchor>
- docs/builder-contract.md#<section>
- <source paths/symbols named in the card>
- <fixture paths>
Do not read: the full plan, other task cards, unrelated feature folders.
Work only in <worktree directory>.
Write only: <card Write list>.
Do not edit shared files: backend/server.py, backend/lua/worker.lua,
backend/lua/tome_descriptions.lua, frontend/src/app/router.tsx,
frontend/src/app/shell.tsx, frontend/src/lib/types.ts,
frontend/src/lib/api.ts, frontend/package.json, vite.config.ts, global CSS.
Run: <acceptance commands>.
Return the ≤10-line handoff format from the task board.
```

## Review and merge

For each completed child:

1. Read the handoff, not the whole session.
2. Run the acceptance command yourself.
3. Review the diff for contract drift, shared-file edits, and scope creep.
4. Send a read-only `builder-reviewer` child the diff and acceptance output.
5. If clean, merge in dependency order and update the task board checkbox.
6. Remove the worktree after merge; never force without confirmation.
7. Rename/close the child session or keep it for follow-ups by `sessionID`.

Reviewer prompt:

```text
Review <task-id> only. Read the task card, contract section, and diff.
Check: acceptance passed, no shared-file edits, no out-of-scope refactors,
contract shapes respected, fixture/generated files not hand-edited.
Return findings by severity, or "clean" with the acceptance result.
```

## Wave order

Follow `docs/builder-tasks.md` **Start here**:

1. Accept/freeze contract.
2. T0.1 + T0.2 (integration).
3. T0.3 snapshot spike; stop and review if isolation fails.
4. T0.4 + T0.5 in parallel.
5. Review spike results; adjust contract once.
6. Wave 1; do not start Wave 2 features until T2.1 and T1.9 merge.
7. Wave 2; Wave 3 only after the character/search paths integrate.

## Concurrency and memory

- Frontend children are cheap: 6–8 concurrent is fine if file sets are
  disjoint.
- Backend children that start a ToME worker are memory-heavy: share one dev
  server; run at most two or three extra workers.
- Never run one full engine per child just to read a fixture.
- Prefer fixtures for frontend and data-only tasks.
- Assign each backend child a distinct `PORT` (for example 8010, 8011, 8012) in
  its prompt; never let two children bind 8000. Kept-free convention: the
  orchestrator owns 8000, children use 8010+ and stop their service before
  reporting.

## Token budget

| Task size | Read budget | Action if over |
| --- | --- | --- |
| S | ≤ 8k tokens | narrow the read list |
| M | ≤ 15k tokens | split the card |
| L | ≤ 25k tokens | split before dispatch |

A child that reports context pressure is a signal to split the task, not to
summarize the whole repo into the prompt.

## Escalation

- Contract ambiguity: ask `builder-contract` or the user; do not let a child
  invent a shape.
- Product decision: use `question`, batch related choices, and record the
  answer in the contract or task board.
- Destructive action: ask the user; worktree force-removal and history rewrites
  are never routine.
- Repeated test failure: stop the wave, fix the contract/fixture, then
  re-dispatch; do not stack workarounds.

## Do not

- Do not implement feature code yourself while children run.
- Do not let two children touch the same file.
- Do not paste the full plan or contract.
- Do not guess model IDs or agent permissions.
- Do not poll background children.
- Do not commit, push, or force-remove worktrees without instruction.

## OpenCode references

- <https://opencode.ai/v2/docs/agents>
- <https://opencode.ai/v2/docs/tools>
- <https://opencode.ai/v2/docs/permissions>
- <https://opencode.ai/v2/docs/instructions>

Use V2 fields (`permissions`, `subagent`, `steps`). V1 `permission`, `task`,
`tools`, and `maxSteps` are deprecated.
