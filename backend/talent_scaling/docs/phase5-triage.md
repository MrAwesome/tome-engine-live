# Phase 5 root-cause triage (card A1)

Status: read-only triage of the 75 mapped pages with no `ok` slot. Computed
from `/tmp/opencode/ts5-p0/combined-full/{slots,talents}.json`,
`/tmp/opencode/ts5-p0/base-full/{slots,talents}.json`, and
`/tmp/opencode/ts5-p0/audit.json`; source citations are from the pinned
`tome-1.7.6` worktree and `game/addons`. No engine run, no code, fixture,
artifact, or wiki edit.

Scope: **75 pages / 120 slots**. The page list is exactly the audit mapped
pages with `comparable_slots == 0` and `excluded_shape_slots == 0`. All 120
slots belonging to those talents are in scope; 103 are base and 17 are DLC.

## Reconciliation

| Bucket | Slots | Status detail |
| --- | ---: | --- |
| static | 18 | `no_annotation` / `assumed_static` |
| sampled | 86 | 49 `conditional_value`, 36 `expression_unverified`, 1 `ambiguous_transform` |
| manual | 15 | 8 `no_source_candidate`, 7 `unverified_x` |
| unsupported | 1 | `call arguments differ between discovery contexts` |
| **Total** | **120** | |

The 75 pages split 8 all-static (10 slots), 57 all-no-annotation (90 slots),
7 all-manual (13 slots), 2 mixed (6 slots), and 1 unsupported (1 slot):
`8+57+7+2+1 = 75` pages; `10+90+13+6+1 = 120` slots. The slot identity above
is the authoritative bucket reconciliation: `18 + 86 + 15 + 1 = 120`.

### Per-root-cause counts

| Root-cause class | Slots |
| --- | ---: |
| STATIC | 9 |
| DYNAMIC | 7 |
| CONDITIONAL | 25 |
| ACCESSOR | 35 |
| COMPOSITE | 29 |
| MISSING_X | 11 |
| RANDOM | 2 |
| INSTABILITY | 2 |
| **Total** | **120** |

| Table label | Required root-cause class | Slots |
| --- | --- | ---: |
| `STATIC` | static proof needed | 9 |
| `DYNAMIC` | state/equipment dependent (extension) | 7 |
| `CONDITIONAL` | conditional value | 25 |
| `ACCESSOR` | unobserved accessor/helper | 35 |
| `COMPOSITE` | composite arithmetic | 29 |
| `MISSING_X` | missing `x` source expression | 11 |
| `RANDOM` | stubbed randomness | 2 |
| `INSTABILITY` | extraction instability | 2 |
| `STRING` | string composition | 0 |
| `SHAPE` | unsupported template shape | 0 |
| **Total** | | **120** |

`string composition` and `unsupported template shape` are part of the
taxonomy but have **0** slots here: no in-scope slot is a text slot, and the
one `unsupported` slot is an argument-aggregation failure, not an
unrepresentable fragment shape.

## Confirmed shared causes and citations

1. **Trap effectiveness** (14 sampled slots, 8 pages). `trap_effectiveness`
   (`data/talents/cunning/traps.lua:102-105`) is
   `(1 + getTrapMastery/100) * combatStatScale(stat, 1, 5)`, with Trap Mastery
   at `:564` (or Trap Priming at `:777`), and each trap applies a local linear
   term (`:873, :951, :1089, :1193, :1407, :1486, :1576, :1984, :2175`).
2. **Anomaly Paradox Spellpower x** (11 manual slots, 6 pages).
   `getParadoxSpellpower` (`data/talents/chronomancy/chronomancer.lua:173-184`)
   is `combatSpellpower(pm)`, `pm = sqrt(paradox/300)` bounded `0.5..1.5`
   (`:154-162`). The wiki already spells this as the free-text atom
   `Paradox Spellpower`; `{{CS|Paradox Spellpower|...}}` exists on the cache
   page. No new template.
3. **Weapon-mastery / Psiblades sqrt** (12 slots, 8 pages).
   `getPercentInc = sqrt(getTalentLevel/5)/1.5`; displayed `100*inc`
   (`techniques/combat-training.lua:184,203`, `techniques/sling.lua:29`,
   `spells/staff-combat.lua:99`, `orcs/.../butchery.lua:26`,
   `chronomancy/guardian.lua:28`, `techniques/unarmed-training.lua:66`).
   Psiblades additionally `1.076+0.324*sqrt(TL)` and `0.65+0.51*sqrt(TL)`
   (`gifts/mindstar-mastery.lua:35-37`). The wiki cache already carries these
   as literal formula text with `Talent Level`.
4. **`combatTalentPhysicalMindDamage` max** (5 slots, 3 pages).
   `max(ctmd, ctpd)` at `gifts/antimagic.lua:19-21`, used by Antimagic Shield
   `:31`, Resolve `:31`, Mana Clash `:191`. Each branch is an existing damage
   template; only the `max` needs literal spelling.
5. **Conditional no-call formulas** (22 sampled + 2 static slots). Direct
   talent-local arithmetic not wrapped in a recorded primitive. Examples:
   `T_BALANCE` `min(0.1+TL*0.1,1)` (`psionic/solipsism.lua:76`),
   `T_BLOOM_HEAL` `7+Wil*0.5` (`misc/objects.lua:368`), `T_RUINED_EARTH`
   (`cursed/cursed-aura.lua:311-317`), `T_SHADOW_WARRIORS`
   (`cursed/shadows.lua:479-500`), `T_GESTURE_OF_MALICE`
   (`cursed/gestures.lua:220`).
6. **Composite/accessor with a recorded call but no source expansion**
   (17 sampled slots). Includes `cts + ctstd` (`T_UNIFIED_BODY`,
   `techniques/unarmed-training.lua:84-85`), Extension-wrapped scales
   (`T_STATIC_HISTORY`, `T_TWIST_FATE`, `T_SEE_THE_THREADS`, `T_TIME_STOP`),
   and `combatLimit` products (`T_FEED_STRENGTHS`, `T_SELF_SACRIFICE`).
7. **State/equipment values** (7 static slots + 2 static-proof slots).
   `getBlockValue`/`combatShieldBlock` (`misc/objects.lua:276`),
   `best.digspeed` (`:539-541`), inscription data (`orcs/.../other.lua:107`),
   gem power (`spells/explosives.lua:21,202`), worn-item psychometry sum
   (`psionic/mentalism.lua:36`).
8. **Stubbed randomness** (2 manual slots). `getAnomalyDamage` and
   `getAnomalyEffectPower` call `rng.avg` (`anomalies.lua:28-42`); no
   deterministic displayed value exists.
9. **Extraction instability** (2 slots). `T_SHALOREN_SPEED`
   `combatStatScale(max(Dex,Mag),0.1,0.476)` (`misc/races.lua:172`) records
   differing numeric first arguments; `T_OGRE_WRATH` has an ambiguous
   `floor`/scale transform (`misc/races.lua:1084`).

## Per-slot triage

`†` marks the source-review batch: the class comes from the export status/
reason and the primary source location, and the route is the explicit
source-read step rather than a formula asserted here. All other rows have a
source-read formula in the route. `Source (file:line)` is the primary talent
or helper location; it is a starting point, not a claim that the whole formula
lives on that one line.

