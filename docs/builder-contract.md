# Builder contract

Status: frozen after T0.1 (2026-11-29); Wave 6A additions are backward
compatible (2026-12-03); Wave 6B.1 adds interface copy, a derived identity
view, and interaction rules without changing stored shapes (2026-12-03);
Wave 10 adds character lifecycle, save/recovery, catalog, and copy rules
(2026-12-10).

This is the authoritative interface between the builder frontend, the Python
API, the Lua snapshot worker, and the generated fixtures. It exists so a
subagent can work from one short section instead of reading the whole plan.

## Change process

- Only the integration owner edits this file.
- An agent that needs a change writes a short proposal in
  [`builder-tasks.md`](builder-tasks.md) and waits for the integration owner.
- Generated fixtures are checked in under `backend/fixtures/` and
  `frontend/fixtures/`. Do not hand-edit them; regenerate with the named
  script.
- Every fixture validates against the schemas below.
- IDs are strings. Unknown engine IDs are warnings, never 500s.

## Shared identity

```ts
type Campaign = "Maj'Eyal" | "Orcs";
type PresetId = "early" | "mid" | "late";
type PresetContext = PresetId | `${PresetId}-adept`;
type Stat = "str" | "dex" | "mag" | "wil" | "cun" | "con" | "lck";
type SourceKind =
  | "class" | "race" | "optional-escort" | "optional-quest"
  | "optional-prodigy" | "optional-trainer" | "optional-campaign";
```

Engine identity is always carried with data:

```ts
interface EngineIdentity {
  version: string;          // "1.7.6"
  dlcs: string[];           // sorted display names or ids
  dlcHash: string;          // stable hash used in cache keys
}
```

`engineKey` is `` `${version}:${dlcHash}` ``. Immutable catalog/preset URLs
carry it as `?v=<engineKey>`.

## Interface copy

User-visible text describes the action, never the implementation. If a
sentence needs an internal term, rewrite it around what the user can do.

| Internal term | User-facing phrase |
| --- | --- |
| materialise (a preset) | “Start from this preset”; “starts a character” |
| preset template | “preset” |
| cached bundle / cached preset bundle | “preset values”; usually just “preset” |
| non-canonical (mastery, exact effective TL) | “custom mastery”; “set exact mastery”; “set exact level” |
| contract (as in “the contract does not define…”) | “the builder does not support…”; or omit the sentence |
| schema | “character file version” (only in a load/save error); usually omit |
| override key | “manual value”; “custom value” |
| composite (damage) | “combined”; “total” |
| save pill states | “Save character”; “Save changes”; “Saved” |
| local saved-vault reset | “Reset to saved vault for <name>” |
| network vault reload | “Reload from te4.org vault” |
| saved-row load | “Use” |
| protected unlearnable talent | “Normally can't be unlearned.” |
| unsaved recovery | “Recover unsaved changes”; “Discard” |
| copy talent/category link | “Copy deep link” |
| cross-page Search action | “View in Search” |
| cross-page Talents action | “View in Talents page” |
| copy success/failure | “Link copied.” / “Couldn't copy link.” |
| product name | “ToME Live” |

Do not show field names, fixture names, stable error codes, or route internals
in interface copy. Exact values are labelled “Set exact mastery” and “Set exact
level” (or “custom”); never say “canonical” or “non-canonical”.

## CharacterDoc

```ts
interface CharacterDoc {
  schema: 1;
  id: string;                         // uuid
  name: string;
  origin: "preset" | "new" | "vault" | "saved";
  identity: {
    race: string;
    subrace: string;
    class: string;
    subclass: string;
    sex: "Male" | "Female";
  };
  campaign: {
    world: Campaign;
    difficulty: string;               // "Insane"
    permadeath: string;               // "Roguelike"
  };
  level: number;
  base: {
    stats: Partial<Record<Stat, number>>;
    inc_stats: Partial<Record<Stat, number>>;
    talents: Record<string, number>;  // raw levels
    talents_types: Record<string, { known: boolean; mastery: number }>;
    permanent_items: string[];        // e.g. ORB_UNDEATH
    healing_factor?: number;          // raw imported healing multiplier
  };
  ops: CharacterOp[];
  overrides: {
    derived: Record<string, number>;
    effective_levels: Record<string, number>;
    mastery: Record<string, number>;
    /** Raw actor attribute overrides applied before the snapshot is read. */
    player?: Record<string, number>;
  };
  pools: {
    mode: "computed" | "manual";
    manual: Partial<Record<"stats" | "class" | "generic" | "category" | "prodigy", number>>;
  };
  toggles: {
    adept: boolean;
    adept_passive_fix: boolean;       // default true
    antimagic: boolean;
    antimagic_adept: boolean;
    christmas: boolean;
    writhing_ring: boolean;
    heart: "none" | "corrupted" | "eaten" | "corrupted_eaten";
    elixir_focus: boolean;
    elixir_foundations: boolean;
    elixir_brawn: boolean;
    elixir_stoneskin: boolean;
    elixir_fox: boolean;
    elixir_avoidance: boolean;
    elixir_precision: boolean;
    elixir_mysticism: boolean;
    elixir_savior: boolean;
    elixir_mastery: boolean;
    elixir_explosive_force: boolean;
    elixir_serendipity: boolean;
  };
  vault?: {
    url: string;
    raw_label: string;
    game_version: string;
    addons: string[];
    imported_at: string;
    /** Ordered back-to-front local doll layers from the vault charsheet. */
    icon_layers?: string[];
  };
  /** W6B.5b: imported vault display values plus the import-time snapshot. */
  vaultDerived?: {
    anchor: Record<string, unknown>;
    baseline: Record<string, unknown> | null;
  };
  meta: {
    createdAt: string;
    updatedAt: string;
    engineVersion: string;
    dlcs: string[];
  };
}
```

Rules:

- `base` is the imported/birth-seeded state.
- `ops` replay on top of `base` in order.
- `toggles` is a UI projection, not the replay authority. Simple flags
  (Christmas, ring, Adept passive fix) use a `toggle` op; Heart, all twelve
  elixirs, Antimagic, and orbs use `permanent_action`; Adept uses
  `learn_talent`/`unlearn_talent` for `T_ADEPT`.
- `pools.mode = "manual"` replaces displayed remaining values only.
- `overrides` never pretend to be engine state. `overrides.derived` overrides
  final renderer accessor outputs; `overrides.player` is applied to the replay
  actor as raw input before the snapshot context is read. Allowed player
  attributes are the character sheet attributes: `life`, `max_life`,
  `life_regen`, `healing_factor`, `healing_factor_max`, `global_speed`,
  `movement_speed`, `combat_physspeed`, `combat_spellspeed`,
  `combat_mindspeed`, `lite`, `sight`, `infravision`, `stealth`, `invisible`,
  `see_stealth`, `see_invisible`, `esp_range`, and the resource regen fields
  `mana_regen`, `stamina_regen`, `psi_regen`, `equilibrium_regen`,
  `vim_regen`, `positive_regen`, `negative_regen`, `hate_regen`,
  `paradox_regen`, `soul_regen`, `steam_regen`, `insanity_regen`, `air_regen`.
- `vaultDerived` is optional import metadata: `anchor` holds the vault's final
  displayed derived values and `baseline` the engine snapshot captured at
  import. Display uses `anchor + (current snapshot - baseline)`; the field is
  persisted local metadata, not sent as an op, and clearing an anchor field
  reveals the computed value.
