# Builder Wave 6A — Static frontend data and backend-hosted dolls

Status: done 2026-12-03; all cards merged and QA green.
Owner: `builder-orchestrator`.
Scope: two coupled changes:

1. Move the full doll-image set to the backend and keep only talent/class icons
   in the static frontend.
2. Ship the catalog and all preset indexes/category bundles as static frontend
   data so Search works while the backend is down.

This document is the dispatch source for Wave 6A. Use the cards below instead
of `docs/builder-tasks.md` anchors until the wave closes, then record the final
status in the task board.

## Product behavior

When the backend is healthy:

- Search, Browse, Results, filters, Character, Import, Sheet, Talents, and
  Prodigies work as they do today.
- Catalog and the Late/Late-Adept preset bundles are served from static
  frontend data, not `/builder/catalog` or `/builder/presets/*`.
- Early/Mid presets still use the backend preset endpoints until their static
  bundles are added later.
- Character snapshots, vault import, random character, and talent descriptions
  still use the backend.
- Doll images come from the backend; talent/class icons come from the static
  frontend.

When the backend is down:

- Late/Late-Adept Search Browse, Results, category expansion, and filters stay
  usable from static data.
- Early/Mid preset contexts are unavailable until their static bundles exist.
  The UI must not silently switch presets; offer an explicit “switch to Late”
  action.
- Character, Import, Sheet, Talents, and Prodigies are disabled with a clear
  unavailable state.
- Talent detail is disabled. Search results remain a list; clicking a talent
  shows “descriptions unavailable” rather than making a backend request.
- No vault or player listing requests are attempted.
- This is **not** an offline/PWA promise. The static frontend still has to be
  served; only backend availability is lost.

## Decisions

- Full doll set stays full. No image subsetting and no per-vault lazy image
  hosting in this wave.
- Static tracked images remain `talents/` and `class-icons/`. `gfx-*` doll
  layers move to a backend-served directory.
- Catalog and preset data are stored as lazy static JSON under
  `frontend/public/builder-data/`, not imported into the JavaScript bundle.
- Initial static preset coverage is **Late and Late-Adept only**. Early/Mid
  static bundles are deliberately deferred; when the backend is down those
  contexts are unavailable.
- The frontend prefers static data for catalog/presets in every environment.
  Backend catalog/preset endpoints remain available for Early/Mid fallback,
  diagnostics, and other clients.
- Preset categories include per-talent mastery variants, not duplicate talent
  rows. One `talents[]` entry per talent; its optional `masteryVariants[]`
  carries the rendered description for each category common mastery.
- No service worker.
- The app must use `import.meta.env.BASE_URL` for same-origin static assets so
  project-style GitHub Pages paths work.
- Backend-origin doll images use `VITE_IMAGE_BASE`, defaulting to same-origin.
- If the static data engine identity differs from the backend engine identity,
  Search still works but Character/Import/Sheet/Talents/Prodigies are disabled
  with a mismatch banner.

## Preset semantics

The UI labels are Early/Mid/Late, but the contract IDs are `early`, `mid`,
`late`. There are six contexts: each preset with and without Adept.

Current behavior from `backend/preset_service.py` and
`backend/builder_presets.py`:

| Context | Level | Stats | Talent raw level |
| --- | ---: | ---: | ---: |
| `early` / `early-adept` | 10 | 10 | 5 |
| `mid` / `mid-adept` | 25 | 50 | 5 |
| `late` / `late-adept` | 50 | 100 | 5 |

`PresetCategory.category.commonMasteries` is metadata, typically values such as
`[1.0, 1.3]`. Current backend behavior renders **one** row per talent using the
highest common mastery (`max(commonMasteries)`) and `effectiveLevel =
rawLevel * mastery`. Adept is a separate context that changes the rendered
description, not a separate mastery value.

Wave 6A changes preset categories to carry per-mastery variants without
duplicating talent entries:

```json
{
  "category": { "commonMasteries": [1.0, 1.3], "...": "..." },
  "talents": [
    {
      "id": "T_FLAME",
      "name": "Flame",
      "points": 5,
      "mastery": 1.3,
      "rawLevel": 5,
      "effectiveLevel": 6.5,
      "description": "highest-mastery description",
      "masteryVariants": [
        {
          "mastery": 1.0,
          "effectiveLevel": 5.0,
          "description": "mastery 1.0 description"
        },
        {
          "mastery": 1.3,
          "effectiveLevel": 6.5,
          "description": "highest-mastery description"
        }
      ]
    }
  ]
}
```

Rules:

- `talents[]` still has exactly one entry per talent ID.
- Top-level `mastery`, `effectiveLevel`, `description`, and `warnings` mirror
  the highest common mastery for backward compatibility.
- `masteryVariants` is present only when the category has more than one common
  mastery. It is sorted by ascending mastery and includes every value from
  `category.commonMasteries`.
- Each variant is rendered with the same `rawLevel` (5) and the context's Adept
  flag. For non-Adept contexts `effectiveLevel = rawLevel * mastery`; Adept
  contexts keep current renderer semantics (`(rawLevel + 1.5) * mastery`, because
  the renderer adds `1.5 * mastery` when `effective_level` is omitted).
- Generators, validators, and frontend types must accept the optional field.
  Existing consumers that only read the top-level fields keep working.

Initial coverage is **Late and Late-Adept only**; Early/Mid static bundles are
deferred. Late-only means two contexts, not six.

Expected scale for Late-only, from the current 1.7.6 fixture set:

- 390 catalog categories, 389 with engine talent-type IDs.
- 382 categories in the late preset index.
- 2,086 talent entries per late context in the current index.
- 3,257 talent rows per context once each category's mastery variants are
  expanded; 6,514 rows across `late` + `late-adept`.
- Mastery-count distribution across indexed categories: 100 categories have 1,
  273 have 2, 8 have 3, 1 has 4; average 1.76.
- Rough size estimate: 4–6 MiB raw / 1–2 MiB gzip for both late contexts plus
  the catalog. Measure during W6A.3 and replace the estimate.
- Early/Mid would add another four contexts later; do not generate them now.

## Current code map

- Catalog fetch: `frontend/src/app/builder-state.tsx:146`.
- Preset index fetch: `builder-state.tsx:167` through
  `frontend/src/data/presets/client.ts`.
- Preset context helper: `frontend/src/data/presets/context.ts`.
- Backend preset rendering: `backend/preset_service.py` (`PRESET_LEVELS`,
  `PRESET_STATS`, `PRESET_TALENT_LEVEL`).
- Preset contexts and cache keys: `backend/builder_presets.py`.
- Image sync and scopes: `scripts/sync-images.py`.
- Static image roots: `frontend/public/images/talents/` and
  `frontend/public/images/class-icons/`.
- Doll URL roots: `frontend/src/features/character/avatar/avatar.tsx:82`.
- Vault layer filtering: `frontend/src/features/character/import/character-import.tsx:62`.
- API base: `frontend/src/lib/api.ts:51`.
- Backend static serving: `backend/server.py:788`.

## Static data layout

Generate committed files under:

Initial committed layout (Late-only):

```text
frontend/public/builder-data/
  manifest.json
  catalog.json
  presets/
    late/index.json
    late/category/<slug>.json
    late-adept/index.json
    late-adept/category/<slug>.json
```

Early/Mid directories are intentionally absent until a later wave. The
manifest advertises only the contexts that exist.

`manifest.json` is the only unversioned entry point. Proposed shape:

```json
{
  "schema": 1,
  "engine": {"version": "1.7.6", "dlcHash": "56056ea6", "dlcs": ["..."]},
  "dataVersion": "<sha256 over catalog + all preset files>",
  "catalog": {"path": "catalog.json", "bytes": 0, "sha256": "..."},
  "presetContexts": ["late", "late-adept"],
  "presets": {
    "late": {
      "index": {"path": "presets/late/index.json", "bytes": 0, "sha256": "..."},
      "categories": {
        "spell/fire": {"path": "presets/late/category/spell-fire.json", "bytes": 0, "sha256": "..."}
      }
    }
  }
}
```

Rules:

- Canonical JSON: sorted keys, two-space indent, UTF-8, one trailing newline.
- No absolute paths, timestamps that change per run, or environment-specific
  values inside the data. Use `dataVersion`, not wall-clock time, for identity.