| Talent | Slot | Status / reason | Current fragment | Source (file:line) | Root-cause class | Deterministic route | Template carrier |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `T_ANOMALY_DISPLACEMENT_SHIELD` | `0` | needs_manual / no_source_candidate | `({{cs\|<x>\|20\|10\|220\|100\|0.75}} * 1.3333)` | `game/modules/tome/data/talents/chronomancy/anomalies.lua:272` | RANDOM | getAnomalyDamage uses rng.avg at anomalies.lua:28-31; keep sampled with stubbed-randomness reason (x also missing) | no: stays sampled (random) |
| `T_ANOMALY_FLAWED_DESIGN` | `0` | needs_manual / no_source_candidate | `{{cl\|<x>\|6\|2\|20\|4\|100}}` | `game/modules/tome/data/talents/chronomancy/anomalies.lua:1356` | MISSING_X | x=getParadoxSpellpower via getAnomalyRadius/Range or anomalies.lua:1020-1021; register as free-text Paradox Spellpower (PM*Spellpower) | yes: cs/cl x |
| `T_ANOMALY_FLAWED_DESIGN` | `1` | needs_manual / no_source_candidate | `({{cs\|<x>\|10\|10\|50\|100\|0.75}} * 0.75)` | `game/modules/tome/data/talents/chronomancy/anomalies.lua:1356` | RANDOM | getAnomalyEffectPower uses rng.avg at anomalies.lua:39-42; keep sampled with stubbed-randomness reason | no: stays sampled (random) |
| `T_ANOMALY_GRAVITY_PULL` | `0` | needs_manual / no_source_candidate | `{{cl\|<x>\|6\|2\|20\|4\|100}}` | `game/modules/tome/data/talents/chronomancy/anomalies.lua:1029` | MISSING_X | x=getParadoxSpellpower via getAnomalyRadius/Range or anomalies.lua:1020-1021; register as free-text Paradox Spellpower (PM*Spellpower) | yes: cs/cl x |
| `T_ANOMALY_REARRANGE` | `0` | needs_manual / no_source_candidate | `{{cl\|<x>\|6\|2\|20\|4\|100}}` | `game/modules/tome/data/talents/chronomancy/anomalies.lua:109` | MISSING_X | x=getParadoxSpellpower via getAnomalyRadius/Range or anomalies.lua:1020-1021; register as free-text Paradox Spellpower (PM*Spellpower) | yes: cs/cl x |
| `T_ANOMALY_TELEPORT` | `0` | needs_manual / no_source_candidate | `{{cl\|<x>\|6\|2\|20\|4\|100}}` | `game/modules/tome/data/talents/chronomancy/anomalies.lua:160` | MISSING_X | x=getParadoxSpellpower via getAnomalyRadius/Range or anomalies.lua:1020-1021; register as free-text Paradox Spellpower (PM*Spellpower) | yes: cs/cl x |
| `T_ANOMALY_TELEPORT` | `1` | needs_manual / no_source_candidate | `{{cl\|<x>\|80\|20\|20\|40\|100}}` | `game/modules/tome/data/talents/chronomancy/anomalies.lua:160` | MISSING_X | x=getParadoxSpellpower via getAnomalyRadius/Range or anomalies.lua:1020-1021; register as free-text Paradox Spellpower (PM*Spellpower) | yes: cs/cl x |
| `T_ANOMALY_TEMPORAL_STORM` | `0` | needs_manual / unverified_x | `({{cs\|<x>\|4\|10\|12\|100\|0.75}} / 4)` | `game/modules/tome/data/talents/chronomancy/anomalies.lua:981` | MISSING_X | x=getParadoxSpellpower via getAnomalyRadius/Range or anomalies.lua:1020-1021; register as free-text Paradox Spellpower (PM*Spellpower) | yes: cs/cl x |
| `T_ANOMALY_TEMPORAL_STORM` | `1` | needs_manual / unverified_x | `({{cs\|<x>\|4\|10\|12\|100\|0.75}} / 2)` | `game/modules/tome/data/talents/chronomancy/anomalies.lua:981` | MISSING_X | x=getParadoxSpellpower via getAnomalyRadius/Range or anomalies.lua:1020-1021; register as free-text Paradox Spellpower (PM*Spellpower) | yes: cs/cl x |
| `T_ANOMALY_TEMPORAL_STORM` | `2` | needs_manual / unverified_x | `({{cs\|<x>\|10\|10\|50\|100\|0.75}} / 3)` | `game/modules/tome/data/talents/chronomancy/anomalies.lua:981` | MISSING_X | x=getParadoxSpellpower via getAnomalyRadius/Range or anomalies.lua:1020-1021; register as free-text Paradox Spellpower (PM*Spellpower) | yes: cs/cl x |
| `T_ANOMALY_TEMPORAL_STORM` | `3` | needs_manual / unverified_x | `{{cs\|<x>\|10\|10\|50\|100\|0.75}}` | `game/modules/tome/data/talents/chronomancy/anomalies.lua:981` | MISSING_X | x=getParadoxSpellpower via getAnomalyRadius/Range or anomalies.lua:1020-1021; register as free-text Paradox Spellpower (PM*Spellpower) | yes: cs/cl x |
| `T_ANTIMAGIC_SHIELD` | `0` | no_annotation / expression_unverified | `<none>` | `game/modules/tome/data/talents/gifts/antimagic.lua:122` | ACCESSOR | Source-read max(ctmd(20,85),ctpd(20,85)); emit max of two templates/literal | yes: ctmd/ctpd + literal max |
| `T_ASSEMBLE` | `0` | no_annotation / expression_unverified | `<none>` | `game/modules/tome/data/talents/spells/master-of-bones.lua:324` † | COMPOSITE | Source-review minion level formula at master-of-bones.lua:324; emit literal once resolver identified | no: literal (A5) |
| `T_BALANCE` | `0` | no_annotation / conditional_value | `<none>` | `game/modules/tome/data/talents/psionic/solipsism.lua:73,98-101` | CONDITIONAL | Literal `min(10 + 10 * Talent Level, 100)`; getBalanceRatio at :73, displayed at :98-101 | no: literal (A5) |
| `T_BALANCE` | `1` | no_annotation / conditional_value | `<none>` | `game/modules/tome/data/talents/psionic/solipsism.lua:73,98-101` | CONDITIONAL | Literal `min(10 + 10 * Talent Level, 100)`; same getBalanceRatio field as slot 0, displayed at :98-101 | no: literal (A5) |
| `T_BALANCE` | `2` | no_annotation / assumed_static | `<none>` | `game/modules/tome/data/talents/psionic/solipsism.lua:44,78,101` | CONDITIONAL | Sampled `state_dependent`; :101 displays min(solipsism_threshold, clarity_threshold or 1)*100, set by on_levelup at :44 and on_learn at :78 | no: stays sampled (state-dependent) |
| `T_BEAR_TRAP` | `0` | no_annotation / expression_unverified | `<none>` | `game/modules/tome/data/talents/cunning/traps.lua:938` | ACCESSOR | Expand trap_effectiveness at traps.lua:102: (1+cts(TrapMastery,25,100)/100)*css(Cun,1,5), then talent-local linear term; exact all-context check | no: trap-effectiveness template (new) |
| `T_BEAR_TRAP` | `1` | no_annotation / expression_unverified | `<none>` | `game/modules/tome/data/talents/cunning/traps.lua:938` | ACCESSOR | Expand trap_effectiveness at traps.lua:102: (1+cts(TrapMastery,25,100)/100)*css(Cun,1,5), then talent-local linear term; exact all-context check | no: trap-effectiveness template (new) |
| `T_BLENDED_THREADS` | `0` | no_annotation / conditional_value | `<none>` | `game/modules/tome/data/talents/chronomancy/threaded-combat.lua:156,203` | CONDITIONAL | Literal `ceil(Talent Level)`; getCount at :156, displayed at :199-206 | no: literal (A5) |
| `T_BLOCK` | `0` | no_annotation / assumed_static | `<none>` | `game/modules/tome/data/talents/misc/objects.lua:251` | DYNAMIC | A2: combatShieldBlock() equipment state; keep sampled with equipment reason | no: stays sampled (equipment) |
| `T_BLOOM_HEAL` | `0` | no_annotation / conditional_value | `<none>` | `game/modules/tome/data/talents/misc/objects.lua:359,364` | CONDITIONAL | Literal `7 + Willpower * 0.5`; setEffect at :359, displayed at :364 | no: literal (A5) |
| `T_BODIES_RESERVE` | `0` | no_annotation / conditional_value | `<none>` | `game/addons/tome-possessors/data/talents/psionic/body-snatcher.lua:28,119` | CONDITIONAL | Literal `min(15, ceil(2 * Talent Level) + 1)`; getMax at :28, displayed at :117-120 | no: literal (A5) |
| `T_CLEAVE` | `0` | needs_manual / unverified_x | `{{cl\|<x>\|100\|0\|0\|79\|500}}` | `game/modules/tome/data/talents/cursed/slaughter.lua:273` | COMPOSITE | Source-read getTalentLevel*Str*getHateMultiplier at slaughter.lua:317; hate 0/100 endpoints, cl free-text x | yes: cl x |
| `T_CLEAVE` | `1` | needs_manual / unverified_x | `{{cl\|<x>\|100\|0\|0\|79\|500}}` | `game/modules/tome/data/talents/cursed/slaughter.lua:273` | COMPOSITE | Source-read same x at hate 100 endpoint; cl free-text x | yes: cl x |
| `T_COMPACT_STEAM_TANK` | `0` | no_annotation / conditional_value | `<none>` | `game/addons/tome-orcs/tome-orcs/data/talents/steam/physics.lua:86-89,93-94` | CONDITIONAL | Literal `floor(5 * Talent Level)`; getPower at :86-88, displayed at :93-94 | no: literal (A5) |
| `T_DEFILING_TOUCH` | `1` | no_annotation / assumed_static | `<none>` | `game/modules/tome/data/talents/cursed/cursed-aura.lua:30` | STATIC | A2: add stronger contexts and prove constant; emit literal | no: literal (A5) |
| `T_DIG_OBJECT` | `0` | no_annotation / assumed_static | `<none>` | `game/modules/tome/data/talents/misc/objects.lua:494` | DYNAMIC | A2: best.digspeed equipment state; keep sampled with equipment reason | no: stays sampled (equipment) |
| `T_DIMENSIONAL_SHIFT` | `0` | no_annotation / conditional_value | `<none>` | `game/modules/tome/data/talents/chronomancy/spacetime-weaving.lua:99,123-126` | CONDITIONAL | Literal `ceil(Talent Level)`; getReduction at :99, displayed at :123-126 | no: literal (A5) |
| `T_DIRGE_OF_FAMINE` | `0` | no_annotation / expression_unverified | `<none>` | `game/modules/tome/data/talents/celestial/dirge.lua:56` | COMPOSITE | Source-read cts(2,6,0.75)*sqrt(character level); emit literal | no: literal (A5) |
| `T_DRAGONSFIRE_TRAP` | `0` | no_annotation / expression_unverified | `<none>` | `game/modules/tome/data/talents/cunning/traps.lua:1558` | ACCESSOR | Expand trap_effectiveness at traps.lua:102: (1+cts(TrapMastery,25,100)/100)*css(Cun,1,5), then talent-local linear term; exact all-context check | no: trap-effectiveness template (new) |
| `T_DRAGONSFIRE_TRAP` | `1` | no_annotation / expression_unverified | `<none>` | `game/modules/tome/data/talents/cunning/traps.lua:1558` | ACCESSOR | Expand trap_effectiveness at traps.lua:102: (1+cts(TrapMastery,25,100)/100)*css(Cun,1,5), then talent-local linear term; exact all-context check | no: trap-effectiveness template (new) |
| `T_DREAM_WALK` | `0` | no_annotation / conditional_value | `<none>` | `game/modules/tome/data/talents/psionic/dreaming.lua:152,188-191` | CONDITIONAL | Literal `max(0, 7 - floor(Talent Level))`; radius at :152 (direct getTalentRadius call), displayed at :188-191 | no: literal (A5) |
| `T_EMERGENCY_STEAM_PURGE` | `0` | no_annotation / assumed_static | `<none>` | `game/addons/tome-orcs/tome-orcs/data/talents/steam/engineering.lua:21` | STATIC | A2: radius literal 3; prove across contexts, emit literal | no: literal (A5) |
| `T_EMERGENCY_STEAM_PURGE` | `1` | no_annotation / expression_unverified | `<none>` | `game/addons/tome-orcs/tome-orcs/data/talents/steam/engineering.lua:21` | COMPOSITE | Source-read getDamage=ctstmd(20,330)*factor; composite, literal/wrapped ctstmd | yes: ctstmd + literal factor |
| `T_EMERGENCY_STEAM_PURGE` | `2` | no_annotation / expression_unverified | `<none>` | `game/addons/tome-orcs/tome-orcs/data/talents/steam/engineering.lua:21` | COMPOSITE | Source-read floor(cts(2,4.5)*factor); composite, literal/wrapped cts | yes: cts + literal factor |
| `T_EMERGENCY_STEAM_PURGE` | `3` | needs_manual / unverified_x | `({{cs\|<x>\|15\|0\|50\|50\|1}} * 2)` | `game/addons/tome-orcs/tome-orcs/data/talents/steam/engineering.lua:21` | MISSING_X | Source-read x=min(self:getSteam(),50) at engineering.lua:30; add steam context atom, cs free-text x | yes: cs x |
| `T_ENTROPY` | `0` | no_annotation / expression_unverified | `<none>` | `game/modules/tome/data/talents/chronomancy/energy.lua:168` | CONDITIONAL | Source-read duration expression; emit literal | no: literal (A5) |
| `T_EXPLOSION_TRAP` | `0` | no_annotation / expression_unverified | `<none>` | `game/modules/tome/data/talents/cunning/traps.lua:1966` | ACCESSOR | Expand trap_effectiveness at traps.lua:102: (1+cts(TrapMastery,25,100)/100)*css(Cun,1,5), then talent-local linear term; exact all-context check | no: trap-effectiveness template (new) |
| `T_FEED` | `0` | no_annotation / conditional_value | `<none>` | `game/modules/tome/data/talents/cursed/dark-sustenance.lua:21` | ACCESSOR | Source-read sqrt(TL)*2 + combatMindpower()*0.02; record Mindpower atom, emit literal | no: literal (A5) |
| `T_FEED_STRENGTHS` | `0` | no_annotation / expression_unverified | `<none>` | `game/modules/tome/data/talents/cursed/dark-sustenance.lua:183` | COMPOSITE | Source-read combatLimit(sqrt(TL)*14 + combatMindpower()*0.15,100,0,0,40,40); emit wrapped cl + Mindpower | yes: cl + literal |
| `T_FLASH_BANG_TRAP` | `0` | no_annotation / expression_unverified | `<none>` | `game/modules/tome/data/talents/cunning/traps.lua:1176` | ACCESSOR | Expand trap_effectiveness at traps.lua:102: (1+cts(TrapMastery,25,100)/100)*css(Cun,1,5), then talent-local linear term; exact all-context check | no: trap-effectiveness template (new) |
| `T_FLASH_BANG_TRAP` | `1` | no_annotation / expression_unverified | `<none>` | `game/modules/tome/data/talents/cunning/traps.lua:1176` | ACCESSOR | Expand trap_effectiveness at traps.lua:102: (1+cts(TrapMastery,25,100)/100)*css(Cun,1,5), then talent-local linear term; exact all-context check | no: trap-effectiveness template (new) |
| `T_FREEZING_TRAP` | `0` | no_annotation / expression_unverified | `<none>` | `game/modules/tome/data/talents/cunning/traps.lua:1470` | ACCESSOR | Expand trap_effectiveness at traps.lua:102: (1+cts(TrapMastery,25,100)/100)*css(Cun,1,5), then talent-local linear term; exact all-context check | no: trap-effectiveness template (new) |
| `T_FREEZING_TRAP` | `1` | no_annotation / expression_unverified | `<none>` | `game/modules/tome/data/talents/cunning/traps.lua:1470` | ACCESSOR | Expand trap_effectiveness at traps.lua:102: (1+cts(TrapMastery,25,100)/100)*css(Cun,1,5), then talent-local linear term; exact all-context check | no: trap-effectiveness template (new) |
| `T_GESTURE_OF_MALICE` | `0` | no_annotation / conditional_value | `<none>` | `game/modules/tome/data/talents/cursed/gestures.lua:211` † | COMPOSITE | Source-read -min(30,(sqrt(TL)-0.5)*12); emit literal | no: literal (A5) |
| `T_GESTURE_OF_MALICE` | `1` | no_annotation / assumed_static | `<none>` | `game/modules/tome/data/talents/cursed/gestures.lua:211` | STATIC | A2: duration literal 5; prove, emit literal | no: literal (A5) |
| `T_GOLEM_ARMOUR` | `1` | no_annotation / conditional_value | `<none>` | `game/modules/tome/data/talents/spells/golem.lua:464` † | ACCESSOR | Source-read getTalentTypeMastery*(TL*1.4-4.2); literal with mastery atom | no: literal (A5) |
| `T_GOLEM_ARMOUR` | `2` | no_annotation / conditional_value | `<none>` | `game/modules/tome/data/talents/spells/golem.lua:464` † | ACCESSOR | Source-read getTalentTypeMastery*(TL*5-15); literal with mastery atom | no: literal (A5) |
| `T_GOLEM_ARMOUR` | `3` | no_annotation / conditional_value | `<none>` | `game/modules/tome/data/talents/spells/golem.lua:464` † | ACCESSOR | Source-read getTalentTypeMastery*(TL*1.9-5.7); literal with mastery atom | no: literal (A5) |
| `T_GOLEM_DESTRUCT` | `0` | no_annotation / assumed_static | `<none>` | `game/modules/tome/data/talents/spells/golem.lua:433` † | STATIC | A2: radius literal 4; prove, emit literal | no: literal (A5) |
| `T_GOLEM_DESTRUCT` | `1` | no_annotation / conditional_value | `<none>` | `game/modules/tome/data/talents/spells/golem.lua:433` † | COMPOSITE | Source-read 50+10*character level via damDesc; emit literal | no: literal (A5) |
| `T_GOLEM_PORTAL` | `0` | no_annotation / conditional_value | `<none>` | `game/modules/tome/data/talents/spells/golemancy.lua:485,508-511` | CONDITIONAL | Literal `min(100, 15 * Raw Talent Level + 25)`; chance at :485, displayed at :508-511 | no: literal (A5) |
| `T_JINXED_TOUCH` | `0` | no_annotation / conditional_value | `<none>` | `game/addons/tome-cults/tome-cults/data/talents/demented/calamity.lua:37-46,66` | CONDITIONAL | Literal piecewise `1 (raw 0-1), 2 (raw 2-3), 3 (raw 4+)`; getSaves at :37-46, displayed at :66 | no: literal (A5) |
| `T_JINXED_TOUCH` | `1` | no_annotation / conditional_value | `<none>` | `game/addons/tome-cults/tome-cults/data/talents/demented/calamity.lua:28-36,66` | CONDITIONAL | Literal piecewise `1 (raw 0-2), 1.5 (raw 3-4), 2 (raw 5+)`; getCrit at :28-36, displayed at :66 | no: literal (A5) |
| `T_KNIFE_MASTERY` | `0` | no_annotation / conditional_value | `<none>` | `game/modules/tome/data/talents/techniques/combat-training.lua:195` | ACCESSOR | Source-read getPercentInc=sqrt(TL/5)/1.5, 100*inc; emit literal | no: literal (A5) |
| `T_LIFE_SUPPORT` | `0` | no_annotation / assumed_static | `<none>` | `game/addons/tome-orcs/tome-orcs/data/talents/steam/other.lua:93` † | DYNAMIC | A2: inscription data power/inc_stat; keep sampled with inscription reason | no: stays sampled (equipment) |
| `T_LIFE_SUPPORT` | `1` | no_annotation / assumed_static | `<none>` | `game/addons/tome-orcs/tome-orcs/data/talents/steam/other.lua:93` † | DYNAMIC | A2: inscription cooldown_mod; keep sampled with inscription reason | no: stays sampled (equipment) |
| `T_MANA_CLASH` | `0` | no_annotation / expression_unverified | `<none>` | `game/modules/tome/data/talents/gifts/antimagic.lua:181` | ACCESSOR | Source-read combatTalentPhysicalMindDamage(t,10,460); max of ctmd/ctpd | yes: ctmd/ctpd + literal max |
| `T_MANA_CLASH` | `1` | no_annotation / expression_unverified | `<none>` | `game/modules/tome/data/talents/gifts/antimagic.lua:181` | ACCESSOR | Source-read base/2; same helper, literal /2 | yes: ctmd/ctpd + literal |
| `T_MANA_CLASH` | `2` | no_annotation / expression_unverified | `<none>` | `game/modules/tome/data/talents/gifts/antimagic.lua:181` | ACCESSOR | Source-read base/4; same helper, literal /4 | yes: ctmd/ctpd + literal |
| `T_MASTER_SUMMONER` | `0` | no_annotation / conditional_value | `<none>` | `game/modules/tome/data/talents/gifts/summon-advanced.lua:30,54-55` | CONDITIONAL | Literal `min(30, max(5, Raw Talent Level / 15 * 100))`; getCooldownReduction at :30 (util.bound), displayed at :54-55 | no: literal (A5) |
| `T_MECHARACHNID_CHASSIS` | `0` | no_annotation / conditional_value | `<none>` | `game/addons/tome-orcs/tome-orcs/data/talents/steam/mecharachnid.lua:658,665,672` | CONDITIONAL | Literal `Raw Talent Level * 3`; getNb at :658, displayed at :665,672 | no: literal (A5) |
| `T_MILITANT_MIND` | `0` | no_annotation / conditional_value | `<none>` | `game/modules/tome/data/talents/misc/races.lua:623` | CONDITIONAL | Source-read getTalentLevel(t)*2; emit literal | no: literal (A5) |
| `T_MOLTEN_METAL` | `0` | no_annotation / conditional_value | `<none>` | `game/addons/tome-orcs/tome-orcs/data/talents/steam/furnace.lua:57` † | COMPOSITE | Source-read 10+TL*7; emit literal | no: literal (A5) |
| `T_MOLTEN_METAL` | `1` | no_annotation / conditional_value | `<none>` | `game/addons/tome-orcs/tome-orcs/data/talents/steam/furnace.lua:57` † | COMPOSITE | Source-read reduction current value; emit literal | no: literal (A5) |
| `T_NIGHTSHADE_TRAP` | `0` | no_annotation / expression_unverified | `<none>` | `game/modules/tome/data/talents/cunning/traps.lua:2161` | ACCESSOR | Expand trap_effectiveness at traps.lua:102: (1+cts(TrapMastery,25,100)/100)*css(Cun,1,5), then talent-local linear term; exact all-context check | no: trap-effectiveness template (new) |
| `T_NIGHTSHADE_TRAP` | `1` | no_annotation / expression_unverified | `<none>` | `game/modules/tome/data/talents/cunning/traps.lua:2161` | ACCESSOR | Expand trap_effectiveness at traps.lua:102: (1+cts(TrapMastery,25,100)/100)*css(Cun,1,5), then talent-local linear term; exact all-context check | no: trap-effectiveness template (new) |
| `T_OGRE_WRATH` | `0` | no_annotation / ambiguous_transform | `<none>` | `game/modules/tome/data/talents/misc/races.lua:1075` † | INSTABILITY | Source-read floor(combatStatScale(str,5,12)); pin floor as rounding, emit css(Str,5,12) | yes: css |
| `T_POISON_GAS_TRAP` | `0` | no_annotation / expression_unverified | `<none>` | `game/modules/tome/data/talents/cunning/traps.lua:1389` | ACCESSOR | Expand trap_effectiveness at traps.lua:102: (1+cts(TrapMastery,25,100)/100)*css(Cun,1,5), then talent-local linear term; exact all-context check | no: trap-effectiveness template (new) |
| `T_PREORDAIN` | `0` | no_annotation / conditional_value | `<none>` | `game/addons/tome-cults/tome-cults/data/talents/demented/calamity.lua:83,86-87` | CONDITIONAL | Literal `min(7, 1 + Talent Level)`; getChance at :83, displayed at :86-87 | no: literal (A5) |
| `T_PSIBLADES` | `0` | no_annotation / conditional_value | `<none>` | `game/modules/tome/data/talents/gifts/mindstar-mastery.lua:29` | ACCESSOR | Source-read sqrt form; emit literal 1.076+0.324*sqrt(Talent Level) / 0.65+0.51*sqrt(Talent Level) / 100*sqrt(TL/5)/1.5 | no: literal (A5) |
| `T_PSIBLADES` | `1` | no_annotation / conditional_value | `<none>` | `game/modules/tome/data/talents/gifts/mindstar-mastery.lua:29` | ACCESSOR | Source-read sqrt form; emit literal 1.076+0.324*sqrt(Talent Level) / 0.65+0.51*sqrt(Talent Level) / 100*sqrt(TL/5)/1.5 | no: literal (A5) |
| `T_PSIBLADES` | `2` | no_annotation / conditional_value | `<none>` | `game/modules/tome/data/talents/gifts/mindstar-mastery.lua:29` | ACCESSOR | Source-read sqrt form; emit literal 1.076+0.324*sqrt(Talent Level) / 0.65+0.51*sqrt(Talent Level) / 100*sqrt(TL/5)/1.5 | no: literal (A5) |
| `T_PSIBLADES` | `3` | no_annotation / conditional_value | `<none>` | `game/modules/tome/data/talents/gifts/mindstar-mastery.lua:29` | ACCESSOR | Source-read sqrt form; emit literal 1.076+0.324*sqrt(Talent Level) / 0.65+0.51*sqrt(Talent Level) / 100*sqrt(TL/5)/1.5 | no: literal (A5) |
| `T_PSIONIC_DUPLICATION` | `0` | no_annotation / conditional_value | `<none>` | `game/addons/tome-possessors/data/talents/psionic/body-snatcher.lua:218-229` | CONDITIONAL | Literal `ceil(Talent Level) + 1`; getNb at :218-222 (display call passes no body, so the rank branch is not taken), displayed at :224-228 | no: literal (A5) |
| `T_PSYCHOMETRY` | `0` | no_annotation / conditional_value | `<none>` | `game/modules/tome/data/talents/psionic/mentalism.lua:28,68-71` | CONDITIONAL | Literal `1.1539 * Talent Level`; getPsychometryCap at :28, displayed at :68-71 | no: literal (A5) |
| `T_PSYCHOMETRY` | `1` | no_annotation / assumed_static | `<none>` | `game/modules/tome/data/talents/psionic/mentalism.lua:23` † | STATIC | A2: material multiplier literal 2 (=200%); prove, emit literal | no: literal (A5) |
| `T_PSYCHOMETRY` | `2` | no_annotation / assumed_static | `<none>` | `game/modules/tome/data/talents/psionic/mentalism.lua:23` † | DYNAMIC | A2: worn-item sum, equipment state; keep sampled with equipment reason | no: stays sampled (equipment) |
| `T_PUSH_KICK` | `0` | no_annotation / assumed_static | `<none>` | `game/modules/tome/data/talents/techniques/unarmed-discipline.lua:23` † | STATIC | A2: literal 10% weapon damage; prove, emit literal | no: literal (A5) |
| `T_REALITY_SMEARING` | `0` | no_annotation / expression_unverified | `<none>` | `game/modules/tome/data/talents/chronomancy/flux.lua:47` | COMPOSITE | Source-read (100-ctl(80,15,65))/100; emit ctl arithmetic | yes: ctl |
| `T_RESOLVE` | `0` | no_annotation / expression_unverified | `<none>` | `game/modules/tome/data/talents/gifts/antimagic.lua:25` | ACCESSOR | Source-read 5+max(ctmd(15,30),ctpd(15,30)); max of two templates | yes: ctmd/ctpd + literal |
| `T_RESOLVE` | `1` | no_annotation / assumed_static | `<none>` | `game/modules/tome/data/talents/gifts/antimagic.lua:25` | STATIC | A2: regen literal 1; prove, emit literal | no: literal (A5) |
| `T_RUINED_EARTH` | `0` | no_annotation / conditional_value | `<none>` | `game/modules/tome/data/talents/cursed/cursed-aura.lua:306` | COMPOSITE | Source-read min(8,2+floor(TL)); emit literal | no: literal (A5) |
| `T_RUINED_EARTH` | `1` | no_annotation / conditional_value | `<none>` | `game/modules/tome/data/talents/cursed/cursed-aura.lua:306` | COMPOSITE | Source-read min(8,3+floor(TL)); emit literal | no: literal (A5) |
| `T_RUINED_EARTH` | `2` | no_annotation / conditional_value | `<none>` | `game/modules/tome/data/talents/cursed/cursed-aura.lua:306` | COMPOSITE | Source-read floor(min(60,22+(sqrt(TL)-1)*23)); emit literal | no: literal (A5) |
| `T_SANCTUARY` | `0` | no_annotation / expression_unverified | `<none>` | `game/modules/tome/data/talents/cursed/gloom.lua:194` | COMPOSITE | Source-read max(-35,-sqrt(TL)*11); emit literal | no: literal (A5) |
| `T_SANCTUARY` | `1` | needs_manual / no_source_candidate | `{{cs\|<x>\|1\|1\|40\|20\|0.7}}` | `game/modules/tome/data/talents/cursed/gloom.lua:194` | MISSING_X | Source-read gloomTalentsMindpower(self); expand to Gloom talent-level atom, cs free-text x | yes: cs x |
| `T_SEE_THE_THREADS` | `0` | no_annotation / expression_unverified | `<none>` | `game/modules/tome/data/talents/chronomancy/chronomancy.lua:165` | COMPOSITE | Source-read getExtensionModifier(floor(cts(4,16))); emit literal with Extension | no: literal (A5) |
| `T_SELF_SACRIFICE` | `0` | no_annotation / assumed_static | `<none>` | `game/modules/tome/data/talents/cursed/self-hatred.lua:21` | STATIC | A2: hate literal 2; prove, emit literal | no: literal (A5) |
| `T_SELF_SACRIFICE` | `1` | no_annotation / expression_unverified | `<none>` | `game/modules/tome/data/talents/cursed/self-hatred.lua:21` | COMPOSITE | Source-read max_life/ceil(ctl(50,10,20)); emit wrapped ctl + Max Life | yes: ctl + Max Life |
| `T_SHADOW_WARRIORS` | `0` | no_annotation / conditional_value | `<none>` | `game/modules/tome/data/talents/cursed/shadows.lua:474` | COMPOSITE | Source-read floor((sqrt(TL)-0.5)*23); emit literal | no: literal (A5) |
| `T_SHADOW_WARRIORS` | `1` | no_annotation / conditional_value | `<none>` | `game/modules/tome/data/talents/cursed/shadows.lua:474` | COMPOSITE | Source-read floor((sqrt(TL)-0.5)*35); emit literal | no: literal (A5) |
| `T_SHADOW_WARRIORS` | `2` | no_annotation / conditional_value | `<none>` | `game/modules/tome/data/talents/cursed/shadows.lua:474` | CONDITIONAL | Source-read getTalentLevelRaw(t); emit literal | no: literal (A5) |
| `T_SHADOW_WARRIORS` | `3` | no_annotation / conditional_value | `<none>` | `game/modules/tome/data/talents/cursed/shadows.lua:474` | COMPOSITE | Source-read combatLimit(sqrt(TL),100,7,1,15.65,2.23); emit cl/literal | yes: cl |
| `T_SHADOW_WARRIORS` | `4` | no_annotation / conditional_value | `<none>` | `game/modules/tome/data/talents/cursed/shadows.lua:474` | CONDITIONAL | Source-read max(3,8-TLraw); emit literal | no: literal (A5) |
| `T_SHALOREN_SPEED` | `0` | unsupported / call arguments differ between discovery contexts | `<none>` | `game/modules/tome/data/talents/misc/races.lua:167` | INSTABILITY | Source-read combatStatScale(max(Dex,Mag),0.1,0.476)*100; accept computed numeric x, emit literal; single occurrence | no: literal (A5) |
| `T_SHOCKWAVE_BOMB` | `0` | no_annotation / assumed_static | `<none>` | `game/modules/tome/data/talents/spells/explosives.lua:202` † | DYNAMIC | A2: base gem damage 1.0 with no gem; equipment state; keep sampled | no: stays sampled (equipment) |
| `T_SLING_MASTERY` | `0` | no_annotation / conditional_value | `<none>` | `game/modules/tome/data/talents/techniques/sling.lua:21` | ACCESSOR | Source-read getPercentInc=sqrt(TL/5)/1.5; emit literal | no: literal (A5) |
| `T_SLING_MASTERY` | `1` | no_annotation / conditional_value | `<none>` | `game/modules/tome/data/talents/techniques/sling.lua:21` | CONDITIONAL | Source-read math.floor(getTalentLevel(t)/2); emit literal | no: literal (A5) |
| `T_SLOW_MOTION` | `0` | no_annotation / conditional_value | `<none>` | `game/modules/tome/data/talents/techniques/field-control.lua:119` † | COMPOSITE | Source-read min(90,15+Dex*TL); emit literal with Dex atom | no: literal (A5) |
| `T_SPRINGRAZOR_TRAP` | `0` | no_annotation / expression_unverified | `<none>` | `game/modules/tome/data/talents/cunning/traps.lua:858` | ACCESSOR | Expand trap_effectiveness at traps.lua:102: (1+cts(TrapMastery,25,100)/100)*css(Cun,1,5), then talent-local linear term; exact all-context check | no: trap-effectiveness template (new) |
| `T_SPRINGRAZOR_TRAP` | `1` | no_annotation / expression_unverified | `<none>` | `game/modules/tome/data/talents/cunning/traps.lua:858` | ACCESSOR | Expand trap_effectiveness at traps.lua:102: (1+cts(TrapMastery,25,100)/100)*css(Cun,1,5), then talent-local linear term; exact all-context check | no: trap-effectiveness template (new) |
| `T_STAFF_MASTERY` | `0` | no_annotation / conditional_value | `<none>` | `game/modules/tome/data/talents/spells/staff-combat.lua:94` | ACCESSOR | Source-read sqrt form; emit literal 100*sqrt(Talent Level/5)/1.5 (Psiblades: 1.076+0.324*sqrt(TL), 0.65+0.51*sqrt(TL)) | no: literal (A5) |
| `T_STATIC_HISTORY` | `0` | no_annotation / expression_unverified | `<none>` | `game/modules/tome/data/talents/chronomancy/stasis.lua:123` | COMPOSITE | Source-read getExtensionModifier(floor(1+cts(1,7))); emit literal with Extension | no: literal (A5) |
| `T_STEAMSAW_MASTERY` | `0` | no_annotation / conditional_value | `<none>` | `game/addons/tome-orcs/tome-orcs/data/talents/steam/butchery.lua:21` | ACCESSOR | Source-read sqrt form; emit literal 100*sqrt(Talent Level/5)/1.5 (Psiblades: 1.076+0.324*sqrt(TL), 0.65+0.51*sqrt(TL)) | no: literal (A5) |
| `T_STEP_UP` | `0` | no_annotation / conditional_value | `<none>` | `game/modules/tome/data/talents/techniques/battle-tactics.lua:50-52` | CONDITIONAL | Literal `min(100, 20 * Raw Talent Level)`; displayed at :50-52 | no: literal (A5) |
| `T_STRENGTH_OF_PURPOSE` | `0` | no_annotation / conditional_value | `<none>` | `game/modules/tome/data/talents/chronomancy/guardian.lua:23` | ACCESSOR | Source-read sqrt form; emit literal 100*sqrt(Talent Level/5)/1.5 (Psiblades: 1.076+0.324*sqrt(TL), 0.65+0.51*sqrt(TL)) | no: literal (A5) |
| `T_THROW_BOMB` | `0` | no_annotation / assumed_static | `<none>` | `game/modules/tome/data/talents/spells/explosives.lua:21` † | DYNAMIC | A2: base gem damage 1.0 with no gem; equipment state; keep sampled | no: stays sampled (equipment) |
| `T_TIME_STOP` | `0` | no_annotation / assumed_static | `<none>` | `game/modules/tome/data/talents/chronomancy/speed-control.lua:102,114-116` | CONDITIONAL | Sampled `state_dependent`; duration is getExtensionModifier(floor(combatTalentLimit(t,4,1,3))) at :102, which folds the paradox modifier (chronomancer.lua:154-160) and Extension state (:188-203); displayed at :116 | no: stays sampled (state-dependent) |
| `T_TIME_STOP` | `1` | no_annotation / assumed_static | `<none>` | `game/modules/tome/data/talents/chronomancy/speed-control.lua:92` † | STATIC | A2: reduction literal 100; prove, emit literal | no: literal (A5) |
| `T_TWIST_FATE` | `0` | no_annotation / expression_unverified | `<none>` | `game/modules/tome/data/talents/chronomancy/flux.lua:150` | COMPOSITE | Source-read getExtensionModifier(floor(cts(1,6))); emit literal with Extension | no: literal (A5) |
| `T_UNARMED_MASTERY` | `0` | no_annotation / conditional_value | `<none>` | `game/modules/tome/data/talents/techniques/unarmed-training.lua:61` | ACCESSOR | Source-read getPercentInc=sqrt(TL/5)/1.5; emit literal | no: literal (A5) |
| `T_UNARMED_MASTERY` | `1` | no_annotation / conditional_value | `<none>` | `game/modules/tome/data/talents/techniques/unarmed-training.lua:61` | ACCESSOR | Source-read self.level*0.5; emit literal using character level | no: literal (A5) |
| `T_UNIFIED_BODY` | `0` | no_annotation / expression_unverified | `<none>` | `game/modules/tome/data/talents/techniques/unarmed-training.lua:78` | COMPOSITE | Source-read ceil(cts(1.5,7.5,0.75) + ctstd(stat,b,max)); nested cts+ctstd | yes: cts + ctstd |
| `T_UNIFIED_BODY` | `1` | no_annotation / expression_unverified | `<none>` | `game/modules/tome/data/talents/techniques/unarmed-training.lua:78` | COMPOSITE | Source-read ceil(cts(1.5,7.5,0.75) + ctstd(stat,b,max)); nested cts+ctstd | yes: cts + ctstd |
| `T_VILE_POISONS` | `0` | no_annotation / conditional_value | `<none>` | `game/modules/tome/data/talents/cunning/poisons.lua:280-285` | CONDITIONAL | Literal `20 * Talent Level`; displayed at :280-285 | no: literal (A5) |
| `T_WEAPONS_MASTERY` | `0` | no_annotation / conditional_value | `<none>` | `game/modules/tome/data/talents/techniques/combat-training.lua:177` | ACCESSOR | Source-read sqrt form; emit literal 100*sqrt(Talent Level/5)/1.5 (Psiblades: 1.076+0.324*sqrt(TL), 0.65+0.51*sqrt(TL)) | no: literal (A5) |
| `T_WEAPON_OF_LIGHT` | `0` | no_annotation / expression_unverified | `<none>` | `game/modules/tome/data/talents/celestial/combat.lua:63` | COMPOSITE | Source-read 7+combatSpellpower(0.092)*cts(1,7); emit literal with Spellpower | no: literal (A5) |
| `T_WEAPON_OF_LIGHT` | `1` | no_annotation / expression_unverified | `<none>` | `game/modules/tome/data/talents/celestial/combat.lua:63` | COMPOSITE | Source-read same damage; shield flat equals damage | no: literal (A5) |
| `T_WORM_THAT_WALKS` | `0` | no_annotation / expression_unverified | `<none>` | `game/addons/tome-cults/tome-cults/data/talents/demented/friend-of-the-worm.lua:184` † | COMPOSITE | Source-read combatTalentLimit(t,100,27,55) life gain; emit ctl | yes: ctl |

