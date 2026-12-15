# Phase 6 cohort-v2 triage

Status: complete, closed 2026-12-15; source triage plus closeout outcomes.
The original triage was read-only; the phase-6 cards then implemented its
routes. No wiki page, engine run, or tracked artifact was changed. Computed
from the final phase-5 artifacts under `backend/talent_scaling/.artifacts/ts5-f6/` and
the pinned source at `/home/glenn/code/t-engine4-worktrees/tome-1.7.6` plus the
installed 1.7.4 DLC trees under `/home/glenn/code/t-engine4/game/addons/`.

Cohort manifest: [`../fixtures/cohort-v2.json`](../fixtures/cohort-v2.json).
Selection: mapped pages failing pagegen in `ts5-f6/combined-export` with
exactly one blocking slot, sorted by total slots then `talent_id`, first 75.
This is the easiest-first batch, not a random sample.

## Baseline

The phase-5 end state is `1488` talents / `3769` slots, with `1134/1488`
talents assembling under pagegen and `75/75` in the original cohort. Cohort v2
adds `75` mapped pages that do not assemble yet:

| Measure | Value |
| --- | ---: |
| Cohort pages | 75 |
| Cohort slots | 157 (82 resolved + 75 blocking) |
| Cohort pagegen baseline | 0/75 |
| Blocking slots | 75 |
| Combined baseline buckets | 3178 ok / 472 no_annotation / 37 needs_manual / 13 unsupported / 57 literal / 12 variable |

Cohort blocking-slot reasons:

| Status / reason | Slots |
| --- | ---: |
| `no_annotation` / `assumed_static` | 39 |
| `no_annotation` / `expression_unverified` | 32 |
| `needs_manual` / `unverified_x` | 2 |
| `needs_manual` / `no_source_candidate` | 1 |
| `unsupported` / call arguments differ between discovery contexts | 1 |

## Work classification

Every blocking slot has one route. `STATIC_LITERAL` and `LITERAL` use the plain
literal channel; `CARRIER` uses the existing-template composite-fragment
channel; `VARIABLE` uses descriptive plain text + preserved note; `ARTIFACT` is
a technical nested-format exclusion, not a formula slot.

| Class | Slots | Work |
| --- | ---: | --- |
| `STATIC_LITERAL` | 29 | source-proven constants; emit plain literal |
| `LITERAL` | 10 | exact closed formulas; emit plain literal |
| `CARRIER` | 29 | exact formulas around existing wiki templates |
| `VARIABLE` | 6 | equipment/state-dependent values; descriptive text + note |
| `ARTIFACT` | 1 | nested `tformat` list level; exclude from declared slots |
| **Total** | **75** | |

Repeated causes:

- **Weapon mastery sqrt (4)**: `100 * sqrt(Talent Level / 5) / 1.5`
  (`bow.lua:27`, `skirmisher-slings.lua:26`, `gunner-training.lua:28`,
  `gadgets.lua:32`); same literal family as the phase-5 weapon masteries.
- **Cunning-to-Spellpower (2)**: `trunc(Cunning * cts(20,40,0.75) / 100)`
  (`magical-combat.lua:190`, `shadow-magic.lua:65`).
- **`max` damage helpers (3)**: `max(ctspd, ctmd)` in Augment Despair,
  Infectious Miasma, and Raze; composite `max` around two existing templates,
  not a new template.
- **Shield-duration modifier (3)**: Barrier, Bone Armour, and Shed Skin all
  display `getShieldDuration(base)` = `base + shield_dur`
  (`class/Actor.lua:8423-8425`); state-dependent, not static.
- **PM / Extension durations (2 plus PM carriers)**: Celerity and Time Dilation
  use the approved `max(1, ceil(floor(floor(inner) * PM) * Extension))` form;
  Time Skip has an inner `2 + ceil(cts(0.3,2.3))`; Turn Back the Clock and
  Weapon Folding use the existing `ctspd ... |PM` / PM multiplier convention.
- **Trap template extension (2)**: Disarming Trap and Gravitic Trap reuse
  `{{trap|25|100|Cun}}` / `{{trap|25|100|Mag}}` with their talent-local linear
  terms; no new template.
- **Berserker pair (2)**: both display `{{cs|0.07 * Str * Talent Level|5|0|40|35}}`;
  the Dex sibling slots are already `ok`.
