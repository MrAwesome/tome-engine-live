/**
 * Character document construction, import, preset materialisation, and hashing.
 *
 * Contract: `docs/builder-contract.md` §CharacterDoc, plan §4.2. Documents are
 * plain data. Construction always goes through `normalizeCharacterDoc`, which
 * rebuilds the UI projections from `ops`.
 */

import type { CharacterDoc, CharacterOp, PresetId } from "../../../lib/types";
import { ADEPT_TALENT, emptyPools, emptyToggles, projectCharacter } from "./ops";

export const PRESET_TRANSITION_NOTICE =
  "Custom presets may be slower than cached presets because descriptions are rendered for this character.";

export interface EngineRef {
  version: string;
  dlcs: string[];
}

export const DEFAULT_IDENTITY: Readonly<CharacterDoc["identity"]> = Object.freeze({
  race: "Cornac",
  subrace: "Cornac",
  class: "Adventurer",
  subclass: "Adventurer",
  sex: "Female",
});

export const DEFAULT_CAMPAIGN: Readonly<CharacterDoc["campaign"]> = Object.freeze({
  world: "Maj'Eyal",
  difficulty: "Insane",
  permadeath: "Roguelike",
});

export function emptyBase(): CharacterDoc["base"] {
  return {
    stats: {},
    inc_stats: {},
    talents: {},
    talents_types: {},
    permanent_items: [],
  };
}

function mergeBase(
  base?: Partial<CharacterDoc["base"]>,
): CharacterDoc["base"] {
  return {
    stats: { ...(base?.stats ?? {}) },
    ...(base?.base_stats && Object.keys(base.base_stats).length > 0
      ? { base_stats: { ...base.base_stats } }
      : {}),
    inc_stats: { ...(base?.inc_stats ?? {}) },
    talents: { ...(base?.talents ?? {}) },
    talents_types: { ...(base?.talents_types ?? {}) },
    permanent_items: [...(base?.permanent_items ?? [])],
    ...(typeof base?.healing_factor === "number"
      ? { healing_factor: base.healing_factor }
      : {}),
  };
}

function mergeIdentity(
  identity?: Partial<CharacterDoc["identity"]>,
): CharacterDoc["identity"] {
  return {
    race: identity?.race ?? DEFAULT_IDENTITY.race,
    subrace: identity?.subrace ?? DEFAULT_IDENTITY.subrace,
    class: identity?.class ?? DEFAULT_IDENTITY.class,
    subclass: identity?.subclass ?? DEFAULT_IDENTITY.subclass,
    sex: identity?.sex ?? DEFAULT_IDENTITY.sex,
  };
}

function mergeCampaign(
  campaign?: Partial<CharacterDoc["campaign"]>,
): CharacterDoc["campaign"] {
  return {
    world: campaign?.world ?? DEFAULT_CAMPAIGN.world,
    difficulty: campaign?.difficulty ?? DEFAULT_CAMPAIGN.difficulty,
    permadeath: campaign?.permadeath ?? DEFAULT_CAMPAIGN.permadeath,
  };
}

function makeMeta(
  now: string,
  engine?: EngineRef,
): CharacterDoc["meta"] {
  return {
    createdAt: now,
    updatedAt: now,
    engineVersion: engine?.version ?? "",
    dlcs: engine ? [...engine.dlcs] : [],
  };
}

export function newCharacterId(): string {
  const cryptoApi = globalThis.crypto;
  if (cryptoApi && typeof cryptoApi.randomUUID === "function") {
    return cryptoApi.randomUUID();
  }
  return `character-${Date.now().toString(36)}-${Math.random()
    .toString(36)
    .slice(2, 10)}`;
}

export function cloneCharacterDoc(doc: CharacterDoc): CharacterDoc {
  return JSON.parse(JSON.stringify(doc)) as CharacterDoc;
}

/**
 * Normalise an imported/saved document.
 *
 * Projection fields are discarded and replayed from `ops`. This is what makes
 * an old draft and a freshly appended document agree after reload.
 */
export function normalizeCharacterDoc(source: CharacterDoc): CharacterDoc {
  if (source.schema !== 1) {
    throw new Error(`unsupported character schema: ${String(source.schema)}`);
  }

  const doc = cloneCharacterDoc(source);
  const updatedAt = doc.meta?.updatedAt ?? new Date().toISOString();
  return projectCharacter({
    ...doc,
    base: mergeBase(doc.base),
    ops: Array.isArray(doc.ops) ? doc.ops : [],
    overrides: { derived: {}, effective_levels: {}, mastery: {} },
    pools: emptyPools(),
    meta: {
      createdAt: doc.meta?.createdAt ?? updatedAt,
      updatedAt,
      engineVersion: doc.meta?.engineVersion ?? "",
      dlcs: Array.isArray(doc.meta?.dlcs) ? [...doc.meta.dlcs] : [],
    },
  });
}

