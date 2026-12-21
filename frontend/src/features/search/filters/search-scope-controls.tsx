/**
 * Search scope radios and character-mode indicator.
 *
 * Plan §6.2/§6.8. The control is controlled: the Search screen pairs it with
 * `useSearchScope` (or its own state) and passes the effective scope in. Native
 * radio inputs provide keyboard reachability and arrow-key navigation.
 *
 * In preset mode Available and Known are disabled because there is no character
 * to evaluate, and All stays checked.
 */

import { useId, type ReactNode } from "react";

import type { CharacterDoc } from "../../../lib/types";
import {
  SEARCH_SCOPES,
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
  /** Right-side action slot (Search passes the Adept toggle here). */
  action?: ReactNode;
  className?: string;
}

function joinClassNames(...values: Array<string | undefined>): string {
  return values.filter(Boolean).join(" ");
}

export function SearchScopeControls({
  character,
  scope,
  onChange,
  action,
  className,
}: SearchScopeControlsProps) {
  const groupName = useId();
  const effectiveScope = resolveSearchScope(scope, character);
  const hasCharacter = character !== null;

  return (
    <section
      className={joinClassNames("search-filters", className)}
      aria-label="Search scope"
      data-mode={hasCharacter ? "character" : "preset"}
    >
      <div className="search-filters__header">
        <fieldset className="search-filters__scope">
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
                  <span className="search-filters__option-label">
                    {SEARCH_SCOPE_LABELS[option]}
                  </span>
                </label>
              );
            })}
          </div>
        </fieldset>

        <div className="search-filters__actions">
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
          </div>
          {action ? (
            <div className="search-filters__action">{action}</div>
          ) : null}
        </div>
      </div>
    </section>
  );
}
