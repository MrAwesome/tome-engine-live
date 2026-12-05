/**
 * Character page subtabs and their remembered active tab.
 *
 * The screen owns the tab state; this module keeps the ids, the accessible
 * labels, and the best-effort `localStorage` boundary together so tests can
 * inject storage and private-browsing failures stay harmless.
 */

export type CharacterTabId = "create" | "import" | "saved";

export interface CharacterTab {
  id: CharacterTabId;
  label: string;
}

export const CHARACTER_TABS: ReadonlyArray<CharacterTab> = [
  { id: "create", label: "Create" },
  { id: "import", label: "Import" },
  { id: "saved", label: "Saved" },
];

export const DEFAULT_CHARACTER_TAB: CharacterTabId = "import";
export const CHARACTER_TAB_STORAGE_KEY = "tome-builder.character-tab";

export interface CharacterTabStorage {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
}

export function getCharacterTabStorage(): CharacterTabStorage | null {
  try {
    if (typeof window === "undefined") return null;
    return window.localStorage;
  } catch {
    return null;
  }
}

export function isCharacterTabId(value: unknown): value is CharacterTabId {
  return CHARACTER_TABS.some((tab) => tab.id === value);
}

export function readRememberedCharacterTab(
  storage: CharacterTabStorage | null = getCharacterTabStorage(),
  fallback: CharacterTabId = DEFAULT_CHARACTER_TAB,
): CharacterTabId {
  if (!storage) return fallback;

  try {
    const stored = storage.getItem(CHARACTER_TAB_STORAGE_KEY);
    return isCharacterTabId(stored) ? stored : fallback;
  } catch {
    return fallback;
  }
}

export function rememberCharacterTab(
  tab: CharacterTabId,
  storage: CharacterTabStorage | null = getCharacterTabStorage(),
): void {
  if (!storage) return;

  try {
    storage.setItem(CHARACTER_TAB_STORAGE_KEY, tab);
  } catch {
    // Preferences are best-effort; quota/private-mode failures are harmless.
  }
}
