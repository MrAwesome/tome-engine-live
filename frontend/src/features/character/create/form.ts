/**
 * Form state and store-compatible create requests for T2.6.
 *
 * `buildCreateRequest` returns a discriminated request that the host applies
 * with `materialiseCreateRequest`, keeping this feature free of direct store
 * ownership while still using the T2.2 `create`/`materialisePreset` API.
 */

import type {
  Campaign,
  Catalog,
  CharacterDoc,
  PresetId,
  RandomCharacter,
} from "../../../lib/types";
import { PRESET_SEEDS, presetSeedStats } from "../../../data/presets";
import type {
  CreateCharacterInput,
  CharacterStore,
  MaterialisePresetInput,
} from "../state";
import {
  defaultCampaign,
  defaultDifficulty,
  defaultPermadeath,
  normalizeCampaign,
  randomCharacter,
  randomName,
  type RandomSource,
} from "./random";

export type CreateMode = "new" | "preset";

export interface CharacterFormState {
  mode: CreateMode;
  name: string;
  identity: CharacterDoc["identity"];
  campaign: CharacterDoc["campaign"];
  preset: PresetId;
  adept: boolean;
}

export interface CreateFormOptions {
  random?: RandomCharacter;
  rng?: RandomSource;
  mode?: CreateMode;
  preset?: PresetId;
  adept?: boolean;
}

type RaceDescriptor = Catalog["races"][number]["subraces"][number];
type ClassDescriptor = Catalog["classes"][number]["subclasses"][number];

export function findRace(
  catalog: Catalog,
  raceName: string,
): Catalog["races"][number] | undefined {
  return catalog.races.find((entry) => entry.name === raceName);
}

export function findSubrace(
  catalog: Catalog,
  identity: Pick<CharacterDoc["identity"], "race" | "subrace">,
): RaceDescriptor | undefined {
  const race = catalog.races.find(
    (entry) =>
      entry.name === identity.race ||
      entry.subraces.some((subrace) => subrace.name === identity.subrace),
  );
  return (
    race?.subraces.find((subrace) => subrace.name === identity.subrace) ??
    race?.subraces.find((subrace) => subrace.name === identity.race) ??
    race?.subraces[0]
  );
}

export function findClass(
  catalog: Catalog,
  className: string,
): Catalog["classes"][number] | undefined {
  return catalog.classes.find((entry) => entry.name === className);
}

export function findSubclass(
  catalog: Catalog,
  identity: Pick<CharacterDoc["identity"], "class" | "subclass">,
): ClassDescriptor | undefined {
  const classEntry = catalog.classes.find(
    (entry) =>
      entry.name === identity.class ||
      entry.subclasses.some(
        (subclass) => subclass.name === identity.subclass,
      ),
  );
  return (
    classEntry?.subclasses.find(
      (subclass) => subclass.name === identity.subclass,
    ) ??
    classEntry?.subclasses.find(
      (subclass) => subclass.name === identity.class,
    ) ??
    classEntry?.subclasses[0]
  );
}

export function raceNames(catalog: Catalog): string[] {
  return catalog.races.map((entry) => entry.name);
}

export function subraceNames(catalog: Catalog, raceName: string): string[] {
  return findRace(catalog, raceName)?.subraces.map((entry) => entry.name) ?? [];
}

export function classNames(catalog: Catalog): string[] {
  return catalog.classes.map((entry) => entry.name);
}

export function subclassNames(catalog: Catalog, className: string): string[] {
  return findClass(catalog, className)?.subclasses.map((entry) => entry.name) ?? [];
}

export interface RaceEntry {
  race: string;
  subrace: string;
}

export interface ClassEntry {
  class: string;
  subclass: string;
}

export interface RaceGroup {
  name: string;
  entries: RaceEntry[];
}

export interface ClassGroup {
  name: string;
  entries: ClassEntry[];
}

/** Birther pseudo-groups that are not valid player choices. */
const HIDDEN_RACE_GROUPS = new Set(["Tutorial Human"]);
const HIDDEN_CLASS_GROUPS = new Set(["None", "Tutorial Adventurer"]);

/**
 * Race options grouped the way the Birther shows them: one `<optgroup>` per
 * parent race, one entry per playable subrace. Empty and tutorial-only groups
 * are omitted.
 */
export function raceGroups(catalog: Catalog): RaceGroup[] {
  return catalog.races
    .filter((group) => !HIDDEN_RACE_GROUPS.has(group.name))
    .map((group) => ({
      name: group.name,
      entries: group.subraces.map((subrace) => ({
        race: group.name,
        subrace: subrace.name,
      })),
    }))
    .filter((group) => group.entries.length > 0);
}

