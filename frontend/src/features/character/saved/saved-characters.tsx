/**
 * Saved-character list (T2.6).
 *
 * Contract: plan §6.3. CRUD comes from T2.3 (`frontend/src/db`): explicit saves
 * are listed newest first, loaded by UUID, duplicated, and deleted together with
 * their draft. Reset-to-vault and endgamify are confirm-gated and delegated to
 * `saved-actions.ts`, which applies the result through the T2.2 store.
 */

import {
  useCallback,
  useEffect,
  useId,
  useRef,
  useState,
  type FormEvent,
} from "react";

import {
  deleteCharacter,
  duplicateCharacter,
  listCharacters,
  loadCharacter,
  renameCharacter,
  type CharacterRecord,
  type CharacterSummary,
} from "../../../db/index";
import {
  CharacterIdentity,
  identityForSavedSummary,
} from "../identity/identity";
import "./saved-characters.css";

const defaultList = () => listCharacters();
const defaultLoad = (id: string) => loadCharacter(id);
const defaultRemove = (id: string) => deleteCharacter(id);
const defaultDuplicate = (id: string, options?: { name?: string }) =>
  duplicateCharacter(id, options);
const defaultRename = (id: string, name: string) =>
  renameCharacter(id, name);

export interface SavedCharactersProps {
  list?: () => Promise<CharacterSummary[]>;
  load?: (id: string) => Promise<CharacterRecord | null>;
  remove?: (id: string) => Promise<void>;
  duplicate?: (
    id: string,
    options?: { name?: string },
  ) => Promise<unknown>;
  rename?: (id: string, name: string) => Promise<unknown>;
  onOpen?: (record: CharacterRecord) => void | Promise<void>;
  onResetToVault?: (id: string) => void | Promise<unknown>;
  onReloadFromVault?: (id: string) => void | Promise<unknown>;
  onEndgamify?: (id: string) => void | Promise<unknown>;
}

type PendingKind = "delete" | "reset" | "reload" | "endgamify";

interface PendingAction {
  kind: PendingKind;
  row: CharacterSummary;
}

interface RenameDraft {
  id: string;
  value: string;
}

function messageOf(error: unknown): string {
  return error instanceof Error ? error.message : "Saved-character action failed.";
}

function originLabel(origin: CharacterSummary["origin"]): string {
  switch (origin) {
    case "vault":
      return "Vault import";
    case "preset":
      return "Preset";
    case "saved":
      return "Saved";
    default:
      return "New";
  }
}

