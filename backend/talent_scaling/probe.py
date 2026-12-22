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

import hashlib
import json
import os
import re
import select
import shutil
import signal
import subprocess
import sys
import time
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Mapping, Sequence

PROTOCOL_VERSION = 1
DEFAULT_TOME_ROOT = Path.home() / "t-engine4"
DEFAULT_ADDONS_SOURCE = DEFAULT_TOME_ROOT / "game/addons"
OFFICIAL_ADDON_ALLOWLIST = ("ashes-urhrok", "cults", "orcs", "possessors")
MAX_LINE_BYTES = 64 * 1024 * 1024


class ProbeError(RuntimeError):
    """Raised when the Lua probe cannot start or answer."""


class ProbeTimeout(ProbeError):
    """Raised when the probe exceeds a startup or per-request deadline."""


def default_tome_root() -> Path:
    return Path(os.environ.get("TOME_ROOT") or str(DEFAULT_TOME_ROOT)).expanduser()


def default_addons_source(tome_root: Path | None = None) -> Path:
    root = Path(tome_root).expanduser() if tome_root is not None else default_tome_root()
    return root / "game/addons"


def detect_version(root: Path) -> str:
    """Return the ToME version declared by ``game/modules/tome/init.lua``."""
    init = Path(root) / "game/modules/tome/init.lua"
    try:
        text = init.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        raise ProbeError(f"unable to read ToME version from {init}") from exc
    match = re.search(r"^\s*version\s*=\s*\{([^}]*)\}", text, re.MULTILINE)
    if not match:
        raise ProbeError(f"unable to determine ToME version from {init}")
    parts = [part.strip() for part in match.group(1).split(",") if part.strip()]
    if not parts:
        raise ProbeError(f"unable to determine ToME version from {init}")
    return ".".join(parts)


def parse_lua_string(text: str, field: str) -> str | None:
    """Read a plain string field from an addon ``init.lua``."""
    match = re.search(rf"^\s*{field}\s*=\s*(['\"])(.*?)\1", text, re.MULTILINE)
    return match.group(2) if match else None


def parse_lua_version(text: str, field: str) -> str | None:
    """Read a ``{major, minor, patch}`` field as ``"major.minor.patch"``."""
    match = re.search(rf"^\s*{field}\s*=\s*\{{([^}}]*)\}}", text, re.MULTILINE)
    if not match:
        return None
    parts = [part.strip() for part in match.group(1).split(",") if part.strip()]
    return ".".join(parts) if parts else None


def _version_tuple(value: str) -> tuple[int, ...] | None:
    try:
        return tuple(int(part) for part in str(value).split("."))
    except (TypeError, ValueError):
        return None


def versions_compatible(engine_version: str, module_version: str) -> bool:
    """Match T-Engine's addon compatibility rule plus the 2.0 DLC carry-over.

    ``engine.version_nearly_same`` (engine/version.lua:90) accepts an addon
    whose major version equals the engine's when either the minor versions
    match and the engine patch is at least the addon patch, or the engine minor
    is newer.  Addons declaring a newer minor or a different major are rejected,
    except that the ToME 2.0 release retains the official DLCs whose module
    version was left at 1.7.4.
    """
    engine = _version_tuple(engine_version)
    addon = _version_tuple(module_version)
    if not engine or not addon or len(engine) < 3 or len(addon) < 3:
        return False
    if engine[0] == 2 and tuple(addon[:3]) == (1, 7, 4):
        return True
    if engine[0] != addon[0]:
        return False
    if engine[1] == addon[1] and engine[2] >= addon[2]:
        return True
    return engine[1] >= addon[1]


def addon_content_hash(directory: Path) -> str:
    """Return a deterministic content hash for one addon directory.

    Algorithm: walk every regular file below ``directory`` (symlinks are
    followed), sort them by their POSIX relative path, and feed a SHA-256
    digest the relative path, a NUL delimiter, the file bytes, and another NUL
    delimiter.  The returned string is ``sha256:<hex>``.  Directory entries
    themselves are not hashed, so an empty directory does not affect the value.
    """
    directory = Path(directory)
    files = sorted(
        (path for path in directory.rglob("*") if path.is_file()),
        key=lambda path: path.relative_to(directory).as_posix(),
    )
    digest = hashlib.sha256()
    for path in files:
        relative = path.relative_to(directory).as_posix()
        digest.update(relative.encode("utf-8"))
        digest.update(b"\0")
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        digest.update(b"\0")
    return "sha256:" + digest.hexdigest()


