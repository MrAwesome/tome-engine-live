import { describe, expect, it } from "vitest";

import snapshotJson from "../../../fixtures/snapshot-late.json";
import type { CharacterDoc, Snapshot } from "../../lib/types";
import {
  bumpedPoolValues,
  carriedItems,
  currentPoolValues,
  effectiveLifeRegen,
  isOrbItem,
  optionalPlayerNumber,
  parseNumberInput,
  playerAttributeOverride,
  poolValue,
  resolvedPlayerAttribute,
  resolvedDerived,
  resolvedDerivedMap,
  statSoftCaps,
} from "./helpers";
import { makeDoc } from "./test-doc";

const snapshot = snapshotJson as unknown as Snapshot;

function snapshotWithDerived(
  derived: Record<string, unknown>,
): Snapshot {
  return {
    ...snapshot,
    context: { ...snapshot.context, derived },
  };
}

function vaultDoc(
  anchor: Record<string, unknown>,
  baseline: Record<string, unknown> | null,
): CharacterDoc {
  return makeDoc({
    vaultDerived: { anchor, baseline },
  });
}

describe("sheet numeric helpers", () => {
  it("parses blank, malformed, and normal numeric drafts", () => {
    expect(parseNumberInput("")).toBeNull();
    expect(parseNumberInput("  ")).toBeNull();
    expect(parseNumberInput("not a number")).toBeNull();
    expect(parseNumberInput("-3")).toBe(-3);
    expect(parseNumberInput("1.6")).toBe(1.6);
  });

  it("computes the level soft caps", () => {
    const caps = statSoftCaps(50);
    expect(caps.levelup).toBe(60);
    expect(caps.scaled).toBeCloseTo(90);
    expect(caps.warningThreshold).toBeCloseTo(90);
  });

  it("reads optional raw player values without inventing a zero", () => {
    expect(optionalPlayerNumber(snapshot, "healing_factor")).toBe(1);
    expect(optionalPlayerNumber(snapshot, "not_a_field")).toBeNull();
    expect(optionalPlayerNumber(null, "healing_factor")).toBeNull();
  });

  it("resolves raw player attribute overrides and effective life regen", () => {
    const doc = makeDoc({
      overrides: {
        derived: {},
        effective_levels: {},
        mastery: {},
        player: { life_regen: 2, healing_factor: 1.5 },
      },
    });

    expect(playerAttributeOverride(doc, "life_regen")).toBe(2);
    expect(resolvedPlayerAttribute(doc, snapshot, "life_regen", 0.25)).toEqual({
      computed: 0.25,
      override: 2,
      value: 2,
      source: "manual",
    });
    expect(resolvedPlayerAttribute(doc, snapshot, "mana_regen", 0.5)).toEqual({
      computed: null,
      override: null,
      value: 0.5,
      source: "default",
    });
    expect(effectiveLifeRegen(doc, snapshot)).toBe(3);
    expect(effectiveLifeRegen(makeDoc(), null)).toBeNull();
  });
});

