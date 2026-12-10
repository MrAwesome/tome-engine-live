# Builder performance

Measured 2026-12-01/10 against ToME 1.7.6 with all four DLCs on the local
development machine. Numbers are single-process, warm-cache samples and are
meant as budgets/regression signals, not guarantees.

## Request budgets

| Request | Body | gzip reference | Warm wall time | Notes |
| --- | ---: | ---: | ---: | --- |
| `GET /builder/catalog` | 849,338 B | 105,034 B | 106 ms | server-side catalog cache after first worker call; Wave 10 adds 187 `no_unlearn_last` flags |
| `GET /builder/presets/early/index.json` | 83,624 B | ~7.3 KB | 60 ms | first call; later calls are memory-cached; includes the synthetic render context |
| `GET /builder/presets/*/category/*.json` | 2–4 KB | <1 KB | 7–14 ms cold, ~1 ms cached | worker renders one category; immutable ETag |
| `POST /builder/snapshot` | ~6 KB | 1.3 KB | 5 ms | empty character; scales with op count |

The Wave 10 baseline bundle is 557.74 KB raw / 165.86 KB gzip JavaScript
(2,516.40 KB source map), 84.24 KB raw / 11.27 KB gzip CSS, and a 0.61 KB
`index.html` (0.35 KB gzip), plus the static `builder-data` files. Measured
2026-12-10 on the final Wave 10 tree; `vite build` transforms 139 modules and
finishes in 314 ms after `tsc --noEmit`. Wave 10 adds +7.98 KB raw / +2.01 KB
gzip JS and +2.15 KB raw / +0.26 KB gzip CSS versus Wave 9 (549.76 KB /
163.85 KB JS, 82.09 KB / 11.01 KB CSS): save/recovery, reload, saved-row
actions, sheet links, and elixir UI cost JS; the extra controls add CSS. The six
committed stat PNGs add 22,602 B raw outside the bundle. The measured Wave 10
build remains the fallback regression reference. Vite's `>500 kB` chunk warning
is unchanged: no code splitting was added. The preset index is still small
enough to fetch on every context change; category bundles are fetched only when
a bucket expands or a talent detail opens.

Wave 11 measured 2026-12-10 after the shared category pane, Save wiring, deep
links, and Search icon work: **565.82 KB raw / 167.94 KB gzip JavaScript**
(2,551.56 KB source map), **87.71 KB raw / 11.61 KB gzip CSS**, and the same
0.61 KB `index.html`. That is +8.08 KB raw / +2.08 KB gzip JS and +3.47 KB raw /
+0.34 KB gzip CSS versus Wave 10. The shared detail pane, route helpers, and
copy fallback account for the JS; the category-pane controls and mastery layout
account for the CSS. The Wave 11 build is the regression budget. Vite still
warns about the single >500 kB chunk; no code splitting was added.

Full suite on the same tree: Vitest 519 tests in 52 files and Playwright 110
test slots across the desktop and 360x640 mobile projects (104 passed, 6
intentionally project-skipped, 23.0 s). Wave 9 adds six flows: five desktop-only
(panes, chrome copy, fine-pointer stat rail, mechanics, desktop screenshot) and
one mobile-only (coarse stat rail plus its screenshot). The e2e suite
mocks builder responses and static data and needs no Python worker.

Wave 11 final suite: **631 Vitest tests in 60 files**; Playwright 128 slots
across desktop and 360x640 (113 passed, 15 intentionally project-skipped);
backend 210 tests with 5 skipped. The Wave 11 e2e file adds the shared category
pane, deep-link round trips, mechanics order/label, stat rail density/base
values, Search icons/Adept placement, and the six Wave 11 screenshots. The
suite still mocks builder responses and static data.

Wave 6C request-count changes (mocked Playwright flows):

