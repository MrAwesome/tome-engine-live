import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { useBuilderState } from "../app/builder-state";
import { listCharacters } from "../db";
import type { CharacterDoc } from "../lib/types";
import { CharacterChip } from "./character-chip";

vi.mock("../app/builder-state", () => ({
  useBuilderState: vi.fn(),
}));

vi.mock("../db", () => ({
  listCharacters: vi.fn(),
  loadCharacter: vi.fn(),
}));

const useBuilderStateMock = vi.mocked(useBuilderState);
const listCharactersMock = vi.mocked(listCharacters);

const DOC: CharacterDoc = {
  schema: 1,
  id: "chip-test",
  name: "Test Character",
  origin: "new",
  identity: {
    race: "Human",
    subrace: "Cornac",
    class: "Warrior",
    subclass: "Berserker",
    sex: "Male",
  },
  campaign: {
    world: "Maj'Eyal",
    difficulty: "Normal",
    permadeath: "Adventure",
  },
  level: 12,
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
  },
  meta: {
    createdAt: "2026-01-01T00:00:00.000Z",
    updatedAt: "2026-01-01T00:00:00.000Z",
    engineVersion: "1.7.6",
    dlcs: [],
  },
};

function builderState(doc: CharacterDoc | null): ReturnType<typeof useBuilderState> {
  return {
    character: { doc, docHash: doc ? "hash" : null },
    characterStore: { load: vi.fn() },
    preset: "early",
    adept: false,
    setPreset: vi.fn(),
    setAdept: vi.fn(),
  } as unknown as ReturnType<typeof useBuilderState>;
}

describe("CharacterChip avatar", () => {
  beforeEach(() => {
    listCharactersMock.mockResolvedValue([]);
  });

  it("renders the created-character avatar for the current character", async () => {
    useBuilderStateMock.mockReturnValue(builderState(DOC));

    render(<CharacterChip />);

    const avatar = await screen.findByRole("img", {
      name: "Test Character · level 12",
    });
    expect(avatar).toBeInTheDocument();
    expect(avatar.querySelector("img")?.getAttribute("src")).toBe(
      "/images/gfx-tome/shockbolt/player/human_male/base_shadow_01.png",
    );
  });

  it("renders no avatar without a current character", async () => {
    useBuilderStateMock.mockReturnValue(builderState(null));

    render(<CharacterChip />);

    await waitFor(() => {
      expect(screen.queryByRole("img")).not.toBeInTheDocument();
    });
    expect(screen.getByRole("button", { name: "Character: No character" })).toBeInTheDocument();
  });

  it("lists preset rows by tier label under the Presets group", async () => {
    useBuilderStateMock.mockReturnValue(builderState(null));

    render(<CharacterChip />);

    fireEvent.click(screen.getByRole("button", { name: "Character: No character" }));

    const presets = await screen.findByRole("group", { name: "Presets" });
    expect(within(presets).getByRole("button", { name: "Early Game" })).toBeInTheDocument();
    expect(within(presets).getByRole("button", { name: "Mid Game" })).toBeInTheDocument();
    expect(within(presets).getByRole("button", { name: "Late Game" })).toBeInTheDocument();
    expect(within(presets).queryByRole("button", { name: / preset$/ })).not.toBeInTheDocument();
  });
});
