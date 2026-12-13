# Builder task board

Status: active; Wave 0–5 done; broad Wave 6 backlog still unplanned. Wave 6A
(static frontend data + backend-hosted dolls) is **done 2026-12-03**; see
[`builder-wave6a-plan.md`](builder-wave6a-plan.md). Wave 6B (interface cleanup
mini phase) is **done 2026-12-04**; dispatch source was
[`builder-wave6b-plan.md`](builder-wave6b-plan.md). Wave 6C (review revision
mini phase) is **done 2026-12-04**; dispatch source was
[`builder-wave6c-plan.md`](builder-wave6c-plan.md). Wave 7 (advanced display
descriptions, P2) is **done 2026-12-06**; see §Wave 7 at the end of this board.
Wave 9 (Talents page refinement) is **done 2026-12-09**; see §Wave 9 at the end
of this board. Wave 10 (character lifecycle/saved vaults/permanent actions) is
**done 2026-12-10**; Wave 11 (shared Talents/Search detail) is
**planned 2026-12-10**. Their dispatch sources are
[`builder-wave10-plan.md`](builder-wave10-plan.md) and
[`builder-wave11-plan.md`](builder-wave11-plan.md).

> Historical wave close-outs below sometimes mention `scripts/sync-vps.sh` and
> the old WireGuard VPS. That deployment is retired; the current live deploy is
> `scripts/deploy-live.sh` (Fly + Pages). Keep the historical notes as written.

Wave 6A cards (dispatch source is the wave plan; statuses are rolled up here):

| Card | Scope | Status |
| --- | --- | --- |
| W6A.1 | Freeze contract and wave decisions | done |
| W6A.2a | Backend preset mastery variants | done |
| W6A.2b | Static data generator | done |
| W6A.3 | Generate and commit Late-only static data | done |
| W6A.4 | Static data client | done |
| W6A.5 | Wire static data, health, and route guards | done |
| W6A.6 | Image URL helper and feature adoption | done |
| W6A.7 | Backend doll image route and sync destination | done |
| W6A.8 | Build, Pages, and deployment docs | done |
| W6A.9 | Offline search and image-origin QA | done |

Wave 6A close-out (2026-12-03):

- Static data committed under `frontend/public/builder-data/`: 782 files,
  6,196,662 B raw / 1,179,086 B gzip (5.91 MiB / 1.12 MiB), 389 categories and
  2,087 talent rows per Late context, 2,302 mastery variants per context.
  `--verify` and `--check` pass; dataVersion `6759f5df…`.
- Frontend: 365 unit tests in 46 files; 66 mocked e2e (33 per project) including
  ten Wave 6A static/offline flows; no-ToME build passes with a 26 MiB `dist`,
  committed builder-data/icons, and no `gfx-*`.
- Backend: 195 tests (3 skipped); `/images/gfx-*` serves from `DOLL_IMAGES_DIR`
  with immutable cache, traversal rejection, HEAD support; `/health.engine`
  matches the Lua identity (1.7.6 / `56056ea6`).
- Deviations/follow-ups: initial static search load is 153.6 KiB gzip, above the
  125 KiB target (manifest sha256 table is 45.7 KiB gzip) — accepted for 6A,
  slim the manifest later. Early/Mid static bundles remain deferred; they use
  the backend while healthy and show the switch-to-Late state when down.
  `frontend/e2e/support.ts` gained the shared health/static helpers outside the
  card write lists. Search result hits now carry catalog images so talent icons
  render from the frontend origin while offline.

Wave 6B — interface cleanup (dispatch source is the wave plan; statuses are
rolled up here). W6B.1 froze copy, identity, and interaction rules in the
contract; W6B.2–W6B.9 implemented and verified them.

| Card | Scope | Status |
| --- | --- | --- |
| W6B.1 | Freeze copy, identity, and interaction decisions | done |
| W6B.2 | Unified character header and identity | done |
| W6B.3 | Import default and import-row behavior | done |
| W6B.4 | Preset selection and Adept semantics | done |
| W6B.5a | Vault import fidelity audit | done |
| W6B.5b | Derived stats update and display | done |
| W6B.6 | Talent tab and category overflow polish | done |
| W6B.7 | Search icon consistency | done |
| W6B.8 | In-game interface direction and agent workflow | done |
| W6B.9 | QA and close-out | done |

Wave 6B close-out (2026-12-04):

- Import was the landing route (`#/import`); Search and all direct hash URLs
  still resolve. **Superseded by Wave 6C:** Search is now the landing route and
  Import is Character's default tab. Import rows load the character (through the
  replace guard when a document is loaded); a separate “Go to vault” button
  opens the vault in a new tab without loading.
- Create/imported/saved/preset characters share the contract identity view.
  An un-started preset shows `<Tier> preset` and an E/M/L monogram tile (no
  preset art ships yet); a started preset is a normal `created` character with
  the class icon. Name fallback never fabricates a race or class.
- Selecting a preset with a loaded character always opens the existing replace
  confirmation; confirm switches context/identity, cancel keeps the document.
  “Start from this preset” materialises through the existing path.
- Adept has one user-facing name. With no document it switches the preset
  context; with a document it learns/unlearns real `T_ADEPT` through the normal
  prodigy rules and point cost, with a short disabled reason when invalid or
  unaffordable.
- Category advanced controls (mastery +0.2, exact mastery, reset) live behind a
  keyboard/Escape/click-outside overflow menu; Learn/Forget and the mastery
  summary stay visible. The initially selected talent renders its description
  without a list click; right and left search icons share one resolver and a
  stable fallback.
- Vault fidelity: localized damage/resist labels were missing aliases in
  `backend/vault.py` (ja/ko/ru fixtures and tests added). The reported 86-vs-53
  mindpower mismatch was the frontend import path discarding `vault.derived`,
  not the parser. Imported values now use an optional
  `CharacterDoc.vaultDerived` anchor plus import-time snapshot baseline:
  display is `anchor + (current - baseline)`, vault-marked and removable;
  absent values render “unknown”.
- Verification: 410 unit tests in 49 files; 82 mocked e2e (41 per project);
  backend 199 tests (3 skipped); build passes at 530.65 KB raw / 158.48 KB gzip
  JS, 75.13 KB / 10.15 KB gzip CSS; no-ToME `dist` is 26 MiB with no `gfx-*`.
  Request delta: one class-icon per rendered identity and one listing request
  per username; “Go to vault” sends no API request.
- [`builder-ui-direction.md`](builder-ui-direction.md) proposes the visual
  system and a sequenced W6V.1–W6V.8 restyle queue; none of those cards are
  scheduled in Wave 6B.
- Deviations/follow-ups: no preset-tier art exists, so the contract now
  specifies the monogram tile; `CharacterDoc.vaultDerived` is a documented
  optional field added to `frontend/src/lib/types.ts`; W6B.3’s router-level
  `ImportScreen` duplicates CharacterScreen’s save/replace controller
  (consolidate later); saved `CharacterSummary` rows still lack race/class, so
  they show `Level n` until opened; create/import forms keep their own compact
  headings; W6B.7 left `talentImageUrl` in `results-list.tsx` rather than
  `lib/assets.ts`; W6B.5b backfills a missing baseline after load, so edits
  made in that short window can be swallowed by the baseline; the replace dialog
  still says “has unsaved changes” when the contract forces confirmation for a
  clean document; W6B.8 could not read the engine tree in its sandbox and cites
  reference paths rather than verified engine facts.

This is the dispatch surface for parallel subagents. The authoritative
interfaces live in [`builder-contract.md`](builder-contract.md); the product
plan lives in [`builder-plan.md`](builder-plan.md); the OpenCode dispatch loop
lives in [`builder-orchestrator.md`](builder-orchestrator.md).

**Agents: read only your task card, the contract sections named in it, and the
listed source symbols. Do not read the whole plan or contract.**

## Dispatch template

```text
You are implementing <task-id> from docs/builder-tasks.md.
Read: docs/builder-tasks.md#<anchor>, docs/builder-contract.md#<section>,
      <source paths/symbols listed in the card>.
Do not read: the full plan, other task cards, unrelated feature folders.
Worktree: builder/<task-id>. Branch: builder/<task-id>.
Write only the files listed under Write. Do not edit shared files.
Run the Acceptance commands. Finish with the ≤10-line handoff format.
```

## Size and context policy

| Size | Write files | Read budget | Rule |
| --- | --- | --- | --- |
| S | 1–2 | ≤ 8k tokens | one card + one contract section |
| M | 3–5 | ≤ 15k tokens | one card + contract section + 2–4 symbols |
| L | 6–8 | ≤ 25k tokens | split before dispatch if possible |

- Use `rg -n 'symbol' path` instead of reading whole files.
- Find contract sections with `rg -n '^## ' docs/builder-contract.md`, then
  read only that slice (offset/limit), not the whole file.
- Frontend tasks run from `frontend/fixtures/`; no engine needed.
- If a task needs more context than its budget, stop and split it.
- One task = one worktree = one merge.

Quality guards:

- No refactors outside the card's file list.
- No new runtime dependency without the integration owner.
- No hand-edited generated fixtures or content lists.
- No cross-feature imports; use `frontend/src/lib/*` or the contract.
- Every task adds or updates a test for its acceptance path.
- Reviewer reads the diff + acceptance output only, not the whole repo.

Shared files: only the integration owner edits `backend/server.py`,
  `backend/lua/worker.lua`, `backend/lua/tome_descriptions.lua`,
  `frontend/src/app/router.tsx`, `frontend/src/app/shell.tsx`,
  `frontend/src/lib/types.ts`, `frontend/src/lib/api.ts`,
  `frontend/package.json`, `vite.config.ts`, global CSS tokens, and
  `docs/builder-contract.md`. T1.6 is the one-time exception: it owns
  `frontend/src/app/**` and `frontend/src/styles/**`; later feature tasks must
  not edit those files.

Route registration follows the same rule. A card whose Output names a new HTTP
route (`/builder/catalog`, `/builder/snapshot`, `/builder/random-character`,
`/builder/presets/*`) writes its handler module only and reports the exact
route, method, and response type in its handoff. The integration owner adds the
`server.py` dispatch entry immediately after merge; the child never edits
`server.py` for routing.

## Waves

| Wave | Tasks | Parallelism |
| --- | --- | --- |
| 0 | T0.1 → T0.2 → T0.3/T0.4/T0.5 | 1 then 3 |
| 1 | T1.1–T1.10 | 8–9 agents |
| 2 | T2.1–T2.12 | 8–10 agents, frozen shell |
| 3 | T3.1–T3.5 | 3–4 agents |
| 4 | T4.1–T4.16 | 8 parallel, then 4, then 3 |
| 5 | T5.1–T5.7 | 4 parallel, then 2, then QA |

Suggested dispatch order:

- Wave 0: integration owner does T0.1 + T0.2; then backend agents do T0.3,
  T0.4, T0.5.
- Wave 1: T1.1, T1.2, T1.4, T1.5, T1.6, T1.7, T1.8, T1.10; T1.3 after
  T1.10; T1.9 after T1.3.
- Wave 2: T2.1 first; then T2.2/T2.3, T2.4/T2.5, T2.6, T2.7, T2.8, T2.9,
  T2.10, T2.11; T2.12 last.
- Wave 3: T3.1, T3.2, T3.4; T3.3/T3.5 after the rest.

## Start here

1. Review and accept `docs/builder-contract.md`; freeze anchor names and fixture
   formats.
2. Run **T0.1** (contract validator + fixture dirs) and **T0.2** (build
   skeleton, static serving, worker op stubs).
3. Run **T0.3** (snapshot replay spike). Stop and review before any feature
   work if temp-actor isolation fails.
4. Run **T0.4** (catalog/DLC birth spike) and **T0.5** (preset bundle spike) in
   parallel.
5. Review spike sizes, determinism, and restore behaviour; adjust the contract
   once.
6. Dispatch Wave 1 in the order listed above; keep frontend agents on fixtures.
7. Start Wave 2 only after T2.1 (snapshot endpoint) and T1.9 (fixtures) are
   merged.

Do not start Wave 3 until the character document, snapshot, and search paths
are integrated; that avoids measuring performance of a moving target.

---

# Wave 0 — contract and spikes

## T0.1 — Freeze contract, fixtures, validator

- Size: L
- Depends: —
- Parallel: no (integration)
- Write: `docs/builder-contract.md`, `docs/builder-tasks.md`,
  `backend/tools/validate_fixtures.py`, `backend/fixtures/.gitkeep`,
  `frontend/fixtures/.gitkeep`
- Read: `docs/builder-plan.md` §4–8 (only for this task), `API.md`,
  `backend/server.py` request validation
- Output: contract with stable anchors; fixture validator with a `--check`
  mode; placeholder fixtures
- Accept: `python3 backend/tools/validate_fixtures.py --check` exits 0
- Context: large; run once, then never re-read
- Status: done 2026-11-29 (integration owner)

