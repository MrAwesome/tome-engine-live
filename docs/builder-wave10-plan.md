# Builder Wave 10 — Character lifecycle, saved vaults, and permanent actions

Status: **done 2026-12-10**; all cards accepted and deployed. Wave 11 is next.
Owner: `builder-orchestrator`.
Source: review of the current Import, Character, Charsheet, saved-list, and
permanent-action surfaces (2026-12-10), plus the user answers recorded below.

This document is the dispatch source for Wave 10. Use these cards instead of
`docs/builder-tasks.md` anchors until the wave closes, then record the final
status in the task board. Wave 11 covers the Talents/Search shared detail work;
it is deliberately separate because it touches a different file set.

## Goal

Make the character lifecycle predictable:

- Import lands on Import, not Create.
- The chip works on mobile and preset selection returns to Search.
- Saving has one obvious control with three honest states.
- Unsaved work survives the browser warning and can be recovered on the next
  load.
- “Use”, local saved-vault reset, and te4.org reload are distinct actions.
- Charsheet talent/category names open the corresponding Search page.
- All twelve Brotherhood elixirs are modelled.
- Permanent actions live beside the character they change.
- Unlearn copy matches the engine.
- The app is called “ToME Live”.

## Source requirements

The user asked for all of the following:

1. After a vault import, select the Import subtab instead of Create.
2. On mobile, show the preset/character name in the chip (the avatar already
   shows when present).
3. Remove the Character page `screen__header`; move Save next to
   `.character-screen__vault-link`.
   - New unsaved character: visually distinctive save affordance (glow/shimmer
     is acceptable).
   - Saved character with edits: “Save changes”.
   - Saved and clean: visibly “Saved”, with no reason to click.
4. Decide whether unsaved work should trigger browser-level unsaved-change
   handling.
5. Selecting a preset from the chip while on Character/Charsheet/Talents/
   Prodigies must jump to Search.
6. Replace “Open `<name>`” with “Use”; clicking the identity name/background
   should also Use.
7. Long names must not push saved-row actions below the identity.
8. Add “Reload from te4.org vault”.
9. Rename “Reset to vault for …” to “Reset to saved vault for …”.
10. Decide whether “Refresh saved characters” still earns its place.
11. Charsheet “Known talents”/“Known categories” show names that deep-link to
    Search.
12. Add every alchemist elixir.
13. Find a better home for the permanent-actions menu.
14. Fix the unlearn wording for Heavy Armour Training/Solipsism.
15. Rename the product title to “ToME Live”.

## Decisions

These resolve the questions asked during the review.

- **Two waves.** Wave 10 is character lifecycle, save/recovery, sheet links,
  elixirs, permanent actions, unlearn semantics, and title. Wave 11 is
  Talents/Search layout, shared category detail, deep links, mechanics order,
  and icon/performance work.
- **Import returns to Import.** `importCharacter()` selects `"import"` after a
  successful import. It still scrolls to the top and still reports the toast.
- **Mobile chip always shows the name.** Remove the `max-width: 420px`
  `display: none` rule in `frontend/src/styles/components.css`; make the trigger
  and value shrinkable (`min-width: 0`) and keep ellipsis. The label “Preset:”/
  “Character:” may stay hidden on narrow screens, but the value may not.
- **Preset selection returns to Search after confirmation.** `setPreset()` in
  `builder-state.tsx` returns a `Promise<boolean>`: `true` when the preset was
  applied (including the no-document path), `false` when the replace dialog was
  cancelled. The chip navigates to `#/search` only after `true`, and only when
  the active route is not Search. Existing callers may ignore the promise.
- **Save is a pill beside the vault link.** The three states are:
  - `data-save-state="unsaved"` — the document is not in the saved table
    (new, imported, or a started preset). Label “Save character”; accent glow
    or subtle shimmer.
  - `data-save-state="dirty"` — a saved record exists and `character.dirty` is
    true. Label “Save changes”; normal accent treatment.
  - `data-save-state="saved"` — a saved record exists and `character.dirty` is
    false. Label “Saved”; muted/disabled styling and `aria-disabled="true"`.
  A separate saved-id lookup decides whether a record exists. Do not add a
  boolean to `CharacterStoreState`; the database is the authority.
