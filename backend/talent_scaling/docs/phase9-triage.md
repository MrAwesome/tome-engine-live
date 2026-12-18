# Phase 9 cohort-v5 triage

Status: complete, closed 2026-12-18; source triage for the phase-9 cards.
Computed read-only from the frozen phase-8 `ts5-f6` artifacts under
`backend/talent_scaling/.artifacts/ts5-f6/` and the pinned source at
`/home/glenn/code/t-engine4-worktrees/tome-1.7.6` plus the installed DLC trees
under `/home/glenn/code/t-engine4/game/addons/`. No wiki page, engine run, or
tracked artifact was changed.

Cohort manifest: [`../fixtures/cohort-v5.json`](../fixtures/cohort-v5.json).
Selection: mapped pages failing pagegen in the phase-8 `ts5-f6` combined
projection (phase 8 closed at `ec926eb`), sorted by unresolved blocking slot
count, total slots, then `talent_id`; first 75. This is the next easiest-first
batch: 47 two-blocker, 16 three-blocker, 10 four-blocker, 1 five-blocker
(`T_PURGING_TRAP`), and 1 six-blocker (`T_WEAPON_MANIFOLD`) pages; 412 slots
total (219 resolved + 193 blocking). It leaves three mapped failing pages /
22 blocking slots (`T_DESTROYER` 7, `T_THROWING_KNIVES` 7, `T_GLYPHS` 8) and
51 unmapped failing talents for later batches.

## Baseline

The phase-8 end state is `1488` talents / `3765` slots, with `1359/1488`
talents assembling under pagegen and cohort v4 closed `75/75`. Cohort v5 adds
`75` mapped pages that do not assemble yet:

| Measure | Value |
| --- | ---: |
| Cohort pages | 75 |
| Cohort slots | 412 (219 resolved `ok` + 193 blocking) |
| Cohort pagegen baseline | 0/75 |
| Blocking slots | 193 |
| Combined baseline buckets | 3238 ok / 249 no_annotation / 29 needs_manual / 9 unsupported / 202 literal / 38 variable over 3765 slots |
| Base baseline buckets | 2306 ok / 168 no_annotation / 28 needs_manual / 9 unsupported / 140 literal / 25 variable over 2676 slots; pagegen 951/1040 |

Cohort blocking-slot reasons:

| Status / reason | Slots |
| --- | ---: |
| `needs_manual/no_source_candidate` | 4 |
| `needs_manual/unverified_x` | 6 |
| `no_annotation/ambiguous_call` | 4 |
| `no_annotation/ambiguous_composition` | 5 |
| `no_annotation/assumed_static` | 118 |
| `no_annotation/conditional_fragment` | 1 |
| `no_annotation/expression_source_unavailable` | 2 |
| `no_annotation/expression_unverified` | 49 |
| `unsupported/no wiki template for observation getTalentMastery` | 4 |

## Work classification

Every blocking slot has one route. `STATIC_LITERAL` and `LITERAL` use the plain
literal channel; `CARRIER` uses the existing-template composite-fragment
channel (including one exact `trap` template extension and reviewed-correlated
carriers); `VARIABLE` uses descriptive plain text plus a preserved note;
`ARTIFACT` is a technical exclusion, not a formula slot.

| Class | Slots | Work |
| --- | ---: | --- |
| `STATIC_LITERAL` | 107 | source-proven constants; emit plain literal (two base+note rows in P9-2; nested usage/travel/radius constants) |
| `LITERAL` | 14 | exact closed formulas; emit plain literal |
| `CARRIER` | 34 | exact formulas around existing wiki templates or approved atoms; 21 routine + 13 special |
| `VARIABLE` | 36 | state/equipment/Psi/Paradox-dependent values; descriptive text + preserved note |
| `ARTIFACT` | 2 | nested format or conditional fragment; exclude from declared slots |
| **Total** | **193** | |

Repeated causes:

- **Static proven constants (107):** direct fields/getters, nested
  `getTalentFullDescription` usage/travel/radius values, and latent/default
  constants across 75 pages. Two base+note rows are `T_NIGHTMARE:4` (base 20,
  Sandman reduction) and `T_SCATTER_SHOT:3` (base 20, active Aim/Trueshot
  modifiers). Nested static rows include `T_BOULDER_ROCK:3/7`,
  `T_VOLCANIC_ROCK:0/4`, and `T_SHIVGOROTH_FORM:3`. Static rows are emitted by
  source-proven constants, with exact-id/reason guards and source verification;
  the frozen display token is preserved (including
  `T_SKIRMISHER_THROAT_SMASHER:1` `-49` and
  `T_SKIRMISHER_THE_ETERNAL_WARRIOR:4` `19` float/truncation cases, which must
  be checked by the card before emission).
- **Exact plain formulas (14):** four weapon-mastery sqrt shapes
  (`100 * sqrt(Talent Level / 5) / 1.5`), two Luckdrinker piecewise saves/crit
  tables, Horrifying Blows conditional slow power, Charge Leech max daze
  chance, Thermal Leech max duration, Solipsism Character Level resistance,
  Deeprock Form duration, Shivgoroth Form nested Ice Storm duration, Trap
  Mastery prepared trap count, and Unseen Force residual strike chance.
- **Existing-template carriers (34):**
  - 21 routine carriers reuse `ctspd`, `ctmd/ctpd`, `cl`, `cs`, `cts`, `ctl`,
    `gtl`, and `Resilience` shapes: Supercharge Golem, Bathe in Light,
    Haymaker pair, Rimebark/Ritch Flamespitter/Spider summon durations,
    Scatter Shot, Trick Shot, Grand Arrival pair, Solipsism, Poison Storm
    pair, Aura of Silence, Deeprock Form penetration/armour, and Split four
    slots.
  - 13 special carriers cover Creeping Darkness's four-raw-level `cs` reuse,
    Shadow Mages conditional `gtl`/`cl`, Weakness sibling Gloom labels,
    Boulder Rock nested Throw Boulder damage, and the eight Trap
    Mastery/Purging Trap `{{trap}}` rows.
- **State/equipment variables (36):** Psi/negative-energy damage, leech,
  duration, and chance rows (Thermal Balance, Kinetic/Charge/Thermal Leech,
  Plasma Bolt, Supernova, Thermal Aura), critical-power state (Willful
  Strike, Blast, Unseen Force), equipment/ammo/wild-card rows (Strafe,
  Gesture of Pain, Trick Shot, Skirmisher Throat Smasher, Heavy Weapon
  Expertise), runtime shield/energy rows (Disruption Shield), Solipsism
  threshold, Call of the Ooze Mitosis/summon state, negative-energy/Paradox
  rows, and Weapon Manifold Fold damage.
- **Artifacts (2):** `T_MUTATED_HAND:0` nested descCombat `%d%% %s` stat
  line; `T_DEEPROCK_FORM:0` baseline-absent conditional Mountainhewn immunity
  clause.

## Decisions and rules

- **D1 — nested-format artifact.** `T_MUTATED_HAND:0` is the inner
  `descCombat` `%d%% %s` stat line (`100% Mag`) inside the outer `%s`, with no
  top-level placeholder (`game/addons/tome-cults/tome-cults/data/talents/demented/tentacles.lua:55-64,70-80`;
  `game/modules/tome/class/Object.lua:832,854`). Exclude it via
  `ARTIFACT_SLOT_EXCLUSIONS` with reason `nested_format_artifact`, following
  phase-8 D1 (`T_DREAM_HAMMER:0`). Raw record stays private; description
  unchanged except no placeholder; pagegen missing-placeholder strictness is
  preserved.
- **D2 — conditional-fragment artifact.** `T_DEEPROCK_FORM:0` is the
  baseline-absent conditional Mountainhewn immunity clause
  (`game/modules/tome/data/talents/spells/deeprock.lua:52-54,60`). Exclude it
  via `ARTIFACT_SLOT_EXCLUSIONS` with reason `conditional_fragment_artifact`,
  following phase-7 D4 (`T_STEALTH:0`); do not emit a formula or alter the
  description except removing the placeholder requirement.
- **D3 — base literal plus note.** `T_NIGHTMARE:4` emits base literal `20`
  plus a note for the `T_SANDMAN`-known reduction
  `20 - combatTalentLimit(T_SANDMAN, 12, 4, 10)` (same reduction as phase-8
  `T_SLEEP:3`; `nightmare.lua:33-38,86`).
  `T_SCATTER_SHOT:3` emits base literal `20` plus notes for active Aim/Trueshot
  mark-chance modifiers (same base+note shape as phase-8
  `T_FRAGMENTATION_SHOT:4`; `archery.lua:348-355,409-412`). Notes stay outside
  `desc=`.
- **D4 — trap template reuse.** The eight Trap Mastery / Purging Trap rows
  reuse the existing `{{trap|...}}` template and `TRAP_SLOTS`/trap carrier
  contracts; do not add a wiki template. Trap Mastery detection/disarm use
  free-text `Talent Level * Cunning` with the existing `cs` template; Purging
  Trap uses `25 + 25 * {{trap|25|100|Wil}}` with `/2` and `/4` transforms.
  Preserve the phase-6 note that Trap Priming controlling mastery uses
  endpoints `12/60` instead of `25/100`; Trap Mastery stealth uses the
  approved sibling label `Talent Level of Trap Launcher` (phase-7 D1).
- **D5 — `max(ctmd, ctpd)` accessor carrier.** `T_AURA_OF_SILENCE:3` reuses
  the F2c-1 `max({{ctmd|1|110}}, {{ctpd|1|110}})` carrier shape
  (`gifts/antimagic.lua:19-21,77,111-117`); unlike F2c-1 it displays
  `%0.2f`, so no outer `floor` is added. Extend the exact-slot carrier map
  with exact-id/reason guards only.
- **D6 — variable-text state channel.** Psi/negative-energy, equipment/ammo,
  critical-power state, runtime shield power/storage, Heavy Weapon sub-talent
  damage, and Paradox Spellpower-dependent rows use descriptive plain text
  plus a preserved note carrying the exact dependency/formula; no note text
  enters `desc=`. Weapon Manifold damage rows stay on this variable channel;
  do not extend the `Paradox Spellpower` atom outside its existing `cs`/`cl`
  free-text x contract.
- **D7 — nested full-description rows.** Resolve the nested
  `getTalentFullDescription` rows from `T_BOULDER_ROCK`, `T_VOLCANIC_ROCK`,
  and `T_SHIVGOROTH_FORM` against their nested talent sources:
  `T_BOULDER_ROCK:3` = `100` (usage speed),
  `T_BOULDER_ROCK:7` = `1` (radius),
  `T_BOULDER_ROCK:5` uses reviewed-correlated `cs` carrier
  `{{cs|Strength * (2 * Raw Talent Level)|12|0|262|500}}` (verify nested
  addlevel and Strength context tokens; do not guess),
  `T_VOLCANIC_ROCK:0` = `200` (travel speed), `T_VOLCANIC_ROCK:4` = `100`
  (Spell usage speed), `T_SHIVGOROTH_FORM:3` = `100` (Ice Storm usage
  speed), and `T_SHIVGOROTH_FORM:6` = literal
  `5 + combatSpellpower(0.05) + getTalentLevel(t)` (verify nested effective
  level). If a nested context fails its source check, record measured delta
  instead of forcing the route.
- **D8 — sibling talent-level labels.** Use the approved plain-text
  talent-level labels in free-text `cs` x expressions:
  `T_WEAKNESS:4` uses `Talent Level of Gloom + Talent Level of Weakness +
  Talent Level of Mindrot + Talent Level of Sanctuary`; `T_TRAP_MASTERY:6`
  uses `Talent Level of Trap Launcher`. No new wiki template.
