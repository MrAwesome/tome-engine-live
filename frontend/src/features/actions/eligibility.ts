/**
 * Permanent-action availability and carried-item stats.
 *
 * Contract: `docs/builder-contract.md` §CharacterOp/§Catalog; plan §6.7, §7.7,
 * §7.8. The dialog is one-way: once an action is present in the op log (or the
 * imported `base` items) it is reported as completed and cannot be re-applied.
 */

import type { CharacterDoc, Stat } from "../../lib/types";
import type {
  CarrierStats,
  PermanentAction,
  PermanentActionAvailability,
  PermanentActionsCatalog,
} from "./types";

export interface PermanentActionGroup {
  id: string;
  title: string;
  actions: readonly PermanentAction[];
}

export const PERMANENT_ACTION_GROUPS: readonly PermanentActionGroup[] = [
  {
    id: "antimagic",
    title: "Antimagic",
    actions: ["antimagic", "antimagic_adept"],
  },
  {
    id: "heart",
    title: "Heart of the Sandworm Queen",
    actions: ["heart", "corrupt_heart", "corrupted_heart"],
  },
  {
    id: "elixirs",
    title: "Elixirs of the Brotherhood",
    actions: [
      "elixir_focus",
      "elixir_foundations",
      "elixir_brawn",
      "elixir_stoneskin",
      "elixir_fox",
      "elixir_avoidance",
      "elixir_precision",
      "elixir_mysticism",
      "elixir_savior",
      "elixir_mastery",
      "elixir_explosive_force",
      "elixir_serendipity",
    ],
  },
  {
    id: "wyrm-bile",
    title: "Wyrm Bile",
    actions: ["wyrm_bile"],
  },
  {
    id: "orbs",
    title: "Orbs of Command",
    actions: [
      "orb_undeath",
      "orb_dragon",
      "orb_elements",
      "orb_destruction",
    ],
  },
];

/** Catalog `permanentItems` ids carried by the four Orb of Command actions. */
export const ORB_ACTION_ITEMS: Readonly<
  Partial<Record<PermanentAction, string>>
> = Object.freeze({
  orb_undeath: "ORB_UNDEATH",
  orb_dragon: "ORB_DRAGON",
  orb_elements: "ORB_ELEMENTS",
  orb_destruction: "ORB_DESTRUCTION",
});

const ARCANE_CATEGORY_TYPES = new Set([
  "spell",
  "corruption",
  "celestial",
  "chronomancy",
]);

const STAT_LABELS: Record<Stat, string> = {
  str: "Str",
  dex: "Dex",
  mag: "Mag",
  wil: "Wil",
  cun: "Cun",
  con: "Con",
  lck: "Lck",
};

export function permanentActionEntry(
  catalog: PermanentActionsCatalog,
  action: PermanentAction,
) {
  return catalog.permanentActions.find((entry) => entry.id === action);
}

function hasPermanentOp(doc: CharacterDoc, action: PermanentAction): boolean {
  return doc.ops.some(
    (op) => op.op === "permanent_action" && op.action === action,
  );
}

function hasAntimagic(doc: CharacterDoc): boolean {
  return (
    doc.toggles.antimagic ||
    hasPermanentOp(doc, "antimagic") ||
    hasPermanentOp(doc, "antimagic_adept")
  );
}

/**
 * Catalog copy still carries the obsolete "Antimagic Brotherhood" faction name.
 * Replace it at the display/output boundary until the fixture is regenerated.
 */
export function permanentActionCopy(text: string): string {
  return text.replace(
    /\b(?:the )?Antimagic Brotherhood\b/gi,
    "the antimagic path",
  );
}

/** Antimagic Adept is only meaningful once the character has joined antimagic. */
export function isPermanentActionVisible(
  action: PermanentAction,
  doc: CharacterDoc | null,
): boolean {
  if (action === "antimagic_adept") return doc?.toggles.antimagic === true;
  return true;
}

function knownCategoryIds(doc: CharacterDoc): Set<string> {
  const known = new Set<string>();
  for (const [id, entry] of Object.entries(doc.base.talents_types)) {
    if (entry.known) known.add(id);
  }
  // Ops replay on top of base; keep availability in step with learnt categories.
  for (const op of doc.ops) {
    if (op.op === "learn_category") known.add(op.id);
    if (op.op === "unlearn_category") known.delete(op.id);
  }
  return known;
}

function categoryType(
  catalog: PermanentActionsCatalog,
  categoryId: string,
): string {
  return (
    catalog.categories.find((category) => category.id === categoryId)?.type ??
    categoryId.split("/")[0] ??
    ""
  );
}

/**
 * Known arcane categories, kept for callers that display arcane investment.
 * They no longer block antimagic eligibility.
 */
export function arcaneKnowledgeCategoryIds(
  doc: CharacterDoc,
  catalog: PermanentActionsCatalog,
): string[] {
  return [...knownCategoryIds(doc)].filter((id) =>
    ARCANE_CATEGORY_TYPES.has(categoryType(catalog, id)),
  );
}

export function isUndeadCharacter(
  doc: CharacterDoc,
  catalog: PermanentActionsCatalog,
): boolean {
  if (doc.identity.race.toLowerCase() === "undead") return true;
  const race = catalog.races.find(
    (entry) => entry.name === doc.identity.race,
  );
  const subrace = race?.subraces.find(
    (entry) => entry.name === doc.identity.subrace,
  );
  return subrace?.undead === true;
}

