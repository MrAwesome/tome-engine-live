/**
 * Created-character avatar (T4.15).
 *
 * Renders the Birther's back-to-front doll layers from `/images/gfx-<pack>/...`.
 * The table below is a compact projection of `backend/data/birth_dolls.json`
 * (schema 1), not a second source of truth:
 *
 * - `layerOrder` mirrors the JSON `layer_order` array verbatim.
 * - Race entries mirror `race_dolls`/`orphan_subraces`: the moddable tile
 *   directory per sex, `base_image`, underwear/head files, `nude` and
 *   `sexless`. A race's `source` addon selects the first image pack.
 * - Class entries mirror `class_equipment[*].layers`; an equipment layer
 *   replaces the underwear at the same role (a robe hides the shirt) and is
 *   ordered by `layer_order`.
 * - `defaults` mirrors the JSON `defaults` object; `iconFallback` mirrors
 *   `defaults.icon_fallback` for the class-icon fallback.
 *
 * When `birth_dolls.json` is copied into `frontend/fixtures/`, replace
 * `DEFAULT_AVATAR_DOLLS` with a loader over that fixture; the public types are
 * deliberately the same shape so callers can pass the full data slice.
 */

import { useState, type CSSProperties } from "react";

import { dollImageUrl, staticImageUrl } from "../../../lib/assets";
import "./avatar.css";

export type AvatarSex = "Male" | "Female";

/** Image pack keys; paths follow `scripts/sync-images.py`. */
export type AvatarImagePack = "tome" | "ashes" | "cults" | "orcs" | "possessors";

export interface AvatarDollDefaults {
  shadow: string;
  base: string;
  lowerUnderwear: string;
  upperUnderwear: string;
  iconFallback: string;
}

export interface AvatarDollSubrace {
  maleDir: string;
  femaleDir: string;
  base?: string;
  lowerUnderwear?: string;
  upperUnderwear?: string;
  headUnderwear?: string;
  /** Birther `nude`: skip the underwear layers. */
  nude?: boolean;
  /** Birther `sexless`: both sexes share the same sprites. */
  sexless?: boolean;
  pack?: AvatarImagePack;
}

export interface AvatarDollRace {
  pack?: AvatarImagePack;
  subraces: Record<string, AvatarDollSubrace>;
}

export interface AvatarDollLayer {
  role: string;
  file: string;
}

export interface AvatarDollData {
  layerOrder: readonly string[];
  defaults: AvatarDollDefaults;
  packs: readonly AvatarImagePack[];
  races: Record<string, AvatarDollRace>;
  orphanSubraces: Record<string, AvatarDollSubrace>;
  classes: Record<string, readonly AvatarDollLayer[]>;
  /** `class_icons[*].slug`; drives the fallback icon name. */
  classIcons: Record<string, string>;
}

export interface AvatarLayer {
  role: string;
  /** Ordered fallbacks: race pack first, then the shared pack list. */
  candidates: readonly string[];
}

const PACK_ROOTS: Record<AvatarImagePack, string> = {
  tome: "/images/gfx-tome/shockbolt",
  ashes: "/images/gfx-ashes/shockbolt",
  cults: "/images/gfx-cults/shockbolt",
  orcs: "/images/gfx-orcs/shockbolt",
  possessors: "/images/gfx-possessors/shockbolt",
};

const HUMAN = { maleDir: "human_male", femaleDir: "human_female" };
const DWARF = { maleDir: "dwarf_male", femaleDir: "dwarf_female" };
const ELF = { maleDir: "elf_male", femaleDir: "elf_female" };
const OGRE = { maleDir: "ogre_male", femaleDir: "ogre_female" };
const HALFLING = { maleDir: "halfling_male", femaleDir: "halfling_female" };
const ORC = { maleDir: "orc_male", femaleDir: "orc_female" };

function sexlessDirs(dir: string): Pick<AvatarDollSubrace, "maleDir" | "femaleDir"> {
  return { maleDir: dir, femaleDir: dir };
}