- **Existing symbols/contracts.** Reuse `Character Level`, `Raw Talent Level`,
  `Talent Level`, `Strength`, `Willpower`, `Cunning`, `Resilience`, the
  existing `{{trap}}`, `ctmd/ctpd`, `ctspd`, `cl/cs/cts/ctl/gtl` templates,
  and existing template parameter order; no new wiki template. Every new
  entry is exact-id/reason-guarded; foreign reasons and existing `ok`/reviewed
  slots fail closed. Notes stay in `notes`/`existing_notes`, never `desc=`.
  Emit exact formulas only; if a group cannot verify against source or
  contexts, leave the exact slot unresolved with a precise reason rather than
  inventing a transform.

## Per-slot triage

Rows marked `D1`–`D8` or with a "verify" caveat need the card's source-read
confirmation. All other formulas below were read from the cited talent/helper
source; the source column is a starting point, not a claim that the whole
formula lives on one line.

| Talent | Slot | Status / reason | Class | Card | Source (file:line) | Deterministic route | Decision / caveat |
| --- | ---: | --- | --- | --- | --- | --- | --- |
| `T_RECKLESS_CHARGE` | `0` | no_annotation / assumed_static | STATIC_LITERAL | P9-1 | `game/modules/tome/data/talents/cursed/slaughter.lua:161-270` | Literal `35`; `%d%%` display. | Source-proven constant; verify precise getter line in card. |
| `T_RECKLESS_CHARGE` | `1` | no_annotation / assumed_static | STATIC_LITERAL | P9-1 | `game/modules/tome/data/talents/cursed/slaughter.lua:161-270` | Literal `70`; `%d%%` display. | Source-proven constant; verify precise getter line in card. |
| `T_SKIRMISHER_BOMBARDMENT` | `0` | no_annotation / assumed_static | STATIC_LITERAL | P9-1 | `game/modules/tome/data/talents/techniques/skirmisher-slings.lua:174-202` | Literal `20`; `%d` display. | Source-proven constant; verify precise getter line in card. |
| `T_SKIRMISHER_BOMBARDMENT` | `1` | no_annotation / assumed_static | STATIC_LITERAL | P9-1 | `game/modules/tome/data/talents/techniques/skirmisher-slings.lua:174-202` | Literal `3`; `%d` display. | Source-proven constant; verify precise getter line in card. |
| `T_STRAFE` | `1` | no_annotation / assumed_static | VARIABLE | P9-6 | `game/addons/tome-orcs/tome-orcs/data/talents/steam/gunslinging.lua:28-35,83-89` | Variable text (steamgun/ammo capacity dependent); note `getReload(self, t, turns)` requires dual steamguns and ammo, cap = ammo.combat.capacity or 20; returns `floor(min(cap, combatTalentLimit(t,8,1.5,5) + combatTalentLimit(turns, cap/2, cap/20, cap/5)))`; turns=1; `%d`. | Equipment/ammo dependent; baseline 0 has no steamguns. |
| `T_STRAFE` | `2` | no_annotation / assumed_static | VARIABLE | P9-6 | `game/addons/tome-orcs/tome-orcs/data/talents/steam/gunslinging.lua:28-35,83-89` | Variable text (steamgun/ammo capacity dependent); same getReload formula as slot 1 with turns = getNb(t) + 1; `%d`. | Equipment/ammo dependent; baseline 0 has no steamguns. |
| `T_SUPERCHARGE_GOLEM` | `0` | no_annotation / expression_unverified | CARRIER | P9-4 | `game/modules/tome/data/talents/spells/advanced-golemancy.lua:86,121-126` | Carrier `(60 + {{ctspd\|15\|450}}) / 7`; `%0.2f` display. | getPower first return; no spellpower override. |
| `T_SUPERCHARGE_GOLEM` | `1` | no_annotation / assumed_static | STATIC_LITERAL | P9-1 | `game/modules/tome/data/talents/spells/advanced-golemancy.lua:77-128` | Literal `7`; `%d` display. | Source-proven constant; verify precise getter line in card. |
| `T_THERMAL_BALANCE` | `0` | no_annotation / expression_unverified | VARIABLE | P9-6 | `game/modules/tome/data/talents/psionic/thermal-mastery.lua:163,169-171,184-192` | Variable text (current-Psi fire damage); note `dam = combatTalentMindDamage(t, 50, 150)`, fire = `damDesc(FIRE, dam * getPsi() / getMaxPsi() * 2)`; `%0.1f`. | Current Psi/max Psi, Mindpower, and damage modifiers. |
| `T_THERMAL_BALANCE` | `1` | no_annotation / expression_unverified | VARIABLE | P9-6 | `game/modules/tome/data/talents/psionic/thermal-mastery.lua:163,169-171,184-192` | Variable text (current-Psi cold damage); note `dam = combatTalentMindDamage(t, 50, 150)`, cold = `damDesc(COLD, dam * (getMaxPsi() - getPsi()) / getMaxPsi())`; `%0.1f`. | Current Psi/max Psi, Mindpower, and damage modifiers. |
| `T_ACIDFIRE` | `0` | no_annotation / assumed_static | STATIC_LITERAL | P9-1 | `game/modules/tome/data/talents/gifts/eyals-fury.lua:84-164` | Literal `4`; `%d` display. | Source-proven constant; verify precise getter line in card. |
| `T_ACIDFIRE` | `1` | no_annotation / assumed_static | STATIC_LITERAL | P9-1 | `game/modules/tome/data/talents/gifts/eyals-fury.lua:84-164` | Literal `5`; `%d` display. | Source-proven constant; verify precise getter line in card. |
| `T_BATHE_IN_LIGHT` | `0` | no_annotation / assumed_static | STATIC_LITERAL | P9-1 | `game/modules/tome/data/talents/celestial/light.lua:50-93` | Literal `2`; `%d` display. | Source-proven constant; verify precise getter line in card. |
| `T_BATHE_IN_LIGHT` | `2` | no_annotation / expression_unverified | CARRIER | P9-4 | `game/modules/tome/data/talents/celestial/light.lua:64,83-91` | Carrier `100 * (0.75 * {{ctspd\|4\|80}}) / (0.75 * {{ctspd\|4\|80}} + 50)`; `%d%%` display. | heal = 0.75 * ctspd(4,80); heal_fact = heal / (heal + 50). |
| `T_BONE_SPEAR` | `1` | no_annotation / assumed_static | STATIC_LITERAL | P9-1 | `game/modules/tome/data/talents/corruptions/bone.lua:20-60` | Literal `20`; `%d%%` display. | Source-proven constant; verify precise getter line in card. |
| `T_BONE_SPEAR` | `2` | no_annotation / assumed_static | STATIC_LITERAL | P9-1 | `game/modules/tome/data/talents/corruptions/bone.lua:20-60` | Literal `100`; `%d%%` display. | Source-proven constant; verify precise getter line in card. |
| `T_CALL_OF_THE_OOZE` | `0` | no_annotation / ambiguous_call | VARIABLE | P9-6 | `game/modules/tome/data/talents/gifts/ooze.lua:181,187,245; game/modules/tome/data/talents/gifts/ooze.lua:36` | Variable text (Mitosis/summon-cap dependent); note `min(checkMaxSummon(self, true) max, callTalent(T_MITOSIS, "getMax"), max(1, floor(combatTalentScale(t, 0.5, 2.5))))`; `%d`. | Runtime summon cap and Mitosis level; baseline 1 is not a constant. |
| `T_CALL_OF_THE_OOZE` | `1` | no_annotation / expression_unverified | VARIABLE | P9-6 | `game/modules/tome/data/talents/gifts/ooze.lua:182-183,245; game/modules/tome/data/talents/gifts/ooze.lua:33-35` | Variable text (Mitosis/Mindpower/Max Life dependent); note `callTalent(T_MITOSIS, "getMaxHP") * combatTalentLimit(t, 1, 0.46, 0.7)`; `%d`. | Mitosis getMaxHP includes Mindpower and max life; baseline is not constant. |
| `T_CREEPING_DARKNESS` | `1` | no_annotation / assumed_static | STATIC_LITERAL | P9-1 | `game/modules/tome/data/talents/cursed/darkness.lua:155-355` | Literal `3`; `%d` display. | Source-proven constant; verify precise getter line in card. |
| `T_CREEPING_DARKNESS` | `3` | needs_manual / no_source_candidate | CARRIER | P9-5 | `game/modules/tome/data/talents/cursed/darkness.lua:140-153,348-353` | Carrier reuse exact T_DARK_VISION:2 fragment `floor({{cs\|Raw Talent Level of Creeping Darkness + Raw Talent Level of Dark Vision + Raw Talent Level of Dark Torrent + Raw Talent Level of Dark Tendrils\|5\|1\|40\|20}})`; `%d%%` truncates. | Source getDamageIncrease sums four raw talent levels and calls combatScale(total,5,1,40,20); reuse reviewed four-raw-level fragment. |
| `T_DREAD_END` | `0` | no_annotation / assumed_static | STATIC_LITERAL | P9-1 | `game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/talents/corruptions/doom-covenant.lua:58-112` | Literal `10`; `%d%%` display. | Source-proven constant; verify precise getter line in card. |
| `T_DREAD_END` | `1` | no_annotation / assumed_static | STATIC_LITERAL | P9-1 | `game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/talents/corruptions/doom-covenant.lua:58-112` | Literal `8`; `%d` display. | Source-proven constant; verify precise getter line in card. |
| `T_DREAM_CRUSHER` | `2` | no_annotation / assumed_static | STATIC_LITERAL | P9-1 | `game/modules/tome/data/talents/psionic/dream-smith.lua:186-233` | Literal `30`; `%d` display. | Source-proven constant; verify precise getter line in card. |
| `T_DREAM_CRUSHER` | `3` | no_annotation / expression_unverified | LITERAL | P9-3 | `game/modules/tome/data/talents/psionic/dream-smith.lua:197,229-231` | Literal `100 * sqrt(Talent Level / 5) / 1.5`; `%d%%` display truncates. | Same exact sqrt shape as T_PSYSHOT:0 / T_MASTER_MARKSMAN:0. |
| `T_FEARFEAST` | `0` | no_annotation / assumed_static | STATIC_LITERAL | P9-1 | `game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/talents/corruptions/oppression.lua:150-210` | Literal `10`; `%d` display. | Source-proven constant; verify precise getter line in card. |
| `T_FEARFEAST` | `3` | no_annotation / assumed_static | STATIC_LITERAL | P9-1 | `game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/talents/corruptions/oppression.lua:150-210` | Literal `4.0`; `%.1f` display. | Source-proven constant; verify precise getter line in card. |
| `T_HAYMAKER` | `2` | needs_manual / unverified_x | CARRIER | P9-4 | `game/modules/tome/data/talents/techniques/finishing-moves.lua:216-218,260,265; game/modules/tome/class/interface/Combat.lua:1521-1534` | Carrier `{{cl\|Talent Level\|0.5\|0\|0\|0.2\|10}} * 100`; `%d%%` display. | getStamina(t, comb=0)/max_stamina*100; max_stamina cancels. |
| `T_HAYMAKER` | `3` | needs_manual / unverified_x | CARRIER | P9-4 | `game/modules/tome/data/talents/techniques/finishing-moves.lua:215-218,261,265; game/modules/tome/class/interface/Combat.lua:1521-1534` | Carrier `{{cl\|Talent Level + 5\|0.5\|0\|0\|0.2\|10}} * 100`; `%d%%` display. | getStamina(t, comb=5)/max_stamina*100; max_stamina cancels. |
| `T_LASH_OUT` | `2` | no_annotation / assumed_static | STATIC_LITERAL | P9-1 | `game/addons/tome-cults/tome-cults/data/talents/demented/tentacles.lua:84-168` | Literal `15`; `%d` display. | Source-proven constant; verify precise getter line in card. |
| `T_LASH_OUT` | `3` | no_annotation / assumed_static | STATIC_LITERAL | P9-1 | `game/addons/tome-cults/tome-cults/data/talents/demented/tentacles.lua:84-168` | Literal `5`; `%d` display. | Source-proven constant; verify precise getter line in card. |
| `T_LUCKDRINKER` | `1` | no_annotation / expression_unverified | LITERAL | P9-3 | `game/addons/tome-cults/tome-cults/data/talents/demented/calamity.lua:107-115,119,122` | Literal piecewise saves: `1` at Raw Talent Level 1, `2` at Raw Talent Levels 2-3, `3` at Raw Talent Levels 4-5; `%0.2f` display. | Uses getTalentLevelRaw thresholds >=4 and >=2. |
| `T_LUCKDRINKER` | `2` | no_annotation / expression_unverified | LITERAL | P9-3 | `game/addons/tome-cults/tome-cults/data/talents/demented/calamity.lua:98-106,120,122` | Literal piecewise crit: `1` at Raw Talent Levels 1-2, `1.5` at Raw Talent Levels 3-4, `2` at Raw Talent Level 5; `%0.2f%%` display. | Uses getTalentLevelRaw thresholds >=5 and >=3. |
| `T_OVERRUN` | `2` | no_annotation / expression_unverified | LITERAL | P9-3 | `game/addons/tome-orcs/tome-orcs/data/talents/steam/mecharachnid.lua:714,777` | Literal `100 * sqrt(Talent Level / 5) / 1.5`; `%d%%` display truncates. | Same exact sqrt shape as T_METATEMPORAL_SPINNER:4. |
| `T_OVERRUN` | `3` | no_annotation / assumed_static | STATIC_LITERAL | P9-1 | `game/addons/tome-orcs/tome-orcs/data/talents/steam/mecharachnid.lua:708-779` | Literal `30`; `%d` display. | Source-proven constant; verify precise getter line in card. |
| `T_RIMEBARK` | `0` | no_annotation / expression_unverified | CARRIER | P9-4 | `game/modules/tome/data/talents/gifts/summon-distance.lua:660,739-740; game/modules/tome/data/talents/gifts/summon-augmentation.lua:135` | Carrier `floor({{cs\|Talent Level\|5\|0\|10\|5}}) + Resilience`; `%d` display. | Reuse documented Resilience symbol for callTalent(T_RESILIENCE, "incDur"); unknown Resilience resolves through incDur. |
| `T_RIMEBARK` | `3` | unsupported / no wiki template for observation getTalentMastery | STATIC_LITERAL | P9-1 | `game/modules/tome/data/talents/gifts/summon-distance.lua:666,734,739` | Literal `10` (Constitution); `%d` display. | Recorded getTalentMastery observation is a mis-correlation; incStats(..., true).con is constant 10. |
| `T_RITCH_FLAMESPITTER` | `0` | no_annotation / expression_unverified | CARRIER | P9-4 | `game/modules/tome/data/talents/gifts/summon-distance.lua:426,495-496; game/modules/tome/data/talents/gifts/summon-augmentation.lua:135` | Carrier `floor({{cs\|Talent Level\|5\|0\|10\|5}}) + Resilience`; `%d` display. | Reuse documented Resilience symbol; unknown Resilience resolves through incDur. |
| `T_RITCH_FLAMESPITTER` | `3` | unsupported / no wiki template for observation getTalentMastery | STATIC_LITERAL | P9-1 | `game/modules/tome/data/talents/gifts/summon-distance.lua:423,452,495` | Literal `10` (Constitution); `%d` display. | Recorded getTalentMastery observation is a mis-correlation; incStats(..., true).con is constant 10. |
| `T_SCATTER_SHOT` | `0` | no_annotation / ambiguous_composition | CARRIER | P9-4 | `game/modules/tome/data/talents/techniques/archery.lua:338,405-412` | Carrier `2 + floor({{ctl\|8\|3.5\|5.5}})`; `%d` display truncates. | getTalentRadius = 2 + floor(combatTalentLimit(t, 8, 3.5, 5.5)). |
| `T_SCATTER_SHOT` | `3` | no_annotation / assumed_static | STATIC_LITERAL | P9-2 | `game/modules/tome/data/talents/techniques/archery.lua:348-355,409-412; game/modules/tome/data/talents/techniques/marksmanship.lua:134; game/modules/tome/data/talents/techniques/sniper.lua:166` | Literal base `20` plus preserved note for active Aim/Trueshot mark chance modifiers; `%d%%` display. | Phase-8 D5 base+note precedent; baseline without Aim/Trueshot is 20, active modifiers stay outside desc=. |
| `T_SHADOW_VEIL` | `0` | no_annotation / assumed_static | STATIC_LITERAL | P9-1 | `game/modules/tome/data/talents/cunning/ambush.lua:132-200` | Literal `3`; `%d` display. | Source-proven constant; verify precise getter line in card. |
| `T_SHADOW_VEIL` | `1` | no_annotation / assumed_static | STATIC_LITERAL | P9-1 | `game/modules/tome/data/talents/cunning/ambush.lua:132-200` | Literal `7`; `%d` display. | Source-proven constant; verify precise getter line in card. |
| `T_SPIDER` | `0` | no_annotation / expression_unverified | CARRIER | P9-4 | `game/modules/tome/data/talents/gifts/summon-utility.lua:249,327-328; game/modules/tome/data/talents/gifts/summon-augmentation.lua:135` | Carrier `floor({{cs\|Talent Level\|5\|0\|10\|5}}) + Resilience`; `%d` display. | Reuse documented Resilience symbol; unknown Resilience resolves through incDur. |
| `T_SPIDER` | `3` | unsupported / no wiki template for observation getTalentMastery | STATIC_LITERAL | P9-1 | `game/modules/tome/data/talents/gifts/summon-utility.lua:251-257,327` | Literal `10` (Constitution); `%d` display. | Recorded getTalentMastery observation is a mis-correlation; incStats(..., true).con is constant 10. |
| `T_SUPERNOVA` | `1` | no_annotation / assumed_static | STATIC_LITERAL | P9-1 | `game/addons/tome-orcs/tome-orcs/data/talents/celestial/cosmic.lua:162-200` | Literal `6`; `%d` display. | Source-proven constant; verify precise getter line in card. |
| `T_SUPERNOVA` | `3` | needs_manual / unverified_x | VARIABLE | P9-6 | `game/addons/tome-orcs/tome-orcs/data/talents/celestial/cosmic.lua:175,194-198` | Variable text (negative-energy dependent pin duration); note `floor(combatScale(getTalentLevel(t) * getNegative(), 2, 0, 8, 1000))`; `%d`. | getNegative() is current negative-energy state; baseline contexts show 2. |
| `T_WILLFUL_STRIKE` | `1` | no_annotation / assumed_static | STATIC_LITERAL | P9-1 | `game/modules/tome/data/talents/cursed/force-of-will.lua:20-145` | Literal `2`; `%d` display. | Source-proven constant; verify precise getter line in card. |
| `T_WILLFUL_STRIKE` | `3` | no_annotation / assumed_static | VARIABLE | P9-6 | `game/modules/tome/data/talents/cursed/force-of-will.lua:143` | Variable text (current critical damage bonus); note `self.combat_critical_power or 0`; `%d%%`. | Sheet crit power depends on equipment/talents/passives; baseline 0 is not a constant. |
| `T_BLAST` | `2` | no_annotation / assumed_static | STATIC_LITERAL | P9-1 | `game/modules/tome/data/talents/cursed/force-of-will.lua:238-316` | Literal `2`; `%d` display. | Source-proven constant; verify precise getter line in card. |
| `T_BLAST` | `4` | no_annotation / assumed_static | VARIABLE | P9-6 | `game/modules/tome/data/talents/cursed/force-of-will.lua:314` | Variable text (current critical damage bonus); note `self.combat_critical_power or 0`; `%d%%`. | Sheet crit power depends on equipment/talents/passives; baseline 0 is not a constant. |
| `T_DARKEST_LIGHT` | `0` | no_annotation / assumed_static | STATIC_LITERAL | P9-1 | `game/modules/tome/data/talents/celestial/eclipse.lua:148` | Literal `10`; `%d` display. |  |
| `T_DARKEST_LIGHT` | `4` | no_annotation / assumed_static | STATIC_LITERAL | P9-1 | `game/modules/tome/data/talents/celestial/eclipse.lua:155` | Literal `5`; `%d` display. |  |
| `T_DESOLATE_WASTE` | `0` | no_annotation / assumed_static | STATIC_LITERAL | P9-1 | `game/modules/tome/data/talents/spells/glacial-waste.lua:175-210` | Literal `25`; `%d%%` display. | Source-proven constant; verify precise getter line in card. |
| `T_DESOLATE_WASTE` | `4` | no_annotation / assumed_static | STATIC_LITERAL | P9-2 | `game/modules/tome/data/talents/spells/glacial-waste.lua:183,208` | Literal `4.0` (100 / _getThreshold with threshold fixed 25); `%0.1f` display. | Source ratio 100/25; verify threshold remains constant. |
| `T_ERUPTING_DARKNESS` | `1` | no_annotation / assumed_static | STATIC_LITERAL | P9-1 | `game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/talents/corruptions/doom-covenant.lua:152-264` | Literal `7`; `%d` display. | Source-proven constant; verify precise getter line in card. |
| `T_ERUPTING_DARKNESS` | `2` | no_annotation / assumed_static | STATIC_LITERAL | P9-1 | `game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/talents/corruptions/doom-covenant.lua:152-264` | Literal `5`; `%d` display. | Source-proven constant; verify precise getter line in card. |
| `T_GESTURE_OF_PAIN` | `3` | no_annotation / assumed_static | VARIABLE | P9-6 | `game/modules/tome/data/talents/cursed/gestures.lua:78-89,199,206` | Variable text (mindstar-dependent bonus damage); note `getBonusDamage = sum over equipped MAINHAND/OFFHAND mindstars of (weapon.combat.dam or 1) * 2`, 0 with no mindstar; `%d`. | Equipment dependent; no new template or atom. |
| `T_GESTURE_OF_PAIN` | `4` | no_annotation / assumed_static | VARIABLE | P9-6 | `game/modules/tome/data/talents/cursed/gestures.lua:90-102,200,206` | Variable text (mindstar-dependent bonus critical chance); note `getBonusCritical = sum over equipped MAINHAND/OFFHAND mindstars of (weapon.combat.physcrit or 1)` without *2, 0 with no mindstar; `%d`. | Equipment dependent; unlike slot 3, no *2 factor. |
| `T_HORRIFYING_BLOWS` | `1` | no_annotation / assumed_static | STATIC_LITERAL | P9-1 | `game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/talents/corruptions/oppression.lua:32-101` | Literal `8`; `%d` display. | Source-proven constant; verify precise getter line in card. |
| `T_HORRIFYING_BLOWS` | `3` | no_annotation / expression_unverified | LITERAL | P9-3 | `game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/talents/corruptions/oppression.lua:53-59,75,91,98` | Literal conditional `1.25 if effective Talent Level >= 3 else 0` (source `getSlowPower = 0.0125` when level >= 3 else 0, displayed *100); `%0.2f%%` display. | Conditional on effective talent level >=3; do not bake one context. |
| `T_NIGHTMARE` | `0` | no_annotation / assumed_static | STATIC_LITERAL | P9-1 | `game/modules/tome/data/talents/psionic/nightmare.lua:20-88` | Literal `7`; `%d` display. | Source-proven constant; verify precise getter line in card. |
| `T_NIGHTMARE` | `4` | no_annotation / assumed_static | STATIC_LITERAL | P9-2 | `game/modules/tome/data/talents/psionic/nightmare.lua:33-38,86; game/modules/tome/data/talents/psionic/slumber.lua:108` | Literal base `20` plus preserved note: when T_SANDMAN is known, value is `20 - combatTalentLimit(T_SANDMAN, 12, 4, 10)`; `%d%%` display. | Phase-8 D5 base-plus-note precedent; Sandman reduction stays in notes outside desc=. |
| `T_RAMPAGE` | `0` | no_annotation / assumed_static | STATIC_LITERAL | P9-1 | `game/modules/tome/data/talents/cursed/rampage.lua:20-97` | Literal `5`; `%d` display. | Source-proven constant; verify precise getter line in card. |
| `T_RAMPAGE` | `1` | no_annotation / assumed_static | STATIC_LITERAL | P9-1 | `game/modules/tome/data/talents/cursed/rampage.lua:20-97` | Literal `8`; `%d` display. | Source-proven constant; verify precise getter line in card. |
| `T_SHADOW_MAGES` | `3` | no_annotation / expression_unverified | CARRIER | P9-5 | `game/modules/tome/data/talents/cursed/shadows.lua:553-559,598-602` | Carrier `{{gtl\|1\|5\|raw}}` gated by effective talent level >=3 else `0`; `%d` display. | getFlamesLevel returns raw level at effective level >=3 else 0; needs exact-id conditional guard. |
| `T_SHADOW_MAGES` | `4` | no_annotation / expression_unverified | CARRIER | P9-5 | `game/modules/tome/data/talents/cursed/shadows.lua:543-549,598-602; game/modules/tome/class/interface/Combat.lua:1521` | Carrier `{{cl\|sqrt(Talent Level)\|100\|7\|1\|15.65\|2.23}}` gated by `floor(Talent Level) >= 3` else `0`; `%d%%` display. | Conditional gate is floored, unlike slot 3; verify exact-id guard and no nested template. |
| `T_SPLATTER_SIGILS` | `2` | no_annotation / assumed_static | STATIC_LITERAL | P9-1 | `game/modules/tome/data/talents/cursed/crimson-templar.lua:87-138` | Literal `2`; `%d` display. | Source-proven constant; verify precise getter line in card. |
| `T_SPLATTER_SIGILS` | `4` | no_annotation / assumed_static | STATIC_LITERAL | P9-1 | `game/modules/tome/data/talents/cursed/crimson-templar.lua:87-138` | Literal `5`; `%d%%` display. | Source-proven constant; verify precise getter line in card. |
| `T_SUNBURST` | `1` | no_annotation / assumed_static | STATIC_LITERAL | P9-1 | `game/modules/tome/data/talents/celestial/sunlight.lua:189-240` | Literal `10`; `%d` display. | Source-proven constant; verify precise getter line in card. |
| `T_SUNBURST` | `4` | no_annotation / assumed_static | STATIC_LITERAL | P9-1 | `game/modules/tome/data/talents/celestial/sunlight.lua:189-240` | Literal `4`; `%d` display. | Source-proven constant; verify precise getter line in card. |
| `T_SUN_FLARE` | `1` | no_annotation / assumed_static | STATIC_LITERAL | P9-1 | `game/modules/tome/data/talents/celestial/sunlight.lua:68-119` | Literal `4`; `%d` display. | Source-proven constant; verify precise getter line in card. |
| `T_SUN_FLARE` | `4` | no_annotation / assumed_static | STATIC_LITERAL | P9-1 | `game/modules/tome/data/talents/celestial/sunlight.lua:68-119` | Literal `4`; `%d` display. | Source-proven constant; verify precise getter line in card. |
| `T_TRICK_SHOT` | `0` | no_annotation / expression_unverified | CARRIER | P9-4 | `game/addons/tome-orcs/tome-orcs/data/talents/steam/gunslinging.lua:185,253-254` | Carrier `max(1, floor({{cts\|0.8\|4.5\|log}}))`; `%d` display. | Log power is supported by cts parameter 3. |
| `T_TRICK_SHOT` | `3` | no_annotation / ambiguous_call | VARIABLE | P9-6 | `game/addons/tome-orcs/tome-orcs/data/talents/steam/gunslinging.lua:187,247-249,254; game/modules/tome/class/interface/Combat.lua:1391` | Variable text (weapon-accuracy-dependent); note `accy * (1 - combatTalentLimit(t, 1, 0.56, 0.85))`, 0 without dual-wielded steamguns; `%d`. | accy = combatAttackRanged main/ammo; baseline 0 has no dual steamguns. |
| `T_VITALITY` | `2` | no_annotation / assumed_static | STATIC_LITERAL | P9-1 | `game/modules/tome/data/talents/techniques/conditioning.lua:20-48` | Literal `8`; `%d` display. | Source-proven constant; verify precise getter line in card. |
| `T_VITALITY` | `4` | no_annotation / assumed_static | STATIC_LITERAL | P9-1 | `game/modules/tome/data/talents/techniques/conditioning.lua:20-48` | Literal `15`; `%d` display. | Source-proven constant; verify precise getter line in card. |
| `T_EXPOSE_WEAKNESS` | `1` | no_annotation / assumed_static | STATIC_LITERAL | P9-1 | `game/modules/tome/data/talents/cunning/lethality.lua:41-84` | Literal `3`; `%d` display. | Source-proven constant; verify precise getter line in card. |
| `T_EXPOSE_WEAKNESS` | `4` | no_annotation / assumed_static | STATIC_LITERAL | P9-1 | `game/modules/tome/data/talents/cunning/lethality.lua:41-84` | Literal `30`; `%d%%` display. | Source-proven constant; verify precise getter line in card. |
| `T_STONESHIELD` | `4` | no_annotation / assumed_static | STATIC_LITERAL | P9-1 | `game/modules/tome/data/talents/gifts/earthen-power.lua:20-50` | Literal `30`; `%d` display. | Source-proven constant; verify precise getter line in card. |
| `T_STONESHIELD` | `5` | no_annotation / expression_unverified | LITERAL | P9-3 | `game/modules/tome/data/talents/gifts/earthen-power.lua:41,48` | Literal `100 * sqrt(Talent Level / 5) / 1.5`; `%d%%` display. | Same exact sqrt shape as T_PSYSHOT:0. |
| `T_ELEMENTAL_HARMONY` | `0` | no_annotation / assumed_static | STATIC_LITERAL | P9-1 | `game/modules/tome/data/talents/gifts/harmony.lua:62-103` | Literal `5`; `%d` display. | Source-proven constant; verify precise getter line in card. |
| `T_ELEMENTAL_HARMONY` | `1` | no_annotation / assumed_static | STATIC_LITERAL | P9-1 | `game/modules/tome/data/talents/gifts/harmony.lua:62-103` | Literal `5`; `%d` display. | Source-proven constant; verify precise getter line in card. |
| `T_INCINERATING_BLOWS` | `1` | no_annotation / assumed_static | VARIABLE | P9-6 | `game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/talents/corruptions/torture.lua:44-52,70,91,97; game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/talents/corruptions/wrath.lua:180,204; game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/talents/corruptions/heart-of-fire.lua:41,57` | Variable text (state-dependent proc chance); note `25 + 10 * is_destroyer` if in Destroyer form, `100` if raging_flame_mult, else `25`; `%d%%`. | Baseline without Destroyer/Raging Flames is 25. |
| `T_INCINERATING_BLOWS` | `4` | no_annotation / assumed_static | STATIC_LITERAL | P9-1 | `game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/talents/corruptions/torture.lua:22-105` | Literal `3`; `%d` display. | Source-proven constant; verify precise getter line in card. |
| `T_KINETIC_LEECH` | `3` | no_annotation / expression_unverified | VARIABLE | P9-6 | `game/modules/tome/data/talents/psionic/voracity.lua:42-45,77-83` | Variable text (current-Psi stamina drain); note `combatTalentMindDamage(t, 5, 45) * max(0.5, 1.5 - currentPsi/maxPsi)`; `%0.1f`. | Current Psi/max Psi and Mindpower dependent; baseline 14.4 is not constant. |
| `T_KINETIC_LEECH` | `5` | no_annotation / expression_unverified | VARIABLE | P9-6 | `game/modules/tome/data/talents/psionic/voracity.lua:38-41,79-83` | Variable text (current-Psi leech); note `combatTalentScale(t, 10, 20) * max(0.5, 1.5 - currentPsi/maxPsi)`; `%d`. | Current Psi/max Psi dependent; baseline 11 is not constant. |
| `T_SHIVGOROTH_FORM` | `3` | unsupported / no wiki template for observation getTalentMastery | STATIC_LITERAL | P9-2 | `game/modules/tome/data/talents/spells/water.lua:198,206,211-225; game/modules/tome/class/Actor.lua:6809` | Literal `100` (nested Ice Storm Spell usage speed 100% of a turn); `%d%%` display. | Nested getTalentFullDescription Ice Storm usage speed; recorded getTalentMastery observation is a mis-correlation. |
| `T_SHIVGOROTH_FORM` | `6` | no_annotation / expression_unverified | LITERAL | P9-3 | `game/modules/tome/data/talents/spells/water.lua:198,206,225; game/modules/tome/class/Actor.lua:6717-6723` | Literal `5 + combatSpellpower(0.05) + getTalentLevel(t)` (nested Ice Storm duration); `%d` display. | Nested Ice Storm getDuration; verify effective nested level/addlevel handling before emitting; use plain helper notation if exact. |
| `T_VOLCANIC_ROCK` | `0` | no_annotation / assumed_static | STATIC_LITERAL | P9-2 | `game/modules/tome/data/talents/spells/deeprock.lua:73,76; game/modules/tome/data/talents/misc/npcs.lua:1546; game/modules/tome/class/Actor.lua:6790` | Literal `200` (nested Volcano travel speed: proj_speed 2 * 100% of base); `%d%%` display. |  |
| `T_VOLCANIC_ROCK` | `4` | no_annotation / assumed_static | STATIC_LITERAL | P9-2 | `game/modules/tome/data/talents/spells/deeprock.lua:73,76; game/modules/tome/data/talents/misc/npcs.lua:1539; game/modules/tome/class/Actor.lua:6809` | Literal `100` (nested Volcano Spell usage speed 100% of a turn); `%d%%` display. |  |
| `T_GRAND_ARRIVAL` | `3` | no_annotation / ambiguous_composition | CARRIER | P9-4 | `game/modules/tome/data/talents/gifts/summon-advanced.lua:68,86` | Carrier `max(1, floor({{cts\|0.3\|2.7\|log}}))`; `%d` display. | Fire Drake hatchling count; log parameter is supported by cts. |
| `T_GRAND_ARRIVAL` | `8` | no_annotation / ambiguous_call | CARRIER | P9-4 | `game/modules/tome/data/talents/gifts/summon-advanced.lua:65,73,86` | Carrier `floor({{cts\|1.3\|3.7\|log}})`; `%d` display. | Radius for effects; log parameter is supported by cts. |
| `T_INSTILL_FEAR` | `0` | no_annotation / assumed_static | STATIC_LITERAL | P9-1 | `game/modules/tome/data/talents/cursed/fears.lua:20-204` | Literal `2`; `%d` display. | Source-proven constant; verify precise getter line in card. |
| `T_INSTILL_FEAR` | `3` | no_annotation / assumed_static | STATIC_LITERAL | P9-1 | `game/modules/tome/data/talents/cursed/fears.lua:20-204` | Literal `8`; `%d` display. | Source-proven constant; verify precise getter line in card. |
| `T_SKIRMISHER_THROAT_SMASHER` | `1` | needs_manual / unverified_x | STATIC_LITERAL | P9-2 | `game/modules/tome/data/talents/cunning/called-shots.lua:138-140,178-183` | Literal `-49` (observed `%d%%` display of `combatScale(1, -0.5, 1, 2.5, 10, 0.25) * 100`; algebraically -50 but frozen display token is -49); verify exact literal spelling. | Source constant at range=1; card must verify rendered truncation matches -49 not -50. |
| `T_SKIRMISHER_THROAT_SMASHER` | `2` | no_annotation / assumed_static | VARIABLE | P9-6 | `game/modules/tome/data/talents/cunning/called-shots.lua:136,178-183; game/modules/tome/class/interface/Archery.lua:42-52` | Variable text (equipped archery range dependent); note `getTalentRange(t)` = `archery_range(self)` (baseline 10); `%d`. | Equipment/weapon range dependent; baseline 10 is not a constant. |
| `T_SKIRMISHER_THROAT_SMASHER` | `3` | needs_manual / unverified_x | VARIABLE | P9-6 | `game/modules/tome/data/talents/cunning/called-shots.lua:136-140,178-183` | Variable text (equipped archery range dependent maximum-range bonus); note `100 * combatScale(archery_range(self), -0.5, 1, 2.5, 10, 0.25)`; `%d%%`. | Baseline max bonus 250 is not a constant; range depends on equipped launcher. |
| `T_CLINCH` | `0` | no_annotation / assumed_static | STATIC_LITERAL | P9-1 | `game/modules/tome/data/talents/techniques/grappling.lua:56-109` | Literal `100`; `%d%%` display. | Source-proven constant; verify precise getter line in card. |
| `T_CLINCH` | `1` | no_annotation / assumed_static | STATIC_LITERAL | P9-1 | `game/modules/tome/data/talents/techniques/grappling.lua:56-109` | Literal `5`; `%d` display. | Source-proven constant; verify precise getter line in card. |
| `T_CLINCH` | `4` | no_annotation / assumed_static | STATIC_LITERAL | P9-2 | `game/modules/tome/data/talents/techniques/grappling.lua:56-109` | Literal `6`; `%d` display. | Source-proven constant; verify precise getter line in card. |
| `T_DISEASED_TONGUE` | `0` | no_annotation / assumed_static | STATIC_LITERAL | P9-2 | `game/addons/tome-cults/tome-cults/data/talents/demented/disfigured-face.lua:22-91` | Literal `100`; `%d%%` display. | Source-proven constant; verify precise getter line in card. |
| `T_DISEASED_TONGUE` | `1` | no_annotation / assumed_static | STATIC_LITERAL | P9-2 | `game/addons/tome-cults/tome-cults/data/talents/demented/disfigured-face.lua:22-91` | Literal `6`; `%d` display. | Source-proven constant; verify precise getter line in card. |
| `T_DISEASED_TONGUE` | `4` | no_annotation / assumed_static | STATIC_LITERAL | P9-2 | `game/addons/tome-cults/tome-cults/data/talents/demented/disfigured-face.lua:22-91` | Literal `10`; `%d` display. | Source-proven constant; verify precise getter line in card. |
| `T_HARASS_PREY` | `0` | no_annotation / assumed_static | STATIC_LITERAL | P9-2 | `game/modules/tome/data/talents/cursed/endless-hunt.lua:95-168` | Literal `35`; `%d%%` display. | Source-proven constant; verify precise getter line in card. |
| `T_HARASS_PREY` | `1` | no_annotation / assumed_static | STATIC_LITERAL | P9-2 | `game/modules/tome/data/talents/cursed/endless-hunt.lua:95-168` | Literal `67`; `%d%%` display. | Source-proven constant; verify precise getter line in card. |
| `T_HARASS_PREY` | `4` | no_annotation / assumed_static | STATIC_LITERAL | P9-2 | `game/modules/tome/data/talents/cursed/endless-hunt.lua:95-168` | Literal `2`; `%d` display. | Source-proven constant; verify precise getter line in card. |
| `T_HEIGHTEN_FEAR` | `0` | no_annotation / assumed_static | STATIC_LITERAL | P9-2 | `game/modules/tome/data/talents/cursed/fears.lua:206-235` | Literal `8`; `%d` display. | Source-proven constant; verify precise getter line in card. |
| `T_HEIGHTEN_FEAR` | `1` | no_annotation / assumed_static | STATIC_LITERAL | P9-2 | `game/modules/tome/data/talents/cursed/fears.lua:206-235` | Literal `4`; `%d` display. | Source-proven constant; verify precise getter line in card. |
| `T_HEIGHTEN_FEAR` | `4` | no_annotation / assumed_static | STATIC_LITERAL | P9-2 | `game/modules/tome/data/talents/cursed/fears.lua:206-235` | Literal `8`; `%d` display. | Source-proven constant; verify precise getter line in card. |
| `T_PLASMA_BOLT` | `1` | no_annotation / assumed_static | VARIABLE | P9-6 | `game/addons/tome-orcs/tome-orcs/data/talents/celestial/energies.lua:170,172-192,217` | Variable text (current positive/negative-energy dependent darkness damage); note `damDesc(DARKNESS, combatTalentSpellDamage(t, 50, 270) * negpart)` with `negpart = getNegPart(self, t)` piecewise formula; `%0.2f`. | getNegPart depends on positive/negative energy, fatigue, max energies; baseline 0.00 is not a constant. |
| `T_PLASMA_BOLT` | `2` | no_annotation / assumed_static | STATIC_LITERAL | P9-2 | `game/addons/tome-orcs/tome-orcs/data/talents/celestial/energies.lua:155-219` | Literal `1`; `%d` display. | Source-proven constant; verify precise getter line in card. |
| `T_PLASMA_BOLT` | `3` | no_annotation / assumed_static | VARIABLE | P9-7 | `game/addons/tome-orcs/tome-orcs/data/talents/celestial/energies.lua:171-192,215,217` | Variable text (current-energy dependent movement slow); note `100 * min(combatTalentSpellDamage(t, 0.15, 0.95), 0.5) * negpart`; `%d%%`. | Uses same piecewise getNegPart state as slot 1. |
| `T_SKIRMISHER_THE_ETERNAL_WARRIOR` | `2` | no_annotation / assumed_static | STATIC_LITERAL | P9-2 | `game/modules/tome/data/talents/techniques/tireless-combatant.lua:204-206,232-239` | Literal `3` (getDuration); `%d` display. |  |
| `T_SKIRMISHER_THE_ETERNAL_WARRIOR` | `3` | no_annotation / assumed_static | STATIC_LITERAL | P9-2 | `game/modules/tome/data/talents/techniques/tireless-combatant.lua:207-209,232-239` | Literal `5` (getMax); `%d` display. |  |
| `T_SKIRMISHER_THE_ETERNAL_WARRIOR` | `4` | no_annotation / assumed_static | STATIC_LITERAL | P9-2 | `game/modules/tome/data/talents/techniques/tireless-combatant.lua:210-216,236-239` | Literal `19` (getMult(self,t,true)=1.2; (1.2-1)*100 displays 19 via Lua float truncation); `%d%%` display. | Verify rendered integer 19 vs intended 20; use frozen observed display token. |
| `T_WEAKNESS` | `1` | no_annotation / assumed_static | STATIC_LITERAL | P9-2 | `game/modules/tome/data/talents/cursed/gloom.lua:138-139,151-153` | Literal `3` (getDuration); `%d` display. |  |
| `T_WEAKNESS` | `3` | no_annotation / assumed_static | STATIC_LITERAL | P9-2 | `game/modules/tome/data/talents/cursed/gloom.lua:142-143,151-153` | Literal `2` (getHateBonus); `%d` display. |  |
| `T_WEAKNESS` | `4` | needs_manual / no_source_candidate | CARRIER | P9-5 | `game/modules/tome/data/talents/cursed/gloom.lua:29-32,150,153` | Carrier `{{cs\|Talent Level of Gloom + Talent Level of Weakness + Talent Level of Mindrot + Talent Level of Sanctuary\|1\|1\|40\|20\|0.7}}`; `%d` display. | Sibling Gloom talent-level x labels are plain-text approved labels (phase-7 D1 precedent); missing/unlearned levels are 0; verify context guard. |
| `T_BOULDER_ROCK` | `3` | no_annotation / assumed_static | STATIC_LITERAL | P9-2 | `game/modules/tome/data/talents/spells/deeprock.lua:89,92; game/modules/tome/data/talents/misc/npcs.lua:1154,1181; game/modules/tome/class/Actor.lua:6809` | Literal `100` (nested Throw Boulder usage speed Standard 100% of a turn); `%d%%` display. |  |
| `T_BOULDER_ROCK` | `5` | needs_manual / unverified_x | CARRIER | P9-5 | `game/modules/tome/data/talents/spells/deeprock.lua:89,92; game/modules/tome/data/talents/misc/npcs.lua:1167,1181` | Carrier `{{cs\|Strength * (2 * Raw Talent Level)\|12\|0\|262\|500}}`; `%0.2f` display. | Nested Throw Boulder damage; verify nested getTalentFullDescription addlevel = 2*Raw Talent Level and Strength free-text label; fall back to variable note if contexts differ. |
| `T_BOULDER_ROCK` | `7` | no_annotation / assumed_static | STATIC_LITERAL | P9-2 | `game/modules/tome/data/talents/spells/deeprock.lua:89,92; game/modules/tome/data/talents/misc/npcs.lua:1160,1181` | Literal `1` (nested Throw Boulder radius field); `%d` display. |  |
| `T_SOLIPSISM` | `2` | no_annotation / expression_unverified | CARRIER | P9-4 | `game/modules/tome/data/talents/psionic/solipsism.lua:31-36,57,61,63` | Carrier `100 - (100 - {{ctl\|50\|3\|11}}) / (1 + (1 + Character Level) / 80)`; `%0.1f%%` display. | Uses existing Character Level label and ctl template; math order preserves no floor. |
| `T_SOLIPSISM` | `3` | no_annotation / expression_unverified | LITERAL | P9-3 | `game/modules/tome/data/talents/psionic/solipsism.lua:32,35,61,63` | Literal `100 * (1 - 1 / (1 + (1 + Character Level) / 80))`; `%0.1f%%` display. | Pure Character Level formula; no template needed. |
| `T_SOLIPSISM` | `5` | no_annotation / ambiguous_call | VARIABLE | P9-7 | `game/modules/tome/data/talents/psionic/solipsism.lua:44,58,63` | Variable text (accumulated solipsism threshold); note `(self.solipsism_threshold or 0) * 100`; `%d%%`. | Threshold accumulates from learning Solipsism/Balance/other talents; baseline 0 is not a constant. |
| `T_CHARGED_AURA` | `1` | no_annotation / assumed_static | STATIC_LITERAL | P9-2 | `game/modules/tome/data/talents/psionic/projection.lua:27-29,536,542` | Literal `0.5` (aura_mastery returns 0.5); `%0.1f` display. | Commented historical scaling is inactive. |
| `T_CHARGED_AURA` | `3` | no_annotation / assumed_static | STATIC_LITERAL | P9-2 | `game/modules/tome/data/talents/psionic/projection.lua:27-29,537,542` | Literal `0.5` (aura_mastery returns 0.5); `%0.1f` display. |  |
| `T_CHARGED_AURA` | `4` | no_annotation / assumed_static | STATIC_LITERAL | P9-2 | `game/modules/tome/data/talents/psionic/projection.lua:389,424-426,538,542` | Literal `6` (spikecost = sustain_psi * 2 / 3 = 20/3; `%d` truncates 6); `%d` display. | Exact truncation to 6. |
| `T_CHARGE_LEECH` | `0` | no_annotation / expression_unverified | VARIABLE | P9-7 | `game/modules/tome/data/talents/psionic/voracity.lua:168-171,209,212` | Variable text (current-Psi lightning damage); note `damDesc(LIGHTNING, combatTalentMindDamage(t, 20, 130) * max(0.5, 1.5 - currentPsi/maxPsi))`; `%0.1f`. | Current Psi/max Psi and Mindpower dependent; baseline 29.7 not constant. |
| `T_CHARGE_LEECH` | `4` | no_annotation / expression_unverified | LITERAL | P9-3 | `game/modules/tome/data/talents/psionic/voracity.lua:172-175,209,212` | Literal `combatTalentLimit(1.5 * Talent Level, 100, 25, 50)`; `%d%%` display. | Max daze chance at psi=0; ctl template fixes x=Talent Level so plain literal helper notation is used. |
| `T_CHARGE_LEECH` | `5` | no_annotation / expression_unverified | VARIABLE | P9-7 | `game/modules/tome/data/talents/psionic/voracity.lua:164-167,210,212` | Variable text (current-Psi leech); note `combatTalentScale(t, 10, 20) * max(0.5, 1.5 - currentPsi/maxPsi)`; `%d`. | Current Psi/max Psi dependent; baseline 11 is not constant. |
| `T_POISON_STORM` | `0` | no_annotation / assumed_static | STATIC_LITERAL | P9-2 | `game/modules/tome/data/talents/corruptions/blight.lua:152-219` | Literal `4`; `%d` display. | Source-proven constant; verify precise getter line in card. |
| `T_POISON_STORM` | `4` | no_annotation / expression_unverified | CARRIER | P9-4 | `game/modules/tome/data/talents/corruptions/blight.lua:168-173,209-217` | Carrier `150 * {{cts\|15\|40}} / ({{cts\|15\|40}} + 50)`; `%d%%` display truncates. | power = combatTalentScale(t, 15, 40); heal_factor = 150*power/(power+50). |
| `T_POISON_STORM` | `6` | no_annotation / expression_unverified | CARRIER | P9-4 | `game/modules/tome/data/talents/corruptions/blight.lua:168-173,209-217` | Carrier `50 * {{cts\|15\|40}} / ({{cts\|15\|40}} + 26)`; `%d%%` display truncates. | power = combatTalentScale(t, 15, 40); fail = 50*power/(power+26). |
| `T_THERMAL_LEECH` | `2` | no_annotation / expression_unverified | LITERAL | P9-3 | `game/modules/tome/data/talents/psionic/voracity.lua:112-115,139-143` | Literal `ceil(combatTalentScale(1.5 * Talent Level, 1.3, 3.2))`; `%d` display. | Max duration at psi=0 (getDur(t,0)); cts template cannot scale x by 1.5. |
| `T_THERMAL_LEECH` | `3` | no_annotation / expression_unverified | VARIABLE | P9-7 | `game/modules/tome/data/talents/psionic/voracity.lua:108-111,139-143` | Variable text (current-Psi cold damage); note `damDesc(COLD, combatTalentMindDamage(t, 20, 130) * max(0.5, 1.5 - currentPsi/maxPsi))`; `%0.1f`. | Current Psi/max Psi and Mindpower dependent. |
| `T_THERMAL_LEECH` | `5` | no_annotation / expression_unverified | VARIABLE | P9-7 | `game/modules/tome/data/talents/psionic/voracity.lua:104-107,141-143` | Variable text (current-Psi leech); note `combatTalentScale(t, 10, 20) * max(0.5, 1.5 - currentPsi/maxPsi)`; `%d`. | Current Psi/max Psi dependent. |
| `T_TWILIT_ECHOES` | `1` | no_annotation / assumed_static | STATIC_LITERAL | P9-2 | `game/addons/tome-orcs/tome-orcs/data/talents/celestial/void.lua:133,150-154` | Literal `0.10` (getSlowPer=0.001, displayed *100 with %0.2f); `%0.2f%%` display. |  |
| `T_TWILIT_ECHOES` | `2` | no_annotation / assumed_static | STATIC_LITERAL | P9-2 | `game/addons/tome-orcs/tome-orcs/data/talents/celestial/void.lua:131,146,154` | Literal `3` (getEchoDur); `%d` display. |  |
| `T_TWILIT_ECHOES` | `5` | no_annotation / assumed_static | STATIC_LITERAL | P9-2 | `game/addons/tome-orcs/tome-orcs/data/talents/celestial/void.lua:131,146,154` | Literal `3` (getEchoDur, second echo duration); `%d` display. |  |
| `T_STALK` | `0` | no_annotation / assumed_static | STATIC_LITERAL | P9-2 | `game/modules/tome/data/talents/cursed/endless-hunt.lua:42-44,84-91` | Literal `40` (getDuration); `%d` display. |  |
| `T_STALK` | `3` | no_annotation / assumed_static | STATIC_LITERAL | P9-2 | `game/modules/tome/data/talents/cursed/endless-hunt.lua:45-48,82-91` | Literal `0.50` from getHitHateChange(bonus=1)=0.5*min(1,3); `%0.2f` display. | Description fixes bonus level 1. |
| `T_STALK` | `9` | no_annotation / assumed_static | STATIC_LITERAL | P9-2 | `game/modules/tome/data/talents/cursed/endless-hunt.lua:45-48,82-91` | Literal `1.50` from getHitHateChange(bonus=3)=0.5*min(3,3); `%0.2f` display. | Description fixes bonus level 3. |
| `T_AURA_OF_SILENCE` | `0` | no_annotation / assumed_static | STATIC_LITERAL | P9-2 | `game/modules/tome/data/talents/gifts/antimagic.lua:75,111,117` | Literal `3` (getduration); `%d` display. |  |
| `T_AURA_OF_SILENCE` | `1` | no_annotation / assumed_static | STATIC_LITERAL | P9-2 | `game/modules/tome/data/talents/gifts/antimagic.lua:74,110-111,117` | Literal `3` (radius); `%d` display. |  |
| `T_AURA_OF_SILENCE` | `2` | no_annotation / assumed_static | STATIC_LITERAL | P9-2 | `game/modules/tome/data/talents/gifts/antimagic.lua:76,112,117` | Literal `6` (getFloorDuration); `%d` display. |  |
| `T_AURA_OF_SILENCE` | `3` | no_annotation / expression_unverified | CARRIER | P9-4 | `game/modules/tome/data/talents/gifts/antimagic.lua:19-21,77,111-117; game/modules/tome/class/interface/Combat.lua:2152-2158,1771-1777` | Carrier `max({{ctmd\|1\|110}}, {{ctpd\|1\|110}})`; `%0.2f` display. | Reuse F2c-1 max(ctmd, ctpd) helper; unlike F2c-1, slot displays %0.2f so no outer floor. |
| `T_DEEPROCK_FORM` | `0` | no_annotation / conditional_fragment | ARTIFACT | P9-8 | `game/modules/tome/data/talents/spells/deeprock.lua:52-54,60` | Exclude exact slot with reason `conditional_fragment_artifact`; do not emit a formula. | Baseline-absent conditional Mountainhewn immunity clause; description unchanged except no placeholder; pagegen strictness preserved. |
| `T_DEEPROCK_FORM` | `1` | no_annotation / expression_unverified | LITERAL | P9-3 | `game/modules/tome/data/talents/spells/deeprock.lua:32,57,60` | Literal `floor(combatLimit(combatTalentSpellDamage(t, 10, 150), 30, 5, 0, 15.3, 103))`; `%d` display. | Plain helper notation, no nested template inside cl x. |
| `T_DEEPROCK_FORM` | `4` | no_annotation / expression_source_unavailable | CARRIER | P9-4 | `game/modules/tome/data/talents/spells/deeprock.lua:34,58,60` | Carrier `{{ctl\|100\|6.6\|13}}`; `%0.1f%%` display. | No floor in source; getPen = combatTalentLimit(t, 100, 6.6, 13). |
| `T_DEEPROCK_FORM` | `6` | no_annotation / expression_source_unavailable | CARRIER | P9-4 | `game/modules/tome/data/talents/spells/deeprock.lua:35,58,60` | Carrier `{{cts\|7.3\|11.5\|0.75}}`; `%d` display truncates. | getArmor = combatTalentScale(t, 7.3, 11.5, 0.75). |
| `T_SPLIT` | `1` | no_annotation / expression_unverified | CARRIER | P9-4 | `game/addons/tome-cults/tome-cults/data/talents/demented/timethief.lua:187-188,307-314` | Carrier `80 - floor({{ctl\|40\|5\|20}})`; `%d%%` display. | getPower = floor(combatTalentLimit(t,40,5,20)); res = 80 - power. |
| `T_SPLIT` | `2` | no_annotation / ambiguous_composition | CARRIER | P9-4 | `game/addons/tome-cults/tome-cults/data/talents/demented/timethief.lua:188,301,307-314` | Carrier `40 + floor({{ctl\|40\|5\|20}})`; `%d%%` display. | getPower = floor(combatTalentLimit(t,40,5,20)); dam = 40 + power. |
| `T_SPLIT` | `3` | no_annotation / ambiguous_composition | CARRIER | P9-4 | `game/addons/tome-cults/tome-cults/data/talents/demented/timethief.lua:188,239,307-314` | Carrier `20 + floor({{ctl\|40\|5\|20}})`; `%d%%` display. | getPower = floor(combatTalentLimit(t,40,5,20)); life = 20 + power. |
| `T_SPLIT` | `4` | no_annotation / ambiguous_composition | CARRIER | P9-4 | `game/addons/tome-cults/tome-cults/data/talents/demented/timethief.lua:188,301,307-314` | Carrier `40 + floor({{ctl\|40\|5\|20}})`; `%d%%` display. | Same dam expression as slot 2. |
| `T_MUTATED_HAND` | `0` | no_annotation / assumed_static | ARTIFACT | P9-8 | `game/addons/tome-cults/tome-cults/data/talents/demented/tentacles.lua:55-64,70-80; game/modules/tome/class/Object.lua:832,854` | Exclude exact slot with reason `nested_format_artifact`; do not emit a formula. | Nested descCombat `%d%% %s` stat line `100% Mag` inside outer `%s`; same precedent as phase-8 D1 T_DREAM_HAMMER:0. |
| `T_MUTATED_HAND` | `6` | no_annotation / assumed_static | STATIC_LITERAL | P9-2 | `game/addons/tome-cults/tome-cults/data/talents/demented/tentacles.lua:36,67,80` | Literal `30` (getDamage); `%d` display. |  |
| `T_MUTATED_HAND` | `7` | no_annotation / expression_unverified | LITERAL | P9-3 | `game/addons/tome-cults/tome-cults/data/talents/demented/tentacles.lua:37,68,80` | Literal `100 * sqrt(Talent Level / 5) / 1.5`; `%d%%` display. | Same exact sqrt shape as T_PSYSHOT:0. |
| `T_MUTATED_HAND` | `8` | no_annotation / assumed_static | STATIC_LITERAL | P9-2 | `game/addons/tome-cults/tome-cults/data/talents/demented/tentacles.lua:38,80` | Literal `10` (getInsanityBonus); `%d` display. |  |
| `T_DISRUPTION_SHIELD` | `2` | no_annotation / assumed_static | VARIABLE | P9-7 | `game/modules/tome/data/talents/spells/arcane.lua:159-167,337-347` | Variable text (total mana pool/sustains dependent max damage); note `getMaxDamage = min(max_mana + sum(sustain_mana), combatTalentLimit(t,1200,400,1000)) * 2`; `%d`. | Depends on max mana and active sustain costs; baseline 200 is not constant. |
| `T_DISRUPTION_SHIELD` | `3` | no_annotation / assumed_static | VARIABLE | P9-7 | `game/modules/tome/data/talents/spells/arcane.lua:155,337-347` | Variable text (Aether Avatar state dependent radius); note `hasEffect(EFF_AETHER_AVATAR) and 10 or 5`; `%d`. | Conditional on active Aether Avatar; baseline 5 is not a constant. |
| `T_DISRUPTION_SHIELD` | `5` | no_annotation / assumed_static | VARIABLE | P9-7 | `game/modules/tome/data/talents/spells/arcane.lua:345-347` | Variable text (current shield power); note `self.disruption_shield_power or 0`; `%d`. | Live runtime shield power, depleted by hits. |
| `T_DISRUPTION_SHIELD` | `6` | no_annotation / assumed_static | VARIABLE | P9-7 | `game/modules/tome/data/talents/spells/arcane.lua:346-347` | Variable text (current stored energy); note `self.disruption_shield_storage or 0`; `%d`. | Live runtime stored energy; dissipates out of combat. |
| `T_HEAVY_WEAPON_EXPERTISE` | `0` | no_annotation / expression_unverified | VARIABLE | P9-7 | `game/addons/tome-orcs/tome-orcs/data/talents/steam/heavy-weapons.lua:604,606-611,776,784` | Variable text (Flamethrower/Flame Jet dependent damage); note `ftdam = (T_FLAME_JET.getDamage(self, flamethrower) * (1 + combatTalentLimit(t,100,20,50)/100)) * 100`; `%d%%`. | Depends on player's T_FLAME_JET level/mastery and this talent's level. |
| `T_HEAVY_WEAPON_EXPERTISE` | `3` | no_annotation / expression_unverified | VARIABLE | P9-7 | `game/addons/tome-orcs/tome-orcs/data/talents/steam/heavy-weapons.lua:604,614-619,779,785` | Variable text (Shockstaff/Stormstrike dependent damage); note `sdam = (T_STORMSTRIKE.getDamage(self, shockstaff) * (1 + combatTalentLimit(t,100,20,50)/100)) * 100`; `%d%%`. | Depends on player's T_STORMSTRIKE level/mastery and this talent's level. |
| `T_HEAVY_WEAPON_EXPERTISE` | `5` | no_annotation / assumed_static | STATIC_LITERAL | P9-2 | `game/addons/tome-orcs/tome-orcs/data/talents/steam/heavy-weapons.lua:621,781,788` | Literal `4` (getBoltgunAttacks); `%d` display. |  |
| `T_HEAVY_WEAPON_EXPERTISE` | `6` | no_annotation / expression_unverified | VARIABLE | P9-7 | `game/addons/tome-orcs/tome-orcs/data/talents/steam/heavy-weapons.lua:604,622-627,780,786` | Variable text (Boltgun/Flechette Burst dependent damage); note `bdam = (T_FLECHETTE_BURST.getDamage(self, boltgun) * (1 + combatTalentLimit(t,100,20,50)/100) / 2.5) * 100`; `%d%%`. | Depends on player's T_FLECHETTE_BURST level/mastery and this talent's level. |
| `T_KINETIC_AURA` | `1` | no_annotation / assumed_static | STATIC_LITERAL | P9-2 | `game/modules/tome/data/talents/psionic/projection.lua:27-29,249,258` | Literal `0.5` (aura_mastery); `%0.1f` display. |  |
| `T_KINETIC_AURA` | `3` | no_annotation / assumed_static | STATIC_LITERAL | P9-2 | `game/modules/tome/data/talents/psionic/projection.lua:27-29,249,258` | Literal `0.5` (aura_mastery); `%0.1f` display. |  |
| `T_KINETIC_AURA` | `4` | no_annotation / assumed_static | STATIC_LITERAL | P9-2 | `game/modules/tome/data/talents/psionic/projection.lua:145,181-183,250,258` | Literal `6` (spikecost = sustain_psi * 2 / 3 = 20/3; `%d` truncates); `%d` display. |  |
| `T_KINETIC_AURA` | `5` | no_annotation / assumed_static | STATIC_LITERAL | P9-2 | `game/modules/tome/data/talents/psionic/projection.lua:164,254,258` | Literal `6` (getSpikedRange returns 6); `%d` display. |  |
| `T_THERMAL_AURA` | `1` | no_annotation / assumed_static | STATIC_LITERAL | P9-2 | `game/modules/tome/data/talents/psionic/projection.lua:27-29,369,378` | Literal `0.5` (aura_mastery); `%0.1f` display. |  |
| `T_THERMAL_AURA` | `3` | no_annotation / assumed_static | STATIC_LITERAL | P9-2 | `game/modules/tome/data/talents/psionic/projection.lua:27-29,369,378` | Literal `0.5` (aura_mastery); `%0.1f` display. |  |
| `T_THERMAL_AURA` | `4` | no_annotation / assumed_static | STATIC_LITERAL | P9-2 | `game/modules/tome/data/talents/psionic/projection.lua:269,310-311,370,378` | Literal `6` (spikecost = sustain_psi * 2 / 3 = 20/3; `%d` truncates); `%d` display. |  |
| `T_THERMAL_AURA` | `5` | no_annotation / assumed_static | STATIC_LITERAL | P9-2 | `game/modules/tome/data/talents/psionic/projection.lua:293,367,378` | Literal `6` (getSpikedRadius returns 6); `%d` display. |  |
| `T_TRAP_MASTERY` | `0` | no_annotation / expression_unverified | LITERAL | P9-3 | `game/modules/tome/data/talents/cunning/traps.lua:566,665` | Literal `min(3, max(1, Raw Talent Level))` (`util.bound(raw, 1, 3)`); `%d` display. | Number of prepared traps; raw talent level clamped to 1..3. |
| `T_TRAP_MASTERY` | `3` | needs_manual / no_source_candidate | CARRIER | P9-5 | `game/modules/tome/data/talents/cunning/traps.lua:73,102-106,565,665` | Carrier `max(1, {{cs\|Talent Level * Cunning\|10\|3.75\|75\|125\|0.25}})`; `%d` display truncates. | trapPower uses combatScale(getTalentLevel(T_TRAP_MASTERY) * getCun(25,true), 10, 3.75, 75, 125, 0.25); verify Cunning label and exact x. |
| `T_TRAP_MASTERY` | `4` | needs_manual / no_source_candidate | CARRIER | P9-5 | `game/modules/tome/data/talents/cunning/traps.lua:73,565,636,665` | Carrier `1.25 * max(1, {{cs\|Talent Level * Cunning\|10\|3.75\|75\|125\|0.25}})`; `%d` display truncates. | Disarm power = getPower * 1.25; same Cunning/talent-level carrier caveat as slot 3. |
| `T_TRAP_MASTERY` | `6` | no_annotation / expression_unverified | CARRIER | P9-5 | `game/modules/tome/data/talents/cunning/traps.lua:84,102-106,564,665,763,777` | Carrier `min(100, 10 * {{trap\|25\|100\|Cun}} + min(25, Talent Level of Trap Launcher))`; `%d%%` display. | trap_stealth chance; add preserved note for Trap Priming controlling mastery endpoints 12/60 and verify unknown Trap Launcher behaves as 0. |
| `T_UNSEEN_FORCE` | `2` | no_annotation / expression_unverified | LITERAL | P9-3 | `game/modules/tome/data/talents/cursed/force-of-will.lua:343-344,362-364,367` | Literal `combatTalentScale(Talent Level, 25, 150) % 100`; `%d%%` display. | Residual chance after floor(secondHitChance/100) hits; modulo 100 of cts. |
| `T_UNSEEN_FORCE` | `4` | no_annotation / assumed_static | STATIC_LITERAL | P9-2 | `game/modules/tome/data/talents/cursed/force-of-will.lua:326,367` | Literal `5` (talent range field); `%d` display. |  |
| `T_UNSEEN_FORCE` | `6` | no_annotation / assumed_static | STATIC_LITERAL | P9-2 | `game/modules/tome/data/talents/cursed/force-of-will.lua:331-333,367` | Literal `2` (getKnockback); `%d` display. |  |
| `T_UNSEEN_FORCE` | `8` | no_annotation / assumed_static | VARIABLE | P9-7 | `game/modules/tome/data/talents/cursed/force-of-will.lua:367` | Variable text (current critical damage bonus); note `self.combat_critical_power or 0`; `%d%%`. | Sheet crit power depends on equipment/talents/passives; baseline 0 is not constant. |
| `T_PURGING_TRAP` | `0` | no_annotation / expression_unverified | CARRIER | P9-5 | `game/modules/tome/data/talents/cunning/traps.lua:102-106,1860,1948-1960` | Carrier `25 + 25 * {{trap\|25\|100\|Wil}}`; `%d` display. | base = 25 + 25 * trap_effectiveness(self, t, "wil"); add note for Trap Priming controlling mastery endpoints 12/60, preserve exact trap template. |
| `T_PURGING_TRAP` | `1` | no_annotation / expression_unverified | CARRIER | P9-5 | `game/modules/tome/data/talents/cunning/traps.lua:102-106,1860,1948-1960` | Carrier `(25 + 25 * {{trap\|25\|100\|Wil}}) / 2`; `%d` display truncates. | base/2 vim; same Trap Priming endpoints note as slot 0. |
| `T_PURGING_TRAP` | `2` | no_annotation / expression_unverified | CARRIER | P9-5 | `game/modules/tome/data/talents/cunning/traps.lua:102-106,1860,1948-1960` | Carrier `(25 + 25 * {{trap\|25\|100\|Wil}}) / 4`; `%d` display truncates. | base/4 positive energy; same Trap Priming endpoints note. |
| `T_PURGING_TRAP` | `3` | no_annotation / expression_unverified | CARRIER | P9-5 | `game/modules/tome/data/talents/cunning/traps.lua:102-106,1860,1948-1960` | Carrier `(25 + 25 * {{trap\|25\|100\|Wil}}) / 4`; `%d` display truncates. | base/4 negative energy; same Trap Priming endpoints note. |
| `T_PURGING_TRAP` | `4` | no_annotation / expression_unverified | CARRIER | P9-5 | `game/modules/tome/data/talents/cunning/traps.lua:102-106,1860,1948-1960` | Carrier `25 + 25 * {{trap\|25\|100\|Wil}}` with ARCANE damDesc applied; `%0.2f` display. | damDesc(self, ARCANE, base); same Trap Priming endpoints note. |
| `T_WEAPON_MANIFOLD` | `1` | no_annotation / expression_unverified | VARIABLE | P9-7 | `game/modules/tome/data/talents/chronomancy/temporal-combat.lua:273,291-292; game/modules/tome/data/talents/chronomancy/chronomancer.lua:154-185` | Variable text (Paradox Spellpower/talent-level dependent Fold Fate damage); note `damDesc(TEMPORAL, 7 + getParadoxSpellpower(self, t, 0.092) * combatTalentScale(t, 1, 7))`; `%0.2f`. | Paradox/spellpower state; do not extend Paradox Spellpower atom outside cs/cl x; exact formula stays in note. |
| `T_WEAPON_MANIFOLD` | `11` | no_annotation / assumed_static | STATIC_LITERAL | P9-2 | `game/modules/tome/data/talents/chronomancy/temporal-combat.lua:275,288,291` | Literal `30` (getSlow); `%d%%` display. |  |
| `T_WEAPON_MANIFOLD` | `3` | no_annotation / assumed_static | STATIC_LITERAL | P9-2 | `game/modules/tome/data/talents/chronomancy/temporal-combat.lua:276,286,291` | Literal `30` (getResists); `%d%%` display. |  |
| `T_WEAPON_MANIFOLD` | `5` | no_annotation / expression_unverified | VARIABLE | P9-7 | `game/modules/tome/data/talents/chronomancy/temporal-combat.lua:273,291-292; game/modules/tome/data/talents/chronomancy/chronomancer.lua:154-185` | Variable text (Paradox Spellpower/talent-level dependent Fold Warp physical damage); note `damDesc(PHYSICAL, (7 + getParadoxSpellpower(self, t, 0.092) * combatTalentScale(t, 1, 7)) / 2)`; `%0.2f`. | Half of getDamage; paradox/spellpower state. |
| `T_WEAPON_MANIFOLD` | `6` | no_annotation / expression_unverified | VARIABLE | P9-7 | `game/modules/tome/data/talents/chronomancy/temporal-combat.lua:273,291-292; game/modules/tome/data/talents/chronomancy/chronomancer.lua:154-185` | Variable text (Paradox Spellpower/talent-level dependent Fold Warp temporal damage); note `damDesc(TEMPORAL, (7 + getParadoxSpellpower(self, t, 0.092) * combatTalentScale(t, 1, 7)) / 2)`; `%0.2f`. | Half of getDamage; paradox/spellpower state. |
| `T_WEAPON_MANIFOLD` | `9` | no_annotation / expression_unverified | VARIABLE | P9-7 | `game/modules/tome/data/talents/chronomancy/temporal-combat.lua:273,291-292; game/modules/tome/data/talents/chronomancy/chronomancer.lua:154-185` | Variable text (Paradox Spellpower/talent-level dependent Fold Gravity damage); note `damDesc(PHYSICAL, 7 + getParadoxSpellpower(self, t, 0.092) * combatTalentScale(t, 1, 7))`; `%0.2f`. | Paradox/spellpower state. |

