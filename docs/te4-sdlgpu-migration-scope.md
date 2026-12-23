# Scope: runtime and talent extraction on engine 2.0.0

Target source tree: `~/code/te4-sdlgpu` (ToME / T-Engine `2.0.0`, four
installed addons in the flat `game/addons/<addon>/` layout).

Worktree basis: `te4-sdlgpu-testing` at `bf22607`, which merges current
`main` (`3c38b29`) into `talent-scaling-extraction` (`5d95c21`). The combined
tree includes both the main builder/runtime and `backend/talent_scaling/`, so
the runtime/builder and the talent-scaling extractor are tested together.

The checked-in generated data and fixtures remain ToME `1.7.6`. Do not
replace them or commit generated 2.0.0 artifacts before release: test 2.0.0
locally with explicit temporary outputs (and `scripts/check-local-2.0.py`).
Generated-data tools refuse to overwrite checked-in paths when the selected
engine tree reports a different version.

## Combined baseline

`main` and `talent-scaling-extraction` are merged in commit `bf22607` on
`te4-sdlgpu-testing`; the only manual conflicts were
`.opencode/agents/builder-reviewer.md`, `docs/character-model.md`, and
`ideas.txt`, and both sides' additions were preserved. The combined tree has
all current `main` builder, static-data, image, and deployment files plus all
talent-scaling code, tests, fixtures, and agent definitions. No branch gap
remains.

## Measured on this branch

### Pre-P0 baseline (after merge `bf22607`)

- `1.7.6` full base/DLC talent extraction passed (1,489 candidates, 0 failed,
  51,684/51,684 parity); target `2.0.0` failed at Lua probe startup
  (`READY` got `<closed>`), and addon discovery accepted zero DLCs.
- `EngineSmokeTests` still expected the Phase 1a slot split (12 correlated / 19
  sampled / 2 static) and failed `24 != 12` on both trees; this predates the
  merge and came from later transform-recovery changes.

### P0 working-tree results (2026-12-22, uncommitted)

- `backend/lua/tip/engine.lua`: added headless `core.game` predicates/time/CORE
  version, inert `core.renderer` hooks, leading-slash normalization for
  `loadfile`/`dofile`, `Actor:getLife()` fallback, and an inert callable
  `game.level.map` query stub.
- `backend/talent_scaling/probe.py`, `cli.py`, `xexpr.py`: removed pinned
  `1.7.6` defaults (`TOME_ROOT` fallback is `~/t-engine4`), derived
  `--addons-source` from `<tome-root>/game/addons`, added the 2.0/1.7.4
  official-DLC compatibility carry-over, and accepted native 2.0 official DLCs
  carrying `id_dlc` in the flat addon layout.
- `backend/server.py`: version detection now requires `init.lua` version rather
  than falling back to `1.7.6`.
- `EngineSmokeTests` (`TOME_ENGINE_TESTS=1`) passes 2/2 on both trees; the
  phase-0 regression pins 24/7/2 slots for `1.7.6` and 24/7/14 for `2.0.0`, with
  90/90 parity.
- Backend unit suite after P0: `1.7.6` passed 1,011 tests (8 skipped);
  `2.0.0` ran 1,011 with the known 1 failure + 2 errors (`test_scan_dolls`,
  `test_scan_prodigies`), 8 skipped.
- Target runtime smoke: `/health` returns 200 (`2.0.0`, 2,090 talents, 4
  DLCs), `/talents/T_FLAME` returns 200, and `/builder/catalog` returns 2,090
  talents / 434 categories / 17 races.
- Target base extraction: 1,041 candidates = 647 rendered + 393
  rendered_partial + 1 excluded + 0 failed; 3,648 slots (2,051 correlated, 648
  sampled, 949 static text); 36,298/36,298 parity.
- Target DLC extraction: 4 addons accepted (3 legacy + native 2.0); T_FLAME and
  T_CORRUPT_REACH pass with the map stub. Full target base+DLC
  `extract --all --addons`: 1,671 candidates = 1,051 rendered + 619
  rendered_partial + 1 excluded + 0 failed; 5,606 slots (3,361 correlated, 987
  sampled, 1,258 static text); 58,018/58,018 record parity.
