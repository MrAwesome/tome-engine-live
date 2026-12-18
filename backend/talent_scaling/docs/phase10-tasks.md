# Phase 10 task board: remaining mapped cohort v6

Status: complete and closed 2026-12-18. Final report:
[`phase10-report.md`](phase10-report.md). Phase 9 is closed at `9e79705`
([`phase9-report.md`](phase9-report.md)). Base: `talent-scaling-extraction`
branch tip containing this board (on top of `9e79705`). Commit these phase-10
docs on the branch tip before creating card worktrees; use the current branch
tip for every worktree.

Playbook: [`orchestrator.md`](orchestrator.md). Plan:
[`phase10-plan.md`](phase10-plan.md). Triage:
[`phase10-triage.md`](phase10-triage.md). Cohort manifest:
[`../fixtures/cohort-v6.json`](../fixtures/cohort-v6.json).

This board is the talent-scaling subproject. Do not use the builder board or
dispatch `builder-*` children. Do not edit wiki pages, do not push, do not
commit generated artifacts, do not run the engine. Every card edits
`backend/test_talent_scaling.py`, so all cards are serial in the order below.

## Baseline and artifacts

Combined frozen extraction:
`backend/talent_scaling/.artifacts/ts5-f6/combined-full` (1,488 talents /
3,763 slots; phase-9 final 3272 ok / 70 no_annotation / 19 needs_manual / 5
unsupported / 323 literal / 74 variable); overlay
`.artifacts/ts5-f6/overlay`; exports in `.artifacts/ts5-f6/combined-export`;
base artifacts beside them (phase-9 final 2,675 slots = 2335 ok / 31
no_annotation / 19 needs_manual / 5 unsupported / 234 literal / 51 variable;
base pagegen 1009/1040).

Cohort v6: `0/3` (33 slots: 11 resolved `ok` + 22 blockers):
`T_GLYPHS` 8, `T_THROWING_KNIVES` 7, `T_DESTROYER` 7. All 51 unmapped failing
talents remain outside this phase.

Cohort-v6 blockers: 10 `assumed_static`, 6 `expression_unverified`, 1
`ambiguous_composition`, and 5 unsupported rows (`getTalentRange` 1,
`getTalentMastery` 1, `rescaleDamage` 2, `rescaleCombatStats` 1). Work
classes: 6 static literals, 6 exact plain literals, 2 `ctspd` carriers, and 8
variable-text rows.

No engine rerun is needed. Every projection below is
`export.build_export(rows_from_combined_full, ids, source_root=ts5-f6/overlay)`
followed by pagegen over `fixtures/cohort-v6.json` and over all 1,488 talents.
The exact snippet is in `phase10-plan.md` under "Measurement path" (full
`build_export` takes roughly 5–6 minutes on this host).

## Decisions and rules

- **D1 — Glyphs conditional damage.** `T_GLYPHS:3,5,8,9` use descriptive
  variable text + preserved note; baseline `0` without `T_GLYPHS_OF_FURY`,
  else `combatTalentSpellDamage(t_fury,1,100)`
  with `damDesc` type and `/2` for twilight
  (`game/modules/tome/data/talents/celestial/glyphs.lua:51-58,339,351-357,369`).
  No new template.
- **D2 — Glyphs knockback.** `T_GLYPHS:10` is exact literal `1` from
  `getTwilightKnockback` (`glyphs.lua:62,343,353,357`), not the mis-correlated
  `getTalentRange` observation/`div10`; exact-id/observation guard only.
- **D3 — Throwing Knives runtime stats.** `:8/:9/:10/:13` use variable text +
  notes for `combatDamage(knives)`, `combatDamage(knives)*1.4`,
  `combatAttack(knives)`, and `combatCrit(knives)` with exact dependency
  formulas; `:0/:2` are constants `70/50` with a Lethality label note; `:5` is
  constant `2`. Extend exact-id/correlated-call guards for
  `rescaleCombatStats` primitive and `getTalentMastery` observation; foreign
  calls fail closed.
