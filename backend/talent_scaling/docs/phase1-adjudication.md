# Phase 1 hand adjudication

Status: hand-adjudicated expectations, not measured results.

Scope: the 12 talents listed below from the pinned ToME 1.7.6 source tree.
Source paths are relative to the ToME 1.7.6 worktree. Every expression below is
taken from the cited `info` function and its cited helpers; primitives are cited
where their behavior affects the transform chain.

## Status policy

- `correlated`: the displayed value is fixed by the cited source expression and
  the render context's talent/stat fields, so safe call recording should be able
  to attribute the rendered token to that expression.
- `sampled`: the displayed value additionally depends on mutable runtime state
  (equipment/ammo, current Psi, current Paradox, or a selected effect) that is
  not guaranteed by the talent definition; the expectation is for the declared
  sample state and must be re-sampled when that state changes.
- `unresolved`: the token is a localized name/enum or has no usable numeric
  expression in the render context.

Formatting is `string.format` reached through `string.tformat`
(`game/engines/default/engine/I18N.lua:72`, `game/engines/default/engine/I18N.lua:84`);
`%d` therefore truncates a numeric argument to an integer. Surplus `tformat`
arguments are evaluated by Lua but are not consumed when the format string has
fewer conversions.

## Primitive citations

- `combatTalentScale`: `game/modules/tome/class/interface/Combat.lua:1544`
- `combatTalentLimit`: `game/modules/tome/class/interface/Combat.lua:1606`
- `combatTalentWeaponDamage`: `game/modules/tome/class/interface/Combat.lua:1835`
- `combatTalentSpellDamage`: `game/modules/tome/class/interface/Combat.lua:1822`
- `combatTalentMindDamage`: `game/modules/tome/class/interface/Combat.lua:2152`
- `combatTalentStatDamage`: `game/modules/tome/class/interface/Combat.lua:2164`
- `combatTalentIntervalDamage`: `game/modules/tome/class/interface/Combat.lua:2177`
- `damDesc`: `game/modules/tome/data/talents.lua:100`
- `getParadoxSpellpower`: `game/modules/tome/data/talents/chronomancy/chronomancer.lua:173`
- `getTalentRadius`: `game/engines/default/engine/interface/ActorTalents.lua:1056`
- `combatFatigue`: `game/modules/tome/class/interface/Combat.lua:1872`
- `getTalentCooldown`: `game/modules/tome/class/Actor.lua:6865`
- Psi resource accessors: `game/modules/tome/data/resources.lua:236`

## Totals

- Talents: 12
- Display slots: 35
- `correlated`: 28
- `sampled`: 5
- `unresolved`: 2

## T_DUAL_STRIKE

Category: `technique/dualweapon-attack`.
Source: `game/modules/tome/data/talents/techniques/dualweapon.lua:216`; info at
`game/modules/tome/data/talents/techniques/dualweapon.lua:257`.

| Ordinal | Expected token | Expected expression | Transform chain | Status | Citation / note |
|---:|---|---|---|---|---|
| 1 | `%d%%` | `100 * self:combatTalentWeaponDamage(t, 0.7, 1.5)` | `*100`; `%d` truncation | `correlated` | Formats at `game/modules/tome/data/talents/techniques/dualweapon.lua:258`; call at `game/modules/tome/data/talents/techniques/dualweapon.lua:260`; weapon primitive at `game/modules/tome/class/interface/Combat.lua:1835`. |
| 2 | `%d` | `math.floor(self:combatTalentScale(t, 3, 7))` | `floor`; `%d` truncation | `correlated` | Helper at `game/modules/tome/data/talents/techniques/dualweapon.lua:227`; format arg at `game/modules/tome/data/talents/techniques/dualweapon.lua:260`; scale at `game/modules/tome/class/interface/Combat.lua:1544`. |
| 3 | `%d%%` | `100 * self:combatTalentWeaponDamage(t, 0.7, 1.5)` | `*100`; `%d` truncation | `correlated` | Mainhand token at `game/modules/tome/data/talents/techniques/dualweapon.lua:258`; call at `game/modules/tome/data/talents/techniques/dualweapon.lua:260`. The expression is identical to slot 1. |

## T_THROW_BOMB

