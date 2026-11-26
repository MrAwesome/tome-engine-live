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

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/health` | Worker status, talent count, cache stats, uptime |
| `GET` | `/talents` | Talent index; accepts `q`, `type`, `limit`, `offset` |
| `GET` | `/talents/{id}` | Full rendered description; accepts `mastery` |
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

## Architecture

- `backend/server.py` — stdlib Python HTTP server, CORS, request validation.
- `backend/lua/worker.lua` — hot LuaJIT process; JSON-lines protocol over stdin/stdout.
- `backend/lua/tome_descriptions.lua` — on-demand talent renderer derived from
  [tometips](https://github.com/tometips/tometips)' `talent_spoilers.lua`.
- `backend/lua/tip/` — ToME engine bootstrap copied from tometips.
- `backend/.runtime/` — generated symlink tree pointing at `~/t-engine4`; ignored by git.

At startup the server discovers the ToME version and installed DLC from the
source tree, builds `backend/.runtime`, starts LuaJIT once, and waits for the
`READY` marker. The first description for a given talent/mastery takes roughly
2 ms; cached lookups are sub-millisecond plus HTTP overhead.

The Python HTTP layer does not need any third-party packages. The Lua worker
needs `luajit` and `lpeg`.

## Licensing

The copied ToME/tometips Lua code is GPLv3; see
`backend/lua/TOMETIPS-GPLv3.md`. JSON4Lua is MIT; see
`backend/lua/lib/json4lua/LICENSE.txt`. The rest of this repository remains
under its existing MIT license.