## Existing-template work vs new-template proposal

### Existing templates (or literal channel)

- Anomaly x (11 slots): `cs`/`cl` free-text `x`; register `Paradox Spellpower`
  as an accepted atom. Recurrence 6 pages.
- `T_UNIFIED_BODY` (2): nested `cts` + `ctstd`.
- `T_OGRE_WRATH:0` (1): `css`.
- `T_FEED_STRENGTHS`, `T_SELF_SACRIFICE`, `T_REALITY_SMEARING`,
  `T_WORM_THAT_WALKS`, `T_SHADOW_WARRIORS:3` (5): `cl`/`ctl` with literal
  arithmetic.
- Antimagic family (5): `ctmd`/`ctpd` plus literal `max`.
- Weapon/Psiblades sqrt (12), conditional formulas (25), composite/accessor
  remainders, and static literals: **no template can carry these exactly**;
  they use the A5 literal channel (plain generated description text). This is
  not a new wiki template.

### New-template proposal (A6 candidate, only one)

**Trap effectiveness** - 14 slots across 8 pages (`T_BEAR_TRAP`,
`T_DRAGONSFIRE_TRAP`, `T_EXPLOSION_TRAP`, `T_FLASH_BANG_TRAP`,
`T_FREEZING_TRAP`, `T_NIGHTSHADE_TRAP`, `T_POISON_GAS_TRAP`,
`T_SPRINGRAZOR_TRAP`).

Why the fourteen cannot express it: the displayed value is a product of (1)
a `combatTalentScale` over **another talent level** (Trap Mastery/Trap
Priming) and (2) a `combatStatScale` over Cunning, then a talent-local linear
term. `cts` binds the current page talent level; `css` binds one stat; no
existing template composes two talent/stat inputs or exposes a free-text
multiplier. A literal is possible but long and repeats 8 times; the wiki pages
already explain that Trap Power is determined by raw Trap Mastery level, so a
compact effectiveness template is justified. Contract sketch:
`{{trap|<low>|<high>|<stat>|<coef>|<add>}}` rendering the Trap-Mastery range
and Cun scaling; two non-trivial examples are Bear Trap (`20+eff*10`) and
Springrazor (`eff*25`). A6 must approve before A4-TRAP writes fragments.

## Highest-yield batches

| Batch | Slots | Pages | Shared cause | Likely write set | Acceptance |
| --- | ---: | ---: | --- | --- | --- |
| A4-TRAP | 14 | 8 | `trap_effectiveness`; cross-talent Trap Mastery input | `xexpr.py`/`expr.py` helper expansion, `wiki.py` only if A6 approves template; tests | All 14 individually `ok` or sampled with same/precise reason; all-context reproduction; 0 unrelated `ok` changes |
| A4-ANOM | 11 | 6 | `getParadoxSpellpower` x; free-text `Paradox Spellpower` | `xexpr.py`, `expr.py` atom table; tests | 11 manual -> `ok`; paradox contexts reproduce; no new template |
| A4-SQRT | 12 | 8 | `sqrt(getTalentLevel/5)/1.5`; Psiblades sqrt | `expr.py` literal/rendering + A5 literal channel; tests | 12 `assumed/sampled -> literal`; repeated generation byte-identical |
| A4-COND | 25 | 21 | direct talent-local arithmetic; no recorded call | `expr.py` literal-channel rules; tests | 25 emitted literal or still sampled with named state reason |
| A4-COMP | 29 | 22 | composite arithmetic / unobserved accessor | `expr.py`, `xexpr.py`; tests | Each slot `ok`/literal or precise reason; no fitted formula |
| A2-STATIC | 18 | 15 | constant on grid, staticness unproven | `record.py`, `wiki.py`, tests | 18 accounted: emitted literal or moved to named follow-up |
| A3-MANUAL | 15 | 9 | missing x / stubbed randomness | `xexpr.py`, `expr.py`, `record.py`, tests | 15 accounted; 2 random remain sampled with reason |
| A4-SR | 40 | - | unread source formulas | source-review only, then feeds A4-COND/A4-COMP | Every SR slot has a cited formula and a class/route before code |

The three highest-yield batches are **A4-COMP (29)**, **A4-COND (25)**, and
**A4-TRAP (14)**; with **A4-SQRT (12)** they cover 80 of the 120 slots.

## Recommended card split (dependency order)

1. **A5 - literal representation** (no engine run). Defines how a proven
   literal formula is emitted in `desc=` and slot data; unblocks A4-SQRT and
   A4-COND.
2. **A2 - prove static literals** (18). Independent of A5; can run in parallel.
3. **A3 - manual x**, split: A3a anomaly x (11) after A5/A4-ANOM atom work;
   A3b Cleave hate (2) and Emergency Steam Purge steam (1); the 2 random
   anomaly slots stay sampled with a documented reason.
4. **A6 - trap effectiveness template review** (conditional). Must precede
   A4-TRAP; if rejected, A4-TRAP falls back to the A5 literal channel.
5. **A4-TRAP (14)** after A6/A5.
6. **A4-ANOM (11)** after A3a; shared atom work.
7. **A4-SQRT (12)** after A5.
8. **A4-COND (25)** after A5.
9. **A4-COMP (29)** last; split into accessor and composite sub-batches if
   the write set would otherwise span more than one shared file.
10. **A7 - closeout**, full export and page parity.

## Source-review batch (A4-SR)

20 slots are still marked `†` above: the non-CONDITIONAL source-review
subset. A4-SR-COND read the 20 CONDITIONAL sources and replaced their routes,
so the CONDITIONAL half of the batch is complete. For the remaining 20, the
class is derived from the export status/reason and the primary source line in
`name_src.tsv`; the route is read the cited `info`/helper, then emit via the
named carrier. No formula is asserted without that read. This census feeds
A4-COND (20 done) and A4-COMP (remaining 20) before those cards write
fragments.

## Explicit non-goals

- No fitted formula is proposed. Every route either cites an existing engine
  expression or fails closed to a named sampled reason.
- No wiki page, code, fixture, or generated artifact is changed by A1.
- The 2 stubbed-randomness slots are not scheduled for deterministic output.

## Handoff

```text
TASK: A1
FILES: backend/talent_scaling/docs/phase5-triage.md
ACCEPT: 75 pages / 120 slots; 18 static + 86 sampled + 15 manual + 1 unsupported -> pass
COUNTS: 120 slots unchanged; per-class 9 STATIC / 7 DYNAMIC / 25 CONDITIONAL / 35 ACCESSOR / 29 COMPOSITE / 11 MISSING_X / 2 RANDOM / 2 INSTABILITY
DELTAS: candidate/slot/bucket deltas none; read-only triage
DEVIATIONS: 40 slots left in named A4-SR source-review batch rather than asserting formulas; 2 random slots stay sampled
FOLLOW-UP: A5 literal representation, then A2/A3 in parallel; A6 trap template decision before A4-TRAP
```

## A5a literal-channel decision (2026-12-09)

A proven formula with no exact template carrier is emitted as plain `desc=`
text, not a wiki template.  The slot record is `status: "literal"` with
`literal.text` (plain formula text) and `literal.source` (`path:line` citation);
template markup, `#slot{...}`, and `<x>` are rejected.  `pagegen.py` substitutes
`ok`/`needs_manual` fragments unchanged and fails closed on a missing slot, a
sampled or unsupported slot, an unresolved placeholder, or an invalid literal.
This keeps A4-SQRT, A4-COND, and the remaining composite/accessor routes
emitting into one auditable channel while A5b handles notes migration.

## A2 source-proven static outcome (2026-12-09)

Card A2 reviewed all 18 `assumed_static` targets against the pinned 1.7.6
sources. Seven are source-proven constants and now use the A5a literal channel;
eleven are dynamic, equipment, or learned-state values and stay sampled with a
precise reason. No engine run was made; the full base + DLC run is QA follow-up.

The source review lives in `wiki.SOURCE_PROVEN_STATIC` and applies only to the
exact slot id and only while the slot is still `assumed_static`. A literal is
plain display text (the rendered directive value) plus a `path:line` citation;
it is not a wiki template. `wiki.render_slot` passes the literal through for
`pagegen.render_description`, which still rejects template markup, `<x>`, and
`#slot{...}` in literal text.

### New sampled reasons

| Reason | Meaning | Targets |
| --- | --- | ---: |
| `equipment_state` | Value comes from equipped items, gems, or inscription data. | 7 |
| `state_dependent` | Value changes with learned state or an active talent/prodigy state. | 3 |
| `level_scaling` | Value changes with talent level outside the discovery grid. | 1 |

### Per-target outcome

| Slot | Decision | Literal text / reason | Source |
| --- | --- | --- | --- |
| `T_BALANCE:2` | sampled | `state_dependent` | `game/modules/tome/data/talents/psionic/solipsism.lua:44,78,101` |
| `T_BLOCK:0` | sampled | `equipment_state` | `game/modules/tome/data/talents/misc/objects.lua:276` |
| `T_DEFILING_TOUCH:1` | sampled | `level_scaling` | `game/modules/tome/data/talents/cursed/cursed-aura.lua:42-43,274` |
| `T_DIG_OBJECT:0` | sampled | `equipment_state` | `game/modules/tome/data/talents/misc/objects.lua:496-500,539` |
| `T_EMERGENCY_STEAM_PURGE:0` | literal | `3` | `game/addons/tome-orcs/tome-orcs/data/talents/steam/engineering.lua:29` |
| `T_GESTURE_OF_MALICE:1` | literal | `5` | `game/modules/tome/data/talents/cursed/gestures.lua:217` |
| `T_GOLEM_DESTRUCT:0` | literal | `4` | `game/modules/tome/data/talents/spells/golem.lua:437` |
| `T_LIFE_SUPPORT:0` | sampled | `equipment_state` | `game/addons/tome-orcs/tome-orcs/data/talents/steam/other.lua:115-117` |
| `T_LIFE_SUPPORT:1` | sampled | `equipment_state` | `game/addons/tome-orcs/tome-orcs/data/talents/steam/other.lua:115-117` |
| `T_PSYCHOMETRY:1` | literal | `200` | `game/modules/tome/data/talents/psionic/mentalism.lua:29` |
| `T_PSYCHOMETRY:2` | sampled | `equipment_state` | `game/modules/tome/data/talents/psionic/mentalism.lua:30-41` |
| `T_PUSH_KICK:0` | sampled | `state_dependent` | `game/modules/tome/data/talents/techniques/unarmed-discipline.lua:39`; `techniques/techniques.lua:272-279` |
| `T_RESOLVE:1` | literal | `1.00` | `game/modules/tome/data/talents/gifts/antimagic.lua:30` |
| `T_SELF_SACRIFICE:0` | literal | `2` | `game/modules/tome/data/talents/cursed/self-hatred.lua:31` |
| `T_SHOCKWAVE_BOMB:0` | sampled | `equipment_state` | `game/modules/tome/data/talents/spells/explosives.lua:291-293` |
| `T_THROW_BOMB:0` | sampled | `equipment_state` | `game/modules/tome/data/talents/spells/explosives.lua:140-143` |
| `T_TIME_STOP:0` | sampled | `state_dependent` | `game/modules/tome/data/talents/chronomancy/speed-control.lua:102` |
| `T_TIME_STOP:1` | literal | `100` | `game/modules/tome/data/talents/chronomancy/speed-control.lua:101` |

