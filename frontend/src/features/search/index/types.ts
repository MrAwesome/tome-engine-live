/**
 * Fuzzy search result shapes shared by the index, the worker protocol, and the
 * Search screen.
 *
 * Matching covers talent names, talent IDs, and the display name of the
 * category each talent belongs to (plus category names/IDs themselves).
 */

export type SearchEntityKind = "talent" | "category";

/** How the query matched an indexed field. Lower tiers are fuzzy fallbacks. */
export type SearchMatchKind = "exact" | "prefix" | "substring" | "fuzzy";

export type SearchFieldKind = "name" | "id" | "category";

export interface SearchHit {
  kind: SearchEntityKind;
  /** Talent ID or category ID, depending on `kind`. */
  id: string;
  /** Display label: talent name or category name. */
  label: string;
  /** Owning category, for both talents and category entries. */
  categoryId: string;
  categoryName: string;
  /** Score used by the index; higher is better. */
  score: number;
  match: SearchMatchKind;
  matchedField: SearchFieldKind;
  /** Edit distance for a fuzzy match; undefined for exact/substring matches. */
  distance?: number;
}

export interface SearchOptions {
  /** Maximum number of hits. Defaults to 50. */
  limit?: number;
}