- **Nested-format artifact (1)**: `T_AETHER_AVATAR:0` is the `%d` level inside
  the nested `getSpellsList` tformat passed as the outer `%s`; it has no
  top-level span and must not be forced into a guessed literal.

## Decisions

- **D1 (approved 2026-12-15)** — `T_TAKE_DOWN:1` uses the exact formula
  `floor({{ctpd|10|400}} * (1 + sqrt(Talent Level of Unarmed Mastery / 5) / 1.5))`
  with the approved **`Unarmed Mastery`** talent-level label (analogous to the
  approved `Character Level` label).
- **D2 (recommended rule)** — `T_DEVICE_MASTERY:1`: emit the exact base formula
  with the existing `cs` template/note for the additive `disarm_bonus` state
  modifier, following the approved Antimagic Shield exact-base-plus-note
  precedent rather than replacing the base formula with variable text.
- **D3 (technical rule)** — `T_SPINNING_BACKHAND:1`: do not nest `{{cts}}`
  inside the `{{cs}}` free-text x parameter. Emit the exact formula through the
  plain-literal channel using engine helper notation, or escalate if a review
  finds the helper spelling ambiguous.
- **D4 (technical rule)** — `T_AETHER_AVATAR:0`: remove the nested-format slot
  from exported/declared page slots with an explicit triage/report reason; it
  is not a wiki scaling slot. The raw extractor record stays available, and the
  projection total drops from 3769 to 3768 slots.

## Per-slot triage

Rows marked `D1`–`D4` or with a "verify" caveat need the card's source-read
confirmation (helper argument spelling, source formula edge case, or the
decision above). All other formulas below were read from the cited
talent/helper source; the source column is a starting point, not a claim that
the whole formula lives on one line.

