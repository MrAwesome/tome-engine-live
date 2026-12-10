import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import type { CharacterDoc } from "../../../lib/types";
import {
  CharacterIdentity,
  formatIdentityLine,
  identityForDocument,
  identityForPreset,
  identityForSavedSummary,
} from "./identity";

function character(overrides: Partial<CharacterDoc> = {}): CharacterDoc {
  return {
    schema: 1,
    id: "doc-1",
    name: "Hero",
    origin: "new",
    identity: {
      race: "Human",
      subrace: "Cornac",
      class: "Warrior",
      subclass: "Bulwark",
      sex: "Male",
    },
    campaign: {
      world: "Maj'Eyal",
      difficulty: "Normal",
      permadeath: "Adventure",
    },
    level: 13,
    base: {
      stats: {},
      inc_stats: {},
      talents: {},
      talents_types: {},
      permanent_items: [],
    },
    ops: [],
    overrides: { derived: {}, effective_levels: {}, mastery: {} },
    pools: { mode: "computed", manual: {} },
    toggles: {
      adept: false,
      adept_passive_fix: true,
      antimagic: false,
      antimagic_adept: false,
      christmas: false,
      writhing_ring: false,
      heart: "none",
      elixir_focus: false,
      elixir_foundations: false,
      elixir_brawn: false,
      elixir_stoneskin: false,
      elixir_fox: false,
      elixir_avoidance: false,
      elixir_precision: false,
      elixir_mysticism: false,
      elixir_savior: false,
      elixir_mastery: false,
      elixir_explosive_force: false,
      elixir_serendipity: false,
    },
    meta: {
      createdAt: "2026-12-03T00:00:00.000Z",
      updatedAt: "2026-12-03T00:00:00.000Z",
      engineVersion: "1.7.6",
      dlcs: [],
    },
    ...overrides,
  };
}

