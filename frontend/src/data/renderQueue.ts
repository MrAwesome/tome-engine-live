/**
 * Background render queue for talent descriptions.
 *
 * Contract: `docs/builder-contract.md` §Cache keys and `docs/builder-plan.md`
 * §4.5. Framework-free: the host injects a batch loader that wraps
 * `postTalents` (or any other renderer). The queue owns only ordering,
 * debouncing/coalescing, cancellation, error isolation, and the stable state a
 * host needs to keep the previous descriptions visible while it recalculates.
 *
 * Requests are coalesced per talent + render context. The context carries the
 * engine version/DLC hash, snapshot `contextKey`, `show_points`, `adept`, and
 * renderer options, so `renderRequestKey` is the contract cache key for a
 * rendered talent.
 */

import { normalizeApiError } from "../lib/api";
import type { ApiErrorBody } from "../lib/api";
import type { EngineIdentity } from "../lib/types";

/** Hard ceiling from the task card / contract. */
export const MAX_RENDER_BATCH = 25;
export const DEFAULT_RENDER_DEBOUNCE_MS = 50;

/** Visible work always overtakes known and available background work. */
export type RenderPriority = "visible" | "known" | "available";

const PRIORITY_RANK: Readonly<Record<RenderPriority, number>> = {
  visible: 0,
  known: 1,
  available: 2,
};

export interface TalentRenderRequest {
  talentId: string;
  categoryId?: string | null;
  mastery: number;
  rawLevel: number;
  effectiveLevel: number;
}

export interface RenderContext {
  engine: EngineIdentity;
  /** Snapshot `contextKey` (hash of the canonical character document). */
  contextKey: string;
  showPoints: boolean;
  adept: boolean;
  rendererOptions?: Record<string, unknown>;
}

export interface RenderBatchRequest {
  context: RenderContext;
  items: readonly TalentRenderRequest[];
  /** Aborted when the context changes, the caller cancels, or the queue dies. */
  signal: AbortSignal;
}

export interface RenderBatchItem {
  talentId: string;
  ok: boolean;
  description?: string;
  warnings?: readonly string[];
  error?: ApiErrorBody;
}

export type RenderBatchLoader = (
  request: RenderBatchRequest,
) => Promise<readonly RenderBatchItem[]>;

export type RenderEntryStatus = "queued" | "rendering" | "ready" | "error";

/** Immutable public projection of one talent in the active context. */
export interface RenderEntry {
  readonly key: string;
  readonly talentId: string;
  readonly categoryId: string | null;
  readonly contextKey: string;
  readonly priority: RenderPriority;
  readonly sequence: number;
  readonly status: RenderEntryStatus;
  readonly description: string | null;
  readonly warnings: readonly string[];
  readonly error: ApiErrorBody | null;
}

export type RenderQueuePhase = "idle" | "debouncing" | "rendering";

/**
 * Stable render-safe state. The object identity only changes when the queue
 * changes, and every field is always present (no layout-shifting undefineds).
 */
export interface RenderQueueState {
  readonly contextKey: string;
  readonly phase: RenderQueuePhase;
  readonly pending: number;
  readonly inFlight: number;
  readonly ready: number;
  readonly failed: number;
  readonly entries: readonly RenderEntry[];
  /** True while at least one displayed description comes from an old context. */
  readonly isStale: boolean;
  /** Context of the retained descriptions, if any. */
  readonly staleContextKey: string | null;
  /** Most recent context that produced at least one ready description. */
  readonly lastGoodContextKey: string | null;
  readonly batchSize: number;
  readonly revision: number;
}

export interface RenderQueueOptions {
  context: RenderContext;
  load: RenderBatchLoader;
  debounceMs?: number;
  /** Clamped to `1..MAX_RENDER_BATCH`; defaults to the full batch. */
  batchSize?: number;
}

interface InternalEntry {
  request: TalentRenderRequest;
  categoryId: string | null;
  key: string;
  contextKey: string;
  priority: RenderPriority;
  sequence: number;
  status: RenderEntryStatus;
  description: string | null;
  warnings: readonly string[];
  error: ApiErrorBody | null;
}

type StateListener = (state: RenderQueueState) => void;

const EMPTY_WARNINGS: readonly string[] = Object.freeze([]);

function normalizeDebounce(value: number | undefined): number {
  if (value === undefined || !Number.isFinite(value)) {
    return DEFAULT_RENDER_DEBOUNCE_MS;
  }
  return Math.max(0, Math.trunc(value));
}

