# Builder contract

Status: frozen after T0.1 (2026-11-29).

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
  };
  ops: CharacterOp[];
  overrides: {
    derived: Record<string, number>;
    effective_levels: Record<string, number>;
    mastery: Record<string, number>;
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
  };
  vault?: {
    url: string;
    raw_label: string;
    game_version: string;
    addons: string[];
    imported_at: string;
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
  (Christmas, ring, Adept passive fix) use a `toggle` op; Heart, elixirs,
  Antimagic, and orbs use `permanent_action`; Adept uses
  `learn_talent`/`unlearn_talent` for `T_ADEPT`.
- `pools.mode = "manual"` replaces displayed remaining values only.
- `overrides` never pretend to be engine state.
- Names may duplicate; `id` is the key.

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
        | "antimagic" | "antimagic_adept"
        | "orb_undeath" | "orb_dragon" | "orb_elements" | "orb_destruction";
      roll?: number[] }
  | { op: "set_override"; target: "derived" | "effective_levels" | "mastery"; id: string; value: number }
  | { op: "clear_override"; target: "derived" | "effective_levels" | "mastery"; id: string }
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
    talentIds: string[];          // tier order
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
hidden/debug content.

`optionalCategories[].eligibility`, when present, is the display name of the
birth descriptor that enables the category (for example `"Sun Paladin"`). It is
set for class-evolution categories from engine `is_class_evolution`/quest guards
and a curated allowlist; entries without it stay ungated. Frontends must hide a
gated entry when the character's subclass or subrace does not match the named
descriptor.

`backend/data/internal_talents.json` lists the catalog talent ids whose display
names do not resolve. Frontends use it to filter those ids from search and
availability without engine access.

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

`GET /builder/presets/{context}/category/{categoryId}.json?v=<engineKey>`:

```ts
interface PresetCategory {
  schema: 1;
  engine: EngineIdentity;
  preset: PresetId;
  adept: boolean;
  category: Catalog["categories"][number];
  talents: Array<{
    id: string;
    name: string;
    image?: string;
    points: number;
    mastery: number;
    rawLevel: number;
    effectiveLevel: number;
    description: string; // sanitized HTML, same shape as /talents
    warnings?: string[];
  }>;
}
```

Preset bundles use the same description format as `/talents`; the frontend
sanitizes before insertion. Static responses carry immutable cache headers.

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

- **2026-12-03 (T5.8)** — `/vault` errors now use the §Errors envelope with a
  stable `code`; documented the code set. No other shape changed.
- **2026-11-29 (T0.1)** — contract frozen. No shape changes were needed for
  Wave 0/1. Added the §Fixtures validator subsection and the exit-code
  contract; added `backend/fixtures/` and `frontend/fixtures/` placeholders.