@dataclass(frozen=True)
class Addon:
    """One allowlisted, version-compatible official addon."""

    short_name: str
    dir_name: str
    source_dir: Path
    addon_version: str | None
    module_version: str
    addon_key: str
    content_hash: str
    load_index: int

    def manifest_entry(self) -> dict[str, Any]:
        return {
            "addon_id": self.short_name,
            "short_name": self.short_name,
            "addon_key": self.addon_key,
            "dir_name": self.dir_name,
            "addon_version": self.addon_version,
            "module_version": self.module_version,
            "content_hash": self.content_hash,
            "load_index": self.load_index,
        }


def _scan_addons_dir(
    addons_dir: Path,
    *,
    engine_version: str,
    allowlist: Sequence[str] = OFFICIAL_ADDON_ALLOWLIST,
) -> tuple[list[Addon], list[dict[str, Any]]]:
    """Scan one ``game/addons`` directory.

    Both layouts are accepted: ``addons/<dir>/init.lua`` and
    ``addons/<dir>/<dir>/init.lua``.  ``for_module`` must be ``tome``, the
    short name must be explicitly allowlisted, and the addon's module
    ``version`` must pass :func:`versions_compatible`.
    """
    addons_dir = Path(addons_dir)
    if not addons_dir.is_dir():
        return [], []
    candidates = set(addons_dir.glob("*/init.lua"))
    candidates.update(addons_dir.glob("*/*/init.lua"))
    allowed = set(allowlist)
    found: dict[str, Addon] = {}
    skipped: list[dict[str, Any]] = []
    for init in sorted(candidates):
        try:
            text = init.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        module_match = re.search(
            r"^\s*for_module\s*=\s*(['\"])(.*?)\1", text, re.MULTILINE
        )
        module = module_match.group(2) if module_match else None
        short_name = parse_lua_string(text, "short_name")
        module_version = parse_lua_version(text, "version")
        addon_version = parse_lua_version(text, "addon_version")
        module_tuple = _version_tuple(module_version) if module_version else None
        engine_tuple = _version_tuple(engine_version)
        if module != "tome":
            skipped.append(
                {
                    "dir_name": init.parent.name,
                    "short_name": short_name,
                    "for_module": module,
                    "reason": "wrong_module",
                }
            )
            continue
        if not short_name:
            skipped.append(
                {
                    "dir_name": init.parent.name,
                    "reason": "missing_short_name",
                }
            )
            continue
        # ToME 2.0 ships a new official DLC whose short_name was not in the
        # legacy tuple.  Recognize bundled official DLC metadata (id_dlc) at
        # the engine's own major version without hard-coding that release's
        # name; the legacy allowlist remains the explicit gate for older DLCs.
        native_official_dlc = (
            module_tuple is not None
            and engine_tuple is not None
            and len(module_tuple) >= 3
            and len(engine_tuple) >= 1
            and module_tuple[0] == engine_tuple[0]
            and module_tuple[0] >= 2
            and re.search(r"^\s*id_dlc\s*=\s*\{", text, re.MULTILINE) is not None
        )
        if short_name not in allowed and not native_official_dlc:
            skipped.append(
                {
                    "short_name": short_name,
                    "dir_name": init.parent.name,
                    "module_version": module_version,
                    "reason": "not_allowlisted",
                }
            )
            continue
        if not module_version:
            skipped.append(
                {
                    "short_name": short_name,
                    "dir_name": init.parent.name,
                    "reason": "missing_module_version",
                }
            )
            continue
        if not versions_compatible(engine_version, module_version):
            skipped.append(
                {
                    "short_name": short_name,
                    "dir_name": init.parent.name,
                    "module_version": module_version,
                    "engine_version": engine_version,
                    "reason": "version_incompatible",
                }
            )
            continue
        key = f"{short_name}-{addon_version or module_version}"
        if key in found:
            skipped.append(
                {
                    "short_name": short_name,
                    "dir_name": init.parent.name,
                    "addon_key": key,
                    "reason": "duplicate_addon_key",
                }
            )
            continue
        source_dir = init.parent.resolve()
        found[key] = Addon(
            short_name=short_name,
            dir_name=init.parent.name,
            source_dir=source_dir,
            addon_version=addon_version,
            module_version=module_version,
            addon_key=key,
            content_hash=addon_content_hash(source_dir),
            load_index=0,
        )
    ordered = [replace(found[key], load_index=index) for index, key in enumerate(sorted(found))]
    return ordered, skipped


