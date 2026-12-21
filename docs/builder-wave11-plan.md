# Builder Wave 11 — Shared talent/category detail, deep links, and Search polish

Status: **done 2026-12-10**; contract frozen, all cards merged, QA and VPS sync
complete. Wave 10 merged first because both waves touch `character.tsx`-adjacent
code and the Talents page depends on the final save/actions shell.
Owner: `builder-orchestrator`.
Source: review of the current Talents page, Search detail pane, mechanics panel,
stat rail, and icon paths (2026-12-10), plus the user answers recorded below.

This document is the dispatch source for Wave 11. Use these cards instead of
`docs/builder-tasks.md` anchors until the wave closes, then record the final
status in the task board.

## Goal

Make Talents and Search feel like two views of the same codex:

- Talents is less horizontally cramped; descriptions get the space.
- The stat rail shows current and base values without float noise.
- A learned talent is gently blue, not gold “maxed”.
- Hover preview delay is respected where a preview exists.
- The right pane can show either a talent or a whole category, with the same
  category content in Talents and Search.
- Talent and category names are deep-linkable from both pages, and the copy-link
  action actually copies.
- Mechanics read in the game’s order and without duplicate effective-level
  lines.
- Search shows talent icons in the left pane and moves Adept into the scope
  header.
- Category previews use the existing 64px icons for now; measure before adding a
  second icon set.

## Source requirements

The user asked for all of the following:

1. Talents at 5/5 must not get the gold/yellow border; use a gentle blue when
   the raw level is above 0.
2. Imported stat values should not display as floats.
3. `talents-stat__value` should include the base stat in parentheses, e.g.
   `105 (60)`.
4. The stat section should be much narrower on desktop, with stats closer
   together; descriptions get the extra width.
5. “Hover preview delay” does not appear to be respected.
6. Center the controls inside `talents-level`.
7. Replace “Mastery already increased” with “Refund cat point (-0.2)”.
8. Clicking a category name shows that category’s details in the right pane;
   the `−`/`+` menu is for cat-point mastery.
9. Talents and categories on the Talents page need deep links.
10. Both need “View in Search”; Search needs “View in Talents page”.
11. Remove the rest of the talent context menu (“Mastery 1.0”, “Talent level 2”,
    etc.).
12. Remove the duplicate “Effective level” line outside
    `talent-detail__mechanics`.
13. Mechanics order: current raw level, hyphen requirements, effective talent
    level, then everything else.
14. `talent-detail__effective-levels` says “Effective talent level:” on the left.
15. Search category pane gets a detail menu and deep-link copy.
16. Every talent in Search’s left pane shows its icon before the name.
17. Move Adept to the right of `search-filters__header` in its own container.
18. Try 64px talent icons in `browse-category__icon` and measure performance;
    a 32px set exists under `/home/glenn/code/tometips.github.io/img/talents/32`
    if a later pass needs it.
19. Shrink `.talents__stepper`: remove the Back/Next controls and
    `.talents__step-number`; keep only the four compact section tabs.

## Decisions

- **Shared category pane now.** Talents and Search use one category detail
  component instead of two divergent panels. It owns category metadata,
  description, talent list, active-talent highlight, deep-link menu, cross-page
  action, and (in character mode) mastery controls. This retires the TODO “make
  the right pane on Search and Talents be the same from a functionality
  perspective”. Talent mechanics can stay a Talents-only addition until the
  shared pane proves it needs them.
- **Page-native deep links.**
  - Search talent: `#/talent/<id>` (unchanged).
  - Search category: `#/search/category/<path>` (unchanged).
  - Talents talent: `#/talents/talent/<id>`.
  - Talents category: `#/talents/category/<path>`.
  Each page copies its own links. Cross-page buttons use the other page’s
  canonical link. `#/talents` with no suffix keeps the current default.
- **Copy link means clipboard.** Replace the current “Copy Deep Link” action
  that only changes the hash. Use `navigator.clipboard.writeText` when
  available, then a hidden-textarea/`execCommand("copy")` fallback for plain
  HTTP deployments (the VPS is served over HTTP on the WireGuard address). Show
  a success toast; show a selectable fallback or error toast when both paths
  fail. Tests mock both paths.
