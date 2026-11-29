/**
 * Sheet > Attack and Defense (T2.7).
 *
 * Scalar derived fields are renderer inputs, so edits are explicit
 * `set_override`-style values with a visible marker and a reset action. Nested
 * maps (`resists`, `damage_increase`, …) are read-only here: the contract's
 * `overrides.derived` is a flat numeric record and does not define a nested key
 * syntax.
 */

import { useId } from "react";

import type { CharacterDoc, Snapshot } from "../../lib/types";
import {
  ATTACK_FIELDS,
  DEFENSE_FIELDS,
  formatKeyLabel,
  formatSheetNumber,
  numericMap,
  resolvedDerived,
  type DerivedFieldSpec,
} from "./helpers";
import { NumberField } from "./number-field";

export interface DerivedPanelProps {
  doc: CharacterDoc;
  snapshot: Snapshot | null;
  onSetDerivedOverride?: (id: string, value: number) => void;
  onClearDerivedOverride?: (id: string) => void;
}

function DerivedGroup({
  title,
  fields,
  doc,
  snapshot,
  onSetDerivedOverride,
  onClearDerivedOverride,
}: DerivedPanelProps & {
  title: string;
  fields: readonly DerivedFieldSpec[];
}) {
  const headingId = useId();

  return (
    <section className="sheet-section" aria-labelledby={headingId}>
      <header className="sheet-section__header">
        <h3 id={headingId}>{title}</h3>
      </header>
      <div className="sheet-field-grid">
        {fields.map((field) => {
          const { computed, override, value } = resolvedDerived(
            doc,
            snapshot,
            field.id,
          );
          return (
            <NumberField
              key={field.id}
              label={field.label}
              suffix={field.suffix}
              value={value}
              overridden={override !== null}
              computedValue={computed}
              disabled={!snapshot || !onSetDerivedOverride}
              onCommit={(next) => onSetDerivedOverride?.(field.id, next)}
              onReset={
                onClearDerivedOverride
                  ? () => onClearDerivedOverride(field.id)
                  : undefined
              }
            />
          );
        })}
      </div>
    </section>
  );
}

function ValueMap({
  title,
  values,
  suffix,
}: {
  title: string;
  values: Array<{ id: string; value: number }>;
  suffix?: string;
}) {
  const headingId = useId();

  return (
    <section className="sheet-section sheet-section--compact" aria-labelledby={headingId}>
      <header className="sheet-section__header">
        <h3 id={headingId}>{title}</h3>
      </header>
      {values.length === 0 ? (
        <p className="sheet-empty">No snapshot values.</p>
      ) : (
        <dl className="sheet-value-map">
          {values.map((entry) => (
            <div key={entry.id}>
              <dt>{formatKeyLabel(entry.id)}</dt>
              <dd>
                {formatSheetNumber(entry.value)}
                {suffix ?? ""}
              </dd>
            </div>
          ))}
        </dl>
      )}
    </section>
  );
}

export function AttackPanel(props: DerivedPanelProps) {
  const { doc, snapshot, onSetDerivedOverride, onClearDerivedOverride } = props;
  const derived = snapshot?.context.derived;
  const noteId = useId();

  return (
    <div className="sheet-panel-stack">
      {!snapshot ? (
        <p className="sheet-empty">Waiting for a character snapshot.</p>
      ) : null}
      <DerivedGroup
        title="Attack"
        fields={ATTACK_FIELDS}
        doc={doc}
        snapshot={snapshot}
        onSetDerivedOverride={onSetDerivedOverride}
        onClearDerivedOverride={onClearDerivedOverride}
      />
      <p className="sheet-note" id={noteId}>
        Composite damage values are read-only; the contract does not define a
        nested override key for them.
      </p>
      <ValueMap
        title="Damage increase"
        values={numericMap(derived, "damage_increase")}
        suffix="%"
      />
      <ValueMap
        title="Resist penetration"
        values={numericMap(derived, "resist_pen")}
        suffix="%"
      />
    </div>
  );
}

export function DefensePanel(props: DerivedPanelProps) {
  const { doc, snapshot, onSetDerivedOverride, onClearDerivedOverride } = props;
  const derived = snapshot?.context.derived;
  const noteId = useId();

  return (
    <div className="sheet-panel-stack">
      {!snapshot ? (
        <p className="sheet-empty">Waiting for a character snapshot.</p>
      ) : null}
      <DerivedGroup
        title="Defense"
        fields={DEFENSE_FIELDS}
        doc={doc}
        snapshot={snapshot}
        onSetDerivedOverride={onSetDerivedOverride}
        onClearDerivedOverride={onClearDerivedOverride}
      />
      <p className="sheet-note" id={noteId}>
        Composite resistance values are read-only; the contract does not define a
        nested override key for them.
      </p>
      <ValueMap
        title="Elemental resists"
        values={numericMap(derived, "resists")}
        suffix="%"
      />
      <ValueMap
        title="Damage affinity"
        values={numericMap(derived, "damage_affinity")}
        suffix="%"
      />
      <p className="sheet-note">
        Armor hardiness and fatigue use the renderer-derived values. Equipment is
        not modelled on the sheet yet, so some conditional talents still use
        renderer placeholders.
      </p>
      <p className="visually-hidden">
        Current derived defense snapshot context {snapshot?.contextKey ?? "none"}.
      </p>
    </div>
  );
}
