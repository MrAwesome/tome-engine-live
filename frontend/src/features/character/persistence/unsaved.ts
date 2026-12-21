/**
 * Native unload guard plus next-load recovery for unsaved characters.
 *
 * The browser owns the `beforeunload` prompt. This module cannot render a dialog
 * underneath it or learn whether the user chose to leave. It only leaves a
 * synchronous localStorage backup that the app can offer to recover on the next
 * boot, after the native prompt has already done its job.
 *
 * Contract: `docs/builder-contract.md` §Character save and recovery.
 */

import type { CharacterDoc } from "../../../lib/types";
import {
  docHash,
  normalizeCharacterDoc,
  type CharacterStore,
} from "../state";

/** Schema of the localStorage envelope, separate from `CharacterDoc.schema`. */
export const UNSAVED_SNAPSHOT_SCHEMA = 1;
export const UNSAVED_STORAGE_PREFIX = "tome-builder.unsaved.";

export interface UnsavedSnapshot {
  schema: typeof UNSAVED_SNAPSHOT_SCHEMA;
  doc: CharacterDoc;
  /** Canonical `docHash()` at write time. */
  hash: string;
  /** ISO timestamp used to pick the newest snapshot on boot. */
  timestamp: string;
}

/** Minimal localStorage surface; injectable for tests and private modes. */
export interface UnsavedStorage {
  readonly length: number;
  key(index: number): string | null;
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
  removeItem(key: string): void;
}

/** The pieces of `window` the guard needs. */
export interface UnsavedEventTarget {
  addEventListener(type: string, listener: EventListener): void;
  removeEventListener(type: string, listener: EventListener): void;
}

export interface UnsavedSnapshotOptions {
  storage?: UnsavedStorage | null;
  now?: () => string;
}

export interface UnsavedGuardOptions extends UnsavedSnapshotOptions {
  target?: UnsavedEventTarget | null;
}