Notes on the three cases that differ from the A1 provisional class:

- `T_DEFILING_TOUCH:1` is not constant: `(1 - cursePenalty) * 100` uses
  `getTalentLevel` in `cursePenalty` and changes above talent level 5
  (`cursed-aura.lua:42-43`, displayed at `:274`).
- `T_PUSH_KICK:0` is not a flat 10%: the displayed damage is
  `0.1 + getStrikingStyle()`, and `getStrikingStyle` returns the active
  Striking Stance damage (`unarmed-discipline.lua:39`,
  `techniques/techniques.lua:272-279`).
- `T_TIME_STOP:0` is not constant: `getExtensionModifier` wraps the duration
  (`speed-control.lua:102`). `T_TIME_STOP:1` is the separate fixed 100%
  reduction (`:101`).

### Bucket projection

The 75-page A1 scope goes from `0 ok / 18 static / 86 sampled / 15 manual /
1 unsupported` to `0 ok / 7 literal / 97 sampled / 15 manual / 1 unsupported`;
the slot total stays 120. The eleven sampled targets keep sampled status and
move from `assumed_static` to `equipment_state`, `state_dependent`, or
`level_scaling`.

Projected against the verified P0 export (`/tmp/opencode/ts5-p0/`, no engine
run), `ok`, `needs_manual`, and `unsupported` counts are unchanged:

- base full: `literal 0 -> 6`, `assumed_static 219 -> 204`; the other nine
  targets become sampled with a precise reason.
- base + DLC full: `literal 0 -> 7`, `assumed_static 327 -> 309`; the other
  eleven targets become sampled with a precise reason.

### Follow-up

The full base + DLC extraction remains the QA gate before A7. It must confirm
the seven literal records survive export unchanged and the eleven sampled
targets retain their precise reason. No discovery contexts were added: the
talent source resolved every target without ambiguity.

`export.build_description` still emits `#slot{...}` placeholders only for
correlated slots. The seven A2 constants already match the rendered description
text, so `desc=` is correct without a placeholder, and `pagegen` accepts a
literal slot when one is supplied. A future literal formula (A4-SQRT/A4-COND)
will need placeholder emission for non-correlated slots before `pagegen` can
substitute it; `export.py` is outside the A2 write set, so that integration is
left to the batch that first needs it.

## A3a anomaly `Paradox Spellpower` x outcome (2026-12-09)

Card A3a recovered the nine deterministic anomaly `x` slots by recognizing the
exact `getParadoxSpellpower(self, t)` source expression and emitting the
existing free-text wiki atom `Paradox Spellpower`. The two `rng.avg` slots stay
sampled with a precise `stubbed_randomness` reason. No new wiki template was
added and no engine run was made; the full base + DLC extraction remains QA
follow-up.

The source expression is `getParadoxSpellpower(self, t)` at
`game/modules/tome/data/talents/chronomancy/anomalies.lua` (helper preamble
`:45-56`, Temporal Storm info `:1020-1021`). It is `combatSpellpower(PM)`:
`getParadoxModifier` at
`game/modules/tome/data/talents/chronomancy/chronomancer.lua:154-162`,
`getParadoxSpellpower` at `:173-184`, and `combatSpellpower` at
`game/modules/tome/class/interface/Combat.lua:1815-1820`. With the anomalies'
two-argument call (no `mod`/`add`, and no Empower because the talent id is never
`T_EMPOWER`), the value is `PM * derived.spellpower`. All 36 recorded contexts
per deterministic slot reproduce exactly; the atom text evaluates to that same
value in every context.

### Per-slot outcome

| Slot | Status | Fragment / reason | Source |
| --- | --- | --- | --- |
| `T_ANOMALY_FLAWED_DESIGN:0` | `ok` | `{{cl\|Paradox Spellpower\|6\|2\|20\|4\|100}}` | `anomalies.lua:58`, `:1029` |
| `T_ANOMALY_GRAVITY_PULL:0` | `ok` | `{{cl\|Paradox Spellpower\|6\|2\|20\|4\|100}}` | `anomalies.lua:58`, `:1029` |
| `T_ANOMALY_REARRANGE:0` | `ok` | `{{cl\|Paradox Spellpower\|6\|2\|20\|4\|100}}` | `anomalies.lua:58`, `:109` |
| `T_ANOMALY_TELEPORT:0` | `ok` | `{{cl\|Paradox Spellpower\|6\|2\|20\|4\|100}}` | `anomalies.lua:58`, `:160` |
| `T_ANOMALY_TELEPORT:1` | `ok` | `{{cl\|Paradox Spellpower\|80\|20\|20\|40\|100}}` | `anomalies.lua:52`, `:160` |
| `T_ANOMALY_TEMPORAL_STORM:0` | `ok` | `({{cs\|Paradox Spellpower\|4\|10\|12\|100\|0.75}} / 4)` | `anomalies.lua:1020` |
| `T_ANOMALY_TEMPORAL_STORM:1` | `ok` | `({{cs\|Paradox Spellpower\|4\|10\|12\|100\|0.75}} / 2)` | `anomalies.lua:1020` |
| `T_ANOMALY_TEMPORAL_STORM:2` | `ok` | `({{cs\|Paradox Spellpower\|10\|10\|50\|100\|0.75}} / 3)` | `anomalies.lua:1021` |
| `T_ANOMALY_TEMPORAL_STORM:3` | `ok` | `{{cs\|Paradox Spellpower\|10\|10\|50\|100\|0.75}}` | `anomalies.lua:1021` |
| `T_ANOMALY_DISPLACEMENT_SHIELD:0` | sampled | `stubbed_randomness`; `getAnomalyDamage` wraps `combatScale` in `rng.avg(dam / 3, dam, 3)` | `anomalies.lua:28-31` |
| `T_ANOMALY_FLAWED_DESIGN:1` | sampled | `stubbed_randomness`; `getAnomalyEffectPower` wraps `combatScale` in `ceil(rng.avg(dam / 2, dam, 3))` | `anomalies.lua:39-42` |

The 36-context count is the number of recorded calls for each deterministic
slot; the exactness check covers every one. A slot whose source candidate is not
the exact two-argument `getParadoxSpellpower(self, t)` fails closed as
`unverified_x`; a context mismatch does the same.

### Implementation

- `backend/talent_scaling/xexpr.py`: added
  `PARADOX_SPELLPOWER_ATOM`/`PARADOX_SPELLPOWER_X_SLOTS`,
  `STUBBED_RANDOMNESS_X_SLOTS`, `_paradox_modifier`, `_paradox_spellpower`,
  exact-call recognition in `_eval`/`render`, the `paradox_spellpower` emitted
  node, and the scoped helper-preamble scan in `_block_bounds`/`_candidates`.
  Non-target anomaly slots keep their old reasons.
- `backend/test_talent_scaling.py`: added `XExpressionTests` cases for
  helper-preamble and talent-`info` recovery, all-context reproduction,
  mismatch fail-closed, wrapped-expression fail-closed, both stubbed slots,
  and a non-target anomaly slot staying unchanged.

No `expr.py` change was needed: the atom is owned by the free-text `x` path in
`xexpr.py`, and the generic expression fitter already fails closed on
`getParadoxSpellpower`.

### Bucket projection

Against the existing P0 combined artifacts, re-projected without an engine run,
the full export moves `ok 3104 -> 3113` and `needs_manual 58 -> 49`; `literal`,
`no_annotation`, and `unsupported` are unchanged. Exactly the 11 targeted slots
move; every other slot is byte-identical.

The 75-page A1 scope goes from
`0 ok / 7 literal / 97 sampled / 15 manual / 1 unsupported` to
`9 ok / 7 literal / 97 sampled / 6 manual / 1 unsupported` (120 slots
unchanged). The six remaining manual slots are the two anomaly `rng.avg` slots
plus the A3b targets (`T_CLEAVE:0/1`, `T_EMERGENCY_STEAM_PURGE:3`,
`T_SANCTUARY:1`).

### Follow-up

The full base + DLC extraction remains the QA gate before A7. It must confirm
the nine `ok` fragments survive export unchanged, the two `stubbed_randomness`
reasons persist, and no non-anomaly slot moves. Full runs were not part of this
card.

## Card A3b outcome: composite/manual `x` slots

The four remaining manual targets are recovered with the existing free-text
`x` channel; no new wiki template was added.

### Per-slot outcome

| Slot | Status | Fragment | Source |
| --- | --- | --- | --- |
| `T_CLEAVE:0` | `ok` | `{{cl\|Talent Level * Str * 0.5\|100\|0\|0\|79\|500}}` | `slaughter.lua:317`, hate-0 endpoint `cursed.lua:193-203` |
| `T_CLEAVE:1` | `ok` | `{{cl\|Talent Level * Str * 1\|100\|0\|0\|79\|500}}` | `slaughter.lua:317`, hate-100 endpoint `cursed.lua:193-203` |
| `T_EMERGENCY_STEAM_PURGE:3` | `ok` | `({{cs\|min(Steam, 50)\|15\|0\|50\|50\|1}} * 2)` | `engineering.lua:30`; `derived.steam` recorded in every context |
| `T_SANCTUARY:1` | `ok` | `{{cs\|(Total Talent Levels in {{c\|Gloom}} category)\|1\|1\|40\|20\|0.7}}` | `gloom.lua:29-31,204`; reference contexts carry each talent's raw level |

`getHateMultiplier` is linear from `min` at hate 0 to `max` at hate 100
(`cursed/cursed.lua:193-203`). The resolver substitutes only those two exact
source endpoints and keeps a formula only when exactly one reproduces the
recorded `x` in every context. An off-endpoint value or an endpoint that is
ambiguous at level 0 fails closed.

`gloomTalentsMindpower` sums the effective levels of `T_GLOOM`, `T_WEAKNESS`,
`T_MINDROT`, and `T_SANCTUARY` (`gloom.lua:29-31`). The wiki already names that
sum, so the emitted `x` is the existing free-text atom rather than a new
template. The helper scan is gated to `GLOOM_X_SLOTS` so the three neighbouring
Gloom `no_source_candidate` slots (`T_GLOOM:2`, `T_WEAKNESS:4`,
`T_MINDROT:2`) are unchanged.

### Implementation

- `backend/talent_scaling/xexpr.py`: added exact hate-endpoint resolution
  (`HATE_MULTIPLIER_FN`, `HATE_ENDPOINTS`, `hate_endpoint` on `_Env`), the
  `Steam` atom for `self:getSteam()`, the `(Total Talent Levels in {{c|Gloom}}
  category)` atom with the registered `GLOOM_X_SLOTS` helper scan, and
  `Resolution.detail`/`x_detail` evidence. No `expr.py` or `record.py` change
  was needed.
- `backend/test_talent_scaling.py`: added `CompositeXTests` for both Cleave
  endpoints, the steam atom, the Gloom sum, ambiguous/off-endpoint hate
  fail-closed, and a missing-steam context that stays manual.

### Bucket projection

Against the A3a projected P0 artifacts, re-projected without an engine run over
every talent that has an `<x>` slot:

- base: exactly 3 targets move to `ok` (`T_CLEAVE:0/1`, `T_SANCTUARY:1`);
- combined: exactly 4 targets move to `ok` (the base three plus
  `T_EMERGENCY_STEAM_PURGE:3`);
- every non-target `<x>` slot is byte-identical.

The 75-page A1 scope moves from
`9 ok / 7 literal / 97 sampled / 6 manual / 1 unsupported` to
`13 ok / 7 literal / 97 sampled / 2 manual / 1 unsupported`. The two remaining
manual slots are the stubbed-randomness anomaly pair, which stay sampled with a
precise reason.

### Follow-up

The full base + DLC extraction is the QA gate before A7. It must confirm the four
new `ok` fragments survive export unchanged and no non-target slot moves. Full
runs were not part of this card.

## Card A4-TRAP outcome: trap effectiveness (2026-12-10)

All 14 trap-effectiveness targets are accounted for. Thirteen are `ok` through
the A6 `{{trap}}` contract; `T_FLASH_BANG_TRAP:1` stays sampled with a precise
non-linear reason. No engine run, wiki edit, or record/probe change was needed:
`wiki.render_slot` recognises the exact reviewed slot ids and calls the existing
`render_trap_fragment`.

### Per-slot outcome

`eff` is `{{trap|25|100|Cun}}`; the mastery family is Trap Mastery 25/100 for
all eight talents (`cunning/traps.lua:564`).

| Slot | Status | Fragment / reason | Source |
| --- | --- | --- | --- |
| `T_SPRINGRAZOR_TRAP:0` | `ok` | `({{trap\|25\|100\|Cun}} * 25)` | `traps.lua:873` |
| `T_SPRINGRAZOR_TRAP:1` | `ok` | `({{trap\|25\|100\|Cun}} * 3)`, rounding `floor` | `traps.lua:875` |
| `T_BEAR_TRAP:0` | `ok` | `(20 + {{trap\|25\|100\|Cun}} * 10)` | `traps.lua:951` |
| `T_BEAR_TRAP:1` | `ok` | `(20 + {{trap\|25\|100\|Cun}} * 10)` | `traps.lua:951` |
| `T_DRAGONSFIRE_TRAP:0` | `ok` | `((10 + {{trap\|25\|100\|Cun}} * 18) / 3)` | `traps.lua:1576,1639` |
| `T_DRAGONSFIRE_TRAP:1` | `ok` | `((10 + {{trap\|25\|100\|Cun}} * 18) / 2)` | `traps.lua:1576,1639` |
| `T_EXPLOSION_TRAP:0` | `ok` | `(30 + {{trap\|25\|100\|Cun}} * 35)` | `traps.lua:1984` |
| `T_FLASH_BANG_TRAP:0` | `ok` | `(25 + {{trap\|25\|100\|Cun}} * 25)` | `traps.lua:1193` |
| `T_FLASH_BANG_TRAP:1` | sampled | `non_linear_trap_effectiveness`; duration is `1 + floor(2 * sqrt(eff))`, which the linear contract cannot carry | `traps.lua:1192` |
| `T_FREEZING_TRAP:0` | `ok` | `(10 + {{trap\|25\|100\|Cun}} * 15)` | `traps.lua:1486` |
| `T_FREEZING_TRAP:1` | `ok` | `((10 + {{trap\|25\|100\|Cun}} * 15) / 3)` | `traps.lua:1486,1544` |
| `T_NIGHTSHADE_TRAP:0` | `ok` | `(20 + {{trap\|25\|100\|Cun}} * 35)` | `traps.lua:2175` |
| `T_NIGHTSHADE_TRAP:1` | `ok` | `((20 + {{trap\|25\|100\|Cun}} * 35) / 10)` | `traps.lua:2175,2216` |
| `T_POISON_GAS_TRAP:0` | `ok` | `(10 + {{trap\|25\|100\|Cun}} * 25)` | `traps.lua:1407` |

All paths are under
`game/modules/tome/data/talents/cunning/traps.lua`. The three divided slots cite
the `tformat` line separately in `wiki.TRAP_SLOTS[*]["display_source"]`; the
others cite the `getDamage`/`getPower` line.

### Implementation

- `backend/talent_scaling/wiki.py`: added `TRAP_SLOTS` (the 13 exact linear
  local terms keyed by slot id, each with a source citation),
  `TRAP_NON_LINEAR_SLOTS` (`T_FLASH_BANG_TRAP:1`), `_trap_spec_problem`, and
  `_trap_slot`. `render_slot` consults them before the generic sampled branch.
  An id outside the closed set, a correlated slot, or a mapping missing
  coefficient/offset/divisor/source fails closed and never reaches `{{trap}}`.
- `backend/test_talent_scaling.py`: added `TrapSlotRecoveryTests` (nine tests)
  covering every local-term shape, both mastery endpoint families, the
  Springrazor `floor`, unknown slots, a missing local-term field, the
  non-linear Flash Bang reason, a `trap_effectiveness` call that cannot select
  the template, and a correlated trap slot keeping its generic fragment.
- `record.py` was not changed; the slot ids are stable and the mapping lives in
  the renderer.

### Bucket projection

Re-projected from the P0 full-detail artifacts without an engine run
(`/tmp/opencode/ts5-a4-trap/`). Only the 14 target slots change; every other
slot is byte-identical.

- base full: `ok 2224 -> 2237`, `no_annotation 397 -> 384`; `needs_manual`,
  `unsupported`, and `literal` unchanged (`38 / 14 / 6`).
- base + DLC full: `ok 3140 -> 3153`, `no_annotation 569 -> 556`;
  `needs_manual 39`, `unsupported 14`, `literal 7` unchanged.
- The 75-page A1 cohort moves from
  `13 ok / 7 literal / 97 sampled / 2 manual / 1 unsupported` to
  `26 ok / 7 literal / 84 sampled / 2 manual / 1 unsupported` (120 slots).
  The eight trap pages leave the no-`ok` set; the remaining sampled slot is the
  Flash Bang duration. The two manual slots remain the anomaly `rng.avg` pair.

### Follow-up

The full base + DLC extraction remains the QA gate before A7. It must confirm
the 13 fragments survive export unchanged, the Flash Bang reason persists, and
no non-trap slot moves. `Template:Trap` must land on the wiki before these
fragments are published. A page-parity re-audit is a QA follow-up; the current
audit family set does not include `trap`, so these slots are not yet comparable.

## Card A4-TRAPb outcome: Flash Bang duration (2026-12-10)

All 14 trap-effectiveness slots are now `ok`. The A4-TRAP linear mapping is
unchanged; `T_FLASH_BANG_TRAP:1` moves from the
`non_linear_trap_effectiveness` sample to `ok` through the same
`render_trap_fragment`/`_trap_slot` path.

### Contract extension

The approved `{{trap|low|high|Stat}}` contract gains one optional fourth
parameter, the literal `duration`:

- `{{trap|25|100|Cun|duration}}` renders
  `1 + floor(2*sqrt((1+low/100)*stat))` over the same effectiveness range,
  i.e. `3–7` plus `trap:25–100,Cun,duration` for 25/100.
- `{{trap|12|60|Cun|duration}}` renders `3–6` plus
  `trap:12–60,Cun,duration`.
