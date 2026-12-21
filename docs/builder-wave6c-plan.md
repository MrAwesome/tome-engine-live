# Builder Wave 6C — Review revision mini phase

Status: done 2026-12-04; all cards W6C.1–W6C.9 merged. Final measurements
and the close-out live in [`builder-tasks.md`](builder-tasks.md) §Wave 6C.
Owner: `builder-orchestrator`.
Source: user review notes from 2026-12-04 (walkthrough of the merged Wave 6B
build).

Wave 6B closed on 2026-12-04. These notes are not a new feature wave; they are a
short correction pass over decisions that looked right in review but did not
survive use. The wave reverses one Wave 6B decision (Import as a top-level
landing route), fixes three behaviour regressions (Adept stale render, duplicate
identity words, wrong preset seed), and changes how the shell behaves during a
backend outage.

Use the cards below instead of `docs/builder-tasks.md` anchors until the wave
closes, then record the final status in the task board.

## Review notes to resolve

1. Import should be the default tab on the Character page, not a new top-level
   app tab. Remove the top-level Import tab and keep Search the default route.
2. “CHARACTER: No character” still appears in the header when no character is
   loaded.
3. Toggling Adept from Search re-renders the open talent twice; the first
   re-render still shows the previous description.
4. Imported characters need “Go to vault” in the character chip overflow menu
   (`.character-chip__kebab`) and in the current-character block
   (`.character-screen__current`).
5. A backend outage blanks the interface and discards in-progress import work.
   When the backend returns, the user is back at the start of the flow. The
   backend-down message also appears in too many places.
6. Imported identity lines duplicate words: “Halfling Halfling Brawler Brawler”
   and “Doomelf Doomelf Wyrmic Wyrmic”.
7. “Start from this preset” on the Late preset creates a character with Early
   preset level and stat values.

## What Wave 6B decided, and what changes

| Area | Wave 6B decision | Wave 6C revision |
| --- | --- | --- |
| Landing route | Import (`#/import`) is the landing route and a top-level tab. | Search (`#/search`) is the landing route. Import is the default tab inside Character. No top-level Import tab. |
| Empty header | Header always renders `Character: No character`. | No document renders the active preset, not a fake empty character line. |
| Preset start | Delegates to `materialisePreset({ preset, adept })`; defaults supply level 1 and empty base stats. | Seed level and core stats from the preset tier before materialising. |
| Identity line | Joins race + subrace + class + subclass with all values supplied by each source. | Collapse adjacent duplicate words; imported aliases must not print twice. |
| Backend down | Route guard replaces the screen with an unavailable panel and clears remote state. | Keep the route mounted, preserve last good data and local form state, show one shell banner. |
| Vault links | Only import rows have “Go to vault”. | Also surface “Go to vault” for imported characters in the chip and current-character header. |

## Decisions

- **Search is the landing route.** `/`, an empty hash, and unknown top-level
  entry points resolve to `#/search`. The top-level navigation is Search,
  Character, Sheet, Talents, Prodigies; Import is not a navigation item.
- **Import is the Character page default tab.** `DEFAULT_CHARACTER_TAB` becomes
  `import`. An explicit tab choice may still be remembered, but the first visit,
  a cleared preference, and the legacy `#/import` entry point all land on
  Character → Import. The legacy URL redirects to `#/character` and selects the
  Import tab; it must not 404.
- **No empty character chip.** With no document, the chip trigger shows the
  active preset (`Presets: Late preset`) and its menu still contains presets,
  imported characters, created characters, and the Adept toggle. The string
  “No character” is removed from the header. With a document, the trigger keeps
  the existing `Character: <name> · level <n>` form.
- **Preset start is tier-faithful.** The synthetic preset context in
  `backend/preset_service.py` is the reference: Early 10/10, Mid 25/50, Late
  50/100 (level / each core stat). “Start from this preset” and the Create →
  Preset path use the same seed table. Do not start a Late preset at level 1 or
  with another tier's stats.
