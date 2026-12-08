import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { TalentDetailPanel } from "./talent-detail-panel";
import type { DetailTalent } from "./types";

const flame: DetailTalent = {
  id: "T_FLAME",
  name: "Flame",
  categoryId: "spell/fire",
  categoryName: "fire",
  description: "<p>Conjures a bolt of flame.</p>",
  tier: 1,
  points: 5,
  image: "flame.png",
};

const flameshock: DetailTalent = {
  ...flame,
  id: "T_FLAMESHOCK",
  name: "Flameshock",
  description: "<p>Stuns targets in a cone.</p>",
};

const originalBase = import.meta.env.BASE_URL;

afterEach(() => {
  vi.useRealTimers();
  import.meta.env.BASE_URL = originalBase;
});

describe("TalentDetailPanel hover preview", () => {
  it("waits for the hover delay before showing a preview", () => {
    vi.useFakeTimers();

    const { rerender } = render(
      <TalentDetailPanel talent={null} hoverDelayMs={300} commonMasteries={[1]} />,
    );

    expect(screen.getByText(/hover or focus a talent/i)).toBeInTheDocument();

    rerender(
      <TalentDetailPanel
        talent={null}
        hoveredTalent={flame}
        hoverDelayMs={300}
        commonMasteries={[1]}
      />,
    );

    act(() => {
      vi.advanceTimersByTime(299);
    });
    expect(
      screen.queryByRole("heading", { level: 2, name: "Flame" }),
    ).not.toBeInTheDocument();

    act(() => {
      vi.advanceTimersByTime(1);
    });
    expect(
      screen.getByRole("heading", { level: 2, name: "Flame" }),
    ).toBeInTheDocument();
  });

  it("freezes hover updates while the pointer is over the detail panel", () => {
    vi.useFakeTimers();

    const { rerender } = render(
      <TalentDetailPanel
        talent={null}
        hoveredTalent={flame}
        hoverDelayMs={300}
        commonMasteries={[1]}
      />,
    );

    act(() => {
      vi.advanceTimersByTime(300);
    });
    expect(
      screen.getByRole("heading", { level: 2, name: "Flame" }),
    ).toBeInTheDocument();

    const panel = screen.getByRole("complementary", { name: "Talent detail" });
    fireEvent.mouseEnter(panel);

    rerender(
      <TalentDetailPanel
        talent={null}
        hoveredTalent={flameshock}
        hoverDelayMs={300}
        commonMasteries={[1]}
      />,
    );

    act(() => {
      vi.advanceTimersByTime(1000);
    });
    expect(
      screen.getByRole("heading", { level: 2, name: "Flame" }),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("heading", { level: 2, name: "Flameshock" }),
    ).not.toBeInTheDocument();

    fireEvent.mouseLeave(panel);
    act(() => {
      vi.advanceTimersByTime(300);
    });
    expect(
      screen.getByRole("heading", { level: 2, name: "Flameshock" }),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("heading", { level: 2, name: "Flame" }),
    ).not.toBeInTheDocument();
  });

  it("cancels a pending preview when the pointer enters the panel", () => {
    vi.useFakeTimers();

    const { rerender } = render(
      <TalentDetailPanel talent={null} hoverDelayMs={300} commonMasteries={[1]} />,
    );

    rerender(
      <TalentDetailPanel
        talent={null}
        hoveredTalent={flame}
        hoverDelayMs={300}
        commonMasteries={[1]}
      />,
    );

    act(() => {
      vi.advanceTimersByTime(100);
    });

    const panel = screen.getByRole("complementary", { name: "Talent detail" });
    fireEvent.mouseEnter(panel);

    act(() => {
      vi.advanceTimersByTime(1000);
    });
    expect(
      screen.queryByRole("heading", { level: 2, name: "Flame" }),
    ).not.toBeInTheDocument();

    fireEvent.mouseLeave(panel);
    act(() => {
      vi.advanceTimersByTime(300);
    });
    expect(
      screen.getByRole("heading", { level: 2, name: "Flame" }),
    ).toBeInTheDocument();
  });
});

