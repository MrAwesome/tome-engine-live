# Wiki scaling templates

Status: reference, verified 2026-12-02 against the live wiki.
Last updated: 2026-12-14

Source pages: <https://te4.org/wiki/Scaling> (oldid 19032) plus each
`Template:` page fetched with `?action=raw` on 2026-12-02. The raw fetch is the
cheap way to see parameter order; the rendered page only shows the result.

This document exists because the wiki phrasebook is not prose. It is one
template per engine scaling function, and a talent description carries the
numeric range plus a superscript link back to `Scaling`. The extractor already
records the engine function and its arguments; this file is the translation
table between those records and wiki markup. `{{trap}}` (A6, below) is the one
composite exception: two engine helpers that always occur together.

Terminology used below:

- **fragment** — the wikitext for one display slot, e.g. `{{cts|2.5|4.5}}`.
- **call** — the engine function recorded for the slot (`call.fn` plus args).
- **transform** — the arithmetic the talent applies around the call, recorded
  as `transform: ["scale:1/2"]`, `["offset:10"]`, `["mul100"]`, and so on.

The template covers only the **call**. The transform is either folded into the
template parameters or written as ordinary arithmetic around the fragment. That
split is the main place a plausible-looking but wrong fragment can be produced,
so it has its own section at the end.

## The fourteen templates

The composite `trap` template is documented separately below. The fourteen
primitive templates are:

Engine signatures are from
`game/modules/tome/class/interface/Combat.lua` (line numbers on 1.7.6).
Parameters are positional, pipe-separated, and `self`/`t` are not passed.

| Template | Engine call | Positional parameters | Renders as |
| --- | --- | --- | --- |
| `{{gtl}}` | `getTalentLevel` / `getTalentLevelRaw` | `min, max, raw` | `1–5` + `gtl` |
| `{{cl}}` | `combatLimit` (:1521) | `x, limit, y_low, x_low, y_high, x_high` | `20–70` + `cL:100` + ` as x varies from 0–50` |
| `{{cs}}` | `combatScale` (:1505) | `x, y_low, x_low, y_high, x_high, power, add, shift` | `5–40` + `cS:0.75P` + ` as x varies from 0–35` |
| `{{csl}}` | `combatStatLimit` (:1631) | `stat, limit, low, high` | `6–15` + `cSL:30,Wil` |
| `{{css}}` | `combatStatScale` (:1574) | `stat, low, high, power, add, shift` | `0–2.25` + `cSS:Cun` |
| `{{ctid}}` | `combatTalentIntervalDamage` (:2177) | `stat, min, max, stat_weight` | `10–50` + `cTID:0.5Dex` |
| `{{ctl}}` | `combatTalentLimit` (:1606) | `limit, low, high, raw, mastery` | `2–5` + `cTL:10` (+ `,1.1` with mastery) |
| `{{ctmd}}` | `combatTalentMindDamage` (:2152) | `base, max` | `[10]300` + `cTMD` |
| `{{ctpd}}` | `combatTalentPhysicalDamage` | `base, max` | `[5]36` + `cTPD` |
| `{{cts}}` | `combatTalentScale` (:1544) | `low, high, power, add, shift, raw` | `4–15` + `cTS:0.75P` |
| `{{ctspd}}` | `combatTalentSpellDamage` (:1822) | `base, max, label` | `[20]200` + `cTSpD:PM` |
| `{{ctstmd}}` | `combatTalentSteamDamage` | `base, max, label` | `[20]120` + `cTStmD` |
| `{{ctstd}}` | `combatTalentStatDamage` (:2164) | `stat, base, max` | `[5]45` + `cTStD:Cun` |
| `{{ctwd}}` | `combatTalentWeaponDamage` (:1835) | `base, max, t2` | `100–170` + `cTWD` |

Damage families (`ctmd`, `ctpd`, `ctspd`, `ctstmd`, `ctstd`) render the base
parameter in subscripts: `[base]max`.

## Parameter details that are easy to get wrong

- **`ctl` is `limit, low, high`, then `raw`, then `mastery`.** The limit comes
  first, not last: `combatTalentLimit(t, 10, 2, 5)` → `{{ctl|10|2|5}}`. The
  optional `raw` is parameter 4. The mastery override is parameter 5;
  `raw` keeps its position, so a mastery without `raw` leaves a blank fourth
  parameter: `combatTalentLimit(t, 10, 3, 7, false, 1.1)` →
  `{{ctl|10|3|7||1.1}}`, and with `raw` →
  `{{ctl|10|3|7|raw|1.1}}`. A mastery of exactly `1.0` is omitted. The
  `Template:Ctl` change is queued for the wiki mass edit (see below); until it
  lands the fifth parameter is ignored by the wiki, so do not publish these
  fragments yet.
