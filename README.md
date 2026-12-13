# tome-engine-live

A small REST API that keeps the ToME engine loaded in a LuaJIT worker and
renders talent descriptions on demand.

## Documentation

- [`API.md`](API.md) — canonical character request schema.
- [`docs/character-model.md`](docs/character-model.md) — engine map for
  character building: talents, mastery, level-up points, derived stats.
- [`docs/parallelism.md`](docs/parallelism.md) — planned worker pool and
  per-request state rules.
- [`docs/player-characters-api.md`](docs/player-characters-api.md) — te4.org
  character listing service.
- [`docs/builder-plan.md`](docs/builder-plan.md) — character builder plan:
  scope, architecture, API additions, milestones, parallel workstreams.
- [`docs/builder-contract.md`](docs/builder-contract.md) — frozen builder
  schemas and fixtures.
- [`docs/builder-tasks.md`](docs/builder-tasks.md) — parallel task board.
- [`docs/builder-orchestrator.md`](docs/builder-orchestrator.md) — OpenCode
  orchestrator playbook.
- [`docs/interesting-statistics.md`](docs/interesting-statistics.md) —
  generated ToME content/mastery statistics.
- [`docs/deployment.md`](docs/deployment.md) — VPS, GitHub Pages, and
  self-contained backend image topologies.
- [`docs/hosting-todo.md`](docs/hosting-todo.md) — phased hosting and
  distribution todo, starting with a northern-hemisphere test deployment.

## VPS deployment

The live site runs on `vpn2.gleesus.net` under `/srv/tome-live`. Constants live
in the gitignored `.env` (copy `.env.example` if setting up a new checkout):

| Setting | Default | Purpose |
| --- | --- | --- |
| `VPS_HOST` / `VPS_SSH_USER` | `vpn2.gleesus.net` / `glenn` | SSH target |
| `VPS_DIR` | `/srv/tome-live` | Remote checkout, compose project, and ToME tree |
| `BIND_ADDR` | `10.9.0.1` | WireGuard address Docker publishes on |
| `ALLOW_CIDR` | `10.9.0.0/24` | UFW source range allowed to reach the ports |
| `FRONTEND_PORT` | `6969` | Static frontend (nginx container) |
| `BACKEND_PORT` | `6970` | API and doll images (Python container) |
| `TOME_TARBALL` | `~/te4-plus-dlc.tar.zstd` | Source uploaded by the one-time setup |

Provision the VPS once:

```sh
scripts/setup-vps.sh
```

The script copies the checkout, uploads and extracts the ToME tarball into
`/srv/tome-live/t-engine4` if it is missing, generates the backend doll images,
installs Docker Compose v2 when absent, adds UFW rules for the two ports, builds
both images, and waits for `/health` and `/healthz`. Use `--skip-tome`,
`--skip-images`, `--skip-firewall`, `--no-start`, or `--dry-run` as needed.
The uploaded tarball is removed after extraction unless `KEEP_TARBALL=1`.

Mirror the working tree (including uncommitted and untracked source), rebuild
both images, and restart the stack:

```sh
scripts/sync-vps.sh
```

`sync-vps.sh` preserves the remote ToME tree, doll images, and `.env`; it uses
`rsync --delete` for the source checkout. Use `--no-build`, `--no-restart`, or
`--dry-run` to change what it does. The site is then:

- frontend: <http://10.9.0.1:6969/>
- backend: <http://10.9.0.1:6970/health>

Both ports are published only on `BIND_ADDR`; clients outside the WireGuard
subnet cannot reach them. Character avatars use the backend origin, and the API
allows cross-origin requests from the frontend origin.

Local development still uses the direct runner:

```sh
cd backend
./start.sh
```

`start.sh` installs LuaJIT and LPeg if needed, then runs the API on
`0.0.0.0:8000`. Build the frontend with `cd frontend && npm run build` to have
`server.py` serve it at `/`. The legacy Codespace scripts remain at
`scripts/init-codespace.sh` and `scripts/sync-codespace.sh` but are no longer
the deployment path.

For a portable backend container with the ToME tree and doll layers baked in
(no bind mounts), build `backend/Dockerfile.selfhosted`:

```sh
scripts/build-backend-image.sh --tag tome-live-backend:selfhosted
docker run --rm -p 8000:8000 tome-live-backend:selfhosted
```

