import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import catalogJson from "../../../fixtures/catalog.json";
import snapshotJson from "../../../fixtures/snapshot-late.json";
import type { CharacterDoc, Catalog, Snapshot } from "../../lib/types";
import { TalentsTab } from "./talents-tab";

const catalog = catalogJson as unknown as Catalog;
const snapshot = snapshotJson as unknown as Snapshot;

const TALENT_ID = "T_ARMOUR_TRAINING";
const CATEGORY_ID = "technique/combat-training";

const doc: CharacterDoc = {
  schema: 1,
  id: "talents-test",
  name: "Test Character",
  origin: "new",
  identity: {
    race: "Cornac",
    subrace: "Cornac",
    class: "Adventurer",
    subclass: "Adventurer",
    sex: "Female",
  },
  campaign: { world: "Maj'Eyal", difficulty: "Insane", permadeath: "Roguelike" },
  level: 50,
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
  },
  meta: {
    createdAt: "2026-01-01T00:00:00.000Z",
    updatedAt: "2026-01-01T00:00:00.000Z",
    engineVersion: "1.7.6",
    dlcs: [],
  },
};

function withTalentLevels(levels: Record<string, number>): Snapshot {
  return {
    ...snapshot,
    known: {
      ...snapshot.known,
      talents: { ...snapshot.known.talents, ...levels },
    },
  };
}

function catalogWithNoUnlearnLast(talentId: string): Catalog {
  return {
    ...catalog,
    talents: catalog.talents.map((talent) =>
      talent.id === talentId
        ? ({
            ...talent,
            no_unlearn_last: true,
          } as Catalog["talents"][number])
        : talent,
    ),
  };
}

describe("TalentsTab", () => {
  it("adds and removes a talent point with the matching character ops", () => {
    const onOp = vi.fn();
    const view = render(
      <TalentsTab
        catalog={catalog}
        snapshot={withTalentLevels({})}
        doc={doc}
        onOp={onOp}
        initialHideUnknown={false}
      />,
    );

    expect(view.container.querySelectorAll("[data-panel]")).toHaveLength(4);
    expect(
      screen.getByRole("navigation", { name: "Talents sections" }),
    ).toBeInTheDocument();

    fireEvent.click(screen.getByTestId(`talent-add-${TALENT_ID}`));
    expect(onOp).toHaveBeenLastCalledWith({
      op: "learn_talent",
      id: TALENT_ID,
      level: 1,
    });

    view.rerender(
      <TalentsTab
        catalog={catalog}
        snapshot={withTalentLevels({ [TALENT_ID]: 1 })}
        doc={doc}
        onOp={onOp}
        initialHideUnknown={false}
      />,
    );

    fireEvent.click(screen.getByTestId(`talent-remove-${TALENT_ID}`));
    expect(onOp).toHaveBeenLastCalledWith({
      op: "unlearn_talent",
      id: TALENT_ID,
    });
  });

  it("protects the last point of a class-granted no_unlearn_last talent", () => {
    const onOp = vi.fn();
    render(
      <TalentsTab
        catalog={catalogWithNoUnlearnLast(TALENT_ID)}
        snapshot={withTalentLevels({ [TALENT_ID]: 1 })}
        doc={doc}
        onOp={onOp}
        initialHideUnknown={false}
      />,
    );

    const remove = screen.getByTestId(`talent-remove-${TALENT_ID}`);
    expect(remove).toBeDisabled();
    expect(
      screen.getByTestId(`talent-protected-${TALENT_ID}`),
    ).toHaveTextContent(/last point is protected/i);

    fireEvent.click(remove);
    expect(onOp).not.toHaveBeenCalled();

    fireEvent.click(screen.getByTestId(`talent-add-${TALENT_ID}`));
    expect(onOp).toHaveBeenLastCalledWith({
      op: "set_talent",
      id: TALENT_ID,
      raw: 2,
    });
  });

  it("learns unknown optional categories and trains or resets known ones", () => {
    const onOp = vi.fn();
    render(
      <TalentsTab
        catalog={catalog}
        snapshot={withTalentLevels({})}
        doc={doc}
        onOp={onOp}
        initialHideUnknown={false}
      />,
    );

    fireEvent.click(screen.getByTestId("talents-learn-celestial/chants"));
    expect(onOp).toHaveBeenLastCalledWith({
      op: "learn_category",
      id: "celestial/chants",
    });

    fireEvent.click(screen.getByTestId(`talents-mastery-${CATEGORY_ID}`));
    expect(onOp).toHaveBeenLastCalledWith({
      op: "set_mastery",
      id: CATEGORY_ID,
      mastery: 1.2,
    });

    fireEvent.click(screen.getByTestId(`talents-reset-${CATEGORY_ID}`));
    expect(onOp).toHaveBeenLastCalledWith({
      op: "reset_category",
      id: CATEGORY_ID,
    });
  });
});
