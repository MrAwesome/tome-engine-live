# Builder Wave 6B — Interface cleanup mini phase

Status: done 2026-12-04; all cards W6B.1–W6B.9 merged. Follow-ups are recorded
in [`builder-tasks.md`](builder-tasks.md); the visual restyle queue (W6V) is not
part of this wave.
Owner: `builder-orchestrator`.
Source: user review notes from 2026-12-03 (interface walkthrough of the merged
Wave 6A build).

This is a **first pass** at the interface problems those notes exposed. It is
deliberately narrow: fix misleading copy, make the obvious interaction paths
do the obvious thing, and investigate the imported-stat reports with evidence.
It does not attempt the full in-game visual redesign; W6B.8 scopes that work.

Use the cards below instead of `docs/builder-tasks.md` anchors until the wave
closes, then record the final status in the task board.

## Review notes to resolve

1. Character title formatting differs between create, import, and saved views.
2. “Preset template” and “materialise preset” are unexplained jargon.
3. Import should be the default landing flow.
4. Clicking a character name in the import list opens the vault; clicking the
   row should load that character. A “Go to vault” button belongs on the right.
5. Interface text leaks implementation/contract language (“Composite damage
   values are read-only; the contract does not define…”).
6. Search result talent icon on the right flashes then disappears; the left
   icon works.
7. Adept toggle copy (“Swaps the cached preset bundle…”) is meaningless, and it
   is unclear whether it affects a saved character.
8. “Exact mastery (non-canonical)” uses internal language.
9. Talent category controls are cluttered; move “Mastery +0.2”, exact mastery,
   and “Reset category” behind a three-dot menu.
10. The initially selected talent shows “No description available.” until the
    talent is clicked in the list.
11. The Adept toggle does nothing to talents on a loaded character; it should
    learn/unlearn the Adept prodigy.
12. Imported mindpower is wrong (vault 86 vs import 53) and does not update when
    talents change.
13. Imported elemental damage bonuses all show 0 and all resists show 17.65%.
14. Preset selection while a character is loaded appears to do nothing.
15. A selected preset should show its name/icon as the current character.
16. Interface needs a broader in-game visual direction; scope that separately.

## Decisions

- **Import is the default route.** Search stays one click away and keeps direct
  URLs working. Saves/presets remain reachable from the character area.
- **One character header everywhere.** Create, import, saved, and preset-backed
  characters use the same title block, name/identity slot, level/class line,
  and icon treatment.
- **Preset is not a character until it is edited.** A selected preset shows its
  identity in the header (“Late preset”, preset icon, level/class summary) with
  an explicit “Start from this preset” action. Once started, it becomes a normal
  character document.
- **Selecting a preset while a character is loaded asks to replace it.** Never
  silently no-op. Use the existing replace-character guard and preserve unsaved
  work only through the established confirmation path.
- **Adept has one user-facing name: “Adept”.** With no character loaded it
  switches the preset context (`late` ↔ `late-adept`). With a character loaded
  it learns/unlearns the `T_ADEPT` prodigy through the normal talent/prodigy
  rules and point cost. If the change is invalid or unaffordable, disable it
  with a short reason.
- **No internal vocabulary in the UI.** Ban user-visible “materialise”,
  “preset template”, “cached bundle”, “non-canonical”, “contract”, “schema”,
  “override key”, “composite”, and similar implementation language. A short
  glossary in W6B.1 maps each to plain copy.
- **Import rows load; vault links are buttons.** The row is the load affordance.
  The vault link is a distinct “Go to vault” control at the right edge.
- **Category advanced controls live in an overflow menu.** Default category UI
  shows Learn/Forget and the category mastery summary. “Mastery +0.2”, exact
  mastery, and “Reset category” go behind a three-dot menu with normal keyboard
  and escape behavior.
- **The first talent in a category is selected and rendered.** It must not wait
  for a list click.
