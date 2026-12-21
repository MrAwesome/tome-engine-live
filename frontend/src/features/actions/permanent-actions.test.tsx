import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import catalogJson from "../../../fixtures/catalog.json";
import type { Catalog, CharacterDoc } from "../../lib/types";
import { PermanentActionsDialog } from "./permanent-actions";
import type {
  PermanentAction,
  PermanentActionOutput,
  PermanentActionsCatalog,
  PermanentActionsDialogProps,
} from "./types";

const fullCatalog = catalogJson as unknown as Catalog;
const catalog: PermanentActionsCatalog = {
  permanentActions: fullCatalog.permanentActions,
  permanentItems: fullCatalog.permanentItems,
  races: fullCatalog.races,
  categories: fullCatalog.categories,
};

interface DocOverrides
  extends Omit<
    Partial<CharacterDoc>,
    "base" | "identity" | "toggles" | "meta"
  > {
  base?: Partial<CharacterDoc["base"]>;
  identity?: Partial<CharacterDoc["identity"]>;
  toggles?: Partial<CharacterDoc["toggles"]>;
  meta?: Partial<CharacterDoc["meta"]>;
}

function makeDoc(overrides: DocOverrides = {}): CharacterDoc {
  const base: CharacterDoc = {
    schema: 1,
    id: "test-character",
    name: "Test",
    origin: "new",
    identity: {
      race: "Cornac",
      subrace: "Cornac",
      class: "Bulwark",
      subclass: "Bulwark",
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
      createdAt: "2026-01-01T00:00:00.000Z",
      updatedAt: "2026-01-01T00:00:00.000Z",
      engineVersion: "1.7.6",
      dlcs: [],
    },
  };

  return {
    ...base,
    ...overrides,
    identity: { ...base.identity, ...overrides.identity },
    campaign: { ...base.campaign, ...overrides.campaign },
    base: { ...base.base, ...overrides.base },
    ops: overrides.ops ?? base.ops,
    overrides: { ...base.overrides, ...overrides.overrides },
    pools: { ...base.pools, ...overrides.pools },
    toggles: { ...base.toggles, ...overrides.toggles },
    meta: { ...base.meta, ...overrides.meta },
  };
}

function renderDialog(
  overrides: Partial<PermanentActionsDialogProps> = {},
) {
  const props: PermanentActionsDialogProps = {
    open: true,
    doc: makeDoc(),
    catalog,
    onClose: vi.fn(),
    onApplyPermanentAction: vi.fn(),
    ...overrides,
  };
  return { ...render(<PermanentActionsDialog {...props} />), props };
}

