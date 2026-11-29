import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { parseHash, ROUTES, routeFromHash } from "./router";
import { Shell } from "./shell";

const DESTINATIONS = ["Search", "Character", "Sheet", "Talents", "Prodigies"];

function routeFor(label: string) {
  const route = ROUTES.find((candidate) => candidate.label === label);
  expect(route, label).toBeDefined();
  return route!;
}

describe("routeFromHash", () => {
  it("maps every destination hash to its route", () => {
    for (const label of DESTINATIONS) {
      const route = routeFor(label);
      expect(routeFromHash(`#${route.path}`).label).toBe(label);
    }
  });

  it("treats an empty hash as the default screen", () => {
    expect(routeFromHash("").label).toBe("Search");
    expect(routeFromHash("#").label).toBe("Search");
    expect(routeFromHash("#/").label).toBe("Search");
  });

  it("keeps nested paths on their destination screen", () => {
    expect(routeFromHash("#/talent/T_FLAME").id).toBe("search");
    expect(routeFromHash("#/search?q=fire").id).toBe("search");
    expect(routeFromHash("#/search/category/spell/fire").id).toBe("search");
    expect(routeFromHash("#/character/8a4f").id).toBe("character");
  });

  it("exposes nested segments and query parameters", () => {
    const location = parseHash("#/search/category/spell/fire?q=flame");

    expect(location.route.id).toBe("search");
    expect(location.segments).toEqual(["search", "category", "spell", "fire"]);
    expect(location.query.get("q")).toBe("flame");
  });

  it("falls back to not-found for unknown hashes", () => {
    expect(routeFromHash("#/nope").id).toBe("not-found");
    expect(routeFromHash("#/gear").id).toBe("not-found");
  });
});

describe("Shell", () => {
  it("renders five destinations in header and bottom tabs", () => {
    render(<Shell />);

    const nav = screen.getByRole("navigation", { name: "Main" });
    for (const label of DESTINATIONS) {
      expect(within(nav).getByRole("link", { name: label })).toBeInTheDocument();
    }

    const bottom = screen.getByRole("navigation", { name: "Sections" });
    expect(within(bottom).getAllByRole("link")).toHaveLength(5);
    for (const label of DESTINATIONS) {
      expect(within(bottom).getByRole("link", { name: label })).toBeInTheDocument();
    }

    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Search");
    expect(within(nav).getByRole("link", { name: "Search" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    expect(within(bottom).getByRole("link", { name: "Search" })).toHaveAttribute(
      "aria-current",
      "page",
    );
  });

  it.each(DESTINATIONS)("renders the %s screen selected by the hash", (label) => {
    window.location.hash = `#${routeFor(label).path}`;
    render(<Shell />);

    const nav = screen.getByRole("navigation", { name: "Main" });
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(label);
    expect(within(nav).getByRole("link", { name: label })).toHaveAttribute(
      "aria-current",
      "page",
    );
  });
});

describe("gear and options", () => {
  it("opens from the gear button and closes with Escape", () => {
    render(<Shell />);

    const gear = screen.getByRole("button", { name: "Options" });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();

    gear.focus();
    fireEvent.click(gear);

    const dialog = screen.getByRole("dialog", { name: "Options" });
    expect(within(dialog).getByRole("heading", { name: "Options" })).toBeInTheDocument();
    expect(screen.getByText(/preset and adept live in the header/i)).toBeInTheDocument();
    expect(gear).toHaveAttribute("aria-expanded", "true");

    const close = within(dialog).getByRole("button", { name: "Close options" });
    expect(close).toHaveFocus();

    fireEvent.keyDown(document, { key: "Tab" });
    expect(close).toHaveFocus();

    fireEvent.keyDown(document, { key: "Escape" });

    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(gear).toHaveAttribute("aria-expanded", "false");
    expect(gear).toHaveFocus();
  });

  it("closes from the close button", () => {
    render(<Shell />);

    fireEvent.click(screen.getByRole("button", { name: "Options" }));
    fireEvent.click(screen.getByRole("button", { name: "Close options" }));

    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });
});

describe("header controls", () => {
  it("changes preset and Adept and shows the character placeholder", () => {
    render(<Shell />);

    const preset = screen.getByRole("combobox", { name: "Preset" });
    expect(preset).toHaveValue("early");
    fireEvent.change(preset, { target: { value: "late" } });
    expect(preset).toHaveValue("late");

    const adept = screen.getByRole("checkbox", { name: "Adept" });
    expect(adept).not.toBeChecked();
    fireEvent.click(adept);
    expect(adept).toBeChecked();

    const chip = screen.getByRole("group", { name: "Current character" });
    expect(within(chip).getByText("No character")).toBeInTheDocument();
    expect(within(chip).getByRole("link", { name: "Start" })).toHaveAttribute(
      "href",
      "#/character",
    );
  });

  it("puts the skip link first and keeps controls in the tab order", () => {
    render(<Shell />);

    const focusable = Array.from(
      document.querySelectorAll<HTMLElement>(
        'a[href], button:not([disabled]), select:not([disabled]), input:not([disabled])',
      ),
    );

    expect(focusable[0]).toHaveClass("skip-link");
    expect(focusable[0]).toHaveAttribute("href", "#main");
    expect(focusable).toContain(screen.getByRole("button", { name: "Options" }));
    expect(focusable).toContain(screen.getByRole("combobox", { name: "Preset" }));
    expect(focusable.every((element) => element.tabIndex >= 0)).toBe(true);

    fireEvent.click(screen.getByRole("link", { name: "Skip to content" }));
    expect(document.getElementById("main")!).toHaveFocus();
    expect(window.location.hash).toBe("");
  });
});
