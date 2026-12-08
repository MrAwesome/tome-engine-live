/**
 * Talents tab: desktop four-panel editor with a mobile stepper.
 *
 * Contract: `docs/builder-contract.md` §Snapshot/§Catalog; plan §6.5, §7.4.
 * The component is controlled: `doc` and `snapshot` come from the character
 * shell, and every edit is reported as one `CharacterOp` through `onOp`.
 * Snapshot data is never mutated locally, so a parent that appends the op and
 * refetches immediately sees the new point totals.
 */

import {
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
  type KeyboardEvent,
} from "react";

import { postTalent } from "../../lib/api";
import type {
  CharacterDoc,
  CharacterOp,
  Catalog,
  Snapshot,
  SourceKind,
} from "../../lib/types";
import {
  mechanicsFromDescription,
  TalentDetailPanel,
  talentImageUrl,
  type DetailTalent,
  type DetailTalentMechanics,
  type TalentPointLevel,
} from "../search/detail";
import {
  buildTalentBoard,
  exactMasteryOp,
  formatMastery,
  learnCategoryOp,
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
import {
  useCoarsePointer,
  useCompactViewport,
} from "./pointer";
import { TalentGrid } from "./talent-tile";
import { UnlearnedCategories } from "./unlearned-categories";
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
  /** True when the Adept prodigy is active for this character. */
  adept?: boolean;
  /** Maps a catalog `image` file name to a URL. Defaults to `/images/talents`. */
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
  onFocusSelect: (talent: TalentView) => void;
}

interface DescriptionState {
  talentId: string | null;
  description: string | null;
  warnings: string[];
  mechanics?: DetailTalentMechanics;
  adept?: boolean;
  error: string | null;
  loading: boolean;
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
  categoryId,
}: {
  kinds: SourceKind[];
  optionalSource?: SourceKind;
  categoryId: string;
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
          {sourceLabel(kind, categoryId)}
        </span>
      ))}
    </span>
  );
}

function enabledMenuItems(menu: HTMLElement | null): HTMLButtonElement[] {
  if (!menu) return [];
  return Array.from(
    menu.querySelectorAll<HTMLButtonElement>(
      '[role="menuitem"]:not(:disabled)',
    ),
  );
}