describe("PermanentActionsDialog", () => {
  it("waits for the draft save before applying a permanent action", async () => {
    const order: string[] = [];
    let releaseSave: (() => void) | undefined;
    const saveDraft = vi.fn(() => {
      order.push("save");
      return new Promise<void>((resolve) => {
        releaseSave = resolve;
      });
    });
    const onApplyPermanentAction = vi.fn((action: PermanentAction) => {
      order.push(`apply:${action}`);
    });

    renderDialog({ saveDraft, onApplyPermanentAction });

    fireEvent.click(screen.getByTestId("permanent-action-heart"));

    expect(saveDraft).toHaveBeenCalledTimes(1);
    expect(onApplyPermanentAction).not.toHaveBeenCalled();
    expect(order).toEqual(["save"]);

    releaseSave?.();

    await waitFor(() => {
      expect(onApplyPermanentAction).toHaveBeenCalledWith("heart", undefined);
    });
    expect(order).toEqual(["save", "apply:heart"]);
  });

  it("does not mutate when the draft save fails", async () => {
    const saveDraft = vi.fn(async () => {
      throw new Error("storage quota exceeded");
    });
    const onApplyPermanentAction = vi.fn();

    renderDialog({ saveDraft, onApplyPermanentAction });

    fireEvent.click(screen.getByTestId("permanent-action-heart"));

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/storage quota exceeded/);
    });
    expect(onApplyPermanentAction).not.toHaveBeenCalled();
  });

  it("explains why antimagic is disabled below level 10", () => {
    renderDialog({ doc: makeDoc({ level: 9 }) });

    expect(screen.getByTestId("permanent-action-antimagic")).toBeDisabled();
    expect(
      screen.getByTestId("permanent-action-reason-antimagic"),
    ).toHaveTextContent(/level 10/i);
  });

  it("explains why undead characters cannot join antimagic", () => {
    renderDialog({
      doc: makeDoc({
        level: 20,
        identity: { race: "Undead", subrace: "Ghoul" },
      }),
    });

    expect(screen.getByTestId("permanent-action-antimagic")).toBeDisabled();
    expect(
      screen.getByTestId("permanent-action-reason-antimagic"),
    ).toHaveTextContent(/undead characters cannot join/i);
  });

  it("allows antimagic with known arcane categories", () => {
    renderDialog({
      doc: makeDoc({
        level: 20,
        base: {
          talents_types: {
            "spell/fire": { known: true, mastery: 1.3 },
          },
        },
      }),
    });

    expect(screen.getByTestId("permanent-action-antimagic")).toBeEnabled();
    expect(
      screen.queryByTestId("permanent-action-reason-antimagic"),
    ).not.toBeInTheDocument();
    expect(screen.queryByText(/unlearn/i)).not.toBeInTheDocument();
  });

  it("does not show the obsolete Antimagic Brotherhood wording", async () => {
    const onOutput = vi.fn<(output: PermanentActionOutput) => void>();
    renderDialog({ onOutput });

    expect(
      screen.queryByText(/Antimagic Brotherhood/i),
    ).not.toBeInTheDocument();

    fireEvent.click(screen.getByTestId("permanent-action-antimagic"));

    await waitFor(() => {
      expect(onOutput).toHaveBeenCalledTimes(1);
    });
    const output = onOutput.mock.calls[0][0];
    expect(output.message).toMatch(/antimagic path/i);
    expect(output.logLine).not.toMatch(/Brotherhood/i);
    expect(output.description).not.toMatch(/Brotherhood/i);
  });

  it("hides Antimagic Adept until antimagic is set", () => {
    renderDialog();

    expect(
      screen.queryByTestId("permanent-action-row-antimagic_adept"),
    ).not.toBeInTheDocument();
  });

  it("shows Antimagic Adept after antimagic is set", () => {
    renderDialog({
      doc: makeDoc({ toggles: { antimagic: true } }),
    });

    expect(
      screen.getByTestId("permanent-action-row-antimagic_adept"),
    ).toBeInTheDocument();
    expect(screen.getByTestId("permanent-action-antimagic_adept")).toBeEnabled();
  });

  it("applies orb carrier stats from catalog permanentItems", async () => {
    const onOutput = vi.fn<(output: PermanentActionOutput) => void>();
    const onApplyPermanentAction = vi.fn();
    renderDialog({ onOutput, onApplyPermanentAction });

    fireEvent.click(screen.getByTestId("permanent-action-orb_undeath"));

    await waitFor(() => {
      expect(onOutput).toHaveBeenCalledTimes(1);
    });
    const output = onOutput.mock.calls[0][0];
    expect(output.action).toBe("orb_undeath");
    expect(output.itemId).toBe("ORB_UNDEATH");
    expect(output.carrierStats).toEqual({ dex: 6 });
    expect(output.message).toMatch(/Orb of Undeath/);
    expect(
      screen.getByTestId("permanent-action-carrier-orb_undeath"),
    ).toHaveTextContent("+6 Dex");
  });

  it("stores the Wyrm Bile roll entered in the dialog", async () => {
    const onApplyPermanentAction = vi.fn();
    const onOutput = vi.fn<(output: PermanentActionOutput) => void>();
    renderDialog({ onApplyPermanentAction, onOutput });

    fireEvent.change(screen.getByLabelText("Strength"), {
      target: { value: "-2" },
    });
    fireEvent.change(screen.getByLabelText("Constitution"), {
      target: { value: "6" },
    });
    fireEvent.click(screen.getByTestId("permanent-action-wyrm_bile"));

    await waitFor(() => {
      expect(onApplyPermanentAction).toHaveBeenCalledWith("wyrm_bile", [
        -2, 0, 0, 0, 0, 6,
      ]);
    });
    expect(onOutput).toHaveBeenCalled();
    expect(onOutput.mock.calls[0][0].roll).toEqual([-2, 0, 0, 0, 0, 6]);
  });
});
