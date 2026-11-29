/**
 * React binding for the remembered search scope.
 *
 * The scope control is presentational; this hook owns the remembered choice so
 * the Search screen can read one effective value. Preset mode is forced to
 * `all` without overwriting the last character-mode choice, so creating or
 * importing a character restores that choice.
 */

import { useCallback, useEffect, useRef, useState } from "react";

import type { CharacterDoc } from "../../../lib/types";
import {
  DEFAULT_SEARCH_SCOPE,
  PRESET_SEARCH_SCOPE,
  resolveSearchScope,
  type SearchScope,
} from "./scope";
import {
  getBrowserStorage,
  readRememberedScope,
  rememberScope,
  type ScopeStorage,
} from "./storage";

export interface UseSearchScopeOptions {
  /** Fallback when no remembered value exists. Defaults to Available. */
  defaultScope?: SearchScope;
  /** Injectable storage; pass `null` to keep the choice in memory only. */
  storage?: ScopeStorage | null;
}

export interface SearchScopeController {
  /** Effective value; always All while `character` is null. */
  scope: SearchScope;
  /** Last requested value; useful for debugging/tests. */
  requested: SearchScope;
  setScope(next: SearchScope): void;
  reset(): void;
}

export function useSearchScope(
  character: CharacterDoc | null,
  options: UseSearchScopeOptions = {},
): SearchScopeController {
  const { defaultScope = DEFAULT_SEARCH_SCOPE, storage: storageOption } =
    options;
  const storage =
    storageOption === undefined ? getBrowserStorage() : storageOption;
  const rememberedRef = useRef<SearchScope>(
    readRememberedScope(storage, defaultScope),
  );
  const [requested, setRequested] = useState<SearchScope>(
    rememberedRef.current,
  );
  const hadCharacter = useRef(character !== null);

  useEffect(() => {
    const hasCharacter = character !== null;
    if (hasCharacter && !hadCharacter.current) {
      setRequested(rememberedRef.current);
    }
    hadCharacter.current = hasCharacter;
  }, [character]);

  const setScope = useCallback(
    (next: SearchScope) => {
      if (character === null) {
        setRequested(PRESET_SEARCH_SCOPE);
        return;
      }

      setRequested(next);
      rememberedRef.current = next;
      rememberScope(next, storage);
    },
    [character, storage],
  );

  const reset = useCallback(() => {
    if (character === null) {
      setRequested(PRESET_SEARCH_SCOPE);
      return;
    }

    setRequested(DEFAULT_SEARCH_SCOPE);
    rememberedRef.current = DEFAULT_SEARCH_SCOPE;
    rememberScope(DEFAULT_SEARCH_SCOPE, storage);
  }, [character, storage]);

  return {
    scope: resolveSearchScope(requested, character),
    requested,
    setScope,
    reset,
  };
}
