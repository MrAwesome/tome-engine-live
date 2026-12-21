/**
 * Sheet > Attack and Defense (T2.7).
 *
 * Scalar derived fields are renderer inputs, so edits are explicit
 * `set_override`-style values with a visible marker and a reset action. Imported
 * vault values are anchors, not frozen overrides: they move with talent changes
 * and are marked “From vault”. Nested maps (`resists`, `damage_increase`, …)
 * are read-only here but use the same anchor-plus-delta projection.
 */

import { useId } from "react";

import type { CharacterDoc, Snapshot } from "../../lib/types";
import {
  ATTACK_FIELDS,
  DEFENSE_FIELDS,
  formatKeyLabel,
  formatSheetNumber,
  resolvedDerived,
  resolvedDerivedMap,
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
          const { computed, value, source, baseline } = resolvedDerived(
            doc,
            snapshot,
            field.id,
          );
          const fromVault = source === "vault";
          const overridden = source === "manual" || fromVault;
          return (
            <NumberField
              key={field.id}
              label={field.label}
              suffix={field.suffix}
              value={value}
              overridden={overridden}
              overrideLabel={fromVault ? "From vault" : "Override"}
              computedValue={computed}
              hint={
                fromVault
                  ? baseline === null
                    ? "Imported vault value; showing the current engine value until the import baseline is ready."
                    : "Imported vault value, adjusted for later talent and stat changes."
                  : undefined
              }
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
  imported = false,
}: {
  title: string;
  values: Array<{ id: string; value: number }>;
  suffix?: string;
  imported?: boolean;
}) {
  const headingId = useId();

  return (
    <section className="sheet-section sheet-section--compact" aria-labelledby={headingId}>
      <header className="sheet-section__header">
        <h3 id={headingId}>{title}</h3>
        {imported ? (
          <span className="sheet-number__badge">From vault</span>
        ) : null}
      </header>
      {values.length === 0 ? (
        <p className="sheet-empty">Unknown.</p>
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
  const noteId = useId();
  const importedDamage =
    doc.vaultDerived?.anchor.damage_increase !== undefined;
  const importedPen = doc.vaultDerived?.anchor.resist_pen !== undefined;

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
        Damage bonuses follow later talent and stat changes and are read-only
        here.
      </p>
      <ValueMap
        title="Damage increase"
        values={resolvedDerivedMap(doc, snapshot, "damage_increase")}
        suffix="%"
        imported={importedDamage}
      />
      <ValueMap
        title="Resist penetration"
        values={resolvedDerivedMap(doc, snapshot, "resist_pen")}
        suffix="%"
        imported={importedPen}
      />
    </div>
  );
}

export function DefensePanel(props: DerivedPanelProps) {
  const { doc, snapshot, onSetDerivedOverride, onClearDerivedOverride } = props;
  const noteId = useId();
  const importedResists = doc.vaultDerived?.anchor.resists !== undefined;
  const importedAffinity =
    doc.vaultDerived?.anchor.damage_affinity !== undefined;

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
        Resistances follow later talent and stat changes and are read-only here.
      </p>
      <ValueMap
        title="Elemental resists"
        values={resolvedDerivedMap(doc, snapshot, "resists")}
        suffix="%"
        imported={importedResists}
      />
      <ValueMap
        title="Damage affinity"
        values={resolvedDerivedMap(doc, snapshot, "damage_affinity")}
        suffix="%"
        imported={importedAffinity}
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
