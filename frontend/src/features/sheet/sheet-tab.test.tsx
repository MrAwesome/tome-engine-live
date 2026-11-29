import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import snapshotJson from "../../../fixtures/snapshot-late.json";
import type { CharacterDoc, Snapshot } from "../../lib/types";
import { SheetTab, type SheetTabProps } from "./sheet-tab";
import { makeDoc } from "./test-doc";

const snapshot = snapshotJson as unknown as Snapshot;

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
    | "onOpenTalents"
  > = {
    onSetLevel: vi.fn(),
    onSetStat: vi.fn(),
    onSetPoolMode: vi.fn(),
    onSetDerivedOverride: vi.fn(),
    onClearDerivedOverride: vi.fn(),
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
  it("warns above the level soft cap and enforces the 1-100 hard bound", () => {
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
    expect(screen.getByText(/Soft-cap warnings:/)).toBeInTheDocument();

    fireEvent.change(strength, { target: { value: "120" } });
    fireEvent.blur(strength);
    expect(onSetStat).toHaveBeenCalledWith("str", 100, "stats");
  });
});
