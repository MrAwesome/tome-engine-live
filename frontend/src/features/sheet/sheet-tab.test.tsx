import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import catalogJson from "../../../fixtures/catalog.json";
import snapshotJson from "../../../fixtures/snapshot-late.json";
import { categoryHref, talentHref } from "../../app/router";
import type { Catalog, CharacterDoc, Snapshot } from "../../lib/types";
import { SheetTab, type SheetTabProps } from "./sheet-tab";
import { makeDoc } from "./test-doc";

const snapshot = snapshotJson as unknown as Snapshot;
const catalog = catalogJson as unknown as Catalog;

function snapshotWithDerived(
  derived: Record<string, unknown>,
): Snapshot {
  return {
    ...snapshot,
    context: { ...snapshot.context, derived },
  };
}

function renderSheet(
  doc: CharacterDoc,
  props: Partial<SheetTabProps> = {},
) {
  const callbacks: Pick<
    SheetTabProps,
    | "onSetLevel"
    | "onSetStat"
    | "onSetPoolMode"
    | "onSetDerivedOverride"
    | "onClearDerivedOverride"
    | "onSetPlayerOverride"
    | "onClearPlayerOverride"
    | "onOpenTalents"
  > = {
    onSetLevel: vi.fn(),
    onSetStat: vi.fn(),
    onSetPoolMode: vi.fn(),
    onSetDerivedOverride: vi.fn(),
    onClearDerivedOverride: vi.fn(),
    onSetPlayerOverride: vi.fn(),
    onClearPlayerOverride: vi.fn(),
    onOpenTalents: vi.fn(),
  };

  return render(
    <SheetTab doc={doc} snapshot={snapshot} {...callbacks} {...props} />,
  );
}

describe("SheetTab derived overrides", () => {
  it("commits a derived override, marks it, and resets it", () => {
    const onSetDerivedOverride = vi.fn<(id: string, value: number) => void>();
    const onClearDerivedOverride = vi.fn<(id: string) => void>();
    const doc = makeDoc();
    const view = renderSheet(doc, {
      initialTab: "attack",
      onSetDerivedOverride,
      onClearDerivedOverride,
    });

    const input = screen.getByRole("spinbutton", { name: "Physical power" });
    expect(input).toHaveValue(21);

    fireEvent.change(input, { target: { value: "25" } });
    fireEvent.blur(input);
    expect(onSetDerivedOverride).toHaveBeenCalledWith("physicalpower", 25);

    const overriddenDoc = makeDoc({
      overrides: { derived: { physicalpower: 25 }, effective_levels: {}, mastery: {} },
    });
    view.rerender(
      <SheetTab
        doc={overriddenDoc}
        snapshot={snapshot}
        initialTab="attack"
        onSetDerivedOverride={onSetDerivedOverride}
        onClearDerivedOverride={onClearDerivedOverride}
      />,
    );

    expect(
      screen.getByRole("spinbutton", { name: "Physical power" }),
    ).toHaveValue(25);
    expect(screen.getByText("Override")).toBeInTheDocument();
    expect(screen.getByText(/Computed value 21/)).toBeInTheDocument();

    fireEvent.click(
      screen.getByRole("button", { name: "Reset Physical power" }),
    );
    expect(onClearDerivedOverride).toHaveBeenCalledWith("physicalpower");
  });
});

