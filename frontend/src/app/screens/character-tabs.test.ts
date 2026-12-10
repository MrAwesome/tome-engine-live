import { act, fireEvent, render, screen } from "@testing-library/react";
import { createElement } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { CharacterDoc } from "../../lib/types";
import { CHARACTER_TABS, DEFAULT_CHARACTER_TAB, isCharacterTabId } from "./character-tabs";

const screenMocks = vi.hoisted(() => ({
  state: null as Record<string, unknown> | null,
  importProps: null as
    | null
    | {
        onImport?: (doc: unknown, source: unknown) => unknown;
      },
  saveCharacter: vi.fn(),
  showToast: vi.fn(),
  importDoc: vi.fn(),
  markSaved: vi.fn(),
  load: vi.fn(),
}));

vi.mock("../builder-state", () => ({
  useBuilderState: () => screenMocks.state,
}));

vi.mock("../../db", () => ({
  saveCharacter: screenMocks.saveCharacter,
}));

vi.mock("../../components/toast/toast", () => ({
  showToast: screenMocks.showToast,
}));

vi.mock("../../features/character/create", async (importOriginal) => {
  const actual =
    await importOriginal<
      typeof import("../../features/character/create")
    >();
  return {
    ...actual,
    CharacterCreate: () => null,
  };
});

vi.mock("../../features/character/import", async (importOriginal) => {
  const actual =
    await importOriginal<
      typeof import("../../features/character/import")
    >();
  return {
    ...actual,
    CharacterImport: (props: {
      onImport?: (doc: unknown, source: unknown) => unknown;
    }) => {
      screenMocks.importProps = props;
      return null;
    },
  };
});

vi.mock("../../features/character/saved", () => ({
  SavedCharacters: () => null,
  endgamifySaved: vi.fn(),
  resetSavedToVault: vi.fn(),
}));

import { CharacterScreen } from "./character";

function makeBuilderState(overrides: Record<string, unknown> = {}) {
  const state = {
    catalog: null,
    catalogState: { loading: false, error: null },
    character: {
      mode: "preset",
      preset: "early",
      presetAdept: false,
      doc: null,
      dirty: false,
    },
    characterStore: {
      importDoc: screenMocks.importDoc,
      markSaved: screenMocks.markSaved,
      load: screenMocks.load,
    },
    preset: "early",
    startPreset: vi.fn(),
    snapshot: null,
    snapshotState: { loading: false, error: null },
    snapshotStale: false,
    ...overrides,
  };
  screenMocks.state = state;
  return state;
}

function importedHandler(): (doc: unknown, source: unknown) => unknown {
  const handler = screenMocks.importProps?.onImport;
  if (!handler) throw new Error("CharacterImport did not receive onImport");
  return handler;
}

function makeDoc(id: string, name: string): CharacterDoc {
  return {
    id,
    name,
    level: 1,
    origin: "new",
    identity: { subrace: "Cornac", subclass: "Bulwark" },
  } as unknown as CharacterDoc;
}

describe("character tabs", () => {
  it("defaults to Import", () => {
    expect(DEFAULT_CHARACTER_TAB).toBe("import");
    expect(CHARACTER_TABS.map((tab) => tab.id)).toEqual([
      "create",
      "import",
      "saved",
    ]);
  });

  it("guards tab ids", () => {
    expect(isCharacterTabId("create")).toBe(true);
    expect(isCharacterTabId("saved")).toBe(true);
    expect(isCharacterTabId("current")).toBe(false);
    expect(isCharacterTabId(null)).toBe(false);
  });
});

