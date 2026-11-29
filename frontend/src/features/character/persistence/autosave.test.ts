import "fake-indexeddb/auto";

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  CharacterDatabase,
  loadDraft,
} from "../../../db/index";
import {
  DEFAULT_CAMPAIGN,
  DEFAULT_IDENTITY,
  createCharacterStore,
  type CharacterStore,
} from "../state";
import {
  startAutosave,
  type AutosaveCancelScheduled,
  type AutosaveScheduler,
} from "./autosave";
import { recoverDraft } from "./draft";

const FIXED_NOW = "2026-11-29T12:00:00.000Z";
const RELOAD_NOW = "2026-11-29T12:20:00.000Z";

interface TestScheduler {
  schedule: AutosaveScheduler;
  cancelScheduled: AutosaveCancelScheduled;
  delays: number[];
  pendingCount(): number;
  runAll(): void;
}

function makeScheduler(): TestScheduler {
  let nextId = 1;
  const pending = new Map<number, () => void>();
  const delays: number[] = [];
  return {
    delays,
    schedule(callback, delay) {
      const id = nextId++;
      pending.set(id, callback);
      delays.push(delay);
      return id;
    },
    cancelScheduled(handle) {
      pending.delete(handle as number);
    },
    pendingCount() {
      return pending.size;
    },
    runAll() {
      const callbacks = [...pending.values()];
      pending.clear();
      for (const callback of callbacks) callback();
    },
  };
}

function makeStore(now = FIXED_NOW): CharacterStore {
  return createCharacterStore({
    now: () => now,
    idFactory: () => "autosave-character",
  });
}

function createDraftCharacter(store: CharacterStore) {
  return store.create({
    name: "Draft Hero",
    identity: { ...DEFAULT_IDENTITY },
    campaign: { ...DEFAULT_CAMPAIGN },
    level: 1,
  });
}

let sequence = 0;
let db: CharacterDatabase;

beforeEach(() => {
  db = new CharacterDatabase(`tome-builder-test-autosave-${sequence++}`);
});

afterEach(async () => {
  db.close();
  await db.delete();
});

describe("startAutosave", () => {
  it("debounces rapid store edits into one draft write", async () => {
    const store = makeStore();
    createDraftCharacter(store);
    const scheduler = makeScheduler();
    const onSave = vi.fn();
    const autosave = startAutosave(store, {
      database: db,
      delayMs: 400,
      schedule: scheduler.schedule,
      cancelScheduled: scheduler.cancelScheduled,
      onSave,
    });

    expect(scheduler.delays).toEqual([400]);

    store.append({ op: "set_level", level: 4 });
    store.append({ op: "set_level", level: 5 });

    expect(scheduler.delays).toEqual([400, 400, 400]);
    expect(scheduler.pendingCount()).toBe(1);
    expect(await loadDraft(undefined, { database: db })).toBeNull();

    scheduler.runAll();
    expect(scheduler.pendingCount()).toBe(0);
    await autosave.whenIdle();

    const draft = await loadDraft(undefined, { database: db });
    expect(draft?.doc.ops).toEqual([
      { op: "set_level", level: 4 },
      { op: "set_level", level: 5 },
    ]);
    expect(onSave).toHaveBeenCalledTimes(1);
    expect(store.getState().dirty).toBe(true);

    autosave.dispose();
  });

  it("flushes the current snapshot without marking the store clean", async () => {
    const store = makeStore();
    createDraftCharacter(store);
    const scheduler = makeScheduler();
    const onSave = vi.fn();
    const autosave = startAutosave(store, {
      database: db,
      schedule: scheduler.schedule,
      cancelScheduled: scheduler.cancelScheduled,
      onSave,
    });

    store.append({ op: "set_level", level: 9 });
    expect(autosave.pending()).toBe(true);

    await autosave.flush();

    expect(autosave.pending()).toBe(false);
    expect((await loadDraft(undefined, { database: db }))?.doc.ops).toEqual([
      { op: "set_level", level: 9 },
    ]);
    expect(onSave).toHaveBeenCalledTimes(1);
    expect(store.getState().dirty).toBe(true);

    // A second flush sees the same dirty document and hash, so it is a no-op.
    await autosave.flush();
    expect(onSave).toHaveBeenCalledTimes(1);

    autosave.dispose();
  });

  it("dispose cancels pending writes without persisting", async () => {
    const store = makeStore();
    createDraftCharacter(store);
    const scheduler = makeScheduler();
    const autosave = startAutosave(store, {
      database: db,
      schedule: scheduler.schedule,
      cancelScheduled: scheduler.cancelScheduled,
    });

    expect(autosave.pending()).toBe(true);
    autosave.dispose();

    expect(autosave.pending()).toBe(false);
    expect(scheduler.pendingCount()).toBe(0);
    expect(await loadDraft(undefined, { database: db })).toBeNull();
  });

  it("recovers an autosaved draft after a reload", async () => {
    const original = makeStore(FIXED_NOW);
    createDraftCharacter(original);
    const scheduler = makeScheduler();
    const autosave = startAutosave(original, {
      database: db,
      schedule: scheduler.schedule,
      cancelScheduled: scheduler.cancelScheduled,
    });

    original.append({ op: "set_level", level: 12 });
    scheduler.runAll();
    await autosave.whenIdle();
    autosave.dispose();

    const reloaded = makeStore(RELOAD_NOW);
    expect(reloaded.getState().doc).toBeNull();

    const recovered = await recoverDraft(reloaded, { database: db });

    expect(recovered?.record.schema).toBe(1);
    expect(recovered?.doc.id).toBe("autosave-character");
    expect(recovered?.doc.ops).toEqual([{ op: "set_level", level: 12 }]);
    expect(reloaded.getState().doc).toEqual(recovered?.doc);
    expect(reloaded.getState().dirty).toBe(true);
    expect(reloaded.getState().mode).toBe("character");
  });

  it("returns null when there is no draft to recover", async () => {
    const store = makeStore();
    expect(await recoverDraft(store, { database: db })).toBeNull();
    expect(store.getState().doc).toBeNull();
  });
});