export function carrierStatsForAction(
  catalog: PermanentActionsCatalog,
  action: PermanentAction,
): CarrierStats {
  const itemId = ORB_ACTION_ITEMS[action];
  if (!itemId) return {};
  const item = catalog.permanentItems.find((entry) => entry.id === itemId);
  return item ? { ...item.carrierStats } : {};
}

export function formatCarrierStats(stats: CarrierStats): string {
  return (Object.entries(stats) as Array<[Stat, number]>)
    .filter(([, value]) => value !== 0)
    .map(([stat, value]) => `${value > 0 ? "+" : ""}${value} ${STAT_LABELS[stat]}`)
    .join(", ");
}

type AvailabilityExtras = Partial<
  Omit<PermanentActionAvailability, "action">
>;

function disabled(
  action: PermanentAction,
  reason: string,
  extras: AvailabilityExtras = {},
): PermanentActionAvailability {
  return {
    action,
    enabled: false,
    completed: extras.completed ?? false,
    reason: extras.reason ?? reason,
    carrierStats: extras.carrierStats ?? {},
    itemId: extras.itemId ?? null,
  };
}

export function getPermanentActionAvailability(
  action: PermanentAction,
  doc: CharacterDoc | null,
  catalog: PermanentActionsCatalog,
): PermanentActionAvailability {
  const carrierStats = carrierStatsForAction(catalog, action);
  const itemId = ORB_ACTION_ITEMS[action] ?? null;
  const extras = { carrierStats, itemId };

  if (!doc) {
    return disabled(action, "Load a character before using permanent actions.", extras);
  }

  const completedReason = "Already used. Permanent actions cannot be undone.";

  switch (action) {
    case "heart": {
      const completed =
        hasPermanentOp(doc, "heart") ||
        doc.toggles.heart === "eaten" ||
        doc.toggles.heart === "corrupted_eaten";
      if (completed) {
        return disabled(action, completedReason, { ...extras, completed: true });
      }
      if (doc.toggles.heart === "corrupted") {
        return disabled(
          action,
          "The heart has been corrupted. Eat the corrupted heart instead.",
          extras,
        );
      }
      break;
    }
    case "corrupt_heart": {
      const completed =
        hasPermanentOp(doc, "corrupt_heart") ||
        doc.toggles.heart === "corrupted" ||
        doc.toggles.heart === "corrupted_eaten";
      if (completed) {
        return disabled(action, completedReason, { ...extras, completed: true });
      }
      if (doc.toggles.heart === "eaten") {
        return disabled(
          action,
          "The heart has already been eaten and cannot be corrupted.",
          extras,
        );
      }
      break;
    }
    case "corrupted_heart": {
      const completed =
        hasPermanentOp(doc, "corrupted_heart") ||
        doc.toggles.heart === "corrupted_eaten";
      if (completed) {
        return disabled(action, completedReason, { ...extras, completed: true });
      }
      if (doc.toggles.heart !== "corrupted") {
        return disabled(action, "Corrupt the heart first.", extras);
      }
      break;
    }
    case "elixir_focus":
    case "elixir_foundations":
    case "elixir_brawn":
    case "elixir_stoneskin":
    case "elixir_fox":
    case "elixir_avoidance":
    case "elixir_precision":
    case "elixir_mysticism":
    case "elixir_savior":
    case "elixir_mastery":
    case "elixir_explosive_force":
    case "elixir_serendipity": {
      const completed = doc.toggles[action] || hasPermanentOp(doc, action);
      if (completed) {
        return disabled(action, completedReason, { ...extras, completed: true });
      }
      break;
    }
    case "wyrm_bile": {
      if (hasPermanentOp(doc, "wyrm_bile")) {
        return disabled(action, completedReason, { ...extras, completed: true });
      }
      break;
    }
    case "antimagic": {
      if (hasAntimagic(doc)) {
        return disabled(action, "Already joined the antimagic path.", {
          ...extras,
          completed: true,
        });
      }
      if (doc.level < 10) {
        return disabled(
          action,
          `Requires level 10 or higher (current level ${doc.level}).`,
          extras,
        );
      }
      if (isUndeadCharacter(doc, catalog)) {
        return disabled(
          action,
          "Undead characters cannot join the antimagic path.",
          extras,
        );
      }
      break;
    }
    case "antimagic_adept": {
      if (doc.toggles.antimagic_adept || hasPermanentOp(doc, "antimagic_adept")) {
        return disabled(action, "Already gained the Antimagic Adept benefits.", {
          ...extras,
          completed: true,
        });
      }
      if (!doc.toggles.antimagic) {
        return disabled(
          action,
          "Join the antimagic path before taking Antimagic Adept.",
          extras,
        );
      }
      break;
    }
    case "orb_undeath":
    case "orb_dragon":
    case "orb_elements":
    case "orb_destruction": {
      const completed =
        hasPermanentOp(doc, action) ||
        (itemId !== null && doc.base.permanent_items.includes(itemId));
      if (completed) {
        return disabled(action, "Already carried as a permanent item.", {
          ...extras,
          completed: true,
        });
      }
      break;
    }
    default:
      break;
  }

  return {
    action,
    enabled: true,
    completed: false,
    reason: null,
    carrierStats,
    itemId,
  };
}
