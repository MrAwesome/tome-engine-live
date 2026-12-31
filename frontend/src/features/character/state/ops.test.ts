import { describe, expect, it } from "vitest";

import type { CharacterDoc } from "../../../lib/types";
import {
  DEFAULT_CAMPAIGN,
  DEFAULT_IDENTITY,
  createCharacter,
  materialisePreset,
} from "./doc";
import {
  appendAdeptToggle,
  appendClearOverride,
  appendOp,
  appendPermanentAction,
  appendPoolMode,
  appendResetCategory,
  appendSetOverride,
  appendToggle,
  emptyToggles,
  projectCharacter,
  undoLastOp,
} from "./ops";

const FIXED_NOW = "2026-11-29T12:00:00.000Z";
const LATER_NOW = "2026-11-29T12:05:00.000Z";

const ELIXIRS = [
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
] as const;

function baseDoc(): CharacterDoc {
  return createCharacter({
    id: "base-character",
    name: "Reducer Test",
    identity: { ...DEFAULT_IDENTITY },
    campaign: { ...DEFAULT_CAMPAIGN },
    level: 1,
    now: FIXED_NOW,
  });
}

describe("appendOp", () => {
  it("returns the zero-based op index and updates projections", () => {
    const base = baseDoc();
    const first = appendSetOverride(base, "mastery", "spell/fire", 1.5, LATER_NOW);

    expect(first.index).toBe(0);
    expect(first.doc.ops).toHaveLength(1);
    expect(first.doc.ops[0]).toEqual({
      op: "set_override",
      target: "mastery",
      id: "spell/fire",
      value: 1.5,
    });
    expect(first.doc.overrides.mastery["spell/fire"]).toBe(1.5);
    expect(first.doc.meta.updatedAt).toBe(LATER_NOW);
    expect(base.ops).toHaveLength(0);

    const second = appendClearOverride(
      first.doc,
      "mastery",
      "spell/fire",
      LATER_NOW,
    );
    expect(second.index).toBe(1);
    expect(second.doc.overrides.mastery).not.toHaveProperty("spell/fire");
  });

  it("projects raw player attribute overrides and clears them", () => {
    const base = baseDoc();
    const first = appendSetOverride(
      base,
      "player",
      "life_regen",
      1.5,
      LATER_NOW,
    );

    expect(first.doc.ops[0]).toEqual({
      op: "set_override",
      target: "player",
      id: "life_regen",
      value: 1.5,
    });
    expect(first.doc.overrides.player?.life_regen).toBe(1.5);

    const cleared = appendClearOverride(
      first.doc,
      "player",
      "life_regen",
      LATER_NOW,
    );
    expect(cleared.doc.overrides.player).not.toHaveProperty("life_regen");
  });

  it("appends generic ops without changing the seed/base fields", () => {
    const base = baseDoc();
    const result = appendOp(
      base,
      { op: "set_stat", stat: "str", value: 20, field: "stats" },
      FIXED_NOW,
    );

    expect(result.index).toBe(0);
    expect(result.doc.base).toEqual(base.base);
    expect(result.doc.level).toBe(base.level);
    expect(result.doc.identity).toEqual(base.identity);
    expect(result.doc.campaign).toEqual(base.campaign);
  });

  it("projects manual pool mode and later computed mode", () => {
    const base = baseDoc();
    const manual = appendPoolMode(
      base,
      "manual",
      { class: 7, generic: 3 },
      FIXED_NOW,
    );
    expect(manual.doc.pools).toEqual({
      mode: "manual",
      manual: { class: 7, generic: 3 },
    });

    const computed = appendPoolMode(
      manual.doc,
      "computed",
      undefined,
      LATER_NOW,
    );
    expect(computed.doc.pools).toEqual({ mode: "computed", manual: {} });
  });
});

describe("undoLastOp", () => {
  it("removes the last op and rebuilds projections", () => {
    const base = baseDoc();
    const withOverride = appendSetOverride(
      base,
      "effective_levels",
      "T_FIRE_BREATH",
      4,
      FIXED_NOW,
    ).doc;
    const withSecond = appendOp(
      withOverride,
      { op: "set_level", level: 20 },
      FIXED_NOW,
    ).doc;

    expect(withSecond.overrides.effective_levels.T_FIRE_BREATH).toBe(4);

    const undone = undoLastOp(withSecond, LATER_NOW);
    expect(undone.ops).toHaveLength(1);
    expect(undone.ops[0].op).toBe("set_override");
    expect(undone.overrides.effective_levels.T_FIRE_BREATH).toBe(4);
    expect(undone.meta.updatedAt).toBe(LATER_NOW);

    const empty = undoLastOp(base, LATER_NOW);
    expect(empty).toBe(base);
  });

  it("protects seed ops above an undo floor", () => {
    const doc = materialisePreset({
      preset: "late",
      adept: true,
      id: "adept-seed",
      now: FIXED_NOW,
    });
    const edited = appendOp(
      doc,
      { op: "set_level", level: 42 },
      LATER_NOW,
    ).doc;
    const floor = doc.ops.length;

    expect(undoLastOp(edited, LATER_NOW, floor).ops).toHaveLength(floor);
    expect(undoLastOp(doc, LATER_NOW, floor)).toBe(doc);
  });
});

