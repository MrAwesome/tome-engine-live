# Documentation

- [`character-model.md`](character-model.md) — ToME engine map for character
  builders: talent levels and mastery, level-up points, birth descriptors,
  derived-stat formulas, and the renderer integration contract.
- [`parallelism.md`](parallelism.md) — planned worker-pool model and
  per-request state rules.
- [`player-characters-api.md`](player-characters-api.md) — the separate
  te4.org character listing service.
- [`builder-plan.md`](builder-plan.md) — character builder scope,
  architecture, API additions, milestones, and parallel workstreams.
- [`builder-contract.md`](builder-contract.md) — frozen builder schemas,
  fixtures, cache keys, and change process.
- [`builder-tasks.md`](builder-tasks.md) — parallel task board with context
  budgets, file ownership, and acceptance commands.
- [`builder-orchestrator.md`](builder-orchestrator.md) — OpenCode V2
  orchestrator playbook: subagents, worktrees, dispatch, review, and merge.
- [`interesting-statistics.md`](interesting-statistics.md) — generated ToME
  content/mastery statistics (`backend/scan_stats.py --check`).
- [`builder-perf.md`](builder-perf.md) — builder performance budgets and the
  measured preset/catalog checks.

Separate subproject:

- [`../backend/talent_scaling/AGENTS.md`](../backend/talent_scaling/AGENTS.md)
  — project instructions for the talent scaling extraction tool.
- [`../backend/talent_scaling/docs/proposal.md`](../backend/talent_scaling/docs/proposal.md)
  — scaling extraction design and phases.
- [`../backend/talent_scaling/docs/render-scope.md`](../backend/talent_scaling/docs/render-scope.md)
  — first-pass render scope and coverage tracking.
- [`../backend/talent_scaling/docs/assumptions-and-open-questions.md`](../backend/talent_scaling/docs/assumptions-and-open-questions.md)
  — assumptions, engine caveats, open questions, and decision log.

Root docs:

- [`../README.md`](../README.md) — run instructions, endpoints, frontend,
  architecture.
- [`../API.md`](../API.md) — canonical `POST /talents` request schema.
- [`../AGENTS.md`](../AGENTS.md) — repository notes for coding agents.