/**
 * Class options grouped by superclass. `Adventurer` keeps its own group with
 * both `Adventurer` and `Wanderer`; the Birther's `None` and tutorial groups
 * are not offered.
 */
export function classGroups(catalog: Catalog): ClassGroup[] {
  return catalog.classes
    .filter((group) => !HIDDEN_CLASS_GROUPS.has(group.name))
    .map((group) => ({
      name: group.name,
      entries: group.subclasses.map((subclass) => ({
        class: group.name,
        subclass: subclass.name,
      })),
    }))
    .filter((group) => group.entries.length > 0);
}

export function raceEntries(catalog: Catalog): RaceEntry[] {
  return raceGroups(catalog).flatMap((group) => group.entries);
}

export function classEntries(catalog: Catalog): ClassEntry[] {
  return classGroups(catalog).flatMap((group) => group.entries);
}

export function findRaceEntry(
  catalog: Catalog,
  identity: Pick<CharacterDoc["identity"], "race" | "subrace">,
): RaceEntry | undefined {
  const entries = raceEntries(catalog);
  return (
    entries.find(
      (entry) =>
        entry.race === identity.race && entry.subrace === identity.subrace,
    ) ??
    entries.find((entry) => entry.subrace === identity.subrace) ??
    entries.find((entry) => entry.race === identity.race)
  );
}

export function findClassEntry(
  catalog: Catalog,
  identity: Pick<CharacterDoc["identity"], "class" | "subclass">,
): ClassEntry | undefined {
  const entries = classEntries(catalog);
  return (
    entries.find(
      (entry) =>
        entry.class === identity.class && entry.subclass === identity.subclass,
    ) ??
    entries.find((entry) => entry.subclass === identity.subclass) ??
    entries.find((entry) => entry.class === identity.class)
  );
}

/**
 * Set the combined race/subrace pair. The subrace alone identifies the option
 * because Birther subrace names are unique across parent races.
 */
export function setRaceEntry(
  form: CharacterFormState,
  catalog: Catalog,
  subrace: string,
): CharacterFormState {
  const entry = raceEntries(catalog).find(
    (candidate) => candidate.subrace === subrace,
  );
  if (!entry) return form;

  return {
    ...form,
    identity: { ...form.identity, race: entry.race, subrace: entry.subrace },
  };
}

/** Set the combined class/subclass pair from a single Birther option. */
export function setClassEntry(
  form: CharacterFormState,
  catalog: Catalog,
  subclass: string,
): CharacterFormState {
  const entry = classEntries(catalog).find(
    (candidate) => candidate.subclass === subclass,
  );
  if (!entry) return form;

  return {
    ...form,
    identity: {
      ...form.identity,
      class: entry.class,
      subclass: entry.subclass,
    },
  };
}

export function formIdentity(
  random: RandomCharacter,
): CharacterDoc["identity"] {
  return {
    race: random.race,
    subrace: random.subrace,
    class: random.class,
    subclass: random.subclass,
    sex: random.sex,
  };
}

export function createFormState(
  catalog: Catalog,
  options: CreateFormOptions = {},
): CharacterFormState {
  const random =
    options.random ??
    randomCharacter(catalog, { rng: options.rng, campaign: defaultCampaign(catalog) });

  return {
    mode: options.mode ?? "new",
    name: random.name,
    identity: formIdentity(random),
    campaign: normalizeCampaign(
      catalog,
      random.campaign,
      random.difficulty,
      random.permadeath,
    ),
    preset: options.preset ?? "early",
    adept: options.adept ?? false,
  };
}

/** Apply a server-or-client roll, optionally preserving the typed name. */
export function applyRandom(
  form: CharacterFormState,
  catalog: Catalog,
  random: RandomCharacter,
  options: { keepName?: boolean } = {},
): CharacterFormState {
  return {
    ...form,
    name: options.keepName ? form.name : random.name,
    identity: formIdentity(random),
    campaign: normalizeCampaign(
      catalog,
      random.campaign,
      random.difficulty,
      random.permadeath,
    ),
  };
}

export function setCampaign(
  form: CharacterFormState,
  catalog: Catalog,
  world: Campaign,
): CharacterFormState {
  return {
    ...form,
    campaign: normalizeCampaign(
      catalog,
      world,
      form.campaign.difficulty,
      form.campaign.permadeath,
    ),
  };
}

export function setDifficulty(
  form: CharacterFormState,
  difficulty: string,
): CharacterFormState {
  return {
    ...form,
    campaign: { ...form.campaign, difficulty },
  };
}

export function setPermadeath(
  form: CharacterFormState,
  permadeath: string,
): CharacterFormState {
  return {
    ...form,
    campaign: { ...form.campaign, permadeath },
  };
}

