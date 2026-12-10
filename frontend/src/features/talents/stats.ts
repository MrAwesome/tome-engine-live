/**
 * Stat rail model for the Talents tab.
 *
 * Contract: `docs/builder-contract.md` §Category advanced controls. Values are
 * read from the snapshot with the same `player.stats` → `doc.base.stats`
 * fallback the sheet uses. This module stays local so the tab does not import
 * another feature.
 */

import type {
  CharacterDoc,
  CharacterOp,
  Snapshot,
  Stat,
} from "../../lib/types";

export type TalentStat = Extract<
  Stat,
  "str" | "dex" | "con" | "mag" | "wil" | "cun"
>;

export type StatDirection = "add" | "remove";

export interface StatDefinition {
  id: TalentStat;
  label: string;
  file: string;
  /** Copied verbatim from ToME's `load.lua` stat definitions. */
  description: string;
}

/** Exact in-game order used by the level-up dialog. */
export const TALENT_STATS: readonly StatDefinition[] = [
  {
    id: "str",
    label: "Strength",
    file: "strength.png",
    description:
      "Strength defines your character's ability to apply physical force. It increases your melee damage, damage done with heavy weapons, your chance to resist physical effects, and carrying capacity.",
  },
  {
    id: "dex",
    label: "Dexterity",
    file: "dexterity.png",
    description:
      "Dexterity defines your character's ability to be agile and alert. It increases your chance to hit, your ability to avoid attacks, and your damage with light or ranged weapons.",
  },
  {
    id: "con",
    label: "Constitution",
    file: "constitution.png",
    description:
      "Constitution defines your character's ability to withstand and resist damage. It increases your maximum life and physical resistance.",
  },
  {
    id: "mag",
    label: "Magic",
    file: "magic.png",
    description:
      "Magic defines your character's ability to manipulate the magical energy of the world. It increases your spell power, and the effect of spells and other magic items.",
  },
  {
    id: "wil",
    label: "Willpower",
    file: "willpower.png",
    description:
      "Willpower defines your character's ability to concentrate. It increases your mana, stamina and PSI capacity, and your chance to resist mental attacks.",
  },
  {
    id: "cun",
    label: "Cunning",
    file: "cunning.png",
    description:
      "Cunning defines your character's ability to learn, think, and react. It allows you to learn many worldly abilities, and increases your mental capabilities and chance of critical hits.",
  },
];

export const STAT_MIN = 1;
export const STAT_MAX = 100;

const STAT_BY_ID = new Map<TalentStat, StatDefinition>(
  TALENT_STATS.map((stat) => [stat.id, stat] as const),
);

export interface StatView extends StatDefinition {
  value: number;
  /** Imported base value, or `null` when the document has no base stat. */
  baseValue: number | null;
  canAdd: boolean;
  canRemove: boolean;
  addReason: string | null;
  removeReason: string | null;
}

export interface StatPlan {
  op: CharacterOp | null;
  value: number;
  reason: string | null;
}

function readNumber(
  source: Record<string, unknown> | undefined,
  key: string,
): number | null {
  const value = source?.[key];
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function readStats(
  source: Record<string, unknown> | undefined,
): Record<string, unknown> | undefined {
  const value = source?.stats;
  return typeof value === "object" && value !== null && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : undefined;
}

/**
 * Format a stat for display without binary floating-point noise. ToME stores
 * some imported stats as genuine fractions (for example `13.5`), so the value
 * is not rounded to an integer. Values that are integral within a tiny epsilon
 * lose their `.0`, and longer fractions collapse only their representation
 * noise (`13.500000000000002` -> `13.5`).
 */
export function formatStatNumber(value: number): string {
  if (!Number.isFinite(value)) return "0";

  const nearestInteger = Math.round(value);
  if (Math.abs(value - nearestInteger) <= 1e-9) {
    return String(nearestInteger);
  }

  return String(Number(value.toPrecision(12)));
}

/** Mirror the sheet's stat precedence without importing across features. */
export function statValue(
  doc: CharacterDoc,
  snapshot: Snapshot | null,
  stat: TalentStat,
): number {
  const fromSnapshot = readNumber(readStats(snapshot?.context.player), stat);
  if (fromSnapshot !== null) return fromSnapshot;

  const fromBase = doc.base.stats[stat];
  if (typeof fromBase === "number" && Number.isFinite(fromBase)) {
    return fromBase;
  }
  return 0;
}

/** Base stat from the document, or `null` when the import did not carry one. */
export function baseStatValue(
  doc: CharacterDoc,
  stat: TalentStat,
): number | null {
  const value = doc.base.stats[stat];
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

export function statDefinition(stat: TalentStat): StatDefinition {
  const definition = STAT_BY_ID.get(stat);
  if (!definition) throw new Error(`Unknown stat: ${stat}`);
  return definition;
}

export function planStatChange(
  doc: CharacterDoc,
  snapshot: Snapshot | null,
  stat: TalentStat,
  direction: StatDirection,
): StatPlan {
  const definition = statDefinition(stat);
  const value = statValue(doc, snapshot, stat);

  if (direction === "add") {
    if (value >= STAT_MAX) {
      return {
        op: null,
        value,
        reason: `${definition.label} is already at its maximum of ${STAT_MAX}.`,
      };
    }
    if ((snapshot?.pools.stats ?? 0) < 1) {
      return {
        op: null,
        value,
        reason: "No stat points left in the pool.",
      };
    }

    const next = Math.min(STAT_MAX, value + 1);
    return {
      op: { op: "set_stat", stat, value: next, field: "stats" },
      value: next,
      reason: null,
    };
  }

  if (value <= STAT_MIN) {
    return {
      op: null,
      value,
      reason: `${definition.label} is already at its minimum of ${STAT_MIN}.`,
    };
  }

  const next = Math.max(STAT_MIN, value - 1);
  return {
    op: { op: "set_stat", stat, value: next, field: "stats" },
    value: next,
    reason: null,
  };
}

export function statViews(
  doc: CharacterDoc,
  snapshot: Snapshot | null,
): StatView[] {
  return TALENT_STATS.map((definition) => {
    const add = planStatChange(doc, snapshot, definition.id, "add");
    const remove = planStatChange(doc, snapshot, definition.id, "remove");
    return {
      ...definition,
      value: statValue(doc, snapshot, definition.id),
      baseValue: baseStatValue(doc, definition.id),
      canAdd: add.op !== null,
      canRemove: remove.op !== null,
      addReason: add.reason,
      removeReason: remove.reason,
    };
  });
}
