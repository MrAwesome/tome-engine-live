/** Prodigies destination. Permanent actions live on the Character screen. */

import { useBuilderState } from "../builder-state";
import { ProdigiesPanel } from "../../features/prodigies";
import { CharacterPrompt } from "./character-prompt";

export function ProdigiesScreen() {
  const {
    catalog,
    catalogState,
    character,
    characterStore,
    snapshot,
    snapshotState,
  } = useBuilderState();

  if (!character.doc) return <CharacterPrompt />;
  if (!catalog) {
    return (
      <section className="screen">
        <p className={catalogState.error ? "screen__error" : "screen__status"}>
          {catalogState.error
            ? `Catalog unavailable: ${catalogState.error}`
            : "Loading catalog..."}
        </p>
      </section>
    );
  }

  return (
    <section className="screen screen--wide">
      {snapshotState.error ? (
        <p className="screen__error" role="alert">
          Snapshot unavailable: {snapshotState.error}
        </p>
      ) : null}

      <ProdigiesPanel
        catalog={catalog}
        snapshot={snapshot}
        doc={character.doc}
        mode="character"
        onOperation={(op) => characterStore.append(op)}
        onSelectTalent={(talentId) => {
          window.location.hash = `#/talent/${encodeURIComponent(talentId)}`;
        }}
        onSelectCategory={(categoryId) => {
          window.location.hash = `#/search/category/${categoryId}`;
        }}
      />
    </section>
  );
}
