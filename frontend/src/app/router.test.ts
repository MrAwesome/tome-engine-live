import { createElement } from "react";

import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import catalogJson from "../../fixtures/catalog.json";
import lateFireJson from "../../fixtures/preset-late-category-spell-fire.json";
import lateIndexJson from "../../fixtures/preset-late.json";
import { ApiError } from "../lib/api";
import type {
  Catalog,
  PresetCategory,
  PresetIndex,
} from "../lib/types";
import { DEFAULT_SETTINGS } from "../lib/settings";
import { useBuilderState, type BuilderStateValue } from "./builder-state";
import {
  categoryHref,
  categoryPathFromHash,
  DEFAULT_ROUTE,
  isRouteLockedByPreset,
  navHref,
  navigate,
  NAV_ROUTES,
  parseHash,
  ROUTES,
  routeFromHash,
  Router,
  searchHref,
  talentHref,
  talentIdFromHash,
  talentsCategoryHref,
  talentsCategoryPathFromHash,
  talentsTalentHref,
  talentsTalentIdFromHash,
} from "./router";
import { SearchScreen } from "./screens/search";

vi.mock("./builder-state", () => ({
  useBuilderState: vi.fn(),
}));

const useBuilderStateMock = vi.mocked(useBuilderState);
const catalog = catalogJson as unknown as Catalog;
const lateIndex = lateIndexJson as unknown as PresetIndex;
const lateFire = lateFireJson as unknown as PresetCategory;

/** Keep Browse focused on the deep-linked category so its row is on screen. */
const focusedIndex: PresetIndex = {
  ...lateIndex,
  categories: lateIndex.categories.filter(
    (category) => category.id === "spell/fire",
  ),
};

function makeLoadCategory() {
  return vi.fn<BuilderStateValue["loadPresetCategory"]>(
    async (context, categoryId) => {
      if (categoryId === "spell/fire") {
        return {
          status: "ready",
          data: lateFire,
          context,
          engineKey: `${lateFire.engine.version}:${lateFire.engine.dlcHash}`,
          source: "cache",
        };
      }
      return {
        status: "error",
        error: { error: "not loaded in this test", code: "test" },
      };
    },
  );
}

function builderValue(): BuilderStateValue {
  return {
    catalog,
    catalogState: { loading: false, error: null },
    presetIndex: focusedIndex,
    presetState: { loading: false, error: null },
    preset: "late",
    adept: false,
    setPreset: vi.fn(),
    setAdept: vi.fn(),
    presetContext: "late",
    loadPresetCategory: makeLoadCategory(),
    character: {
      mode: "preset",
      preset: "late",
      presetAdept: false,
      doc: null,
      dirty: false,
      docHash: null,
      transitionNotice: null,
      lastOpIndex: null,
      seedOpCount: 0,
    },
    characterStore: {} as BuilderStateValue["characterStore"],
    saveCurrentCharacter: vi.fn(async () => true),
    revertCurrentCharacter: vi.fn(async () => true),
    savedRevision: 0,
    snapshot: null,
    snapshotState: { loading: false, error: null },
    snapshotStale: false,
    fuzzyIndex: null,
    settings: { ...DEFAULT_SETTINGS },
    updateSettings: vi.fn(() => ({ ...DEFAULT_SETTINGS })),
    resetSettings: vi.fn(() => ({ ...DEFAULT_SETTINGS })),
    backendStatus: "up",
    backendAvailable: true,
    staticContexts: ["late", "late-adept"],
    engineMismatch: false,
    health: null,
    reportBackendFailure: vi.fn(),
  };
}

function stubCompactLayout(compact: boolean) {
  vi.stubGlobal(
    "matchMedia",
    vi.fn((query: string) => ({
      matches: query === "(max-width: 900px)" ? compact : false,
      media: query,
      onchange: null,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      addListener: vi.fn(),
      removeListener: vi.fn(),
      dispatchEvent: vi.fn(),
    })),
  );
}

