/**
 * Header character dropdown.
 *
 * One control replaces the old preset selector and character chip: presets are
 * browsable even without a character, saved vault imports and created builds sit
 * beside them, and per-row reset actions live behind a 3-dot menu.
 */

import { useEffect, useRef, useState } from "react";

import { useBuilderState } from "../app/builder-state";
import { navigate, routeFromHash } from "../app/router";
import { listCharacters, loadCharacter, saveCharacter } from "../db";
import type { CharacterSummary } from "../db";
import type { CharacterDoc, PresetId } from "../lib/types";
import { emptyOverrides } from "../features/character/state/ops";
import { CharacterAvatar } from "../features/character/avatar/avatar";
import { isVaultUrl } from "../features/character/import/vault";
import { PRESET_OPTIONS } from "./preset-selector";

type RowKind = "preset" | "imported" | "created";

interface CharacterRow {
  key: string;
  kind: RowKind;
  label: string;
  presetId?: PresetId;
  savedId?: string;
  current?: boolean;
  vaultUrl?: string;
}

function resetDoc(doc: CharacterDoc, origin: CharacterDoc["origin"]): CharacterDoc {
  return {
    ...doc,
    origin,
    ops: [],
    overrides: emptyOverrides(),
    pools: { mode: "computed", manual: {} },
    meta: { ...doc.meta, updatedAt: new Date().toISOString() },
  };
}

