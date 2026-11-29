/**
 * Permanent-actions dialog (T2.10).
 *
 * Contract: `docs/builder-contract.md` §CharacterOp/§Catalog; plan §6.7, §7.7,
 * §7.8. Actions are one-way. Every enabled click awaits `saveDraft` before the
 * document mutation, then emits catalog log text (normalized where legacy copy
 * still names the obsolete "Antimagic Brotherhood") and carrier stats for the
 * Orbs of Command through `onOutput`.
 */

import { useEffect, useId, useState } from "react";

import { Modal } from "../../components/modal";
import type { CharacterDoc, Stat } from "../../lib/types";
import {
  formatCarrierStats,
  getPermanentActionAvailability,
  isPermanentActionVisible,
  PERMANENT_ACTION_GROUPS,
  permanentActionCopy,
  permanentActionEntry,
} from "./eligibility";
import type {
  PermanentAction,
  PermanentActionOutput,
  PermanentActionsCatalog,
  PermanentActionsDialogProps,
} from "./types";
import {
  clampWyrmRollValue,
  DEFAULT_WYRM_ROLL,
  formatWyrmRoll,
  lastWyrmRoll,
  normalizeWyrmRoll,
  WYRM_ROLL_LABELS,
  WYRM_ROLL_MAX,
  WYRM_ROLL_MIN,
  WYRM_ROLL_STATS,
} from "./wyrm-roll";
import "./permanent-actions.css";

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}

function buildOutput(
  action: PermanentAction,
  doc: CharacterDoc,
  catalog: PermanentActionsCatalog,
  roll?: number[],
): PermanentActionOutput {
  const entry = permanentActionEntry(catalog, action);
  const availability = getPermanentActionAvailability(action, doc, catalog);
  return {
    action,
    message: permanentActionCopy(entry?.logLine ?? entry?.name ?? action),
    description: permanentActionCopy(entry?.description ?? ""),
    logLine: entry?.logLine ? permanentActionCopy(entry.logLine) : null,
    itemId: availability.itemId,
    carrierStats: availability.carrierStats,
    ...(roll ? { roll } : {}),
  };
}

function CarrierStatLine({
  action,
  stats,
  variant = "row",
}: {
  action: PermanentAction;
  stats: Partial<Record<Stat, number>>;
  variant?: "row" | "result";
}) {
  const text = formatCarrierStats(stats);
  if (!text) return null;
  return (
    <p
      className="permanent-actions__carrier"
      data-testid={`permanent-action-carrier-${variant === "result" ? "result-" : ""}${action}`}
    >
      Carrier bonus: {text}
    </p>
  );
}

