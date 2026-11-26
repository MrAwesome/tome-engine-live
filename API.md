# Character request schema

This is the canonical request schema for character-aware rendering:

- `POST /talents`
- `POST /talents/{id}`

Legacy `GET /talents/{id}?mastery=...` is documented in `README.md` and uses
the range renderer instead.

## Endpoints

### `POST /talents/{id}`

Renders one talent for a character context.

The body is a single character request without a `talents` array:

```json
{
  "mastery": 1.3,
  "effective_level": 6.5,
  "raw_level": 5,
  "player": {},
  "derived": {}
}
```

Response: the rendered talent object, same shape as `GET /talents/{id}`, plus
`mastery`, `effective_level`, and `raw_level`.

### `POST /talents`

Renders one or more talents for a shared character context.

```json
{
  "player": {},
  "derived": {},
  "talents": [
    {"id": "T_FLAME", "mastery": 1.3, "effective_level": 6.5, "raw_level": 5}
  ]
}
```

Response:

```json
{
  "results": [
    {"id": "T_FLAME", "ok": true, "talent": {"...": "..."}},
    {"id": "T_NOPE", "ok": false, "error": "unknown talent: T_NOPE"}
  ]
}
```

A valid batch request returns HTTP `200` even when individual talents fail.

## Common rules

- Request body must be a JSON object.
- Maximum body size: 1 MiB (`1,048,576` bytes).
- Maximum batch size: 200 talent entries.
- Unknown fields are rejected with `400`. The error names the offending fields.
- Numeric fields must be finite JSON numbers. Booleans and numeric strings are
  rejected.
- `player` and `derived` are optional and default to `{}`.
- `player` and `derived` keys may be nested or dotted. Dotted keys support
  exactly one dot:
  - `"resists": {"FIRE": 26}`
  - `"resists.FIRE": 26`
  - `"descriptor.subclass": "Wyrmic"`
- A dotted key and its nested equivalent may be combined, but the same leaf
  field must not be set twice.
- Talent IDs are case-insensitive; the backend uppercases them.

## Top-level request fields

| Field | Type | Applies to | Meaning |
| --- | --- | --- | --- |
| `player` | object | both | Raw `game.player` fields. See below. |
| `derived` | object | both | Final accessor outputs. See below. |
| `talents` | array | `POST /talents` only | Required, non-empty, max 200 entries. |
| `mastery` | number | both | Default talent mastery. Greater than `0`, at most `10`. Default `1.0`. |
| `effective_level` | number | both | Default effective talent level. `0` to `1000`. |
| `raw_level` | number | both | Default raw talent points. `0` to `1000`. |

For `POST /talents`, `mastery`, `effective_level`, and `raw_level` at the top
level are defaults for entries that omit them. Each `talents[]` entry overrides
its own value.

For `POST /talents/{id}`, the same fields apply directly to the path talent.

## Talent entry schema

Used by each item in `talents[]` for `POST /talents`. For
`POST /talents/{id}`, the path supplies the ID and the top-level fields supply
the rest.

| Field | Type | Required | Meaning |
| --- | --- | --- | --- |
| `id` | string | yes, unless `talent` used | Talent ID, e.g. `T_FLAME`. |
| `talent` | string | alias for `id` | Alternate spelling accepted. |
| `mastery` | number | no | Category mastery. Default from request, then `1.0`. |
| `effective_level` | number | no | Post-mastery/post-Adept level used by `getTalentLevel()`. |
| `raw_level` | number | no | Raw points used by `getTalentLevelRaw()` and `player.talents[id]`. |

Level resolution:

1. If both `effective_level` and `raw_level` are omitted:
   - `effective_level = 1.0`
   - `raw_level = effective_level / mastery`
2. If only `raw_level` is supplied:
   - `effective_level = raw_level * mastery`
3. If only `effective_level` is supplied:
   - `raw_level = effective_level / mastery`

For exact results when Adept or equipment level bonuses are present, send both
levels from the character sheet. `effective_level` is the primary value; it is
returned as-is from `getTalentLevel()`.

## `player` object

Raw ToME actor fields. Values here are inputs to the engine formulas. They are
not final displayed values unless noted.

All fields are optional. Omitted fields keep the renderer or engine baseline.

### Primary stat aliases

| Field | Type | Notes |
| --- | --- | --- |
| `str` | number | Convenience alias for `stats.str`. |
| `dex` | number | Convenience alias for `stats.dex`. |
| `mag` | number | Convenience alias for `stats.mag`. |
| `wil` | number | Convenience alias for `stats.wil`. |
| `cun` | number | Convenience alias for `stats.cun`. |
| `con` | number | Convenience alias for `stats.con`. |
| `lck` | number | Convenience alias for `stats.lck`. |

Prefer either the top-level aliases or `stats`, not both.

### Character scalar fields