- **Imported stats are diagnosed, not guessed.** A wrong number gets a fixture,
  a root-cause note, and a regression test before any formula changes.
- **Chosen defaults (W6B.1).** An un-started preset uses the preset tier icon;
  every character document uses its class icon. Name fallback is stored name →
  vault label → “Unnamed character”; a preset is “<Tier> preset”. When the
  backend is down, the Import landing screen offers “Browse presets” instead of
  redirecting. Selecting any preset while a document is loaded opens the replace
  guard, including the document's own preset. The mastery menu item reads “Set
  exact mastery”; exact effective TL is labelled “custom”. Frozen in the
  contract §Interface copy, §Character identity view, and §Interface behavior.
- **Identity type placement.** The identity view is a derived contract shape,
  not a stored field. Adding `CharacterIdentityView` to
  `frontend/src/lib/types.ts` is integration-owner work for W6B.2; W6B.1 does
  not change shared types.

## Non-goals

- No full sheet/game-frame visual redesign in this wave; W6B.8 only produces the
  direction and agent workflow.
- No new backend endpoints unless W6B.5 proves one is required.
- No static-data regeneration or doll/image pipeline changes.
- No changes to the preset data contract beyond optional identity metadata if
  W6B.1 proves it is needed.

## Current code map

- Character screen/header: `frontend/src/app/screens/character.tsx`.
- Shell/routes: `frontend/src/app/shell.tsx`, `frontend/src/app/router.tsx`.
- Builder state, snapshot, preset context: `frontend/src/app/builder-state.tsx`.
- Import screen/row: `frontend/src/features/character/import/character-import.tsx`.
- Saved characters: `frontend/src/features/character/saved/saved-characters.tsx`.
- Character store/materialisation: `frontend/src/features/character/state/`.
- Preset context helper: `frontend/src/data/presets/context.ts`.
- Adept toggle: `frontend/src/features/search/filters/adept-toggle.tsx`.
- Talents tab/category controls: `frontend/src/features/talents/talents-tab.tsx`.
- Sheet panels/derived values: `frontend/src/features/sheet/combat-panels.tsx`,
  `frontend/src/features/sheet/helpers.ts`.
- Search results/detail icons: `frontend/src/features/search/results/results-list.tsx`,
  `frontend/src/features/search/detail/talent-detail-panel.tsx`.
- Vault parsing: `backend/vault.py`; tests `backend/test_vault.py`.
- Character model notes: `docs/character-model.md`.

## Task cards

### W6B.1 — Freeze copy, identity, and interaction decisions

- Size: M
- Depends: —
- Parallel: no, do first
- Write: `docs/builder-contract.md`, `docs/builder-plan.md`,
  `docs/builder-tasks.md`, `docs/builder-wave6b-plan.md`,
  `frontend/src/lib/types.ts`
- Read: the review notes above; contract §Catalog/§Preset/§Character/§Errors;
  plan §Preset materialisation/§Character sheet.
- Do not read: implementation files beyond the code map.
- Output:
  - Add a short “interface copy” glossary: internal term → user-facing phrase.
  - Record the import-default route policy, preset identity, preset-replace
    flow, Adept semantics, import-row behavior, and category overflow rules.
  - Define the shared character identity model (source: `created`, `imported`,
    `saved`, `preset`; name fallback; level/class line; icon source). Add the
    optional type only if the contract needs it.
  - Add the Wave 6B pointer and card table to `docs/builder-tasks.md`.
  - If a note is genuinely ambiguous, record the chosen default and the reason
    instead of blocking the wave.
- Accept: doc review; `cd frontend && npm run typecheck`.
- Context: M

### W6B.2 — Unified character header and identity

- Size: M
- Depends: W6B.1
- Parallel: yes, with W6B.3/W6B.5a/W6B.6/W6B.7/W6B.8
- Write: `frontend/src/app/screens/character.tsx`,
  `frontend/src/features/character/identity/**` (new),
  `frontend/src/features/character/saved/saved-characters.tsx`,
  matching tests.
