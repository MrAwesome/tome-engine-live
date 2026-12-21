/**
 * IndexedDB schema for saved characters and autosaved drafts.
 *
 * Contract: `docs/builder-contract.md` §CharacterDoc. Every stored row carries
 * the document schema version so a future migration can reject or upgrade old
 * data without guessing from the shape of `doc`.
 */

import Dexie, { type Table } from "dexie";

import type { CharacterDoc } from "../lib/types";

export const CHARACTER_DB_NAME = "tome-builder";
export const CHARACTER_DB_VERSION = 1;
export const CHARACTER_DOC_SCHEMA = 1;

/** Saved characters, keyed by the `CharacterDoc.id` UUID. */
export interface CharacterRecord {
  /** Stored copy of `CharacterDoc.schema`; used for migrations. */
  schema: number;
  id: string;
  name: string;
  origin: CharacterDoc["origin"];
  level: number;
  createdAt: string;
  updatedAt: string;
  engineVersion: string;
  doc: CharacterDoc;
}

/** A single autosaved draft, keyed by the `CharacterDoc.id` UUID. */
export interface DraftRecord {
  schema: number;
  id: string;
  name: string;
  createdAt: string;
  updatedAt: string;
  doc: CharacterDoc;
}

export interface DatabaseMetaRecord {
  key: string;
  value: string;
}

/**
 * Minimal view used by the listing UI. The full document is loaded only when a
 * row is opened.
 */
export interface CharacterSummary {
  id: string;
  name: string;
  origin: CharacterDoc["origin"];
  level: number;
  schema: number;
  createdAt: string;
  updatedAt: string;
  /** Canonical vault URL for imported rows; display-only projection. */
  vaultUrl?: string;
  /** Stored identity for the shared header avatar; display-only projection. */
  identity?: CharacterDoc["identity"];
  /** Ordered vault doll layers; display-only projection. */
  iconLayers?: string[];
}

export interface DraftSummary {
  id: string;
  name: string;
  schema: number;
  createdAt: string;
  updatedAt: string;
}

export class CharacterDatabase extends Dexie {
  characters!: Table<CharacterRecord, string>;
  drafts!: Table<DraftRecord, string>;
  meta!: Table<DatabaseMetaRecord, string>;

  constructor(name: string = CHARACTER_DB_NAME) {
    super(name);
    this.version(CHARACTER_DB_VERSION).stores({
      characters: "id, name, origin, updatedAt, createdAt",
      drafts: "id, updatedAt",
      meta: "key",
    });
  }
}

let singleton: CharacterDatabase | null = null;

/**
 * Default database for the app.
 *
 * The instance is created lazily so tests can install `fake-indexeddb` before
 * Dexie captures its IndexedDB globals.
 */
export function getCharacterDatabase(): CharacterDatabase {
  singleton ??= new CharacterDatabase();
  return singleton;
}

/** Throws when stored data predates/postdates the supported document schema. */
export function assertSupportedSchema(schema: number): void {
  if (schema !== CHARACTER_DOC_SCHEMA) {
    throw new Error(`unsupported character schema: ${String(schema)}`);
  }
}

/** UUID for explicit saves and duplicates; callers may inject one in tests. */
export function newUuid(): string {
  const cryptoApi = globalThis.crypto;
  if (cryptoApi && typeof cryptoApi.randomUUID === "function") {
    return cryptoApi.randomUUID();
  }
  return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (char) => {
    const random = Math.floor(Math.random() * 16);
    const value = char === "x" ? random : (random & 0x3) | 0x8;
    return value.toString(16);
  });
}
