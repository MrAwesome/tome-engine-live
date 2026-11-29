/**
 * Draft recovery for the "reload the page" path.
 *
 * The caller decides whether to prompt; this helper only loads the newest (or
 * requested) draft and applies it to the store as a dirty document, so edits
 * continue autosaving under the same UUID.
 */

import type { CharacterDoc } from "../../../lib/types";
import {
  loadDraft,
  type DraftDatabaseOptions,
  type DraftRecord,
} from "../../../db/index";
import type { CharacterStore } from "../state";

export interface RecoverDraftOptions extends DraftDatabaseOptions {
  /** Specific draft UUID; the newest draft is used when omitted. */
  id?: string;
}

export interface RecoveredDraft {
  /** Persisted draft row, including its schema version. */
  record: DraftRecord;
  /** Document as loaded into the store. */
  doc: CharacterDoc;
}

/**
 * Load and apply a draft. Returns `null` when no draft exists.
 *
 * Recovery marks the store dirty because a draft is by definition not an
 * explicit save; the saved list stays unchanged until the user saves.
 */
export async function recoverDraft(
  store: CharacterStore,
  options: RecoverDraftOptions = {},
): Promise<RecoveredDraft | null> {
  const record = await loadDraft(options.id, { database: options.database });
  if (!record) return null;
  const doc = store.importDoc(record.doc, { dirty: true });
  return { record, doc };
}