Category: `spell/explosives`.
Source: `game/modules/tome/data/talents/spells/explosives.lua:21`; info at
`game/modules/tome/data/talents/spells/explosives.lua:139`.

| Ordinal | Expected token | Expected expression | Transform chain | Status | Citation / note |
|---:|---|---|---|---|---|
| 1 | `%0.1f` | `self:combatTalentSpellDamage(t, 15, 150, ((ammo.alchemist_power or 0) + self:combatSpellpower()) / 2)` | `* (1 + (ammo.alchemist_bomb.power or 0)/100)`; `damDesc(damtype)`; `%0.1f` rounding | `sampled` | `computeDamage` at `game/modules/tome/data/talents/spells/explosives.lua:44`; spell-damage call at `game/modules/tome/data/talents/spells/explosives.lua:54`; equipment multiplier at `game/modules/tome/data/talents/spells/explosives.lua:53` and `game/modules/tome/data/talents/spells/explosives.lua:55`; `damDesc` at `game/modules/tome/data/talents/spells/explosives.lua:143`. Sample state: no alchemist ammo uses fallback `dam=1, damtype=FIRE` at `game/modules/tome/data/talents/spells/explosives.lua:141`; with ammo the item fields above are required. |
| 2 | `%s` | `DamageType:get(damtype).name` | localized string | `unresolved` | Formats at `game/modules/tome/data/talents/spells/explosives.lua:145`; name lookup at `game/modules/tome/data/talents/spells/explosives.lua:147`. `damtype` is chosen by active acid/lightning/frost/fire infusions at `game/modules/tome/data/talents/spells/explosives.lua:48` through `game/modules/tome/data/talents/spells/explosives.lua:51`, otherwise `PHYSICAL` at `game/modules/tome/data/talents/spells/explosives.lua:46`; no usable numeric expression for the localized enum. |

## T_HEAVE

Category: `technique/field-control`.
Source: `game/modules/tome/data/talents/techniques/field-control.lua:77`; info at
`game/modules/tome/data/talents/techniques/field-control.lua:110`.

| Ordinal | Expected token | Expected expression | Transform chain | Status | Citation / note |
|---:|---|---|---|---|---|
| 1 | `%d` | `math.floor(self:combatTalentScale(t, 3, 7))` | `floor`; `%d` truncation | `correlated` | Direct helper `getDist` at `game/modules/tome/data/talents/techniques/field-control.lua:88`; format call at `game/modules/tome/data/talents/techniques/field-control.lua:114`; scale at `game/modules/tome/class/interface/Combat.lua:1544`. |

## T_DISENGAGE

Category: `technique/mobility`.
Source: `game/modules/tome/data/talents/techniques/mobility.lua:41`; info at
`game/modules/tome/data/talents/techniques/mobility.lua:197`.

| Ordinal | Expected token | Expected expression | Transform chain | Status | Citation / note |
|---:|---|---|---|---|---|
| 1 | `%d` | `self:combatTalentLimit(t, 10, 3.5, 7.5) / (1 + self:combatFatigue()/100)` | `/ (1 + combatFatigue()/100)`; `floor`; `%d` truncation | `correlated` | `getDist` at `game/modules/tome/data/talents/techniques/mobility.lua:62`; limit primitive at `game/modules/tome/class/interface/Combat.lua:1606`; fatigue accessor at `game/modules/tome/class/interface/Combat.lua:1872`; format call at `game/modules/tome/data/talents/techniques/mobility.lua:202`. Requires `combatFatigue` in the render context. |
| 2 | `%d%%` | `self:combatTalentScale(t, 100, 200, "log") / (1 + 2*self:combatFatigue()/100)` | `/ (1 + 2*combatFatigue()/100)`; `%d` truncation | `correlated` | `getSpeed` at `game/modules/tome/data/talents/techniques/mobility.lua:50`; log-power scale at `game/modules/tome/class/interface/Combat.lua:1550`; fatigue accessor at `game/modules/tome/class/interface/Combat.lua:1872`; format call at `game/modules/tome/data/talents/techniques/mobility.lua:202`. Requires `combatFatigue` in the render context. |

