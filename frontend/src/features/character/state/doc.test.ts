import { describe, expect, it } from "vitest";

import catalogJson from "../../../../fixtures/catalog.json";
import snapshotJson from "../../../../fixtures/snapshot-late.json";
import type { Catalog, CharacterDoc, Snapshot, Stat } from "../../../lib/types";
import {
  DEFAULT_CAMPAIGN,
  DEFAULT_IDENTITY,
  PRESET_TRANSITION_NOTICE,
  cloneCharacterDoc,
  docHash,
  importCharacter,
  materialisePreset,
  normalizeCharacterDoc,
} from "./doc";
import { appendOp } from "./ops";
import { PRESET_SEEDS, presetSeedStats } from "../../../data/presets/seed";

const FIXED_NOW = "2026-11-29T12:00:00.000Z";
const LATER_NOW = "2026-11-29T12:05:00.000Z";

const catalog = catalogJson as unknown as Catalog;
const snapshot = snapshotJson as unknown as Snapshot;

interface SnapshotPlayer {
  descriptor: {
    subrace: string;
    subclass: string;
    sex: "Male" | "Female";
    world: "Maj'Eyal" | "Orcs";
    difficulty: string;
    permadeath: string;
  };
  stats: Record<string, number>;
  inc_stats: Record<string, number>;
  level: number;
}

function fixtureSeed() {
  const player = snapshot.context.player as unknown as SnapshotPlayer;
  return {
    identity: {
      race: "Cornac",
      subrace: player.descriptor.subrace,
      class: "Adventurer",
      subclass: player.descriptor.subclass,
      sex: player.descriptor.sex,
    },
    campaign: {
      world: player.descriptor.world,
      difficulty: player.descriptor.difficulty,
      permadeath: player.descriptor.permadeath,
    },
    level: player.level,
    base: {
      stats: player.stats as Partial<Record<Stat, number>>,
      inc_stats: player.inc_stats as Partial<Record<Stat, number>>,
      talents: snapshot.known.talents,
      talents_types: snapshot.known.categories,
      permanent_items: snapshot.items.permanent.map((item) => item.id),
    },
    engine: snapshot.engine,
  };
}

function fixtureCharacter(): CharacterDoc {
  return materialisePreset({
    preset: "late",
    adept: true,
    name: "Fixture Hero",
    id: "fixture-character",
    now: FIXED_NOW,
    ...fixtureSeed(),
  });
}

describe("materialisePreset", () => {
  it("materialises the late fixture snapshot into a preset-origin document", () => {
    const doc = fixtureCharacter();

    expect(doc.schema).toBe(1);
    expect(doc.id).toBe("fixture-character");
    expect(doc.origin).toBe("preset");
    expect(doc.name).toBe("Fixture Hero");
    expect(doc.level).toBe(50);
    expect(doc.identity).toEqual({
      race: "Cornac",
      subrace: "Cornac",
      class: "Adventurer",
      subclass: "Adventurer",
      sex: "Female",
    });
    expect(doc.campaign).toEqual({
      world: "Maj'Eyal",
      difficulty: "Insane",
      permadeath: "Roguelike",
    });
    expect(doc.base.stats.str).toBe(12);
    expect(doc.base.talents.T_WING_BUFFET).toBe(5);
    expect(doc.base.talents_types["wild-gift/fire-drake"]).toEqual({
      known: true,
      mastery: 1.3,
    });
    expect(doc.meta.engineVersion).toBe(snapshot.engine.version);
    expect(doc.meta.dlcs).toEqual(snapshot.engine.dlcs);
  });

  it("seeds the Adept op and projection from an Adept preset", () => {
    const doc = fixtureCharacter();

    expect(doc.ops).toEqual([
      { op: "learn_talent", id: "T_ADEPT", level: 1 },
    ]);
    expect(doc.toggles.adept).toBe(true);
    expect(doc.overrides).toEqual({
      derived: {},
      effective_levels: {},
      mastery: {},
      player: {},
    });
    expect(doc.pools).toEqual({ mode: "computed", manual: {} });
  });

  it("defaults to the neutral Cornac Adventurer sandbox", () => {
    expect(
      catalog.races.some((race) =>
        race.subraces.some((subrace) => subrace.name === "Cornac"),
      ),
    ).toBe(true);
    expect(
      catalog.classes.some((entry) => entry.name === "Adventurer"),
    ).toBe(true);

    const doc = materialisePreset({
      preset: "early",
      adept: false,
      id: "neutral",
      now: FIXED_NOW,
    });

    expect(doc.identity).toEqual(DEFAULT_IDENTITY);
    expect(doc.campaign).toEqual(DEFAULT_CAMPAIGN);
    expect(doc.level).toBe(1);
    expect(doc.ops).toEqual([]);
    expect(doc.toggles.adept).toBe(false);
    expect(doc.base).toEqual({
      stats: {},
      inc_stats: {},
      talents: {},
      talents_types: {},
      permanent_items: [],
    });
    expect(doc.meta.createdAt).toBe(FIXED_NOW);
    expect(doc.meta.updatedAt).toBe(FIXED_NOW);
  });
});

