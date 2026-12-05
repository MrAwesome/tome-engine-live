/** Character destination: create, import, saved list, and current-build actions. */

import {
  useMemo,
  useRef,
  useState,
  type KeyboardEvent as ReactKeyboardEvent,
} from "react";

import { useBuilderState } from "../builder-state";
import { makeCategoryIdResolver } from "../category-lookup";
import { showToast } from "../../components/toast/toast";
import { saveCharacter } from "../../db";
import {
  CharacterCreate,
  materialiseCreateRequest,
  type CreateCharacterRequest,
} from "../../features/character/create";
import {
  CharacterImport,
  isVaultUrl,
  type ImportHandler,
} from "../../features/character/import";
import {
  SavedCharacters,
  endgamifySaved,
  resetSavedToVault,
} from "../../features/character/saved";
import {
  CharacterIdentity,
  identityForDocument,
  identityForPreset,
} from "../../features/character/identity/identity";
import type { CharacterDoc } from "../../lib/types";
import {
  CHARACTER_TABS,
  readRememberedCharacterTab,
  rememberCharacterTab,
  type CharacterTabId,
} from "./character-tabs";
import { ReplaceCharacterDialog } from "./replace-character-dialog";
import { useReplaceCharacterPrompt } from "./replace-character";

function tabId(id: CharacterTabId): string {
  return `character-tab-${id}`;
}

function panelId(id: CharacterTabId): string {
  return `character-panel-${id}`;
}

