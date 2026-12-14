import { describe, expect, it } from "vitest";

import catalogJson from "../../../fixtures/catalog.json";
import snapshotJson from "../../../fixtures/snapshot-late.json";
import type { Catalog, CharacterDoc, Snapshot } from "../../lib/types";
import {
  buildTalentBoard,
  protectionMessage,
  talentProtection,
} from "./model";

const catalog = catalogJson as unknown as Catalog;
const snapshot = snapshotJson as unknown as Snapshot;

const doc = {
  base: { talents_types: {} },
  overrides: { mastery: {} },
} as unknown as CharacterDoc;

const FLAGGED = new Set(["T_ARMOUR_TRAINING", "T_SOLIPSISM"]);

function catalogWithFlags(): Catalog {
  return {
    ...catalog,
    talents: catalog.talents.map((talent) =>
      FLAGGED.has(talent.id)
        ? {
            ...talent,
            no_unlearn_last: true,
            sourceKinds: ["optional-trainer"],
          }
        : talent,
    ),
  };
}

function snapshotWithKnown(raw: Record<string, number>): Snapshot {
  return {
    ...snapshot,
    known: {
      ...snapshot.known,
      categories: {
        ...snapshot.known.categories,
        "technique/combat-training": { known: true, mastery: 1 },
        "psionic/solipsism": { known: true, mastery: 1 },
      },
      talents: { ...snapshot.known.talents, ...raw },
    },
  };
}

describe("buildTalentBoard", () => {
  it("omits engine placeholder categories that hold no talents", () => {
    const board = buildTalentBoard(catalog, snapshot, doc);

    expect(board.categoryById["cunning/stealth-base"]).toBeUndefined();
    expect(board.categoryById["chronomancy/paradox"]).toBeUndefined();
    expect(board.categoryById["cunning/stealth"]).toBeDefined();
  });

  it("moves placeholder knowledge onto the category that owns the talents", () => {
    const aliased = {
      ...snapshot,
      known: {
        ...snapshot.known,
        categories: {
          ...snapshot.known.categories,
          "cunning/stealth-base": { known: true, mastery: 1.3 },
        },
      },
    };
    const board = buildTalentBoard(catalog, aliased, doc);

    expect(board.categoryById["cunning/stealth"]).toBeDefined();
    expect(board.categoryById["cunning/stealth"].known).toBe(true);
    expect(board.categoryById["cunning/stealth"].mastery).toBeCloseTo(1.3);
    expect(board.known.map((category) => category.id)).toContain(
      "cunning/stealth",
    );
  });
});

describe("talentProtection", () => {
  it("keeps no_unlearn_last informational while allowing refunds", () => {
    const flaggedCatalog = catalogWithFlags();
    const board = buildTalentBoard(
      flaggedCatalog,
      snapshotWithKnown({ T_ARMOUR_TRAINING: 1, T_SOLIPSISM: 2 }),
      doc,
    );

    for (const id of FLAGGED) {
      const view = board.talentById[id];
      expect(view).toBeDefined();
      expect(view.protection).toBe("protected");
      expect(view.protectionMessage).toBe("Normally can't be unlearned.");
      expect(view.canRemove).toBe(true);
    }
  });

  it("does not protect a flagged talent before the first point", () => {
    const talent = catalogWithFlags().talents.find(
      (entry) => entry.id === "T_ARMOUR_TRAINING",
    )!;
    const category = catalog.categories.find((entry) =>
      entry.talentIds.includes("T_ARMOUR_TRAINING"),
    );

    expect(talentProtection(talent, category, 0)).toBe("none");
    expect(protectionMessage("none")).toBeNull();

    const board = buildTalentBoard(
      catalogWithFlags(),
      snapshotWithKnown({ T_ARMOUR_TRAINING: 0 }),
      doc,
    );
    expect(board.talentById.T_ARMOUR_TRAINING.canRemove).toBe(false);
  });

  it("leaves unflagged talents removable", () => {
    const board = buildTalentBoard(
      catalog,
      snapshotWithKnown({ T_LIGHT_ARMOUR_TRAINING: 1 }),
      doc,
    );
    const view = board.talentById.T_LIGHT_ARMOUR_TRAINING;

    expect(view.protection).toBe("none");
    expect(view.protectionMessage).toBeNull();
    expect(view.canRemove).toBe(true);
  });
});