- **Browser-level unsaved protection is native + recovery.** A dirty document
  installs a `beforeunload` handler. The browser owns that prompt; it is not
  possible to render our save/discard dialog underneath it or learn the user's
  choice. To approximate the intent, write a synchronous localStorage snapshot
  on `beforeunload`/`pagehide`; on the next boot, if that snapshot exists, show
  our own “Recover unsaved changes / Discard” dialog. Recover loads the snapshot
  as a dirty document; Discard deletes it. Clear it when the document is saved
  or explicitly discarded. Do not add an in-app route guard in this wave.
- **“Reset to saved vault” is local; “Reload from te4.org vault” is network.**
  - `Reset to saved vault for <name>` resets the saved document to its stored
    vault import by clearing `ops`, `overrides`, and manual pools (the existing
    `resetDoc()` shape) under the same UUID. No network request.
  - `Reload from te4.org vault` fetches the stored vault URL through
    `GET /vault?url=…`, rebuilds the document with `vaultToCharacterDoc` under
    the same UUID, and overwrites the current/saved document after confirmation.
    This is the only action that contacts te4.org.
  - The chip’s local reset is renamed to “Reset to saved vault” for consistency.
    “Reset to saved” (load the stored record) remains a separate chip action.
- **“Use” is the saved-row default.** Identity name and background become part
  of one Use button; keep rename/delete/duplicate as separate explicit controls.
  The explicit action button text is exactly “Use”.
- **Saved-row actions stay on the right.** Use a two-column grid
  (`minmax(0,1fr) auto`) on wide rows; long names wrap inside the identity
  column. Stack only at the narrow breakpoint.
- **Refresh button is removed.** Saved lists refresh on mount, after every
  action, and on window `focus`/`visibilitychange`. The chip refreshes its saved
  rows on the same signals. Cross-tab IndexedDB writes become visible without a
  button.
- **Charsheet names come from the catalog.** Pass `catalog` into the sheet;
  map `snapshot.known.talents`/`known.categories` through catalog names, fall
  back to the ID when absent, and render the name as `talentHref()`/
  `categoryHref()` anchor. Keep the ID available in the link title/accessible
  text.
- **All twelve elixirs are modelled.** The four existing elixirs stay; add
  Fox, Avoidance, Precision, Mysticism, Savior, Mastery, Explosive Force, and
  Serendipity. Use the engine `define_as` semantics and the current catalog
  action shape. Apply the exact engine effects, including stat `inc_stats`
  where the engine changes `inc_stats`. Endgamify applies all twelve.
- **Permanent actions move to Character.** Remove the Prodigies page header
  button; add “Permanent actions” to the Character page action row beside Save
  and the vault link. The dialog itself is unchanged.
- **Unlearn copy is absolute.** `no_unlearn_last` means “never refundable”, not
  “cannot go below 1”. Show exactly `Normally can't be unlearned.` only when the
  talent is known (`raw > 0`). Do not condition on class/race source kinds.
  Make `canRemove` false for any known flagged talent and add the flag to the
  generated catalog so production data carries it.
- **Title is “ToME Live”.** Update the shell brand and document `<title>`.
- **No new icon set in Wave 10.** Browse/search icon experiments belong to
  Wave 11.

## Cards

### W10.1 — Contract revision (integration owner)

- Size: S
- Depends: —
- Parallel: no
- Write: `docs/builder-contract.md`
- Read: current §Interface copy, §Character identity view, §Interface behavior,
  §CharacterDoc/§CharacterOp, §Snapshot/§Catalog; this document
- Do not read: frontend implementation, backend worker
- Output: freeze the decisions above:
  - Import-return, chip name visibility, preset returns to Search.
  - Save pill states and the exact labels.
  - Native unload warning + localStorage recovery; no custom under-prompt.
  - Local saved-vault reset vs network reload, “Use”, auto-refresh.
  - Charsheet name links.
  - `no_unlearn_last` semantics and the `Normally can't be unlearned.` copy.
  - All twelve elixirs, including their catalog ids and effects.
  - Permanent-actions placement and the “ToME Live” title.
  Add a Wave 10 change-log entry. Freeze before dispatching W10.2–W10.11.
