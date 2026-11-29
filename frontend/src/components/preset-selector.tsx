/** Preset metadata shared by the header character dropdown. */

import type { PresetId } from "../lib/types";

export const PRESET_OPTIONS: ReadonlyArray<{ id: PresetId; label: string }> = [
  { id: "early", label: "Early" },
  { id: "mid", label: "Mid" },
  { id: "late", label: "Late" },
];

export function presetLabel(preset: PresetId): string {
  return PRESET_OPTIONS.find((option) => option.id === preset)?.label ?? preset;
}

/**
 * Compact preset context control.
 *
 * The character dropdown owns preset browsing, but the preset bundle still
 * needs a keyboard-reachable selector for cached bundle changes.
 */
export function PresetSelector({
  preset,
  adept,
  onPresetChange,
  onAdeptChange,
}: {
  preset: PresetId;
  adept: boolean;
  onPresetChange: (preset: PresetId) => void;
  onAdeptChange: (adept: boolean) => void;
}) {
  return (
    <div className="preset-selector" role="group" aria-label="Preset">
      <label className="preset-selector__label" htmlFor="preset-select">
        Preset
      </label>
      <select
        id="preset-select"
        className="preset-selector__select"
        value={preset}
        onChange={(event) => onPresetChange(event.currentTarget.value as PresetId)}
      >
        {PRESET_OPTIONS.map((option) => (
          <option key={option.id} value={option.id}>
            {option.label}
          </option>
        ))}
      </select>
      <label className="preset-selector__adept">
        <input
          type="checkbox"
          checked={adept}
          onChange={(event) => onAdeptChange(event.currentTarget.checked)}
        />
        <span>Adept</span>
      </label>
    </div>
  );
}
