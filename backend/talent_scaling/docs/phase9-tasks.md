# Phase 9 task board: easiest-first cohort v5

Status: complete, closed 2026-12-18. Phase 8 is closed at `ec926eb`
([`phase8-report.md`](phase8-report.md)). Base: `talent-scaling-extraction`
branch tip containing this board (on top of `ec926eb`). Commit these phase-9
docs on the branch tip before creating card worktrees; use the current branch
tip for every worktree.

Playbook: [`orchestrator.md`](orchestrator.md). Plan:
[`phase9-plan.md`](phase9-plan.md). Triage:
[`phase9-triage.md`](phase9-triage.md). Cohort manifest:
[`../fixtures/cohort-v5.json`](../fixtures/cohort-v5.json).

This board is the talent-scaling subproject. Do not use the builder board or
dispatch `builder-*` children. Do not edit wiki pages, do not push, do not
commit generated artifacts, do not run the engine. Every card edits
`backend/test_talent_scaling.py`, so all cards are serial in the order below.

## Baseline and artifacts

Combined frozen extraction:
`backend/talent_scaling/.artifacts/ts5-f6/combined-full` (1,488 talents /
3,765 slots; phase-8 final 3238 ok / 249 no_annotation / 29 needs_manual / 9
unsupported / 202 literal / 38 variable); overlay
`.artifacts/ts5-f6/overlay`; exports in `.artifacts/ts5-f6/combined-export`;
base artifacts beside them (phase-8 final 2,676 slots = 2306 ok / 168
no_annotation / 28 needs_manual / 9 unsupported / 140 literal / 25 variable;
base pagegen 951/1040).

Cohort v5: `0/75` (412 slots: 219 resolved `ok` + 193 blocking; 47
two-blocker, 16 three-blocker, 10 four-blocker, 1 five-blocker
`T_PURGING_TRAP`, and 1 six-blocker `T_WEAPON_MANIFOLD` pages). It leaves
three mapped failing pages / 22 blocking slots (`T_DESTROYER`,
`T_THROWING_KNIVES`, `T_GLYPHS`) and 51 unmapped failing talents.

Cohort-v5 blockers: 118 `assumed_static`, 49 `expression_unverified`, 4
`ambiguous_call`, 4 `needs_manual/no_source_candidate`, 6
`needs_manual/unverified_x`, 4 unsupported `getTalentMastery`, 5
`ambiguous_composition`, 1 `conditional_fragment`, and 2
`expression_source_unavailable`. Work classes: 107 static literals (including
two base+note rows), 14 exact plain literals, 34 existing-template carriers
(21 routine + 13 special), 36 variable-text rows, and 2 artifact exclusions.

No engine rerun is needed. Every projection below is
`export.build_export(rows_from_combined_full, ids, source_root=ts5-f6/overlay)`
followed by pagegen over `fixtures/cohort-v5.json` and over all 1,488 talents.
The exact snippet is in `phase9-plan.md` under "Measurement path" (full
`build_export` takes roughly 5–6 minutes on this host).

## Decisions and rules

- **D1 — nested-format artifact.** Exclude `T_MUTATED_HAND:0` with reason
  `nested_format_artifact`; inner `descCombat` `%d%% %s` stat line (`100% Mag`)
  inside outer `%s`; follow phase-8 D1.
- **D2 — conditional-fragment artifact.** Exclude `T_DEEPROCK_FORM:0` with
  reason `conditional_fragment_artifact`; baseline-absent conditional
  Mountainhewn immunity clause; follow phase-7 D4.
- **D3 — base literal plus note.** `T_NIGHTMARE:4` emits base `20` plus
  Sandman reduction note; `T_SCATTER_SHOT:3` emits base `20` plus active
  Aim/Trueshot mark-chance note; notes stay outside `desc=`, following phase-8
  D5.
- **D4 — trap template reuse.** Reuse `{{trap|...}}` for Trap Mastery and
  Purging Trap; preserve Trap Priming endpoints `12/60` note; use free-text
  `Talent Level * Cunning` and `Wil`; use approved sibling label `Talent Level
  of Trap Launcher`; no new template.