- On the target tree, expected catalog scale remains 2,090 talents, 434
  categories, 68 prodigies, 17 races, 49 optional categories, and 252 internal
  talent ids after scanner/data refresh.

### Stage A code-only follow-up (2026-12-22, committed in `8565c6f`; no generated data refreshed)

- `backend/scan_dolls.py`: added all 13 missing `MODDABLE_TILE_SLOTS` entries
  and dynamic resolver/attachment source discovery for both flat 2.0 and nested
  legacy addon trees. Target scan resolves 17 races / 43 classes with zero
  unresolved starting-item warnings (in-memory only; checked-in JSON still
  1.7.6). Regression tests cover every new slot and the new starting kit.
- `frontend/src/features/character/avatar/avatar.tsx`: removed hand-maintained
  race/class/pack tables; `DEFAULT_AVATAR_DOLLS` is derived from
  `backend/data/birth_dolls.json` and image pack roots come from parsed addon
  source metadata. Drift tests cover all races, subraces, classes, layers, and
  generic new-pack behavior.
- `frontend/src/features/search/filters/availability.ts`: `INTERNAL_TALENT_IDS`
  is now derived from `backend/data/internal_talents.json` instead of a copied
  249-id literal.
- `backend/tools/build_frontend_data.py`: added `description_error_problems`
  and wired it into generation and `--verify`; it rejects `Error while
  processing`, failed render warnings, and any non-`unknown talent` warning.
- Backend suite after Stage A: `1.7.6` **1,019 pass** (9 skipped); `2.0.0`
  **1,019 run**, only 3 expected checked-in-data mismatches remain
  (`test_scan_dolls` ×2, `test_scan_prodigies` ×1), 8 skipped.
- `sync-images.py` and `server.py` flat/nested addon discovery tests added;
  generic addon prefix (`newdlc -> gfx-newdlc`) covered.
- Frontend: **659 tests pass**, typecheck passes, production build passes.

### Post-Stage-B restoration (2026-12-23)

- Reverted all generated 2.0.0 data/fixtures/static-data from Stage B; tracked
  generated artifacts are back on 1.7.6 (`catalog.json`, `backend/data/*`,
  `talent_names.json`, presets/snapshot, frontend fixtures, and static builder
  data).
- Removed leaked unreleased-addon content references from tracked tests/docs;
  added the unreleased 2.0 addon policy to `AGENTS.md` and
  `backend/talent_scaling/AGENTS.md`.
- Added `.githooks/pre-commit` + `scripts/check-unreleased-dlc.py` to block
  staged paths/content containing the restricted addon codenames (encoded so
  the guard itself has no literal reference). Enabled locally with
  `git config core.hooksPath .githooks`.
- Added `backend/data_version.py` guards to scanner/generator/frontend-build/
  preset/image/fixture tools: when the selected engine tree reports a version
  other than the checked-in catalog fixture version, writes under checked-in
  artifact paths are refused. Explicit temp outputs remain available.
- Added `scripts/check-local-2.0.py` for local-only 2.0.0 verification (target
  unit tests, engine snapshot tests, temp scanner/catalog/snapshot/talent-name
  generation, temp static builder-data build + strict description gate +
  `--verify`, temp stats report). With `--full-scaling`, also runs full
  base+DLC talent-scaling extraction into the temporary output.
- Retained generic renderer compatibility fixes in `tome_descriptions.lua`
  (tformat argument recovery and neutral raw-material default) without
  naming unreleased add-on content.
- Verified after restoration: target backend **1,026 pass** (11 skipped);
  legacy 1.7.6 backend **1,026 pass** (9 skipped); engine snapshot test passes
  on 2.0.0; `scripts/check-local-2.0.py` passes end to end on the target tree;
  frontend **659 Vitest pass**. Pre-existing checked-in stale checks
  (`frontend/fixtures/snapshot-late.json` vs backend export and
  `docs/interesting-statistics.md` scan-stats output) remain untouched to avoid
  changing 1.7.6 fixtures/tests in this restoration.

## Remaining blockers

### 1. Lua engine bootstrap and extractor configuration — resolved in working tree

