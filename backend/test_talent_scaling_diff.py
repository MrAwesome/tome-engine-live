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
    source: str | None = None,
    line: int | None = None,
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
        call = {"fn": fn, "kind": "primitive", "ordinal": ordinal}
        if source is not None:
            call["source"] = source
        if line is not None:
            call["line"] = line
        slot["call"] = call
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

    def test_overlapping_duplicate_rotation_pairs_by_content(self) -> None:
        # Three same-call/same-args duplicates that rotate across an overlap:
        # left :1/:2/:3 -> right :2/:3/:4.  Content must win over ordinal, so
        # every pair is a rotation rather than three value changes.
        def duplicates(ordinals: list[int], values: str) -> list[dict]:
            return [_slot("T_OVERLAP", ordinal, evidence={"baseline": value})
                    for ordinal, value in zip(ordinals, values)]

        left = _write_export(self.root, "left", duplicates([1, 2, 3], "abc"))
        right = _write_export(self.root, "right", duplicates([2, 3, 4], "abc"))

        result = diff_tool.diff_runs(left, right)

        self.assertEqual(result["counts"]["rotated"], 3)
        self.assertEqual(result["counts"]["changed"], 0)
        self.assertEqual(result["counts"]["unchanged"], 0)
        self.assertEqual(result["counts"]["added"], 0)
        self.assertEqual(result["counts"]["removed"], 0)
        self.assertEqual(result["details"], [])

    def test_overlapping_duplicate_rotation_with_one_content_change(self) -> None:
        # Same overlap, but the middle duplicate changed content.  The two
        # unchanged duplicates still rotate by content; only :2 -> :3 is a
        # value change.
        left = _write_export(
            self.root,
            "left",
            [
                _slot("T_MIXED", 1, evidence={"baseline": "a"}),
                _slot("T_MIXED", 2, evidence={"baseline": "b"}),
                _slot("T_MIXED", 3, evidence={"baseline": "c"}),
            ],
        )
        right = _write_export(
            self.root,
            "right",
            [
                _slot("T_MIXED", 2, evidence={"baseline": "a"}),
                _slot("T_MIXED", 3, evidence={"baseline": "b2"}),
                _slot("T_MIXED", 4, evidence={"baseline": "c"}),
            ],
        )

        result = diff_tool.diff_runs(left, right)

        self.assertEqual(result["counts"]["rotated"], 2)
        self.assertEqual(result["counts"]["changed"], 1)
        self.assertEqual(result["counts"]["added"], 0)
        self.assertEqual(result["counts"]["removed"], 0)
        self.assertEqual(len(result["details"]), 1)
        detail = result["details"][0]
        self.assertEqual(detail["left_slot_id"], "T_MIXED:2")
        self.assertEqual(detail["right_slot_id"], "T_MIXED:3")
        self.assertIn("evidence", detail["changed_fields"])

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

    def test_weak_slots_pair_by_ordinal_not_bucket_order(self) -> None:
        left = _write_export(
            self.root,
            "left",
            [
                _slot("T_WEAK", 0, fn=None, args=(), template="gtl",
                      evidence={"baseline": 1}),
                _slot("T_WEAK", 1, fn=None, args=(), template="gtl",
                      evidence={"baseline": 2}),
                _slot("T_WEAK", 2, fn=None, args=(), template="gtl",
                      evidence={"baseline": 3}),
            ],
        )
        right = _write_export(
            self.root,
            "right",
            [
                _slot("T_WEAK", 0, fn=None, args=(), template="gtl",
                      evidence={"baseline": 1}),
                _slot("T_WEAK", 2, fn=None, args=(), template="gtl",
                      evidence={"baseline": 3}),
                _slot("T_WEAK", 3, fn=None, args=(), template="gtl",
                      evidence={"baseline": 99}),
            ],
        )

        result = diff_tool.diff_runs(left, right)

        self.assertEqual(result["counts"]["changed"], 0)
        self.assertEqual(result["counts"]["unchanged"], 2)
        self.assertEqual(result["counts"]["removed"], 1)
        self.assertEqual(result["counts"]["added"], 1)
        removed = [row for row in result["details"] if row["status"] == "removed"]
        added = [row for row in result["details"] if row["status"] == "added"]
        self.assertEqual(removed[0]["left_slot_id"], "T_WEAK:1")
        self.assertIsNone(removed[0]["right_slot_id"])
        self.assertEqual(added[0]["right_slot_id"], "T_WEAK:3")
        self.assertIsNone(added[0]["left_slot_id"])

    def test_weak_status_upgrade_at_same_ordinal_is_changed(self) -> None:
        left = _write_export(
            self.root,
            "left",
            [_slot("T_UP", 0, fn=None, args=(), template="gtl",
                   status="no_annotation", fragment="")],
        )
        right = _write_export(
            self.root,
            "right",
            [_slot("T_UP", 0, fn=None, args=(), template="gtl",
                   status="ok", fragment="")],
        )

        result = diff_tool.diff_runs(left, right)

        self.assertEqual(result["counts"]["changed"], 1)
        self.assertEqual(result["counts"]["added"], 0)
        self.assertEqual(result["counts"]["removed"], 0)
        detail = result["details"][0]
        self.assertTrue(detail["weak"])
        self.assertIn("status", detail["changed_fields"])
        self.assertEqual(detail["left_status"], "no_annotation")
        self.assertEqual(detail["right_status"], "ok")

    def test_args_only_upgrade_is_changed_not_add_remove(self) -> None:
        left = _write_export(
            self.root,
            "left",
            [
                _slot("T_AMBUSCADE", 1, fn="combatLimit", args=("<x>", "100"),
                      status="needs_manual", fragment=""),
            ],
        )
        right = _write_export(
            self.root,
            "right",
            [
                _slot("T_AMBUSCADE", 1, fn="combatLimit", args=("Cun", "100"),
                      status="ok", fragment="{{ctl|Cun|100}}"),
            ],
        )

        result = diff_tool.diff_runs(left, right)

        self.assertEqual(result["counts"]["changed"], 1)
        self.assertEqual(result["counts"]["added"], 0)
        self.assertEqual(result["counts"]["removed"], 0)
        detail = result["details"][0]
        self.assertFalse(detail["weak"])
        self.assertIn("args", detail["changed_fields"])
        self.assertIn("status", detail["changed_fields"])
        self.assertEqual(detail["diff"]["args"]["left"], ["<x>", "100"])
        self.assertEqual(detail["diff"]["args"]["right"], ["Cun", "100"])

    def test_missing_source_and_line_does_not_split_slots(self) -> None:
        left = _write_export(
            self.root,
            "left",
            [_slot("T_CALL", 0, fn="combatTalentScale", args=("1", "3"))],
        )
        right = _write_export(
            self.root,
            "right",
            [
                _slot(
                    "T_CALL",
                    0,
                    fn="combatTalentScale",
                    args=("1", "3"),
                    source="@1.7.6/data/talents/test.lua",
                    line=42,
                )
            ],
        )

        result = diff_tool.diff_runs(left, right)

        self.assertEqual(result["counts"]["changed"], 0)
        self.assertEqual(result["counts"]["added"], 0)
        self.assertEqual(result["counts"]["removed"], 0)
        self.assertEqual(result["counts"]["unchanged"], 1)

    def test_added_and_removed_rows_have_null_slot_ids(self) -> None:
        left = _write_export(self.root, "left", [_slot("T_LEFT", 0)])
        right = _write_export(self.root, "right", [_slot("T_RIGHT", 0)])

        result = diff_tool.diff_runs(left, right)

        self.assertEqual(result["counts"]["added"], 1)
        self.assertEqual(result["counts"]["removed"], 1)
        by_status = {row["status"]: row for row in result["details"]}
        self.assertIsNone(by_status["removed"]["right_slot_id"])
        self.assertEqual(by_status["removed"]["left_slot_id"], "T_LEFT:0")
        self.assertIsNone(by_status["added"]["left_slot_id"])
        self.assertEqual(by_status["added"]["right_slot_id"], "T_RIGHT:0")

    def test_non_finite_values_serialize_as_strict_json(self) -> None:
        self.assertEqual(diff_tool._canonical(float("inf")), "inf")
        self.assertEqual(diff_tool._canonical(float("-inf")), "-inf")
        self.assertEqual(diff_tool._canonical(float("nan")), "nan")
        slots = [
            _slot(
                "T_INF",
                0,
                evidence={"baseline": float("inf"), "low": float("-inf")},
            )
        ]
        left = _write_export(self.root, "left", slots)
        right = _write_export(self.root, "right", slots)

        result = diff_tool.diff_runs(left, right)

        text = json.dumps(result, allow_nan=False)
        self.assertNotIn("Infinity", text)
        self.assertEqual(result["counts"]["unchanged"], 1)

    def test_output_is_byte_stable(self) -> None:
        slots = [
            _slot("T_ONE", 0),
            _slot("T_ONE", 1, fn=None, args=(), template="gtl"),
        ]
        left = _write_export(self.root, "left", slots)
        right = _write_export(self.root, "right", slots)
        out = self.root / "out" / "rotation.md"

        with contextlib.redirect_stdout(io.StringIO()):
            diff_tool.main(["--left", str(left), "--right", str(right),
                            "--out", str(out)])
        md_path = out
        json_path = out.with_suffix(".json")
        first_md = md_path.read_bytes()
        first_json = json_path.read_bytes()

        with contextlib.redirect_stdout(io.StringIO()):
            diff_tool.main(["--left", str(left), "--right", str(right),
                            "--out", str(out)])

        self.assertEqual(md_path.read_bytes(), first_md)
        self.assertEqual(json_path.read_bytes(), first_json)
        parsed = json.loads(
            first_json.decode("utf-8"),
            parse_constant=lambda value: (_ for _ in ()).throw(
                ValueError(f"non-finite JSON constant: {value}")
            ),
        )
        self.assertEqual(parsed["counts"]["changed"], 0)

    def test_duplicate_call_site_pairs_by_ordinal_before_args(self) -> None:
        # Mirrors the real T_RIME_WRAITH shape: the weak :1 slot was upgraded
        # to the same call/args as the existing :3 slot.  :1 must pair with :1
        # and :3 with :3; :3 must never pair across to :1.
        left = _write_export(
            self.root,
            "left",
            [
                _slot(
                    "T_RIME_WRAITH",
                    1,
                    fn=None,
                    args=(),
                    template=None,
                    fragment=None,
                    status="no_annotation",
                    evidence={"baseline": 16, "effective-1": 10},
                ),
                _slot(
                    "T_RIME_WRAITH",
                    3,
                    fn="combatTalentScale",
                    args=("5", "15"),
                    template="cts",
                    fragment="{{cts|5|15}}",
                    evidence={"baseline": 8, "effective-1": 5},
                ),
            ],
        )
        right = _write_export(
            self.root,
            "right",
            [
                _slot(
                    "T_RIME_WRAITH",
                    1,
                    fn="combatTalentScale",
                    args=("5", "15"),
                    template="cts",
                    fragment="({{cts|5|15}} * 2)",
                    evidence={"baseline": 16, "effective-1": 10},
                ),
                _slot(
                    "T_RIME_WRAITH",
                    3,
                    fn="combatTalentScale",
                    args=("5", "15"),
                    template="cts",
                    fragment="{{cts|5|15}}",
                    evidence={"baseline": 8, "effective-1": 5},
                ),
            ],
        )

        result = diff_tool.diff_runs(left, right)

        self.assertEqual(result["counts"]["added"], 0)
        self.assertEqual(result["counts"]["removed"], 0)
        self.assertEqual(result["counts"]["changed"], 1)
        self.assertEqual(result["counts"]["rotated"], 0)
        self.assertEqual(result["counts"]["unchanged"], 1)
        self.assertEqual(len(result["details"]), 1)
        detail = result["details"][0]
        self.assertEqual(detail["left_slot_id"], "T_RIME_WRAITH:1")
        self.assertEqual(detail["right_slot_id"], "T_RIME_WRAITH:1")
        self.assertNotIn(
            ("T_RIME_WRAITH:3", "T_RIME_WRAITH:1"),
            [
                (row["left_slot_id"], row["right_slot_id"])
                for row in result["details"]
            ],
        )

    def test_call_args_only_drives_pairing_and_diff(self) -> None:
        def call_args_only(ordinal: int, args: list[str], evidence: dict) -> dict:
            slot = _slot(
                "T_CALLARGS",
                ordinal,
                fn="combatTalentScale",
                args=(),
                template="cts",
                evidence=evidence,
            )
            slot.pop("args")
            slot["call"]["args"] = args
            return slot

        left = _write_export(
            self.root,
            "left",
            [call_args_only(0, ["1", "3"], {"baseline": 1.0})],
        )
        right = _write_export(
            self.root,
            "right",
            [call_args_only(0, ["1", "5"], {"baseline": 1.0})],
        )

        result = diff_tool.diff_runs(left, right)

        self.assertEqual(result["counts"]["changed"], 1)
        self.assertEqual(result["counts"]["added"], 0)
        self.assertEqual(result["counts"]["removed"], 0)
        detail = result["details"][0]
        self.assertIn("args", detail["changed_fields"])
        self.assertEqual(detail["diff"]["args"]["left"], ["1", "3"])
        self.assertEqual(detail["diff"]["args"]["right"], ["1", "5"])

        # Identical call-nested args still pair as unchanged.
        same = _write_export(
            self.root,
            "same",
            [call_args_only(0, ["1", "3"], {"baseline": 1.0})],
        )
        result = diff_tool.diff_runs(left, same)
        self.assertEqual(result["counts"]["unchanged"], 1)
        self.assertEqual(result["counts"]["changed"], 0)

    def test_scorecard_missing_reports_unavailable(self) -> None:
        slots = [_slot("T_ONE", 0)]
        left = _write_export(self.root, "left", slots)
        right = _write_export(
            self.root,
            "right",
            slots,
            scorecard_totals={"ok": 1, "needs_manual": 0, "unsupported": 0,
                              "sampled": 0, "page_match": 0},
        )

        result = diff_tool.diff_runs(left, right)

        self.assertEqual(result["scorecard"], {"available": False, "metrics": {}})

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