function normalizeBatchSize(value: number | undefined): number {
  if (value === undefined || !Number.isFinite(value)) return MAX_RENDER_BATCH;
  return Math.min(MAX_RENDER_BATCH, Math.max(1, Math.trunc(value)));
}

/** Deterministic JSON used by render keys; sorts object keys recursively. */
function stableStringify(value: unknown): string {
  if (value === undefined || value === null) return "null";
  if (typeof value === "number") {
    return Number.isFinite(value) ? String(value) : "null";
  }
  if (typeof value === "string" || typeof value === "boolean") {
    return JSON.stringify(value);
  }
  if (Array.isArray(value)) {
    return `[${value.map((item) => stableStringify(item)).join(",")}]`;
  }
  if (typeof value === "object") {
    const record = value as Record<string, unknown>;
    const keys = Object.keys(record).sort();
    return `{${keys
      .map((key) => `${JSON.stringify(key)}:${stableStringify(record[key])}`)
      .join(",")}}`;
  }
  return "null";
}

/**
 * Contract render key:
 * version + dlcHash + contextKey + talentId + mastery + rawLevel +
 * effectiveLevel + showPoints + adept + rendererOptions.
 */
export function renderRequestKey(
  context: RenderContext,
  request: TalentRenderRequest,
): string {
  return [
    context.engine.version,
    context.engine.dlcHash,
    context.contextKey,
    request.talentId,
    String(request.mastery),
    String(request.rawLevel),
    String(request.effectiveLevel),
    context.showPoints ? "1" : "0",
    context.adept ? "1" : "0",
    stableStringify(context.rendererOptions ?? {}),
  ].join("\u0000");
}

function contextSignature(context: RenderContext): string {
  return stableStringify({
    version: context.engine.version,
    dlcHash: context.engine.dlcHash,
    contextKey: context.contextKey,
    showPoints: context.showPoints,
    adept: context.adept,
    rendererOptions: context.rendererOptions ?? {},
  });
}

function betterPriority(
  current: RenderPriority,
  incoming: RenderPriority,
): RenderPriority {
  return PRIORITY_RANK[incoming] < PRIORITY_RANK[current] ? incoming : current;
}

function toPublicEntry(entry: InternalEntry): RenderEntry {
  return {
    key: entry.key,
    talentId: entry.request.talentId,
    categoryId: entry.categoryId,
    contextKey: entry.contextKey,
    priority: entry.priority,
    sequence: entry.sequence,
    status: entry.status,
    description: entry.description,
    warnings: entry.warnings,
    error: entry.error,
  };
}

function missingResult(): ApiErrorBody {
  return { error: "renderer returned no result", code: "missing_result" };
}

function failedResult(): ApiErrorBody {
  return { error: "talent render failed", code: "render_error" };
}

export class RenderQueue {
  private context: RenderContext;
  private readonly loader: RenderBatchLoader;
  private readonly debounceMs: number;
  private readonly batchSize: number;

  /** Current-context entries, one per talent. */
  private entries = new Map<string, InternalEntry>();
  /** Last good descriptions retained across a context change. */
  private stale = new Map<string, InternalEntry>();
  private staleContextKey: string | null = null;
  private lastGoodContextKey: string | null = null;

  private timer: ReturnType<typeof setTimeout> | null = null;
  private controller: AbortController | null = null;
  private running = false;
  private drainPromise: Promise<void> | null = null;
  private generation = 0;
  private nextSequence = 0;
  private revision = 0;
  private destroyed = false;

  private state: RenderQueueState;
  private readonly listeners = new Set<StateListener>();

  constructor(options: RenderQueueOptions) {
    this.context = options.context;
    this.loader = options.load;
    this.debounceMs = normalizeDebounce(options.debounceMs);
    this.batchSize = normalizeBatchSize(options.batchSize);
    this.state = this.buildState();
  }

  getState(): RenderQueueState {
    return this.state;
  }

  subscribe(listener: StateListener): () => void {
    this.listeners.add(listener);
    return () => {
      this.listeners.delete(listener);
    };
  }

