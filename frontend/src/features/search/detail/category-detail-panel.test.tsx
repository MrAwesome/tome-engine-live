import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import {
  CategoryDetailPanel,
  sortCategoryTalents,
} from "./category-detail-panel";
import type { ContextMenuAction } from "./context-menu";
import type { DetailTalent } from "./types";

function talent(
  id: string,
  tier: number | undefined,
  description: string | null = `<p>${id} description</p>`,
): DetailTalent {
  return {
    id,
    name: id,
    categoryId: "spell/fire",
    categoryName: "Fire",
    description,
    tier,
  };
}

const copyAction = (label: string, onSelect = vi.fn()): ContextMenuAction => ({
  id: label.toLowerCase().replace(/\s+/g, "-"),
  label,
  onSelect,
});

describe("CategoryDetailPanel", () => {
  it("renders shared category content and sanitized description", () => {
    render(
      <CategoryDetailPanel
        categoryId="spell/fire"
        categoryName="Fire"
        categoryType="Spell"
        description="<p>Fire <strong>magic</strong>.</p><script>alert(1)</script>"
        talents={[talent("T_FLAME", 1)]}
      />,
    );

    expect(screen.getByText("Spell / Fire")).toBeInTheDocument();
    const description = screen.getByRole("region", {
      name: "Fire description",
    });
    expect(description).toHaveTextContent("Fire magic.");
    expect(description.querySelector("script")).toBeNull();
  });

  it("highlights the active talent", () => {
    render(
      <CategoryDetailPanel
        categoryId="spell/fire"
        categoryName="Fire"
        activeTalentId="T_TIER3"
        talents={[
          talent("T_TIER1", 1),
          talent("T_TIER3", 3),
          talent("T_TIER2", 2),
        ]}
      />,
    );

    expect(
      document.querySelector('.talent-category__talent[data-active="true"]'),
    ).toHaveTextContent("T_TIER3");
  });

  it("keeps the category header visible for the first talent", () => {
    const view = render(
      <div className="search-screen__detail">
        <CategoryDetailPanel
          categoryId="spell/fire"
          categoryName="Fire"
          talents={[talent("T_TIER1", 1), talent("T_TIER2", 2)]}
        />
      </div>,
    );
    const pane = view.container.querySelector<HTMLElement>(
      ".search-screen__detail",
    );
    expect(pane).not.toBeNull();
    let scrollTop = 500;
    Object.defineProperty(pane!, "scrollTop", {
      configurable: true,
      get: () => scrollTop,
      set: (value: number) => {
        scrollTop = value;
      },
    });

    view.rerender(
      <div className="search-screen__detail">
        <CategoryDetailPanel
          categoryId="spell/fire"
          categoryName="Fire"
          activeTalentId="T_TIER1"
          talents={[talent("T_TIER1", 1), talent("T_TIER2", 2)]}
        />
      </div>,
    );

    expect(pane!.scrollTop).toBe(0);
  });

  it("activates the category heading when a focus callback is provided", () => {
    const onFocusCategory = vi.fn();
    render(
      <CategoryDetailPanel
        categoryId="spell/fire"
        categoryName="Fire"
        categoryType="Spell"
        talents={[talent("T_TIER1", 1)]}
        onFocusCategory={onFocusCategory}
      />,
    );

    fireEvent.click(
      screen.getByRole("button", {
        name: "Show Fire category in the Browse list",
      }),
    );
    expect(onFocusCategory).toHaveBeenCalledTimes(1);
  });

  it("sorts talents by tier with unknown tiers last", () => {
    render(
      <CategoryDetailPanel
        categoryId="spell/fire"
        categoryName="Fire"
        talents={[
          talent("T_TIER4", 4),
          talent("T_UNKNOWN", undefined),
          talent("T_TIER1", 1),
          talent("T_TIER2", 2),
          talent("T_TIER3", 3),
        ]}
      />,
    );

    const headings = screen.getAllByRole("heading", { level: 3 });
    expect(headings.map((heading) => heading.textContent)).toEqual([
      "T_TIER1",
      "T_TIER2",
      "T_TIER3",
      "T_TIER4",
      "T_UNKNOWN",
    ]);
    expect(
      sortCategoryTalents([
        talent("T_TIER2", 2),
        talent("T_TIER1", 1),
      ]).map((entry) => entry.id),
    ).toEqual(["T_TIER1", "T_TIER2"]);
  });

  it("shows the category detail menu only when category actions exist", () => {
    const onSelect = vi.fn();
    const { rerender } = render(
      <CategoryDetailPanel
        categoryId="spell/fire"
        categoryName="Fire"
        talents={[talent("T_FLAME", 1)]}
      />,
    );

    expect(
      screen.queryByRole("button", {
        name: "More actions for Fire category",
      }),
    ).not.toBeInTheDocument();

    rerender(
      <CategoryDetailPanel
        categoryId="spell/fire"
        categoryName="Fire"
        categoryActions={[copyAction("Copy category link", onSelect)]}
        talents={[talent("T_FLAME", 1)]}
      />,
    );

    fireEvent.click(
      screen.getByRole("button", {
        name: "More actions for Fire category",
      }),
    );
    fireEvent.click(
      screen.getByRole("menuitem", { name: "Copy category link" }),
    );
    expect(onSelect).toHaveBeenCalledOnce();
  });

  it("shows per-talent menus only when the callback returns actions", () => {
    const onSelect = vi.fn();
    const talentActions = (entry: DetailTalent) =>
      entry.id === "T_TIER2" ? [copyAction("Open talent", onSelect)] : [];

    render(
      <CategoryDetailPanel
        categoryId="spell/fire"
        categoryName="Fire"
        talentActions={talentActions}
        talents={[talent("T_TIER1", 1), talent("T_TIER2", 2)]}
      />,
    );

    const first = screen.getByRole("region", { name: "T_TIER1" });
    const second = screen.getByRole("region", { name: "T_TIER2" });
    expect(
      within(first).queryByRole("button", {
        name: "More actions for T_TIER1",
      }),
    ).not.toBeInTheDocument();
    expect(
      within(second).getByRole("button", {
        name: "More actions for T_TIER2",
      }),
    ).toBeInTheDocument();

    fireEvent.click(
      within(second).getByRole("button", {
        name: "More actions for T_TIER2",
      }),
    );
    fireEvent.click(
      within(second).getByRole("menuitem", { name: "Open talent" }),
    );
    expect(onSelect).toHaveBeenCalledOnce();
  });

  it("renders no character-mode mastery controls by default", () => {
    const { container } = render(
      <CategoryDetailPanel
        categoryId="spell/fire"
        categoryName="Fire"
        talents={[talent("T_FLAME", 1)]}
      />,
    );

    expect(container.querySelector(".category-detail__mastery")).toBeNull();
    expect(
      container.querySelector(".category-detail__mastery-control"),
    ).toBeNull();
    expect(
      screen.queryByRole("button", { name: /mastery|increase|decrease/i }),
    ).not.toBeInTheDocument();
  });

  it("shows the mastery summary and caller-provided control slot", () => {
    render(
      <CategoryDetailPanel
        categoryId="spell/fire"
        categoryName="Fire"
        mastery={1.3}
        masteryControl={
          <button type="button" aria-label="Decrease mastery">
            −
          </button>
        }
        talents={[talent("T_FLAME", 1)]}
      />,
    );

    expect(
      screen.getByLabelText("Category mastery ×1.3"),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Decrease mastery" }),
    ).toBeInTheDocument();
  });

  it("activates a talent from its name", () => {
    const onSelectTalent = vi.fn();
    const flame = talent("T_FLAME", 1);

    render(
      <CategoryDetailPanel
        categoryId="spell/fire"
        categoryName="Fire"
        talents={[flame]}
        onSelectTalent={onSelectTalent}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: "T_FLAME" }));
    expect(onSelectTalent).toHaveBeenCalledWith(flame);
  });
});
