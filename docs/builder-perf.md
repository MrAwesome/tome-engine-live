# Builder performance

Measured 2026-12-01 against ToME 1.7.6 with all four DLCs on the local
development machine. Numbers are single-process, warm-cache samples and are
meant as budgets/regression signals, not guarantees.

## Request budgets

| Request | Body | gzip reference | Warm wall time | Notes |
| --- | ---: | ---: | ---: | --- |
| `GET /builder/catalog` | 840,698 B | 105,043 B | 106 ms | server-side catalog cache after first worker call |
| `GET /builder/presets/early/index.json` | 78,478 B | ~6.9 KB | 60 ms | first call; later calls are memory-cached |
| `GET /builder/presets/*/category/*.json` | 2–4 KB | <1 KB | 7–14 ms cold, ~1 ms cached | worker renders one category; immutable ETag |
| `POST /builder/snapshot` | ~6 KB | 1.3 KB | 5 ms | empty character; scales with op count |

The current app bundle is 506.39 KB raw / 151.61 KB gzip JavaScript and 72.44 KB
raw / 10.03 KB gzip CSS (plus a 0.61 KB `index.html`), plus the catalog and
preset responses. That is above the previous 503.42 KB / 150.48 KB JavaScript
reference recorded before wave 5; the measured build is now the regression
budget. The preset index is still small enough to fetch on every context change;
category bundles are fetched only when a bucket expands or a talent detail
opens.

### Mocked e2e flow request counts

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

## Preset browsing

- Index and category responses are immutable per
  `version + dlcHash + context + categoryId`; the server sets
  `Cache-Control: public, max-age=31536000, immutable` and a strong `ETag`.
  `If-None-Match` returns `304`.
- The client keeps an in-memory index/category cache. After one successful
  load, the same browser session keeps browsing after the backend drops:
  uncached categories return `cached-miss`, cached categories still render.
- There is no service worker and no persistent bundle cache across a full page
  reload. A cold reload requires the service. This is deliberate until the
  bundle format is versioned client-side.
- Each preset replays its own synthetic level/stat context on the server
  (10/10, 25/50, 50/100), so early/mid/late descriptions differ. The replay is
  cached per preset; the late fixture is only a fallback.

## Preset-only path

Search is the landing route and never posts a snapshot. Adept toggles the
context and swaps the preset index/category bundle without materialising a
character. The first non-preset edit creates a character and only then does the
shell start `POST /builder/snapshot` (180 ms debounce).

## Build-time image sync

`npm run build` runs `scripts/sync-images.py --player-only` through the
`prebuild` hook before `tsc` and `vite`. Measured 2026-12-01 on a warm local
tree:

- 20,505 player-layer files / 167.8 MiB copied from the five ToME sources
  (`gfx-tome`, `gfx-ashes`, `gfx-cults`, `gfx-orcs`, `gfx-possessors`) into
  `frontend/public/images/gfx-*/`. These trees are gitignored.
- 1,890 static files / 11.5 MiB are committed under
  `frontend/public/images/talents` and `frontend/public/images/class-icons`.
  `prebuild` does not rewrite them; refresh with `npm run sync:talent-icons`.
  1,814 are talent icon PNGs (the catalog carries 1,845 talent image names;
  not every one ships an icon file).
- Whole `npm run build` (doll sync + `tsc --noEmit` + vite) completed in
  ~5.9 s with the full tree; the vite build itself is 0.94 s.
- Without a ToME tree the `--if-available` flag makes `prebuild` print a skip
  note and the build continues. The committed talent and class icons still
  work; only doll layers are missing. `npm run sync:images -- --check` stays
  strict in that case, so CI can gate an out-of-date tree separately.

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

## Automated checks

```sh
cd frontend
npm test -- --run          # unit/component suite
npm run test:e2e           # Playwright desktop + 360x640 mobile
npm run build              # typecheck + production bundle
```

The Playwright suite mocks builder responses, so it does not need the Python
worker. It runs 23 tests per project (46 total across desktop and 360x640) and
covers preset browsing, Adept switching, talent click-through, preset-switch
refresh of the open detail, cached-category use during a backend outage, options
feedback, the mobile layout, the combined race/class pickers, the header preset
menu, character-subtab persistence, one-step vault URL import, vault-import
error handling, and the replace-character prompt. The Vitest suite holds 327
tests in 43 files.
