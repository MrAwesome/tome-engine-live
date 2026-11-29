/**
 * Shared builder state for the app shell.
 *
 * This is the integration seam: it owns the catalog, the selected preset
 * context, the character store, the latest snapshot, and user settings. Feature
 * folders stay framework-light and receive these values as props.
 *
 * Preset browsing is deliberately independent of the character store. Adept
 * only changes the preset context; it never materialises a character.
 */

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";

import { adeptContextKey, presetBundles } from "../data/presets";
import { startAutosave } from "../features/character/persistence";
import {
  createCharacterStore,
  type CharacterStore,
  type CharacterStoreState,
} from "../features/character/state";
import { useBuilderSettings } from "../features/options";
import {
  buildSearchIndex,
  type FuzzySearchIndex,
} from "../features/search/index/fuzzy-index";
import { getCatalog, normalizeApiError, postSnapshot } from "../lib/api";
import type { BuilderSettings } from "../lib/settings";
import type {
  Catalog,
  PresetContext,
  PresetId,
  PresetIndex,
  Snapshot,
} from "../lib/types";

export interface AsyncState {
  loading: boolean;
  error: string | null;
}

export interface BuilderStateValue {
  catalog: Catalog | null;
  catalogState: AsyncState;
  presetIndex: PresetIndex | null;
  presetState: AsyncState;
  preset: PresetId;
  adept: boolean;
  setPreset: (preset: PresetId) => void;
  setAdept: (adept: boolean) => void;
  presetContext: PresetContext;
  loadPresetCategory: typeof presetBundles.loadCategory;
  character: CharacterStoreState;
  characterStore: CharacterStore;
  snapshot: Snapshot | null;
  snapshotState: AsyncState;
  snapshotStale: boolean;
  fuzzyIndex: FuzzySearchIndex | null;
  settings: BuilderSettings;
  updateSettings: (patch: Partial<BuilderSettings>) => BuilderSettings;
  resetSettings: () => BuilderSettings;
}

const BuilderStateContext = createContext<BuilderStateValue | null>(null);

export interface BuilderProviderProps {
  children: ReactNode;
  /** Deterministic preset seed for tests. */
  initialPreset?: PresetId;
  initialAdept?: boolean;
}

export function BuilderProvider({
  children,
  initialPreset = "early",
  initialAdept = false,
}: BuilderProviderProps) {
  const [preset, setPreset] = useState<PresetId>(initialPreset);
  const [adept, setAdept] = useState(initialAdept);
  const [catalog, setCatalog] = useState<Catalog | null>(null);
  const [catalogState, setCatalogState] = useState<AsyncState>({
    loading: true,
    error: null,
  });
  const [presetIndex, setPresetIndex] = useState<PresetIndex | null>(null);
  const [presetState, setPresetState] = useState<AsyncState>({
    loading: true,
    error: null,
  });
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);
  const [snapshotState, setSnapshotState] = useState<AsyncState>({
    loading: false,
    error: null,
  });
  const [snapshotStale, setSnapshotStale] = useState(false);

  const storeRef = useRef<CharacterStore | null>(null);
  if (storeRef.current === null) {
    storeRef.current = createCharacterStore({
      preset: initialPreset,
      adept: initialAdept,
    });
  }
  const characterStore = storeRef.current;
  const [character, setCharacter] = useState<CharacterStoreState>(() =>
    characterStore.getState(),
  );

  const {
    settings,
    update: updateSettings,
    reset: resetSettings,
  } = useBuilderSettings();

  const presetContext = useMemo(
    () => adeptContextKey(preset, adept),
    [preset, adept],
  );

  useEffect(() => characterStore.subscribe(setCharacter), [characterStore]);

  useEffect(() => {
    const autosave = startAutosave(characterStore, {
      delayMs: 800,
      onError: () => {
        // Autosave is best-effort; drafts are convenience data, not authority.
      },
    });
    return () => autosave.dispose();
  }, [characterStore]);

  useEffect(() => {
    characterStore.setPreset(preset, adept);
  }, [characterStore, preset, adept]);

  useEffect(() => {
    let cancelled = false;
    setCatalogState({ loading: true, error: null });
    getCatalog()
      .then((next) => {
        if (cancelled) return;
        setCatalog(next);
        setCatalogState({ loading: false, error: null });
      })
      .catch((error: unknown) => {
        if (cancelled) return;
        setCatalogState({
          loading: false,
          error: normalizeApiError(error).error,
        });
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    let cancelled = false;
    setPresetState({ loading: true, error: null });
    presetBundles
      .loadIndex(presetContext)
      .then((result) => {
        if (cancelled) return;
        if (result.status === "ready") {
          setPresetIndex(result.data);
          setPresetState({ loading: false, error: null });
        } else {
          setPresetIndex(null);
          setPresetState({ loading: false, error: result.error.error });
        }
      })
      .catch((error: unknown) => {
        if (cancelled) return;
        setPresetIndex(null);
        setPresetState({
          loading: false,
          error: normalizeApiError(error).error,
        });
      });
    return () => {
      cancelled = true;
    };
  }, [presetContext]);

  const doc = character.doc;

  useEffect(() => {
    if (!doc) {
      setSnapshot(null);
      setSnapshotState({ loading: false, error: null });
      setSnapshotStale(false);
      return undefined;
    }

    let cancelled = false;
    const timer = window.setTimeout(() => {
      setSnapshotState((current) => ({ loading: true, error: current.error }));
      setSnapshotStale(true);
      postSnapshot(doc)
        .then((next) => {
          if (cancelled) return;
          setSnapshot(next);
          setSnapshotState({ loading: false, error: null });
          setSnapshotStale(false);
        })
        .catch((error: unknown) => {
          if (cancelled) return;
          setSnapshotState({
            loading: false,
            error: normalizeApiError(error).error,
          });
          setSnapshotStale(true);
        });
    }, 180);

    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [doc, character.docHash]);

  const fuzzyIndex = useMemo(
    () => (catalog ? buildSearchIndex(catalog) : null),
    [catalog],
  );

  const loadPresetCategory = useCallback(
    (context: PresetContext, categoryId: string) =>
      presetBundles.loadCategory(context, categoryId),
    [],
  );

  const value = useMemo<BuilderStateValue>(
    () => ({
      catalog,
      catalogState,
      presetIndex,
      presetState,
      preset,
      adept,
      setPreset,
      setAdept,
      presetContext,
      loadPresetCategory,
      character,
      characterStore,
      snapshot,
      snapshotState,
      snapshotStale,
      fuzzyIndex,
      settings,
      updateSettings,
      resetSettings,
    }),
    [
      catalog,
      catalogState,
      presetIndex,
      presetState,
      preset,
      adept,
      presetContext,
      loadPresetCategory,
      character,
      characterStore,
      snapshot,
      snapshotState,
      snapshotStale,
      fuzzyIndex,
      settings,
      updateSettings,
      resetSettings,
    ],
  );

  return (
    <BuilderStateContext.Provider value={value}>
      {children}
    </BuilderStateContext.Provider>
  );
}

export function useBuilderState(): BuilderStateValue {
  const value = useContext(BuilderStateContext);
  if (value === null) {
    throw new Error("useBuilderState must be used inside BuilderProvider");
  }
  return value;
}
