/**
 * Current-character summary in the header.
 *
 * Preset mode has no character, so it keeps the Start link. A materialised
 * character shows its name, level, origin, and unsaved state.
 */

import { useBuilderState } from "../app/builder-state";

export function CharacterChip() {
  const { character } = useBuilderState();
  const doc = character.doc;

  if (!doc) {
    return (
      <div className="character-chip" role="group" aria-label="Current character">
        <span className="character-chip__label">Character</span>
        <span className="character-chip__value">No character</span>
        <a className="character-chip__action" href="#/character">
          Start
        </a>
      </div>
    );
  }

  return (
    <div className="character-chip" role="group" aria-label="Current character">
      <span className="character-chip__label">
        {character.dirty ? "Unsaved" : "Character"}
      </span>
      <span className="character-chip__value">
        {doc.name || "Unnamed"} · level {doc.level}
      </span>
      <a className="character-chip__action" href="#/character">
        Manage
      </a>
    </div>
  );
}