/** `class_equipment[*].layers` from `backend/data/birth_dolls.json`. */
const CLASS_LAYERS: Record<string, readonly AvatarDollLayer[]> = {
  Adventurer: [],
  Alchemist: [
    { role: "body_upper", file: "upper_body_34.png" },
    { role: "mainhand", file: "right_hand_08_01.png" },
  ],
  Annihilator: [],
  Anorithil: [
    { role: "body_upper", file: "upper_body_34.png" },
    { role: "mainhand", file: "right_hand_08_01.png" },
  ],
  "Arcane Blade": [
    { role: "body_lower", file: "lower_body_03.png" },
    { role: "body_upper", file: "upper_body_29.png" },
    { role: "mainhand", file: "right_2hsword_01.png" },
  ],
  Archer: [
    { role: "body_lower", file: "lower_body_03.png" },
    { role: "body_upper", file: "upper_body_29.png" },
    { role: "quiver", file: "quiver_01.png" },
    { role: "mainhand", file: "right_hand_01_01.png" },
  ],
  Archmage: [
    { role: "body_upper", file: "upper_body_34.png" },
    { role: "mainhand", file: "right_hand_08_01.png" },
  ],
  Berserker: [
    { role: "body_lower", file: "lower_body_16.png" },
    { role: "body_upper", file: "upper_body_25.png" },
    { role: "mainhand", file: "right_2hsword_01.png" },
  ],
  Brawler: [
    { role: "body_lower", file: "lower_body_03.png" },
    { role: "body_upper", file: "upper_body_29.png" },
    { role: "hands", file: "hands_03.png" },
  ],
  Bulwark: [
    { role: "body_lower", file: "lower_body_16.png" },
    { role: "body_upper", file: "upper_body_25.png" },
    { role: "mainhand", file: "right_hand_04_01.png" },
    { role: "offhand", file: "left_hand_10_01.png" },
  ],
  Corruptor: [
    { role: "body_upper", file: "upper_body_34.png" },
    { role: "mainhand", file: "right_hand_08_01.png" },
  ],
  "Cultist of Entropy": [
    { role: "body_lower", file: "cults/cults_pants.png" },
    { role: "body_upper", file: "cults/cults_shirt.png" },
    { role: "mainhand", file: "right_hand_08_01.png" },
  ],
  Cursed: [
    { role: "body_lower", file: "lower_body_16.png" },
    { role: "body_upper", file: "upper_body_25.png" },
    { role: "mainhand", file: "right_2haxe_01.png" },
  ],
  Demonologist: [
    { role: "body_lower", file: "lower_body_16.png" },
    { role: "body_upper", file: "upper_body_25.png" },
    { role: "mainhand", file: "right_hand_04_01.png" },
    { role: "offhand", file: "left_hand_10_01.png" },
  ],
  Doombringer: [],
  Doomed: [
    { role: "body_upper", file: "upper_body_34.png" },
    { role: "mainhand", file: "mindstar_mossy_right_01.png" },
    { role: "offhand", file: "mindstar_mossy_left_01.png" },
  ],
  Empyreal: [],
  Gunslinger: [],
  Marauder: [
    { role: "body_lower", file: "lower_body_03.png" },
    { role: "body_upper", file: "upper_body_29.png" },
    { role: "head", file: "head_05.png" },
    { role: "mainhand", file: "right_hand_03_01.png" },
    { role: "offhand", file: "left_hand_03_01.png" },
  ],
  Mindslayer: [
    { role: "body_upper", file: "upper_body_34.png" },
    { role: "mainhand", file: "right_2hsword_01.png" },
  ],
  Necromancer: [
    { role: "body_upper", file: "upper_body_34.png" },
    { role: "mainhand", file: "right_hand_08_01.png" },
  ],
  None: [],
  Oozemancer: [
    { role: "body_upper", file: "upper_body_34.png" },
    { role: "mainhand", file: "mindstar_mossy_right_01.png" },
    { role: "offhand", file: "mindstar_mossy_left_01.png" },
  ],
  "Paradox Mage": [
    { role: "body_upper", file: "upper_body_34.png" },
    { role: "mainhand", file: "right_hand_08_01.png" },
  ],
  Possessor: [
    { role: "body_upper", file: "upper_body_34.png" },
    { role: "mainhand", file: "right_hand_05_01.png" },
    { role: "offhand", file: "mindstar_mossy_left_01.png" },
  ],
  Psyshot: [],
  Reaver: [
    { role: "body_lower", file: "lower_body_16.png" },
    { role: "body_upper", file: "upper_body_25.png" },
    { role: "mainhand", file: "right_hand_06_01.png" },
  ],
  Rogue: [
    { role: "body_lower", file: "lower_body_03.png" },
    { role: "body_upper", file: "upper_body_29.png" },
    { role: "mainhand", file: "right_hand_03_01.png" },
    { role: "offhand", file: "left_hand_03_01.png" },
  ],
  Sawbutcher: [
    { role: "mainhand_back", file: "right_steamsaw_back_iron.png" },
    { role: "offhand_back", file: "left_steamsaw_back_iron.png" },
    { role: "feet", file: "feet_06.png" },
    { role: "body_lower", file: "lower_body_16.png" },
    { role: "body_upper", file: "upper_body_25.png" },
    { role: "hands", file: "hands_03.png" },
    { role: "mainhand", file: "right_steamsaw_front_iron.png" },
    { role: "offhand", file: "left_steamsaw_front_iron.png" },
  ],
  Shadowblade: [
    { role: "body_lower", file: "lower_body_03.png" },
    { role: "body_upper", file: "upper_body_29.png" },
    { role: "mainhand", file: "right_hand_03_01.png" },
    { role: "offhand", file: "left_hand_03_01.png" },
  ],
  Skirmisher: [
    { role: "body_lower", file: "lower_body_03.png" },
    { role: "body_upper", file: "upper_body_29.png" },
    { role: "quiver", file: "shotbag_01.png" },
    { role: "mainhand", file: "right_hand_02_01.png" },
    { role: "offhand", file: "left_hand_10_01.png" },
  ],
  Solipsist: [
    { role: "body_upper", file: "upper_body_34.png" },
    { role: "mainhand", file: "mindstar_mossy_right_01.png" },
    { role: "offhand", file: "mindstar_mossy_left_01.png" },
  ],
  "Stone Warden": [
    { role: "body_lower", file: "lower_body_16.png" },
    { role: "body_upper", file: "upper_body_25.png" },
    { role: "offhand", file: "left_hand_10_01.png" },
  ],
  Summoner: [
    { role: "body_lower", file: "lower_body_03.png" },
    { role: "body_upper", file: "upper_body_29.png" },
    { role: "mainhand", file: "mindstar_mossy_right_01.png" },
    { role: "offhand", file: "mindstar_mossy_left_01.png" },
  ],
  "Sun Paladin": [
    { role: "body_lower", file: "lower_body_16.png" },
    { role: "body_upper", file: "upper_body_25.png" },
    { role: "mainhand", file: "right_hand_05_01.png" },
    { role: "offhand", file: "left_hand_10_01.png" },
  ],
  "Temporal Warden": [
    { role: "body_lower", file: "lower_body_03.png" },
    { role: "body_upper", file: "upper_body_29.png" },
    { role: "quiver", file: "quiver_01.png" },
    { role: "mainhand", file: "right_hand_01_01.png" },
  ],
  "Tutorial Adventurer": [],
  Wanderer: [],
  "Writhing One": [],
  Wyrmic: [
    { role: "body_lower", file: "lower_body_16.png" },
    { role: "body_upper", file: "upper_body_25.png" },
    { role: "mainhand", file: "right_2haxe_01.png" },
  ],
};