- `base.healing_factor` is the vault's raw healing multiplier, applied to the
  replay actor so talent descriptions and regeneration math see it. It is not
  a derived display value.
- `overrides.player` holds manual raw actor attributes (life regen, healing
  modifier, speeds, vision, resource regen). The replay applies these after
  `ops` and before building `context.player` / `context.derived`; `clear_override`
  removes one and falls back to the engine value.
- `vault.icon_layers` stores the vault charsheet doll images already translated
  to local `/images/gfx-*` paths; the character avatar uses them verbatim when
  present and falls back to the race/class projection otherwise.
- Names may duplicate; `id` is the key.

## Character identity view

This is a derived display shape, not a new stored field. It does not change
`CharacterDoc`, preset JSON, endpoint payloads, or fixtures.

```ts
type CharacterSource = "created" | "imported" | "saved" | "preset";

interface CharacterIdentityAvatar {
  race: string;
  subrace: string;
  characterClass: string;     // subclass, falling back to class
  sex: "Male" | "Female";
  layers?: readonly string[]; // vault layers
}

interface CharacterIdentityView {
  source: CharacterSource;
  id: string | null;          // null only for an un-started preset
  name: string;               // fallback applied
  level: number;
  identityLine: string;       // "Level 50 · Cornac Adventurer"
  icon: { src: string; alt: string };  // class-icon fallback tile
  avatar?: CharacterIdentityAvatar;    // doll rendered instead of `icon`
}
```

- `source = "preset"` only while no `CharacterDoc` exists. Once a character
  exists, map `CharacterDoc.origin`: `new` → `created`, `vault` → `imported`,
  `saved` → `saved`, `preset` → `created`. Origin records provenance; the header
  shows a character, not a preset.
- Preset values: name `<Early|Mid|Late> preset`, level 10/25/50, identity line
  `Level <n> · Cornac Adventurer` until started, and a tier monogram tile
  (`E`/`M`/`L`) because no preset art ships yet; do not borrow a class icon for
  a preset. Adept is shown separately, not appended to the name.
- Name fallback order: trimmed `CharacterDoc.name`, then `vault.raw_label` for
  imported characters, then `Unnamed character`. Never fabricate a race, class,
  or name.
- `identityLine` is `Level <level> · <race words> <class words>`; words are
  `race` + `subrace` and `class` + `subclass`, omitting empty or `None` values.
  Collapse an adjacent word that repeats the previous word case-insensitively
  (`Halfling Halfling` → `Halfling`); distinct words survive (`Human Cornac`,
  `Halfling Bulwark`). The formatter is the safety boundary for every source;
  parsers may still alias `subrace = race` or `subclass = class`.
  Use the middle dot and single spaces as shown.
- Icon: render the shared `CharacterAvatar` from the same doll inputs as the
  header chip for character documents and saved rows that carry a projected
  identity; the `icon` class tile is the fallback, not the primary avatar. Fall
  back to `icon` when there is no avatar input, or when more than 20% of the
  ordered doll layers exhaust every candidate (which includes an unreachable
  backend). A smaller number of missing layers stays a hole in the doll. A tier
  monogram tile is still used for `source = "preset"` (see above). `alt` names
  the class or preset, not the file.
- Create, import, saved, and preset-started headers all render this view; only
  the source-specific actions differ.

## CharacterOp

```ts
type CharacterOp =
  | { op: "learn_talent"; id: string; level?: number; free?: boolean }
  | { op: "unlearn_talent"; id: string; level?: number }
  | { op: "set_talent"; id: string; raw: number }
  | { op: "learn_category"; id: string; free?: boolean }
  | { op: "unlearn_category"; id: string }
  | { op: "set_mastery"; id: string; mastery: number }
  | { op: "reset_category"; id: string }
  | { op: "set_stat"; stat: Stat; value: number; field: "stats" | "inc_stats" }
  | { op: "set_level"; level: number }
  | { op: "set_identity"; race: string; subrace: string; class: string; subclass: string; sex: "Male" | "Female" }
  | { op: "set_campaign"; world: Campaign; difficulty: string; permadeath: string }
  | { op: "toggle"; name: "christmas" | "writhing_ring" | "adept_passive_fix"; value: boolean }
  | { op: "permanent_action";
      action:
        | "heart" | "corrupted_heart" | "corrupt_heart" | "wyrm_bile"
        | "elixir_focus" | "elixir_foundations" | "elixir_brawn" | "elixir_stoneskin"
        | "elixir_fox" | "elixir_avoidance" | "elixir_precision" | "elixir_mysticism"
        | "elixir_savior" | "elixir_mastery" | "elixir_explosive_force"
        | "elixir_serendipity"
        | "antimagic" | "antimagic_adept"
        | "orb_undeath" | "orb_dragon" | "orb_elements" | "orb_destruction";
      roll?: number[] }
  | { op: "set_override"; target: "derived" | "effective_levels" | "mastery" | "player"; id: string; value: number }
  | { op: "clear_override"; target: "derived" | "effective_levels" | "mastery" | "player"; id: string }
  | { op: "set_pool_mode"; mode: "computed" | "manual"; values?: CharacterDoc["pools"]["manual"] };
```

- `free: true` means birth/category/quest/prodigy-granted, not paid.
- Random outcomes must be stored in the op (`consume.roll`).
- A failed op returns a warning with its index; later ops still run unless the
  failure makes them meaningless.

## Snapshot

`POST /builder/snapshot` body:

```json
{ "character": { "schema": 1, "...": "..." } }
```

Response:

```ts
interface Snapshot {
  schema: 1;
  engine: EngineIdentity;
  contextKey: string;
  context: {
    player: Record<string, unknown>;  // renderer player schema
    derived: Record<string, unknown>; // renderer derived schema
  };
  known: {
    talents: Record<string, number>;  // raw levels
    categories: Record<string, { known: boolean; mastery: number }>;
  };
  effectiveLevels: Record<string, number>;
  pools: {
    stats: number;
    class: number;
    generic: number;
    category: number;
    prodigy: number;
    manualApplied: boolean;
    sources: Record<string, number>;
  };
  prodigies: {
    known: string[];
    ringGranted: string | null;
    points: number;
    slots: { level25: boolean; level42: boolean; christmas: boolean; ring: boolean };
  };
  items: {
    permanent: Array<{ id: string; name: string; carrierStats: Partial<Record<Stat, number>> }>;
  };
  warnings: Array<{
    code: string;
    message: string;
    opIndex?: number;
    talentId?: string;
    categoryId?: string;
  }>;
}
```

The client sends `context.player` / `context.derived` to `/talents`, plus the
per-talent `raw_level`, `effective_level`, and category `mastery`.

## Catalog

`GET /builder/catalog`:

```ts
interface Catalog {
  schema: 1;
  engine: EngineIdentity;
  generatedAt: string;
  campaigns: Array<{
    id: Campaign;
    displayName: string;
    difficulties: string[];
    permadeaths: string[];
    isDefault: boolean;
  }>;
  races: Array<{
    name: string;
    subraces: Array<{
      name: string;
      stats: Partial<Record<Stat, number>>;
      inc_stats: Partial<Record<Stat, number>>;
      talents: Record<string, number>;
      talents_types: Record<string, { known: boolean; mastery: number }>;
      unlockable_talents_types: Record<string, { known: boolean; mastery: number }>;
      undead: boolean;
      power_source?: Record<string, boolean>;
      descriptorChoices?: Record<string, Record<string, string>>;
    }>;
  }>;
  classes: Array<{
    name: string;
    subclasses: Array<{
      name: string;
      stats: Partial<Record<Stat, number>>;
      inc_stats: Partial<Record<Stat, number>>;
      talents: Record<string, number>;
      talents_types: Record<string, { known: boolean; mastery: number }>;
      unlockable_talents_types: Record<string, { known: boolean; mastery: number }>;
      power_source?: Record<string, boolean>;
      descriptorChoices?: Record<string, Record<string, string>>;
    }>;
  }>;
  categories: Array<{
    id: string;
    name: string;
    type: string;                 // "spell", "technique", ...
    generic: boolean;
    min_lev?: number;
    description: string;
    talentIds: string[];          // engine load order (in-game display order)
    commonMasteries: number[];    // e.g. [1.0, 1.3]
    sourceKinds: SourceKind[];    // class/race/optional-...
  }>;
  talents: Array<{
    id: string;
    name: string;
    categoryId: string;
    tier: number;
    points: number;
    image?: string;
    generic: boolean;
    hidden: boolean;
    levelup_screen_break_line?: boolean; // ends its four-column row
    no_unlearn_last?: boolean;      // engine: known talent not refundable in-game
    sourceKinds: SourceKind[];
  }>;
  prodigies: Array<{
    id: string;
    name: string;
    categoryId: string;
    description: string;
    image?: string;
    grantedTalents?: string[];
    grantedCategories?: string[];
    classEvolution?: string;      // required birth descriptor, e.g. "Archmage"
  }>;
  optionalCategories: Array<{
    id: string;
    name: string;
    source: SourceKind;
    campaigns: Campaign[];
    eligibility?: string;          // enabling birth descriptor, e.g. "Sun Paladin"
    description: string;
  }>;
  permanentItems: Array<{
    id: string;
    name: string;
    icon?: string;
    carrierStats: Partial<Record<Stat, number>>;
    source: string;
  }>;
  permanentActions: Array<{
    id:
      | "heart" | "corrupt_heart" | "corrupted_heart" | "wyrm_bile"
      | "elixir_focus" | "elixir_foundations" | "elixir_brawn" | "elixir_stoneskin"
      | "elixir_fox" | "elixir_avoidance" | "elixir_precision" | "elixir_mysticism"
      | "elixir_savior" | "elixir_mastery" | "elixir_explosive_force"
      | "elixir_serendipity"
      | "antimagic" | "antimagic_adept"
      | "orb_undeath" | "orb_dragon" | "orb_elements" | "orb_destruction";
    name: string;
    kind: "consumable" | "quest" | "antimagic";
    description: string;
    icon?: string;
    logLine?: string;
    eligibility?: string;
  }>;
}
```

`commonMasteries` always contains `1.0`. `sourceKinds` may be empty for
hidden/debug content. A talent with `levelup_screen_break_line` ends its row in
the game's four-column talent grid; the next talent starts in column 1.

`optionalCategories[].eligibility`, when present, is the display name of the
birth descriptor that enables the category (for example `"Sun Paladin"`). It is
set for class-evolution categories from engine `is_class_evolution`/quest guards
and a curated allowlist (including the Alchemist golem variants); entries
without it stay ungated. Frontends must hide a gated entry when the character's
subclass or subrace does not match the named descriptor.

Prodigy trees are available to every character. A prodigy with
`classEvolution` is the exception: it is available only when the character's
subclass or subrace matches that descriptor. Known talents stay visible even
when their class gate no longer matches.

`backend/data/internal_talents.json` lists the catalog talent ids whose display
names do not resolve. Frontends use it to filter those ids from search and
availability without engine access.

`no_unlearn_last` is an engine restriction, not a builder restriction: the
game cannot refund any point of a known flagged talent, but the builder must
allow it so users can plan alternate builds. It is not a “cannot go below 1”
rule. Set `canRemove` from the remaining points alone. Show exactly
`Normally can't be unlearned.` only in the detail panel's mechanics when the
talent's raw level is above 0. Do not repeat that sentence (or mark the icon
red) under the talent tile. Do not infer this property from class/race source
kinds.

### Permanent actions and elixirs

`permanentActions` carries the twelve Brotherhood of Alchemists elixirs below;
`CharacterDoc.toggles` mirrors whether each has been consumed. The two
talent-point elixirs grant their points permanently, stat increases apply to
`inc_stats` (not `stats`), and Endgamify applies all twelve.

| id | effect |
| --- | --- |
| `elixir_focus` | +2 class talent points |
| `elixir_foundations` | +2 generic talent points |
| `elixir_brawn` | Strength +3, Constitution +3 |
| `elixir_stoneskin` | armor +4 |
| `elixir_fox` | Dexterity +3, Cunning +3 |
| `elixir_avoidance` | defense (`combat_def`) +6 |
| `elixir_precision` | physical crit (`combat_physcrit`) +4 |
| `elixir_mysticism` | Magic +3, Willpower +3 |
| `elixir_savior` | physical, spell, and mental resist +4 (`combat_physresist`, `combat_spellresist`, `combat_mentalresist`) |
| `elixir_mastery` | stat pool +4 |
| `elixir_explosive_force` | spell crit (`combat_spellcrit`) +4 |
| `elixir_serendipity` | Luck +5 |

## Preset bundles

`GET /builder/presets/{context}/index.json?v=<engineKey>`, where `context` is
`early|mid|late` or `early-adept|mid-adept|late-adept`.

Category IDs are engine talent-type IDs and contain `/` (`spell/fire`). The URL
slug replaces every `/` with `-` (`spell/fire` → `spell-fire`); the generator
fails if two category IDs produce the same slug. The `bundle` field in the
index is authoritative for clients; clients must not derive the slug.

```ts
interface PresetIndex {
  schema: 1;
  engine: EngineIdentity;
  preset: PresetId;
  adept: boolean;
  // Synthetic context used by advanced-display descriptions. Added in Wave 7;
  // clients must tolerate its absence and fall back to single-level bundles.
  context?: {
    player: Record<string, unknown>;
    derived: Record<string, unknown>;
  };
  categories: Array<{
    id: string;
    name: string;
    type: string;
    generic: boolean;
    talentCount: number;
    bundle: string; // relative URL
  }>;
}
```

`GET /builder/presets/{context}/context.json?v=<engineKey>` returns the
synthetic render context for that preset. It is not a character document and
exists so `/talents` can render the five-value advanced display against the
selected preset without creating a character in the client.

```ts
interface PresetRenderContext {
  schema: 1;
  engine: EngineIdentity;
  preset: PresetId;
  adept: boolean;
  context: {
    player: Record<string, unknown>;
    derived: Record<string, unknown>;
  };
}
```

`GET /builder/presets/{context}/category/{categoryId}.json?v=<engineKey>`:

