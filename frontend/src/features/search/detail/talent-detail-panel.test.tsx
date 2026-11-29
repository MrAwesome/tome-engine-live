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
};

const flameshock: DetailTalent = {
  ...flame,
  id: "T_FLAMESHOCK",
  name: "Flameshock",
  description: "<p>Stuns targets in a cone.</p>",
};

afterEach(() => {
  vi.useRealTimers();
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
  it("renders mastery buttons and talent point levels 1-5", () => {
    const onMasteryChange = vi.fn();
    const onRawLevelChange = vi.fn();

    render(
      <TalentDetailPanel
        talent={flame}
        commonMasteries={[1, 1.3]}
        mastery={1}
        onMasteryChange={onMasteryChange}
        rawLevel={2}
        onRawLevelChange={onRawLevelChange}
      />,
    );

    const masteryGroup = screen.getByRole("group", { name: "Category mastery" });
    const masteryOneThree = within(masteryGroup).getByRole("button", {
      name: "Mastery 1.3",
    });
    expect(
      within(masteryGroup).getByRole("button", { name: "Mastery 1.0" }),
    ).toHaveAttribute("aria-pressed", "true");
    expect(masteryOneThree).toHaveAttribute("aria-pressed", "false");

    fireEvent.click(masteryOneThree);
    expect(onMasteryChange).toHaveBeenCalledWith(1.3);

    const levelGroup = screen.getByRole("group", { name: "Talent level" });
    for (const level of [1, 2, 3, 4, 5]) {
      expect(
        within(levelGroup).getByRole("button", { name: `Talent level ${level}` }),
      ).toBeInTheDocument();
    }
    expect(
      within(levelGroup).getByRole("button", { name: "Talent level 2" }),
    ).toHaveAttribute("aria-pressed", "true");

    fireEvent.click(
      within(levelGroup).getByRole("button", { name: "Talent level 5" }),
    );
    expect(onRawLevelChange).toHaveBeenCalledWith(5);
  });

  it("renders point-variant spans from the description and prunes unsafe HTML", () => {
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
    expect(description.innerHTML).not.toContain("<script");
    expect(screen.getByRole("list", { name: "Rendered talent levels" })).toHaveTextContent(
      "3",
    );
    expect(screen.getByText("Effective level 6.5")).toBeInTheDocument();
  });

  it("navigates to the category and copies the deep link", () => {
    const onNavigateCategory = vi.fn();
    const onCopyLink = vi.fn();

    render(
      <TalentDetailPanel
        talent={flame}
        commonMasteries={[1]}
        onNavigateCategory={onNavigateCategory}
        onCopyLink={onCopyLink}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: "fire" }));
    expect(onNavigateCategory).toHaveBeenCalledWith("spell/fire");

    fireEvent.click(screen.getByRole("button", { name: "Copy deep link" }));
    expect(onCopyLink).toHaveBeenCalledWith("T_FLAME");
  });

  it("shows loading, error, and placeholder states", () => {
    const { rerender } = render(
      <TalentDetailPanel talent={null} commonMasteries={[1]} />,
    );
    expect(screen.getByText(/hover or focus a talent/i)).toBeInTheDocument();

    rerender(<TalentDetailPanel talent={flame} commonMasteries={[1]} loading />);
    expect(screen.getByRole("status")).toHaveTextContent("Loading description…");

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
});
