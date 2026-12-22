import { describe, expect, it } from "vitest";

import internalTalents from "../../../../../backend/data/internal_talents.json";
import catalogJson from "../../../../fixtures/catalog.json";
import type {
  Campaign,
  Catalog,
  CharacterDoc,
  CharacterOp,
} from "../../../lib/types";
import {
  INTERNAL_TALENT_IDS,
  buildSearchAvailability,
  categoryMatchesScope,
  filterCategoriesForScope,
  filterTalentsForScope,
  hasTalentDisplayName,
  preferredSourceKind,
  talentMatchesScope,
} from "./availability";

const catalog = catalogJson as unknown as Catalog;

const HIDDEN_CATEGORY_IDS = [
  "misc/objects",
  "other/objects",
  "inscriptions/implants",
  "inscriptions/infusions",
  "inscriptions/runes",
  "inscriptions/taints",
];

function makeCharacter(
  overrides: {
    campaign?: Campaign;
    race?: string;
    subrace?: string;
    className?: string;
    subclass?: string;
    categories?: CharacterDoc["base"]["talents_types"];
    talents?: Record<string, number>;
    ops?: CharacterOp[];
  } = {},
): CharacterDoc {
  const now = "2026-01-01T00:00:00.000Z";

  return {
    schema: 1,
    id: "test-character",
    name: "Test Character",
    origin: "new",
    identity: {
      race: overrides.race ?? "Cornac",
      subrace: overrides.subrace ?? "Cornac",
      class: overrides.className ?? "Adventurer",
      subclass: overrides.subclass ?? "Adventurer",
      sex: "Female",
    },
    campaign: {
      world: overrides.campaign ?? "Maj'Eyal",
      difficulty: "Insane",
      permadeath: "Roguelike",
    },
    level: 50,
    base: {
      stats: {},
      inc_stats: {},
      talents: overrides.talents ?? {},
      talents_types: overrides.categories ?? {},
      permanent_items: [],
    },
    ops: overrides.ops ?? [],
    overrides: { derived: {}, effective_levels: {}, mastery: {} },
    pools: { mode: "computed", manual: {} },
    toggles: {
      adept: false,
      adept_passive_fix: true,
      antimagic: false,
      antimagic_adept: false,
      christmas: false,
      writhing_ring: false,
      heart: "none",
      elixir_focus: false,
      elixir_foundations: false,
      elixir_brawn: false,
      elixir_stoneskin: false,
      elixir_fox: false,
      elixir_avoidance: false,
      elixir_precision: false,
      elixir_mysticism: false,
      elixir_savior: false,
      elixir_mastery: false,
      elixir_explosive_force: false,
      elixir_serendipity: false,
    },
    meta: { createdAt: now, updatedAt: now, engineVersion: "1.7.6", dlcs: [] },
  };
}

function alchemist(overrides: Parameters<typeof makeCharacter>[0] = {}) {
  return makeCharacter({
    race: "Mage",
    subrace: "Alchemist",
    className: "Mage",
    subclass: "Alchemist",
    ...overrides,
  });
}

