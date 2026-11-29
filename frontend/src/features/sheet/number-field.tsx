/**
 * Numeric input with a commit-on-blur/Enter contract.
 *
 * Sheet values are document ops, not local text: typing must not append an op on
 * every keystroke. The draft is local until blur or Enter, and Escape restores
 * the current authoritative value. Soft caps stay warnings; hard bounds
 * (`min`/`max`) are enforced only at commit time.
 */

import {
  useEffect,
  useId,
  useState,
  type KeyboardEvent as ReactKeyboardEvent,
  type ReactNode,
} from "react";

import { formatSheetNumber, parseNumberInput } from "./helpers";

export interface NumberFieldProps {
  label: string;
  value: number;
  onCommit: (value: number) => void;
  min?: number;
  max?: number;
  step?: number | "any";
  integer?: boolean;
  suffix?: string;
  disabled?: boolean;
  overridden?: boolean;
  computedValue?: number;
  hint?: ReactNode;
  onReset?: () => void;
  resetLabel?: string;
  className?: string;
}

export function NumberField({
  label,
  value,
  onCommit,
  min,
  max,
  step = "any",
  integer = false,
  suffix,
  disabled = false,
  overridden = false,
  computedValue,
  hint,
  onReset,
  resetLabel,
  className,
}: NumberFieldProps) {
  const inputId = useId();
  const descriptionId = useId();
  const [draft, setDraft] = useState(() => formatSheetNumber(value));

  useEffect(() => {
    setDraft(formatSheetNumber(value));
  }, [value]);

  const labelText = suffix ? `${label} (${suffix})` : label;
  const hasDescription =
    Boolean(hint) || (overridden && computedValue !== undefined);

  function commit(): void {
    const parsed = parseNumberInput(draft);
    if (parsed === null) {
      setDraft(formatSheetNumber(value));
      return;
    }

    let next = integer ? Math.round(parsed) : parsed;
    if (min !== undefined) next = Math.max(min, next);
    if (max !== undefined) next = Math.min(max, next);

    setDraft(formatSheetNumber(next));
    if (next !== value) onCommit(next);
  }

  function handleKeyDown(event: ReactKeyboardEvent<HTMLInputElement>): void {
    if (event.key === "Enter") {
      event.preventDefault();
      commit();
    } else if (event.key === "Escape") {
      event.preventDefault();
      setDraft(formatSheetNumber(value));
    }
  }

  return (
    <div
      className={[
        "sheet-number",
        overridden ? "sheet-number--overridden" : "",
        className ?? "",
      ]
        .filter(Boolean)
        .join(" ")}
      data-overridden={overridden || undefined}
    >
      <label className="sheet-number__label" htmlFor={inputId}>
        {labelText}
      </label>
      <div className="sheet-number__controls">
        <input
          id={inputId}
          className="sheet-number__input"
          type="number"
          inputMode={integer ? "numeric" : "decimal"}
          value={draft}
          min={min}
          max={max}
          step={step}
          disabled={disabled}
          aria-describedby={hasDescription ? descriptionId : undefined}
          onChange={(event) => setDraft(event.target.value)}
          onBlur={commit}
          onKeyDown={handleKeyDown}
        />
        {suffix ? (
          <span className="sheet-number__suffix" aria-hidden="true">
            {suffix}
          </span>
        ) : null}
        {overridden ? (
          <span className="sheet-number__badge">Override</span>
        ) : null}
        {overridden && onReset ? (
          <button
            type="button"
            className="sheet-number__reset"
            aria-label={resetLabel ?? `Reset ${label}`}
            onClick={onReset}
          >
            Reset
          </button>
        ) : null}
      </div>
      {hasDescription ? (
        <p id={descriptionId} className="sheet-number__hint">
          {overridden && computedValue !== undefined
            ? `Computed value ${formatSheetNumber(computedValue)}. `
            : null}
          {hint}
        </p>
      ) : null}
    </div>
  );
}
