import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { useBuilderState } from "../app/builder-state";
import type { CharacterDoc } from "../lib/types";
import { CharacterQuickActions } from "./character-quick-actions";

vi.mock("../app/builder-state", () => ({
  useBuilderState: vi.fn(),
}));

const useBuilderStateMock = vi.mocked(useBuilderState);

function state(overrides: {
  doc?: Partial<CharacterDoc> | null;
  dirty?: boolean;
  save?: () => Promise<boolean>;
  revert?: () => Promise<boolean>;
} = {}) {
  const { doc = { id: "doc-1" }, dirty = true, save, revert } = overrides;
  return {
    character: { doc, dirty },
    saveCurrentCharacter: save ?? vi.fn(async () => true),
    revertCurrentCharacter: revert ?? vi.fn(async () => true),
  } as never;
}

describe("CharacterQuickActions", () => {
  beforeEach(() => {
    useBuilderStateMock.mockReset();
  });

  it("hides when no character is loaded", () => {
    useBuilderStateMock.mockReturnValue(state({ doc: null }));

    render(<CharacterQuickActions />);

    expect(
      screen.queryByRole("group", { name: "Unsaved changes" }),
    ).not.toBeInTheDocument();
  });

  it("hides when the document has no unsaved changes", () => {
    useBuilderStateMock.mockReturnValue(state({ dirty: false }));

    render(<CharacterQuickActions />);

    expect(
      screen.queryByRole("group", { name: "Unsaved changes" }),
    ).not.toBeInTheDocument();
  });

  it("saves and reverts from the header group", async () => {
    const save = vi.fn(async () => true);
    const revert = vi.fn(async () => true);
    useBuilderStateMock.mockReturnValue(state({ save, revert }));

    render(<CharacterQuickActions />);

    const group = screen.getByRole("group", { name: "Unsaved changes" });
    expect(group).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Revert" })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(save).toHaveBeenCalledTimes(1);
    expect(screen.getByRole("button", { name: "Saving…" })).toBeDisabled();

    await waitFor(() =>
      expect(screen.getByRole("button", { name: "Save" })).toBeEnabled(),
    );
    fireEvent.click(screen.getByRole("button", { name: "Revert" }));
    expect(revert).toHaveBeenCalledTimes(1);
  });
});
