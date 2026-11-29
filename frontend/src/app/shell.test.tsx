import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { ROUTES, routeFromHash } from "./router";
import { Shell } from "./shell";

const DESTINATIONS = ["Search", "Character", "Sheet", "Talents", "Prodigies"];

describe("routeFromHash", () => {
  it("maps every destination hash to its route", () => {
    for (const label of DESTINATIONS) {
      const route = ROUTES.find((candidate) => candidate.label === label);
      expect(route, label).toBeDefined();
      expect(routeFromHash(`#${route?.path}`).label).toBe(label);
    }
  });

  it("treats an empty hash as the default screen", () => {
    expect(routeFromHash("").label).toBe("Search");
    expect(routeFromHash("#/").label).toBe("Search");
  });

  it("falls back to not-found for unknown hashes", () => {
    expect(routeFromHash("#/nope").id).toBe("not-found");
  });
});

describe("Shell", () => {
  it("renders the navigation and the default screen", () => {
    render(<Shell />);

    const nav = screen.getByRole("navigation", { name: "Main" });
    for (const label of DESTINATIONS) {
      expect(nav).toHaveTextContent(label);
    }
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Search");
    expect(screen.getByRole("link", { name: "Search" })).toHaveAttribute(
      "aria-current",
      "page",
    );
  });

  it("renders the screen selected by the hash", () => {
    window.location.hash = "#/talents";
    render(<Shell />);

    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Talents");
  });
});
