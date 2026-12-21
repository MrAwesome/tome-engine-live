/**
 * Pointer and viewport media-query helpers for the Talents tab.
 *
 * Contract: `docs/builder-contract.md` §Category advanced controls. Coarse
 * pointers (touch) select a tile and add through an explicit badge or the
 * detail level control; fine pointers keep left-click add / right-click remove.
 */

import { useEffect, useState } from "react";

export const HOVER_QUERY = "(hover: hover)";
export const HOVER_NONE_QUERY = "(hover: none)";
export const COARSE_QUERY = "(pointer: coarse)";
export const COMPACT_QUERY = "(max-width: 760px)";

function mediaMatches(query: string): boolean {
  if (typeof window === "undefined") return false;
  if (typeof window.matchMedia !== "function") return false;
  return window.matchMedia(query).matches;
}

/** Right-click removal is a fine-pointer affordance only. */
export function hoverPointerMatches(): boolean {
  return mediaMatches(HOVER_QUERY);
}

/** Touch devices report either no hover or a coarse primary pointer. */
export function coarsePointerMatches(): boolean {
  return mediaMatches(HOVER_NONE_QUERY) || mediaMatches(COARSE_QUERY);
}

/** Matches the existing 760px compact breakpoint in `talents.css`. */
export function compactViewportMatches(): boolean {
  return mediaMatches(COMPACT_QUERY);
}

/** Reactive media query. Returns `false` when `matchMedia` is unavailable. */
export function useMediaQuery(query: string): boolean {
  const [matches, setMatches] = useState(() => mediaMatches(query));

  useEffect(() => {
    if (typeof window === "undefined") return undefined;
    if (typeof window.matchMedia !== "function") return undefined;

    const media = window.matchMedia(query);
    setMatches(media.matches);

    const onChange = (event: MediaQueryListEvent) => setMatches(event.matches);
    if (typeof media.addEventListener === "function") {
      media.addEventListener("change", onChange);
      return () => media.removeEventListener("change", onChange);
    }

    return undefined;
  }, [query]);

  return matches;
}

export function useCoarsePointer(): boolean {
  const noHover = useMediaQuery(HOVER_NONE_QUERY);
  const coarse = useMediaQuery(COARSE_QUERY);
  return noHover || coarse;
}

export function useCompactViewport(): boolean {
  return useMediaQuery(COMPACT_QUERY);
}
