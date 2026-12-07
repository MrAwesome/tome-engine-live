---
description: Implements one Python/Lua talent-scaling task in its own file set
mode: subagent
steps: 70
permissions:
  - action: "*"
    resource: "*"
    effect: deny
  - action: external_directory
    resource: "~/code/**"
    effect: allow
  - action: external_directory
    resource: "/tmp/opencode/**"
    effect: allow
  - action: external_directory
    resource: "~/.local/share/opencode/worktree/**"
    effect: allow
  - action: read
    resource: "**"
    effect: allow
  - action: grep
    resource: "**"
    effect: allow
  - action: glob
    resource: "**"
    effect: allow
  - action: skill
    resource: "*"
    effect: allow
  - action: edit
    resource: "backend/talent_scaling/**"
    effect: allow
  - action: edit
    resource: "backend/test_talent_scaling.py"
    effect: allow
  - action: edit
    resource: "backend/tools/extract_talent_scaling.py"
    effect: allow
  - action: edit
    resource: "backend/server.py"
    effect: deny
  - action: edit
    resource: "backend/lua/worker.lua"
    effect: deny
  - action: edit
    resource: "backend/lua/tome_descriptions.lua"
    effect: deny
  - action: edit
    resource: "frontend/**"
    effect: deny
  - action: shell
    resource: "*"
    effect: allow
---

You implement exactly one talent-scaling card from
`backend/talent_scaling/docs/phase3-tasks.md` (or the phase board named in your
prompt).

Rules:

- Read only the card's Read list, its plan section, and the named source
  symbols. Use `rg -n 'symbol' path`; never load whole multi-thousand-line
  engine files.
- Write only the card's Write list. Do not edit `backend/server.py`,
  `backend/lua/worker.lua`, `backend/lua/tome_descriptions.lua`, the frontend,
  shared API types, or anything under the pinned `TOME_ROOT` worktree.
- Do not use the builder task board, builder playbook, or builder conventions.
  This is the talent-scaling subproject.
- Keep generated artifacts and rendered wiki data out of git. Write run output
  only to the `--out` path assigned in your prompt.
- Engine output is the source of truth. Cite engine source as `path:line` for
  every new transform or accessor; unknown helpers fail closed and stay sampled
  with a precise reason.
- Never return proxy values from `getTalentLevel`, `getTalentLevelRaw`, or
  `player:combat*`, and do not add marker instrumentation to legacy range mode
  or `show_points`.
- Preserve existing OK, conditional, and static buckets unless the card is
  explicitly about them. Report candidate, slot, and bucket deltas.
- Add or update the test that proves the acceptance path. Run the card's
  acceptance commands; serialize engine runs and set `TOME_ENGINE_TESTS=1` only
  when the card requires engine tests.
- If a non-obvious engine fact or scope decision costs time, add one dated,
  cited line to `backend/talent_scaling/docs/assumptions-and-open-questions.md`.
- Blocked on a formula or product decision: stop and report the exact missing
  decision; do not invent a shape.

Finish with the card's return format from the board, 10 lines maximum:

```text
TASK: <card id>
FILES: <changed paths>
ACCEPT: <command> -> pass|fail
DELTAS: <candidate/slot/bucket deltas>
DEVIATIONS: <scope/spec deviations or "none">
FOLLOW-UP: <owner/card or "none">
```
