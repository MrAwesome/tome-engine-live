/**
 * Created-character avatar (T4.15).
 *
 * Renders the Birther's back-to-front doll layers from `/images/gfx-<pack>/...`.
 * `DEFAULT_AVATAR_DOLLS` is derived directly from `backend/data/birth_dolls.json`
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
 * - Image packs and roots are derived from source metadata, so new addons do
 *   not need frontend table edits.
 */

import { useState, type CSSProperties } from "react";

import birthDollsJson from "../../../../../backend/data/birth_dolls.json";
import { dollImageUrl, staticImageUrl } from "../../../lib/assets";
import "./avatar.css";

export type AvatarSex = "Male" | "Female";

/** Image pack keys are derived from birth-data source metadata. */
export type AvatarImagePack = string;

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

interface BirthDollSubraceJson {
  source: string;
  moddable_tile: { male?: string | null; female?: string | null };
  base_image: string;
  lower_underwear: string;
  upper_underwear: string;
  head_underwear?: string | null;
  nude?: boolean;
  sexless?: boolean;
}

interface BirthDollsJson {
  layer_order: string[];
  defaults: {
    shadow: string;
    base: string;
    lower_underwear: string;
    upper_underwear: string;
    icon_fallback: string;
  };
  sources: {
    race_files?: string[];
    class_files?: string[];
    attachments?: string[];
    resolvers?: string[];
  };
  race_dolls: Record<
    string,
    { source?: string; subraces: Record<string, BirthDollSubraceJson> }
  >;
  orphan_subraces: Record<string, BirthDollSubraceJson>;
  class_icons: Record<string, { slug: string }>;
  class_equipment: Record<
    string,
    { layers: { role: string; tile: string }[] }
  >;
}

const ADDON_SOURCE_RE = /(?:^|\/)game\/addons\/([^/]+)(?:\/|$)/;
const ADDON_PACK_ALIASES: Record<string, string> = {
  "ashes-urhrok": "ashes",
};

function packFromAddonDir(dirName: string): string {
  const shortName = dirName.replace(/^tome-/, "");
  return ADDON_PACK_ALIASES[shortName] ?? shortName.split("-")[0];
}

/** Derive the image pack key from a `birth_dolls.json` source path. */
export function imagePackForSource(
  source: string | null | undefined,
): AvatarImagePack {
  if (!source) return "tome";
  const match = source.match(ADDON_SOURCE_RE);
  return match ? packFromAddonDir(match[1]) : "tome";
}

/** Pack root used by `scripts/sync-images.py` and the backend image server. */
export function imagePackRoot(pack: AvatarImagePack): string {
  return `/images/gfx-${pack}/shockbolt`;
}

function projectSubrace(raw: BirthDollSubraceJson): AvatarDollSubrace {
  return {
    maleDir: raw.moddable_tile.male ?? raw.moddable_tile.female ?? "",
    femaleDir: raw.moddable_tile.female ?? raw.moddable_tile.male ?? "",
    base: raw.base_image,
    lowerUnderwear: raw.lower_underwear,
    upperUnderwear: raw.upper_underwear,
    ...(raw.head_underwear ? { headUnderwear: raw.head_underwear } : {}),
    nude: Boolean(raw.nude),
    sexless: Boolean(raw.sexless),
    pack: imagePackForSource(raw.source),
  };
}

function collectPacks(raw: BirthDollsJson): AvatarImagePack[] {
  const addonDirs = new Set<string>();
  const consider = (source: string | undefined) => {
    const match = source?.match(ADDON_SOURCE_RE);
    if (match) addonDirs.add(match[1]);
  };
  for (const source of [
    ...(raw.sources.race_files ?? []),
    ...(raw.sources.class_files ?? []),
    ...(raw.sources.attachments ?? []),
    ...(raw.sources.resolvers ?? []),
  ]) {
    consider(source);
  }
  for (const race of Object.values(raw.race_dolls)) {
    consider(race.source);
    for (const subrace of Object.values(race.subraces)) consider(subrace.source);
  }
  for (const orphan of Object.values(raw.orphan_subraces)) {
    consider(orphan.source);
  }
  const packs = ["tome"];
  for (const dirName of Array.from(addonDirs).sort()) {
    const pack = packFromAddonDir(dirName);
    if (!packs.includes(pack)) packs.push(pack);
  }
  return packs;
}

function buildAvatarDollData(raw: BirthDollsJson): AvatarDollData {
  const races: Record<string, AvatarDollRace> = {};
  for (const [raceName, race] of Object.entries(raw.race_dolls)) {
    const subraces: Record<string, AvatarDollSubrace> = {};
    for (const [subraceName, subrace] of Object.entries(race.subraces)) {
      subraces[subraceName] = projectSubrace(subrace);
    }
    const pack = imagePackForSource(race.source);
    races[raceName] = pack === "tome" ? { subraces } : { pack, subraces };
  }

  const orphanSubraces: Record<string, AvatarDollSubrace> = {};
  for (const [name, orphan] of Object.entries(raw.orphan_subraces)) {
    orphanSubraces[name] = projectSubrace(orphan);
  }

  const classes: Record<string, readonly AvatarDollLayer[]> = {};
  for (const [name, equipment] of Object.entries(raw.class_equipment)) {
    classes[name] = equipment.layers.map((layer) => ({
      role: layer.role,
      file: layer.tile,
    }));
  }

  const classIcons: Record<string, string> = {};
  for (const [name, icon] of Object.entries(raw.class_icons)) {
    classIcons[name] = icon.slug;
  }

  return {
    layerOrder: raw.layer_order,
    defaults: {
      shadow: raw.defaults.shadow,
      base: raw.defaults.base,
      lowerUnderwear: raw.defaults.lower_underwear,
      upperUnderwear: raw.defaults.upper_underwear,
      iconFallback: raw.defaults.icon_fallback,
    },
    packs: collectPacks(raw),
    races,
    orphanSubraces,
    classes,
    classIcons,
  };
}

const BIRTH_DOLLS = birthDollsJson as unknown as BirthDollsJson;

/** Derived directly from `backend/data/birth_dolls.json` (no hand tables). */
export const DEFAULT_AVATAR_DOLLS: AvatarDollData =
  buildAvatarDollData(BIRTH_DOLLS);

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
  /** Override the generated projection with a full `birth_dolls.json` slice. */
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
    candidates.push(`${imagePackRoot(pack)}/player/${dir}/${file}`);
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
