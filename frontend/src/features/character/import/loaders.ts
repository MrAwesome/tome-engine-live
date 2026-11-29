/**
 * Default HTTP loaders for the import screen.
 *
 * The username listing lives on the existing player-characters proxy and is not
 * part of `lib/api.ts`; this module keeps that transport local to the feature.
 * The vault loader reuses the shared typed wrapper.
 */

import { API_BASE, getVault } from "../../../lib/api";
import type {
  PlayerCharactersLoader,
  PlayerCharactersResponse,
  VaultLoader,
} from "./types";

function errorMessage(payload: unknown, fallback: string): string {
  if (
    payload !== null &&
    typeof payload === "object" &&
    typeof (payload as { error?: unknown }).error === "string"
  ) {
    return (payload as { error: string }).error;
  }
  return fallback;
}

export const loadPlayerCharacters: PlayerCharactersLoader = async (
  username,
  limit,
) => {
  const trimmed = username.trim();
  const query = new URLSearchParams({ limit: String(limit) });
  let response: Response;
  try {
    response = await fetch(
      `${API_BASE}/players/${encodeURIComponent(trimmed)}/characters?${query.toString()}`,
      { headers: { Accept: "application/json" } },
    );
  } catch {
    throw new Error("Could not reach the character listing service.");
  }

  const text = await response.text();
  let payload: unknown = null;
  if (text) {
    try {
      payload = JSON.parse(text);
    } catch {
      payload = null;
    }
  }

  if (!response.ok) {
    throw new Error(
      errorMessage(
        payload,
        text || response.statusText || "Character listing failed.",
      ),
    );
  }

  return payload as PlayerCharactersResponse;
};

export const loadVaultCharacter: VaultLoader = (url) => getVault(url);
