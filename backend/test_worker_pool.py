#!/usr/bin/env python3
"""Tests for the bounded worker pool and shared cache modules."""

from __future__ import annotations

import sys
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

import cache as shared_cache  # noqa: E402
import worker_pool  # noqa: E402


class FakeWorker:
    def __init__(self, name: str = "fake"):
        self.name = name
        self.started = False
        self.closed = False
        self._alive = True
        self.payloads = []

    def start(self):
        self.started = True

    def is_alive(self):
        return self._alive

    def close(self):
        self.closed = True
        self._alive = False

    def request(self, payload, timeout=None):
        self.payloads.append(payload)
        return {"ok": True, "worker": self.name, "payload": payload}


class ProbeWorker(FakeWorker):
    def __init__(self, probe, name="probe"):
        super().__init__(name)
        self.probe = probe

    def request(self, payload, timeout=None):
        with self.probe.lock:
            self.probe.active += 1
            self.probe.max_active = max(self.probe.max_active, self.probe.active)
        time.sleep(0.05)
        with self.probe.lock:
            self.probe.active -= 1
        return {"ok": True, "worker": self.name, "payload": payload}


class Probe:
    def __init__(self):
        self.lock = threading.Lock()
        self.active = 0
        self.max_active = 0


class WorkerPoolConcurrencyTest(unittest.TestCase):
    def test_pool_runs_up_to_size_workers_at_once(self):
        probe = Probe()
        pool = worker_pool.WorkerPool(
            lambda: ProbeWorker(probe), size=2, acquire_timeout=5
        )
        self.addCleanup(pool.close)

        with ThreadPoolExecutor(max_workers=4) as executor:
            results = list(executor.map(lambda n: pool.request({"n": n}), range(4)))

        self.assertEqual(probe.max_active, 2)
        self.assertEqual([item["payload"]["n"] for item in results], [0, 1, 2, 3])
        health = pool.health()
        self.assertEqual(health["status"], "ok")
        self.assertEqual(health["worker_count"], 2)
        self.assertEqual(health["requests"], 4)
        self.assertEqual(health["in_use"], 0)
        self.assertEqual(health["available"], 2)

    def test_lease_keeps_one_worker_for_a_batch(self):
        pool = worker_pool.WorkerPool(lambda: FakeWorker(), size=2)
        self.addCleanup(pool.close)

        with pool.lease() as lease:
            worker_id = lease.worker_id
            first = lease.request({"op": "describe", "id": "T_ONE"})
            second = lease.request({"op": "describe", "id": "T_TWO"})

        self.assertEqual(first["worker"], second["worker"])
        self.assertEqual(worker_id, 0)
        self.assertTrue(lease.released)

    def test_bounded_wait_queue_rejects_overload(self):
        pool = worker_pool.WorkerPool(
            lambda: FakeWorker(),
            size=1,
            max_waiters=1,
            acquire_timeout=2,
        )
        self.addCleanup(pool.close)

        held = pool.acquire()
        self.addCleanup(held.release)
        waiter_result = {}

        def wait_for_worker():
            try:
                lease = pool.acquire(timeout=2)
            except Exception as exc:  # pragma: no cover - failure path
                waiter_result["error"] = exc
            else:
                waiter_result["worker_id"] = lease.worker_id
                lease.release()

        thread = threading.Thread(target=wait_for_worker)
        thread.start()
        deadline = time.monotonic() + 2
        while pool.health()["waiters"] != 1 and time.monotonic() < deadline:
            time.sleep(0.01)

        self.assertEqual(pool.health()["waiters"], 1)
        with self.assertRaises(worker_pool.PoolBusy):
            pool.acquire(timeout=2)

        held.release()
        thread.join(timeout=2)
        self.assertFalse(thread.is_alive())
        self.assertNotIn("error", waiter_result)
        self.assertEqual(waiter_result["worker_id"], 0)


