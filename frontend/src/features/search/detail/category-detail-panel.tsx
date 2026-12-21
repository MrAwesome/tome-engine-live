/**
 * Shared presentational category pane.
 *
 * Search and the Talents tab render the same category content: header
 * (type/name), category description, a mastery summary/control slot, page
 * actions, and every talent in tier order. The pane never imports the Talents
 * model; character-mode controls and deep-link behaviour arrive as slots and
 * callbacks from the page.
 */

import { useEffect, useRef, type ReactNode } from "react";

import { TalentIcon } from "../results/results-list";
import { ContextMenu, type ContextMenuAction } from "./context-menu";
import { sanitizeTalentDescription } from "./description";
import type { DetailTalent } from "./types";
import "./detail.css";

export interface CategoryDetailPanelProps {
  categoryId: string;
  categoryName: string;
  /** Category type, e.g. "Demented"; shown before the name. */
  categoryType?: string;
  /** Raw category description HTML; sanitized before rendering. */
  description?: string | null;
  /** Talents already loaded for the category; order does not matter. */
  talents: readonly DetailTalent[];
  /** Currently clicked or deep-linked talent. */
  activeTalentId?: string | null;
  loading?: boolean;
  error?: string | null;
  /** Visible summary, e.g. `×1.3`. Omit when mastery is unknown. */
  mastery?: number;
  /** Compact character-mode `−` mastery `+` control from the caller. */
  masteryControl?: ReactNode;
  /** Category header detail menu (copy link / cross-page action). */
  categoryActions?: readonly ContextMenuAction[];
  /** Per-talent menu actions; an empty result hides that menu. */
  talentActions?: (talent: DetailTalent) => readonly ContextMenuAction[];
  /** Activate a talent name, e.g. to open it in the detail pane. */
  onSelectTalent?: (talent: DetailTalent) => void;
  /** Reveal and expand this category in the Browse list. */
  onFocusCategory?: () => void;
  className?: string;
}

/** Stable tier order: lowest tier first; unknown tiers last. */
export function sortCategoryTalents(
  talents: readonly DetailTalent[],
): DetailTalent[] {
  return [...talents].sort(
    (a, b) =>
      (a.tier ?? Number.POSITIVE_INFINITY) - (b.tier ?? Number.POSITIVE_INFINITY),
  );
}

function formatMastery(mastery: number): string {
  return Number.isInteger(mastery) ? mastery.toFixed(1) : String(mastery);
}

