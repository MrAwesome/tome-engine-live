# Phase 10 cohort-v6 triage

Status: complete and closed 2026-12-18; source triage for the phase-10 cards.
Final report: [`phase10-report.md`](phase10-report.md).
Computed read-only from the frozen phase-9 `ts5-f6` artifacts under
`backend/talent_scaling/.artifacts/ts5-f6/` and the pinned source at
`/home/glenn/code/t-engine4-worktrees/tome-1.7.6` plus the installed DLC trees
under `/home/glenn/code/t-engine4/game/addons/`. No wiki page, engine run, or
tracked artifact was changed.

Cohort manifest: [`../fixtures/cohort-v6.json`](../fixtures/cohort-v6.json).
Selection: the three remaining mapped pages failing pagegen in the phase-9
`ts5-f6` combined projection (phase 9 closed at `9e79705`): `T_GLYPHS` (8
blocking slots), `T_THROWING_KNIVES` (7), and `T_DESTROYER` (7). Together they
are 33 declared slots = 11 already-resolved `ok` + 22 blocking slots.

## Baseline

The phase-9 end state is `1488` talents / `3763` slots, with `1434/1488`
talents assembling under pagegen and cohort v5 closed `75/75`. Cohort v6 adds
the three remaining mapped failing pages (`0/3` assemble at baseline):

| Measure | Value |
| --- | ---: |
| Cohort pages | 3 |
| Cohort slots | 33 (11 resolved `ok` + 22 blocking) |
| Cohort pagegen baseline | 0/3 |
| Blocking slots | 22 |
| Combined baseline buckets | 3272 ok / 70 no_annotation / 19 needs_manual / 5 unsupported / 323 literal / 74 variable over 3763 slots |
| Base baseline buckets | 2335 ok / 31 no_annotation / 19 needs_manual / 5 unsupported / 234 literal / 51 variable over 2675 slots; pagegen 1009/1040 |

Cohort blocking-slot reasons:

| Status / reason | Slots |
| --- | ---: |
| `no_annotation/ambiguous_composition` | 1 |
| `no_annotation/assumed_static` | 10 |
| `no_annotation/expression_unverified` | 6 |
| `unsupported/no wiki template for observation getTalentMastery` | 1 |
| `unsupported/no wiki template for observation getTalentRange` | 1 |
| `unsupported/no wiki template for rescaleCombatStats` | 1 |
| `unsupported/no wiki template for rescaleDamage` | 2 |

## Work classification

Every blocking slot has one route. `STATIC_LITERAL` and `LITERAL` use the plain
literal channel; `CARRIER` uses the existing-template composite-fragment
channel; `VARIABLE` uses descriptive plain text plus a preserved note. No new
wiki template and no artifact exclusion are needed.

| Class | Slots | Work |
| --- | ---: | --- |
| `STATIC_LITERAL` | 6 | source-proven constants; emit plain literal |
| `LITERAL` | 6 | exact source-read formulas; emit plain literal (including one guarded correlated-observation row) |
| `CARRIER` | 2 | exact `ctspd` template formulas |
| `VARIABLE` | 8 | live character/equipment/conditional-state values; descriptive text + preserved note |
| **Total** | **22** | |

## Per-slot triage

