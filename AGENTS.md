# Agent notes

## What this repo is

`tome-engine-live` is a small REST service around a permanently-loaded ToME
engine. It renders talent descriptions on demand instead of materializing the
whole `tometips` JSON site.

## Reference

On the dev machine:
* The T-Engine code is available in `~/code/t-engine4`
    * The Lua portion of the engine lives in `~/code/t-engine4/game/engines/default`
* The ToME code lives in `~/code/t-engine4/game/modules/tome/`
* The DLC code lives in `~/code/t-engine4/game/addons/{tome-ashes-urhrok,tome-cults,tome-orcs,tome-possessors}`
    * DLC content should be treated as first-class, equivalent to the base game
* `game/addons/` is gitignored in `~/code/t-engine4`, so search it with
  `rg --no-ignore` or matches there are silently missed
* Before building character-creation/modification features, read
  `docs/character-model.md`: talent level vs mastery, level-up point grants,
  birth descriptors, derived-stat formulas, and renderer integration traps.

## Documentation rule

Keep `docs/character-model.md` current. When you learn a non-obvious engine fact
that cost time to discover, add one cited line there (file + symbol, not a full
Lua excerpt). Do not leave it only in a chat, commit message, or code comment.

## Builder work

The character builder lives in `frontend/` and is described by
`docs/builder-plan.md`; agents should not read the full plan for ordinary
tasks.

- Read `docs/builder-contract.md` and only your card in
  `docs/builder-tasks.md`; use the card's Read/Do-not-read lists.
- Orchestrators use `docs/builder-orchestrator.md` for OpenCode subagent,
  worktree, review, and merge rules.
- One task = one worktree = one merge. Write only the files listed on the
  card. Shared files (`backend/server.py`, `backend/lua/worker.lua`,
  `backend/lua/tome_descriptions.lua`, app shell, shared types, `package.json`,
  global CSS) are integration-owner-only.
- Use generated fixtures for frontend work; use `rg -n 'symbol' path` instead
  of reading whole files. End with the ≤10-line handoff format from the task
  board.

## VPS sync

The live deployment runs on the VPS configured in the gitignored `.env`
(`VPS_HOST`, `VPS_DIR=/srv/tome-live`, frontend `:6969`, backend `:6970`; both
bound to the WireGuard address `10.9.0.1`). Provision it once with
`scripts/setup-vps.sh`; that script uploads the ToME tree, generates doll
images, installs Docker Compose v2 if needed, opens the ports to
`ALLOW_CIDR`, and starts the stack.

When a task changes `frontend/`, `backend/`, the Dockerfiles, or the Compose
file in a way that would change the behavior of the live site, the final action
is to run `scripts/sync-vps.sh`. If it succeeds, print the last two lines of its
output. This rule does not apply to the talent scaling extraction subproject,
which is not part of the runtime service.

Running a sync rebuilds both images and restarts the containers on the VPS, so
do not run it for documentation-only, test-only, or fixture-only changes.

## Run

Local development, after ToME is extracted into `~/t-engine4`:

```sh
cd backend
./start.sh
```

The same command serves the repository's ToME working tree on the dev machine.
VPS deployment uses the Compose stack instead; see
[`docs/deployment.md`](docs/deployment.md).

Local overrides:

```sh
TOME_ROOT=/path/to/t-engine4 TOME_VERSION=1.7.6 PORT=8000 ./start.sh
```

`TOME_WORKERS` selects the engine worker-pool size (default `1`; each worker is
a full engine VM). `/health` reports pool state.

The service defaults to `~/t-engine4`, port `8000`, and auto-detects the ToME
version from `game/modules/tome/init.lua`.

Builder checks:

```sh
cd frontend
npm test -- --run
npm run test:e2e
npm run build
```

`npm run build` writes `frontend/dist`, which the backend serves at `/`.
Talent icons (`frontend/public/images/talents/`) and class icons
(`frontend/public/images/class-icons/`) are committed, so a frontend build does
not need the ToME tree. The catalog and Late/Late-Adept bundles under
`frontend/public/builder-data/` are committed static data. The `prebuild` hook
runs `python3 ../scripts/check-no-doll-images.py` and fails if a stale
`frontend/public/images/gfx-*` tree exists; doll layers are backend-served from
`DOLL_IMAGES_DIR` (default `backend/.runtime/images`), never copied into
`dist`. Generate them with `npm run sync:player-images` (or `--dest`); the full
set is about 167.8 MiB. There is no `predev` hook because the sync hashes ~20k
doll files. Refresh tracked icons with `npm run sync:talent-icons`, both sets
with `npm run sync:images`, and verify with `npm run sync:images -- --check`
(`--check` stays strict when the engine is missing). Deployment topologies,
Pages variables, and CORS/HTTPS notes live in
[`docs/deployment.md`](docs/deployment.md).