- Duration mode accepts no local coefficient/offset/divisor/rounding and no
  fifth parameter; any other mode or extra term fails closed with
  `no_annotation`, never a partial call.
- The 13 linear slots keep their exact A4-TRAP fragments; the three-parameter
  contract is unchanged.

### Per-slot outcome

| Slot | Before | After | Fragment | Source |
| --- | --- | --- | --- | --- |
| `T_FLASH_BANG_TRAP:1` | sampled `non_linear_trap_effectiveness` | `ok` | `{{trap\|25\|100\|Cun\|duration}}` | `traps.lua:1192` |

All other 13 trap slots are byte-identical to A4-TRAP.

### Implementation

- `backend/talent_scaling/wiki.py`: `render_trap_fragment(..., mode=None)`
  accepts `mode="duration"` and emits the fourth parameter;
  `TRAP_NON_LINEAR_SLOTS` is removed and `TRAP_DURATION_SLOTS` holds the exact
  Flash Bang mapping; `_trap_slot` uses the same reviewed-spec validation and
  fails closed on a missing duration field.
- `backend/test_talent_scaling.py`: duration mode exact fragment and formula
  endpoint checks, Trap Priming endpoints, invalid mode/local-term failures,
  all-14-`ok`, and the Flash Bang mapping. Linear tests are unchanged.
- Tests: 349 pass, 3 skipped. No engine run; the P0 artifacts were
  re-projected.

### Bucket projection

Re-projected base + DLC from `/tmp/opencode/ts5-p0/combined-full` against the
A4-TRAP export `/tmp/opencode/ts5-a4-trap/combined-full`.

- Only `T_FLASH_BANG_TRAP:1` changes; the other 13 trap slots and every
  non-trap slot are byte-identical.
- `ok 3153 -> 3154`; `no_annotation 556 -> 555`; `needs_manual 39`,
  `unsupported 14`, and `literal 7` unchanged.
- The changed `slots.json` entry is only `T_FLASH_BANG_TRAP:1`;
  `talents.json` records are unchanged.

### Follow-up

`Template:Trap` must land with the optional fourth parameter before these
fragments are published. The A6 queued edit in `docs/wiki-templates.md` now
carries the exact duration rendering and fail-closed rules.

## A5c literal placeholders outcome (2026-12-10)

`export.build_description` now accepts an explicit ordinal -> argument-index
placeholder map for slots that `wiki.render_slot` marked `status: "literal"`.
The map is merged with the correlated-slot map, so a literal marks the exact
same format span without duplicating the renderer's status logic.
`build_export` renders each slot once before rebuilding the description, then
verifies that same rendered record. `no_annotation`, `needs_manual`, and
`unsupported` slots are never added to the map, so their description text is
unchanged. A literal without a positive `format_ordinal`/`arg_index` stays
unmarked and fails closed in `pagegen` as a declared slot with no placeholder.

The A2 literals now reach generated `desc=`. Against the P0 combined-full
artifact:

- `T_RESOLVE:1` changed `... stamina increase by 1.00.` to
  `... stamina increase by #slot{T_RESOLVE:1}.`; `pagegen` substitutes the
  literal record to get `1.00` back.
- Seven talents change: `T_EMERGENCY_STEAM_PURGE`, `T_GESTURE_OF_MALICE`,
  `T_GOLEM_DESTRUCT`, `T_PSYCHOMETRY`, `T_RESOLVE`, `T_SELF_SACRIFICE`, and
  `T_TIME_STOP`.
- Total placeholders move `2932 -> 2939`; all non-literal talent records and
  every slot record are byte-identical to the A4-TRAPb export.
- Buckets do not move: `ok 3154`, `no_annotation 555`, `needs_manual 39`,
  `unsupported 14`, `literal 7` across `1488` talents / `3769` slots.

The seven literal talents also carry other sampled slots, so a full
`pagegen.render_description` still fails closed on those missing placeholders;
that is the existing pagegen policy, not an A5c regression. A small
phase1-shaped fixture (`Regen %0.2f.` -> `Regen #slot{T_RESOLVE:1}.` -> `Regen
1.00.`) proves the literal end-to-end path without a manual patch. No engine
run, no wiki edit. A4-SQRT/A4-COND can now emit literals into the existing
channel; A5c leaves no residual blocker.

## A4-SQRT weapon-mastery/Psiblades outcome (2026-12-10)

The 12-slot sqrt cluster is resolved through the A5a literal channel, not a
template. `wiki.SOURCE_REVIEWED_SQRT` keys the exact slot id; `render_slot`
emits `status: "literal"` with plain display text and a `path:line` citation,
and never overrides a correlated slot. Eleven slots are literal. The remaining
target, `T_UNARMED_MASTERY:1`, stays sampled because its source value is
`self.level * 0.5` and the literal channel has no verified character-level atom;
baking the baseline `12.5` would be a fit.

| Slot | Decision | Literal text / reason | Source | Display site |
| --- | --- | --- | --- | --- |
| `T_WEAPONS_MASTERY:0` | literal | `100 * sqrt(Talent Level / 5) / 1.5` | `techniques/combat-training.lua:184` | `:189` |
| `T_KNIFE_MASTERY:0` | literal | `100 * sqrt(Talent Level / 5) / 1.5` | `techniques/combat-training.lua:202` | `:207` |
| `T_SLING_MASTERY:0` | literal | `100 * sqrt(Talent Level / 5) / 1.5` | `techniques/sling.lua:27` | `:39` |
| `T_STAFF_MASTERY:0` | literal | `100 * sqrt(Talent Level / 5) / 1.5` | `spells/staff-combat.lua:100` | `:105` |
| `T_UNARMED_MASTERY:0` | literal | `100 * sqrt(Talent Level / 5) / 1.5` | `techniques/unarmed-training.lua:67` | `:73` |
| `T_UNARMED_MASTERY:1` | sampled | `character_level_atom_unavailable` (`self.level * 0.5`) | `techniques/unarmed-training.lua:73` | `:73` |
| `T_STRENGTH_OF_PURPOSE:0` | literal | `100 * sqrt(Talent Level / 5) / 1.5` | `chronomancy/guardian.lua:29` | `:36` |
| `T_STEAMSAW_MASTERY:0` | literal | `100 * sqrt(Talent Level / 5) / 1.5` | `steam/butchery.lua:27` (orcs) | `:32` |
| `T_PSIBLADES:0` | literal | `1.076 + 0.324 * sqrt(Talent Level)` | `gifts/mindstar-mastery.lua:38` | `:74` |
| `T_PSIBLADES:1` | literal | `0.65 + 0.51 * sqrt(Talent Level)` | `gifts/mindstar-mastery.lua:39` | `:74` |
| `T_PSIBLADES:2` | literal | `1.076 + 0.324 * sqrt(Talent Level)` | `gifts/mindstar-mastery.lua:37` | `:74` |
| `T_PSIBLADES:3` | literal | `100 * sqrt(Talent Level / 5) / 1.5` | `gifts/mindstar-mastery.lua:41` | `:74` |

`base` paths are under `game/modules/tome/data/talents/`; the Steamsaw source is
`game/addons/tome-orcs/tome-orcs/data/talents/steam/butchery.lua`. The four
Psiblades slots keep their four source forms: slots `0` and `2` are identical
because `getStatmult` and `getPowermult` are both `1.076 + 0.324*sqrt(level)`,
while `1` and `3` differ.

Projection from `/tmp/opencode/ts5-p0/combined-full` with
`source_root=/tmp/opencode/ts5-p0/overlay` (no engine run), compared with the
A5c export:

- Buckets: `ok 3154`, `no_annotation 555 -> 544`, `needs_manual 39`,
  `unsupported 14`, `literal 7 -> 18`; `1488` talents / `3769` slots unchanged.
- Exactly 11 slot status moves, all `no_annotation/conditional_value ->
  literal`: the literal rows above. One additional reason-only change:
  `T_UNARMED_MASTERY:1` `conditional_value ->
  character_level_atom_unavailable`. No other slot record or talent record
  changes.
- The 75-page cohort: `27 ok / 7 literal / 83 sampled / 2 manual / 1
  unsupported -> 27 ok / 18 literal / 72 sampled / 2 manual / 1 unsupported`.
- Eight talents gain placeholders (`T_KNIFE_MASTERY 0->1`, `T_PSIBLADES 0->4`,
  `T_SLING_MASTERY 0->1`, `T_STAFF_MASTERY 0->1`, `T_STEAMSAW_MASTERY 0->1`,
  `T_STRENGTH_OF_PURPOSE 0->1`, `T_UNARMED_MASTERY 0->1`, `T_WEAPONS_MASTERY
  0->1`); the description layout stays `verified`.
- Full-page `pagegen` remains fail-closed on the companion sampled slots of
  these talents (`T_SLING_MASTERY:1`, `T_UNARMED_MASTERY:1`, and the other
  unresolved Psiblades consumers), matching the A5c policy. The literal span
  itself substitutes end to end.

No new wiki template, no engine run, no wiki edit, no generated artifact in
git. Follow-up: a future atom card can consider a verified character-level
literal atom for `T_UNARMED_MASTERY:1`; it is deliberately outside this write
set. A4-COND is the next sampling batch.

## Card A4-SR-COND outcome: CONDITIONAL source review (2026-12-10)

All 20 CONDITIONAL source-review rows are read. The card replaced each
provisional route with the exact formula and `path:line`; no status, fragment,
artifact, or wiki page changed, and no engine was run. The 120-slot A1
reconciliation and every non-target row are untouched.

| Route | Slots | Targets |
| --- | ---: | --- |
| Literal (A5 plain text) | 18 | `T_BALANCE:0/1`, `T_BLENDED_THREADS:0`, `T_BLOOM_HEAL:0`, `T_BODIES_RESERVE:0`, `T_COMPACT_STEAM_TANK:0`, `T_DIMENSIONAL_SHIFT:0`, `T_DREAM_WALK:0`, `T_GOLEM_PORTAL:0`, `T_JINXED_TOUCH:0/1`, `T_MASTER_SUMMONER:0`, `T_MECHARACHNID_CHASSIS:0`, `T_PREORDAIN:0`, `T_PSIONIC_DUPLICATION:0`, `T_PSYCHOMETRY:0`, `T_STEP_UP:0`, `T_VILE_POISONS:0` |
| Existing template carrier | 0 | none: no existing template carries a talent-local conditional formula exactly |
| Sampled precise reason | 2 | `T_BALANCE:2`, `T_TIME_STOP:0` (`state_dependent`) |
| **Total** | **20** | |

The two sampled rows keep sampled status: `T_BALANCE:2` is the learned
solipsism threshold, and `T_TIME_STOP:0` is the Extension/paradox-wrapped
duration. `T_JINXED_TOUCH:0/1` are the only piecewise literals; both are keyed
to raw talent level at fixed breakpoints. `T_PSYCHOMETRY:0` is the only target
whose sibling rows were already resolved by A2 (`:1` literal, `:2` equipment).

### A4-COND sub-batch split (20 reviewed slots)

| Sub-batch | Slots | Likely write set | Gate |
| --- | ---: | --- | --- |
| C1 closed-form literals | 15 | `wiki.py` reviewed-literal map; `test_talent_scaling.py` | one exact formula per slot; no rounding or fit |
| C2 stat-atom literal | 1 | `wiki.py`, tests; `docs/wiki-templates.md` only if the atom label is documented | approve `Willpower` as plain display text |
| C3 piecewise raw-level literals | 2 | `wiki.py`, tests | piecewise form is plain text, not a template |
| C4 precise sampled reasons | 2 | `wiki.py` reason detail, tests | no literal; pagegen still fails closed |
| **Total** | **20** | | |

C1: `T_BALANCE:0/1`, `T_BLENDED_THREADS:0`, `T_BODIES_RESERVE:0`,
`T_COMPACT_STEAM_TANK:0`, `T_DIMENSIONAL_SHIFT:0`, `T_DREAM_WALK:0`,
`T_GOLEM_PORTAL:0`, `T_MASTER_SUMMONER:0`, `T_MECHARACHNID_CHASSIS:0`,
`T_PREORDAIN:0`, `T_PSIONIC_DUPLICATION:0`, `T_PSYCHOMETRY:0`, `T_STEP_UP:0`,
`T_VILE_POISONS:0` (15). C2: `T_BLOOM_HEAL:0` (1). C3: `T_JINXED_TOUCH:0/1`
(2). C4: `T_BALANCE:2`, `T_TIME_STOP:0` (2).

A4-COND totals 25 CONDITIONAL slots. The other five were outside this read set
and still need source confirmation before the card runs: `T_ENTROPY:0`,
`T_MILITANT_MIND:0`, `T_SHADOW_WARRIORS:2`, `T_SHADOW_WARRIORS:4`,
`T_SLING_MASTERY:1`. The four closed-form rows would join C1 if confirmed;
`T_ENTROPY:0` is a duration expression and needs its own read before
assignment. Until then C1 stays at 15 and the A4-COND cohort is 20 reviewed
plus 5 pending, not 25 emitted.

All 20 keep class CONDITIONAL; the A1 per-class count stays `25 CONDITIONAL`,
the slot reconciliation stays `18 static + 86 sampled + 15 manual +
1 unsupported = 120`, and no export artifact is touched. A4-COND writes the
literals; this card only records their routes. The remaining 20 source-review
rows are the non-CONDITIONAL subset for A4-COMP.


## Card A4-COND-a outcome: reviewed conditional literals (2026-12-10)

All 20 A4-SR-COND targets are accounted for. Eighteen are source-proven literals
in `wiki.SOURCE_REVIEWED_CONDITIONAL`; `T_BALANCE:2` and `T_TIME_STOP:0` stay
sampled with their existing `SOURCE_PROVEN_STATIC` `state_dependent` reasons.
No new template was introduced, no engine was run, and no wiki page was edited.

### Per-slot outcome

| Slot | Decision | Literal text / reason | Source |
| --- | --- | --- | --- |
| `T_BALANCE:0` | literal | `min(10 + 10 * Talent Level, 100)` | `game/modules/tome/data/talents/psionic/solipsism.lua:73` |
| `T_BALANCE:1` | literal | `min(10 + 10 * Talent Level, 100)` | `game/modules/tome/data/talents/psionic/solipsism.lua:73` |
| `T_BALANCE:2` | sampled | `state_dependent`; unchanged A2 reason | `game/modules/tome/data/talents/psionic/solipsism.lua:44,78,101` |
| `T_BLENDED_THREADS:0` | literal | `ceil(Talent Level)` | `game/modules/tome/data/talents/chronomancy/threaded-combat.lua:156` |
| `T_BLOOM_HEAL:0` | literal | `7 + Willpower * 0.5` | `game/modules/tome/data/talents/misc/objects.lua:359` |
| `T_BODIES_RESERVE:0` | literal | `min(15, ceil(2 * Talent Level) + 1)` | `game/addons/tome-possessors/data/talents/psionic/body-snatcher.lua:28` |
| `T_COMPACT_STEAM_TANK:0` | literal | `floor(5 * Talent Level)` | `game/addons/tome-orcs/tome-orcs/data/talents/steam/physics.lua:87` |
| `T_DIMENSIONAL_SHIFT:0` | literal | `ceil(Talent Level)` | `game/modules/tome/data/talents/chronomancy/spacetime-weaving.lua:99` |
| `T_DREAM_WALK:0` | literal | `max(0, 7 - floor(Talent Level))` | `game/modules/tome/data/talents/psionic/dreaming.lua:152` |
| `T_GOLEM_PORTAL:0` | literal | `min(100, 15 * Raw Talent Level + 25)` | `game/modules/tome/data/talents/spells/golemancy.lua:485` |
| `T_JINXED_TOUCH:0` | literal | `1 (Raw Talent Level 0-1), 2 (Raw Talent Level 2-3), 3 (Raw Talent Level 4+)` | `game/addons/tome-cults/tome-cults/data/talents/demented/calamity.lua:37-46` |
| `T_JINXED_TOUCH:1` | literal | `1 (Raw Talent Level 0-2), 1.5 (Raw Talent Level 3-4), 2 (Raw Talent Level 5+)` | `game/addons/tome-cults/tome-cults/data/talents/demented/calamity.lua:28-36` |
| `T_MASTER_SUMMONER:0` | literal | `min(30, max(5, Raw Talent Level / 15 * 100))` | `game/modules/tome/data/talents/gifts/summon-advanced.lua:30` |
| `T_MECHARACHNID_CHASSIS:0` | literal | `Raw Talent Level * 3` | `game/addons/tome-orcs/tome-orcs/data/talents/steam/mecharachnid.lua:658` |
| `T_PREORDAIN:0` | literal | `min(7, 1 + Talent Level)` | `game/addons/tome-cults/tome-cults/data/talents/demented/calamity.lua:83` |
| `T_PSIONIC_DUPLICATION:0` | literal | `ceil(Talent Level) + 1` | `game/addons/tome-possessors/data/talents/psionic/body-snatcher.lua:218-222` |
| `T_PSYCHOMETRY:0` | literal | `1.1539 * Talent Level` | `game/modules/tome/data/talents/psionic/mentalism.lua:28` |
| `T_STEP_UP:0` | literal | `min(100, 20 * Raw Talent Level)` | `game/modules/tome/data/talents/techniques/battle-tactics.lua:52` |
| `T_TIME_STOP:0` | sampled | `state_dependent`; unchanged A2 reason | `game/modules/tome/data/talents/chronomancy/speed-control.lua:102` |
| `T_VILE_POISONS:0` | literal | `20 * Talent Level` | `game/modules/tome/data/talents/cunning/poisons.lua:285` |

The two `JINXED_TOUCH` literals are the only piecewise rows; both key on raw
talent level. `T_BLOOM_HEAL:0` uses `Willpower` as the plain display atom.

### Implementation

- `backend/talent_scaling/wiki.py`: added `SOURCE_REVIEWED_CONDITIONAL` keyed by
  the exact 18 slot ids. `render_slot` consults it only while the slot is not
  correlated and its current reason is `conditional_value`, so a future
  correlated or re-bucketed slot is not overridden. The map emits the A5a
  `status: "literal"` record with `literal.text`/`literal.source`; it never
  emits a template.
- `backend/test_talent_scaling.py`: added `ConditionalSourceReviewTests` for all
  18 formulas, the piecewise Jinxed Touch rows, the Bloom Heal `Willpower` atom,
  the two sampled reasons, a non-target `T_ENTROPY:0` unchanged check, one
  literal export placeholder plus `pagegen` substitution, and byte-identical
  repeated export.
- Tests: `371` pass, 3 skipped.

### Bucket projection

Re-projected from `/tmp/opencode/ts5-p0/combined-full` with
`source_root=/tmp/opencode/ts5-p0/overlay` (no engine run). Exactly the 18
literal targets move, all
`no_annotation/conditional_value -> literal`; the two sampled targets and every
non-target slot are byte-identical.

- Combined: `ok 3154`, `no_annotation 544 -> 526`, `literal 18 -> 36`,
  `needs_manual 39`, `unsupported 14`; `1488` talents / `3769` slots unchanged.
