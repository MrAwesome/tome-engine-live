import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import catalogJson from "../../../fixtures/catalog.json";
import snapshotJson from "../../../fixtures/snapshot-late.json";
import {
  categoryHref,
  talentHref,
  talentsCategoryHref,
  talentsTalentHref,
} from "../../app/router";
import { postTalent } from "../../lib/api";
import { copyText } from "../../lib/clipboard";
import { showToast } from "../../components/toast/toast";
import type {
  CharacterDoc,
  CharacterOp,
  Catalog,
  Snapshot,
} from "../../lib/types";
import { TalentsTab } from "./talents-tab";

vi.mock("../../lib/api", () => ({
  postTalent: vi.fn(),
}));

vi.mock("../../lib/clipboard", () => ({
  copyText: vi.fn(),
}));

vi.mock("../../components/toast/toast", () => ({
  showToast: vi.fn(),
}));

const fixtureCatalog = catalogJson as unknown as Catalog;
// Most interaction tests need an editable talent; the protection tests below
// add the real `no_unlearn_last` flag explicitly for Heavy Armour Training.
const catalog: Catalog = {
  ...fixtureCatalog,
  talents: fixtureCatalog.talents.map((talent) =>
    talent.id === "T_ARMOUR_TRAINING"
      ? { ...talent, no_unlearn_last: false }
      : talent,
  ),
};
const snapshot = snapshotJson as unknown as Snapshot;
const postTalentMock = vi.mocked(postTalent);
const copyTextMock = vi.mocked(copyText);
const showToastMock = vi.mocked(showToast);

const TALENT_ID = "T_ARMOUR_TRAINING";
const CATEGORY_ID = "technique/combat-training";
const TALENT_NAME =
  catalog.talents.find((talent) => talent.id === TALENT_ID)?.name ??
  "Heavy Armour Training";
const TALENT_POINTS =
  catalog.talents.find((talent) => talent.id === TALENT_ID)?.points ?? 5;

const OPTIONAL_CATEGORY_ID = "cunning/poisons";
const OPTIONAL_CLASS_CATEGORY_ID = "spell/undead-drake";

const knownCategoryIds = new Set(Object.keys(snapshot.known.categories));
const optionalCategoryIds = new Set(
  catalog.optionalCategories.map((category) => category.id),
);
const UNKNOWN_CLASS_CATEGORY = catalog.categories.find(
  (category) =>
    !category.generic &&
    category.talentIds.length > 0 &&
    !knownCategoryIds.has(category.id) &&
    !optionalCategoryIds.has(category.id) &&
    !category.id.startsWith("inscriptions/") &&
    category.id !== "misc/objects" &&
    category.id !== "other/objects" &&
    catalog.talents.some(
      (talent) => talent.categoryId === category.id && !talent.hidden,
    ),
)!;
const UNKNOWN_CLASS_TALENT = catalog.talents.find(
  (talent) =>
    talent.categoryId === UNKNOWN_CLASS_CATEGORY.id && !talent.hidden,
)!;
const UNKNOWN_CLASS_TALENT_ID = UNKNOWN_CLASS_TALENT.id;
const UNKNOWN_CLASS_TALENT_NAME = UNKNOWN_CLASS_TALENT.name;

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

function withTalentLevels(levels: Record<string, number>): Snapshot {
  return {
    ...snapshot,
    known: {
      ...snapshot.known,
      talents: { ...snapshot.known.talents, ...levels },
    },
  };
}

function withPools(pools: Partial<Snapshot["pools"]>): Snapshot {
  return { ...snapshot, pools: { ...snapshot.pools, ...pools } };
}

function withContextStats(stats: Record<string, number>): Snapshot {
  return {
    ...snapshot,
    context: {
      ...snapshot.context,
      player: { ...snapshot.context.player, stats },
    },
  };
}

function withContextStatsAndPools(
  stats: Record<string, number>,
  pools: Partial<Snapshot["pools"]>,
): Snapshot {
  const withStats = withContextStats(stats);
  return { ...withStats, pools: { ...withStats.pools, ...pools } };
}

function withBaseStats(stats: CharacterDoc["base"]["stats"]): CharacterDoc {
  return { ...doc, base: { ...doc.base, stats } };
}

function withMasteryOverride(
  categoryId: string,
  mastery: number,
): CharacterDoc {
  return {
    ...doc,
    overrides: {
      ...doc.overrides,
      mastery: { ...doc.overrides.mastery, [categoryId]: mastery },
    },
  };
}