- **D4 — Destroyer carrier/literals.** `:1` uses `5 + ceil({{ctspd|6|30}})`;
  `:2` uses `min(100, ceil((5 + ceil({{ctspd|6|30}})) / 40 * 100))`; `:3/:5/:6/:7/:9`
  use exact literals with `dest = min(5, max(1, Raw Talent Level))` and exact
  ceiling/float spelling (`wrath.lua:177-178,185-205`;
  `game/engines/default/engine/utils.lua:2418-2422`). No new template.
- **D5 — Exact-only and fail-closed.** Every new entry is exact-id and
  reason-guarded; foreign reasons, existing `ok`/reviewed rows, and foreign
  call shapes fail closed. Notes stay in `notes`/`existing_notes`, never
  `desc=`. No prose diffing, no guessed transforms, no new wiki template, no
  artifact exclusions, no publication, no engine run.

## Card P10-1 — static and exact literals (7 slots) — **done**

Depends: phase-10 docs committed.

Target: add `T_GLYPHS:0` (`10`), `T_GLYPHS:2` (`4`), `T_GLYPHS:7` (`2`),
`T_GLYPHS:10` (`1`), `T_THROWING_KNIVES:0` (`70`), `T_THROWING_KNIVES:2`
(`50`), and `T_THROWING_KNIVES:5` (`2`) to the static/reviewed literal maps.
Read: triage rows for P10-1; `wiki.py` `SOURCE_PROVEN_STATIC`,
`SOURCE_REVIEWED_EXACT_LITERALS`, correlated guard branches; `export.py`
placeholder behavior; `pagegen.py`; tests.

Do: emit exact literal text/source citations with exact-id/reason guards.
For `T_GLYPHS:10`, add only the exact-id correlated `getTalentRange`
observation guard needed to reach literal `1` and fail closed for foreign
calls. For `T_THROWING_KNIVES:0/:2`, preserve exact `70`/`50` and add notes
that `T_LETHALITY` changes the second stat label from `Str` to `Cun` without
changing the numeric weight; verify nested stat-line placeholders and
description/pagegen behavior. Add per-row tests, fail-closed foreign
reason/existing-`ok`/foreign-call tests, nested-placeholder checks, and
unchanged-row checks.

Write only: `backend/talent_scaling/wiki.py`,
`backend/test_talent_scaling.py`, and optionally append the P10-1 outcome to
`backend/talent_scaling/docs/phase10-triage.md`.

Acceptance: tests pass; combined buckets `literal 323→330`,
`no_annotation 70→64`, `unsupported 5→4`, `ok 3272`, `needs_manual 19`, and
`variable 74` unchanged (total 3763); cohort pagegen `0/3` (pages remain
blocked on variables/carriers); all-talent pagegen `1434/1488`; no tracked
artifacts. Commit once: `feat(talent-scaling): emit cohort v6 static literals`.

## Card P10-2 — Glyphs conditional damage variables (4 slots) — **done**

Depends: P10-1.

Target: add `T_GLYPHS:3`, `T_GLYPHS:5`, `T_GLYPHS:8`, and `T_GLYPHS:9` as
reviewed variable-text rows (D1). Read: triage rows for P10-2;
`wiki.py` `SOURCE_REVIEWED_VARIABLE` and note handling; `pagegen.py`; tests.

Do: choose descriptive plain text that reads in the exact Glyphs sentences
(`dealing ... light damage` / `darkness damage`, full and half amounts); notes
must stay outside `desc=` and carry the exact zero/Fury branch,
`T_GLYPHS_OF_FURY.getTriggerDam`, `combatTalentSpellDamage(t_fury,1,100)`,
`damDesc` light/darkness and `/2` twilight halves with source citations.
Exact-id/`assumed_static` guards; foreign reasons, existing rows, template
markup, and placeholder tokens fail closed. Add per-row tests, sentence
readability checks, note/guard/fail-closed/unchanged tests.

