#!/usr/bin/env python3
"""Tests for request bounds that protect the engine worker."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

import server  # noqa: E402


class NumberBoundsTest(unittest.TestCase):
    def test_rejects_absurd_magnitudes(self):
        with self.assertRaises(server.RequestError):
            server._number(server.MAX_ABS_NUMBER + 1, "player.max_life")
        with self.assertRaises(server.RequestError):
            server._number(-server.MAX_ABS_NUMBER - 1, "player.max_life")
        with self.assertRaises(server.RequestError):
            server._number(float("inf"), "player.max_life")
        with self.assertRaises(server.RequestError):
            server._number(float("nan"), "player.max_life")
        # Huge JSON integer literals parse to arbitrary-precision ints.
        with self.assertRaises(server.RequestError):
            server._number(10**400, "player.max_life")

    def test_accepts_vault_scale_values(self):
        self.assertEqual(server._number(1_000_000_000, "value"), 1_000_000_000)
        self.assertEqual(server._number(-1_000_000_000.0, "value"), -1_000_000_000.0)

    def test_rejects_boolean(self):
        with self.assertRaises(server.RequestError):
            server._number(True, "value")


class PlayerValidationTest(unittest.TestCase):
    def test_level_is_bounded(self):
        server._normalize_player({"level": server.MAX_LEVEL})
        with self.assertRaises(server.RequestError):
            server._normalize_player({"level": server.MAX_LEVEL + 1})
        with self.assertRaises(server.RequestError):
            server._normalize_player({"level": -1})

    def test_strings_are_bounded(self):
        server._normalize_player({"type": "x" * server.MAX_TEXT_LENGTH})
        with self.assertRaises(server.RequestError):
            server._normalize_player({"type": "x" * (server.MAX_TEXT_LENGTH + 1)})
        with self.assertRaises(server.RequestError):
            server._normalize_player({"type": "bad\nvalue"})

    def test_descriptors_are_bounded(self):
        server._normalize_player(
            {"descriptor": {"subclass": "x" * server.MAX_TEXT_LENGTH}}
        )
        with self.assertRaises(server.RequestError):
            server._normalize_player(
                {"descriptor": {"subclass": "x" * (server.MAX_TEXT_LENGTH + 1)}}
            )


class TalentIdTest(unittest.TestCase):
    def test_accepts_realistic_ids(self):
        self.assertEqual(server._talent_id(" T_RUNE:_BLINK_1 ", "id"), "T_RUNE:_BLINK_1")

    def test_rejects_long_and_control_ids(self):
        with self.assertRaises(server.RequestError):
            server._talent_id("T_" + "X" * server.MAX_TALENT_ID_LENGTH, "id")
        with self.assertRaises(server.RequestError):
            server._talent_id("T_FLAM\nE", "id")
        with self.assertRaises(server.RequestError):
            server._talent_id("   ", "id")


class QueryBoundsTest(unittest.TestCase):
    def test_query_int(self):
        self.assertEqual(server._query_int({"limit": ["10"]}, "limit", None, 0, 1000), 10)
        with self.assertRaises(server.RequestError):
            server._query_int({"limit": ["1001"]}, "limit", None, 0, 1000)
        with self.assertRaises(server.RequestError):
            server._query_int({"limit": ["-1"]}, "limit", None, 0, 1000)
        with self.assertRaises(server.RequestError):
            server._query_int({"limit": ["many"]}, "limit", None, 0, 1000)
        with self.assertRaises(server.RequestError):
            server._query_int({"limit": ["1", "2"]}, "limit", None, 0, 1000)

    def test_query_text(self):
        self.assertEqual(server._query_text({"q": ["fire"]}, "q"), "fire")
        with self.assertRaises(server.RequestError):
            server._query_text({"q": ["x" * 101]}, "q")

    def test_query_mastery(self):
        self.assertEqual(server._query_mastery({"mastery": ["1.3"]}), 1.3)
        self.assertIsNone(server._query_mastery({}))
        for value in ("0", "11", "abc", "nan", "inf"):
            with self.assertRaises(server.RequestError):
                server._query_mastery({"mastery": [value]})


class CharacterRequestTest(unittest.TestCase):
    def test_valid_request(self):
        prepared = server._prepare_character_request(
            {
                "mastery": 1.3,
                "effective_level": 0,
                "raw_level": 0,
                "player": {
                    "level": 13,
                    "str": 19,
                    "wil": 39,
                    "cun": 22,
                    "resists.FIRE": 26,
                },
                "derived": {"spellpower": 22, "mind_crit": 4},
            },
            single_id="T_FIRE_BREATH",
        )
        self.assertEqual(prepared["talents"][0]["id"], "T_FIRE_BREATH")
        self.assertEqual(prepared["player"]["stats"]["str"], 19)
        self.assertEqual(prepared["derived"]["spellpower"], 22)

    def test_batch_limit(self):
        talents = [{"id": "T_FLAME"}] * (server.MAX_BATCH_TALENTS + 1)
        with self.assertRaises(server.RequestError) as caught:
            server._prepare_character_request({"talents": talents})
        self.assertEqual(caught.exception.status, 413)

    def test_rejects_absurd_player_value(self):
        with self.assertRaises(server.RequestError):
            server._prepare_character_request(
                {"talents": [{"id": "T_FLAME"}], "player": {"combat_dam": 1e12}}
            )

    def test_rejects_long_talent_id(self):
        with self.assertRaises(server.RequestError):
            server._prepare_character_request(
                {"talents": [{"id": "T_" + "X" * 100}]}
            )

    def test_character_name_is_bounded_and_keys_the_cache(self):
        prepared = server._prepare_character_request(
            {
                "talents": [{"id": "T_FLAME"}],
                "character_name": "Aerth",
            }
        )
        self.assertEqual(prepared["character_name"], "Aerth")
        other = server._prepare_character_request(
            {
                "talents": [{"id": "T_FLAME"}],
                "character_name": "Brenn",
            }
        )
        self.assertNotEqual(prepared["context_key"], other["context_key"])
        with self.assertRaises(server.RequestError):
            server._prepare_character_request(
                {
                    "talents": [{"id": "T_FLAME"}],
                    "character_name": "x" * (server.MAX_TEXT_LENGTH + 1),
                }
            )


if __name__ == "__main__":
    unittest.main()