- **Category pane mastery controls.** In character mode the pane shows a compact
  `−` mastery `+` group using the same `+0.2` step and bounds as the category
  overflow menu. Offer “Refund cat point (-0.2)” when the mastery is above the
  saved/default mastery; offer “Invest cat point (+0.2)” when below the cap.
  The existing “Set exact mastery” and “Reset category” remain in the overflow
  menu. Do not invent a second spent-point counter.
- **Talent context menu shrinks.** Remove mastery radios and talent-level
  radios from `TalentDetailPanel`; the level controls and category mastery
  controls already exist as visible controls. Keep “Copy deep link” and add
  “View in Search/Talents” where the page differs. If no actions remain, do not
  render an empty menu.
- **Mechanics order and labels.** Render:
  1. `Current raw level`
  2. grouped requirements as `- Level …`, `- Willpower …` (existing parser)
  3. `Effective talent level: 1.3, 2.6, …` with the label on the left
  4. mode, cost, range, cooldown, usage speed, and the unlearn note
  Remove the separate `talent-detail__effective` line from the panel. Keep
  `talent-detail__effective-levels` as the container and put the visible label
  inside it. Keep the current-level `<strong>` rule.
- **Unlearn copy is shared.** Wave 10 makes `no_unlearn_last` absolute. This
  wave consumes that rule in the mechanics panel; do not reintroduce
  “below level 1”.
- **Stat rail is narrower and denser.** Desktop stat rail becomes roughly
  9.5–10.5rem wide with a two-column, three-row grid of ~44px icons and tighter
  gaps. Mobile keeps the three-column grid. The freed width goes to the
  descriptions/detail panel. The desktop grid still fills the viewport.
- **Stat values are `current (base)`.** Add `baseValue` from
  `doc.base.stats[stat]` (or the snapshot equivalent) and render
  `105 (60)`. Format integral values without `.0`; preserve a genuine decimal
  (do not silently round a real fraction) and investigate the Tsugua import if
  the value remains fractional. A current value equal to base still shows the
  parentheses.
- **Learned tiles are blue.** Add a gentle blue token/alias (reuse
  `--color-link` if it reads well) and use it for any tile with `raw > 0`.
  Remove the gold/accent `data-state="maxed"` border. Keep selection and
  focused states distinct.
- **Hover delay is real only where a preview exists.** Pass
  `settings.hoverDelayMs` into the Talents tab and delay mouse-enter previews
  (keyboard focus and click stay immediate). Search’s current category pane has
  no single-talent preview, so either wire a delayed highlight/scroll to the
  hovered row or update the Options copy to say it applies to detail previews.
  Do not leave a setting that is wired to nothing.
- **Search icons use 64px now.** Add icons to Browse’s expanded talent rows and
  keep/verify the category preview icons. Use `loading="lazy"`, `decoding="async"`,
  and explicit dimensions to avoid layout shift. Measure request count/bytes in
  `docs/builder-perf.md`. Do not create a 32px set in this wave; note the
  tometips 32px source as the follow-up.
- **Compact stepper is tabs only.** The mobile/compact `.talents__stepper` keeps
  the four Stats / Class / Generic / Details buttons but drops the numbered
  circles, the Back/Next row, and the extra vertical stack. It is a slim
  horizontal tab strip; desktop still hides it. Keyboard operation is unchanged
  (the buttons stay real buttons with `aria-current`).
- **Adept moves into the scope header.** `SearchScopeControls` accepts a
  right-side `action` node; Search passes `<AdeptToggle>`. The search input
  header keeps only the query. At mobile the action stays beside the radios or
  wraps as one group, not as a floating control.

## Cards

### W11.1 — Contract revision (integration owner)

- Size: S
- Depends: W10.1
- Parallel: no
- Write: `docs/builder-contract.md`
- Read: current §Interface behavior → Search/Talents, §Advanced display
  descriptions, §Category advanced controls; this document