describe("buildSearchAvailability", () => {
  it("includes optional categories in Available and prefers optional source kinds", () => {
    const availability = buildSearchAvailability(
      catalog,
      alchemist(),
      "available",
    );

    const chants = availability.categories.get("celestial/chants");
    expect(chants).toMatchObject({
      available: true,
      optional: true,
      sourceKind: "optional-escort",
    });
    expect(chants?.sourceKinds).toEqual(["class", "optional-escort"]);
    expect(availability.availableCategoryIds.has("celestial/chants")).toBe(true);

    const fireAlchemy = availability.categories.get("spell/fire-alchemy");
    expect(fireAlchemy).toMatchObject({
      available: true,
      optional: false,
      sourceKind: "class",
    });
    expect(availability.knownCategoryIds.has("spell/fire-alchemy")).toBe(true);

    // Another class's tree is neither optional nor this Alchemist's class tree.
    expect(availability.availableCategoryIds.has("spell/fire")).toBe(false);
  });

  it("keeps unknown class/race trees available but not known", () => {
    const availability = buildSearchAvailability(
      catalog,
      alchemist(),
      "available",
    );

    expect(availability.availableCategoryIds.has("spell/advanced-golemancy")).toBe(
      true,
    );
    expect(availability.knownCategoryIds.has("spell/advanced-golemancy")).toBe(
      false,
    );
  });

  it("filters optional categories by campaign", () => {
    const orcs = buildSearchAvailability(
      catalog,
      makeCharacter({ campaign: "Orcs" }),
      "available",
    );

    expect(orcs.categories.get("celestial/chants")?.available).toBe(true);
    expect(orcs.categories.get("corruption/vile-life")?.available).toBe(false);
  });

  it("uses document knowledge and ops for Known", () => {
    const character = makeCharacter({
      categories: {
        "celestial/chants": { known: true, mastery: 1 },
        "cunning/poisons": { known: false, mastery: 1 },
      },
      talents: { T_FLAME: 3 },
      ops: [
        { op: "learn_category", id: "cunning/poisons" },
        { op: "learn_talent", id: "T_DUAL_STRIKE", level: 2 },
      ],
    });
    const availability = buildSearchAvailability(catalog, character, "known");

    expect(availability.scope).toBe("known");
    expect(availability.knownCategoryIds.has("celestial/chants")).toBe(true);
    expect(availability.knownCategoryIds.has("cunning/poisons")).toBe(true);
    expect(availability.knownTalentIds.has("T_FLAME")).toBe(true);
    expect(availability.knownTalentIds.has("T_DUAL_STRIKE")).toBe(true);

    expect(
      talentMatchesScope(availability, {
        id: "T_FLAME",
        categoryId: "spell/fire",
      }),
    ).toBe(true);
    expect(
      talentMatchesScope(availability, {
        id: "T_SHOOT",
        categoryId: "base/class",
      }),
    ).toBe(false);
  });

  it("resets a category to its descriptor default", () => {
    const character = alchemist({
      ops: [
        { op: "unlearn_category", id: "spell/fire-alchemy" },
        { op: "reset_category", id: "spell/fire-alchemy" },
      ],
    });
    const availability = buildSearchAvailability(catalog, character, "known");

    expect(availability.knownCategoryIds.has("spell/fire-alchemy")).toBe(true);
  });

  it("does not offer subclass-gated optional categories to another subclass", () => {
    const alchemistAvailability = buildSearchAvailability(
      catalog,
      alchemist(),
      "available",
    );

    expect(
      alchemistAvailability.categories.get("celestial/dark-sun")?.available,
    ).toBe(false);
    expect(
      alchemistAvailability.availableCategoryIds.has("celestial/dark-sun"),
    ).toBe(false);

    const sunPaladin = makeCharacter({
      race: "Celestial",
      subrace: "Sun Paladin",
      className: "Celestial",
      subclass: "Sun Paladin",
    });
    const paladinAvailability = buildSearchAvailability(
      catalog,
      sunPaladin,
      "available",
    );

    expect(paladinAvailability.availableCategoryIds.has("celestial/dark-sun")).toBe(
      true,
    );
    expect(paladinAvailability.categories.get("celestial/dark-sun")).toMatchObject({
      available: true,
      optional: true,
      eligibility: "Sun Paladin",
    });
  });

  it("gates Alchemist golem variants by class", () => {
    const nonAlchemist = buildSearchAvailability(
      catalog,
      makeCharacter(),
      "available",
    );
    expect(nonAlchemist.availableCategoryIds.has("golem/glass")).toBe(false);
    expect(nonAlchemist.availableCategoryIds.has("golem/drolem")).toBe(false);

    const golemancer = buildSearchAvailability(catalog, alchemist(), "available");
    expect(golemancer.availableCategoryIds.has("golem/glass")).toBe(true);
    expect(golemancer.availableCategoryIds.has("golem/drolem")).toBe(true);
  });

  it("makes prodigy trees available and gates only class evolutions", () => {
    const adventurer = buildSearchAvailability(
      catalog,
      makeCharacter(),
      "available",
    );

    for (const categoryId of catalog.prodigies.map(
      (prodigy) => prodigy.categoryId,
    )) {
      expect(adventurer.availableCategoryIds.has(categoryId)).toBe(true);
    }

    expect(
      talentMatchesScope(adventurer, {
        id: "T_ADEPT",
        categoryId: "uber/cunning",
      }),
    ).toBe(true);
    expect(
      talentMatchesScope(adventurer, {
        id: "T_HIGH_THAUMATURGIST",
        categoryId: "uber/magic",
      }),
    ).toBe(false);
    expect(
      talentMatchesScope(adventurer, {
        id: "T_FALLEN",
        categoryId: "uber/willpower",
      }),
    ).toBe(false);

    const archmage = makeCharacter({
      race: "Mage",
      subrace: "Archmage",
      className: "Mage",
      subclass: "Archmage",
    });
    const archmageAvailability = buildSearchAvailability(
      catalog,
      archmage,
      "available",
    );
    expect(
      talentMatchesScope(archmageAvailability, {
        id: "T_HIGH_THAUMATURGIST",
        categoryId: "uber/magic",
      }),
    ).toBe(true);
    expect(
      talentMatchesScope(archmageAvailability, {
        id: "T_FALLEN",
        categoryId: "uber/willpower",
      }),
    ).toBe(false);

    // A known class evolution stays visible even if the current identity no
    // longer matches its gate.
    const known = makeCharacter({ talents: { T_HIGH_THAUMATURGIST: 1 } });
    const knownAvailability = buildSearchAvailability(catalog, known, "available");
    expect(
      talentMatchesScope(knownAvailability, {
        id: "T_HIGH_THAUMATURGIST",
        categoryId: "uber/magic",
      }),
    ).toBe(true);
  });

  it("hides advanced families and internal ids unless advanced search is enabled", () => {
    const availability = buildSearchAvailability(catalog, null, "known");

    for (const id of HIDDEN_CATEGORY_IDS) {
      expect(categoryMatchesScope(availability, id)).toBe(false);
      expect(availability.categories.get(id)?.available).toBe(false);
    }
    expect(categoryMatchesScope(availability, "race/parasite")).toBe(true);

    const internalTalent = { id: "T_MANA_POOL", categoryId: "spell/fire" };
    expect(talentMatchesScope(availability, internalTalent)).toBe(false);
    expect(
      talentMatchesScope(availability, {
        id: "T_ACTIVATE_OBJECT_1",
        categoryId: "misc/objects",
      }),
    ).toBe(false);

    expect(
      categoryMatchesScope(availability, "misc/objects", {
        includeAdvanced: true,
      }),
    ).toBe(true);
    expect(
      talentMatchesScope(availability, internalTalent, {
        includeAdvanced: true,
      }),
    ).toBe(true);
  });

  it("derives the internal talent id list from the backend fixture", () => {
    expect(INTERNAL_TALENT_IDS.size).toBe(internalTalents.talents.length);
    expect(Array.from(INTERNAL_TALENT_IDS).sort()).toEqual(
      [...internalTalents.talents].sort(),
    );
    expect(INTERNAL_TALENT_IDS.has("T_MANA_POOL")).toBe(true);
    expect(INTERNAL_TALENT_IDS.has("T_IMPLANT:_MEDICAL_INJECTOR_6")).toBe(true);
  });

  it("forces All without a character and then filters only advanced content", () => {
    const availability = buildSearchAvailability(catalog, null, "known");
    const hiddenCategories = catalog.categories.filter((category) =>
      HIDDEN_CATEGORY_IDS.includes(category.id),
    );

    expect(availability.scope).toBe("all");
    expect(filterCategoriesForScope(catalog.categories, availability)).toHaveLength(
      catalog.categories.length - hiddenCategories.length,
    );
    expect(
      filterTalentsForScope(catalog.talents, availability),
    ).toHaveLength(
      catalog.talents.filter(
        (talent) =>
          !HIDDEN_CATEGORY_IDS.includes(talent.categoryId) &&
          !INTERNAL_TALENT_IDS.has(talent.id),
      ).length,
    );
    expect(categoryMatchesScope(availability, "spell/fire")).toBe(true);
  });
});

describe("hasTalentDisplayName", () => {
  it("rejects preset talents that fall back to the raw engine id", () => {
    expect(
      hasTalentDisplayName({ id: "T_FLAME", name: "Flame" }),
    ).toBe(true);
    expect(
      hasTalentDisplayName({
        id: "T_SHERTUL_FORTRESS_BEAM",
        name: "T_SHERTUL_FORTRESS_BEAM",
      }),
    ).toBe(false);
    expect(hasTalentDisplayName({ id: "T_YEEK_ID" })).toBe(false);
  });
});

describe("preferredSourceKind", () => {
  it("ranks optional sources above class and race", () => {
    expect(preferredSourceKind(["class", "race"])).toBe("class");
    expect(preferredSourceKind(["class", "optional-quest"])).toBe(
      "optional-quest",
    );
    expect(preferredSourceKind([])).toBeNull();
  });
});