describe("sheet vault derived projection", () => {
  it("shows the imported vault value at the import baseline", () => {
    const doc = vaultDoc({ mindpower: 86 }, { mindpower: 53 });
    const resolved = resolvedDerived(
      doc,
      snapshotWithDerived({ mindpower: 53 }),
      "mindpower",
    );

    expect(resolved.source).toBe("vault");
    expect(resolved.anchor).toBe(86);
    expect(resolved.value).toBe(86);
  });

  it("moves mindpower when a later talent changes the snapshot", () => {
    const doc = vaultDoc({ mindpower: 86 }, { mindpower: 53 });
    const resolved = resolvedDerived(
      doc,
      snapshotWithDerived({ mindpower: 57 }),
      "mindpower",
    );

    expect(resolved.source).toBe("vault");
    expect(resolved.value).toBe(90);
  });

  it("does not freeze an anchor without a baseline after later changes", () => {
    const doc = vaultDoc({ mindpower: 86 }, null);
    const resolved = resolvedDerived(
      doc,
      snapshotWithDerived({ mindpower: 57 }),
      "mindpower",
    );

    expect(resolved.value).toBe(57);
  });

  it("renders absent derived data as unknown, not zero", () => {
    const resolved = resolvedDerived(
      makeDoc({ origin: "vault" }),
      snapshotWithDerived({}),
      "mindpower",
    );

    expect(resolved.source).toBe("unknown");
    expect(resolved.value).toBeNull();
    expect(resolvedDerivedMap(makeDoc(), snapshotWithDerived({}), "resists"))
      .toEqual([]);
  });

  it("anchors nested damage and resist maps and adds new talent types", () => {
    const doc = vaultDoc(
      {
        damage_increase: { FIRE: 21, all: 4 },
        resists: { FIRE: 26, all: 3 },
      },
      {
        damage_increase: { FIRE: 10 },
        resists: { FIRE: 5 },
      },
    );
    const current = snapshotWithDerived({
      damage_increase: { FIRE: 13, COLD: 8 },
      resists: { FIRE: 7, COLD: 12 },
    });

    expect(
      Object.fromEntries(
        resolvedDerivedMap(doc, current, "damage_increase").map((entry) => [
          entry.id,
          entry.value,
        ]),
      ),
    ).toEqual({ COLD: 8, FIRE: 24, all: 4 });
    expect(
      Object.fromEntries(
        resolvedDerivedMap(doc, current, "resists").map((entry) => [
          entry.id,
          entry.value,
        ]),
      ),
    ).toEqual({ COLD: 12, FIRE: 28, all: 3 });
  });

  it("keeps a zero-valued current map key when an anchor exists", () => {
    const doc = vaultDoc(
      { resists: { FIRE: 26 } },
      { resists: { FIRE: 5 } },
    );
    const current = snapshotWithDerived({
      resists: { FIRE: 7, COLD: 0 },
    });

    expect(
      Object.fromEntries(
        resolvedDerivedMap(doc, current, "resists").map((entry) => [
          entry.id,
          entry.value,
        ]),
      ),
    ).toEqual({ COLD: 0, FIRE: 28 });
  });
});

describe("sheet pool helpers", () => {
  it("falls back to computed values for missing manual entries", () => {
    const manualDoc: CharacterDoc = makeDoc({
      pools: { mode: "manual", manual: { stats: -4, class: 10 } },
    });

    expect(poolValue(snapshot, manualDoc, "stats")).toBe(-4);
    expect(poolValue(snapshot, manualDoc, "generic")).toBe(44);
    expect(currentPoolValues(snapshot, manualDoc)).toEqual({
      stats: -4,
      class: 10,
      generic: 44,
      category: 3,
      prodigy: 2,
    });
    expect(bumpedPoolValues(snapshot, manualDoc, "stats", 1)).toMatchObject({
      stats: -3,
      class: 10,
      generic: 44,
    });
  });
});

describe("sheet carried items", () => {
  it("merges document permanents with snapshot carrier stats and labels orbs", () => {
    const carriedSnapshot: Snapshot = {
      ...snapshot,
      items: {
        permanent: [
          {
            id: "ORB_UNDEATH",
            name: "Orb of Undeath",
            carrierStats: { mag: 6, con: 6 },
          },
        ],
      },
    };
    const doc = makeDoc({
      base: {
        ...makeDoc().base,
        permanent_items: ["ORB_UNDEATH", "WYRM_BILE"],
      },
    });

    const items = carriedItems(doc, carriedSnapshot);
    expect(items.map((item) => item.name)).toEqual([
      "Orb of Undeath",
      "Wyrm Bile",
    ]);
    expect(items[0]?.carrierStats).toEqual({ mag: 6, con: 6 });
    expect(isOrbItem("orb_undeath")).toBe(true);
    expect(isOrbItem("WYRM_BILE")).toBe(false);
  });
});
