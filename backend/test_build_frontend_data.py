"""Tests for the static builder data generator and verifier."""

from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Any

BACKEND_DIR = Path(__file__).resolve().parent
TOOLS_DIR = BACKEND_DIR / "tools"
for _path in (BACKEND_DIR, TOOLS_DIR):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import builder_presets  # noqa: E402
import build_frontend_data as bfd  # noqa: E402


def make_catalog() -> dict[str, Any]:
    return {
        "schema": 1,
        "engine": {
            "version": "1.7.6",
            "dlcHash": "abc12345",
            "dlcs": ["tome-orcs-1.1.10"],
        },
        "generatedAt": bfd.FIXED_GENERATED_AT,
        "campaigns": [],
        "races": [],
        "classes": [],
        "categories": [
            {
                "id": "spell/fire",
                "name": "Fire",
                "type": "spell",
                "generic": False,
                "description": "Fire spells",
                "talentIds": ["T_FLAME", "T_FIRE_BREATH"],
                "commonMasteries": [1.0, 1.3],
                "sourceKinds": ["class"],
            },
            {
                "id": "technique/combat",
                "name": "Combat",
                "type": "technique",
                "generic": False,
                "description": "Combat techniques",
                "talentIds": ["T_ATTACK"],
                "commonMasteries": [1.0],
                "sourceKinds": [],
            },
        ],
        "talents": [],
        "prodigies": [],
        "optionalCategories": [],
        "permanentItems": [],
        "permanentActions": [],
    }


def make_index(catalog: dict[str, Any], context: str) -> dict[str, Any]:
    preset, adept = builder_presets.parse_context(context)
    return builder_presets.make_index(
        engine=catalog["engine"],
        preset=preset,
        adept=adept,
        categories=catalog["categories"],
    )


def make_category_document(
    catalog: dict[str, Any],
    context: str,
    category: dict[str, Any],
) -> dict[str, Any]:
    preset, adept = builder_presets.parse_context(context)
    masteries = sorted({float(value) for value in category["commonMasteries"]})
    highest = masteries[-1]
    talents: list[dict[str, Any]] = []
    for talent_id in category["talentIds"]:
        variants = [
            {
                "mastery": mastery,
                "effectiveLevel": (5 + (1.5 if adept else 0.0)) * mastery,
                "description": f"<p>{talent_id} at {mastery}</p>",
            }
            for mastery in masteries
        ]
        row: dict[str, Any] = {
            "id": talent_id,
            "name": talent_id.title(),
            "points": 5,
            "mastery": highest,
            "rawLevel": 5,
            "effectiveLevel": (5 + (1.5 if adept else 0.0)) * highest,
            "description": f"<p>{talent_id} at {highest}</p>",
        }
        if len(variants) > 1:
            row["masteryVariants"] = variants
        talents.append(row)
    return builder_presets.make_category(
        engine=catalog["engine"],
        preset=preset,
        adept=adept,
        category=category,
        talents=talents,
    )


def build_files(
    contexts: tuple[str, ...] = ("late", "late-adept"),
    *,
    catalog: dict[str, Any] | None = None,
) -> dict[str, bytes]:
    catalog = catalog or make_catalog()
    catalog_bytes = bfd.canonical_json(catalog)
    indexes: dict[str, bytes] = {}
    categories: dict[str, dict[str, bytes]] = {}
    for context in contexts:
        indexes[context] = bfd.canonical_json(make_index(catalog, context))
        categories[context] = {
            category["id"]: bfd.canonical_json(
                make_category_document(catalog, context, category)
            )
            for category in catalog["categories"]
        }
    return bfd.assemble_files(
        catalog=catalog,
        catalog_bytes=catalog_bytes,
        contexts=contexts,
        indexes=indexes,
        categories=categories,
    )


