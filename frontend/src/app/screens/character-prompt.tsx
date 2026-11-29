/** Shared empty-state prompt used by character-only screens. */

export function CharacterPrompt({ tab }: { tab: string }) {
  return (
    <section className="screen" aria-labelledby="screen-title">
      <h1 id="screen-title" className="screen__title">
        {tab}
      </h1>
      <p className="screen__summary">
        This tab needs a character. Create one or import a vault character to
        unlock it.
      </p>
      <p className="screen__prompt">
        <a href="#/character">Start or import a character</a>
      </p>
    </section>
  );
}
