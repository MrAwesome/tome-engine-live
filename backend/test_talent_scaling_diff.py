"""Tests for the fingerprint-based talent-scaling run diff tool.

Fixtures are built in temporary directories.  No engine, no network, and no
import of ``backend.server`` or engine runtime code.
"""

from __future__ import annotations

import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
TOOL_PATH = BACKEND_DIR / "tools" / "diff_talent_scaling_runs.py"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import importlib.util

_spec = importlib.util.spec_from_file_location("diff_talent_scaling_runs", TOOL_PATH)
diff_tool = importlib.util.module_from_spec(_spec)
assert _spec.loader is not None
_spec.loader.exec_module(diff_tool)


def _slot(
    talent_id: str,
    ordinal: int,
    *,
    fn: str | None = "combatTalentSpellDamage",
    args=("10", "200"),
    evidence=None,
    fragment="{{ctspd|10|200}}",
    status: str = "ok",
    template: str = "ctspd",
) -> dict:
    slot_id = f"{talent_id}:{ordinal}"
    slot = {
        "slot_id": slot_id,
        "talent_id": talent_id,
        "args": list(args),
        "evidence": evidence if evidence is not None else {"baseline": 1.0},
        "fragment": fragment,
        "status": status,
        "template": template,
        "transform": ["identity"],
        "rounding": None,
        "notes": [],
    }
    if fn is not None:
        slot["call"] = {"fn": fn, "kind": "primitive", "ordinal": ordinal}
    return slot


def _write_export(
    root: Path,
    name: str,
    slots: list[dict],
    scorecard_totals: dict | None = None,
) -> Path:
    export = root / name
    export.mkdir(parents=True)
    payload = {slot["slot_id"]: slot for slot in slots}
    (export / "slots.json").write_text(json.dumps(payload), encoding="utf-8")
    if scorecard_totals is not None:
        (export / "scorecard.json").write_text(
            json.dumps({"totals": scorecard_totals}), encoding="utf-8"
        )
    return export


class DiffTalentScalingRunsTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_identical_exports_have_zero_changes(self) -> None:
        slots = [
            _slot("T_ONE", 0),
            _slot("T_ONE", 1, fn="combatTalentWeaponDamage", args=("80", "160")),
            _slot("T_TWO", 0, fn=None, template="gtl"),
        ]
        left = _write_export(self.root, "left", slots)
        right = _write_export(self.root, "right", slots)

        result = diff_tool.diff_runs(left, right)

        self.assertEqual(
            result["counts"],
            {
                "added": 0,
                "removed": 0,
                "changed": 0,
                "unchanged": 3,
                "rotated": 0,
                "weak_matches": 1,
            },
        )
        self.assertEqual(result["details"], [])

    def test_pure_rotation_reports_rotated_not_changed(self) -> None:
        left = _write_export(
            self.root,
            "left",
            [
                _slot("T_ONE", 0),
                _slot("T_ONE", 1, fn="combatTalentWeaponDamage", args=("80", "160")),
            ],
        )
        right = _write_export(
            self.root,
            "right",
            [
                _slot("T_ONE", 5, fn="combatTalentWeaponDamage", args=("80", "160")),
                _slot("T_ONE", 6),
            ],
        )

        result = diff_tool.diff_runs(left, right)

        self.assertEqual(result["counts"]["rotated"], 2)
        self.assertEqual(result["counts"]["changed"], 0)
        self.assertEqual(result["counts"]["unchanged"], 0)
        self.assertEqual(result["details"], [])

    def test_duplicate_fingerprint_pairs_by_ordinal(self) -> None:
        def duplicate_slots(first_evidence: dict, second_evidence: dict) -> list[dict]:
            return [
                _slot("T_DUP", 0, evidence=first_evidence),
                _slot("T_DUP", 1, evidence=second_evidence),
            ]

        left = _write_export(
            self.root,
            "left",
            duplicate_slots({"baseline": 1.0}, {"baseline": 2.0}),
        )

        rotated = _write_export(
            self.root,
            "rotated",
            [
                _slot("T_DUP", 2, evidence={"baseline": 1.0}),
                _slot("T_DUP", 3, evidence={"baseline": 2.0}),
            ],
        )
        result = diff_tool.diff_runs(left, rotated)
        self.assertEqual(result["counts"]["rotated"], 2)
        self.assertEqual(result["counts"]["changed"], 0)

        reordered = _write_export(
            self.root,
            "reordered",
            duplicate_slots({"baseline": 9.0}, {"baseline": 8.0}),
        )
        result = diff_tool.diff_runs(left, reordered)
        self.assertEqual(result["counts"]["changed"], 2)
        self.assertEqual(result["counts"]["added"], 0)
        self.assertEqual(result["counts"]["removed"], 0)
        self.assertEqual(len(result["details"]), 2)

    def test_real_value_change_is_changed(self) -> None:
        left = _write_export(
            self.root,
            "left",
            [_slot("T_ONE", 0, evidence={"baseline": 1.0}, fragment="{{ctspd|10|200}}")],
        )
        right = _write_export(
            self.root,
            "right",
            [_slot("T_ONE", 0, evidence={"baseline": 2.0}, fragment="{{ctspd|10|250}}")],
        )

        result = diff_tool.diff_runs(left, right)

        self.assertEqual(result["counts"]["changed"], 1)
        self.assertEqual(result["counts"]["added"], 0)
        self.assertEqual(result["counts"]["removed"], 0)
        detail = result["details"][0]
        self.assertEqual(detail["talent_id"], "T_ONE")
        self.assertEqual(detail["left_slot_id"], "T_ONE:0")
        self.assertEqual(detail["right_slot_id"], "T_ONE:0")
        self.assertEqual(detail["status"], "changed")
        self.assertIn("fragment", detail["diff"])
        self.assertIn("evidence", detail["diff"])
        self.assertFalse(detail["weak"])

    def test_weak_fingerprint_is_labelled(self) -> None:
        left = _write_export(
            self.root,
            "left",
            [_slot("T_WEAK", 0, fn=None, template="gtl", evidence={"baseline": 1.0})],
        )
        right = _write_export(
            self.root,
            "right",
            [_slot("T_WEAK", 0, fn=None, template="gtl", evidence={"baseline": 2.0})],
        )

        result = diff_tool.diff_runs(left, right)

        self.assertEqual(result["counts"]["changed"], 1)
        self.assertEqual(result["counts"]["weak_matches"], 1)
        self.assertTrue(result["details"][0]["weak"])
        self.assertIn("weak fingerprint", result["details"][0]["reason"])

    def test_missing_slots_json_is_an_error(self) -> None:
        left = self.root / "left"
        left.mkdir()
        right = _write_export(self.root, "right", [_slot("T_ONE", 0)])

        completed = subprocess.run(
            [
                sys.executable,
                str(TOOL_PATH),
                "--left",
                str(left),
                "--right",
                str(right),
            ],
            capture_output=True,
            text=True,
            check=False,
        )

        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("slots.json", completed.stderr)
        self.assertIn(str(left), completed.stderr)

    def test_scorecard_totals_delta(self) -> None:
        slots = [_slot("T_ONE", 0)]
        left = _write_export(
            self.root,
            "left",
            slots,
            scorecard_totals={
                "ok": 1,
                "needs_manual": 2,
                "unsupported": 0,
                "sampled": 3,
                "page_match": 4,
            },
        )
        right = _write_export(
            self.root,
            "right",
            slots,
            scorecard_totals={
                "ok": 4,
                "needs_manual": 2,
                "unsupported": 1,
                "sampled": 2,
                "page_match": 6,
            },
        )

        result = diff_tool.diff_runs(left, right)

        self.assertTrue(result["scorecard"]["available"])
        metrics = result["scorecard"]["metrics"]
        self.assertEqual(metrics["complete"]["delta"], 3)
        self.assertEqual(metrics["needs_manual"]["delta"], 0)
        self.assertEqual(metrics["unsupported"]["delta"], 1)
        self.assertEqual(metrics["sampled"]["delta"], -1)
        self.assertEqual(metrics["page_match"]["delta"], 2)

    def test_cli_writes_markdown_and_json(self) -> None:
        slots = [_slot("T_ONE", 0)]
        left = _write_export(self.root, "left", slots)
        right = _write_export(self.root, "right", slots)
        out = self.root / "out" / "rotation.md"

        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            code = diff_tool.main(
                ["--left", str(left), "--right", str(right), "--out", str(out)]
            )

        self.assertEqual(code, 0)
        self.assertTrue(out.is_file())
        json_path = out.with_suffix(".json")
        self.assertTrue(json_path.is_file())
        payload = json.loads(json_path.read_text(encoding="utf-8"))
        self.assertEqual(payload["counts"]["changed"], 0)
        self.assertEqual(payload["outputs"]["markdown"], str(out))


if __name__ == "__main__":
    unittest.main()
