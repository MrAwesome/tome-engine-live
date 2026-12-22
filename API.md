# Character request schema

This is the canonical request schema for character-aware rendering:

- `POST /talents`
- `POST /talents/{id}`

Legacy `GET /talents/{id}?mastery=...` is documented in `README.md` and uses
the range renderer instead.

Engine background for builders (talent levels, mastery, level-up points,
birth descriptors, derived-stat formulas) is in
[`docs/character-model.md`](docs/character-model.md).

The vault import endpoints (`GET /vault?url=...` and `POST /vault`) return
`player` and `derived` objects in exactly this schema. See
[Character vault import](#character-vault-import).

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

### Character vault import

`GET /vault?url=...` and `POST /vault` fetch and parse a public te4.org
character vault entry. The result is a character context for the talent API,
not a rendered talent response.

`POST /vault` body:

```json
{
  "url": "https://te4.org/characters/369201/tome/557d72bc-495b-40d3-99df-549c70d55a15"
}
```

`GET /vault?url=https%3A%2F%2Fte4.org%2F...` accepts the same URL as a query
parameter. Exactly one `url` parameter is allowed.

Response:

```json
{
  "url": "https://te4.org/characters/369201/tome/557d72bc-495b-40d3-99df-549c70d55a15",
  "character": {
    "level": 13,
    "size_category": 4,
    "race": "Doomelf",
    "class": "Wyrmic",
    "campaign": "Maj'Eyal",
    "difficulty": "Insane",
    "permadeath": "Roguelike",
    "sex": "Female",
    "game": "Tales of Maj'Eyal: Age of Ascendancy 1.7.6",
    "game_version": "1.7.6",
    "mode": "Insane Roguelike"
  },
  "addons": ["Test Addon 1.2.3"],
  "talents": [
    {
      "name": "Fire Breath",
      "id": "T_FIRE_BREATH",
      "ids": ["T_FIRE_BREATH"],
      "category": "Wild-gift / Fire drake aspect",
      "section": "Class Talents",
      "source": "class",
      "raw_level": 2,
      "effective_level": 2.0,
      "mastery": 1.3
    },
    {
      "name": "Stunning Blow",
      "id": null,
      "ids": ["T_STUNNING_BLOW", "T_STUNNING_BLOW_ASSAULT"],
      "category": "Technique / Two-handed assault",
      "section": "Class Talents",
      "source": "class",
      "raw_level": 0,
      "effective_level": 0.0,
      "mastery": 1.3
    }
  ],
  "talent_categories": [
    {
      "name": "Wild-gift / Fire drake aspect",
      "section": "Class Talents",
      "source": "class",
      "mastery": 1.3
    }
  ],
  "player": {
    "level": 13,
    "size_category": 4,
    "descriptor": {
      "world": "Maj'Eyal",
      "difficulty": "Insane",
      "permadeath": "Roguelike",
      "sex": "Female",
      "subrace": "Doomelf",
      "subclass": "Wyrmic"
    },
    "stats": {"str": 19, "dex": 13, "mag": 20, "wil": 39, "cun": 22, "con": 12},
    "life": 436,
    "max_life": 436,
    "combat_dam": 12,
    "resists": {"all": 3, "FIRE": 26},
    "resists_cap": {"all": 70, "FIRE": 70},
    "inc_damage": {"FIRE": 21}
  },
  "derived": {
    "physicalpower": 25,
    "spellpower": 22,
    "mindpower": 41,
    "spell_crit": 7,
    "mind_crit": 4,
    "attack": 41,
    "physical_crit": 11,
    "armor": 69.199896014275,
    "armor_hardiness": 87.903125182002,
    "defense": 5,
    "ranged_defense": 5,
    "fatigue": 23,
    "physical_save": 21,
    "spell_save": 23,
    "mental_save": 23,
    "resists": {"all": 3, "FIRE": 26},
    "resist_pen": {"FIRE": 5},
    "damage_increase": {"FIRE": 21}
  },
  "warnings": []
}
```

`player` and `derived` can be passed directly to `POST /talents` or
`POST /talents/{id}`.

`talents` lists the character's class and generic talents with parsed
`raw_level` (the `x/5` points value), `effective_level` (from the tooltip), and
the category `mastery`. Names are resolved against the generated
`backend/talent_names.json`. `ids` contains every candidate ID (duplicates
preserved). `id` is set only when exactly one candidate exists; ambiguous or
unknown names leave it `null` (and unknown names have an empty `ids` array).
`talent_categories` lists each category row, including categories with no
talents.

#### Vault rules and limitations

- Only `https://te4.org/characters/<user>/tome/<uuid>` URLs are accepted.
  Credentials, non-default ports, query strings, fragments, and
  percent-encoded paths are rejected.
- Redirects are followed only when they point at another valid te4.org
  character URL. Responses are size-limited and time-limited.
- The vault page is parsed as HTML, never executed. Values are parsed as
  finite numbers; invalid or unknown values become `warnings` entries.
- Unknown addon resources, damage types, or sheet sections are ignored so the
  import still produces a valid talent request. Talent names are matched
  case-insensitively after NFKC/whitespace normalization; there is no fuzzy
  matching.
- The talent list is best-effort. Malformed talent rows are skipped and
  reported in `warnings`; a sheet with no talent rows still returns empty
  `talents` and `talent_categories` arrays.
- The parsed page is what te4.org displays. Some final values are available
  only as `derived` values (for example armour, saves, crit chance, and
  resistances). Raw `player` fields are populated when the sheet exposes the
  corresponding input, such as stats, life, resources, speeds, and size.
- `player.healing_factor` is also copied to `base.healing_factor` so the
  builder replay and later talent descriptions keep the imported healing
  multiplier. It stays a raw actor field rather than a derived value.
- `base.stats` keeps the imported current primary stats; the parenthesised
  `(base N)` values from the same cells are copied to `base.base_stats` for
  display only.
- `icon_layers` lists the vault `div.chardoll` images in display order,
  translated to local `/images/gfx-*` paths; absolute te4.org URLs and unsafe
  paths are dropped.
- Equipped-item physical power is imported as raw `player.combat_dam`.
  `derived.physicalpower` is then approximated from effective Strength plus
  that gear value using ToME's combat-stat rescaling. Training and talent
  physical-power bonuses are not included yet.
- Other equipment stats are not imported. Weapon-speed, weapon-range,
  shield-block, and equipment-dependent talent text still use renderer
  placeholders.

| Status | Cause |
| --- | --- |
| `400` | Missing/invalid `url`, unknown request field, or unsafe URL. |
| `404` | te4.org reports the vault entry as missing. |
| `413` | The vault page is larger than 4 MiB. |
| `502` | te4.org returned a non-HTML response, an unexpected status, or a page without a character sheet. |
| `504` | Fetching the vault page timed out. |

## Common rules

- Request body must be a JSON object.
- Maximum body size: 1 MiB (`1,048,576` bytes).
- Maximum batch size: 200 talent entries.
- Unknown fields are rejected with `400`. The error names the offending fields.
- Numeric fields must be finite JSON numbers. Booleans and numeric strings are
  rejected.
- Numeric values forwarded to the engine are limited to `+/-1,000,000,000`.
  `player.level` is limited to `0`–`1000`.
- Text fields are limited to 100 characters and may not contain control
  characters. Talent IDs are limited to 64 characters.
- JSON bodies nested too deeply are rejected with `400` instead of risking a
  parser recursion failure.
- `GET /talents` accepts `q` and `type` up to 100 characters, `offset` from `0`
  to `1,000,000`, and `limit` from `0` to `1000`.
- `GET /talents/{id}` accepts a numeric `mastery` greater than `0` and at most
  `10`; the legacy renderer still only serves its fixed mastery set.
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
| `show_points` | boolean | both | Character mode only. Render descriptions for talent levels 1–5 instead of one fixed level. Default `false`. |
| `adept` | boolean | both | Character mode only. Apply the Adept prodigy: `+1.5` raw talent levels (`all_talents_bonus_level`). Default `false`. |
| `character_name` | string | both | Character mode only. Display name used in the `show_points` tooltip. Defaults to “current character”. |

For `POST /talents`, `mastery`, `effective_level`, and `raw_level` at the top
level are defaults for entries that omit them. Each `talents[]` entry overrides
its own value.

With `show_points: true`, the character stats and powers stay fixed while the
talent level varies from 1 to 5. Differing values are returned as
`span.talent-point` elements inside an `acronym.talent-points`, one class per
point level (`talent-point-1` … `talent-point-5`); its `title` describes the
talent levels and mastery used, plus the `character_name` when supplied.

`adept: true` adds `1.5 * mastery` to the resolved effective level and sets
`player.all_talents_bonus_level` for referenced talents. When `effective_level`
is supplied it is treated as authoritative; the UI includes the Adept bonus in
that value itself.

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
| `mana_regen`, `stamina_regen`, `psi_regen`, `equilibrium_regen`, `vim_regen`, `positive_regen`, `negative_regen`, `hate_regen`, `paradox_regen`, `soul_regen`, `steam_regen`, `insanity_regen`, `air_regen` | number | Per-turn resource regeneration. |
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
| `show_points` | boolean | Present when the description uses the 1–5 point display. |
| `adept` | boolean | Present when the Adept prodigy is applied. |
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
| `400` | Invalid JSON, body not an object, unknown field, wrong type, bad damage type, invalid level/mastery, empty `talents`, or a value outside the documented bounds. |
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
