/**
 * Stat icon rail for the Talents tab.
 *
 * Contract: `docs/builder-contract.md` §Category advanced controls.
 * Fine pointers: left click adds, right click removes, Enter/Space add,
 * Delete/Backspace remove. Coarse pointers: tap selects the stat detail and the
 * footer `+` adds. Hover previews after the configured delay; keyboard focus
 * selects immediately.
 */

import type { KeyboardEvent, MouseEvent } from "react";

import { staticImageUrl } from "../../lib/assets";
import { hoverPointerMatches } from "./pointer";
import { formatStatNumber, type StatView, type TalentStat } from "./stats";

export interface StatRailProps {
  stats: StatView[];
  selectedStatId: TalentStat | null;
  touch?: boolean;
  onAdd: (stat: TalentStat) => void;
  onRemove: (stat: TalentStat) => void;
  onSelect: (stat: TalentStat) => void;
  onFocusSelect: (stat: TalentStat) => void;
  /** Delayed pointer preview. Falls back to immediate selection when absent. */
  onHoverStart?: (stat: TalentStat) => void;
  onHoverEnd?: () => void;
}

function safeId(value: string): string {
  return value.replace(/[^a-zA-Z0-9_-]+/g, "-");
}

export function StatRail({
  stats,
  selectedStatId,
  touch = false,
  onAdd,
  onRemove,
  onSelect,
  onFocusSelect,
  onHoverStart,
  onHoverEnd,
}: StatRailProps) {
  const handleContextMenu = (event: MouseEvent<HTMLLIElement>) => {
    if (!hoverPointerMatches()) return;
    event.preventDefault();
    const stat = event.currentTarget.dataset.stat as TalentStat | undefined;
    if (stat) onRemove(stat);
  };

  const handleKeyDown = (event: KeyboardEvent<HTMLLIElement>) => {
    if (event.key !== "Delete" && event.key !== "Backspace") return;
    event.preventDefault();
    const stat = event.currentTarget.dataset.stat as TalentStat | undefined;
    if (stat) onRemove(stat);
  };

  return (
    <ul className="talents-stats">
      {stats.map((stat) => {
        const domId = safeId(stat.id);
        const addReasonId = `stat-add-reason-${domId}`;
        const selected = selectedStatId === stat.id;
        const current = formatStatNumber(stat.value);
        const base =
          stat.baseValue === null ? null : formatStatNumber(stat.baseValue);
        const display = base === null ? current : `${current} (${base})`;
        return (
          <li
            key={stat.id}
            className={`talents-stat${selected ? " talents-stat--selected" : ""}`}
            data-stat={stat.id}
            data-testid={`stat-row-${stat.id}`}
            data-selected={selected ? "true" : undefined}
            onContextMenu={handleContextMenu}
            onKeyDown={handleKeyDown}
            onMouseEnter={() =>
              onHoverStart ? onHoverStart(stat.id) : onFocusSelect(stat.id)
            }
            onMouseLeave={onHoverEnd}
          >
            <button
              type="button"
              className="talents-stat__icon-button"
              aria-label={
                touch
                  ? `Show ${stat.label} stat details (currently ${current})`
                  : `Add one to ${stat.label} (currently ${current})`
              }
              aria-describedby={
                !touch && !stat.canAdd && stat.addReason
                  ? addReasonId
                  : undefined
              }
              aria-disabled={!touch && !stat.canAdd}
              data-testid={`stat-tile-${stat.id}`}
              onClick={() => {
                if (touch) {
                  onSelect(stat.id);
                  return;
                }
                onAdd(stat.id);
              }}
              onFocus={() => onFocusSelect(stat.id)}
              onKeyDown={(event) => {
                if (event.key !== "Enter" && event.key !== " ") return;
                event.preventDefault();
                onAdd(stat.id);
              }}
            >
              <span className="talents-stat__icon" aria-hidden="true">
                <img
                  src={staticImageUrl(`/images/stats/${stat.file}`)}
                  alt=""
                  loading="lazy"
                />
              </span>
            </button>
            <span
              className="talents-stat__value"
              data-testid={`stat-value-${stat.id}`}
              title={display}
              aria-hidden="true"
            >
              {display}
            </span>

            {touch ? (
              <button
                type="button"
                className="talents-stat__touch-add"
                aria-label={`Add one to ${stat.label} (currently ${current})`}
                aria-describedby={
                  !stat.canAdd && stat.addReason ? addReasonId : undefined
                }
                aria-disabled={!stat.canAdd}
                data-testid={`stat-add-${stat.id}`}
                onClick={() => onAdd(stat.id)}
                onFocus={() => onFocusSelect(stat.id)}
              >
                <span aria-hidden="true">+</span>
              </button>
            ) : null}

            {!stat.canAdd && stat.addReason ? (
              <span id={addReasonId} className="talents-sr-only">
                {stat.addReason}
              </span>
            ) : null}
          </li>
        );
      })}
    </ul>
  );
}