function CategoryMenu({
  category,
  actions,
}: {
  category: CategoryView;
  actions: CategoryActions;
}) {
  const [open, setOpen] = useState(false);
  const [mode, setMode] = useState<"menu" | "exact">("menu");
  const [exact, setExact] = useState(() => String(category.mastery));
  const triggerRef = useRef<HTMLButtonElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);
  const menuId = useId();
  const inputId = useId();
  const next = nextMastery(category.mastery, category.defaultMastery);

  useEffect(() => {
    if (open) setExact(String(category.mastery));
  }, [open, category.mastery]);

  useEffect(() => {
    if (!open) return undefined;

    if (mode === "exact") {
      menuRef.current?.querySelector<HTMLInputElement>("input")?.focus();
    } else {
      enabledMenuItems(menuRef.current)[0]?.focus();
    }

    const onPointerDown = (event: PointerEvent) => {
      const target = event.target as Node | null;
      if (!target) return;
      if (menuRef.current?.contains(target)) return;
      if (triggerRef.current?.contains(target)) return;
      setOpen(false);
    };

    document.addEventListener("pointerdown", onPointerDown);
    return () => document.removeEventListener("pointerdown", onPointerDown);
  }, [open, mode]);

  const toggle = () => {
    if (open) {
      setOpen(false);
      return;
    }
    setMode("menu");
    setOpen(true);
  };

  const close = (returnFocus: boolean) => {
    setOpen(false);
    if (returnFocus) triggerRef.current?.focus();
  };

  const onMenuKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    if (event.key === "Escape") {
      event.preventDefault();
      close(true);
      return;
    }
    if (event.key === "Tab") {
      event.preventDefault();
      close(true);
      return;
    }

    const items = enabledMenuItems(menuRef.current);
    if (items.length === 0) return;

    // Number inputs keep the arrow keys for stepping the value.
    if (
      event.target instanceof HTMLInputElement &&
      (event.key === "ArrowDown" || event.key === "ArrowUp")
    ) {
      return;
    }

    const activeIndex = items.indexOf(
      document.activeElement as HTMLButtonElement,
    );

    switch (event.key) {
      case "ArrowDown": {
        event.preventDefault();
        const nextIndex =
          activeIndex < 0 ? 0 : (activeIndex + 1) % items.length;
        items[nextIndex]?.focus();
        break;
      }
      case "ArrowUp": {
        event.preventDefault();
        const previousIndex =
          activeIndex < 0
            ? items.length - 1
            : (activeIndex - 1 + items.length) % items.length;
        items[previousIndex]?.focus();
        break;
      }
      case "Home":
        event.preventDefault();
        items[0]?.focus();
        break;
      case "End":
        event.preventDefault();
        items[items.length - 1]?.focus();
        break;
      default:
        break;
    }
  };

  return (
    <div className="talents-overflow">
      <button
        ref={triggerRef}
        type="button"
        className="talents-overflow__trigger"
        aria-label={`More options for ${category.name}`}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={open ? menuId : undefined}
        data-testid={`talents-overflow-${category.id}`}
        onClick={toggle}
        onKeyDown={(event) => {
          if (event.key === "Enter" || event.key === " ") {
            event.preventDefault();
            toggle();
          }
        }}
      >
        <span aria-hidden="true">⋯</span>
      </button>

      {open ? (
        <div
          ref={menuRef}
          id={menuId}
          className="talents-overflow__menu"
          onKeyDown={onMenuKeyDown}
        >
          {mode === "menu" ? (
            <div
              role="menu"
              aria-label={`${category.name} options`}
              className="talents-overflow__items"
            >
              {category.canTrainMastery ? (
                <button
                  type="button"
                  role="menuitem"
                  className="talents-overflow__item"
                  data-testid={`talents-mastery-${category.id}`}
                  onClick={() => {
                    actions.onTrain(category);
                    close(true);
                  }}
                >
                  Mastery +0.2
                </button>
              ) : next === null && category.known ? (
                <p className="talents-overflow__hint">Mastery already increased</p>
              ) : null}

              <button
                type="button"
                role="menuitem"
                className="talents-overflow__item"
                data-testid={`talents-exact-${category.id}`}
                onClick={() => setMode("exact")}
              >
                Set exact mastery
              </button>

              {category.canReset ? (
                <button
                  type="button"
                  role="menuitem"
                  className="talents-overflow__item"
                  data-testid={`talents-reset-${category.id}`}
                  onClick={() => {
                    actions.onReset(category);
                    close(true);
                  }}
                >
                  Reset category
                </button>
              ) : null}
            </div>
          ) : (
            <form
              className="talents-overflow__form"
              onSubmit={(event) => {
                event.preventDefault();
                const parsed = Number(exact);
                if (!Number.isFinite(parsed)) return;
                actions.onExact(category.id, parsed);
                close(true);
              }}
            >
              <label htmlFor={inputId} className="talents-overflow__label">
                Set exact mastery
              </label>
              <div className="talents-overflow__form-row">
                <input
                  id={inputId}
                  type="number"
                  min={0}
                  max={5}
                  step={0.05}
                  value={exact}
                  onChange={(event) => setExact(event.target.value)}
                />
                <button type="submit" className="talents-button">
                  Apply
                </button>
                <button
                  type="button"
                  className="talents-overflow__back"
                  onClick={() => setMode("menu")}
                >
                  Back
                </button>
              </div>
            </form>
          )}
        </div>
      ) : null}
    </div>
  );
}

