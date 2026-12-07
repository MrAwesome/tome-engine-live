import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type {
  CharacterDoc,
  Catalog,
  EngineIdentity,
  Snapshot,
} from "../lib/types";
import { postSnapshot } from "../lib/api";
import { AdeptToggle } from "../features/search/filters/adept-toggle";
import { BuilderProvider, useBuilderState } from "./builder-state";

const mocks = vi.hoisted(() => {
  const engine = {
    version: "1.7.6",
    dlcs: [] as string[],
    dlcHash: "test-engine",
  };
  const catalog = {
    schema: 1,
    engine,
    generatedAt: "2026-12-04T00:00:00Z",
    campaigns: [],
    races: [],
    classes: [],
    categories: [],
    talents: [],
    prodigies: [],
    optionalCategories: [],
    permanentItems: [],
    permanentActions: [],
  };
  const manifest = {
    schema: 1,
    engine,
    dataVersion: "test-data",
    catalog: { path: "catalog.json", bytes: 1 },
    presetContexts: ["early", "mid", "late", "late-adept"],
    presets: {},
  };
  const snapshotFor = (doc: CharacterDoc): Snapshot => {
    const level25 = doc.level >= 25;
    const level42 = doc.level >= 42;
    const christmas = doc.toggles?.christmas === true;
    const ring = doc.toggles?.writhing_ring === true;
    const known = doc.toggles?.adept ? ["T_ADEPT"] : [];
    const paid = (level25 ? 1 : 0) + (level42 ? 1 : 0);
    return {
      schema: 1,
      engine,
      contextKey: `context-${doc.id}`,
      context: { player: {}, derived: {} },
      known: {
        talents: doc.toggles?.adept ? { T_ADEPT: 1 } : {},
        categories: {},
      },
      effectiveLevels: doc.toggles?.adept ? { T_ADEPT: 1 } : {},
      pools: {
        stats: 0,
        class: 0,
        generic: 0,
        category: 0,
        prodigy: paid,
        manualApplied: false,
        sources: {},
      },
      prodigies: {
        known,
        ringGranted: ring ? "T_ADEPT" : null,
        points: Math.max(0, paid - known.length),
        slots: { level25, level42, christmas, ring },
      },
      items: { permanent: [] },
      warnings: [],
    };
  };
  return {
    engine,
    catalog,
    manifest,
    snapshotFor,
    postSnapshot: vi.fn(async (doc: CharacterDoc) => snapshotFor(doc)),
  };
});

vi.mock("../lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../lib/api")>();
  return {
    ...actual,
    getHealth: vi.fn(async () => ({
      status: "ok",
      engine: mocks.engine,
    })),
    postSnapshot: mocks.postSnapshot,
  };
});

vi.mock("../data/static", () => ({
  staticData: {
    loadManifest: async () => mocks.manifest,
    loadCatalog: async () => mocks.catalog as unknown as Catalog,
  },
  staticPresetBundles: {
    loadIndex: async (context: string) => ({
      status: "ready" as const,
      data: {
        schema: 1,
        engine: mocks.engine as EngineIdentity,
        preset: "late",
        adept: context.endsWith("-adept"),
        categories: [],
      },
    }),
    loadCategory: async () => ({ status: "ready" as const, data: null }),
  },
}));

const identity = {
  race: "Cornac",
  subrace: "Cornac",
  class: "Adventurer",
  subclass: "Adventurer",
  sex: "Female" as const,
};

const campaign = {
  world: "Maj'Eyal" as const,
  difficulty: "Normal",
  permadeath: "Adventure",
};

