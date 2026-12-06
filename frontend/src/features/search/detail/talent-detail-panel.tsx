/**
 * Detail panel for a search result.
 *
 * Hover previews are delayed by `hoverDelayMs` (plan §6.2). While the pointer
 * is over the panel the preview freezes: pending timers are cancelled and new
 * hover targets are ignored, so reading a description never gets interrupted by
 * the pointer travelling from a result row into the panel. Leaving the panel
 * unfreezes it. A click or keyboard selection changes `talent` and wins over
 * any preview. Touch stays tap-only because previews are driven by
 * mouse/focus events, never by touch movement.
 */

import { useEffect, useState } from "react";

import { TalentIcon } from "../results/results-list";
import { ContextMenu, type ContextMenuAction } from "./context-menu";
import { sanitizeTalentDescription, talentPointVariants } from "./description";
import {
  TALENT_POINT_LEVELS,
  type DetailTalent,
  type TalentPointLevel,
} from "./types";
import "./detail.css";

export { talentImageUrl } from "../results/results-list";

export const DEFAULT_HOVER_DELAY_MS = 180;

const DEFAULT_COMMON_MASTERIES: readonly number[] = [1.0];

export interface TalentDetailPanelProps {
  /** Committed selection (click, keyboard, deep link). */
  talent: DetailTalent | null;
  /** Latest hover/focus target from the result list; delays before display. */
  hoveredTalent?: DetailTalent | null;
  hoverDelayMs?: number;
  commonMasteries?: readonly number[];
  mastery?: number;
  onMasteryChange?: (mastery: number) => void;
  rawLevel?: number;
  onRawLevelChange?: (level: TalentPointLevel) => void;
  effectiveLevel?: number;
  loading?: boolean;
  error?: string | null;
  onNavigateCategory?: (categoryId: string) => void;
  onCopyLink?: (talentId: string) => void;
}

function formatMastery(value: number): string {
  return Number.isInteger(value) ? value.toFixed(1) : String(value);
}

function formatLevel(value: number): string {
  return Number.isInteger(value) ? String(value) : value.toFixed(1);
}