## Architecture

HTTP: `backend/server.py` (Python stdlib only)

- Serves `/health`, `/talents`, `/talents/{id}`, `/categories`, `/vault`, and
  the builder endpoints (`/builder/catalog`, `/builder/snapshot`,
  `/builder/random-character`, `/builder/presets/*`).
- Serves the built builder UI from `frontend/dist` at `/` when it exists
  (`FRONTEND_DIR` overrides the path).
- Adds CORS headers.
- Builds `backend/.runtime` on startup: symlinks `engine`, `mod`, `data`,
  `thirdparty`, and every detected ToME DLC into a fake version directory.
- Spawns `backend/lua/worker.lua` once and speaks JSON-lines over its
  stdin/stdout.
- `.runtime` is generated and gitignored.

Worker: `backend/lua/worker.lua`

- Loads the engine, prints `READY`, then handles `describe`, `get`, `list`,
  `categories`, and `stats` operations from stdin.
- stdout is protocol-only; engine `print()` is redirected to stderr.

Renderer: `backend/lua/tome_descriptions.lua`

- Derived from `~/code/tometips/talent_spoilers.lua` (GPLv3; license copied to
  `backend/lua/TOMETIPS-GPLv3.md`).
- `M.describe(id, opts)` and `M.describe_many(req)` render and cache
  descriptions. `opts` may be a mastery number for legacy GET requests or a
  table with character context for POST requests.
- Engine bootstrap is in `backend/lua/tip/`.

Frontend: `frontend/`

- `frontend/` is the React + Vite + TypeScript builder app described in
  `docs/builder-plan.md`; `frontend/dist` is what `server.py` serves at `/`.
  Search is the landing route and preset browsing works without a character;
  Character, Sheet, Talents, and Prodigies share
  `frontend/src/app/builder-state.tsx`.
- `frontend/e2e/` holds mocked Playwright flows; `docs/builder-perf.md` records
  request budgets and the icon audit.

## Vault import

`backend/vault.py` handles `GET /vault?url=...` and `POST /vault`.

- `parse_vault_url()` accepts only canonical te4.org character URLs.
- `fetch_vault_html()` enforces HTTPS, public DNS answers, redirects back to
  valid vault URLs, a 15-second default timeout, and a 4 MiB response limit.
- `parse_vault_html()` uses `html.parser` to extract `div.charsheet`
  heading/table pairs, then maps the sheet into the `player` / `derived`
  schema from `API.md`.
- Values that addons add but the talent API does not understand are skipped
  and listed in `warnings`.
- Equipped-item physical power is summed into `player.combat_dam`; the parser
  then approximates `derived.physicalpower` with ToME's combat-stat rescaling.
  Other equipment stats are deliberately not imported. Training/talent
  physical-power bonuses are still not included.
- `VaultSheet.sections` keeps the raw parsed table rows. The same pass emits
  `talents` (name, raw/effective level, category, resolved IDs) and
  `talent_categories` for the frontend; names resolve through
  `talent_names.json`.

Tests: `python3 -m unittest discover -s backend -p 'test_*.py'`.

## Player character listing

`backend/player_characters.py` and `backend/player_characters_server.py` are a
separate stdlib-only service for `GET /players/{username}/characters?limit=10`.

- No ToME, LuaJIT, or engine worker; default port `8001`.
- Resolves the username on `https://te4.org/users/<name>`, then scrapes
  `/user/<uid>/characters` and follows the site's next-page links.
- Returns `character_name` (full listing label), `game`, `last_updated` (raw
  relative site text), `character_vault_link`, `is_dead` (red-link
  heuristic), and `is_winner` (green-link heuristic). The vault link is
  accepted by `GET/POST /vault`.
- Only the fixed `te4.org` host is fetched; redirects, response size, and
  timeout are bounded.
- Tests: `backend/test_player_characters.py`.
- API docs: `docs/player-characters-api.md`.

## Two render modes

### Legacy range mode (GET)

`GET /talents/{id}` keeps the static-spoiler behavior:

- `spoilers.active` contains fixed values such as `stat_power`, `paradox`,
  `psi`, `max_psi`, `_shield_block`, `_archery_range`, `steam`, `_level`,
  `_life`, `_max_life`.
- `spoilers.all_active` is a 9-item table: 5 stat/character-level variants and
  5 talent-level variants.
