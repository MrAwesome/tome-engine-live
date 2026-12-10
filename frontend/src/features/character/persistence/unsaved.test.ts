import { beforeEach, describe, expect, it, vi } from "vitest";

import {
  DEFAULT_CAMPAIGN,
  DEFAULT_IDENTITY,
  createCharacterStore,
  docHash,
  type CharacterStore,
} from "../state";
import {
  clearUnsavedSnapshot,
  installUnsavedGuard,
  readLatestUnsavedSnapshot,
  readUnsavedSnapshot,
  recoverUnsavedSnapshot,
  unsavedSnapshotKey,
  writeUnsavedSnapshot,
  type UnsavedEventTarget,
  type UnsavedStorage,
} from "./unsaved";

const FIXED_NOW = "2026-12-01T12:00:00.000Z";

function makeStore(now = FIXED_NOW): CharacterStore {
  return createCharacterStore({
    now: () => now,
    idFactory: () => "unsaved-character",
  });
}

function createCharacter(store: CharacterStore) {
  return store.create({
    name: "Unsaved Hero",
    identity: { ...DEFAULT_IDENTITY },
    campaign: { ...DEFAULT_CAMPAIGN },
    level: 1,
  });
}

interface FakeTarget extends UnsavedEventTarget {
  dispatch(type: string, event: Event): void;
  count(type: string): number;
}

function makeTarget(): FakeTarget {
  const listeners = new Map<string, Set<EventListener>>();
  return {
    addEventListener(type, listener) {
      const set = listeners.get(type) ?? new Set<EventListener>();
      set.add(listener);
      listeners.set(type, set);
    },
    removeEventListener(type, listener) {
      listeners.get(type)?.delete(listener);
    },
    dispatch(type, event) {
      for (const listener of [...(listeners.get(type) ?? [])]) listener(event);
    },
    count(type) {
      return listeners.get(type)?.size ?? 0;
    },
  };
}

beforeEach(() => {
  window.localStorage.clear();
});

describe("unsaved snapshot helpers", () => {
  it("round-trips a document snapshot keyed by document id", () => {
    const store = makeStore();
    const doc = createCharacter(store);
    store.append({ op: "set_level", level: 4 });

    const written = writeUnsavedSnapshot(store.getState().doc!, {
      now: () => FIXED_NOW,
    });

    expect(written).not.toBeNull();
    expect(written?.schema).toBe(1);
    expect(written?.doc.id).toBe(doc.id);
    expect(written?.hash).toBe(docHash(store.getState().doc!));
    expect(written?.timestamp).toBe(FIXED_NOW);
    expect(window.localStorage.getItem(unsavedSnapshotKey(doc.id))).not.toBeNull();

    expect(readUnsavedSnapshot(doc.id)).toEqual(written);
    expect(readLatestUnsavedSnapshot()).toEqual(written);
  });

  it("ignores corrupt or mismatched snapshots", () => {
    window.localStorage.setItem(unsavedSnapshotKey("broken"), "{not json");
    expect(readUnsavedSnapshot("broken")).toBeNull();

    const store = makeStore();
    const doc = createCharacter(store);
    const written = writeUnsavedSnapshot(doc, { now: () => FIXED_NOW })!;
    window.localStorage.setItem(
      unsavedSnapshotKey(doc.id),
      JSON.stringify({ ...written, hash: "0".repeat(16) }),
    );

    expect(readUnsavedSnapshot(doc.id)).toBeNull();
    expect(readLatestUnsavedSnapshot()).toBeNull();
  });

  it("discard deletes the stored snapshot", () => {
    const store = makeStore();
    const doc = createCharacter(store);
    writeUnsavedSnapshot(doc, { now: () => FIXED_NOW });

    clearUnsavedSnapshot(doc.id);

    expect(window.localStorage.getItem(unsavedSnapshotKey(doc.id))).toBeNull();
    expect(readUnsavedSnapshot(doc.id)).toBeNull();
  });

  it("does not throw when storage rejects writes", () => {
    const storage: UnsavedStorage = {
      length: 0,
      key: () => null,
      getItem: () => null,
      setItem: () => {
        throw new Error("quota exceeded");
      },
      removeItem: () => {
        throw new Error("security error");
      },
    };
    const store = makeStore();
    const doc = createCharacter(store);

    expect(writeUnsavedSnapshot(doc, { storage })).toBeNull();
  });
});

