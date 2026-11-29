import { describe, expect, it } from "vitest";

import type { SearchHit } from "../index/types";
import { GROUP_THRESHOLD, groupSearchHits } from "./grouping";

function talentHit(
  id: string,
  categoryId = "spell/fire",
  categoryName = "fire",
  score = 100,
): SearchHit {
  return {
    kind: "talent",
    id,
    label: id.replace(/^T_/, "").replace(/_/g, " "),
    categoryId,
    categoryName,
    score,
    match: "exact",
    matchedField: "name",
  };
}

function categoryHit(
  id: string,
  name: string,
  score = 1000,
): SearchHit {
  return {
    kind: "category",
    id,
    label: name,
    categoryId: id,
    categoryName: name,
    score,
    match: "exact",
    matchedField: "name",
  };
}

describe("groupSearchHits", () => {
  it("groups a category with exactly eight matching talents", () => {
    const hits = Array.from({ length: GROUP_THRESHOLD }, (_, index) =>
      talentHit(`T_GROUPED_${index}`),
    );

    const grouped = groupSearchHits(hits);

    expect(GROUP_THRESHOLD).toBe(8);
    expect(grouped.mode).toBe("grouped");
    expect(grouped.flat).toEqual([]);
    expect(grouped.groups).toHaveLength(1);
    expect(grouped.groups[0]).toMatchObject({
      categoryId: "spell/fire",
      categoryName: "fire",
    });
    expect(grouped.groups[0].hits).toHaveLength(8);
    expect(grouped.groups[0].hits.map((hit) => hit.id)).toEqual(
      hits.map((hit) => hit.id),
    );
  });

  it("flattens results as soon as a category has nine matching talents", () => {
    const hits = Array.from({ length: GROUP_THRESHOLD + 1 }, (_, index) =>
      talentHit(`T_FLAT_${index}`),
    );

    const flat = groupSearchHits(hits);

    expect(flat.mode).toBe("flat");
    expect(flat.groups).toEqual([]);
    expect(flat.flat).toHaveLength(9);
    expect(flat.flat.map((hit) => hit.id)).toEqual(hits.map((hit) => hit.id));
    expect(flat.talentCount).toBe(9);
  });

  it("flattens the whole set when any category crosses the threshold", () => {
    const hits = [
      talentHit("T_FIRE_1", "spell/fire", "fire"),
      talentHit("T_FIRE_2", "spell/fire", "fire"),
      ...Array.from({ length: 9 }, (_, index) =>
        talentHit(`T_TECHNIQUE_${index}`, "technique/combat", "combat"),
      ),
    ];

    const result = groupSearchHits(hits);

    expect(result.mode).toBe("flat");
    expect(result.flat).toHaveLength(11);
  });

  it("keeps category hits as navigation and excludes them from the threshold", () => {
    const hits = [
      categoryHit("spell/fire", "fire"),
      ...Array.from({ length: 8 }, (_, index) => talentHit(`T_FIRE_${index}`)),
      categoryHit("cunning/scoundrel", "scoundrel"),
    ];

    const result = groupSearchHits(hits);

    expect(result.categoryHits.map((hit) => hit.id)).toEqual([
      "spell/fire",
      "cunning/scoundrel",
    ]);
    expect(result.mode).toBe("grouped");
    expect(result.groups[0].hits).toHaveLength(8);
  });

  it("honours a custom threshold and preserves ranking order in groups", () => {
    const hits = [
      talentHit("T_BEST", "spell/fire", "fire", 400),
      talentHit("T_SECOND", "spell/fire", "fire", 300),
      talentHit("T_THIRD", "spell/fire", "fire", 200),
    ];

    expect(groupSearchHits(hits, 3).mode).toBe("grouped");
    expect(groupSearchHits(hits, 2).mode).toBe("flat");
    expect(groupSearchHits(hits, 3).groups[0].hits.map((hit) => hit.id)).toEqual([
      "T_BEST",
      "T_SECOND",
      "T_THIRD",
    ]);
  });

  it("keeps group order by best-ranked hit", () => {
    const hits = [
      talentHit("T_FIRE_1", "spell/fire", "fire", 500),
      talentHit("T_COMBAT_1", "technique/combat", "combat", 400),
      talentHit("T_FIRE_2", "spell/fire", "fire", 300),
    ];

    const groups = groupSearchHits(hits).groups;

    expect(groups.map((group) => group.categoryId)).toEqual([
      "spell/fire",
      "technique/combat",
    ]);
  });

  it("returns no groups for an empty result set", () => {
    const result = groupSearchHits([]);

    expect(result).toEqual({
      mode: "flat",
      categoryHits: [],
      groups: [],
      flat: [],
      talentCount: 0,
    });
  });
});
