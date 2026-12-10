import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import {
  TalentCategoryPanel,
  sortCategoryTalents,
} from "./talent-category-panel";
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

describe("sortCategoryTalents", () => {
  it("orders by tier, lowest first, with unknown tiers last", () => {
    const sorted = sortCategoryTalents([
      talent("T_TIER4", 4),
      talent("T_UNKNOWN", undefined),
      talent("T_TIER1", 1),
      talent("T_TIER2", 2),
      talent("T_TIER3", 3),
    ]);
    expect(sorted.map((entry) => entry.id)).toEqual([
      "T_TIER1",
      "T_TIER2",
      "T_TIER3",
      "T_TIER4",
      "T_UNKNOWN",
    ]);
  });
});

describe("TalentCategoryPanel", () => {
  it("renders every category talent in tier order with descriptions", () => {
    render(
      <TalentCategoryPanel
        categoryId="spell/fire"
        categoryName="Fire"
        categoryType="Spell"
        activeTalentId="T_TIER3"
        talents={[
          talent("T_TIER3", 3),
          talent("T_TIER1", 1),
          talent("T_TIER2", 2, null),
        ]}
      />,
    );

    expect(screen.getByText("Spell / Fire")).toBeInTheDocument();
    const sections = screen.getAllByRole("region", { name: /description$/ });
    expect(sections.map((section) => section.getAttribute("aria-label"))).toEqual([
      "T_TIER1 description",
      "T_TIER3 description",
    ]);

    const headings = screen.getAllByRole("heading", { level: 3 });
    expect(headings.map((heading) => heading.textContent)).toEqual([
      "T_TIER1",
      "T_TIER2",
      "T_TIER3",
    ]);

    // Missing descriptions are omitted rather than repeating a placeholder
    // for every row in the category list.
    expect(
      screen.queryByText("No description available."),
    ).not.toBeInTheDocument();
    expect(
      document.querySelector(
        '.talent-category__talent[data-active="true"]',
      ),
    ).toHaveTextContent("T_TIER3");
  });

  it("does not render single-talent mechanics in the category codex", () => {
    render(
      <TalentCategoryPanel
        categoryId="spell/fire"
        categoryName="Fire"
        talents={[
          {
            ...talent("T_FLAME", 1),
            rawLevel: 3,
            mastery: 1.3,
            mechanics: {
              mode: "activated",
              cost: "12 mana",
              require: ["Level 1, Magic 10"],
            },
          },
        ]}
      />,
    );

    expect(
      screen.queryByRole("region", { name: "Talent mechanics" }),
    ).not.toBeInTheDocument();
  });

  it("copies a deep link for the clicked talent", () => {
    const onCopyLink = vi.fn();
    render(
      <TalentCategoryPanel
        categoryId="spell/fire"
        categoryName="Fire"
        talents={[talent("T_FLAME", 1)]}
        onCopyLink={onCopyLink}
      />,
    );

    fireEvent.click(
      screen.getByRole("button", { name: "More actions for T_FLAME" }),
    );
    fireEvent.click(screen.getByRole("menuitem", { name: "Copy Deep Link" }));
    expect(onCopyLink).toHaveBeenCalledWith("T_FLAME");
  });
});
