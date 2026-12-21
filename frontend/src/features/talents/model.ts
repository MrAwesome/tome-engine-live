/**
 * Talents tab model.
 *
 * Contract: `docs/builder-contract.md` §Snapshot/§Catalog/§CharacterDoc/
 * §CharacterOp; plan §6.5 and §7.4. Everything here is pure so the React tab can
 * stay a projection of one snapshot plus a callback that appends ops.
 *
 * Protection: a known (`raw > 0`) talent carrying `no_unlearn_last` is
 * informational only. The engine cannot refund it in-game, but the builder
 * allows unlearning so users can plan alternate builds; the mechanics panel
 * explains the in-game restriction.
 */

import type {
  Catalog,
  CharacterDoc,
  CharacterOp,
  Snapshot,
  SourceKind,
} from "../../lib/types";

export const MASTERY_STEP = 0.2;

const MASTERY_EPSILON = 1e-9;

type CatalogTalent = Catalog["talents"][number];

type CatalogCategory = Catalog["categories"][number];
type OptionalCategory = Catalog["optionalCategories"][number];

export type TalentProtection = "none" | "protected";
export type PointDirection = "add" | "remove";
export type TalentPool = "class" | "generic";
export type TalentTileState =
  | "zero"
  | "learned"
  | "maxed"
  | "unaffordable";

export interface TalentView {
  id: string;
  name: string;
  categoryId: string;
  categoryKnown: boolean;
  tier: number;
  points: number;
  raw: number;
  effective?: number;
  image?: string;
  generic: boolean;
  hidden: boolean;
  /** Mirrors the game's `levelup_screen_break_line` row break. */
  breakLine: boolean;
  sourceKinds: SourceKind[];
  /** Pool this talent charges when its raw level rises. */
  pool: TalentPool;
  poolRemaining: number;
  state: TalentTileState;
  canAdd: boolean;
  canRemove: boolean;
  addBlockedReason: string | null;
  protection: TalentProtection;
  protectionMessage: string | null;
}

export interface CategoryView {
  id: string;
  name: string;
  type: string;
  generic: boolean;
  description: string;
  sourceKinds: SourceKind[];
  optional: OptionalCategory | null;
  isOptional: boolean;
  known: boolean;
  mastery: number;
  defaultMastery: number;
  canLearn: boolean;
  canTrainMastery: boolean;
  canReset: boolean;
  talents: TalentView[];
}

export interface PoolRow {
  key: "stats" | "class" | "generic" | "category" | "prodigy";
  label: string;
  value: number;
}

export interface TalentBoard {
  known: CategoryView[];
  unknown: CategoryView[];
  optional: CategoryView[];
  categoryById: Record<string, CategoryView>;
  talentById: Record<string, TalentView>;
  pools: PoolRow[];
  manualApplied: boolean;
  poolSources: Record<string, number>;
}

export interface TalentPointPlan {
  op: CharacterOp | null;
  nextRaw: number;
  reason: string | null;
}

const POOL_LABELS: Record<PoolRow["key"], string> = {
  stats: "Stat points",
  class: "Class points",
  generic: "Generic points",
  category: "Category points",
  prodigy: "Prodigy points",
};

const SOURCE_LABELS: Record<SourceKind, string> = {
  class: "Class",
  race: "Race",
  "optional-escort": "Optional · escort",
  "optional-quest": "Optional · quest",
  "optional-prodigy": "Optional · prodigy",
  "optional-trainer": "Optional · trainer",
  "optional-campaign": "Optional · campaign",
};

/** Keep in sync with `search/filters/availability.ts` and the catalog. */
const ADVANCED_CATEGORY_IDS: ReadonlySet<string> = new Set([
  "misc/objects",
  "other/objects",
]);

function isAdvancedCategory(categoryId: string): boolean {
  return (
    ADVANCED_CATEGORY_IDS.has(categoryId) ||
    categoryId.startsWith("inscriptions/")
  );
}

/**
 * Display-only trainer name for one category. Do not use this as a category
 * name; it replaces only the trainer word in that category's header prose.
 */
