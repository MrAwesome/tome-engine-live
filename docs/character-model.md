# Character model and engine map

Facts about the ToME character model that are expensive to rediscover and easy
to get wrong: where race/class/talent data lives, how talent levels and
mastery work, how level-up points are granted, and which values the renderer
treats as raw inputs versus final outputs.

Verified against ToME 1.7.6. Source paths below are relative to
`~/code/t-engine4` (or `$TOME_ROOT`). The engine moves; confirm a claim with
the cited file before relying on an exact line number.

This is not the request schema. See [`../API.md`](../API.md) for
`POST /talents`, `player`, and `derived`. See
[`parallelism.md`](parallelism.md) before adding any mutable engine state.

## Where things live

| Path | Contents |
| --- | --- |
| `game/engines/default/engine/` | Generic T-Engine. Not ToME-specific. |
| `game/modules/tome/class/Actor.lua` | Base actor: defaults, `levelup()`, stat/resist init, rank adjustments. |
| `game/modules/tome/class/Player.lua` | Player class: save/load, descriptor handling, dump mixin. |
| `game/modules/tome/class/interface/ActorTalents.lua` | ToME talent overrides: `learnTalent`, mastery bonuses, `last_learnt_talents`. |
| `game/engines/default/engine/interface/ActorTalents.lua` | Core talent levels, mastery, `canLearnTalent`, requirement checks. |
| `game/engines/default/engine/interface/ActorStats.lua` | `getStat`, `inc_stats`, stat definition machinery. |
| `game/engines/default/modules/boot/load.lua` | The seven stat definitions (`str`…`lck`), default 10, max 100. |
| `game/engines/default/engine/interface/ActorResource.lua` | Resource pool machinery. |
| `game/modules/tome/data/resources.lua` | ToME resource names (`mana`, `stamina`, `psi`, `paradox`, …). DLC overloads add `steam`, `insanity`. |
| `game/modules/tome/class/interface/Combat.lua` | Powers, saves, crit, defense, armor, resist and damage-increase formulas. |
| `game/modules/tome/class/interface/PlayerDumpJSON.lua` | Canonical character-sheet JSON (`tome-json-char-1`); source of te4.org vault data. |
| `game/modules/tome/dialogs/Birther.lua` | In-game character creation UI: descriptor selection, starting points. |
| `game/modules/tome/dialogs/LevelupDialog.lua` | In-game level-up UI: stat/talent/category point spending, unlearn rules. |
| `game/modules/tome/class/uiset/ClassicPlayerDisplay.lua` | In-game charsheet layout and derived-value display. |
| `game/modules/tome/data/talents.lua` | Talent loader and registry hooks. |
| `game/modules/tome/data/talents/**/*.lua` | Talent definitions and category definitions. |
| `game/modules/tome/data/birth/descriptors.lua` | Base birth descriptor, step names, descriptor choices. |
| `game/modules/tome/data/birth/races/*.lua` | Race/subrace descriptors. |
| `game/modules/tome/data/birth/classes/*.lua` | Class/subclass descriptors. |
| `game/modules/tome/data/birth/worlds.lua` | Campaigns, difficulty, and level-up overrides. |
| `game/addons/tome-*/` | DLC. Often contains a nested `tome-<name>/` directory; prefer the generated `backend/.runtime` symlinks over guessing paths. |

Rules of thumb:

- Engine files are generic; ToME behaviour is usually a module override of the
  same name. When both exist, the module version wins.
- DLC content is first-class. Never hardcode the base-game race/class/talent
  list; addons register into the same tables at load time.
- The API's rendered talent response includes `source_code` (`[file, line]`)
  and `dlc`; use them instead of searching blindly.

## Talent model

Talents are registered by `newTalent{...}` in `data/talents/**`; categories by
`newTalentType{type=..., name=..., description=...}`. After load:

