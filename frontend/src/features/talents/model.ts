/**
 * Talents tab model.
 *
 * Contract: `docs/builder-contract.md` §Snapshot/§Catalog/§CharacterDoc/
 * §CharacterOp; plan §6.5 and §7.4. Everything here is pure so the React tab can
 * stay a projection of one snapshot plus a callback that appends ops.
 *
 * Protection note: ToME's `no_unlearn_last` is not part of the catalog contract
 * yet. The generated fixtures therefore contain no flag, but this module reads
 * the engine spelling (`no_unlearn_last`) and the camel-case alias when a future
 * generator adds it. Plan §7.4 only protects class/race-granted last points;
 * other flagged talents stay editable with a warning.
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

type CatalogTalent = Catalog["talents"][number] & {
  /** Engine spelling; optional until the catalog generator emits it. */
  no_unlearn_last?: boolean;
  /** Forward-compatible alias used by newer generators. */
  noUnlearnLast?: boolean;
};

type CatalogCategory = Catalog["categories"][number];
type OptionalCategory = Catalog["optionalCategories"][number];

export type TalentProtection = "none" | "protected" | "warning";
export type PointDirection = "add" | "remove";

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
  sourceKinds: SourceKind[];
  canAdd: boolean;
  canRemove: boolean;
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

export interface GrantedTalentView {
  id: string;
  name: string;
  categoryId: string | null;
  sourceId: string;
  sourceName: string;
  learned: boolean;
}

export interface GrantedCategoryView {
  id: string;
  name: string;
  sourceId: string;
  sourceName: string;
}

export interface GrantedView {
  talents: GrantedTalentView[];
  categories: GrantedCategoryView[];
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
  granted: GrantedView;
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

export function sourceLabel(kind: SourceKind): string {
  return SOURCE_LABELS[kind] ?? kind;
}

export function formatMastery(mastery: number): string {
  const rounded = Math.round(mastery * 100) / 100;
  return `×${Number.isInteger(rounded) ? rounded.toFixed(1) : String(rounded)}`;
}

export function hasNoUnlearnLast(talent: CatalogTalent): boolean {
  return talent.no_unlearn_last === true || talent.noUnlearnLast === true;
}

/**
 * Last-point protection.
 *
 * Only raw level 1 is protected. A talent is "class/race granted" when either
 * the talent or its category carries a class/race source kind. Optional-only
 * grants remain removable, with a warning shown in the tab.
 */
export function talentProtection(
  talent: CatalogTalent,
  category: CatalogCategory | undefined,
  raw: number,
): TalentProtection {
  if (raw > 1 || !hasNoUnlearnLast(talent)) return "none";

  const kinds = new Set<SourceKind>([
    ...talent.sourceKinds,
    ...(category?.sourceKinds ?? []),
  ]);
  return kinds.has("class") || kinds.has("race") ? "protected" : "warning";
}

export function protectionMessage(protection: TalentProtection): string | null {
  switch (protection) {
    case "protected":
      return "The last point is protected: this talent is granted by a class or race category.";
    case "warning":
      return "This talent normally cannot be unlearned below 1 in game; removing its last point is a builder-only change.";
    default:
      return null;
  }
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
    return {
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
      sourceKinds: talent.sourceKinds,
      canAdd: categoryKnown && raw < talent.points,
      canRemove: raw > 0 && protection !== "protected",
      protection,
      protectionMessage: protectionMessage(protection),
    };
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

  for (const id of Object.keys(doc.base.talents_types)) add(id);
  for (const id of Object.keys(snapshot.known.categories)) add(id);
  for (const category of catalog.categories) add(category.id);

  return order;
}

function buildGrantedView(
  catalog: Catalog,
  snapshot: Snapshot,
): GrantedView {
  const sourceIds = new Set(snapshot.prodigies.known);
  if (snapshot.prodigies.ringGranted) {
    sourceIds.add(snapshot.prodigies.ringGranted);
  }

  const talents: GrantedTalentView[] = [];
  const categories: GrantedCategoryView[] = [];
  const seenTalents = new Set<string>();
  const seenCategories = new Set<string>();
  const talentsById = new Map(catalog.talents.map((talent) => [talent.id, talent]));
  const categoriesById = new Map(
    catalog.categories.map((category) => [category.id, category]),
  );

  for (const prodigy of catalog.prodigies) {
    if (!sourceIds.has(prodigy.id)) continue;

    for (const talentId of prodigy.grantedTalents ?? []) {
      if (seenTalents.has(talentId)) continue;
      seenTalents.add(talentId);
      const talent = talentsById.get(talentId);
      talents.push({
        id: talentId,
        name: talent?.name ?? talentId,
        categoryId: talent?.categoryId ?? null,
        sourceId: prodigy.id,
        sourceName: prodigy.name,
        learned: (snapshot.known.talents[talentId] ?? 0) > 0,
      });
    }

    for (const categoryId of prodigy.grantedCategories ?? []) {
      if (seenCategories.has(categoryId)) continue;
      seenCategories.add(categoryId);
      categories.push({
        id: categoryId,
        name: categoriesById.get(categoryId)?.name ?? categoryId,
        sourceId: prodigy.id,
        sourceName: prodigy.name,
      });
    }
  }

  return { talents, categories };
}

export function buildTalentBoard(
  catalog: Catalog,
  snapshot: Snapshot,
  doc: CharacterDoc,
): TalentBoard {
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
    granted: buildGrantedView(catalog, snapshot),
  };
}

/** Hidden talents stay out of the ordinary list unless the character knows one. */
export function visibleTalents(category: CategoryView): TalentView[] {
  return category.talents.filter((talent) => !talent.hidden || talent.raw > 0);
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
  if (talent.protection === "protected") {
    return {
      op: null,
      nextRaw: talent.raw,
      reason: talent.protectionMessage,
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
  const isClass = (category: CategoryView) =>
    !category.generic && !category.isOptional;

  return {
    classKnown: board.known.filter(isClass),
    classUnknown: board.unknown.filter(isClass),
    genericKnown: board.known.filter((category) => !isClass(category)),
    genericUnknown: board.unknown.filter((category) => !isClass(category)),
  };
}
