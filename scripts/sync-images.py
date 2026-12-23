#!/usr/bin/env python3
"""Sync ToME image assets into the builder's Vite public directory.

Copies the images the builder and vault doll rendering need:

* talent icons  ``gfx/talents/*.png`` -> ``frontend/public/images/talents/``
* class icons   ``gfx/class-icons/*``  -> ``frontend/public/images/class-icons/``
* player layer trees (doll layers, attachments, ascii/_64 variants) for the
  base game and every detected ToME DLC, keeping the vault path layout
  ``/images/gfx-tome/shockbolt/player/...`` and ``/images/gfx-<dlc>/...``.

Talent and class icons are committed to the repository so a frontend build does
not need the ToME tree and can serve them from static hosting. The player layer
trees stay gitignored: they are generated from the engine sources, and a
finished ``frontend/dist`` needs neither the engine sources nor this script.

``--dest PATH`` sends the player layer trees to PATH instead of
``frontend/public/images``. ``--player-only`` without ``--dest`` falls back to
``$DOLL_IMAGES_DIR`` when that variable is set, so the backend can generate the
doll images it serves without touching the frontend tree. Static talent and
class icons always stay in ``frontend/public/images``.

Addon discovery mirrors ``backend/server.py::discover_addons`` (same markers,
same sorted versioned keys); the image prefix follows the vault naming:
base game -> ``gfx-tome``, ``ashes-urhrok`` -> ``gfx-ashes``, then
``gfx-cults``/``gfx-orcs``/``gfx-possessors`` for the other DLC.

Engine override precedence applies when two gfx roots provide the same
destination: the first root wins (an addon's ``overload/`` tree before its
plain ``data/`` tree), the duplicate is skipped with a warning, and the run
continues.

Usage:
    python3 scripts/sync-images.py [--tome-root PATH] [--prune]
    python3 scripts/sync-images.py --static-only [--tome-root PATH] [--prune]
    python3 scripts/sync-images.py --player-only [--dest PATH] [--tome-root PATH] [--prune]
    python3 scripts/sync-images.py --check [--static-only|--player-only] [--dest PATH]
    python3 scripts/sync-images.py --if-available [--tome-root PATH]

``--static-only`` handles the tracked talent and class icons; ``--player-only``
handles the gitignored doll layer trees. Both scope the copy plan, ``--check``,
and ``--prune``, so refreshing one group never touches the other.

``--check`` copies nothing; it exits non-zero when files are missing, differ
from their source, or are stale (destination files under the selected image
tree with no source). A normal sync never deletes stale files unless ``--prune``
is passed. Re-running copies only files whose content changed, so it is
idempotent.

``--if-available`` makes a missing or incomplete ToME tree a skip instead of an
error: it prints one note and exits 0 so the frontend build still works on a
machine without engine sources. ``--check`` stays strict and still fails.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import data_version  # noqa: E402

PUBLIC_IMAGES = REPO_ROOT / "frontend" / "public" / "images"
MANAGED_FLAT_DIRS = ("talents", "class-icons")
MANAGED_PLAYER_SUFFIX = Path("shockbolt") / "player"

SCOPE_ALL = "all"
SCOPE_STATIC = "static"
SCOPE_PLAYER = "player"

# Vault-compatible prefixes. The fallback keeps unknown addons addressable
# instead of silently dropping their art.
ADDON_PREFIXES = {
    "ashes-urhrok": "gfx-ashes",
    "cults": "gfx-cults",
    "orcs": "gfx-orcs",
    "possessors": "gfx-possessors",
}


def parse_lua_string(text: str, field: str) -> str | None:
    match = re.search(rf"^\s*{field}\s*=\s*(['\"])(.*?)\1", text, re.MULTILINE)
    return match.group(2) if match else None


def parse_lua_version(text: str, field: str) -> str | None:
    match = re.search(rf"^\s*{field}\s*=\s*\{{([^}}]*)\}}", text, re.MULTILINE)
    if not match:
        return None
    parts = [p.strip() for p in match.group(1).split(",") if p.strip()]
    return ".".join(parts) if parts else None


def discover_addons(root: Path) -> list[tuple[str, str, Path]]:
    """Find ToME addons; return (short_name, versioned key, source dir)."""
    addons_dir = root / "game" / "addons"
    if not addons_dir.is_dir():
        return []

    candidates = set(addons_dir.glob("*/init.lua"))
    candidates.update(addons_dir.glob("*/*/init.lua"))

    found: dict[str, tuple[str, str, Path]] = {}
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
        found[key] = (short_name, key, init.parent)
    return [found[k] for k in sorted(found)]


def addon_prefix(short_name: str) -> str:
    return ADDON_PREFIXES.get(short_name, "gfx-" + short_name.split("-")[0])


def addon_gfx_roots(source_dir: Path) -> list[Path]:
    """Addon gfx roots in engine override order (overload first)."""
    roots = []
    for rel in ("overload/data/gfx", "data/gfx"):
        candidate = source_dir / rel
        if candidate.is_dir():
            roots.append(candidate)
    return roots


def file_digest(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def collect_pairs(
    root: Path,
    *,
    scope: str = SCOPE_ALL,
    player_dest: Path | None = None,
) -> list[tuple[Path, Path]]:
    """Build the (source, destination) copy plan sorted by destination.

    Sources are visited in engine override order; a destination already claimed
    by an earlier source keeps that source and the duplicate is skipped.
    ``scope`` limits the plan to the tracked static icons, the generated player
    layers, or both. ``player_dest`` overrides the player layer destination root;
    static icons always stay in ``PUBLIC_IMAGES``.
    """
    include_static = scope != SCOPE_PLAYER
    include_player = scope != SCOPE_STATIC
    player_images = PUBLIC_IMAGES if player_dest is None else player_dest
    sources: list[tuple[str, Path]] = [
        ("gfx-tome", root / "game" / "modules" / "tome" / "data" / "gfx")
    ]
    addons = discover_addons(root)
    for short_name, key, source_dir in addons:
        prefix = addon_prefix(short_name)
        gfx_roots = addon_gfx_roots(source_dir)
        if not gfx_roots:
            print(f"warning: addon {key} has no gfx directory; skipping", file=sys.stderr)
            continue
        for gfx_root in gfx_roots:
            sources.append((prefix, gfx_root))

    pairs: dict[Path, Path] = {}

    def add(src: Path, dest: Path) -> None:
        if not src.is_file():
            return
        previous = pairs.get(dest)
        if previous is not None:
            if previous.resolve() != src.resolve():
                print(
                    f"warning: duplicate {display_path(dest)}: "
                    f"keeping {previous} (first source), skipping {src}",
                    file=sys.stderr,
                )
            return
        pairs[dest] = src

    for prefix, gfx_root in sources:
        if include_static:
            for icon in sorted((gfx_root / "talents").glob("*.png")):
                add(icon, PUBLIC_IMAGES / "talents" / icon.name)

            class_root = gfx_root / "class-icons"
            if class_root.is_dir():
                for icon in sorted(class_root.iterdir()):
                    if icon.is_file():
                        add(icon, PUBLIC_IMAGES / "class-icons" / icon.name)

        if include_player:
            player_root = gfx_root / "shockbolt" / "player"
            if player_root.is_dir():
                dest_root = player_images / prefix / "shockbolt" / "player"
                for layer in sorted(player_root.rglob("*.png")):
                    add(layer, dest_root / layer.relative_to(player_root))

    return sorted(((src, dest) for dest, src in pairs.items()), key=lambda item: str(item[1]))


def managed_dest_files(
    *, scope: str = SCOPE_ALL, player_dest: Path | None = None
) -> set[Path]:
    """Existing destination files inside the image trees this script owns."""
    found: set[Path] = set()
    player_images = PUBLIC_IMAGES if player_dest is None else player_dest

    if scope != SCOPE_PLAYER and PUBLIC_IMAGES.is_dir():
        for name in MANAGED_FLAT_DIRS:
            flat_root = PUBLIC_IMAGES / name
            if flat_root.is_dir():
                found.update(f for f in flat_root.rglob("*") if f.is_file())

    if scope != SCOPE_STATIC and player_images.is_dir():
        for prefix_root in sorted(player_images.glob("gfx-*")):
            player_root = prefix_root / MANAGED_PLAYER_SUFFIX
            if player_root.is_dir():
                found.update(f for f in player_root.rglob("*") if f.is_file())

    return found


def stale_dest_files(
    pairs: list[tuple[Path, Path]],
    *,
    scope: str = SCOPE_ALL,
    player_dest: Path | None = None,
) -> list[Path]:
    expected = {dest for _, dest in pairs}
    return sorted(
        managed_dest_files(scope=scope, player_dest=player_dest) - expected
    )


def prune_file(path: Path, *, stop: Path = PUBLIC_IMAGES) -> None:
    try:
        path.unlink()
    except FileNotFoundError:
        return
    parent = path.parent
    while parent != stop and parent.is_dir():
        try:
            parent.rmdir()
        except OSError:
            break
        parent = parent.parent


def display_path(path: Path) -> str:
    """Show repository paths relative to the root, leave external paths absolute."""
    try:
        return str(path.relative_to(REPO_ROOT))
    except ValueError:
        return str(path)


def human_bytes(size: int) -> str:
    value = float(size)
    for unit in ("B", "KiB", "MiB", "GiB"):
        if value < 1024 or unit == "GiB":
            return f"{value:.1f} {unit}" if unit != "B" else f"{int(value)} B"
        value /= 1024
    return f"{size} B"


def resolve_root(value: str, *, optional: bool = False) -> Path | None:
    root = Path(value).expanduser()
    required = root / "game" / "modules" / "tome" / "data" / "gfx"
    if not root.is_dir():
        if optional:
            print(f"skipping image sync: ToME root not found: {root}")
            return None
        raise SystemExit(f"error: ToME root not found: {root}")
    if not required.is_dir():
        if optional:
            print(f"skipping image sync: incomplete ToME tree (missing {required})")
            return None
        raise SystemExit(f"error: incomplete ToME tree (missing {required})")
    return root.resolve()


def default_root() -> str:
    env = os.environ.get("TOME_ROOT")
    if env:
        return env
    for candidate in ("~/t-engine4", "~/code/t-engine4"):
        if Path(candidate).expanduser().is_dir():
            return candidate
    return "~/t-engine4"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--tome-root",
        default=default_root(),
        help="ToME source tree (default: $TOME_ROOT, ~/t-engine4, ~/code/t-engine4)",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="report files that a sync would create, update, or prune; copy nothing",
    )
    parser.add_argument(
        "--prune",
        action="store_true",
        help="delete destination files under the managed image trees with no source",
    )
    parser.add_argument(
        "--dest",
        metavar="PATH",
        help=(
            "player layer destination root "
            "(default: $DOLL_IMAGES_DIR for --player-only, else frontend/public/images)"
        ),
    )
    parser.add_argument(
        "--if-available",
        action="store_true",
        help="skip with exit 0 when the ToME tree is missing (--check stays strict)",
    )
    scope_group = parser.add_mutually_exclusive_group()
    scope_group.add_argument(
        "--static-only",
        action="store_const",
        const=SCOPE_STATIC,
        dest="scope",
        help="only the tracked talent and class icons",
    )
    scope_group.add_argument(
        "--player-only",
        action="store_const",
        const=SCOPE_PLAYER,
        dest="scope",
        help="only the gitignored player layer trees",
    )
    parser.set_defaults(scope=SCOPE_ALL)
    args = parser.parse_args(argv)

    root = resolve_root(args.tome_root, optional=args.if_available and not args.check)
    if root is None:
        return 0

    if args.dest:
        player_dest = Path(args.dest).expanduser().resolve()
    elif args.scope == SCOPE_PLAYER and os.environ.get("DOLL_IMAGES_DIR"):
        player_dest = Path(os.environ["DOLL_IMAGES_DIR"]).expanduser().resolve()
    else:
        player_dest = PUBLIC_IMAGES

    if not args.check:
        outputs = []
        if args.scope != SCOPE_PLAYER:
            outputs.append(PUBLIC_IMAGES)
        if args.scope != SCOPE_STATIC:
            outputs.append(player_dest)
        data_version.ensure_output_allowed(
            "sync-images",
            data_version.engine_version(root),
            outputs,
            [PUBLIC_IMAGES],
        )

    pairs = collect_pairs(root, scope=args.scope, player_dest=player_dest)
    planned_bytes = sum(src.stat().st_size for src, _ in pairs)

    if args.check:
        pending: list[tuple[str, Path]] = []
        for src, dest in pairs:
            if not dest.is_file():
                pending.append(("missing", dest))
            elif dest.stat().st_size != src.stat().st_size:
                pending.append(("stale", dest))
            elif file_digest(dest) != file_digest(src):
                pending.append(("stale", dest))
        stale = stale_dest_files(pairs, scope=args.scope, player_dest=player_dest)
        for reason, dest in pending[:50]:
            print(f"{reason}: {display_path(dest)}")
        remaining = 50 - min(len(pending), 50)
        for dest in stale[:remaining]:
            print(f"orphaned: {display_path(dest)}")
        hidden = max(0, len(pending) - 50) + max(0, len(stale) - remaining)
        if hidden:
            print(f"... and {hidden} more")
        if pending or stale:
            print(
                f"check failed: {len(pending)} file(s) need syncing, "
                f"{len(stale)} orphaned file(s) "
                f"({human_bytes(planned_bytes)} planned)"
            )
            return 1
        print(f"check passed: {len(pairs)} files present ({human_bytes(planned_bytes)} total)")
        return 0

    if args.scope != SCOPE_PLAYER:
        PUBLIC_IMAGES.mkdir(parents=True, exist_ok=True)
    elif player_dest == PUBLIC_IMAGES:
        PUBLIC_IMAGES.mkdir(parents=True, exist_ok=True)

    copied = 0
    copied_bytes = 0
    unchanged = 0
    for src, dest in pairs:
        size = src.stat().st_size
        if dest.is_file() and dest.stat().st_size == size and file_digest(dest) == file_digest(src):
            unchanged += 1
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)
        copied += 1
        copied_bytes += size

    stale = stale_dest_files(pairs, scope=args.scope, player_dest=player_dest)
    pruned = 0
    if args.prune:
        for dest in stale:
            stop = PUBLIC_IMAGES
            try:
                dest.relative_to(player_dest)
            except ValueError:
                pass
            else:
                stop = player_dest
            prune_file(dest, stop=stop)
            pruned += 1

    addons = discover_addons(root)
    labels = ["gfx-tome"] + [addon_prefix(short) for short, _, _ in addons]
    print(f"synced {len(pairs)} files from {len(labels)} sources ({', '.join(labels)})")
    print(f"copied {copied} files ({human_bytes(copied_bytes)}); unchanged {unchanged}")
    if pruned:
        print(f"pruned {pruned} orphaned files")
    elif stale:
        print(f"left {len(stale)} orphaned files (pass --prune to remove)")
    if args.scope != SCOPE_PLAYER:
        print(f"static destination: {display_path(PUBLIC_IMAGES)}")
    if args.scope != SCOPE_STATIC:
        print(f"player destination: {display_path(player_dest)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