export function setRace(
  form: CharacterFormState,
  catalog: Catalog,
  race: string,
): CharacterFormState {
  const entry = findRace(catalog, race);
  const subrace =
    entry?.subraces.find((candidate) => candidate.name === form.identity.subrace) ??
    entry?.subraces[0];

  return {
    ...form,
    identity: {
      ...form.identity,
      race,
      subrace: subrace?.name ?? form.identity.subrace,
    },
  };
}

export function setSubrace(
  form: CharacterFormState,
  subrace: string,
): CharacterFormState {
  return {
    ...form,
    identity: { ...form.identity, subrace },
  };
}

export function setClass(
  form: CharacterFormState,
  catalog: Catalog,
  className: string,
): CharacterFormState {
  const entry = findClass(catalog, className);
  const subclass =
    entry?.subclasses.find(
      (candidate) => candidate.name === form.identity.subclass,
    ) ?? entry?.subclasses[0];

  return {
    ...form,
    identity: {
      ...form.identity,
      class: className,
      subclass: subclass?.name ?? form.identity.subclass,
    },
  };
}

export function setSubclass(
  form: CharacterFormState,
  subclass: string,
): CharacterFormState {
  return {
    ...form,
    identity: { ...form.identity, subclass },
  };
}

export function setSex(
  form: CharacterFormState,
  sex: "Male" | "Female",
): CharacterFormState {
  return {
    ...form,
    identity: { ...form.identity, sex },
  };
}

export function setName(
  form: CharacterFormState,
  name: string,
): CharacterFormState {
  return { ...form, name };
}

export function setMode(
  form: CharacterFormState,
  mode: CreateMode,
): CharacterFormState {
  return { ...form, mode };
}

export function setPreset(
  form: CharacterFormState,
  preset: PresetId,
): CharacterFormState {
  return { ...form, preset };
}

export function setAdept(
  form: CharacterFormState,
  adept: boolean,
): CharacterFormState {
  return { ...form, adept };
}

export function rerollName(
  form: CharacterFormState,
  rng: RandomSource = Math.random,
): CharacterFormState {
  return { ...form, name: randomName(rng) };
}

/** Birth-seeded base from the catalog race/subrace and class/subclass. */
export function buildDescriptorBase(
  catalog: Catalog,
  identity: CharacterDoc["identity"],
): CharacterDoc["base"] {
  const race = findSubrace(catalog, identity);
  const characterClass = findSubclass(catalog, identity);

  return {
    stats: { ...(race?.stats ?? {}), ...(characterClass?.stats ?? {}) },
    inc_stats: {
      ...(race?.inc_stats ?? {}),
      ...(characterClass?.inc_stats ?? {}),
    },
    talents: { ...(race?.talents ?? {}), ...(characterClass?.talents ?? {}) },
    talents_types: {
      ...(race?.talents_types ?? {}),
      ...(characterClass?.talents_types ?? {}),
    },
    permanent_items: [],
  };
}

export type CreateCharacterRequest =
  | { kind: "new"; input: CreateCharacterInput }
  | { kind: "preset"; input: MaterialisePresetInput };

export function buildCreateRequest(
  catalog: Catalog,
  form: CharacterFormState,
): CreateCharacterRequest {
  const name = form.name.trim() || "Unnamed Character";
  const base = buildDescriptorBase(catalog, form.identity);
  const engine = {
    version: catalog.engine.version,
    dlcs: [...catalog.engine.dlcs],
  };

  if (form.mode === "preset") {
    const seed = PRESET_SEEDS[form.preset];
    return {
      kind: "preset",
      input: {
        preset: form.preset,
        adept: form.adept,
        name,
        identity: { ...form.identity },
        campaign: { ...form.campaign },
        level: seed.level,
        // Keep descriptor talents and birth bonuses, but replace the core stats
        // with the selected preset tier so Create → Preset is tier-faithful.
        base: {
          ...base,
          stats: { ...base.stats, ...presetSeedStats(form.preset) },
        },
        engine,
      },
    };
  }

  return {
    kind: "new",
    input: {
      name,
      identity: { ...form.identity },
      campaign: { ...form.campaign },
      level: 1,
      base,
      engine,
    },
  };
}

/**
 * Apply a request through the T2.2 store. Hosts can pass
 * `{ create: store.create, materialisePreset: store.materialisePreset }` or the
 * store itself.
 */
export function materialiseCreateRequest(
  store: Pick<CharacterStore, "create" | "materialisePreset">,
  request: CreateCharacterRequest,
): CharacterDoc {
  return request.kind === "new"
    ? store.create(request.input)
    : store.materialisePreset(request.input);
}

/** Re-exported so the component and tests share one default source. */
export {
  defaultCampaign,
  defaultDifficulty,
  defaultPermadeath,
};
