import { describe, expect, it, vi } from "vitest";

import catalogJson from "../../../../fixtures/catalog.json";
import type { Catalog, CharacterDoc, RandomCharacter } from "../../../lib/types";
import type {
  CreateCharacterInput,
  MaterialisePresetInput,
} from "../state";
import {
  buildCreateRequest,
  buildDescriptorBase,
  classEntries,
  classGroups,
  createFormState,
  findClassEntry,
  findRaceEntry,
  formIdentity,
  materialiseCreateRequest,
  raceEntries,
  raceGroups,
  setClassEntry,
  setRaceEntry,
} from "./form";

const catalog = catalogJson as unknown as Catalog;

const rolled: RandomCharacter = {
  race: "Cornac",
  subrace: "Cornac",
  class: "Warrior",
  subclass: "Bulwark",
  sex: "Female",
  name: "Initial Name",
  campaign: "Maj'Eyal",
  difficulty: "Normal",
  permadeath: "Adventure",
};

function form() {
  return createFormState(catalog, { random: rolled });
}

describe("character form helpers", () => {
  it("seeds the base document from race and class descriptors", () => {
    expect(formIdentity(rolled)).toEqual({
      race: "Cornac",
      subrace: "Cornac",
      class: "Warrior",
      subclass: "Bulwark",
      sex: "Female",
    });

    const base = buildDescriptorBase(catalog, formIdentity(rolled));
    expect(base.talents.T_ARMOUR_TRAINING).toBe(2);
    expect(base.stats.str).toBeGreaterThan(0);
    expect(base.permanent_items).toEqual([]);
  });

  it("builds a new-character request compatible with store.create", () => {
    const request = buildCreateRequest(catalog, form());

    expect(request.kind).toBe("new");
    if (request.kind !== "new") throw new Error("expected a new request");

    expect(request.input.name).toBe("Initial Name");
    expect(request.input.identity?.class).toBe("Warrior");
    expect(request.input.identity?.subclass).toBe("Bulwark");
    expect(request.input.campaign).toEqual({
      world: "Maj'Eyal",
      difficulty: "Normal",
      permadeath: "Adventure",
    });
    expect(request.input.level).toBe(1);
    expect(request.input.base?.talents?.T_ARMOUR_TRAINING).toBe(2);
    expect(request.input.engine?.version).toBe("1.7.6");
  });

  it("builds a preset request compatible with store.materialisePreset", () => {
    const request = buildCreateRequest(catalog, {
      ...form(),
      mode: "preset",
      preset: "late",
      adept: true,
    });

    expect(request.kind).toBe("preset");
    if (request.kind !== "preset") throw new Error("expected a preset request");

    expect(request.input.preset).toBe("late");
    expect(request.input.adept).toBe(true);
    expect(request.input.identity?.subrace).toBe("Cornac");
    expect(request.input.campaign?.world).toBe("Maj'Eyal");
  });

  it.each([
    ["early", 10, 10],
    ["mid", 25, 50],
    ["late", 50, 100],
  ] as const)(
    "seeds the %s preset request with tier level and core stats",
    (preset, level, stat) => {
      const request = buildCreateRequest(catalog, {
        ...form(),
        mode: "preset",
        preset,
      });

      expect(request.kind).toBe("preset");
      if (request.kind !== "preset") {
        throw new Error("expected a preset request");
      }

      expect(request.input.level).toBe(level);
      expect(request.input.base?.stats).toEqual({
        str: stat,
        dex: stat,
        mag: stat,
        wil: stat,
        cun: stat,
        con: stat,
      });
      expect(request.input.base?.stats?.lck).toBeUndefined();
      // The descriptor base is merged, not discarded: birth talents survive
      // while the tier replaces the core stats.
      expect(request.input.base?.talents?.T_ARMOUR_TRAINING).toBe(2);
    },
  );

  it("applies requests through the T2.2 store API", () => {
    const doc = { id: "created-doc" } as CharacterDoc;
    const create = vi.fn((_input: CreateCharacterInput) => doc);
    const materialisePreset = vi.fn((_input: MaterialisePresetInput) => doc);
    const store = { create, materialisePreset };

    const newRequest = buildCreateRequest(catalog, form());
    expect(materialiseCreateRequest(store, newRequest)).toBe(doc);
    expect(create).toHaveBeenCalledWith(newRequest.input);

    const presetRequest = buildCreateRequest(catalog, {
      ...form(),
      mode: "preset",
      preset: "late",
      adept: true,
    });
    expect(materialiseCreateRequest(store, presetRequest)).toBe(doc);
    expect(materialisePreset).toHaveBeenCalledWith(presetRequest.input);
  });

  it("groups playable races and drops the empty tutorial group", () => {
    const groups = raceGroups(catalog);

    expect(groups.map((group) => group.name)).toContain("Human");
    expect(groups.map((group) => group.name)).not.toContain("Tutorial Human");
    expect(groups.every((group) => group.entries.length > 0)).toBe(true);

    const human = groups.find((group) => group.name === "Human");
    expect(human?.entries).toEqual([
      { race: "Human", subrace: "Cornac" },
      { race: "Human", subrace: "Higher" },
    ]);
    expect(raceEntries(catalog)).toContainEqual({
      race: "Undead",
      subrace: "Skeleton",
    });
  });

  it("groups classes by superclass and keeps Adventurer entries", () => {
    const groups = classGroups(catalog);
    const names = groups.map((group) => group.name);

    expect(names).toContain("Adventurer");
    expect(names).not.toContain("None");
    expect(names).not.toContain("Tutorial Adventurer");
    expect(groups.every((group) => group.entries.length > 0)).toBe(true);

    const adventurer = groups.find((group) => group.name === "Adventurer");
    expect(adventurer?.entries).toEqual([
      { class: "Adventurer", subclass: "Adventurer" },
      { class: "Adventurer", subclass: "Wanderer" },
    ]);
    expect(classEntries(catalog)).toContainEqual({
      class: "Warrior",
      subclass: "Bulwark",
    });
  });

  it("sets the whole race and class pair from one entry", () => {
    const raced = setRaceEntry(form(), catalog, "Skeleton");
    expect(findRaceEntry(catalog, raced.identity)).toEqual({
      race: "Undead",
      subrace: "Skeleton",
    });
    expect(raced.identity.class).toBe("Warrior");

    const classed = setClassEntry(form(), catalog, "Wanderer");
    expect(findClassEntry(catalog, classed.identity)).toEqual({
      class: "Adventurer",
      subclass: "Wanderer",
    });
    expect(classed.identity.race).toBe("Cornac");

    expect(setRaceEntry(form(), catalog, "Not a subrace").identity).toEqual(
      form().identity,
    );
  });
});
