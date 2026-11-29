/**
 * Character-mode category availability.
 *
 * Contract: `docs/builder-contract.md` §Catalog; plan §2 "Available search",
 * §6.2, and §7.4. Available means every class/race tree for the character's
 * identity plus optional trees learnable in the current campaign, whether or
 * not the character has learned them yet. Known narrows that to learned
 * categories and talents.
 *
 * Optional categories can also appear in class source kinds (`celestial/chants`
 * is both). Their optional source wins for badges and filtering, because it is
 * the more specific explanation of how a non-class character can obtain it.
 */

import type {
  Campaign,
  Catalog,
  CharacterDoc,
  SourceKind,
} from "../../../lib/types";
import {
  DEFAULT_SEARCH_SCOPE,
  resolveSearchScope,
  type SearchScope,
} from "./scope";

type CategoryRecord = Catalog["races"][number]["subraces"][number];
type DescriptorRecord =
  | CategoryRecord
  | Catalog["classes"][number]["subclasses"][number];
type OptionalCategory = Catalog["optionalCategories"][number];

/** Specific optional sources first; class/race are the fallback explanation. */
export const SOURCE_KIND_PRECEDENCE: readonly SourceKind[] = [
  "optional-escort",
  "optional-quest",
  "optional-prodigy",
  "optional-trainer",
  "optional-campaign",
  "class",
  "race",
];

export function sourceKindRank(kind: SourceKind): number {
  const index = SOURCE_KIND_PRECEDENCE.indexOf(kind);
  return index === -1 ? SOURCE_KIND_PRECEDENCE.length : index;
}

/** Pick the most specific source kind from a category's source list. */
export function preferredSourceKind(
  kinds: Iterable<SourceKind>,
): SourceKind | null {
  let best: SourceKind | null = null;
  let bestRank = Number.POSITIVE_INFINITY;

  for (const kind of kinds) {
    const rank = sourceKindRank(kind);
    if (rank < bestRank) {
      best = kind;
      bestRank = rank;
    }
  }

  return best;
}

export interface CategoryAvailability {
  id: string;
  /** In the Available set: known, class/race tree, or campaign optional tree. */
  available: boolean;
  /** Learned category (race/class defaults, import, or category ops). */
  known: boolean;
  /** Comes from the catalog's optional category list for this campaign. */
  optional: boolean;
  /** Optional source when applicable, otherwise the most specific source kind. */
  sourceKind: SourceKind | null;
  /** Raw catalog source kinds, useful for rendering every badge. */
  sourceKinds: SourceKind[];
  /** Campaigns where an optional category is learnable. */
  campaigns: Campaign[];
  eligibility?: string;
}

export interface SearchAvailability {
  /** Effective scope after preset-mode forcing. */
  scope: SearchScope;
  categories: ReadonlyMap<string, CategoryAvailability>;
  availableCategoryIds: ReadonlySet<string>;
  knownCategoryIds: ReadonlySet<string>;
  knownTalentIds: ReadonlySet<string>;
}

function findRaceDescriptor(
  catalog: Catalog,
  identity: CharacterDoc["identity"],
): CategoryRecord | undefined {
  const race = catalog.races.find(
    (entry) =>
      entry.name === identity.race ||
      entry.subraces.some((subrace) => subrace.name === identity.subrace),
  );
  if (!race) return undefined;

  return (
    race.subraces.find((subrace) => subrace.name === identity.subrace) ??
    race.subraces.find((subrace) => subrace.name === identity.race) ??
    race.subraces[0]
  );
}

function findClassDescriptor(
  catalog: Catalog,
  identity: CharacterDoc["identity"],
): DescriptorRecord | undefined {
  const classEntry = catalog.classes.find(
    (entry) =>
      entry.name === identity.class ||
      entry.subclasses.some((subclass) => subclass.name === identity.subclass),
  );
  if (!classEntry) return undefined;

  return (
    classEntry.subclasses.find(
      (subclass) => subclass.name === identity.subclass,
    ) ??
    classEntry.subclasses.find(
      (subclass) => subclass.name === identity.class,
    ) ??
    classEntry.subclasses[0]
  );
}

/**
 * Descriptor defaults are the reset state for `reset_category`. They also seed
 * Available before the character's document/ops override knowledge.
 */
function collectDescriptorCategories(
  catalog: Catalog,
  identity: CharacterDoc["identity"],
): Map<string, boolean> {
  const categories = new Map<string, boolean>();

  const addDescriptor = (descriptor: DescriptorRecord | undefined) => {
    if (!descriptor) return;

    for (const [id, entry] of Object.entries(descriptor.talents_types)) {
      categories.set(id, categories.get(id) === true || entry.known === true);
    }
    for (const [id, entry] of Object.entries(
      descriptor.unlockable_talents_types,
    )) {
      categories.set(id, categories.get(id) === true || entry.known === true);
    }
  };

  addDescriptor(findRaceDescriptor(catalog, identity));
  addDescriptor(findClassDescriptor(catalog, identity));
  return categories;
}

function collectOptionalCategories(
  catalog: Catalog,
  campaign: Campaign,
): Map<string, OptionalCategory> {
  const entries = new Map<string, OptionalCategory>();

  for (const entry of catalog.optionalCategories) {
    if (!entry.campaigns.includes(campaign)) continue;

    const existing = entries.get(entry.id);
    if (
      !existing ||
      sourceKindRank(entry.source) < sourceKindRank(existing.source)
    ) {
      entries.set(entry.id, entry);
    }
  }

  return entries;
}

