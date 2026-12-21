import { describe, expect, it } from "vitest";

import snapshotJson from "../../../fixtures/snapshot-late.json";
import type { CharacterDoc, Snapshot } from "../../lib/types";
import {
  ADEPT_PRODIGY,
  forgetProdigyOp,
  knownProdigiesFromDoc,
  learnProdigyOp,
  plainProdigyText,
  prodigyCost,
  prodigyCostBadge,
  prodigyCostLabel,
  prodigyView,
  slotsForLevel,
  summariseSlots,
} from "./prodigy-rules";

const snapshot = snapshotJson as unknown as Snapshot;

function makeDoc(overrides: Partial<CharacterDoc> = {}): CharacterDoc {
  return {
    schema: 1,
    id: "test-character",
    name: "Test",
    origin: "new",
    identity: {
      race: "Human",
      subrace: "Cornac",
      class: "Bulwark",
      subclass: "Bulwark",
      sex: "Male",
    },
    campaign: { world: "Maj'Eyal", difficulty: "Normal", permadeath: "Adventure" },
    level: 30,
    base: {
      stats: {},
      inc_stats: {},
      talents: {},
      talents_types: {},
      permanent_items: [],
    },
    ops: [],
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
    meta: {
      createdAt: "2026-01-01T00:00:00.000Z",
      updatedAt: "2026-01-01T00:00:00.000Z",
      engineVersion: "tome-1.7.6",
      dlcs: [],
    },
    ...overrides,
  };
}

describe("summariseSlots", () => {
  it("counts level slots, the Christmas fake point, and the ring separately", () => {
    const levelSlots = summariseSlots({
      level25: true,
      level42: true,
      christmas: false,
      ring: false,
    });
    expect(levelSlots.baseCount).toBe(2);
    expect(levelSlots.paidCount).toBe(2);
    expect(levelSlots.totalCount).toBe(2);

    const christmas = summariseSlots({
      level25: true,
      level42: true,
      christmas: true,
      ring: false,
    });
    expect(christmas.paidCount).toBe(3);

    const ring = summariseSlots({
      level25: true,
      level42: true,
      christmas: false,
      ring: true,
    });
    expect(ring.paidCount).toBe(2);
    expect(ring.totalCount).toBe(3);
  });

  it("derives slots from level", () => {
    expect(slotsForLevel(24, false, false)).toMatchObject({
      level25: false,
      level42: false,
      paidCount: 0,
    });
    expect(slotsForLevel(25, false, false)).toMatchObject({
      level25: true,
      level42: false,
      paidCount: 1,
    });
    expect(slotsForLevel(42, true, false)).toMatchObject({
      level25: true,
      level42: true,
      paidCount: 3,
    });
  });
});

describe("prodigy cost and ops", () => {
  it("charges Adept a point in character mode but not in preset mode", () => {
    expect(prodigyCost(ADEPT_PRODIGY, "character")).toBe(1);
    expect(prodigyCost(ADEPT_PRODIGY, "saved")).toBe(1);
    expect(prodigyCost(ADEPT_PRODIGY, "preset")).toBe(0);
    expect(prodigyCost("T_FALLEN", "preset")).toBe(1);
    expect(prodigyCostLabel(ADEPT_PRODIGY, "character")).toBe("1 prodigy point");
    expect(prodigyCostLabel(ADEPT_PRODIGY, "preset")).toBe("Preset bundle");
  });

  it("omits the implied one-point badge but keeps unusual costs", () => {
    expect(prodigyCostBadge("T_FALLEN", "character")).toBeNull();
    expect(prodigyCostBadge(ADEPT_PRODIGY, "preset")).toBe("Preset bundle");
  });

  it("learns and forgets Adept with the normal talent ops, never a toggle", () => {
    expect(learnProdigyOp(ADEPT_PRODIGY)).toEqual({
      op: "learn_talent",
      id: ADEPT_PRODIGY,
      level: 1,
    });
    expect(forgetProdigyOp(ADEPT_PRODIGY)).toEqual({
      op: "unlearn_talent",
      id: ADEPT_PRODIGY,
    });
  });
});

