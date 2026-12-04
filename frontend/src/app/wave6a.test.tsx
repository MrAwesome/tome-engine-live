import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { staticData, staticPresetBundles } from "../data/static";
import { presetBundles } from "../data/presets";
import type {
  Catalog,
  EngineIdentity,
  PresetCategory,
  PresetIndex,
} from "../lib/types";
import { BuilderProvider, useBuilderState } from "./builder-state";
import { Shell } from "./shell";
import { SearchScreen } from "./screens/search";

const engine: EngineIdentity = {
  version: "1.7.6",
  dlcs: ["ashes-urhrok-1.1.4"],
  dlcHash: "56056ea6",
};

const catalog = {
  schema: 1,
  engine,
  generatedAt: "2026-12-03T00:00:00Z",
  campaigns: [],
  races: [],
  classes: [],
  categories: [
    {
      id: "spell/fire",
      name: "Fire",
      type: "spell",
      generic: false,
      description: "Fire magic",
      talentIds: ["T_FLAME"],
      commonMasteries: [1, 1.3],
      sourceKinds: ["class"],
    },
  ],
  talents: [
    {
      id: "T_FLAME",
      name: "Flame",
      categoryId: "spell/fire",
      tier: 1,
      points: 1,
      generic: false,
      hidden: false,
      sourceKinds: ["class"],
    },
  ],
  prodigies: [],
  optionalCategories: [],
  permanentItems: [],
  permanentActions: [],
} as unknown as Catalog;

function index(context: "late" | "late-adept"): PresetIndex {
  return {
    schema: 1,
    engine,
    preset: "late",
    adept: context === "late-adept",
    categories: [
      {
        id: "spell/fire",
        name: "Fire",
        type: "spell",
        generic: false,
        talentCount: 1,
        bundle: "category/spell-fire.json",
      },
    ],
  };
}

function category(context: "late" | "late-adept"): PresetCategory {
  return {
    schema: 1,
    engine,
    preset: "late",
    adept: context === "late-adept",
    category: catalog.categories[0],
    talents: [
      {
        id: "T_FLAME",
        name: "Flame",
        points: 1,
        mastery: 1.3,
        rawLevel: 5,
        effectiveLevel: 6.5,
        description: "<p>Flame description</p>",
      },
    ],
  } as PresetCategory;
}

const manifest = {
  schema: 1,
  engine,
  dataVersion: "test-data-version",
  catalog: { path: "catalog.json", bytes: 1 },
  presetContexts: ["late", "late-adept"],
  presets: {
    late: {
      index: { path: "presets/late/index.json", bytes: 1 },
      categories: {
        "spell/fire": {
          path: "presets/late/category/spell-fire.json",
          bytes: 1,
        },
      },
    },
    "late-adept": {
      index: { path: "presets/late-adept/index.json", bytes: 1 },
      categories: {
        "spell/fire": {
          path: "presets/late-adept/category/spell-fire.json",
          bytes: 1,
        },
      },
    },
  },
};

function jsonResponse(body: unknown, status = 200): Response {
  return {
    ok: status >= 200 && status < 300,
    status,
    statusText: status === 200 ? "OK" : "error",
    text: async () => JSON.stringify(body),
  } as unknown as Response;
}

function pathOf(input: RequestInfo | URL): string {
  const url =
    typeof input === "string"
      ? input
      : input instanceof URL
        ? input.toString()
        : input.url;
  return new URL(url, "http://localhost").pathname;
}

interface FetchOptions {
  health: "up" | "down";
  healthEngine?: EngineIdentity;
  earlyIndex?: PresetIndex;
}

/**
 * Stub both the global fetch and the module-level static client.
 *
 * `staticData` is a singleton created at import time, when it captures the
 * global `fetch`. `vi.stubGlobal` replaces the global but not that captured
 * reference, so point the client's fetch at the stub explicitly.
 */
function stubFetch(impl: unknown): void {
  vi.stubGlobal("fetch", impl);
  (staticData as unknown as { fetchImpl: unknown }).fetchImpl = impl;
}