```ts
interface PresetTalentVariant {
  mastery: number;
  effectiveLevel: number;
  description: string; // sanitized HTML, same shape as /talents
  warnings?: string[];
}

interface PresetTalent {
  id: string;
  name: string;
  image?: string;
  points: number;
  mastery: number;       // highest category common mastery
  rawLevel: number;
  effectiveLevel: number;
  description: string;   // highest-mastery description
  warnings?: string[];   // highest-mastery warnings
  masteryVariants?: PresetTalentVariant[];
}

interface PresetCategory {
  schema: 1;
  engine: EngineIdentity;
  preset: PresetId;
  adept: boolean;
  category: Catalog["categories"][number];
  talents: PresetTalent[]; // exactly one entry per talent id
}
```

`talents[]` carries exactly one row per talent ID. When
`category.commonMasteries` has more than one value, `masteryVariants` is present
and contains one entry per value, sorted by ascending `mastery`, each rendered
with the same `rawLevel` and the context's Adept flag. For non-Adept contexts
`effectiveLevel = rawLevel * mastery`; Adept contexts keep current renderer
semantics, where omitting `effective_level` adds `1.5 * mastery`, so
`effectiveLevel = (rawLevel + 1.5) * mastery`. The top-level `mastery`, `effectiveLevel`,
`description`, and `warnings` mirror the highest common mastery. The field is
absent for single-mastery categories. Consumers that read only the top-level
fields keep working.

Preset bundles use the same description format as `/talents`; the frontend
sanitizes before insertion. Static responses carry immutable cache headers.

## Interface behavior

Stable rules for the Wave 6B interaction work, revised by Wave 6C. Copy follows
§Interface copy.

### Navigation and landing route

- The shell brand and document `<title>` are exactly `ToME Live`.
- Search (`#/search`) is the landing route. `/`, an empty hash, and unknown
  top-level entry points resolve to Search.
- Top-level navigation is Search, Character, Sheet, Talents, Prodigies. Import
  is not a navigation item.
- Import is the default tab inside Character (`DEFAULT_CHARACTER_TAB = import`).
  Character always opens on Import; the legacy `#/import` entry point also
  lands on Character → Import.
- While only a preset is browsed (no character document), the Sheet, Talents,
  and Prodigies navigation links are greyed out and point at Character.
- The legacy `#/import` URL redirects to `#/character` and selects the Import
  tab; it must not 404 or leave a stale top-level route.
- Every direct hash URL, including talent deep links (`#/talent/<id>`), still
  loads its target. Do not redirect a direct URL to the landing route.
- Saved characters and presets stay reachable from the character area.
- When the backend is unreachable, routes stay mounted under
  §Backend-down route policy; navigation does not redirect or replace the
  screen.

### Talent and category links

- Canonical talent/category routes are page-native:
  - Search talent: `#/talent/<id>`.
  - Search category: `#/search/category/<path>`.
  - Talents talent: `#/talents/talent/<id>`.
  - Talents category: `#/talents/category/<path>`.
- `#/talents` with no suffix keeps the current default Talents view.
- A page copies its own canonical link. A cross-page action uses the other
  page's canonical link: “View in Search” from Talents and “View in Talents
  page” from Search.
- “Copy deep link” writes the full URL (origin + path + hash) to the clipboard
  with `navigator.clipboard.writeText` when available, then a hidden-textarea /
  `execCommand("copy")` fallback for plain HTTP. It never copies by only
  changing the hash. Success shows “Link copied.”; if both paths fail, expose a
  selectable URL and show “Couldn't copy link.”.
- Direct entry to a talent or category selects it after the catalog/snapshot
  loads. Unknown ids/paths show a clear not-found state without crashing.
  Back/forward works; hovering never pushes a history entry.
- A deep-linked talent opens its expanded category in the Browse scroller with
  the category header visible. Clicking a talent inside Browse must not move
  that scroller: the row is already in view. Opening the first talent in a
  category keeps the category header visible at the top of the detail pane.
- The category name in the detail pane is a button that reveals and expands
  that category in Browse, so the user can recover its position in the list.

### Character chip and current character

- With no document, the chip trigger shows `Presets: <Early|Mid|Late> preset`
  (accessible name matches) and its menu still contains presets, imported
  characters, created characters, and the Adept toggle. The string
  “No character” does not render anywhere in the header.
- With a document, the trigger keeps `Character: <name> · level <n>`.
- At narrow/mobile widths the chip value is never hidden. The trigger and value
  are shrinkable (`min-width: 0`) with ellipsis; the `Preset:` / `Character:`
  label may hide, but the name or preset value may not. Remove the old
  `max-width: 420px` value-hiding rule.
- An imported document exposes “Go to vault” in two places: the chip kebab for
  its imported row (including the current unsaved imported document), and the
  `.character-screen__current` block for the loaded document.
- Both vault links open a new tab with `target="_blank"` and
  `rel="noopener noreferrer"`, have an accessible name that includes the
  character, and are omitted for created/preset documents or URLs that fail the
  canonical `isVaultUrl` check.
- The saved-row `CharacterSummary` carries an optional `vaultUrl?: string`
  derived from `record.doc.vault?.url`, plus optional `identity` and
  `iconLayers` projections from `record.doc.identity` and
  `record.doc.vault?.icon_layers` for the shared avatar. These are display
  projections, not a schema migration or database version bump.

### Import row actions

- The import row is the load affordance: clicking or activating the row loads
  that character (through the replace guard when a document is already loaded).
- The character name is part of the row; it does not open the vault.
- “Go to vault” is a separate control at the right edge, shown only when the
  listing has a vault link. It opens the vault in a new tab and does not load
  the character.
- Row and vault control are separately focusable; no nested links. Enter and
  Space activate the focused control.
- A successful import selects the Character → Import tab, scrolls to the top,
  and reports the existing toast. Import never lands on a different tab.

### Character save and recovery

- The save control is a pill beside the vault link. Its states and labels are
  exact:
  - `data-save-state="unsaved"` — no record for the document's id exists in the
    saved table (new, imported, or a started preset). Label “Save character”;
    accent glow or subtle shimmer.
  - `data-save-state="dirty"` — a saved record exists and `character.dirty` is
    true. Label “Save changes”; normal accent treatment.
  - `data-save-state="saved"` — a saved record exists and `character.dirty` is
    false. Label “Saved”; muted/disabled styling with `aria-disabled="true"`.
- A saved-id lookup decides whether a record exists. The saved table is the
  authority; do not add a boolean to `CharacterStoreState`.
- The header places small `Save` and `Revert` buttons immediately left of the
  character chip whenever a document is loaded with `character.dirty` true.
  They disappear when it becomes clean. Save persists the current document and
  uses the same toast as the Character page. Revert reloads the saved record when
  one exists; otherwise it restores the creation/import baseline (clearing ops,
  overrides, and manual pools while preserving seed ops such as a preset's
  `T_ADEPT`). Both actions increment a shared save revision so the Character
  page's saved-id lookup refreshes without adding a saved flag to the store.
- A dirty document installs a native `beforeunload` handler. The browser owns
  that prompt: the app cannot render the Recover/Discard dialog underneath it or
  learn whether the user chose to leave or stay. The native prompt cannot host
  or report a custom dialog choice.
- On `beforeunload`/`pagehide`, write a synchronous localStorage snapshot of the
  current document. On the next load, if that snapshot exists, show the app's
  own dialog with “Recover unsaved changes” and “Discard”. Recover loads the
  snapshot as a dirty document; Discard deletes it. Clear the snapshot when the
  document is saved or explicitly discarded. Do not add an in-app route guard in
  this wave.

### Saved vault reset and reload