class BuildFrontendDataTest(unittest.TestCase):
    def write(self, files: dict[str, bytes]) -> tempfile.TemporaryDirectory:
        temporary = tempfile.TemporaryDirectory(prefix="builder-data-test-")
        bfd.write_dataset(temporary.name, files)
        return temporary

    def test_manifest_integrity(self) -> None:
        files = build_files()
        with self.write(files) as directory:
            root = Path(directory)
            manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["schema"], 1)
            self.assertEqual(manifest["engine"], make_catalog()["engine"])
            self.assertEqual(manifest["dataVersion"], bfd.data_version(files))
            self.assertEqual(manifest["presetContexts"], ["late", "late-adept"])

            catalog_entry = manifest["catalog"]
            catalog_bytes = (root / catalog_entry["path"]).read_bytes()
            self.assertEqual(catalog_entry["bytes"], len(catalog_bytes))
            self.assertEqual(catalog_entry["sha256"], bfd.sha256_hex(catalog_bytes))

            for context in manifest["presetContexts"]:
                context_block = manifest["presets"][context]
                index_entry = context_block["index"]
                self.assertEqual(
                    index_entry["path"], f"presets/{context}/index.json"
                )
                index_bytes = (root / index_entry["path"]).read_bytes()
                self.assertEqual(index_entry["sha256"], bfd.sha256_hex(index_bytes))
                for category_id, entry in context_block["categories"].items():
                    path = root / entry["path"]
                    self.assertTrue(path.is_file(), path)
                    self.assertEqual(entry["sha256"], bfd.sha256_hex(path.read_bytes()))
                    self.assertEqual(
                        entry["path"],
                        f"presets/{context}/{builder_presets.bundle_relpath(category_id)}",
                    )

            self.assertEqual(bfd.verify_dataset(root, ["late", "late-adept"]), [])

    def test_repeated_runs_are_byte_identical(self) -> None:
        first = build_files()
        second = build_files()
        self.assertEqual(first, second)
        self.assertEqual(bfd.data_version(first), bfd.data_version(second))

        with tempfile.TemporaryDirectory(prefix="builder-data-a-") as a:
            with tempfile.TemporaryDirectory(prefix="builder-data-b-") as b:
                bfd.write_dataset(a, first)
                bfd.write_dataset(b, second)
                first_paths = sorted(p.relative_to(a) for p in Path(a).rglob("*.json"))
                second_paths = sorted(p.relative_to(b) for p in Path(b).rglob("*.json"))
                self.assertEqual(first_paths, second_paths)
                for relpath in first_paths:
                    self.assertEqual(
                        (Path(a) / relpath).read_bytes(),
                        (Path(b) / relpath).read_bytes(),
                        str(relpath),
                    )

    def test_mastery_variants_are_preserved(self) -> None:
        files = build_files()
        document = json.loads(
            files["presets/late/category/spell-fire.json"].decode("utf-8")
        )
        row = next(item for item in document["talents"] if item["id"] == "T_FLAME")
        self.assertEqual(
            [variant["mastery"] for variant in row["masteryVariants"]],
            [1.0, 1.3],
        )
        self.assertEqual(row["mastery"], 1.3)
        self.assertEqual(
            document["category"]["commonMasteries"],
            [1.0, 1.3],
        )
        combat = json.loads(
            files["presets/late/category/technique-combat.json"].decode("utf-8")
        )
        self.assertNotIn("masteryVariants", combat["talents"][0])

        with self.write(files) as directory:
            self.assertEqual(
                bfd.verify_dataset(Path(directory), ["late", "late-adept"]), []
            )

    def test_verify_detects_missing_category_bundle(self) -> None:
        files = build_files()
        with self.write(files) as directory:
            missing = Path(directory) / "presets/late/category/technique-combat.json"
            missing.unlink()
            problems = bfd.verify_dataset(
                Path(directory), ["late", "late-adept"]
            )
            self.assertTrue(
                any("technique-combat.json" in problem and "missing" in problem for problem in problems),
                problems,
            )

    def test_verify_detects_orphan_category_bundle(self) -> None:
        files = build_files()
        with self.write(files) as directory:
            orphan = Path(directory) / "presets/late/category/arcane-extra.json"
            orphan.write_bytes(bfd.canonical_json({"schema": 1}))
            problems = bfd.verify_dataset(
                Path(directory), ["late", "late-adept"]
            )
            self.assertTrue(
                any(
                    "presets/late/category/arcane-extra.json" in problem
                    and "orphan" in problem
                    for problem in problems
                ),
                problems,
            )

    def test_verify_detects_size_and_sha_mismatch(self) -> None:
        files = build_files()
        with self.write(files) as directory:
            root = Path(directory)
            manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
            manifest["catalog"]["bytes"] += 1
            manifest["catalog"]["sha256"] = "0" * 64
            (root / "manifest.json").write_bytes(bfd.canonical_json(manifest))
            problems = bfd.verify_dataset(root, ["late", "late-adept"])
            self.assertTrue(any("size mismatch" in problem for problem in problems), problems)
            self.assertTrue(any("sha256 mismatch" in problem for problem in problems), problems)

    def test_verify_detects_engine_mismatch(self) -> None:
        files = build_files()
        with self.write(files) as directory:
            root = Path(directory)
            index_path = root / "presets/late/index.json"
            index = json.loads(index_path.read_text(encoding="utf-8"))
            index["engine"]["version"] = "9.9.9"
            index_path.write_bytes(bfd.canonical_json(index))
            problems = bfd.verify_dataset(root, ["late", "late-adept"])
            self.assertTrue(
                any(
                    "presets/late/index.json" in problem
                    and "engine identity" in problem
                    for problem in problems
                ),
                problems,
            )

    def test_verify_requires_requested_context_coverage(self) -> None:
        files = build_files()
        with self.write(files) as directory:
            problems = bfd.verify_dataset(Path(directory), ["late", "early"])
            self.assertTrue(
                any(
                    "early" in problem and "requested context" in problem
                    for problem in problems
                ),
                problems,
            )

    def test_verify_detects_missing_manifest(self) -> None:
        with tempfile.TemporaryDirectory(prefix="builder-data-empty-") as directory:
            problems = bfd.verify_dataset(Path(directory), ["late"])
            self.assertTrue(any("manifest.json" in problem for problem in problems), problems)

    def test_verify_detects_missing_mastery_variants(self) -> None:
        files = build_files()
        with self.write(files) as directory:
            root = Path(directory)
            category_path = root / "presets/late/category/spell-fire.json"
            document = json.loads(category_path.read_text(encoding="utf-8"))
            for talent in document["talents"]:
                talent.pop("masteryVariants", None)
            category_path.write_bytes(bfd.canonical_json(document))
            problems = bfd.verify_dataset(root, ["late", "late-adept"])
            self.assertTrue(
                any("missing masteryVariants" in problem for problem in problems),
                problems,
            )

    def test_description_error_gate_allows_only_unknown_talent_warnings(self) -> None:
        files = build_files()
        self.assertEqual(bfd.description_error_problems(files), [])

        path = "presets/late/category/spell-fire.json"
        document = json.loads(files[path].decode("utf-8"))
        document["talents"][0]["warnings"] = ["unknown talent: T_INTERNAL"]
        files[path] = bfd.canonical_json(document)
        self.assertEqual(bfd.description_error_problems(files), [])

        document["talents"][0]["description"] = "<p>Error while processing.</p>"
        files[path] = bfd.canonical_json(document)
        problems = bfd.description_error_problems(files)
        self.assertTrue(any("Error while processing" in item for item in problems), problems)

        document["talents"][0]["description"] = "<p>ok</p>"
        document["talents"][0]["warnings"] = ["attempt to index a nil value"]
        files[path] = bfd.canonical_json(document)
        problems = bfd.description_error_problems(files)
        self.assertTrue(any("warning: attempt to index" in item for item in problems), problems)

    def test_verify_detects_render_error_description(self) -> None:
        files = build_files()
        path = "presets/late/category/spell-fire.json"
        document = json.loads(files[path].decode("utf-8"))
        document["talents"][0]["description"] = "<p>Error while processing.</p>"
        files[path] = bfd.canonical_json(document)
        with self.write(files) as directory:
            problems = bfd.verify_dataset(Path(directory), ["late", "late-adept"])
        self.assertTrue(
            any("Error while processing" in problem for problem in problems), problems
        )

    def test_verify_cli_exit_codes(self) -> None:
        files = build_files()
        with self.write(files) as directory:
            stdout = io.StringIO()
            stderr = io.StringIO()
            with redirect_stdout(stdout), redirect_stderr(stderr):
                code = bfd.main(
                    ["--verify", "--out-dir", directory, "--contexts", "late,late-adept"]
                )
            self.assertEqual(code, 0, stderr.getvalue())

            (Path(directory) / "presets/late/index.json").unlink()
            stdout = io.StringIO()
            stderr = io.StringIO()
            with redirect_stdout(stdout), redirect_stderr(stderr):
                code = bfd.main(
                    ["--verify", "--out-dir", directory, "--contexts", "late,late-adept"]
                )
            self.assertEqual(code, 1)
            self.assertIn("FAIL:", stderr.getvalue())