class WorkerDeathRetryTest(unittest.TestCase):
    def test_retries_once_on_worker_death(self):
        created = []

        class DyingWorker(FakeWorker):
            def request(self, payload, timeout=None):
                if not self.payloads:
                    self.payloads.append(payload)
                    self._alive = False
                    raise RuntimeError("Lua worker exited while handling request")
                return super().request(payload, timeout)

        def factory():
            if not created:
                worker = DyingWorker(name="worker-0")
            else:
                worker = FakeWorker(name=f"worker-{len(created)}")
            created.append(worker)
            return worker

        pool = worker_pool.WorkerPool(factory, size=1)
        self.addCleanup(pool.close)

        response = pool.request({"op": "describe", "id": "T_ONE"})

        self.assertEqual(response["worker"], "worker-1")
        self.assertEqual(len(created), 2)
        self.assertTrue(created[0].closed)
        health = pool.health()
        self.assertEqual(health["retries"], 1)
        self.assertEqual(health["retired"], 1)
        self.assertEqual(health["workers"][0]["restarts"], 1)
        self.assertEqual(health["requests"], 1)

    def test_retries_only_once_then_raises(self):
        created = []

        class AlwaysDying(FakeWorker):
            def request(self, payload, timeout=None):
                self._alive = False
                raise RuntimeError("Lua worker exited while handling request")

        def factory():
            worker = AlwaysDying(name=f"worker-{len(created)}")
            created.append(worker)
            return worker

        pool = worker_pool.WorkerPool(factory, size=1)
        self.addCleanup(pool.close)

        with self.assertRaises(RuntimeError):
            pool.request({"op": "describe"})

        self.assertEqual(len(created), 3)  # initial + one retry + replacement
        health = pool.health()
        self.assertEqual(health["retries"], 1)
        self.assertEqual(health["retired"], 2)

    def test_ordinary_render_error_is_not_retried(self):
        created = []

        class RenderError(FakeWorker):
            def request(self, payload, timeout=None):
                raise RuntimeError("unknown talent")

        def factory():
            worker = RenderError(name=f"worker-{len(created)}")
            created.append(worker)
            return worker

        pool = worker_pool.WorkerPool(factory, size=1)
        self.addCleanup(pool.close)

        with self.assertRaisesRegex(RuntimeError, "unknown talent"):
            pool.request({"op": "describe"})

        self.assertEqual(len(created), 1)
        health = pool.health()
        self.assertEqual(health["retries"], 0)
        self.assertEqual(health["failures"], 1)
        self.assertEqual(health["workers"][0]["failures"], 1)

    def test_pid_based_death_detection(self):
        class Proc:
            def __init__(self, code):
                self._code = code
                self.pid = 4242

            def poll(self):
                return self._code

        class ProcWorker:
            def __init__(self, die: bool):
                self.proc = Proc(None)
                self.die = die
                self.closed = False
                self.payloads = []

            def start(self):
                pass

            def close(self):
                self.closed = True

            def request(self, payload, timeout=None):
                if self.die:
                    self.die = False
                    self.proc._code = 1
                    raise RuntimeError("broken pipe")
                self.payloads.append(payload)
                return {"ok": True, "worker": "proc"}

        created = []

        def factory():
            worker = ProcWorker(die=not created)
            created.append(worker)
            return worker

        pool = worker_pool.WorkerPool(factory, size=1)
        self.addCleanup(pool.close)
        response = pool.request({"op": "list"})
        self.assertEqual(response["worker"], "proc")
        self.assertEqual(len(created), 2)


