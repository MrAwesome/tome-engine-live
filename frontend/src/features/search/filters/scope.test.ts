import { describe, expect, it } from "vitest";

import type { CharacterDoc } from "../../../lib/types";
import {
  DEFAULT_SEARCH_SCOPE,
  PRESET_SEARCH_SCOPE,
  isSearchScope,
  resolveSearchScope,
} from "./scope";
import {
  SEARCH_SCOPE_STORAGE_KEY,
  readRememberedScope,
  rememberScope,
  type ScopeStorage,
} from "./storage";

class MemoryStorage implements ScopeStorage {
  values = new Map<string, string>();

  getItem(key: string): string | null {
    return this.values.get(key) ?? null;
  }

  setItem(key: string, value: string): void {
    this.values.set(key, value);
  }
}

const character = { id: "character" } as CharacterDoc;

describe("search scope", () => {
  it("forces All when there is no character", () => {
    expect(resolveSearchScope("known", null)).toBe(PRESET_SEARCH_SCOPE);
    expect(resolveSearchScope(undefined, null)).toBe("all");
    expect(resolveSearchScope("available", character)).toBe("available");
    expect(resolveSearchScope(undefined, character)).toBe(DEFAULT_SEARCH_SCOPE);
  });

  it("validates stored scope values", () => {
    expect(isSearchScope("available")).toBe(true);
    expect(isSearchScope("known")).toBe(true);
    expect(isSearchScope("all")).toBe(true);
    expect(isSearchScope("everything")).toBe(false);
    expect(isSearchScope(null)).toBe(false);
  });
});

describe("remembered search scope", () => {
  it("stores and restores a valid scope", () => {
    const storage = new MemoryStorage();

    expect(readRememberedScope(storage)).toBe(DEFAULT_SEARCH_SCOPE);

    rememberScope("known", storage);

    expect(storage.getItem(SEARCH_SCOPE_STORAGE_KEY)).toBe("known");
    expect(readRememberedScope(storage)).toBe("known");
  });

  it("ignores invalid values and unavailable storage", () => {
    const storage = new MemoryStorage();
    storage.setItem(SEARCH_SCOPE_STORAGE_KEY, "not-a-scope");

    expect(readRememberedScope(storage)).toBe(DEFAULT_SEARCH_SCOPE);
    expect(readRememberedScope(null)).toBe(DEFAULT_SEARCH_SCOPE);
    expect(() => rememberScope("all", null)).not.toThrow();
  });
});
