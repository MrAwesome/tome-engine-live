/** Sheet destination wired to the shared character store and snapshot. */

import { useBuilderState } from "../builder-state";
import { SheetTab } from "../../features/sheet";
import { CharacterPrompt } from "./character-prompt";

export function SheetScreen() {
  const {
    catalog,
    character,
    characterStore,
    snapshot,
    snapshotState,
  } = useBuilderState();

  if (!character.doc) return <CharacterPrompt />;

  return (
    <section className="screen screen--wide">
      <SheetTab
        doc={character.doc}
        catalog={catalog}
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
        onSetPlayerOverride={(id, value) =>
          characterStore.setOverride("player", id, value)
        }
        onClearPlayerOverride={(id) =>
          characterStore.clearOverride("player", id)
        }
        onOpenTalents={() => {
          window.location.hash = "#/talents";
        }}
      />
    </section>
  );
}
