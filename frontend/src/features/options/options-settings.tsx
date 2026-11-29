/**
 * Options and settings controls (plan §6.8, task T2.11).
 *
 * `OptionsSettings` is controlled and persistence-free, so the T1.6 modal can
 * drop it into the existing dialog. `OptionsSettingsPanel` is the ready-made
 * wiring around `useBuilderSettings` for hosts that just want local settings.
 *
 * Saving never adds or removes controls: a status line is always present and
 * its reserved height keeps the form from jumping when a change is announced.
 */

import { useEffect, useId, useState } from "react";

import {
  SEARCH_SCOPES,
  SETTINGS_LIMITS,
  type BuilderSettings,
  type SearchScope,
  type SettingsStorage,
} from "../../lib/settings";
import { useBuilderSettings } from "./use-builder-settings";
import "./options.css";

const SEARCH_SCOPE_LABELS: Record<SearchScope, string> = {
  available: "Available",
  known: "Known",
  all: "All",
};

type StatusTone = "info" | "success" | "warning" | "error";

interface StatusMessage {
  tone: StatusTone;
  message: string;
}

const IDLE_STATUS: StatusMessage = {
  tone: "info",
  message: "Changes save automatically in this browser.",
};

export interface OptionsSettingsProps {
  settings: BuilderSettings;
  /** Merge one setting; the host decides when/how to persist. */
  onChange: (patch: Partial<BuilderSettings>) => void;
  /** Restore defaults. The host may also clear its stored settings entry. */
  onResetSettings: () => void;
  /**
   * Clears drafts, caches, and other local data owned by the app shell.
   * When omitted, only the settings reset action is shown.
   */
  onClearLocalData?: () => void | Promise<void>;
}

function NumberSetting({
  id,
  label,
  hint,
  unit,
  value,
  min,
  max,
  step,
  onCommit,
}: {
  id: string;
  label: string;
  hint: string;
  unit?: string;
  value: number;
  min: number;
  max: number;
  step: number;
  onCommit: (value: number) => void;
}) {
  const hintId = `${id}-hint`;
  const [draft, setDraft] = useState(() => String(value));

  useEffect(() => {
    setDraft(String(value));
  }, [value]);

  const commit = () => {
    const parsed = Number(draft);
    if (draft.trim() === "" || !Number.isFinite(parsed)) {
      setDraft(String(value));
      return;
    }

    const clamped = Math.min(max, Math.max(min, Math.round(parsed)));
    setDraft(String(clamped));
    if (clamped !== value) onCommit(clamped);
  };

  return (
    <div className="options__field">
      <label className="options__label" htmlFor={id}>
        {label}
      </label>
      <div className="options__control">
        <input
          id={id}
          className="options__input"
          type="number"
          inputMode="numeric"
          min={min}
          max={max}
          step={step}
          value={draft}
          aria-describedby={hintId}
          onChange={(event) => setDraft(event.currentTarget.value)}
          onBlur={commit}
          onKeyDown={(event) => {
            if (event.key === "Enter") {
              event.preventDefault();
              commit();
            }
          }}
        />
        {unit ? (
          <span className="options__unit" aria-hidden="true">
            {unit}
          </span>
        ) : null}
      </div>
      <p id={hintId} className="options__hint">
        {hint}
      </p>
    </div>
  );
}

function ToggleSetting({
  id,
  label,
  hint,
  checked,
  onChange,
}: {
  id: string;
  label: string;
  hint: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
}) {
  const hintId = `${id}-hint`;

  return (
    <div className="options__toggle">
      <input
        id={id}
        type="checkbox"
        checked={checked}
        aria-describedby={hintId}
        onChange={(event) => onChange(event.currentTarget.checked)}
      />
      <div className="options__toggle-copy">
        <label className="options__label" htmlFor={id}>
          {label}
        </label>
        <p id={hintId} className="options__hint">
          {hint}
        </p>
      </div>
    </div>
  );
}

