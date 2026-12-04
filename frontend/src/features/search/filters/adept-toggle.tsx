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
  /** Short plain text such as “Not enough prodigy points.” */
  disabledReason: string | null;
  /** One plain sentence describing what the control does right now. */
  helpText: string;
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

const PRESET_HELP = "Shows preset descriptions with Adept's bonus talent levels.";
const LEARNED_HELP = "Adept is learned for this character.";
const LEARN_HELP = "Learn Adept to add its bonus talent levels to this character.";

export function AdeptToggle({
  adept,
  onChange,
  className,
  control,
}: AdeptToggleProps) {
  const inputId = useId();
  const labelId = useId();
  const hintId = useId();
  const reasonId = useId();

  const context = useContext(AdeptControlContext);
  const provided = control ?? context;
  const learned = provided ? provided.learned : adept;
  const disabled = provided?.disabled ?? false;
  const disabledReason = provided?.disabledReason ?? null;
  const helpText =
    provided?.helpText ?? (learned ? LEARNED_HELP : PRESET_HELP);

  const describedBy = disabledReason
    ? `${hintId} ${reasonId}`
    : hintId;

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
        aria-describedby={describedBy}
        onChange={(event) => onChange(event.currentTarget.checked)}
      />
      <span className="search-adept__text">
        <label id={labelId} className="search-adept__label" htmlFor={inputId}>
          Adept
        </label>
        <label id={hintId} className="search-adept__hint" htmlFor={inputId}>
          {helpText}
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

/** Default help strings, exported for the provider and copy tests. */
export {
  PRESET_HELP as ADEPT_PRESET_HELP,
  LEARN_HELP as ADEPT_LEARN_HELP,
  LEARNED_HELP as ADEPT_LEARNED_HELP,
};
