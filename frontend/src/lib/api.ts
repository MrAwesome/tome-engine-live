/**
 * Typed fetch wrappers for the builder and the existing talent/vault API.
 *
 * Only transport and error normalization live here. No caching, retries, or
 * component logic: feature modules own that.
 */

import type {
  Campaign,
  Catalog,
  CharacterDoc,
  EngineIdentity,
  PresetCategory,
  PresetContext,
  PresetIndex,
  PresetRenderContext,
  RandomCharacter,
  Snapshot,
} from "./types";

/** Stable error envelope from `docs/builder-contract.md` §Errors. */
export interface ApiErrorBody {
  error: string;
  code: string;
}

export class ApiError extends Error {
  readonly code: string;
  readonly status: number;

  constructor(body: ApiErrorBody, status: number) {
    super(body.error);
    this.name = "ApiError";
    this.code = body.code;
    this.status = status;
  }

  get body(): ApiErrorBody {
    return { error: this.message, code: this.code };
  }
}

/** Normalize any thrown value to the contract `{ error, code }` shape. */
export function normalizeApiError(error: unknown): ApiErrorBody {
  if (error instanceof ApiError) return error.body;
  if (error instanceof Error && error.message) {
    return { error: error.message, code: "unknown_error" };
  }
  return { error: "unexpected error", code: "unknown_error" };
}

/** Prefix for the API. Same-origin by default; Vite dev proxies it. */
export const API_BASE: string =
  (import.meta.env?.VITE_API_BASE as string | undefined)?.replace(/\/$/, "") ?? "";

function isErrorBody(value: unknown): value is ApiErrorBody {
  return (
    typeof value === "object" &&
    value !== null &&
    typeof (value as { error?: unknown }).error === "string" &&
    typeof (value as { code?: unknown }).code === "string"
  );
}

/**
 * `/vault` predates the builder contract and returns `{"error": "..."}` without
 * a `code`, so keep its message instead of showing the raw JSON body.
 */
function errorMessage(value: unknown, text: string, statusText: string): string {
  if (typeof value === "object" && value !== null) {
    const error = (value as { error?: unknown }).error;
    if (typeof error === "string" && error.trim()) return error;
  }
  return text || statusText || "request failed";
}

function withQuery(path: string, params: Record<string, string | number | undefined>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== "") search.set(key, String(value));
  }
  const suffix = search.toString();
  return suffix ? `${path}?${suffix}` : path;
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      ...init,
      headers: {
        Accept: "application/json",
        ...(init.body === undefined ? {} : { "Content-Type": "application/json" }),
        ...init.headers,
      },
    });
  } catch {
    throw new ApiError({ error: "network request failed", code: "network_error" }, 0);
  }

  const text = await response.text();
  let payload: unknown = null;
  if (text) {
    try {
      payload = JSON.parse(text);
    } catch {
      payload = null;
    }
  }

  if (!response.ok) {
    const body = isErrorBody(payload)
      ? payload
      : {
          error: errorMessage(payload, text, response.statusText),
          code: `http_${response.status}`,
        };
    throw new ApiError(body, response.status);
  }

  return payload as T;
}

// -- builder routes -------------------------------------------------------

export function getCatalog(engineKey?: string): Promise<Catalog> {
  return request<Catalog>(withQuery("/builder/catalog", { v: engineKey }));
}

/** Health payload used to gate backend-only builder features. */
export interface HealthResponse {
  status?: string;
  version?: string;
  engine?: EngineIdentity;
  workers?: number;
  [key: string]: unknown;
}

/**
 * Probe `/health` with a bounded timeout. Callers map failures to
 * `backendAvailable = false`; this never throws on abort.
 */
export async function getHealth(timeoutMs = 2500): Promise<HealthResponse> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    return await request<HealthResponse>("/health", {
      signal: controller.signal,
      cache: "no-store",
    });
  } finally {
    clearTimeout(timer);
  }
}

export function postSnapshot(character: CharacterDoc): Promise<Snapshot> {
  return request<Snapshot>("/builder/snapshot", {
    method: "POST",
    body: JSON.stringify({ character }),
  });
}

export function getRandomCharacter(campaign?: Campaign): Promise<RandomCharacter> {
  return request<RandomCharacter>(
    withQuery("/builder/random-character", { campaign }),
  );
}

export function getPresetIndex(
  context: PresetContext,
  engineKey?: string,
): Promise<PresetIndex> {
  return request<PresetIndex>(
    withQuery(`/builder/presets/${encodeURIComponent(context)}/index.json`, {
      v: engineKey,
    }),
  );
}

/**
 * Fetch the synthetic render context for one preset.
 *
 * Advanced-display descriptions need `player`/`derived` values so `/talents`
 * can render all five raw levels against the selected preset.
 */
