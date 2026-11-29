/**
 * Result grouping for the Search screen.
 *
 * Plan §6.2: results group by category only while every matching category has
 * at most eight talent hits. A category with more matches would push the group
 * past a glanceable size, so the whole result set becomes a flat list instead.
 * Category hits are navigation entries and never count toward the threshold.
 */

import type { SearchHit } from "../index/types";

/** Maximum number of talent hits in a category before results go flat. */
export const GROUP_THRESHOLD = 8;

export interface SearchResultGroup {
  categoryId: string;
  categoryName: string;
  hits: SearchHit[];
}

export type SearchResultMode = "grouped" | "flat";

export interface GroupedSearchResults {
  mode: SearchResultMode;
  /** Category hits, rendered as category navigation above the talent list. */
  categoryHits: SearchHit[];
  /** Populated in `grouped` mode only. */
  groups: SearchResultGroup[];
  /** Populated in `flat` mode only; score order is preserved. */
  flat: SearchHit[];
  talentCount: number;
}

function normalizeThreshold(threshold: number): number {
  if (!Number.isFinite(threshold)) return GROUP_THRESHOLD;
  return Math.max(0, Math.floor(threshold));
}

/**
 * Split hits into category navigation plus grouped or flat talent results.
 *
 * Group order follows the first (best-ranked) hit in each category, and hits
 * keep the ranking produced by the fuzzy index.
 */
export function groupSearchHits(
  hits: SearchHit[],
  threshold: number = GROUP_THRESHOLD,
): GroupedSearchResults {
  const limit = normalizeThreshold(threshold);
  const categoryHits: SearchHit[] = [];
  const talentHits: SearchHit[] = [];
  const byCategory = new Map<string, SearchResultGroup>();

  for (const hit of hits) {
    if (hit.kind === "category") {
      categoryHits.push(hit);
      continue;
    }

    talentHits.push(hit);
    const group = byCategory.get(hit.categoryId);
    if (group) {
      group.hits.push(hit);
    } else {
      byCategory.set(hit.categoryId, {
        categoryId: hit.categoryId,
        categoryName: hit.categoryName,
        hits: [hit],
      });
    }
  }

  const groups = Array.from(byCategory.values());
  const grouped =
    groups.length > 0 && groups.every((group) => group.hits.length <= limit);

  return {
    mode: grouped ? "grouped" : "flat",
    categoryHits,
    groups: grouped ? groups : [],
    flat: grouped ? [] : talentHits,
    talentCount: talentHits.length,
  };
}
