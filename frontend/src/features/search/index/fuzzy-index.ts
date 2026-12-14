/**
 * In-memory fuzzy index for the builder catalog.
 *
 * The index is intentionally dependency-free: it is built inside the fuzzy
 * Web Worker from `/builder/catalog` and answers the Search screen's queries.
 * Talent name, talent ID, and category name are indexed separately so a query
 * can match any of them while the result still identifies the owning category.
 *
 * Ranking tiers are exact -> prefix -> substring -> fuzzy. Fuzzy matching only
 * kicks in when no literal match exists and is bounded by the query length, so
 * short queries do not fan out into unrelated talent names.
 */

import type { Catalog } from "../../../lib/types";
import type {
  SearchFieldKind,
  SearchHit,
  SearchMatchKind,
  SearchOptions,
} from "./types";

const DEFAULT_LIMIT = 50;

const MATCH_BASE: Record<"exactWhole" | "exactToken" | "prefix" | "substring" | "fuzzy", number> = {
  exactWhole: 1000,
  exactToken: 950,
  prefix: 800,
  substring: 600,
  fuzzy: 400,
};

const FIELD_BONUS: Record<SearchFieldKind, number> = {
  name: 30,
  id: 20,
  category: 10,
};

/** Remove accents and collapse case so `Urh'Rok` matches `urhrok`. */
function normalizeText(value: string): string {
  return value
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase();
}

/** Separator-free form used for exact and substring matching. */
export function normalizeQuery(value: string): string {
  return normalizeText(value).replace(/[^a-z0-9]+/g, "");
}

function tokenize(value: string): string[] {
  return normalizeText(value)
    .split(/[^a-z0-9]+/)
    .filter((token) => token.length > 0);
}

/** Bounded edit distance: up to two typos for longer terms, fewer for short. */
function maxTypoDistance(length: number): number {
  if (length <= 3) return 0;
  if (length <= 5) return 1;
  return 2;
}

/**
 * Optimal-string-alignment edit distance (Levenshtein plus adjacent
 * transpositions) with an upper bound. Returns `max + 1` once exceeded.
 */
function editDistance(a: string, b: string, max: number): number {
  if (a === b) return 0;
  if (Math.abs(a.length - b.length) > max) return max + 1;

  const aLength = a.length;
  const bLength = b.length;
  let beforePrevious = Array<number>(bLength + 1).fill(0);
  let previous = Array<number>(bLength + 1);
  let current = Array<number>(bLength + 1);

  for (let column = 0; column <= bLength; column += 1) {
    previous[column] = column;
  }

  for (let row = 1; row <= aLength; row += 1) {
    current[0] = row;
    let rowMinimum = row;

    for (let column = 1; column <= bLength; column += 1) {
      const substitutionCost = a.charCodeAt(row - 1) === b.charCodeAt(column - 1) ? 0 : 1;
      let distance = Math.min(
        previous[column] + 1,
        current[column - 1] + 1,
        previous[column - 1] + substitutionCost,
      );

      if (
        row > 1 &&
        column > 1 &&
        a.charCodeAt(row - 1) === b.charCodeAt(column - 2) &&
        a.charCodeAt(row - 2) === b.charCodeAt(column - 1)
      ) {
        distance = Math.min(distance, beforePrevious[column - 2] + 1);
      }

      current[column] = distance;
      if (distance < rowMinimum) rowMinimum = distance;
    }

    if (rowMinimum > max) return max + 1;

    const recycled = beforePrevious;
    beforePrevious = previous;
    previous = current;
    current = recycled;
  }

  return previous[bLength];
}

interface IndexField {
  kind: SearchFieldKind;
  compact: string;
  tokens: string[];
}

interface IndexEntry {
  kind: SearchHit["kind"];
  id: string;
  label: string;
  categoryId: string;
  categoryName: string;
  fields: IndexField[];
}

interface FieldMatch {
  match: SearchMatchKind;
  matchedField: SearchFieldKind;
  score: number;
  distance?: number;
}

function createField(kind: SearchFieldKind, value: string): IndexField | null {
  const compact = normalizeQuery(value);
  if (!compact) return null;
  return { kind, compact, tokens: tokenize(value) };
}

