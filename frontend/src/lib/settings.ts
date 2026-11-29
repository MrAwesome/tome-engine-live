/**
 * Persisted builder settings (plan §6.8, task T2.11).
 *
 * Framework-free API: validate/normalize, load, save, patch, and reset. The
 * React binding lives in `features/options/use-builder-settings.ts` and the
 * controls in `features/options/options-settings.tsx`; both build on these
 * helpers so other features can read the same values without a React
 * dependency.
 *
 * Settings are local-only. Anything unknown, malformed, or out of range falls
 * back to `DEFAULT_SETTINGS` so a stale or hand-edited localStorage entry can
 * never break rendering.
 */

/** Search scope chosen when a character is active. */
export const SEARCH_SCOPES = ["available", "known", "all"] as const;

export type SearchScope = (typeof SEARCH_SCOPES)[number];

export interface BuilderSettings {
  /** Hover preview delay in ms. Keyboard/focus and touch preview immediately. */
  hoverDelayMs: number;
  /** Maximum talents per category before search results switch to a flat list. */
  groupThreshold: number;
  /** Maximum fuzzy edit distance (typos). Short queries always allow fewer. */
  fuzzyThreshold: number;
  /** Match talent IDs as well as names in fuzzy search. */
  fuzzyIncludeIds: boolean;
  /** Initial scope for search when a character is loaded. */
  defaultSearchScope: SearchScope;
  /** Show hidden/debug talents that the catalog marks as non-player-facing. */
  showHiddenTalents: boolean;
  /** Cheat: allow raw talent levels above the rules cap of 5. */
  allowCheatLevels: boolean;
  /** Show the connection/debug panel. */
  showDebugPanel: boolean;
}

export const DEFAULT_HOVER_DELAY_MS = 180;
export const DEFAULT_GROUP_THRESHOLD = 8;
export const DEFAULT_FUZZY_THRESHOLD = 2;
export const DEFAULT_SEARCH_SCOPE: SearchScope = "available";

export const DEFAULT_SETTINGS: Readonly<BuilderSettings> = Object.freeze({
  hoverDelayMs: DEFAULT_HOVER_DELAY_MS,
  groupThreshold: DEFAULT_GROUP_THRESHOLD,
  fuzzyThreshold: DEFAULT_FUZZY_THRESHOLD,
  fuzzyIncludeIds: true,
  defaultSearchScope: DEFAULT_SEARCH_SCOPE,
  showHiddenTalents: false,
  allowCheatLevels: false,
  showDebugPanel: false,
});

/** Shared bounds for validation and the numeric inputs. */
export const SETTINGS_LIMITS = Object.freeze({
  hoverDelayMs: Object.freeze({ min: 0, max: 1_000 }),
  groupThreshold: Object.freeze({ min: 1, max: 50 }),
  fuzzyThreshold: Object.freeze({ min: 0, max: 3 }),
});

export const SETTINGS_STORAGE_KEY = "tome-builder.settings";
export const SETTINGS_VERSION = 1;

/** Minimal `localStorage` surface; injectable in tests and non-browser hosts. */
export interface SettingsStorage {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
  removeItem(key: string): void;
}

interface StoredSettings {
  version: number;
  settings: BuilderSettings;
}

const SETTINGS_KEYS = [
  "hoverDelayMs",
  "groupThreshold",
  "fuzzyThreshold",
  "fuzzyIncludeIds",
  "defaultSearchScope",
  "showHiddenTalents",
  "allowCheatLevels",
  "showDebugPanel",
] as const satisfies readonly (keyof BuilderSettings)[];

