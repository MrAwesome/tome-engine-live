import { afterEach, describe, expect, it, vi } from "vitest";

import { PresetBundleClient } from "../presets/client";
import type { EngineIdentity, PresetCategory, PresetIndex } from "../../lib/types";
import { StaticDataClient, defaultStaticDataBase } from "./client";
import type { StaticDataManifest } from "./manifest";
import { createStaticPresetTransport } from "./transport";

const engine: EngineIdentity = {
  version: "1.7.6",
  dlcs: ["ashes-urhok-1.1.4"],
  dlcHash: "56056ea6",
};
const dataVersion = "abc123";

function fileRef(path: string) {
  return { path, bytes: 1, sha256: "0".repeat(64) };
}

function manifest(): StaticDataManifest {
  return {
    schema: 1,
    engine,
    dataVersion,
    catalog: fileRef("catalog.json"),
    presetContexts: ["late", "late-adept"],
    presets: {
      late: {
        index: fileRef("presets/late/index.json"),
        categories: {
          "spell/fire": fileRef("presets/late/category/spell-fire.json"),
        },
      },
      "late-adept": {
        index: fileRef("presets/late-adept/index.json"),
        categories: {
          "spell/fire": fileRef("presets/late-adept/category/spell-fire.json"),
        },
      },
    },
  };
}

function catalog() {
  return {
    schema: 1,
    engine,
    generatedAt: "2026-12-03T00:00:00Z",
    campaigns: [],
    races: [],
    classes: [],
    categories: [],
    talents: [],
    prodigies: [],
    optionalCategories: [],
    permanentItems: [],
    permanentActions: [],
  };
}

function index(adept = false): PresetIndex {
  return {
    schema: 1,
    engine,
    preset: "late",
    adept,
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

function category(adept = false): PresetCategory {
  return {
    schema: 1,
    engine,
    preset: "late",
    adept,
    category: {
      id: "spell/fire",
      name: "Fire",
      type: "spell",
      generic: false,
      description: "Fire magic.",
      talentIds: ["T_FLAME"],
      commonMasteries: [1, 1.3],
      sourceKinds: ["class"],
    },
    talents: [
      {
        id: "T_FLAME",
        name: "Flame",
        points: 5,
        mastery: 1.3,
        rawLevel: 5,
        effectiveLevel: 6.5,
        description: "high mastery",
        masteryVariants: [
          { mastery: 1, effectiveLevel: 5, description: "low mastery" },
          { mastery: 1.3, effectiveLevel: 6.5, description: "high mastery" },
        ],
      },
    ],
  };
}

function requestUrl(input: RequestInfo | URL): string {
  if (typeof input === "string") return input;
  if (input instanceof URL) return input.toString();
  return input.url;
}

function jsonResponse(body: unknown, status = 200): Response {
  return {
    ok: status >= 200 && status < 300,
    status,
    statusText: status === 200 ? "OK" : "error",
    text: async () => JSON.stringify(body),
  } as unknown as Response;
}

interface FetchCall {
  url: string;
  init?: RequestInit;
}

function installFetch(
  handler: (url: string) => Response | Promise<Response>,
): FetchCall[] {
  const calls: FetchCall[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = requestUrl(input);
      calls.push({ url, init });
      return handler(url);
    }),
  );
  return calls;
}

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