## T0.2 — Build skeleton and shared frontend libs

- Size: L
- Depends: T0.1
- Parallel: no (integration; shared files)
- Write: `frontend/package.json`, `vite.config.ts`, `tsconfig.json`,
  `frontend/index.html`, `frontend/src/main.tsx`, `frontend/src/app/*`,
  `frontend/src/lib/types.ts`, `frontend/src/lib/api.ts`,
  `frontend/src/styles/tokens.css`, `frontend/src/styles/global.css`,
  `frontend/vitest.config.ts`,
  `backend/server.py` static-serving branch, `backend/lua/worker.lua` op
  dispatch stubs, `backend/tools/dev.sh`
- Read: contract §characterdoc, §catalog, §snapshot, §errors;
  `backend/server.py` static serving; `backend/lua/worker.lua`
- Output: Vite app with root `frontend/` and build output `frontend/dist`;
  `server.py` serves `frontend/dist` at `/` when it exists and falls back to
  `frontend-legacy/` otherwise (never edit `frontend-legacy/`); worker dispatches
  `builder_snapshot`, `builder_catalog`, `builder_random`, `builder_presets`
  to new modules (stubs may return “not implemented”). Pin every dependency the
  later cards assume: `react`, `react-dom`, `dexie`; dev: `vite`, `typescript`,
  `vitest`, `jsdom`, `@testing-library/react`, `@testing-library/jest-dom`,
  `fake-indexeddb`, `@playwright/test`. Add the `test` script and a Vitest
  config with the jsdom environment so T1.7, T2.3, T3.3 never need
  `package.json` edits.
- Accept: `npm run build`; `npm test -- --run`;
  `python3 -m py_compile backend/server.py`; `curl localhost:8000/health`;
  `curl localhost:8000/` serves the built `frontend/dist` index; unknown op
  returns a clean error
- Context: large; shared-file handoff required
- Status: done 2026-11-29 (integration owner)

## T0.3 — Snapshot replay spike

- Size: L
- Depends: T0.1, T0.2
- Parallel: yes
- Write: `backend/lua/builder_state.lua`, `backend/fixtures/snapshot-late.json`,
  `backend/tools/spike_snapshot.lua`
- Read: contract §characterdoc, §characterop, §snapshot;
  `docs/character-model.md` §talent model, §level-up, §birth;
  `backend/lua/tip/engine.lua` (`game.player`, `Actor.new`);
  `ActorTalents:learnTalent`, `learnTalentType`, `setTalentTypeMastery`
- Do not read: frontend, vault, catalog
- Output: build a Cornac Adventurer at level 50, apply a category/talent with
  `on_learn`, apply Adept, dump `player`/`derived`/known/effective, restore the
  fake player; deterministic fixture
- Accept: two runs produce identical JSON; a normal `/talents/T_FLAME` render
  still works after snapshotting
- Context: L; split restore logic from op application if needed
- Status: done 2026-11-29 (builder-backend; integration review fixed derived
  stats and merged)

## T0.4 — Catalog spike

- Size: L
- Depends: T0.1, T0.2
- Parallel: yes
- Write: `backend/lua/builder_catalog.lua`,
  `backend/fixtures/catalog.json`, `backend/tools/spike_catalog.lua`
- Read: contract §catalog, §shared-identity;
  `backend/lua/tip/engine.lua` (`tip.dlc`, birth loading);
  `game/modules/tome/data/birth/descriptors.lua` end-of-file loads;
  `CultsDLC.lua`, `OrcCampaign.lua`, `PossessorsDLC.lua`,
  `DemonologistsDLC.lua` birth loads
- Do not read: frontend, vault, snapshot
- Output: catalog with campaigns, races, classes, categories, talents,
  prodigies; DLC birth data present when the DLC is installed
- Accept: fixture validates; Maj'Eyal and Orcs campaigns present when loaded;
  at least one DLC race/class is detected; talent count close to 1,845
- Context: L; split DLC-loading probe from catalog serialization if needed
- Status: done 2026-11-29 (builder-backend; catalog 2 campaigns, 12 races,
  14 classes, 390 categories, 1,845 talents, 62 prodigies; merged)

## T0.5 — Preset bundle spike

- Size: M
- Depends: T0.1, T0.2
- Parallel: yes
- Write: `backend/builder_presets.py`,
  `backend/fixtures/preset-late.json`,
  `backend/fixtures/preset-late-category-spell-fire.json`,
  `backend/tools/build_presets.py`
- Read: contract §preset-bundles, §cache-keys;
  `backend/server.py` `/talents` POST; `API.md` batch response
- Do not read: frontend, snapshot
- Output: generate index + one category for `late` and `late-adept`; measure
  gzip size; use the `spell/fire` → `spell-fire` slug rule; emit the URL layout
  and leave route serving to the integration owner
- Accept: bundle validates; `late-adept` differs from `late` on a
  talent-sensitive sample; size recorded in the task handoff
- Context: M
- Status: done 2026-11-29 (builder-backend; late index 77,117 B / 6,919 B
  gzip, spell-fire bundle 2,298 B / 770 B gzip; `late-adept` verified in a
  temp dir; merged).
- Integration: `preset_service.py` now serves all six contexts from the live
  catalog with worker-rendered category bundles. Early/mid/late currently share
  the late snapshot context; this is recorded as a deviation in
  `docs/character-model.md`.
- Note: the `tutorial` pseudo-type is omitted because its ID has no
  `<school>/<tree>` shape. The client must read `categories[].bundle`.

---

# Wave 1 — data and shell

## T1.1 — Vault enrichment

- Size: M
- Depends: T0.1
- Parallel: yes
- Write: `backend/vault.py`, `backend/test_vault.py`,
  `backend/fixtures/vault-example.json`
- Read: contract §vault-additions; `backend/vault.py` `VaultSheet`,
  `parse_vault_html`, `_DERIVED_SCALARS`; `docs/player-characters-api.md`
- Do not read: frontend, catalog, snapshot
- Output: bare `name`, `raw_label`, `undead`, best-effort `antimagic_adept`,
  category `known` flags, canonical `base` fields; plus one checked-in
  `vault-example.json` parsed from a saved fixture HTML page (no network)
- Accept: `python3 -m unittest backend.test_vault`; existing tests still pass
- Context: M
- Status: done 2026-11-29 (25 vault tests, 60 backend tests; merged)
- Follow-up: `base.talents_types` keys are vault display names; T1.9/T2.2
  must remap them to engine category IDs with the catalog.

## T1.2 — Listing enrichment

- Size: S
- Depends: T0.1
- Parallel: yes
- Write: `backend/player_characters.py`,
  `backend/test_player_characters.py`
- Read: contract §vault-additions; current `CharacterEntry` parsing;
  `docs/player-characters-api.md`
- Output: parsed `name`, `level`, `race`, `class`; keep `character_name`
- Accept: `python3 -m unittest backend.test_player_characters`
- Context: S
- Status: done 2026-11-29 (name/level/race/class parsed; 47 backend tests;
  merged)

## T1.3 — Catalog endpoint production

- Size: M
- Depends: T0.4, T1.10
- Parallel: yes
- Write: `backend/builder_catalog.py`,
  `backend/lua/builder_catalog.lua`, `backend/test_builder_catalog.py`,
  `backend/fixtures/catalog.json`, `backend/data/permanent_items.json`
- Read: contract §catalog; T0.4 spike; `backend/data/prodigy_grants.json`;
  `backend/server.py` GET routing;
  `game/modules/tome/data/general/objects/quest-artifacts.lua` (four Orbs)
- Do not read: frontend, snapshot, vault
- Output: `GET /builder/catalog`; stable ordering; ETag; version/DLC identity;
  `permanentItems`/`permanentActions` for the four Orbs and consumables
- Accept: fixture validates; repeated calls byte-identical; unknown DLC absent
  gracefully; all four orbs present with carrier stats
- Context: M
- Status: done 2026-11-29 (GET /builder/catalog wired; 390 categories, 1,845
  talents, 62 prodigies; ETag/304 verified; merged)

## T1.4 — Optional categories and common masteries

- Size: M
- Depends: T0.4
- Parallel: yes
- Write: `backend/scan_categories.py`,
  `backend/data/optional_categories.json`,
  `backend/data/category_masteries.json`,
  `backend/test_scan_categories.py`
- Read: contract §catalog (`optionalCategories`, `commonMasteries`);
  `rg 'learnTalentType' game/modules/tome/data/{quests,chats,talents}`;
  `unlockable_talents_types` in birth descriptors;
  `game/modules/tome/data/chats/worldly-knowledge.lua`
- Do not read: frontend, snapshot, vault
- Output: deterministic JSON with source kind and campaign; mastery values
  always include 1.0
- Accept: unit test; known samples (`wild-gift/antimagic`,
  `wild-gift/fungus`, `cunning/poisons`, `spell/thaumaturgy`) present
- Context: M
- Status: done 2026-11-29 (46 optional categories, 236 mastery lists; 48
  backend tests; merged)

## T1.5 — Random character and name endpoint

- Size: S/M
- Depends: T1.3
- Parallel: yes
- Write: `backend/builder_random.py`,
  `backend/data/name_pools.json`,
  `backend/fixtures/random-character.json`,
  `backend/test_builder_random.py`
- Read: contract §random-character; catalog race/class data;
  `game/modules/tome/class/GameState.lua` random-name functions;
  `game/engines/default/engine/NameGenerator2.lua` file format
- Output: valid non-Adventurer/non-Wanderer combo; game-style name; campaign
  and difficulty defaults. Precompute name pools; do not call
  `NameGenerator2` at request time (the tip worker stubs `fs.open`).
- Accept: 100 generated combos never include Adventurer/Wanderer; names are
  non-empty; invalid campaign returns 400
- Context: S/M; precompute name pools, do not reimplement the generator at
  request time
- Status: done 2026-11-29 (GET /builder/random-character wired; 87 backend
  tests; merged)

## T1.6 — Frontend shell, router, design tokens

- Size: M
- Depends: T0.2
- Parallel: yes
- Write: `frontend/src/app/*` (except shared files frozen by T0.2),
  `frontend/src/components/*`, `frontend/src/styles/*`
- Read: contract §characterdoc, §catalog; T0.2 shell; plan §6.1, §6.9
- Do not read: backend feature tasks, other feature folders
- Output: five-destination shell, hash router, preset selector, character chip
  placeholder, gear/modal host, mobile bottom tabs, focus-visible styles
- Accept: `npm run build`; routes render; keyboard tab order sane
- Context: M
- Status: done 2026-11-29 (17 frontend tests; build passes after `npm ci`;
  gear is a modal, not a route; merged)

## T1.7 — Fuzzy search index worker

- Size: S/M
- Depends: T1.6
- Parallel: yes
- Write: `frontend/src/features/search/index/*`,
  `frontend/src/workers/fuzzy.worker.ts`,
  `frontend/src/features/search/index/*.test.ts`
- Read: contract §catalog; `frontend/fixtures/catalog.json`; plan §6.2
- Output: index over talent names/IDs/category names; typo-tolerant; exact and
  substring rank first; Web Worker API
- Accept: `npm test -- --run`; sample typos (`firebreath`, `flame`, `scoundrl`)
  return expected top hits; index build under 100 ms for 1,845 talents
- Context: S/M
- Status: done 2026-11-29 (36 frontend tests; fixture index <100 ms; worker
  protocol; merged)

## T1.8 — Preset bundle client loader

- Size: M
- Depends: T0.5, T1.6
- Parallel: yes
- Write: `frontend/src/data/presets/*`,
  `frontend/src/data/presets/*.test.ts`
- Read: contract §preset-bundles; T0.5 fixtures; plan §4.4
- Output: load index, load category on demand, cache in memory, handle
  backend-down/cached-miss states, expose Adept context key, stamp `?v=` with
  `engineKey`
- Accept: unit test with mocked `fetch`; switching `late` ↔ `late-adept`
  changes bundle URL and does not call snapshot
- Context: M
- Status: done 2026-11-29 (index/category cache, engine-key URLs, no snapshot
  calls; 28 frontend tests; merged)

## T1.9 — Export frontend fixtures

- Size: S
- Depends: T1.3, T1.10, T0.5
- Parallel: yes
- Write: `backend/tools/export_frontend_fixtures.py`,
  `frontend/fixtures/*`
- Read: contract §fixtures; T1.3/T0.5 outputs
- Output: frontend-ready catalog, preset index/category, snapshot, random,
  vault fixtures
- Accept: `python3 backend/tools/export_frontend_fixtures.py --check` exits 0;
  frontend tests use only fixtures
- Context: S
- Status: done 2026-11-29 (6 fixtures, 924 KB; `--check` and validator pass;
  merged)

## T1.10 — Prodigy-granted talents/categories map