describe("TalentDetailPanel controls", () => {
  it("keeps talent-box actions behind the 3-dot menu", () => {
    const onMasteryChange = vi.fn();
    const onRawLevelChange = vi.fn();
    const onCopyLink = vi.fn();

    render(
      <TalentDetailPanel
        talent={flame}
        commonMasteries={[1, 1.3]}
        mastery={1}
        onMasteryChange={onMasteryChange}
        rawLevel={2}
        onRawLevelChange={onRawLevelChange}
        onCopyLink={onCopyLink}
      />,
    );

    // No inline action buttons until the menu opens.
    expect(
      screen.queryByRole("button", { name: "Mastery 1.0" }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Copy Deep Link" }),
    ).not.toBeInTheDocument();

    fireEvent.click(
      screen.getByRole("button", { name: "More actions for Flame" }),
    );

    const menu = screen.getByRole("menu", { name: "More actions for Flame" });
    expect(
      within(menu).getByRole("menuitemradio", { name: "Mastery 1.0" }),
    ).toHaveAttribute("aria-checked", "true");
    expect(
      within(menu).getByRole("menuitemradio", { name: "Mastery 1.3" }),
    ).toHaveAttribute("aria-checked", "false");
    for (const level of [1, 2, 3, 4, 5]) {
      expect(
        within(menu).getByRole("menuitemradio", {
          name: `Talent level ${level}`,
        }),
      ).toBeInTheDocument();
    }
    expect(
      within(menu).getByRole("menuitemradio", { name: "Talent level 2" }),
    ).toHaveAttribute("aria-checked", "true");

    fireEvent.click(
      within(menu).getByRole("menuitemradio", { name: "Mastery 1.3" }),
    );
    expect(onMasteryChange).toHaveBeenCalledWith(1.3);
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();

    fireEvent.click(
      screen.getByRole("button", { name: "More actions for Flame" }),
    );
    fireEvent.click(
      within(
        screen.getByRole("menu", { name: "More actions for Flame" }),
      ).getByRole("menuitemradio", { name: "Talent level 5" }),
    );
    expect(onRawLevelChange).toHaveBeenCalledWith(5);

    fireEvent.click(
      screen.getByRole("button", { name: "More actions for Flame" }),
    );
    fireEvent.click(
      within(
        screen.getByRole("menu", { name: "More actions for Flame" }),
      ).getByRole("menuitem", { name: "Copy Deep Link" }),
    );
    expect(onCopyLink).toHaveBeenCalledWith("T_FLAME");
  });

  it("moves through the menu with the keyboard and restores focus on Escape", () => {
    render(
      <TalentDetailPanel
        talent={flame}
        commonMasteries={[1, 1.3]}
        mastery={1}
        onMasteryChange={() => {}}
      />,
    );

    const trigger = screen.getByRole("button", {
      name: "More actions for Flame",
    });
    fireEvent.click(trigger);

    const menu = screen.getByRole("menu", { name: "More actions for Flame" });
    const first = within(menu).getByRole("menuitemradio", {
      name: "Mastery 1.0",
    });
    expect(document.activeElement).toBe(first);

    fireEvent.keyDown(menu, { key: "ArrowDown" });
    expect(document.activeElement).toBe(
      within(menu).getByRole("menuitemradio", { name: "Mastery 1.3" }),
    );

    fireEvent.keyDown(menu, { key: "Escape" });
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
    expect(document.activeElement).toBe(trigger);
  });

  it("renders the talent icon from /images/talents", () => {
    const { container } = render(
      <TalentDetailPanel talent={flame} commonMasteries={[1]} />,
    );

    const icon = container.querySelector<HTMLImageElement>(
      ".talent-detail__icon img",
    );
    expect(icon).not.toBeNull();
    expect(icon?.getAttribute("src")).toBe("/images/talents/flame.png");
    expect(icon?.getAttribute("alt")).toBe("");
  });

  it("prefixes the talent icon with a project-style BASE_URL", () => {
    import.meta.env.BASE_URL = "/tome-builder/";
    const { container } = render(
      <TalentDetailPanel talent={flame} commonMasteries={[1]} />,
    );

    const icon = container.querySelector<HTMLImageElement>(
      ".talent-detail__icon img",
    );
    expect(icon?.getAttribute("src")).toBe(
      "/tome-builder/images/talents/flame.png",
    );
  });

  it("falls back to an initial tile when the talent has no image", () => {
    const { container } = render(
      <TalentDetailPanel
        talent={{ ...flame, image: undefined }}
        commonMasteries={[1]}
      />,
    );

    const icon = container.querySelector(".talent-detail__icon");
    expect(icon).toHaveTextContent("F");
    expect(icon?.querySelector("img")).toBeNull();
  });

  it("resets the icon when the displayed talent changes", () => {
    const { container, rerender } = render(
      <TalentDetailPanel talent={flame} commonMasteries={[1]} />,
    );

    expect(
      container
        .querySelector(".talent-detail__icon img")
        ?.getAttribute("src"),
    ).toBe("/images/talents/flame.png");

    rerender(
      <TalentDetailPanel
        talent={{ ...flame, id: "T_BLANK", name: "Blank", image: undefined }}
        commonMasteries={[1]}
      />,
    );

    let icon = container.querySelector(".talent-detail__icon");
    expect(icon).toHaveTextContent("B");
    expect(icon?.querySelector("img")).toBeNull();

    rerender(
      <TalentDetailPanel
        talent={{
          ...flame,
          id: "T_SHOCK",
          name: "Shock",
          image: "shock.png",
        }}
        commonMasteries={[1]}
      />,
    );

    icon = container.querySelector(".talent-detail__icon");
    expect(
      icon?.querySelector<HTMLImageElement>("img")?.getAttribute("src"),
    ).toBe("/images/talents/shock.png");
  });

  it("falls back once when the detail icon fails and stays stable on rerender", () => {
    const { container, rerender } = render(
      <TalentDetailPanel talent={flame} commonMasteries={[1]} />,
    );

    const icon = container.querySelector(".talent-detail__icon");
    const image = icon?.querySelector<HTMLImageElement>("img");
    expect(image).not.toBeNull();

    fireEvent.error(image as HTMLImageElement);

    expect(icon).toHaveTextContent("F");
    expect(icon?.querySelector("img")).toBeNull();

    rerender(<TalentDetailPanel talent={flame} commonMasteries={[1]} />);

    expect(icon).toHaveTextContent("F");
    expect(icon?.querySelector("img")).toBeNull();
  });

  it("navigates to the category from the header", () => {
    const onNavigateCategory = vi.fn();

    render(
      <TalentDetailPanel
        talent={flame}
        commonMasteries={[1]}
        onNavigateCategory={onNavigateCategory}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: "fire" }));
    expect(onNavigateCategory).toHaveBeenCalledWith("spell/fire");
  });

  it("renders point-variant spans and prunes unsafe HTML", () => {
    render(
      <TalentDetailPanel
        talent={{
          ...flame,
          description:
            '<p>Does <span class="talent-point talent-point-3">42</span> damage.</p><script>alert(1)</script>',
        }}
        commonMasteries={[1]}
        effectiveLevel={6.5}
      />,
    );

    const description = screen.getByRole("region", {
      name: "Talent description",
    });
    const point = description.querySelector(".talent-point-3");

    expect(point?.textContent).toBe("42");
    expect(description).toHaveTextContent("Does 42 damage.");
    expect(description.innerHTML).not.toContain("<script");
    expect(
      screen.queryByRole("list", { name: "Rendered talent levels" }),
    ).not.toBeInTheDocument();
    expect(screen.getByText("Effective level 6.5")).toBeInTheDocument();
  });

  it("marks the current raw level for the advanced-display bold state", () => {
    const { rerender } = render(
      <TalentDetailPanel
        talent={{
          ...flame,
          rawLevel: 3,
          description:
            '<p>Does <acronym class="talent-points" title="Values for talent levels 1-5"><span class="talent-point talent-point-2">42</span>, <span class="talent-point talent-point-3">51</span></acronym> damage.</p>',
        }}
        commonMasteries={[1]}
      />,
    );

    const description = screen.getByRole("region", {
      name: "Talent description",
    });
    expect(description).toHaveClass("talent-detail__description--raw-3");
    expect(description.querySelector("acronym.talent-points")).toHaveAttribute(
      "title",
      "Values for talent levels 1-5",
    );

    rerender(
      <TalentDetailPanel
        talent={{ ...flame, rawLevel: 0 }}
        commonMasteries={[1]}
      />,
    );
    expect(
      screen.getByRole("region", { name: "Talent description" }),
    ).not.toHaveClass(/talent-detail__description--raw-/);
  });

  it("renders serialized mechanics and sanitizes pre-rendered values", () => {
    render(
      <TalentDetailPanel
        talent={{
          ...flame,
          rawLevel: 3,
          mastery: 1.3,
          adept: true,
          mechanics: {
            mode: "activated",
            points: 5,
            no_unlearn_last: true,
            require: [
              "Level 1, Magic 10",
              "Level 2, Magic 12",
              "Level 3, Magic 14",
              "Level 4, Magic 16",
              "Level 5, Magic 18",
            ],
            multi_require: true,
            range:
              '<span class="talent-point talent-point-3">10</span><script>alert(1)</script>',
            cooldown: "<b>3</b>",
            cost:
              '<span class="talent-point talent-point-2">12</span> mana',
            use_speed: "Spell (100% of a turn)",
          },
        }}
        commonMasteries={[1, 1.3]}
        mastery={1.3}
      />,
    );

    const mechanics = screen.getByRole("region", {
      name: "Talent mechanics",
    });
    expect(within(mechanics).getByText("activated")).toBeInTheDocument();
    expect(within(mechanics).getByText("Spell (100% of a turn)")).toBeInTheDocument();
    expect(within(mechanics).getByText("Current raw level")).toBeInTheDocument();
    expect(
      mechanics.querySelectorAll(".talent-detail__requirements li"),
    ).toHaveLength(5);
    expect(mechanics).toHaveTextContent(
      "Normally can't be unlearned below level 1.",
    );

    expect(mechanics.innerHTML).not.toContain("<script");
    expect(mechanics.querySelector(".talent-detail__mechanic dd b")).toHaveTextContent(
      "3",
    );
    expect(
      mechanics.querySelector(
        '.talent-detail__mechanic dd .talent-point.talent-point-3',
      ),
    ).toHaveTextContent("10");
    expect(
      mechanics.querySelector(
        '.talent-detail__mechanic dd .talent-point.talent-point-2',
      ),
    ).toHaveTextContent("12");
  });

  it("shows the current raw level without serialized mechanics", () => {
    render(
      <TalentDetailPanel
        talent={{ ...flame, rawLevel: 3 }}
        commonMasteries={[1]}
      />,
    );

    const mechanics = screen.getByRole("region", {
      name: "Talent mechanics",
    });
    expect(
      within(mechanics).getByText("Current raw level"),
    ).toBeInTheDocument();
    expect(
      mechanics.querySelector(".talent-detail__mechanic dd"),
    ).toHaveTextContent("3");
    expect(
      within(mechanics).queryByTestId("talent-effective-level-1"),
    ).not.toBeInTheDocument();
  });

  it("shows computed effective levels for raw 1-5 and bolds the current raw level", () => {
    render(
      <TalentDetailPanel
        talent={{ ...flame, rawLevel: 3, mastery: 1.3, adept: true }}
        commonMasteries={[1, 1.3]}
      />,
    );

    const mechanics = screen.getByRole("region", {
      name: "Talent mechanics",
    });
    for (const level of [1, 2, 3, 4, 5] as const) {
      const row = within(mechanics).getByTestId(
        `talent-effective-level-${level}`,
      );
      const expected = (level + 1.5) * 1.3;
      const expectedText = Number.isInteger(expected)
        ? String(expected)
        : expected.toFixed(1);
      expect(row).toHaveTextContent(`Level ${level}${expectedText}`);
    }

    expect(
      within(mechanics).getByTestId("talent-effective-level-3"),
    ).toHaveAttribute("data-current", "true");
    expect(
      within(mechanics).getByTestId("talent-effective-level-3").querySelector(
        "strong",
      ),
    ).toHaveTextContent(((3 + 1.5) * 1.3).toFixed(1));
    expect(
      within(mechanics).getByTestId("talent-effective-level-2"),
    ).not.toHaveAttribute("data-current");
  });

  it("shows no bold effective row at raw level 0", () => {
    render(
      <TalentDetailPanel
        talent={{ ...flame, rawLevel: 0, mastery: 1.3 }}
        commonMasteries={[1, 1.3]}
      />,
    );

    const mechanics = screen.getByRole("region", {
      name: "Talent mechanics",
    });
    expect(
      within(mechanics).getAllByTestId(/^talent-effective-level-/),
    ).toHaveLength(5);
    expect(
      mechanics.querySelectorAll("[data-current='true']"),
    ).toHaveLength(0);
    expect(mechanics.querySelector("strong")).toBeNull();
  });

  it("omits mechanics when the serialized fields and mastery are absent", () => {
    render(<TalentDetailPanel talent={flame} commonMasteries={[1]} />);

    expect(
      screen.queryByRole("region", { name: "Talent mechanics" }),
    ).not.toBeInTheDocument();
  });

  it("shows loading, error, and placeholder states", () => {
    const { rerender } = render(
      <TalentDetailPanel talent={null} commonMasteries={[1]} />,
    );
    expect(screen.getByText(/hover or focus a talent/i)).toBeInTheDocument();

    rerender(<TalentDetailPanel talent={flame} commonMasteries={[1]} loading />);
    expect(screen.getByRole("status")).toHaveTextContent("Loading description…");
    expect(
      screen.queryByRole("region", { name: "Talent description" }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByText("Conjures a bolt of flame."),
    ).not.toBeInTheDocument();

    rerender(
      <TalentDetailPanel
        talent={flame}
        commonMasteries={[1]}
        error="Description unavailable"
      />,
    );
    expect(screen.getByRole("alert")).toHaveTextContent(
      "Description unavailable",
    );
    expect(
      screen.queryByRole("region", { name: "Talent description" }),
    ).not.toBeInTheDocument();
  });

  it("shows the offline error and loading status without a selected talent", () => {
    const offline = "Descriptions unavailable while the backend is offline.";
    const { rerender } = render(
      <TalentDetailPanel
        talent={null}
        commonMasteries={[1]}
        error={offline}
      />,
    );

    expect(screen.getByRole("alert")).toHaveTextContent(offline);
    expect(
      screen.queryByText(/hover or focus a talent/i),
    ).not.toBeInTheDocument();

    rerender(<TalentDetailPanel talent={null} commonMasteries={[1]} loading />);

    expect(screen.getByRole("status")).toHaveTextContent("Loading description…");
    expect(
      screen.queryByText(/hover or focus a talent/i),
    ).not.toBeInTheDocument();
  });
});

const sourceFiles = import.meta.glob("../../../**/*", {
  query: "?raw",
  import: "default",
  eager: true,
}) as Record<string, string>;

describe("source tree", () => {
  it("contains no forbidden local-file URL references", () => {
    // Built from pieces so this guard's own source never matches the needle.
    const forbidden = ["file", ":", "///"].join("");
    const paths = Object.keys(sourceFiles);

    expect(paths.length).toBeGreaterThan(50);

    const offenders = paths.filter((path) =>
      sourceFiles[path].includes(forbidden),
    );

    expect(
      offenders,
      `Found forbidden local-file URLs in: ${offenders.join(", ")}`,
    ).toEqual([]);
  });
});
