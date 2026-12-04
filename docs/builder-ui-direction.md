# Builder UI direction

Status: proposed (W6B.8, 2026-12-03). Documentation only; no implementation in
Wave 6B.

This document is the visual direction for the builder after the Wave 6B
interaction cleanup. It describes the current surfaces, the in-game screens they
answer to, a token-based visual system, the first three screens to restyle, and
the follow-up cards that would implement the work. The contract remains
authoritative for shapes, copy, and behaviour; this document does not widen it.

## Goals and non-goals

Goals:

- Make the builder read as a character tool for ToME, not a generic web form.
- Use the in-game information hierarchy: framed panels, compact stat rows,
  carved section headers, gold as an accent rather than a background wash.
- Keep every existing route, tab, keyboard path, and accessible name.
- Give agents a repeatable way to restyle one surface at a time without
  inventing tokens, changing contract shapes, or fighting shared CSS.

Non-goals:

- Pixel-for-pixel reproduction of the ToME client.
- Copying engine texture assets, fonts, or window skins into `frontend/`.
- New routes, panels, tabs, or character data.
- Changing interaction semantics owned by Wave 6B cards (import landing, row
  loading, preset replace, Adept, category overflow).
- A light theme. The builder is dark-first, matching the game's default UI.

## Surface inventory and in-game mapping

The current shell is a top header plus five routes, with a fixed bottom tab bar
below 760px. The visual mapping below is about structure and emphasis, not a
literal asset copy.

| Builder surface | Current route / anchors | Current structure | In-game analogue | Direction |
| --- | --- | --- | --- | --- |
| App shell | `frontend/src/app/shell.tsx`; `.shell`, `.shell__header`, `.shell__nav`, `.shell__controls`, `.bottom-tabs` | Brand, horizontal nav, character chip, gear, main, mobile tabs | Game frame: top menu bar and bottom hotkey bar | Brass-edged top bar; character chip becomes a portrait/identity slot; mobile bottom tabs read as a hotkey bar, not a second web nav |
| Character | `#/character`; `frontend/src/app/screens/character.tsx`; `.character-screen`, `.character-screen__tabs`, `.character-screen__panel` | Current-character summary, Create/Import/Saved tabs | Birther plus load-character screen | One framed character room: identity header first, carved tabs, then the active panel. Create follows the Birther column rhythm |
| Create | `frontend/src/features/character/create`; `.character-create`, `.character-create__group`, `.character-create__choices` | Single long form with descriptor groups | Birther descriptor columns and starting summary | Wide: descriptor columns on the left, preview/summary on the right. Narrow: stacked groups. Keep native form semantics |
| Import | `frontend/src/features/character/import`; `.character-import`, `.character-import__section`, `.character-import__entry` | Username form, listing, row action, vault button | Character archive / Birther identity panel | Archive panel with a fixed lookup strip; rows become ledger strips with left status edge, doll/identity slot, and a separate vault control |
| Saved | `frontend/src/features/character/saved`; `.saved-characters`, `.saved-characters__entry` | Local saved list with row actions | Load-character dialog | Same row grammar as Import, with a local/saved badge and actions at the right edge |
| Search | `#/search`, `#/talent/<id>`, `#/search/category/<path>`; `.search-screen`, `.browse`, `.results`, `.talent-detail` | Browse tree or fuzzy results beside a detail panel | In-game talent browser and talent tooltip | Browse is a ledger; detail is a framed codex page. Remove card-inside-card nesting; keep the existing two-pane/compact split |
| Sheet | `#/sheet`; `.sheet`, `.sheet__tabs`, `.sheet-section` | Five subtabs and stacked section panels | `CharacterSheet` General/Attack/Defense/Talents/Equipment | The closest match to the game: dense framed sheet, tab strip, tabular values, inline bars |
| Talents | `#/talents`; `.talents`, `.talents__stepper`, `.talents__grid`, `.talents__panel` | Four-column board with pools, class, generic, detail | In-game talent screen / level-up screen | Category columns as talent-tree panels; rows compact; presets stay separate from character mode |
| Prodigies | `#/prodigies`; `.prodigies`, `.prodigies__group`, `.prodigies__row` | Grouped rows and permanent-actions entry | Prodigy selection dialog | Selection list with requirement line, slot/point summary, gold inset for known rows |
| Permanent actions | `PermanentActionsDialog`; `.modal`, `.permanent-actions` | Modal grouped by action kind | Use/quest/antimagic confirmation dialog | Framed modal, warning/danger tone only on irreversible actions, summary before confirm |
| Settings | gear; `.modal`, `.options` | Modal settings form | Game options dialog | Framed modal with grouped fields; do not turn options into a route |
| Presets | `CharacterChip`, `preset-selector`, Search preset context | Preset rows in the character menu and preset-only Search | Character/difficulty selection screen | Tier icon, preset name, explicit “Start from this preset”; un-started preset never looks like a saved character |
| Feedback | `.screen__status`, `.screen__error`, toasts, warnings | Inline blocks and toast host | Game log lines and tooltips | Keep inline; use a left rule and short text. Do not add modal interruptions for warnings |