beforeEach(() => {
  window.history.replaceState(null, "", "#/search");
  useBuilderStateMock.mockReturnValue(builderValue());
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("search landing route", () => {
  it("defaults empty hashes and unknown top-level paths to Search", () => {
    expect(DEFAULT_ROUTE).toBe("/search");
    expect(NAV_ROUTES.map((route) => route.label)).toEqual([
      "Search",
      "Character",
      "Charsheet",
      "Talents",
      "Prodigies",
    ]);

    for (const hash of ["", "#", "#/"]) {
      expect(routeFromHash(hash).id).toBe("search");
    }

    expect(routeFromHash("#/nope").id).toBe("search");
    expect(routeFromHash("#/talent/T_FLAME").id).toBe("search");
    expect(routeFromHash("#/search?q=fire").id).toBe("search");
    expect(routeFromHash("#/character/8a4f").id).toBe("character");
  });

  it("resolves the legacy import URL to Character without a stale route", () => {
    const location = parseHash("#/import");

    expect(location.route.id).toBe("character");
    expect(location.path).toBe("/character");
    expect(location.segments).toEqual(["character"]);
    expect(routeFromHash("#/import").id).toBe("character");
    expect(ROUTES.some((route) => route.id === "import")).toBe(false);
  });

  it("renders Search at the landing route", () => {
    window.location.hash = "";

    render(createElement(Router));

    expect(screen.getByRole("searchbox")).toBeInTheDocument();
  });
});

describe("preset-locked navigation", () => {
  const route = (id: string) => ROUTES.find((entry) => entry.id === id)!;

  it("locks Sheet, Talents, and Prodigies while only a preset is active", () => {
    for (const id of ["sheet", "talents", "prodigies"]) {
      expect(isRouteLockedByPreset(id, true)).toBe(true);
      expect(navHref(route(id), true)).toBe("#/character");
    }
    expect(isRouteLockedByPreset("character", true)).toBe(false);
    expect(isRouteLockedByPreset("search", true)).toBe(false);
    expect(navHref(route("character"), true)).toBe("#/character");
  });

  it("unlocks the routes once a character document exists", () => {
    for (const id of ["sheet", "talents", "prodigies"]) {
      expect(isRouteLockedByPreset(id, false)).toBe(false);
      expect(navHref(route(id), false)).toBe(`#${route(id).path}`);
    }
  });
});

describe("backend outage routing", () => {
  it("keeps Character mounted while the backend is down", () => {
    window.history.replaceState(null, "", "#/character");
    useBuilderStateMock.mockReturnValue({
      ...builderValue(),
      backendStatus: "down",
      backendAvailable: false,
    });

    render(createElement(Router));

    expect(
      screen.getByRole("tablist", { name: "Character sections" }),
    ).toBeInTheDocument();
    expect(
      screen.queryByText(/Character tools are unavailable/),
    ).not.toBeInTheDocument();
  });

  it("keeps a guarded route mounted while the first probe is unknown", () => {
    window.history.replaceState(null, "", "#/talents");
    useBuilderStateMock.mockReturnValue({
      ...builderValue(),
      backendStatus: "unknown",
      backendAvailable: false,
    });

    render(createElement(Router));

    expect(
      screen.getByRole("link", { name: "Start or import a character" }),
    ).toBeInTheDocument();
    expect(
      screen.queryByText("Checking backend availability…"),
    ).not.toBeInTheDocument();
  });
});

describe("search deep-link parsing", () => {
  it("keeps talent and category links on the Search screen", () => {
    expect(routeFromHash("#/talent/T_FLAME").id).toBe("search");
    expect(routeFromHash("#/search/category/spell/fire").id).toBe("search");
  });

  it("extracts a decoded talent id", () => {
    expect(talentIdFromHash(parseHash("#/talent/T_FLAME"))).toBe("T_FLAME");
    expect(talentIdFromHash(parseHash("#/search"))).toBeNull();
  });

  it("rejoins slash-separated and encoded category paths", () => {
    expect(
      categoryPathFromHash(parseHash("#/search/category/spell/fire")),
    ).toBe("spell/fire");
    expect(
      categoryPathFromHash(parseHash("#/search/category/wild-gift%2Ffire")),
    ).toBe("wild-gift/fire");
    expect(categoryPathFromHash(parseHash("#/search"))).toBeNull();
  });

  it("builds canonical hrefs with the active query", () => {
    expect(talentHref("T_FLAME")).toBe("#/talent/T_FLAME");
    expect(talentHref("T_FLAME", "fire")).toBe("#/talent/T_FLAME?q=fire");
    expect(categoryHref("spell/fire")).toBe("#/search/category/spell/fire");
    expect(categoryHref("spell/fire", "fire")).toBe(
      "#/search/category/spell/fire?q=fire",
    );
    expect(searchHref("flame")).toBe("#/search?q=flame");
  });

  it("navigates by pushing a hash entry and notifying the router", () => {
    const onChange = vi.fn();
    window.addEventListener("hashchange", onChange);

    navigate(talentHref("T_FLAME"));

    expect(window.location.hash).toBe("#/talent/T_FLAME");
    expect(onChange).toHaveBeenCalledTimes(1);

    navigate(searchHref("fire"), { replace: true });
    expect(window.location.hash).toBe("#/search?q=fire");
    window.removeEventListener("hashchange", onChange);
  });
});

describe("Talents deep-link parsing", () => {
  it("keeps talent and category links on the Talents screen", () => {
    expect(routeFromHash("#/talents").id).toBe("talents");
    expect(routeFromHash("#/talents/talent/T_FLAME").id).toBe("talents");
    expect(routeFromHash("#/talents/category/spell/fire").id).toBe("talents");
  });

  it("extracts a decoded Talents talent id", () => {
    expect(
      talentsTalentIdFromHash(parseHash("#/talents/talent/T_FLAME")),
    ).toBe("T_FLAME");
    expect(
      talentsTalentIdFromHash(parseHash("#/talents/talent/T%20FLAME")),
    ).toBe("T FLAME");
    expect(talentsTalentIdFromHash(parseHash("#/talents"))).toBeNull();
    expect(talentsTalentIdFromHash(parseHash("#/talent/T_FLAME"))).toBeNull();
  });

  it("rejoins slash-separated and encoded Talents category paths", () => {
    expect(
      talentsCategoryPathFromHash(
        parseHash("#/talents/category/spell/fire"),
      ),
    ).toBe("spell/fire");
    expect(
      talentsCategoryPathFromHash(
        parseHash("#/talents/category/wild-gift%2Ffire"),
      ),
    ).toBe("wild-gift/fire");
    expect(
      talentsCategoryPathFromHash(parseHash("#/talents/category")),
    ).toBeNull();
    expect(
      talentsCategoryPathFromHash(parseHash("#/search/category/spell/fire")),
    ).toBeNull();
  });

  it("builds canonical Talents hrefs", () => {
    expect(talentsTalentHref("T_FLAME")).toBe("#/talents/talent/T_FLAME");
    expect(talentsTalentHref("T FIRE")).toBe("#/talents/talent/T%20FIRE");
    expect(talentsCategoryHref("spell/fire")).toBe(
      "#/talents/category/spell/fire",
    );
  });
});

describe("SearchScreen deep links", () => {
  it("opens a talent inside its expanded category", async () => {
    window.history.replaceState(null, "", "#/talent/T_FLAME");
    render(createElement(SearchScreen));

    const toggle = await screen.findByTestId("browse-category-spell/fire");
    expect(toggle).toHaveAttribute("aria-expanded", "true");

    expect(
      await screen.findByRole("heading", { name: "Flame" }),
    ).toBeInTheDocument();
    expect(screen.getByTestId("search-results")).not.toHaveAttribute("hidden");
    expect(screen.getByTestId("search-detail")).not.toHaveAttribute("hidden");
  });

  it("opens a category deep link and expands it", async () => {
    window.history.replaceState(null, "", "#/search/category/spell/fire");
    render(createElement(SearchScreen));

    const toggle = await screen.findByTestId("browse-category-spell/fire");
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(
      await screen.findByRole("button", { name: "Open Flame" }),
    ).toBeInTheDocument();
  });

  it("keeps the category context for a result-list talent deep link", async () => {
    window.history.replaceState(null, "", "#/talent/T_FLAME?q=fire");
    render(createElement(SearchScreen));

    expect(
      await screen.findByRole("heading", { name: "Flame" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("searchbox")).toHaveValue("fire");
    expect(screen.getByTestId("search-body")).toHaveAttribute(
      "data-browse-category",
      "spell/fire",
    );
  });

  it("labels the detail pane with the category type and name", async () => {
    window.history.replaceState(null, "", "#/talent/T_FLAME");
    render(createElement(SearchScreen));

    await screen.findByRole("heading", { name: "Flame" });
    const detail = screen.getByTestId("search-detail");
    expect(within(detail).getByText("Spell / fire")).toBeInTheDocument();
    expect(within(detail).queryByRole("button", { name: "Fire" })).toBeNull();
  });

  it("shows a not-found state for an unknown talent and clears the old view", async () => {
    window.history.replaceState(null, "", "#/talent/T_FLAME");
    render(createElement(SearchScreen));

    await screen.findByRole("heading", { name: "Flame" });

    window.history.replaceState(null, "", "#/talent/T_MISSING");
    window.dispatchEvent(new Event("hashchange"));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      /Talent “T_MISSING” was not found/,
    );
    expect(
      screen.queryByRole("heading", { name: "Flame" }),
    ).not.toBeInTheDocument();
    expect(screen.getByRole("searchbox")).toHaveValue("");
  });

  it("does not expand an unknown category path", async () => {
    window.history.replaceState(null, "", "#/search/category/not/a/category");
    render(createElement(SearchScreen));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      /Category “not\/a\/category” was not found/,
    );
    expect(screen.getByTestId("search-body")).not.toHaveAttribute(
      "data-browse-category",
    );
  });

  it("writes the talent hash on selection and restores the list on back", async () => {
    window.history.replaceState(null, "", "#/search/category/spell/fire");
    render(createElement(SearchScreen));

    fireEvent.click(
      await screen.findByRole("button", { name: "Open Flame" }),
    );

    await waitFor(() => {
      expect(window.location.hash).toBe("#/talent/T_FLAME");
    });
    expect(
      await screen.findByRole("heading", { name: "Flame" }),
    ).toBeInTheDocument();

    // Browser Back returns to the category entry; the screen rebuilds that
    // pane client-side without a server round-trip.
    window.history.replaceState(null, "", "#/search/category/spell/fire");
    window.dispatchEvent(new Event("hashchange"));

    await waitFor(() => {
      expect(window.location.hash).toBe("#/search/category/spell/fire");
    });
    expect(
      await screen.findByRole("button", { name: "Open Flame" }),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("heading", { name: "Flame" }),
    ).not.toBeInTheDocument();
  });

  it("restores the Browse scroller offset from the history entry after Back", async () => {
    window.history.replaceState(null, "", "#/search");
    render(createElement(SearchScreen));

    fireEvent.click(await screen.findByTestId("browse-category-spell/fire"));
    await screen.findByRole("button", { name: "Open Flame" });

    const scroller = screen.getByTestId("browse-scroller");
    Object.defineProperty(scroller, "scrollTop", {
      configurable: true,
      get: () => 260,
      set: () => undefined,
    });

    fireEvent.click(screen.getByRole("button", { name: "Open Flame" }));
    await waitFor(() => {
      expect(window.location.hash).toBe("#/talent/T_FLAME");
    });

    window.history.back();

    await waitFor(() => {
      expect(window.location.hash).toBe("#/search");
    });
    const restored = await screen.findByTestId("browse-scroller");
    await waitFor(() => {
      expect(restored).toHaveAttribute("data-restored-scroll", "260");
    });
  });

  it("uses real browser Back for Back to results when an entry exists", async () => {
    stubCompactLayout(true);
    window.history.replaceState(null, "", "#/search");
    render(createElement(SearchScreen));

    fireEvent.click(await screen.findByTestId("browse-category-spell/fire"));
    fireEvent.click(
      await screen.findByRole("button", { name: "Open Flame" }),
    );
    await screen.findByRole("heading", { name: "Flame" });

    const backSpy = vi
      .spyOn(window.history, "back")
      .mockImplementation(() => undefined);
    fireEvent.click(screen.getByRole("button", { name: "Back to results" }));
    expect(backSpy).toHaveBeenCalledTimes(1);
  });

  it("shows one pane on mobile and returns to the results", async () => {
    stubCompactLayout(true);
    window.history.replaceState(null, "", "#/talent/T_FLAME");
    render(createElement(SearchScreen));

    expect(
      await screen.findByRole("heading", { name: "Flame" }),
    ).toBeInTheDocument();
    expect(screen.getByTestId("search-results")).toHaveAttribute("hidden");
    expect(screen.getByTestId("search-detail")).not.toHaveAttribute("hidden");

    fireEvent.click(
      screen.getByRole("button", { name: "Back to results" }),
    );

    await waitFor(() => {
      expect(window.location.hash).toBe("#/search");
    });
    expect(screen.queryByTestId("search-detail")).not.toBeInTheDocument();
    expect(screen.getByTestId("search-results")).not.toHaveAttribute("hidden");
  });

  it("re-probes /health when the detail loader hits a backend failure", async () => {
    // A talent outside the focused Browse index keeps the category-browser
    // body out of this path; the scroll restoration offset also skips its
    // category fetch so only the detail loader calls the failing transport.
    window.history.replaceState(
      { searchScroll: { browse: 0 } },
      "",
      "#/talent/T_ABDUCTION",
    );
    const value = builderValue();
    const reportBackendFailure = vi.fn();
    value.reportBackendFailure = reportBackendFailure;
    value.loadPresetCategory = vi.fn<BuilderStateValue["loadPresetCategory"]>(
      async () => {
        throw new ApiError(
          { error: "network request failed", code: "network_error" },
          0,
        );
      },
    );
    useBuilderStateMock.mockReturnValue(value);

    render(createElement(SearchScreen));

    await waitFor(() => {
      expect(reportBackendFailure).toHaveBeenCalledTimes(1);
    });
  });
});