| Flow | Counted requests | Budget effect |
| --- | --- | --- |
| Search landing | static catalog/manifest + 1 Early index; 0 `/builder/catalog` | unchanged from Wave 6A/6B static boot |
| Character → Import (default tab) | no new request from opening the tab | replaces the former top-level Import route |
| One-step vault URL import | 1 `/vault`, 0 `/players`, 1 snapshot, 5 `/images/gfx-*`, 1 class icon | unchanged API budget; class icon was Wave 6B |
| Username listing | 1 `/players/{username}/characters` | unchanged listing budget |
| Late “Start from this preset” | static Late bundle + 1 snapshot; 0 backend preset/catalog | new document path; no extra preset fetch |
| Search Adept toggle | 1 new preset index + 1 category bundle for the open detail | unchanged Adept context-switch budget |
| Backend down→up | 1 `/players` listing, 1 `/health` per simulated wake (no polling) | no retry storm; banner clears on the next successful probe |

Viewports: Playwright desktop Chrome (1280×720) and Pixel 5 at 360×640; the
Wave 4/5/6A/6B specs set 1280×900 explicitly. Full-suite measurements on this
worktree: Vitest 446 tests in 50 files (4.61 s) and Playwright 94 tests across
the two projects (17.2 s). No static-data/index build was run for Wave 6C.

### Mocked e2e flow request counts (pre-Wave 6A backend path)

The table below records the pre-Wave 6A backend-preset path and is kept for
history. With Wave 6A the catalog and Late/Late-Adept indexes/categories come
from `builder-data/`, so the catalog/index columns are now 0 for those flows;
`frontend/e2e/wave6a.spec.ts` asserts the static path.

Measured 2026-12-01 by `frontend/e2e/wave4.spec.ts` and
`frontend/e2e/wave5.spec.ts` against the checked-in fixtures on Chromium
(Playwright desktop and 360x640). Counts include the development server's React
StrictMode duplicate catalog fetch; production builds fetch the catalog once.

| Flow | catalog | preset index | category | snapshot | `/vault` | images | Budget check |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Landing / search | 2 | 1 | 0 | 0 | 0 | 0 | no category, snapshot, or image |
| `#/talent/T_FIREFLASH` (desktop split) | 2 | 1 | 1 | 0 | 0 | 1 talent icon | one category bundle, one icon |
| `#/search/category/spell%2Ffire` | 2 | 1 | 1 | 0 | 0 | 0 | one category bundle |
| `#/talent/T_FIREFLASH` (360x640) | 2 | 1 | 1 | 0 | 0 | 1 talent icon | one category bundle, one icon |
| Create character (Cornac/Arcane Blade/Female) | 2 | 1 | 0 | 1 | 0 | 5 avatar layers | one snapshot, five doll layers |
| Rename saved character and reopen | 2 | 1 | 0 | 2 | 0 | 5 avatar layers | one snapshot on create, one on reopen |
| Combined race/class picker labels | 2 | 1 | 0 | 0 | 0 | 0 | picker groups only; no fetch |
| Header character menu (Early/Mid/Late Game) | 2 | 1 | 0 | 0 | 0 | 0 | menu is client-side; no preset swap |
| Search Adept toggle | 2 | 2 | 0 | 0 | 0 | 0 | adds one `early-adept` index fetch |
| Character `Saved` subtab, then reload | 4 | 2 | 0 | 0 | 0 | 0 | one shell boot per load; tab from `localStorage` |
| One-step vault URL import (Debuffy) | 2 | 1 | 0 | 1 | 1 | 5 avatar layers | one vault, one snapshot, no `/players/*` listing |
| Bad vault URL | 2 | 1 | 0 | 0 | 1 | 0 | inline error, typed URL kept, character untouched |
| Replace prompt: Cancel, then Replace without saving | 2 | 1 | 0 | 2 | 2 | 10 avatar layers | one snapshot on create, one after replace |

The mock fixture bodies used by these flows remain within the request budgets
above: catalog 840,187 B, preset index 77,117 B, category 2,298 B, snapshot
6,357 B, and vault 4,887 B.

Wave 7 request-count change: the preset index now carries the synthetic
`player`/`derived` context inline, so static Late/Late-Adept keeps the “no
backend preset GET” guarantee. Opening a talent detail in preset mode adds one
`POST /talents/{id}` with `show_points: true`; when the backend is unavailable
the static single-level description is used with no extra request. The
`GET /builder/presets/{context}/context.json` endpoint remains the fallback for
clients or indexes without inline context. Character-mode details keep the
existing single `POST /talents/{id}` and add `show_points: true` to it.

