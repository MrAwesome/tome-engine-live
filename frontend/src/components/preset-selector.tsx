/** Preset metadata shared by the header character dropdown. */

import type { PresetId } from "../lib/types";

export const PRESET_OPTIONS: ReadonlyArray<{ id: PresetId; label: string }> = [
  { id: "early", label: "Early Game" },
  { id: "mid", label: "Mid Game" },
  { id: "late", label: "Late Game" },
];

export function presetLabel(preset: PresetId): string {
  return PRESET_OPTIONS.find((option) => option.id === preset)?.label ?? preset;
}