const TRAINER_LABEL_OVERRIDES: Readonly<Record<string, string>> = {
  "race/parasite": "omnomnom",
};

export function sourceLabel(kind: SourceKind, categoryId?: string): string {
  const fallback = SOURCE_LABELS[kind] ?? kind;
  if (kind !== "optional-trainer" || !categoryId) return fallback;

  const override = TRAINER_LABEL_OVERRIDES[categoryId];
  return override ? `Optional · ${override}` : fallback;
}

export function formatMastery(mastery: number): string {
  const rounded = Math.round(mastery * 100) / 100;
  return `×${Number.isInteger(rounded) ? rounded.toFixed(1) : String(rounded)}`;
}

export function hasNoUnlearnLast(talent: CatalogTalent): boolean {
  return talent.no_unlearn_last === true;
}

/**
 * A known `no_unlearn_last` talent carries the informational in-game
 * restriction. Source kinds never change this: Heavy Armour Training,
 * Solipsism, and every optional/DLC talent with the engine flag follow the same
 * rule.
 */
export function talentProtection(
  talent: CatalogTalent,
  _category: CatalogCategory | undefined,
  raw: number,
): TalentProtection {
  if (raw <= 0 || !hasNoUnlearnLast(talent)) return "none";
  return "protected";
}

export function protectionMessage(protection: TalentProtection): string | null {
  return protection === "protected" ? "Normally can't be unlearned." : null;
}

export function categoryIsKnown(
  snapshot: Snapshot,
  doc: CharacterDoc,
  categoryId: string,
): boolean {
  const fromSnapshot = snapshot.known.categories[categoryId];
  if (fromSnapshot) return fromSnapshot.known;
  return doc.base.talents_types[categoryId]?.known ?? false;
}

/**
 * Vault imports used the catalog display label to resolve category names. When
 * two engine categories share a label, the first catalog entry (an empty
 * placeholder such as `cunning/stealth-base`) could claim it. Copy that
 * knowledge onto the category that actually owns the talents so previously
 * imported characters still show their known categories.
 */
function aliasPlaceholderKnowledge(
  catalog: Catalog,
  snapshot: Snapshot,
  doc: CharacterDoc,
): { snapshot: Snapshot; doc: CharacterDoc } {
  const categoriesById = new Map(
    catalog.categories.map((category) => [category.id, category]),
  );
  const knownIds = new Set<string>();
  for (const [id, entry] of Object.entries(snapshot.known.categories)) {
    if (entry.known) knownIds.add(id);
  }
  for (const [id, entry] of Object.entries(doc.base.talents_types)) {
    if (entry?.known) knownIds.add(id);
  }

  const aliases = new Map<string, string>();
  for (const id of knownIds) {
    const category = categoriesById.get(id);
    if (!category || category.talentIds.length > 0) continue;
    const canonical = catalog.categories.find(
      (candidate) =>
        candidate.id !== id &&
        candidate.type === category.type &&
        candidate.name === category.name &&
        candidate.talentIds.length > 0,
    );
    if (canonical) aliases.set(canonical.id, id);
  }
  if (aliases.size === 0) return { snapshot, doc };

  const categories = { ...snapshot.known.categories };
  const types = { ...doc.base.talents_types };
  for (const [canonicalId, placeholderId] of aliases) {
    const snapshotAlias = categories[placeholderId];
    const baseAlias = types[placeholderId];
    if (!categories[canonicalId] && (snapshotAlias || baseAlias)) {
      categories[canonicalId] = {
        known: true,
        mastery: snapshotAlias?.mastery ?? baseAlias?.mastery ?? 1,
      };
    }
    if (!types[canonicalId] && baseAlias) {
      types[canonicalId] = baseAlias;
    }
  }

  return {
    snapshot: { ...snapshot, known: { ...snapshot.known, categories } },
    doc: { ...doc, base: { ...doc.base, talents_types: types } },
  };
}

