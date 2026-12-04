/**
 * Preset bundle client loader.
 *
 * Contract: `docs/builder-contract.md` §Preset bundles, §Static frontend data.
 * The client owns caching, in-flight deduplication, and result mapping; the
 * injected `PresetTransport` decides whether bytes come from the backend or
 * from static `builder-data/`. The default transport keeps the backend
 * endpoints for Early/Mid fallback and diagnostics.
 *
 * Presets are static bundles. This module must never post a character snapshot:
 * pattern browsing must keep working without a character (and without the
 * renderer).
 */

import {
  ApiError,
  getPresetCategory,
  getPresetIndex,
  normalizeApiError,
} from "../../lib/api";
import type { ApiErrorBody } from "../../lib/api";
import type {
  EngineIdentity,
  PresetCategory,
  PresetContext,
  PresetIndex,
} from "../../lib/types";
import { engineKeyOf, resolvePresetBundle } from "./context";

export type PresetLoadSource = "network" | "static" | "cache";

export interface PresetReady<T> {
  status: "ready";
  data: T;
  context: PresetContext;
  engineKey: string;
  source: PresetLoadSource;
}

/** The index could not be fetched and no cached index exists. */
export interface PresetBackendDown {
  status: "backend-down";
  context: PresetContext;
  error: ApiErrorBody;
}

/** A static-manifest context has no bundle in this build (Early/Mid). */
export interface PresetStaticMiss {
  status: "static-miss";
  context: PresetContext;
  error: ApiErrorBody;
}

/** The index is cached but this category was never fetched. */
export interface PresetCachedMiss {
  status: "cached-miss";
  context: PresetContext;
  categoryId: string;
  engineKey: string;
  error: ApiErrorBody;
}

/** Non-availability failures: unknown category, 4xx, malformed response. */
export interface PresetRequestError {
  status: "error";
  error: ApiErrorBody;
}

export type PresetIndexLoadResult =
  | PresetReady<PresetIndex>
  | PresetBackendDown
  | PresetStaticMiss
  | PresetRequestError;

export type PresetCategoryLoadResult =
  | PresetReady<PresetCategory>
  | PresetBackendDown
  | PresetCachedMiss
  | PresetRequestError;

export interface PresetLoadOptions {
  /**
   * Optional `?v=` for the index request. Category requests always use the
   * `engineKey` carried by the loaded index.
   */
  engineKey?: string;
  /** Bypass the in-memory cache read for this call. */
  force?: boolean;
}

export interface PresetTransportOptions {
  /** Network-mode version stamp; static mode uses the manifest dataVersion. */
  engineKey?: string;
}

/**
 * Thrown by transports when a context is not part of the current data source
 * (for example an Early/Mid context missing from the static manifest).
 */
export class PresetContextUnavailableError extends Error {
  readonly context: PresetContext;

  constructor(context: PresetContext) {
    super(`preset context is unavailable: ${context}`);
    this.name = "PresetContextUnavailableError";
    this.context = context;
  }
}

export interface PresetCategoryRequest {
  context: PresetContext;
  categoryId: string;
  /** Authoritative relative URL from the index entry. */
  bundle: string;
  index: PresetIndex;
}

/**
 * Data source behind `PresetBundleClient`.
 *
 * The client owns caching, in-flight deduplication, and result mapping; a
 * transport only knows how to fetch an index or category for one backend.
 */
export interface PresetTransport {
  /** Reported on `ready` results. */
  readonly source?: "network" | "static";
  loadIndex(
    context: PresetContext,
    options?: PresetTransportOptions,
  ): Promise<PresetIndex>;
  loadCategory(request: PresetCategoryRequest): Promise<PresetCategory>;
}

/** Backend preset endpoints, retained for Early/Mid fallback and diagnostics. */
export const networkPresetTransport: PresetTransport = {
  source: "network",
  loadIndex(context, options = {}) {
    return getPresetIndex(context, options.engineKey);
  },
  loadCategory({ context, bundle, index }) {
    return getPresetCategory(
      resolvePresetBundle(context, bundle),
      engineKeyOf(index.engine),
    );
  },
};

const BACKEND_DOWN_STATUSES = new Set([0, 502, 503, 504]);
const BACKEND_DOWN_CODES = new Set(["network_error", "timeout", "worker_unavailable"]);

function isBackendDown(error: unknown): boolean {
  return (
    error instanceof ApiError &&
    (BACKEND_DOWN_STATUSES.has(error.status) || BACKEND_DOWN_CODES.has(error.code))
  );
}

function categoryKey(context: PresetContext, categoryId: string): string {
  return `${context}\u0000${categoryId}`;
}

function readyResult<T extends { engine: EngineIdentity }>(
  data: T,
  context: PresetContext,
  source: PresetLoadSource,
): PresetReady<T> {
  return {
    status: "ready",
    data,
    context,
    engineKey: engineKeyOf(data.engine),
    source,
  };
}

export interface PresetBundleClientConfig {
  /** Defaults to the backend preset endpoints. */
  transport?: PresetTransport;
}

