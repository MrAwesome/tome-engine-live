/**
 * Saved-character CRUD, keyed by the UUID in `CharacterDoc.id`.
 *
 * Explicit saves live in the `characters` table and are separate from
 * autosaved drafts. Saving or deleting a character clears its matching draft,
 * because the draft has either been promoted or discarded with its owner.
 */

import type { CharacterDoc } from "../lib/types";
import {
  assertSupportedSchema,
  getCharacterDatabase,
  newUuid,
  type CharacterDatabase,
  type CharacterRecord,
  type CharacterSummary,
} from "./database";

export interface DatabaseOptions {
  database?: CharacterDatabase;
}

export interface DuplicateCharacterOptions extends DatabaseOptions {
  /** Explicit UUID destination; defaults to a fresh UUID. */
  id?: string;
  /** Optional new name; defaults to the source name. */
  name?: string;
  /** Injectable ISO timestamp for deterministic tests. */
  now?: string;
}

export interface RenameCharacterOptions extends DatabaseOptions {
  /** Injectable ISO timestamp for deterministic tests. */
  now?: string;
}

/** Build the persisted row from a document without mutating the document. */
export function characterRecordFromDoc(doc: CharacterDoc): CharacterRecord {
  return {
    schema: doc.schema,
    id: doc.id,
    name: doc.name,
    origin: doc.origin,
    level: doc.level,
    createdAt: doc.meta.createdAt,
    updatedAt: doc.meta.updatedAt,
    engineVersion: doc.meta.engineVersion,
    doc,
  };
}

export function characterSummaryFromRecord(
  record: CharacterRecord,
): CharacterSummary {
  return {
    id: record.id,
    name: record.name,
    origin: record.origin,
    level: record.level,
    schema: record.schema,
    createdAt: record.createdAt,
    updatedAt: record.updatedAt,
    identity: record.doc.identity,
    ...(record.doc.vault?.url ? { vaultUrl: record.doc.vault.url } : {}),
    ...(record.doc.vault?.icon_layers?.length
      ? { iconLayers: record.doc.vault.icon_layers }
      : {}),
  };
}

function validate(record: CharacterRecord): CharacterRecord {
  assertSupportedSchema(record.schema);
  assertSupportedSchema(record.doc.schema);
  return record;
}

/**
 * Insert or update a saved character.
 *
 * The document's `meta.updatedAt` is the row suffix, so edits committed through
 * the store sort correctly without a second clock.
 */
export async function saveCharacter(
  doc: CharacterDoc,
  options: DatabaseOptions = {},
): Promise<CharacterRecord> {
  assertSupportedSchema(doc.schema);
  const database = options.database ?? getCharacterDatabase();
  const record = characterRecordFromDoc(doc);

  await database.transaction(
    "rw",
    database.characters,
    database.drafts,
    async () => {
      await database.characters.put(record);
      await database.drafts.delete(doc.id);
    },
  );

  return record;
}

/** Newest first, without loading full documents. */
export async function listCharacters(
  options: DatabaseOptions = {},
): Promise<CharacterSummary[]> {
  const database = options.database ?? getCharacterDatabase();
  const records = await database.characters
    .orderBy("updatedAt")
    .reverse()
    .toArray();
  return records.map(validate).map(characterSummaryFromRecord);
}

/**
 * Rename one saved character.
 *
 * The display name is written to both the document and the listing row, and
 * `meta.updatedAt` (the row's sort key) is bumped to the rename time. Blank
 * names and names already used by another saved character are rejected.
 */
export async function renameCharacter(
  id: string,
  name: string,
  options: RenameCharacterOptions = {},
): Promise<CharacterRecord> {
  const database = options.database ?? getCharacterDatabase();
  const record = await database.characters.get(id);
  if (!record) throw new Error(`character not found: ${id}`);
  validate(record);

  const nextName = name.trim();
  if (!nextName) throw new Error("Character name cannot be empty.");
  if (nextName === record.name) return record;

  const clash = await database.characters
    .filter(
      (candidate) =>
        candidate.id !== id &&
        candidate.name.trim().toLowerCase() === nextName.toLowerCase(),
    )
    .first();
  if (clash) throw new Error(`A character named "${nextName}" already exists.`);

  const now = options.now ?? new Date().toISOString();
  const renamed: CharacterDoc = {
    ...record.doc,
    name: nextName,
    meta: {
      ...record.doc.meta,
      updatedAt: now,
    },
  };
  const next = characterRecordFromDoc(renamed);
  await database.characters.put(next);
  return next;
}

/** Return the full record, or `null` when the UUID does not exist. */
export async function loadCharacter(
  id: string,
  options: DatabaseOptions = {},
): Promise<CharacterRecord | null> {
  const database = options.database ?? getCharacterDatabase();
  const record = await database.characters.get(id);
  return record ? validate(record) : null;
}

/** Delete a saved character and its autosaved draft, if any. */
export async function deleteCharacter(
  id: string,
  options: DatabaseOptions = {},
): Promise<void> {
  const database = options.database ?? getCharacterDatabase();
  await database.transaction(
    "rw",
    database.characters,
    database.drafts,
    async () => {
      await database.characters.delete(id);
      await database.drafts.delete(id);
    },
  );
}

/**
 * Copy a saved character under a fresh UUID.
 *
 * Name and id are caller-controlled; the document body (ops, base, toggles)
 * is preserved. Timestamps restart so the copy sorts as newly modified.
 */
export async function duplicateCharacter(
  id: string,
  options: DuplicateCharacterOptions = {},
): Promise<CharacterRecord> {
  const database = options.database ?? getCharacterDatabase();
  const source = await loadCharacter(id, { database });
  if (!source) throw new Error(`character not found: ${id}`);

  const now = options.now ?? new Date().toISOString();
  const copy: CharacterDoc = {
    ...source.doc,
    id: options.id ?? newUuid(),
    name: options.name ?? source.doc.name,
    meta: {
      ...source.doc.meta,
      createdAt: now,
      updatedAt: now,
    },
  };
  const record = characterRecordFromDoc(copy);
  await database.characters.put(record);
  return record;
}