function matchField(field: IndexField, query: string): FieldMatch | null {
  const fieldBonus = FIELD_BONUS[field.kind];

  if (field.compact === query) {
    return {
      match: "exact",
      matchedField: field.kind,
      score: MATCH_BASE.exactWhole + fieldBonus,
    };
  }

  if (field.tokens.includes(query)) {
    return {
      match: "exact",
      matchedField: field.kind,
      score: MATCH_BASE.exactToken + fieldBonus,
    };
  }

  if (field.compact.startsWith(query)) {
    const extraCharacters = field.compact.length - query.length;
    return {
      match: "prefix",
      matchedField: field.kind,
      score: MATCH_BASE.prefix + fieldBonus - Math.min(50, extraCharacters),
    };
  }

  const substringAt = field.compact.indexOf(query);
  if (substringAt >= 0) {
    return {
      match: "substring",
      matchedField: field.kind,
      score: MATCH_BASE.substring + fieldBonus - Math.min(50, substringAt * 2),
    };
  }

  const allowedDistance = maxTypoDistance(query.length);
  if (allowedDistance === 0) return null;

  let bestDistance = allowedDistance + 1;
  let bestTokenLength = 0;

  for (const token of field.tokens) {
    if (token.length === 0) continue;
    if (Math.abs(token.length - query.length) > allowedDistance) continue;

    const distance = editDistance(query, token, allowedDistance);
    if (
      distance < bestDistance ||
      (distance === bestDistance && token.length < bestTokenLength)
    ) {
      bestDistance = distance;
      bestTokenLength = token.length;
    }
  }

  if (bestDistance > allowedDistance) return null;

  const lengthPenalty = Math.min(
    20,
    Math.abs(bestTokenLength - query.length) * 5,
  );

  return {
    match: "fuzzy",
    matchedField: field.kind,
    score:
      MATCH_BASE.fuzzy +
      fieldBonus -
      bestDistance * 25 -
      lengthPenalty,
    distance: bestDistance,
  };
}

function compareHits(a: SearchHit, b: SearchHit): number {
  if (b.score !== a.score) return b.score - a.score;
  if (a.kind !== b.kind) return a.kind === "category" ? -1 : 1;
  if (a.label.length !== b.label.length) return a.label.length - b.label.length;

  const byLabel = a.label.localeCompare(b.label);
  return byLabel !== 0 ? byLabel : a.id.localeCompare(b.id);
}

export class FuzzySearchIndex {
  readonly talentCount: number;
  readonly categoryCount: number;
  private readonly entries: IndexEntry[];

  constructor(catalog: Catalog) {
    this.talentCount = catalog.talents.length;

    const categoriesById = new Map(
      catalog.categories.map((category) => [category.id, category]),
    );
    const talentCategoryIds = new Set(
      catalog.talents.map((talent) => talent.categoryId),
    );

    const entries: IndexEntry[] = [];

    for (const category of catalog.categories) {
      // Engine placeholder types (`cunning/stealth-base`, `chronomancy/paradox`,
      // ...) list no talents. A category hit that opens an empty pane only
      // wastes a result slot.
      if (
        category.talentIds.length === 0 &&
        !talentCategoryIds.has(category.id)
      ) {
        continue;
      }

      const fields = [
        createField("name", category.name),
        createField("id", category.id),
      ].filter((field): field is IndexField => field !== null);

      entries.push({
        kind: "category",
        id: category.id,
        label: category.name,
        categoryId: category.id,
        categoryName: category.name,
        fields,
      });
    }

    this.categoryCount = entries.filter(
      (entry) => entry.kind === "category",
    ).length;

    for (const talent of catalog.talents) {
      const category = categoriesById.get(talent.categoryId);
      const categoryName = category?.name ?? talent.categoryId;
      const fields = [
        createField("name", talent.name),
        createField("id", talent.id),
        createField("category", categoryName),
      ].filter((field): field is IndexField => field !== null);

      entries.push({
        kind: "talent",
        id: talent.id,
        label: talent.name,
        categoryId: talent.categoryId,
        categoryName,
        fields,
      });
    }

    this.entries = entries;
  }

  search(query: string, options: SearchOptions = {}): SearchHit[] {
    const normalizedQuery = normalizeQuery(query);
    if (!normalizedQuery) return [];

    const requestedLimit = options.limit ?? DEFAULT_LIMIT;
    const limit = Number.isFinite(requestedLimit)
      ? Math.max(0, Math.floor(requestedLimit))
      : DEFAULT_LIMIT;
    if (limit === 0) return [];

    const hits: SearchHit[] = [];

    for (const entry of this.entries) {
      let best: FieldMatch | null = null;

      for (const field of entry.fields) {
        const match = matchField(field, normalizedQuery);
        if (match && (!best || match.score > best.score)) {
          best = match;
        }
      }

      if (!best) continue;

      hits.push({
        kind: entry.kind,
        id: entry.id,
        label: entry.label,
        categoryId: entry.categoryId,
        categoryName: entry.categoryName,
        score: best.score,
        match: best.match,
        matchedField: best.matchedField,
        distance: best.distance,
      });
    }

    hits.sort(compareHits);
    return hits.slice(0, limit);
  }
}

export function buildSearchIndex(catalog: Catalog): FuzzySearchIndex {
  return new FuzzySearchIndex(catalog);
}
