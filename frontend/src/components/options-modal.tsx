/**
 * Options dialog behind the gear button. Static placeholder for T1.6; later
 * cards add real settings here.
 */

import { Modal } from "./modal";

export function OptionsModal({
  open,
  onClose,
}: {
  open: boolean;
  onClose: () => void;
}) {
  return (
    <Modal open={open} title="Options" closeLabel="Close options" onClose={onClose}>
      <p className="modal__lead">
        Preset and Adept live in the header so preset mode stays usable without a
        character.
      </p>
      <section className="modal__section" aria-labelledby="options-shortcuts">
        <h3 id="options-shortcuts" className="modal__section-title">
          Keyboard
        </h3>
        <dl className="shortcut-list">
          <div className="shortcut-list__row">
            <dt>
              <kbd>/</kbd>
            </dt>
            <dd>Focus search</dd>
          </div>
          <div className="shortcut-list__row">
            <dt>
              <kbd>Esc</kbd>
            </dt>
            <dd>Close this dialog or the active panel</dd>
          </div>
          <div className="shortcut-list__row">
            <dt>
              <kbd>Tab</kbd>
            </dt>
            <dd>Move between controls</dd>
          </div>
        </dl>
      </section>
      <p className="modal__note">
        More options will appear here as the builder grows.
      </p>
    </Modal>
  );
}