Write only: `backend/talent_scaling/wiki.py`,
`backend/test_talent_scaling.py`, and optionally append the P10-2 outcome to
`backend/talent_scaling/docs/phase10-triage.md`.

Acceptance: tests pass; combined buckets `variable 74→78`,
`no_annotation 64→60`, `literal 330`, `unsupported 4`, `ok 3272`, and
`needs_manual 19` unchanged (total 3763); cohort pagegen `1/3`; all-talent
pagegen `1435/1488`; no tracked artifacts. Commit once:
`feat(talent-scaling): emit cohort v6 glyph variables`.

## Card P10-3 — Throwing Knives runtime variables (4 slots) — **done**

Depends: P10-2.

Target: add `T_THROWING_KNIVES:8`, `:9`, `:10`, and `:13` as reviewed
variable-text rows (D3). Read: triage rows for P10-3; `wiki.py`
`SOURCE_REVIEWED_VARIABLE` and correlated guard branches; `pagegen.py`;
`Combat.lua` cited helpers; tests.

Do: choose descriptive plain text that reads in the exact sentences (`Net
Damage: ... - ...`, `Accuracy: ... (knife)`, `Crit Chance: ...%`); notes carry
the exact dependency formulas for `combatDamage(knives)` and `*1.4`,
`combatAttack(knives)`, and `combatCrit(knives)` with source citations. Add
narrow exact-id/correlated-call guard branches for `rescaleCombatStats`
primitive and `getTalentMastery` observation so those exact reviewed variable
rows apply; foreign ids/calls and foreign reasons fail closed. Ensure `:0/:2`
notes from P10-1 remain. Add per-row sentence/note/guard/fail-closed/unchanged
tests, including correlated-call shape rejection.

Write only: `backend/talent_scaling/wiki.py`,
`backend/test_talent_scaling.py`, and optionally append the P10-3 outcome to
`backend/talent_scaling/docs/phase10-triage.md`.

Acceptance: tests pass; combined buckets `variable 78→82`,
`unsupported 4→0`, `literal 330`, `no_annotation 60`, `ok 3272`, and
`needs_manual 19` unchanged (total 3763); cohort pagegen `2/3`; all-talent
pagegen `1436/1488`; no tracked artifacts. Commit once:
`feat(talent-scaling): emit cohort v6 knife variables`.

## Card P10-4 — Destroyer carriers and exact raw-level literals (7 slots) — **done**

Depends: P10-3.

Target: add `T_DESTROYER:1`, `:2` as reviewed `ctspd` carriers and `:3`, `:5`,
`:6`, `:7`, `:9` as exact plain literals (D4). Read: triage rows for P10-4;
`wiki.py` carrier and exact-literal maps, `ctspd` carriers, helper notation;
`pagegen.py`; tests.

Do: implement `:1 = 5 + ceil({{ctspd|6|30}})`, `:2 = min(100, ceil((5 +
ceil({{ctspd|6|30}})) / 40 * 100))` with template `ctspd`, args `6,30`,
exact-id/reason guards; implement `:3 = ceil(dest / 3)`,
`:5 = 3 + ceil(dest / 2)`, `:6 = ceil(dest / 4)`,
`:7 = ceil(dest / 2)`, `:9 = dest * 0.4` with
`dest = min(5, max(1, Raw Talent Level))` and source citations. Preserve
existing `T_DESTROYER` rows; no new template. Add per-row tests, exact
fragment/helper tests, fail-closed foreign-reason/existing-`ok` tests, and
unchanged-row checks.

Write only: `backend/talent_scaling/wiki.py`,
`backend/test_talent_scaling.py`, and optionally append the P10-4 outcome to
`backend/talent_scaling/docs/phase10-triage.md`.

