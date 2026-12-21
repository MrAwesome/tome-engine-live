import { describe, expect, it } from "vitest";

import {
  countTalentPointMarkers,
  effectiveTalentLevel,
  groupTalentRequirements,
} from "./mechanics";

describe("effectiveTalentLevel", () => {
  it("applies mastery and the Adept bonus to the raw level", () => {
    expect(effectiveTalentLevel(3, 1.3)).toBeCloseTo(3.9);
    expect(effectiveTalentLevel(3, 1.3, true)).toBeCloseTo(5.85);
  });
});

describe("countTalentPointMarkers", () => {
  it("counts rendered point spans so single values stay unbolded", () => {
    expect(
      countTalentPointMarkers(
        '<span class="talent-point talent-point-2">8</span>, <span class="talent-point talent-point-3">10</span>',
      ),
    ).toBe(2);
    expect(
      countTalentPointMarkers('<span class="talent-point talent-point-3">10</span>'),
    ).toBe(1);
  });
});

describe("groupTalentRequirements", () => {
  it("groups comma-separated label + number tokens across raw levels", () => {
    const layout = groupTalentRequirements([
      "Level 8, Willpower 28",
      "Level 9, Willpower 30",
      "Level 10, Willpower 32",
      "Level 11, Willpower 34",
      "Level 12, Willpower 36",
    ]);

    expect(layout.fallback).toEqual([]);
    expect(layout.groups).toEqual([
      {
        label: "Level",
        values: [
          { rawLevel: 1, value: "8" },
          { rawLevel: 2, value: "9" },
          { rawLevel: 3, value: "10" },
          { rawLevel: 4, value: "11" },
          { rawLevel: 5, value: "12" },
        ],
      },
      {
        label: "Willpower",
        values: [
          { rawLevel: 1, value: "28" },
          { rawLevel: 2, value: "30" },
          { rawLevel: 3, value: "32" },
          { rawLevel: 4, value: "34" },
          { rawLevel: 5, value: "36" },
        ],
      },
    ]);
  });

  it("preserves first-seen label order", () => {
    const layout = groupTalentRequirements([
      "Willpower 28, Level 8",
      "Willpower 30, Level 9",
    ]);

    expect(layout.groups.map((group) => group.label)).toEqual([
      "Willpower",
      "Level",
    ]);
  });

  it("falls back to the per-level strings when a token cannot be parsed", () => {
    const requirements = [
      "Level 8, Willpower 28",
      "Level 9, Willpower 30; Special text, with commas",
    ];
    const layout = groupTalentRequirements(requirements);

    expect(layout.groups).toEqual([]);
    expect(layout.fallback).toEqual([
      { rawLevel: 1, text: requirements[0] },
      { rawLevel: 2, text: requirements[1] },
    ]);
  });

  it("ignores blank requirement strings without shifting raw levels", () => {
    const layout = groupTalentRequirements(["Level 8", "", "Level 10"]);

    expect(layout.fallback).toEqual([]);
    expect(layout.groups).toEqual([
      {
        label: "Level",
        values: [
          { rawLevel: 1, value: "8" },
          { rawLevel: 3, value: "10" },
        ],
      },
    ]);
  });
});
