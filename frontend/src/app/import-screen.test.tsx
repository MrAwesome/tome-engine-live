import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({
  state: null as Record<string, unknown> | null,
}));

vi.mock("./builder-state", () => ({
  useBuilderState: () => mocks.state,
}));

vi.mock("../db", () => ({
  saveCharacter: vi.fn(),
}));

vi.mock("../components/toast/toast", () => ({
  showToast: vi.fn(),
}));

vi.mock("../features/character/create", async (importOriginal) => {
  const actual =
    await importOriginal<typeof import("../features/character/create")>();
  return {
    ...actual,
    CharacterCreate: () => null,
  };
});

vi.mock("../features/character/import", () => ({
  CharacterImport: ({
    onImport,
  }: {
    onImport: (doc: { id: string }) => void;
  }) => (
    <button type="button" onClick={() => onImport({ id: "imported" })}>
      Import fixture
    </button>
  ),
  isVaultUrl: () => false,
}));

vi.mock("../features/character/saved", () => ({
  SavedCharacters: () => null,
  endgamifySaved: vi.fn(),
  resetSavedToVault: vi.fn(),
}));

import { DEFAULT_ROUTE, parseHash, routeFromHash, Router } from "./router";

function setBuilderState(): void {
  mocks.state = {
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
      importDoc: vi.fn(),
      markSaved: vi.fn(),
      load: vi.fn(),
    },
    preset: "early",
    startPreset: vi.fn(),
    snapshot: null,
    snapshotState: { loading: false, error: null },
    snapshotStale: false,
    backendStatus: "up",
    engineMismatch: false,
  };
}

beforeEach(() => {
  window.localStorage.clear();
  window.history.replaceState(null, "", "#/import");
  setBuilderState();
});

afterEach(() => {
  vi.clearAllMocks();
});

describe("legacy import entry point", () => {
  it("resolves to Character without leaving a top-level import route", () => {
    const location = parseHash("#/import");

    expect(DEFAULT_ROUTE).toBe("/search");
    expect(location.route.id).toBe("character");
    expect(location.path).toBe("/character");
    expect(location.segments).toEqual(["character"]);
    expect(routeFromHash("#/import").id).toBe("character");
  });

  it("redirects to Character and selects Import", async () => {
    window.localStorage.setItem("tome-builder.character-tab", "saved");

    render(<Router />);

    await waitFor(() => {
      expect(window.location.hash).toBe("#/character");
    });

    expect(screen.getByRole("tab", { name: "Import" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    expect(screen.getByRole("tab", { name: "Saved" })).toHaveAttribute(
      "aria-selected",
      "false",
    );
  });

  it("selects Import after a successful vault import", async () => {
    render(<Router />);

    await waitFor(() => {
      expect(window.location.hash).toBe("#/character");
    });

    fireEvent.click(screen.getByRole("tab", { name: "Create" }));
    expect(screen.getByRole("tab", { name: "Create" })).toHaveAttribute(
      "aria-selected",
      "true",
    );

    fireEvent.click(
      screen.getByRole("button", { name: "Import fixture", hidden: true }),
    );

    await waitFor(() => {
      expect(screen.getByRole("tab", { name: "Import" })).toHaveAttribute(
        "aria-selected",
        "true",
      );
    });
  });
});
