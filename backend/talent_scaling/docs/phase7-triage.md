# Phase 7 cohort-v3 triage

Status: complete, closed 2026-12-16 (`phase7-report.md`); created 2026-12-15
as the source triage for the phase-7 cards. No wiki page, engine run, or
tracked artifact was changed. Computed from
the frozen phase-6 artifacts under `backend/talent_scaling/.artifacts/ts5-f6/`
and the pinned source at `/home/glenn/code/t-engine4-worktrees/tome-1.7.6`
plus the installed DLC trees under `/home/glenn/code/t-engine4/game/addons/`.

Cohort manifest: [`../fixtures/cohort-v3.json`](../fixtures/cohort-v3.json).
Selection: mapped pages failing pagegen in the current phase-6 `ts5-f6`
combined projection with exactly one blocking slot, sorted by total slots
then `talent_id`, first 75. This is the next easiest-first batch: 70
three-slot pages and 5 four-slot pages, 230 slots total (155 resolved +75
blocking).

## Baseline

The phase-6 end state is `1488` talents / `3768` slots, with `1209/1488`
talents assembling under pagegen and cohort-v2 closed `75/75`. Cohort v3
adds `75` mapped pages that do not assemble yet:

| Measure | Value |
| --- | ---: |
| Cohort pages | 75 |
| Cohort slots | 230 (155 resolved + 75 blocking) |
| Cohort pagegen baseline | 0/75 |
| Blocking slots | 75 |
| Combined baseline buckets | 3206 ok / 401 no_annotation / 34 needs_manual / 12 unsupported / 97 literal / 18 variable over 3768 slots |

Cohort blocking-slot reasons:

| Status / reason | Slots |
| --- | ---: |
| `no_annotation/assumed_static` | 51 |
| `no_annotation/expression_unverified` | 17 |
| `no_annotation/ambiguous_composition` | 1 |
| `no_annotation/ambiguous_call` | 1 |
| `no_annotation/conditional_fragment` | 1 |
| `needs_manual/no_source_candidate` | 1 |
| `needs_manual/unverified_x` | 1 |
| `unsupported/no wiki template for rescaleDamage` | 1 |
| `unsupported/no wiki template for observation getTalentRadius` | 1 |

## Work classification

Every blocking slot has one route. `STATIC_LITERAL` and `LITERAL` use the
plain literal channel; `CARRIER` uses the existing-template composite-fragment
channel; `VARIABLE` uses descriptive plain text plus a preserved note;
`ARTIFACT` is a technical conditional-fragment exclusion, not a formula slot.

| Class | Slots | Work |
| --- | ---: | --- |
| `STATIC_LITERAL` | 41 | source-proven constants; emit plain literal (one base+note row in P7-4) |
| `LITERAL` | 5 | exact closed formulas; emit plain literal |
| `CARRIER` | 16 | exact formulas around existing wiki templates |
| `VARIABLE` | 12 | state/equipment-dependent values; descriptive text + preserved note |
| `ARTIFACT` | 1 | baseline-absent conditional fragment; exclude from declared slots |
| **Total** | **75** | |

Repeated causes:

- **Static fields/getters (40 direct + 1 base+note):** direct constants covering
  radius/range/duration/percentage getters and values; the only base+note row is
  `T_SLUMBER:2` (base 20, Sandman-dependent reduction).
- **Exact plain formulas (5):** `Talent Level / 3` (Fiery Hands, Shock Hands),
  `100 * sqrt(Talent Level / 5) / 1.5` (Psyshot), Slime Roots' clamped radius,
  and Spellcraft's raw-talent-level cooldown reduction clamp.
- **Reused existing-map carriers (3):** Call of the Crypt shares the
  `T_ASSEMBLE:0` `Character Level + cs` shape; Dirge Acolyte shares the
  `T_DIRGE_OF_FAMINE:0` `cts * sqrt(Character Level)` shape; Dark Tendrils
  shares the exact `T_DARK_TORRENT:1` `cs` sum-of-raw-levels shape.
- **Summon-duration `Resilience` carriers (4):** Fire Drake, Hydra, Jelly,
  Turtle reuse the documented `floor(cs) + Resilience` symbol from
  `wiki-templates.md`; no baked `-1`.
- **Other exact carriers (9):** Bullseye `ctl`, Stop PM/Extension, Biofeedback
  `ctl` + `cs`, Trap Launcher `cl`, Take a Bite `css` max, and the decision
  carriers Bloodstar (`cs` with Metalstar label), Pace Yourself (`cs` with
  Defense), Trained Reactions (`ctl` + `cl` with Defense), and Trap Priming
  (`trap` + Trap Launcher label).
- **Equipment/state variables (12):** golem state (2), psiblade multiplier
  (2), shield duration/block (2), and combo/mindcrit/fixedart/spellpower/gold/
  headgear state (6).
- **Conditional-fragment artifact (1):** `T_STEALTH:0` is the baseline-absent
  nested optional `range %d in an unlit grid` clause, already documented as a
  conditional fragment rather than a scaling gap.