- Do not read: frontend implementation
- Output: freeze:
  - Page-native talent/category routes and cross-page links.
  - Clipboard behavior and fallback.
  - Shared category pane contract, including mastery controls.
  - Context-menu contents.
  - Mechanics order/copy and effective-level label.
  - Stat rail density and `current (base)` display.
  - Compact stepper as four tabs only (no numbers, no Back/Next).
  - Learned-tile blue state.
  - Hover-delay semantics.
  - Search left-pane icons and Adept placement.
  Add a Wave 11 change-log entry. Freeze before dispatching W11.2–W11.7.
- Accept: document review; no code command
- Status: planned

### W11.2 — Stat rail density, base values, number formatting, compact stepper

- Size: M
- Depends: W11.1
- Parallel: no (same Talents CSS as W11.3)
- Write: `frontend/src/features/talents/stats.ts`,
  `frontend/src/features/talents/stat-rail.tsx`,
  `frontend/src/features/talents/talents-tab.tsx`,
  `frontend/src/features/talents/talents.css`,
  `frontend/src/features/talents/talents-tab.test.tsx`;
  add `backend/vault.py` + `backend/test_vault.py` only if the Tsugua float is
  confirmed server-side
- Read: contract §Category advanced controls/compact stepper; `statViews`,
  `statValue`, `TALENT_STATS`, the current `talents__stepper` markup; current
  grid columns; `docs/builder-perf.md` viewport notes
- Do not read: Search detail, backend except the optional float diagnosis
- Output:
  - Add `baseValue` to `StatView`; derive it from `doc.base.stats` (or the
    snapshot base if present). Render `{current} ({base})`; when base is absent,
    render current only.
  - Format integral numbers without `.0`; keep genuine fractions visible.
    Investigate the reported Tsugua float with a fixture or note the exact
    source in the handoff.
  - Desktop grid: stat rail about 9.5–10.5rem, two columns × three rows, tighter
    gaps, ~44px icons; class/generic columns keep their space; description
    column grows. At 761px and 1280px the tab still fills the viewport and
    panels scroll internally.
  - Mobile keeps the 3×2 rail and 44px touch targets.
  - Center `.talents-level` contents (step, value, step) with
    `justify-content: center`; keep the value readable and the buttons at the
    tap target size.
  - Shrink the compact stepper to four tabs only: delete `.talents__step-nav`
    (Back/Next), delete `.talents__step-number` circles, remove the
    `index + 1` step wording from the aria labels, and use one tight horizontal
    row with reduced padding/gap. Keep `aria-current="step"` and desktop hiding.
  - Tests: base rendering, integer formatting, genuine decimal formatting,
    six-stat order, add/remove/bounds unchanged, centered controls class, no
    Back/Next or step numbers, four step buttons, and `aria-current` unchanged.
- Accept: `cd frontend && npm test -- --run`; `npm run build`
- Status: planned; compact-stepper subset landed 2026-12-10, stat rail pending
  W11.1

### W11.3 — Learned-tile styling and hover delay

- Size: S
- Depends: W11.1
- Parallel: no (same Talents files as W11.2)
- Write: `frontend/src/features/talents/talent-tile.tsx`,
  `frontend/src/features/talents/talents-tab.tsx`,
  `frontend/src/features/talents/talents.css`,
  `frontend/src/app/screens/talents.tsx`,
  `frontend/src/features/talents/talents-tab.test.tsx`
- Read: contract §Category advanced controls/tile states; `settings.hoverDelayMs`;
  current `data-state` CSS
- Do not read: Search category pane, backend
- Output:
  - Add a learned state (`raw > 0`) and a gentle blue border; remove the
    gold/accent maxed border. 5/5 still reads as learned, not as a warning.
  - Keep zero/disabled/unaffordable/protected styling distinct.
  - Pass `hoverDelayMs` from settings into the tab. Mouse-enter previews the
    talent detail after the delay; keyboard focus and click remain immediate.
    Cancel the timer on leave, click, unmount, and selection change.
  - Tests: 5/5 has the learned/blue marker and not the maxed gold marker; hover
    is delayed; keyboard focus is immediate; cleanup cancels a pending preview.
- Accept: `cd frontend && npm test -- --run`; `npm run build`
- Status: planned

### W11.4 — Mechanics order, labels, and context menu cleanup

