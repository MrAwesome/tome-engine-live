/** Permanent-actions feature (T2.10). */

export {
  arcaneKnowledgeCategoryIds,
  carrierStatsForAction,
  formatCarrierStats,
  getPermanentActionAvailability,
  isUndeadCharacter,
  ORB_ACTION_ITEMS,
  PERMANENT_ACTION_GROUPS,
  permanentActionEntry,
} from "./eligibility";
export { PermanentActionsDialog } from "./permanent-actions";
export type {
  CarrierStats,
  PermanentAction,
  PermanentActionAvailability,
  PermanentActionOutput,
  PermanentActionsCatalog,
  PermanentActionsDialogProps,
} from "./types";
export {
  clampWyrmRollValue,
  DEFAULT_WYRM_ROLL,
  formatWyrmRoll,
  lastWyrmRoll,
  normalizeWyrmRoll,
  WYRM_ROLL_LABELS,
  WYRM_ROLL_MAX,
  WYRM_ROLL_MIN,
  WYRM_ROLL_STATS,
  type WyrmRollStat,
} from "./wyrm-roll";
