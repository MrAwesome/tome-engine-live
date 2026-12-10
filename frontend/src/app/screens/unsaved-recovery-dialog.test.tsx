import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { UnsavedRecoveryDialog } from "./unsaved-recovery-dialog";

describe("UnsavedRecoveryDialog", () => {
  it("stays closed without rendering a dialog", () => {
    render(
      <UnsavedRecoveryDialog
        open={false}
        characterName="Aeryn"
        onRecover={vi.fn()}
        onDiscard={vi.fn()}
      />,
    );

    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("names the character and offers recover and discard", () => {
    render(
      <UnsavedRecoveryDialog
        open
        characterName="Aeryn"
        onRecover={vi.fn()}
        onDiscard={vi.fn()}
      />,
    );

    const dialog = screen.getByRole("dialog", {
      name: "Unsaved changes for Aeryn",
    });
    expect(dialog).toHaveTextContent("Aeryn had unsaved changes");
    expect(
      within(dialog)
        .getAllByRole("button")
        .map((button) => button.textContent)
        .filter((label) => label !== "×"),
    ).toEqual(["Recover unsaved changes", "Discard"]);
  });

  it("recovers or discards through the explicit actions", () => {
    const onRecover = vi.fn();
    const onDiscard = vi.fn();
    render(
      <UnsavedRecoveryDialog
        open
        characterName="Aeryn"
        onRecover={onRecover}
        onDiscard={onDiscard}
      />,
    );

    fireEvent.click(
      screen.getByRole("button", { name: "Recover unsaved changes" }),
    );
    expect(onRecover).toHaveBeenCalledTimes(1);
    expect(onDiscard).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: "Discard" }));
    expect(onDiscard).toHaveBeenCalledTimes(1);
    expect(onRecover).toHaveBeenCalledTimes(1);
  });

  it("treats Escape and the close control as an explicit discard", () => {
    const onDiscard = vi.fn();
    render(
      <UnsavedRecoveryDialog
        open
        characterName="Aeryn"
        onRecover={vi.fn()}
        onDiscard={onDiscard}
      />,
    );

    fireEvent.keyDown(document, { key: "Escape" });
    expect(onDiscard).toHaveBeenCalledTimes(1);

    fireEvent.click(
      screen.getByRole("button", { name: "Discard unsaved changes" }),
    );
    expect(onDiscard).toHaveBeenCalledTimes(2);
  });

  it("falls back to a generic name for an unnamed character", () => {
    render(
      <UnsavedRecoveryDialog
        open
        characterName="  "
        onRecover={vi.fn()}
        onDiscard={vi.fn()}
      />,
    );

    expect(screen.getByRole("dialog")).toHaveAccessibleName(
      "Unsaved changes for this character",
    );
  });
});
