import { afterEach, describe, expect, it, vi } from "vitest";

import type { EngineIdentity } from "../lib/types";
import {
  MAX_RENDER_BATCH,
  RenderQueue,
  renderRequestKey,
} from "./renderQueue";
import type {
  RenderBatchItem,
  RenderBatchLoader,
  RenderBatchRequest,
  RenderContext,
  RenderQueueOptions,
  RenderQueueState,
  TalentRenderRequest,
} from "./renderQueue";

const engine: EngineIdentity = {
  version: "1.7.6",
  dlcs: ["tome", "tome-orcs"],
  dlcHash: "56056ea6",
};

const context: RenderContext = {
  engine,
  contextKey: "ctx-a",
  showPoints: false,
  adept: false,
};

function item(
  talentId: string,
  overrides: Partial<TalentRenderRequest> = {},
): TalentRenderRequest {
  return {
    talentId,
    categoryId: "category/spell-fire",
    mastery: 1.3,
    rawLevel: 1,
    effectiveLevel: 1,
    ...overrides,
  };
}

interface LoaderRecorder {
  calls: TalentRenderRequest[][];
  contexts: string[];
  load: RenderBatchLoader;
}

function recorder(
  handler?: (batch: RenderBatchRequest) => Promise<readonly RenderBatchItem[]>,
): LoaderRecorder {
  const calls: TalentRenderRequest[][] = [];
  const contexts: string[] = [];
  const load: RenderBatchLoader = async (batch) => {
    calls.push([...batch.items]);
    contexts.push(batch.context.contextKey);
    if (handler) return handler(batch);
    return batch.items.map((request) => ({
      talentId: request.talentId,
      ok: true,
      description: `${batch.context.contextKey}:${request.talentId}`,
    }));
  };
  return { calls, contexts, load };
}

function makeQueue(
  load: RenderBatchLoader,
  options: Partial<Pick<RenderQueueOptions, "debounceMs" | "batchSize">> = {},
): RenderQueue {
  return new RenderQueue({ context, load, debounceMs: 10, ...options });
}

async function runQueue(): Promise<void> {
  await vi.runAllTimersAsync();
}

afterEach(() => {
  vi.useRealTimers();
});

describe("RenderQueue coalescing", () => {
  it("coalesces duplicate talent requests into one debounced batch", async () => {
    vi.useFakeTimers();
    const { calls, load } = recorder();
    const queue = makeQueue(load);

    queue.enqueue([item("T_FIRE")], "available");
    queue.enqueue([item("T_FIRE")], "visible");
    queue.enqueue([item("T_FIRE")], "known");

    expect(calls).toHaveLength(0);
    expect(queue.getState()).toMatchObject({
      pending: 1,
      inFlight: 0,
      phase: "debouncing",
    });

    await runQueue();

    expect(calls).toHaveLength(1);
    expect(calls[0].map((request) => request.talentId)).toEqual(["T_FIRE"]);
    expect(queue.getState()).toMatchObject({ pending: 0, ready: 1 });
  });

  it("keeps the newest render inputs when the same talent changes inside the window", async () => {
    vi.useFakeTimers();
    const seen: TalentRenderRequest[] = [];
    const { load } = recorder(async (batch) => {
      seen.push(...batch.items);
      return batch.items.map((request) => ({
        talentId: request.talentId,
        ok: true,
        description: `level-${request.effectiveLevel}`,
      }));
    });
    const queue = makeQueue(load);

    queue.enqueue([item("T_FIRE", { effectiveLevel: 1 })]);
    queue.enqueue([item("T_FIRE", { effectiveLevel: 5 })]);

    expect(queue.getState().pending).toBe(1);

    await runQueue();

    expect(seen).toHaveLength(1);
    expect(seen[0]).toMatchObject({ talentId: "T_FIRE", effectiveLevel: 5 });
    expect(queue.getEntry("T_FIRE")?.description).toBe("level-5");
  });

  it("does not re-render a ready entry for the same context", async () => {
    vi.useFakeTimers();
    const { calls, load } = recorder();
    const queue = makeQueue(load);

    queue.enqueue([item("T_FIRE")]);
    await runQueue();
    expect(calls).toHaveLength(1);

    queue.enqueue([item("T_FIRE")], "available");
    queue.enqueue([item("T_FIRE")], "known");
    queue.enqueue([item("T_FIRE")], "visible");
    await runQueue();

    expect(calls).toHaveLength(1);
    expect(queue.getState().ready).toBe(1);
  });

  it("closes the debounce window immediately when flushed", async () => {
    vi.useFakeTimers();
    const { calls, load } = recorder();
    const queue = makeQueue(load, { debounceMs: 5_000 });

    queue.enqueue([item("T_FIRE")]);
    await queue.flush();

    expect(calls).toHaveLength(1);
    expect(queue.getState().ready).toBe(1);
  });
});