## Measuring the cohort

Use the frozen `ts5-f6/combined-full` rows with `source_root=ts5-f6/overlay`
and the snippet in [`phase9-plan.md`](phase9-plan.md) under "Measurement
path"; pagegen over the 75 ids in `fixtures/cohort-v5.json` is the cohort
metric. No engine rerun is needed. Target final combined state: `75/75` cohort
pages, `1434/1488` all-talent pagegen, `3763` slots = `3272 ok / 70
no_annotation / 19 needs_manual / 5 unsupported / 323 literal / 74 variable`.
Remaining gaps after phase 9: `3` mapped failing pages / `22` blocking slots
(`T_DESTROYER`, `T_THROWING_KNIVES`, `T_GLYPHS`) and `51` unmapped failing
talents. Publication still waits on `Template:Trap` landing and a separate
wiki-edit decision. Base projection is measured again at closeout.

## P9-1 outcome (2026-12-18)

54 static-proven literals emitted with exact-id/reason guards. Rows discovered
as `assumed_static` keep that guard; the three raw `unsupported`
`getTalentMastery` observation rows (`T_RIMEBARK:3`, `T_RITCH_FLAMESPITTER:3`,
`T_SPIDER:3`) accept `unsupported` and emit the constant `10` (Constitution),
not the mis-correlated mastery formula. Projection: `literal 202->256`,
`no_annotation 249->198`, `unsupported 9->6`; cohort `0/75->18/75`; all pagegen
`1359->1377/1488`.