- **`cts` power is annotated automatically.** Parameter 3 is the number
  `0.75` or the word `log`; the template appends `P` only when the value is
  numeric. Do not type `0.75P` yourself.
- **`add` and `shift` carry their letter.** `combatTalentScale(t, 4, 15, 0.75,
  1, 2, true)` → `{{cts|4|15|0.75|1A|2S|raw}}`. Skip unused optionals by leaving
  the parameter blank; `{{cts|4|15|raw}}` is the documented form when only
  `raw` is set.
- **`raw` means `getTalentLevelRaw`.** It excludes mastery. For a plain
  `1–5` raw range the documented form is `{{gtl|1|5|raw}}`; for a scaled raw
  range, `{{gtl|2|10|raw}}`.
- **`ctspd` / `ctstmd` third parameter is a superscript label, not an engine
  argument.** `{{ctspd|20|200|PM}}` marks a Paradox Modifier in the link text.
  The engine's `spellpower_override` argument is explicitly unsupported by the
  template and must be explained in the sentence.
- **`cs` and `cl` take a free-text `x` expression.** The wiki writes it in
  words, e.g. `{{CS|(0.07 * Str * Talent Level)|5|0|40|35}}`.
- **`ctid` superscript has no separator** between weight and stat:
  `cTID:0.5Dex`. The weight defaults to 0.5 and may be omitted.
- **`ctwd` `t2` is optional** and the template's own documentation recommends
  describing its effect in the sentence instead.
- **Percent signs are typed by hand** and attach to whichever parameters are
  percentages. `{{ctwd|100|170%}}` is valid and is what the Shield pummel page
  uses.
- **Template names are case-insensitive.** `{{CTS|4|15}}` and `{{cts|4|15}}`
  render identically; emit lowercase for consistency.

## House style observed on live pages (2026-12-02)

1. **Outer arithmetic stays visible, in parentheses.** Earthen missiles
   (`/wiki/Earthen_missiles_(talent)`, revid 14012) renders
   `Each missile deals ([20]200{{ctspd}} / 2) physical damage, and an
   additional ([20]200{{ctspd}} / 12) bleeding damage …`, matching the engine's
   `damDesc(damage / 2)` and `damDesc(damage / 12)`.
2. **Pure unit conversions are folded into the parameters.** Shield pummel uses
   `{{ctwd|100|170%}}` for `combatTalentWeaponDamage(t, 1, 1.7)`; Bone Armour
   uses `{{ctl|10%|1|5%}}`.
3. **Rounding is not marked anywhere.** See the evidence below.
4. **A computed expression may be folded into a "labelling" template.** Doomed
   for Eternity writes `{{gtl|0.55|2.75}}` for a derived
   `min(4, max(1, …))` value, and `{{gtl|1|5|raw}}` for a plain raw level.
5. **Composite arithmetic outside the template is normal**, e.g. Bone Armour's
   `({{cts|120|400}} + 3.5 * Dexterity + Max Life * {{ctl|10%|1|5%}})`.

## Helper formula symbols

Two engine helpers wrap a displayed value in an input the discovery grid does
not vary. Instead of baking their output into a constant, the fragment keeps a
named symbol and the extractor verifies the formula on every recorded context.

- **`PM` — Paradox Modifier.** `getParadoxModifier`
  (`game/modules/tome/data/talents/chronomancy/chronomancer.lua:154`) is
  `sqrt(paradox / 300)` at or above the 300 optimum, `paradox / 300` below it,
  bounded to `0.5..1.5`. `PM` is computed per character context from the
  recorded paradox and max paradox; a missing pair fails closed.
- **`Extension` — Extension Spellbinding.** `getExtensionModifier`
  (`chronomancy/chronomancer.lua:188`) is
  `ceil(floor(value * PM) * Extension)`. `Extension` is `1` unless the
  Extension talent is active. No discovery context activates it, so the
  symbol is verified at 1 and kept in the fragment; a context that records any
  other value fails closed.

These symbols are formula text, not template parameters: they live in the
fragment around or inside the usual template call, for example
`ceil(floor(3 * PM) * Extension)` and
`ceil(floor(floor({{cts|6|10}}) * PM) * Extension)`. The wiki templates stay
display-only; no engine arithmetic is duplicated in a template.