- Exactly 16 talent records change (the 16 pages that gain a literal
  placeholder): `T_BALANCE`, `T_BLENDED_THREADS`, `T_BLOOM_HEAL`,
  `T_BODIES_RESERVE`, `T_COMPACT_STEAM_TANK`, `T_DIMENSIONAL_SHIFT`,
  `T_DREAM_WALK`, `T_GOLEM_PORTAL`, `T_JINXED_TOUCH`, `T_MASTER_SUMMONER`,
  `T_MECHARACHNID_CHASSIS`, `T_PREORDAIN`, `T_PSIONIC_DUPLICATION`,
  `T_PSYCHOMETRY`, `T_STEP_UP`, `T_VILE_POISONS`.
- Total placeholders `2950 -> 2968` (+18).
- The 75-page A1 cohort: `27 ok / 18 literal / 72 sampled / 2 manual / 1
  unsupported -> 27 ok / 36 literal / 54 sampled / 2 manual / 1 unsupported`.

The two sampled targets keep the same `state_dependent` reason strings; their
slot records are byte-identical to the A4-SQRT projection.

### Follow-up

The five unread CONDITIONAL slots remain out of this card: `T_ENTROPY:0`,
`T_MILITANT_MIND:0`, `T_SHADOW_WARRIORS:2/4`, and `T_SLING_MASTERY:1`.
`T_ENTROPY:0` still needs its duration source read before assignment; the other
four are closed-form candidates for a later A4-COND sub-batch. The full base +
DLC extraction remains the QA gate before A7.

## Card A4-COND-b outcome: remaining conditional slots (2026-12-10)

All five A4-COND targets left by A4-COND-a are accounted for. Four are
source-proven literals in `wiki.SOURCE_REVIEWED_CONDITIONAL`; `T_ENTROPY:0` is a
precise sampled duration reason. No new template was introduced, no engine was
run, and no wiki page was edited.

### Per-slot outcome

| Slot | Decision | Literal text / reason | Source | Display site |
| --- | --- | --- | --- | --- |
| `T_ENTROPY:0` | sampled | `state_dependent`; `getExtensionModifier` applies the current paradox modifier and the Extension talent power to the talent-level curve | `chronomancy/energy.lua:176`; helper `chronomancy/chronomancer.lua:188-203` | `energy.lua:197` |
| `T_MILITANT_MIND:0` | literal | `2 * Talent Level` | `misc/races.lua:631` | `races.lua:631` |
| `T_SHADOW_WARRIORS:2` | literal | `Raw Talent Level` | `cursed/shadows.lua:485-486` | `shadows.lua:526` |
| `T_SHADOW_WARRIORS:4` | literal | `max(3, 8 - Raw Talent Level)` | `cursed/shadows.lua:525` | `shadows.lua:526` |
| `T_SLING_MASTERY:1` | literal | `floor(Talent Level / 2)` | `techniques/sling.lua:29` | `sling.lua:39` |

Base paths are under `game/modules/tome/data/talents/`. `T_MILITANT_MIND:0` is
the direct `%0.1f` argument at `races.lua:631`; `T_SLING_MASTERY:1` is the
`ammo_mastery_reload` return at `sling.lua:29`, not the sqrt weapon-damage
companion (`T_SLING_MASTERY:0`, already literal from A4-SQRT).
`T_SHADOW_WARRIORS:2` is `getDominateLevel` and `:4` is the `fadeCooldown`
local, both keyed to `getTalentLevelRaw`. `T_ENTROPY:0` cannot be a literal:
`getExtensionModifier` floors the value by the live paradox modifier and then
ceils it by the Extension power, with a `max(1, ...)` clamp, so the duration
depends on current paradox and on whether Extension is assigned to Entropy.

### Implementation

- `backend/talent_scaling/wiki.py`: `SOURCE_REVIEWED_CONDITIONAL` now has 23
  entries. `render_slot` gates each entry on the slot's recorded reason via
  `from_reason` (default `conditional_value`); a sampled entry emits
  `no_annotation` with its precise reason instead of a literal. `T_ENTROPY:0`
  uses `from_reason: "no_transform_fit"` because that is the recorded
  pre-verification spelling; `expression_unverified` is only its post-export
  spelling, so a re-bucketed slot fails closed. The map still emits the A5a
  `status: "literal"` record with `literal.text`/`literal.source` and never
  emits a template.
- `backend/test_talent_scaling.py`: added
  `RemainingConditionalSourceReviewTests` for the four literals, the
  `T_ENTROPY:0` reason and its `path:line` detail, the reason gate (both a
  literal and the sampled entry), Sling export placeholder plus `pagegen`
  substitution, the sampled Entropy no-placeholder path, and a non-target
  sibling. Two A4-SQRT tests used `T_SLING_MASTERY:1` as the unreviewed/sampled
  companion; they now use another unreviewed slot and the Entropy row.
- Tests: `380` pass, 3 skipped.

### Bucket projection

Re-projected from `/tmp/opencode/ts5-p0/combined-full` with
`source_root=/tmp/opencode/ts5-p0/overlay` against the A4-COND-a projection (no
engine run). Exactly the five targets move; every other slot record, reason, and
talent record is byte-identical.

- Combined: `ok 3154`, `no_annotation 526 -> 522`, `literal 36 -> 40`,
  `needs_manual 39`, `unsupported 14`; `1488` talents / `3769` slots unchanged.
- Four status moves, all `no_annotation/conditional_value -> literal`:
  `T_MILITANT_MIND:0`, `T_SHADOW_WARRIORS:2`, `T_SHADOW_WARRIORS:4`,
  `T_SLING_MASTERY:1`.
- One reason-only change: `T_ENTROPY:0`
  `no_annotation/expression_unverified -> no_annotation/state_dependent`. Its
  stale `expression_checked`/`expression_reason` evidence is replaced by the
  precise `reason_detail`.
- Three talent records change and gain the literal placeholders:
  `T_MILITANT_MIND 0 -> 1`, `T_SHADOW_WARRIORS 0 -> 2`, `T_SLING_MASTERY
  1 -> 2`; total placeholders `2968 -> 2972` (+4), all layouts stay `verified`.
- The 75-page A1 cohort: `27 ok / 36 literal / 54 sampled / 2 manual / 1
  unsupported -> 27 ok / 40 literal / 50 sampled / 2 manual / 1 unsupported`.
- Full-page `pagegen` assembles `T_MILITANT_MIND` and now `T_SLING_MASTERY`
  end to end (`... reload rate by floor(Talent Level / 2).`).
  `T_SHADOW_WARRIORS` still fails closed on its three remaining sampled
  companions, and `T_ENTROPY` has no placeholder, matching A5c policy.

No new wiki template, no engine run, no wiki edit, no generated artifact in
git. A4-COMP remains the sampling batch.

## Card A5d outcome: placeholders for every resolved slot (2026-12-10)

`export._resolved_placeholders` replaces the A5c literal-only map. A slot gets
`#slot{TALENT:ordinal}` when its final render/verify record has status `ok`,
`needs_manual`, or `literal` and a positive `format_ordinal`/`arg_index`. The
map is merged into `build_description` under the raw correlated-slot map, so a
correlated span is never overwritten and identical spans are deduplicated.
`no_annotation`, `unsupported`, and static/text slots stay unmarked. A missing
span still fails closed in `pagegen` as a declared slot with no placeholder.

`build_export` now runs the whole render/verify chain first
(`render_slot` -> `verify_expression` -> `xexpr.verify_slot` ->
`verify_x_expression`) and rebuilds the description only after the final status
is known. This is what makes a slot recovered from sampled to `ok` mark its
span; the earlier A5c order rebuilt before `verify_expression` and could not see
that transition.

Projected from `/tmp/opencode/ts5-a7-rerun/combined-full` with
`source_root=/tmp/opencode/ts5-a7-rerun/overlay` (no engine run):

- Buckets are unchanged: `ok 3154`, `no_annotation 522`, `needs_manual 39`,
  `unsupported 14`, `literal 40` across `1488` talents / `3769` slots.
- `slots.json` is byte-identical to the A4-COND-b rerun export
  (`sha256 f30d704e5359...`); only `talents.json` moves.
- `202` talent records gain placeholders, total `2972 -> 3247` (`+275`).
  `199` change only `description`/`placeholders`; three also upgrade
  `layout` `approx -> token_order` (`T_SELF_PERSISTENCE`,
  `T_TEMPEST_OF_METAL`, `T_UNFLINCHING_RESOLVE`) because their newly marked
  span now splices against the recorded text.
- `T_BEAR_TRAP` has two placeholders (`:0` damage, `:1` bleeding) and
  assembles with `(20 + {{trap|25|100|Cun}} * 10)` at both spans.

75-page cohort (`audit.json` `full_pages`, truthy `page_dir`,
`comparable_slots == 0`, `excluded_shape_slots == 0`):

- `pagegen` coverage `27/75 -> 35/75`; the eight recovered pages are the seven
  trap talents plus `T_BEAR_TRAP`.
- Remaining `40` pages: `37` still list a sampled slot with no placeholder
  (`50` slots: `expression_unverified 21`, `conditional_value 15`,
  `equipment_state 7`, `state_dependent 4`, `level_scaling 1`,
  `ambiguous_transform 1`, `character_level_atom_unavailable 1`), `2` fail on
  a `needs_manual` fragment that still contains `<x>` (stubbed randomness /
  no source candidate), and `1` is `unsupported` because call arguments differ
  between discovery contexts. A5d does not convert any of these to `ok`.

Tests: `387` pass, 3 skipped. No engine run, no wiki edit, no generated
artifact in git.

## Card F1 outcome: A4-SR-COMP source review (2026-12-10)

Reviewed all 20 non-CONDITIONAL `†` rows against the pinned 1.7.6 sources.
The `†` markers in the A1 table are left intact as provenance; every marked
slot in this subset is accounted for below, so no `†` slot remains unresolved.
No engine run, no code change. DLC sources are absent from the pinned worktree
(`game/addons/` contains only `.keep`), so addon citations were read from the
installed DLC tree at `/home/glenn/code/t-engine4/game/addons/`; the pinned
worktree has no DLC checkout to compare against. The installed DLC addons are
version 1.7.4 while the pinned base is 1.7.6; the extraction uses that installed
DLC overlay. The pinned worktree was not modified; paths below are repo-relative.

| Slot | Route | Formula / reason | Source | Carrier | Confidence |
| --- | --- | --- | --- | --- | --- |
| `T_ASSEMBLE:0` | literal / `cs` + arithmetic | `max(1, Character Level + floor(combatScale(Talent Level, -6, 0.9, 2, 5)))` | `game/modules/tome/data/talents/spells/master-of-bones.lua:445` (`getLevel`), `:498` (info); `game/modules/tome/class/interface/Combat.lua:1505` (`combatScale`) | `{{cs\|Talent Level\|-6\|0.9\|2\|5}}` plus `max(1, Character Level + floor(...))`; A5a literal also works | Exact. `_getLevel` is the reverse-argument wrapper from `game/modules/tome/data/talents.lua:92-94`; `self.level` is the caster's character level. |
| `T_GESTURE_OF_MALICE:0` | A5a literal | `min(30, (sqrt(Talent Level) - 0.5) * 12)` (displayed positive; `getResistAllChange` is the negation) | `game/modules/tome/data/talents/cursed/gestures.lua:219-220` (helper), `:223-227` (info) | A5a plain literal | Exact. |
| `T_GOLEM_ARMOUR:1` | A5a literal | `Combat Training Mastery * (Raw Talent Level * 1.4 - 4.2)` (armour) | `game/modules/tome/data/talents/spells/golem.lua:470` (`getArmor`), `:472-479` (info); `game/engines/default/engine/interface/ActorTalents.lua:936-937` (`getTalentTypeMastery`) | A5a literal with a `Combat Training Mastery` atom | Exact. Mastery is the golem actor's `technique/combat-training` mastery; raw level, not effective level. |
| `T_GOLEM_ARMOUR:2` | A5a literal | `Combat Training Mastery * (Raw Talent Level * 5 - 15)` (hardiness) | `golem.lua:469` (`getArmorHardiness`), `:472-479`; `ActorTalents.lua:936-937` | A5a literal with `Combat Training Mastery` atom | Exact; same mastery caveat. |
| `T_GOLEM_ARMOUR:3` | A5a literal | `Combat Training Mastery * (Raw Talent Level * 1.9 - 5.7)` (critical reduction) | `golem.lua:471` (`getCriticalChanceReduction`), `:472-479`; `ActorTalents.lua:936-937` | A5a literal with `Combat Training Mastery` atom | Exact; same mastery caveat. |
| `T_GOLEM_DESTRUCT:0` | A5a literal / already literal | `4` (radius) | `golem.lua:437` (`radius = 4`), `:455-458` (info) | A5a literal | Proven static; export already carries `4`. |
| `T_GOLEM_DESTRUCT:1` | A5a literal | `damDesc(golem, FIRE, 50 + 10 * Golem Level)`; status-free fixed context reduces to `50 + 10 * Golem Level`. The golem's `forceLevelup` tracks the summoner's level. | `golem.lua:449` (action), `:455-458` (info); `game/modules/tome/data/talents.lua:100` (`damDesc`); `game/modules/tome/data/talents/spells/golemancy.lua:102` (`forceLevelup`) | A5a literal | Exact for the status-free context. `damDesc` can halve the displayed damage while dazed/stunned; this is a combat-state modifier, not a scaling input. |
| `T_LIFE_SUPPORT:0` | sampled: `equipment_state` | `data.power + data.inc_stat` from `getInscriptionData(t.short_name)` for the equipped Life Support Suit; `inc_stat` is computed from the character's stats. | `game/addons/tome-orcs/tome-orcs/data/talents/steam/other.lua:114-117`; `game/modules/tome/class/interface/ActorInscriptions.lua:127-146` | stays sampled | Not exact from a fixed character context: the inscription's power and stat-derived `inc_stat` are equipment data. |
| `T_LIFE_SUPPORT:1` | sampled: `equipment_state` | `data.cooldown_mod` from the same equipped inscription data. | `game/addons/tome-orcs/tome-orcs/data/talents/steam/other.lua:114-117`; `ActorInscriptions.lua:127-146` | stays sampled | Not exact from a fixed character context: cooldown mod comes from the equipped inscription. |
| `T_MOLTEN_METAL:0` | A5a literal | `10 + 7 * Talent Level` (`getResist`) | `game/addons/tome-orcs/tome-orcs/data/talents/steam/furnace.lua:62` (`getResist`), `:88-97` (info) | A5a literal | Exact. |
| `T_MOLTEN_METAL:1` | sampled: `state_dependent` | `getResist * 0.75^Molten Points`; the "current" value depends on the active Furnace/molten-point stack count, reset on rest/run. | `game/addons/tome-orcs/tome-orcs/data/talents/steam/furnace.lua:62,69-72,97` | stays sampled | Not exact from a fixed context: molten stacks are combat state. This corrects the A1 "emit literal" route. |
| `T_OGRE_WRATH:0` | existing `css` | `floor(combatStatScale(Strength, 5, 12))` | `game/modules/tome/data/talents/misc/races.lua:1081` (`getduration`), `:1096` (info); `game/modules/tome/class/interface/Combat.lua:1574-1575` (`combatStatScale`); `game/engines/default/engine/interface/ActorStats.lua:123-139` (`getStat`) | `{{css\|Str\|5\|12}}` with `rounding: floor` recorded in slot data | Exact. The actual first argument is the actor's effective `getStat("str", nil, true)`, identical to the `css` stat input. The only transform is `math.floor`; it is a recorded rounding, not a reason to stay sampled. |
| `T_PSYCHOMETRY:1` | A5a literal / already literal | `200` (`100 * getMaterialMult`, where `getMaterialMult` returns `2`) | `game/modules/tome/data/talents/psionic/mentalism.lua:29` (`getMaterialMult`), `:68-71` (info) | A5a literal | Proven static; export already carries `200`. |
| `T_PSYCHOMETRY:2` | sampled: `equipment_state` | Sum over worn items of `min((material_level or 1) * 2, getPsychometryCap(t))` for items with `power_source` psionic, nature, or antimagic. | `game/modules/tome/data/talents/psionic/mentalism.lua:30-41` (`getPsychometryCount`), `:68-71` (info) | stays sampled | Not exact from a fixed character context: depends on the worn-item set and each item's material level. |
| `T_PUSH_KICK:0` | sampled: `state_dependent` | Displayed `100 * (0.1 + getStrikingStyle(self, dam))`; `getStrikingStyle` is zero unless Striking Stance is active, then adds that talent's active damage. | `game/modules/tome/data/talents/techniques/unarmed-discipline.lua:39` (`getDamage`), `:100-106` (info); `game/modules/tome/data/talents/techniques/techniques.lua:272-279` (`getStrikingStyle`) | stays sampled | Not exact from a fixed context: the value changes while Striking Stance is active. This confirms A2's move from static to state-dependent. |
| `T_SHOCKWAVE_BOMB:0` | sampled: `equipment_state` | `dam = 1` only without an alchemist gem; with ammo, `computeDamage` uses `ammo.alchemist_power`, `alchemist_bomb.power`, Spellpower, and the active infusion. | `game/modules/tome/data/talents/spells/explosives.lua:223-228` (`computeDamage`), `:290-297` (info); `game/modules/tome/class/interface/Combat.lua:2423-2431` (`hasAlchemistWeapon`) | stays sampled | Not exact from a fixed character context: the equipped quiver/gem and infusion state change the displayed damage. |
| `T_SLOW_MOTION:0` | A5a literal | `min(90, 15 + (Dexterity / 10) * Talent Level)`. `getDex(10, true)` scales Dexterity by `10/100`; the prior route's `15 + Dex * TL` was missing that scale. | `game/modules/tome/data/talents/techniques/field-control.lua:129-130` (activate), `:138-141` (info); `game/engines/default/engine/interface/ActorStats.lua:50-52` (generated `getDex`), `:123-139` (`getStat`) | A5a literal with a `Dexterity` atom | Exact. |
| `T_THROW_BOMB:0` | sampled: `equipment_state` | Same `dam = 1` without an alchemist gem; with ammo, `computeDamage` uses the gem power, Spellpower, and active infusion. | `game/modules/tome/data/talents/spells/explosives.lua:44-56` (`computeDamage`), `:140-147` (info); `Combat.lua:2423-2431` (`hasAlchemistWeapon`) | stays sampled | Not exact from a fixed character context: equipped gem and infusion state. |
| `T_TIME_STOP:1` | A5a literal / already literal | `100` (getReduction returns 100) | `game/modules/tome/data/talents/chronomancy/speed-control.lua:101` (`getReduction`), `:114-116` (info) | A5a literal | Proven static; export already carries `100`. |
| `T_WORM_THAT_WALKS:0` | existing `ctspd` + arithmetic | `(60 + combatTalentSpellDamage(t, 15, 450)) / 7`. `getPower` returns three values; only the first is displayed and used for life. The third (`combatTalentLimit(t,100,27,55)`) is unused by this slot. | `game/addons/tome-cults/tome-cults/data/talents/demented/friend-of-the-worm.lua:348` (`getPower`), `:425-438` (info); `game/modules/tome/class/interface/Combat.lua:1822-1827` (`combatTalentSpellDamage`) | `{{ctspd\|15\|450}}` plus literal `(60 + ...) / 7` | Exact. This corrects the A1 `ctl` route. |

