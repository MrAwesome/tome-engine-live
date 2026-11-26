#!/usr/bin/env python3
"""Tiny REST API in front of a permanently-loaded ToME engine worker."""

from __future__ import annotations

import argparse
import json
import os
import re
import select
import shutil
import signal
import subprocess
import sys
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

BACKEND_DIR = Path(__file__).resolve().parent
LUA_DIR = BACKEND_DIR / "lua"
RUNTIME_DIR = BACKEND_DIR / ".runtime"


def detect_version(root: Path) -> str:
    init = root / "game/modules/tome/init.lua"
    try:
        text = init.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return os.environ.get("TOME_VERSION", "1.7.6")

    match = re.search(r"^\s*version\s*=\s*\{([^}]*)\}", text, re.MULTILINE)
    if not match:
        return os.environ.get("TOME_VERSION", "1.7.6")
    parts = [p.strip() for p in match.group(1).split(",") if p.strip()]
    return ".".join(parts) if parts else os.environ.get("TOME_VERSION", "1.7.6")


def parse_lua_string(text: str, field: str) -> str | None:
    match = re.search(rf"^\s*{field}\s*=\s*(['\"])(.*?)\1", text, re.MULTILINE)
    return match.group(2) if match else None


def parse_lua_version(text: str, field: str) -> str | None:
    match = re.search(rf"^\s*{field}\s*=\s*\{{([^}}]*)\}}", text, re.MULTILINE)
    if not match:
        return None
    parts = [p.strip() for p in match.group(1).split(",") if p.strip()]
    return ".".join(parts) if parts else None


def discover_addons(root: Path) -> list[tuple[str, Path]]:
    """Find ToME addons and return (versioned key, addon source directory)."""
    addons_dir = root / "game/addons"
    if not addons_dir.is_dir():
        return []

    candidates = set(addons_dir.glob("*/init.lua"))
    candidates.update(addons_dir.glob("*/*/init.lua"))

    found: dict[str, tuple[str, Path]] = {}
    for init in sorted(candidates):
        try:
            text = init.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if not re.search(r'^\s*for_module\s*=\s*["\']tome["\']', text, re.MULTILINE):
            continue
        short_name = parse_lua_string(text, "short_name")
        version = parse_lua_version(text, "addon_version") or parse_lua_version(text, "version")
        if not short_name or not version:
            continue
        key = f"{short_name}-{version}"
        found[key] = (key, init.parent)
    return [found[k] for k in sorted(found)]


def prepare_runtime(root: Path, version: str) -> tuple[Path, list[str]]:
    required = [
        root / "game/engines/default/engine",
        root / "game/modules/tome",
        root / "game/modules/tome/data",
        root / "game/thirdparty",
    ]
    missing = [str(p) for p in required if not p.exists()]
    if missing:
        raise SystemExit(
            "ToME source tree is incomplete under %s:\n  %s"
            % (root, "\n  ".join(missing))
        )

    RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
    version_dir = RUNTIME_DIR / version
    dlc_dir = RUNTIME_DIR / "dlc"

    if version_dir.is_symlink() or version_dir.is_file():
        version_dir.unlink()
    elif version_dir.exists():
        shutil.rmtree(version_dir)
    if dlc_dir.is_symlink() or dlc_dir.is_file():
        dlc_dir.unlink()
    elif dlc_dir.exists():
        shutil.rmtree(dlc_dir)
    version_dir.mkdir(parents=True)
    dlc_dir.mkdir(parents=True)

    links = {
        "engine": root / "game/engines/default/engine",
        "mod": root / "game/modules/tome",
        "data": root / "game/modules/tome/data",
        "thirdparty": root / "game/thirdparty",
    }
    for name, target in links.items():
        os.symlink(target, version_dir / name)

    addons = discover_addons(root)
    for key, src in addons:
        os.symlink(src, dlc_dir / f"tome-{key}")

    # The original tometips engine expects a generated versions.lua.
    lines = [
        f"latest_version = {version!r}",
        "versions = {}",
        f"versions[{version!r}] = {{",
    ]
    for key, _ in addons:
        lines.append(f"  {key!r},")
    lines.extend(["}", ""])
    (RUNTIME_DIR / "versions.lua").write_text("\n".join(lines), encoding="utf-8")

    return version_dir, [key for key, _ in addons]


