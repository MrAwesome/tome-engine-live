/**
 * Cached preset render-context loader.
 *
 * Advanced-display descriptions render through `/talents` with `show_points`
 * and need the synthetic `player`/`derived` context for the selected preset.
 * The context is immutable per engine + preset + Adept context, so one cached
 * request per context is enough.
 */

import { getPresetRenderContext } from "../../lib/api";
import type { PresetContext, PresetRenderContext } from "../../lib/types";

const cache = new Map<string, Promise<PresetRenderContext>>();

function cacheKey(context: PresetContext, engineKey: string): string {
  return `${context}\u0000${engineKey}`;
}

export function loadPresetRenderContext(
  context: PresetContext,
  engineKey?: string,
): Promise<PresetRenderContext> {
  const key = cacheKey(context, engineKey ?? "");
  const cached = cache.get(key);
  if (cached) return cached;

  const pending = getPresetRenderContext(context, engineKey);
  cache.set(key, pending);
  void pending.catch(() => {
    if (cache.get(key) === pending) cache.delete(key);
  });
  return pending;
}

/** Test seam: forget in-flight and resolved preset contexts. */
export function clearPresetRenderContextCache(): void {
  cache.clear();
}