/** Compact projection of `race_dolls` + `orphan_subraces`. */
export const DEFAULT_AVATAR_DOLLS: AvatarDollData = {
  layerOrder: [
    "shadow",
    "base",
    "mainhand_back",
    "offhand_back",
    "feet",
    "body_lower",
    "body_upper",
    "head",
    "head_underwear",
    "hands",
    "quiver",
    "mainhand",
    "offhand",
  ],
  defaults: {
    shadow: "base_shadow_01.png",
    base: "base_01.png",
    lowerUnderwear: "lower_body_01.png",
    upperUnderwear: "upper_body_01.png",
    iconFallback: "class-icons/unknown_32_bg.png",
  },
  packs: ["tome", "ashes", "cults", "orcs", "possessors"],
  classIcons: {
    Adventurer: "adventurer",
    Alchemist: "alchemist",
    Annihilator: "annihilator",
    Anorithil: "anorithil",
    "Arcane Blade": "arcane_blade",
    Archer: "archer",
    Archmage: "archmage",
    Berserker: "berserker",
    Brawler: "brawler",
    Bulwark: "bulwark",
    Corruptor: "corruptor",
    "Cultist of Entropy": "cultist_of_entropy",
    Cursed: "cursed",
    Demonologist: "demonologist",
    Doombringer: "doombringer",
    Doomed: "doomed",
    Empyreal: "empyreal",
    Gunslinger: "gunslinger",
    Marauder: "marauder",
    Mindslayer: "mindslayer",
    Necromancer: "necromancer",
    None: "none",
    Oozemancer: "oozemancer",
    "Paradox Mage": "paradox_mage",
    Possessor: "possessor",
    Psyshot: "psyshot",
    Reaver: "reaver",
    Rogue: "rogue",
    Sawbutcher: "sawbutcher",
    Shadowblade: "shadowblade",
    Skirmisher: "skirmisher",
    Solipsist: "solipsist",
    "Stone Warden": "stone_warden",
    Summoner: "summoner",
    "Sun Paladin": "sun_paladin",
    "Temporal Warden": "temporal_warden",
    "Tutorial Adventurer": "tutorial_adventurer",
    Wanderer: "wanderer",
    "Writhing One": "writhing_one",
    Wyrmic: "wyrmic",
  },
  races: {
    Construct: {
      subraces: {
        "Runic Golem": { ...sexlessDirs("runic_golem"), nude: true, sexless: true },
      },
    },
    Dwarf: {
      subraces: {
        Drem: { ...DWARF, base: "base_drem_01.png", pack: "cults" },
        Dwarf: { ...DWARF },
      },
    },
    Elf: {
      subraces: {
        Doomelf: { ...ELF, base: "demonic_01.png", pack: "ashes" },
        Shalore: { ...ELF },
        Thalore: { ...ELF },
      },
    },
    Giant: {
      subraces: {
        Krog: { ...OGRE, base: "krog_base_01.png", pack: "cults" },
        Ogre: { ...OGRE },
      },
    },
    Halfling: { subraces: { Halfling: { ...HALFLING } } },
    Human: {
      subraces: {
        Cornac: { ...HUMAN },
        Higher: { ...HUMAN },
      },
    },
    MinotaurUndead: {
      subraces: {
        Whitehoof: { ...sexlessDirs("whitehoof"), nude: true, sexless: true, pack: "orcs" },
      },
    },
    Orc: {
      pack: "orcs",
      subraces: { Orc: { ...ORC } },
    },
    "Tutorial Human": { subraces: {} },
    Undead: {
      subraces: {
        Ghoul: { ...sexlessDirs("ghoul"), nude: true, sexless: true },
        Skeleton: { ...sexlessDirs("skeleton"), nude: true, sexless: true },
      },
    },
    Yeek: {
      subraces: {
        Yeek: { ...sexlessDirs("yeek"), nude: true, sexless: true },
      },
    },
    Yeti: {
      pack: "orcs",
      subraces: {
        "Kruk Yeti": {
          ...sexlessDirs("yeti"),
          lowerUnderwear: "fur_legs.png",
          upperUnderwear: "fur_body.png",
          headUnderwear: "fur_head.png",
          sexless: true,
        },
      },
    },
  },
  orphanSubraces: {
    Lich: { ...sexlessDirs("skeleton"), base: "base_lich_01.png", nude: true, sexless: true },
    "Tutorial Basic": { ...HUMAN, base: "base_cornac_01.png" },
    "Tutorial Stats": { ...HUMAN, base: "base_cornac_01.png" },
  },
  classes: CLASS_LAYERS,
};

