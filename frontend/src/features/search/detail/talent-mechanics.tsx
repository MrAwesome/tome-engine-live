/**
 * Serialized talent mechanics plus the computed effective-level values.
 *
 * Mechanics come from `/talents` and are absent in static preset bundles.
 * `range`, `cooldown`, and `cost` are pre-rendered HTML when `show_points` is
 * set, so they go through the same sanitizer as the description.
 */

import { Fragment } from "react";

import { sanitizeTalentDescription } from "./description";
import {
  countTalentPointMarkers,
  effectiveTalentLevel,
  groupTalentRequirements,
} from "./mechanics";
import { TALENT_POINT_LEVELS, type DetailTalent } from "./types";

export interface TalentMechanicsProps {
  talent: DetailTalent;
  /** Category mastery override; falls back to the talent's own mastery. */
  mastery?: number;
}

function formatLevel(value: number): string {
  return Number.isInteger(value) ? String(value) : value.toFixed(1);
}

function sanitizedHtml(value: string | number | undefined): string | null {
  if (value === undefined) return null;
  const safe = sanitizeTalentDescription(String(value));
  return safe === "" ? null : safe;
}

function hasMultiplePointValues(html: string | null): boolean {
  return html !== null && countTalentPointMarkers(html) > 1;
}

export function TalentMechanics({ talent, mastery }: TalentMechanicsProps) {
  const mechanics = talent.mechanics;
  const range = sanitizedHtml(mechanics?.range);
  const cooldown = sanitizedHtml(mechanics?.cooldown);
  const cost = sanitizedHtml(mechanics?.cost);
  const requirements = mechanics?.require ?? [];
  const requirementLayout = groupTalentRequirements(requirements);
  const hasRequirements =
    requirementLayout.groups.length > 0 ||
    requirementLayout.fallback.length > 0;
  const rawLevel = talent.rawLevel;
  const boldRawLevel =
    typeof rawLevel === "number" &&
    Number.isInteger(rawLevel) &&
    rawLevel >= 1 &&
    rawLevel <= 5
      ? rawLevel
      : null;
  const resolvedMastery = mastery ?? talent.mastery;
  const effectiveMastery =
    typeof resolvedMastery === "number" && Number.isFinite(resolvedMastery)
      ? resolvedMastery
      : null;
  const hasRawLevel = typeof rawLevel === "number";
  const showUnlearn =
    mechanics?.no_unlearn_last === true &&
    typeof rawLevel === "number" &&
    rawLevel > 0;
  const showEffectiveLevels = hasRawLevel && effectiveMastery !== null;
  const mechanicsClassName = [
    "talent-detail__mechanics",
    boldRawLevel === null
      ? null
      : `talent-detail__mechanics--raw-${boldRawLevel}`,
  ]
    .filter(Boolean)
    .join(" ");

  const hasRemainingMechanics =
    Boolean(mechanics?.mode) ||
    range !== null ||
    cooldown !== null ||
    cost !== null ||
    Boolean(mechanics?.use_speed);
  const hasMechanics = hasRemainingMechanics || hasRequirements || showUnlearn;

  if (!hasMechanics && !hasRawLevel && !showEffectiveLevels) return null;

  return (
    <section className={mechanicsClassName} aria-label="Talent mechanics">
      {typeof rawLevel === "number" ? (
        <dl className="talent-detail__mechanic-list">
          <div className="talent-detail__mechanic">
            <dt>Current raw level</dt>
            <dd>{formatLevel(rawLevel)}</dd>
          </div>
        </dl>
      ) : null}

      {hasRequirements ? (
        <div className="talent-detail__requirements">
          <ul aria-label="Requirements">
            {requirementLayout.groups.map((group) => (
              <li key={group.label}>
                {"- "}
                {group.label}{" "}
                {group.values.map((entry, index) => (
                  <Fragment key={entry.rawLevel}>
                    {index > 0 ? ", " : null}
                    {boldRawLevel !== null &&
                    group.values.length > 1 &&
                    entry.rawLevel === boldRawLevel ? (
                      <strong>{entry.value}</strong>
                    ) : (
                      entry.value
                    )}
                  </Fragment>
                ))}
              </li>
            ))}
            {requirementLayout.fallback.map((entry) => (
              <li key={entry.rawLevel}>
                {"- "}
                {entry.text}
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      {showEffectiveLevels && effectiveMastery !== null ? (
        <div
          className="talent-detail__effective-levels"
          role="group"
          aria-label="Effective levels"
        >
          <span className="talent-detail__effective-levels-label">
            Effective talent level:
          </span>
          <span className="talent-detail__effective-level-values">
            {TALENT_POINT_LEVELS.map((level, index) => {
              const current = boldRawLevel !== null && rawLevel === level;
              const effective = effectiveTalentLevel(
                level,
                effectiveMastery,
                talent.adept === true,
              );

              return (
                <Fragment key={level}>
                  {index > 0 ? ", " : null}
                  <span
                    className={
                      current
                        ? "talent-detail__effective-level talent-detail__effective-level--current"
                        : "talent-detail__effective-level"
                    }
                    data-testid={`talent-effective-level-${level}`}
                    data-current={current || undefined}
                  >
                    {current ? (
                      <strong>{formatLevel(effective)}</strong>
                    ) : (
                      formatLevel(effective)
                    )}
                  </span>
                </Fragment>
              );
            })}
          </span>
        </div>
      ) : null}

      {hasRemainingMechanics ? (
        <dl className="talent-detail__mechanic-list">
          {mechanics?.mode ? (
            <div className="talent-detail__mechanic">
              <dt>Mode</dt>
              <dd>{mechanics.mode}</dd>
            </div>
          ) : null}
          {cost !== null ? (
            <div className="talent-detail__mechanic">
              <dt>Cost</dt>
              <dd
                className="talent-detail__mechanic-value"
                data-multi={hasMultiplePointValues(cost) || undefined}
                dangerouslySetInnerHTML={{ __html: cost }}
              />
            </div>
          ) : null}
          {range !== null ? (
            <div className="talent-detail__mechanic">
              <dt>Range</dt>
              <dd
                className="talent-detail__mechanic-value"
                data-multi={hasMultiplePointValues(range) || undefined}
                dangerouslySetInnerHTML={{ __html: range }}
              />
            </div>
          ) : null}
          {cooldown !== null ? (
            <div className="talent-detail__mechanic">
              <dt>Cooldown</dt>
              <dd
                className="talent-detail__mechanic-value"
                data-multi={hasMultiplePointValues(cooldown) || undefined}
                dangerouslySetInnerHTML={{ __html: cooldown }}
              />
            </div>
          ) : null}
          {mechanics?.use_speed ? (
            <div className="talent-detail__mechanic">
              <dt>Usage speed</dt>
              <dd>{mechanics.use_speed}</dd>
            </div>
          ) : null}
        </dl>
      ) : null}

      {showUnlearn ? (
        <p className="talent-detail__unlearn">Normally can't be unlearned.</p>
      ) : null}
    </section>
  );
}
