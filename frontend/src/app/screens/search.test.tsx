import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { useEffect } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  ToastHost,
  clearToasts,
} from "../../components/toast/toast";
import {
  clearPresetRenderContextCache,
  presetBundles,
} from "../../data/presets";
import { staticData, staticPresetBundles } from "../../data/static";
import type {
  Catalog,
  EngineIdentity,
  PresetCategory,
  PresetIndex,
} from "../../lib/types";
import { BuilderProvider, useBuilderState } from "../builder-state";
import { SearchScreen } from "./search";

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
    context: {
      player: { level: 50 },
      derived: { spellpower: 100 },
    },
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

function category(
  context: "late" | "late-adept",
  description: string,
): PresetCategory {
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
        description: `<p>${description}</p>`,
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

function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (reason?: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

interface DeferredFetch {
  calls: string[];
  late: ReturnType<typeof deferred<Response>>;
  adept: ReturnType<typeof deferred<Response>>;
}

function installDeferredFetch(): DeferredFetch {
  const calls: string[] = [];
  const late = deferred<Response>();
  const adept = deferred<Response>();
  const fetchImpl = vi.fn(async (input: RequestInfo | URL) => {
    const path = pathOf(input);
    calls.push(path);

    if (path === "/health") return jsonResponse({ status: "ok", engine });
    if (path === "/builder-data/manifest.json") return jsonResponse(manifest);
    if (path === "/builder-data/catalog.json") return jsonResponse(catalog);
    if (path === "/builder-data/presets/late/index.json") {
      return jsonResponse(index("late"));
    }
    if (path === "/builder-data/presets/late-adept/index.json") {
      return jsonResponse(index("late-adept"));
    }
    if (path === "/builder-data/presets/late/category/spell-fire.json") {
      return late.promise;
    }
    if (path === "/builder-data/presets/late-adept/category/spell-fire.json") {
      return adept.promise;
    }
    return jsonResponse({ error: `unexpected ${path}`, code: "http_404" }, 404);
  });

  // `staticData` captured the global fetch at import time; point both at the
  // same stub so the static client and the builder state share the fixture.
  vi.stubGlobal("fetch", fetchImpl);
  (staticData as unknown as { fetchImpl: unknown }).fetchImpl = fetchImpl;
  return { calls, late, adept };
}

interface AdvancedFetch {
  calls: string[];
  posts: Array<{ path: string; body: Record<string, unknown> }>;
  snapshotBodies: Array<Record<string, unknown>>;
}

interface AdvancedFetchOptions {
  catalog?: Catalog;
  snapshot?:
    | Record<string, unknown>
    | ((body: Record<string, unknown>) => Record<string, unknown>);
}

const defaultSnapshotResponse = {
  schema: 1,
  engine,
  contextKey: "known-zero-points",
  context: {
    player: { level: 10 },
    derived: { spellpower: 10 },
  },
  known: {
    talents: {},
    categories: { "spell/fire": { known: true, mastery: 1.3 } },
  },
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

function installAdvancedFetch(
  options: AdvancedFetchOptions = {},
): AdvancedFetch {
  const calls: string[] = [];
  const posts: Array<{ path: string; body: Record<string, unknown> }> = [];
  const snapshotBodies: Array<Record<string, unknown>> = [];
  const fetchImpl = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const path = pathOf(input);
    const method = init?.method ?? "GET";
    calls.push(`${method} ${path}`);

    if (path === "/health") return jsonResponse({ status: "ok", engine });
    if (path === "/builder-data/manifest.json") return jsonResponse(manifest);
    if (path === "/builder-data/catalog.json") {
      return jsonResponse(options.catalog ?? catalog);
    }
    if (path === "/builder-data/presets/late/index.json") {
      return jsonResponse(index("late"));
    }
    if (path === "/builder-data/presets/late-adept/index.json") {
      return jsonResponse(index("late-adept"));
    }
    if (path === "/builder-data/presets/late/category/spell-fire.json") {
      return jsonResponse(category("late", "Preset description"));
    }
    if (path === "/builder-data/presets/late-adept/category/spell-fire.json") {
      return jsonResponse(category("late-adept", "Preset description"));
    }
    if (path === "/builder/presets/late/context.json") {
      return jsonResponse({
        schema: 1,
        engine,
        preset: "late",
        adept: false,
        context: {
          player: { level: 50 },
          derived: { spellpower: 100 },
        },
      });
    }
    if (path === "/builder/presets/late-adept/context.json") {
      return jsonResponse({
        schema: 1,
        engine,
        preset: "late",
        adept: true,
        context: {
          player: { level: 50 },
          derived: { spellpower: 101 },
        },
      });
    }
    if (path === "/builder/snapshot" && method === "POST") {
      const body = JSON.parse(String(init?.body ?? "{}")) as Record<
        string,
        unknown
      >;
      snapshotBodies.push(body);
      const snapshotBody =
        typeof options.snapshot === "function"
          ? options.snapshot(body)
          : options.snapshot;
      return jsonResponse(snapshotBody ?? defaultSnapshotResponse);
    }
    if (path === "/talents/T_FLAME" && method === "POST") {
      const body = JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>;
      posts.push({ path, body });
      return jsonResponse({
        id: "T_FLAME",
        name: "Flame",
        description:
          '<p>Advanced <acronym class="talent-points" title="Values for talent levels 1-5"><span class="talent-point talent-point-3">42</span></acronym></p>',
        mode: "activated",
        points: 5,
        require: ["Level 1, Magic 10"],
        range: "<span>10</span>",
        cooldown: "<b>3</b>",
        cost:
          '<span class="talent-point talent-point-2">12</span><script>alert(1)</script>',
        use_speed: "Spell (100% of a turn)",
      });
    }
    return jsonResponse({ error: `unexpected ${method} ${path}`, code: "http_404" }, 404);
  });

  vi.stubGlobal("fetch", fetchImpl);
  (staticData as unknown as { fetchImpl: unknown }).fetchImpl = fetchImpl;
  return { calls, posts, snapshotBodies };
}

function installClipboard() {
  const writeText = vi.fn().mockResolvedValue(undefined);
  Object.defineProperty(navigator, "clipboard", {
    configurable: true,
    value: { writeText },
  });
  return writeText;
}

function failClipboard() {
  const writeText = vi.fn().mockRejectedValue(new Error("clipboard denied"));
  Object.defineProperty(navigator, "clipboard", {
    configurable: true,
    value: { writeText },
  });
  Object.defineProperty(document, "execCommand", {
    configurable: true,
    value: vi.fn().mockReturnValue(false),
  });
  const prompt = vi.spyOn(window, "prompt").mockReturnValue(null);
  return { writeText, prompt };
}

function StartKnownCharacter() {
  const { character, characterStore } = useBuilderState();

  useEffect(() => {
    if (character.doc) return;
    characterStore.create({
      name: "Known Zero",
      identity: {
        race: "Cornac",
        subrace: "Cornac",
        class: "Adventurer",
        subclass: "Adventurer",
        sex: "Female",
      },
      campaign: {
        world: "Maj'Eyal",
        difficulty: "Insane",
        permadeath: "Roguelike",
      },
      level: 10,
      base: {
        talents_types: {
          "spell/fire": { known: true, mastery: 1.3 },
        },
      },
    });
  }, [character.doc, characterStore]);

  return null;
}

function StartUnlearnedCharacter() {
  const { character, characterStore } = useBuilderState();

  useEffect(() => {
    if (character.doc) return;
    characterStore.create({
      name: "Fresh Character",
      identity: {
        race: "Cornac",
        subrace: "Cornac",
        class: "Adventurer",
        subclass: "Adventurer",
        sex: "Female",
      },
      campaign: {
        world: "Maj'Eyal",
        difficulty: "Insane",
        permadeath: "Roguelike",
      },
      level: 10,
      base: {
        talents_types: {},
      },
    });
  }, [character.doc, characterStore]);

  return null;
}

function lastSnapshotOp(fetch: AdvancedFetch): Record<string, unknown> | undefined {
  const body = fetch.snapshotBodies.at(-1);
  const character = body?.character as
    | { ops?: Array<Record<string, unknown>> }
    | undefined;
  return character?.ops?.at(-1);
}

async function flushPromises(): Promise<void> {
  await new Promise((resolve) => setTimeout(resolve, 0));
}

beforeEach(() => {
  staticData.clear();
  staticPresetBundles.clear();
  presetBundles.clear();
  clearPresetRenderContextCache();
  clearToasts();
  window.location.hash = "#/talent/T_FLAME";
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  delete (navigator as unknown as { clipboard?: unknown }).clipboard;
  delete (document as unknown as { execCommand?: unknown }).execCommand;
  window.location.hash = "";
});

describe("Search detail context keying", () => {
  it("discards a pending description from the previous Adept context", async () => {
    const { calls, late, adept } = installDeferredFetch();

    render(
      <BuilderProvider initialPreset="late">
        <SearchScreen />
      </BuilderProvider>,
    );

    const toggle = await screen.findByRole("checkbox", { name: "Adept" });
    await waitFor(() => {
      expect(calls).toContain(
        "/builder-data/presets/late/category/spell-fire.json",
      );
    });

    fireEvent.click(toggle);
    expect(toggle).toBeChecked();
    expect(await screen.findByText("Loading description…")).toBeInTheDocument();

    await act(async () => {
      late.resolve(jsonResponse(category("late", "Normal description")));
      await flushPromises();
    });

    // The old request settled after the context changed; it must not be shown
    // as the new Adept context's description.
    expect(screen.queryByText("Normal description")).not.toBeInTheDocument();
    expect(screen.getByText("Loading description…")).toBeInTheDocument();

    await act(async () => {
      adept.resolve(jsonResponse(category("late-adept", "Adept description")));
      await flushPromises();
    });

    expect(await screen.findByText("Adept description")).toBeInTheDocument();
    expect(screen.queryByText("Normal description")).not.toBeInTheDocument();
  });

  it("renders the five-value preset display from the synthetic context", async () => {
    const { posts } = installAdvancedFetch();

    render(
      <BuilderProvider initialPreset="late">
        <SearchScreen />
      </BuilderProvider>,
    );

    expect(await screen.findByText("42")).toBeInTheDocument();
    expect(posts).toHaveLength(1);
    expect(posts[0].body).toEqual(
      expect.objectContaining({
        mastery: 1.3,
        raw_level: 0,
        show_points: true,
        adept: false,
        character_name: "Late Game",
        player: { level: 50 },
        derived: { spellpower: 100 },
      }),
    );
    expect(
      screen.getByRole("region", { name: "Flame description" }),
    ).toHaveTextContent("Advanced 42");
  });

  it("keeps serialized mechanics out of the category codex", async () => {
    installAdvancedFetch();

    render(
      <BuilderProvider initialPreset="late">
        <SearchScreen />
      </BuilderProvider>,
    );

    expect(await screen.findByText("42")).toBeInTheDocument();
    expect(
      screen.queryByRole("region", { name: "Talent mechanics" }),
    ).not.toBeInTheDocument();
  });

  it("applies the Adept preset context on the first toggle", async () => {
    const { posts } = installAdvancedFetch();

    render(
      <BuilderProvider initialPreset="late">
        <SearchScreen />
      </BuilderProvider>,
    );

    await screen.findByText("42");
    fireEvent.click(screen.getByRole("checkbox", { name: "Adept" }));

    await waitFor(() => {
      expect(posts[posts.length - 1]?.body).toEqual(
        expect.objectContaining({
          adept: true,
          player: { level: 50 },
          derived: { spellpower: 100 },
        }),
      );
    });
  });

  it("keeps expanded Browse rows while the Adept context loads", async () => {
    const { late, adept } = installDeferredFetch();
    late.resolve(jsonResponse(category("late", "Normal description")));
    window.location.hash = "#/search/category/spell%2Ffire";

    render(
      <BuilderProvider initialPreset="late">
        <SearchScreen />
      </BuilderProvider>,
    );

    expect(
      await screen.findByRole("button", { name: "Open Flame" }),
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("checkbox", { name: "Adept" }));

    expect(screen.queryByText("Loading talents…")).not.toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Open Flame" }),
    ).toBeInTheDocument();

    await act(async () => {
      adept.resolve(jsonResponse(category("late-adept", "Adept description")));
      await flushPromises();
    });
  });

  it("opens a zero-point talent in a known category while Known scope is active", async () => {
    installAdvancedFetch();
    window.location.hash = "#/search/category/spell%2Ffire";

    render(
      <BuilderProvider initialPreset="late">
        <StartKnownCharacter />
        <SearchScreen />
      </BuilderProvider>,
    );

    const known = await screen.findByRole("radio", { name: /Known/ });
    await waitFor(() => expect(known).toBeEnabled());
    fireEvent.click(known);

    // Known scope filters T_FLAME out of the catalog projection because the
    // character has no points in it. Browse still lists it inside the known
    // category, and clicking it must open the detail panel.
    fireEvent.click(await screen.findByRole("button", { name: "Open Flame" }));

    expect(
      await screen.findByRole("heading", { name: "Flame" }),
    ).toBeInTheDocument();
  });

  it("keeps exactly one Adept control in the scope header", async () => {
    installAdvancedFetch();

    render(
      <BuilderProvider initialPreset="late">
        <SearchScreen />
      </BuilderProvider>,
    );

    const toggle = await screen.findByRole("checkbox", { name: "Adept" });
    const scopeHeader = document.querySelector(".search-filters__header");
    const queryHeader = document.querySelector(".search-screen__header");

    expect(scopeHeader).toContainElement(toggle);
    expect(queryHeader).not.toContainElement(toggle);
    expect(screen.getAllByRole("checkbox", { name: "Adept" })).toHaveLength(1);
  });

  it("has no hover preview, so the hover-delay setting is not consulted", async () => {
    installAdvancedFetch();
    window.location.hash = "#/search/category/spell%2Ffire";

    render(
      <BuilderProvider initialPreset="late">
        <SearchScreen />
      </BuilderProvider>,
    );

    const row = await screen.findByRole("button", { name: "Open Flame" });
    fireEvent.mouseEnter(row);
    await flushPromises();

    expect(screen.queryByTestId("search-detail")).not.toBeInTheDocument();
    expect(
      screen.queryByRole("heading", { name: "Flame" }),
    ).not.toBeInTheDocument();

    fireEvent.click(row);

    expect(
      await screen.findByRole("heading", { name: "Flame" }),
    ).toBeInTheDocument();
  });

  it("opens a category result with its first talent selected and reveals the category", async () => {
    installAdvancedFetch();
    window.location.hash = "#/search";

    render(
      <BuilderProvider initialPreset="late">
        <SearchScreen />
      </BuilderProvider>,
    );

    const searchbox = await screen.findByRole("searchbox");
    fireEvent.change(searchbox, { target: { value: "fire" } });
    const categoryButtons = await screen.findAllByRole("button", {
      name: "Open category Fire",
    });
    fireEvent.click(categoryButtons[0]);

    const categoryButton = await screen.findByTestId(
      "browse-category-spell/fire",
    );
    await waitFor(() =>
      expect(categoryButton).toHaveAttribute("aria-expanded", "true"),
    );
    expect(categoryButton).toHaveAttribute("tabindex", "0");

    const activeSection = await waitFor(() => {
      const node = document.querySelector(
        '.talent-category__talent[data-active="true"]',
      );
      expect(node).not.toBeNull();
      return node;
    });
    expect(activeSection).toHaveTextContent("Flame");
    expect(window.location.hash).toBe("#/search/category/spell/fire");
  });

  it("renders the catalog category description in the shared pane", async () => {
    installAdvancedFetch();

    render(
      <BuilderProvider initialPreset="late">
        <SearchScreen />
      </BuilderProvider>,
    );

    expect(await screen.findByText("42")).toBeInTheDocument();
    expect(
      screen.getByRole("region", { name: "Fire description" }),
    ).toHaveTextContent("Fire magic");
  });

  it("copies the Search category URL from the category menu without navigating", async () => {
    installAdvancedFetch();
    const writeText = installClipboard();

    render(
      <BuilderProvider initialPreset="late">
        <SearchScreen />
      </BuilderProvider>,
    );

    await screen.findByText("42");
    const hashBefore = window.location.hash;
    fireEvent.click(
      screen.getByRole("button", {
        name: "More actions for Fire category",
      }),
    );
    fireEvent.click(screen.getByRole("menuitem", { name: "Copy deep link" }));

    await waitFor(() => {
      expect(writeText).toHaveBeenCalledWith(
        new URL("#/search/category/spell/fire", window.location.href).toString(),
      );
    });
    expect(window.location.hash).toBe(hashBefore);
  });

  it("navigates from the category menu to the Talents category page", async () => {
    installAdvancedFetch();

    render(
      <BuilderProvider initialPreset="late">
        <SearchScreen />
      </BuilderProvider>,
    );

    await screen.findByText("42");
    fireEvent.click(
      screen.getByRole("button", {
        name: "More actions for Fire category",
      }),
    );
    fireEvent.click(screen.getByRole("menuitem", { name: "View in Talents page" }));

    expect(window.location.hash).toBe("#/talents/category/spell/fire");
  });

  it("copies the Search talent URL from the per-talent menu", async () => {
    installAdvancedFetch();
    const writeText = installClipboard();

    render(
      <BuilderProvider initialPreset="late">
        <SearchScreen />
        <ToastHost />
      </BuilderProvider>,
    );

    await screen.findByText("42");
    fireEvent.click(
      screen.getByRole("button", { name: "More actions for Flame" }),
    );
    fireEvent.click(screen.getByRole("menuitem", { name: "Copy deep link" }));

    await waitFor(() => {
      expect(writeText).toHaveBeenCalledWith(
        new URL("#/talent/T_FLAME", window.location.href).toString(),
      );
    });
    expect(await screen.findByText("Link copied.")).toBeInTheDocument();
  });

  it("prompts with the full URL and shows an error toast when copying fails", async () => {
    installAdvancedFetch();
    const { prompt } = failClipboard();

    render(
      <BuilderProvider initialPreset="late">
        <SearchScreen />
        <ToastHost />
      </BuilderProvider>,
    );

    await screen.findByText("42");
    const fallbackUrl = new URL(
      "#/talent/T_FLAME",
      window.location.href,
    ).toString();
    fireEvent.click(
      screen.getByRole("button", { name: "More actions for Flame" }),
    );
    fireEvent.click(screen.getByRole("menuitem", { name: "Copy deep link" }));

    await waitFor(() => {
      expect(prompt).toHaveBeenCalledWith("Copy this link", fallbackUrl);
    });
    expect(await screen.findByText("Couldn't copy link.")).toBeInTheDocument();
    expect(window.location.hash).toBe("#/talent/T_FLAME");
  });

  it("navigates from the per-talent menu to the Talents talent page", async () => {
    installAdvancedFetch();

    render(
      <BuilderProvider initialPreset="late">
        <SearchScreen />
      </BuilderProvider>,
    );

    await screen.findByText("42");
    fireEvent.click(
      screen.getByRole("button", { name: "More actions for Flame" }),
    );
    fireEvent.click(screen.getByRole("menuitem", { name: "View in Talents page" }));

    expect(window.location.hash).toBe("#/talents/talent/T_FLAME");
  });

  it("keeps the old description visible until the new context is rendered", async () => {
    const { late, adept } = installDeferredFetch();
    late.resolve(jsonResponse(category("late", "Normal description")));

    render(
      <BuilderProvider initialPreset="late">
        <SearchScreen />
      </BuilderProvider>,
    );

    expect(await screen.findByText("Normal description")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("checkbox", { name: "Adept" }));

    // Recalculation must not blank the pane: the previous description stays
    // until the Adept render is fully available.
    expect(screen.getByText("Normal description")).toBeInTheDocument();
    expect(screen.queryByText("Loading description…")).not.toBeInTheDocument();

    await act(async () => {
      adept.resolve(jsonResponse(category("late-adept", "Adept description")));
      await flushPromises();
    });

    expect(await screen.findByText("Adept description")).toBeInTheDocument();
    expect(screen.queryByText("Normal description")).not.toBeInTheDocument();
  });
});

