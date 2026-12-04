/**
 * Static preset transport.
 *
 * Bridges `StaticDataClient` into `PresetBundleClient` so both static and
 * network modes share the same cache, in-flight dedup, and result types. The
 * shared `staticPresetBundles` instance is the app's static-mode default;
 * `networkPresetTransport` remains available for Early/Mid fallback while the
 * backend is healthy.
 */

import type { PresetCategory, PresetIndex } from "../../lib/types";
import {
  PresetBundleClient,
  PresetContextUnavailableError,
} from "../presets/client";
import type {
  PresetCategoryRequest,
  PresetTransport,
} from "../presets/client";
import { StaticDataClient } from "./client";

/** Shared static manifest/catalog loader for the app. */
export const staticData = new StaticDataClient();

export function createStaticPresetTransport(
  client: StaticDataClient = staticData,
): PresetTransport {
  return {
    source: "static",
    async loadIndex(context): Promise<PresetIndex> {
      const manifest = await client.loadManifest();
      if (!manifest.presetContexts.includes(context)) {
        throw new PresetContextUnavailableError(context);
      }
      return client.loadIndex(context);
    },
    loadCategory({ context, categoryId }: PresetCategoryRequest): Promise<PresetCategory> {
      return client.loadCategory(context, categoryId);
    },
  };
}

export const staticPresetTransport = createStaticPresetTransport();

/** Default preset client for the app: static data, same cache semantics. */
export const staticPresetBundles = new PresetBundleClient(staticPresetTransport);
