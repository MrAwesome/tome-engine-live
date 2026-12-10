import "fake-indexeddb/auto";

import { afterEach, beforeEach, describe, expect, it } from "vitest";

import type { CharacterDoc } from "../lib/types";
import {
  characterSummaryFromRecord,
  deleteCharacter,
  duplicateCharacter,
  listCharacters,
  loadCharacter,
  renameCharacter,
  saveCharacter,
} from "./characters";
import { CharacterDatabase } from "./database";
import { loadDraft, saveDraft } from "./drafts";

const CREATED_AT = "2026-11-29T12:00:00.000Z";

function makeDoc(
  id: string,
  name: string,
  updatedAt: string,
  ops: CharacterDoc["ops"] = [],
): CharacterDoc {
  return {
    schema: 1,
    id,
    name,
    origin: "new",
    identity: {
      race: "Cornac",
      subrace: "Cornac",
      class: "Adventurer",
      subclass: "Adventurer",
      sex: "Female",
    },
    campaign: {
      world: "Maj'Eyal",
      difficulty: "Insane",
      permadeath: "Roguelike",
    },
    level: 1,
    base: {
      stats: {},
      inc_stats: {},
      talents: {},
      talents_types: {},
      permanent_items: [],
    },
    ops,
    overrides: { derived: {}, effective_levels: {}, mastery: {} },
    pools: { mode: "computed", manual: {} },
    toggles: {
      adept: false,
      adept_passive_fix: true,
      antimagic: false,
      antimagic_adept: false,
      christmas: false,
      writhing_ring: false,
      heart: "none",
      elixir_focus: false,
      elixir_foundations: false,
      elixir_brawn: false,
      elixir_stoneskin: false,
      elixir_fox: false,
      elixir_avoidance: false,
      elixir_precision: false,
      elixir_mysticism: false,
      elixir_savior: false,
      elixir_mastery: false,
      elixir_explosive_force: false,
      elixir_serendipity: false,
    },
    meta: {
      createdAt: CREATED_AT,
      updatedAt,
      engineVersion: "1.7.6",
      dlcs: [],
    },
  };
}

let sequence = 0;
let db: CharacterDatabase;

beforeEach(() => {
  db = new CharacterDatabase(`tome-builder-test-characters-${sequence++}`);
});

afterEach(async () => {
  db.close();
  await db.delete();
});

