/** Talents destination wired to the shared store and snapshot. */

import { useBuilderState } from "../builder-state";
import {
  talentsCategoryPathFromHash,
  talentsTalentIdFromHash,
  useHashLocation,
} from "../router";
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
    adept,
    settings,
  } = useBuilderState();
  const location = useHashLocation();
  const initialTalentId = talentsTalentIdFromHash(location);
  const initialCategoryId = talentsCategoryPathFromHash(location);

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
  if (!snapshot) {
    return (
      <section className="screen">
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
      <TalentsTab
        catalog={catalog}
        snapshot={snapshot}
        doc={character.doc}
        adept={adept}
        hoverDelayMs={settings.hoverDelayMs}
        initialTalentId={initialTalentId}
        initialCategoryId={initialCategoryId}
        onOp={(op) => characterStore.append(op)}
      />
    </section>
  );
}