## Decisions and rules

- **D1 — sibling talent-level labels.** `Talent Level of Metalstar` (Bloodstar)
  and `Talent Level of Trap Launcher` (Trap Priming) are plain-text x labels in
  source-reviewed carriers, analogous to approved `Unarmed Mastery` and
  `Raw Talent Level of ...`; no new wiki template.
- **D2 — `Defense` derived-stat label.** Use plain `Defense` for
  `combatDefense()` in Pace Yourself's `cs` and Trained Reactions' `cl`; the
  source-read cards verify the free-text x against source and contexts.
- **D3 — base literal + note for Slumber.** `T_SLUMBER:2` emits exact base
  literal `20` with a note outside `desc=`: when `T_SANDMAN` is known the value
  is `20 - combatTalentLimit(T_SANDMAN, 12, 4, 10)`
  (`slumber.lua:33-38,72-78,108`); extend the literal review path to carry
  notes without moving the bucket. This follows the phase-6 Antimagic/Device
  Mastery exact-base-plus-note precedent.
- **D4 — conditional-fragment artifact exclusion.** `T_STEALTH:0` is excluded
  from exported/declared slots with reason `conditional_fragment_artifact`
  (source `cunning/stealth.lua:41-47,141-153,187-190`); the raw extractor
  record stays private, its description is unchanged except no placeholder,
  and pagegen's missing-placeholder failure is not weakened.
- **Cooldown-base precedent.** `T_HOLD_THE_GROUND:1` = `12` and
  `T_INNER_POWER:2` = `10` follow the phase-6 `T_CONTINGENCY:1` base-literal
  precedent for `getTalentCooldown(t)`; runtime cooldown modifiers are not
  folded into the base literal.
- **Existing symbols/contracts.** Reuse `Resilience`, `PM`, `Extension`, the
  `{{trap}}` contract, and existing template parameter order; no new wiki
  template. Exact-only guards and notes-outside-`desc=` apply throughout.

## Per-slot triage

Rows marked `D1`–`D4` or with a "verify" caveat need the card's source-read
confirmation. All other formulas below were read from the cited talent/helper
source; the source column is a starting point, not a claim that the whole
formula lives on one line.

