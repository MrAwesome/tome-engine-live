/**
 * Map vault display labels such as `Wild-gift / Fire drake aspect` onto the
 * engine category IDs used by CharacterDoc (`wild-gift/fire-drake-aspect`).
 *
 * Vault imports are lossy by design; this is the one name-to-ID bridge the
 * importer needs. Catalog type/name pairs are the authoritative source.
 */

import type { Catalog } from "../lib/types";

function normalize(value: string): string {
  return value
    .trim()
    .toLowerCase()
    .replace(/\s*[/\\]\s*/g, "/")
    .replace(/\s+/g, " ")
    .replace(/[-_]+/g, "-")
    .replace(/\s*-\s*/g, "-")
    .replace(/-+/g, "-")
    .replace(/^-|-$/g, "");
}

export type CategoryIdResolver = (name: string) => string | undefined;

export function makeCategoryIdResolver(catalog: Catalog | null): CategoryIdResolver {
  if (!catalog) return () => undefined;

  const index = new Map<string, string>();
  // Display labels can be shared by an engine placeholder type and the real
  // category (`cunning/stealth-base` and `cunning/stealth` are both "stealth").
  // Let the categories that actually hold talents claim those labels first.
  const ordered = [...catalog.categories].sort((left, right) => {
    const leftHasTalents = (left.talentIds?.length ?? 0) > 0 ? 1 : 0;
    const rightHasTalents = (right.talentIds?.length ?? 0) > 0 ? 1 : 0;
    return rightHasTalents - leftHasTalents;
  });
  for (const category of ordered) {
    const candidates = [
      category.id,
      `${category.type} / ${category.name}`,
      `${category.type}/${category.name}`,
      category.name,
    ];
    for (const candidate of candidates) {
      const key = normalize(candidate);
      if (key && !index.has(key)) index.set(key, category.id);
    }
  }

  return (name: string) => index.get(normalize(name));
}