| Talent | Slot | Status / reason | Class | Source (file:line) | Deterministic route | Decision / caveat |
| --- | ---: | --- | --- | --- | --- | --- |
| `T_AETHER_AVATAR` | `0` | no_annotation / assumed_static | ARTIFACT | `game/modules/tome/data/talents/spells/aether.lua:222-245,256-264` | Nested getSpellsList tformat level number inside the outer %s; no top-level span. Exclude from declared/annotated slots with precise artifact reason; technical export/pagegen rule. | D4 |
| `T_ANARCHIC_WALK` | `0` | no_annotation / assumed_static | STATIC_LITERAL | `game/addons/tome-cults/tome-cults/data/talents/demented/beyond-sanity.lua:66,93-95` | Literal `8`; getMax returns 8. |  |
| `T_ARCANE_CUNNING` | `1` | no_annotation / expression_unverified | CARRIER | `game/modules/tome/data/talents/techniques/magical-combat.lua:190,191-195` | Carrier `trunc(Cunning * {{cts\|20\|40\|0.75}} / 100)`; display %d truncates. |  |
| `T_ARCANE_POWER` | `1` | no_annotation / expression_unverified | CARRIER | `game/modules/tome/data/talents/spells/arcane.lua:83,99-102` | Carrier `trunc(5 + {{ctspd\|10\|500}} / 18)`; display %d%% truncates. Note sustained `display_resist` snapshot. |  |
| `T_ARROW_STITCHING` | `1` | no_annotation / assumed_static | STATIC_LITERAL | `game/modules/tome/data/talents/chronomancy/bow-threading.lua:34,117-124` | Literal `50`; getDamagePenalty returns 50. |  |
| `T_AUGMENT_DESPAIR` | `1` | no_annotation / expression_unverified | CARRIER | `game/addons/tome-cults/tome-cults/data/talents/demented/scourge-drake.lua:120,146-149` | Carrier `max({{ctspd\|15\|120}}, {{ctmd\|15\|120}})`; %0.2f via damDesc. |  |
| `T_BACKLASH` | `0` | no_annotation / assumed_static | STATIC_LITERAL | `game/modules/tome/data/talents/psionic/discharge.lua:148,176-181` | Literal `10`; range field. |  |
| `T_BARRIER` | `0` | no_annotation / assumed_static | VARIABLE | `game/modules/tome/data/talents/celestial/light.lua:105,111-116; game/modules/tome/class/Actor.lua:8423-8425` | Variable text (e.g. `shield-duration-dependent`); getShieldDuration(10)=10+shield_dur. |  |
| `T_BLADE_FLURRY` | `1` | no_annotation / assumed_static | STATIC_LITERAL | `game/modules/tome/data/talents/cunning/lethality.lua:101,137-139` | Literal `100`; getDamage returns 1, displayed *100. |  |
| `T_BONE_ARMOUR` | `1` | no_annotation / assumed_static | VARIABLE | `game/modules/tome/data/talents/undeads/skeleton.lua:47-49,54-57; game/modules/tome/class/Actor.lua:8423-8425` | Variable text (shield-duration-dependent); getShieldDuration(10)=10+shield_dur. |  |
| `T_BOW_MASTERY` | `0` | no_annotation / expression_unverified | LITERAL | `game/modules/tome/data/talents/techniques/bow.lua:27,34-39` | Literal `100 * sqrt(Talent Level / 5) / 1.5`; %d truncates. |  |
| `T_CELERITY` | `1` | no_annotation / assumed_static | CARRIER | `game/modules/tome/data/talents/chronomancy/speed-control.lua:27,36-39; game/modules/tome/data/talents/chronomancy/chronomancer.lua:188-202` | PM/Extension `max(1, ceil(floor(floor({{cts\|1\|2}}) * PM) * Extension))`. |  |
| `T_CLOAK_GESTURE` | `0` | no_annotation / expression_unverified | LITERAL | `game/addons/tome-orcs/tome-orcs/data/talents/steam/avoidance.lua:59,113-117` | Literal `floor(Talent Level / 2) * 2 + 3`; %d. |  |
| `T_CONTINGENCY` | `1` | no_annotation / assumed_static | STATIC_LITERAL | `game/modules/tome/data/talents/chronomancy/chronomancy.lua:88,151-160` | Literal `50`; displayed cooldown via getTalentCooldown literal. |  |
| `T_CONTROLLED_CHAOS` | `1` | no_annotation / assumed_static | STATIC_LITERAL | `game/addons/tome-cults/tome-cults/data/talents/demented/beyond-sanity.lua:148,157-161` | Literal `10`; getInsanity returns 10. |  |
| `T_CRUSHING_HOLD` | `1` | no_annotation / expression_unverified | CARRIER | `game/modules/tome/data/talents/techniques/grappling.lua:120-126,140-148` | Piecewise carrier: 0 below Talent Level 5, else `trunc({{ctpd\|0.05\|0.45}} * 100)` (Talent Level >= 5 condition). |  |
| `T_DARK_REIGN` | `0` | no_annotation / assumed_static | STATIC_LITERAL | `game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/talents/corruptions/doom-covenant.lua:29,47-53` | Literal `20`; getThreshold returns 20. |  |
| `T_DARK_TORRENT` | `1` | needs_manual / no_source_candidate | CARRIER | `game/modules/tome/data/talents/cursed/darkness.lua:140-153,430-435` | Carrier `{{cs\|<sum of raw levels of Creeping Darkness, Dark Vision, Dark Torrent, Dark Tendrils>\|5\|1\|40\|20}}`; verify atom spelling. |  |
| `T_DAUNTING_PRESENCE` | `0` | no_annotation / assumed_static | STATIC_LITERAL | `game/modules/tome/data/talents/techniques/conditioning.lua:109,133-139` | Literal `6`; getRadius returns 6. |  |
| `T_DEFILED_BLOOD` | `0` | no_annotation / assumed_static | STATIC_LITERAL | `game/addons/tome-cults/tome-cults/data/talents/demented/horrific-body.lua:138,154-159` | Literal `10`; getDam returns 0.1, displayed *100. |  |
| `T_DESTROY_MAGIC` | `0` | no_annotation / assumed_static | STATIC_LITERAL | `game/modules/tome/data/talents/misc/objects.lua:385,429-432` | Literal `8`; getpower returns 8. |  |
| `T_DEVICE_MASTERY` | `1` | needs_manual / unverified_x | CARRIER | `game/modules/tome/data/talents/cunning/survival.lua:63-69,70-73` | Carrier exact base `floor(max(0, {{cs\|<tl * getCun(25, true)>\|10\|3.75\|90\|125\|0.25}}))`; note `+ disarm_bonus` attr state modifier (Antimagic predecent). | D2 |
| `T_DIRGE_OF_PESTILENCE` | `1` | no_annotation / assumed_static | STATIC_LITERAL | `game/modules/tome/data/talents/celestial/dirge.lua:163,205-208` | Literal `5`; getShieldCD returns 5. |  |
| `T_DISARMING_TRAP` | `0` | no_annotation / expression_unverified | CARRIER | `game/modules/tome/data/talents/cunning/traps.lua:1013,1051-1053` | Carrier `10 + {{trap\|25\|100\|Cun}} * 30`; existing trap contract; note Trap Priming mastery alternative. |  |
| `T_DYNAMIC_RECHARGE` | `1` | no_annotation / assumed_static | LITERAL | `game/modules/tome/data/talents/spells/energy-alchemy.lua:57,73-76` | Literal piecewise `Talent Level <= 6 ? 1 : 2`; %d. |  |
| `T_ELDRITCH_BLOW` | `0` | unsupported / call arguments differ between discovery contexts | LITERAL | `game/modules/tome/data/talents/spells/eldritch-shield.lua:43,62` | Exact literal/helper formula `floor(100 * combatTalentWeaponDamage(t, 0.6, (100 + combatTalentSpellDamage(t, 50, 300)) / 100))`; verify template-vs-literal spelling. |  |
| `T_FATEBREAKER` | `1` | no_annotation / expression_unverified | CARRIER | `game/addons/tome-cults/tome-cults/data/talents/demented/calamity.lua:140,155-156` | Carrier `floor({{cts\|5\|20}} + {{ctspd\|20\|350}} / 100)`; %d truncates. |  |
| `T_FORCEFIELD` | `1` | no_annotation / assumed_static | VARIABLE | `game/modules/tome/data/talents/psionic/absorption.lua:352-354,387-391` | Variable text; drain rate is active-state-dependent: max_psi * forcefield_timer / 20 while active (0.0 inactive). |  |
| `T_FROM_BELOW_IT_DEVOURS` | `0` | no_annotation / expression_unverified | CARRIER | `game/addons/tome-cults/tome-cults/data/talents/misc/races.lua:109,173-176` | Carrier `floor({{css\|Con\|70\|800}} * (1 + Talent Level / 5))`; verify stat label Con. |  |
| `T_FURNACE_VENT` | `1` | no_annotation / assumed_static | VARIABLE | `game/addons/tome-orcs/tome-orcs/data/talents/steam/furnace.lua:120,137-145` | Variable text; damage scales with active Molten Point stacks / 10. |  |
| `T_GHOUL` | `1` | no_annotation / assumed_static | STATIC_LITERAL | `game/modules/tome/data/talents/undeads/ghoul.lua:27,35-36` | Literal `50`; getMaxDamage returns 50. |  |
| `T_GLACIAL_VAPOUR` | `1` | no_annotation / assumed_static | STATIC_LITERAL | `game/modules/tome/data/talents/spells/water.lua:87,108-112` | Literal `8`; getDuration returns 8. |  |
| `T_GRAVITIC_TRAP` | `0` | no_annotation / expression_unverified | CARRIER | `game/modules/tome/data/talents/cunning/traps.lua:102-106,1667,1763-1767` | Carrier `10 + {{trap\|25\|100\|Mag}} * 10`; existing trap contract; note Trap Priming mastery alternative. |  |
| `T_HEALING_INVERSION` | `0` | no_annotation / assumed_static | STATIC_LITERAL | `game/modules/tome/data/talents/corruptions/vile-life.lua:136,155-157` | Literal `4`; getTalentRadius base radius 4. |  |
| `T_HOPE_WANES` | `0` | no_annotation / assumed_static | STATIC_LITERAL | `game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/talents/corruptions/oppression.lua:226-228,247-248` | Literal `8`; getStackReq returns 8. |  |
| `T_HURRICANE_THROW` | `1` | no_annotation / assumed_static | STATIC_LITERAL | `game/modules/tome/data/talents/techniques/grappling.lua:263-265,337-339` | Literal `1`; radius function returns 1. |  |
| `T_ICE_CLAW` | `1` | no_annotation / assumed_static | STATIC_LITERAL | `game/modules/tome/data/talents/gifts/cold-drake.lua:31,71-75` | Literal `3`; numeric radius field. |  |
| `T_INFECTIOUS_MIASMA` | `0` | no_annotation / expression_unverified | CARRIER | `game/addons/tome-orcs/tome-orcs/data/talents/spells/undead-drake.lua:78,100-102` | Carrier `max({{ctspd\|15\|40}}, {{ctmd\|15\|40}})`; %0.2f. |  |
| `T_MECHARACHNID` | `0` | no_annotation / expression_unverified | CARRIER | `game/addons/tome-orcs/tome-orcs/data/talents/steam/mecharachnid.lua:417,485-488` | Carrier `floor((60 + {{ctstmd\|15\|450}}) / 7)`; verify combatTalentSteamDamage/ctstmd helper body before emit. |  |
| `T_MIND_INJECTION` | `1` | no_annotation / expression_unverified | CARRIER | `game/addons/tome-orcs/tome-orcs/data/talents/steam/thoughts-of-iron.lua:175,203-204` | Carrier `floor(140 - {{ctl\|60\|5\|45}})`; verify helper extrapolation below talent level 1.3. |  |
| `T_MIND_LINK` | `1` | no_annotation / assumed_static | STATIC_LITERAL | `game/modules/tome/data/talents/psionic/mentalism.lua:241,290-295` | Literal `14`; base range 7 displayed *2. |  |
| `T_MIRROR_WALL` | `0` | no_annotation / assumed_static | STATIC_LITERAL | `game/addons/tome-orcs/tome-orcs/data/talents/celestial/reflection.lua:148-149,246-250` | Literal `3`; halflength=1 displayed 2*1+1. |  |
| `T_PULSE_DETONATOR` | `1` | no_annotation / expression_unverified | LITERAL | `game/addons/tome-orcs/tome-orcs/data/talents/steam/automation.lua:29,48-50` | Literal `floor(Talent Level / 2) * 2 + 1`; %d. |  |
| `T_RAZE` | `0` | no_annotation / expression_unverified | CARRIER | `game/addons/tome-orcs/tome-orcs/data/talents/spells/undead-drake.lua:29,55-58` | Carrier `max({{ctspd\|10\|20}}, {{ctmd\|10\|20}})`; %0.2f. |  |
| `T_RECKLESS_STRIKE` | `1` | no_annotation / assumed_static | STATIC_LITERAL | `game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/talents/corruptions/brutality.lua:140,188` | Literal `25`; getBacklash returns 25. |  |
| `T_RETHREAD` | `1` | no_annotation / assumed_static | STATIC_LITERAL | `game/modules/tome/data/talents/chronomancy/timeline-threading.lua:38,113-116` | Literal `3`; getTargetCount returns 3. |  |
| `T_ROCKET_POD` | `0` | no_annotation / assumed_static | STATIC_LITERAL | `game/addons/tome-orcs/tome-orcs/data/talents/steam/artillery.lua:35,81-82` | Literal `2`; getNb returns 2. |  |
| `T_ROCKSWALLOW` | `0` | no_annotation / assumed_static | STATIC_LITERAL | `game/modules/tome/data/talents/gifts/earthen-vines.lua:149,174-177` | Literal `20`; range field. |  |
| `T_ROCKWALK` | `0` | no_annotation / assumed_static | STATIC_LITERAL | `game/modules/tome/data/talents/gifts/earthen-vines.lua:103,134-137` | Literal `20`; range field. |  |
| `T_SHADOW_CUNNING` | `1` | no_annotation / expression_unverified | CARRIER | `game/modules/tome/data/talents/cunning/shadow-magic.lua:65-70` | Carrier `trunc(Cunning * {{cts\|20\|40\|0.75}} / 100)`; %d truncates. |  |
| `T_SHADOW_FEED` | `0` | no_annotation / expression_unverified | CARRIER | `game/modules/tome/data/talents/cunning/shadow-magic.lua:84,101-105` | Carrier `{{ctl\|1\|0.45\|0.8}} * (1 + {{cts\|2.2\|15}} / 100)`; %0.2f; verify exact factors. |  |
| `T_SHARED_INSANITY` | `1` | no_annotation / expression_unverified | LITERAL | `game/addons/tome-cults/tome-cults/data/talents/demented/friend-of-the-worm.lua:528,544-548` | Literal `floor(Raw Talent Level / 2)`; %d. |  |
| `T_SHED_SKIN` | `0` | no_annotation / assumed_static | VARIABLE | `game/addons/tome-cults/tome-cults/data/talents/demented/horrific-body.lua:32,50-53; game/modules/tome/class/Actor.lua:8423-8425` | Variable text (shield-duration-dependent); getShieldDuration(7)=7+shield_dur. |  |
| `T_SKIRMISHER_SLING_SUPREMACY` | `0` | no_annotation / expression_unverified | LITERAL | `game/modules/tome/data/talents/techniques/skirmisher-slings.lua:26,33-38` | Literal `100 * sqrt(Talent Level / 5) / 1.5`; %d truncates. |  |
| `T_SMOKE_BOMB` | `1` | no_annotation / expression_unverified | CARRIER | `game/modules/tome/data/talents/spells/fire-alchemy.lua:61,107-112` | Carrier `ceil(floor({{cs\|0.03 * Spellpower * Talent Level\|2\|0\|10\|8}}) / 3)`; verify Spellpower atom x. |  |
| `T_SOLAR_WIND` | `1` | no_annotation / expression_unverified | CARRIER | `game/addons/tome-orcs/tome-orcs/data/talents/celestial/sol.lua:119-121,135-139` | Carrier `floor(100 - 100 / (2 - 1 / (1 + {{ctspd\|20\|120}} / 100)))`; verify getSlowFromSpeed. |  |
| `T_SPINNING_BACKHAND` | `1` | needs_manual / unverified_x | CARRIER | `game/modules/tome/data/talents/techniques/pugilism.lua:167-168,257-262` | Exact formula `{{cs\|<ceil(2 + cts(2.2,4.3)) - 1>\|15\|1\|50\|5}}`; nested template inside cs x is unsafe; choose exact plain-literal spelling or approved nesting. | D3 |
| `T_STARSCAPE` | `0` | no_annotation / assumed_static | STATIC_LITERAL | `game/addons/tome-orcs/tome-orcs/data/talents/celestial/void.lua:166,180-185` | Literal `8`; radius field. |  |
| `T_STEAMGUN_MASTERY` | `0` | no_annotation / expression_unverified | LITERAL | `game/addons/tome-orcs/tome-orcs/data/talents/steam/gunner-training.lua:28,35-40` | Literal `100 * sqrt(Talent Level / 5) / 1.5`; %d truncates. |  |
| `T_TAKE_DOWN` | `1` | no_annotation / expression_unverified | CARRIER | `game/modules/tome/data/talents/techniques/grappling.lua:166,239-244; game/modules/tome/data/talents/techniques/techniques.lua:282-286` | Carrier `floor({{ctpd\|10\|400}} * (1 + sqrt(Unarmed Mastery level / 5) / 1.5))`; needs approved `Unarmed Mastery` atom (or variable). | D1 |
| `T_TEMPEST_OF_METAL` | `0` | no_annotation / assumed_static | STATIC_LITERAL | `game/addons/tome-orcs/tome-orcs/data/talents/steam/butchery.lua:84,101-106` | Literal `30`; %d%% weapon damage. |  |
| `T_THALOREN_WRATH` | `0` | no_annotation / expression_unverified | LITERAL | `game/modules/tome/data/talents/misc/races.lua:321,327-329` | Literal `6 + 0.6 * max(Willpower, Constitution)`; %d truncates. |  |
| `T_TIME_DILATION` | `1` | no_annotation / assumed_static | CARRIER | `game/modules/tome/data/talents/chronomancy/speed-control.lua:50,59-63; game/modules/tome/data/talents/chronomancy/chronomancer.lua:188-203` | PM/Extension `max(1, ceil(floor(floor({{cts\|1\|2}}) * PM) * Extension))`. |  |
| `T_TIME_SKIP` | `1` | no_annotation / expression_unverified | CARRIER | `game/modules/tome/data/talents/chronomancy/timetravel.lua:134,215-219; game/modules/tome/data/talents/chronomancy/chronomancer.lua:188-203` | PM/Extension `max(1, ceil(floor((2 + ceil({{cts\|0.3\|2.3}})) * PM) * Extension))`. |  |
| `T_TURN_BACK_THE_CLOCK` | `1` | no_annotation / expression_unverified | CARRIER | `game/modules/tome/data/talents/chronomancy/age-manipulation.lua:32-33,44-48` | Carrier `2 + ceil({{ctspd\|15\|150\|PM}} / 15)`; PM label approved. |  |
| `T_VILE_TRANSPLANT` | `1` | no_annotation / assumed_static | STATIC_LITERAL | `game/modules/tome/data/talents/corruptions/vile-life.lua:175,211-215` | Literal `18`; getVim returns 18. |  |
| `T_WEAPON_FOLDING` | `0` | no_annotation / expression_unverified | CARRIER | `game/modules/tome/data/talents/chronomancy/temporal-combat.lua:200,214-219; game/modules/tome/data/talents/chronomancy/chronomancer.lua:173-185` | Carrier `7 + Spellpower * PM * 0.092 * {{cts\|1\|7}}`; verify vs Weapon of Light shape and Empower caveat. |  |
| `T_WING_BUFFET` | `0` | no_annotation / assumed_static | STATIC_LITERAL | `game/modules/tome/data/talents/gifts/fire-drake.lua:41,76-82` | Literal `3`; radius field. |  |
| `T_AEGIS` | `2` | no_annotation / expression_unverified | CARRIER | `game/modules/tome/data/talents/spells/aegis.lua:134,171-178` | Carrier `100 / (20 + {{ctspd\|1\|40}})`; %0.2f. |  |
| `T_AGILE_GUNNER` | `2` | no_annotation / assumed_static | VARIABLE | `game/addons/tome-orcs/tome-orcs/data/talents/steam/elusiveness.lua:65-83,93-99` | Variable text; active sustain + visible foes in radius: min(foes, cts(3,8))*20. |  |
| `T_AMPLIFICATION` | `2` | no_annotation / expression_unverified | CARRIER | `game/modules/tome/data/talents/psionic/feedback.lua:70-73,87-92; game/modules/tome/data/talents/misc/misc.lua:112-116` | Carrier `100 * {{cl\|Character Level\|0\|0.5\|1\|0.2\|50}} * (1 + {{cts\|0.15\|0.5\|0.75}})`; %0.1f%%. |  |
| `T_ATROPHY` | `1` | no_annotation / assumed_static | STATIC_LITERAL | `game/addons/tome-cults/tome-cults/data/talents/demented/chronophage.lua:37,129-132` | Literal `10`; getMaxStacks returns 10. |  |
| `T_AUTOLOADER` | `2` | no_annotation / expression_unverified | LITERAL | `game/addons/tome-orcs/tome-orcs/data/talents/steam/gadgets.lua:32,54-65` | Literal `100 * sqrt(Talent Level / 5) / 1.5`; %d truncates. |  |
| `T_BERSERKER` | `1` | no_annotation / expression_unverified | CARRIER | `game/modules/tome/data/talents/techniques/2hweapon.lua:72,101-105` | Carrier `{{cs\|0.07 * Str * Talent Level\|5\|0\|40\|35}}`; %d truncates. |  |
| `T_BERSERKER_RAGE` | `1` | no_annotation / expression_unverified | CARRIER | `game/modules/tome/data/talents/techniques/strength-of-the-berserker.lua:71,137-142` | Carrier `{{cs\|0.07 * Str * Talent Level\|5\|0\|40\|35}}`; %d truncates. |  |

