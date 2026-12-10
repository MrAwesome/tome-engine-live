import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import catalogJson from "../../../fixtures/catalog.json";
import type { Catalog, CharacterDoc } from "../../lib/types";

const mocks = vi.hoisted(() => ({
  state: null as Record<string, unknown> | null,
}));

vi.mock("../builder-state", () => ({
  useBuilderState: () => mocks.state,
}));

vi.mock("../../features/prodigies", () => ({
  ProdigiesPanel: () => <div data-testid="prodigies-panel" />,
}));

import { ProdigiesScreen } from "./prodigies";

function makeDoc(): CharacterDoc {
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
    level: 12,
    base: {
      stats: {},
      inc_stats: {},
      talents: {},
      talents_types: {},
      permanent_items: [],
    },
    ops: [],
    overrides: { derived: {}, effective_levels: {}, mastery: {} },
    pools: { mode: "computed", manual: {} },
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
  };
}

beforeEach(() => {
  mocks.state = {
    catalog: catalogJson as unknown as Catalog,
    catalogState: { loading: false, error: null },
    character: { doc: makeDoc(), dirty: false },
    characterStore: { append: vi.fn() },
    snapshot: null,
    snapshotState: { loading: false, error: null },
  };
});

describe("Prodigies screen", () => {
  it("renders the prodigy panel without the permanent-actions header button", () => {
    render(<ProdigiesScreen />);

    expect(screen.getByTestId("prodigies-panel")).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Permanent actions" }),
    ).not.toBeInTheDocument();
    expect(document.querySelector(".screen__header")).toBeNull();
  });
});