The P0 fixes above remove the target probe startup failure and accept all four
target addons. Keep the compatibility shims covered by the `TOME_ENGINE_TESTS`
suites when touching shared Lua or addon discovery.

### 2. Description extraction

Target base and base+DLC extraction have zero failed talents. a
2.0 DLC info function previously hit a nil `game.level.map` during tooltip
rendering and is fixed by the inert map query stub. The strict
`description_error_problems` gate now guards generated preset descriptions and
`--verify`; keep generation passing it. Material-conditional description
handling has a deterministic default in `tome_descriptions.lua` without
storing unreleased add-on names in repository artifacts.

### 3. Checked-in data refresh (deferred until 2.0 release)

- `scan_dolls.py` code is fixed; the target tree scans cleanly in memory, but
  checked-in `backend/data/*.json`, `backend/talent_names.json`,
  `backend/fixtures/*`, `frontend/fixtures/*`, and
  `frontend/public/builder-data` remain 1.7.6.
- Any 2.0.0 scan/build output must go to an explicit temporary path; the tools
  reject writes under checked-in artifact paths when the selected engine
  version differs from the catalog fixture version.
- Run `python3 scripts/check-local-2.0.py` (optional `--out-dir` to keep files
  or `--full-scaling`) for local 2.0.0 compatibility verification.

### 4. Frontend/data assumptions

- Avatar and internal-talent data derive from the checked-in 1.7.6 backend
  JSON files; a later local 2.0.0 generation can exercise them in a temp tree.
- Frontend fixtures and e2e mocks remain on 1.7.6 until release. The local
  2.0.0 check script builds the target static data into a temp directory only.

### 5. Unreleased addon guard

- `AGENTS.md` and `backend/talent_scaling/AGENTS.md` forbid recording the
  unreleased 2.0 add-on's name or content in repository artifacts.
- `.githooks/pre-commit` runs `scripts/check-unreleased-dlc.py --staged`; enable
  with `git config core.hooksPath .githooks`. The guard blocks staged paths and
  file contents referencing the restricted codenames while allowing deletion
  of leaked files.

## Work packages

### 0. Integrate `main` into the branch (P0) — done

Completed in `bf22607` on `te4-sdlgpu-testing`: `main` (`3c38b29`) merged into
the `talent-scaling-extraction` (`5d95c21`) base. Preserved both sides'
additions in the three conflicting docs/config files; 1,007 backend tests pass
on the 1.7.6 tree (8 skipped).

### A. Shared Lua bootstrap and description rendering (P0) — done

Files: `backend/lua/tip/engine.lua`, `backend/lua/tome_descriptions.lua`,
`backend/lua/builder_state.lua` (only where engine calls require shims).

1. Add minimal `core.renderer` stubs sufficient for module loading; add
   `core.game` platform predicates (`isMobile`, etc.).
2. Normalize relative `loadfile` paths; keep absolute paths working; audit the
   generated DLC symlink step against flat addons.
3. Add conditional `Actor.getLife` compatibility (and verify other life
   getters) so description and snapshot paths work on 2.0.0.
4. Extend the renderer sandbox with read-only `game.level.map` query stubs
   (`hasEffectType`, `lites`, `attrs`, iteration/index access as needed) that
   return false/nil without side effects.
5. Resolve material-conditional description handling with a deterministic
   default/variant policy; make format handling robust to malformed upstream
   args and log a structured warning rather than silently producing a
   placeholder.
6. Add a strict build/render test asserting zero `Error while processing`
   lines for the full talent index.
7. Update `server.py` fallback version defaults and preset/snapshot identity
   handling from `1.7.6` to the target tree/version.

Acceptance: worker starts on the target tree, `/health` reports `2.0.0`, all
talents render with zero per-talent errors, and the existing `1.7.6` test suite
continues to pass under `TOME_ROOT=~/code/t-engine4`.

### B. Backend data tools and generated data refresh (P0/P1) — code done; 2.0 refresh local-only until release

Files: `backend/scan_dolls.py`, `backend/scan_categories.py`,
`backend/scan_prodigies.py`, `backend/scan_stats.py`,
`backend/generate_talent_names.py`, `backend/tools/build_presets.py`,
`backend/tools/build_frontend_data.py` (from `main`),
`backend/tools/spike_*.lua`, `backend/data/*.json`,
`backend/talent_names.json`.

