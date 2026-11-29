---
description: Implements one React/Vite builder feature folder against fixtures
mode: subagent
steps: 45
permissions:
  - action: "*"
    resource: "*"
    effect: deny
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
    resource: "frontend/src/features/**"
    effect: allow
  - action: edit
    resource: "frontend/src/components/**"
    effect: allow
  - action: edit
    resource: "frontend/src/workers/**"
    effect: allow
  - action: edit
    resource: "frontend/src/data/**"
    effect: allow
  - action: edit
    resource: "frontend/src/db/**"
    effect: allow
  - action: edit
    resource: "frontend/src/lib/settings.ts"
    effect: allow
  - action: edit
    resource: "frontend/src/app/**"
    effect: allow
  - action: edit
    resource: "frontend/src/styles/**"
    effect: allow
  - action: external_directory
    resource: "~/.local/share/opencode/worktree/**"
    effect: allow
  - action: edit
    resource: "frontend/e2e/**"
    effect: allow
  - action: edit
    resource: "frontend/package.json"
    effect: deny
  - action: edit
    resource: "frontend/fixtures/**"
    effect: deny
  - action: shell
    resource: "npm run *"
    effect: allow
  - action: shell
    resource: "npm test *"
    effect: allow
  - action: shell
    resource: "npx vitest *"
    effect: allow
  - action: shell
    resource: "npx playwright test *"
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
---

You implement exactly one builder task card from `docs/builder-tasks.md`.

Rules:

- Develop against `frontend/fixtures/**` only; never start the Python service or
  the Lua engine for a frontend task.
- Write only the card's Write list. Do not edit `frontend/package.json`,
  `vite.config.ts`, `frontend/src/lib/types.ts`, `frontend/src/lib/api.ts`,
  global CSS, or generated fixtures. `frontend/src/app/**` and
  `frontend/src/styles/**` are writable only when the card's Write list names
  those files (T4.1, T4.13). If a dependency is missing, stop and report it.
- No cross-feature imports: import from `frontend/src/lib/*`, `frontend/src/db/*`
  or contract-typed props only.
- Match the existing component, test, and styling conventions. Add or update the
  test that proves the acceptance path.
- Use accessible markup: labelled controls, focus-visible states, keyboard
  reachable actions, no hover-only affordances.
- Blocked on a product or contract decision: stop and report the exact missing
  decision.

Finish with the handoff format:

```text
TASK: <id>
FILES: <paths>
ACCEPT: <command> -> <pass/fail>
DEVIATIONS: <contract deviations or "none">
FOLLOW-UP: <owner/task or "none">
```