Engine reference targets, read-only during design: the Birther
(`game/modules/tome/dialogs/Birther.lua`), the character sheet
(`game/modules/tome/dialogs/CharacterSheet.lua`), and the game frame
(`game/modules/tome/class/Game.lua`) with the talent/prodigy dialogs it opens.
Capture reference screenshots in the implementation card; do not copy assets.

## Visual system

### Frame and panels

Three layers, always in this order:

1. **App field**: `--color-bg` (`#0d1015`). Flat, no texture image.
2. **Frame**: `--color-bg-raised` (`#141a22`) with a 1px dark outer edge and a
   1px warm inner highlight. Frames carry screen-level content, not individual
   list rows.
3. **Panel**: `--color-surface` (`#1a222c`) for content, `--color-bg-sunken`
   (`#090b0f`) for wells, lists, inputs, and icon beds.

The frame is CSS, not a bitmap. A frame uses:

```css
border: var(--frame-border-width) solid var(--color-frame-edge);
border-radius: var(--radius-sm);
box-shadow:
  inset 0 0 0 var(--frame-inner-border) var(--color-frame-highlight-soft),
  var(--shadow-md);
```

The top/left edge reads warmer than the bottom/right edge. Do not add corner
images, nine-slice assets, or glassmorphism. Panels inside a frame use a single
1px `--color-border` rule and `--radius-md` at most; avoid panels inside panels
unless the inner element is a well (sunken background) or a table.

Proposed token additions, frozen by the first follow-up card, not this one:

| Token | Value | Use |
| --- | --- | --- |
| `--color-frame` | `#2b2419` | Frame chrome background where a frame needs its own fill |
| `--color-frame-edge` | `#6e5a35` | Outer 1px brass edge |
| `--color-frame-highlight` | `#b99a58` | Strong brass detail; selected frame edge |
| `--color-frame-highlight-soft` | `#6f5c35` | Inner 1px highlight |
| `--color-panel-inset` | `#0b0d10` | Inset well behind framed content |
| `--frame-border-width` | `1px` | Outer frame edge |
| `--frame-inner-border` | `1px` | Inner highlight |
| `--frame-gap` | `var(--space-3)` | Space between frame edge and body |
| `--icon-size-sm` | `1.5rem` | Row and inline icons |
| `--icon-size-md` | `2.5rem` | Detail and identity icons |
| `--icon-size-lg` | `4rem` | Character/preview portrait slot |

Everything else comes from `frontend/src/styles/tokens.css`. Feature CSS must
not hard-code hex, `rgb()`, gradients, or shadows when a token exists. New
tokens are integration-owner work because `tokens.css` is shared.

### Typography

Keep `--font-sans` (Inter/system stack) and `--font-mono` (JetBrains Mono/system
mono). Do not add a webfont; the in-game look comes from framing and hierarchy,
not a font swap.

| Role | Token | Notes |
| --- | --- | --- |
| Screen title | `--text-xl` (1.5rem), weight 700 | One per route; gold `--color-accent-strong` |
| Section title | `--text-lg` (1.25rem), weight 600 | Panel and tab-section headings |
| Panel title | `--text-md` (1rem), weight 600 | Small framed groups |
| Body | `--text-sm` to `--text-md` | Prose in detail panels; never below 0.875rem for primary content |
| Labels | `--text-xs`, uppercase, `letter-spacing: 0.08em` | Form legends, stat labels, table headers |
| Metadata | `--text-xs`, `--color-text-faint` | IDs, timestamps, source lines |
| Numeric data | `--text-sm`, `font-variant-numeric: tabular-nums` | Stats, levels, points, mastery |

