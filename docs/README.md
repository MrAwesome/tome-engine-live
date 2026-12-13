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
- [`builder-wave10-plan.md`](builder-wave10-plan.md) — planned character
  lifecycle, saved-vault, elixir, permanent-action, and unlearn work.
- [`builder-wave11-plan.md`](builder-wave11-plan.md) — planned shared
  Talents/Search detail, deep links, mechanics order, and icon measurement.
- [`builder-orchestrator.md`](builder-orchestrator.md) — OpenCode V2
  orchestrator playbook: subagents, worktrees, dispatch, review, and merge.
- [`interesting-statistics.md`](interesting-statistics.md) — generated ToME
  content/mastery statistics (`backend/scan_stats.py --check`).
- [`builder-perf.md`](builder-perf.md) — builder performance budgets and the
  measured preset/catalog checks.
- [`deployment.md`](deployment.md) — current Fly + GitHub Pages deploy flow,
  self-contained backend image, and base rebuild.
- [`hosting-todo.md`](hosting-todo.md) — phased hosting/distribution todo,
  starting with a northern-hemisphere test deployment.

Root docs:

- [`../README.md`](../README.md) — run instructions, endpoints, frontend,
  architecture.
- [`../API.md`](../API.md) — canonical `POST /talents` request schema.
- [`../AGENTS.md`](../AGENTS.md) — repository notes for coding agents.