  /**
   * Enqueue work. Duplicate requests for the same talent+context coalesce:
   * queued duplicates only keep the highest priority, changed render inputs
   * replace the older request, and ready entries are not re-rendered.
   */
  enqueue(
    requests: readonly TalentRenderRequest[],
    priority: RenderPriority = "visible",
  ): void {
    if (this.destroyed || requests.length === 0) return;

    let changed = false;
    let schedule = false;

    for (const source of requests) {
      const request: TalentRenderRequest = {
        ...source,
        categoryId: source.categoryId ?? null,
      };
      const key = renderRequestKey(this.context, request);
      const existing = this.entries.get(request.talentId);

      if (existing && existing.key === key) {
        if (existing.status === "ready") continue;

        const upgraded = betterPriority(existing.priority, priority);
        if (upgraded !== existing.priority) {
          existing.priority = upgraded;
          changed = true;
        }

        if (existing.status === "error") {
          existing.status = "queued";
          existing.description = null;
          existing.warnings = EMPTY_WARNINGS;
          existing.error = null;
          existing.sequence = this.nextSequence++;
          schedule = true;
          changed = true;
        }
        continue;
      }

      this.entries.set(request.talentId, {
        request,
        categoryId: request.categoryId ?? null,
        key,
        contextKey: this.context.contextKey,
        priority,
        sequence: this.nextSequence++,
        status: "queued",
        description: null,
        warnings: EMPTY_WARNINGS,
        error: null,
      });
      schedule = true;
      changed = true;
    }

    if (!changed) return;
    if (schedule) this.schedule();
    this.publish();
  }

  /** Replace the active render context, retaining the last good descriptions. */
  setContext(context: RenderContext): void {
    if (this.destroyed) return;
    if (contextSignature(context) === contextSignature(this.context)) return;

    const previousContextKey = this.context.contextKey;
    this.cancelWork();

    let moved = 0;
    for (const entry of this.entries.values()) {
      if (entry.status !== "ready") continue;
      this.stale.set(entry.request.talentId, entry);
      moved += 1;
    }
    if (moved > 0) this.staleContextKey = previousContextKey;

    this.entries = new Map();
    this.context = context;
    this.publish();
  }

  /** Stop all pending and in-flight work; ready descriptions are kept. */
  cancel(): void {
    if (this.destroyed) return;
    this.cancelWork();
    for (const [talentId, entry] of this.entries) {
      if (entry.status === "queued" || entry.status === "rendering") {
        this.entries.delete(talentId);
      }
    }
    this.publish();
  }

  /** Force the debounce window to close and start the next batches. */
  flush(): Promise<void> {
    if (this.destroyed) return Promise.resolve();
    this.clearTimer();
    return this.startDrain();
  }

  /** Drop all ready and stale descriptions, including across contexts. */
  clear(): void {
    if (this.destroyed) return;
    this.cancelWork();
    this.entries.clear();
    this.stale.clear();
    this.staleContextKey = null;
    this.lastGoodContextKey = null;
    this.publish();
  }

  destroy(): void {
    if (this.destroyed) return;
    this.destroyed = true;
    this.cancelWork();
    this.entries.clear();
    this.stale.clear();
    this.state = this.buildState();
    this.listeners.clear();
  }

  /** Current-context entry for a talent, if one exists. */
  getEntry(talentId: string): RenderEntry | undefined {
    const entry = this.entries.get(talentId);
    return entry ? toPublicEntry(entry) : undefined;
  }

  /** Last good description retained from a previous context. */
  getStaleEntry(talentId: string): RenderEntry | undefined {
    const entry = this.stale.get(talentId);
    return entry ? toPublicEntry(entry) : undefined;
  }

  /**
   * Best description to keep visible: a ready current entry, otherwise the
   * retained previous-context entry, otherwise the current queued/error entry.
   */
  getDisplayEntry(talentId: string): RenderEntry | undefined {
    const current = this.entries.get(talentId);
    if (current?.status === "ready") return toPublicEntry(current);
    const stale = this.stale.get(talentId);
    if (stale) return toPublicEntry(stale);
    return current ? toPublicEntry(current) : undefined;
  }

  private buildState(): RenderQueueState {
    const entries = [...this.entries.values()]
      .sort((a, b) => a.sequence - b.sequence)
      .map(toPublicEntry);
    let pending = 0;
    let inFlight = 0;
    let ready = 0;
    let failed = 0;
    for (const entry of this.entries.values()) {
      switch (entry.status) {
        case "queued":
          pending += 1;
          break;
        case "rendering":
          inFlight += 1;
          break;
        case "ready":
          ready += 1;
          break;
        case "error":
          failed += 1;
          break;
      }
    }

    const phase: RenderQueuePhase =
      this.running || inFlight > 0
        ? "rendering"
        : pending > 0
          ? "debouncing"
          : "idle";

    return Object.freeze({
      contextKey: this.context.contextKey,
      phase,
      pending,
      inFlight,
      ready,
      failed,
      entries: Object.freeze(entries),
      isStale: this.stale.size > 0,
      staleContextKey: this.stale.size > 0 ? this.staleContextKey : null,
      lastGoodContextKey: this.lastGoodContextKey,
      batchSize: this.batchSize,
      revision: this.revision,
    });
  }