## P9-2 outcome (2026-12-18)

53 static-proven literals including two base-plus-note rows and nested static
rows. D3 `T_NIGHTMARE:4` and `T_SCATTER_SHOT:3` emit literal `20` with the
Sandman reduction / active Aim-Trueshot notes outside `desc=`
(`nightmare.lua:33-38,82,86; slumber.lua:108`;
`archery.lua:348-355,409-412; marksmanship.lua:134; sniper.lua:166`). D7
nested constants `T_BOULDER_ROCK:3` `100` / `:7` `1`, `T_VOLCANIC_ROCK:0` `200`
/ `:4` `100`, and `T_SHIVGOROTH_FORM:3` `100` (the fourth `unsupported`
observation row, accepted via `from_reason`). Frozen display tokens preserved:
`T_SKIRMISHER_THROAT_SMASHER:1` `-49` and
`T_SKIRMISHER_THE_ETERNAL_WARRIOR:4` `19`. Projection: `literal 256->309`,
`no_annotation 198->147`, `needs_manual 29->28`, `unsupported 6->5`; cohort
`18->31/75`; all pagegen `1377->1390/1488`.

## P9-3 outcome (2026-12-18)

14 exact plain literals emitted with exact-id/reason guards and plain helper
notation (no nested template markup inside literal text): four weapon-mastery
sqrt shapes, Luckdrinker piecewise tables, Horrifying Blows conditional slow,
Charge Leech max daze, Thermal Leech max duration, Solipsism Character Level
resistance, Deeprock Form duration, Trap Mastery prepared trap count
(`min(3, max(1, Raw Talent Level))`, `utils.lua:2418-2422`), Unseen Force
residual chance, and D7 `T_SHIVGOROTH_FORM:6`
`5 + combatSpellpower(0.05) + getTalentLevel(t)` after nested Ice Storm
effective-level verification (`water.lua:198,206,225; Actor.lua:6717-6726`).
Projection: `literal 309->323`, `no_annotation 147->133`; cohort `31->37/75`;
all pagegen `1390->1396/1488`.

