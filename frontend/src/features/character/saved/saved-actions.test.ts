import "fake-indexeddb/auto";

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import vaultJson from "../../../../fixtures/vault-example.json";
import type { VaultResponse } from "../../../lib/api";

const apiMocks = vi.hoisted(() => ({ getVault: vi.fn() }));

vi.mock("../../../lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../../../lib/api")>();
  return { ...actual, getVault: apiMocks.getVault };
});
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
  reloadCurrentFromVault,
  reloadSavedFromVault,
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
  it("includes all twelve elixirs exactly once and keeps existing actions", () => {
    const elixirs = ENDGAME_ACTIONS.filter((action) =>
      action.startsWith("elixir_"),
    );
    expect(elixirs).toEqual([
      "elixir_focus",
      "elixir_foundations",
      "elixir_brawn",
      "elixir_stoneskin",
      "elixir_fox",
      "elixir_avoidance",
      "elixir_precision",
      "elixir_mysticism",
      "elixir_savior",
      "elixir_mastery",
      "elixir_explosive_force",
      "elixir_serendipity",
    ]);
    expect(new Set(elixirs).size).toBe(12);
    expect(ENDGAME_ACTIONS).toEqual([
      "corrupt_heart",
      "corrupted_heart",
      "wyrm_bile",
      ...elixirs,
      "antimagic",
      "antimagic_adept",
      "orb_undeath",
      "orb_dragon",
      "orb_elements",
      "orb_destruction",
    ]);
  });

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
    apiMocks.getVault.mockReset();
  });

  afterEach(async () => {
    db.close();
    await db.delete();
  });

  function savedVaultDoc(): CharacterDoc {
    return {
      ...baseDoc(),
      origin: "vault",
      level: 30,
      ops: [{ op: "set_level", level: 30 }],
      overrides: {
        derived: { spellpower: 10 },
        effective_levels: { T_FIRE_BREATH: 5 },
        mastery: { "spell/fire": 1.4 },
      },
      pools: {
        mode: "manual",
        manual: { stats: 3, class: 2, generic: 1, category: 4 },
      },
      vault: {
        url: vault.url,
        raw_label: "Debuffy the level 13 Doomelf Wyrmic",
        game_version: "1.7.6",
        addons: ["Test Addon 1.2.3"],
        imported_at: CREATED_AT,
      },
    };
  }

  it("resets a saved vault import locally without contacting the vault", async () => {
    const saved = savedVaultDoc();
    await saveCharacter(saved, { database: db });

    const store = createCharacterStore({ now: () => RESET_AT });
    const result = await resetSavedToVault(store, saved.id, {
      database: db,
      now: () => RESET_AT,
    });

    expect(apiMocks.getVault).not.toHaveBeenCalled();
    expect(result.doc.id).toBe(saved.id);
    expect(result.doc.origin).toBe("vault");
    expect(result.doc.level).toBe(30);
    expect(result.doc.ops).toEqual([]);
    expect(result.doc.overrides).toEqual({
      derived: {},
      effective_levels: {},
      mastery: {},
      player: {},
    });
    expect(result.doc.pools).toEqual({ mode: "computed", manual: {} });
    expect(result.doc.meta.updatedAt).toBe(RESET_AT);
    expect(store.getState()).toMatchObject({ mode: "saved", dirty: false });

    const stored = await loadCharacter(saved.id, { database: db });
    expect(stored?.doc).toEqual(result.doc);
  });

  it("reloads a saved vault import over the network under the same UUID", async () => {
    const saved = savedVaultDoc();
    await saveCharacter(saved, { database: db });
    apiMocks.getVault.mockResolvedValue(vault);

    const store = createCharacterStore({ now: () => RESET_AT });
    const result = await reloadSavedFromVault(store, saved.id, {
      database: db,
      now: () => RESET_AT,
    });

    expect(apiMocks.getVault).toHaveBeenCalledWith(saved.vault?.url);
    expect(result.doc.id).toBe(saved.id);
    expect(result.doc.level).toBe(13);
    expect(result.doc.ops).toEqual([]);
    expect(result.doc.vault?.imported_at).toBe(RESET_AT);
    expect(store.getState()).toMatchObject({ mode: "saved", dirty: false });
    expect(store.getState().doc?.level).toBe(13);

    const stored = await loadCharacter(saved.id, { database: db });
    expect(stored?.doc).toEqual(result.doc);
  });

  it("rejects a saved reload without a valid te4.org vault URL", async () => {
    const saved = {
      ...savedVaultDoc(),
      vault: undefined,
    } as CharacterDoc;
    await saveCharacter(saved, { database: db });

    const store = createCharacterStore({ now: () => RESET_AT });
    await expect(
      reloadSavedFromVault(store, saved.id, { database: db }),
    ).rejects.toThrow("saved character has no original vault link");
    expect(apiMocks.getVault).not.toHaveBeenCalled();
  });

  it("reloads an unsaved current import without creating a saved record", async () => {
    const imported = {
      ...savedVaultDoc(),
      id: "current-import",
    };
    const store = createCharacterStore({ now: () => RESET_AT });
    store.importDoc(imported, { dirty: true });
    apiMocks.getVault.mockResolvedValue(vault);

    const result = await reloadCurrentFromVault(store, {
      database: db,
      now: () => RESET_AT,
    });

    expect(apiMocks.getVault).toHaveBeenCalledWith(imported.vault?.url);
    expect(result.saved).toBe(false);
    const state = store.getState();
    expect(state.doc?.id).toBe(imported.id);
    expect(state.doc?.level).toBe(13);
    expect(state.dirty).toBe(true);
    expect(await loadCharacter(imported.id, { database: db })).toBeNull();
  });

  it("overwrites an existing saved record when the current import reloads", async () => {
    const saved = savedVaultDoc();
    await saveCharacter(saved, { database: db });
    apiMocks.getVault.mockResolvedValue(vault);

    const store = createCharacterStore({ now: () => RESET_AT });
    store.load(saved);
    const result = await reloadCurrentFromVault(store, {
      database: db,
      saved: true,
      now: () => RESET_AT,
    });

    expect(result.saved).toBe(true);
    expect(store.getState()).toMatchObject({ mode: "saved", dirty: false });
    const stored = await loadCharacter(saved.id, { database: db });
    expect(stored?.doc).toEqual(result.doc);
    expect(stored?.level).toBe(13);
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
