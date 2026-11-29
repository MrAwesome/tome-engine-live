/**
 * Options dialog behind the gear button.
 *
 * The shell owns settings state; this modal is a thin host so opening and
 * closing it never resets values.
 */

import { OptionsSettings } from "../features/options";
import type { BuilderSettings } from "../lib/settings";
import { Modal } from "./modal";

export function OptionsModal({
  open,
  onClose,
  settings,
  onSettingsChange,
  onResetSettings,
}: {
  open: boolean;
  onClose: () => void;
  settings?: BuilderSettings;
  onSettingsChange?: (patch: Partial<BuilderSettings>) => void;
  onResetSettings?: () => void;
}) {
  return (
    <Modal open={open} title="Options" closeLabel="Close options" onClose={onClose}>
      <p className="modal__lead">
        Preset and Adept live in the header so preset mode stays usable without a
        character.
      </p>
      {settings && onSettingsChange && onResetSettings ? (
        <OptionsSettings
          settings={settings}
          onChange={onSettingsChange}
          onResetSettings={onResetSettings}
        />
      ) : (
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
      )}
    </Modal>
  );
}
