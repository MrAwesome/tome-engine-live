/**
 * Contract types for the builder.
 *
 * Source of truth: `docs/builder-contract.md`. Keep this file verbatim with the
 * contract; feature folders import from here instead of re-declaring shapes.
 */

export type Campaign = "Maj'Eyal" | "Orcs";
export type PresetId = "early" | "mid" | "late";
export type Stat = "str" | "dex" | "mag" | "wil" | "cun" | "con" | "lck";
export type SourceKind =
  | "class" | "race" | "optional-escort" | "optional-quest"
  | "optional-prodigy" | "optional-trainer" | "optional-campaign";

export interface EngineIdentity {
  version: string;          // "1.7.6"
  dlcs: string[];           // sorted display names or ids
  dlcHash: string;          // stable hash used in cache keys
}

export interface CharacterDoc {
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
    /** Stat value inside the vault sheet's `(base N)` suffix. */
    base_stats?: Partial<Record<Stat, number>>;
    inc_stats: Partial<Record<Stat, number>>;
    talents: Record<string, number>;  // raw levels
    talents_types: Record<string, { known: boolean; mastery: number }>;
    permanent_items: string[];        // e.g. ORB_UNDEATH
    /** Imported final healing factor; raw actor input. */
    healing_factor?: number;
  };
  ops: CharacterOp[];
  overrides: {
    derived: Record<string, number>;
    effective_levels: Record<string, number>;
    mastery: Record<string, number>;
    /** Manual raw player attribute overrides (life_regen, speeds, ...). */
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
    /** Ordered back-to-front local doll layers captured from the vault. */
    icon_layers?: string[];
  };
  /** Imported vault display values and their import-time engine baseline. */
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

export type CharacterOp =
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

export interface Snapshot {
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

export interface Catalog {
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
    /** This talent ends its row in the game's four-column talent grid. */
    levelup_screen_break_line?: boolean;
    /** A known talent with this flag is never refundable. */
    no_unlearn_last?: boolean;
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
    /** Birth descriptor required by a class-evolution prodigy. */
    classEvolution?: string;
  }>;
  optionalCategories: Array<{
    id: string;
    name: string;
    source: SourceKind;
    campaigns: Campaign[];
    eligibility?: string;          // human-readable note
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

export interface PresetIndex {
  schema: 1;
  engine: EngineIdentity;
  preset: PresetId;
  adept: boolean;
  /** Synthetic render context for advanced-display descriptions. */
  context?: PresetRenderContext["context"];
  categories: Array<{
    id: string;
    name: string;
    type: string;
    generic: boolean;
    talentCount: number;
    bundle: string; // relative URL
  }>;
}

export interface PresetRenderContext {
  schema: 1;
  engine: EngineIdentity;
  preset: PresetId;
  adept: boolean;
  context: {
    player: Record<string, unknown>;
    derived: Record<string, unknown>;
  };
}

export interface PresetTalentVariant {
  mastery: number;
  effectiveLevel: number;
  description: string; // sanitized HTML, same shape as /talents
  warnings?: string[];
}

export interface PresetTalent {
  id: string;
  name: string;
  image?: string;
  points: number;
  mastery: number; // highest category common mastery
  rawLevel: number;
  effectiveLevel: number;
  description: string; // highest-mastery description
  warnings?: string[]; // highest-mastery warnings
  masteryVariants?: PresetTalentVariant[];
}

export interface PresetCategory {
  schema: 1;
  engine: EngineIdentity;
  preset: PresetId;
  adept: boolean;
  category: Catalog["categories"][number];
  talents: PresetTalent[]; // exactly one entry per talent id
}

export interface RandomCharacter {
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

export interface VaultCharacterAdditions {
  name?: string;          // bare name
  raw_label?: string;     // "Bluff the level 38 Cornac Rogue"
  undead?: boolean;
  antimagic_adept?: boolean; // best effort
}

export interface VaultTalentCategory {
  name: string;
  known: boolean;
  mastery: number;
  talents: Array<{ name: string; id: string | null; raw_level: number; effective_level: number }>;
}

/** Preset URL context: a preset id with the optional Adept suffix. */
export type PresetContext = PresetId | `${PresetId}-adept`;

/** Where the character header's identity comes from. */
export type CharacterSource = "created" | "imported" | "saved" | "preset";

/** Doll inputs for the shared identity avatar, derived from a document. */
export interface CharacterIdentityAvatar {
  race: string;
  subrace: string;
  /** Subclass when present, otherwise the class. */
  characterClass: string;
  sex: "Male" | "Female";
  /** Ordered vault layers; omitted when the character has none. */
  layers?: readonly string[];
}

/** Derived display shape for the shared character header (never stored). */
export interface CharacterIdentityView {
  source: CharacterSource;
  id: string | null;
  name: string;
  level: number;
  identityLine: string;
  icon: { src: string; alt: string };
  /** When present, the generated doll replaces `icon` as the identity tile. */
  avatar?: CharacterIdentityAvatar;
}