`getHateMultiplier` (`cursed/cursed.lua:193`) is a separate case. It
interpolates between two endpoints (hate 0 and hate 100), and a talent page
shows both ends. The fragment therefore keeps the endpoint's coefficient as
ordinary arithmetic, e.g. `100 + 30 * {{ctid|Str|0.3|1.5|0.4}}` and
`100 + 100 * {{ctid|Str|0.3|1.5|0.4}}`. No hate axis or context atom is
invented; the extractor derives the endpoint from the fitted coefficient and
the helper's literal `min`/`max` arguments and fails closed on a mismatch.

## Trap effectiveness template (A6, approved 2026-12-10)

`{{trap}}` is the one composite template: it wraps two engine helpers that
always occur together. `trap_effectiveness` (`cunning/traps.lua:102-105`) is

```text
(1 + getTrapMastery/100) * combatStatScale(stat, 1, 5)
```

`getTrapMastery` is `combatTalentScale` over the controlling mastery talent:
Trap Mastery 25–100 (`traps.lua:564`) or Trap Priming 12–60 (`:777`).
`combatStatScale` is always called with low/high `1, 5` (`:104`).

Contract:

| Template | Positional parameters | Renders as |
| --- | --- | --- |
| `{{trap}}` | `mastery_low, mastery_high, stat` | `1.25–10` + `trap:25–100,Cun` |
| `{{trap}}` (duration mode) | `mastery_low, mastery_high, stat, duration` | `3–7` + `trap:25–100,Cun,duration` |

- Parameters 1 and 2 are the `getTrapMastery` endpoints (the values at mastery
  levels 1 and 5), not the displayed talent's 1–5 level range. For the two
  current mastery talents they are also the literals passed to
  `combatTalentScale` (`traps.lua:564,777`).
- Parameter 3 is the engine stat name; emit the same capitalised label as
  `{{css}}` (`Cun`, `Wil`, `Mag`).
- The template divides the mastery endpoint by 100, adds 1, and multiplies the
  `{{css|Stat|1|5}}` range: `(1 + low/100) * 1` to `(1 + high/100) * 5`.
- Optional parameter 4 is the literal `duration`. With it, the template applies
  the Flash Bang duration transform to the same effectiveness range
  (`traps.lua:1192`):
  `1 + floor(2 * sqrt((1 + low/100) * 1))` to
  `1 + floor(2 * sqrt((1 + high/100) * 5))`. It renders the endpoints as
  integers, `3–7` for `25/100`; the superscript gains a `,duration` suffix.
- Duration mode carries no local term. An empty or non-`duration` fourth
  parameter, a fifth positional parameter, or any coefficient/offset/
  divisor/rounding supplied alongside it renders a visible error and no
  number. It must never emit a partial call or a guessed value.
- A missing, blank, non-numeric, non-positive, reversed endpoint, or unknown
  stat renders a visible error and no number. It must never emit a partial
  call or a guessed endpoint.
- Emit lowercase `trap`; template names are case-insensitive.

Rendered examples (the superscript links to `Scaling`):

| Call | Rendered |
| --- | --- |
| `{{trap|25|100|Cun}}` | `1.25–10` + `trap:25–100,Cun` |
| `{{trap|12|60|Cun}}` | `1.12–8` + `trap:12–60,Cun` |
| `{{trap|25|100|Wil}}` | `1.25–10` + `trap:25–100,Wil` |
| `{{trap|25|100|Cun|duration}}` | `3–7` + `trap:25–100,Cun,duration` |
| `{{trap|12|60|Cun|duration}}` | `3–6` + `trap:12–60,Cun,duration` |

The talent-local linear term is **not** a template parameter. It stays visible
around the fragment, following the existing call/transform split. Folding it in
would need a divisor: Dragonsfire's two values are `dam/3` and `dam/2`
(`traps.lua:1638`), Freezing's second value is `dam/3` (`:1543`), and
Nightshade's second value is `dam/10` (`:2214`). Keeping the division visible
is exact and avoids repeating decimals in parameters.

`wiki.render_trap_fragment(mastery_low, mastery_high, stat, coefficient,
offset, divisor, rounding, mode)` is the A4-TRAP/A4-TRAPb entry point: it
returns the canonical fragment, `args`, `rounding`, and the local term, or
`no_annotation` with a precise reason when a parameter is missing or invalid.
`mode="duration"` emits `{{trap|low|high|Stat|duration}}` and rejects any
local term. The template is deliberately absent from `TEMPLATE_BY_FN`, so no
ordinary recorded call can select it.