1. Add all 13 `MODDABLE_TILE_SLOTS` mappings and regression tests covering each
   slot and the new starting kit.
2. Replace hardcoded old nested resolver source paths in `scan_dolls.py`
   metadata with discovered paths; keep deterministic output.
3. Refresh generated data in dependency order:
   catalog fixture -> `scan_categories` (`optional_categories.json`,
   `category_masteries.json`, `internal_talents.json`) -> `scan_prodigies` ->
   `scan_dolls` -> `talent_names.json` -> `scan_stats`/`docs/interesting-statistics.md`.
4. Update `spike_catalog.lua`, `spike_snapshot.lua`, and `build_presets.py`
   identity checks for version/current DLC set; regenerate
   `snapshot-late.json`, preset fixtures, and `frontend/fixtures/*`.
5. Add `scan_stats` regeneration to the refresh checklist (it is currently
   stale on both trees).
6. Update backend tests with hardcoded old counts/versions/DLC lists:
   `test_scan_categories.py`, `test_scan_prodigies.py`, `test_scan_dolls.py`,
   `test_builder_catalog.py`, `test_builder_snapshot.py`,
   `test_preset_service.py`, `test_build_frontend_data.py`,
   `test_worker_pool.py`, `test_server_images.py`, and `1.7.6` comments/counts
   in docs.

Expected generated numbers after refresh: 2,090 talents, 434 categories,
68 prodigies, 17 races, 49 optional categories, 252 internal ids, four
permanent items/actions unchanged. Keep deterministic checks green.

### C. Images and addon packs (P1)

Files: `scripts/sync-images.py`, `backend/server.py` (only if pack discovery/
fallback needs adjustment), committed static image assets, ignored
`DOLL_IMAGES_DIR` artifacts.

1. Refresh static icons and player layers against the target tree; add the
   new addon prefix mapping and keep override-order duplicate warnings sane.
2. Add tests for flat addon discovery and the new pack prefix.
3. Regenerate `backend/.runtime/images` for local/live use; keep `--check`
   strict.

### D. Frontend builder behavior (P1) — items 1-2 done; fixture/data follow-through open

Files: `frontend/src/features/character/avatar/avatar.tsx` and tests,
`frontend/src/features/search/filters/availability.ts` and tests,
`frontend/src/features/talents/*`, `frontend/src/features/prodigies/*`,
`frontend/src/features/character/*`, `frontend/src/app/*`,
`frontend/e2e/*`, `frontend/src/data/*`, plus fixtures/tests.

1. Make avatar data-driven from generated `birth_dolls.json` (or a generated
   TS projection) instead of hand-maintained race/class/pack tables; derive
   pack roots from addon metadata and add a drift test checking every race,
   subrace, class, pack, layer order, and class icon.
2. Derive `INTERNAL_TALENT_IDS` from `internal_talents.json` at build time (or
   refresh the constant to 252) so catalog drift cannot hide internal talents;
   add a parity test against the JSON.
3. Verify new races/subclasses and class-evolution prodigies render in
   Create/Sheet/Talents/Prodigies/Search; audit class-evolution eligibility and
   availability tests with the new catalog.
4. Refresh fixture/e2e engine identity, counts, and selectors; update
   `frontend/src/lib/types.ts` comments only if no schema change is needed.
5. Update performance/storage docs with measured post-refresh bundle sizes
   (`docs/builder-perf.md`).

### E. Talent-scaling extraction (P0/P1) — P0 bootstrap/config done; baseline refresh open

Files: `backend/talent_scaling/AGENTS.md`, `backend/talent_scaling/docs/*`,
`backend/talent_scaling/probe.py`, `backend/talent_scaling/cli.py`,
`backend/talent_scaling/xexpr.py`, `backend/talent_scaling/record.py`,
`backend/talent_scaling/conditions.py`, `backend/talent_scaling/wiki.py`,
`backend/talent_scaling/lua/{probe,trace,format_record}.lua`,
`backend/test_talent_scaling*.py`,
`backend/tools/extract_talent_scaling.py`.

