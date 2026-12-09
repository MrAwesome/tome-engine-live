# Builder Wave 9 — Talents page refinement

Status: **done 2026-12-09**; W9.1–W9.6 merged and verified. W9.7 was not
needed because QA found no blocking visual or behavioural defects.
Owner: `builder-orchestrator`.
Source: user review captured in `/tmp/iteration.txt`, plus the current Talents
implementation in `frontend/src/features/talents/`.

This document is the dispatch source for Wave 9. Use these cards instead of
`docs/builder-tasks.md` anchors until the wave closes, then record the final
status in the task board.

## Goal

Finish the Talents page against the in-game level-up menu:

- Correct the class/generic category split.
- Remove redundant chrome so the grid uses the available vertical space.
- Replace the pool panel with an interactive stat rail.
- Render mechanics and requirements in the game's compact style.
- Bold the current level's value wherever five scaled values are shown.

No backend, endpoint, or schema change is expected. The stat descriptions and
icons come from the local ToME sources and are copied into the frontend.

## Source requirements

The user asked for all of the following:

1. Bug: a character shows the `undead drake` class category under the generic
   categories on the Talents page.
2. Category overflow: change `Mastery +0.2` to `Invest cat point (+0.2)`.
3. `.talents-category__mastery-value` does not need the word “Mastery”.
4. Use vertical space better:
   - Remove `.talents-tile__steppers`, `.talents-level__pips`, and
     `.talents-level__reason`.
   - Show no `.talents-badge` elements on the Talents page.
   - Use the unused desktop space at the bottom of the viewport.
   - Shrink `.talents-overflow`.
   - Remove the `.talents-panel__title` and `.talents-group__title` headings.
   - Render effective levels as a plain number list: `1.3, 2.6, …`.
   - Render requirements the way the game does, with no heading and a hyphen:
     `- Level 8, 9, 10, 11, 12` and
     `- Willpower 28, 30, 32, 34, 36`.
5. Remove “Stats & pools” and replace it with six stat icons stacked one per
   row in game order: STR / DEX / CON / MAG / WIL / CUN. No labels or visible
   headers; hidden accessibility labels are fine. Each stat has its current
   value in a small box below the icon, with the same click/touch behaviour as
   talent tiles.
   - Hovering a stat on desktop, or tapping it on mobile, shows the stat in the
     detail panel: the same `−`/`+` controls used for talents with the stat
     level (number only, no maximum) between them, plus the in-game stat
     description from `game/modules/tome/load.lua` lines 183–188.
6. When a cooldown, range, level/stat requirement, or other scaled value shows
   five variants, bold the value matching the current raw level.

## Decisions

These resolve the ambiguities in the source list; W9.1 records them in the
contract.

- **Category pane comes from `generic` alone.** Known and unlearned categories
  use `category.generic` for the Class/Generic split. Optional source metadata
  affects the learn affordance and header prose, not the pane. This fixes
  `spell/undead-drake` and the other optional class categories
  (`cunning/poisons`, `cunning/stealth`, `gloom`, etc.) that the current
  `splitCategories()` forces into the generic pane.
- **Remove the tile stepper row entirely.** Desktop keeps left-click add,
  right-click remove, Enter/Space add, and Delete/Backspace remove. The coarse
  pointer tile-footer `+` added in W8.7 stays; it is not part of
  `.talents-tile__steppers`. The detail `−`/`+` controls stay.
- **Remove pips and visible reason paragraphs.** Keep the `aria-describedby`
  reasons, the screen-reader-only reason nodes, and the live announcement. A
  blocked action must still explain itself; it just does not consume vertical
  space.
- **Remove every badge.** This includes known-category source badges, optional
  badges, and the unlearned-category optional badge. Preserve the
  optional/campaign prose in the category header's `title` and accessible text
  instead of rendering a chip.
- **Mastery summary loses only the visible word.** Render `×1.3`; keep
  `aria-label="Mastery ×1.3"`. The menu item text is exactly
  `Invest cat point (+0.2)`.
- **The stat box is not an input.** The value under each icon is a non-editable
  styled box; otherwise clicking it would edit text instead of adding a point.
- **Stats reuse `set_stat`.** Add sends
  `{ op: "set_stat", stat, value: current + 1, field: "stats" }`; remove sends
  `current - 1`. Bounds are 1–100. Add requires `snapshot.pools.stats > 0`;
  removal requires the value to be at least 1. Removal below the imported base
  does not refund a point because the replay only counts values above the base;
  do not invent a local counter.
- **Stat detail is a separate mode.** Selecting/hovering/focusing a stat shows
  the stat detail; selecting a talent returns to talent detail. The stat detail
  shows `−` value `+` and the description, but no maximum and no talent prose.