- `Actor.talents_def[id]` — talent definition.
- `Actor.talents_types_def[category]` — category definition.
- `player.talents[id]` — raw points invested, e.g. `T_FLAME = 3`.
- `player.talents_types[category]` — category known flag.
- `player.talents_types_mastery[category]` — mastery **bonus**, not the
  multiplier. `setTalentTypeMastery(cat, 1.3)` stores `0.3`;
  `getTalentTypeMastery()` returns stored bonus `+ 1` plus
  `talents_mastery_bonus[cat]` / `.all` from gear and talents.

Core definitions:

```lua
newTalentType{ type = "spell/fire", name = "fire", description = "..." }

newTalent{
    name = "Flame",
    type = {"spell/fire", 1},   -- category, tier
    require = spells_req1,
    points = 5,
    mode = "activated",
    mana = 12,
    cooldown = 3,
    getDamage = function(self, t) ... end,
    info = function(self, t) ... end,
}
```

Level rules (`engine/interface/ActorTalents.lua`):

- `getTalentLevelRaw(id)` returns `player.talents[id]` or `0`. It ignores
  mastery.
- `getTalentLevel(id)` = adjusted raw level × mastery. The adjustment includes
  `player.all_talents_bonus_level` (Adept is `1.5`, added to raw before
  mastery) and other level bonuses. `0` stays `0`.
- `points` is the maximum spendable raw level (normally 5). A raw level above
  `points` can exist through bonuses but cannot be bought.
- Adept in this API is `adept: true`, which sets
  `player.all_talents_bonus_level = 1.5`. The frontend folds the resulting
  `1.5 * mastery` into `effective_level`; the backend only adds it when
  `effective_level` is omitted.
- Requirements are not just stat tables. `require` may contain `stat`,
  `level`, `talent`, `birth_descriptors`, and `special`/`special2`/`special3`
  closures whose values can depend on current talent level. Call
  `canLearnTalent()`; do not reimplement the checks.
- A category must be known (`knowTalentType`) before its talents can be
  learned, unless the talent sets `type_no_req`.
- Tier gating: tier `N` normally requires `N-1` talents of the same category
  already known.

Birth descriptors grant starting talents and categories:

```lua
stats = { mag = 5, con = 3 },              -- added to base 10
talents_types = { ["spell/fire"] = {true, 0.3} }, -- {known, mastery bonus}
talents = { [ActorTalents.T_FLAME] = 1 },  -- auto-learned raw level
```

## Level-up economy

Canonical player rules are in `Actor:levelup()` in
`game/modules/tome/class/Actor.lua`; initial values are in `Actor:init()`.
The `ActorTalents.T_*` globals are strings, so they are safe to use as table
keys.

Initial state (before birth descriptor `copy`):

| Field | Value |
| --- | --- |
| `unused_stats` | `3` |
| `unused_talents` | `2` (class points) |
| `unused_generics` | `1` (generic points) |
| `unused_talents_types` | `0` (category points) |
| `unused_prodigies` | `0` |
| `stats_per_level` | `3` |

Per level gained:

- `+3` stat points (`stats_per_level`, plus rank adjustment for NPCs).
- `+1` class point and `+1` generic point.
- On levels divisible by 5: `+1` extra class point and `-1` generic point.
  Net generic growth on those levels is zero.
- Category point at levels 10, 20, and 34, then every 30 levels after 50.
- Prodigy point at levels 25 and 42.
- Level 50: `+10` stat points, `+3` class points, `+3` generic points.
- Learning a category or raising its mastery by 0.2 each spends one category
  point (`game/modules/tome/dialogs/LevelupDialog.lua`, `learnType`). The
  builder treats pool totals as estimates and never refuses a purchase because
  a remaining category, talent, stat, or prodigy count is zero or negative.

Overrides:

- Campaigns can replace the whole rule with `no_points_on_levelup`. Infinite
  Dungeon does this in `data/birth/worlds.lua` (category point at 46, reduced
  post-50 gains). Do not assume the base table applies everywhere.
- `extra_talent_point_every` / `extra_generic_point_every` add points on a
  cadence for specific actors.