export function CategoryDetailPanel({
  categoryId,
  categoryName,
  categoryType,
  description,
  talents,
  activeTalentId = null,
  loading = false,
  error = null,
  mastery,
  masteryControl,
  categoryActions,
  talentActions,
  onSelectTalent,
  onFocusCategory,
  className,
}: CategoryDetailPanelProps) {
  const activeRef = useRef<HTMLElement | null>(null);
  const sorted = sortCategoryTalents(talents);
  const heading = categoryType
    ? `${categoryType} / ${categoryName}`
    : categoryName;
  const descriptionHtml = description
    ? sanitizeTalentDescription(description)
    : "";
  const hasCategoryActions = (categoryActions?.length ?? 0) > 0;
  const masteryLabel =
    mastery !== undefined ? `×${formatMastery(mastery)}` : null;

  useEffect(() => {
    const active = activeRef.current;
    if (!active) return;

    // The first talent sits directly under the category header. Scrolling it to
    // the top would hide that header, so show the top of the pane instead.
    const activeIndex = sorted.findIndex(
      (talent) => talent.id === activeTalentId,
    );
    if (activeIndex === 0) {
      const pane = active.closest<HTMLElement>(".search-screen__detail");
      if (pane) {
        pane.scrollTop = 0;
        return;
      }
    }

    active.scrollIntoView?.({ block: "nearest" });
    // The active talent can arrive after this pane's first render (descriptions
    // load asynchronously), so re-run when the talent list first populates.
  }, [activeTalentId, sorted.length]);

  return (
    <aside
      className={[
        "talent-detail",
        "talent-category",
        "category-detail",
        className,
      ]
        .filter(Boolean)
        .join(" ")}
      aria-label="Talent category"
      data-category-id={categoryId}
    >
      <header className="talent-category__header category-detail__header">
        <div className="category-detail__heading">
          <div className="category-detail__heading-main">
            <h2 className="talent-category__count">
              {onFocusCategory ? (
                <button
                  type="button"
                  className="category-detail__category-link"
                  aria-label={`Show ${categoryName} category in the Browse list`}
                  onClick={onFocusCategory}
                >
                  {heading}
                </button>
              ) : (
                heading
              )}
            </h2>
          </div>

          {masteryLabel || masteryControl || hasCategoryActions ? (
            <div className="category-detail__controls">
              {masteryLabel ? (
                <span
                  className="category-detail__mastery"
                  aria-label={`Category mastery ${masteryLabel}`}
                >
                  {masteryLabel}
                </span>
              ) : null}
              {masteryControl ? (
                <span className="category-detail__mastery-control">
                  {masteryControl}
                </span>
              ) : null}
              {hasCategoryActions ? (
                <ContextMenu
                  label={`More actions for ${categoryName} category`}
                  actions={categoryActions ?? []}
                  className="talent-detail__menu"
                />
              ) : null}
            </div>
          ) : null}
        </div>

        {descriptionHtml ? (
          <div
            className="talent-detail__description category-detail__description"
            role="region"
            aria-label={`${categoryName} description`}
            dangerouslySetInnerHTML={{ __html: descriptionHtml }}
          />
        ) : null}
      </header>

      {loading ? (
        <p className="talent-detail__status" role="status">
          Loading description…
        </p>
      ) : error ? (
        <p className="talent-detail__error" role="alert">
          {error}
        </p>
      ) : sorted.length === 0 ? (
        <p className="talent-detail__placeholder">
          No talents available in this category.
        </p>
      ) : (
        sorted.map((talent) => {
          const active = talent.id === activeTalentId;
          const talentDescription = talent.description
            ? sanitizeTalentDescription(talent.description)
            : "";
          const actions = talentActions?.(talent) ?? [];

          return (
            <section
              key={talent.id}
              ref={(node) => {
                if (active) activeRef.current = node;
              }}
              className="talent-category__talent"
              data-active={active || undefined}
              aria-label={talent.name}
            >
              <header className="talent-detail__header">
                <div className="talent-detail__heading">
                  <TalentIcon
                    key={talent.id}
                    className="talent-detail__icon"
                    image={talent.image}
                    name={talent.name}
                  />
                  <div className="talent-detail__heading-text">
                    <p className="talent-detail__eyebrow">
                      {talent.tier !== undefined ? (
                        <span className="talent-detail__tier">
                          tier {talent.tier}
                        </span>
                      ) : null}
                    </p>
                    <h3 className="talent-detail__title">
                      {onSelectTalent ? (
                        <button
                          type="button"
                          className="category-detail__talent-link"
                          onClick={() => onSelectTalent(talent)}
                        >
                          {talent.name}
                        </button>
                      ) : (
                        talent.name
                      )}
                    </h3>
                    <p className="talent-detail__id">{talent.id}</p>
                  </div>
                  {actions.length > 0 ? (
                    <ContextMenu
                      label={`More actions for ${talent.name}`}
                      actions={actions}
                      className="talent-detail__menu"
                    />
                  ) : null}
                </div>
              </header>

              {talentDescription ? (
                <div
                  className="talent-detail__description"
                  role="region"
                  aria-label={`${talent.name} description`}
                  dangerouslySetInnerHTML={{ __html: talentDescription }}
                />
              ) : null}

              {talent.warnings && talent.warnings.length > 0 ? (
                <ul
                  className="talent-detail__warnings"
                  aria-label="Description warnings"
                >
                  {talent.warnings.map((warning) => (
                    <li key={warning}>{warning}</li>
                  ))}
                </ul>
              ) : null}
            </section>
          );
        })
      )}
    </aside>
  );
}
