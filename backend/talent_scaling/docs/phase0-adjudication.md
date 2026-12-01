# Phase 0 adjudication: expected slots and formulas

Status: written before the first extractor run
Last updated: 2026-12-01

This is the hand-written expectation set for the ten Phase 0 prototype talents.
It is the baseline for *attribution precision*, not just slot recall. The
machine-readable copy lives in
`backend/fixtures/scaling/phase0/adjudication.json` and is what the run compares
against.

Baseline context: effective talent level 3, raw talent level 3, target mastery
1.3, all six stats 40, spell/mind/physical power 100, psi 40/100, no damage
increase. Tokens below are the baseline `tformat` output after `%d` truncation
or `%0.Nf` rounding. The extractor renders nine one-factor-at-a-time contexts;
correlation must hold across all nine.

## T_THICK_SKIN

| slot | formula | call | transform | token |
| --- | --- | --- | --- | --- |
| 1 | `getRes -> combatTalentScale(t, 3.16, 12.2, 0.75)` | `combatTalentScale` #1 | identity | `8.1` |

Expected: 1 slot, 1 correlated.

## T_ARMOUR_TRAINING

Heavy-mail harness is active (`ArmorEffect = 1.5`).

| slot | formula | call | transform | token |
| --- | --- | --- | --- | --- |
| 1 | `getArmor -> combatTalentScale(t, 1, 7, 0.75) * 1.5` | `combatTalentScale` #2 | unsupported `*1.5` | `6` |
| 2 | `getArmorHardiness -> combatLimit(tl*5*1.5, 100, 5, 3.75, 50, 37.5)` | `combatLimit` #1 | identity | `35` |
| 3 | `getCriticalChanceReduction -> combatTalentScale(t, 1, 9) * 1.5` | `combatTalentScale` #3 | unsupported `*1.5` | `8` |
| 4 | `classrestriction` | — | static text | `` |

Expected: 4 slots, 1 correlated, 2 sampled (`transform_unsupported`), 1 static
text.

## T_THUNDERCLAP

| slot | formula | call | transform | token |
| --- | --- | --- | --- | --- |
| 1 | `getTalentRadius -> floor(combatTalentScale(t, 3, 8))` | `combatTalentScale` #1 | floor | `5` |
| 2 | `damDesc(PHYSICAL, combatTalentSpellDamage(t, 10, 250) / 2)` | `combatTalentSpellDamage` #2 | unsupported `/2` | `123.17` |
| 3 | `damDesc(LIGHTNING, combatTalentSpellDamage(t, 10, 250) / 2)` | `combatTalentSpellDamage` #3 | unsupported `/2` | `123.17` |
| 4 | `getDuration -> floor(combatScale(spellpower*0.03*tl, 2, 0, 7, 8))` | `combatScale` #4 | floor | `7` |

Expected: 4 slots, 2 correlated, 2 sampled (`transform_unsupported`).

## T_DUAL_STRIKE

| slot | formula | call | transform | token |
| --- | --- | --- | --- | --- |
| 1 | `100 * combatTalentWeaponDamage(t, 0.7, 1.5)` | weapon damage #1 or #3 | `*100` but duplicated | `131` |
| 2 | `getStunDuration -> floor(combatTalentScale(t, 3, 7))` | `combatTalentScale` #2 | floor | `5` |
| 3 | `100 * combatTalentWeaponDamage(t, 0.7, 1.5)` | weapon damage #1 or #3 | `*100` but duplicated | `131` |

Expected: 3 slots, 1 correlated, 2 sampled (`ambiguous_call`: two calls match
the same value/transform).

## T_FLURRY

| slot | formula | call | transform | token |
| --- | --- | --- | --- | --- |
| 1 | `100 * combatTalentWeaponDamage(t, 0.4, 1.0)` | `combatTalentWeaponDamage` #1 | `*100` | `86` |

Expected: 1 slot, 1 correlated.

## T_FLAME

| slot | formula | call | transform | token |
| --- | --- | --- | --- | --- |
| 1 | `damDesc(FIRE, combatTalentSpellDamage(t, 25, 290))` | `combatTalentSpellDamage` #1 | identity (damage increase 0) | `287.45` |

Expected: 1 slot, 1 correlated.

## T_KINETIC_LEECH

