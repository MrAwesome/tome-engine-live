# Hosting and distribution todo

Status: draft
Last updated: 2026-12-13

Goal: make the builder cheap and easy to host for a small global audience.

Principle: **distribute outputs, not the engine**. Precompute or cache
everything deterministic at the edge; keep one warm ToME render origin for
character-specific work.

## Current constraints

- Self-contained backend image is about 1.35GB with ToME 1.7.6 + four DLCs.
- One Lua worker is a full engine VM; `TOME_WORKERS=1` is the safe default.
- Cold start is short once the image is cached (about 3s in the earlier VPS
  test), but a 1.35GB image makes scale-to-zero less attractive for interactive
  use.
- DLC source must stay private. Rendered descriptions and public game data are
  fine to serve from a CDN.
- GitHub Pages is HTTPS, so the backend must be HTTPS. CORS is already `*`.
- Fly's Free plan **without a credit card stops each Machine after 5 minutes
  of continuous runtime**, even if it is busy or autostop is disabled. That
  stop/start window produces `Backend offline` and a ~4s cold start. Add a
  card or upgrade to Pay As You Go for the test; autostop off alone is not
  enough.
- No persistent server state is required. In-memory description caches are
  disposable.

## Decisions

- [x] Portable backend image exists: `backend/Dockerfile.selfhosted`.
- [x] The main Pages workflow exists but is manual-only; the current test
  frontend uses the separate `mrawesome.github.io` repo.
- [x] Pick the first test host: **Fly.io**.
- [x] Pick the test region: `iad` (Ashburn).
- [x] Pick the app name: `tome-live`.
- [x] Retire the WireGuard VPS deployment; Fly + Pages is the only live target.
- [ ] Pick a test window and cleanup date.
- [ ] Set a monthly cost ceiling for the test.

## Phase 1 — Northern-hemisphere test deployment

**Target:** Fly.io, one always-on 1GB shared-CPU machine, private Fly registry,
`https://<app>.fly.dev`, with the built frontend baked into the same image for
the test. GitHub Pages remains the later public distribution path; same-origin
is simpler for the first testers because it avoids Pages setup and CORS.

Why Fly: prebuilt Docker image, HTTPS, health checks, simple region selection,
about $6–8/month before egress. No Kubernetes and no new VPS to manage.

Fallbacks if Fly deployment is awkward:

- Railway: UI-first, image deploy, usage pricing.
- Render: simple UI, but the 2GB plan is about $25/month; the 512MB tier is
  too tight for the engine.
- Cloud Run: cheap at low traffic, but Artifact Registry/IAM setup and cold
  starts make it a later phase, not the first test.

### 1.1 Decisions and prerequisites

- [x] Choose app name: `tome-live`.
- [x] Choose region: `iad`.
- [x] Start with 1GB RAM; raise only if metrics show OOM or swapping.
- [x] Keep the machine warm for the test:
  `auto_stop_machines = false`, `min_machines_running = 1`.
- [x] Confirm `flyctl` and `docker buildx` work on the build host.
- [x] Confirm `TOME_ROOT` and `DOLL_IMAGES_DIR` point at the full tree.
- [ ] Add a card to the Fly organization or upgrade to Pay As You Go. The
  no-card Free plan stops every Machine after 5 minutes; autostop settings
  cannot override that.

### 1.2 Add deployment files and scripts

- [x] Add `fly.toml` for the test app:
  - `app` and `primary_region`.
  - `[http_service]` with `internal_port = 8000`, `force_https = true`.
  - Health check: `GET /health`, grace period about 30s.
  - `[env]` with `PORT = "8000"`, `TOME_WORKERS = "1"`.
  - `[[vm]]` with `shared-cpu-1x`, `memory = "1gb"`.
- [x] Add `backend/Dockerfile.fly`, a small overlay that copies
  `frontend/dist` into `/app/frontend/dist` on the self-contained backend
  image.
- [x] Add `scripts/deploy-fly-test.sh` (or document the exact commands) to:
  - Require a prebuilt `frontend/dist` with empty `VITE_API_BASE` /
    `VITE_IMAGE_BASE`.
  - Build `linux/amd64` with `scripts/build-backend-image.sh`.
  - Build the frontend overlay with `backend/Dockerfile.fly`.
  - Authenticate Docker to the Fly registry.
  - Tag and push to `registry.fly.io/<app>`.
  - Deploy the prebuilt image.
  - Wait for `/health`.
