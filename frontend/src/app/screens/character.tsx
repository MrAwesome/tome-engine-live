/** Character destination: create, import, saved list, and current-build actions. */

import { useMemo, useState } from "react";

import { useBuilderState } from "../builder-state";
import { makeCategoryIdResolver } from "../category-lookup";
import { showToast } from "../../components/toast/toast";
import { saveCharacter } from "../../db";
import {
  CharacterCreate,
  materialiseCreateRequest,
  type CreateCharacterRequest,
} from "../../features/character/create";
import { CharacterImport } from "../../features/character/import";
import {
  SavedCharacters,
  endgamifySaved,
  resetSavedToVault,
} from "../../features/character/saved";

export function CharacterScreen() {
  const {
    catalog,
    catalogState,
    character,
    characterStore,
    snapshot,
    snapshotState,
  } = useBuilderState();
  const [savedRevision, setSavedRevision] = useState(0);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const categoryIdFor = useMemo(() => makeCategoryIdResolver(catalog), [catalog]);
  const refreshSaved = () => setSavedRevision((value) => value + 1);

  const create = (request: CreateCharacterRequest) => {
    materialiseCreateRequest(characterStore, request);
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  const saveNow = async () => {
    if (!character.doc) return;
    setSaving(true);
    setSaveError(null);
    try {
      await saveCharacter(character.doc);
      characterStore.markSaved();
      refreshSaved();
      showToast("Character saved.", { tone: "success" });
    } catch (error) {
      setSaveError(
        error instanceof Error ? error.message : "Could not save this character.",
      );
    } finally {
      setSaving(false);
    }
  };

  return (
    <section className="screen screen--wide character-screen" aria-labelledby="character-title">
      <header className="screen__header">
        <div>
          <h1 id="character-title" className="screen__title">
            Character
          </h1>
          <p className="screen__summary">
            Create a random character, import a vault sheet, or open a saved
            build. Character data stays in this browser until you export it.
          </p>
        </div>
        {character.doc ? (
          <button
            type="button"
            className="button button--secondary"
            onClick={() => void saveNow()}
            disabled={saving}
          >
            {saving ? "Saving…" : character.dirty ? "Save character" : "Saved"}
          </button>
        ) : null}
      </header>

      {saveError ? (
        <p className="screen__error" role="alert">
          {saveError}
        </p>
      ) : null}

      {character.doc ? (
        <section className="character-screen__current" aria-labelledby="current-title">
          <div>
            <h2 id="current-title" className="character-screen__current-title">
              {character.doc.name || "Unnamed"}
            </h2>
            <p className="screen__summary">
              Level {character.doc.level} · {character.doc.identity.subrace}{" "}
              {character.doc.identity.subclass} · {character.doc.origin}
              {character.dirty ? " · unsaved changes" : " · saved"}
            </p>
            <p className="screen__status" role="status">
              {snapshotState.error
                ? `Snapshot: ${snapshotState.error}`
                : snapshot
                  ? `Snapshot ready · ${snapshot.contextKey}`
                  : snapshotState.loading
                    ? "Rendering snapshot…"
                    : "No snapshot yet."}
            </p>
          </div>
          <nav className="character-screen__links" aria-label="Character sections">
            <a className="button" href="#/sheet">
              Sheet
            </a>
            <a className="button" href="#/talents">
              Talents
            </a>
            <a className="button" href="#/prodigies">
              Prodigies
            </a>
            <button
              type="button"
              className="button"
              onClick={() => characterStore.undo()}
            >
              Undo last change
            </button>
          </nav>
        </section>
      ) : null}

      {catalog ? (
        <CharacterCreate
          catalog={catalog}
          onCreate={create}
          initialPreset={character.preset}
          initialAdept={character.presetAdept}
        />
      ) : (
        <p className={catalogState.error ? "screen__error" : "screen__status"}>
          {catalogState.error
            ? `Catalog unavailable: ${catalogState.error}`
            : "Loading character options..."}
        </p>
      )}

      <CharacterImport
        categoryIdFor={categoryIdFor}
        onImport={(doc) => {
          characterStore.importDoc(doc, { dirty: true });
          refreshSaved();
          window.scrollTo({ top: 0, behavior: "smooth" });
          showToast("Vault character imported.", { tone: "success" });
        }}
      />

      <SavedCharacters
        key={savedRevision}
        onOpen={(record) => {
          characterStore.load(record.doc);
          window.scrollTo({ top: 0, behavior: "smooth" });
          showToast("Loaded saved character.", { tone: "success" });
        }}
        onResetToVault={async (id) => {
          await resetSavedToVault(characterStore, id, { categoryIdFor });
          refreshSaved();
          showToast("Saved character reset to its vault state.", { tone: "success" });
        }}
        onEndgamify={async (id) => {
          await endgamifySaved(characterStore, id);
          refreshSaved();
          showToast("Endgame actions applied.", { tone: "success" });
        }}
      />
    </section>
  );
}