- `stats` is bounded by the stat definition (1–100 by default). `inc_stats` is
  added **after** that bound in `ActorStats:getStat()` and can exceed it. Do
  not fold `inc_stats` into `stats`.
- Auto-level uses a soft target of `60 + level * 20 / 50`; that is an NPC/AI
  allocation heuristic, not a player cap.

## Derived stats

`player` fields are raw actor inputs. Final values come from
`class/interface/Combat.lua`:

| Value | Rough composition | Function |
| --- | --- | --- |
| physical power | `combat_dam + Strength + training` | `combatPhysicalpower` |
| spell power | `combat_spellpower + Magic + talent adds` | `combatSpellpower` |
| mind power | `combat_mindpower + 0.7*Wil + 0.4*Cun` | `combatMindpower` |
| physical save | `combat_physresist + 0.35*(Str+Con) + luck` | `combatPhysicalResist` |
| spell save | `combat_spellresist + 0.35*(Mag+Wil) + luck` | `combatSpellResist` |
| mental save | `combat_mentalresist + 0.35*(Cun+Wil) + luck` | `combatMentalResist` |
| physical crit | `combat_physcrit + 0.3*(Cun-10) + 0.3*(Lck-50) + weapon` | `combatCrit` |
| spell / mind crit | `combat_*crit + 0.3*(Cun-10) + 0.3*(Lck-50) + 1` | `spellCrit` / `mindCrit` |
| defense | `combat_def + 0.7*(Dex-10) + 0.4*(Lck-50)` | `combatDefense` |
| armor | `combat_armor + armor training/talents` | `combatArmor` |
| armor hardiness | `30 + combat_armor_hardiness + training`, clamped 0–100 | `combatArmorHardiness` |

All combat stats then pass through `rescaleCombatStats()`: the first 20 points
cost 1 each, the next 20 cost 2 each, and so on ("diminishing returns").
`rescaleDamage()` applies `damage ^ 1.04`.

Resistances are not additive. `combatGetResist(type)` combines
`resists.all` and `resists[type]` multiplicatively:

```text
100 * (1 - (1 - all/100) * (1 - type/100))
```

then clamps to `resists_cap.all + resists_cap[type]`. Penetration combines
`resists_pen.all + resists_pen[type]` (straight cap 70). Damage increase uses
`inc_damage.all + inc_damage[type]` via `combatGetDamageIncrease`.

Consequences for requests:

- Send raw additive fields (`combat_*`, `resists`, `inc_damage`) in `player`.
- Send final computed values (`spellpower`, `resists.FIRE`, …) in `derived`.
  `derived` overrides the engine per field and bypasses the formula.
- Never send a final value in `player` if it already includes `all`, or it is
  aggregated twice.
- Equipment is not exposed. Weapon speed/range, shield block, and
  armor-subtype-dependent text still use placeholders.

## Birth descriptors and character identity

`data/birth/descriptors.lua` defines the base descriptor and the selection
steps: `world` → `race` → `subrace` → `class` → `subclass`. Races and classes
are separate `newBirthDescriptor` calls in `data/birth/races` and
`data/birth/classes`; DLC adds more to the same registry.

Important fields:

- `name` — display name, and the value stored in
  `player.descriptor.subrace` / `.subclass`. These are names, not IDs.
- `stats` — starting stat bonus.
- `inc_stats` — starting incremental stat bonus (post-cap).
- `talents` — auto-learned talents and starting raw levels.
- `talents_types` — `{known, mastery bonus}` pairs.
- `copy` — everything else applied at birth: `max_life`, `life_rating`,
  resists, `resolvers.equip`, inscriptions, resource ratings, flags such as
  `forbid_arcane`, and `no_auto_resists` / `no_auto_saves`.
- `descriptor_choices` — allowed race/class combinations and difficulty
  locks. Values include `allow`, `disallow`, `never`, `forbid`, `nolore`, and
  `allow-nochange`; `Birther.lua` is the reference for their exact meaning.