export interface CharacterAvatarProps {
  race?: string | null;
  subrace?: string | null;
  characterClass?: string | null;
  sex?: AvatarSex;
  /**
   * Ordered local doll layers from a vault import (`doc.vault.icon_layers`).
   * When present these exact layers win over the race/class projection.
   */
  layers?: readonly string[];
  /** Override the compact projection with a full `birth_dolls.json` slice. */
  data?: AvatarDollData;
  /** Pixel size; defaults to the CSS token size. */
  size?: number;
  label?: string;
}

interface ResolvedSubrace {
  record: AvatarDollSubrace;
  pack: AvatarImagePack;
}

function resolveSubrace(
  data: AvatarDollData,
  raceName: string | null | undefined,
  subraceName: string | null | undefined,
): ResolvedSubrace | null {
  if (raceName) {
    const race = data.races[raceName];
    if (race) {
      const subrace = subraceName ? race.subraces[subraceName] : Object.values(race.subraces)[0];
      if (subrace) {
        return { record: subrace, pack: subrace.pack ?? race.pack ?? "tome" };
      }
    }
  }

  const orphan = subraceName ? data.orphanSubraces[subraceName] : undefined;
  if (orphan) {
    return { record: orphan, pack: orphan.pack ?? "tome" };
  }

  // A vault sheet may only carry the subrace, and single-subrace docs sometimes
  // repeat the race id. Search the generated table instead of guessing a dir.
  const wanted = subraceName ?? raceName;
  if (wanted) {
    for (const race of Object.values(data.races)) {
      const subrace = race.subraces[wanted];
      if (subrace) {
        return { record: subrace, pack: subrace.pack ?? race.pack ?? "tome" };
      }
    }
  }

  return null;
}

