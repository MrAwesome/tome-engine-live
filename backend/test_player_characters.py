#!/usr/bin/env python3
"""Tests for the te4.org player character listing."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

import player_characters  # noqa: E402


PROFILE_HTML = """
<html><body>
<div class="tabs primary">
  <a href="/users/gleesus">View</a>
  <a href="/user/369201/characters">Characters</a>
  <a href="/user/369201/wins">Winners</a>
</div>
</body></html>
"""

LISTING_HTML = """
<html><body>
<table class="sticky-enabled">
 <thead><tr><th>Name</th><th>Game</th><th>Last updated</th> </tr></thead>
<tbody>
 <tr class="odd"><td><a href="/characters/369201/tome/557d72bc-495b-40d3-99df-549c70d55a15">Debuffy the level 13 Doomelf Wyrmic</a></td><td>tome</td><td>10 hours 23 min ago</td> </tr>
 <tr class="even"><td><a href="/characters/369201/tome/e75aee68-fc81-4ea2-a243-30bb928dc436" style="color:#FF0000">Daella the level 13 Ogre Archmage</a></td><td>tome</td><td>1 day 1 hour ago</td> </tr>
 <tr class="odd"><td><a href="/characters/369201/tome/1f341b53-8040-4cd7-b19d-7b8fcb8c5cdc" style="color:#00FF00">Orvar &amp; friends the level 5 Cornac Archer</a></td><td>tome</td><td>2 days 2 hours ago</td> </tr>
 <tr class="even"><td>not a character</td><td>tome</td><td>now</td> </tr>
</tbody>
</table>
<div class="item-list"><ul class="pager"><li class='pager-current first'>1</li><li class='pager-next''>
  <a class='active' title='Go to next page' href='/user/369201/characters?page=1'>next</a>
</li></ul></div>
</body></html>
"""

SECOND_PAGE_HTML = """
<html><body>
<table>
<tbody>
 <tr><td><a href="/characters/369201/tome/44b65a7f-88f8-4d97-8b89-ae9641ce3bab">UnlockDoomelf the level 39 Cornac Archmage</a></td><td>tome</td><td>2 days 11 hours ago</td></tr>
</tbody>
</table>
</body></html>
"""

NO_NEXT_LINK_HTML = """
<html><body>
<table><tbody>
 <tr><td><a href="/characters/369201/tome/557d72bc-495b-40d3-99df-549c70d55a15">Debuffy the level 13 Doomelf Wyrmic</a></td><td>tome</td><td>10 hours 23 min ago</td></tr>
