"""Tests for the frontend image-sync scopes."""

from __future__ import annotations

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

BACKEND_DIR = Path(__file__).resolve().parent
SCRIPT = BACKEND_DIR.parent / "scripts" / "sync-images.py"

spec = importlib.util.spec_from_file_location("sync_images", SCRIPT)
if spec is None or spec.loader is None:  # pragma: no cover - import failure
    raise RuntimeError(f"could not load {SCRIPT}")
sync_images = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = sync_images
spec.loader.exec_module(sync_images)


def make_tree(root: Path) -> Path:
    gfx = root / "game" / "modules" / "tome" / "data" / "gfx"
    files = {
        gfx / "talents" / "flame.png": b"talent",
        gfx / "class-icons" / "archer_32_bg.png": b"class",
        gfx / "shockbolt" / "player" / "human_male" / "base_01.png": b"doll",
    }
    for path, body in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
    return root


class ScopeTest(unittest.TestCase):
    def test_static_scope_skips_player_trees(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = make_tree(Path(tmp) / "tome")
            pairs = sync_images.collect_pairs(root, scope=sync_images.SCOPE_STATIC)

        destinations = {
            dest.relative_to(sync_images.PUBLIC_IMAGES).as_posix()
            for _, dest in pairs
        }
        self.assertEqual(
            destinations,
            {
                "talents/flame.png",
                "class-icons/archer_32_bg.png",
            },
        )

    def test_player_scope_skips_static_icons(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = make_tree(Path(tmp) / "tome")
            pairs = sync_images.collect_pairs(root, scope=sync_images.SCOPE_PLAYER)

        destinations = {
            dest.relative_to(sync_images.PUBLIC_IMAGES).as_posix()
            for _, dest in pairs
        }
        self.assertEqual(
            destinations,
            {"gfx-tome/shockbolt/player/human_male/base_01.png"},
        )

    def test_default_scope_keeps_both_groups(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = make_tree(Path(tmp) / "tome")
            pairs = sync_images.collect_pairs(root)

        self.assertEqual(len(pairs), 3)

    def test_stale_detection_does_not_cross_scopes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            public = Path(tmp) / "images"
            stale_paths = [
                public / "talents" / "old.png",
                public / "class-icons" / "old.png",
                public / "gfx-tome" / "shockbolt" / "player" / "human_male" / "old.png",
            ]
            for path in stale_paths:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"stale")

            with mock.patch.object(sync_images, "PUBLIC_IMAGES", public):
                static_stale = sync_images.stale_dest_files([], scope=sync_images.SCOPE_STATIC)
                player_stale = sync_images.stale_dest_files([], scope=sync_images.SCOPE_PLAYER)
                all_stale = sync_images.stale_dest_files([])

        self.assertEqual(static_stale, sorted(stale_paths[:2]))
        self.assertEqual(player_stale, [stale_paths[2]])
        self.assertEqual(all_stale, sorted(stale_paths))


class AddonDiscoveryTests(unittest.TestCase):
    def test_discovers_flat_and_nested_addons_with_generic_prefix(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            flat = root / "game" / "addons" / "tome-newdlc"
            flat.mkdir(parents=True)
            (flat / "init.lua").write_text(
                'short_name = "newdlc"\nfor_module = "tome"\n'
                'version = {2, 0, 0}\naddon_version = {0, 7, 0}\n',
                encoding="utf-8",
            )
            (flat / "overload" / "data" / "gfx").mkdir(parents=True)
            (flat / "data" / "gfx").mkdir(parents=True)
            nested = (
                root
                / "game"
                / "addons"
                / "tome-demo"
                / "tome-demo"
            )
            nested.mkdir(parents=True)
            (nested / "init.lua").write_text(
                'short_name = "demo"\nfor_module = "tome"\n'
                'version = {1, 7, 4}\naddon_version = {1, 2, 3}\n',
                encoding="utf-8",
            )

            found = sync_images.discover_addons(root)
            gfx_roots = sync_images.addon_gfx_roots(flat)

        self.assertEqual(
            found,
            [
                ("demo", "demo-1.2.3", nested),
                ("newdlc", "newdlc-0.7.0", flat),
            ],
        )
        self.assertEqual(sync_images.addon_prefix("ashes-urhrok"), "gfx-ashes")
        self.assertEqual(sync_images.addon_prefix("newdlc"), "gfx-newdlc")
        self.assertEqual(
            gfx_roots,
            [flat / "overload" / "data" / "gfx", flat / "data" / "gfx"],
        )


if __name__ == "__main__":
    unittest.main()
