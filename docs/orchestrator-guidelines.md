# Orchestrator guidelines

Practical rules for the primary agent that runs multi-child work (builder waves,
refactors, audits). These are generic; `docs/builder-orchestrator.md` is the
builder-specific playbook and `docs/builder-tasks.md` is the task board.

The governing idea: **the orchestrator's context is the scarce resource**. Every
kilobyte of source code or log the orchestrator reads is a kilobyte it cannot
use for planning, and it is the reason orchestration sessions get compacted
mid-wave.

---

## 1. Context discipline

- Delegate all inspection. If you need a symbol, a path, or "does X already
  exist", spawn a read-only child and ask for the answer, not the file.
- Demand bounded answers: "≤6 lines, paths only", "one sentence plus the
  failing test name", "diff stat only".
- Never paste a file into your own context to answer a child's question. Ask
  the child to quote the two relevant lines instead.
- Keep one small durable artifact (a ledger) for state, so a lost context still
  resumes in one read.
- Read a doc once per session. Re-reads are usually a symptom of missing ledger
  state, not missing memory.
- Prefer `rg -n 'symbol' path` and `offset`/`limit` reads over whole files, but
  prefer delegation over both.

## 2. Delegation contract

Every child prompt should be self-contained: children start with empty context.
Include the task, the exact files it may write, the exact files it may read, the
files it must not read, the command that proves success, and the required return
format. Nothing else — no history, no rationale essay, no plan excerpt.

- State the return format explicitly and cap it (6–12 lines).
- Forbid prose: "do not describe your process", "no diffs, no logs, no file
  contents".
- If a child over-returns, reply with "trim to the return contract" and keep the
  session (`sessionID`) instead of re-dispatching.
- Continue a child by `sessionID` for follow-ups; do not re-explain the task.
- Never let a child spawn children unless the playbook explicitly allows one
  level of nesting.

## 3. Verification is work too — delegate it

- The orchestrator should not run acceptance suites, read diffs, or audit
  fixtures. That is a QA child and a reviewer child.
- QA returns one line: `<command> -> pass|fail` plus the first failing assertion.
- The reviewer reads the diff and returns `clean` or findings ordered by
  severity, ≤10 lines, with file:line.
- Keep the orchestrator's judgement for: scope, ordering, decisions, escalation.

## 4. Parallelism

- Fan out by file ownership, not by topic. Two children may run at once only if
  their write sets are disjoint.
- Cap concurrency by resource type: cheap read-only or frontend children can run
  6–8 at a time; anything that boots a server or engine gets 1–2 and a unique
  port.
- Sequence only real dependencies: generated fixtures, shared router/shell,
  payload shapes consumed by another card.
- Do not start a later wave to "fill idle time" while a shared file is in
  flight; that produces merge conflicts that cost more than the wait.

## 5. Isolation and merges

- One task = one worktree = one child = one merge. Never let two children share
  a working tree.
- Merge in dependency order, immediately after review passes, not in batches at
  the end. Long-lived branches rot.
- Remove the worktree right after merge; never force-remove uncommitted work
  without explicit confirmation.
- Keep the main workspace clean so a failed merge is easy to unwind.

## 6. Failure handling

- First failure: re-dispatch in the same worktree with the failing output quoted
  (2 lines max).
- Second failure on the same task: stop, split the card, or fix the contract.
  Do not stack workarounds.
- Never "just fix it yourself" while other children run; that is how the
  orchestrator ends up coding and losing its context.
- A child that reports context pressure is a signal the card is too large, not
  that the prompt needs more explanation.

## 7. Decisions and escalation

- The orchestrator owns sequencing and scope. It does not own product
  decisions, contract shapes, or copy.
- Batch open questions for the user; never trickle five questions across a wave.
- When blocked, ask with options and a recommendation, then record the answer in
  the durable doc (contract, task board, feedback doc) — not only in chat.
- Escalate immediately on: file-set collisions, shared-file needs, missing
  schema, destructive actions, repeated test failure.

## 8. Communication budget

- Progress updates: ≤15 lines, state only (merged / running / blocked / next).
- No logs, diffs, stack traces, or code in status updates. Quote at most one
  line when it is the crux.
- When the user asks "what's next", answer with a decision and a default choice,
  not a survey.
- Updating a shared board/tracker is a write, not a read. Never re-read the whole
  board to change one status; edit the single known line, or batch the wave's
  status changes into one write at the end. Keep the ledger authoritative and the
  board a projection of it.

## 9. Anti-patterns (learned the hard way)

| Anti-pattern | Why it hurts | Instead |
| --- | --- | --- |
| Orchestrator greps the repo "just to check" | eats context, duplicates work | `builder-explore`, answer ≤6 lines |
| Orchestrator writes the small fix itself | loses context, breaks ownership | dispatch a small card or extend one |
| Full child transcripts read back | largest single context leak | read the handoff only |
| Acceptance run in the orchestrator's shell | huge output dumps | QA child returns one line |
| Five questions asked one at a time | five round trips | batch into one `question` call |
| Wide wave with shared files | merge conflicts, rework | sequence shared files first |

## 10. Further reading

- Anthropic, *Building effective agents* —
  <https://www.anthropic.com/engineering/building-effective-agents>
- Anthropic, *Effective context engineering for AI agents* —
  <https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents>
- OpenCode docs (agents, subagents, permissions) — <https://opencode.ai/docs>