describe("StaticDataClient", () => {
  it("loads the manifest without a version and exposes identity", async () => {
    const calls = installFetch((url) => {
      if (url === "/builder-data/manifest.json") return jsonResponse(manifest());
      return jsonResponse({ error: "not found" }, 404);
    });
    const client = new StaticDataClient();

    const loaded = await client.loadManifest();
    expect(loaded.dataVersion).toBe(dataVersion);
    expect(client.engine).toEqual(engine);
    expect(client.dataVersion).toBe(dataVersion);
    expect(client.presetContexts).toEqual(["late", "late-adept"]);
    expect(calls).toHaveLength(1);
    expect(calls[0].url).toBe("/builder-data/manifest.json");
    expect(calls[0].init?.cache).toBe("no-cache");
  });

  it("uses BASE_URL for the manifest and cached URLs", async () => {
    vi.stubEnv("BASE_URL", "/project/");
    expect(defaultStaticDataBase()).toBe("/project/builder-data/");

    const calls = installFetch((url) => {
      if (url.endsWith("/manifest.json")) return jsonResponse(manifest());
      return jsonResponse({ error: "not found" }, 404);
    });
    const client = new StaticDataClient();
    await client.loadManifest();
    expect(calls[0].url).toBe("/project/builder-data/manifest.json");
  });

  it("loads catalog, index, and category with dataVersion stamps", async () => {
    const calls = installFetch((url) => {
      if (url === "/builder-data/manifest.json") return jsonResponse(manifest());
      if (url === `/builder-data/catalog.json?v=${dataVersion}`) {
        return jsonResponse(catalog());
      }
      if (url === `/builder-data/presets/late/index.json?v=${dataVersion}`) {
        return jsonResponse(index());
      }
      if (
        url ===
        `/builder-data/presets/late/category/spell-fire.json?v=${dataVersion}`
      ) {
        return jsonResponse(category());
      }
      return jsonResponse({ error: "not found" }, 404);
    });
    const client = new StaticDataClient();

    await client.loadCatalog();
    await client.loadIndex("late");
    expect(
      calls.some((call) => call.url.includes("/category/")),
    ).toBe(false);

    const loadedCategory = await client.loadCategory("late", "spell/fire");
    expect(loadedCategory.category.id).toBe("spell/fire");
    expect(loadedCategory.talents[0].masteryVariants).toHaveLength(2);
    expect(calls.map((call) => call.url)).toEqual([
      "/builder-data/manifest.json",
      `/builder-data/catalog.json?v=${dataVersion}`,
      `/builder-data/presets/late/index.json?v=${dataVersion}`,
      `/builder-data/presets/late/category/spell-fire.json?v=${dataVersion}`,
    ]);
  });

  it("uses an injected base without root-absolute builder-data paths", async () => {
    const calls = installFetch((url) => {
      if (url === "/repo/builder-data/manifest.json") return jsonResponse(manifest());
      return jsonResponse({ error: "not found" }, 404);
    });
    const client = new StaticDataClient({ baseUrl: "/repo/builder-data" });
    await client.loadManifest();
    expect(calls[0].url).toBe("/repo/builder-data/manifest.json");
  });

  it("rejects a malformed manifest", async () => {
    installFetch(() => jsonResponse({ schema: 2, engine, dataVersion }));
    const client = new StaticDataClient();

    await expect(client.loadManifest()).rejects.toMatchObject({
      code: "static_manifest_invalid",
    });
  });

  it("rejects catalog and index engine mismatch", async () => {
    installFetch((url) => {
      if (url === "/builder-data/manifest.json") return jsonResponse(manifest());
      if (url.startsWith("/builder-data/catalog.json")) {
        return jsonResponse({
          ...catalog(),
          engine: { ...engine, dlcHash: "different" },
        });
      }
      if (url.startsWith("/builder-data/presets/late/index.json")) {
        return jsonResponse({
          ...index(),
          engine: { ...engine, version: "1.7.7" },
        });
      }
      return jsonResponse({ error: "not found" }, 404);
    });
    const client = new StaticDataClient();

    await expect(client.loadCatalog()).rejects.toMatchObject({
      code: "static_engine_mismatch",
    });
    await expect(client.loadIndex("late")).rejects.toMatchObject({
      code: "static_engine_mismatch",
    });
  });

  it("maps a missing category file to a clear error", async () => {
    installFetch((url) => {
      if (url === "/builder-data/manifest.json") return jsonResponse(manifest());
      return jsonResponse({ error: "not found" }, 404);
    });
    const client = new StaticDataClient();
    await client.loadManifest();

    await expect(client.loadCategory("late", "spell/fire")).rejects.toMatchObject({
      code: "static_data_missing",
    });
  });
});

describe("static preset transport", () => {
  function installAll() {
    return installFetch((url) => {
      if (url === "/builder-data/manifest.json") return jsonResponse(manifest());
      if (url.startsWith("/builder-data/presets/late/index.json")) {
        return jsonResponse(index());
      }
      if (url.startsWith("/builder-data/presets/late/category/")) {
        return jsonResponse(category());
      }
      return jsonResponse({ error: "not found" }, 404);
    });
  }

  it("returns static-miss for contexts absent from the manifest", async () => {
    const calls = installAll();
    const data = new StaticDataClient();
    const bundles = new PresetBundleClient(createStaticPresetTransport(data));

    const result = await bundles.loadIndex("mid");
    expect(result).toMatchObject({
      status: "static-miss",
      context: "mid",
      error: { code: "static_context_unavailable" },
    });
    expect(calls.every((call) => call.url.startsWith("/builder-data/"))).toBe(
      true,
    );
    expect(calls.some((call) => call.url.includes("/builder/"))).toBe(false);
  });

  it("shares client caching and passes masteryVariants through", async () => {
    const calls = installAll();
    const data = new StaticDataClient();
    const bundles = new PresetBundleClient(createStaticPresetTransport(data));

    const firstIndex = await bundles.loadIndex("late");
    expect(firstIndex.status).toBe("ready");
    if (firstIndex.status !== "ready") throw new Error(firstIndex.status);
    expect(firstIndex.source).toBe("static");
    expect(firstIndex.data.preset).toBe("late");

    const secondIndex = await bundles.loadIndex("late");
    expect(secondIndex.status).toBe("ready");
    if (secondIndex.status !== "ready") throw new Error(secondIndex.status);
    expect(secondIndex.source).toBe("cache");

    const first = await bundles.loadCategory("late", "spell/fire");
    expect(first.status).toBe("ready");
    if (first.status !== "ready") throw new Error(first.status);
    expect(first.source).toBe("static");
    expect(first.data.talents[0].mastery).toBe(1.3);
    expect(first.data.talents[0].masteryVariants?.map((v) => v.mastery)).toEqual([
      1, 1.3,
    ]);

    const second = await bundles.loadCategory("late", "spell/fire");
    expect(second.status).toBe("ready");
    if (second.status !== "ready") throw new Error(second.status);
    expect(second.source).toBe("cache");

    expect(calls.map((call) => call.url)).toEqual([
      "/builder-data/manifest.json",
      `/builder-data/presets/late/index.json?v=${dataVersion}`,
      `/builder-data/presets/late/category/spell-fire.json?v=${dataVersion}`,
    ]);
    expect(calls.some((call) => call.url.includes("/builder/"))).toBe(false);
  });
});
