# Deployment

See [`hosting-todo.md`](hosting-todo.md) for the phased hosting and distribution
plan, including the first northern-hemisphere test deployment.

Wave 6A splits the builder into two deployables:

1. **Static frontend** (`frontend/dist`): the app, talent/class icons, and the
   committed catalog + Late/Late-Adept preset data under `builder-data/`.
2. **Backend** (`backend/server.py`): the ToME engine worker, character
   snapshot/preset endpoints for Early/Mid, vault import, and the full doll
   image set (`/images/gfx-*`).

The frontend prefers its static catalog/preset data in every environment, so
Search/Browse stays usable when the backend is unreachable. This is not an
offline/PWA promise: the static frontend must still be served.

## Current deployment: VPS + Docker Compose

The live deployment is `vpn2.gleesus.net:/srv/tome-live`, with both services
published only on the WireGuard address `10.9.0.1`:

| Service | URL | Container |
| --- | --- | --- |
| Frontend | <http://10.9.0.1:6969/> | nginx serving `frontend/dist` |
| Backend | <http://10.9.0.1:6970/> | `python3 server.py` + LuaJIT worker |

`docker-compose.yml` builds `backend/Dockerfile` and `frontend/Dockerfile`.
The backend container mounts:

- `./t-engine4:/opt/t-engine4:ro` — extracted ToME 1.7.6 + DLC sources
- `./backend/.runtime/images:/app/backend/.runtime/images:ro` — doll layers

It writes the generated `.runtime` symlink tree inside the container, so the
source tree stays read-only. The frontend image is a multi-stage Node build;
`VITE_API_BASE` and `VITE_IMAGE_BASE` point at `http://10.9.0.1:6970`, and
`VITE_BASE_PATH=/`.

Constants are in the gitignored `.env` at the repository root; `.env.example`
documents every key. Do not commit `.env`.

### Provision and sync

```sh
# One-time: Docker Compose v2, ToME tree, doll images, UFW, images, start
scripts/setup-vps.sh

# Everyday: mirror the working tree, rebuild images, restart, health-check
scripts/sync-vps.sh
```

`setup-vps.sh` uploads `TOME_TARBALL` (default `~/te4-plus-dlc.tar.zstd`) only
when the remote tree is missing or `--force-tome` is passed, extracts it, then
removes the uploaded tarball unless `KEEP_TARBALL=1`. It generates the doll set
on the VPS with `scripts/sync-images.py --player-only`, installs
`docker-compose-v2`/`zstd`/`curl` if absent, and adds UFW rules for
`ALLOW_CIDR` (`10.9.0.0/24`). Binding to `BIND_ADDR` is the primary access
control; the UFW rules are defense in depth.

`sync-vps.sh` rsyncs source with `--delete`, but excludes the ToME tree,
doll images, `.env`, build outputs, and caches. It then runs
`docker compose up -d --build --remove-orphans` and waits for
`/health` (backend, up to 240 s) and `/healthz` (frontend). Use `--no-build`,
`--no-restart`, or `--dry-run` when appropriate.

Useful remote commands:

```sh
ssh glenn@vpn2.gleesus.net 'cd /srv/tome-live && docker compose -p tome-live ps'
ssh glenn@vpn2.gleesus.net 'docker logs --tail=100 tome-live-backend'
ssh glenn@vpn2.gleesus.net 'docker logs --tail=100 tome-live-frontend'
```

The backend image runs as UID 10001 with `no-new-privileges` and relies on
Compose `init: true` for reaping. `TOME_WORKERS` defaults to `1`; each worker is
a full engine VM, so raise it only with memory headroom. The container
healthcheck reports the worker pool state.

The VPS serves plain HTTP on the private interface. Clients must be connected
to WireGuard; no public TLS terminator is required for this topology. If the
hostname is used instead of the IP, keep `VITE_API_BASE`/`VITE_IMAGE_BASE` in
sync with the name clients type, and rebuild the frontend image.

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

## Self-contained backend image

`backend/Dockerfile.selfhosted` bakes the ToME tree and generated doll layers
into the image. That includes the engine, the base ToME module, and every
installed DLC/addon directory under `game/addons` (`tome-ashes-urhrok`,
`tome-cults`, `tome-orcs`, `tome-possessors`). The resulting container needs no
bind mounts, so it can run on any Docker host, including a public HTTPS host
behind a GitHub Pages frontend.

```sh
TOME_ROOT=~/t-engine4 \
DOLL_IMAGES_DIR=./backend/.runtime/images \
scripts/build-backend-image.sh --tag ghcr.io/<user>/tome-live-backend:latest

docker run --rm -p 8000:8000 ghcr.io/<user>/tome-live-backend:latest
```

