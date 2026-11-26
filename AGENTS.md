# Agent notes

## What this repo is

`tome-engine-live` is a small REST service around a permanently-loaded ToME
engine. It renders talent descriptions on demand instead of materializing the
whole `tometips` JSON site.

## Run

Inside the Codespace, after `scripts/init-codespace.sh` has extracted ToME into
`~/t-engine4`:

```sh
cd backend
./start.sh
```

Local overrides:

```sh
TOME_ROOT=/path/to/t-engine4 TOME_VERSION=1.7.6 PORT=8000 ./start.sh
```

The service defaults to `~/t-engine4`, port `8000`, and auto-detects the ToME
version from `game/modules/tome/init.lua`.

## Architecture

HTTP: `backend/server.py` (Python stdlib only)

- Serves `/health`, `/talents`, `/talents/{id}`, `/categories`.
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
- `M.describe(id, mastery)` renders one talent/mastery at a time and caches it.
- Engine bootstrap is in `backend/lua/tip/`.

## Current hardcoded model

The renderer is still built around the assumptions from the static spoiler
generator:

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
  currently all read the single `spoilers.active.stat_power` value.
- `spoilers.used` records which inputs actually affected the description
  (`stat`, `spellpower`, `talent`, `level`, `paradox`, etc.).

## Adding request parameters

The HTTP/worker/cache plumbing is easy; the renderer is the hard part.

1. Parse and validate the new query parameter in `server.py`'s `/talents/{id}`
   branch.
2. Add it to the worker request payload.
3. Extend `M.describe` and `render_talent` in `tome_descriptions.lua`.
4. **Include every parameter in the cache key** (`id .. '|' .. mastery ...`);
   currently the key is only talent + mastery.
5. Reset `spoilers.active` to full defaults at the start of every render. Some
   fields currently persist between requests because they are constant.
6. Decouple powers/stats if exposing them independently:
   - `combatSpellpower` should read `spoilers.active.spellpower`.
   - `combatMindpower` should read `spoilers.active.mindpower`.
   - `combatPhysicalpower`, `combatSteampower`, accuracy, and saves need their
     own fields.
   - `getStat` needs per-stat values (or a documented fallback to `stat_power`).
   - `usedMessage()` also needs updating because it displays `stat_power`.
7. Decide whether a request with explicit values should still return ranges.
   `all_active` and `determineDisabled()` currently *require* 9 variants. If the
   goal is a single exact description, add a separate fixed-value path or
   generalize these functions instead of just forcing one value.
8. Bound the description cache if adding many parameter combinations; cache
   entries are currently unbounded.

Useful extension points, by name:

- `render_talent`
- `getByTalentLevel`
- `determineDisabled`
- `usedMessage`
- `player.getStat` and `player.combat*`
- `M.describe`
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
- `scripts/init-codespace.sh` uses `gh codespace` and the Codespaces REST start
  endpoint because the installed `gh` version has no `codespace start`
  subcommand.
