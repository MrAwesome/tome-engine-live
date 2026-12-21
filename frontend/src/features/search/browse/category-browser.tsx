/**
 * Search Browse: category type -> category tree with a collapsed icon row.
 *
 * Contract: `docs/builder-contract.md` §Catalog/§Preset bundles; plan §6.2.
 * The preset index chooses the visible category set, while category details and
 * talent icons come from the catalog. Expanded category talents come from the
 * preset bundle loader, so browsing never needs a character snapshot.
 *
 * Expansion state is keyed by engine category ID and deliberately lives in this
 * component across preset/context prop changes. Switching `late` -> `late-adept`
 * reloads the open buckets but keeps the same buckets open.
 */

import {
  useCallback,
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
  type KeyboardEvent as ReactKeyboardEvent,
  type UIEvent as ReactUIEvent,
} from "react";

import type { ApiErrorBody } from "../../../lib/api";
import type {
  Catalog,
  PresetCategory,
  PresetContext,
  PresetIndex,
  SourceKind,
} from "../../../lib/types";
import {
  BODY_PADDING,
  TALENT_ROW_HEIGHT,
  TYPE_ROW_HEIGHT,
  browseTotalHeight,
  buildBrowseRows,
  buildBrowseTree,
  flattenCategories,
  sourceBadges,
  type BrowseBodyMap,
  type BrowseBodyState,
  type BrowseCategory,
  type BrowseIcon,
  type BrowseRow,
} from "./category-tree";
import { hasTalentDisplayName } from "../filters/availability";
import "./browse.css";

export interface BrowseCategoryLoadResult {
  status: "ready" | "backend-down" | "cached-miss" | "error";
  data?: PresetCategory;
  error?: ApiErrorBody;
}

/**
 * Structural subset of `PresetBundleClient.loadCategory`, so the Search screen
 * can pass the shared preset client without this folder importing its feature
 * data module.
 */
export type BrowseCategoryLoader = (
  context: PresetContext,
  categoryId: string,
) => Promise<BrowseCategoryLoadResult>;

export interface CategoryBrowserProps {
  catalog: Catalog;
  index: PresetIndex;
  context: PresetContext;
  loadCategory: BrowseCategoryLoader;
  /** Categories opened on first mount. Later preset switches keep that state. */
  initialExpanded?: Iterable<string>;
  /** Optional fixed scroller height. The real DOM height is measured otherwise. */
  viewportHeight?: number;
  /** Maps a catalog `image` file name to a URL. Falls back to an initial tile. */
  iconUrl?: (image: string) => string;
  onCategoryToggle?: (categoryId: string, expanded: boolean) => void;
  /** Optional click-through from an expanded preset talent to the detail panel. */
  onSelectTalent?: (talentId: string, categoryId: string) => void;
  /**
   * Category to reveal in the scroller. Deep links use this instead of setting
   * the DOM offset from outside; the browser owns the virtualised scroll state.
   */
  revealCategoryId?: string | null;
  /**
   * Bumped when the same category should be revealed again, e.g. after the
   * user scrolled away or collapsed it.
   */
  revealVersion?: number;
  /** Scroll offset restored from a history entry on Back. */
  restoreScrollTop?: number | null;
  /**
   * Raw character talent levels keyed by talent id. When supplied, Browse shows
   * the character's levels instead of the preset bundle's maxed placeholders.
   */
  talentLevels?: Readonly<Record<string, number>>;
}

const DEFAULT_VIEWPORT_HEIGHT = 640;
const OVERSCAN = 220;

function categoryNavKey(categoryId: string): string {
  return `category:${categoryId}`;
}

function talentNavKey(talentId: string): string {
  return `talent:${talentId}`;
}

/** One arrow-key stop: a category header or a talent row in an open body. */
type BrowseNavItem =
  | {
      key: string;
      kind: "category";
      categoryId: string;
      top: number;
      height: number;
    }
  | {
      key: string;
      kind: "talent";
      categoryId: string;
      talentId: string;
      top: number;
      height: number;
    };