- Read: W6B.1 identity model; character screen; saved list; existing avatar and
  class-icon helpers.
- Do not read: backend parser, import internals, E2E.
- Output:
  - One identity component used by character, create, import, and saved
    surfaces: title, name/fallback, level/class/race line, icon.
  - An un-started preset renders the preset label and preset icon
    (`source = "preset"`), never an empty name. A started preset is a character
    document: `source = "created"`, class icon.
  - Create/import/saved no longer invent different title formatting.
  - Saved rows keep their existing actions; only identity markup changes.
- Accept: `cd frontend && npm test -- --run src/features/character
  src/app/screens`; `npm run build`.
- Context: M

### W6B.3 — Import default and import-row behavior

- Size: M
- Depends: W6B.1
- Parallel: yes, with W6B.2/W6B.5a/W6B.6/W6B.7/W6B.8
- Write: `frontend/src/app/router.tsx`, `frontend/src/app/shell.tsx`,
  `frontend/src/features/character/import/character-import.tsx`,
  `frontend/src/features/character/import/character-import.css`,
  matching tests.
- Read: W6B.1 routing decision; import row and listing code; existing replace
  dialog.
- Do not read: backend parser, preset renderer, E2E.
- Output:
  - Landing route defaults to Import; direct Search URL still works.
  - Remove “preset template” wording from import/create entry points.
  - Row body loads the character and closes/starts the import flow; the name is
    no longer a vault link.
  - Add a right-aligned “Go to vault” button with an accessible label that
    opens the vault URL in a new tab.
  - Keyboard activation follows the row button; no nested interactive elements.
  - If a character is already loaded, use the standard replace confirmation.
- Accept: `cd frontend && npm test -- --run
  src/features/character/import src/app`; `npm run build`.
- Context: M

### W6B.4 — Preset selection and Adept semantics

- Size: L
- Depends: W6B.1, W6B.2
- Parallel: no; owns shared builder state
- Write: `frontend/src/app/builder-state.tsx`,
  `frontend/src/features/search/filters/adept-toggle.tsx`,
  `frontend/src/data/presets/context.ts`,
  `frontend/src/features/talents/model.ts`,
  `frontend/src/features/prodigies/prodigies-panel.tsx`,
  matching tests.
- Read: W6B.1 decisions; builder-state preset/snapshot effects; adept toggle;
  prodigy learn/unlearn path; replace-character guard.
- Do not read: backend renderer, static data generator, E2E.
- Output:
  - Selecting a preset while a character is loaded opens the replace flow and,
    on confirm, switches to the preset identity and context. No silent no-op.
  - A preset-backed state shows preset name/icon in the header.
  - “Start from this preset” performs the existing preset materialisation.
  - Adept toggle label is just “Adept” plus one plain sentence; help text says
    what it does for the current state.
  - With a character loaded, toggling Adept learns/unlearns `T_ADEPT` using the
    normal prodigy rules, updates point cost, and recomputes descriptions.
  - Invalid/unaffordable states are disabled with a short reason.
  - With no character, the toggle switches the preset context as today.
- Accept: `cd frontend && npm test -- --run src/app src/features/search/filters
  src/features/talents src/features/prodigies`; `npm run build`.
- Context: L

### W6B.5a — Vault import fidelity audit

- Size: M
- Depends: W6B.1
- Parallel: yes, with W6B.2/W6B.3/W6B.6/W6B.7/W6B.8
- Write: `backend/vault.py`, `backend/test_vault.py`,
  `backend/fixtures/vault/**`, `docs/character-model.md`
- Read: `docs/character-model.md`; vault parser sections for powers, damage
  increase, and resistances; one dead/winner vault character from `te4.org`.