- Size: S
- Depends: T0.4
- Parallel: yes
- Write: `backend/scan_prodigies.py`,
  `backend/data/prodigy_grants.json`,
  `backend/test_scan_prodigies.py`
- Read: contract §catalog (`prodigies.grantedTalents`,
  `grantedCategories`); `rg -n 'learnTalent|learnTalentType'
  game/modules/tome/data/talents/uber`
- Do not read: frontend, vault, snapshot
- Output: deterministic mapping for Mental Tyranny, Temporal Form anomalies,
  Tricks of the Trade, Lichform, and other grants
- Status: done 2026-11-29 (all 62 catalog prodigies, base + DLC; 48 backend
  tests; merged)
- Accept: unit test; known samples present; unknown grants listed in warnings
- Context: S

---

# Wave 2 — character features

## T2.1 — Snapshot endpoint production

- Size: L
- Depends: T0.3, T1.3
- Parallel: yes (after T0.3)
- Write: `backend/builder_snapshot.py`,
  `backend/lua/builder_state.lua`, `backend/test_builder_snapshot.py`,
  `backend/fixtures/snapshot-late.json`
- Read: contract §characterdoc/§op/§snapshot; T0.3 spike;
  `docs/character-model.md` §level-up/§birth
- Output: validated `POST /builder/snapshot`; pools; warnings with op index;
  restore on error
- Accept: fixture validates; deterministic; error path restores fake player;
  unknown IDs warn, not 500
- Context: L; split validation from Lua replay if needed
- Status: done 2026-11-29 (route wired; 127 backend tests; real-worker restore
  and `T_FLAME` render verified; merged). Permanent actions now replay their
  pool, category-mastery, stat, armor, Antimagic, and Orb carrier effects in
  `builder_state.lua`; the earlier `unsupported_op` gap is closed.

## T2.2 — Character store and op reducers

- Size: M
- Depends: T1.6
- Parallel: yes
- Write: `frontend/src/features/character/state/*`,
  `frontend/src/features/character/state/*.test.ts`
- Read: contract §characterdoc/§op; plan §4.2
- Output: create/import/preset-materialise; append ops; undo last op; reset
  category; toggle projection; dirty flag; `docHash`; gentle
  “custom presets may be slower” transition warning
- Accept: unit tests for materialisation, undo, reset, toggle sync
- Context: M
- Status: done 2026-11-29 (framework-free store; 63 frontend tests; merged)

## T2.3 — IndexedDB persistence and autosave

- Size: M
- Depends: T2.2
- Parallel: yes
- Write: `frontend/src/db/*`, `frontend/src/features/character/persistence/*`,
  tests
- Read: contract §characterdoc; plan §6.3; T2.2 store API
- Output: Dexie schema, UUID save/list/load/delete/duplicate, autosave debounce,
  draft recovery, schema version field
- Accept: unit/integration test with fake-indexeddb; reload recovers draft
- Context: M
- Status: done 2026-11-29 (105 frontend tests; Dexie schema and autosave;
  merged)

## T2.4 — Search Browse UI

- Size: M
- Depends: T1.6, T1.7, T1.8, T1.9
- Parallel: yes (owns `features/search/browse`)
- Write: `frontend/src/features/search/browse/*`
- Read: contract §catalog/§preset-bundles; frontend fixtures; plan §6.2
- Output: category type/category tree, collapsed icon row, expand, virtualization,
  optional/source badges
- Accept: component test; 100+ categories render without mounting all talents;
  expand/collapse preserved across preset switch
- Context: M
- Status: done 2026-11-29 (fixed-height virtualization; 40 frontend tests;
  merged)

## T2.5 — Search Results and detail panel

- Size: M
- Depends: T1.6, T1.7, T1.8, T1.9
- Parallel: yes (owns `features/search/results` + `detail`)
- Write: `frontend/src/features/search/results/*`,
  `frontend/src/features/search/detail/*`
- Read: contract §catalog/§preset-bundles; plan §6.2
- Output: fuzzy result list, ≤8 grouping threshold, category navigation,
  detail panel, hover delay, pointer-freeze over detail panel, mastery buttons
- Accept: typo search test; hover delay/freeze test; group threshold test
- Context: M
- Status: done 2026-11-29 (60 frontend tests; sanitized detail panel; merged)

## T2.6 — Character tab: create, random, import, saved

- Size: L
- Depends: T2.2, T2.3, T1.1, T1.2, T1.5
- Parallel: yes
- Write: `frontend/src/features/character/create/*`,
  `frontend/src/features/character/import/*`,
  `frontend/src/features/character/saved/*`
- Read: contract §characterdoc/§random/§vault; plan §6.3
- Output: random combo pre-selected, reroll combo/name, campaign/difficulty,
  vault link and username flow with load-more/dead-winner colours, saved list,
  reset-to-vault confirm, endgamify
- Accept: E2E happy path with mocked API; saved reload; reset confirm
- Context: L; split import from saved list if needed
- Status: done 2026-11-29, split during execution:
  - T2.6a create/random merged (197 frontend tests at the time).
  - T2.6b vault import + saved list merged (196 frontend tests at the time).
  - App shell wires both through the shared store; full frontend suite after
    integration: 229 tests.

## T2.7 — Sheet tab

- Size: M
- Depends: T2.1, T2.2
- Parallel: yes
- Write: `frontend/src/features/sheet/*`
- Read: contract §snapshot; plan §6.4, §7.3
- Output: General/Attack/Defense/Talents/Equipment subtabs; editable fields;
  override indicator/reset; pool bump/reset; carried orbs
- Accept: component tests for override/reset and pool manual mode
- Context: M
- Status: done 2026-11-29 (98 frontend tests; sheet tabs and pool manual mode;
  merged)

## T2.8 — Talents tab

- Size: M
- Depends: T2.1, T2.2, T1.4
- Parallel: yes
- Write: `frontend/src/features/talents/*`
- Read: contract §snapshot; plan §6.5, §7.4; `LevelupDialog` unlearn rules
- Output: desktop 4-panel, mobile stepper, known/unknown/optional categories,
  category learn/mastery/reset, protected last point, granted-talents view
- Accept: component test for point add/remove and protected last point
- Context: M
- Status: done 2026-11-29 (94 frontend tests; one-purchase mastery cap;
  merged)

## T2.9 — Prodigies tab

- Size: M
- Depends: T2.1, T2.2, T1.10
- Parallel: yes
- Write: `frontend/src/features/prodigies/*`
- Read: contract §snapshot/§catalog; plan §6.6, §7.6
- Output: slots 25/42 + Christmas + ring, prodigy list, learn/forget, Adept
  character-mode cost, granted-talent links
- Accept: point totals match snapshot; Christmas +1; ring slot independent
- Context: M
- Status: done 2026-11-29 (110 frontend tests; snapshot and estimate views;
  merged)

## T2.10 — Permanent actions dialog

- Size: M
- Depends: T2.1, T2.2, T1.3, T1.9
- Parallel: yes
- Write: `frontend/src/features/actions/*`
- Read: contract §characterop/§catalog (`permanentItems`); plan §6.7, §7.7,
  §7.8
- Output: one-way buttons for heart/bile/elixirs/antimagic/antimagic adept/
  four orbs; draft save before click; disabled with reason; log/toast output
- Accept: component test asserts draft save precedes mutation; disabled
  antimagic reasons; orbs add carrier stats
- Context: M
- Status: done 2026-11-29 (98 frontend tests; one-way dialog with eligibility
  and Wyrm Bile rolls; merged)

## T2.11 — Options and settings

- Size: S
- Depends: T1.6
- Parallel: yes
- Write: `frontend/src/features/options/*`,
  `frontend/src/lib/settings.ts`
- Read: plan §6.8; contract §errors
- Output: persisted local settings, hover delay, group threshold, fuzzy
  threshold, search scope default, hidden/debug toggle, cheat levels, reset
  data, privacy note
- Accept: unit test for persistence/defaults; no layout shift on save
- Context: S
- Status: done 2026-11-29 (116 frontend tests; versioned local settings and
  options form; merged)

## T2.12 — Character-mode search filters and availability

- Size: M
- Depends: T2.2, T2.4, T2.5, T1.4
- Parallel: last in Wave 2
- Write: `frontend/src/features/search/filters/*`
- Read: contract §catalog (`optionalCategories`); plan §6.2, §7.4
- Output: Available/Known/All modes; optional categories included in Available;
  remembered choice; character-mode indicator/reset
- Accept: unit test for source-kind inclusion; no character forces All
- Context: M
- Status: done 2026-11-29 (106 frontend tests; source precedence and forced All;
  merged)

---

# Wave 3 — integration, performance, QA

## T3.1 — Invalidation and background render queue

- Size: M
- Depends: T2.1, T2.4, T2.5, T2.7, T2.8, T2.10
- Parallel: yes
- Write: `frontend/src/data/renderQueue.ts`,
  `frontend/src/lib/invalidation.ts`, tests
- Read: plan §4.5; contract §cache-keys
- Output: debounce/coalesce, stale snapshot indicator, visible-first queue,
  background known/available render, batch ≤25
- Accept: tests for coalescing and ordering; no layout shift
- Context: M
- Status: done 2026-11-29 for `renderQueue.ts` (198 frontend tests at the time;
  merged). Deviation: `src/lib/invalidation.ts` was not created because the
  child could not write `lib/`; the app shell tracks snapshot freshness inline
  in `builder-state.tsx`. A later pass can extract that state into the module.

## T3.2 — Worker pool and shared cache

- Size: M/L
- Depends: T2.1
- Parallel: yes
- Write: `backend/worker_pool.py`, `backend/cache.py`,
  `backend/test_worker_pool.py`, `backend/tools/pool_adapter_notes.md`
- Read: `docs/parallelism.md`; `backend/server.py` LuaWorker;
  contract §cache-keys
- Output: bounded pool, per-request lease, retry once, shared LRU, health state.
  `pool_adapter_notes.md` states the exact `LuaWorker` call sites, constructor
  signature, and `/health` fields the integration owner must wire.
- Accept: concurrency test; worker-death retry against the modules directly
- Context: M/L; the integration owner applies the `server.py`/`worker.lua`
  wiring after merge. The child does not edit shared files, so this task can
  stay parallel.
- Status: modules merged and pool wired 2026-11-29 (15 module tests; 129
  backend tests). `TOME_WORKERS` selects the pool size (default 1), `/health`
  merges pool fields, and pool overload maps to 429. The shared
  `DescriptionCache` is not yet used by the legacy `/talents` routes; catalog,
  snapshot, and preset services already cache their own responses.

## T3.3 — E2E, performance, toasts

- Size: L
- Depends: all
- Parallel: no (QA)
- Write: `frontend/e2e/*`, `frontend/src/components/toast/*`,
  `docs/builder-perf.md`, `frontend/playwright.config.ts`
- Read: plan §11–12; contract §errors
- Output: Playwright flows, preset-offline check, perf measurements, toast host,
  icon-size audit with lazy-load thresholds
- Accept: E2E green on desktop + 360×640; budgets recorded; backend-down preset
  mode works from cache; icon audit recorded in `docs/builder-perf.md`
- Context: L
- Status: done 2026-11-29. Added `frontend/playwright.config.ts`, five mocked
  flows run on desktop and mobile (12 tests), a global toast host wired to
  settings/save/import actions, and `docs/builder-perf.md`. Unit suite: 232
  tests. Deferred: persistent preset cache across a full reload and a service
  worker; cached in-session browsing during a backend outage is covered.

## T3.4 — Interesting statistics generator

- Size: S
- Depends: T1.3, T1.4
- Parallel: yes
- Write: `backend/scan_stats.py`, `docs/interesting-statistics.md`
- Read: catalog + `category_masteries.json`; plan §8
- Output: deterministic Markdown tables: category counts, mastery distribution
  by all/class/generic/campaign, category sizes, optional sources, prodigies
- Accept: rerun produces identical file; no hand-edited numbers
- Context: S
- Status: done 2026-11-29 (`--check` byte-identical; merged)

## T3.5 — Docs and run instructions

- Size: M
- Depends: all
- Parallel: no (integration)
- Write: `AGENTS.md`, `README.md`, `docs/README.md`, update run instructions
- Read: final task board; contract; plan §9
- Output: accurate docs, builder task instructions, no stale `frontend/`
  references. The legacy PoC already lives at `frontend-legacy/` (commit
  `ea2e5a5`); this card only decides whether to keep it as the fallback or
  retire it once the builder reaches parity, and documents that choice.
- Accept: docs links resolve; `npm run build` + backend smoke pass
- Context: M
- Status: done 2026-11-29. Updated `README.md`, `AGENTS.md`, and
  `docs/README.md`; builder routes, frontend commands, E2E, and legacy fallback
  are documented. Kept `frontend-legacy/` as the fallback after `frontend/dist`.

---

# Wave 4 — UX feedback pass