| Talent | Slot | Status / reason | Class | Source (file:line) | Deterministic route | Decision / caveat |
| --- | ---: | --- | --- | --- | --- | --- |
| `T_BLOODSTAR` | `2` | no_annotation / ambiguous_composition | CARRIER | `game/addons/tome-orcs/tome-orcs/data/talents/steam/mechstar.lua:31,67,76-81` | Carrier `2 * ceil({{cs\|max(Talent Level of Metalstar, 0.1)\|3\|1\|7\|5}})`; `%d` display. | D1: `Talent Level of Metalstar` sibling label; clamp 0.1 mirrors combatTalentScale. |
| `T_BLOOD_PACT` | `0` | no_annotation / assumed_static | STATIC_LITERAL | `game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/talents/corruptions/doom-covenant.lua:126,146,148` | Literal `10`; getLifeCost returns 0.1, displayed `* 100` with `%d`. |  |
| `T_BREATH_CONTROL` | `2` | no_annotation / assumed_static | VARIABLE | `game/modules/tome/data/talents/techniques/unarmed-discipline.lua:138,140,150-154` | Variable text e.g. `combo-point-dependent`; note `getBlock(t) * getCombo()`; `%d`. | Current block depends on combo points and physical power; baseline 0 is no combo. |
| `T_BULLSEYE` | `2` | no_annotation / ambiguous_call | CARRIER | `game/modules/tome/data/talents/techniques/archery.lua:672,701-706` | Carrier `floor({{ctl\|5\|2\|4.5}})`; `%d` display. | Cooldown-reduction turns; source line 705 formats third arg; baseline literal `2` disappears behind placeholder. |
| `T_CACOPHONY` | `0` | no_annotation / assumed_static | STATIC_LITERAL | `game/addons/tome-cults/tome-cults/data/talents/demented/madness.lua:192,220-226` | Literal `10`; `getTalentRadius(t)` reads `radius = 10`; `%d`. |  |
| `T_CALL_OF_THE_CRYPT` | `1` | no_annotation / expression_unverified | CARRIER | `game/modules/tome/data/talents/spells/master-of-bones.lua:180-212,278-285` | Carrier `max(1, Character Level + {{cs\|Talent Level\|-6\|0.9\|2\|5}})`; same shape as `T_ASSEMBLE:0`; `%d`. | Reuse existing `Character Level` label; inner `cs` floors. |
| `T_CAUSTIC_GOLEM` | `2` | no_annotation / assumed_static | VARIABLE | `game/modules/tome/data/talents/spells/acid-alchemy.lua:58,65-72` | Variable text e.g. `a golem-dependent amount of`; note golem `damDesc(ACID, getDamage(t))`; `%0.1f`. | Needs an existing alchemy golem; baseline 0 has no golem. |
| `T_CORPSELIGHT` | `0` | no_annotation / assumed_static | STATIC_LITERAL | `game/modules/tome/data/talents/spells/grave.lua:116,128-137` | Literal `3`; `radius = 3` via `getTalentRadius`; `%d`. |  |
| `T_DARK_TENDRILS` | `2` | needs_manual / no_source_candidate | CARRIER | `game/modules/tome/data/talents/cursed/darkness.lua:140-153,473-478` | Carrier `floor({{cs\|Raw Talent Level of Creeping Darkness + Raw Talent Level of Dark Vision + Raw Talent Level of Dark Torrent + Raw Talent Level of Dark Tendrils\|5\|1\|40\|20}})`; same formula as `T_DARK_TORRENT:1`; `%d%%` truncates. | Reuse exact phase-6 Dark Torrent fragment; guard `no_source_candidate`/`no_transform_fit`. |
| `T_DIGEST` | `1` | no_annotation / assumed_static | STATIC_LITERAL | `game/addons/tome-cults/tome-cults/data/talents/demented/slow-death.lua:32,73-78` | Literal `20`; `getMax` returns 20; `%d`. |  |
| `T_DIRGE_ACOLYTE` | `0` | no_annotation / expression_unverified | CARRIER | `game/modules/tome/data/talents/celestial/dirge.lua:63,248-260` | Carrier `floor({{cts\|2\|6\|0.75}} * sqrt(Character Level))`; same shape as `T_DIRGE_OF_FAMINE:0`; `%d`. | Reuse existing `cts` carrier formula; temporary talent substitution at info lines 248-260. |
| `T_DIRTY_FIGHTING` | `2` | no_annotation / assumed_static | STATIC_LITERAL | `game/modules/tome/data/talents/cunning/dirty.lua:37,51-58` | Literal `4`; `getDuration` returns 4; `%d`. |  |
| `T_EVASION` | `2` | no_annotation / assumed_static | STATIC_LITERAL | `game/modules/tome/data/talents/techniques/mobility.lua:217,231-236` | Literal `4`; `getDur` returns 4; `%d`. |  |
| `T_FAN_OF_KNIVES` | `1` | no_annotation / assumed_static | STATIC_LITERAL | `game/modules/tome/data/talents/techniques/throwing-knives.lua:229,273` | Literal `5`; `radius = 5` via `getTalentRadius`; `%d`. |  |
| `T_FIERY_HANDS` | `2` | no_annotation / expression_unverified | LITERAL | `game/modules/tome/data/talents/spells/enhancement.lua:85,102-108` | Literal `Talent Level / 3`; `%0.2f` display. | Effective Talent Level includes mastery; no floor before format. |
| `T_FINAL_SUNBEAM` | `2` | no_annotation / assumed_static | STATIC_LITERAL | `game/modules/tome/data/talents/celestial/darkside.lua:142,179` | Literal `15`; `getRadiusScale` returns 15; `%d`. |  |
| `T_FIRE_DRAKE` | `0` | no_annotation / expression_unverified | CARRIER | `game/modules/tome/data/talents/gifts/summon-distance.lua:822,896-902; game/modules/tome/data/talents/gifts/summon-augmentation.lua:135` | Carrier `floor({{cs\|Talent Level\|2\|0\|7\|5}}) + Resilience`; `%d`. | Reuse documented `Resilience` symbol from wiki-templates. |
| `T_GELID_HOST` | `1` | no_annotation / assumed_static | STATIC_LITERAL | `game/modules/tome/data/talents/spells/rime-wraith.lua:87,110` | Literal `4`; `radius = 4` via `getTalentRadius`; `%d`. |  |
| `T_GESTURE_OF_POWER` | `2` | no_annotation / assumed_static | VARIABLE | `game/modules/tome/data/talents/cursed/gestures.lua:248-252; game/modules/tome/class/interface/Combat.lua:1894-1903` | Variable text e.g. `character-dependent`; note bounded `combatMindCrit()` from stats/gear/Gesture bonus; `%d%%`. | Baseline 10 is one discovery character; not a constant. |
| `T_GORESPLOSION` | `0` | no_annotation / assumed_static | STATIC_LITERAL | `game/addons/tome-orcs/tome-orcs/data/talents/steam/sawmaiming.lua:186,221` | Literal `5`; `range = 5` via `getTalentRange`; `%d`. |  |
| `T_HASTE_OF_THE_DOOMED` | `0` | no_annotation / assumed_static | VARIABLE | `game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/talents/misc/races.lua:40,89-95` | Variable text e.g. `a fixedart-dependent number of`; note `control_haste_doom` attr gives 5, else 4; `%d`. | Attr-setting fixedart not located; source comment names the attr. |
| `T_HOLD_THE_GROUND` | `1` | no_annotation / assumed_static | STATIC_LITERAL | `game/modules/tome/data/talents/misc/races.lua:747,768; game/modules/tome/class/Actor.lua:6865-6894` | Literal `12`; base cooldown function returns 12. | Same cooldown-base precedent as phase-6 `T_CONTINGENCY:1`; runtime cooldown modifiers are not in the base literal. |
| `T_HYDRA` | `0` | no_annotation / expression_unverified | CARRIER | `game/modules/tome/data/talents/gifts/summon-distance.lua:543,617-623; game/modules/tome/data/talents/gifts/summon-augmentation.lua:135` | Carrier `floor({{cs\|Talent Level\|5\|0\|10\|5}}) + Resilience`; `%d`. | Reuse documented `Resilience` symbol. |
| `T_HYMN_NOCTURNALIST` | `2` | no_annotation / assumed_static | STATIC_LITERAL | `game/modules/tome/data/talents/celestial/hymns.lua:468,527` | Literal `5.0`; `getNegativeDrain` returns 5; `%0.1f` renders `5.0`. | Preserve `5.0` literal text for the sentence. |
| `T_ICE_ARMOUR` | `2` | no_annotation / assumed_static | VARIABLE | `game/modules/tome/data/talents/spells/frost-alchemy.lua:58,65-72` | Variable text e.g. `a golem-dependent amount of`; note golem `damDesc(COLD, combatTalentSpellDamage(t,5,70))`; `%0.1f`. | Needs an existing alchemy golem; baseline 0 has no golem. |
| `T_INFERNO` | `1` | no_annotation / assumed_static | STATIC_LITERAL | `game/modules/tome/data/talents/spells/fire.lua:195,225-228` | Literal `5`; `radius = 5` via `getTalentRadius`; `%d`. |  |
| `T_INNER_POWER` | `2` | no_annotation / assumed_static | STATIC_LITERAL | `game/modules/tome/data/talents/spells/enhancement.lua:161,192-195; game/modules/tome/class/Actor.lua:6865-6915` | Literal `10`; base cooldown is 10, displayed through `getTalentCooldown`. | Same cooldown-base precedent as phase-6 `T_CONTINGENCY:1`; runtime cooldown modifiers are not in the base literal. |
| `T_JELLY` | `0` | no_annotation / expression_unverified | CARRIER | `game/modules/tome/data/talents/gifts/summon-melee.lua:219,296-302; game/modules/tome/data/talents/gifts/summon-augmentation.lua:135` | Carrier `floor({{cs\|Talent Level\|5\|0\|10\|5}}) + Resilience`; `%d`. | Reuse documented `Resilience` symbol; unknown Resilience resolves to -1 through `incDur`. |
| `T_LEAVES_TIDE` | `2` | no_annotation / assumed_static | VARIABLE | `game/modules/tome/data/talents/gifts/mindstar-mastery.lua:20-26,142-149` | Variable text e.g. `depends on your psiblades`; note `get_mindstar_power_mult(self,40)` = 1 without psiblades else `1 + 0.02*(main.dam+off.dam)`; `%0.2f`. | Equipment-dependent; baseline `1.00` has no active psiblades. |
| `T_LUCENT_WRATH` | `1` | no_annotation / assumed_static | STATIC_LITERAL | `game/addons/tome-orcs/tome-orcs/data/talents/celestial/sol.lua:153,192-197` | Literal `2`; radius function returns literal 2; `%d`. |  |
| `T_MINDWAVE` | `0` | no_annotation / assumed_static | STATIC_LITERAL | `game/addons/tome-orcs/tome-orcs/data/talents/misc/races.lua:99,116-121` | Literal `5`; `t.radius = 5`; `%d`. |  |
| `T_MIRROR_SELF` | `2` | no_annotation / assumed_static | STATIC_LITERAL | `game/addons/tome-orcs/tome-orcs/data/talents/celestial/reflection.lua:362,423-428` | Literal `50`; `getHealth` returns 0.5, displayed `* 100`; `%d%%`. |  |
| `T_NATURE_S_EQUILIBRIUM` | `2` | no_annotation / assumed_static | VARIABLE | `game/modules/tome/data/talents/gifts/mindstar-mastery.lua:20-26,199-203` | Variable text e.g. `depends on your psiblades`; note same `get_mindstar_power_mult(self,40)`; format `%2.f` (width 2, precision 0). | Equipment-dependent; `%2.f` typo suppresses fraction and adds padding; baseline value 1. |
| `T_NULLMAIL` | `2` | no_annotation / assumed_static | VARIABLE | `game/addons/tome-cults/tome-cults/data/talents/demented/void.lua:153,172-178; game/modules/tome/class/Actor.lua:8423-8425` | Variable text e.g. `a shield-duration-dependent number of`; note `getShieldDuration(4) = 4 + shield_dur`; `%d`. | Same shield-duration precedent as phase-6 Barrier/Bone Armour/Shed Skin. |
| `T_OBLITERATING_SMASH` | `0` | no_annotation / assumed_static | STATIC_LITERAL | `game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/talents/corruptions/wrath.lua:32,56-60` | Literal `3`; `range = 3 + ceil((is_destroyer or 0)/4)` with no shipped setter. | Latent `is_destroyer` field; default 3 proven in base/DLC sources. |
| `T_OSMOSIS_SHIELD` | `1` | no_annotation / assumed_static | VARIABLE | `game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/talents/corruptions/doom-shield.lua:36-40,78-85; game/modules/tome/class/interface/Combat.lua:2575-2600` | Variable text e.g. `a shield-block-dependent value`; note `getAbsorb = 5 + combatShieldBlock() * combatTalentLimit(t,50,15,40)/100`, 0 without block; `%d`. | Equipment/state-dependent; baseline 5 has block 0; no explicit floor in source. |
| `T_PANIC` | `0` | no_annotation / assumed_static | STATIC_LITERAL | `game/modules/tome/data/talents/cursed/fears.lua:266,295-299` | Literal `4`; `t.range = 4` via `getTalentRange`; `%d`. |  |
| `T_POSSESS` | `1` | no_annotation / expression_unverified | VARIABLE | `game/addons/tome-possessors/data/talents/psionic/possession.lua:167-168,217-233; game/modules/tome/class/interface/Combat.lua:1467-1471,1544-1565,1822-1827` | Variable text e.g. `spellpower-dependent`; note `damDesc(MIND, combatTalentSpellDamage(t,25,400)/ceil(combatTalentScale(t,5,10)))` with `rescaleDamage` exponent; `%0.2f`. | Spellpower/status-dependent; baseline 28.12 is one character. |
| `T_POWER_IS_MONEY` | `2` | no_annotation / assumed_static | VARIABLE | `game/modules/tome/data/talents/misc/races.lua:515-525` | Variable text e.g. `a gold-dependent amount`; note `bound(money/getGold, 0, getMaxSaves)`, `getGold = combatTalentLimit(t,40,85,60,false,1.0)`; `%d`. | Depends on carried gold; baseline 0 has zero gold; no explicit floor before `%d`. |
| `T_PRECISE_STRIKES` | `0` | no_annotation / assumed_static | STATIC_LITERAL | `game/modules/tome/data/talents/techniques/combat-techniques.lua:111,123-125` | Literal `10`; direct `tformat` constant; `%d`. |  |
| `T_PSYSHOT` | `0` | no_annotation / expression_unverified | LITERAL | `game/addons/tome-orcs/tome-orcs/data/talents/steam/psytech-gunnery.lua:32,57-62` | Literal `100 * sqrt(Talent Level / 5) / 1.5`; `%d` truncates. |  |
| `T_RECLAIM` | `2` | no_annotation / assumed_static | STATIC_LITERAL | `game/modules/tome/data/talents/gifts/eyals-fury.lua:33,46-50` | Literal `25`; `undeadBonus = 25`; `%d`. |  |
| `T_REPROACH` | `1` | no_annotation / assumed_static | STATIC_LITERAL | `game/modules/tome/data/talents/cursed/punishments.lua:28,35,61-66; game/engines/default/engine/interface/ActorTalents.lua:1049-1052` | Literal `3`; `range = 3` via `getTalentRange`; `%d`. |  |
| `T_ROSEBLOOM` | `0` | no_annotation / assumed_static | STATIC_LITERAL | `game/modules/tome/data/talents/cursed/crimson-templar.lua:192,262-270` | Literal `20`; `getConversion = 0.20`, displayed `* 100`; `%d`. |  |
| `T_SAND_BREATH` | `2` | no_annotation / assumed_static | STATIC_LITERAL | `game/modules/tome/data/talents/gifts/sand-drake.lua:193,218-223` | Literal `3`; `getDuration` returns 3; `%d`. |  |
| `T_SCOUNDREL` | `2` | no_annotation / assumed_static | STATIC_LITERAL | `game/modules/tome/data/talents/cunning/scoundrel.lua:62,103-109` | Literal `4`; `getDuration` returns 4; `%d`. |  |
| `T_SELF_JUDGEMENT` | `2` | no_annotation / assumed_static | STATIC_LITERAL | `game/modules/tome/data/talents/cursed/self-hatred.lua:163,197-203` | Literal `40`; `getSpillThreshold` returns 40; `%d`. |  |
| `T_SEVERED_THREADS` | `0` | no_annotation / assumed_static | STATIC_LITERAL | `game/addons/tome-cults/tome-cults/data/talents/demented/chronophage.lua:142,145-150` | Literal `15`; `getLife = 0.15`, displayed `* 100`; `%d`. |  |
| `T_SHOCK_HANDS` | `2` | no_annotation / expression_unverified | LITERAL | `game/modules/tome/data/talents/spells/enhancement.lua:128,145-151` | Literal `Talent Level / 3`; `%0.2f` display. | Effective Talent Level includes mastery; no floor before format. |
| `T_SKIRMISHER_PACE_YOURSELF` | `1` | needs_manual / unverified_x | CARRIER | `game/modules/tome/data/talents/techniques/tireless-combatant.lua:101-103,121-129; game/modules/tome/class/interface/Combat.lua:1505-1510` | Carrier `{{cs\|Defense * Talent Level\|5\|10\|30\|550}}`; `%0.1f` display. | D2: approve `Defense` derived-stat label for `combatDefense()`; source-reviewed x, no new template. |
| `T_SKULLCRACKER` | `0` | unsupported / no wiki template for rescaleDamage | VARIABLE | `game/modules/tome/data/talents/techniques/thuggery.lua:35-48,71-78; game/modules/tome/class/interface/Combat.lua:1467-1471` | Variable text e.g. `a headgear-dependent amount of`; note headgear/Strength/combat_dam formula and `rescaleDamage = dam^1.04`; `%0.1f`. | Equipment/state-dependent; no guessed numeric literal. |
| `T_SLIME_ROOTS` | `1` | unsupported / no wiki template for observation getTalentRadius | LITERAL | `game/modules/tome/data/talents/gifts/slime.lua:138-140,176-181; game/engines/default/engine/utils.lua:2418-2422` | Literal `min(4, max(1, 4 - Talent Level / 2))`; `%d` truncates. | Exact `util.bound(4 - getTalentLevel(t)/2, 1, 4)`. |
| `T_SLUMBER` | `2` | no_annotation / assumed_static | STATIC_LITERAL | `game/modules/tome/data/talents/psionic/slumber.lua:33-38,72-78,108` | Literal base `20` + note: when `T_SANDMAN` is known, value is `20 - combatTalentLimit(T_SANDMAN, 12, 4, 10)`; `%d%%`. | D3: exact-base-plus-note (phase-6 Antimagic/Device Mastery precedent); keep note outside description. |
| `T_SMOKESCREEN` | `0` | no_annotation / assumed_static | STATIC_LITERAL | `game/modules/tome/data/talents/cunning/artifice.lua:510,584-585` | Literal `2`; `radius = 2` via `getTalentRadius`; `%d`. |  |
| `T_SOLAR_ORB` | `2` | no_annotation / assumed_static | STATIC_LITERAL | `game/addons/tome-orcs/tome-orcs/data/talents/celestial/sol.lua:33,52,102-103; game/engines/default/engine/interface/ActorTalents.lua:1049-1052` | Literal `28`; `4 * getTalentRange(t)` with `range = 7`; `%d`. |  |
| `T_SPELLCRAFT` | `0` | no_annotation / expression_unverified | LITERAL | `game/modules/tome/data/talents/spells/meta.lua:129,145-149; game/engines/default/engine/utils.lua:2418-2422` | Literal `100 * min(0.3, max(0.05, Raw Talent Level / 15))`; `%d%%` truncates. | Exact `util.bound(getTalentLevelRaw(t)/15, 0.05, 0.3) * 100`; baseline raw 2 -> 13.333 displays 13. |
| `T_STATIC_SHOT` | `0` | no_annotation / assumed_static | STATIC_LITERAL | `game/addons/tome-orcs/tome-orcs/data/talents/steam/gunner-training.lua:123,177-182` | Literal `2`; `radius = 2` via `getTalentRadius`; `%d`. |  |
| `T_STEALTH` | `0` | no_annotation / conditional_fragment | ARTIFACT | `game/modules/tome/data/talents/cunning/stealth.lua:41-47,141-153,187-190; game/engines/default/engine/interface/ActorTalents.lua:85` | Exclude exact slot from exported/declared slots with reason e.g. `conditional_fragment_artifact`; do not invent a value. | D4: baseline-absent nested optional clause (`range %d in an unlit grid`); raw record stays private; pagegen missing-placeholder strictness stays intact. |
| `T_STOP` | `2` | no_annotation / expression_unverified | CARRIER | `game/modules/tome/data/talents/chronomancy/stasis.lua:87,112-118; game/modules/tome/data/talents/chronomancy/chronomancer.lua:188-202` | Carrier `max(1, ceil(floor(ceil({{cts\|2.3\|4.3}}) * PM) * Extension))`; `%d`. | Use existing PM/Extension carrier form; `getExtensionModifier` clamps at 1. |
| `T_TAKE_A_BITE` | `0` | no_annotation / expression_unverified | CARRIER | `game/addons/tome-cults/tome-cults/data/talents/misc/races.lua:381,407-412; game/modules/tome/class/interface/Combat.lua:1574-1594` | Carrier `max({{css\|Str\|50\|150}}, {{css\|Dex\|50\|150}}, {{css\|Mag\|50\|150}})`; `%d%%` truncates. | getDam divides by 100 and info multiplies by 100; verify default `css` power. |
| `T_TELEPORT` | `2` | no_annotation / assumed_static | STATIC_LITERAL | `game/modules/tome/data/talents/spells/conveyance.lua:182,281-282` | Literal `15`; `minRange = 15`; `%d`. |  |
| `T_THOUGHT_FORMS` | `2` | no_annotation / assumed_static | STATIC_LITERAL | `game/modules/tome/data/talents/psionic/thought-forms.lua:479,504-510` | Literal `10`; `range = 10` via `getTalentRange`; `%d`. |  |
| `T_TRAINED_REACTIONS` | `2` | no_annotation / expression_unverified | CARRIER | `game/modules/tome/data/talents/techniques/mobility.lua:303-305,354-364; game/modules/tome/class/interface/Combat.lua:1277-1284,1521-1534,1606-1621` | Carrier `100 * max(0.1, {{ctl\|0.8\|0.25\|0.6}}) * {{cl\|Defense\|1\|0.25\|0\|0.55\|50}}`; `%d%%` truncates. | D2: approve `Defense` label; verify `combatDefense(fake)` x and `cl` decreasing/limit branch. |
| `T_TRANSCENDENT_TELEKINESIS` | `0` | no_annotation / assumed_static | STATIC_LITERAL | `game/modules/tome/data/talents/psionic/kinetic-mastery.lua:30,52` | Literal `5`; `getDuration` returns 5; `%d`. |  |
| `T_TRAP_LAUNCHER` | `1` | no_annotation / expression_unverified | CARRIER | `game/modules/tome/data/talents/cunning/traps.lua:762-766; game/modules/tome/class/interface/Combat.lua:1521-1534` | Carrier `(1 - {{cl\|Talent Level\|0.5\|1\|0\|0.8\|5}}) * 100`; `%d%%` truncates. | `trapSpeed` uses `combatLimit(TL,0.5,1,0,0.8,5)` decreasing branch. |
| `T_TRAP_PRIMING` | `3` | no_annotation / expression_unverified | CARRIER | `game/modules/tome/data/talents/cunning/traps.lua:82,102-106,763,777,817-850` | Carrier `min(100, {{trap\|12\|60\|Cun}} * 10 + min(25, Talent Level of Trap Launcher))`; `%d%%` truncates. | D1: `Talent Level of Trap Launcher` sibling label; reuse existing `{{trap}}` contract; mastery is Trap Priming. |
| `T_TURTLE` | `0` | no_annotation / expression_unverified | CARRIER | `game/modules/tome/data/talents/gifts/summon-utility.lua:119,207-213; game/modules/tome/data/talents/gifts/summon-augmentation.lua:135` | Carrier `floor({{cs\|Talent Level\|5\|0\|10\|5}}) + Resilience`; `%d`. | Reuse documented `Resilience` symbol; unknown Resilience gives -1 via `incDur`. |
| `T_TWILIGHT_SURGE` | `2` | no_annotation / assumed_static | STATIC_LITERAL | `game/modules/tome/data/talents/celestial/star-fury.lua:115,133,136; game/engines/default/engine/interface/ActorTalents.lua:1056-1059` | Literal `5`; `radius = 5` via `getTalentRadius`; `%d`. |  |
| `T_WORMHOLE` | `0` | no_annotation / assumed_static | STATIC_LITERAL | `game/modules/tome/data/talents/chronomancy/spacetime-weaving.lua:137,236,240; game/engines/default/engine/interface/ActorTalents.lua:1049-1052` | Literal `10`; `range = 10` via `getTalentRange`; `%d`. |  |
| `T_WORM_THAT_STABS` | `0` | no_annotation / assumed_static | STATIC_LITERAL | `game/addons/tome-cults/tome-cults/data/talents/demented/friend-of-the-worm.lua:451,515` | Literal `10`; info passes literal `10`; `%d`. |  |
| `T_ACCELERATE` | `0` | no_annotation / assumed_static | STATIC_LITERAL | `game/addons/tome-cults/tome-cults/data/talents/demented/timethief.lua:32,62,68; game/engines/default/engine/interface/ActorTalents.lua:1056-1059` | Literal `4`; `radius = 4` via `getTalentRadius`; `%d`. |  |
| `T_AGONY` | `0` | no_annotation / assumed_static | STATIC_LITERAL | `game/modules/tome/data/talents/cursed/punishments.lua:276,301,306` | Literal `5`; `getDuration` returns 5; `%d`. |  |
| `T_BIOFEEDBACK` | `3` | no_annotation / expression_unverified | CARRIER | `game/modules/tome/data/talents/psionic/feedback.lua:27-36; game/modules/tome/class/interface/Combat.lua:1505-1511,1606-1621` | Carrier `10 * min(1, {{ctl\|0.1\|0.85\|0.5}}) * {{cs\|Willpower * Talent Level\|0\|0\|2.5\|500\|0.75}}`; `%0.2f%%`. | `netHeal*100` algebra; `getDecaySpeed = min(1, ctl(0.1,0.85,0.5))`; verify `Willpower` atom. |
| `T_BLACK_MONOLITH` | `1` | no_annotation / assumed_static | STATIC_LITERAL | `game/addons/tome-cults/tome-cults/data/talents/demented/void.lua:207,281; game/engines/default/engine/interface/ActorTalents.lua:1056-1059` | Literal `1`; radius function returns 1; `%d`. |  |
| `T_BLINDSIDE` | `0` | no_annotation / assumed_static | STATIC_LITERAL | `game/modules/tome/data/talents/cursed/strife.lua:244,277; game/engines/default/engine/interface/ActorTalents.lua:1049-1052` | Literal `6`; `range = 6` via `getTalentRange`; `%d`. |  |