class LineReader:
    """Unbuffered line reader over a pipe.

    Using os.read() avoids TextIOWrapper read-ahead, which makes select() and
    readline() disagree about whether a complete line is already buffered.
    """

    def __init__(self, fd: int):
        self.fd = fd
        self.buf = b""

    def readline(self, timeout: float) -> str:
        deadline = time.monotonic() + timeout
        while b"\n" not in self.buf:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError(f"Lua worker did not answer within {timeout:.1f}s")
            ready, _, _ = select.select([self.fd], [], [], remaining)
            if not ready:
                continue
            chunk = os.read(self.fd, 65536)
            if not chunk:
                if self.buf:
                    line, self.buf = self.buf, b""
                    return line.decode("utf-8", errors="replace")
                return ""
            self.buf += chunk
        line, self.buf = self.buf.split(b"\n", 1)
        return line.decode("utf-8", errors="replace")


class LuaWorker:
    def __init__(self, root: Path, version: str, luajit: str, timeout: float = 120.0):
        self.root = root
        self.version = version
        self.luajit = luajit
        self.timeout = timeout
        self.proc: subprocess.Popen[bytes] | None = None
        self.reader: LineReader | None = None
        self.lock = threading.Lock()
        self.start_lock = threading.Lock()

    def start(self) -> None:
        if self.proc is not None and self.proc.poll() is None:
            return
        with self.start_lock:
            if self.proc is not None and self.proc.poll() is None:
                return

            env = os.environ.copy()
            env["TOME_VERSION"] = self.version
            env["TOME_BACKEND"] = str(LUA_DIR)

            print(f"Starting Lua worker (ToME {self.version}, root {self.root}) ...", flush=True)
            self.proc = subprocess.Popen(
                [self.luajit, str(LUA_DIR / "worker.lua")],
                cwd=str(RUNTIME_DIR),
                env=env,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=None,
                bufsize=0,
            )
            assert self.proc.stdout is not None
            self.reader = LineReader(self.proc.stdout.fileno())

            deadline = time.monotonic() + self.timeout
            while True:
                if self.proc.poll() is not None:
                    raise RuntimeError(f"Lua worker exited during startup (code {self.proc.returncode})")
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    self.proc.kill()
                    raise RuntimeError("timed out waiting for Lua worker startup")
                line = self.reader.readline(remaining)
                if line == "":
                    raise RuntimeError("Lua worker closed stdout during startup")
                if line == "READY":
                    break
                # Engine startup chatter goes to stdout before the marker.
                print(line, file=sys.stderr, flush=True)

            print("Lua worker ready.", flush=True)

    def request(self, payload: dict, timeout: float | None = None) -> dict:
        self.start()
        timeout = timeout or self.timeout
        with self.lock:
            if self.proc is None or self.proc.poll() is not None or self.reader is None:
                raise RuntimeError("Lua worker is not running")
            assert self.proc.stdin is not None
            try:
                self.proc.stdin.write(json.dumps(payload, separators=(",", ":")).encode("utf-8") + b"\n")
                self.proc.stdin.flush()
            except (BrokenPipeError, OSError) as exc:
                raise RuntimeError(f"Lua worker pipe failed: {exc}") from exc

            line = self.reader.readline(timeout)
            if line == "":
                raise RuntimeError("Lua worker exited while handling request")
            try:
                return json.loads(line)
            except json.JSONDecodeError as exc:
                raise RuntimeError(f"invalid JSON from Lua worker: {line!r}") from exc

    def close(self) -> None:
        proc = self.proc
        if proc is None:
            return
        try:
            if proc.stdin:
                proc.stdin.close()
            proc.wait(timeout=5)
        except Exception:
            proc.kill()


