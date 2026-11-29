/** Sheet destination wired to the shared character store and snapshot. */

import { useBuilderState } from "../builder-state";
import { SheetTab } from "../../features/sheet";
import { CharacterPrompt } from "./character-prompt";

export function SheetScreen() {
  const {
    character,
    characterStore,
    snapshot,
    snapshotState,
    snapshotStale,
  } = useBuilderState();

  if (!character.doc) return <CharacterPrompt tab="Sheet" />;

  return (
    <section className="screen screen--wide">
      <h1 className="screen__title">Sheet</h1>
      <p className="screen__summary">
        {snapshotStale
          ? "Showing the last snapshot while the engine replays the latest edits."
          : "Derived values, resources, and builder-owned pools."}
      </p>
      <SheetTab
        doc={character.doc}
        snapshot={snapshot}
        loading={snapshotState.loading}
        error={snapshotState.error}
        onSetLevel={(level) =>
          characterStore.append({ op: "set_level", level })
        }
        onSetStat={(stat, value, field) =>
          characterStore.append({ op: "set_stat", stat, value, field })
        }
        onSetPoolMode={(mode, values) =>
          characterStore.setPoolMode(mode, values)
        }
        onSetDerivedOverride={(id, value) =>
          characterStore.setOverride("derived", id, value)
        }
        onClearDerivedOverride={(id) =>
          characterStore.clearOverride("derived", id)
        }
        onOpenTalents={() => {
          window.location.hash = "#/talents";
        }}
      />
    </section>
  );
}