Line length: prose max 60ch (already used by `.talent-detail__description`);
metadata and tables can run wider. Do not set fixed heights on text panels.

### Spacing and density

Use the 4px scale already in `tokens.css`:

- Frame body: `var(--space-4)` (16px); compact frame strip: `var(--space-3)`.
- Gap between frame sections: `var(--space-4)`; between rows: `var(--space-1)`
  to `var(--space-2)`.
- Row padding: `var(--space-2) var(--space-3)`; table cell padding uses the
  same rhythm.
- Form groups: `var(--space-3)` gap, fields aligned on a shared label column
  where practical.
- Desktop content width: existing `--content-max` (96rem); the Sheet and
  Talents boards can use `screen--wide`.
- Responsive split at the existing 900px and 760px breakpoints. Do not add a
  third breakpoint unless a card proves it is needed.

Density target: the Sheet should fit its five tabs without horizontal scroll at
1024px; Talents should not become a whole-page scroll on desktop because each
board panel scrolls internally (existing `max-height: 72vh` behaviour).

### Colour semantics

- `--color-accent` / `--color-accent-strong`: frame edges, active tab underline,
  selected row inset, primary button. Gold is not body text.
- `--color-link`: real links only. Do not use it for labels.
- `--color-text`: primary values and names.
- `--color-text-muted`: supporting copy, hints, secondary metadata.
- `--color-text-faint`: labels, IDs, disabled detail.
- `--color-danger`, `--color-success`, `--color-warning`: state only, normally as
  a left border, badge, or short text; never as a full-panel background.
- Talent point colours (`--color-point-1` … `--color-point-5`) remain owned by
  the renderer output; frame CSS must not recolor description spans.

Contrast: body text at least 4.5:1 against its panel; large text and icons at
least 3:1. Gold on dark is an accent, not a guarantee; verify with the checklist.

### Icons and images

- Talent icons, class icons, and doll layers keep their aspect ratio and use
  `image-rendering: pixelated` because the source art is pixel art.
- Talent/class icon slots are square, `--color-bg-sunken` beds with a 1px
  `--color-border` frame. Detail icon: `--icon-size-md`; identity/class icon:
  `--icon-size-md`; inline row icon: `--icon-size-sm`; preview doll:
  `--icon-size-lg` plus a panel well.
- A missing image falls back once to a neutral glyph or the first letter; never
  render a broken-image icon and never flash between two URLs.
- The character identity slot uses the class icon per the contract, not a doll
  or vault avatar. Dolls stay in Import and preview surfaces.
- Icons are decorative when the adjacent text names the same thing; then they
  are `aria-hidden`. Standalone icon buttons keep an accessible label.

### Motion and focus

- Keep the existing focus ring (`--focus-ring-width`, `--focus-ring-offset`,
  `--focus-ring-color`) on every interactive element.
- Transitions: 120ms or less, colour/border only. Respect
  `prefers-reduced-motion`.
- Hover may lift a row by changing background and edge colour, not by scaling or
  translating layout. Selected rows use a 3px inset gold edge (the
  `.prodigies__row[data-known]` pattern) rather than a full gold fill.
- Disabled controls keep a visible text label and a short reason; do not rely on
  opacity alone.

### What not to do

- No raw hex in feature CSS, no inline styles for theme values.
- No engine texture downloads, no new image requests, no new font requests.
- No glass blur, neon glow, giant rounded cards, or every-row drop shadows.
- No fixed panel heights that clip translated text or zoomed text.
- No hiding information that the game shows in the same context: level, class,
  points, mastery, requirements, and state stay visible at rest.

## First three screens to restyle

### 1. Character (Create / Import / Saved)

Why first: after W6B.3 it is the landing route, it carries the unified identity
from W6B.2, and it is the closest builder analogue to the Birther. It also
establishes the frame, tab, row, and form primitives that the rest of the app
reuses.

Scope for this screen:

- Identity header: class icon, name, `Level n · Race Class`, source actions.
- Tabs: Create / Import / Saved styled as carved tabs with the existing
  2px active underline, not pills.
- Create: descriptor groups in a readable grid; preview/summary well on the
  right at wide widths.
