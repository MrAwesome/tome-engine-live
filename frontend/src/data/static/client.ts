/**
 * Static builder data client.
 *
 * Contract: `docs/builder-contract.md` §Static frontend data. The catalog and
 * preset indexes/categories live under `BASE_URL + "builder-data/"` and are
 * fetched lazily. The manifest is the only unversioned URL; every data file is
 * stamped with `?v=<dataVersion>` so stale Pages caches cannot mix builds.
 *
 * This module never calls `/builder/*`: static data is same-origin only.
 */

import { ApiError } from "../../lib/api";
import type {
  Catalog,
  EngineIdentity,
  PresetCategory,
  PresetContext,
  PresetIndex,
  PresetTalent,
  PresetTalentVariant,
} from "../../lib/types";
import { engineKeyOf, isAdeptContext } from "../presets/context";
import {
  isEngineIdentity,
  isPresetId,
  parseStaticDataManifest,
} from "./manifest";
import type {
  StaticDataFileRef,
  StaticDataManifest,
  StaticPresetEntry,
} from "./manifest";

export interface StaticDataClientOptions {
  /**
   * Directory containing `manifest.json` (with a trailing slash). Defaults to
   * `import.meta.env.BASE_URL + "builder-data/"`.
   */
  baseUrl?: string;
  /** Injectable fetch for tests. */
  fetch?: typeof fetch;
}

export function defaultStaticDataBase(): string {
  const base = (import.meta.env?.BASE_URL as string | undefined) ?? "/";
  const prefix = base.endsWith("/") ? base : `${base}/`;
  return `${prefix}builder-data/`;
}

function withTrailingSlash(value: string): string {
  return value.endsWith("/") ? value : `${value}/`;
}

function malformed(label: string, detail: string): ApiError {
  return new ApiError(
    { error: `malformed static data (${label}): ${detail}`, code: "static_data_malformed" },
    0,
  );
}