describe("RenderQueue ordering and batching", () => {
  it("drains visible, then known, then available, regardless of enqueue order", async () => {
    vi.useFakeTimers();
    const { calls, load } = recorder();
    const queue = makeQueue(load, { batchSize: 2 });

    queue.enqueue([item("T_AVAILABLE")], "available");
    queue.enqueue([item("T_KNOWN")], "known");
    queue.enqueue([item("T_VISIBLE")], "visible");

    await runQueue();

    expect(calls.map((batch) => batch.map((request) => request.talentId))).toEqual([
      ["T_VISIBLE", "T_KNOWN"],
      ["T_AVAILABLE"],
    ]);
  });

  it("keeps insertion order inside a priority tier", async () => {
    vi.useFakeTimers();
    const { calls, load } = recorder();
    const queue = makeQueue(load, { batchSize: 10 });

    queue.enqueue(
      [item("T_FIRST"), item("T_SECOND"), item("T_THIRD")],
      "available",
    );

    await runQueue();

    expect(calls).toHaveLength(1);
    expect(calls[0].map((request) => request.talentId)).toEqual([
      "T_FIRST",
      "T_SECOND",
      "T_THIRD",
    ]);
  });

  it("never sends more than 25 items per batch", async () => {
    vi.useFakeTimers();
    const { calls, load } = recorder();
    const queue = makeQueue(load, { batchSize: 1_000 });
    const requests = Array.from({ length: 60 }, (_, index) =>
      item(`T_${String(index).padStart(3, "0")}`),
    );

    expect(queue.getState().batchSize).toBe(MAX_RENDER_BATCH);

    queue.enqueue(requests, "visible");
    await runQueue();

    expect(calls.map((batch) => batch.length)).toEqual([25, 25, 10]);
    expect(calls[0][0].talentId).toBe("T_000");
    expect(queue.getState().ready).toBe(60);
  });

  it("exposes a stable state object between changes", () => {
    const { load } = recorder();
    const queue = makeQueue(load);
    const initial = queue.getState();

    expect(queue.getState()).toBe(initial);
    queue.enqueue([]);
    expect(queue.getState()).toBe(initial);
  });
});

describe("RenderQueue staleness and cancellation", () => {
  it("keeps the last good description visible after a context change", async () => {
    vi.useFakeTimers();
    const { load } = recorder();
    const queue = makeQueue(load);

    queue.enqueue([item("T_FIRE")]);
    await runQueue();
    expect(queue.getDisplayEntry("T_FIRE")).toMatchObject({
      contextKey: "ctx-a",
      status: "ready",
      description: "ctx-a:T_FIRE",
    });

    queue.setContext({ ...context, contextKey: "ctx-b" });

    expect(queue.getState()).toMatchObject({
      contextKey: "ctx-b",
      isStale: true,
      staleContextKey: "ctx-a",
      lastGoodContextKey: "ctx-a",
      entries: [],
    });
    expect(queue.getDisplayEntry("T_FIRE")).toMatchObject({
      contextKey: "ctx-a",
      status: "ready",
      description: "ctx-a:T_FIRE",
    });

    queue.enqueue([item("T_FIRE")]);
    await runQueue();

    expect(queue.getState()).toMatchObject({
      isStale: false,
      staleContextKey: null,
      lastGoodContextKey: "ctx-b",
    });
    expect(queue.getDisplayEntry("T_FIRE")).toMatchObject({
      contextKey: "ctx-b",
      status: "ready",
      description: "ctx-b:T_FIRE",
    });
  });

  it("aborts in-flight work and ignores its late result", async () => {
    vi.useFakeTimers();
    let pending:
      | {
          batch: RenderBatchRequest;
          resolve: (items: readonly RenderBatchItem[]) => void;
        }
      | null = null;

    const load: RenderBatchLoader = (batch) =>
      new Promise((resolve) => {
        pending = { batch, resolve };
      });
    const queue = makeQueue(load, { debounceMs: 0 });

    queue.enqueue([item("T_FIRE")]);
    await vi.advanceTimersByTimeAsync(0);

    if (!pending) throw new Error("loader was not called");
    const first = pending as { batch: RenderBatchRequest; resolve: (items: readonly RenderBatchItem[]) => void };
    expect(first.batch.signal.aborted).toBe(false);

    queue.cancel();
    expect(first.batch.signal.aborted).toBe(true);
    first.resolve([
      { talentId: "T_FIRE", ok: true, description: "late result" },
    ]);

    await Promise.resolve();
    await Promise.resolve();

    expect(queue.getState().entries).toHaveLength(0);
    expect(queue.getState().phase).toBe("idle");
    expect(queue.getEntry("T_FIRE")).toBeUndefined();
  });

  it("ignores a late result from the previous context", async () => {
    vi.useFakeTimers();
    let pending:
      | {
          batch: RenderBatchRequest;
          resolve: (items: readonly RenderBatchItem[]) => void;
        }
      | null = null;

    const load: RenderBatchLoader = (batch) =>
      new Promise((resolve) => {
        pending = { batch, resolve };
      });
    const queue = makeQueue(load, { debounceMs: 0 });

    queue.enqueue([item("T_FIRE")]);
    await vi.advanceTimersByTimeAsync(0);

    if (!pending) throw new Error("loader was not called");
    const first = pending as { batch: RenderBatchRequest; resolve: (items: readonly RenderBatchItem[]) => void };

    queue.setContext({ ...context, contextKey: "ctx-b" });
    expect(first.batch.signal.aborted).toBe(true);

    first.resolve([
      { talentId: "T_FIRE", ok: true, description: "old context" },
    ]);
    await Promise.resolve();
    await Promise.resolve();

    expect(queue.getState()).toMatchObject({
      contextKey: "ctx-b",
      entries: [],
      isStale: false,
    });
  });
});

