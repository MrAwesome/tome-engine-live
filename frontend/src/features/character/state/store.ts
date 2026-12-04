/**
 * Framework-free character store for the builder.
 *
 * Contract: `docs/builder-contract.md` §CharacterDoc/§CharacterOp, plan §4.2.
 * State transitions are small and synchronous so T2.3 can subscribe for
 * autosave and T2.6 can drive create/import/materialise without a React
 * dependency. A React binding can be added later with `subscribe`.
 */

import { postSnapshot } from "../../../lib/api";
import type {
  CharacterDoc,
  CharacterOp,
  PresetId,
  Snapshot,
} from "../../../lib/types";
import {
  createCharacter,
  docHash as hashDoc,
  importCharacter,
  materialisePreset,
  newCharacterId,
  normalizeCharacterDoc,
  PRESET_TRANSITION_NOTICE,
  type CreateCharacterInput,
  type ImportCharacterOptions,
  type MaterialisePresetInput,
} from "./doc";
import {
  appendAdeptToggle,
  appendClearOverride,
  appendOp,
  appendPermanentAction,
  appendPoolMode,
  appendResetCategory,
  appendSetOverride,
  appendToggle,
  undoLastOp,
  type OverrideTarget,
  type PermanentAction,
  type PoolMode,
  type ToggleName,
} from "./ops";
import {
  applyVaultBaseline,
  clearVaultDerivedField,
} from "./vault-derived";

export type CharacterMode = "preset" | "character" | "saved";

export interface CharacterStoreState {
  mode: CharacterMode;
  preset: PresetId;
  presetAdept: boolean;
  doc: CharacterDoc | null;
  /** True until `markSaved` or `load`; create/import/materialise start dirty. */
  dirty: boolean;
  /** Canonical content hash, stable across `meta.updatedAt` changes. */
  docHash: string | null;
  /**
   * Gentle, non-blocking transition message shown after preset materialisation.
   * UI components dismiss it; it is not part of the document.
   */
  transitionNotice: string | null;
  /** Zero-based index of the most recently appended op, if any. */
  lastOpIndex: number | null;
  /** Seed ops are protected from undo (currently the Adept `T_ADEPT` op). */
  seedOpCount: number;
}

export interface ImportDocOptions extends ImportCharacterOptions {
  /** Imported drafts are dirty by default; loading a saved doc is not. */
  dirty?: boolean;
}

export interface CharacterStoreOptions {
  preset?: PresetId;
  adept?: boolean;
  /** Injectable clock for deterministic tests/autosave timestamps. */
  now?: () => string;
  /** Injectable UUID source for deterministic tests. */
  idFactory?: () => string;
  /**
   * Snapshot loader used once after a vault import to record the import-time
   * engine baseline. Tests inject a fake; the app uses `/builder/snapshot`.
   */
  snapshotLoader?: (doc: CharacterDoc) => Promise<Snapshot>;
}

export interface CharacterStore {
  getState(): CharacterStoreState;
  subscribe(listener: (state: CharacterStoreState) => void): () => void;

  create(input: CreateCharacterInput): CharacterDoc;
  importDoc(source: CharacterDoc, options?: ImportDocOptions): CharacterDoc;
  load(source: CharacterDoc): CharacterDoc;
  materialisePreset(input: MaterialisePresetInput): CharacterDoc;

  append(op: CharacterOp): number;
  undo(): CharacterDoc | null;
  resetCategory(categoryId: string): number;
  setToggle(name: ToggleName, value: boolean): number | null;
  setAdept(value: boolean): number | null;
  applyPermanentAction(action: PermanentAction, roll?: number[]): number;
  setOverride(target: OverrideTarget, id: string, value: number): number;
  clearOverride(target: OverrideTarget, id: string): number;
  setPoolMode(mode: PoolMode, values?: CharacterDoc["pools"]["manual"]): number;

  setPreset(preset: PresetId, adept?: boolean): void;
  dismissTransitionNotice(): void;
  markSaved(): void;
}

type StatePatch = Partial<
  Omit<CharacterStoreState, "doc" | "docHash">
>;