Set `TOME_ROOT` / `DOLL_IMAGES_DIR` if they are not `~/t-engine4` and
`backend/.runtime/images`. See
[`docs/deployment.md`](docs/deployment.md#self-contained-backend-image) for
registry, architecture, HTTPS, and GitHub Pages details.

## Public test deployment

The public test frontend runs at <https://mrawesome.github.io/tome-live/> and
calls the Fly backend at <https://tome-live.fly.dev/>. The same-origin Fly app
also serves the builder as a fallback.

Build and publish the Pages frontend with `scripts/deploy-pages.sh --push`.
Build and deploy the backend with `scripts/deploy-fly-test.sh`; see
[`docs/deployment.md`](docs/deployment.md#flyio-test-deployment) for the
commands, private-registry note, and cleanup step.

## Builder frontend

`frontend/` is the React + Vite + TypeScript character builder. Search is the
default destination and preset browsing works without creating a character:
choose Early/Mid/Late and Adept in the header, then browse categories or fuzzy
search by name/ID. The character destination adds random creation, vault import,
and IndexedDB saves; Sheet, Talents, and Prodigies use engine snapshots.

```sh
cd frontend
npm ci
npm test -- --run
npm run test:e2e    # mocked Playwright flows, desktop + mobile
npm run build       # writes frontend/dist, served by server.py at /
npm run dev         # optional; Vite proxies /builder, /talents, /vault to :8000
```

Talent icons (`frontend/public/images/talents/`) and class icons
(`frontend/public/images/class-icons/`) are committed with the frontend, so a
build without the ToME tree still has the icons the builder needs. The catalog
and Late/Late-Adept preset bundles are committed under
`frontend/public/builder-data/` and are copied into `dist/` as static assets.
Doll layers are **backend-served**: `npm run build` first runs the `prebuild`
guard `python3 ../scripts/check-no-doll-images.py`, which fails if a stale
`frontend/public/images/gfx-*` tree exists, so dolls cannot leak into `dist`.
Generate the backend set with `npm run sync:player-images` (writes
`backend/.runtime/images`, or pass `--dest`); the full set is about 20,505
files / 167.8 MiB and is not part of the frontend build. Refresh tracked icons
with `npm run sync:talent-icons` and both sets with `npm run sync:images`;
`--check` stays strict when the engine is absent. There is deliberately no
`predev` hook: the doll sync hashes about 20k files and would slow every dev
start. See [`docs/deployment.md`](docs/deployment.md) for the VPS Compose
topology, the optional Pages build, and the
`VITE_API_BASE`/`VITE_IMAGE_BASE`/base-path settings.

`server.py` serves `frontend/dist` when present. Build the builder once before
relying on `http://localhost:8000/`.

The username flow works through the main service: `GET /players/...` is proxied
to the te4.org listing, so no second process is needed. The separate
player-character service on port `8001` still exists for standalone use.

Anyone embedding the API elsewhere can override the static directory with
`FRONTEND_DIR=/path/to/site ./start.sh`.

## API

Full character request schema: [`API.md`](API.md).

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/` | `frontend/dist` when built, else endpoint index |
| `GET` | `/health` | Worker status, talent count, cache stats, uptime |
| `GET` | `/talents` | Talent index; accepts `q`, `type`, `limit`, `offset` |
| `GET` | `/talents/{id}` | Full rendered description; accepts `mastery` |
| `POST` | `/talents/{id}` | Render for a concrete character context |
| `POST` | `/talents` | Batch render for one character context |
| `GET` | `/categories` | Talent category names |
| `GET` | `/vault?url=...` | Parse a te4.org character vault entry |
| `POST` | `/vault` | Parse a te4.org character vault entry |
| `GET` | `/players/{username}/characters` | Proxy a user's recent vault characters |
| `GET` | `/builder/catalog` | Builder catalog with campaigns, races, classes, categories, talents, prodigies |
| `POST` | `/builder/snapshot` | Replay a `CharacterDoc` and return the character snapshot |
| `GET` | `/builder/random-character` | Random legal race/class combo and name |
| `GET` | `/builder/presets/{context}/index.json` | Preset category index (`early`, `mid`, `late`, plus `-adept`) |
| `GET` | `/builder/presets/{context}/category/{slug}.json` | Rendered preset category bundle |

Examples:

```sh
curl localhost:8000/talents/T_FLAME?mastery=1.3
curl 'localhost:8000/talents?q=fire&limit=10'
curl 'localhost:8000/talents?type=spell/fire'
curl -X POST localhost:8000/vault \
  -H 'Content-Type: application/json' \
  -d '{"url":"https://te4.org/characters/369201/tome/557d72bc-495b-40d3-99df-549c70d55a15"}'
```

### Character vault import

`GET /vault?url=...` and `POST /vault` parse a public te4.org character
sheet. The response contains `player` and `derived` objects ready for a
character request, plus `character`, `addons`, `talents`,
`talent_categories`, and parser warnings.

Only canonical `https://te4.org/characters/<user>/tome/<uuid>` URLs are
accepted. The parser is deliberately lossy: equipment, training bonuses, and
some derived values are not on the sheet, so imported numbers are
best-effort. Equipped-item physical power is folded into `player.combat_dam`.
Ambiguous talent names keep every candidate in `ids` and leave `id` as
`null`; unknown addon sections are skipped and reported in `warnings`.

Full response shape and error statuses: [`API.md`](API.md#character-vault-import).

### Player character listing service

`backend/player_characters_server.py` is a separate stdlib-only service that
lists a te4.org player's recent character vault entries. It does not need ToME,
LuaJIT, or the engine worker. The main `server.py` also exposes the same route
as a proxy, so running this separately is optional:

```sh
cd backend
./start-characters.sh
```

It listens on `0.0.0.0:8001` by default. Resolve a username to its recent
characters:

```sh
curl 'localhost:8001/players/gleesus/characters?limit=10'
```

Each entry contains `character_name`, `game`, `last_updated`,
`character_vault_link`, `is_dead`, and `is_winner`. The full response shape,
field semantics, and error statuses are documented in
[`docs/player-characters-api.md`](docs/player-characters-api.md).

`character_name` is the full listing label, `last_updated` is te4.org's raw
relative time, and `is_dead` / `is_winner` are inferred from the red and green
link colours on the listing. Pass `character_vault_link` to `POST /vault` to
parse the entry.

### Character-aware rendering

`POST /talents/{id}` renders one exact variant instead of the usual `1-5`
ranges; `POST /talents` does the same for a batch sharing one context:

```json
{
  "player": {"level": 13, "str": 19, "mag": 20},
  "derived": {"spellpower": 22},
  "talents": [
    {"id": "T_FLAME", "mastery": 1.3, "raw_level": 5, "effective_level": 6.5}
  ]
}
```

`player` holds raw actor fields. `derived` holds final accessor outputs and
wins per field; otherwise the engine computes from `player`. `effective_level`
is post-mastery/post-Adept and `raw_level` is spent points; supply both for
exact results. Keys may be nested or dotted (`"resists.FIRE"`). Unknown fields
are rejected with `400`.

Equipment is deferred: weapon speed/range and shield-block dependent text use
placeholders. See [`docs/character-model.md`](docs/character-model.md) for the
engine model behind these fields and [`API.md`](API.md) for the full schema,
bounds, and response shapes.

### Legacy range rendering

`GET /talents/{id}?mastery=...` keeps the static 1-5 range output. `mastery`
defaults to `1.3`; valid values are `0.8`, `1.0`, `1.1`, `1.2`, `1.3`, and
`1.5`. Descriptions are cached in the Lua worker after the first request.

## Architecture

- `frontend/` — React + Vite + TypeScript builder; `frontend/dist` is served by
  the API at `/`. Search, Character, Sheet, Talents, and Prodigies share one
  app state provider (`frontend/src/app/builder-state.tsx`).
- `backend/server.py` — stdlib Python HTTP server, CORS, request validation.
- `backend/vault.py` — te4.org character vault fetcher/parser for `/vault`.
- `backend/player_characters.py` — te4.org player listing fetcher/parser.
- `backend/player_characters_server.py` — separate stdlib HTTP service for
  `/players/{username}/characters` on port `8001`.
- `backend/builder_catalog.py`, `backend/builder_snapshot.py`,
  `backend/preset_service.py` — builder catalog, snapshot replay, and preset
  bundle serving.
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