function Probe() {
  const state = useBuilderState();
  const doc = state.character.doc;
  const lastOp = doc?.ops.at(-1);
  return (
    <div>
      <button
        type="button"
        onClick={() =>
          state.characterStore.create({
            name: "Aeryn",
            identity,
            campaign,
            level: 30,
          })
        }
      >
        create level 30
      </button>
      <button
        type="button"
        onClick={() =>
          state.characterStore.create({
            name: "Aeryn",
            identity,
            campaign,
            level: 10,
          })
        }
      >
        create level 10
      </button>
      <button
        type="button"
        onClick={() => state.characterStore.setToggle("writhing_ring", true)}
      >
        add writ ring
      </button>
      <button type="button" onClick={() => state.setPreset("late")}>
        select late
      </button>
      <button type="button" onClick={() => state.setPreset("mid")}>
        select mid
      </button>
      <button type="button" onClick={() => state.startPreset?.()}>
        start preset
      </button>
      <button type="button" onClick={() => state.setAdept(true)}>
        learn adept
      </button>
      <button type="button" onClick={() => state.setAdept(false)}>
        forget adept
      </button>
      <span data-testid="doc">
        {doc ? `${doc.id}:${doc.origin}:${doc.level}` : "none"}
      </span>
      <span data-testid="doc-stats">
        {doc ? JSON.stringify(doc.base.stats) : ""}
      </span>
      <span data-testid="preset">{state.preset}</span>
      <span data-testid="context">{state.presetContext}</span>
      <span data-testid="adept">{String(state.adept)}</span>
      <span data-testid="last-op">{lastOp ? JSON.stringify(lastOp) : ""}</span>
      <span data-testid="snapshot-known">
        {state.snapshot?.prodigies.known.join(",") ?? ""}
      </span>
      <span data-testid="snapshot-points">
        {state.snapshot?.prodigies.points ?? ""}
      </span>
      <AdeptToggle adept={state.adept} onChange={state.setAdept} />
    </div>
  );
}

function renderBuilder(initialPreset: "early" | "mid" | "late" = "early") {
  return render(
    <BuilderProvider initialPreset={initialPreset}>
      <Probe />
    </BuilderProvider>,
  );
}

async function createLevel(level: 10 | 30) {
  fireEvent.click(
    screen.getByRole("button", { name: `create level ${level}` }),
  );
  await waitFor(() => {
    expect(screen.getByTestId("doc")).toHaveTextContent(`:new:${level}`);
  });
}

beforeEach(() => {
  mocks.postSnapshot.mockClear();
});

afterEach(() => {
  vi.clearAllMocks();
});

describe("preset selection", () => {
  it("asks before replacing a loaded character and confirmation switches to the preset", async () => {
    renderBuilder("late");
    await createLevel(30);

    fireEvent.click(screen.getByRole("button", { name: "select late" }));

    expect(
      await screen.findByRole("dialog", { name: "Replace current character?" }),
    ).toBeInTheDocument();
    expect(screen.getByTestId("doc")).toHaveTextContent(":new:30");

    fireEvent.click(
      screen.getByRole("button", { name: "Replace without saving" }),
    );

    await waitFor(() => {
      expect(screen.getByTestId("doc")).toHaveTextContent("none");
      expect(screen.getByTestId("preset")).toHaveTextContent("late");
      expect(screen.getByTestId("context")).toHaveTextContent("late");
    });
  });

  it("keeps the document and selection when the replace prompt is cancelled", async () => {
    renderBuilder("late");
    await createLevel(30);
    const id = screen.getByTestId("doc").textContent;

    fireEvent.click(screen.getByRole("button", { name: "select late" }));
    await screen.findByRole("dialog", { name: "Replace current character?" });
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));

    await waitFor(() => {
      expect(
        screen.queryByRole("dialog", { name: "Replace current character?" }),
      ).not.toBeInTheDocument();
    });
    expect(screen.getByTestId("doc")).toHaveTextContent(id ?? "");
    expect(screen.getByTestId("preset")).toHaveTextContent("late");
  });

  it("starts the browsed preset as a normal character document", async () => {
    renderBuilder("late");

    fireEvent.click(screen.getByRole("button", { name: "start preset" }));

    await waitFor(() => {
      expect(screen.getByTestId("doc")).toHaveTextContent(":preset:50");
      expect(screen.getByTestId("preset")).toHaveTextContent("late");
    });
  });

  it.each([
    ["early", 10, 10],
    ["mid", 25, 50],
    ["late", 50, 100],
  ] as const)(
    "starts the %s preset with its tier level and core stats",
    async (preset, level, stat) => {
      renderBuilder(preset);

      fireEvent.click(screen.getByRole("button", { name: "start preset" }));

      await waitFor(() => {
        expect(screen.getByTestId("doc")).toHaveTextContent(
          `:preset:${level}`,
        );
      });
      expect(
        JSON.parse(screen.getByTestId("doc-stats").textContent ?? "{}"),
      ).toEqual({
        str: stat,
        dex: stat,
        mag: stat,
        wil: stat,
        cun: stat,
        con: stat,
      });
      expect(screen.getByTestId("doc-stats")).not.toHaveTextContent("lck");
    },
  );
});

