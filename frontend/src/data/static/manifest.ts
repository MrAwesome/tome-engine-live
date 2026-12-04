/**
 * Static data manifest types and structural validation.
 *
 * Contract: `docs/builder-contract.md` §Static frontend data. The manifest is
 * the only unversioned entry point; every other file is addressed relative to
 * it and stamped with `?v=<dataVersion>`. Validation here is deliberately
 * structural (no hashing) so boot stays cheap; the generator's `--verify` mode
 * owns cryptographic integrity.
 */

import { ApiError } from "../../lib/api";
import type {
  EngineIdentity,
  PresetContext,
  PresetId,
} from "../../lib/types";

export interface StaticDataFileRef {
  path: string;
  bytes: number;
  /** Present in generated data; integrity is checked by the generator. */
  sha256?: string;
}

export interface StaticPresetEntry {
  index: StaticDataFileRef;
  categories: Record<string, StaticDataFileRef>;
}

export interface StaticDataManifest {
  schema: 1;
  engine: EngineIdentity;
  dataVersion: string;
  catalog: StaticDataFileRef;
  presetContexts: PresetContext[];
  presets: Record<string, StaticPresetEntry>;
}

export const PRESET_CONTEXTS: readonly PresetContext[] = [
  "early",
  "mid",
  "late",
  "early-adept",
  "mid-adept",
  "late-adept",
];

const PRESET_IDS: readonly PresetId[] = ["early", "mid", "late"];

export function isPresetContext(value: unknown): value is PresetContext {
  return (
    typeof value === "string" &&
    (PRESET_CONTEXTS as readonly string[]).includes(value)
  );
}

export function isPresetId(value: unknown): value is PresetId {
  return (
    typeof value === "string" && (PRESET_IDS as readonly string[]).includes(value)
  );
}

function malformed(message: string): ApiError {
  return new ApiError(
    { error: `malformed static data manifest: ${message}`, code: "static_manifest_invalid" },
    0,
  );
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isStringArray(value: unknown): value is string[] {
  return Array.isArray(value) && value.every((item) => typeof item === "string");
}

export function isEngineIdentity(value: unknown): value is EngineIdentity {
  if (!isRecord(value)) return false;
  return (
    typeof value.version === "string" &&
    value.version.length > 0 &&
    typeof value.dlcHash === "string" &&
    isStringArray(value.dlcs)
  );
}

function parseFileRef(value: unknown, label: string): StaticDataFileRef {
  if (!isRecord(value)) throw malformed(`${label} must be an object`);
  if (typeof value.path !== "string" || value.path.length === 0) {
    throw malformed(`${label}.path must be a non-empty string`);
  }
  if (typeof value.bytes !== "number" || !Number.isFinite(value.bytes)) {
    throw malformed(`${label}.bytes must be a number`);
  }
  return {
    path: value.path,
    bytes: value.bytes,
    ...(typeof value.sha256 === "string" ? { sha256: value.sha256 } : {}),
  };
}

/**
 * Validate the unversioned manifest and return a normalized copy.
 *
 * Unknown preset keys are rejected so a broken manifest cannot advertise a
 * context the app cannot resolve. Contexts listed in `presetContexts` must each
 * have a preset entry.
 */
export function parseStaticDataManifest(value: unknown): StaticDataManifest {
  if (!isRecord(value)) throw malformed("root must be an object");
  if (value.schema !== 1) throw malformed("schema must be 1");
  if (!isEngineIdentity(value.engine)) throw malformed("engine is invalid");
  if (typeof value.dataVersion !== "string" || value.dataVersion.length === 0) {
    throw malformed("dataVersion must be a non-empty string");
  }

  const catalog = parseFileRef(value.catalog, "catalog");

  if (!Array.isArray(value.presetContexts) || value.presetContexts.length === 0) {
    throw malformed("presetContexts must be a non-empty array");
  }
  const presetContexts: PresetContext[] = [];
  for (const [index, context] of value.presetContexts.entries()) {
    if (!isPresetContext(context)) {
      throw malformed(`presetContexts[${index}] is not a preset context`);
    }
    if (presetContexts.includes(context)) {
      throw malformed(`presetContexts contains duplicate ${context}`);
    }
    presetContexts.push(context);
  }

  if (!isRecord(value.presets)) throw malformed("presets must be an object");
  const presets: Record<string, StaticPresetEntry> = {};
  for (const [context, entry] of Object.entries(value.presets)) {
    if (!isPresetContext(context)) {
      throw malformed(`presets.${context} is not a preset context`);
    }
    if (!presetContexts.includes(context)) {
      throw malformed(`presets.${context} is not listed in presetContexts`);
    }
    if (!isRecord(entry)) throw malformed(`presets.${context} must be an object`);
    if (!isRecord(entry.categories)) {
      throw malformed(`presets.${context}.categories must be an object`);
    }
    const categories: Record<string, StaticDataFileRef> = {};
    for (const [categoryId, ref] of Object.entries(entry.categories)) {
      categories[categoryId] = parseFileRef(
        ref,
        `presets.${context}.categories.${categoryId}`,
      );
    }
    presets[context] = {
      index: parseFileRef(entry.index, `presets.${context}.index`),
      categories,
    };
  }

  for (const context of presetContexts) {
    if (!presets[context]) {
      throw malformed(`presetContexts lists ${context} without a preset entry`);
    }
  }

  return {
    schema: 1,
    engine: {
      version: value.engine.version,
      dlcs: [...value.engine.dlcs],
      dlcHash: value.engine.dlcHash,
    },
    dataVersion: value.dataVersion,
    catalog,
    presetContexts,
    presets,
  };
}
