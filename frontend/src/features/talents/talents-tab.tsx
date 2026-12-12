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
  useCallback,
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
  type KeyboardEvent,
} from "react";

import {
  categoryHref,
  navigate,
  talentHref,
  talentsCategoryHref,
  talentsTalentHref,
} from "../../app/router";
import { showToast } from "../../components/toast/toast";
import { postTalent } from "../../lib/api";
import { copyText } from "../../lib/clipboard";
import { DEFAULT_HOVER_DELAY_MS } from "../../lib/settings";
import type {
  CharacterDoc,
  CharacterOp,
  Catalog,
  Snapshot,
  SourceKind,
} from "../../lib/types";
import {
  CategoryDetailPanel,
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
  planTalentPoint,
  refundMasteryOp,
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
import { StatRail } from "./stat-rail";
import {
  formatStatNumber,
  planStatChange,
  statViews,
  type StatView,
  type TalentStat,
} from "./stats";
import { TalentGrid } from "./talent-tile";
import { UnlearnedCategories } from "./unlearned-categories";
import "./talents.css";

export type TalentStep = "stats" | "class" | "generic" | "detail";

const STEPS: Array<{ id: TalentStep; label: string }> = [
  { id: "stats", label: "Stats" },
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
  /** Delay before pointer hover previews a talent or stat; focus is immediate. */
  hoverDelayMs?: number;
  /** Deep-link target from `#/talents/talent/<id>`. */
  initialTalentId?: string | null;
  /** Deep-link target from `#/talents/category/<path>`. */
  initialCategoryId?: string | null;
}

interface MissingDeepLink {
  kind: "talent" | "category";
  id: string;
}

interface CategoryActions {
  onTrain: (category: CategoryView) => void;
  onRefund: (category: CategoryView) => void;
  onReset: (category: CategoryView) => void;
  onExact: (categoryId: string, mastery: number) => void;
  onSelectCategory: (category: CategoryView) => void;
  onAdd: (talent: TalentView) => void;
  onRemove: (talent: TalentView) => void;
  onSelect: (talent: TalentView) => void;
  onFocusSelect: (talent: TalentView) => void;
  onHoverStart: (talent: TalentView) => void;
  onHoverEnd: () => void;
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
  const canRefund = category.mastery > category.defaultMastery + 1e-9;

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
                  Invest cat point (+0.2)
                </button>
              ) : null}

              {canRefund ? (
                <button
                  type="button"
                  role="menuitem"
                  className="talents-overflow__item"
                  data-testid={`talents-refund-${category.id}`}
                  onClick={() => {
                    actions.onRefund(category);
                    close(true);
                  }}
                >
                  Refund cat point (-0.2)
                </button>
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

function CategoryMasteryControl({
  category,
  onOp,
}: {
  category: CategoryView;
  onOp: (op: CharacterOp) => void;
}) {
  // An unlearned category cannot invest or refund from the pane; its mastery
  // is still at the saved value until the category itself is learned.
  const refund = category.known ? refundMasteryOp(category) : null;
  const invest = category.canTrainMastery ? trainMasteryOp(category) : null;
  const mastery = formatMastery(category.mastery);

  return (
    <div
      className="talents-category-mastery"
      role="group"
      aria-label={`Mastery controls for ${category.name}`}
      data-testid="category-mastery-control"
    >
      <button
        type="button"
        className="talents-category-mastery__step"
        aria-label={`Refund cat point from ${category.name} (currently ${mastery})`}
        data-testid="category-mastery-minus"
        disabled={refund === null}
        onClick={() => {
          if (refund) onOp(refund);
        }}
      >
        <span aria-hidden="true">−</span>
      </button>

      <span className="talents-category-mastery__value" aria-live="polite">
        {mastery}
      </span>

      <button
        type="button"
        className="talents-category-mastery__step"
        aria-label={`Invest cat point in ${category.name} (currently ${mastery})`}
        data-testid="category-mastery-plus"
        disabled={invest === null}
        onClick={() => {
          if (invest) onOp(invest);
        }}
      >
        <span aria-hidden="true">+</span>
      </button>
    </div>
  );
}

function CategoryCard({
  category,
  actions,
  selectedTalentId,
  selectedCategoryId,
  iconUrl,
  touch = false,
}: {
  category: CategoryView;
  actions: CategoryActions;
  selectedTalentId: string | null;
  selectedCategoryId: string | null;
  iconUrl?: (image: string) => string;
  touch?: boolean;
}) {
  const talents = visibleTalents(category);
  const hiddenCount = category.talents.length - talents.length;
  const optional = category.optional;
  const sourceProse = uniqueKinds(
    optional ? [...category.sourceKinds, optional.source] : category.sourceKinds,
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
  // Description, source prose, and hidden-talent counts belong in the header
  // tooltip rather than in the grid body.
  const headerTitle = [
    category.description || null,
    headerProse,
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
      data-category-selected={
        selectedCategoryId === category.id ? "true" : undefined
      }
    >
      <header
        className="talents-category__header"
        title={headerTitle || undefined}
      >
        <div className="talents-category__heading">
          <h3 className="talents-category__name">
            <button
              type="button"
              className="talents-category__name-button"
              aria-label={`Show ${category.name} category details`}
              aria-current={
                selectedCategoryId === category.id ? "true" : undefined
              }
              data-testid={`talents-category-name-${category.id}`}
              onClick={() => actions.onSelectCategory(category)}
            >
              {category.name}
            </button>
          </h3>
          {headerProse ? (
            <span className="talents-sr-only">{headerProse}</span>
          ) : null}
        </div>
        <span
          className="talents-category__mastery-value"
          aria-label={`Mastery ${formatMastery(category.mastery)}`}
        >
          {formatMastery(category.mastery)}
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
          onHoverStart={actions.onHoverStart}
          onHoverEnd={actions.onHoverEnd}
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
  selectedCategoryId,
  iconUrl,
  touch = false,
}: {
  title: string;
  categories: CategoryView[];
  empty: string;
  actions: CategoryActions;
  selectedTalentId: string | null;
  selectedCategoryId: string | null;
  iconUrl?: (image: string) => string;
  touch?: boolean;
}) {
  return (
    <section className="talents-group" aria-label={title}>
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
              selectedCategoryId={selectedCategoryId}
              iconUrl={iconUrl}
              touch={touch}
            />
          ))}
        </div>
      )}
    </section>
  );
}

