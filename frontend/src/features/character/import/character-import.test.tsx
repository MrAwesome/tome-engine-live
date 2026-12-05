import {
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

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

const originalImageBase = import.meta.env.VITE_IMAGE_BASE;

afterEach(() => {
  vi.restoreAllMocks();
  if (originalImageBase === undefined) {
    delete (import.meta.env as { VITE_IMAGE_BASE?: string }).VITE_IMAGE_BASE;
  } else {
    import.meta.env.VITE_IMAGE_BASE = originalImageBase;
  }
});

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

const fieldLabel = "te4.org username or vault URL:";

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
  it("imports a vault URL on submit without another click", async () => {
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
    const input = screen.getByLabelText(fieldLabel);
    expect(input).toHaveAttribute(
      "placeholder",
      "https://te4.org/characters/… or username",
    );
    fireEvent.change(input, { target: { value: vault.url } });
    fireEvent.click(screen.getByRole("button", { name: "Import" }));

    await waitFor(() => expect(onImport).toHaveBeenCalledTimes(1));
    expect(loadVault).toHaveBeenCalledWith(vault.url);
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
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
    expect(
      await screen.findByText("Imported Debuffy."),
    ).toBeInTheDocument();
  });

  it("keeps a failing URL in the field and shows the error inline", async () => {
    const loadVault = vi
      .fn<VaultLoader>()
      .mockRejectedValue(new Error("Vault not found (404)."));
    const onImport = vi.fn();

    render(
      <CharacterImport
        loadPlayerCharacters={vi.fn<PlayerCharactersLoader>()}
        loadVault={loadVault}
        onImport={onImport}
      />,
    );

    const input = screen.getByLabelText(fieldLabel);
    fireEvent.change(input, { target: { value: vault.url } });
    fireEvent.click(screen.getByRole("button", { name: "Import" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Vault not found (404).",
    );
    expect(input).toHaveValue(vault.url);
    expect(loadVault).toHaveBeenCalledWith(vault.url);
    expect(onImport).not.toHaveBeenCalled();
    expect(screen.queryByRole("list")).not.toBeInTheDocument();
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
  });

  it("does not start a vault request while the backend is down", async () => {
    const loadVault = vi.fn<VaultLoader>();
    const onImport = vi.fn();

    render(
      <CharacterImport
        loadPlayerCharacters={vi.fn<PlayerCharactersLoader>()}
        loadVault={loadVault}
        onImport={onImport}
        backendDown
      />,
    );

    const input = screen.getByLabelText(fieldLabel);
    fireEvent.change(input, { target: { value: vault.url } });
    fireEvent.click(screen.getByRole("button", { name: "Import" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Backend offline — try again when it is back.",
    );
    expect(input).toHaveValue(vault.url);
    expect(loadVault).not.toHaveBeenCalled();
    expect(onImport).not.toHaveBeenCalled();
  });

  it("shows no success status when the screen declines the import", async () => {
    const loadVault = vi.fn<VaultLoader>().mockResolvedValue(vaultWithDoll);
    const onImport = vi.fn<
      (doc: unknown, source: ImportSource) => Promise<boolean>
    >().mockResolvedValue(false);

    render(
      <CharacterImport
        loadPlayerCharacters={vi.fn<PlayerCharactersLoader>()}
        loadVault={loadVault}
        onImport={onImport}
      />,
    );

    fireEvent.change(screen.getByLabelText(fieldLabel), {
      target: { value: vault.url },
    });
    fireEvent.click(screen.getByRole("button", { name: "Import" }));

    await waitFor(() => expect(onImport).toHaveBeenCalledTimes(1));
    expect(screen.queryByText(/^Imported /)).not.toBeInTheDocument();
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

    const input = screen.getByLabelText(fieldLabel);
    fireEvent.change(input, { target: { value: "http://example.com/nope" } });
    fireEvent.click(screen.getByRole("button", { name: "Import" }));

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

    fireEvent.change(screen.getByLabelText(fieldLabel), {
      target: { value: "gleesus" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Import" }));

    const deadRow = (await screen.findByText(dead.character_name)).closest(
      "li",
    ) as HTMLElement;
    expect(
      within(deadRow).queryByRole("link", { name: dead.character_name }),
    ).not.toBeInTheDocument();
    expect(loadVault).not.toHaveBeenCalled();
    expect(screen.getByText("Dead")).toBeInTheDocument();
    expect(screen.getByText("Dead").closest("li")).toHaveClass(
      "character-import__entry--dead",
    );
    expect(screen.getByText("Winner")).toBeInTheDocument();
    expect(screen.getByText("Winner").closest("li")).toHaveClass(
      "character-import__entry--winner",
    );

    expect(
      within(deadRow).queryByRole("button", { name: "Import" }),
    ).not.toBeInTheDocument();
    fireEvent.click(
      within(deadRow).getByRole("button", {
        name: `Load ${dead.character_name}`,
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

    expect(await screen.findByText(third.character_name)).toBeInTheDocument();
    expect(loadPlayers).toHaveBeenLastCalledWith("gleesus", 4);
  });

  it("keeps the previous listing and username when a refresh fails", async () => {
    const loadPlayers = vi
      .fn<PlayerCharactersLoader>()
      .mockResolvedValueOnce(page([dead]))
      .mockRejectedValueOnce(new Error("Listing service offline."));
    const loadVault = vi.fn<VaultLoader>();

    render(
      <CharacterImport
        loadPlayerCharacters={loadPlayers}
        loadVault={loadVault}
        onImport={vi.fn()}
      />,
    );

    const input = screen.getByLabelText(fieldLabel);
    fireEvent.change(input, { target: { value: "gleesus" } });
    fireEvent.click(screen.getByRole("button", { name: "Import" }));
    expect(await screen.findByText(dead.character_name)).toBeInTheDocument();

    fireEvent.change(input, { target: { value: "someone-else" } });
    fireEvent.click(screen.getByRole("button", { name: "Import" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Listing service offline.",
    );
    expect(input).toHaveValue("someone-else");
    expect(screen.getByText("Characters for gleesus")).toBeInTheDocument();
    expect(screen.getByText(dead.character_name)).toBeInTheDocument();
    expect(loadPlayers).toHaveBeenLastCalledWith("someone-else", 10);
  });

  it("keeps the listing and username when a vault import fails", async () => {
    const loadPlayers = vi
      .fn<PlayerCharactersLoader>()
      .mockResolvedValue(page([dead]));
    const loadVault = vi
      .fn<VaultLoader>()
      .mockRejectedValue(new Error("Vault not found (404)."));

    render(
      <CharacterImport
        loadPlayerCharacters={loadPlayers}
        loadVault={loadVault}
        onImport={vi.fn()}
      />,
    );

    const input = screen.getByLabelText(fieldLabel);
    fireEvent.change(input, { target: { value: "gleesus" } });
    fireEvent.click(screen.getByRole("button", { name: "Import" }));
    expect(await screen.findByText(dead.character_name)).toBeInTheDocument();

    fireEvent.change(input, { target: { value: vault.url } });
    fireEvent.click(screen.getByRole("button", { name: "Import" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Vault not found (404).",
    );
    expect(input).toHaveValue(vault.url);
    expect(screen.getByText("Characters for gleesus")).toBeInTheDocument();
    expect(screen.getByText(dead.character_name)).toBeInTheDocument();
    expect(loadVault).toHaveBeenCalledWith(vault.url);
  });

  it("opens a row's vault control in a new tab without loading the character", async () => {
    const loadPlayers = vi
      .fn<PlayerCharactersLoader>()
      .mockResolvedValue(page([dead]));
    const loadVault = vi.fn<VaultLoader>();
    const onImport = vi.fn();
    const open = vi.spyOn(window, "open").mockImplementation(() => null);

    render(
      <CharacterImport
        loadPlayerCharacters={loadPlayers}
        loadVault={loadVault}
        onImport={onImport}
      />,
    );

    fireEvent.change(screen.getByLabelText(fieldLabel), {
      target: { value: "gleesus" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Import" }));

    const row = (await screen.findByText(dead.character_name)).closest(
      "li",
    ) as HTMLElement;
    const vaultButton = within(row).getByRole("button", {
      name: `Go to vault for ${dead.character_name}`,
    });
    expect(vaultButton).toHaveTextContent("Go to vault");
    expect(vaultButton.tagName).toBe("BUTTON");

    fireEvent.click(vaultButton);

    expect(open).toHaveBeenCalledWith(
      dead.character_vault_link,
      "_blank",
      "noopener,noreferrer",
    );
    expect(loadVault).not.toHaveBeenCalled();
    expect(onImport).not.toHaveBeenCalled();

    const rowButton = within(row).getByRole("button", {
      name: `Load ${dead.character_name}`,
    });
    expect(rowButton.tagName).toBe("BUTTON");
    expect(
      within(row).queryByRole("link", { name: dead.character_name }),
    ).not.toBeInTheDocument();
    open.mockRestore();
  });

  it("resolves vault icon layers against VITE_IMAGE_BASE and keeps their order", async () => {
    import.meta.env.VITE_IMAGE_BASE = "https://api.example.com";
    const layered = player({
      character_name: "Layered the level 13 Doomelf Wyrmic",
      character_vault_link: "https://te4.org/characters/1/tome/layered",
      icon_layers: dollLayers,
    });
    const loadPlayers = vi
      .fn<PlayerCharactersLoader>()
      .mockResolvedValue(page([layered]));

    render(
      <CharacterImport
        loadPlayerCharacters={loadPlayers}
        loadVault={vi.fn<VaultLoader>()}
        onImport={vi.fn()}
      />,
    );

    fireEvent.change(screen.getByLabelText(fieldLabel), {
      target: { value: "gleesus" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Import" }));

    const row = (await screen.findByText(layered.character_name)).closest(
      "li",
    ) as HTMLElement;
    const sources = Array.from(row.querySelectorAll("img")).map(
      (image) => image.getAttribute("src"),
    );

    expect(sources).toEqual(
      dollLayers.map((layer) => `https://api.example.com${layer}`),
    );
  });
});