## P9-4 outcome (2026-12-18)

21 routine existing-template carriers emitted with exact-id/reason guards.
D5 `T_AURA_OF_SILENCE:3` reuses `max({{ctmd|1|110}}, {{ctpd|1|110}})` with no
outer floor; `T_SOLIPSISM:2` keeps `Character Level`;
`T_RIMEBARK:0`/`T_RITCH_FLAMESPITTER:0`/`T_SPIDER:0` keep `Resilience`;
`T_HAYMAKER:2/3` reuse `cl`; Deeprock Form `:4`/`:6` accept raw
`expression_source_unavailable` plus `no_transform_fit`; Split rows reuse
`ctl` floors; Poison Storm rows reuse `cts` pairs; Trick Shot and Grand
Arrival reuse `cts|...|log`. Projection: `ok 3238->3259`,
`no_annotation 133->114`, `needs_manual 28->26`; cohort `37->48/75`; all
pagegen `1396->1407/1488`.

## P9-5 outcome (2026-12-18)

13 special carriers emitted with exact-id/reason guards. D4 Trap Mastery
detection/disarm reuse `{{cs|Talent Level * Cunning|...}}`; Trap Mastery:6
reuses `{{trap|25|100|Cun}}` with D8 sibling label
`Talent Level of Trap Launcher`; Purging Trap `:0`-`:4` reuse
`(25 + {{trap|25|100|Wil}} * 25)` with `/2` and `/4` transforms; Trap
Mastery:6 and Purging Trap `:0`-`:4` keep the Trap Priming `12/60` endpoints
note outside `desc=`. D8
`T_WEAKNESS:4` uses plain Gloom-family sibling labels in `cs`; D7
`T_BOULDER_ROCK:5` uses reviewed-correlated
`{{cs|Strength * (2 * Raw Talent Level)|12|0|262|500}}`; Shadow Mages:3 gates
on `Talent Level >= 3` and :4 on `floor(Talent Level) >= 3`; Creeping
Darkness:3 reuses the four-raw-level `cs` fragment. Projection:
`ok 3259->3272`, `no_annotation 114->106`, `needs_manual 26->21`; cohort
`48->54/75`; all pagegen `1407->1413/1488`.

