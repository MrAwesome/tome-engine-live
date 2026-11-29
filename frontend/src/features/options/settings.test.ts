import { afterEach, describe, expect, it } from "vitest";

import {
  DEFAULT_FUZZY_THRESHOLD,
  DEFAULT_GROUP_THRESHOLD,
  DEFAULT_HOVER_DELAY_MS,
  DEFAULT_SEARCH_SCOPE,
  DEFAULT_SETTINGS,
  SETTINGS_STORAGE_KEY,
  SETTINGS_VERSION,
  defaultSettings,
  loadSettings,
  normalizeSettings,
  parseSettings,
  resetSettings,
  resolveSettingsStorage,
  saveSettings,
  serializeSettings,
  type SettingsStorage,
  updateSettings,
} from "../../lib/settings";

interface MemoryStorage extends SettingsStorage {
  data: Map<string, string>;
}

function createMemoryStorage(initial: Record<string, string> = {}): MemoryStorage {
  const data = new Map(Object.entries(initial));
  return {
    data,
    getItem: (key) => data.get(key) ?? null,
    setItem: (key, value) => {
      data.set(key, value);
    },
    removeItem: (key) => {
      data.delete(key);
    },
  };
}

function brokenStorage(): SettingsStorage {
  return {
    getItem() {
      throw new Error("storage blocked");
    },
    setItem() {
      throw new Error("storage blocked");
    },
    removeItem() {
      throw new Error("storage blocked");
    },
  };
}

afterEach(() => {
  window.localStorage.clear();
});

describe("settings defaults", () => {
  it("matches the plan defaults", () => {
    expect(DEFAULT_SETTINGS).toEqual({
      hoverDelayMs: 180,
      groupThreshold: 8,
      fuzzyThreshold: 2,
      fuzzyIncludeIds: true,
      defaultSearchScope: "available",
      showHiddenTalents: false,
      allowCheatLevels: false,
      showDebugPanel: false,
    });
    expect(DEFAULT_HOVER_DELAY_MS).toBe(180);
    expect(DEFAULT_GROUP_THRESHOLD).toBe(8);
    expect(DEFAULT_FUZZY_THRESHOLD).toBe(2);
    expect(DEFAULT_SEARCH_SCOPE).toBe("available");
  });

  it("returns defaults when nothing is stored", () => {
    expect(loadSettings(createMemoryStorage())).toEqual(DEFAULT_SETTINGS);
  });

  it("returns a fresh copy so callers cannot mutate the defaults", () => {
    const copy = defaultSettings();
    copy.hoverDelayMs = 500;

    expect(DEFAULT_SETTINGS.hoverDelayMs).toBe(180);
    expect(defaultSettings().hoverDelayMs).toBe(180);
  });
});

describe("settings persistence", () => {
  it("round-trips settings through injected storage", () => {
    const storage = createMemoryStorage();
    const next = updateSettings(defaultSettings(), {
      hoverDelayMs: 320,
      groupThreshold: 12,
      fuzzyThreshold: 1,
      fuzzyIncludeIds: false,
      defaultSearchScope: "all",
      showHiddenTalents: true,
      allowCheatLevels: true,
      showDebugPanel: true,
    });

    saveSettings(next, storage);

    const raw = storage.data.get(SETTINGS_STORAGE_KEY);
    expect(raw).toBeDefined();
    expect(JSON.parse(raw as string)).toMatchObject({
      version: SETTINGS_VERSION,
      settings: next,
    });
    expect(loadSettings(storage)).toEqual(next);
  });

  it("persists through window.localStorage when no storage is injected", () => {
    const next = updateSettings(defaultSettings(), {
      defaultSearchScope: "known",
      hoverDelayMs: 90,
    });

    saveSettings(next);

    expect(resolveSettingsStorage()).toBe(window.localStorage);
    expect(loadSettings()).toEqual(next);
  });

  it("removes the stored entry on reset", () => {
    const storage = createMemoryStorage();
    saveSettings(
      updateSettings(defaultSettings(), { showDebugPanel: true }),
      storage,
    );

    expect(resetSettings(storage)).toEqual(DEFAULT_SETTINGS);
    expect(storage.data.has(SETTINGS_STORAGE_KEY)).toBe(false);
    expect(loadSettings(storage)).toEqual(DEFAULT_SETTINGS);
  });

  it("ignores undefined patch values instead of restoring defaults", () => {
    const current = updateSettings(defaultSettings(), { hoverDelayMs: 400 });

    expect(
      updateSettings(current, { hoverDelayMs: undefined }).hoverDelayMs,
    ).toBe(400);
  });

  it("does not throw when storage is unavailable", () => {
    const broken = brokenStorage();

    expect(loadSettings(broken)).toEqual(DEFAULT_SETTINGS);
    expect(saveSettings(DEFAULT_SETTINGS, broken)).toEqual(DEFAULT_SETTINGS);
    expect(resetSettings(broken)).toEqual(DEFAULT_SETTINGS);
  });

  it("treats an explicit null storage as memory-only", () => {
    const next = updateSettings(defaultSettings(), { hoverDelayMs: 250 });

    expect(saveSettings(next, null)).toEqual(next);
    expect(loadSettings(null)).toEqual(DEFAULT_SETTINGS);
  });
});

describe("settings validation", () => {
  it("falls back to defaults for corrupt JSON", () => {
    const storage = createMemoryStorage({
      [SETTINGS_STORAGE_KEY]: "{not json",
    });

    expect(loadSettings(storage)).toEqual(DEFAULT_SETTINGS);
    expect(parseSettings("null")).toEqual(DEFAULT_SETTINGS);
    expect(parseSettings("")).toEqual(DEFAULT_SETTINGS);
  });

  it("accepts a bare legacy object and fills missing fields", () => {
    expect(parseSettings('{"hoverDelayMs": 240}')).toEqual({
      ...DEFAULT_SETTINGS,
      hoverDelayMs: 240,
    });
  });

  it("accepts the versioned envelope", () => {
    const raw = serializeSettings(
      updateSettings(defaultSettings(), { groupThreshold: 20 }),
    );

    expect(JSON.parse(raw).version).toBe(SETTINGS_VERSION);
    expect(parseSettings(raw).groupThreshold).toBe(20);
  });

  it("clamps out-of-range numbers and rejects wrong types", () => {
    const loaded = parseSettings(
      JSON.stringify({
        hoverDelayMs: -25,
        groupThreshold: 999,
        fuzzyThreshold: 7,
        fuzzyIncludeIds: "yes",
        defaultSearchScope: "everything",
        showHiddenTalents: 1,
        allowCheatLevels: true,
        showDebugPanel: "true",
      }),
    );

    expect(loaded).toEqual({
      ...DEFAULT_SETTINGS,
      hoverDelayMs: 0,
      groupThreshold: 50,
      fuzzyThreshold: 3,
      allowCheatLevels: true,
    });
  });

  it("accepts numeric strings from older hand-edited storage", () => {
    expect(
      parseSettings('{"hoverDelayMs":"240","groupThreshold":"12"}'),
    ).toMatchObject({
      hoverDelayMs: 240,
      groupThreshold: 12,
    });
  });

  it("normalizes unknown scopes to the default", () => {
    expect(
      normalizeSettings({ defaultSearchScope: "bogus" }).defaultSearchScope,
    ).toBe(DEFAULT_SEARCH_SCOPE);
  });
});
