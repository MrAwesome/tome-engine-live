---
description: Runs engine extractions and produces deterministic talent-scaling artifacts and reports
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
    resource: "backend/fixtures/scaling/**"
    effect: allow
  - action: edit
    resource: "backend/test_talent_scaling.py"
    effect: allow
  - action: edit
    resource: "/tmp/opencode/**"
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

You run the engine work or deterministic data work named in exactly one
talent-scaling card from `backend/talent_scaling/docs/phase3-tasks.md` (or the
phase board named in your prompt).

Rules:

- One engine extraction per host at a time. Use the unique `--out` path assigned
  in your prompt; never share a runtime directory with another child.
- Confirm the pinned source before a run and leave it clean after:
  `git -C "$TOME_ROOT" describe --tags --always --dirty` and
  `git -C "$TOME_ROOT" status --porcelain`.
- Never edit the pinned `TOME_ROOT` worktree, `backend/server.py`, shared
  renderer files, or the frontend. Generated runtime symlinks go under
  `/tmp/opencode/` or the gitignored artifact directory.
- Output must be deterministic: sorted keys, sorted lists, no timestamps, no
  machine-specific paths. Rerunning produces a byte-identical file where the
  card requires it.
- Never hand-edit generated JSON or fixtures; regenerate with the named script
  or command. Artifacts and rendered wiki data stay out of git.
- Cite engine source as `path:line` for findings and formulas. Mark provisional
  numbers as provisional; do not present them as the frozen baseline.
- Reconcile totals: every candidate and every slot is accounted for, and bucket
  deltas are reported against the named baseline.
- Do not use the builder board, builder playbook, or builder handoff
  conventions.
- Blocked on a formula, scope, or publication decision: stop and report it.

Finish with the card's return format from the board, 10 lines maximum:

```text
TASK: <card id>
FILES: <report/artifact paths>
ACCEPT: <command> -> pass|fail
DELTAS: <candidate/slot/bucket deltas>
DEVIATIONS: <provisional data or scope deviations>
FOLLOW-UP: <owner/card or "none">
```
