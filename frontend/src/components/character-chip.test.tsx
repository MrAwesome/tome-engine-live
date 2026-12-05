import "fake-indexeddb/auto";

import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { useBuilderState } from "../app/builder-state";
import { listCharacters, loadCharacter } from "../db";
import type { CharacterDoc, PresetId } from "../lib/types";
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
const loadCharacterMock = vi.mocked(loadCharacter);

const VAULT_URL = "https://te4.org/characters/369201/tome/example";
const INVALID_VAULT_URL = "https://example.com/characters/369201/tome/example";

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

function builderState(
  doc: CharacterDoc | null,
  preset: PresetId = "early",
): ReturnType<typeof useBuilderState> {
  return {
    character: { doc, docHash: doc ? "hash" : null },
    characterStore: { load: vi.fn() },
    preset,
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
    expect(
      screen.getByRole("button", {
        name: "Character: Test Character · level 12",
      }),
    ).toBeInTheDocument();
  });

  it("renders no avatar and labels the trigger with the active preset", async () => {
    useBuilderStateMock.mockReturnValue(builderState(null, "late"));

    const { container } = render(<CharacterChip />);

    await waitFor(() => {
      expect(screen.queryByRole("img")).not.toBeInTheDocument();
    });
    const trigger = screen.getByRole("button", {
      name: "Preset: Late Game",
    });
    expect(trigger).toHaveTextContent("Preset:");
    expect(trigger).toHaveTextContent("Late Game");
    expect(container.textContent).not.toContain("No character");
  });

  it.each([
    ["early", "Early Game"],
    ["mid", "Mid Game"],
    ["late", "Late Game"],
  ] as const)("shows the %s preset in the trigger", (preset, label) => {
    useBuilderStateMock.mockReturnValue(builderState(null, preset));

    render(<CharacterChip />);

    expect(
      screen.getByRole("button", { name: `Preset: ${label}` }),
    ).toBeInTheDocument();
  });

  it("lists preset rows by tier label under the Presets group", async () => {
    const state = builderState(null);
    useBuilderStateMock.mockReturnValue(state);

    render(<CharacterChip />);

    fireEvent.click(
      screen.getByRole("button", { name: "Preset: Early Game" }),
    );

    const presets = await screen.findByRole("group", { name: "Presets" });
    expect(within(presets).getByRole("button", { name: "Early Game" })).toBeInTheDocument();
    expect(within(presets).getByRole("button", { name: "Mid Game" })).toBeInTheDocument();
    expect(within(presets).getByRole("button", { name: "Late Game" })).toBeInTheDocument();
    expect(within(presets).queryByRole("button", { name: / preset$/ })).not.toBeInTheDocument();

    fireEvent.click(within(presets).getByRole("button", { name: "Mid Game" }));
    expect(state.setPreset).toHaveBeenCalledWith("mid");
    expect(
      screen.queryByRole("group", { name: "Presets" }),
    ).not.toBeInTheDocument();
  });
});

describe("CharacterChip vault links", () => {
  beforeEach(() => {
    listCharactersMock.mockResolvedValue([]);
    loadCharacterMock.mockReset();
  });

  it("shows a real vault link for a saved imported row", async () => {
    listCharactersMock.mockResolvedValue([
      {
        id: "saved-vault",
        name: "Vault Hero",
        origin: "vault",
        level: 30,
        schema: 1,
        createdAt: "2026-01-01T00:00:00.000Z",
        updatedAt: "2026-01-02T00:00:00.000Z",
        vaultUrl: VAULT_URL,
      },
    ]);
    useBuilderStateMock.mockReturnValue(builderState(null));

    render(<CharacterChip />);

    fireEvent.click(
      screen.getByRole("button", { name: "Preset: Early Game" }),
    );
    fireEvent.click(
      await screen.findByRole("button", {
        name: "Actions for Vault Hero · level 30",
      }),
    );

    const actions = screen.getByRole("group", {
      name: "Actions for Vault Hero · level 30",
    });
    const link = within(actions).getByRole("link", {
      name: "Go to vault for Vault Hero · level 30",
    });
    expect(link).toHaveAttribute("href", VAULT_URL);
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
    expect(actions.firstElementChild).toBe(link);
    expect(
      within(actions).getByRole("button", { name: "Reset to vault" }),
    ).toBeInTheDocument();
    link.addEventListener("click", (event) => event.preventDefault(), {
      once: true,
    });
    fireEvent.click(link);
    expect(loadCharacterMock).not.toHaveBeenCalled();
  });

  it("shows a vault link for the current unsaved imported document", async () => {
    useBuilderStateMock.mockReturnValue(
      builderState({
        ...DOC,
        id: "current-vault",
        name: "Unsaved Import",
        origin: "vault",
        vault: {
          url: VAULT_URL,
          raw_label: "Unsaved Import",
          game_version: "1.7.6",
          addons: [],
          imported_at: "2026-01-01T00:00:00.000Z",
        },
      }),
    );

    render(<CharacterChip />);

    fireEvent.click(
      screen.getByRole("button", {
        name: "Character: Unsaved Import · level 12",
      }),
    );
    fireEvent.click(
      screen.getByRole("button", {
        name: "Actions for Unsaved Import · level 12",
      }),
    );

    expect(
      screen.getByRole("link", {
        name: "Go to vault for Unsaved Import · level 12",
      }),
    ).toHaveAttribute("href", VAULT_URL);
    expect(loadCharacterMock).not.toHaveBeenCalled();
  });

  it("omits the vault link when the URL is not a canonical vault URL", async () => {
    listCharactersMock.mockResolvedValue([
      {
        id: "invalid-vault",
        name: "Untrusted Vault",
        origin: "vault",
        level: 5,
        schema: 1,
        createdAt: "2026-01-01T00:00:00.000Z",
        updatedAt: "2026-01-02T00:00:00.000Z",
        vaultUrl: INVALID_VAULT_URL,
      },
    ]);
    useBuilderStateMock.mockReturnValue(builderState(null));

    render(<CharacterChip />);

    fireEvent.click(
      screen.getByRole("button", { name: "Preset: Early Game" }),
    );
    fireEvent.click(
      await screen.findByRole("button", {
        name: "Actions for Untrusted Vault · level 5",
      }),
    );

    const actions = screen.getByRole("group", {
      name: "Actions for Untrusted Vault · level 5",
    });
    expect(within(actions).queryByRole("link")).not.toBeInTheDocument();
    expect(
      within(actions).getByRole("button", { name: "Reset to vault" }),
    ).toBeInTheDocument();
  });
});
