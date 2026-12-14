import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import catalogJson from "../../../fixtures/catalog.json";
import snapshotJson from "../../../fixtures/snapshot-late.json";
import type { Catalog, CharacterDoc, Snapshot } from "../../lib/types";
import {
  ProdigiesPanel,
  type ProdigiesPanelProps,
} from "./prodigies-panel";

const catalog = catalogJson as unknown as Catalog;
const snapshot = snapshotJson as unknown as Snapshot;

function renderPanel(overrides: Partial<ProdigiesPanelProps> = {}) {
  const props: ProdigiesPanelProps = {
    catalog,
    snapshot,
    mode: "character",
    onOperation: vi.fn(),
    ...overrides,
  };
  return render(<ProdigiesPanel {...props} />);
}

function slotList() {
  return within(screen.getByRole("list", { name: "Prodigy slots" }));
}

function prodigyRow(name: string): HTMLElement {
  const heading = screen.getByRole("heading", { name, level: 4 });
  const row = heading.closest("li");
  if (!row) throw new Error(`No prodigy row for ${name}`);
  return row as HTMLElement;
}

function withSlots(
  slots: Partial<Snapshot["prodigies"]["slots"]>,
  extra: Partial<Snapshot["prodigies"]> = {},
): Snapshot {
  return {
    ...snapshot,
    prodigies: {
      ...snapshot.prodigies,
      ...extra,
      slots: { ...snapshot.prodigies.slots, ...slots },
    },
  };
}

