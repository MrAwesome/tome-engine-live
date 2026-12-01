import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { ReplaceCharacterDialog } from "./replace-character-dialog";

describe("ReplaceCharacterDialog", () => {
  it("stays closed without rendering a dialog", () => {
    render(
      <ReplaceCharacterDialog
        open={false}
        characterName="Aeryn"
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
        onSaveAndContinue={vi.fn()}
        onReplaceWithoutSaving={vi.fn()}
        onCancel={onCancel}
      />,
    );

    fireEvent.keyDown(document, { key: "Escape" });

    expect(onCancel).toHaveBeenCalledTimes(1);
  });

  it("falls back to a generic name for an unnamed character", () => {
    render(
      <ReplaceCharacterDialog
        open
        characterName="  "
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