function currentMastery(
  snapshot: Snapshot,
  doc: CharacterDoc,
  category: CatalogCategory,
): number {
  return (
    doc.overrides.mastery[category.id] ??
    snapshot.known.categories[category.id]?.mastery ??
    doc.base.talents_types[category.id]?.mastery ??
    category.commonMasteries[0] ??
    1
  );
}

function defaultMastery(
  doc: CharacterDoc,
  category: CatalogCategory,
): number {
  return (
    doc.base.talents_types[category.id]?.mastery ??
    category.commonMasteries[0] ??
    1
  );
}

/** One `+0.2` purchase per category, capped against the default mastery. */
export function nextMastery(
  current: number,
  defaultMasteryValue: number,
): number | null {
  const cap = Math.round((defaultMasteryValue + MASTERY_STEP) * 100) / 100;
  if (current >= cap - MASTERY_EPSILON) return null;
  return Math.round(Math.min(cap, current + MASTERY_STEP) * 100) / 100;
}

function buildTalentViews(
  category: CatalogCategory,
  categoryKnown: boolean,
  snapshot: Snapshot,
  talentsById: Map<string, CatalogTalent>,
  catalogTalents: CatalogTalent[],
): TalentView[] {
  const seen = new Set<string>();
  const ordered: CatalogTalent[] = [];

  for (const id of category.talentIds) {
    const talent = talentsById.get(id);
    if (!talent || seen.has(id)) continue;
    seen.add(id);
    ordered.push(talent);
  }
  for (const talent of catalogTalents) {
    if (talent.categoryId !== category.id || seen.has(talent.id)) continue;
    seen.add(talent.id);
    ordered.push(talent);
  }

  return ordered.map((talent) => {
    const raw = snapshot.known.talents[talent.id] ?? 0;
    const protection = talentProtection(talent, category, raw);
    const pool: TalentPool = category.generic ? "generic" : "class";
    const view: TalentView = {
      id: talent.id,
      name: talent.name,
      categoryId: category.id,
      categoryKnown,
      tier: talent.tier,
      points: talent.points,
      raw,
      effective: snapshot.effectiveLevels[talent.id],
      image: talent.image,
      generic: talent.generic,
      hidden: talent.hidden,
      breakLine: talent.levelup_screen_break_line === true,
      sourceKinds: talent.sourceKinds,
      pool,
      poolRemaining: snapshot.pools[pool],
      state: raw === 0 ? "zero" : "learned",
      canAdd: false,
      canRemove: false,
      addBlockedReason: null,
      protection,
      protectionMessage: protectionMessage(protection),
    };

    // Derive both capabilities from the same planner the tab uses, so the tile
    // state, the disabled controls, and the click handler never disagree.
    const addPlan = planTalentPoint(view, "add");
    const removePlan = planTalentPoint(view, "remove");
    view.canAdd = addPlan.op !== null;
    view.addBlockedReason = addPlan.reason;
    view.canRemove = removePlan.op !== null;
    view.state = talentTileState(view);
    return view;
  });
}

function makeCategoryView(
  category: CatalogCategory,
  optional: OptionalCategory | null,
  snapshot: Snapshot,
  doc: CharacterDoc,
  talentsById: Map<string, CatalogTalent>,
  catalogTalents: CatalogTalent[],
): CategoryView {
  const known = categoryIsKnown(snapshot, doc, category.id);
  const mastery = currentMastery(snapshot, doc, category);
  const baseMastery = defaultMastery(doc, category);
  return {
    id: category.id,
    name: category.name,
    type: category.type,
    generic: category.generic,
    description: category.description,
    sourceKinds: category.sourceKinds,
    optional,
    isOptional: optional !== null,
    known,
    mastery,
    defaultMastery: baseMastery,
    canLearn: !known,
    canTrainMastery: known && nextMastery(mastery, baseMastery) !== null,
    canReset: known,
    talents: buildTalentViews(
      category,
      known,
      snapshot,
      talentsById,
      catalogTalents,
    ),
  };
}