- **D5 — `max(ctmd, ctpd)` carrier.** `T_AURA_OF_SILENCE:3` reuses F2c-1
  `max({{ctmd|1|110}}, {{ctpd|1|110}})` without outer floor (`%0.2f` display).
- **D6 — variable-text state channel.** Psi/negative-energy, equipment/ammo,
  critical-power state, runtime shield power/storage, Heavy Weapon sub-talent
  damage, and Paradox Spellpower rows use descriptive plain text + exact note;
  notes stay outside `desc=`; do not extend `Paradox Spellpower` outside
  existing `cs`/`cl` x.
- **D7 — nested full-description rows.** Resolve Boulder Rock, Volcanic Rock,
  and Shivgoroth Form nested rows against nested sources; `T_BOULDER_ROCK:5`
  uses reviewed-correlated `cs` carrier `Strength * (2 * Raw Talent Level)`
  with context verification; `T_SHIVGOROTH_FORM:6` uses literal helper formula
  with nested-level verification.
- **D8 — sibling talent-level labels.** `T_WEAKNESS:4` uses plain-text Gloom
  sibling labels in `cs` x; `T_TRAP_MASTERY:6` uses `Talent Level of Trap
  Launcher`; no new wiki template.
- **Existing symbols/contracts and exact-only.** Reuse `Character Level`, `Raw
  Talent Level`, `Talent Level`, `Strength`, `Willpower`, `Cunning`,
  `Resilience`, existing `{{trap}}` and template parameter order. Every new
  entry is exact-id/reason-guarded; foreign reasons and existing `ok`/reviewed
  slots fail closed. Notes stay in `notes`/`existing_notes`, never `desc=`.
  Do not invent transforms or new wiki templates; no publication or engine
  run.

## Card P9-1 — static-proven literals I (54 slots) — **done**

Depends: phase-9 docs committed.

Target: add the first 54 source-proven constants to the static review map.
Read: triage rows for `P9-1`; `wiki.py` `SOURCE_PROVEN_STATIC`; phase-6/7/8
static precedent; tests. Slots: `T_RECKLESS_CHARGE:0`, `T_RECKLESS_CHARGE:1`, `T_SKIRMISHER_BOMBARDMENT:0`, `T_SKIRMISHER_BOMBARDMENT:1`, `T_SUPERCHARGE_GOLEM:1`, `T_ACIDFIRE:0`, `T_ACIDFIRE:1`, `T_BATHE_IN_LIGHT:0`, `T_BONE_SPEAR:1`, `T_BONE_SPEAR:2`, `T_CREEPING_DARKNESS:1`, `T_DREAD_END:0`, `T_DREAD_END:1`, `T_DREAM_CRUSHER:2`, `T_FEARFEAST:0`, `T_FEARFEAST:3`, `T_LASH_OUT:2`, `T_LASH_OUT:3`, `T_OVERRUN:3`, `T_RIMEBARK:3`, `T_RITCH_FLAMESPITTER:3`, `T_SHADOW_VEIL:0`, `T_SHADOW_VEIL:1`, `T_SPIDER:3`, `T_SUPERNOVA:1`, `T_WILLFUL_STRIKE:1`, `T_BLAST:2`, `T_DARKEST_LIGHT:0`, `T_DARKEST_LIGHT:4`, `T_DESOLATE_WASTE:0`, `T_ERUPTING_DARKNESS:1`, `T_ERUPTING_DARKNESS:2`, `T_HORRIFYING_BLOWS:1`, `T_NIGHTMARE:0`, `T_RAMPAGE:0`, `T_RAMPAGE:1`, `T_SPLATTER_SIGILS:2`, `T_SPLATTER_SIGILS:4`, `T_SUNBURST:1`, `T_SUNBURST:4`, `T_SUN_FLARE:1`, `T_SUN_FLARE:4`, `T_VITALITY:2`, `T_VITALITY:4`, `T_EXPOSE_WEAKNESS:1`, `T_EXPOSE_WEAKNESS:4`, `T_STONESHIELD:4`, `T_ELEMENTAL_HARMONY:0`, `T_ELEMENTAL_HARMONY:1`, `T_INCINERATING_BLOWS:4`, `T_INSTILL_FEAR:0`, `T_INSTILL_FEAR:3`, `T_CLINCH:0`, `T_CLINCH:1`.