export function CharacterChip() {
  const { character, characterStore, preset, adept, setPreset, setAdept } =
    useBuilderState();
  const [open, setOpen] = useState(false);
  const [actionsFor, setActionsFor] = useState<string | null>(null);
  const [saved, setSaved] = useState<CharacterSummary[]>([]);
  const rootRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);

  const doc = character.doc;

  useEffect(() => {
    if (typeof indexedDB === "undefined") return undefined;
    let cancelled = false;
    const refresh = () => {
      listCharacters()
        .then((next) => {
          if (!cancelled) setSaved(next);
        })
        .catch(() => {
          // A blocked or unavailable database only hides saved rows.
        });
    };
    refresh();
    // A save/import in another tab is only visible to this one on wake.
    window.addEventListener("focus", refresh);
    const onVisibilityChange = () => {
      if (document.visibilityState !== "hidden") refresh();
    };
    document.addEventListener("visibilitychange", onVisibilityChange);
    return () => {
      cancelled = true;
      window.removeEventListener("focus", refresh);
      document.removeEventListener("visibilitychange", onVisibilityChange);
    };
  }, [doc?.id, character.docHash]);

  useEffect(() => {
    if (!open) return undefined;
    const onPointerDown = (event: PointerEvent) => {
      if (!rootRef.current?.contains(event.target as Node)) {
        setOpen(false);
        setActionsFor(null);
      }
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      if (actionsFor) {
        setActionsFor(null);
        return;
      }
      setOpen(false);
      triggerRef.current?.focus();
    };
    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open, actionsFor]);

  const close = () => {
    setOpen(false);
    setActionsFor(null);
  };

  const savedIds = new Set(saved.map((row) => row.id));
  const savedIdForDoc = doc && savedIds.has(doc.id) ? doc.id : undefined;

  const presetRows: CharacterRow[] = PRESET_OPTIONS.map((option) => ({
    key: `preset:${option.id}`,
    kind: "preset",
    label: option.label,
    presetId: option.id,
    current: !doc && preset === option.id,
  }));

  const importedRows: CharacterRow[] = saved
    .filter((row) => row.origin === "vault")
    .map((row) => ({
      key: `saved:${row.id}`,
      kind: "imported",
      label: `${row.name || "Unnamed"} · level ${row.level}`,
      savedId: row.id,
      current: doc?.id === row.id,
      vaultUrl: row.vaultUrl,
    }));
  if (doc?.origin === "vault" && !savedIds.has(doc.id)) {
    importedRows.unshift({
      key: `current:${doc.id}`,
      kind: "imported",
      label: `${doc.name || "Unnamed"} · level ${doc.level}`,
      current: true,
      vaultUrl: doc.vault?.url,
    });
  }

  const createdRows: CharacterRow[] = saved
    .filter((row) => row.origin === "new" || row.origin === "saved")
    .map((row) => ({
      key: `saved:${row.id}`,
      kind: "created",
      label: `${row.name || "Unnamed"} · level ${row.level}`,
      savedId: row.id,
      current: doc?.id === row.id,
    }));
  if (
    doc &&
    (doc.origin === "new" || doc.origin === "saved") &&
    !savedIds.has(doc.id)
  ) {
    createdRows.unshift({
      key: `current:${doc.id}`,
      kind: "created",
      label: `${doc.name || "Unnamed"} · level ${doc.level}`,
      current: true,
    });
  }

  const presetOption = PRESET_OPTIONS.find((option) => option.id === preset);
  const presetName = presetOption?.label ?? preset;

  const currentLabel = doc
    ? `${doc.name || "Unnamed"} · level ${doc.level}`
    : presetName;
  const triggerHeading = doc ? "Character:" : "Preset:";

  const selectRow = (row: CharacterRow) => {
    if (row.kind === "preset" && row.presetId) {
      const applied = setPreset(row.presetId);
      close();
      void applied.then((ok) => {
        if (!ok) return;
        if (routeFromHash(window.location.hash).id !== "search") {
          navigate("#/search");
        }
      });
      return;
    }
    if (row.savedId) {
      void loadCharacter(row.savedId)
        .then((record) => {
          if (record) characterStore.load(record.doc);
          close();
        })
        .catch(() => close());
    }
  };

  const resetToPreset = (row: CharacterRow) => {
    if (!row.presetId) return;
    setPreset(row.presetId);
    if (doc) characterStore.load(resetDoc(doc, "preset"));
    close();
  };

  const resetToSaved = (row: CharacterRow) => {
    const id = row.savedId ?? (row.current ? savedIdForDoc : undefined);
    if (!id) return;
    void loadCharacter(id)
      .then((record) => {
        if (record) characterStore.load(record.doc);
        close();
      })
      .catch(() => close());
  };

  const resetToSavedVault = (row: CharacterRow) => {
    if (row.savedId) {
      void loadCharacter(row.savedId)
        .then(async (record) => {
          if (!record) {
            close();
            return;
          }
          const next = resetDoc(record.doc, "vault");
          await saveCharacter(next);
          characterStore.load(next);
          close();
        })
        .catch(() => close());
      return;
    }
    if (row.current && doc?.vault) {
      characterStore.importDoc(resetDoc(doc, "vault"), { dirty: true });
      close();
    }
  };

  const canResetSaved = (row: CharacterRow) =>
    Boolean(
      (row.savedId && savedIds.has(row.savedId)) ||
        (row.current && savedIdForDoc),
    );

  const canResetSavedVault = (row: CharacterRow) =>
    row.kind === "imported" &&
    Boolean(row.savedId || (row.current && doc?.vault));

  const renderGroup = (label: string, rows: CharacterRow[], empty: string) => (
    <div className="character-chip__group" role="group" aria-label={label}>
      <p className="character-chip__group-title">{label}</p>
      {rows.length === 0 ? (
        <p className="character-chip__empty">{empty}</p>
      ) : (
        rows.map((row) => (
          <div
            key={row.key}
            className="character-chip__row"
            data-current={row.current ? "true" : undefined}
          >
            <button
              type="button"
              className="character-chip__select"
              aria-pressed={row.current}
              onClick={() => selectRow(row)}
            >
              {row.kind === "preset" ? (
                <span className="character-chip__marker" aria-hidden="true">
                  ⚡
                </span>
              ) : null}
              <span>{row.label}</span>
            </button>
            <button
              type="button"
              className="character-chip__kebab"
              aria-label={`Actions for ${row.label}`}
              aria-expanded={actionsFor === row.key}
              onClick={() =>
                setActionsFor((current) => (current === row.key ? null : row.key))
              }
            >
              <span aria-hidden="true">⋯</span>
            </button>
            {actionsFor === row.key ? (
              <div
                className="character-chip__actions"
                role="group"
                aria-label={`Actions for ${row.label}`}
              >
                {row.kind === "imported" &&
                row.vaultUrl &&
                isVaultUrl(row.vaultUrl) ? (
                  <a
                    className="character-chip__vault-link"
                    href={row.vaultUrl}
                    target="_blank"
                    rel="noopener noreferrer"
                    aria-label={`Go to vault for ${row.label}`}
                    onClick={close}
                  >
                    Go to vault
                  </a>
                ) : null}
                <button
                  type="button"
                  className="character-chip__action"
                  disabled={row.kind !== "preset"}
                  onClick={() => resetToPreset(row)}
                >
                  Reset to preset
                </button>
                <button
                  type="button"
                  className="character-chip__action"
                  disabled={!canResetSaved(row)}
                  onClick={() => resetToSaved(row)}
                >
                  Reset to saved
                </button>
                <button
                  type="button"
                  className="character-chip__action"
                  disabled={!canResetSavedVault(row)}
                  onClick={() => resetToSavedVault(row)}
                >
                  Reset to saved vault
                </button>
              </div>
            ) : null}
          </div>
        ))
      )}
    </div>
  );

  return (
    <div
      className="character-chip"
      role="group"
      aria-label="Current character"
      ref={rootRef}
    >
      <button
        ref={triggerRef}
        type="button"
        className="character-chip__trigger"
        aria-haspopup="true"
        aria-expanded={open}
        aria-controls="character-menu"
        aria-label={`${triggerHeading} ${currentLabel}`}
        onClick={() => {
          setOpen((current) => !current);
          setActionsFor(null);
        }}
      >
        {doc ? (
          <CharacterAvatar
            race={doc.identity.race}
            subrace={doc.identity.subrace}
            characterClass={doc.identity.subclass || doc.identity.class}
            sex={doc.identity.sex}
            layers={doc.vault?.icon_layers}
            size={24}
            label={currentLabel}
          />
        ) : null}
        <span className="character-chip__label">{triggerHeading}</span>
        <span className="character-chip__value">{currentLabel}</span>
        <span className="character-chip__caret" aria-hidden="true">
          ▾
        </span>
      </button>
      {open ? (
        <div
          id="character-menu"
          className="character-chip__menu"
          role="group"
          aria-label="Character menu"
        >
          {renderGroup("Presets", presetRows, "No presets.")}
          {renderGroup("Imported", importedRows, "No imported characters.")}
          {renderGroup("Created", createdRows, "No created characters.")}
          <label className="character-chip__adept">
            <input
              type="checkbox"
              checked={adept}
              onChange={(event) => setAdept(event.currentTarget.checked)}
            />
            <span>Adept</span>
          </label>
        </div>
      ) : null}
    </div>
  );
}