function installFetch(options: FetchOptions): string[] {
  const calls: string[] = [];
  stubFetch(
    vi.fn(async (input: RequestInfo | URL) => {
      const path = pathOf(input);
      calls.push(path);

      if (path === "/health") {
        return options.health === "up"
          ? jsonResponse({
              status: "ok",
              engine: options.healthEngine ?? engine,
            })
          : jsonResponse(
              { error: "engine unavailable", code: "worker_unavailable" },
              503,
            );
      }

      if (path === "/builder-data/manifest.json") return jsonResponse(manifest);
      if (path === "/builder-data/catalog.json") return jsonResponse(catalog);
      if (path === "/builder-data/presets/late/index.json") {
        return jsonResponse(index("late"));
      }
      if (path === "/builder-data/presets/late-adept/index.json") {
        return jsonResponse(index("late-adept"));
      }
      if (path.startsWith("/builder-data/presets/late/category/")) {
        return jsonResponse(category("late"));
      }
      if (path.startsWith("/builder-data/presets/late-adept/category/")) {
        return jsonResponse(category("late-adept"));
      }

      if (path === "/builder/catalog") return jsonResponse(catalog);
      if (path === "/builder/presets/early/index.json" && options.earlyIndex) {
        return jsonResponse(options.earlyIndex);
      }
      if (path.startsWith("/builder/presets/")) {
        return jsonResponse(
          { error: "unexpected preset request", code: "http_404" },
          404,
        );
      }

      return jsonResponse({ error: `unexpected ${path}`, code: "http_404" }, 404);
    }),
  );
  return calls;
}

function earlyIndex(): PresetIndex {
  return {
    schema: 1,
    engine,
    preset: "early",
    adept: false,
    categories: [],
  };
}

function StateProbe() {
  const state = useBuilderState();
  return (
    <div>
      <span data-testid="backend">{state.backendStatus}</span>
      <span data-testid="contexts">{state.staticContexts.join(",")}</span>
      <span data-testid="catalog-count">{state.catalog?.talents.length ?? -1}</span>
      <span data-testid="preset-name">{state.presetIndex?.preset ?? ""}</span>
      <span data-testid="preset-error">{state.presetState.error ?? ""}</span>
      <span data-testid="mismatch">{String(state.engineMismatch)}</span>
    </div>
  );
}

