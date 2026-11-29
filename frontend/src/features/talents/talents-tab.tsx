/**
 * Talents tab: desktop four-panel editor with a mobile stepper.
 *
 * Contract: `docs/builder-contract.md` §Snapshot/§Catalog; plan §6.5, §7.4.
 * The component is controlled: `doc` and `snapshot` come from the character
 * shell, and every edit is reported as one `CharacterOp` through `onOp`.
 * Snapshot data is never mutated locally, so a parent that appends the op and
 * refetches immediately sees the new point totals.
 */

import { useEffect, useId, useMemo, useState } from "react";

import { postTalent } from "../../lib/api";
import type {
  CharacterDoc,
  CharacterOp,
  Catalog,
  Snapshot,
  SourceKind,
} from "../../lib/types";
import {
  TalentDetailPanel,
  type DetailTalent,
  type TalentPointLevel,
} from "../search/detail";
import {
  buildTalentBoard,
  exactMasteryOp,
  formatMastery,
  nextMastery,
  planTalentPoint,
  resetCategoryOp,
  sourceLabel,
  splitCategories,
  trainMasteryOp,
  visibleTalents,
  type CategoryView,
  type TalentView,
} from "./model";
import "./talents.css";

export type TalentStep = "pools" | "class" | "generic" | "detail";

const STEPS: Array<{ id: TalentStep; label: string }> = [
  { id: "pools", label: "Stats & pools" },
  { id: "class", label: "Class" },
  { id: "generic", label: "Generic" },
  { id: "detail", label: "Details" },
];

export interface TalentsTabProps {
  catalog: Catalog;
  snapshot: Snapshot;
  doc: CharacterDoc;
  onOp: (op: CharacterOp) => void;
  /** Maps a catalog `image` file name to a URL. Falls back to an initial tile. */
  iconUrl?: (image: string) => string;
  initialStep?: TalentStep;
}

interface CategoryActions {
  onTrain: (category: CategoryView) => void;
  onReset: (category: CategoryView) => void;
  onExact: (categoryId: string, mastery: number) => void;
  onAdd: (talent: TalentView) => void;
  onRemove: (talent: TalentView) => void;
  onSelect: (talent: TalentView) => void;
}

function safeId(value: string): string {
  return value.replace(/[^a-zA-Z0-9_-]+/g, "-");
}

function formatLevel(value: number): string {
  return Number.isInteger(value) ? String(value) : value.toFixed(2);
}

function uniqueKinds(kinds: SourceKind[]): SourceKind[] {
  const seen = new Set<SourceKind>();
  const result: SourceKind[] = [];
  for (const kind of kinds) {
    if (seen.has(kind)) continue;
    seen.add(kind);
    result.push(kind);
  }
  return result;
}

function SourceBadges({
  kinds,
  optionalSource,
}: {
  kinds: SourceKind[];
  optionalSource?: SourceKind;
}) {
  const all = uniqueKinds(
    optionalSource ? [...kinds, optionalSource] : kinds,
  );
  if (all.length === 0) return null;

  return (
    <span className="talents-badges">
      {all.map((kind) => (
        <span
          key={kind}
          className={`talents-badge${
            kind.startsWith("optional-") ? " talents-badge--optional" : ""
          }`}
        >
          {sourceLabel(kind)}
        </span>
      ))}
    </span>
  );
}

function TalentIcon({
  talent,
  iconUrl,
}: {
  talent: TalentView;
  iconUrl?: (image: string) => string;
}) {
  return (
    <span className="talents-talent__icon" aria-hidden="true">
      {talent.image && iconUrl ? (
        <img src={iconUrl(talent.image)} alt="" loading="lazy" />
      ) : (
        talent.name.charAt(0).toUpperCase()
      )}
    </span>
  );
}

