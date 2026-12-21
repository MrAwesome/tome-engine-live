import { describe, expect, it, vi } from "vitest";

import type { CharacterDoc, Snapshot } from "../../../lib/types";
import {
  DEFAULT_CAMPAIGN,
  DEFAULT_IDENTITY,
  PRESET_TRANSITION_NOTICE,
  createCharacter,
  docHash,
} from "./doc";
import { createCharacterStore } from "./store";

const FIXED_NOW = "2026-11-29T12:00:00.000Z";
const LATER_NOW = "2026-11-29T12:05:00.000Z";

function makeStore() {
  return createCharacterStore({
    preset: "late",
    now: () => FIXED_NOW,
    idFactory: () => "generated-character",
  });
}

function makeDoc(): CharacterDoc {
  return createCharacter({
    id: "saved-character",
    name: "Saved Hero",
    identity: { ...DEFAULT_IDENTITY },
    campaign: { ...DEFAULT_CAMPAIGN },
    level: 10,
    now: LATER_NOW,
  });
}

describe("createCharacterStore", () => {
  it("starts in preset mode with no document and no dirty flag", () => {
    const store = makeStore();
    expect(store.getState()).toEqual({
      mode: "preset",
      preset: "late",
      presetAdept: false,
      doc: null,
      dirty: false,
      docHash: null,
      transitionNotice: null,
      lastOpIndex: null,
      seedOpCount: 0,
    });
  });

  it("creates a character and tracks dirty/hash until saved", () => {
    const store = makeStore();
    const doc = store.create({
      name: "New Hero",
      identity: { ...DEFAULT_IDENTITY },
      campaign: { ...DEFAULT_CAMPAIGN },
      level: 1,
    });

    const state = store.getState();
    expect(doc.id).toBe("generated-character");
    expect(state.mode).toBe("character");
    expect(state.doc).toBe(doc);
    expect(state.dirty).toBe(true);
    expect(state.docHash).toBe(docHash(doc));

    store.markSaved();
    expect(store.getState().dirty).toBe(false);
  });

  it("appends ops with indices, updates hash, and undoes the last op", () => {
    const store = makeStore();
    store.create({
      name: "New Hero",
      identity: { ...DEFAULT_IDENTITY },
      campaign: { ...DEFAULT_CAMPAIGN },
      level: 1,
    });
    store.markSaved();
    const initialHash = store.getState().docHash;

    expect(
      store.append({
        op: "set_override",
        target: "mastery",
        id: "spell/fire",
        value: 1.3,
      }),
    ).toBe(0);
    expect(store.getState().doc?.overrides.mastery["spell/fire"]).toBe(1.3);
    expect(store.getState().lastOpIndex).toBe(0);
    expect(store.getState().dirty).toBe(true);
    expect(store.getState().docHash).not.toBe(initialHash);

    const undone = store.undo();
    expect(undone).not.toBeNull();
    expect(store.getState().doc?.ops).toEqual([]);
    expect(store.getState().lastOpIndex).toBeNull();
    expect(store.getState().docHash).toBe(initialHash);
    expect(store.getState().dirty).toBe(true);
  });

  it("syncs toggles and Adept through ops and undo", () => {
    const store = makeStore();
    store.create({
      name: "Toggle Hero",
      identity: { ...DEFAULT_IDENTITY },
      campaign: { ...DEFAULT_CAMPAIGN },
      level: 1,
    });

    expect(store.setToggle("christmas", true)).toBe(0);
    expect(store.getState().doc?.toggles.christmas).toBe(true);
    expect(store.setToggle("christmas", true)).toBeNull();
    store.undo();
    expect(store.getState().doc?.toggles.christmas).toBe(false);

    expect(store.setAdept(true)).toBe(0);
    expect(store.getState().doc?.toggles.adept).toBe(true);
    expect(store.getState().doc?.ops[0]).toEqual({
      op: "learn_talent",
      id: "T_ADEPT",
      level: 1,
    });
    store.undo();
    expect(store.getState().doc?.toggles.adept).toBe(false);
  });

  it("resets a category and can undo it", () => {
    const store = makeStore();
    store.create({
      name: "Reset Hero",
      identity: { ...DEFAULT_IDENTITY },
      campaign: { ...DEFAULT_CAMPAIGN },
      level: 1,
    });

    expect(store.resetCategory("spell/fire")).toBe(0);
    expect(store.getState().doc?.ops).toEqual([
      { op: "reset_category", id: "spell/fire" },
    ]);
    store.undo();
    expect(store.getState().doc?.ops).toEqual([]);
  });

  it("materialises a preset with a notice and protects seed ops", () => {
    const store = makeStore();
    store.markSaved();

    const doc = store.materialisePreset({
      preset: "late",
      adept: true,
      name: "Adept Hero",
    });

    const state = store.getState();
    expect(doc.id).toBe("generated-character");
    expect(doc.origin).toBe("preset");
    expect(doc.toggles.adept).toBe(true);
    expect(state.mode).toBe("character");
    expect(state.preset).toBe("late");
    expect(state.presetAdept).toBe(true);
    expect(state.dirty).toBe(true);
    expect(state.seedOpCount).toBe(1);
    expect(state.transitionNotice).toBe(PRESET_TRANSITION_NOTICE);

    expect(store.undo()).toBeNull();
    expect(store.getState().doc?.ops).toHaveLength(1);

    expect(store.append({ op: "set_level", level: 42 })).toBe(1);
    expect(store.undo()).not.toBeNull();
    expect(store.getState().doc?.ops).toHaveLength(1);

    store.dismissTransitionNotice();
    expect(store.getState().transitionNotice).toBeNull();
  });

  it("loads a saved document cleanly and imports drafts as dirty", () => {
    const store = makeStore();
    const saved = makeDoc();

    store.load(saved);
    expect(store.getState().mode).toBe("saved");
    expect(store.getState().dirty).toBe(false);
    expect(store.getState().docHash).toBe(docHash(saved));

    store.importDoc(saved, { id: "imported-character", origin: "vault" });
    expect(store.getState().mode).toBe("character");
    expect(store.getState().dirty).toBe(true);
    expect(store.getState().doc?.id).toBe("imported-character");
    expect(store.getState().doc?.origin).toBe("vault");
  });

  it("captures a vault baseline and removes a vault-sourced field", async () => {
    const baseline = {
      context: { derived: { mindpower: 53 } },
    } as unknown as Snapshot;
    const store = createCharacterStore({
      now: () => FIXED_NOW,
      idFactory: () => "vault-character",
      snapshotLoader: async () => baseline,
    });
    const vaultDoc: CharacterDoc = {
      ...makeDoc(),
      origin: "vault",
      vaultDerived: { anchor: { mindpower: 86 }, baseline: null },
    };

    store.importDoc(vaultDoc);
    await Promise.resolve();
    await Promise.resolve();

    expect(store.getState().doc?.vaultDerived?.baseline).toEqual({
      mindpower: 53,
    });

    store.clearOverride("derived", "mindpower");
    expect(store.getState().doc?.vaultDerived).toBeUndefined();
  });

  it("captures a baseline when loading a legacy vault document", async () => {
    const baseline = {
      context: { derived: { mindpower: 53 } },
    } as unknown as Snapshot;
    const store = createCharacterStore({
      now: () => FIXED_NOW,
      snapshotLoader: async () => baseline,
    });
    const legacy: CharacterDoc = {
      ...makeDoc(),
      origin: "vault",
      vaultDerived: { anchor: { mindpower: 86 }, baseline: null },
    };

    store.load(legacy);
    await Promise.resolve();
    await Promise.resolve();

    expect(store.getState().doc?.vaultDerived?.baseline).toEqual({
      mindpower: 53,
    });
  });

  it("updates the preset context without discarding a character", () => {
    const store = makeStore();
    store.create({
      name: "Context Hero",
      identity: { ...DEFAULT_IDENTITY },
      campaign: { ...DEFAULT_CAMPAIGN },
      level: 1,
    });

    store.setPreset("early", true);
    expect(store.getState().preset).toBe("early");
    expect(store.getState().presetAdept).toBe(true);
    expect(store.getState().mode).toBe("character");
    expect(store.getState().doc).not.toBeNull();
  });

  it("notifies subscribers on every state change and stops after unsubscribe", () => {
    const store = makeStore();
    const listener = vi.fn();
    const unsubscribe = store.subscribe(listener);

    store.setPreset("mid");
    expect(listener).toHaveBeenCalledTimes(1);

    unsubscribe();
    store.setPreset("late");
    expect(listener).toHaveBeenCalledTimes(1);
  });
});
