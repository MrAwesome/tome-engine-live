/**
 * Search screen: preset browsing, fuzzy results, and the shared detail panel.
 *
 * Preset mode loads category bundles and never posts a character snapshot.
 * Advanced display may post `/talents` with the preset's synthetic render
 * context. Character mode adds scope filtering and renders descriptions with
 * the latest snapshot context.
 *
 * Routing (T4.13): `#/talent/<id>` opens a talent inside its category and
 * `#/search/category/<path>` opens a category. Every committed selection pushes
 * a history entry, so Back returns to the previous results and scroll position.
 * Desktop and wide tablet show the list beside the detail; the compact layout
 * keeps both panes mounted and hides one so scroll state survives Back.
 */

import {
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
  type KeyboardEvent as ReactKeyboardEvent,
} from "react";

import { useBuilderState } from "../builder-state";
import { makeCategoryIdResolver } from "../category-lookup";
import {
  categoryHref,
  categoryPathFromHash,
  navigate,
  searchHref,
  talentHref,
  talentIdFromHash,
  talentsCategoryHref,
  talentsTalentHref,
  useHashLocation,
} from "../router";
import {
  CategoryBrowser,
  typeLabel,
} from "../../features/search/browse";
import {
  CategoryDetailPanel,
  mechanicsFromDescription,
  talentImageUrl,
  type ContextMenuAction,
  type DetailTalent,
} from "../../features/search/detail";
import {
  buildTalentBoard,
  exactMasteryOp,
  learnCategoryOp,
  planTalentPoint,
  refundMasteryOp,
  resetCategoryOp,
  trainMasteryOp,
} from "../../features/talents/model";
import {
  adeptContextKey,
  engineKeyOf,
  loadPresetRenderContext,
} from "../../data/presets";
import {
  AdeptToggle,
  SearchScopeControls,
  buildSearchAvailability,
  categoryMatchesScope,
  hasTalentDisplayName,
  talentMatchesScope,
  useSearchScope,
} from "../../features/search/filters";
import type { SearchHit } from "../../features/search/index/types";
import { SearchResults } from "../../features/search/results";
import { showToast } from "../../components/toast/toast";
import { presetLabel } from "../../components/preset-selector";
import { ApiError, normalizeApiError, postTalent } from "../../lib/api";
import { copyText } from "../../lib/clipboard";
import type {
  Catalog,
  CharacterDoc,
  Snapshot,
} from "../../lib/types";

const COMPACT_QUERY = "(max-width: 900px)";

/** A rendered category belongs to exactly one category + context key. */
interface DetailView {
  key: string;
  categoryId: string;
  talents: DetailTalent[];
  error: string | null;
}

/**
 * Context-sensitive detail identity.
 *
 * Preset Adept changes `presetContext`; a loaded character's Adept toggle
 * changes the document, and therefore `docHash`. Both must invalidate the
 * rendered description so an old value is never shown as the new context's.
 */
function detailKeyFor(
  categoryId: string | null,
  presetContext: ReturnType<typeof useBuilderState>["presetContext"],
  docHash: string | null,
  ownerName: string,
): string | null {
  if (!categoryId) return null;
  return `${categoryId}::${presetContext}::${docHash ?? "preset"}::${ownerName}`;
}

const OFFLINE_DETAIL = "Descriptions unavailable while the backend is offline.";
const MISMATCH_DETAIL = "This character tool needs a matching game version.";
const EARLY_MID_OFFLINE =
  "Early Game and Mid Game presets need the backend. Switch to Late Game.";

const BACKEND_FAILURE_STATUSES = new Set([0, 502, 503, 504]);
const BACKEND_FAILURE_CODES = new Set([
  "network_error",
  "timeout",
  "worker_unavailable",
]);

/** True when a failed request likely means the backend itself is unreachable. */
function isBackendFailure(error: unknown): boolean {
  if (error instanceof ApiError) {
    return (
      BACKEND_FAILURE_STATUSES.has(error.status) ||
      BACKEND_FAILURE_CODES.has(error.code)
    );
  }
  return BACKEND_FAILURE_CODES.has(normalizeApiError(error).code);
}

/** Buttons the results pane exposes to arrow-key navigation, in DOM order. */
const RESULT_ENTRY_SELECTOR = ".results__row-main, .results__category";
const RESULT_FOCUSABLE_SELECTOR =
  'button:not([disabled]), a[href], input:not([disabled]), [tabindex]:not([tabindex="-1"])';

function visibleFocusables(
  container: HTMLElement,
  selector: string,
): HTMLElement[] {
  return Array.from(
    container.querySelectorAll<HTMLElement>(selector),
  ).filter((element) => !element.closest("[hidden]"));
}

function resultFocusables(container: HTMLElement | null): HTMLElement[] {
  if (!container) return [];
  // Prefer the actual search entries: a grouped header's "Open category" button
  // precedes its rows but should not be what the first ArrowDown lands on.
  const entries = visibleFocusables(container, RESULT_ENTRY_SELECTOR);
  return entries.length > 0
    ? entries
    : visibleFocusables(container, RESULT_FOCUSABLE_SELECTOR);
}

function categoryName(catalog: Catalog | null, categoryId: string): string {
  return (
    catalog?.categories.find((category) => category.id === categoryId)?.name ??
    categoryId
  );
}