Acceptance: tests pass; combined buckets `ok 3272→3274`,
`literal 330→335`, `no_annotation 60→53`, `variable 82`, `unsupported 0`, and
`needs_manual 19` unchanged (total 3763); cohort pagegen `3/3`; all-talent
pagegen `1437/1488`; no tracked artifacts. Commit once:
`feat(talent-scaling): emit cohort v6 destroyer rows`.

## Card P10-5 — QA, projections, and closeout — **done**

Depends: P10-4.

Target: run final unit suite, combined projection/pagegen, and base
projection/pagegen; write `phase10-report.md`; update phase-10 statuses and
outcomes, assumptions doc, README, and orchestrator pointer. Read: P10-5 card,
phase10 plan/triage, phase9 report/report conventions, assumptions, README,
orchestrator, cohort manifest, frozen ts5-f6 artifacts.

Do: measure final combined (`3763` slots = `3274 ok / 53 no_annotation / 19
needs_manual / 0 unsupported / 335 literal / 82 variable`; cohort `3/3`; all
pagegen `1437/1488`) and base (`2675` slots = `2335 ok / 21 no_annotation / 19
needs_manual / 0 unsupported / 241 literal / 59 variable`; pagegen
`1011/1040`), record exact commands/hashes/clean checks, document D1–D4
actually taken and remaining 51 unmapped failing talents; update docs only
within the write list. Do not edit code/tests/fixtures/wiki pages/artifacts;
do not run engine or push.

Write only: `backend/talent_scaling/docs/phase10-report.md` (new),
`backend/talent_scaling/docs/phase10-triage.md`,
`backend/talent_scaling/docs/phase10-plan.md`,
`backend/talent_scaling/docs/phase10-tasks.md`,
`backend/talent_scaling/docs/assumptions-and-open-questions.md`,
`backend/talent_scaling/docs/README.md`,
`backend/talent_scaling/docs/orchestrator.md`.

Acceptance: tests pass; combined/base projections match expected counts and
hash checks; docs changes stay within this write list; pinned `tome-1.7.6`
tree clean at `624a67329f`; no tracked artifacts; worktree clean. Commit once:
`docs(talent-scaling): close phase 10 cohort v6`.

## Card outcomes

| Card / fix | Commit | Subject | Outcome |
| --- | --- | --- | --- |
| P10-1 static and exact literals | `46b5940` | feat(talent-scaling): emit cohort v6 static literals | literal 323→330; no_annotation 70→64; unsupported 5→4; cohort 0/3; all pagegen 1434/1488 |
| P10-1 guard fix | `dac7432` | fix(talent-scaling): tighten cohort v6 observation guards | explicit observation `call_fn` guards; foreign calls fail closed; buckets unchanged |
| P10-1 triage doc fix | `f5fba98` | docs(talent-scaling): fix cohort v6 triage test count | docs-only test-count correction |
| P10-2 Glyphs variables | `bb972fe` | feat(talent-scaling): emit cohort v6 glyph variables | variable 74→78; no_annotation 64→60; cohort 1/3; all pagegen 1435/1488 |
| P10-3 Throwing Knives variables | `b01ec1a` | feat(talent-scaling): emit cohort v6 knife variables | variable 78→82; unsupported 4→0; cohort 2/3; all pagegen 1436/1488 |
| P10-4 Destroyer rows | `3b4f2ec` | feat(talent-scaling): emit cohort v6 destroyer rows | ok 3272→3274; literal 330→335; no_annotation 60→53; cohort 3/3; all pagegen 1437/1488 |
| P10-5 QA and closeout | this docs commit | docs(talent-scaling): close phase 10 cohort v6 | final reconciliation, report, assumptions/README/orchestrator updates |

All cards merged on `talent-scaling-extraction`; unit suite 714 tests OK
(3 skipped) at closeout.

## Handoff format

Return at most 10 lines: TASK, COMMIT, BUCKETS, COHORT, TESTS,
SOURCES-DECISIONS, FOLLOW-UP.