### Reconciliation

- **13 exact/literal**: 3 existing-carrier slots (`T_ASSEMBLE:0`,
  `T_OGRE_WRATH:0`, `T_WORM_THAT_WALKS:0`) and 10 A5a literals
  (`T_GESTURE_OF_MALICE:0`, `T_GOLEM_ARMOUR:1/2/3`,
  `T_GOLEM_DESTRUCT:0/1`, `T_MOLTEN_METAL:0`, `T_PSYCHOMETRY:1`,
  `T_SLOW_MOTION:0`, `T_TIME_STOP:1`).
- **7 sampled**: 5 equipment (`T_LIFE_SUPPORT:0/1`, `T_PSYCHOMETRY:2`,
  `T_SHOCKWAVE_BOMB:0`, `T_THROW_BOMB:0`) and 2 state
  (`T_MOLTEN_METAL:1`, `T_PUSH_KICK:0`).
- **0 remaining instability**: `T_OGRE_WRATH:0` is exact under the existing
  `css` plus recorded-floor convention.

This corrects the F1 estimate of 14 exact/literal + 5 equipment/state +
1 instability: `T_MOLTEN_METAL:1` and `T_PUSH_KICK:0` are state-dependent, and
`T_OGRE_WRATH:0` resolves to the existing carrier. 14 - 2 + 1 = 13 exact;
5 + 2 = 7 sampled; 1 - 1 = 0 instability.

### Proposed A4-COMP sub-batches (20 reviewed slots)

- **A4-COMP-1 carriers and static literals (6):** `T_ASSEMBLE:0`,
  `T_OGRE_WRATH:0`, `T_WORM_THAT_WALKS:0`, `T_GOLEM_DESTRUCT:0`,
  `T_PSYCHOMETRY:1`, `T_TIME_STOP:1`. Reuse `cs`, `css`, and `ctspd`; record
  the `css` floor. No new template.
- **A4-COMP-2 composite/accessor literals (7):** `T_GESTURE_OF_MALICE:0`,
  `T_GOLEM_ARMOUR:1/2/3`, `T_GOLEM_DESTRUCT:1`, `T_MOLTEN_METAL:0`,
  `T_SLOW_MOTION:0`. Emit through the A5a plain-literal channel with the named
  atoms (`Combat Training Mastery`, `Character Level`, `Dexterity`).
- **A4-COMP-3 sampled reasons (7):** `T_LIFE_SUPPORT:0/1`,
  `T_MOLTEN_METAL:1`, `T_PSYCHOMETRY:2`, `T_PUSH_KICK:0`,
  `T_SHOCKWAVE_BOMB:0`, `T_THROW_BOMB:0`. Keep the precise reasons above; no
  new formula.

The remaining slots in the wider A4-COMP cluster are outside this A4-SR
subset and keep their existing routes.

### Confirmed presentation labels

The user confirmed two labels; no formula decision remains. `T_GOLEM_DESTRUCT:1`
uses `Golem Level` (the exact actor, tracked to the summoner), not
`Character Level`. `T_GOLEM_ARMOUR:1/2/3` use `Combat Training Mastery`; if no
mastery atom exists, A5a plain text can spell it out.

## Card F2a outcome: F1 exact literals (2026-12-10)

Added `SOURCE_REVIEWED_EXACT_LITERALS` and a reason-gated render branch in
`backend/talent_scaling/wiki.py`. Each entry uses the F1 source line and the
A5a plain-literal channel; no template, `pagegen.py`, or `export.py` change.
The guard fires only while the slot reason is `conditional_value`, so a
correlated, `ok`, or re-bucketed slot is untouched.

Projected from `/tmp/opencode/ts5-a5d/combined-export` with
`source_root=/tmp/opencode/ts5-a7-rerun/overlay` (no engine run):

| Slot | Before | After | Source |
| --- | --- | --- | --- |
| `T_GESTURE_OF_MALICE:0` | `no_annotation` (`conditional_value`) | `literal` | `game/modules/tome/data/talents/cursed/gestures.lua:220` |
| `T_GOLEM_ARMOUR:1` | `no_annotation` (`conditional_value`) | `literal` | `game/modules/tome/data/talents/spells/golem.lua:470` |
| `T_GOLEM_ARMOUR:2` | `no_annotation` (`conditional_value`) | `literal` | `game/modules/tome/data/talents/spells/golem.lua:469` |
| `T_GOLEM_ARMOUR:3` | `no_annotation` (`conditional_value`) | `literal` | `game/modules/tome/data/talents/spells/golem.lua:471` |
| `T_GOLEM_DESTRUCT:1` | `no_annotation` (`conditional_value`) | `literal` | `game/modules/tome/data/talents/spells/golem.lua:449` |
| `T_MOLTEN_METAL:0` | `no_annotation` (`conditional_value`) | `literal` | `game/addons/tome-orcs/tome-orcs/data/talents/steam/furnace.lua:62` |
| `T_SLOW_MOTION:0` | `no_annotation` (`conditional_value`) | `literal` | `game/modules/tome/data/talents/techniques/field-control.lua:130` |

Counts move `no_annotation 522 -> 515`, `literal 40 -> 47`; `ok` 3154,
`needs_manual` 39, and `unsupported` 14 are unchanged. Pagegen on the five
affected talents: `T_GESTURE_OF_MALICE`, `T_GOLEM_ARMOUR`, `T_GOLEM_DESTRUCT`,
and `T_SLOW_MOTION` go failed -> assembled; `T_MOLTEN_METAL` stays failed
because `T_MOLTEN_METAL:1` is still sampled with no placeholder. Overall
cohort pagegen `1094/1488 -> 1098/1488`. Tests: 391 pass, 3 skipped.

## Card F2a-carriers outcome: F1 existing carriers (2026-12-10)

Added `SOURCE_REVIEWED_CARRIERS` and a reason-gated `status: ok` branch in
`backend/talent_scaling/wiki.py`. Each entry keeps the existing wiki template
and records its fragment, template, args, floor rounding, and the two F1 source
lines; no literal channel, `pagegen.py`, or `export.py` change. The two
expression rows are `expression_unverified` in the rendered export, but raw
discovery rows still spell that pre-resolution reason `no_transform_fit`
(`verify_expression` renames it after a failed context-only search), so both
exact-id spellings are accepted; `ambiguous_transform` is never passed through
`verify_expression`.

Projected from `/tmp/opencode/ts5-f2a/combined-export` (F2a post state) with
`source_root=/tmp/opencode/ts5-a7-rerun/overlay` (no engine run):

| Slot | Before | After | Fragment | Source |
| --- | --- | --- | --- | --- |
| `T_ASSEMBLE:0` | `no_annotation` (`expression_unverified`) | `ok` | `max(1, Character Level + {{cs|Talent Level|-6|0.9|2|5}})` | `game/modules/tome/data/talents/spells/master-of-bones.lua:445`, `:498` |
| `T_OGRE_WRATH:0` | `no_annotation` (`ambiguous_transform`) | `ok` | `{{css|Str|5|12}}` | `game/modules/tome/data/talents/misc/races.lua:1081`, `:1096` |
| `T_WORM_THAT_WALKS:0` | `no_annotation` (`expression_unverified`) | `ok` | `(60 + {{ctspd|15|450}}) / 7` | `game/addons/tome-cults/tome-cults/data/talents/demented/friend-of-the-worm.lua:348`, `:425-438` |

Counts move `no_annotation 515 -> 512`, `ok 3154 -> 3157`; `literal` 47,
`needs_manual` 39, and `unsupported` 14 are unchanged. The 75-page pagegen
cohort moves `39/75 -> 42/75`: `T_ASSEMBLE`, `T_OGRE_WRATH`, and
`T_WORM_THAT_WALKS` assemble. Tests: 396 pass, 3 skipped.

## Card F2b-review outcome (2026-12-10)

Read-only source review of the 20 composite slots outside F1. The A1 route text
was treated as a hypothesis. Each formula below was read from the pinned 1.7.6
base (or the installed DLC tree) and re-evaluated against the four recorded
privileged contexts in `/tmp/opencode/ts5-a5d/combined-export/slots.json`
(`baseline` TL 2, `effective-1/3/5`, player level 25, stats 40, mindpower /
spellpower / steampower 50, max life 400, paradox 100, steam 0, no equipment,
no Extension). Each of the 17 source-read rows reproduces the recorded engine
values at all four points (before the Lua `%d` / `%0.2f` formatting noted per
row). The three extension rows use the exact `getExtensionModifier` expansion
with the approved symbolic `PM` / `Extension` labels, so **all 20 rows are
exact and none is sampled**. The four contexts are enough to fix the listed
context atoms; none of the exact rows bakes a context number into the page
text.

A1 line numbers were frequently the `newTalent {` start, not the getter or the
`info` display. Corrected citations are in the table. Notable route corrections:

- `T_SANCTUARY:0` displays `-damageChange` (`gloom.lua:206`), not the negative
  internal `max(-35, -sqrt(TL)*11)`, and `%d` truncates. The displayed value is
  `floor(min(35, sqrt(Talent Level) * 11))`.
- `T_EMERGENCY_STEAM_PURGE:2` omits the `getFactor` multiplier in the A1 text;
  the displayed duration is `floor(cts(2,4.5) * factor)`.
- `T_FEED_STRENGTHS:0` displays `1 - resistGain/100` (`dark-sustenance.lua:194`),
  not the raw `combatLimit(...)` result.
- `T_SELF_SACRIFICE:1` is `getDamage` at `self-hatred.lua:28-30` (A1 cited `:21`).
- `T_WEAPON_OF_LIGHT:1` is the same value as `:0`, but the damage line uses
  `%0.1f` while the shield line uses `%d`; the two slots are not byte-identical
  display strings.

### Per-slot routes

| Slot | Displayed formula / route | Carrier | Source | Inputs | Blocker |
| --- | --- | --- | --- | --- | --- |
| `T_DIRGE_OF_FAMINE:0` | `floor({{cts|2|6|0.75}} * sqrt(Character Level))` | template `cts` + literal `Character Level` | `game/modules/tome/data/talents/celestial/dirge.lua:63`, `:87-90` | player level fixed at 25 in every context; label follows the `T_ASSEMBLE:0` carrier precedent | none |
| `T_EMERGENCY_STEAM_PURGE:1` | `{{ctstmd|20|330}} * ({{cs|min(Steam, 50)|15|0|50|50|1}} / 50)` | templates `ctstmd` + `cs` | `game/addons/tome-orcs/tome-orcs/data/talents/steam/engineering.lua:30-31`, `:50-54`; steam helper `tome-orcs/superload/mod/class/interface/Combat.lua:100-106` | `derived.steam` recorded 0 in every context; `damDesc` is identity with empty `inc_damage` | none |
| `T_EMERGENCY_STEAM_PURGE:2` | `floor({{cts|2|4.5}} * {{cs|min(Steam, 50)|15|0|50|50|1}} / 50)` | templates `cts` + `cs` | `engineering.lua:30`, `:32`, `:54` | same Steam context value 0; factor at steam 0 is `15/50 = 0.3` | none |
| `T_FEED_STRENGTHS:0` | `1 - {{cl|sqrt(Talent Level) * 14 + Mindpower * 0.15|100|0|0|40|40}} / 100` | template `cl` + literal `Mindpower` | `game/modules/tome/data/talents/cursed/dark-sustenance.lua:188-189`, `:191-195` | `derived.mindpower` 50 in every context; displayed `%0.2f` | none |
| `T_REALITY_SMEARING:0` | `(100 - {{ctl|80|15|65}}) / 100` | template `ctl` + literal | `game/modules/tome/data/talents/chronomancy/flux.lua:55`, `:91-96` | no context input; `ctl` uses the engine default mastery 1.3 | none |
| `T_RUINED_EARTH:0` | `min(8, 2 + floor(Talent Level))` | A5a literal | `game/modules/tome/data/talents/cursed/cursed-aura.lua:309-312`, `:344-350` | none | none |
| `T_RUINED_EARTH:1` | `min(8, 3 + floor(Talent Level))` | A5a literal | `cursed-aura.lua:316-318`, `:344-350` | none | none |
| `T_RUINED_EARTH:2` | `floor(min(60, 22 + (sqrt(Talent Level) - 1) * 23))` | A5a literal | `cursed-aura.lua:319-321`, `:344-350` | none | none |
| `T_SANCTUARY:0` | `floor(min(35, sqrt(Talent Level) * 11))` | A5a literal | `game/modules/tome/data/talents/cursed/gloom.lua:199-201`, `:202-206` | none | none |
| `T_SEE_THE_THREADS:0` | `max(1, ceil(floor(floor({{cts|4|16}}) * PM) * Extension))` | template `cts` + literal `PM` / `Extension` | `game/modules/tome/data/talents/chronomancy/chronomancy.lua:172`, `:204-212`; helper `chronomancy/chronomancer.lua:188-202` | contexts record PM 0.5 (paradox 100) and Extension 1 (inactive); the approved symbols keep the live 0.5..1.5 PM and Extension power exact | none |
| `T_SELF_SACRIFICE:1` | `Max Life / ceil({{ctl|50|10|20}})` | template `ctl` + literal `Max Life` | `game/modules/tome/data/talents/cursed/self-hatred.lua:28-30`, `:56-61` | `player.max_life` 400 in every context; displayed `%0.2f` | none |
| `T_SHADOW_WARRIORS:0` | `floor((sqrt(Talent Level) - 0.5) * 23)` | A5a literal | `game/modules/tome/data/talents/cursed/shadows.lua:482-484`, `:520-526` | none | none |
| `T_SHADOW_WARRIORS:1` | `floor((sqrt(Talent Level) - 0.5) * 35)` | A5a literal | `shadows.lua:479-481`, `:520-526` | none | none |
| `T_SHADOW_WARRIORS:3` | `floor({{cl|sqrt(Talent Level)|100|7|1|15.65|2.23}})` (display `%d` truncates) | template `cl` + literal x | `shadows.lua:491-497`, `:520-526` | none; the raw `getTalentLevelRaw(t) > 0` guard is true in every discovery context | none |
| `T_STATIC_HISTORY:0` | `max(1, ceil(floor(floor(1 + {{cts|1|7}}) * PM) * Extension))` | template `cts` + literal `PM` / `Extension` | `game/modules/tome/data/talents/chronomancy/stasis.lua:129`, `:137-142`; helper `chronomancer.lua:188-202` | same approved PM/Extension symbols as `T_SEE_THE_THREADS:0`; contexts record the 0.5/1 corner | none |
| `T_TWIST_FATE:0` | `max(1, ceil(floor(floor({{cts|1|6}}) * PM) * Extension))` | template `cts` + literal `PM` / `Extension` | `game/modules/tome/data/talents/chronomancy/flux.lua:157`, `:190-215`; helper `chronomancer.lua:188-202` | same approved PM/Extension symbols; the `Current Anomaly` suffix is unrelated state text | none |
| `T_UNIFIED_BODY:0` | `ceil({{cts|1.5|7.5|0.75}} + {{ctstd|Cun|2|10}})` | templates `cts` + `ctstd` + literal `ceil` | `game/modules/tome/data/talents/techniques/unarmed-training.lua:83`, `:94-97` | `cun` 40 in every context; `ctstd` carries the stat | none |
| `T_UNIFIED_BODY:1` | `ceil({{cts|1.5|7.5|0.75}} + {{ctstd|Dex|5|25}})` | templates `cts` + `ctstd` + literal `ceil` | `unarmed-training.lua:84`, `:94-97` | `dex` 40 in every context; `ctstd` carries the stat | none |
| `T_WEAPON_OF_LIGHT:0` | `7 + Spellpower * 0.092 * {{cts|1|7}}` (display `%0.1f`) | template `cts` + literal `Spellpower` | `game/modules/tome/data/talents/celestial/combat.lua:72`, `:108-115` | `derived.spellpower` 50 in every context; `damDesc` is identity with empty `inc_damage` | none |
| `T_WEAPON_OF_LIGHT:1` | `floor(7 + Spellpower * 0.092 * {{cts|1|7}})` (display `%d` truncates) | template `cts` + literal `Spellpower` | `celestial/combat.lua:72-74`, `:108-115` | same Spellpower context; shield-flat display truncates | none |

### Atom accounting

- `Character Level` (`T_DIRGE_OF_FAMINE:0`): the plain label was approved on
  2026-12-10. Every context records player level 25; the page text keeps the
  label rather than 25. This reuses the `T_ASSEMBLE:0` carrier spelling, and F4
  can use the same approved label for `T_UNARMED_MASTERY:1`.
- `Spellpower` (`T_WEAPON_OF_LIGHT:0/1`): recorded `derived.spellpower` is 50 in
  all four contexts; the literal keeps the symbol and the engine-verified 0.092
  factor.
- `Mindpower` (`T_FEED_STRENGTHS:0`): recorded `derived.mindpower` is 50 in all
  contexts; the literal keeps the symbol.
- `Max Life` (`T_SELF_SACRIFICE:1`): recorded `player.max_life` is 400 in all
  contexts; the literal keeps the symbol.
- `Steam` (`T_EMERGENCY_STEAM_PURGE:1/2`): recorded `derived.steam` is 0 in all
  contexts. The formula uses `min(Steam, 50)` as the engine does, rather than
  baking 0.3, matching the already-emitted `:3` x atom.
- `PM` / `Extension` (`T_SEE_THE_THREADS:0`, `T_STATIC_HISTORY:0`,
  `T_TWIST_FATE:0`): the symbolic literal was approved on 2026-12-10
  (`expr.py:146-149` defines the helper atoms). The fragment keeps the symbols
  instead of baking the discovery corner (PM 0.5, Extension 1), so the exact
  `getExtensionModifier` expansion is preserved for the live 0.5..1.5 PM and
  any Extension power. The same expansion covers `T_TIME_STOP:0` and
  `T_ENTROPY:0` in their own cards.
- No equipment input appears in the 20 slots; there is no `equipment_state` row.

### Emission sub-batches (sum 20, serialized `wiki.py` writes)

1. **F2b-1, plain literals (6):** `T_RUINED_EARTH:0/1/2`,
   `T_SANCTUARY:0`, `T_SHADOW_WARRIORS:0/1`.
2. **F2b-2, `cl`/`ctl` carriers (4):** `T_FEED_STRENGTHS:0`,
   `T_REALITY_SMEARING:0`, `T_SELF_SACRIFICE:1`,
   `T_SHADOW_WARRIORS:3`.
3. **F2b-3, `cts`/`ctstmd` carriers (5):** `T_DIRGE_OF_FAMINE:0`,
   `T_EMERGENCY_STEAM_PURGE:1/2`, `T_WEAPON_OF_LIGHT:0/1`.
4. **F2b-4, nested `cts` + `ctstd` (2):** `T_UNIFIED_BODY:0/1`.
5. **F2b-5, extension symbolic fragments (3):**
   `T_SEE_THE_THREADS:0`, `T_STATIC_HISTORY:0`, `T_TWIST_FATE:0`, using
   `max(1, ceil(floor(floor({{cts|...}}) * PM) * Extension))` and the same
   expansion for the existing `T_TIME_STOP:0` / `T_ENTROPY:0` rows in their own
   cards.