beforeEach(() => {
  staticData.clear();
  staticPresetBundles.clear();
  presetBundles.clear();
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("Wave 6A boot", () => {
  it("loads static catalog and Late indexes without /builder/catalog", async () => {
    const calls = installFetch({ health: "up" });

    render(
      <BuilderProvider initialPreset="late">
        <StateProbe />
      </BuilderProvider>,
    );

    await waitFor(() => {
      expect(screen.getByTestId("catalog-count")).toHaveTextContent("1");
    });
    expect(screen.getByTestId("contexts")).toHaveTextContent("late,late-adept");
    expect(screen.getByTestId("backend")).toHaveTextContent("up");

    await waitFor(() => {
      expect(calls).toContain("/builder-data/presets/late/index.json");
      expect(calls).toContain("/builder-data/presets/late-adept/index.json");
    });
    expect(calls).not.toContain("/builder/catalog");
  });

  it("waits for /health before mounting a guarded deep link", async () => {
    window.location.hash = "#/character";
    const calls: string[] = [];
    stubFetch(
      vi.fn(async (input: RequestInfo | URL) => {
        const path = pathOf(input);
        calls.push(path);
        if (path === "/health") return new Promise<Response>(() => undefined);
        if (path === "/builder-data/manifest.json") return jsonResponse(manifest);
        if (path === "/builder-data/catalog.json") return jsonResponse(catalog);
        if (path === "/builder-data/presets/late/index.json") {
          return jsonResponse(index("late"));
        }
        if (path === "/builder-data/presets/late-adept/index.json") {
          return jsonResponse(index("late-adept"));
        }
        return jsonResponse({ error: "not found", code: "http_404" }, 404);
      }),
    );

    render(<Shell />);

    expect(
      await screen.findByText("Checking backend availability…"),
    ).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(
      "Character",
    );
    expect(
      screen.queryByRole("tablist", { name: "Character sections" }),
    ).not.toBeInTheDocument();

    await waitFor(() => {
      expect(calls).toContain("/builder-data/catalog.json");
    });
    expect(calls).not.toContain("/builder/snapshot");
    expect(calls.some((path) => path.startsWith("/vault"))).toBe(false);
    expect(calls.some((path) => path.startsWith("/players"))).toBe(false);
  });

  it("falls back to the network preset index for Early while healthy", async () => {
    const calls = installFetch({ health: "up", earlyIndex: earlyIndex() });

    render(
      <BuilderProvider initialPreset="early">
        <StateProbe />
      </BuilderProvider>,
    );

    await waitFor(() => {
      expect(screen.getByTestId("backend")).toHaveTextContent("up");
      expect(screen.getByTestId("preset-name")).toHaveTextContent("early");
    });
    expect(calls).toContain("/builder/presets/early/index.json");
  });
});

describe("Wave 6A backend-down policy", () => {
  it("keeps Late browse usable from static data without backend requests", async () => {
    window.location.hash = "#/search";
    const calls = installFetch({ health: "down" });

    render(
      <BuilderProvider initialPreset="late">
        <SearchScreen />
      </BuilderProvider>,
    );

    const toggle = await screen.findByRole("button", { name: /^Fire,/ });
    fireEvent.click(toggle);

    await waitFor(() => {
      expect(screen.getByText("Flame")).toBeInTheDocument();
    });

    expect(
      calls.some((path) => path.startsWith("/builder/presets/")),
    ).toBe(false);
    expect(calls.some((path) => path.startsWith("/talents"))).toBe(false);
    expect(calls.some((path) => path.startsWith("/vault"))).toBe(false);
    expect(calls.some((path) => path.startsWith("/players"))).toBe(false);
    expect(calls).not.toContain("/builder/snapshot");
  });

  it("shows the switch-to-Late action for Early/Mid and does not fetch them", async () => {
    window.location.hash = "#/search";
    const calls = installFetch({ health: "down" });

    render(
      <BuilderProvider initialPreset="early">
        <SearchScreen />
      </BuilderProvider>,
    );

    expect(
      await screen.findByText(
        "Early Game and Mid Game presets need the backend. Switch to Late Game.",
      ),
    ).toBeInTheDocument();
    const switchButton = screen.getByRole("button", {
      name: "Switch to Late Game",
    });

    expect(
      calls.some((path) => path.startsWith("/builder/presets/")),
    ).toBe(false);

    fireEvent.click(switchButton);

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /^Fire,/ })).toBeInTheDocument();
    });
    expect(
      calls.some((path) => path.startsWith("/builder/presets/")),
    ).toBe(false);
  });

  it("renders an unavailable panel for direct character routes", async () => {
    window.location.hash = "#/talents";
    installFetch({ health: "down" });

    render(<Shell />);

    expect(
      await screen.findByText(
        "Character tools are unavailable while the backend is offline.",
      ),
    ).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(
      "Talents",
    );
  });

  it("recovers when /health succeeds on focus", async () => {
    let healthy = false;
    const calls: string[] = [];
    stubFetch(
      vi.fn(async (input: RequestInfo | URL) => {
        const path = pathOf(input);
        calls.push(path);
        if (path === "/health") {
          return healthy
            ? jsonResponse({ status: "ok", engine })
            : jsonResponse(
                { error: "engine unavailable", code: "worker_unavailable" },
                503,
              );
        }
        if (path === "/builder-data/manifest.json") return jsonResponse(manifest);
        if (path === "/builder-data/catalog.json") return jsonResponse(catalog);
        if (path === "/builder-data/presets/late/index.json") {
          return jsonResponse(index("late"));
        }
        if (path === "/builder-data/presets/late-adept/index.json") {
          return jsonResponse(index("late-adept"));
        }
        if (path === "/builder/presets/early/index.json") {
          return jsonResponse(earlyIndex());
        }
        return jsonResponse({ error: "not found", code: "http_404" }, 404);
      }),
    );

    render(
      <BuilderProvider initialPreset="early">
        <StateProbe />
      </BuilderProvider>,
    );

    await waitFor(() => {
      expect(screen.getByTestId("backend")).toHaveTextContent("down");
    });

    healthy = true;
    window.dispatchEvent(new Event("focus"));

    await waitFor(() => {
      expect(screen.getByTestId("backend")).toHaveTextContent("up");
    });
  });
});

describe("Wave 6A engine mismatch", () => {
  it("disables character routes but keeps search on static data", async () => {
    window.location.hash = "#/character";
    installFetch({
      health: "up",
      healthEngine: {
        version: "1.7.5",
        dlcs: [],
        dlcHash: "different",
      },
    });

    render(<Shell />);

    expect(
      (await screen.findAllByText(
        "This character tool needs a matching game version.",
      )).length,
    ).toBeGreaterThan(0);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(
      "Character",
    );

    window.history.replaceState(null, "", "#/search");
    fireEvent(window, new Event("hashchange"));

    expect(await screen.findByRole("heading", { level: 1 })).toHaveTextContent(
      "Search",
    );
  });
});