- [x] Add `scripts/deploy-live.sh` as the default runtime deploy: append the
  working-tree backend and frontend to the existing Fly base with `crane`,
  deploy Fly, and publish Pages without a local Docker daemon.
- [x] Add `scripts/ensure-crane.sh` for the cached `crane` binary.
- [x] Document required inputs:
  `FLY_APP`, `FLY_REGION`, `TOME_ROOT`, `DOLL_IMAGES_DIR`, `FRONTEND_DIR`,
  `PLATFORM`.

### 1.3 Build the same-origin image

- [x] Build the frontend with empty API/image bases:
  `cd frontend && VITE_BASE_PATH=/ VITE_API_BASE= VITE_IMAGE_BASE= npm run build`.
- [x] Confirm `frontend/dist/index.html` and `frontend/dist/builder-data/`
  exist.
- [x] Build the backend for `linux/amd64` (Fly is x86; do not assume arm64).
- [x] Build the `backend/Dockerfile.fly` overlay with `frontend/dist` as its
  context.
- [x] Confirm the final image serves the frontend at `/` and the API at the
  same origin.

### 1.4 Create, push, and deploy

- [x] Create the Fly app if it does not exist.
- [x] Push the final image to the private Fly registry. Do not push the image
  to a public registry; it contains DLC source.
- [x] Deploy one always-on 1GB machine in `iad`.
- [x] Confirm no bind mounts and no volumes.
- [x] Confirm health check recovers after a restart.
- [x] Open `https://<app>.fly.dev/` and confirm the builder loads from the same
  origin as the API.

### 1.5 Smoke tests

Backend:

- [x] `GET /health` returns 200, ToME 1.7.6, 1,845 talents, all four DLCs, and
  an idle worker.
- [x] `GET /talents/T_FLAME?mastery=1.3` returns a description.
- [x] `POST /talents/T_FIRE_BREATH` with a character context returns fixed
  values for that character.
- [x] `GET /categories` returns the expected categories.
- [x] `GET /images/gfx-*` returns 200, `Content-Type: image/png`, and CORS.
- [x] Same-origin frontend requests work; CORS headers remain present for a
  future Pages deployment.
- [x] `/vault` import works for a public te4.org character URL.

Frontend:

- [x] `https://<app>.fly.dev/` loads the builder; catalog and the default
  preset index load.
- [x] Early/Mid/Late preset browsing works, including Adept.
- [x] Talent detail shows advanced-display values.
- [x] Character creation/import, save, reload, and Sheet/Talents tabs work.
- [x] Doll layers load for created and imported characters.
- [ ] Talent/class icons load without 404s. Six ToME placeholder image names
  (`azdadazdazdazd`, `ervevev`, `zeczczeczec`,
  `indiscernible_anatomyblabla`, `tentacle_grab`, `ooze_roots`) have no PNG.
  Search falls back to a letter tile; category rows request the missing file.
- [ ] Test from at least one northern-hemisphere client and record latency.
  Local curl to `iad` is about 65ms; tester confirmation pending.
- [x] Check mobile viewport.

Operations:

- [x] `fly logs` has no worker errors, OOM kills, or restart loops.
- [x] Memory stays below 1GB for representative flows.
- [x] No 5xx under normal use.
- [ ] Record monthly cost and request volume.

### 1.6 Share, monitor, clean up

- [ ] Share <https://tome-live.fly.dev/> with testers.
- [ ] Watch Fly logs/metrics for the first few days.
- [ ] Add an uptime check if the test lasts more than a few days.
- [x] Record the actual region, memory size, and image tag; cost is pending.
- [x] Publish the static frontend to
  <https://mrawesome.github.io/tome-live/> with the Fly API origin.
- [ ] Measure the static request/egress reduction from moving the frontend to
  Pages.
- [ ] Cleanup: `fly apps destroy <app>`.
- [ ] Remove local/remote build tags and temporary buildx/flyctl installs if
  no longer needed.
- [x] Keep GitHub Pages as the static frontend for this test; the Fly app stays
  the API and same-origin fallback.

### 1.7 Phase 1 acceptance

