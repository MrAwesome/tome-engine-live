/**
 * Pure sheet helpers (T2.7).
 *
 * Contract: `docs/builder-contract.md` §Snapshot/§CharacterDoc. Plan §6.4, §7.3.
 * Nothing here imports another feature: callers pass a `CharacterDoc` and a
 * `Snapshot`; the store remains the only mutation authority.
 */

import type { CharacterDoc, Snapshot, Stat } from "../../lib/types";

export const STAT_IDS = [
  "str",
  "dex",
  "mag",
  "wil",
  "cun",
  "con",
  "lck",
] as const satisfies readonly Stat[];

export const STAT_LABELS: Record<Stat, string> = {
  str: "Strength",
  dex: "Dexterity",
  mag: "Magic",
  wil: "Willpower",
  cun: "Cunning",
  con: "Constitution",
  lck: "Luck",
};

export const POOL_IDS = [
  "stats",
  "class",
  "generic",
  "category",
  "prodigy",
] as const;

export type PoolId = (typeof POOL_IDS)[number];

export const POOL_LABELS: Record<PoolId, string> = {
  stats: "Stat points",
  class: "Class points",
  generic: "Generic points",
  category: "Category points",
  prodigy: "Prodigy points",
};

export const DAMAGE_TYPE_IDS = [
  "ACID",
  "ARCANE",
  "BLIGHT",
  "COLD",
  "DARKNESS",
  "FIRE",
  "LIGHT",
  "LIGHTNING",
  "MIND",
  "NATURE",
  "PHYSICAL",
  "TEMPORAL",
] as const;

export interface DerivedFieldSpec {
  id: string;
  label: string;
  suffix?: string;
}

/** Scalar attack values with flat override keys (contract §CharacterOp). */
export const ATTACK_FIELDS: readonly DerivedFieldSpec[] = [
  { id: "attack", label: "Accuracy" },
  { id: "attack_ranged", label: "Ranged accuracy" },
  { id: "physicalpower", label: "Physical power" },
  { id: "spellpower", label: "Spell power" },
  { id: "mindpower", label: "Mind power" },
  { id: "steampower", label: "Steam power" },
  { id: "physical_crit", label: "Physical crit", suffix: "%" },
  { id: "spell_crit", label: "Spell crit", suffix: "%" },
  { id: "mind_crit", label: "Mind crit", suffix: "%" },
];

/** Scalar defense values with flat override keys (contract §CharacterOp). */
export const DEFENSE_FIELDS: readonly DerivedFieldSpec[] = [
  { id: "defense", label: "Defense" },
  { id: "ranged_defense", label: "Ranged defense" },
  { id: "armor", label: "Armor" },
  { id: "armor_hardiness", label: "Armor hardiness", suffix: "%" },
  { id: "fatigue", label: "Fatigue", suffix: "%" },
  { id: "physical_save", label: "Physical save" },
  { id: "spell_save", label: "Spell save" },
  { id: "mental_save", label: "Mental save" },
];

export interface VitalRow {
  id: string;
  label: string;
  current: number;
  max: number | null;
  percentage: number | null;
}

const VITAL_DEFS: ReadonlyArray<{
  id: string;
  label: string;
  current: string;
  max?: string;
}> = [
  { id: "life", label: "Life", current: "life", max: "max_life" },
  { id: "mana", label: "Mana", current: "mana", max: "max_mana" },
  { id: "stamina", label: "Stamina", current: "stamina", max: "max_stamina" },
  { id: "equilibrium", label: "Equilibrium", current: "equilibrium" },
  { id: "psi", label: "Psi", current: "psi", max: "max_psi" },
  { id: "positive", label: "Positive", current: "positive", max: "max_positive" },
  { id: "negative", label: "Negative", current: "negative", max: "max_negative" },
  { id: "vim", label: "Vim", current: "vim", max: "max_vim" },
  { id: "hate", label: "Hate", current: "hate", max: "max_hate" },
  { id: "paradox", label: "Paradox", current: "paradox" },
  { id: "soul", label: "Souls", current: "soul", max: "max_soul" },
  { id: "steam", label: "Steam", current: "steam", max: "max_steam" },
  { id: "insanity", label: "Insanity", current: "insanity", max: "max_insanity" },
];