| Talent | Slot | Raw blocker | Class | Card | Source | Proposed route | Notes / risk |
| --- | ---: | --- | --- | --- | --- | --- | --- |
| `T_GLYPHS` | `0` | `assumed_static` | `STATIC_LITERAL` | P10-1 | `game/modules/tome/data/talents/celestial/glyphs.lua:32` | Literal `10` (`range` returns `10`). | Direct return. |
| `T_GLYPHS` | `2` | `assumed_static` | `STATIC_LITERAL` | P10-1 | `game/modules/tome/data/talents/celestial/glyphs.lua:42` | Literal `4` (`getGlyphCD` returns `4`). | Direct return. |
| `T_GLYPHS` | `3` | `assumed_static` | `VARIABLE` | P10-2 | `game/modules/tome/data/talents/celestial/glyphs.lua:51-58,339,351,369` | Variable text + note: sunlight glyph light damage is `0` without `T_GLYPHS_OF_FURY`, else `damDesc(LIGHT, combatTalentSpellDamage(t_fury,1,100))`, where `dam = T_GLYPHS_OF_FURY.getTriggerDam`. | Full `dam`; conditional talent dependency, no new template. |
| `T_GLYPHS` | `5` | `assumed_static` | `VARIABLE` | P10-2 | `game/modules/tome/data/talents/celestial/glyphs.lua:51-58,339,352,369` | Variable text + note: moonlight glyph darkness damage is the same `dam` with `DARKNESS`. | Full `dam`; conditional talent dependency. |
| `T_GLYPHS` | `7` | `assumed_static` | `STATIC_LITERAL` | P10-1 | `game/modules/tome/data/talents/celestial/glyphs.lua:61` | Literal `2` (`getMoonlightNumbDur` returns `2`). | Direct return. |
| `T_GLYPHS` | `8` | `assumed_static` | `VARIABLE` | P10-2 | `game/modules/tome/data/talents/celestial/glyphs.lua:51-58,339,353,369` | Variable text + note: twilight light damage is `dam/2` with `LIGHT`. | Half `dam`; conditional talent dependency. |
| `T_GLYPHS` | `9` | `assumed_static` | `VARIABLE` | P10-2 | `game/modules/tome/data/talents/celestial/glyphs.lua:51-58,339,353,369` | Variable text + note: twilight darkness damage is `dam/2` with `DARKNESS`. | Half `dam`; conditional talent dependency. |
| `T_GLYPHS` | `10` | `unsupported` observation `getTalentRange` | `LITERAL` | P10-1 | `game/modules/tome/data/talents/celestial/glyphs.lua:32,62,343,353,357` | Literal `1` (`getTwilightKnockback` returns `1`) plus exact-id/observation guard; do not treat the `getTalentRange` artifact as the source value. | Artifact observation reports `getTalentRange`/`div10`; source `getTwilightKnockback` is `1` while `getTalentRange` is `10`. Guard only the exact correlated call shape; foreign calls stay fail-closed. |
| `T_THROWING_KNIVES` | `0` | `assumed_static` | `STATIC_LITERAL` | P10-1 | `game/modules/tome/data/talents/techniques/throwing-knives.lua:35,61-62,183-188,210-212` | Literal `70` (dex `0.7 * 100` stat line) plus optional note that `T_LETHALITY` swaps the second stat label to `Cun`. | Nested stat line; numeric weight is constant. |
| `T_THROWING_KNIVES` | `2` | `assumed_static` | `STATIC_LITERAL` | P10-1 | `game/modules/tome/data/talents/techniques/throwing-knives.lua:35,61-63,183-188,210-212` | Literal `50` (second `0.5 * 100` stat line) plus note that `T_LETHALITY` changes the label from `Str` to `Cun` without changing the weight. | Nested stat line; numeric weight is constant. |
| `T_THROWING_KNIVES` | `5` | `assumed_static` | `STATIC_LITERAL` | P10-1 | `game/modules/tome/data/talents/techniques/throwing-knives.lua:138,199-212` | Literal `2` (`getReload` returns `2`). | Direct return. |
| `T_THROWING_KNIVES` | `8` | `unsupported` `rescaleDamage` | `VARIABLE` | P10-3 | `game/modules/tome/data/talents/techniques/throwing-knives.lua:24-63,136,170-176; game/modules/tome/class/interface/Combat.lua:1467-1471,1648-1704` | Variable text + note: minimum damage is `combatDamage(knives)`, using `rescaleDamage(d)=d^1.04`, live stats, physical power, Dagger Mastery, and Lethality state. | Existing correlated `rescaleDamage` variable guard; text is a descriptive minimum value, note carries formula. |
| `T_THROWING_KNIVES` | `9` | `unsupported` `rescaleDamage` | `VARIABLE` | P10-3 | `game/modules/tome/data/talents/techniques/throwing-knives.lua:29,136,170-176; game/modules/tome/class/interface/Combat.lua:1467-1471,1648-1704` | Variable text + note: maximum damage is `combatDamage(knives) * 1.4` (`damrange = 1.4`). | Same live-damage dependency as `:8`, multiplied by exact `1.4`. |
| `T_THROWING_KNIVES` | `10` | `unsupported` `rescaleCombatStats` | `VARIABLE` | P10-3 | `game/modules/tome/data/talents/techniques/throwing-knives.lua:54-59,170-172; game/modules/tome/class/interface/Combat.lua:1362-1370,1374-1388,1477-1500` | Variable text + note: accuracy is `combatAttack(knives)`, combining live stats, `combatAttackBase`, and `rescaleCombatStats`. | Needs exact-id/primitive-call guard extension for correlated `rescaleCombatStats`; foreign calls fail closed. |
| `T_THROWING_KNIVES` | `13` | `unsupported` observation `getTalentMastery` | `VARIABLE` | P10-3 | `game/modules/tome/data/talents/techniques/throwing-knives.lua:57,140,177,285-289; game/modules/tome/class/interface/Combat.lua:1445-1459` | Variable text + note: crit chance is `combatCrit(knives)`, using `getBaseCrit`, `T_PRECISE_AIM.getCrit` when known, live cunning/luck/crit state, and crit modifiers; artifact `getTalentMastery` observation is not the formula. | Needs exact-id/observation guard extension for correlated `getTalentMastery` to reach the reviewed variable row; foreign observations fail closed. |
| `T_DESTROYER` | `1` | `ambiguous_composition` | `CARRIER` | P10-4 | `game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/talents/corruptions/wrath.lua:178,185-202` | Existing `ctspd` carrier `5 + ceil({{ctspd|6|30}})`, args `6,30`, exact-id/`ambiguous_composition` guard. | Same formula as `getPower`. |
| `T_DESTROYER` | `2` | `expression_unverified` | `CARRIER` | P10-4 | `game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/talents/corruptions/wrath.lua:178,199` | Existing `ctspd` carrier `min(100, ceil((5 + ceil({{ctspd|6|30}})) / 40 * 100))`, args `6,30`, exact-id/reason guard. | Derived from `getPower`; verify helper arithmetic/display. |
| `T_DESTROYER` | `3` | `expression_unverified` | `LITERAL` | P10-4 | `game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/talents/corruptions/wrath.lua:177,185,200; game/engines/default/engine/utils.lua:2418-2422` | Plain literal `ceil(min(5, max(1, Raw Talent Level)) / 3)` (`dest = util.bound(raw,1,5)`). | Preserve exact ceiling and bound. |
| `T_DESTROYER` | `5` | `expression_unverified` | `LITERAL` | P10-4 | `game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/talents/corruptions/wrath.lua:177,185,201; game/engines/default/engine/utils.lua:2418-2422` | Plain literal `3 + ceil(min(5, max(1, Raw Talent Level)) / 2)`. | Reckless Strike turns. |
| `T_DESTROYER` | `6` | `expression_unverified` | `LITERAL` | P10-4 | `game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/talents/corruptions/wrath.lua:177,185,202; game/engines/default/engine/utils.lua:2418-2422` | Plain literal `ceil(min(5, max(1, Raw Talent Level)) / 4)`. | Obliterating Smash range. |
| `T_DESTROYER` | `7` | `expression_unverified` | `LITERAL` | P10-4 | `game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/talents/corruptions/wrath.lua:177,185,203; game/engines/default/engine/utils.lua:2418-2422` | Plain literal `ceil(min(5, max(1, Raw Talent Level)) / 2)`. | Abduction extra attacks. |
| `T_DESTROYER` | `9` | `expression_unverified` | `LITERAL` | P10-4 | `game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/talents/corruptions/wrath.lua:177,185,205; game/engines/default/engine/utils.lua:2418-2422` | Plain literal `min(5, max(1, Raw Talent Level)) * 0.4`. | Fearfeast vim; preserve `0.4` exact expression. |