function applyCategoryOps(
  known: Set<string>,
  character: CharacterDoc,
  descriptorDefaults: Map<string, boolean>,
): void {
  for (const op of character.ops) {
    switch (op.op) {
      case "learn_category":
        known.add(op.id);
        break;
      case "unlearn_category":
        known.delete(op.id);
        break;
      case "reset_category":
        if (descriptorDefaults.get(op.id) === true) {
          known.add(op.id);
        } else {
          known.delete(op.id);
        }
        break;
      default:
        break;
    }
  }
}

function collectKnownTalentIds(character: CharacterDoc): Set<string> {
  const known = new Set<string>();

  for (const [id, level] of Object.entries(character.base.talents)) {
    if (level > 0) known.add(id);
  }

  for (const op of character.ops) {
    switch (op.op) {
      case "learn_talent":
        if (op.level === undefined || op.level > 0) {
          known.add(op.id);
        } else {
          known.delete(op.id);
        }
        break;
      case "unlearn_talent":
        if (op.level === undefined || op.level <= 0) {
          known.delete(op.id);
        } else {
          known.add(op.id);
        }
        break;
      case "set_talent":
        if (op.raw > 0) {
          known.add(op.id);
        } else {
          known.delete(op.id);
        }
        break;
      default:
        break;
    }
  }

  return known;
}

/**
 * Build availability for one character at one scope.
 *
 * A `null` character is preset mode: `scope` is forced to `all`, so the
 * returned predicates include every catalog entry even though no character
 * availability exists.
 */
export function buildSearchAvailability(
  catalog: Catalog,
  character: CharacterDoc | null,
  requestedScope: SearchScope = DEFAULT_SEARCH_SCOPE,
): SearchAvailability {
  const scope = resolveSearchScope(requestedScope, character);
  const descriptorDefaults = character
    ? collectDescriptorCategories(catalog, character.identity)
    : new Map<string, boolean>();
  const mergedCategories = new Map(descriptorDefaults);
  const availableCategoryIds = new Set<string>();
  const knownCategoryIds = new Set<string>();

  for (const [id, known] of descriptorDefaults) {
    availableCategoryIds.add(id);
    if (known) knownCategoryIds.add(id);
  }

  if (character) {
    // The imported/created document is authoritative over descriptor defaults.
    for (const [id, entry] of Object.entries(
      character.base.talents_types,
    )) {
      mergedCategories.set(id, entry.known === true);
      availableCategoryIds.add(id);
      if (entry.known === true) {
        knownCategoryIds.add(id);
      } else {
        knownCategoryIds.delete(id);
      }
    }
    applyCategoryOps(knownCategoryIds, character, descriptorDefaults);
  } else {
    for (const category of catalog.categories) {
      availableCategoryIds.add(category.id);
    }
  }

  const optionalCategories = character
    ? collectOptionalCategories(catalog, character.campaign.world)
    : new Map<string, OptionalCategory>();

  for (const id of optionalCategories.keys()) {
    availableCategoryIds.add(id);
  }

  const catalogCategories = new Map(
    catalog.categories.map((category) => [category.id, category]),
  );
  const allCategoryIds = new Set<string>([
    ...catalogCategories.keys(),
    ...availableCategoryIds,
    ...knownCategoryIds,
    ...optionalCategories.keys(),
  ]);
  const categories = new Map<string, CategoryAvailability>();

  for (const id of allCategoryIds) {
    const meta = catalogCategories.get(id);
    const optional = optionalCategories.get(id);
    const sourceKinds = meta?.sourceKinds ?? [];

    categories.set(id, {
      id,
      available: character ? availableCategoryIds.has(id) : true,
      known: knownCategoryIds.has(id),
      optional: optional !== undefined,
      sourceKind: optional
        ? optional.source
        : preferredSourceKind(sourceKinds),
      sourceKinds,
      campaigns: optional ? [...optional.campaigns] : [],
      eligibility: optional?.eligibility,
    });
  }

  return {
    scope,
    categories,
    availableCategoryIds,
    knownCategoryIds,
    knownTalentIds: character
      ? collectKnownTalentIds(character)
      : new Set<string>(),
  };
}

export function categoryMatchesScope(
  availability: SearchAvailability,
  categoryId: string,
): boolean {
  switch (availability.scope) {
    case "all":
      return true;
    case "known":
      return availability.knownCategoryIds.has(categoryId);
    case "available":
      return availability.availableCategoryIds.has(categoryId);
  }
}

export function talentMatchesScope(
  availability: SearchAvailability,
  talent: { id: string; categoryId: string },
): boolean {
  if (availability.scope === "all") return true;
  if (availability.knownTalentIds.has(talent.id)) return true;
  if (availability.scope === "known") return false;
  return availability.availableCategoryIds.has(talent.categoryId);
}

export function filterCategoriesForScope<T extends { id: string }>(
  categories: Iterable<T>,
  availability: SearchAvailability,
): T[] {
  return [...categories].filter((category) =>
    categoryMatchesScope(availability, category.id),
  );
}

export function filterTalentsForScope<
  T extends { id: string; categoryId: string },
>(talents: Iterable<T>, availability: SearchAvailability): T[] {
  return [...talents].filter((talent) =>
    talentMatchesScope(availability, talent),
  );
}