describe("ProdigiesPanel", () => {
  it("shows point totals and slots from the snapshot", () => {
    renderPanel();

    expect(screen.getByRole("status")).toHaveTextContent(
      "2 prodigy points available",
    );
    expect(slotList().getByText(/Level 25 slot: unlocked/)).toBeInTheDocument();
    expect(slotList().getByText(/Level 42 slot: unlocked/)).toBeInTheDocument();
    expect(slotList().getByText(/Christmas slot: locked/)).toBeInTheDocument();
    expect(
      slotList().getByText(/Writhing Ring slot: separate slot · off/),
    ).toBeInTheDocument();

    // Catalog list is grouped by the prodigy category.
    expect(screen.getByRole("heading", { name: "cunning", level: 3 })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "magic", level: 3 })).toBeInTheDocument();
  });

  it("pluralises group counts as prodigies", () => {
    renderPanel();

    const magic = screen
      .getByRole("heading", { name: "magic", level: 3 })
      .closest(".prodigies__group");
    expect(magic).not.toBeNull();
    expect(within(magic as HTMLElement).getByText("13 prodigies")).toBeInTheDocument();
    expect(screen.queryByText(/prodigys/)).not.toBeInTheDocument();
  });

  it("adds the Christmas point without changing the snapshot spend", () => {
    renderPanel({ snapshot: withSlots({ christmas: true }) });

    expect(screen.getByRole("status")).toHaveTextContent(
      "3 prodigy points available",
    );
    expect(
      slotList().getByText(/Christmas slot: \+1 point unlocked/),
    ).toBeInTheDocument();
  });

  it("keeps the Writhing Ring slot independent from paid points", () => {
    renderPanel({
      snapshot: withSlots(
        { ring: true },
        { ringGranted: "T_ADEPT", known: ["T_ADEPT"] },
      ),
    });

    expect(screen.getByRole("status")).toHaveTextContent(
      "2 prodigy points available",
    );
    expect(
      slotList().getByText(/Writhing Ring slot: separate slot · Adept/),
    ).toBeInTheDocument();
    expect(within(prodigyRow("Adept")).getByText("Writhing Ring")).toBeInTheDocument();
  });

  it("learns normal prodigies and forgets Adept with character ops", () => {
    const onOperation = vi.fn();
    renderPanel({ onOperation });

    const fallen = prodigyRow("Fallen (Class Evolution)");
    // The ordinary one-point cost is implied, so no badge is rendered.
    expect(within(fallen).queryByText("1 prodigy point")).not.toBeInTheDocument();
    fireEvent.click(
      within(fallen).getByRole("button", { name: "Learn Fallen (Class Evolution)" }),
    );
    expect(onOperation).toHaveBeenCalledWith({
      op: "learn_talent",
      id: "T_FALLEN",
      level: 1,
    });

    const adept = prodigyRow("Adept");
    expect(within(adept).queryByText("Normal prodigy")).not.toBeInTheDocument();
    fireEvent.click(within(adept).getByRole("button", { name: "Forget Adept" }));
    expect(onOperation).toHaveBeenCalledWith({
      op: "unlearn_talent",
      id: "T_ADEPT",
    });
  });

  it("charges no point for Adept in preset mode and disables edits", () => {
    renderPanel({ mode: "preset" });

    const adept = prodigyRow("Adept");
    expect(within(adept).getByText("Included in preset")).toBeInTheDocument();
    expect(within(adept).getByRole("button", { name: "Forget Adept" })).toBeDisabled();
    expect(
      screen.getByText(/Preset characters are read-only/),
    ).toBeInTheDocument();
    expect(screen.getByText(/Start this preset to learn or forget/)).toBeInTheDocument();
  });

  it("allows non-Adept prodigies when the point estimate is zero", () => {
    renderPanel({
      snapshot: withSlots(
        { level25: false, level42: false },
        { known: [], points: 0 },
      ),
    });

    const fallen = prodigyRow("Fallen (Class Evolution)");
    const learn = within(fallen).getByRole("button", {
      name: "Learn Fallen (Class Evolution)",
    });
    expect(learn).toBeEnabled();
    expect(learn).not.toHaveAttribute("title");
    expect(
      screen.queryByText("Not enough prodigy points."),
    ).not.toBeInTheDocument();
  });

  it("allows Adept without a prodigy point", () => {
    const onOperation = vi.fn();
    renderPanel({
      snapshot: withSlots(
        { level25: false, level42: false },
        { known: [], points: 0 },
      ),
      onOperation,
    });

    const learn = within(prodigyRow("Adept")).getByRole("button", {
      name: "Learn Adept",
    });
    expect(learn).toBeEnabled();
    fireEvent.click(learn);
    expect(onOperation).toHaveBeenCalledWith({
      op: "learn_talent",
      id: "T_ADEPT",
      level: 1,
    });
  });

  it("links granted talents and categories", () => {
    const onSelectTalent = vi.fn();
    const onSelectCategory = vi.fn();
    renderPanel({ onSelectTalent, onSelectCategory });

    const fallen = prodigyRow("Fallen (Class Evolution)");
    fireEvent.click(within(fallen).getByRole("button", { name: "Dirge Acolyte" }));
    expect(onSelectTalent).toHaveBeenCalledWith("T_DIRGE_ACOLYTE");

    fireEvent.click(within(fallen).getByRole("button", { name: "Dark Sun" }));
    expect(onSelectCategory).toHaveBeenCalledWith("celestial/dark-sun");
  });

  it("estimates points from a document when no snapshot is loaded", () => {
    const doc = {
      schema: 1,
      id: "estimate",
      name: "Estimate",
      origin: "new",
      identity: {
        race: "Human",
        subrace: "Cornac",
        class: "Bulwark",
        subclass: "Bulwark",
        sex: "Male",
      },
      campaign: { world: "Maj'Eyal", difficulty: "Normal", permadeath: "Adventure" },
      level: 60,
      base: {
        stats: {},
        inc_stats: {},
        talents: { T_ADEPT: 1 },
        talents_types: {},
        permanent_items: [],
      },
      ops: [],
      overrides: { derived: {}, effective_levels: {}, mastery: {} },
      pools: { mode: "computed", manual: {} },
      toggles: {
        adept: true,
        adept_passive_fix: true,
        antimagic: false,
        antimagic_adept: false,
        christmas: true,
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
        createdAt: "2026-01-01T00:00:00.000Z",
        updatedAt: "2026-01-01T00:00:00.000Z",
        engineVersion: "tome-1.7.6",
        dlcs: [],
      },
    } as CharacterDoc;

    renderPanel({ snapshot: null, doc });

    expect(screen.getByRole("status")).toHaveTextContent(
      "2 prodigy points available (estimated)",
    );
    expect(
      slotList().getByText(/Christmas slot: \+1 point unlocked/),
    ).toBeInTheDocument();
  });
});
