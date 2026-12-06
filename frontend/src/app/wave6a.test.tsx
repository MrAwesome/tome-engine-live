import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { staticData, staticPresetBundles } from "../data/static";
import { presetBundles } from "../data/presets";
import { CharacterImport } from "../features/character/import/character-import";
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
  /** Serve the static catalog; tests that avoid CharacterCreate can turn it off. */
  staticCatalog?: boolean;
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

function snapshotResponse(): unknown {
  return {
    schema: 1,
    engine,
    contextKey: "test",
    context: { player: {}, derived: {} },
    known: { talents: {}, categories: {} },
    effectiveLevels: {},
    pools: {
      stats: 0,
      class: 0,
      generic: 0,
      category: 0,
      prodigy: 0,
      manualApplied: false,
      sources: {},
    },
    prodigies: {
      known: [],
      ringGranted: null,
      points: 0,
      slots: {
        level25: false,
        level42: false,
        christmas: false,
        ring: false,
      },
    },
    items: { permanent: [] },
    warnings: [],
  };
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

      if (path === "/builder-data/manifest.json") {
        return options.staticCatalog === false
          ? jsonResponse({ error: "no static data", code: "http_404" }, 404)
          : jsonResponse(manifest);
      }
      if (path === "/builder-data/catalog.json") {
        return options.staticCatalog === false
          ? jsonResponse({ error: "no static data", code: "http_404" }, 404)
          : jsonResponse(catalog);
      }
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
      if (path === "/builder/snapshot") return jsonResponse(snapshotResponse());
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
      <span data-testid="catalog-stale">
        {String(state.catalogState.stale ?? false)}
      </span>
      <span data-testid="preset-name">{state.presetIndex?.preset ?? ""}</span>
      <span data-testid="preset-error">{state.presetState.error ?? ""}</span>
      <span data-testid="preset-stale">
        {String(state.presetState.stale ?? false)}
      </span>
      <span data-testid="has-doc">{String(Boolean(state.character.doc))}</span>
      <span data-testid="snapshot-stale">{String(state.snapshotStale)}</span>
      <span data-testid="mismatch">{String(state.engineMismatch)}</span>
      <button
        type="button"
        onClick={() => {
          state.startPreset?.();
        }}
      >
        Start preset
      </button>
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

  it("mounts Character before /health resolves without backend requests", async () => {
    window.location.hash = "#/character";
    const calls: string[] = [];
    stubFetch(
      vi.fn(async (input: RequestInfo | URL) => {
        const path = pathOf(input);
        calls.push(path);
        if (path === "/health") return new Promise<Response>(() => undefined);
        return jsonResponse({ error: "not found", code: "http_404" }, 404);
      }),
    );

    render(<Shell />);

    expect(
      screen.getByRole("heading", { name: "Character", level: 1 }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("tablist", { name: "Character sections" }),
    ).toBeInTheDocument();
    expect(
      screen.getByLabelText("te4.org username or vault URL:"),
    ).toBeInTheDocument();
    expect(
      screen.queryByText("Checking backend availability…"),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByText(
        "Backend offline — some descriptions and snapshots may be out of date.",
      ),
    ).not.toBeInTheDocument();

    expect(calls).toContain("/health");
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

  it("keeps Character and Import mounted while the backend is down", async () => {
    window.location.hash = "#/character";
    installFetch({ health: "down", staticCatalog: false });

    render(<Shell />);

    expect(
      await screen.findByText(
        "Backend offline — some descriptions and snapshots may be out of date.",
      ),
    ).toBeInTheDocument();
    expect(
      screen.getAllByText(
        "Backend offline — some descriptions and snapshots may be out of date.",
      ),
    ).toHaveLength(1);
    expect(
      screen.getByRole("heading", { name: "Character", level: 1 }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("tablist", { name: "Character sections" }),
    ).toBeInTheDocument();
    expect(
      screen.getByLabelText("te4.org username or vault URL:"),
    ).toBeInTheDocument();
    expect(
      screen.queryByText(
        "Character tools are unavailable while the backend is offline.",
      ),
    ).not.toBeInTheDocument();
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

  it("keeps an in-progress import field and listing across down→up", async () => {
    window.location.hash = "#/character";
    let healthy = true;
    stubFetch(
      vi.fn(async (input: RequestInfo | URL) => {
        const path = pathOf(input);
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
        if (path.startsWith("/players/")) {
          return jsonResponse({
            username: "gleesus",
            user_id: "1",
            count: 1,
            characters: [
              {
                character_name: "Debuffy the level 13 Doomelf Wyrmic",
                game: "tome",
                last_updated: "1 hour ago",
                character_vault_link: "https://te4.org/characters/1/tome/dead",
                is_dead: false,
                is_winner: false,
              },
            ],
          });
        }
        return jsonResponse({ error: "not found", code: "http_404" }, 404);
      }),
    );

    render(
      <BuilderProvider initialPreset="late">
        <StateProbe />
        <CharacterImport onImport={vi.fn()} />
      </BuilderProvider>,
    );

    await waitFor(() => {
      expect(screen.getByTestId("backend")).toHaveTextContent("up");
    });

    const input = screen.getByLabelText("te4.org username or vault URL:");
    fireEvent.change(input, { target: { value: "gleesus" } });
    fireEvent.click(screen.getByRole("button", { name: "Import" }));

    expect(
      await screen.findByText("Characters for gleesus"),
    ).toBeInTheDocument();
    expect(
      screen.getByText("Debuffy the level 13 Doomelf Wyrmic"),
    ).toBeInTheDocument();

    healthy = false;
    window.dispatchEvent(new Event("focus"));
    await waitFor(() => {
      expect(screen.getByTestId("backend")).toHaveTextContent("down");
    });

    expect(input).toHaveValue("gleesus");
    expect(screen.getByText("Characters for gleesus")).toBeInTheDocument();
    expect(
      screen.getByText("Debuffy the level 13 Doomelf Wyrmic"),
    ).toBeInTheDocument();

    healthy = true;
    window.dispatchEvent(new Event("focus"));
    await waitFor(() => {
      expect(screen.getByTestId("backend")).toHaveTextContent("up");
    });

    expect(input).toHaveValue("gleesus");
    expect(screen.getByText("Characters for gleesus")).toBeInTheDocument();
    expect(
      screen.getByText("Debuffy the level 13 Doomelf Wyrmic"),
    ).toBeInTheDocument();
  });

  it("keeps a loaded document and Early index when health goes down", async () => {
    let healthy = true;
    stubFetch(
      vi.fn(async (input: RequestInfo | URL) => {
        const path = pathOf(input);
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
        if (path === "/builder/snapshot") return jsonResponse(snapshotResponse());
        return jsonResponse({ error: "not found", code: "http_404" }, 404);
      }),
    );

    render(
      <BuilderProvider initialPreset="early">
        <StateProbe />
      </BuilderProvider>,
    );

    await waitFor(() => {
      expect(screen.getByTestId("backend")).toHaveTextContent("up");
      expect(screen.getByTestId("preset-name")).toHaveTextContent("early");
    });

    fireEvent.click(screen.getByRole("button", { name: "Start preset" }));
    await waitFor(() => {
      expect(screen.getByTestId("has-doc")).toHaveTextContent("true");
    });

    healthy = false;
    window.dispatchEvent(new Event("focus"));
    await waitFor(() => {
      expect(screen.getByTestId("backend")).toHaveTextContent("down");
      expect(screen.getByTestId("preset-stale")).toHaveTextContent("true");
    });

    expect(screen.getByTestId("has-doc")).toHaveTextContent("true");
    expect(screen.getByTestId("preset-name")).toHaveTextContent("early");
    expect(screen.getByTestId("snapshot-stale")).toHaveTextContent("true");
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

    expect(await screen.findByRole("searchbox")).toBeInTheDocument();
  });
});
