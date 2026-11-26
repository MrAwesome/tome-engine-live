# tome-engine-live

A small REST API that keeps the ToME engine loaded in a LuaJIT worker and
renders talent descriptions on demand.

## Codespace setup

From this checkout on the host:

```sh
scripts/init-codespace.sh
```

The script finds or creates a Codespace for this repository, uploads
`~/te4-plus-dlc.tar.zstd`, and extracts it into `~/t-engine4` in the Codespace.
The default machine is `standardLinux32gb` (4 cores, 16 GB); override the
defaults with `CODESPACE`, `MACHINE`, `TARBALL`, or `REPO`.

Then inside the Codespace:

```sh
cd /workspaces/tome-engine-live/backend
./start.sh
```

`start.sh` installs LuaJIT and LPeg if needed, then runs the API on
`0.0.0.0:8000`. Make the port public if you want to call it from outside the
Codespace:

```sh
gh codespace ports visibility 8000:public -c "$CODESPACE_NAME"
```

## API

Full character request schema: [`API.md`](API.md).

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/health` | Worker status, talent count, cache stats, uptime |
| `GET` | `/talents` | Talent index; accepts `q`, `type`, `limit`, `offset` |
| `GET` | `/talents/{id}` | Full rendered description; accepts `mastery` |
| `POST` | `/talents/{id}` | Render for a concrete character context |
| `POST` | `/talents` | Batch render for one character context |
| `GET` | `/categories` | Talent category names |

Examples:

```sh
curl localhost:8000/talents/T_FLAME?mastery=1.3
curl 'localhost:8000/talents?q=fire&limit=10'
curl 'localhost:8000/talents?type=spell/fire'
```

`mastery` defaults to `1.3`; valid values are `0.8`, `1.0`, `1.1`, `1.2`,
`1.3`, and `1.5`. Rendered descriptions are cached in the Lua worker after the
first request.

### Character-aware rendering

`POST /talents/{id}` takes a character context and renders one exact variant
instead of the usual `1-5` talent-level ranges:

```json
{
  "mastery": 1.3,
  "effective_level": 5,
  "raw_level": 5,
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
    "combat_physspeed": 1.0,
    "combat_spellspeed": 1.0,
    "combat_mindspeed": 1.0,
    "resists": {"all": 3, "FIRE": 26},
    "resists_cap": {"all": 70, "FIRE": 70},
    "resists_pen": {"FIRE": 5},
    "inc_damage": {"FIRE": 21},
    "healing_factor": 1.019,
    "size_category": 4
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
    "armor": 69.2,
    "armor_hardiness": 87.9,
    "defense": 5,
    "ranged_defense": 5,
    "damage_increase": {"FIRE": 21}
  }
}
```

`player` holds raw `game.player` fields. `derived` holds final accessor
outputs: values that already include stats, talents, equipment, caps, and
aggregation. `derived` takes precedence per field; otherwise the engine
computes from `player`; otherwise baseline defaults are used. Do not put
final values such as `resists.FIRE` in `player` if they already include
`resists.all`, or they will be counted twice.

`effective_level` is the post-mastery/post-Adept level used by
`getTalentLevel()`. `raw_level` is the points shown as `N/5`; send it when
available. If only one is supplied, the other is synthesized. `mastery`
defaults to `1.0` in character mode.

Keys in `player` and `derived` may be nested or dotted, e.g.
`"resists": {"FIRE": 26}` or `"resists.FIRE": 26`. Unknown fields are rejected
with `400`. Values are numbers (booleans only for `forbid_arcane`).

Batch requests share one character context and return one result per talent:

```json
{
  "player": {"level": 13, "str": 19, "mag": 20},
  "derived": {"spellpower": 22},
  "talents": [
    {"id": "T_FLAME", "mastery": 1.3, "effective_level": 5, "raw_level": 5},
    {"id": "T_FIRE_BREATH", "mastery": 1.3, "effective_level": 0, "raw_level": 0}
  ]
}
```

```json
{"results": [{"id": "T_FLAME", "ok": true, "talent": {"...": "..."}},
             {"id": "T_NOPE", "ok": false, "error": "unknown talent: T_NOPE"}]}
