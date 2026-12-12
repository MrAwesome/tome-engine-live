/**
 * Shared builder state for the app shell.
 *
 * This is the integration seam: it owns the catalog, the selected preset
 * context, the character store, the latest snapshot, and user settings. Feature
 * folders stay framework-light and receive these values as props.
 *
 * Preset browsing is independent of the character store while no document is
 * loaded. Selecting a preset with a document open goes through the replace
 * confirmation first. Adept follows the preset context without a document and
 * the real `T_ADEPT` op once a character exists.
 *
 * Wave 6A: the catalog and Late/Late-Adept preset indexes come from static
 * `builder-data/`. Early/Mid stay on the backend while `/health` is up. Backend
 * availability gates every request that needs the engine.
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

import {
  adeptContextKey,
  PRESET_SEEDS,
  presetBundles,
  presetSeedStats,
} from "../data/presets";
import type {
  PresetCategoryLoadResult,
  PresetIndexLoadResult,
} from "../data/presets";
import { staticData, staticPresetBundles } from "../data/static";
import { showToast } from "../components/toast/toast";
import { loadCharacter, saveCharacter } from "../db";
import { startAutosave } from "../features/character/persistence";
import {
  clearUnsavedSnapshot,
  installUnsavedGuard,
  readLatestUnsavedSnapshot,
  recoverUnsavedSnapshot,
  type UnsavedSnapshot,
} from "../features/character/persistence/unsaved";
import {
  createCharacterStore,
  projectCharacter,
  type CharacterStore,
  type CharacterStoreState,
} from "../features/character/state";
import { useBuilderSettings } from "../features/options";
import {
  ADEPT_PRODIGY,
  knownProdigiesFromDoc,
} from "../features/prodigies";
import {
  AdeptControlProvider,
  type AdeptControlState,
} from "../features/search/filters/adept-toggle";
import {
  buildSearchIndex,
  type FuzzySearchIndex,
} from "../features/search/index/fuzzy-index";
import {
  getCatalog,
  getHealth,
  normalizeApiError,
  postSnapshot,
  type HealthResponse,
} from "../lib/api";
import type { BuilderSettings } from "../lib/settings";
import type {
  Catalog,
  CharacterDoc,
  EngineIdentity,
  PresetContext,
  PresetId,
  PresetIndex,
  Snapshot,
} from "../lib/types";
import { ReplaceCharacterDialog } from "./screens/replace-character-dialog";
import { useReplaceCharacterPrompt } from "./screens/replace-character";
import { UnsavedRecoveryDialog } from "./screens/unsaved-recovery-dialog";

export interface AsyncState {
  loading: boolean;
  error: string | null;
  /** The last good value is still shown, but a refresh failed. */
  stale?: boolean;
}

/** `unknown` until the first `/health` probe resolves. */
export type BackendStatus = "unknown" | "up" | "down";

/** Static manifest contexts prefetched at boot; Early/Mid are absent. */
const STATIC_BOOT_CONTEXTS: readonly PresetContext[] = ["late", "late-adept"];

const HEALTH_TIMEOUT_MS = 2500;