export function getPresetRenderContext(
  context: PresetContext,
  engineKey?: string,
): Promise<PresetRenderContext> {
  return request<PresetRenderContext>(
    withQuery(`/builder/presets/${encodeURIComponent(context)}/context.json`, {
      v: engineKey,
    }),
  );
}

/**
 * Fetch one category bundle from a `PresetIndex` entry.
 *
 * The index `bundle` URL is authoritative; never derive the `spell/fire` slug
 * in the client.
 */
export function getPresetCategory(
  bundle: string,
  engineKey?: string,
): Promise<PresetCategory> {
  return request<PresetCategory>(withQuery(bundle, { v: engineKey }));
}

// -- existing talent API --------------------------------------------------

export interface TalentQuery {
  q?: string;
  type?: string;
  limit?: number;
  offset?: number;
}

export interface TalentSummary {
  id: string;
  name: string;
  category?: string;
  [key: string]: unknown;
}

export interface TalentListResponse {
  count: number;
  total: number;
  offset: number;
  talents: TalentSummary[];
}

/** Engine use mode, serialized from `t.mode` by `serialize_talent`. */
export type TalentUseMode = "activated" | "sustained" | "passive";

export interface TalentDescription {
  id: string;
  name: string;
  description: string;
  mastery?: number;
  effective_level?: number;
  raw_level?: number;
  show_points?: boolean;
  adept?: boolean;
  warnings?: string[];
  /**
   * Serialized talent fields (`serialize_talent`, backend/lua/tome_descriptions.lua).
   * `range`, `cooldown`, and `cost` are pre-rendered display HTML when
   * `show_points` is set, so sanitize before inserting them.
   */
  type?: [string, string];
  mode?: TalentUseMode;
  points?: number;
  /** Present when the last learned class talents cannot be unlearned. */
  no_unlearn_last?: boolean;
  /** One description per raw level, e.g. `"Level 1, Willpower 12"`. */
  require?: string[];
  multi_require?: boolean;
  range?: string | number;
  cooldown?: string | number;
  cost?: string;
  use_speed?: string;
  image?: string;
  dlc?: string;
  source_code?: string;
  [key: string]: unknown;
}

export interface TalentRequestItem {
  id: string;
  mastery?: number;
  effective_level?: number;
  raw_level?: number;
}

export interface CharacterTalentRequest {
  player?: Record<string, unknown>;
  derived?: Record<string, unknown>;
  mastery?: number;
  effective_level?: number;
  raw_level?: number;
  show_points?: boolean;
  adept?: boolean;
  /** Display name for the `show_points` tooltip; defaults to "current character". */
  character_name?: string;
}

export interface TalentBatchItem {
  id: string;
  ok: boolean;
  talent?: TalentDescription;
  error?: string;
}

export interface TalentBatchResponse {
  results: TalentBatchItem[];
}

export function getTalents(query: TalentQuery = {}): Promise<TalentListResponse> {
  return request<TalentListResponse>(
    withQuery("/talents", {
      q: query.q,
      type: query.type,
      limit: query.limit,
      offset: query.offset,
    }),
  );
}

export function getTalent(id: string, mastery?: number): Promise<TalentDescription> {
  return request<TalentDescription>(
    withQuery(`/talents/${encodeURIComponent(id)}`, { mastery }),
  );
}

export function postTalent(
  id: string,
  body: CharacterTalentRequest,
): Promise<TalentDescription> {
  return request<TalentDescription>(`/talents/${encodeURIComponent(id)}`, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export function postTalents(
  body: CharacterTalentRequest & { talents: TalentRequestItem[] },
): Promise<TalentBatchResponse> {
  return request<TalentBatchResponse>("/talents", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

// -- vault ----------------------------------------------------------------

export interface VaultTalent {
  name: string;
  id: string | null;
  ids: string[];
  category: string;
  section: string;
  source: string;
  raw_level: number;
  effective_level: number;
  mastery: number;
}

export interface VaultResponse {
  url: string;
  character: Record<string, unknown> & {
    name?: string;
    raw_label?: string;
    undead?: boolean;
    antimagic_adept?: boolean;
  };
  addons: string[];
  player: Record<string, unknown>;
  derived: Record<string, unknown>;
  talents: VaultTalent[];
  talent_categories: Array<{
    name: string;
    known: boolean;
    mastery: number;
    talents: Array<{ name: string; id: string | null; raw_level: number; effective_level: number }>;
  }>;
  warnings: string[];
  /**
   * Ordered back-to-front local doll layer paths (`/images/...`) parsed from
   * the vault character sheet. Optional because older cached payloads may omit
   * it.
   */
  icon_layers?: string[];
}

export function getVault(url: string): Promise<VaultResponse> {
  return request<VaultResponse>(withQuery("/vault", { url }));
}

export function postVault(url: string): Promise<VaultResponse> {
  return request<VaultResponse>("/vault", {
    method: "POST",
    body: JSON.stringify({ url }),
  });
}