describe("character identity", () => {
  it("shows a preset label, tier level line, and preset icon with no document", () => {
    const view = identityForPreset("late");

    expect(view).toMatchObject({
      source: "preset",
      id: null,
      name: "Late preset",
      level: 50,
      identityLine: "Level 50 · Cornac Adventurer",
      icon: { src: "", alt: "Late preset" },
    });

    render(<CharacterIdentity view={view} heading="h2" headingId="current-title" />);

    expect(
      screen.getByRole("heading", { name: "Late preset", level: 2 }),
    ).toBeInTheDocument();
    expect(screen.getByText("Level 50 · Cornac Adventurer")).toBeInTheDocument();
    const monogram = screen.getByRole("img", { name: "Late preset" });
    expect(monogram.tagName).toBe("SPAN");
    expect(monogram).toHaveTextContent("L");
    expect(monogram).toHaveClass("character-identity__icon--monogram");
    expect(screen.queryByRole("img", { name: "Adventurer" })).not.toBeInTheDocument();
  });

  it("treats a started preset as a character document with its class icon", () => {
    const view = identityForDocument(
      character({
        origin: "preset",
        name: "Started Hero",
        identity: {
          race: "Human",
          subrace: "Cornac",
          class: "Rogue",
          subclass: "",
          sex: "Female",
        },
      }),
    );

    expect(view.source).toBe("created");
    expect(view.id).toBe("doc-1");
    expect(view.name).toBe("Started Hero");
    expect(view.identityLine).toBe("Level 13 · Human Cornac Rogue");
    expect(view.icon.alt).toBe("Rogue");
    expect(view.icon.src).toMatch(/\/images\/class-icons\/rogue_128_bg\.png$/);
    expect(view.avatar).toMatchObject({
      race: "Human",
      subrace: "Cornac",
      characterClass: "Rogue",
      sex: "Female",
    });
  });

  it("renders the generated doll in the identity icon slot", () => {
    const view = identityForDocument(
      character({
        identity: {
          race: "Human",
          subrace: "Cornac",
          class: "Warrior",
          subclass: "Bulwark",
          sex: "Male",
        },
      }),
    );

    const { container } = render(<CharacterIdentity view={view} />);

    const icon = screen.getByRole("img", { name: "Bulwark" });
    expect(icon).toHaveClass("character-avatar");
    expect(container.querySelector(".character-identity__icon--avatar")).not.toBeNull();
    expect(
      icon.querySelector(".character-avatar__layer")?.getAttribute("src"),
    ).toMatch(/\/player\/human_male\/base_shadow_01\.png$/);
  });

  it("falls back to the vault label and then to Unnamed character", () => {
    const imported = identityForDocument(
      character({
        name: "   ",
        origin: "vault",
        vault: {
          url: "https://te4.org/characters/1/tome/example",
          raw_label: "  Bluff the level 38 Cornac Rogue  ",
          game_version: "1.7.6",
          addons: [],
          imported_at: "2026-12-03T00:00:00.000Z",
        },
      }),
    );
    expect(imported.source).toBe("imported");
    expect(imported.name).toBe("Bluff the level 38 Cornac Rogue");

    const unnamed = identityForDocument(character({ name: "  " }));
    expect(unnamed.name).toBe("Unnamed character");
  });

  it("formats the identity line and omits empty or None words", () => {
    expect(
      formatIdentityLine(50, "Human", "Cornac", "Warrior", "Bulwark"),
    ).toBe("Level 50 · Human Cornac Warrior Bulwark");
    expect(formatIdentityLine(10, "Human", "None", "", "Adventurer")).toBe(
      "Level 10 · Human Adventurer",
    );
    expect(formatIdentityLine(7, "", "None", "None", "")).toBe("Level 7");
    expect(formatIdentityLine(7, null, undefined, "None", "")).toBe("Level 7");
    expect(formatIdentityLine(7, "", "  ", "None", null)).toBe("Level 7");
  });

  it("collapses adjacent duplicate words case-insensitively", () => {
    expect(
      formatIdentityLine(13, "Halfling", "Halfling", "Brawler", "Brawler"),
    ).toBe("Level 13 · Halfling Brawler");
    expect(
      formatIdentityLine(13, "Doomelf", "Doomelf", "Wyrmic", "Wyrmic"),
    ).toBe("Level 13 · Doomelf Wyrmic");
    expect(
      formatIdentityLine(13, "Human", "Cornac", "Warrior", "Bulwark"),
    ).toBe("Level 13 · Human Cornac Warrior Bulwark");
    expect(
      formatIdentityLine(13, "halfling", "Halfling", "brawler", "Brawler"),
    ).toBe("Level 13 · halfling brawler");
  });

  it("keeps saved-list identity honest when race and class are unavailable", () => {
    const view = identityForSavedSummary({
      id: "saved-1",
      name: "Vault Hero",
      origin: "vault",
      level: 13,
      schema: 1,
      createdAt: "2026-12-03T00:00:00.000Z",
      updatedAt: "2026-12-03T00:00:00.000Z",
    });

    expect(view.source).toBe("imported");
    expect(view.name).toBe("Vault Hero");
    expect(view.identityLine).toBe("Level 13");
    expect(view.icon.alt).toBe("Unknown class");
  });

  it("uses the saved summary identity for the doll avatar", () => {
    const view = identityForSavedSummary({
      id: "saved-2",
      name: "Doll Hero",
      origin: "saved",
      level: 13,
      schema: 1,
      createdAt: "2026-12-03T00:00:00.000Z",
      updatedAt: "2026-12-03T00:00:00.000Z",
      identity: {
        race: "Human",
        subrace: "Cornac",
        class: "Warrior",
        subclass: "Bulwark",
        sex: "Male",
      },
    });

    expect(view.identityLine).toBe(
      "Level 13 · Human Cornac Warrior Bulwark",
    );
    expect(view.icon.alt).toBe("Bulwark");
    expect(view.avatar?.characterClass).toBe("Bulwark");

    render(<CharacterIdentity view={view} />);
    expect(screen.getByRole("img", { name: "Bulwark" })).toHaveClass(
      "character-avatar",
    );
  });
});