describe("installUnsavedGuard", () => {
  it("installs listeners only while the document is dirty", () => {
    const store = makeStore();
    createCharacter(store);
    const target = makeTarget();
    const guard = installUnsavedGuard(store, { target });

    expect(target.count("beforeunload")).toBe(1);
    expect(target.count("pagehide")).toBe(1);

    store.markSaved();
    expect(target.count("beforeunload")).toBe(0);
    expect(target.count("pagehide")).toBe(0);

    store.append({ op: "set_level", level: 2 });
    expect(target.count("beforeunload")).toBe(1);

    guard.dispose();
    expect(target.count("beforeunload")).toBe(0);
    expect(target.count("pagehide")).toBe(0);
  });

  it("writes a backup on beforeunload and pagehide", () => {
    const store = makeStore();
    const doc = createCharacter(store);
    store.append({ op: "set_level", level: 6 });
    const target = makeTarget();
    const guard = installUnsavedGuard(store, {
      target,
      now: () => FIXED_NOW,
    });

    const beforeUnload = {
      preventDefault: vi.fn(),
      returnValue: "unchanged",
    } as unknown as BeforeUnloadEvent;
    target.dispatch("beforeunload", beforeUnload as unknown as Event);

    expect(beforeUnload.preventDefault).toHaveBeenCalledTimes(1);
    expect(beforeUnload.returnValue).toBe("");
    expect(readUnsavedSnapshot(doc.id)?.timestamp).toBe(FIXED_NOW);
    expect(readUnsavedSnapshot(doc.id)?.doc.ops).toEqual([
      { op: "set_level", level: 6 },
    ]);

    clearUnsavedSnapshot(doc.id);
    target.dispatch("pagehide", new Event("pagehide"));
    expect(readUnsavedSnapshot(doc.id)).not.toBeNull();

    guard.dispose();
  });

  it("clears the backup after a successful save", () => {
    const store = makeStore();
    const doc = createCharacter(store);
    const target = makeTarget();
    const guard = installUnsavedGuard(store, { target });

    target.dispatch("pagehide", new Event("pagehide"));
    expect(readUnsavedSnapshot(doc.id)).not.toBeNull();

    store.markSaved();

    expect(readUnsavedSnapshot(doc.id)).toBeNull();
    expect(window.localStorage.getItem(unsavedSnapshotKey(doc.id))).toBeNull();

    guard.dispose();
  });
});

describe("recoverUnsavedSnapshot", () => {
  it("loads the snapshot as a dirty document", () => {
    const original = makeStore("2026-12-01T10:00:00.000Z");
    const doc = createCharacter(original);
    original.append({ op: "set_level", level: 11 });
    const snapshot = writeUnsavedSnapshot(original.getState().doc!, {
      now: () => FIXED_NOW,
    })!;

    const reloaded = makeStore("2026-12-01T13:00:00.000Z");
    const recovered = recoverUnsavedSnapshot(reloaded, snapshot);

    expect(recovered.id).toBe(doc.id);
    expect(recovered.ops).toEqual([{ op: "set_level", level: 11 }]);
    expect(reloaded.getState().doc).toEqual(recovered);
    expect(reloaded.getState().dirty).toBe(true);
    expect(reloaded.getState().mode).toBe("character");
    // Recovery is not a save or an explicit discard, so the backup remains.
    expect(readUnsavedSnapshot(doc.id)).not.toBeNull();
  });
});