## Card split and baseline-to-target deltas

| Card | Slots | Combined buckets after card | Cohort pagegen | All pagegen |
| --- | --- | --- | ---: | ---: |
| P10-1 | `T_GLYPHS:0,2,7,10`; `T_THROWING_KNIVES:0,2,5` | `literal 323→330`, `no_annotation 70→64`, `unsupported 5→4`; `ok 3272`, `needs_manual 19`, `variable 74` unchanged (3763) | 0/3 | 1434/1488 |
| P10-2 | `T_GLYPHS:3,5,8,9` | `variable 74→78`, `no_annotation 64→60`; `literal 330`, `unsupported 4`, `ok 3272`, `needs_manual 19` unchanged (3763) | 1/3 | 1435/1488 |
| P10-3 | `T_THROWING_KNIVES:8,9,10,13` | `variable 78→82`, `unsupported 4→0`; `literal 330`, `no_annotation 60`, `ok 3272`, `needs_manual 19` unchanged (3763) | 2/3 | 1436/1488 |
| P10-4 | `T_DESTROYER:1,2,3,5,6,7,9` | `ok 3272→3274`, `literal 330→335`, `no_annotation 60→53`; `variable 82`, `unsupported 0`, `needs_manual 19` unchanged (3763) | 3/3 | 1437/1488 |
| P10-5 | QA + closeout | final combined `3274 ok / 53 no_annotation / 19 needs_manual / 0 unsupported / 335 literal / 82 variable` over 3763 | 3/3 | 1437/1488 |