describe("Adept", () => {
  it("switches preset context with no character", async () => {
    renderBuilder("late");
    expect(screen.getByTestId("context")).toHaveTextContent("late");
    expect(screen.getByTestId("doc")).toHaveTextContent("none");

    fireEvent.click(screen.getByRole("button", { name: "learn adept" }));

    await waitFor(() => {
      expect(screen.getByTestId("context")).toHaveTextContent("late-adept");
      expect(screen.getByTestId("doc")).toHaveTextContent("none");
      expect(screen.getByTestId("adept")).toHaveTextContent("true");
    });
  });

  it("learns and forgets the real T_ADEPT prodigy on a loaded character", async () => {
    renderBuilder("late");
    await createLevel(30);
    await waitFor(() => {
      expect(vi.mocked(postSnapshot)).toHaveBeenCalled();
      expect(screen.getByRole("checkbox", { name: "Adept" })).toBeEnabled();
    });
    const initialPosts = vi.mocked(postSnapshot).mock.calls.length;
    expect(screen.getByTestId("context")).toHaveTextContent("late");

    fireEvent.click(screen.getByRole("button", { name: "learn adept" }));

    await waitFor(() => {
      expect(screen.getByTestId("last-op")).toHaveTextContent(
        '"op":"learn_talent","id":"T_ADEPT","level":1',
      );
      expect(screen.getByTestId("adept")).toHaveTextContent("true");
      expect(screen.getByTestId("context")).toHaveTextContent("late");
    });
    expect(screen.getByRole("checkbox", { name: "Adept" })).toBeChecked();

    await waitFor(
      () => {
        expect(screen.getByTestId("snapshot-known")).toHaveTextContent(
          "T_ADEPT",
        );
        expect(screen.getByTestId("snapshot-points")).toHaveTextContent("0");
      },
      { timeout: 2000 },
    );

    fireEvent.click(screen.getByRole("button", { name: "forget adept" }));

    await waitFor(() => {
      expect(screen.getByTestId("last-op")).toHaveTextContent(
        '"op":"unlearn_talent","id":"T_ADEPT"',
      );
      expect(screen.getByTestId("adept")).toHaveTextContent("false");
    });

    await waitFor(
      () => {
        expect(screen.getByTestId("snapshot-known")).not.toHaveTextContent(
          "T_ADEPT",
        );
        expect(screen.getByTestId("snapshot-points")).toHaveTextContent("1");
        expect(vi.mocked(postSnapshot).mock.calls.length).toBeGreaterThan(
          initialPosts,
        );
      },
      { timeout: 2000 },
    );
  });

  it("disables Adept when the Writhing Ring grants it", async () => {
    renderBuilder("late");
    await createLevel(30);
    await waitFor(() => {
      expect(screen.getByRole("checkbox", { name: "Adept" })).toBeEnabled();
    });

    fireEvent.click(screen.getByRole("button", { name: "add writ ring" }));

    await waitFor(
      () => {
        expect(screen.getByRole("checkbox", { name: "Adept" })).toBeChecked();
        expect(screen.getByRole("checkbox", { name: "Adept" })).toBeDisabled();
      },
      { timeout: 2000 },
    );
    expect(screen.getByRole("status")).toHaveTextContent(
      "Adept comes from the Writhing Ring.",
    );
  });

  it("learns Adept without a prodigy point", async () => {
    renderBuilder("late");
    await createLevel(10);

    const toggle = screen.getByRole("checkbox", { name: "Adept" });
    expect(toggle).toBeEnabled();
    expect(screen.queryByRole("status")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "learn adept" }));

    await waitFor(() => {
      expect(screen.getByTestId("last-op")).toHaveTextContent(
        '"op":"learn_talent","id":"T_ADEPT","level":1',
      );
      expect(toggle).toBeChecked();
    });
  });
});
