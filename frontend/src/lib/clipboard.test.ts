import { afterEach, describe, expect, it, vi } from "vitest";

import { copyText } from "./clipboard";

const originalClipboard = navigator.clipboard;

function setClipboard(value: Clipboard | undefined) {
  Object.defineProperty(navigator, "clipboard", {
    configurable: true,
    value,
  });
}

function setExecCommand(value: ((command: string) => boolean) | undefined) {
  Object.defineProperty(document, "execCommand", {
    configurable: true,
    value,
  });
}

afterEach(() => {
  setClipboard(originalClipboard);
  setExecCommand(undefined);
  vi.restoreAllMocks();
});

describe("copyText", () => {
  it("uses navigator.clipboard when available", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    setClipboard({ writeText } as unknown as Clipboard);

    await expect(copyText("https://example.test/#/talent/T_FIRE")).resolves.toEqual(
      { ok: true, method: "clipboard" },
    );
    expect(writeText).toHaveBeenCalledWith("https://example.test/#/talent/T_FIRE");
  });

  it("falls back to a hidden textarea when clipboard rejects", async () => {
    setClipboard({
      writeText: vi.fn().mockRejectedValue(new Error("denied")),
    } as unknown as Clipboard);
    const execCommand = vi.fn().mockReturnValue(true);
    setExecCommand(execCommand);
    const append = vi.spyOn(document.body, "appendChild");

    await expect(copyText("#/talents/category/spell/fire")).resolves.toEqual({
      ok: true,
      method: "execCommand",
    });
    expect(execCommand).toHaveBeenCalledWith("copy");
    expect(append).toHaveBeenCalled();
    expect(document.querySelector("textarea[aria-hidden='true']")).toBeNull();
  });

  it("returns the text when both copy paths fail", async () => {
    setClipboard({
      writeText: vi.fn().mockRejectedValue(new Error("denied")),
    } as unknown as Clipboard);
    setExecCommand(vi.fn().mockReturnValue(false));

    await expect(copyText("#/search/category/spell/fire")).resolves.toEqual({
      ok: false,
      text: "#/search/category/spell/fire",
    });
  });

  it("returns the text when the legacy path throws", async () => {
    setClipboard(undefined);
    setExecCommand(() => {
      throw new Error("unsupported");
    });

    await expect(copyText("#/talent/T_FIRE")).resolves.toEqual({
      ok: false,
      text: "#/talent/T_FIRE",
    });
  });
});
