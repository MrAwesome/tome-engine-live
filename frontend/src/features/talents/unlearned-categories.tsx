/**
 * Collapsed list of categories the character has not learned yet.
 *
 * Contract: `docs/builder-contract.md` §Category advanced controls. The list
 * lives below the known grid; each entry keeps the normal talent grid so a
 * locked tile can still open the detail panel, but additions are blocked by the
 * model's "learn this category first" reason. Spending a category point emits
 * `learn_category`; the next snapshot moves the category into the known grid.
 */

import { useEffect, useId, useRef, useState } from "react";

import {
  sourceLabel,
  visibleTalents,
  type CategoryView,
  type TalentView,
} from "./model";
import { TalentGrid } from "./talent-tile";

export interface UnlearnedCategoryActions {
  onAdd: (talent: TalentView) => void;
  onRemove: (talent: TalentView) => void;
  onSelect: (talent: TalentView) => void;
  onFocusSelect: (talent: TalentView) => void;
  onHoverStart: (talent: TalentView) => void;
  onHoverEnd: () => void;
  onLearn: (category: CategoryView) => void;
}

export interface UnlearnedCategoriesProps extends UnlearnedCategoryActions {
  panel: "class" | "generic";
  categories: CategoryView[];
  /** Remaining category points from the snapshot pool, not a local counter. */
  categoryPoints: number;
  /** Snapshot identity; a new snapshot releases a failed learn attempt. */
  resetToken?: unknown;
  selectedTalentId: string | null;
  touch?: boolean;
  iconUrl?: (image: string) => string;
  /** Settings delay carried by the tab-level hover callbacks. */
  hoverDelayMs?: number;
}

function LearnCategoryButton({
  category,
  categoryPoints,
  resetToken,
  onLearn,
}: {
  category: CategoryView;
  categoryPoints: number;
  resetToken?: unknown;
  onLearn: (category: CategoryView) => void;
}) {
  const reasonId = useId();
  const blocked = categoryPoints < 1;
  const [pending, setPending] = useState(false);
  const pendingRef = useRef(false);

  // Learning either removes this card (it became known) or changes the pool
  // value. A fresh snapshot with the same pool also ends the in-flight window,
  // so a failed no-op attempt can be retried.
  useEffect(() => {
    pendingRef.current = false;
    setPending(false);
  }, [categoryPoints, resetToken]);

  const learn = () => {
    if (blocked || pendingRef.current) return;
    pendingRef.current = true;
    setPending(true);
    onLearn(category);
  };

  return (
    <div className="talents-unlearned__learn">
      <button
        type="button"
        className="talents-button talents-unlearned__learn-button"
        data-testid={`talents-learn-${category.id}`}
        aria-label={`Learn ${category.name} category`}
        aria-describedby={blocked ? reasonId : undefined}
        disabled={blocked || pending}
        onClick={learn}
      >
        Learn category
      </button>
      {blocked ? (
        <p id={reasonId} className="talents-unlearned__reason">
          No category points left.
        </p>
      ) : null}
    </div>
  );
}

function UnlearnedCategoryCard({
  category,
  categoryPoints,
  resetToken,
  selectedTalentId,
  iconUrl,
  touch = false,
  hoverDelayMs,
  onAdd,
  onRemove,
  onSelect,
  onFocusSelect,
  onHoverStart,
  onHoverEnd,
  onLearn,
}: {
  category: CategoryView;
  categoryPoints: number;
  resetToken?: unknown;
  selectedTalentId: string | null;
  iconUrl?: (image: string) => string;
  touch?: boolean;
  hoverDelayMs?: number;
  onAdd: (talent: TalentView) => void;
  onRemove: (talent: TalentView) => void;
  onSelect: (talent: TalentView) => void;
  onFocusSelect: (talent: TalentView) => void;
  onHoverStart: (talent: TalentView) => void;
  onHoverEnd: () => void;
  onLearn: (category: CategoryView) => void;
}) {
  const talents = visibleTalents(category);
  const optional = category.optional;
  const sourceProse = Array.from(
    new Set([
      ...category.sourceKinds,
      ...(optional ? [optional.source] : []),
    ]),
  )
    .map((kind) => sourceLabel(kind, category.id))
    .join(" · ");
  const headerProse = optional
    ? [
        sourceProse || null,
        optional.campaigns.length > 0 ? optional.campaigns.join(", ") : null,
        optional.eligibility,
      ]
        .filter(Boolean)
        .join(" · ")
    : sourceProse || null;

  return (
    <article
      className="talents-category talents-category--unlearned"
      data-testid={`talents-category-${category.id}`}
      data-unlearned="true"
    >
      <header
        className="talents-category__header"
        title={headerProse || undefined}
      >
        <div className="talents-category__heading">
          <h3 className="talents-category__name">{category.name}</h3>
          {headerProse ? (
            <span className="talents-sr-only">{headerProse}</span>
          ) : null}
        </div>
        <LearnCategoryButton
          category={category}
          categoryPoints={categoryPoints}
          resetToken={resetToken}
          onLearn={onLearn}
        />
      </header>

      {talents.length === 0 ? (
        <p className="talents-category__empty">No talents available.</p>
      ) : (
        <TalentGrid
          category={category}
          talents={talents}
          selectedTalentId={selectedTalentId}
          touch={touch}
          iconUrl={iconUrl}
          hoverDelayMs={hoverDelayMs}
          onAdd={onAdd}
          onRemove={onRemove}
          onSelect={onSelect}
          onFocusSelect={onFocusSelect}
          onHoverStart={onHoverStart}
          onHoverEnd={onHoverEnd}
        />
      )}
    </article>
  );
}

export function UnlearnedCategories({
  panel,
  categories,
  categoryPoints,
  resetToken,
  selectedTalentId,
  iconUrl,
  touch = false,
  hoverDelayMs,
  onAdd,
  onRemove,
  onSelect,
  onFocusSelect,
  onHoverStart,
  onHoverEnd,
  onLearn,
}: UnlearnedCategoriesProps) {
  const [open, setOpen] = useState(false);
  const regionId = useId();

  if (categories.length === 0) return null;

  return (
    <div className="talents-unlearned" data-unlearned-panel={panel}>
      <button
        type="button"
        className="talents-unlearned__toggle"
        aria-expanded={open}
        aria-controls={regionId}
        data-testid={`talents-unlearned-toggle-${panel}`}
        onClick={() => setOpen((value) => !value)}
      >
        <span className="talents-unlearned__label">Unlearned categories</span>
        <span className="talents-unlearned__count">{categories.length}</span>
      </button>

      {open ? (
        <div id={regionId} className="talents-unlearned__cards">
          {categories.map((category) => (
            <UnlearnedCategoryCard
              key={category.id}
              category={category}
              categoryPoints={categoryPoints}
              resetToken={resetToken}
              selectedTalentId={selectedTalentId}
              iconUrl={iconUrl}
              touch={touch}
              hoverDelayMs={hoverDelayMs}
              onAdd={onAdd}
              onRemove={onRemove}
              onSelect={onSelect}
              onFocusSelect={onFocusSelect}
              onHoverStart={onHoverStart}
              onHoverEnd={onHoverEnd}
              onLearn={onLearn}
            />
          ))}
        </div>
      ) : null}
    </div>
  );
}
