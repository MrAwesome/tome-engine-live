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

export interface TalentTileProps {
  talent: TalentView;
  selected: boolean;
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
export function hoverPointerMatches(): boolean {
  if (typeof window === "undefined") return false;
  if (typeof window.matchMedia !== "function") return false;
  return window.matchMedia("(hover: hover)").matches;
}

export function TalentTile({
  talent,
  selected,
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
        aria-label={`Add point to ${talent.name} (${talent.raw} of ${talent.points} points)`}
        aria-describedby={addReason ? addReasonId : undefined}
        aria-disabled={!talent.canAdd}
        data-testid={`talent-tile-${talent.id}`}
        onClick={() => onAdd(talent)}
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

      <span className="talents-tile__steppers">
        <button
          type="button"
          className="talents-tile__step"
          aria-label={`Remove point from ${talent.name}`}
          aria-describedby={removeReason ? removeReasonId : undefined}
          aria-disabled={!talent.canRemove}
          data-testid={`talent-remove-${talent.id}`}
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
          data-testid={`talent-add-${talent.id}`}
          onClick={() => onAdd(talent)}
          onFocus={() => onFocusSelect(talent)}
        >
          +
        </button>
      </span>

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