All cards edit `backend/talent_scaling/wiki.py` and
`backend/test_talent_scaling.py` (optional P10-card triage outcome), so all
cards are serial in the order above. No card changes `export.py`, `pagegen.py`,
the fixtures, or any shared/builder file.

## Card outcomes

### P10-1 — static and exact literals (2026-12-18)

Implemented the seven target rows. `T_GLYPHS:0/2/7` and
`T_THROWING_KNIVES:0/2/5` are in `SOURCE_PROVEN_STATIC` with exact-id
`assumed_static` guards; `T_THROWING_KNIVES:0/2` carry the `T_LETHALITY`
Str→Cun label note in `notes` (outside `desc=`). `T_GLYPHS:10` is in
`SOURCE_REVIEWED_EXACT_LITERALS` with explicit `call_fn: getTalentRange` and
an exact-id correlated `getTalentRange` observation guard;
`T_SLIME_ROOTS:1` carries explicit `call_fn: getTalentRadius`. Both
observation branches require the exact explicit `call_fn` (no default), so
foreign observation calls fail closed. Measured combined projection: `literal 323→330`,
`no_annotation 70→64`, `unsupported 5→4`, `ok 3272`, `needs_manual 19`,
`variable 74` over 3763 slots; cohort pagegen `0/3`; all-talent pagegen
`1434/1488`; unit suite 690 tests OK (3 skipped).

### P10-2 — Glyphs conditional damage variables (2026-12-18)

Implemented `T_GLYPHS:3`, `:5`, `:8`, and `:9` in `SOURCE_REVIEWED_VARIABLE`
with exact-id/`assumed_static` guards. Full Sunlight/Moonlight rows emit
`a Glyphs of Fury-dependent amount of`; Twilight rows emit
`half of a Glyphs of Fury-dependent amount of`. Notes stay outside `desc=`
and carry the `0` without `T_GLYPHS_OF_FURY` branch,
`T_GLYPHS_OF_FURY.getTriggerDam = combatTalentSpellDamage(t_fury,1,100)`,
`damDesc` LIGHT/DARKNESS, and the `dam/2` Twilight halves with
`glyphs.lua` citations. Measured combined projection: `variable 74→78`,
`no_annotation 64→60`, `literal 330`, `unsupported 4`, `ok 3272`,
`needs_manual 19` over 3763 slots; cohort pagegen `1/3`; all-talent pagegen
`1435/1488`; unit suite 697 tests OK (3 skipped).

### P10-3 — Throwing Knives runtime variables (2026-12-18)

Implemented `T_THROWING_KNIVES:8`, `:9`, `:10`, and `:13` in
`SOURCE_REVIEWED_VARIABLE` with exact-id/correlated-call guards for
`rescaleDamage` primitive, `rescaleCombatStats` primitive, and
`getTalentMastery` observation. Variable text reads cleanly in the
`Net Damage`, `Accuracy`, and `Crit Chance` sentences; notes stay outside
`desc=` and carry the exact `combatDamage(knives)`, `* 1.4`,
`combatAttack(knives)`, and `combatCrit(knives)` dependencies with
`throwing-knives.lua`/`Combat.lua` citations. Measured combined projection:
`variable 78→82`, `unsupported 4→0`, `literal 330`, `no_annotation 60`,
`ok 3272`, `needs_manual 19` over 3763 slots; cohort pagegen `2/3`;
all-talent pagegen `1436/1488`; unit suite 705 tests OK (3 skipped).

### P10-4 — Destroyer carriers and raw-level literals (2026-12-18)

Implemented `T_DESTROYER:1` and `:2` in `SOURCE_REVIEWED_COHORT_V6_CARRIERS`
as `ctspd` carriers with args `6,30` and exact-id `ambiguous_composition` /
`expression_unverified`+`no_transform_fit` guards. `T_DESTROYER:3`, `:5`,
`:6`, `:7`, and `:9` are in `SOURCE_REVIEWED_EXACT_LITERALS` as exact plain
literals with the expanded `min(5, max(1, Raw Talent Level))` bound,
verbatim ceilings/`0.4`, and `wrath.lua` + `utils.lua:2418-2422` citations.
Existing `T_DESTROYER:0/4/8/10` rows and prior maps are unchanged; no new
template was added. Measured combined projection: `ok 3272→3274`,
`literal 330→335`, `no_annotation 60→53`, `variable 82`, `unsupported 0`,
`needs_manual 19` over 3763 slots; cohort pagegen `3/3`; all-talent pagegen
`1437/1488`; unit suite 714 tests OK (3 skipped).
