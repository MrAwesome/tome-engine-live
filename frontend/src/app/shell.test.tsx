import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { IMPORT_ROUTE, parseHash, ROUTES, routeFromHash } from "./router";
import { Shell } from "./shell";

const DESTINATIONS = ["Search", "Character", "Sheet", "Talents", "Prodigies"];
const HEADER_DESTINATIONS = ["Import", ...DESTINATIONS];

function routeFor(label: string) {
  const route =
    label === "Import"
      ? IMPORT_ROUTE
      : ROUTES.find((candidate) => candidate.label === label);
  expect(route, label).toBeDefined();
  return route!;
}

describe("routeFromHash", () => {
  it("maps every destination hash to its route", () => {
    for (const label of HEADER_DESTINATIONS) {
      const route = routeFor(label);
      expect(routeFromHash(`#${route.path}`).label).toBe(label);
    }
  });

  it("treats an empty hash as the Import landing screen", () => {
    expect(routeFromHash("").label).toBe("Import");
    expect(routeFromHash("#").label).toBe("Import");
    expect(routeFromHash("#/").label).toBe("Import");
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
  it("lands on Import with Search one link away", () => {
    render(<Shell />);

    const nav = screen.getByRole("navigation", { name: "Main" });
    for (const label of HEADER_DESTINATIONS) {
      expect(within(nav).getByRole("link", { name: label })).toBeInTheDocument();
    }

    const bottom = screen.getByRole("navigation", { name: "Sections" });
    expect(within(bottom).getAllByRole("link")).toHaveLength(5);
    for (const label of DESTINATIONS) {
      expect(within(bottom).getByRole("link", { name: label })).toBeInTheDocument();
    }

    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Import");
    expect(within(nav).getByRole("link", { name: "Import" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    expect(within(nav).getByRole("link", { name: "Search" })).toHaveAttribute(
      "href",
      "#/search",
    );
    expect(
      within(bottom).getByRole("link", { name: "Character" }),
    ).toHaveAttribute("aria-current", "page");
  });

  it.each(HEADER_DESTINATIONS)("renders the %s screen selected by the hash", (label) => {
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

describe("character dropdown", () => {
  it("opens one Character control with all three groups", () => {
    render(<Shell />);

    const chip = screen.getByRole("group", { name: "Current character" });
    const trigger = within(chip).getByRole("button", { name: /^Character:/ });
    expect(trigger).toHaveAttribute("aria-expanded", "false");

    fireEvent.click(trigger);

    expect(trigger).toHaveAttribute("aria-expanded", "true");
    for (const group of ["Presets", "Imported", "Created"]) {
      expect(within(chip).getByRole("group", { name: group })).toBeInTheDocument();
    }

    const presets = within(chip).getByRole("group", { name: "Presets" });
    expect(within(presets).getAllByText("⚡")).toHaveLength(3);
    expect(within(chip).queryByRole("link", { name: "Manage" })).not.toBeInTheDocument();
  });

  it("selects a preset and keeps Adept in the dropdown", () => {
    render(<Shell />);

    fireEvent.click(screen.getByRole("button", { name: /^Character:/ }));
    const openPresets = screen.getByRole("group", { name: "Presets" });
    fireEvent.click(within(openPresets).getByRole("button", { name: "Late Game" }));

    fireEvent.click(screen.getByRole("button", { name: /^Character:/ }));
    const presets = screen.getByRole("group", { name: "Presets" });
    expect(within(presets).getByRole("button", { name: "Late Game" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(within(presets).getByRole("button", { name: "Early Game" })).toHaveAttribute(
      "aria-pressed",
      "false",
    );

    const chip = screen.getByRole("group", { name: "Current character" });
    const adept = within(chip).getByRole("checkbox", { name: "Adept" });
    expect(adept).not.toBeChecked();
    fireEvent.click(adept);
    expect(adept).toBeChecked();
  });

  it("keeps reset actions behind the 3-dot menu", () => {
    render(<Shell />);

    fireEvent.click(screen.getByRole("button", { name: /^Character:/ }));
    expect(
      screen.queryByRole("button", { name: "Reset to preset" }),
    ).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Actions for Early Game" }));

    const actions = screen.getByRole("group", { name: "Actions for Early Game" });
    expect(within(actions).getByRole("button", { name: "Reset to preset" })).toBeEnabled();
    expect(within(actions).getByRole("button", { name: "Reset to saved" })).toBeDisabled();
    expect(within(actions).getByRole("button", { name: "Reset to vault" })).toBeDisabled();
  });
});

describe("character screen chrome", () => {
  it("drops the links row, undo action, and explanatory summary", () => {
    window.location.hash = "#/character";
    render(<Shell />);

    expect(
      screen.queryByRole("navigation", { name: "Character sections" }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Undo last change" }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByText(/Create a random character, import a vault sheet/i),
    ).not.toBeInTheDocument();
  });
});

describe("header tab order", () => {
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
    expect(focusable).toContain(
      screen.getByRole("button", { name: /^Character:/ }),
    );
    expect(focusable.every((element) => element.tabIndex >= 0)).toBe(true);

    fireEvent.click(screen.getByRole("link", { name: "Skip to content" }));
    expect(document.getElementById("main")!).toHaveFocus();
    expect(window.location.hash).toBe("");
  });
});