- **Preset seed lives in one frontend helper.** Add a small
  `frontend/src/data/presets/seed.ts` table with the three tiers. Both
  `builder-state.startPreset` and `buildCreateRequest` read it. The backend
  constants remain authoritative; the helper carries a comment pointing at
  `preset_service.PRESET_LEVELS` / `PRESET_STATS` and has a unit test pinning
  all three tiers so drift is visible.
- **Identity words are deduplicated at display time.** `formatIdentityLine`
  drops an adjacent word that repeats the previous word case-insensitively
  (`Halfling Halfling` → `Halfling`). Distinct words survive
  (`Human Cornac`, `Halfling Bulwark`). The parser may still alias
  `subrace = race` / `subclass = class`; the formatter is the safety boundary
  for all sources.
- **Imported characters get vault links on character surfaces.** Render “Go to
  vault” in:
  - the kebab menu for an imported row, including the current unsaved imported
    document;
  - the `.character-screen__current` block for the loaded imported document.
  The link opens the source in a new tab with `target="_blank"` and
  `rel="noopener noreferrer"`. Render it only when the URL passes the existing
  `isVaultUrl` canonical `te4.org` check. Do not show it for created or
  preset-only characters.
- **Vault URL availability.** An imported document already stores
  `CharacterDoc.vault.url`. Saved rows currently expose only
  `CharacterSummary`, which has no vault URL; add an optional
  `vaultUrl?: string` to the summary derived from `record.doc.vault?.url`.
  This is a display projection, not a schema migration.
- **Backend loss must not destroy work.** A failed health probe or request may
  mark data stale, disable an engine-only action, and show a local error, but it
  must not unmount the route, clear a loaded document, clear the import field or
  listing, clear saved rows, or reset the selected preset. When the backend
  returns, the user continues from the same state.
- **One outage message, one place.** The shell renders one banner while
  `backendStatus === "down"`:
  “Backend offline — some descriptions and snapshots may be out of date.”
  Remove the full-screen route guard for backend-down/unknown. Screen-local
  copy is limited to the specific missing content (for example a talent
  description that cannot be rendered), not another global outage panel.
  Engine mismatch keeps its separate blocking message.
- **Adept changes must never show stale description values.** The open detail is
  keyed by talent ID plus the active preset/document context. When Adept
  changes the context, the previous detail is not rendered as if it belonged to
  the new context. A loading placeholder may appear; an old value followed by a
  new value is not acceptable. Requests for the same key are deduplicated.
- **No new backend endpoints.** This wave is frontend/state repair plus contract
  copy. `backend/preset_service.py` values are read as reference only.
- **No visual restyle.** `docs/builder-ui-direction.md` still owns the visual
  direction. This wave only changes the specified controls and messages.

## Non-goals

- No full sheet/game-frame restyle.
- No new vault-import features beyond the two character-surface links.
- No static-data regeneration, image-pipeline changes, or new preset bundles.
- No offline/PWA promise. The static app still has to be served; only backend
  availability is lost.
- No change to the engine-mismatch blocking behaviour.
- No IndexedDB schema migration for saved characters.

## Current code map

- Routes and landing screen: `frontend/src/app/router.tsx` (`DEFAULT_ROUTE`,
  `IMPORT_ROUTE`, `NAV_ROUTES`, `Router`, `parseHash`).
- Shell navigation, brand link, outage banner, bottom tabs:
  `frontend/src/app/shell.tsx`.
- Character page tabs and remembered tab:
  `frontend/src/app/screens/character-tabs.ts`;
  `frontend/src/app/screens/character.tsx`.
- Header chip and kebab actions: `frontend/src/components/character-chip.tsx`,
  `frontend/src/styles/shell.css`.
- Identity formatter and view: `frontend/src/features/character/identity/identity.tsx`.
- Vault parser aliases: `frontend/src/features/character/import/vault.ts`
  (`vaultToCharacterDoc`).
- Preset start and state: `frontend/src/app/builder-state.tsx` (`startPreset`,
  `setAdept`, health/snapshot effects);
  `frontend/src/features/character/state/doc.ts` (`materialisePreset`);
  `frontend/src/features/character/create/form.ts` (`buildCreateRequest`).
- Backend preset reference values: `backend/preset_service.py`
  (`PRESET_LEVELS`, `PRESET_STATS`, `_preset_context`).