export interface BuilderStateValue {
  catalog: Catalog | null;
  catalogState: AsyncState;
  presetIndex: PresetIndex | null;
  presetState: AsyncState;
  preset: PresetId;
  /**
   * With a character loaded this follows the document's `T_ADEPT` state; with
   * no character it is the preset-context Adept flag.
   */
  adept: boolean;
  /**
   * Select a preset. Resolves `true` when it is applied (including the
   * no-document path) and `false` when the replace prompt is cancelled.
   */
  setPreset: (preset: PresetId) => Promise<boolean>;
  setAdept: (adept: boolean) => void;
  /** Materialise the browsed preset; only valid while no document is loaded. */
  startPreset?: () => CharacterDoc | null;
  presetContext: PresetContext;
  loadPresetCategory: typeof presetBundles.loadCategory;
  character: CharacterStoreState;
  characterStore: CharacterStore;
  /** Save the current document and clear its dirty flag. */
  saveCurrentCharacter: () => Promise<boolean>;
  /** Discard unsaved edits back to the saved record or document start. */
  revertCurrentCharacter: () => Promise<boolean>;
  /** Increments after a save/revert so saved-id lookups can refresh. */
  savedRevision: number;
  snapshot: Snapshot | null;
  snapshotState: AsyncState;
  snapshotStale: boolean;
  fuzzyIndex: FuzzySearchIndex | null;
  settings: BuilderSettings;
  updateSettings: (patch: Partial<BuilderSettings>) => BuilderSettings;
  resetSettings: () => BuilderSettings;
  /** `/health` result; `unknown` before the first probe. */
  backendStatus: BackendStatus;
  backendAvailable: boolean;
  /** Contexts present in the static manifest (Late and Late-Adept today). */
  staticContexts: readonly PresetContext[];
  /** Static engine identity differs from the backend `/health` engine block. */
  engineMismatch: boolean;
  /** Latest `/health` payload, for diagnostics and mismatch display. */
  health: HealthResponse | null;
  /** Probe after a backend request failed. Safe to call from feature code. */
  reportBackendFailure: () => void;
}

const BuilderStateContext = createContext<BuilderStateValue | null>(null);

export interface BuilderProviderProps {
  children: ReactNode;
  /** Deterministic preset seed for tests. */
  initialPreset?: PresetId;
  initialAdept?: boolean;
}

function backendDownResult(
  context: PresetContext,
  error: { error: string; code: string },
): PresetCategoryLoadResult {
  return { status: "backend-down", context, error };
}

/**
 * Return a document to its creation/import baseline for Revert. Saved records
 * are reloaded instead; this path only handles documents that were never saved.
 * Seed ops (for example a preset's `T_ADEPT`) survive.
 */
function resetToDocumentStart(doc: CharacterDoc, seedOpCount: number): CharacterDoc {
  const seedCount = Math.max(0, Math.min(seedOpCount, doc.ops.length));
  return projectCharacter({
    ...doc,
    ops: doc.ops.slice(0, seedCount),
    meta: { ...doc.meta, updatedAt: new Date().toISOString() },
  });
}