### Recurrence: 14 slots across 8 pages

`eff` below is `{{trap|25|100|Cun}}`; the mastery endpoints are 25/100 unless
noted. Slot ordinals come from the phase-5 export and are confirmed by A4-TRAP.
All eight talents call `trap_effectiveness(self, t, "cun")`.

| Talent | Slots | Displayed value | Source |
| --- | ---: | --- | --- |
| `T_SPRINGRAZOR_TRAP` | 0 | `eff * 25` | `traps.lua:873` |
| `T_SPRINGRAZOR_TRAP` | 1 | `floor(eff * 3)` | `traps.lua:875` |
| `T_BEAR_TRAP` | 0, 1 | `20 + eff * 10` | `traps.lua:951` |
| `T_DRAGONSFIRE_TRAP` | 0 | `(10 + eff * 18) / 3` | `traps.lua:1576,1638` |
| `T_DRAGONSFIRE_TRAP` | 1 | `(10 + eff * 18) / 2` | `traps.lua:1576,1638` |
| `T_EXPLOSION_TRAP` | 0 | `30 + eff * 35` | `traps.lua:1984` |
| `T_FLASH_BANG_TRAP` | 0 | `25 + eff * 25` | `traps.lua:1193` |
| `T_FLASH_BANG_TRAP` | 1 | `1 + floor(2 * sqrt(eff))` | `traps.lua:1192` |
| `T_FREEZING_TRAP` | 0 | `10 + eff * 15` | `traps.lua:1486` |
| `T_FREEZING_TRAP` | 1 | `(10 + eff * 15) / 3` | `traps.lua:1486,1543` |
| `T_NIGHTSHADE_TRAP` | 0 | `20 + eff * 35` | `traps.lua:2175` |
| `T_NIGHTSHADE_TRAP` | 1 | `(20 + eff * 35) / 10` | `traps.lua:2175,2214` |
| `T_POISON_GAS_TRAP` | 0 | `10 + eff * 25` | `traps.lua:1407` |

The 13 rows cover all 14 slots: Bear's row is two slots with the same value,
and Flash Bang's second row is the only non-linear slot. Thirteen values are
linear in `eff`; `T_FLASH_BANG_TRAP:1` is the duration,
`1 + floor(2 * sqrt(eff))`, and is not part of the linear contract. A4-TRAPb
emits it as `{{trap|25|100|Cun|duration}}` through the same
`render_trap_fragment`/`_trap_slot` path, so all fourteen slots are `ok`.

Source lines were re-verified against 1.7.6. The triage's `:1089` is inside the
Pitfall action body; Pitfall's `getDamage` is `:1070` and Pitfall is not one of
the eight pages. Flash Bang's duration is `:1192`, not a linear term.

Two non-trivial examples:

| Slot | Fragment | Renders |
| --- | --- | --- |
| `T_BEAR_TRAP:0` | `(20 + {{trap|25|100|Cun}} * 10)` | `(20 + 1.25–10 * 10)` |
| `T_SPRINGRAZOR_TRAP:1` | `({{trap|25|100|Cun}} * 3)` | `(1.25–10 * 3)` |

`T_SPRINGRAZOR_TRAP:1` also records `rounding: floor`; rounding is never
rendered.

`damDesc` (`data/talents.lua:100-110`) sits around the displayed value. It is
identity on the discovery grid (no dazed/stunned/numbed context), and A4-TRAP
fails closed if a recorded context is not identity.

`combatTalentScale` uses `getTalentLevel`, which includes mastery
(`ActorTalents.lua:913`), unless `raw` is passed (`Combat.lua:1544`).
`getTrapMastery` does not pass `raw`, so the range is over effective mastery
level 1–5 with mastery 1, the same convention as `{{cts}}`. The "raw talent
level" wording on the cached pages is stale; generated text does not repeat it.

## Extended call shapes (2026-12-06)

The bounded compound fit now reaches four shapes beyond one call plus an affine
wrapper.  Each is still verified on every discovery context; nothing is emitted
from a plausible-looking fit alone.