- Search detail and Adept toggle: `frontend/src/app/screens/search.tsx`;
  `frontend/src/features/search/filters/adept-toggle.tsx`;
  `frontend/src/features/search/detail/talent-detail-panel.tsx`.
- Import form state: `frontend/src/features/character/import/character-import.tsx`.
- Saved summaries: `frontend/src/db/database.ts`, `frontend/src/db/characters.ts`.
- Contract sections to amend: `docs/builder-contract.md` §Interface behavior,
  §Backend-down route policy, §Character identity view, §Preset identity,
  §Adept semantics; `docs/builder-plan.md` §4.4, §6.1, §6.3.

## Task cards

### W6C.1 — Freeze revision rules in the contract

- Size: M
- Depends: —
- Parallel: no, do first
- Write: `docs/builder-contract.md`, `docs/builder-plan.md`,
  `docs/builder-tasks.md`, `docs/builder-wave6c-plan.md`
- Read: the review notes and decisions above; contract §Interface behavior,
  §Backend-down route policy, §Character identity view; plan §4.4/§6.1/§6.3.
- Do not read: implementation files beyond the code map.
- Output:
  - Replace the Wave 6B “Import default route” section with the Search landing +
    Character/Import tab rule, including legacy `#/import` behaviour.
  - Rewrite the backend-down policy around continuity: mounted routes, preserved
    local state, one shell banner, automatic recovery.
  - Define the empty-chip preset label, the two “Go to vault” placements, and
    the optional `CharacterSummary.vaultUrl` projection.
  - Amend the identity line rule to collapse adjacent duplicate words.
  - Amend preset identity/start rules with the 10/25/50 level and 10/50/100
    stats seed, and note the shared frontend seed helper.
  - Amend Adept semantics: no stale description may be shown across a context
    change.
  - Add the Wave 6C pointer and card table to `docs/builder-tasks.md`.
- Accept: doc review; no code changes.
- Context: M
- Status: done 2026-12-04 (contract, plan, and task board amended).

### W6C.2 — Search landing route and Character/Import tab

- Size: M
- Depends: W6C.1
- Parallel: yes, with W6C.3/W6C.5/W6C.6/W6C.7
- Write: `frontend/src/app/router.tsx`, `frontend/src/app/shell.tsx`,
  `frontend/src/app/screens/character-tabs.ts`,
  `frontend/src/app/screens/character-tabs.test.ts`,
  `frontend/src/app/router.test.ts`, `frontend/src/app/shell.test.tsx`,
  `frontend/src/app/import-screen.test.tsx`, matching tests.
- Read: W6C.1 navigation rules; current router guards; shell nav and bottom
  tabs; remembered-tab helper.
- Do not read: backend renderer, preset bundles, E2E.
- Output:
  - `DEFAULT_ROUTE` is `/search`; empty hash and `/` open Search.
  - Remove `IMPORT_ROUTE` from `NAV_ROUTES` and remove the top-level Import
    destination/screen. Character keeps its existing Create/Import/Saved tabs.
  - `DEFAULT_CHARACTER_TAB` is `import`. The legacy `#/import` URL resolves to
    Character and selects the Import tab without leaving a stale top-level
    route.
  - Brand link and bottom-tab active mapping use the new route set; no
    `import → character` special case remains in navigation.
  - Delete or update `ImportScreen` tests so they assert the redirect/tab
    behaviour rather than a top-level screen.
- Accept: `cd frontend && npm test -- --run src/app/router.test.ts
  src/app/shell.test.tsx src/app/screens/character-tabs.test.ts
  src/app/import-screen.test.tsx`; `npm run build`.
- Context: M

### W6C.3 — Remove the empty “No character” chip state

- Size: S
- Depends: W6C.1
- Parallel: yes, with W6C.2/W6C.5/W6C.6/W6C.7
- Write: `frontend/src/components/character-chip.tsx`,
  `frontend/src/components/character-chip.test.tsx`