describe("resetCategory", () => {
  it("appends a reset_category op with its index", () => {
    const base = baseDoc();
    const first = appendResetCategory(base, "spell/fire", FIXED_NOW);
    expect(first.index).toBe(0);
    expect(first.doc.ops).toEqual([
      { op: "reset_category", id: "spell/fire" },
    ]);

    const undone = undoLastOp(first.doc, LATER_NOW);
    expect(undone.ops).toEqual([]);
  });
});

describe("toggle projection", () => {
  it("syncs simple toggles through ops and undo", () => {
    const base = baseDoc();
    const enabled = appendToggle(base, "christmas", true, FIXED_NOW);
    expect(enabled).not.toBeNull();
    if (!enabled) throw new Error("expected toggle op");

    expect(enabled.doc.ops).toEqual([
      { op: "toggle", name: "christmas", value: true },
    ]);
    expect(enabled.doc.toggles.christmas).toBe(true);

    expect(appendToggle(enabled.doc, "christmas", true, LATER_NOW)).toBeNull();

    const undone = undoLastOp(enabled.doc, LATER_NOW);
    expect(undone.toggles.christmas).toBe(false);
  });

  it("uses learn/unlearn T_ADEPT for the Adept projection", () => {
    const base = baseDoc();
    const enabled = appendAdeptToggle(base, true, FIXED_NOW);
    expect(enabled).not.toBeNull();
    if (!enabled) throw new Error("expected adept op");

    expect(enabled.doc.ops[0]).toEqual({
      op: "learn_talent",
      id: "T_ADEPT",
      level: 1,
    });
    expect(enabled.doc.toggles.adept).toBe(true);

    const disabled = appendAdeptToggle(enabled.doc, false, LATER_NOW);
    expect(disabled).not.toBeNull();
    if (!disabled) throw new Error("expected unlearn op");

    expect(disabled.doc.ops.at(-1)).toEqual({
      op: "unlearn_talent",
      id: "T_ADEPT",
    });
    expect(disabled.doc.toggles.adept).toBe(false);

    const undone = undoLastOp(disabled.doc, LATER_NOW);
    expect(undone.toggles.adept).toBe(true);
  });

  it("projects heart, elixirs, and antimagic permanent actions", () => {
    const base = baseDoc();
    const heart = appendPermanentAction(
      base,
      "heart",
      undefined,
      FIXED_NOW,
    ).doc;
    expect(heart.toggles.heart).toBe("eaten");

    const corrupted = appendPermanentAction(
      heart,
      "corrupted_heart",
      undefined,
      FIXED_NOW,
    ).doc;
    expect(corrupted.toggles.heart).toBe("corrupted_eaten");

    const elixir = appendPermanentAction(
      corrupted,
      "elixir_focus",
      undefined,
      FIXED_NOW,
    ).doc;
    expect(elixir.toggles.elixir_focus).toBe(true);

    const antimagic = appendPermanentAction(
      elixir,
      "antimagic_adept",
      undefined,
      FIXED_NOW,
    ).doc;
    expect(antimagic.toggles.antimagic).toBe(true);
    expect(antimagic.toggles.antimagic_adept).toBe(true);
  });

  it("defaults every elixir toggle to false", () => {
    const toggles = emptyToggles();
    for (const elixir of ELIXIRS) {
      expect(toggles[elixir]).toBe(false);
    }
  });

  it("projects every elixir permanent action", () => {
    let doc = baseDoc();
    for (const elixir of ELIXIRS) {
      doc = appendPermanentAction(doc, elixir, undefined, FIXED_NOW).doc;
    }
    for (const elixir of ELIXIRS) {
      expect(doc.toggles[elixir]).toBe(true);
    }
  });

  it("rebuilds projections from an ops log without mutating the input", () => {
    const base = baseDoc();
    const source: CharacterDoc = {
      ...base,
      ops: [
        { op: "toggle", name: "writhing_ring", value: true },
        { op: "set_override", target: "derived", id: "spellpower", value: 30 },
      ],
      toggles: { ...base.toggles, christmas: true },
      overrides: { derived: {}, effective_levels: {}, mastery: {} },
    };

    const projected = projectCharacter(source);
    expect(projected.toggles.writhing_ring).toBe(true);
    expect(projected.toggles.christmas).toBe(false);
    expect(projected.overrides.derived.spellpower).toBe(30);
    expect(source.toggles.christmas).toBe(true);
  });
});
