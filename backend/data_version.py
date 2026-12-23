"""Version guards for checked-in generated data.

The repository currently checks in generated data for one ToME engine version
at a time.  Local compatibility work against another engine tree must emit to
an explicit temporary path instead of overwriting those checked-in artifacts.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Iterable

BACKEND_DIR = Path(__file__).resolve().parent
DEFAULT_CATALOG_FIXTURE = BACKEND_DIR / "fixtures" / "catalog.json"
DEFAULT_CHECKED_IN_VERSION = "1.7.6"


def engine_version(root: str | Path) -> str | None:
    """Read ``version = {...}`` from a ToME checkout, if present."""
    init = Path(root).expanduser() / "game" / "modules" / "tome" / "init.lua"
    try:
        text = init.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    match = re.search(r"^\s*version\s*=\s*\{([^}]*)\}", text, re.MULTILINE)
    if not match:
        return None
    parts = [part.strip() for part in match.group(1).split(",") if part.strip()]
    return ".".join(parts) if parts else None


def checked_in_engine_version() -> str:
    """Return the engine version of the checked-in catalog fixture."""
    try:
        document = json.loads(
            DEFAULT_CATALOG_FIXTURE.read_text(encoding="utf-8")
        )
    except (OSError, json.JSONDecodeError):
        return DEFAULT_CHECKED_IN_VERSION
    engine = document.get("engine") if isinstance(document, dict) else None
    version = engine.get("version") if isinstance(engine, dict) else None
    return version if isinstance(version, str) and version else DEFAULT_CHECKED_IN_VERSION


def catalog_engine_version(path: str | Path) -> str | None:
    """Return ``engine.version`` from a catalog document."""
    try:
        document = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    engine = document.get("engine") if isinstance(document, dict) else None
    version = engine.get("version") if isinstance(engine, dict) else None
    return version if isinstance(version, str) and version else None


def ensure_output_allowed(
    tool: str,
    version: str | None,
    outputs: Iterable[str | Path],
    protected: Iterable[str | Path],
) -> None:
    """Refuse to write another engine version under checked-in artifact paths."""
    checked = checked_in_engine_version()
    if not version or version == checked:
        return
    protected_paths = [Path(path).expanduser().resolve() for path in protected]
    for output in outputs:
        resolved = Path(output).expanduser().resolve()
        for base in protected_paths:
            if resolved == base or base in resolved.parents:
                raise SystemExit(
                    f"{tool}: refusing to overwrite checked-in generated data "
                    f"for ToME {version} (checked-in data targets ToME {checked}): "
                    f"{resolved}. Pass a temporary explicit output path for "
                    "local testing."
                )
