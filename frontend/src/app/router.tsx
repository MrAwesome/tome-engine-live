/**
 * Hash router: five destinations behind `#/...` links.
 *
 * The app is served under `/` (and later possibly `/builder/`) without a
 * server-side route table, so `#/search` style hashes keep deep links working.
 * Nested paths are owned by their destination screen: `#/talent/T_FLAME` opens
 * Search, `#/character/<uuid>` opens Character, and so on. The gear is a modal,
 * not a route.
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
