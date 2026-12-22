"""Tests for the backend doll image route and engine health identity."""

from __future__ import annotations

import http.client
import json
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

import server  # noqa: E402


class StubWorker:
    def request(self, payload):
        return {"ok": True, "stats": {"status": "ok", "workers": 1}}


def write_png(path: Path, body: bytes = b"\x89PNG\r\n\x1a\n") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body)


class ImageServerTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        tmp_path = Path(self.tmp.name)

        self.doll_dir = tmp_path / "backend-images"
        self.web_dir = tmp_path / "frontend-dist"
        self.web_dir.mkdir()
        (self.web_dir / "index.html").write_text("<html>spa</html>", encoding="utf-8")

        self.doll_patch = mock.patch.object(server, "DOLL_IMAGES_DIR", self.doll_dir)
        self.doll_patch.start()
        self.addCleanup(self.doll_patch.stop)
        self.frontend_patch = mock.patch.object(server, "FRONTEND_DIR", self.web_dir)
        self.frontend_patch.start()
        self.addCleanup(self.frontend_patch.stop)

        self.server = server.ApiServer(("127.0.0.1", 0), server.ApiHandler)
        self.server.worker = StubWorker()
        self.server.pool = None
        self.server.version = "1.7.6"
        self.server.engine = {
            "version": "1.7.6",
            "dlcs": [],
            "dlcHash": "00000000",
        }
        self.server.tome_root = tmp_path / "tome"
        self.server.started_at = time.monotonic()
        self.server.characters_timeout = 1.0
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self._stop_server)

    def _stop_server(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)

    def request(self, path: str) -> tuple[int, dict[str, str], bytes]:
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            conn.request("GET", path)
            response = conn.getresponse()
            body = response.read()
            headers = {key.lower(): value for key, value in response.getheaders()}
            return response.status, headers, body
        finally:
            conn.close()

    def test_serves_png_with_content_type_and_immutable_cache(self) -> None:
        body = b"\x89PNG\r\n\x1a\nactual"
        path = (
            self.doll_dir
            / "gfx-tome"
            / "shockbolt"
            / "player"
            / "human_male"
            / "base_01.png"
        )
        path.parent.mkdir(parents=True)
        path.write_bytes(body)

        status, headers, response_body = self.request(
            "/images/gfx-tome/shockbolt/player/human_male/base_01.png"
        )

        self.assertEqual(status, 200)
        self.assertEqual(headers["content-type"], "image/png")
        self.assertEqual(headers["cache-control"], server.IMMUTABLE_CACHE_CONTROL)
        self.assertEqual(response_body, body)

    def test_missing_dlc_layer_falls_back_to_base_game_pack(self) -> None:
        body = b"\x89PNG\r\n\x1a\nbase-shadow"
        base_path = (
            self.doll_dir
            / "gfx-tome"
            / "shockbolt"
            / "player"
            / "elf_male"
            / "base_shadow_01.png"
        )
        write_png(base_path, body)

        status, headers, response_body = self.request(
            "/images/gfx-ashes/shockbolt/player/elf_male/base_shadow_01.png"
        )

        self.assertEqual(status, 200)
        self.assertEqual(headers["content-type"], "image/png")
        self.assertEqual(headers["cache-control"], server.IMMUTABLE_CACHE_CONTROL)
        self.assertEqual(response_body, body)

    def test_requested_pack_wins_over_base_game_fallback(self) -> None:
        override = b"\x89PNG\r\n\x1a\nashes-override"
        write_png(
            self.doll_dir
            / "gfx-ashes"
            / "shockbolt"
            / "player"
            / "elf_male"
            / "demonic_01.png",
            override,
        )
        write_png(
            self.doll_dir
            / "gfx-tome"
            / "shockbolt"
            / "player"
            / "elf_male"
            / "demonic_01.png",
            b"\x89PNG\r\n\x1a\nbase",
        )

        status, _, response_body = self.request(
            "/images/gfx-ashes/shockbolt/player/elf_male/demonic_01.png"
        )

        self.assertEqual(status, 200)
        self.assertEqual(response_body, override)

    def test_head_returns_headers_without_body(self) -> None:
        path = (
            self.doll_dir
            / "gfx-tome"
            / "shockbolt"
            / "player"
            / "human_male"
            / "base_01.png"
        )
        write_png(path)

        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            conn.request("HEAD", "/images/gfx-tome/shockbolt/player/human_male/base_01.png")
            response = conn.getresponse()
            body = response.read()
            headers = {key.lower(): value for key, value in response.getheaders()}
        finally:
            conn.close()

        self.assertEqual(response.status, 200)
        self.assertEqual(headers["content-type"], "image/png")
        self.assertEqual(headers["cache-control"], server.IMMUTABLE_CACHE_CONTROL)
        self.assertEqual(body, b"")

    def test_missing_file_returns_404_not_spa_fallback(self) -> None:
        status, headers, body = self.request(
            "/images/gfx-tome/shockbolt/player/human_male/missing.png"
        )

        self.assertEqual(status, 404)
        self.assertEqual(headers["content-type"], "application/json; charset=utf-8")
        self.assertIn(b"not_found", body)

    def test_rejects_raw_dot_dot_traversal(self) -> None:
        secret = self.doll_dir.parent / "secret.png"
        write_png(secret, b"secret")

        status, _, body = self.request(
            "/images/gfx-tome/shockbolt/player/../../../../secret.png"
        )

        self.assertEqual(status, 404)
        self.assertNotIn(b"secret", body)

    def test_rejects_encoded_dot_dot_traversal(self) -> None:
        secret = self.doll_dir.parent / "secret.png"
        write_png(secret, b"secret")

        status, _, body = self.request(
            "/images/gfx-tome/shockbolt/player/%2e%2e/%2e%2e/%2e%2e/secret.png"
        )

        self.assertEqual(status, 404)
        self.assertNotIn(b"secret", body)

    def test_non_gfx_images_are_not_served_by_doll_route(self) -> None:
        write_png(self.doll_dir / "other" / "player.png", b"not-a-doll")

        status, headers, body = self.request("/images/other/player.png")

        self.assertEqual(status, 404)
        self.assertNotEqual(headers.get("cache-control"), server.IMMUTABLE_CACHE_CONTROL)
        self.assertNotIn(b"not-a-doll", body)

    def test_health_engine_matches_engine_identity(self) -> None:
        addon = (
            Path(self.tmp.name)
            / "fake-tome"
            / "game"
            / "addons"
            / "tome-demo-1.2.3"
            / "init.lua"
        )
        addon.parent.mkdir(parents=True)
        addon.write_text(
            'for_module = "tome"\nshort_name = "demo"\naddon_version = {1, 2, 3}\n',
            encoding="utf-8",
        )
        expected = server.engine_identity("1.7.6", addon.parents[3])
        self.server.engine = expected

        status, headers, body = self.request("/health")

        self.assertEqual(status, 200)
        self.assertEqual(headers["content-type"], "application/json; charset=utf-8")
        payload = json.loads(body)
        self.assertEqual(payload["engine"], expected)
        self.assertEqual(payload["engine"]["version"], "1.7.6")
        self.assertEqual(payload["engine"]["dlcs"], ["demo-1.2.3"])
        self.assertRegex(payload["engine"]["dlcHash"], r"^[0-9a-f]{8}$")

    def test_discover_addons_supports_flat_and_nested_layouts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            flat = root / "game" / "addons" / "tome-newdlc"
            flat.mkdir(parents=True)
            (flat / "init.lua").write_text(
                'short_name = "newdlc"\nfor_module = "tome"\n'
                "version = {2, 0, 0}\naddon_version = {0, 7, 0}\n",
                encoding="utf-8",
            )
            nested = root / "game" / "addons" / "tome-demo" / "tome-demo"
            nested.mkdir(parents=True)
            (nested / "init.lua").write_text(
                'short_name = "demo"\nfor_module = "tome"\n'
                "version = {1, 7, 4}\naddon_version = {1, 2, 3}\n",
                encoding="utf-8",
            )

            self.assertEqual(
                server.discover_addons(root),
                [
                    ("demo-1.2.3", nested),
                    ("newdlc-0.7.0", flat),
                ],
            )

    def test_static_talent_and_class_icons_still_served(self) -> None:
        write_png(self.web_dir / "images" / "talents" / "flame.png", b"talent")
        write_png(
            self.web_dir / "images" / "class-icons" / "archer_32_bg.png",
            b"class",
        )

        talent_status, talent_headers, talent_body = self.request(
            "/images/talents/flame.png"
        )
        class_status, class_headers, class_body = self.request(
            "/images/class-icons/archer_32_bg.png"
        )

        self.assertEqual(talent_status, 200)
        self.assertEqual(talent_headers["content-type"], "image/png")
        self.assertEqual(talent_headers["cache-control"], "no-cache")
        self.assertEqual(talent_body, b"talent")
        self.assertEqual(class_status, 200)
        self.assertEqual(class_headers["content-type"], "image/png")
        self.assertEqual(class_body, b"class")


if __name__ == "__main__":
    unittest.main()