## P9-6 outcome (2026-12-18)

18 variable-text state/equipment rows emitted with exact-id/reason guards,
short descriptive plain text that reads in the surrounding sentence, and exact
formula/dependency notes outside `desc=`. `assumed_static` rows route through
the reason-only `SOURCE_PROVEN_STATIC` reclassification to
`equipment_state`/`state_dependent`; `unverified_x`/`ambiguous_call` rows and
the correlated `combatScale` slots (`T_SUPERNOVA:3`,
`T_SKIRMISHER_THROAT_SMASHER:3`) keep their explicit guards. Wording polished in
`2e24dba`; projection unchanged: `variable 38->56`,
`no_annotation 106->90`, `needs_manual 21->19`; cohort `54->65/75`; all pagegen
`1413->1424/1488`.

## P9-7 outcome (2026-12-18)

18 variable-text state rows emitted for Disruption Shield, Thermal/Charge
Leech Psi, Heavy Weapon Expertise sub-talents, Plasma Bolt slow, Solipsism
threshold, and Weapon Manifold Fold damage. Weapon Manifold keeps
`Paradox Spellpower` out of a new atom and preserves the exact
`getParadoxSpellpower` dependency note; wording polished in `7b6e86c`,
`d4fad9f`, and `474a1b6` (no trailing-space text). Projection:
`variable 56->74`, `no_annotation 90->72`; cohort `65->73/75`; all pagegen
`1424->1432/1488`.

