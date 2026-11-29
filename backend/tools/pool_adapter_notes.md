# Worker pool adapter notes (T3.2)

`backend/worker_pool.py` and `backend/cache.py` are standalone modules. This
task does **not** edit `backend/server.py` or `backend/lua/worker.lua`; this note
is the handoff for the integration owner.

## Modules

- `worker_pool.WorkerPool(factory, size=1, *, max_waiters=size*4,
  acquire_timeout=30.0, retries=1, prewarm=True, logger=None)`
- `pool.request(payload, timeout=None)` mirrors `LuaWorker.request`.
- `pool.lease(timeout=None)` is a context manager returning a `WorkerLease`;
  all calls in the lease stay on one VM.
- `lease.request(payload, timeout=None)` retries once only when the bound
  worker process is dead. Ordinary render errors are not retried.
- `pool.health()` returns a JSON-safe dict for `/health`.
- `PoolBusy.status == 429`, `PoolTimeout/PoolClosed/WorkerPoolError.status == 503`.
- `cache.DescriptionCache(max_entries=1024)` wraps a thread-safe LRU and
  coalesces concurrent misses (`get_or_render`).
- Key builders: `cache.catalog_key`, `cache.preset_key`,
  `cache.snapshot_key`, `cache.talent_key`.

## `LuaWorker` constructor and API

Current definition: `backend/server.py:643`.

```python
LuaWorker(root: Path, version: str, luajit: str, timeout: float = 120.0)
```

Public surface used by the pool: `start()`, `request(payload, timeout=None)`,
`close()`. Liveness is read from `LuaWorker.proc.poll()`; transport failures
such as `"Lua worker exited while handling request"` and
`"Lua worker pipe failed"` are also treated as death.

## Exact call sites the integration owner must wire

Line numbers are for the current merge base.

1. Construct/start the worker: `backend/server.py:1102-1103`.
   Replace with a factory closure over `root`, `version`, and `args.luajit`,
   then `pool = WorkerPool(factory, size=int(os.environ.get("TOME_WORKERS", "1")))`.
2. Injected worker: `backend/server.py:1106` (`server.worker = worker`).
   Add `server.pool = pool`; either keep `server.worker` as a compatibility
   alias for `pool` or change `ApiHandler.worker`.
3. Handler worker accessor: `backend/server.py:733-735`
   (`ApiHandler.worker` returns `self.server.worker`).
4. Direct `self.worker.request(...)` calls:
   - `backend/server.py:865` — `POST /talents` (`describe_many`)
   - `backend/server.py:872` — `POST /talents/{id}` (`describe_many`)
   - `backend/server.py:966` — `GET /health` (`stats`)
   - `backend/server.py:991` — `GET /categories`
   - `backend/server.py:1019` — `GET /talents` (`list`)
   - `backend/server.py:1040` — `GET /talents/{id}` (`describe`)
5. `CatalogService`/`SnapshotService` worker callables:
   `backend/server.py:1111-1112`. Pass `pool.request` (both only need the
   one-request callable). `POST /builder/snapshot` reaches this through
   `server.snapshot.handle` at `backend/server.py:843`.
6. Shutdown: `backend/server.py:1126` (`worker.close()`); replace with
   `pool.close()`.
7. Type annotation / fields: `backend/server.py:1066-1075`. Change/add
   `worker: LuaWorker` to `pool: WorkerPool`, plus `cache: DescriptionCache`,
   `dlc_hash: str`, and optionally `workers: int`.

## `/health` fields to merge

`pool.health()` supplies:

```
status, size, worker_count, available, in_use, waiters, max_waiters,
requests, failures, retries, retired,
workers: [{id, state, pid, requests, failures, restarts, last_error}]
```

`state` is `"idle"`, `"busy"`, or `"dead"`. `status` is `"ok"`,
`"degraded"`, `"unavailable"`, or `"closed"`.

The existing `/health` handler (`backend/server.py:965-978`) currently asks a
worker for `stats` and rewrites `status` to `"ok"`. Suggested shape:

```python
pool_health = self.server.pool.health()
try:
    response = self.server.pool.request({"op": "stats"})
except Exception as exc:
    pool_health["stats_error"] = str(exc)
else:
    pool_health.update(response.get("stats", {}))
pool_health.update({"version": ..., "tome_root": ..., "uptime_s": ...})
if pool_health["status"] in {"unavailable", "closed"}:
    ...  # 503
```

Do not report `"status": "ok"` when `pool_health["status"]` is degraded.

## Shared cache wiring

`server.py` already computes `context_key` over canonical `player` + `derived`
at `backend/server.py:420-427` and includes it in `describe_many` payloads at
`backend/server.py:473-480`.

1. Add a process-wide `DescriptionCache` to `ApiServer`.
2. Obtain a stable `dlc_hash` / `dlcHash`. `prepare_runtime()` already returns
   the sorted addon keys (`backend/server.py:604`), but `main()` discards them
   at `backend/server.py:1100`; capture them and hash the canonical list (for
   example `sha256(canonical_json(addons))`), or reuse the engine identity
   already produced by the builder catalog.
3. For single-talent `POST /talents/{id}`, build
   `cache.talent_key(version=server.version, dlc_hash=..., talent_id=...,
   context_key=payload["context_key"], mastery=..., raw_level=...,
   effective_level=..., show_points=payload["show_points"],
   adept=payload["adept"], renderer_options=...)`.
4. For batch `POST /talents`, cache is per talent/option pair. If the batch
   becomes multiple worker requests, hold one `pool.lease()` across them so
   character context is applied once; the current single `describe_many`
   payload can use `pool.request`.
5. Do not cache error envelopes. Cache only `{"ok": True, ...}` responses.
6. Clear/invalidate the shared cache on engine or DLC reload. Worker restart
   alone does not invalidate: the engine identity is unchanged.
7. Map `PoolBusy` to HTTP 429 explicitly; the generic handler at
   `backend/server.py:1062-1063` would otherwise return 503.

## Worker side

No `backend/lua/worker.lua` change is required. Each pool entry is an existing
`LuaWorker` process with its own `READY` handshake and JSON-lines protocol.

## Tests

```sh
python3 -m unittest backend.test_worker_pool -v
python3 -m unittest discover -s backend -p 'test_*.py'
```