function CategoryCard({
  category,
  actions,
  selectedTalentId,
  iconUrl,
  touch = false,
}: {
  category: CategoryView;
  actions: CategoryActions;
  selectedTalentId: string | null;
  iconUrl?: (image: string) => string;
  touch?: boolean;
}) {
  const talents = visibleTalents(category);
  const hiddenCount = category.talents.length - talents.length;
  const optional = category.optional;
  const optionalText = optional
    ? [
        sourceLabel(optional.source, category.id),
        optional.campaigns.length > 0 ? optional.campaigns.join(", ") : null,
        optional.eligibility,
      ]
        .filter(Boolean)
        .join(" · ")
    : null;
  // Description, source prose, and hidden-talent counts belong in the header
  // tooltip rather than in the grid body.
  const headerTitle = [
    category.description || null,
    optionalText,
    hiddenCount > 0
      ? `${hiddenCount} hidden talent${hiddenCount === 1 ? "" : "s"} not shown.`
      : null,
  ]
    .filter(Boolean)
    .join(" · ");

  return (
    <article
      className="talents-category"
      data-testid={`talents-category-${category.id}`}
    >
      <header
        className="talents-category__header"
        title={headerTitle || undefined}
      >
        <div className="talents-category__heading">
          <h3 className="talents-category__name">{category.name}</h3>
          {optional ? (
            <span className="talents-category__optional talents-badge talents-badge--optional">
              {optionalText}
            </span>
          ) : null}
          <SourceBadges
            kinds={category.sourceKinds}
            categoryId={category.id}
          />
        </div>
        <span
          className="talents-category__mastery-value"
          aria-label={`Mastery ${category.mastery}`}
        >
          Mastery {formatMastery(category.mastery)}
        </span>
        <CategoryMenu category={category} actions={actions} />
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
          onAdd={actions.onAdd}
          onRemove={actions.onRemove}
          onSelect={actions.onSelect}
          onFocusSelect={actions.onFocusSelect}
        />
      )}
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
  touch = false,
}: {
  title: string;
  categories: CategoryView[];
  empty: string;
  actions: CategoryActions;
  selectedTalentId: string | null;
  iconUrl?: (image: string) => string;
  touch?: boolean;
}) {
  return (
    <section className="talents-group" aria-label={title}>
      <h3 className="talents-group__title">{title}</h3>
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
              touch={touch}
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

function TalentLevelControls({
  talent,
  touch = false,
  onChange,
}: {
  talent: TalentView;
  touch?: boolean;
  onChange: (level: TalentPointLevel) => void;
}) {
  const hintId = useId();
  const addReasonId = `${hintId}-add`;
  const removeReasonId = `${hintId}-remove`;
  const poolReasonId = `${hintId}-pool`;
  const addReason = talent.addBlockedReason;
  const removeReason =
    talent.raw <= 0
      ? "This talent has no points to remove."
      : talent.protectionMessage;
  const maxPips = Math.min(talent.points, 5);
  const pips = Array.from({ length: maxPips }, (_, index) => index + 1);
  const poolLimited = (level: number) =>
    level > talent.raw && level - talent.raw > talent.poolRemaining;
  const hasPoolLimitedPip = pips.some(poolLimited);
  const poolReason = `Only ${talent.poolRemaining} ${talent.pool} ${
    talent.poolRemaining === 1 ? "point" : "points"
  } left in the pool.`;
  const pipDisabled = (level: number) => {
    if (level === talent.raw) return false;
    if (level > talent.raw) return !talent.canAdd || poolLimited(level);
    return !talent.canRemove;
  };
  const pipDescribedBy = (level: number) => {
    if (!pipDisabled(level)) return undefined;
    if (level > talent.raw) {
      return !talent.canAdd ? addReasonId : poolReasonId;
    }
    return removeReasonId;
  };

  return (
    <div
      className="talents-level"
      role="group"
      aria-label={`${talent.name} level controls`}
      data-testid="talents-level-controls"
    >
      <button
        type="button"
        className="talents-level__step"
        aria-label={`Remove one point from ${talent.name} (currently ${talent.raw} of ${talent.points})`}
        aria-describedby={!talent.canRemove ? removeReasonId : undefined}
        data-testid={
          touch ? `talent-remove-${talent.id}` : "talents-level-minus"
        }
        disabled={!talent.canRemove}
        onClick={() =>
          onChange(Math.max(0, talent.raw - 1) as TalentPointLevel)
        }
      >
        <span aria-hidden="true">−</span>
      </button>

      <span className="talents-level__value" aria-live="polite">
        {talent.raw} / {talent.points}
      </span>

      <button
        type="button"
        className="talents-level__step"
        aria-label={`Add one point to ${talent.name} (currently ${talent.raw} of ${talent.points})`}
        aria-describedby={!talent.canAdd ? addReasonId : undefined}
        data-testid="talents-level-plus"
        disabled={!talent.canAdd}
        onClick={() =>
          onChange(Math.min(talent.points, talent.raw + 1) as TalentPointLevel)
        }
      >
        <span aria-hidden="true">+</span>
      </button>

      <div
        className="talents-level__pips"
        role="group"
        aria-label={`${talent.name} level`}
      >
        {pips.map((level) => (
          <button
            key={level}
            type="button"
            className="talents-level__pip"
            aria-label={`Set ${talent.name} to level ${level}`}
            aria-describedby={pipDescribedBy(level)}
            aria-pressed={talent.raw === level}
            data-testid={`talents-level-pip-${level}`}
            disabled={pipDisabled(level)}
            onClick={() => onChange(level as TalentPointLevel)}
          >
            {level}
          </button>
        ))}
      </div>

      {!talent.canAdd && addReason ? (
        <p id={addReasonId} className="talents-level__reason">
          {addReason}
        </p>
      ) : null}
      {!talent.canRemove && removeReason ? (
        <p id={removeReasonId} className="talents-level__reason">
          {removeReason}
        </p>
      ) : null}
      {hasPoolLimitedPip && poolReason ? (
        <p id={poolReasonId} className="talents-level__reason">
          {poolReason}
        </p>
      ) : null}
    </div>
  );
}

export function TalentsTab({
  catalog,
  snapshot,
  doc,
  onOp,
  adept = false,
  iconUrl = talentImageUrl,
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
  const [descriptionState, setDescriptionState] = useState<DescriptionState>({
    talentId: null,
    description: null,
    warnings: [],
    error: null,
    loading: false,
  });
  const [announcement, setAnnouncement] = useState<string | null>(null);
  const compactViewport = useCompactViewport();
  const coarsePointer = useCoarsePointer();
  const compactStepper = compactViewport || coarsePointer;
  const steps = compactStepper
    ? STEPS.filter((entry) => entry.id !== "pools")
    : STEPS;

  useEffect(() => {
    if (compactStepper && step === "pools") setStep("class");
  }, [compactStepper, step]);

  const selectedTalent = selectedTalentId
    ? board.talentById[selectedTalentId]
    : undefined;
  const selectedCategory = selectedTalent
    ? board.categoryById[selectedTalent.categoryId]
    : undefined;

  // Only the render inputs decide when to recalculate. The board rebuilds when
  // `doc` changes (a point click appends an op before the new snapshot lands),
  // so keying on the talent object identity would fire one throwaway render,
  // then a second once the snapshot arrives: two "Loading description…" blinks
  // for one edit.
  const descriptionRequestKey = selectedTalent
    ? [
        selectedTalent.id,
        snapshot.contextKey,
        selectedCategory?.mastery ?? "",
        selectedTalent.raw,
        selectedTalent.effective ?? "",
        adept ? "1" : "0",
      ].join("|")
    : null;

  useEffect(() => {
    if (!selectedTalent) return undefined;

    let cancelled = false;
    const talentId = selectedTalent.id;
    // A recalculation for the same talent keeps the old description on screen
    // until the new one is fully rendered; only a first load shows the status.
    setDescriptionState((current) =>
      current.talentId === talentId && current.description !== null
        ? { ...current, error: null, loading: false }
        : {
            talentId,
            description: null,
            warnings: [],
            error: null,
            loading: true,
          },
    );

    postTalent(talentId, {
      player: snapshot.context.player,
      derived: snapshot.context.derived,
      mastery: selectedCategory?.mastery,
      raw_level: selectedTalent.raw,
      effective_level: selectedTalent.effective,
      show_points: true,
      adept,
    })
      .then((response) => {
        if (cancelled) return;
        setDescriptionState({
          talentId,
          description: response.description,
          warnings: response.warnings ?? [],
          mechanics: mechanicsFromDescription(response),
          adept: response.adept ?? adept,
          error: null,
          loading: false,
        });
      })
      .catch((error: unknown) => {
        if (cancelled) return;
        setDescriptionState({
          talentId,
          description: null,
          warnings: [],
          error:
            error instanceof Error
              ? error.message
              : "Could not load the description.",
          loading: false,
        });
      });

    return () => {
      cancelled = true;
    };
    // The request key carries every value the render actually depends on.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [descriptionRequestKey]);

  const descriptionMatches =
    selectedTalent !== undefined &&
    descriptionState.talentId === selectedTalent.id;
  const description = descriptionMatches ? descriptionState.description : null;
  const descriptionWarnings = descriptionMatches
    ? descriptionState.warnings
    : [];
  const descriptionMechanics = descriptionMatches
    ? descriptionState.mechanics
    : undefined;
  const descriptionAdept = descriptionMatches
    ? descriptionState.adept
    : undefined;
  const descriptionError = descriptionMatches ? descriptionState.error : null;
  const descriptionLoading =
    selectedTalent !== undefined &&
    description === null &&
    (!descriptionMatches || descriptionState.loading);

  const selectTalent = (talentId: string) => {
    setSelectedTalentId(talentId);
    if (board.talentById[talentId]) setStep("detail");
  };

  const applyPointPlan = (
    talent: TalentView,
    direction: "add" | "remove",
  ): boolean => {
    const plan = planTalentPoint(talent, direction, snapshot.pools);
    if (!plan.op) {
      setAnnouncement(plan.reason);
      return false;
    }
    setAnnouncement(null);
    onOp(plan.op);
    return true;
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
      applyPointPlan(talent, "add");
    },
    onRemove: (talent) => {
      setSelectedTalentId(talent.id);
      applyPointPlan(talent, "remove");
    },
    onSelect: (talent) => selectTalent(talent.id),
    onFocusSelect: (talent) => setSelectedTalentId(talent.id),
  };

  const learnCategory = (category: CategoryView) => {
    onOp(learnCategoryOp(category.id));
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
        rawLevel: selectedTalent.raw,
        mastery: selectedCategory?.mastery,
        image: selectedTalent.image,
        warnings: descriptionWarnings,
        mechanics: descriptionMechanics,
        adept: descriptionAdept,
      }
    : null;

  const commonMasteries = selectedCategory
    ? (catalog.categories.find((category) => category.id === selectedCategory.id)
        ?.commonMasteries ?? [selectedCategory.defaultMastery])
    : [1];

  const effectiveStep: TalentStep =
    compactStepper && step === "pools" ? "class" : step;
  const stepIndex = steps.findIndex((entry) => entry.id === effectiveStep);
  const previous = steps[Math.max(0, stepIndex - 1)];
  const nextStep = steps[Math.min(steps.length - 1, stepIndex + 1)];

  const active = (panel: TalentStep) =>
    effectiveStep === panel ? "true" : "false";

  return (
    <section
      className="talents"
      aria-label="Talents"
      data-touch={coarsePointer ? "true" : undefined}
      data-compact={compactStepper ? "true" : undefined}
    >
      <p
        className="talents-sr-only"
        role="status"
        aria-live="polite"
        data-testid="talents-announcement"
      >
        {announcement}
      </p>
      <nav className="talents__stepper" aria-label="Talents sections">
        <ol className="talents__steps">
          {steps.map((entry, index) => (
            <li key={entry.id}>
              <button
                type="button"
                className="talents__step-button"
                aria-current={effectiveStep === entry.id ? "step" : undefined}
                aria-label={`Step ${index + 1}: ${entry.label}`}
                onClick={() => setStep(entry.id)}
              >
                <span className="talents__step-number">{index + 1}</span>
                {entry.label}
              </button>
            </li>
          ))}
        </ol>
        {compactStepper ? (
          <div
            className="talents__pool-summary"
            data-testid="talents-pools-summary"
            role="group"
            aria-label="Remaining pools"
          >
            <span className="talents__pool-summary-label">Pools</span>
            <ul className="talents__pool-summary-list">
              {board.pools.map((pool) => (
                <li key={pool.key} className="talents__pool-summary-item">
                  <span>{pool.label}</span>
                  <strong>{pool.value}</strong>
                </li>
              ))}
            </ul>
          </div>
        ) : null}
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
            disabled={stepIndex >= steps.length - 1}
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
            touch={coarsePointer}
          />
          <UnlearnedCategories
            panel="class"
            categories={groups.classUnknown}
            categoryPoints={snapshot.pools.category}
            resetToken={snapshot}
            selectedTalentId={selectedTalentId}
            iconUrl={iconUrl}
            touch={coarsePointer}
            onAdd={actions.onAdd}
            onRemove={actions.onRemove}
            onSelect={actions.onSelect}
            onFocusSelect={actions.onFocusSelect}
            onLearn={learnCategory}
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
            touch={coarsePointer}
          />
          <UnlearnedCategories
            panel="generic"
            categories={groups.genericUnknown}
            categoryPoints={snapshot.pools.category}
            resetToken={snapshot}
            selectedTalentId={selectedTalentId}
            iconUrl={iconUrl}
            touch={coarsePointer}
            onAdd={actions.onAdd}
            onRemove={actions.onRemove}
            onSelect={actions.onSelect}
            onFocusSelect={actions.onFocusSelect}
            onLearn={learnCategory}
          />
        </section>

        <section
          className="talents__panel talents__panel--detail"
          data-panel="detail"
          data-active={active("detail")}
          aria-label="Talent details"
        >
          <h3 className="talents-panel__title">Details</h3>
          {selectedTalent ? (
            <TalentLevelControls
              talent={selectedTalent}
              touch={coarsePointer}
              onChange={setTalentLevel}
            />
          ) : null}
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