Wave 8 request-count changes (Talents tab, mocked Playwright flows, 2026-12-09).
Measured against the production bundle with `vite preview` (no React StrictMode)
after importing the Debuffy vault fixture, which yields two known categories and
10 grid tiles:

| Flow | Counted requests | Budget check |
| --- | --- | --- |
| Open Talents, 1280x720 | 1 `POST /talents/{id}` for the auto-selected talent; 11 `GET /images/talents/*` (10 grid tiles + 1 detail icon); 0 catalog/preset/snapshot | no per-tile descriptions, no extra data fetch |
| Open Talents, 360x640 | 1 `POST /talents/{id}`; 4 `GET /images/talents/*` (active Class panel only); 0 catalog/preset/snapshot | mobile loads only the visible step's icons |
| Select another talent | 1 `POST /talents/{id}` (`show_points: true`) | replaces the open detail; no bundle or catalog fetch |
| Add one point | 1 `POST /builder/snapshot` (180 ms debounce) + 1 `POST /talents/{id}` | raw-level change re-renders the detail once |
| Hover 8 grid tiles | 0 requests | contract: hover may preview but never fetches a description |
| Mobile tile tap (coarse) | 1 `POST /talents/{id}` | tap opens the detail panel; no add |
| Mobile detail `+` | 1 `POST /builder/snapshot` + 1 `POST /talents/{id}` | same as desktop point change |

The dev server doubles the mount-time description POST (two `POST /talents/T_ADEPT`
on open) because React StrictMode runs the effect twice; the production build
issues one. The auto-selected talent is the first key in `snapshot.known.talents`
here (`T_ADEPT`), which is not in the visible Class step, so one description is
fetched for a talent the user cannot see until selecting it. Unit tests and the
talents-tab e2e flows cover the rest of the interaction budget; each icon is
requested once per render and stays `loading="lazy"`.

Wave 9 request-count changes (Talents stat rail, mocked Playwright flows,
2026-12-09). Measured with `frontend/e2e/wave9.spec.ts` after the import snapshot
settles, so the import's debounced snapshot is not counted:

| Flow | Counted requests | Budget check |
| --- | --- | --- |
| Open Talents, 1280x720 | 2 `POST /talents/{id}` (dev StrictMode duplicate; 1 in production); 6 `GET /images/stats/*`; 10 `GET /images/talents/*`; 0 snapshot/catalog/preset | 10 talent icons: 10 visible grid tiles, with the detail icon reusing the visible `T_WING_BUFFET` URL |
| Open Talents, 360x640 | 2 `POST /talents/{id}` (dev StrictMode duplicate); 6 `GET /images/stats/*`; 0 talent icons; 0 snapshot/catalog/preset | mobile opens on the Stats step; Class/Generic images load only when their step is selected |
| Hover or focus a stat, desktop | 0 requests | stat detail is local; no description fetch |
| Add/remove one stat, desktop or mobile | 1 `POST /builder/snapshot`; 0 `POST /talents/{id}` | stat-only change does not re-render a talent description |
| Coarse stat tap | 0 requests until the footer `+`; then 1 snapshot | tap switches to the stat detail, footer `+` spends the point |

The six stat icons are `strength.png` 3,447 B, `dexterity.png` 3,959 B,
`constitution.png` 3,579 B, `magic.png` 4,666 B, `willpower.png` 3,173 B, and
`cunning.png` 3,778 B: 22,602 B total. They are static committed PNGs loaded
lazily, one request each per Talents mount, and not part of the JS/CSS bundle.

Wave 6B request-count changes: a loaded character's shared identity header adds
one same-origin class-icon request per rendered identity (for example
`/images/class-icons/berserker_128_bg.png`). Search is the landing route and
Import is Character's default tab; a username listing adds one
`/players/{username}/characters` request, a row import then follows the normal
`/vault` plus snapshot path, and “Go to vault” opens the external URL without an
API request. The historical table above predates the identity icon, so its
`/images` totals are one lower per loaded character; the existing Wave 4/5
doll-layer assertions now count `/images/gfx-` specifically to keep their
original intent.

