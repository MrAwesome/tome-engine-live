/**
 * Search availability scope.
 *
 * Contract: `docs/builder-contract.md` §Catalog; plan §6.2/§6.8. Preset mode has
 * no character, so scope filtering cannot know availability or knowledge. The
 * UI therefore forces `all` until a character document exists.
 */

import type { CharacterDoc } from "../../../lib/types";

export const SEARCH_SCOPES = ["available", "known", "all"] as const;

export type SearchScope = (typeof SEARCH_SCOPES)[number];

export const DEFAULT_SEARCH_SCOPE: SearchScope = "available";

/** Scope used while browsing presets, where there is no character document. */
export const PRESET_SEARCH_SCOPE: SearchScope = "all";

export const SEARCH_SCOPE_LABELS: Record<SearchScope, string> = {
  available: "Available",
  known: "Known",
  all: "All",
};

export const SEARCH_SCOPE_DESCRIPTIONS: Record<SearchScope, string> = {
  available: "Class/race and optional trees for this campaign",
  known: "Only categories and talents this character has learned",
  all: "Every category and talent in the catalog",
};

export function isSearchScope(value: unknown): value is SearchScope {
  return (
    typeof value === "string" &&
    (SEARCH_SCOPES as readonly string[]).includes(value)
  );
}

/**
 * Resolve the effective scope. No character always wins over the requested
 * scope so callers cannot accidentally show a character-only filter in preset
 * mode.
 */
export function resolveSearchScope(
  requested: SearchScope | null | undefined,
  character: CharacterDoc | null | undefined,
): SearchScope {
  if (!character) return PRESET_SEARCH_SCOPE;
  return requested ?? DEFAULT_SEARCH_SCOPE;
}