export function BuilderProvider({
  children,
  initialPreset = "late",
  initialAdept = false,
}: BuilderProviderProps) {
  const [preset, setPresetId] = useState<PresetId>(initialPreset);
  const [presetAdept, setPresetAdept] = useState(initialAdept);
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
  /** Document hash that produced the current snapshot. */
  const [snapshotDocHash, setSnapshotDocHash] = useState<string | null>(null);
  const [backendStatus, setBackendStatus] = useState<BackendStatus>("unknown");
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [staticEngine, setStaticEngine] = useState<EngineIdentity | null>(null);
  const [staticContexts, setStaticContexts] = useState<PresetContext[]>([]);
  const [staticStatus, setStaticStatus] = useState<
    "loading" | "ready" | "unavailable"
  >("loading");

  const statusRef = useRef<BackendStatus>("unknown");
  const probingRef = useRef<Promise<BackendStatus> | null>(null);

  // The store is replaceable: choosing a preset while a document is loaded
  // starts a fresh preset-only store so the old document really disappears.
  const [characterStore, setCharacterStore] = useState<CharacterStore>(() =>
    createCharacterStore({
      preset: initialPreset,
      adept: initialAdept,
    }),
  );
  const [character, setCharacter] = useState<CharacterStoreState>(() =>
    characterStore.getState(),
  );
  const [replaceSaving, setReplaceSaving] = useState(false);
  const [savedRevision, setSavedRevision] = useState(0);
  const [unsavedSnapshot, setUnsavedSnapshot] =
    useState<UnsavedSnapshot | null>(null);
  const replace = useReplaceCharacterPrompt();

  // A snapshot describes the document hash it was rendered from. Any edit,
  // including an Adept toggle, makes it stale immediately rather than only
  // once the debounced refetch starts.
  const snapshotMatchesDoc =
    snapshotDocHash !== null && snapshotDocHash === character.docHash;
  const snapshotIsStale =
    character.doc !== null && (snapshotStale || !snapshotMatchesDoc);

  const {
    settings,
    update: updateSettings,
    reset: resetSettings,
  } = useBuilderSettings();

  const presetContext = useMemo(
    () => adeptContextKey(preset, presetAdept),
    [preset, presetAdept],
  );

  const setStatus = useCallback((next: BackendStatus) => {
    statusRef.current = next;
    setBackendStatus(next);
  }, []);

  /** Bounded `/health` probe; concurrent callers share one request. */
  const runProbe = useCallback((): Promise<BackendStatus> => {
    if (probingRef.current) return probingRef.current;
    const pending = getHealth(HEALTH_TIMEOUT_MS)
      .then((response) => {
        setHealth(response);
        setStatus("up");
        return "up" as const;
      })
      .catch(() => {
        setHealth(null);
        setStatus("down");
        return "down" as const;
      })
      .finally(() => {
        probingRef.current = null;
      });
    probingRef.current = pending;
    return pending;
  }, [setStatus]);

  /**
   * Mark the backend down immediately, then confirm with a bounded probe.
   * Recovery flips back to `up` when `/health` succeeds again.
   */
  const reportBackendFailure = useCallback(() => {
    if (statusRef.current !== "down") setStatus("down");
    void runProbe();
  }, [runProbe, setStatus]);

  useEffect(() => {
    setCharacter(characterStore.getState());
    return characterStore.subscribe(setCharacter);
  }, [characterStore]);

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
    setUnsavedSnapshot(readLatestUnsavedSnapshot());
  }, []);

  useEffect(() => {
    const guard = installUnsavedGuard(characterStore);
    return () => guard.dispose();
  }, [characterStore]);

  useEffect(() => {
    characterStore.setPreset(preset, presetAdept);
  }, [characterStore, preset, presetAdept]);

  // Health: probe once on boot and after focus/online. No polling.
  useEffect(() => {
    void runProbe();
    const onWake = () => {
      void runProbe();
    };
    window.addEventListener("focus", onWake);
    window.addEventListener("online", onWake);
    return () => {
      window.removeEventListener("focus", onWake);
      window.removeEventListener("online", onWake);
    };
  }, [runProbe]);

  // Boot static data: manifest, catalog, and the Late/Late-Adept indexes.
  // The catalog request never touches `/builder/catalog` unless static data is
  // unavailable *and* `/health` is up.
  useEffect(() => {
    let cancelled = false;

    const boot = async () => {
      let manifestAvailable = false;
      try {
        const manifest = await staticData.loadManifest();
        if (cancelled) return;
        manifestAvailable = true;
        setStaticEngine(manifest.engine);
        setStaticContexts([...manifest.presetContexts]);
        setStaticStatus("ready");
        for (const context of STATIC_BOOT_CONTEXTS) {
          if (!manifest.presetContexts.includes(context)) continue;
          void staticPresetBundles.loadIndex(context);
        }
      } catch {
        if (cancelled) return;
        setStaticEngine(null);
        setStaticContexts([]);
        setStaticStatus("unavailable");
      }

      if (manifestAvailable) {
        try {
          const next = await staticData.loadCatalog();
          if (cancelled) return;
          setCatalog(next);
          setCatalogState({ loading: false, error: null });
          return;
        } catch {
          // Fall through to the backend only while the backend is healthy.
        }
      }

      const status = await runProbe();
      if (cancelled) return;
      if (status !== "up") {
        // Keep any catalog a previous boot already loaded. The initial boot has
        // nothing to preserve, but a re-probe must not blank a working app.
        setCatalogState({
          loading: false,
          error: "Static data and the backend are unavailable.",
          stale: true,
        });
        return;
      }

      try {
        const next = await getCatalog();
        if (cancelled) return;
        setCatalog(next);
        setCatalogState({ loading: false, error: null });
      } catch (error: unknown) {
        if (cancelled) return;
        setCatalogState({
          loading: false,
          error: normalizeApiError(error).error,
          stale: true,
        });
        reportBackendFailure();
      }
    };

    void boot();
    return () => {
      cancelled = true;
    };
  }, [reportBackendFailure, runProbe]);

  useEffect(() => {
    let cancelled = false;
    const isStatic = staticContexts.includes(presetContext);

    if (!isStatic && staticStatus === "loading") {
      setPresetState({ loading: true, error: null });
      return () => {
        cancelled = true;
      };
    }

    if (!isStatic && backendStatus !== "up") {
      // Early/Mid need the backend. Do not fetch while it is down or still
      // being probed; keep the current preset selection and any index that
      // already loaded, marking it stale instead of blanking the screen.
      setPresetState((current) => ({
        loading: backendStatus === "unknown",
        error:
          backendStatus === "down"
            ? "Early Game and Mid Game presets need the backend. Switch to Late Game."
            : null,
        stale: backendStatus === "down" ? true : current.stale,
      }));
      return () => {
        cancelled = true;
      };
    }

    setPresetState({ loading: true, error: null });
    const loader = isStatic ? staticPresetBundles : presetBundles;
    loader
      .loadIndex(presetContext)
      .then((result: PresetIndexLoadResult) => {
        if (cancelled) return;
        if (result.status === "ready") {
          setPresetIndex(result.data);
          setPresetState({ loading: false, error: null });
        } else {
          setPresetState({
            loading: false,
            error: result.error.error,
            stale: true,
          });
          if (result.status === "backend-down") reportBackendFailure();
        }
      })
      .catch((error: unknown) => {
        if (cancelled) return;
        setPresetState({
          loading: false,
          error: normalizeApiError(error).error,
          stale: true,
        });
      });
    return () => {
      cancelled = true;
    };
  }, [
    presetContext,
    staticContexts,
    staticStatus,
    backendStatus,
    reportBackendFailure,
  ]);

  const doc = character.doc;

  const saveCurrentCharacter = useCallback(async (): Promise<boolean> => {
    if (!doc) return false;
    try {
      await saveCharacter(doc);
      characterStore.markSaved();
      setSavedRevision((value) => value + 1);
      showToast("Character saved.", { tone: "success" });
      return true;
    } catch (error) {
      showToast(
        error instanceof Error ? error.message : "Could not save this character.",
        { tone: "error" },
      );
      return false;
    }
  }, [doc, characterStore]);

  const revertCurrentCharacter = useCallback(async (): Promise<boolean> => {
    if (!doc) return false;
    try {
      const record = await loadCharacter(doc.id);
      if (record) {
        characterStore.load(record.doc);
      } else {
        characterStore.importDoc(
          resetToDocumentStart(doc, characterStore.getState().seedOpCount),
          { dirty: false },
        );
      }
      setSavedRevision((value) => value + 1);
      showToast("Reverted unsaved changes.", { tone: "success" });
      return true;
    } catch (error) {
      showToast(
        error instanceof Error
          ? error.message
          : "Could not revert this character.",
        { tone: "error" },
      );
      return false;
    }
  }, [doc, characterStore]);

  /**
   * A loaded character's real `T_ADEPT` state. Base talents and the op log both
   * count; the preset `adept` flag is irrelevant once a document exists.
   */
  const docKnowsAdept = useMemo(
    () =>
      doc
        ? knownProdigiesFromDoc(doc, new Set([ADEPT_PRODIGY])).includes(
            ADEPT_PRODIGY,
          )
        : false,
    [doc],
  );

  const adeptRingGranted =
    !snapshotIsStale && snapshot?.prodigies.ringGranted === ADEPT_PRODIGY;
  const adeptKnown = docKnowsAdept || adeptRingGranted;
  // Adept is an explicit override of the proxy prodigy budget: users often
  // want to preview its effect before the character can afford it. Only the
  // Writhing Ring grant blocks the control (the document cannot spend it).
  const adeptDisabledReason = !doc
    ? null
    : adeptRingGranted
      ? "Adept comes from the Writhing Ring."
      : null;
  const adeptControl = useMemo<AdeptControlState>(
    () => ({
      hasCharacter: doc !== null,
      learned: doc ? adeptKnown : presetAdept,
      disabled: adeptDisabledReason !== null,
      disabledReason: adeptDisabledReason,
    }),
    [doc, adeptKnown, presetAdept, adeptDisabledReason],
  );

  /**
   * Selecting a preset while a document is loaded always asks first. Confirming
   * starts a fresh preset-only store; cancelling leaves the document and the
   * current selection untouched.
   */
  const setPreset = useCallback(
    (next: PresetId): Promise<boolean> => {
      if (!doc) {
        setPresetId(next);
        return Promise.resolve(true);
      }
      return replace
        .requestReplace({
          doc,
          // The contract requires this confirmation even for a clean document.
          // The dialog is the established replace path; saving stays available.
          dirty: true,
          mode: character.mode,
          targetId: null,
        })
        .then((confirmed) => {
          if (!confirmed) return false;
          const nextStore = createCharacterStore({
            preset: next,
            adept: presetAdept,
          });
          // Update the store and its snapshot of `character` in the same batch.
          // Otherwise one frame renders the new preset beside the old document.
          setCharacter(nextStore.getState());
          setCharacterStore(nextStore);
          setPresetId(next);
          return true;
        });
    },
    [doc, character.mode, replace, presetAdept],
  );

  const saveAndStartPresetChange = useCallback(async () => {
    if (!doc) {
      replace.confirm();
      return;
    }
    setReplaceSaving(true);
    try {
      await saveCharacter(doc);
      characterStore.markSaved();
      replace.confirm();
    } catch (error: unknown) {
      showToast(
        error instanceof Error ? error.message : "Could not save this character.",
        { tone: "error" },
      );
      // Keep the dialog open so the user can retry or cancel; the preset
      // selection only changes after `replace.confirm()`.
    } finally {
      setReplaceSaving(false);
    }
  }, [doc, replace, characterStore]);

  const recoverUnsaved = useCallback(() => {
    if (!unsavedSnapshot) return;
    try {
      recoverUnsavedSnapshot(characterStore, unsavedSnapshot);
      setUnsavedSnapshot(null);
    } catch {
      clearUnsavedSnapshot(unsavedSnapshot.doc.id);
      setUnsavedSnapshot(null);
      showToast("Could not recover the unsaved character.", { tone: "error" });
    }
  }, [characterStore, unsavedSnapshot]);

  const discardUnsaved = useCallback(() => {
    if (!unsavedSnapshot) return;
    clearUnsavedSnapshot(unsavedSnapshot.doc.id);
    setUnsavedSnapshot(null);
  }, [unsavedSnapshot]);

  const setAdept = useCallback(
    (next: boolean) => {
      if (!doc) {
        setPresetAdept(next);
        return;
      }
      if (next === adeptKnown) return;
      if (!next && adeptRingGranted) return;
      characterStore.append(
        next
          ? { op: "learn_talent", id: ADEPT_PRODIGY, level: 1 }
          : { op: "unlearn_talent", id: ADEPT_PRODIGY },
      );
    },
    [doc, adeptKnown, adeptRingGranted, characterStore],
  );

  const startPreset = useCallback((): CharacterDoc | null => {
    if (doc) return null;
    const seed = PRESET_SEEDS[preset];
    return characterStore.materialisePreset({
      preset,
      adept: presetAdept,
      level: seed.level,
      base: { stats: presetSeedStats(preset) },
    });
  }, [doc, characterStore, preset, presetAdept]);

  // Snapshots need the engine. Never post one while the backend is down, and
  // wait for the health probe so a down backend cannot race a snapshot request.
  useEffect(() => {
    if (!doc) {
      setSnapshot(null);
      setSnapshotDocHash(null);
      setSnapshotState({ loading: false, error: null });
      setSnapshotStale(false);
      return undefined;
    }

    if (backendStatus !== "up") {
      setSnapshotState({ loading: false, error: null });
      // Keep the last snapshot for the loaded document, but do not present it
      // as current while the engine cannot confirm it.
      setSnapshotStale(true);
      return undefined;
    }

    let cancelled = false;
    const requestHash = character.docHash;
    const timer = window.setTimeout(() => {
      setSnapshotState((current) => ({ loading: true, error: current.error }));
      setSnapshotStale(true);
      postSnapshot(doc)
        .then((next) => {
          if (cancelled) return;
          setSnapshot(next);
          setSnapshotDocHash(requestHash);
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
          reportBackendFailure();
        });
    }, 180);

    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [doc, character.docHash, backendStatus, reportBackendFailure]);

  const fuzzyIndex = useMemo(
    () => (catalog ? buildSearchIndex(catalog) : null),
    [catalog],
  );

  const loadPresetCategory = useCallback(
    (context: PresetContext, categoryId: string): Promise<PresetCategoryLoadResult> => {
      if (staticContexts.includes(context)) {
        return staticPresetBundles.loadCategory(context, categoryId);
      }
      if (backendStatus !== "up") {
        return Promise.resolve(
          backendDownResult(context, {
            error: "Backend unavailable.",
            code: "network_error",
          }),
        );
      }
      return presetBundles.loadCategory(context, categoryId);
    },
    [staticContexts, backendStatus],
  );

  const engineMismatch = useMemo(() => {
    if (!staticEngine || !health?.engine) return false;
    return (
      staticEngine.version !== health.engine.version ||
      staticEngine.dlcHash !== health.engine.dlcHash
    );
  }, [staticEngine, health]);

  const backendAvailable = backendStatus === "up";

  const value = useMemo<BuilderStateValue>(
    () => ({
      catalog,
      catalogState,
      presetIndex,
      presetState,
      preset,
      adept: doc ? adeptKnown : presetAdept,
      setPreset,
      setAdept,
      startPreset,
      presetContext,
      loadPresetCategory,
      character,
      characterStore,
      saveCurrentCharacter,
      revertCurrentCharacter,
      savedRevision,
      snapshot,
      snapshotState,
      snapshotStale: snapshotIsStale,
      fuzzyIndex,
      settings,
      updateSettings,
      resetSettings,
      backendStatus,
      backendAvailable,
      staticContexts,
      engineMismatch,
      health,
      reportBackendFailure,
    }),
    [
      catalog,
      catalogState,
      presetIndex,
      presetState,
      preset,
      doc,
      adeptKnown,
      presetAdept,
      setPreset,
      setAdept,
      startPreset,
      presetContext,
      loadPresetCategory,
      character,
      characterStore,
      saveCurrentCharacter,
      revertCurrentCharacter,
      savedRevision,
      snapshot,
      snapshotState,
      snapshotIsStale,
      fuzzyIndex,
      settings,
      updateSettings,
      resetSettings,
      backendStatus,
      backendAvailable,
      staticContexts,
      engineMismatch,
      health,
      reportBackendFailure,
    ],
  );

  return (
    <BuilderStateContext.Provider value={value}>
      <AdeptControlProvider value={adeptControl}>
        {children}
        <ReplaceCharacterDialog
          open={replace.open}
          characterName={replace.characterName}
          saving={replaceSaving}
          onCancel={replace.cancel}
          onSaveAndContinue={saveAndStartPresetChange}
          onReplaceWithoutSaving={replace.confirm}
        />
        <UnsavedRecoveryDialog
          open={unsavedSnapshot !== null}
          characterName={unsavedSnapshot?.doc.name ?? ""}
          onRecover={recoverUnsaved}
          onDiscard={discardUnsaved}
        />
      </AdeptControlProvider>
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
