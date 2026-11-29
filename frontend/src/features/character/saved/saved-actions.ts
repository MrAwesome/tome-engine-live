/**
 * Saved-character actions that need more than the list row: open, reset to the
 * original vault import, and endgamify.
 *
 * Contract: plan §6.3 and §7.8. Reset replaces the stored document with a fresh
 * vault import under the same UUID; endgamify appends one-way ops (level 50,
 * stats 100, modelled permanent actions, four orbs, computed level pools) and
 * never learns talents.
 */

import { getVault } from "../../../lib/api";
import {
  loadCharacter,
  saveCharacter,
  type CharacterDatabase,
  type CharacterRecord,
} from "../../../db/index";
import type { CharacterDoc, CharacterOp, Stat } from "../../../lib/types";
import { appendOp, type PermanentAction } from "../state/ops";
import type { CharacterStore } from "../state/store";
import type { VaultLoader } from "../import/types";
import {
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

export interface ResetSavedOptions
  extends Omit<VaultImportOptions, "now">,
    SavedActionOptions {
  loadVault?: VaultLoader;
}

export interface ResetSavedResult {
  doc: CharacterDoc;
  record: CharacterRecord;
  vault: Awaited<ReturnType<VaultLoader>>;
}

/** Load a stored record and make it the current clean document. */
export async function openSavedIntoStore(
  store: CharacterStore,
  id: string,
  options: Pick<SavedActionOptions, "database" | "load"> = {},
): Promise<{ doc: CharacterDoc; record: CharacterRecord }> {
  const load =
    options.load ??
    ((characterId: string) =>
      loadCharacter(characterId, { database: options.database }));
  const record = await load(id);
  if (!record) throw new Error(`saved character not found: ${id}`);
  return { doc: store.load(record.doc), record };
}

/**
 * Discard edits by re-importing the saved character's original vault URL.
 * The UUID is preserved so drafts, links, and list identity stay stable.
 */
export async function resetSavedToVault(
  store: CharacterStore,
  id: string,
  options: ResetSavedOptions = {},
): Promise<ResetSavedResult> {
  const { database, loadVault = getVault, now = () => new Date().toISOString() } =
    options;
  const load =
    options.load ??
    ((characterId: string) =>
      loadCharacter(characterId, { database }));
  const save =
    options.save ??
    ((doc: CharacterDoc) => saveCharacter(doc, { database }));

  const record = await load(id);
  if (!record) throw new Error(`saved character not found: ${id}`);
  const url = record.doc.vault?.url;
  if (!url) throw new Error("saved character has no original vault link");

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

/** Apply endgamify to a saved character and make the result current. */
export async function endgamifySaved(
  store: CharacterStore,
  id: string,
  options: SavedActionOptions = {},
): Promise<CharacterDoc> {
  const { database, now = () => new Date().toISOString() } = options;
  const load =
    options.load ??
    ((characterId: string) =>
      loadCharacter(characterId, { database }));
  const save =
    options.save ??
    ((doc: CharacterDoc) => saveCharacter(doc, { database }));

  const record = await load(id);
  if (!record) throw new Error(`saved character not found: ${id}`);
  const next = endgamifyCharacter(record.doc, now());
  await save(next);
  return store.load(next);
}
