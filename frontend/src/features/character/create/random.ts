/**
 * Pure random-character generation for the Character tab (plan §6.3, T2.6).
 *
 * The backend owns the canonical random endpoint, but the create screen still
 * needs a synchronous, offline-safe first combo. Everything here is pure and
 * deterministic when a `RandomSource` is injected.
 */

import type { Campaign, Catalog, RandomCharacter } from "../../../lib/types";

export type RandomSource = () => number;

export interface IdentityChoice {
  race: string;
  subrace: string;
  class: string;
  subclass: string;
  sex: "Male" | "Female";
}

export const SEXES: ReadonlyArray<"Male" | "Female"> = ["Male", "Female"];

const NAME_STARTS = [
  "Ae",
  "Bel",
  "Cor",
  "Dae",
  "El",
  "Fen",
  "Gar",
  "Hal",
  "Ith",
  "Kel",
  "Lor",
  "Mor",
  "Nai",
  "Or",
  "Per",
  "Quel",
  "Rho",
  "Sar",
  "Tal",
  "Ul",
  "Var",
  "Wyn",
  "Xan",
  "Yr",
  "Zor",
] as const;

const NAME_MIDDLES = [
  "a",
  "e",
  "i",
  "o",
  "u",
  "ae",
  "ia",
  "io",
  "ou",
  "yr",
  "an",
  "ar",
  "el",
  "en",
  "ir",
  "on",
  "or",
  "un",
  "ur",
  "ith",
  "ath",
  "eth",
  "ond",
  "and",
  "ell",
] as const;

const NAME_ENDS = [
  "d",
  "k",
  "n",
  "r",
  "s",
  "th",
  "nd",
  "ll",
  "m",
  "ric",
  "dor",
  "wen",
  "mir",
  "las",
  "rin",
  "gorn",
  "vyn",
  "thas",
  "ra",
  "is",
  "ek",
  "ath",
  "ion",
  "ara",
  "or",
] as const;

/** Small deterministic PRNG for tests and reproducible previews. */
export function createSeededRandom(seed: number): RandomSource {
  let state = seed >>> 0;
  return () => {
    state = (state + 0x6d2b79f5) >>> 0;
    let value = state;
    value = Math.imul(value ^ (value >>> 15), value | 1);
    value ^= value + Math.imul(value ^ (value >>> 7), value | 61);
    return ((value ^ (value >>> 14)) >>> 0) / 4294967296;
  };
}

function randomInt(rng: RandomSource, maxExclusive: number): number {
  if (!Number.isInteger(maxExclusive) || maxExclusive <= 0) {
    throw new Error("randomInt needs a positive integer bound");
  }
  const value = Math.floor(rng() * maxExclusive);
  return Math.min(maxExclusive - 1, Math.max(0, value));
}

function pick<T>(rng: RandomSource, items: readonly T[]): T {
  if (items.length === 0) throw new Error("cannot pick from an empty list");
  return items[randomInt(rng, items.length)] as T;
}

/** Game-style name assembled from tone-preserving syllables. */
export function randomName(rng: RandomSource = Math.random): string {
  const start = pick(rng, NAME_STARTS);
  const middle = pick(rng, NAME_MIDDLES);
  const end = pick(rng, NAME_ENDS);
  const name = `${start}${middle}${end}`;
  return `${name.charAt(0).toUpperCase()}${name.slice(1)}`;
}

type Descriptor =
  | Catalog["races"][number]["subraces"][number]
  | Catalog["classes"][number]["subclasses"][number];

const CHOICE_FIELDS = [
  "race",
  "subrace",
  "class",
  "subclass",
  "sex",
] as const;

/**
 * Respect a descriptor's allow/disallow table. A missing field means
 * unrestricted; `__ALL__` is the fallback when no value-specific rule exists.
 */
function descriptorAllows(
  descriptor: Descriptor,
  choice: IdentityChoice,
): boolean {
  const rules = descriptor.descriptorChoices ?? {};
  for (const field of CHOICE_FIELDS) {
    const fieldRules = rules[field];
    if (!fieldRules) continue;
    const value = choice[field];
    const decision = fieldRules[value] ?? fieldRules.__ALL__;
    if (decision === "disallow") return false;
  }
  return true;
}