- Read: W6C.1 empty-chip rule; current chip trigger and preset menu groups.
- Do not read: router, import screen, backend.
- Output:
  - With no document, the trigger shows `Presets:` plus the active preset label
    (`Early preset`, `Mid preset`, `Late preset`) and an accessible name such as
    `Presets: Late preset`.
  - With a document, the trigger keeps `Character: <name> · level <n>`.
  - The menu still lists presets, imported, created, and Adept; selecting a
    preset keeps the existing behaviour.
  - No user-visible “No character” string remains in the chip.
- Accept: `cd frontend && npm test -- --run
  src/components/character-chip.test.tsx`; `npm run build`.
- Context: S

### W6C.4 — “Go to vault” on character surfaces

- Size: M
- Depends: W6C.3
- Parallel: no; continues in the chip file
- Write: `frontend/src/components/character-chip.tsx`,
  `frontend/src/styles/shell.css`, `frontend/src/app/screens/character.tsx`,
  `frontend/src/db/database.ts`, `frontend/src/db/characters.ts`,
  `frontend/src/styles/screens.css`, matching tests.
- Read: W6C.1 vault-link rule; `CharacterDoc.vault`; existing import-row vault
  link and `isVaultUrl`; chip kebab actions; current-character block.
- Do not read: backend parser, E2E.
- Output:
  - Add optional `vaultUrl?: string` to `CharacterSummary`, derived from
    `record.doc.vault?.url`; no database version bump.
  - In the chip kebab for an imported row, add “Go to vault” when a canonical
    vault URL is known. It is a real link, not a reset action; it does not load
    the character.
  - In `.character-screen__current`, add “Go to vault” for the loaded imported
    document.
  - Both links open a new tab with `target="_blank"` and
    `rel="noopener noreferrer"`, have an accessible name that includes the
    character, and are omitted for created/preset documents or invalid URLs.
  - Keep reset actions and existing keyboard/Escape behaviour intact.
- Accept: `cd frontend && npm test -- --run
  src/components/character-chip.test.tsx src/app/screens/character-tabs.test.ts
  src/db/characters.test.ts`; `npm run build`.
- Context: M

### W6C.5 — Deduplicate identity line words

- Size: S
- Depends: W6C.1
- Parallel: yes, with W6C.2/W6C.3/W6C.6/W6C.7
- Write: `frontend/src/features/character/identity/identity.tsx`,
  `frontend/src/features/character/identity/identity.test.tsx`
- Read: W6C.1 identity rule; `formatIdentityLine`; vault aliases in
  `vaultToCharacterDoc`; existing identity tests.
- Do not read: backend parser tests, E2E.
- Output:
  - Collapse adjacent duplicate words case-insensitively while preserving
    distinct race/subrace and class/subclass pairs.
  - Add regression tests for `Halfling Halfling Brawler Brawler`,
    `Doomelf Doomelf Wyrmic Wyrmic`, `Human Cornac Warrior Bulwark`, and empty
    or `None` values.
  - Do not change the `CharacterIdentityView` shape or icon rules.
- Accept: `cd frontend && npm test -- --run
  src/features/character/identity/identity.test.tsx`; `npm run build`.
- Context: S

### W6C.6 — Preset start uses the correct tier seed

- Size: M
- Depends: W6C.1
- Parallel: yes, with W6C.2/W6C.3/W6C.5/W6C.7
- Write: `frontend/src/data/presets/seed.ts` (new),
  `frontend/src/data/presets/index.ts`, `frontend/src/app/builder-state.tsx`,
  `frontend/src/features/character/create/form.ts`,
  `frontend/src/features/character/state/doc.test.ts`,
  `frontend/src/features/character/state/store.test.ts`,
  `frontend/src/features/character/create/form.test.ts`,
  `frontend/src/app/wave6b4.test.tsx`
- Read: W6C.1 preset seed rule; `startPreset`; `materialisePreset`;
  `buildCreateRequest`; backend `PRESET_LEVELS` / `PRESET_STATS`.
