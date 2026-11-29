import { describe, expect, it } from "vitest";

import snapshotJson from "../../../fixtures/snapshot-late.json";
import type { CharacterDoc, Snapshot } from "../../lib/types";
import {
  bumpedPoolValues,
  carriedItems,
  currentPoolValues,
  isOrbItem,
  parseNumberInput,
  poolValue,
  statSoftCapWarning,
  statSoftCaps,
} from "./helpers";
import { makeDoc } from "./test-doc";

const snapshot = snapshotJson as unknown as Snapshot;

describe("sheet numeric helpers", () => {
  it("parses blank, malformed, and normal numeric drafts", () => {
    expect(parseNumberInput("")).toBeNull();
    expect(parseNumberInput("  ")).toBeNull();
    expect(parseNumberInput("not a number")).toBeNull();
    expect(parseNumberInput("-3")).toBe(-3);
    expect(parseNumberInput("1.6")).toBe(1.6);
  });

  it("warns above the higher soft cap without changing the value", () => {
    const caps = statSoftCaps(50);
    expect(caps.levelup).toBe(60);
    expect(caps.scaled).toBeCloseTo(90);
    expect(caps.warningThreshold).toBeCloseTo(90);
    expect(statSoftCapWarning(90, 50)).toBeNull();
    expect(statSoftCapWarning(95, 50)).toMatch(/soft cap/);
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