  private publish(): void {
    if (this.destroyed) return;
    this.revision += 1;
    this.state = this.buildState();
    for (const listener of [...this.listeners]) listener(this.state);
  }

  private hasQueued(): boolean {
    for (const entry of this.entries.values()) {
      if (entry.status === "queued") return true;
    }
    return false;
  }

  private clearTimer(): void {
    if (this.timer === null) return;
    clearTimeout(this.timer);
    this.timer = null;
  }

  private schedule(): void {
    if (this.destroyed || this.running || this.timer !== null) return;
    if (!this.hasQueued()) return;
    this.timer = setTimeout(() => {
      this.timer = null;
      void this.startDrain();
    }, this.debounceMs);
  }

  private cancelWork(): void {
    this.generation += 1;
    this.clearTimer();
    if (this.controller) {
      this.controller.abort();
      this.controller = null;
    }
    this.running = false;
    this.drainPromise = null;
  }

  private startDrain(): Promise<void> {
    if (this.destroyed) return Promise.resolve();
    if (this.running && this.drainPromise) return this.drainPromise;

    this.clearTimer();
    if (!this.hasQueued()) {
      this.publish();
      return Promise.resolve();
    }

    this.running = true;
    const token = this.generation;
    const promise = this.drainLoop(token).finally(() => {
      // A newer generation owns `running` after a context change/cancel.
      if (token !== this.generation) return;
      this.running = false;
      this.drainPromise = null;
      this.publish();
      this.schedule();
    });

    this.drainPromise = promise;
    this.publish();
    return promise;
  }

  private async drainLoop(token: number): Promise<void> {
    while (token === this.generation) {
      const batch = this.takeBatch();
      if (batch.length === 0) break;
      await this.runBatch(batch, token);
    }
  }

  /** Visible first, then known, then available; insertion order breaks ties. */
  private takeBatch(): InternalEntry[] {
    const queued: InternalEntry[] = [];
    for (const entry of this.entries.values()) {
      if (entry.status === "queued") queued.push(entry);
    }
    queued.sort(
      (a, b) =>
        PRIORITY_RANK[a.priority] - PRIORITY_RANK[b.priority] ||
        a.sequence - b.sequence,
    );

    const batch = queued.slice(0, this.batchSize);
    for (const entry of batch) entry.status = "rendering";
    if (batch.length > 0) this.publish();
    return batch;
  }

  private async runBatch(
    batch: readonly InternalEntry[],
    token: number,
  ): Promise<void> {
    const controller = new AbortController();
    this.controller = controller;

    let results: readonly RenderBatchItem[] | null = null;
    let failure: unknown = null;
    try {
      results = await this.loader({
        context: this.context,
        items: batch.map((entry) => entry.request),
        signal: controller.signal,
      });
    } catch (error) {
      failure = error;
    } finally {
      if (this.controller === controller) this.controller = null;
    }

    // A context change or cancel invalidates this batch. Never let a late
    // response overwrite newer state.
    if (token !== this.generation) return;

    const byTalent = new Map<string, RenderBatchItem>();
    if (results) {
      for (const result of results) {
        if (result && typeof result.talentId === "string") {
          byTalent.set(result.talentId, result);
        }
      }
    }

    let changed = false;
    for (const rendered of batch) {
      const talentId = rendered.request.talentId;
      const current = this.entries.get(talentId);
      // The request was replaced while the batch was in flight.
      if (!current || current.key !== rendered.key) continue;

      if (failure) {
        current.status = "error";
        current.description = null;
        current.warnings = EMPTY_WARNINGS;
        current.error = normalizeApiError(failure);
        changed = true;
        continue;
      }

      const result = byTalent.get(talentId);
      if (!result) {
        current.status = "error";
        current.description = null;
        current.warnings = EMPTY_WARNINGS;
        current.error = missingResult();
      } else if (!result.ok) {
        current.status = "error";
        current.description = null;
        current.warnings = EMPTY_WARNINGS;
        current.error = result.error ?? failedResult();
      } else {
        current.status = "ready";
        current.description = result.description ?? "";
        current.warnings = Array.isArray(result.warnings)
          ? [...result.warnings]
          : EMPTY_WARNINGS;
        current.error = null;
        this.stale.delete(talentId);
        this.lastGoodContextKey = this.context.contextKey;
      }
      changed = true;
    }

    if (changed) this.publish();
  }
}
