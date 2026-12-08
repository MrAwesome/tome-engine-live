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
}: TalentTileProps) {
  const domId = safeId(talent.id);
  const addReasonId = `talent-add-reason-${domId}`;
  const removeReasonId = `talent-remove-reason-${domId}`;
  const addReason = talent.addBlockedReason;
  const removeReason =
    talent.protection !== "none" ? talent.protectionMessage : null;
  const coarse = touch;
  const addTestId = coarse
    ? `talent-add-stepper-${talent.id}`
    : `talent-add-${talent.id}`;
  const removeTestId = coarse
    ? `talent-remove-stepper-${talent.id}`
    : `talent-remove-${talent.id}`;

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
      data-state={talent.state}
      data-selected={selected ? "true" : undefined}
      onContextMenu={handleContextMenu}
      onKeyDown={handleTileKeyDown}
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

      <div className="talents-tile__footer">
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

        <span className="talents-tile__steppers">
          <button
            type="button"
            className="talents-tile__step"
            aria-label={`Remove point from ${talent.name}`}
            aria-describedby={removeReason ? removeReasonId : undefined}
            aria-disabled={!talent.canRemove}
            data-testid={removeTestId}
            onClick={() => onRemove(talent)}
            onFocus={() => onFocusSelect(talent)}
          >
            −
          </button>
          <button
            type="button"
            className="talents-tile__step"
            aria-label={`Add point to ${talent.name}`}
            aria-describedby={addReason ? addReasonId : undefined}
            aria-disabled={!talent.canAdd}
            data-testid={addTestId}
            onClick={() => onAdd(talent)}
            onFocus={() => onFocusSelect(talent)}
          >
            +
          </button>
        </span>
      </div>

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
          id={removeReasonId}
          className={`talents-tile__note talents-tile__note--${talent.protection}`}
          data-testid={`talent-protected-${talent.id}`}
        >
          {removeReason}
        </span>
      ) : null}
    </li>
  );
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
}: TalentGridProps) {
  return (
    <ul
      className="talents-grid"
      data-columns="4"
      data-testid={`talents-grid-${category.id}`}
      aria-label={`${category.name} talents`}
    >
      {talents.map((talent) => (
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
        />
      ))}
    </ul>
  );
}