- `Reset to saved vault for <name>` is local and never contacts the network. It
  resets the saved document to its stored vault import by clearing `ops`,
  `overrides`, and manual pools (the existing `resetDoc()` shape) under the same
  UUID.
- `Reload from te4.org vault` is the only action that contacts te4.org. It
  fetches the stored vault URL through `GET /vault?url=…`, rebuilds the document
  with `vaultToCharacterDoc` under the same UUID, and overwrites the
  current/saved document after confirmation.
- The chip's local reset is named “Reset to saved vault” for consistency.
  “Reset to saved” (load the stored record) remains a separate chip action.

### Saved characters

- The saved-row default action is a button labelled exactly “Use”. The identity
  name and background are part of the same Use target; rename, delete, and
  duplicate remain separate explicit controls.
- Saved-row actions stay on the right. Wide rows use a
  `minmax(0, 3fr) minmax(0, 2fr)` two-column grid, so neither the identity nor
  the actions exceed 60% of the row; the actions column may shrink and its
  buttons wrap. Long names wrap inside the identity column. Stack the layout
  only at the narrow breakpoint.
- There is no manual “Refresh saved characters” control. Saved lists refresh on
  mount, after every action, and on window `focus`/`visibilitychange`; the chip
  refreshes its saved rows on the same signals so cross-tab IndexedDB writes
  become visible.

### Charsheet known talents and categories

- The Sheet receives the catalog. Known talents and known categories display
  catalog names, falling back to the ID when a name is absent, and render as
  `talentHref()` / `categoryHref()` links to Search. Keep the ID available in
  the link title or accessible text.

### Permanent actions

- The “Permanent actions” entry point is in the Character page action row beside
  Save and the vault link. The Prodigies page header button is removed. The
  dialog itself is unchanged.

### Preset identity

- Selecting a preset with no character shows `CharacterIdentityView` with
  `source = "preset"` and the primary action “Start from this preset”.
- “Start from this preset” creates a `CharacterDoc` seeded from the preset
  values (`origin = "preset"`) and switches to a normal character header
  (`source = "created"`).
- Preset values are tier-faithful: Early is level 10 with 10 in each core stat,
  Mid is level 25 with 50, Late is level 50 with 100. The backend constants in
  `backend/preset_service.py` (`PRESET_LEVELS`, `PRESET_STATS`) are authoritative.
- A shared frontend helper, `frontend/src/data/presets/seed.ts`, carries the
  three tiers for `builder-state.startPreset` and `buildCreateRequest`. It cites
  the backend symbols and has a unit test pinning all three tiers so drift is
  visible. The Create → Preset path uses the same seed table.
- Preset browsing without starting creates no document and shows no fake
  character name.

### Preset replace while loaded

- Selecting a preset while a `CharacterDoc` exists always opens the existing
  replace-character confirmation, including when it is the document's own
  preset. It is never a silent no-op.
- Confirm uses the established replace path for unsaved work, then shows the
  preset identity with no document. Cancel keeps the current document and
  selection unchanged.
- Preset selection returns to Search only after a confirmed application.
  `setPreset()` returns a `Promise<boolean>`: `true` when the preset was applied
  (including the no-document path), `false` when the replace dialog was
  cancelled. The chip navigates to `#/search` only after `true`, and only when
  the active route is not Search. Existing callers may ignore the promise.

### Adept semantics

- User-facing name is “Adept”, with no other label.
- With no character loaded, Adept switches the preset context between
  `<preset>` and `<preset>-adept`. This changes preset values only: no document,
  no point cost, and no change to preset identity.
- With a character loaded, Adept learns or unlearns the real `T_ADEPT` prodigy
  through `learn_talent`/`unlearn_talent` under the normal prodigy rules and
  point cost. `toggles.adept` remains a projection (see §CharacterDoc).
- If the character cannot take or drop Adept (unknown or invalid), disable the
  control and show a short reason. Prodigy point estimates never block a learn:
  the snapshot may report a negative total after the op. Never simulate a bonus
  level on a loaded character.
- A context change must never show stale description values. The open detail is
  keyed by talent ID plus the active preset/document context; when Adept
  changes the context, the previous detail is not rendered as if it belonged to
  the new context. A loading placeholder may appear; an old value followed by a
  new value is not acceptable. Requests for the same key are deduplicated and
  stale async results are discarded by key.

### Advanced display descriptions

- Talent detail descriptions render in the game's advanced-display style:
  every differing value for raw talent levels 1–5 is visible at once.
- The value matching the character's current raw talent level is bold in the
  description's grouped requirements, the effective-level list, and the scaled
  range/cooldown/cost lines. A talent at raw level 0, a context with no
  character context, a missing level, or a row with a single value has no bold
  value.
- Character mode renders through `/talents` with `show_points: true` and the
  snapshot context. Preset browsing uses the preset's synthetic render context
  endpoint when the backend is up; the committed static category bundle remains
  the single-level fallback when it is not.
- The renderer's `acronym.talent-points` title is the tooltip and its
  `span.talent-point` children mark the five levels. Preserve both through
  sanitization. The scaling extractor will supply richer tooltip data later; do
  not invent formula text in the frontend.
- The detail panel shows the serialized mechanics when present: use mode,
  resource cost, range, cooldown, usage speed, the `Is:` tags (not serialized
  today; omit the row until a backend field exists), requirements (`require`),
  the current raw level, and the unlearn rule from `no_unlearn_last`. For a
  known (`raw > 0`) flagged talent show exactly
  `Normally can't be unlearned.`; describe the in-game restriction without
  disabling the builder's refund controls. It is not a level-1 floor. A raw-0
  flagged talent shows no unlearn sentence. Do not
  condition on class/race source kinds.
- Requirements render as hyphen-prefixed groups with no visible "Requirements"
  heading, for example `- Level 8, 9, 10, 11, 12` and
  `- Willpower 28, 30, 32, 34, 36`. Effective levels render as a plain
  comma-separated number list.
- `require` stays a display-string array; per-level fallback lines preserve
  unparseable special prose instead of being folded into a group.
- `range`, `cooldown`, and `cost` are pre-rendered HTML under `show_points`;
  sanitize them like the description. Effective levels for raw 1–5 are computed
  from `mastery` and the Adept flag, not fetched.
- The `acronym.talent-points` tooltip names the current character or preset
  (`character_name`) instead of the generic “current character” whenever one is
  available.
- These mechanics are a frontend display change only: no backend or schema
  change accompanies them.

### Category advanced controls

- Known and unlearned categories choose their pane from the catalog
  `category.generic` flag alone. Optional source metadata may affect the learn
  affordance or the header prose, but never the pane. Optional class categories
  such as `spell/undead-drake`, `cunning/poisons`, and `cunning/stealth`
  therefore stay in the Class pane instead of being forced into Generic.
- The category header shows the mastery value as `×1.3`, with no visible word
  "Mastery"; the value keeps `aria-label="Mastery ×1.3"`. The overflow menu
  copy is exactly `Invest cat point (+0.2)`.
- Talents chrome does not render `.talents-tile__steppers`,
  `.talents-level__pips`, visible `.talents-level__reason` paragraphs, or any
  `.talents-badge` output. Screen-reader reasons, `aria-describedby`, and live
  announcements remain. The coarse-pointer tile footer `+` remains.
