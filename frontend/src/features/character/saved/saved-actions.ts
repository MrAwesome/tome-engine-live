/**
 * Saved-character actions that need more than the list row: open, reset to the
 * saved vault baseline, reload from te4.org, and endgamify.
 *
 * Contract: docs/builder-contract.md §Saved vault reset and reload. Local reset
 * only clears the stored ops/overrides/pools under the same UUID; network reload
 * rebuilds the document from the stored vault URL. Endgamify appends one-way ops
 * (level 50, stats 100, modelled permanent actions, four orbs, computed level
 * pools) and never learns talents.
 */

import * as db from "../../../db/index";
import type {
  CharacterDatabase,
  CharacterRecord,
} from "../../../db/index";
import { getVault } from "../../../lib/api";
import type { CharacterDoc, CharacterOp, Stat } from "../../../lib/types";
import { appendOp, type PermanentAction } from "../state/ops";
import type { CharacterStore } from "../state/store";
import type { VaultLoader } from "../import/types";
import {
  isVaultUrl,
  vaultToCharacterDoc,
  type VaultImportOptions,
} from "../import/vault";

export const ENDGAME_LEVEL = 50;
export const ENDGAME_STAT_VALUE = 100;

export const ENDGAME_STATS: readonly Stat[] = [
  "str",
  "dex",
  "mag",
  "wil",
  "cun",
  "con",
  "lck",
];

/**
 * Every permanent action modelled by the builder, including both heart steps
 * and all four orbs. The ops replay in order, so the heart ends corrupted and
 * eaten. Christmas/ring are toggles, not permanent actions, and are untouched.
 */
export const ENDGAME_ACTIONS: readonly PermanentAction[] = [
  "corrupt_heart",
  "corrupted_heart",
  "wyrm_bile",
  "elixir_focus",
  "elixir_foundations",
  "elixir_brawn",
  "elixir_stoneskin",
  "elixir_fox",
  "elixir_avoidance",
  "elixir_precision",
  "elixir_mysticism",
  "elixir_savior",
  "elixir_mastery",
  "elixir_explosive_force",
  "elixir_serendipity",
  "antimagic",
  "antimagic_adept",
  "orb_undeath",
  "orb_dragon",
  "orb_elements",
  "orb_destruction",
];

export function endgamifyOps(): CharacterOp[] {
  const ops: CharacterOp[] = [{ op: "set_level", level: ENDGAME_LEVEL }];
  for (const stat of ENDGAME_STATS) {
    ops.push({
      op: "set_stat",
      stat,
      value: ENDGAME_STAT_VALUE,
      field: "stats",
    });
  }
  for (const action of ENDGAME_ACTIONS) {
    ops.push({ op: "permanent_action", action });
  }
  // Re-show computed pools after level 50; a manual override would otherwise
  // keep hiding the level's stat/class/generic/category totals.
  ops.push({ op: "set_pool_mode", mode: "computed" });
  return ops;
}

/**
 * Append the endgame ops. `level` is also set on the document top level so the
 * saved row, header, and sheet agree before the next snapshot round trip; stats
 * remain `base` + ops, as the contract requires.
 */
export function endgamifyCharacter(
  doc: CharacterDoc,
  now: string = new Date().toISOString(),
): CharacterDoc {
  let next = doc;
  for (const op of endgamifyOps()) {
    next = appendOp(next, op, now).doc;
  }
  return {
    ...next,
    level: ENDGAME_LEVEL,
    meta: { ...next.meta, updatedAt: now },
  };
}

type LoadSaved = (id: string) => Promise<CharacterRecord | null>;
type SaveSaved = (doc: CharacterDoc) => Promise<unknown>;

export interface SavedActionOptions {
  database?: CharacterDatabase;
  load?: LoadSaved;
  save?: SaveSaved;
  now?: () => string;
}

export interface ResetSavedOptions extends SavedActionOptions {}

export interface ResetSavedResult {
  doc: CharacterDoc;
  record: CharacterRecord;
}

export interface ReloadSavedOptions
  extends Omit<VaultImportOptions, "id" | "now">,
    SavedActionOptions {
  loadVault?: VaultLoader;
}

export interface ReloadSavedResult extends ResetSavedResult {
  vault: Awaited<ReturnType<VaultLoader>>;
}

export interface ReloadCurrentOptions
  extends Omit<VaultImportOptions, "id" | "now">,
    SavedActionOptions {
  /** The document to reload; defaults to the store's current document. */
  doc?: CharacterDoc;
  /** True when a saved row already exists for this UUID. */
  saved?: boolean;
  loadVault?: VaultLoader;
}

