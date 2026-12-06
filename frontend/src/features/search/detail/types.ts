/** Detail-panel contract shared by the Search screen and the panel itself. */

/** Raw talent levels the renderer emits point variants for. */
export type TalentPointLevel = 1 | 2 | 3 | 4 | 5;

export const TALENT_POINT_LEVELS: readonly TalentPointLevel[] = [1, 2, 3, 4, 5];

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
}