- `power_source` — arcane/nature/antimagic gating used by talents.

Some options have unlock requirements (`locked = function() ... end`) that
read profile state. A builder may choose to ignore unlocks, but it should be a
deliberate decision.

## Character sheet JSON

`PlayerDumpJSON.lua` is the closest thing to a canonical character export. It
emits `tome-json-char-1` with stats, resources, talents, inscriptions,
equipment, and derived values. te4.org vault pages are generated from this
format, which is why the vault parser can only recover a lossy subset.

Use it as the field-name reference when extending the API, but prefer live
engine values when accuracy matters.

- `derived.attack` / `derived.attack_ranged` are Accuracy / Ranged Accuracy
  (`player:combatAttack` / `player:combatAttackRanged`), not attack speed
  (`backend/lua/builder_state.lua:derived_context`,
  `class/interface/Combat.lua:combatAttack`,
  `frontend/src/features/sheet/helpers.ts:ATTACK_FIELDS`).
- Raw player attributes (`life_regen`, `healing_factor`, speeds, vision, resource
  regen) are edited through `CharacterDoc.overrides.player`; the replay applies
  them to the fake actor before reading the snapshot context, while
  `overrides.derived` only replaces final renderer accessor values
  (`backend/lua/builder_state.lua:build_snapshot`,
  `docs/builder-contract.md` §CharacterDoc).
- Effective life regeneration is
  `life_regen * clamp(healing_factor, 0, healing_factor_max or 2.5)`; the cap
  defaults to `2.5` when unset (`class/Actor.lua:regenLife`,
  `dialogs/CharacterSheet.lua`).
- Vault charsheets keep the English table headings but localise damage-type
  labels to the uploading player's game language; a missing alias drops the row
  and `derived_damage_value` then falls back to the `all` value
  (`backend/vault.py:_DAMAGE_ALIASES`,
  `backend/lua/tome_descriptions.lua:derived_damage_value`). Japanese 火炎/冷気
  /暗黒, Russian Огонь/Тьма/Молнии, and Korean 화염 were missing aliases.
- Vault `Offense: Mind`, `Offense: Damage Bonus`, and `Defense: Resistances`
  cells are final displayed values (already include the `all` row). The parser
  puts them in `derived`; recomputing from the legacy raw `player` tables would
  aggregate `all` twice (`backend/vault.py:parse_vault_html`, `API.md` §Derived
  scalar fields).
- `vaultToCharacterDoc` imports `base` stats/talents and stores `/vault`
  `derived` as `vaultDerived.anchor`; the sheet displays
  `anchor + (current snapshot - baseline)`, so imported powers/resists/damage
  start at the vault values instead of engine recomputations
  (`frontend/src/features/character/import/vault.ts:vaultToCharacterDoc`,
  `frontend/src/features/character/state/vault-derived.ts`).
- Primary stats can be genuinely fractional even though the game prints them as
  integers: `PlayerDumpJSON.lua` dumps raw `getStr()` values, and Dark Gifts
  raises curse power by a fractional `combatTalentScale` amount
  (`data/talents/cursed/cursed-aura.lua:curseBonusLevel`), which curse stat
  bonuses such as `getStrChange = level` inherit
  (`data/timed_effects/other.lua:CURSE_OF_CORPSES`). The parser truncates stats
  to match the sheet's `%d` display (`backend/vault.py:parse_vault_html`).
- Vault primary-stat cells read `current (base N)`. `base.stats` stays the
  current display/replay anchor; the parenthesised value is imported separately
  into `base.base_stats` and shown by the Talents stat rail
  (`backend/vault.py:_BASE_STAT_RE`,
  `frontend/src/features/talents/stats.ts:baseStatValue`).

## Renderer integration

The talent worker is a single Lua VM with one `game.player`. `apply_character`
in `backend/lua/tome_descriptions.lua` mutates that player and restores every
touched field on exit.