export interface CreateCharacterInput {
  name: string;
  identity: CharacterDoc["identity"];
  campaign: CharacterDoc["campaign"];
  level: number;
  base?: Partial<CharacterDoc["base"]>;
  engine?: EngineRef;
  id?: string;
  now?: string;
}

export function createCharacter(input: CreateCharacterInput): CharacterDoc {
  const now = input.now ?? new Date().toISOString();
  return normalizeCharacterDoc({
    schema: 1,
    id: input.id ?? newCharacterId(),
    name: input.name,
    origin: "new",
    identity: mergeIdentity(input.identity),
    campaign: mergeCampaign(input.campaign),
    level: input.level,
    base: mergeBase(input.base),
    ops: [],
    overrides: { derived: {}, effective_levels: {}, mastery: {} },
    pools: emptyPools(),
    toggles: emptyToggles(),
    meta: makeMeta(now, input.engine),
  });
}

export interface MaterialisePresetInput {
  preset: PresetId;
  adept: boolean;
  name?: string;
  identity?: Partial<CharacterDoc["identity"]>;
  campaign?: Partial<CharacterDoc["campaign"]>;
  level?: number;
  base?: Partial<CharacterDoc["base"]>;
  engine?: EngineRef;
  id?: string;
  now?: string;
}

/**
 * Turn preset browsing into a real character document.
 *
 * The default identity is the neutral Cornac Adventurer sandbox from plan
 * §4.2. Callers that already have a chosen race/class or a preset snapshot pass
 * `identity`, `base`, and `level`. An Adept preset seeds the required
 * `T_ADEPT` op so the document starts in sync with the selected preset bundle.
 */
export function materialisePreset(
  input: MaterialisePresetInput,
): CharacterDoc {
  const now = input.now ?? new Date().toISOString();
  const ops: CharacterOp[] = input.adept
    ? [{ op: "learn_talent", id: ADEPT_TALENT, level: 1 }]
    : [];
  return normalizeCharacterDoc({
    schema: 1,
    id: input.id ?? newCharacterId(),
    name: input.name ?? "Custom Character",
    origin: "preset",
    identity: mergeIdentity(input.identity),
    campaign: mergeCampaign(input.campaign),
    level: input.level ?? 1,
    base: mergeBase(input.base),
    ops,
    overrides: { derived: {}, effective_levels: {}, mastery: {} },
    pools: emptyPools(),
    toggles: emptyToggles(),
    meta: makeMeta(now, input.engine),
  });
}

export interface ImportCharacterOptions {
  id?: string;
  name?: string;
  origin?: CharacterDoc["origin"];
  now?: string;
}

/**
 * Import an existing document, for example a duplicate of a saved character or
 * a vault-backed draft. The caller owns the id; duplicate actions pass a new
 * one, while re-import keeps the original id by default.
 */
export function importCharacter(
  source: CharacterDoc,
  options: ImportCharacterOptions = {},
): CharacterDoc {
  const now = options.now ?? new Date().toISOString();
  const doc = cloneCharacterDoc(source);
  return normalizeCharacterDoc({
    ...doc,
    id: options.id ?? doc.id,
    name: options.name ?? doc.name,
    origin: options.origin ?? doc.origin,
    meta: {
      createdAt: doc.meta?.createdAt ?? now,
      updatedAt: now,
      engineVersion: doc.meta?.engineVersion ?? "",
      dlcs: Array.isArray(doc.meta?.dlcs) ? [...doc.meta.dlcs] : [],
    },
  });
}

function canonicalize(value: unknown): unknown {
  if (Array.isArray(value)) return value.map((item) => canonicalize(item));
  if (value !== null && typeof value === "object") {
    const record = value as Record<string, unknown>;
    const result: Record<string, unknown> = {};
    for (const key of Object.keys(record).sort()) {
      const item = record[key];
      if (item !== undefined) result[key] = canonicalize(item);
    }
    return result;
  }
  return value;
}

/** Stable JSON for hashing and equality comparisons. */
export function canonicalJson(value: unknown): string {
  return JSON.stringify(canonicalize(value)) ?? "null";
}

const FNV_OFFSET_BASIS = 0xcbf29ce484222325n;
const FNV_PRIME = 0x100000001b3n;

/** FNV-1a 64-bit, rendered as 16 hex characters. */
export function stableHash(input: string): string {
  let hash = FNV_OFFSET_BASIS;
  for (let index = 0; index < input.length; index += 1) {
    hash ^= BigInt(input.charCodeAt(index));
    hash = BigInt.asUintN(64, hash * FNV_PRIME);
  }
  return hash.toString(16).padStart(16, "0");
}

/**
 * Hash of the canonical document.
 *
 * `meta.updatedAt` is deliberately ignored: saving a draft must not invalidate
 * the snapshot cache when nothing else changed.
 */
export function docHash(doc: CharacterDoc): string {
  const meta = {
    createdAt: doc.meta.createdAt,
    engineVersion: doc.meta.engineVersion,
    dlcs: doc.meta.dlcs,
  };
  return stableHash(canonicalJson({ ...doc, meta }));
}