class ApiHandler(BaseHTTPRequestHandler):
    server_version = "tome-engine-live/0.1"
    protocol_version = "HTTP/1.1"

    @property
    def worker(self) -> LuaWorker:
        return self.server.worker  # type: ignore[attr-defined]

    def log_message(self, fmt: str, *args) -> None:
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    def send_json(self, status: int, data: dict) -> None:
        body = json.dumps(data, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self) -> None:  # noqa: N802
        self.send_response(HTTPStatus.NO_CONTENT)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        query = parse_qs(parsed.query)

        try:
            if path == "/":
                self.send_json(
                    HTTPStatus.OK,
                    {
                        "service": "tome-engine-live",
                        "endpoints": [
                            "GET /health",
                            "GET /talents?q=fire&type=spell",
                            "GET /talents/{id}?mastery=1.3",
                            "GET /categories",
                        ],
                    },
                )
            elif path == "/health":
                response = self.worker.request({"op": "stats"})
                if not response.get("ok"):
                    raise RuntimeError(response.get("error", "worker error"))
                stats = response.get("stats", {})
                stats.update(
                    {
                        "status": "ok",
                        "version": self.server.version,  # type: ignore[attr-defined]
                        "tome_root": str(self.server.tome_root),  # type: ignore[attr-defined]
                        "uptime_s": round(time.monotonic() - self.server.started_at, 1),  # type: ignore[attr-defined]
                    }
                )
                self.send_json(HTTPStatus.OK, stats)
            elif path == "/categories":
                response = self.worker.request({"op": "categories"})
                if not response.get("ok"):
                    raise RuntimeError(response.get("error", "worker error"))
                self.send_json(HTTPStatus.OK, {"categories": response["categories"]})
            elif path == "/talents":
                payload = {"op": "list"}
                if query.get("q"):
                    payload["q"] = query["q"][0]
                if query.get("type"):
                    payload["type"] = query["type"][0]
                response = self.worker.request(payload)
                if not response.get("ok"):
                    raise RuntimeError(response.get("error", "worker error"))
                talents = response.get("talents", [])

                try:
                    offset = max(0, int(query.get("offset", ["0"])[0]))
                    limit = int(query["limit"][0]) if query.get("limit") else None
                except ValueError:
                    self.send_json(HTTPStatus.BAD_REQUEST, {"error": "offset and limit must be integers"})
                    return
                total = len(talents)
                if limit is not None:
                    talents = talents[offset : offset + max(0, limit)]
                else:
                    talents = talents[offset:]
                self.send_json(
                    HTTPStatus.OK,
                    {"count": len(talents), "total": total, "offset": offset, "talents": talents},
                )
            elif path.startswith("/talents/"):
                talent_id = unquote(path[len("/talents/") :])
                mastery = query.get("mastery", [None])[0]
                response = self.worker.request(
                    {"op": "describe", "id": talent_id, "mastery": mastery}
                )
                if not response.get("ok"):
                    self.send_json(
                        HTTPStatus.NOT_FOUND,
                        {"error": response.get("error", "unknown talent")},
                    )
                else:
                    self.send_json(HTTPStatus.OK, response["talent"])
            else:
                self.send_json(HTTPStatus.NOT_FOUND, {"error": "not found"})
        except TimeoutError as exc:
            self.send_json(HTTPStatus.GATEWAY_TIMEOUT, {"error": str(exc)})
        except Exception as exc:
            self.send_json(HTTPStatus.SERVICE_UNAVAILABLE, {"error": str(exc)})


class ApiServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    worker: LuaWorker
    version: str
    tome_root: Path
    started_at: float


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default=os.environ.get("HOST", "0.0.0.0"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8000")))
    parser.add_argument("--tome-root", default=os.environ.get("TOME_ROOT", "~/t-engine4"))
    parser.add_argument("--version", default=os.environ.get("TOME_VERSION"))
    parser.add_argument("--luajit", default=os.environ.get("LUAJIT", "luajit"))
    parser.add_argument("--startup-timeout", type=float, default=float(os.environ.get("STARTUP_TIMEOUT", "120")))
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    root = Path(args.tome_root).expanduser().resolve()
    if not root.is_dir():
        raise SystemExit(f"ToME source tree not found: {root}")
    version = args.version or detect_version(root)
    prepare_runtime(root, version)

    worker = LuaWorker(root, version, args.luajit, timeout=args.startup_timeout)
    worker.start()

    server = ApiServer((args.host, args.port), ApiHandler)
    server.worker = worker
    server.version = version
    server.tome_root = root
    server.started_at = time.monotonic()

    def shutdown(signum, frame):  # noqa: ARG001
        print("Shutting down ...", flush=True)
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)

    print(f"Listening on http://{args.host}:{args.port}", flush=True)
    try:
        server.serve_forever()
    finally:
        server.server_close()
        worker.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