function MasteryEditor({
  category,
  onExact,
}: {
  category: CategoryView;
  onExact: (categoryId: string, mastery: number) => void;
}) {
  const inputId = useId();
  const [value, setValue] = useState(() => String(category.mastery));

  useEffect(() => {
    setValue(String(category.mastery));
  }, [category.mastery]);

  return (
    <details className="talents-mastery">
      <summary>Exact mastery (non-canonical)</summary>
      <form
        className="talents-mastery__form"
        onSubmit={(event) => {
          event.preventDefault();
          const parsed = Number(value);
          if (Number.isFinite(parsed)) onExact(category.id, parsed);
        }}
      >
        <label htmlFor={inputId}>Mastery</label>
        <input
          id={inputId}
          type="number"
          min={0}
          max={5}
          step={0.05}
          value={value}
          onChange={(event) => setValue(event.target.value)}
        />
        <button type="submit" className="talents-button">
          Apply mastery
        </button>
      </form>
      <p className="talents-mastery__note">
        Values other than a single +0.2 purchase are advanced and may not match
        the game&apos;s own category training.
      </p>
    </details>
  );
}

function CategoryCard({
  category,
  actions,
  selectedTalentId,
  iconUrl,
}: {
  category: CategoryView;
  actions: CategoryActions;
  selectedTalentId: string | null;
  iconUrl?: (image: string) => string;
}) {
  const talents = visibleTalents(category);
  const hiddenCount = category.talents.length - talents.length;
  const next = nextMastery(category.mastery, category.defaultMastery);
  const optional = category.optional;

  return (
    <article
      className="talents-category"
      data-testid={`talents-category-${category.id}`}
    >
      <header className="talents-category__header">
        <div className="talents-category__heading">
          <h3 className="talents-category__name">{category.name}</h3>
          <SourceBadges
            kinds={category.sourceKinds}
            optionalSource={optional?.source}
          />
          <span
            className="talents-category__mastery-value"
            aria-label={`Mastery ${category.mastery}`}
          >
            {formatMastery(category.mastery)}
          </span>
        </div>
        {category.description ? (
          <p className="talents-category__description">{category.description}</p>
        ) : null}
        {optional ? (
          <p className="talents-category__optional">
            {sourceLabel(optional.source)}
            {optional.campaigns.length > 0
              ? ` · ${optional.campaigns.join(", ")}`
              : ""}
            {optional.eligibility ? ` · ${optional.eligibility}` : ""}
          </p>
        ) : null}
      </header>

      <div className="talents-category__actions">
        {category.canTrainMastery ? (
          <button
            type="button"
            className="talents-button"
            aria-label={`Train ${category.name} mastery by 0.2`}
            data-testid={`talents-mastery-${category.id}`}
            onClick={() => actions.onTrain(category)}
          >
            Mastery +0.2
          </button>
        ) : next === null && category.known ? (
          <span className="talents-category__hint">
            Mastery purchase used
          </span>
        ) : null}
        {category.canReset ? (
          <button
            type="button"
            className="talents-button"
            aria-label={`Reset ${category.name} category`}
            data-testid={`talents-reset-${category.id}`}
            onClick={() => actions.onReset(category)}
          >
            Reset category
          </button>
        ) : null}
      </div>

      {talents.length === 0 ? (
        <p className="talents-category__empty">No talents available.</p>
      ) : (
        <ul className="talents-list" aria-label={`${category.name} talents`}>
          {talents.map((talent) => {
            const noteId = `talent-note-list-${safeId(talent.id)}`;
            const isSelected = selectedTalentId === talent.id;
            return (
              <li
                key={talent.id}
                className={`talents-talent${isSelected ? " talents-talent--selected" : ""}`}
                data-testid={`talents-talent-${talent.id}`}
                onContextMenu={(event) => {
                  event.preventDefault();
                  if (talent.canRemove) actions.onRemove(talent);
                }}
              >
                <TalentIcon talent={talent} iconUrl={iconUrl} />
                <button
                  type="button"
                  className="talents-talent__name"
                  aria-label={`Show ${talent.name} details`}
                  onClick={() => actions.onSelect(talent)}
                >
                  {talent.name}
                </button>
                <span
                  className="talents-talent__level"
                  aria-label={`${talent.raw} of ${talent.points} points`}
                >
                  {talent.raw}/{talent.points}
                </span>
                {talent.effective !== undefined ? (
                  <span
                    className="talents-talent__effective"
                    aria-label={`Effective level ${formatLevel(talent.effective)}`}
                  >
                    eff {formatLevel(talent.effective)}
                  </span>
                ) : null}
                <span className="talents-talent__steppers">
                  <button
                    type="button"
                    className="talents-step"
                    aria-label={`Remove point from ${talent.name}`}
                    aria-describedby={
                      talent.protectionMessage ? noteId : undefined
                    }
                    data-testid={`talent-remove-${talent.id}`}
                    disabled={!talent.canRemove}
                    onClick={() => actions.onRemove(talent)}
                  >
                    −
                  </button>
                  <button
                    type="button"
                    className="talents-step"
                    aria-label={`Add point to ${talent.name}`}
                    data-testid={`talent-add-${talent.id}`}
                    disabled={!talent.canAdd}
                    onClick={() => actions.onAdd(talent)}
                  >
                    +
                  </button>
                </span>
                {talent.protectionMessage ? (
                  <span
                    id={noteId}
                    className={`talents-talent__note talents-talent__note--${talent.protection}`}
                    data-testid={`talent-protected-${talent.id}`}
                  >
                    {talent.protectionMessage}
                  </span>
                ) : null}
              </li>
            );
          })}
        </ul>
      )}
      {hiddenCount > 0 ? (
        <p className="talents-category__hint">
          {hiddenCount} hidden talent{hiddenCount === 1 ? "" : "s"} not shown.
        </p>
      ) : null}
      <MasteryEditor category={category} onExact={actions.onExact} />
    </article>
  );
}