- Accept: document review; no code command
- Status: done 2026-12-10

### W10.2 — Chip, import return, preset navigation (integration owner for `builder-state`)

- Size: M
- Depends: W10.1
- Parallel: no
- Write: `frontend/src/app/screens/character.tsx`,
  `frontend/src/components/character-chip.tsx`,
  `frontend/src/app/builder-state.tsx`,
  `frontend/src/styles/components.css`,
  `frontend/src/styles/shell.css`,
  `frontend/src/components/character-chip.test.tsx`,
  `frontend/src/app/import-screen.test.tsx` (or the existing import test)
- Read: contract §Interface behavior; `rg -n 'selectTab|setPreset|character-chip__value|character-chip__label|searchHref' frontend/src`
- Do not read: talents/search detail, backend
- Output:
  - `importCharacter()` selects `"import"` after the document loads, not
    `"create"`.
  - Remove the mobile `display: none` for `.character-chip__value`; make the
    trigger/value shrink and ellipsize at 360px. Keep the preset marker/avatar.
  - Change `setPreset()` to return `Promise<boolean>`; resolve `true` for the
    no-document path and `true` after a confirmed replace, `false` on cancel.
  - In the chip, when a preset row is selected and the current route is not
    Search, navigate to `#/search` after `setPreset()` resolves `true`. Close the
    menu either way.
  - Refresh the chip’s saved rows on window `focus`/`visibilitychange`.
  - Add tests for the Import tab, mobile value visibility, preset navigation on
    a non-Search route, cancelled replace (no navigation), and the focus
    refresh.
- Accept: `cd frontend && npm test -- --run`; `npm run build`
- Status: done 2026-12-10

### W10.3 — Character header save pill

- Size: M
- Depends: W10.1
- Parallel: no (same `character.tsx` as W10.2)
- Write: `frontend/src/app/screens/character.tsx`,
  `frontend/src/styles/screens.css`,
  `frontend/src/app/screens/character-save.test.tsx` (new)
- Read: contract §Interface behavior save states;
  `rg -n 'screen__header|saveCurrent|character-screen__vault-link|markSaved|saveCharacter' frontend/src`
- Do not read: saved list, backend
- Output:
  - Delete the Character page `screen__header` and its save button.
  - Load the saved-id set on mount (and after save/import/reset). Derive
    `unsaved | dirty | saved` from “record exists” plus `character.dirty`.
  - Render the save pill immediately to the right of the vault link inside
    `.character-screen__current`; when there is no vault link, it remains in the
    same action slot.
  - Text: “Save character”, “Save changes”, “Saved”. Unsaved gets the
    distinctive glow/shimmer; dirty gets normal accent; saved is muted and
    disabled.
  - Keep `saveError` and the saving state. Do not create an empty header after
    removing it.
  - Tests for all three states, disabled Saved, successful save transition, and
    mobile wrapping with a long character name.
- Accept: `cd frontend && npm test -- --run`; `npm run build`
- Status: done 2026-12-10

### W10.4 — Saved rows: Use, identity click, layout, auto-refresh, copy

- Size: M
- Depends: W10.1
- Parallel: no (same saved files)
- Write: `frontend/src/features/character/saved/saved-characters.tsx`,
  `frontend/src/features/character/saved/saved-characters.css`,
  `frontend/src/features/character/saved/saved-characters.test.tsx`,
  `frontend/src/app/screens/character.tsx`
- Read: contract §Interface behavior saved rows;
  `rg -n 'Open |Reset to vault|Refresh saved|saved-characters__entry|saved-characters__main' frontend/src/features/character/saved frontend/src/app/screens`
- Do not read: talents/search, backend
- Output:
  - Replace “Open `<name>`” with “Use”; clicking the identity name/background
    also calls the same handler. Keep one accessible node per action; do not
    nest the rename trigger inside the Use target.
  - Reset label is exactly `Reset to saved vault for <name>`; confirmation copy
    says “This discards local edits and restores the saved vault import.”
  - Remove the “Refresh saved characters” button. Refresh on mount, after each
    action, and on `focus`/`visibilitychange`. Add the same focus refresh to the
    chip’s saved rows.
  - Use a two-column entry layout so actions stay to the right with long names;
    stack only below the mobile breakpoint. Keep the identity text and meta
    readable.
  - Update tests for Use, identity click, copy, auto-refresh, and the long-name
    layout class/structure.