| Fields | Type | Notes |
| --- | --- | --- |
| `level`, `life`, `max_life`, `life_regen` | number | Character state. |
| `global_speed`, `movement_speed` | number | Speed multipliers. |
| `size_category`, `rank` | number | Actor size/rank. |
| `sight`, `lite`, `infravision` | number | Vision. |
| `stealth`, `see_stealth`, `invisible`, `see_invisible`, `esp_range` | number | Stealth/vision fields. |
| `healing_factor`, `healing_factor_max` | number | Healing modifiers. |
| `forbid_arcane` | boolean | Antimagic flag. |
| `type`, `subtype` | string | Actor type/subtype strings. |

### Combat scalar fields

| Fields | Type | Notes |
| --- | --- | --- |
| `combat_physspeed`, `combat_spellspeed`, `combat_mindspeed` | number | Speed multipliers. `1.0` = normal. |
| `combat_physcrit`, `combat_spellcrit`, `combat_mindcrit` | number | Raw additive crit bonuses, not final crit chance. |
| `combat_atk`, `combat_atk_ranged` | number | Raw accuracy bonuses. |
| `combat_apr`, `combat_dam`, `combat_damrange` | number | Raw attack/damage fields. |
| `combat_def`, `combat_def_ranged` | number | Raw defense bonuses. |
| `combat_armor`, `combat_armor_hardiness` | number | Raw armour fields. |
| `combat_physresist`, `combat_spellresist`, `combat_mentalresist` | number | Raw save bonuses, not final saves. |
| `combat_spellpower`, `combat_mindpower` | number | Raw additive power fields. Use `derived.spellpower` / `derived.mindpower` for final values. |
| `combat_generic_power`, `combat_generic_crit` | number | Generic additive bonuses. |
| `combat_spell_friendlyfire`, `combat_crit_reduction` | number | Raw combat modifiers. |
| `fatigue`, `min_fatigue` | number | Fatigue fields. |
| `spell_cooldown_reduction` | number | Cooldown reduction. |

### Resource fields

Each resource accepts a current and maximum value:

| Resource | Fields |
| --- | --- |
| Mana | `mana`, `max_mana` |
| Stamina | `stamina`, `max_stamina` |
| Equilibrium | `equilibrium`, `max_equilibrium` |
| Vim | `vim`, `max_vim` |
| Positive energy | `positive`, `max_positive` |
| Negative energy | `negative`, `max_negative` |
| Hate | `hate`, `max_hate` |
| Paradox | `paradox`, `max_paradox` |
| Psi | `psi`, `max_psi` |
| Feedback | `feedback`, `max_feedback` |
| Insanity | `insanity`, `max_insanity` |
| Steam | `steam`, `max_steam` |
| Souls | `soul`, `max_soul` |
| Air | `air`, `max_air` |
| Fortress energy | `fortress_energy`, `max_fortress_energy` |

All are numbers.

### `player.stats` and `player.inc_stats`

| Table | Keys | Values |
| --- | --- | --- |
| `stats` | `str`, `dex`, `mag`, `wil`, `cun`, `con`, `lck` | number |
| `inc_stats` | same keys | number |

`stats` is the effective stat value used by `getStat()`. `inc_stats` is the
separate ToME incremental stat field.

### Damage-map fields

These fields are objects mapping damage kinds to numbers.

| Field | Meaning |
| --- | --- |
| `resists` | Raw resistance table. Combined by the engine with `resists.all`. |
| `resists_cap` | Resistance caps. |
| `resists_pen` | Raw resistance penetration. |
| `inc_damage` | Raw damage increase. |
| `damage_affinity` | Raw damage affinity. |
| `flat_damage_armor` | Raw flat damage reduction. |

Allowed damage-map keys are `all` or one of:

```text
PHYSICAL ARCANE FIRE COLD LIGHTNING ACID
NATURE BLIGHT LIGHT DARKNESS MIND TEMPORAL
```

Keys are case-insensitive and normalised to the forms above; `all` is always
lowercase. Values are numbers.

### `player.descriptor`

| Field | Type |
| --- | --- |
| `subclass` | string |
| `subrace` | string |
| `class_evolution` | string |
| `world` | string |
| `difficulty` | string |
| `permadeath` | string |
| `sex` | string |

## `derived` object

Final accessor outputs. Values here override engine computation from `player`.
All fields are optional.

Precedence per field:

1. `derived` value, if supplied.
2. Engine computation from raw `player` fields.
3. Baseline default.

### Derived scalar fields

| Group | Fields |
| --- | --- |
| Powers | `spellpower`, `mindpower`, `physicalpower`, `steampower` |
| Accuracy | `attack`, `attack_ranged` |
| Crit chance | `spell_crit`, `mind_crit`, `physical_crit` |
| Saves | `physical_save`, `spell_save`, `mental_save` |
| Defense | `armor`, `armor_hardiness`, `defense`, `ranged_defense`, `fatigue` |
| Shield block | `shield_block` |
| Resources | `mana`, `max_mana`, `stamina`, `max_stamina`, `equilibrium`, `max_equilibrium`, `vim`, `max_vim`, `positive`, `max_positive`, `negative`, `max_negative`, `hate`, `max_hate`, `paradox`, `max_paradox`, `psi`, `max_psi`, `feedback`, `max_feedback`, `insanity`, `max_insanity`, `steam`, `max_steam`, `soul`, `max_soul` |