Do: emit exact literal text/source citations with exact-id/reason guards;
preserve existing rows and exact display formats; add per-row tests, fail-closed
foreign-reason/existing-`ok` tests, and unchanged-row checks. No base+note or
nested special rows in this card.

Write only: `backend/talent_scaling/wiki.py`,
`backend/test_talent_scaling.py`, and optionally append the P9-1 outcome to
`backend/talent_scaling/docs/phase9-triage.md`.

Acceptance: tests pass; buckets `literal 202→256`, `no_annotation 249→198`,
`unsupported 9→6`, others unchanged (total 3765); cohort pagegen
`0/75→18/75`; all-talent pagegen `1359→1377/1488`; no tracked artifacts.
Commit once: `feat(talent-scaling): emit cohort v5 static literals`.

## Card P9-2 — static-proven literals II and base+note/nested rows (53 slots) — **done**

Depends: P9-1.

Target: add the remaining 53 static-proven constants, including D3 base+note
rows, nested full-description static rows, and the verified `-49`/`19`
truncation tokens. Read: triage rows for `P9-2`; `wiki.py`
`SOURCE_PROVEN_STATIC` and note-carrying static paths; `pagegen.py` notes
handling; D3/D7; tests. Slots: `T_SCATTER_SHOT:3`, `T_DESOLATE_WASTE:4`, `T_NIGHTMARE:4`, `T_SHIVGOROTH_FORM:3`, `T_VOLCANIC_ROCK:0`, `T_VOLCANIC_ROCK:4`, `T_SKIRMISHER_THROAT_SMASHER:1`, `T_CLINCH:4`, `T_DISEASED_TONGUE:0`, `T_DISEASED_TONGUE:1`, `T_DISEASED_TONGUE:4`, `T_HARASS_PREY:0`, `T_HARASS_PREY:1`, `T_HARASS_PREY:4`, `T_HEIGHTEN_FEAR:0`, `T_HEIGHTEN_FEAR:1`, `T_HEIGHTEN_FEAR:4`, `T_PLASMA_BOLT:2`, `T_SKIRMISHER_THE_ETERNAL_WARRIOR:2`, `T_SKIRMISHER_THE_ETERNAL_WARRIOR:3`, `T_SKIRMISHER_THE_ETERNAL_WARRIOR:4`, `T_WEAKNESS:1`, `T_WEAKNESS:3`, `T_BOULDER_ROCK:3`, `T_BOULDER_ROCK:7`, `T_CHARGED_AURA:1`, `T_CHARGED_AURA:3`, `T_CHARGED_AURA:4`, `T_POISON_STORM:0`, `T_TWILIT_ECHOES:1`, `T_TWILIT_ECHOES:2`, `T_TWILIT_ECHOES:5`, `T_STALK:0`, `T_STALK:3`, `T_STALK:9`, `T_AURA_OF_SILENCE:0`, `T_AURA_OF_SILENCE:1`, `T_AURA_OF_SILENCE:2`, `T_MUTATED_HAND:6`, `T_MUTATED_HAND:8`, `T_HEAVY_WEAPON_EXPERTISE:5`, `T_KINETIC_AURA:1`, `T_KINETIC_AURA:3`, `T_KINETIC_AURA:4`, `T_KINETIC_AURA:5`, `T_THERMAL_AURA:1`, `T_THERMAL_AURA:3`, `T_THERMAL_AURA:4`, `T_THERMAL_AURA:5`, `T_UNSEEN_FORCE:4`, `T_UNSEEN_FORCE:6`, `T_WEAPON_MANIFOLD:3`, `T_WEAPON_MANIFOLD:11`.