- Accept: `cd frontend && npm test -- --run`; `npm run build`
- Status: done 2026-12-10

### W10.5 — Local saved-vault reset and te4.org reload

- Size: M
- Depends: W10.1, W10.4
- Parallel: no
- Write: `frontend/src/features/character/saved/saved-actions.ts`,
  `frontend/src/features/character/saved/saved-actions.test.ts`,
  `frontend/src/features/character/saved/saved-characters.tsx`,
  `frontend/src/app/screens/character.tsx`,
  `frontend/src/components/character-chip.tsx`
- Read: contract §Interface behavior reset/reload; `resetSavedToVault()`,
  `resetDoc()`, `vaultToCharacterDoc()`, `getVault()`;
  `rg -n 'resetSavedToVault|Reset to vault|resetToVault' frontend/src`
- Do not read: talents/search, backend worker except `GET /vault`
- Output:
  - Split the saved action into:
    - `resetSavedToVault()` — local only; load the stored record, clear ops/
      overrides/manual pools under the same UUID, save, load into the store.
    - `reloadSavedFromVault()` — network only; use `getVault(record.doc.vault.url)`
      and `vaultToCharacterDoc(..., { id: record.doc.id, ... })`, save, load.
  - Saved rows: “Reset to saved vault for …” (local) and “Reload from te4.org
    vault for …” (network), each with its own confirmation copy.
  - Current imported character: add “Reload from te4.org vault” beside the save
    pill when a valid vault URL exists. Confirm before overwriting. If the
    document is already saved, overwrite that record; if it is only a current
    unsaved import, replace the current document and leave it dirty/new.
  - Rename chip “Reset to vault” to “Reset to saved vault”; keep “Reset to
    saved” distinct.
  - Tests: local reset makes no network call; network reload fetches and
    preserves the UUID; confirm cancel is a no-op; invalid/missing vault URL
    gives a clear error.
- Accept: `cd frontend && npm test -- --run`; `npm run build`
- Status: done 2026-12-10

### W10.6 — Native unload guard and next-load recovery

- Size: M
- Depends: W10.1
- Parallel: yes, after W10.1; file-disjoint from W10.2–W10.5
- Write: new `frontend/src/features/character/persistence/unsaved.ts`
  (snapshot helpers), a recovery dialog under
  `frontend/src/app/screens/` or `frontend/src/components/`,
  `frontend/src/app/builder-state.tsx`, `frontend/src/app/shell.tsx`,
  tests for the helpers/dialog
- Read: contract §Interface behavior unsaved work; `startAutosave`,
  `recoverDraft`, `CharacterStore`, `normalizeCharacterDoc`
- Do not read: talents/search, backend
- Output:
  - When `character.dirty`, install `beforeunload` (`preventDefault()` and
    `returnValue = ""`) and remove it when clean/unmounted.
  - On `beforeunload` and `pagehide`, write a synchronous localStorage snapshot
    keyed by document id (schema, doc, hash, timestamp). Catch quota/security
    errors and continue; a failed backup must never block unload.
  - On boot, if a snapshot parses and validates, show a custom dialog:
    “Unsaved changes for <name>” with Recover and Discard. Recover loads the
    snapshot through `normalizeCharacterDoc()` as dirty; Discard deletes it.
    Clear the snapshot after a successful save or explicit discard.
  - Do not claim the custom dialog can appear under the native prompt. The
    native prompt and the next-load recovery are separate.
  - Tests: handler install/removal, snapshot round trip, corrupt snapshot
    ignored, recover is dirty, discard clears, save clears.
- Accept: `cd frontend && npm test -- --run`; `npm run build`
- Status: done 2026-12-10

### W10.7 — Charsheet names and Search deep links

- Size: M
- Depends: W10.1
- Parallel: yes, after W10.1; sheet-only files
- Write: `frontend/src/app/screens/sheet.tsx`,
  `frontend/src/features/sheet/sheet-tab.tsx`,
  `frontend/src/features/sheet/talents-panel.tsx`,
  `frontend/src/features/sheet/sheet-tab.test.tsx`
