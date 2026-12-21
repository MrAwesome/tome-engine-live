/**
 * Character page subtabs.
 *
 * The screen owns the tab state; this module keeps the ids and the accessible
 * labels together. Character always opens on Import.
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

export function isCharacterTabId(value: unknown): value is CharacterTabId {
  return CHARACTER_TABS.some((tab) => tab.id === value);
}
