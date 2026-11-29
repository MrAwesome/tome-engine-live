import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import catalogJson from "../../../fixtures/catalog.json";
import snapshotJson from "../../../fixtures/snapshot-late.json";
import { postTalent } from "../../lib/api";
import type { CharacterDoc, Catalog, Snapshot } from "../../lib/types";
import { TalentsTab } from "./talents-tab";

vi.mock("../../lib/api", () => ({
  postTalent: vi.fn(),
}));

const catalog = catalogJson as unknown as Catalog;
const snapshot = snapshotJson as unknown as Snapshot;
const postTalentMock = vi.mocked(postTalent);

const TALENT_ID = "T_ARMOUR_TRAINING";
const CATEGORY_ID = "technique/combat-training";
const TALENT_NAME =
  catalog.talents.find((talent) => talent.id === TALENT_ID)?.name ??
  "Heavy Armour Training";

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

function withKnownCategories(ids: string[]): CharacterDoc {
  return {
    ...doc,
    base: {
      ...doc.base,
      talents_types: {
        ...doc.base.talents_types,
        ...Object.fromEntries(
          ids.map((id) => [id, { known: true, mastery: 1 }]),
        ),
      },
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
  beforeEach(() => {
    postTalentMock.mockReset();
  });

  it("adds and removes a talent point with the matching character ops", () => {
    const onOp = vi.fn();
    const view = render(
      <TalentsTab
        catalog={catalog}
        snapshot={withTalentLevels({})}
        doc={doc}
        onOp={onOp}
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

  it("shows only known categories, without hide-unknown or granted controls", () => {
    render(
      <TalentsTab
        catalog={catalog}
        snapshot={withTalentLevels({})}
        doc={doc}
        onOp={vi.fn()}
      />,
    );

    expect(
      screen.queryByRole("button", { name: /hide unknown/i }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: /show unknown/i }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: /granted/i }),
    ).not.toBeInTheDocument();
    expect(screen.queryByTestId("talents-granted")).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: /learn .* category/i }),
    ).not.toBeInTheDocument();

    expect(screen.getByTestId(`talents-category-${CATEGORY_ID}`)).toBeInTheDocument();
  });

  it("labels the parasite category and hides advanced families", () => {
    render(
      <TalentsTab
        catalog={catalog}
        snapshot={withTalentLevels({})}
        doc={withKnownCategories([
          "race/parasite",
          "misc/objects",
          "other/objects",
          "inscriptions/runes",
        ])}
        onOp={vi.fn()}
      />,
    );

    expect(
      screen.getByTestId("talents-category-race/parasite"),
    ).toHaveTextContent("omnomnom");

    for (const categoryId of [
      "misc/objects",
      "other/objects",
      "inscriptions/runes",
    ]) {
      expect(
        screen.queryByTestId(`talents-category-${categoryId}`),
      ).not.toBeInTheDocument();
    }
  });

  it("trains or resets known categories", () => {
    const onOp = vi.fn();
    render(
      <TalentsTab
        catalog={catalog}
        snapshot={withTalentLevels({})}
        doc={doc}
        onOp={onOp}
      />,
    );

    expect(
      screen.queryByTestId("talents-learn-celestial/chants"),
    ).not.toBeInTheDocument();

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

  it("renders the shared detail panel with the talent description", async () => {
    postTalentMock.mockResolvedValue({
      id: TALENT_ID,
      name: TALENT_NAME,
      description: "<p>Armour training description</p>",
    });

    render(
      <TalentsTab
        catalog={catalog}
        snapshot={withTalentLevels({})}
        doc={doc}
        onOp={vi.fn()}
      />,
    );

    fireEvent.click(
      screen.getByRole("button", { name: `Show ${TALENT_NAME} details` }),
    );

    expect(
      await screen.findByText("Armour training description"),
    ).toBeInTheDocument();
    expect(postTalentMock).toHaveBeenCalledWith(
      TALENT_ID,
      expect.objectContaining({ mastery: 1, raw_level: 0 }),
    );
  });
});
