/**
 * Character operation reducers.
 *
 * Contract: `docs/builder-contract.md` §CharacterOp. The document's `ops` array
 * is the replay authority. `toggles`, `overrides`, and `pools` are UI
 * projections rebuilt from the log, never edited directly.
 *
 * Everything here is pure: callers get a new document and never mutate the old
 * one. That keeps T2.3 (persistence) and T2.6 (create/import) free to decide
 * when to save.
 */

import type { CharacterDoc, CharacterOp } from "../../../lib/types";

export const ADEPT_TALENT = "T_ADEPT";

export type ToggleName = Extract<CharacterOp, { op: "toggle" }>["name"];
export type PermanentAction = Extract<
  CharacterOp,
  { op: "permanent_action" }
>["action"];
export type OverrideTarget = Extract<
  CharacterOp,
  { op: "set_override" }
>["target"];
export type PoolMode = CharacterDoc["pools"]["mode"];

export const DEFAULT_TOGGLES: Readonly<CharacterDoc["toggles"]> = Object.freeze({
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
});

export function emptyOverrides(): CharacterDoc["overrides"] {
  return { derived: {}, effective_levels: {}, mastery: {}, player: {} };
}

export function emptyPools(): CharacterDoc["pools"] {
  return { mode: "computed", manual: {} };
}

export function emptyToggles(): CharacterDoc["toggles"] {
  return { ...DEFAULT_TOGGLES };
}

/**
 * Apply the permanent action to the projected toggle view.
 *
 * Heart is the only ambiguous mapping: the engine stores eaten/corrupted as
 * separate facts, while the UI has one enum. Keep the union when both actions
 * have been logged. The permanent-actions dialog still owns the final wording.
 */
function projectPermanentAction(
  toggles: CharacterDoc["toggles"],
  action: PermanentAction,
): void {
  switch (action) {
    case "antimagic":
      toggles.antimagic = true;
      break;
    case "antimagic_adept":
      toggles.antimagic = true;
      toggles.antimagic_adept = true;
      break;
    case "elixir_focus":
    case "elixir_foundations":
    case "elixir_brawn":
    case "elixir_stoneskin":
    case "elixir_fox":
    case "elixir_avoidance":
    case "elixir_precision":
    case "elixir_mysticism":
    case "elixir_savior":
    case "elixir_mastery":
    case "elixir_explosive_force":
    case "elixir_serendipity":
      toggles[action] = true;
      break;
    case "heart":
      toggles.heart =
        toggles.heart === "corrupted" ? "corrupted_eaten" : "eaten";
      break;
    case "corrupted_heart":
    case "corrupt_heart":
      toggles.heart =
        toggles.heart === "eaten" ? "corrupted_eaten" : "corrupted";
      break;
    default:
      // Wyrm Bile and the four orbs are carried items, not simple toggles.
      break;
  }
}

/**
 * Rebuild every projection from `ops`.
 *
 * Legacy/base imports may contain projection fields, but they are deliberately
 * ignored here: contract §CharacterDoc says `toggles` is not replay authority.
 */
export function projectCharacter(doc: CharacterDoc): CharacterDoc {
  const toggles = emptyToggles();
  const overrides = emptyOverrides();
  let pools = emptyPools();

  for (const op of doc.ops) {
    switch (op.op) {
      case "toggle":
        toggles[op.name] = op.value;
        break;
      case "learn_talent":
        if (op.id === ADEPT_TALENT) toggles.adept = true;
        break;
      case "unlearn_talent":
        if (op.id === ADEPT_TALENT) toggles.adept = false;
        break;
      case "permanent_action":
        projectPermanentAction(toggles, op.action);
        break;
      case "set_override": {
        const target = overrides[op.target];
        if (target) target[op.id] = op.value;
        break;
      }
      case "clear_override": {
        const target = overrides[op.target];
        if (target) delete target[op.id];
        break;
      }
      case "set_pool_mode":
        pools = { mode: op.mode, manual: op.values ? { ...op.values } : {} };
        break;
      default:
        break;
    }
  }

  return { ...doc, toggles, overrides, pools };
}

export interface AppendOpResult {
  doc: CharacterDoc;
  /** Zero-based index of the appended op. Snapshot warnings use this value. */
  index: number;
}

export function appendOp(
  doc: CharacterDoc,
  op: CharacterOp,
  now = new Date().toISOString(),
): AppendOpResult {
  const index = doc.ops.length;
  const next: CharacterDoc = {
    ...doc,
    ops: [...doc.ops, op],
    meta: { ...doc.meta, updatedAt: now },
  };
  return { doc: projectCharacter(next), index };
}

/**
 * Remove the last op and rebuild projections.
 *
 * `floor` protects seed ops, such as the `T_ADEPT` op created when materialising
 * an Adept preset. Store callers pass their seed count; pure callers default to
 * being able to remove every op.
 */
export function undoLastOp(
  doc: CharacterDoc,
  now = new Date().toISOString(),
  floor = 0,
): CharacterDoc {
  if (doc.ops.length <= floor) return doc;
  return projectCharacter({
    ...doc,
    ops: doc.ops.slice(0, -1),
    meta: { ...doc.meta, updatedAt: now },
  });
}

export function appendResetCategory(
  doc: CharacterDoc,
  categoryId: string,
  now = new Date().toISOString(),
): AppendOpResult {
  return appendOp(doc, { op: "reset_category", id: categoryId }, now);
}

export function appendToggle(
  doc: CharacterDoc,
  name: ToggleName,
  value: boolean,
  now = new Date().toISOString(),
): AppendOpResult | null {
  if (doc.toggles[name] === value) return null;
  return appendOp(doc, { op: "toggle", name, value }, now);
}

/**
 * Adept is not a `toggle` op: contract §CharacterDoc requires learn/unlearn of
 * `T_ADEPT` so the snapshot sees the real engine state.
 */
export function appendAdeptToggle(
  doc: CharacterDoc,
  adept: boolean,
  now = new Date().toISOString(),
): AppendOpResult | null {
  if (doc.toggles.adept === adept) return null;
  const op: CharacterOp = adept
    ? { op: "learn_talent", id: ADEPT_TALENT, level: 1 }
    : { op: "unlearn_talent", id: ADEPT_TALENT };
  return appendOp(doc, op, now);
}

export function appendPermanentAction(
  doc: CharacterDoc,
  action: PermanentAction,
  roll?: number[],
  now = new Date().toISOString(),
): AppendOpResult {
  const op: CharacterOp = roll
    ? { op: "permanent_action", action, roll }
    : { op: "permanent_action", action };
  return appendOp(doc, op, now);
}

export function appendSetOverride(
  doc: CharacterDoc,
  target: OverrideTarget,
  id: string,
  value: number,
  now = new Date().toISOString(),
): AppendOpResult {
  return appendOp(doc, { op: "set_override", target, id, value }, now);
}

export function appendClearOverride(
  doc: CharacterDoc,
  target: OverrideTarget,
  id: string,
  now = new Date().toISOString(),
): AppendOpResult {
  return appendOp(doc, { op: "clear_override", target, id }, now);
}

export function appendPoolMode(
  doc: CharacterDoc,
  mode: PoolMode,
  values?: CharacterDoc["pools"]["manual"],
  now = new Date().toISOString(),
): AppendOpResult {
  const op: CharacterOp = values
    ? { op: "set_pool_mode", mode, values }
    : { op: "set_pool_mode", mode };
  return appendOp(doc, op, now);
}
