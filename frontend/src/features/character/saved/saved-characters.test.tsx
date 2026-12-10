import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import type { CharacterRecord, CharacterSummary } from "../../../db/index";
import { SavedCharacters } from "./saved-characters";

const CREATED_AT = "2026-11-29T12:00:00.000Z";

function summary(
  overrides: Partial<CharacterSummary> = {},
): CharacterSummary {
  return {
    id: "vault-hero",
    name: "Vault Hero",
    origin: "vault",
    level: 13,
    schema: 1,
    createdAt: CREATED_AT,
    updatedAt: CREATED_AT,
    ...overrides,
  };
}

function record(): CharacterRecord {
  return {
    id: "vault-hero",
    doc: { id: "vault-hero", name: "Vault Hero" },
  } as unknown as CharacterRecord;
}

describe("SavedCharacters", () => {
  it("refreshes on mount and focus without a manual refresh control", async () => {
    const second = summary({
      id: "second-hero",
      name: "Second Hero",
      updatedAt: "2026-11-29T12:30:00.000Z",
    });
    const list = vi
      .fn<() => Promise<CharacterSummary[]>>()
      .mockResolvedValueOnce([summary()])
      .mockResolvedValueOnce([summary(), second]);

    render(<SavedCharacters list={list} />);

    expect(await screen.findByText("Vault Hero")).toBeInTheDocument();
    expect(screen.queryByText("Second Hero")).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Refresh saved characters" }),
    ).not.toBeInTheDocument();

    fireEvent.focus(window);

    expect(await screen.findByText("Second Hero")).toBeInTheDocument();
    expect(list).toHaveBeenCalledTimes(2);
  });

  it("renders saved rows through the shared character identity", async () => {
    const list = vi
      .fn<() => Promise<CharacterSummary[]>>()
      .mockResolvedValue([summary()]);

    render(<SavedCharacters list={list} onResetToVault={vi.fn()} />);

    const name = await screen.findByText("Vault Hero");
    expect(name).toHaveClass("character-identity__name");
    expect(screen.getByText("Level 13")).toHaveClass(
      "character-identity__line",
    );
    expect(screen.getByRole("img", { name: "Unknown class" })).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Reset to saved vault for Vault Hero" }),
    ).toBeInTheDocument();
  });

  it("uses a saved row from the Use button or the identity control", async () => {
    const list = vi
      .fn<() => Promise<CharacterSummary[]>>()
      .mockResolvedValue([summary()]);
    const savedRecord = record();
    const load = vi
      .fn<(id: string) => Promise<CharacterRecord | null>>()
      .mockResolvedValue(savedRecord);
    const onOpen = vi.fn();

    render(
      <SavedCharacters list={list} load={load} onOpen={onOpen} />,
    );

    const useButton = await screen.findByRole("button", { name: "Use" });
    const identityButton = screen.getByRole("button", {
      name: "Use Vault Hero",
    });

    expect(useButton).toHaveTextContent("Use");
    expect(identityButton).toBeInstanceOf(HTMLButtonElement);
    expect(identityButton).toHaveAttribute("type", "button");

    fireEvent.click(useButton);
    await waitFor(() => expect(onOpen).toHaveBeenCalledWith(savedRecord));
    expect(load).toHaveBeenCalledWith("vault-hero");

    // Native buttons activate on Enter and Space in browsers; jsdom dispatches
    // the activation click manually after the key event.
    onOpen.mockClear();
    fireEvent.keyDown(identityButton, { key: "Enter" });
    fireEvent.click(identityButton);
    fireEvent.keyUp(identityButton, { key: "Enter" });
    await waitFor(() => expect(onOpen).toHaveBeenCalledWith(savedRecord));

    onOpen.mockClear();
    fireEvent.keyDown(identityButton, { key: " " });
    fireEvent.click(identityButton);
    fireEvent.keyUp(identityButton, { key: " " });
    await waitFor(() => expect(onOpen).toHaveBeenCalledWith(savedRecord));

    onOpen.mockClear();
    fireEvent.click(screen.getByText("Vault Hero"));
    await waitFor(() => expect(onOpen).toHaveBeenCalledWith(savedRecord));
  });

  it("keeps rename separate from both Use controls", async () => {
    const list = vi
      .fn<() => Promise<CharacterSummary[]>>()
      .mockResolvedValue([summary()]);

    render(<SavedCharacters list={list} load={vi.fn()} onOpen={vi.fn()} />);

    await screen.findByText("Vault Hero");
    const useButton = screen.getByRole("button", { name: "Use" });
    const identityButton = screen.getByRole("button", {
      name: "Use Vault Hero",
    });
    const renameButton = screen.getByRole("button", {
      name: "Rename Vault Hero",
    });

    expect(useButton.contains(renameButton)).toBe(false);
    expect(identityButton.contains(renameButton)).toBe(false);
    expect(renameButton.closest("button")).toBe(renameButton);
    expect(screen.getByText("Vault Hero").closest("button")).toBe(
      identityButton,
    );
  });

  it("keeps long names inside the identity column with actions beside them", async () => {
    const longName =
      "Vault Hero of the Unreasonably Long and Winding Name That Keeps Going";
    const list = vi
      .fn<() => Promise<CharacterSummary[]>>()
      .mockResolvedValue([summary({ name: longName })]);

    const { container } = render(
      <SavedCharacters list={list} onOpen={vi.fn()} />,
    );

    const name = await screen.findByText(longName);
    const identityButton = screen.getByRole("button", {
      name: `Use ${longName}`,
    });
    const entry = container.querySelector<HTMLElement>(
      ".saved-characters__entry",
    );
    const main = entry?.querySelector<HTMLElement>(
      ".saved-characters__main",
    );
    const actions = entry?.querySelector<HTMLElement>(
      ".saved-characters__actions",
    );

    expect(entry).not.toBeNull();
    expect(main).not.toBeNull();
    expect(actions).not.toBeNull();
    if (!main || !actions) throw new Error("saved row lacks layout structure");
    expect(main).toContainElement(identityButton);
    expect(identityButton).toContainElement(name);
    expect(main).not.toContainElement(actions);
    expect(actions).toContainElement(screen.getByRole("button", { name: "Use" }));
  });

  it("renders the saved-row doll avatar when the summary carries identity", async () => {
    const list = vi.fn<() => Promise<CharacterSummary[]>>().mockResolvedValue([
      summary({
        identity: {
          race: "Human",
          subrace: "Cornac",
          class: "Warrior",
          subclass: "Bulwark",
          sex: "Male",
        },
      }),
    ]);

    const { container } = render(<SavedCharacters list={list} />);

    await screen.findByText("Vault Hero");
    const avatar = screen.getByRole("img", { name: "Bulwark" });
    expect(avatar).toHaveClass("character-avatar");
    expect(
      avatar.querySelector(".character-avatar__layer")?.getAttribute("src"),
    ).toMatch(/\/player\/human_male\/base_shadow_01\.png$/);
    expect(container.querySelector(".character-identity__icon--avatar")).not.toBeNull();
    expect(screen.queryByRole("img", { name: "Unknown class" })).not.toBeInTheDocument();
  });

  it("requires confirmation before resetting a saved vault import", async () => {
    const list = vi
      .fn<() => Promise<CharacterSummary[]>>()
      .mockResolvedValue([summary()]);
    const onResetToVault = vi
      .fn<(id: string) => Promise<void>>()
      .mockResolvedValue(undefined);

    render(
      <SavedCharacters list={list} onResetToVault={onResetToVault} />,
    );

    await screen.findByText("Vault Hero");
    fireEvent.click(
      screen.getByRole("button", {
        name: "Reset to saved vault for Vault Hero",
      }),
    );

    expect(onResetToVault).not.toHaveBeenCalled();
    expect(
      screen.getByRole("group", {
        name: "Confirm reset to saved vault for Vault Hero",
      }),
    ).toBeInTheDocument();
    expect(
      screen.getByText(
        "This discards local edits and restores the saved vault import.",
      ),
    ).toBeInTheDocument();

    fireEvent.click(
      screen.getByRole("button", {
        name: "Confirm reset to saved vault for Vault Hero",
      }),
    );

    await waitFor(() =>
      expect(onResetToVault).toHaveBeenCalledWith("vault-hero"),
    );
    await waitFor(() => expect(list).toHaveBeenCalledTimes(2));
  });

  it("offers network reload only for vault rows with a URL", async () => {
    const list = vi.fn<() => Promise<CharacterSummary[]>>().mockResolvedValue([
      summary({ vaultUrl: "https://te4.org/characters/1/tome/hero" }),
    ]);
    const onReloadFromVault = vi.fn();

    render(
      <SavedCharacters
        list={list}
        onReloadFromVault={onReloadFromVault}
      />,
    );

    await screen.findByText("Vault Hero");
    expect(
      screen.getByRole("button", {
        name: "Reload from te4.org vault for Vault Hero",
      }),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("button", {
        name: "Reset to saved vault for Vault Hero",
      }),
    ).not.toBeInTheDocument();
  });

  it("confirms a network reload and treats cancel as a no-op", async () => {
    const list = vi
      .fn<() => Promise<CharacterSummary[]>>()
      .mockResolvedValue([
        summary({ vaultUrl: "https://te4.org/characters/1/tome/hero" }),
      ]);
    const onReloadFromVault = vi
      .fn<(id: string) => Promise<void>>()
      .mockResolvedValue(undefined);

    render(
      <SavedCharacters list={list} onReloadFromVault={onReloadFromVault} />,
    );

    await screen.findByText("Vault Hero");
    fireEvent.click(
      screen.getByRole("button", {
        name: "Reload from te4.org vault for Vault Hero",
      }),
    );

    expect(onReloadFromVault).not.toHaveBeenCalled();
    expect(
      screen.getByText(
        "This downloads the current te4.org vault sheet and replaces the saved character.",
      ),
    ).toBeInTheDocument();

    fireEvent.click(
      screen.getByRole("button", {
        name: "Cancel reload from te4.org vault for Vault Hero",
      }),
    );
    expect(onReloadFromVault).not.toHaveBeenCalled();
    expect(
      screen.queryByRole("group", {
        name: "Confirm reload from te4.org vault for Vault Hero",
      }),
    ).not.toBeInTheDocument();

    fireEvent.click(
      screen.getByRole("button", {
        name: "Reload from te4.org vault for Vault Hero",
      }),
    );
    fireEvent.click(
      screen.getByRole("button", {
        name: "Confirm reload from te4.org vault for Vault Hero",
      }),
    );

    await waitFor(() =>
      expect(onReloadFromVault).toHaveBeenCalledWith("vault-hero"),
    );
    await waitFor(() => expect(list).toHaveBeenCalledTimes(2));
  });

  it("requires confirmation before endgamifying", async () => {
    const list = vi
      .fn<() => Promise<CharacterSummary[]>>()
      .mockResolvedValue([summary()]);
    const onEndgamify = vi
      .fn<(id: string) => Promise<void>>()
      .mockResolvedValue(undefined);

    render(<SavedCharacters list={list} onEndgamify={onEndgamify} />);

    await screen.findByText("Vault Hero");
    fireEvent.click(
      screen.getByRole("button", { name: "Endgamify for Vault Hero" }),
    );

    expect(onEndgamify).not.toHaveBeenCalled();
    expect(
      screen.getByRole("group", {
        name: "Confirm endgamify for Vault Hero",
      }),
    ).toBeInTheDocument();

    fireEvent.click(
      screen.getByRole("button", {
        name: "Confirm endgamify for Vault Hero",
      }),
    );

    await waitFor(() =>
      expect(onEndgamify).toHaveBeenCalledWith("vault-hero"),
    );
  });

  it("does not offer reset for a character with no vault origin", async () => {
    const list = vi
      .fn<() => Promise<CharacterSummary[]>>()
      .mockResolvedValue([summary({ origin: "new", name: "Fresh Hero" })]);

    render(<SavedCharacters list={list} onResetToVault={vi.fn()} />);

    await screen.findByText("Fresh Hero");
    expect(
      screen.queryByRole("button", {
        name: "Reset to saved vault for Fresh Hero",
      }),
    ).not.toBeInTheDocument();
  });

  it("renames a character inline from the pencil affordance", async () => {
    const list = vi
      .fn<() => Promise<CharacterSummary[]>>()
      .mockResolvedValueOnce([summary()])
      .mockResolvedValueOnce([
        summary({
          name: "Vault Champion",
          updatedAt: "2026-11-29T12:45:00.000Z",
        }),
      ]);
    const rename = vi
      .fn<(id: string, name: string) => Promise<unknown>>()
      .mockResolvedValue(undefined);

    render(<SavedCharacters list={list} rename={rename} />);

    await screen.findByText("Vault Hero");
    fireEvent.click(
      screen.getByRole("button", { name: "Rename Vault Hero" }),
    );

    expect(screen.getByText(/Level 13 · Vault import/)).toBeInTheDocument();
    const field = screen.getByRole("textbox", { name: "Rename Vault Hero" });
    fireEvent.change(field, { target: { value: "Vault Champion" } });
    fireEvent.click(
      screen.getByRole("button", { name: "Save name for Vault Hero" }),
    );

    await waitFor(() =>
      expect(rename).toHaveBeenCalledWith("vault-hero", "Vault Champion"),
    );
    expect(await screen.findByText("Vault Champion")).toBeInTheDocument();
    expect(
      screen.queryByRole("textbox", { name: "Rename Vault Hero" }),
    ).not.toBeInTheDocument();
  });

  it("rejects an empty name before persisting it", async () => {
    const list = vi
      .fn<() => Promise<CharacterSummary[]>>()
      .mockResolvedValue([summary()]);
    const rename = vi
      .fn<(id: string, name: string) => Promise<unknown>>()
      .mockResolvedValue(undefined);

    render(<SavedCharacters list={list} rename={rename} />);

    await screen.findByText("Vault Hero");
    fireEvent.click(
      screen.getByRole("button", { name: "Rename Vault Hero" }),
    );
    fireEvent.change(
      screen.getByRole("textbox", { name: "Rename Vault Hero" }),
      {
        target: { value: "   " },
      },
    );
    fireEvent.click(
      screen.getByRole("button", { name: "Save name for Vault Hero" }),
    );

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Enter a character name.",
    );
    expect(rename).not.toHaveBeenCalled();
  });

  it("rejects another character's name before persisting it", async () => {
    const other = summary({
      id: "other-hero",
      name: "Other Hero",
      updatedAt: "2026-11-29T12:10:00.000Z",
    });
    const list = vi
      .fn<() => Promise<CharacterSummary[]>>()
      .mockResolvedValue([summary(), other]);
    const rename = vi
      .fn<(id: string, name: string) => Promise<unknown>>()
      .mockResolvedValue(undefined);

    render(<SavedCharacters list={list} rename={rename} />);

    await screen.findByText("Other Hero");
    fireEvent.click(
      screen.getByRole("button", { name: "Rename Other Hero" }),
    );
    fireEvent.change(
      screen.getByRole("textbox", { name: "Rename Other Hero" }),
      {
        target: { value: "vault hero" },
      },
    );
    fireEvent.click(
      screen.getByRole("button", { name: "Save name for Other Hero" }),
    );

    expect(await screen.findByRole("alert")).toHaveTextContent(
      'A character named "vault hero" already exists.',
    );
    expect(rename).not.toHaveBeenCalled();
  });
});