- Read: contract §Snapshot/§Catalog; `knownTalentRows()`,
  `knownCategoryRows()`, `talentHref()`, `categoryHref()`;
  `rg -n 'Known talents|Known categories|Talent ID|Category ID' frontend/src/features/sheet`
- Do not read: talents/search detail, backend
- Output:
  - Thread `catalog` from `SheetScreen` into `SheetTab`/`TalentsPanel`.
  - Known talents table: show talent name (fallback id), with the name as a
    link to `talentHref(id)`; keep raw/effective columns.
  - Known categories table: show category name (fallback id), with the name as
    a link to `categoryHref(id)`; keep mastery.
  - Preserve accessible IDs in the link title or visually-hidden text.
  - Tests for name mapping, fallback, and `href`.
- Accept: `cd frontend && npm test -- --run`; `npm run build`
- Status: done 2026-12-10

### W10.8 — All twelve Brotherhood elixirs

- Size: L
- Depends: W10.1
- Parallel: yes, after W10.1; backend/data and actions files are disjoint from
  W10.2–W10.7
- Write: `backend/data/permanent_items.json`,
  `backend/builder_catalog.py`, `backend/builder_snapshot.py`,
  `backend/lua/builder_state.lua`, `backend/test_builder_catalog.py`,
  `backend/test_builder_snapshot.py`,
  `backend/fixtures/catalog.json`,
  `frontend/public/builder-data/catalog.json` (regenerate, do not hand-edit),
  `frontend/src/lib/types.ts`,
  `frontend/src/features/character/state/ops.ts`,
  `frontend/src/features/character/saved/saved-actions.ts`,
  `frontend/src/features/actions/eligibility.ts`,
  `tests for the above`
- Read: `game/modules/tome/data/general/objects/brotherhood-artifacts.lua`
  lines 25–270; current `PERMANENT_ACTION_IDS`, `apply_permanent_action`,
  `PERMANENT_ACTION_GROUPS`, `ENDGAME_ACTIONS`
- Do not read: Talents/Search detail
- Output:
  - Add eight actions with catalog ids/effects:
    | id | name | effect |
    | --- | --- | --- |
    | `elixir_fox` | Elixir of the Fox | `inc_stats` dex +3, cun +3 |
    | `elixir_avoidance` | Elixir of Avoidance | `combat_def` +6 |
    | `elixir_precision` | Elixir of Precision | `combat_physcrit` +4 |
    | `elixir_mysticism` | Elixir of Mysticism | `inc_stats` mag +3, wil +3 |
    | `elixir_savior` | Elixir of the Savior | physical/spell/mental resist +4 |
    | `elixir_mastery` | Elixir of Mastery | stat pool +4 |
    | `elixir_explosive_force` | Elixir of Explosive Force | `combat_spellcrit` +4 |
    | `elixir_serendipity` | Elixir of Serendipity | `inc_stats` lck +5 |
  - Keep the existing four. Use the exact engine effects; the Avoidance source
    only raises `combat_def` even though its description mentions ranged
    defense.
  - Extend `PERMANENT_ACTION_IDS`, `PERMANENT_ACTIONS`, `CharacterOp`,
    `CharacterDoc.toggles` (all flags default false), `DEFAULT_TOGGLES`,
    `projectPermanentAction`, `ENDGAME_ACTIONS`, and
    `PERMANENT_ACTION_GROUPS` (one Elixirs group, engine/catalog order).
  - Regenerate the catalog fixture/static data; do not hand-edit generated
    files.
  - Tests: all ids present, each action applies its effect once, duplicate
    action is a no-op, endgamify includes all twelve, fixture/static catalog
    counts match, dialog lists all twelve.
- Accept: `python3 -m unittest discover -s backend -p 'test_*.py'`;
  `cd frontend && npm test -- --run`; `npm run build`
- Status: done 2026-12-10

### W10.9 — Permanent-actions entry point

- Size: S
- Depends: W10.1, W10.3 (same Character action row)
- Parallel: no
- Write: `frontend/src/app/screens/prodigies.tsx`,
  `frontend/src/app/screens/character.tsx`,
  `frontend/src/styles/screens.css`, affected tests