- Keep contract shapes exactly as `docs/builder-contract.md` defines them.
- `catalog.json` and each `index.json` carry their `engine` block.
- Every generated category must appear in its context index and vice versa.
- The data generator runs with a ToME tree; the frontend build must not need
  one.

Runtime paths:

- Same-origin base: `import.meta.env.BASE_URL + "builder-data/"`.
- Fetch `manifest.json` with `cache: "no-cache"`.
- Fetch data files with `?v=<dataVersion>` to survive stale Pages caches.
- Category files are lazy: loaded only when a category expands or a result
  detail needs the bundle.
- Search index remains client-built from the catalog; no extra fuzzy-index
  file.

## Image layout

Static frontend:

```text
frontend/public/images/talents/        tracked
frontend/public/images/class-icons/    tracked
```

Backend only:

```text
<DOLL_IMAGES_DIR>/gfx-tome/shockbolt/player/...
<DOLL_IMAGES_DIR>/gfx-ashes/shockbolt/player/...
<DOLL_IMAGES_DIR>/gfx-cults/shockbolt/player/...
<DOLL_IMAGES_DIR>/gfx-orcs/shockbolt/player/...
<DOLL_IMAGES_DIR>/gfx-possessors/shockbolt/player/...
```

- `scripts/sync-images.py --player-only --dest <DOLL_IMAGES_DIR>` produces the
  backend set.
- The backend serves `GET /images/gfx-*` from `DOLL_IMAGES_DIR`.
- `VITE_IMAGE_BASE` is the backend origin (or empty for same-origin).
- `dollImageUrl(path)` = `VITE_IMAGE_BASE + path`; `path` starts with
  `/images/gfx-`.
- `staticImageUrl(path)` uses `BASE_URL` for talent/class icons.
- No frontend build step copies `gfx-*`.
- Full set is still 20,505 files / 167.8 MiB in the backend image or volume.

## Size and performance budget

Measure during W6A.3 and record in `docs/builder-perf.md`.

- Catalog gzip: existing reference 105 KiB.
- One preset index gzip: existing reference 6.9 KiB.
- One category bundle with mastery variants gzip: target ≤ 5 KiB; fail the
  size report above 15 KiB unless the category is unusually large and the
  exception is documented.
- Total Late-only committed static data: target ≤ 8 MiB raw / ≤ 2 MiB gzip.
- Initial Search data requests: manifest + catalog + late index; target
  ≤ 125 KiB gzip.
- Expanded category request: target ≤ 5 KiB gzip.
- JavaScript bundle must not grow by the data payload.
- Pages `dist` without dolls: target ≤ 30 MiB including icons and Late data.
- Backend doll set: 167.8 MiB, not counted against the frontend bundle.
- Early/Mid static bundles are future work; re-measure the total when added.