describe("CharacterScreen tabs", () => {
  beforeEach(() => {
    window.localStorage.clear();
    vi.clearAllMocks();
    screenMocks.saveCharacter.mockResolvedValue(undefined);
    screenMocks.importProps = null;
    vi.spyOn(window, "scrollTo").mockImplementation(() => {});
    makeBuilderState();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("keeps each tab's aria-controls panel in the DOM", () => {
    render(createElement(CharacterScreen));

    for (const tab of screen.getAllByRole("tab")) {
      const panel = tab.getAttribute("aria-controls");
      expect(panel).toBeTruthy();
      expect(document.getElementById(panel ?? "")).not.toBeNull();
    }
  });

  it("opens Import on a first visit", () => {
    render(createElement(CharacterScreen));

    expect(screen.getByRole("tab", { name: "Import" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    expect(screen.getByRole("tab", { name: "Create" })).toHaveAttribute(
      "aria-selected",
      "false",
    );
  });

  it("ignores a stored tab and always opens Import", () => {
    window.localStorage.setItem("tome-builder.character-tab", "saved");
    render(createElement(CharacterScreen));

    expect(screen.getByRole("tab", { name: "Import" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    expect(screen.getByRole("tab", { name: "Saved" })).toHaveAttribute(
      "aria-selected",
      "false",
    );
  });

  it("shows an un-started preset through the shared identity header", () => {
    makeBuilderState({ preset: "late" });
    render(createElement(CharacterScreen));

    expect(
      screen.getByRole("heading", { name: "Late preset", level: 2 }),
    ).toBeInTheDocument();
    expect(screen.getByText("Level 50 · Cornac Adventurer")).toBeInTheDocument();

    const monogram = screen.getByRole("img", { name: "Late preset" });
    expect(monogram.tagName).toBe("SPAN");
    expect(monogram).toHaveTextContent("L");
  });

  it("starts an un-started preset and then shows the normal character header", () => {
    const startPreset = vi.fn();
    makeBuilderState({ preset: "late", startPreset });
    const { rerender } = render(createElement(CharacterScreen));

    fireEvent.click(
      screen.getByRole("button", { name: "Start from this preset" }),
    );
    expect(startPreset).toHaveBeenCalledTimes(1);

    const doc = { ...makeDoc("started", "Custom Character"), level: 1 };
    makeBuilderState({
      preset: "late",
      startPreset,
      character: {
        mode: "character",
        preset: "late",
        presetAdept: false,
        doc,
        dirty: true,
      },
    });
    rerender(createElement(CharacterScreen));

    expect(
      screen.getByRole("heading", { name: "Custom Character", level: 2 }),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Start from this preset" }),
    ).not.toBeInTheDocument();
  });

  it("shows a loaded document with its doll avatar and identity line", () => {
    const doc = {
      ...makeDoc("hero", "Aeryn"),
      level: 13,
      identity: {
        race: "Human",
        subrace: "Cornac",
        class: "Rogue",
        subclass: "",
        sex: "Male",
      },
    } as CharacterDoc;
    makeBuilderState({
      preset: "late",
      character: {
        mode: "character",
        preset: "late",
        presetAdept: false,
        doc,
        dirty: false,
      },
    });

    render(createElement(CharacterScreen));

    expect(
      screen.getByRole("heading", { name: "Aeryn", level: 2 }),
    ).toBeInTheDocument();
    expect(screen.getByText("Level 13 · Human Cornac Rogue")).toBeInTheDocument();

    const icon = screen.getByRole("img", { name: "Rogue" });
    expect(icon).toHaveClass("character-avatar");
    expect(
      icon.querySelector(".character-avatar__layer")?.getAttribute("src"),
    ).toMatch(/\/player\/human_male\/base_shadow_01\.png$/);
    expect(
      screen.queryByRole("button", { name: "Start from this preset" }),
    ).not.toBeInTheDocument();
  });

  it("links a loaded imported document to its vault in a new tab", () => {
    const vaultUrl = "https://te4.org/characters/369201/tome/example";
    const doc = {
      ...makeDoc("vault-hero", "Vault Hero"),
      origin: "vault",
      vault: {
        url: vaultUrl,
        raw_label: "Vault Hero",
        game_version: "1.7.6",
        addons: [],
        imported_at: "2026-01-01T00:00:00.000Z",
      },
    } as CharacterDoc;
    makeBuilderState({
      preset: "late",
      character: {
        mode: "character",
        preset: "late",
        presetAdept: false,
        doc,
        dirty: false,
      },
    });

    render(createElement(CharacterScreen));

    const link = screen.getByRole("link", {
      name: "Go to vault for Vault Hero",
    });
    expect(link).toHaveAttribute("href", vaultUrl);
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
  });

  it("omits the vault link for created documents that carry a vault URL", () => {
    const doc = {
      ...makeDoc("created-hero", "Created Hero"),
      vault: {
        url: "https://te4.org/characters/369201/tome/example",
        raw_label: "Created Hero",
        game_version: "1.7.6",
        addons: [],
        imported_at: "2026-01-01T00:00:00.000Z",
      },
    } as CharacterDoc;
    makeBuilderState({
      character: {
        mode: "character",
        preset: "early",
        presetAdept: false,
        doc,
        dirty: false,
      },
    });

    render(createElement(CharacterScreen));

    expect(
      screen.queryByRole("link", { name: /Go to vault/ }),
    ).not.toBeInTheDocument();
  });

  it("omits the vault link for invalid imported URLs", () => {
    const doc = {
      ...makeDoc("invalid-vault", "Untrusted Vault"),
      origin: "vault",
      vault: {
        url: "https://example.com/characters/369201/tome/example",
        raw_label: "Untrusted Vault",
        game_version: "1.7.6",
        addons: [],
        imported_at: "2026-01-01T00:00:00.000Z",
      },
    } as CharacterDoc;
    makeBuilderState({
      character: {
        mode: "character",
        preset: "early",
        presetAdept: false,
        doc,
        dirty: false,
      },
    });

    render(createElement(CharacterScreen));

    expect(
      screen.queryByRole("link", { name: /Go to vault/ }),
    ).not.toBeInTheDocument();
  });

  it("selects Import after a successful import", async () => {
    render(createElement(CharacterScreen));

    expect(
      screen.getByRole("tab", { name: "Import" }),
    ).toHaveAttribute("aria-selected", "true");

    fireEvent.click(screen.getByRole("tab", { name: "Create" }));
    expect(
      screen.getByRole("tab", { name: "Create" }),
    ).toHaveAttribute("aria-selected", "true");

    const doc = makeDoc("imported", "Imported");
    let decision: unknown;
    await act(async () => {
      decision = await importedHandler()(doc, {
        kind: "vault",
        url: "https://te4.org/characters/1",
      });
    });

    expect(decision).toBe(true);
    expect(
      screen.getByRole("tab", { name: "Import" }),
    ).toHaveAttribute("aria-selected", "true");
    expect(screenMocks.showToast).toHaveBeenCalledWith(
      "Vault character imported.",
      { tone: "success" },
    );
  });

  it("imports after confirming replacement of a dirty character", async () => {
    makeBuilderState({
      character: {
        mode: "character",
        preset: "early",
        presetAdept: false,
        doc: makeDoc("hero", "Aeryn"),
        dirty: true,
      },
    });
    render(createElement(CharacterScreen));

    let decision: Promise<boolean> | undefined;
    act(() => {
      decision = importedHandler()(
        makeDoc("imported", "Imported"),
        { kind: "vault", url: "https://te4.org/characters/1" },
      ) as Promise<boolean>;
    });

    expect(
      screen.getByRole("dialog", { name: "Replace current character?" }),
    ).toBeInTheDocument();

    await act(async () => {
      fireEvent.click(
        screen.getByRole("button", { name: "Replace without saving" }),
      );
    });

    await expect(decision).resolves.toBe(true);
    expect(screenMocks.importDoc).toHaveBeenCalledTimes(1);
  });

  it("aborts the replacement when saving from the prompt fails", async () => {
    makeBuilderState({
      character: {
        mode: "character",
        preset: "early",
        presetAdept: false,
        doc: makeDoc("hero", "Aeryn"),
        dirty: true,
      },
    });
    render(createElement(CharacterScreen));

    let decision: Promise<boolean> | undefined;
    act(() => {
      decision = importedHandler()(
        makeDoc("imported", "Imported"),
        { kind: "vault", url: "https://te4.org/characters/1" },
      ) as Promise<boolean>;
    });

    expect(screen.getByRole("dialog")).toBeInTheDocument();

    screenMocks.saveCharacter.mockRejectedValueOnce(new Error("disk full"));
    await act(async () => {
      fireEvent.click(
        screen.getByRole("button", { name: "Save and continue" }),
      );
    });

    expect(screen.getByRole("alert")).toHaveTextContent("disk full");
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(screenMocks.importDoc).not.toHaveBeenCalled();
    expect(screenMocks.markSaved).not.toHaveBeenCalled();

    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    });
    await expect(decision).resolves.toBe(false);
    expect(screenMocks.importDoc).not.toHaveBeenCalled();
  });
});
