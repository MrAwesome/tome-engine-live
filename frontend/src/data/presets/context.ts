/**
 * Preset URL context helpers.
 *
 * Contract: `docs/builder-contract.md` §Preset bundles. Preset contexts are
 * `early|mid|late` plus an optional `-adept` suffix. Category IDs are engine
 * talent-type IDs; the index `bundle` field is authoritative and clients must
 * never derive the URL slug themselves.
 */

import type { EngineIdentity, PresetContext, PresetId } from "../../lib/types";

export const ADEPT_CONTEXT_SUFFIX = "-adept";

/** Stable `?v=` key for an engine identity (mirrors `builder_presets.engine_key`). */
export function engineKeyOf(engine: EngineIdentity): string {
  return `${engine.version}:${engine.dlcHash}`;
}

/**
 * Preset context key used in bundle URLs.
 *
 * This is the value that keeps `late` and `late-adept` in separate cache
 * entries: the Adept flag is part of the key, not a query parameter.
 */
export function adeptContextKey(preset: PresetId, adept: boolean): PresetContext {
  return (adept ? `${preset}${ADEPT_CONTEXT_SUFFIX}` : preset) as PresetContext;
}

export function isAdeptContext(context: PresetContext): boolean {
  return context.endsWith(ADEPT_CONTEXT_SUFFIX);
}

export function presetIndexPath(context: PresetContext): string {
  return `/builder/presets/${encodeURIComponent(context)}/index.json`;
}

/**
 * Resolve an index `bundle` relative URL against its context index URL.
 *
 * The fixture index stores `"category/spell-fire.json"`, which resolves to
 * `/builder/presets/late/category/spell-fire.json`. Keeping this resolution
 * here prevents callers from guessing slugs while still producing an absolute
 * path for the transport layer.
 */
export function resolvePresetBundle(context: PresetContext, bundle: string): string {
  const base = `https://preset.invalid${presetIndexPath(context)}`;
  return new URL(bundle, base).pathname;
}
