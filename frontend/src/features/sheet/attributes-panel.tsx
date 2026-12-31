/**
 * Sheet > Attributes.
 *
 * Raw actor attributes (life, regeneration, speeds, vision, stealth) are
 * editable through the `player` override layer. Values are read from the
 * snapshot and overridden by `doc.overrides.player` until reset. Speeds and
 * healing modifiers display as percentages while the engine stores
 * multipliers.
 */

import { useId, type ReactNode } from "react";

import type { CharacterDoc, Snapshot } from "../../lib/types";
import {
  effectiveLifeRegen,
  formatSheetNumber,
  resolvedPlayerAttribute,
  type AttributeFieldSpec,
} from "./helpers";
import { NumberField } from "./number-field";

export interface AttributesPanelProps {
  doc: CharacterDoc;
  snapshot: Snapshot | null;
  onSetPlayerOverride?: (id: string, value: number) => void;
  onClearPlayerOverride?: (id: string) => void;
}

export const LIFE_ATTRIBUTE_FIELDS: readonly AttributeFieldSpec[] = [
  { id: "life", label: "Current life", min: 0, integer: true },
  { id: "max_life", label: "Max life", min: 1, integer: true },
  {
    id: "life_regen",
    label: "Life regen",
    fallback: 0.25,
    step: 0.05,
    hint: "HP restored per turn before the healing modifier.",
  },
  {
    id: "healing_factor",
    label: "Healing modifier",
    scale: 100,
    suffix: "%",
    fallback: 1,
    min: 0,
    step: 1,
  },
  {
    id: "healing_factor_max",
    label: "Healing modifier cap",
    scale: 100,
    suffix: "%",
    fallback: 2.5,
    min: 0,
    step: 1,
  },
];

export const SPEED_ATTRIBUTE_FIELDS: readonly AttributeFieldSpec[] = [
  { id: "global_speed", label: "Global speed", scale: 100, suffix: "%", fallback: 1, min: 0, step: 1 },
  { id: "movement_speed", label: "Movement speed", scale: 100, suffix: "%", fallback: 1, min: 0, step: 1 },
  { id: "combat_physspeed", label: "Attack speed", scale: 100, suffix: "%", fallback: 1, min: 0, step: 1 },
  { id: "combat_spellspeed", label: "Spell speed", scale: 100, suffix: "%", fallback: 1, min: 0, step: 1 },
  { id: "combat_mindspeed", label: "Mind speed", scale: 100, suffix: "%", fallback: 1, min: 0, step: 1 },
];

export const VISION_ATTRIBUTE_FIELDS: readonly AttributeFieldSpec[] = [
  { id: "lite", label: "Light radius", fallback: 0, integer: true },
  { id: "sight", label: "Vision range", fallback: 10, integer: true, min: 0 },
  { id: "infravision", label: "Infravision", fallback: 0, integer: true, min: 0 },
  { id: "stealth", label: "Stealth", fallback: 0 },
  { id: "invisible", label: "Invisibility", fallback: 0 },
  {
    id: "see_stealth",
    label: "See stealth bonus",
    fallback: 0,
    hint: "Raw bonus; the displayed total also includes level and Cunning.",
  },
  { id: "see_invisible", label: "See invisible bonus", fallback: 0 },
  { id: "esp_range", label: "Telepathy range", fallback: 10, integer: true, min: 0 },
];

