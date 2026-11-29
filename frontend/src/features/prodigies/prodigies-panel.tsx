/**
 * Prodigies tab (T2.9).
 *
 * Slots come from the snapshot (`prodigies.slots`) or a local level estimate;
 * the catalog supplies the `uber/*` prodigy list, descriptions, and granted
 * talent/category links. Learn/forget only emit contract `CharacterOp`s — the
 * app shell appends them to the T2.2 store. Adept emits the same
 * `learn_talent`/`unlearn_talent` ops as any prodigy (contract
 * §CharacterDoc); only its preset-mode cost label differs.
 */

import { useId, useMemo } from "react";

import type {
  Catalog,
  CharacterDoc,
  CharacterOp,
  Snapshot,
} from "../../lib/types";
import {
  isAdeptProdigy,
  forgetProdigyOp,
  learnProdigyOp,
  plainProdigyText,
  prodigyCostLabel,
  prodigyView,
  type ProdigyMode,
  type ProdigyView,
} from "./prodigy-rules";
import "./prodigies.css";

type Prodigy = Catalog["prodigies"][number];
type ProdigyCatalog = Pick<Catalog, "prodigies" | "talents" | "categories">;

export interface ProdigiesPanelProps {
  /** Catalog slices needed for names and granted links. */
  catalog: ProdigyCatalog;
  /** Latest snapshot; authoritative for slots and unspent points. */
  snapshot?: Snapshot | null;
  /** Character document; used for the local estimate when no snapshot exists. */
  doc?: CharacterDoc | null;
  /** Preset mode shows the cached Adept bundle instead of charging a point. */
  mode?: ProdigyMode;
  /** Append the emitted op to the character store. */
  onOperation?: (op: CharacterOp) => void;
  onSelectTalent?: (talentId: string) => void;
  onSelectCategory?: (categoryId: string) => void;
}

interface ProdigyGroup {
  id: string;
  name: string;
  items: Prodigy[];
}

function groupProdigies(
  catalog: ProdigyCatalog,
  categoryNames: ReadonlyMap<string, string>,
): ProdigyGroup[] {
  const groups = new Map<string, Prodigy[]>();

  for (const prodigy of catalog.prodigies) {
    const bucket = groups.get(prodigy.categoryId) ?? [];
    bucket.push(prodigy);
    groups.set(prodigy.categoryId, bucket);
  }

  return Array.from(groups, ([id, items]) => ({
    id,
    name: categoryNames.get(id) ?? id,
    items: items
      .slice()
      .sort((a, b) => plainProdigyText(a.name).localeCompare(plainProdigyText(b.name))),
  })).sort((a, b) => a.name.localeCompare(b.name));
}

function ringStatus(view: ProdigyView, nameOf: (id: string) => string): string {
  if (!view.slots.ring) return "off";
  if (view.ringGranted) return nameOf(view.ringGranted);
  if (!view.ringSlotFree) return "in use";
  return "empty";
}

function slotLabel(unlocked: boolean): string {
  return unlocked ? "unlocked" : "locked";
}

function ProdigyRow({
  prodigy,
  view,
  mode,
  readOnly,
  talentNames,
  categoryNames,
  onOperation,
  onSelectTalent,
  onSelectCategory,
}: {
  prodigy: Prodigy;
  view: ProdigyView;
  mode: ProdigyMode;
  readOnly: boolean;
  talentNames: ReadonlyMap<string, string>;
  categoryNames: ReadonlyMap<string, string>;
  onOperation?: (op: CharacterOp) => void;
  onSelectTalent?: (talentId: string) => void;
  onSelectCategory?: (categoryId: string) => void;
}) {
  const name = plainProdigyText(prodigy.name);
  const known = view.known.includes(prodigy.id);
  const ring = view.ringGranted === prodigy.id;
  const ringWouldPay =
    !known && !ring && view.remaining === 0 && view.ringSlotFree;
  const cost = ringWouldPay
    ? "Writhing Ring slot"
    : prodigyCostLabel(prodigy.id, mode);
  const canLearn = !known && !ring && view.canLearn;
  const grantedTalents = prodigy.grantedTalents ?? [];
  const grantedCategories = prodigy.grantedCategories ?? [];

  return (
    <li
      className="prodigies__row"
      data-known={known || ring || undefined}
      data-ring={ring || undefined}
    >
      <div className="prodigies__row-head">
        <h4 className="prodigies__name">{name}</h4>
        <span className="prodigies__badges">
          {ring ? (
            <span className="prodigies__badge prodigies__badge--ring">
              Writhing Ring
            </span>
          ) : null}
          {known ? <span className="prodigies__badge">Known</span> : null}
          {isAdeptProdigy(prodigy.id) ? (
            <span className="prodigies__badge">Normal prodigy</span>
          ) : null}
          <span className="prodigies__badge prodigies__badge--cost">{cost}</span>
        </span>
      </div>

      {prodigy.description ? (
        <p className="prodigies__description">
          {plainProdigyText(prodigy.description)}
        </p>
      ) : null}

      {grantedTalents.length > 0 || grantedCategories.length > 0 ? (
        <div className="prodigies__grants">
          {grantedTalents.length > 0 ? (
            <p className="prodigies__grant-row">
              <span className="prodigies__grant-label">Grants talents</span>{" "}
              {grantedTalents.map((talentId) => (
                <button
                  key={talentId}
                  type="button"
                  className="prodigies__grant"
                  onClick={() => onSelectTalent?.(talentId)}
                  disabled={!onSelectTalent}
                >
                  {talentNames.get(talentId) ?? talentId}
                </button>
              ))}
            </p>
          ) : null}
          {grantedCategories.length > 0 ? (
            <p className="prodigies__grant-row">
              <span className="prodigies__grant-label">Grants categories</span>{" "}
              {grantedCategories.map((categoryId) => (
                <button
                  key={categoryId}
                  type="button"
                  className="prodigies__grant"
                  onClick={() => onSelectCategory?.(categoryId)}
                  disabled={!onSelectCategory}
                >
                  {categoryNames.get(categoryId) ?? categoryId}
                </button>
              ))}
            </p>
          ) : null}
        </div>
      ) : null}

      <div className="prodigies__row-actions">
        {known || ring ? (
          <button
            type="button"
            className="prodigies__action"
            aria-label={`Forget ${name}`}
            disabled={readOnly}
            onClick={() => onOperation?.(forgetProdigyOp(prodigy.id))}
          >
            Forget
          </button>
        ) : (
          <button
            type="button"
            className="prodigies__action"
            aria-label={`Learn ${name}`}
            disabled={readOnly || !canLearn}
            title={
              canLearn
                ? undefined
                : "No unspent prodigy points and no free Writhing Ring slot."
            }
            onClick={() => onOperation?.(learnProdigyOp(prodigy.id))}
          >
            Learn
          </button>
        )}
      </div>
    </li>
  );
}

