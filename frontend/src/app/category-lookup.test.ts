import { describe, expect, it } from "vitest";

import type { Catalog } from "../lib/types";
import { makeCategoryIdResolver } from "./category-lookup";

const catalog = {
  categories: [
    { id: "wild-gift/fire-drake", type: "wild-gift", name: "fire drake aspect", talentIds: ["T_FIRE_BREATH"] },
    { id: "technique/combat-training", type: "technique", name: "combat training", talentIds: ["T_THICK_SKIN"] },
    { id: "spell/fire", type: "spell", name: "fire", talentIds: ["T_FLAME"] },
    // An engine placeholder comes first and shares the real category's label.
    { id: "cunning/stealth-base", type: "cunning", name: "stealth", talentIds: [] },
    { id: "cunning/stealth", type: "cunning", name: "stealth", talentIds: ["T_STEALTH"] },
  ],
} as unknown as Catalog;

describe("makeCategoryIdResolver", () => {
  const resolve = makeCategoryIdResolver(catalog);

  it("maps vault display labels with type prefixes", () => {
    expect(resolve("Wild-gift / Fire drake aspect")).toBe("wild-gift/fire-drake");
    expect(resolve("Technique / Combat training")).toBe("technique/combat-training");
  });

  it("prefers the category that owns talents over an empty placeholder", () => {
    expect(resolve("Cunning / Stealth")).toBe("cunning/stealth");
    expect(resolve("Stealth")).toBe("cunning/stealth");
  });

  it("accepts category IDs and short names", () => {
    expect(resolve("spell/fire")).toBe("spell/fire");
    expect(resolve("Fire")).toBe("spell/fire");
  });

  it("returns undefined for unknown labels and a missing catalog", () => {
    expect(resolve("Unknown / Category")).toBeUndefined();
    expect(makeCategoryIdResolver(null)("spell/fire")).toBeUndefined();
  });
});
