/**
 * Browse tree model for the Search tab.
 *
 * Contract: `docs/builder-contract.md` §Catalog and §Preset bundles. The preset
 * index is authoritative for which categories exist in the current preset; the
 * catalog supplies display metadata, talent order, and source kinds. Rows use
 * fixed heights so the category list can be windowed without measuring DOM.
 */

import type {
  Catalog,
  PresetCategory,
  PresetContext,
  PresetIndex,
  SourceKind,
} from "../../../lib/types";
import {
  isSearchCategoryVisible,
  isSearchTalentVisible,
  type VisibilityOptions,
} from "../filters/availability";

export const ICON_PREVIEW_COUNT = 4;
export const TYPE_ROW_HEIGHT = 44;
export const CATEGORY_ROW_HEIGHT = 84;
export const TALENT_ROW_HEIGHT = 48;
export const BODY_PADDING = 8;
export const BODY_MESSAGE_HEIGHT = 64;

export interface BrowseIcon {
  id: string;
  name: string;
  image?: string;
}

export interface BrowseCategory {
  id: string;
  name: string;
  type: string;
  generic: boolean;
  description: string;
  talentCount: number;
  sourceKinds: SourceKind[];
  commonMasteries: number[];
  minLevel?: number;
  icons: BrowseIcon[];
}

export interface BrowseTypeGroup {
  type: string;
  categories: BrowseCategory[];
  talentCount: number;
}

export interface BrowseBadge {
  kind: SourceKind;
  label: string;
  optional: boolean;
}

export type BrowseBodyState =
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "ready"; talents: PresetCategory["talents"] };

export interface BrowseBodyEntry {
  context: PresetContext;
  body: BrowseBodyState;
}

export type BrowseBodyMap = Partial<Record<string, BrowseBodyEntry>>;