export const RESOURCE_REGEN_FIELDS: readonly AttributeFieldSpec[] = [
  { id: "mana_regen", label: "Mana regen", fallback: 0.5, step: 0.05 },
  { id: "stamina_regen", label: "Stamina regen", fallback: 0.3, step: 0.05 },
  { id: "psi_regen", label: "Psi regen", fallback: 0.2, step: 0.05 },
  { id: "equilibrium_regen", label: "Equilibrium regen", fallback: 0, step: 0.05 },
  { id: "vim_regen", label: "Vim regen", fallback: 0, step: 0.05 },
  { id: "positive_regen", label: "Positive regen", fallback: 0.5, step: 0.05 },
  { id: "negative_regen", label: "Negative regen", fallback: 0.5, step: 0.05 },
  { id: "hate_regen", label: "Hate regen", fallback: 0, step: 0.05 },
  { id: "paradox_regen", label: "Paradox regen", fallback: 0, step: 0.05 },
  { id: "soul_regen", label: "Souls regen", fallback: 0, step: 0.05 },
  { id: "steam_regen", label: "Steam regen", fallback: 0, step: 0.05 },
  { id: "insanity_regen", label: "Insanity regen", fallback: -0.6, step: 0.05 },
  { id: "air_regen", label: "Air regen", fallback: 3, step: 0.05 },
];

function AttributeFields({
  fields,
  doc,
  snapshot,
  onSetPlayerOverride,
  onClearPlayerOverride,
}: AttributesPanelProps & { fields: readonly AttributeFieldSpec[] }) {
  return (
    <div className="sheet-field-grid">
      {fields.map((field) => {
        const { value, source } = resolvedPlayerAttribute(
          doc,
          snapshot,
          field.id,
          field.fallback,
        );
        const overridden = source === "manual";
        const displayValue =
          value === null
            ? null
            : field.scale
              ? value * field.scale
              : value;
        const hint = overridden
          ? "Manual value; reset to use the engine value."
          : field.hint;

        return (
          <NumberField
            key={field.id}
            label={field.label}
            suffix={field.suffix}
            value={displayValue}
            min={field.min}
            max={field.max}
            integer={field.integer}
            step={field.step}
            overridden={overridden}
            overrideLabel="Override"
            hint={hint}
            disabled={!snapshot || !onSetPlayerOverride}
            onCommit={(next) =>
              onSetPlayerOverride?.(
                field.id,
                field.scale ? next / field.scale : next,
              )
            }
            onReset={
              onClearPlayerOverride
                ? () => onClearPlayerOverride(field.id)
                : undefined
            }
          />
        );
      })}
    </div>
  );
}

function AttributeSection({
  title,
  fields,
  note,
  ...props
}: AttributesPanelProps & {
  title: string;
  fields: readonly AttributeFieldSpec[];
  note?: ReactNode;
}) {
  const headingId = useId();

  return (
    <section className="sheet-section" aria-labelledby={headingId}>
      <header className="sheet-section__header">
        <h3 id={headingId}>{title}</h3>
      </header>
      <AttributeFields fields={fields} {...props} />
      {note ? <p className="sheet-note">{note}</p> : null}
    </section>
  );
}

export function AttributesPanel(props: AttributesPanelProps) {
  const { doc, snapshot } = props;
  const effectiveRegen = effectiveLifeRegen(doc, snapshot);

  return (
    <div className="sheet-panel-stack">
      {!snapshot ? (
        <p className="sheet-empty">Waiting for a character snapshot.</p>
      ) : null}

      <AttributeSection
        title="Life and healing"
        fields={LIFE_ATTRIBUTE_FIELDS}
        note={
          effectiveRegen === null
            ? "Effective life regen is unknown until the snapshot is available."
            : `Effective life regen with healing modifier: ${formatSheetNumber(effectiveRegen)} HP/turn.`
        }
        {...props}
      />

      <AttributeSection
        title="Speeds"
        fields={SPEED_ATTRIBUTE_FIELDS}
        {...props}
      />

      <AttributeSection
        title="Vision and stealth"
        fields={VISION_ATTRIBUTE_FIELDS}
        {...props}
      />

      <details className="sheet-details">
        <summary>Resource regeneration</summary>
        <p className="sheet-details__help">
          Per-turn recovery for the other resources. These are raw actor
          attributes; some effects can still modify them in play.
        </p>
        <AttributeFields fields={RESOURCE_REGEN_FIELDS} {...props} />
      </details>
    </div>
  );
}
