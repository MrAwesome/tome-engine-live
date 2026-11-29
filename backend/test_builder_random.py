from __future__ import annotations

import copy
import json
import random
import unittest
from pathlib import Path

try:  # unittest discover -s backend imports modules as top-level names.
    from backend import builder_random
except ModuleNotFoundError:  # pragma: no cover - direct module invocation
    import builder_random

FIXTURE_PATH = Path(__file__).resolve().parent / "fixtures" / "random-character.json"


class RandomCharacterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.catalog = builder_random.load_catalog()
        cls.name_pools = builder_random.load_name_pools()

    def _campaign(self, campaign_id: str) -> dict:
        return next(
            campaign
            for campaign in self.catalog["campaigns"]
            if campaign["id"] == campaign_id
        )

    def test_fixture_is_deterministic_and_canonical(self) -> None:
        raw = FIXTURE_PATH.read_text(encoding="utf-8")
        fixture = json.loads(raw)

        self.assertEqual(raw, builder_random.canonical_json(fixture))
        self.assertEqual(fixture, builder_random.build_fixture())
        self.assertEqual(
            builder_random.build_fixture(), builder_random.build_fixture()
        )

    def test_injected_rng_controls_generation(self) -> None:
        first = builder_random.random_character(rng=random.Random(42))
        second = builder_random.random_character(rng=random.Random(42))

        self.assertEqual(first, second)
        self.assertNotEqual(
            first, builder_random.random_character(rng=random.Random(43))
        )

    def test_hundred_combos_exclude_adventurer_and_have_names(self) -> None:
        rng = random.Random(20261129)
        campaign_ids = {campaign["id"] for campaign in self.catalog["campaigns"]}

        for _ in range(100):
            character = builder_random.random_character(
                rng=rng, catalog=self.catalog, name_pools=self.name_pools
            )
            campaign = self._campaign(character["campaign"])

            self.assertNotEqual(character["class"], "Adventurer")
            self.assertNotIn(character["class"], builder_random.EXCLUDED_CLASSES)
            self.assertNotEqual(character["subclass"], "Wanderer")
            self.assertIn(character["sex"], {"Male", "Female"})
            self.assertTrue(character["name"].strip())
            self.assertIn(character["campaign"], campaign_ids)
            self.assertIn(character["difficulty"], campaign["difficulties"])
            self.assertIn(character["permadeath"], campaign["permadeaths"])

            pool_key = self.name_pools["subracePools"].get(
                character["subrace"], "default"
            )
            pool = self.name_pools["pools"].get(
                pool_key, self.name_pools["default"]
            )
            self.assertIn(character["name"], pool[character["sex"]])

    def test_campaign_and_difficulty_defaults(self) -> None:
        character = builder_random.random_character(rng=random.Random(0))
        self.assertEqual(character["campaign"], "Maj'Eyal")
        self.assertEqual(character["difficulty"], "Normal")
        self.assertEqual(character["permadeath"], "Adventure")

        orcs = builder_random.random_character(
            "Orcs", rng=random.Random(0)
        )
        self.assertEqual(orcs["campaign"], "Orcs")
        self.assertEqual(orcs["difficulty"], "Normal")
        self.assertEqual(orcs["permadeath"], "Adventure")

    def test_campaign_descriptor_choices_are_respected(self) -> None:
        catalog = copy.deepcopy(self.catalog)
        catalog["campaigns"][0]["descriptorChoices"] = {
            "race": {"__ALL__": "disallow", "Human": "allow"},
            "subrace": {"__ALL__": "disallow", "Higher": "allow"},
            "class": {"__ALL__": "disallow", "Mage": "allow"},
        }

        for seed in range(20):
            character = builder_random.random_character(
                "Maj'Eyal", rng=random.Random(seed), catalog=catalog
            )
            self.assertEqual(character["race"], "Human")
            self.assertEqual(character["subrace"], "Higher")
            self.assertEqual(character["class"], "Mage")
            self.assertIn(
                character["subclass"],
                {
                    subclass["name"]
                    for class_ in catalog["classes"]
                    if class_["name"] == "Mage"
                    for subclass in class_["subclasses"]
                },
            )

    def test_invalid_campaign_returns_400_shape(self) -> None:
        status, body = builder_random.handle_random_character(
            {"campaign": "Nowhere"}, rng=random.Random(0)
        )

        self.assertEqual(status, 400)
        self.assertEqual(body["code"], "unknown_campaign")
        self.assertIn("Nowhere", body["error"])

        status, body = builder_random.handle_random_character(
            "campaign=Nowhere", rng=random.Random(0)
        )
        self.assertEqual(status, 400)
        self.assertEqual(set(body), {"error", "code"})

        with self.assertRaises(builder_random.RandomCharacterError):
            builder_random.random_character("Nowhere", rng=random.Random(0))

    def test_valid_campaign_returns_200_shape(self) -> None:
        status, body = builder_random.handle_random_character(
            {"campaign": "Orcs"}, rng=random.Random(5)
        )

        self.assertEqual(status, 200)
        self.assertEqual(
            set(body),
            {
                "race",
                "subrace",
                "class",
                "subclass",
                "sex",
                "name",
                "campaign",
                "difficulty",
                "permadeath",
            },
        )
        self.assertEqual(body["campaign"], "Orcs")


if __name__ == "__main__":
    unittest.main()
