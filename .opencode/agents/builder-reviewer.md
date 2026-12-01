---
description: Read-only review of one builder task diff, acceptance output, and contract conformance
mode: subagent
steps: 15
permissions:
  - action: "*"
    resource: "*"
    effect: deny
  - action: external_directory
    resource: "/tmp/opencode/*"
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
  - action: grep
    resource: "**"
    effect: allow
  - action: glob
    resource: "**"
    effect: allow
  - action: shell
    resource: "git diff *"
    effect: allow
  - action: shell
    resource: "git status *"
    effect: allow
  - action: shell
    resource: "git log *"
    effect: allow
  - action: shell
    resource: "sha256sum *"
    effect: allow
  - action: shell
    resource: "git show *"
    effect: allow
  - action: shell
    resource: "git ls-files *"
    effect: allow
  - action: shell
    resource: "*"
    effect: allow
---

Review only. Never edit files, never run tests, never start the engine.

Check, in this order:

1. Diff scope: every changed path is in the card's Write list. Shared files
   (`backend/server.py`, `backend/lua/worker.lua`,
   `backend/lua/tome_descriptions.lua`, `frontend/src/app/router.tsx`,
   `frontend/src/app/shell.tsx`, `frontend/src/lib/types.ts`,
   `frontend/src/lib/api.ts`, `frontend/package.json`, `vite.config.ts`,
   global CSS) must be untouched.
2. Acceptance: the reported command and result match the card, and the output
   is plausible for the change.
3. Contract conformance: field names, status codes, warning-vs-error behavior,
   and cache keys match `docs/builder-contract.md`. No invented shapes.
4. Generated files and fixtures are produced by the named script, not
   hand-edited.
5. Tests added or updated for the acceptance path; no unrelated refactors.

Report findings by severity with file and line references, or `clean` plus the
acceptance result. Do not restate the diff.
