"""Launch and speak to the Phase 0 Lua probe.

The probe is a long-lived LuaJIT process with the ToME engine loaded once.  It
prints ``READY`` and then exchanges one JSON object per line on stdin/stdout.
Engine chatter is redirected to a caller-provided stderr stream so stdout stays
protocol-only.

This module is standard-library only and never imports ``backend/server.py``;
the runtime symlink layout is reproduced locally so the extractor does not share
``backend/.runtime`` with the HTTP service.
"""

from __future__ import annotations

import json
import os
import re
import select
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Mapping, Sequence

PROTOCOL_VERSION = 1
DEFAULT_TOME_ROOT = Path("/home/glenn/code/t-engine4-worktrees/tome-1.7.6")
MAX_LINE_BYTES = 64 * 1024 * 1024


class ProbeError(RuntimeError):
    """Raised when the Lua probe cannot start or answer."""


class ProbeTimeout(ProbeError):
    """Raised when the probe exceeds a startup or per-request deadline."""


def default_tome_root() -> Path:
    return Path(os.environ.get("TOME_ROOT", str(DEFAULT_TOME_ROOT))).expanduser()


def detect_version(root: Path) -> str:
    """Return the ToME version declared by ``game/modules/tome/init.lua``."""
    init = Path(root) / "game/modules/tome/init.lua"
    try:
        text = init.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return os.environ.get("TOME_VERSION", "1.7.6")
    match = re.search(r"^\s*version\s*=\s*\{([^}]*)\}", text, re.MULTILINE)
    if not match:
        return os.environ.get("TOME_VERSION", "1.7.6")
    parts = [part.strip() for part in match.group(1).split(",") if part.strip()]
    return ".".join(parts) if parts else os.environ.get("TOME_VERSION", "1.7.6")


def prepare_runtime(root: Path, runtime_dir: Path, version: str | None = None) -> tuple[Path, str]:
    """Create the fake version layout expected by ``tip.engine``.

    This mirrors the layout in ``backend/server.py`` but writes under the
    extractor's own runtime directory.  Base game only: no DLC or addons are
    linked, which keeps the Phase 0 run scoped to the pinned worktree.
    """
    root = Path(root).expanduser().resolve()
    runtime_dir = Path(runtime_dir).expanduser().resolve()
    version = version or detect_version(root)

    required = [
        root / "game/engines/default/engine",
        root / "game/modules/tome",
        root / "game/modules/tome/data",
        root / "game/thirdparty",
    ]
    missing = [str(path) for path in required if not path.exists()]
    if missing:
        raise ProbeError(
            "ToME source tree is incomplete under %s:\n  %s"
            % (root, "\n  ".join(missing))
        )

    runtime_dir.mkdir(parents=True, exist_ok=True)
    version_dir = runtime_dir / version
    dlc_dir = runtime_dir / "dlc"

    for path in (version_dir, dlc_dir):
        if path.is_symlink() or path.is_file():
            path.unlink()
        elif path.exists():
            shutil.rmtree(path)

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

    (runtime_dir / "versions.lua").write_text(
        "\n".join(
            [
                f"latest_version = {version!r}",
                "versions = {}",
                f"versions[{version!r}] = {{",
                "}",
                "",
            ]
        ),
        encoding="utf-8",
    )
    return version_dir, version


class LineReader:
    """Unbuffered line reader with select()-based deadlines."""

    def __init__(self, fd: int):
        self.fd = fd
        self.buf = b""

    def readline(self, timeout: float) -> str:
        deadline = time.monotonic() + timeout
        while b"\n" not in self.buf:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise ProbeTimeout(f"Lua probe did not answer within {timeout:.1f}s")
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
            if len(self.buf) > MAX_LINE_BYTES:
                self.buf = b""
                raise ProbeError(f"Lua probe response exceeded {MAX_LINE_BYTES} bytes")
        line, self.buf = self.buf.split(b"\n", 1)
        return line.decode("utf-8", errors="replace")


