/**
 * Hash router: five destinations behind `#/...` links.
 *
 * Search is the landing route. The app is served under `/` (and later possibly
 * `/builder/`) without a server-side route table, so `#/search` style hashes
 * keep deep links working.
 * Nested paths are owned by their destination screen: `#/talent/T_FLAME` opens
 * Search, `#/search/category/spell/fire` opens that category, `#/character/<uuid>`
 * opens Character, and so on. The gear is a modal, not a route. The legacy
 * `#/import` URL redirects to Character with the Import tab selected.
 *
 * Selections write the hash through `navigate()`: a `pushState` plus a synthetic
 * `hashchange`, so the browser Back button returns to the previous result list
 * instead of leaving the app.
 */

import {
  useEffect,
  useSyncExternalStore,
  type ComponentType,
} from "react";

import { useBuilderState } from "./builder-state";
import {
  CharacterScreen,
  NotFoundScreen,
  ProdigiesScreen,
  SearchScreen,
  SheetScreen,
  TalentsScreen,
} from "./screens";

export const DEFAULT_ROUTE = "/search";

export interface AppRoute {
  id: string;
  label: string;
  path: string;
  Screen: ComponentType;
}

export const ROUTES: readonly AppRoute[] = [
  { id: "search", label: "Search", path: "/search", Screen: SearchScreen },
  { id: "character", label: "Character", path: "/character", Screen: CharacterScreen },
  { id: "sheet", label: "Charsheet", path: "/sheet", Screen: SheetScreen },
  { id: "talents", label: "Talents", path: "/talents", Screen: TalentsScreen },
  { id: "prodigies", label: "Prodigies", path: "/prodigies", Screen: ProdigiesScreen },
];

/** Header and bottom navigation share the same five top-level destinations. */
export const NAV_ROUTES: readonly AppRoute[] = ROUTES;

export const NOT_FOUND_ROUTE: AppRoute = {
  id: "not-found",
  label: "Not found",
  path: "/not-found",
  Screen: NotFoundScreen,
};

/** Routes that need a character document, not just a browsed preset. */
const PRESET_LOCKED_ROUTE_IDS: ReadonlySet<string> = new Set([
  "sheet",
  "talents",
  "prodigies",
]);

/**
 * True when the route is greyed out because only a preset is active (no
 * character document is loaded yet). Those links point at Character instead.
 */
export function isRouteLockedByPreset(
  routeId: string,
  presetActive: boolean,
): boolean {
  return presetActive && PRESET_LOCKED_ROUTE_IDS.has(routeId);
}

/** Nav href for a route, redirecting preset-locked routes to Character. */
export function navHref(route: AppRoute, presetActive: boolean): string {
  return isRouteLockedByPreset(route.id, presetActive)
    ? "#/character"
    : `#${route.path}`;
}

export interface HashLocation {
  route: AppRoute;
  /** Path portion of the hash, without query, e.g. `/search/category/spell/fire`. */
  path: string;
  /** Decoded path segments, e.g. `["search", "category", "spell", "fire"]`. */
  segments: string[];
  query: URLSearchParams;
}

/**
 * True for the legacy `#/import` entry point (with or without a query).
 * `parseHash` resolves it to Character; the router also rewrites the URL.
 */
function isLegacyImportHash(hash: string): boolean {
  const raw = hash.startsWith("#") ? hash.slice(1) : hash;
  const [rawPath = ""] = raw.split("?");
  return rawPath.split("/").filter(Boolean)[0] === "import";
}

/**
 * Map a `location.hash` value to a route plus its nested path and query.
 *
 * Empty hashes and unknown top-level entry points resolve to Search. The
 * legacy `#/import` URL resolves to Character with a canonical `/character`
 * path so no stale Import route survives.
 */
export function parseHash(hash: string): HashLocation {
  const raw = hash.startsWith("#") ? hash.slice(1) : hash;
  const [rawPath = "", rawQuery = ""] = raw.split("?");
  const rawSegments = rawPath.split("/").filter(Boolean);
  const base = rawSegments[0] ?? "";

  if (isLegacyImportHash(hash)) {
    return {
      route: ROUTES[1],
      path: "/character",
      segments: ["character", ...rawSegments.slice(1)],
      query: new URLSearchParams(rawQuery),
    };
  }

  const matched = ROUTES.find((candidate) => candidate.path === `/${base}`);
  const unknown = base !== "" && base !== "talent" && matched === undefined;
  const route: AppRoute =
    base === "" || base === "talent" ? ROUTES[0] : (matched ?? ROUTES[0]);

  return {
    route,
    path: base === "" || unknown ? DEFAULT_ROUTE : (rawPath || DEFAULT_ROUTE),
    segments: unknown ? ["search"] : rawSegments,
    query: new URLSearchParams(rawQuery),
  };
}

/** Map a `location.hash` value to a route. Unknown paths resolve to Search. */
export function routeFromHash(hash: string): AppRoute {
  return parseHash(hash).route;
}

function safeDecode(value: string): string {
  try {
    return decodeURIComponent(value);
  } catch {
    return value;
  }
}

