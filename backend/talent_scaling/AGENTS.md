# Talent scaling extraction subproject

This directory is a separate project from the `tome-engine-live` runtime service
and the character builder. Its purpose is to generate private, engine-validated
scaling annotations for the official ToME wiki. Artifacts stay private; only
curated wiki edits are published.

## Unreleased 2.0 addon policy

One ToME 2.0 official addon is not released yet. Never put its name, aliases,
or any of its content, identifiers, descriptions, assets, or generated data
into this repository, tests, docs, or commit history. Keep 2.0.0 extraction
outputs in a temporary `--out` path; do not create or commit 2.0.0 artifacts or
overwrite the checked-in 1.7.6 generated data. Root `AGENTS.md` documents the
pre-commit guard (`git config core.hooksPath .githooks`).

## Boundaries

- Do not modify `backend/server.py`, `backend/lua/worker.lua`,
  `backend/lua/tome_descriptions.lua`, the frontend, or shared API types.
- Do not apply the builder task-board or builder-orchestrator rules here. Use
  the talent-scaling playbook and phase board instead
  ([`docs/orchestrator.md`](docs/orchestrator.md),
  [`docs/phase3-tasks.md`](docs/phase3-tasks.md)).
- Do not fork `t-engine4`. The source tree is a read-only dependency.
- Do not commit generated artifacts or rendered wiki data. Keep them under
  `backend/talent_scaling/.artifacts/` or an explicit `--out` path.
- Runtime-helper changes such as extracting `backend/runtime.py` are
  integration-owner changes, not part of this subproject's normal edits.

## Reference source

Default source root is selected by `TOME_ROOT` (fallback `~/t-engine4`):

```text
TOME_ROOT=/home/glenn/code/te4-sdlgpu
```

The legacy baseline worktree is detached at tag `tome-1.7.6` (commit
`624a67329f`); confirm whichever tree is selected before relying on it:

```sh
git -C "$TOME_ROOT" describe --tags --always --dirty
git -C "$TOME_ROOT" rev-parse HEAD
```

The source tree is read-only. The extractor may read it and generate runtime
symlinks, but must not edit tracked source.

### Wiki page cache

Current wiki text for talent pages is cached locally; use it instead of fetching
`te4.org`:

```text
/home/glenn/code/tome-wiki-updates/talents/<Page_name>_(talent)/page
```

Page directories are named after the wiki page (for example
`Flame_(talent)`, `Abduction_(talent)`) and also contain `metadata.json` and a
versioned `tometips-*` file. 1,602 talent pages are present. Treat the cache as
read-only; page-parity work reads `page`, not the network.

`game/addons/` is gitignored in `t-engine4`. The 1.7.6 worktree initially has
only `game/addons/.keep`. Official DLCs must be added deliberately, after a
version check, and recorded in the manifest. Use `rg --no-ignore` when
searching addon sources, or matches are silently missed.

## Documentation

Read these before changing the design or implementation:

- [`docs/proposal.md`](docs/proposal.md) — architecture, phases, schema,
  validation, risks.
- [`docs/render-scope.md`](docs/render-scope.md) — first-pass inclusion and
  exclusion policy, coverage tracking, and `T_ATTACK` handling.
- [`docs/assumptions-and-open-questions.md`](docs/assumptions-and-open-questions.md)
  — current assumptions, caveats, open questions, and decision log.
- [`docs/orchestrator.md`](docs/orchestrator.md) — playbook for the
  talent-scaling orchestrator: roster, dispatch, engine-run discipline, review,
  merge, and phase closeout.
- [`docs/phase3-tasks.md`](docs/phase3-tasks.md) — phase-3 task board: cards,
  write sets, dependencies, acceptance commands, and handoff format.
- [`docs/phase4-tasks.md`](docs/phase4-tasks.md) — phase-4 task board: the
  current board, starting with arithmetic post-transforms.
- [`docs/phase3-plan.md`](docs/phase3-plan.md) — phase-3 orchestration plan:
  DLC support, full-index gap triage, and publication readiness.
- [`docs/wiki-templates.md`](docs/wiki-templates.md) — the fourteen wiki
  scaling templates, parameter order, house style, and the call-plus-transform
  mapping.
- Wiki page text is cached read-only at
  `/home/glenn/code/tome-wiki-updates/talents/<Page_name>_(talent)/page`;
  page-parity audits read that cache, not the live site.

Keep the assumptions document current. When a non-obvious engine fact or scope
decision costs time to discover, add a dated, cited line there. Do not leave it
only in chat, a commit message, or a code comment.

## Target layout

```text
backend/talent_scaling/
  AGENTS.md
  docs/
    proposal.md
    render-scope.md
    assumptions-and-open-questions.md
  cli.py
  probe.py
  contexts.py
  schema.py
  record.py
  correlate.py
  validate.py
  report.py
  lua/
    probe.lua
    trace.lua
    format_record.lua
    tests/trace_spec.lua
backend/tools/extract_talent_scaling.py
backend/test_talent_scaling.py
backend/fixtures/scaling/
```

Create modules only when their phase starts. Phase 0 can be a small probe and
CLI.

## First pass

The first pass does not need to render every talent. It must, however, record
every candidate talent and say whether it was rendered, excluded, failed, or is
unsupported. `T_ATTACK` is explicitly excluded in the first pass; it can be
added later with an explicit override. See `docs/render-scope.md`.

Minimum first-pass output:

- private artifact directory
- `coverage.jsonl` with one row per candidate
- `excluded.jsonl` or equivalent reason rows
- manifest counts that reconcile

Do not silently drop a talent because it is hidden, awkward, or failed to
render.

## Commands

Once the CLI exists:

```sh
export TOME_ROOT=/home/glenn/code/t-engine4-worktrees/tome-1.7.6

python3 backend/tools/extract_talent_scaling.py extract \
  --tome-root "$TOME_ROOT" \
  --out backend/talent_scaling/.artifacts/1.7.6

python3 -m unittest discover -s backend -p 'test_*.py'

# Local-only 2.0.0 compatibility run (temporary outputs; nothing committed)
python3 scripts/check-local-2.0.py --skip-tests --full-scaling
```

Engine-dependent tests are gated with `TOME_ENGINE_TESTS=1`, matching the
repository's existing practice. Lua stub tests may run without the engine.

## Rules of thumb

- Engine output is the source of truth. Static analysis and LLM output are
  supporting evidence only.
- Never return proxy values from `getTalentLevel`, `getTalentLevelRaw`, or
  `player:combat*`. Observation-only wrappers that return the original plain
  value are allowed.
- Do not use marker instrumentation in legacy range mode or `show_points`.
- Record assumptions when a formula holds inputs constant.
- Prefer sampled/unresolved output with a reason over a plausible wrong
  formula.
- Keep the wiki projection marked unverified until its templates are checked.