- `.talents-panel__title` and `.talents-group__title` headings are not
  rendered; each section keeps its aria label.
- On desktop the four-column talent grid fills the viewport below the shell
  header and the panels scroll internally. There is no 72vh cap and no
  page-level blank band. Compact keeps a single panel.
- The stat rail replaces the former Stats & pools area. It shows six icons in
  order STR/DEX/CON/MAG/WIL/CUN and six non-editable value boxes, with no pool
  list and no compact pool summary.
- Stat controls: on desktop, left click adds, right click removes, Enter/Space
  adds, and Delete/Backspace removes; hover or focus selects the stat detail.
  A coarse tap opens the stat detail and the tile footer `+` adds. The stat
  detail shows `−` value `+` with no maximum and the in-game description.
- The stat detail is a separate detail-panel mode; selecting a talent returns
  the detail panel to talent detail.
- The six stat controls have hidden accessible names; visible labels remain
  off.
- Stat edit controls use `set_stat` on the `stats` field with only a 1-point
  floor; there is no UI upper bound of 100. Point-pool estimates never block
  stat investment: adding is allowed even when `snapshot.pools.stats` is zero or
  negative, and removing requires a current value above 1.
- Pool totals are estimates only. Category, talent, stat, and prodigy actions
  may take a pool negative; never disable or refuse an action solely because a
  computed remaining-point count is below one.
- The compact stepper becomes Stats / Class / Generic / Details. It renders only
  the four compact tab buttons: no step numbers, no Back/Next controls, and no
  `.talents__step-nav` row. The buttons share one tighter row with reduced
  padding; desktop still hides the stepper.
- The default category UI is a four-column talent grid plus the category
  mastery summary. Each tile shows the talent icon and current/maximum points;
  category description, optional/campaign source text, and hidden-talent counts
  live in the category header tooltip or the detail panel, not the grid body.
- Desktop pointer: left click a tile adds one raw point; right click removes
  one. A blocked action changes nothing and announces its reason (maximum
  reached or category not learned). Pool estimates never block; they may go
  negative.
  `no_unlearn_last` never blocks a builder refund. Clicking the talent name
  opens the detail panel. Hover may preview but must not issue a description
  request per hover.
- Coarse pointer: a tile tap opens the detail panel. Add/remove happens through
  the detail panel's level control and through the tile footer `+`; right-click
  and `contextmenu` removal are disabled unless `matchMedia("(hover: hover)")`
  matches.
- Keyboard: focus selects the tile, Enter/Space adds, Delete/Backspace removes,
  and the explicit `−`/`+` controls stay reachable from the detail panel's level
  control. Every blocked action has a visible or announced reason; never fail
  silently.
- The coarse tile footer `+` keeps `data-testid="talent-add-<id>"`; the detail
  level control keeps `talents-level-minus` / `talents-level-plus`. On coarse
  pointers the detail remove control keeps `data-testid="talent-remove-<id>"`.
  Desktop tests exercise add/remove through the tile container because the
  explicit stepper row is gone.
- “Invest cat point (+0.2)”, “Set exact mastery”, and “Reset category” stay
  behind the three-dot overflow menu.
- The menu opens by click, Enter, or Space; arrow keys move between items;
  Escape closes it and returns focus to the trigger; click outside closes it.
  Menu items invoke the same operations as before.
- Learn/Forget is expressed by the tile add/remove interaction. Do not remove
  the mastery summary or the overflow menu.

### Shared category detail pane

- Search and Talents render one presentational category pane: header
  (type/name), description, mastery summary/control slot, cross-page/copy action
  slot, and the sorted talent list with icons, active highlighting, and
  per-talent context menu. It keeps the active talent scrolled into view.
- The pane accepts callbacks and slots from the page. It does not import the
  Talents model, and it is usable without a character or mastery controls.
- In character mode the pane shows a compact `−` mastery `+` group with the same
  `+0.2` step and bounds as the category overflow menu. Show “Refund cat point
  (-0.2)” when mastery is above the saved/default mastery, and “Invest cat point
  (+0.2)” when below the cap. “Set exact mastery” and “Reset category” stay in
  the grid overflow menu; do not add a second spent-point counter.
- The category detail menu copies the page-native category link and offers the
  cross-page action. The per-talent menu keeps “Copy deep link” and the
  cross-page action.
- The talent context menu no longer contains mastery radios or talent-level
  radios. Do not render a context menu when it has no actions. Existing keyboard
  operation (click/Enter/Space, arrows, Escape, outside click) is unchanged.

### Talents layout and states

- On desktop the stat rail is roughly 9.5–10.5rem wide with a two-column,
  three-row grid of ~44px icons and tighter gaps; the class/generic columns keep
  their space and the description column grows. Mobile keeps the 3×2 rail and
  44px touch targets. At 761px and 1280px the tab fills the viewport and panels
  scroll internally.
- Stat values render as the current integer value only. The imported base value
  is resolved but intentionally hidden for now. Stats always render as integers:
  imported fractional values (curse power, multiplicative talents) are truncated
  to match the game sheet's `%d` display.
- `.talents-level` contents are centered while the value stays readable and the
  step buttons keep their tap-target size.
- A learned tile is any talent with `raw > 0`, including 5/5, and uses a gentle
  blue border. The gold/accent maxed border is removed. Zero, disabled, and
  unaffordable states stay distinct, as do selection and keyboard focus.
  `no_unlearn_last` does not add a tile note or red border, and never blocks
  unlearning; only the detail mechanics explain it.
- `settings.hoverDelayMs` delays mouse-enter talent and stat previews.
  Keyboard focus and click are immediate. Cancel a pending preview on leave,
  click, unmount, and selection change. Hover never issues a description
  request per mouse event. Where Search has no single-talent preview, either
  wire a delayed highlight or update the Options copy so the setting does not
  imply a preview that does not exist.
- Mechanics render in this order: current raw level; hyphen-prefixed
  requirement groups; `Effective talent level:` followed by the comma-separated
  values; then mode, cost, range, cooldown, usage speed, and the unlearn note.
  The “Effective talent level:” label is on the left inside
  `talent-detail__effective-levels`. Remove the separate standalone effective
  line. Keep current-level bolding and the grouped-requirement fallback.
- The compact Talents stepper is four tabs only (Stats / Class / Generic /
  Details), with no step-number circles, no Back/Next row, and no
  `.talents__step-nav`. Desktop still hides it; `aria-current="step"` and
  keyboard behavior are unchanged.

### Search left pane and scope

- Expanded Browse talent rows show a 40px talent icon before the name. The fuzzy
  result list keeps its existing icon.
- Category preview icons are 28px `talentImageUrl()` images with lazy loading,
  `decoding="async"`, and explicit dimensions. All four previews stay visible
  on mobile; the smaller tiles leave room for the category name.
- Adept moves into a right-side action slot in `search-filters__header`; the
  search input header keeps only the query. There is exactly one Adept control,
  and it wraps with the scope controls at mobile widths instead of floating.
- Both Browse icon sizes scale the same 64px source PNGs. The request/byte cost
  is recorded in `docs/builder-perf.md`. No separate 32px icon set ships; the
  tometips 32px source remains the follow-up.

## Static frontend data

Wave 6A ships the catalog and selected preset bundles as lazy static frontend
data. The frontend **prefers static data in every environment**; backend
`/builder/catalog` and `/builder/presets/*` remain available for Early/Mid
fallback, diagnostics, and other clients. Static data is not a service worker
and is not an offline/PWA promise; the static frontend still has to be served.

