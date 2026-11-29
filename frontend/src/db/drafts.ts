/**
 * Autosaved drafts, keyed by `CharacterDoc.id`.
 *
 * Drafts are deliberately not part of the saved list. Reload recovery reads the
 * most recently updated draft unless a specific UUID is requested.
 */

import type { CharacterDoc } from "../lib/types";
import {
  assertSupportedSchema,
  getCharacterDatabase,
  type CharacterDatabase,
  type DraftRecord,
  type DraftSummary,
} from "./database";

export interface DraftDatabaseOptions {
  database?: CharacterDatabase;
}

export function draftRecordFromDoc(doc: CharacterDoc): DraftRecord {
  return {
    schema: doc.schema,
    id: doc.id,
    name: doc.name,
    createdAt: doc.meta.createdAt,
    updatedAt: doc.meta.updatedAt,
    doc,
  };
}

export function draftSummaryFromRecord(record: DraftRecord): DraftSummary {
  return {
    id: record.id,
    name: record.name,
    schema: record.schema,
    createdAt: record.createdAt,
    updatedAt: record.updatedAt,
  };
}

function validate(record: DraftRecord): DraftRecord {
  assertSupportedSchema(record.schema);
  assertSupportedSchema(record.doc.schema);
  return record;
}

/** Insert or replace the current draft snapshot. */
export async function saveDraft(
  doc: CharacterDoc,
  options: DraftDatabaseOptions = {},
): Promise<DraftRecord> {
  assertSupportedSchema(doc.schema);
  const database = options.database ?? getCharacterDatabase();
  const record = draftRecordFromDoc(doc);
  await database.drafts.put(record);
  return record;
}

/**
 * Load one draft by UUID, or the newest draft when `id` is omitted.
 *
 * Newest-first ordering uses `meta.updatedAt`, which the store advances on
 * every operation. Returns `null` when no matching draft exists.
 */
export async function loadDraft(
  id?: string,
  options: DraftDatabaseOptions = {},
): Promise<DraftRecord | null> {
  const database = options.database ?? getCharacterDatabase();
  const record =
    id === undefined
      ? await database.drafts.orderBy("updatedAt").last()
      : await database.drafts.get(id);
  return record ? validate(record) : null;
}

/** Newest first, without loading full documents. */
export async function listDrafts(
  options: DraftDatabaseOptions = {},
): Promise<DraftSummary[]> {
  const database = options.database ?? getCharacterDatabase();
  const records = await database.drafts
    .orderBy("updatedAt")
    .reverse()
    .toArray();
  return records.map(validate).map(draftSummaryFromRecord);
}

/** Remove one draft; explicit save/delete call this too. */
export async function clearDraft(
  id: string,
  options: DraftDatabaseOptions = {},
): Promise<void> {
  const database = options.database ?? getCharacterDatabase();
  await database.drafts.delete(id);
}

/** Remove every draft, for an explicit "discard all drafts" action. */
export async function clearAllDrafts(
  options: DraftDatabaseOptions = {},
): Promise<void> {
  const database = options.database ?? getCharacterDatabase();
  await database.drafts.clear();
}