export function createCharacterStore(
  options: CharacterStoreOptions = {},
): CharacterStore {
  const now = options.now ?? (() => new Date().toISOString());
  const idFactory = options.idFactory ?? newCharacterId;
  const automaticSnapshotLoader =
    import.meta.env?.MODE === "test" ? undefined : postSnapshot;
  const snapshotLoader = options.snapshotLoader ?? automaticSnapshotLoader;

  let state: CharacterStoreState = {
    mode: "preset",
    preset: options.preset ?? "early",
    presetAdept: options.adept ?? false,
    doc: null,
    dirty: false,
    docHash: null,
    transitionNotice: null,
    lastOpIndex: null,
    seedOpCount: 0,
  };

  const listeners = new Set<(next: CharacterStoreState) => void>();

  function update(next: CharacterStoreState): void {
    state = next;
    for (const listener of [...listeners]) listener(state);
  }

  function commit(doc: CharacterDoc, patch: StatePatch): void {
    update({ ...state, doc, docHash: hashDoc(doc), ...patch });
  }

  function requireDoc(): CharacterDoc {
    if (!state.doc) throw new Error("No character document loaded");
    return state.doc;
  }

  function commitOp(result: { doc: CharacterDoc; index: number }): number {
    commit(result.doc, { dirty: true, lastOpIndex: result.index });
    return result.index;
  }

  /**
   * Capture the engine snapshot once per imported vault document. The snapshot
   * is the "at import" baseline used by the sheet projection; it must be taken
   * before any later talent change moves the values.
   */
  function requestVaultBaseline(source: CharacterDoc): void {
    if (!snapshotLoader || !source.vaultDerived || source.vaultDerived.baseline) {
      return;
    }
    void snapshotLoader(source)
      .then((snapshot) => {
        const current = state.doc;
        if (
          !current ||
          current.id !== source.id ||
          !current.vaultDerived ||
          current.vaultDerived.baseline
        ) {
          return;
        }
        commit(applyVaultBaseline(current, snapshot.context.derived), {});
      })
      .catch(() => {
        // A missing baseline only leaves the vault anchor unadjusted; never
        // invent a replacement number.
      });
  }

  return {
    getState() {
      return state;
    },

    subscribe(listener) {
      listeners.add(listener);
      return () => {
        listeners.delete(listener);
      };
    },

    create(input) {
      const doc = createCharacter({
        ...input,
        id: input.id ?? idFactory(),
        now: now(),
      });
      commit(doc, {
        mode: "character",
        dirty: true,
        transitionNotice: null,
        lastOpIndex: null,
        seedOpCount: 0,
      });
      return doc;
    },

    importDoc(source, importOptions = {}) {
      const { dirty = true, ...docOptions } = importOptions;
      const doc = importCharacter(source, { ...docOptions, now: now() });
      commit(doc, {
        mode: doc.origin === "saved" ? "saved" : "character",
        dirty,
        transitionNotice: null,
        lastOpIndex: doc.ops.length ? doc.ops.length - 1 : null,
        seedOpCount: 0,
      });
      requestVaultBaseline(doc);
      return doc;
    },

    load(source) {
      const doc = normalizeCharacterDoc(source);
      commit(doc, {
        mode: "saved",
        dirty: false,
        transitionNotice: null,
        lastOpIndex: doc.ops.length ? doc.ops.length - 1 : null,
        seedOpCount: 0,
      });
      requestVaultBaseline(doc);
      return doc;
    },

    materialisePreset(input) {
      const doc = materialisePreset({
        ...input,
        id: input.id ?? idFactory(),
        now: now(),
      });
      commit(doc, {
        mode: "character",
        preset: input.preset,
        presetAdept: input.adept,
        dirty: true,
        transitionNotice: PRESET_TRANSITION_NOTICE,
        lastOpIndex: null,
        seedOpCount: doc.ops.length,
      });
      return doc;
    },

    append(op) {
      return commitOp(appendOp(requireDoc(), op, now()));
    },

    undo() {
      const current = requireDoc();
      if (current.ops.length <= state.seedOpCount) return null;
      const doc = undoLastOp(current, now(), state.seedOpCount);
      commit(doc, {
        dirty: true,
        lastOpIndex: doc.ops.length ? doc.ops.length - 1 : null,
      });
      return doc;
    },

    resetCategory(categoryId) {
      return commitOp(
        appendResetCategory(requireDoc(), categoryId, now()),
      );
    },

    setToggle(name, value) {
      const result = appendToggle(requireDoc(), name, value, now());
      return result ? commitOp(result) : null;
    },

    setAdept(value) {
      const result = appendAdeptToggle(requireDoc(), value, now());
      return result ? commitOp(result) : null;
    },

    applyPermanentAction(action, roll) {
      return commitOp(
        appendPermanentAction(requireDoc(), action, roll, now()),
      );
    },

    setOverride(target, id, value) {
      return commitOp(
        appendSetOverride(requireDoc(), target, id, value, now()),
      );
    },

    clearOverride(target, id) {
      const doc = requireDoc();
      if (
        target === "derived" &&
        typeof doc.overrides.derived[id] !== "number"
      ) {
        const withoutAnchor = clearVaultDerivedField(doc, id);
        if (withoutAnchor) {
          commit(withoutAnchor, { dirty: true });
          return state.lastOpIndex ?? -1;
        }
      }
      return commitOp(appendClearOverride(doc, target, id, now()));
    },

    setPoolMode(mode, values) {
      return commitOp(appendPoolMode(requireDoc(), mode, values, now()));
    },

    setPreset(preset, adept = state.presetAdept) {
      update({
        ...state,
        preset,
        presetAdept: adept,
        mode: state.doc ? state.mode : "preset",
      });
    },

    dismissTransitionNotice() {
      if (state.transitionNotice === null) return;
      update({ ...state, transitionNotice: null });
    },

    markSaved() {
      if (!state.dirty) return;
      update({ ...state, dirty: false });
    },
  };
}