If the total exceeds budget, split by context first (load only the current
context's category files; indexes are already per-context). Do not preload all
categories into one JavaScript asset.

## Task cards

### W6A.1 — Freeze contract and wave decisions

- Size: S
- Depends: —
- Parallel: no, do first
- Write: `docs/builder-contract.md`, `docs/builder-plan.md`,
  `docs/builder-tasks.md`, `docs/builder-wave6a-plan.md`,
  `frontend/src/lib/types.ts`
- Read: contract §Catalog/§Preset bundles; plan §4.4; this document.
- Do not read: implementation files except the code map above.
- Output:
  - Add a contract section for the static data manifest, URL layout, engine
    identity, and `?v=<dataVersion>` rule.
  - Record the backend-down route policy and the “static data is preferred”
    rule.
  - Record the image-origin split and `VITE_IMAGE_BASE`.
  - Add optional `PresetTalent.masteryVariants` to the preset contract and
    `frontend/src/lib/types.ts`: one entry per category common mastery, with
    the top-level fields mirroring the highest mastery.
  - Record that Wave 6A statically caches **Late and Late-Adept only**; Early
    and Mid fall back to the backend until a later wave.
  - Add the Wave 6A pointer and task list to `docs/builder-tasks.md`.
- Accept: document review; `cd frontend && npm run typecheck`.
- Context: S

### W6A.2a — Backend preset mastery variants

- Size: M
- Depends: W6A.1
- Parallel: yes, before W6A.2b
- Write: `backend/preset_service.py`, `backend/builder_presets.py`,
  `backend/test_preset_service.py`, `backend/tools/validate_fixtures.py`
- Read: `backend/preset_service.py` category document path;
  `backend/builder_presets.py` `make_category`; contract `masteryVariants`;
  `backend/test_preset_service.py`; `check_preset_category` in the validator.
- Do not read: frontend app files or E2E.
- Output:
  - Render every category `commonMasteries` value at `rawLevel = 5` for the
    requested context/Adept flag.
  - One `talents[]` row per talent ID. Top-level `mastery`, `effectiveLevel`,
    `description`, and `warnings` mirror the highest mastery.
  - Add optional `masteryVariants[]`, sorted ascending, only when the category
    has more than one common mastery. Each variant carries `mastery`,
    `effectiveLevel`, `description`, and optional `warnings`.
  - Preserve existing cache keys and error behavior.
  - Extend `check_preset_category` to validate optional `masteryVariants`
    entries (`mastery`, `effectiveLevel`, `description`, optional `warnings`).
  - Tests cover single-mastery categories (no variants array), multi-mastery
    ordering, top-level mirroring, Adept descriptions, warning propagation, and
    one request per mastery (no duplicate talent rows).
- Accept: `python3 -m unittest backend.test_preset_service -v`;
  `python3 -m py_compile backend/preset_service.py backend/builder_presets.py`.
- Context: M

### W6A.2b — Static data generator

- Size: M
- Depends: W6A.2a
- Parallel: yes, with W6A.6/W6A.7
- Write: `backend/tools/build_frontend_data.py`,
  `backend/test_build_frontend_data.py`
- Read: `backend/preset_service.py` (category documents),
  `backend/builder_presets.py` (`make_index`, `make_category`, cache keys),
  `backend/tools/build_presets.py`, `backend/tools/validate_fixtures.py`.
- Do not read: frontend app files or E2E.
- Output:
  - CLI: `python3 backend/tools/build_frontend_data.py [--check]
    [--verify] [--out-dir PATH] [--contexts ...]`.
  - Default contexts: `late,late-adept`. `--contexts early,...` remains
    available for a later expansion but is not run in Wave 6A.
  - Generate the catalog document, the requested indexes, every category
    bundle, and `manifest.json` with sizes and sha256 hashes.
  - Reuse the existing preset service/renderer semantics, including
    `masteryVariants`; do not fork contract shapes.
  - `--check` requires ToME and compares regenerated bytes with checked-in
    data.
  - `--verify` requires no engine: validates manifest presence, hashes,
    counts, index/category cross-links, engine identity consistency, context
    coverage, and contract shapes.
  - Deterministic output; repeated runs are byte-identical.
  - Unit tests cover manifest integrity, missing/orphan category detection,
    deterministic bytes, `masteryVariants` preservation, and `--verify`
    failure paths.
- Accept: `python3 -m unittest backend.test_build_frontend_data -v`;
  `python3 -m py_compile backend/tools/build_frontend_data.py`;
  `python3 backend/tools/build_frontend_data.py --out-dir /tmp/w6a-data
  --contexts late,late-adept` against the local ToME tree.
- Context: M

### W6A.3 — Generate and commit Late-only static data

- Size: S
- Depends: W6A.2b
- Parallel: no, after generator
- Write: `frontend/public/builder-data/**`
- Read: generator help, manifest schema in this document.
- Do not read: frontend feature code.
- Output:
  - Run the generator for `late,late-adept` only against ToME 1.7.6 + all DLC.
  - Commit only the generated JSON and manifest; no scripts beyond W6A.2b.
  - Report total files, raw bytes, gzip bytes, category counts, mastery-variant
    counts, and the largest category bundle.
  - Run `--verify` after generation.
  - If total Late-only data exceeds 8 MiB raw / 2 MiB gzip, stop and report
    before merging.
- Accept: `python3 backend/tools/build_frontend_data.py --verify`;
  `python3 backend/tools/build_frontend_data.py --check --contexts
  late,late-adept` (with ToME); size report recorded in the handoff.
- Context: S

### W6A.4 — Static data client

- Size: M
- Depends: W6A.3
- Parallel: yes, after data shape is frozen
- Write: `frontend/src/data/static/**`, `frontend/src/data/presets/client.ts`,
  `frontend/src/data/presets/client.test.ts`,
  `frontend/src/data/presets/index.ts`
- Read: `frontend/src/data/presets/context.ts`, `client.ts`;
  `frontend/src/lib/types.ts` (§Catalog/§Preset); static manifest schema.
- Do not read: app shell, backend renderer, E2E.
- Output:
  - `StaticDataClient` loads `manifest.json`, catalog, indexes, and lazy
    category bundles from `BASE_URL + builder-data/`.
  - Validate engine identity and `dataVersion`; reject malformed manifests.
  - Inject a transport/base into `PresetBundleClient` so static and network
    modes share cache/dedup logic. Static mode is the default for the app.
  - Treat contexts missing from the static manifest as `static-miss`; the app
    may fall back to the backend for Early/Mid while healthy.
  - Keep `masteryVariants` optional in the parsed data; existing consumers
    read the top-level max-mastery fields.
  - Keep existing `backend-down`/`cached-miss` result types; add
    `static-miss` or map missing static files to a clear error.
  - Tests cover manifest loading, catalog/index/category fetch URLs, `?v=`
    propagation, lazy loading, malformed data, missing Early/Mid contexts,
    `masteryVariants` passthrough, and no backend calls.
- Accept: `cd frontend && npm test -- --run
  src/data/presets src/data/static`; `npm run typecheck`.
- Context: M

### W6A.5 — Wire static data, health, and route guards

- Size: L
- Depends: W6A.4
- Parallel: no, integration owner
- Write: `frontend/src/app/builder-state.tsx`, `frontend/src/app/shell.tsx`,
  `frontend/src/app/router.tsx`, `frontend/src/app/screens/search.tsx`,
  `frontend/src/lib/api.ts`, related `.test.tsx` files.
- Read: `builder-state.tsx` catalog/preset/snapshot effects;
  `router.tsx`; `shell.tsx`; `docs/builder-contract.md` §Errors/§Health;
  W6A.4 public API.
- Do not read: unrelated feature internals; backend renderer.
- Output:
  - Boot loads the static catalog and the Late/Late-Adept indexes; no
    `/builder/catalog` request in the normal path.
  - Late/Late-Adept use static indexes and category bundles. Early/Mid use the
    backend preset endpoints while the backend is healthy; they are not part of
    the initial static manifest.
  - Add backend health state (`unknown|up|down`) using `/health` with a bounded
    timeout; probe on boot, on window focus/online, and after a backend request
    fails. No tight polling.
  - Expose `backendAvailable`, `staticContexts`, and static data engine mismatch
    to the shell.
  - Backend down: Late/Late-Adept search Browse/Results/filters remain;
    Character, Import, Sheet, Talents, Prodigies, and talent detail show an
    unavailable state.
  - Backend down with Early/Mid selected: do not fetch; show “only Late is
    cached” with an explicit switch-to-Late control.
  - Backend up but engine mismatch: search remains; character/talent features
    are disabled with a mismatch message.
  - Keep direct URL behavior safe: no blank screen, no request storm.
  - Tests for boot with static Late data, Early/Mid backend fallback,
    backend-down Late search, backend-down Early/Mid unavailable state,
    mismatch, and recovery when `/health` succeeds again.
- Accept: `cd frontend && npm test -- --run`; `npm run build`.
- Context: L

### W6A.6 — Image URL helper and feature adoption

- Size: M
- Depends: W6A.1
- Parallel: yes, with W6A.2a/W6A.2b
- Write: `frontend/src/lib/assets.ts` (new),
  `frontend/src/features/search/results/results-list.tsx`,
  `frontend/src/features/search/detail/talent-detail-panel.tsx`,
  `frontend/src/features/character/avatar/avatar.tsx`,
  `frontend/src/features/character/import/character-import.tsx`,
  matching tests.
- Read: `frontend/src/lib/api.ts:51`; image path usage above;
  `docs/builder-contract.md` §Vault.
- Do not read: backend server, sync script, app shell.
- Output:
  - `staticImageUrl(path)` uses `BASE_URL` for talent/class icons.
  - `dollImageUrl(path)` uses `VITE_IMAGE_BASE` for `/images/gfx-*`; empty
    base means same-origin.
  - Replace every hardcoded `/images/...` in the listed files.
  - Keep vault layer validation and ordering unchanged.
  - Tests cover empty/custom image base, trailing slashes, project-style
    base paths, and both icon types.
- Accept: `cd frontend && npm test -- --run`; `npm run build`.
- Context: M

### W6A.7 — Backend doll image route and sync destination

- Size: M
- Depends: W6A.1
- Parallel: yes, with W6A.2a/W6A.2b
- Write: `backend/server.py`, `backend/test_server_images.py`,
  `scripts/sync-images.py`, `scripts/test_sync_images.py`
- Read: `backend/server.py` static serving; `scripts/sync-images.py`
  (`collect_pairs`, scope flags, `PUBLIC_IMAGES`); deployment env in
  `AGENTS.md`.
- Do not read: frontend app files.
- Output:
  - Add `--dest`/`DOLL_IMAGES_DIR` to player-only sync so `gfx-*` can be
    generated outside `frontend/public`.
  - Remove any generated `frontend/public/images/gfx-*` from the frontend tree
    as part of the migration; the frontend build must never copy them.
  - Backend serves `/images/gfx-*` from `DOLL_IMAGES_DIR`; default can be
    `backend/.runtime/images` or an env-configured path.
  - Reject traversal and non-`gfx-*` paths; set correct content types and
    long-lived immutable cache headers; return 404, not SPA fallback.
  - Add `engine` identity (`version`, `dlcs`, `dlcHash`) to `/health` for the
    static-data mismatch check.
  - Tests for traversal, missing files, content type, cache header, engine
    block, and unchanged static talent/class icon serving.
- Accept: `python3 -m unittest backend.test_server_images -v`;
  `python3 -m unittest discover -s backend -p 'test_*.py'`;
  `curl -I localhost:8000/images/gfx-tome/shockbolt/player/human_male/base_01.png`.
- Context: M

### W6A.8 — Build, Pages, and deployment docs

- Size: M
- Depends: W6A.5, W6A.6, W6A.7
- Parallel: no, after integration
- Write: `frontend/package.json`, `vite.config.ts`,
  `.github/workflows/pages.yml` (new), `backend/Dockerfile` (new, if Docker is
  the deployment target), `README.md`, `AGENTS.md`, `docs/deployment.md` (new),
  `docs/builder-perf.md`
- Read: W6A.5/W6A.6/W6A.7 handoffs; `AGENTS.md` §Run.
- Do not read: feature internals beyond public config.
- Output:
  - Frontend build no longer copies `gfx-*`; tracked talent/class icons and
    `builder-data/` are included.
  - Add a prebuild guard that fails with a clear message if
    `frontend/public/images/gfx-*` exists, so a stale local doll tree cannot
    leak into `dist`.
  - Add a Pages build path with `VITE_API_BASE` and `VITE_IMAGE_BASE`; no ToME
    tree required for the frontend build.
  - Backend image build runs `sync-images.py --player-only --dest ...` and sets
    `DOLL_IMAGES_DIR`.
  - Document local dev: static images tracked; backend doll sync separate.
  - Document Pages base path, CORS, HTTPS/mixed-content requirement, and the
    full-doll-set backend storage cost.
  - Update performance numbers and the icon/data audit.
- Accept: `cd frontend && TOME_ROOT=/nonexistent npm run build`;
  `test -f frontend/dist/builder-data/manifest.json`;
  `test -f frontend/dist/images/talents/fireflash.png`;
  `test ! -d frontend/dist/images/gfx-tome`;
  docs review.
- Context: M

### W6A.9 — Offline search and image-origin QA

- Size: M
- Depends: W6A.5, W6A.6, W6A.7, W6A.8
- Parallel: no, final
- Write: `frontend/e2e/wave6a.spec.ts` (new),
  `frontend/e2e/wave4.spec.ts` (only if selectors change),
  `frontend/e2e/wave5.spec.ts` (only if selectors change),
  `docs/builder-perf.md`
- Read: existing E2E helpers and request-count patterns.
- Do not read: backend renderer internals.
- Output:
  - Mock/abort `/health`, `/builder/*`, `/talents*`, `/vault`, and `/players*`.
  - Assert Late/Late-Adept Search boot, Browse expansion, filters, and results
    work from static data; assert catalog/preset requests hit `/builder-data/`
    only.
  - Assert one row per talent in Browse even when the bundle carries
    `masteryVariants`.
  - Assert Early/Mid use backend preset endpoints while healthy, and show the
    unavailable/switch-to-Late state while backend is down.
  - Assert talent detail, Character, Import, Sheet, Talents, and Prodigies show
    disabled/unavailable states.
  - Assert talent icons load from frontend origin and doll images are not
    requested while backend is down.
  - With backend up, assert doll images use `VITE_IMAGE_BASE` and talent/class
    icons use `BASE_URL`.
  - Measure static data request counts and sizes; update the Late-only perf
    budget.
- Accept: `cd frontend && npm test -- --run`; `npm run test:e2e`;
  `npm run build`; `python3 -m unittest discover -s backend -p 'test_*.py'`.
- Context: M

## Dispatch order

```text
W6A.1
  -> W6A.2a -> W6A.2b -> W6A.3 -> W6A.4 -> W6A.5
  -> W6A.6
  -> W6A.7
W6A.5 + W6A.6 + W6A.7 -> W6A.8 -> W6A.9
```

Parallel groups:

1. W6A.1 alone.
2. W6A.2a alone; W6A.6 and W6A.7 may start after W6A.1.
3. W6A.2b after W6A.2a; W6A.3 after W6A.2b; W6A.4 after W6A.3.
4. W6A.5 after W6A.4.
5. W6A.8 after 5/6/7; W6A.9 last.

## Shared-file ownership

Integration owner only:

- `backend/server.py`
- `frontend/src/app/builder-state.tsx`, `shell.tsx`, `router.tsx`
- `frontend/src/lib/api.ts`, `frontend/src/lib/types.ts`
- `frontend/package.json`, `vite.config.ts`
- global CSS tokens and `docs/builder-contract.md`

W6A.5, W6A.7, and W6A.8 are integration-owner cards for this reason. Do not
let a child edit those files through an image or data task.

## Risks and stop conditions

- **Data size**: if Late-only static data exceeds 8 MiB raw / 2 MiB gzip, stop
  and report before merging W6A.3. The estimate is ~4–6 MiB raw / 1–2 MiB gzip;
  Early/Mid would add substantially more later.
- **Mastery variants**: one talent row per ID, variants nested under
  `masteryVariants`. Do not emit duplicate IDs; Browse keys and hit lookups
  assume unique talent IDs.
- **Early/Mid coverage**: they are not statically cached in Wave 6A. Do not
  claim they work with the backend down; show the switch-to-Late state.
- **Engine mismatch**: never enable character features against stale static
  data. Disable and show the mismatch.
- **Pages base path**: all static URLs must use `BASE_URL`; do not reintroduce
  root-absolute `/images/...` or `/builder-data/...`.
- **Doll availability**: full set lives on the backend. If the backend image
  does not include `DOLL_IMAGES_DIR`, vault/created avatars will 404 even
  though search works.
- **No service worker**: do not promise offline operation; only backend-down
  operation with a live static frontend.
- **Generated data review**: review the manifest and size report, not all 764
  Late category files. Use `--verify` and a sample of category bundles.

## Close-out

Wave 6A is done when:

- Late/Late-Adept Search works with `/health` and all `/builder/*` requests
  blocked; Early/Mid show the switch-to-Late state.
- Character/Import/Sheet/Talents/Prodigies/talent detail are disabled with a
  usable message while backend is down.
- Frontend build without ToME includes catalog, Late/Late-Adept indexes, all
  Late category bundles (with mastery variants), talent icons, and class icons.
- Frontend build does not include `gfx-*`.
- Backend serves the full `gfx-*` set and reports engine identity in `/health`.
- Performance/size budgets are recorded in `docs/builder-perf.md`.
- `docs/builder-tasks.md` has the final status and any follow-ups.
