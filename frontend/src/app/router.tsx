/**
 * Hash router: six destinations behind `#/...` links.
 *
 * Import is the landing route. The app is served under `/` (and later possibly
 * `/builder/`) without a server-side route table, so `#/search` style hashes
 * keep deep links working.
 * Nested paths are owned by their destination screen: `#/talent/T_FLAME` opens
 * Search, `#/search/category/spell/fire` opens that category, `#/character/<uuid>`
 * opens Character, and so on. The gear is a modal, not a route.
 *
 * Selections write the hash through `navigate()`: a `pushState` plus a synthetic
 * `hashchange`, so the browser Back button returns to the previous result list
 * instead of leaving the app.
 */

import {
  useMemo,
  useState,
  useSyncExternalStore,
  type ComponentType,
} from "react";

import { showToast } from "../components/toast/toast";
import { saveCharacter } from "../db";
import { CharacterImport, type ImportHandler } from "../features/character/import";
import { useBuilderState } from "./builder-state";
import { makeCategoryIdResolver } from "./category-lookup";
import {
  CharacterScreen,
  NotFoundScreen,
  ProdigiesScreen,
  SearchScreen,
  SheetScreen,
  TalentsScreen,
} from "./screens";
import { rememberCharacterTab } from "./screens/character-tabs";
import { ReplaceCharacterDialog } from "./screens/replace-character-dialog";
import { useReplaceCharacterPrompt } from "./screens/replace-character";

export const DEFAULT_ROUTE = "/import";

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

/**
 * Landing screen: the vault import flow is the default destination. It shares
 * the same replace guard, import store, and toast as the Character tab.
 */
export function ImportScreen() {
  const { catalog, character, characterStore } = useBuilderState();
  const replace = useReplaceCharacterPrompt();
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  const categoryIdFor = useMemo(() => makeCategoryIdResolver(catalog), [catalog]);

  const saveCurrent = async (): Promise<boolean> => {
    if (!character.doc) return true;
    setSaving(true);
    setSaveError(null);
    try {
      await saveCharacter(character.doc);
      characterStore.markSaved();
      showToast("Character saved.", { tone: "success" });
      return true;
    } catch (error) {
      setSaveError(
        error instanceof Error ? error.message : "Could not save this character.",
      );
      return false;
    } finally {
      setSaving(false);
    }
  };

  const saveAndContinue = async (): Promise<void> => {
    if (await saveCurrent()) replace.confirm();
  };

  const importCharacter: ImportHandler = async (doc) => {
    const allowed = await replace.requestReplace({
      doc: character.doc,
      dirty: character.dirty,
      mode: character.mode,
      targetId: doc.id,
    });
    if (!allowed) return false;

    characterStore.importDoc(doc, { dirty: true });
    rememberCharacterTab("create");
    showToast("Vault character imported.", { tone: "success" });
    navigate("#/character");
    return true;
  };

  return (
    <section className="screen" aria-labelledby="import-screen-title">
      <header className="screen__header">
        <h1 id="import-screen-title" className="screen__title">
          Import
        </h1>
      </header>
      {saveError ? (
        <p className="screen__error" role="alert">
          {saveError}
        </p>
      ) : null}
      <CharacterImport categoryIdFor={categoryIdFor} onImport={importCharacter} />
      <ReplaceCharacterDialog
        open={replace.open}
        characterName={replace.characterName}
        saving={saving}
        onCancel={replace.cancel}
        onSaveAndContinue={saveAndContinue}
        onReplaceWithoutSaving={replace.confirm}
      />
    </section>
  );
}

export const IMPORT_ROUTE: AppRoute = {
  id: "import",
  label: "Import",
  path: "/import",
  Screen: ImportScreen,
};

/** Header navigation includes the Import landing destination. */
export const NAV_ROUTES: readonly AppRoute[] = [IMPORT_ROUTE, ...ROUTES];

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
    base === "" || base === "import"
      ? IMPORT_ROUTE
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
  const { backendStatus, engineMismatch } = useBuilderState();

  // Search stays available with static data. Character/Import (the Character
  // route), Sheet, Talents, and Prodigies need a matching, reachable engine.
  // Wait for the first health probe before mounting a guarded screen so a
  // direct deep link cannot fire snapshot/vault requests against an unknown
  // backend.
  const guarded = location.route.id !== "search" && location.route.id !== "not-found";
  const unavailable = guarded && (backendStatus !== "up" || engineMismatch);

  if (unavailable) {
    return (
      <section className="screen" aria-labelledby="screen-title">
        <h1 id="screen-title" className="screen__title">
          {location.route.label}
        </h1>
        <p className="screen__error" role="alert">
          {engineMismatch
            ? "This character tool needs a matching game version."
            : backendStatus === "unknown"
              ? "Checking backend availability…"
              : "Character tools are unavailable while the backend is offline."}
        </p>
        <p className="screen__prompt">
          <a href="#/search">Browse presets</a>
        </p>
      </section>
    );
  }

  return <location.route.Screen />;
}