All are numbers. These are final values, not additive bonuses.

Do not put final values in the corresponding raw `player` fields. For example:

- final spellpower belongs in `derived.spellpower`, not
  `player.combat_spellpower`
- final fire resistance belongs in `derived.resists.FIRE`, not
  `player.resists.FIRE` together with `player.resists.all`
- final fire damage bonus belongs in `derived.damage_increase.FIRE`, not
  `player.inc_damage.FIRE` together with `player.inc_damage.all`

### Derived damage-map fields

| Field | Meaning |
| --- | --- |
| `resists` | Final effective resistance per damage type, after `all` and caps. |
| `resist_pen` | Final effective resistance penetration. |
| `damage_increase` | Final effective damage increase. |
| `damage_affinity` | Final effective damage affinity. |

Allowed keys and value types are the same as the raw damage maps. For a
non-`all` kind that is absent, the `all` value is used as fallback.

## Response shapes

### Single talent

`POST /talents/{id}` returns the same fields as `GET /talents/{id}`:

| Field | Type | Notes |
| --- | --- | --- |
| `id` | string | Talent ID. |
| `name` | string | Display name. |
| `description` | string | HTML description. |
| `type` | array | `[category, tier]`. |
| `mode` | string | `activated`, `sustained`, or `passive`. |
| `points` | number | Maximum talent points. |
| `mastery` | number | Resolved mastery. |
| `effective_level` | number | Present for character requests. |
| `raw_level` | number | Present for character requests. |
| `range` | string | Present for non-passive talents. |
| `cooldown` | number | Present when the talent has a cooldown. |
| `cost` | string | Present when the talent has resource costs. |
| `use_speed` | string | Present for non-passive talents. Character mode includes the percentage. |
| `require` | array | Requirement descriptions. |
| `multi_require` | boolean | Present when requirements vary by level. |
| `image` | string | Talent image path. |
| `source_code` | array | `[source file, line]` when discoverable. |
| `dlc` | string | DLC name when applicable. |
| `generated_ms` | number | Original render time; cached responses keep the cached value. |
| `warnings` | array | Render warnings. |

`generated_ms` is not recomputed for cache hits.

### Batch results

Each `results[]` entry is one of:

```json
{"id": "T_FLAME", "ok": true, "talent": {"...": "..."}}
```

```json
{"id": "T_NOPE", "ok": false, "error": "unknown talent: T_NOPE"}
```

## Errors and status codes

| Status | Cause |
| --- | --- |
| `400` | Invalid JSON, body not an object, unknown field, wrong type, bad damage type, invalid level/mastery, empty `talents`. |
| `404` | `POST /talents/{id}` named an unknown talent. |
| `413` | Body over 1 MiB or more than 200 batch talents. |
| `504` | Lua worker timed out. |
| `503` | Worker or renderer failure. |

Batch item failures do not change the HTTP status; inspect each `ok` field.

## Complete example

```json
{
  "player": {
    "level": 13,
    "life": 436,
    "max_life": 436,
    "str": 19,
    "dex": 13,
    "mag": 20,
    "wil": 39,
    "cun": 22,
    "con": 12,
    "healing_factor": 1.0191526171258,
    "size_category": 4,
    "combat_physspeed": 1.0,
    "combat_spellspeed": 1.0,
    "combat_mindspeed": 1.0,
    "resists.all": 3,
    "resists.FIRE": 26,
    "resists_cap.all": 70,
    "resists_cap.FIRE": 70,
    "resists_pen.FIRE": 5,
    "inc_damage.FIRE": 21,
    "descriptor": {"subclass": "Wyrmic", "subrace": "Doomelf"}
  },
  "derived": {
    "spellpower": 22,
    "mindpower": 41,
    "physicalpower": 37,
    "spell_crit": 7,
    "mind_crit": 4,
    "physical_crit": 11,
    "attack": 41,
    "physical_save": 21,
    "spell_save": 23,
    "mental_save": 23,
    "armor": 69.199896014275,
    "armor_hardiness": 87.903125182002,
    "defense": 5,
    "ranged_defense": 5,
    "resists": {"all": 3, "FIRE": 26},
    "resist_pen": {"FIRE": 5},
    "damage_increase": {"FIRE": 21}
  },
  "talents": [
    {
      "id": "T_FIRE_BREATH",
      "mastery": 1.3,
      "effective_level": 0,
      "raw_level": 0
    }
  ]
}
```

## Equipment

Equipment is not part of the schema yet. Weapon speed, weapon range, shield
block, and armour-subtype-dependent talent text use renderer placeholders. Do
not pass equipment fields; they are rejected as unknown.