export function TalentDetailPanel({
  talent,
  hoveredTalent = null,
  hoverDelayMs = DEFAULT_HOVER_DELAY_MS,
  commonMasteries = DEFAULT_COMMON_MASTERIES,
  mastery,
  onMasteryChange,
  rawLevel,
  onRawLevelChange,
  effectiveLevel,
  loading = false,
  error = null,
  onNavigateCategory,
  onCopyLink,
}: TalentDetailPanelProps) {
  const [preview, setPreview] = useState<DetailTalent | null>(null);
  const [frozen, setFrozen] = useState(false);

  // A committed selection replaces whatever was being previewed.
  useEffect(() => {
    setPreview(null);
  }, [talent?.id]);

  useEffect(() => {
    if (!hoveredTalent || frozen) return undefined;
    if (hoveredTalent.id === talent?.id) return undefined;

    const timer = window.setTimeout(() => {
      setPreview(hoveredTalent);
    }, Math.max(0, hoverDelayMs));

    return () => window.clearTimeout(timer);
  }, [hoveredTalent, frozen, hoverDelayMs, talent?.id]);

  const displayed = preview ?? talent;
  const safeDescription = displayed?.description
    ? sanitizeTalentDescription(displayed.description)
    : "";
  const pointVariants = talentPointVariants(safeDescription);
  const activeMastery = mastery ?? commonMasteries[0] ?? 1.0;
  const displayRawLevel = displayed?.rawLevel;
  const activeRawLevel =
    typeof displayRawLevel === "number" &&
    Number.isInteger(displayRawLevel) &&
    displayRawLevel >= 1 &&
    displayRawLevel <= 5
      ? displayRawLevel
      : null;
  const descriptionClassName = [
    "talent-detail__description",
    activeRawLevel ? `talent-detail__description--raw-${activeRawLevel}` : null,
  ]
    .filter(Boolean)
    .join(" ");

  const statusNode = loading ? (
    <p className="talent-detail__status" role="status">
      Loading description…
    </p>
  ) : null;
  const errorNode = error ? (
    <p className="talent-detail__error" role="alert">
      {error}
    </p>
  ) : null;

  const actions: ContextMenuAction[] = [];
  if (displayed) {
    for (const value of commonMasteries) {
      actions.push({
        id: `mastery-${value}`,
        label: `Mastery ${formatMastery(value)}`,
        kind: "radio",
        checked: Math.abs(value - activeMastery) < 1e-9,
        onSelect: () => onMasteryChange?.(value),
        disabled: !onMasteryChange,
      });
    }
    if (onRawLevelChange) {
      for (const level of TALENT_POINT_LEVELS) {
        actions.push({
          id: `level-${level}`,
          label: `Talent level ${level}`,
          kind: "radio",
          checked: rawLevel === level,
          onSelect: () => onRawLevelChange(level),
        });
      }
    }
    if (onCopyLink) {
      actions.push({
        id: "copy-deep-link",
        label: "Copy Deep Link",
        onSelect: () => onCopyLink(displayed.id),
      });
    }
  }

  return (
    <aside
      className="talent-detail"
      aria-label="Talent detail"
      onMouseEnter={() => setFrozen(true)}
      onMouseLeave={() => setFrozen(false)}
    >
      {displayed ? (
        <>
          <header className="talent-detail__header">
            <div className="talent-detail__heading">
              <TalentIcon
                key={displayed.id}
                className="talent-detail__icon"
                image={displayed.image}
                name={displayed.name}
              />
              <div className="talent-detail__heading-text">
                <p className="talent-detail__eyebrow">
                  {onNavigateCategory ? (
                    <button
                      type="button"
                      className="talent-detail__category"
                      onClick={() => onNavigateCategory(displayed.categoryId)}
                    >
                      {displayed.categoryName}
                    </button>
                  ) : (
                    <span>{displayed.categoryName}</span>
                  )}
                  {displayed.tier !== undefined ? (
                    <span className="talent-detail__tier">
                      {" "}
                      · tier {displayed.tier}
                    </span>
                  ) : null}
                </p>
                <h2 className="talent-detail__title">{displayed.name}</h2>
                <p className="talent-detail__id">{displayed.id}</p>
              </div>
              <ContextMenu
                label={`More actions for ${displayed.name}`}
                actions={actions}
                className="talent-detail__menu"
              />
            </div>
          </header>

          {effectiveLevel !== undefined ? (
            <p className="talent-detail__effective">
              Effective level {formatLevel(effectiveLevel)}
            </p>
          ) : null}

          {statusNode}

          {errorNode}

          {!loading && !error ? (
            safeDescription ? (
              <div
                className={descriptionClassName}
                role="region"
                aria-label="Talent description"
                dangerouslySetInnerHTML={{ __html: safeDescription }}
              />
            ) : (
              <p className="talent-detail__empty-description">
                No description available.
              </p>
            )
          ) : null}

          {pointVariants.length > 0 ? (
            <ul
              className="talent-detail__point-legend"
              aria-label="Rendered talent levels"
            >
              {pointVariants.map((level) => (
                <li
                  key={level}
                  className={`talent-detail__point talent-detail__point--${level}`}
                >
                  {level}
                </li>
              ))}
            </ul>
          ) : null}

          {displayed.warnings && displayed.warnings.length > 0 ? (
            <ul
              className="talent-detail__warnings"
              aria-label="Description warnings"
            >
              {displayed.warnings.map((warning) => (
                <li key={warning}>{warning}</li>
              ))}
            </ul>
          ) : null}
        </>
      ) : errorNode ? (
        errorNode
      ) : statusNode ? (
        statusNode
      ) : (
        <p className="talent-detail__placeholder">
          Hover or focus a talent to preview it.
        </p>
      )}
    </aside>
  );
}
