# Character builder: implementation plan

Status: active; Wave 0 implementation started.

This document consolidates the earlier discussion notes and the answered
question list; there is no separate step-2 file. Interface contract:
[`builder-contract.md`](builder-contract.md).
Parallel task board: [`builder-tasks.md`](builder-tasks.md).
Generated game statistics: [`interesting-statistics.md`](interesting-statistics.md).

This plan targets ToME 1.7.6 plus the installed DLC, supports the two main
story campaigns (Maj'Eyal and Orcs), and keeps engine version + DLC identity in
every saved character and cache key.

## 1. Goal

Replace `frontend/` with a web builder that:

- opens as a fast, tometips-style talent search;
- optionally holds a full character context;
- mirrors the in-game sheet and talent screen where recognition helps;
- works on desktop and mobile;
- stores characters locally in the browser, with no account system;
- keeps the lookup path fast even when no backend is reachable.

The default visit is Import (Wave 6B). Search and preset lookup stay one click
away, keep working without a character, and must not slow down normal
searching.

## 2. Scope

### v1

- Search with Browse and Results, one click from the Import landing route.
- Preset mode: early/mid/late, each with and without Adept, served from
  statically cacheable bundles.
- Preset-only cached operation when the backend is down, using normal HTTP
  caching. No service worker.
- Character create/import:
  - random non-Adventurer, non-Wanderer race/class combination pre-selected;
  - reroll combo and name using the game's name data;
  - te4 username listing and vault-link import.
- Character sheet with in-game subtabs.
- Talents tab with class/generic/optional categories and a detail panel.
- Prodigies tab, including Adept, Christmas, and Writhing Ring.
- Permanent actions dialog for Heart, corrupted Heart, Wyrm Bile, elixirs,
  Antimagic, Antimagic Adept, and the four Orbs of Command.
- IndexedDB saved characters and autosaved drafts, keyed by UUID.
- Campaigns: Maj'Eyal and Orcs. Default Maj'Eyal / Insane / Roguelike.
- Hash deep links for search, category, talent, character, sheet, talents,
  prodigies.
- Keyboard-friendly structure; full keyboard editing after the MVP.
- Gentle, non-blocking warnings for unmet prerequisites and builder-only
  states.
- Basic solidifying of API to make sure all inputs (especially player/character
  names) are safe.

### Out of scope for v1

- Item, object, NPC, and `other/*` talents in search.
- Equipment, inscriptions, inventory, and loadouts, except static carrier
  stats for the four Orbs of Command.
- Item/fixedart cards.
- DLC on/off toggles.
- Infinite Dungeon, Arena, and levels above 50.
- “Ignore campaign restrictions” (parked as a TODO).
- Exact leftover-point recovery for imported vault characters.
- Full escort-reward and Worldly Knowledge flows.
- Possessor body copying; only the Possessor's own class talents.
- Accounts, server-side saves, cross-device sync.
- Service worker / offline app shell.
- Non-English UI and descriptions.
- Wiki clarification notes.
- Random artifact generation.
- Exporting a playable ToME save.
- Screen-reader-grade support (design for it, do not claim it in v1).

## 3. Resolved decisions

| Area | Decision |
| --- | --- |
| Framework | React + Vite + TypeScript. |
| Old UI | Replaced: `frontend/` is the builder. The PoC fallback (`frontend-legacy/`) was removed during cleanup. |
| Top-level destinations | Search, Character, Sheet, Talents, Prodigies. Options behind a gear. |
| Default mode | Import landing route; Search one click away, presets usable without a character. |
| Presets | Early level 10 / 10 stats; Mid level 25 / 50 stats; Late level 50 / 100 stats. Luck 50. |
| Preset Adept | With no character, Adept switches between the normal and Adept preset values and does not create a character. |
| Starting from a preset | The first non-Adept edit, or “Start from this preset”, creates a character with the preset values; default sandbox race/class is Cornac Adventurer. Show a gentle “custom presets may be slower” note. |
| New character | Random non-Adventurer, non-Wanderer race/class combination, random name; reroll button. |
| Campaigns | Maj'Eyal and Orcs only. Default Maj'Eyal / Insane / Roguelike. |
| Unlocks | Ignore race/class/category unlock state; show everything. |
| Available search | Known talents + class/race trees + optional trees learnable in this campaign through escort, quest, prodigy, trainer, or similar. Unknown trees included. |
| Prodigies in search | Excluded from normal talent search; their granted trees/talents can appear as optional availability. |
| Pools | Builder-owned fake pools; may go negative; red when negative; manual override with reset. |
| Stats | Edit `stats` by default; `inc_stats` advanced. Luck 50. |
| Derived values | User-overridable with a visible indicator and per-field reset. |
| Level | No level-down UI. |
| Prodigy points | Derived at levels 25 and 42. |
| Adept | Real prodigy with normal point cost in character mode; with no character, switches preset values. |
| Christmas | A checkbox that adds one fake prodigy point. No label, no event research in v1. |
| Writhing Ring | Separate ring-granted prodigy slot, not an extra point. |
| Antimagic | A permanent-action button, not a search checkbox. Full Zigur package. |
| Permanent actions | One-way in the UI. Any action first auto-saves a draft. Elixirs are treated as permanent for now. |
| Category mastery | One `+0.2` purchase per category like the level-up dialog; advanced exact-mastery input. |
| Learn semantics | Dev-console-like; fake points may go negative; prerequisites warn but do not block. |
| Warnings | Gentle: slight colour change or log line, never a blocking modal. |
| Search | Typo-tolerant names/IDs/category names; group matches only when the category has at most 8 matching members. |
| Browse | Available categories by default; “show all” toggle. |
| Item/other talents | Hidden in v1; later option. |
| Possessor | Own class talents only. |
| Persistence | IndexedDB for characters/drafts; `localStorage` for preferences; UUID keys. |
| Offline | No service worker. Preset-only cached operation via HTTP cache and static preset bundles. |
| Sharing | Hash deep links only. |
| Browser | Evergreen Chrome/Edge/Firefox/Safari, roughly the last two years; Safari 17+/iOS 17+ baseline. |
| Keyboard | Design navigation now; full editing after MVP. |
| DLC toggles | Deferred. |
| Infinite Dungeon | Deferred. |
| Mastery stats | Collect in `docs/interesting-statistics.md`; low priority. |

## 4. Architecture

### 4.1 Stack

React + Vite + TypeScript.

- React Router in hash mode.
- Zustand for app/search/character state.
- TanStack Query for server data.
- Dexie for IndexedDB.
- Fuse.js or a small custom index in a Web Worker.
- TanStack Virtual for long lists.
- Radix primitives for dialogs/menus/tabs; custom CSS for the ToME look.
- Vitest + Testing Library; Playwright for flows.

SvelteKit is the main alternative if the team prefers less boilerplate. A
build-free app is not a good fit for this much state.

### 4.2 Three modes

```text
preset ──(Adept toggle)──> preset + adept bundle
   │
   └──(first non-Adept edit)──> character ──> saved / draft
                                      │
                                      └──(back to preset)──> autosave draft
```

**Preset mode**

- `preset: early | mid | late`, `adept: boolean`.
- No character document.
- Renders from static preset bundles.
- With no character, Adept switches between the normal and Adept preset values.
- “Start from this preset”, or changing any other value, starts a character from
  the preset values and switches to character mode.

**Character mode**

- A `CharacterDoc` exists.
- All rendering uses a snapshot from the engine.
- Search defaults to “available”.
- A character chip, draft indicator, and one-press return to preset are
  visible.

**Saved/draft mode**

- Same as character mode, with persistence and autosave.

Preset materialisation defaults to Cornac Adventurer as a neutral sandbox
unless the user has already chosen a race/class. The UI must make it obvious
that the character is now custom and that searches may be slower than the
cached presets.

**Interface naming (Wave 6B).** User-facing text says “preset”, never “preset
template”, “materialise”, or “cached bundle”. A selected preset shows the shared
character header (preset name and icon, level, Cornac Adventurer default) with a
“Start from this preset” action; it is not a character until started. The copy
glossary and identity shape are in
[`builder-contract.md`](builder-contract.md#interface-copy).

### 4.3 Character document and snapshot

The full schema is in [`builder-contract.md`](builder-contract.md).

- The browser owns a versioned `CharacterDoc` with `base` state and an ordered
  `ops` log.
- `POST /builder/snapshot` replays the document into a temporary engine actor
  and returns raw `player`, `derived`, known talents/categories, effective
  levels, pools, prodigy slots, permanent items, and warnings.
- Render-only overrides (exact effective TL, exact mastery, derived values)
  are separate from engine state.
- Random results such as Wyrm Bile store their roll in the op.
- Imported vault state is stored in `base`; later user actions are ops.

Why engine-owned: `on_learn` side effects, passive talent effects, derived
formulas, and “what is actually known” cannot be reproduced reliably in
TypeScript.

### 4.4 Preset bundles and backend-down mode

There are six preset contexts: `early|mid|late` × `adept: false|true`.

- `GET /builder/presets/{context}/index.json?v=<engineKey>` lists categories.
- `GET /builder/presets/{context}/category/{categoryId}.json?v=<engineKey>`
  returns rendered talents for one category.
- URLs are versioned by engine + DLC hash and served with long-lived immutable
  cache headers.
- The catalog and fuzzy index are also immutable per version.
- The client loads the index once, then category bundles on demand.
- Wave 6A ships the catalog and the Late/Late-Adept indexes and category bundles
  as committed static files under `frontend/public/builder-data/`, preferred
  over backend endpoints in every environment. Early/Mid use backend endpoints
  while healthy; their static bundles are deferred to a later wave.
- With the backend down, Late/Late-Adept search/browse works from static data.
  Early/Mid are unavailable with an explicit switch to Late. Routes stay
  mounted; existing documents, preset selection, saved rows, and import state
  are preserved and marked possibly stale, and one shell banner reports the
  outage. Recovery on a `/health` success clears the banner without a reload.
  This is not a full offline promise.
- No service worker.

Bundle size must be measured in the spike. If a full category bundle is too
large, split by talent tier or page. Never preload every category.

### 4.5 Cache and invalidation

Key everything by engine version, DLC set/hash, canonical character context,
talent id, mastery, raw/effective level, `show_points`, `adept`, and render
options.

Layers:

1. HTTP cache for catalog, preset bundles, and talent index.
2. Server LRU for rendered descriptions.
3. Optional disk cache for preset bundles, regenerated when version/DLC
   changes.
4. IndexedDB for character documents and drafts only.

Invalidation map:

| Change | Snapshot | Rendered talents | Pools | Availability |
| --- | --- | --- | --- | --- |
| Learn/forget talent | yes | visible, then known/available | yes | maybe |
| Learn/forget category | yes | category | yes | yes |
| Set mastery | yes | category | no | no |
| Set raw/effective level | if engine state changed | that talent | if points changed | no |
| Set stat | yes | visible, then known/available | stat pool | no |
| Set level | yes | all | all | yes |
| Derived override | no | talents that read it; simplest is visible | no | no |
| Permanent action | yes | all | yes | yes |
| Race/class/campaign | yes | all | all | yes |
| Search/expansion | no | newly visible | no | no |

Debounce snapshots, coalesce renders, keep the last good snapshot visible with
a fixed-size “recalculating” indicator, and never blank the interface.

### 4.6 Stateless replay, not sessions

A snapshot request builds a temporary actor, applies birth state, replays ops,
reads the result, and restores the worker's persistent fake player. Do not
allow two requests to share mutable character state.

This is the highest-risk backend piece. Prototype it before feature work. The
fallback is to apply the same operations to the existing fake player and
carefully restore every touched field.

## 5. API surface

Full request/response shapes are in [`builder-contract.md`](builder-contract.md).

| Endpoint | Purpose |
| --- | --- |
| `GET /builder/catalog` | Engine version, DLC, campaigns, races, classes, categories, talents, prodigies, optional categories, common masteries, permanent items. |
| `POST /builder/snapshot` | Replay a CharacterDoc and return engine state. |
| `GET /builder/random-character` | Random valid non-Adventurer/non-Wanderer combo + game-style name. |
| `GET /builder/presets/{context}/index.json?v=<engineKey>` | Preset category index. |
| `GET /builder/presets/{context}/category/{id}.json?v=<engineKey>` | Rendered preset category bundle. |
| `GET/POST /vault` | Existing import, plus parsed name/undead/known-category fields. |
| `GET /players/{username}/characters` | Existing listing, plus parsed name/level/race/class. |
| `GET/POST /talents` | Existing renderer, unchanged contract. |

New endpoints live under `/builder/*`. The existing renderer contract stays
compatible. Snapshot errors include the failing op index. Unknown IDs produce
warnings, not 500s.

## 6. UI map

### 6.1 Shell

- Product name / home.
- Global search entry. Search is the landing route (`#/search`); top-level
  navigation is Search, Character, Sheet, Talents, Prodigies. Import is not a
  destination; it is Character's default tab.
- Preset selector (Early/Mid/Late + Adept).
- Character chip with autosave/dirty state and “back to preset”. With no
  document it shows the active preset (`Presets: Late preset`), never a fake
  empty character line.
- Campaign selector in Character.
- Gear → Options.
- Toasts now; game-log drawer later.

Five destinations. Narrow screens use a bottom bar or horizontal tab strip.
Do not hide the character chip behind a menu.

With no character, Search/preset mode is fully usable; Character, Sheet,
Talents, and Prodigies show a start-or-import prompt. The preset selector and
“Start from this preset” are available as preset controls. Starting a preset is
tier-faithful: Early 10/10, Mid 25/50, Late 50/100 (level / each core stat).

### 6.2 Search

Subtabs: Browse (default until results) and Results.

- Browse shows category types → categories.
- Collapsed category: name, short description, first few talent icons, `+count`
  if larger.
- Expanded category: all talents in tier order with `_/5`.
- Available categories include class/race trees and optional trees; optional
  ones get a small badge/source hint.
- “Show all” includes categories not available to the character.
- Fuzzy search matches talent names, IDs, and category names. Exact/substring
  ranks above fuzzy.
- Category search navigates Browse to that category and expands it; related
  categories stay visible.
- Results group by category only when the category has ≤ 8 matching members;
  otherwise flat list.
- Detail panel updates on hover with a configurable delay; hover updates freeze
  while the pointer is over the detail panel. Touch is tap-only. Selecting a
  talent shows its entire category in tier order with every description
  expanded, highlighting the selected talent.
- Descriptions use the advanced-display style: differing values for raw levels
  1–5 are visible at once, with the character's current raw level bolded. The
  point-group tooltip is the renderer title; richer scaling text is deferred.
- Per-category common-mastery buttons (`1.0`, `1.3`, …).
- Talent menu: Learn / Forget / set raw level / set exact effective TL / copy
  deep link. Category menu: Learn / Forget / set exact mastery / reset
  category.
- “Copy deep link” is the app's own `#/talent/<id>` URL.
- Convenience row: Adept only. Antimagic is a permanent action, not a search
  checkbox.
- Batch limit: ≤ 25 descriptions per request; pre-render visible + next
  screen.

### 6.3 Character

Three tabs, opening on Import every time (`DEFAULT_CHARACTER_TAB = import`).
The legacy `#/import` URL redirects to Character → Import.

1. **New character**: random valid race/class (never Adventurer/Wanderer),
   random name, reroll combo and name.
2. **Preset**: pick early/mid/late, then race/class. “Start from this preset”
   and the Create → Preset path seed level and core stats from the tier
   (Early 10/10, Mid 25/50, Late 50/100).
3. **Import**: te4 username listing with load-more and dead/winner colours, or
   vault link.

Campaign (Maj'Eyal/Orcs), difficulty, permadeath, race/subrace, class/subclass,
sex, name.

Saving: autosaved draft, explicit save, UUID-keyed list, duplicate/rename/
delete, reset-to-vault with confirmation. “Endgamify” lives here. Imported
characters show “Go to vault” in the chip kebab and the current-character block.

### 6.4 Sheet

Subtabs: General, Attack, Defense, Talents, Equipment.

- General: level, identity, life, resources, pools. The identity header uses
  the shared view from contract §Character identity view: name fallback,
  `Level <n> · <race> <class>` line, and one icon treatment for created,
  imported, saved, and preset-started characters.
- Attack/Defense: derived values, editable with override marker and reset.
- Talents: summary and link to Talents.
- Equipment: read-only placeholder plus “carried quest items” for the four
  Orbs of Command and other modelled permanent items. No equipment slots.

### 6.5 Talents

Desktop groups: stats/pools, class categories, generic/optional categories,
detail panel.

- Data-driven category sizes.
- Known categories in engine talent-type order (the in-game order); unknown or
  available categories collapsed with a Learn action.
- Optional categories shown with source badges.
- “Hide unknown” toggle; Adventurer defaults to collapsed unknown groups.
- Left click adds a point, right click removes on desktop; detail panel always
  has `-`/`+` steppers for touch.
- Protect the last point of class/category-granted `no_unlearn_last` talents;
  other `no_unlearn_last` talents are editable, with a gentle warning.
- Prodigies link bottom-right.
- “Granted talents” view for prodigy/transformation-granted talents.

### 6.6 Prodigies

- Slots at 25 and 42; Christmas adds one fake point; Writhing Ring is a
  separate ring-granted slot.
- All `uber/*` prodigies grouped by category, requirements shown.
- Adept is a normal prodigy here; with no character it switches preset values.
- Prodigies that grant talents link to them.

### 6.7 Permanent actions

A separate one-way dialog, not part of the main edit flow:

- Eat Heart of the Sandworm Queen.
- Corrupt the Heart, then Eat the Corrupted Heart.
- Drink Wyrm Bile (shows exact log line and roll).
- Elixir of Focus, Foundations, Brawn, Stoneskin.
- Antimagic and Antimagic Adept buttons.
- Add the four Orbs of Command.

Every click auto-saves a draft before applying. No in-UI undo; the document op
log records it, but the UI treats these as permanent. Actions that grant
categories/talents show the result in the log/toast.

Antimagic eligibility: level ≥ 10, not undead (`p:attr("undead")`), no
`has_arcane_knowledge`. Disabled buttons explain why. Full package: set
`forbid_arcane`, learn `wild-gift/antimagic` or add `+0.1`, learn `Resolve`.

### 6.8 Options

- Hover delay (default ~180 ms; no delay for keyboard/touch).
- Group threshold (default 8).
- Fuzzy threshold; include IDs.
- Default search scope (available/known/all).
- Show hidden/debug talents.
- Allow raw talent levels above 5 (cheat).
- Reset-to-computed point display.
- Connection/debug panel.
- Storage/privacy note; clear local data.
- “Ignore campaign restrictions” parked as a TODO.

### 6.9 Mobile and keyboard

- Portrait: single column, bottom tabs, detail bottom sheet with steppers.
- Landscape: two columns, side drawer.
- No hover-only actions; long-press is never the only path.
- Keyboard: arrows move, Enter selects, `+`/`-` adjust, `1`–`5` set raw,
  `/` focuses search, `Esc` closes. Full parity after MVP.
- Hash links: `#/search`, `#/search?q=fire`,
  `#/search/category/spell/fire`, `#/talent/T_FLAME`,
  `#/character/<uuid>`, `#/sheet`, `#/talents`, `#/prodigies`.

## 7. Character rules

### 7.1 Birth and campaigns

- Read race/subrace and class/subclass descriptors from the engine.
- Apply `stats`, `inc_stats`, `talents`, `talents_types`,
  `unlockable_talents_types`, and static `copy` fields.
- Do not execute equipment/inscription resolvers.
- Every actor starts with `T_ATTACK = 1`; some classes add mandatory talents.
- Learning a talent and learning a category are separate operations.
- Ignore unlock state in v1.
- Switching race: keep compatible class state, recompute racials, refund fake
  points for removed racial talents, re-render remaining talents.
- Switching class: reset class talents/categories, keep racials, re-render.
  Offer “reset everything”.
- Campaigns: Maj'Eyal and Orcs. Difficulty is stored and keyed but does not
  directly change player talent formulas; it scales zones, NPCs, and some
  summons. Campaign can replace level-up rules; Infinite Dungeon is out.

### 7.2 Pools

Compute from level and campaign, not by stepping `levelup()`.

- Level 1: 3 stat, 2 class, 1 generic, 0 category, 0 prodigy.
- Each level: +3 stats, +1 class, +1 generic.
- Every level divisible by 5: +1 class, −1 generic.
- Category point at 10, 20, 34.
- Prodigy point at 25 and 42.
- Level 50: +10 stats, +3 class, +3 generic.

Spent: paid talent raw levels, paid categories, learned prodigies (excluding
ring-granted), stats above birth baseline. Birth/category/quest/prodigy/
item-granted talents are free. Imported characters assume zero unspent; show
the approximation and allow easy bumping. Negative pools are allowed.

### 7.3 Stats

- `stats` 1–100 engine hard bound.
- Level-up soft caps: `60 + max(0, level - 50)` and `level * 1.4 + 20`
  (`LevelupDialog:incStat`). Warn, do not silently clamp.
- `inc_stats` applied after the hard cap; advanced field.
- Luck 50.
- Orbs add `carrier.inc_stats` (+6 to Dex/Cun/Mag/Str) on top.

### 7.4 Talents and categories

- Category must be known before talents, except `type_no_req`.
- Learn uses forced learning and fake points; no hard `canLearnTalent` block.
- Gentle warnings for stat/level/tier/category/special requirements.
- Removing returns fake points; no “recently learned” restriction.
- Protect the last point of class/category-granted `no_unlearn_last` talents.
- Category Learn spends a fake category point if unknown.
- One `+0.2` mastery purchase per category; exact mastery is advanced and
  labelled “Set exact mastery”. Both live behind the category overflow menu
  (contract §Category advanced controls).
- Reset category returns to the race/class default state.
- Optional categories are available in search/Browse with a source badge.

### 7.5 Effective levels

- Normal editing sets raw; engine computes effective.
- “Set exact effective TL” is an advanced render override; label it “custom”.
- Adept adds 1.5 before mastery. Call `updateAllTalentsPassives()` after
  applying Adept when the “Adept Passive Fix” toggle is on (post-1.7.6
  behaviour); when off, emulate 1.7.6.

### 7.6 Prodigies

- One point at 25, one at 42; imported characters derive from level and known
  prodigies, assume zero unspent.
- Learning spends; forgetting returns.
- Prodigies may grant talents/categories; engine replay handles it.
- Adept spends a point in character mode; with no character it is the preset-values switch.
- Christmas: +1 fake point, no label/research.
- Writhing Ring: separate slot; enable picks a prodigy, disable removes it.
- No level-down.

### 7.7 Antimagic

- Permanent-action button.
- Full package as above.
- “Antimagic Adept” button: learn `T_ANTIMAGIC_ADEPT`, learn `wild-gift/fungus`
  or add `+0.1`, add relevant lore. Detect from Mana Clash sheet text first,
  then fungus mastery; warn when guessed.
- Unchecking is not offered; the real game is irreversible and the dialog is
  permanent-action-only.

### 7.8 Consumables and permanent items

- Heart: +3 stat, +1 class, +1 generic; Harmony or +0.2 unless
  `forbid_nature`; `drake_touched`.
- Corrupt the Heart (one-way), then Eat the Corrupted Heart: same pools, Vile
  Life instead.
- Wyrm Bile: +1 category point; six `rng.range(-3,6)` changes clamped by
  `incStat`; `drake_touched`; exact log line; store roll.
- Focus: +2 class. Foundations: +2 generic. Brawn: +3 Str/Con `inc_stats`.
  Stoneskin: +4 `combat_armor`.
- Orbs of Command: `ORB_UNDEATH` (+6 Dex), `ORB_DRAGON` (+6 Cun),
  `ORB_ELEMENTS` (+6 Mag), `ORB_DESTRUCTION` (+6 Str). Add as permanent carried
  items; apply carrier stats; show in Equipment placeholder and actions menu.
- Endgamify: level 50, all level pools, all modelled permanent actions, four
  orbs, stats 100, no auto-learned talents.

### 7.9 Imports

- Parse into `base`; do not recompute/correct mastery.
- Import per-talent raw/effective levels, `forbid_arcane`, new `undead` flag.
- Assume no equipment/training/inscriptions/leftover points.
- Hydrate imported talents directly (no `on_learn`); later ops fire side
  effects.
- Show bare name and link to vault. Browser title only for saved/imported.

## 8. Data generation

Generate, do not hand-maintain:

1. **Catalog**: races/classes/worlds/categories/talents/prodigies. Base birth
   data is loaded by `descriptors.lua`; verify DLC birth overloads (Cults,
   Orcs, Possessors, Ashes) are active in the worker.
2. **Optional categories**: scan `unlockable_talents_types`, quests, chats,
   trainers, prodigy `on_learn`, and escort rewards. Emit
   `backend/data/optional_categories.json` with source and campaign.
3. **Common masteries**: scan descriptors + fixed sources; emit
   `backend/data/category_masteries.json`.
4. **Prodigy-granted talents**: emit a mapping for the granted-talents view.
5. **Permanent items/actions**: curated JSON for the four Orbs of Command,
   consumables, Antimagic, and their log lines, cited from
   `quest-artifacts.lua`, `sandworm-lair/objects.lua`,
   `brotherhood-artifacts.lua`. Expand later with equipment.
6. **Random name pools**: precompute names per campaign/sex from the game's
   `NameGenerator2` data; runtime picks randomly.
7. **Interesting statistics**: `backend/scan_stats.py` writes
   `docs/interesting-statistics.md`.
8. **Icon audit**: measure remote PNGs; lazy-load; no 1,845-image preload.

### 8.1 Research backlog

Carried forward from the design discussion; none block Wave 0.

- **Adept passive fix**: record the exact `tome-1.7.6` vs HEAD difference and
  version gate. HEAD calls `updateAllTalentsPassives` from Adept's passives;
  1.7.6 does not.
- **Optional-category completeness**: validate the static scan against known
  escort, quest, trainer, prodigy, and campaign grants.
- **Prodigy grants**: list every prodigy/transformation that learns talents or
  categories.
- **Escort / Worldly Knowledge**: extract the full reward-category list for
  the later flow and the v1 “show escort categories” filter.
- **Icon bandwidth**: measure the remote PNG set and decide whether a local
  mirror/sprite is needed after the MVP.
- **Vault labels**: test `name/level/race/class` parsing against real listings,
  including names containing “ the ”.
- **Difficulty**: verify that no player talent formula reads difficulty; record
  exceptions.
- **Undead/arcane detection**: keep the `p:attr("undead")` /
  `has_arcane_knowledge` rules cited.
- **Category order**: engine talent-type order for known class/race categories,
  alphabetical for Browse.
- **Hidden/debug talents**: identify tutorial-only and non-player-usable
  entries for the “show hidden” option.
- **Possessor bodies**: record `isUsableTalent`, Improved Form cap, and Full
  Control slots for the later body-copying phase.
- **Campaign restrictions**: decide later whether to expose an “ignore
  restrictions” option; v1 stays within Maj'Eyal and Orcs.
- **Older browsers**: evaluate a cached-search-only fallback later; the normal
  target remains evergreen browsers.

## 9. Delivery waves

Detailed cards, dependencies, acceptance commands, and context budgets are in
[`builder-tasks.md`](builder-tasks.md).

| Wave | Goal | Main outputs |
| --- | --- | --- |
| 0 | Contract + risky spikes | schemas, fixtures, Vite shell, snapshot spike, catalog spike, preset bundle spike |
| 1 | Data + shell | vault/listing, catalog, optional categories, masteries, random character, search shell, fuzzy index, preset loader |
| 2 | Character features | snapshot endpoint, document store, IndexedDB, Browse/results, character, sheet, talents, prodigies, permanent actions, options |
| 3 | Integration/perf/QA | invalidation, background render queue, worker pool/cache, E2E/perf, stats doc, docs/AGENTS, decide legacy-UI fate |

Exit criteria:

- Wave 0: snapshot replay is deterministic and the worker still renders
  normally afterwards.
- Wave 1: preset search/browse works from static bundles; Adept swaps bundles
  without creating a character.
- Wave 2: import a vault character, change stats/talents, take a category with
  a side effect, take Adept, reload from IndexedDB and recover the same state.
- Wave 3: performance budgets, E2E green, preset-only cached mode verified with
  the backend stopped.

## 10. Parallel execution and token discipline

The task board is the unit of work. Agents must not read this whole plan when a
task card is enough. The OpenCode dispatch/review/merge loop is in
[`builder-orchestrator.md`](builder-orchestrator.md).

### 10.1 Context budget

| Task size | Write files | Read budget | Rule |
| --- | --- | --- | --- |
| S | 1–2 | ≤ 8k tokens | one card + one contract section |
| M | 3–5 | ≤ 15k tokens | one card + contract section + 2–4 symbols |
| L | 6–8 | ≤ 25k tokens | split before dispatch if possible |

- Each card lists **Read** and **Do not read**.
- Use `rg -n 'symbol' path`; do not `cat` large files.
- Find contract sections with `rg -n '^## ' docs/builder-contract.md`, then read
  only that slice.
- Frontend tasks use generated fixtures, not a live engine.
- Never paste the full plan or contract into an agent prompt.
- A card that needs more than its budget is a planning bug: split it.

### 10.2 Ownership

One owner per file. Shared files are edited only by the integration owner or
by explicit handoff:

- `backend/server.py`
- `backend/lua/worker.lua`
- `backend/lua/tome_descriptions.lua`
- `frontend/src/app/router.tsx`, `frontend/src/app/shell.tsx`
- `frontend/src/lib/types.ts`, `frontend/src/lib/api.ts`
- `frontend/package.json`, `vite.config.ts`, global CSS tokens
- `docs/builder-contract.md`

Everything else lives inside a feature folder and is parallel-safe.

### 10.3 Worktrees and merges

- One task = one worktree = one merge.
- Branch: `builder/<task-id>`.
- Integration owner merges wave-by-wave, runs contract tests first.
- Do not let two agents edit the Lua renderer or the app shell at once.
- Backend agents share one dev server; each full worker is memory-heavy. Run
  at most two or three extra workers.
- Reviewer agent reads only the diff + acceptance output, not the whole repo.

### 10.4 Handoffs

Each task ends with a ≤10-line handoff:

- task id, files changed, acceptance command/result;
- contract deviations;
- follow-up needed by another task.

Write decisions to `docs/builder-tasks.md` or `docs/builder-contract.md`; do
not leave them in chat.

## 11. Testing

- Contract fixture validation for catalog/snapshot/preset/random/vault.
- Python unit tests: validation, vault parsing, listing parsing, optional
  categories, masteries, pools, cache keys, orbs.
- Lua integration tests: birth seeding, category/talent side effects, Adept,
  Antimagic, consumables, orbs, restore-on-error, determinism.
- Frontend unit tests: op reducers, fuzzy rank, grouping threshold, pool
  formatting, override detection, preset mode transitions.
- Component tests: editable fields, stale snapshot indicator, mobile detail
  sheet, permanent-action draft save.
- Playwright:
  - preset search/browse, Adept bundle swap, backend-down cached mode;
  - fuzzy typo search;
  - import URL and username listing;
  - random new character + reroll name;
  - spend points, learn a category, take Adept, take a prodigy;
  - permanent actions auto-save a draft;
  - save/reload from IndexedDB, reset to vault.
- Parity sample against old UI/static tometips; explain differences.
- Negative tests: dead vault link, unknown ID, DLC change, worker death,
  oversized batch.

## 12. Performance budgets

- Shell/search route ≤ ~250 KB gzipped.
- Catalog + preset index one request each, gzip/ETag.
- First search result ≤ ~200 ms warm.
- Description render ~2 ms uncached; cached effectively free.
- ≤ 25 descriptions per batch; ≤ 2 concurrent batches.
- Snapshot debounce 250–400 ms.
- Background render: visible first, then known/available in small batches.
- Recalculating indicator fixed-size; no layout shift.
- Icons lazy by intersection; prefetch next screen only.
- Preset bundle size measured in Wave 0; split if too large.

## 13. Risks

1. **Temp actor replay**: engine globals and `on_learn` effects may resist
   isolation. Spike first; fallback is mutation/restore of the fake player.
2. **DLC birth data**: base descriptors load, but DLC overloads may not be
   active in the tip worker. Verify per DLC.
3. **Optional category completeness**: static scans can miss dynamic grants.
   Emit warnings and allow “show all”.
4. **Preset bundle size**: 1,845 talents × 6 contexts is large. Per-category
   bundles, compression, and lazy loading are mandatory.
5. **Adventurer**: many unknown categories; virtualize and collapse.
6. **Imported accuracy**: vault data is lossy; do not present guesses as exact.
7. **Parallel merge hotspots**: shared server/worker/app-shell files.
   Integration owner and contract fixtures are the guardrail.
8. **Engine memory**: each worker loads full ToME. Limit concurrent workers.
9. **Mobile gestures**: steppers are the reliable path.
10. **Event content**: Christmas is a simple +1 toggle until it is examined.

## 14. References

- `docs/character-model.md` — talent levels, mastery, pools, birth, derived
  stats.
- `docs/parallelism.md` — worker pool and per-request state.
- `API.md` — current renderer schema.
- `game/modules/tome/dialogs/CharacterSheet.lua` — sheet subtabs.
- `game/modules/tome/dialogs/LevelupDialog.lua` — stat caps, `+0.2`, unlearn.
- `game/engines/default/engine/interface/ActorTalents.lua` — learn/check/
  passive refresh.
- `game/modules/tome/data/birth/{descriptors,races,classes,worlds}.lua` —
  identity and starting state.
- `game/addons/tome-orcs/tome-orcs/data/birth/worlds.lua` — Orcs campaign.
- `game/modules/tome/data/chats/worldly-knowledge.lua` — optional categories.
- `game/modules/tome/data/quests/antimagic.lua`,
  `game/modules/tome/data/chats/myssil.lua` — antimagic package.
- `game/modules/tome/data/zones/wilderness/grids.lua` — undead/arcane gate.
- `game/modules/tome/data/zones/sandworm-lair/objects.lua` — Heart, Wyrm Bile.
- `game/modules/tome/data/general/objects/brotherhood-artifacts.lua` —
  elixirs.
- `game/modules/tome/data/general/objects/quest-artifacts.lua` — Orbs of
  Command.
- `game/modules/tome/class/GameState.lua` — random name generation.
- `game/addons/tome-cults/.../RingOfTheHunter.lua` — Writhing Ring.
- `game/modules/tome/data/talents/uber/cun.lua` — Adept / passive fix.
