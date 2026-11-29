/**
 * Sheet > General (T2.7).
 *
 * Level, identity, stats, vitals and builder-owned pools. Stats follow plan §7.3:
 * 1–100 hard bound, level soft caps warn without clamping, and `inc_stats` stays
 * behind an advanced disclosure. Pool values remain builder-owned: manual mode
 * replaces the displayed remaining totals only.
 */

import { useId } from "react";

import type { CharacterDoc, Snapshot, Stat } from "../../lib/types";
import {
  POOL_IDS,
  POOL_LABELS,
  STAT_IDS,
  STAT_LABELS,
  bumpedPoolValues,
  computedPoolValue,
  currentPoolValues,
  formatSheetNumber,
  poolValue,
  resourceRows,
  statSoftCapWarning,
  statSoftCaps,
  statValue,
  type PoolId,
} from "./helpers";
import { NumberField } from "./number-field";

export interface GeneralPanelProps {
  doc: CharacterDoc;
  snapshot: Snapshot | null;
  onSetLevel?: (level: number) => void;
  onSetStat?: (
    stat: Stat,
    value: number,
    field: "stats" | "inc_stats",
  ) => void;
  onSetPoolMode?: (
    mode: CharacterDoc["pools"]["mode"],
    values?: CharacterDoc["pools"]["manual"],
  ) => void;
}

function IdentityFacts({ doc }: { doc: CharacterDoc }) {
  const { identity, campaign } = doc;
  const race =
    identity.subrace && identity.subrace !== identity.race
      ? `${identity.subrace} (${identity.race})`
      : identity.race;
  const className =
    identity.subclass && identity.subclass !== identity.class
      ? `${identity.subclass} (${identity.class})`
      : identity.class;

  return (
    <dl className="sheet-facts">
      <div>
        <dt>Race</dt>
        <dd>{race || "—"}</dd>
      </div>
      <div>
        <dt>Class</dt>
        <dd>{className || "—"}</dd>
      </div>
      <div>
        <dt>Sex</dt>
        <dd>{identity.sex}</dd>
      </div>
      <div>
        <dt>Campaign</dt>
        <dd>{campaign.world}</dd>
      </div>
      <div>
        <dt>Difficulty</dt>
        <dd>{campaign.difficulty}</dd>
      </div>
      <div>
        <dt>Permadeath</dt>
        <dd>{campaign.permadeath}</dd>
      </div>
    </dl>
  );
}

