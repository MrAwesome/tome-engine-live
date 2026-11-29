/**
 * Import screen (T4.11): one field accepts a canonical vault URL or a te4.org
 * username.
 *
 * Contract: `docs/builder-contract.md` §Vault additions; the T4.10 payload adds
 * top-level `icon_layers`, ordered back-to-front. The whole character row is
 * the import affordance; its name is a normal link to the vault page, so the
 * import action does not hide the source.
 *
 * The component owns only loading/selection state. It produces a `CharacterDoc`
 * through `vaultToCharacterDoc` and calls `onImport`; the app shell wires that
 * callback to the T2.2 store (`importVaultIntoStore` / `importPlayerIntoStore`).
 */

import { useId, useState, type FormEvent } from "react";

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
  VaultResponseWithLayers,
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

interface VaultPreview {
  vault: VaultResponseWithLayers;
  layers: string[];
}

function messageOf(error: unknown): string {
  return error instanceof Error ? error.message : "Import failed.";
}

function looksLikeUrl(value: string): boolean {
  return value.includes("://");
}

/** Keep only the local, ordered layers the vault parser guarantees. */
function safeLayers(value: unknown): string[] {
  if (!Array.isArray(value)) return [];
  return value.filter(
    (layer): layer is string =>
      typeof layer === "string" &&
      layer.startsWith("/images/") &&
      !layer.includes(".."),
  );
}

function vaultName(vault: VaultResponseWithLayers): string {
  return vault.character.name?.trim() || vault.character.raw_label?.trim() || vault.url;
}

function Doll({ layers }: { layers: string[] }) {
  if (layers.length === 0) return null;
  return (
    <span className="character-import__doll" aria-hidden="true">
      {layers.map((src, index) => (
        <img
          key={`${src}:${index}`}
          src={src}
          alt=""
          width={64}
          height={64}
          draggable={false}
        />
      ))}
    </span>
  );
}

interface CharacterRowProps {
  name: string;
  vaultUrl: string;
  meta: string[];
  layers: string[];
  isDead?: boolean;
  isWinner?: boolean;
  disabled: boolean;
  busy: boolean;
  onSelect: () => void;
}

