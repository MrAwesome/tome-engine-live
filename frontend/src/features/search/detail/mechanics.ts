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

export interface TalentRequirementValue {
  /** Raw talent level this value belongs to. */
  rawLevel: number;
  value: string;
}

export interface TalentRequirementGroup {
  label: string;
  values: TalentRequirementValue[];
}

export interface TalentRequirementFallback {
  rawLevel: number;
  text: string;
}

export interface TalentRequirementLayout {
  groups: TalentRequirementGroup[];
  fallback: TalentRequirementFallback[];
}

const REQUIREMENT_TOKEN = /^(.+?)\s+(-?\d+)$/;

/**
 * Group `serialize_talent`'s per-level requirement strings by label.
 *
 * Requirements arrive as one string per raw level, such as
 * `"Level 8, Willpower 28"`. Grouping turns those into game-style lines
 * (`Level 8, 9, 10…`). If any level contains a token that is not
 * `label + number` (special prose often embeds commas), fall back to the
 * original per-level strings so nothing is dropped.
 */
export function groupTalentRequirements(
  requirements: readonly string[],
): TalentRequirementLayout {
  const parsedLevels: Array<{
    rawLevel: number;
    tokens: Array<{ label: string; value: string }>;
  }> = [];

  const fallbackLayout = (): TalentRequirementLayout => ({
    groups: [],
    fallback: requirements.flatMap((value, rawIndex) =>
      value.trim() === ""
        ? []
        : [{ rawLevel: rawIndex + 1, text: value }],
    ),
  });

  for (const [index, requirement] of requirements.entries()) {
    const text = requirement.trim();
    if (text === "") continue;

    const tokens: Array<{ label: string; value: string }> = [];
    for (const rawToken of text.split(/,\s*/)) {
      const token = rawToken.trim();
      if (token.includes(";") || /[<>]/.test(token)) {
        return fallbackLayout();
      }
      const match = REQUIREMENT_TOKEN.exec(token);
      if (match === null) return fallbackLayout();
      tokens.push({ label: match[1].trim(), value: match[2] });
    }

    parsedLevels.push({ rawLevel: index + 1, tokens });
  }

  const groups = new Map<string, TalentRequirementGroup>();
  for (const level of parsedLevels) {
    for (const token of level.tokens) {
      const group = groups.get(token.label);
      if (group) {
        group.values.push({ rawLevel: level.rawLevel, value: token.value });
      } else {
        groups.set(token.label, {
          label: token.label,
          values: [{ rawLevel: level.rawLevel, value: token.value }],
        });
      }
    }
  }

  return { groups: [...groups.values()], fallback: [] };
}

/** Count pre-rendered point spans; a single value must not be bolded. */
export function countTalentPointMarkers(html: string): number {
  return html.match(/talent-point-[1-5]\b/g)?.length ?? 0;
}