- Size: M
- Depends: W11.1
- Parallel: yes; detail-only files, disjoint from Talents/Search shells
- Write: `frontend/src/features/search/detail/talent-detail-panel.tsx`,
  `frontend/src/features/search/detail/talent-mechanics.tsx`,
  `frontend/src/features/search/detail/mechanics.ts`,
  `frontend/src/features/search/detail/detail.css`,
  `frontend/src/features/search/detail/talent-detail-panel.test.tsx`,
  `frontend/src/features/search/detail/mechanics.test.ts`
- Read: contract §Advanced display descriptions; current mechanics/order tests;
  W10 unlearn copy
- Do not read: Talents layout, backend
- Output:
  - Remove the standalone “Effective level …” paragraph from
    `TalentDetailPanel`.
  - Render current raw level first, then the hyphen requirement groups, then
    `Effective talent level: …`, then the remaining mechanics. The label is on
    the left and the values keep current-level bolding.
  - Keep the grouped-requirement fallback for unparseable prose.
  - Remove mastery radios and talent-level radios from the context menu; keep
    copy/view actions supplied by the page.
  - Do not render a context menu when it has no actions.
  - Consume the absolute unlearn copy from W10; no “below level 1”.
  - Tests: order, label, duplicate removal, current bold, no mastery/level menu
    items, empty-menu suppression.
- Accept: `cd frontend && npm test -- --run`; `npm run build`
- Status: planned

### W11.5a — Shared category detail component and clipboard helper (integration owner)

- Size: M
- Depends: W11.1
- Parallel: no; defines the shared interface
- Write: new
  `frontend/src/features/search/detail/category-detail-panel.tsx`,
  `frontend/src/features/search/detail/category-detail-panel.test.tsx`,
  `frontend/src/features/search/detail/talent-category-panel.tsx`,
  `frontend/src/features/search/detail/index.ts`,
  `frontend/src/features/search/detail/detail.css`,
  new `frontend/src/lib/clipboard.ts` and test
- Read: contract shared category pane; current `TalentCategoryPanel`;
  `ContextMenu`; `TalentIcon`; page href helpers; toast API
- Do not read: Talents tab implementation, backend
- Output:
  - Build one presentational category pane: header (type/name), description,
    mastery summary/control slot, cross-page/copy action slot, and the sorted
    talent list with icons, active highlighting, and per-talent context menu.
    Keep it usable without a character/mastery actions.
  - Accept a compact mastery-control slot from the caller; do not import the
    Talents model.
  - Add real clipboard copy with `navigator.clipboard` and the textarea
    fallback; return success/failure so the caller can toast.
  - Keep the existing active-talent scroll-into-view behavior.
  - Tests: shared content, active highlight, copy fallback, empty actions, no
    character-mode controls.
- Accept: `cd frontend && npm test -- --run`; `npm run build`
- Status: planned

### W11.5b — Search uses the shared category pane

- Size: S
- Depends: W11.5a
- Parallel: no
- Write: `frontend/src/app/screens/search.tsx`,
  `frontend/src/features/search/detail/talent-category-panel.test.tsx`
- Read: contract Search category pane; current `TalentCategoryPanel` usage
- Do not read: Talents tab, backend
- Output:
  - Replace the Search category pane call with the shared component.
  - Category header gets the detail menu: copy the Search category link and
    “View in Talents page”.
  - Per-talent menu keeps “Copy Deep Link” and adds “View in Talents page” when
    useful.
  - Copy actions actually write to the clipboard and toast.
  - Tests for the category menu, copy call, and cross-page href.
- Accept: `cd frontend && npm test -- --run`; `npm run build`
- Status: planned

### W11.5c — Talents category mode and shared pane

- Size: L
- Depends: W11.5a, W11.3
- Parallel: no with W11.5b; shares Talents files with W11.6
- Write: `frontend/src/features/talents/talents-tab.tsx`,
  `frontend/src/features/talents/model.ts` (only if category actions need
  helpers), `frontend/src/features/talents/talents.css`,
  `frontend/src/features/talents/talents-tab.test.tsx`
- Read: contract shared category pane/mastery controls; `CategoryMenu`,
  `trainMasteryOp`, `exactMasteryOp`, `resetCategoryOp`, `nextMastery`
