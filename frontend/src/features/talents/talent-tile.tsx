/**
 * Grid tile for one talent in the Talents tab.
 *
 * Contract: `docs/builder-contract.md` §Category advanced controls.
 * Pointer: left click adds, right click removes (fine pointers only), the name
 * opens the detail panel. Keyboard: focus selects, Enter/Space add,
 * Delete/Backspace remove. Blocked actions expose a nearby reason and announce
 * it through the tab's live region.
 */

import type { KeyboardEvent, MouseEvent } from "react";

import type { CategoryView, TalentView } from "./model";
import {
  coarsePointerMatches,
  hoverPointerMatches,
} from "./pointer";

export { hoverPointerMatches } from "./pointer";

export interface TalentTileProps {
  talent: TalentView;
  selected: boolean;
  touch?: boolean;
  iconUrl?: (image: string) => string;
  onAdd: (talent: TalentView) => void;
  onRemove: (talent: TalentView) => void;
  onSelect: (talent: TalentView) => void;
  onFocusSelect: (talent: TalentView) => void;
  /** Delayed pointer preview. Falls back to immediate selection when absent. */
  onHoverStart?: (talent: TalentView) => void;
  onHoverEnd?: () => void;
}

export interface TalentGridProps {
  category: CategoryView;
  talents: TalentView[];
  selectedTalentId: string | null;
  touch?: boolean;
  iconUrl?: (image: string) => string;
  onAdd: (talent: TalentView) => void;
  onRemove: (talent: TalentView) => void;
  onSelect: (talent: TalentView) => void;
  onFocusSelect: (talent: TalentView) => void;
  onHoverStart?: (talent: TalentView) => void;
  onHoverEnd?: () => void;
  /** Delay already applied by the caller-managed hover callbacks. */
  hoverDelayMs?: number;
}

function safeId(value: string): string {
  return value.replace(/[^a-zA-Z0-9_-]+/g, "-");
}

/**
 * `contextmenu` removal is a fine-pointer affordance. Touch long-press must
 * never refund a point, so the caller only sees the event when the device
 * reports hover support.
 */
