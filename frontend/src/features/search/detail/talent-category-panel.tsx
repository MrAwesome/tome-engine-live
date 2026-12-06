/**
 * Right-hand search pane: every talent in the selected talent's category.
 *
 * Talents render in tier order (tier 1 → 4) so a search result opens its
 * category as a readable codex page rather than a single talent. The active
 * talent (the one clicked or deep-linked) is highlighted and scrolled into view.
 */

import { useEffect, useRef } from "react";

import { TalentIcon } from "../results/results-list";
import { ContextMenu, type ContextMenuAction } from "./context-menu";
import { sanitizeTalentDescription } from "./description";
import type { DetailTalent } from "./types";
import "./detail.css";

export interface TalentCategoryPanelProps {
  categoryId: string;
  categoryName: string;
  /** Talents already loaded for the category; order does not matter. */
  talents: readonly DetailTalent[];
  /** Currently clicked or deep-linked talent. */
  activeTalentId?: string | null;
  loading?: boolean;
  error?: string | null;
  onNavigateCategory?: (categoryId: string) => void;
  onCopyLink?: (talentId: string) => void;
}

/** Stable tier order: lowest tier first; unknown tiers last. */
export function sortCategoryTalents(
  talents: readonly DetailTalent[],
): DetailTalent[] {
  return [...talents].sort(
    (a, b) => (a.tier ?? Number.POSITIVE_INFINITY) - (b.tier ?? Number.POSITIVE_INFINITY),
  );
}

export function TalentCategoryPanel({
  categoryId,
  categoryName,
  talents,
  activeTalentId = null,
  loading = false,
  error = null,
  onNavigateCategory,
  onCopyLink,
}: TalentCategoryPanelProps) {
  const activeRef = useRef<HTMLElement | null>(null);
  const sorted = sortCategoryTalents(talents);

  useEffect(() => {
    activeRef.current?.scrollIntoView?.({ block: "nearest" });
  }, [activeTalentId]);

  return (
    <aside className="talent-detail talent-category" aria-label="Talent category">
      <header className="talent-category__header">
        {onNavigateCategory ? (
          <button
            type="button"
            className="talent-detail__category"
            onClick={() => onNavigateCategory(categoryId)}
          >
            {categoryName}
          </button>
        ) : (
          <span className="talent-category__name">{categoryName}</span>
        )}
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
          const description = talent.description
            ? sanitizeTalentDescription(talent.description)
            : "";
          const actions: ContextMenuAction[] = onCopyLink
            ? [
                {
                  id: "copy-deep-link",
                  label: "Copy Deep Link",
                  onSelect: () => onCopyLink(talent.id),
                },
              ]
            : [];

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
                    <h3 className="talent-detail__title">{talent.name}</h3>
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

              {description ? (
                <div
                  className="talent-detail__description"
                  role="region"
                  aria-label={`${talent.name} description`}
                  dangerouslySetInnerHTML={{ __html: description }}
                />
              ) : (
                <p className="talent-detail__empty-description">
                  No description available.
                </p>
              )}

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