export type BrowseRow =
  | {
      kind: "type";
      key: string;
      top: number;
      height: number;
      type: string;
      categoryCount: number;
      talentCount: number;
    }
  | {
      kind: "category";
      key: string;
      top: number;
      height: number;
      category: BrowseCategory;
    }
  | {
      kind: "body";
      key: string;
      top: number;
      height: number;
      categoryId: string;
      body: BrowseBodyState;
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

/**
 * Display-only trainer name for one category. Do not use this as a category
 * name; it replaces only the trainer word in that category's optional badge.
 */
const TRAINER_LABEL_OVERRIDES: Readonly<Record<string, string>> = {
  "race/parasite": "omnomnom",
};

function badgeLabel(kind: SourceKind, categoryId?: string): string {
  const fallback = SOURCE_LABELS[kind] ?? kind;
  if (kind !== "optional-trainer" || !categoryId) return fallback;

  const override = TRAINER_LABEL_OVERRIDES[categoryId];
  return override ? `Optional · ${override}` : fallback;
}

/** Human-readable badge list for a category's source kinds. */
export function sourceBadges(
  kinds: SourceKind[],
  categoryId?: string,
): BrowseBadge[] {
  const seen = new Set<SourceKind>();
  const badges: BrowseBadge[] = [];

  for (const kind of kinds) {
    if (seen.has(kind)) continue;
    seen.add(kind);
    badges.push({
      kind,
      label: badgeLabel(kind, categoryId),
      optional: kind.startsWith("optional-"),
    });
  }

  return badges;
}

/** `wild-gift` -> `Wild Gift`, `base` -> `Base`. */
export function typeLabel(type: string): string {
  return type
    .split("-")
    .filter((part) => part.length > 0)
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
}

function talentIcons(
  categoryId: string,
  catalogTalentsById: Map<string, Catalog["talents"][number]>,
  catalogTalentsByCategory: Map<string, Catalog["talents"]>,
  talentIds: string[] | undefined,
  options: VisibilityOptions,
): BrowseIcon[] {
  const ordered = (talentIds ?? (catalogTalentsByCategory.get(categoryId) ?? []).map((talent) => talent.id))
    .filter((id) => isSearchTalentVisible({ id, categoryId }, options));

  return ordered
    .slice(0, ICON_PREVIEW_COUNT)
    .map((id) => {
      const talent = catalogTalentsById.get(id);
      return {
        id,
        name: talent?.name ?? id,
        image: talent?.image,
      };
    });
}

/**
 * Group the preset index by category type, enriching each entry with catalog
 * metadata. Categories without catalog metadata still render: the index is the
 * source of truth for the visible set. Advanced-only families are skipped unless
 * the caller opts in.
 */
export function buildBrowseTree(
  catalog: Catalog,
  index: PresetIndex,
  options: VisibilityOptions = {},
): BrowseTypeGroup[] {
  const catalogCategories = new Map(
    catalog.categories.map((category) => [category.id, category]),
  );
  const catalogTalentsById = new Map(
    catalog.talents.map((talent) => [talent.id, talent]),
  );
  const catalogTalentsByCategory = new Map<string, Catalog["talents"]>();

  for (const talent of catalog.talents) {
    const bucket = catalogTalentsByCategory.get(talent.categoryId);
    if (bucket) {
      bucket.push(talent);
    } else {
      catalogTalentsByCategory.set(talent.categoryId, [talent]);
    }
  }

  const groups = new Map<string, BrowseCategory[]>();

  for (const entry of index.categories) {
    if (!isSearchCategoryVisible(entry.id, options)) continue;

    const meta = catalogCategories.get(entry.id);
    const type = entry.type || meta?.type || "other";
    // Engine-declared placeholder types (for example `cunning/stealth-base`)
    // have no talents and would only open an empty bucket.
    const indexTalentCount = Math.max(
      0,
      entry.talentCount ?? meta?.talentIds.length ?? 0,
    );
    if (indexTalentCount === 0) continue;

    const hiddenTalents = (meta?.talentIds ?? []).filter(
      (id) => !isSearchTalentVisible({ id, categoryId: entry.id }, options),
    ).length;
    const category: BrowseCategory = {
      id: entry.id,
      name: entry.name || meta?.name || entry.id,
      type,
      generic: entry.generic || meta?.generic || false,
      description: meta?.description ?? "",
      talentCount: Math.max(0, indexTalentCount - hiddenTalents),
      sourceKinds: meta?.sourceKinds ?? [],
      commonMasteries: meta?.commonMasteries ?? [1.0],
      minLevel: meta?.min_lev,
      icons: talentIcons(
        entry.id,
        catalogTalentsById,
        catalogTalentsByCategory,
        meta?.talentIds,
        options,
      ),
    };

    const bucket = groups.get(type);
    if (bucket) {
      bucket.push(category);
    } else {
      groups.set(type, [category]);
    }
  }

  return [...groups.entries()]
    .sort(([left], [right]) => left.localeCompare(right))
    .map(([type, categories]) => ({
      type,
      categories: [...categories].sort(
        (left, right) =>
          left.name.localeCompare(right.name) || left.id.localeCompare(right.id),
      ),
      talentCount: categories.reduce((total, category) => total + category.talentCount, 0),
    }));
}

export function flattenCategories(tree: BrowseTypeGroup[]): BrowseCategory[] {
  return tree.flatMap((group) => group.categories);
}

function bodyHeight(body: BrowseBodyState): number {
  if (body.status !== "ready") return BODY_MESSAGE_HEIGHT;
  return BODY_PADDING * 2 + Math.max(1, body.talents.length) * TALENT_ROW_HEIGHT;
}

export interface BrowseRowOptions {
  expanded: ReadonlySet<string>;
  bodies: BrowseBodyMap;
  context: PresetContext;
}

/**
 * Flatten the grouped tree into fixed-height rows. Collapsed categories add no
 * body row, which is what keeps talent rows unmounted until expansion.
 */
export function buildBrowseRows(
  tree: BrowseTypeGroup[],
  { expanded, bodies, context }: BrowseRowOptions,
): BrowseRow[] {
  const rows: BrowseRow[] = [];
  let top = 0;

  for (const group of tree) {
    rows.push({
      kind: "type",
      key: `type:${group.type}`,
      top,
      height: TYPE_ROW_HEIGHT,
      type: group.type,
      categoryCount: group.categories.length,
      talentCount: group.talentCount,
    });
    top += TYPE_ROW_HEIGHT;

    for (const category of group.categories) {
      rows.push({
        kind: "category",
        key: `category:${category.id}`,
        top,
        height: CATEGORY_ROW_HEIGHT,
        category,
      });
      top += CATEGORY_ROW_HEIGHT;

      if (!expanded.has(category.id)) continue;

      const entry = bodies[category.id];
      // During a preset/Adept switch the previous ready body stays visible
      // until the replacement resolves. `CategoryBrowser` only swaps its body
      // context after the async load, so this render happens at least once
      // before that effect runs.
      const body: BrowseBodyState =
        entry?.context === context
          ? entry.body
          : entry?.body.status === "ready"
            ? entry.body
            : { status: "loading" };
      const height = bodyHeight(body);

      rows.push({
        kind: "body",
        key: `body:${category.id}`,
        top,
        height,
        categoryId: category.id,
        body,
      });
      top += height;
    }
  }

  return rows;
}

export function browseTotalHeight(rows: BrowseRow[]): number {
  const last = rows[rows.length - 1];
  return last ? last.top + last.height : 0;
}