## P9-8 outcome (2026-12-18)

Exact artifact exclusions added to `ARTIFACT_SLOT_EXCLUSIONS`:
`T_MUTATED_HAND:0` with reason `nested_format_artifact`
(`tentacles.lua:55-64,70-80; Object.lua:832,854`) and
`T_DEEPROCK_FORM:0` with reason `conditional_fragment_artifact`
(`deeprock.lua:52-54,60`). Exported/declared slots and
`talents[tid]["slots"]` exclude both; pagegen missing-placeholder strictness
preserved; descriptions unchanged except no placeholder; raw records stay
private. Comment typo fixed in `188a385`. Projection: total slots `3765->3763`,
`no_annotation 72->70`, other buckets unchanged; cohort `73->75/75`; all pagegen
`1432->1434/1488`.

## P9-9 outcome (2026-12-18)

Final combined projection over frozen `ts5-f6` `combined-full` rows with
`source_root=ts5-f6/overlay`: `3,763` slots = `3,272 ok / 70 no_annotation /
19 needs_manual / 5 unsupported / 323 literal / 74 variable`; cohort v5 pagegen
`75/75`; all-talent pagegen `1,434/1,488`. Base projection over `base-full`
with pinned `tome-1.7.6`: `2,675` slots = `2,335 ok / 31 no_annotation / 19
needs_manual / 5 unsupported / 234 literal / 51 variable`; base pagegen
`1,009/1,040`. Remaining gaps: 3 mapped failing pages / 22 blocking slots
(`T_DESTROYER`, `T_THROWING_KNIVES`, `T_GLYPHS`) and 51 unmapped failing
talents. Tests: 680 run, 677 pass, 3 skip. Full report:
[`phase9-report.md`](phase9-report.md).