- **Compact navigation replaces Pools with Stats.** The compact stepper becomes
  Stats / Class / Generic / Details. There is no compact pool summary row.
- **Mechanics stay frontend-only.** Group the serialized `require` strings by
  requirement label; do not add a backend field. If a token cannot be parsed,
  fall back to the existing per-level line instead of dropping information.
- **Current-level bold uses the existing level classes.** Reuse
  `span.talent-point-N` for range/cooldown/cost and add a current-raw class to
  the mechanics container. Generated requirement/effective-level values use
  `<strong>` for the current index.
- **Desktop height is viewport-driven.** Replace the `72vh` panel cap with a
  layout that fills the space below the shell header; panels keep internal
  scrolling. Acceptance is measured at 1280×720 and 1440×900.
- **Stat rail assets are committed.** Copy the six engine icons
  (`stats/strength.png`, `dexterity.png`, `constitution.png`, `magic.png`,
  `willpower.png`, `cunning.png`) into `frontend/public/images/stats/`. They are
  tracked like talent/class icons, so a frontend build still works without the
  ToME tree.

## Cards

### W9.1 — Contract revision (integration owner)

- Size: S
- Depends: —
- Parallel: no
- Write: `docs/builder-contract.md`
- Read: §Interface behavior → Category advanced controls and Advanced display
  descriptions; this document
- Do not read: frontend implementation, backend
- Output: update both sections to describe the W9 behaviour: `generic`-only
  pane split, no badges/steppers/pips/visible reasons, stat rail and stat
  detail, mastery/menu copy, compact Stats step, desktop height rule,
  requirement grouping, inline effective levels, and current-level bold for
  scaled mechanics. Add a Wave 9 change-log entry. Freeze before dispatching
  W9.2–W9.5.
- Accept: document review; no code command
- Status: **done 2026-12-09**

### W9.2 — Category grouping bug, header copy, and badges

- Size: M
- Depends: W9.1
- Parallel: no
- Write: `frontend/src/features/talents/model.ts`,
  `frontend/src/features/talents/talents-tab.tsx`,
  `frontend/src/features/talents/unlearned-categories.tsx`,
  `frontend/src/features/talents/talents.css`,
  `frontend/src/features/talents/talents-tab.test.tsx`
- Read: contract §Category advanced controls;
  `rg -n 'splitCategories|SourceBadges|talents-badge|mastery-value|talents-overflow' frontend/src/features/talents`
- Do not read: search/detail, backend, app shell
- Output:
  - `splitCategories()` uses `!category.generic` for both known and unlearned
    categories. Regression-test with the fixture's optional class categories:
    `spell/undead-drake` must appear in the Class pane, never Generic, both
    known and in the unlearned disclosure. Update the `cunning/poisons`
    expectations that relied on the old generic placement.
  - Category header shows only `×1.3`; its aria label still says
    `Mastery ×1.3`.
  - Overflow item text is exactly `Invest cat point (+0.2)`; keep the existing
    exact-mastery and reset items.
  - Remove `SourceBadges`, the known-category optional badge, and the
    unlearned-category optional badge. Move that prose to the header `title` or
    other accessible text.
  - Shrink the overflow for fine pointers (roughly 2rem trigger, 11rem menu,
    2rem menu rows). Coarse pointers keep the existing 44px targets.
  - Keep the header on one line at 1280px and 360px.
  - Remove the matching badge CSS and tests.
- Accept: `cd frontend && npm test -- --run`; `npm run build`
- Status: **done 2026-12-09**

### W9.3 — Density pass and desktop height

- Size: M
- Depends: W9.2
- Parallel: no (same files as W9.2)
- Write: `frontend/src/features/talents/talent-tile.tsx`,
  `frontend/src/features/talents/talents-tab.tsx`,
  `frontend/src/features/talents/talents.css`,
  `frontend/src/features/talents/talents-tab.test.tsx`
- Read: contract §Category advanced controls;
  `rg -n 'talents-tile__steppers|talents-level__pips|talents-level__reason|talents-group__title|talents-panel__title|72vh' frontend/src/features/talents`