## Measuring the cohort

Use the frozen `ts5-f6/combined-full` rows with `source_root=ts5-f6/overlay`
and the snippet in [`phase7-plan.md`](phase7-plan.md) under "Measurement
path"; pagegen over the 75 ids in `fixtures/cohort-v3.json` is the cohort
metric. No engine rerun is needed. Target final state: `75/75` cohort pages,
`1284/1488` all-talent pagegen, `3767` slots = `3222 ok / 330 no_annotation /
32 needs_manual / 10 unsupported / 143 literal / 30 variable`. Remaining
gaps after phase 7: 153 mapped failing pages / 300 blocking slots and 51
unmapped failing talents; publication still waits on `Template:Trap` and a
separate wiki-edit decision.

## Card P7-4 outcome

2026-12-16: emitted the four decision carriers in
`SOURCE_REVIEWED_COHORT_V3_CARRIERS` and `T_SLUMBER:2` as base literal `20`
with the Sandman note carried through the literal review path in
`SOURCE_PROVEN_STATIC`. Measured over the frozen `ts5-f6` projection: `ok`
3218→3222, `literal` 142→143, `no_annotation` 346→342, `needs_manual` 33→32;
cohort `57/75→62/75`; all pagegen `1266→1271/1488`. D1–D3 confirmed from
`mechstar.lua:31,67,76-81` + `Combat.lua:1544-1547`;
`tireless-combatant.lua:101-103,121-129` + `Combat.lua:1277-1284,1505-1510`;
`mobility.lua:303-305,354-364` + `Combat.lua:1277-1284,1521-1534,1606-1621`;
`traps.lua:82-85,102-106,763,777,817-850`; `slumber.lua:33-38,72-78,108`.

