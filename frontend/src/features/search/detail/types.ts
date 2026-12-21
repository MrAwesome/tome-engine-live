/** Detail-panel contract shared by the Search screen and the panel itself. */

import type { TalentUseMode } from "../../../lib/api";

/** Raw talent levels the renderer emits point variants for. */
export type TalentPointLevel = 1 | 2 | 3 | 4 | 5;

export const TALENT_POINT_LEVELS: readonly TalentPointLevel[] = [1, 2, 3, 4, 5];

/**
 * Optional mechanics serialized by `serialize_talent`. Static preset bundles
 * omit these; callers map them from the `/talents` response when available.
 */
export interface DetailTalentMechanics {
  mode?: TalentUseMode;
  points?: number;
  no_unlearn_last?: boolean;
  /** One description per raw level, e.g. `"Level 1, Willpower 12"`. */
  require?: string[];
  multi_require?: boolean;
  /** Pre-rendered display HTML under `show_points`; sanitize before use. */
  range?: string | number;
  /** Pre-rendered display HTML under `show_points`; sanitize before use. */
  cooldown?: string | number;
  /** Pre-rendered display HTML under `show_points`; sanitize before use. */
  cost?: string;
  use_speed?: string;
}

/** Everything the detail panel needs about one talent. */
export interface DetailTalent {
  id: string;
  name: string;
  categoryId: string;
  categoryName: string;
  /** Sanitized-on-render HTML from a preset bundle or `/talents`. */
  description?: string | null;
  tier?: number;
  points?: number;
  /** Raw talent level for advanced-display bolding; 0 means no points spent. */
  rawLevel?: number;
  /** Category mastery used for advanced-display values. */
  mastery?: number;
  image?: string;
  warnings?: string[];
  mechanics?: DetailTalentMechanics;
  /** True when the render included the Adept bonus. */
  adept?: boolean;
}
