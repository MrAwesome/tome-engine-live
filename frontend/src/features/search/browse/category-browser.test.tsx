import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import catalogJson from "../../../../fixtures/catalog.json";
import lateFireJson from "../../../../fixtures/preset-late-category-spell-fire.json";
import lateIndexJson from "../../../../fixtures/preset-late.json";
import type {
  Catalog,
  PresetCategory,
  PresetContext,
  PresetIndex,
} from "../../../lib/types";
import {
  CategoryBrowser,
  type BrowseCategoryLoader,
  type CategoryBrowserProps,
} from "./category-browser";
import {
  buildBrowseRows,
  buildBrowseTree,
  flattenCategories,
} from "./category-tree";
import { isAdvancedCategory } from "../filters/availability";

const catalog = catalogJson as unknown as Catalog;
const lateIndex = lateIndexJson as unknown as PresetIndex;
const lateFire = lateFireJson as unknown as PresetCategory;

function errorLoader() {
  return vi.fn<BrowseCategoryLoader>(async () => ({
    status: "error",
    error: { error: "not loaded in this test", code: "test" },
  }));
}

function renderBrowser(overrides: Partial<CategoryBrowserProps> = {}) {
  const props: CategoryBrowserProps = {
    catalog,
    index: lateIndex,
    context: "late",
    loadCategory: errorLoader(),
    ...overrides,
  };
  return render(<CategoryBrowser {...props} />);
}

describe("buildBrowseTree", () => {
  it("groups the preset index by category type without losing visible categories", () => {
    const tree = buildBrowseTree(catalog, lateIndex);
    const types = tree.map((group) => group.type);
    const visible = lateIndex.categories.filter(
      (category) => !isAdvancedCategory(category.id),
    );

    expect(new Set(types).size).toBe(types.length);
    expect(flattenCategories(tree)).toHaveLength(visible.length);

    const rows = buildBrowseRows(tree, {
      expanded: new Set(),
      bodies: {},
      context: "late",
    });
    expect(rows.filter((row) => row.kind === "category")).toHaveLength(
      visible.length,
    );
    expect(rows.some((row) => row.kind === "body")).toBe(false);
  });

  it("skips index categories that declare no talents", () => {
    const indexWithEmpty: PresetIndex = {
      ...lateIndex,
      categories: [
        ...lateIndex.categories,
        {
          id: "cunning/stealth-base",
          name: "stealth",
          type: "cunning",
          generic: false,
          talentCount: 0,
          bundle: "category/cunning-stealth-base.json",
        },
      ],
    };

    const ids = flattenCategories(buildBrowseTree(catalog, indexWithEmpty)).map(
      (category) => category.id,
    );
    expect(ids).not.toContain("cunning/stealth-base");
  });

  it("hides advanced families by default and restores them for advanced search", () => {
    const hiddenIds = [
      "misc/objects",
      "other/objects",
      "inscriptions/implants",
      "inscriptions/infusions",
      "inscriptions/runes",
      "inscriptions/taints",
    ];
    const indexWithOther: PresetIndex = {
      ...lateIndex,
      categories: [
        ...lateIndex.categories,
        {
          id: "other/objects",
          name: "object powers",
          type: "other",
          generic: false,
          talentCount: 1,
          bundle: "category/other-objects.json",
        },
      ],
    };

    const defaultIds = new Set(
      flattenCategories(buildBrowseTree(catalog, indexWithOther)).map(
        (category) => category.id,
      ),
    );
    for (const id of hiddenIds) {
      expect(defaultIds.has(id)).toBe(false);
    }

    const advancedIds = new Set(
      flattenCategories(
        buildBrowseTree(catalog, indexWithOther, { includeAdvanced: true }),
      ).map((category) => category.id),
    );
    for (const id of hiddenIds) {
      expect(advancedIds.has(id)).toBe(true);
    }
  });
});