- Import: lookup strip plus archive rows; row body loads, right-edge “Go to
  vault” stays separate (W6B.3).
- Saved: same row grammar with local badge and actions.
- Preset-only state: tier icon and “<Tier> preset”, with “Start from this
  preset”; no fake character name.

Acceptance: W6B.2/W6B.3 behaviour intact; unit tests plus build; before/after
screenshots at 1440, 1024, and 390 widths.

### 2. Sheet

Why second: it is the densest and most directly mapped surface
(`CharacterSheet` tabs). Once its stat rows, bars, tables, and tab strip are
solved, Talents and Prodigies can reuse them instead of inventing another card
style.

Scope for this screen:

- Frame the sheet as one object, not a stack of unrelated cards.
- Keep tabs General / Attack / Defense / Talents / Equipment, with the existing
  keyboard model.
- Use tabular numbers, aligned labels, thin separators, and bars with a single
  accent fill.
- Mark manual derived overrides clearly (W6B.5b behaviour) without turning them
  into a different visual language.
- Keep warnings and “unknown” values legible; do not render fake zeros.

Acceptance: sheet tests and build; no horizontal scroll at 1024px; all values
readable at 200% zoom; screenshot pairs for all five tabs.

### 3. Talents

Why third: it inherits the frame and sheet vocabulary, but has the most
interactive surface (category actions, overflow menu, steppers, detail). Doing
it after Character and Sheet keeps the W6B.6 overflow work from being restyled
twice.

Scope for this screen:

- Four panel columns (pools, class, generic, detail) styled as talent-tree
  panels with internal scrolling.
- Category headers: name, mastery summary, Learn/Forget at rest; advanced
  controls remain behind the W6B.6 three-dot menu.
- Talent rows: icon, name, level, effective level, stepper; one row height.
- Detail: a compact codex panel, not a second page.
- Initial talent description renders without a click (W6B.6).

Acceptance: talents tests and build; keyboard category menu still works; no
description flash; screenshots at 1440 and 1024.

Search follows these three. It benefits from the same list/detail grammar, but it
is already structurally closest to the game and is the least risky to defer.
Prodigies and Settings reuse rows and modal frames after Talents.

## Agent-friendly workflow

### Reference set

Do not commit a giant screenshot library. Each visual card produces a small,
fixed reference set and attaches it to the review:

| Reference | Viewport | State |
| --- | --- | --- |
| Character import | 1440×900 | Import tab, one loaded listing, one row hovered/focused |
| Character create | 1440×900 and 390×844 | A valid race/class, preset values visible |
| Character saved | 1024×768 | Two saved rows plus actions |
| Sheet general | 1440×900 | Loaded Late fixture, warnings visible |
| Sheet combat | 1024×768 | Attack and Defense tabs |
| Talents | 1440×900 | A known category expanded, overflow menu closed and open |
| Search | 1440×900 | Browse with one category expanded and a talent detail open |
| Shell mobile | 390×844 | Header, character chip, bottom tabs |

Rules:

- Use the committed fixtures and a fixed character; never capture live vault or
  backend data for the canonical set.
- Capture before and after from the same route, viewport, theme, and data state.
- Store the command used with the PR description; if a card adds a repeatable
  capture spec, it belongs to that card's write list.
- The token file and this document are the source of truth; a screenshot that
  disagrees with the tokens is a bug in the screenshot state, not a new style.

### Token and CSS ownership

- `frontend/src/styles/tokens.css` and `frontend/src/styles/global.css` are
  integration-owner files. A feature card may consume tokens, never add them.
- New shared primitives (frame, panel, stat row, icon frame) live under
  `frontend/src/components/frame/` and `frontend/src/styles/frame.css`, both
  integration-owner during the first card. After that, feature cards may compose
  them but not fork them.
- Feature CSS owns only its feature prefix (`character-*`, `sheet-*`,
  `talents-*`, `browse-*`, `results-*`, `talent-detail-*`, `prodigies-*`,
  `options-*`). Do not edit the shell, shared components, or another feature's
  CSS.
- Class names are part of the review surface. Renaming a class that another
  feature selects is a shared-file change; propose it in `docs/builder-tasks.md`
  first.

### Component ownership

