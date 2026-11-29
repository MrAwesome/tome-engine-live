/**
 * Import screen (T2.6): canonical vault URL or a te4.org username listing.
 *
 * Contract: `docs/builder-contract.md` §Vault additions; plan §6.3 and §7.9.
 * The component owns only loading/selection state. It produces a
 * `CharacterDoc` through `vaultToCharacterDoc` and calls `onImport`; the app
 * shell wires that callback to the T2.2 store
 * (`importVaultIntoStore` / `importPlayerIntoStore`).
 */

import { useId, useState, type FormEvent } from "react";

import type { VaultResponse } from "../../../lib/api";
import type { CharacterDoc } from "../../../lib/types";
import {
  loadPlayerCharacters as defaultLoadPlayers,
  loadVaultCharacter as defaultLoadVault,
} from "./loaders";
import type {
  ImportHandler,
  PlayerCharacter,
  PlayerCharactersLoader,
  VaultLoader,
} from "./types";
import { isVaultUrl, vaultToCharacterDoc } from "./vault";
import "./character-import.css";

export interface CharacterImportProps {
  /** Injected listing loader; defaults to the player-characters proxy. */
  loadPlayerCharacters?: PlayerCharactersLoader;
  /** Injected vault loader; defaults to `getVault` in `lib/api`. */
  loadVault?: VaultLoader;
  /** Receives the produced document. Wire to `store.importDoc(doc)`. */
  onImport?: ImportHandler;
  /** Initial page size for the username listing. Default 10. */
  pageSize?: number;
  now?: () => string;
  idFactory?: () => string;
  /** Maps vault display labels to engine category IDs. */
  categoryIdFor?: (name: string) => string | undefined;
}

function messageOf(error: unknown): string {
  return error instanceof Error ? error.message : "Import failed.";
}