function buildNavItems(rows: readonly BrowseRow[]): BrowseNavItem[] {
  const items: BrowseNavItem[] = [];

  for (const row of rows) {
    if (row.kind === "category") {
      items.push({
        key: categoryNavKey(row.category.id),
        kind: "category",
        categoryId: row.category.id,
        top: row.top,
        height: row.height,
      });
    } else if (row.kind === "body" && row.body.status === "ready") {
      row.body.talents.forEach((talent, index) => {
        items.push({
          key: talentNavKey(talent.id),
          kind: "talent",
          categoryId: row.categoryId,
          talentId: talent.id,
          top: row.top + BODY_PADDING + index * TALENT_ROW_HEIGHT,
          height: TALENT_ROW_HEIGHT,
        });
      });
    }
  }

  return items;
}

function bodyDomId(categoryId: string): string {
  return `browse-body-${categoryId.replace(/[^a-zA-Z0-9_-]+/g, "-")}`;
}

function formatMastery(mastery: number): string {
  return `×${Number.isInteger(mastery) ? mastery.toFixed(1) : mastery.toFixed(2)}`;
}

function IconPreview({
  category,
  iconUrl,
}: {
  category: BrowseCategory;
  iconUrl?: (image: string) => string;
}) {
  const remaining = Math.max(0, category.talentCount - category.icons.length);

  return (
    <span
      className="browse-category__icons"
      data-testid={`browse-icons-${category.id}`}
      aria-hidden="true"
    >
      {category.icons.map((icon: BrowseIcon) => (
        <span key={icon.id} className="browse-category__icon" title={icon.name}>
          {icon.image && iconUrl ? (
            <img
              src={iconUrl(icon.image)}
              alt=""
              width={28}
              height={28}
              loading="lazy"
              decoding="async"
            />
          ) : (
            <span>{icon.name.charAt(0).toUpperCase()}</span>
          )}
        </span>
      ))}
      {remaining > 0 ? (
        <span className="browse-category__more">+{remaining}</span>
      ) : null}
    </span>
  );
}

function TalentRowIcon({
  talent,
  iconUrl,
}: {
  talent: PresetCategory["talents"][number];
  iconUrl?: (image: string) => string;
}) {
  return (
    <span className="browse-talent__icon" aria-hidden="true">
      {talent.image && iconUrl ? (
        <img
          src={iconUrl(talent.image)}
          alt=""
          width={40}
          height={40}
          loading="lazy"
          decoding="async"
        />
      ) : (
        talent.name.charAt(0).toUpperCase()
      )}
    </span>
  );
}

function SourceBadges({ kinds, categoryId }: { kinds: SourceKind[]; categoryId: string }) {
  const badges = sourceBadges(kinds, categoryId);
  if (badges.length === 0) return null;

  return (
    <span className="browse-category__badges" data-testid={`browse-source-${categoryId}`}>
      {badges.map((badge) => (
        <span
          key={badge.kind}
          className={`browse-badge${badge.optional ? " browse-badge--optional" : ""}`}
        >
          {badge.label}
        </span>
      ))}
    </span>
  );
}

