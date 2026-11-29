import { describe, expect, it } from "vitest";

import catalogJson from "../../../../fixtures/catalog.json";
import type { Catalog } from "../../../lib/types";
import {
  createSeededRandom,
  eligibleCombos,
  normalizeCampaign,
  randomCharacter,
  randomName,
} from "./random";

const catalog = catalogJson as unknown as Catalog;

describe("randomCharacter", () => {
  it("rolls 100 legal combos with non-empty names and valid campaign settings", () => {
    const rng = createSeededRandom(20261129);

    for (let index = 0; index < 100; index += 1) {
      const rolled = randomCharacter(catalog, { rng });
      const campaign = catalog.campaigns.find(
        (entry) => entry.id === rolled.campaign,
      );

      expect(rolled.class).not.toBe("Adventurer");
      expect(rolled.subclass).not.toBe("Wanderer");
      expect(rolled.race.trim()).not.toBe("");
      expect(rolled.subrace.trim()).not.toBe("");
      expect(rolled.name.trim()).not.toBe("");
      expect(campaign?.difficulties).toContain(rolled.difficulty);
      expect(campaign?.permadeaths).toContain(rolled.permadeath);
    }
  });

  it("builds only catalog-legal combinations", () => {
    const combos = eligibleCombos(catalog);

    expect(combos.length).toBeGreaterThan(0);
    expect(combos.every((combo) => combo.class !== "Adventurer")).toBe(true);
    expect(combos.every((combo) => combo.subclass !== "Wanderer")).toBe(true);
    expect(
      combos.some(
        (combo) => combo.race === "Construct" && combo.subrace === "Runic Golem",
      ),
    ).toBe(false);
  });

  it("uses the requested campaign", () => {
    const rolled = randomCharacter(catalog, {
      campaign: "Orcs",
      rng: createSeededRandom(7),
    });

    expect(rolled.campaign).toBe("Orcs");
  });
});

describe("randomName", () => {
  it("is deterministic with a seeded source", () => {
    const first = randomName(createSeededRandom(11));
    const second = randomName(createSeededRandom(11));
    const third = randomName(createSeededRandom(12));

    expect(first).toBe(second);
    expect(first).not.toBe(third);
    expect(first).toMatch(/^[A-Z][A-Za-z]+$/);
  });
});

describe("normalizeCampaign", () => {
  it("keeps valid values and clamps values not allowed by the campaign", () => {
    const orcsCatalog: Catalog = {
      ...catalog,
      campaigns: catalog.campaigns.map((entry) =>
        entry.id === "Orcs"
          ? {
              ...entry,
              difficulties: ["Easy", "Insane"],
              permadeaths: ["Exploration", "Roguelike"],
            }
          : entry,
      ),
    };

    expect(
      normalizeCampaign(orcsCatalog, "Orcs", "Insane", "Roguelike"),
    ).toEqual({
      world: "Orcs",
      difficulty: "Insane",
      permadeath: "Roguelike",
    });

    expect(
      normalizeCampaign(orcsCatalog, "Orcs", "Madness", "Adventure"),
    ).toEqual({
      world: "Orcs",
      difficulty: "Easy",
      permadeath: "Exploration",
    });
  });
});
