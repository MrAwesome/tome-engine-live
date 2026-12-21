import { act, renderHook, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import type { CharacterDoc } from "../../lib/types";
import {
  shouldConfirmReplace,
  useReplaceCharacterPrompt,
  type ReplaceCharacterTarget,
} from "./replace-character";

const dirtyDoc = { id: "hero", name: "Aeryn" } as CharacterDoc;

function target(overrides: Partial<ReplaceCharacterTarget> = {}): ReplaceCharacterTarget {
  return { doc: dirtyDoc, dirty: true, mode: "character", ...overrides };
}

describe("shouldConfirmReplace", () => {
  it("only prompts for a dirty, open character outside preset mode", () => {
    expect(shouldConfirmReplace({ doc: null, dirty: false, mode: "preset" })).toBe(
      false,
    );
    expect(shouldConfirmReplace(target({ dirty: false }))).toBe(false);
    expect(shouldConfirmReplace(target({ mode: "preset" }))).toBe(false);
    expect(shouldConfirmReplace(target({ doc: null, dirty: true }))).toBe(false);
    expect(shouldConfirmReplace(target())).toBe(true);
  });

  it("does not prompt when the target is the already-loaded document", () => {
    expect(shouldConfirmReplace(target({ targetId: "hero" }))).toBe(false);
    expect(shouldConfirmReplace(target({ targetId: "other-hero" }))).toBe(true);
    expect(shouldConfirmReplace(target({ targetId: null }))).toBe(true);
    expect(shouldConfirmReplace(target())).toBe(true);
  });
});

describe("useReplaceCharacterPrompt", () => {
  it("resolves true without opening for a clean replacement", async () => {
    const { result } = renderHook(() => useReplaceCharacterPrompt());

    let decision = false;
    await act(async () => {
      decision = await result.current.requestReplace(
        target({ doc: null, dirty: false, mode: "preset" }),
      );
    });

    expect(decision).toBe(true);
    expect(result.current.open).toBe(false);
  });

  it("resolves true without opening for a dirty preset", async () => {
    const { result } = renderHook(() => useReplaceCharacterPrompt());

    let decision = false;
    await act(async () => {
      decision = await result.current.requestReplace(
        target({ mode: "preset" }),
      );
    });

    expect(decision).toBe(true);
    expect(result.current.open).toBe(false);
  });

  it("opens for unsaved changes and applies when confirmed", async () => {
    const { result } = renderHook(() => useReplaceCharacterPrompt());

    let decision: Promise<boolean> | undefined;
    act(() => {
      decision = result.current.requestReplace(target());
    });

    expect(result.current.open).toBe(true);
    expect(result.current.characterName).toBe("Aeryn");

    act(() => result.current.confirm());

    await expect(decision).resolves.toBe(true);
    await waitFor(() => expect(result.current.open).toBe(false));
  });

  it("resolves false and keeps the character when cancelled", async () => {
    const { result } = renderHook(() => useReplaceCharacterPrompt());

    let decision: Promise<boolean> | undefined;
    act(() => {
      decision = result.current.requestReplace(target());
    });
    act(() => result.current.cancel());

    await expect(decision).resolves.toBe(false);
    await waitFor(() => expect(result.current.open).toBe(false));
  });

  it("falls back to an unnamed label and reuses a pending request", async () => {
    const { result } = renderHook(() => useReplaceCharacterPrompt());
    const unnamed = target({
      doc: { id: "unnamed", name: "  " } as CharacterDoc,
    });

    let first: Promise<boolean> | undefined;
    let second: Promise<boolean> | undefined;
    act(() => {
      first = result.current.requestReplace(unnamed);
      second = result.current.requestReplace(unnamed);
    });

    expect(result.current.characterName).toBe("Unnamed character");
    expect(second).toBe(first);

    act(() => result.current.confirm());
    await expect(first).resolves.toBe(true);
    await expect(second).resolves.toBe(true);
  });

  it("resolves false if the screen unmounts while the prompt is open", async () => {
    const { result, unmount } = renderHook(() => useReplaceCharacterPrompt());

    let decision: Promise<boolean> | undefined;
    act(() => {
      decision = result.current.requestReplace(target());
    });
    unmount();

    await expect(decision).resolves.toBe(false);
  });
});