function StatsSection({
  doc,
  snapshot,
  onSetStat,
}: {
  doc: CharacterDoc;
  snapshot: Snapshot | null;
  onSetStat: GeneralPanelProps["onSetStat"];
}) {
  const headingId = useId();
  const caps = statSoftCaps(doc.level);
  const warnings = STAT_IDS.flatMap((stat) => {
    const value = statValue(doc, snapshot, stat, "stats");
    const warning = statSoftCapWarning(value, doc.level);
    return warning ? [{ stat, value, warning }] : [];
  });

  return (
    <section className="sheet-section" aria-labelledby={headingId}>
      <header className="sheet-section__header">
        <h3 id={headingId}>Stats</h3>
        <p>
          Hard bound 1–100. Level soft caps are{" "}
          {formatSheetNumber(caps.levelup)} and{" "}
          {formatSheetNumber(caps.scaled)} at level {formatSheetNumber(doc.level)}.
          Values above them are allowed and only warned. Luck defaults to 50.
        </p>
      </header>

      <div className="sheet-field-grid">
        {STAT_IDS.map((stat) => {
          const value = statValue(doc, snapshot, stat, "stats");
          return (
            <NumberField
              key={stat}
              label={STAT_LABELS[stat]}
              value={value}
              min={1}
              max={100}
              integer
              disabled={!onSetStat}
              onCommit={(next) => onSetStat?.(stat, next, "stats")}
            />
          );
        })}
      </div>

      {warnings.length > 0 ? (
        <div className="sheet-warning" role="status">
          <p>Soft-cap warnings:</p>
          <ul>
            {warnings.map(({ stat, value, warning }) => (
              <li key={stat}>
                <strong>{STAT_LABELS[stat]}</strong> is {formatSheetNumber(value)}.{" "}
                {warning}
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      <details className="sheet-details">
        <summary>Advanced: innate stat bonuses (inc_stats)</summary>
        <p className="sheet-details__help">
          `inc_stats` is applied after the 1–100 hard cap. Use it for mods,
          equipment-like sources, or imported innate bonuses; carried orbs also
          add their carrier stats through the snapshot.
        </p>
        <div className="sheet-field-grid">
          {STAT_IDS.map((stat) => (
            <NumberField
              key={stat}
              label={`${STAT_LABELS[stat]} innate bonus`}
              value={statValue(doc, snapshot, stat, "inc_stats")}
              integer
              disabled={!onSetStat}
              onCommit={(next) => onSetStat?.(stat, next, "inc_stats")}
            />
          ))}
        </div>
      </details>
    </section>
  );
}

function VitalsSection({ snapshot }: { snapshot: Snapshot | null }) {
  const headingId = useId();
  const rows = resourceRows(snapshot);
  const life = rows.find((row) => row.id === "life");
  const resources = rows.filter((row) => row.id !== "life");

  return (
    <section className="sheet-section" aria-labelledby={headingId}>
      <header className="sheet-section__header">
        <h3 id={headingId}>Vitals</h3>
        <p>Read-only values from the latest engine snapshot.</p>
      </header>

      {!snapshot ? (
        <p className="sheet-empty">Waiting for a character snapshot.</p>
      ) : (
        <>
          {life ? (
            <div className="sheet-life">
              <div className="sheet-life__heading">
                <h4>Life</h4>
                <span>
                  {formatSheetNumber(life.current)}
                  {life.max !== null ? ` / ${formatSheetNumber(life.max)}` : ""}
                </span>
              </div>
              {life.percentage !== null ? (
                <div
                  className="sheet-bar"
                  role="progressbar"
                  aria-label="Life"
                  aria-valuemin={0}
                  aria-valuemax={life.max ?? undefined}
                  aria-valuenow={life.current}
                >
                  <span
                    className="sheet-bar__fill"
                    style={{ width: `${life.percentage}%` }}
                  />
                </div>
              ) : null}
            </div>
          ) : null}

          <dl className="sheet-resources">
            {resources.map((row) => (
              <div key={row.id}>
                <dt>{row.label}</dt>
                <dd>
                  {formatSheetNumber(row.current)}
                  {row.max !== null
                    ? ` / ${formatSheetNumber(row.max)}`
                    : ""}
                </dd>
              </div>
            ))}
          </dl>
        </>
      )}
    </section>
  );
}

function PoolsSection({
  doc,
  snapshot,
  onSetPoolMode,
}: {
  doc: CharacterDoc;
  snapshot: Snapshot | null;
  onSetPoolMode: GeneralPanelProps["onSetPoolMode"];
}) {
  const headingId = useId();
  const manual = doc.pools.mode === "manual";
  const values = currentPoolValues(snapshot, doc);

  function bump(id: PoolId, delta: number): void {
    onSetPoolMode?.("manual", bumpedPoolValues(snapshot, doc, id, delta));
  }

  return (
    <section className="sheet-section" aria-labelledby={headingId}>
      <header className="sheet-section__header">
        <h3 id={headingId}>Pools</h3>
        <p>
          Builder-owned remaining points. Negative totals are allowed. Manual
          values replace only the displayed totals; computed sources stay in the
          snapshot.
        </p>
      </header>

      <div className="sheet-pool-actions">
        <button
          type="button"
          className="sheet-toggle"
          aria-pressed={manual}
          disabled={!onSetPoolMode}
          onClick={() => {
            if (!onSetPoolMode) return;
            if (manual) {
              onSetPoolMode("computed");
            } else {
              onSetPoolMode("manual", values);
            }
          }}
        >
          Manual values
        </button>
        <button
          type="button"
          disabled={!manual || !onSetPoolMode}
          onClick={() => onSetPoolMode?.("computed")}
        >
          Reset pools to computed
        </button>
        <span className="sheet-pool-actions__status" role="status">
          {manual ? "Showing manual pool totals." : "Showing computed pool totals."}
        </span>
      </div>

      <div className="sheet-pool-list">
        {POOL_IDS.map((id) => {
          const value = poolValue(snapshot, doc, id);
          const computed = computedPoolValue(snapshot, id);
          return (
            <div
              key={id}
              className="sheet-pool"
              data-negative={value < 0 || undefined}
            >
              <NumberField
                label={`${POOL_LABELS[id]} remaining`}
                value={value}
                integer
                disabled={!manual || !onSetPoolMode}
                hint={manual ? `Computed ${formatSheetNumber(computed)}.` : undefined}
                onCommit={(next) =>
                  onSetPoolMode?.("manual", { ...values, [id]: next })
                }
              />
              <div className="sheet-pool__bumps">
                <button
                  type="button"
                  className="sheet-pool__bump"
                  aria-label={`Decrease ${POOL_LABELS[id]} by 1`}
                  disabled={!onSetPoolMode}
                  onClick={() => bump(id, -1)}
                >
                  −
                </button>
                <button
                  type="button"
                  className="sheet-pool__bump"
                  aria-label={`Increase ${POOL_LABELS[id]} by 1`}
                  disabled={!onSetPoolMode}
                  onClick={() => bump(id, 1)}
                >
                  +
                </button>
              </div>
            </div>
          );
        })}
      </div>
    </section>
  );
}

export function GeneralPanel({
  doc,
  snapshot,
  onSetLevel,
  onSetStat,
  onSetPoolMode,
}: GeneralPanelProps) {
  const identityHeadingId = useId();

  return (
    <div className="sheet-panel-stack">
      <section className="sheet-section" aria-labelledby={identityHeadingId}>
        <header className="sheet-section__header">
          <h3 id={identityHeadingId}>Identity</h3>
          <p>Race, class and campaign are set during creation or import.</p>
        </header>
        <div className="sheet-level-row">
          <NumberField
            label="Character level"
            value={doc.level}
            min={1}
            integer
            disabled={!onSetLevel}
            onCommit={(next) => onSetLevel?.(next)}
          />
        </div>
        <IdentityFacts doc={doc} />
      </section>

      <StatsSection doc={doc} snapshot={snapshot} onSetStat={onSetStat} />
      <VitalsSection snapshot={snapshot} />
      <PoolsSection
        doc={doc}
        snapshot={snapshot}
        onSetPoolMode={onSetPoolMode}
      />
    </div>
  );
}
