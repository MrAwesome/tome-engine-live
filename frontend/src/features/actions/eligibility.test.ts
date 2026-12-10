import { describe, expect, it } from "vitest";

import { PERMANENT_ACTION_GROUPS } from "./eligibility";

const ELIXIRS: readonly string[] = [
  "elixir_focus",
  "elixir_foundations",
  "elixir_brawn",
  "elixir_stoneskin",
  "elixir_fox",
  "elixir_avoidance",
  "elixir_precision",
  "elixir_mysticism",
  "elixir_savior",
  "elixir_mastery",
  "elixir_explosive_force",
  "elixir_serendipity",
];

describe("PERMANENT_ACTION_GROUPS elixirs (W10.8b)", () => {
  it("keeps the existing non-elixir groups unchanged", () => {
    expect(
      PERMANENT_ACTION_GROUPS.map((group) => [group.id, [...group.actions]]),
    ).toEqual([
      ["antimagic", ["antimagic", "antimagic_adept"]],
      ["heart", ["heart", "corrupt_heart", "corrupted_heart"]],
      ["elixirs", ELIXIRS],
      ["wyrm-bile", ["wyrm_bile"]],
      [
        "orbs",
        ["orb_undeath", "orb_dragon", "orb_elements", "orb_destruction"],
      ],
    ]);
  });

  it("lists all twelve elixirs in the Elixirs group", () => {
    const elixirs = PERMANENT_ACTION_GROUPS.find((group) => group.id === "elixirs");
    expect(elixirs?.actions).toHaveLength(12);
    expect(elixirs?.actions).toEqual(ELIXIRS);
  });
});
