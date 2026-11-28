# Player characters API

A small read-only service that turns a te4.org username into that player's
recent character vault entries. It is separate from the talent renderer and the
vault parser: it does not need ToME, LuaJIT, or the engine worker.

The listing is intentionally thin. It returns enough metadata for a UI to show
a choice, then the caller passes the selected `character_vault_link` to the
vault parser (`GET /vault?url=...` or `POST /vault`).

The main talent server (`server.py`) exposes the same route as a proxy, so the
UI works without starting this service separately.

## Run

```sh
cd backend
./start-characters.sh
```

Defaults to `0.0.0.0:8001`. Overrides:

```sh
HOST=127.0.0.1 PORT=9001 UPSTREAM_TIMEOUT=10 ./start-characters.sh
```

No third-party Python packages are required.

## Data source

te4.org does not expose a JSON API for this list, so the service follows the
same public pages as the website:

1. `GET https://te4.org/users/{username}` — resolves the numeric user id from
   the profile's Characters tab.
2. `GET https://te4.org/user/{user_id}/characters` — reads the character table.

If the requested `limit` is larger than one page, the service follows the
site's "next" pager link. Only `https://te4.org` is fetched; redirects must
return to `te4.org`, responses are capped at 4 MiB, and the default upstream
timeout is 15 seconds.

## Endpoints

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/health` | Service status and uptime |
| `GET` | `/` | Endpoint index |
| `GET` | `/players/{username}/characters` | Recent character vault entries |

### `GET /players/{username}/characters`

Query parameters:

| Name | Type | Default | Description |
| --- | --- | --- | --- |
| `limit` | integer | `10` | Number of entries to return. Must be between `1` and `100`. |

The username is the public te4.org account name, not the numeric user id.
Usernames are URL-encoded in the path, e.g. `gleesus` or
`Some_User%2D1.2`.

Example:

```sh
curl 'localhost:8001/players/gleesus/characters?limit=10'
```

Response:

```json
{
  "username": "gleesus",
  "user_id": "369201",
  "count": 2,
  "characters": [
    {
      "character_name": "Debuffy the level 13 Doomelf Wyrmic",
      "game": "tome",
      "last_updated": "10 hours 37 min ago",
      "character_vault_link": "https://te4.org/characters/369201/tome/557d72bc-495b-40d3-99df-549c70d55a15",
      "is_dead": false,
      "is_winner": false
    },
    {
      "character_name": "Daella the level 13 Ogre Archmage",
      "game": "tome",
      "last_updated": "1 day 1 hour ago",
      "character_vault_link": "https://te4.org/characters/369201/tome/e75aee68-fc81-4ea2-a243-30bb928dc436",
      "is_dead": true,
      "is_winner": false
    }
  ]
}
```

Fields:

| Field | Type | Notes |
| --- | --- | --- |
| `username` | string | Username after trimming surrounding whitespace. |
| `user_id` | string | Numeric te4.org user id from the profile page. |
| `count` | integer | Number of entries in `characters`; at most `limit`. |
| `characters` | array | Most recent first, as ordered by te4.org. |
| `characters[].character_name` | string | The full listing label, e.g. `Debuffy the level 13 Doomelf Wyrmic`, not just `Debuffy`. |
| `characters[].game` | string | The site's game key from the Game column, currently `tome`. This is not the full game title. |
| `characters[].last_updated` | string | The raw relative time shown by te4.org, e.g. `10 hours 37 min ago`. It is not an absolute timestamp. |
| `characters[].character_vault_link` | string | Absolute URL of the vault entry, accepted by the vault parser. |
| `characters[].is_dead` | boolean | Best-effort inference from the red link colour te4.org uses for dead characters. `false` when the colour is absent or not red. |
| `characters[].is_winner` | boolean | Best-effort inference from the green link colour te4.org uses for winning characters. `false` when the colour is absent or not green. |

## Errors

Errors are JSON objects:

```json
{"error": "limit must be between 1 and 100"}
```

| Status | Meaning |
| --- | --- |
| `400` | Invalid username or `limit`. |
| `404` | The te4.org user does not exist. |
| `405` | Method other than `GET` or `OPTIONS`. |
| `502` | te4.org was unreachable, returned an unexpected response, or the profile/list HTML could not be parsed. |
| `504` | te4.org timed out. |

An existing player with no characters returns `200` with an empty
`characters` array.

## Passing entries to the vault parser

Use `character_vault_link` directly:

```sh
curl -X POST localhost:8000/vault \
  -H 'Content-Type: application/json' \
  -d '{"url":"https://te4.org/characters/369201/tome/557d72bc-495b-40d3-99df-549c70d55a15"}'
```

or:

```sh
curl 'localhost:8000/vault?url=https%3A%2F%2Fte4.org%2Fcharacters%2F369201%2Ftome%2F557d72bc-495b-40d3-99df-549c70d55a15'
```

## Caveats

- This is HTML scraping. te4.org can change its markup without notice; parsing
  failures are reported as `502` rather than guessed at.
- `last_updated` is relative and can only be interpreted relative to the time
  of the request. Use it for display and ordering, not as a stable timestamp.
- `is_dead` and `is_winner` are visual heuristics. They are reliable for the
  current red `#FF0000` and green `#00FF00` link colours, but they are not
  official flags.
- There is no authentication and no server-side cache. Do not use this service
  as a high-volume proxy for te4.org.
