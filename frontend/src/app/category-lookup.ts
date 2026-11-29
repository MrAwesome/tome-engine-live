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
  for (const category of catalog.categories) {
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
