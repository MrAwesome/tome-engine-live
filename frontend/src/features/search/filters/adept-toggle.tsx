/**
 * Adept preset toggle for the Search screen (T5.3).
 *
 * The Search screen owns the builder-state binding; this control stays
 * presentational so it can be tested and reused. Checking it swaps the cached
 * preset bundles for their `-adept` variants, which is why the hint sits next
 * to the label rather than behind the chip dropdown.
 */

import { useId } from "react";

import "./filters.css";

export interface AdeptToggleProps {
  adept: boolean;
  onChange: (adept: boolean) => void;
  className?: string;
}

function joinClassNames(...values: Array<string | undefined>): string {
  return values.filter(Boolean).join(" ");
}

export function AdeptToggle({ adept, onChange, className }: AdeptToggleProps) {
  const inputId = useId();
  const labelId = useId();
  const hintId = useId();

  return (
    <section
      className={joinClassNames("search-adept", className)}
      data-active={adept || undefined}
    >
      <input
        id={inputId}
        className="search-adept__input"
        type="checkbox"
        checked={adept}
        aria-labelledby={labelId}
        aria-describedby={hintId}
        onChange={(event) => onChange(event.currentTarget.checked)}
      />
      <span className="search-adept__text">
        <label id={labelId} className="search-adept__label" htmlFor={inputId}>
          Adept
        </label>
        <label id={hintId} className="search-adept__hint" htmlFor={inputId}>
          Swaps the cached preset bundle to include Adept&apos;s bonus talent
          levels.
        </label>
      </span>
    </section>
  );
}