### Layout and manifest

Committed under `frontend/public/builder-data/`:

```text
manifest.json
catalog.json
presets/
  late/index.json
  late/category/<slug>.json
  late-adept/index.json
  late-adept/category/<slug>.json
```

`manifest.json` is the only unversioned entry point. Its proposed shape:

```ts
interface StaticDataManifest {
  schema: 1;
  engine: EngineIdentity;
  dataVersion: string; // sha256 over catalog + all preset files
  catalog: { path: string; bytes: number; sha256: string };
  presetContexts: PresetContext[]; // contexts present in this build
  presets: Record<string, {
    index: { path: string; bytes: number; sha256: string };
    categories: Record<string, { path: string; bytes: number; sha256: string }>;
  }>;
}
```

Rules:

- Canonical JSON: sorted keys, two-space indent, UTF-8, one trailing newline.
- No absolute paths, per-run timestamps, or environment-specific values.
  Identity is `dataVersion`, not wall-clock time.
- `catalog.json` and each `index.json` carry the same `engine` block; it must
  match `manifest.engine`.
- Static files are URL-addressed relative to the app:
  `import.meta.env.BASE_URL + "builder-data/"`. The manifest is fetched with
  `cache: "no-cache"`; every data file is fetched with
  `?v=<dataVersion>` to survive stale Pages caches. Never use root-absolute
  `/builder-data/...`.
- Category bundles load lazily; the search index stays client-built from the
  catalog.
- Selecting a talent opens its whole category in the detail pane, sorted by
  tier (1→4) with every description expanded; the selected talent is
  highlighted.
- Static data is validated by the generator's `--verify` mode, not by
  `backend/tools/validate_fixtures.py` fixture names.

### Backend-down route policy

When the backend is unreachable, the interface preserves work and marks data
stale instead of replacing the screen.

- Routes stay mounted. A failed health probe or request may mark data stale,
  disable an engine-only action, and show a local error, but it must not unmount
  the route, clear a loaded document, clear the import field or listing, clear
  saved rows, or reset the selected preset. Engine-dependent effects continue to
  gate requests on `backendStatus === "up"`.
- Preserve the last good catalog, preset index, detail, saved rows, loaded
  document, and import form/list state across failures. Do not clear an existing
  listing when a refresh fails.
- The shell renders one banner while `backendStatus === "down"`:
  “Backend offline — some descriptions and snapshots may be out of date.”
  There is no full-screen route guard for backend-down or backend-unknown.
  Screen-local copy is limited to the specific missing content (for example a
  talent description that cannot be rendered), not another global outage panel.
- `unknown` at boot is a quiet checking state, not an outage. Do not flash the
  down banner before the first probe resolves.
- Late and Late-Adept Search, Browse, Results, category expansion, and filters
  stay usable from static data.
- Early and Mid contexts are **not** statically cached in Wave 6A. The UI must
  not silently switch presets; it offers an explicit "switch to Late" action.
- Character, Import, Sheet, Talents, and Prodigies keep their mounted state, but
  engine-only actions are disabled with a local reason until recovery. Talent
  detail is disabled; a result click shows "descriptions unavailable" without
  making a backend request.
- Import keeps its field and listing; no new `/vault` or `/players*` requests are
  attempted while the backend is confirmed down. The next user action after
  recovery continues from the same state.
- The banner clears on a successful `/health` probe. Recovery on focus/online
  and the next user action re-enables backend features without a reload.
- Engine mismatch keeps its separate blocking message (§Images and engine
  mismatch).

### Images and engine mismatch

- Talent icons (`images/talents/`) and class icons (`images/class-icons/`) are
  static frontend assets resolved through `BASE_URL`.
- Doll layers (`images/gfx-*`) are backend-served at `/images/gfx-*` from
  `DOLL_IMAGES_DIR`; the frontend resolves them through `VITE_IMAGE_BASE`,
  defaulting to same-origin. The full doll set stays on the backend; the
  frontend build does not copy `gfx-*`.
- If static data's `engine` differs from the backend `/health` engine identity,
  Search stays available but Character, Import, Sheet, Talents, and Prodigies
  are disabled with a mismatch banner.

## Random character

`GET /builder/random-character?campaign=Maj%27Eyal`:

```ts
interface RandomCharacter {
  race: string;
  subrace: string;
  class: string;
  subclass: string;
  sex: "Male" | "Female";
  name: string;
  campaign: Campaign;
  difficulty: string;
  permadeath: string;
}
```

Must exclude class `Adventurer` and subclass `Wanderer`, and must respect the
campaign's descriptor choices.

## Vault additions

`GET/POST /vault` keeps its current response and adds:

```ts
character: {
  name?: string;          // bare name
  raw_label?: string;     // "Bluff the level 38 Cornac Rogue"
  undead?: boolean;
  antimagic_adept?: boolean; // best effort
}
base?: {
  stats: Partial<Record<Stat, number>>;
  // The vault sheet's parenthesised `(base N)` values. `stats` stays the
  // imported display anchor; `base_stats` is display-only.
  base_stats?: Partial<Record<Stat, number>>;
  inc_stats: Partial<Record<Stat, number>>;
  talents: Record<string, number>;
  // Vault display names until the importer remaps them to category IDs.
  talents_types: Record<string, { known: boolean; mastery: number }>;
  permanent_items: string[];
};
// Top-level vault doll layers, in stacking order. Each entry is a local image
// path (`/images/gfx-tome/...`, `/images/gfx-ashes/...`, or another DLC
// prefix); absent when the vault page has no `div.chardoll`. Not part of
// `player` or `derived`.
icon_layers?: string[];
talent_categories: Array<{
  name: string;
  known: boolean;
  mastery: number;
  talents: Array<{ name: string; id: string | null; raw_level: number; effective_level: number }>;
}>
```

`GET /players/{username}/characters` adds parsed `name`, `level`, `race`,
`class` while keeping `character_name`.

## Errors

```json
{ "error": "human-readable message", "code": "stable_code" }
```

Status codes: 400 validation, 404 unknown endpoint/talent, 409 stale document,
413 oversized batch, 503 worker unavailable, 504 timeout.

Every error body carries both fields. Known codes: `not_found`,
`invalid_request`, `invalid_vault_url`, `vault_not_found`,
`vault_upstream_error`, `timeout`, `internal_error`, `characters_error`, plus the
worker-pool codes. `/vault` predates the shape but now emits it too, so clients
never need to parse a raw body.

## Cache keys

- Catalog/index: `version + dlcHash`.
- Preset bundle: `version + dlcHash + preset + adept + categoryId`.
- Snapshot: hash of canonical `CharacterDoc`.
- Rendered talent: `version + dlcHash + contextKey + talentId + mastery +
  rawLevel + effectiveLevel + showPoints + adept + rendererOptions`.

## Fixtures

Required generated fixtures:

- `backend/fixtures/catalog.json` (T0.4, promoted by T1.3)
- `backend/fixtures/snapshot-late.json` (T0.3, promoted by T2.1)
- `backend/fixtures/preset-late.json` (T0.5)
- `backend/fixtures/preset-late-category-spell-fire.json` (T0.5)
- `backend/fixtures/random-character.json` (T1.5)
- `backend/fixtures/vault-example.json` (T1.1)
- `frontend/fixtures/` copies or imports generated by
  `backend/tools/export_frontend_fixtures.py` (T1.9)

