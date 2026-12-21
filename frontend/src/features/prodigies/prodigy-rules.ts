/**
 * Prodigy slot, cost, and document rules.
 *
 * Contract: `docs/builder-contract.md` §Snapshot (`prodigies`) / §CharacterOp;
 * plan §6.6 and §7.6.
 *
 * The snapshot is the replay authority: when one is present its
 * `prodigies.points` value is shown verbatim. `pools.prodigy` currently counts
 * only the level 25/42 slots (`backend/lua/builder_state.lua` `total_pools`), so
 * the Christmas fake point is added here from `slots.christmas`; the Writhing
 * Ring is a separate slot and never changes the paid total.
 *
 * Everything in this module is pure. The panel emits `CharacterOp`s and lets
 * the app shell append them to the T2.2 store.
 */

import type { CharacterDoc, CharacterOp, Snapshot } from "../../lib/types";

export const ADEPT_PRODIGY = "T_ADEPT";

/** Levels that grant one paid prodigy point each. */
export const PRODIGY_LEVELS = [25, 42] as const;

export type ProdigyMode = "preset" | "character" | "saved";

export interface ProdigySlots {
  level25: boolean;
  level42: boolean;
  christmas: boolean;
  ring: boolean;
}

export interface ProdigySlotSummary extends ProdigySlots {
  /** Level 25 plus level 42. */
  baseCount: number;
  /** Paid slots: base plus the Christmas fake point. */
  paidCount: number;
  /** Paid slots plus the independent Writhing Ring slot. */
  totalCount: number;
}

export function summariseSlots(slots: ProdigySlots): ProdigySlotSummary {
  const baseCount = (slots.level25 ? 1 : 0) + (slots.level42 ? 1 : 0);
  const paidCount = baseCount + (slots.christmas ? 1 : 0);
  return {
    ...slots,
    baseCount,
    paidCount,
    totalCount: paidCount + (slots.ring ? 1 : 0),
  };
}

export function slotsForLevel(
  level: number,
  christmas: boolean,
  ring: boolean,
): ProdigySlotSummary {
  return summariseSlots({
    level25: level >= PRODIGY_LEVELS[0],
    level42: level >= PRODIGY_LEVELS[1],
    christmas,
    ring,
  });
}

export function isAdeptProdigy(id: string): boolean {
  return id === ADEPT_PRODIGY;
}

/**
 * Adept spends one point like any other prodigy in character mode. Preset mode
 * uses the cached Adept bundle instead, so it charges nothing (plan §7.6).
 */
export function prodigyCost(prodigyId: string, mode: ProdigyMode): number {
  return mode === "preset" && isAdeptProdigy(prodigyId) ? 0 : 1;
}

export function prodigyCostLabel(prodigyId: string, mode: ProdigyMode): string {
  const cost = prodigyCost(prodigyId, mode);
  if (cost === 0) return "Preset bundle";
  return cost === 1 ? "1 prodigy point" : `${cost} prodigy points`;
}

/**
 * Badge text for a prodigy row. The ordinary one-point cost is implied by the
 * tab, so it renders no badge; ring slots and preset bundles still need one.
 */
export function prodigyCostBadge(
  prodigyId: string,
  mode: ProdigyMode,
): string | null {
  const cost = prodigyCost(prodigyId, mode);
  if (cost === 1) return null;
  return cost === 0 ? "Preset bundle" : `${cost} prodigy points`;
}

/**
 * Prodigies are ordinary talents under `uber/*`. Adept is deliberately not a
 * `toggle` op: contract §CharacterDoc requires `learn_talent`/`unlearn_talent`
 * for `T_ADEPT`, which is exactly what the generic prodigy ops produce.
 */
export function learnProdigyOp(id: string): CharacterOp {
  return { op: "learn_talent", id, level: 1 };
}

export function forgetProdigyOp(id: string): CharacterOp {
  return { op: "unlearn_talent", id };
}