Do: emit exact literal text/source citations with exact-id/reason guards;
preserve notes outside `desc=` for `T_NIGHTMARE:4` and `T_SCATTER_SHOT:3`;
verify nested usage/travel/radius constants and the frozen `-49`/`19` display
tokens against source and contexts; add per-row/note/guard/unchanged tests.

Write only: `wiki.py`, `test_talent_scaling.py` (+ optional triage outcome).

Acceptance: tests pass; `literal 256→309`, `no_annotation 198→147`,
`needs_manual 29→28`, `unsupported 6→5`, other buckets unchanged (total
3765); cohort `18→31/75`; all pagegen `1377→1390/1488`; no note text enters
`desc=`; no tracked artifacts. Commit:
`feat(talent-scaling): emit cohort v5 static literals ii`.

## Card P9-3 — exact plain literals (14 slots) — **done**

Depends: P9-2.

Target: emit the 14 exact closed formulas that need no template carrier.
Read: triage rows for `P9-3`; `wiki.py` literal/review maps and guards; tests.
Slots: `T_DREAM_CRUSHER:3`, `T_LUCKDRINKER:1`, `T_LUCKDRINKER:2`, `T_OVERRUN:2`, `T_HORRIFYING_BLOWS:3`, `T_STONESHIELD:5`, `T_SHIVGOROTH_FORM:6`, `T_SOLIPSISM:3`, `T_CHARGE_LEECH:4`, `T_THERMAL_LEECH:2`, `T_DEEPROCK_FORM:1`, `T_MUTATED_HAND:7`, `T_TRAP_MASTERY:0`, `T_UNSEEN_FORCE:2`.

Do: emit exact plain literal text/source citations with exact-id/reason guards;
verify display formats/truncation; keep helper notation plain (no wiki template
markup inside literals); cover piecewise/conditional formulas exactly; add
per-row fail-closed and unchanged-row tests.

Write only: `wiki.py`, `test_talent_scaling.py` (+ optional triage outcome).

Acceptance: tests pass; `literal 309→323`, `no_annotation 147→133`, others
unchanged (total 3765); cohort `31→37/75`; all pagegen `1390→1396/1488`; no
tracked artifacts. Commit:
`feat(talent-scaling): emit cohort v5 exact literals`.

## Card P9-4 — routine existing-template carriers (21 slots) — **done**

Depends: P9-3.

Target: add the 21 routine composite fragments around existing templates.
Read: triage rows for `P9-4`; existing carrier maps in `wiki.py`; template
parameter order in `wiki-templates.md`; tests. Slots: `T_SUPERCHARGE_GOLEM:0`, `T_BATHE_IN_LIGHT:2`, `T_HAYMAKER:2`, `T_HAYMAKER:3`, `T_RIMEBARK:0`, `T_RITCH_FLAMESPITTER:0`, `T_SCATTER_SHOT:0`, `T_SPIDER:0`, `T_TRICK_SHOT:0`, `T_GRAND_ARRIVAL:3`, `T_GRAND_ARRIVAL:8`, `T_SOLIPSISM:2`, `T_POISON_STORM:4`, `T_POISON_STORM:6`, `T_AURA_OF_SILENCE:3`, `T_DEEPROCK_FORM:4`, `T_DEEPROCK_FORM:6`, `T_SPLIT:1`, `T_SPLIT:2`, `T_SPLIT:3`, `T_SPLIT:4`.

Do: emit exact carrier fragments with source citations and exact-id/reason
guards; reuse only existing shapes (`ctspd`, `ctmd/ctpd`, `cl`, `cs`, `cts`,
`ctl`, `gtl`, `Resilience`); preserve `Resilience` and log parameter spelling;
add per-row, guard, fail-closed, and unchanged-row tests.

Write only: `wiki.py`, `test_talent_scaling.py` (+ optional triage outcome).