function StatDetail({
  stat,
  touch = false,
  onChange,
}: {
  stat: StatView;
  touch?: boolean;
  onChange: (direction: "add" | "remove") => void;
}) {
  const hintId = useId();
  const addReasonId = `${hintId}-add`;
  const removeReasonId = `${hintId}-remove`;
  const current = formatStatNumber(stat.value);

  return (
    <div className="talents-stat-detail" data-testid="stat-detail">
      <h2 className="talents-stat-detail__name">{stat.label}</h2>

      <div
        className="talents-level"
        role="group"
        aria-label={`${stat.label} stat controls`}
        data-testid="stat-level-controls"
      >
        <button
          type="button"
          className="talents-level__step"
          aria-label={`Remove one from ${stat.label} (currently ${current})`}
          aria-describedby={
            !stat.canRemove && stat.removeReason ? removeReasonId : undefined
          }
          data-testid={touch ? `stat-remove-${stat.id}` : "stat-level-minus"}
          disabled={!stat.canRemove}
          onClick={() => onChange("remove")}
        >
          <span aria-hidden="true">−</span>
        </button>

        <span className="talents-level__value" aria-live="polite">
          {current}
        </span>

        <button
          type="button"
          className="talents-level__step"
          aria-label={`Add one to ${stat.label} (currently ${current})`}
          aria-describedby={!stat.canAdd && stat.addReason ? addReasonId : undefined}
          data-testid="stat-level-plus"
          disabled={!stat.canAdd}
          onClick={() => onChange("add")}
        >
          <span aria-hidden="true">+</span>
        </button>

        {!stat.canAdd && stat.addReason ? (
          <span id={addReasonId} className="talents-sr-only">
            {stat.addReason}
          </span>
        ) : null}
        {!stat.canRemove && stat.removeReason ? (
          <span id={removeReasonId} className="talents-sr-only">
            {stat.removeReason}
          </span>
        ) : null}
      </div>

      <p
        className="talents-stat-detail__description"
        data-testid="stat-detail-description"
      >
        {stat.description}
      </p>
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
  const addReason = talent.addBlockedReason;
  const removeReason =
    talent.raw <= 0 ? "This talent has no points to remove." : null;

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

      {!talent.canAdd && addReason ? (
        <span id={addReasonId} className="talents-sr-only">
          {addReason}
        </span>
      ) : null}
      {!talent.canRemove && removeReason ? (
        <span id={removeReasonId} className="talents-sr-only">
          {removeReason}
        </span>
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
  initialStep = "stats",
  hoverDelayMs = DEFAULT_HOVER_DELAY_MS,
  initialTalentId = null,
  initialCategoryId = null,
}: TalentsTabProps) {
  const board = useMemo(
    () => buildTalentBoard(catalog, snapshot, doc),
    [catalog, snapshot, doc],
  );
  const groups = useMemo(() => splitCategories(board), [board]);
  const stats = useMemo(() => statViews(doc, snapshot), [doc, snapshot]);
  const [step, setStep] = useState<TalentStep>(initialStep);
  const [selectedStatId, setSelectedStatId] = useState<TalentStat | null>(null);
  const [selectedTalentId, setSelectedTalentId] = useState<string | null>(() => {
    const first = Object.keys(snapshot.known.talents)[0];
    return first && board.talentById[first] ? first : null;
  });
  const [selectedCategoryId, setSelectedCategoryId] = useState<string | null>(
    null,
  );
  const [missingDeepLink, setMissingDeepLink] =
    useState<MissingDeepLink | null>(null);
  // The router is the single deep-link source of truth. Only a changed target
  // re-applies it; later board rebuilds (point edits, snapshot refetches) must
  // not yank the user back to an old hash.
  const boardRef = useRef(board);
  boardRef.current = board;
  const [descriptionState, setDescriptionState] = useState<DescriptionState>({
    talentId: null,
    description: null,
    warnings: [],
    error: null,
    loading: false,
  });
  const [announcement, setAnnouncement] = useState<string | null>(null);
  const hoverTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const compactViewport = useCompactViewport();
  const coarsePointer = useCoarsePointer();
  const compactStepper = compactViewport || coarsePointer;
  const steps = STEPS;

  const clearHoverTimer = useCallback(() => {
    if (hoverTimer.current === null) return;
    clearTimeout(hoverTimer.current);
    hoverTimer.current = null;
  }, []);

  // A pending preview belongs to the current selection only. Unmount, a new
  // selection, or a settings change cancels it before it can move the panel.
  useEffect(() => clearHoverTimer, [clearHoverTimer]);
  useEffect(() => {
    clearHoverTimer();
  }, [selectedTalentId, selectedStatId, hoverDelayMs, clearHoverTimer]);

  const selectedTalent = selectedTalentId
    ? board.talentById[selectedTalentId]
    : undefined;
  const selectedStat = selectedStatId
    ? stats.find((stat) => stat.id === selectedStatId)
    : undefined;
  const talentCategory = selectedTalent
    ? board.categoryById[selectedTalent.categoryId]
    : undefined;
  const selectedCategory = selectedCategoryId
    ? board.categoryById[selectedCategoryId]
    : undefined;

  // A category selection only survives while the rebuilt board still carries
  // it. Otherwise a talent/stat selection could keep showing stale content.
  useEffect(() => {
    if (selectedCategoryId && !board.categoryById[selectedCategoryId]) {
      setSelectedCategoryId(null);
    }
  }, [board, selectedCategoryId]);

  // Apply a page-native deep link after the catalog/snapshot have produced a
  // board. Unknown targets clear the previous selection and surface a
  // not-found state instead of leaving a stale talent or category visible.
  useEffect(() => {
    const currentBoard = boardRef.current;

    if (initialTalentId) {
      setSelectedStatId(null);
      setSelectedCategoryId(null);
      if (currentBoard.talentById[initialTalentId]) {
        setMissingDeepLink(null);
        setSelectedTalentId(initialTalentId);
        setStep("detail");
      } else {
        setMissingDeepLink({ kind: "talent", id: initialTalentId });
        setSelectedTalentId(null);
        setStep("detail");
      }
      return;
    }

    if (initialCategoryId) {
      setSelectedStatId(null);
      setSelectedTalentId(null);
      if (currentBoard.categoryById[initialCategoryId]) {
        setMissingDeepLink(null);
        setSelectedCategoryId(initialCategoryId);
        setStep("detail");
      } else {
        setMissingDeepLink({ kind: "category", id: initialCategoryId });
        setSelectedCategoryId(null);
        setStep("detail");
      }
      return;
    }

    // `#/talents` is the default page view. Do not reset a stat preview or the
    // current selection just because the hash has no suffix.
    setMissingDeepLink(null);
    // The board only needs to be current when the target changes, not on every
    // rebuild.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initialTalentId, initialCategoryId]);

  // Only the render inputs decide when to recalculate. The board rebuilds when
  // `doc` changes (a point click appends an op before the new snapshot lands),
  // so keying on the talent object identity would fire one throwaway render,
  // then a second once the snapshot arrives: two "Loading description…" blinks
  // for one edit.
  const descriptionRequestKey = selectedTalent
    ? [
        selectedTalent.id,
        snapshot.contextKey,
        talentCategory?.mastery ?? "",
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
      mastery: talentCategory?.mastery,
      raw_level: selectedTalent.raw,
      effective_level: selectedTalent.effective,
      show_points: true,
      adept,
      character_name: (doc.name?.trim() || "Unnamed character").slice(0, 100),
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

  const focusTalent = (talentId: string) => {
    clearHoverTimer();
    setMissingDeepLink(null);
    setSelectedStatId(null);
    setSelectedCategoryId(null);
    setSelectedTalentId(talentId);
  };

  const selectTalent = (talentId: string) => {
    focusTalent(talentId);
    if (board.talentById[talentId]) {
      setStep("detail");
      // Committed selection only; hover/focus previews never touch history.
      navigate(talentsTalentHref(talentId));
    }
  };

  const scheduleHover = (talent: TalentView) => {
    clearHoverTimer();
    if (hoverDelayMs <= 0) {
      focusTalent(talent.id);
      return;
    }
    hoverTimer.current = setTimeout(() => {
      hoverTimer.current = null;
      setMissingDeepLink(null);
      setSelectedStatId(null);
      setSelectedCategoryId(null);
      setSelectedTalentId(talent.id);
    }, hoverDelayMs);
  };

  const focusStat = (stat: TalentStat) => {
    clearHoverTimer();
    setMissingDeepLink(null);
    setSelectedStatId(stat);
    setSelectedTalentId(null);
    setSelectedCategoryId(null);
  };

  const scheduleStatHover = (stat: TalentStat) => {
    clearHoverTimer();
    if (hoverDelayMs <= 0) {
      focusStat(stat);
      return;
    }
    hoverTimer.current = setTimeout(() => {
      hoverTimer.current = null;
      setMissingDeepLink(null);
      setSelectedStatId(stat);
      setSelectedTalentId(null);
      setSelectedCategoryId(null);
    }, hoverDelayMs);
  };

  const selectStat = (stat: TalentStat) => {
    focusStat(stat);
    setStep("detail");
    // A stat has no page-native deep link; push the default Talents URL so a
    // Back press still returns to the prior talent/category deep-link entry.
    navigate("#/talents");
  };

  const selectCategory = (category: CategoryView) => {
    clearHoverTimer();
    setMissingDeepLink(null);
    setSelectedStatId(null);
    setSelectedTalentId(null);
    setSelectedCategoryId(category.id);
    setStep("detail");
    navigate(talentsCategoryHref(category.id));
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

  const applyStatPlan = (stat: TalentStat, direction: "add" | "remove") => {
    const plan = planStatChange(doc, snapshot, stat, direction);
    if (!plan.op) {
      setAnnouncement(plan.reason);
      return;
    }
    setAnnouncement(null);
    onOp(plan.op);
  };

  const addStat = (stat: TalentStat) => {
    focusStat(stat);
    applyStatPlan(stat, "add");
  };

  const removeStat = (stat: TalentStat) => {
    focusStat(stat);
    applyStatPlan(stat, "remove");
  };

  const actions: CategoryActions = {
    onTrain: (category) => {
      const op = trainMasteryOp(category);
      if (op) onOp(op);
    },
    onRefund: (category) => {
      const op = refundMasteryOp(category);
      if (op) onOp(op);
    },
    onReset: (category) => onOp(resetCategoryOp(category.id)),
    onExact: (categoryId, mastery) => {
      const op = exactMasteryOp(categoryId, mastery);
      if (op) onOp(op);
    },
    onSelectCategory: selectCategory,
    onAdd: (talent) => {
      focusTalent(talent.id);
      applyPointPlan(talent, "add");
    },
    onRemove: (talent) => {
      focusTalent(talent.id);
      applyPointPlan(talent, "remove");
    },
    onSelect: (talent) => selectTalent(talent.id),
    onFocusSelect: (talent) => focusTalent(talent.id),
    onHoverStart: scheduleHover,
    onHoverEnd: clearHoverTimer,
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

    onOp({ op: "set_talent", id: selectedTalent.id, raw: target });
  };

  const detailTalent: DetailTalent | null = selectedTalent
    ? {
        id: selectedTalent.id,
        name: selectedTalent.name,
        categoryId: selectedTalent.categoryId,
        categoryName: talentCategory?.name ?? selectedTalent.categoryId,
        description,
        tier: selectedTalent.tier,
        points: selectedTalent.points,
        rawLevel: selectedTalent.raw,
        mastery: talentCategory?.mastery,
        image: selectedTalent.image,
        warnings: descriptionWarnings,
        mechanics: descriptionMechanics,
        adept: descriptionAdept,
      }
    : null;

  const commonMasteries = talentCategory
    ? (catalog.categories.find((category) => category.id === talentCategory.id)
        ?.commonMasteries ?? [talentCategory.defaultMastery])
    : [1];

  const copyLink = async (href: string) => {
    const fullUrl = new URL(href, window.location.href).toString();
    const result = await copyText(fullUrl);
    if (result.ok) {
      showToast("Link copied.", { tone: "success" });
      return;
    }
    showToast("Couldn't copy link.", { tone: "error" });
    window.prompt("Copy this link", fullUrl);
  };

  const categoryPaneTalents: DetailTalent[] = selectedCategory
    ? visibleTalents(selectedCategory).map((talent) => ({
        id: talent.id,
        name: talent.name,
        categoryId: talent.categoryId,
        categoryName: selectedCategory.name,
        description: null,
        tier: talent.tier,
        points: talent.points,
        rawLevel: talent.raw,
        mastery: selectedCategory.mastery,
        image: talent.image,
        warnings: [],
      }))
    : [];

  const categoryActions = selectedCategory
    ? [
        {
          id: "copy-category-deep-link",
          label: "Copy deep link",
          onSelect: () => {
            void copyLink(talentsCategoryHref(selectedCategory.id));
          },
        },
        {
          id: "view-category-in-search",
          label: "View in Search",
          onSelect: () => navigate(categoryHref(selectedCategory.id)),
        },
      ]
    : undefined;

  const categoryTalentActions = (talent: DetailTalent) => [
    {
      id: `copy-talent-deep-link-${talent.id}`,
      label: "Copy deep link",
      onSelect: () => {
        void copyLink(talentsTalentHref(talent.id));
      },
    },
    {
      id: `view-talent-in-search-${talent.id}`,
      label: "View in Search",
      onSelect: () => navigate(talentHref(talent.id)),
    },
  ];

  const categoryMasteryControl = selectedCategory ? (
    <CategoryMasteryControl category={selectedCategory} onOp={onOp} />
  ) : undefined;

  const active = (panel: TalentStep) =>
    step === panel ? "true" : "false";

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
          {steps.map((entry) => (
            <li key={entry.id}>
              <button
                type="button"
                className="talents__step-button"
                aria-current={step === entry.id ? "step" : undefined}
                onClick={() => setStep(entry.id)}
              >
                {entry.label}
              </button>
            </li>
          ))}
        </ol>
      </nav>

      <div className="talents__grid">
        <section
          className="talents__panel talents__panel--stats"
          data-panel="stats"
          data-active={active("stats")}
          aria-label="Stats"
        >
          <StatRail
            stats={stats}
            selectedStatId={selectedStatId}
            touch={coarsePointer}
            onAdd={addStat}
            onRemove={removeStat}
            onSelect={selectStat}
            onFocusSelect={focusStat}
            onHoverStart={scheduleStatHover}
            onHoverEnd={clearHoverTimer}
          />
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
            selectedCategoryId={selectedCategoryId}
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
            hoverDelayMs={hoverDelayMs}
            onAdd={actions.onAdd}
            onRemove={actions.onRemove}
            onSelect={actions.onSelect}
            onFocusSelect={actions.onFocusSelect}
            onHoverStart={actions.onHoverStart}
            onHoverEnd={actions.onHoverEnd}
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
            selectedCategoryId={selectedCategoryId}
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
            hoverDelayMs={hoverDelayMs}
            onAdd={actions.onAdd}
            onRemove={actions.onRemove}
            onSelect={actions.onSelect}
            onFocusSelect={actions.onFocusSelect}
            onHoverStart={actions.onHoverStart}
            onHoverEnd={actions.onHoverEnd}
            onLearn={learnCategory}
          />
        </section>

        <section
          className="talents__panel talents__panel--detail"
          data-panel="detail"
          data-active={active("detail")}
          aria-label={
            missingDeepLink
              ? "Deep link not found"
              : selectedStat
                ? "Stat details"
                : selectedTalent
                  ? "Talent details"
                  : selectedCategory
                    ? "Category details"
                    : "Talent details"
          }
        >
          {missingDeepLink ? (
            <p
              className="talents-detail__empty"
              role="alert"
              data-testid="talents-not-found"
            >
              {missingDeepLink.kind === "talent"
                ? `Talent “${missingDeepLink.id}” was not found on the Talents page.`
                : `Category “${missingDeepLink.id}” was not found on the Talents page.`}
            </p>
          ) : selectedStat ? (
            <StatDetail
              stat={selectedStat}
              touch={coarsePointer}
              onChange={(direction) =>
                direction === "add"
                  ? addStat(selectedStat.id)
                  : removeStat(selectedStat.id)
              }
            />
          ) : selectedTalent ? (
            <>
              <TalentLevelControls
                talent={selectedTalent}
                touch={coarsePointer}
                onChange={setTalentLevel}
              />
              {detailTalent ? (
                <TalentDetailPanel
                  talent={detailTalent}
                  commonMasteries={commonMasteries}
                  mastery={talentCategory?.mastery}
                  onMasteryChange={
                    talentCategory
                      ? (value) => actions.onExact(talentCategory.id, value)
                      : undefined
                  }
                  rawLevel={selectedTalent.raw}
                  onRawLevelChange={setTalentLevel}
                  effectiveLevel={selectedTalent.effective}
                  loading={descriptionLoading}
                  error={descriptionError}
                  onCopyLink={(id) => {
                    void copyLink(talentsTalentHref(id));
                  }}
                  onViewInSearch={(id) => navigate(talentHref(id))}
                />
              ) : null}
            </>
          ) : selectedCategory ? (
            <CategoryDetailPanel
              categoryId={selectedCategory.id}
              categoryName={selectedCategory.name}
              categoryType={selectedCategory.type}
              description={selectedCategory.description}
              talents={categoryPaneTalents}
              activeTalentId={selectedTalentId}
              mastery={selectedCategory.mastery}
              masteryControl={categoryMasteryControl}
              categoryActions={categoryActions}
              talentActions={categoryTalentActions}
              onSelectTalent={(talent) => selectTalent(talent.id)}
            />
          ) : (
            <p className="talents-detail__empty">
              Select a talent or category to see its details and point controls.
            </p>
          )}
        </section>
      </div>
    </section>
  );
}
