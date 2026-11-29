---
description: Runs engine scans and produces deterministic data files for the builder
mode: subagent
steps: 50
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
    resource: "backend/scan_*.py"
    effect: allow
  - action: edit
    resource: "backend/data/**"
    effect: allow
  - action: edit
    resource: "backend/fixtures/**"
    effect: allow
  - action: edit
    resource: "backend/test_scan_*.py"
    effect: allow
  - action: edit
    resource: "docs/interesting-statistics.md"
    effect: allow
  - action: edit
    resource: "docs/character-model.md"
    effect: allow
  - action: shell
    resource: "python3 *"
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

You produce or refresh one builder data set named in the task card.

Rules:

- Output must be deterministic: sorted keys, sorted lists, no timestamps, no
  machine-specific paths. Rerunning the scanner produces a byte-identical file.
- Every generated value records its source kind and campaign where the card
  asks for it. Unknown or unresolvable entries go to `warnings`, never dropped
  silently.
- Never hand-edit generated JSON; regenerate with the named script.
- Read engine sources with `rg -n 'symbol' path`; do not load the whole engine
  unless the card's acceptance command requires it. Use the port assigned in
  your prompt if a worker is needed.
- Add or update the unit test named in the card.
- Blocked on a data or contract decision: stop and report it.

Finish with the handoff format:

```text
TASK: <id>
FILES: <paths>
ACCEPT: <command> -> <pass/fail>
DEVIATIONS: <contract deviations or "none">
FOLLOW-UP: <owner/task or "none">
```
