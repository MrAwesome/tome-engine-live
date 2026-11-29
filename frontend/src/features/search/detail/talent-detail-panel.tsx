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

import { sanitizeTalentDescription, talentPointVariants } from "./description";
import {
  TALENT_POINT_LEVELS,
  type DetailTalent,
  type TalentPointLevel,
} from "./types";
import "./detail.css";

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
                <span className="talent-detail__tier"> · tier {displayed.tier}</span>
              ) : null}
            </p>
            <h2 className="talent-detail__title">{displayed.name}</h2>
            <p className="talent-detail__id">{displayed.id}</p>
          </header>

          {commonMasteries.length > 0 ? (
            <div
              className="talent-detail__mastery"
              role="group"
              aria-label="Category mastery"
            >
              <span className="talent-detail__field-label">Mastery</span>
              {commonMasteries.map((value) => (
                <button
                  key={value}
                  type="button"
                  className="talent-detail__mastery-button"
                  aria-label={`Mastery ${formatMastery(value)}`}
                  aria-pressed={
                    Math.abs(value - activeMastery) < 1e-9 ? "true" : "false"
                  }
                  disabled={!onMasteryChange}
                  onClick={() => onMasteryChange?.(value)}
                >
                  {formatMastery(value)}
                </button>
              ))}
            </div>
          ) : null}

          {onRawLevelChange ? (
            <div
              className="talent-detail__levels"
              role="group"
              aria-label="Talent level"
            >
              <span className="talent-detail__field-label">Talent points</span>
              {TALENT_POINT_LEVELS.map((level) => (
                <button
                  key={level}
                  type="button"
                  className={`talent-detail__level-button talent-detail__level-button--${level}`}
                  aria-label={`Talent level ${level}`}
                  aria-pressed={rawLevel === level ? "true" : "false"}
                  onClick={() => onRawLevelChange(level)}
                >
                  {level}
                </button>
              ))}
            </div>
          ) : null}

          {effectiveLevel !== undefined ? (
            <p className="talent-detail__effective">
              Effective level {formatLevel(effectiveLevel)}
            </p>
          ) : null}

          {loading ? (
            <p className="talent-detail__status" role="status">
              Loading description…
            </p>
          ) : null}

          {error ? (
            <p className="talent-detail__error" role="alert">
              {error}
            </p>
          ) : null}

          {!loading && !error ? (
            safeDescription ? (
              <div
                className="talent-detail__description"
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

          {onCopyLink ? (
            <button
              type="button"
              className="talent-detail__copy"
              onClick={() => onCopyLink(displayed.id)}
            >
              Copy deep link
            </button>
          ) : null}
        </>
      ) : (
        <p className="talent-detail__placeholder">
          Hover or focus a talent to preview it.
        </p>
      )}
    </aside>
  );
}
