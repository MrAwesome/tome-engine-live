/**
 * Vault-derived anchors for imported characters (W6B.5b).
 *
 * Vault charsheets expose final displayed values for powers, damage bonuses,
 * and resistances. The engine cannot recompute those values from the imported
 * `base` alone because the vault sheet keeps equipment and training
 * contributions that the contract does not model. Keep the vault value as an
 * anchor plus the engine snapshot captured at import, then display
 * `anchor + (current - baseline)` so a later talent change moves the number
 * while the gear/training contribution stays intact.
 *
 * `CharacterDoc.vaultDerived` is import metadata, ignored by the snapshot
 * validator and preserved by `normalizeCharacterDoc` / `projectCharacter`
 * because both spread the document. Keeping it out of `overrides.derived` is
 * what lets the snapshot stay the current engine value instead of freezing the
 * imported number.
 */

import type { CharacterDoc } from "../../../lib/types";

export type VaultDerivedState = NonNullable<CharacterDoc["vaultDerived"]>;

function cloneNumericTree(value: unknown): unknown {
  if (typeof value === "number" && Number.isFinite(value)) return value;
  if (value === null || typeof value !== "object" || Array.isArray(value)) {
    return undefined;
  }
  const result: Record<string, unknown> = {};
  for (const [key, child] of Object.entries(value as Record<string, unknown>)) {
    const copy = cloneNumericTree(child);
    if (copy !== undefined) result[key] = copy;
  }
  return result;
}

function numericRecord(value: unknown): Record<string, unknown> {
  const clone = cloneNumericTree(value);
  return clone !== null && typeof clone === "object" && !Array.isArray(clone)
    ? (clone as Record<string, unknown>)
    : {};
}

/** Build the anchor from a `/vault` `derived` map; absent/empty means no anchor. */
export function createVaultDerived(
  derived: Record<string, unknown> | undefined,
): VaultDerivedState | undefined {
  const anchor = numericRecord(derived);
  return Object.keys(anchor).length > 0
    ? { anchor, baseline: null }
    : undefined;
}

/** Store the engine snapshot taken immediately after the import. */
export function applyVaultBaseline(
  doc: CharacterDoc,
  derived: Record<string, unknown> | undefined,
): CharacterDoc {
  if (!doc.vaultDerived) return doc;
  return {
    ...doc,
    vaultDerived: {
      ...doc.vaultDerived,
      baseline: numericRecord(derived),
    },
  };
}

/** Remove one vault-sourced field, revealing the engine value again. */
export function clearVaultDerivedField(
  doc: CharacterDoc,
  id: string,
): CharacterDoc | null {
  const state = doc.vaultDerived;
  if (!state || !(id in state.anchor)) return null;

  const anchor = { ...state.anchor };
  delete anchor[id];
  if (Object.keys(anchor).length === 0) {
    const next = { ...doc };
    delete next.vaultDerived;
    return next;
  }

  const baseline = state.baseline ? { ...state.baseline } : null;
  if (baseline) delete baseline[id];
  return { ...doc, vaultDerived: { anchor, baseline } };
}

export function hasVaultDerived(doc: CharacterDoc): boolean {
  return Boolean(doc.vaultDerived && Object.keys(doc.vaultDerived.anchor).length);
}