export function OptionsSettings({
  settings,
  onChange,
  onResetSettings,
  onClearLocalData,
}: OptionsSettingsProps) {
  const baseId = useId();
  const headingId = `${baseId}-heading`;
  const dataHeadingId = `${baseId}-data-heading`;
  const privacyId = `${baseId}-privacy`;

  const [status, setStatus] = useState<StatusMessage>(IDLE_STATUS);
  const [confirmingClear, setConfirmingClear] = useState(false);
  const [clearing, setClearing] = useState(false);

  const change = (patch: Partial<BuilderSettings>) => {
    onChange(patch);
    setStatus({ tone: "success", message: "Saved in this browser." });
  };

  const reset = () => {
    onResetSettings();
    setConfirmingClear(false);
    setStatus({ tone: "success", message: "Settings reset to defaults." });
  };

  const clearLocalData = async () => {
    if (!onClearLocalData) return;

    if (!confirmingClear) {
      setConfirmingClear(true);
      setStatus({
        tone: "warning",
        message:
          "This removes settings, drafts, and cached descriptions from this browser. Confirm to continue.",
      });
      return;
    }

    setClearing(true);
    try {
      await onClearLocalData();
      onResetSettings();
      setStatus({ tone: "success", message: "Local data cleared." });
    } catch {
      setStatus({
        tone: "error",
        message: "Could not clear local data. Close other tabs and try again.",
      });
    } finally {
      setConfirmingClear(false);
      setClearing(false);
    }
  };

  return (
    <section className="options" aria-labelledby={headingId}>
      <h3 id={headingId} className="options__title">
        Builder settings
      </h3>
      <p className="options__lead">
        These choices are stored on this device and apply to every character.
      </p>

      <fieldset className="options__group">
        <legend className="options__group-title">Preview and search</legend>

        <NumberSetting
          id={`${baseId}-hover-delay`}
          label="Hover preview delay"
          hint="Milliseconds before a pointer preview appears. Keyboard focus and touch open the detail panel immediately."
          unit="ms"
          value={settings.hoverDelayMs}
          min={SETTINGS_LIMITS.hoverDelayMs.min}
          max={SETTINGS_LIMITS.hoverDelayMs.max}
          step={10}
          onCommit={(value) => change({ hoverDelayMs: value })}
        />

        <NumberSetting
          id={`${baseId}-group-threshold`}
          label="Grouping threshold"
          hint="Results stay grouped by category up to this many matches; a broader result set becomes one ranked list."
          value={settings.groupThreshold}
          min={SETTINGS_LIMITS.groupThreshold.min}
          max={SETTINGS_LIMITS.groupThreshold.max}
          step={1}
          onCommit={(value) => change({ groupThreshold: value })}
        />

        <NumberSetting
          id={`${baseId}-fuzzy-threshold`}
          label="Fuzzy typo limit"
          hint="Maximum typos accepted for longer queries (0–3). Short queries always allow fewer."
          value={settings.fuzzyThreshold}
          min={SETTINGS_LIMITS.fuzzyThreshold.min}
          max={SETTINGS_LIMITS.fuzzyThreshold.max}
          step={1}
          onCommit={(value) => change({ fuzzyThreshold: value })}
        />

        <ToggleSetting
          id={`${baseId}-fuzzy-ids`}
          label="Include talent IDs in fuzzy search"
          hint="Match internal IDs such as T_FLAME as well as display names."
          checked={settings.fuzzyIncludeIds}
          onChange={(checked) => change({ fuzzyIncludeIds: checked })}
        />

        <div className="options__field">
          <label className="options__label" htmlFor={`${baseId}-scope`}>
            Default search scope
          </label>
          <div className="options__control">
            <select
              id={`${baseId}-scope`}
              className="options__select"
              value={settings.defaultSearchScope}
              aria-describedby={`${baseId}-scope-hint`}
              onChange={(event) =>
                change({
                  defaultSearchScope: event.currentTarget.value as SearchScope,
                })
              }
            >
              {SEARCH_SCOPES.map((scope) => (
                <option key={scope} value={scope}>
                  {SEARCH_SCOPE_LABELS[scope]}
                </option>
              ))}
            </select>
          </div>
          <p id={`${baseId}-scope-hint`} className="options__hint">
            Used when a character is open: Available means learnable now, Known
            means already learned, All means the whole catalog. Browsing presets
            without a character always searches all talents.
          </p>
        </div>
      </fieldset>

      <fieldset className="options__group">
        <legend className="options__group-title">Advanced</legend>

        <ToggleSetting
          id={`${baseId}-hidden`}
          label="Show hidden and debug talents"
          hint="Reveals talents the catalog flags as not normally shown to players."
          checked={settings.showHiddenTalents}
          onChange={(checked) => change({ showHiddenTalents: checked })}
        />

        <ToggleSetting
          id={`${baseId}-cheat-levels`}
          label="Allow raw talent levels above 5"
          hint="Cheat: the tabletop-style rules cap raw talent levels at 5. Effective levels can still exceed 5 via mastery and bonuses."
          checked={settings.allowCheatLevels}
          onChange={(checked) => change({ allowCheatLevels: checked })}
        />

        <ToggleSetting
          id={`${baseId}-debug-panel`}
          label="Show debug and connection panel"
          hint="Shows API status, worker state, and request details for troubleshooting."
          checked={settings.showDebugPanel}
          onChange={(checked) => change({ showDebugPanel: checked })}
        />
      </fieldset>

      <section className="options__data" aria-labelledby={dataHeadingId}>
        <h4 id={dataHeadingId} className="options__group-title">
          Local data and privacy
        </h4>
        <p id={privacyId} className="options__privacy">
          Settings and character drafts stay in this browser&apos;s local
          storage. They are not uploaded. Talent descriptions are requested from
          the local builder service, and vault pages are only fetched when you
          open one. Clearing this browser&apos;s site data removes everything.
        </p>
        <div className="options__actions">
          <button
            type="button"
            className="options__action"
            onClick={reset}
            disabled={clearing}
          >
            Reset settings to defaults
          </button>
          {onClearLocalData ? (
            <button
              type="button"
              className="options__action"
              data-danger={confirmingClear || undefined}
              aria-describedby={privacyId}
              disabled={clearing}
              onClick={clearLocalData}
            >
              {clearing
                ? "Clearing…"
                : confirmingClear
                  ? "Confirm clear all local data"
                  : "Clear all local data"}
            </button>
          ) : null}
          {confirmingClear ? (
            <button
              type="button"
              className="options__action"
              disabled={clearing}
              onClick={() => {
                setConfirmingClear(false);
                setStatus(IDLE_STATUS);
              }}
            >
              Cancel
            </button>
          ) : null}
        </div>
      </section>

      <p className="options__status" role="status" data-tone={status.tone}>
        {status.message}
      </p>
    </section>
  );
}

export interface OptionsSettingsPanelProps {
  /** See `useBuilderSettings`; omitted means `window.localStorage`. */
  storage?: SettingsStorage | null;
  onClearLocalData?: () => void | Promise<void>;
}

/** Connected variant for the options modal. */
export function OptionsSettingsPanel({
  storage,
  onClearLocalData,
}: OptionsSettingsPanelProps) {
  const { settings, update, reset } = useBuilderSettings({ storage });

  return (
    <OptionsSettings
      settings={settings}
      onChange={update}
      onResetSettings={reset}
      onClearLocalData={onClearLocalData}
    />
  );
}