- [x] Public HTTPS app with no bind mounts.
- [x] Frontend and API served from the same Fly app.
- [x] 1,845 talents and all four DLCs reported.
- [x] Search/preset browse works; character import/save works.
- [ ] Testers in the northern hemisphere can use it.
- [ ] Cost stays within the agreed ceiling.
- [x] Cleanup command and test URL are documented.

### Test deployment record

- Backend URL: <https://tome-live.fly.dev/>
- Pages URL: <https://mrawesome.github.io/tome-live/>
- VPS: retired; the `za` `/srv/tome-live` stack and its images were removed
- App: `tome-live`
- Region: `iad`
- Machine: one `shared-cpu-1x`, 1024MB, autostop off
- Image: `registry.fly.io/tome-live:latest`, private, about 1.37GB
- Startup: `/health` healthy about 4s after the worker starts
- Memory: Lua worker RSS about 49MB; about 800MB free on a 1GB VM
- Verified: 1,845 talents, all four DLCs, all six preset indexes, talent
  detail, character create/save/reload, vault import, Talents/Charsheet/
  Prodigies, mobile 360x640, no console/page errors
- Incident: the machine stopped every 5 minutes. The Fly organization is on
  the Free plan with no card, and Fly stops each Machine after 5 minutes of
  continuous runtime regardless of autostop. The restart window left the UI
  showing `Backend offline`. Autostop is now off and the app config is
  correct, but the 5-minute cap remains until a card is added or the
  organization moves to Pay As You Go.
- Known issue: six placeholder talent image names have no PNG; see 1.5
- Billing: Fly Free plan, no card, $1 starter credit; the no-card plan caps
  each Machine at 5 minutes of continuous runtime
- Cost: pending; about $6.70/month for the 1GB iad machine before egress
  after adding a card

## Phase 2 — Static-first preset coverage

Goal: preset browsing should need no backend at all.

- [ ] Fix the six missing placeholder talent icons from Phase 1: add an
  `onError` letter fallback in the category/tile renderers or generate
  placeholder PNGs.
- [ ] Precompute all six contexts:
  `early,mid,late,early-adept,mid-adept,late-adept` with
  `backend/tools/build_frontend_data.py --contexts ...`.
- [ ] Measure raw/gzip size, manifest size, and initial-load impact.
- [ ] Split the manifest per context or trim optional hashes if initial load
  grows too much.
- [ ] Add advanced-display (`show_points`) data to static preset bundles:
  - Extend `PresetTalent` / `PresetTalentVariant` with the advanced description
    and serialized mechanics.
  - Generate them for each mastery variant.
  - Update `frontend/src/data/static/client.ts` and the detail panel.
- [ ] Optional: publish static `GET /talents/{id}` JSON for default/preset
  contexts so the public API can also work without the engine.
- [ ] Update `docs/builder-contract.md`, `docs/builder-perf.md`, fixtures, and
  tests.
- [ ] Acceptance: with the backend down, all six contexts browse, search, and
  show advanced descriptions.

## Phase 3 — Move doll layers off the backend

Goal: remove the largest static payload and egress source from the engine host.

- [ ] Upload the 167.8MiB / 20,505-file doll tree to Cloudflare R2 or an
  equivalent CDN bucket.
- [ ] Add an upload/sync script; keep local generation and the existing
  `sync:player-images` path for development.
- [ ] Set immutable cache headers and CORS on the CDN domain.
- [ ] Point `VITE_IMAGE_BASE` at the CDN.
- [ ] Make dolls optional in `backend/Dockerfile.selfhosted`; drop them from the
  public test image.
- [ ] Optional: convert doll layers to WebP/AVIF and measure.
- [ ] Acceptance: public frontend loads dolls from the CDN; local dev still
  works; backend image shrinks.

## Phase 4 — Character render efficiency

Goal: one network round trip per character change, then local cache hits.

- [ ] Add an IndexedDB cache for rendered descriptions keyed by
  `engineKey + context_key + talent id + show_points + adept`.
- [ ] Clear or version the cache on engine/DLC change.
- [ ] Batch render visible or known talents with `POST /talents`; debounce
  stat/level changes.
- [ ] Optional: include known-talent descriptions in the snapshot response so
  talent switching is local.
- [ ] Use stale-while-revalidate: show cached values, refresh in the background.
- [ ] Measure request counts and update `docs/builder-perf.md`.
- [ ] Acceptance: no stale values after a context change; one batched request
  per debounced edit; repeat visits use the local cache.

