/**
 * Character chip placeholder.
 *
 * T1.6 has no character store yet, so this only proves the slot is present and
 * links to the Character destination. Later cards replace the body with the
 * name, autosave/dirty state, and a "back to preset" action.
 */

export function CharacterChip() {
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