`factor(psi) = max(0.5, 1.5 - psi/max_psi)`; baseline psi 40 gives 1.1, psi 0
gives 1.5.

| slot | formula | call | transform | token |
| --- | --- | --- | --- | --- |
| 1 | `getTalentRadius -> floor(combatTalentScale(t, 1, 4))` | `combatTalentScale` #1 | floor | `2` |
| 2 | `getSlow(t, psi) * 100` | `combatTalentLimit` #2 | `*100` | `17` |
| 3 | `getSlow(t, 0) * 100` | `combatTalentLimit` #3 | `*100` | `18` |
| 4 | `getDam(t, psi)` = `combatTalentMindDamage(t, 5, 45) * factor(psi)` | `combatTalentMindDamage` #4 | context-dependent factor | `45.5` |
| 5 | `getDam(t, 0)` | `combatTalentMindDamage` #5 | context-dependent factor | `62.1` |
| 6 | `getLeech(t, psi)` = `combatTalentScale(t, 10, 20) * factor(psi)` | `combatTalentScale` #6 | context-dependent factor | `17` |
| 7 | `getLeech(t, 0)` | `combatTalentScale` #7 | context-dependent factor | `23` |

Expected: 7 slots, 3 correlated, 4 sampled (`no_transform_fit`: the psi factor
is inside the argument but outside the recorded call).

## T_THERMAL_LEECH

| slot | formula | call | transform | token |
| --- | --- | --- | --- | --- |
| 1 | `getTalentRadius -> floor(combatTalentScale(t, 1, 4))` | `combatTalentScale` #1 | floor | `2` |
| 2 | `getDur(t, psi) -> ceil(combatTalentScale(tl*factor(psi), 1.3, 3.2))` | `combatTalentScale` #2 | ceil | `3` |
| 3 | `getDur(t, 0)` | `combatTalentScale` #3 | ceil | `4` |
| 4 | `damDesc(COLD, getDam(t, psi))` | `combatTalentMindDamage` #4 | context-dependent factor | `137.3` |
| 5 | `damDesc(COLD, getDam(t, 0))` | `combatTalentMindDamage` #5 | context-dependent factor | `187.2` |
| 6 | `getLeech(t, psi)` | `combatTalentScale` #6 | context-dependent factor | `17` |
| 7 | `getLeech(t, 0)` | `combatTalentScale` #7 | context-dependent factor | `23` |

Expected: 7 slots, 3 correlated, 4 sampled (`no_transform_fit`).

## T_THROW_BOMB

The harness has no alchemist gem, so `hasAlchemistWeapon()` returns nil and the
info path uses `dam = 1, damtype = DamageType.FIRE`.

| slot | formula | call | transform | token |
| --- | --- | --- | --- | --- |
| 1 | `damDesc(FIRE, 1)` | none (harness branch) | assumed static | `1.0` |
| 2 | `DamageType:get(FIRE).name` | — | static text | `fire` |

Expected: 2 slots, 0 correlated, 1 sampled (`assumed_static`), 1 static text.

## T_EARTHEN_MISSILES

| slot | formula | call | transform | token |
| --- | --- | --- | --- | --- |
| 1 | `count = 2; if getTalentLevel(t) >= 5 then count = count + 1 end` | none (conditional on an observation) | conditional | `2` |
| 2 | `damDesc(PHYSICAL, combatTalentSpellDamage(t, 20, 200) / 2)` | `combatTalentSpellDamage` #1 | unsupported `/2` | `97.66` |
| 3 | `damDesc(PHYSICAL, combatTalentSpellDamage(t, 20, 200) / 12)` | `combatTalentSpellDamage` #1 | unsupported `/12` | `16.28` |

Expected: 3 slots, 0 correlated, 3 sampled (`no_transform_fit` for the
level-gated count, `transform_unsupported` for both damage divisors).

## T_ATTACK

Excluded before rendering with `status = excluded`, `reason_code =
hidden_always`. It must still appear in `coverage.jsonl`.

## Adjudicated totals

- Expected slots: 33.
- Expected correlated: 13.
- Expected sampled numeric: 18.
- Expected static text: 2.
- Expected attribution precision: 100% (all 13 correlated attributions must
  match the call and transform above).
- Expected T_ATTACK row: 1 excluded.
- Expected coverage reconciliation: 11 candidates = 10 rendered/partial + 1
  excluded.
