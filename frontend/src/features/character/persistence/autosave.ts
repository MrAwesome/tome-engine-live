/**
 * Debounced autosave from the character store into IndexedDB drafts.
 *
 * Contract: plan §6.3. Autosave never marks the store clean: only an explicit
 * save promotes a draft into the saved-character table. The controller keeps
 * only the newest dirty document, so rapid edits collapse into one write.
 */

import {
  getCharacterDatabase,
  saveDraft,
  type DraftDatabaseOptions,
  type DraftRecord,
} from "../../../db/index";
import { docHash, type CharacterStore } from "../state";

export type AutosaveScheduler = (
  callback: () => void,
  delayMs: number,
) => unknown;

export type AutosaveCancelScheduled = (handle: unknown) => void;

export interface AutosaveOptions extends DraftDatabaseOptions {
  /** Quiet period before writing; default 750 ms. */
  delayMs?: number;
  /** Injectable timer for deterministic tests. */
  schedule?: AutosaveScheduler;
  /** Injectable timer cancel for deterministic tests. */
  cancelScheduled?: AutosaveCancelScheduled;
  /** Observability hooks for the save/menu UI. */
  onSave?: (record: DraftRecord) => void;
  onError?: (error: unknown) => void;
}

export interface AutosaveController {
  /** Write the current dirty document now and clear the pending timer. */
  flush(): Promise<void>;
  /** Resolve after the most recently queued write settles. */
  whenIdle(): Promise<void>;
  /** Drop a pending write without saving it. */
  cancel(): void;
  /** Unsubscribe and drop pending work; call `flush()` first to persist it. */
  dispose(): void;
  pending(): boolean;
}

interface Candidate {
  doc: NonNullable<ReturnType<CharacterStore["getState"]>["doc"]>;
  hash: string;
}

export function startAutosave(
  store: CharacterStore,
  options: AutosaveOptions = {},
): AutosaveController {
  const database = options.database ?? getCharacterDatabase();
  const delayMs = options.delayMs ?? 750;
  const scheduleTask =
    options.schedule ??
    ((callback: () => void, delay: number) => setTimeout(callback, delay));
  const cancelTask =
    options.cancelScheduled ??
    ((handle: unknown) =>
      clearTimeout(handle as ReturnType<typeof setTimeout>));

  let timer: unknown = null;
  let disposed = false;
  let writing: Promise<void> = Promise.resolve();
  let lastSaved: { id: string; hash: string } | null = null;

  function candidate(): Candidate | null {
    const state = store.getState();
    if (!state.doc || !state.dirty) return null;
    const hash = state.docHash ?? docHash(state.doc);
    if (lastSaved?.id === state.doc.id && lastSaved.hash === hash) {
      return null;
    }
    return { doc: state.doc, hash };
  }

  async function saveNow(): Promise<void> {
    const next = candidate();
    if (!next) return;
    try {
      const record = await saveDraft(next.doc, { database });
      lastSaved = { id: next.doc.id, hash: next.hash };
      options.onSave?.(record);
    } catch (error) {
      // Let the next store change retry instead of wedging autosave.
      lastSaved = null;
      options.onError?.(error);
    }
  }

  async function flush(): Promise<void> {
    cancel();
    const flushed = writing.then(saveNow, saveNow);
    writing = flushed;
    await flushed;
  }

  function cancel(): void {
    if (timer === null) return;
    cancelTask(timer);
    timer = null;
  }

  function schedule(): void {
    if (disposed) return;
    if (!candidate()) {
      cancel();
      return;
    }
    if (timer !== null) cancelTask(timer);
    timer = scheduleTask(() => {
      timer = null;
      void flush();
    }, delayMs);
  }

  const unsubscribe = store.subscribe(() => schedule());
  schedule();

  return {
    flush,
    whenIdle: () => writing,
    cancel,
    dispose() {
      if (disposed) return;
      disposed = true;
      unsubscribe();
      cancel();
    },
    pending: () => timer !== null,
  };
}