/** Every race/class/sex combination the catalog says is legal. */
export function eligibleCombos(catalog: Catalog): IdentityChoice[] {
  const combos: IdentityChoice[] = [];

  for (const raceEntry of catalog.races) {
    for (const subrace of raceEntry.subraces) {
      for (const sex of SEXES) {
        for (const classEntry of catalog.classes) {
          if (classEntry.name === "Adventurer") continue;

          for (const subclass of classEntry.subclasses) {
            if (subclass.name === "Wanderer") continue;

            const choice: IdentityChoice = {
              race: raceEntry.name,
              subrace: subrace.name,
              class: classEntry.name,
              subclass: subclass.name,
              sex,
            };
            if (
              !descriptorAllows(subrace, choice) ||
              !descriptorAllows(subclass, choice)
            ) {
              continue;
            }
            combos.push(choice);
          }
        }
      }
    }
  }

  return combos;
}

export function campaignEntry(
  catalog: Catalog,
  campaign: Campaign,
): Catalog["campaigns"][number] | undefined {
  return catalog.campaigns.find((entry) => entry.id === campaign);
}

export function campaignOptions(
  catalog: Catalog,
): Array<{ id: Campaign; label: string }> {
  return catalog.campaigns.map((entry) => ({
    id: entry.id,
    label: entry.displayName,
  }));
}

export function difficultyOptions(
  catalog: Catalog,
  campaign: Campaign,
): string[] {
  const entry = campaignEntry(catalog, campaign);
  return entry && entry.difficulties.length > 0
    ? [...entry.difficulties]
    : ["Normal"];
}

export function permadeathOptions(
  catalog: Catalog,
  campaign: Campaign,
): string[] {
  const entry = campaignEntry(catalog, campaign);
  return entry && entry.permadeaths.length > 0
    ? [...entry.permadeaths]
    : ["Adventure"];
}

export function defaultCampaign(catalog: Catalog): Campaign {
  const entry =
    catalog.campaigns.find((candidate) => candidate.isDefault) ??
    catalog.campaigns[0];
  return entry?.id ?? "Maj'Eyal";
}

function preferred(
  values: readonly string[],
  preference: string,
): string {
  return values.includes(preference) ? preference : (values[0] ?? preference);
}

export function defaultDifficulty(
  catalog: Catalog,
  campaign: Campaign,
): string {
  return preferred(difficultyOptions(catalog, campaign), "Normal");
}

export function defaultPermadeath(
  catalog: Catalog,
  campaign: Campaign,
): string {
  return preferred(permadeathOptions(catalog, campaign), "Adventure");
}

/**
 * Keep difficulty/permadeath meaningful after a campaign switch. Unknown values
 * fall back to the campaign's preferred default rather than an invalid option.
 */
export function normalizeCampaign(
  catalog: Catalog,
  world: Campaign,
  difficulty?: string,
  permadeath?: string,
): { world: Campaign; difficulty: string; permadeath: string } {
  const difficulties = difficultyOptions(catalog, world);
  const permadeaths = permadeathOptions(catalog, world);
  return {
    world,
    difficulty:
      difficulty && difficulties.includes(difficulty)
        ? difficulty
        : defaultDifficulty(catalog, world),
    permadeath:
      permadeath && permadeaths.includes(permadeath)
        ? permadeath
        : defaultPermadeath(catalog, world),
  };
}

export interface RandomCharacterOptions {
  campaign?: Campaign;
  rng?: RandomSource;
}

/**
 * Pure client-side roll. Excludes Adventurer/Wanderer and honours catalog
 * descriptor allow/disallow tables.
 */
export function randomCharacter(
  catalog: Catalog,
  options: RandomCharacterOptions = {},
): RandomCharacter {
  const rng = options.rng ?? Math.random;
  const campaign = options.campaign ?? defaultCampaign(catalog);
  const combos = eligibleCombos(catalog);
  if (combos.length === 0) {
    throw new Error("the catalog has no legal race/class combinations");
  }

  const combo = pick(rng, combos);
  return {
    race: combo.race,
    subrace: combo.subrace,
    class: combo.class,
    subclass: combo.subclass,
    sex: combo.sex,
    name: randomName(rng),
    campaign,
    difficulty: defaultDifficulty(catalog, campaign),
    permadeath: defaultPermadeath(catalog, campaign),
  };
}