## Card P7-5 outcome

2026-12-16: emitted the 12 state/equipment-dependent rows in
`SOURCE_REVIEWED_VARIABLE` with exact-id/reason guards and preserved notes
outside `desc=`: golem state (`acid-alchemy.lua:58,65-72`,
`frost-alchemy.lua:58,65-72`), psiblade multiplier
(`mindstar-mastery.lua:20-26,142-149,199-203`), shield duration/block
(`void.lua:153,172-178` + `Actor.lua:8423-8425`;
`doom-shield.lua:36-40,78-85` + `Combat.lua:2575-2600`), combo points
(`unarmed-discipline.lua:138,140,150-154`), mind crit (`gestures.lua:248-252` +
`Combat.lua:1894-1903`), fixedart attr (`races.lua:40,89-95`), spellpower
(`possession.lua:167-168,217-233` + `Combat.lua:1467-1471,1544-1565,1822-1827`),
gold (`races.lua:515-525`), and headgear (`thuggery.lua:35-48,71-78` +
`Combat.lua:1467-1471`); `T_SKULLCRACKER:0` is unsupported but
state/equipment-dependent, emitted as variable text rather than a guessed
literal. Measured over the frozen `ts5-f6` projection: `variable` 18→30,
`no_annotation` 342→331, `unsupported` 11→10; cohort `62/75→74/75`; all pagegen
`1271→1283/1488`.

