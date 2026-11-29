/**
 * Sheet > Equipment (T2.7).
 *
 * Equipment slots are deliberately not modelled yet. This tab is a read-only
 * placeholder plus the modelled carried permanents: the four Orbs of Command and
 * any other permanent items present in the document/snapshot.
 */

import { useId } from "react";

import type { CharacterDoc, Snapshot } from "../../lib/types";
import {
  ORB_ITEMS,
  STAT_LABELS,
  carriedItems,
  carrierStatEntries,
  formatSheetNumber,
  isOrbItem,
  itemKey,
  type CarriedItem,
} from "./helpers";

export interface EquipmentPanelProps {
  doc: CharacterDoc;
  snapshot: Snapshot | null;
}

function CarrierStats({ item }: { item: CarriedItem }) {
  const entries = carrierStatEntries(item.carrierStats);
  if (entries.length === 0) {
    return <p className="sheet-empty">No carrier stats in the snapshot.</p>;
  }
  return (
    <ul className="sheet-carrier-stats" aria-label={`${item.name} carrier stats`}>
      {entries.map(({ stat, value }) => (
        <li key={stat}>
          {STAT_LABELS[stat]} {value > 0 ? "+" : ""}
          {formatSheetNumber(value)}
        </li>
      ))}
    </ul>
  );
}

export function EquipmentPanel({ doc, snapshot }: EquipmentPanelProps) {
  const equipmentHeadingId = useId();
  const carriedHeadingId = useId();
  const orbsHeadingId = useId();
  const carried = carriedItems(doc, snapshot);
  const otherItems = carried.filter((item) => !isOrbItem(item.id));

  return (
    <div className="sheet-panel-stack">
      <section className="sheet-section" aria-labelledby={equipmentHeadingId}>
        <header className="sheet-section__header">
          <h3 id={equipmentHeadingId}>Equipment</h3>
          <p>
            Equipment slots are not modelled yet. Talents that depend on weapons,
            shields or item properties continue to use renderer placeholders.
          </p>
        </header>
        <p className="sheet-placeholder">No equipment slots available.</p>
      </section>

      <section className="sheet-section" aria-labelledby={carriedHeadingId}>
        <header className="sheet-section__header">
          <h3 id={carriedHeadingId}>Carried permanent items</h3>
          <p>
            Non-orb permanents from `base.permanent_items` and the snapshot. Orb
            status is shown separately below.
          </p>
        </header>
        {otherItems.length === 0 ? (
          <p className="sheet-empty">No other permanent items carried.</p>
        ) : (
          <ul className="sheet-item-list" role="list">
            {otherItems.map((item) => (
              <li key={item.id} className="sheet-item">
                <div className="sheet-item__heading">
                  <h4>{item.name}</h4>
                  <code>{item.id}</code>
                </div>
                <CarrierStats item={item} />
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="sheet-section" aria-labelledby={orbsHeadingId}>
        <header className="sheet-section__header">
          <h3 id={orbsHeadingId}>Orbs of Command</h3>
          <p>
            Carried orbs add their carrier stats through the snapshot. Adding or
            removing an orb is a permanent action in its own dialog.
          </p>
        </header>
        <ul className="sheet-item-list" role="list">
          {ORB_ITEMS.map((orb) => {
            const item = carried.find(
              (entry) => itemKey(entry.id) === itemKey(orb.id),
            );
            return (
              <li key={orb.id} className="sheet-item" data-carried={Boolean(item)}>
                <div className="sheet-item__heading">
                  <h4>{orb.name}</h4>
                  <span className="sheet-item__status">
                    {item ? "Carried" : "Not carried"}
                  </span>
                </div>
                <code>{orb.id}</code>
                {item ? (
                  <CarrierStats item={item} />
                ) : (
                  <p className="sheet-empty">
                    Carrier stats appear after the orb is added.
                  </p>
                )}
              </li>
            );
          })}
        </ul>
      </section>
    </div>
  );
}
