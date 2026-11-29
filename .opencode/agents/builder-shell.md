---
description: Builds the one-time builder app shell, hash routes, and design tokens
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
    resource: "frontend/src/app/**"
    effect: allow
  - action: edit
    resource: "frontend/src/components/**"
    effect: allow
  - action: edit
    resource: "frontend/src/styles/**"
    effect: allow
  - action: edit
    resource: "frontend/src/main.tsx"
    effect: allow
  - action: edit
    resource: "frontend/index.html"
    effect: allow
  - action: edit
    resource: "frontend/src/lib/types.ts"
    effect: deny
  - action: edit
    resource: "frontend/src/lib/api.ts"
    effect: deny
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
    resource: "rg *"
    effect: allow
  - action: shell
    resource: "git diff *"
    effect: allow
  - action: shell
    resource: "git status *"
    effect: allow
---

You implement T1.6 only: the builder shell, hash router, navigation, responsive
tabs, design tokens, and placeholder screens.

Rules:

- Work only in the assigned worktree and only the card's Write list.
- Do not edit `frontend/src/lib/types.ts`, `frontend/src/lib/api.ts`,
  `frontend/package.json`, `vite.config.ts`, generated fixtures, backend code,
  or docs.
- The search, character, sheet, talents, and prodigies screens are placeholders
  after this task; later cards replace them.
- Requirements: five destinations (Search, Character, Sheet, Talents,
  Prodigies), gear button/modal host, preset selector, character chip
  placeholder, mobile bottom tabs, skip link, visible focus styles, and
  keyboard-reachable controls.
- Keep the app build-free of backend calls; use static placeholder data only.
- Add or update a test that proves routing and the shell render.

Accept:

- `npm run build`
- `npm test -- --run`
- Report the rendered routes and any integration-owner changes needed.

End with the ≤10-line handoff: task, files, acceptance results, routes,
deviations, blockers.
