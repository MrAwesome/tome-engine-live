/**
 * Typed props and outputs for the permanent-actions dialog.
 *
 * Contract: `docs/builder-contract.md` §CharacterOp, §Catalog. The dialog never
 * invents document shapes; it consumes the contract `CharacterDoc` and
 * `Catalog` entries directly.
 */

import type { Catalog, CharacterDoc, CharacterOp, Stat } from "../../lib/types";

export type PermanentAction = Extract<
  CharacterOp,
  { op: "permanent_action" }
>["action"];

/** Catalog slices needed by the dialog (the parent may reuse a full catalog). */
export type PermanentActionsCatalog = Pick<
  Catalog,
  "permanentActions" | "permanentItems" | "races" | "categories"
>;

export type CarrierStats = Partial<Record<Stat, number>>;

export interface PermanentActionAvailability {
  action: PermanentAction;
  /** True only when the action can be applied now. */
  enabled: boolean;
  /** Already present in the document; permanent actions never toggle off. */
  completed: boolean;
  /** Human-readable blocker shown inline, or `null` when enabled. */
  reason: string | null;
  /** Carrier stats sourced from catalog `permanentItems` (orbs only). */
  carrierStats: CarrierStats;
  /** Permanent item id for carried actions (orbs only). */
  itemId: string | null;
}

/**
 * Log/toast payload emitted after the document mutation.
 *
 * `message` is the catalog `logLine` when available so the UI can show the
 * exact in-game wording. Consumers can render it as a log entry or toast; the
 * dialog also renders the latest output in a local `role="status"` region.
 */
export interface PermanentActionOutput {
  action: PermanentAction;
  message: string;
  description: string;
  logLine: string | null;
  itemId: string | null;
  carrierStats: CarrierStats;
  roll?: number[];
}

export interface PermanentActionsDialogProps {
  open: boolean;
  doc: CharacterDoc | null;
  catalog: PermanentActionsCatalog;
  onClose: () => void;
  /**
   * Autosave hook. It is awaited before `onApplyPermanentAction` runs; if it
   * rejects, the document is left untouched.
   */
  saveDraft?: () => void | Promise<void>;
  onApplyPermanentAction: (action: PermanentAction, roll?: number[]) => void;
  onOutput?: (output: PermanentActionOutput) => void;
  onSaveError?: (error: unknown) => void;
}