describe("prodigyView", () => {
  it("takes slot and point totals from the snapshot", () => {
    const view = prodigyView({ snapshot });
    expect(view).not.toBeNull();
    expect(view?.fromSnapshot).toBe(true);
    expect(view?.remaining).toBe(2);
    expect(view?.known).toEqual([ADEPT_PRODIGY]);
    expect(view?.slots).toMatchObject({
      level25: true,
      level42: true,
      christmas: false,
      ring: false,
      paidCount: 2,
    });
    expect(view?.ringSlotFree).toBe(false);
    expect(view?.canLearn).toBe(true);
  });

  it("adds the Christmas fake point without unlocking the ring", () => {
    const christmas: Snapshot = {
      ...snapshot,
      prodigies: {
        ...snapshot.prodigies,
        slots: { ...snapshot.prodigies.slots, christmas: true },
      },
    };
    const view = prodigyView({ snapshot: christmas });
    expect(view?.remaining).toBe(3);
    expect(view?.slots.paidCount).toBe(3);
    expect(view?.slots.ring).toBe(false);
    expect(view?.ringSlotFree).toBe(false);
  });

  it("keeps the Writhing Ring slot independent of paid points", () => {
    const ring: Snapshot = {
      ...snapshot,
      prodigies: {
        ...snapshot.prodigies,
        known: [ADEPT_PRODIGY],
        ringGranted: ADEPT_PRODIGY,
        slots: { ...snapshot.prodigies.slots, ring: true },
      },
    };
    const view = prodigyView({ snapshot: ring });
    expect(view?.remaining).toBe(2);
    expect(view?.slots.paidCount).toBe(2);
    expect(view?.slots.totalCount).toBe(3);
    expect(view?.ringGranted).toBe(ADEPT_PRODIGY);
    expect(view?.ringSlotFree).toBe(false);
    expect(view?.known).toEqual([]);
  });

  it("estimates from the document when no snapshot exists", () => {
    const doc = makeDoc({
      level: 30,
      base: {
        stats: {},
        inc_stats: {},
        talents: { [ADEPT_PRODIGY]: 1 },
        talents_types: {},
        permanent_items: [],
      },
    });
    const view = prodigyView({
      doc,
      prodigyIds: new Set([ADEPT_PRODIGY, "T_FALLEN"]),
    });
    expect(view?.fromSnapshot).toBe(false);
    expect(view?.slots.paidCount).toBe(1);
    expect(view?.known).toEqual([ADEPT_PRODIGY]);
    expect(view?.remaining).toBe(0);
    expect(view?.canLearn).toBe(true);
  });

  it("keeps a negative snapshot prodigy pool learnable", () => {
    const overspent: Snapshot = {
      ...snapshot,
      prodigies: { ...snapshot.prodigies, known: [ADEPT_PRODIGY], points: -1 },
    };
    const view = prodigyView({ snapshot: overspent });
    expect(view?.remaining).toBe(-1);
    expect(view?.canLearn).toBe(true);
  });

  it("gives Christmas one extra estimated point", () => {
    const doc = makeDoc({
      level: 30,
      base: {
        stats: {},
        inc_stats: {},
        talents: { [ADEPT_PRODIGY]: 1 },
        talents_types: {},
        permanent_items: [],
      },
      toggles: {
        ...makeDoc().toggles,
        christmas: true,
      },
    });
    const view = prodigyView({
      doc,
      prodigyIds: new Set([ADEPT_PRODIGY]),
    });
    expect(view?.remaining).toBe(1);
    expect(view?.slots.paidCount).toBe(2);
  });

  it("returns null without a snapshot or document", () => {
    expect(prodigyView({})).toBeNull();
  });
});

describe("knownProdigiesFromDoc", () => {
  it("replays base talents and ops but ignores ordinary talents", () => {
    const doc = makeDoc({
      base: {
        stats: {},
        inc_stats: {},
        talents: { [ADEPT_PRODIGY]: 1, T_SHOOT: 5 },
        talents_types: {},
        permanent_items: [],
      },
      ops: [{ op: "learn_talent", id: "T_FALLEN", level: 1 }],
    });
    const ids = new Set([ADEPT_PRODIGY, "T_FALLEN"]);

    expect(knownProdigiesFromDoc(doc, ids)).toEqual(["T_ADEPT", "T_FALLEN"]);

    const forgotten = {
      ...doc,
      ops: [...doc.ops, forgetProdigyOp(ADEPT_PRODIGY)],
    } as CharacterDoc;
    expect(knownProdigiesFromDoc(forgotten, ids)).toEqual(["T_FALLEN"]);

    const reset = {
      ...doc,
      ops: [{ op: "set_talent", id: "T_FALLEN", raw: 0 }],
    } as CharacterDoc;
    expect(knownProdigiesFromDoc(reset, ids)).toEqual([ADEPT_PRODIGY]);
  });
});

describe("plainProdigyText", () => {
  it("strips engine colour and style markup", () => {
    expect(
      plainProdigyText("#GOLD#Adept#LAST# and #{italic}##GREY#shadow#LAST##{normal}#"),
    ).toBe("Adept and shadow");
    expect(plainProdigyText("#LIGHT_STEEL_BLUE#Fallen (Class Evolution)")).toBe(
      "Fallen (Class Evolution)",
    );
  });
});
