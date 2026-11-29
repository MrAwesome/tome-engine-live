"""Bounded pool of single-threaded engine workers.

Each :class:`LuaWorker` is one LuaJIT process with one engine VM, so it can
only handle one request at a time.  This module adds the scheduling layer:

* a fixed set of prewarmed workers,
* a bounded wait queue (overload raises :class:`PoolBusy` -> HTTP 429),
* a per-request lease so batches keep one worker and one character context,
* one retry when the leased worker process has died,
* health data suitable for merging into ``GET /health``.

``WorkerPool.request`` intentionally matches ``LuaWorker.request``'s callable
shape so existing ``CatalogService(worker.request)`` /
``SnapshotService(worker.request)`` wiring can point at the pool.  Callers that
need several requests on the same VM should use ``with pool.lease() as lease``.
"""

from __future__ import annotations

import contextlib
import threading
import time
from collections import deque
from dataclasses import dataclass
from typing import Any, Callable, Iterator, Mapping


class WorkerPoolError(RuntimeError):
    """Base error for pool-level failures (HTTP 503 unless overridden)."""

    status = 503
    code = "worker_unavailable"


class PoolBusy(WorkerPoolError):
    """The bounded wait queue is full; callers should retry later."""

    status = 429
    code = "worker_busy"


class PoolTimeout(WorkerPoolError):
    """No worker became free within the acquisition timeout."""

    status = 503
    code = "worker_timeout"


class PoolClosed(WorkerPoolError):
    """The pool is shutting down and no longer accepts work."""

    status = 503
    code = "worker_pool_closed"


class WorkerDied(RuntimeError):
    """Optional marker a worker adapter can raise when the process is gone.

    The pool also detects death through ``is_alive()``/``poll()`` and the
    transport error text raised by ``LuaWorker.request``, so adapters do not
    have to use this class.
    """


# LuaWorker.request raises RuntimeError with these transport messages.  Keep
# the text check as a fallback: proc.poll() can briefly return None while the
# child is still exiting after EOF on stdout.
_DEATH_MARKERS = (
    "Lua worker exited while handling request",
    "Lua worker pipe failed",
    "Lua worker is not running",
    "Lua worker exited during startup",
    "Lua worker closed stdout",
)


@dataclass
class _Slot:
    id: int
    worker: Any
    leased: bool = False
    requests: int = 0
    failures: int = 0
    restarts: int = 0
    last_error: str | None = None


@dataclass
class _Waiter:
    slot: _Slot | None = None


def _close_worker(worker: Any) -> None:
    close = getattr(worker, "close", None)
    if callable(close):
        try:
            close()
        except Exception:
            pass


def _worker_pid(worker: Any) -> int | None:
    proc = getattr(worker, "proc", None)
    pid = getattr(proc, "pid", None)
    if pid is None:
        pid = getattr(worker, "pid", None)
    return pid


def worker_is_dead(worker: Any) -> bool:
    """Best-effort liveness probe for a pool worker.

    Supported adapters:

    * ``is_alive() -> bool`` (fakes, process wrappers),
    * ``poll() -> int | None`` (``subprocess.Popen``-like),
    * ``proc.poll()`` (the current ``LuaWorker``),
    * a truthy ``dead`` attribute.
    """

    if getattr(worker, "dead", False):
        return True

    is_alive = getattr(worker, "is_alive", None)
    if callable(is_alive):
        try:
            return not bool(is_alive())
        except Exception:
            return True

    poll = getattr(worker, "poll", None)
    if callable(poll):
        try:
            return poll() is not None
        except Exception:
            return True

    proc = getattr(worker, "proc", None)
    proc_poll = getattr(proc, "poll", None)
    if callable(proc_poll):
        try:
            return proc_poll() is not None
        except Exception:
            return True

    return False


def worker_failure_means_death(exc: BaseException, worker: Any) -> bool:
    """Return True only for failures that should be retried on a new process."""

    if isinstance(exc, WorkerDied) or getattr(exc, "worker_died", False):
        return True
    if worker_is_dead(worker):
        return True
    text = str(exc)
    return any(marker in text for marker in _DEATH_MARKERS)


class WorkerLease:
    """One worker reserved for the duration of a request or batch.

    The lease retries a single request once if the bound worker process dies.
    The replacement worker becomes the lease's worker, so subsequent calls in
    the same batch use it.
    """

    def __init__(self, pool: "WorkerPool", slot: _Slot):
        self._pool = pool
        self._slot: _Slot | None = slot
        self._released = False

    @property
    def worker(self) -> Any:
        if self._slot is None:
            raise RuntimeError("worker lease is not active")
        return self._slot.worker

    @property
    def worker_id(self) -> int:
        if self._slot is None:
            raise RuntimeError("worker lease is not active")
        return self._slot.id

    @property
    def released(self) -> bool:
        return self._released

    def request(
        self, payload: Mapping[str, Any], timeout: float | None = None
    ) -> dict[str, Any]:
        if self._released or self._slot is None:
            raise RuntimeError("worker lease has already been released")
        return self._pool._request_on_lease(self, payload, timeout)

    def release(self) -> None:
        if self._released:
            return
        self._released = True
        slot = self._slot
        self._slot = None
        if slot is not None:
            self._pool._release_slot(slot)


