import type { TalentDescription } from "../../../lib/api";
import type { DetailTalentMechanics } from "./types";

/**
 * Copy the optional serialized mechanics out of a `/talents` response.
 *
 * Static preset bundles do not carry these fields, so callers keep the detail
 * talent unchanged when every field is absent.
 */
export function mechanicsFromDescription(
  talent: TalentDescription,
): DetailTalentMechanics | undefined {
  const mechanics: DetailTalentMechanics = {};

  if (talent.mode) mechanics.mode = talent.mode;
  if (typeof talent.points === "number") mechanics.points = talent.points;
  if (talent.no_unlearn_last === true) mechanics.no_unlearn_last = true;
  if (Array.isArray(talent.require) && talent.require.length > 0) {
    mechanics.require = talent.require;
  }
  if (talent.multi_require === true) mechanics.multi_require = true;
  if (talent.range !== undefined) mechanics.range = talent.range;
  if (talent.cooldown !== undefined) mechanics.cooldown = talent.cooldown;
  if (talent.cost !== undefined) mechanics.cost = talent.cost;
  if (talent.use_speed !== undefined) mechanics.use_speed = talent.use_speed;

  return Object.keys(mechanics).length > 0 ? mechanics : undefined;
}

/** Effective level shown for a raw 1–5 row: `(raw + 1.5 * adept) * mastery`. */
export function effectiveTalentLevel(
  raw: number,
  mastery: number,
  adept = false,
): number {
  return (raw + (adept ? 1.5 : 0)) * mastery;
}
