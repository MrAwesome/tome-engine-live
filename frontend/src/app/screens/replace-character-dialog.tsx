/**
 * Confirmation dialog shown before a dirty character is replaced.
 *
 * Uses the shared modal shell so Escape, focus trapping, and focus restoration
 * behave like the rest of the builder. The dialog itself has no opinion about
 * which action requested the replacement; the screen saves or discards the
 * current draft before resolving that work.
 */

import { Modal } from "../../components/modal";

export interface ReplaceCharacterDialogProps {
  open: boolean;
  characterName: string;
  saving?: boolean;
  onSaveAndContinue: () => void | Promise<void>;
  onReplaceWithoutSaving: () => void;
  onCancel: () => void;
}

// Stable identity so the modal's close handler does not churn while busy.
const ignoreClose = () => {};

export function ReplaceCharacterDialog({
  open,
  characterName,
  saving = false,
  onSaveAndContinue,
  onReplaceWithoutSaving,
  onCancel,
}: ReplaceCharacterDialogProps) {
  const name = characterName.trim() || "the current character";

  return (
    <Modal
      open={open}
      title="Replace current character?"
      closeLabel="Close replace dialog"
      onClose={saving ? ignoreClose : onCancel}
    >
      <p className="modal__lead">
        <strong>{name}</strong> has unsaved changes. Replacing it will discard
        those changes.
      </p>
      <p className="modal__note">
        Save this character first to keep the current draft.
      </p>
      <div>
        <button
          type="button"
          className="button button--secondary"
          onClick={() => void onSaveAndContinue()}
          disabled={saving}
        >
          {saving ? "Saving…" : "Save and continue"}
        </button>{" "}
        <button
          type="button"
          className="button"
          onClick={onReplaceWithoutSaving}
          disabled={saving}
        >
          Replace without saving
        </button>{" "}
        <button
          type="button"
          className="button"
          onClick={onCancel}
          disabled={saving}
        >
          Cancel
        </button>
      </div>
    </Modal>
  );
}