- **Three additive terms.**  Bone Armour's shield is
  `3.5 * Dex + {{cts|120|400}} + Max Life * {{ctl|0.1|0.01|0.05}}`
  (`undeads/skeleton.lua:44`).  The fit accepts at most three terms and prefers
  the named `Max Life` atom over its baked coefficient: a constant-life grid
  cannot tell `400 * {{ctl|…}}` from `Max Life * {{ctl|…}}`, so the ranking
  chooses the named input.
- **Max Life as a multiplier.**  Mitosis uses
  `{{ctmd|30|250}} + Max Life * {{ctl|0.25|0.035|0.125}} + 50`
  (`gifts/ooze.lua:33`).  A context that does not record `max_life` fails
  closed rather than assuming a life total.
- **Division inside rounding.**  Command Breathe's radius is
  `2 + ceil({{ctspd|20|200|PM}} / 15)` (`chronomancy/temporal-hounds.lua:401`).
  The `ctspd` third argument is an engine spellpower override; the wiki cannot
  encode it numerically, so the `PM` label is used and the recorded call result
  still supplies the verification.
- **Rounding after a rounded scale.**  Venomous Strike's cooldown is
  `floor(1.5 * floor({{cts|1|4|log}}))` (`cunning/poisons.lua:302,337`).
- **Clamps.**  A generic clamp is written only when the unclamped body actually
  crosses the bound in a recorded context.  Where the grid cannot decide the
  wrapper order or the source keeps a bound the grid never reaches, a cited
  source form is used instead: Living Lightning's
  `min(160, max(50, 50 + {{ctspd|5|500}} / 10))`
  (`spells/energy-alchemy.lua:151`), Living Mucus's
  `floor(max(1, {{css|Cun|0.5|5}}))` (`gifts/mucus.lua:185`) and Mitosis's
  `max(1, floor({{ctl|6|1.1|4.1}}))` (`gifts/ooze.lua:36`, dropping the
  non-binding summon cap because the cap value is not recorded).

`|PM` is a label, not a template parameter contract change: `Template:Ctspd`
already renders it as a superscript.  The extractor appends it only for a
damage call whose recorded override arguments move between contexts and whose
slot records a paradox dependency; stable-argument call sites keep the ordinary
`{{ctspd|base|max}}` spelling.

## Free-text x, call products and stat arguments (2026-12-06)

Four more shapes are verified on the full discovery grid.  None of them invents
a value the grid cannot see.

- **Free-text x.**  `combatScale`/`combatLimit` take a raw x argument that the
  template cannot compute.  The extractor fits it from the recorded argument in
  every context and writes words, never `<x>` or a constant baked from one
  grid: `{{cl|Talent Level * 2|100|15|4|70|50}}` for the range-2 second-strike
  chance (`celestial/combat.lua:133`).  Accepted shapes are one context atom,
  an atom times a small exact rational, or an atom times one *referenced
  displayed slot*.  A constant x is left alone.
- **Displayed-slot references.**  The only registered symbol is **`Range`**,
  the talent's own range slot: Wave of Power prints the range and then uses it
  as `Talent Level * range` (`celestial/combat.lua:128,133`), so the maximum
  chance renders `{{cl|Talent Level * Range|100|15|4|70|50}}`.  A slot without
  a registered symbol is never referenced; the extractor fails closed instead.
- **Call products.**  Two recorded calls at *the same source line* may be
  multiplied.  Wave of Power's second strike is
  `combatTalentWeaponDamage(t, 0.9, 2) * combatTalentLimit(t, 1, 0.4, 0.65)`
  and the description multiplies by 100 (`celestial/combat.lua:137`).  Because
  `ctwd` parameters are percentages on the wiki (Shield Pummel's
  `{{ctwd|100|170%}}`), the 100 folds into that call:
  `{{ctwd|90|200}} * {{ctl|1|0.4|0.65}}`.  A factor only folds when it is an
  exact unit factor the grid fitted; `ctl` and every other template keep the
  factor visible.  Pairing is restricted to one source line, so a product of
  two calls that never appear in the same expression cannot be credited just
  because the arithmetic coincides.
- **Stat-derived arguments.**  Precise Strikes computes
  `dex = combatStatScale("dex", 10/25, 100/25, 0.75)` and then
  `combatTalentScale(t, dex, dex*5, 0.5, 4)`
  (`techniques/combat-techniques.lua:106-107`).  The parameters stay in terms
  of Dexterity, with nested markup:
  `{{cts|{{css|Dex|0.4|4|0.75}}|{{css|Dex|2|20|0.75}}||4A}}`.  The verifier
  recomputes `combatStatScale` from the recorded Dexterity and checks both
  recorded arguments and the result in every context; baking the grid's
  `1.8237–9.1185` would describe only one character.

