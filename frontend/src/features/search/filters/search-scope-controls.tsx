/**
 * Search scope radios and character-mode indicator.
 *
 * Plan §6.2/§6.8. The control is controlled: the Search screen pairs it with
 * `useSearchScope` (or its own state) and passes the effective scope in. Native
 * radio inputs provide keyboard reachability and arrow-key navigation.
 *
 * Reset returns to the default Available scope. In preset mode Available and
 * Known are disabled because there is no character to evaluate, and All stays
 * checked.
 */

import { useId } from "react";

import type { CharacterDoc } from "../../../lib/types";
import {
  DEFAULT_SEARCH_SCOPE,
  SEARCH_SCOPES,
  SEARCH_SCOPE_DESCRIPTIONS,
  SEARCH_SCOPE_LABELS,
  resolveSearchScope,
  type SearchScope,
} from "./scope";
import "./filters.css";

export interface SearchScopeControlsProps {
  character: CharacterDoc | null;
  /** Requested scope. The component resolves preset-mode forcing itself. */
  scope: SearchScope;
  onChange: (scope: SearchScope) => void;
  /** Hook reset; defaults to changing the scope to Available. */
  onReset?: () => void;
  className?: string;
}

function joinClassNames(...values: Array<string | undefined>): string {
  return values.filter(Boolean).join(" ");
}

export function SearchScopeControls({
  character,
  scope,
  onChange,
  onReset,
  className,
}: SearchScopeControlsProps) {
  const groupName = useId();
  const headingId = useId();
  const noteId = useId();
  const effectiveScope = resolveSearchScope(scope, character);
  const hasCharacter = character !== null;
  const reset = onReset ?? (() => onChange(DEFAULT_SEARCH_SCOPE));

  return (
    <section
      className={joinClassNames("search-filters", className)}
      aria-labelledby={headingId}
      data-mode={hasCharacter ? "character" : "preset"}
    >
      <div className="search-filters__header">
        <fieldset
          className="search-filters__scope"
          aria-describedby={hasCharacter ? undefined : noteId}
        >
          <legend id={headingId} className="search-filters__legend">
            Search scope
          </legend>
          <div className="search-filters__options">
            {SEARCH_SCOPES.map((option) => {
              const disabled = !hasCharacter && option !== "all";
              const checked = option === effectiveScope;

              return (
                <label
                  key={option}
                  className="search-filters__option"
                  data-active={checked || undefined}
                  data-disabled={disabled || undefined}
                >
                  <input
                    type="radio"
                    name={groupName}
                    value={option}
                    checked={checked}
                    disabled={disabled}
                    onChange={() => onChange(option)}
                  />
                  <span className="search-filters__option-text">
                    <span className="search-filters__option-label">
                      {SEARCH_SCOPE_LABELS[option]}
                    </span>
                    <span className="search-filters__option-hint">
                      {SEARCH_SCOPE_DESCRIPTIONS[option]}
                    </span>
                  </span>
                </label>
              );
            })}
          </div>
        </fieldset>

        <div className="search-filters__mode">
          <p className="search-filters__mode-label">
            <span className="search-filters__mode-kicker">
              {hasCharacter ? "Character mode" : "Preset mode"}
            </span>
            {hasCharacter ? (
              <span className="search-filters__mode-detail">
                {character.name || "Unnamed character"}
              </span>
            ) : (
              <span className="search-filters__mode-detail">
                All categories are shown
              </span>
            )}
          </p>
          {hasCharacter ? (
            <button
              type="button"
              className="search-filters__reset"
              onClick={reset}
              disabled={effectiveScope === DEFAULT_SEARCH_SCOPE}
            >
              Reset to Available
            </button>
          ) : null}
        </div>
      </div>

      {hasCharacter ? null : (
        <p id={noteId} className="search-filters__note">
          Preset browsing always uses All. Create or import a character to
          filter by Available or Known.
        </p>
      )}
    </section>
  );
}