class WorkerPool:
    """Fixed-size pool of prewarmed, single-request engine workers.

    ``factory`` is called once per worker and must return an object with
    ``start()``, ``request(payload, timeout=None)``, and ``close()``.  The
    current integration wiring is::

        pool = WorkerPool(
            lambda: LuaWorker(root, version, args.luajit, timeout=args.startup_timeout),
            size=int(os.environ.get("TOME_WORKERS", "1")),
        )

    ``max_waiters=None`` means ``size * 4``.  ``acquire_timeout`` is the default
    time an HTTP thread may wait for a free worker.  ``retries=1`` is the
    contract's "retry once on worker death".
    """

    def __init__(
        self,
        factory: Callable[[], Any],
        size: int = 1,
        *,
        max_waiters: int | None = None,
        acquire_timeout: float = 30.0,
        retries: int = 1,
        prewarm: bool = True,
        logger: Callable[[str], None] | None = None,
    ) -> None:
        self._factory = factory
        self._size = max(1, int(size))
        self._max_waiters = (
            self._size * 4 if max_waiters is None else max(0, int(max_waiters))
        )
        self._acquire_timeout = max(0.0, float(acquire_timeout))
        self._retries = max(0, int(retries))
        self._logger = logger

        self._cond = threading.Condition()
        self._start_lock = threading.Lock()
        self._slots: list[_Slot] = []
        self._idle: deque[_Slot] = deque()
        self._waiters: deque[_Waiter] = deque()
        self._next_id = 0
        self._started = False
        self._closed = False

        self._requests = 0
        self._failures = 0
        self._retry_count = 0
        self._retired = 0

        if prewarm:
            self.start()

    # -- lifecycle ---------------------------------------------------------

    def start(self) -> None:
        """Create all workers.  Idempotent."""

        with self._start_lock:
            with self._cond:
                if self._closed:
                    raise PoolClosed("worker pool is closed")
                if self._started:
                    return
                self._started = True
                needed = self._size - len(self._slots)

            created: list[_Slot] = []
            try:
                for _ in range(max(0, needed)):
                    created.append(self._spawn_slot())
            except Exception:
                for slot in created:
                    _close_worker(slot.worker)
                with self._cond:
                    self._started = False
                raise

            with self._cond:
                closed = self._closed
                if not closed:
                    for slot in created:
                        self._slots.append(slot)
                        self._idle.append(slot)
                    self._cond.notify_all()

            if closed:
                for slot in created:
                    _close_worker(slot.worker)
                raise PoolClosed("worker pool is closed")

    def close(self) -> None:
        """Stop accepting work and close every worker.  Idempotent."""

        with self._cond:
            if self._closed:
                return
            self._closed = True
            slots = list(self._slots)
            self._slots.clear()
            self._idle.clear()
            self._waiters.clear()
            self._cond.notify_all()

        for slot in slots:
            _close_worker(slot.worker)

    def __enter__(self) -> "WorkerPool":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    # -- acquisition -------------------------------------------------------

    def acquire(self, timeout: float | None = None) -> WorkerLease:
        """Lease one worker, waiting at most ``timeout`` seconds.

        Raises :class:`PoolBusy` when the bounded wait queue is full and
        :class:`PoolTimeout` when no worker frees up in time.
        """

        wait_for = self._acquire_timeout if timeout is None else max(0.0, float(timeout))
        deadline = time.monotonic() + wait_for

        with self._cond:
            while True:
                if self._closed:
                    raise PoolClosed("worker pool is closed")

                if self._idle:
                    slot = self._idle.popleft()
                    slot.leased = True
                    return WorkerLease(self, slot)

                if len(self._waiters) >= self._max_waiters:
                    raise PoolBusy(
                        f"worker pool queue is full ({self._max_waiters} waiting)"
                    )

                waiter = _Waiter()
                self._waiters.append(waiter)
                try:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise PoolTimeout("timed out waiting for a worker")
                    if not self._cond.wait(remaining):
                        if waiter.slot is not None:
                            slot = waiter.slot
                            waiter.slot = None
                            slot.leased = True
                            return WorkerLease(self, slot)
                        raise PoolTimeout("timed out waiting for a worker")
                    if waiter.slot is not None:
                        slot = waiter.slot
                        waiter.slot = None
                        slot.leased = True
                        return WorkerLease(self, slot)
                finally:
                    try:
                        self._waiters.remove(waiter)
                    except ValueError:
                        pass

    @contextlib.contextmanager
    def lease(self, timeout: float | None = None) -> Iterator[WorkerLease]:
        """Context manager form of :meth:`acquire`."""

        lease = self.acquire(timeout)
        try:
            yield lease
        finally:
            lease.release()

    # -- requests ----------------------------------------------------------

    def request(
        self, payload: Mapping[str, Any], timeout: float | None = None
    ) -> dict[str, Any]:
        """Lease a worker for one request and return its JSON response."""

        with self.lease() as lease:
            return lease.request(payload, timeout=timeout)

    def _request_on_lease(
        self,
        lease: WorkerLease,
        payload: Mapping[str, Any],
        timeout: float | None,
    ) -> dict[str, Any]:
        slot = lease._slot
        if slot is None:
            raise RuntimeError("worker lease has already been released")

        attempt = 0
        while True:
            try:
                response = slot.worker.request(payload, timeout)
            except Exception as exc:
                self._record_failure(slot, exc)

                if not worker_failure_means_death(exc, slot.worker):
                    raise

                replacement = self._retire_and_replace(slot)
                lease._slot = replacement

                if attempt < self._retries:
                    attempt += 1
                    with self._cond:
                        self._retry_count += 1
                    if self._logger is not None:
                        self._logger(
                            f"worker {slot.id} died; retried on worker "
                            f"{replacement.id} ({exc})"
                        )
                    slot = replacement
                    continue
                raise

            with self._cond:
                slot.requests += 1
                self._requests += 1
            return response

    # -- internals ---------------------------------------------------------

    def _spawn_slot(self) -> _Slot:
        with self._cond:
            slot_id = self._next_id
            self._next_id += 1

        worker = self._factory()
        start = getattr(worker, "start", None)
        if callable(start):
            try:
                start()
            except Exception:
                _close_worker(worker)
                raise
        return _Slot(id=slot_id, worker=worker)

    def _record_failure(self, slot: _Slot, exc: BaseException) -> None:
        with self._cond:
            slot.failures += 1
            slot.last_error = f"{type(exc).__name__}: {exc}"
            self._failures += 1

    def _retire_and_replace(self, slot: _Slot) -> _Slot:
        """Remove a dead worker and add a fresh replacement.

        The replacement is returned unleased; the caller assigns it to its
        lease.  It is already counted in the pool.
        """

        with self._cond:
            if slot in self._slots:
                self._slots.remove(slot)
            try:
                self._idle.remove(slot)
            except ValueError:
                pass
            self._retired += 1
            restarts = slot.restarts + 1
            closed = self._closed

        _close_worker(slot.worker)
        if closed:
            raise PoolClosed("worker pool is closed")

        try:
            replacement = self._spawn_slot()
        except Exception as exc:
            with self._cond:
                self._cond.notify_all()
            raise WorkerPoolError(f"failed to restart worker: {exc}") from exc

        replacement.restarts = restarts
        with self._cond:
            if self._closed:
                self._cond.notify_all()
                closed = True
            else:
                self._slots.append(replacement)
                closed = False
                self._cond.notify_all()

        if closed:
            _close_worker(replacement.worker)
            raise PoolClosed("worker pool is closed")
        return replacement

    def _release_slot(self, slot: _Slot) -> None:
        to_close: list[Any] = []
        with self._cond:
            slot.leased = False
            if slot not in self._slots:
                return
            if self._closed:
                self._slots.remove(slot)
                to_close.append(slot.worker)
            elif self._waiters:
                waiter = self._waiters.popleft()
                waiter.slot = slot
                self._cond.notify_all()
            else:
                self._idle.append(slot)
                self._cond.notify()

        for worker in to_close:
            _close_worker(worker)

    # -- introspection -----------------------------------------------------

    def health(self) -> dict[str, Any]:
        """Return JSON-safe pool state for ``GET /health``."""

        with self._cond:
            workers = []
            alive = 0
            for slot in self._slots:
                dead = worker_is_dead(slot.worker)
                if not dead:
                    alive += 1
                workers.append(
                    {
                        "id": slot.id,
                        "state": "dead" if dead else ("busy" if slot.leased else "idle"),
                        "pid": _worker_pid(slot.worker),
                        "requests": slot.requests,
                        "failures": slot.failures,
                        "restarts": slot.restarts,
                        "last_error": slot.last_error,
                    }
                )

            if self._closed:
                status = "closed"
            elif not self._slots:
                status = "unavailable"
            elif alive == len(self._slots):
                status = "ok"
            else:
                status = "degraded"

            return {
                "status": status,
                "size": self._size,
                "worker_count": len(self._slots),
                "available": len(self._idle),
                "in_use": sum(1 for slot in self._slots if slot.leased),
                "waiters": len(self._waiters),
                "max_waiters": self._max_waiters,
                "requests": self._requests,
                "failures": self._failures,
                "retries": self._retry_count,
                "retired": self._retired,
                "workers": workers,
            }

    @property
    def size(self) -> int:
        return self._size

    def __len__(self) -> int:
        with self._cond:
            return len(self._slots)


__all__ = [
    "PoolBusy",
    "PoolClosed",
    "PoolTimeout",
    "WorkerDied",
    "WorkerLease",
    "WorkerPool",
    "WorkerPoolError",
    "worker_failure_means_death",
    "worker_is_dead",
]