export function TalentTile({
  talent,
  selected,
  touch = false,
  iconUrl,
  onAdd,
  onRemove,
  onSelect,
  onFocusSelect,
  onHoverStart,
  onHoverEnd,
}: TalentTileProps) {
  const domId = safeId(talent.id);
  const addReasonId = `talent-add-reason-${domId}`;
  const addReason = talent.addBlockedReason;
  const removeReason =
    talent.protection !== "none" ? talent.protectionMessage : null;
  const coarse = touch;
  // Maxed is a learned state, not a warning. The planner still exposes
  // `maxed`; the tile keeps that logic out of the visual language.
  const visualState = talent.state === "maxed" ? "learned" : talent.state;
  const learned = talent.raw > 0;

  const handleContextMenu = (event: MouseEvent<HTMLLIElement>) => {
    if (!hoverPointerMatches()) return;
    event.preventDefault();
    onRemove(talent);
  };

  const handleTileKeyDown = (event: KeyboardEvent<HTMLLIElement>) => {
    if (event.key !== "Delete" && event.key !== "Backspace") return;
    event.preventDefault();
    onRemove(talent);
  };

  const handleIconClick = () => {
    if (coarsePointerMatches()) {
      onSelect(talent);
      return;
    }
    onAdd(talent);
  };

  const handleTouchAdd = () => {
    onAdd(talent);
  };

  return (
    <li
      className={`talents-tile${selected ? " talents-tile--selected" : ""}`}
      data-testid={`talents-talent-${talent.id}`}
      data-state={visualState}
      data-learned={learned ? "true" : undefined}
      data-protected={talent.protection === "protected" ? "true" : undefined}
      data-selected={selected ? "true" : undefined}
      onContextMenu={handleContextMenu}
      onKeyDown={handleTileKeyDown}
      onMouseEnter={() =>
        onHoverStart ? onHoverStart(talent) : onFocusSelect(talent)
      }
      onMouseLeave={onHoverEnd}
    >
      <button
        type="button"
        className="talents-tile__icon-button"
        aria-label={
          coarse
            ? `Show ${talent.name} details; press Enter or Space to add a point (${talent.raw} of ${talent.points})`
            : `Add point to ${talent.name} (${talent.raw} of ${talent.points} points)`
        }
        aria-describedby={!coarse && addReason ? addReasonId : undefined}
        aria-disabled={!coarse && !talent.canAdd}
        data-testid={`talent-tile-${talent.id}`}
        onClick={handleIconClick}
        onFocus={() => onFocusSelect(talent)}
        onKeyDown={(event) => {
          if (event.key !== "Enter" && event.key !== " ") return;
          event.preventDefault();
          onAdd(talent);
        }}
      >
        <span className="talents-tile__icon" aria-hidden="true">
          {talent.image && iconUrl ? (
            <img src={iconUrl(talent.image)} alt="" loading="lazy" />
          ) : (
            talent.name.charAt(0).toUpperCase()
          )}
        </span>
        <span className="talents-tile__points" aria-hidden="true">
          {talent.raw}/{talent.points}
        </span>
      </button>

      <button
        type="button"
        className="talents-tile__name"
        aria-label={`Show ${talent.name} details`}
        title={talent.name}
        onClick={() => onSelect(talent)}
        onFocus={() => onFocusSelect(talent)}
      >
        {talent.name}
      </button>

      {coarse ? (
        <button
          type="button"
          className="talents-tile__touch-add"
          aria-label={`Add point to ${talent.name} (${talent.raw} of ${talent.points} points)`}
          aria-describedby={addReason ? addReasonId : undefined}
          aria-disabled={!talent.canAdd}
          data-testid={`talent-add-${talent.id}`}
          onClick={handleTouchAdd}
          onFocus={() => onFocusSelect(talent)}
        >
          <span aria-hidden="true">+</span>
        </button>
      ) : null}

      {addReason ? (
        <span
          id={addReasonId}
          className="talents-sr-only"
          data-testid={`talent-blocked-${talent.id}`}
        >
          {addReason}
        </span>
      ) : null}
      {removeReason ? (
        <span
          className={`talents-tile__note talents-tile__note--${talent.protection}`}
          data-testid={`talent-protected-${talent.id}`}
        >
          {removeReason}
        </span>
      ) : null}
    </li>
  );
}

/**
 * Fill the rest of the current row when a talent ends its row. The game's
 * `TalentTrees` renderer uses the same four-column layout and starts the next
 * talent in column 1 after `levelup_screen_break_line`.
 */
function withRowBreaks(talents: TalentView[]): Array<TalentView | null> {
  const cells: Array<TalentView | null> = [];

  talents.forEach((talent, index) => {
    cells.push(talent);
    if (!talent.breakLine || index === talents.length - 1) return;
    const column = cells.length % 4;
    for (let filler = column; filler > 0 && filler < 4; filler += 1) {
      cells.push(null);
    }
  });

  return cells;
}

export function TalentGrid({
  category,
  talents,
  selectedTalentId,
  touch = false,
  iconUrl,
  onAdd,
  onRemove,
  onSelect,
  onFocusSelect,
  onHoverStart,
  onHoverEnd,
}: TalentGridProps) {
  return (
    <ul
      className="talents-grid"
      data-columns="4"
      data-testid={`talents-grid-${category.id}`}
      aria-label={`${category.name} talents`}
    >
      {withRowBreaks(talents).map((talent, index) =>
        talent ? (
          <TalentTile
            key={talent.id}
            talent={talent}
            selected={selectedTalentId === talent.id}
            touch={touch}
            iconUrl={iconUrl}
            onAdd={onAdd}
            onRemove={onRemove}
            onSelect={onSelect}
            onFocusSelect={onFocusSelect}
            onHoverStart={onHoverStart}
            onHoverEnd={onHoverEnd}
          />
        ) : (
          <li
            key={`row-break-${index}`}
            className="talents-grid__spacer"
            aria-hidden="true"
          />
        ),
      )}
    </ul>
  );
}