- Do not read: Search shell, backend
- Output:
  - Category name in the grid header becomes a button that selects the category
    and shows the shared category pane in the detail column (mobile: Details
    step).
  - Selecting a talent returns to talent detail. Selecting a stat keeps stat
    detail.
  - Category pane shows `−` mastery `+` with `+0.2`/`−0.2`, bounded by the
    saved/default mastery and the current cap. Add “Refund cat point (-0.2)”
    when above saved; replace “Mastery already increased”.
  - Category pane has copy link and “View in Search” slots.
  - Keep the grid overflow menu for exact mastery/reset; do not duplicate the
    exact input in the pane.
  - Tests: category click opens category detail; talent click restores talent
    detail; invest/refund ops; bounds; copy/view actions.
- Accept: `cd frontend && npm test -- --run`; `npm run build`
- Status: planned

### W11.6 — Talents deep links and cross-page navigation

- Size: M
- Depends: W11.5c
- Parallel: no
- Write: `frontend/src/app/router.tsx`,
  `frontend/src/app/screens/talents.tsx`,
  `frontend/src/features/talents/talents-tab.tsx`,
  `frontend/src/app/screens/search.tsx`,
  `frontend/src/features/search/detail/category-detail-panel.tsx`,
  `frontend/src/features/search/detail/talent-detail-panel.tsx`,
  router/Talents/Search tests
- Read: contract page-native routes; current `parseHash`,
  `talentIdFromHash`, `categoryPathFromHash`, `talentHref`, `categoryHref`,
  `navigate`
- Do not read: backend
- Output:
  - Add `talentsTalentHref(id)` and `talentsCategoryHref(path)` helpers and
    parse `#/talents/talent/<id>` / `#/talents/category/<path>`.
  - On direct entry, select the talent/category after catalog/snapshot load;
    unknown ids show a clear not-found state without crashing.
  - Copy actions on Talents produce the page-native URL; Search copies its own
    canonical URL.
  - Add “View in Search” on Talents talent/category panes and “View in Talents
    page” on Search category/talent panes.
  - Back/forward still works; do not push a history entry for every hover.
  - Tests: direct talent/category entry, copy href, cross-page links, unknown
    id.
- Accept: `cd frontend && npm test -- --run`; `npm run build`
- Status: planned

### W11.7 — Search icons, Adept placement, and icon performance

- Size: M
- Depends: W11.1
- Parallel: yes; Search-only files, disjoint from Talents tab
- Write: `frontend/src/app/screens/search.tsx`,
  `frontend/src/features/search/filters/search-scope-controls.tsx`,
  `frontend/src/features/search/filters/filters.css`,
  `frontend/src/features/search/browse/category-browser.tsx`,
  `frontend/src/features/search/browse/browse.css`,
  `frontend/src/features/search/results/results-list.tsx` only if the icon
  contract needs adjustment,
  affected tests, `docs/builder-perf.md`
- Read: contract Search left pane/Adept; `TalentIcon`, Browse row model,
  `SearchScopeControls`, current 64px icons
- Do not read: Talents tab, backend
- Output:
  - Expanded Browse talent rows show the talent icon before the name; the fuzzy
    result list keeps its existing icon.
  - Category preview icons remain 64px `talentImageUrl()` images. Add
    `decoding="async"`, explicit dimensions, and keep lazy loading. Do not hide
    them on mobile unless QA proves the 360px row unusable.
  - Move `AdeptToggle` out of the search-screen header into
    `search-filters__header` via a right-side action container. Search header
    keeps only the query.
  - Audit hover preview delay: wire it where Search has a preview; otherwise
    update the Options copy so it does not imply a non-existent preview. Record
    the decision in the handoff.
  - Measure category-preview/talent-row request counts and bytes at 1280×720;
    record them in `docs/builder-perf.md`. Note the tometips 32px source as the
    next option if the 64px cost is material.
  - Tests: icons in Browse rows, Adept location/behavior, no duplicate Adept,
    copy of icon `src`, and the hover-delay decision.
- Accept: `cd frontend && npm test -- --run`; `npm run build`
- Status: planned

### W11.8 — Wave 11 QA gate

- Size: S
- Depends: W11.2–W11.7
- Parallel: no
- Write: `docs/builder-tasks.md` close-out, `docs/builder-perf.md`, affected
  `frontend/e2e/*.spec.ts`