function imageCandidates(
  data: AvatarDollData,
  dir: string,
  file: string,
  firstPack: AvatarImagePack,
): string[] {
  const packs = [firstPack, ...data.packs];
  const seen = new Set<string>();
  const candidates: string[] = [];
  for (const pack of packs) {
    if (seen.has(pack)) continue;
    seen.add(pack);
    candidates.push(`${PACK_ROOTS[pack]}/player/${dir}/${file}`);
  }
  return candidates;
}

/**
 * Turn stored vault layer paths into ordered avatar layers.
 *
 * Paths are already translated by the vault parser to the local
 * `/images/gfx-*` layout. Only local, traversal-free paths are accepted.
 */
export function buildImportedAvatarLayers(
  layers: readonly string[] | null | undefined,
): AvatarLayer[] {
  if (!layers) return [];
  return layers.flatMap((path, index) => {
    if (
      typeof path !== "string" ||
      !path.startsWith("/images/") ||
      path.includes("..")
    ) {
      return [];
    }
    return [{ role: `vault:${index}:${path}`, candidates: [path] as const }];
  });
}

/**
 * Build the ordered Birther doll layers for one character.
 * Unknown races return `[]`; callers show the class-icon fallback.
 */
export function buildAvatarLayers(
  props: Pick<CharacterAvatarProps, "race" | "subrace" | "characterClass" | "sex" | "data">,
): AvatarLayer[] {
  const data = props.data ?? DEFAULT_AVATAR_DOLLS;
  const resolved = resolveSubrace(data, props.race, props.subrace);
  if (!resolved) return [];

  const { record, pack } = resolved;
  const sex = props.sex ?? "Male";
  const dir = sex === "Female" ? record.femaleDir : record.maleDir;
  const files = new Map<string, string>();

  files.set("shadow", data.defaults.shadow);
  files.set("base", record.base ?? data.defaults.base);

  if (!record.nude) {
    files.set("body_lower", record.lowerUnderwear ?? data.defaults.lowerUnderwear);
    files.set("body_upper", record.upperUnderwear ?? data.defaults.upperUnderwear);
    if (record.headUnderwear) files.set("head_underwear", record.headUnderwear);
  }

  const equipment = props.characterClass ? data.classes[props.characterClass] : undefined;
  for (const layer of equipment ?? []) {
    // Equipment replaces the underwear at the same role (robe over shirt).
    files.set(layer.role, layer.file);
  }

  const layers: AvatarLayer[] = [];
  for (const role of data.layerOrder) {
    const file = files.get(role);
    if (!file) continue;
    layers.push({
      role,
      candidates: imageCandidates(data, dir, file, pack),
    });
  }
  return layers;
}

