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

## Current deployment: Fly + GitHub Pages

| Piece | URL | Host |
| --- | --- | --- |
| Backend and same-origin fallback | <https://tome-live.fly.dev/> | Fly app `tome-live`, region `iad` |
| Primary frontend | <https://mrawesome.github.io/tome-live/> | separate `mrawesome.github.io` Pages repo |

The Fly image is the private self-contained backend with the frontend baked in.
Pages serves only static files and calls the Fly origin for the API and doll
layers. The old WireGuard VPS deployment is retired.

### Default deploy

For runtime changes, run:

```sh
scripts/deploy-live.sh
```

It:

1. builds the same-origin `frontend/dist` (empty API/image bases);
2. appends the working-tree `backend/` and `frontend/dist` to the existing
   `registry.fly.io/tome-live:latest` base image with `crane`;
3. deploys the resulting digest to Fly and waits for `/health`;
4. builds the Pages frontend, commits and pushes the separate Pages repo;
5. rebuilds `frontend/dist` for same-origin local use.

It needs `flyctl`, Node, and Git, but **not** a local Docker daemon. `crane` is
downloaded into `~/.cache/tome-live/bin` on first use; `scripts/ensure-crane.sh`
prints its path. The previous Fly image is tagged `:previous` for rollback.

Do not run it for documentation-only, test-only, fixture-only, or talent
scaling extraction changes. The overlay path assumes the existing base image
already contains ToME, the DLCs, and the doll layers. If any of those inputs or
a base-image Dockerfile (`backend/Dockerfile.selfhosted` or `.fly`) change,
rebuild the base first with `scripts/deploy-fly-test.sh` on a Docker/buildx
host.

`fly.toml` sets `auto_stop_machines = false`, but Fly's **Free plan without a
credit card still stops every Machine after 5 minutes of continuous runtime**,
even if the machine is busy or autostop is disabled. That stop/start window is
why the frontend can show `Backend offline`. Add a card or upgrade the
organization to Pay As You Go for continuous operation. Changing the flag in
`fly.toml` also requires `flyctl deploy` to update the app-level proxy config;
a machine-level `flyctl machine update` is not enough. Verify with
`flyctl config show --app tome-live`.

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

Ordinary source changes do not rebuild this image; `scripts/deploy-live.sh`
appends a small working-tree layer. Rebuild the self-contained base when ToME
or DLC sources, the generated doll layers, or a base-image Dockerfile
(`backend/Dockerfile.selfhosted` or `.fly`) change. The base build needs Docker,
BuildKit, the ToME tree, and doll images; the current dev machine has no Docker
daemon, so use a Docker host or start Docker there first.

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

`scripts/deploy-fly-test.sh` builds the backend base, builds the frontend
overlay with `backend/Dockerfile.fly`, pushes the private image, deploys one
machine, and waits for `/health`. It requires `flyctl` and `docker buildx`;
authenticate once with `flyctl auth login`. The resulting image is
`registry.fly.io/tome-live:backend` for the base and
`registry.fly.io/tome-live:latest` for the deployed image.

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

The primary test frontend is published to
<https://mrawesome.github.io/tome-live/>. It uses the Fly app for the API and
doll images, so only static files hit Pages. `scripts/deploy-live.sh` publishes
it as part of the default flow; for a Pages-only deploy run:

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

## Alternative: main-repository Pages workflow

The current test uses the separate `mrawesome.github.io` repo and
`scripts/deploy-live.sh`. The main repository's Pages workflow is manual-only
and is not used by the test. It remains available if a project Pages site is
wanted later. Use the self-contained image above as the backend.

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

Committed data is generated; never hand-edit it. The checked-in generated data
and fixtures remain on ToME 1.7.6 for now. Do not regenerate or commit 2.0.0
generated artifacts before release; run `python3 scripts/check-local-2.0.py`
for local 2.0.0 compatibility checks using temporary outputs. The generators
reject writes under checked-in artifact paths when the selected engine version
differs from the checked-in catalog fixture.

To refresh the current checked-in version:

```sh
# Requires the matching ToME tree + all four DLCs
TOME_ROOT=~/t-engine4 python3 backend/tools/build_frontend_data.py

# No engine needed: manifest/hash/layout/contract checks
python3 backend/tools/build_frontend_data.py --verify

# Requires ToME: byte-compare a fresh render with the checked-in tree
TOME_ROOT=~/t-engine4 python3 backend/tools/build_frontend_data.py --check
```

The backend scanners also support `--check`; `scan_categories.py`,
`scan_prodigies.py`, `scan_dolls.py`, `generate_talent_names.py`, and
`scan_stats.py` write only to explicit temporary outputs when testing a
different engine version.

Initial coverage is `late,late-adept`. Add contexts with `--contexts` only after
the size budget is re-measured; Early/Mid currently fall back to the backend
while it is healthy.

## Container details

The Fly image is `python:3.12-slim-bookworm` plus `luajit` and `lua-lpeg`. The
Python service is stdlib-only. `backend/Dockerfile.selfhosted` bakes in the
ToME tree, all four DLCs, and the generated doll layers; the container runs as
UID 10001 and includes a `/health` healthcheck. `backend/Dockerfile.fly` adds
the same-origin frontend when rebuilding the full image.

The default deploy does not run a Dockerfile. It creates one layer containing
the working-tree backend and `frontend/dist`, appends it to the existing image
with `crane`, and deploys the new digest. The base image's ToME, DLC, and doll
layers are reused. This keeps ordinary deploys small and avoids a local Docker
daemon.

Do not copy `frontend/public/images/gfx-*` into the frontend build. Doll layers
are backend-served from `DOLL_IMAGES_DIR`.