`getNb` at `game/modules/tome/data/talents/techniques/mobility.lua:51` is passed as a third `tformat`
argument at `game/modules/tome/data/talents/techniques/mobility.lua:202`, but the format string at
`game/modules/tome/data/talents/techniques/mobility.lua:198` through `game/modules/tome/data/talents/techniques/mobility.lua:200`
contains only two conversions. It is evaluated by Lua but is not a display slot
(`game/engines/default/engine/I18N.lua:84`).

## T_SHIELD_PUMMEL

Category: `technique/shield-offense`.
Source: `game/modules/tome/data/talents/techniques/weaponshield.lua:25`; info at
`game/modules/tome/data/talents/techniques/weaponshield.lua:64`.

| Ordinal | Expected token | Expected expression | Transform chain | Status | Citation / note |
|---:|---|---|---|---|---|
| 1 | `%d%%` | `self:combatTalentWeaponDamage(t, 1, 1.7, self:getTalentLevel(self.T_SHIELD_EXPERTISE))` | `*100`; `%d` truncation | `correlated` | Format and call at `game/modules/tome/data/talents/techniques/weaponshield.lua:65` and `game/modules/tome/data/talents/techniques/weaponshield.lua:67`; second parameter `t2` is divided by 2 inside `game/modules/tome/class/interface/Combat.lua:1836`. |
| 2 | `%d%%` | `self:combatTalentWeaponDamage(t, 1.2, 2.1, self:getTalentLevel(self.T_SHIELD_EXPERTISE))` | `*100`; `%d` truncation | `correlated` | Format and call at `game/modules/tome/data/talents/techniques/weaponshield.lua:65` and `game/modules/tome/data/talents/techniques/weaponshield.lua:68`; `t2` handling at `game/modules/tome/class/interface/Combat.lua:1836`. |
| 3 | `%d` | `math.floor(self:combatTalentScale(t, 2.5, 4.5))` | `floor`; `%d` truncation | `correlated` | Helper at `game/modules/tome/data/talents/techniques/weaponshield.lua:38`; format call at `game/modules/tome/data/talents/techniques/weaponshield.lua:69`; scale at `game/modules/tome/class/interface/Combat.lua:1544`. |

## T_BLADE_SHEAR

Category: `chronomancy/blade-threading`.
Source: `game/modules/tome/data/talents/chronomancy/blade-threading.lua:176`; info at
`game/modules/tome/data/talents/chronomancy/blade-threading.lua:254`.

| Ordinal | Expected token | Expected expression | Transform chain | Status | Citation / note |
|---:|---|---|---|---|---|
| 1 | `%d%%` | `self:combatTalentWeaponDamage(t, 1, 1.5)` | `*100`; `%d` truncation | `correlated` | `getDamage` at `game/modules/tome/data/talents/chronomancy/blade-threading.lua:188`; info multiplication at `game/modules/tome/data/talents/chronomancy/blade-threading.lua:255`; weapon primitive at `game/modules/tome/class/interface/Combat.lua:1835`. |
| 2 | `%0.2f` | `self:combatTalentSpellDamage(t, 20, 200, getParadoxSpellpower(self, t))` | `damDesc(TEMPORAL)`; `%0.2f` rounding | `sampled` | `getShear` at `game/modules/tome/data/talents/chronomancy/blade-threading.lua:189`; info `damDesc` at `game/modules/tome/data/talents/chronomancy/blade-threading.lua:261`; paradox spellpower at `game/modules/tome/data/talents/chronomancy/chronomancer.lua:173`, which reads the current paradox through `getParadoxModifier` at `game/modules/tome/data/talents/chronomancy/chronomancer.lua:154`. Sample state must fix the paradox value. |
| 3 | `%d` | `math.floor(self:combatTalentScale(t, 4.5, 6.5))` | `floor`; `%d` truncation | `correlated` | Radius definition at `game/modules/tome/data/talents/chronomancy/blade-threading.lua:186`; info reads `self:getTalentRadius(t)` at `game/modules/tome/data/talents/chronomancy/blade-threading.lua:257`; dispatcher at `game/engines/default/engine/interface/ActorTalents.lua:1056`. |

## T_CHARGE_LEECH

Category: `psionic/voracity`.
Source: `game/modules/tome/data/talents/psionic/voracity.lua:148`; info at
`game/modules/tome/data/talents/psionic/voracity.lua:206`.

