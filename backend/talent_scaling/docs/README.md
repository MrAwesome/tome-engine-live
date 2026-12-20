# Talent scaling extraction documentation

This directory belongs to the separate talent scaling extraction project. It is
not part of the runtime service or the character builder.

- [`proposal.md`](proposal.md) — full design, schema, validation, phases, and
  risks.
- [`render-scope.md`](render-scope.md) — first-pass inclusion/exclusion policy,
  coverage file, and `T_ATTACK` handling.
- [`assumptions-and-open-questions.md`](assumptions-and-open-questions.md) —
  living assumptions, engine caveats, open questions, and decision log.
- [`phase3-plan.md`](phase3-plan.md) — phase-3 orchestration plan: DLC support,
  full-index gap triage, and publication readiness.
- [`orchestrator.md`](orchestrator.md) — talent-scaling orchestrator playbook;
  use it instead of the builder playbook.
- [`phase3-tasks.md`](phase3-tasks.md) — phase-3 task board: cards, write sets,
  dependencies, acceptance commands, and handoff format.
- [`phase3-gap-report.md`](phase3-gap-report.md) — full-index gap triage on the
  frozen base + DLC baseline: sampled shapes, families, manual causes, next
  fixes.
- [`phase3-page-parity.md`](phase3-page-parity.md) — page parity audit against
  the local wiki cache: mismatch classes and `Template:Ctl`-blocked pages.
- [`phase3-report.md`](phase3-report.md) — phase-3 closeout: merged cards,
  measured buckets, frozen artifacts, remaining gaps, next starting point.
- [`phase4-tasks.md`](phase4-tasks.md) — phase-4 task board: arithmetic
  post-transforms, manual `x` recovery, and the page-parity re-audit.
- [`phase4-page-parity.md`](phase4-page-parity.md) — post-B4 page parity audit:
  updated publishable/mismatch counts and recovery attribution.
- [`phase5-tasks.md`](phase5-tasks.md) — phase-5 task board: deterministic
  generation for the 75 mapped pages with no publishable slots, including the
  ordinal-argument prerequisite.
- [`phase5-triage.md`](phase5-triage.md) — A1 root-cause triage for all 120
  slots on those 75 pages, with source citations and batch split.
- [`phase5-formula-plan.md`](phase5-formula-plan.md) — execution plan for the
  remaining phase-5 formula/content work: source review, A4-COMP emission,
  hard-tail decisions, notes migration, and final QA.
- [`phase5-report.md`](phase5-report.md) — phase-5 closeout: final base + DLC
  extraction, 75/75 pagegen, parity audit with `trap`, artifacts/hashes, and
  remaining gaps.
- [`phase6-plan.md`](phase6-plan.md) — phase-6 plan for the easiest-first
  cohort v2: work classes, decisions, card targets, and measurement path.
- [`phase6-tasks.md`](phase6-tasks.md) — phase-6 task board for the
  talent-scaling orchestrator.
- [`phase6-triage.md`](phase6-triage.md) — cohort-v2 per-slot source triage
  and routing.
- [`phase6-report.md`](phase6-report.md) — phase-6 closeout: cohort v2 75/75,
  final buckets, decisions, artifacts/hashes, and remaining gaps.
- [`phase7-plan.md`](phase7-plan.md) — phase-7 plan for the easiest-first
  cohort v3: work classes, decisions, card targets, and measurement path.
- [`phase7-tasks.md`](phase7-tasks.md) — phase-7 task board for the
  talent-scaling orchestrator.
- [`phase7-triage.md`](phase7-triage.md) — cohort-v3 per-slot source triage
  and routing.
- [`phase7-report.md`](phase7-report.md) — phase-7 closeout: cohort v3 75/75,
  final combined/base buckets and pagegen, decisions, artifacts/hashes, and
  remaining gaps.
- [`phase8-plan.md`](phase8-plan.md) — phase-8 plan for the easiest-first
  cohort v4: work classes, decisions, card targets, and measurement path.