- Do not read: preset bundle JSON bodies, backend renderer internals, E2E.
- Output:
  - Add `PRESET_SEEDS` with `early: { level: 10, stat: 10 }`,
    `mid: { level: 25, stat: 50 }`, `late: { level: 50, stat: 100 }`, plus a
    comment citing `backend/preset_service.py`.
  - `startPreset` passes the selected tier's level and all six core stats into
    `materialisePreset`; a Late start must produce a level 50 document with 100
    in each core stat.
  - `buildCreateRequest` passes the same level and stats for preset mode. The
    Create → Preset path must not inherit Early values, and Late must not fall
    back to descriptor-only base stats.
  - Keep identity/campaign behaviour unchanged in this card; this is a seed
    correction, not an identity redesign.
  - Add tests for all three tiers through both the start button path and the
    create-form path.
- Accept: `cd frontend && npm test -- --run src/app
  src/features/character/create src/features/character/state`;
  `npm run build`.
- Context: M

### W6C.7 — Adept context switch renders without stale values

- Size: M
- Depends: W6C.1
- Parallel: yes, with W6C.2/W6C.3/W6C.5/W6C.6
- Write: `frontend/src/app/screens/search.tsx`,
  `frontend/src/features/search/detail/talent-detail-panel.tsx`,
  `frontend/src/app/screens/search.test.tsx` (new if needed),
  `frontend/src/features/search/detail/talent-detail-panel.test.tsx`
- Read: W6C.1 Adept rule; the detail-loading effect and its dependencies;
  `loadPresetDetail`; `AdeptToggle`; render queue keying.
- Do not read: backend renderer, preset generator, E2E.
- Output:
  - Associate the rendered detail with its talent ID and active context
    (`presetContext` and/or document hash). Do not render a detail from the
    previous context after Adept changes.
  - Discard stale async results by key, not only by the existing `cancelled`
    flag. Deduplicate an in-flight request for the same key.
  - Ensure the transition is one visible step: current/loading placeholder →
    new description. No frame may show the old description as the new one.
  - Keep the existing “descriptions unavailable” local message for a backend
    outage; this card does not add another global outage panel.
  - Add a deferred-promise regression test that toggles Adept while a detail
    request is pending and asserts the old description is never paired with the
    new context.
- Accept: `cd frontend && npm test -- --run src/app/screens/search.test.tsx
  src/features/search/detail/talent-detail-panel.test.tsx`;
  `npm run build`.
- Context: M

### W6C.8 — Backend continuity and one outage banner

- Size: L
- Depends: W6C.1, W6C.2, W6C.6
- Parallel: no; owns the shared router/shell/state files
- Write: `frontend/src/app/router.tsx`, `frontend/src/app/shell.tsx`,
  `frontend/src/app/builder-state.tsx`,
  `frontend/src/features/character/import/character-import.tsx`,
  `frontend/src/app/router.test.ts`, `frontend/src/app/shell.test.tsx`,
  `frontend/src/app/wave6a.test.tsx`,
  `frontend/src/features/character/import/character-import.test.tsx`
- Read: W6C.1 continuity rule; current route guard; health probe; preset/catalog
  effects that null data; import list catch paths; shell banner.
- Do not read: backend parser internals, E2E.
- Output:
  - Remove the backend-down/unknown full-screen route replacement. Routes stay
    mounted; engine-dependent effects continue to gate requests on
    `backendStatus === "up"`.
  - Preserve last good catalog, preset index, detail, saved rows, loaded
    document, and import form/list state across failures. Mark stale data
    instead of clearing it. Do not clear an existing listing when a refresh
    fails.
  - Show one shell banner while the backend is down. Remove duplicate global
    outage prose from screens; keep only content-specific local messages.
  - The banner clears on a successful `/health` probe. Recovery on
    focus/online and the next user action continues the current flow without a
    reload.
  - `unknown` at boot is a quiet checking state, not an outage. Do not flash the
    down banner before the first probe resolves.
  - Add tests: a down probe does not unmount Character/Import; an in-progress
    import field/listing survives down→up; the banner appears once; failure does
    not clear a loaded document or preset index.
- Accept: `cd frontend && npm test -- --run src/app/router.test.ts
  src/app/shell.test.tsx src/app/wave6a.test.tsx
  src/features/character/import`; `npm run build`.
- Context: L

### W6C.9 — QA and close-out