export function ProdigiesPanel({
  catalog,
  snapshot = null,
  doc = null,
  mode = "character",
  onOperation,
  onSelectTalent,
  onSelectCategory,
}: ProdigiesPanelProps) {
  const headingId = useId();
  const readOnly = mode === "preset" || !onOperation;

  const talentNames = useMemo(
    () => new Map(catalog.talents.map((talent) => [talent.id, talent.name])),
    [catalog.talents],
  );
  const categoryNames = useMemo(
    () => new Map(catalog.categories.map((category) => [category.id, category.name])),
    [catalog.categories],
  );
  const prodigyIds = useMemo(
    () => new Set(catalog.prodigies.map((prodigy) => prodigy.id)),
    [catalog.prodigies],
  );
  const groups = useMemo(
    () => groupProdigies(catalog, categoryNames),
    [catalog, categoryNames],
  );
  const view = useMemo(
    () => prodigyView({ snapshot, doc, prodigyIds }),
    [snapshot, doc, prodigyIds],
  );
  const nameOf = (id: string) =>
    plainProdigyText(
      talentNames.get(id) ??
        catalog.prodigies.find((prodigy) => prodigy.id === id)?.name ??
        id,
    );

  return (
    <section className="prodigies" aria-labelledby={headingId}>
      <header className="prodigies__header">
        <h2 id={headingId} className="prodigies__title">
          Prodigies
        </h2>
        <p className="prodigies__points" role="status">
          {view
            ? `${view.remaining} prodigy point${
                view.remaining === 1 ? "" : "s"
              } available${view.fromSnapshot ? "" : " (estimated)"}`
            : "Prodigy points unknown"}
        </p>
        {view ? (
          <ul className="prodigies__slots" aria-label="Prodigy slots">
            <li className="prodigies__slot">
              Level 25 slot: {slotLabel(view.slots.level25)}
            </li>
            <li className="prodigies__slot">
              Level 42 slot: {slotLabel(view.slots.level42)}
            </li>
            <li className="prodigies__slot">
              Christmas slot:{" "}
              {view.slots.christmas ? "+1 point unlocked" : "locked"}
            </li>
            <li className="prodigies__slot">
              Writhing Ring slot: separate slot ·{" "}
              {ringStatus(view, nameOf)}
            </li>
          </ul>
        ) : null}
        {mode === "preset" ? (
          <p className="prodigies__hint">
            Preset characters are read-only. Materialise the preset to learn or
            forget prodigies.
          </p>
        ) : null}
        {!view ? (
          <p className="prodigies__hint">
            Load a character or snapshot to track prodigy points. The catalog
            below is read-only.
          </p>
        ) : null}
      </header>

      {view && !view.canLearn ? (
        <p className="prodigies__hint">
          No unspent prodigy points and no free Writhing Ring slot.
        </p>
      ) : null}

      <div className="prodigies__groups">
        {groups.map((group) => {
          const groupHeadingId = `${headingId}-${group.id.replace(/\W+/g, "-")}`;
          return (
            <section
              key={group.id}
              className="prodigies__group"
              aria-labelledby={groupHeadingId}
            >
              <header className="prodigies__group-header">
                <h3 id={groupHeadingId} className="prodigies__group-title">
                  {group.name}
                </h3>
                <span className="prodigies__group-count">
                  {group.items.length} prodigy
                  {group.items.length === 1 ? "" : "s"}
                </span>
              </header>
              <ul className="prodigies__list" role="list">
                {group.items.map((prodigy) =>
                  view ? (
                    <ProdigyRow
                      key={prodigy.id}
                      prodigy={prodigy}
                      view={view}
                      mode={mode}
                      readOnly={readOnly}
                      talentNames={talentNames}
                      categoryNames={categoryNames}
                      onOperation={onOperation}
                      onSelectTalent={onSelectTalent}
                      onSelectCategory={onSelectCategory}
                    />
                  ) : (
                    <li key={prodigy.id} className="prodigies__row">
                      <div className="prodigies__row-head">
                        <h4 className="prodigies__name">
                          {plainProdigyText(prodigy.name)}
                        </h4>
                      </div>
                      {prodigy.description ? (
                        <p className="prodigies__description">
                          {plainProdigyText(prodigy.description)}
                        </p>
                      ) : null}
                    </li>
                  ),
                )}
              </ul>
            </section>
          );
        })}
      </div>
    </section>
  );
}