| Ordinal | Expected token | Expected expression | Transform chain | Status | Citation / note |
|---:|---|---|---|---|---|
| 1 | `%0.1f` | `self:combatTalentMindDamage(t, 20, 130)` | `* max(0.5, 1.5 - self:getPsi()/self:getMaxPsi())`; `%0.1f` rounding | `sampled` | `getDam` at `game/modules/tome/data/talents/psionic/voracity.lua:168`; default `psi or self:getPsi()` at `game/modules/tome/data/talents/psionic/voracity.lua:169`; Psi factor at `game/modules/tome/data/talents/psionic/voracity.lua:170`; mind primitive at `game/modules/tome/class/interface/Combat.lua:2152`; info first arg at `game/modules/tome/data/talents/psionic/voracity.lua:212`. Sample state must fix current Psi. |
| 2 | `%0.1f` | `self:combatTalentMindDamage(t, 20, 130)` | `* 1.5`; `%0.1f` rounding | `correlated` | `getDam(self, t, 0)` at `game/modules/tome/data/talents/psionic/voracity.lua:212`; `0` is truthy in Lua, so `game/modules/tome/data/talents/psionic/voracity.lua:169` uses it and `game/modules/tome/data/talents/psionic/voracity.lua:170` yields `max(0.5, 1.5) = 1.5`; mind primitive at `game/modules/tome/class/interface/Combat.lua:2152`. |
| 3 | `%d` | `math.floor(self:combatTalentScale(t, 1, 4))` | `floor`; `%d` truncation | `correlated` | Radius at `game/modules/tome/data/talents/psionic/voracity.lua:160`; info reads `self:getTalentRadius(t)` at `game/modules/tome/data/talents/psionic/voracity.lua:207`; dispatcher at `game/engines/default/engine/interface/ActorTalents.lua:1056`. |
| 4 | `%d%%` | `self:combatTalentLimit(self:getTalentLevel(t) * max(0.5, 1.5 - self:getPsi()/self:getMaxPsi()), 100, 25, 50)` | `%d` truncation | `sampled` | `getDaze` at `game/modules/tome/data/talents/psionic/voracity.lua:172`; Psi factor at `game/modules/tome/data/talents/psionic/voracity.lua:174`; limit primitive at `game/modules/tome/class/interface/Combat.lua:1606`; info fourth arg at `game/modules/tome/data/talents/psionic/voracity.lua:212`. Sample state must fix current Psi. |
| 5 | `%d%%` | `self:combatTalentLimit(self:getTalentLevel(t) * 1.5, 100, 25, 50)` | `%d` truncation | `correlated` | `getDaze(self, t, 0)` at `game/modules/tome/data/talents/psionic/voracity.lua:212`; explicit `0` at `game/modules/tome/data/talents/psionic/voracity.lua:173`; limit primitive at `game/modules/tome/class/interface/Combat.lua:1606`. |
| 6 | `%d` | `self:combatTalentScale(t, 10, 20)` | `* max(0.5, 1.5 - self:getPsi()/self:getMaxPsi())`; `%d` truncation | `sampled` | `getLeech` at `game/modules/tome/data/talents/psionic/voracity.lua:164`; Psi factor at `game/modules/tome/data/talents/psionic/voracity.lua:166`; scale at `game/modules/tome/class/interface/Combat.lua:1544`; info sixth arg at `game/modules/tome/data/talents/psionic/voracity.lua:212`. Sample state must fix current Psi. |
| 7 | `%d` | `self:combatTalentScale(t, 10, 20)` | `* 1.5`; `%d` truncation | `correlated` | `getLeech(self, t, 0)` at `game/modules/tome/data/talents/psionic/voracity.lua:212`; explicit `0` at `game/modules/tome/data/talents/psionic/voracity.lua:165`; factor at `game/modules/tome/data/talents/psionic/voracity.lua:166` yields 1.5. |

## T_SHADOWSTRIKE

Category: `cunning/stealth`.
Source: `game/modules/tome/data/talents/cunning/stealth.lua:158`; info at
`game/modules/tome/data/talents/cunning/stealth.lua:169`.

