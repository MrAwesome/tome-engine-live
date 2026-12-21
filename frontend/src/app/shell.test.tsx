import { fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { staticData } from "../data/static";
import { parseHash, ROUTES, routeFromHash } from "./router";
import { Shell } from "./shell";

const DESTINATIONS = ["Search", "Character", "Charsheet", "Talents", "Prodigies"];

function jsonResponse(body: unknown, status = 200): Response {
  return {
    ok: status >= 200 && status < 300,
    status,
    statusText: status === 200 ? "OK" : "error",
    text: async () => JSON.stringify(body),
  } as unknown as Response;
}

const originalStaticFetch = (staticData as unknown as { fetchImpl: unknown })
  .fetchImpl;

afterEach(() => {
  vi.unstubAllGlobals();
  (staticData as unknown as { fetchImpl: unknown }).fetchImpl =
    originalStaticFetch;
});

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

  it("treats root and empty hashes as the Search landing screen", () => {
    expect(routeFromHash("").label).toBe("Search");
    expect(routeFromHash("#").label).toBe("Search");
    expect(routeFromHash("#/").label).toBe("Search");
  });

  it("resolves the legacy import hash to Character", () => {
    expect(routeFromHash("#/import").label).toBe("Character");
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

  it("falls back to Search for unknown top-level hashes", () => {
    expect(routeFromHash("#/nope").id).toBe("search");
    expect(routeFromHash("#/gear").id).toBe("search");
  });
});

describe("Shell", () => {
  it("lands on Search and keeps Import out of the top-level navigation", () => {
    window.location.hash = "";

    render(<Shell />);

    const nav = screen.getByRole("navigation", { name: "Main" });
    for (const label of DESTINATIONS) {
      expect(within(nav).getByRole("link", { name: label })).toBeInTheDocument();
    }
    expect(within(nav).queryByRole("link", { name: "Import" })).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "ToME Live" })).toHaveAttribute(
      "href",
      "#/search",
    );

    const bottom = screen.getByRole("navigation", { name: "Sections" });
    expect(within(bottom).getAllByRole("link")).toHaveLength(5);
    for (const label of DESTINATIONS) {
      expect(within(bottom).getByRole("link", { name: label })).toBeInTheDocument();
    }

    expect(screen.getByRole("searchbox")).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Preset: Late Game" }),
    ).toBeInTheDocument();
    for (const label of ["Charsheet", "Talents", "Prodigies"]) {
      const link = within(nav).getByRole("link", { name: label });
      expect(link).toHaveAttribute("href", "#/character");
      expect(link).toHaveAttribute("data-preset-locked", "true");
    }
    expect(
      within(nav).getByRole("link", { name: "Character" }),
    ).not.toHaveAttribute("data-preset-locked");
    expect(within(nav).getByRole("link", { name: "Search" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    expect(
      within(bottom).getByRole("link", { name: "Search" }),
    ).toHaveAttribute("aria-current", "page");
  });

  it.each(DESTINATIONS)("renders the %s screen selected by the hash", (label) => {
    window.location.hash = `#${routeFor(label).path}`;
    render(<Shell />);

    const nav = screen.getByRole("navigation", { name: "Main" });
    const bottom = screen.getByRole("navigation", { name: "Sections" });
    if (label === "Search") {
      expect(screen.getByRole("searchbox")).toBeInTheDocument();
    }
    expect(within(nav).getByRole("link", { name: label })).toHaveAttribute(
      "aria-current",
      "page",
    );
    expect(within(bottom).getByRole("link", { name: label })).toHaveAttribute(
      "aria-current",
      "page",
    );
  });
});

describe("backend outage banner", () => {
  it("shows exactly one offline banner and keeps the route mounted", async () => {
    window.location.hash = "#/character";
    const fetchImpl = vi.fn(async () =>
      jsonResponse({ error: "engine unavailable", code: "worker_unavailable" }, 503),
    );
    vi.stubGlobal("fetch", fetchImpl);
    (staticData as unknown as { fetchImpl: unknown }).fetchImpl = fetchImpl;

    render(<Shell />);

    const banner = await screen.findByText(
      "Backend offline — some descriptions and snapshots may be out of date.",
    );
    expect(banner).toHaveAttribute("role", "alert");
    expect(
      screen.getAllByText(
        "Backend offline — some descriptions and snapshots may be out of date.",
      ),
    ).toHaveLength(1);
    expect(
      screen.getByRole("tablist", { name: "Character sections" }),
    ).toBeInTheDocument();
    expect(
      screen.queryByText("Character tools are unavailable while the backend is offline."),
    ).not.toBeInTheDocument();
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
    const trigger = within(chip).getByRole("button", { name: /^Preset:/ });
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

    fireEvent.click(screen.getByRole("button", { name: /^Preset:/ }));
    const openPresets = screen.getByRole("group", { name: "Presets" });
    fireEvent.click(within(openPresets).getByRole("button", { name: "Late Game" }));

    fireEvent.click(screen.getByRole("button", { name: /^Preset:/ }));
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

    fireEvent.click(screen.getByRole("button", { name: /^Preset:/ }));
    expect(
      screen.queryByRole("button", { name: "Reset to preset" }),
    ).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Actions for Early Game" }));

    const actions = screen.getByRole("group", { name: "Actions for Early Game" });
    expect(within(actions).getByRole("button", { name: "Reset to preset" })).toBeEnabled();
    expect(within(actions).getByRole("button", { name: "Reset to saved" })).toBeDisabled();
    expect(within(actions).getByRole("button", { name: "Reset to saved vault" })).toBeDisabled();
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
      screen.getByRole("button", { name: /^Preset:/ }),
    );
    expect(focusable.every((element) => element.tabIndex >= 0)).toBe(true);

    fireEvent.click(screen.getByRole("link", { name: "Skip to content" }));
    expect(document.getElementById("main")!).toHaveFocus();
    expect(window.location.hash).toBe("");
  });
});