/** Class icon slugs come from `class_icons[*].slug`; unknown names derive one. */
export function classIconCandidates(
  characterClass: string | null | undefined,
  data: AvatarDollData = DEFAULT_AVATAR_DOLLS,
): string[] {
  const fallback = staticImageUrl(`/images/${data.defaults.iconFallback}`);
  if (!characterClass) return [fallback];
  const slug =
    data.classIcons[characterClass] ??
    characterClass
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "_")
      .replace(/^_+|_+$/g, "");
  if (!slug) return [fallback];
  return [
    staticImageUrl(`/images/class-icons/${slug}_128_bg.png`),
    staticImageUrl(`/images/class-icons/${slug}_32_bg.png`),
    fallback,
  ];
}

/**
 * Share of doll layers that may fail before the avatar falls back to the class
 * icon. Doll layers are backend-served, so an unreachable backend exhausts every
 * layer; a single missing sprite stays a harmless hole in the doll.
 */
const LAYER_FAILURE_LIMIT = 0.2;

function LayerImage({
  candidates,
  onExhausted,
}: {
  candidates: readonly string[];
  onExhausted: () => void;
}) {
  const [index, setIndex] = useState(0);
  if (index >= candidates.length) return null;
  return (
    <img
      className="character-avatar__layer"
      src={dollImageUrl(candidates[index])}
      alt=""
      aria-hidden="true"
      draggable={false}
      onError={() => {
        const next = index + 1;
        setIndex(next);
        if (next >= candidates.length) onExhausted();
      }}
    />
  );
}

function FallbackIcon({ candidates }: { candidates: readonly string[] }) {
  const [index, setIndex] = useState(0);
  if (index >= candidates.length) return null;
  return (
    <img
      className="character-avatar__fallback"
      src={candidates[index]}
      alt=""
      aria-hidden="true"
      draggable={false}
      onError={() => setIndex((current) => current + 1)}
    />
  );
}

function AvatarLayers({
  layers,
  characterClass,
  data,
}: {
  layers: readonly AvatarLayer[];
  characterClass: string | null | undefined;
  data: AvatarDollData;
}) {
  const [failed, setFailed] = useState<readonly string[]>([]);
  const failureLimit = Math.floor(layers.length * LAYER_FAILURE_LIMIT);

  if (failed.length > failureLimit) {
    return <FallbackIcon candidates={classIconCandidates(characterClass, data)} />;
  }

  return (
    <>
      {layers.map((layer) => (
        <LayerImage
          key={layer.role}
          candidates={layer.candidates}
          onExhausted={() =>
            setFailed((current) =>
              current.includes(layer.role) ? current : [...current, layer.role],
            )
          }
        />
      ))}
    </>
  );
}

export function CharacterAvatar({
  race,
  subrace,
  characterClass,
  sex = "Male",
  layers,
  data,
  size,
  label,
}: CharacterAvatarProps) {
  const resolvedData = data ?? DEFAULT_AVATAR_DOLLS;
  const importedLayers = buildImportedAvatarLayers(layers);
  const generatedLayers = buildAvatarLayers({
    race,
    subrace,
    characterClass,
    sex,
    data: resolvedData,
  });
  const avatarLayers =
    importedLayers.length > 0 ? importedLayers : generatedLayers;
  const derivedLabel = [subrace || race, characterClass]
    .filter(Boolean)
    .join(" ")
    .trim();
  const description = label ?? (derivedLabel || "Character avatar");
  const style =
    typeof size === "number"
      ? ({ "--character-avatar-size": `${size}px` } as CSSProperties)
      : undefined;
  // Remount the stateful layers when the identity changes so an exhausted
  // 404 fallback chain cannot hide a layer for the next race/class.
  const identityKey = [race, subrace, characterClass, sex, layers?.join("|")]
    .join("|");

  return (
    <span className="character-avatar" role="img" aria-label={description} style={style}>
      {avatarLayers.length > 0 ? (
        <AvatarLayers
          key={identityKey}
          layers={avatarLayers}
          characterClass={characterClass}
          data={resolvedData}
        />
      ) : (
        <FallbackIcon
          key={identityKey}
          candidates={classIconCandidates(characterClass, resolvedData)}
        />
      )}
    </span>
  );
}