| Area | Owner |
| --- | --- |
| Shell, router, shared types, global tokens | Integration owner |
| Frame/panel/icon primitives | Integration owner for the first card, then read-only to features |
| Character identity and character surfaces | Character feature card |
| Sheet panels | Sheet feature card |
| Talents board | Talents feature card |
| Search browse/results/detail | Search feature card |
| Prodigies and permanent actions | Prodigies feature card |
| Options modal | Integration owner (shared shell) |
| Visual QA and screenshot spec | QA card, after the feature cards |

### Before/after acceptance for a visual card

1. `cd frontend && npm test -- --run <owned paths>` passes.
2. `cd frontend && npm run build` passes.
3. `git diff --name-only` contains only the card's Write list.
4. The before/after screenshots use the same viewport and fixture state.
5. The card's interaction acceptance from Wave 6B still passes (where
   applicable).
6. No raw hex, `rgb()`, gradient, or shadow literals in the card's feature CSS
   unless the card is explicitly a token card.
7. No new network request, image asset, font, or dependency.

### Review checklist

Copy this into the review comment and answer each line:

- [ ] Frame/panel hierarchy matches this document; no card-inside-card.
- [ ] Screen title, section titles, labels, and metadata use the type roles.
- [ ] Values are tabular and aligned; no mixed font sizes in one row.
- [ ] Gold is an accent, not a background wash or body text colour.
- [ ] State colours appear as edge/badge/text, not full panels.
- [ ] Talent/class/doll icons are stable, square, and pixelated; no broken image.
- [ ] Identity uses the class icon; no doll in the identity slot.
- [ ] Focus ring is visible on every control; order is logical.
- [ ] Keyboard paths unchanged: tabs, overflow menu, import row, vault button.
- [ ] Touch targets at least `--tap-target`; no hover-only action.
- [ ] 320px, 390px, 760px, 900px, 1024px, and 1440px widths have no horizontal
      scroll or clipped text.
- [ ] 200% zoom keeps all controls reachable.
- [ ] Reduced motion and forced-colours modes are usable.
- [ ] Contrast: body ≥ 4.5:1, large text/icons ≥ 3:1.
- [ ] No raw theme literals in feature CSS; only approved tokens.
- [ ] No contract, fixture, endpoint, or interaction change.
- [ ] `git diff --name-only` matches the card's Write list.
- [ ] Deviations are recorded in the handoff.

## Sequenced follow-up cards (not in Wave 6B)

These are proposed for the next wave; do not implement them under W6B.8.

### W6V.1 — Frame primitives and token freeze

- Depends: W6B.9 closed.
- Write: `frontend/src/styles/tokens.css`,
  `frontend/src/styles/frame.css` (new), `frontend/src/styles/global.css`,
  `frontend/src/components/frame/**` (new), matching tests.
- Output: the tokens in this document; `.tome-frame`, `.tome-panel`,
  `.tome-panel__header`, `.tome-well`, `.tome-icon-frame`, `.tome-stat-row`;
  no feature consumes them yet.
- Accept: `cd frontend && npm test -- --run src/components/frame`;
  `npm run build`; token audit finds no raw hex outside `tokens.css`; no
  visual change to existing screens.

### W6V.2 — Character surfaces

- Depends: W6V.1, W6B.2, W6B.3.
- Write: `frontend/src/app/screens/character.tsx`,
  `frontend/src/features/character/**/*.css`,
  `frontend/src/features/character/identity/**`, matching tests.
- Output: framed character room, identity header, carved tabs, Birther-style
  create layout, import/saved ledger rows.
- Accept: character tests; `npm run build`; screenshot matrix for Character
  create/import/saved; W6B import-row and identity tests still pass.

### W6V.3 — Sheet

- Depends: W6V.1.
- Write: `frontend/src/features/sheet/**`, `frontend/src/app/screens/sheet.tsx`,
  matching tests.
- Output: framed sheet, tab strip, stat rows, bars, tables, warnings.
- Accept: sheet tests; `npm run build`; no horizontal scroll at 1024px; five-tab
  screenshot set.

### W6V.4 — Talents

- Depends: W6V.1, W6B.6.
- Write: `frontend/src/features/talents/**`,
  `frontend/src/app/screens/talents.tsx`, matching tests.
- Output: talent-tree panels, category rows, compact talent rows, detail panel;
  overflow menu presentation only.
- Accept: talents tests; `npm run build`; overflow keyboard test still passes;
  no description flash.

