# Builder performance

Measured 2026-11-29 against ToME 1.7.6 with all four DLCs on the local
development machine. Numbers are single-process, warm-cache samples and are
meant as budgets/regression signals, not guarantees.

## Request budgets

| Request | Body | gzip reference | Warm wall time | Notes |
| --- | ---: | ---: | ---: | --- |
| `GET /builder/catalog` | 840,698 B | 105,043 B | 106 ms | server-side catalog cache after first worker call |
| `GET /builder/presets/early/index.json` | 78,478 B | ~6.9 KB | 60 ms | first call; later calls are memory-cached |
| `GET /builder/presets/*/category/*.json` | 2–4 KB | <1 KB | 7–14 ms cold, ~1 ms cached | worker renders one category; immutable ETag |
| `POST /builder/snapshot` | ~6 KB | 1.3 KB | 5 ms | empty character; scales with op count |

The current app bundle is 503.42 KB raw / 150.48 KB gzip JavaScript and 71.32 KB
raw / 9.86 KB gzip CSS, plus the catalog and preset responses. That is above the
previous 479 KB / 142 KB JavaScript reference recorded before wave 4; the
measured build is now the regression budget. The preset index is small enough
to fetch on every context change; category bundles are fetched only when a
bucket expands or a talent detail opens.

### Mocked e2e flow request counts

Measured 2026-11-29 by `frontend/e2e/wave4.spec.ts` against the checked-in
fixtures on Chromium (Playwright desktop and 360x640). Counts include the
development server's React StrictMode duplicate catalog fetch; production
builds fetch the catalog once.

| Flow | catalog | preset index | category | snapshot | `/vault` | images | Budget check |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Landing / search | 2 | 1 | 0 | 0 | 0 | 0 | no category, snapshot, or image |
| `#/talent/T_FIREFLASH` (desktop split) | 2 | 1 | 1 | 0 | 0 | 1 talent icon | one category bundle, one icon |
| `#/search/category/spell%2Ffire` | 2 | 1 | 1 | 0 | 0 | 0 | one category bundle |
| `#/talent/T_FIREFLASH` (360x640) | 2 | 1 | 1 | 0 | 0 | 1 talent icon | one category bundle, one icon |
| Create character (Human/Cornac/Warrior/Arcane Blade/Female) | 2 | 1 | 0 | 1 | 0 | 5 avatar layers | one snapshot, five doll layers |
| Rename saved character and reopen | 2 | 1 | 0 | 2 | 0 | 5 avatar layers | one snapshot on create, one on reopen |
| Vault import (Doomelf Wyrmic) | 2 | 1 | 0 | 1 | 1 | 5 avatar layers | one snapshot, five doll layers |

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
worker. It covers preset browsing, Adept switching, talent click-through,
preset-switch refresh of the open detail, cached-category use during a backend
outage, options feedback, and the mobile layout (12 tests across desktop and
360x640).
