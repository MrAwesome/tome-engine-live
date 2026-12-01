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

vi.mock("../../features/character/import", () => ({
  CharacterImport: (props: {
    onImport?: (doc: unknown, source: unknown) => unknown;
  }) => {
    screenMocks.importProps = props;
    return null;
  },
}));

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

  it("defaults to Create without storage or a stored value", () => {
    expect(readRememberedCharacterTab(null)).toBe(DEFAULT_CHARACTER_TAB);
    expect(readRememberedCharacterTab(memoryStorage())).toBe("create");
  });

  it("reads every valid tab", () => {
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
    expect(readRememberedCharacterTab(storage)).toBe("create");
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
    expect(readRememberedCharacterTab(readFailure)).toBe("create");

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
