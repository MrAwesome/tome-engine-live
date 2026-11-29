/**
 * Hash router: five destinations behind `#/...` links.
 *
 * The app is served under `/` (and later possibly `/builder/`) without a
 * server-side route table, so `#/search` style hashes keep deep links working.
 * Nested paths are owned by their destination screen: `#/talent/T_FLAME` opens
 * Search, `#/search/category/spell/fire` opens that category, `#/character/<uuid>`
 * opens Character, and so on. The gear is a modal, not a route.
 *
 * Selections write the hash through `navigate()`: a `pushState` plus a synthetic
 * `hashchange`, so the browser Back button returns to the previous result list
 * instead of leaving the app.
 */

import { useSyncExternalStore, type ComponentType } from "react";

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
  { id: "sheet", label: "Sheet", path: "/sheet", Screen: SheetScreen },
  { id: "talents", label: "Talents", path: "/talents", Screen: TalentsScreen },
  { id: "prodigies", label: "Prodigies", path: "/prodigies", Screen: ProdigiesScreen },
];

export const NOT_FOUND_ROUTE: AppRoute = {
  id: "not-found",
  label: "Not found",
  path: "/not-found",
  Screen: NotFoundScreen,
};

export interface HashLocation {
  route: AppRoute;
  /** Path portion of the hash, without query, e.g. `/search/category/spell/fire`. */
  path: string;
  /** Decoded path segments, e.g. `["search", "category", "spell", "fire"]`. */
  segments: string[];
  query: URLSearchParams;
}

/** Map a `location.hash` value to a route plus its nested path and query. */
export function parseHash(hash: string): HashLocation {
  const raw = hash.startsWith("#") ? hash.slice(1) : hash;
  const [rawPath = "", rawQuery = ""] = raw.split("?");
  const segments = rawPath.split("/").filter(Boolean);
  const base = segments[0] ?? "";

  const route: AppRoute =
    base === ""
      ? ROUTES[0]
      : base === "talent"
        ? ROUTES[0]
        : (ROUTES.find((candidate) => candidate.path === `/${base}`) ?? NOT_FOUND_ROUTE);

  return {
    route,
    path: rawPath || DEFAULT_ROUTE,
    segments,
    query: new URLSearchParams(rawQuery),
  };
}

/** Map a `location.hash` value to a route. Unknown paths fall back to 404. */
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
  return parseHash(useSyncExternalStore(subscribe, getSnapshot, getServerSnapshot));
}

export function useHashRoute(): AppRoute {
  return useHashLocation().route;
}

export function Router() {
  const location = useHashLocation();
  return <location.route.Screen />;
}
