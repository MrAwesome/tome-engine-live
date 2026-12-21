import { afterEach, describe, expect, it, vi } from "vitest";

import lateCategoryJson from "../../../../backend/fixtures/preset-late-category-spell-fire.json";
import lateIndexJson from "../../../../backend/fixtures/preset-late.json";
import type {
  PresetCategory,
  PresetContext,
  PresetIndex,
} from "../../lib/types";
import { PresetBundleClient, PresetContextUnavailableError } from "./client";
import type { PresetTransport } from "./client";
import {
  adeptContextKey,
  engineKeyOf,
  isAdeptContext,
  resolvePresetBundle,
} from "./context";

const lateIndex = lateIndexJson as unknown as PresetIndex;
const lateFire = lateCategoryJson as unknown as PresetCategory;
const engineKey = engineKeyOf(lateIndex.engine);

const lateIndexPath = "/builder/presets/late/index.json";
const lateAdeptIndexPath = "/builder/presets/late-adept/index.json";
const lateFirePath = "/builder/presets/late/category/spell-fire.json";
const lateAdeptFirePath = "/builder/presets/late-adept/category/spell-fire.json";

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

function installFetch(handler: (url: string) => Response | Promise<Response>): string[] {
  const calls: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = requestUrl(input);
      calls.push(url);
      return handler(url);
    }),
  );
  return calls;
}

async function loadReadyIndex(
  client: PresetBundleClient,
  context: PresetContext = "late",
) {
  const result = await client.loadIndex(context);
  expect(result.status).toBe("ready");
  if (result.status !== "ready") throw new Error(`index was ${result.status}`);
  return result;
}