export interface ReloadCurrentResult {
  doc: CharacterDoc;
  vault: Awaited<ReturnType<VaultLoader>>;
  /** Whether the reload overwrote a saved record. */
  saved: boolean;
}

function defaults(options: SavedActionOptions): {
  load: LoadSaved;
  save: SaveSaved;
  now: () => string;
} {
  return {
    load:
      options.load ??
      ((characterId: string) =>
        db.loadCharacter(characterId, { database: options.database })),
    save:
      options.save ??
      ((doc: CharacterDoc) =>
        db.saveCharacter(doc, { database: options.database })),
    now: options.now ?? (() => new Date().toISOString()),
  };
}

/** The local reset shape shared with the character chip. */
function resetDoc(doc: CharacterDoc, now: string): CharacterDoc {
  return {
    ...doc,
    origin: "vault",
    ops: [],
    overrides: { derived: {}, effective_levels: {}, mastery: {} },
    pools: { mode: "computed", manual: {} },
    meta: { ...doc.meta, updatedAt: now },
  };
}

function requireVaultUrl(
  doc: CharacterDoc,
  missing: string,
  invalid: string,
): string {
  const url = doc.vault?.url;
  if (!url) throw new Error(missing);
  if (!isVaultUrl(url)) throw new Error(invalid);
  return url;
}

/** Load a stored record and make it the current clean document. */
export async function openSavedIntoStore(
  store: CharacterStore,
  id: string,
  options: Pick<SavedActionOptions, "database" | "load"> = {},
): Promise<{ doc: CharacterDoc; record: CharacterRecord }> {
  const { load } = defaults(options);
  const record = await load(id);
  if (!record) throw new Error(`saved character not found: ${id}`);
  return { doc: store.load(record.doc), record };
}

/**
 * Discard edits locally by clearing ops, overrides, and manual pools under the
 * saved character's UUID. This never contacts te4.org.
 */
export async function resetSavedToVault(
  store: CharacterStore,
  id: string,
  options: ResetSavedOptions = {},
): Promise<ResetSavedResult> {
  const { load, save, now } = defaults(options);

  const record = await load(id);
  if (!record) throw new Error(`saved character not found: ${id}`);
  const doc = resetDoc(record.doc, now());
  await save(doc);
  store.load(doc);
  return { doc, record };
}

/**
 * Fetch the saved character's original te4.org vault and rebuild it under the
 * same UUID. This is the only saved-row action that contacts the network.
 */
export async function reloadSavedFromVault(
  store: CharacterStore,
  id: string,
  options: ReloadSavedOptions = {},
): Promise<ReloadSavedResult> {
  const { load, save, now } = defaults(options);
  const { loadVault = getVault } = options;

  const record = await load(id);
  if (!record) throw new Error(`saved character not found: ${id}`);
  const url = requireVaultUrl(
    record.doc,
    "saved character has no original vault link",
    "saved character has no valid te4.org vault link",
  );

  const vault = await loadVault(url);
  const doc = vaultToCharacterDoc(vault, {
    id: record.doc.id,
    name: options.name,
    engine: options.engine,
    categoryIdFor: options.categoryIdFor,
    now: now(),
  });
  await save(doc);
  store.load(doc);
  return { doc, record, vault };
}

/**
 * Reload the current imported document from its te4.org vault.
 *
 * A saved record is overwritten and loaded clean. An unsaved current import is
 * replaced in memory and stays dirty; no saved row is created.
 */
export async function reloadCurrentFromVault(
  store: CharacterStore,
  options: ReloadCurrentOptions = {},
): Promise<ReloadCurrentResult> {
  const { save, now } = defaults(options);
  const { loadVault = getVault } = options;

  const current = options.doc ?? store.getState().doc;
  if (!current) throw new Error("no current character to reload");
  const url = requireVaultUrl(
    current,
    "current character has no original vault link",
    "current character has no valid te4.org vault link",
  );

  const vault = await loadVault(url);
  const doc = vaultToCharacterDoc(vault, {
    id: current.id,
    name: options.name,
    engine: options.engine,
    categoryIdFor: options.categoryIdFor,
    now: now(),
  });

  if (options.saved) {
    await save(doc);
    store.load(doc);
    return { doc, vault, saved: true };
  }

  store.importDoc(doc, { dirty: true });
  return { doc, vault, saved: false };
}

/** Apply endgamify to a saved character and make the result current. */
export async function endgamifySaved(
  store: CharacterStore,
  id: string,
  options: SavedActionOptions = {},
): Promise<CharacterDoc> {
  const { load, save, now } = defaults(options);

  const record = await load(id);
  if (!record) throw new Error(`saved character not found: ${id}`);
  const next = endgamifyCharacter(record.doc, now());
  await save(next);
  return store.load(next);
}