- 2026-12-01: `string.tformat` ignores surplus arguments and renders `%%` as a literal percent (`game/engines/default/engine/I18N.lua:84`; `game/modules/tome/data/talents/techniques/mobility.lua:198-202`).
- `server.py` validates and normalizes the whitelist.
- `worker.lua` forwards the character payload.
- `apply_character()` sets raw fields and `spoilers.character`.
- `player.getStat` and `player.combat*` use `derived` first, then engine
  computation, then a baseline.
- Cache keys include talent id, raw/effective level, mastery, `show_points`,
  `adept`, `character_name`, and the Python `context_key` hash of canonical
  `player`/`derived`.
  Any new field must be included in both the whitelist and the cache key.
- Restore touched fields on error paths too.

Some talent `info` closures read engine globals (`game.level`, `game.state`,
equipment). A new UI feature may need engine bootstrap changes in
`backend/lua/tip/`, not just more request fields.

## Builder-specific consequences

- The engine has `levelup()` but no level-down. Build the desired state
  directly; do not try to rewind `unused_*` counters.
- Spending is pool-based: `unused_stats`, `unused_talents`,
  `unused_generics`, `unused_talents_types`, `unused_prodigies`. For imported
  vault characters, assume zero unspent points; the sheet does not expose
  leftovers.
- Birth descriptors can auto-grant talents (`talents`), so selecting a class
  must seed those before the user spends points. Every actor also starts with
  `T_ATTACK = 1`, and some classes add mandatory talents (for example
  Solipsist starts with one point in Solipsism).
- `no_unlearn_last` is talent-level only and means "never refundable", not
  "cannot go below 1": `Actor:learnTalent` skips the refund tracker when the
  flag is set, so no point of that talent can be unlearned at any level
  (`game/modules/tome/class/Actor.lua:5131`); the UI tooltip calls it
  "This talent can alter the world in a permanent way; as such, you can never
  unlearn it once known." (`game/modules/tome/dialogs/LevelupDialog.lua:983`).
  The builder still permits refunds for planning; the flag only drives the
  informational mechanics copy.
  Heavy Armour Training and Solipsism both set it
  (`data/talents/techniques/combat-training.lua:43`,
  `data/talents/psionic/solipsism.lua:26`); there is no category-level flag.
- Mastery is an arbitrary additive bonus; the engine enforces no 0.2 cap.
  Common sources grant 0.1 or 0.2, which is where that UI convention comes
  from.
- Stats, talents, and masteries feed passive `temporary_value` state. After a
  change, recompute from the engine; never patch final `derived` values by
  hand.
- Antimagic is the `forbid_arcane` flag. Spell talents are blocked through
  `is_spell` / `power_source.arcane` checks, not a separate spell list.
- Category `learnTalentType` does not run `on_learn`; only talent definitions
  do (`game/engines/default/engine/interface/ActorTalents.lua:learnTalentType`).
- Adept is `T_ADEPT` under `uber/cunning`
  (`game/modules/tome/data/talents/uber/cun.lua:500`), so prodigy detection
  scans `uber/*`, not a `prodigies/*` tree.
- Some talent/prodigy descriptions iterate hash tables, so line order varies
  between processes (`T_EYE_OF_THE_TIGER` in
  `game/modules/tome/data/talents/uber/cun.lua:480`). Canonicalize descriptions
  before writing deterministic fixtures.
- `game/modules/tome/data/talents/misc/tutorial.lua` registers a `tutorial`
  pseudo-type with no `/` in its ID; exclude it from builder category IDs.
- DLC prodigies live under addon trees such as
  `game/addons/tome-orcs/tome-orcs/data/talents/uber`; scan the base and every
  installed addon, not only `game/modules/tome/data/talents/uber`.
- The worker's `json4lua` encoder serializes empty Lua maps as `[]`
  (`backend/lua/lib/json4lua`); normalize birth descriptor maps such as
  `stats`, `talents`, and `descriptorChoices` back to objects in Python.