async function loadReadyCategory(
  client: PresetBundleClient,
  context: PresetContext,
  categoryId: string,
) {
  const result = await client.loadCategory(context, categoryId);
  expect(result.status).toBe("ready");
  if (result.status !== "ready") throw new Error(`category was ${result.status}`);
  return result;
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("PresetBundleClient", () => {
  it("loads the index, then a category with the index engine key", async () => {
    const calls = installFetch((url) => {
      if (url === lateIndexPath) return jsonResponse(lateIndex);
      if (url === `${lateFirePath}?v=${encodeURIComponent(engineKey)}`) {
        return jsonResponse(lateFire);
      }
      return jsonResponse({ error: "not found", code: "not_found" }, 404);
    });
    const client = new PresetBundleClient();

    const index = await loadReadyIndex(client);
    expect(index.engineKey).toBe("1.7.6:56056ea6");
    expect(index.source).toBe("network");
    expect(index.data.preset).toBe("late");
    expect(index.data.adept).toBe(false);
    expect(
      index.data.categories.find((category) => category.id === "spell/fire")
        ?.bundle,
    ).toBe("category/spell-fire.json");
    expect(calls).toEqual([lateIndexPath]);

    const category = await loadReadyCategory(client, "late", "spell/fire");
    expect(category.engineKey).toBe(engineKey);
    expect(category.source).toBe("network");
    expect(category.data.category.id).toBe("spell/fire");
    expect(category.data.talents).toHaveLength(4);
    expect(calls).toEqual([
      lateIndexPath,
      `${lateFirePath}?v=${encodeURIComponent(engineKey)}`,
    ]);
    expect(calls.some((url) => url.includes("/builder/snapshot"))).toBe(false);
  });

  it("caches the index and category in memory", async () => {
    const calls = installFetch((url) => {
      if (url === lateIndexPath) return jsonResponse(lateIndex);
      if (url.startsWith(lateFirePath)) return jsonResponse(lateFire);
      return jsonResponse({ error: "not found", code: "not_found" }, 404);
    });
    const client = new PresetBundleClient();

    const firstIndex = await loadReadyIndex(client);
    const secondIndex = await loadReadyIndex(client);
    expect(firstIndex.source).toBe("network");
    expect(secondIndex.source).toBe("cache");
    expect(client.getCachedIndex("late")).toBe(firstIndex.data);

    const firstCategory = await loadReadyCategory(client, "late", "spell/fire");
    const secondCategory = await loadReadyCategory(client, "late", "spell/fire");
    expect(firstCategory.source).toBe("network");
    expect(secondCategory.source).toBe("cache");
    expect(client.getCachedCategory("late", "spell/fire")).toBe(
      firstCategory.data,
    );

    expect(calls).toEqual([
      lateIndexPath,
      `${lateFirePath}?v=${encodeURIComponent(engineKey)}`,
    ]);
  });

  it("deduplicates concurrent index requests", async () => {
    const calls = installFetch((url) => {
      if (url === lateIndexPath) return jsonResponse(lateIndex);
      return jsonResponse({ error: "not found", code: "not_found" }, 404);
    });
    const client = new PresetBundleClient();

    const [first, second] = await Promise.all([
      client.loadIndex("late"),
      client.loadIndex("late"),
    ]);
    expect(first).toBe(second);
    expect(calls).toHaveLength(1);
  });

  it("switches late/late-adept bundle URLs without calling snapshot", async () => {
    const calls = installFetch((url) => {
      if (url === lateIndexPath) return jsonResponse(lateIndex);
      if (url === lateAdeptIndexPath) {
        return jsonResponse({ ...lateIndex, adept: true });
      }
      if (url.startsWith(lateFirePath)) return jsonResponse(lateFire);
      if (url.startsWith(lateAdeptFirePath)) {
        return jsonResponse({ ...lateFire, adept: true });
      }
      return jsonResponse({ error: "not found", code: "not_found" }, 404);
    });
    const client = new PresetBundleClient();

    await loadReadyIndex(client, "late");
    await loadReadyCategory(client, "late", "spell/fire");

    const adeptIndex = await loadReadyIndex(client, "late-adept");
    expect(adeptIndex.data.adept).toBe(true);
    const adeptCategory = await loadReadyCategory(
      client,
      "late-adept",
      "spell/fire",
    );
    expect(adeptCategory.data.adept).toBe(true);

    expect(client.getCachedCategory("late", "spell/fire")).toBeDefined();
    expect(
      client.getCachedCategory("late-adept", "spell/fire"),
    ).toBeDefined();
    expect(
      calls.filter((url) => url.includes("/category/")),
    ).toEqual([
      `${lateFirePath}?v=${encodeURIComponent(engineKey)}`,
      `${lateAdeptFirePath}?v=${encodeURIComponent(engineKey)}`,
    ]);
    expect(calls.some((url) => url.includes("/builder/snapshot"))).toBe(false);
  });

  it("serves both caches when the backend is down", async () => {
    let down = false;
    const calls = installFetch((url) => {
      if (down) throw new TypeError("Failed to fetch");
      if (url === lateIndexPath) return jsonResponse(lateIndex);
      if (url.startsWith(lateFirePath)) return jsonResponse(lateFire);
      return jsonResponse({ error: "not found", code: "not_found" }, 404);
    });
    const client = new PresetBundleClient();

    await loadReadyIndex(client);
    await loadReadyCategory(client, "late", "spell/fire");
    expect(calls).toHaveLength(2);

    down = true;
    const cachedIndex = await loadReadyIndex(client);
    const cachedCategory = await loadReadyCategory(client, "late", "spell/fire");
    expect(cachedIndex.source).toBe("cache");
    expect(cachedCategory.source).toBe("cache");
    expect(calls).toHaveLength(2);
  });

  it("reports a cached miss when the backend is down", async () => {
    let down = false;
    installFetch((url) => {
      if (down) throw new TypeError("Failed to fetch");
      if (url === lateIndexPath) return jsonResponse(lateIndex);
      return jsonResponse({ error: "not found", code: "not_found" }, 404);
    });
    const client = new PresetBundleClient();

    await loadReadyIndex(client);
    down = true;

    const result = await client.loadCategory("late", "spell/fire");
    expect(result).toMatchObject({
      status: "cached-miss",
      context: "late",
      categoryId: "spell/fire",
      engineKey,
      error: { code: "network_error" },
    });
  });

  it("reports backend-down when no index is cached", async () => {
    installFetch(() => {
      throw new TypeError("Failed to fetch");
    });
    const client = new PresetBundleClient();

    const result = await client.loadIndex("late");
    expect(result).toMatchObject({
      status: "backend-down",
      context: "late",
      error: { code: "network_error" },
    });
  });

  it("does not treat ordinary HTTP errors as backend-down", async () => {
    installFetch(() =>
      jsonResponse({ error: "unknown preset", code: "not_found" }, 404),
    );
    const client = new PresetBundleClient();

    const result = await client.loadIndex("late");
    expect(result).toMatchObject({
      status: "error",
      error: { code: "not_found" },
    });
  });

  it("rejects unknown category IDs instead of deriving a slug", async () => {
    const calls = installFetch((url) => {
      if (url === lateIndexPath) return jsonResponse(lateIndex);
      return jsonResponse({ error: "not found", code: "not_found" }, 404);
    });
    const client = new PresetBundleClient();
    await loadReadyIndex(client);

    const result = await client.loadCategory("late", "spell/not-a-category");
    expect(result).toMatchObject({
      status: "error",
      error: { code: "unknown_category" },
    });
    expect(calls).toHaveLength(1);
  });

  it("shares cache and dedup with an injected transport", async () => {
    const loadIndex = vi.fn(async () => lateIndex);
    const loadCategory = vi.fn(async () => lateFire);
    const transport: PresetTransport = {
      source: "static",
      loadIndex,
      loadCategory,
    };
    const client = new PresetBundleClient(transport);

    const [first, second] = await Promise.all([
      client.loadIndex("late"),
      client.loadIndex("late"),
    ]);
    expect(first).toBe(second);
    expect(loadIndex).toHaveBeenCalledTimes(1);

    const firstCategory = await loadReadyCategory(client, "late", "spell/fire");
    expect(firstCategory.source).toBe("static");
    const secondCategory = await loadReadyCategory(client, "late", "spell/fire");
    expect(secondCategory.source).toBe("cache");
    expect(loadCategory).toHaveBeenCalledTimes(1);
  });

  it("maps an unavailable injected context to static-miss", async () => {
    const transport: PresetTransport = {
      source: "static",
      async loadIndex(context) {
        throw new PresetContextUnavailableError(context);
      },
      async loadCategory() {
        throw new Error("unexpected category request");
      },
    };
    const client = new PresetBundleClient(transport);

    const result = await client.loadIndex("mid");
    expect(result).toMatchObject({
      status: "static-miss",
      context: "mid",
      error: { code: "static_context_unavailable" },
    });
  });
});

describe("preset context helpers", () => {
  it("exposes the Adept context key", () => {
    expect(adeptContextKey("late", false)).toBe("late");
    expect(adeptContextKey("late", true)).toBe("late-adept");
    expect(isAdeptContext("late")).toBe(false);
    expect(isAdeptContext("late-adept")).toBe(true);
  });

  it("resolves the authoritative bundle against the context index URL", () => {
    expect(resolvePresetBundle("late", "category/spell-fire.json")).toBe(
      lateFirePath,
    );
    expect(resolvePresetBundle("late-adept", "category/spell-fire.json")).toBe(
      lateAdeptFirePath,
    );
  });
});