- Do not read: search/detail, backend, app shell
- Output:
  - Delete the `.talents-tile__steppers` footer row. Keep the coarse-pointer
    footer `+` (`talent-add-<id>`), the tile icon button, the name button, and
    the detail level controls.
  - Delete `.talents-level__pips` and the visible `.talents-level__reason`
    paragraphs. Keep `aria-describedby`, screen-reader-only reasons, and the
    `talents-announcement` live region.
  - Delete the rendered `.talents-panel__title` (“Details”) and
    `.talents-group__title` headings (“Class categories”, “Generic
    categories”); keep the section aria labels.
  - Remove the `72vh` panel cap. On desktop the four-column grid fills the
    viewport below the shell header and each panel scrolls internally; no
    page-level blank band remains at 1280×720 or 1440×900. Preserve the compact
    single-panel layout.
  - Remove CSS that is now unreachable (steppers, pips, reasons, headings) and
    update tests that clicked steppers/pips or asserted visible reasons.
    Desktop tests should exercise the tile click and detail controls; touch
    tests keep the footer `+`.
- Accept: `cd frontend && npm test -- --run`; `npm run build`
- Status: **done 2026-12-09**

### W9.4 — Stat rail and stat detail

- Size: L
- Depends: W9.3
- Parallel: no (same tab files)
- Write: new stat module/component under `frontend/src/features/talents/`,
  `frontend/src/features/talents/talents-tab.tsx`,
  `frontend/src/features/talents/talents.css`,
  `frontend/src/features/talents/talents-tab.test.tsx`,
  `frontend/public/images/stats/{strength,dexterity,constitution,magic,willpower,cunning}.png`
- Read: `game/modules/tome/load.lua` lines 183–188;
  `game/modules/tome/dialogs/LevelupDialog.lua` stat order/icon block;
  `frontend/src/features/sheet/helpers.ts` (`statValue`, `STAT_LABELS`);
  `frontend/src/lib/assets.ts` (`staticImageUrl`); contract §Category advanced
  controls
- Do not read: backend, app shell, search/detail
- Output:
  - Remove `PoolPanel`, its `Stats & pools` title, the pool list, the compact
    pool-summary row, and their CSS. Keep `snapshot.pools` for affordability
    checks.
  - Add the six stat icons in `str, dex, con, mag, wil, cun` order. Resolve them
    with `staticImageUrl("/images/stats/<file>.png")`; do not use root-absolute
    URLs. Include hidden accessible names.
  - Each stat row: icon button, value box below, selected styling, and a
    coarse-pointer footer `+`. Read the value from the snapshot player stats
    with `doc.base.stats` as the fallback (the same rule as the sheet's
    `statValue`). Desktop left-click adds, right-click removes, Enter/Space
    adds, Delete/Backspace removes. Hover/focus selects the stat detail on
    desktop; touch tap selects and switches to Details.
  - Add/remove planning follows the bounds and pool gate above. Announce
    blocked reasons through the existing live region. Use test ids
    `stat-tile-<stat>`, `stat-value-<stat>`, `stat-add-<stat>`,
    `stat-remove-<stat>`, `stat-level-controls`, `stat-level-minus`, and
    `stat-level-plus`.
  - Stat detail shows `−` value `+` (number only, no maximum) and the stat
    description copied verbatim from `load.lua` lines 183–188. Selecting a
    talent clears the stat selection.
  - Compact stepper: replace the removed Pools step with Stats; four steps,
    no pool summary. Desktop keeps the rail as the first grid column.
  - Add tests for icon order, add/remove/blocked operations, hover/focus
    selection, touch tap-to-detail, compact Stats step, and the 1/100 bounds.
- Accept: `cd frontend && npm test -- --run`; `npm run build`
- Status: **done 2026-12-09**

### W9.5 — Game-style mechanics and current-value bold

- Size: M
- Depends: W9.1
- Parallel: yes, after W9.1; file-disjoint from W9.2–W9.4
- Write: `frontend/src/features/search/detail/talent-mechanics.tsx`,
  `frontend/src/features/search/detail/mechanics.ts`,
  `frontend/src/features/search/detail/detail.css`,
  `frontend/src/features/search/detail/talent-detail-panel.test.tsx`,
  and a mechanics helper test file if needed
- Read: contract §Advanced display descriptions;
  `backend/lua/tome_descriptions.lua` (`getTalentReqDesc`,
  `serialize_talent`); existing mechanics tests
- Do not read: talents tab, backend server, app shell
- Output:
  - Group `mechanics.require` strings by label across raw levels and render
    hyphen bullets with no `Requirements` heading:
    `- Level 8, 9, 10, 11, 12`, `- Willpower 28, 30, 32, 34, 36`.
    Parse the serialized comma-separated tokens; preserve first-seen label
    order. Fall back to the per-level line when a token is not a
    `label + number` pair (for example special prose with embedded commas).
  - Render effective levels as a plain comma-separated number list, e.g.
    `1.3, 2.6, 3.9, 5.2, 6.5`; remove the heading and the per-row
    `Level N` labels. Keep a test id per value.
  - Bold the value matching the current raw level in the effective-level list,
    grouped requirements, and scaled `range`, `cooldown`, and `cost` HTML.
    Use the existing `span.talent-point-N` markers where present; a raw level
    of 0, a missing current level, or a single value has no bold.
  - Keep sanitization for pre-rendered mechanics HTML. Do not invent formula
    text or backend fields. The detail panel is shared with Search, so the
    same formatting and bold rule apply there.
  - Update the mechanics tests for grouping, fallback, inline effective
    levels, and bold/current/no-bold cases.