```

Equipment is deferred. Talents that depend on weapon speed, weapon range, or
shield block still use placeholder/default equipment, so those numbers can be
approximate. See `PARALLELISM.md` for the planned worker-pool model.

## Architecture

- `backend/server.py` — stdlib Python HTTP server, CORS, request validation.
- `backend/lua/worker.lua` — hot LuaJIT process; JSON-lines protocol over stdin/stdout.
- `backend/lua/tome_descriptions.lua` — on-demand talent renderer derived from
  [tometips](https://github.com/tometips/tometips)' `talent_spoilers.lua`.
- `backend/lua/tip/` — ToME engine bootstrap copied from tometips.
- `backend/talent_names.json` — generated English/localized talent-name → id map.
- `backend/generate_talent_names.py` — regenerates that map from the local ToME
  source tree (via `backend/lua/talent_name_map.lua`).
- `backend/.runtime/` — generated symlink tree pointing at `~/t-engine4`; ignored by git.

At startup the server discovers the ToME version and installed DLC from the
source tree, builds `backend/.runtime`, starts LuaJIT once, and waits for the
`READY` marker. The first description for a given talent/mastery takes roughly
2 ms; cached lookups are sub-millisecond plus HTTP overhead.

The Python HTTP layer does not need any third-party packages. The Lua worker
needs `luajit` and `lpeg`.

Regenerate the talent-name map after changing the ToME source tree or addons:

```sh
TOME_ROOT=~/t-engine4 python3 backend/generate_talent_names.py
```

It includes the 1,845 talents exposed by the API index (the same set returned by
`/talents`) and the four translated locales shipped with the engine
(`ja_JP`, `ko_KR`, `zh_hans`, `zh_hant`). Duplicate names map to arrays of ids.

### Talent name map

`backend/talent_names.json` is a generated UTF-8 JSON lookup table. It is not
served by the HTTP API; it is an offline index for resolving talent names back
to canonical ids.

Top-level fields:

- `version` — ToME version the map was generated from, e.g. `"1.7.6"`.
- `languages` — locale keys present in the map, always starting with `"en"`
  followed by the translated locales in sorted order.
- `talent_count` — number of talents in `talents` and in the public API index.
- `addons` — DLC/addon keys included, in `versions.lua` load order.
- `talents` — id → talent record.
- `names` — language → name → array of ids.

Example:

```json
{
  "version": "1.7.6",
  "languages": ["en", "ja_JP", "ko_KR", "zh_hans", "zh_hant"],
  "talent_count": 1845,
  "addons": ["ashes-urhrok-1.1.4", "..."],
  "talents": {
    "T_FLAME": {
      "name": "Flame",
      "translations": {
        "ja_JP": "フレイム",
        "ko_KR": "불꽃",
        "zh_hans": "火球术",
        "zh_hant": "火球術"
      }
    }
  },
  "names": {
    "en": {"Frenzy": ["T_DREM_FRENZY", "T_FRENZY"]},
    "zh_hans": {"狂热": ["T_DREM_FRENZY", "T_FRENZY"]}
  }
}
```

Talent records:

- `name` — English display name with engine color markup removed.
- `raw_name` — only present when `name` differs from the engine string, e.g.
  evolution talents that stored `#LIGHT_STEEL_BLUE#...` and a suffix.
- `translations` — locale → localized display name. Only active translations
  from the loaded locale files are included. Missing or empty translations are
  omitted rather than replaced with English.

Name index behavior:

- Every value is a sorted array, even when only one talent has that name.
- Duplicate names are expected. Examples include `Frenzy` → `T_DREM_FRENZY` and
  `T_FRENZY`, summon/turret variants, and old talent versions.
- Names are exact and case-sensitive. There is no normalization, fuzzy
  matching, or substring lookup.
- `names.en` covers every talent in `talents`.
- Non-English maps contain only talents with an actual translation in that
  locale, so their coverage is smaller. Some locales intentionally leave text
  untranslated inside `--[==[ ... ]==]` comments; those entries are ignored.
- Evolution talents are indexed both with and without their suffix, e.g.
  `High Thaumaturgist` and `High Thaumaturgist (Class Evolution)`, and the same
  applies to the localized suffix.

Generation details:

- Scope matches the API index: hidden `hide="always"` talents, inscription level
  variants, and other filtered entries from `shouldSkipTalent` are excluded.
- Locale files load in engine order: engine locale, ToME module locale, then
  each DLC in `versions.lua` order.
- Lookup follows `engine/I18N.lua`: the `"talent name"` tag wins, with the
  untagged `nil` fallback used when no tagged translation exists.
- Output is deterministic (keys sorted, arrays sorted). Re-running against the
  same source tree produces an identical file.

## Licensing

The copied ToME/tometips Lua code is GPLv3; see
`backend/lua/TOMETIPS-GPLv3.md`. JSON4Lua is MIT; see
`backend/lua/lib/json4lua/LICENSE.txt`. The rest of this repository remains
under its existing MIT license.
