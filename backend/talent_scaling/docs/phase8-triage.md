# Phase 8 cohort-v4 triage

Status: complete, closed 2026-12-17; source triage for the phase-8 cards.
Computed read-only from the frozen phase-7 `ts5-f6` artifacts under
`backend/talent_scaling/.artifacts/ts5-f6/` and the pinned source at
`/home/glenn/code/t-engine4-worktrees/tome-1.7.6` plus the installed DLC trees
under `/home/glenn/code/t-engine4/game/addons/`. No wiki page, engine run, or
tracked artifact was changed.

Cohort manifest: [`../fixtures/cohort-v4.json`](../fixtures/cohort-v4.json).
Selection: mapped pages failing pagegen in the phase-7 `ts5-f6` combined
projection (phase 7 closed at `4eddebc`), sorted by unresolved blocking slot
count (one then two), total slots, then `talent_id`, first 75. This is the next
easiest-first batch: 65 one-blocker pages and 10 two-blocker pages, 324 slots
total (239 resolved + 85 blocking).

## Baseline

The phase-7 end state is `1488` talents / `3767` slots, with `1284/1488`
talents assembling under pagegen and cohort v3 closed `75/75`. Cohort v4 adds
`75` mapped pages that do not assemble yet:

| Measure | Value |
| --- | ---: |
| Cohort pages | 75 |
| Cohort slots | 324 (239 resolved + 85 blocking) |
| Cohort pagegen baseline | 0/75 |
| Blocking slots | 85 |
| Combined baseline buckets | 3222 ok / 330 no_annotation / 32 needs_manual / 10 unsupported / 143 literal / 30 variable over 3767 slots |
| Base baseline buckets | 2293 ok / 221 no_annotation / 31 needs_manual / 10 unsupported / 102 literal / 20 variable over 2677 slots; pagegen 899/1040 |

Cohort blocking-slot reasons:

| Status / reason | Slots |
| --- | ---: |
| `needs_manual/no_source_candidate` | 2 |
| `needs_manual/unverified_x` | 1 |
| `no_annotation/ambiguous_call` | 2 |
| `no_annotation/ambiguous_composition` | 3 |
| `no_annotation/assumed_static` | 61 |
| `no_annotation/expression_unverified` | 14 |
| `no_annotation/transform_unsupported` | 1 |
| `unsupported/no wiki template for observation getTalentRadius` | 1 |

## Work classification

Every blocking slot has one route. `STATIC_LITERAL` and `LITERAL` use the
plain literal channel; `CARRIER` uses the existing-template composite-fragment
channel (including one exact `xexpr` extension); `VARIABLE` uses descriptive
plain text plus a preserved note; `ARTIFACT` is a technical exclusion, not a
formula slot.

| Class | Slots | Work |
| --- | ---: | --- |
| `STATIC_LITERAL` | 52 | source-proven constants; emit plain literal (two base+note rows in P8-4) |
| `LITERAL` | 7 | exact closed formulas; emit plain literal |
| `CARRIER` | 16 | exact formulas around existing wiki templates or exact xexpr atom |
| `VARIABLE` | 8 | state/equipment-dependent values; descriptive text + preserved note |
| `ARTIFACT` | 2 | nested format or runtime-state artifact; exclude from declared slots |
| **Total** | **85** | |

Repeated causes:

- **Static fields/getters (50 direct + 2 base+notes):** direct constants for
  radius/range/duration/chance/percentage values. The two base+notes are
  `T_SLEEP:3` (base 20, Sandman reduction) and `T_FRAGMENTATION_SHOT:4` (base
  20, active Aim/Trueshot mark chance). `T_POLARIZATION:0/1` are static `0`
  because no shipped setter exists for `positive_at_rest`/`negative_at_rest`
  and the source reads `(attr or 0)`.
- **Exact plain formulas (7):** raw-level Fearscape Shift vision radius,
  Ice Wall length, Hateful Whisper jump chance, Living Lightning `Max Life *
  0.2`, Metatemporal Spinner and Master Marksman weapon-mastery sqrt shapes,
  and Psychic Lobotomy's nested combat-limit mind-damage expression.
- **Existing-template carriers (15 + one xexpr):** Call of the Mausoleum and
  Dread (`Character Level + cs`), Illumination (`ceil(15 + ctspd)`), Minotaur
  (`Resilience` summon duration), Predator (`cts * 50`), Stone Vines (`cts + 4`),
  Tidal Wave (`1 + 0.5 * (3 + ctspd)`), Deploy Turret (`5 + floor(ctstmd)`),
  Upgrade (`100 + 3 * floor(cts)`), Explosive Shot (`ctl`), Augmentation
  Strength/Dex (`ceil(cts * stat)`), Dark Vision (`cs` four-raw-level sum),
  Decaying Grounds (`max(ctspd, ctmd)`), Explosion Expert (raw `cts` log
  formula), and Gloom (`Gloom_X_SLOTS` exact atom extension).
- **State/equipment variables (8):** Deflection crit power, Drake-Infused
  Blood kill count, Dual Weapon Defense offhand damage, Gesture of Guarding
  free-hand damage, Eldritch Infusion shield tiers, Eldritch Stone shield
  duration, Black Hole active Entropic Wasting, and Quantum Tunnelling shield
  duration.
- **Artifacts (2):** Dream Smith's Hammer's nested `descCombat` stat line and
  Exoskeleton's live `exoskeleton_absorb` current-life value.

## Decisions and rules

- **D1 — nested-format artifact.** Exclude `T_DREAM_HAMMER:0` via
  `ARTIFACT_SLOT_EXCLUSIONS` with reason `nested_format_artifact` and source
  `dream-smith.lua:109-116; Object.lua:832,854`; it is the inner `descCombat`
  `%d%% %s` stat line (`120% Wil`) inside the outer `%s`, with no top-level
  placeholder. The main damage slot `T_DREAM_HAMMER:4` is already `ok`
  `{{ctwd|140|210}}`. Raw record stays private.