function isPresetTransport(
  config: PresetTransport | PresetBundleClientConfig,
): config is PresetTransport {
  return typeof (config as PresetTransport).loadIndex === "function";
}

function transportFrom(
  config: PresetTransport | PresetBundleClientConfig,
): PresetTransport {
  if (isPresetTransport(config)) return config;
  return config.transport ?? networkPresetTransport;
}

export class PresetBundleClient {
  private readonly transport: PresetTransport;
  private readonly indexCache = new Map<PresetContext, PresetIndex>();
  private readonly categoryCache = new Map<string, PresetCategory>();
  private readonly indexInflight = new Map<PresetContext, Promise<PresetIndexLoadResult>>();
  private readonly categoryInflight = new Map<string, Promise<PresetCategoryLoadResult>>();

  constructor(config: PresetTransport | PresetBundleClientConfig = {}) {
    this.transport = transportFrom(config);
  }

  getCachedIndex(context: PresetContext): PresetIndex | undefined {
    return this.indexCache.get(context);
  }

  getCachedCategory(
    context: PresetContext,
    categoryId: string,
  ): PresetCategory | undefined {
    return this.categoryCache.get(categoryKey(context, categoryId));
  }

  clear(): void {
    this.indexCache.clear();
    this.categoryCache.clear();
    this.indexInflight.clear();
    this.categoryInflight.clear();
  }

  async loadIndex(
    context: PresetContext,
    options: PresetLoadOptions = {},
  ): Promise<PresetIndexLoadResult> {
    if (!options.force) {
      const cached = this.indexCache.get(context);
      if (cached) return readyResult(cached, context, "cache");
    }

    const inflight = this.indexInflight.get(context);
    if (inflight) return inflight;

    const pending = this.fetchIndex(context, options.engineKey).finally(() => {
      this.indexInflight.delete(context);
    });
    this.indexInflight.set(context, pending);
    return pending;
  }

  async loadCategory(
    context: PresetContext,
    categoryId: string,
    options: PresetLoadOptions = {},
  ): Promise<PresetCategoryLoadResult> {
    const key = categoryKey(context, categoryId);

    if (!options.force) {
      const cached = this.categoryCache.get(key);
      if (cached && this.isCurrentEngine(context, cached)) {
        return readyResult(cached, context, "cache");
      }
      if (cached) this.categoryCache.delete(key);
    }

    const inflight = this.categoryInflight.get(key);
    if (inflight) return inflight;

    const pending = this.fetchCategory(context, categoryId, options.engineKey).finally(
      () => {
        this.categoryInflight.delete(key);
      },
    );
    this.categoryInflight.set(key, pending);
    return pending;
  }

  private async fetchIndex(
    context: PresetContext,
    engineKey?: string,
  ): Promise<PresetIndexLoadResult> {
    try {
      const index = await this.transport.loadIndex(context, { engineKey });
      this.indexCache.set(context, index);
      return readyResult(
        index,
        context,
        this.transport.source ?? "network",
      );
    } catch (error) {
      if (error instanceof PresetContextUnavailableError) {
        return {
          status: "static-miss",
          context,
          error: { error: error.message, code: "static_context_unavailable" },
        };
      }
      if (isBackendDown(error)) {
        return {
          status: "backend-down",
          context,
          error: normalizeApiError(error),
        };
      }
      return { status: "error", error: normalizeApiError(error) };
    }
  }

  private async fetchCategory(
    context: PresetContext,
    categoryId: string,
    engineKey?: string,
  ): Promise<PresetCategoryLoadResult> {
    const indexResult = await this.loadIndex(context, { engineKey });
    if (indexResult.status === "static-miss") {
      return { status: "error", error: indexResult.error };
    }
    if (indexResult.status !== "ready") return indexResult;

    const entry = indexResult.data.categories.find(
      (category) => category.id === categoryId,
    );
    if (!entry) {
      return {
        status: "error",
        error: {
          error: `unknown preset category: ${categoryId}`,
          code: "unknown_category",
        },
      };
    }

    try {
      const category = await this.transport.loadCategory({
        context,
        categoryId,
        bundle: entry.bundle,
        index: indexResult.data,
      });
      this.categoryCache.set(categoryKey(context, categoryId), category);
      return readyResult(
        category,
        context,
        this.transport.source ?? "network",
      );
    } catch (error) {
      const body = normalizeApiError(error);
      if (!isBackendDown(error)) return { status: "error", error: body };

      const cached = this.categoryCache.get(categoryKey(context, categoryId));
      if (cached) return readyResult(cached, context, "cache");

      return {
        status: "cached-miss",
        context,
        categoryId,
        engineKey: indexResult.engineKey,
        error: body,
      };
    }
  }

  private isCurrentEngine(
    context: PresetContext,
    category: PresetCategory,
  ): boolean {
    const index = this.indexCache.get(context);
    return (
      index === undefined ||
      engineKeyOf(index.engine) === engineKeyOf(category.engine)
    );
  }
}

/** Shared browser-session cache. Tests should construct a fresh client. */
export const presetBundles = new PresetBundleClient();