/** Category label matches Browse's `browse-category__name` (index first). */
function browseCategoryName(
  catalog: Catalog | null,
  index: ReturnType<typeof useBuilderState>["presetIndex"],
  categoryId: string,
): string {
  return (
    index?.categories.find((category) => category.id === categoryId)?.name ||
    categoryName(catalog, categoryId)
  );
}

/** Category group label ("Demented"), matching Browse's type grouping. */
function browseCategoryType(
  catalog: Catalog | null,
  index: ReturnType<typeof useBuilderState>["presetIndex"],
  categoryId: string,
): string {
  const entry = index?.categories.find((category) => category.id === categoryId);
  const meta = catalog?.categories.find((category) => category.id === categoryId);
  return typeLabel(entry?.type || meta?.type || "");
}

function hitFromCatalog(catalog: Catalog, talentId: string): SearchHit | null {
  const talent = catalog.talents.find((entry) => entry.id === talentId);
  if (!talent) return null;
  return {
    kind: "talent",
    id: talent.id,
    label: talent.name,
    categoryId: talent.categoryId,
    categoryName: categoryName(catalog, talent.categoryId),
    score: 1,
    match: "exact",
    matchedField: "name",
  };
}

/**
 * The talent a category opens to. The detail pane sorts by tier, so the lowest
 * tier is the first visible section. Unnamed internal talents never reach the
 * catalog, so they cannot be selected here.
 */
function firstTalentHitForCategory(
  catalog: Catalog | null,
  categoryId: string,
): SearchHit | null {
  if (!catalog) return null;
  const category = catalog.categories.find((entry) => entry.id === categoryId);
  const ids = new Set(category?.talentIds ?? []);
  const candidates = catalog.talents.filter(
    (talent) => talent.categoryId === categoryId || ids.has(talent.id),
  );
  const first = candidates.sort((left, right) => {
    const tier =
      (left.tier ?? Number.POSITIVE_INFINITY) -
      (right.tier ?? Number.POSITIVE_INFINITY);
    return tier !== 0 ? tier : left.name.localeCompare(right.name);
  })[0];
  return first ? hitFromCatalog(catalog, first.id) : null;
}

function detailFromPreset(
  catalog: Catalog | null,
  categoryId: string,
  talent: {
    id: string;
    name: string;
    description: string;
    points: number;
    rawLevel: number;
    effectiveLevel: number;
    mastery: number;
    image?: string;
    warnings?: string[];
  },
): DetailTalent {
  return {
    id: talent.id,
    name: talent.name,
    categoryId,
    categoryName: categoryName(catalog, categoryId),
    description: talent.description,
    tier: catalog?.talents.find((entry) => entry.id === talent.id)?.tier,
    points: talent.points,
    rawLevel: 0,
    mastery: talent.mastery,
    image: talent.image,
    warnings: talent.warnings,
  };
}

/** Load the whole category, then map its preset bundle to detail talents. */
async function loadPresetCategoryDetail(
  loadCategory: ReturnType<typeof useBuilderState>["loadPresetCategory"],
  context: ReturnType<typeof useBuilderState>["presetContext"],
  catalog: Catalog | null,
  categoryId: string,
): Promise<DetailTalent[]> {
  const result = await loadCategory(context, categoryId);
  if (result.status !== "ready") return [];
  return result.data.talents
    .filter(hasTalentDisplayName)
    .map((talent) => detailFromPreset(catalog, categoryId, talent));
}

/**
 * Preset browsing shows the five-value advanced display against the preset's
 * synthetic context. It needs the backend; offline static bundles keep the
 * single fixed-level description.
 */
async function loadPresetPointDetail(
  catalog: Catalog | null,
  context: ReturnType<typeof useBuilderState>["presetContext"],
  presetIndex: ReturnType<typeof useBuilderState>["presetIndex"],
  adept: boolean,
  characterName: string,
  talents: readonly DetailTalent[],
): Promise<DetailTalent[]> {
  if (talents.length === 0) return [];

  // The index can still describe the previous Adept context while the new
  // index loads. The synthetic player/derived context is shared between a
  // preset and its Adept variant, so the previous index is safe to reuse for
  // the same preset as long as `adept` comes from the current toggle (not the
  // index). A previous preset must never be reused.
  const indexContext =
    presetIndex?.context !== undefined &&
    (adeptContextKey(presetIndex.preset, false) === context ||
      adeptContextKey(presetIndex.preset, true) === context)
      ? presetIndex.context
      : null;
  const renderContext = indexContext
    ? { context: indexContext, adept }
    : await loadPresetRenderContext(
        context,
        catalog ? engineKeyOf(catalog.engine) : undefined,
      );
  return Promise.all(
    talents.map(async (base) => {
      if (base.mastery === undefined) return base;
      try {
        const result = await postTalent(base.id, {
          player: renderContext.context.player,
          derived: renderContext.context.derived,
          mastery: base.mastery,
          raw_level: 0,
          show_points: true,
          adept,
          character_name: characterName,
        });
        return {
          ...base,
          description: result.description,
          rawLevel: 0,
          warnings: result.warnings,
          mechanics: mechanicsFromDescription(result),
          adept: result.adept ?? adept,
        };
      } catch {
        // The static/preset description is still useful when the point render
        // is unavailable (old backend, render failure, etc.).
        return base;
      }
    }),
  );
}