### Named cross-talent input: `Resilience`

Summon durations add another talent's bonus:
`floor(combatScale(Talent Level, 5, 0, 10, 5)) +
callTalent(T_RESILIENCE, "incDur")` (`gifts/summon-melee.lua:110,458`), where
`incDur` is `floor(combatTalentLimit(t, 6, 2, 5))`
(`gifts/summon-augmentation.lua:135`).  It is `-1` for a character who has not
learned Resilience, but the discovery grid includes Resilience 0 and 5, so
writing a bare `- 1` would be false for the five-point context.  The term is
kept as the documented symbol `Resilience`:
`floor({{cs|Talent Level|5|0|10|5}}) + Resilience`.  Its value is taken from
the recorded cross-talent call in each context and the full formula is checked
there; a context without that call fails closed.  Like `PM`/`Extension`, the
symbol is formula text, not a template parameter.


## Transforming a slot into a fragment

The recorded transform decides how the fragment is wrapped. Four classes:

| Class | Recorded example | Markup |
| --- | --- | --- |
| identity | `identity` | `{{ctmd|10|300}}` |
| unit conversion | `mul100`, `div100`, `mul10` | fold the factor into the parameters; the `%` stays in the sentence: `{{ctwd|100|170}}` |
| structural | `scale:1/2`, `scale:3/2`, `offset:10`, `neg` | visible arithmetic: `({{ctspd|20|200}} / 2)`, `10 + {{ctmd|15|30}}` |
| rounding | `floor`, `ceil`, `round` | none; keep the raw parameters and record the rounding in the slot data |

Worked examples from current artifacts:

| Slot | Record | Fragment |
| --- | --- | --- |
| `T_EARTHEN_MISSILES:1` | `ctspd`, `scale:1/2` | `([20]200{{ctspd}} / 2)` |
| `T_EARTHEN_MISSILES:2` | `ctspd`, `scale:1/12` | `([20]200{{ctspd}} / 12)` |
| `T_BURROW:1` | `ctmd`, `offset:10` | `10 + {{ctmd|15|30}}` |
| `T_SHIELD_PUMMEL:1` | `ctwd`, `mul100` | `{{ctwd|100|170}}` with `%` from the sentence |
| `T_AGONY:2` | `ctmd`, `identity` | `{{ctmd|<base>|<max>}}` |
| `T_ARMOUR_TRAINING:0` | `cts`, `scale:3/2`, condition | `{{cts|1|7|0.75}}` plus a note |

## Why damage templates must not absorb a scale factor

For `ctmd`/`ctpd`/`ctspd`/`ctstmd`, the parameters are `base` and `max` and the
engine raises the whole product to the 1.04 power
(`Combat.lua:combatTalent*Damage`). Halving `base` and `max` therefore does not
halve the result, and the superscript would claim a call the talent never made.
`T_EARTHEN_MISSILES` divides the *result*, so the divide stays outside:
`([20]200{{ctspd}} / 2)`.

