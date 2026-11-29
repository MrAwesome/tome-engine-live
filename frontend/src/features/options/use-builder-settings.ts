/**
 * React binding for `lib/settings.ts` (task T2.11).
 *
 * Loads once per mount, writes every accepted change, and keeps the in-memory
 * value when storage is unavailable. The initial load is lazy so a settings
 * consumer never renders defaults and then flips to stored values.
 */

import { useCallback, useRef, useState } from "react";

import {
  loadSettings,
  resetSettings,
  saveSettings,
  updateSettings,
  type BuilderSettings,
  type SettingsStorage,
} from "../../lib/settings";

export interface UseBuilderSettingsOptions {
  /**
   * Explicit storage, `null` for memory-only, or omitted to use
   * `window.localStorage` when available.
   */
  storage?: SettingsStorage | null;
}

export interface UseBuilderSettingsResult {
  settings: BuilderSettings;
  /** Merge a change, persist it, and return the normalized result. */
  update: (patch: Partial<BuilderSettings>) => BuilderSettings;
  /** Remove the stored entry and restore defaults. */
  reset: () => BuilderSettings;
}

export function useBuilderSettings(
  options: UseBuilderSettingsOptions = {},
): UseBuilderSettingsResult {
  const { storage } = options;
  const [settings, setSettings] = useState<BuilderSettings>(() =>
    loadSettings(storage),
  );
  const latest = useRef(settings);

  const commit = useCallback(
    (next: BuilderSettings) => {
      latest.current = next;
      setSettings(next);
      saveSettings(next, storage);
      return next;
    },
    [storage],
  );

  const update = useCallback(
    (patch: Partial<BuilderSettings>) =>
      commit(updateSettings(latest.current, patch)),
    [commit],
  );

  const reset = useCallback(() => {
    const next = resetSettings(storage);
    latest.current = next;
    setSettings(next);
    return next;
  }, [storage]);

  return { settings, update, reset };
}
