import {
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { CharacterSummary, CharacterRecord } from "../../db";
import type { CharacterDoc, Catalog } from "../../lib/types";
import catalogJson from "../../../fixtures/catalog.json";

const mocks = vi.hoisted(() => ({
  state: null as Record<string, unknown> | null,
}));

vi.mock("../builder-state", () => ({
  useBuilderState: () => mocks.state,
}));

vi.mock("../../db", () => ({
  listCharacters: vi.fn(),
  saveCharacter: vi.fn(),
  saveDraft: vi.fn(),
}));

vi.mock("../../components/toast/toast", () => ({
  showToast: vi.fn(),
}));

vi.mock("../../features/character/create", async (importOriginal) => {
  const actual =
    await importOriginal<typeof import("../../features/character/create")>();
  return {
    ...actual,
    CharacterCreate: () => null,
  };
});

vi.mock("../../features/character/import", async (importOriginal) => {
  const actual =
    await importOriginal<typeof import("../../features/character/import")>();
  return {
    ...actual,
    CharacterImport: () => null,
  };
});

vi.mock("../../features/character/saved", () => ({
  SavedCharacters: () => null,
  endgamifySaved: vi.fn(),
  resetSavedToVault: vi.fn(),
}));

import { listCharacters, saveCharacter, saveDraft } from "../../db";
import { CharacterScreen } from "./character";

const listCharactersMock = vi.mocked(listCharacters);
const saveCharacterMock = vi.mocked(saveCharacter);
const saveDraftMock = vi.mocked(saveDraft);

function makeDoc(overrides: Partial<CharacterDoc> = {}): CharacterDoc {
  return {
    schema: 1,
    id: "character-1",
    name: "Aeryn",
    origin: "new",
    identity: {
      race: "Cornac",
      subrace: "Cornac",
      class: "Adventurer",
      subclass: "Adventurer",
      sex: "Female",
    },
    campaign: {
      world: "Maj'Eyal",
      difficulty: "Insane",
      permadeath: "Roguelike",
    },
    level: 10,
    base: {
      stats: {},
      inc_stats: {},
      talents: {},
      talents_types: {},
      permanent_items: [],
    },
    ops: [],
    overrides: {
      derived: {},
      effective_levels: {},
      mastery: {},
    },
    pools: {
      mode: "computed",
      manual: {},
    },
    toggles: {
      adept: false,
      adept_passive_fix: true,
      antimagic: false,
      antimagic_adept: false,
      christmas: false,
      writhing_ring: false,
      heart: "none",
      elixir_focus: false,
      elixir_foundations: false,
      elixir_brawn: false,
      elixir_stoneskin: false,
      elixir_fox: false,
      elixir_avoidance: false,
      elixir_precision: false,
      elixir_mysticism: false,
      elixir_savior: false,
      elixir_mastery: false,
      elixir_explosive_force: false,
      elixir_serendipity: false,
    },
    meta: {
      createdAt: "2026-12-10T00:00:00.000Z",
      updatedAt: "2026-12-10T00:00:00.000Z",
      engineVersion: "1.7.6",
      dlcs: [],
    },
    ...overrides,
  };
}

function summaryFor(doc: CharacterDoc): CharacterSummary {
  return {
    schema: doc.schema,
    id: doc.id,
    name: doc.name,
    origin: doc.origin,
    level: doc.level,
    createdAt: doc.meta.createdAt,
    updatedAt: doc.meta.updatedAt,
  };
}

function recordFor(doc: CharacterDoc): CharacterRecord {
  return {
    ...summaryFor(doc),
    engineVersion: doc.meta.engineVersion,
    doc,
  };
}

function installState(
  doc: CharacterDoc | null,
  dirty: boolean,
  catalog: Catalog | null = null,
) {
  const character = {
    mode: doc ? "character" : "preset",
    preset: "early",
    presetAdept: false,
    doc,
    dirty,
    docHash: null,
    transitionNotice: null,
    lastOpIndex: null,
    seedOpCount: 0,
  };
  const markSaved = vi.fn(() => {
    character.dirty = false;
  });
  const applyPermanentAction = vi.fn();

  mocks.state = {
    catalog,
    catalogState: { loading: false, error: null },
    character,
    characterStore: {
      importDoc: vi.fn(),
      load: vi.fn(),
      markSaved,
      applyPermanentAction,
    },
    preset: "early",
    startPreset: vi.fn(),
    snapshot: null,
    snapshotState: { loading: false, error: null },
    snapshotStale: false,
    backendStatus: "up",
  };

  return { character, markSaved, applyPermanentAction };
}

beforeEach(() => {
  mocks.state = null;
  listCharactersMock.mockReset();
  saveCharacterMock.mockReset();
  saveDraftMock.mockReset();
  saveDraftMock.mockResolvedValue({} as never);
});

afterEach(() => {
  vi.clearAllMocks();
});

describe("Character save pill", () => {
  it("shows the unsaved state when no saved record exists", async () => {
    const doc = makeDoc();
    listCharactersMock.mockResolvedValue([]);
    installState(doc, true);

    render(<CharacterScreen />);

    const pill = await screen.findByRole("button", {
      name: "Save character",
    });
    expect(pill).toHaveAttribute("data-save-state", "unsaved");
    expect(pill).toBeEnabled();
    expect(document.querySelector(".character-screen .screen__header")).toBeNull();
  });

  it("shows the dirty state for an existing record with unsaved edits", async () => {
    const doc = makeDoc();
    listCharactersMock.mockResolvedValue([summaryFor(doc)]);
    installState(doc, true);

    render(<CharacterScreen />);

    const pill = await screen.findByRole("button", { name: "Save changes" });
    expect(pill).toHaveAttribute("data-save-state", "dirty");
    expect(pill).toBeEnabled();
  });

  it("shows a disabled saved state and keeps it beside the vault link", async () => {
    const doc = makeDoc({
      origin: "vault",
      vault: {
        url: "https://te4.org/characters/123/tome/Aeryn",
        raw_label: "Aeryn the Cornac",
        game_version: "1.7.6",
        addons: [],
        imported_at: "2026-12-10T00:00:00.000Z",
      },
    });
    listCharactersMock.mockResolvedValue([summaryFor(doc)]);
    installState(doc, false);

    render(<CharacterScreen />);

    const pill = await screen.findByRole("button", { name: "Saved" });
    const vaultLink = screen.getByRole("link", {
      name: "Go to vault for Aeryn",
    });
    expect(pill).toHaveAttribute("data-save-state", "saved");
    expect(pill).toBeDisabled();
    expect(pill).toHaveAttribute("aria-disabled", "true");
    expect(vaultLink.nextElementSibling).toBe(pill);
  });

  it("transitions to saved after a successful save", async () => {
    const doc = makeDoc();
    const rows: CharacterSummary[] = [];
    listCharactersMock.mockImplementation(async () => [...rows]);
    saveCharacterMock.mockImplementation(async () => {
      rows.push(summaryFor(doc));
      return recordFor(doc);
    });
    const { markSaved } = installState(doc, true);

    render(<CharacterScreen />);

    fireEvent.click(
      await screen.findByRole("button", { name: "Save character" }),
    );

    expect(saveCharacterMock).toHaveBeenCalledWith(doc);
    await waitFor(() => expect(markSaved).toHaveBeenCalledTimes(1));
    const saved = await screen.findByRole("button", { name: "Saved" });
    expect(saved).toHaveAttribute("data-save-state", "saved");
    expect(saved).toBeDisabled();
  });

  it("keeps long names in the identity column with the save action in its own slot", async () => {
    const longName =
      "Aeryn the Unreasonably Long-Named Cornac Adventurer of Maj'Eyal";
    const doc = makeDoc({ name: longName });
    listCharactersMock.mockResolvedValue([]);
    installState(doc, true);

    render(<CharacterScreen />);

    const current = document.querySelector(".character-screen__current");
    const identity = document.querySelector(".character-screen__identity");
    const actions = document.querySelector(".character-screen__actions");

    expect(current).not.toBeNull();
    expect(identity).not.toBeNull();
    expect(actions).not.toBeNull();
    expect(identity?.parentElement).toBe(current);
    expect(actions?.parentElement).toBe(current);
    expect(identity?.nextElementSibling).toBe(actions);
    expect(identity).toHaveTextContent(longName);
    expect(
      within(actions as HTMLElement).getByRole("button", {
        name: "Save character",
      }),
    ).toBeInTheDocument();
  });

  it("opens permanent actions from the Character action row and applies one", async () => {
    const doc = makeDoc();
    listCharactersMock.mockResolvedValue([]);
    const { applyPermanentAction } = installState(
      doc,
      true,
      catalogJson as unknown as Catalog,
    );

    render(<CharacterScreen />);

    const actions = document.querySelector(
      ".character-screen__actions",
    ) as HTMLElement;
    fireEvent.click(
      within(actions).getByRole("button", { name: "Permanent actions" }),
    );

    fireEvent.click(await screen.findByTestId("permanent-action-heart"));

    await waitFor(() => {
      expect(saveDraftMock).toHaveBeenCalledWith(doc);
      expect(applyPermanentAction).toHaveBeenCalledWith("heart", undefined);
    });
    await waitFor(() => {
      expect(screen.queryByTestId("permanent-action-heart")).toBeNull();
    });
  });

  it("hides permanent actions when no catalog is loaded", async () => {
    const doc = makeDoc();
    listCharactersMock.mockResolvedValue([]);
    installState(doc, true);

    render(<CharacterScreen />);

    await screen.findByRole("button", { name: "Save character" });
    expect(
      screen.queryByRole("button", { name: "Permanent actions" }),
    ).not.toBeInTheDocument();
  });
});