- `unlockable_talents_types` entries are optional class trees; starting
  `talents_types` are not optional, but a tree that is both starting and
  quest/trainer-unlocked still counts as optional for the builder.
- Imported sheets are lossy and rarely include unused points, equipment, or
  training; treat them as a starting approximation, not a save-game replica.
  Vault category labels use `Type / Name`; `frontend/src/app/category-lookup.ts`
  maps them onto catalog IDs before `CharacterDoc` import.

## Known gaps a builder will hit

| Gap | Where to read |
| --- | --- |
| Equipment, egos, and item `wielder` stats | `class/Object.lua`, `data/general/objects/**`, `resolvers.lua` |
| Inscriptions and inscription slots | `resolvers.inscription`, `player.max_inscriptions` |
| Prodigies | `data/talents/uber/**`; level 25 and stat 50 minimum, one prodigy point each |
| Tinkers and steam | `tome-orcs` DLC; `ActorResource:defineResource` overload |
| Category points and unlocked trees | `learnTalentType`, birth `talents_types` |
| Training / escort mastery bonuses | `talents_mastery_bonus`, `all_talents_bonus_level` |
| Race/class unlock state | `descriptor_choices`, `locked` functions, profile |

## Common traps

1. `effective_level` is not `raw_level`; mastery and Adept sit between them.
2. `talents_types_mastery` stores a bonus (`1.3` mastery is stored as `0.3`).
3. `stats` is capped at 100 by default; `inc_stats` is applied after the cap.
4. Resistances combine multiplicatively and are capped; do not sum.
5. `derived` bypasses engine formulas; it is not an additional bonus layer.
6. `descriptor.subrace` / `subclass` are display names; DLC changes the set.
7. `unused_talents` and `unused_generics` are different pools; category points
   are a third pool (`unused_talents_types`).
8. Level-up rules are campaign-specific; Infinite Dungeon overrides them.
9. Talent `points` is a spend cap, not a display cap.
10. Loaded addons change talent IDs and categories; never hardcode a list.
11. Permanent actions are not ordinary talents: the Heart/Corrupted Heart add
    3 stat points plus one class and one generic point, Wyrm Bile adds one
    category point, and the elixirs/Orbs mutate pools or carrier stats. The
    replay ledger lives in `backend/lua/builder_state.lua`
    (`apply_permanent_action`, `_builder_pool_bonus`).
12. Preset bundles are rendered from the catalog plus one synthetic snapshot
    per preset (`backend/preset_service.py`). Early/mid/late replay level
    10/25/50 with all stats 10/50/100 (luck 50), so their derived powers and
    descriptions differ; Adept only changes the render option.

## Ground truth and testing

The engine is authoritative; the vault parser is best-effort.

- Golden vault accuracy: `backend/test_vault_golden.py` compares the `/vault`
  `player`, `derived`, and `base.stats` for real checked-in pages under
  `backend/fixtures/vault/golden/` against values scraped from the same HTML by
  a test-local parser. Refresh the pages with
  `python3 backend/tools/refresh_vault_goldens.py`; the URL index lives in
  `backend/vault_goldens.py`.
- Physical power is not always a vault row. When missing, the parser
  approximates it from Strength plus equipment `combat_dam`; the golden test
  allows that approximation as an extra value rather than treating it as
  displayed truth.
- Render with `POST /talents/{id}` and inspect `source_code` and `warnings`.
- Compare a computed value against the engine function, not against the vault
  sheet. The vault import loses equipment, talent bonuses, and some derived
  values.
- Smoke test after engine-facing changes:

```sh
python3 -m py_compile backend/server.py
python3 -m unittest discover -s backend -p 'test_*.py'
cd backend && ./start.sh
curl localhost:8000/health
curl -X POST localhost:8000/talents/T_FIRE_BREATH \
  -H 'Content-Type: application/json' \
  -d '{"mastery":1.3,"effective_level":0,"raw_level":0,
       "player":{"level":13,"str":19,"wil":39,"cun":22},
       "derived":{"spellpower":22,"mindpower":41,"mind_crit":4}}'
```

