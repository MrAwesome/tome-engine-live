/**
 * Header quick actions for unsaved character edits.
 *
 * Sits immediately left of the character chip and disappears once the document
 * is clean. Save persists the current document; Revert discards edits back to
 * the saved record (or the document's creation/import baseline).
 */

import { useState } from "react";

import { useBuilderState } from "../app/builder-state";

type BusyAction = "save" | "revert" | null;

export function CharacterQuickActions() {
  const { character, saveCurrentCharacter, revertCurrentCharacter } =
    useBuilderState();
  const [busy, setBusy] = useState<BusyAction>(null);

  if (!character.doc || !character.dirty) return null;

  const run = async (action: Exclude<BusyAction, null>, task: () => Promise<boolean>) => {
    setBusy(action);
    try {
      await task();
    } finally {
      setBusy(null);
    }
  };

  return (
    <div
      className="character-quick-actions"
      role="group"
      aria-label="Unsaved changes"
    >
      <button
        type="button"
        className="character-quick-actions__button character-quick-actions__button--primary"
        data-testid="character-save"
        disabled={busy !== null}
        onClick={() => void run("save", saveCurrentCharacter)}
      >
        {busy === "save" ? "Saving…" : "Save"}
      </button>
      <button
        type="button"
        className="character-quick-actions__button"
        data-testid="character-revert"
        disabled={busy !== null}
        onClick={() => void run("revert", revertCurrentCharacter)}
      >
        {busy === "revert" ? "Reverting…" : "Revert"}
      </button>
    </div>
  );
}