function syntheticOptionalCategory(optional: OptionalCategory): CatalogCategory {
  return {
    id: optional.id,
    name: optional.name,
    type: "optional",
    generic: true,
    description: optional.description,
    talentIds: [],
    commonMasteries: [1.0],
    sourceKinds: [optional.source],
  };
}

function categoryOrder(
  snapshot: Snapshot,
  doc: CharacterDoc,
  catalog: Catalog,
): string[] {
  const order: string[] = [];
  const seen = new Set<string>();

  const add = (id: string) => {
    if (seen.has(id)) return;
    seen.add(id);
    order.push(id);
  };

  // The catalog keeps the engine's talent-type load order, which is the order
  // the in-game level-up and character sheets use. Document/snapshot ids are
  // only a fallback for a category the catalog no longer carries.
  for (const category of catalog.categories) add(category.id);
  for (const id of Object.keys(doc.base.talents_types)) add(id);
  for (const id of Object.keys(snapshot.known.categories)) add(id);

  return order;
}

export function buildTalentBoard(
  catalog: Catalog,
  snapshot: Snapshot,
  doc: CharacterDoc,
): TalentBoard {
  const knowledge = aliasPlaceholderKnowledge(catalog, snapshot, doc);
  snapshot = knowledge.snapshot;
  doc = knowledge.doc;
  const talentsById = new Map<string, CatalogTalent>(
    catalog.talents.map((talent) => [talent.id, talent as CatalogTalent]),
  );
  const optionalById = new Map(
    catalog.optionalCategories.map((optional) => [optional.id, optional]),
  );
  const categoriesById = new Map(
    catalog.categories.map((category) => [category.id, category as CatalogCategory]),
  );

  const known: CategoryView[] = [];
  const unknown: CategoryView[] = [];
  const optional: CategoryView[] = [];
  const viewById: Record<string, CategoryView> = {};
  const talentById: Record<string, TalentView> = {};

  const remember = (view: CategoryView) => {
    viewById[view.id] = view;
    for (const talent of view.talents) talentById[talent.id] = talent;
  };

  for (const id of categoryOrder(snapshot, doc, catalog)) {
    if (isAdvancedCategory(id)) continue;
    const category = categoriesById.get(id);
    if (!category) continue;

    const optionalEntry = optionalById.get(id) ?? null;
    const view = makeCategoryView(
      category,
      optionalEntry,
      snapshot,
      doc,
      talentsById,
      catalog.talents as CatalogTalent[],
    );
    // Engine placeholder types (`cunning/stealth-base`, `chronomancy/paradox`,
    // ...) declare no talents. Showing them would only add an empty card.
    if (view.talents.length === 0) continue;
    remember(view);

    if (view.known) {
      known.push(view);
    } else if (optionalEntry) {
      optional.push(view);
    } else {
      unknown.push(view);
    }
  }

  for (const optionalEntry of catalog.optionalCategories) {
    if (isAdvancedCategory(optionalEntry.id)) continue;
    if (categoriesById.has(optionalEntry.id) || viewById[optionalEntry.id]) {
      continue;
    }
    const view = makeCategoryView(
      syntheticOptionalCategory(optionalEntry),
      optionalEntry,
      snapshot,
      doc,
      talentsById,
      catalog.talents as CatalogTalent[],
    );
    if (view.talents.length === 0) continue;
    remember(view);
    if (view.known) {
      known.push(view);
    } else {
      optional.push(view);
    }
  }

  return {
    known,
    unknown,
    optional,
    categoryById: viewById,
    talentById,
    pools: (Object.keys(POOL_LABELS) as PoolRow["key"][]).map((key) => ({
      key,
      label: POOL_LABELS[key],
      value: snapshot.pools[key],
    })),
    manualApplied: snapshot.pools.manualApplied,
    poolSources: snapshot.pools.sources,
  };
}

/** Hidden talents stay out of the ordinary list unless the character knows one. */
export function visibleTalents(category: CategoryView): TalentView[] {
  return category.talents.filter((talent) => !talent.hidden || talent.raw > 0);
}