- Read: contract §Interface behavior permanent actions;
  `PermanentActionsDialog` props; current Prodigies header
- Do not read: backend elixir implementation (W10.8 owns it)
- Output:
  - Remove the “Permanent actions” button/header from Prodigies; the page keeps
    the prodigy panel.
  - Add “Permanent actions” to the Character action row beside Save/vault, using
    the same dialog and callbacks that Prodigies used.
  - Keep the dialog one-way and confirmation behavior unchanged.
  - Tests: Character opens the dialog; Prodigies no longer has the header
    button.
- Accept: `cd frontend && npm test -- --run`; `npm run build`
- Status: done 2026-12-10

### W10.10 — Title “ToME Live”

- Size: S
- Depends: W10.1
- Parallel: yes; no shared logic
- Write: `frontend/index.html`, `frontend/src/app/shell.tsx`,
  `frontend/src/app/shell.test.tsx`
- Read: current brand/title
- Do not read: rest of the app
- Output: shell brand and document title are exactly “ToME Live”; update tests
  and any accessible label that named “ToME Builder”.
- Accept: `cd frontend && npm test -- --run`; `npm run build`
- Status: done 2026-12-10

### W10.11 — Unlearn semantics and catalog flag

- Size: M
- Depends: W10.1
- Parallel: yes; backend catalog and detail/model files
- Write: `backend/builder_catalog.py` (preserve/validate the flag),
  `backend/lua/tome_descriptions.lua` if serialization needs adjustment,
  `backend/fixtures/catalog.json` (regenerate),
  `frontend/public/builder-data/catalog.json` (regenerate),
  `frontend/src/lib/types.ts`, `frontend/src/features/talents/model.ts`,
  `frontend/src/features/search/detail/talent-mechanics.tsx`,
  `frontend/src/features/search/detail/mechanics.ts`,
  relevant tests, `docs/character-model.md` if the cited line needs tightening
- Read: `docs/character-model.md` “no_unlearn_last” bullet; engine
  `Actor.lua:5131`, `LevelupDialog.lua:983`; current `talentProtection`,
  `protectionMessage`, `TalentMechanics`
- Do not read: Talents layout, Search UI
- Output:
  - Ensure the generated catalog includes talent-level `no_unlearn_last` (the
    renderer serializer already emits it; production static data currently does
    not carry it).
  - `talentProtection()` treats any known flagged talent as permanently
    protected, independent of `sourceKinds`; `canRemove` is false for
    `raw > 0`. Remove the class/race “protected vs warning” split.
  - `TalentMechanics` renders `Normally can't be unlearned.` (exact copy) only
    when the flag is set and the talent is known; remove “below level 1”.
  - Add a `CatalogTalent.no_unlearn_last` type and update the api comment.
  - Tests: Heavy Armour Training and Solipsism both show the absolute copy and
    cannot be reduced; unflagged talents are unchanged.
  - If the engine fact needs a wording note, keep it in
    `docs/character-model.md`, not only a code comment.
- Accept: `python3 -m unittest discover -s backend -p 'test_*.py'`;
  `cd frontend && npm test -- --run`; `npm run build`
- Status: done 2026-12-10

### W10.12 — Wave 10 QA gate

- Size: S
- Depends: W10.2–W10.11
- Parallel: no
- Write: `docs/builder-tasks.md` close-out, `docs/builder-perf.md` if request
  counts change, affected `frontend/e2e/*.spec.ts`
- Read: this document, contract, QA checklist
- Output:
  - Full unit/e2e/build and backend test pass.
  - Screenshots at 1280×720 and 360×640:
    `/tmp/opencode/w10-character-save-states.png`,
    `/tmp/opencode/w10-chip-mobile.png`,
    `/tmp/opencode/w10-saved-use.png`,
    `/tmp/opencode/w10-sheet-links.png`,
    `/tmp/opencode/w10-elixirs.png`.
  - Verify: import lands on Import; mobile chip name; preset returns to Search;
    all three save states; native unload guard + recovery dialog; local reset
    makes no request; reload fetches; Use/identity click works; long names keep
    actions right; twelve elixirs; permanent actions on Character; unlearn copy;
    title.
  - Deploy with `scripts/sync-vps.sh` after merge and record the last two output
    lines.