Acceptance: tests pass; `ok 3238→3259`, `no_annotation 133→114`,
`needs_manual 28→26`, others unchanged (total 3765); cohort `37→48/75`; all
pagegen `1396→1407/1488`; no tracked artifacts. Commit:
`feat(talent-scaling): emit cohort v5 routine carriers`.

## Card P9-5 — special carriers and decisions (13 slots) — **done**

Depends: P9-4. D4–D5 and D7–D8 are fixed in the plan; verify exact routes
against source before emitting.

Target: emit the 13 special carrier rows: Creeping Darkness four-raw-level
`cs` reuse, Shadow Mages conditional `gtl`/`cl`, Weakness sibling-label `cs`,
Boulder Rock nested Throw Boulder damage, and eight Trap Mastery/Purging Trap
`{{trap}}` rows. Read: triage rows for `P9-5`; `wiki.py` trap/F2c/carrier
maps; `xexpr.py` only if a carrier needs an existing atom guard; D4–D5/D7–D8;
tests. Slots: `T_CREEPING_DARKNESS:3`, `T_SHADOW_MAGES:3`, `T_SHADOW_MAGES:4`, `T_WEAKNESS:4`, `T_BOULDER_ROCK:5`, `T_TRAP_MASTERY:3`, `T_TRAP_MASTERY:4`, `T_TRAP_MASTERY:6`, `T_PURGING_TRAP:0`, `T_PURGING_TRAP:1`, `T_PURGING_TRAP:2`, `T_PURGING_TRAP:3`, `T_PURGING_TRAP:4`.

Do: add exact-id/reason guards; preserve Trap Priming `12/60` endpoints note
and `Talent Level of Trap Launcher`/Gloom sibling labels; reuse existing
`{{trap}}` and `max(ctmd,ctpd)` templates with no new template; verify nested
Throw Boulder `Strength * (2 * Raw Talent Level)` context and conditional
Shadow Mages gates; add per-row/note/guard/fail-closed tests. Do not weaken
pagegen strictness.

Write only: `wiki.py`, `test_talent_scaling.py` (+ optional triage outcome).

Acceptance: tests pass; `ok 3259→3272`, `no_annotation 114→106`,
`needs_manual 26→21`, others unchanged (total 3765); cohort `48→54/75`; all
pagegen `1407→1413/1488`; no tracked artifacts. Commit:
`feat(talent-scaling): emit cohort v5 special carriers`.

## Card P9-6 — variable-text state rows I (18 slots) — **done**

Depends: P9-5.

Target: emit the first 18 state/equipment-dependent rows through the approved
variable channel. Read: triage rows for `P9-6`; `wiki.py`
`SOURCE_REVIEWED_VARIABLE` and variable/note tests; D6; existing
variable/note precedents. Slots: `T_STRAFE:1`, `T_STRAFE:2`, `T_THERMAL_BALANCE:0`, `T_THERMAL_BALANCE:1`, `T_CALL_OF_THE_OOZE:0`, `T_CALL_OF_THE_OOZE:1`, `T_SUPERNOVA:3`, `T_WILLFUL_STRIKE:3`, `T_BLAST:4`, `T_GESTURE_OF_PAIN:3`, `T_GESTURE_OF_PAIN:4`, `T_TRICK_SHOT:3`, `T_INCINERATING_BLOWS:1`, `T_KINETIC_LEECH:3`, `T_KINETIC_LEECH:5`, `T_SKIRMISHER_THROAT_SMASHER:2`, `T_SKIRMISHER_THROAT_SMASHER:3`, `T_PLASMA_BOLT:1`.

Do: choose short descriptive plain text that reads in the surrounding sentence;
reject `{{`/`}}`, `<x>`, `#slot`; preserve exact dependency/formula notes and
source citations outside `desc=`; use exact-id/reason guards and fail closed
on foreign reasons/existing rows; add per-row and note tests.

Write only: `wiki.py`, `test_talent_scaling.py` (+ optional triage outcome).

