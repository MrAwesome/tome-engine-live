import type { CharacterDoc } from "../../lib/types";

export function makeDoc(patch: Partial<CharacterDoc> = {}): CharacterDoc {
  const doc: CharacterDoc = {
    schema: 1,
    id: "character-test",
    name: "Test Character",
    origin: "preset",
    identity: {
      race: "Cornac",
      subrace: "Cornac",
      class: "Adventurer",
      subclass: "Adventurer",
      sex: "Female",
    },
    campaign: {
      world: "Maj'Eyal",
      difficulty: "Insane",
      permadeath: "Roguelike",
    },
    level: 50,
    base: {
      stats: {
        str: 12,
        dex: 12,
        mag: 12,
        wil: 12,
        cun: 12,
        con: 12,
        lck: 50,
      },
      inc_stats: {},
      talents: {},
      talents_types: {},
      permanent_items: [],
    },
    ops: [],
    overrides: { derived: {}, effective_levels: {}, mastery: {}, player: {} },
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
      engineVersion: "1.7.6",
      dlcs: [],
    },
  };
  return { ...doc, ...patch };
}