- [`phase8-tasks.md`](phase8-tasks.md) — phase-8 task board for the
  talent-scaling orchestrator.
- [`phase8-triage.md`](phase8-triage.md) — cohort-v4 per-slot source triage
  and routing.
- [`phase8-report.md`](phase8-report.md) — phase-8 closeout: cohort v4 75/75,
  final combined/base buckets and pagegen, decisions, artifacts/hashes, and
  remaining gaps.
- [`phase9-plan.md`](phase9-plan.md) — phase-9 plan for the easiest-first
  cohort v5: work classes, decisions, card targets, and measurement path.
- [`phase9-tasks.md`](phase9-tasks.md) — phase-9 task board for the
  talent-scaling orchestrator.
- [`phase9-triage.md`](phase9-triage.md) — cohort-v5 per-slot source triage
  and routing.
- [`phase9-report.md`](phase9-report.md) — phase-9 closeout: cohort v5 75/75,
  final combined/base buckets and pagegen, decisions, artifacts/hashes, and
  remaining gaps.
- [`phase10-plan.md`](phase10-plan.md) — phase-10 plan for the remaining
  mapped cohort v6: work classes, decisions, card targets, and measurement
  path.
- [`phase10-tasks.md`](phase10-tasks.md) — phase-10 task board for the
  talent-scaling orchestrator.
- [`phase10-triage.md`](phase10-triage.md) — cohort-v6 per-slot source triage
  and routing.
- [`phase10-report.md`](phase10-report.md) — phase-10 closeout: cohort v6 3/3,
  final combined/base buckets and pagegen, decisions, artifacts/hashes, and
  remaining gaps.
- [`phase11-plan.md`](phase11-plan.md) — phase-11 plan for generated wiki
  output repair: defect classes, decisions, card targets, and measurement
  path.
- [`phase11-tasks.md`](phase11-tasks.md) — phase-11 task board for the
  talent-scaling orchestrator.
- [`phase11-triage.md`](phase11-triage.md) — measured output-defect triage and
  per-slot routing.
- [`phase11-report.md`](phase11-report.md) — phase-11 closeout: output repair
  outcomes, scans, quick diff, final combined/base buckets and pagegen,
  decisions, artifact hashes, and remaining gaps. Phase 11 is complete and
  closed.
- [`phase12-plan.md`](phase12-plan.md) — phase-12 plan for generated-output
  follow-up polish: newline separation, loose template arithmetic
  parentheses, italic pseudo-lists, decisions, card targets, and measurement
  path.
- [`phase12-tasks.md`](phase12-tasks.md) — phase-12 task board for the
  talent-scaling orchestrator.
- [`phase12-triage.md`](phase12-triage.md) — phase-12 measured follow-up
  defect triage and per-slot/page routing.
- [`phase12-report.md`](phase12-report.md) — phase-12 closeout: output-polish
  outcomes, scans, quick diff, final combined/base buckets and pagegen,
  decisions, artifact hashes, and remaining gaps. Phase 12 is complete and
  closed.
- [`phase13-plan.md`](phase13-plan.md) — phase-13 plan for linking resolved-
  slot talent symbols (`Extension`, `Resilience`) at the pagegen boundary.
- [`phase13-tasks.md`](phase13-tasks.md) — phase-13 task board for the
  talent-scaling orchestrator.
- [`phase13-triage.md`](phase13-triage.md) — phase-13 measured symbol/slot/
  page scope, canonical wiki titles, and false-positive exclusion.
- [`phase13-report.md`](phase13-report.md) — phase-13 closeout: resolved-slot
  symbol link outcomes, scan evidence, final combined/base buckets and pagegen,
  decisions, clean checks, and remaining gaps. Phase 13 is complete and
  closed; no phase board is active.
- [`unmapped-backlog.md`](unmapped-backlog.md) — tracked deferred 51 unmapped
  failing talents / 72 blockers; no page mapping decided.

Project instructions: [`../AGENTS.md`](../AGENTS.md).