## Preset browsing

- Index and category responses are immutable per
  `version + dlcHash + context + categoryId`; the server sets
  `Cache-Control: public, max-age=31536000, immutable` and a strong `ETag`.
  `If-None-Match` returns `304`.
- Wave 6A static Late/Late-Adept bundles are committed under
  `frontend/public/builder-data/`, so those contexts browse during a cold page
  reload and with the backend down. Early/Mid still use the backend preset
  endpoints while healthy.
- The client keeps an in-memory index/category cache for network presets. After
  one successful load, cached categories still render after the backend drops;
  uncached Early/Mid categories return `cached-miss`.
- There is no service worker and no promise of offline operation. Static files
  must still be served; only backend availability is optional.
- Early/Mid presets replay their own synthetic level/stat context on the server
  (10/10, 25/50, 50/100). Static Late/Late-Adept categories carry the same
  engine-rendered descriptions with per-mastery variants.

## Preset-only path

Search is the landing route, and neither Search nor Character → Import posts a
snapshot in preset-only mode. Adept toggles the context and swaps the preset
index/category bundle without materialising a character. The first non-preset
edit creates a character and only then does the shell start
`POST /builder/snapshot` (180 ms debounce).

## Static builder data (Wave 6A)

Late-only static data measured 2026-12-03 by
`backend/tools/build_frontend_data.py` against ToME 1.7.6 + all four DLCs:

| Artifact | Raw | gzip | Notes |
| --- | ---: | ---: | --- |
| Total `frontend/public/builder-data/` | 6,216,170 B (5.93 MiB) | 1,181,821 B (1.13 MiB) | 782 files; within 8 MiB / 2 MiB budget |
| `catalog.json` | 850,077 B | 105,351 B | matches the backend catalog reference; includes 187 `no_unlearn_last` flags |
| `presets/late/index.json` | 83,624 B | 7,325 B | 389 categories plus the synthetic render context |
| `presets/late-adept/index.json` | 78,476 B | 6,971 B | 389 categories |
| Category bundle | 2–47 KB | 904 B gzip for `spell-fire`; 6,099 B worst case | 778 bundles; 0 exceed the 15 KiB gzip fail line |
| Manifest | 176,978 B | 45,690 B | catalogue of per-file bytes + sha256 |

Per context: 389 categories, 2,087 talent rows, 1,131 rows carry
`masteryVariants` (2,302 variant rows). The catalog mastery distribution is 108
single-mastery, 273 two, 8 three, and 1 four. Initial search load is manifest +
catalog + one index = 1,110,679 B raw / 158,366 B gzip (154.7 KiB); an expanded
`spell/fire` bundle is 4,843 B / 904 B gzip and the worst category stays under
6.1 KB gzip. This exceeds the plan's 125 KiB initial-load target by ~30 KiB,
mostly the per-file sha256 manifest (45,690 B gzip); accepted for Wave 6A with a
follow-up to slim the manifest (or drop category hashes from the entry point) in
a later wave. The 8 MiB raw / 2 MiB gzip total budget still passes. Data files carry `?v=<dataVersion>`; `manifest.json` is `no-cache`.

`frontend/dist` without dolls is 26 MiB / 2,676 files, within the 30 MiB Pages
target. The JavaScript bundle is unchanged by the data payload.

## Build-time image sync

`npm run build` now runs `scripts/check-no-doll-images.py` through the
`prebuild` hook. It fails with a clear message if
`frontend/public/images/gfx-*` exists, so a stale local doll tree cannot leak
into `dist`. Doll layers are generated for the backend instead:

- `npm run sync:player-images` runs `scripts/sync-images.py --player-only
  --dest backend/.runtime/images` and copies 20,505 files / 167.8 MiB from the
  five ToME sources (`gfx-tome`, `gfx-ashes`, `gfx-cults`, `gfx-orcs`,
  `gfx-possessors`). The destination is gitignored.
- 1,890 static files / 11.5 MiB are committed under
  `frontend/public/images/talents` and `frontend/public/images/class-icons`.
  Refresh them with `npm run sync:talent-icons`.
