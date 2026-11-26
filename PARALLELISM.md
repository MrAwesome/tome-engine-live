# Parallelism design notes

Current service is correct but serial: `ThreadingHTTPServer` accepts concurrent
HTTP requests, but every request queues behind `LuaWorker.lock` because there is
one LuaJIT process.

## Why one request entity is not enough

A LuaJIT process is one Lua VM. It has one global `game`, one `game.player`, one
`Actor.talents_def`, and the renderer keeps mutable module state in
`spoilers.active` / `spoilers.used`. Talent `info()` closures also read
`game.player` and other globals directly.

Creating a temporary actor per request is useful for isolation, but it does not
make renders safe to run concurrently inside one VM. Two renders would still
race on the same globals.

## Target design

```
ThreadingHTTPServer
  -> WorkerPool (bounded queue / lease)
       -> LuaWorker 0  (own LuaJIT process, own engine, own fake player)
       -> LuaWorker 1
       -> LuaWorker N
```

- Each `LuaWorker` stays single-threaded and handles one request at a time.
- A request leases one worker for the whole request. A batch stays on one
  worker so the character context is applied once.
- Prewarm workers at startup. `TOME_WORKERS` controls the pool size; default 1.
- If a worker dies, kill it, respawn it, and retry the request once. Rendering
  is read-only from the API's perspective.
- HTTP threads wait for a free worker. Queue must be bounded; overload should
  return `503` or `429` instead of piling up forever.
- `/health` should report each worker's state.

Pool size is memory-bound, not core-bound. Each worker loads the full ToME
engine. Measure RSS before increasing it. A 16 GB machine may only support a
handful of workers.

## Per-request state

Even with a worker pool, each request needs a clean character context:

- Best: one persistent fake player per worker. Apply the requested character
  fields, render, then restore every touched field in `pcall`/`finally`.
- A fresh `Actor.new` per request also works, but requires swapping
  `game.player` and fixing the renderer's module-level alias. More churn, no
  parallelism gain.
- Always reset `spoilers.active`, `spoilers.used`, inventory hacks, and
  temporary/raw fields, including on render errors.
- A batch should apply the character once, render its talents, then restore.

## Cache

Current cache lives inside the Lua worker. With a pool, that becomes N separate
caches and duplicate work.

Move the canonical response cache to Python as a shared LRU. Key includes:

- ToME version and loaded DLC/addon set
- talent id
- mastery
- effective talent level
- raw talent level
- canonical `player` + `derived` character JSON

A small per-worker L1 cache can stay, but the shared cache should be the source
of truth across users.

## What not to do

Do not try to render multiple requests concurrently in one VM with coroutines.
Rendering is CPU-bound, and shared engine globals still require serialization.
Process isolation is simpler and safer.