/** Visual state for one grid tile. Blocked addition wins over passive styling. */
export function talentTileState(talent: TalentView): TalentTileState {
  if (talent.points > 0 && talent.raw >= talent.points) return "maxed";
  if (talent.categoryKnown && talent.raw < talent.points && !talent.canAdd) {
    return "unaffordable";
  }
  return talent.raw === 0 ? "zero" : "learned";
}

export function planTalentPoint(
  talent: TalentView,
  direction: PointDirection,
): TalentPointPlan {
  if (direction === "add") {
    if (!talent.categoryKnown) {
      return {
        op: null,
        nextRaw: talent.raw,
        reason: "Learn this category before spending points in its talents.",
      };
    }
    if (talent.raw >= talent.points) {
      return {
        op: null,
        nextRaw: talent.raw,
        reason: `This talent is already at its maximum of ${talent.points} points.`,
      };
    }

    const nextRaw = talent.raw + 1;
    const op: CharacterOp =
      talent.raw === 0
        ? { op: "learn_talent", id: talent.id, level: 1 }
        : { op: "set_talent", id: talent.id, raw: nextRaw };
    return { op, nextRaw, reason: null };
  }

  if (talent.raw <= 0) {
    return {
      op: null,
      nextRaw: 0,
      reason: "This talent has no points to remove.",
    };
  }

  const nextRaw = talent.raw - 1;
  const op: CharacterOp =
    nextRaw === 0
      ? { op: "unlearn_talent", id: talent.id }
      : { op: "set_talent", id: talent.id, raw: nextRaw };
  return { op, nextRaw, reason: null };
}

export function learnCategoryOp(categoryId: string): CharacterOp {
  return { op: "learn_category", id: categoryId };
}

export function trainMasteryOp(category: CategoryView): CharacterOp | null {
  const mastery = nextMastery(category.mastery, category.defaultMastery);
  if (mastery === null) return null;
  return { op: "set_mastery", id: category.id, mastery };
}

export function exactMasteryOp(categoryId: string, mastery: number): CharacterOp | null {
  if (!Number.isFinite(mastery) || mastery < 0) return null;
  return {
    op: "set_mastery",
    id: categoryId,
    mastery: Math.round(mastery * 100) / 100,
  };
}

/**
 * One `−0.2` refund clamped to the saved/default mastery.
 *
 * This changes mastery only. The builder's category pool is derived from
 * character level, so refunding here does not claim a category-pool change.
 */
export function refundMasteryOp(category: CategoryView): CharacterOp | null {
  if (category.mastery <= category.defaultMastery + MASTERY_EPSILON) {
    return null;
  }
  const next = Math.max(
    category.defaultMastery,
    Math.round((category.mastery - MASTERY_STEP) * 100) / 100,
  );
  return { op: "set_mastery", id: category.id, mastery: next };
}

export function resetCategoryOp(categoryId: string): CharacterOp {
  return { op: "reset_category", id: categoryId };
}

/** Grouping for the desktop class and generic panes. */
export function splitCategories(board: TalentBoard): {
  classKnown: CategoryView[];
  classUnknown: CategoryView[];
  genericKnown: CategoryView[];
  genericUnknown: CategoryView[];
} {
  // The catalog `generic` flag alone decides the pane for known and unlearned
  // categories. Optional source metadata (for example `spell/undead-drake`)
  // affects the learn affordance and header prose, never the pane.
  const isClass = (category: CategoryView) => !category.generic;

  // Dedupe so a category that appears in both lists is only spent once.
  const seen = new Set<string>();
  const classUnknown: CategoryView[] = [];
  const genericUnknown: CategoryView[] = [];
  for (const category of [...board.unknown, ...board.optional]) {
    if (seen.has(category.id)) continue;
    seen.add(category.id);
    if (isClass(category)) classUnknown.push(category);
    else genericUnknown.push(category);
  }

  return {
    classKnown: board.known.filter(isClass),
    classUnknown,
    genericKnown: board.known.filter((category) => !isClass(category)),
    genericUnknown,
  };
}