- **D2 — runtime-state artifact.** Exclude `T_EXOSKELETON:0` with reason
  `runtime_state_artifact` and source `gadgets.lua:130-146`; the first `%d` in
  `Current exoskeleton life: %d/%d` is live `self.exoskeleton_absorb or 0`
  (spent shield life), not a scaling formula. Description is unchanged except
  no placeholder; pagegen strictness is not weakened.
- **D3 — Gesture of Guarding variable text.** `T_GESTURE_OF_GUARDING:0` uses
  variable text (e.g. `hand-damage-dependent`) plus note `trunc(getGuardPercent(t)
  * best free-hand combatDamage / 100)`; do not add a new `Best Free Hand Melee
  Damage` atom. Source `gestures.lua:20-40,262-267,301-306; Combat.lua:1687`.
- **D4 — no nested template for Psychic Lobotomy.** `T_PSYCHIC_LOBOTOMY:2`
  emits exact plain literal `combatLimit(combatTalentMindDamage(t, 10, 50), 50,
  0, 0, 34.7, 34.7)` using engine helper notation (display `%d` truncates),
  following the phase-6 D3 no-nested-template rule; do not put `{{ctmd}}`
  inside `{{cl}}`'s x parameter.
- **D5 — base literal + note extension.** `T_SLEEP:3` emits base literal `20`
  plus a note for the `T_SANDMAN`-known reduction `20 - combatTalentLimit(
  `T_SANDMAN, 12, 4, 10)`; `T_FRAGMENTATION_SHOT:4` emits base literal `20` plus
  a note for active Aim/Trueshot mark-chance modifiers. Notes stay outside
  `desc=`, following the phase-7 `T_SLUMBER:2` precedent.
- **D6 — exact floor spelling for Deploy Turret.** `T_DEPLOY_TURRET:1` emits
  `5 + floor({{ctstmd|5|50}})` from `getFlameArmor` (`turrets.lua:40,42,76,82`);
  the cached page's omission of `floor` is not followed.
- **D7 — Polarization latent attrs are static zero.** No shipped setter for
  `positive_at_rest`/`negative_at_rest` exists in base plus the four DLC trees;
  `energies.lua:122-125` reads `(attr or 0)`, so `T_POLARIZATION:0/1` emit
  static literal `0` (same latent-default precedent as phase-7
  `T_OBLITERATING_SMASH:0`).
- **Existing symbols/contracts.** Reuse `Character Level`, `Raw Talent Level`,
  `Max Life`, `Willpower`, `Cunning`, `Resilience`, `Gloom` xexpr atom, and
  existing template parameter order; no new wiki template. `T_TIDAL_WAVE:0`
  needs an exact-id reviewed-correlated observation carrier guard (like
  `T_SLIME_ROOTS:1`, but carrier-shaped). `T_GLOOM:2` extends `GLOOM_X_SLOTS`
  only, preserving `T_SANCTUARY:1` and failing closed elsewhere. Exact-only
  guards and notes-outside-`desc=` apply throughout.

## Per-slot triage

Rows marked `D1`–`D7` or with a "verify" caveat need the card's source-read
confirmation. All other formulas below were read from the cited talent/helper
source; the source column is a starting point, not a claim that the whole
formula lives on one line.

| Talent | Slot | Status / reason | Class | Card | Source (file:line) | Deterministic route | Decision / caveat |
| --- | ---: | --- | --- | --- | --- | --- | --- |
| `T_BLOOD_BOIL` | `0` | no_annotation / assumed_static | STATIC_LITERAL | P8-1 | `game/modules/tome/data/talents/corruptions/blood.lua:128,159-161` | Literal `10`; radius function returns 10; `%d` display. |  |
| `T_CALL_OF_THE_MAUSOLEUM` | `1` | no_annotation / expression_unverified | CARRIER | P8-3 | `game/modules/tome/data/talents/spells/master-of-flesh.lua:134,242` | Carrier `max(1, Character Level + {{cs\|Talent Level\|-6\|0.9\|2\|5}})`; `%d` display. | Reuse approved `Character Level` label and the `T_CALL_OF_THE_CRYPT:1` shape; inner `getLevel` floors. |
| `T_CAUSTIC_MIRE` | `0` | no_annotation / assumed_static | STATIC_LITERAL | P8-1 | `game/modules/tome/data/talents/spells/acid-alchemy.lua:85,116-120` | Literal `3`; radius function returns 3; `%d` display. |  |
| `T_CHARGED_SHIELD` | `0` | no_annotation / assumed_static | STATIC_LITERAL | P8-1 | `game/modules/tome/data/talents/psionic/absorption.lua:26-28,319-320,325` | Literal `40`; `getEfficiency` returns 0.4, displayed `* 100`; `%d%%`. |  |
| `T_CORONA` | `1` | no_annotation / assumed_static | STATIC_LITERAL | P8-1 | `game/modules/tome/data/talents/celestial/eclipse.lua:76,129,133` | Literal `6`; `range = 6` via `getTalentRange`; `%d`. |  |
| `T_CRUSADE` | `3` | no_annotation / ambiguous_call | STATIC_LITERAL | P8-1 | `game/modules/tome/data/talents/celestial/guardian.lua:198,223-227` | Literal `1`; `getDebuff` returns 1; `%d`. | Recorded `ambiguous_call` is stale; source is a direct constant. |
| `T_DARK_WHISPERS` | `0` | no_annotation / assumed_static | STATIC_LITERAL | P8-1 | `game/addons/tome-cults/tome-cults/data/talents/demented/madness.lua:31,61-65` | Literal `3`; `radius = function() return 3 end`; `%d`. |  |
| `T_DEFLECTION` | `3` | no_annotation / assumed_static | VARIABLE | P8-5 | `game/modules/tome/data/talents/cursed/force-of-will.lua:226-234` | Variable text e.g. `character-dependent`; note current `self.combat_critical_power or 0` includes this talent's passive `combat_critical_power`; `%d%%`. | Character/gear/state-dependent critical power; baseline 0 is not a constant. |
| `T_DIG` | `1` | no_annotation / assumed_static | STATIC_LITERAL | P8-1 | `game/modules/tome/data/talents/spells/earth.lua:31,71-75` | Literal `10`; `range = 10` via `getTalentRange`; `%d`. |  |
| `T_DRAKE-INFUSED_BLOOD` | `5` | no_annotation / assumed_static | VARIABLE | P8-5 | `game/addons/tome-cults/tome-cults/data/talents/misc/races.lua:238-245,273-275,296` | Variable text e.g. `kill-count-dependent`; note `self.krog_kills or 0`, incremented on qualifying kills and reset to 0 when changing aspect; `%d`. | Kill-count state; baseline 0 has no kills. |
| `T_DREAM_HAMMER` | `0` | no_annotation / assumed_static | ARTIFACT | P8-7 | `game/modules/tome/data/talents/psionic/dream-smith.lua:109-116; game/modules/tome/class/Object.lua:832,854` | Exclude exact slot via `ARTIFACT_SLOT_EXCLUSIONS` with reason `nested_format_artifact`; do not emit a formula. | D1: inner `descCombat` `%d%% %s` stat line (`120% Wil`) inside outer `%s`; no top-level placeholder. Main damage slot `:4` is already `ok` `{{ctwd\|140\|210}}`. Raw record stays private. |
| `T_DUAL_WEAPON_DEFENSE` | `3` | no_annotation / assumed_static | VARIABLE | P8-5 | `game/modules/tome/data/talents/techniques/dualweapon.lua:59-66,88; game/modules/tome/class/interface/Combat.lua:1844-1868,2626-2641` | Variable text e.g. `equipment-dependent`; note `getDamageChange(self,t)` depends on an equipped offhand weapon and its damage/offhand multipliers, 0 without a suitable dual-wield weapon; `%d`. | Equipment-dependent; baseline 0 has no suitable offhand. |
| `T_DUCK_AND_DODGE` | `1` | no_annotation / assumed_static | STATIC_LITERAL | P8-1 | `game/modules/tome/data/talents/misc/races.lua:605,614,617-618` | Literal `50`; `getEvasionChance` returns 50; `%d%%`. |  |
| `T_EXOSKELETON` | `0` | no_annotation / assumed_static | ARTIFACT | P8-7 | `game/addons/tome-orcs/tome-orcs/data/talents/steam/gadgets.lua:130-146` | Exclude exact slot via `ARTIFACT_SLOT_EXCLUSIONS` with reason `runtime_state_artifact`; do not emit a formula. | D2: first `%d` in `Current exoskeleton life: %d/%d` is live `self.exoskeleton_absorb or 0` (spent shield life), not scaling; baseline 0; desc unchanged except no placeholder; pagegen strictness preserved. |
| `T_FEARSCAPE_SHIFT` | `3` | no_annotation / expression_unverified | LITERAL | P8-2 | `game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/talents/corruptions/fearfire.lua:38,84-87` | Literal `min(10, floor(7.5 + Raw Talent Level / 2))`; `%d` display. | Uses `getTalentLevelRaw`; reuse existing `Raw Talent Level` label. |
| `T_FLARE` | `1` | no_annotation / assumed_static | STATIC_LITERAL | P8-1 | `game/modules/tome/data/talents/techniques/marksmanship.lua:82,112-118` | Literal `2`; radius function returns 2; `%d`. |  |
| `T_GESTURE_OF_GUARDING` | `0` | no_annotation / expression_unverified | VARIABLE | P8-5 | `game/modules/tome/data/talents/cursed/gestures.lua:20-40,262-267,301-306; game/modules/tome/class/interface/Combat.lua:1687` | Variable text e.g. `hand-damage-dependent`; note exact `trunc(getGuardPercent(t) * best free-hand combatDamage / 100)` with `getGuardPercent = combatTalentLimit(t,80,25,45)`; `%d`. | D3: do not add a new `Best Free Hand Melee Damage` atom; use variable text + preserved note (main/offhand free or mindstar hand picks max combatDamage). |
| `T_GRAVITY_WELL` | `0` | no_annotation / assumed_static | STATIC_LITERAL | P8-1 | `game/modules/tome/data/talents/chronomancy/gravity.lua:233,264,267` | Literal `4`; radius function returns 4; `%d`. |  |
| `T_ICE_WALL` | `0` | no_annotation / expression_unverified | LITERAL | P8-2 | `game/modules/tome/data/talents/gifts/cold-drake.lua:137,200-205` | Literal `3 + floor(Talent Level / 2) * 2`; `%d` display. | Info line evaluates the formula directly, not `getLength`; cached page `(3 + Talent Level)` is stale. |
| `T_ILLUMINATION` | `0` | no_annotation / ambiguous_composition | CARRIER | P8-3 | `game/modules/tome/data/talents/celestial/radiance.lua:171,179-184` | Carrier `ceil(15 + {{ctspd\|1\|100}})`; `%d` display. | Cached page omits outer `ceil`; source uses `math.ceil` over the sum. |
| `T_KINETIC_SHIELD` | `0` | no_annotation / assumed_static | STATIC_LITERAL | P8-1 | `game/modules/tome/data/talents/psionic/absorption.lua:26-28,187-195` | Literal `40`; `getEfficiency` returns 0.4, displayed `* 100`; `%d%%`. |  |
| `T_LIGHTNING_WEB` | `0` | no_annotation / assumed_static | STATIC_LITERAL | P8-1 | `game/addons/tome-orcs/tome-orcs/data/talents/steam/magnetism.lua:272,298-307` | Literal `4`; `getDuration = 4`; `%d`. |  |
| `T_MATERIALIZE_BARRIER` | `0` | no_annotation / assumed_static | STATIC_LITERAL | P8-1 | `game/modules/tome/data/talents/chronomancy/matter.lua:171,251-258` | Literal `3`; `getLength = 3`; `%d`. |  |
| `T_MIND_BLAST` | `0` | no_annotation / assumed_static | STATIC_LITERAL | P8-1 | `game/modules/tome/data/talents/celestial/twilight.lua:164,183-187` | Literal `10`; radius function returns 10; `%d`. |  |
| `T_MINOTAUR` | `0` | no_annotation / expression_unverified | CARRIER | P8-3 | `game/modules/tome/data/talents/gifts/summon-melee.lua:339,411-417; game/modules/tome/data/talents/gifts/summon-augmentation.lua:135` | Carrier `floor({{cs\|Talent Level\|2\|0\|7\|5}}) + Resilience`; `%d` display. | Reuse documented `Resilience` symbol; unknown Resilience resolves through `incDur`; do not inline `-1`. |
| `T_NEBULA_SPEAR` | `1` | no_annotation / assumed_static | STATIC_LITERAL | P8-1 | `game/addons/tome-orcs/tome-orcs/data/talents/celestial/void.lua:28,100-104` | Literal `4`; radius function returns 4; `%d`. |  |
| `T_PREDATOR` | `3` | no_annotation / transform_unsupported | CARRIER | P8-3 | `game/modules/tome/data/talents/cursed/predator.lua:33,35,57` | Carrier `{{cts\|0.09\|0.6}} * 50`; `%d` display. | `50` is explicit `getTypeKillMax` constant; normalize cached comma decimals. |
| `T_PSIONIC_DISRUPTION` | `1` | no_annotation / assumed_static | STATIC_LITERAL | P8-1 | `game/addons/tome-possessors/data/talents/psionic/battle-psionics.lua:78,140` | Literal `5`; `getDur` returns 5; `%d`. |  |
| `T_PSYCHIC_LOBOTOMY` | `2` | needs_manual / unverified_x | LITERAL | P8-4 | `game/modules/tome/data/talents/psionic/psychic-assault.lua:75,77,104,108` | Literal `combatLimit(combatTalentMindDamage(t, 10, 50), 50, 0, 0, 34.7, 34.7)`; `%d` display truncates. | D4: exact plain-literal helper notation; do not nest `{{ctmd}}` inside `{{cl}}` x (phase-6 D3); correlated `combatLimit` with unstable x needs exact-id reviewed-correlated guard. |
| `T_REABSORB` | `2` | no_annotation / assumed_static | STATIC_LITERAL | P8-1 | `game/modules/tome/data/talents/gifts/ooze.lua:158,169` | Literal `3`; radius literal; `%d`. |  |
| `T_REACTIVE_ARMOR` | `2` | no_annotation / assumed_static | STATIC_LITERAL | P8-1 | `game/addons/tome-orcs/tome-orcs/data/talents/steam/demolition.lua:116,144,146,150` | Literal `25`; `getMult` returns 25; `%d%%`. |  |
| `T_REALITY_FRACTURE` | `3` | no_annotation / assumed_static | STATIC_LITERAL | P8-1 | `game/addons/tome-cults/tome-cults/data/talents/demented/rift.lua:35,184,188-189` | Literal `3`; `getNb` returns 3; `%d`. | Source comment `3.3 with the proc` is proc-inclusive, not this slot; do not annotate `3.3`. |
| `T_RETCH` | `0` | no_annotation / assumed_static | STATIC_LITERAL | P8-1 | `game/modules/tome/data/talents/undeads/ghoul.lua:108,132,136` | Literal `10`; `getduration` returns 10; `%d`. |  |
| `T_SAVAGE_HUNTER` | `1` | no_annotation / assumed_static | STATIC_LITERAL | P8-1 | `game/modules/tome/data/talents/cursed/predator.lua:70,242; game/engines/default/engine/interface/ActorTalents.lua:1056-1060` | Literal `4`; radius field 4 through `getTalentRadius`; `%d`. |  |
| `T_SLAM` | `1` | no_annotation / assumed_static | STATIC_LITERAL | P8-1 | `game/modules/tome/data/talents/cursed/rampage.lua:159-160,217,219-220` | Literal `2`; `getStunDuration` returns 2; `%d`. |  |
| `T_SLASH` | `3` | no_annotation / assumed_static | STATIC_LITERAL | P8-1 | `game/modules/tome/data/talents/cursed/slaughter.lua:42-44,74-81` | Literal `15`; `getWoundDuration` returns 15; `%d`. |  |
| `T_SLEEP` | `3` | no_annotation / assumed_static | STATIC_LITERAL | P8-4 | `game/modules/tome/data/talents/psionic/dreaming.lua:34-39,93,97; game/modules/tome/data/talents/psionic/slumber.lua:108` | Literal base `20` + note: when `T_SANDMAN` is known, value is `20 - combatTalentLimit(T_SANDMAN, 12, 4, 10)`; `%d%%` display. | D5: exact base+note outside `desc=`, following phase-7 `T_SLUMBER:2`; verify note wording/source ref. |
| `T_STONE_VINES` | `4` | no_annotation / ambiguous_composition | CARRIER | P8-3 | `game/modules/tome/data/talents/gifts/earthen-vines.lua:30,31,52,66-74` | Carrier `floor({{cts\|4.5\|6.5}}) + 4`; `%d` display. | Cached page has stale `{{cts\|5\|9}}`; exact source adds 4 outside the floor. |
| `T_TERMINUS` | `1` | no_annotation / assumed_static | STATIC_LITERAL | P8-1 | `game/addons/tome-cults/tome-cults/data/talents/demented/chronophage.lua:180,222,225` | Literal `10`; radius literal; `%d`. |  |
| `T_THERMAL_SHIELD` | `0` | no_annotation / assumed_static | STATIC_LITERAL | P8-1 | `game/modules/tome/data/talents/psionic/absorption.lua:26-28,254,260` | Literal `40`; `getEfficiency` returns 0.4, displayed `* 100`; `%d%%`. |  |
| `T_TIDAL_WAVE` | `0` | unsupported / no wiki template for observation getTalentRadius | CARRIER | P8-4 | `game/modules/tome/data/talents/spells/water.lua:127-129,134,155-163; game/engines/default/engine/interface/ActorTalents.lua:1056-1059` | Carrier `1 + 0.5 * (3 + {{ctspd\|5\|5}})`; `%d` display. | Correlated `getTalentRadius` observation; exact-id reviewed-correlated carrier guard needed. Radius is `1 + 0.5 * getDuration`; `getDuration = 3 + combatTalentSpellDamage(t,5,5)`. |
| `T_TRANSCENDENT_ELECTROKINESIS` | `0` | no_annotation / assumed_static | STATIC_LITERAL | P8-1 | `game/modules/tome/data/talents/psionic/charged-mastery.lua:31,44,53` | Literal `5`; `getDuration` returns 5; `%d`. |  |
| `T_TRANSCENDENT_PYROKINESIS` | `0` | no_annotation / assumed_static | STATIC_LITERAL | P8-1 | `game/modules/tome/data/talents/psionic/thermal-mastery.lua:31,44,53` | Literal `5`; `getDuration` returns 5; `%d`. |  |
| `T_TYRANT` | `2` | no_annotation / assumed_static | STATIC_LITERAL | P8-1 | `game/modules/tome/data/talents/cursed/fears.lua:247,254` | Literal `2`; `%d` display. | Cached page is an older Tyrant revision; update/verify description later, not this slot. |
| `T_WARDEN_S_FOCUS` | `0` | no_annotation / assumed_static | STATIC_LITERAL | P8-1 | `game/modules/tome/data/talents/chronomancy/guardian.lua:179,204,207-209` | Literal `120`; source `1.2 * 100`; `%d%%` display. |  |
| `T_WAR_HOUND` | `3` | no_annotation / assumed_static | STATIC_LITERAL | P8-1 | `game/modules/tome/data/talents/gifts/summon-melee.lua:111-118,176,181` | Literal `15`; `incStats(...).con = 15`; `%d` display. |  |
| `T_BONEYARD` | `0` | no_annotation / assumed_static | STATIC_LITERAL | P8-1 | `game/modules/tome/data/talents/spells/eradication.lua:28,32,54,64,68` | Literal `5`; radius field 5 through `getTalentRadius`; `%d`. |  |
| `T_CELESTIAL_SURGE` | `0` | no_annotation / assumed_static | STATIC_LITERAL | P8-1 | `game/modules/tome/data/talents/celestial/circles.lua:183,211,215` | Literal `50`; `getSlow` returns 50; `%d%%`. |  |
| `T_CORPSE_EXPLOSION` | `2` | no_annotation / assumed_static | STATIC_LITERAL | P8-1 | `game/modules/tome/data/talents/spells/master-of-flesh.lua:255,267,272` | Literal `2`; radius field 2 through `getTalentRadius`; `%d`. |  |
| `T_DEPLOY_TURRET` | `1` | no_annotation / ambiguous_composition | CARRIER | P8-4 | `game/addons/tome-orcs/tome-orcs/data/talents/steam/turrets.lua:40,42,76,82; game/addons/tome-orcs/tome-orcs/superload/mod/class/interface/Combat.lua:100-105` | Carrier `5 + floor({{ctstmd\|5\|50}})`; `%d` display. | D6: source `getFlameArmor` includes `math.floor`; cached page omits it; keep exact floor. Disambiguated from `getStatBonus` by `+5` and floor. |
| `T_ELDRITCH_INFUSION` | `3` | no_annotation / assumed_static | VARIABLE | P8-5 | `game/modules/tome/data/talents/spells/eldritch-shield.lua:77-85,110-111,121,124` | Variable text e.g. `shield-tier-dependent`; note current bonus = `combatTalentScale(t,5,10) * (main shield material_level + 0.5 * offhand material_level)`, 0 with no shields; `%d`. | Equipment/shield-tier state; baseline no shields is 0. |
| `T_ELDRITCH_STONE` | `0` | no_annotation / assumed_static | VARIABLE | P8-5 | `game/modules/tome/data/talents/gifts/earthen-power.lua:107,119,122,127; game/modules/tome/class/Actor.lua:8423-8425` | Variable text e.g. `a shield-duration-dependent number of`; note `getShieldDuration(7) = 7 + shield_dur`; `%d`. | Helper verified `duration + (shield_dur or 0)`; same precedent as T_NULLMAIL:2 / Barrier / Bone Armour / Shed Skin. |
| `T_FIERY_TORMENT` | `1` | no_annotation / assumed_static | STATIC_LITERAL | P8-1 | `game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/talents/corruptions/torture.lua:164,181-190` | Literal `5`; `getDur` returns 5; `%d`. |  |
| `T_FRAGMENTATION_SHOT` | `4` | no_annotation / assumed_static | STATIC_LITERAL | P8-4 | `game/modules/tome/data/talents/techniques/archery.lua:294-301,315-324; game/modules/tome/data/talents/techniques/marksmanship.lua:134; game/modules/tome/data/talents/techniques/sniper.lua:166` | Literal base `20` + note: active Aim adds `getMarkChance(T_AIM)`, active Trueshot adds `chance * getMarkChance(T_TRUESHOT) / 100`; `%d%%` display. | D5: exact base+note outside `desc=`, following T_SLUMBER:2; baseline without Aim/Trueshot is 20; active modifiers stay in note. |
| `T_HATEFUL_WHISPER` | `4` | no_annotation / expression_unverified | LITERAL | P8-2 | `game/modules/tome/data/talents/cursed/punishments.lua:94-96,132-142` | Literal `min(40, 15 * sqrt(Talent Level))`; `%d%%` display. | Effective Talent Level; no floor before format. |
| `T_LIVING_LIGHTNING` | `3` | no_annotation / assumed_static | LITERAL | P8-2 | `game/modules/tome/data/talents/spells/energy-alchemy.lua:203-213` | Literal `Max Life * 0.2`; `%d` display. | Reuse approved `Max Life` atom; discovery max_life=400 gives token 80; fail closed if max_life is missing. |
| `T_METATEMPORAL_SPINNER` | `4` | no_annotation / expression_unverified | LITERAL | P8-2 | `game/addons/tome-orcs/tome-orcs/data/talents/spells/occult-technomancy.lua:37,105-114` | Literal `100 * sqrt(Talent Level / 5) / 1.5`; `%d%%` display. | Same exact shape as T_PSYSHOT:0 / phase-7 sqrt literal. |
| `T_SPATIAL_TETHER` | `1` | no_annotation / assumed_static | STATIC_LITERAL | P8-1 | `game/modules/tome/data/talents/chronomancy/spacetime-folding.lua:259,384-392` | Literal `15`; `getChance` returns 15; `%d%%`. |  |
| `T_TENDRILS_ERUPTION` | `3` | no_annotation / assumed_static | STATIC_LITERAL | P8-1 | `game/addons/tome-cults/tome-cults/data/talents/demented/tentacles.lua:186,227-235` | Literal `20`; `getInsanity` returns 20; `%d`. |  |
| `T_BLACK_HOLE` | `5` | no_annotation / assumed_static | VARIABLE | P8-5 | `game/addons/tome-cults/tome-cults/data/talents/demented/entropy.lua:217,219-233` | Variable text e.g. `entropy-dependent`; note active Entropic Wasting `(eff.power * eff.dur) * combatTalentScale(t,5,15) / 100`, else 0; `%d`. | Runtime effect fields have no stable wiki atom; baseline 0 has no active effect. |
| `T_DREAD` | `0` | no_annotation / expression_unverified | CARRIER | P8-3 | `game/modules/tome/data/talents/spells/dreadmaster.lua:122,156-165; game/modules/tome/data/talents.lua:92-94` | Carrier `max(1, Character Level + {{cs\|Talent Level\|-6\|0.9\|2\|5}})`; `%d` display. | Reuse `Character Level` label and T_CALL_OF_THE_CRYPT:1 shape; `_getLevel` reverse-argument wrapper, `getLevel` inner floor. |
| `T_HALO_OF_RUIN` | `0` | no_annotation / assumed_static | STATIC_LITERAL | P8-1 | `game/addons/tome-cults/tome-cults/data/talents/demented/nether.lua:302,317-323` | Literal `2`; `getCrit` returns 2; `%d%%`. |  |
| `T_HEAVY_WEAPONS` | `0` | no_annotation / assumed_static | STATIC_LITERAL | P8-1 | `game/addons/tome-orcs/tome-orcs/data/talents/steam/heavy-weapons.lua:34,64-81` | Literal `5`; `getNb` returns 5; `%d`. |  |
| `T_UPGRADE` | `2` | no_annotation / expression_unverified | CARRIER | P8-3 | `game/addons/tome-orcs/tome-orcs/data/talents/steam/turrets.lua:717,727-734` | Carrier `100 + 3 * floor({{cts\|20\|100}})`; `%d%%` display. | Keep inner floor; do not simplify to endpoint-only cts. |
| `T_EXPLOSIVE_SHOT` | `12` | no_annotation / ambiguous_call | CARRIER | P8-3 | `game/modules/tome/data/talents/techniques/munitions.lua:302,379-393` | Carrier `{{ctl\|4\|1\|2.5}}`; `%d` display. | Source has no floor; display truncates; emit lowercase template. |
| `T_AUGMENTATION` | `1` | no_annotation / expression_unverified | CARRIER | P8-3 | `game/modules/tome/data/talents/psionic/psi-fighting.lua:78,81-82,104-110` | Carrier `ceil({{cts\|0.1\|0.3}} * Willpower)`; `%d` display. | Use existing `Willpower` stat label; source uses `math.ceil`. |
| `T_AUGMENTATION` | `2` | no_annotation / expression_unverified | CARRIER | P8-3 | `game/modules/tome/data/talents/psionic/psi-fighting.lua:78,81-82,104-110` | Carrier `ceil({{cts\|0.1\|0.3}} * Cunning)`; `%d` display. | Use existing `Cunning` stat label; source uses `math.ceil`. |
| `T_DARK_VISION` | `0` | no_annotation / assumed_static | STATIC_LITERAL | P8-1 | `game/modules/tome/data/talents/cursed/darkness.lua:364,372,375-376` | Literal `10`; range field 10 through `getTalentRange`; `%d`. |  |
| `T_DARK_VISION` | `2` | needs_manual / no_source_candidate | CARRIER | P8-3 | `game/modules/tome/data/talents/cursed/darkness.lua:140-153,374-376` | Carrier `floor({{cs\|Raw Talent Level of Creeping Darkness + Raw Talent Level of Dark Vision + Raw Talent Level of Dark Torrent + Raw Talent Level of Dark Tendrils\|5\|1\|40\|20}})`; `%d%%` display. | Reuse exact T_DARK_TORRENT:1 / T_DARK_TENDRILS:2 fragment; verify negative raw-0 truncation/floor handling. |
| `T_DECAYING_GROUNDS` | `0` | no_annotation / assumed_static | STATIC_LITERAL | P8-1 | `game/addons/tome-cults/tome-cults/data/talents/demented/scourge-drake.lua:80,101-103` | Literal `5`; `getDuration` returns 5; `%d`. |  |
| `T_DECAYING_GROUNDS` | `1` | no_annotation / expression_unverified | CARRIER | P8-3 | `game/addons/tome-cults/tome-cults/data/talents/demented/scourge-drake.lua:79,100-103; game/modules/tome/data/talents.lua:100-142` | Carrier `max({{ctspd\|15\|40}}, {{ctmd\|15\|40}})`; `%0.2f` display. | damDesc is identity on the discovery grid; reuse phase-6/7 max damage carrier. |
| `T_EXPLOSION_EXPERT` | `1` | no_annotation / assumed_static | STATIC_LITERAL | P8-1 | `game/modules/tome/data/talents/spells/explosives.lua:186-187,197` | Literal `0`; `%d%%` display. | `log10(1)=0`; denominator `6-min(raw,5)` is positive. |
| `T_EXPLOSION_EXPERT` | `2` | no_annotation / expression_unverified | CARRIER | P8-4 | `game/modules/tome/data/talents/spells/explosives.lua:177,179,186-191,193-198` | Carrier `100 * log10((2 * max(1, floor({{cts\|2\|6\|raw}})) + 1)^1.94) / (6 - min(Raw Talent Level, 5))`; `%d%%` display. | Uses documented raw form `{{cts\|2\|6\|raw}}`; inner getRadius floors/max1; verify tokens across raw contexts. |
| `T_GLOOM` | `1` | no_annotation / assumed_static | STATIC_LITERAL | P8-1 | `game/modules/tome/data/talents/cursed/gloom.lua:45-47,122,127` | Literal `3`; `getDuration` returns 3; `%d`. |  |
| `T_GLOOM` | `2` | needs_manual / no_source_candidate | CARRIER | P8-6 | `game/modules/tome/data/talents/cursed/gloom.lua:29-31,44,123,127` | Extend `GLOOM_X_SLOTS` for existing `{{cs\|(Total Talent Levels in {{c\|Gloom}} category)\|1\|1\|40\|20\|0.7}}`; `%d` display. | Gloom helper atom extension: no new template; preserve `T_SANCTUARY:1`; verify all four Gloom reference contexts + fail-closed unknown slots. |
| `T_HIDEOUS_VISIONS` | `0` | no_annotation / assumed_static | STATIC_LITERAL | P8-1 | `game/addons/tome-cults/tome-cults/data/talents/demented/madness.lua:75,154,157-159` | Literal `10`; `getChance` returns 10; `%d%%`. |  |
| `T_HIDEOUS_VISIONS` | `1` | no_annotation / assumed_static | STATIC_LITERAL | P8-1 | `game/addons/tome-cults/tome-cults/data/talents/demented/madness.lua:76,155,157-159` | Literal `3`; `getDuration` returns 3; `%d`. |  |
| `T_MASS_HYSTERIA` | `0` | no_annotation / assumed_static | STATIC_LITERAL | P8-1 | `game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/talents/corruptions/oppression.lua:117-119,130,146` | Literal `1`; `getPowerBonus` returns 1; `%d%%`. | Source displays 1 despite prose wording. |
| `T_MASS_HYSTERIA` | `1` | no_annotation / assumed_static | STATIC_LITERAL | P8-1 | `game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/talents/corruptions/oppression.lua:114-116,129,146` | Literal `10`; `getDurationBonus` returns 10; `%d`. |  |
| `T_MASTER_MARKSMAN` | `0` | no_annotation / expression_unverified | LITERAL | P8-2 | `game/modules/tome/data/talents/techniques/marksmanship.lua:33,46,49-52` | Literal `100 * sqrt(Talent Level / 5) / 1.5`; `%d%%` display. | Same exact shape as `T_PSYSHOT:0` / phase-7 sqrt literal. |
| `T_MASTER_MARKSMAN` | `2` | no_annotation / assumed_static | STATIC_LITERAL | P8-1 | `game/modules/tome/data/talents/techniques/marksmanship.lua:40-43,48,50-52` | Literal `15`; `getChance` returns 15; `%d%%`. |  |
| `T_POLARIZATION` | `0` | no_annotation / assumed_static | STATIC_LITERAL | P8-1 | `game/addons/tome-orcs/tome-orcs/data/talents/celestial/energies.lua:122-125; game/modules/tome/class/Actor.lua:577-586` | Literal `0`; `%d` display. | D7: no shipped setter for `positive_at_rest` in base+four DLCs; source reads `(attr or 0)`; same latent-default precedent as phase-7 `T_OBLITERATING_SMASH:0`. |
| `T_POLARIZATION` | `1` | no_annotation / assumed_static | STATIC_LITERAL | P8-1 | `game/addons/tome-orcs/tome-orcs/data/talents/celestial/energies.lua:122-125; game/modules/tome/class/Actor.lua:577-586` | Literal `0`; `%d` display. | D7: no shipped setter for `negative_at_rest` in base+four DLCs; source reads `(attr or 0)`. |
| `T_QUANTUM_TUNNELLING` | `0` | no_annotation / assumed_static | STATIC_LITERAL | P8-1 | `game/addons/tome-cults/tome-cults/data/talents/demented/rift.lua:201,252,255-257` | Literal `10`; range field 10 through `getTalentRange`; `%d`. |  |
| `T_QUANTUM_TUNNELLING` | `1` | no_annotation / assumed_static | VARIABLE | P8-5 | `game/addons/tome-cults/tome-cults/data/talents/demented/rift.lua:203,253,255-257; game/modules/tome/class/Actor.lua:8423-8425` | Variable text e.g. `a shield-duration-dependent number of`; note `getShieldDuration(4) = 4 + shield_dur`; `%d`. | Same shield-duration precedent as phase-7 T_NULLMAIL:2. |

## Measuring the cohort

Use the frozen `ts5-f6/combined-full` rows with `source_root=ts5-f6/overlay`
and the snippet in [`phase8-plan.md`](phase8-plan.md) under "Measurement
path"; pagegen over the 75 ids in `fixtures/cohort-v4.json` is the cohort
metric. No engine rerun is needed. Target final combined state: `75/75` cohort
pages, `1359/1488` all-talent pagegen, `3765` slots = `3238 ok / 249
no_annotation / 29 needs_manual / 9 unsupported / 202 literal / 38 variable`.
Remaining gaps after phase 8: `78` mapped failing pages / `215` blocking slots
and `51` unmapped failing talents; publication still waits on `Template:Trap`
and a separate wiki-edit decision. Base projection is measured again at
closeout.

## P8-1 outcome (2026-12-17)

50 static literals emitted with exact-id guards. `T_CRUSADE:3` accepts its
stale raw `ambiguous_call` reason through a per-row `from_reason`
(`game/modules/tome/data/talents/celestial/guardian.lua:198,223-227`); the
other 49 rows keep the `assumed_static` guard. D7 proof: no shipped setter for
`positive_at_rest`/`negative_at_rest` in base + four DLC trees;
`energies.lua:122-125` reads `(attr or 0)` and `Actor.lua:577-586` only reads
the attrs. Projection: `literal 143->193`, `no_annotation 330->280`, other
buckets unchanged; cohort `0/75->41/75`; all pagegen `1284->1325/1488`.

## P8-2 outcome (2026-12-17)

6 exact plain literals emitted with exact-id/reason guards
(`expression_unverified`/`no_transform_fit` for five; `assumed_static` for
`T_LIVING_LIGHTNING:3`, whose `Max Life * 0.2` literal also requires the
discovery evidence token/argument `80` from `max_life=400` and fails closed
when it is missing or inconsistent;
`game/modules/tome/data/talents/spells/energy-alchemy.lua:203-213`). Projection:
`literal 193->199`, `no_annotation 280->274`, other buckets unchanged; cohort
`41/75->47/75`; all pagegen `1325->1331/1488`.

## P8-5 outcome (2026-12-17)

8 state/equipment variable-text rows emitted with exact-id/reason guards.
`T_GESTURE_OF_GUARDING:0` accepts the frozen row's actual `no_transform_fit`
reason (plus triage's `expression_unverified`) and D3 route: variable text
`hand-damage-dependent` + note with `trunc(getGuardPercent(t) * best free-hand
combatDamage / 100)` and `getGuardPercent = combatTalentLimit(t,80,25,45)`, no
new atom (`gestures.lua:20-40,262-267,301-306; Combat.lua:1687`). Shield rows
use `getShieldDuration(7) = 7 + shield_dur` and `getShieldDuration(4) = 4 +
shield_dur` (`Actor.lua:8423-8425`). Projection: `variable 30->38`,
`no_annotation 259->251`, other buckets unchanged; cohort `64/75->72/75`; all
pagegen `1348->1356/1488`.

## P8-3 outcome (2026-12-17)

12 routine existing-template carriers emitted with exact-id/reason guards;
expression rows accept both rendered `expression_unverified` and raw
`no_transform_fit` spellings. `T_DARK_VISION:2` uses the reviewed-correlated
four-raw-level `cs` guard (`darkness.lua:140-153,374-376`);
`T_CALL_OF_THE_MAUSOLEUM:1` and `T_DREAD:0` reuse the
`T_CALL_OF_THE_CRYPT:1` shape; `T_MINOTAUR:0` keeps `Resilience`
(`summon-augmentation.lua:135`); `T_PREDATOR:3` keeps `* 50`;
`T_UPGRADE:2` keeps the inner `floor`; `T_DECAYING_GROUNDS:1` reuses
`max(ctspd, ctmd)`. Projection: `ok 3222->3234`, `no_annotation 274->263`,
`needs_manual 32->31`, other buckets unchanged; cohort `47/75->58/75`; all
pagegen `1331->1342/1488`.

## P8-4 outcome (2026-12-17)

6 special/base+note/decision rows emitted. D4 `T_PSYCHIC_LOBOTOMY:2` plain
literal uses an exact-id reviewed-correlated guard for `combatLimit` with
unstable `x` (`psychic-assault.lua:75,77,104,108`). D5 `T_SLEEP:3` and
`T_FRAGMENTATION_SHOT:4` emit literal `20` with notes outside `desc=`,
following `T_SLUMBER:2`. `T_TIDAL_WAVE:0` uses an exact-id reviewed-correlated
carrier guard for observation `getTalentRadius` (`water.lua:127-129,134,155-163`;
`ActorTalents.lua:1056-1059`). D6 `T_DEPLOY_TURRET:1` keeps
`5 + floor({{ctstmd|5|50}})` (`turrets.lua:40,42,76,82`).
`T_EXPLOSION_EXPERT:2` uses `{{cts|2|6|raw}}` inside the log formula
(`explosives.lua:177,179,186-191,193-198`). Projection: `ok 3234->3237`,
`literal 199->202`, `no_annotation 263->259`, `needs_manual 31->30`,
`unsupported 10->9`; cohort `58/75->64/75`; all pagegen `1342->1348/1488`.

## P8-6 outcome (2026-12-17)

`GLOOM_X_SLOTS` extended only to include `T_GLOOM:2` for the existing
`{{cs|(Total Talent Levels in {{c|Gloom}} category)|1|1|40|20|0.7}}` atom
(`gloom.lua:29-31,44,123,127`); `T_SANCTUARY:1` preserved and unknown/missing
contexts fail closed. Projection: `ok 3237->3238`, `needs_manual 30->29`;
cohort `72/75->73/75`; all pagegen `1356->1357/1488`.

## P8-7 outcome (2026-12-17)

Exact artifact exclusions added to `ARTIFACT_SLOT_EXCLUSIONS`:
`T_DREAM_HAMMER:0` with reason `nested_format_artifact`
(`dream-smith.lua:109-116; Object.lua:832,854`) and `T_EXOSKELETON:0` with
reason `runtime_state_artifact` (`gadgets.lua:130-146`). Exported/declared
slots and `talents[tid]["slots"]` exclude both; pagegen missing-placeholder
strictness preserved; descriptions unchanged except no placeholder. Projection:
total slots `3767->3765`, `no_annotation 251->249`, other buckets unchanged;
cohort `73/75->75/75`; all pagegen `1357->1359/1488`.

## P8-8 outcome (2026-12-17)

Final combined projection over frozen `ts5-f6` `combined-full` rows with
`source_root=ts5-f6/overlay`: `3,765` slots = `3,238 ok / 249 no_annotation /
29 needs_manual / 9 unsupported / 202 literal / 38 variable`; cohort v4 pagegen
`75/75`; all-talent pagegen `1,359/1,488`. Base projection over
`base-full` with pinned `tome-1.7.6`: `2,676` slots = `2,306 ok / 168
no_annotation / 28 needs_manual / 9 unsupported / 140 literal / 25 variable`;
base pagegen `951/1,040`. Remaining gaps: 78 mapped failing pages / 215 blocking
slots and 51 unmapped failing talents. Tests: 611 run, 608 pass, 3 skip. Full
report: [`phase8-report.md`](phase8-report.md).