| Ordinal | Expected token | Expected expression | Transform chain | Status | Citation / note |
|---:|---|---|---|---|---|
| 1 | `%d%%` | `self:combatTalentScale(t, 0.15, 0.40, 0.1)` | `*100`; `%d` truncation | `correlated` | `getMultiplier` at `game/modules/tome/data/talents/cunning/stealth.lua:163`; info multiplication at `game/modules/tome/data/talents/cunning/stealth.lua:170`; scale at `game/modules/tome/class/interface/Combat.lua:1544`. |
| 2 | `%d` | `(self:getTalentLevel(t) >= 3) and 4 or 3` | none; `%d` truncation | `correlated` | `getDuration` level gate at `game/modules/tome/data/talents/cunning/stealth.lua:164`; info call at `game/modules/tome/data/talents/cunning/stealth.lua:175`; level accessor at `game/engines/default/engine/interface/ActorTalents.lua:913`. |

## T_CONTINGENCY

Category: `chronomancy/chronomancy`.
Source: `game/modules/tome/data/talents/chronomancy/chronomancy.lua:81`; info at
`game/modules/tome/data/talents/chronomancy/chronomancy.lua:151`.

| Ordinal | Expected token | Expected expression | Transform chain | Status | Citation / note |
|---:|---|---|---|---|---|
| 1 | `%d%%` | `self:combatTalentScale(t, 0.25, 0.45, 0.6)` | `*100`; `%d` truncation | `correlated` | `getTrigger` at `game/modules/tome/data/talents/chronomancy/chronomancy.lua:89`; info multiplication at `game/modules/tome/data/talents/chronomancy/chronomancy.lua:152`; scale power `0.6` at `game/modules/tome/class/interface/Combat.lua:1547`. |
| 2 | `%d` | `self:getTalentCooldown(t)` | `%d` truncation | `correlated` | Base cooldown `50` at `game/modules/tome/data/talents/chronomancy/chronomancy.lua:88`; info call at `game/modules/tome/data/talents/chronomancy/chronomancy.lua:153`; cooldown accessor at `game/modules/tome/class/Actor.lua:6865`. Context cooldown modifiers can change the value. |
| 3 | `%s` | `self:isTalentActive(t.id) and self:getTalentFromId(self:isTalentActive(t.id).talent).name or _t"None"` | localized string | `unresolved` | Info expression at `game/modules/tome/data/talents/chronomancy/chronomancy.lua:154`; format at `game/modules/tome/data/talents/chronomancy/chronomancy.lua:159` to `game/modules/tome/data/talents/chronomancy/chronomancy.lua:160`; the selected spell is runtime dialog state set at `game/modules/tome/data/talents/chronomancy/chronomancy.lua:134` through `game/modules/tome/data/talents/chronomancy/chronomancy.lua:139`, so there is no numeric formula. |

## T_APPLY_POISON

Category: `cunning/poisons`.
Source: `game/modules/tome/data/talents/cunning/poisons.lua:120`; info at
`game/modules/tome/data/talents/cunning/poisons.lua:186`.

| Ordinal | Expected token | Expected expression | Transform chain | Status | Citation / note |
|---:|---|---|---|---|---|
| 1 | `%d%%` | `self:combatTalentLimit(t, 100, 30, 50)` | `%d` truncation | `correlated` | `getChance` at `game/modules/tome/data/talents/cunning/poisons.lua:135`; info call at `game/modules/tome/data/talents/cunning/poisons.lua:189`; limit primitive at `game/modules/tome/class/interface/Combat.lua:1606`. |
| 2 | `%d` | `8 + self:combatTalentStatDamage(t, "cun", 10, 60) * 0.6` | `*0.6`; `+8`; `damDesc(NATURE)`; `%d` truncation | `correlated` | `getDamage` at `game/modules/tome/data/talents/cunning/poisons.lua:136`; info `damDesc` at `game/modules/tome/data/talents/cunning/poisons.lua:189`; stat primitive at `game/modules/tome/class/interface/Combat.lua:2164`; `damDesc` at `game/modules/tome/data/talents.lua:100`. |
| 3 | `%d` | `math.floor(self:combatTalentScale(t, 4, 7))` | `floor`; `%d` truncation | `correlated` | `getDuration` at `game/modules/tome/data/talents/cunning/poisons.lua:134`; info call at `game/modules/tome/data/talents/cunning/poisons.lua:189`; scale at `game/modules/tome/class/interface/Combat.lua:1544`. |
| 4 | `%d` | `(8 + self:combatTalentStatDamage(t, "cun", 10, 60) * 0.6) * 4` | `*0.6`; `+8`; `*4`; `damDesc(NATURE)`; `%d` truncation | `correlated` | Info computes `t.getDamage(self, t)*4` at `game/modules/tome/data/talents/cunning/poisons.lua:189`; `damDesc` at `game/modules/tome/data/talents.lua:100`. Active poison talents affect the applied effect at `game/modules/tome/data/talents/cunning/poisons.lua:141` through `game/modules/tome/data/talents/cunning/poisons.lua:153` but not this info expression. |