- Do not read: frontend app code beyond the code map; E2E.
- Output:
  - Reproduce the reported mindpower and elemental damage/resist mismatches
    against a **dead or winner** vault character (stable values), and record the
    exact vault row labels versus parsed fields.
  - Add a trimmed HTML fixture and regression tests for the failing rows.
  - Fix the parser when the root cause is confirmed; do not change formulas
    without evidence.
  - If the vault row cannot be mapped unambiguously, emit a warning and leave
    the field absent instead of writing a plausible wrong number.
  - Record any non-obvious engine/vault fact in `docs/character-model.md` with a
    file/symbol citation.
- Accept: `python3 -m unittest backend.test_vault -v`;
  `python3 -m py_compile backend/vault.py`.
- Context: M

### W6B.5b — Derived stats update and display

- Size: M
- Depends: W6B.5a
- Parallel: no, after the audit
- Write: `frontend/src/features/sheet/**`,
  `frontend/src/features/character/state/**`,
  matching tests.
- Read: W6B.5a findings; sheet derived mapping; talent level changes and
  derived recomputation.
- Do not read: vault parser internals, E2E.
- Output:
  - Determine whether imported derived values are frozen instead of recomputed
    after talent changes; fix the projection/snapshot path when confirmed.
  - Ensure a manual derived override is clearly marked and removable.
  - Missing imported values render as “unknown”, not `0` or `17.65%`.
  - Tests cover a talent level change updating mindpower, and absent data not
    rendering fake numbers.
- Accept: `cd frontend && npm test -- --run src/features/sheet
  src/features/character/state`; `npm run build`.
- Context: M

### W6B.6 — Talent tab and category overflow polish

- Size: M
- Depends: W6B.1
- Parallel: yes, with W6B.2/W6B.3/W6B.5a/W6B.7/W6B.8
- Write: `frontend/src/features/talents/talents-tab.tsx`,
  `frontend/src/features/talents/talents.css`,
  `frontend/src/features/talents/model.ts`, matching tests.
- Read: W6B.1 copy glossary; talents tab; category controls; description load
  path.
- Do not read: backend renderer, import, E2E.
- Output:
  - Remove “(non-canonical)” and other implementation wording.
  - Move “Mastery +0.2”, exact mastery, and “Reset category” into a three-dot
    menu; show Learn/Forget and mastery summary at rest.
  - Menu supports keyboard navigation, Escape, and click-outside close.
  - The initially selected talent loads and renders its description without a
    list click; no “No description available.” flash for a valid talent.
  - Keep disabled reasons short and user-facing.
- Accept: `cd frontend && npm test -- --run src/features/talents`;
  `npm run build`.
- Context: M

### W6B.7 — Search icon consistency

- Size: S
- Depends: W6B.1
- Parallel: yes, with W6B.2/W6B.3/W6B.5a/W6B.6/W6B.8
- Write: `frontend/src/features/search/results/results-list.tsx`,
  `frontend/src/features/search/detail/talent-detail-panel.tsx`,
  `frontend/src/lib/assets.ts`, matching tests.
- Read: W6B.1 decisions; result hit image fields; detail panel icon path;
  `staticImageUrl`.
- Do not read: backend server, sync script, E2E.
- Output:
  - Right-side and left-side talent icons use the same resolved URL and
    fallback.
  - No flash-then-disappear: a missing image falls back once and stays stable;
    a valid image is not cleared by a later render.
  - Add a regression test for the right-side icon with a catalog image and with
    a missing image.
- Accept: `cd frontend && npm test -- --run src/features/search`;
  `npm run build`.
- Context: S

### W6B.8 — In-game interface direction and agent workflow

- Size: M
- Depends: W6B.1
- Parallel: yes, with implementation cards; documentation only
- Write: `docs/builder-ui-direction.md` (new), `docs/builder-tasks.md`
- Read: existing shell/screens/features at the level of layout and class names;
  in-game ToME UI references in the engine tree; current design tokens.