/** Talent ID encoded in `#/talent/<id>`, or `null` on any other route. */
export function talentIdFromHash(location: HashLocation): string | null {
  if (location.segments[0] !== "talent") return null;
  const raw = location.segments[1];
  return raw ? safeDecode(raw) : null;
}

/**
 * Category path encoded in `#/search/category/<path>`, or `null`.
 *
 * Category IDs contain slashes (`spell/fire`), so every remaining segment is
 * decoded and joined back together. A single `%2F`-encoded segment works too.
 */
export function categoryPathFromHash(location: HashLocation): string | null {
  if (
    location.segments[0] !== "search" ||
    location.segments[1] !== "category"
  ) {
    return null;
  }
  const rest = location.segments.slice(2);
  if (rest.length === 0) return null;
  return rest.map(safeDecode).join("/");
}

function withQuery(base: string, query: string): string {
  const trimmed = query.trim();
  return trimmed ? `${base}?q=${encodeURIComponent(trimmed)}` : base;
}

/** Canonical deep link for a talent, preserving an active search query. */
export function talentHref(talentId: string, query = ""): string {
  return withQuery(`#/talent/${encodeURIComponent(talentId)}`, query);
}

/** Canonical deep link for a category, preserving an active search query. */
export function categoryHref(categoryId: string, query = ""): string {
  const path = categoryId
    .split("/")
    .filter(Boolean)
    .map(encodeURIComponent)
    .join("/");
  return withQuery(`#/search/category/${path}`, query);
}

/** Canonical Talents-page deep link for a talent. */
export function talentsTalentHref(talentId: string): string {
  return `#/talents/talent/${encodeURIComponent(talentId)}`;
}

/** Canonical Talents-page deep link for a category path. */
export function talentsCategoryHref(categoryId: string): string {
  const path = categoryId
    .split("/")
    .filter(Boolean)
    .map(encodeURIComponent)
    .join("/");
  return `#/talents/category/${path}`;
}

/** Talent ID encoded in `#/talents/talent/<id>`, or `null`. */
export function talentsTalentIdFromHash(
  location: HashLocation,
): string | null {
  if (
    location.segments[0] !== "talents" ||
    location.segments[1] !== "talent"
  ) {
    return null;
  }
  const raw = location.segments[2];
  return raw ? safeDecode(raw) : null;
}

/**
 * Category path encoded in `#/talents/category/<path>`, or `null`.
 *
 * Category IDs contain slashes, so every remaining segment is decoded and
 * joined back together.
 */
export function talentsCategoryPathFromHash(
  location: HashLocation,
): string | null {
  if (
    location.segments[0] !== "talents" ||
    location.segments[1] !== "category"
  ) {
    return null;
  }
  const rest = location.segments.slice(2);
  if (rest.length === 0) return null;
  return rest.map(safeDecode).join("/");
}

/** Canonical search link, optionally carrying the query for Back restoration. */
export function searchHref(query = ""): string {
  return withQuery("#/search", query);
}

export interface NavigateOptions {
  /** Replace the current history entry instead of pushing a new one. */
  replace?: boolean;
  /** History-entry state (scroll offsets, app entry index, …). */
  state?: unknown;
}

/**
 * Update the hash and notify the router.
 *
 * `pushState` does not fire `hashchange`, so the event is dispatched manually.
 * Native Back/Forward still fire it, which is what restores the previous view.
 */
export function navigate(href: string, options: NavigateOptions = {}): void {
  if (typeof window === "undefined") return;
  if (window.location.hash === href) return;

  if (options.replace) {
    window.history.replaceState(options.state ?? null, "", href);
  } else {
    window.history.pushState(options.state ?? null, "", href);
  }
  window.dispatchEvent(new Event("hashchange"));
}

function subscribe(onChange: () => void): () => void {
  window.addEventListener("hashchange", onChange);
  return () => window.removeEventListener("hashchange", onChange);
}

function getSnapshot(): string {
  return window.location.hash;
}

function getServerSnapshot(): string {
  return `#${DEFAULT_ROUTE}`;
}

export function useHashLocation(): HashLocation {
  const hash = useSyncExternalStore(subscribe, getSnapshot, getServerSnapshot);
  const legacyImport = isLegacyImportHash(hash);

  // Character always opens on Import, so the legacy entry point only needs the
  // URL replaced to stop Back from looping through it.
  useEffect(() => {
    if (legacyImport) navigate("#/character", { replace: true });
  }, [legacyImport]);

  return parseHash(hash);
}

export function useHashRoute(): AppRoute {
  return useHashLocation().route;
}

export function Router() {
  const location = useHashLocation();
  const { engineMismatch } = useBuilderState();

  // Search stays available with static data. Character/Import (the Character
  // route), Sheet, Talents, and Prodigies need a matching engine identity.
  // Backend availability is handled by the shell banner and by the data
  // effects: routes stay mounted so loaded work survives an outage.
  const guarded = location.route.id !== "search" && location.route.id !== "not-found";

  if (guarded && engineMismatch) {
    return (
      <section className="screen">
        <p className="screen__error" role="alert">
          This character tool needs a matching game version.
        </p>
        <p className="screen__prompt">
          <a href="#/search">Browse presets</a>
        </p>
      </section>
    );
  }

  return <location.route.Screen />;
}
