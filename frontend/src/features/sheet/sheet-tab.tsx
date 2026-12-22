/**
 * Character sheet tab (T2.7).
 *
 * Contract: `docs/builder-contract.md` §Snapshot/§CharacterDoc, plan §6.4. The
 * component is contract-typed and does not import the character store or any
 * other feature; callers pass a document, a snapshot, and optional callbacks for
 * the operations the sheet can append.
 */

import {
  useId,
  useRef,
  useState,
  type KeyboardEvent as ReactKeyboardEvent,
} from "react";

import type { Catalog, CharacterDoc, Snapshot, Stat } from "../../lib/types";
import { AttackPanel, DefensePanel } from "./combat-panels";
import { AttributesPanel } from "./attributes-panel";
import { EquipmentPanel } from "./equipment-panel";
import { GeneralPanel } from "./general-panel";
import { TalentsPanel } from "./talents-panel";
import "./sheet.css";

export type SheetSubtab =
  | "general"
  | "attributes"
  | "attack"
  | "defense"
  | "talents"
  | "equipment";

export interface SheetTabProps {
  doc: CharacterDoc;
  catalog?: Catalog | null;
  snapshot: Snapshot | null;
  loading?: boolean;
  error?: string | null;
  initialTab?: SheetSubtab;
  onSetLevel?: (level: number) => void;
  onSetStat?: (
    stat: Stat,
    value: number,
    field: "stats" | "inc_stats",
  ) => void;
  onSetPoolMode?: (
    mode: CharacterDoc["pools"]["mode"],
    values?: CharacterDoc["pools"]["manual"],
  ) => void;
  onSetDerivedOverride?: (id: string, value: number) => void;
  onClearDerivedOverride?: (id: string) => void;
  onSetPlayerOverride?: (id: string, value: number) => void;
  onClearPlayerOverride?: (id: string) => void;
  onOpenTalents?: () => void;
}

const TABS: ReadonlyArray<{ id: SheetSubtab; label: string }> = [
  { id: "general", label: "General" },
  { id: "attributes", label: "Attributes" },
  { id: "attack", label: "Attack" },
  { id: "defense", label: "Defense" },
  { id: "talents", label: "Talents" },
  { id: "equipment", label: "Equipment" },
];

function tabId(id: SheetSubtab): string {
  return `sheet-tab-${id}`;
}

function panelId(id: SheetSubtab): string {
  return `sheet-panel-${id}`;
}

export function SheetTab({
  doc,
  catalog = null,
  snapshot,
  loading = false,
  error = null,
  initialTab = "general",
  onSetLevel,
  onSetStat,
  onSetPoolMode,
  onSetDerivedOverride,
  onClearDerivedOverride,
  onSetPlayerOverride,
  onClearPlayerOverride,
  onOpenTalents,
}: SheetTabProps) {
  const [active, setActive] = useState<SheetSubtab>(initialTab);
  const tabRefs = useRef<Array<HTMLButtonElement | null>>([]);
  const headingId = useId();

  function moveTab(
    event: ReactKeyboardEvent<HTMLButtonElement>,
    index: number,
  ): void {
    let nextIndex: number | null = null;
    if (event.key === "ArrowRight") nextIndex = (index + 1) % TABS.length;
    else if (event.key === "ArrowLeft")
      nextIndex = (index - 1 + TABS.length) % TABS.length;
    else if (event.key === "Home") nextIndex = 0;
    else if (event.key === "End") nextIndex = TABS.length - 1;

    if (nextIndex === null) return;
    event.preventDefault();
    const next = TABS[nextIndex];
    setActive(next.id);
    tabRefs.current[nextIndex]?.focus();
  }

  const panelProps = {
    doc,
    catalog,
    snapshot,
    onSetLevel,
    onSetStat,
    onSetPoolMode,
    onSetDerivedOverride,
    onClearDerivedOverride,
    onSetPlayerOverride,
    onClearPlayerOverride,
    onOpenTalents,
  };

  return (
    <section className="sheet" aria-labelledby={headingId}>
      <header className="sheet__header">
        <div>
          <h2 id={headingId}>Character sheet</h2>
          <p className="sheet__identity">
            {doc.name || "Unnamed"} · level {doc.level} · {doc.identity.race}{" "}
            {doc.identity.class}
          </p>
        </div>
        <p className="sheet__context">
          {snapshot
            ? `Snapshot ${snapshot.contextKey} · engine ${snapshot.engine.version}`
            : "No snapshot loaded"}
        </p>
      </header>

      {loading ? (
        <p className="sheet__status" role="status">
          Rendering character snapshot…
        </p>
      ) : null}
      {error ? (
        <p className="sheet__error" role="alert">
          {error}
        </p>
      ) : null}
      {!loading && !error && !snapshot ? (
        <p className="sheet__status" role="status">
          Snapshot unavailable. Level, stats and manual pools can still be edited;
          derived values need a snapshot.
        </p>
      ) : null}

      {snapshot && snapshot.warnings.length > 0 ? (
        <section className="sheet-warning" aria-label="Snapshot warnings">
          <h3>
            {snapshot.warnings.length} snapshot warning
            {snapshot.warnings.length === 1 ? "" : "s"}
          </h3>
          <ul>
            {snapshot.warnings.map((warning, index) => (
              <li key={`${warning.code}:${warning.opIndex ?? index}`}>
                <code>{warning.code}</code> {warning.message}
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      <div className="sheet__tabs" role="tablist" aria-label="Sheet sections">
        {TABS.map((tab, index) => (
          <button
            key={tab.id}
            ref={(node) => {
              tabRefs.current[index] = node;
            }}
            id={tabId(tab.id)}
            type="button"
            role="tab"
            className="sheet__tab"
            aria-selected={active === tab.id}
            aria-controls={panelId(tab.id)}
            tabIndex={active === tab.id ? 0 : -1}
            onClick={() => setActive(tab.id)}
            onKeyDown={(event) => moveTab(event, index)}
          >
            {tab.label}
          </button>
        ))}
      </div>

      <div
        id={panelId(active)}
        className="sheet__panel"
        role="tabpanel"
        aria-labelledby={tabId(active)}
        tabIndex={0}
      >
        {active === "general" ? (
          <GeneralPanel
            doc={doc}
            snapshot={snapshot}
            onSetLevel={panelProps.onSetLevel}
            onSetStat={panelProps.onSetStat}
            onSetPoolMode={panelProps.onSetPoolMode}
          />
        ) : null}
        {active === "attributes" ? (
          <AttributesPanel
            doc={doc}
            snapshot={snapshot}
            onSetPlayerOverride={onSetPlayerOverride}
            onClearPlayerOverride={onClearPlayerOverride}
          />
        ) : null}
        {active === "attack" ? (
          <AttackPanel
            doc={doc}
            snapshot={snapshot}
            onSetDerivedOverride={onSetDerivedOverride}
            onClearDerivedOverride={onClearDerivedOverride}
          />
        ) : null}
        {active === "defense" ? (
          <DefensePanel
            doc={doc}
            snapshot={snapshot}
            onSetDerivedOverride={onSetDerivedOverride}
            onClearDerivedOverride={onClearDerivedOverride}
          />
        ) : null}
        {active === "talents" ? (
          <TalentsPanel
            catalog={catalog}
            snapshot={snapshot}
            onOpenTalents={panelProps.onOpenTalents}
          />
        ) : null}
        {active === "equipment" ? (
          <EquipmentPanel doc={doc} snapshot={snapshot} />
        ) : null}
      </div>
    </section>
  );
}