### W6V.5 — Search

- Depends: W6V.1.
- Write: `frontend/src/app/screens/search.tsx`,
  `frontend/src/features/search/browse/category-browser.tsx`,
  `frontend/src/features/search/results/results-list.tsx`,
  `frontend/src/features/search/detail/talent-detail-panel.tsx`,
  `frontend/src/features/search/**/*.css`, matching tests.
- Output: browse ledger, results list, framed detail/codex, filter strip.
- Accept: search tests; `npm run build`; two-pane and compact screenshots; icon
  consistency test from W6B.7 still passes.

### W6V.6 — Prodigies and permanent actions

- Depends: W6V.1.
- Write: `frontend/src/features/prodigies/**`,
  `frontend/src/features/actions/**`,
  `frontend/src/app/screens/prodigies.tsx`, matching tests.
- Output: selection rows, slot/point summary, warning surfaces, framed action
  dialog with an explicit confirmation summary.
- Accept: prodigy/action tests; `npm run build`; irreversible actions still
  require confirmation.

### W6V.7 — Shell, options, and mobile hotkey bar

- Depends: W6V.1.
- Write: `frontend/src/styles/shell.css`, `frontend/src/styles/components.css`,
  `frontend/src/app/shell.tsx`, `frontend/src/components/bottom-tabs.tsx`,
  `frontend/src/components/character-chip.tsx`,
  `frontend/src/components/options-modal.tsx`, `frontend/src/components/modal.tsx`,
  `frontend/src/components/preset-selector.tsx`, matching tests.
- Output: brass top bar, character chip as identity slot, bottom tabs as a
  hotkey bar, framed options modal; no route changes.
- Accept: shell/options tests; `npm run build`; all five routes and the gear
  remain keyboard reachable; mobile screenshot set.

### W6V.8 — Visual QA and accessibility close-out

- Depends: W6V.2–W6V.7.
- Write: `frontend/e2e/visual.spec.ts` (new),
  `frontend/e2e/support.ts` only if a helper is needed,
  `docs/builder-ui-direction.md` status, `docs/builder-perf.md` if request or
  bundle budgets change.
- Output: route screenshot checks, focus-order checks, contrast/target checks,
  final reference set and known deviations.
- Accept: `cd frontend && npm test -- --run`; `npm run test:e2e`;
  `npm run build`; checklist completed for every restyled surface.

Dispatch order: W6V.1, then W6V.2/W6V.3 in parallel, then W6V.4/W6V.5/W6V.6,
then W6V.7, then W6V.8. Feature cards must not edit shared tokens or shell files;
W6V.1 and W6V.7 are integration-owner cards.

## Chosen defaults (no blocking product question)

These are defaults, not guesses about game data. If the integration owner wants
a different call, change it here before W6V.1 starts.

- **Interpret, do not copy.** The builder borrows hierarchy and palette, not
  engine textures, fonts, or window frames. Copying GPL engine art/font assets
  into the frontend is out of scope and would need a licensing decision.
- **Dark-only.** No light theme in this wave; the game's default UI is dark and
  a half-finished light theme would double the review surface.
- **Keep the current navigation.** Top nav on desktop and bottom tabs on mobile
  stay; no new persistent sidebar or in-game-style permanent minimap.
- **Keep Inter.** No new webfont; use weight, spacing, rules, and framing for the
  game feel.
- **No raytraced/parchment bitmap skin.** Frames are CSS borders, inset
  highlights, and token colours so they scale and remain accessible.
- **Identity uses the class icon.** Consistent with the contract; dolls remain
  available in Import and preview, not the header.
- **Import is the landing route.** This follows W6B.1/W6B.3; Search stays one
  click away and direct links keep working.
- **One frame per screen, panels inside.** Avoid nested cards; use a well or a
  table for secondary grouping.
- **Density with a floor.** Primary content stays at least `--text-sm`; labels
  can be `--text-xs`. Do not shrink text to fit the frame.
- **No visual change to interaction semantics.** Adept, preset replace, category
  overflow, import row/vault split, and derived-stat handling remain owned by
  the Wave 6B cards.

If a later card needs a genuinely different product choice (for example a
persistent paper-doll panel or a light theme), record the question in
`docs/builder-tasks.md` and wait for the integration owner; do not add it under
this direction.