export function CharacterImport({
  loadPlayerCharacters = defaultLoadPlayers,
  loadVault = defaultLoadVault,
  onImport,
  pageSize = 10,
  now = () => new Date().toISOString(),
  idFactory,
  categoryIdFor,
}: CharacterImportProps) {
  const headingId = useId();
  const vaultHeadingId = useId();
  const listingHeadingId = useId();
  const vaultInputId = useId();
  const vaultHintId = useId();
  const usernameInputId = useId();
  const usernameHintId = useId();

  const [vaultUrl, setVaultUrl] = useState("");
  const [username, setUsername] = useState("");
  const [loadedUsername, setLoadedUsername] = useState<string | null>(null);
  const [listingLimit, setListingLimit] = useState(pageSize);
  const [players, setPlayers] = useState<PlayerCharacter[]>([]);
  const [busy, setBusy] = useState<string | null>(null);
  const [vaultError, setVaultError] = useState<string | null>(null);
  const [listingError, setListingError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [status, setStatus] = useState<string | null>(null);

  async function commit(vault: VaultResponse): Promise<CharacterDoc> {
    if (!onImport) {
      throw new Error("No import handler configured.");
    }
    const doc = vaultToCharacterDoc(vault, {
      id: idFactory?.(),
      now: now(),
      categoryIdFor,
    });
    await onImport(doc, { kind: "vault", url: vault.url });
    return doc;
  }

  async function loadListing(name: string, limit: number): Promise<void> {
    const response = await loadPlayerCharacters(name, limit);
    setPlayers(response.characters);
    setListingLimit(limit);
    setLoadedUsername(name);
  }

  async function handleVaultSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const url = vaultUrl.trim();
    setActionError(null);
    setStatus(null);
    if (!isVaultUrl(url)) {
      setVaultError(
        "Enter a canonical vault URL such as https://te4.org/characters/…",
      );
      return;
    }

    setVaultError(null);
    setBusy("vault");
    try {
      const vault = await loadVault(url);
      const doc = await commit(vault);
      setStatus(`Imported ${doc.name} from the vault.`);
    } catch (error) {
      setVaultError(messageOf(error));
    } finally {
      setBusy(null);
    }
  }

  async function handleUsernameSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const name = username.trim();
    setActionError(null);
    setStatus(null);
    setListingError(null);
    if (!name) {
      setListingError("Enter a te4.org username.");
      return;
    }

    setBusy("listing");
    try {
      await loadListing(name, pageSize);
      setStatus(`Loaded characters for ${name}.`);
    } catch (error) {
      setPlayers([]);
      setLoadedUsername(null);
      setListingError(messageOf(error));
    } finally {
      setBusy(null);
    }
  }

  async function handleLoadMore() {
    if (!loadedUsername) return;
    setListingError(null);
    setBusy("more");
    try {
      await loadListing(loadedUsername, listingLimit + pageSize);
    } catch (error) {
      setListingError(messageOf(error));
    } finally {
      setBusy(null);
    }
  }

  async function handlePlayerImport(character: PlayerCharacter) {
    setActionError(null);
    setStatus(null);
    setBusy(`player:${character.character_vault_link}`);
    try {
      const vault = await loadVault(character.character_vault_link);
      if (!onImport) throw new Error("No import handler configured.");
      const doc = vaultToCharacterDoc(vault, {
        id: idFactory?.(),
        now: now(),
        name: character.name,
        categoryIdFor,
      });
      await onImport(doc, {
        kind: "player",
        vaultUrl: character.character_vault_link,
        character,
      });
      setStatus(`Imported ${doc.name} from ${loadedUsername ?? "the listing"}.`);
    } catch (error) {
      setActionError(messageOf(error));
    } finally {
      setBusy(null);
    }
  }

  const hasMore =
    loadedUsername !== null && players.length >= listingLimit;
  const disabled = busy !== null;

  return (
    <section
      className="character-import"
      aria-labelledby={headingId}
      aria-busy={disabled}
    >
      <header className="character-import__header">
        <h2 id={headingId}>Import a character</h2>
        <p>
          Read the character sheet from a te4.org vault link, or list a
          username&apos;s recent characters. Imported talents are not
          re-learnt.
        </p>
      </header>

      <section
        className="character-import__section"
        aria-labelledby={vaultHeadingId}
      >
        <h3 id={vaultHeadingId}>Vault link</h3>
        <form className="character-import__form" onSubmit={handleVaultSubmit} noValidate>
          <label htmlFor={vaultInputId}>Vault URL</label>
          <input
            id={vaultInputId}
            type="url"
            inputMode="url"
            autoComplete="url"
            spellCheck={false}
            value={vaultUrl}
            aria-describedby={vaultHintId}
            placeholder="https://te4.org/characters/…/tome/…"
            onChange={(event) => setVaultUrl(event.target.value)}
          />
          <p id={vaultHintId} className="character-import__hint">
            Paste the character vault address exactly as te4.org shows it.
          </p>
          <button type="submit" disabled={disabled}>
            Import vault
          </button>
        </form>
        {vaultError ? (
          <p className="character-import__error" role="alert">
            {vaultError}
          </p>
        ) : null}
      </section>

      <section
        className="character-import__section"
        aria-labelledby={listingHeadingId}
      >
        <h3 id={listingHeadingId}>Character listing</h3>
        <form
          className="character-import__form"
          onSubmit={handleUsernameSubmit}
          noValidate
        >
          <label htmlFor={usernameInputId}>te4.org username</label>
          <input
            id={usernameInputId}
            type="text"
            autoComplete="username"
            spellCheck={false}
            value={username}
            aria-describedby={usernameHintId}
            onChange={(event) => setUsername(event.target.value)}
          />
          <p id={usernameHintId} className="character-import__hint">
            Lists the most recent vault entries. Dead and winning characters
            are marked by colour and text.
          </p>
          <button type="submit" disabled={disabled}>
            Load characters
          </button>
        </form>
        {listingError ? (
          <p className="character-import__error" role="alert">
            {listingError}
          </p>
        ) : null}

        {loadedUsername && players.length > 0 ? (
          <ul
            className="character-import__list"
            aria-label={`Characters for ${loadedUsername}`}
          >
            {players.map((character, index) => {
              const rowStatus = character.is_winner
                ? "character-import__entry--winner"
                : character.is_dead
                  ? "character-import__entry--dead"
                  : "";
              return (
                <li
                  key={`${character.character_vault_link}:${index}`}
                  className={`character-import__entry ${rowStatus}`.trim()}
                >
                  <div className="character-import__entry-main">
                    <p className="character-import__name">
                      {character.character_name}
                    </p>
                    <p className="character-import__meta">
                      {character.level !== undefined
                        ? `Level ${character.level}`
                        : null}
                      {character.race ? ` · ${character.race}` : null}
                      {character.class ? ` · ${character.class}` : null}
                      {character.last_updated
                        ? ` · ${character.last_updated}`
                        : null}
                    </p>
                  </div>
                  <div className="character-import__badges">
                    {character.is_dead ? (
                      <span className="character-import__badge character-import__badge--dead">
                        Dead
                      </span>
                    ) : null}
                    {character.is_winner ? (
                      <span className="character-import__badge character-import__badge--winner">
                        Winner
                      </span>
                    ) : null}
                  </div>
                  <button
                    type="button"
                    className="character-import__select"
                    disabled={disabled}
                    onClick={() => {
                      void handlePlayerImport(character);
                    }}
                  >
                    Import {character.character_name}
                  </button>
                </li>
              );
            })}
          </ul>
        ) : null}

        {hasMore ? (
          <button
            type="button"
            className="character-import__more"
            disabled={disabled}
            onClick={() => {
              void handleLoadMore();
            }}
          >
            Load more characters
          </button>
        ) : null}
      </section>

      {actionError ? (
        <p className="character-import__error" role="alert">
          {actionError}
        </p>
      ) : null}
      <p className="character-import__status" role="status" aria-live="polite">
        {busy === "listing"
          ? "Loading character list…"
          : busy === "more"
            ? "Loading more characters…"
            : busy === "vault"
              ? "Reading vault character…"
              : busy
                ? "Importing character…"
                : status ?? ""}
      </p>
    </section>
  );
}