- Size: M
- Depends: W6C.2–W6C.8
- Parallel: no, final
- Write: `frontend/e2e/wave6c.spec.ts` (new),
  `frontend/e2e/support.ts` only if helpers are required,
  `docs/builder-perf.md`, `docs/builder-tasks.md`
- Read: W6C handoffs; existing E2E helpers.
- Do not read: backend renderer internals.
- Output:
  - E2E: Search is the landing route; no top-level Import nav item; Character
    opens on Import; legacy `#/import` lands on Character → Import.
  - E2E: no “No character” header text; active preset is shown; imported
    character kebab and current block expose “Go to vault”.
  - E2E: imported identity lines do not duplicate words.
  - E2E: Late “Start from this preset” produces level 50 and 100 core stats.
  - E2E: Adept toggled from Search never shows the previous description as the
    new value.
  - E2E: simulated backend down/up keeps the import field and listing, and the
    outage banner appears once and clears.
  - Unit/build suites pass; record any request or bundle changes.
  - Record final card statuses and deferred items in `docs/builder-tasks.md`.
- Accept: `cd frontend && npm test -- --run`; `npm run test:e2e`;
  `npm run build`; `python3 -m unittest discover -s backend -p 'test_*.py'`.
- Context: M

## Dispatch order

```text
W6C.1
  -> W6C.2
  -> W6C.3 -> W6C.4
  -> W6C.5
  -> W6C.6
  -> W6C.7
W6C.2 + W6C.6 -> W6C.8
W6C.2..W6C.8 -> W6C.9
```

Parallel groups:

1. W6C.1 alone.
2. W6C.2, W6C.3, W6C.5, W6C.6, W6C.7 (disjoint writes).
3. W6C.4 after W6C.3; W6C.8 after W6C.2 and W6C.6.
4. W6C.9 last.

## Shared-file ownership

Integration owner only:

- `frontend/src/app/router.tsx`, `shell.tsx`, `builder-state.tsx`
- `frontend/src/app/screens/character.tsx`, `screens/search.tsx`
- `frontend/src/components/character-chip.tsx`
- `frontend/src/db/database.ts`, `db/characters.ts`
- `frontend/src/lib/types.ts`, `frontend/package.json`, `vite.config.ts`
- global CSS tokens and `docs/builder-contract.md`

W6C.2, W6C.3, W6C.4, W6C.6, W6C.7, and W6C.8 are integration-owner cards for
this reason. Do not let a child edit those files through a feature or test task.

## Risks and stop conditions

- **Route compatibility**: removing the top-level Import route must not break
  direct talent/category URLs or the old `#/import` link. Test both the empty
  hash and a talent deep link after the route change.
- **Stale data vs. false freshness**: preserving data during an outage is only
  acceptable when the UI marks it as possibly stale and disables writes that
  require the engine. Do not silently present an old snapshot as current.
- **Outage banner flapping**: do not mark the backend down for an ordinary
  validation error or a non-network feature failure. Only confirmed health or
  network failures change `backendStatus`; recovery must clear the banner.
- **Preset seed drift**: the frontend table duplicates backend constants. The
  contract is the source of truth; the unit tests pin all tiers and the seed
  helper comments cite the backend symbols. If a tier changes, update both.
- **Vault URL safety**: only render links that pass `isVaultUrl`; never put an
  arbitrary imported string in `href`. Keep `noopener noreferrer`.
- **Adept accounting**: this wave changes rendering/state only; learning or
  unlearning `T_ADEPT` must keep using the existing prodigy rules and point
  cost.
- **Uncertain product choice**: batch questions; record the answer here and in
  the contract.

## Close-out

Wave 6C is done when:

- Search is the landing route and Import is the default tab inside Character,
  with no top-level Import tab.
- No document shows the active preset instead of “No character”.
- Imported characters expose “Go to vault” in the chip kebab and the current
  character block.
- An imported identity line never repeats an adjacent word.
- Starting the Late preset produces a level 50 document with 100 core stats;
  Early and Mid match their own tiers.
- Toggling Adept from Search never displays the old description as the new one.
- A backend outage keeps the current screen and in-progress import state; one
  banner reports the outage and clears on recovery.
- `docs/builder-tasks.md` reflects final status and any deferred follow-ups.
