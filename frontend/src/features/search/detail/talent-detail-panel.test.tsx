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
  it("keeps the copy action behind the 3-dot menu and omits mastery/level radios", () => {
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
      screen.queryByRole("button", { name: "Copy deep link" }),
    ).not.toBeInTheDocument();

    fireEvent.click(
      screen.getByRole("button", { name: "More actions for Flame" }),
    );

    const menu = screen.getByRole("menu", { name: "More actions for Flame" });
    expect(
      within(menu).getByRole("menuitem", { name: "Copy deep link" }),
    ).toBeInTheDocument();
    expect(
      within(menu).queryByRole("menuitemradio", { name: /Mastery/ }),
    ).not.toBeInTheDocument();
    expect(
      within(menu).queryByRole("menuitemradio", { name: /Talent level/ }),
    ).not.toBeInTheDocument();

    fireEvent.click(
      within(menu).getByRole("menuitem", { name: "Copy deep link" }),
    );
    expect(onCopyLink).toHaveBeenCalledWith("T_FLAME");
    expect(onMasteryChange).not.toHaveBeenCalled();
    expect(onRawLevelChange).not.toHaveBeenCalled();
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
  });

  it("does not render a context menu when it has no actions", () => {
    render(<TalentDetailPanel talent={flame} commonMasteries={[1]} />);

    expect(
      screen.queryByRole("button", { name: "More actions for Flame" }),
    ).not.toBeInTheDocument();
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
  });

  it("moves through the menu with the keyboard and restores focus on Escape", () => {
    render(
      <TalentDetailPanel
        talent={flame}
        commonMasteries={[1, 1.3]}
        mastery={1}
        onCopyLink={() => {}}
      />,
    );

    const trigger = screen.getByRole("button", {
      name: "More actions for Flame",
    });
    fireEvent.click(trigger);

    const menu = screen.getByRole("menu", { name: "More actions for Flame" });
    const item = within(menu).getByRole("menuitem", {
      name: "Copy deep link",
    });
    expect(document.activeElement).toBe(item);

    fireEvent.keyDown(menu, { key: "ArrowDown" });
    expect(document.activeElement).toBe(item);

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
    expect(screen.queryByText(/^Effective level /)).not.toBeInTheDocument();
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
    const { rerender } = render(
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
    const requirementLines = within(mechanics).getAllByRole("listitem");
    expect(requirementLines).toHaveLength(2);
    expect(requirementLines[0]).toHaveTextContent("- Level 1, 2, 3, 4, 5");
    expect(requirementLines[1]).toHaveTextContent(
      "- Magic 10, 12, 14, 16, 18",
    );
    expect(requirementLines[0].querySelector("strong")).toHaveTextContent("3");
    expect(requirementLines[1].querySelector("strong")).toHaveTextContent("14");
    expect(
      within(mechanics).queryByRole("heading", { name: "Requirements" }),
    ).not.toBeInTheDocument();
    expect(
      within(mechanics).getByRole("list", { name: "Requirements" }),
    ).toBeInTheDocument();
    expect(mechanics).toHaveTextContent("Normally can't be unlearned.");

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

    rerender(
      <TalentDetailPanel
        talent={{
          ...flame,
          rawLevel: 0,
          mechanics: { no_unlearn_last: true },
        }}
        commonMasteries={[1]}
      />,
    );
    expect(screen.queryByText("Normally can't be unlearned.")).not.toBeInTheDocument();
  });

  it("orders mechanics and labels the effective levels without duplication", () => {
    render(
      <TalentDetailPanel
        talent={{
          ...flame,
          rawLevel: 3,
          mastery: 1.3,
          mechanics: {
            mode: "activated",
            no_unlearn_last: true,
            require: [
              "Level 1, Magic 10",
              "Level 2, Magic 12",
              "Level 3, Magic 14",
              "Level 4, Magic 16",
              "Level 5, Magic 18",
            ],
            range: "10",
            cooldown: "3",
            cost: "12 mana",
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
    const children = Array.from(mechanics.children);

    expect(children).toHaveLength(5);
    expect(children[0]).toHaveTextContent("Current raw level");
    expect(children[1]).toHaveClass("talent-detail__requirements");
    expect(children[2]).toHaveClass("talent-detail__effective-levels");
    expect(children[3]).toHaveTextContent("Mode");
    expect(children[4]).toHaveTextContent("Normally can't be unlearned.");

    const effectiveLevels = children[2] as HTMLElement;
    const label = effectiveLevels.querySelector(
      ".talent-detail__effective-levels-label",
    );
    expect(effectiveLevels.firstElementChild).toBe(label);
    expect(label).toHaveTextContent("Effective talent level:");

    expect(screen.getAllByText("Effective talent level:")).toHaveLength(1);
    expect(screen.queryByText(/^Effective level /)).not.toBeInTheDocument();

    const requirements = children[1] as HTMLElement;
    expect(
      within(requirements).getByText("14").tagName,
    ).toBe("STRONG");
    expect(
      within(mechanics).getByTestId("talent-effective-level-3").querySelector(
        "strong",
      ),
    ).toHaveTextContent(((3 + 0) * 1.3).toFixed(1));
    expect(mechanics).not.toHaveTextContent(/below level 1/i);
  });

  it("keeps per-level requirement lines when a token cannot be parsed", () => {
    render(
      <TalentDetailPanel
        talent={{
          ...flame,
          rawLevel: 2,
          mechanics: {
            require: [
              "Level 1, Magic 10",
              "Level 2, Special prose, with commas",
            ],
          },
        }}
        commonMasteries={[1]}
      />,
    );

    const mechanics = screen.getByRole("region", {
      name: "Talent mechanics",
    });
    const requirements = within(mechanics).getByRole("list", {
      name: "Requirements",
    });
    const lines = within(requirements).getAllByRole("listitem");

    expect(lines).toHaveLength(2);
    expect(lines[0]).toHaveTextContent("- Level 1, Magic 10");
    expect(lines[1]).toHaveTextContent(
      "- Level 2, Special prose, with commas",
    );
    expect(requirements.querySelector("strong")).toBeNull();
  });

  it("keeps raw level indices when a requirement entry is empty", () => {
    render(
      <TalentDetailPanel
        talent={{
          ...flame,
          rawLevel: 3,
          mechanics: {
            require: [
              "Level 1, Magic 10",
              "",
              "Level 3, Magic 14",
            ],
          },
        }}
        commonMasteries={[1]}
      />,
    );

    const mechanics = screen.getByRole("region", {
      name: "Talent mechanics",
    });
    const lines = within(mechanics).getAllByRole("listitem");

    expect(lines).toHaveLength(2);
    expect(lines[0]).toHaveTextContent("- Level 1, 3");
    expect(lines[1]).toHaveTextContent("- Magic 10, 14");
    expect(lines[1].querySelector("strong")).toHaveTextContent("14");
  });

  it("marks scaled mechanics HTML for the current raw level only when multi-valued", () => {
    render(
      <TalentDetailPanel
        talent={{
          ...flame,
          rawLevel: 3,
          mechanics: {
            range:
              '<span class="talent-point talent-point-2">8</span>, <span class="talent-point talent-point-3">10</span>',
            cooldown:
              '<span class="talent-point talent-point-2">3</span>, <span class="talent-point talent-point-3">4</span>',
            cost:
              '<span class="talent-point talent-point-2">10</span>, <span class="talent-point talent-point-3">12</span> mana',
          },
        }}
        commonMasteries={[1]}
      />,
    );

    const mechanics = screen.getByRole("region", {
      name: "Talent mechanics",
    });
    expect(mechanics).toHaveClass("talent-detail__mechanics--raw-3");

    const rangeRow = within(mechanics)
      .getByText("Range")
      .closest(".talent-detail__mechanic");
    const rangeValue = rangeRow?.querySelector(
      ".talent-detail__mechanic-value",
    );
    expect(rangeValue).toHaveAttribute("data-multi", "true");
    expect(rangeValue?.querySelector(".talent-point-3")).toHaveTextContent(
      "10",
    );

    const cooldownRow = within(mechanics)
      .getByText("Cooldown")
      .closest(".talent-detail__mechanic");
    expect(
      cooldownRow?.querySelector(".talent-detail__mechanic-value"),
    ).toHaveAttribute("data-multi", "true");

    const costRow = within(mechanics)
      .getByText("Cost")
      .closest(".talent-detail__mechanic");
    expect(
      costRow?.querySelector(".talent-detail__mechanic-value"),
    ).toHaveAttribute("data-multi", "true");
  });

  it("does not bold a single pre-rendered mechanic value", () => {
    render(
      <TalentDetailPanel
        talent={{
          ...flame,
          rawLevel: 3,
          mechanics: {
            range:
              '<span class="talent-point talent-point-3">10</span>',
          },
        }}
        commonMasteries={[1]}
      />,
    );

    const mechanics = screen.getByRole("region", {
      name: "Talent mechanics",
    });
    expect(
      mechanics.querySelector(".talent-detail__mechanic-value"),
    ).not.toHaveAttribute("data-multi");
    expect(mechanics.querySelector("strong")).toBeNull();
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
    const effectiveLevels = within(mechanics).getByRole("group", {
      name: "Effective levels",
    });
    for (const level of [1, 2, 3, 4, 5] as const) {
      const value = within(mechanics).getByTestId(
        `talent-effective-level-${level}`,
      );
      const expected = (level + 1.5) * 1.3;
      const expectedText = Number.isInteger(expected)
        ? String(expected)
        : expected.toFixed(1);
      expect(value).toHaveTextContent(expectedText);
      expect(value).not.toHaveTextContent(`Level ${level}`);
    }
    expect(effectiveLevels).toHaveTextContent(/3\.\d, 4\.\d, 5\.\d, 7\.\d, 8\.\d/);
    expect(
      within(mechanics).queryByRole("heading", { name: "Effective levels" }),
    ).not.toBeInTheDocument();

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