function CategoryGroup({
  title,
  categories,
  empty,
  actions,
  selectedTalentId,
  iconUrl,
}: {
  title: string;
  categories: CategoryView[];
  empty: string;
  actions: CategoryActions;
  selectedTalentId: string | null;
  iconUrl?: (image: string) => string;
}) {
  return (
    <section className="talents-group" aria-label={title}>
      <h3 className="talents-group__title">
        {title}
        <span className="talents-group__count">{categories.length}</span>
      </h3>
      {categories.length === 0 ? (
        <p className="talents-group__empty">{empty}</p>
      ) : (
        <div className="talents-group__cards">
          {categories.map((category) => (
            <CategoryCard
              key={category.id}
              category={category}
              actions={actions}
              selectedTalentId={selectedTalentId}
              iconUrl={iconUrl}
            />
          ))}
        </div>
      )}
    </section>
  );
}

function PoolPanel({
  board,
  doc,
}: {
  board: ReturnType<typeof buildTalentBoard>;
  doc: CharacterDoc;
}) {
  return (
    <div className="talents-pools">
      <h3 className="talents-panel__title">Stats &amp; pools</h3>
      <p className="talents-pools__summary">
        Level {doc.level} · {doc.identity.race} {doc.identity.class}
      </p>
      <dl className="talents-pools__list">
        {board.pools.map((pool) => (
          <div className="talents-pools__row" key={pool.key}>
            <dt>{pool.label}</dt>
            <dd>{pool.value}</dd>
          </div>
        ))}
      </dl>
      {board.manualApplied ? (
        <p className="talents-pools__manual" role="status">
          Manual pool values are applied to the displayed totals.
        </p>
      ) : null}
      <details className="talents-pools__sources">
        <summary>Pool sources</summary>
        <dl className="talents-pools__list">
          {Object.entries(board.poolSources).map(([key, value]) => (
            <div className="talents-pools__row" key={key}>
              <dt>{key}</dt>
              <dd>{value}</dd>
            </div>
          ))}
        </dl>
      </details>
    </div>
  );
}