class CacheKeyTest(unittest.TestCase):
    def base_talent_kwargs(self):
        return {
            "version": "1.7.6",
            "dlc_hash": "abc123",
            "talent_id": "T_FIRE_BREATH",
            "context_key": "ctx",
            "mastery": 1.3,
            "raw_level": 2,
            "effective_level": 3,
            "show_points": False,
            "adept": False,
            "renderer_options": {"colour": True},
        }

    def test_talent_key_covers_every_contract_field(self):
        baseline = shared_cache.talent_key(**self.base_talent_kwargs())
        mutations = [
            ("version", "1.7.5"),
            ("dlc_hash", "other"),
            ("talent_id", "T_FLAME"),
            ("context_key", "other-context"),
            ("mastery", 1.4),
            ("raw_level", 1),
            ("effective_level", 4),
            ("show_points", True),
            ("adept", True),
            ("renderer_options", {"colour": False}),
        ]
        for field, value in mutations:
            with self.subTest(field=field):
                kwargs = self.base_talent_kwargs()
                kwargs[field] = value
                self.assertNotEqual(baseline, shared_cache.talent_key(**kwargs))

    def test_talent_key_normalises_numbers_and_option_order(self):
        first = self.base_talent_kwargs()
        second = self.base_talent_kwargs()
        second["mastery"] = 1.3
        second["renderer_options"] = {"colour": True}
        self.assertEqual(
            shared_cache.talent_key(**first), shared_cache.talent_key(**second)
        )

        integral = self.base_talent_kwargs()
        integral["mastery"] = 1.0
        integral["raw_level"] = 2.0
        decimal = self.base_talent_kwargs()
        decimal["mastery"] = 1
        decimal["raw_level"] = 2
        self.assertEqual(
            shared_cache.talent_key(**integral), shared_cache.talent_key(**decimal)
        )

        ordered_a = self.base_talent_kwargs()
        ordered_b = self.base_talent_kwargs()
        ordered_a["renderer_options"] = {"a": 1, "b": {"x": 2, "y": 3}}
        ordered_b["renderer_options"] = {"b": {"y": 3, "x": 2}, "a": 1}
        self.assertEqual(
            shared_cache.talent_key(**ordered_a),
            shared_cache.talent_key(**ordered_b),
        )

    def test_catalog_preset_and_snapshot_keys(self):
        self.assertEqual(
            shared_cache.catalog_key("1.7.6", "abc"),
            shared_cache.catalog_key("1.7.6", "abc"),
        )
        self.assertNotEqual(
            shared_cache.catalog_key("1.7.6", "abc"),
            shared_cache.catalog_key("1.7.6", "def"),
        )
        self.assertNotEqual(
            shared_cache.preset_key("1.7.6", "abc", "late", False, None),
            shared_cache.preset_key("1.7.6", "abc", "late", True, None),
        )
        self.assertNotEqual(
            shared_cache.preset_key("1.7.6", "abc", "late", False, None),
            shared_cache.preset_key("1.7.6", "abc", "late", False, "spell/fire"),
        )
        snapshot = shared_cache.snapshot_key({"name": "Ada", "level": 50})
        self.assertRegex(snapshot, r"^[0-9a-f]{64}$")
        self.assertEqual(
            snapshot, shared_cache.snapshot_key({"level": 50, "name": "Ada"})
        )
        self.assertNotEqual(
            snapshot, shared_cache.snapshot_key({"name": "Ada", "level": 51})
        )


class LRUCacheTest(unittest.TestCase):
    def test_evicts_least_recently_used_entry(self):
        cache = shared_cache.LRUCache(max_entries=2)
        cache.put("a", 1)
        cache.put("b", 2)
        self.assertEqual(cache.get("a"), 1)  # "a" becomes most recent
        cache.put("c", 3)

        self.assertTrue(cache.contains("a"))
        self.assertFalse(cache.contains("b"))
        self.assertTrue(cache.contains("c"))
        self.assertEqual(cache.stats()["evictions"], 1)

    def test_invalidate_predicate_keeps_other_entries(self):
        cache = shared_cache.LRUCache(max_entries=8)
        cache.put(("talent", "a"), 1)
        cache.put(("talent", "b"), 2)
        cache.put(("catalog",), 3)

        removed = cache.invalidate(lambda key: key[0] == "talent")
        self.assertEqual(removed, 2)
        self.assertEqual(len(cache), 1)
        self.assertTrue(cache.contains(("catalog",)))

    def test_get_or_create_coalesces_concurrent_misses(self):
        cache = shared_cache.LRUCache(max_entries=8)
        calls = 0
        calls_lock = threading.Lock()
        start = threading.Barrier(8)

        def factory():
            nonlocal calls
            with calls_lock:
                calls += 1
            time.sleep(0.05)
            return {"rendered": True}

        def worker():
            start.wait()
            return cache.get_or_create("same-key", factory)

        with ThreadPoolExecutor(max_workers=8) as executor:
            results = list(executor.map(lambda _: worker(), range(8)))

        self.assertEqual(calls, 1)
        self.assertTrue(all(result == {"rendered": True} for result in results))
        self.assertEqual(cache.get("same-key"), {"rendered": True})

    def test_get_or_create_retries_after_factory_failure(self):
        cache = shared_cache.LRUCache(max_entries=8)

        def failing():
            raise RuntimeError("render failed")

        with self.assertRaisesRegex(RuntimeError, "render failed"):
            cache.get_or_create("key", failing)

        self.assertEqual(cache.get_or_create("key", lambda: {"ok": True}), {"ok": True})
        self.assertEqual(cache.stats()["entries"], 1)

    def test_description_cache_wraps_shared_lru(self):
        cache = shared_cache.DescriptionCache(max_entries=2)
        rendered = cache.get_or_render("talent-key", lambda: {"description": "hi"})
        self.assertEqual(rendered, {"description": "hi"})
        self.assertEqual(cache.get("talent-key"), {"description": "hi"})
        self.assertEqual(cache.stats()["hit_rate"], 0.5)
        self.assertEqual(cache.max_entries, 2)


if __name__ == "__main__":
    unittest.main()
