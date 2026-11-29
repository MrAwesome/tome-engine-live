/**
 * Hash router: five destinations plus a placeholder gear route.
 *
 * The app is served under `/` (and later possibly `/builder/`) without a
 * server-side route table, so `#/search` style hashes keep deep links working.
 */

import { useSyncExternalStore, type ComponentType } from "react";

import {
  CharacterScreen,
  GearScreen,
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
  { id: "gear", label: "Gear", path: "/gear", Screen: GearScreen },
];

export const NOT_FOUND_ROUTE: AppRoute = {
  id: "not-found",
  label: "Not found",
  path: "/not-found",
  Screen: NotFoundScreen,
};

/** Map a `location.hash` value to a route. Unknown paths fall back to 404. */
export function routeFromHash(hash: string): AppRoute {
  const raw = hash.startsWith("#") ? hash.slice(1) : hash;
  const path = (raw.split("?")[0] || DEFAULT_ROUTE).replace(/\/+$/, "") || DEFAULT_ROUTE;
  return ROUTES.find((route) => route.path === path) ?? NOT_FOUND_ROUTE;
}

/** Current hash path, e.g. `#/sheet` -> `/sheet`. */
export function currentHashPath(): string {
  return window.location.hash;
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

export function useHashRoute(): AppRoute {
  return routeFromHash(useSyncExternalStore(subscribe, getSnapshot, getServerSnapshot));
}

export function Router() {
  const route = useHashRoute();
  return <route.Screen />;
}
