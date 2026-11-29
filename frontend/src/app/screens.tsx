/** Placeholder screens. Wave 1/2 cards replace these one by one. */

import type { ReactNode } from "react";

function Placeholder({
  title,
  summary,
  next,
  action,
}: {
  title: string;
  summary: string;
  next: string;
  action?: ReactNode;
}) {
  return (
    <section className="screen" aria-labelledby="screen-title">
      <h1 id="screen-title" className="screen__title">
        {title}
      </h1>
      <p className="screen__summary">{summary}</p>
      <p className="screen__next">Planned: {next}</p>
      {action ? <div className="screen__action">{action}</div> : null}
    </section>
  );
}

function CharacterPrompt() {
  return (
    <p className="screen__prompt">
      No character yet. <a href="#/character">Start or import a character</a> to
      unlock this tab.
    </p>
  );
}

export function SearchScreen() {
  return (
    <Placeholder
      title="Search"
      summary="Browse talents and categories, then open a description for the current character."
      next="fuzzy search index and result panel (T1.7, T2.4, T2.5)"
      action={<p className="screen__prompt">Preset mode is usable without a character.</p>}
    />
  );
}

export function CharacterScreen() {
  return (
    <Placeholder
      title="Character"
      summary="Create, import, or pick a character and edit its build."
      next="character store, autosave, create/random/import flows (T2.2, T2.3, T2.6)"
    />
  );
}

export function SheetScreen() {
  return (
    <Placeholder
      title="Sheet"
      summary="Derived stats, resources, saves, and resistances for the current build."
      next="sheet tab rendering from the snapshot (T2.7)"
      action={<CharacterPrompt />}
    />
  );
}

export function TalentsScreen() {
  return (
    <Placeholder
      title="Talents"
      summary="Category and talent planning with points, mastery, and effective levels."
      next="talents tab (T2.8)"
      action={<CharacterPrompt />}
    />
  );
}

export function ProdigiesScreen() {
  return (
    <Placeholder
      title="Prodigies"
      summary="Prodigy choices, granted talents and categories, and permanent actions."
      next="prodigies tab and permanent actions dialog (T2.9, T2.10)"
      action={<CharacterPrompt />}
    />
  );
}

export function NotFoundScreen() {
  return (
    <Placeholder
      title="Not found"
      summary="No screen matches this address."
      next="pick a tab from the navigation"
      action={
        <p className="screen__prompt">
          <a href="#/search">Back to Search</a>
        </p>
      }
    />
  );
}