- `npm run build` without a ToME tree completes normally; only the guard and
  the committed assets are used. `docs/deployment.md` documents the backend
  `DOLL_IMAGES_DIR` and Pages variables.

## Icon audit

- The catalog carries 1,845 talent `image` file names.
- Every rendered talent icon is gated on a caller-supplied `iconUrl`; when none
  is supplied the UI renders a letter tile instead of loading an image.
- Both current icon renderers (`CategoryBrowser` and `TalentsTab`) use
  `loading="lazy"`, empty `alt`, and a fixed small tile. No catalog icon is
  decoded eagerly on first paint.
- Threshold: do not eagerly fetch icons for collapsed categories or virtual
  rows that are outside the overscan window. Any future icon endpoint should
  serve small PNG/WebP tiles and keep the lazy attribute.
- Wave 11 shows 64px icons in Browse category previews and a 28px icon in
  expanded talent rows. Both read the existing 64px `talentImageUrl()` PNGs;
  the row icon scales the same file down in CSS. Do not add a 32px set until a
  later measurement; the tometips 32px source is the candidate if the cost is
  material.

## Wave 11 Search icon measurement

Measured 2026-12-10 at 1280×720 against the Vite dev server with the committed
static `builder-data/` and talent icons, waiting 2 s for lazy images to settle.
The flow is Search landing plus one expanded first category; no backend calls
are needed for static Late data.

| Flow | Requests | Bytes | Notes |
| --- | ---: | ---: | --- |
| Initial Browse category previews | 37 | 234,834 B | 4×64px previews on mounted category rows; 37 unique URLs, no duplicates |
| Expanded first category talent rows | 3 | 15,614 B | 28px rows supplied by the same 64px files |
| Total | 40 | 250,448 B | mean 6,261 B per icon; ~235 KB before browser caching |

The 64px previews cost roughly 235 KB on the landing view, dominated by the
one-request-per-icon model rather than by heavy assets. A 32px set
(`/home/glenn/code/tometips.github.io/img/talents/32` on the dev machine) would
cut that raw transfer about fourfold, but it is a second asset tree and was
deliberately not added in this wave. At 360px only the first two previews stay
visible; four 64px images leave no room for the category name. They are not
hidden entirely, and the overflow `+N` counter is suppressed there because it
would no longer match the visible previews.

Hover preview delay decision (W11.7): Search has no single-talent hover preview.
The fuzzy result list accepts `onHoverTalent`, but the screen does not pass it,
and Browse opens a category/talent only on click. `hoverDelayMs` therefore
applies to the Talents detail preview, not Search. The Options copy stays
generic ("pointer preview") and no Search timer is wired; adding a delayed
highlight later would need its own contract so the category pane does not jump
while reading.

## Automated checks

```sh
cd frontend
npm test -- --run          # unit/component suite
npm run test:e2e           # Playwright desktop + 360x640 mobile
npm run build              # typecheck + production bundle
```

The Playwright suite mocks builder responses and static data, so it does not
need the Python worker. It runs 64 test slots per project (128 total across
desktop and 360x640; 113 pass and 15 are intentionally project-skipped),
including the ten Wave 6A static/offline flows, eight Wave 6B
flows, six Wave 6C revision flows, and the Wave 11 shared-pane/deep-link flows:
Search landing plus Character/Import tab;
empty-chip preset label plus vault links; identity-word deduplication; Late
preset tier seed; Adept stale-detail protection; and backend down/up continuity.
Wave 6B covers: import row load versus “Go to vault”; preset selection replace
confirmation; loaded-character Adept `T_ADEPT`; keyboard-opened category
overflow; initial talent description; and stable result/detail icons with a
present and a missing image. The suite also covers preset browsing, Adept
switching, talent click-through, preset-switch refresh of the open detail,
cached-category use during a backend outage, options feedback, the mobile
layout, the combined race/class pickers, the header preset menu,
character-subtab persistence, one-step vault URL import, vault-import error
handling, and the replace-character prompt. The Vitest suite holds 631 tests in
60 files. A no-ToME `TOME_ROOT=/nonexistent npm run build` produces a 26 MiB
`dist` (2,676 files) with `builder-data/` and icons and no `gfx-*` tree.