Fixtures must be regenerated when the engine/DLC set changes. Frontend agents
must be able to run without ToME by using these fixtures.

### Validator

```sh
python3 backend/tools/validate_fixtures.py --check
```

The validator is stdlib-only and scans `backend/fixtures/` and
`frontend/fixtures/` for `*.json` files (dotfiles such as `.gitkeep` are
ignored). Filenames select the schema:

| Filename pattern | Schema |
| --- | --- |
| `catalog.json`, `catalog-*.json` | §Catalog |
| `snapshot.json`, `snapshot-*.json` | §Snapshot |
| `preset-*-category*.json` | §Preset bundles `PresetCategory` |
| `preset-*.json` (no `category`) | §Preset bundles `PresetIndex` |
| `random-character*.json` | §Random character (object or array) |
| `vault-*.json` | §Vault additions (full `/vault` response) |
| `character-*.json` | §CharacterDoc |

Exit-code contract:

- `0` — every recognised fixture validates; no fixtures present also passes.
- `1` — at least one fixture is invalid. Each failure prints one line:
  `file:json-path: message` (for example
  `catalog.json:$.engine.version: missing required string`).
- `2` — bad command line or a `--dir` directory that does not exist.

Filenames with no registered schema print `warn: file:$: unknown fixture
name` and do not fail the run, so new fixtures can land before their schema
does. Add a schema to `backend/tools/validate_fixtures.py` in the same task
that introduces a new fixture name.

## Change log

- **2026-12-10 (W11 follow-up)** — Swapped the Browse icon sizes: category
  previews are now 28px and expanded talent-row icons are 40px, both still
  using the 64px source PNGs. The row icon fits inside the 3rem talent row.
  All four category previews stay visible on mobile; the earlier two-preview
  hide rule is removed.
- **2026-12-10 (W11.1)** — Wave 11 interface revision: page-native
  `#/talents/talent/<id>` and `#/talents/category/<path>` routes with
  cross-page “View in Search” / “View in Talents page” actions; copy actions
  write the full URL to the clipboard with a plain-HTTP fallback. Search and
  Talents share one presentational category pane with `−`/`+` mastery controls
  in character mode and no mastery/level radios in the talent context menu.
  Mechanics order is current raw level, requirement groups, “Effective talent
  level:”, then the rest; the standalone effective line is removed. The
  desktop stat rail is ~9.5–10.5rem with current integer values (no base
  parentheses), integral values without `.0`, and centered level controls. Learned tiles (`raw > 0`,
  including 5/5) use gentle blue instead of gold, and hover previews honor
  `hoverDelayMs`. The compact stepper is four tabs only. Search adds talent
  icons to Browse rows, keeps 64px category icons, and moves Adept into the
  scope header. Saved rows use 60/40 columns with wrapping actions. No
  endpoint, fixture, or JSON shape changed.
- **2026-12-10 (W10.1)** — Wave 10 interface revision: import returns to
  Character → Import; the chip keeps its value visible at mobile widths; a
  confirmed preset selection returns to Search. Save pill states are
  `unsaved` (“Save character”), `dirty` (“Save changes”), and `saved` (“Saved”),
  with existence derived from the saved table. Dirty documents use a native
  `beforeunload` prompt plus a synchronous localStorage snapshot and a next-load
  “Recover unsaved changes”/“Discard” dialog; the native prompt is browser-owned
  and cannot host or report a custom choice. Local “Reset to saved vault” (no
  network; clears `ops`, `overrides`, and manual pools under the same UUID) is
  split from network “Reload from te4.org vault”; saved rows use “Use”, keep
  actions right-aligned, and refresh on mount/actions/focus/visibilitychange
  with no manual Refresh. Charsheet known talents/categories use catalog names
  linked to Search. `no_unlearn_last` is carried in `Catalog.talents` as an
  in-game restriction; the builder still allows refunds, with
  `Normally can't be unlearned.` only for `raw > 0`.
  The twelve elixirs are added to `CharacterDoc.toggles`, `CharacterOp`, and
  `Catalog.permanentActions`; permanent actions move to the Character action
  row, and the title is “ToME Live”. No endpoint path changed; new elixir flags
  absent from older documents read as false.
- **2026-12-09 (W9.1)** — Wave 9 interface revision: pane selection uses
  catalog `category.generic` alone so optional class categories stay Class;
  talents chrome drops steppers, pips, visible reasons, and badges while
  keeping screen-reader reasons, `aria-describedby`, live announcements, and the
  coarse tile footer `+`; the category header shows `×1.3` and the menu item is
  `Invest cat point (+0.2)`; the desktop grid fills the viewport with internally
  scrolling panels; the stat rail replaces Stats & pools with six
  `set_stat`-backed boxes (bounds 1–100); requirements render as grouped hyphen
  lines and the current raw level is bold in grouped requirements, effective
  levels, and scaled range/cooldown/cost. No endpoint, fixture, or JSON shape
  changed.
- **2026-12-06 (W7.1)** — advanced-display descriptions: optional
  `PresetIndex.context` (`player` + `derived`) for five-value rendering;
  `GET /builder/presets/{context}/context.json` fallback for indexes without
  inline context; detail descriptions use `show_points: true`, preserve the
  `acronym.talent-points` tooltip, and bold the current raw level 1–5. Static
  Late/Late-Adept indexes include the context.
- **2026-12-04 (W6C.1)** — Wave 6C revision: Search is the landing route and
  Import is Character's default tab (legacy `#/import` redirects); no empty
  “No character” chip (active preset label instead); tier-faithful preset seeds
  (10/25/50 level, 10/50/100 core stats) via a shared frontend helper; identity
  words collapse adjacent duplicates; “Go to vault” on chip/current surfaces for
  imported characters plus optional `CharacterSummary.vaultUrl`; backend-down
  policy preserves mounted routes/state with one shell banner; Adept context
  changes never show stale descriptions. No endpoint, JSON fixture, or
  `CharacterDoc` shape changed.
- **2026-12-03 (W6B.5b)** — added optional `CharacterDoc.vaultDerived`
  (imported display anchor plus import-time snapshot baseline) and the
  `anchor + (current - baseline)` display rule. No endpoint or fixture change.
- **2026-12-03 (W6B.1)** — added §Interface copy, §Character identity view
  (derived display shape only), and §Interface behavior; documented import
  default routing, import rows, preset identity/replace, Adept semantics, and
  category overflow controls. No JSON shape, fixture, or endpoint changed.
- **2026-12-03 (W6A.1)** — added the §Static frontend data manifest/layout and
  backend-down policy; added optional `PresetTalent.masteryVariants` (top-level
  preset talent fields still mirror the highest mastery); documented the image
  origin split and engine-mismatch rule. Wave 6A static coverage is Late and
  Late-Adept only. Existing shapes are unchanged.
- **2026-12-03 (T5.8)** — `/vault` errors now use the §Errors envelope with a
  stable `code`; documented the code set. No other shape changed.
- **2026-11-29 (T0.1)** — contract frozen. No shape changes were needed for
  Wave 0/1. Added the §Fixtures validator subsection and the exit-code
  contract; added `backend/fixtures/` and `frontend/fixtures/` placeholders.