Acceptance: tests pass; `variable 38→56`, `no_annotation 106→90`,
`needs_manual 21→19`, others unchanged (total 3765); cohort `54→65/75`; all
pagegen `1413→1424/1488`; no note text enters `desc=`; no tracked artifacts.
Commit: `feat(talent-scaling): emit cohort v5 variable rows`.

## Card P9-7 — variable-text state rows II (18 slots) — **done**

Depends: P9-6.

Target: emit the remaining 18 variable rows, including Disruption Shield
state, Thermal/Charge Leech Psi rows, Heavy Weapon Expertise sub-talent rows,
and Weapon Manifold D6 rows. Read: triage rows for `P9-7`; variable/note paths
and tests; D6. Slots: `T_PLASMA_BOLT:3`, `T_SOLIPSISM:5`, `T_CHARGE_LEECH:0`, `T_CHARGE_LEECH:5`, `T_THERMAL_LEECH:3`, `T_THERMAL_LEECH:5`, `T_DISRUPTION_SHIELD:2`, `T_DISRUPTION_SHIELD:3`, `T_DISRUPTION_SHIELD:5`, `T_DISRUPTION_SHIELD:6`, `T_HEAVY_WEAPON_EXPERTISE:0`, `T_HEAVY_WEAPON_EXPERTISE:3`, `T_HEAVY_WEAPON_EXPERTISE:6`, `T_UNSEEN_FORCE:8`, `T_WEAPON_MANIFOLD:1`, `T_WEAPON_MANIFOLD:5`, `T_WEAPON_MANIFOLD:6`, `T_WEAPON_MANIFOLD:9`.

Do: use descriptive plain text with exact formula/dependency notes outside
`desc=`; for Weapon Manifold keep `Paradox Spellpower` out of invented
notation and preserve the exact getParadoxSpellpower note; add per-row,
fail-closed guard, note-outside-desc, and unchanged-row tests.

Write only: `wiki.py`, `test_talent_scaling.py` (+ optional triage outcome).

Acceptance: tests pass; `variable 56→74`, `no_annotation 90→72`, others
unchanged (total 3765); cohort `65→73/75`; all pagegen `1424→1432/1488`; no
note text enters `desc=`; no tracked artifacts. Commit:
`feat(talent-scaling): emit cohort v5 variable rows ii`.

## Card P9-8 — artifact exclusions (2 slots) — **done**

Depends: P9-7.

Target: exclude `T_MUTATED_HAND:0` and `T_DEEPROCK_FORM:0` from
exported/declared slots without guessing values. Read: triage rows for `P9-8`;
phase-6/7/8 artifact precedents; `export.py` `ARTIFACT_SLOT_EXCLUSIONS` /
`build_description` / `build_export`; `pagegen.py` strictness; D1–D2; tests.
Slots: `T_DEEPROCK_FORM:0`, `T_MUTATED_HAND:0`.

Do: add exact entries with reasons `nested_format_artifact` (T_MUTATED_HAND)
and `conditional_fragment_artifact` (T_DEEPROCK_FORM), precise detail, and
source citations; exclude each slot from declared/exported slots and
`talents[tid]["slots"]`; do not weaken pagegen's general missing-placeholder
failure; verify description unchanged except no placeholder and raw records
stay private; add exact-exclusion, other-slot, fail-closed missing-slot tests.

Write only: `backend/talent_scaling/export.py`,
`backend/test_talent_scaling.py` (+ optional triage outcome).

Acceptance: tests pass; total slots `3765→3763`; `no_annotation 72→70`, other
buckets unchanged; cohort `73→75/75`; all pagegen `1432→1434/1488`; no other
slot/status/description drift; no tracked artifacts. Commit:
`fix(talent-scaling): exclude cohort v5 artifact slots`.

## Card P9-9 — cohort-v5 QA and closeout — **done**

Depends: P9-1 through P9-8 merged.