- Accept: `cd frontend && npm test -- --run`; `npm run build`
- Status: **done 2026-12-09**

### W9.6 — Wave 9 QA gate

- Size: S
- Depends: W9.2, W9.3, W9.4, W9.5
- Parallel: no
- Write: `docs/builder-tasks.md` close-out, `docs/builder-perf.md`,
  affected `frontend/e2e/*.spec.ts`
- Read: contract §Category advanced controls, §Advanced display descriptions;
  `docs/builder-perf.md`
- Output:
  - Full unit/e2e/build pass.
  - Screenshots at 1280×720 and 360×640:
    `/tmp/opencode/w9-talents-desktop.png`,
    `/tmp/opencode/w9-talents-mobile.png`,
    `/tmp/opencode/w9-talents-stat-detail.png`,
    `/tmp/opencode/w9-mechanics.png`.
  - Verify on the reported character shape: `spell/undead-drake` is under
    Class; optional class categories follow `generic`; no badges, steppers,
    pips, panel/group titles, or pool panel remain; mastery shows `×1.3`;
    the menu says `Invest cat point (+0.2)`; desktop fills the viewport; stat
    add/remove works on desktop and touch; requirements/effective levels and
    current-value bold match the game style.
  - Update the perf doc request budget for the six stat icons and the new
    interaction counts. Check for dead CSS.
  - Deploy with `scripts/sync-vps.sh` after merge, and record the last two
    output lines.
- Accept: `cd frontend && npm test -- --run`; `npm run test:e2e`;
  `npm run build`; `scripts/sync-vps.sh`
- Status: **done 2026-12-09**; 519 unit tests, 104 e2e passed / 6
  project-skipped, build pass. See `docs/builder-tasks.md` for the deploy
  result.

### W9.7 — QA polish (conditional)

- Size: S
- Depends: W9.6
- Parallel: no
- Write: only the files with confirmed QA findings
- Read: QA screenshots and findings
- Output: fix visual/behaviour defects found by W9.6 without changing the
  frozen contract. Dispatch only if W9.6 reports actionable findings.
- Accept: `cd frontend && npm test -- --run`; `npm run test:e2e`;
  `npm run build`
- Status: **not needed**; W9.6 found no actionable visual or behavioural
  defects.

## Order

1. W9.1 contract freeze.
2. W9.2, then W9.3, then W9.4 on one serial worktree chain. They share
   `talents-tab.tsx`, `talents.css`, and the Talents tests.
3. W9.5 can run in parallel with W9.2 after W9.1; it owns only the search/detail
   mechanics files.
4. W9.6 after W9.2–W9.5 merge.
5. W9.7 only if QA finds defects; then re-run W9.6 acceptance and deploy.

## Acceptance summary

- Class/generic panes are driven by `generic`; `spell/undead-drake` is Class.
- Talents chrome is reduced to the grid, category name, mastery `×N`, and the
  compact overflow menu. No badges, steppers, pips, visible reasons, or panel/
  group headings.
- Desktop uses the viewport below the shell header; mobile keeps the four-step
  Stats / Class / Generic / Details flow with no pool summary.
- The stat rail replaces Stats & pools, uses the six game icons, edits through
  `set_stat`, and shows `−` value `+` plus the load.lua description.
- Requirements render as grouped hyphen lines; effective levels render as a
  plain number list; the current level is bold in every scaled value.
- Unit tests, e2e tests, and the production build pass, and the VPS sync
  succeeds.

## Risks and follow-ups

- `require` is still a display string array, so grouping is a frontend parse.
  Test special prose and keep the per-level fallback. A future backend field
  could make this structural.
- Stat icons are copied engine assets. Treat them like the existing tracked
  talent/class icons; a follow-up can add `stats` to `scripts/sync-images.py`
  if the set ever needs regeneration.
- Removing steppers changes the concrete desktop control path. Keep the
  accessibility reasons and live announcements so blocked actions are still
  explained, and update tests rather than leaving hidden controls in the DOM.
- `talents-tile__note` protection/warning text was not named for removal; keep
  it unless QA shows it breaks the density goal.