- Do not read: every feature implementation; backend renderer.
- Output:
  - Inventory the current builder surfaces and the in-game screens they map to.
  - Propose a concrete visual system: frame, panels, typography, spacing,
    colors, icon treatment, and a first three screens to restyle.
  - Define an agent-friendly workflow: reference screenshots/tokens, component
    ownership, before/after acceptance, and a review checklist.
  - Produce a sequenced follow-up card list (not implemented in this wave).
  - Stop if the approach needs a product decision; ask in one batch.
- Accept: doc review; no code changes.
- Context: M

### W6B.9 — QA and close-out

- Size: M
- Depends: W6B.2–W6B.8
- Parallel: no, final
- Write: `frontend/e2e/wave6b.spec.ts` (new),
  `frontend/e2e/support.ts` only if helpers are required,
  `docs/builder-perf.md`, `docs/builder-tasks.md`
- Read: W6B handoffs; existing E2E helpers.
- Do not read: backend renderer internals.
- Output:
  - E2E: import is the landing route; row loads while “Go to vault” does not;
    preset selection replaces with confirmation; Adept toggles `T_ADEPT` on a
    loaded character; overflow menu hides advanced controls; initial talent
    description renders; icons are stable.
  - Unit/build suites pass; record any new request or bundle changes.
  - Record final card statuses and deferred items in `docs/builder-tasks.md`.
- Accept: `cd frontend && npm test -- --run`; `npm run test:e2e`;
  `npm run build`; `python3 -m unittest discover -s backend -p 'test_*.py'`.
- Context: M

## Dispatch order

```text
W6B.1
  -> W6B.2 -> W6B.4
  -> W6B.3
  -> W6B.5a -> W6B.5b
  -> W6B.6
  -> W6B.7
  -> W6B.8
W6B.2..W6B.8 -> W6B.9
```

Parallel groups:

1. W6B.1 alone.
2. W6B.2, W6B.3, W6B.5a, W6B.6, W6B.7, W6B.8 (disjoint writes).
3. W6B.4 after W6B.2; W6B.5b after W6B.5a.
4. W6B.9 last.

## Shared-file ownership

Integration owner only:

- `frontend/src/app/builder-state.tsx`, `shell.tsx`, `router.tsx`
- `frontend/src/lib/api.ts`, `frontend/src/lib/types.ts`
- `frontend/package.json`, `vite.config.ts`
- global CSS tokens and `docs/builder-contract.md`

W6B.3 and W6B.4 are integration-owner cards for this reason. Do not let a child
edit those files through a feature or copy task.

## Risks and stop conditions

- **Copy vs behaviour**: do not fix a copy complaint by hiding a control that
  still behaves incorrectly. W6B.4 and W6B.5b own the behaviour.
- **Adept accounting**: learning `T_ADEPT` must use the existing prodigy/talent
  rules. Do not special-case a bonus level without point cost.
- **Preset identity**: a preset is not a saved character. Do not fabricate a
  character name or silently materialise one.
- **Stat corrections**: never replace a wrong number with another plausible
  number. A regression fixture and root cause are required.
- **Overflow menu**: keep keyboard and screen-reader behavior; do not trade
  clutter for an inaccessible popover.
- **Visual scope**: W6B.8 is a plan, not a restyle. Implementation waits for the
  next wave.
- **Uncertain product choice**: batch questions; record the answer here and in
  the contract.

## Close-out

Wave 6B is done when:

- Import is the landing route and import rows load the character while a
  separate vault button opens the vault.
- Create, import, saved, and preset characters share one header/identity.
- A loaded character can learn/unlearn Adept; preset-only mode switches context.
- Selecting a preset with a loaded character asks to replace it and then shows
  the preset identity.
- Category advanced controls are behind a three-dot menu and the initial talent
  description renders.
- Search result icons are stable on both sides.
- Imported stat mismatches are either fixed with a fixture/regression or
  documented as an open blocker with evidence.
- `docs/builder-ui-direction.md` has a reviewable visual plan and follow-up
  cards.
- `docs/builder-tasks.md` reflects final status and follow-ups.