The script passes the ToME tree and doll directory as BuildKit named contexts
(`tome` and `dolls`), so the normal backend context stays small. Options:
`--output backend.tar` writes an image tar instead of loading it; `--platform`
sets the target architecture; `--no-cache` rebuilds. `TAG`/`--tag`,
`TOME_ROOT`, `DOLL_IMAGES_DIR`, and `TOME_VERSION` are documented by
`scripts/build-backend-image.sh --help`. Buildx is required; install the Docker
CLI plugin on hosts where `docker buildx` is unavailable.

With ToME 1.7.6 and all four DLCs, the built image is about 1.35GB. A test
container with no mounts reached a healthy `/health` in roughly three seconds
and reported 1,845 talents and all four DLCs.

Runtime environment is the same as the direct runner: `PORT` (default `8000`),
`TOME_WORKERS` (default `1`, each worker is a full engine VM), and
`CHARACTERS_TIMEOUT`. `TOME_ROOT` and `DOLL_IMAGES_DIR` already point at the
baked-in paths. The container runs as UID 10001 and includes a `/health`
healthcheck. Allow several hundred MB to a few GB of memory and expect a slow
first start while the engine loads.

For a public GitHub Pages frontend, build Pages with `VITE_API_BASE` and
`VITE_IMAGE_BASE` set to the public HTTPS backend origin. The backend sends
`Access-Control-Allow-Origin: *` for API and doll-image requests. Pages is
HTTPS, so the backend must be HTTPS too; terminate TLS at a reverse proxy or the
hosting platform.

## Fly.io test deployment

A public same-origin test deployment runs at
<https://tome-live.fly.dev/>. It serves the builder and API from one Fly app,
so it needs no GitHub Pages setup and no CORS. The app is `tome-live` in
`iad`, with one always-on 1GB shared-CPU machine.

The image is the self-contained backend plus the built frontend. The frontend
is overlaid with `backend/Dockerfile.fly`; the final image is pushed to the
private Fly registry because it contains the DLC sources.

```sh
# Build the same-origin frontend first (Node required).
cd frontend
VITE_BASE_PATH=/ VITE_API_BASE= VITE_IMAGE_BASE= npm run build

# On a host with Docker, buildx, the ToME tree, and doll images:
cd ..
TOME_ROOT=~/code/t-engine4 \
DOLL_IMAGES_DIR=backend/.runtime/images \
FLY_APP=tome-live FLY_REGION=iad \
scripts/deploy-fly-test.sh --create
```

`scripts/deploy-fly-test.sh` builds the backend, builds the frontend overlay,
pushes the image, deploys one machine, and waits for `/health`. It requires
`flyctl` and `docker buildx`; authenticate once with `flyctl auth login`.
`fly.toml` holds the app, region, 1GB VM, always-warm setting, and `/health`
check. It sets `auto_stop_machines = false`, but Fly's **Free plan without a
credit card still stops every Machine after 5 minutes of continuous runtime**,
even if the machine is busy or autostop is disabled. That stop/start window is
why the frontend can show `Backend offline`. Add a card or upgrade the
organization to Pay As You Go for continuous operation. Changing the flag in
`fly.toml` also requires `flyctl deploy` to update the app-level proxy config;
a machine-level `flyctl machine update` is not enough. Verify with
`flyctl config show --app tome-live`.

Operate it with:

```sh
flyctl status --app tome-live
flyctl logs --app tome-live
flyctl ssh console --app tome-live
```

Remove the test when done:

```sh
flyctl apps destroy tome-live
```

### Pages frontend

The static test frontend is also published to
<https://mrawesome.github.io/tome-live/>. It uses the Fly app for the API and
doll images, so only static files hit Pages. Build and publish it with:

```sh
scripts/deploy-pages.sh --push
```

The script builds with:

```text
VITE_BASE_PATH=/tome-live/
VITE_API_BASE=https://tome-live.fly.dev
VITE_IMAGE_BASE=https://tome-live.fly.dev
```

and rsyncs `frontend/dist` into the `tome-live/` directory of the separate
`mrawesome.github.io` checkout (`PAGES_REPO`, default
`~/mrawesome.github.io`). The main repository's Pages workflow is manual-only;
it is not the current test site.

## Optional: GitHub Pages frontend + hosted backend

This topology is not the current deployment. It remains available if a public,
static frontend is wanted later. Use the self-contained image above as the
backend.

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

## Container details

The backend image is `python:3.12-slim-bookworm` plus `luajit` and `lua-lpeg`.
The Python service is stdlib-only. `backend/Dockerfile` is the VPS image: it does
not bundle ToME sources or doll layers, and Compose bind-mounts both. This keeps
the image small and makes the source tree replaceable without rebuilding.
`backend/Dockerfile.selfhosted` is the portable variant and bakes both in.

The frontend image is `node:22-bookworm-slim` for `npm ci && tsc && vite build`,
then `nginx:1.27-alpine` for serving. The build intentionally skips the
`prebuild` Python guard because the Docker context excludes
`frontend/public/images/gfx-*`; the host build still runs it.

Do not copy `frontend/public/images/gfx-*` into the frontend build. Doll layers
are backend-served from `DOLL_IMAGES_DIR`.