Target: final combined/base projection over the frozen `ts5-f6` rows, pagegen
reconciliation, tests, and closeout docs. Write only:
`backend/talent_scaling/docs/phase9-report.md` (new),
`backend/talent_scaling/docs/phase9-triage.md`,
`backend/talent_scaling/docs/phase9-plan.md`,
`backend/talent_scaling/docs/phase9-tasks.md`,
`backend/talent_scaling/docs/assumptions-and-open-questions.md`,
`backend/talent_scaling/docs/README.md`,
`backend/talent_scaling/docs/orchestrator.md`.

Do: record measured bucket line, cohort pagegen `75/75`, all-talent pagegen
`1434/1488`, base projection and pagegen measured per `phase7-report.md`
conventions, decisions actually taken (D1–D8), remaining 3 mapped failing
pages / 22 blocking slots and 51 unmapped failing talents, test counts, clean
checks, and frozen artifact hashes. Record non-obvious facts in assumptions
doc (artifact exclusions, base+note extensions, trap template reuse,
max-helpers, variable state routes, nested full-description handling, sibling
labels). Do not edit wiki pages or push. Update README links and orchestrator
current-board pointer to phase 9 closed, with no next active board.

Acceptance: tests pass; final combined buckets reconcile over 3,763 slots
(`3272 ok / 70 no_annotation / 19 needs_manual / 5 unsupported / 323 literal /
74 variable`); cohort `75/75`; all pagegen `1434/1488`; base measured and
reported; no tracked artifacts; pinned tree clean; report written. Commit:
`docs(talent-scaling): close phase 9 cohort v5`.

## Card outcomes

All cards merged on `talent-scaling-extraction`; full report in
[`phase9-report.md`](phase9-report.md).

| Card | Commit | Measured result |
| --- | --- | --- |
| P9-1 static literals I (54) | `5c47b10` | literal 202→256, no_annotation 249→198, unsupported 9→6; cohort 18/75; all pagegen 1377/1488 |
| P9-2 static literals II/base+note (53) | `a51541d` | literal 256→309, no_annotation 198→147, needs_manual 29→28, unsupported 6→5; cohort 31/75; all pagegen 1390/1488 |
| P9-3 exact plain literals (14) | `c9faf38` | literal 309→323, no_annotation 147→133; cohort 37/75; all pagegen 1396/1488 |
| P9-4 routine carriers (21) | `ebb5895` | ok 3238→3259, no_annotation 133→114, needs_manual 28→26; cohort 48/75; all pagegen 1407/1488 |
| P9-5 special carriers (13) | `4048bb2` | ok 3259→3272, no_annotation 114→106, needs_manual 26→21; cohort 54/75; all pagegen 1413/1488 |
| P9-6 variable rows I (18) | `1ebf3a1` (+ `2e24dba` wording polish) | variable 38→56, no_annotation 106→90, needs_manual 21→19; cohort 65/75; all pagegen 1424/1488 |
| P9-7 variable rows II (18) | `262352b` (+ `7b6e86c`, `d4fad9f`, `474a1b6` wording polish) | variable 56→74, no_annotation 90→72; cohort 73/75; all pagegen 1432/1488 |
| P9-8 artifact exclusions (2) | `a29f599` (+ `188a385` comment fix) | total 3765→3763, no_annotation 72→70; cohort 75/75; all pagegen 1434/1488 |
| P9-9 QA and closeout | this docs commit | final combined 3272 ok / 70 no_annotation / 19 needs_manual / 5 unsupported / 323 literal / 74 variable over 3763; base measured in report; tests 680 run, 677 pass, 3 skip |

## Handoff format (10 lines maximum)

```text
TASK: <card id>
COMMIT: <hash> <subject> (<n> files, worktree clean?)
BUCKETS: before -> after (ok / no_annotation / needs_manual / unsupported / literal / variable; total)
COHORT: <n>/75; all pagegen <n>/1488
TESTS: <run> run, <pass> pass, <skip> skip
SOURCES/DECISIONS: <new citations or D1–D8 outcome>
FOLLOW-UP: <next card or none>
```