## Measuring the cohort

Use the stopped-engine artifacts (`ts5-f6/combined-full` and `ts5-f6/overlay`)
with `export.build_export(..., source_root=overlay)`; no engine rerun is needed.
Pagegen over the 75 ids in `fixtures/cohort-v2.json` is the cohort metric.
Recommended final target is 75/75 pages (74 annotated slots + 1 excluded
nested-format artifact), with all-talent pagegen `1209/1488`.

## P6-6 outcome (2026-12-15)

`T_AETHER_AVATAR:0` is excluded from exported/declared slots with
`reason=nested_format_artifact` recorded in
`talents["T_AETHER_AVATAR"]["excluded_slots"]`; its description text is
unchanged and the raw extractor row stays private. Projection over 3,768 slots:
`3206 ok / 401 no_annotation / 34 needs_manual / 12 unsupported / 97 literal /
18 variable`; cohort `75/75`; all pagegen `1209/1488`.

## Phase 6 outcome (2026-12-15)

All cohort-v2 routes are implemented: 74 annotated slots plus the one excluded
nested-format artifact. Final combined projection over `ts5-f6`:
`3206 ok / 401 no_annotation / 34 needs_manual / 12 unsupported / 97 literal /
18 variable` over `3768` slots; cohort pagegen `75/75`; all-talent pagegen
`1209/1488`. D1, D2, and D3 were emitted as recommended; D4 is recorded above
and in `phase6-report.md`. Remaining gaps: 228 mapped failing pages / 375
blocking slots and 51 unmapped failing talents.
