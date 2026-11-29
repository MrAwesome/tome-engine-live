/** Prodigies destination plus the permanent-actions dialog entry point. */

import { useState } from "react";

import { useBuilderState } from "../builder-state";
import { PermanentActionsDialog } from "../../features/actions";
import { ProdigiesPanel } from "../../features/prodigies";
import { saveDraft } from "../../db";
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
  const [actionsOpen, setActionsOpen] = useState(false);

  if (!character.doc) return <CharacterPrompt tab="Prodigies" />;
  if (!catalog) {
    return (
      <section className="screen">
        <h1 className="screen__title">Prodigies</h1>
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
      <header className="screen__header">
        <div>
          <h1 className="screen__title">Prodigies</h1>
          <p className="screen__summary">
            Prodigy slots, granted talents, and permanent one-way actions.
          </p>
        </div>
        <button
          type="button"
          className="button button--secondary"
          onClick={() => setActionsOpen(true)}
        >
          Permanent actions
        </button>
      </header>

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

      <PermanentActionsDialog
        open={actionsOpen}
        doc={character.doc}
        catalog={catalog}
        onClose={() => setActionsOpen(false)}
        saveDraft={async () => {
          await saveDraft(character.doc!);
        }}
        onApplyPermanentAction={(action, roll) =>
          characterStore.applyPermanentAction(action, roll)
        }
        onOutput={() => {
          setActionsOpen(false);
        }}
      />
    </section>
  );
}
