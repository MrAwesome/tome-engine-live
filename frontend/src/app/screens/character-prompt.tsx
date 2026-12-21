/** Shared empty-state prompt used by character-only screens. */

export function CharacterPrompt() {
  return (
    <section className="screen">
      <p className="screen__prompt">
        <a href="#/character">Start or import a character</a>
      </p>
    </section>
  );
}
