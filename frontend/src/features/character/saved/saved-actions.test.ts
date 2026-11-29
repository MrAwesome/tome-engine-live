import "fake-indexeddb/auto";

import { afterEach, beforeEach, describe, expect, it } from "vitest";

import vaultJson from "../../../../fixtures/vault-example.json";
import type { VaultResponse } from "../../../lib/api";
import {
  CharacterDatabase,
  loadCharacter,
  saveCharacter,
} from "../../../db/index";
import type { CharacterDoc } from "../../../lib/types";
import { createCharacter } from "../state/doc";
import { createCharacterStore } from "../state/store";
import {
  ENDGAME_ACTIONS,
  ENDGAME_LEVEL,
  ENDGAME_STATS,
  ENDGAME_STAT_VALUE,
  endgamifyCharacter,
  endgamifySaved,
  resetSavedToVault,
} from "./saved-actions";

const vault = vaultJson as unknown as VaultResponse;
const CREATED_AT = "2026-11-29T12:00:00.000Z";
const RESET_AT = "2026-11-29T13:00:00.000Z";

function baseDoc(): CharacterDoc {
  return createCharacter({
    id: "hero",
    name: "Hero",
    identity: {
      race: "Cornac",
      subrace: "Cornac",
      class: "Adventurer",
      subclass: "Adventurer",
      sex: "Female",
    },
    campaign: {
      world: "Maj'Eyal",
      difficulty: "Insane",
      permadeath: "Roguelike",
    },
    level: 30,
    now: CREATED_AT,
  });
}

describe("endgamifyCharacter", () => {
  it("sets level 50, stats 100, permanent actions, and computed pools", () => {
    const doc = baseDoc();
    const next = endgamifyCharacter(doc, RESET_AT);

    expect(next.level).toBe(ENDGAME_LEVEL);
    expect(next.meta.updatedAt).toBe(RESET_AT);
    expect(next.ops[0]).toEqual({ op: "set_level", level: ENDGAME_LEVEL });

    const statOps = next.ops.filter((op) => op.op === "set_stat");
    expect(statOps).toHaveLength(ENDGAME_STATS.length);
    expect(statOps).toEqual(
      ENDGAME_STATS.map((stat) => ({
        op: "set_stat",
        stat,
        value: ENDGAME_STAT_VALUE,
        field: "stats",
      })),
    );

    const actions: string[] = [];
    for (const op of next.ops) {
      if (op.op === "permanent_action") actions.push(op.action);
    }
    expect(actions).toEqual([...ENDGAME_ACTIONS]);
    expect(next.ops.some((op) => op.op === "learn_talent")).toBe(false);
    expect(next.pools.mode).toBe("computed");
  });
});

describe("saved-character store actions", () => {
  let sequence = 0;
  let db: CharacterDatabase;

  beforeEach(() => {
    db = new CharacterDatabase(`tome-builder-test-saved-${sequence++}`);
  });

  afterEach(async () => {
    db.close();
    await db.delete();
  });

  it("resets a saved vault import to a fresh sheet under the same UUID", async () => {
    const imported = baseDoc();
    const saved: CharacterDoc = {
      ...imported,
      origin: "vault",
      level: 30,
      ops: [{ op: "set_level", level: 30 }],
      vault: {
        url: vault.url,
        raw_label: "Debuffy the level 13 Doomelf Wyrmic",
        game_version: "1.7.6",
        addons: ["Test Addon 1.2.3"],
        imported_at: CREATED_AT,
      },
    };
    await saveCharacter(saved, { database: db });

    const store = createCharacterStore({ now: () => RESET_AT });
    const result = await resetSavedToVault(store, saved.id, {
      database: db,
      loadVault: async () => vault,
      now: () => RESET_AT,
    });

    expect(result.doc.id).toBe(saved.id);
    expect(result.doc.level).toBe(13);
    expect(result.doc.ops).toEqual([]);
    expect(result.doc.vault?.imported_at).toBe(RESET_AT);
    expect(store.getState()).toMatchObject({ mode: "saved", dirty: false });
    expect(store.getState().doc?.level).toBe(13);

    const stored = await loadCharacter(saved.id, { database: db });
    expect(stored?.doc).toEqual(result.doc);
  });

  it("endgamifies a saved character and writes it back", async () => {
    const saved = baseDoc();
    await saveCharacter(saved, { database: db });

    const store = createCharacterStore({ now: () => RESET_AT });
    const next = await endgamifySaved(store, saved.id, {
      database: db,
      now: () => RESET_AT,
    });

    expect(next.level).toBe(ENDGAME_LEVEL);
    expect(store.getState().doc?.level).toBe(ENDGAME_LEVEL);
    const stored = await loadCharacter(saved.id, { database: db });
    expect(stored?.level).toBe(ENDGAME_LEVEL);
    expect(stored?.doc.ops.some((op) => op.op === "permanent_action")).toBe(
      true,
    );
  });
});