async function loadCharacterDetail(
  catalog: Catalog | null,
  doc: CharacterDoc,
  snapshot: Snapshot,
  talents: readonly DetailTalent[],
  adept: boolean,
  characterName: string,
): Promise<DetailTalent[]> {
  const categoryId = talents[0]?.categoryId;
  if (!categoryId) return [];

  const category = catalog?.categories.find(
    (entry) => entry.id === categoryId,
  );
  const known = snapshot.known.categories[categoryId];
  const mastery =
    doc.overrides.mastery[categoryId] ??
    known?.mastery ??
    category?.commonMasteries[0] ??
    1;

  return Promise.all(
    talents.map(async (base) => {
      const raw = snapshot.known.talents[base.id] ?? 0;
      const effective = snapshot.effectiveLevels[base.id] ?? raw * mastery;
      try {
        const result = await postTalent(base.id, {
          player: snapshot.context.player,
          derived: snapshot.context.derived,
          mastery,
          raw_level: raw,
          effective_level: effective,
          show_points: true,
          adept,
          character_name: characterName,
        });
        return {
          ...base,
          name: result.name,
          description: result.description,
          rawLevel: raw,
          mastery,
          warnings: result.warnings,
          mechanics: mechanicsFromDescription(result),
          adept: result.adept ?? adept,
        };
      } catch (error) {
        // A connection failure must reach the screen so it can re-probe
        // `/health`; render-only failures keep the preset description.
        if (isBackendFailure(error)) throw error;
        return { ...base, mastery };
      }
    }),
  );
}

function filterCatalogForScope(
  catalog: Catalog,
  availability: ReturnType<typeof buildSearchAvailability>,
): Catalog {
  if (availability.scope === "all") return catalog;
  const categories = catalog.categories.filter((category) =>
    categoryMatchesScope(availability, category.id),
  );
  const categoryIds = new Set(categories.map((category) => category.id));
  return {
    ...catalog,
    categories,
    talents: catalog.talents.filter((talent) =>
      categoryIds.has(talent.categoryId) &&
      talentMatchesScope(availability, talent),
    ),
  };
}

/** Compact (single-pane) layout: one CSS breakpoint shared with screens.css. */
function useCompactLayout(): boolean {
  const [compact, setCompact] = useState(() => {
    if (typeof window === "undefined" || typeof window.matchMedia !== "function") {
      return false;
    }
    return window.matchMedia(COMPACT_QUERY).matches;
  });

  useEffect(() => {
    if (typeof window === "undefined" || typeof window.matchMedia !== "function") {
      return undefined;
    }
    const media = window.matchMedia(COMPACT_QUERY);
    const onChange = () => setCompact(media.matches);
    onChange();
    if (typeof media.addEventListener === "function") {
      media.addEventListener("change", onChange);
      return () => media.removeEventListener("change", onChange);
    }
    media.addListener(onChange);
    return () => media.removeListener(onChange);
  }, []);

  return compact;
}

function restoreWindowScroll(top: number): void {
  if (typeof window === "undefined") return;
  const apply = () => {
    try {
      window.scrollTo(0, top);
    } catch {
      // jsdom has no layout; the state assertions still cover the flow.
    }
  };
  if (typeof window.requestAnimationFrame === "function") {
    window.requestAnimationFrame(apply);
  } else {
    apply();
  }
}

interface SearchScrollSnapshot {
  /** Virtualised Browse scroller offset. */
  browse?: number;
  /** Page offset of the fuzzy result list. */
  results?: number;
}

interface SearchHistoryState {
  searchScroll?: SearchScrollSnapshot;
  /** Monotonic app entry index; 0 means this was the first builder entry. */
  searchEntryIndex?: number;
  /** A talent opened from Browse must not re-scroll a list already in view. */
  suppressBrowseReveal?: boolean;
  [key: string]: unknown;
}

function readHistoryState(): SearchHistoryState {
  if (typeof window === "undefined") return {};
  const state = window.history.state;
  return state && typeof state === "object"
    ? (state as SearchHistoryState)
    : {};
}

function readSearchScroll(): SearchScrollSnapshot | null {
  const snapshot = readHistoryState().searchScroll;
  if (!snapshot) return null;
  return snapshot.browse === undefined && snapshot.results === undefined
    ? null
    : snapshot;
}

/** Save an offset on the *current* entry before pushing the detail entry. */
function writeSearchScroll(patch: SearchScrollSnapshot): void {
  if (typeof window === "undefined") return;
  const state = readHistoryState();
  window.history.replaceState(
    { ...state, searchScroll: { ...state.searchScroll, ...patch } },
    "",
  );
}

function readSearchEntryIndex(): number {
  const index = readHistoryState().searchEntryIndex;
  return typeof index === "number" ? index : 0;
}

function stampCurrentEntry(): void {
  if (typeof window === "undefined") return;
  if (typeof readHistoryState().searchEntryIndex === "number") return;
  window.history.replaceState(
    { ...readHistoryState(), searchEntryIndex: 0 },
    "",
  );
}

type NotFoundLink =
  | { kind: "talent"; id: string }
  | { kind: "category"; path: string };

