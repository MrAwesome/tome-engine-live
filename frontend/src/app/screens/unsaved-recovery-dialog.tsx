/**
 * Next-load recovery for a localStorage backup written on unload.
 *
 * This dialog is not shown under the browser's native `beforeunload` prompt.
 * That prompt is owned by the browser; this one appears only after the app has
 * loaded again and found a valid snapshot.
 */

import { Modal } from "../../components/modal";

export interface UnsavedRecoveryDialogProps {
  open: boolean;
  characterName: string;
  onRecover: () => void;
  onDiscard: () => void;
}

export function UnsavedRecoveryDialog({
  open,
  characterName,
  onRecover,
  onDiscard,
}: UnsavedRecoveryDialogProps) {
  const name = characterName.trim() || "this character";

  return (
    <Modal
      open={open}
      title={`Unsaved changes for ${name}`}
      closeLabel="Discard unsaved changes"
      onClose={onDiscard}
    >
      <p className="modal__lead">
        <strong>{name}</strong> had unsaved changes when this page last closed.
      </p>
      <p className="modal__note">
        Recover the browser backup, or discard it and keep the saved version.
      </p>
      <div>
        <button type="button" className="button" onClick={onRecover}>
          Recover unsaved changes
        </button>{" "}
        <button
          type="button"
          className="button button--secondary"
          onClick={onDiscard}
        >
          Discard
        </button>
      </div>
    </Modal>
  );
}