describe("CategoryBrowser", () => {
  it("windows 100+ categories and mounts no talents while collapsed", () => {
    expect(lateIndex.categories.length).toBeGreaterThan(100);
    const loadCategory = errorLoader();

    renderBrowser({ viewportHeight: 600, loadCategory });

    const mountedCategories = screen.getAllByTestId(/^browse-category-row-/);
    expect(mountedCategories.length).toBeGreaterThan(0);
    expect(mountedCategories.length).toBeLessThan(100);
    expect(screen.queryAllByTestId(/^browse-talent-/)).toHaveLength(0);
    expect(loadCategory).not.toHaveBeenCalled();

    const lastCategory = lateIndex.categories[lateIndex.categories.length - 1];
    expect(
      screen.queryByTestId(`browse-category-row-${lastCategory.id}`),
    ).not.toBeInTheDocument();
  });

  it("keeps expansion state when the preset context changes", async () => {
    const calls: Array<[PresetContext, string]> = [];
    const loadCategory = vi.fn<BrowseCategoryLoader>(async (context, categoryId) => {
      calls.push([context, categoryId]);
      if (categoryId === lateFire.category.id) {
        return { status: "ready", data: lateFire };
      }
      return {
        status: "error",
        error: { error: `missing ${categoryId}`, code: "unknown_category" },
      };
    });

    const view = renderBrowser({ viewportHeight: 100_000, loadCategory });
    const fireButton = screen.getByTestId("browse-category-spell/fire");

    expect(fireButton).toHaveAttribute("aria-expanded", "false");
    fireEvent.click(fireButton);
    expect(fireButton).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByTestId("browse-body-spell/fire")).toBeInTheDocument();
    expect(await screen.findByTestId("browse-talent-T_FLAME")).toBeInTheDocument();

    const adeptIndex: PresetIndex = { ...lateIndex, adept: true };
    view.rerender(
      <CategoryBrowser
        catalog={catalog}
        index={adeptIndex}
        context="late-adept"
        loadCategory={loadCategory}
        viewportHeight={100_000}
      />,
    );

    expect(screen.getByTestId("browse-category-spell/fire")).toHaveAttribute(
      "aria-expanded",
      "true",
    );
    // The previous context's rows stay mounted until the new bundle resolves.
    expect(screen.getByTestId("browse-talent-T_FLAME")).toBeInTheDocument();
    expect(screen.queryByText("Loading talents…")).not.toBeInTheDocument();
    await waitFor(() => {
      expect(calls).toContainEqual(["late-adept", "spell/fire"]);
    });

    fireEvent.click(screen.getByTestId("browse-category-spell/fire"));
    expect(screen.getByTestId("browse-category-spell/fire")).toHaveAttribute(
      "aria-expanded",
      "false",
    );

    view.rerender(
      <CategoryBrowser
        catalog={catalog}
        index={lateIndex}
        context="late"
        loadCategory={loadCategory}
        viewportHeight={100_000}
      />,
    );
    expect(screen.getByTestId("browse-category-spell/fire")).toHaveAttribute(
      "aria-expanded",
      "false",
    );
  });

  it("reveals a deep-linked category without an initialExpanded list", async () => {
    const loadCategory = vi.fn<BrowseCategoryLoader>(async () => ({
      status: "ready",
      data: lateFire,
    }));

    renderBrowser({
      viewportHeight: 200,
      loadCategory,
      revealCategoryId: "spell/fire",
    });

    // spell/fire is below the initial virtualised window; the reveal must both
    // expand it and move the window so the category header is visible.
    expect(
      await screen.findByTestId("browse-talent-T_FLAME"),
    ).toBeInTheDocument();
    expect(screen.getByTestId("browse-category-spell/fire")).toHaveAttribute(
      "aria-expanded",
      "true",
    );
  });

  it("re-reveals the same category when its reveal version changes", async () => {
    const loadCategory = vi.fn<BrowseCategoryLoader>(async () => ({
      status: "ready",
      data: lateFire,
    }));
    const view = renderBrowser({
      viewportHeight: 200,
      loadCategory,
      revealCategoryId: "spell/fire",
      revealVersion: 0,
    });

    const category = await screen.findByTestId("browse-category-spell/fire");
    await waitFor(() => expect(category).toHaveAttribute("aria-expanded", "true"));
    fireEvent.click(category);
    await waitFor(() =>
      expect(category).toHaveAttribute("aria-expanded", "false"),
    );

    view.rerender(
      <CategoryBrowser
        catalog={catalog}
        index={lateIndex}
        context="late"
        loadCategory={loadCategory}
        viewportHeight={200}
        revealCategoryId="spell/fire"
        revealVersion={1}
      />,
    );

    await waitFor(() =>
      expect(category).toHaveAttribute("aria-expanded", "true"),
    );
    expect(
      await screen.findByTestId("browse-talent-T_FLAME"),
    ).toBeInTheDocument();
  });

  it("shows character raw talent levels instead of the preset bundle levels", async () => {
    const loadCategory = vi.fn<BrowseCategoryLoader>(async () => ({
      status: "ready",
      data: lateFire,
    }));

    renderBrowser({
      viewportHeight: 100_000,
      loadCategory,
      talentLevels: { T_FLAME: 3 },
    });

    fireEvent.click(screen.getByTestId("browse-category-spell/fire"));
    const flame = await screen.findByTestId("browse-talent-T_FLAME");
    const unlearned = screen.getByTestId("browse-talent-T_FIREFLASH");

    expect(flame.querySelector(".browse-talent__level")).toHaveTextContent(
      "3/5",
    );
    expect(flame.querySelector(".browse-talent__level")).toHaveAttribute(
      "aria-label",
      "talent level 3 of 5",
    );
    expect(unlearned.querySelector(".browse-talent__level")).toHaveTextContent(
      "_/5",
    );
  });

  it("hides preset talents whose display name is the raw engine id", async () => {
    const named = lateFire.talents[0];
    const preset: PresetCategory = {
      ...lateFire,
      category: {
        ...lateFire.category,
        id: "base/race",
        name: "race",
        type: "base",
        talentIds: ["T_YEEK_ID", "T_SHERTUL_FORTRESS_BEAM"],
      },
      talents: [
        { ...named, id: "T_YEEK_ID", name: "Knowledge of the Way" },
        {
          ...named,
          id: "T_SHERTUL_FORTRESS_BEAM",
          name: "T_SHERTUL_FORTRESS_BEAM",
        },
      ],
    };
    const loadCategory = vi.fn<BrowseCategoryLoader>(async () => ({
      status: "ready",
      data: preset,
    }));

    renderBrowser({ viewportHeight: 100_000, loadCategory });
    fireEvent.click(screen.getByTestId("browse-category-base/race"));

    expect(
      await screen.findByTestId("browse-talent-T_YEEK_ID"),
    ).toBeInTheDocument();
    expect(
      screen.queryByTestId("browse-talent-T_SHERTUL_FORTRESS_BEAM"),
    ).not.toBeInTheDocument();
  });

  it("renders optional and class source badges", () => {
    const optionalCategory = flattenCategories(
      buildBrowseTree(catalog, lateIndex),
    ).find((category) => category.sourceKinds.some((kind) => kind.startsWith("optional-")));

    expect(optionalCategory).toBeDefined();

    renderBrowser({ viewportHeight: 100_000 });

    expect(
      screen.getByTestId(`browse-source-${optionalCategory!.id}`),
    ).toHaveTextContent(/Optional/i);
    expect(screen.getByTestId("browse-source-spell/fire")).toHaveTextContent(
      "Class",
    );
  });

  it("keeps the parasite category name and relabels only its trainer badge", () => {
    renderBrowser({ viewportHeight: 100_000 });

    const parasite = screen.getByTestId("browse-category-race/parasite");
    expect(parasite.querySelector(".browse-category__name")).toHaveTextContent(
      "parasite",
    );
    expect(screen.getByTestId("browse-source-race/parasite")).toHaveTextContent(
      "Optional · omnomnom",
    );
    expect(
      screen.getByTestId("browse-source-race/parasite"),
    ).not.toHaveTextContent("trainer");
    expect(screen.getByTestId("browse-source-corruption/hexes")).toHaveTextContent(
      /quest/i,
    );
    expect(
      screen.queryByTestId("browse-category-row-misc/objects"),
    ).not.toBeInTheDocument();
  });

  it("shows 28px category previews and a 40px talent icon before each expanded row", async () => {
    const loadCategory = vi.fn<BrowseCategoryLoader>(async () => ({
      status: "ready",
      data: lateFire,
    }));
    const iconUrl = (image: string) => `/images/talents/${image}`;

    renderBrowser({
      viewportHeight: 100_000,
      loadCategory,
      iconUrl,
      onSelectTalent: vi.fn(),
    });

    const fireButton = screen.getByTestId("browse-category-spell/fire");
    const preview = fireButton.querySelector<HTMLImageElement>(
      ".browse-category__icon img",
    );
    expect(preview).not.toBeNull();
    expect(preview).toHaveAttribute("src", "/images/talents/flame.png");
    expect(preview).toHaveAttribute("width", "28");
    expect(preview).toHaveAttribute("height", "28");
    expect(preview).toHaveAttribute("loading", "lazy");
    expect(preview).toHaveAttribute("decoding", "async");

    fireEvent.click(fireButton);
    const flame = await screen.findByTestId("browse-talent-T_FLAME");
    const rowButton = flame.querySelector(".browse-talent__open");
    const icon = flame.querySelector(".browse-talent__icon");

    expect(icon).not.toBeNull();
    expect(icon).toHaveAttribute("aria-hidden", "true");
    expect(rowButton?.firstElementChild).toBe(icon);
    expect(icon?.querySelector("img")).toHaveAttribute(
      "src",
      "/images/talents/flame.png",
    );
    expect(icon?.querySelector("img")).toHaveAttribute("width", "40");
    expect(icon?.querySelector("img")).toHaveAttribute("decoding", "async");
    expect(flame.querySelector(".browse-talent__name")).toHaveTextContent(
      "Flame",
    );
  });

  it("omits talent levels when browsing a preset without a character", async () => {
    const loadCategory = vi.fn<BrowseCategoryLoader>(async () => ({
      status: "ready",
      data: lateFire,
    }));

    renderBrowser({ viewportHeight: 100_000, loadCategory });

    fireEvent.click(screen.getByTestId("browse-category-spell/fire"));
    const flame = await screen.findByTestId("browse-talent-T_FLAME");

    expect(flame.querySelector(".browse-talent__level")).toBeNull();
    expect(flame.querySelector(".browse-talent__mastery")).not.toBeNull();
  });

  it("moves arrow-key focus through open talents and keeps clicks selected", async () => {
    const loadCategory = vi.fn<BrowseCategoryLoader>(async () => ({
      status: "ready",
      data: lateFire,
    }));
    const onSelectTalent = vi.fn();

    renderBrowser({
      viewportHeight: 100_000,
      loadCategory,
      onSelectTalent,
    });

    const categoryButton = screen.getByTestId("browse-category-spell/fire");
    // Clicking a category expands it and selects it for arrow navigation.
    fireEvent.click(categoryButton);
    expect(categoryButton).toHaveAttribute("tabindex", "0");

    const firstTalent = (await screen.findByTestId("browse-talent-T_FIREFLASH"))
      .querySelector<HTMLButtonElement>(".browse-talent__open");
    expect(firstTalent).not.toBeNull();

    fireEvent.keyDown(categoryButton, { key: "ArrowDown" });
    await waitFor(() => expect(document.activeElement).toBe(firstTalent));

    // Clicking a talent selects it too, so the next arrow steps from there.
    const flame = screen
      .getByTestId("browse-talent-T_FLAME")
      .querySelector<HTMLButtonElement>(".browse-talent__open");
    expect(flame).not.toBeNull();
    fireEvent.click(flame!);
    expect(flame).toHaveAttribute("tabindex", "0");
    expect(onSelectTalent).toHaveBeenCalledWith("T_FLAME", "spell/fire");

    fireEvent.keyDown(flame!, { key: "ArrowDown" });
    await waitFor(() =>
      expect(document.activeElement).toBe(
        screen
          .getByTestId("browse-talent-T_FLAMESHOCK")
          .querySelector(".browse-talent__open"),
      ),
    );
  });
});