export function CategoryBrowser({
  catalog,
  index,
  context,
  loadCategory,
  initialExpanded,
  viewportHeight,
  iconUrl,
  onCategoryToggle,
  onSelectTalent,
  revealCategoryId,
  revealVersion = 0,
  restoreScrollTop,
  talentLevels,
}: CategoryBrowserProps) {
  const tree = useMemo(() => buildBrowseTree(catalog, index), [catalog, index]);
  const categoryOrder = useMemo(() => flattenCategories(tree), [tree]);
  const categoryById = useMemo(
    () => new Map(categoryOrder.map((category) => [category.id, category])),
    [categoryOrder],
  );

  const [expanded, setExpanded] = useState<Set<string>>(
    () => new Set(initialExpanded ?? []),
  );
  const [bodies, setBodies] = useState<BrowseBodyMap>({});
  const [measuredHeight, setMeasuredHeight] = useState(DEFAULT_VIEWPORT_HEIGHT);
  const [scrollTop, setScrollTop] = useState(0);
  const [activeKey, setActiveKey] = useState<string | undefined>(() =>
    categoryOrder[0] ? categoryNavKey(categoryOrder[0].id) : undefined,
  );

  const rows = useMemo(
    () => buildBrowseRows(tree, { expanded, bodies, context }),
    [tree, expanded, bodies, context],
  );
  const navItems = useMemo(() => buildNavItems(rows), [rows]);
  const totalHeight = browseTotalHeight(rows);

  const scrollerRef = useRef<HTMLDivElement | null>(null);
  const keyboardHintId = useId();
  const bodiesRef = useRef<BrowseBodyMap>(bodies);
  const loaderRef = useRef<BrowseCategoryLoader>(loadCategory);
  const inFlightRef = useRef<Set<string>>(new Set());
  const focusRequestRef = useRef<string | null>(null);
  const revealedRef = useRef<string | null>(null);

  const viewportPx = viewportHeight ?? measuredHeight;

  useEffect(() => {
    bodiesRef.current = bodies;
  }, [bodies]);

  useEffect(() => {
    loaderRef.current = loadCategory;
  }, [loadCategory]);

  const startLoad = useCallback(
    (targetContext: PresetContext, categoryId: string, force = false) => {
      const key = `${targetContext}\u0000${categoryId}`;
      if (inFlightRef.current.has(key)) return;

      const existing = bodiesRef.current[categoryId];
      if (!force && existing?.context === targetContext) return;

      inFlightRef.current.add(key);
      // Switching preset/Adept context keeps the previous ready rows mounted
      // until the replacement bundle resolves; blanking them to a loading line
      // makes an expanded category visibly jump and flicker.
      const placeholder: BrowseBodyState =
        existing?.body.status === "ready"
          ? existing.body
          : { status: "loading" };
      setBodies((previous) => ({
        ...previous,
        [categoryId]: { context: targetContext, body: placeholder },
      }));

      void loaderRef
        .current(targetContext, categoryId)
        .then((result) => {
          const body: BrowseBodyState =
            result.status === "ready" && result.data
              ? {
                  status: "ready",
                  talents: result.data.talents.filter(hasTalentDisplayName),
                }
              : {
                  status: "error",
                  message: result.error?.error ?? `Could not load ${categoryId}.`,
                };
          setBodies((previous) => ({
            ...previous,
            [categoryId]: { context: targetContext, body },
          }));
        })
        .catch((error: unknown) => {
          const message =
            error instanceof Error ? error.message : `Could not load ${categoryId}.`;
          setBodies((previous) => ({
            ...previous,
            [categoryId]: {
              context: targetContext,
              body: { status: "error", message },
            },
          }));
        })
        .finally(() => {
          inFlightRef.current.delete(key);
        });
    },
    [],
  );

  useEffect(() => {
    for (const categoryId of expanded) {
      startLoad(context, categoryId);
    }
  }, [context, expanded, startLoad]);

  useEffect(() => {
    setActiveKey((current) =>
      current && navItems.some((item) => item.key === current)
        ? current
        : navItems[0]?.key,
    );
  }, [navItems]);

  useEffect(() => {
    const element = scrollerRef.current;
    if (!element) return;

    const measure = () => {
      const next = element.clientHeight;
      if (next <= 0) return;
      setMeasuredHeight((previous) => (previous === next ? previous : next));
    };

    measure();
    if (typeof ResizeObserver === "undefined") return;

    const observer = new ResizeObserver(measure);
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    const element = scrollerRef.current;
    if (!element) return;
    if (Math.abs(element.scrollTop - scrollTop) > 1) {
      element.scrollTop = scrollTop;
    }
  }, [scrollTop]);

  useEffect(() => {
    const requested = focusRequestRef.current;
    if (requested === null) return;
    focusRequestRef.current = null;

    const scroller = scrollerRef.current;
    if (!scroller) return;
    const target = Array.from(
      scroller.querySelectorAll<HTMLElement>("[data-nav-key]"),
    ).find((element) => element.dataset.navKey === requested);
    target?.focus();
  }, [activeKey, scrollTop]);

  const windowStart = Math.max(0, scrollTop - OVERSCAN);
  const windowEnd = scrollTop + viewportPx + OVERSCAN;
  const visibleRows = rows.filter(
    (row) => row.top + row.height > windowStart && row.top < windowEnd,
  );

  useEffect(() => {
    if (!revealCategoryId) return;
    setActiveKey(categoryNavKey(revealCategoryId));
    setExpanded((previous) => {
      if (previous.has(revealCategoryId)) return previous;
      const next = new Set(previous);
      next.add(revealCategoryId);
      return next;
    });
  }, [revealCategoryId, revealVersion]);

  // Reveal a deep-linked category by moving the virtualised window to its top.
  // Search used to write `scroller.scrollTop` directly, but a StrictMode effect
  // replay could reset it to this component's initial zero offset before the
  // native scroll event was handled. Keeping the target in component state makes
  // the reveal survive that replay.
  useEffect(() => {
    if (!revealCategoryId) {
      revealedRef.current = null;
      return;
    }

    const revealKey = `${revealCategoryId}\u0000${revealVersion}`;
    if (revealedRef.current === revealKey) return;

    const categoryRow = rows.find(
      (row): row is Extract<BrowseRow, { kind: "category" }> =>
        row.kind === "category" && row.category.id === revealCategoryId,
    );
    if (!categoryRow) return;

    const bodyRow = rows.find(
      (row): row is Extract<BrowseRow, { kind: "body" }> =>
        row.kind === "body" && row.categoryId === revealCategoryId,
    );
    if (
      !expanded.has(revealCategoryId) ||
      bodyRow?.body.status === "loading"
    ) {
      // The expanded body changes the content height. Place the category now,
      // then recompute once the bundle lands so the final clamp is accurate.
      const provisionalMax = Math.max(0, totalHeight - viewportPx);
      setScrollTop(
        Math.min(provisionalMax, Math.max(0, categoryRow.top - TYPE_ROW_HEIGHT)),
      );
      return;
    }

    revealedRef.current = revealKey;
    const maximum = Math.max(0, totalHeight - viewportPx);
    setScrollTop(
      Math.min(maximum, Math.max(0, categoryRow.top - TYPE_ROW_HEIGHT)),
    );
  }, [
    revealCategoryId,
    revealVersion,
    rows,
    totalHeight,
    viewportPx,
    expanded,
  ]);

  useEffect(() => {
    if (restoreScrollTop === null || restoreScrollTop === undefined) return;
    setScrollTop(Math.max(0, restoreScrollTop));
  }, [restoreScrollTop]);

  const resolvedActiveKey = navItems.some((item) => item.key === activeKey)
    ? activeKey
    : navItems[0]?.key;

  const toggleCategory = (categoryId: string) => {
    const willExpand = !expanded.has(categoryId);
    setExpanded((previous) => {
      const next = new Set(previous);
      if (willExpand) {
        next.add(categoryId);
      } else {
        next.delete(categoryId);
      }
      return next;
    });
    setActiveKey(categoryNavKey(categoryId));
    onCategoryToggle?.(categoryId, willExpand);
  };

  const retryCategory = (categoryId: string) => {
    startLoad(context, categoryId, true);
  };

  const moveActiveTo = (item: BrowseNavItem) => {
    setActiveKey(item.key);
    focusRequestRef.current = item.key;

    const targetBottom = item.top + item.height;
    const outsideWindow =
      item.top < scrollTop + 4 || targetBottom > scrollTop + viewportPx - 4;
    if (!outsideWindow) return;

    const maximum = Math.max(0, totalHeight - viewportPx);
    setScrollTop(Math.min(maximum, Math.max(0, item.top - TYPE_ROW_HEIGHT)));
  };

  const handleKeyDown = (event: ReactKeyboardEvent<HTMLDivElement>) => {
    if (event.altKey || event.ctrlKey || event.metaKey) return;

    const navigationKeys = new Set([
      "ArrowDown",
      "ArrowUp",
      "Home",
      "End",
      "PageDown",
      "PageUp",
    ]);
    if (!navigationKeys.has(event.key)) return;

    const currentIndex = navItems.findIndex(
      (item) => item.key === resolvedActiveKey,
    );
    if (currentIndex < 0) return;

    event.preventDefault();
    const pageSize = Math.max(1, Math.floor(viewportPx / TALENT_ROW_HEIGHT));
    let nextIndex = currentIndex;

    switch (event.key) {
      case "ArrowDown":
        nextIndex = Math.min(navItems.length - 1, currentIndex + 1);
        break;
      case "ArrowUp":
        nextIndex = Math.max(0, currentIndex - 1);
        break;
      case "Home":
        nextIndex = 0;
        break;
      case "End":
        nextIndex = navItems.length - 1;
        break;
      case "PageDown":
        nextIndex = Math.min(navItems.length - 1, currentIndex + pageSize);
        break;
      case "PageUp":
        nextIndex = Math.max(0, currentIndex - pageSize);
        break;
    }

    const next = navItems[nextIndex];
    if (next) moveActiveTo(next);
  };

  const handleScroll = (event: ReactUIEvent<HTMLDivElement>) => {
    setScrollTop(event.currentTarget.scrollTop);
  };

  return (
    <section
      className="browse"
      role="region"
      aria-label="Category browser"
      data-preset={index.preset}
      data-adept={index.adept ? "true" : "false"}
    >
      <p className="visually-hidden" id={keyboardHintId}>
        Use the up and down arrow keys to move between categories and visible
        talents. Enter or Space expands a category or opens a talent.
      </p>

      {categoryOrder.length === 0 ? (
        <p className="browse__empty">No categories in this preset.</p>
      ) : (
        <div
          ref={scrollerRef}
          className="browse__scroller"
          data-testid="browse-scroller"
          style={viewportHeight === undefined ? undefined : { height: viewportHeight }}
          onScroll={handleScroll}
          onKeyDown={handleKeyDown}
          aria-describedby={keyboardHintId}
        >
          <div className="browse__spacer" style={{ height: totalHeight }}>
            {visibleRows.map((row) => {
              if (row.kind === "type") {
                return (
                  <div
                    key={row.key}
                    className="browse__row browse-type"
                    style={{ top: row.top, height: row.height }}
                    data-testid={`browse-type-${row.type}`}
                  >
                    <h3 className="browse-type__title">
                      {row.type}
                      <span className="browse-type__count">
                        {row.categoryCount} categories · {row.talentCount} talents
                      </span>
                    </h3>
                  </div>
                );
              }

              if (row.kind === "category") {
                const { category } = row;
                const isExpanded = expanded.has(category.id);
                const badges = sourceBadges(category.sourceKinds, category.id);
                const sourceSummary =
                  badges.length > 0
                    ? `, sources: ${badges.map((badge) => badge.label).join(", ")}`
                    : "";

                return (
                  <div
                    key={row.key}
                    className="browse__row browse-category"
                    style={{ top: row.top, height: row.height }}
                    data-testid={`browse-category-row-${category.id}`}
                  >
                    <button
                      type="button"
                      className="browse-category__toggle"
                      aria-expanded={isExpanded}
                      aria-controls={isExpanded ? bodyDomId(category.id) : undefined}
                      aria-label={`${category.name}, ${category.talentCount} talents${sourceSummary}`}
                      data-category-id={category.id}
                      data-nav-key={categoryNavKey(category.id)}
                      data-testid={`browse-category-${category.id}`}
                      tabIndex={
                        resolvedActiveKey === categoryNavKey(category.id) ? 0 : -1
                      }
                      onFocus={() => setActiveKey(categoryNavKey(category.id))}
                      onClick={() => toggleCategory(category.id)}
                    >
                      <span className="browse-category__chevron" aria-hidden="true">
                        {isExpanded ? "▾" : "▸"}
                      </span>
                      <span className="browse-category__main">
                        <span className="browse-category__topline">
                          <span className="browse-category__name">{category.name}</span>
                          {category.generic ? (
                            <span className="browse-badge browse-badge--generic">
                              Generic
                            </span>
                          ) : null}
                          <SourceBadges
                            kinds={category.sourceKinds}
                            categoryId={category.id}
                          />
                        </span>
                        <span className="browse-category__description">
                          {category.description || `${category.talentCount} talents`}
                        </span>
                      </span>
                      <IconPreview category={category} iconUrl={iconUrl} />
                    </button>
                  </div>
                );
              }

              const category = categoryById.get(row.categoryId);
              return (
                <div
                  key={row.key}
                  id={bodyDomId(row.categoryId)}
                  className="browse__row browse-category__body"
                  style={{ top: row.top, height: row.height }}
                  data-testid={`browse-body-${row.categoryId}`}
                  role="group"
                  aria-label={`${category?.name ?? row.categoryId} talents`}
                  aria-busy={row.body.status === "loading"}
                >
                  {row.body.status === "loading" ? (
                    <p className="browse-category__status" role="status">
                      Loading talents…
                    </p>
                  ) : row.body.status === "error" ? (
                    <div className="browse-category__status" role="alert">
                      <p>{row.body.message}</p>
                      <button
                        type="button"
                        className="browse-category__retry"
                        onClick={() => retryCategory(row.categoryId)}
                      >
                        Retry
                      </button>
                    </div>
                  ) : row.body.talents.length === 0 ? (
                    <p className="browse-category__status">
                      No talents available in this category.
                    </p>
                  ) : (
                    <ul role="list" className="browse-talents">
                      {row.body.talents.map((talent) => {
                        const rawLevel = talentLevels
                          ? talentLevels[talent.id] ?? 0
                          : 0;
                        const content = (
                          <>
                            <TalentRowIcon talent={talent} iconUrl={iconUrl} />
                            <span className="browse-talent__name">{talent.name}</span>
                            {talentLevels ? (
                              <span
                                className="browse-talent__level"
                                aria-label={`talent level ${rawLevel} of ${talent.points}`}
                              >
                                {rawLevel > 0 ? rawLevel : "_"}/{talent.points}
                              </span>
                            ) : null}
                            <span
                              className="browse-talent__mastery"
                              aria-label={`mastery ${talent.mastery}`}
                            >
                              {formatMastery(talent.mastery)}
                            </span>
                          </>
                        );
                        return (
                          <li
                            key={talent.id}
                            className="browse-talent"
                            data-testid={`browse-talent-${talent.id}`}
                          >
                            {onSelectTalent ? (
                              <button
                                type="button"
                                className="browse-talent__open"
                                aria-label={`Open ${talent.name}`}
                                data-nav-key={talentNavKey(talent.id)}
                                tabIndex={
                                  resolvedActiveKey === talentNavKey(talent.id)
                                    ? 0
                                    : -1
                                }
                                onFocus={() =>
                                  setActiveKey(talentNavKey(talent.id))
                                }
                                onClick={() => {
                                  setActiveKey(talentNavKey(talent.id));
                                  onSelectTalent(talent.id, row.categoryId);
                                }}
                              >
                                {content}
                              </button>
                            ) : (
                              <span className="browse-talent__row">{content}</span>
                            )}
                          </li>
                        );
                      })}
                    </ul>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}
    </section>
  );
}
