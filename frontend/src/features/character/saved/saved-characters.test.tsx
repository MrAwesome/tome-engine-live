import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import type { CharacterSummary } from "../../../db/index";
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

describe("SavedCharacters", () => {
  it("reloads the list on refresh so a newly saved character appears", async () => {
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

    fireEvent.click(
      screen.getByRole("button", { name: "Refresh saved characters" }),
    );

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
      screen.getByRole("button", { name: "Reset to vault for Vault Hero" }),
    ).toBeInTheDocument();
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

  it("requires confirmation before resetting a vault import", async () => {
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
      screen.getByRole("button", { name: "Reset to vault for Vault Hero" }),
    );

    expect(onResetToVault).not.toHaveBeenCalled();
    expect(
      screen.getByRole("group", {
        name: "Confirm reset to vault for Vault Hero",
      }),
    ).toBeInTheDocument();

    fireEvent.click(
      screen.getByRole("button", {
        name: "Confirm reset to vault for Vault Hero",
      }),
    );

    await waitFor(() =>
      expect(onResetToVault).toHaveBeenCalledWith("vault-hero"),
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
      screen.queryByRole("button", { name: "Reset to vault for Fresh Hero" }),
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