/** Fresh copy so callers can never mutate `DEFAULT_SETTINGS`. */
export function defaultSettings(): BuilderSettings {
  return { ...DEFAULT_SETTINGS };
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function numberOr(value: unknown, fallback: number): number {
  if (typeof value === "number" && Number.isFinite(value)) return value;
  if (typeof value === "string" && value.trim() !== "") {
    const parsed = Number(value);
    if (Number.isFinite(parsed)) return parsed;
  }
  return fallback;
}

function clampInteger(value: unknown, fallback: number, min: number, max: number) {
  const numeric = numberOr(value, fallback);
  return Math.min(max, Math.max(min, Math.round(numeric)));
}

function booleanOr(value: unknown, fallback: boolean): boolean {
  return typeof value === "boolean" ? value : fallback;
}

function searchScopeOr(value: unknown): SearchScope {
  return SEARCH_SCOPES.some((scope) => scope === value)
    ? (value as SearchScope)
    : DEFAULT_SEARCH_SCOPE;
}

/** Merge unknown input over defaults, clamping and discarding invalid values. */
export function normalizeSettings(value: unknown): BuilderSettings {
  const source = isRecord(value) ? value : {};

  return {
    hoverDelayMs: clampInteger(
      source.hoverDelayMs,
      DEFAULT_SETTINGS.hoverDelayMs,
      SETTINGS_LIMITS.hoverDelayMs.min,
      SETTINGS_LIMITS.hoverDelayMs.max,
    ),
    groupThreshold: clampInteger(
      source.groupThreshold,
      DEFAULT_SETTINGS.groupThreshold,
      SETTINGS_LIMITS.groupThreshold.min,
      SETTINGS_LIMITS.groupThreshold.max,
    ),
    fuzzyThreshold: clampInteger(
      source.fuzzyThreshold,
      DEFAULT_SETTINGS.fuzzyThreshold,
      SETTINGS_LIMITS.fuzzyThreshold.min,
      SETTINGS_LIMITS.fuzzyThreshold.max,
    ),
    fuzzyIncludeIds: booleanOr(
      source.fuzzyIncludeIds,
      DEFAULT_SETTINGS.fuzzyIncludeIds,
    ),
    defaultSearchScope: searchScopeOr(source.defaultSearchScope),
    showHiddenTalents: booleanOr(
      source.showHiddenTalents,
      DEFAULT_SETTINGS.showHiddenTalents,
    ),
    allowCheatLevels: booleanOr(
      source.allowCheatLevels,
      DEFAULT_SETTINGS.allowCheatLevels,
    ),
    showDebugPanel: booleanOr(
      source.showDebugPanel,
      DEFAULT_SETTINGS.showDebugPanel,
    ),
  };
}

/**
 * Apply a partial change without resetting omitted fields to their defaults.
 * `undefined` patch values are ignored rather than treated as "use default".
 */
export function updateSettings(
  current: BuilderSettings,
  patch: Partial<BuilderSettings>,
): BuilderSettings {
  const defined = Object.fromEntries(
    Object.entries(patch).filter(([, value]) => value !== undefined),
  );
  return normalizeSettings({ ...current, ...defined });
}

export function serializeSettings(settings: BuilderSettings): string {
  const envelope: StoredSettings = {
    version: SETTINGS_VERSION,
    settings: normalizeSettings(settings),
  };
  return JSON.stringify(envelope);
}

/**
 * Read a stored settings blob. Accepts the versioned envelope and, for older
 * entries, a bare settings object. Any parse error yields defaults.
 */
export function parseSettings(raw: string | null): BuilderSettings {
  if (!raw) return defaultSettings();

  try {
    const parsed: unknown = JSON.parse(raw);
    if (isRecord(parsed) && "settings" in parsed) {
      return normalizeSettings(parsed.settings);
    }
    return normalizeSettings(parsed);
  } catch {
    return defaultSettings();
  }
}

/**
 * Resolve the storage to use. Explicit values win (`null` means "memory only");
 * otherwise fall back to `window.localStorage`, tolerating browsers where the
 * getter throws (privacy mode, sandboxed iframes).
 */
export function resolveSettingsStorage(
  storage?: SettingsStorage | null,
): SettingsStorage | null {
  if (storage !== undefined) return storage;
  try {
    return typeof window === "undefined" ? null : window.localStorage;
  } catch {
    return null;
  }
}

export function loadSettings(storage?: SettingsStorage | null): BuilderSettings {
  const target = resolveSettingsStorage(storage);
  if (!target) return defaultSettings();

  try {
    return parseSettings(target.getItem(SETTINGS_STORAGE_KEY));
  } catch {
    return defaultSettings();
  }
}

/**
 * Normalize and persist. Storage failures (quota, privacy mode) are swallowed:
 * the normalized value is still returned so the in-memory UI stays usable.
 */
export function saveSettings(
  settings: BuilderSettings,
  storage?: SettingsStorage | null,
): BuilderSettings {
  const normalized = normalizeSettings(settings);
  const target = resolveSettingsStorage(storage);
  if (!target) return normalized;

  try {
    target.setItem(SETTINGS_STORAGE_KEY, serializeSettings(normalized));
  } catch {
    // Keep the in-memory value; settings are a convenience, not required data.
  }
  return normalized;
}

/** Remove the stored entry and return defaults. */
export function resetSettings(
  storage?: SettingsStorage | null,
): BuilderSettings {
  const target = resolveSettingsStorage(storage);
  if (target) {
    try {
      target.removeItem(SETTINGS_STORAGE_KEY);
    } catch {
      // A locked-down storage has nothing to remove.
    }
  }
  return defaultSettings();
}

/** Key list used by callers that need to diff settings without deep compares. */
export function settingsKeys(): readonly (keyof BuilderSettings)[] {
  return SETTINGS_KEYS;
}