## T_RIPOSTE

Category: `technique/shield-offense`.
Source: `game/modules/tome/data/talents/techniques/weaponshield.lua:74`; info at
`game/modules/tome/data/talents/techniques/weaponshield.lua:88`.

| Ordinal | Expected token | Expected expression | Transform chain | Status | Citation / note |
|---:|---|---|---|---|---|
| 1 | `%d` | `math.ceil(self:combatTalentScale(t, 0.15, 1.15))` | `ceil`; `%d` truncation | `correlated` | `getDurInc` at `game/modules/tome/data/talents/techniques/weaponshield.lua:79`; info call at `game/modules/tome/data/talents/techniques/weaponshield.lua:93`; scale at `game/modules/tome/class/interface/Combat.lua:1544`. |
| 2 | `%d%%` | `self:combatTalentIntervalDamage(t, "dex", 10, 50)` | `*(1 - log10(dam*2)/7)`; `^(1/1.04)`; `rescaleDamage`; `%d` truncation | `correlated` | `getCritInc` at `game/modules/tome/data/talents/techniques/weaponshield.lua:82`; interval-damage formula at `game/modules/tome/class/interface/Combat.lua:2177` through `game/modules/tome/class/interface/Combat.lua:2182`; info call at `game/modules/tome/data/talents/techniques/weaponshield.lua:93`. |

## T_EXPLOSION_EXPERT

Category: `spell/explosives`.
Source: `game/modules/tome/data/talents/spells/explosives.lua:172`; info at
`game/modules/tome/data/talents/spells/explosives.lua:193`.

| Ordinal | Expected token | Expected expression | Transform chain | Status | Citation / note |
|---:|---|---|---|---|---|
| 1 | `%d` | `math.max(1, math.floor(self:combatTalentScale(t, 2, 6, 0.5, 0, 0, true)))` | `floor`; `max(1, .)`; `%d` truncation | `correlated` | `getRadius` at `game/modules/tome/data/talents/spells/explosives.lua:177`; `raw=true` is the seventh `combatTalentScale` argument at `game/modules/tome/class/interface/Combat.lua:1544`; info call at `game/modules/tome/data/talents/spells/explosives.lua:197`. |
| 2 | `%d%%` | `math.log10(1) / (6 - math.min(self:getTalentLevelRaw(t), 5))` | `*100`; `%d` truncation | `correlated` | `local min = 1` at `game/modules/tome/data/talents/spells/explosives.lua:186`; min expression at `game/modules/tome/data/talents/spells/explosives.lua:187`; raw-level cap at `game/modules/tome/data/talents/spells/explosives.lua:187`; info `min*100` at `game/modules/tome/data/talents/spells/explosives.lua:197`. `math.log10(1) = 0`, so this slot is expected to render `0`. |
| 3 | `%d%%` | `math.log10((2 * self:getTalentRadius(t) + 1)^1.94) / (6 - math.min(self:getTalentLevelRaw(t), 5))` | `*100`; `%d` truncation | `correlated` | `theoretical_nb` at `game/modules/tome/data/talents/spells/explosives.lua:179`; max expression at `game/modules/tome/data/talents/spells/explosives.lua:188` through `game/modules/tome/data/talents/spells/explosives.lua:189`; multi-return `min, max` at `game/modules/tome/data/talents/spells/explosives.lua:190`; destructuring at `game/modules/tome/data/talents/spells/explosives.lua:194`; raw-level cap at `game/modules/tome/data/talents/spells/explosives.lua:189`; info `max*100` at `game/modules/tome/data/talents/spells/explosives.lua:197`. |
