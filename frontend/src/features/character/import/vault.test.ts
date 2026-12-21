import { describe, expect, it } from "vitest";

import vaultJson from "../../../../fixtures/vault-example.json";
import type { VaultResponse } from "../../../lib/api";
import { createCharacterStore } from "../state/store";
import {
  importVaultIntoStore,
  isVaultUrl,
  vaultToCharacterDoc,
} from "./vault";

const vault = vaultJson as unknown as VaultResponse;
const NOW = "2026-11-29T12:00:00.000Z";

describe("vaultToCharacterDoc", () => {
  it("maps identity, campaign, base talents, and vault metadata", () => {
    const doc = vaultToCharacterDoc(vault, { id: "vault-doc", now: NOW });

    expect(doc.id).toBe("vault-doc");
    expect(doc.origin).toBe("vault");
    expect(doc.name).toBe("Debuffy");
    expect(doc.identity).toEqual({
      race: "Doomelf",
      subrace: "Doomelf",
      class: "Wyrmic",
      subclass: "Wyrmic",
      sex: "Female",
    });
    expect(doc.campaign).toEqual({
      world: "Maj'Eyal",
      difficulty: "Insane",
      permadeath: "Roguelike",
    });
    expect(doc.level).toBe(13);
    expect(doc.base.stats).toEqual(vault.player.stats);
    expect(doc.base.base_stats).toEqual({
      str: 19,
      dex: 10,
      con: 11,
      mag: 14,
      wil: 34,
      cun: 20,
    });
    expect(doc.base.healing_factor).toBeCloseTo(1.0191526171258);
    expect(doc.base.talents).toMatchObject({
      T_FIRE_BREATH: 2,
      T_THICK_SKIN: 3,
    });
    expect(doc.base.talents_types).toMatchObject({
      "Technique / Combat training": { known: true, mastery: 1.1 },
      "Wild-gift / Fire drake aspect": { known: true, mastery: 1.3 },
    });
    expect(doc.vault).toEqual({
      url: vault.url,
      raw_label: "Debuffy the level 13 Doomelf Wyrmic",
      game_version: "1.7.6",
      addons: ["Test Addon 1.2.3"],
      imported_at: NOW,
      icon_layers: vault.icon_layers,
    });
    expect(doc.ops).toEqual([]);
    expect(doc.vaultDerived?.anchor).toEqual(vault.derived);
    expect(doc.vaultDerived?.baseline).toBeNull();
  });

  it("leaves no anchor when the vault has no derived values", () => {
    const doc = vaultToCharacterDoc(
      { ...vault, derived: {} },
      { id: "vault-doc", now: NOW },
    );

    expect(doc.vaultDerived).toBeUndefined();
  });

  it("resolves display-name categories when the caller supplies a catalog map", () => {
    const doc = vaultToCharacterDoc(vault, {
      id: "vault-doc",
      now: NOW,
      categoryIdFor: (name) =>
        name === "Technique / Combat training"
          ? "technique/combat-training"
          : name,
    });

    expect(doc.base.talents_types).toMatchObject({
      "technique/combat-training": { known: true, mastery: 1.1 },
    });
  });

  it("projects the best-effort Antimagic Adept flag through a permanent op", () => {
    const antimagic: VaultResponse = {
      ...vault,
      character: { ...vault.character, antimagic_adept: true },
    };
    const doc = vaultToCharacterDoc(antimagic, { id: "vault-doc", now: NOW });

    expect(doc.ops).toEqual([
      { op: "permanent_action", action: "antimagic_adept" },
    ]);
    expect(doc.toggles.antimagic).toBe(true);
    expect(doc.toggles.antimagic_adept).toBe(true);
  });
});

describe("importVaultIntoStore", () => {
  it("applies the imported document as a dirty character", () => {
    const store = createCharacterStore({
      now: () => NOW,
      idFactory: () => "generated-id",
    });

    const { doc } = importVaultIntoStore(store, vault, { id: "generated-id" });

    expect(doc.id).toBe("generated-id");
    expect(store.getState()).toMatchObject({
      mode: "character",
      dirty: true,
    });
    expect(store.getState().doc?.origin).toBe("vault");
    expect(store.getState().doc?.vault?.url).toBe(vault.url);
  });
});

describe("isVaultUrl", () => {
  it("accepts canonical te4.org character URLs only", () => {
    expect(isVaultUrl(vault.url)).toBe(true);
    expect(
      isVaultUrl("https://te4.org/characters/369201/tome/example"),
    ).toBe(true);
    expect(isVaultUrl("http://te4.org/characters/1/tome/x")).toBe(false);
    expect(isVaultUrl("https://example.com/characters/1/tome/x")).toBe(false);
    expect(isVaultUrl("not a url")).toBe(false);
  });
});