class LuaProbe:
    """A running Phase 0 Lua probe."""

    def __init__(
        self,
        *,
        runtime_dir: Path,
        version: str,
        backend_lua_dir: Path,
        scaling_lua_dir: Path,
        luajit: str = "luajit",
        startup_timeout: float = 180.0,
        request_timeout: float = 120.0,
        stderr: Any = None,
    ):
        self.runtime_dir = Path(runtime_dir)
        self.version = version
        self.backend_lua_dir = Path(backend_lua_dir)
        self.scaling_lua_dir = Path(scaling_lua_dir)
        self.luajit = luajit
        self.startup_timeout = startup_timeout
        self.request_timeout = request_timeout
        self.stderr = stderr if stderr is not None else sys.stderr
        self.proc: subprocess.Popen[bytes] | None = None
        self.reader: LineReader | None = None
        self.hello_payload: dict[str, Any] | None = None

    def __enter__(self) -> "LuaProbe":
        self.start()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def start(self) -> None:
        if self.proc is not None and self.proc.poll() is None:
            return
        env = os.environ.copy()
        env["TOME_VERSION"] = self.version
        env["TOME_BACKEND"] = str(self.backend_lua_dir)
        env["TOME_SCALING_LUA"] = str(self.scaling_lua_dir)
        script = self.scaling_lua_dir / "probe.lua"
        if not script.exists():
            raise ProbeError(f"missing Lua probe: {script}")
        try:
            self.proc = subprocess.Popen(
                [self.luajit, str(script)],
                cwd=str(self.runtime_dir),
                env=env,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=self.stderr,
                bufsize=0,
                start_new_session=True,
            )
        except FileNotFoundError as exc:
            raise ProbeError(f"{self.luajit!r} is not installed or not on PATH") from exc

        # __enter__ does not run __exit__ when start() raises, so every startup
        # failure path must reap the child here or the engine VM leaks.
        try:
            assert self.proc.stdout is not None
            self.reader = LineReader(self.proc.stdout.fileno())
            line = self.reader.readline(self.startup_timeout)
            if line != "READY":
                tail = line[:500] if line else "<closed>"
                raise ProbeError(f"Lua probe did not report READY (got {tail!r})")
            self.hello_payload = self.request("hello")
        except BaseException:
            self.kill()
            raise

    def _write(self, payload: Mapping[str, Any]) -> None:
        if self.proc is None or self.proc.stdin is None:
            raise ProbeError("Lua probe is not running")
        data = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False)
        try:
            self.proc.stdin.write(data.encode("utf-8") + b"\n")
            self.proc.stdin.flush()
        except (BrokenPipeError, OSError) as exc:
            raise ProbeError("Lua probe closed stdin") from exc

    def request(self, op: str, **fields: Any) -> dict[str, Any]:
        if self.reader is None:
            raise ProbeError("Lua probe is not running")
        payload = {"op": op, "protocol_version": PROTOCOL_VERSION}
        payload.update(fields)
        self._write(payload)
        try:
            line = self.reader.readline(self.request_timeout)
        except ProbeTimeout:
            self.kill()
            raise
        if line == "":
            code = self.proc.poll() if self.proc else None
            self.kill()
            raise ProbeError(f"Lua probe closed stdout (exit {code})")
        try:
            response = json.loads(line)
        except json.JSONDecodeError as exc:
            self.kill()
            raise ProbeError(f"Lua probe returned invalid JSON: {exc}: {line[:200]!r}") from exc
        if not isinstance(response, dict):
            raise ProbeError("Lua probe response is not a JSON object")
        if response.get("protocol_version") != PROTOCOL_VERSION:
            raise ProbeError(
                "protocol mismatch: probe answered %r, expected %r"
                % (response.get("protocol_version"), PROTOCOL_VERSION)
            )
        return response

    def hello(self) -> dict[str, Any]:
        return self.hello_payload or self.request("hello")

    def talent_meta(self, ids: Sequence[str]) -> dict[str, Any]:
        return self.request("talent_meta", ids=list(ids))

    def enumerate_talents(self) -> dict[str, Any]:
        """Return every ``Actor.talents_def`` entry with its visibility decision."""
        return self.request("enumerate")

    def extract(
        self,
        talent: str,
        contexts: Sequence[Mapping[str, Any]],
        *,
        deterministic_pairs: bool = False,
    ) -> dict[str, Any]:
        return self.request(
            "extract",
            talent=talent,
            contexts=list(contexts),
            deterministic_pairs=bool(deterministic_pairs),
        )

    def kill(self) -> None:
        proc = self.proc
        self.proc = None
        self.reader = None
        if proc is None:
            return
        if proc.poll() is None:
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            except (ProcessLookupError, PermissionError, OSError):
                try:
                    proc.kill()
                except Exception:
                    pass
        try:
            proc.wait(timeout=10)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
            try:
                proc.wait(timeout=5)
            except Exception:
                pass
        for stream in (proc.stdin, proc.stdout):
            try:
                if stream is not None:
                    stream.close()
            except Exception:
                pass

    def close(self) -> None:
        proc = self.proc
        if proc is not None and proc.poll() is None:
            try:
                self.request("shutdown")
            except Exception:
                pass
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.kill()
        self.kill()