The same logic applies to `scale:3/2` (Armour training's worn-armour factor):
folding would rewrite the engine call. It is written visibly or, as agreed,
moved into the notes section; the current preference is notes for premises.

## Rounding evidence

`math.floor`/`math.ceil` wrap a `combatTalent*` call 746 times in the 1.7.6 base
game plus addons. Sixteen such talents were checked against the local wiki cache
(`~/code/tome-wiki-updates/talents/*/page`); every page shows the raw call
parameters and no rounding marker, including pages updated for 1.7.4:

| Talent | Engine | Page markup |
| --- | --- | --- |
| Shield pummel | `floor(combatTalentScale(t, 2.5, 4.5))` | `{{cts|2.5|4.5}}` |
| Repulsion | `floor(combatTalentScale(t, 3, 7))` | `{{CTS|3|7}}` |
| Warshout (Berserker) | `floor(combatTalentScale(t, 4, 8))` | `{{cts|4|8}}` |
| Frightening presence | `ceil(combatTalentLimit(t, 15, 3, 10))` | `{{ctl|15|3|10}}` |
| Riposte | `ceil(combatTalentScale(t, 0.15, 1.15))` | `{{cts|0.15|1.15}}` |

The Scaling page states outright that no rounding convention has been set. So
the extractor records `floor`/`ceil` in the slot data (useful for review) but
the rendered fragment uses the unrounded parameters, matching every page
checked. If a reporter wants to surface the discrepancy, it belongs in the
notes column, not in the sentence.

## Queued wiki changes

Changes that must land on the wiki before the fragments using them are
published. Batch these with the mass edit; nothing here is applied by the
extractor.

1. **`Template:Ctl` — fifth positional parameter (mastery).** Append the
   parameter to the superscript after the existing `raw` branch, comma
   separated. `{{ctl|10|3|7||1.1}}` should render `2–5` with `cTL:10,1.1`;
   `{{ctl|10|3|7|raw|1.1}}` should render `cTL:10,raw,1.1`. Reason: the engine's
   `combatTalentLimit` mastery override changes the value and was previously
   described in prose only. Until this lands, the extra parameter is inert and
   the mastery is silently dropped.

2. **`Template:Trap` — new composite template (A6, extended by A4-TRAPb).**
   Create the page with three required positional parameters
   `mastery_low, mastery_high, stat` and one optional fourth parameter. With
   three parameters it renders `(1 + low/100) * 1`–`(1 + high/100) * 5` and the
   superscript `trap:low–high,Stat` linking to `Scaling`.
   `{{trap|25|100|Cun}}` must render `1.25–10` + `trap:25–100,Cun`;
   `{{trap|12|60|Cun}}` must render `1.12–8` + `trap:12–60,Cun`.
   With the literal fourth parameter `duration`, it instead renders
   `1 + floor(2 * sqrt((1 + low/100) * 1))`–
   `1 + floor(2 * sqrt((1 + high/100) * 5))` and the superscript
   `trap:low–high,Stat,duration`; `{{trap|25|100|Cun|duration}}` must render
   `3–7` + `trap:25–100,Cun,duration`, and
   `{{trap|12|60|Cun|duration}}` must render `3–6` +
   `trap:12–60,Cun,duration`. Blank/non-numeric/reversed endpoints, an
   unknown stat, an unknown mode, a fifth parameter, or any local-term
   parameter alongside `duration` must render a visible error, not a partial
   call. This is the only new template page; until it lands, fragments using
   `{{trap}}` must not be published.

No other template change is queued; `Template:Trap` is the only new page. The
`|PM` label for `combatTalentSpellDamage` already exists; it is a renderer gap,
not a template gap.

## Slot placeholders

The first export replaces each scaling span with a placeholder that survives
round-tripping through the wiki editor and is easy to find with a regex. The
working form is:

```text
#slot{T_EARTHEN_MISSILES:2}
```

i.e. `#slot{` + slot id + `}`. Slot ids are already `TALENT:ordinal` and are
stable for a pinned engine version. The fragment is substituted at render time;
the placeholder never carries wikitext itself, so `#` and `{` cannot collide
with template syntax.

## Literal channel (A5a)

A proven formula that no existing template can express is emitted as plain
generated description text, never as a new wiki template.  The slot record has
its own status and a nested literal object:

```json
{
  "slot_id": "T_KNIFE_MASTERY:0",
  "status": "literal",
  "literal": {
    "text": "100 * sqrt(Talent Level / 5) / 1.5",
    "source": "data/talents/techniques/combat-training.lua:184"
  }
}
```

- `status` is exactly `literal`; it is distinct from `ok`, `needs_manual`,
  `no_annotation`, and `unsupported`.
- `literal.text` is display text.  It must not contain `{{`/`}}` template
  markup, a `#slot{...}` placeholder, or `<x>`.
- `literal.source` is the engine citation `path:line` that proves the formula.
  A missing source fails closed.
- The literal text is inserted into `desc=` verbatim; pagegen does not
  reinterpret, round, or fit it.

`backend/talent_scaling/pagegen.py` assembles one page from a `talents.json`
record plus its `slots.json` records:

- `status` `ok` or `needs_manual`: the existing `fragment` is inserted
  unchanged.  A fragment that still contains `<x>` or a `#slot{...}` marker
  fails closed.
- `status` `literal`: `literal.text` is inserted as plain text.
- `status` `variable`: `variable.text` is inserted as plain text.
- A missing slot (a placeholder with no record), a sampled
  (`no_annotation`) or `unsupported` slot, a literal without text/source, or a
  literal/variable containing template markup raises
  `pagegen.PageAssemblyError` with `slot_id` and `reason`.  Nothing is deleted
  silently.
- `assemble_page()` returns `{talent_id, name, desc, slots}` where `slots`
  records the representation used, in first-appearance order; `page_json()`
  produces byte-identical JSON for repeated runs.  `desc` is the only field
  intended for the wiki page.

## Variable text channel (F2d)

Equipment- and state-dependent slots that cannot be expressed as an exact
formula are emitted as descriptive plain text plus a preserved note, never as a
new wiki template and never as a guessed number.  The slot record has its own
status and a nested variable object:

```json
{
  "slot_id": "T_SHOCKWAVE_BOMB:0",
  "status": "variable",
  "variable": {
    "text": "gem-dependent",
    "source": "data/talents/spells/explosives.lua:291-293"
  }
}
```

- `status` is exactly `variable`; it is distinct from `ok`, `literal`,
  `needs_manual`, `no_annotation`, and `unsupported`.
- `variable.text` is display text, chosen per slot so it reads in the
  surrounding sentence.  It must not contain `{{`/`}}` template markup, a
  `#slot{...}` placeholder, or `<x>`.
- The exact dependency and its `path:line` citations stay in the slot `notes`,
  outside `desc=`.
- Pagegen inserts the text verbatim; it does not reinterpret or fit it.

## Note channel

Notes are `source_reviewed` records carried on the slot, never in generated
`desc=`.  A note has `text`, `kind`, `source: "source_reviewed"`, and a
`source_ref` with the engine `path:line`.

`pagegen.assemble_page()` emits a separate `notes` list from the reviewed
notes on the resolved slots actually used in the description.  Notes are in
first-appearance order, carried as-is, and deduplicated by
`(text, source_ref)`; `desc=` gains no note text.  An existing wiki notes
section (`==Notes==` through `=== Notes ===`) is preserved verbatim in
`existing_notes` (heading through the end of the section, stopping before the
next heading or a `<noinclude>`/`[[Category:` page footer), or `None` when the
page has none.  Notes without a non-empty `text` are skipped.
`pagegen.notes_section(page_text)` extracts that block from a cached page.

## Fetching reference pages

```sh
curl -s 'https://te4.org/wiki/Scaling' | sed -n '/cTS/,$p'
curl -s 'https://te4.org/wiki/Template:Cts?action=raw'
```

Template parameter order is only in the `?action=raw` source; the rendered page
shows the output but not the order.

## Running the export

The export reads an artifact directory and writes the two review objects:

```sh
python3 backend/tools/extract_talent_scaling.py extract \
  --talent T_ARMOUR_TRAINING --talent T_RAMPAGE \
  --tome-root "$TOME_ROOT" --out /tmp/opencode/first-ten/artifacts

python3 backend/tools/extract_talent_scaling.py export \
  --artifacts /tmp/opencode/first-ten/artifacts \
  --out /tmp/opencode/first-ten \
  --talents T_ARMOUR_TRAINING,T_RAMPAGE
```

- `talents.json` — `talent_id -> {description, layout, placeholders, slots}`.
  The description comes from the recorded `tformat` events with correlated
  numeric spans replaced by `#slot{TALENT:ordinal}`. `layout` is `verified` when
  the rebuild matches the engine description, `token_order` when a talent adds
  text outside `tformat` and the spans were spliced in order, and `approx`
  otherwise.
- `slots.json` — `slot_id -> {fragment, template, args, transform, notes,
  evidence, status}`. `status` is `ok`, `needs_manual` (a free-text field such
  as `combatScale`'s `x`, or a mastery override), `no_annotation` (the slot did
  not correlate), or `unsupported`. `notes` carry `source_reviewed` conditions.

`floor`/`ceil` stay in `rounding` and never appear in the fragment.

## Measuring a sample

`fixtures/sample-v1.json` is the compatibility benchmark: 92 base-game talents,
stratified by page-version bucket and dominant template family, excluding the
25 talents used for the first hand reviews. Regenerate it with:

```sh
python3 backend/tools/select_talent_scaling_sample.py \
  --out backend/talent_scaling/fixtures/sample-v1.json
```

Run `extract` with one `--talent` per manifest entry, `export` with the
comma-separated ids, then:

```sh
python3 backend/tools/extract_talent_scaling.py scorecard \
  --export /tmp/opencode/sample-v1 \
  --manifest backend/talent_scaling/fixtures/sample-v1.json \
  --out /tmp/opencode/sample-v1
```

It writes `scorecard.json` and `scorecard.md`: complete fragments per family
and page version, fully resolved talents, and the page-match column. Use it as
the regression baseline; do not compare raw counts across different sample
versions.