export function SearchScreen() {
  const {
    catalog,
    catalogState,
    presetIndex,
    presetState,
    presetContext,
    preset,
    adept,
    setAdept,
    setPreset,
    loadPresetCategory,
    character,
    characterStore,
    snapshot,
    snapshotStale,
    fuzzyIndex,
    settings,
    backendStatus,
    staticContexts,
    engineMismatch,
    reportBackendFailure,
  } = useBuilderState();
  const { scope, setScope } = useSearchScope(character.doc, {
    defaultScope: settings.defaultSearchScope,
  });
  const inputId = useId();
  const inputRef = useRef<HTMLInputElement | null>(null);
  const browseRef = useRef<HTMLDivElement | null>(null);
  const resultsRef = useRef<HTMLDivElement | null>(null);
  const backButtonRef = useRef<HTMLButtonElement | null>(null);
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState<SearchHit | null>(null);
  const [detailView, setDetailView] = useState<DetailView | null>(null);
  const detailRequestsRef = useRef(
    new Map<string, Promise<DetailTalent[]>>(),
  );
  const activeDetailKeyRef = useRef<string | null>(null);
  const [notFound, setNotFound] = useState<NotFoundLink | null>(null);
  const [historyScroll, setHistoryScroll] = useState<SearchScrollSnapshot | null>(
    null,
  );
  const [browseCategoryId, setBrowseCategoryId] = useState<string | null>(null);
  const [browseTalentId, setBrowseTalentId] = useState<string | null>(null);
  /**
   * Category the left panel should reveal. Only deep links and category opens
   * set it; clicking a talent row must not move a list that is already in view.
   */
  const [browseRevealCategoryId, setBrowseRevealCategoryId] = useState<
    string | null
  >(null);
  const [browseRevealVersion, setBrowseRevealVersion] = useState(0);
  const location = useHashLocation();
  const compact = useCompactLayout();
  const detailOwnerName = (
    character.doc?.name?.trim() || presetLabel(preset)
  ).slice(0, 100);

  const deepTalentId = talentIdFromHash(location);
  const deepCategoryPath = categoryPathFromHash(location);
  const deepQuery = location.query.get("q");
  const detailCategoryId = selected?.categoryId ?? null;
  const detailKey = detailKeyFor(
    detailCategoryId,
    presetContext,
    character.docHash,
    detailOwnerName,
  );
  // Snapshot identity changes after every refetch (including the one a point or
  // Adept edit schedules). Key the detail effect on the render inputs instead,
  // so an unchanged snapshot cannot trigger a second render for the same edit.
  const snapshotSignature = useMemo(
    () =>
      snapshot
        ? `${snapshot.contextKey}:${JSON.stringify(snapshot.known)}:${JSON.stringify(
            snapshot.effectiveLevels,
          )}`
        : "preset",
    [snapshot],
  );

  useEffect(() => {
    activeDetailKeyRef.current = detailKey;
  }, [detailKey]);

  useEffect(() => {
    stampCurrentEntry();
  }, []);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "/" || event.defaultPrevented) return;
      const target = event.target as HTMLElement | null;
      if (
        target &&
        (target.tagName === "INPUT" ||
          target.tagName === "TEXTAREA" ||
          target.tagName === "SELECT" ||
          target.isContentEditable)
      ) {
        return;
      }
      event.preventDefault();
      inputRef.current?.focus();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const availability = useMemo(
    () => (catalog ? buildSearchAvailability(catalog, character.doc, scope) : null),
    [catalog, character.doc, scope],
  );
  const characterBoard = useMemo(
    () =>
      catalog && snapshot && character.doc
        ? buildTalentBoard(catalog, snapshot, character.doc)
        : null,
    [catalog, snapshot, character.doc],
  );
  const visibleCatalog = useMemo(
    () => (catalog && availability ? filterCatalogForScope(catalog, availability) : catalog),
    [catalog, availability],
  );
  const visibleIndex = useMemo(() => {
    if (!presetIndex || !availability) return presetIndex;
    return {
      ...presetIndex,
      categories: presetIndex.categories.filter((category) =>
        categoryMatchesScope(availability, category.id),
      ),
    };
  }, [presetIndex, availability]);

  /**
   * Resolve the hash into screen state.
   *
   * `#/talent/<id>` opens the talent inside its category; `?q=` additionally
   * restores the result list that produced the selection. Unknown talent and
   * category links clear the previous state and show a not-found message.
   * `#/search/category/<path>` opens that category. Scroll offsets come from the
   * history entry, so Back restores the list (including Browse's own scroller).
   */
  useEffect(() => {
    if (!catalog) return;

    const savedScroll = readSearchScroll();
    setHistoryScroll(savedScroll);
    const suppressBrowseReveal =
      readHistoryState().suppressBrowseReveal === true;

    if (deepTalentId) {
      const hit = hitFromCatalog(catalog, deepTalentId);
      if (!hit) {
        setQuery("");
        setSelected(null);
        setDetailView(null);
        setBrowseCategoryId(null);
        setBrowseTalentId(null);
        setBrowseRevealCategoryId(null);
        setNotFound({ kind: "talent", id: deepTalentId });
        return;
      }

      setNotFound(null);
      setQuery(deepQuery ?? "");
      // Keep the owning category even for result-list deep links, so clearing
      // the query lands on the talent inside its expanded category.
      setBrowseCategoryId(hit.categoryId);
      setBrowseTalentId(hit.id);
      setBrowseRevealCategoryId(
        suppressBrowseReveal ? null : hit.categoryId,
      );
      setSelected((current) => (current?.id === hit.id ? current : hit));
      return;
    }

    if (deepCategoryPath !== null) {
      const resolve = makeCategoryIdResolver(catalog);
      const categoryId = resolve(deepCategoryPath);
      if (!categoryId) {
        setQuery("");
        setSelected(null);
        setDetailView(null);
        setBrowseCategoryId(null);
        setBrowseTalentId(null);
        setBrowseRevealCategoryId(null);
        setNotFound({ kind: "category", path: deepCategoryPath });
        return;
      }

      setNotFound(null);
      setQuery("");
      // A category result opens with its first talent selected. Keep that
      // selection through the history entry the click just pushed; a direct
      // category deep link still starts on the category pane.
      setSelected((current) =>
        current?.categoryId === categoryId ? current : null,
      );
      setDetailView(null);
      setBrowseCategoryId(categoryId);
      setBrowseTalentId(null);
      setBrowseRevealCategoryId(categoryId);
      return;
    }

    setNotFound(null);
    setQuery(deepQuery ?? "");
    setSelected(null);
    setDetailView(null);
    setBrowseCategoryId(null);
    setBrowseTalentId(null);
    setBrowseRevealCategoryId(null);
  }, [catalog, deepTalentId, deepCategoryPath, deepQuery]);

  const openTalent = (hit: SearchHit) => {
    setNotFound(null);
    setSelected(hit);
  };

  const browseScroller = () =>
    browseRef.current?.querySelector<HTMLElement>(
      '[data-testid="browse-scroller"]',
    ) ?? null;

  /** Persist the list offset on the entry we are about to leave. */
  const rememberListScroll = (view: "results" | "browse") => {
    if (typeof window === "undefined") return;
    if (view === "browse") {
      const scroller = browseScroller();
      writeSearchScroll({ browse: scroller?.scrollTop ?? 0 });
      return;
    }
    const container = resultsRef.current;
    const local = container?.scrollTop ?? 0;
    writeSearchScroll({ results: local > 0 ? local : window.scrollY });
  };

  const pushEntry = (
    href: string,
    options: { suppressBrowseReveal?: boolean } = {},
  ) => {
    navigate(href, {
      state: {
        searchEntryIndex: readSearchEntryIndex() + 1,
        ...(options.suppressBrowseReveal
          ? { suppressBrowseReveal: true }
          : {}),
      },
    });
  };

  /**
   * Copy a page-native link as a full URL.
   *
   * Copy is an action, not a navigation: it never pushes a history entry.
   */
  const copyDeepLink = async (href: string) => {
    const url = new URL(href, window.location.href).toString();
    const result = await copyText(url);
    if (result.ok) {
      showToast("Link copied.", { tone: "success" });
      return;
    }
    showToast("Couldn't copy link.", { tone: "error" });
    // Both clipboard paths failed. Expose the link so it can be selected and
    // copied by hand; this is not a navigation.
    if (typeof window !== "undefined" && typeof window.prompt === "function") {
      window.prompt("Copy this link", result.text);
    }
  };

  const commitTalent = (hit: SearchHit, from: "results" | "browse") => {
    rememberListScroll(from === "browse" ? "browse" : "results");
    openTalent(hit);
    setBrowseCategoryId(hit.categoryId);
    setBrowseTalentId(hit.id);
    pushEntry(talentHref(hit.id, from === "results" ? query : ""), {
      suppressBrowseReveal: from === "browse",
    });
  };

  const focusBrowseCategory = (categoryId: string) => {
    setBrowseRevealCategoryId(categoryId);
    setBrowseRevealVersion((version) => version + 1);
  };

  const openCategory = (categoryId: string) => {
    rememberListScroll(query.trim() ? "results" : "browse");
    const first = firstTalentHitForCategory(catalog, categoryId);
    setNotFound(null);
    setQuery("");
    setSelected(first);
    setDetailView(null);
    setBrowseCategoryId(categoryId);
    setBrowseTalentId(first?.id ?? null);
    focusBrowseCategory(categoryId);
    pushEntry(categoryHref(categoryId));
  };

  const closeDetail = () => {
    // Match browser Back when this entry was pushed from another builder entry.
    if (typeof window !== "undefined" && readSearchEntryIndex() > 0) {
      window.history.back();
      return;
    }
    setSelected(null);
    setDetailView(null);
    setNotFound(null);
    navigate(searchHref(query), {
      replace: true,
      state: { searchEntryIndex: 0 },
    });
  };

  const updateQuery = (next: string) => {
    const current = selected;
    setNotFound(null);
    setQuery(next);
    setSelected(null);
    setDetailView(null);
    if (!next.trim()) {
      // Clearing the query returns to Browse, keeping the selected talent's
      // category (and its entry) in view.
      setBrowseCategoryId(current?.categoryId ?? browseCategoryId);
      setBrowseTalentId(current?.id ?? browseTalentId);
    } else {
      setBrowseCategoryId(null);
      setBrowseTalentId(null);
    }
    if (typeof window !== "undefined") {
      // Typing is not a selection: replace the current entry so Back still
      // returns to the result list that predated this search.
      window.history.replaceState(readHistoryState(), "", searchHref(next));
    }
  };

  useEffect(() => {
    if (!detailCategoryId || !catalog || !detailKey) return undefined;
    const categoryId = detailCategoryId;

    if (backendStatus === "unknown") {
      return undefined;
    }

    if (backendStatus === "down") {
      setDetailView({
        key: detailKey,
        categoryId,
        talents: [],
        error: OFFLINE_DETAIL,
      });
      return undefined;
    }

    if (engineMismatch) {
      setDetailView({
        key: detailKey,
        categoryId,
        talents: [],
        error: MISMATCH_DETAIL,
      });
      return undefined;
    }

    let cancelled = false;
    setDetailView((current) =>
      current && current.key === detailKey && current.error
        ? { ...current, error: null }
        : current,
    );

    // A changed document makes the previous snapshot stale immediately. Rendering
    // character detail from it would use effective levels from before the edit
    // (Adept is folded into `effective_level`, so the `adept` flag alone cannot
    // correct them). Keep the previous detail visible until the fresh snapshot
    // lands.
    if (character.doc && snapshot && snapshotStale) return undefined;

    let pending = detailRequestsRef.current.get(detailKey);
    if (!pending) {
      const created = (async () => {
        const preset = await loadPresetCategoryDetail(
          loadPresetCategory,
          presetContext,
          catalog,
          categoryId,
        );
        if (character.doc && snapshot) {
          const characterDetail = await loadCharacterDetail(
            catalog,
            character.doc,
            snapshot,
            preset,
            adept,
            detailOwnerName,
          );
          if (characterDetail.length > 0) return characterDetail;
        }
        if (!character.doc && backendStatus === "up" && preset.length > 0) {
          try {
            return await loadPresetPointDetail(
              catalog,
              presetContext,
              presetIndex,
              adept,
              detailOwnerName,
              preset,
            );
          } catch {
            // The static/preset descriptions are still useful when the point
            // render is unavailable (old backend, render failure, etc.).
            return preset;
          }
        }
        return preset;
      })();
      detailRequestsRef.current.set(detailKey, created);
      const clear = () => {
        if (detailRequestsRef.current.get(detailKey) === created) {
          detailRequestsRef.current.delete(detailKey);
        }
      };
      void created.then(clear, clear);
      pending = created;
    }

    void pending.then(
      (resolved) => {
        // The key, not just the effect cleanup, decides whether this result is
        // still current. An old context resolving late must be discarded.
        if (cancelled || activeDetailKeyRef.current !== detailKey) return;
        setDetailView({
          key: detailKey,
          categoryId,
          talents: resolved,
          error: resolved.length > 0 ? null : "No description available.",
        });
      },
      (error: unknown) => {
        if (cancelled || activeDetailKeyRef.current !== detailKey) return;
        setDetailView({
          key: detailKey,
          categoryId,
          talents: [],
          error: "Could not load this description.",
        });
        if (isBackendFailure(error)) reportBackendFailure();
      },
    );

    return () => {
      cancelled = true;
    };
  }, [
    detailCategoryId,
    detailKey,
    presetContext,
    presetIndex,
    catalog,
    snapshotSignature,
    snapshotStale,
    adept,
    loadPresetCategory,
    backendStatus,
    engineMismatch,
    reportBackendFailure,
  ]);

  /** Restore the fuzzy result list offset recorded on this history entry. */
  useEffect(() => {
    if (historyScroll?.results === undefined) return;
    if (!query.trim()) return;
    const top = historyScroll.results;
    restoreWindowScroll(top);
    const container = resultsRef.current;
    if (!container) return;
    container.scrollTop = top;
    container.dataset.restoredScroll = String(top);
  }, [historyScroll]);

  /**
   * Restore the virtualised Browse list offset recorded on a Back entry.
   *
   * Fresh category/talent deep links are revealed by `CategoryBrowser` itself
   * (`revealCategoryId`/`revealTalentId`), so its virtualised scroll state owns
   * the jump instead of an external DOM write.
   */
  useEffect(() => {
    if (historyScroll?.browse === undefined) return;

    const scroller = browseScroller();
    if (!scroller) return;

    scroller.scrollTop = historyScroll.browse;
    scroller.dataset.restoredScroll = String(historyScroll.browse);
  }, [historyScroll, visibleCatalog, visibleIndex, query]);

  useEffect(() => {
    if (compact && selected) backButtonRef.current?.focus();
  }, [compact, selected?.id]);

  const hits = useMemo(() => {
    if (!fuzzyIndex || !query.trim() || !availability) return [];
    const images = new Map(
      (catalog?.talents ?? []).map((talent) => [talent.id, talent.image]),
    );
    return fuzzyIndex
      .search(query, { limit: 150 })
      .filter((hit) =>
        hit.kind === "category"
          ? categoryMatchesScope(availability, hit.categoryId)
          : talentMatchesScope(availability, hit),
      )
      .map((hit) =>
        hit.kind === "talent" && images.get(hit.id)
          ? { ...hit, image: images.get(hit.id) }
          : hit,
      );
  }, [fuzzyIndex, query, availability, catalog]);

  const detailOpen = Boolean(selected);
  const detailVisible = detailOpen || notFound !== null;
  const showDetailPane = detailVisible || Boolean(query.trim());
  const contextIsStatic = staticContexts.includes(presetContext);
  const contextUnavailable = backendStatus === "down" && !contextIsStatic;
  const detailMatches = detailView !== null && detailView.key === detailKey;
  const retainedDetail =
    detailView !== null &&
    detailCategoryId !== null &&
    detailView.categoryId === detailCategoryId &&
    detailView.talents.length > 0;
  // While a recalculation is in flight, keep the previous descriptions of the
  // same category visible; only an empty pane shows the loading status.
  const panelTalents =
    detailView !== null && (detailMatches || retainedDetail)
      ? detailView.talents
      : [];
  const panelError = detailMatches ? detailView.error : null;
  const panelLoading =
    detailKey !== null &&
    !detailMatches &&
    panelTalents.length === 0;

  /** ArrowDown in the query box enters the result list at the first row. */
  const onSearchKeyDown = (event: ReactKeyboardEvent<HTMLInputElement>) => {
    if (
      event.key !== "ArrowDown" ||
      event.altKey ||
      event.ctrlKey ||
      event.metaKey
    ) {
      return;
    }
    const container = resultsRef.current;
    // Browse marks the clicked/arrow-selected row with a roving tabindex, so
    // entering the list lands on that row instead of the first visible one.
    const selected = container?.querySelector<HTMLElement>(
      '[data-nav-key][tabindex="0"]',
    );
    const target =
      selected && !selected.closest("[hidden]")
        ? selected
        : resultFocusables(container)[0];
    if (!target) return;
    event.preventDefault();
    target.focus();
  };

  /**
   * Arrow keys step through the rendered results. Nested lists (Browse, a
   * result's category link) handle their own keys first and mark the event, so
   * this only moves focus when the active element is one of these buttons.
   */
  const onResultsKeyDown = (event: ReactKeyboardEvent<HTMLDivElement>) => {
    if (event.defaultPrevented) return;
    if (event.altKey || event.ctrlKey || event.metaKey) return;
    if (event.key !== "ArrowDown" && event.key !== "ArrowUp") return;

    const items = resultFocusables(event.currentTarget);
    const index = items.indexOf(document.activeElement as HTMLElement);
    if (index < 0) return;

    const down = event.key === "ArrowDown";
    const next = items[index + (down ? 1 : -1)];
    if (next) {
      event.preventDefault();
      next.focus();
    }
  };

  /**
   * Browse consumes ArrowUp itself, so leaving the first entry for the query box
   * has to run before the nested list sees the key. This also covers an empty
   * query box, where the results pane is showing Browse instead of hits.
   */
  const onResultsKeyDownCapture = (
    event: ReactKeyboardEvent<HTMLDivElement>,
  ) => {
    if (event.key !== "ArrowUp") return;
    if (event.altKey || event.ctrlKey || event.metaKey) return;

    const [first] = resultFocusables(event.currentTarget);
    if (!first || first !== document.activeElement) return;
    event.preventDefault();
    event.stopPropagation();
    inputRef.current?.focus();
  };

  const categoryMenuActions = (categoryId: string): ContextMenuAction[] => {
    const actions: ContextMenuAction[] = [];
    const category = characterBoard?.categoryById[categoryId];

    if (character.doc && characterBoard && category) {
      if (!category.known) {
        actions.push({
          id: `learn-category-${category.id}`,
          label: "Learn category",
          onSelect: () => characterStore.append(learnCategoryOp(category.id)),
        });
      } else {
        if (category.canTrainMastery) {
          const op = trainMasteryOp(category);
          if (op) {
            actions.push({
              id: `invest-category-${category.id}`,
              label: "Invest cat point (+0.2)",
              onSelect: () => characterStore.append(op),
            });
          }
        }
        const refund = refundMasteryOp(category);
        if (refund) {
          actions.push({
            id: `refund-category-${category.id}`,
            label: "Refund cat point (-0.2)",
            onSelect: () => characterStore.append(refund),
          });
        }
        actions.push({
          id: `exact-mastery-${category.id}`,
          label: "Set exact mastery",
          kind: "number",
          value: category.mastery,
          min: 0,
          max: 5,
          step: 0.05,
          onSubmit: (mastery) => {
            const op = exactMasteryOp(category.id, mastery);
            if (op) characterStore.append(op);
          },
        });
        if (category.canReset) {
          actions.push({
            id: `reset-category-${category.id}`,
            label: "Reset category",
            onSelect: () =>
              characterStore.append(resetCategoryOp(category.id)),
          });
        }
      }
    }

    actions.push(
      {
        id: "copy-category-link",
        label: "Copy deep link",
        onSelect: () => {
          void copyDeepLink(categoryHref(categoryId));
        },
      },
      {
        id: "view-category-in-talents",
        label: "View in Talents page",
        onSelect: () => navigate(talentsCategoryHref(categoryId)),
      },
    );
    return actions;
  };

  const talentMenuActions = (talent: DetailTalent): ContextMenuAction[] => {
    const actions: ContextMenuAction[] = [];
    const view = characterBoard?.talentById[talent.id];

    if (character.doc && characterBoard && snapshot && view) {
      if (view.raw <= 0) {
        actions.push({
          id: `learn-talent-${talent.id}`,
          label: "Learn talent",
          onSelect: () =>
            characterStore.append({
              op: "learn_talent",
              id: talent.id,
              level: 1,
            }),
        });
      } else {
        const addPlan = planTalentPoint(view, "add");
        actions.push({
          id: `add-point-${talent.id}`,
          label: "Add 1 point",
          disabled: addPlan.op === null,
          onSelect: () => {
            if (addPlan.op) characterStore.append(addPlan.op);
          },
        });
        const removePlan = planTalentPoint(view, "remove");
        actions.push({
          id: `remove-point-${talent.id}`,
          label: "Remove 1 point",
          disabled: removePlan.op === null,
          onSelect: () => {
            if (removePlan.op) characterStore.append(removePlan.op);
          },
        });
      }
    }

    actions.push(
      {
        id: "copy-talent-link",
        label: "Copy deep link",
        onSelect: () => {
          void copyDeepLink(talentHref(talent.id));
        },
      },
      {
        id: "view-talent-in-talents",
        label: "View in Talents page",
        onSelect: () => navigate(talentsTalentHref(talent.id)),
      },
    );
    return actions;
  };

  return (
    <section className="screen search-screen" aria-label="Search">
      <header className="screen__header search-screen__header">
        <div className="search-screen__controls">
          <div className="search-screen__query">
            <input
              id={inputId}
              ref={inputRef}
              type="search"
              aria-label="Find a talent or category"
              value={query}
              placeholder="Try fire, T_FLAME, or spell/fire"
              autoComplete="off"
              onChange={(event) => updateQuery(event.currentTarget.value)}
              onKeyDown={onSearchKeyDown}
            />
          </div>
        </div>
      </header>

      <SearchScopeControls
        character={character.doc}
        scope={scope}
        onChange={setScope}
        action={<AdeptToggle adept={adept} onChange={setAdept} />}
      />

      {catalogState.loading ? (
        <p className="screen__status" role="status">
          Loading catalog...
        </p>
      ) : null}
      {catalogState.error ? (
        <p className="screen__error" role="alert">
          Catalog unavailable: {catalogState.error}
        </p>
      ) : null}

      {catalog && visibleCatalog ? (
        <div
          className="search-screen__body"
          data-testid="search-body"
          data-has-detail={showDetailPane}
          data-browse-category={browseCategoryId ?? undefined}
        >
          <div
            id="search-results"
            ref={resultsRef}
            className="search-screen__results"
            data-testid="search-results"
            hidden={compact && detailVisible}
            onKeyDownCapture={onResultsKeyDownCapture}
            onKeyDown={onResultsKeyDown}
          >
            {contextUnavailable ? (
              <div className="screen__prompt" data-testid="preset-unavailable">
                <p>{EARLY_MID_OFFLINE}</p>
                <button
                  type="button"
                  className="button"
                  onClick={() => setPreset("late")}
                >
                  Switch to Late Game
                </button>
              </div>
            ) : query.trim() ? (
              <SearchResults
                hits={hits}
                query={query}
                groupThreshold={settings.groupThreshold}
                activeTalentId={selected?.id ?? null}
                onSelectTalent={(hit) => commitTalent(hit, "results")}
                onSelectCategory={openCategory}
              />
            ) : presetIndex && visibleIndex && visibleCatalog.categories.length > 0 ? (
              <div ref={browseRef}>
                <CategoryBrowser
                  catalog={visibleCatalog}
                  index={visibleIndex}
                  context={presetContext}
                  loadCategory={loadPresetCategory}
                  iconUrl={talentImageUrl}
                  talentLevels={
                    character.doc && snapshot
                      ? snapshot.known.talents
                      : undefined
                  }
                  initialExpanded={browseCategoryId ? [browseCategoryId] : undefined}
                  revealCategoryId={browseRevealCategoryId}
                  revealVersion={browseRevealVersion}
                  restoreScrollTop={historyScroll?.browse ?? null}
                  onSelectTalent={(talentId) => {
                    // Browse shows every talent in a visible category, including
                    // zero-point talents that Known scope filters out of the
                    // catalog projection. Resolve against the full catalog so
                    // those rows still open their detail.
                    const hit = hitFromCatalog(catalog, talentId);
                    if (hit) commitTalent(hit, "browse");
                  }}
                />
              </div>
            ) : presetState.loading ? (
              <p className="screen__status" role="status">
                Loading preset categories...
              </p>
            ) : (
              <p className="screen__error" role="alert">
                {presetState.error ?? "No preset categories available."}
              </p>
            )}
          </div>

          {showDetailPane ? (
            <div
              className="search-screen__detail"
              data-testid="search-detail"
              hidden={compact && !detailVisible}
            >
              {compact && detailVisible ? (
                <button
                  ref={backButtonRef}
                  type="button"
                  className="button button--secondary search-screen__back"
                  onClick={closeDetail}
                >
                  Back to results
                </button>
              ) : null}
              {notFound ? (
                <p className="screen__error" role="alert">
                  {notFound.kind === "talent"
                    ? `Talent “${notFound.id}” was not found.`
                    : `Category “${notFound.path}” was not found.`}
                </p>
              ) : selected ? (
                <CategoryDetailPanel
                  categoryId={selected.categoryId}
                  categoryName={browseCategoryName(
                    catalog,
                    visibleIndex ?? presetIndex,
                    selected.categoryId,
                  )}
                  categoryType={browseCategoryType(
                    catalog,
                    visibleIndex ?? presetIndex,
                    selected.categoryId,
                  )}
                  description={
                    catalog?.categories.find(
                      (entry) => entry.id === selected.categoryId,
                    )?.description ?? null
                  }
                  talents={panelTalents}
                  activeTalentId={selected.id}
                  loading={panelLoading}
                  error={panelError}
                  onFocusCategory={() =>
                    focusBrowseCategory(selected.categoryId)
                  }
                  categoryActions={categoryMenuActions(selected.categoryId)}
                  talentActions={talentMenuActions}
                />
              ) : (
                <p className="talent-detail__placeholder">
                  Select a talent to view its category.
                </p>
              )}
            </div>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}