describe("Search detail character context menus", () => {
  it("does not offer learning or point actions in preset mode", async () => {
    installAdvancedFetch();

    render(
      <BuilderProvider initialPreset="late">
        <SearchScreen />
      </BuilderProvider>,
    );

    expect(
      await screen.findByRole("heading", { level: 3, name: "Flame" }),
    ).toBeInTheDocument();

    fireEvent.click(
      screen.getByRole("button", { name: "More actions for Fire category" }),
    );
    expect(
      screen.queryByRole("menuitem", { name: "Learn category" }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("menuitem", { name: /cat point|mastery/i }),
    ).not.toBeInTheDocument();

    fireEvent.keyDown(screen.getByRole("menu"), { key: "Escape" });
    fireEvent.click(
      screen.getByRole("button", { name: "More actions for Flame" }),
    );
    expect(
      screen.queryByRole("menuitem", { name: "Learn talent" }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("menuitem", { name: /point/i }),
    ).not.toBeInTheDocument();
  });

  it("offers Learn talent for an unknown talent and appends learn_talent", async () => {
    const fetch = installAdvancedFetch();

    render(
      <BuilderProvider initialPreset="late">
        <StartKnownCharacter />
        <SearchScreen />
      </BuilderProvider>,
    );

    await waitFor(() =>
      expect(fetch.snapshotBodies.length).toBeGreaterThan(0),
    );

    fireEvent.click(
      screen.getByRole("button", { name: "More actions for Flame" }),
    );
    const learn = await screen.findByRole("menuitem", {
      name: "Learn talent",
    });
    expect(
      screen.queryByRole("menuitem", { name: "Add 1 point" }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("menuitem", { name: "Remove 1 point" }),
    ).not.toBeInTheDocument();

    fireEvent.click(learn);
    await waitFor(() => {
      expect(lastSnapshotOp(fetch)).toEqual({
        op: "learn_talent",
        id: "T_FLAME",
        level: 1,
      });
    });
  });

  it("offers the category Talents controls for a known category", async () => {
    const fetch = installAdvancedFetch();

    render(
      <BuilderProvider initialPreset="late">
        <StartKnownCharacter />
        <SearchScreen />
      </BuilderProvider>,
    );

    await waitFor(() =>
      expect(fetch.snapshotBodies.length).toBeGreaterThan(0),
    );

    fireEvent.click(
      screen.getByRole("button", { name: "More actions for Fire category" }),
    );
    const invest = await screen.findByRole("menuitem", {
      name: /^Invest cat point \(\+0\.2\)$/,
    });
    expect(
      screen.queryByRole("menuitem", { name: /^Refund cat point/ }),
    ).not.toBeInTheDocument();
    expect(
      screen.getByRole("menuitem", { name: "Set exact mastery" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("menuitem", { name: "Reset category" }),
    ).toBeInTheDocument();

    fireEvent.click(invest);
    await waitFor(() => {
      expect(lastSnapshotOp(fetch)).toEqual({
        op: "set_mastery",
        id: "spell/fire",
        mastery: 1.5,
      });
    });

    fireEvent.click(
      screen.getByRole("button", { name: "More actions for Fire category" }),
    );
    fireEvent.click(
      await screen.findByRole("menuitem", { name: "Set exact mastery" }),
    );
    fireEvent.change(screen.getByLabelText("Set exact mastery"), {
      target: { value: "1.25" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Apply" }));
    await waitFor(() => {
      expect(lastSnapshotOp(fetch)).toEqual({
        op: "set_mastery",
        id: "spell/fire",
        mastery: 1.25,
      });
    });

    fireEvent.click(
      screen.getByRole("button", { name: "More actions for Fire category" }),
    );
    fireEvent.click(
      await screen.findByRole("menuitem", { name: "Reset category" }),
    );
    await waitFor(() => {
      expect(lastSnapshotOp(fetch)).toEqual({
        op: "reset_category",
        id: "spell/fire",
      });
    });
  });

  it("offers Refund cat point when mastery is above the default", async () => {
    const fetch = installAdvancedFetch({
      snapshot: {
        ...defaultSnapshotResponse,
        known: {
          talents: {},
          categories: { "spell/fire": { known: true, mastery: 1.5 } },
        },
      },
    });

    render(
      <BuilderProvider initialPreset="late">
        <StartKnownCharacter />
        <SearchScreen />
      </BuilderProvider>,
    );

    await waitFor(() =>
      expect(fetch.snapshotBodies.length).toBeGreaterThan(0),
    );

    fireEvent.click(
      screen.getByRole("button", { name: "More actions for Fire category" }),
    );
    const refund = await screen.findByRole("menuitem", {
      name: /^Refund cat point \(-0\.2\)$/,
    });
    expect(
      screen.queryByRole("menuitem", { name: /^Invest cat point/ }),
    ).not.toBeInTheDocument();

    fireEvent.click(refund);
    await waitFor(() => {
      expect(lastSnapshotOp(fetch)).toEqual({
        op: "set_mastery",
        id: "spell/fire",
        mastery: 1.3,
      });
    });
  });

  it("offers Learn category for an unknown category and appends learn_category", async () => {
    const fetch = installAdvancedFetch({
      snapshot: {
        ...defaultSnapshotResponse,
        known: { talents: {}, categories: {} },
      },
    });

    render(
      <BuilderProvider initialPreset="late">
        <StartUnlearnedCharacter />
        <SearchScreen />
      </BuilderProvider>,
    );

    await waitFor(() =>
      expect(fetch.snapshotBodies.length).toBeGreaterThan(0),
    );

    fireEvent.click(
      screen.getByRole("button", { name: "More actions for Fire category" }),
    );
    const learn = await screen.findByRole("menuitem", {
      name: "Learn category",
    });
    expect(
      screen.queryByRole("menuitem", { name: /cat point|mastery/i }),
    ).not.toBeInTheDocument();

    fireEvent.click(learn);
    await waitFor(() => {
      expect(lastSnapshotOp(fetch)).toEqual({
        op: "learn_category",
        id: "spell/fire",
      });
    });

    fireEvent.click(
      screen.getByRole("button", { name: "More actions for Flame" }),
    );
    expect(
      await screen.findByRole("menuitem", { name: "Learn talent" }),
    ).toBeInTheDocument();
  });

  it("offers Add and Remove point actions for a known talent", async () => {
    const catalogWithPoints = {
      ...catalog,
      talents: catalog.talents.map((talent) =>
        talent.id === "T_FLAME" ? { ...talent, points: 3 } : talent,
      ),
    } as unknown as Catalog;
    const fetch = installAdvancedFetch({
      catalog: catalogWithPoints,
      snapshot: {
        ...defaultSnapshotResponse,
        known: {
          talents: { T_FLAME: 1 },
          categories: { "spell/fire": { known: true, mastery: 1.3 } },
        },
      },
    });

    render(
      <BuilderProvider initialPreset="late">
        <StartKnownCharacter />
        <SearchScreen />
      </BuilderProvider>,
    );

    await waitFor(() =>
      expect(fetch.snapshotBodies.length).toBeGreaterThan(0),
    );

    fireEvent.click(
      screen.getByRole("button", { name: "More actions for Flame" }),
    );
    expect(
      await screen.findByRole("menuitem", { name: "Add 1 point" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("menuitem", { name: "Remove 1 point" }),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("menuitem", { name: "Learn talent" }),
    ).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("menuitem", { name: "Add 1 point" }));
    await waitFor(() => {
      expect(lastSnapshotOp(fetch)).toEqual({
        op: "set_talent",
        id: "T_FLAME",
        raw: 2,
      });
    });

    fireEvent.click(
      screen.getByRole("button", { name: "More actions for Flame" }),
    );
    fireEvent.click(
      await screen.findByRole("menuitem", { name: "Remove 1 point" }),
    );
    await waitFor(() => {
      expect(lastSnapshotOp(fetch)).toEqual({
        op: "unlearn_talent",
        id: "T_FLAME",
      });
    });
  });
});

describe("Search keyboard navigation", () => {
  it("moves from the query box into the results and back", async () => {
    installAdvancedFetch();

    render(
      <BuilderProvider initialPreset="late">
        <SearchScreen />
      </BuilderProvider>,
    );

    const searchbox = await screen.findByRole("searchbox");
    fireEvent.change(searchbox, { target: { value: "flame" } });

    let row: HTMLElement | null = null;
    await waitFor(() => {
      row = document.querySelector<HTMLElement>(".results__row-main");
      expect(row).not.toBeNull();
    });

    fireEvent.keyDown(searchbox, { key: "ArrowDown" });
    expect(document.activeElement).toBe(row);

    fireEvent.keyDown(document.activeElement as HTMLElement, {
      key: "ArrowUp",
    });
    expect(document.activeElement).toBe(searchbox);
  });

  it("returns to the query box from Browse when the query is empty", async () => {
    installAdvancedFetch();

    render(
      <BuilderProvider initialPreset="late">
        <SearchScreen />
      </BuilderProvider>,
    );

    const searchbox = await screen.findByRole("searchbox");
    await screen.findByTestId("browse-scroller");

    fireEvent.keyDown(searchbox, { key: "ArrowDown" });
    const first = document.activeElement as HTMLElement;
    expect(first).not.toBe(searchbox);
    expect(first.closest(".browse__scroller")).not.toBeNull();

    fireEvent.keyDown(first, { key: "ArrowUp" });
    expect(document.activeElement).toBe(searchbox);
  });
});

describe("Search browse stability", () => {
  it("keeps the mounted Browse tree when a talent is clicked", async () => {
    window.location.hash = "#/search";
    installAdvancedFetch();

    render(
      <BuilderProvider initialPreset="late">
        <SearchScreen />
      </BuilderProvider>,
    );

    fireEvent.click(await screen.findByTestId("browse-category-spell/fire"));
    await screen.findByTestId("browse-talent-T_FLAME");

    const scroller = screen.getByTestId("browse-scroller");
    scroller.scrollTop = 500;
    const talent = screen
      .getByTestId("browse-talent-T_FLAME")
      .querySelector<HTMLButtonElement>(".browse-talent__open");
    expect(talent).not.toBeNull();

    fireEvent.click(talent!);

    // The old key remounted the tree on the first talent click, which reset the
    // virtualised scroll offset and flashed the list back to the top.
    expect(screen.getByTestId("browse-scroller")).toBe(scroller);
    expect(scroller.scrollTop).toBe(500);
  });
});
