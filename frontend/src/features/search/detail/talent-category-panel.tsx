/**
 * Search's category pane.
 *
 * Kept as a thin wrapper over the shared `CategoryDetailPanel` so Search keeps
 * its current props (including `onCopyLink`) while Talents uses the same pane
 * directly. Sorting lives with the shared pane.
 */

import { CategoryDetailPanel } from "./category-detail-panel";
import type { ContextMenuAction } from "./context-menu";
import type { DetailTalent } from "./types";
import "./detail.css";

export { sortCategoryTalents } from "./category-detail-panel";

export interface TalentCategoryPanelProps {
  categoryId: string;
  categoryName: string;
  /** Category type, e.g. "Demented"; shown before the name. */
  categoryType?: string;
  /** Talents already loaded for the category; order does not matter. */
  talents: readonly DetailTalent[];
  /** Currently clicked or deep-linked talent. */
  activeTalentId?: string | null;
  loading?: boolean;
  error?: string | null;
  onCopyLink?: (talentId: string) => void;
}

export function TalentCategoryPanel({
  onCopyLink,
  ...props
}: TalentCategoryPanelProps) {
  const talentActions = onCopyLink
    ? (talent: DetailTalent): ContextMenuAction[] => [
        {
          id: "copy-deep-link",
          label: "Copy Deep Link",
          onSelect: () => onCopyLink(talent.id),
        },
      ]
    : undefined;

  return <CategoryDetailPanel {...props} talentActions={talentActions} />;
}