Status: done 2026-11-29 (all 16 cards merged; see each card's Status line).
Maps to the item IDs in `/tmp/opencode/builder-ui-feedback.md`
(rev 7). Wave 6 holds **P1**/**P1a** (presets editable), **P2** (advanced-display
descriptions), and the backlog items; do not start those here.

Order: T4.1, T4.2, T4.3, T4.4, T4.5, T4.6, T4.7, T4.14 in parallel; then T4.8;
then T4.9, T4.10, T4.11, T4.12 in parallel; T4.15 after T4.12 + T4.14; T4.13
after T4.4 + T4.9; T4.16 last.

## T4.1 — Chrome cleanup, character dropdown, reset labels

- Feedback: N1–N6, V2, V3, C1–C3
- Size: M
- Depends: —
- Parallel: no (integration; shared shell)
- Write: `frontend/src/app/shell.tsx`, `frontend/src/components/preset-selector.tsx`,
  `frontend/src/components/character-chip.tsx`,
  `frontend/src/app/screens/character.tsx`, `frontend/src/styles/shell.css`,
  `frontend/src/styles/screens.css`, `frontend/src/app/shell.test.tsx`
- Read: contract §characterdoc; `rg -n 'export' frontend/src/app/builder-state.tsx`
- Do not read: `frontend/src/features/**`, backend services
- Output: one `Character:` dropdown with `Presets` / `Imported` / `Created`
  groups and a lightning-bolt marker on presets; no `Manage` button; no
  `Undo last change`; no `character-screen__links` row; human-readable snapshot
  text instead of `1.7.6:56056ea6:f3abda70`; category actions behind a 3-dot menu
  with `Reset to preset` / `Reset to saved` / `Reset to vault` per character
  kind, `Reset to saved` disabled when no saved doc exists; delete explanatory
  sub-headers above controls
- Accept: `npm test -- --run`; `npm run build`
- Context: M; shared-file handoff required
- Status: done 2026-11-29. Single Character dropdown with grouped presets,
  kebab reset menu, human-readable snapshot; reviewed with only LOW notes
  (unused `PresetSelector` component, chip hover CSS lives in global
  `components.css`).

## T4.2 — Character rename

- Feedback: C4
- Size: S
- Depends: —
- Parallel: yes
- Write: `frontend/src/features/character/saved/saved-characters.tsx`,
  `saved-characters.css`, `saved-characters.test.tsx`,
  `frontend/src/db/characters.ts`, `frontend/src/db/characters.test.ts`
- Read: contract §characterdoc `CharacterSummary`; `rg -n 'export' frontend/src/db/index.ts`
- Do not read: app shell, search, backend
- Output: pencil affordance per character row plus inline rename on the Character
  page; persistence updates `CharacterDoc.name`, the IndexedDB summary, and
  `updatedAt`; empty/duplicate names rejected with a test
- Accept: `npm test -- --run`
- Context: S
- Status: done 2026-11-29. Rename wired through `db/characters.ts` and the saved
  list plus inline Character-page rename; review follow-up: renaming the open
  character does not refresh the store doc, so a later Save can restore the old
  name (deck: wave 5 backlog).

## T4.3 — Talents tab trims

- Feedback: T1, T2, T3
- Size: M
- Depends: —
- Parallel: yes
- Write: `frontend/src/features/talents/talents-tab.tsx`,
  `frontend/src/features/talents/talents-tab.test.tsx`,
  `frontend/src/features/talents/talents.css`
- Read: contract §catalog; `rg -n 'unknown|granted|detail' frontend/src/features/talents -g '!*.test.*'`
- Do not read: app shell, backend
- Output: drop the `hide unknown` / `show unknown` toggle and always render the
  categories known to the character with no locked concept; delete the `Granted`
  tab, `GrantedPanel`, and `GrantedView` plumbing; the `Details` tab renders the
  same description component the search panel uses (single import from
  `frontend/src/features/search/detail` is the one allowed cross-feature import)
- Accept: `npm test -- --run`; `npm run build`
- Context: M
- Status: done 2026-11-29. Granted plumbing removed (tab, panel, view, board
  field, props). Follow-up for wave 5: `learnCategoryOp`, `CategoryView.canLearn`
  and the `unknown`/`optional` board groups are now unused exports.

## T4.4 — Talent box menu, icons, file:/// guard

- Feedback: M1, I5, E1, E1a
- Size: M
- Depends: —
- Parallel: yes
- Write: `frontend/src/features/search/detail/talent-detail-panel.tsx`,
  `talent-detail-panel.test.tsx`, `detail.css`, a new
  `frontend/src/features/search/detail/context-menu.tsx`,
  `frontend/src/features/search/results/results-list.tsx`,
  `results-list.test.tsx`, `results.css`
- Read: contract §catalog talent `image`; `rg -n 'file:///' frontend/src`
- Do not read: `frontend/src/app/**`, backend
- Output: all talent-box actions move behind a 3-dot menu containing the edit
  actions plus `Copy Deep Link`; no inline action buttons; talent and prodigy
  icons render from `/images/talents/<image>`; locate and remove the `file:///`
  reference if it lives in these files, otherwise report the exact path in the
  handoff and leave it alone; add a test asserting no file under `frontend/src`
  contains `file:///`
- Accept: `npm test -- --run`; `npm run build`
- Context: M
- Status: done 2026-11-29. 3-dot context menu, `/images/talents/<image>` icons
  with initial-tile fallback, guard test rooted at `frontend/src` with a
  non-empty assertion. Prodigy hits still carry no image data; follow-up for
  the search index.

## T4.5 — Antimagic eligibility fixes

- Feedback: A1, A2, A3
- Size: S
- Depends: —
- Parallel: yes
- Write: `frontend/src/features/actions/eligibility.ts`,
  `frontend/src/features/actions/permanent-actions.test.tsx`,
  `frontend/src/features/actions/permanent-actions.tsx`
- Read: contract §characterdoc `antimagic`/`antimagic_adept`;
  `rg -n 'arcaneKnowledgeCategoryIds|Brotherhood' frontend/src/features/actions`
- Do not read: search, talents, backend
- Output: known arcane **categories** no longer block or cause an "unlearn"
  message; the non-existent "Antimagic Brotherhood" wording is gone everywhere
  in this feature; the Antimagic Adept action is hidden unless
  `doc.antimagic` is set. Update tests to the new rules.
- Accept: `npm test -- --run`
- Context: S
- Status: done 2026-11-29. Fixture wording is normalized at display time
  (`permanentActionCopy`); follow-up for wave 5: fix
  `backend/data/permanent_items.json` wording and regenerate, then drop the
  shim.

## T4.6 — Drop the stat soft-cap warning

- Feedback: W1
- Size: S
- Depends: —
- Parallel: yes
- Write: `frontend/src/features/sheet/helpers.ts`,
  `frontend/src/features/sheet/helpers.test.ts`,
  `frontend/src/features/sheet/general-panel.tsx`,
  `frontend/src/features/sheet/sheet-tab.test.tsx`
- Read: `rg -n 'soft cap|statSoftCapWarning' frontend/src/features/sheet`
- Do not read: other features, backend
- Output: remove `statSoftCapWarning` and its UI copy; keep the 1–100 hard bound
  and clamping unchanged; delete or rewrite the tests that assert the warning
- Accept: `npm test -- --run`
- Context: S
- Status: done 2026-11-29. Also dropped the `statSoftCapWarning` re-export from
  `frontend/src/features/sheet/index.ts` (authorized by the orchestrator).
  `statSoftCaps()` remains but is now unused by app code.

## T4.7 — Strip colour markup from generated names

- Feedback: T4 (data half)
- Size: S
- Depends: —
- Parallel: yes
- Write: `backend/scan_prodigies.py`, `backend/fixtures/catalog.json`,
  `frontend/fixtures/catalog.json`
- Read: `rg -n 'name' backend/scan_prodigies.py`;
  `backend/tools/validate_fixtures.py`
- Do not read: runtime rendering code, frontend features
- Output: generated catalog names carry no `#...#` markup (6 prodigies are
  affected today); fixture regeneration is scripted, never hand-edited; both
  fixture copies stay byte-identical
- Accept: `python3 backend/tools/validate_fixtures.py --check`;
  `rg -c '#[A-Z_]+#' backend/fixtures/catalog.json` returns 0
- Context: S
- Status: done 2026-11-29. Stripping lives in `scan_prodigies.py
  --strip-catalog` as a post-pass; follow-up for wave 5: move it into
  `backend/lua/builder_catalog.lua` so regeneration preserves it.

## T4.8 — Evolution gating and internal-talent list

- Feedback: D1, S7 support data
- Size: M
- Depends: T4.7 (fixture conflict)
- Parallel: no
- Write: `backend/scan_categories.py`, `backend/data/optional_categories.json`,
  `backend/fixtures/catalog.json`, `frontend/fixtures/catalog.json`,
  a new `backend/data/internal_talents.json`, `backend/test_scan_categories.py`
- Read: contract §catalog; `docs/character-model.md` §birth;
  `rg -n 'evolution' backend/scan_categories.py backend/data`
- Do not read: frontend features, runtime renderers
- Output: class-evolution categories are gated to their own class (Sun Paladin
  evolutions only for Sun Paladin), derived from engine birth/evolution data with
  a curated allowlist for the cases the scan cannot prove; optional sources stay
  truthful (`spell/storm` no longer offered as a Wyrmic quest option); emit
  `internal_talents.json` listing every catalog id whose display name does not
  resolve (249 today) so the frontend can filter without engine access
- Accept: `python3 backend/tools/validate_fixtures.py --check`;
  `python3 -m unittest backend.test_scan_categories -v`
- Context: M
- Status: done 2026-11-29. Evolution gating landed as `optionalCategories[]
  .eligibility` (Sun Paladin/Archmage/Lich, 14 of 45 entries); `spell/storm`
  removed, `cunning/poisons` kept; `internal_talents.json` holds the 249 ids.
  `builder_catalog.py` passes `eligibility` through (authorized scope
  extension).

## T4.9 — Search scope filtering and source labels

- Feedback: S7, D2, D3
- Size: M
- Depends: T4.8
- Parallel: yes
- Write: `frontend/src/features/search/filters/availability.ts`,
  `availability.test.ts`, `frontend/src/features/search/browse/category-tree.ts`,
  `category-browser.test.tsx`, `frontend/src/features/talents/model.ts`,
  `frontend/src/features/talents/talents-tab.test.tsx`
- Read: contract §catalog; `backend/data/internal_talents.json`
- Do not read: app screens, backend generators
- Output: hide the `misc/objects`, `other/objects`, and `inscriptions/*` families
  and every id in `internal_talents.json` from search and availability; keep them
  available to a future advanced-search toggle; for `race/parasite` only the
  `optional-trainer` badge word `trainer` becomes `omnomnom` (category name
  stays `parasite`), without a new source kind; quest gating keeps the plain
  `quest` wording
- Accept: `npm test -- --run`
- Context: M
- Status: done 2026-11-29. Advanced families and 249 internal ids hidden behind
  `includeAdvanced`; `race/parasite` trainer badges display `omnomnom` while the
  category stays `parasite`; subclass-gated optional categories marked
  unavailable. Follow-up: the hide list is
  duplicated in `talents/model.ts` instead of importing from
  `search/filters/availability`.

## T4.10 — Vault doll layers

- Feedback: I2 (parse half)
- Size: M
- Depends: —
- Parallel: yes
- Write: `backend/vault.py`, `backend/test_vault.py`,
  `backend/fixtures/vault-example.json`
- Read: `rg -n 'charsheet|chardoll|sections' backend/vault.py`;
  contract §vault
- Do not read: frontend features, image tooling
- Output: parse `div.chardoll` image stacks into an ordered `icon_layers` list of
  local paths (`/images/gfx-tome/...`, `/images/gfx-ashes/...`, other DLC
  prefixes as found), leaving `player`/`derived` untouched; update the example
  fixture through the normal regeneration path, not by hand
- Accept: `python3 -m unittest backend.test_vault -v`;
  `python3 backend/tools/validate_fixtures.py --check`
- Context: M
- Status: done 2026-11-29. `icon_layers` documented in contract §Vault by the
  integration owner; reviewed with LOW notes only (no explicit empty-list
  test; fixture re-sorted by the exporter).

## T4.11 — Vault import interaction

- Feedback: I1, I3, I4
- Size: M
- Depends: T4.10 (payload shape)
- Parallel: yes
- Write: `frontend/src/features/character/import/character-import.tsx`,
  `character-import.css`, `character-import.test.tsx`,
  `frontend/src/features/character/import/loaders.ts`,
  `frontend/src/features/character/import/types.ts`
- Read: contract §vault; `rg -n 'export' frontend/src/features/character/import`
- Do not read: app shell, db layer, backend
- Output: a single input accepting either a vault URL or a username; the whole
  vault row is the import affordance with hover/active/focus states (no small
  per-row Import button); the character name links to the vault page; the row
  renders the doll layers from `/images/...` stacked exactly like the vault
- Accept: `npm test -- --run`; `npm run build`
- Context: M
- Status: done 2026-11-29. Whole-row import with doll layers; reviewed with LOW
  notes only (dead/winner border colour lost on hover, link not clicked in
  test). Shared `VaultResponse.icon_layers` added by the integration owner.

## T4.12 — Local image sync pipeline

- Feedback: I2 (infrastructure half)
- Size: M
- Depends: —
- Parallel: yes
- Write: `scripts/sync-images.py`, `.gitignore`
- Read: `AGENTS.md` §Run; the `_64`/`ascii_` naming under
  `game/modules/tome/data/gfx/shockbolt/player`
- Do not read: frontend features, backend renderers
- Output: copy talent icons (`gfx/talents/*.png` → `frontend/public/images/talents/`),
  class icons and the attachment/doll image sets used by `birth_dolls.json`
  (`class-icons/` under `frontend/public/images/`), and the player layer trees for the base game plus every detected DLC into a
  gitignored `frontend/public/images/`, preserving the `/images/gfx-tome/...`,
  `/images/gfx-ashes/...` layout the vault uses; `--check` mode reports missing
  files without copying; re-runs are idempotent; no engine needed at runtime
  once `dist` is built
- Accept: `python3 scripts/sync-images.py --check` after a sync;
  `npm run build`; `dist/images/talents/` non-empty
- Context: M
- Status: done 2026-11-29. `scripts/sync-images.py` syncs 22.4k files
  idempotently, `--check` exits non-zero for missing or stale files, `--prune`
  removes orphans. Base-before-DLC precedence is a documented choice; a DLC
  re-shipping a base icon name loses to the base art.

## T4.13 — Search split view and deep links

- Feedback: S3, S4, S5, S6
- Size: L
- Depends: T4.4, T4.9
- Parallel: no (integration; router + screen)
- Write: `frontend/src/app/router.tsx`, `frontend/src/app/screens/search.tsx`,
  `frontend/src/app/router.test.ts` (create if absent)
- Read: contract §routing if present; `rg -n 'parseHash|navigate' frontend/src/app/router.tsx`
- Do not read: feature internals beyond exported props
- Output: `#/talent/<id>` and `#/search/category/<path>` resolve and update the
  hash on every selection; a talent opens inside its category, scrolled to the
  right entry; desktop and wide tablet keep results beside the detail, mobile
  shows one pane and browser back restores the previous result list and scroll
  position client-side
- Accept: `npm test -- --run`; `npm run build`
- Context: L; split router from layout if the diff grows
- Status: done 2026-11-29. `#/talent/<id>` and `#/search/category/<path>`
  resolve and push history; Browse scroller offset is restored from history
  state on Back; unknown ids show a not-found pane; `?q=` deep links keep the
  category context. Tests use `createElement` because the card mandates `.ts`.

## T4.14 — Birth doll data for created characters

- Feedback: I2b
- Size: L
- Depends: —
- Parallel: yes
- Write: `backend/scan_dolls.py`, `backend/data/birth_dolls.json`,
  `backend/test_scan_dolls.py`
- Read: `game/modules/tome/dialogs/Birther.lua` (`moddable_attachement_spots`,
  `attachement_spots`, class icon paths near line 60),
  `game/modules/tome/data/birth/races/*.lua` (`moddable_attachement_spots`,
  `moddable_attachement_spots_sexless`),
  `game/modules/tome/data/gfx/shockbolt/attachements.lua` (`dolls.*` tables)
- Do not read: frontend, vault, image tooling
- Output: `birth_dolls.json` giving, per race/subrace, the base doll image set and
  sexless flag, and per class the class icon slug; plus the attachment image names
  the Birther stacks for a fresh character (confirm first what the Birther actually
  draws — a Skirmisher should come out with shield and sling). Deterministic;
  regenerated by script only
- Accept: `python3 -m unittest backend.test_scan_dolls -v` (two runs byte-identical)
- Context: L; split the Birther probe from serialization if needed
- Status: done 2026-11-29. Scanner derives race/subrace doll sets, class icon
  slugs, and per-class starter stacks from engine birth/gfx data; 16 tests pin
  the Skirmisher shield+sling case and the LAYER_ORDER invariant.

## T4.15 — Created-character avatar

- Feedback: I2b
- Size: M
- Depends: T4.12, T4.14
- Parallel: yes
- Write: `frontend/src/features/character/avatar/avatar.tsx`,
  `frontend/src/features/character/avatar/avatar.css`,
  `frontend/src/features/character/avatar/avatar.test.tsx`
- Read: `backend/data/birth_dolls.json`; contract §catalog race/class ids
- Do not read: app shell, vault import, backend generators
- Output: a stacked-image avatar component that takes a race/subrace and class and
  renders the Birther-style combination from `/images/...` with the correct order
  and fallbacks; report the one-line wiring change the integration owner must make
  in `frontend/src/components/character-chip.tsx` rather than editing it
- Accept: `npm test -- --run`; `npm run build`
- Context: M
- Status: done 2026-11-29. `CharacterAvatar` stacks Birther layers from
  `/images/...` using a projection of `birth_dolls.json`, guarded by a drift
  test; integration owner wired it into `character-chip.tsx` (authorized scope
  extension).

## T4.16 — Wave 4 QA gate

- Feedback: S2, plus regression cover for the wave
- Size: M
- Depends: T4.1–T4.15
- Parallel: no
- Write: `frontend/e2e/wave4.spec.ts`, `docs/builder-perf.md`
- Read: `frontend/e2e/` existing specs; `docs/builder-perf.md` budgets
- Do not read: feature source
- Output: mocked e2e covering deep-linked talent, category deep link, split vs
  mobile layout, filtered internal talents absent from results, rename flow, vault
  doll rendering, and the created-character avatar; record request counts against
  the existing budgets
- Accept: `npm test -- --run`; `npm run test:e2e`; `npm run build`
- Context: M
- Status: done 2026-11-29. Mocked `wave4.spec.ts` (18 tests) covers deep
  links, split/mobile, internal-family filtering, rename, vault dolls, avatar;
  `builder.spec.ts` updated to the T4.1/T4.4 chrome (12 tests). Suite: 290 unit
  tests, 30/30 e2e, build 503.42 kB / 150.48 kB gzip.

---

# Wave 5 — UX follow-up pass

Status: done 2026-12-01. Seven cards merged; final suite 329 unit tests in 43
files, 46/46 mocked e2e (23 desktop + 23 mobile), build 506.52 kB / 151.61 kB
gzip JS. Source: `/tmp/opencode/next-phase-notes.md` (answered copy).
No HTTP, fixture, or document shape changes in this wave; contract reads are for
shape reference only.

Order: T5.1, T5.2, T5.4 in parallel; then T5.3 (needs T5.2 labels) and T5.5
(needs T5.4's import-result convention); T5.6 is integration-owner work and can
run any time; T5.7 last.

Scope boundaries: keep `frontend/src/app/builder-state.tsx`, the router, and
`docs/builder-contract.md` untouched. The `file:///` security error stays parked
by the user; do not chase it.

## T5.1 — Creation: combined race and class pickers

- Size: M
- Depends: —
- Parallel: yes
- Write: `frontend/src/features/character/create/form.ts`,
  `form.test.ts`, `character-create.tsx`, `character-create.test.tsx`,
  `character-create.css`, `index.ts`
- Read: catalog `races[]`/`classes[]` shape in `frontend/fixtures/catalog.json`;
  `rg -n 'raceNames|subraceNames|classNames|subclassNames|setRace|setSubrace|setClass|setSubclass' frontend/src/features/character/create`
- Do not read: app screens, other feature folders
- Output: Race and Subrace become one `Race` select, Class and Subclass become
  one `Class` select; each list is `<optgroup>`-sectioned by superclass with one
  entry per subrace/subclass (the Birther grouping). Hide the `Tutorial
  Adventurer` and `None` class groups and any section with no entries
  (`Tutorial Human` race); keep `Adventurer` as its own group with `Adventurer`
  and `Wanderer` entries. Selecting an entry updates both `identity.race` and
  `identity.subrace` (and class/subclass) through new `setRaceEntry` /
  `setClassEntry` helpers; the form state and `CharacterDoc` shape are unchanged,
  so the header chip, random reroll, and preset seeding keep working.
- Accept: `npm test -- --run`; `npm run build`
- Context: M
- Status: done 2026-12-01 (295 tests; merged as `840ba15`)

## T5.2 — Preset tier labels and dead selector removal

- Size: S
- Depends: —
- Parallel: yes
- Write: `frontend/src/components/preset-selector.tsx`,
  `frontend/src/components/character-chip.tsx`,
  `frontend/src/components/character-chip.test.tsx`,
  `frontend/src/app/shell.test.tsx`,
  `frontend/src/styles/components.css`
- Read: `rg -n 'PRESET_OPTIONS|presetLabel|preset-selector' frontend/src`
- Do not read: `frontend/src/features/**`, `frontend/e2e/**`
- Output: tier labels become `Early Game` / `Mid Game` / `Late Game`; dropdown
  rows read exactly that label with no ` preset` suffix, under the unchanged
  `Presets` group header; delete the unused `PresetSelector` component and the
  `.preset-selector*` rules in `components.css`; keep the `PRESET_OPTIONS` and
  `presetLabel` exports the chip consumes.
- Accept: `npm test -- --run`; `npm run build`
- Context: S
- Note: e2e label selectors are updated by T5.3, so a red `builder.spec.ts` in
  between is expected.
- Status: done 2026-12-01 (291 tests; merged as `072aab3`). Follow-up folded
  into T5.3: the create screen's preset-tier radios still read
  `Early`/`Mid`/`Late`.

## T5.3 — Adept toggle at the top of Search

- Size: S
- Depends: T5.2 (same e2e file)
- Parallel: yes (after T5.2)
- Write: `frontend/src/features/search/filters/adept-toggle.tsx`,
  `adept-toggle.test.tsx`, `filters.css`, `index.ts`,
  `frontend/src/app/screens/search.tsx`,
  `frontend/src/features/character/create/character-create.tsx`,
  `character-create.test.tsx`, `frontend/e2e/builder.spec.ts`
- Read: `rg -n 'adept|setAdept|presetContext' frontend/src/app/builder-state.tsx
  frontend/src/app/screens/search.tsx`; `filters/search-scope-controls.tsx`
- Do not read: character screen, backend
- Output: a prominent, labelled `Adept` checkbox above the scope controls on
  Search, bound to `useBuilderState().adept`/`setAdept`, with a one-line hint
  that it swaps the cached preset bundle; keep the chip dropdown's Adept
  checkbox. Update `builder.spec.ts`: scope the chip checkbox to the character
  menu (two `Adept` checkboxes now exist) and refresh the `Late preset` label to
  `Late Game`. Also bring the create screen's preset-tier radios from
  `Early`/`Mid`/`Late` to the same `Early Game`/`Mid Game`/`Late Game` labels
  (T5.2 follow-up) and update their test. Unit test asserts toggling calls
  `setAdept`.
- Accept: `npm test -- --run`; `npm run build`;
  `npx playwright test e2e/builder.spec.ts`
- Context: S/M
- Status: done 2026-12-01 (299 tests, 14 e2e; merged as `e010525`). Deviations:
  the toggle's accessible name is `Adept preset bundle` (visible label `Adept`)
  so the chip's unscoped test query stays unique; nits for later: hint is a
  sibling of the label and `aria-label` overrides the `<label>` name source.

## T5.4 — Character subtabs, tab persistence, replace prompt

- Size: L
- Depends: —
- Parallel: yes
- Write: `frontend/src/app/screens/character.tsx`,
  `frontend/src/app/screens/character-tabs.ts`,
  `character-tabs.test.ts`, `replace-character.ts`,
  `replace-character.test.ts`, `replace-character-dialog.tsx`,
  `replace-character-dialog.test.tsx`, `frontend/src/styles/screens.css`
- Read: `rg -n 'mode|dirty|doc' frontend/src/features/character/state/store.ts`
  (state fields only); `rg -n 'localStorage' frontend/src/features/search/filters/storage.ts`;
  `frontend/src/components/modal.tsx` (import only, do not edit)
- Do not read: `features/character/import/**`, `features/character/saved/**`,
  backend
- Output: Create / Import / Saved become three subtabs with the current-character
  summary and Save button above them; the selected tab persists under
  `tome-builder.character-tab` and is restored on reload, with invalid or
  missing values falling back to Create. A successful import switches to Create;
  opening a saved character stays on Saved. Before create, import, or opening a
  saved character would replace a *different* loaded character that is dirty and
  not a preset, show a modal prompt with `Save and continue` / `Replace without
  saving` / `Cancel`; preset documents are replaced silently; a failed save
  aborts the replacement and reuses the existing error line. The screen's import
  callback resolves `false` when the user cancels and `true` when applied
  (T5.5 reads this).
- Accept: `npm test -- --run`; `npm run build`
- Context: L; split tab persistence from the prompt if the diff grows
- Status: done 2026-12-01 (316 tests; merged as `93c7235`). One review rework
  round: three-button save/replace prompt, preset + different-character guard,
  import→Create switch, `tome-builder.character-tab` key, rendered hidden panels.
  Pending T5.5: drop the `as unknown as` import-handler cast in `character.tsx`.

## T5.5 — Vault link imports immediately and copy cleanup

- Size: M
- Depends: T5.4 (import-result convention)
- Parallel: no (after T5.4)
- Write: `frontend/src/features/character/import/character-import.tsx`,
  `character-import.css`, `character-import.test.tsx`, `types.ts`,
  `frontend/src/app/screens/character.tsx` (drop the T5.4 return-type cast only)
- Read: contract §Vault additions;
  `rg -n 'preview|handleVault|isVaultUrl|ImportHandler' frontend/src/features/character/import`;
  the `importHandler` cast in `frontend/src/app/screens/character.tsx` only
- Do not read: other app screens, db layer, backend
- Output: submitting a vault URL loads and imports it in one step, with no
  preview row and no "select the row" stage; a username still lists rows with
  load-more and whole-row import. A bad/404/dead URL shows the error inline,
  keeps the typed value, and does not fall back to a row list. Copy becomes
  heading `Import a character`, one field labelled `te4.org username or vault
  URL:`, the placeholder as the only hint, and button `Import`; delete the hint
  paragraph, the dead/winner colour sentence, and the `Imported talents are not
  re-learnt` sentence. `ImportHandler` may return `false` (declined by the
  screen) and the component then shows no success status. Tests: URL submit
  calls `onImport` once without any extra click; a failing URL preserves the
  input and shows the error; the username listing path still imports a row.
- Accept: `npm test -- --run`; `npm run build`
- Context: M
- Status: done 2026-12-01 (327 tests; merged as `c70c9b2`). T5.4 cast removed;
  review clean apart from the expected `wave4.spec.ts` drift, repaired by T5.7.

## T5.6 — Image sync in the build tooling

- Size: S
- Depends: —
- Parallel: yes (sole writer of `frontend/package.json` and `README.md`)
- Write: `scripts/sync-images.py`, `frontend/package.json`, `README.md`,
  `AGENTS.md`
- Read: `rg -n 'add_argument|resolve_root|return 1' scripts/sync-images.py`;
  `AGENTS.md` §Run
- Output: a `--if-available` flag that prints a one-line note and exits 0 when
  the ToME tree cannot be found, while `--check` stays strict; a `prebuild` npm
  hook running `python3 ../scripts/sync-images.py --if-available`; a
  `sync:images` script for manual and `--check` runs; README and AGENTS §Run say
  the icons/dolls materialise at build time and name the script. No `predev`
  hook: the sync hashes ~22k files and would slow every dev start.
- Accept: `python3 scripts/sync-images.py --if-available --tome-root
  /nonexistent` exits 0 with the skip note; `python3 scripts/sync-images.py
  --check --tome-root /nonexistent` exits non-zero; `cd frontend && npm run
  build` passes and `frontend/dist/images/talents/` is non-empty where the engine
  exists; `npm test -- --run`
- Context: S
- Note: this is the only card allowed to touch `frontend/package.json`; no other
  child may edit it during Wave 5.
- Status: done 2026-12-01 (build-time sync, `--if-available`, docs; merged as
  `16361c5`). Review LOW notes: `prebuild` needs `python3` on PATH; no dedicated
  check script (use `npm run sync:images -- --check`).

## T5.7 — Wave 5 QA gate

- Size: M
- Depends: T5.1–T5.6
- Parallel: no
- Write: `frontend/e2e/wave5.spec.ts`, `frontend/e2e/wave4.spec.ts`,
  `docs/builder-perf.md`
- Read: `frontend/e2e/support.ts` helpers; existing specs for selector style;
  `docs/builder-perf.md` budgets
- Do not read: feature source
- Output: mocked flows for the combined race/class picker (`Tutorial Adventurer`
  absent, `Wanderer` reachable under `Adventurer`), the new tier labels, the
  Search Adept toggle swapping the bundle, Character subtab persistence across
  reload, one-step vault URL import landing on Create, a bad vault URL keeping
  the typed text, and the replace prompt's Save / Replace / Cancel branches;
  record request counts against existing budgets and note the new build-time
  image sync cost.
- Regression repair in `wave4.spec.ts` (known failures on `main` today, 3 tests
  × 2 projects): `choose()` must select the combined picker's subrace/subclass
  values (`Cornac`, `Arcane Blade`, `Female`) instead of `Human`/`Warrior`; the
  rename test must open the `Saved` subtab before touching
  `.saved-characters__name`; the vault row test becomes a one-step URL import
  (open the `Import` subtab, fill the URL, click `Import`, expect the avatar and
  `GET /vault` count 1) with no `Load character`/row-button stage.
- Accept: `npm test -- --run`; `npm run test:e2e`; `npm run build`
- Context: M
- Status: done 2026-12-01 (327 unit tests, 46 e2e, build 506.39 kB / 151.61 kB
  gzip; merged as `d57e65b`). Repaired three `wave4.spec.ts` regressions
  (combined picker values, Saved tab, one-step vault import) and refreshed
  `docs/builder-perf.md`. Close-out by the integration owner: `/vault` error
  bodies have no contract `code`, so `lib/api.ts` now shows their `error`
  message instead of raw JSON (unit-tested); final suite 329 unit tests.

## Wave 5 close-out (T5.8–T5.10)

Status: done 2026-12-03. Three follow-ups merged; wrong-but-quiet errors now carry
the contract `code`, the Adept toggle is named by its visible label with a
clickable hint, and the replace dialog cannot double-save.

## T5.8 — Contract error codes for `/vault`

- Size: S
- Depends: —
- Parallel: yes
- Write: `backend/vault.py`, `backend/test_vault.py`
- Read: contract §Errors; `rg -n 'class VaultError|raise VaultError'
  backend/vault.py`
- Do not read: frontend, Lua renderer, `backend/server.py` (integration-owned)
- Output: `VaultError` carries a stable `code` derived from its status (400
  `invalid_vault_url`, 404 `vault_not_found`, 502 `vault_upstream_error`, 504
  `timeout`, otherwise `vault_error`), with an optional constructor override and
  unchanged message/status behaviour. Tests pin the mapping and the override.
  The route wiring in `backend/server.py` and its route test are the integration
  owner's follow-up, because that file is not writable by task agents.
- Accept: `python3 -m unittest discover -s backend -p 'test_*.py'`;
  `python3 -m py_compile backend/vault.py`
- Context: S
- Status: done 2026-12-03 (158 backend tests; merged as `d16537c`). Integration
  wiring in `backend/server.py` sends `exc.code` from both `/vault` handlers and
  gives the neighbouring `RequestError`/timeout/`CharactersError`/503/404
  branches codes; verified live with `PORT=8123` against `POST`/`GET /vault`
  (`invalid_vault_url`, `invalid_request`) and an unknown talent (`not_found`).

## T5.9 — Adept toggle accessible name and clickable hint

- Size: S
- Depends: —
- Parallel: yes
- Write: `frontend/src/features/search/filters/adept-toggle.tsx`,
  `adept-toggle.test.tsx`, `filters.css`, `frontend/src/app/shell.test.tsx`,
  `frontend/e2e/builder.spec.ts`, `frontend/e2e/wave5.spec.ts`
- Read: `rg -n 'Adept preset bundle|name: "Adept"' frontend/src frontend/e2e`
- Do not read: character screen, backend
- Output: the checkbox takes its accessible name from the visible `Adept`
  label (drop `aria-label="Adept preset bundle"`), and the hint text becomes a
  clickable `<label htmlFor>` so clicking it toggles the box; keep
  `aria-describedby` pointing at the hint and keep the current styling. Update
  the unit test names and add a hint-click case; scope the shell test's chip
  query to `getByRole("group", { name: "Current character" })` since two `Adept`
  checkboxes now share that name; refresh the e2e accessible-name assertions.
- Accept: `npm test -- --run`; `npm run build`;
  `npx playwright test e2e/builder.spec.ts e2e/wave5.spec.ts`
- Context: S
- Status: done 2026-12-03 (330 tests, 28 e2e; merged as `e5b03f9`). Close-out nit:
  the hint-click test now also pins a single call.

## T5.10 — Replace dialog cannot double-save

- Size: S
- Depends: —
- Parallel: yes
- Write: `frontend/src/app/screens/replace-character-dialog.tsx`,
  `replace-character-dialog.test.tsx`, `frontend/src/app/screens/character.tsx`
- Read: `rg -n 'saving|saveAndContinue|ReplaceCharacterDialog'
  frontend/src/app/screens/character.tsx`
- Do not read: import/create/saved features, backend
- Output: the dialog takes a `saving` prop; while true every action button is
  disabled (Save reads `Saving…`), Escape/close are ignored so a cancel cannot
  race the in-flight save, and a failed save re-enables the actions. The screen
  passes its existing `saving` state. Tests cover the disabled state (a click
  does not call the handler) and the re-enabled state.
- Accept: `npm test -- --run`; `npm run build`
- Context: S
- Status: done 2026-12-03 (332 tests; merged as `34babd2`). `saving` defaults to
  false; notes: the modal is unrecoverable while a save never settles (IndexedDB
  only, no network hang path), and the inert close control stays enabled-looking.

---

# Wave 6C — review revision mini phase

Status: **done 2026-12-04**. Dispatch source is
[`builder-wave6c-plan.md`](builder-wave6c-plan.md); the cards below are the
authoritative instructions until the wave closes. This is a correction pass over
the merged Wave 6B build, not a new feature wave.

| Card | Scope | Status |
| --- | --- | --- |
| W6C.1 | Freeze revision rules in the contract | done |
| W6C.2 | Search landing route and Character/Import tab | done |
| W6C.3 | Remove the empty “No character” chip state | done |
| W6C.4 | “Go to vault” on character surfaces | done |
| W6C.5 | Deduplicate identity line words | done |
| W6C.6 | Preset start uses the correct tier seed | done |
| W6C.7 | Adept context switch renders without stale values | done |
| W6C.8 | Backend continuity and one outage banner | done |
| W6C.9 | QA and close-out | done |

Order: W6C.1; then W6C.2, W6C.3, W6C.5, W6C.6, W6C.7 in parallel; W6C.4 after
W6C.3; W6C.8 after W6C.2 and W6C.6; W6C.9 last.

Wave 6C close-out (2026-12-04):

- Search (`#/search`) is the landing route; `/`, empty hashes, and unknown
  top-level hashes resolve to Search. Top-level nav is Search, Character, Sheet,
  Talents, Prodigies. Character opens on Import, and legacy `#/import` replaces
  the hash with `#/character` and selects the Import tab.
- The empty chip shows `Presets: <tier> preset`; “No character” is gone.
  Imported documents expose “Go to vault” in the chip kebab and
  `.character-screen__current`; `CharacterSummary.vaultUrl` is the display-only
  projection. Identity lines collapse adjacent duplicate words.
- Preset starts use the tier seed (Early 10/10, Mid 25/50, Late 50/100) through
  the shared `frontend/src/data/presets/seed.ts` helper, and both the start
  button and Create → Preset path are pinned by tests.
- Adept context changes key detail state by talent + preset/document context;
  stale async results are discarded and same-key requests deduplicated.
- Backend down/unknown no longer unmounts routes or clears catalog/preset/
  document/import state. One shell banner reports the outage; engine-mismatch
  blocking is unchanged. Import refuses new `/vault` or `/players*` requests
  while down but keeps the typed field and listing.
- Verification: 446 unit tests in 50 files; 94 mocked e2e (47 per project);
  backend 199 tests (3 skipped); build 531.05 KB raw / 159.01 KB gzip JS,
  76.20 KB / 10.23 KB gzip CSS. Request delta: no new API endpoints; the
  top-level Import route is replaced by Character → Import.
- E2E repairs outside the nominal W6C.9 Write list (authorized by the
  integration owner): `wave4.spec.ts`, `wave5.spec.ts`, `wave6a.spec.ts`, and
  `wave6b.spec.ts` were updated for the Search landing route, Character →
  Import, the preset chip label, and mounted-route outage behaviour.
- Deferred: none for Wave 6C.

# Wave 7 — advanced display descriptions

Status: done 2026-12-06. Source: **P2** in the Wave 4 feedback list. This closes
the P2 backlog item without using `talent_scaling` data yet.

## W7.1 — Five-value descriptions and current-level bold

- Size: M
- Depends: —
- Parallel: yes
- Write: `frontend/src/app/screens/search.tsx`,
  `frontend/src/features/search/detail/*`,
  `frontend/src/features/talents/talents-tab.tsx`,
  `frontend/src/app/screens/talents.tsx`,
  `frontend/src/data/presets/render-context.ts`,
  `frontend/src/lib/api.ts`, `frontend/src/lib/types.ts`,
  `backend/preset_service.py`, `backend/builder_presets.py`,
  `backend/test_preset_service.py`, `backend/tools/validate_fixtures.py`,
  `frontend/public/builder-data/` (index context + manifest),
  `frontend/src/data/static/client.ts`, contract/plan/task docs
- Read: `docs/builder-contract.md` §Advanced display descriptions,
  §Preset bundles; `API.md` §`show_points`
- Output: character and preset detail render `show_points: true`; current raw
  level gets `talent-detail__description--raw-<n>`; raw 0 and no-character
  contexts have no bold value; `acronym.talent-points` and its `title` survive
  sanitization. Preset mode uses the synthetic context carried by the preset
  index and keeps the static single-level description when the backend is down.
- Accept: `npm test -- --run`; `python3 -m unittest discover -s backend -p
  'test_*.py'`; `npm run test:e2e`; `npm run build`
- Status: done 2026-12-06. 450 unit tests, 94 mocked e2e, backend 202 tests.
  Static indexes gained the inline synthetic context (+5.1 KB each; total
  builder-data 6,206,956 B raw / 1,180,851 B gzip; dataVersion
  `a21bfc27…`). Tooltip is the renderer title; `talent_scaling` can replace it
  with richer scaling text later.

# Wave 8 — compact talent grid (proposal)

Status: **done 2026-12-09; deployed**. Source: talent-screen parity review
against the in-game level-up menu. W8.1 froze the contract; all cards W8.0–W8.7
are done, and `scripts/sync-vps.sh` rebuilt and restarted the VPS stack.

Goal: replace the tall per-talent row list with the game's four-column icon
grid, make investing/refunding fast on desktop, and keep it safe and obvious on
touch. The backend needs no new endpoints: `serialize_talent` already returns
`mode`, `points`, `no_unlearn_last`, `require`, `multi_require`, `range`,
`cooldown`, `cost`, `use_speed`, `image`, and `dlc`.

## Decisions (proposed defaults)

- Desktop pointer: left click a tile adds one raw point; right click removes
  one. Clicking the talent name opens detail. Hover may preview, but no
  description request runs on hover alone.
- Coarse pointer (mobile/tablet): tap opens detail; add/remove happen through a
  large `−`/`+` level control in the detail panel, with a visible `+` badge on
  the tile for one-tap invest. No long-press refund.
- Keyboard: focus selects, Enter/Space adds, Delete/Backspace removes; the
  `−`/`+` controls remain reachable from the tile context menu.
- Tiles show icon and `raw/points` only; effective level moves to the detail
  panel (matches the game and saves horizontal space).
- Pool affordability becomes a disabled state with a reason: class-point
  categories spend `pools.class`, generic categories spend `pools.generic`,
  `learn_category` spends `pools.category`.
- Category descriptions, optional/source metadata, and hidden-talent counts move
  out of the card body into a header tooltip or the detail panel.
- Unlearned categories stay hidden by default behind a collapsed
  “Unlearned categories” section (W8.5), not mixed into the known grid.

## W8.1 — Contract revision (integration owner)

- Size: S
- Depends: —
- Parallel: no
- Write: `docs/builder-contract.md`, `docs/builder-tasks.md`
- Read: §Interface behavior → Category advanced controls; §Advanced display
  descriptions; this section
- Output: replace §Category advanced controls with the frozen text; add the
  detail-mechanics paragraph to §Advanced display descriptions. Freeze before
  any Wave 8 code card is dispatched.
- Status: done 2026-12-08 by the orchestrator acting as integration-owner proxy.
  Both sections now carry the four-column grid, desktop/coarse/keyboard
  interaction rules, test-id requirement, and detail mechanics/scaling text.

## W8.0 — Unblock: icon resolver and typed mechanics fields

- Size: S
- Depends: —
- Parallel: yes
- Write: `frontend/src/features/talents/talents-tab.tsx`,
  `frontend/src/features/talents/talents-tab.test.tsx`,
  `frontend/src/features/search/detail/index.ts`, `frontend/src/lib/api.ts`
- Read: `rg -n 'talentImageUrl|TalentDescription' frontend/src`
- Do not read: app shell, backend
- Output: `TalentsTab` defaults `iconUrl` to the shared `talentImageUrl` resolver
  so grid/rows render `/images/talents/<image>` instead of initials; the
  detail index re-exports the resolver; `TalentDescription` types the
  `serialize_talent` fields (`type`, `mode`, `points`, `no_unlearn_last`,
  `require`, `multi_require`, `range`, `cooldown`, `cost`, `use_speed`, `image`,
  `dlc`, `source_code`) with a note that the display fields are HTML under
  `show_points`.
- Accept: `npm test -- --run`; `npm run build`
- Status: done 2026-12-08. 464 unit tests in 51 files; build 533.35 KB raw /
  159.74 KB gzip JS, 75.91 KB / 10.27 KB gzip CSS. No e2e or sync run;
  behavior change is icon rendering only.

## W8.2 — Four-column talent grid

- Size: L
- Depends: W8.0, W8.1
- Parallel: no
- Write: `frontend/src/features/talents/talents-tab.tsx`,
  `frontend/src/features/talents/model.ts`,
  `frontend/src/features/talents/talents.css`,
  `frontend/src/features/talents/talents-tab.test.tsx`, and new files under
  `frontend/src/features/talents/` for the tile/board components
- Read: contract §Category advanced controls; `rg -n 'planTalentPoint|canAdd|poolSources' frontend/src/features/talents`
- Do not read: app shell, backend
- Output: category card = header row (name, mastery, overflow menu, optional
  badge) plus a wrapping `repeat(4, …)` tile grid; tile = icon, `raw/points`,
  state styling for zero/maxed/protected/unaffordable, and selected ring.
  Left click adds, right click removes, name opens detail. Blocked actions
  render/announce the `planTalentPoint` reason. Category counts and per-row
  effective labels leave the grid. Keep the overflow menu behavior and test
  ids; update `talents-tab.test.tsx` for the new DOM.
- Accept: `npm test -- --run`; `npm run build`
- Status: done 2026-12-08. 472 unit tests in 51 files; build 534.87 KB raw /
  160.25 KB gzip JS, 76.81 KB / 10.40 KB gzip CSS. Review fixes: warning-tier
  `no_unlearn_last` note restored, stepper focus selects, Space/icon-click
  tests added. Dead CSS and e2e deferred to W8.6/W8.3.

## W8.3 — Touch interaction model

- Size: M
- Depends: W8.2, W8.4
- Parallel: no
- Write: `frontend/src/features/talents/*` (tile/grid components,
  `talents-tab.tsx`, `talents.css`, tests), `frontend/e2e/wave6b.spec.ts` if its
  Talents assertions change
- Read: contract §Category advanced controls; `docs/builder-perf.md` viewports
- Do not read: app shell, backend
- Output: coarse-pointer branch (`(hover: none)` / `matchMedia`) disables
  `contextmenu` refund, tile tap selects and switches to detail, tile add badge
  is ≥44 px and only shown for coarse pointers, detail gets a sticky large
  `−`/`+` and five-pip level control, and the mobile stepper drops to
  Class / Generic / Details with pools as a compact summary row. No hover-only
  information.
- Accept: `npm test -- --run`; `npm run test:e2e`; `npm run build`
- Status: done 2026-12-09. 492 unit tests in 51 files; 98 e2e tests (desktop +
  mobile); build 542.31 KB raw / 162.04 KB gzip JS, 81.35 KB / 10.97 KB gzip CSS.
  Touch taps select, the ≥44px badge adds, detail gets `−`/`+` plus pips, and
  compact drops the Pools step for a remaining-pool summary. Review fixes:
  pool-limited pips disabled, touch controls carry the contract test ids, coarse
  label matches Enter/Space add, sticky overlap mitigated.

## W8.4 — Detail mechanics and scaling rows

- Size: M
- Depends: W8.2
- Parallel: no
- Write: `frontend/src/features/search/detail/*`
  (`talent-detail-panel.tsx`, `types.ts`, `detail.css`, tests),
  `frontend/src/features/talents/talents-tab.tsx`,
  `frontend/src/app/screens/search.tsx` and its test
- Read: contract §Advanced display descriptions; `API.md` §`/talents`;
  `rg -n 'postTalent|DetailTalent|serialize_talent|show_points' frontend/src/features/talents frontend/src/app/screens/search.tsx backend/lua/tome_descriptions.lua`
- Do not read: auth, vault, unrelated feature folders
- Output: detail renders use mode, cost, range, cooldown, usage speed, the `Is:`
  tags when a serialized field exists (none is serialized today; omit the row
  until one does), one requirement row per raw level, current raw level, unlearn
  prose, and computed effective levels for raw 1–5. Sanitize pre-rendered
  mechanics values. Extend `DetailTalent` with the optional mechanics fields and
  map the `postTalent` response in every character and preset-point path (talents
  tab and search screen); static preset bundles omit mechanics, so render only
  when present. Keep the category codex free of per-talent mechanics. Omit
  absent fields; no invented formulas.
- Accept: `npm test -- --run`; `npm run build`
- Status: done 2026-12-09. 479 unit tests in 51 files; build 538.31 KB raw /
  161.07 KB gzip JS, 77.90 KB / 10.55 KB gzip CSS. Mechanics map through
  `mechanicsFromDescription` in the Talents tab and Search point paths;
  `TalentCategoryPanel` stays mechanics-free. Follow-up: serialize real
  `is_a_type` flags before adding an `Is:` row.

## W8.5 — Unlearned categories and category-point spending

- Size: M
- Depends: W8.3
- Parallel: no (same files as the grid)
- Write: `frontend/src/features/talents/*` (model/tab/components/css/tests)
- Read: contract §Category advanced controls; `rg -n 'learnCategoryOp|canLearn|unknown|optional' frontend/src/features/talents`
- Do not read: app shell, backend
- Output: collapsed “Unlearned categories” section using `board.unknown` and
  `board.optional`; dimmed tiles; `Learn category` spends one category point
  through `learnCategoryOp`, disabled with a reason when
  `snapshot.pools.category < 1`; no hide/show toggle unless the contract adds
  one.
- Accept: `npm test -- --run`; `npm run build`
- Status: done 2026-12-09. 502 unit tests in 51 files; build 545.57 KB raw /
  162.61 KB gzip JS, 83.09 KB / 11.16 KB gzip CSS. Unknown + optional categories
  combine into collapsed Class/Generic disclosures; locked tiles stay
  selectable; `Learn category` spends through `learn_category` with a real
  category-pool gate and an in-flight guard. Review fixes: rapid double-click
  guard, stable `aria-controls`, category-specific learn labels.

## W8.6 — Wave 8 QA gate

- Size: S
- Depends: W8.2, W8.3, W8.4, W8.5
- Parallel: no
- Write: `docs/builder-tasks.md` close-out, `docs/builder-perf.md` if budgets
  move, affected `frontend/e2e/*.spec.ts`
- Read: contract §Category advanced controls, §Advanced display descriptions;
  `docs/builder-perf.md`
- Output: full unit/e2e/build pass; tile and description request counts within
  budget; screenshots at 1280×720 and Pixel 5 360×640; close-out records test
  counts, bundle size, and the sync result.
- Accept: `npm test -- --run`; `npm run test:e2e`; `npm run build`;
  `scripts/sync-vps.sh` (behavior change)
- Status: done 2026-12-09. 503 unit tests in 51 files; 98 e2e tests
  (49/project); build 545.63 KB raw / 162.62 KB gzip JS, 83.27 KB / 11.14 KB
  gzip CSS. Perf doc records the Wave 8 budget and request counts; hover posts
  are 0. Visual findings were fixed in W8.7. Deployed via `scripts/sync-vps.sh`
  (VPS build 545.72 KB / 162.67 KB gzip JS); backend and frontend containers
  rebuilt and restarted.

## W8.7 — Talents visual polish from QA

- Size: S
- Depends: W8.6
- Parallel: no
- Write: `frontend/src/features/talents/talents-tab.tsx`,
  `frontend/src/features/talents/talent-tile.tsx`,
  `frontend/src/features/talents/talents.css`,
  `frontend/src/features/talents/talents-tab.test.tsx`
- Read: contract §Category advanced controls; QA screenshots
  `/tmp/opencode/w8-talents-desktop.png` and
  `/tmp/opencode/w8-talents-mobile-grid.png`
- Do not read: backend, app shell, `frontend/src/features/search/detail/`
- Output: keep the category overflow trigger on the header's first line at
  desktop and 360px; the heading shrinks and the name ellipsizes instead of
  wrapping the menu onto its own row. Move the touch add control out of the
  icon overlay into a ≥44px tile-footer `+` so the whole icon stays tappable
  for Details; keep `talent-add-<id>` on the touch add control and
  `talent-remove-<id>` on the touch detail minus. Add tests for an
  icon-center tap opening Details, footer `+` adding a point, and the header
  menu staying in the header. Re-capture 1280x720 and 360x640 screenshots.
- Accept: `npm test -- --run`; `npm run test:e2e`; `npm run build`
- Status: done 2026-12-09. 503 unit tests in 51 files; 98 e2e tests; build
  545.63 KB / 162.62 KB gzip JS, 83.27 KB / 11.14 KB gzip CSS. Category menu
  stays in the header at 320/360/1280; the touch `+` moved to the tile footer
  and the icon is fully tappable. Screenshots refreshed at 1280x720 and
  360x640.

Order: W8.1, W8.2, W8.4, W8.3, W8.5, W8.6, W8.7. W8.2/W8.3/W8.4/W8.5/W8.7
share `talents-tab.tsx`, so they land serially on one worktree chain. W8.4's
panel rendering is file-disjoint from the grid, but surfacing mechanics requires
the parent mapping in `talents-tab.tsx`, so it cannot run parallel with W8.2.
Deploy (`scripts/sync-vps.sh`) after W8.7 passes.

Wave 8 close-out (2026-12-09, deployed):

- Talents is a four-column icon grid with desktop add/refund, touch tap-to-detail
  plus a footer `+`, a detail `−`/`+` and 1–5 pips, detail mechanics/requirements
  and computed effective levels, and collapsed unlearned categories with
  category-point spending.
- Final checks: 503 unit tests in 51 files; 98 mocked e2e tests (49 desktop, 49
  mobile); local build 545.63 KB raw / 162.62 KB gzip JS, 83.27 KB / 11.14 KB
  gzip CSS. Request counts: Talents open loads visible icons + one detail
  description, no catalog/preset/snapshot; selection is one description POST; a
  point change is one snapshot + one description; hovering 8 tiles issues 0
  requests.
- Deployed 2026-12-09 with `scripts/sync-vps.sh`: rsync, both images rebuilt,
  containers recreated, frontend on `http://10.9.0.1:6969/`, backend on
  `http://10.9.0.1:6970/`. VPS build 545.72 KB / 162.67 KB gzip JS.
- Known follow-ups, not blockers: serialize the real `is_a_type` flags before
  showing an `Is:` row; the first `snapshot.known.talents` key can be a hidden
  prodigy (`T_ADEPT`), costing one invisible description on open; dead CSS from
  the old row layout can be removed in a later cleanup; long tile names ellipsize
  in the four-column grid.

# Wave 9 — Talents page refinement (proposal)

Status: **done 2026-12-09**; W9.1–W9.6 merged and verified, W9.7 not needed.
Dispatch source: [`builder-wave9-plan.md`](builder-wave9-plan.md).

| Card | Scope | Status |
| --- | --- | --- |
| W9.1 | Freeze Wave 9 contract | done |
| W9.2 | Category pane bug, header copy, badges | done |
| W9.3 | Density pass and desktop height | done |
| W9.4 | Stat rail and stat detail | done |
| W9.5 | Game-style mechanics and current bold | done |
| W9.6 | QA, screenshots, perf, deploy | done |
| W9.7 | Conditional QA polish | not needed |

Wave 9 close-out (2026-12-09):

- Category panes now follow the catalog `generic` flag alone. Optional class
  categories (`spell/undead-drake`, `cunning/poisons`, `cunning/stealth`, …)
  stay in Class; the reported undead-drake regression is covered by a fixture
  e2e flow.
- Talents chrome is reduced: no badges, tile steppers, pips, visible
  `.talents-level__reason` paragraphs, panel/group headings, pool panel, or
  compact pool summary. Screen-reader reasons, `aria-describedby`, and the live
  announcement remain. The category header shows `×1.3` (aria label keeps
  “Mastery”), the menu says `Invest cat point (+0.2)`, and the desktop grid
  fills the viewport with internally scrolling panels.
- Stats & pools is replaced by the six-icon stat rail in STR/DEX/CON/MAG/WIL/CUN
  order, with non-editable value boxes, `set_stat` add/remove (bounds 1–100,
  stat-pool gate), desktop fine-pointer + hover detail, coarse tap-to-detail and
  footer `+`, and the exact `load.lua` stat descriptions. The compact stepper is
  Stats / Class / Generic / Details.
- Mechanics render grouped hyphen requirements with no heading, inline
  effective-level numbers, and current-raw-level bold in requirements,
  effective levels, and scaled range/cooldown/cost. The detail panel is shared
  with Search.
- Final checks: 519 Vitest tests in 52 files; 104 mocked e2e passed with 6
  project-skipped (110 slots: 55 per project, 22.8 s); build 549.76 KB raw /
  163.85 KB gzip JS, 82.09 KB / 11.01 KB gzip CSS, 137 modules. The six stat
  PNGs add 22,602 B outside the bundle. `docs/builder-perf.md` records the Wave
  9 budget and request counts.
- QA screenshots: `/tmp/opencode/w9-talents-desktop.png`,
  `/tmp/opencode/w9-talents-mobile.png`,
  `/tmp/opencode/w9-talents-stat-detail.png`, and
  `/tmp/opencode/w9-mechanics.png`.
- Deployed 2026-12-09 with `scripts/sync-vps.sh`: VPS build 549.86 KB raw /
  163.88 KB gzip JS, 82.09 KB / 11.01 KB gzip CSS; both images built, backend
  and frontend containers healthy. Live checks: `http://10.9.0.1:6969/` returned
  HTTP 200 and `http://10.9.0.1:6970/health` returned `status: ok`. Last two
  sync lines: `Frontend: http://10.9.0.1:6969/` and
  `Backend:  http://10.9.0.1:6970/health`.

Known follow-ups, not blockers:

- The desktop height offset assumes the shell header stays at
  `--header-height`; near the 761px breakpoint a wrapped header could overshoot
  the viewport. W9.6 found no defect at 1280×720 or 1440×900.
- The mobile stat rail is intentionally tall (icon + value + 44px footer `+`
  per stat) and scrolls; all six icons remain reachable.
- `require` is still parsed from display strings; unparseable special prose
  falls back to per-level lines. A future backend field could make it structural.
- The six stat icons are tracked like talent/class icons; `scripts/sync-images.py`
  does not refresh them yet.

# Wave 10 — Character lifecycle, saved vaults, and permanent actions

Status: **done 2026-12-10**. Contract frozen, all cards merged, QA and VPS sync
complete. Dispatch source: [`builder-wave10-plan.md`](builder-wave10-plan.md).

| Card | Scope | Status |
| --- | --- | --- |
| W10.1 | Contract freeze | done |
| W10.2 | Import return, mobile chip, preset→Search | done |
| W10.3 | Character save pill states | done |
| W10.4 | Saved rows: Use, identity click, layout, auto-refresh | done |
| W10.5 | Local saved-vault reset vs te4.org reload | done |
| W10.6 | Native unload guard + next-load recovery | done |
| W10.7 | Charsheet names and Search deep links | done |
| W10.8 | All twelve Brotherhood elixirs | done |
| W10.9 | Permanent-actions entry point | done |
| W10.10 | Title “ToME Live” | done |
| W10.11 | Unlearn semantics and catalog flag | done |
| W10.12 | QA gate and deploy | done |

Wave 10 close-out (2026-12-10):

- Frontend: 571 Vitest tests in 58 files; 106 mocked e2e passed, 8 skipped
  (114 slots; the two new screenshot tests each run in one project only).
- Build: 557.74 KB raw / 165.86 KB gzip JS, 84.24 KB / 11.27 KB gzip CSS,
  139 modules; catalog fixture 849,338 B / static catalog 850,077 B / 105,351 B
  gzip; 187 talents carry `no_unlearn_last`.
- Backend: 210 tests, 5 skipped.
- Screenshots: `/tmp/opencode/w10-character-save-states.png`,
  `w10-chip-mobile.png`, `w10-saved-use.png`, `w10-sheet-links.png`,
  `w10-elixirs.png`.
- Deployed 2026-12-10 with `scripts/sync-vps.sh`: both images built,
  containers recreated and healthy. Last two lines:
  `Frontend: http://10.9.0.1:6969/` and
  `Backend:  http://10.9.0.1:6970/health`.
- Deviations: `Catalog.talents.no_unlearn_last` is optional and omitted when
  false; W10.8 split into backend/frontend halves. The compact-stepper subset
  of Wave 11 landed early at the user's request.

Key decisions already frozen in the plan:

- `no_unlearn_last` is absolute: it is never refundable, not “cannot go below
  1”. Heavy Armour Training and Solipsism both use it.
- “Reset to saved vault” is local. “Reload from te4.org vault” is the network
  action. Keep them separate in copy, code, and tests.
- The browser’s native unload prompt cannot host or reveal a custom
  save/discard dialog. Wave 10 uses the native prompt plus a localStorage
  snapshot and a next-load recovery dialog.
- All twelve elixirs are modelled, including stats, defense/armor, critical
  chance, saving throws, luck, and the stat-pool elixir.

# Wave 11 — Shared Talents/Search detail and deep links

Status: **done 2026-12-10**. Contract frozen, all cards merged, QA and VPS sync
complete. Dispatch source: [`builder-wave11-plan.md`](builder-wave11-plan.md).

| Card | Scope | Status |
| --- | --- | --- |
| W11.1 | Contract freeze | done |
| W11.2 | Stat rail density, base values, formatting, compact stepper | done |
| W11.3 | Learned-tile blue and hover delay | done |
| W11.4 | Mechanics order, labels, context-menu cleanup | done |
| W11.5a | Shared category pane + clipboard helper | done |
| W11.5b | Search uses shared category pane | done |
| W11.5c | Talents category mode and mastery controls | done |
| W11.6 | Page-native deep links and cross-page navigation | done |
| W11.7 | Search icons, Adept placement, icon measurement | done |
| W11.8 | QA gate and deploy | done |

Wave 11 close-out (2026-12-10):

- Frontend: 631 Vitest tests in 60 files; 113 Playwright passed, 15 skipped
  (128 slots across desktop and 360x640); backend 210 tests, 5 skipped.
- Build: 565.82 KB raw / 167.94 KB gzip JS (2,551.56 KB map), 87.64 KB /
  11.58 KB gzip CSS; catalog fixture 849,338 B / static catalog 850,077 B /
  105,351 B gzip; 187 talents carry `no_unlearn_last`.
- Screenshots: `/tmp/opencode/w11-talents-desktop.png`,
  `w11-talents-mobile.png`, `w11-category-detail.png`,
  `w11-search-category-menu.png`, `w11-search-icons.png`,
  `w11-mechanics-order.png`.
- Deployed 2026-12-10 with `scripts/sync-vps.sh`: both images built,
  containers recreated and healthy. Last two lines:
  `Frontend: http://10.9.0.1:6969/` and
  `Backend:  http://10.9.0.1:6970/health`.
- Deviations: W11.3 also updated `unlearned-categories.tsx` to honor the hover
  delay; `TalentGrid`/`CategoryCard` keep inert `hoverDelayMs` props (behavior
  is correct through the callbacks). W11.5a's `lib/clipboard.ts` was
  integration-owned. W11.5b also added Search tests and copies canonical URLs
  without `?q=` (reviewed as acceptable). W11.6 added two dependent test-file
  updates and relied on the integration-owned router href/parse helpers; stat
  selection now pushes `#/talents` so Back preserves the prior deep link.
  Search uses 28px category previews and 40px expanded-row icons from the same
  64px source files; all four previews stay visible at mobile widths. The
  earlier 64px-preview measurement is recorded in `docs/builder-perf.md`.
- Compact stepper landed as four tabs only (no Back/Next, no step numbers).
- Search category deep links continue to expand Browse; the shared category
  pane appears once a talent is selected. This is unchanged from the Search
  route design.

Deferred after Wave 11 (not yet cards):

- Show individually learned talents (not learned through a category) on the
  Talents page.
- Rework exact-mastery/cat-point controls into a more intuitive model.
- Finish full right-pane parity between Search and Talents in character mode.
- Icon prefetch/background fetch/compressed blob; revisit after the 64px
  measurement, with the tometips 32px set as a candidate source.
- Keyboard navigation in Search (result/browse rows, arrows, Enter/Escape).
- Remove the inert `hoverDelayMs` props on `TalentGrid`/`CategoryCard` now that
  the hover callbacks own the delay.
- Consider showing the shared category pane directly for Search category deep
  links instead of only expanding Browse.

# Handoff format

```text
TASK: <id>
FILES: <paths>
ACCEPT: <command> -> <pass/fail>
DEVIATIONS: <contract deviations or "none">
FOLLOW-UP: <owner/task or "none">
```

If a task blocks, write the blocker and the exact missing contract decision in
`docs/builder-tasks.md`; do not negotiate it only in chat.
