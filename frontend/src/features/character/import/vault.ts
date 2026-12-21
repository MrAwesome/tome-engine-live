/**
 * Vault response -> `CharacterDoc` conversion and store application.
 *
 * Contract: `docs/builder-contract.md` §CharacterDoc / §Vault additions; plan
 * §6.3 and §7.9. Imported values become `base`; no mastery is recomputed and no
 * talent `on_learn` side effects are emitted. Vault category names stay as
 * display-name keys until a caller supplies `categoryIdFor`, so the importer can
 * run before the catalog is loaded.
 */

import type { VaultResponse } from "../../../lib/api";
import type {
  Campaign,
  CharacterDoc,
  CharacterOp,
  Stat,
} from "../../../lib/types";
import {
  newCharacterId,
  normalizeCharacterDoc,
  type EngineRef,
} from "../state/doc";
import { emptyOverrides, emptyPools, emptyToggles } from "../state/ops";
import type { CharacterStore } from "../state/store";
import { createVaultDerived } from "../state/vault-derived";
import { loadVaultCharacter } from "./loaders";
import type { PlayerCharacter, VaultLoader } from "./types";

const STAT_IDS: readonly Stat[] = [
  "str",
  "dex",
  "mag",
  "wil",
  "cun",
  "con",
  "lck",
];

interface VaultBaseSource {
  stats?: Record<string, unknown>;
  base_stats?: Record<string, unknown>;
  inc_stats?: Record<string, unknown>;
  talents?: Record<string, unknown>;
  talents_types?: Record<string, unknown>;
  permanent_items?: unknown;
  healing_factor?: unknown;
}

interface RawVaultResponse extends VaultResponse {
  base?: VaultBaseSource;
}

export interface VaultImportOptions {
  id?: string;
  name?: string;
  now?: string;
  engine?: EngineRef;
  /**
   * Optional catalog resolver for vault display names
   * (`"Spell / Fire"` -> `"spell/fire"`). Returning a falsy value keeps the
   * display name, which the contract explicitly allows for unresolved imports.
   */
  categoryIdFor?: (name: string) => string | null | undefined;
}

export interface ImportVaultResult {
  doc: CharacterDoc;
  vault: VaultResponse;
}

function asRecord(value: unknown): Record<string, unknown> {
  return value !== null && typeof value === "object"
    ? (value as Record<string, unknown>)
    : {};
}

function stringValue(
  source: Record<string, unknown>,
  key: string,
): string | undefined {
  const value = source[key];
  return typeof value === "string" && value.trim() ? value : undefined;
}

function numberValue(
  source: Record<string, unknown>,
  key: string,
): number | undefined {
  const value = source[key];
  return typeof value === "number" && Number.isFinite(value) ? value : undefined;
}

function statRecord(value: unknown): Partial<Record<Stat, number>> {
  const source = asRecord(value);
  const result: Partial<Record<Stat, number>> = {};
  for (const stat of STAT_IDS) {
    const number = numberValue(source, stat);
    if (number !== undefined) result[stat] = number;
  }
  return result;
}

function stringArray(value: unknown): string[] {
  return Array.isArray(value)
    ? value.filter((item): item is string => typeof item === "string")
    : [];
}

/** Keep only local, traversal-free doll layer paths the backend serves. */
function iconLayers(value: unknown): string[] {
  return stringArray(value).filter(
    (layer) => layer.startsWith("/images/") && !layer.includes(".."),
  );
}

function talentLevels(value: unknown): Record<string, number> {
  const result: Record<string, number> = {};
  for (const [id, raw] of Object.entries(asRecord(value))) {
    if (typeof raw === "number" && Number.isFinite(raw)) result[id] = raw;
  }
  return result;
}

function talentTypes(
  value: unknown,
  categoryIdFor: VaultImportOptions["categoryIdFor"],
): Record<string, { known: boolean; mastery: number }> {
  const result: Record<string, { known: boolean; mastery: number }> = {};
  for (const [name, entry] of Object.entries(asRecord(value))) {
    const source = asRecord(entry);
    const mastery = numberValue(source, "mastery");
    if (mastery === undefined) continue;
    const known =
      typeof source.known === "boolean" ? source.known : true;
    const key = categoryIdFor?.(name) || name;
    result[key] = { known, mastery };
  }
  return result;
}

function asSex(value: string | undefined): CharacterDoc["identity"]["sex"] {
  return value === "Male" ? "Male" : "Female";
}

function asCampaign(value: string | undefined): Campaign {
  return value === "Orcs" ? "Orcs" : "Maj'Eyal";
}

/**
 * Convert a `/vault` response into a document.
 *
 * `talent_categories` is the fallback when the backend does not send `base`
 * (older vault responses), and it also fills resolved talent IDs so imported
 * characters survive a round trip through the snapshot worker.
 */