function fullLink(href: string): string {
  return new URL(href, window.location.href).toString();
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

function withSnapshotKnownCategories(ids: string[]): Snapshot {
  return {
    ...snapshot,
    known: {
      ...snapshot.known,
      categories: {
        ...snapshot.known.categories,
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

function catalogWithOptionalOnlyNoUnlearnLast(talentId: string): Catalog {
  return {
    ...catalog,
    categories: catalog.categories.map((category) =>
      category.talentIds.includes(talentId)
        ? ({
            ...category,
            sourceKinds: ["optional-trainer"],
          } as Catalog["categories"][number])
        : category,
    ),
    talents: catalog.talents.map((talent) =>
      talent.id === talentId
        ? ({
            ...talent,
            sourceKinds: ["optional-trainer"],
            no_unlearn_last: true,
          } as Catalog["talents"][number])
        : talent,
    ),
  };
}

function stubPointer({
  hover = false,
  coarse = false,
  compact = false,
}: {
  hover?: boolean;
  coarse?: boolean;
  compact?: boolean;
} = {}) {
  vi.stubGlobal(
    "matchMedia",
    vi.fn((query: string) => ({
      matches:
        (query === "(hover: hover)" && hover) ||
        (query === "(hover: none)" && coarse) ||
        (query === "(pointer: coarse)" && coarse) ||
        (query === "(max-width: 760px)" && compact),
      media: query,
      onchange: null,
      addListener: vi.fn(),
      removeListener: vi.fn(),
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      dispatchEvent: vi.fn(() => false),
    })),
  );
}

function stubHoverPointer(matches: boolean) {
  stubPointer({ hover: matches });
}

function renderTab(
  overrides: {
    catalog?: Catalog;
    snapshot?: Snapshot;
    doc?: CharacterDoc;
    onOp?: (op: CharacterOp) => void;
    initialStep?: "stats" | "class" | "generic" | "detail";
    hoverDelayMs?: number;
    initialTalentId?: string | null;
    initialCategoryId?: string | null;
  } = {},
) {
  return render(
    <TalentsTab
      catalog={overrides.catalog ?? catalog}
      snapshot={overrides.snapshot ?? withTalentLevels({})}
      doc={overrides.doc ?? doc}
      onOp={overrides.onOp ?? vi.fn()}
      initialStep={overrides.initialStep}
      hoverDelayMs={overrides.hoverDelayMs}
      initialTalentId={overrides.initialTalentId}
      initialCategoryId={overrides.initialCategoryId}
    />,
  );
}

describe("TalentsTab", () => {
  beforeEach(() => {
    postTalentMock.mockReset();
    postTalentMock.mockReturnValue(new Promise<never>(() => {}));
    copyTextMock.mockReset();
    copyTextMock.mockResolvedValue({ ok: true, method: "clipboard" });
    showToastMock.mockReset();
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it("adds and removes a talent point with the matching character ops", () => {
    const onOp = vi.fn();
    const view = renderTab({ onOp });

    expect(view.container.querySelectorAll("[data-panel]")).toHaveLength(4);
    expect(
      screen.getByRole("navigation", { name: "Talents sections" }),
    ).toBeInTheDocument();

    fireEvent.click(screen.getByTestId(`talent-tile-${TALENT_ID}`));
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

    fireEvent.keyDown(screen.getByTestId(`talents-talent-${TALENT_ID}`), {
      key: "Delete",
    });
    expect(onOp).toHaveBeenLastCalledWith({
      op: "unlearn_talent",
      id: TALENT_ID,
    });
  });

  it("renders a four-column tile grid without category body copy", () => {
    const { container } = renderTab();

    const grid = screen.getByTestId(`talents-grid-${CATEGORY_ID}`);
    expect(grid).toHaveClass("talents-grid");
    expect(grid).toHaveAttribute("data-columns", "4");
    expect(grid.tagName).toBe("UL");
    expect(grid.querySelectorAll("li.talents-tile").length).toBeGreaterThan(0);

    const tile = screen.getByTestId(`talents-talent-${TALENT_ID}`);
    expect(tile).toHaveAttribute("data-state", "zero");
    expect(tile).not.toHaveAttribute("data-learned");
    expect(tile).toHaveTextContent(`0/${TALENT_POINTS}`);
    expect(tile.querySelector(".talents-tile__points")).toHaveTextContent(
      `0/${TALENT_POINTS}`,
    );

    // Description, source prose, and hidden counts moved to the header tooltip.
    expect(container.querySelector(".talents-category__description")).toBeNull();
    expect(container.querySelector(".talents-category__hint")).toBeNull();
    expect(container.querySelector(".talents-talent__effective")).toBeNull();

    // The dense add/remove row is gone; desktop adds through the tile itself.
    expect(container.querySelector(".talents-tile__steppers")).toBeNull();
    expect(container.querySelector(".talents-tile__footer")).toBeNull();
    expect(screen.queryByTestId(`talent-add-${TALENT_ID}`)).not.toBeInTheDocument();
    expect(
      screen.queryByTestId(`talent-remove-${TALENT_ID}`),
    ).not.toBeInTheDocument();
  });

  it("keeps talents in the engine/catalog order used in game", () => {
    const category = catalog.categories.find(
      (entry) => entry.id === CATEGORY_ID,
    )!;
    renderTab();

    const expected = category.talentIds.filter((id) => {
      const talent = catalog.talents.find((entry) => entry.id === id);
      return (
        talent !== undefined &&
        (!talent.hidden || (snapshot.known.talents[id] ?? 0) > 0)
      );
    });
    const grid = screen.getByTestId(`talents-grid-${CATEGORY_ID}`);
    const ids = Array.from(grid.querySelectorAll("li.talents-tile")).map(
      (tile) => tile.getAttribute("data-testid")?.replace("talents-talent-", ""),
    );
    expect(ids).toEqual(expected);
    expect(ids[0]).toBe("T_THICK_SKIN");

    // Light Armour Training ends the first row in the game; the empty cell
    // keeps Combat Accuracy in column 1 of the second row.
    expect(grid.children[3]).toHaveClass("talents-grid__spacer");
  });

  it("puts Exotic Weapons Mastery in column four of the second row when known", () => {
    renderTab({
      snapshot: withTalentLevels({ T_EXOTIC_WEAPONS_MASTERY: 1 }),
    });

    const grid = screen.getByTestId(`talents-grid-${CATEGORY_ID}`);
    expect(grid.children[3]).toHaveClass("talents-grid__spacer");
    expect(grid.children[7]).toHaveAttribute(
      "data-testid",
      "talents-talent-T_EXOTIC_WEAPONS_MASTERY",
    );
  });

  it("resolves talent icons from /images/talents by default", () => {
    const { container } = renderTab();

    const icon = container.querySelector<HTMLImageElement>(
      `[data-testid="talents-talent-${TALENT_ID}"] img`,
    );
    expect(icon?.getAttribute("src")).toBe("/images/talents/armour_training.png");
  });

  it("allows refunding the last point of a no_unlearn_last talent", () => {
    const onOp = vi.fn();
    renderTab({
      catalog: catalogWithNoUnlearnLast(TALENT_ID),
      snapshot: withTalentLevels({ [TALENT_ID]: 1 }),
      onOp,
    });

    expect(
      screen.queryByTestId(`talent-protected-${TALENT_ID}`),
    ).not.toBeInTheDocument();

    fireEvent.click(
      screen.getByRole("button", { name: `Show ${TALENT_NAME} details` }),
    );
    const remove = screen.getByTestId("talents-level-minus");
    expect(remove).toBeEnabled();
    expect(remove).not.toHaveAccessibleDescription(
      "Normally can't be unlearned.",
    );

    fireEvent.keyDown(screen.getByTestId(`talents-talent-${TALENT_ID}`), {
      key: "Delete",
    });
    expect(onOp).toHaveBeenLastCalledWith({
      op: "unlearn_talent",
      id: TALENT_ID,
    });

    onOp.mockClear();
    fireEvent.click(screen.getByTestId(`talent-tile-${TALENT_ID}`));
    expect(onOp).toHaveBeenLastCalledWith({
      op: "set_talent",
      id: TALENT_ID,
      raw: 2,
    });
  });

  it("does not add a protected marker to a maxed 5/5 learned tile", () => {
    renderTab({
      catalog: catalogWithNoUnlearnLast(TALENT_ID),
      snapshot: withTalentLevels({ [TALENT_ID]: TALENT_POINTS }),
    });

    const tile = screen.getByTestId(`talents-talent-${TALENT_ID}`);
    expect(tile).toHaveAttribute("data-state", "learned");
    expect(tile).toHaveAttribute("data-learned", "true");
    expect(tile).not.toHaveAttribute("data-state", "maxed");
    expect(
      screen.queryByTestId(`talent-protected-${TALENT_ID}`),
    ).not.toBeInTheDocument();
  });

  it("allows unlearning optional-only known flagged talents", () => {
    const onOp = vi.fn();
    renderTab({
      catalog: catalogWithOptionalOnlyNoUnlearnLast(TALENT_ID),
      snapshot: withTalentLevels({ [TALENT_ID]: 1 }),
      onOp,
    });

    expect(
      screen.queryByTestId(`talent-protected-${TALENT_ID}`),
    ).not.toBeInTheDocument();

    fireEvent.keyDown(screen.getByTestId(`talents-talent-${TALENT_ID}`), {
      key: "Delete",
    });
    expect(onOp).toHaveBeenLastCalledWith({
      op: "unlearn_talent",
      id: TALENT_ID,
    });
  });

  it("shows only known categories, without hide-unknown or granted controls", () => {
    renderTab();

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

  it("keeps the unlearned category disclosure collapsed until opened", () => {
    renderTab();

    const classToggle = screen.getByTestId("talents-unlearned-toggle-class");
    const genericToggle = screen.getByTestId("talents-unlearned-toggle-generic");
    expect(classToggle).toHaveAttribute("aria-expanded", "false");
    expect(genericToggle).toHaveAttribute("aria-expanded", "false");
    expect(classToggle).toHaveTextContent(/unlearned categories/i);
    expect(genericToggle).toHaveTextContent(/unlearned categories/i);
    expect(classToggle).toHaveTextContent(/\d+/);
    expect(classToggle).toHaveAttribute("aria-controls");
    expect(genericToggle).toHaveAttribute("aria-controls");

    expect(
      screen.queryByTestId(`talents-category-${UNKNOWN_CLASS_CATEGORY.id}`),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByTestId(`talents-category-${OPTIONAL_CATEGORY_ID}`),
    ).not.toBeInTheDocument();
  });

  it("shows unknown class categories and optional class categories in the class disclosure", () => {
    renderTab();

    fireEvent.click(screen.getByTestId("talents-unlearned-toggle-class"));
    expect(
      screen.getByTestId("talents-unlearned-toggle-class"),
    ).toHaveAttribute("aria-expanded", "true");
    expect(
      screen.getByTestId(`talents-category-${UNKNOWN_CLASS_CATEGORY.id}`),
    ).toHaveAttribute("data-unlearned", "true");
    expect(
      screen.getByTestId(`talents-category-${UNKNOWN_CLASS_CATEGORY.id}`),
    ).toHaveClass("talents-category--unlearned");

    const optional = screen.getByTestId(
      `talents-category-${OPTIONAL_CATEGORY_ID}`,
    );
    expect(optional).toHaveAttribute("data-unlearned", "true");
    expect(optional).toHaveTextContent("Optional · trainer");
    expect(optional.closest('[data-panel="class"]')).not.toBeNull();

    fireEvent.click(screen.getByTestId("talents-unlearned-toggle-generic"));
    expect(
      document.querySelector(
        `[data-panel="generic"] [data-testid="talents-category-${OPTIONAL_CATEGORY_ID}"]`,
      ),
    ).toBeNull();
  });

  it("classifies optional class categories by the generic flag alone", () => {
    const category = catalog.categories.find(
      (entry) => entry.id === OPTIONAL_CLASS_CATEGORY_ID,
    )!;
    expect(category.generic).toBe(false);
    expect(category.sourceKinds).toEqual(
      expect.arrayContaining(["class", "optional-campaign"]),
    );
    expect(snapshot.known.categories[OPTIONAL_CLASS_CATEGORY_ID]).toBeUndefined();

    const view = renderTab();

    fireEvent.click(screen.getByTestId("talents-unlearned-toggle-class"));
    const unlearned = screen.getByTestId(
      `talents-category-${OPTIONAL_CLASS_CATEGORY_ID}`,
    );
    expect(unlearned).toHaveAttribute("data-unlearned", "true");
    expect(unlearned.closest('[data-panel="class"]')).not.toBeNull();
    expect(
      document.querySelector(
        `[data-panel="generic"] [data-testid="talents-category-${OPTIONAL_CLASS_CATEGORY_ID}"]`,
      ),
    ).toBeNull();

    fireEvent.click(screen.getByTestId("talents-unlearned-toggle-generic"));
    expect(
      document.querySelector(
        `[data-panel="generic"] [data-testid="talents-category-${OPTIONAL_CLASS_CATEGORY_ID}"]`,
      ),
    ).toBeNull();

    view.rerender(
      <TalentsTab
        catalog={catalog}
        snapshot={withSnapshotKnownCategories([OPTIONAL_CLASS_CATEGORY_ID])}
        doc={doc}
        onOp={vi.fn()}
      />,
    );

    const known = screen.getByTestId(
      `talents-category-${OPTIONAL_CLASS_CATEGORY_ID}`,
    );
    expect(known).not.toHaveAttribute("data-unlearned");
    expect(known.closest('[data-panel="class"]')).not.toBeNull();
    expect(
      document.querySelector(
        `[data-panel="generic"] [data-testid="talents-category-${OPTIONAL_CLASS_CATEGORY_ID}"]`,
      ),
    ).toBeNull();
  });

  it("spends a category point from an unlearned category", () => {
    const onOp = vi.fn();
    renderTab({ onOp });

    fireEvent.click(screen.getByTestId("talents-unlearned-toggle-class"));
    const learn = screen.getByTestId(`talents-learn-${OPTIONAL_CATEGORY_ID}`);
    expect(learn).toHaveAccessibleName(/Learn poisons category/i);
    fireEvent.click(learn);

    expect(onOp).toHaveBeenLastCalledWith({
      op: "learn_category",
      id: OPTIONAL_CATEGORY_ID,
    });
  });

  it("spends at most one category point on a rapid double click", () => {
    const onOp = vi.fn();
    renderTab({ snapshot: withPools({ category: 1 }), onOp });

    fireEvent.click(screen.getByTestId("talents-unlearned-toggle-class"));
    const learn = screen.getByTestId(`talents-learn-${OPTIONAL_CATEGORY_ID}`);

    fireEvent.click(learn);
    fireEvent.click(learn);

    expect(onOp).toHaveBeenCalledTimes(1);
    expect(onOp).toHaveBeenLastCalledWith({
      op: "learn_category",
      id: OPTIONAL_CATEGORY_ID,
    });
    expect(learn).toBeDisabled();
  });

  it("learns a category with a zero or negative category pool", () => {
    const onOp = vi.fn();
    renderTab({ snapshot: withPools({ category: 0 }), onOp });

    fireEvent.click(screen.getByTestId("talents-unlearned-toggle-class"));
    const learn = screen.getByTestId(`talents-learn-${OPTIONAL_CATEGORY_ID}`);

    expect(learn).toBeEnabled();
    expect(learn).not.toHaveAccessibleDescription();
    expect(learn.parentElement).not.toHaveTextContent("No category points left.");

    fireEvent.click(learn);
    expect(onOp).toHaveBeenLastCalledWith({
      op: "learn_category",
      id: OPTIONAL_CATEGORY_ID,
    });
    expect(learn).toBeDisabled();
  });

  it("moves a learned category out of the unlearned list and into the grid", () => {
    const onOp = vi.fn();
    const view = renderTab({ onOp });

    fireEvent.click(screen.getByTestId("talents-unlearned-toggle-class"));
    const learn = screen.getByTestId(`talents-learn-${OPTIONAL_CATEGORY_ID}`);
    fireEvent.click(learn);
    expect(onOp).toHaveBeenLastCalledWith({
      op: "learn_category",
      id: OPTIONAL_CATEGORY_ID,
    });

    view.rerender(
      <TalentsTab
        catalog={catalog}
        snapshot={withTalentLevels({})}
        doc={withKnownCategories([OPTIONAL_CATEGORY_ID])}
        onOp={onOp}
      />,
    );

    const known = screen.getByTestId(
      `talents-category-${OPTIONAL_CATEGORY_ID}`,
    );
    expect(known).not.toHaveAttribute("data-unlearned");
    expect(
      known.querySelector(`[data-testid="talents-learn-${OPTIONAL_CATEGORY_ID}"]`),
    ).toBeNull();
  });

  it("moves a category learned from a snapshot known.categories change", () => {
    const onOp = vi.fn();
    const view = renderTab({ onOp });

    fireEvent.click(screen.getByTestId("talents-unlearned-toggle-class"));
    fireEvent.click(screen.getByTestId(`talents-learn-${OPTIONAL_CATEGORY_ID}`));

    view.rerender(
      <TalentsTab
        catalog={catalog}
        snapshot={withSnapshotKnownCategories([OPTIONAL_CATEGORY_ID])}
        doc={doc}
        onOp={onOp}
      />,
    );

    const known = screen.getByTestId(
      `talents-category-${OPTIONAL_CATEGORY_ID}`,
    );
    expect(known).not.toHaveAttribute("data-unlearned");
    expect(
      known.querySelector(`[data-testid="talents-learn-${OPTIONAL_CATEGORY_ID}"]`),
    ).toBeNull();
  });

  it("does not duplicate known categories inside the unlearned lists", () => {
    renderTab();

    fireEvent.click(screen.getByTestId("talents-unlearned-toggle-class"));
    fireEvent.click(screen.getByTestId("talents-unlearned-toggle-generic"));

    expect(
      screen.getAllByTestId(`talents-category-${CATEGORY_ID}`),
    ).toHaveLength(1);
    expect(
      document.querySelector(
        `[data-unlearned="true"][data-testid="talents-category-${CATEGORY_ID}"]`,
      ),
    ).toBeNull();
  });

  it("keeps locked tiles selectable while blocking point additions", () => {
    const onOp = vi.fn();
    renderTab({ onOp });

    fireEvent.click(screen.getByTestId("talents-unlearned-toggle-class"));

    const add = screen.getByTestId(`talent-tile-${UNKNOWN_CLASS_TALENT_ID}`);
    expect(add).toHaveAttribute("aria-disabled", "true");
    expect(
      screen.getByTestId(`talent-blocked-${UNKNOWN_CLASS_TALENT_ID}`),
    ).toHaveTextContent(/learn this category/i);

    fireEvent.click(add);
    expect(onOp).not.toHaveBeenCalled();
    expect(screen.getByTestId("talents-announcement")).toHaveTextContent(
      /learn this category/i,
    );

    fireEvent.click(
      screen.getByRole("button", {
        name: `Show ${UNKNOWN_CLASS_TALENT_NAME} details`,
      }),
    );
    expect(
      screen.getByTestId(`talents-talent-${UNKNOWN_CLASS_TALENT_ID}`),
    ).toHaveAttribute("data-selected", "true");
  });

  it("keeps mastery and reset controls out of unlearned categories", () => {
    renderTab();

    fireEvent.click(screen.getByTestId("talents-unlearned-toggle-class"));

    const card = screen.getByTestId(
      `talents-category-${UNKNOWN_CLASS_CATEGORY.id}`,
    );
    expect(card.querySelector(".talents-category__mastery-value")).toBeNull();
    expect(
      card.querySelector(`[data-testid="talents-overflow-${UNKNOWN_CLASS_CATEGORY.id}"]`),
    ).toBeNull();
  });

  it("keeps the parasite category name and relabels only its trainer prose", () => {
    renderTab({
      doc: withKnownCategories([
        "race/parasite",
        "misc/objects",
        "other/objects",
        "inscriptions/runes",
      ]),
    });

    const parasite = screen.getByTestId("talents-category-race/parasite");
    expect(parasite.querySelector(".talents-category__name")).toHaveTextContent(
      "parasite",
    );
    const header = parasite.querySelector<HTMLElement>(
      ".talents-category__header",
    );
    expect(header).not.toBeNull();
    expect(header?.getAttribute("title")).toContain("Optional · omnomnom");
    const prose = header?.querySelector(".talents-sr-only");
    expect(prose).toHaveTextContent("Optional · omnomnom");
    expect(prose).not.toHaveTextContent("trainer");
    expect(parasite.querySelector(".talents-badge")).toBeNull();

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

  it("keeps advanced category controls hidden until the overflow menu opens", () => {
    renderTab();

    expect(screen.queryByText("Invest cat point (+0.2)")).not.toBeInTheDocument();
    expect(screen.queryByText("Reset category")).not.toBeInTheDocument();
    expect(
      screen.queryByLabelText("Set exact mastery"),
    ).not.toBeInTheDocument();

    const card = screen.getByTestId(`talents-category-${CATEGORY_ID}`);
    const mastery = card.querySelector(".talents-category__mastery-value");
    expect(mastery).toHaveTextContent("×1.0");
    expect(mastery).not.toHaveTextContent("Mastery");
    expect(mastery).toHaveAttribute("aria-label", "Mastery ×1.0");
  });

  it("keeps the category overflow trigger in the header after the heading and mastery", () => {
    renderTab();

    const card = screen.getByTestId(`talents-category-${CATEGORY_ID}`);
    const header = card.querySelector<HTMLElement>(
      ".talents-category__header",
    );
    const heading = card.querySelector<HTMLElement>(
      ".talents-category__heading",
    );
    const mastery = card.querySelector<HTMLElement>(
      ".talents-category__mastery-value",
    );
    const trigger = screen.getByTestId(`talents-overflow-${CATEGORY_ID}`);
    const overflow = trigger.parentElement;

    expect(header).not.toBeNull();
    expect(header).toContainElement(heading);
    expect(header).toContainElement(mastery);
    expect(header).toContainElement(trigger);
    expect(trigger.closest(".talents-category__header")).toBe(header);
    expect(Array.from(header!.children)).toEqual([heading, mastery, overflow]);
    expect(card.querySelector(".talents-grid")).not.toContainElement(trigger);
  });

  it("supports keyboard navigation, escape, and click-outside in the category menu", () => {
    renderTab();

    const trigger = screen.getByTestId(`talents-overflow-${CATEGORY_ID}`);

    fireEvent.keyDown(trigger, { key: "Enter" });
    const menu = screen.getByRole("menu");
    const train = screen.getByTestId(`talents-mastery-${CATEGORY_ID}`);
    const exactItem = screen.getByTestId(`talents-exact-${CATEGORY_ID}`);
    const reset = screen.getByTestId(`talents-reset-${CATEGORY_ID}`);

    expect(train).toHaveFocus();
    fireEvent.keyDown(menu, { key: "ArrowDown" });
    expect(exactItem).toHaveFocus();
    fireEvent.keyDown(menu, { key: "ArrowDown" });
    expect(reset).toHaveFocus();
    fireEvent.keyDown(menu, { key: "ArrowUp" });
    expect(exactItem).toHaveFocus();

    fireEvent.keyDown(menu, { key: "Escape" });
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
    expect(trigger).toHaveFocus();

    fireEvent.keyDown(trigger, { key: "Enter" });
    fireEvent.keyDown(screen.getByRole("menu"), { key: "Tab" });
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
    expect(trigger).toHaveFocus();

    fireEvent.keyDown(trigger, { key: " " });
    expect(screen.getByRole("menu")).toBeInTheDocument();
    fireEvent.pointerDown(document.body);
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();

    fireEvent.click(trigger);
    expect(screen.getByRole("menu")).toBeInTheDocument();
    fireEvent.pointerDown(document.body);
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
  });

  it("trains, sets exact mastery, or resets known categories from the menu", () => {
    const onOp = vi.fn();
    renderTab({ onOp });

    expect(
      screen.queryByTestId("talents-learn-celestial/chants"),
    ).not.toBeInTheDocument();

    const trigger = screen.getByTestId(`talents-overflow-${CATEGORY_ID}`);

    fireEvent.click(trigger);
    const train = screen.getByTestId(`talents-mastery-${CATEGORY_ID}`);
    expect(train).toHaveTextContent(/^Invest cat point \(\+0\.2\)$/);
    fireEvent.click(train);
    expect(onOp).toHaveBeenLastCalledWith({
      op: "set_mastery",
      id: CATEGORY_ID,
      mastery: 1.2,
    });

    fireEvent.click(trigger);
    fireEvent.click(screen.getByTestId(`talents-exact-${CATEGORY_ID}`));
    fireEvent.change(screen.getByLabelText("Set exact mastery"), {
      target: { value: "1.35" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Apply" }));
    expect(onOp).toHaveBeenLastCalledWith({
      op: "set_mastery",
      id: CATEGORY_ID,
      mastery: 1.35,
    });

    fireEvent.click(trigger);
    fireEvent.click(screen.getByTestId(`talents-reset-${CATEGORY_ID}`));
    expect(onOp).toHaveBeenLastCalledWith({
      op: "reset_category",
      id: CATEGORY_ID,
    });
  });

  it("right-click refunds one point only for hover-capable pointers", () => {
    const onOp = vi.fn();
    renderTab({
      snapshot: withTalentLevels({ [TALENT_ID]: 1 }),
      onOp,
    });

    const tile = screen.getByTestId(`talents-talent-${TALENT_ID}`);

    stubHoverPointer(true);
    fireEvent.contextMenu(tile);
    expect(onOp).toHaveBeenLastCalledWith({
      op: "unlearn_talent",
      id: TALENT_ID,
    });

    onOp.mockClear();
    stubHoverPointer(false);
    fireEvent.contextMenu(tile);
    expect(onOp).not.toHaveBeenCalled();
  });

  it("adds a point on left-click of the tile icon button", () => {
    const onOp = vi.fn();
    renderTab({ onOp });

    fireEvent.click(screen.getByTestId(`talent-tile-${TALENT_ID}`));

    expect(onOp).toHaveBeenLastCalledWith({
      op: "learn_talent",
      id: TALENT_ID,
      level: 1,
    });
  });

  it("adds a point when Space is pressed on the tile", () => {
    const onOp = vi.fn();
    renderTab({ onOp });

    const tileButton = screen.getByTestId(`talent-tile-${TALENT_ID}`);
    fireEvent.focus(tileButton);
    fireEvent.keyDown(tileButton, { key: " " });

    expect(onOp).toHaveBeenLastCalledWith({
      op: "learn_talent",
      id: TALENT_ID,
      level: 1,
    });
  });

  it("supports keyboard selection, add, and remove on the tile", () => {
    const onOp = vi.fn();
    const view = renderTab({ onOp });

    const tileButton = screen.getByTestId(`talent-tile-${TALENT_ID}`);
    fireEvent.focus(tileButton);
    expect(screen.getByTestId(`talents-talent-${TALENT_ID}`)).toHaveAttribute(
      "data-selected",
      "true",
    );

    fireEvent.keyDown(tileButton, { key: "Enter" });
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

    fireEvent.keyDown(screen.getByTestId(`talents-talent-${TALENT_ID}`), {
      key: "Delete",
    });
    expect(onOp).toHaveBeenLastCalledWith({
      op: "unlearn_talent",
      id: TALENT_ID,
    });
  });

  it("marks 5/5 as learned and spends from a negative pool", () => {
    stubPointer({ hover: true });
    const onOp = vi.fn();
    const view = renderTab({
      snapshot: withTalentLevels({ [TALENT_ID]: TALENT_POINTS }),
      onOp,
    });

    const learnedTile = screen.getByTestId(`talents-talent-${TALENT_ID}`);
    expect(learnedTile).toHaveAttribute("data-state", "learned");
    expect(learnedTile).toHaveAttribute("data-learned", "true");
    expect(learnedTile).not.toHaveAttribute("data-state", "maxed");
    expect(learnedTile).toHaveTextContent(`${TALENT_POINTS}/${TALENT_POINTS}`);
    expect(screen.getByTestId(`talent-blocked-${TALENT_ID}`)).toHaveTextContent(
      /maximum/i,
    );

    fireEvent.click(screen.getByTestId(`talent-tile-${TALENT_ID}`));
    expect(onOp).not.toHaveBeenCalled();
    expect(screen.getByTestId("talents-announcement")).toHaveTextContent(
      /maximum/i,
    );

    view.rerender(
      <TalentsTab
        catalog={catalog}
        snapshot={withPools({ class: -3, generic: -4 })}
        doc={doc}
        onOp={onOp}
      />,
    );

    const tile = screen.getByTestId(`talents-talent-${TALENT_ID}`);
    expect(tile).toHaveAttribute("data-state", "zero");
    expect(screen.queryByTestId(`talent-blocked-${TALENT_ID}`)).toBeNull();

    fireEvent.click(screen.getByTestId(`talent-tile-${TALENT_ID}`));
    expect(onOp).toHaveBeenLastCalledWith({
      op: "learn_talent",
      id: TALENT_ID,
      level: 1,
    });
  });

  it("keeps talent add controls usable at a zero pool", () => {
    stubPointer({ hover: true });
    renderTab({ snapshot: withPools({ class: 0, generic: 0 }) });

    const tile = screen.getByTestId(`talent-tile-${TALENT_ID}`);
    expect(tile).toHaveAttribute("aria-disabled", "false");
    expect(tile).not.toHaveAccessibleDescription();

    fireEvent.click(
      screen.getByRole("button", { name: `Show ${TALENT_NAME} details` }),
    );

    const plus = screen.getByTestId("talents-level-plus");
    expect(plus).toBeEnabled();
    expect(plus).not.toHaveAccessibleDescription();
    expect(screen.getByTestId("talents-level-minus")).toBeDisabled();
  });

  it("loads the initially selected talent without a list click", async () => {
    postTalentMock.mockResolvedValue({
      id: "T_ADEPT",
      name: "Adept",
      description: "<p>Initial talent description</p>",
    });

    renderTab();

    expect(
      screen.queryByText("No description available."),
    ).not.toBeInTheDocument();
    expect(
      await screen.findByText("Initial talent description"),
    ).toBeInTheDocument();
    expect(postTalentMock).toHaveBeenCalledWith(
      Object.keys(snapshot.known.talents)[0],
      expect.any(Object),
    );
  });

  it("renders the shared detail panel with the talent description", async () => {
    postTalentMock.mockResolvedValue({
      id: TALENT_ID,
      name: TALENT_NAME,
      description: "<p>Armour training description</p>",
    });

    renderTab();

    fireEvent.click(
      screen.getByRole("button", { name: `Show ${TALENT_NAME} details` }),
    );

    expect(
      await screen.findByText("Armour training description"),
    ).toBeInTheDocument();
    expect(postTalentMock).toHaveBeenCalledWith(
      TALENT_ID,
      expect.objectContaining({
        mastery: 1,
        raw_level: 0,
        show_points: true,
        adept: false,
      }),
    );
  });

  it("does not re-render the description when only the doc identity changes", async () => {
    postTalentMock.mockResolvedValue({
      id: Object.keys(snapshot.known.talents)[0],
      name: "Adept",
      description: "<p>Stable description</p>",
    });

    const view = renderTab();

    expect(await screen.findByText("Stable description")).toBeInTheDocument();
    expect(postTalentMock).toHaveBeenCalledTimes(1);

    // Appending an op replaces `doc` (and therefore the talent board) before
    // the new snapshot arrives. That must not schedule a second render.
    view.rerender(
      <TalentsTab
        catalog={catalog}
        snapshot={withTalentLevels({})}
        doc={{ ...doc, name: "Renamed" }}
        onOp={vi.fn()}
      />,
    );

    expect(postTalentMock).toHaveBeenCalledTimes(1);
    expect(screen.getByText("Stable description")).toBeInTheDocument();
  });

  it("keeps the current description visible while a recalculation loads", async () => {
    const talentId = Object.keys(snapshot.known.talents)[0];
    let resolveFirst!: (value: {
      id: string;
      name: string;
      description: string;
    }) => void;
    let resolveSecond!: (value: {
      id: string;
      name: string;
      description: string;
    }) => void;
    postTalentMock
      .mockReturnValueOnce(
        new Promise((resolve) => {
          resolveFirst = resolve;
        }),
      )
      .mockReturnValueOnce(
        new Promise((resolve) => {
          resolveSecond = resolve;
        }),
      );

    const view = renderTab();

    await act(async () => {
      resolveFirst({ id: talentId, name: "Adept", description: "<p>Old</p>" });
    });
    expect(await screen.findByText("Old")).toBeInTheDocument();

    view.rerender(
      <TalentsTab
        catalog={catalog}
        snapshot={withTalentLevels({ [talentId]: 2 })}
        doc={doc}
        onOp={vi.fn()}
      />,
    );

    expect(screen.getByText("Old")).toBeInTheDocument();
    expect(screen.queryByText("Loading description…")).not.toBeInTheDocument();

    await act(async () => {
      resolveSecond({ id: talentId, name: "Adept", description: "<p>New</p>" });
    });
    expect(await screen.findByText("New")).toBeInTheDocument();
    expect(screen.queryByText("Old")).not.toBeInTheDocument();
  });

  it("opens Details from a coarse pointer tap on the icon center without adding", () => {
    stubPointer({ coarse: true });
    const onOp = vi.fn();
    const view = renderTab({ onOp });

    const icon = screen
      .getByTestId(`talent-tile-${TALENT_ID}`)
      .querySelector(".talents-tile__icon");
    expect(icon).not.toBeNull();
    fireEvent.click(icon!);

    expect(onOp).not.toHaveBeenCalled();
    expect(screen.getByTestId(`talents-talent-${TALENT_ID}`)).toHaveAttribute(
      "data-selected",
      "true",
    );
    expect(
      view.container.querySelector('[data-panel="detail"]'),
    ).toHaveAttribute("data-active", "true");

    // A long-press contextmenu must not refund a point on touch.
    fireEvent.contextMenu(screen.getByTestId(`talents-talent-${TALENT_ID}`));
    expect(onOp).not.toHaveBeenCalled();
  });

  it("puts the coarse add control in the tile footer and adds without opening details", () => {
    stubPointer({ coarse: true });
    const onOp = vi.fn();
    const view = renderTab({ onOp });

    const badge = screen.getByTestId(`talent-add-${TALENT_ID}`);
    const tile = screen.getByTestId(`talents-talent-${TALENT_ID}`);
    expect(badge).toHaveClass("talents-tile__touch-add");
    expect(tile.querySelector(".talents-tile__icon-button")).not.toContainElement(
      badge,
    );
    expect(tile).toContainElement(badge);
    expect(tile.querySelector(".talents-tile__steppers")).toBeNull();

    const name = tile.querySelector(".talents-tile__name");
    expect(name).not.toBeNull();
    expect(
      name!.compareDocumentPosition(badge) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();

    fireEvent.click(badge);

    expect(onOp).toHaveBeenLastCalledWith({
      op: "learn_talent",
      id: TALENT_ID,
      level: 1,
    });
    expect(
      view.container.querySelector('[data-panel="detail"]'),
    ).toHaveAttribute("data-active", "false");
  });

  it("does not render the touch add badge for fine pointers", () => {
    stubPointer({ hover: true });
    renderTab();

    expect(screen.queryByTestId(`talent-add-${TALENT_ID}`)).not.toBeInTheDocument();
    expect(
      screen.queryByTestId(`talent-add-stepper-${TALENT_ID}`),
    ).not.toBeInTheDocument();
    expect(screen.queryByTestId(`talent-remove-${TALENT_ID}`)).not.toBeInTheDocument();
  });

  it("names both coarse tap and keyboard add actions on the tile icon", () => {
    stubPointer({ coarse: true });
    const onOp = vi.fn();
    renderTab({ onOp });

    const icon = screen.getByTestId(`talent-tile-${TALENT_ID}`);
    expect(icon).toHaveAccessibleName(
      `Show ${TALENT_NAME} details; press Enter or Space to add a point (0 of ${TALENT_POINTS})`,
    );

    fireEvent.focus(icon);
    fireEvent.keyDown(icon, { key: "Enter" });
    expect(onOp).toHaveBeenLastCalledWith({
      op: "learn_talent",
      id: TALENT_ID,
      level: 1,
    });
  });

  it("describes the blocked touch add badge reason", () => {
    stubPointer({ coarse: true });
    const onOp = vi.fn();
    renderTab({
      snapshot: withTalentLevels({ [TALENT_ID]: TALENT_POINTS }),
      onOp,
    });

    const badge = screen.getByTestId(`talent-add-${TALENT_ID}`);
    expect(badge).toHaveAccessibleDescription(/maximum/i);

    fireEvent.click(badge);
    expect(onOp).not.toHaveBeenCalled();
    expect(screen.getByTestId("talents-announcement")).toHaveTextContent(
      /maximum/i,
    );
  });

  it("exposes the touch contract test ids on the badge and detail remove", () => {
    stubPointer({ coarse: true });
    const view = renderTab({
      snapshot: withTalentLevels({ [TALENT_ID]: 1 }),
      onOp: vi.fn(),
    });

    fireEvent.click(
      screen.getByRole("button", { name: `Show ${TALENT_NAME} details` }),
    );

    expect(screen.getByTestId(`talent-add-${TALENT_ID}`)).toHaveClass(
      "talents-tile__touch-add",
    );
    expect(screen.getByTestId(`talent-remove-${TALENT_ID}`)).toHaveClass(
      "talents-level__step",
    );
    expect(view.container.querySelectorAll(`[data-testid="talent-add-${TALENT_ID}"]`))
      .toHaveLength(1);
    expect(
      view.container.querySelectorAll(`[data-testid="talent-remove-${TALENT_ID}"]`),
    ).toHaveLength(1);
  });

  it("adds and removes points with the detail level controls", () => {
    stubPointer({ hover: true });
    const onOp = vi.fn();
    renderTab({
      snapshot: withTalentLevels({ [TALENT_ID]: 2 }),
      onOp,
    });

    fireEvent.click(
      screen.getByRole("button", { name: `Show ${TALENT_NAME} details` }),
    );

    fireEvent.click(screen.getByTestId("talents-level-plus"));
    expect(onOp).toHaveBeenLastCalledWith({
      op: "set_talent",
      id: TALENT_ID,
      raw: 3,
    });

    fireEvent.click(screen.getByTestId("talents-level-minus"));
    expect(onOp).toHaveBeenLastCalledWith({
      op: "set_talent",
      id: TALENT_ID,
      raw: 1,
    });
  });

  it("disables and labels detail level controls at their boundaries", () => {
    stubPointer({ hover: true });
    const view = renderTab({
      snapshot: withTalentLevels({ [TALENT_ID]: TALENT_POINTS }),
      onOp: vi.fn(),
    });

    fireEvent.click(
      screen.getByRole("button", { name: `Show ${TALENT_NAME} details` }),
    );

    const plus = screen.getByTestId("talents-level-plus");
    expect(plus).toBeDisabled();
    expect(plus).toHaveAccessibleDescription(/maximum/i);
    expect(screen.getByTestId("talents-level-minus")).toBeEnabled();

    view.rerender(
      <TalentsTab
        catalog={catalog}
        snapshot={withTalentLevels({ [TALENT_ID]: 0 })}
        doc={doc}
        onOp={vi.fn()}
      />,
    );

    const minus = screen.getByTestId("talents-level-minus");
    expect(minus).toBeDisabled();
    expect(minus).toHaveAccessibleDescription(/no points to remove/i);
    expect(screen.getByTestId("talents-level-plus")).toBeEnabled();
  });

  it("enables protected last points in the detail controls", () => {
    stubPointer({ hover: true });
    const onOp = vi.fn();
    renderTab({
      catalog: catalogWithNoUnlearnLast(TALENT_ID),
      snapshot: withTalentLevels({ [TALENT_ID]: 1 }),
      onOp,
    });

    fireEvent.click(
      screen.getByRole("button", { name: `Show ${TALENT_NAME} details` }),
    );

    const minus = screen.getByTestId("talents-level-minus");
    expect(minus).toBeEnabled();
    expect(minus).not.toHaveAccessibleDescription(
      "Normally can't be unlearned.",
    );

    fireEvent.click(minus);
    expect(onOp).toHaveBeenLastCalledWith({
      op: "set_talent",
      id: TALENT_ID,
      raw: 0,
    });
  });

  it("drops detail pips and visible reasons but keeps the screen-reader reason", () => {
    stubPointer({ hover: true });
    renderTab({
      snapshot: withTalentLevels({ [TALENT_ID]: TALENT_POINTS }),
      onOp: vi.fn(),
    });

    fireEvent.click(
      screen.getByRole("button", { name: `Show ${TALENT_NAME} details` }),
    );

    const panel = document.querySelector('[data-panel="detail"]')!;
    expect(panel.querySelector(".talents-level__pips")).toBeNull();
    expect(panel.querySelector(".talents-level__pip")).toBeNull();
    expect(panel.querySelector(".talents-level__reason")).toBeNull();

    const plus = screen.getByTestId("talents-level-plus");
    expect(plus).toBeDisabled();
    expect(plus).toHaveAccessibleDescription(/maximum/i);

    const describedBy = plus.getAttribute("aria-describedby");
    expect(describedBy).not.toBeNull();
    const reason = document.getElementById(describedBy!);
    expect(reason).toHaveClass("talents-sr-only");
    expect(reason).toHaveTextContent(/maximum/i);
  });

  it("drops the panel and group headings while keeping their aria labels", () => {
    const { container } = renderTab();

    expect(container.querySelector(".talents-panel__title")).toBeNull();
    expect(container.querySelector(".talents-group__title")).toBeNull();
    expect(
      container.querySelector('.talents-group[aria-label="Class categories"]'),
    ).not.toBeNull();
    expect(
      container.querySelector('.talents-group[aria-label="Generic categories"]'),
    ).not.toBeNull();
    expect(
      screen.getByRole("region", { name: "Talent details" }),
    ).toBeInTheDocument();
  });

  it("renders the six stat icons in game order with static URLs and values", () => {
    const view = renderTab();

    const panel = view.container.querySelector<HTMLElement>(
      '[data-panel="stats"]',
    );
    expect(panel).not.toBeNull();
    expect(panel).toHaveClass("talents__panel--stats");
    expect(panel).toHaveAttribute("aria-label", "Stats");

    const rows = Array.from(
      panel!.querySelectorAll<HTMLElement>(".talents-stat"),
    );
    expect(rows.map((row) => row.dataset.stat)).toEqual([
      "str",
      "dex",
      "con",
      "mag",
      "wil",
      "cun",
    ]);

    const files = [
      "strength.png",
      "dexterity.png",
      "constitution.png",
      "magic.png",
      "willpower.png",
      "cunning.png",
    ];
    rows.forEach((row, index) => {
      const image = row.querySelector("img");
      expect(image?.getAttribute("src")).toBe(`/images/stats/${files[index]}`);
      expect(image?.getAttribute("alt")).toBe("");

      const value = row.querySelector<HTMLElement>(".talents-stat__value");
      expect(value).toHaveTextContent("12");
      expect(row.querySelector("input")).toBeNull();
    });

    // No visible stat labels or pool list in the rail.
    expect(screen.queryByText("Strength")).not.toBeInTheDocument();
    expect(panel!.querySelector(".talents-pools")).toBeNull();
    expect(screen.queryByTestId("talents-pools-summary")).not.toBeInTheDocument();

    expect(screen.getByTestId("stat-tile-str")).toHaveAccessibleName(
      /Add one to Strength/,
    );
  });

  it("reads stat values from the snapshot with the doc base fallback and shows both", () => {
    renderTab({
      snapshot: withContextStats({ str: 20 }),
      doc: withBaseStats({ str: 7, dex: 9 }),
    });

    expect(screen.getByTestId("stat-value-str")).toHaveTextContent("20 (7)");
    expect(screen.getByTestId("stat-value-dex")).toHaveTextContent("9 (9)");
  });

  it("prefers the vault's parenthesised base stats over the imported current stats", () => {
    renderTab({
      snapshot: withContextStats({ str: 20 }),
      doc: {
        ...doc,
        base: { ...doc.base, stats: { str: 20 }, base_stats: { str: 7 } },
      },
    });

    expect(screen.getByTestId("stat-value-str")).toHaveTextContent("20 (7)");
  });

  it("renders current and base together even when they are equal", () => {
    renderTab({
      snapshot: withContextStats({ str: 20, dex: 14 }),
      doc: withBaseStats({ str: 20, dex: 12 }),
    });

    expect(screen.getByTestId("stat-value-str")).toHaveTextContent("20 (20)");
    expect(screen.getByTestId("stat-value-dex")).toHaveTextContent("14 (12)");
  });

  it("formats integral stat values without a trailing .0", () => {
    renderTab({
      snapshot: withContextStats({ con: 13 }),
      doc: withBaseStats({ con: 13 }),
    });

    const value = screen.getByTestId("stat-value-con");
    expect(value).toHaveTextContent("13 (13)");
    expect(value.textContent).not.toContain(".0");
  });

  it("truncates genuine fractional stat values to integers", () => {
    renderTab({
      snapshot: withContextStats({ dex: 13.5, cun: 14.25 }),
      doc: withBaseStats({ dex: 13.5, cun: 14.25 }),
    });

    expect(screen.getByTestId("stat-value-dex")).toHaveTextContent(
      "13 (13)",
    );
    expect(screen.getByTestId("stat-value-cun")).toHaveTextContent(
      "14 (14)",
    );
  });

  it("truncates binary floating-point noise", () => {
    renderTab({
      snapshot: withContextStats({
        str: 13.000000000000002,
        dex: 13.500000000000002,
      }),
      doc: withBaseStats({ str: 13, dex: 13.5 }),
    });

    expect(screen.getByTestId("stat-value-str")).toHaveTextContent("13 (13)");
    expect(screen.getByTestId("stat-value-str").textContent).not.toContain(
      "000000000",
    );
    expect(screen.getByTestId("stat-value-dex")).toHaveTextContent(
      "13 (13)",
    );
  });

  it("centers the level controls around the readable value", () => {
    stubPointer({ hover: true });
    renderTab({ snapshot: withContextStats({ str: 20 }), hoverDelayMs: 0 });

    fireEvent.mouseEnter(screen.getByTestId("stat-tile-str"));

    const statControls = screen.getByTestId("stat-level-controls");
    expect(statControls).toHaveClass("talents-level");
    expect(
      statControls.querySelectorAll(".talents-level__step"),
    ).toHaveLength(2);

    fireEvent.click(
      screen.getByRole("button", { name: `Show ${TALENT_NAME} details` }),
    );

    expect(screen.getByTestId("talents-level-controls")).toHaveClass(
      "talents-level",
    );
  });

  it("adds and removes stats with set_stat ops on a fine pointer", () => {
    stubPointer({ hover: true });
    const onOp = vi.fn();
    renderTab({ snapshot: withContextStats({ str: 20 }), onOp });

    const tile = screen.getByTestId("stat-tile-str");
    fireEvent.click(tile);
    expect(onOp).toHaveBeenLastCalledWith({
      op: "set_stat",
      stat: "str",
      value: 21,
      field: "stats",
    });

    fireEvent.contextMenu(tile);
    expect(onOp).toHaveBeenLastCalledWith({
      op: "set_stat",
      stat: "str",
      value: 19,
      field: "stats",
    });

    fireEvent.keyDown(tile, { key: "Enter" });
    expect(onOp).toHaveBeenLastCalledWith({
      op: "set_stat",
      stat: "str",
      value: 21,
      field: "stats",
    });

    fireEvent.keyDown(tile, { key: "Delete" });
    expect(onOp).toHaveBeenLastCalledWith({
      op: "set_stat",
      stat: "str",
      value: 19,
      field: "stats",
    });

    fireEvent.click(screen.getByTestId("stat-level-plus"));
    expect(onOp).toHaveBeenLastCalledWith({
      op: "set_stat",
      stat: "str",
      value: 21,
      field: "stats",
    });

    fireEvent.click(screen.getByTestId("stat-level-minus"));
    expect(onOp).toHaveBeenLastCalledWith({
      op: "set_stat",
      stat: "str",
      value: 19,
      field: "stats",
    });
  });

  it("blocks stat adds at 100 and spends at a zero or negative pool", () => {
    stubPointer({ hover: true });
    const onOp = vi.fn();
    const view = renderTab({
      snapshot: withContextStatsAndPools({ str: 100 }, { stats: 10 }),
      onOp,
    });

    const tile = screen.getByTestId("stat-tile-str");
    fireEvent.click(tile);
    expect(onOp).not.toHaveBeenCalled();
    expect(screen.getByTestId("talents-announcement")).toHaveTextContent(
      /maximum/i,
    );

    view.rerender(
      <TalentsTab
        catalog={catalog}
        snapshot={withContextStatsAndPools({ str: 20 }, { stats: 0 })}
        doc={doc}
        onOp={onOp}
      />,
    );

    fireEvent.click(tile);
    expect(onOp).toHaveBeenLastCalledWith({
      op: "set_stat",
      stat: "str",
      value: 21,
      field: "stats",
    });

    onOp.mockClear();
    view.rerender(
      <TalentsTab
        catalog={catalog}
        snapshot={withContextStatsAndPools({ str: 20 }, { stats: -4 })}
        doc={doc}
        onOp={onOp}
      />,
    );

    fireEvent.click(tile);
    expect(onOp).toHaveBeenLastCalledWith({
      op: "set_stat",
      stat: "str",
      value: 21,
      field: "stats",
    });

    onOp.mockClear();
    view.rerender(
      <TalentsTab
        catalog={catalog}
        snapshot={withContextStatsAndPools({ str: 1 }, { stats: 10 })}
        doc={doc}
        onOp={onOp}
      />,
    );

    fireEvent.contextMenu(tile);
    expect(onOp).not.toHaveBeenCalled();
    expect(screen.getByTestId("talents-announcement")).toHaveTextContent(
      /minimum/i,
    );

    fireEvent.keyDown(tile, { key: "Backspace" });
    expect(onOp).not.toHaveBeenCalled();
  });

  it("previews a talent in the detail pane only after the hover delay", () => {
    vi.useFakeTimers();
    stubPointer({ hover: true });
    const onOp = vi.fn();
    renderTab({ onOp, hoverDelayMs: 240 });

    const tile = screen.getByTestId(`talents-talent-${TALENT_ID}`);
    fireEvent.mouseEnter(tile);

    expect(tile).not.toHaveAttribute("data-selected");
    act(() => vi.advanceTimersByTime(239));
    expect(tile).not.toHaveAttribute("data-selected");

    act(() => vi.advanceTimersByTime(1));
    expect(tile).toHaveAttribute("data-selected", "true");
    expect(
      screen.getByRole("region", { name: "Talent details" }),
    ).toBeInTheDocument();
    expect(screen.getByTestId("talents-level-controls")).toHaveTextContent(
      `0 / ${TALENT_POINTS}`,
    );
    expect(onOp).not.toHaveBeenCalled();
  });

  it("selects a talent immediately on keyboard focus", () => {
    vi.useFakeTimers();
    renderTab({ hoverDelayMs: 500 });

    const button = screen.getByTestId(`talent-tile-${TALENT_ID}`);
    fireEvent.focus(button);

    expect(screen.getByTestId(`talents-talent-${TALENT_ID}`)).toHaveAttribute(
      "data-selected",
      "true",
    );
    expect(vi.getTimerCount()).toBe(0);
  });

  it("cancels a pending hover preview when the pointer leaves", () => {
    vi.useFakeTimers();
    stubPointer({ hover: true });
    renderTab({ hoverDelayMs: 300 });

    const tile = screen.getByTestId(`talents-talent-${TALENT_ID}`);
    fireEvent.mouseEnter(tile);
    fireEvent.mouseLeave(tile);
    act(() => vi.advanceTimersByTime(300));

    expect(tile).not.toHaveAttribute("data-selected");
    expect(vi.getTimerCount()).toBe(0);
  });

  it("cancels a pending hover preview on unmount", () => {
    vi.useFakeTimers();
    stubPointer({ hover: true });
    const view = renderTab({ hoverDelayMs: 300 });

    fireEvent.mouseEnter(screen.getByTestId(`talents-talent-${TALENT_ID}`));
    expect(vi.getTimerCount()).toBe(1);

    view.unmount();
    expect(vi.getTimerCount()).toBe(0);
    act(() => vi.advanceTimersByTime(300));
  });

  it("delays previews for unlearned-category tiles", () => {
    vi.useFakeTimers();
    stubPointer({ hover: true });
    renderTab({ hoverDelayMs: 300 });

    fireEvent.click(screen.getByTestId("talents-unlearned-toggle-class"));
    const tile = screen.getByTestId(
      `talents-talent-${UNKNOWN_CLASS_TALENT_ID}`,
    );

    fireEvent.mouseEnter(tile);
    expect(tile).not.toHaveAttribute("data-selected");
    act(() => vi.advanceTimersByTime(299));
    expect(tile).not.toHaveAttribute("data-selected");

    act(() => vi.advanceTimersByTime(1));
    expect(tile).toHaveAttribute("data-selected", "true");
  });

  it("selects the stat detail on immediate hover and focus without changing its value", () => {
    const onOp = vi.fn();
    renderTab({ snapshot: withContextStats({ str: 20 }), onOp, hoverDelayMs: 0 });

    fireEvent.mouseEnter(screen.getByTestId("stat-tile-str"));
    expect(
      screen.getByRole("region", { name: "Stat details" }),
    ).toBeInTheDocument();
    expect(screen.getByTestId("stat-level-controls")).toHaveTextContent("20");
    expect(screen.getByTestId("stat-detail-description")).toHaveTextContent(
      /Strength defines your character's ability/,
    );

    fireEvent.focus(screen.getByTestId("stat-tile-dex"));
    expect(screen.getByTestId("stat-detail-description")).toHaveTextContent(
      /Dexterity defines your character's ability/,
    );
    expect(onOp).not.toHaveBeenCalled();
  });

  it("waits for the hover delay before previewing a stat and cancels on leave", () => {
    vi.useFakeTimers();
    stubPointer({ hover: true });
    const onOp = vi.fn();
    renderTab({
      snapshot: withContextStats({ str: 20 }),
      onOp,
      hoverDelayMs: 200,
    });

    fireEvent.mouseEnter(screen.getByTestId("stat-tile-str"));
    expect(
      screen.queryByRole("region", { name: "Stat details" }),
    ).not.toBeInTheDocument();

    act(() => vi.advanceTimersByTime(199));
    expect(
      screen.queryByRole("region", { name: "Stat details" }),
    ).not.toBeInTheDocument();

    act(() => vi.advanceTimersByTime(1));
    expect(
      screen.getByRole("region", { name: "Stat details" }),
    ).toBeInTheDocument();
    expect(screen.getByTestId("stat-level-controls")).toHaveTextContent("20");

    fireEvent.mouseLeave(screen.getByTestId("stat-row-str"));
    fireEvent.mouseEnter(screen.getByTestId("stat-row-dex"));
    fireEvent.mouseLeave(screen.getByTestId("stat-row-dex"));
    act(() => vi.advanceTimersByTime(200));

    expect(screen.getByTestId("stat-level-controls")).toHaveTextContent("20");
    expect(onOp).not.toHaveBeenCalled();
  });

  it("selects a stat immediately on keyboard focus with a hover delay", () => {
    vi.useFakeTimers();
    renderTab({ snapshot: withContextStats({ str: 20 }), hoverDelayMs: 500 });

    fireEvent.focus(screen.getByTestId("stat-tile-str"));

    expect(screen.getByTestId("stat-level-controls")).toHaveTextContent("20");
    expect(vi.getTimerCount()).toBe(0);
  });

  it("opens the stat detail on a coarse tap and adds from the footer +", () => {
    stubPointer({ coarse: true });
    const onOp = vi.fn();
    const view = renderTab({
      snapshot: withContextStats({ str: 20 }),
      onOp,
    });

    const add = screen.getByTestId("stat-add-str");
    expect(add).toHaveClass("talents-stat__touch-add");

    fireEvent.click(screen.getByTestId("stat-tile-str"));
    expect(onOp).not.toHaveBeenCalled();
    expect(
      view.container.querySelector('[data-panel="detail"]'),
    ).toHaveAttribute("data-active", "true");
    expect(screen.getByTestId("stat-level-controls")).toBeInTheDocument();
    expect(screen.getByTestId("stat-remove-str")).toHaveClass(
      "talents-level__step",
    );

    fireEvent.click(add);
    expect(onOp).toHaveBeenLastCalledWith({
      op: "set_stat",
      stat: "str",
      value: 21,
      field: "stats",
    });

    fireEvent.click(screen.getByTestId("stat-remove-str"));
    expect(onOp).toHaveBeenLastCalledWith({
      op: "set_stat",
      stat: "str",
      value: 19,
      field: "stats",
    });
  });

  it("returns to talent detail when a talent is selected from a stat", () => {
    stubPointer({ hover: true });
    renderTab({ hoverDelayMs: 0 });

    fireEvent.mouseEnter(screen.getByTestId("stat-tile-str"));
    expect(screen.getByTestId("stat-level-controls")).toBeInTheDocument();

    fireEvent.click(
      screen.getByRole("button", { name: `Show ${TALENT_NAME} details` }),
    );

    expect(screen.queryByTestId("stat-level-controls")).not.toBeInTheDocument();
    expect(screen.getByTestId("talents-level-controls")).toBeInTheDocument();
    expect(
      screen.getByRole("region", { name: "Talent details" }),
    ).toBeInTheDocument();
  });

  it("keeps Stats / Class / Generic / Details tabs on compact viewports without a pool summary", () => {
    stubPointer({ compact: true });
    const view = renderTab();

    expect(view.container.querySelectorAll(".talents__step-button")).toHaveLength(
      4,
    );
    expect(screen.getByRole("button", { name: "Stats" })).toHaveAttribute(
      "aria-current",
      "step",
    );
    expect(
      screen.getByRole("button", { name: "Class" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Generic" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Details" }),
    ).toBeInTheDocument();

    // The compact stepper is four tabs only: no step numbers and no Back/Next.
    expect(view.container.querySelector(".talents__step-number")).toBeNull();
    expect(view.container.querySelector(".talents__step-nav")).toBeNull();
    expect(
      screen.queryByRole("button", { name: "Back" }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Next" }),
    ).not.toBeInTheDocument();

    expect(screen.queryByTestId("talents-pools-summary")).not.toBeInTheDocument();
    expect(view.container.querySelector(".talents__pool-summary")).toBeNull();
    expect(view.container.querySelector(".talents-pools")).toBeNull();
  });

  it("keeps four tabs and the Stats panel on desktop", () => {
    stubPointer({ hover: true });
    const view = renderTab();

    expect(view.container.querySelectorAll(".talents__step-button")).toHaveLength(
      4,
    );
    expect(screen.queryByTestId("talents-pools-summary")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Stats" })).toHaveAttribute(
      "aria-current",
      "step",
    );
    expect(view.container.querySelector(".talents__step-number")).toBeNull();
    expect(view.container.querySelector(".talents__step-nav")).toBeNull();
    expect(
      view.container.querySelector('[data-panel="stats"]'),
    ).toHaveAttribute("data-active", "true");
  });

  it("opens the shared category pane from the category name button", () => {
    const view = renderTab();

    fireEvent.click(
      screen.getByTestId(`talents-category-name-${CATEGORY_ID}`),
    );

    const pane = screen.getByLabelText("Talent category");
    expect(pane).toHaveAttribute("data-category-id", CATEGORY_ID);
    expect(pane).toHaveTextContent("combat training");
    expect(screen.queryByTestId("talents-level-controls")).not.toBeInTheDocument();
    expect(
      view.container.querySelector('[data-panel="detail"]'),
    ).toHaveAttribute("data-active", "true");
    expect(screen.getByTestId(`talents-category-${CATEGORY_ID}`)).toHaveAttribute(
      "data-category-selected",
      "true",
    );
  });

  it("returns to talent detail when a talent is selected from the category pane", () => {
    renderTab();

    fireEvent.click(
      screen.getByTestId(`talents-category-name-${CATEGORY_ID}`),
    );
    const pane = screen.getByLabelText("Talent category");
    fireEvent.click(within(pane).getByRole("button", { name: TALENT_NAME }));

    expect(screen.queryByLabelText("Talent category")).not.toBeInTheDocument();
    expect(screen.getByTestId("talents-level-controls")).toBeInTheDocument();
    expect(
      screen.getByRole("region", { name: "Talent details" }),
    ).toBeInTheDocument();
  });

  it("clears the category pane when a stat is selected or previewed", () => {
    renderTab({ hoverDelayMs: 0 });

    fireEvent.click(
      screen.getByTestId(`talents-category-name-${CATEGORY_ID}`),
    );
    expect(screen.getByLabelText("Talent category")).toBeInTheDocument();

    fireEvent.mouseEnter(screen.getByTestId("stat-tile-str"));

    expect(screen.queryByLabelText("Talent category")).not.toBeInTheDocument();
    expect(screen.getByTestId("stat-level-controls")).toBeInTheDocument();
    expect(
      screen.getByRole("region", { name: "Stat details" }),
    ).toBeInTheDocument();
  });

  it("invests and refunds category mastery within the default and cap bounds", () => {
    const onOp = vi.fn();
    const view = renderTab({ onOp });

    fireEvent.click(
      screen.getByTestId(`talents-category-name-${CATEGORY_ID}`),
    );

    expect(screen.getByTestId("category-mastery-control")).toHaveTextContent(
      "×1.0",
    );
    expect(screen.getByTestId("category-mastery-minus")).toBeDisabled();
    expect(screen.getByTestId("category-mastery-plus")).toBeEnabled();

    fireEvent.click(screen.getByTestId("category-mastery-plus"));
    expect(onOp).toHaveBeenLastCalledWith({
      op: "set_mastery",
      id: CATEGORY_ID,
      mastery: 1.2,
    });

    view.rerender(
      <TalentsTab
        catalog={catalog}
        snapshot={withTalentLevels({})}
        doc={withMasteryOverride(CATEGORY_ID, 1.2)}
        onOp={onOp}
      />,
    );

    expect(screen.getByTestId("category-mastery-control")).toHaveTextContent(
      "×1.2",
    );
    expect(screen.getByTestId("category-mastery-plus")).toBeDisabled();
    expect(screen.getByTestId("category-mastery-minus")).toBeEnabled();

    fireEvent.click(screen.getByTestId("category-mastery-minus"));
    expect(onOp).toHaveBeenLastCalledWith({
      op: "set_mastery",
      id: CATEGORY_ID,
      mastery: 1,
    });
  });

  it("clamps a refund to the saved default mastery", () => {
    const onOp = vi.fn();
    renderTab({ doc: withMasteryOverride(CATEGORY_ID, 1.1), onOp });

    fireEvent.click(
      screen.getByTestId(`talents-category-name-${CATEGORY_ID}`),
    );
    fireEvent.click(screen.getByTestId("category-mastery-minus"));

    expect(onOp).toHaveBeenLastCalledWith({
      op: "set_mastery",
      id: CATEGORY_ID,
      mastery: 1,
    });
  });

  it("replaces the mastery hint with a refund menu item above the default", () => {
    const onOp = vi.fn();
    renderTab({ doc: withMasteryOverride(CATEGORY_ID, 1.2), onOp });

    fireEvent.click(screen.getByTestId(`talents-overflow-${CATEGORY_ID}`));

    expect(screen.queryByText("Mastery already increased")).not.toBeInTheDocument();
    expect(screen.queryByTestId(`talents-mastery-${CATEGORY_ID}`)).not.toBeInTheDocument();
    const refund = screen.getByTestId(`talents-refund-${CATEGORY_ID}`);
    expect(refund).toHaveTextContent(/^Refund cat point \(-0\.2\)$/);

    fireEvent.click(refund);
    expect(onOp).toHaveBeenLastCalledWith({
      op: "set_mastery",
      id: CATEGORY_ID,
      mastery: 1,
    });
  });

  it("does not offer a refund at the saved default mastery", () => {
    renderTab();

    fireEvent.click(screen.getByTestId(`talents-overflow-${CATEGORY_ID}`));

    expect(
      screen.queryByTestId(`talents-refund-${CATEGORY_ID}`),
    ).not.toBeInTheDocument();
    expect(screen.getByTestId(`talents-mastery-${CATEGORY_ID}`)).toHaveTextContent(
      /^Invest cat point \(\+0\.2\)$/,
    );
  });

  it("copies the full Talents category URL without navigating", async () => {
    renderTab();

    fireEvent.click(
      screen.getByTestId(`talents-category-name-${CATEGORY_ID}`),
    );
    const categoryHash = window.location.hash;
    expect(categoryHash).toBe(talentsCategoryHref(CATEGORY_ID));
    const pane = screen.getByLabelText("Talent category");
    const menuLabel = "More actions for combat training category";

    fireEvent.click(within(pane).getByRole("button", { name: menuLabel }));
    fireEvent.click(screen.getByRole("menuitem", { name: "Copy deep link" }));

    await waitFor(() =>
      expect(copyTextMock).toHaveBeenCalledWith(
        fullLink(talentsCategoryHref(CATEGORY_ID)),
      ),
    );
    expect(showToastMock).toHaveBeenCalledWith("Link copied.", {
      tone: "success",
    });
    expect(window.location.hash).toBe(categoryHash);

    fireEvent.click(within(pane).getByRole("button", { name: menuLabel }));
    fireEvent.click(screen.getByRole("menuitem", { name: "View in Search" }));
    expect(window.location.hash).toBe(categoryHref(CATEGORY_ID));
  });

  it("shows the exact copy error and a prompt fallback when copying fails", async () => {
    const promptMock = vi.spyOn(window, "prompt").mockReturnValue(null);
    copyTextMock.mockResolvedValue({
      ok: false,
      text: talentsCategoryHref(CATEGORY_ID),
    });
    renderTab();

    fireEvent.click(
      screen.getByTestId(`talents-category-name-${CATEGORY_ID}`),
    );
    const pane = screen.getByLabelText("Talent category");
    fireEvent.click(
      within(pane).getByRole("button", {
        name: "More actions for combat training category",
      }),
    );
    fireEvent.click(screen.getByRole("menuitem", { name: "Copy deep link" }));

    await waitFor(() =>
      expect(showToastMock).toHaveBeenCalledWith("Couldn't copy link.", {
        tone: "error",
      }),
    );
    expect(promptMock).toHaveBeenCalledWith(
      "Copy this link",
      fullLink(talentsCategoryHref(CATEGORY_ID)),
    );
    promptMock.mockRestore();
  });

  it("copies the Talents talent link and opens the talent in Search", async () => {
    renderTab();

    fireEvent.click(
      screen.getByTestId(`talents-category-name-${CATEGORY_ID}`),
    );
    const pane = screen.getByLabelText("Talent category");
    const menuLabel = `More actions for ${TALENT_NAME}`;

    fireEvent.click(within(pane).getByRole("button", { name: menuLabel }));
    fireEvent.click(screen.getByRole("menuitem", { name: "Copy deep link" }));

    await waitFor(() =>
      expect(copyTextMock).toHaveBeenCalledWith(
        fullLink(talentsTalentHref(TALENT_ID)),
      ),
    );
    expect(showToastMock).toHaveBeenCalledWith("Link copied.", {
      tone: "success",
    });

    fireEvent.click(within(pane).getByRole("button", { name: menuLabel }));
    fireEvent.click(screen.getByRole("menuitem", { name: "View in Search" }));
    expect(window.location.hash).toBe(talentHref(TALENT_ID));
  });

  it("selects a deep-linked talent after the board loads", () => {
    const view = renderTab({ initialTalentId: TALENT_ID });

    expect(screen.getByTestId(`talents-talent-${TALENT_ID}`)).toHaveAttribute(
      "data-selected",
      "true",
    );
    expect(screen.getByTestId("talents-level-controls")).toBeInTheDocument();
    expect(
      view.container.querySelector('[data-panel="detail"]'),
    ).toHaveAttribute("data-active", "true");
  });

  it("selects a deep-linked category after the board loads", () => {
    renderTab({ initialCategoryId: CATEGORY_ID });

    const pane = screen.getByLabelText("Talent category");
    expect(pane).toHaveAttribute("data-category-id", CATEGORY_ID);
    expect(pane).toHaveTextContent("combat training");
    expect(
      screen.queryByTestId("talents-level-controls"),
    ).not.toBeInTheDocument();
  });

  it("shows a not-found state for an unknown talent and clears the old view", () => {
    const view = renderTab({ initialTalentId: TALENT_ID });
    expect(screen.getByTestId("talents-level-controls")).toBeInTheDocument();

    view.rerender(
      <TalentsTab
        catalog={catalog}
        snapshot={withTalentLevels({})}
        doc={doc}
        onOp={vi.fn()}
        initialTalentId="T_MISSING"
      />,
    );

    expect(screen.getByTestId("talents-not-found")).toHaveTextContent(
      /Talent “T_MISSING” was not found on the Talents page/,
    );
    expect(
      screen.queryByTestId("talents-level-controls"),
    ).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Talent category")).not.toBeInTheDocument();
  });

  it("shows a not-found state for an unknown category", () => {
    renderTab({ initialCategoryId: "not/a/category" });

    expect(screen.getByTestId("talents-not-found")).toHaveTextContent(
      /Category “not\/a\/category” was not found on the Talents page/,
    );
    expect(screen.queryByLabelText("Talent category")).not.toBeInTheDocument();
  });

  it("syncs the selection when the deep-link target changes on Back/Forward", () => {
    const view = renderTab({ initialTalentId: TALENT_ID });
    expect(screen.getByTestId("talents-level-controls")).toBeInTheDocument();

    view.rerender(
      <TalentsTab
        catalog={catalog}
        snapshot={withTalentLevels({})}
        doc={doc}
        onOp={vi.fn()}
        initialCategoryId={CATEGORY_ID}
      />,
    );
    expect(screen.getByLabelText("Talent category")).toHaveAttribute(
      "data-category-id",
      CATEGORY_ID,
    );

    view.rerender(
      <TalentsTab
        catalog={catalog}
        snapshot={withTalentLevels({})}
        doc={doc}
        onOp={vi.fn()}
        initialTalentId={TALENT_ID}
      />,
    );
    expect(screen.getByTestId("talents-level-controls")).toBeInTheDocument();
    expect(screen.queryByLabelText("Talent category")).not.toBeInTheDocument();
  });

  it("disables category pane mastery for a deep-linked unlearned category", () => {
    const onOp = vi.fn();
    renderTab({
      initialCategoryId: UNKNOWN_CLASS_CATEGORY.id,
      onOp,
    });

    expect(screen.getByLabelText("Talent category")).toHaveAttribute(
      "data-category-id",
      UNKNOWN_CLASS_CATEGORY.id,
    );
    expect(screen.getByTestId("category-mastery-plus")).toBeDisabled();
    expect(screen.getByTestId("category-mastery-minus")).toBeDisabled();

    fireEvent.click(screen.getByTestId("category-mastery-plus"));
    fireEvent.click(screen.getByTestId("category-mastery-minus"));
    expect(onOp).not.toHaveBeenCalled();
  });

  it("copies the Talents talent link from the detail menu and opens Search", async () => {
    renderTab({ initialTalentId: TALENT_ID });

    const menuLabel = `More actions for ${TALENT_NAME}`;
    fireEvent.click(screen.getByRole("button", { name: menuLabel }));
    fireEvent.click(screen.getByRole("menuitem", { name: "Copy deep link" }));

    await waitFor(() =>
      expect(copyTextMock).toHaveBeenCalledWith(
        fullLink(talentsTalentHref(TALENT_ID)),
      ),
    );
    expect(showToastMock).toHaveBeenCalledWith("Link copied.", {
      tone: "success",
    });

    fireEvent.click(screen.getByRole("button", { name: menuLabel }));
    fireEvent.click(screen.getByRole("menuitem", { name: "View in Search" }));
    expect(window.location.hash).toBe(talentHref(TALENT_ID));
  });

  it("writes the Talents deep links on committed talent and category clicks", () => {
    renderTab();

    fireEvent.click(
      screen.getByRole("button", { name: `Show ${TALENT_NAME} details` }),
    );
    expect(window.location.hash).toBe(talentsTalentHref(TALENT_ID));

    fireEvent.click(
      screen.getByTestId(`talents-category-name-${CATEGORY_ID}`),
    );
    expect(window.location.hash).toBe(talentsCategoryHref(CATEGORY_ID));
  });

  it("keeps the prior talent entry when a stat is selected", async () => {
    stubPointer({ coarse: true });
    window.history.replaceState(null, "", "#/talents");
    renderTab();

    fireEvent.click(
      screen.getByRole("button", { name: `Show ${TALENT_NAME} details` }),
    );
    await waitFor(() =>
      expect(window.location.hash).toBe(talentsTalentHref(TALENT_ID)),
    );

    // The stat commit pushes `#/talents`; it must not replace the talent entry.
    fireEvent.click(screen.getByTestId("stat-tile-str"));
    expect(window.location.hash).toBe("#/talents");

    window.history.back();
    await waitFor(() =>
      expect(window.location.hash).toBe(talentsTalentHref(TALENT_ID)),
    );
  });

  it("does not push history for hover previews", () => {
    vi.useFakeTimers();
    stubPointer({ hover: true });
    const push = vi.spyOn(window.history, "pushState");
    const hashBefore = window.location.hash;

    renderTab({ hoverDelayMs: 200 });

    const tile = screen.getByTestId(`talents-talent-${TALENT_ID}`);
    fireEvent.mouseEnter(tile);
    act(() => vi.advanceTimersByTime(200));

    expect(tile).toHaveAttribute("data-selected", "true");
    expect(push).not.toHaveBeenCalled();
    expect(window.location.hash).toBe(hashBefore);
    push.mockRestore();
  });
});