function CharacterRow({
  name,
  vaultUrl,
  meta,
  layers,
  isDead = false,
  isWinner = false,
  disabled,
  busy,
  onSelect,
}: CharacterRowProps) {
  const statusClass = isWinner
    ? "character-import__entry--winner"
    : isDead
      ? "character-import__entry--dead"
      : "";
  const classes = [
    "character-import__entry",
    statusClass,
    busy ? "character-import__entry--busy" : "",
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <li className={classes}>
      <button
        type="button"
        className="character-import__row-action"
        aria-label={`Import ${name} from the vault`}
        disabled={disabled}
        onClick={onSelect}
      />
      <div className="character-import__entry-content">
        <Doll layers={layers} />
        <div className="character-import__entry-main">
          <a
            className="character-import__name"
            href={vaultUrl}
            target="_blank"
            rel="noreferrer"
          >
            {name}
          </a>
          {meta.length > 0 ? (
            <p className="character-import__meta">{meta.join(" · ")}</p>
          ) : null}
        </div>
        <div className="character-import__badges">
          {isDead ? (
            <span className="character-import__badge character-import__badge--dead">
              Dead
            </span>
          ) : null}
          {isWinner ? (
            <span className="character-import__badge character-import__badge--winner">
              Winner
            </span>
          ) : null}
        </div>
      </div>
    </li>
  );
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
  const inputHeadingId = useId();
  const inputId = useId();
  const hintId = useId();
  const resultsHeadingId = useId();

  const [query, setQuery] = useState("");
  const [loadedUsername, setLoadedUsername] = useState<string | null>(null);
  const [listingLimit, setListingLimit] = useState(pageSize);
  const [players, setPlayers] = useState<PlayerCharacter[]>([]);
  const [preview, setPreview] = useState<VaultPreview | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [status, setStatus] = useState<string | null>(null);

  async function commit(
    vault: VaultResponseWithLayers,
    character?: PlayerCharacter,
  ): Promise<CharacterDoc> {
    if (!onImport) {
      throw new Error("No import handler configured.");
    }
    const doc = vaultToCharacterDoc(vault, {
      id: idFactory?.(),
      now: now(),
      name: character?.name,
      categoryIdFor,
    });
    if (character) {
      await onImport(doc, {
        kind: "player",
        vaultUrl: character.character_vault_link,
        character,
      });
    } else {
      await onImport(doc, { kind: "vault", url: vault.url });
    }
    return doc;
  }

  async function loadListing(name: string, limit: number): Promise<void> {
    const response = await loadPlayerCharacters(name, limit);
    setPlayers(response.characters);
    setListingLimit(limit);
    setLoadedUsername(name);
  }

  async function handleVault(url: string): Promise<void> {
    setBusy("vault");
    try {
      const vault = await loadVault(url);
      setPreview({ vault, layers: safeLayers(vault.icon_layers) });
      setPlayers([]);
      setLoadedUsername(null);
      setStatus("Vault loaded. Select the row to import.");
    } catch (error) {
      setPreview(null);
      setFormError(messageOf(error));
    } finally {
      setBusy(null);
    }
  }

  async function handleListing(name: string): Promise<void> {
    setBusy("listing");
    try {
      setPreview(null);
      await loadListing(name, pageSize);
      setStatus(`Loaded characters for ${name}. Select a row to import.`);
    } catch (error) {
      setPlayers([]);
      setLoadedUsername(null);
      setFormError(messageOf(error));
    } finally {
      setBusy(null);
    }
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const value = query.trim();
    setFormError(null);
    setActionError(null);
    setStatus(null);

    if (!value) {
      setFormError("Enter a vault URL or te4.org username.");
      return;
    }
    if (isVaultUrl(value)) {
      await handleVault(value);
      return;
    }
    if (looksLikeUrl(value)) {
      setFormError(
        "Enter a canonical vault URL such as https://te4.org/characters/…",
      );
      return;
    }
    await handleListing(value);
  }

  async function handleLoadMore() {
    if (!loadedUsername) return;
    setFormError(null);
    setBusy("more");
    try {
      await loadListing(loadedUsername, listingLimit + pageSize);
    } catch (error) {
      setFormError(messageOf(error));
    } finally {
      setBusy(null);
    }
  }

  async function handlePreviewImport() {
    if (!preview) return;
    setActionError(null);
    setStatus(null);
    setBusy(`row:${preview.vault.url}`);
    try {
      const doc = await commit(preview.vault);
      setStatus(`Imported ${doc.name}.`);
    } catch (error) {
      setActionError(messageOf(error));
    } finally {
      setBusy(null);
    }
  }

  async function handlePlayerImport(character: PlayerCharacter) {
    setActionError(null);
    setStatus(null);
    setBusy(`row:${character.character_vault_link}`);
    try {
      const vault = await loadVault(character.character_vault_link);
      const doc = await commit(vault, character);
      setStatus(`Imported ${doc.name} from ${loadedUsername ?? "the listing"}.`);
    } catch (error) {
      setActionError(messageOf(error));
    } finally {
      setBusy(null);
    }
  }

  const hasMore = loadedUsername !== null && players.length >= listingLimit;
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
          Paste a te4.org vault link or enter a username. Select any character
          row to import its sheet. Imported talents are not re-learnt.
        </p>
      </header>

      <section
        className="character-import__section"
        aria-labelledby={inputHeadingId}
      >
        <h3 id={inputHeadingId}>Vault or username</h3>
        <form className="character-import__form" onSubmit={handleSubmit} noValidate>
          <label htmlFor={inputId}>Vault URL or te4.org username</label>
          <input
            id={inputId}
            type="text"
            inputMode="url"
            autoComplete="off"
            autoCapitalize="off"
            spellCheck={false}
            value={query}
            aria-describedby={hintId}
            placeholder="https://te4.org/characters/… or username"
            onChange={(event) => setQuery(event.target.value)}
          />
          <p id={hintId} className="character-import__hint">
            A vault link opens that character directly; a username lists recent
            vault entries. Dead and winning characters are marked by colour and
            text.
          </p>
          <button type="submit" disabled={disabled}>
            Load character
          </button>
        </form>
        {formError ? (
          <p className="character-import__error" role="alert">
            {formError}
          </p>
        ) : null}
      </section>

      {preview || loadedUsername ? (
        <section
          className="character-import__section"
          aria-labelledby={resultsHeadingId}
        >
          <h3 id={resultsHeadingId}>
            {preview ? "Vault character" : `Characters for ${loadedUsername}`}
          </h3>

          {preview ? (
            <ul className="character-import__list" aria-label="Vault character">
              <CharacterRow
                name={vaultName(preview.vault)}
                vaultUrl={preview.vault.url}
                meta={
                  preview.vault.character.raw_label
                    ? [preview.vault.character.raw_label]
                    : []
                }
                layers={preview.layers}
                disabled={disabled}
                busy={busy === `row:${preview.vault.url}`}
                onSelect={() => {
                  void handlePreviewImport();
                }}
              />
            </ul>
          ) : null}

          {!preview && loadedUsername && players.length === 0 ? (
            <p className="character-import__meta">
              No characters found for {loadedUsername}.
            </p>
          ) : null}

          {!preview && players.length > 0 ? (
            <ul
              className="character-import__list"
              aria-label={`Characters for ${loadedUsername}`}
            >
              {players.map((character, index) => {
                const name = character.name ?? character.character_name;
                const meta = [
                  character.level !== undefined
                    ? `Level ${character.level}`
                    : null,
                  character.race ?? null,
                  character.class ?? null,
                  character.last_updated || null,
                ].filter((part): part is string => Boolean(part));
                return (
                  <CharacterRow
                    key={`${character.character_vault_link}:${index}`}
                    name={name}
                    vaultUrl={character.character_vault_link}
                    meta={meta}
                    layers={safeLayers(character.icon_layers)}
                    isDead={character.is_dead}
                    isWinner={character.is_winner}
                    disabled={disabled}
                    busy={busy === `row:${character.character_vault_link}`}
                    onSelect={() => {
                      void handlePlayerImport(character);
                    }}
                  />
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
      ) : null}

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