describe("RenderQueue error isolation", () => {
  it("records one failed talent without failing the rest of the batch", async () => {
    vi.useFakeTimers();
    const load: RenderBatchLoader = async (batch) =>
      batch.items.map((request) =>
        request.talentId === "T_BAD"
          ? {
              talentId: request.talentId,
              ok: false,
              error: { error: "no description", code: "talent_error" },
            }
          : {
              talentId: request.talentId,
              ok: true,
              description: "good",
            },
      );
    const queue = makeQueue(load);

    queue.enqueue([item("T_BAD"), item("T_GOOD")]);
    await runQueue();

    expect(queue.getState()).toMatchObject({ ready: 1, failed: 1 });
    expect(queue.getEntry("T_BAD")?.error).toEqual({
      error: "no description",
      code: "talent_error",
    });
    expect(queue.getEntry("T_GOOD")?.description).toBe("good");
  });

  it("continues with the next batch after a loader error", async () => {
    vi.useFakeTimers();
    let call = 0;
    const load: RenderBatchLoader = async (batch) => {
      call += 1;
      if (call === 1) throw new Error("renderer offline");
      return batch.items.map((request) => ({
        talentId: request.talentId,
        ok: true,
        description: "recovered",
      }));
    };
    const queue = makeQueue(load, { batchSize: 2 });

    queue.enqueue(
      [item("T_1"), item("T_2"), item("T_3"), item("T_4")],
      "visible",
    );
    await runQueue();

    expect(call).toBe(2);
    const state = queue.getState();
    expect(state).toMatchObject({ ready: 2, failed: 2 });
    expect(queue.getEntry("T_1")?.error).toMatchObject({
      code: "unknown_error",
    });
    expect(queue.getEntry("T_2")?.error).toMatchObject({
      code: "unknown_error",
    });
    expect(queue.getEntry("T_3")?.description).toBe("recovered");
    expect(queue.getEntry("T_4")?.description).toBe("recovered");
  });

  it("marks a missing item as an isolated error", async () => {
    vi.useFakeTimers();
    const load: RenderBatchLoader = async (batch) =>
      batch.items
        .filter((request) => request.talentId !== "T_MISSING")
        .map((request) => ({
          talentId: request.talentId,
          ok: true,
          description: "present",
        }));
    const queue = makeQueue(load);

    queue.enqueue([item("T_MISSING"), item("T_PRESENT")]);
    await runQueue();

    expect(queue.getState()).toMatchObject({ ready: 1, failed: 1 });
    expect(queue.getEntry("T_MISSING")?.error).toMatchObject({
      code: "missing_result",
    });
    expect(queue.getEntry("T_PRESENT")?.status).toBe("ready");
  });
});

describe("renderRequestKey", () => {
  it("is deterministic across renderer option key order", () => {
    const first = {
      ...context,
      rendererOptions: { b: 2, a: 1 },
    };
    const second = {
      ...context,
      rendererOptions: { a: 1, b: 2 },
    };

    expect(renderRequestKey(first, item("T_FIRE"))).toBe(
      renderRequestKey(second, item("T_FIRE")),
    );
  });

  it("includes every contract render input", () => {
    const base = renderRequestKey(context, item("T_FIRE"));
    const variants = [
      renderRequestKey({ ...context, contextKey: "ctx-b" }, item("T_FIRE")),
      renderRequestKey(
        { ...context, engine: { ...engine, dlcHash: "other" } },
        item("T_FIRE"),
      ),
      renderRequestKey({ ...context, showPoints: true }, item("T_FIRE")),
      renderRequestKey({ ...context, adept: true }, item("T_FIRE")),
      renderRequestKey(context, item("T_FIRE", { mastery: 1.0 })),
      renderRequestKey(context, item("T_FIRE", { rawLevel: 2 })),
      renderRequestKey(context, item("T_FIRE", { effectiveLevel: 2 })),
      renderRequestKey(context, item("T_OTHER")),
      renderRequestKey(
        { ...context, rendererOptions: { mode: "raw" } },
        item("T_FIRE"),
      ),
    ];

    expect(new Set([base, ...variants]).size).toBe(variants.length + 1);
  });
});

describe("RenderQueue subscribers", () => {
  it("notifies with the same stable state returned by getState", async () => {
    vi.useFakeTimers();
    const { load } = recorder();
    const queue = makeQueue(load);
    const seen: RenderQueueState[] = [];
    const unsubscribe = queue.subscribe((state) => seen.push(state));

    queue.enqueue([item("T_FIRE")]);
    await runQueue();
    unsubscribe();

    expect(seen.length).toBeGreaterThan(0);
    expect(seen.at(-1)).toBe(queue.getState());
    expect(queue.getState().ready).toBe(1);
  });
});
