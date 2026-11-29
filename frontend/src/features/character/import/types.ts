/**
 * Import flow types.
 *
 * Contract: `docs/builder-contract.md` §Vault additions and the existing
 * `GET /players/{username}/characters` listing (documented in
 * `docs/player-characters-api.md`). The component consumes injected loaders so
 * tests and the app shell can supply the fixture or proxy implementation.
 */

import type { VaultResponse } from "../../../lib/api";
import type { CharacterDoc } from "../../../lib/types";

/** One row from `GET /players/{username}/characters`. */
export interface PlayerCharacter {
  character_name: string;
  game: string;
  last_updated: string;
  character_vault_link: string;
  is_dead: boolean;
  is_winner: boolean;
  /** Added by the builder proxy when te4.org exposes the parsed fields. */
  name?: string;
  level?: number;
  race?: string;
  class?: string;
  /**
   * Ordered local doll layers when a listing source can supply the same
   * `icon_layers` payload as `/vault` (T4.10). Absent on the proxy listing.
   */
  icon_layers?: string[];
}

export interface PlayerCharactersResponse {
  username: string;
  user_id: string;
  count: number;
  characters: PlayerCharacter[];
}

/**
 * `/vault` responses carry the T4.10 ordered doll stack at the top level. The
 * shared `VaultResponse` predates that field, so the feature widens it locally
 * instead of editing `lib/api.ts`.
 */
export type VaultResponseWithLayers = VaultResponse & {
  icon_layers?: string[];
};

/**
 * The listing endpoint has `limit` but no offset; load-more grows the limit and
 * replaces the array. The loader owns any paging differences in the proxy.
 */
export type PlayerCharactersLoader = (
  username: string,
  limit: number,
) => Promise<PlayerCharactersResponse>;

export type VaultLoader = (url: string) => Promise<VaultResponseWithLayers>;

export type ImportSource =
  | { kind: "vault"; url: string }
  | {
      kind: "player";
      vaultUrl: string;
      character: PlayerCharacter;
    };

export type ImportHandler = (
  doc: CharacterDoc,
  source: ImportSource,
) => void | Promise<void>;