- Accept: `python3 -m unittest discover -s backend -p 'test_*.py'`;
  `cd frontend && npm test -- --run`; `npm run test:e2e`; `npm run build`;
  `scripts/sync-vps.sh`
- Status: done 2026-12-10

## Close-out (2026-12-10)

- All W10.1–W10.11 cards accepted. W10.8 was split into backend
  (`W10.8a`) and frontend (`W10.8b`) halves; both landed.
- Frontend: 571 Vitest tests in 58 files; 106 mocked e2e passed, 8 skipped
  (114 slots; the two new screenshot tests each run in one project only).
- Build: 557.74 KB raw / 165.86 KB gzip JS, 84.24 KB / 11.27 KB gzip CSS,
  139 modules; `tsc --noEmit` + Vite 333 ms. Catalog fixture 849,338 B;
  static catalog 850,077 B / 105,351 B gzip; 187 talents carry
  `no_unlearn_last`. Budgets updated in `docs/builder-perf.md`.
- Backend: 210 tests, 5 skipped.
- Screenshots: `/tmp/opencode/w10-character-save-states.png`,
  `/tmp/opencode/w10-chip-mobile.png`, `/tmp/opencode/w10-saved-use.png`,
  `/tmp/opencode/w10-sheet-links.png`, `/tmp/opencode/w10-elixirs.png`.
- Deployed with `scripts/sync-vps.sh`: both images built, containers recreated
  and healthy. Last two lines: `Frontend: http://10.9.0.1:6969/` and
  `Backend:  http://10.9.0.1:6970/health`.
- Deviations: `Catalog.talents.no_unlearn_last` is optional (omitted when
  false) to match serializer conventions; the contract was adjusted. The
  compact-stepper subset of Wave 11 landed early at the user's request.
- Follow-ups: Wave 11 remains planned; the local saved-vault reset intentionally
  leaves `vault.imported_at` untouched (only ops/overrides/pools clear).

## Order

1. W10.1 contract freeze.
2. W10.2, then W10.3, then W10.4/W10.5 on one serial Character/saved chain.
3. W10.6 (recovery) and W10.7 (sheet) can run in parallel after W10.1.
4. W10.8 (elixirs), W10.10 (title), and W10.11 (unlearn) can run in parallel
   after W10.1; W10.9 waits for W10.3.
5. W10.12 after all cards merge.

## Acceptance summary

- Import returns to Import; the chip shows its value on mobile; preset selection
  from a locked page returns to Search after confirmation.
- Save is one pill with new/dirty/saved states; the old Character header is gone.
- Unsaved work triggers the native warning and can be recovered on the next
  load; the limitations of the native prompt are documented.
- Saved rows use “Use”, show actions on the right, refresh automatically, and
  distinguish local reset from network reload.
- Charsheet names link to Search.
- All twelve elixirs work and endgamify applies them.
- Permanent actions open from Character.
- Heavy Armour Training and Solipsism say `Normally can't be unlearned.` and
  cannot be reduced.
- The product is “ToME Live”.
- Unit/e2e/build/backend tests pass and the VPS sync succeeds.

## Risks and follow-ups

- **Recovery storage size.** A full `CharacterDoc` in localStorage can approach
  the origin quota on a large character. The helper must catch quota errors and
  never block unload; if this proves fragile, move to a compact op-log snapshot
  or wire the existing IndexedDB draft recovery instead.
- **Native prompt copy is browser-owned.** The recovery dialog is a next-load
  affordance, not an interception of the native prompt.
- **Local reset vs reload wording.** “Reset to saved vault” must not contact
  te4.org; keep tests that fail if `getVault` is called.
- **Elixir effects.** Avoidance’s source text and code disagree about ranged
  defense; follow the engine code and note it in the catalog description only if
  the source description is shown.
- **Permanent-actions placement.** Moving the entry point to Character leaves
  Prodigies without a header action. If the Character action row becomes too
  crowded at 360px, wrap the action group rather than hiding Save or Reload.
- **Catalog regeneration.** W10.8 and W10.11 both regenerate the same catalog
  fixtures/static data. Land them serially or regenerate once after both merge
  to keep the diff deterministic.