- `getByTalentLevel()` and `multiDiff()` produce the familiar
  `199, 269, 324, 371, 412`-style ranges.
- `determineDisabled()` asserts exactly 9 results.
- `usedMessage()` formats the tooltip and assumes the same 9-value model.
- `player.getStat`, `player.combatSpellpower`, `player.combatMindpower`, etc.
  read the single `spoilers.active.stat_power` value unless
  `spoilers.character` is set.

### Character mode (POST)

`POST /talents/{id}` and `POST /talents` set `spoilers.character` for one
request (or one batch), then render a single fixed variant:

- `apply_character()` stores/restores raw `player` fields from the `player`
  object and sets `spoilers.character`.
- `derived` holds final accessor overrides (powers, saves, crit, resists,
  damage increase). Precedence is `derived` → engine-computed from raw
  `player` → baseline default.
- `effective_level` overrides `getTalentLevel()`; `raw_level` overrides
  `getTalentLevelRaw()` and `player.talents[id]` during the render.
- `getByTalentLevel()` returns one value instead of the 9-variant range.
- `show_points: true` renders five variants for talent levels 1–5 while keeping
  the character context fixed. Differing values become `span.talent-point`
  elements (`talent-point-1` … `talent-point-5`); fixed values stay plain. The
  detail panel bolds the span matching the current raw level.
- `adept: true` simulates the Adept prodigy by setting
  `player.all_talents_bonus_level = 1.5`. The UI includes the resulting
  `1.5 * mastery` bonus in `effective_level`; the backend adds it only when
  `effective_level` is omitted.
- Cache keys include the per-talent levels, `show_points`, `adept`, plus the
  Python-computed `context_key` hash. The cache is bounded by `MAX_CACHE`.
- Equipment is not exposed yet; weapon speed/range/shield-block dependent
  talents still use placeholders.

## Adding request parameters

The HTTP/worker/cache plumbing is easy; the renderer is the hard part.

1. Add the field to the whitelist/normalizer in `server.py`.
2. Add it to the worker request payload.
3. Apply it in `apply_character()` or a `player.*` accessor branch.
4. **Include every parameter in the cache key** (character mode keys include
   `context_key`; Python hashes canonical `player` + `derived`).
5. Reset mutated fields after every render, including error paths.
6. Keep the legacy range path unchanged unless explicitly changing GET output.

Useful extension points, by name:

- `render_talent`
- `getByTalentLevel`
- `determineDisabled`
- `usedMessage`
- `player.getStat` and `player.combat*`
- `apply_character`
- `M.describe`
- `M.describe_many`
- `serialize_talent`

## Test notes

Basic smoke test:

```sh
python3 -m py_compile backend/server.py
cd backend && ./start.sh
curl localhost:8000/health
curl 'localhost:8000/talents/T_FLAME?mastery=1.3'
curl 'localhost:8000/talents?q=fire&limit=5'
```

Character smoke test:

```sh
curl -X POST localhost:8000/talents/T_FIRE_BREATH \
  -H 'Content-Type: application/json' \
  -d '{"mastery":1.3,"effective_level":0,"raw_level":0,
       "player":{"level":13,"str":19,"wil":39,"cun":22},
       "derived":{"spellpower":22,"mindpower":41,"mind_crit":4,
                  "damage_increase":{"FIRE":21}}}'
```

Local validation against ToME 1.7.6:

- 1,845 indexed talents.
- All default-mastery descriptions rendered without worker errors.
- Output matched the static `tometips` JSON except 13 tinker-related talent
  lists whose order is nondeterministic.
- The index has 17 extra entries that the static site omits (tutorial/hidden
  talents not attached to output categories).

First uncached description measured roughly 1.8 ms mean, ~0.9 ms median, with a
long tail up to tens of ms. Cached lookups are much faster.

## Known rough edges

- The Lua worker is not automatically restarted if it dies; `/health` returns
  503 until the server process is restarted.
- Engine startup writes a lot of data-loading chatter to stderr through the
  Python server. It is harmless but noisy.
- DLC load order is sorted alphabetically, not necessarily the same order as the
  old `tometips` `versions.lua`.
- Addon name/version and ToME version are discovered from source files; changing
  the tarball layout may require updating `discover_addons()`.
- `scripts/init-codespace.sh` and `scripts/sync-codespace.sh` are legacy and no
  longer the primary deployment path; use the VPS scripts instead.
- Docker publishes only on `BIND_ADDR` (`10.9.0.1`). Clients must be on the
  WireGuard subnet; `http://10.9.0.1:6969/` is the frontend and
  `http://10.9.0.1:6970/` is the API.
