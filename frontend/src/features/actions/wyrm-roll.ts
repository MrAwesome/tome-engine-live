/**
 * Wyrm Bile roll input helpers.
 *
 * Contract/plan §7.8: the six `rng.range(-3, 6)` changes must be stored in the
 * `permanent_action` op so replay is deterministic.
 */

import type { CharacterDoc, Stat } from "../../lib/types";

export const WYRM_ROLL_STATS = [
  "str",
  "dex",
  "mag",
  "wil",
  "cun",
  "con",
] as const satisfies readonly Stat[];

export type WyrmRollStat = (typeof WYRM_ROLL_STATS)[number];

export const WYRM_ROLL_LABELS: Record<WyrmRollStat, string> = {
  str: "Strength",
  dex: "Dexterity",
  mag: "Magic",
  wil: "Willpower",
  cun: "Cunning",
  con: "Constitution",
};

export const WYRM_ROLL_MIN = -3;
export const WYRM_ROLL_MAX = 6;
export const DEFAULT_WYRM_ROLL: readonly number[] = Object.freeze([
  0, 0, 0, 0, 0, 0,
]);

export function clampWyrmRollValue(value: number): number {
  if (!Number.isFinite(value)) return 0;
  return Math.min(WYRM_ROLL_MAX, Math.max(WYRM_ROLL_MIN, Math.trunc(value)));
}

export function normalizeWyrmRoll(values: readonly number[]): number[] {
  return WYRM_ROLL_STATS.map((_, index) =>
    clampWyrmRollValue(values[index] ?? 0),
  );
}

/** Last stored Wyrm Bile roll in the op log, if any. */
export function lastWyrmRoll(doc: CharacterDoc | null): number[] | null {
  if (!doc) return null;
  for (let index = doc.ops.length - 1; index >= 0; index -= 1) {
    const op = doc.ops[index];
    if (
      op.op === "permanent_action" &&
      op.action === "wyrm_bile" &&
      op.roll
    ) {
      return normalizeWyrmRoll(op.roll);
    }
  }
  return null;
}

export function formatWyrmRoll(roll: readonly number[]): string {
  return roll
    .map((value) => (value > 0 ? `+${value}` : String(value)))
    .join(", ");
}