class CanonicalizeDescriptionTest(unittest.TestCase):
    def test_effect_duration_list_is_sorted(self) -> None:
        html = (
            "<p>Physical effect durations -8 turns</p>"
            "<p>Mental effect durations -8 turns</p>"
            "<p>Magical effect durations -8 turns</p>"
        )
        self.assertEqual(
            bfd.canonicalize_description(html),
            "<p>Magical effect durations -8 turns</p>"
            "<p>Mental effect durations -8 turns</p>"
            "<p>Physical effect durations -8 turns</p>",
        )

    def test_bullet_list_is_sorted_but_prose_is_kept(self) -> None:
        html = (
            "<p>This talent is required for the following tinkers:</p>"
            "<p>* Saw Projector</p>"
            "<p>* Grounding Strap</p>"
            "<p>* Air Recycler</p>"
        )
        self.assertEqual(
            bfd.canonicalize_description(html),
            "<p>This talent is required for the following tinkers:</p>"
            "<p>* Air Recycler</p>"
            "<p>* Grounding Strap</p>"
            "<p>* Saw Projector</p>",
        )

    def test_item_name_description_pairs_are_sorted(self) -> None:
        html = (
            "<p>With some advanced preparation, you learn to create tools:</p>"
            "<p></p>"
            "<p>Saw Projector:</p>"
            "<p>Fire a saw.</p>"
            "<p></p>"
            "<p>Air Recycler:</p>"
            "<p>Breathe.</p>"
            "<p></p>"
        )
        self.assertEqual(
            bfd.canonicalize_description(html),
            "<p>With some advanced preparation, you learn to create tools:</p>"
            "<p></p>"
            "<p>Air Recycler:</p>"
            "<p>Breathe.</p>"
            "<p></p>"
            "<p>Saw Projector:</p>"
            "<p>Fire a saw.</p>"
            "<p></p>",
        )

    def test_item_pairs_with_parenthetical_titles_are_sorted(self) -> None:
        html = (
            "<p>You become a master of your craft:</p>"
            "<p></p>"
            "<p>Smokescreen (Smokescreen Mastery)</p>"
            "<p>Your smoke silences.</p>"
            "<p></p>"
            "<p>Hidden Blades (Assassinate)</p>"
            "<p>Your blades bleed.</p>"
            "<p></p>"
        )
        self.assertEqual(
            bfd.canonicalize_description(html),
            "<p>You become a master of your craft:</p>"
            "<p></p>"
            "<p>Hidden Blades (Assassinate)</p>"
            "<p>Your blades bleed.</p>"
            "<p></p>"
            "<p>Smokescreen (Smokescreen Mastery)</p>"
            "<p>Your smoke silences.</p>"
            "<p></p>",
        )

    def test_parallel_critical_rules_are_sorted(self) -> None:
        html = (
            "<p>All steamtech criticals reduce the remaining cooldown of a random "
            "steamtech talent by 1.\t\t</p>"
            "<p>All mind criticals reduce the remaining cooldown of a random wild "
            "gift/psionic/afflicted talent by 2.</p>"
            "<p>All physical criticals reduce the remaining cooldown of a random "
            "technique or cunning talent by 2.</p>"
            "<p>All spell criticals reduce the remaining cooldown of a random "
            "spell/corruption/celestial/chronomancy talent by 2.</p>"
            "<p>This can only happen once per turn per type.</p>"
        )
        self.assertEqual(
            bfd.canonicalize_description(html),
            "<p>All mind criticals reduce the remaining cooldown of a random wild "
            "gift/psionic/afflicted talent by 2.</p>"
            "<p>All physical criticals reduce the remaining cooldown of a random "
            "technique or cunning talent by 2.</p>"
            "<p>All spell criticals reduce the remaining cooldown of a random "
            "spell/corruption/celestial/chronomancy talent by 2.</p>"
            "<p>All steamtech criticals reduce the remaining cooldown of a random "
            "steamtech talent by 1.</p>"
            "<p>This can only happen once per turn per type.</p>",
        )

    def test_allowed_spells_are_sorted(self) -> None:
        html = "<p>Allowed spells: Lightning, Flame, Earthen Missiles</p>"
        self.assertEqual(
            bfd.canonicalize_description(html),
            "<p>Allowed spells: Earthen Missiles, Flame, Lightning</p>",
        )

    def test_uses_stats_are_sorted(self) -> None:
        html = "<p>Uses Stats: 70% Dex, 50% Str</p>"
        self.assertEqual(
            bfd.canonicalize_description(html),
            "<p>Uses Stats: 50% Str, 70% Dex</p>",
        )

    def test_gameplay_ordered_prose_is_not_sorted(self) -> None:
        html = (
            "<p>First strike the target.</p>"
            "<p>Then retreat.</p>"
            "<p>Finally rest.</p>"
        )
        self.assertEqual(bfd.canonicalize_description(html), html)

    def test_canonicalization_is_idempotent(self) -> None:
        html = (
            "<p>Intro:</p>"
            "<p></p>"
            "<p>Zeta:</p>"
            "<p>Last effect.</p>"
            "<p></p>"
            "<p>Alpha:</p>"
            "<p>First effect.</p>"
            "<p></p>"
            "<p>Uses Stats: 70% Dex, 50% Str</p>"
            "<p>Allowed spells: Lightning, Flame</p>"
            "<p>* Zeta</p>"
            "<p>* Alpha</p>"
            "<p>Physical effect durations -8 turns</p>"
            "<p>Mental effect durations -8 turns</p>"
        )
        once = bfd.canonicalize_description(html)
        self.assertEqual(bfd.canonicalize_description(once), once)
        self.assertNotEqual(once, html)


if __name__ == "__main__":
    unittest.main()
