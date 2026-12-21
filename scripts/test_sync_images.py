"""Tests for the image-sync destination override and scopes."""

from __future__ import annotations

import importlib.util
import io
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parent / "sync-images.py"

spec = importlib.util.spec_from_file_location("sync_images_dest", SCRIPT)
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


def run_main(argv: list[str]) -> tuple[int, str]:
    output = io.StringIO()
    with redirect_stdout(output):
        code = sync_images.main(argv)
    return code, output.getvalue()


class DestinationOverrideTest(unittest.TestCase):
    def test_player_scope_writes_below_override_destination(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            root = make_tree(tmp_path / "tome")
            public = tmp_path / "frontend-public" / "images"
            dest = tmp_path / "backend-images"

            with mock.patch.object(sync_images, "PUBLIC_IMAGES", public):
                pairs = sync_images.collect_pairs(
                    root, scope=sync_images.SCOPE_PLAYER, player_dest=dest
                )

        destinations = {dest_path.relative_to(dest).as_posix() for _, dest_path in pairs}
        self.assertEqual(
            destinations,
            {"gfx-tome/shockbolt/player/human_male/base_01.png"},
        )

    def test_static_icons_stay_in_public_images_with_override(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            root = make_tree(tmp_path / "tome")
            public = tmp_path / "frontend-public" / "images"
            dest = tmp_path / "backend-images"

            with mock.patch.object(sync_images, "PUBLIC_IMAGES", public):
                pairs = sync_images.collect_pairs(root, player_dest=dest)

        by_source = {src.relative_to(root).as_posix(): dest_path for src, dest_path in pairs}
        self.assertEqual(
            by_source["game/modules/tome/data/gfx/talents/flame.png"],
            public / "talents" / "flame.png",
        )
        self.assertEqual(
            by_source["game/modules/tome/data/gfx/class-icons/archer_32_bg.png"],
            public / "class-icons" / "archer_32_bg.png",
        )
        self.assertEqual(
            by_source["game/modules/tome/data/gfx/shockbolt/player/human_male/base_01.png"],
            dest / "gfx-tome" / "shockbolt" / "player" / "human_male" / "base_01.png",
        )

    def test_player_only_run_does_not_touch_the_frontend_tree(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            root = make_tree(tmp_path / "tome")
            public = tmp_path / "frontend-public" / "images"
            dest = tmp_path / "backend-images"

            with mock.patch.object(sync_images, "PUBLIC_IMAGES", public):
                code, _ = run_main(
                    [
                        "--player-only",
                        "--dest",
                        str(dest),
                        "--tome-root",
                        str(root),
                    ]
                )

            self.assertEqual(code, 0)
            self.assertTrue(
                (dest / "gfx-tome" / "shockbolt" / "player" / "human_male" / "base_01.png").is_file()
            )
            self.assertFalse((public / "gfx-tome").exists())
            self.assertFalse((public / "talents").exists())
            self.assertFalse((public / "class-icons").exists())

    def test_player_only_uses_doll_images_dir_by_default(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            root = make_tree(tmp_path / "tome")
            public = tmp_path / "frontend-public" / "images"
            dest = tmp_path / "env-images"

            with mock.patch.object(sync_images, "PUBLIC_IMAGES", public):
                with mock.patch.dict(
                    "os.environ", {"DOLL_IMAGES_DIR": str(dest)}, clear=False
                ):
                    code, _ = run_main(
                        ["--player-only", "--tome-root", str(root)]
                    )

            self.assertEqual(code, 0)
            self.assertTrue(
                (dest / "gfx-tome" / "shockbolt" / "player" / "human_male" / "base_01.png").is_file()
            )
            self.assertFalse((public / "gfx-tome").exists())

    def test_check_and_prune_use_the_override_destination(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            root = make_tree(tmp_path / "tome")
            public = tmp_path / "frontend-public" / "images"
            dest = tmp_path / "backend-images"
            orphan = dest / "gfx-tome" / "shockbolt" / "player" / "human_male" / "old.png"

            with mock.patch.object(sync_images, "PUBLIC_IMAGES", public):
                code, _ = run_main(
                    ["--player-only", "--dest", str(dest), "--tome-root", str(root)]
                )
                self.assertEqual(code, 0)

                orphan.write_bytes(b"stale")
                code, output = run_main(
                    [
                        "--player-only",
                        "--check",
                        "--dest",
                        str(dest),
                        "--tome-root",
                        str(root),
                    ]
                )
                self.assertEqual(code, 1)
                self.assertIn("orphaned", output)
                self.assertTrue(orphan.is_file())

                code, _ = run_main(
                    [
                        "--player-only",
                        "--prune",
                        "--dest",
                        str(dest),
                        "--tome-root",
                        str(root),
                    ]
                )
                self.assertEqual(code, 0)
                self.assertFalse(orphan.exists())

                code, _ = run_main(
                    [
                        "--player-only",
                        "--check",
                        "--dest",
                        str(dest),
                        "--tome-root",
                        str(root),
                    ]
                )
                self.assertEqual(code, 0)

            self.assertFalse((public / "gfx-tome").exists())


if __name__ == "__main__":
    unittest.main()
