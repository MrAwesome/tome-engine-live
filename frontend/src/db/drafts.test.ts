import "fake-indexeddb/auto";

import { afterEach, beforeEach, describe, expect, it } from "vitest";

import type { CharacterDoc } from "../lib/types";
import { CharacterDatabase } from "./database";
import {
  clearAllDrafts,
  clearDraft,
  draftSummaryFromRecord,
  listDrafts,
  loadDraft,
  saveDraft,
} from "./drafts";

const CREATED_AT = "2026-11-29T12:00:00.000Z";

function makeDoc(
  id: string,
  name: string,
  updatedAt: string,
): CharacterDoc {
  return {
    schema: 1,
    id,
    name,
    origin: "preset",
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
    ops: [{ op: "set_level", level: 3 }],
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
  db = new CharacterDatabase(`tome-builder-test-drafts-${sequence++}`);
});

afterEach(async () => {
  db.close();
  await db.delete();
});

describe("character drafts", () => {
  it("loads the newest draft and lists newest first with schema versions", async () => {
    const older = makeDoc(
      "draft-older",
      "Older draft",
      "2026-11-29T12:05:00.000Z",
    );
    const newer = makeDoc(
      "draft-newer",
      "Newer draft",
      "2026-11-29T12:10:00.000Z",
    );

    await saveDraft(older, { database: db });
    await saveDraft(newer, { database: db });

    const latest = await loadDraft(undefined, { database: db });
    expect(latest?.schema).toBe(1);
    expect(latest?.id).toBe("draft-newer");
    expect(latest?.doc).toEqual(newer);

    const summaries = await listDrafts({ database: db });
    expect(summaries.map((row) => row.id)).toEqual([
      "draft-newer",
      "draft-older",
    ]);
    expect(summaries[0]).toEqual(
      draftSummaryFromRecord({
        schema: 1,
        id: "draft-newer",
        name: "Newer draft",
        createdAt: CREATED_AT,
        updatedAt: "2026-11-29T12:10:00.000Z",
        doc: newer,
      }),
    );
  });

  it("loads a specific UUID without falling back to another draft", async () => {
    const first = makeDoc("draft-a", "A", "2026-11-29T12:05:00.000Z");
    const second = makeDoc("draft-b", "B", "2026-11-29T12:10:00.000Z");
    await saveDraft(first, { database: db });
    await saveDraft(second, { database: db });

    expect((await loadDraft("draft-a", { database: db }))?.doc).toEqual(first);
    expect(await loadDraft("draft-missing", { database: db })).toBeNull();
  });

  it("clears one draft or all drafts", async () => {
    const first = makeDoc("draft-a", "A", "2026-11-29T12:05:00.000Z");
    const second = makeDoc("draft-b", "B", "2026-11-29T12:10:00.000Z");
    await saveDraft(first, { database: db });
    await saveDraft(second, { database: db });

    await clearDraft("draft-b", { database: db });
    expect(await loadDraft("draft-b", { database: db })).toBeNull();
    expect((await loadDraft(undefined, { database: db }))?.id).toBe("draft-a");

    await clearAllDrafts({ database: db });
    expect(await listDrafts({ database: db })).toEqual([]);
  });

  it("rejects drafts written under an unsupported schema", async () => {
    const future = { ...makeDoc("future", "Future", CREATED_AT), schema: 2 };
    await expect(
      saveDraft(future as unknown as CharacterDoc, { database: db }),
    ).rejects.toThrow("unsupported character schema: 2");
  });
});