describe("preset tier seeds", () => {
  it("pins the backend preset levels and stats", () => {
    expect(PRESET_SEEDS).toEqual({
      early: { level: 10, stat: 10 },
      mid: { level: 25, stat: 50 },
      late: { level: 50, stat: 100 },
    });
  });

  it.each([
    ["early", 10],
    ["mid", 25],
    ["late", 50],
  ] as const)("materialises the %s tier with %i in each core stat", (preset, level) => {
    const seed = PRESET_SEEDS[preset];
    const doc = materialisePreset({
      preset,
      adept: false,
      level: seed.level,
      base: { stats: presetSeedStats(preset) },
      id: `${preset}-seed`,
      now: FIXED_NOW,
    });

    expect(doc.level).toBe(level);
    expect(doc.base.stats).toEqual({
      str: seed.stat,
      dex: seed.stat,
      mag: seed.stat,
      wil: seed.stat,
      cun: seed.stat,
      con: seed.stat,
    });
    expect(doc.base.stats.lck).toBeUndefined();
  });
});

describe("docHash", () => {
  it("is stable across meta.updatedAt and changes with content", () => {
    const doc = fixtureCharacter();
    const saved = {
      ...cloneCharacterDoc(doc),
      meta: { ...doc.meta, updatedAt: LATER_NOW },
    };

    expect(docHash(saved)).toBe(docHash(doc));
    expect(docHash(saved)).toMatch(/^[0-9a-f]{16}$/);

    const edited = appendOp(doc, { op: "set_level", level: 42 }, LATER_NOW).doc;
    expect(docHash(edited)).not.toBe(docHash(doc));
  });

  it("ignores object key insertion order", () => {
    const doc = fixtureCharacter();
    const reordered = {
      ...doc,
      base: {
        ...doc.base,
        stats: Object.fromEntries(
          Object.entries(doc.base.stats).reverse(),
        ) as CharacterDoc["base"]["stats"],
      },
    };

    expect(docHash(reordered)).toBe(docHash(doc));
  });
});

describe("importCharacter", () => {
  it("clones and re-origins a document without sharing mutable state", () => {
    const source = fixtureCharacter();
    const imported = importCharacter(source, {
      id: "vault-import",
      name: "Imported Hero",
      origin: "vault",
      now: LATER_NOW,
    });

    expect(imported.id).toBe("vault-import");
    expect(imported.name).toBe("Imported Hero");
    expect(imported.origin).toBe("vault");
    expect(imported.meta.createdAt).toBe(source.meta.createdAt);
    expect(imported.meta.updatedAt).toBe(LATER_NOW);
    expect(imported.base).toEqual(source.base);
    expect(imported.ops).toEqual(source.ops);

    imported.base.talents.T_SHOOT = 5;
    expect(source.base.talents.T_SHOOT).toBe(1);
  });

  it("rebuilds projections from ops instead of trusting stored toggles", () => {
    const source = fixtureCharacter();
    const tampered: CharacterDoc = {
      ...cloneCharacterDoc(source),
      toggles: { ...source.toggles, christmas: true },
    };

    const normalized = normalizeCharacterDoc(tampered);
    expect(normalized.toggles.christmas).toBe(false);
    expect(normalized.toggles.adept).toBe(true);
  });
});

describe("transition notice", () => {
  it("describes the cached-preset slowdown in plain language", () => {
    expect(PRESET_TRANSITION_NOTICE).toContain("slower");
    expect(PRESET_TRANSITION_NOTICE).toContain("cached presets");
  });
});
