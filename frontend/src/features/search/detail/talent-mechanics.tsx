/**
 * Serialized talent mechanics plus the computed effective-level rows.
 *
 * Mechanics come from `/talents` and are absent in static preset bundles.
 * `range`, `cooldown`, and `cost` are pre-rendered HTML when `show_points` is
 * set, so they go through the same sanitizer as the description.
 */

import { sanitizeTalentDescription } from "./description";
import { effectiveTalentLevel } from "./mechanics";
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

export function TalentMechanics({ talent, mastery }: TalentMechanicsProps) {
  const mechanics = talent.mechanics;
  const range = sanitizedHtml(mechanics?.range);
  const cooldown = sanitizedHtml(mechanics?.cooldown);
  const cost = sanitizedHtml(mechanics?.cost);
  const requirements = mechanics?.require?.filter(Boolean) ?? [];
  const rawLevel = talent.rawLevel;
  const resolvedMastery = mastery ?? talent.mastery;
  const effectiveMastery =
    typeof resolvedMastery === "number" && Number.isFinite(resolvedMastery)
      ? resolvedMastery
      : null;
  const hasRawLevel = typeof rawLevel === "number";
  const showEffectiveLevels = hasRawLevel && effectiveMastery !== null;

  const hasMechanics =
    Boolean(mechanics?.mode) ||
    range !== null ||
    cooldown !== null ||
    cost !== null ||
    Boolean(mechanics?.use_speed) ||
    requirements.length > 0 ||
    mechanics?.no_unlearn_last === true;

  if (!hasMechanics && !hasRawLevel && !showEffectiveLevels) return null;

  return (
    <section
      className="talent-detail__mechanics"
      aria-label="Talent mechanics"
    >
      {hasMechanics || hasRawLevel ? (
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
              <dd dangerouslySetInnerHTML={{ __html: cost }} />
            </div>
          ) : null}
          {range !== null ? (
            <div className="talent-detail__mechanic">
              <dt>Range</dt>
              <dd dangerouslySetInnerHTML={{ __html: range }} />
            </div>
          ) : null}
          {cooldown !== null ? (
            <div className="talent-detail__mechanic">
              <dt>Cooldown</dt>
              <dd dangerouslySetInnerHTML={{ __html: cooldown }} />
            </div>
          ) : null}
          {mechanics?.use_speed ? (
            <div className="talent-detail__mechanic">
              <dt>Usage speed</dt>
              <dd>{mechanics.use_speed}</dd>
            </div>
          ) : null}
          {typeof rawLevel === "number" ? (
            <div className="talent-detail__mechanic">
              <dt>Current raw level</dt>
              <dd>{formatLevel(rawLevel)}</dd>
            </div>
          ) : null}
        </dl>
      ) : null}

      {requirements.length > 0 ? (
        <div className="talent-detail__requirements">
          <h3 className="talent-detail__mechanics-title">Requirements</h3>
          <ol>
            {requirements.map((requirement, index) => (
              <li key={`${index}-${requirement}`}>{requirement}</li>
            ))}
          </ol>
        </div>
      ) : null}

      {mechanics?.no_unlearn_last ? (
        <p className="talent-detail__unlearn">
          Normally can't be unlearned below level 1.
        </p>
      ) : null}

      {showEffectiveLevels && effectiveMastery !== null ? (
        <div className="talent-detail__effective-levels">
          <h3 className="talent-detail__mechanics-title">Effective levels</h3>
          <ol>
            {TALENT_POINT_LEVELS.map((level) => {
              const current = rawLevel === level;
              const effective = effectiveTalentLevel(
                level,
                effectiveMastery,
                talent.adept === true,
              );

              return (
                <li
                  key={level}
                  className={
                    current
                      ? "talent-detail__effective-level talent-detail__effective-level--current"
                      : "talent-detail__effective-level"
                  }
                  data-testid={`talent-effective-level-${level}`}
                  data-current={current || undefined}
                >
                  <span className="talent-detail__effective-level-raw">
                    Level {level}
                  </span>
                  {current ? (
                    <strong>{formatLevel(effective)}</strong>
                  ) : (
                    <span>{formatLevel(effective)}</span>
                  )}
                </li>
              );
            })}
          </ol>
        </div>
      ) : null}
    </section>
  );
}