function missing(label: string): ApiError {
  return new ApiError(
    { error: `static data file is missing: ${label}`, code: "static_data_missing" },
    404,
  );
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function assertEngine(engine: unknown, manifest: StaticDataManifest, label: string): void {
  if (!isEngineIdentity(engine)) {
    throw malformed(label, "engine block is invalid");
  }
  const expected = manifest.engine;
  if (
    engineKeyOf(engine) !== engineKeyOf(expected) ||
    engine.dlcs.join("\u0000") !== expected.dlcs.join("\u0000")
  ) {
    throw new ApiError(
      { error: `static data engine mismatch in ${label}`, code: "static_engine_mismatch" },
      0,
    );
  }
}

function parseCatalog(value: unknown): Catalog {
  if (!isRecord(value)) throw malformed("catalog", "root must be an object");
  if (value.schema !== 1) throw malformed("catalog", "schema must be 1");
  if (!Array.isArray(value.categories)) {
    throw malformed("catalog", "categories must be an array");
  }
  if (!Array.isArray(value.talents)) {
    throw malformed("catalog", "talents must be an array");
  }
  return value as unknown as Catalog;
}

function parseIndex(value: unknown): PresetIndex {
  if (!isRecord(value)) throw malformed("preset index", "root must be an object");
  if (value.schema !== 1) throw malformed("preset index", "schema must be 1");
  if (!isPresetId(value.preset)) {
    throw malformed("preset index", "preset must be early, mid, or late");
  }
  if (typeof value.adept !== "boolean") {
    throw malformed("preset index", "adept must be a boolean");
  }
  if (value.context !== undefined) {
    if (!isRecord(value.context)) {
      throw malformed("preset index", "context must be an object");
    }
    if (!isRecord(value.context.player) || !isRecord(value.context.derived)) {
      throw malformed(
        "preset index",
        "context must contain player and derived objects",
      );
    }
  }
  if (!Array.isArray(value.categories)) {
    throw malformed("preset index", "categories must be an array");
  }
  for (const [index, entry] of value.categories.entries()) {
    if (!isRecord(entry)) {
      throw malformed("preset index", `categories[${index}] must be an object`);
    }
    if (typeof entry.id !== "string" || typeof entry.bundle !== "string") {
      throw malformed(
        "preset index",
        `categories[${index}] must have string id and bundle`,
      );
    }
  }
  return value as unknown as PresetIndex;
}

function parseVariant(value: unknown, label: string): PresetTalentVariant {
  if (!isRecord(value)) throw malformed(label, "variant must be an object");
  if (typeof value.mastery !== "number") {
    throw malformed(label, "mastery must be a number");
  }
  if (typeof value.effectiveLevel !== "number") {
    throw malformed(label, "effectiveLevel must be a number");
  }
  if (typeof value.description !== "string") {
    throw malformed(label, "description must be a string");
  }
  if (value.warnings !== undefined && !Array.isArray(value.warnings)) {
    throw malformed(label, "warnings must be an array");
  }
  return value as unknown as PresetTalentVariant;
}

function parseTalent(value: unknown, label: string): PresetTalent {
  if (!isRecord(value)) throw malformed(label, "talent must be an object");
  if (typeof value.id !== "string") throw malformed(label, "id must be a string");
  if (typeof value.name !== "string") throw malformed(label, "name must be a string");
  if (typeof value.points !== "number") {
    throw malformed(label, "points must be a number");
  }
  if (typeof value.mastery !== "number") {
    throw malformed(label, "mastery must be a number");
  }
  if (typeof value.rawLevel !== "number") {
    throw malformed(label, "rawLevel must be a number");
  }
  if (typeof value.effectiveLevel !== "number") {
    throw malformed(label, "effectiveLevel must be a number");
  }
  if (typeof value.description !== "string") {
    throw malformed(label, "description must be a string");
  }
  if (value.warnings !== undefined && !Array.isArray(value.warnings)) {
    throw malformed(label, "warnings must be an array");
  }
  if (value.masteryVariants !== undefined) {
    if (!Array.isArray(value.masteryVariants)) {
      throw malformed(label, "masteryVariants must be an array");
    }
    value.masteryVariants.forEach((variant, index) =>
      parseVariant(variant, `${label}.masteryVariants[${index}]`),
    );
  }
  return value as unknown as PresetTalent;
}

function parseCategory(value: unknown): PresetCategory {
  if (!isRecord(value)) throw malformed("preset category", "root must be an object");
  if (value.schema !== 1) throw malformed("preset category", "schema must be 1");
  if (!isPresetId(value.preset)) {
    throw malformed("preset category", "preset must be early, mid, or late");
  }
  if (typeof value.adept !== "boolean") {
    throw malformed("preset category", "adept must be a boolean");
  }
  if (!isRecord(value.category) || typeof value.category.id !== "string") {
    throw malformed("preset category", "category must have a string id");
  }
  if (!Array.isArray(value.talents)) {
    throw malformed("preset category", "talents must be an array");
  }
  value.talents.forEach((talent, index) =>
    parseTalent(talent, `talents[${index}]`),
  );
  return value as unknown as PresetCategory;
}

/**
 * Loader for `frontend/public/builder-data/**`.
 *
 * The manifest and catalog are cached; indexes and categories are cached too so
 * direct callers do not refetch. `PresetBundleClient` adds result wrapping,
 * in-flight deduplication, and stale-engine eviction on top.
 */
export class StaticDataClient {
  private readonly baseUrl: string;
  private readonly fetchImpl: typeof fetch;
  private manifest?: StaticDataManifest;
  private manifestInflight?: Promise<StaticDataManifest>;
  private catalog?: Catalog;
  private catalogInflight?: Promise<Catalog>;

  constructor(options: StaticDataClientOptions = {}) {
    this.baseUrl = withTrailingSlash(options.baseUrl ?? defaultStaticDataBase());
    const fetchImpl = options.fetch ?? fetch;
    this.fetchImpl = fetchImpl.bind(globalThis);
  }

  getManifest(): StaticDataManifest | undefined {
    return this.manifest;
  }

  get engine(): EngineIdentity | undefined {
    return this.manifest?.engine;
  }

  get dataVersion(): string | undefined {
    return this.manifest?.dataVersion;
  }

  get presetContexts(): readonly PresetContext[] {
    return this.manifest?.presetContexts ?? [];
  }

  clear(): void {
    this.manifest = undefined;
    this.manifestInflight = undefined;
    this.catalog = undefined;
    this.catalogInflight = undefined;
  }

  async hasContext(context: PresetContext): Promise<boolean> {
    const manifest = await this.loadManifest();
    return manifest.presetContexts.includes(context);
  }

  async loadManifest(options: { force?: boolean } = {}): Promise<StaticDataManifest> {
    if (!options.force && this.manifest) return this.manifest;
    if (options.force) this.catalog = undefined;
    if (this.manifestInflight) return this.manifestInflight;

    const pending = this.fetchManifest()
      .then((manifest) => {
        this.manifest = manifest;
        return manifest;
      })
      .finally(() => {
        this.manifestInflight = undefined;
      });
    this.manifestInflight = pending;
    return pending;
  }

  async loadCatalog(options: { force?: boolean } = {}): Promise<Catalog> {
    if (!options.force && this.catalog) return this.catalog;
    if (this.catalogInflight) return this.catalogInflight;

    const pending = (async () => {
      const manifest = await this.loadManifest();
      const label = manifest.catalog.path;
      const payload = await this.fetchJson(
        this.fileUrl(manifest.catalog, manifest.dataVersion),
      );
      const catalog = parseCatalog(payload);
      assertEngine(catalog.engine, manifest, label);
      this.catalog = catalog;
      return catalog;
    })().finally(() => {
      this.catalogInflight = undefined;
    });
    this.catalogInflight = pending;
    return pending;
  }

  async loadIndex(context: PresetContext): Promise<PresetIndex> {
    const manifest = await this.loadManifest();
    const entry = this.presetEntry(manifest, context);
    const label = entry.index.path;
    const payload = await this.fetchJson(
      this.fileUrl(entry.index, manifest.dataVersion),
    );
    const index = parseIndex(payload);
    assertEngine(index.engine, manifest, label);
    if (index.preset !== context.replace(/-adept$/, "") || index.adept !== isAdeptContext(context)) {
      throw malformed(label, `index does not match preset context ${context}`);
    }
    return index;
  }

  async loadCategory(
    context: PresetContext,
    categoryId: string,
  ): Promise<PresetCategory> {
    const manifest = await this.loadManifest();
    const entry = this.presetEntry(manifest, context);
    const ref = entry.categories[categoryId];
    if (!ref) throw missing(`${context}/${categoryId}`);
    const label = ref.path;
    const payload = await this.fetchJson(this.fileUrl(ref, manifest.dataVersion));
    const category = parseCategory(payload);
    assertEngine(category.engine, manifest, label);
    if (category.category.id !== categoryId) {
      throw malformed(label, `category id ${category.category.id} does not match ${categoryId}`);
    }
    return category;
  }

  private presetEntry(
    manifest: StaticDataManifest,
    context: PresetContext,
  ): StaticPresetEntry {
    const entry = manifest.presets[context];
    if (!manifest.presetContexts.includes(context) || !entry) {
      throw new ApiError(
        {
          error: `static preset context is unavailable: ${context}`,
          code: "static_context_unavailable",
        },
        0,
      );
    }
    return entry;
  }

  private fileUrl(ref: StaticDataFileRef, dataVersion: string): string {
    const path = ref.path.replace(/^\/+/, "");
    return `${this.baseUrl}${path}?v=${encodeURIComponent(dataVersion)}`;
  }

  private async fetchManifest(): Promise<StaticDataManifest> {
    const payload = await this.fetchJson(`${this.baseUrl}manifest.json`, {
      cache: "no-cache",
    });
    return parseStaticDataManifest(payload);
  }

  private async fetchJson(url: string, init: RequestInit = {}): Promise<unknown> {
    let response: Response;
    try {
      response = await this.fetchImpl(url, {
        ...init,
        headers: {
          Accept: "application/json",
          ...init.headers,
        },
      });
    } catch {
      throw new ApiError(
        { error: `static data request failed: ${url}`, code: "network_error" },
        0,
      );
    }

    if (!response.ok) {
      const error =
        response.status === 404
          ? missing(url)
          : new ApiError(
              {
                error: `static data request failed: ${url}`,
                code: `http_${response.status}`,
              },
              response.status,
            );
      throw error;
    }

    const text = await response.text();
    if (!text) throw malformed(url, "empty response");
    try {
      return JSON.parse(text) as unknown;
    } catch {
      throw new ApiError(
        {
          error: `static data is not valid JSON: ${url}`,
          code: "static_data_malformed",
        },
        response.status,
      );
    }
  }
}