export const ORB_ITEMS = [
  { id: "ORB_UNDEATH", name: "Orb of Undeath" },
  { id: "ORB_DRAGON", name: "Orb of Dragonkind" },
  { id: "ORB_ELEMENTS", name: "Orb of Elements" },
  { id: "ORB_DESTRUCTION", name: "Orb of Destruction" },
] as const;

export const PERMANENT_ITEM_LABELS: Record<string, string> = {
  ORB_UNDEATH: "Orb of Undeath",
  ORB_DRAGON: "Orb of Dragonkind",
  ORB_ELEMENTS: "Orb of Elements",
  ORB_DESTRUCTION: "Orb of Destruction",
  WYRM_BILE: "Wyrm Bile",
  HEART: "Heart of the Sandworm Queen",
  CORRUPTED_HEART: "Corrupted Heart of the Sandworm Queen",
};

export function readRecord(
  source: Record<string, unknown> | undefined,
  key: string,
): Record<string, unknown> {
  const value = source?.[key];
  return typeof value === "object" && value !== null && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : {};
}

export function readNumber(
  source: Record<string, unknown> | undefined,
  key: string,
  fallback = 0,
): number {
  const value = source?.[key];
  return typeof value === "number" && Number.isFinite(value) ? value : fallback;
}

function readOptionalNumber(
  source: Record<string, unknown> | undefined,
  key: string,
): number | null {
  const value = source?.[key];
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

export function formatSheetNumber(value: number): string {
  if (!Number.isFinite(value)) return "—";
  const rounded = Math.round(value * 100) / 100;
  return Object.is(rounded, -0) ? "0" : String(rounded);
}

export function formatKeyLabel(key: string): string {
  return key
    .toLowerCase()
    .split(/[_-]+/)
    .filter(Boolean)
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
}

export function parseNumberInput(text: string): number | null {
  const normalized = text.trim().replace(/,/g, "");
  if (!normalized) return null;
  const value = Number(normalized);
  return Number.isFinite(value) ? value : null;
}

export function derivedNumber(
  snapshot: Snapshot | null,
  id: string,
  fallback = 0,
): number {
  return readNumber(snapshot?.context.derived, id, fallback);
}

function optionalDerivedNumber(
  snapshot: Snapshot | null,
  id: string,
): number | null {
  return readOptionalNumber(snapshot?.context.derived, id);
}

export function playerNumber(
  snapshot: Snapshot | null,
  id: string,
  fallback = 0,
): number {
  return readNumber(snapshot?.context.player, id, fallback);
}

/** Read an optional raw player field without inventing a zero. */
export function optionalPlayerNumber(
  snapshot: Snapshot | null,
  id: string,
): number | null {
  return readOptionalNumber(snapshot?.context.player, id);
}

export function derivedOverride(
  doc: CharacterDoc,
  id: string,
): number | null {
  const value = doc.overrides.derived[id];
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function vaultAnchorNumber(doc: CharacterDoc, id: string): number | null {
  return readOptionalNumber(doc.vaultDerived?.anchor, id);
}

function vaultBaselineNumber(doc: CharacterDoc, id: string): number | null {
  return readOptionalNumber(doc.vaultDerived?.baseline ?? undefined, id);
}

export type AttributeValueSource = "manual" | "computed" | "default" | "unknown";

export interface AttributeFieldSpec {
  id: string;
  label: string;
  /** Display value is raw * scale; commit stores display / scale. */
  scale?: number;
  suffix?: string;
  /** Engine default used when an older snapshot omits the field. */
  fallback?: number;
  min?: number;
  max?: number;
  integer?: boolean;
  step?: number | "any";
  hint?: string;
}

export interface ResolvedAttribute {
  computed: number | null;
  override: number | null;
  value: number | null;
  source: AttributeValueSource;
}

export function playerAttributeOverride(
  doc: CharacterDoc,
  id: string,
): number | null {
  const value = doc.overrides.player?.[id];
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

/** Resolve one raw actor attribute (life_regen, speeds, vision, ...). */
export function resolvedPlayerAttribute(
  doc: CharacterDoc,
  snapshot: Snapshot | null,
  id: string,
  fallback?: number,
): ResolvedAttribute {
  const computed = snapshot ? optionalPlayerNumber(snapshot, id) : null;
  const override = playerAttributeOverride(doc, id);

  if (override !== null) {
    return { computed, override, value: override, source: "manual" };
  }
  if (computed !== null) {
    return { computed, override: null, value: computed, source: "computed" };
  }
  if (snapshot && fallback !== undefined) {
    return { computed: null, override: null, value: fallback, source: "default" };
  }
  return { computed: null, override: null, value: null, source: "unknown" };
}

export function effectiveLifeRegen(
  doc: CharacterDoc,
  snapshot: Snapshot | null,
): number | null {
  const regen = resolvedPlayerAttribute(doc, snapshot, "life_regen", 0.25).value;
  const healing = resolvedPlayerAttribute(
    doc,
    snapshot,
    "healing_factor",
    1,
  ).value;
  const cap = resolvedPlayerAttribute(
    doc,
    snapshot,
    "healing_factor_max",
    2.5,
  ).value;
  if (regen === null || healing === null || cap === null) return null;
  return regen * Math.min(Math.max(healing, 0), Math.max(cap, 0));
}

export type DerivedValueSource = "manual" | "vault" | "computed" | "unknown";

export interface ResolvedDerived {
  /** Current engine value; null when the snapshot has no finite value. */
  computed: number | null;
  /** Explicit manual override only, not a vault anchor. */
  override: number | null;
  /** Imported vault value, or null. */
  anchor: number | null;
  /** Engine value captured at import, or null before the baseline loads. */
  baseline: number | null;
  value: number | null;
  source: DerivedValueSource;
}

/**
 * Resolve one scalar derived field.
 *
 * Imported vault values are anchors, not frozen overrides: the displayed value
 * is `anchor + (current engine value - engine value at import)`. Until the
 * import baseline arrives the current computed engine value is shown, so a
 * later talent change cannot leave a stale anchor. Missing values stay `null`
 * so the sheet can render “Unknown” instead of a fake zero.
 */
export function resolvedDerived(
  doc: CharacterDoc,
  snapshot: Snapshot | null,
  id: string,
): ResolvedDerived {
  const computed = optionalDerivedNumber(snapshot, id);
  const override = derivedOverride(doc, id);
  const anchor = vaultAnchorNumber(doc, id);
  const baseline = vaultBaselineNumber(doc, id);

  if (override !== null) {
    return { computed, override, anchor, baseline, value: override, source: "manual" };
  }
  if (anchor !== null) {
    // A missing baseline must not freeze the imported number after later talent
    // changes. Use the current engine value until the import baseline arrives.
    const value =
      baseline !== null && computed !== null
        ? anchor + (computed - baseline)
        : computed ?? anchor;
    return { computed, override: null, anchor, baseline, value, source: "vault" };
  }
  if (computed !== null) {
    return {
      computed,
      override: null,
      anchor: null,
      baseline: null,
      value: computed,
      source: "computed",
    };
  }
  return {
    computed: null,
    override: null,
    anchor: null,
    baseline: null,
    value: null,
    source: "unknown",
  };
}

function numericRecord(
  source: Record<string, unknown> | undefined,
  key: string,
): Record<string, number> {
  const record = readRecord(source, key);
  return Object.fromEntries(
    Object.entries(record).flatMap(([id, value]) =>
      typeof value === "number" && Number.isFinite(value)
        ? [[id, value]]
        : [],
    ),
  );
}

/**
 * Resolve a nested derived map (`resists`, `damage_increase`, …).
 *
 * Vault anchors and their import baselines are adjusted per entry. A key that
 * only exists in the current engine snapshot is shown when non-zero; absent
 * imported entries never become a fabricated `0`.
 */
export function resolvedDerivedMap(
  doc: CharacterDoc,
  snapshot: Snapshot | null,
  key: string,
): Array<{ id: string; value: number }> {
  const computed = numericRecord(snapshot?.context.derived, key);
  const anchor = numericRecord(doc.vaultDerived?.anchor, key);
  const baseline = numericRecord(doc.vaultDerived?.baseline ?? undefined, key);
  const ids = new Set([
    ...Object.keys(anchor),
    ...Object.keys(baseline),
    ...Object.keys(computed),
  ]);

  return [...ids]
    .flatMap((id) => {
      const anchored = anchor[id];
      const atImport = baseline[id];
      const current = computed[id];
      if (anchored !== undefined) {
        const value =
          atImport !== undefined && current !== undefined
            ? anchored + (current - atImport)
            : current ?? anchored;
        return [{ id, value }];
      }
      // Match the scalar path: a key present in the current engine map appears
      // even when it is zero and other anchors exist.
      if (current !== undefined) {
        return [{ id, value: current }];
      }
      return [];
    })
    .sort((left, right) => left.id.localeCompare(right.id));
}

export function numericMap(
  source: Record<string, unknown> | undefined,
  key: string,
): Array<{ id: string; value: number }> {
  return Object.entries(numericRecord(source, key))
    .map(([id, value]) => ({ id, value }))
    .sort((left, right) => left.id.localeCompare(right.id));
}

export function resourceRows(snapshot: Snapshot | null): VitalRow[] {
  if (!snapshot) return [];
  const player = snapshot.context.player;

  return VITAL_DEFS.flatMap((definition) => {
    const current = readOptionalNumber(player, definition.current);
    const max = definition.max
      ? readOptionalNumber(player, definition.max)
      : null;
    if (current === null && max === null) return [];
    if (definition.id !== "life" && !current && !max) return [];

    const safeCurrent = current ?? 0;
    return [
      {
        id: definition.id,
        label: definition.label,
        current: safeCurrent,
        max,
        percentage:
          max !== null && max > 0
            ? Math.max(0, Math.min(100, (safeCurrent / max) * 100))
            : null,
      },
    ];
  });
}

export function poolValue(
  snapshot: Snapshot | null,
  doc: CharacterDoc,
  id: PoolId,
): number {
  if (doc.pools.mode === "manual") {
    const manual = doc.pools.manual[id];
    if (typeof manual === "number" && Number.isFinite(manual)) return manual;
  }
  return snapshot?.pools[id] ?? 0;
}

export function computedPoolValue(
  snapshot: Snapshot | null,
  id: PoolId,
): number {
  return snapshot?.pools[id] ?? 0;
}

export function currentPoolValues(
  snapshot: Snapshot | null,
  doc: CharacterDoc,
): Record<PoolId, number> {
  return Object.fromEntries(
    POOL_IDS.map((id) => [id, poolValue(snapshot, doc, id)]),
  ) as Record<PoolId, number>;
}

export function bumpedPoolValues(
  snapshot: Snapshot | null,
  doc: CharacterDoc,
  id: PoolId,
  delta: number,
): CharacterDoc["pools"]["manual"] {
  return { ...currentPoolValues(snapshot, doc), [id]: poolValue(snapshot, doc, id) + delta };
}

export function statValue(
  doc: CharacterDoc,
  snapshot: Snapshot | null,
  stat: Stat,
  field: "stats" | "inc_stats",
): number {
  const snapshotRecord = snapshot
    ? readRecord(snapshot.context.player, field)
    : undefined;
  const fromSnapshot = snapshotRecord?.[stat];
  if (typeof fromSnapshot === "number" && Number.isFinite(fromSnapshot)) {
    // Vault stats are raw floats (fractional curse power, multiplicative
    // talents). The game's sheet truncates them with `%d`, so the builder
    // shows and edits integers only.
    return Math.trunc(fromSnapshot);
  }

  const fromBase = doc.base[field][stat];
  if (typeof fromBase === "number" && Number.isFinite(fromBase)) {
    return Math.trunc(fromBase);
  }
  return field === "stats" && stat === "lck" ? 50 : 0;
}

export interface StatSoftCaps {
  levelup: number;
  scaled: number;
  warningThreshold: number;
}

/**
 * Plan §7.3: level-up soft caps are `60 + max(0, level - 50)` and
 * `level * 1.4 + 20`. The engine still allows values above them, and the UI
 * never silently clamps soft-cap values.
 */
export function statSoftCaps(level: number): StatSoftCaps {
  const safeLevel = Number.isFinite(level) ? Math.max(1, level) : 1;
  const levelup = 60 + Math.max(0, safeLevel - 50);
  const scaled = safeLevel * 1.4 + 20;
  return {
    levelup,
    scaled,
    warningThreshold: Math.max(levelup, scaled),
  };
}

export interface KnownTalentRow {
  id: string;
  raw: number;
  effective: number | null;
}

export function knownTalentRows(snapshot: Snapshot | null): KnownTalentRow[] {
  if (!snapshot) return [];
  return Object.entries(snapshot.known.talents)
    .map(([id, raw]) => {
      const effective = snapshot.effectiveLevels[id];
      return {
        id,
        raw,
        effective:
          typeof effective === "number" && Number.isFinite(effective)
            ? effective
            : null,
      };
    })
    .sort((left, right) => left.id.localeCompare(right.id));
}

export interface KnownCategoryRow {
  id: string;
  mastery: number;
}

export function knownCategoryRows(snapshot: Snapshot | null): KnownCategoryRow[] {
  if (!snapshot) return [];
  return Object.entries(snapshot.known.categories)
    .filter(([, category]) => category.known)
    .map(([id, category]) => ({ id, mastery: category.mastery }))
    .sort((left, right) => left.id.localeCompare(right.id));
}

export function itemKey(id: string): string {
  return id.trim().toUpperCase();
}

export function isOrbItem(id: string): boolean {
  return ORB_ITEMS.some((orb) => itemKey(orb.id) === itemKey(id));
}

export interface CarriedItem {
  id: string;
  name: string;
  carrierStats: Partial<Record<Stat, number>>;
}

function permanentItemName(id: string): string {
  return PERMANENT_ITEM_LABELS[itemKey(id)] ?? formatKeyLabel(id);
}

export function carriedItems(
  doc: CharacterDoc,
  snapshot: Snapshot | null,
): CarriedItem[] {
  const rows = new Map<string, CarriedItem>();

  for (const item of snapshot?.items.permanent ?? []) {
    rows.set(itemKey(item.id), {
      id: item.id,
      name: item.name || permanentItemName(item.id),
      carrierStats: item.carrierStats,
    });
  }

  for (const id of doc.base.permanent_items) {
    const key = itemKey(id);
    if (rows.has(key)) continue;
    rows.set(key, {
      id,
      name: permanentItemName(id),
      carrierStats: {},
    });
  }

  return [...rows.values()].sort((left, right) =>
    left.name.localeCompare(right.name),
  );
}

export function isCarriedItem(
  doc: CharacterDoc,
  snapshot: Snapshot | null,
  id: string,
): boolean {
  return carriedItems(doc, snapshot).some(
    (item) => itemKey(item.id) === itemKey(id),
  );
}

export function carrierStatEntries(
  stats: Partial<Record<Stat, number>>,
): Array<{ stat: Stat; value: number }> {
  return STAT_IDS.flatMap((stat) => {
    const value = stats[stat];
    return typeof value === "number" && Number.isFinite(value) && value !== 0
      ? [{ stat, value }]
      : [];
  });
}
