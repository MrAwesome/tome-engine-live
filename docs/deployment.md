# Deployment

Wave 6A splits the builder into two deployables:

1. **Static frontend** (`frontend/dist`): the app, talent/class icons, and the
   committed catalog + Late/Late-Adept preset data under `builder-data/`.
2. **Backend** (`backend/server.py`): the ToME engine worker, character
   snapshot/preset endpoints for Early/Mid, vault import, and the full doll
   image set (`/images/gfx-*`).

The frontend prefers its static catalog/preset data in every environment, so
Search/Browse stays usable when the backend is unreachable. This is not an
offline/PWA promise: the static frontend must still be served.

## Same-origin (local and all-in-one)

```sh
cd frontend && npm run build          # writes frontend/dist
cd backend && ./start.sh              # serves dist at / and the API at :8000
```

Backend environment:

| Variable | Default | Purpose |
| --- | --- | --- |
| `TOME_ROOT` | `~/t-engine4` | Extracted ToME 1.7.6 + DLC sources |
| `PORT` | `8000` | HTTP port |
| `TOME_WORKERS` | `1` | Engine worker VMs (memory-heavy) |
| `DOLL_IMAGES_DIR` | `backend/.runtime/images` | Backend-served `gfx-*` layers |
| `FRONTEND_DIR` | `frontend/dist` | Static build to serve (legacy fallback if absent) |

Generate the doll set the backend serves:

```sh
python3 scripts/sync-images.py --player-only --dest "$DOLL_IMAGES_DIR"
```

The full set is about 20,505 files / 167.8 MiB. It is not part of the frontend
build and is not committed.

## GitHub Pages frontend + hosted backend

`.github/workflows/pages.yml` builds `frontend/dist` with `npm ci && npm run
build` and deploys it with `actions/deploy-pages`. It needs no ToME tree.

Repository variables (Settings → Secrets and variables → Actions → Variables):

| Variable | Example | Purpose |
| --- | --- | --- |
| `VITE_BASE_PATH` | `/tome-builder/` | Project Pages base; defaults to `/<repo>/` |
| `VITE_API_BASE` | `https://builder-api.example.com` | Backend API origin; empty = same-origin |
| `VITE_IMAGE_BASE` | `https://builder-api.example.com` | Backend doll origin; empty = same-origin |

Notes:

- Project Pages sites live under `https://<user>.github.io/<repo>/`. Every
  static asset and `builder-data` URL goes through `import.meta.env.BASE_URL`,
  so do not add root-absolute `/images/...` paths. User/organization sites
  (`<user>.github.io`) should set `VITE_BASE_PATH=/`.
- `VITE_IMAGE_BASE` only affects doll layers (`/images/gfx-*`). Talent and class
  icons always load from the Pages origin.
- The backend must allow cross-origin API requests (`Access-Control-Allow-Origin`
  is already sent by `backend/server.py`) and serve `/images/gfx-*` with CORS or
  the same origin. Pages is HTTPS, so the backend must be HTTPS too; browsers
  block mixed-content HTTP API/image requests.
- `manifest.json` is fetched with `cache: "no-cache"`; data files carry
  `?v=<dataVersion>` so a new deployment is picked up without stale Pages
  caches.

## Regenerating static data

Committed data is generated; never hand-edit it.

```sh
# Requires the ToME tree + all four DLCs
TOME_ROOT=~/t-engine4 python3 backend/tools/build_frontend_data.py

# No engine needed: manifest/hash/layout/contract checks
python3 backend/tools/build_frontend_data.py --verify

# Requires ToME: byte-compare a fresh render with the checked-in tree
TOME_ROOT=~/t-engine4 python3 backend/tools/build_frontend_data.py --check
```

Initial coverage is `late,late-adept`. Add contexts with `--contexts` only after
the size budget is re-measured; Early/Mid currently fall back to the backend
while it is healthy.

## Container option

There is no Dockerfile yet because the current deployment target is a static
Pages frontend plus a directly hosted Python service. If the backend is
containerized later, the image build must run
`sync-images.py --player-only --dest <DOLL_IMAGES_DIR>` against a ToME source
tree and set `DOLL_IMAGES_DIR`; do not copy `frontend/public/images/gfx-*` into
the frontend build.