- Read: this document, contract, QA checklist
- Output:
  - Full unit/e2e/build pass.
  - Screenshots at 1280×720 and 360×640:
    `/tmp/opencode/w11-talents-desktop.png`,
    `/tmp/opencode/w11-talents-mobile.png`,
    `/tmp/opencode/w11-category-detail.png`,
    `/tmp/opencode/w11-search-category-menu.png`,
    `/tmp/opencode/w11-search-icons.png`,
    `/tmp/opencode/w11-mechanics-order.png`.
  - Verify: narrower stat rail, base values, no floats, blue learned tiles,
    centered controls, refund item, category detail, both deep-link directions,
    context-menu cleanup, mechanics order/label, search icons, Adept placement,
    64px performance note.
  - Update the perf budget and dead-CSS check.
  - Deploy with `scripts/sync-vps.sh` after merge and record the last two output
    lines.
- Accept: `cd frontend && npm test -- --run`; `npm run test:e2e`;
  `npm run build`; `scripts/sync-vps.sh`
- Status: planned

## Order

1. W11.1 contract freeze.
2. W11.4 (mechanics/detail) and W11.7 (Search shell/icons) can run in parallel.
3. W11.2, then W11.3 on the Talents chain.
4. W11.5a, then W11.5b and W11.5c (Search and Talents wiring; keep them
   serial because both consume the shared interface).
5. W11.6 after W11.5c.
6. W11.8 after all cards merge.

## Acceptance summary

- The stat rail is narrower, denser, centered, and shows `current (base)` with
  no spurious floats.
- The compact stepper is four tabs only; Back/Next and step numbers are gone.
- Learned talents use a gentle blue, including 5/5; hover delay works where a
  preview exists.
- The right pane is a shared category/talent codex with mastery controls in
  character mode.
- Talents and categories deep-link on both pages, and “Copy Deep Link” writes to
  the clipboard.
- The talent context menu no longer duplicates mastery/level controls.
- Mechanics render raw level, requirements, effective level, then the rest, with
  the “Effective talent level:” label.
- Search shows icons in the left pane, Adept sits in the scope header, and the
  64px icon cost is measured.
- Unit/e2e/build pass and the VPS sync succeeds.

## Risks and follow-ups

- **Shared pane scope.** The pane must stay presentational; if it imports the
  Talents model it will recreate the coupling this wave removes. Keep mastery
  ops in the Talents tab and pass callbacks.
- **Clipboard on plain HTTP.** `navigator.clipboard` may be unavailable on the
  VPS address; the textarea fallback is required and must be tested.
- **Deep-link state.** The Talents tab currently owns `selectedTalentId` and
  `step`. Direct entry after async catalog/snapshot load needs a single source
  of truth; avoid a second selection state in the screen.
- **Stat floats.** If a genuine fractional stat exists in the vault data, do not
  hide it by rounding. Fix the display of integral values and add a focused
  fixture/test for the Tsugua character shape.
- **Hover delay.** Do not add a delayed preview to the Search category list if
  it makes the pane jump while reading. A delayed highlight is acceptable;
  changing the whole category on hover is not.
- **Icon experiment.** 64px assets are only ~8 KiB each; the measured cost may
  be dominated by tooltip/description requests. Record the numbers before
  planning a 32px set. The tometips 32px images are at
  `/home/glenn/code/tometips.github.io/img/talents/32`.
- **Category point accounting.** The builder’s category pool is computed from
  level and does not track individual spends. “Refund cat point” therefore
  changes mastery only; do not claim a pool change until the model supports it.

## Deferred backlog after Wave 11

These are deliberately not cards yet. Keep them in `docs/builder-tasks.md`
until the shared pane/icon work settles.

- Display individually learned talents (not learned through a category) on the
  Talents page.
- A more intuitive exact-mastery/cat-point UI.
- Finish making the Search/Talents right pane identical for every character
  mode (mechanics, per-talent level controls, etc.).
- Icon prefetching: preload all small icons, fetch in the background, or ship a
  compressed blob; revisit after the 64px measurement.
- Keyboard navigation in Search (result/browse rows, enter/escape/arrow flow).
