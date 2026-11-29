/**
 * Remembered search scope.
 *
 * Plan §6.8 keeps preferences in `localStorage`; the options work owns the full
 * settings object, so this feature stores only its own scope key. Storage
 * boundaries are injectable so tests and private-browsing failures stay pure.
 */

import {
  DEFAULT_SEARCH_SCOPE,
  isSearchScope,
  type SearchScope,
} from "./scope";

export const SEARCH_SCOPE_STORAGE_KEY = "tome-builder.search.scope";

export interface ScopeStorage {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
}

export function getBrowserStorage(): ScopeStorage | null {
  try {
    if (typeof window === "undefined") return null;
    return window.localStorage;
  } catch {
    return null;
  }
}

export function readRememberedScope(
  storage: ScopeStorage | null = getBrowserStorage(),
  fallback: SearchScope = DEFAULT_SEARCH_SCOPE,
): SearchScope {
  if (!storage) return fallback;

  try {
    const stored = storage.getItem(SEARCH_SCOPE_STORAGE_KEY);
    return isSearchScope(stored) ? stored : fallback;
  } catch {
    return fallback;
  }
}

export function rememberScope(
  scope: SearchScope,
  storage: ScopeStorage | null = getBrowserStorage(),
): void {
  if (!storage) return;

  try {
    storage.setItem(SEARCH_SCOPE_STORAGE_KEY, scope);
  } catch {
    // Preferences are best-effort; quota/private-mode failures are harmless.
  }
}
