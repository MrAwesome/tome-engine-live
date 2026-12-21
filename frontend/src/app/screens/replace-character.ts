/**
 * Guard for actions that replace the open character document.
 *
 * Creating, importing, or opening another character while the current one has
 * unsaved changes must first ask for confirmation. The returned promise is the
 * screen-level contract: it resolves `false` when the prompt is cancelled and
 * `true` when the replacement may proceed. Import callers can await the same
 * value so a rejected replacement does not clear their preview.
 */

import { useCallback, useEffect, useRef, useState } from "react";

import type { CharacterDoc } from "../../lib/types";
import type { CharacterMode } from "../../features/character/state/store";

export interface ReplaceCharacterTarget {
  doc: CharacterDoc | null;
  dirty: boolean;
  mode: CharacterMode;
  /** The document id the pending action would load, when it is known. */
  targetId?: string | null;
}

export interface ReplaceCharacterPromptState {
  open: boolean;
  characterName: string;
}

export interface ReplaceCharacterPrompt extends ReplaceCharacterPromptState {
  /** Resolves true immediately when there is nothing unsaved to replace. */
  requestReplace(target: ReplaceCharacterTarget): Promise<boolean>;
  cancel(): void;
  confirm(): void;
}

interface PendingReplace {
  characterName: string;
  promise: Promise<boolean>;
  resolve(value: boolean): void;
}

/**
 * Only a dirty document outside preset mode has work to lose. Loading the
 * same saved document again is also not a replacement.
 */
export function shouldConfirmReplace(target: ReplaceCharacterTarget): boolean {
  return (
    target.doc !== null &&
    target.dirty &&
    target.mode !== "preset" &&
    (target.targetId == null || target.doc.id !== target.targetId)
  );
}

function displayName(target: ReplaceCharacterTarget): string {
  const name = target.doc?.name.trim();
  return name ? name : "Unnamed character";
}

export function useReplaceCharacterPrompt(): ReplaceCharacterPrompt {
  const [prompt, setPrompt] = useState<ReplaceCharacterPromptState>({
    open: false,
    characterName: "",
  });
  const pendingRef = useRef<PendingReplace | null>(null);
  const mountedRef = useRef(false);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      const pending = pendingRef.current;
      pendingRef.current = null;
      pending?.resolve(false);
    };
  }, []);

  const requestReplace = useCallback(
    (target: ReplaceCharacterTarget): Promise<boolean> => {
      if (!shouldConfirmReplace(target)) {
        return Promise.resolve(true);
      }

      const existing = pendingRef.current;
      if (existing) return existing.promise;

      let resolveValue!: (value: boolean) => void;
      const promise = new Promise<boolean>((resolve) => {
        resolveValue = resolve;
      });
      const pending: PendingReplace = {
        characterName: displayName(target),
        promise,
        resolve: resolveValue,
      };
      pendingRef.current = pending;
      setPrompt({ open: true, characterName: pending.characterName });
      return promise;
    },
    [],
  );

  const settle = useCallback((value: boolean): void => {
    const pending = pendingRef.current;
    if (!pending) return;

    pendingRef.current = null;
    if (mountedRef.current) {
      setPrompt((current) => ({ ...current, open: false }));
    }
    pending.resolve(value);
  }, []);

  const cancel = useCallback(() => settle(false), [settle]);
  const confirm = useCallback(() => settle(true), [settle]);

  return {
    ...prompt,
    requestReplace,
    cancel,
    confirm,
  };
}