describe("saved characters", () => {
  it("saves, lists newest first, loads, and deletes by UUID", async () => {
    const older = makeDoc("uuid-older", "Older", "2026-11-29T12:05:00.000Z", [
      { op: "set_level", level: 5 },
    ]);
    const newer = makeDoc("uuid-newer", "Newer", "2026-11-29T12:10:00.000Z");

    await saveCharacter(older, { database: db });
    await saveCharacter(newer, { database: db });

    const summaries = await listCharacters({ database: db });
    expect(summaries.map((row) => row.id)).toEqual([
      "uuid-newer",
      "uuid-older",
    ]);
    expect(summaries[1]).toEqual(
      characterSummaryFromRecord({
        schema: 1,
        id: "uuid-older",
        name: "Older",
        origin: "new",
        level: 1,
        createdAt: CREATED_AT,
        updatedAt: "2026-11-29T12:05:00.000Z",
        engineVersion: "1.7.6",
        doc: older,
      }),
    );

    const loaded = await loadCharacter("uuid-older", { database: db });
    expect(loaded?.schema).toBe(1);
    expect(loaded?.doc).toEqual(older);

    await deleteCharacter("uuid-older", { database: db });
    expect(await loadCharacter("uuid-older", { database: db })).toBeNull();
    expect((await listCharacters({ database: db })).map((row) => row.id)).toEqual([
      "uuid-newer",
    ]);
  });

  it("projects a vault URL into the summary without changing the schema", async () => {
    const vaultUrl = "https://te4.org/characters/369201/tome/example";
    const imported: CharacterDoc = {
      ...makeDoc("uuid-vault", "Vault Hero", "2026-11-29T12:15:00.000Z"),
      origin: "vault",
      vault: {
        url: vaultUrl,
        raw_label: "Vault Hero",
        game_version: "1.7.6",
        addons: [],
        imported_at: "2026-11-29T12:15:00.000Z",
      },
    };

    await saveCharacter(imported, { database: db });

    const [summary] = await listCharacters({ database: db });
    expect(summary).toMatchObject({
      id: "uuid-vault",
      origin: "vault",
      schema: 1,
      vaultUrl,
    });
    expect(await loadCharacter("uuid-vault", { database: db })).toMatchObject({
      schema: 1,
      doc: imported,
    });
  });

  it("omits vaultUrl for saved characters without a vault source", async () => {
    await saveCharacter(
      makeDoc("uuid-created", "Created", "2026-11-29T12:20:00.000Z"),
      { database: db },
    );

    const [summary] = await listCharacters({ database: db });
    expect(summary).not.toHaveProperty("vaultUrl");
  });

  it("clears the matching draft when an explicit save wins", async () => {
    const doc = makeDoc("uuid-saved", "Saved", "2026-11-29T12:05:00.000Z");
    await saveDraft(doc, { database: db });

    await saveCharacter(doc, { database: db });

    expect(await loadDraft(doc.id, { database: db })).toBeNull();
    expect(await loadDraft(undefined, { database: db })).toBeNull();
  });

  it("deletes the matching draft with its saved character", async () => {
    const doc = makeDoc("uuid-delete", "Delete", "2026-11-29T12:05:00.000Z");
    await saveCharacter(doc, { database: db });
    await saveDraft(doc, { database: db });

    await deleteCharacter(doc.id, { database: db });

    expect(await loadDraft(doc.id, { database: db })).toBeNull();
  });

  it("duplicates under a new UUID while preserving the document body", async () => {
    const source = makeDoc(
      "uuid-source",
      "Original",
      "2026-11-29T12:05:00.000Z",
      [
        { op: "set_level", level: 7 },
        { op: "toggle", name: "christmas", value: true },
      ],
    );
    await saveCharacter(source, { database: db });

    const copy = await duplicateCharacter("uuid-source", {
      database: db,
      id: "uuid-copy",
      name: "Original copy",
      now: "2026-11-29T12:30:00.000Z",
    });

    expect(copy.id).toBe("uuid-copy");
    expect(copy.name).toBe("Original copy");
    expect(copy.createdAt).toBe("2026-11-29T12:30:00.000Z");
    expect(copy.updatedAt).toBe("2026-11-29T12:30:00.000Z");
    expect(copy.doc.ops).toEqual(source.ops);
    expect(copy.doc.meta.createdAt).toBe("2026-11-29T12:30:00.000Z");

    expect((await loadCharacter("uuid-source", { database: db }))?.doc).toEqual(
      source,
    );
    expect((await listCharacters({ database: db })).map((row) => row.id)).toEqual([
      "uuid-copy",
      "uuid-source",
    ]);
  });

  it("throws when duplicating a missing character", async () => {
    await expect(
      duplicateCharacter("uuid-missing", { database: db }),
    ).rejects.toThrow("character not found: uuid-missing");
  });

  it("renames the document, listing summary, and updatedAt", async () => {
    const source = makeDoc(
      "uuid-rename",
      "Before",
      "2026-11-29T12:05:00.000Z",
      [{ op: "set_level", level: 9 }],
    );
    await saveCharacter(source, { database: db });

    const renamed = await renameCharacter("uuid-rename", "  After  ", {
      database: db,
      now: "2026-11-29T12:45:00.000Z",
    });

    expect(renamed.name).toBe("After");
    expect(renamed.updatedAt).toBe("2026-11-29T12:45:00.000Z");

    const loaded = await loadCharacter("uuid-rename", { database: db });
    expect(loaded?.name).toBe("After");
    expect(loaded?.doc.name).toBe("After");
    expect(loaded?.doc.meta.updatedAt).toBe("2026-11-29T12:45:00.000Z");
    expect(loaded?.doc.meta.createdAt).toBe(CREATED_AT);
    expect(loaded?.doc.ops).toEqual(source.ops);

    const [summaryRow] = await listCharacters({ database: db });
    expect(summaryRow).toMatchObject({
      id: "uuid-rename",
      name: "After",
      updatedAt: "2026-11-29T12:45:00.000Z",
    });
  });

  it("rejects blank and duplicate names without persisting a rename", async () => {
    await saveCharacter(
      makeDoc("uuid-alpha", "Alpha", "2026-11-29T12:05:00.000Z"),
      { database: db },
    );
    await saveCharacter(
      makeDoc("uuid-beta", "Beta", "2026-11-29T12:10:00.000Z"),
      { database: db },
    );

    await expect(
      renameCharacter("uuid-beta", "   ", { database: db }),
    ).rejects.toThrow("Character name cannot be empty.");
    await expect(
      renameCharacter("uuid-beta", "alpha", { database: db }),
    ).rejects.toThrow('A character named "alpha" already exists.');

    const loaded = await loadCharacter("uuid-beta", { database: db });
    expect(loaded?.name).toBe("Beta");
    expect(loaded?.doc.name).toBe("Beta");
    expect(loaded?.doc.meta.updatedAt).toBe("2026-11-29T12:10:00.000Z");
  });
});