export function PermanentActionsDialog({
  open,
  doc,
  catalog,
  onClose,
  saveDraft,
  onApplyPermanentAction,
  onOutput,
  onSaveError,
}: PermanentActionsDialogProps) {
  const headingId = useId();
  const rollIdPrefix = useId();
  const [pending, setPending] = useState<PermanentAction | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [lastOutput, setLastOutput] = useState<PermanentActionOutput | null>(
    null,
  );
  const [rollValues, setRollValues] = useState<number[]>(
    () => lastWyrmRoll(doc) ?? [...DEFAULT_WYRM_ROLL],
  );

  useEffect(() => {
    const stored = lastWyrmRoll(doc);
    if (stored) setRollValues(stored);
  }, [doc]);

  const handleAction = async (action: PermanentAction) => {
    if (!doc) return;
    const availability = getPermanentActionAvailability(action, doc, catalog);
    if (!availability.enabled || pending !== null) return;

    setSaveError(null);
    setPending(action);

    try {
      await saveDraft?.();
    } catch (error) {
      setSaveError(
        `Draft not saved, so the action was not applied. ${errorMessage(error)}`,
      );
      onSaveError?.(error);
      setPending(null);
      return;
    }

    try {
      const roll =
        action === "wyrm_bile" ? normalizeWyrmRoll(rollValues) : undefined;
      onApplyPermanentAction(action, roll);
      const output = buildOutput(action, doc, catalog, roll);
      setLastOutput(output);
      onOutput?.(output);
    } finally {
      setPending(null);
    }
  };

  const wyrmAvailability = getPermanentActionAvailability(
    "wyrm_bile",
    doc,
    catalog,
  );
  const recordedRoll = lastWyrmRoll(doc);

  return (
    <Modal open={open} title="Permanent actions" onClose={onClose}>
      <section className="permanent-actions" aria-labelledby={headingId}>
        <div className="permanent-actions__warning" role="note">
          <h3 id={headingId} className="permanent-actions__heading">
            One-way changes
          </h3>
          <p>
            These actions cannot be undone in the builder. A draft is saved
            before each action so the character is never left half-changed.
          </p>
        </div>

        {saveError ? (
          <p className="permanent-actions__error" role="alert">
            {saveError}
          </p>
        ) : null}

        <p
          className="permanent-actions__status"
          role="status"
          aria-live="polite"
          data-testid="permanent-actions-status"
        >
          {pending
            ? `Saving draft before ${catalog.permanentActions.find((entry) => entry.id === pending)?.name ?? pending}…`
            : lastOutput
              ? lastOutput.message
              : ""}
        </p>

        {lastOutput ? (
          <div className="permanent-actions__result" data-testid="permanent-action-result">
            <p>{lastOutput.description}</p>
            {lastOutput.roll ? (
              <p>Recorded Wyrm Bile roll: {formatWyrmRoll(lastOutput.roll)}</p>
            ) : null}
            <CarrierStatLine
              action={lastOutput.action}
              stats={lastOutput.carrierStats}
              variant="result"
            />
          </div>
        ) : null}

        {PERMANENT_ACTION_GROUPS.map((group) => {
          const rows = group.actions.flatMap((action) => {
            if (!isPermanentActionVisible(action, doc)) return [];
            const entry = permanentActionEntry(catalog, action);
            if (!entry) return [];
            return [
              {
                action,
                entry,
                availability: getPermanentActionAvailability(
                  action,
                  doc,
                  catalog,
                ),
              },
            ];
          });
          if (rows.length === 0) return null;

          return (
            <section
              key={group.id}
              className="permanent-actions__group"
              aria-labelledby={`${headingId}-${group.id}`}
            >
              <h4
                id={`${headingId}-${group.id}`}
                className="permanent-actions__group-title"
              >
                {group.title}
              </h4>
              <ul className="permanent-actions__list">
                {rows.map(({ action, entry, availability }) => {
                  const descriptionId = `${headingId}-${action}-description`;
                  const reasonId = `${headingId}-${action}-reason`;
                  const disabled = !availability.enabled || pending !== null;
                  return (
                    <li
                      key={action}
                      className="permanent-actions__row"
                      data-testid={`permanent-action-row-${action}`}
                    >
                      <button
                        type="button"
                        className="permanent-actions__button"
                        data-testid={`permanent-action-${action}`}
                        disabled={disabled}
                        aria-describedby={
                          availability.reason
                            ? `${descriptionId} ${reasonId}`
                            : descriptionId
                        }
                        onClick={() => void handleAction(action)}
                      >
                        <span className="permanent-actions__name">
                          {entry.name}
                        </span>
                        <span className="permanent-actions__kind">
                          {entry.kind}
                        </span>
                        {availability.completed ? (
                          <span className="permanent-actions__used">Used</span>
                        ) : null}
                      </button>

                      <p
                        id={descriptionId}
                        className="permanent-actions__description"
                      >
                        {permanentActionCopy(entry.description)}
                      </p>

                      {availability.reason ? (
                        <p
                          id={reasonId}
                          className="permanent-actions__reason"
                          data-testid={`permanent-action-reason-${action}`}
                        >
                          {availability.reason}
                        </p>
                      ) : entry.eligibility ? (
                        <p className="permanent-actions__eligibility">
                          {permanentActionCopy(entry.eligibility)}
                        </p>
                      ) : null}

                      <CarrierStatLine
                        action={action}
                        stats={availability.carrierStats}
                      />

                      {action === "wyrm_bile" ? (
                        <fieldset
                          className="permanent-actions__roll"
                          disabled={!wyrmAvailability.enabled || pending !== null}
                        >
                          <legend>Wyrm Bile roll (each stat, −3 to +6)</legend>
                          <p className="permanent-actions__roll-hint">
                            Enter the six values the game rolled. They are stored
                            in the permanent-action op.
                          </p>
                          <div className="permanent-actions__roll-grid">
                            {WYRM_ROLL_STATS.map((stat, index) => {
                              const inputId = `${rollIdPrefix}-${stat}`;
                              return (
                                <div key={stat} className="permanent-actions__roll-field">
                                  <label htmlFor={inputId}>
                                    {WYRM_ROLL_LABELS[stat]}
                                  </label>
                                  <input
                                    id={inputId}
                                    type="number"
                                    inputMode="numeric"
                                    min={WYRM_ROLL_MIN}
                                    max={WYRM_ROLL_MAX}
                                    step={1}
                                    value={rollValues[index] ?? 0}
                                    onChange={(event) => {
                                      const value = clampWyrmRollValue(
                                        Number(event.currentTarget.value),
                                      );
                                      setRollValues((current) =>
                                        current.map((entryValue, entryIndex) =>
                                          entryIndex === index
                                            ? value
                                            : entryValue,
                                        ),
                                      );
                                    }}
                                  />
                                </div>
                              );
                            })}
                          </div>
                          {recordedRoll ? (
                            <p data-testid="wyrm-recorded-roll">
                              Recorded roll: {formatWyrmRoll(recordedRoll)}
                            </p>
                          ) : null}
                        </fieldset>
                      ) : null}
                    </li>
                  );
                })}
              </ul>
            </section>
          );
        })}
      </section>
    </Modal>
  );
}