function updatedLabel(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

function confirmVerb(kind: PendingKind): string {
  switch (kind) {
    case "reset":
      return "reset to saved vault";
    case "reload":
      return "reload from te4.org vault";
    case "endgamify":
      return "endgamify";
    default:
      return "delete";
  }
}

export function SavedCharacters({
  list,
  load = defaultLoad,
  remove = defaultRemove,
  duplicate = defaultDuplicate,
  rename = defaultRename,
  onOpen,
  onResetToVault,
  onReloadFromVault,
  onEndgamify,
}: SavedCharactersProps) {
  const headingId = useId();
  const renameFieldId = useId();
  const renameErrorId = useId();
  const renameInputRef = useRef<HTMLInputElement>(null);
  const listRef = useRef(list ?? defaultList);
  listRef.current = list ?? defaultList;

  const [rows, setRows] = useState<CharacterSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [status, setStatus] = useState<string | null>(null);
  const [pending, setPending] = useState<PendingAction | null>(null);
  const [renaming, setRenaming] = useState<RenameDraft | null>(null);
  const [renameError, setRenameError] = useState<string | null>(null);
  const renamingId = renaming?.id ?? null;

  const refresh = useCallback(async (): Promise<void> => {
    setLoading(true);
    setError(null);
    try {
      setRows(await listRef.current());
    } catch (loadError) {
      setError(messageOf(loadError));
      setRows([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  useEffect(() => {
    function refreshOnSignal(): void {
      void refresh();
    }
    function refreshWhenVisible(): void {
      if (document.visibilityState === "visible") refreshOnSignal();
    }
    window.addEventListener("focus", refreshOnSignal);
    document.addEventListener("visibilitychange", refreshWhenVisible);
    return () => {
      window.removeEventListener("focus", refreshOnSignal);
      document.removeEventListener("visibilitychange", refreshWhenVisible);
    };
  }, [refresh]);

  useEffect(() => {
    if (!renamingId) return;
    const input = renameInputRef.current;
    input?.focus();
    input?.select();
  }, [renamingId]);

  async function perform(
    key: string,
    action: () => Promise<unknown>,
    message: string,
  ): Promise<boolean> {
    setBusy(key);
    setError(null);
    setStatus(null);
    try {
      await action();
      setPending(null);
      setStatus(message);
      await refresh();
      return true;
    } catch (actionError) {
      setError(messageOf(actionError));
      return false;
    } finally {
      setBusy(null);
    }
  }

  function startRename(row: CharacterSummary): void {
    setRenaming({ id: row.id, value: row.name });
    setRenameError(null);
  }

  function cancelRename(): void {
    setRenaming(null);
    setRenameError(null);
  }

  function handleRenameSubmit(
    event: FormEvent<HTMLFormElement>,
    row: CharacterSummary,
  ): void {
    event.preventDefault();
    if (!renaming) return;

    const nextName = renaming.value.trim();
    if (!nextName) {
      setRenameError("Enter a character name.");
      renameInputRef.current?.focus();
      return;
    }
    const duplicateName = rows.some(
      (candidate) =>
        candidate.id !== row.id &&
        candidate.name.trim().toLowerCase() === nextName.toLowerCase(),
    );
    if (duplicateName) {
      setRenameError(`A character named "${nextName}" already exists.`);
      renameInputRef.current?.focus();
      return;
    }

    setRenameError(null);
    void perform(
      `rename:${row.id}`,
      () => rename(row.id, nextName),
      `Renamed ${row.name} to ${nextName}.`,
    ).then((saved) => {
      if (saved) cancelRename();
    });
  }

  function handleOpen(row: CharacterSummary): void {
    const open = onOpen;
    if (!open) return;
    void perform(
      `open:${row.id}`,
      async () => {
        const record = await load(row.id);
        if (!record) throw new Error(`Saved character not found: ${row.name}`);
        await open(record);
      },
      `Opened ${row.name}.`,
    );
  }

  function handleDuplicate(row: CharacterSummary): void {
    void perform(
      `duplicate:${row.id}`,
      () => duplicate(row.id, { name: `${row.name} copy` }),
      `Duplicated ${row.name}.`,
    );
  }

  function handleConfirm(pendingAction: PendingAction): void {
    const { kind, row } = pendingAction;
    const key = `${kind}:${row.id}`;
    if (kind === "delete") {
      void perform(key, () => remove(row.id), `Deleted ${row.name}.`);
      return;
    }
    if (kind === "reset") {
      const reset = onResetToVault;
      if (!reset) return;
      void perform(
        key,
        () => Promise.resolve(reset(row.id)),
        `Reset ${row.name} to the saved vault import.`,
      );
      return;
    }
    if (kind === "reload") {
      const reload = onReloadFromVault;
      if (!reload) return;
      void perform(
        key,
        () => Promise.resolve(reload(row.id)),
        `Reloaded ${row.name} from te4.org vault.`,
      );
      return;
    }
    const endgamify = onEndgamify;
    if (!endgamify) return;
    void perform(
      key,
      () => Promise.resolve(endgamify(row.id)),
      `Endgamified ${row.name}.`,
    );
  }

  const disabled = busy !== null;

  return (
    <section
      className="saved-characters"
      aria-labelledby={headingId}
      aria-busy={disabled}
    >
      <header className="saved-characters__header">
        <div>
          <h2 id={headingId}>Saved characters</h2>
          <p>
            {rows.length} saved character{rows.length === 1 ? "" : "s"} · newest
            first
          </p>
        </div>
      </header>

      {loading ? (
        <p className="saved-characters__status" role="status">
          Loading saved characters…
        </p>
      ) : null}
      {error ? (
        <p className="saved-characters__error" role="alert">
          {error}
        </p>
      ) : null}
      {!loading && !error && rows.length === 0 ? (
        <p className="saved-characters__status" role="status">
          No saved characters yet. Save a draft to keep it here.
        </p>
      ) : null}

      {rows.length > 0 ? (
        <ul className="saved-characters__list" aria-label="Saved characters">
          {rows.map((row) => {
            const pendingHere = pending?.row.id === row.id ? pending : null;
            const isRenaming = renamingId === row.id;
            return (
              <li key={row.id} className="saved-characters__entry">
                <div className="saved-characters__main">
                  {isRenaming ? (
                    <form
                      className="saved-characters__rename"
                      onSubmit={(event) => handleRenameSubmit(event, row)}
                    >
                      <label
                        className="saved-characters__rename-label"
                        htmlFor={`${renameFieldId}-${row.id}`}
                      >
                        Rename {row.name}
                      </label>
                      <input
                        ref={renameInputRef}
                        id={`${renameFieldId}-${row.id}`}
                        type="text"
                        value={renaming?.value ?? ""}
                        disabled={disabled}
                        aria-invalid={renameError ? true : undefined}
                        aria-describedby={
                          renameError ? renameErrorId : undefined
                        }
                        onChange={(event) =>
                          setRenaming({
                            id: row.id,
                            value: event.currentTarget.value,
                          })
                        }
                        onKeyDown={(event) => {
                          if (event.key === "Escape") {
                            event.preventDefault();
                            cancelRename();
                          }
                        }}
                      />
                      <div className="saved-characters__rename-actions">
                        <button type="submit" disabled={disabled}>
                          Save name for {row.name}
                        </button>
                        <button
                          type="button"
                          disabled={disabled}
                          onClick={cancelRename}
                        >
                          Cancel rename for {row.name}
                        </button>
                      </div>
                      {renameError ? (
                        <p
                          id={renameErrorId}
                          className="saved-characters__rename-error"
                          role="alert"
                        >
                          {renameError}
                        </p>
                      ) : null}
                    </form>
                  ) : onOpen ? (
                    <button
                      type="button"
                      className="saved-characters__identity"
                      aria-label={`Use ${row.name}`}
                      disabled={disabled}
                      onClick={() => handleOpen(row)}
                    >
                      <CharacterIdentity view={identityForSavedSummary(row)} />
                    </button>
                  ) : (
                    <CharacterIdentity view={identityForSavedSummary(row)} />
                  )}
                  <p className="saved-characters__meta">
                    {isRenaming ? `Level ${row.level} · ` : null}
                    {originLabel(row.origin)} · updated{" "}
                    <time dateTime={row.updatedAt}>
                      {updatedLabel(row.updatedAt)}
                    </time>
                  </p>
                </div>

                <div className="saved-characters__actions">
                  <button
                    type="button"
                    className="saved-characters__rename-trigger"
                    aria-label={`Rename ${row.name}`}
                    aria-expanded={isRenaming}
                    title={`Rename ${row.name}`}
                    disabled={disabled}
                    onClick={() => startRename(row)}
                  >
                    <span aria-hidden="true">✎</span>
                  </button>
                  {onOpen ? (
                    <button
                      type="button"
                      title={`Use ${row.name}`}
                      disabled={disabled}
                      onClick={() => handleOpen(row)}
                    >
                      Use
                    </button>
                  ) : null}
                  <button
                    type="button"
                    disabled={disabled}
                    onClick={() => handleDuplicate(row)}
                  >
                    Duplicate {row.name}
                  </button>
                  {row.origin === "vault" && onResetToVault ? (
                    <button
                      type="button"
                      disabled={disabled}
                      onClick={() =>
                        setPending({ kind: "reset", row })
                      }
                    >
                      Reset to saved vault for {row.name}
                    </button>
                  ) : null}
                  {row.origin === "vault" &&
                  row.vaultUrl &&
                  onReloadFromVault ? (
                    <button
                      type="button"
                      disabled={disabled}
                      onClick={() =>
                        setPending({ kind: "reload", row })
                      }
                    >
                      Reload from te4.org vault for {row.name}
                    </button>
                  ) : null}
                  {onEndgamify ? (
                    <button
                      type="button"
                      disabled={disabled}
                      onClick={() =>
                        setPending({ kind: "endgamify", row })
                      }
                    >
                      Endgamify for {row.name}
                    </button>
                  ) : null}
                  <button
                    type="button"
                    disabled={disabled}
                    onClick={() => setPending({ kind: "delete", row })}
                  >
                    Delete {row.name}
                  </button>
                </div>

                {pendingHere ? (
                  <div
                    className="saved-characters__confirm"
                    role="group"
                    aria-label={`Confirm ${confirmVerb(pendingHere.kind)} for ${row.name}`}
                  >
                    <p>
                      {pendingHere.kind === "reset"
                        ? "This discards local edits and restores the saved vault import."
                        : pendingHere.kind === "reload"
                          ? "This downloads the current te4.org vault sheet and replaces the saved character."
                          : pendingHere.kind === "endgamify"
                            ? "This sets level 50, stats 100, every modelled permanent action, and four orbs. It cannot be undone."
                            : "This removes the saved character and its draft."}
                    </p>
                    <div className="saved-characters__confirm-actions">
                      <button
                        type="button"
                        disabled={disabled}
                        onClick={() => handleConfirm(pendingHere)}
                      >
                        Confirm {confirmVerb(pendingHere.kind)} for {row.name}
                      </button>
                      <button
                        type="button"
                        disabled={disabled}
                        onClick={() => setPending(null)}
                      >
                        Cancel {confirmVerb(pendingHere.kind)} for {row.name}
                      </button>
                    </div>
                  </div>
                ) : null}
              </li>
            );
          })}
        </ul>
      ) : null}

      <p className="saved-characters__status" role="status" aria-live="polite">
        {status ?? ""}
      </p>
    </section>
  );
}
