/** Talents destination wired to the shared store and snapshot. */

import { useBuilderState } from "../builder-state";
import { TalentsTab } from "../../features/talents";
import { CharacterPrompt } from "./character-prompt";

export function TalentsScreen() {
  const {
    catalog,
    catalogState,
    character,
    characterStore,
    snapshot,
    snapshotState,
  } = useBuilderState();

  if (!character.doc) return <CharacterPrompt tab="Talents" />;
  if (!catalog) {
    return (
      <section className="screen">
        <h1 className="screen__title">Talents</h1>
        <p className={catalogState.error ? "screen__error" : "screen__status"}>
          {catalogState.error
            ? `Catalog unavailable: ${catalogState.error}`
            : "Loading catalog..."}
        </p>
      </section>
    );
  }
  if (!snapshot) {
    return (
      <section className="screen">
        <h1 className="screen__title">Talents</h1>
        <p className={snapshotState.error ? "screen__error" : "screen__status"}>
          {snapshotState.error
            ? `Snapshot unavailable: ${snapshotState.error}`
            : "Rendering the latest character snapshot..."}
        </p>
      </section>
    );
  }

  return (
    <section className="screen screen--wide">
      <h1 className="screen__title">Talents</h1>
      <TalentsTab
        catalog={catalog}
        snapshot={snapshot}
        doc={character.doc}
        onOp={(op) => characterStore.append(op)}
        onOpenProdigies={() => {
          window.location.hash = "#/prodigies";
        }}
        initialHideUnknown={character.doc.identity.class === "Adventurer"}
      />
    </section>
  );
}