export interface UnsavedGuard {
  /** Remove listeners and unsubscribe from the store. */
  dispose(): void;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/** `window.localStorage`, or null when storage is unavailable/blocked. */
export function getUnsavedStorage(): UnsavedStorage | null {
  try {
    if (typeof window === "undefined") return null;
    return window.localStorage;
  } catch {
    return null;
  }
}

export function unsavedSnapshotKey(docId: string): string {
  return `${UNSAVED_STORAGE_PREFIX}${docId}`;
}

function storageOr(
  storage: UnsavedStorage | null | undefined,
): UnsavedStorage | null {
  return storage === undefined ? getUnsavedStorage() : storage;
}

function parseSnapshot(
  raw: string | null,
  expectedId?: string,
): UnsavedSnapshot | null {
  if (!raw) return null;

  let parsed: unknown;
  try {
    parsed = JSON.parse(raw);
  } catch {
    return null;
  }

  if (!isRecord(parsed) || parsed.schema !== UNSAVED_SNAPSHOT_SCHEMA) {
    return null;
  }

  const { doc, hash, timestamp } = parsed;
  if (!isRecord(doc) || doc.schema !== 1) return null;
  if (typeof doc.id !== "string" || doc.id.trim() === "") return null;
  if (expectedId !== undefined && doc.id !== expectedId) return null;
  if (typeof hash !== "string" || hash === "") return null;
  if (typeof timestamp !== "string" || timestamp === "") return null;

  try {
    // Reject malformed documents and snapshots whose stored hash no longer
    // matches their content. A missing or older backup simply means no prompt.
    const candidate = doc as unknown as CharacterDoc;
    normalizeCharacterDoc(candidate);
    if (docHash(candidate) !== hash) return null;
  } catch {
    return null;
  }

  return {
    schema: UNSAVED_SNAPSHOT_SCHEMA,
    doc: doc as unknown as CharacterDoc,
    hash,
    timestamp,
  };
}

/**
 * Synchronously back up a dirty document.
 *
 * Returns the written snapshot, or null when storage is missing/full/blocked.
 * Callers on an unload path must ignore failures and continue.
 */
export function writeUnsavedSnapshot(
  doc: CharacterDoc,
  options: UnsavedSnapshotOptions = {},
): UnsavedSnapshot | null {
  const storage = storageOr(options.storage);
  if (!storage) return null;

  const snapshot: UnsavedSnapshot = {
    schema: UNSAVED_SNAPSHOT_SCHEMA,
    doc,
    hash: docHash(doc),
    timestamp: options.now?.() ?? new Date().toISOString(),
  };

  try {
    storage.setItem(unsavedSnapshotKey(doc.id), JSON.stringify(snapshot));
    return snapshot;
  } catch {
    // Quota and security errors must never block unload.
    return null;
  }
}

/** Read and validate one document's snapshot, or null when absent/corrupt. */
export function readUnsavedSnapshot(
  docId: string,
  storage: UnsavedStorage | null = getUnsavedStorage(),
): UnsavedSnapshot | null {
  if (!storage) return null;
  try {
    return parseSnapshot(storage.getItem(unsavedSnapshotKey(docId)), docId);
  } catch {
    return null;
  }
}

/** Newest valid snapshot across every stored document, or null. */
export function readLatestUnsavedSnapshot(
  storage: UnsavedStorage | null = getUnsavedStorage(),
): UnsavedSnapshot | null {
  if (!storage) return null;

  try {
    const keys: string[] = [];
    for (let index = 0; index < storage.length; index += 1) {
      const key = storage.key(index);
      if (key?.startsWith(UNSAVED_STORAGE_PREFIX)) keys.push(key);
    }

    let latest: UnsavedSnapshot | null = null;
    let latestTime = Number.NEGATIVE_INFINITY;
    for (const key of keys) {
      const docId = key.slice(UNSAVED_STORAGE_PREFIX.length);
      const snapshot = parseSnapshot(storage.getItem(key), docId);
      if (!snapshot) continue;
      const parsedTime = Date.parse(snapshot.timestamp);
      const score = Number.isFinite(parsedTime) ? parsedTime : 0;
      if (!latest || score > latestTime) {
        latest = snapshot;
        latestTime = score;
      }
    }
    return latest;
  } catch {
    return null;
  }
}

/** Delete a stale or explicitly discarded snapshot. */
export function clearUnsavedSnapshot(
  docId: string,
  storage: UnsavedStorage | null = getUnsavedStorage(),
): void {
  if (!storage) return;
  try {
    storage.removeItem(unsavedSnapshotKey(docId));
  } catch {
    // Cleanup is best-effort; the backup is never authoritative.
  }
}

/**
 * Load a snapshot through `normalizeCharacterDoc()` and mark it dirty.
 *
 * The snapshot itself is deliberately kept until the recovered document is
 * saved or explicitly discarded, so another reload still has a backup.
 */
export function recoverUnsavedSnapshot(
  store: CharacterStore,
  snapshot: UnsavedSnapshot,
): CharacterDoc {
  const doc = normalizeCharacterDoc(snapshot.doc);
  return store.importDoc(doc, { dirty: true });
}

/**
 * Install the unload guard while the store holds a dirty document.
 *
 * Dirty documents install both listeners; saving or loading a clean document
 * removes them and clears that document's backup. `dispose()` removes them on
 * unmount without deleting the last backup.
 */
export function installUnsavedGuard(
  store: CharacterStore,
  options: UnsavedGuardOptions = {},
): UnsavedGuard {
  const storage = storageOr(options.storage);
  const target =
    options.target === undefined
      ? typeof window === "undefined"
        ? null
        : window
      : options.target;

  let listening = false;
  let disposed = false;
  let previousDirtyId: string | null = null;

  const persist = () => {
    try {
      const state = store.getState();
      if (!state.doc || !state.dirty) return;
      writeUnsavedSnapshot(state.doc, { storage, now: options.now });
    } catch {
      // A best-effort backup must never prevent the browser from unloading.
    }
  };

  const onBeforeUnload = (event: Event) => {
    event.preventDefault();
    // Legacy but required: the browser shows its own native confirmation.
    (event as BeforeUnloadEvent).returnValue = "";
    persist();
  };

  const onPageHide = () => {
    persist();
  };

  const setListening = (next: boolean) => {
    if (!target || next === listening) return;
    if (next) {
      target.addEventListener("beforeunload", onBeforeUnload);
      target.addEventListener("pagehide", onPageHide);
    } else {
      target.removeEventListener("beforeunload", onBeforeUnload);
      target.removeEventListener("pagehide", onPageHide);
    }
    listening = next;
  };

  const sync = () => {
    if (disposed) return;
    const state = store.getState();
    const currentId = state.doc?.id ?? null;
    const dirty = state.doc !== null && state.dirty;

    setListening(dirty);

    // A successful save (or loading the saved version of the same document)
    // makes that document's backup obsolete. Merely switching to another
    // clean document is not an explicit discard, so leave its backup alone.
    if (previousDirtyId !== null && previousDirtyId === currentId && !dirty) {
      clearUnsavedSnapshot(previousDirtyId, storage);
    }
    previousDirtyId = dirty ? currentId : null;
  };

  const unsubscribe = store.subscribe(sync);
  sync();

  return {
    dispose() {
      if (disposed) return;
      disposed = true;
      unsubscribe();
      setListening(false);
    },
  };
}