1. Apply the shared bootstrap compatibility changes (`core.renderer`,
   `core.game` predicates, relative `loadfile`, `getLife`, map shims, strict
   error reporting). The base-only `T_FLAME` smoke already validates the core
   probe path once these are applied.
2. Remove pinned `1.7.6` defaults/fallbacks in `probe.py`, `cli.py`,
   `xexpr.py`, and docs; derive root/version from `TOME_ROOT`/engine.
3. Update the official addon allowlist, version-gate policy, content hashes,
   and overlay/manifest tests for the target tree's four addons and flat
   layout. Addon extraction currently fails closed with zero accepted addons.
4. Run full-index base and DLC extraction against the target tree; triage
   description/render failures (same list as section 2 plus any new-content
   failures), missing primitive/getter observations, and unsupported slots.
5. Re-audit `record.py`/`conditions.py`/`xexpr.py`/`wiki.py` source paths,
   line references, formula allowlists, and cohort/page rules checked against
   `1.7.6`; update fixtures/adjudication and unit tests.
6. Re-establish baseline counts, slot buckets, page parity, and deterministic
   outputs for 2.0.0. Keep generated extraction artifacts outside git; update
   docs summaries, not private artifact dumps.

### F. Deployment and docs after code/data stages (P2)

1. Update `backend/Dockerfile.selfhosted` default version, deployment/hosting
   docs, `README.md`, `AGENTS.md`, and engine references to `2.0.0`.
2. Rebuild the self-contained base image on a Docker/buildx host because the
   ToME/DLC tree, doll images, and base image change; only then use
   `scripts/deploy-live.sh` for overlay deploys.
3. Verify the live test health, catalog, snapshot, presets, talent GET/POST,
   static icons, and vault sample response.

## Sequencing and acceptance

1. **Stage 0 (done):** `main` merged into `talent-scaling-extraction` in
   `bf22607`; 1,007 backend tests pass on the 1.7.6 tree (8 skipped).
2. **Stage A (code only):** bootstrap/description fixes, scanner fixes,
   data-driven frontend changes, talent-scaling probe/config changes; run
   unit/Lua tests with synthetic/temporary roots.
3. **Stage B (local-only until 2.0 release):** do not commit regenerated
   backend/frontend data for 2.0.0; run `scripts/check-local-2.0.py` against
   the target tree with temporary outputs. The 1.7.6 checked-in data/fixtures
   stay in place.
4. **Stage C (deferred until release):** refresh icons/player layers, rebuild
   base image, deploy live, verify health/API/UI. The unreleased 2.0 addon
   content must stay out of the repo.

Core acceptance commands (local target checks write only to temp paths):

```sh
# Local 2.0.0 compatibility (no checked-in artifact changes)
python3 scripts/check-local-2.0.py
python3 scripts/check-local-2.0.py --skip-tests --full-scaling

# Checked-in 1.7.6 tree checks
TOME_ROOT=~/code/t-engine4 python3 -m unittest discover -s backend -p 'test_*.py'
TOME_ROOT=~/code/t-engine4 python3 backend/scan_categories.py --check
TOME_ROOT=~/code/t-engine4 python3 backend/scan_prodigies.py --check
TOME_ROOT=~/code/t-engine4 python3 backend/scan_dolls.py --check
python3 backend/tools/build_frontend_data.py --verify
python3 backend/tools/validate_fixtures.py --check
cd frontend && npm test -- --run && npm run build && npm run test:e2e

# Talent scaling (temporary --out path only)
TOME_ROOT=~/code/te4-sdlgpu python3 backend/tools/extract_talent_scaling.py extract \
  --all --tome-root ~/code/te4-sdlgpu --addons --out /tmp/scaling-2.0.0
TOME_ROOT=~/code/te4-sdlgpu TOME_ENGINE_TESTS=1 \
  python3 -m unittest backend.test_talent_scaling backend.test_talent_scaling_diff
```

Final live check after Stage C: `/health` reports `2.0.0`, all four DLCs, and
the refreshed talent count; `/builder/catalog`, `/builder/snapshot`,
`/builder/presets/late/index.json`, and `/talents/T_FLAME` return 200 with
expected engine identity.
