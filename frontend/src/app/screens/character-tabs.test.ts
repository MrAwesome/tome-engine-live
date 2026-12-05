import { act, fireEvent, render, screen } from "@testing-library/react";
import { createElement } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { CharacterDoc } from "../../lib/types";
import {
  CHARACTER_TAB_STORAGE_KEY,
  DEFAULT_CHARACTER_TAB,
  isCharacterTabId,
  readRememberedCharacterTab,
  rememberCharacterTab,
  type CharacterTabStorage,
} from "./character-tabs";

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

function memoryStorage(
  initial: Record<string, string> = {},
): CharacterTabStorage & { data: Map<string, string> } {
  const data = new Map(Object.entries(initial));
  return {
    data,
    getItem: (key) => data.get(key) ?? null,
    setItem: (key, value) => {
      data.set(key, value);
    },
  };
}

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
  it("uses the card's storage key", () => {
    expect(CHARACTER_TAB_STORAGE_KEY).toBe("tome-builder.character-tab");
  });

  it("defaults to Import without storage or a stored value", () => {
    expect(DEFAULT_CHARACTER_TAB).toBe("import");
    expect(readRememberedCharacterTab(null)).toBe(DEFAULT_CHARACTER_TAB);
    expect(readRememberedCharacterTab(memoryStorage())).toBe("import");
  });

  it("reads every valid tab", () => {
    expect(
      readRememberedCharacterTab(
        memoryStorage({ [CHARACTER_TAB_STORAGE_KEY]: "create" }),
      ),
    ).toBe("create");
    expect(
      readRememberedCharacterTab(
        memoryStorage({ [CHARACTER_TAB_STORAGE_KEY]: "import" }),
      ),
    ).toBe("import");
    expect(
      readRememberedCharacterTab(
        memoryStorage({ [CHARACTER_TAB_STORAGE_KEY]: "saved" }),
      ),
    ).toBe("saved");
  });

  it("falls back for unknown or malformed values", () => {
    const storage = memoryStorage({ [CHARACTER_TAB_STORAGE_KEY]: "advanced" });
    expect(readRememberedCharacterTab(storage)).toBe("import");
    expect(readRememberedCharacterTab(storage, "saved")).toBe("saved");
  });

  it("remembers the selected tab", () => {
    const storage = memoryStorage();
    rememberCharacterTab("saved", storage);
    expect(storage.data.get(CHARACTER_TAB_STORAGE_KEY)).toBe("saved");
    expect(readRememberedCharacterTab(storage)).toBe("saved");
  });

  it("ignores storage failures", () => {
    const readFailure: CharacterTabStorage = {
      getItem: vi.fn(() => {
        throw new Error("private mode");
      }),
      setItem: vi.fn(),
    };
    expect(readRememberedCharacterTab(readFailure)).toBe("import");

    const writeFailure: CharacterTabStorage = {
      getItem: vi.fn(() => null),
      setItem: vi.fn(() => {
        throw new Error("quota");
      }),
    };
    expect(() => rememberCharacterTab("import", writeFailure)).not.toThrow();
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

  it("keeps an explicit remembered tab on a normal visit", () => {
    window.localStorage.setItem(CHARACTER_TAB_STORAGE_KEY, "saved");
    render(createElement(CharacterScreen));

    expect(screen.getByRole("tab", { name: "Saved" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    expect(screen.getByRole("tab", { name: "Import" })).toHaveAttribute(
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

  it("shows a loaded document with its class icon and identity line", () => {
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
    expect(icon.tagName).toBe("IMG");
    expect(icon.getAttribute("src")).toMatch(/\/rogue_128_bg\.png$/);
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

  it("switches to Create after a successful import", async () => {
    window.localStorage.setItem(CHARACTER_TAB_STORAGE_KEY, "import");
    render(createElement(CharacterScreen));

    expect(
      screen.getByRole("tab", { name: "Import" }),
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
      screen.getByRole("tab", { name: "Create" }),
    ).toHaveAttribute("aria-selected", "true");
    expect(window.localStorage.getItem(CHARACTER_TAB_STORAGE_KEY)).toBe(
      "create",
    );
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
    expect(window.localStorage.getItem(CHARACTER_TAB_STORAGE_KEY)).toBe(
      "create",
    );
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