describe("SheetTab player attributes", () => {
  it("shows the Attributes subtab and commits raw player overrides", () => {
    const onSetPlayerOverride = vi.fn<(id: string, value: number) => void>();
    const onClearPlayerOverride = vi.fn<(id: string) => void>();
    const view = renderSheet(makeDoc(), {
      initialTab: "attributes",
      onSetPlayerOverride,
      onClearPlayerOverride,
    });

    expect(screen.getByRole("tab", { name: "Attributes" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    expect(screen.getByRole("spinbutton", { name: "Life regen" })).toHaveValue(
      0.25,
    );
    expect(
      screen.getByRole("spinbutton", { name: "Global speed (%)" }),
    ).toHaveValue(100);

    const lifeRegen = screen.getByRole("spinbutton", { name: "Life regen" });
    fireEvent.change(lifeRegen, { target: { value: "1.5" } });
    fireEvent.blur(lifeRegen);
    expect(onSetPlayerOverride).toHaveBeenCalledWith("life_regen", 1.5);

    const globalSpeed = screen.getByRole("spinbutton", {
      name: "Global speed (%)",
    });
    fireEvent.change(globalSpeed, { target: { value: "150" } });
    fireEvent.blur(globalSpeed);
    expect(onSetPlayerOverride).toHaveBeenCalledWith("global_speed", 1.5);

    fireEvent.click(screen.getByText("Resource regeneration"));
    const manaRegen = screen.getByRole("spinbutton", { name: "Mana regen" });
    expect(manaRegen).toHaveValue(0.5);
    fireEvent.change(manaRegen, { target: { value: "2" } });
    fireEvent.blur(manaRegen);
    expect(onSetPlayerOverride).toHaveBeenCalledWith("mana_regen", 2);

    const overriddenDoc = makeDoc({
      overrides: {
        derived: {},
        effective_levels: {},
        mastery: {},
        player: { life_regen: 1.5, global_speed: 1.5 },
      },
    });
    view.rerender(
      <SheetTab
        doc={overriddenDoc}
        snapshot={snapshot}
        initialTab="attributes"
        onSetPlayerOverride={onSetPlayerOverride}
        onClearPlayerOverride={onClearPlayerOverride}
      />,
    );

    expect(screen.getAllByText("Override").length).toBeGreaterThan(0);
    expect(
      screen.getByRole("spinbutton", { name: "Global speed (%)" }),
    ).toHaveValue(150);
    fireEvent.click(
      screen.getByRole("button", { name: "Reset Life regen" }),
    );
    expect(onClearPlayerOverride).toHaveBeenCalledWith("life_regen");
  });
});

describe("SheetTab imported vault derived values", () => {
  const vaultDoc = makeDoc({
    vaultDerived: {
      anchor: {
        mindpower: 86,
        damage_increase: { FIRE: 21 },
        resists: { FIRE: 26 },
      },
      baseline: {
        mindpower: 53,
        damage_increase: { FIRE: 10 },
        resists: { FIRE: 5 },
      },
    },
  });

  it("labels a vault anchor and resets it through the derived callback", () => {
    const onClearDerivedOverride = vi.fn<(id: string) => void>();
    renderSheet(vaultDoc, {
      initialTab: "attack",
      snapshot: snapshotWithDerived({
        mindpower: 53,
        damage_increase: { FIRE: 10 },
      }),
      onClearDerivedOverride,
    });

    expect(
      screen.getByRole("spinbutton", { name: "Mind power" }),
    ).toHaveValue(86);
    expect(screen.getAllByText("From vault").length).toBeGreaterThan(0);

    fireEvent.click(screen.getByRole("button", { name: "Reset Mind power" }));
    expect(onClearDerivedOverride).toHaveBeenCalledWith("mindpower");
  });

  it("updates mindpower after a talent-level change", () => {
    const view = renderSheet(vaultDoc, {
      initialTab: "attack",
      snapshot: snapshotWithDerived({ mindpower: 53 }),
    });

    expect(screen.getByRole("spinbutton", { name: "Mind power" })).toHaveValue(
      86,
    );

    view.rerender(
      <SheetTab
        doc={vaultDoc}
        snapshot={snapshotWithDerived({ mindpower: 57 })}
        initialTab="attack"
      />,
    );

    expect(screen.getByRole("spinbutton", { name: "Mind power" })).toHaveValue(
      90,
    );
  });

  it("renders nested vault maps with their delta", () => {
    renderSheet(vaultDoc, {
      initialTab: "attack",
      snapshot: snapshotWithDerived({
        mindpower: 53,
        damage_increase: { FIRE: 13 },
      }),
    });

    expect(screen.getByText("24%")).toBeInTheDocument();
  });

  it("renders unknown instead of zero when derived data is absent", () => {
    renderSheet(makeDoc({ origin: "vault" }), {
      initialTab: "attack",
      snapshot: snapshotWithDerived({}),
    });

    const mindpower = screen.getByRole("spinbutton", { name: "Mind power" });
    expect(mindpower).toBeDisabled();
    expect(mindpower).toHaveAttribute("placeholder", "Unknown");
    expect(screen.getAllByText("Unknown").length).toBeGreaterThan(0);
    expect(screen.queryByText("0")).not.toBeInTheDocument();
  });
});

describe("SheetTab pool manual mode", () => {
  it("switches to manual values, bumps/edits them, and resets to computed", () => {
    const onSetPoolMode = vi.fn();
    const doc = makeDoc();
    const view = renderSheet(doc, { onSetPoolMode });

    const manualButton = screen.getByRole("button", { name: "Manual values" });
    expect(manualButton).toHaveAttribute("aria-pressed", "false");

    fireEvent.click(manualButton);
    expect(onSetPoolMode).toHaveBeenLastCalledWith("manual", {
      stats: 160,
      class: 63,
      generic: 44,
      category: 3,
      prodigy: 2,
    });

    const manualDoc = makeDoc({
      pools: {
        mode: "manual",
        manual: {
          stats: 160,
          class: 63,
          generic: 44,
          category: 3,
          prodigy: 2,
        },
      },
    });
    view.rerender(
      <SheetTab doc={manualDoc} snapshot={snapshot} onSetPoolMode={onSetPoolMode} />,
    );

    expect(
      screen.getByRole("button", { name: "Manual values" }),
    ).toHaveAttribute("aria-pressed", "true");

    const statsInput = screen.getByRole("spinbutton", {
      name: "Stat points remaining",
    });
    expect(statsInput).toBeEnabled();
    expect(statsInput).toHaveValue(160);

    fireEvent.click(
      screen.getByRole("button", { name: "Increase Stat points by 1" }),
    );
    expect(onSetPoolMode).toHaveBeenLastCalledWith(
      "manual",
      expect.objectContaining({ stats: 161 }),
    );

    fireEvent.change(statsInput, { target: { value: "-3" } });
    fireEvent.blur(statsInput);
    expect(onSetPoolMode).toHaveBeenLastCalledWith(
      "manual",
      expect.objectContaining({ stats: -3 }),
    );

    fireEvent.click(
      screen.getByRole("button", { name: "Reset pools to computed" }),
    );
    expect(onSetPoolMode).toHaveBeenLastCalledWith("computed");
  });
});

describe("SheetTab stats", () => {
  it("enforces the 1-100 hard bound above the old soft cap", () => {
    const onSetStat = vi.fn();
    const highSnapshot: Snapshot = {
      ...snapshot,
      context: {
        ...snapshot.context,
        player: {
          ...snapshot.context.player,
          stats: {
            ...(snapshot.context.player.stats as Record<string, number>),
            str: 95,
          },
        },
      },
    };

    render(
      <SheetTab
        doc={makeDoc()}
        snapshot={highSnapshot}
        onSetStat={onSetStat}
      />,
    );

    const strength = screen.getByRole("spinbutton", { name: "Strength" });
    expect(strength).toHaveValue(95);
    expect(screen.queryByText(/Soft-cap warnings:/)).not.toBeInTheDocument();

    fireEvent.change(strength, { target: { value: "120" } });
    fireEvent.blur(strength);
    expect(onSetStat).toHaveBeenCalledWith("str", 100, "stats");
  });

  it("shows imported fractional stats as integers", () => {
    const fractionalSnapshot: Snapshot = {
      ...snapshot,
      context: {
        ...snapshot.context,
        player: {
          ...snapshot.context.player,
          stats: {
            ...(snapshot.context.player.stats as Record<string, number>),
            dex: 67.545467261064,
          },
        },
      },
    };

    render(<SheetTab doc={makeDoc()} snapshot={fractionalSnapshot} />);

    const dexterity = screen.getByRole("spinbutton", { name: "Dexterity" });
    expect(dexterity).toHaveValue(67);
  });
});

describe("SheetTab known talent and category links", () => {
  it("links catalog names to Search and keeps raw/effective/mastery", () => {
    renderSheet(makeDoc(), { initialTab: "talents", catalog });

    const adept = screen.getByRole("link", { name: "Adept" });
    expect(adept).toHaveAttribute("href", talentHref("T_ADEPT"));
    expect(adept).toHaveAttribute("title", "T_ADEPT");
    const adeptRow = adept.closest("tr");
    expect(adeptRow).not.toBeNull();
    expect(within(adeptRow as HTMLElement).getByText("1")).toBeInTheDocument();
    expect(within(adeptRow as HTMLElement).getByText("2.5")).toBeInTheDocument();

    const fireDrake = screen.getByRole("link", { name: "fire drake aspect" });
    expect(fireDrake).toHaveAttribute(
      "href",
      categoryHref("wild-gift/fire-drake"),
    );
    expect(fireDrake).toHaveAttribute("title", "wild-gift/fire-drake");
    expect(fireDrake.closest("tr")).toHaveTextContent("×1.3");
  });

  it("falls back to ids when the catalog has no matching name", () => {
    const unnamedCatalog: Catalog = {
      ...catalog,
      talents: [],
      categories: [],
    };
    renderSheet(makeDoc(), {
      initialTab: "talents",
      catalog: unnamedCatalog,
    });

    const talent = screen.getByRole("link", { name: "T_ADEPT" });
    expect(talent).toHaveAttribute("href", talentHref("T_ADEPT"));
    expect(talent).toHaveAttribute("title", "T_ADEPT");

    const category = screen.getByRole("link", {
      name: "technique/combat-training",
    });
    expect(category).toHaveAttribute(
      "href",
      categoryHref("technique/combat-training"),
    );
    expect(category).toHaveAttribute("title", "technique/combat-training");
  });
});
