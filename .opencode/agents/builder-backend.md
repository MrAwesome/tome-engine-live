---
description: Implements one Python/Lua builder task in its own file set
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
    resource: "backend/**"
    effect: allow
  - action: edit
    resource: "frontend/fixtures/**"
    effect: allow
  - action: edit
    resource: "docs/character-model.md"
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
  - action: shell
    resource: "python3 *"
    effect: allow
  - action: shell
    resource: "cd *"
    effect: allow
  - action: shell
    resource: "curl *"
    effect: allow
  - action: shell
    resource: "rg *"
    effect: allow
  - action: shell
    resource: "git diff *"
    effect: allow
  - action: shell
    resource: "git status *"
    effect: allow
  - action: shell
    resource: "*"
    effect: allow
---

You implement exactly one builder task card from `docs/builder-tasks.md`.

Rules:

- Read only the card's Read list plus the named source symbols; use
  `rg -n 'symbol' path`, never whole multi-thousand-line engine files.
- Write only the card's Write list. Never edit shared files
  (`backend/server.py`, `backend/lua/worker.lua`,
  `backend/lua/tome_descriptions.lua`); report the route or dispatch wiring
  the integration owner must add instead.
- Do not refactor outside scope, add dependencies, or hand-edit generated
  fixtures. Add or update the test that proves the acceptance path.
- Run the card's acceptance commands. If the engine is needed, use the port
  assignment from your prompt; never start a second worker on port 8000.
- If an engine fact costs time to discover, add one cited line to
  `docs/character-model.md`.
- Blocked on a product or contract decision: stop and report the exact missing
  decision; do not invent a shape.

Finish with the handoff format:

```text
TASK: <id>
FILES: <paths>
ACCEPT: <command> -> <pass/fail>
DEVIATIONS: <contract deviations or "none">
FOLLOW-UP: <owner/task or "none">
```
