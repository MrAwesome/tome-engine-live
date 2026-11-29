import { fireEvent, render, screen, waitFor } from "@testing-library/react";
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
} from "./types";

const vault = vaultJson as unknown as VaultResponse;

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

describe("CharacterImport username listing", () => {
  it("shows dead/winner text and colour classes, then loads more", async () => {
    const loadPlayers = vi
      .fn<PlayerCharactersLoader>()
      .mockResolvedValueOnce(page([dead, winner]))
      .mockResolvedValueOnce(page([dead, winner, third]));
    const loadVault = vi.fn<VaultLoader>();

    render(
      <CharacterImport
        pageSize={2}
        loadPlayerCharacters={loadPlayers}
        loadVault={loadVault}
        onImport={vi.fn()}
      />,
    );

    fireEvent.change(screen.getByLabelText("te4.org username"), {
      target: { value: "gleesus" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Load characters" }));

    expect(await screen.findByText(dead.character_name)).toBeInTheDocument();
    expect(screen.getByText("Dead")).toBeInTheDocument();
    expect(screen.getByText("Dead").closest("li")).toHaveClass(
      "character-import__entry--dead",
    );
    expect(screen.getByText("Winner")).toBeInTheDocument();
    expect(screen.getByText("Winner").closest("li")).toHaveClass(
      "character-import__entry--winner",
    );

    fireEvent.click(
      screen.getByRole("button", { name: "Load more characters" }),
    );

    expect(await screen.findByText(third.character_name)).toBeInTheDocument();
    expect(loadPlayers).toHaveBeenLastCalledWith("gleesus", 4);
  });

  it("loads the selected listing row's vault and emits its document", async () => {
    const loadPlayers = vi
      .fn<PlayerCharactersLoader>()
      .mockResolvedValue(page([dead]));
    const loadVault = vi.fn<VaultLoader>().mockResolvedValue(vault);
    const onImport = vi.fn<
      (doc: unknown, source: ImportSource) => void
    >();

    render(
      <CharacterImport
        loadPlayerCharacters={loadPlayers}
        loadVault={loadVault}
        onImport={onImport}
      />,
    );

    fireEvent.change(screen.getByLabelText("te4.org username"), {
      target: { value: "gleesus" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Load characters" }));
    await screen.findByText(dead.character_name);

    fireEvent.click(
      screen.getByRole("button", { name: `Import ${dead.character_name}` }),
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
  });
});

describe("CharacterImport vault link", () => {
  it("rejects a non-vault URL and imports a canonical one", async () => {
    const loadVault = vi.fn<VaultLoader>().mockResolvedValue(vault);
    const onImport = vi.fn();
    const categoryIdFor = vi.fn((name: string) =>
      name === "Wild-gift / Fire drake aspect"
        ? "wild-gift/fire-drake-aspect"
        : undefined,
    );

    render(
      <CharacterImport
        loadPlayerCharacters={vi.fn<PlayerCharactersLoader>()}
        loadVault={loadVault}
        onImport={onImport}
        now={() => "2026-11-29T12:00:00.000Z"}
        idFactory={() => "vault-import"}
        categoryIdFor={categoryIdFor}
      />,
    );

    const input = screen.getByLabelText("Vault URL");
    fireEvent.change(input, { target: { value: "http://example.com/nope" } });
    fireEvent.click(screen.getByRole("button", { name: "Import vault" }));

    expect(screen.getByRole("alert")).toHaveTextContent("canonical vault URL");
    expect(loadVault).not.toHaveBeenCalled();

    fireEvent.change(input, { target: { value: vault.url } });
    fireEvent.click(screen.getByRole("button", { name: "Import vault" }));

    await waitFor(() => expect(onImport).toHaveBeenCalledTimes(1));
    expect(loadVault).toHaveBeenCalledWith(vault.url);
    expect(onImport.mock.calls[0][0]).toMatchObject({
      id: "vault-import",
      name: "Debuffy",
      origin: "vault",
      base: {
        talents_types: {
          "wild-gift/fire-drake-aspect": { known: true, mastery: 1.3 },
        },
      },
    });
    expect(categoryIdFor).toHaveBeenCalledWith("Wild-gift / Fire drake aspect");
    expect(onImport.mock.calls[0][1]).toEqual({
      kind: "vault",
      url: vault.url,
    });
  });
});