export function vaultToCharacterDoc(
  vault: VaultResponse,
  options: VaultImportOptions = {},
): CharacterDoc {
  const source = vault as RawVaultResponse;
  const character = asRecord(vault.character);
  const player = asRecord(vault.player);
  const descriptor = asRecord(player.descriptor);
  const baseSource = asRecord(source.base);
  const now = options.now ?? new Date().toISOString();
  const categoryIdFor = options.categoryIdFor;

  const race =
    stringValue(character, "race") ??
    stringValue(descriptor, "race") ??
    "Cornac";
  const subrace = stringValue(descriptor, "subrace") ?? race;
  const className =
    stringValue(character, "class") ??
    stringValue(descriptor, "class") ??
    "Adventurer";
  const subclass =
    stringValue(descriptor, "subclass") ?? className;

  const baseStats = statRecord(baseSource.stats);
  const stats =
    Object.keys(baseStats).length > 0
      ? baseStats
      : statRecord(player.stats);
  const baseStatValues = statRecord(baseSource.base_stats);
  const incStats = statRecord(baseSource.inc_stats);
  const healingFactor =
    numberValue(baseSource, "healing_factor") ??
    numberValue(player, "healing_factor");

  const levels = talentLevels(baseSource.talents);
  const types = talentTypes(baseSource.talents_types, categoryIdFor);

  for (const category of vault.talent_categories ?? []) {
    const categoryId = categoryIdFor?.(category.name) || category.name;
    if (!(categoryId in types)) {
      types[categoryId] = {
        known: category.known,
        mastery: category.mastery,
      };
    }
    for (const talent of category.talents) {
      if (talent.id && talent.raw_level > 0) {
        levels[talent.id] = talent.raw_level;
      }
    }
  }

  const ops: CharacterOp[] = [];
  if (character.antimagic_adept === true) {
    ops.push({ op: "permanent_action", action: "antimagic_adept" });
  }

  const name =
    options.name ??
    stringValue(character, "name") ??
    "Vault Character";
  const rawLabel =
    stringValue(character, "raw_label") ?? name;
  const engineVersion =
    stringValue(character, "game_version") ??
    options.engine?.version ??
    "";
  const vaultDerived = createVaultDerived(vault.derived);

  return normalizeCharacterDoc({
    schema: 1,
    id: options.id ?? newCharacterId(),
    name,
    origin: "vault",
    identity: {
      race,
      subrace,
      class: className,
      subclass,
      sex: asSex(stringValue(character, "sex") ?? stringValue(descriptor, "sex")),
    },
    campaign: {
      world: asCampaign(
        stringValue(character, "campaign") ??
          stringValue(descriptor, "world"),
      ),
      difficulty:
        stringValue(character, "difficulty") ??
        stringValue(descriptor, "difficulty") ??
        "Insane",
      permadeath:
        stringValue(character, "permadeath") ??
        stringValue(descriptor, "permadeath") ??
        "Roguelike",
    },
    level:
      numberValue(character, "level") ??
      numberValue(player, "level") ??
      1,
    base: {
      stats,
      ...(Object.keys(baseStatValues).length > 0
        ? { base_stats: baseStatValues }
        : {}),
      inc_stats: incStats,
      talents: levels,
      talents_types: types,
      permanent_items: stringArray(baseSource.permanent_items),
      ...(healingFactor !== undefined ? { healing_factor: healingFactor } : {}),
    },
    ops,
    overrides: emptyOverrides(),
    pools: emptyPools(),
    toggles: emptyToggles(),
    vault: {
      url: vault.url,
      raw_label: rawLabel,
      game_version: engineVersion,
      addons: stringArray(vault.addons),
      imported_at: now,
      icon_layers: iconLayers(vault.icon_layers),
    },
    vaultDerived,
    meta: {
      createdAt: now,
      updatedAt: now,
      engineVersion,
      dlcs: options.engine?.dlcs ?? stringArray(vault.addons),
    },
  });
}

/** Build the document and let the T2.2 store apply it as a dirty character. */
export function importVaultIntoStore(
  store: CharacterStore,
  vault: VaultResponse,
  options: VaultImportOptions & { dirty?: boolean } = {},
): ImportVaultResult {
  const { dirty = true, ...docOptions } = options;
  const doc = store.importDoc(vaultToCharacterDoc(vault, docOptions), {
    dirty,
  });
  return { doc, vault };
}

export interface ImportPlayerOptions extends VaultImportOptions {
  loadVault?: VaultLoader;
  dirty?: boolean;
}

/**
 * Select a te4.org listing row: load its vault link, then import the result.
 * The listing name is used only when the vault sheet has no bare name.
 */
export async function importPlayerIntoStore(
  store: CharacterStore,
  character: PlayerCharacter,
  options: ImportPlayerOptions = {},
): Promise<ImportVaultResult> {
  const { loadVault = loadVaultCharacter, dirty, ...docOptions } = options;
  const vault = await loadVault(character.character_vault_link);
  return importVaultIntoStore(store, vault, {
    ...docOptions,
    name: docOptions.name ?? character.name,
    dirty,
  });
}

/** Accept only the canonical te4.org vault URLs the backend parser accepts. */
export function isVaultUrl(value: string): boolean {
  try {
    const url = new URL(value.trim());
    return (
      url.protocol === "https:" &&
      url.hostname === "te4.org" &&
      url.pathname.startsWith("/characters/")
    );
  } catch {
    return false;
  }
}