If you learn a non-obvious engine fact while building character features, add
one cited line here rather than leaving it in a chat or a commit message.

- Class evolutions are `uberTalent` entries with `is_class_evolution = "<subclass>"`
  (`game/modules/tome/data/talents/uber/*.lua`; Sun Paladin Fallen/Avatar of a
  Distant Sun, Archmage High Thaumaturgist, Orcs Technomancer); their granted
  trees belong only to that subclass.
- A quest/chats grant wrapped in `if p.descriptor.subclass == "X"` is not a
  generic option; drop it only when X already owns the category in birth data
  (e.g. `spell/storm` for Archmage in `data/quests/lightning-overload.lua`),
  otherwise keep it.
- Birth dolls: the Birther composes `"dolls_"..moddable_attachement_spots.."_"..
  (sexless and "all" / "female" / "male")` (`dialogs/Birther.lua`
  `resetAttachementSpots`) and the doll spot tables live in
  `data/gfx/shockbolt/attachements.lua`; class icons are
  `data/gfx/class-icons/<slug>.png` with `unknown_32_bg.png` fallback.
- Live actor layer order (shadow, base, lower body, upper body, then hands/quiver
  /weapon fronts) comes from `Actor:updateModdableTile`; equipment tiles resolve
  through `resolvers.moddable_tile`, so starter kits decide the doll's gear.
- Healing factor is a raw actor field (`Actor.lua` defaults it to `1`; Con adds
  a temporary `healing_factor` bonus in `onStatChange`). A vault sheet shows the
  final multiplier, so imports keep it in `CharacterDoc.base.healing_factor`
  instead of `derived`.
- Talent catalog display names come from `backend/talent_names.json`; ids in
  `categories[].talentIds` without a `talents[]` entry have no resolved name
  (249 of 2,094 in ToME 1.7.6) and are the "internal talents" the builder hides.
- `combatTalentScale(t, low, high, power)` interpolates with `power = 0.5` by
  default between implied levels 1 and 5 (`Combat.lua:1544-1560`), so the value
  is continuous in talent level; integer-level tooltips cannot distinguish
  `floor` from `round` where the fractional part stays below 0.5.
- `damDesc(actor, damtype, value)` is identity unless the actor is
  dazed/stunned/`invisible_damage_penalty` (`data/talents.lua:100`); on a bare
  description actor it does not scale the displayed value.
- The description harness stubs `rng.avg` to `(min + max) / 2` and logs an error
  (`backend/lua/tip/engine.lua:56-60`), so tooltips that use `rng.avg` (for
  example `getAnomalyDuration`, `data/talents/chronomancy/anomalies.lua:44`)
  render a deterministic stand-in, not the in-game random value.
- In-game category order is `ActorTalents.talents_types_def` insertion order and
  talent order is each type's `talents` array insertion order
  (`engine/interface/ActorTalents.lua` `newTalentType`/`newTalent`); the catalog
  must preserve that order rather than sorting by id or tier.
- ToME 2.0 content calls `self:getLife()` (`class/Actor.lua:1717`,
  `data/talents/techniques/battle-tactics.lua:122`) although `class/Actor.lua`
  defines only `getMaxLife`/`getMinLife`; the description harness supplies
  `Actor:getLife() return self.life` (`backend/lua/tip/engine.lua`).
- ToME 2.0 UI modules capture `core.renderer` at load time
  (`engine/ui/Base.lua:309`, loaded before `engine/renderer.lua` in the full
  engine's `engine/init.lua:23`); the standalone harness installs inert
  `core.renderer` and headless `core.game` stubs before requiring UI modules.
- ToME 2.0 DLC talent info calls map-effect queries during tooltip rendering
  (`game/addons/tome-ashes-urhrok/.../corruptions.lua:276`,
  `game.level.map:hasEffectType`); the headless harness supplies an inert
  callable `game.level.map` returning false/nil (`backend/lua/tip/engine.lua`).