</tbody></table>
</body></html>
"""


class UsernameTests(unittest.TestCase):
    def test_accepts_normal_usernames(self):
        self.assertEqual(player_characters.normalize_username("gleesus"), "gleesus")
        self.assertEqual(
            player_characters.normalize_username("  Some_User-1.2  "),
            "Some_User-1.2",
        )

    def test_rejects_unsafe_usernames(self):
        for value in (None, 123, "", "   ", "a/b", "a\\b", "a?b", "a#b", "..", "a\x00b"):
            with self.subTest(value=value):
                with self.assertRaises(player_characters.CharactersError):
                    player_characters.normalize_username(value)


class LimitTests(unittest.TestCase):
    def test_accepts_limits(self):
        self.assertEqual(player_characters.normalize_limit("10"), 10)
        self.assertEqual(player_characters.normalize_limit(1), 1)
        self.assertEqual(player_characters.normalize_limit(100), 100)

    def test_rejects_bad_limits(self):
        for value in (True, False, 0, -1, 101, 1.5, "ten", None):
            with self.subTest(value=value):
                with self.assertRaises(player_characters.CharactersError):
                    player_characters.normalize_limit(value)


class ProfileTests(unittest.TestCase):
    def test_extracts_user_id(self):
        self.assertEqual(player_characters.parse_profile_html(PROFILE_HTML), "369201")

    def test_reports_missing_character_link(self):
        with self.assertRaises(player_characters.CharactersError):
            player_characters.parse_profile_html("<html><body>No tabs</body></html>")


class ListingTests(unittest.TestCase):
    def test_parses_rows_in_order(self):
        entries, next_href = player_characters.parse_listing_html(LISTING_HTML)
        self.assertEqual(len(entries), 3)
        self.assertEqual(
            entries[0].character_vault_link,
            "https://te4.org/characters/369201/tome/"
            "557d72bc-495b-40d3-99df-549c70d55a15",
        )
        self.assertEqual(
            entries[0].character_name,
            "Debuffy the level 13 Doomelf Wyrmic",
        )
        self.assertEqual(entries[0].name, "Debuffy")
        self.assertEqual(entries[0].level, 13)
        self.assertEqual(entries[0].race, "Doomelf")
        self.assertEqual(entries[0].character_class, "Wyrmic")
        self.assertEqual(entries[0].to_dict()["class"], "Wyrmic")
        self.assertEqual(entries[0].game, "tome")
        self.assertEqual(entries[0].last_updated, "10 hours 23 min ago")
        self.assertFalse(entries[0].is_dead)
        self.assertFalse(entries[0].is_winner)
        self.assertTrue(entries[1].is_dead)
        self.assertFalse(entries[1].is_winner)
        self.assertEqual(
            entries[2].character_name,
            "Orvar & friends the level 5 Cornac Archer",
        )
        self.assertEqual(entries[2].name, "Orvar & friends")
        self.assertEqual(entries[2].level, 5)
        self.assertEqual(entries[2].race, "Cornac")
        self.assertEqual(entries[2].character_class, "Archer")
        self.assertFalse(entries[2].is_dead)
        self.assertTrue(entries[2].is_winner)
        self.assertEqual(next_href, "/user/369201/characters?page=1")

    def test_label_parsing_handles_multiword_race_and_class(self):
        self.assertEqual(
            player_characters._parse_character_label(
                "Bluff the level 38 Kruk Yeti Sun Paladin"
            ),
            ("Bluff", 38, "Kruk Yeti", "Sun Paladin"),
        )
        self.assertEqual(
            player_characters._parse_character_label("Solo the level 1 Orc"),
            ("Solo", 1, "Orc", None),
        )
        self.assertEqual(
            player_characters._parse_character_label(
                "Golem the level 20 Runic Golem Brawler"
            ),
            ("Golem", 20, "Runic Golem", "Brawler"),
        )
        self.assertEqual(
            player_characters._parse_character_label(
                "Tutorial the level 1 Tutorial Human Adventurer"
            ),
            ("Tutorial", 1, "Tutorial Human", "Adventurer"),
        )

    def test_label_parsing_falls_back_and_reports_unknown(self):
        self.assertEqual(
            player_characters._parse_character_label("Solo the level 1 Oddball"),
            ("Solo", 1, "Oddball", None),
        )
        self.assertEqual(
            player_characters._parse_character_label(
                "Two Words the level 2 Weird Thing"
            ),
            ("Two Words", 2, "Weird", "Thing"),
        )
        self.assertEqual(
            player_characters._parse_character_label("not a character"),
            (None, None, None, None),
        )

    def test_ignores_non_character_rows_and_missing_next_link(self):
        entries, next_href = player_characters.parse_listing_html(NO_NEXT_LINK_HTML)
        self.assertEqual(len(entries), 1)
        self.assertIsNone(next_href)

    def test_dead_colour_heuristics(self):
        for style in ("color:#FF0000", "color: #f00", "COLOR: red", "color:rgb(255, 0, 0)"):
            with self.subTest(style=style):
                self.assertTrue(player_characters._is_red(style))
        for style in ("", "color:#FFCC00", "color:#00FF00"):
            with self.subTest(style=style):
                self.assertFalse(player_characters._is_red(style))

    def test_winner_colour_heuristics(self):
        for style in ("color:#00FF00", "color: #0f0", "COLOR: green", "color:rgb(0, 255, 0)"):
            with self.subTest(style=style):
                self.assertTrue(player_characters._is_green(style))
        for style in ("", "color:#FFCC00", "color:#FF0000"):
            with self.subTest(style=style):
                self.assertFalse(player_characters._is_green(style))


class ListCharactersTests(unittest.TestCase):
    def test_follows_pagination_until_limit(self):
        pages = {
            "https://te4.org/users/gleesus": PROFILE_HTML,
            "https://te4.org/user/369201/characters": LISTING_HTML,
            "https://te4.org/user/369201/characters?page=1": SECOND_PAGE_HTML,
        }

        def fake_fetch(url, *, timeout=player_characters.DEFAULT_TIMEOUT):
            return pages[url]

        with mock.patch.object(player_characters, "_fetch_te4_html", side_effect=fake_fetch):
            result = player_characters.list_characters("gleesus", 4)

        self.assertEqual(result.username, "gleesus")
        self.assertEqual(result.user_id, "369201")
        self.assertEqual(len(result.characters), 4)
        self.assertEqual(
            result.characters[3].character_name,
            "UnlockDoomelf the level 39 Cornac Archmage",
        )
        self.assertEqual(result.characters[3].name, "UnlockDoomelf")
        self.assertEqual(result.characters[3].level, 39)
        self.assertEqual(result.characters[3].race, "Cornac")
        self.assertEqual(result.characters[3].character_class, "Archmage")
        self.assertTrue(result.characters[2].is_winner)
        self.assertIn("is_winner", result.characters[2].to_dict())

    def test_default_limit_is_ten(self):
        self.assertEqual(player_characters.DEFAULT_LIMIT, 10)


if __name__ == "__main__":
    unittest.main()
