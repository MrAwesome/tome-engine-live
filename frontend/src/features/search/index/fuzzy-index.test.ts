import { describe, expect, it } from "vitest";

import catalogJson from "../../../../fixtures/catalog.json";
import type { Catalog } from "../../../lib/types";
import { FuzzySearchIndex } from "./fuzzy-index";
import { FuzzyWorkerController } from "./worker-protocol";

const catalog = catalogJson as unknown as Catalog;

function buildFixtureIndex(): FuzzySearchIndex {
  return new FuzzySearchIndex(catalog);
}

function miniCatalog(
  talents: Array<{ id: string; name: string }>,
): Catalog {
  return {
    categories: [
      {
        id: "spell/fire",
        name: "fire",
        type: "spell",
        generic: false,
        description: "",
        talentIds: talents.map((talent) => talent.id),
        commonMasteries: [1.0],
        sourceKinds: ["class"],
      },
    ],
    talents: talents.map((talent, index) => ({
      id: talent.id,
      name: talent.name,
      categoryId: "spell/fire",
      tier: index + 1,
      points: 5,
      generic: false,
      hidden: false,
      sourceKinds: ["class"],
    })),
  } as unknown as Catalog;
}

describe("FuzzySearchIndex", () => {
  it("builds an index over 1,845 talents in under 100 ms", () => {
    expect(catalog.talents).toHaveLength(1845);

    const started = performance.now();
    const index = buildFixtureIndex();
    const elapsed = performance.now() - started;

    expect(index.talentCount).toBe(1845);
    const categoriesWithTalents = catalog.categories.filter(
      (category) =>
        category.talentIds.length > 0 ||
        catalog.talents.some((talent) => talent.categoryId === category.id),
    );
    expect(index.categoryCount).toBe(categoriesWithTalents.length);

    // Generous headroom for slow CI machines while still catching O(n^2) work.
    expect(elapsed).toBeLessThan(100);
  });

  it("does not index categories that list no talents", () => {
    const index = buildFixtureIndex();
    const hits = index.search("stealth-base", { limit: 20 });

    expect(hits.some((hit) => hit.id === "cunning/stealth-base")).toBe(false);
  });

  it("matches talent names and talent IDs for `firebreath`", () => {
    const index = buildFixtureIndex();

    expect(index.search("firebreath")[0]).toMatchObject({
      kind: "talent",
      id: "T_FIRE_BREATH",
      label: "Fire Breath",
      match: "exact",
      matchedField: "name",
    });

    expect(index.search("T_FIRE_BREATH")[0]).toMatchObject({
      kind: "talent",
      id: "T_FIRE_BREATH",
      match: "exact",
      matchedField: "id",
    });
  });

  it("ranks the exact talent name first for `flame`", () => {
    const hits = buildFixtureIndex().search("flame");

    expect(hits[0]).toMatchObject({
      kind: "talent",
      id: "T_FLAME",
      label: "Flame",
      match: "exact",
    });
    expect(hits[0].score).toBeGreaterThan(hits[1].score);
  });

  it("tolerates the `scoundrl` typo and puts the category first", () => {
    const [top] = buildFixtureIndex().search("scoundrl");

    expect(top).toMatchObject({
      kind: "category",
      id: "cunning/scoundrel",
      label: "scoundrel",
      match: "fuzzy",
      distance: 1,
    });
  });

  it("ranks exact and substring matches above fuzzy matches", () => {
    const index = new FuzzySearchIndex(
      miniCatalog([
        { id: "T_FLAME", name: "Flame" },
        { id: "T_FLAMETHROWER", name: "Flamethrower" },
        { id: "T_WILDFLAME", name: "Wildflame" },
        { id: "T_FRAME", name: "Frame" },
      ]),
    );

    const hits = index.search("flame");
    const flame = hits.findIndex((hit) => hit.id === "T_FLAME");
    const flamethrower = hits.findIndex((hit) => hit.id === "T_FLAMETHROWER");
    const wildflame = hits.findIndex((hit) => hit.id === "T_WILDFLAME");
    const frame = hits.findIndex((hit) => hit.id === "T_FRAME");

    expect(flame).toBeGreaterThanOrEqual(0);
    expect(wildflame).toBeGreaterThanOrEqual(0);
    expect(frame).toBeGreaterThanOrEqual(0);
    expect(hits[wildflame].match).toBe("substring");
    expect(hits[frame].match).toBe("fuzzy");
    expect(flame).toBeLessThan(frame);
    expect(flamethrower).toBeLessThan(frame);
    expect(wildflame).toBeLessThan(frame);
  });

  it("returns no hits for blank queries and respects the limit", () => {
    const index = buildFixtureIndex();

    expect(index.search("   ")).toEqual([]);
    expect(index.search("flame", { limit: 3 })).toHaveLength(3);
    expect(index.search("flame", { limit: 0 })).toEqual([]);
  });
});

describe("FuzzyWorkerController", () => {
  it("builds, searches, and reports index metadata through worker messages", () => {
    const controller = new FuzzyWorkerController();

    expect(controller.handle({ type: "search", query: "fire" })).toMatchObject({
      type: "error",
      code: "not_ready",
    });

    expect(controller.handle({ type: "build", catalog })).toEqual({
      type: "indexed",
      talentCount: 1845,
      categoryCount: catalog.categories.filter(
        (category) =>
          category.talentIds.length > 0 ||
          catalog.talents.some((talent) => talent.categoryId === category.id),
      ).length,
    });

    const response = controller.handle({
      type: "search",
      query: "firebreath",
      limit: 5,
    });

    expect(response.type).toBe("results");
    if (response.type !== "results") throw new Error("expected results");
    expect(response.query).toBe("firebreath");
    expect(response.hits[0]).toMatchObject({
      kind: "talent",
      id: "T_FIRE_BREATH",
    });
  });

  it("rejects malformed worker messages", () => {
    const controller = new FuzzyWorkerController();

    expect(controller.handle(null)).toMatchObject({
      type: "error",
      code: "bad_request",
    });
    expect(controller.handle({ type: "search", query: 42 })).toMatchObject({
      type: "error",
      code: "bad_request",
    });
    expect(controller.handle({ type: "build", catalog: "nope" })).toMatchObject({
      type: "error",
      code: "bad_request",
    });
    expect(controller.handle({ type: "unknown" })).toMatchObject({
      type: "error",
      code: "bad_request",
    });
  });
});