## Phase 5 — Shrink the render image

Goal: make cold starts and image pulls cheap.

- [ ] Prototype a description-only ToME tree: keep engine, module talent data,
  thirdparty, and DLC definitions; drop unused gfx/sound/music/font files.
- [ ] Validate all 1,845 descriptions against the full tree; preserve known
  nondeterministic list-order exceptions.
- [ ] Measure image size, startup time, and memory.
- [ ] Make the pruned tree a build option, not the only build.
- [ ] Acceptance: all descriptions match, tests pass, image is materially
  smaller.

## Phase 6 — Edge, TLS, and abuse controls

Goal: global static delivery and a small protected render surface.

- [ ] Put Cloudflare in front of the render origin with a custom domain.
- [ ] Cache immutable static assets aggressively; never cache POST.
- [ ] Rate-limit POST endpoints and `/vault`.
- [ ] Optional: Worker routes for same-origin `/api` and `/images`.
- [ ] Optional: move `/vault` to a Worker or a separate small service; it does
  not need the engine.
- [ ] Confirm DLC source is never exposed by the static plane.
- [ ] Acceptance: HTTPS/CORS work, cache headers are correct, rate limits are
  active, and the origin is hidden.

## Phase 7 — Dynamic multi-region (only if measurements demand it)

Do not start here. One warm origin is enough for a small global audience.

- [ ] Measure p95 latency for character edits by region.
- [ ] If needed, add a second Fly region or evaluate Fly multi-region
  scale-to-zero.
- [ ] Alternative: Cloud Run multi-region behind a global HTTPS load balancer.
- [ ] Compare cost and complexity against a single central origin.
- [ ] Acceptance: measured latency improvement justifies the added cost.

## Phase 8 — Backlog and research

- [ ] Evaluate compiling descriptions into a formula/data pack for a
  zero-backend client. High effort; talent formulas are arbitrary Lua.
- [ ] Do not run the full Lua engine in the browser: it would expose DLC source
  and is a large, complex download.
- [ ] Watch Cloudflare Containers or similar edge-container products; verify
  maturity, image-size support, pricing, and cold-start behavior before
  depending on them.
- [ ] Consider a static-only "browse" deployment if character editing is not
  needed for a given audience.

## Cross-cutting checklist

- [x] Update `docs/deployment.md` with the test topology and actual commands.
- [x] Update `README.md` and `docs/README.md` links when phases land.
- [ ] Keep `docs/builder-contract.md` and `docs/builder-perf.md` current.
- [ ] Keep the image private; never publish DLC source.
- [ ] Add rate limiting before a wide public launch.
- [ ] Record cost, request volume, and cleanup date for every test host.
- [ ] Run backend tests, frontend unit/e2e tests, and a full image smoke test
  before sharing a new URL.

## References

- [`deployment.md`](deployment.md) — current Fly + Pages flow and
  self-contained image details.
- [`../backend/Dockerfile.selfhosted`](../backend/Dockerfile.selfhosted) —
  portable image.
- [`../backend/Dockerfile.fly`](../backend/Dockerfile.fly) — same-origin
  frontend overlay for the Fly test.
- [`../fly.toml`](../fly.toml) — Fly app, VM, health check, and env.
- [`../scripts/deploy-live.sh`](../scripts/deploy-live.sh) — default Fly +
  Pages deploy for runtime changes.
- [`../scripts/deploy-fly-test.sh`](../scripts/deploy-fly-test.sh) — rebuild
  the self-contained base image with Docker/buildx.
- [`../scripts/deploy-pages.sh`](../scripts/deploy-pages.sh) — build and
  publish the static frontend to the separate Pages repo.
- [`../scripts/ensure-crane.sh`](../scripts/ensure-crane.sh) — cached `crane`
  installer for daemonless layer appends.
- [`../scripts/build-backend-image.sh`](../scripts/build-backend-image.sh) —
  image builder with BuildKit named contexts.
- [`../.github/workflows/pages.yml`](../.github/workflows/pages.yml) — Pages
  frontend deployment.
- [`builder-perf.md`](builder-perf.md) — request budgets and static data sizes.
- [`../backend/tools/build_frontend_data.py`](../backend/tools/build_frontend_data.py)
  — static data generator.
