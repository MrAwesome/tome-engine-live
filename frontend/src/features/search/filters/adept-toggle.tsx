/**
 * Adept control for the Search screen.
 *
 * The control always reads “Adept”. With no character it switches the preset
 * context between the normal and `-adept` bundles. With a character it follows
 * the document's real `T_ADEPT` state, which the provider supplies through
 * `AdeptControlProvider`. The component stays presentational: explicit props
 * win, so tests and other screens can render it without the provider.
 */

import {
  createContext,
  useContext,
  useId,
  type ReactNode,
} from "react";

import "./filters.css";

export interface AdeptControlState {
  /** A CharacterDoc is loaded; the control edits the document, not a preset. */
  hasCharacter: boolean;
  /** Derived from the document / snapshot, not from the preset flag. */
  learned: boolean;
  disabled: boolean;
  /** Short plain text such as “Adept comes from the Writhing Ring.” */
  disabledReason: string | null;
}

const AdeptControlContext = createContext<AdeptControlState | null>(null);

export interface AdeptControlProviderProps {
  value: AdeptControlState;
  children: ReactNode;
}

export function AdeptControlProvider({
  value,
  children,
}: AdeptControlProviderProps) {
  return (
    <AdeptControlContext.Provider value={value}>
      {children}
    </AdeptControlContext.Provider>
  );
}

/** Current Adept control state, or null when rendered outside the provider. */
export function useAdeptControl(): AdeptControlState | null {
  return useContext(AdeptControlContext);
}

export interface AdeptToggleProps {
  adept: boolean;
  onChange: (adept: boolean) => void;
  className?: string;
  /** Explicit state; defaults to the value from `AdeptControlProvider`. */
  control?: AdeptControlState;
}

function joinClassNames(...values: Array<string | undefined>): string {
  return values.filter(Boolean).join(" ");
}

export function AdeptToggle({
  adept,
  onChange,
  className,
  control,
}: AdeptToggleProps) {
  const inputId = useId();
  const labelId = useId();
  const reasonId = useId();

  const context = useContext(AdeptControlContext);
  const provided = control ?? context;
  const learned = provided ? provided.learned : adept;
  const disabled = provided?.disabled ?? false;
  const disabledReason = provided?.disabledReason ?? null;

  return (
    <section
      className={joinClassNames("search-adept", className)}
      data-active={learned || undefined}
      data-disabled={disabled || undefined}
    >
      <input
        id={inputId}
        className="search-adept__input"
        type="checkbox"
        checked={learned}
        disabled={disabled}
        aria-labelledby={labelId}
        aria-describedby={disabledReason ? reasonId : undefined}
        onChange={(event) => onChange(event.currentTarget.checked)}
      />
      <span className="search-adept__text">
        <label id={labelId} className="search-adept__label" htmlFor={inputId}>
          Adept
        </label>
        {disabledReason ? (
          <span id={reasonId} className="search-adept__reason" role="status">
            {disabledReason}
          </span>
        ) : null}
      </span>
    </section>
  );
}