export interface ProdigyView {
  slots: ProdigySlotSummary;
  /** Unspent paid points. */
  remaining: number;
  /** True when `remaining` came from a snapshot rather than a local estimate. */
  fromSnapshot: boolean;
  /** Learned prodigies paid for by level/Christmas slots. */
  known: string[];
  /** Prodigy occupying the Writhing Ring slot, when known. */
  ringGranted: string | null;
  /** Ring enabled and not yet occupied. */
  ringSlotFree: boolean;
  /** A learn is possible; point-pool estimates never block the action. */
  canLearn: boolean;
}

function viewFromSnapshot(prodigies: Snapshot["prodigies"]): ProdigyView {
  const slots = summariseSlots(prodigies.slots);
  const ringGranted = prodigies.ringGranted ?? null;
  const known = prodigies.known
    .filter((id) => id !== ringGranted)
    .slice()
    .sort();
  // `points` already accounts for level-slot spends; Christmas is the fake
  // point the engine pool does not add yet. Keep the value signed so a plan
  // that overspends shows how far it has gone negative.
  const remaining = prodigies.points + (slots.christmas ? 1 : 0);
  const ringSlotFree = slots.ring && ringGranted === null;

  return {
    slots,
    remaining,
    fromSnapshot: true,
    known,
    ringGranted,
    ringSlotFree,
    canLearn: true,
  };
}

/**
 * Learned prodigy ids from a character document: base talents followed by the
 * op log. `prodigyIds` is the catalog's prodigy id set; without it base talents
 * cannot be told apart from ordinary talents.
 */
export function knownProdigiesFromDoc(
  doc: CharacterDoc,
  prodigyIds: ReadonlySet<string>,
): string[] {
  const known = new Set<string>();

  for (const [id, level] of Object.entries(doc.base.talents)) {
    if (level > 0 && prodigyIds.has(id)) known.add(id);
  }

  for (const op of doc.ops) {
    if (op.op === "learn_talent") {
      if (prodigyIds.has(op.id)) known.add(op.id);
    } else if (op.op === "unlearn_talent") {
      known.delete(op.id);
    } else if (op.op === "set_talent") {
      if (op.raw > 0) {
        if (prodigyIds.has(op.id)) known.add(op.id);
      } else {
        known.delete(op.id);
      }
    }
  }

  return Array.from(known).sort();
}

function viewFromDoc(
  doc: CharacterDoc,
  prodigyIds: ReadonlySet<string> | undefined,
): ProdigyView {
  const slots = slotsForLevel(
    doc.level,
    doc.toggles.christmas,
    doc.toggles.writhing_ring,
  );
  const known = prodigyIds ? knownProdigiesFromDoc(doc, prodigyIds) : [];
  const remaining = slots.paidCount - known.length;
  const overpaid = Math.max(0, known.length - slots.paidCount);

  return {
    slots,
    remaining,
    fromSnapshot: false,
    known,
    ringGranted: null,
    ringSlotFree: slots.ring && overpaid === 0,
    canLearn: true,
  };
}

export interface ProdigyViewInput {
  snapshot?: Snapshot | null;
  doc?: CharacterDoc | null;
  /** Catalog prodigy ids, used to replay base talents in the local estimate. */
  prodigyIds?: ReadonlySet<string>;
}

/**
 * Snapshot-authoritative prodigy view, else a local estimate from the document
 * (plan §7.6: imports derive from level and known prodigies, assuming zero
 * unspent). Returns null when there is nothing to show.
 */
export function prodigyView({
  snapshot,
  doc,
  prodigyIds,
}: ProdigyViewInput): ProdigyView | null {
  if (snapshot) return viewFromSnapshot(snapshot.prodigies);
  if (doc) return viewFromDoc(doc, prodigyIds);
  return null;
}

const MARKUP = /#\{?[A-Za-z_]+\}?#/g;

/** Strip engine colour/style markup so descriptions read as plain text. */
export function plainProdigyText(description: string): string {
  return description
    .replace(MARKUP, "")
    .replace(/[ \t]+\n/g, "\n")
    .trim();
}
