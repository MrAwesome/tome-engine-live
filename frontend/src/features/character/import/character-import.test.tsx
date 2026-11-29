import {
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import vaultJson from "../../../../fixtures/vault-example.json";
import type { VaultResponse } from "../../../lib/api";
import { CharacterImport } from "./character-import";
import type {
  ImportSource,
  PlayerCharacter,
  PlayerCharactersLoader,
  PlayerCharactersResponse,
  VaultLoader,
  VaultResponseWithLayers,
} from "./types";

const vault = vaultJson as unknown as VaultResponse;

const dollLayers = [
  "/images/gfx-tome/shockbolt/player/elf_female/base_shadow_01.png",
  "/images/gfx-tome/shockbolt/player/elf_female/cloak_behind_07.png",
  "/images/gfx-ashes/shockbolt/player/elf_female/demonic_01.png",
  "/images/gfx-tome/shockbolt/player/elf_female/head_03.png",
];

const vaultWithDoll: VaultResponseWithLayers = {
  ...vault,
  icon_layers: dollLayers,
};

function player(overrides: Partial<PlayerCharacter>): PlayerCharacter {
  return {
    character_name: "Example the level 1 Cornac Adventurer",
    game: "tome",
    last_updated: "1 hour ago",
    character_vault_link: "https://te4.org/characters/1/tome/example",
    is_dead: false,
    is_winner: false,
    ...overrides,
  };
}

const dead = player({
  character_name: "Debuffy the level 13 Doomelf Wyrmic",
  character_vault_link: "https://te4.org/characters/1/tome/dead",
  is_dead: true,
  level: 13,
  race: "Doomelf",
  class: "Wyrmic",
});
const winner = player({
  character_name: "Daella the level 50 Ogre Archmage",
  character_vault_link: "https://te4.org/characters/1/tome/winner",
  is_winner: true,
});
const third = player({
  character_name: "Third the level 7 Halfling Rogue",
  character_vault_link: "https://te4.org/characters/1/tome/third",
});

function page(characters: PlayerCharacter[]): PlayerCharactersResponse {
  return {
    username: "gleesus",
    user_id: "1",
    count: characters.length,
    characters,
  };
}

describe("CharacterImport vault URL", () => {
  it("uses one field, stacks doll layers, links the name, and imports the row", async () => {
    const loadVault = vi.fn<VaultLoader>().mockResolvedValue(vaultWithDoll);
    const onImport = vi.fn<
      (doc: unknown, source: ImportSource) => void
    >();

    render(
      <CharacterImport
        loadPlayerCharacters={vi.fn<PlayerCharactersLoader>()}
        loadVault={loadVault}
        onImport={onImport}
        now={() => "2026-11-29T12:00:00.000Z"}
        idFactory={() => "vault-import"}
      />,
    );

    expect(screen.getAllByRole("textbox")).toHaveLength(1);
    fireEvent.change(screen.getByLabelText("Vault URL or te4.org username"), {
      target: { value: vault.url },
    });
    fireEvent.click(screen.getByRole("button", { name: "Load character" }));

    const link = await screen.findByRole("link", { name: "Debuffy" });
    expect(link).toHaveAttribute("href", vault.url);
    expect(link).toHaveAttribute("target", "_blank");
    expect(loadVault).toHaveBeenCalledWith(vault.url);

    const row = link.closest("li");
    expect(row).not.toBeNull();
    const layers = row!.querySelectorAll(".character-import__doll img");
    expect(Array.from(layers).map((image) => image.getAttribute("src"))).toEqual(
      dollLayers,
    );

    fireEvent.click(
      within(row as HTMLElement).getByRole("button", {
        name: "Import Debuffy from the vault",
      }),
    );

    await waitFor(() => expect(onImport).toHaveBeenCalledTimes(1));
    expect(loadVault).toHaveBeenCalledTimes(1);
    expect(onImport.mock.calls[0][0]).toMatchObject({
      id: "vault-import",
      name: "Debuffy",
      origin: "vault",
      level: 13,
    });
    expect(onImport.mock.calls[0][1]).toEqual({
      kind: "vault",
      url: vault.url,
    });
  });

  it("rejects a non-vault URL before requesting the vault", async () => {
    const loadVault = vi.fn<VaultLoader>();

    render(
      <CharacterImport
        loadPlayerCharacters={vi.fn<PlayerCharactersLoader>()}
        loadVault={loadVault}
        onImport={vi.fn()}
      />,
    );

    const input = screen.getByLabelText("Vault URL or te4.org username");
    fireEvent.change(input, { target: { value: "http://example.com/nope" } });
    fireEvent.click(screen.getByRole("button", { name: "Load character" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "canonical vault URL",
    );
    expect(loadVault).not.toHaveBeenCalled();
  });
});

describe("CharacterImport username listing", () => {
  it("shows dead/winner rows, imports the whole row, and loads more", async () => {
    const loadPlayers = vi
      .fn<PlayerCharactersLoader>()
      .mockResolvedValueOnce(page([dead, winner]))
      .mockResolvedValueOnce(page([dead, winner, third]));
    const loadVault = vi.fn<VaultLoader>().mockResolvedValue(vault);
    const onImport = vi.fn<
      (doc: unknown, source: ImportSource) => void
    >();

    render(
      <CharacterImport
        pageSize={2}
        loadPlayerCharacters={loadPlayers}
        loadVault={loadVault}
        onImport={onImport}
      />,
    );

    fireEvent.change(screen.getByLabelText("Vault URL or te4.org username"), {
      target: { value: "gleesus" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Load character" }));

    const deadLink = await screen.findByRole("link", {
      name: dead.character_name,
    });
    expect(deadLink).toHaveAttribute("href", dead.character_vault_link);
    expect(screen.getByText("Dead")).toBeInTheDocument();
    expect(screen.getByText("Dead").closest("li")).toHaveClass(
      "character-import__entry--dead",
    );
    expect(screen.getByText("Winner")).toBeInTheDocument();
    expect(screen.getByText("Winner").closest("li")).toHaveClass(
      "character-import__entry--winner",
    );

    const deadRow = deadLink.closest("li") as HTMLElement;
    expect(
      within(deadRow).queryByRole("button", { name: "Import" }),
    ).not.toBeInTheDocument();
    fireEvent.click(
      within(deadRow).getByRole("button", {
        name: `Import ${dead.character_name} from the vault`,
      }),
    );

    await waitFor(() => expect(onImport).toHaveBeenCalledTimes(1));
    expect(loadVault).toHaveBeenCalledWith(dead.character_vault_link);
    const [doc, source] = onImport.mock.calls[0];
    expect(doc).toMatchObject({
      name: "Debuffy",
      origin: "vault",
      level: 13,
    });
    expect(source).toMatchObject({
      kind: "player",
      vaultUrl: dead.character_vault_link,
    });

    fireEvent.click(
      screen.getByRole("button", { name: "Load more characters" }),
    );

    expect(
      await screen.findByRole("link", { name: third.character_name }),
    ).toBeInTheDocument();
    expect(loadPlayers).toHaveBeenLastCalledWith("gleesus", 4);
  });
});
