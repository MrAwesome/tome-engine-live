/**
 * Sheet > Talents (T2.7).
 *
 * Summary only. Editing lives in T2.8; this panel reports the snapshot's known
 * talents/categories and offers a callback to open the dedicated Talents tab.
 */

import { useId } from "react";

import { categoryHref, talentHref } from "../../app/router";
import type { Catalog, Snapshot } from "../../lib/types";
import {
  formatSheetNumber,
  knownCategoryRows,
  knownTalentRows,
} from "./helpers";

export interface TalentsPanelProps {
  catalog?: Catalog | null;
  snapshot: Snapshot | null;
  onOpenTalents?: () => void;
}

function formatMastery(mastery: number): string {
  return `×${formatSheetNumber(mastery)}`;
}

function talentName(catalog: Catalog | null, id: string): string {
  return catalog?.talents.find((talent) => talent.id === id)?.name || id;
}

function categoryName(catalog: Catalog | null, id: string): string {
  return catalog?.categories.find((category) => category.id === id)?.name || id;
}

export function TalentsPanel({
  catalog = null,
  snapshot,
  onOpenTalents,
}: TalentsPanelProps) {
  const headingId = useId();
  const talentHeadingId = useId();
  const categoryHeadingId = useId();
  const talents = knownTalentRows(snapshot);
  const categories = knownCategoryRows(snapshot);

  return (
    <div className="sheet-panel-stack">
      <section className="sheet-section" aria-labelledby={headingId}>
        <header className="sheet-section__header sheet-section__header--row">
          <div>
            <h3 id={headingId}>Talents</h3>
            <p>
              Snapshot summary. Use the Talents tab for point changes, category
              mastery and effective-level overrides.
            </p>
          </div>
          {onOpenTalents ? (
            <button type="button" onClick={onOpenTalents}>
              Open Talents tab
            </button>
          ) : null}
        </header>

        {!snapshot ? (
          <p className="sheet-empty">Waiting for a character snapshot.</p>
        ) : (
          <>
            <dl className="sheet-metrics">
              <div>
                <dt>Known talents</dt>
                <dd>{talents.length}</dd>
              </div>
              <div>
                <dt>Known categories</dt>
                <dd>{categories.length}</dd>
              </div>
              <div>
                <dt>Prodigies known</dt>
                <dd>{snapshot.prodigies.known.length}</dd>
              </div>
              <div>
                <dt>Prodigy points</dt>
                <dd>{snapshot.prodigies.points}</dd>
              </div>
            </dl>
          </>
        )}
      </section>

      <section className="sheet-section" aria-labelledby={talentHeadingId}>
        <header className="sheet-section__header">
          <h3 id={talentHeadingId}>Known talents</h3>
        </header>
        {talents.length === 0 ? (
          <p className="sheet-empty">No talents learned yet.</p>
        ) : (
          <div className="sheet-table-wrap" tabIndex={0}>
            <table className="sheet-table">
              <caption className="visually-hidden">
                Known talents with raw and effective levels
              </caption>
              <thead>
                <tr>
                  <th scope="col">Talent</th>
                  <th scope="col">Raw</th>
                  <th scope="col">Effective</th>
                </tr>
              </thead>
              <tbody>
                {talents.map((talent) => (
                  <tr key={talent.id}>
                    <th scope="row">
                      <a href={talentHref(talent.id)} title={talent.id}>
                        {talentName(catalog, talent.id)}
                      </a>
                    </th>
                    <td>{formatSheetNumber(talent.raw)}</td>
                    <td>
                      {talent.effective === null
                        ? "—"
                        : formatSheetNumber(talent.effective)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="sheet-section" aria-labelledby={categoryHeadingId}>
        <header className="sheet-section__header">
          <h3 id={categoryHeadingId}>Known categories</h3>
        </header>
        {categories.length === 0 ? (
          <p className="sheet-empty">No categories known yet.</p>
        ) : (
          <div className="sheet-table-wrap" tabIndex={0}>
            <table className="sheet-table">
              <caption className="visually-hidden">
                Known talent categories and mastery
              </caption>
              <thead>
                <tr>
                  <th scope="col">Category</th>
                  <th scope="col">Mastery</th>
                </tr>
              </thead>
              <tbody>
                {categories.map((category) => (
                  <tr key={category.id}>
                    <th scope="row">
                      <a href={categoryHref(category.id)} title={category.id}>
                        {categoryName(catalog, category.id)}
                      </a>
                    </th>
                    <td>{formatMastery(category.mastery)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {snapshot ? (
        <section className="sheet-section sheet-section--compact">
          <header className="sheet-section__header">
            <h3>Prodigy slots</h3>
          </header>
          <dl className="sheet-facts">
            <div>
              <dt>Level 25</dt>
              <dd>{snapshot.prodigies.slots.level25 ? "Unlocked" : "Locked"}</dd>
            </div>
            <div>
              <dt>Level 42</dt>
              <dd>{snapshot.prodigies.slots.level42 ? "Unlocked" : "Locked"}</dd>
            </div>
            <div>
              <dt>Christmas</dt>
              <dd>
                {snapshot.prodigies.slots.christmas ? "Extra slot" : "Not active"}
              </dd>
            </div>
            <div>
              <dt>Writhing Ring</dt>
              <dd>
                {snapshot.prodigies.slots.ring
                  ? snapshot.prodigies.ringGranted ?? "Granted"
                  : "Not active"}
              </dd>
            </div>
          </dl>
        </section>
      ) : null}
    </div>
  );
}
