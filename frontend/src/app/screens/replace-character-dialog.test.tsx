import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { ReplaceCharacterDialog } from "./replace-character-dialog";

describe("ReplaceCharacterDialog", () => {
  it("stays closed without rendering a dialog", () => {
    render(
      <ReplaceCharacterDialog
        open={false}
        characterName="Aeryn"
        saving={false}
        onSaveAndContinue={vi.fn()}
        onReplaceWithoutSaving={vi.fn()}
        onCancel={vi.fn()}
      />,
    );

    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("names the character and warns about unsaved changes", () => {
    render(
      <ReplaceCharacterDialog
        open
        characterName="Aeryn"
        saving={false}
        onSaveAndContinue={vi.fn()}
        onReplaceWithoutSaving={vi.fn()}
        onCancel={vi.fn()}
      />,
    );

    const dialog = screen.getByRole("dialog", {
      name: "Replace current character?",
    });
    expect(dialog).toHaveTextContent("Aeryn has unsaved changes.");
    expect(dialog).toHaveTextContent("Save this character first");
  });

  it("offers save, replace, and cancel in order", () => {
    render(
      <ReplaceCharacterDialog
        open
        characterName="Aeryn"
        saving={false}
        onSaveAndContinue={vi.fn()}
        onReplaceWithoutSaving={vi.fn()}
        onCancel={vi.fn()}
      />,
    );

    const dialog = screen.getByRole("dialog");
    expect(
      within(dialog)
        .getAllByRole("button")
        .map((button) => button.textContent)
        .filter((label) => label !== "×"),
    ).toEqual(["Save and continue", "Replace without saving", "Cancel"]);
  });

  it("saves and continues without replacing directly", () => {
    const onSaveAndContinue = vi.fn();
    const onReplaceWithoutSaving = vi.fn();
    render(
      <ReplaceCharacterDialog
        open
        characterName="Aeryn"
        saving={false}
        onSaveAndContinue={onSaveAndContinue}
        onReplaceWithoutSaving={onReplaceWithoutSaving}
        onCancel={vi.fn()}
      />,
    );

    fireEvent.click(
      screen.getByRole("button", { name: "Save and continue" }),
    );

    expect(onSaveAndContinue).toHaveBeenCalledTimes(1);
    expect(onReplaceWithoutSaving).not.toHaveBeenCalled();
  });

  it("replaces without saving", () => {
    const onSaveAndContinue = vi.fn();
    const onReplaceWithoutSaving = vi.fn();
    render(
      <ReplaceCharacterDialog
        open
        characterName="Aeryn"
        saving={false}
        onSaveAndContinue={onSaveAndContinue}
        onReplaceWithoutSaving={onReplaceWithoutSaving}
        onCancel={vi.fn()}
      />,
    );

    fireEvent.click(
      screen.getByRole("button", { name: "Replace without saving" }),
    );

    expect(onReplaceWithoutSaving).toHaveBeenCalledTimes(1);
    expect(onSaveAndContinue).not.toHaveBeenCalled();
  });

  it("cancels without replacing", () => {
    const onReplaceWithoutSaving = vi.fn();
    const onCancel = vi.fn();
    render(
      <ReplaceCharacterDialog
        open
        characterName="Aeryn"
        saving={false}
        onSaveAndContinue={vi.fn()}
        onReplaceWithoutSaving={onReplaceWithoutSaving}
        onCancel={onCancel}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));

    expect(onCancel).toHaveBeenCalledTimes(1);
    expect(onReplaceWithoutSaving).not.toHaveBeenCalled();
  });

  it("treats Escape as a cancel", () => {
    const onCancel = vi.fn();
    render(
      <ReplaceCharacterDialog
        open
        characterName="Aeryn"
        saving={false}
        onSaveAndContinue={vi.fn()}
        onReplaceWithoutSaving={vi.fn()}
        onCancel={onCancel}
      />,
    );

    fireEvent.keyDown(document, { key: "Escape" });

    expect(onCancel).toHaveBeenCalledTimes(1);
  });

  it("disables every action while a save is in flight", () => {
    const onSaveAndContinue = vi.fn();
    const onReplaceWithoutSaving = vi.fn();
    const onCancel = vi.fn();
    render(
      <ReplaceCharacterDialog
        open
        characterName="Aeryn"
        saving
        onSaveAndContinue={onSaveAndContinue}
        onReplaceWithoutSaving={onReplaceWithoutSaving}
        onCancel={onCancel}
      />,
    );

    const savingButton = screen.getByRole("button", { name: "Saving…" });
    const replaceButton = screen.getByRole("button", {
      name: "Replace without saving",
    });
    const cancelButton = screen.getByRole("button", { name: "Cancel" });

    expect(savingButton).toBeDisabled();
    expect(replaceButton).toBeDisabled();
    expect(cancelButton).toBeDisabled();
    expect(
      screen.queryByRole("button", { name: "Save and continue" }),
    ).not.toBeInTheDocument();

    fireEvent.click(savingButton);
    fireEvent.click(replaceButton);
    fireEvent.click(cancelButton);

    expect(onSaveAndContinue).not.toHaveBeenCalled();
    expect(onReplaceWithoutSaving).not.toHaveBeenCalled();
    expect(onCancel).not.toHaveBeenCalled();
  });

  it("ignores Escape and the close button while saving", () => {
    const onCancel = vi.fn();
    render(
      <ReplaceCharacterDialog
        open
        characterName="Aeryn"
        saving
        onSaveAndContinue={vi.fn()}
        onReplaceWithoutSaving={vi.fn()}
        onCancel={onCancel}
      />,
    );

    fireEvent.keyDown(document, { key: "Escape" });
    fireEvent.click(
      screen.getByRole("button", { name: "Close replace dialog" }),
    );

    expect(onCancel).not.toHaveBeenCalled();
  });

  it("re-enables the actions once saving finishes", () => {
    const onSaveAndContinue = vi.fn();
    const onCancel = vi.fn();
    const { rerender } = render(
      <ReplaceCharacterDialog
        open
        characterName="Aeryn"
        saving
        onSaveAndContinue={onSaveAndContinue}
        onReplaceWithoutSaving={vi.fn()}
        onCancel={onCancel}
      />,
    );

    rerender(
      <ReplaceCharacterDialog
        open
        characterName="Aeryn"
        saving={false}
        onSaveAndContinue={onSaveAndContinue}
        onReplaceWithoutSaving={vi.fn()}
        onCancel={onCancel}
      />,
    );

    const saveButton = screen.getByRole("button", { name: "Save and continue" });
    expect(saveButton).toBeEnabled();
    expect(screen.getByRole("button", { name: "Cancel" })).toBeEnabled();

    fireEvent.click(saveButton);
    expect(onSaveAndContinue).toHaveBeenCalledTimes(1);

    fireEvent.keyDown(document, { key: "Escape" });
    expect(onCancel).toHaveBeenCalledTimes(1);
  });

  it("falls back to a generic name for an unnamed character", () => {
    render(
      <ReplaceCharacterDialog
        open
        characterName="  "
        saving={false}
        onSaveAndContinue={vi.fn()}
        onReplaceWithoutSaving={vi.fn()}
        onCancel={vi.fn()}
      />,
    );

    expect(screen.getByRole("dialog")).toHaveTextContent(
      "the current character has unsaved changes",
    );
  });
});
