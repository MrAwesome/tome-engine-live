import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { CharacterDoc } from "../lib/types";

const mocks = vi.hoisted(() => ({
  state: null as unknown,
  importProps: null as
    | null
    | {
        onImport?: (doc: CharacterDoc, source?: unknown) => unknown;
      },
  importDoc: vi.fn(),
  markSaved: vi.fn(),
  saveCharacter: vi.fn(),
  showToast: vi.fn(),
}));

vi.mock("./builder-state", () => ({
  useBuilderState: () => mocks.state,
}));

vi.mock("../features/character/import", () => ({
  CharacterImport: (props: {
    onImport?: (doc: CharacterDoc, source?: unknown) => unknown;
  }) => {
    mocks.importProps = props;
    return null;
  },
}));

vi.mock("../db", () => ({
  saveCharacter: mocks.saveCharacter,
}));

vi.mock("../components/toast/toast", () => ({
  showToast: mocks.showToast,
}));

import { ImportScreen } from "./router";

function makeDoc(id: string, name: string): CharacterDoc {
  return {
    id,
    name,
    level: 1,
    origin: "new",
    identity: { subrace: "Cornac", subclass: "Bulwark" },
  } as unknown as CharacterDoc;
}

function setLoadedCharacter(): void {
  mocks.state = {
    catalog: null,
    character: {
      mode: "character",
      preset: "early",
      presetAdept: false,
      doc: makeDoc("hero", "Aeryn"),
      dirty: true,
    },
    characterStore: {
      importDoc: mocks.importDoc,
      markSaved: mocks.markSaved,
    },
  };
}

function landingImport() {
  const onImport = mocks.importProps?.onImport;
  if (!onImport) throw new Error("ImportScreen did not render CharacterImport");
  return onImport;
}

beforeEach(() => {
  window.localStorage.clear();
  mocks.state = null;
  mocks.importProps = null;
  mocks.saveCharacter.mockResolvedValue(undefined);
  vi.clearAllMocks();
});

afterEach(() => {
  vi.restoreAllMocks();
});

describe("ImportScreen landing route", () => {
  it("uses the replace confirmation before loading a document", async () => {
    setLoadedCharacter();
    render(<ImportScreen />);

    const doc = makeDoc("imported", "Imported");
    let decision: Promise<boolean> | undefined;
    act(() => {
      decision = Promise.resolve(landingImport()(doc)) as Promise<boolean>;
    });

    expect(
      screen.getByRole("dialog", { name: "Replace current character?" }),
    ).toBeInTheDocument();
    expect(mocks.importDoc).not.toHaveBeenCalled();

    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    });

    await expect(decision).resolves.toBe(false);
    expect(mocks.importDoc).not.toHaveBeenCalled();

    let confirmed: Promise<boolean> | undefined;
    act(() => {
      confirmed = Promise.resolve(landingImport()(doc)) as Promise<boolean>;
    });

    await act(async () => {
      fireEvent.click(
        screen.getByRole("button", { name: "Replace without saving" }),
      );
    });

    await expect(confirmed).resolves.toBe(true);
    expect(mocks.importDoc).toHaveBeenCalledTimes(1);
    expect(window.location.hash).toBe("#/character");
  });
});