Each sub-batch is a separate card/commit touching `backend/talent_scaling/wiki.py`
and its tests; no two run concurrently. Sub-batches 1-4 (17 slots) close their
10 pages because every non-target slot on those pages is already `ok` or
`literal` (`T_EMERGENCY_STEAM_PURGE:0`, `T_SANCTUARY:1`,
`T_SELF_SACRIFICE:0`, `T_SHADOW_WARRIORS:2/4`). Sub-batch 5 is an emission
sub-batch that completes the remaining three page slots.

### Counts and decision

- 20 slots: **20 exact, zero sampled** — 6 A5a literals, 11 existing-template
  carriers, and 3 approved symbolic `PM`/`Extension` fragments.
- Pages: all 13 affected pages assemble after sub-batches 1-5. Sub-batch 5 also
  supplies the representation for `T_TIME_STOP:0` and `T_ENTROPY:0`.
- Decisions recorded 2026-12-10: symbolic `PM`/`Extension` literal approved, and
  the plain `Character Level` label approved. No open decision blocks emission.

## Card F2b-1 outcome (2026-12-10)

Emitted the six source-reviewed plain composite literals through the A5a
channel (`SOURCE_REVIEWED_COMPOSITE_LITERALS` in `wiki.py`); no new template and
no `pagegen.py` / `export.py` change.

- `T_RUINED_EARTH:0` = `min(8, 2 + floor(Talent Level))`,
  `cursed-aura.lua:312`.
- `T_RUINED_EARTH:1` = `min(8, 3 + floor(Talent Level))`,
  `cursed-aura.lua:317`.
- `T_RUINED_EARTH:2` = `floor(min(60, 22 + (sqrt(Talent Level) - 1) * 23))`,
  `cursed-aura.lua:320`.
- `T_SANCTUARY:0` = `floor(min(35, sqrt(Talent Level) * 11))`, `gloom.lua:199`.
  The raw discovery reason is the pre-verification `no_transform_fit`; the map
  accepts both that spelling and the rendered `expression_unverified`.
- `T_SHADOW_WARRIORS:0` = `floor((sqrt(Talent Level) - 0.5) * 23)`,
  `shadows.lua:482`.
- `T_SHADOW_WARRIORS:1` = `floor((sqrt(Talent Level) - 0.5) * 35)`,
  `shadows.lua:479`.

Each row applies only while the slot's current reason matches its reviewed
guard, so `ok`, correlated, or re-bucketed slots fail closed. Combined
projection (from `combined-full` plus the `ts5-a7-rerun/overlay` source root):
`no_annotation 512 -> 506`, `literal 47 -> 53`; `ok` 3157, `needs_manual` 39,
and `unsupported` 14 unchanged. Placeholders `3257 -> 3263`.

75-page pagegen cohort: `42/75 -> 44/75`. Ruined Earth and Sanctuary now
assemble; Shadow Warriors still fails closed on `T_SHADOW_WARRIORS:3`
(`talent lists this slot but the description has no placeholder`), which is the
next F2b-2 carrier item.

Tests: 402 pass, 3 skipped; no engine run, no wiki edit, no generated artifact
in git. Follow-up: F2b-2.

## Card F2b-2 outcome (2026-12-10)

Emitted the four source-reviewed `cl`/`ctl` composite carriers through the
existing-template channel (`SOURCE_REVIEWED_COMPOSITE_CARRIERS` in `wiki.py`);
no new template and no `pagegen.py` / `export.py` change.

- `T_FEED_STRENGTHS:0` =
  `1 - {{cl|sqrt(Talent Level) * 14 + Mindpower * 0.15|100|0|0|40|40}} / 100`,
  `dark-sustenance.lua:188-189`, `:191-195`.
- `T_REALITY_SMEARING:0` = `(100 - {{ctl|80|15|65}}) / 100`,
  `flux.lua:55`, `:91-96`.
- `T_SELF_SACRIFICE:1` = `Max Life / ceil({{ctl|50|10|20}})`,
  `self-hatred.lua:28-30`, `:56-61`.
- `T_SHADOW_WARRIORS:3` =
  `floor({{cl|sqrt(Talent Level)|100|7|1|15.65|2.23}})`,
  `shadows.lua:491-497`, `:520-526`.

The three expression rows accept both the rendered `expression_unverified`
reason and the raw pre-verification `no_transform_fit`; Shadow Warriors `:3`
is gated by the engine's `getTalentLevelRaw(t) > 0` branch and keeps
`conditional_value`. Each row applies only while the slot's current reason
matches its reviewed guard, so `ok`, correlated, or re-bucketed slots fail
closed.

Combined projection (from `combined-full` plus the `ts5-a7-rerun/overlay`
source root): `no_annotation 506 -> 502`, `ok 3157 -> 3161`; `literal` 53,
`needs_manual` 39, and `unsupported` 14 unchanged. Placeholders
`3263 -> 3267`.

75-page pagegen cohort: `44/75 -> 48/75`. Feed Strengths, Reality Smearing,
Self Sacrifice, and Shadow Warriors now assemble.

Tests: 407 pass, 3 skipped; no engine run, no wiki edit, no generated artifact
in git. Follow-up: F2b-3.

## Card F2b-3 outcome (2026-12-12)

Emitted the five source-reviewed `cts`/`ctstmd` composite carriers through the
existing-template channel (`SOURCE_REVIEWED_CTS_CARRIERS` in `wiki.py`); no new
template and no `pagegen.py` / `export.py` / `xexpr.py` change. Where two
templates appear, the record lists both names in `template` and each template's
parameters in `args`.

- `T_DIRGE_OF_FAMINE:0` =
  `floor({{cts|2|6|0.75}} * sqrt(Character Level))`, `dirge.lua:63`, `:87-90`.
- `T_EMERGENCY_STEAM_PURGE:1` =
  `{{ctstmd|20|330}} * ({{cs|min(Steam, 50)|15|0|50|50|1}} / 50)`,
  `steam/engineering.lua:30-31`, `:50-54`.
- `T_EMERGENCY_STEAM_PURGE:2` =
  `floor({{cts|2|4.5}} * {{cs|min(Steam, 50)|15|0|50|50|1}} / 50)`,
  `engineering.lua:30`, `:32`, `:54`.
- `T_WEAPON_OF_LIGHT:0` = `7 + Spellpower * 0.092 * {{cts|1|7}}`,
  `celestial/combat.lua:72`, `:108-115`.
- `T_WEAPON_OF_LIGHT:1` =
  `floor(7 + Spellpower * 0.092 * {{cts|1|7}})`,
  `celestial/combat.lua:72-74`, `:108-115`.

All five slots are `expression_unverified` in the rendered combined export; the
map also accepts the raw pre-verification `no_transform_fit` spelling. Each row
applies only while the slot's current reason matches its reviewed guard, so
`ok`, correlated, or re-bucketed slots fail closed.

Combined projection (from `combined-full` plus the `ts5-post-f2b2/overlay`
source root): `no_annotation 502 -> 497`, `ok 3161 -> 3166`; `literal` 53,
`needs_manual` 39, and `unsupported` 14 unchanged.

75-page pagegen cohort: `48/75 -> 51/75`. Dirge of Famine, Emergency Steam
Purge, and Weapon of Light now assemble.

Tests: 412 pass, 3 skipped; no engine run, no wiki edit, no generated artifact
in git. Follow-up: F2b-4.

## Card F2b-4 outcome (2026-12-12)

Emitted the two source-reviewed nested `cts` + `ctstd` carriers through the
existing-template channel (`SOURCE_REVIEWED_NESTED_CARRIERS` in `wiki.py`); no
new template and no `pagegen.py` / `export.py` / `xexpr.py` change. Each row
lists both template names in `template` and each template's parameters in
`args`.

- `T_UNIFIED_BODY:0` =
  `ceil({{cts|1.5|7.5|0.75}} + {{ctstd|Cun|2|10}})`,
  `techniques/unarmed-training.lua:83`, `:94-97`.
- `T_UNIFIED_BODY:1` =
  `ceil({{cts|1.5|7.5|0.75}} + {{ctstd|Dex|5|25}})`,
  `unarmed-training.lua:84`, `:94-97`.

Both slots are `expression_unverified` in the rendered combined export; the map
also accepts the raw pre-verification `no_transform_fit` spelling. Each row
applies only while the slot's current reason matches its reviewed guard, so
`ok`, correlated, or re-bucketed slots fail closed.

Combined projection (from `combined-full` plus the `ts5-post-f2b2/overlay`
source root): `no_annotation 497 -> 495`, `ok 3166 -> 3168`; `literal` 53,
`needs_manual` 39, and `unsupported` 14 unchanged.

75-page pagegen cohort: `51/75 -> 52/75`. Unified Body now assembles.

Tests: 417 pass, 3 skipped; no engine run, no wiki edit, no generated artifact
in git. Follow-up: F2b-5.

## Card F2b-5 outcome (2026-12-12)

Emitted the three source-reviewed symbolic `PM` / `Extension` carriers through
the existing `cts` template channel (`SOURCE_REVIEWED_PM_EXTENSION_CARRIERS` in
`wiki.py`); no new template, no literal channel, and no `pagegen.py` /
`export.py` / `xexpr.py` change. The helper symbols stay in the fragment:
`getExtensionModifier` floors the value times the paradox modifier, rounds that
up times the Extension power, then clamps at one (`chronomancer.lua:188-202`).

- `T_SEE_THE_THREADS:0` =
  `max(1, ceil(floor(floor({{cts|4|16}}) * PM) * Extension))`,
  `chronomancy/chronomancy.lua:172`, `:204-212`; helper
  `chronomancer.lua:188-202`.
- `T_STATIC_HISTORY:0` =
  `max(1, ceil(floor(floor(1 + {{cts|1|7}}) * PM) * Extension))`,
  `chronomancy/stasis.lua:129`, `:137-142`; helper `chronomancer.lua:188-202`.
- `T_TWIST_FATE:0` =
  `max(1, ceil(floor(floor({{cts|1|6}}) * PM) * Extension))`,
  `chronomancy/flux.lua:157`, `:190-215`; helper `chronomancer.lua:188-202`.

All three slots are `expression_unverified` in the rendered combined export; the
map also accepts the raw pre-verification `no_transform_fit` spelling. Each row
applies only while the slot's current reason matches its reviewed guard, so
`ok`, correlated, or re-bucketed slots fail closed.

Combined projection (from `combined-full` plus the `ts5-post-f2b2/overlay`
source root): `no_annotation 495 -> 492`, `ok 3168 -> 3171`; `literal` 53,
`needs_manual` 39, and `unsupported` 14 unchanged.

75-page pagegen cohort: `52/75 -> 55/75`. See the Threads, Static History, and
Twist Fate now assemble.

Tests: 422 pass, 3 skipped; no engine run, no wiki edit, no generated artifact
in git. Follow-up: F2c-review.

## Card F2c-review outcome (2026-12-13)

Read-only source review of the seven accessor slots outside F1. The A1 route
text was treated as a hypothesis. Each displayed value was read from the pinned
1.7.6 tree and checked against the four recorded contexts in
`backend/talent_scaling/.artifacts/ts5-post-f2b2/combined-export/slots.json`
(`baseline` TL 2, `effective-1/3/5`, player level 25, stats 40, the recorded
power context, no equipment, no prodigy state). The four template rows and the
two literal rows reproduce the recorded pre-format values. Lua `%d` truncates
toward zero; every value here is non-negative, so the displayed integer is
`floor`. The shared helper is
`max(combatTalentMindDamage, combatTalentPhysicalDamage)`
(`game/modules/tome/data/talents/gifts/antimagic.lua:20-21`); both damage
helpers use `rescaleDamage((base + power) * ((sqrt(Talent Level) - 1) * 0.8 +
1) * mod)` (`game/modules/tome/class/interface/Combat.lua:2152-2158`,
`:1771-1777`) and `rescaleDamage(dam) = dam ^ 1.04` (`:1467-1471`).

### Per-slot routes

| Slot | Displayed formula | Carrier | Source | State/equipment | Decision |
| --- | --- | --- | --- | --- | --- |
| `T_ANTIMAGIC_SHIELD:0` | base: `floor(max({{ctmd\|20\|85}}, {{ctpd\|20\|85}}))`; if Tricky Defenses is known: `base * (1 + combatStatScale(Cun, 0.1, 0.5))` | sampled: `T_TRICKY_DEFENSES` known; no carrier emitted | `game/modules/tome/data/talents/gifts/antimagic.lua:133-138`, `:172-176`; `game/modules/tome/data/talents/uber/cun.lua:77` | yes: the known prodigy changes the multiplier | sampled |
| `T_FEED:0` | `sqrt(Talent Level) * 2 + Mindpower * 0.02` (display `%0.1f`) | A5a literal + existing `Mindpower` atom | `game/modules/tome/data/talents/cursed/dark-sustenance.lua:32-33`, `:114-118` | no hidden state; `combatMindpower()` is the named atom | exact |
| `T_MANA_CLASH:0` | `floor(max({{ctmd\|10\|460}}, {{ctpd\|10\|460}}))` | existing `ctmd` + `ctpd` | `game/modules/tome/data/talents/gifts/antimagic.lua:20-21`, `:194`, `:219-230` | `mindCrit` is action-only (`:207`); `info` uses raw `getDamage` | exact |
| `T_MANA_CLASH:1` | `floor(max({{ctmd\|10\|460}}, {{ctpd\|10\|460}}) / 2)` | existing `ctmd` + `ctpd` | `game/modules/tome/data/talents/gifts/antimagic.lua:20-21`, `:194`, `:222`, `:226-230` | no crit in the display; division precedes `%d` | exact |
| `T_MANA_CLASH:2` | `floor(max({{ctmd\|10\|460}}, {{ctpd\|10\|460}}) / 4)` | existing `ctmd` + `ctpd` | `game/modules/tome/data/talents/gifts/antimagic.lua:20-21`, `:194`, `:223-224`, `:226-230` | `negative` equals `positive`; only `positive` is passed to `tformat` | exact |
| `T_RESOLVE:0` | `floor(5 + max({{ctmd\|15\|30}}, {{ctpd\|15\|30}}))` | existing `ctmd` + `ctpd` | `game/modules/tome/data/talents/gifts/antimagic.lua:31`, `:49-57` | `mindCrit` is applied only when the effect is set (`:41`), not in `info` (`:50`) | exact |
| `T_UNARMED_MASTERY:1` | `0.5 * Character Level` (display `%0.1f`) | A5a literal using the approved `Character Level` label | `game/modules/tome/data/talents/techniques/unarmed-training.lua:73` | character level only; `%0.1f` | exact |

### Specific checks

- **Antimagic Shield.** `getMax` calls
  `combatTalentPhysicalMindDamage(self, t, 20, 85)` and multiplies by
  `1 + callTalent(T_TRICKY_DEFENSES, "shieldmult")` only when the prodigy is
  known (`game/modules/tome/data/talents/gifts/antimagic.lua:133-138`).
  `shieldmult` is `combatStatScale("cun", 0.1, 0.5)`
  (`game/modules/tome/data/talents/uber/cun.lua:77`). The recorded contexts
  have no Tricky Defenses and match the base branch exactly. A single emitted
  formula cannot cover both branches: the base formula is exact only without
  the prodigy, and there is no approved conditional atom or note contract for
  the other branch. Decision: **sampled**, dependency `T_TRICKY_DEFENSES known`.
  The base branch may become variable text only after a note/conditional
  representation is approved.
- **Mana Clash.** `info` computes `mana = base`, `vim = base / 2`,
  `positive = base / 4`, `negative = base / 4`, then passes
  `tformat(mana, vim, positive, is_adept)`
  (`game/modules/tome/data/talents/gifts/antimagic.lua:219-230`).
  Slot 0 is mana, slot 1 is vim, and slot 2 is the shared positive/negative
  value; `negative` is computed but not separately displayed. The `%d`
  formatting makes the displayed values `floor(base)`, `floor(base / 2)`, and
  `floor(base / 4)`, not `floor(base) / 2`. The action applies `mindCrit` at
  `:207`, but `info` calls the raw `getDamage` at `:220`, so the display carries
  no crit factor.
- **Resolve.** `getResist` is `5 + combatTalentPhysicalMindDamage(self, t, 15,
  30)` (`game/modules/tome/data/talents/gifts/antimagic.lua:31`). `info` calls
  it directly (`:50`) and formats with `%d` (`:53`, `:57`), so the displayed
  resistance is pre-crit. The
  "bonus resistance can be a mental crit" sentence is static prose: the actual
  effect applies `mindCrit(t.getResist(self, t))` at `:41`, after the display
  value is chosen. No crit multiplier belongs in the slot formula.
- **Feed.** `getHateGain` is `sqrt(getTalentLevel(t)) * 2 +
  combatMindpower() * 0.02`
  (`game/modules/tome/data/talents/cursed/dark-sustenance.lua:32-33`),
  formatted
  `%0.1f` at `:116-118`. `Mindpower` is the existing atom used by
  `T_FEED_STRENGTHS:0`; no equipment-specific branch is present.
- **Unarmed Mastery.** The second `tformat` argument is `self.level * 0.5`
  (`game/modules/tome/data/talents/techniques/unarmed-training.lua:73`),
  formatted `%0.1f`. The user approved
  the plain `Character Level` label on 2026-12-10, so the literal is
  `0.5 * Character Level`.

### Reconciliation and emission split

Seven slots: **6 exact** (4 existing-template rows + 2 A5a literals) and
**1 sampled** (Antimagic Shield, dependency `T_TRICKY_DEFENSES known`). The
split sums to 7:

1. **F2c-1, `max(ctmd, ctpd)` accessor carriers (4):** `T_MANA_CLASH:0/1/2`
   and `T_RESOLVE:0`. Add a source-reviewed carrier map keyed by exact slot id,
   preserving both template calls in the fragment (`ctmd` and `ctpd`, each with
   its own `base`/`max` arguments) and the outer `floor`.
2. **F2c-2, accessor literals (2):** `T_FEED:0` and
   `T_UNARMED_MASTERY:1`, through the A5a plain-literal channel with the
   `Mindpower` and `Character Level` labels. No new template.
3. **F2c-3, conditional Antimagic Shield (1):** `T_ANTIMAGIC_SHIELD:0` remains
   sampled with the precise prodigy dependency; no emission. If the user
   approves a variable-text note, this row can fold into F2c-1 with the base
   formula plus the multiplier note.

Projected from the current combined export, emitting F2c-1 and F2c-2 moves four
slots `no_annotation -> ok` and two slots `no_annotation -> literal`:
`no_annotation 492 -> 486`, `ok 3171 -> 3175`, `literal 53 -> 55`; the
`needs_manual 39` and `unsupported 14` buckets are unchanged. The four affected
pages (Mana Clash, Resolve, Feed, Unarmed Mastery) have no other unresolved
slots. Antimagic Shield remains blocked by its single sampled slot.