export function TalentsTab({
  catalog,
  snapshot,
  doc,
  onOp,
  iconUrl,
  initialStep = "class",
}: TalentsTabProps) {
  const board = useMemo(
    () => buildTalentBoard(catalog, snapshot, doc),
    [catalog, snapshot, doc],
  );
  const groups = useMemo(() => splitCategories(board), [board]);
  const [step, setStep] = useState<TalentStep>(initialStep);
  const [selectedTalentId, setSelectedTalentId] = useState<string | null>(() => {
    const first = Object.keys(snapshot.known.talents)[0];
    return first && board.talentById[first] ? first : null;
  });
  const [description, setDescription] = useState<string | null>(null);
  const [descriptionWarnings, setDescriptionWarnings] = useState<string[]>([]);
  const [descriptionError, setDescriptionError] = useState<string | null>(null);
  const [descriptionLoading, setDescriptionLoading] = useState(false);

  const selectedTalent = selectedTalentId
    ? board.talentById[selectedTalentId]
    : undefined;
  const selectedCategory = selectedTalent
    ? board.categoryById[selectedTalent.categoryId]
    : undefined;

  useEffect(() => {
    if (step !== "detail" || !selectedTalent) return undefined;

    let cancelled = false;
    setDescriptionLoading(true);
    setDescriptionError(null);
    setDescription(null);
    setDescriptionWarnings([]);

    postTalent(selectedTalent.id, {
      player: snapshot.context.player,
      derived: snapshot.context.derived,
      mastery: selectedCategory?.mastery,
      raw_level: selectedTalent.raw,
      effective_level: selectedTalent.effective,
    })
      .then((response) => {
        if (cancelled) return;
        setDescription(response.description);
        setDescriptionWarnings(response.warnings ?? []);
      })
      .catch((error: unknown) => {
        if (cancelled) return;
        setDescriptionError(
          error instanceof Error
            ? error.message
            : "Could not load the description.",
        );
      })
      .finally(() => {
        if (!cancelled) setDescriptionLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [step, selectedTalent, selectedCategory?.mastery, snapshot.context]);

  const selectTalent = (talentId: string) => {
    setSelectedTalentId(talentId);
    if (board.talentById[talentId]) setStep("detail");
  };

  const actions: CategoryActions = {
    onTrain: (category) => {
      const op = trainMasteryOp(category);
      if (op) onOp(op);
    },
    onReset: (category) => onOp(resetCategoryOp(category.id)),
    onExact: (categoryId, mastery) => {
      const op = exactMasteryOp(categoryId, mastery);
      if (op) onOp(op);
    },
    onAdd: (talent) => {
      setSelectedTalentId(talent.id);
      const plan = planTalentPoint(talent, "add");
      if (plan.op) onOp(plan.op);
    },
    onRemove: (talent) => {
      setSelectedTalentId(talent.id);
      const plan = planTalentPoint(talent, "remove");
      if (plan.op) onOp(plan.op);
    },
    onSelect: (talent) => selectTalent(talent.id),
  };

  const setTalentLevel = (level: TalentPointLevel) => {
    if (!selectedTalent) return;

    const target = Math.min(level, selectedTalent.points);
    if (target === selectedTalent.raw) return;

    if (target > selectedTalent.raw) {
      onOp(
        selectedTalent.raw === 0
          ? { op: "learn_talent", id: selectedTalent.id, level: target }
          : { op: "set_talent", id: selectedTalent.id, raw: target },
      );
      return;
    }

    if (selectedTalent.protection === "protected") return;
    onOp({ op: "set_talent", id: selectedTalent.id, raw: target });
  };

  const detailTalent: DetailTalent | null = selectedTalent
    ? {
        id: selectedTalent.id,
        name: selectedTalent.name,
        categoryId: selectedTalent.categoryId,
        categoryName: selectedCategory?.name ?? selectedTalent.categoryId,
        description,
        tier: selectedTalent.tier,
        points: selectedTalent.points,
        image: selectedTalent.image,
        warnings: descriptionWarnings,
      }
    : null;

  const commonMasteries = selectedCategory
    ? (catalog.categories.find((category) => category.id === selectedCategory.id)
        ?.commonMasteries ?? [selectedCategory.defaultMastery])
    : [1];

  const stepIndex = STEPS.findIndex((entry) => entry.id === step);
  const previous = STEPS[Math.max(0, stepIndex - 1)];
  const nextStep = STEPS[Math.min(STEPS.length - 1, stepIndex + 1)];

  const active = (panel: TalentStep) => (step === panel ? "true" : "false");

  return (
    <section className="talents" aria-label="Talents">
      <header className="talents__header">
        <div>
          <h2 className="talents__title">Talents</h2>
          <p className="talents__summary">{board.known.length} categories</p>
        </div>
      </header>

      <nav className="talents__stepper" aria-label="Talents sections">
        <ol className="talents__steps">
          {STEPS.map((entry, index) => (
            <li key={entry.id}>
              <button
                type="button"
                className="talents__step-button"
                aria-current={step === entry.id ? "step" : undefined}
                aria-label={`Step ${index + 1}: ${entry.label}`}
                onClick={() => setStep(entry.id)}
              >
                <span className="talents__step-number">{index + 1}</span>
                {entry.label}
              </button>
            </li>
          ))}
        </ol>
        <div className="talents__step-nav">
          <button
            type="button"
            className="talents-button"
            onClick={() => setStep(previous.id)}
            disabled={stepIndex <= 0}
          >
            Back
          </button>
          <button
            type="button"
            className="talents-button"
            onClick={() => setStep(nextStep.id)}
            disabled={stepIndex >= STEPS.length - 1}
          >
            Next
          </button>
        </div>
      </nav>

      <div className="talents__grid">
        <section
          className="talents__panel talents__panel--pools"
          data-panel="pools"
          data-active={active("pools")}
          aria-label="Stats and pools"
        >
          <PoolPanel board={board} doc={doc} />
        </section>

        <section
          className="talents__panel talents__panel--class"
          data-panel="class"
          data-active={active("class")}
          aria-label="Class categories"
        >
          <CategoryGroup
            title="Class categories"
            categories={groups.classKnown}
            empty="No class categories are known."
            actions={actions}
            selectedTalentId={selectedTalentId}
            iconUrl={iconUrl}
          />
        </section>

        <section
          className="talents__panel talents__panel--generic"
          data-panel="generic"
          data-active={active("generic")}
          aria-label="Generic categories"
        >
          <CategoryGroup
            title="Generic categories"
            categories={groups.genericKnown}
            empty="No generic categories are known."
            actions={actions}
            selectedTalentId={selectedTalentId}
            iconUrl={iconUrl}
          />
        </section>

        <section
          className="talents__panel talents__panel--detail"
          data-panel="detail"
          data-active={active("detail")}
          aria-label="Talent details"
        >
          <h3 className="talents-panel__title">Details</h3>
          {detailTalent ? (
            <TalentDetailPanel
              talent={detailTalent}
              commonMasteries={commonMasteries}
              mastery={selectedCategory?.mastery}
              onMasteryChange={
                selectedCategory
                  ? (value) => actions.onExact(selectedCategory.id, value)
                  : undefined
              }
              rawLevel={selectedTalent?.raw}
              onRawLevelChange={setTalentLevel}
              effectiveLevel={selectedTalent?.effective}
              loading={descriptionLoading}
              error={descriptionError}
            />
          ) : (
            <p className="talents-detail__empty">
              Select a talent to see its levels and point controls.
            </p>
          )}
        </section>
      </div>
    </section>
  );
}