def discover_addons_with_skips(
    root: Path,
    *,
    engine_version: str | None = None,
    allowlist: Sequence[str] = OFFICIAL_ADDON_ALLOWLIST,
) -> tuple[list[Addon], list[dict[str, Any]]]:
    """Discover ``<root>/game/addons`` and return accepted and skipped addons."""
    root = Path(root).expanduser()
    engine_version = engine_version or detect_version(root)
    return _scan_addons_dir(
        root / "game/addons", engine_version=engine_version, allowlist=allowlist
    )


def discover_addons(
    root: Path,
    *,
    engine_version: str | None = None,
    allowlist: Sequence[str] = OFFICIAL_ADDON_ALLOWLIST,
) -> list[Addon]:
    """Return the allowlisted, version-compatible addons under ``root``."""
    return discover_addons_with_skips(
        root, engine_version=engine_version, allowlist=allowlist
    )[0]


def _replace_symlink(path: Path, target: Path) -> None:
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.exists():
        shutil.rmtree(path)
    os.symlink(target, path)


def build_addon_overlay(
    tome_root: Path,
    addons_source: Path,
    overlay_root: Path,
    *,
    engine_version: str | None = None,
) -> tuple[Path, list[Addon], list[dict[str, Any]]]:
    """Create a generated source root that exposes the four official DLCs.

    The pinned tree is never modified.  The overlay symlinks the pinned
    ``game/engines``, ``game/modules``, and ``game/thirdparty`` trees (and the
    corresponding ``engine``/``mod``/``data``/``thirdparty`` convenience links)
    and symlinks the top-level addon directories under ``game/addons``.
    """
    root = Path(tome_root).expanduser().resolve()
    source = Path(addons_source).expanduser().resolve()
    overlay = Path(overlay_root).expanduser().resolve()
    engine_version = engine_version or detect_version(root)
    accepted, skipped = _scan_addons_dir(
        source, engine_version=engine_version
    )
    if not source.is_dir():
        raise ProbeError(f"addon source directory does not exist: {source}")

    overlay.mkdir(parents=True, exist_ok=True)
    game = overlay / "game"
    game.mkdir(parents=True, exist_ok=True)
    for name, target in (
        ("engines", root / "game/engines"),
        ("modules", root / "game/modules"),
        ("thirdparty", root / "game/thirdparty"),
    ):
        _replace_symlink(game / name, target)
    for name, target in (
        ("engine", root / "game/engines/default/engine"),
        ("mod", root / "game/modules/tome"),
        ("data", root / "game/modules/tome/data"),
        ("thirdparty", root / "game/thirdparty"),
    ):
        _replace_symlink(overlay / name, target)

    addons_out = game / "addons"
    if addons_out.is_symlink() or addons_out.is_file():
        addons_out.unlink()
    elif addons_out.exists():
        shutil.rmtree(addons_out)
    addons_out.mkdir(parents=True)
    seen: set[str] = set()
    for addon in accepted:
        try:
            relative = addon.source_dir.relative_to(source)
            top_name = relative.parts[0]
            target = source / top_name
        except ValueError:
            top_name = addon.dir_name
            target = addon.source_dir
        if top_name in seen:
            continue
        seen.add(top_name)
        os.symlink(target, addons_out / top_name)
    return overlay, accepted, skipped


def prepare_runtime(
    root: Path,
    runtime_dir: Path,
    version: str | None = None,
    *,
    addons: Sequence[Addon] = (),
) -> tuple[Path, str]:
    """Create the fake version layout expected by ``tip.engine``.

    The layout mirrors ``backend/server.py`` but writes under the extractor's
    own runtime directory.  ``addons`` is empty by default; the CLI only fills
    it after an explicit ``--addons`` opt-in and a generated overlay.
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

    ordered = sorted(addons, key=lambda addon: addon.addon_key)
    for addon in ordered:
        os.symlink(addon.source_dir, dlc_dir / f"tome-{addon.addon_key}")

    lines = [
        f"latest_version = {version!r}",
        "versions = {}",
        f"versions[{version!r}] = {{",
    ]
    for addon in ordered:
        lines.append(f"  {addon.addon_key!r},")
    lines.extend(["}", ""])
    (runtime_dir / "versions.lua").write_text("\n".join(lines), encoding="utf-8")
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