## Card P7-6 outcome

2026-12-16: excluded `T_STEALTH:0` via `ARTIFACT_SLOT_EXCLUSIONS` with reason
`conditional_fragment_artifact` and source
`game/modules/tome/data/talents/cunning/stealth.lua:41-47,141-153,187-190;
game/engines/default/engine/interface/ActorTalents.lua:85`, leaving the raw
extractor record private and the description unchanged except no placeholder.
Measured over the frozen `ts5-f6` projection: total slots `3768→3767`,
`no_annotation` `331→330`; other buckets unchanged; cohort `74/75→75/75`; all
pagegen `1283→1284/1488`. Pagegen missing-slot/missing-placeholder strictness
unchanged.

## Closeout (2026-12-16)

All six implementation cards and P7-7 are complete and merged. Measured final
combined projection over the frozen `ts5-f6` rows with
`source_root=ts5-f6/overlay`: `3,767` slots = `3,222 ok / 330 no_annotation /
32 needs_manual / 10 unsupported / 143 literal / 30 variable`; cohort v3
pagegen `75/75`; all-talent pagegen `1,284/1,488`. Final base projection over
`ts5-f6/base-full` with the pinned `tome-1.7.6` source root: `2,677` slots =
`2,293 ok / 221 no_annotation / 31 needs_manual / 10 unsupported / 102 literal /
20 variable`; pagegen `899/1,040`. Unit suite: `Ran 555 tests`, `OK
(skipped=3)`. No engine run; frozen artifact hashes still match phase 5.
Remaining gaps: 153 mapped failing pages / 300 blocking slots and 51 unmapped
failing talents; publication still waits on `Template:Trap` and a separate
wiki-edit decision. Full report: [`phase7-report.md`](phase7-report.md).