export function CharacterScreen() {
  const {
    catalog,
    catalogState,
    character,
    characterStore,
    preset,
    startPreset,
    snapshot,
    snapshotState,
    snapshotStale,
    backendStatus,
  } = useBuilderState();
  const [savedRevision, setSavedRevision] = useState(0);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [activeTab, setActiveTab] = useState<CharacterTabId>(() =>
    readRememberedCharacterTab(),
  );
  const tabRefs = useRef<Array<HTMLButtonElement | null>>([]);
  const replace = useReplaceCharacterPrompt();

  const categoryIdFor = useMemo(() => makeCategoryIdResolver(catalog), [catalog]);
  const identityView = character.doc
    ? identityForDocument(character.doc)
    : identityForPreset(preset ?? character.preset ?? "early");
  const vaultUrl =
    character.doc?.origin === "vault" &&
    character.doc.vault &&
    isVaultUrl(character.doc.vault.url)
      ? character.doc.vault.url
      : null;
  const vaultCharacterName =
    character.doc?.name ||
    character.doc?.vault?.raw_label ||
    "this character";
  const refreshSaved = () => setSavedRevision((value) => value + 1);

  const selectTab = (tab: CharacterTabId): void => {
    setActiveTab(tab);
    rememberCharacterTab(tab);
  };

  const moveTab = (
    event: ReactKeyboardEvent<HTMLButtonElement>,
    index: number,
  ): void => {
    let nextIndex: number | null = null;
    if (event.key === "ArrowRight")
      nextIndex = (index + 1) % CHARACTER_TABS.length;
    else if (event.key === "ArrowLeft")
      nextIndex = (index - 1 + CHARACTER_TABS.length) % CHARACTER_TABS.length;
    else if (event.key === "Home") nextIndex = 0;
    else if (event.key === "End") nextIndex = CHARACTER_TABS.length - 1;

    if (nextIndex === null) return;
    event.preventDefault();
    const next = CHARACTER_TABS[nextIndex];
    selectTab(next.id);
    tabRefs.current[nextIndex]?.focus();
  };

  const replaceTarget = (targetId?: string | null) => ({
    doc: character.doc,
    dirty: character.dirty,
    mode: character.mode,
    targetId,
  });

  const create = async (request: CreateCharacterRequest): Promise<void> => {
    if (!(await replace.requestReplace(replaceTarget(request.input.id)))) {
      return;
    }
    materialiseCreateRequest(characterStore, request);
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  const importCharacter = async (doc: CharacterDoc): Promise<boolean> => {
    if (!(await replace.requestReplace(replaceTarget(doc.id)))) return false;
    characterStore.importDoc(doc, { dirty: true });
    refreshSaved();
    selectTab("create");
    window.scrollTo({ top: 0, behavior: "smooth" });
    showToast("Vault character imported.", { tone: "success" });
    return true;
  };

  const importHandler: ImportHandler = (doc) => importCharacter(doc);

  const saveCurrent = async (): Promise<boolean> => {
    if (!character.doc) return true;
    setSaving(true);
    setSaveError(null);
    try {
      await saveCharacter(character.doc);
      characterStore.markSaved();
      refreshSaved();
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

  const snapshotText = !character.doc
    ? null
    : snapshotState.error
      ? `Snapshot unavailable: ${snapshotState.error}`
      : snapshot
        ? snapshotStale
          ? `Updating snapshot for ${character.doc.name || "this character"}…`
          : `Snapshot ready for ${character.doc.name || "this character"} · level ${character.doc.level} · ToME ${snapshot.engine.version}`
        : snapshotState.loading
          ? "Rendering snapshot…"
          : "No snapshot yet.";

  return (
    <section className="screen screen--wide character-screen" aria-labelledby="character-title">
      <header className="screen__header">
        <h1 id="character-title" className="screen__title">
          Character
        </h1>
        {character.doc ? (
          <button
            type="button"
            className="button button--secondary"
            onClick={() => void saveCurrent()}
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

      <section
        className="character-screen__current"
        aria-labelledby="current-title"
      >
        <div>
          <CharacterIdentity
            view={identityView}
            heading="h2"
            headingId="current-title"
          />
          {!character.doc && startPreset ? (
            <button
              type="button"
              className="button character-screen__start"
              onClick={() => startPreset?.()}
            >
              Start from this preset
            </button>
          ) : null}
          {character.doc ? (
            <p className="screen__summary">
              {character.doc.origin}
              {character.dirty ? " · unsaved changes" : " · saved"}
            </p>
          ) : null}
          {character.doc ? (
            <p className="screen__status" role="status">
              {snapshotText}
            </p>
          ) : null}
        </div>
        {vaultUrl ? (
          <a
            className="character-screen__vault-link"
            href={vaultUrl}
            target="_blank"
            rel="noopener noreferrer"
            aria-label={`Go to vault for ${vaultCharacterName}`}
          >
            Go to vault
          </a>
        ) : null}
      </section>

      <div
        className="character-screen__tabs"
        role="tablist"
        aria-label="Character sections"
      >
        {CHARACTER_TABS.map((tab, index) => (
          <button
            key={tab.id}
            ref={(node) => {
              tabRefs.current[index] = node;
            }}
            id={tabId(tab.id)}
            type="button"
            role="tab"
            className="character-screen__tab"
            aria-selected={activeTab === tab.id}
            aria-controls={panelId(tab.id)}
            tabIndex={activeTab === tab.id ? 0 : -1}
            onClick={() => selectTab(tab.id)}
            onKeyDown={(event) => moveTab(event, index)}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {CHARACTER_TABS.map((tab) => (
        <div
          key={tab.id}
          id={panelId(tab.id)}
          className="character-screen__panel"
          role="tabpanel"
          aria-labelledby={tabId(tab.id)}
          tabIndex={activeTab === tab.id ? 0 : -1}
          hidden={activeTab !== tab.id}
        >
          {tab.id === "create" ? (
            catalog ? (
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
            )
          ) : null}

          {tab.id === "import" ? (
            <CharacterImport
              categoryIdFor={categoryIdFor}
              onImport={importHandler}
              backendDown={backendStatus === "down"}
            />
          ) : null}

          {tab.id === "saved" ? (
            <SavedCharacters
              key={savedRevision}
              onOpen={async (record) => {
                if (!(await replace.requestReplace(replaceTarget(record.id)))) {
                  return;
                }
                characterStore.load(record.doc);
                window.scrollTo({ top: 0, behavior: "smooth" });
                showToast("Loaded saved character.", { tone: "success" });
              }}
              onResetToVault={async (id) => {
                await resetSavedToVault(characterStore, id, { categoryIdFor });
                refreshSaved();
                showToast("Saved character reset to its vault state.", {
                  tone: "success",
                });
              }}
              onEndgamify={async (id) => {
                await endgamifySaved(characterStore, id);
                refreshSaved();
                showToast("Endgame actions applied.", { tone: "success" });
              }}
            />
          ) : null}
        </div>
      ))}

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
