/**
 * Preset tier seeds mirrored from the backend preset service.
 *
 * The authoritative values are `PRESET_LEVELS` and `PRESET_STATS` in
 * `backend/preset_service.py`. Keep this table in sync: the pinning test in
 * `features/character/state/doc.test.ts` fails if a tier drifts.
 */

import type { PresetId, Stat } from "../../lib/types";

export interface PresetSeed {
  level: number;
  /** Value applied to each core stat for this tier. */
  stat: number;
}

export const PRESET_SEEDS: Record<PresetId, PresetSeed> = {
  early: { level: 10, stat: 10 },
  mid: { level: 25, stat: 50 },
  late: { level: 50, stat: 100 },
};

/**
 * Core stats seeded by every preset tier. `lck` is deliberately not included:
 * the backend preset context seeds only the six core stats.
 */
export const PRESET_SEED_STATS = [
  "str",
  "dex",
  "mag",
  "wil",
  "cun",
  "con",
] as const satisfies readonly Stat[];

export type PresetSeedStat = (typeof PRESET_SEED_STATS)[number];

/** Split a tier seed into the level and base stats understood by the store. */
export function presetSeedStats(
  preset: PresetId,
): Record<PresetSeedStat, number> {
  const { stat } = PRESET_SEEDS[preset];
  return {
    str: stat,
    dex: stat,
    mag: stat,
    wil: stat,
    cun: stat,
    con: stat,
  };
}
