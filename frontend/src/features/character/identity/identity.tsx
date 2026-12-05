/**
 * Shared character identity header.
 *
 * Contract: `docs/builder-contract.md` §Character identity view. This is a
 * derived display shape: callers pass a `CharacterDoc`, a saved summary, or a
 * preset id, never a stored identity field. Create, import, saved, and preset
 * surfaces use the same title/name/line/icon markup.
 */

import { useEffect, useState } from "react";

import type { CharacterSummary } from "../../../db/index";
import { classIconCandidates } from "../avatar/avatar";
import { staticImageUrl } from "../../../lib/assets";
import type {
  CharacterDoc,
  CharacterIdentityView,
  CharacterSource,
  PresetId,
} from "../../../lib/types";
import "./identity.css";

const UNNAMED = "Unnamed character";

const PRESET_VALUES: Record<
  PresetId,
  { label: string; level: number }
> = {
  early: { label: "Early preset", level: 10 },
  mid: { label: "Mid preset", level: 25 },
  late: { label: "Late preset", level: 50 },
};

const FALLBACK_ICON = staticImageUrl(
  "/images/class-icons/unknown_32_bg.png",
);

function clean(value: string | null | undefined): string {
  const trimmed = value?.trim() ?? "";
  return trimmed && trimmed !== "None" ? trimmed : "";
}

function identityWords(
  values: Array<string | null | undefined>,
): string[] {
  const words = values.flatMap((value) =>
    clean(value).split(/\s+/).filter(Boolean),
  );
  return words.filter(
    (word, index) =>
      index === 0 || words[index - 1].toLowerCase() !== word.toLowerCase(),
  );
}

/** `Level 50 · Cornac Adventurer`, omitting empty or `None` name parts. */
export function formatIdentityLine(
  level: number,
  race: string | null | undefined,
  subrace: string | null | undefined,
  characterClass: string | null | undefined,
  subclass: string | null | undefined,
): string {
  const identity = identityWords([
    race,
    subrace,
    characterClass,
    subclass,
  ]).join(" ");
  return identity ? `Level ${level} · ${identity}` : `Level ${level}`;
}

function classWords(doc: CharacterDoc): string {
  return clean(doc.identity.subclass) || clean(doc.identity.class) || "Unknown class";
}

function classIcon(doc: CharacterDoc): CharacterIdentityView["icon"] {
  const characterClass = clean(doc.identity.subclass) || clean(doc.identity.class);
  return {
    src: classIconCandidates(characterClass || undefined)[0],
    alt: classWords(doc),
  };
}

function sourceOfOrigin(origin: CharacterDoc["origin"]): CharacterSource {
  switch (origin) {
    case "vault":
      return "imported";
    case "saved":
      return "saved";
    case "preset":
    case "new":
    default:
      return "created";
  }
}

function fallbackDocName(doc: CharacterDoc): string {
  const name = doc.name.trim();
  if (name) return name;
  if (doc.origin === "vault") {
    const rawLabel = doc.vault?.raw_label.trim();
    if (rawLabel) return rawLabel;
  }
  return UNNAMED;
}

/** Identity for any character document, including a started preset. */
export function identityForDocument(doc: CharacterDoc): CharacterIdentityView {
  return {
    source: sourceOfOrigin(doc.origin),
    id: doc.id,
    name: fallbackDocName(doc),
    level: doc.level,
    identityLine: formatIdentityLine(
      doc.level,
      doc.identity.race,
      doc.identity.subrace,
      doc.identity.class,
      doc.identity.subclass,
    ),
    icon: classIcon(doc),
  };
}

/** Identity for a browsed preset before it is started. Creates no document. */
export function identityForPreset(preset: PresetId): CharacterIdentityView {
  const values = PRESET_VALUES[preset];
  return {
    source: "preset",
    id: null,
    name: values.label,
    level: values.level,
    identityLine: formatIdentityLine(
      values.level,
      "Cornac",
      null,
      "Adventurer",
      null,
    ),
    // No preset art ships yet. The component renders the tier monogram.
    icon: {
      src: "",
      alt: values.label,
    },
  };
}

/**
 * Identity for a saved-list row. The summary deliberately carries no race or
 * class, so the line stays `Level <n>` rather than inventing them.
 */
export function identityForSavedSummary(
  summary: CharacterSummary,
): CharacterIdentityView {
  return {
    source: sourceOfOrigin(summary.origin),
    id: summary.id,
    name: summary.name.trim() || UNNAMED,
    level: summary.level,
    identityLine: `Level ${summary.level}`,
    icon: {
      src: FALLBACK_ICON,
      alt: "Unknown class",
    },
  };
}

function presetMonogram(name: string): string {
  return name.trim().charAt(0).toUpperCase() || "?";
}

function IdentityIcon({
  view,
}: {
  view: CharacterIdentityView;
}) {
  if (view.source === "preset") {
    return (
      <span
        className="character-identity__icon character-identity__icon--monogram"
        role="img"
        aria-label={view.icon.alt}
      >
        {presetMonogram(view.name)}
      </span>
    );
  }
  return <IdentityImage src={view.icon.src} alt={view.icon.alt} />;
}

function IdentityImage({ src, alt }: CharacterIdentityView["icon"]) {
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    setFailed(false);
  }, [src]);

  return (
    <img
      className="character-identity__icon"
      src={failed ? FALLBACK_ICON : src}
      alt={alt}
      width={48}
      height={48}
      draggable={false}
      onError={() => setFailed(true)}
    />
  );
}

export interface CharacterIdentityProps {
  view: CharacterIdentityView;
  /** Defaults to a paragraph; screens can promote the name to a heading. */
  heading?: "h1" | "h2" | "h3" | "p";
  headingId?: string;
  className?: string;
}

export function CharacterIdentity({
  view,
  heading = "p",
  headingId,
  className,
}: CharacterIdentityProps) {
  const Heading = heading;
  const classes = ["character-identity", className].filter(Boolean).join(" ");
  return (
    <div
      className={classes}
      data-source={view.source}
      data-identity-id={view.id ?? undefined}
    >
      <IdentityIcon view={view} />
      <div className="character-identity__text">
        <Heading id={headingId} className="character-identity__name">
          {view.name}
        </Heading>
        <p className="character-identity__line">{view.identityLine}</p>
      </div>
    </div>
  );
}
