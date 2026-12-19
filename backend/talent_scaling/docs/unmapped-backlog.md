# Unmapped failing-talent backlog
Status: deferred; tracked after phase 10 (closed 2026-12-18 at `9566a3c`).
No annotation phase is active for these entries. The local wiki cache
(1,602 page directories, 1,516 with `metadata.json:talent_id`) has no matching
page for any of these `51` talents; `49` have no title-like page at all and
`2` collide with unrelated pages (`Flamethrower` is `T_HW_FLAMETHROWER`, not
`T_TURRET_FLAMETHROWER`; `Self-destruction` is `T_SELF_DESTRUCTION`, not
`T_MECHARACHNID_DESTRUCTION`). Do not infer a page mapping from a title.
This backlog is separate from the mapped-page output repair and parity
evaluation. Revisit only after a page-mapping / page-creation decision.
## Summary
- Talents: **51**
- Blocking slots: **72**
- Combined baseline at phase-10 close: `3,763` slots = `3,274 ok / 53 no_annotation / 19 needs_manual / 0 unsupported / 335 literal / 82 variable`; all `1,303` mapped pages assemble under pagegen (`1,437/1,488` including `134` unmapped assembling talents).
| Group | Talents | Blocking slots |
| --- | ---: | ---: |
| Orcs DLC | 17 | 22 |
| Anomaly (base) | 15 | 21 |
| Other base | 14 | 19 |
| Ashes DLC | 4 | 7 |
| Cults DLC | 1 | 3 |

Blocking-slot reasons:

| Status / reason | Slots |
| --- | ---: |
| `no_annotation/assumed_static` | 30 |
| `needs_manual/no_source_candidate` | 19 |
| `no_annotation/expression_unverified` | 14 |
| `no_annotation/conditional_value` | 6 |
| `no_annotation/transform_unsupported` | 3 |

## Talents

| Talent id | Name | Group | Blocking slots |
| --- | --- | --- | ---: |
| `T_ANOMALY_BLINK` | Anomaly Blink | Anomaly (base) | 2 |
| `T_ANOMALY_CALCIFY` | Anomaly Calcify | Anomaly (base) | 2 |
| `T_ANOMALY_DEUS_EX` | Anomaly Deus Ex | Anomaly (base) | 1 |
| `T_ANOMALY_DIG` | Anomaly Dig | Anomaly (base) | 1 |
| `T_ANOMALY_ENTROPY` | Anomaly Entropy | Anomaly (base) | 2 |
| `T_ANOMALY_GRAVITY_WELL` | Anomaly Gravity Well | Anomaly (base) | 1 |
| `T_ANOMALY_HASTE` | Anomaly Haste | Anomaly (base) | 2 |
| `T_ANOMALY_INVIGORATE` | Anomaly Invigorate | Anomaly (base) | 1 |
| `T_ANOMALY_MASS_DIG` | Anomaly Mass Dig | Anomaly (base) | 1 |
| `T_ANOMALY_PROBABILITY_TRAVEL` | Anomaly Probability Travel | Anomaly (base) | 2 |
| `T_ANOMALY_QUAKE` | Anomaly Quake | Anomaly (base) | 1 |
| `T_ANOMALY_SLOW` | Anomaly Slow | Anomaly (base) | 2 |
| `T_ANOMALY_STOP` | Anomaly Stop | Anomaly (base) | 1 |
| `T_ANOMALY_TEMPORAL_BUBBLE` | Anomaly Temporal Bubble | Anomaly (base) | 1 |
| `T_ANOMALY_TEMPORAL_SHIELD` | Anomaly Temporal Shield | Anomaly (base) | 1 |
| `T_BEAM_TRAP` | Beam Trap | Other base | 1 |
| `T_BLOOD_CLOT` | Blood Clot | Other base | 1 |
| `T_CHRONO_TIME_SHIELD` | Time Shield | Other base | 1 |
| `T_DAGGER_BLOCK` | Dagger Block | Other base | 1 |
| `T_DEMON_SEED_BLAZING_PHASE` | Blazing Phase | Ashes DLC | 1 |
| `T_DEMON_SEED_BLIGHTED_PATH` | Blighted Path | Ashes DLC | 3 |
| `T_DEMON_SEED_DOOMFIRE` | Doomfire | Ashes DLC | 1 |
| `T_DEMON_SEED_FROSTFIRE_NOVA` | Frostfire Nova | Ashes DLC | 2 |
| `T_FOLD_FATE` | Fold Fate | Other base | 2 |
| `T_FOLD_GRAVITY` | Fold Gravity | Other base | 2 |
| `T_FOLD_WARP` | Fold Warp | Other base | 2 |
| `T_GALVANIC_ARCING` | Galvanic Arcing | Orcs DLC | 1 |
| `T_GALVANIC_ROD` | Galvanic Rod | Orcs DLC | 1 |
| `T_INDISCERNIBLE_ANATOMYBLABLA` | Indiscernible Anatomyblabla | Other base | 1 |
| `T_MECHARACHNID_DESTRUCTION` | Self-destruction | Orcs DLC | 2 |
| `T_MEDICAL_URGENCY_VEST` | Medical Urgency Vest | Orcs DLC | 2 |
| `T_MICRO_SPIDERBOT` | Micro Spiderbot | Orcs DLC | 2 |
| `T_MINDROT` | Mindrot | Other base | 1 |
| `T_MUTATED_HERERAGEGAND` | Mutated Hereragegand | Cults DLC | 3 |
| `T_PITFALL_TRAP` | Pitfall Trap | Other base | 1 |
| `T_RAMMING_BOT` | Ramming Bot | Orcs DLC | 1 |
| `T_SHADOWGUARD` | Shadowguard | Other base | 2 |
| `T_SHADOWS_EMPATHY` | Shadows Empathy | Other base | 1 |
| `T_SHADOW_GRASP` | Shadow Grasp | Other base | 1 |
| `T_TINKER_ARCANE_DYNAMO` | Arcane Dynamo | Orcs DLC | 3 |
| `T_TINKER_EXPLOSIVE_SHELL` | Explosive Shell | Orcs DLC | 1 |
| `T_TINKER_FATAL_ATTRACTOR` | Fatal Attractor | Orcs DLC | 1 |
| `T_TINKER_HAND_CANNON` | Hand Cannon | Orcs DLC | 1 |
| `T_TINKER_IRON_GRIP` | Iron Grip | Orcs DLC | 1 |
| `T_TINKER_SPRING_GRAPPLE` | Spring Grapple | Orcs DLC | 1 |
| `T_TINKER_THUNDER_GRENADE` | Thunder Grenade | Orcs DLC | 1 |
| `T_TINKER_VIRAL_NEEDLEGUN` | Viral Needlegun | Orcs DLC | 1 |
| `T_TOUCH_OF_DEATH` | Touch of Death | Other base | 2 |
| `T_TURRET_DUAL_STEAMGUN` | Dual Steamgun | Orcs DLC | 1 |
| `T_TURRET_FLAMETHROWER` | Flamethrower | Orcs DLC | 1 |
| `T_TURRET_FLAME_VORTEX` | Flame Vortex | Orcs DLC | 1 |
