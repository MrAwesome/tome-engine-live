"""Tests for the Phase 0 talent scaling extractor.

The pure Python tests below do not need the engine or the HTTP server.  The Lua
spec runs under plain LuaJIT.  Set ``TOME_ENGINE_TESTS=1`` to run the small
engine-backed smoke extraction.
"""

from __future__ import annotations

import contextlib
import io
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

BACKEND_DIR = Path(__file__).resolve().parent
REPO_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from talent_scaling import cli, conditions, export, expr, pagegen, probe, record, scorecard, validate, wiki, xexpr  # noqa: E402

LUAJIT = os.environ.get("LUAJIT") or shutil.which("luajit")
SPEC = BACKEND_DIR / "talent_scaling/lua/tests/trace_spec.lua"
PROBE_LUA = BACKEND_DIR / "talent_scaling/lua/probe.lua"
ADJUDICATION = BACKEND_DIR / "fixtures/scaling/phase0/adjudication.json"


def _call(fn: str, ordinal: int, result: float) -> dict:
    return {"fn": fn, "ordinal": ordinal, "result": result, "args": [], "argc": 0}


def _call_with_args(fn: str, ordinal: int, result: float, args, caller=None) -> dict:
    call = {**_call(fn, ordinal, result), "args": list(args), "argc": len(args)}
    if caller is not None:
        call["caller"] = caller
    return call


def _observation(fn: str, ordinal: int, result, depth: int = 1, parent=None) -> dict:
    return {
        "fn": fn,
        "ordinal": ordinal,
        "result": result,
        "args": [],
        "argc": 0,
        "depth": depth,
        "parent": parent,
    }


def _span(token: str, unique: bool = True) -> dict:
    return {"kind": "numeric", "unique": unique, "token": token, "reason": None if unique else "ambiguous_span"}


def _context(context_id: str, calls, args, tokens, unique=True, args_exact=None, fmt=None, observations=None) -> dict:
    if fmt is None:
        conversions = ["%s" if isinstance(arg, str) else "%d" for arg in args]
        fmt = "value " + " ".join(conversions) if conversions else "value"
    format_event = {
        "ordinal": 1,
        "format": fmt,
        "argc": len(args),
        "args": args,
        "spans": [_span(token, unique) for token in tokens],
        "caller": {"source": "@talent.lua", "line": 1},
    }
    if args_exact is not None:
        format_event["args_exact"] = args_exact
    return {
        "context_id": context_id,
        "record": {
            "ok": True,
            "talent": {"description": f"text {context_id}"},
            "events": {
                "calls": calls,
                "formats": [format_event],
                "observations": list(observations or []),
            },
        },
        "plain": {"ok": True, "talent": {"description": f"text {context_id}"}},
    }


def _multi_slot_context(context_id: str, calls, slot_args, slot_tokens) -> dict:
    """Build one context with several numeric format slots."""
    formats = []
    for ordinal, (arg, token) in enumerate(zip(slot_args, slot_tokens), start=1):
        formats.append(
            {
                "ordinal": ordinal,
                "format": "%d",
                "argc": 1,
                "args": [arg],
                "spans": [_span(token)],
                "caller": {"source": "@talent.lua", "line": 1},
            }
        )
    return {
        "context_id": context_id,
        "record": {
            "ok": True,
            "talent": {"description": f"text {context_id}"},
            "events": {"calls": calls, "formats": formats, "observations": []},
        },
        "plain": {"ok": True, "talent": {"description": f"text {context_id}"}},
    }


class TransformTests(unittest.TestCase):
    def test_identity_and_multiples(self):
        self.assertEqual(record.infer_transform(3.0, 3.0), ["ceil", "floor", "identity", "round"])
        self.assertEqual(record.infer_transform(1.25, 125.0), ["mul100"])
        self.assertEqual(record.infer_transform(12.5, 1.25), ["div10"])

    def test_rounding_only(self):
        self.assertEqual(record.infer_transform(3.6, 3.0), ["floor"])
        self.assertEqual(record.infer_transform(3.1, 4.0), ["ceil"])

    def test_negative(self):
        self.assertIn("neg", record.infer_transform(5.0, -5.0))

    def test_non_numbers(self):
        self.assertEqual(record.infer_transform("x", 1.0), [])

    def test_scale_names_round_trip(self):
        self.assertEqual(record.scale_transform_name(1 / 12), "scale:1/12")
        self.assertEqual(record.scale_transform_name(1.5), "scale:3/2")
        self.assertEqual(record.scale_transform_name(30.0), "scale:30")
        self.assertAlmostEqual(record.apply_transform("scale:1/12", 195.36), 16.28)
        self.assertEqual(record.scale_factor("identity"), None)
        self.assertEqual(record.scale_factor("scale:bogus"), None)

    def test_offset_names_round_trip(self):
        self.assertEqual(record.offset_transform_name(8.0), "offset:8")
        self.assertEqual(record.offset_transform_name(-2.0), "offset:-2")
        self.assertEqual(record.offset_transform_name(0.5), "offset:1/2")
        self.assertAlmostEqual(record.apply_transform("offset:8", 3.0), 11.0)
        self.assertAlmostEqual(record.apply_transform("offset:-2", 3.0), 1.0)
        self.assertAlmostEqual(record.apply_transform("offset:1/2", 3.0), 3.5)
        self.assertEqual(record.offset_value("offset:bogus"), None)
        self.assertEqual(record.offset_value("identity"), None)


class SlotCorrelationTests(unittest.TestCase):
    def test_correlated_identity_across_contexts(self):
        contexts = [
            _context("a", [_call("combatTalentScale", 1, 5.3)], [5.3], ["5"]),
            _context("b", [_call("combatTalentScale", 1, 8.7)], [8.7], ["8"]),
        ]
        slots = record.classify_slots("T_X", contexts)
        self.assertEqual(len(slots), 1)
        self.assertEqual(slots[0]["status"], "correlated")
        self.assertEqual(slots[0]["call"], {"fn": "combatTalentScale", "ordinal": 1, "kind": "primitive"})
        self.assertEqual(slots[0]["transform"], ["identity"])
        self.assertEqual(slots[0]["slot_id"], "T_X:0")

    def test_ambiguous_span_is_sampled(self):
        contexts = [
            _context("a", [_call("combatTalentScale", 1, 5.0)], [5.0], ["5"], unique=False),
            _context("b", [_call("combatTalentScale", 1, 8.0)], [8.0], ["8"], unique=False),
        ]
        slots = record.classify_slots("T_X", contexts)
        self.assertEqual(slots[0]["status"], "sampled")
        self.assertEqual(slots[0]["reason_code"], "ambiguous_span")

    def test_constant_ratio_becomes_scale_transform(self):
        contexts = [
            _context("a", [_call("combatTalentScale", 1, 4.0)], [6.0], ["6"]),
            _context("b", [_call("combatTalentScale", 1, 8.0)], [12.0], ["12"]),
        ]
        slots = record.classify_slots("T_X", contexts)
        self.assertEqual(slots[0]["status"], "correlated")
        self.assertEqual(slots[0]["call"], {"fn": "combatTalentScale", "ordinal": 1, "kind": "primitive"})
        self.assertEqual(slots[0]["transform"], ["scale:3/2"])
        self.assertAlmostEqual(record.apply_transform("scale:3/2", 8.0), 12.0)

    def test_distinct_calls_sharing_a_constant_ratio_stay_unsupported(self):
        # Two different calls both land on the same constant ratio; the scale is
        # exact but the call cannot be named, so the slot stays sampled.
        contexts = [
            _context(
                "a",
                [
                    _call("combatTalentSpellDamage", 2, 246.0),
                    _call("combatTalentSpellDamage", 3, 492.0),
                ],
                [123.0],
                ["123"],
            ),
            _context(
                "b",
                [
                    _call("combatTalentSpellDamage", 2, 300.0),
                    _call("combatTalentSpellDamage", 3, 600.0),
                ],
                [150.0],
                ["150"],
            ),
        ]
        slots = record.classify_slots("T_X", contexts)
        self.assertEqual(slots[0]["status"], "sampled")
        self.assertEqual(slots[0]["reason_code"], "transform_unsupported")
        self.assertIsNone(slots[0]["call"])

    def test_duplicate_constant_ratio_collapses_to_one_scale_call(self):
        # Thunderclap calls getDamage twice at the same source line with the
        # same result; the duplicate render makes that four observations.  After
        # collapsing them the constant halving ratio has exactly one call, so it
        # becomes an explicit scale transform instead of an unnamed blocker.
        contexts = [
            _context(
                "a",
                [
                    _call("combatTalentSpellDamage", 2, 246.3334921835),
                    _call("combatTalentSpellDamage", 3, 246.3334921835),
                ],
                [123.16674609175],
                ["123"],
            ),
            _context(
                "b",
                [
                    _call("combatTalentSpellDamage", 2, 300.0),
                    _call("combatTalentSpellDamage", 3, 300.0),
                ],
                [150.0],
                ["150"],
            ),
        ]
        slots = record.classify_slots("T_X", contexts)
        self.assertEqual(slots[0]["status"], "correlated")
        self.assertEqual(slots[0]["call"], {"fn": "combatTalentSpellDamage", "ordinal": 2, "kind": "primitive"})
        self.assertEqual(slots[0]["transform"], ["scale:1/2"])

    def test_constant_offset_becomes_offset_transform(self):
        contexts = [
            _context("a", [_call("combatTalentScale", 1, 4.0)], [12.0], ["12"]),
            _context("b", [_call("combatTalentScale", 1, 8.0)], [16.0], ["16"]),
        ]
        slots = record.classify_slots("T_X", contexts)
        self.assertEqual(slots[0]["status"], "correlated")
        self.assertEqual(slots[0]["call"], {"fn": "combatTalentScale", "ordinal": 1, "kind": "primitive"})
        self.assertEqual(slots[0]["transform"], ["offset:8"])
        self.assertAlmostEqual(record.apply_transform("offset:8", 8.0), 16.0)

    def test_subfrom_accepts_exact_unanchored_reproduction(self):
        # The user decision restores subfrom on exact all-context reproduction
        # plus a source citation; no 0/100 endpoint anchor is required.
        contexts = [
            _context(
                "a",
                [_call_with_args("combatTalentScale", 1, 4.0, ["T_X", 1, 7])],
                [96.0],
                ["96"],
            ),
            _context(
                "b",
                [_call_with_args("combatTalentScale", 1, 6.0, ["T_X", 1, 7])],
                [94.0],
                ["94"],
            ),
            _context(
                "c",
                [_call_with_args("combatTalentScale", 1, 8.0, ["T_X", 1, 7])],
                [92.0],
                ["92"],
            ),
        ]
        slot = record.classify_slots("T_X", contexts)[0]
        self.assertEqual(slot["status"], "correlated")
        self.assertEqual(slot["transform"], ["subfrom:100"])

    def test_100_minus_primitive_emits_subfrom_wrapper(self):
        # ``100 - combatTalentScale(...)`` is the card's ``100 - x`` shape.  The
        # engine primitive is recorded and every context reproduces the value.
        contexts = [
            _context(
                "zero",
                [_call_with_args("combatTalentScale", 1, 0.0, ["T_X", 1, 7])],
                [100.0],
                ["100"],
            ),
            _context(
                "a",
                [_call_with_args("combatTalentScale", 1, 4.0, ["T_X", 1, 7])],
                [96.0],
                ["96"],
            ),
            _context(
                "b",
                [_call_with_args("combatTalentScale", 1, 6.0, ["T_X", 1, 7])],
                [94.0],
                ["94"],
            ),
            _context(
                "c",
                [_call_with_args("combatTalentScale", 1, 8.0, ["T_X", 1, 7])],
                [92.0],
                ["92"],
            ),
        ]
        slot = record.classify_slots("T_X", contexts)[0]
        self.assertEqual(slot["status"], "correlated")
        self.assertEqual(slot["call"]["fn"], "combatTalentScale")
        self.assertEqual(slot["transform"], ["subfrom:100"])
        rendered = wiki.render_slot("T_X", slot)
        self.assertEqual(rendered["status"], "ok")
        self.assertEqual(rendered["fragment"], "100 - {{cts|1|7}}")

    def test_scaled_100_minus_primitive_keeps_operation_order(self):
        # ``100 - 2 * combatTalentScale(...)``.  The scale runs inside the
        # subtraction, so the transform chain is scale then subfrom.
        contexts = [
            _context(
                "zero",
                [_call_with_args("combatTalentScale", 1, 0.0, ["T_X", 1, 7])],
                [100.0],
                ["100"],
            ),
            _context(
                "a",
                [_call_with_args("combatTalentScale", 1, 4.0, ["T_X", 1, 7])],
                [92.0],
                ["92"],
            ),
            _context(
                "b",
                [_call_with_args("combatTalentScale", 1, 6.0, ["T_X", 1, 7])],
                [88.0],
                ["88"],
            ),
            _context(
                "c",
                [_call_with_args("combatTalentScale", 1, 8.0, ["T_X", 1, 7])],
                [84.0],
                ["84"],
            ),
        ]
        slot = record.classify_slots("T_X", contexts)[0]
        self.assertEqual(slot["status"], "correlated")
        self.assertEqual(slot["transform"], ["scale:2", "subfrom:100"])
        self.assertAlmostEqual(record.apply_chain(slot["transform"], 6.0), 88.0)
        rendered = wiki.render_slot("T_X", slot)
        self.assertEqual(rendered["status"], "ok")
        self.assertEqual(rendered["fragment"], "100 - ({{cts|1|7}} * 2)")

    def test_wrong_operation_order_does_not_fit(self):
        # ``2 * (100 - call)`` is not ``100 - 2 * call``.  No allowlisted chain
        # reproduces every context, so the slot stays sampled.
        contexts = [
            _context(
                "zero",
                [_call_with_args("combatTalentScale", 1, 0.0, ["T_X", 1, 7])],
                [200.0],
                ["200"],
            ),
            _context(
                "a",
                [_call_with_args("combatTalentScale", 1, 4.0, ["T_X", 1, 7])],
                [192.0],
                ["192"],
            ),
            _context(
                "b",
                [_call_with_args("combatTalentScale", 1, 6.0, ["T_X", 1, 7])],
                [188.0],
                ["188"],
            ),
            _context(
                "c",
                [_call_with_args("combatTalentScale", 1, 8.0, ["T_X", 1, 7])],
                [184.0],
                ["184"],
            ),
        ]
        slot = record.classify_slots("T_X", contexts)[0]
        self.assertEqual(slot["status"], "sampled")
        self.assertEqual(slot["reason_code"], "no_transform_fit")
        self.assertIsNone(slot["transform"])

    def test_clamp_without_crossed_endpoint_stays_sampled(self):
        # ``min(100, 2 * call)`` never reaches 100 on this grid.  The data does
        # not show the bound crossing, so no ``clampmin`` transform may be
        # invented; the two-point scale would only fit the sampled values.
        contexts = [
            _context(
                "a",
                [_call_with_args("combatTalentScale", 1, 4.0, ["T_X", 1, 7])],
                [9.0],
                ["9"],
            ),
            _context(
                "b",
                [_call_with_args("combatTalentScale", 1, 6.0, ["T_X", 1, 7])],
                [13.0],
                ["13"],
            ),
            _context(
                "c",
                [_call_with_args("combatTalentScale", 1, 8.0, ["T_X", 1, 7])],
                [17.0],
                ["17"],
            ),
        ]
        slot = record.classify_slots("T_X", contexts)[0]
        # No observed bound is crossed, and the ratios are not constant, so no
        # allowlisted chain reproduces the values.
        self.assertEqual(slot["status"], "sampled")
        self.assertEqual(slot["reason_code"], "no_transform_fit")
        self.assertNotIn(
            record.CLAMPMIN_TRANSFORM_PREFIX,
            " ".join(slot.get("transform") or []),
        )
        self.assertNotIn(
            record.CLAMPMAX_TRANSFORM_PREFIX,
            " ".join(slot.get("transform") or []),
        )

    def test_clamp_with_crossed_endpoint_emits_min(self):
        # The body crosses 10, so the bound is observed and the clamp is safe.
        contexts = [
            _context(
                "a",
                [_call_with_args("combatTalentScale", 1, 4.0, ["T_X", 1, 7])],
                [4.0],
                ["4"],
            ),
            _context(
                "b",
                [_call_with_args("combatTalentScale", 1, 6.0, ["T_X", 1, 7])],
                [6.0],
                ["6"],
            ),
            _context(
                "c",
                [_call_with_args("combatTalentScale", 1, 12.0, ["T_X", 1, 7])],
                [10.0],
                ["10"],
            ),
        ]
        slot = record.classify_slots("T_X", contexts)[0]
        self.assertEqual(slot["status"], "correlated")
        self.assertEqual(slot["transform"], ["clampmin:10"])
        rendered = wiki.render_slot("T_X", slot)
        self.assertEqual(rendered["status"], "ok")
        self.assertEqual(rendered["fragment"], "min(10, {{cts|1|7}})")

    def test_context_dependent_offset_stays_sampled(self):
        contexts = [
            _context("a", [_call("combatTalentScale", 1, 4.0)], [12.0], ["12"]),
            _context("b", [_call("combatTalentScale", 1, 8.0)], [18.0], ["18"]),
        ]
        slots = record.classify_slots("T_X", contexts)
        self.assertEqual(slots[0]["status"], "sampled")
        self.assertNotEqual(slots[0]["transform"], ["offset:8"])

    def test_floor_after_scale_composes(self):
        # floor(result * 1.5): the scale is the inner step, rounding the outer.
        contexts = [
            _context("a", [_call("combatTalentScale", 1, 1.25)], [1.0], ["1"]),
            _context("b", [_call("combatTalentScale", 1, 2.2)], [3.0], ["3"]),
            _context("c", [_call("combatTalentScale", 1, 3.0)], [4.0], ["4"]),
        ]
        slots = record.classify_slots("T_X", contexts)
        slot = slots[0]
        self.assertEqual(slot["status"], "correlated")
        self.assertEqual(slot["call"], {"fn": "combatTalentScale", "ordinal": 1, "kind": "primitive"})
        self.assertEqual(slot["transform"], ["scale:3/2", "floor"])
        self.assertAlmostEqual(record.apply_chain(["scale:3/2", "floor"], 2.2), 3.0)

    def test_scale_after_rounding_composes(self):
        # 2 * floor(result): rounding is the inner step, the scale the outer.
        contexts = [
            _context("a", [_call("combatTalentScale", 1, 5.2)], [10.0], ["10"]),
            _context("b", [_call("combatTalentScale", 1, 8.8)], [16.0], ["16"]),
            _context("c", [_call("combatTalentScale", 1, 6.1)], [12.0], ["12"]),
        ]
        slots = record.classify_slots("T_X", contexts)
        slot = slots[0]
        self.assertEqual(slot["status"], "correlated")
        self.assertEqual(slot["transform"], ["floor", "scale:2"])
        self.assertAlmostEqual(record.apply_chain(["floor", "scale:2"], 8.8), 16.0)

    def test_composed_fit_shared_by_two_calls_stays_sampled(self):
        # Both calls support the same 2 * floor(result) chain; the display value
        # is explained twice, so the call attribution is not unique.
        contexts = [
            _context(
                "a",
                [
                    _call("combatTalentScale", 1, 4.2),
                    _call("combatTalentScale", 2, 4.8),
                ],
                [8.0],
                ["8"],
            ),
            _context(
                "b",
                [
                    _call("combatTalentScale", 1, 6.2),
                    _call("combatTalentScale", 2, 6.9),
                ],
                [12.0],
                ["12"],
            ),
        ]
        slots = record.classify_slots("T_X", contexts)
        slot = slots[0]
        self.assertEqual(slot["status"], "sampled")
        self.assertEqual(slot["reason_code"], "ambiguous_composition")
        self.assertIsNone(slot.get("call"))

    def test_distinct_calls_sharing_a_constant_offset_stay_unsupported(self):
        # Two different calls reproduce the displayed argument with the same
        # constant offset (8) in every context, even though their arguments and
        # results differ between contexts.  The offset is exact, but two call
        # sites share it, so the call cannot be named and the slot stays sampled.
        contexts = [
            _context(
                "a",
                [
                    _call("combatTalentScale", 1, 4.0),
                    _call("combatTalentWeaponDamage", 2, 4.0),
                ],
                [12.0],
                ["12"],
            ),
            _context(
                "b",
                [
                    _call("combatTalentScale", 1, 8.0),
                    _call("combatTalentWeaponDamage", 2, 8.0),
                ],
                [16.0],
                ["16"],
            ),
        ]
        slots = record.classify_slots("T_X", contexts)
        self.assertEqual(slots[0]["status"], "sampled")
        self.assertEqual(slots[0]["reason_code"], "transform_unsupported")
        self.assertIsNone(slots[0]["call"])
        self.assertIn("shared by more than one call", slots[0]["reason_detail"])

    def test_scale_wins_over_offset(self):
        contexts = [
            _context("a", [_call("combatTalentScale", 1, 4.0)], [8.0], ["8"]),
            _context("b", [_call("combatTalentScale", 1, 8.0)], [16.0], ["16"]),
        ]
        slots = record.classify_slots("T_X", contexts)
        self.assertEqual(slots[0]["status"], "correlated")
        self.assertEqual(slots[0]["transform"], ["scale:2"])

    def test_negative_offset_spelling(self):
        contexts = [
            _context("a", [_call("combatTalentScale", 1, 10.0)], [8.0], ["8"]),
            _context("b", [_call("combatTalentScale", 1, 20.0)], [18.0], ["18"]),
        ]
        slots = record.classify_slots("T_X", contexts)
        self.assertEqual(slots[0]["status"], "correlated")
        self.assertEqual(slots[0]["transform"], ["offset:-2"])
        self.assertAlmostEqual(record.apply_transform("offset:-2", 20.0), 18.0)

    def test_exact_result_recovers_floor_boundary(self):
        # JSON number formatting would round 3.9999999999999996 to 4 and make a
        # floor transform look wrong.  The recorder's exact spelling must win.
        rounded = _call("combatTalentScale", 1, 4.0)
        exact = dict(rounded, result_exact="3.9999999999999996")
        contexts = [
            _context("a", [exact], [3.0], ["3"]),
            _context("b", [_call("combatTalentScale", 1, 2.0)], [2.0], ["2"]),
        ]
        slots = record.classify_slots("T_X", contexts)
        self.assertEqual(slots[0]["status"], "correlated")
        self.assertEqual(slots[0]["call"], {"fn": "combatTalentScale", "ordinal": 1, "kind": "primitive"})
        self.assertEqual(slots[0]["transform"], ["floor"])

    def test_shifted_format_ordinal_marks_baseline_absent_slot_conditional(self):
        # A targeted ref context can render another talent's info first, moving
        # this talent's format event to the next ordinal.  Slots are identified
        # by their template and argument, so the shifted context still joins the
        # same slot instead of creating a one-context duplicate.
        def event(ordinal, fmt, args, tokens):
            return {
                "ordinal": ordinal,
                "format": fmt,
                "argc": len(args),
                "args": list(args),
                "spans": [_span(token) for token in tokens],
                "caller": {"source": "@talent.lua", "line": 1},
            }

        def context(context_id, events, calls):
            return {
                "context_id": context_id,
                "record": {
                    "ok": True,
                    "talent": {"description": context_id},
                    "events": {"calls": calls, "formats": events, "observations": []},
                },
                "plain": {"ok": True, "talent": {"description": context_id}},
            }

        contexts = [
            context("a", [event(1, "power %d", [5.0], ["5"])], [_call("combatTalentScale", 1, 5.0)]),
            context(
                "b",
                [event(1, "range %d", [4.0], ["4"]), event(2, "power %d", [8.0], ["8"])],
                [_call("combatTalentScale", 1, 8.0)],
            ),
        ]
        slots = record.classify_slots("T_X", contexts)
        power = [slot for slot in slots if slot["format"] == "power %d"]
        self.assertEqual(len(power), 1)
        self.assertEqual(power[0]["status"], "correlated")
        self.assertEqual(power[0]["format_ordinal"], 1)
        self.assertEqual(sorted(power[0]["arg_values"]), ["a", "b"])
        range_slot = [slot for slot in slots if slot["format"] == "range %d"][0]
        self.assertEqual(range_slot["status"], "sampled")
        self.assertEqual(range_slot["reason_code"], "conditional_fragment")

    def test_baseline_present_slot_missing_from_context_stays_context_variant(self):
        # The opposite case: the canonical baseline formats the span but a
        # targeted context does not.  It is a real sampled scaling gap, not a
        # baseline-absent conditional fragment.
        def event(ordinal, fmt, args, tokens):
            return {
                "ordinal": ordinal,
                "format": fmt,
                "argc": len(args),
                "args": list(args),
                "spans": [_span(token) for token in tokens],
                "caller": {"source": "@talent.lua", "line": 1},
            }

        def context(context_id, events, calls):
            return {
                "context_id": context_id,
                "record": {
                    "ok": True,
                    "talent": {"description": context_id},
                    "events": {"calls": calls, "formats": events, "observations": []},
                },
                "plain": {"ok": True, "talent": {"description": context_id}},
            }

        contexts = [
            context("a", [event(1, "power %d", [5.0], ["5"])], [_call("combatTalentScale", 1, 5.0)]),
            context("b", [event(1, "other %d", [8.0], ["8"])], [_call("combatTalentScale", 1, 8.0)]),
        ]
        slots = record.classify_slots("T_X", contexts)
        power = [slot for slot in slots if slot["format"] == "power %d"][0]
        self.assertNotEqual(power["format_ordinal"], 0)
        self.assertEqual(power["status"], "sampled")
        self.assertEqual(power["reason_code"], "context_variant")

    def test_surplus_argument_span_mismatch_is_not_ambiguous(self):
        # format_record.probe walks surplus numeric arguments when it rebuilds
        # the all-sentinel render.  tformat ignores those arguments, so the
        # reconstruction fails and every located span is downgraded.  The slot
        # is still identified by template/argument and its token still verifies
        # against format(arg, spec).
        def context(context_id, value):
            event = {
                "ordinal": 1,
                "format": "value %d",
                "argc": 2,
                "args": [value, 9999.0],
                "spans": [
                    {
                        "kind": "numeric",
                        "unique": False,
                        "reason": "span_layout_mismatch",
                        "token": str(int(value)),
                        "directive": "%d",
                        "conversion": "d",
                    },
                    {"kind": "numeric", "unique": False, "reason": "empty_span", "token": ""},
                ],
                "caller": {"source": "@talent.lua", "line": 1},
            }
            return {
                "context_id": context_id,
                "record": {
                    "ok": True,
                    "talent": {"description": context_id},
                    "events": {
                        "calls": [_call("combatTalentScale", 1, value)],
                        "formats": [event],
                        "observations": [],
                    },
                },
                "plain": {"ok": True, "talent": {"description": context_id}},
            }

        slots = record.classify_slots("T_X", [context("a", 5.2), context("b", 8.7)])
        self.assertEqual(slots[0]["status"], "correlated")
        self.assertEqual(slots[0]["call"], {"fn": "combatTalentScale", "ordinal": 1, "kind": "primitive"})
        self.assertEqual(slots[0]["transform"], ["identity"])

    def test_layout_mismatch_without_surplus_stays_ambiguous(self):
        # The same downgraded reason without a surplus argument is not explained
        # by the reconstruction quirk; the slot stays sampled.
        def context(context_id, value):
            event = {
                "ordinal": 1,
                "format": "value %d",
                "argc": 1,
                "args": [value],
                "spans": [
                    {
                        "kind": "numeric",
                        "unique": False,
                        "reason": "span_layout_mismatch",
                        "token": str(int(value)),
                        "directive": "%d",
                        "conversion": "d",
                    }
                ],
                "caller": {"source": "@talent.lua", "line": 1},
            }
            return {
                "context_id": context_id,
                "record": {
                    "ok": True,
                    "talent": {"description": context_id},
                    "events": {
                        "calls": [_call("combatTalentScale", 1, value)],
                        "formats": [event],
                        "observations": [],
                    },
                },
                "plain": {"ok": True, "talent": {"description": context_id}},
            }

        slots = record.classify_slots("T_X", [context("a", 5.0), context("b", 8.0)])
        self.assertEqual(slots[0]["status"], "sampled")
        self.assertEqual(slots[0]["reason_code"], "ambiguous_span")

    def test_approved_subunit_ratio_beats_an_inexact_measured_ratio(self):
        # Eyal's Wrath records the drain call twice: the displayed half matches
        # the first call's exact 1/2 and the second call only has an inexact
        # measured ratio.  The exact half is the explanation.
        contexts = [
            _context(
                "a",
                [
                    _call("combatTalentMindDamage", 2, 246.0),
                    _call("combatTalentMindDamage", 3, 1000.0),
                ],
                [123.0],
                ["123"],
            ),
            _context(
                "b",
                [
                    _call("combatTalentMindDamage", 2, 492.0),
                    _call("combatTalentMindDamage", 3, 2000.0),
                ],
                [246.0],
                ["246"],
            ),
        ]
        slots = record.classify_slots("T_X", contexts)
        self.assertEqual(slots[0]["status"], "correlated")
        self.assertEqual(slots[0]["call"], {"fn": "combatTalentMindDamage", "ordinal": 2, "kind": "primitive"})
        self.assertEqual(slots[0]["transform"], ["scale:1/2"])

    def test_two_exact_ratios_stay_unsupported(self):
        # A quarter is also an approved step; when two calls are both exact
        # engine ratios neither can be named.
        contexts = [
            _context(
                "a",
                [
                    _call("combatTalentMindDamage", 2, 246.0),
                    _call("combatTalentMindDamage", 3, 492.0),
                ],
                [123.0],
                ["123"],
            ),
            _context(
                "b",
                [
                    _call("combatTalentMindDamage", 2, 492.0),
                    _call("combatTalentMindDamage", 3, 984.0),
                ],
                [246.0],
                ["246"],
            ),
        ]
        slots = record.classify_slots("T_X", contexts)
        self.assertEqual(slots[0]["status"], "sampled")
        self.assertEqual(slots[0]["reason_code"], "transform_unsupported")

    def test_inexact_subunit_ratio_is_not_promoted(self):
        # A measured 0.5004 is not the engine's exact 1/2 step.
        contexts = [
            _context(
                "a",
                [
                    _call("combatTalentMindDamage", 2, 245.8),
                    _call("combatTalentMindDamage", 3, 1000.0),
                ],
                [123.0],
                ["123"],
            ),
            _context(
                "b",
                [
                    _call("combatTalentMindDamage", 2, 491.6),
                    _call("combatTalentMindDamage", 3, 2000.0),
                ],
                [246.0],
                ["246"],
            ),
        ]
        slots = record.classify_slots("T_X", contexts)
        self.assertEqual(slots[0]["status"], "sampled")
        self.assertEqual(slots[0]["reason_code"], "transform_unsupported")

    def test_first_discovery_context_is_the_format_baseline(self):
        # Unit fixtures and partial runs do not have to name their first
        # context "baseline": the canonical baseline is context_ids[0], so its
        # recorded ordinal places the slot in the description.
        def event(ordinal, value):
            return {
                "ordinal": ordinal,
                "format": "value %d",
                "argc": 1,
                "args": [value],
                "spans": [_span(str(int(value)))],
                "caller": {"source": "@talent.lua", "line": 1},
            }

        def context(context_id, ordinal, value):
            return {
                "context_id": context_id,
                "record": {
                    "ok": True,
                    "talent": {"description": context_id},
                    "events": {
                        "calls": [_call("combatTalentScale", 1, value)],
                        "formats": [event(ordinal, value)],
                        "observations": [],
                    },
                },
                "plain": {"ok": True, "talent": {"description": context_id}},
            }

        slots = record.classify_slots(
            "T_X", [context("ctx-a", 3, 5.0), context("ctx-b", 1, 8.0)]
        )
        self.assertEqual(len(slots), 1)
        self.assertEqual(slots[0]["format_ordinal"], 3)

    def test_same_template_from_a_ref_talent_keeps_its_own_slot(self):
        # A targeted ref context can render another talent's info.  Its caller
        # source/line must keep that identical template out of this talent's
        # slot even though the format string and occurrence match.
        def event(value, source, line):
            return {
                "ordinal": 1,
                "format": "value %d",
                "argc": 1,
                "args": [value],
                "spans": [_span(str(int(value)))],
                "caller": {"source": source, "line": line},
            }

        def context(context_id, value, source, line):
            return {
                "context_id": context_id,
                "record": {
                    "ok": True,
                    "talent": {"description": context_id},
                    "events": {
                        "calls": [],
                        "formats": [event(value, source, line)],
                        "observations": [],
                    },
                },
                "plain": {"ok": True, "talent": {"description": context_id}},
            }

        slots = record.classify_slots(
            "T_X",
            [
                context("a", 1.0, "@data/talents/this.lua", 10),
                context("T_X:ref-T_OTHER-5", 2.0, "@data/talents/other.lua", 20),
            ],
        )
        self.assertEqual(len(slots), 2)
        by_context = {tuple(slot["context_ids"]): slot for slot in slots}
        self.assertEqual(by_context[("a",)]["arg_values"], {"a": 1.0})
        self.assertEqual(
            by_context[("T_X:ref-T_OTHER-5",)]["arg_values"],
            {"T_X:ref-T_OTHER-5": 2.0},
        )

    def test_ref_only_identical_templates_collapse_without_a_baseline(self):
        # Two ref-only contexts record the same format string and caller with
        # no baseline entry.  That is one empty ref-only slot, not two: grouping
        # by template identity is what collapses the old ordinal-shifted
        # duplicate.  A different value-bearing template stays its own slot.
        def event(ordinal, template, value):
            return {
                "ordinal": ordinal,
                "format": template,
                "argc": 1,
                "args": [value],
                "spans": [_span(str(int(value)))],
                "caller": {"source": "@1.7.6/engine/interface/ActorTalents.lua", "line": 85},
            }

        def context(context_id, range_value, value_value):
            formats = []
            if range_value is not None:
                formats.append(event(1, " (range %d in an unlit grid)", range_value))
            formats.append(event(len(formats) + 1, "value %d", value_value))
            return {
                "context_id": context_id,
                "record": {
                    "ok": True,
                    "talent": {"description": context_id},
                    "events": {
                        "calls": [],
                        "formats": formats,
                        "observations": [],
                    },
                },
                "plain": {"ok": True, "talent": {"description": context_id}},
            }

        low = "T_X:ref-T_OTHER-0"
        high = "T_X:ref-T_OTHER-5"
        slots = record.classify_slots(
            "T_X",
            [
                context("a", None, 7.0),
                context(low, 3.0, 10.0),
                context(high, 5.0, 20.0),
            ],
        )
        self.assertEqual(len(slots), 2)
        by_template = {slot["format"]: slot for slot in slots}
        range_slot = by_template[" (range %d in an unlit grid)"]
        self.assertEqual(range_slot["context_ids"], [low, high])
        self.assertEqual(range_slot["arg_values"], {low: 3.0, high: 5.0})
        self.assertEqual(range_slot["format_ordinal"], 0)
        value_slot = by_template["value %d"]
        self.assertEqual(value_slot["context_ids"], ["a", low, high])
        self.assertEqual(value_slot["arg_values"], {"a": 7.0, low: 10.0, high: 20.0})

    def test_subunit_factors_recompute_the_displayed_grid(self):
        # Fixed T_EYAL_S_WRATH numbers.  The drain call result is exactly twice
        # or four times the recorded argument, and %d truncates the scaled
        # value to the recorded token.  A second call only has an inexact
        # measured ratio, so the exact half/quarter is the unique explanation.
        cases = {
            "scale:1/2": (24.109539100299088, 6.027384775074772),
            "scale:1/4": (48.219078200598176, 12.054769550149544),
        }
        for transform, (first_result, second_result) in cases.items():
            factor = record.scale_factor(transform)
            self.assertIsNotNone(factor)
            with self.subTest(transform=transform):
                def context(context_id, result):
                    arg = result * factor
                    event = {
                        "ordinal": 1,
                        "format": "drain %d",
                        "argc": 1,
                        "args": [arg],
                        "spans": [
                            {
                                "kind": "numeric",
                                "unique": True,
                                "reason": None,
                                "token": str(int(arg)),
                                "directive": "%d",
                                "conversion": "d",
                            }
                        ],
                        "caller": {"source": "@data/talents/gifts/eyals-fury.lua", "line": 224},
                    }
                    return {
                        "context_id": context_id,
                        "record": {
                            "ok": True,
                            "talent": {"description": context_id},
                            "events": {
                                "calls": [
                                    _call("combatTalentMindDamage", 2, result),
                                    _call("combatTalentMindDamage", 3, result * 1.37),
                                ],
                                "formats": [event],
                                "observations": [],
                            },
                        },
                        "plain": {"ok": True, "talent": {"description": context_id}},
                    }

                slots = record.classify_slots(
                    "T_X", [context("a", first_result), context("b", second_result)]
                )
                self.assertEqual(len(slots), 1)
                self.assertEqual(slots[0]["status"], "correlated")
                self.assertEqual(
                    slots[0]["call"],
                    {"fn": "combatTalentMindDamage", "ordinal": 2, "kind": "primitive"},
                )
                self.assertEqual(slots[0]["transform"], [transform])
                self.assertEqual(
                    slots[0]["arg_values"],
                    {"a": first_result * factor, "b": second_result * factor},
                )

    def test_close_but_inexact_subunit_ratio_is_rejected(self):
        # The measured ratio is within the correlation tolerance of 1/2, and
        # %d truncation would hide the difference in the token.  The exact
        # product check must still refuse to name the engine's half step.
        factor = 0.5

        def context(context_id, result, offset):
            arg = result * factor + offset
            event = {
                "ordinal": 1,
                "format": "drain %d",
                "argc": 1,
                "args": [arg],
                "spans": [
                    {
                        "kind": "numeric",
                        "unique": True,
                        "reason": None,
                        "token": str(int(arg)),
                        "directive": "%d",
                        "conversion": "d",
                    }
                ],
                "caller": {"source": "@data/talents/gifts/eyals-fury.lua", "line": 224},
            }
            return {
                "context_id": context_id,
                "record": {
                    "ok": True,
                    "talent": {"description": context_id},
                    "events": {
                        "calls": [
                            _call("combatTalentMindDamage", 2, result),
                            _call("combatTalentMindDamage", 3, result * 1.37),
                        ],
                        "formats": [event],
                        "observations": [],
                    },
                },
                "plain": {"ok": True, "talent": {"description": context_id}},
            }

        slots = record.classify_slots(
            "T_X", [context("a", 24.109539100299088, 1e-10), context("b", 6.027384775074772, 0.0)]
        )
        self.assertEqual(len(slots), 1)
        self.assertEqual(slots[0]["status"], "sampled")
        self.assertNotIn("scale:1/2", slots[0]["transform"] or [])

    def test_exact_format_args_are_emitted_at_full_precision(self):
        # The recorder keeps a %.17g spelling because plain JSON numbers round
        # boundary values.  arg_values must carry the exact number, not the
        # rounded display value.
        contexts = [
            _context(
                "a",
                [_call("combatTalentScale", 1, 4.0)],
                [4.0],
                ["4"],
                args_exact=["3.9999999999999996"],
            ),
            _context(
                "b",
                [_call("combatTalentScale", 1, 2.0)],
                [2.0],
                ["2"],
                args_exact=["2"],
            ),
        ]
        slots = record.classify_slots("T_X", contexts)
        self.assertEqual(slots[0]["arg_values"]["a"], 3.9999999999999996)
        self.assertEqual(slots[0]["arg_values"]["b"], 2)
        self.assertIsInstance(slots[0]["arg_values"]["b"], int)

    def test_context_dependent_factor_falls_back(self):
        contexts = [
            _context("a", [_call("combatTalentMindDamage", 1, 40.0)], [44.0], ["44"]),
            _context("b", [_call("combatTalentMindDamage", 1, 50.0)], [65.0], ["65"]),
        ]
        slots = record.classify_slots("T_X", contexts)
        self.assertEqual(slots[0]["status"], "sampled")
        self.assertEqual(slots[0]["reason_code"], "no_transform_fit")

    def test_identical_duplicate_calls_collapse(self):
        # Each context is rendered twice, so the same call appears with two
        # ordinals.  Identical function, arguments, and result are one
        # observation, not two competing explanations.
        contexts = [
            _context(
                "a",
                [
                    _call("combatTalentWeaponDamage", 1, 1.2),
                    _call("combatTalentScale", 2, 5.3),
                    _call("combatTalentWeaponDamage", 3, 1.2),
                ],
                [120.0, 5.0, 120.0],
                ["120", "5", "120"],
            ),
            _context(
                "b",
                [
                    _call("combatTalentWeaponDamage", 1, 1.4),
                    _call("combatTalentScale", 2, 5.9),
                    _call("combatTalentWeaponDamage", 3, 1.4),
                ],
                [140.0, 5.0, 140.0],
                ["140", "5", "140"],
            ),
        ]
        slots = record.classify_slots("T_X", contexts)
        self.assertEqual(slots[0]["status"], "correlated")
        self.assertEqual(slots[0]["call"], {"fn": "combatTalentWeaponDamage", "ordinal": 1, "kind": "primitive"})
        self.assertEqual(slots[0]["transform"], ["mul100"])
        self.assertEqual(slots[1]["status"], "correlated")
        self.assertEqual(slots[2]["status"], "correlated")
        self.assertEqual(slots[2]["call"], {"fn": "combatTalentWeaponDamage", "ordinal": 1, "kind": "primitive"})

    def test_distinct_calls_with_the_same_value_are_ambiguous(self):
        # Different arguments and different results that happen to display the
        # same value are genuinely competing explanations.
        contexts = [
            _context(
                "a",
                [
                    _call("combatTalentLimit", 1, 1.88),
                    _call("combatTalentLimit", 2, 2.88),
                ],
                [2.0],
                ["2"],
            ),
            _context(
                "b",
                [
                    _call("combatTalentLimit", 1, 1.92),
                    _call("combatTalentLimit", 2, 2.92),
                ],
                [2.0],
                ["2"],
            ),
        ]
        slots = record.classify_slots("T_X", contexts)
        self.assertEqual(slots[0]["status"], "sampled")
        self.assertEqual(slots[0]["reason_code"], "ambiguous_call")

    def test_static_text_slot(self):
        contexts = [
            _context("a", [], ["fire"], ["fire"]),
            _context("b", [], ["fire"], ["fire"]),
        ]
        slots = record.classify_slots("T_X", contexts)
        self.assertEqual(slots[0]["kind"], "text")
        self.assertEqual(slots[0]["status"], "static")

    def test_numeric_talent_level_is_a_context_input(self):
        # Master Artificer's Grappling Hook passes getTalentLevel(T) as a
        # number.  It is the level the template supplies, not a parameter.
        contexts = [
            _context(
                "a",
                [_call_with_args("combatTalentWeaponDamage", 4, 1.0, [2, 1, 1.9])],
                [100.0],
                ["100"],
            ),
            _context(
                "b",
                [_call_with_args("combatTalentWeaponDamage", 4, 1.0, [4, 1, 1.9])],
                [100.0],
                ["100"],
            ),
        ]
        slots = record.classify_slots("T_X", contexts)
        slot = slots[0]
        self.assertEqual(slot["status"], "correlated")
        self.assertEqual(slot["call_args"], [1, 1.9])
        self.assertEqual(slot["call_args_unstable"], [])
        rendered = wiki.render_slot("T_X", slot)
        self.assertEqual(rendered["status"], "ok")
        self.assertEqual(rendered["fragment"], "{{ctwd|100|190}}")

    def test_optional_ctwd_t2_is_not_a_template_parameter(self):
        # Brandish's shield-expertise level only moves ``t2`` (call position 3),
        # which the template does not read and house style does not emit.
        contexts = [
            _context(
                "a",
                [_call_with_args("combatTalentWeaponDamage", 2, 1.5059644256, ["T_X", 1, 1.8, 0])],
                [150.59644256],
                ["150"],
            ),
            _context(
                "b",
                [_call_with_args("combatTalentWeaponDamage", 2, 1.7589466384, ["T_X", 1, 1.8, 5])],
                [175.89466384],
                ["175"],
            ),
        ]
        slots = record.classify_slots("T_X", contexts)
        slot = slots[0]
        self.assertEqual(slot["status"], "correlated")
        self.assertEqual(slot["call_args"], ["T_X", 1, 1.8])
        self.assertEqual(slot["call_args_unstable"], [])
        rendered = wiki.render_slot("T_X", slot)
        self.assertEqual(rendered["status"], "ok")
        self.assertEqual(rendered["fragment"], "{{ctwd|100|180}}")

    def _stat_context(self, context_id, stat_result, low, high, result, source="@talent.lua"):
        return _context(
            context_id,
            [
                _call_with_args(
                    "combatStatScale",
                    1,
                    stat_result,
                    ["dex", 0.4, 4, 0.75],
                    caller={"source": source, "line": 6},
                ),
                _call_with_args(
                    "combatTalentScale",
                    2,
                    result,
                    ["T_X", low, high, 0.5, 4],
                    caller={"source": "@talent.lua", "line": 7},
                ),
            ],
            [result],
            [str(int(result))],
        )

    def test_stat_derived_template_arguments_keep_a_precise_reason(self):
        # Precise Strikes passes dex and dex*5 as the cts low/high bounds.  The
        # call correlates, but the template cannot name the stat, so the slot is
        # left unannotated with a specific reason instead of a generic one.
        contexts = [
            self._stat_context("a", 1.8236965831199, 1.8236965831199, 9.1184829155995, 8.2682218750369),
            self._stat_context("b", 0.4, 0.4, 2, 4.9361692980167),
        ]
        slots = record.classify_slots("T_X", contexts)
        slot = slots[0]
        self.assertEqual(slot["status"], "sampled")
        self.assertEqual(slot["reason_code"], "stat_derived_arguments")
        self.assertEqual(slot["call"], {"fn": "combatTalentScale", "ordinal": 2, "kind": "primitive"})
        rendered = wiki.render_slot("T_X", slot)
        self.assertEqual(rendered["status"], "no_annotation")
        self.assertIsNone(rendered["fragment"])
        self.assertEqual(rendered["reason"], "stat_derived_arguments")

    def test_stat_attribution_requires_the_same_source_file(self):
        # Same values and ratio, but the stat call is recorded in another file:
        # it cannot explain this call site, so no stat reason is claimed.
        contexts = [
            self._stat_context(
                "a", 1.8236965831199, 1.8236965831199, 9.1184829155995, 8.2682218750369, source="@other.lua"
            ),
            self._stat_context("b", 0.4, 0.4, 2, 4.9361692980167, source="@other.lua"),
        ]
        slots = record.classify_slots("T_X", contexts)
        slot = slots[0]
        self.assertEqual(slot["status"], "correlated")
        self.assertNotEqual(slot.get("reason_code"), "stat_derived_arguments")

    def test_varying_template_arguments_without_a_stat_keep_their_evidence(self):
        # Without a recorded stat call to explain the movement, the slot keeps
        # the generic project-level blocker rather than guessing a cause.
        contexts = [
            _context(
                "a",
                [_call_with_args("combatTalentScale", 1, 4.0, ["T_X", 2, 6])],
                [4.0],
                ["4"],
            ),
            _context(
                "b",
                [_call_with_args("combatTalentScale", 1, 8.0, ["T_X", 3, 9])],
                [8.0],
                ["8"],
            ),
        ]
        slots = record.classify_slots("T_X", contexts)
        slot = slots[0]
        self.assertEqual(slot["status"], "correlated")
        self.assertEqual(slot["call_args_unstable"], [1, 2])
        self.assertEqual(wiki.render_slot("T_X", slot)["status"], "unsupported")


class OrdinalArgumentRecoveryTests(unittest.TestCase):
    """Several same-function calls on one caller line keep their own arguments.

    Guardian of the Wood records ``getBResist`` and ``getAllResist`` as two
    ``combatTalentScale`` calls formatted at
    ``data/talents/misc/races.lua:371``.  Tail calls share the caller
    source/line, so only the ordinal can tell their arguments apart.
    """

    CALLER = {"source": "@races.lua", "line": 371}

    @classmethod
    def _call(cls, ordinal: int, low: float, high: float, result: float) -> dict:
        return _call_with_args(
            "combatTalentScale", ordinal, result, ["T_X", low, high], caller=dict(cls.CALLER)
        )

    def test_same_line_calls_select_by_ordinal(self):
        contexts = [
            _context(
                "a",
                [self._call(1, 3, 10, 10.0), self._call(2, 2, 6.5, 6.0)],
                [6.0],
                ["6"],
            ),
            _context(
                "b",
                [self._call(1, 3, 10, 14.0), self._call(2, 2, 6.5, 10.0)],
                [10.0],
                ["10"],
            ),
        ]
        slot = record.classify_slots("T_X", contexts)[0]
        self.assertEqual(slot["call"], {"fn": "combatTalentScale", "ordinal": 2, "kind": "primitive"})
        self.assertEqual(slot["call_args"], ["T_X", 2, 6.5])
        self.assertEqual(slot["call_args_unstable"], [])
        rendered = wiki.render_slot("T_X", slot)
        self.assertEqual(rendered["status"], "ok")
        self.assertEqual(rendered["fragment"], "{{cts|2|6.5}}")

    def test_guardian_two_resist_slots_keep_their_own_bounds(self):
        def guardian(context_id, first_result, second_result):
            return _multi_slot_context(
                context_id,
                [
                    self._call(1, 3, 10, first_result),
                    self._call(2, 2, 6.5, second_result),
                ],
                [first_result, second_result],
                [str(int(first_result)), str(int(second_result))],
            )

        slots = record.classify_slots(
            "T_X", [guardian("a", 10.0, 6.0), guardian("b", 12.0, 8.0)]
        )
        self.assertEqual(len(slots), 2)
        first, second = slots
        self.assertEqual(first["call"]["ordinal"], 1)
        self.assertEqual(first["call_args"], ["T_X", 3, 10])
        self.assertEqual(wiki.render_slot("T_X", first)["fragment"], "{{cts|3|10}}")
        self.assertEqual(second["call"]["ordinal"], 2)
        self.assertEqual(second["call_args"], ["T_X", 2, 6.5])
        rendered = wiki.render_slot("T_X", second)
        self.assertEqual(rendered["status"], "ok")
        self.assertEqual(rendered["fragment"], "{{cts|2|6.5}}")

    def test_unstable_ordinal_arguments_still_fail_closed(self):
        contexts = [
            _context(
                "a",
                [self._call(1, 3, 10, 10.0), self._call(2, 2, 6.5, 6.0)],
                [6.0],
                ["6"],
            ),
            _context(
                "b",
                [self._call(1, 3, 10, 10.0), self._call(2, 4, 7, 8.0)],
                [8.0],
                ["8"],
            ),
        ]
        slot = record.classify_slots("T_X", contexts)[0]
        self.assertEqual(slot["call"]["ordinal"], 2)
        self.assertEqual(slot["call_args"], ["T_X", 2, 6.5])
        self.assertEqual(slot["call_args_unstable"], [1, 2])
        self.assertFalse(slot["call_args_stable"])
        self.assertEqual(wiki.render_slot("T_X", slot)["status"], "unsupported")

    def test_missing_and_distinct_line_calls_unchanged(self):
        caller_a = {"source": "@races.lua", "line": 100}
        caller_b = {"source": "@races.lua", "line": 200}
        call_a = _call_with_args(
            "combatTalentScale", 1, 10.0, ["T_X", 3, 10], caller=caller_a
        )
        call_b = _call_with_args(
            "combatTalentScale", 2, 6.0, ["T_X", 2, 6.5], caller=caller_b
        )
        entry = {"calls": [call_a, call_b]}
        # A unique ordinal wins even when the caller line differs.
        self.assertIs(
            record._matched_call(entry, "combatTalentScale", 1, caller_b), call_a
        )
        # With no exact ordinal, the caller source/line fallback still works.
        self.assertIs(
            record._matched_call(entry, "combatTalentScale", 99, caller_b), call_b
        )
        # No candidate at all stays unresolved so callers can fail closed.
        self.assertIsNone(
            record._matched_call(
                {"calls": [call_a]}, "combatTalentScale", 99, caller_b
            )
        )
        # A single recorded call is unchanged.
        self.assertIs(
            record._matched_call({"calls": [call_b]}, "combatTalentScale", 2, caller_a),
            call_b,
        )


class ConditionalScaleTests(unittest.TestCase):
    @staticmethod
    def _armour_contexts():
        return [
            _multi_slot_context(
                "a",
                [
                    _call("combatTalentScale", 2, 4.0),
                    _call("combatTalentScale", 3, 2.0),
                ],
                [6.0, 3.0],
                ["6", "3"],
            ),
            _multi_slot_context(
                "b",
                [
                    _call("combatTalentScale", 2, 8.0),
                    _call("combatTalentScale", 3, 10.0),
                ],
                [12.0, 15.0],
                ["12", "15"],
            ),
        ]

    def test_armour_training_scale_slots_get_equipment_conditions(self):
        slots = record.classify_slots("T_ARMOUR_TRAINING", self._armour_contexts())
        self.assertEqual([slot["transform"] for slot in slots], [["scale:3/2"], ["scale:3/2"]])
        for slot in slots:
            self.assertEqual(slot["status"], "correlated")
            self.assertEqual(slot["call"]["fn"], "combatTalentScale")
            self.assertEqual(len(slot["conditions"]), 1)
            condition = slot["conditions"][0]
            self.assertEqual(condition["kind"], "equipment")
            self.assertTrue(condition["evidence"].endswith("combat-training.lua:47,53"))
            self.assertIn(":47", condition["evidence"])
            self.assertIn(",53", condition["evidence"])

    def test_trained_reactions_scale_gets_fatigue_condition(self):
        contexts = [
            _context("a", [_call("combatTalentLimit", 1, 2.0)], [24.0], ["24"]),
            _context("b", [_call("combatTalentLimit", 1, 3.0)], [36.0], ["36"]),
        ]
        slots = record.classify_slots("T_TRAINED_REACTIONS", contexts)
        self.assertEqual(slots[0]["transform"], ["scale:12"])
        self.assertEqual(slots[0]["call"]["fn"], "combatTalentLimit")
        self.assertEqual(len(slots[0]["conditions"]), 1)
        condition = slots[0]["conditions"][0]
        self.assertEqual(condition["kind"], "resource")
        self.assertIn("fatigue", condition["detail"])
        self.assertTrue(condition["evidence"].endswith("mobility.lua:306"))

    def test_unlisted_scale_transform_has_no_conditions(self):
        contexts = [
            _context("a", [_call("combatTalentScale", 1, 4.0)], [5.0], ["5"]),
            _context("b", [_call("combatTalentScale", 1, 8.0)], [10.0], ["10"]),
        ]
        slots = record.classify_slots("T_X", contexts)
        self.assertEqual(slots[0]["transform"], ["scale:5/4"])
        self.assertNotIn("conditions", slots[0])

    def test_identity_slot_has_no_conditions(self):
        contexts = [
            _context("a", [_call("combatLimit", 1, 5.3)], [5.3], ["5"]),
            _context("b", [_call("combatLimit", 1, 8.7)], [8.7], ["8"]),
        ]
        slots = record.classify_slots("T_ARMOUR_TRAINING", contexts)
        self.assertEqual(slots[0]["transform"], ["identity"])
        self.assertNotIn("conditions", slots[0])

    def test_same_scale_under_another_talent_has_no_conditions(self):
        slots = record.classify_slots("T_OTHER", self._armour_contexts())
        self.assertEqual([slot["transform"] for slot in slots], [["scale:3/2"], ["scale:3/2"]])
        for slot in slots:
            self.assertEqual(slot["call"]["fn"], "combatTalentScale")
            self.assertNotIn("conditions", slot)

    def test_correlated_slot_without_call_has_no_conditions(self):
        slot = {"status": "correlated", "call": None, "transform": ["scale:3/2"]}
        self.assertEqual(
            conditions.conditions_for_slot("T_ARMOUR_TRAINING", slot), []
        )

    def test_sampled_slot_never_carries_conditions(self):
        contexts = [
            _context("a", [_call("combatTalentScale", 1, 4.0)], [6.0], ["999"]),
            _context("b", [_call("combatTalentScale", 1, 8.0)], [12.0], ["999"]),
        ]
        slots = record.classify_slots("T_ARMOUR_TRAINING", contexts)
        self.assertEqual(slots[0]["status"], "sampled")
        self.assertEqual(slots[0]["reason_code"], "token_mismatch")
        self.assertNotIn("conditions", slots[0])

    def test_condition_table_entries_are_well_formed_and_matchable(self):
        seen = set()
        for entry in conditions.CONDITION_ENTRIES:
            with self.subTest(talent_id=entry.get("talent_id")):
                self.assertEqual(
                    set(entry),
                    {"talent_id", "transform", "call_fn", "conditions", "note"},
                )
                self.assertTrue(entry["talent_id"].startswith("T_"))
                self.assertTrue(entry["transform"].startswith(record.SCALE_TRANSFORM_PREFIX))
                self.assertTrue(entry["call_fn"])
                self.assertTrue(entry["note"].strip())
                self.assertTrue(entry["conditions"])
                key = (entry["talent_id"], entry["transform"], entry["call_fn"])
                self.assertNotIn(key, seen)
                seen.add(key)
                for condition in entry["conditions"]:
                    self.assertEqual(set(condition), {"kind", "detail", "evidence"})
                    self.assertTrue(condition["kind"].strip())
                    self.assertTrue(condition["detail"].strip())
                    source, _, lines = condition["evidence"].rpartition(":")
                    self.assertTrue(source)
                    self.assertTrue(all(line.isdigit() for line in lines.split(",")))
                synthetic = {
                    "transform": [entry["transform"]],
                    "call": {"fn": entry["call_fn"]},
                }
                self.assertEqual(
                    conditions.conditions_for_slot(entry["talent_id"], synthetic),
                    entry["conditions"],
                )

    def test_condition_markers_do_not_change_record_texts(self):
        fixture_texts = {
            "a": {"record": "text a", "plain": "text a"},
            "b": {"record": "text b", "plain": "text b"},
        }
        built = cli._build_talent_record(
            "T_ARMOUR_TRAINING", "Heavy Armour Training", self._armour_contexts()
        )
        self.assertEqual(built["texts"], fixture_texts)
        marked = [
            slot for slot in built["slots"] if slot["transform"] == ["scale:3/2"]
        ]
        self.assertEqual(len(marked), 2)
        self.assertTrue(all("conditions" in slot for slot in marked))


class ObservationAttributionTests(unittest.TestCase):
    def test_observation_direct_match_is_correlated(self):
        contexts = [
            _context(
                "a",
                [],
                [4.5],
                ["4"],
                observations=[_observation("getTalentRadius", 1, 4.5, depth=2, parent=3)],
            ),
            _context(
                "b",
                [],
                [7.5],
                ["7"],
                observations=[_observation("getTalentRadius", 1, 7.5, depth=2, parent=3)],
            ),
        ]
        slots = record.classify_slots("T_X", contexts)
        self.assertEqual(slots[0]["status"], "correlated")
        self.assertEqual(
            slots[0]["call"],
            {"fn": "getTalentRadius", "ordinal": 1, "kind": "observation"},
        )
        self.assertEqual(slots[0]["transform"], ["identity"])
        row = slots[0]["transform_candidates"][0]
        self.assertEqual(row["fn"], "getTalentRadius")
        self.assertEqual(row["depth"], 2)
        self.assertEqual(row["parent"], 3)

    def test_observation_needing_floor_is_correlated(self):
        contexts = [
            _context(
                "a",
                [],
                [3.0],
                ["3"],
                observations=[_observation("getTalentRange", 1, 3.9)],
            ),
            _context(
                "b",
                [],
                [7.0],
                ["7"],
                observations=[_observation("getTalentRange", 1, 7.9)],
            ),
        ]
        slots = record.classify_slots("T_X", contexts)
        self.assertEqual(slots[0]["status"], "correlated")
        self.assertEqual(
            slots[0]["call"],
            {"fn": "getTalentRange", "ordinal": 1, "kind": "observation"},
        )
        self.assertEqual(slots[0]["transform"], ["floor"])

    def test_two_observations_that_both_fit_stay_sampled(self):
        # Both accessors reproduce the displayed argument in every context;
        # ambiguous observation evidence must not correlate the slot.
        contexts = [
            _context(
                "a",
                [],
                [4.5],
                ["4"],
                observations=[
                    _observation("getTalentRadius", 1, 4.5),
                    _observation("getTalentRange", 1, 4.5),
                ],
            ),
            _context(
                "b",
                [],
                [7.5],
                ["7"],
                observations=[
                    _observation("getTalentRadius", 1, 7.5),
                    _observation("getTalentRange", 1, 7.5),
                ],
            ),
        ]
        slots = record.classify_slots("T_X", contexts)
        self.assertEqual(slots[0]["status"], "sampled")
        self.assertEqual(slots[0]["reason_code"], "conditional_value")
        self.assertIsNone(slots[0]["call"])

    def test_observation_in_only_some_contexts_stays_sampled(self):
        # An observation must appear in every context to be a candidate; one
        # context without it leaves the slot sampled.
        contexts = [
            _context(
                "a",
                [],
                [4.5],
                ["4"],
                observations=[_observation("getTalentRadius", 1, 4.5)],
            ),
            _context("b", [], [7.5], ["7"]),
        ]
        slots = record.classify_slots("T_X", contexts)
        self.assertEqual(slots[0]["status"], "sampled")
        self.assertIsNone(slots[0]["call"])

    def test_exact_talent_level_raw_accessor_becomes_gtl(self):
        # ``getTalentLevelRaw`` is integer-valued, so identity/floor/ceil/round
        # all reproduce the argument.  The cosmetic tie must collapse to
        # identity for the raw ``gtl`` template.
        contexts = [
            _context(
                "raw-1",
                [],
                [1],
                ["1"],
                observations=[_observation("getTalentLevelRaw", 1, 1)],
            ),
            _context(
                "baseline",
                [],
                [2],
                ["2"],
                observations=[_observation("getTalentLevelRaw", 1, 2)],
            ),
            _context(
                "raw-5",
                [],
                [5],
                ["5"],
                observations=[_observation("getTalentLevelRaw", 1, 5)],
            ),
        ]
        slot = record.classify_slots("T_X", contexts)[0]
        self.assertEqual(slot["status"], "correlated")
        self.assertEqual(
            slot["call"],
            {"fn": "getTalentLevelRaw", "ordinal": 1, "kind": "observation"},
        )
        self.assertEqual(slot["transform"], ["identity"])
        rendered = wiki.render_slot("T_X", slot)
        self.assertEqual(rendered["status"], "ok")
        self.assertEqual(rendered["template"], "gtl")
        self.assertEqual(rendered["args"], ["1", "5", "raw"])
        self.assertEqual(rendered["fragment"], "{{gtl|1|5|raw}}")

    def test_identity_raw_gtl_slots_keep_level_endpoints(self):
        # The five recovered identity slots display the raw level unchanged, so
        # no unit fold applies and the fragment keeps 1/5.
        for slot_id in (
            "T_EXTRACT_GEMS:0",
            "T_GEM_GOLEM:0",
            "T_IMBUE_ITEM:1",
            "T_RUNIC_GOLEM:0",
            "T_DEMON_SEED_HEXED_SHIELD:0",
        ):
            contexts = [
                _context(
                    "raw-1",
                    [],
                    [1],
                    ["1"],
                    observations=[_observation("getTalentLevelRaw", 1, 1)],
                ),
                _context(
                    "baseline",
                    [],
                    [2],
                    ["2"],
                    observations=[_observation("getTalentLevelRaw", 1, 2)],
                ),
                _context(
                    "raw-5",
                    [],
                    [5],
                    ["5"],
                    observations=[_observation("getTalentLevelRaw", 1, 5)],
                ),
            ]
            talent_id = slot_id.split(":", 1)[0]
            slot = record.classify_slots(talent_id, contexts)[0]
            self.assertEqual(slot["status"], "correlated", slot_id)
            self.assertEqual(slot["transform"], ["identity"], slot_id)
            rendered = wiki.render_slot(talent_id, slot)
            self.assertEqual(rendered["status"], "ok", slot_id)
            self.assertEqual(rendered["args"], ["1", "5", "raw"], slot_id)
            self.assertEqual(rendered["fragment"], "{{gtl|1|5|raw}}", slot_id)

    def test_raw_gtl_uses_level_endpoints_not_transformed_values(self):
        # Regression for the three double-counted OK slots.  Their raw accessor
        # is displayed at ``raw * 10``, so the recorded raw-1/raw-5 values are
        # 10 and 50; the template must carry the level endpoints 1 and 5 and
        # keep ``mul10``.  ``raw-0`` (untrained) is excluded from the range.
        recorded = {
            "T_AMPLIFICATION:0": 1,
            "T_CLEANSING_FLAMES:2": 4,
            "T_TEMPORAL_FUGUE_OLD:1": 4,
        }
        for slot_id, ordinal in recorded.items():
            contexts = [
                _context(
                    "raw-0",
                    [],
                    [0],
                    ["0"],
                    observations=[_observation("getTalentLevelRaw", ordinal, 0)],
                ),
                _context(
                    "raw-1",
                    [],
                    [10],
                    ["10"],
                    observations=[_observation("getTalentLevelRaw", ordinal, 1)],
                ),
                _context(
                    "baseline",
                    [],
                    [20],
                    ["20"],
                    observations=[_observation("getTalentLevelRaw", ordinal, 2)],
                ),
                _context(
                    "raw-5",
                    [],
                    [50],
                    ["50"],
                    observations=[_observation("getTalentLevelRaw", ordinal, 5)],
                ),
                _context(
                    "effective-1",
                    [],
                    [20],
                    ["20"],
                    observations=[_observation("getTalentLevelRaw", ordinal, 2)],
                ),
                _context(
                    "effective-5",
                    [],
                    [20],
                    ["20"],
                    observations=[_observation("getTalentLevelRaw", ordinal, 2)],
                ),
            ]
            talent_id = slot_id.split(":", 1)[0]
            slot = record.classify_slots(talent_id, contexts)[0]
            self.assertEqual(slot["status"], "correlated", slot_id)
            self.assertEqual(slot["transform"], ["mul10"], slot_id)
            self.assertEqual(slot["arg_values"]["raw-0"], 0, slot_id)
            self.assertEqual(slot["arg_values"]["raw-1"], 10, slot_id)
            self.assertEqual(slot["arg_values"]["raw-5"], 50, slot_id)
            rendered = wiki.render_slot(talent_id, slot)
            self.assertEqual(rendered["status"], "ok", slot_id)
            self.assertEqual(rendered["template"], "gtl", slot_id)
            # The recorded arg values are post-transform, so the template
            # endpoints must be folded through the same chain: 1/5 become 10/50
            # and render the levels the game actually displays.
            self.assertEqual(rendered["args"], ["10", "50", "raw"], slot_id)
            self.assertEqual(rendered["fragment"], "{{gtl|10|50|raw}}", slot_id)
            self.assertEqual(rendered["transform"], ["mul10"], slot_id)
            self.assertEqual(
                float(rendered["args"][0]), slot["arg_values"]["raw-1"], slot_id
            )
            self.assertEqual(
                float(rendered["args"][1]), slot["arg_values"]["raw-5"], slot_id
            )
            self.assertEqual(
                record.apply_chain(slot["transform"], 1),
                slot["arg_values"]["raw-1"],
                slot_id,
            )
            self.assertEqual(
                record.apply_chain(slot["transform"], 5),
                slot["arg_values"]["raw-5"],
                slot_id,
            )

    def test_exact_talent_level_accessor_becomes_gtl_without_raw(self):
        contexts = [
            _context(
                "effective-1",
                [],
                [1],
                ["1"],
                observations=[_observation("getTalentLevel", 1, 1)],
            ),
            _context(
                "baseline",
                [],
                [3],
                ["3"],
                observations=[_observation("getTalentLevel", 1, 3)],
            ),
            _context(
                "effective-5",
                [],
                [5],
                ["5"],
                observations=[_observation("getTalentLevel", 1, 5)],
            ),
        ]
        slot = record.classify_slots("T_X", contexts)[0]
        self.assertEqual(slot["status"], "correlated")
        self.assertEqual(
            slot["call"],
            {"fn": "getTalentLevel", "ordinal": 1, "kind": "observation"},
        )
        rendered = wiki.render_slot("T_X", slot)
        self.assertEqual(rendered["status"], "ok")
        self.assertEqual(rendered["fragment"], "{{gtl|1|5}}")

    def test_effective_gtl_endpoints_are_not_folded_twice(self):
        # ``getTalentLevel`` already applies mastery, so its recorded effective
        # endpoints are post-transform.  A mul10 chain must not fold them again
        # (T_BODY_OF_STONE:4 displayed 10/50, not 100/500).
        contexts = [
            _context(
                "effective-1",
                [],
                [10],
                ["10"],
                observations=[_observation("getTalentLevel", 1, 1)],
            ),
            _context(
                "baseline",
                [],
                [20],
                ["20"],
                observations=[_observation("getTalentLevel", 1, 2)],
            ),
            _context(
                "effective-5",
                [],
                [50],
                ["50"],
                observations=[_observation("getTalentLevel", 1, 5)],
            ),
        ]
        slot = record.classify_slots("T_X", contexts)[0]
        self.assertEqual(slot["status"], "correlated")
        self.assertEqual(slot["transform"], ["mul10"])
        rendered = wiki.render_slot("T_X", slot)
        self.assertEqual(rendered["status"], "ok")
        self.assertEqual(rendered["args"], ["10", "50"])
        self.assertEqual(rendered["fragment"], "{{gtl|10|50}}")

    def test_arithmetic_around_talent_level_stays_sampled(self):
        # The displayed value is twice the accessor return, not the return
        # itself.  No allowed transform fits, so it must stay sampled.
        contexts = [
            _context(
                "a",
                [],
                [4],
                ["4"],
                observations=[_observation("getTalentLevel", 1, 2)],
            ),
            _context(
                "b",
                [],
                [6],
                ["6"],
                observations=[_observation("getTalentLevel", 1, 3)],
            ),
        ]
        slot = record.classify_slots("T_X", contexts)[0]
        self.assertEqual(slot["status"], "sampled")
        self.assertEqual(slot["reason_code"], "conditional_value")
        self.assertIsNone(slot["call"])
        rendered = wiki.render_slot("T_X", slot)
        self.assertEqual(rendered["status"], "no_annotation")
        self.assertIsNone(rendered["fragment"])

    def test_wrapped_talent_level_raw_accessor_stays_sampled(self):
        # The displayed argument is a wrapper around the accessor, not the bare
        # return: here ``math.min(raw, 3)``.  It reproduces raw-1/baseline by
        # coincidence but diverges at raw-5, so an endpoint-only or approximate
        # check must not fold it into ``{{gtl}}``.  ``getTalentLevelRaw`` is
        # ``self.talents[id] or 0``
        # (game/engines/default/engine/interface/ActorTalents.lua:906).
        contexts = [
            _context(
                "raw-1",
                [],
                [1],
                ["1"],
                observations=[_observation("getTalentLevelRaw", 1, 1)],
            ),
            _context(
                "baseline",
                [],
                [2],
                ["2"],
                observations=[_observation("getTalentLevelRaw", 1, 2)],
            ),
            _context(
                "raw-5",
                [],
                [3],
                ["3"],
                observations=[_observation("getTalentLevelRaw", 1, 5)],
            ),
        ]
        slot = record.classify_slots("T_X", contexts)[0]
        self.assertEqual(slot["status"], "sampled")
        self.assertEqual(slot["reason_code"], "conditional_value")
        self.assertEqual(
            slot["reason_detail"],
            "no single recorded call plus allowed transform reproduced the value",
        )
        self.assertIsNone(slot["call"])
        rendered = wiki.render_slot("T_X", slot)
        self.assertEqual(rendered["status"], "no_annotation")
        self.assertIsNone(rendered["template"])
        self.assertIsNone(rendered["fragment"])
        self.assertEqual(rendered["reason"], "conditional_value")

    def test_non_talent_level_accessor_keeps_its_sampled_reason(self):
        # getTalentRadius has no wiki template and must not borrow gtl.
        contexts = [
            _context(
                "a",
                [],
                [4],
                ["4"],
                observations=[_observation("getTalentRadius", 1, 4)],
            ),
            _context(
                "b",
                [],
                [7],
                ["7"],
                observations=[_observation("getTalentRadius", 1, 7)],
            ),
        ]
        slot = record.classify_slots("T_X", contexts)[0]
        self.assertEqual(slot["status"], "sampled")
        self.assertEqual(slot["reason_code"], "conditional_value")
        self.assertIsNone(slot["call"])

    def test_unknown_accessor_fails_closed(self):
        contexts = [
            _context(
                "a",
                [],
                [4],
                ["4"],
                observations=[_observation("getDuration", 1, 4)],
            ),
            _context(
                "b",
                [],
                [7],
                ["7"],
                observations=[_observation("getDuration", 1, 7)],
            ),
        ]
        slot = record.classify_slots("T_X", contexts)[0]
        self.assertEqual(slot["status"], "sampled")
        self.assertEqual(slot["reason_code"], "conditional_value")
        self.assertIsNone(slot["call"])
        self.assertIsNone(wiki.render_slot("T_X", slot)["fragment"])

    def test_exact_talent_level_with_a_competing_accessor_stays_sampled(self):
        # Two accessors return the displayed value.  The source cannot be
        # distinguished from values alone, so the slot must fail closed.
        contexts = [
            _context(
                "a",
                [],
                [4],
                ["4"],
                observations=[
                    _observation("getTalentLevelRaw", 1, 4),
                    _observation("getTalentRadius", 2, 4),
                ],
            ),
            _context(
                "b",
                [],
                [7],
                ["7"],
                observations=[
                    _observation("getTalentLevelRaw", 1, 7),
                    _observation("getTalentRadius", 2, 7),
                ],
            ),
        ]
        slot = record.classify_slots("T_X", contexts)[0]
        self.assertEqual(slot["status"], "sampled")
        self.assertIsNone(slot["call"])

    @unittest.skipUnless(LUAJIT, "luajit is not installed")
    def test_accessor_wrapper_returns_the_original_value(self):
        # The recorder must never proxy an accessor.  Check both a scalar and a
        # table identity through trace.run's live wrapper.
        lua_dir = (BACKEND_DIR / "talent_scaling/lua").as_posix()
        script = (
            f"package.path = '{lua_dir}/?.lua;' .. package.path\n"
            "local trace = require 'trace'\n"
            "local sentinel = {}\n"
            "local actor = {\n"
            "  getTalentLevel = function(self, id) return sentinel end,\n"
            "}\n"
            "local result = trace.run({ actor = actor }, function()\n"
            "  local value = actor:getTalentLevel('T_X')\n"
            "  assert(value == sentinel, 'table accessor was proxied')\n"
            "  return value\n"
            "end)\n"
            "assert(result.ok, result.error)\n"
            "assert(result.result == sentinel, 'run result was proxied')\n"
            "assert(result.observations[1].fn == 'getTalentLevel')\n"
        )
        outcome = subprocess.run(
            [LUAJIT, "-e", script],
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(outcome.returncode, 0, outcome.stdout + outcome.stderr)

    def test_primitive_is_preferred_when_both_sources_fit(self):
        contexts = [
            _context(
                "a",
                [_call("combatTalentScale", 1, 4.5)],
                [4.5],
                ["4"],
                observations=[_observation("getTalentRadius", 1, 4.5)],
            ),
            _context(
                "b",
                [_call("combatTalentScale", 1, 7.5)],
                [7.5],
                ["7"],
                observations=[_observation("getTalentRadius", 1, 7.5)],
            ),
        ]
        slots = record.classify_slots("T_X", contexts)
        self.assertEqual(
            slots[0]["call"],
            {"fn": "combatTalentScale", "ordinal": 1, "kind": "primitive"},
        )
        self.assertEqual(
            [row["fn"] for row in slots[0]["transform_candidates"]],
            ["combatTalentScale", "getTalentRadius"],
        )

    def test_non_numeric_observation_is_ignored(self):
        contexts = [
            _context(
                "a",
                [_call("combatTalentScale", 1, 100.0)],
                [3.0],
                ["3"],
                observations=[_observation("getTalentRadius", 1, "3")],
            ),
            _context(
                "b",
                [_call("combatTalentScale", 1, 200.0)],
                [7.0],
                ["7"],
                observations=[_observation("getTalentRadius", 1, "7")],
            ),
        ]
        slots = record.classify_slots("T_X", contexts)
        self.assertEqual(slots[0]["status"], "sampled")
        self.assertEqual(slots[0]["reason_code"], "no_transform_fit")
        self.assertIsNone(slots[0]["call"])

    def test_observation_with_no_transform_stays_sampled(self):
        contexts = [
            _context(
                "a",
                [_call("combatTalentScale", 1, 100.0)],
                [3.0],
                ["3"],
                observations=[_observation("getTalentRadius", 1, 4.2)],
            ),
            _context(
                "b",
                [_call("combatTalentScale", 1, 200.0)],
                [7.0],
                ["7"],
                observations=[_observation("getTalentRadius", 1, 7.1)],
            ),
        ]
        slots = record.classify_slots("T_X", contexts)
        self.assertEqual(slots[0]["status"], "sampled")
        self.assertEqual(slots[0]["reason_code"], "no_transform_fit")
        self.assertIsNone(slots[0]["call"])

    def test_fixture_expectation_naming_an_accessor_matches(self):
        contexts = [
            _context(
                "a",
                [],
                [4.5],
                ["4"],
                observations=[_observation("getTalentRadius", 1, 4.5)],
            ),
            _context(
                "b",
                [],
                [7.5],
                ["7"],
                observations=[_observation("getTalentRadius", 1, 7.5)],
            ),
        ]
        slot = record.classify_slots("T_X", contexts)[0]
        match, mismatches = validate._attribution_match(
            slot,
            {
                "expected_expression": "self:getTalentRadius(t)",
                "expected_transform": ["identity"],
            },
        )
        self.assertTrue(match, mismatches)
        self.assertEqual(mismatches, [])
        self.assertIn(
            "combatTalentScale",
            validate._expected_primitive_names("self:combatTalentScale(t, 1, 2)"),
        )


class SurplusArgumentTests(unittest.TestCase):
    def test_surplus_tformat_argument_is_not_a_slot(self):
        # The format string has two conversions but the talent passes three
        # arguments; string.tformat ignores the third (I18N.lua:84).
        contexts = [
            _context(
                "a",
                [_call("combatTalentScale", 1, 12.9), _call("combatTalentScale", 2, 3.4)],
                [12.9, 3.4, 99.0],
                ["12", "3", "99"],
                fmt="%d%% and %d",
            ),
            _context(
                "b",
                [_call("combatTalentScale", 1, 24.9), _call("combatTalentScale", 2, 4.4)],
                [24.9, 4.4, 77.0],
                ["24", "4", "77"],
                fmt="%d%% and %d",
            ),
        ]
        slots = record.classify_slots("T_X", contexts)
        self.assertEqual(len(slots), 2)
        self.assertEqual([slot["arg_index"] for slot in slots], [1, 2])
        self.assertEqual([slot["display"]["spec"] for slot in slots], ["%d%%", "%d"])

    def test_layout_mismatch_token_must_recompute_from_arg(self):
        # The downgraded span is only usable when its token is exactly
        # format(recorded_arg, directive).  A wrong token is rejected even when
        # the caller passes an empty display-mismatch map, so the check is an
        # independent recomputation rather than a derived summary.
        entry = {
            "context_id": "a",
            "arg_value": 5.2,
            "format": {"format": "value %d surplus %d", "args": [5.2, 99.0, 7.0]},
            "span": {
                "kind": "numeric",
                "unique": False,
                "reason": "span_layout_mismatch",
                "token": "9",
                "directive": "%d",
            },
        }
        display = {"mismatches": {}, "specs": {"a": "%d"}}
        self.assertFalse(record._span_identity_trusted(entry, display))
        entry["span"]["token"] = "5"
        self.assertTrue(record._span_identity_trusted(entry, display))

    def test_display_spec_keeps_trailing_literal_percent(self):
        contexts = [
            _context(
                "a",
                [_call("combatTalentScale", 1, 12.9)],
                [12.9],
                ["12"],
                fmt="value %d%%",
            )
        ]
        slots = record.classify_slots("T_X", contexts)
        self.assertEqual(slots[0]["display"]["spec"], "%d%%")
        self.assertEqual(slots[0]["display"]["specs"]["a"], "%d%%")
        self.assertTrue(slots[0]["display"]["verified"], slots[0]["display"])


class ResourceDependencyTests(unittest.TestCase):
    def test_observed_resource_axis_is_recorded_when_values_move(self):
        contexts = [
            _context(
                "baseline",
                [_call("combatTalentScale", 1, 10.0)],
                [10.0],
                ["10"],
                observations=[{"fn": "getPsi", "result": 40}],
            ),
            _context(
                "T_X:resource-psi-low",
                [_call("combatTalentScale", 1, 4.0)],
                [4.0],
                ["4"],
                observations=[{"fn": "getPsi", "result": 0}],
            ),
            _context(
                "T_X:resource-psi-high",
                [_call("combatTalentScale", 1, 18.0)],
                [18.0],
                ["18"],
                observations=[{"fn": "getPsi", "result": 90}],
            ),
        ]
        slots = record.classify_slots("T_X", contexts)
        self.assertEqual(slots[0]["depends_on"], ["psi"])
        self.assertEqual(slots[0]["depends_on_evidence"], {"psi": "observed_read"})

    def test_arg_delta_resource_axis_is_labelled_without_an_observed_read(self):
        contexts = [
            _context(
                "baseline",
                [_call("combatTalentScale", 1, 10.0)],
                [10.0],
                ["10"],
            ),
            _context(
                "T_X:resource-psi-low",
                [_call("combatTalentScale", 1, 4.0)],
                [4.0],
                ["4"],
            ),
            _context(
                "T_X:resource-psi-high",
                [_call("combatTalentScale", 1, 18.0)],
                [18.0],
                ["18"],
            ),
        ]
        slots = record.classify_slots("T_X", contexts)
        self.assertEqual(slots[0]["depends_on"], ["psi"])
        self.assertEqual(slots[0]["depends_on_evidence"], {"psi": "arg_delta"})

    def test_observed_resource_axis_is_not_claimed_when_values_are_flat(self):
        contexts = [
            _context(
                "baseline",
                [_call("combatTalentScale", 1, 10.0)],
                [10.0],
                ["10"],
                observations=[{"fn": "getPsi", "result": 40}],
            ),
            _context(
                "T_X:resource-psi-low",
                [_call("combatTalentScale", 1, 10.0)],
                [10.0],
                ["10"],
                observations=[{"fn": "getPsi", "result": 0}],
            ),
            _context(
                "T_X:resource-psi-high",
                [_call("combatTalentScale", 1, 10.0)],
                [10.0],
                ["10"],
                observations=[{"fn": "getPsi", "result": 90}],
            ),
        ]
        slots = record.classify_slots("T_X", contexts)
        self.assertEqual(slots[0]["depends_on"], [])
        self.assertEqual(slots[0]["depends_on_evidence"], {})


class ParityTests(unittest.TestCase):
    def test_parity_matches_and_mismatches(self):
        contexts = [
            {
                "context_id": "a",
                "record": {"talent": {"description": "<p>x</p>"}},
                "plain": {"talent": {"description": "<p>x</p>"}},
            },
            {
                "context_id": "b",
                "record": {"talent": {"description": "<p>x</p>"}},
                "plain": {"talent": {"description": "<p>y</p>"}},
            },
        ]
        parity = record.parity_for_talent(contexts)
        self.assertEqual(parity["contexts"], 2)
        self.assertEqual(parity["matched"], 1)
        self.assertEqual(parity["mismatched"], ["b"])
        self.assertFalse(parity["equal"])


class CoverageTests(unittest.TestCase):
    def test_reconciliation_invariant(self):
        rows = [
            record.coverage_row(
                talent_id="T_A",
                name="A",
                source="base",
                status="rendered",
                reason_code=None,
                reason_detail=None,
                rendered=True,
                slots=[],
            ),
            record.coverage_row(
                talent_id="T_ATTACK",
                name="Attack",
                source="base",
                status="excluded",
                reason_code="hidden_always",
                reason_detail="first pass",
                rendered=False,
                slots=[],
            ),
        ]
        counts = record.reconcile_coverage(rows)
        self.assertEqual(counts["candidate_count"], 2)
        self.assertEqual(counts["rendered"], 1)
        self.assertEqual(counts["excluded"], 1)
        self.assertTrue(counts["reconciled"])

    def test_unknown_status_rejected(self):
        with self.assertRaises(ValueError):
            record.reconcile_coverage([{"status": "bogus"}])

    def test_t_attack_coverage_row(self):
        row = cli._coverage_row_for_excluded(
            "T_ATTACK", {"name": "Attack", "hide": "always"}
        )
        self.assertEqual(row["talent_id"], "T_ATTACK")
        self.assertEqual(row["status"], "excluded")
        self.assertEqual(row["reason_code"], "hidden_always")
        self.assertFalse(row["description_rendered"])

    def test_resolved_and_unresolved_counts(self):
        row = record.coverage_row(
            talent_id="T_A",
            name="A",
            source="base",
            status="rendered_partial",
            reason_code=None,
            reason_detail=None,
            rendered=True,
            slots=[
                {"status": "correlated"},
                {"status": "static", "kind": "text"},
                {"status": "sampled"},
            ],
        )
        self.assertEqual(row["slot_count"], 3)
        self.assertEqual(row["resolved_slots"], 2)
        self.assertEqual(row["unresolved_slots"], 1)


class OutputShapeTests(unittest.TestCase):
    def test_manifest_reconciles_and_publishes_excluded_row(self):
        rows = [
            record.coverage_row(
                talent_id="T_A",
                name="A",
                source="base",
                status="rendered",
                reason_code=None,
                reason_detail=None,
                rendered=True,
                slots=[{"status": "correlated"}],
            ),
            record.coverage_row(
                talent_id="T_ATTACK",
                name="Attack",
                source="base",
                status="excluded",
                reason_code="hidden_always",
                reason_detail="first pass",
                rendered=False,
                slots=[],
            ),
        ]
        with tempfile.TemporaryDirectory(prefix="ts-output-") as tmp:
            out = Path(tmp)
            manifest = cli._write_outputs(
                out_dir=out,
                coverage_rows=rows,
                talent_records=[],
                manifest_base={"selected_talents": ["T_A"]},
            )
            lines = (out / "coverage.jsonl").read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 2)
            self.assertEqual(
                lines,
                [record.canonical_line(row).rstrip("\n") for row in rows],
            )
            self.assertEqual(manifest["counts"]["candidate_count"], 2)
            self.assertEqual(manifest["counts"]["rendered"], 1)
            self.assertEqual(manifest["counts"]["excluded"], 1)
            self.assertTrue(manifest["counts"]["reconciled"])
            self.assertEqual(
                manifest["excluded_rows"],
                [
                    {
                        "talent_id": "T_ATTACK",
                        "status": "excluded",
                        "reason_code": "hidden_always",
                        "reason_detail": "first pass",
                    }
                ],
            )
            self.assertEqual(json.loads((out / "manifest.json").read_text()), manifest)


class AdjudicationFixtureTests(unittest.TestCase):
    def setUp(self):
        self.fixture = json.loads(ADJUDICATION.read_text(encoding="utf-8"))

    def test_fixture_covers_prototype_set_and_totals(self):
        self.assertEqual(sorted(self.fixture["talent_set"]), sorted(cli.PROTOTYPE_TALENTS))
        slots = [
            slot
            for talent in self.fixture["talents"].values()
            for slot in talent["expected_slots"]
        ]
        self.assertEqual(len(slots), 33)
        self.assertEqual(sum(1 for slot in slots if slot["status"] == "correlated"), 13)
        self.assertEqual(
            sum(1 for slot in slots if slot["status"] == "sampled"), 18
        )
        self.assertEqual(
            sum(
                1
                for slot in slots
                if slot["status"] == "static" and slot.get("kind") == "text"
            ),
            2,
        )

    def test_pipeline_correlation_matches_independent_expectations(self):
        # Feed hand-written probe events through the real correlation code, then
        # compare with expectations written separately from the output.  This
        # must not build "actual" rows from the same expectation table it scores.
        contexts = [
            _context("a", [_call("combatTalentScale", 1, 5.6)], [5.0], ["5"]),
            _context("b", [_call("combatTalentScale", 1, 8.7)], [8.0], ["8"]),
        ]
        slots = record.classify_slots("T_PIPE", contexts)
        self.assertEqual(len(slots), 1)
        self.assertEqual(slots[0]["status"], "correlated")
        self.assertEqual(slots[0]["call"], {"fn": "combatTalentScale", "ordinal": 1, "kind": "primitive"})
        self.assertEqual(slots[0]["transform"], ["floor"])

        expected_slot = {
            "format_ordinal": 1,
            "arg_index": 1,
            "kind": "numeric",
            "status": "correlated",
            "fn": "combatTalentScale",
            "ordinal": 1,
            "transform": ["floor"],
        }
        metrics = record.adjudication_metrics(
            [{"talent_id": "T_PIPE", "slots": slots}],
            {"talents": {"T_PIPE": {"expected_slots": [expected_slot]}}},
        )
        self.assertEqual(metrics["actual_correlated"], 1)
        self.assertEqual(metrics["expected_correlated"], 1)
        self.assertEqual(metrics["correct"], 1)
        self.assertEqual(metrics["precision"], 1.0)
        self.assertEqual(metrics["recall"], 1.0)
        self.assertEqual(metrics["wrong"], [])
        self.assertEqual(metrics["missing"], [])

    def test_generated_artifact_adjudication_is_reproducible(self):
        artifact = BACKEND_DIR / "talent_scaling/.artifacts/phase0"
        phase0_path = artifact / "phase0.jsonl"
        manifest_path = artifact / "manifest.json"
        if not phase0_path.exists() or not manifest_path.exists():
            self.skipTest("phase0 artifact has not been generated")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if "adjudication" not in manifest:
            self.skipTest("artifact manifest has no adjudication metrics")
        records = [
            json.loads(line)
            for line in phase0_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        metrics = record.adjudication_metrics(records, self.fixture)
        for key in (
            "actual_correlated",
            "expected_correlated",
            "correct",
            "precision",
            "recall",
            "resolution_checked",
            "resolution_matches",
            "resolution_accuracy",
        ):
            self.assertEqual(metrics[key], manifest["adjudication"][key], key)

    def test_scale_promotion_is_unadjudicated_not_wrong(self):
        records = [
            {
                "talent_id": "T_X",
                "slots": [
                    {
                        "format_ordinal": 1,
                        "arg_index": 1,
                        "status": "correlated",
                        "call": {"fn": "combatTalentScale", "ordinal": 1, "kind": "primitive"},
                        "transform": ["scale:3/2"],
                    }
                ],
            }
        ]
        fixture = {
            "talents": {
                "T_X": {
                    "expected_slots": [
                        {
                            "format_ordinal": 1,
                            "arg_index": 1,
                            "status": "sampled",
                            "reason_code": "transform_unsupported",
                            "fn": "combatTalentScale",
                            "ordinal": 1,
                        }
                    ]
                }
            }
        }
        metrics = record.adjudication_metrics(records, fixture)
        self.assertEqual(metrics["correct"], 0)
        self.assertEqual(metrics["unadjudicated"], 1)
        self.assertEqual(metrics["wrong"], [])
        self.assertEqual(metrics["precision"], 1.0)

    def test_wrong_attribution_is_counted(self):
        records = []
        for talent_id, talent in self.fixture["talents"].items():
            slots = []
            for slot in talent["expected_slots"]:
                item = dict(slot)
                if talent_id == "T_FLAME" and slot["status"] == "correlated":
                    item["call"] = {"fn": "combatTalentSpellDamage", "ordinal": 99}
                    item["transform"] = ["identity"]
                    item["status"] = "correlated"
                elif slot["status"] == "correlated":
                    item["call"] = {"fn": slot["fn"], "ordinal": slot["ordinal"]}
                    item["transform"] = list(slot["transform"])
                else:
                    item["call"] = None
                    item["transform"] = None
                slots.append(item)
            records.append({"talent_id": talent_id, "slots": slots})
        metrics = record.adjudication_metrics(records, self.fixture)
        self.assertLess(metrics["precision"], 1.0)
        self.assertEqual(len(metrics["wrong"]), 1)


class Phase1ValidationTests(unittest.TestCase):
    def test_expected_transform_maps_decimal_scale(self):
        self.assertEqual(
            validate._expected_transform_names(["* 1.5", "%0.1f rounding"]),
            {"scale:3/2"},
        )
        self.assertEqual(
            validate._expected_transform_names(["/ 12"]), {"scale:1/12"}
        )
        self.assertEqual(
            validate._expected_transform_names(["*100"]), {"mul100"}
        )
        self.assertEqual(
            validate._expected_transform_names(["+8"]), {"offset:8"}
        )
        self.assertEqual(
            validate._expected_transform_names(["- 2"]), {"offset:-2"}
        )
        self.assertEqual(
            validate._expected_transform_names(["+ 0.5"]), {"offset:1/2"}
        )

    def _write_artifacts(self, tmp: Path, records, manifest=None) -> Path:
        artifact = tmp / "artifact"
        artifact.mkdir()
        payload = "".join(record.canonical_line(row) for row in records)
        (artifact / "phase0.jsonl").write_text(payload, encoding="utf-8")
        if manifest is not None:
            (artifact / "manifest.json").write_text(
                json.dumps(manifest), encoding="utf-8"
            )
        return artifact

    def _fixture(self, slots, talent_id="T_X"):
        return {"talents": [{"talent_id": talent_id, "slots": slots}]}

    def _slot(
        self,
        ordinal,
        status,
        spec="%d",
        format_string=None,
        arg_index=None,
        call=None,
        transform=None,
        depends_on=None,
    ):
        slot = {
            "slot_id": f"T_X:{ordinal - 1}",
            "arg_index": ordinal if arg_index is None else arg_index,
            "status": status,
            "format": format_string if format_string is not None else f"value {spec}",
            "display": {"spec": spec},
        }
        if call is not None:
            slot["call"] = call
        if transform is not None:
            slot["transform"] = transform
        if depends_on is not None:
            slot["depends_on"] = depends_on
        return slot

    def test_exact_match_fixture_pair(self):
        fixture = self._fixture(
            [
                {"ordinal": 1, "expected_status": "correlated", "expected_token": "%d%%"},
                {"ordinal": 2, "expected_status": "correlated", "expected_token": "%0.1f"},
            ]
        )
        with tempfile.TemporaryDirectory(prefix="ts-validate-") as tmp:
            artifact = self._write_artifacts(
                Path(tmp),
                [
                    {
                        "talent_id": "T_X",
                        "slots": [
                            self._slot(1, "correlated", "%d", "value %d%%"),
                            self._slot(2, "correlated", "%0.1f", "value %0.1f"),
                        ],
                    }
                ],
            )
            report = validate.build_report(artifacts_dir=artifact, adjudication=fixture)
        self.assertEqual(report["precision"], 1.0)
        self.assertEqual(report["recall"], 1.0)
        self.assertEqual(report["counts"]["matched"], 2)
        self.assertEqual(report["counts"]["actual_correlated"], 2)
        self.assertEqual(report["counts"]["expected_correlated"], 2)
        self.assertEqual(report["wrong_attributions"], [])
        self.assertEqual(report["status_agreement"]["matched"], 2)
        self.assertEqual(report["token_agreement"]["matched"], 2)

    def test_sampled_policy_disagreement_is_not_a_wrong_attribution(self):
        expression = "self:combatTalentScale(t, 1, 2)"
        fixture = self._fixture(
            [
                {
                    "ordinal": 1,
                    "expected_status": "correlated",
                    "expected_token": "%d",
                    "expected_expression": expression,
                    "expected_transform": ["%d truncation"],
                },
                {
                    "ordinal": 2,
                    "expected_status": "sampled",
                    "expected_token": "%d",
                    "expected_expression": expression,
                    "expected_transform": ["%d truncation"],
                },
            ]
        )
        call = {"fn": "combatTalentScale", "ordinal": 1, "kind": "primitive"}
        with tempfile.TemporaryDirectory(prefix="ts-validate-") as tmp:
            artifact = self._write_artifacts(
                Path(tmp),
                [
                    {
                        "talent_id": "T_X",
                        "slots": [
                            self._slot(1, "correlated", call=call, transform=["identity"]),
                            self._slot(
                                2,
                                "correlated",
                                call=call,
                                transform=["identity"],
                                depends_on=["psi"],
                            ),
                        ],
                    }
                ],
            )
            report = validate.build_report(artifacts_dir=artifact, adjudication=fixture)
        self.assertEqual(report["counts"]["matched"], 2)
        self.assertEqual(report["attribution_precision"], 1.0)
        self.assertEqual(report["status_precision"], 0.5)
        self.assertEqual(report["recall"], 1.0)
        self.assertEqual(report["wrong_attributions"], [])
        self.assertEqual(report["policy_disagreement"]["count"], 1)
        disagreement = report["policy_disagreement"]["slots"][0]
        self.assertEqual((disagreement["talent_id"], disagreement["ordinal"]), ("T_X", 2))
        self.assertEqual(disagreement["reason"], "expected_sampled")
        self.assertIn("psi", disagreement["reason_detail"])

    def test_attribution_mismatch_is_a_wrong_attribution(self):
        fixture = self._fixture(
            [
                {
                    "ordinal": 1,
                    "expected_status": "correlated",
                    "expected_token": "%d",
                    "expected_expression": "self:combatTalentSpellDamage(t, 10, 20)",
                    "expected_transform": ["%d truncation"],
                }
            ]
        )
        with tempfile.TemporaryDirectory(prefix="ts-validate-") as tmp:
            artifact = self._write_artifacts(
                Path(tmp),
                [
                    {
                        "talent_id": "T_X",
                        "slots": [
                            self._slot(
                                1,
                                "correlated",
                                call={"fn": "combatTalentScale", "ordinal": 1, "kind": "primitive"},
                                transform=["identity"],
                            )
                        ],
                    }
                ],
            )
            report = validate.build_report(artifacts_dir=artifact, adjudication=fixture)
        self.assertEqual(report["attribution_precision"], 0.0)
        self.assertEqual(report["status_precision"], 1.0)
        self.assertEqual(report["recall"], 0.0)
        self.assertEqual(len(report["wrong_attributions"]), 1)
        self.assertEqual(report["counts"]["missed_correlated"], 1)
        self.assertEqual(report["missed_correlated"][0]["reason"], "attribution_mismatch")

    def test_transform_matching_normalizes_whitespace_and_case(self):
        fixture = self._fixture(
            [
                {
                    "ordinal": 1,
                    "expected_status": "correlated",
                    "expected_token": "%d%%",
                    "expected_expression": "100 * self:combatTalentWeaponDamage(t, 0.7, 1.5)",
                    "expected_transform": ["* 100", "%d truncation"],
                }
            ]
        )
        with tempfile.TemporaryDirectory(prefix="ts-validate-") as tmp:
            artifact = self._write_artifacts(
                Path(tmp),
                [
                    {
                        "talent_id": "T_X",
                        "slots": [
                            self._slot(
                                1,
                                "correlated",
                                spec="%d%%",
                                call={"fn": "combatTalentWeaponDamage", "ordinal": 1, "kind": "primitive"},
                                transform=["mul100"],
                            )
                        ],
                    }
                ],
            )
            report = validate.build_report(artifacts_dir=artifact, adjudication=fixture)
        self.assertEqual(report["attribution_precision"], 1.0)
        self.assertEqual(report["wrong_attributions"], [])

    def test_warnings_name_artifact_talent_and_duplicate_ordinals(self):
        fixture = self._fixture(
            [{"ordinal": 1, "expected_status": "correlated", "expected_token": "%d"}],
            talent_id="T_X",
        )
        with tempfile.TemporaryDirectory(prefix="ts-validate-") as tmp:
            artifact = self._write_artifacts(
                Path(tmp),
                [
                    {
                        "talent_id": "T_X",
                        "slots": [
                            self._slot(1, "correlated"),
                            self._slot(1, "correlated"),
                        ],
                    },
                    {
                        "talent_id": "T_Y",
                        "slots": [
                            self._slot(
                                1,
                                "correlated",
                                call={"fn": "combatTalentScale", "ordinal": 1, "kind": "primitive"},
                                transform=["identity"],
                            )
                        ],
                    },
                    {
                        "talent_id": "T_Y",
                        "slots": [
                            self._slot(
                                1,
                                "correlated",
                                call={"fn": "combatTalentScale", "ordinal": 1, "kind": "primitive"},
                                transform=["identity"],
                            )
                        ],
                    },
                ],
            )
            report = validate.build_report(artifacts_dir=artifact, adjudication=fixture)
        codes = [warning["code"] for warning in report["warnings"]]
        self.assertIn("duplicate_actual_ordinal", codes)
        self.assertIn("artifact_talent_absent_from_fixture", codes)
        self.assertIn("duplicate_artifact_talent", codes)
        self.assertEqual(report["counts"]["actual_correlated"], 2)
        self.assertEqual(len(report["wrong_attributions"]), 1)
        self.assertEqual(report["wrong_attributions"][0]["reason"], "talent_absent_from_fixture")

    def test_fewer_actual_slots_are_missed_not_fuzzy_matched(self):
        fixture = self._fixture(
            [
                {"ordinal": 1, "expected_status": "correlated", "expected_token": "%d"},
                {"ordinal": 2, "expected_status": "correlated", "expected_token": "%d"},
            ]
        )
        with tempfile.TemporaryDirectory(prefix="ts-validate-") as tmp:
            artifact = self._write_artifacts(
                Path(tmp),
                [{"talent_id": "T_X", "slots": [self._slot(1, "correlated")]}],
            )
            report = validate.build_report(artifacts_dir=artifact, adjudication=fixture)
        self.assertEqual(report["counts"]["matched"], 1)
        self.assertEqual(report["counts"]["actual_correlated"], 1)
        self.assertEqual(report["counts"]["expected_correlated"], 2)
        self.assertEqual(report["precision"], 1.0)
        self.assertEqual(report["recall"], 0.5)
        self.assertEqual(len(report["missed_correlated"]), 1)
        missed = report["missed_correlated"][0]
        self.assertEqual(missed["ordinal"], 2)
        self.assertEqual(missed["reason"], "missing_slot")

    def test_token_normalizes_whitespace_and_numeric_formatting(self):
        fixture = self._fixture(
            [
                {
                    "ordinal": 1,
                    "expected_status": "correlated",
                    "expected_token": "  %0.1f ",
                }
            ]
        )
        with tempfile.TemporaryDirectory(prefix="ts-validate-") as tmp:
            artifact = self._write_artifacts(
                Path(tmp),
                [
                    {
                        "talent_id": "T_X",
                        "slots": [
                            self._slot(1, "correlated", "%0.1f", "value %.1f"),
                        ],
                    }
                ],
            )
            report = validate.build_report(artifacts_dir=artifact, adjudication=fixture)
        self.assertEqual(report["precision"], 1.0)
        self.assertEqual(report["recall"], 1.0)
        self.assertEqual(report["token_agreement"]["matched"], 1)
        self.assertEqual(validate.normalize_token("%0.1f"), validate.normalize_token("%.1f"))

    def test_unresolved_expectations_stay_out_of_status_checks_but_count_when_correlated(self):
        fixture = self._fixture(
            [
                {"ordinal": 1, "expected_status": "correlated", "expected_token": "%d"},
                {"ordinal": 2, "expected_status": "unresolved", "expected_token": "%s"},
            ]
        )
        with tempfile.TemporaryDirectory(prefix="ts-validate-") as tmp:
            artifact = self._write_artifacts(
                Path(tmp),
                [
                    {
                        "talent_id": "T_X",
                        "slots": [
                            self._slot(1, "correlated"),
                            self._slot(2, "correlated", "%s", "name %s"),
                        ],
                    }
                ],
            )
            report = validate.build_report(artifacts_dir=artifact, adjudication=fixture)
        self.assertEqual(report["counts"]["actual_correlated"], 2)
        self.assertEqual(report["counts"]["expected_correlated"], 1)
        self.assertEqual(report["counts"]["unexpected_correlated"], 1)
        self.assertEqual(report["unexpected_correlated"]["count"], 1)
        self.assertEqual(report["precision"], 0.5)
        self.assertEqual(report["status_precision"], 0.5)
        self.assertEqual(report["recall"], 1.0)
        self.assertEqual(report["counts"]["unresolved"], 1)
        self.assertEqual(report["unresolved"]["count"], 1)
        self.assertEqual(report["status_agreement"]["checked"], 1)
        self.assertEqual(report["token_agreement"]["checked"], 1)
        self.assertEqual(len(report["wrong_attributions"]), 1)
        self.assertEqual(report["wrong_attributions"][0]["reason"], "unexpected_correlated")

    def test_report_output_is_json_safe(self):
        fixture = self._fixture(
            [{"ordinal": 1, "expected_status": "correlated", "expected_token": "%d"}]
        )
        with tempfile.TemporaryDirectory(prefix="ts-validate-") as tmp:
            artifact = self._write_artifacts(
                Path(tmp),
                [{"talent_id": "T_X", "slots": [self._slot(1, "correlated")]}],
            )
            report = validate.build_report(artifacts_dir=artifact, adjudication=fixture)
            report["probe"] = float("nan")
            path = validate.write_report(report, Path(tmp) / "out")
            loaded = json.loads(path.read_text(encoding="utf-8"))
            json.dumps(loaded, allow_nan=False)
        self.assertEqual(loaded["probe"], "nan")
        self.assertEqual(loaded["precision"], 1.0)

    def test_cli_exit_code_is_one_when_precision_or_recall_is_undefined(self):
        fixture = {"talents": [{"talent_id": "T_X", "slots": []}]}
        with tempfile.TemporaryDirectory(prefix="ts-validate-") as tmp:
            artifact = self._write_artifacts(Path(tmp), [])
            adjudication = Path(tmp) / "adjudication.json"
            adjudication.write_text(json.dumps(fixture), encoding="utf-8")
            code = cli.main(
                [
                    "adjudicate",
                    "--artifacts",
                    str(artifact),
                    "--adjudication",
                    str(adjudication),
                    "--out",
                    str(Path(tmp) / "out"),
                ]
            )
        self.assertEqual(code, 1)

    def test_adjudicate_parser_accepts_acceptance_shape(self):
        parser = cli.build_parser()
        args = parser.parse_args(
            [
                "adjudicate",
                "--artifacts",
                "artifact",
                "--adjudication",
                "fixture.json",
                "--out",
                "report",
            ]
        )
        self.assertEqual(args.command, "adjudicate")
        self.assertEqual(args.artifacts, "artifact")
        self.assertEqual(args.adjudication, "fixture.json")
        self.assertEqual(args.out, "report")


class LuaSpecTests(unittest.TestCase):
    @unittest.skipUnless(LUAJIT, "luajit is not installed")
    def test_trace_spec_passes_without_engine(self):
        result = subprocess.run(
            [LUAJIT, str(SPEC)],
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("0 failed", result.stdout)


class CliShapeTests(unittest.TestCase):
    def test_deterministic_pairs_defaults_on_for_all_runs(self):
        self.assertTrue(cli.resolve_deterministic_pairs(None, True))
        self.assertFalse(cli.resolve_deterministic_pairs(None, False))
        self.assertTrue(cli.resolve_deterministic_pairs(True, False))
        self.assertFalse(cli.resolve_deterministic_pairs(False, True))

    def test_parser_has_deterministic_pairs_opt_out(self):
        parser = cli.build_parser()
        default = parser.parse_args(["extract", "--all"])
        self.assertIsNone(default.deterministic_pairs)
        opted_out = parser.parse_args(["extract", "--all", "--no-deterministic-pairs"])
        self.assertIs(opted_out.deterministic_pairs, False)
        opted_in = parser.parse_args(["extract", "--talent", "T_X", "--deterministic-pairs"])
        self.assertIs(opted_in.deterministic_pairs, True)

    def test_parser_accepts_acceptance_shape(self):
        parser = cli.build_parser()
        args = parser.parse_args(
            [
                "extract",
                "--talent",
                "T_THICK_SKIN",
                "--talent",
                "T_FLAME",
                "--tome-root",
                "/tmp/tome",
                "--out",
                "backend/talent_scaling/.artifacts/phase0",
            ]
        )
        self.assertEqual(args.command, "extract")
        self.assertEqual(args.talent, ["T_THICK_SKIN", "T_FLAME"])
        self.assertEqual(args.tome_root, "/tmp/tome")

    def test_phase0_contexts_are_distinct_and_isolated(self):
        contexts = cli.build_contexts("phase0")
        self.assertEqual(len(contexts), 9)
        self.assertEqual(len({ctx["context_id"] for ctx in contexts}), 9)
        for context in contexts:
            self.assertIn(":phase0:", context["record_key"])
            self.assertIn(":phase0:", context["plain_key"])
            self.assertTrue(context["record_key"].startswith("record:"))
            self.assertTrue(context["plain_key"].startswith("plain:"))
            self.assertNotEqual(context["record_key"], context["plain_key"])

    def test_phase0_grid_matches_phase0_derived_payload(self):
        phase0 = cli.build_contexts("phase0")
        expected_derived = {
            "physicalpower",
            "spellpower",
            "mindpower",
            "steampower",
            "physical_crit",
            "spell_crit",
            "mind_crit",
            "physical_save",
            "spell_save",
            "mental_save",
            "psi",
            "max_psi",
            "paradox",
            "max_paradox",
        }
        for context in phase0:
            self.assertEqual(set(context["derived"]), expected_derived)
        baseline = cli.build_contexts("baseline")[0]
        self.assertIn("steam", baseline["derived"])
        self.assertIn("max_steam", baseline["derived"])
        self.assertIn("shield_block", baseline["derived"])

    def test_baseline_grid_has_33_one_factor_contexts(self):
        contexts = cli.build_contexts()
        self.assertEqual(len(contexts), 33)
        ids = [ctx["context_id"] for ctx in contexts]
        self.assertEqual(len(set(ids)), 33)
        self.assertEqual(ids[0], "baseline")
        for expected in (
            "effective-1", "effective-3", "effective-5",
            "raw-0", "raw-1", "raw-5",
            "mastery-1.0", "mastery-1.3",
            "str-10", "str-100", "dex-10", "dex-100",
            "mag-10", "mag-100", "wil-10", "wil-100",
            "cun-10", "cun-100", "con-10", "con-100",
            "physicalpower-100", "spellpower-100", "mindpower-100",
            "effective-1.5", "effective-2.5", "effective-3.5", "effective-4.5",
            "player-level-1", "player-level-10", "player-level-50",
            "stress-powers", "stress-stats",
        ):
            self.assertIn(expected, ids)
        hashes = [ctx["context_hash"] for ctx in contexts]
        self.assertEqual(len(set(hashes)), 33)
        self.assertEqual(hashes, [cli.build_contexts()[i]["context_hash"] for i in range(33)])

    def test_context_keys_include_grid_and_separate_cache_modes(self):
        baseline = cli.build_contexts("baseline")
        phase0 = cli.build_contexts("phase0")
        self.assertEqual(len({ctx["record_key"] for ctx in baseline}), 33)
        self.assertEqual(len({ctx["plain_key"] for ctx in baseline}), 33)
        for context in baseline + phase0:
            self.assertNotEqual(context["record_key"], context["plain_key"])
            self.assertIn(context["context_id"], context["record_key"])
        self.assertTrue(all(":baseline:" in ctx["record_key"] for ctx in baseline))
        self.assertTrue(all(":phase0:" in ctx["record_key"] for ctx in phase0))


class DisplayFormattingTests(unittest.TestCase):
    def test_format_rounding_classification(self):
        cases = [
            ("%d", 12.9, "12", "truncate"),
            ("%d", 5.0, "5", "none"),
            ("%05d", 42, "00042", "pad_only"),
            ("%+d", 7, "+7", "pad_only"),
            ("%0.2f", 3.14159, "3.14", "round_half_even"),
            ("%0.0f", 2.5, "2", "round_half_even"),
            ("%0.0f", 2.5, "3", "round_half_up"),
            ("%0.2f", 3.14159, "3.99", "unknown"),
            ("%s", "fire", "fire", "none"),
            ("%s", 3.0, "3", "none"),
        ]
        for spec, arg, token, expected in cases:
            self.assertEqual(
                record.classify_format_rounding(spec, arg, token), expected, (spec, arg, token)
            )
            self.assertIn(expected, record.FORMAT_ROUNDING_VALUES)
        self.assertEqual(
            [directive["text"] for directive in record.parse_directives("%d%% %s")],
            ["%d", "%s"],
        )
        self.assertEqual(record.lua_format("%d%%", 12.9), "12%")

    def test_lua_format_percent_s_matches_lua_tostring(self):
        self.assertEqual(record.lua_format("%s", 3.0), "3")
        self.assertEqual(record.lua_format("%s", 3.5), "3.5")
        display = record.display_metadata(
            [{"context_id": "a", "arg_value": 3.0, "span": {"token": "3"}}],
            {"a": "%s"},
        )
        self.assertTrue(display["verified"], display)

    def test_display_spec_literal_must_match_the_format_context(self):
        missing_percent = {
            "context_id": "a",
            "arg_index": 1,
            "arg_value": 12.0,
            "span": {"token": "12"},
            "format": {"format": "value %d", "ordinal": 1},
        }
        display = record.display_metadata([missing_percent], {"a": "%d%%"})
        self.assertFalse(display["verified"], display)
        self.assertIn("a", display["mismatches"])

        unexpected_percent = dict(missing_percent)
        unexpected_percent["format"] = {"format": "value %d%%", "ordinal": 1}
        display = record.display_metadata([unexpected_percent], {"a": "%d"})
        self.assertFalse(display["verified"], display)
        self.assertIn("a", display["mismatches"])

    def test_token_mismatch_marks_slot_sampled(self):
        contexts = [
            _context("a", [_call("combatTalentScale", 1, 5.0)], [5.0], ["6"]),
            _context("b", [_call("combatTalentScale", 1, 8.0)], [8.0], ["8"]),
        ]
        slots = record.classify_slots("T_X", contexts)
        self.assertEqual(slots[0]["status"], "sampled")
        self.assertEqual(slots[0]["reason_code"], "token_mismatch")
        self.assertFalse(slots[0]["display"]["verified"])

    def test_integer_transforms_collapse_to_identity(self):
        # An integer-valued call result makes identity/floor/ceil/round equal:
        # the argument equals the call result, so the transform is cosmetic.
        contexts = [
            _context("a", [_call("combatTalentScale", 1, 5.0)], [5.0], ["5"]),
            _context("b", [_call("combatTalentScale", 1, 8.0)], [8.0], ["8"]),
        ]
        slots = record.classify_slots("T_X", contexts)
        slot = slots[0]
        self.assertEqual(slot["status"], "correlated")
        self.assertEqual(slot["call"], {"fn": "combatTalentScale", "ordinal": 1, "kind": "primitive"})
        self.assertEqual(slot["transform"], ["identity"])
        transforms = {item["transform"] for item in slot["transform_candidates"]}
        self.assertEqual(transforms, {"ceil", "floor", "identity", "round"})
        self.assertEqual(slot["display"]["format_rounding_summary"], "none")

    def test_floor_round_tie_stays_sampled_with_candidates(self):
        contexts = [
            _context("a", [_call("combatTalentScale", 1, 5.1)], [5.0], ["5"]),
            _context("b", [_call("combatTalentScale", 1, 7.1)], [7.0], ["7"]),
        ]
        slots = record.classify_slots("T_X", contexts)
        slot = slots[0]
        self.assertEqual(slot["status"], "sampled")
        self.assertEqual(slot["reason_code"], "ambiguous_transform")
        transforms = {item["transform"] for item in slot["transform_candidates"]}
        self.assertEqual(transforms, {"floor", "round"})


class TargetedContextTests(unittest.TestCase):
    def test_resource_and_referenced_axes_follow_observations(self):
        pass_one = cli.build_contexts()
        observations = [
            {"fn": "getPsi", "args": []},
            {"fn": "getTalentLevel", "args": ["T_OTHER"]},
        ]
        targeted = cli.build_targeted_contexts("T_X", pass_one, observations, [])
        ids = {context["context_id"] for context in targeted}
        self.assertIn("T_X:resource-psi-low", ids)
        self.assertIn("T_X:resource-psi-high", ids)
        self.assertIn("T_X:ref-T_OTHER-0", ids)
        self.assertIn("T_X:ref-T_OTHER-5", ids)
        self.assertFalse(any("steam" in context_id for context_id in ids))
        self.assertLessEqual(len(targeted), 20)

    def test_interior_points_only_for_varying_axes(self):
        pass_one = cli.build_contexts()
        slots = [
            {
                "values": {
                    "baseline": "1",
                    "effective-1": "2",
                    "effective-3": "3",
                    "effective-5": "4",
                }
            }
        ]
        targeted = cli.build_targeted_contexts("T_X", pass_one, [], slots)
        ids = {context["context_id"] for context in targeted}
        self.assertIn("T_X:interior-effective", ids)
        self.assertNotIn("T_X:interior-str", ids)

    def test_context_hash_ignores_context_id_and_pass(self):
        contexts = cli.build_contexts()
        first = dict(contexts[0])
        second = dict(contexts[0])
        second["context_id"] = "other-id"
        second["pass"] = "targeted"
        self.assertEqual(cli._context_hash(first), cli._context_hash(second))

    def test_targeted_contexts_skip_semantic_pass_one_duplicates(self):
        pass_one = cli.build_contexts()
        duplicate = dict(pass_one[0])
        duplicate["context_id"] = "already-observed"
        duplicate["pass"] = "targeted"
        duplicate["effective_level"] = 4.0
        pass_one.append(duplicate)
        slots = [
            {
                "values": {
                    "baseline": "0",
                    "effective-1": "1",
                    "effective-3": "3",
                    "effective-5": "5",
                }
            }
        ]
        targeted = cli.build_targeted_contexts("T_X", pass_one, [], slots)
        ids = {context["context_id"] for context in targeted}
        self.assertNotIn("T_X:interior-effective", ids)

    def test_targeted_cap_drops_the_21st_context(self):
        pass_one = cli.build_contexts()
        observations = [
            {"fn": "getParadox", "args": []},
            {"fn": "getPsi", "args": []},
            {"fn": "getSteam", "args": []},
            {"fn": "getShieldBlock", "args": []},
        ] + [{"fn": "getTalentLevel", "args": [f"T_REF{i}"]} for i in range(10)]
        varied_ids = [
            "effective-1",
            "effective-3",
            "effective-5",
            "raw-0",
            "raw-1",
            "raw-5",
            "mastery-1.0",
            "mastery-1.3",
            "str-10",
            "str-100",
            "dex-10",
            "dex-100",
            "mag-10",
            "mag-100",
            "wil-10",
            "wil-100",
            "cun-10",
            "cun-100",
            "con-10",
            "con-100",
            "physicalpower-100",
            "spellpower-100",
            "mindpower-100",
        ]
        values = {"baseline": "baseline"}
        values.update({context_id: context_id for context_id in varied_ids})
        slots = [{"values": values}]
        targeted = cli.build_targeted_contexts("T_X", pass_one, observations, slots)
        self.assertEqual(len(targeted), 20)
        ids = [context["context_id"] for context in targeted]
        self.assertIn("T_X:resource-paradox-low", ids)
        self.assertIn("T_X:resource-steam-high", ids)
        self.assertIn("T_X:interior-str", ids)
        self.assertEqual(ids[-1], "T_X:interior-str")
        self.assertNotIn("T_X:interior-dex", ids)
        self.assertNotIn("T_X:ref-T_REF9-0", ids)


class ContextArtifactTests(unittest.TestCase):
    def test_contexts_json_and_manifest_hashes(self):
        contexts = cli.build_contexts()
        rows = [
            record.coverage_row(
                talent_id="T_A",
                name="A",
                source="base",
                status="rendered",
                reason_code=None,
                reason_detail=None,
                rendered=True,
                slots=[{"status": "correlated"}, {"status": "sampled", "reason_code": "token_mismatch"}],
            )
        ]
        with tempfile.TemporaryDirectory(prefix="ts-contexts-") as tmp:
            out = Path(tmp)
            targeted = [
                {"context_id": "T_A:interior-effective", "context_hash": "targeted-a"},
                {"context_id": "T_A:resource-psi-low", "context_hash": "targeted-b"},
            ]
            manifest = cli._write_outputs(
                out_dir=out,
                coverage_rows=rows,
                talent_records=[{"talent_id": "T_A", "slots": rows[0].get("slots") or [
                    {"status": "correlated"},
                    {"status": "sampled", "reason_code": "token_mismatch"},
                ]}],
                manifest_base={"selected_talents": ["T_A"]},
                contexts=contexts,
                targeted_contexts={"T_A": targeted},
                grid="baseline",
                run_id="run",
            )
            payload = json.loads((out / "contexts.json").read_text(encoding="utf-8"))
            self.assertEqual(payload["grid"], "baseline")
            self.assertEqual(len(payload["contexts"]), 33)
            self.assertEqual(manifest["contexts"]["context_count"], 33)
            self.assertEqual(manifest["contexts"]["context_hashes"]["baseline"], contexts[0]["context_hash"])
            self.assertEqual(manifest["contexts"]["passes"]["pass_one"]["context_count"], 33)
            self.assertEqual(manifest["contexts"]["passes"]["targeted"]["context_count"], 2)
            self.assertEqual(
                manifest["contexts"]["passes"]["targeted"]["context_hashes"]["T_A"],
                {"T_A:interior-effective": "targeted-a", "T_A:resource-psi-low": "targeted-b"},
            )
            expected_grid = record.sha256_bytes(
                record.canonical_dumps(
                    {
                        "pass_one": {
                            context["context_id"]: context["context_hash"]
                            for context in contexts
                        },
                        "targeted": {
                            "T_A": {
                                context["context_id"]: context["context_hash"]
                                for context in targeted
                            }
                        },
                    }
                ).encode("utf-8")
            )
            self.assertEqual(manifest["contexts"]["grid_hash"], expected_grid)
            self.assertEqual(manifest["slots"]["by_status"], {"correlated": 1, "sampled": 1})
            self.assertEqual(manifest["slots"]["by_reason_code"], {"token_mismatch": 1})
            self.assertIn("contexts.json", manifest["hashes"])


class ProbeProtocolTests(unittest.TestCase):
    def test_extract_sends_deterministic_pairs_field(self):
        instance = probe.LuaProbe(
            runtime_dir=Path("/nonexistent"),
            version="1.7.6",
            backend_lua_dir=Path("/nonexistent"),
            scaling_lua_dir=Path("/nonexistent"),
        )
        seen = {}

        def fake_request(op, **fields):
            seen["op"] = op
            seen.update(fields)
            return {}

        instance.request = fake_request
        instance.extract("T_X", [{"context_id": "baseline"}], deterministic_pairs=True)
        self.assertEqual(seen["op"], "extract")
        self.assertEqual(seen["talent"], "T_X")
        self.assertEqual(seen["contexts"], [{"context_id": "baseline"}])
        self.assertIs(seen["deterministic_pairs"], True)

        seen.clear()
        instance.extract("T_X", [])
        self.assertIs(seen["deterministic_pairs"], False)

    def test_startup_failure_reaps_child(self):
        with tempfile.TemporaryDirectory(prefix="ts-probe-") as tmp:
            root = Path(tmp)
            runtime = root / "runtime"
            runtime.mkdir()
            backend = root / "backend"
            backend.mkdir()
            scaling = root / "scaling"
            scaling.mkdir()
            (scaling / "probe.lua").write_text("-- never prints READY\n", encoding="utf-8")
            pidfile = backend / "pid"
            fake = root / "fake-luajit"
            fake.write_text(
                "#!/bin/sh\n"
                f'echo $$ > "{pidfile}"\n'
                "sleep 30\n",
                encoding="utf-8",
            )
            fake.chmod(0o755)
            instance = probe.LuaProbe(
                runtime_dir=runtime,
                version="1.7.6",
                backend_lua_dir=backend,
                scaling_lua_dir=scaling,
                luajit=str(fake),
                startup_timeout=0.5,
                stderr=subprocess.DEVNULL,
            )
            with self.assertRaises(probe.ProbeTimeout):
                instance.start()
            self.assertIsNone(instance.proc)
            self.assertIsNone(instance.reader)

            pid = None
            deadline = time.monotonic() + 2.0
            while time.monotonic() < deadline:
                if pidfile.exists():
                    try:
                        pid = int(pidfile.read_text(encoding="utf-8").strip())
                        break
                    except (OSError, ValueError):
                        pass
                time.sleep(0.01)
            self.assertIsNotNone(pid, "fake probe child never started")
            deadline = time.monotonic() + 2.0
            while time.monotonic() < deadline:
                try:
                    os.kill(pid, 0)
                except ProcessLookupError:
                    break
                time.sleep(0.02)
            else:
                self.fail("probe child process survived startup failure")

    def test_prepare_runtime_layout(self):
        with tempfile.TemporaryDirectory(prefix="ts-runtime-") as tmp:
            root = Path(tmp)
            (root / "game/engines/default/engine").mkdir(parents=True)
            (root / "game/modules/tome/data").mkdir(parents=True)
            (root / "game/thirdparty").mkdir(parents=True)
            (root / "game/modules/tome/init.lua").write_text(
                "version = {1, 7, 6}\n", encoding="utf-8"
            )
            version_dir, version = probe.prepare_runtime(root, root / "runtime")
            self.assertEqual(version, "1.7.6")
            self.assertTrue((version_dir / "engine").is_symlink())
            self.assertTrue((version_dir / "mod").is_symlink())
            self.assertIn("latest_version", (root / "runtime/versions.lua").read_text())


class AddonSupportTests(unittest.TestCase):
    """DLC discovery, overlay, runtime layout, and origin plumbing."""

    def _addon(
        self,
        addons_dir: Path,
        top: str,
        *,
        short_name: str,
        version: str = "1,7,4",
        addon_version: str | None = None,
        for_module: str = "tome",
        nested: bool = True,
    ) -> Path:
        parent = addons_dir / top
        init_dir = parent / top if nested else parent
        init_dir.mkdir(parents=True, exist_ok=True)
        lines = [
            f'short_name = "{short_name}"',
            f'for_module = "{for_module}"',
            f"version = {{{version}}}",
        ]
        if addon_version is not None:
            lines.append(f"addon_version = {{{addon_version}}}")
        (init_dir / "init.lua").write_text("\n".join(lines) + "\n", encoding="utf-8")
        (init_dir / "data.lua").write_text(f"-- {short_name}\n", encoding="utf-8")
        return init_dir

    def _fake_root(self, root: Path, version: str = "1, 7, 6") -> None:
        (root / "game/engines/default/engine").mkdir(parents=True)
        (root / "game/modules/tome/data").mkdir(parents=True)
        (root / "game/thirdparty").mkdir(parents=True)
        (root / "game/modules/tome/init.lua").write_text(
            f"version = {{{version}}}\n", encoding="utf-8"
        )

    def test_discovers_both_addon_layouts(self):
        with tempfile.TemporaryDirectory(prefix="ts-addons-") as tmp:
            root = Path(tmp)
            self._fake_root(root)
            addons_dir = root / "game/addons"
            self._addon(
                addons_dir, "tome-cults", short_name="cults",
                addon_version="1,0,12", nested=True,
            )
            self._addon(
                addons_dir, "tome-possessors", short_name="possessors",
                nested=False,
            )
            found = probe.discover_addons(root)
            self.assertEqual([addon.short_name for addon in found], ["cults", "possessors"])
            self.assertEqual(found[0].addon_key, "cults-1.0.12")
            self.assertEqual(found[0].addon_version, "1.0.12")
            self.assertEqual(found[0].module_version, "1.7.4")
            self.assertEqual(found[1].addon_key, "possessors-1.7.4")
            self.assertIsNone(found[1].addon_version)

    def test_allowlist_and_module_filter(self):
        with tempfile.TemporaryDirectory(prefix="ts-addons-") as tmp:
            root = Path(tmp)
            self._fake_root(root)
            addons_dir = root / "game/addons"
            self._addon(addons_dir, "tome-orcs", short_name="orcs", addon_version="1,1,10")
            self._addon(addons_dir, "tome-unknown", short_name="unknown")
            self._addon(
                addons_dir, "tome-other", short_name="other", for_module="othermod"
            )
            found, skipped = probe.discover_addons_with_skips(root)
            self.assertEqual([addon.short_name for addon in found], ["orcs"])
            reasons = {item["reason"] for item in skipped}
            self.assertIn("not_allowlisted", reasons)
            self.assertIn("wrong_module", reasons)

    def test_version_gate_rejects_incompatible_module(self):
        with tempfile.TemporaryDirectory(prefix="ts-addons-") as tmp:
            root = Path(tmp)
            self._fake_root(root)
            addons_dir = root / "game/addons"
            self._addon(
                addons_dir, "tome-cults", short_name="cults",
                version="1,8,0", addon_version="1,0,12",
            )
            found, skipped = probe.discover_addons_with_skips(root)
            self.assertEqual(found, [])
            self.assertEqual(skipped[0]["reason"], "version_incompatible")
            self.assertTrue(
                probe.versions_compatible("1.7.6", "1.7.4")
            )
            self.assertFalse(probe.versions_compatible("1.7.6", "1.8.0"))
            self.assertFalse(probe.versions_compatible("1.7.6", "2.0.0"))

    def test_sorted_load_order_and_manifest_fields(self):
        with tempfile.TemporaryDirectory(prefix="ts-addons-") as tmp:
            root = Path(tmp)
            self._fake_root(root)
            addons_dir = root / "game/addons"
            self._addon(addons_dir, "tome-possessors", short_name="possessors", nested=False)
            self._addon(addons_dir, "tome-orcs", short_name="orcs", addon_version="1,1,10")
            self._addon(
                addons_dir, "tome-ashes-urhrok", short_name="ashes-urhrok",
                addon_version="1,1,4",
            )
            found = probe.discover_addons(root)
            self.assertEqual(
                [addon.addon_key for addon in found],
                ["ashes-urhrok-1.1.4", "orcs-1.1.10", "possessors-1.7.4"],
            )
            self.assertEqual([addon.load_index for addon in found], [0, 1, 2])
            entry = found[0].manifest_entry()
            for key in (
                "addon_id",
                "addon_key",
                "dir_name",
                "addon_version",
                "module_version",
                "content_hash",
                "load_index",
            ):
                self.assertIn(key, entry)
            self.assertEqual(entry["addon_id"], "ashes-urhrok")
            self.assertTrue(entry["content_hash"].startswith("sha256:"))
            self.assertEqual(len(entry["content_hash"]), len("sha256:") + 64)
            self.assertEqual(
                entry["content_hash"], found[0].manifest_entry()["content_hash"]
            )

    def test_content_hash_is_deterministic_across_roots(self):
        with tempfile.TemporaryDirectory(prefix="ts-addons-a-") as a, \
                tempfile.TemporaryDirectory(prefix="ts-addons-b-") as b:
            roots = []
            for tmp in (a, b):
                root = Path(tmp)
                self._fake_root(root)
                self._addon(
                    root / "game/addons", "tome-cults", short_name="cults",
                    addon_version="1,0,12",
                )
                roots.append(probe.discover_addons(root)[0])
            self.assertEqual(roots[0].content_hash, roots[1].content_hash)

    def test_prepare_runtime_base_only_default(self):
        with tempfile.TemporaryDirectory(prefix="ts-runtime-") as tmp:
            root = Path(tmp)
            self._fake_root(root)
            version_dir, version = probe.prepare_runtime(root, root / "runtime")
            self.assertEqual(version, "1.7.6")
            self.assertEqual(list((root / "runtime/dlc").iterdir()), [])
            versions = (root / "runtime/versions.lua").read_text()
            self.assertNotIn("-1.", versions)

    def test_prepare_runtime_links_addons_in_sorted_order(self):
        with tempfile.TemporaryDirectory(prefix="ts-runtime-") as tmp:
            root = Path(tmp)
            self._fake_root(root)
            addons_dir = root / "game/addons"
            self._addon(addons_dir, "tome-possessors", short_name="possessors", nested=False)
            self._addon(addons_dir, "tome-cults", short_name="cults", addon_version="1,0,12")
            addons = probe.discover_addons(root)
            probe.prepare_runtime(root, root / "runtime", addons=addons)
            dlc = root / "runtime/dlc"
            self.assertEqual(
                sorted(path.name for path in dlc.iterdir()),
                ["tome-cults-1.0.12", "tome-possessors-1.7.4"],
            )
            self.assertTrue((dlc / "tome-cults-1.0.12").is_symlink())
            self.assertEqual(
                (dlc / "tome-cults-1.0.12").resolve(),
                (addons_dir / "tome-cults/tome-cults").resolve(),
            )
            versions = (root / "runtime/versions.lua").read_text()
            self.assertLess(versions.index("cults-1.0.12"), versions.index("possessors-1.7.4"))

    def test_build_addon_overlay_exposes_official_dlcs(self):
        with tempfile.TemporaryDirectory(prefix="ts-overlay-") as tmp:
            base = Path(tmp)
            root = base / "pinned"
            self._fake_root(root)
            source = base / "addons"
            self._addon(source, "tome-cults", short_name="cults", addon_version="1,0,12")
            self._addon(source, "tome-possessors", short_name="possessors", nested=False)
            overlay, accepted, skipped = probe.build_addon_overlay(
                root, source, base / "overlay"
            )
            self.assertEqual(
                [addon.addon_key for addon in accepted],
                ["cults-1.0.12", "possessors-1.7.4"],
            )
            self.assertEqual(skipped, [])
            self.assertTrue((overlay / "engine").is_symlink())
            self.assertTrue((overlay / "mod").is_symlink())
            self.assertTrue((overlay / "game/addons/tome-cults").is_symlink())
            self.assertTrue((overlay / "game/addons/tome-possessors").is_symlink())
            self.assertEqual(
                (overlay / "game/addons/tome-cults").resolve(),
                (source / "tome-cults").resolve(),
            )

    def test_talent_origin_uses_category_source(self):
        addons = [probe.Addon(
            short_name="ashes-urhrok",
            dir_name="tome-ashes-urhrok",
            source_dir=Path("/nonexistent"),
            addon_version="1.1.4",
            module_version="1.7.4",
            addon_key="ashes-urhrok-1.1.4",
            content_hash="sha256:" + "0" * 64,
            load_index=0,
        )]
        # Primary: the category source tag from talents.lua:43-53.
        self.assertEqual(
            cli._talent_origin({"source": "addon", "addon_id": "ashes-urhrok"}, addons),
            ("dlc", "ashes-urhrok"),
        )
        # Vanilla/absent category source means base, even with a stray hint.
        self.assertEqual(
            cli._talent_origin({"source": "base", "addon_id": None}, addons),
            ("base", None),
        )
        # t._dlc remains a secondary hint only.
        self.assertEqual(
            cli._talent_origin({"dlc": "tome-ashes-urhrok-1.1.4"}, addons),
            ("dlc", "ashes-urhrok"),
        )
        self.assertEqual(cli._talent_origin({}, addons), ("base", None))

    def test_talent_record_and_coverage_row_carry_origin(self):
        built = cli._build_talent_record(
            "T_X",
            "X",
            [],
            detail="summary",
            source="dlc",
            source_kind="dlc",
            addon_id="orcs",
        )
        self.assertEqual(built["source_kind"], "dlc")
        self.assertEqual(built["addon_id"], "orcs")
        row = record.coverage_row(
            talent_id="T_X",
            name="X",
            source="dlc",
            status="rendered",
            reason_code=None,
            reason_detail=None,
            rendered=True,
            slots=[],
            source_kind="dlc",
            addon_id="orcs",
        )
        self.assertEqual(row["source_kind"], "dlc")
        self.assertEqual(row["addon_id"], "orcs")
        base_row = record.coverage_row(
            talent_id="T_BASE",
            name="Base",
            source="base",
            status="rendered",
            reason_code=None,
            reason_detail=None,
            rendered=True,
            slots=[],
        )
        self.assertEqual(base_row["source_kind"], "base")
        self.assertIsNone(base_row["addon_id"])


def _probe_fixtures(payloads):
    env = os.environ.copy()
    env["TOME_BACKEND"] = str(BACKEND_DIR / "lua")
    env["TOME_SCALING_LUA"] = str(BACKEND_DIR / "talent_scaling/lua")
    env["TOME_PROBE_ENUMERATE_FIXTURES"] = "1"
    data = "".join(json.dumps(payload) + "\n" for payload in payloads)
    result = subprocess.run(
        [LUAJIT, str(PROBE_LUA)],
        input=data,
        capture_output=True,
        text=True,
        env=env,
        timeout=30,
    )
    if result.returncode != 0:
        raise AssertionError(result.stdout + result.stderr)
    return [json.loads(line) for line in result.stdout.splitlines() if line.strip()]


@unittest.skipUnless(LUAJIT, "luajit is not installed")
class EnumerateFixtureTests(unittest.TestCase):
    def test_visibility_predicate_cases(self):
        cases = [
            (
                {"talent": {"id": "T_OK", "type": ["technique/foo"]}, "category": {}},
                True,
                None,
            ),
            (
                {"talent": {"id": "T_HIDDEN", "hide": True, "type": ["technique/foo"]}, "category": {}},
                False,
                "hidden",
            ),
            (
                {"talent": {"id": "T_ATTACK", "hide": "always", "type": ["technique/foo"]}, "category": {}},
                False,
                "hidden_always",
            ),
            (
                {"talent": {"id": "T_CAT", "type": ["tutorial"]}, "category": {"hide": True}},
                False,
                "category_hidden",
            ),
            (
                {
                    "talent": {"id": "T_BLACK", "type": ["technique/foo"]},
                    "category": {},
                    "blacklist_talent": {"T_BLACK": True},
                },
                False,
                "blacklist",
            ),
            (
                {
                    "talent": {
                        "id": "T_INFUSION_2",
                        "is_inscription": True,
                        "type": ["inscriptions/infusions"],
                    },
                    "category": {},
                },
                False,
                "inscription_variant",
            ),
            (
                {
                    "talent": {
                        "id": "T_PSI_GRIP",
                        "hide": True,
                        "autolearn_mindslayer": True,
                        "type": ["psionic/focus"],
                    },
                    "category": {},
                },
                False,
                "mindslayer_variant",
            ),
        ]
        responses = _probe_fixtures([case[0] for case in cases])
        self.assertEqual(len(responses), len(cases))
        for response, (_, visible, reason) in zip(responses, cases):
            self.assertEqual(response["visible"], visible)
            self.assertEqual(response.get("reason"), reason)

    def test_enumerate_returns_every_talent_once(self):
        talents_def = {
            "T_B": {"id": "T_B", "name": "B", "type": ["technique/foo"]},
            "T_A": {"id": "T_A", "name": "A", "type": ["technique/foo"]},
            "T_HIDE": {"id": "T_HIDE", "name": "Hidden", "hide": True, "type": ["technique/foo"]},
            "T_PSI": {
                "id": "T_PSI",
                "name": "Psi",
                "hide": True,
                "autolearn_mindslayer": True,
                "type": ["psionic/focus"],
            },
            "T_CAT": {"id": "T_CAT", "name": "Cat", "type": ["tutorial"]},
        }
        response = _probe_fixtures(
            [
                {
                    "talents_def": talents_def,
                    "talents_types_def": {"tutorial": {"hide": True}},
                }
            ]
        )[0]
        ids = [entry["id"] for entry in response["talents"]]
        self.assertEqual(response["total"], len(talents_def))
        self.assertEqual(ids, sorted(talents_def))
        self.assertEqual(len(ids), len(set(ids)))
        by_id = {entry["id"]: entry for entry in response["talents"]}
        self.assertTrue(by_id["T_A"]["visible"])
        self.assertIsNone(by_id["T_A"].get("reason"))
        self.assertEqual(by_id["T_HIDE"]["reason"], "hidden")
        self.assertEqual(by_id["T_PSI"]["reason"], "mindslayer_variant")
        self.assertEqual(by_id["T_CAT"]["reason"], "category_hidden")
        self.assertTrue(all(entry["source"] == "base" for entry in response["talents"]))
        self.assertTrue(all(entry.get("addon_id") is None for entry in response["talents"]))

    def test_enumerate_reports_category_origin(self):
        talents_def = {
            "T_BASE": {"id": "T_BASE", "name": "Base", "type": ["technique/foo"]},
            "T_DLC": {"id": "T_DLC", "name": "Dlc", "type": ["technique/dlc"]},
        }
        response = _probe_fixtures(
            [
                {
                    "talents_def": talents_def,
                    "talents_types_def": {
                        "technique/foo": {"source": "@vanilla@"},
                        "technique/dlc": {"source": "cults"},
                    },
                }
            ]
        )[0]
        by_id = {entry["id"]: entry for entry in response["talents"]}
        self.assertEqual(by_id["T_BASE"]["source"], "base")
        self.assertIsNone(by_id["T_BASE"].get("addon_id"))
        self.assertEqual(by_id["T_DLC"]["source"], "addon")
        self.assertEqual(by_id["T_DLC"]["addon_id"], "cults")


class FullIndexSelectionTests(unittest.TestCase):
    def test_limit_is_deterministic_and_keeps_excluded_rows(self):
        entries = [
            {"id": "T_C", "visible": True},
            {"id": "T_A", "visible": True},
            {"id": "T_B", "visible": True},
            {"id": "T_HIDE", "visible": False, "reason": "hidden"},
        ]
        selected, candidate_ids, summary = cli._select_all_candidates(entries, limit=2)
        self.assertEqual([entry["id"] for entry in selected], ["T_A", "T_B"])
        self.assertEqual(candidate_ids, ["T_A", "T_ATTACK", "T_B"])
        self.assertEqual(summary["total"], 4)
        self.assertEqual(summary["visible"], 3)
        self.assertEqual(summary["not_visible"], 1)
        self.assertEqual(summary["not_visible_by_reason"], {"hidden": 1})
        self.assertEqual(summary["selected"], 2)
        self.assertEqual(summary["limit"], 2)
        selected_all, all_ids, _ = cli._select_all_candidates(entries)
        self.assertEqual([entry["id"] for entry in selected_all], ["T_A", "T_B", "T_C"])
        self.assertEqual(all_ids, ["T_A", "T_ATTACK", "T_B", "T_C"])

    def test_all_and_talent_are_mutually_exclusive(self):
        parser = cli.build_parser()
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            parser.parse_args(["extract", "--all", "--talent", "T_FLAME"])

    def test_detail_requires_all(self):
        for detail in ("summary", "full"):
            with self.subTest(detail=detail):
                stderr = io.StringIO()
                with self.assertRaises(SystemExit), contextlib.redirect_stderr(stderr):
                    cli.main(["extract", "--detail", detail])
                self.assertIn("--detail requires --all", stderr.getvalue())

    def test_summary_detail_drops_evidence_but_keeps_counts(self):
        contexts = [
            _context(
                "baseline",
                [_call("combatScale", 1, 3.0)],
                [3],
                ["3"],
                observations=[{"fn": "getStat", "args": ["str"]}],
            )
        ]
        summary = cli._build_talent_record(
            "T_X",
            "X",
            contexts,
            detail="summary",
            context_hashes={"baseline": "hash-baseline"},
        )
        full = cli._build_talent_record("T_X", "X", contexts, detail="full")
        for key in ("calls", "formats", "observations", "texts"):
            self.assertNotIn(key, summary)
            self.assertIn(key, full)
        for key in ("contexts", "context_hashes", "slots", "parity", "status", "warnings", "errors"):
            self.assertIn(key, summary)
        self.assertEqual(summary["contexts"], ["baseline"])
        self.assertEqual(summary["context_hashes"], {"baseline": "hash-baseline"})
        self.assertEqual(summary["status"], full["status"])
        self.assertEqual(summary["slots"], full["slots"])


class _FakeProbe:
    def __init__(self, *, fail_on=None, crash_on=None):
        self.fail_on = fail_on
        self.crash_on = crash_on
        self.extract_calls = []

    def enumerate_talents(self):
        return {
            "ok": True,
            "total": 3,
            "talents": [
                {"id": "T_A", "name": "A", "source": "base", "visible": True, "reason": None},
                {"id": "T_B", "name": "B", "source": "base", "visible": True, "reason": None},
                {"id": "T_HIDE", "name": "Hidden", "source": "base", "visible": False, "reason": "hidden"},
            ],
        }

    def extract(self, talent, contexts, *, deterministic_pairs=False):
        self.extract_calls.append((talent, deterministic_pairs))
        if talent == self.crash_on:
            raise KeyboardInterrupt("simulated interruption")
        if talent == self.fail_on:
            raise RuntimeError("simulated render failure")
        return {
            "ok": True,
            "talent_id": talent,
            "contexts": [
                {
                    "context_id": context["context_id"],
                    "record": {
                        "ok": True,
                        "talent": {"description": f"{talent} {context['context_id']}"},
                        "events": {},
                    },
                    "plain": {
                        "ok": True,
                        "talent": {"description": f"{talent} {context['context_id']}"},
                    },
                }
                for context in contexts
            ],
        }


class FullIndexStreamingTests(unittest.TestCase):
    def _run(self, out, probe, *, deterministic_pairs=False):
        return cli._extract_all_with_probe(
            probe=probe,
            hello={"engine": {"talent_count": 3}},
            tome_root=Path("/nonexistent-tome"),
            out_dir=out,
            contexts=cli.build_contexts("phase0"),
            run_id="phase0:test",
            grid=cli.PHASE0_GRID,
            detail="summary",
            limit=None,
            command="test",
            luajit="luajit",
            started=time.perf_counter(),
            deterministic_pairs=deterministic_pairs,
            stderr=io.StringIO(),
        )

    def test_streaming_writer_reconciles_and_writes_jsonl(self):
        with tempfile.TemporaryDirectory(prefix="ts-full-index-") as tmp:
            out = Path(tmp)
            manifest = self._run(out, _FakeProbe())
            coverage = [
                json.loads(line)
                for line in (out / "coverage.jsonl").read_text(encoding="utf-8").splitlines()
            ]
            phase1 = [
                json.loads(line)
                for line in (out / "phase1.jsonl").read_text(encoding="utf-8").splitlines()
            ]
            contexts = [
                json.loads(line)
                for line in (out / "contexts.jsonl").read_text(encoding="utf-8").splitlines()
            ]
            self.assertTrue(manifest["complete"])
            self.assertEqual([row["talent_id"] for row in coverage], ["T_A", "T_ATTACK", "T_B"])
            self.assertEqual([row["talent_id"] for row in phase1], ["T_A", "T_B"])
            self.assertEqual([row["talent_id"] for row in contexts], ["T_A", "T_ATTACK", "T_B"])
            self.assertNotIn("calls", phase1[0])
            self.assertEqual(manifest["counts"]["rendered"], 2)
            self.assertEqual(manifest["counts"]["excluded"], 1)
            self.assertTrue(manifest["counts"]["reconciled"])
            self.assertEqual(manifest["reconciliation"]["candidate_count"], 3)
            self.assertEqual(manifest["reconciliation"]["coverage_rows"], 3)
            self.assertEqual(manifest["parity"]["contexts"], 18)
            self.assertEqual(manifest["parity"]["matched"], 18)
            self.assertEqual(manifest["files"]["phase1"], "phase1.jsonl")
            self.assertEqual(manifest["artifacts"]["phase1.jsonl"]["lines"], 2)
            self.assertEqual(
                manifest["artifacts"]["manifest.json"]["bytes"],
                (out / "manifest.json").stat().st_size,
            )
            self.assertEqual(manifest["enumerate"]["total"], 3)
            self.assertEqual(manifest["enumerate"]["not_visible_by_reason"], {"hidden": 1})

    def test_deterministic_pairs_flag_is_recorded_and_sent(self):
        with tempfile.TemporaryDirectory(prefix="ts-full-index-det-") as tmp:
            out = Path(tmp)
            fake = _FakeProbe()
            manifest = self._run(out, fake, deterministic_pairs=True)
            self.assertEqual(manifest["determinism"], {"sorted_pairs": True})
            self.assertTrue(fake.extract_calls)
            self.assertTrue(
                all(flag for _, flag in fake.extract_calls),
                fake.extract_calls,
            )
            self.assertEqual(
                {talent for talent, _ in fake.extract_calls},
                {"T_A", "T_B"},
            )

        with tempfile.TemporaryDirectory(prefix="ts-full-index-det-off-") as tmp:
            out = Path(tmp)
            fake = _FakeProbe()
            manifest = self._run(out, fake)
            self.assertEqual(manifest["determinism"], {"sorted_pairs": False})
            self.assertTrue(fake.extract_calls)
            self.assertFalse(any(flag for _, flag in fake.extract_calls))

    def test_single_failure_does_not_abort_and_records_error(self):
        with tempfile.TemporaryDirectory(prefix="ts-full-index-fail-") as tmp:
            out = Path(tmp)
            manifest = self._run(out, _FakeProbe(fail_on="T_A"))
            coverage = [
                json.loads(line)
                for line in (out / "coverage.jsonl").read_text(encoding="utf-8").splitlines()
            ]
            self.assertTrue(manifest["complete"])
            self.assertEqual(manifest["counts"]["failed"], 1)
            self.assertEqual(manifest["counts"]["rendered"], 1)
            failed = next(row for row in coverage if row["talent_id"] == "T_A")
            self.assertEqual(failed["status"], "failed")
            self.assertIn("simulated render failure", failed["reason_detail"])

    def test_partial_run_leaves_manifest_incomplete(self):
        with tempfile.TemporaryDirectory(prefix="ts-full-index-partial-") as tmp:
            out = Path(tmp)
            with self.assertRaises(KeyboardInterrupt):
                self._run(out, _FakeProbe(crash_on="T_A"))
            manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
            self.assertFalse(manifest["complete"])


@unittest.skipUnless(os.environ.get("TOME_ENGINE_TESTS") == "1", "set TOME_ENGINE_TESTS=1")
class EngineSmokeTests(unittest.TestCase):
    def test_single_talent_extract(self):
        root = probe.default_tome_root()
        if not root.exists():
            self.skipTest(f"missing TOME_ROOT: {root}")
        with tempfile.TemporaryDirectory(prefix="ts-phase0-") as tmp:
            out = Path(tmp) / "artifacts"
            manifest = cli.run_extract(
                talents=["T_THICK_SKIN"],
                tome_root=root,
                out_dir=out,
                luajit=os.environ.get("LUAJIT", "luajit"),
                startup_timeout=180.0,
                request_timeout=120.0,
                command="test",
            )
            self.assertGreaterEqual(manifest["counts"]["rendered"], 1)
            coverage = [
                json.loads(line)
                for line in (out / "coverage.jsonl").read_text(encoding="utf-8").splitlines()
            ]
            self.assertEqual([row["talent_id"] for row in coverage], ["T_ATTACK", "T_THICK_SKIN"])
            thick = next(row for row in coverage if row["talent_id"] == "T_THICK_SKIN")
            self.assertEqual(thick["status"], "rendered")
            self.assertEqual(thick["resolved_slots"], 1)

    def test_phase0_grid_regression_counts_and_parity(self):
        root = probe.default_tome_root()
        if not root.exists():
            self.skipTest(f"missing TOME_ROOT: {root}")
        with tempfile.TemporaryDirectory(prefix="ts-phase0-grid-") as tmp:
            out = Path(tmp) / "artifacts"
            manifest = cli.run_extract(
                talents=cli.PROTOTYPE_TALENTS,
                tome_root=root,
                out_dir=out,
                luajit=os.environ.get("LUAJIT", "luajit"),
                startup_timeout=180.0,
                request_timeout=120.0,
                command="test",
                grid=cli.PHASE0_GRID,
            )
            self.assertEqual(manifest["slots"]["correlated"], 12)
            self.assertEqual(manifest["slots"]["sampled"], 19)
            self.assertEqual(manifest["slots"]["static_text"], 2)
            self.assertEqual(manifest["parity"]["matched"], 90)
            self.assertEqual(manifest["parity"]["contexts"], 90)
            self.assertEqual(manifest["contexts"]["targeted_count"], 0)


class WikiProjectionTests(unittest.TestCase):
    """Slot -> wiki fragment mapping, checked against docs/wiki-templates.md."""

    @staticmethod
    def _slot(fn, transform, args, **extra):
        chain = [transform] if isinstance(transform, str) else list(transform)
        slot = {
            "kind": "numeric",
            "slot_id": "T_X:0",
            "status": "correlated",
            "call": {"fn": fn, "ordinal": 1, "kind": "primitive"},
            "transform": chain,
            "call_args": args,
            "call_args_stable": True,
            "arg_values": {"effective-1": 1.0, "effective-5": 5.0},
        }
        slot.update(extra)
        return slot

    def render(self, fn, transform, args, **extra):
        return wiki.render_slot("T_X", self._slot(fn, transform, args, **extra))

    def test_scale_defaults(self):
        self.assertEqual(
            self.render("combatTalentScale", "identity", ["T_X", 4, 15])["fragment"],
            "{{cts|4|15}}",
        )

    def test_scale_power(self):
        self.assertEqual(
            self.render(
                "combatTalentScale", "identity", ["T_X", 1, 7, 0.75]
            )["fragment"],
            "{{cts|1|7|0.75}}",
        )

    def test_scale_raw_short_form(self):
        self.assertEqual(
            self.render(
                "combatTalentScale", "identity", ["T_X", 4, 15, 0.5, 0, 0, True]
            )["fragment"],
            "{{cts|4|15|raw}}",
        )

    def test_scale_add_and_shift(self):
        self.assertEqual(
            self.render(
                "combatTalentScale", "identity", ["T_X", 4, 15, 0.75, 1, 2, True]
            )["fragment"],
            "{{cts|4|15|0.75|1A|2S|raw}}",
        )

    def test_limit_puts_limit_first(self):
        self.assertEqual(
            self.render(
                "combatTalentLimit", "identity", ["T_X", 10, 2, 5]
            )["fragment"],
            "{{ctl|10|2|5}}",
        )

    def test_limit_mastery_override_uses_fifth_parameter(self):
        rendered = self.render(
            "combatTalentLimit", "identity", ["T_X", 10, 3, 7, False, 1.1]
        )
        self.assertEqual(rendered["status"], "ok")
        self.assertEqual(rendered["fragment"], "{{ctl|10|3|7||1.1}}")

    def test_limit_mastery_with_raw_keeps_raw_position(self):
        self.assertEqual(
            self.render(
                "combatTalentLimit", "identity", ["T_X", 10, 3, 7, True, 1.1]
            )["fragment"],
            "{{ctl|10|3|7|raw|1.1}}",
        )

    def test_limit_neutral_mastery_is_omitted(self):
        self.assertEqual(
            self.render(
                "combatTalentLimit", "identity", ["T_X", 10, 3, 7, False, 1.0]
            )["fragment"],
            "{{ctl|10|3|7}}",
        )

    def test_unit_factor_folds_into_weapon_damage(self):
        # The percent sign stays in the sentence; the engine format prints it.
        self.assertEqual(
            self.render(
                "combatTalentWeaponDamage", "mul100", ["T_X", 1, 1.7]
            )["fragment"],
            "{{ctwd|100|170}}",
        )

    def test_unit_factor_folds_limit_and_high_of_combat_limit(self):
        self.assertEqual(
            self.render(
                "combatLimit", "mul100", [80, 1, 0, 0, 0.79, 500]
            )["fragment"],
            "{{cl|<x>|100|0|0|79|500}}",
        )

    def test_scale_stays_visible_on_damage(self):
        self.assertEqual(
            self.render(
                "combatTalentSpellDamage", "scale:1/2", ["T_X", 20, 200]
            )["fragment"],
            "({{ctspd|20|200}} / 2)",
        )

    def test_subfrom_with_unit_scale_folds_and_renders(self):
        rendered = self.render(
            "combatTalentLimit",
            ["mul100", "subfrom:100"],
            ["T_X", 1, 0.6, 0.85],
        )
        self.assertEqual(rendered["status"], "ok")
        self.assertEqual(rendered["fragment"], "100 - {{ctl|100|60|85}}")

    def test_clampmax_renders_observed_bound(self):
        rendered = self.render(
            "combatTalentMindDamage", ["clampmax:1"], ["T_X", 10, 30]
        )
        self.assertEqual(rendered["status"], "ok")
        self.assertEqual(rendered["fragment"], "max(1, {{ctmd|10|30}})")

    def test_offset_stays_visible(self):
        self.assertEqual(
            self.render(
                "combatTalentMindDamage", "offset:10", ["T_X", 15, 30]
            )["fragment"],
            "10 + {{ctmd|15|30}}",
        )

    def test_rounding_is_recorded_not_rendered(self):
        rendered = self.render(
            "combatTalentScale", "floor", ["T_X", 2, 15, 0.75]
        )
        self.assertEqual(rendered["fragment"], "{{cts|2|15|0.75}}")
        self.assertEqual(rendered["rounding"], "floor")

    def test_composed_rounding_after_scale_keeps_visible_arithmetic(self):
        # ceil(result / 10): only the unit scale folds, the rounding is recorded.
        rendered = self.render(
            "combatTalentLimit", ["div10", "ceil"], ["T_X", 30, 5, 25]
        )
        self.assertEqual(rendered["status"], "ok")
        self.assertEqual(rendered["fragment"], "{{ctl|3|0.5|2.5}}")
        self.assertEqual(rendered["rounding"], "ceil")

    def test_composed_rounding_before_scale_stays_visible(self):
        # 2 * floor(result): the scale is not a display unit, so it is written
        # around the fragment while the rounding is only recorded.
        rendered = self.render(
            "combatTalentScale", ["floor", "scale:2"], ["T_X", 5, 15]
        )
        self.assertEqual(rendered["status"], "ok")
        self.assertEqual(rendered["fragment"], "({{cts|5|15}} * 2)")
        self.assertEqual(rendered["rounding"], "floor")

    def test_composed_scale_before_rounding_stays_visible(self):
        rendered = self.render(
            "combatTalentScale", ["scale:3/2", "ceil"], ["T_X", 1, 3]
        )
        self.assertEqual(rendered["status"], "ok")
        self.assertEqual(rendered["fragment"], "({{cts|1|3}} * 1.5)")
        self.assertEqual(rendered["rounding"], "ceil")

    def test_free_text_x_is_marked_manual(self):
        rendered = self.render(
            "combatScale", "identity", [12.5, 5, 0, 40, 35]
        )
        self.assertEqual(rendered["status"], "needs_manual")
        self.assertEqual(rendered["manual_fields"], ["x"])
        self.assertEqual(rendered["fragment"], "{{cs|<x>|5|0|40|35}}")

    def test_missing_call_args_is_not_guessed(self):
        slot = self._slot("combatTalentScale", "identity", ["T_X", 4, 15])
        del slot["call_args"]
        self.assertEqual(wiki.render_slot("T_X", slot)["status"], "needs_manual")

    def test_context_input_may_vary_without_blocking(self):
        # combatTalentSpellDamage's 4th argument is the spellpower override.
        slot = self._slot("combatTalentSpellDamage", "identity", ["T_X", 20, 200, 25])
        slot["call_args_unstable"] = [3]
        rendered = wiki.render_slot("T_X", slot)
        self.assertEqual(rendered["status"], "ok")
        self.assertEqual(rendered["fragment"], "{{ctspd|20|200}}")

    def test_template_parameter_that_moves_is_not_rendered(self):
        slot = self._slot("combatTalentScale", "identity", ["T_X", 4, 15])
        slot["call_args_unstable"] = [1]
        self.assertEqual(wiki.render_slot("T_X", slot)["status"], "unsupported")

    def test_sampled_slot_gets_explicit_no_annotation(self):
        slot = self._slot("combatTalentScale", "identity", ["T_X", 4, 15])
        slot["status"] = "sampled"
        slot["reason_code"] = "no_transform_fit"
        rendered = wiki.render_slot("T_X", slot)
        self.assertEqual(rendered["status"], "no_annotation")
        self.assertIsNone(rendered["fragment"])

    def test_conditions_become_notes(self):
        rendered = self.render(
            "combatTalentScale",
            "scale:3/2",
            ["T_X", 1, 7, 0.75],
            conditions=[
                {
                    "kind": "equipment",
                    "detail": "requires heavy body armour",
                    "evidence": "game/x.lua:1",
                }
            ],
        )
        self.assertEqual(rendered["fragment"], "({{cts|1|7|0.75}} * 1.5)")
        self.assertEqual(rendered["notes"][0]["source"], "source_reviewed")


class TrapTemplateTests(unittest.TestCase):
    """A6/A4-TRAPb trap-effectiveness template contract.

    Thirteen in-scope slots are linear in ``trap_effectiveness``.  The
    fourteenth, ``T_FLASH_BANG_TRAP:1``, is ``1 + floor(2*sqrt(eff))`` and
    selects the optional ``duration`` mode instead of the linear contract.
    """

    # talent:slot, mastery low/high, stat, coefficient, offset, divisor,
    # rounding, expected fragment.  Eight talents / 14 slots; Bear's two
    # displays share one call.
    LINEAR_SLOTS = [
        (
            "T_SPRINGRAZOR_TRAP:0", 25, 100, "cun", 25, 0, 1, None,
            "({{trap|25|100|Cun}} * 25)",
        ),
        (
            "T_SPRINGRAZOR_TRAP:1", 25, 100, "cun", 3, 0, 1, "floor",
            "({{trap|25|100|Cun}} * 3)",
        ),
        (
            "T_BEAR_TRAP:0", 25, 100, "cun", 10, 20, 1, None,
            "(20 + {{trap|25|100|Cun}} * 10)",
        ),
        (
            "T_BEAR_TRAP:1", 25, 100, "cun", 10, 20, 1, None,
            "(20 + {{trap|25|100|Cun}} * 10)",
        ),
        (
            "T_DRAGONSFIRE_TRAP:0", 25, 100, "cun", 18, 10, 3, None,
            "((10 + {{trap|25|100|Cun}} * 18) / 3)",
        ),
        (
            "T_DRAGONSFIRE_TRAP:1", 25, 100, "cun", 18, 10, 2, None,
            "((10 + {{trap|25|100|Cun}} * 18) / 2)",
        ),
        (
            "T_EXPLOSION_TRAP:0", 25, 100, "cun", 35, 30, 1, None,
            "(30 + {{trap|25|100|Cun}} * 35)",
        ),
        (
            "T_FLASH_BANG_TRAP:0", 25, 100, "cun", 25, 25, 1, None,
            "(25 + {{trap|25|100|Cun}} * 25)",
        ),
        (
            "T_FREEZING_TRAP:0", 25, 100, "cun", 15, 10, 1, None,
            "(10 + {{trap|25|100|Cun}} * 15)",
        ),
        (
            "T_FREEZING_TRAP:1", 25, 100, "cun", 15, 10, 3, None,
            "((10 + {{trap|25|100|Cun}} * 15) / 3)",
        ),
        (
            "T_NIGHTSHADE_TRAP:0", 25, 100, "cun", 35, 20, 1, None,
            "(20 + {{trap|25|100|Cun}} * 35)",
        ),
        (
            "T_NIGHTSHADE_TRAP:1", 25, 100, "cun", 35, 20, 10, None,
            "((20 + {{trap|25|100|Cun}} * 35) / 10)",
        ),
        (
            "T_POISON_GAS_TRAP:0", 25, 100, "cun", 25, 10, 1, None,
            "(10 + {{trap|25|100|Cun}} * 25)",
        ),
    ]

    @staticmethod
    def _slot(fn, args, **extra):
        slot = {
            "kind": "numeric",
            "slot_id": "T_X:0",
            "status": "correlated",
            "call": {"fn": fn, "ordinal": 1, "kind": "primitive"},
            "transform": ["identity"],
            "call_args": args,
            "call_args_stable": True,
            "arg_values": {"effective-1": 1.0, "effective-5": 5.0},
        }
        slot.update(extra)
        return slot

    def test_linear_trap_slots_render_the_documented_fragment(self):
        for row in self.LINEAR_SLOTS:
            talent, low, high, stat, coef, offset, divisor, rounding, expected = row
            with self.subTest(slot=talent):
                rendered = wiki.render_trap_fragment(
                    low,
                    high,
                    stat,
                    coefficient=coef,
                    offset=offset,
                    divisor=divisor,
                    rounding=rounding,
                )
                self.assertEqual(rendered["status"], "ok")
                self.assertEqual(rendered["template"], "trap")
                self.assertEqual(rendered["fragment"], expected)
                self.assertEqual(
                    rendered["source"], wiki.TRAP_EFFECTIVENESS_SOURCE
                )

    def test_trap_priming_endpoints_use_the_same_template(self):
        rendered = wiki.render_trap_fragment(12, 60, "Cun")
        self.assertEqual(rendered["status"], "ok")
        self.assertEqual(rendered["template"], "trap")
        self.assertEqual(rendered["args"], ["12", "60", "Cun"])
        self.assertEqual(rendered["fragment"], "{{trap|12|60|Cun}}")

    def test_trap_template_renders_the_effectiveness_contract(self):
        # The template call is the bare effectiveness factor; the local term
        # is supplied by the caller and stays visible.
        rendered = wiki.render_trap_fragment(25, 100, "cun")
        self.assertEqual(rendered["fragment"], "{{trap|25|100|Cun}}")
        self.assertIsNone(rendered["rounding"])
        self.assertEqual(
            rendered["local"],
            {"coefficient": 1.0, "offset": 0.0, "divisor": 1.0},
        )

    def test_trap_rounding_is_recorded_not_rendered(self):
        rendered = wiki.render_trap_fragment(
            25, 100, "cun", coefficient=3, rounding=["floor"]
        )
        self.assertEqual(rendered["fragment"], "({{trap|25|100|Cun}} * 3)")
        self.assertEqual(rendered["rounding"], "floor")

    def test_duration_mode_renders_the_optional_fourth_parameter(self):
        rendered = wiki.render_trap_fragment(25, 100, "cun", mode="duration")
        self.assertEqual(rendered["status"], "ok")
        self.assertEqual(rendered["template"], "trap")
        self.assertEqual(rendered["args"], ["25", "100", "Cun", "duration"])
        self.assertEqual(
            rendered["fragment"], "{{trap|25|100|Cun|duration}}"
        )
        self.assertIsNone(rendered["rounding"])
        # The template renders 1 + floor(2*sqrt(eff)) over the same range.
        low = 1 + math.floor(2 * math.sqrt((1 + 25 / 100) * 1))
        high = 1 + math.floor(2 * math.sqrt((1 + 100 / 100) * 5))
        self.assertEqual((low, high), (3, 7))

    def test_duration_mode_keeps_the_trap_priming_endpoints(self):
        rendered = wiki.render_trap_fragment(12, 60, "cun", mode="duration")
        self.assertEqual(rendered["status"], "ok")
        self.assertEqual(rendered["args"], ["12", "60", "Cun", "duration"])
        self.assertEqual(
            rendered["fragment"], "{{trap|12|60|Cun|duration}}"
        )
        low = 1 + math.floor(2 * math.sqrt((1 + 12 / 100) * 1))
        high = 1 + math.floor(2 * math.sqrt((1 + 60 / 100) * 5))
        self.assertEqual((low, high), (3, 6))

    def test_missing_or_invalid_trap_parameters_fail_closed(self):
        cases = {
            "missing low": {
                "mastery_low": None, "mastery_high": 100, "stat": "cun"
            },
            "missing high": {
                "mastery_low": 25, "mastery_high": None, "stat": "cun"
            },
            "string endpoint": {
                "mastery_low": "25", "mastery_high": 100, "stat": "cun"
            },
            "bool endpoint": {
                "mastery_low": True, "mastery_high": 100, "stat": "cun"
            },
            "nan endpoint": {
                "mastery_low": float("nan"), "mastery_high": 100, "stat": "cun"
            },
            "infinite endpoint": {
                "mastery_low": 25, "mastery_high": float("inf"), "stat": "cun"
            },
            "zero endpoint": {
                "mastery_low": 0, "mastery_high": 100, "stat": "cun"
            },
            "reversed endpoints": {
                "mastery_low": 100, "mastery_high": 25, "stat": "cun"
            },
            "equal endpoints": {
                "mastery_low": 25, "mastery_high": 25, "stat": "cun"
            },
            "missing stat": {
                "mastery_low": 25, "mastery_high": 100, "stat": None
            },
            "blank stat": {
                "mastery_low": 25, "mastery_high": 100, "stat": "  "
            },
            "unknown stat": {
                "mastery_low": 25, "mastery_high": 100, "stat": "lck"
            },
            "zero coefficient": {
                "mastery_low": 25, "mastery_high": 100, "stat": "cun",
                "coefficient": 0,
            },
            "negative coefficient": {
                "mastery_low": 25, "mastery_high": 100, "stat": "cun",
                "coefficient": -10,
            },
            "nan offset": {
                "mastery_low": 25, "mastery_high": 100, "stat": "cun",
                "offset": float("nan"),
            },
            "zero divisor": {
                "mastery_low": 25, "mastery_high": 100, "stat": "cun",
                "divisor": 0,
            },
            "unknown rounding": {
                "mastery_low": 25, "mastery_high": 100, "stat": "cun",
                "rounding": "sqrt",
            },
            "unknown duration mode": {
                "mastery_low": 25, "mastery_high": 100, "stat": "cun",
                "mode": "linear",
            },
            "non-string duration mode": {
                "mastery_low": 25, "mastery_high": 100, "stat": "cun",
                "mode": 1,
            },
            "duration with coefficient": {
                "mastery_low": 25, "mastery_high": 100, "stat": "cun",
                "mode": "duration", "coefficient": 3,
            },
            "duration with offset": {
                "mastery_low": 25, "mastery_high": 100, "stat": "cun",
                "mode": "duration", "offset": 10,
            },
            "duration with divisor": {
                "mastery_low": 25, "mastery_high": 100, "stat": "cun",
                "mode": "duration", "divisor": 3,
            },
            "duration with rounding": {
                "mastery_low": 25, "mastery_high": 100, "stat": "cun",
                "mode": "duration", "rounding": "floor",
            },
        }
        for name, kwargs in cases.items():
            with self.subTest(case=name):
                rendered = wiki.render_trap_fragment(**kwargs)
                self.assertEqual(rendered["status"], "no_annotation")
                self.assertIsNone(rendered["template"])
                self.assertIsNone(rendered["args"])
                self.assertIsNone(rendered["fragment"])
                self.assertTrue(rendered["reason"])
                self.assertNotIn("{{trap", str(rendered.get("fragment")))

    def test_existing_template_output_is_unchanged(self):
        rendered = wiki.render_slot(
            "T_X", self._slot("combatStatScale", ["cun", 1, 5])
        )
        self.assertEqual(rendered["status"], "ok")
        self.assertEqual(rendered["template"], "css")
        self.assertEqual(rendered["fragment"], "{{css|Cun|1|5}}")

    def test_non_trap_slot_cannot_use_the_new_template(self):
        self.assertNotIn("trap", wiki.TEMPLATE_BY_FN)
        self.assertNotIn(wiki.TRAP_TEMPLATE, wiki.TEMPLATE_BY_FN.values())
        rendered = wiki.render_slot(
            "T_X", self._slot("combatTalentScale", ["T_X", 4, 15])
        )
        self.assertEqual(rendered["template"], "cts")
        self.assertEqual(rendered["fragment"], "{{cts|4|15}}")
        self.assertNotIn("{{trap", rendered["fragment"])

    def test_trap_mastery_observation_has_no_generic_template(self):
        # ``getTrapMastery`` is a talent-local helper, not a recorded scaling
        # call; it must not fall through to the new template.
        rendered = wiki.render_slot(
            "T_X", self._slot("getTrapMastery", ["T_X"])
        )
        self.assertEqual(rendered["status"], "unsupported")
        self.assertIsNone(rendered["fragment"])
        self.assertEqual(rendered["reason"], "no wiki template for getTrapMastery")


class TrapSlotRecoveryTests(unittest.TestCase):
    """A4-TRAP: the closed 14-slot trap-effectiveness recovery."""

    # Independent copy of the expected local-term shapes.  It intentionally
    # keeps the exact fragments from docs/wiki-templates.md so a mapping typo
    # fails here rather than in the projection.
    EXPECTED = {
        "T_SPRINGRAZOR_TRAP:0": "({{trap|25|100|Cun}} * 25)",
        "T_SPRINGRAZOR_TRAP:1": "({{trap|25|100|Cun}} * 3)",
        "T_BEAR_TRAP:0": "(20 + {{trap|25|100|Cun}} * 10)",
        "T_BEAR_TRAP:1": "(20 + {{trap|25|100|Cun}} * 10)",
        "T_DRAGONSFIRE_TRAP:0": "((10 + {{trap|25|100|Cun}} * 18) / 3)",
        "T_DRAGONSFIRE_TRAP:1": "((10 + {{trap|25|100|Cun}} * 18) / 2)",
        "T_EXPLOSION_TRAP:0": "(30 + {{trap|25|100|Cun}} * 35)",
        "T_FLASH_BANG_TRAP:0": "(25 + {{trap|25|100|Cun}} * 25)",
        "T_FREEZING_TRAP:0": "(10 + {{trap|25|100|Cun}} * 15)",
        "T_FREEZING_TRAP:1": "((10 + {{trap|25|100|Cun}} * 15) / 3)",
        "T_NIGHTSHADE_TRAP:0": "(20 + {{trap|25|100|Cun}} * 35)",
        "T_NIGHTSHADE_TRAP:1": "((20 + {{trap|25|100|Cun}} * 35) / 10)",
        "T_POISON_GAS_TRAP:0": "(10 + {{trap|25|100|Cun}} * 25)",
        "T_DISARMING_TRAP:0": "(10 + {{trap|25|100|Cun}} * 30)",
        "T_GRAVITIC_TRAP:0": "(10 + {{trap|25|100|Mag}} * 10)",
    }

    @staticmethod
    def _slot(slot_id, **extra):
        slot = {
            "kind": "numeric",
            "slot_id": slot_id,
            "status": "sampled",
            "reason_code": "no_transform_fit",
            "reason_detail": (
                "no single recorded call plus allowed transform reproduced "
                "the value"
            ),
            "call": None,
            "transform": None,
            "rounding": None,
            "arg_values": {},
        }
        slot.update(extra)
        return slot

    def test_mapping_is_the_thirteen_linear_slots_plus_duration(self):
        self.assertEqual(set(wiki.TRAP_SLOTS), set(self.EXPECTED))
        self.assertEqual(
            set(wiki.TRAP_DURATION_SLOTS), {"T_FLASH_BANG_TRAP:1"}
        )
        for spec in (
            *wiki.TRAP_SLOTS.values(),
            *wiki.TRAP_DURATION_SLOTS.values(),
        ):
            self.assertTrue(
                spec["source"].startswith(
                    "game/modules/tome/data/talents/cunning/traps.lua:"
                )
            )

    def test_each_linear_slot_renders_its_exact_local_term(self):
        for slot_id, expected in self.EXPECTED.items():
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(talent_id, self._slot(slot_id))
                self.assertEqual(rendered["status"], "ok")
                self.assertEqual(rendered["template"], "trap")
                self.assertEqual(rendered["fragment"], expected)
                stat = "Mag" if slot_id == "T_GRAVITIC_TRAP:0" else "Cun"
                self.assertEqual(rendered["args"], ["25", "100", stat])
                self.assertEqual(rendered["source"], wiki.TRAP_EFFECTIVENESS_SOURCE)
                self.assertEqual(
                    rendered["local_source"], wiki.TRAP_SLOTS[slot_id]["source"]
                )

    def test_springrazor_power_records_floor_without_rendering_it(self):
        rendered = wiki.render_slot(
            "T_SPRINGRAZOR_TRAP", self._slot("T_SPRINGRAZOR_TRAP:1")
        )
        self.assertEqual(rendered["rounding"], "floor")
        self.assertNotIn("floor", rendered["fragment"])

    def test_two_mastery_endpoint_families_use_the_same_template(self):
        cases = (
            (25, 100, ["25", "100", "Cun"], "{{trap|25|100|Cun}}"),
            (12, 60, ["12", "60", "Cun"], "{{trap|12|60|Cun}}"),
        )
        for low, high, args, fragment in cases:
            with self.subTest(low=low, high=high):
                rendered = wiki.render_trap_fragment(low, high, "cun")
                self.assertEqual(rendered["status"], "ok")
                self.assertEqual(rendered["template"], "trap")
                self.assertEqual(rendered["args"], args)
                self.assertEqual(rendered["fragment"], fragment)

    def test_unknown_slot_is_not_annotated(self):
        rendered = wiki.render_slot(
            "T_UNKNOWN_TRAP", self._slot("T_UNKNOWN_TRAP:0")
        )
        self.assertEqual(rendered["status"], "no_annotation")
        self.assertIsNone(rendered["fragment"])
        self.assertIsNone(rendered["template"])
        self.assertEqual(rendered["reason"], "no_transform_fit")
        self.assertNotIn("{{trap", str(rendered.get("fragment")))

    def test_missing_local_term_fails_closed(self):
        broken = dict(wiki.TRAP_SLOTS["T_BEAR_TRAP:0"])
        del broken["coefficient"]
        with mock.patch.dict(
            wiki.TRAP_SLOTS, {"T_BEAR_TRAP:0": broken}, clear=False
        ):
            rendered = wiki.render_slot(
                "T_BEAR_TRAP", self._slot("T_BEAR_TRAP:0")
            )
        self.assertEqual(rendered["status"], "no_annotation")
        self.assertIsNone(rendered["fragment"])
        self.assertIsNone(rendered["template"])
        self.assertIn("coefficient", rendered["reason"])
        self.assertNotIn("{{trap", str(rendered.get("fragment")))

    def test_flash_bang_duration_renders_through_the_duration_mode(self):
        rendered = wiki.render_slot(
            "T_FLASH_BANG_TRAP", self._slot("T_FLASH_BANG_TRAP:1")
        )
        self.assertEqual(rendered["status"], "ok")
        self.assertEqual(rendered["template"], "trap")
        self.assertEqual(rendered["args"], ["25", "100", "Cun", "duration"])
        self.assertEqual(
            rendered["fragment"], "{{trap|25|100|Cun|duration}}"
        )
        self.assertEqual(
            rendered["local_source"],
            wiki.TRAP_DURATION_SLOTS["T_FLASH_BANG_TRAP:1"]["source"],
        )

    def test_all_fourteen_trap_slots_are_ok(self):
        expected = dict(self.EXPECTED)
        expected["T_FLASH_BANG_TRAP:1"] = "{{trap|25|100|Cun|duration}}"
        self.assertEqual(len(expected), 16)
        for slot_id, fragment in expected.items():
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(talent_id, self._slot(slot_id))
                self.assertEqual(rendered["status"], "ok")
                self.assertEqual(rendered["fragment"], fragment)

    def test_missing_duration_mapping_field_fails_closed(self):
        broken = dict(wiki.TRAP_DURATION_SLOTS["T_FLASH_BANG_TRAP:1"])
        del broken["source"]
        with mock.patch.dict(
            wiki.TRAP_DURATION_SLOTS,
            {"T_FLASH_BANG_TRAP:1": broken},
            clear=False,
        ):
            rendered = wiki.render_slot(
                "T_FLASH_BANG_TRAP", self._slot("T_FLASH_BANG_TRAP:1")
            )
        self.assertEqual(rendered["status"], "no_annotation")
        self.assertIsNone(rendered["fragment"])
        self.assertIsNone(rendered["template"])
        self.assertIn("source", rendered["reason"])

    def test_a_trap_effectiveness_call_cannot_select_the_template(self):
        slot = self._slot(
            "T_UNLISTED_TRAP:0",
            status="correlated",
            call={"fn": "trap_effectiveness", "ordinal": 1, "kind": "primitive"},
            transform=["identity"],
            call_args=["cun"],
            call_args_stable=True,
        )
        rendered = wiki.render_slot("T_UNLISTED_TRAP", slot)
        self.assertEqual(rendered["status"], "unsupported")
        self.assertIsNone(rendered["fragment"])
        self.assertEqual(
            rendered["reason"], "no wiki template for trap_effectiveness"
        )
        self.assertNotIn(wiki.TRAP_TEMPLATE, wiki.TEMPLATE_BY_FN.values())

    def test_correlated_trap_slot_keeps_its_generic_fragment(self):
        slot = self._slot(
            "T_BEAR_TRAP:0",
            status="correlated",
            call={"fn": "combatTalentScale", "ordinal": 1, "kind": "primitive"},
            transform=["identity"],
            call_args=["T_BEAR_TRAP", 4, 15],
            call_args_stable=True,
        )
        rendered = wiki.render_slot("T_BEAR_TRAP", slot)
        self.assertEqual(rendered["status"], "ok")
        self.assertEqual(rendered["template"], "cts")
        self.assertEqual(rendered["fragment"], "{{cts|4|15}}")
        self.assertNotIn("{{trap", rendered["fragment"])


class WikiExportTests(unittest.TestCase):
    def test_description_uses_slot_placeholders(self):
        row = {
            "talent_id": "T_X",
            "formats": {
                "baseline": [
                    {
                        "ordinal": 1,
                        "format": "Deals %0.2f damage and %d more.",
                        "args": [12.5, 3],
                    }
                ]
            },
            "slots": [
                {
                    "kind": "numeric",
                    "status": "correlated",
                    "slot_id": "T_X:0",
                    "format_ordinal": 1,
                    "arg_index": 1,
                }
            ],
            "texts": {"baseline": {"record": "<p>Deals 12.50 damage and 3 more.</p>"}},
        }
        built = export.build_description(row, "baseline")
        self.assertEqual(built["text"], "Deals #slot{T_X:0} damage and 3 more.")
        self.assertEqual(built["layout"], "verified")

    def test_sampled_slots_are_still_listed(self):
        rows = [
            {
                "talent_id": "T_X",
                "name": "X",
                "formats": {"baseline": []},
                "texts": {},
                "slots": [
                    {
                        "kind": "numeric",
                        "status": "sampled",
                        "slot_id": "T_X:0",
                        "reason_code": "assumed_static",
                        "arg_values": {},
                    }
                ],
            }
        ]
        payload = export.build_export(rows, ["T_X"])
        self.assertEqual(payload["slots"]["T_X:0"]["status"], "no_annotation")
        self.assertEqual(payload["talents"]["T_X"]["slots"], ["T_X:0"])

    def _context_expression_case(self, reason_code, values):
        context_ids = ["baseline", "effective-1", "effective-3", "effective-5"]
        contexts = {
            context_id: {
                "context_id": context_id,
                "effective_level": (
                    2.0 if context_id == "baseline" else float(context_id.split("-")[1])
                ),
                "raw_level": (
                    2.0 if context_id == "baseline" else float(context_id.split("-")[1])
                ),
                "mastery": 1.0,
                "player": {"stats": {"str": 40}},
                "derived": {},
            }
            for context_id in context_ids
        }
        call = {
            "fn": "combatTalentScale",
            "ordinal": 9,
            "args": ["T_X", 1, 1],
            "argc": 3,
            "result": 1.0,
            "caller": {"source": "@1.7.6/data/talents/test.lua", "line": 4},
        }
        slot = {
            "kind": "numeric",
            "status": "sampled",
            "slot_id": "T_X:0",
            "reason_code": reason_code,
            "arg_index": 1,
            "format_ordinal": 1,
            "format": "%d",
            "values": values,
            "arg_values": {key: int(value) for key, value in values.items()},
            "display": {
                "format_rounding": {key: "none" for key in values},
                "format_rounding_summary": "none",
                "specs": {key: "%d" for key in values},
                "tokens": dict(values),
                "mismatches": {},
            },
            "transform": None,
            "call": None,
        }
        row = {
            "talent_id": "T_X",
            "name": "X",
            "formats": {},
            "texts": {},
            "calls": {context_id: [call] for context_id in context_ids},
            "slots": [slot],
        }
        return contexts, row, slot

    def test_context_aware_expression_requires_all_contexts(self):
        values = {
            "baseline": "2",
            "effective-1": "2",
            "effective-3": "2",
            "effective-5": "3",
        }
        contexts, row, _ = self._context_expression_case("no_transform_fit", values)
        payload = export.build_export([row], ["T_X"], contexts=contexts)
        self.assertEqual(payload["slots"]["T_X:0"]["status"], "ok")

        mismatched = dict(values)
        mismatched["effective-5"] = "99"
        contexts, row, slot = self._context_expression_case(
            "no_transform_fit", mismatched
        )
        rendered = wiki.render_slot("T_X", slot)
        verified = wiki.verify_expression("T_X", rendered, slot, row, contexts)
        self.assertEqual(verified["status"], "no_annotation")
        payload = export.build_export([row], ["T_X"], contexts=contexts)
        self.assertEqual(payload["slots"]["T_X:0"]["status"], "no_annotation")

    def test_conditional_value_keeps_its_evidence(self):
        values = {
            "baseline": "2",
            "effective-1": "2",
            "effective-3": "2",
            "effective-5": "3",
        }
        contexts, row, slot = self._context_expression_case(
            "conditional_value", values
        )
        rendered = wiki.render_slot("T_X", slot)
        verified = wiki.verify_expression("T_X", rendered, slot, row, contexts)
        self.assertEqual(verified["status"], "ok")
        payload = export.build_export([row], ["T_X"], contexts=contexts)
        self.assertEqual(payload["slots"]["T_X:0"]["status"], "no_annotation")
        self.assertEqual(payload["slots"]["T_X:0"]["reason"], "conditional_value")

    def test_transform_unsupported_keeps_its_evidence(self):
        values = {
            "baseline": "2",
            "effective-1": "2",
            "effective-3": "2",
            "effective-5": "3",
        }
        contexts, row, slot = self._context_expression_case(
            "transform_unsupported", values
        )
        payload = export.build_export([row], ["T_X"], contexts=contexts)
        self.assertEqual(payload["slots"]["T_X:0"]["status"], "no_annotation")
        self.assertEqual(payload["slots"]["T_X:0"]["reason"], "transform_unsupported")


class XExpressionTests(unittest.TestCase):
    """Recovered ``x`` expressions are emitted only after numeric verification."""

    SOURCE = """newTalent{
\tname = "Test",
\tgetDam = function(self, t)
\t\treturn self:combatScale(self:getStr(5, true) * self:getTalentLevel(t), 5, 0, 40, 35)
\tend,
}
"""

    BAKED_SOURCE = """newTalent{
\tname = "Test",
\tgetDam = function(self, t)
\t\treturn self:combatScale(self:getStr(self:getTalentLevel(t) * 10, true), 5, 0, 40, 35)
\tend,
}
"""

    AMBIGUOUS_SOURCE = """newTalent{
\tname = "Test",
\tgetDam = function(self, t)
\t\treturn self:combatScale(self:getStr(), 5, 0, 40, 35) + self:combatScale(self:getStr() + 0, 5, 0, 40, 35)
\tend,
}
"""

    FLOORED_SOURCE = """newTalent{
\tname = "Test",
\tgetDam = function(self, t)
\t\treturn self:combatScale(self:getStr(5), 5, 0, 40, 35)
\tend,
}
"""

    BAKED_FLOORED_SOURCE = """newTalent{
\tname = "Test",
\tgetDam = function(self, t)
\t\treturn self:combatScale(self:getStr(self:getTalentLevel(t) * 10), 5, 0, 40, 35)
\tend,
}
"""

    SLOT = {
        "kind": "numeric",
        "slot_id": "T_TEST:0",
        "status": "needs_manual",
        "call": {"fn": "combatScale", "ordinal": 1, "kind": "primitive"},
        "transform": ["identity"],
        "args": ["<x>", "5", "0", "40", "35"],
        "fragment": "{{cs|<x>|5|0|40|35}}",
        "manual_fields": ["x"],
        "evidence": {},
    }

    def _fixture(self, cases):
        contexts = {}
        calls = {}
        for context_id, level, strength, value in cases:
            contexts[context_id] = {
                "context_id": context_id,
                "effective_level": level,
                "raw_level": level,
                "mastery": 1.0,
                "player": {"stats": {"str": strength}},
                "derived": {},
            }
            calls[context_id] = [
                {
                    "fn": "combatScale",
                    "ordinal": 1,
                    "args": [value, 5, 0, 40, 35],
                    "argc": 5,
                    "result": value,
                    "caller": {
                        "source": "@1.7.6/data/talents/test.lua",
                        "line": 4,
                    },
                }
            ]
        row = {"talent_id": "T_TEST", "name": "Test", "calls": calls}
        return row, contexts

    def _source_root(self, root: Path, source: str | None = None) -> Path:
        path = root / "game/modules/tome/data/talents/test.lua"
        path.parent.mkdir(parents=True)
        path.write_text(source or self.SOURCE, encoding="utf-8")
        return root

    def test_verified_expression_is_emitted(self):
        with tempfile.TemporaryDirectory(prefix="ts-xexpr-") as tmp:
            root = self._source_root(Path(tmp))
            row, contexts = self._fixture(
                [("a", 2.0, 40, 4.0), ("b", 2.0, 100, 10.0), ("c", 4.0, 40, 8.0)]
            )
            rendered = xexpr.verify_slot("T_TEST", self.SLOT, row, contexts, root=root)
        self.assertEqual(rendered["status"], "ok")
        self.assertEqual(
            rendered["fragment"], "{{cs|0.05 * Str * Talent Level|5|0|40|35}}"
        )
        self.assertEqual(rendered["args"][0], "0.05 * Str * Talent Level")
        self.assertEqual(rendered["evidence"]["x_contexts"], 3)
        self.assertNotIn("manual_fields", rendered)

    def test_mismatched_value_is_rejected(self):
        with tempfile.TemporaryDirectory(prefix="ts-xexpr-") as tmp:
            root = self._source_root(Path(tmp))
            row, contexts = self._fixture(
                [("a", 2.0, 40, 7.0), ("b", 2.0, 100, 10.0), ("c", 4.0, 40, 8.0)]
            )
            rendered = xexpr.verify_slot("T_TEST", self.SLOT, row, contexts, root=root)
        self.assertEqual(rendered["status"], "needs_manual")
        self.assertEqual(rendered["reason"], "unverified_x")
        self.assertEqual(rendered["fragment"], "{{cs|<x>|5|0|40|35}}")
        self.assertIn("x_candidate", rendered["evidence"])

    def test_context_dependent_scale_baked_into_text_is_rejected(self):
        # The source is correct, but the emitted text would freeze the talent
        # level from one discovery context as a constant scale.
        with tempfile.TemporaryDirectory(prefix="ts-xexpr-") as tmp:
            root = self._source_root(Path(tmp), self.BAKED_SOURCE)
            row, contexts = self._fixture(
                [("a", 2.0, 40, 8.0), ("b", 4.0, 40, 16.0), ("c", 2.0, 100, 20.0)]
            )
            rendered = xexpr.verify_slot("T_TEST", self.SLOT, row, contexts, root=root)
        self.assertEqual(rendered["status"], "needs_manual")
        self.assertEqual(rendered["reason"], "unverified_x")
        self.assertEqual(rendered["fragment"], "{{cs|<x>|5|0|40|35}}")
        self.assertIn("x_candidate", rendered["evidence"])

    def test_ambiguous_candidates_are_rejected(self):
        with tempfile.TemporaryDirectory(prefix="ts-xexpr-") as tmp:
            root = self._source_root(Path(tmp), self.AMBIGUOUS_SOURCE)
            row, contexts = self._fixture(
                [("a", 2.0, 40, 40.0), ("b", 2.0, 100, 100.0)]
            )
            rendered = xexpr.verify_slot("T_TEST", self.SLOT, row, contexts, root=root)
        self.assertEqual(rendered["status"], "needs_manual")
        self.assertEqual(rendered["reason"], "ambiguous_x_candidate")
        self.assertEqual(len(rendered["evidence"]["x_candidates"]), 2)

    def test_missing_context_fails_closed(self):
        with tempfile.TemporaryDirectory(prefix="ts-xexpr-") as tmp:
            root = self._source_root(Path(tmp))
            row, contexts = self._fixture(
                [("a", 2.0, 40, 4.0), ("b", 2.0, 100, 10.0), ("c", 4.0, 40, 8.0)]
            )
            del contexts["b"]
            rendered = xexpr.verify_slot("T_TEST", self.SLOT, row, contexts, root=root)
        self.assertEqual(rendered["status"], "needs_manual")
        self.assertEqual(rendered["reason"], "incomplete_contexts")
        self.assertEqual(rendered["fragment"], "{{cs|<x>|5|0|40|35}}")

    def test_floored_stat_accessor_keeps_the_floor(self):
        with tempfile.TemporaryDirectory(prefix="ts-xexpr-") as tmp:
            root = self._source_root(Path(tmp), self.FLOORED_SOURCE)
            row, contexts = self._fixture(
                [("a", 2.0, 40, 2.0), ("b", 2.0, 100, 5.0)]
            )
            rendered = xexpr.verify_slot("T_TEST", self.SLOT, row, contexts, root=root)
        self.assertEqual(rendered["status"], "ok")
        self.assertEqual(rendered["fragment"], "{{cs|floor(5 * Str / 100)|5|0|40|35}}")

    def test_baked_floored_scale_is_rejected(self):
        # Reviewer example: getStr(getTalentLevel(t) * 10) would bake 0.2 * Str
        # at the first context; the floor text freezes that scale too.
        with tempfile.TemporaryDirectory(prefix="ts-xexpr-") as tmp:
            root = self._source_root(Path(tmp), self.BAKED_FLOORED_SOURCE)
            row, contexts = self._fixture(
                [("a", 2.0, 40, 8.0), ("b", 4.0, 40, 16.0), ("c", 2.0, 100, 20.0)]
            )
            rendered = xexpr.verify_slot("T_TEST", self.SLOT, row, contexts, root=root)
        self.assertEqual(rendered["status"], "needs_manual")
        self.assertEqual(rendered["reason"], "unverified_x")
        self.assertIn("x_candidate", rendered["evidence"])

    def test_stronger_wiki_reason_is_preserved(self):
        with tempfile.TemporaryDirectory(prefix="ts-xexpr-") as tmp:
            root = self._source_root(Path(tmp))
            row, contexts = self._fixture(
                [("a", 2.0, 40, 7.0), ("b", 2.0, 100, 10.0)]
            )
            slot = dict(self.SLOT)
            slot["reason"] = "call arguments differ between discovery contexts"
            rendered = xexpr.verify_slot("T_TEST", slot, row, contexts, root=root)
        self.assertEqual(rendered["reason"], slot["reason"])
        self.assertEqual(rendered["evidence"]["x_reason"], "unverified_x")

    def _round_trip(self, source: str) -> str:
        env = xexpr._Env(
            {
                "effective_level": 2.0,
                "raw_level": 2.0,
                "mastery": 1.0,
                "player": {"stats": {}},
                "derived": {},
            },
            "T_TEST",
            [],
        )
        node = xexpr.parse(source)
        text, _, emitted = xexpr.render(node, env)
        expected = xexpr._eval(node, env)
        self.assertAlmostEqual(expected, xexpr._eval(xexpr.parse(text), env))
        self.assertAlmostEqual(expected, xexpr._eval_emitted(emitted, env))
        return text

    def test_unary_minus_parenthesises_additive_child(self):
        self.assertEqual(self._round_trip("-(1 + 2)"), "-(1 + 2)")

    def test_left_nested_power_is_parenthesised(self):
        self.assertEqual(self._round_trip("(2^3)^2"), "(2 ^ 3) ^ 2")

    def test_source_path_rejects_escapes(self):
        with tempfile.TemporaryDirectory(prefix="ts-xexpr-") as tmp:
            root = Path(tmp)
            self.assertIsNone(
                xexpr.source_path("@1.7.6/../../../../etc/passwd", root)
            )
            self.assertIsNone(
                xexpr.source_path("@1.7.6/data/talents/../../../outside.lua", root)
            )
            self.assertIsNone(
                xexpr.source_path("@1.7.6/data-cults/../../../outside.lua", root)
            )
            self.assertIsNone(
                xexpr.source_path("@1.7.6/data-../data/talents/test.lua", root)
            )
            self.assertIsNone(
                xexpr.source_path("@1.7.6/data-../talents/test.lua", root)
            )
            self.assertIsNone(
                xexpr.source_path("@1.7.6/data-cults//etc/passwd", root)
            )

    def test_base_source_path_is_unchanged(self):
        with tempfile.TemporaryDirectory(prefix="ts-xexpr-") as tmp:
            root = self._source_root(Path(tmp))
            path = xexpr.source_path("@1.7.6/data/talents/test.lua", root)
        self.assertEqual(path, root / "game/modules/tome/data/talents/test.lua")

    def test_dlc_source_path_resolves_both_addon_layouts(self):
        with tempfile.TemporaryDirectory(prefix="ts-xexpr-") as tmp:
            root = Path(tmp)
            nested = root / "game/addons/tome-cults/tome-cults/data/talents/nested.lua"
            direct = root / "game/addons/tome-possessors/data/talents/direct.lua"
            for path in (nested, direct):
                path.parent.mkdir(parents=True)
                path.write_text(self.SOURCE, encoding="utf-8")
            self.assertEqual(
                xexpr.source_path("@1.7.6/data-cults/talents/nested.lua", root),
                nested,
            )
            self.assertEqual(
                xexpr.source_path("@1.7.6/data-possessors/talents/direct.lua", root),
                direct,
            )
            self.assertIsNone(
                xexpr.source_path("@1.7.6/data-cults/talents/missing.lua", root)
            )

    def test_dlc_source_path_follows_overlay_addon_link(self):
        with tempfile.TemporaryDirectory(prefix="ts-xexpr-") as tmp:
            base = Path(tmp)
            source_root = base / "addons/tome-orcs/tome-orcs/data/talents/test.lua"
            source_root.parent.mkdir(parents=True)
            source_root.write_text(self.SOURCE, encoding="utf-8")
            overlay = base / "overlay"
            (overlay / "game/addons").mkdir(parents=True)
            os.symlink(
                base / "addons/tome-orcs", overlay / "game/addons/tome-orcs"
            )
            self.assertEqual(
                xexpr.source_path("@1.7.6/data-orcs/talents/test.lua", overlay),
                source_root,
            )

    def test_dlc_source_is_verified_end_to_end(self):
        with tempfile.TemporaryDirectory(prefix="ts-xexpr-") as tmp:
            root = Path(tmp)
            source = (
                root
                / "game/addons/tome-cults/tome-cults/data/talents/test.lua"
            )
            source.parent.mkdir(parents=True)
            source.write_text(self.SOURCE, encoding="utf-8")
            row, contexts = self._fixture(
                [("a", 2.0, 40, 4.0), ("b", 2.0, 100, 10.0)]
            )
            for calls in row["calls"].values():
                calls[0]["caller"]["source"] = "@1.7.6/data-cults/talents/test.lua"
            rendered = xexpr.verify_slot("T_TEST", self.SLOT, row, contexts, root=root)
        self.assertEqual(rendered["status"], "ok")
        self.assertEqual(rendered["evidence"]["x_contexts"], 2)
        self.assertEqual(
            rendered["evidence"]["x_source"]["file"],
            "data-cults/talents/test.lua",
        )

    def test_jsonl_contexts_aggregate_by_id(self):
        with tempfile.TemporaryDirectory(prefix="ts-xexpr-") as tmp:
            path = Path(tmp) / "contexts.jsonl"
            baseline = {
                "context_id": "baseline",
                "context_hash": "hash-baseline",
                "effective_level": 2,
            }
            targeted = {
                "context_id": "T_TEST:interior",
                "context_hash": "hash-targeted",
                "effective_level": 3,
            }
            lines = [
                {
                    "talent_id": "T_A",
                    "contexts": [baseline],
                    "targeted": [targeted],
                },
                {"talent_id": "T_B", "contexts": [baseline], "targeted": []},
            ]
            path.write_text(
                "\n".join(json.dumps(line) for line in lines) + "\n",
                encoding="utf-8",
            )
            contexts = xexpr.load_contexts(path)
        self.assertEqual(set(contexts), {"baseline", "T_TEST:interior"})
        self.assertFalse(contexts.conflicts)

    def test_conflicting_context_hash_fails_closed(self):
        with tempfile.TemporaryDirectory(prefix="ts-xexpr-") as tmp:
            path = Path(tmp) / "contexts.jsonl"
            first = {"context_id": "baseline", "context_hash": "hash-a"}
            second = {"context_id": "baseline", "context_hash": "hash-b"}
            path.write_text(
                json.dumps({"contexts": [first]})
                + "\n"
                + json.dumps({"contexts": [second]})
                + "\n",
                encoding="utf-8",
            )
            contexts = xexpr.load_contexts(path)
        self.assertIn("baseline", contexts.conflicts)
        row, fixture = self._fixture([("baseline", 2.0, 40, 4.0)])
        merged = xexpr.Contexts(fixture)
        xexpr.merge_contexts(merged, contexts)
        rendered = xexpr.verify_slot("T_TEST", self.SLOT, row, merged)
        self.assertEqual(rendered["status"], "needs_manual")
        self.assertEqual(rendered["reason"], "conflicting_context_hash")

    def test_missing_context_hash_is_a_conflict(self):
        with tempfile.TemporaryDirectory(prefix="ts-xexpr-") as tmp:
            path = Path(tmp) / "contexts.jsonl"
            first = {"context_id": "baseline"}
            second = {"context_id": "baseline", "context_hash": "hash-b"}
            path.write_text(
                json.dumps({"contexts": [first]})
                + "\n"
                + json.dumps({"contexts": [second]})
                + "\n",
                encoding="utf-8",
            )
            contexts = xexpr.load_contexts(path)
        self.assertIn("baseline", contexts.conflicts)
        merged = xexpr.Contexts()
        merged["baseline"] = {"context_id": "baseline", "context_hash": "hash-a"}
        xexpr.merge_contexts(merged, {"baseline": {"context_id": "baseline"}})
        self.assertIn("baseline", merged.conflicts)

    def test_load_rows_uses_contexts_jsonl(self):
        with tempfile.TemporaryDirectory(prefix="ts-export-") as tmp:
            artifacts = Path(tmp)
            (artifacts / "phase0.jsonl").write_text(
                json.dumps({"talent_id": "T_A", "slots": []}) + "\n",
                encoding="utf-8",
            )
            (artifacts / "contexts.jsonl").write_text(
                json.dumps(
                    {
                        "contexts": [
                            {"context_id": "baseline", "context_hash": "hash-a"}
                        ]
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            rows = export.load_rows(artifacts)
        self.assertEqual(set(rows.contexts), {"baseline"})

    def test_non_x_fragment_is_unchanged(self):
        with tempfile.TemporaryDirectory(prefix="ts-xexpr-") as tmp:
            root = self._source_root(Path(tmp))
            row, contexts = self._fixture([("a", 2.0, 40, 4.0)])
            x_slot = dict(self.SLOT)
            x_slot.update(
                {
                    "status": "correlated",
                    "format_ordinal": 1,
                    "arg_index": 1,
                    "call_args": [4, 5, 0, 40, 35],
                    "call_args_stable": True,
                    "arg_values": {"baseline": 4},
                }
            )
            normal = {
                "kind": "numeric",
                "status": "correlated",
                "slot_id": "T_TEST:1",
                "call": {"fn": "combatTalentScale", "ordinal": 2, "kind": "primitive"},
                "transform": ["identity"],
                "call_args": ["T_TEST", 4, 15],
                "call_args_stable": True,
                "arg_values": {"baseline": 5},
            }
            row.update({"slots": [x_slot, normal], "formats": {}, "texts": {}})
            payload = export.build_export(
                [row], ["T_TEST"], contexts=contexts, source_root=root
            )
            before = wiki.render_slot("T_TEST", normal)
        self.assertEqual(payload["slots"]["T_TEST:0"]["status"], "ok")
        self.assertEqual(payload["slots"]["T_TEST:1"]["fragment"], before["fragment"])
        self.assertEqual(payload["slots"]["T_TEST:1"]["args"], before["args"])


    # --- Phase 5 A3a: anomaly Paradox Spellpower x -------------------------

    PARADOX_HELPER_SOURCE = """getAnomalyRadius = function(self, t)
	local radius = math.floor(self:combatLimit(getParadoxSpellpower(self, t), 6, 2, 20, 4, 100))
	return radius
end

newTalent{
	name = "Anomaly Test",
	radius = function(self, t) return getAnomalyRadius(self, t) end,
}
"""

    PARADOX_INFO_SOURCE = """newTalent{
	name = "Anomaly Temporal Storm",
	info = function(self, t)
		local damage = self:combatScale(getParadoxSpellpower(self, t), 10, 10, 50, 100, 0.75)
		return damage
	end,
}
"""

    @staticmethod
    def _paradox_modifier(paradox: float) -> float:
        value = math.sqrt(paradox / 300.0) if paradox >= 300 else paradox / 300.0
        return min(max(value, 0.5), 1.5)

    def _write_anomaly_source(self, root: Path, source: str) -> None:
        path = root / "game/modules/tome/data/talents/chronomancy/anomalies.lua"
        path.parent.mkdir(parents=True)
        path.write_text(source, encoding="utf-8")

    def _paradox_fixture(
        self,
        slot_id: str,
        *,
        fn: str = "combatLimit",
        values,
        fragment: str | None = None,
        line: int = 2,
    ):
        talents = {
            "combatLimit": (6, 2, 20, 4, 100),
            "combatScale": (10, 10, 50, 100, 0.75),
        }
        tail = talents[fn]
        contexts = {}
        calls = {}
        for context_id, spellpower, paradox, overrides in values:
            expected = spellpower * self._paradox_modifier(paradox)
            args = [overrides.get("x", expected), *tail]
            contexts[context_id] = {
                "context_id": context_id,
                "effective_level": 2.0,
                "raw_level": 2.0,
                "mastery": 1.0,
                "player": {"stats": {}},
                "derived": {
                    "spellpower": spellpower,
                    "paradox": paradox,
                    "max_paradox": 300,
                },
            }
            calls[context_id] = [
                {
                    "fn": fn,
                    "ordinal": 1,
                    "args": args,
                    "result": 1.0,
                    "caller": {
                        "source": "@1.7.6/data/talents/chronomancy/anomalies.lua",
                        "line": line,
                    },
                }
            ]
        row = {"talent_id": slot_id.rsplit(":", 1)[0], "calls": calls}
        if fragment is None:
            if fn == "combatLimit":
                fragment = "{{cl|<x>|6|2|20|4|100}}"
            else:
                fragment = "{{cs|<x>|10|10|50|100|0.75}}"
        slot = {
            "kind": "numeric",
            "slot_id": slot_id,
            "status": "needs_manual",
            "call": {"fn": fn, "ordinal": 1, "kind": "primitive"},
            "transform": ["identity"],
            "args": ["<x>", *[str(item) for item in tail]],
            "fragment": fragment,
            "manual_fields": ["x"],
            "evidence": {},
        }
        return row, contexts, slot

    def test_paradox_atom_recovers_from_helper_preamble(self):
        values = [
            ("low", 75, 100, {}),
            ("high", 50, 100, {}),
            ("above-optimum", 75, 400, {}),
        ]
        row, contexts, slot = self._paradox_fixture(
            "T_ANOMALY_FLAWED_DESIGN:0", values=values
        )
        with tempfile.TemporaryDirectory(prefix="ts-xexpr-") as tmp:
            root = Path(tmp)
            self._write_anomaly_source(root, self.PARADOX_HELPER_SOURCE)
            rendered = xexpr.verify_slot(
                "T_ANOMALY_FLAWED_DESIGN", slot, row, contexts, root=root
            )
        self.assertEqual(rendered["status"], "ok")
        self.assertEqual(
            rendered["fragment"], "{{cl|Paradox Spellpower|6|2|20|4|100}}"
        )
        self.assertEqual(rendered["args"][0], "Paradox Spellpower")
        self.assertEqual(rendered["evidence"]["x_expression"], "Paradox Spellpower")
        self.assertEqual(rendered["evidence"]["x_contexts"], 3)
        self.assertEqual(
            rendered["evidence"]["x_source"]["file"],
            "data/talents/chronomancy/anomalies.lua",
        )
        self.assertNotIn("manual_fields", rendered)

    def test_paradox_atom_recovers_from_talent_info(self):
        values = [("a", 75, 100, {}), ("b", 50, 300, {})]
        row, contexts, slot = self._paradox_fixture(
            "T_ANOMALY_TEMPORAL_STORM:0",
            fn="combatScale",
            values=values,
            line=4,
        )
        with tempfile.TemporaryDirectory(prefix="ts-xexpr-") as tmp:
            root = Path(tmp)
            self._write_anomaly_source(root, self.PARADOX_INFO_SOURCE)
            rendered = xexpr.verify_slot(
                "T_ANOMALY_TEMPORAL_STORM", slot, row, contexts, root=root
            )
        self.assertEqual(rendered["status"], "ok")
        self.assertEqual(
            rendered["fragment"], "{{cs|Paradox Spellpower|10|10|50|100|0.75}}"
        )
        self.assertEqual(rendered["evidence"]["x_contexts"], 2)

    def test_paradox_atom_requires_every_context(self):
        values = [
            ("a", 75, 100, {}),
            ("b", 75, 100, {"x": 999.0}),
        ]
        row, contexts, slot = self._paradox_fixture(
            "T_ANOMALY_FLAWED_DESIGN:0", values=values
        )
        with tempfile.TemporaryDirectory(prefix="ts-xexpr-") as tmp:
            root = Path(tmp)
            self._write_anomaly_source(root, self.PARADOX_HELPER_SOURCE)
            rendered = xexpr.verify_slot(
                "T_ANOMALY_FLAWED_DESIGN", slot, row, contexts, root=root
            )
        self.assertEqual(rendered["status"], "needs_manual")
        self.assertEqual(rendered["reason"], "unverified_x")
        self.assertEqual(rendered["fragment"], "{{cl|<x>|6|2|20|4|100}}")
        self.assertNotIn("Paradox Spellpower", rendered["fragment"])

    def test_paradox_target_does_not_widen_to_wrapped_expression(self):
        # Numerically exact, but not the free-text atom; fail closed.
        source = """getAnomalyRadius = function(self, t)
	local radius = math.floor(self:combatLimit(getParadoxSpellpower(self, t) + 1, 6, 2, 20, 4, 100))
	return radius
end

newTalent{
	name = "Anomaly Test",
	radius = function(self, t) return getAnomalyRadius(self, t) end,
}
"""
        row, contexts, slot = self._paradox_fixture(
            "T_ANOMALY_FLAWED_DESIGN:0",
            values=[("a", 75, 100, {"x": 38.5})],
        )
        with tempfile.TemporaryDirectory(prefix="ts-xexpr-") as tmp:
            root = Path(tmp)
            self._write_anomaly_source(root, source)
            rendered = xexpr.verify_slot(
                "T_ANOMALY_FLAWED_DESIGN", slot, row, contexts, root=root
            )
        self.assertEqual(rendered["status"], "needs_manual")
        self.assertEqual(rendered["reason"], "unverified_x")
        self.assertIn("<x>", rendered["fragment"])

    def test_paradox_random_slots_stay_sampled(self):
        for slot_id in (
            "T_ANOMALY_DISPLACEMENT_SHIELD:0",
            "T_ANOMALY_FLAWED_DESIGN:1",
        ):
            with self.subTest(slot_id=slot_id):
                slot = {
                    "kind": "numeric",
                    "slot_id": slot_id,
                    "status": "needs_manual",
                    "call": {"fn": "combatScale", "ordinal": 1, "kind": "primitive"},
                    "transform": ["identity"],
                    "args": ["<x>", "10", "10", "50", "100", "0.75"],
                    "fragment": "{{cs|<x>|10|10|50|100|0.75}}",
                    "manual_fields": ["x"],
                    "evidence": {},
                }
                rendered = xexpr.verify_slot(
                    slot_id.rsplit(":", 1)[0], slot, {"calls": {}}, {}
                )
                self.assertEqual(rendered["status"], "needs_manual")
                self.assertEqual(rendered["reason"], "stubbed_randomness")
                self.assertIn("<x>", rendered["fragment"])
                self.assertIn("x_randomness", rendered["evidence"])
                self.assertEqual(
                    rendered["evidence"]["x_randomness"]["source"],
                    "game/modules/tome/data/talents/chronomancy/anomalies.lua:"
                    + ("28-31" if "DISPLACEMENT" in slot_id else "39-42"),
                )

    def test_non_target_anomaly_slot_is_unchanged(self):
        # The same helper preamble is out of A3a scope; its reason must not move.
        row, contexts, slot = self._paradox_fixture(
            "T_ANOMALY_BLINK:0", values=[("a", 75, 100, {})]
        )
        with tempfile.TemporaryDirectory(prefix="ts-xexpr-") as tmp:
            root = Path(tmp)
            self._write_anomaly_source(root, self.PARADOX_HELPER_SOURCE)
            rendered = xexpr.verify_slot(
                "T_ANOMALY_BLINK", slot, row, contexts, root=root
            )
        self.assertEqual(rendered["status"], "needs_manual")
        self.assertEqual(rendered["reason"], "no_source_candidate")
        self.assertIn("<x>", rendered["fragment"])


class CompositeXTests(unittest.TestCase):
    """A3b composite/free-text x targets."""

    SOURCE = "@1.7.6/data/talents/sample.lua"

    def _root(self, relative: str, source: str):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = Path(directory.name) / "game/modules/tome" / relative
        path.parent.mkdir(parents=True)
        path.write_text(source, encoding="utf-8")
        return Path(directory.name), path

    def _context(self, context_id, *, level=2.0, mastery=1.15, str_value=40,
                 steam=None, talents=None):
        context = {
            "context_id": context_id,
            "effective_level": level,
            "raw_level": level,
            "mastery": mastery,
            "player": {"stats": {"str": str_value}},
            "derived": {},
            "talents": dict(talents or {}),
        }
        if steam is not None:
            context["derived"]["steam"] = steam
        return context

    def _slot(self, slot_id, fragment, fn, ordinal):
        return {
            "slot_id": slot_id,
            "kind": "numeric",
            "status": "needs_manual",
            "call": {"fn": fn, "ordinal": ordinal, "kind": "primitive"},
            "transform": ["identity"],
            "args": ["<x>", "1"],
            "fragment": fragment,
            "manual_fields": ["x"],
            "evidence": {},
        }

    def _call(self, fn, ordinal, args, source, line, result=None):
        return {
            "fn": fn,
            "ordinal": ordinal,
            "args": list(args),
            "argc": len(args),
            "result": result if result is not None else args[0],
            "caller": {"source": source, "line": line},
        }

    def test_cleave_hate_zero_and_full_endpoints(self):
        source = """newTalent{
	name = "Cleave",
	getDamageMultiplier = function(self, t, hate)
		return self:combatLimit(self:getTalentLevel(t) * self:getStr() * getHateMultiplier(self, 0.5, 1.0, false, hate), 1, 0, 0, 0.79, 500)
	end,
}
"""
        relative = "data/talents/cursed/slaughter.lua"
        root, _ = self._root(relative, source)
        cases = (("c1", 2.0, 40), ("c2", 3.0, 100), ("c3", 1.0, 10))
        contexts = {cid: self._context(cid, level=level, str_value=str_value)
                    for cid, level, str_value in cases}
        calls = {}
        for cid, level, str_value in cases:
            x_zero = level * str_value * 0.5
            x_full = level * str_value * 1.0
            calls[cid] = [
                self._call("combatLimit", 1, (x_zero, 1, 0, 0, 0.79, 500),
                           "@1.7.6/" + relative, 4),
                self._call("combatLimit", 2, (x_full, 1, 0, 0, 0.79, 500),
                           "@1.7.6/" + relative, 4),
            ]
        row = {"talent_id": "T_CLEAVE", "contexts": list(contexts),
               "calls": calls, "slots": []}
        zero = self._slot("T_CLEAVE:0", "{{cl|<x>|100|0|0|79|500}}",
                          "combatLimit", 1)
        full = self._slot("T_CLEAVE:1", "{{cl|<x>|100|0|0|79|500}}",
                          "combatLimit", 2)

        rendered_zero = xexpr.verify_slot(
            "T_CLEAVE", zero, row, contexts, root=root
        )
        rendered_full = xexpr.verify_slot(
            "T_CLEAVE", full, row, contexts, root=root
        )

        self.assertEqual(rendered_zero["status"], "ok")
        self.assertIn("Talent Level * Str * 0.5", rendered_zero["fragment"])
        self.assertIn("hate 0", rendered_zero["evidence"]["x_detail"])
        self.assertEqual(rendered_full["status"], "ok")
        self.assertIn("Talent Level * Str * 1", rendered_full["fragment"])
        self.assertIn("hate 100", rendered_full["evidence"]["x_detail"])

    def test_emergency_steam_purge_min_steam_atom(self):
        source = """newTalent{
	name = "Emergency Steam Purge",
	getFactor = function(self, t)
		return self:combatScale(math.min(self:getSteam(), 50), 15, 0, 50, 50, 1) / 50
	end,
}
"""
        relative = "data/talents/steam/engineering.lua"
        root, _ = self._root(relative, source)
        cases = (("c0", 0), ("c50", 50), ("c100", 100))
        contexts = {cid: self._context(cid, steam=steam)
                    for cid, steam in cases}
        calls = {
            cid: [self._call("combatScale", 1, (min(steam, 50), 15, 0, 50, 50, 1),
                             "@1.7.6/" + relative, 4)]
            for cid, steam in cases
        }
        row = {"talent_id": "T_EMERGENCY_STEAM_PURGE", "contexts": list(contexts),
               "calls": calls, "slots": []}
        slot = self._slot(
            "T_EMERGENCY_STEAM_PURGE:3",
            "({{cs|<x>|15|0|50|50|1}} * 2)",
            "combatScale",
            1,
        )
        rendered = xexpr.verify_slot(
            "T_EMERGENCY_STEAM_PURGE", slot, row, contexts, root=root
        )
        self.assertEqual(rendered["status"], "ok")
        self.assertIn("({{cs|min(Steam, 50)|15|0|50|50|1}} * 2)",
                      rendered["fragment"])

    def test_sanctuary_gloom_sum_atom(self):
        source = """local function gloomTalentsMindpower(self)
	return self:combatScale(self:getTalentLevel(self.T_GLOOM) + self:getTalentLevel(self.T_WEAKNESS) + self:getTalentLevel(self.T_MINDROT) + self:getTalentLevel(self.T_SANCTUARY), 1, 1, 40, 20, 0.7)
end

newTalent{
	name = "Sanctuary",
	info = function(self, t)
		local mindpowerChange = gloomTalentsMindpower(self)
		return ("x"):tformat(mindpowerChange)
	end,
}
"""
        relative = "data/talents/cursed/gloom.lua"
        root, _ = self._root(relative, source)
        cases = (
            ("c2", 2.0, {}),
            ("c4", 4.0, {}),
            ("gloom", 2.0, {"T_GLOOM": 5}),
            ("weakness", 2.0, {"T_WEAKNESS": 5}),
            ("mindrot", 2.0, {"T_MINDROT": 5}),
        )
        contexts = {
            cid: self._context(cid, level=level, talents=talents)
            for cid, level, talents in cases
        }
        x_values = {
            cid: level + sum(5 * 1.15 for _ in talents.values())
            for cid, level, talents in cases
        }
        calls = {
            cid: [self._call("combatScale", 1, (x_values[cid], 1, 1, 40, 20, 0.7),
                             "@1.7.6/" + relative, 8)]
            for cid in contexts
        }
        row = {"talent_id": "T_SANCTUARY", "contexts": list(contexts),
               "calls": calls, "slots": []}
        slot = self._slot("T_SANCTUARY:1", "{{cs|<x>|1|1|40|20|0.7}}",
                          "combatScale", 1)
        rendered = xexpr.verify_slot(
            "T_SANCTUARY", slot, row, contexts, root=root
        )
        self.assertEqual(rendered["status"], "ok")
        self.assertEqual(
            rendered["fragment"],
            "{{cs|(Total Talent Levels in {{c|Gloom}} category)|1|1|40|20|0.7}}",
        )

    def test_gloom_mindpower_atom_reference_contexts(self):
        source = """local function gloomTalentsMindpower(self)
	return self:combatScale(self:getTalentLevel(self.T_GLOOM) + self:getTalentLevel(self.T_WEAKNESS) + self:getTalentLevel(self.T_MINDROT) + self:getTalentLevel(self.T_SANCTUARY), 1, 1, 40, 20, 0.7)
end

newTalent{
	name = "Gloom",
	info = function(self, t)
		local mindpowerChange = gloomTalentsMindpower(self)
		return ("x"):tformat(mindpowerChange)
	end,
}
"""
        relative = "data/talents/cursed/gloom.lua"
        root, _ = self._root(relative, source)
        cases = (
            ("baseline", 2.0, {}),
            ("effective-5", 5.0, {}),
            ("ref-weakness-0", 2.0, {"T_WEAKNESS": 0}),
            ("ref-weakness-5", 2.0, {"T_WEAKNESS": 5}),
            ("ref-mindrot-0", 2.0, {"T_MINDROT": 0}),
            ("ref-mindrot-5", 2.0, {"T_MINDROT": 5}),
            ("ref-sanctuary-0", 2.0, {"T_SANCTUARY": 0}),
            ("ref-sanctuary-5", 2.0, {"T_SANCTUARY": 5}),
        )
        contexts = {
            cid: self._context(cid, level=level, talents=talents)
            for cid, level, talents in cases
        }
        x_values = {
            cid: level + sum(float(raw) * 1.15 for raw in talents.values())
            for cid, level, talents in cases
        }
        calls = {
            cid: [self._call("combatScale", 3, (x_values[cid], 1, 1, 40, 20, 0.7),
                             "@1.7.6/" + relative, 8)]
            for cid in contexts
        }
        row = {"talent_id": "T_GLOOM", "contexts": list(contexts),
               "calls": calls, "slots": []}
        slot = self._slot("T_GLOOM:2", "{{cs|<x>|1|1|40|20|0.7}}",
                          "combatScale", 3)
        rendered = xexpr.verify_slot(
            "T_GLOOM", slot, row, contexts, root=root
        )
        self.assertEqual(rendered["status"], "ok")
        self.assertEqual(
            rendered["fragment"],
            "{{cs|(Total Talent Levels in {{c|Gloom}} category)|1|1|40|20|0.7}}",
        )
        self.assertEqual(rendered["evidence"]["x_contexts"], len(cases))
        self.assertEqual(rendered["evidence"]["x_source"]["file"], relative)
        self.assertEqual(rendered["evidence"]["x_source"]["line"], 2)

    def test_gloom_x_slot_guard_and_missing_contexts_fail_closed(self):
        source = """local function gloomTalentsMindpower(self)
	return self:combatScale(self:getTalentLevel(self.T_GLOOM) + self:getTalentLevel(self.T_WEAKNESS) + self:getTalentLevel(self.T_MINDROT) + self:getTalentLevel(self.T_SANCTUARY), 1, 1, 40, 20, 0.7)
end

newTalent{
	name = "Gloom",
	info = function(self, t)
		local mindpowerChange = gloomTalentsMindpower(self)
		return ("x"):tformat(mindpowerChange)
	end,
}
"""
        relative = "data/talents/cursed/gloom.lua"
        root, _ = self._root(relative, source)
        cases = (
            ("baseline", 2.0, {}),
            ("ref-weakness-5", 2.0, {"T_WEAKNESS": 5}),
            ("ref-mindrot-5", 2.0, {"T_MINDROT": 5}),
            ("ref-sanctuary-5", 2.0, {"T_SANCTUARY": 5}),
        )
        contexts = {
            cid: self._context(cid, level=level, talents=talents)
            for cid, level, talents in cases
        }
        x_values = {
            cid: level + sum(float(raw) * 1.15 for raw in talents.values())
            for cid, level, talents in cases
        }
        calls = {
            cid: [self._call("combatScale", 3, (x_values[cid], 1, 1, 40, 20, 0.7),
                             "@1.7.6/" + relative, 8)]
            for cid in contexts
        }
        row = {"talent_id": "T_GLOOM", "contexts": list(contexts),
               "calls": calls, "slots": []}
        self.assertEqual(
            xexpr.GLOOM_X_SLOTS,
            frozenset({"T_SANCTUARY:1", "T_GLOOM:2"}),
        )
        for slot_id in ("T_GLOOM:0", "T_GLOOM:1", "T_GLOOM:3",
                        "T_SANCTUARY:0", "T_SANCTUARY:2"):
            with self.subTest(slot_id=slot_id):
                slot = self._slot(slot_id, "{{cs|<x>|1|1|40|20|0.7}}",
                                  "combatScale", 3)
                rendered = xexpr.verify_slot(
                    slot_id.rsplit(":", 1)[0], slot, row, contexts, root=root
                )
                self.assertEqual(rendered["status"], "needs_manual")
                self.assertEqual(rendered["reason"], "no_source_candidate")
        missing = dict(contexts)
        missing.pop("ref-sanctuary-5")
        slot = self._slot("T_GLOOM:2", "{{cs|<x>|1|1|40|20|0.7}}",
                          "combatScale", 3)
        rendered = xexpr.verify_slot(
            "T_GLOOM", slot, row, missing, root=root
        )
        self.assertEqual(rendered["status"], "needs_manual")
        self.assertEqual(rendered["reason"], "incomplete_contexts")
        self.assertIn("<x>", rendered["fragment"])
        rendered = xexpr.verify_slot("T_GLOOM", slot, row, None, root=root)
        self.assertEqual(rendered["status"], "needs_manual")
        self.assertEqual(rendered["reason"], "no_contexts")
        self.assertIn("<x>", rendered["fragment"])

    def test_hate_endpoint_ambiguity_fails_closed(self):
        source = """newTalent{
	name = "Cleave",
	getDamageMultiplier = function(self, t, hate)
		return self:combatLimit(self:getTalentLevel(t) * self:getStr() * getHateMultiplier(self, 0.5, 1.0, false, hate), 1, 0, 0, 0.79, 500)
	end,
}
"""
        relative = "data/talents/cursed/slaughter.lua"
        root, _ = self._root(relative, source)
        # Level 0 makes both source endpoints evaluate to the same x, so the
        # endpoint is not identifiable from the recorded contexts.
        contexts = {cid: self._context(cid, level=0.0)
                    for cid in ("c1", "c2")}
        calls = {
            cid: [self._call("combatLimit", 1, (0, 1, 0, 0, 0.79, 500),
                             "@1.7.6/" + relative, 4)]
            for cid in contexts
        }
        row = {"talent_id": "T_CLEAVE", "contexts": list(contexts),
               "calls": calls, "slots": []}
        slot = self._slot("T_CLEAVE:0", "{{cl|<x>|100|0|0|79|500}}",
                          "combatLimit", 1)
        rendered = xexpr.verify_slot("T_CLEAVE", slot, row, contexts, root=root)
        self.assertEqual(rendered["status"], "needs_manual")
        self.assertEqual(rendered["reason"], "ambiguous_x_candidate")

    def test_hate_value_off_endpoint_fails_closed(self):
        source = """newTalent{
	name = "Cleave",
	getDamageMultiplier = function(self, t, hate)
		return self:combatLimit(self:getTalentLevel(t) * self:getStr() * getHateMultiplier(self, 0.5, 1.0, false, hate), 1, 0, 0, 0.79, 500)
	end,
}
"""
        relative = "data/talents/cursed/slaughter.lua"
        root, _ = self._root(relative, source)
        contexts = {cid: self._context(cid) for cid in ("c1", "c2")}
        calls = {
            cid: [self._call("combatLimit", 1, (2.0 * 40 * 0.75, 1, 0, 0, 0.79, 500),
                             "@1.7.6/" + relative, 4)]
            for cid in contexts
        }
        row = {"talent_id": "T_CLEAVE", "contexts": list(contexts),
               "calls": calls, "slots": []}
        slot = self._slot("T_CLEAVE:0", "{{cl|<x>|100|0|0|79|500}}",
                          "combatLimit", 1)
        rendered = xexpr.verify_slot("T_CLEAVE", slot, row, contexts, root=root)
        self.assertEqual(rendered["status"], "needs_manual")
        self.assertEqual(rendered["reason"], "unverified_hate_endpoint")

    def test_missing_steam_input_keeps_target_manual(self):
        source = """newTalent{
	name = "Emergency Steam Purge",
	getFactor = function(self, t)
		return self:combatScale(math.min(self:getSteam(), 50), 15, 0, 50, 50, 1) / 50
	end,
}
"""
        relative = "data/talents/steam/engineering.lua"
        root, _ = self._root(relative, source)
        contexts = {
            "missing": self._context("missing"),
            "c50": self._context("c50", steam=50),
        }
        calls = {
            "missing": [self._call("combatScale", 1, (0, 15, 0, 50, 50, 1),
                                   "@1.7.6/" + relative, 4)],
            "c50": [self._call("combatScale", 1, (50, 15, 0, 50, 50, 1),
                               "@1.7.6/" + relative, 4)],
        }
        row = {"talent_id": "T_EMERGENCY_STEAM_PURGE", "contexts": list(contexts),
               "calls": calls, "slots": []}
        slot = self._slot(
            "T_EMERGENCY_STEAM_PURGE:3",
            "({{cs|<x>|15|0|50|50|1}} * 2)",
            "combatScale",
            1,
        )
        rendered = xexpr.verify_slot(
            "T_EMERGENCY_STEAM_PURGE", slot, row, contexts, root=root
        )
        self.assertEqual(rendered["status"], "needs_manual")
        self.assertEqual(rendered["reason"], "steam_unavailable")


class ScorecardTests(unittest.TestCase):
    def test_parameter_normalization(self):
        self.assertEqual(scorecard.normalize_param(" 40% "), "40")
        self.assertEqual(scorecard.normalize_param("0,75"), "0.75")
        self.assertEqual(scorecard.normalize_param("<x>"), "<x>")

    def test_report_counts_slots_and_page_matches(self):
        with tempfile.TemporaryDirectory(prefix="ts-scorecard-") as tmp:
            root = Path(tmp)
            export_dir = root / "export"
            wiki_root = root / "wiki"
            page_dir = wiki_root / "Page_(talent)"
            export_dir.mkdir()
            page_dir.mkdir(parents=True)
            (page_dir / "page").write_text(
                "|desc=\nDeals {{cts|4|15|0.75}} damage.\n}}", encoding="utf-8"
            )
            slots = {
                "T_X:0": {
                    "status": "ok",
                    "fragment": "{{cts|4|15|0.75}}",
                    "call": {"fn": "combatTalentScale"},
                },
                "T_X:1": {"status": "no_annotation", "reason": "assumed_static"},
                "T_X:2": {"status": "sampled", "reason": "no_transform_fit"},
            }
            (export_dir / "slots.json").write_text(json.dumps(slots), encoding="utf-8")
            (export_dir / "talents.json").write_text(
                json.dumps(
                    {"T_X": {"talent_id": "T_X", "slots": list(slots)}}
                ),
                encoding="utf-8",
            )
            manifest = {
                "talents": [
                    {
                        "talent_id": "T_X",
                        "family": "scale",
                        "version_bucket": "1.7.6",
                        "page_version": "1.7.6",
                        "wiki_dir": "Page_(talent)",
                    }
                ]
            }
            report = scorecard.build_report(export_dir, manifest, wiki_root)

        self.assertEqual(report["totals"]["static"], 1)
        self.assertEqual(report["totals"]["scaling"], 2)
        self.assertEqual(report["totals"]["ok"], 1)
        self.assertEqual(report["totals"]["sampled"], 1)
        self.assertEqual(report["totals"]["page_match"], 1)
        self.assertFalse(report["talents"][0]["complete"])

    def test_conditional_fragment_is_excluded_from_scaling(self):
        self.assertEqual(
            scorecard._slot_bucket(
                {"status": "no_annotation", "reason": "conditional_fragment"}
            ),
            "conditional",
        )
        with tempfile.TemporaryDirectory(prefix="ts-scorecard-") as tmp:
            root = Path(tmp)
            export_dir = root / "export"
            wiki_root = root / "wiki"
            export_dir.mkdir()
            wiki_root.mkdir()
            slots = {
                "T_X:0": {
                    "status": "ok",
                    "fragment": "{{cts|4|15|0.75}}",
                    "call": {"fn": "combatTalentScale"},
                },
                "T_X:1": {"status": "no_annotation", "reason": "conditional_fragment"},
            }
            (export_dir / "slots.json").write_text(json.dumps(slots), encoding="utf-8")
            (export_dir / "talents.json").write_text(
                json.dumps(
                    {"T_X": {"talent_id": "T_X", "slots": list(slots)}}
                ),
                encoding="utf-8",
            )
            manifest = {
                "talents": [
                    {
                        "talent_id": "T_X",
                        "family": "scale",
                        "version_bucket": "1.7.6",
                        "page_version": "1.7.6",
                        "wiki_dir": None,
                    }
                ]
            }
            report = scorecard.build_report(export_dir, manifest, wiki_root)

        self.assertEqual(report["totals"]["conditional"], 1)
        self.assertEqual(report["totals"]["sampled"], 0)
        self.assertEqual(report["totals"]["scaling"], 1)
        self.assertEqual(report["totals"]["ok"], 1)
        self.assertEqual(report["talents"][0]["conditional"], 1)
        self.assertTrue(report["talents"][0]["complete"])


class ExpressionTests(unittest.TestCase):
    """Bounded compound-expression recovery over recorded calls."""

    CONTEXTS = ("c1", "c2", "c3", "c4", "c5", "c6", "c7", "c8")
    SOURCE = "@1.7.6/data/talents/sample.lua"
    SOURCE_TEXT = (
        "function basic(self, t)\n"
        "  return self:combatTalentScale(t, 1, 2.5)\n"
        "end\n"
        "\n"
        "function Class:method(self, t)\n"
        "  return getHateMultiplier(self, 0.3, 1, false, hate)\n"
        "end\n"
        "\n"
        "local function localname(self, t)\n"
        "  return self:combatTalentScale(t, 2, 10)\n"
        "end\n"
        "\n"
        "getDamage = function(self, t)\n"
        "  return self:combatTalentScale(t, 3, 5)\n"
        "end\n"
    )

    @classmethod
    def setUpClass(cls):
        cls._source_dir = tempfile.TemporaryDirectory()
        source = Path(cls._source_dir.name) / "game/modules/tome/data/talents/sample.lua"
        source.parent.mkdir(parents=True)
        source.write_text(cls.SOURCE_TEXT, encoding="utf-8")
        cls.source_root = Path(cls._source_dir.name)

    @classmethod
    def tearDownClass(cls):
        cls._source_dir.cleanup()
    # Independent movement on every axis keeps a synthetic fit identifiable.
    DESIGN = (
        {"tl": 1.0, "str": 10.0, "dex": 15.0, "mag": 12.0, "wil": 18.0, "cun": 20.0, "con": 22.0},
        {"tl": 2.0, "str": 20.0, "dex": 25.0, "mag": 27.0, "wil": 33.0, "cun": 35.0, "con": 40.0},
        {"tl": 3.0, "str": 30.0, "dex": 40.0, "mag": 44.0, "wil": 51.0, "cun": 50.0, "con": 57.0},
        {"tl": 4.0, "str": 45.0, "dex": 55.0, "mag": 62.0, "wil": 70.0, "cun": 65.0, "con": 80.0},
        {"tl": 5.0, "str": 55.0, "dex": 70.0, "mag": 75.0, "wil": 85.0, "cun": 80.0, "con": 95.0},
        {"tl": 2.5, "str": 15.0, "dex": 20.0, "mag": 18.0, "wil": 25.0, "cun": 28.0, "con": 30.0},
        {"tl": 1.5, "str": 38.0, "dex": 48.0, "mag": 52.0, "wil": 60.0, "cun": 58.0, "con": 68.0},
        {"tl": 4.5, "str": 60.0, "dex": 65.0, "mag": 80.0, "wil": 90.0, "cun": 95.0, "con": 105.0},
    )

    @classmethod
    def _context(cls, context_id: str, design: dict) -> dict:
        return {
            "context_id": context_id,
            "effective_level": design["tl"],
            "raw_level": 2.0,
            "mastery": 1.15,
            "player": {
                "level": 25,
                "max_life": 400,
                "life": 400,
                "stats": {
                    "str": design["str"],
                    "dex": design["dex"],
                    "mag": design["mag"],
                    "wil": design["wil"],
                    "cun": design["cun"],
                    "con": design["con"],
                },
            },
            "derived": {
                "mindpower": 50.0,
                "spellpower": 50.0,
                "physicalpower": 50.0,
                "steampower": 50.0,
            },
        }

    def _contexts(self):
        return {
            context_id: self._context(context_id, design)
            for context_id, design in zip(self.CONTEXTS, self.DESIGN)
        }

    @classmethod
    def _call(cls, fn, ordinal, result, args, line):
        return {
            "fn": fn,
            "ordinal": ordinal,
            "result": result,
            "args": list(args),
            "argc": len(args),
            "caller": {"source": cls.SOURCE, "line": line},
        }

    def _row(self, calls_by_context, targets):
        calls = {}
        for index, context_id in enumerate(self.CONTEXTS):
            calls[context_id] = [
                self._call(fn, ordinal, values[index], args, line)
                for fn, ordinal, args, values, line in calls_by_context
            ]
        slot = {
            "slot_id": "T_X:0",
            "kind": "numeric",
            "status": "sampled",
            "reason_code": "no_transform_fit",
            "arg_values": dict(zip(self.CONTEXTS, targets)),
        }
        return slot, {"talent_id": "T_X", "calls": calls, "slots": [slot]}

    @staticmethod
    def _render_call(fn, args):
        fragment = wiki._call_fragment(fn, args)
        return None if fragment is None else fragment[0]

    def _resolve(self, calls_by_context, targets, contexts=None, accept=None):
        slot, row = self._row(calls_by_context, targets)
        return expr.resolve(
            slot,
            row,
            contexts or self._contexts(),
            render_call=self._render_call,
            accept_call=accept,
            source_root=self.source_root,
        )

    def _eval_fragment(self, fragment, row, context, context_id):
        import re

        def substitute(match):
            token = match.group(0)
            values = []
            for call in row["calls"][context_id]:
                rendered = wiki._call_fragment(call["fn"], call["args"])
                if rendered is not None and rendered[0] == token:
                    values.append(float(call["result"]))
            if not values:
                raise AssertionError(f"no recorded call for {token}")
            if len({round(value, 9) for value in values}) > 1:
                raise AssertionError(f"ambiguous template {token}")
            return repr(values[0])

        text = re.sub(r"\{\{[^{}]+\}\}", substitute, fragment)
        atoms = expr._context_atoms(context)
        for atom_id in sorted(atoms, key=lambda item: len(atoms[item][0]), reverse=True):
            label, value = atoms[atom_id]
            text = re.sub(
                r"(?<![A-Za-z])" + re.escape(label) + r"(?![A-Za-z])",
                repr(value),
                text,
            )
        self.assertNotRegex(text, r"[A-Za-z]")
        return eval(text, {"__builtins__": {}}, {})

    def test_two_call_sum_is_emitted_and_reverifies(self):
        calls = [
            ("combatTalentStatDamage", 1, ("T_X", "str", 6, 30), (3.0, 4.0, 6.0, 9.0, 11.0, 3.5, 7.5, 10.5), 2),
            ("combatTalentStatDamage", 2, ("T_X", "dex", 6, 30), (1.0, 2.0, 3.0, 5.0, 6.0, 1.5, 4.0, 5.5), 10),
        ]
        targets = (4.0, 6.0, 9.0, 14.0, 17.0, 5.0, 11.5, 16.0)
        resolution = self._resolve(calls, targets)
        self.assertTrue(resolution.verified, resolution)
        self.assertEqual(resolution.calls_used, 2)
        self.assertIn("{{ctstd|Str|6|30}}", resolution.expression)
        self.assertIn("{{ctstd|Dex|6|30}}", resolution.expression)
        self.assertIn("+", resolution.expression)
        slot, row = self._row(calls, targets)
        contexts = self._contexts()
        for context_id, target in zip(self.CONTEXTS, targets):
            actual = self._eval_fragment(
                resolution.expression, row, contexts[context_id], context_id
            )
            self.assertAlmostEqual(actual, target, places=9)

    def test_affine_scale_is_emitted(self):
        calls = [
            ("combatTalentScale", 1, ("T_X", 1, 2.5), (0.5, 1.0, 1.5, 2.0, 2.5, 0.75, 1.75, 2.25), 2),
        ]
        targets = tuple(100.0 + 70.0 * value for value in (0.5, 1.0, 1.5, 2.0, 2.5, 0.75, 1.75, 2.25))
        resolution = self._resolve(calls, targets)
        self.assertTrue(resolution.verified, resolution)
        self.assertEqual(resolution.depth, 2)
        self.assertEqual(resolution.expression, "70 * {{cts|1|2.5}} + 100")
        slot, row = self._row(calls, targets)
        contexts = self._contexts()
        for context_id, target in zip(self.CONTEXTS, targets):
            self.assertAlmostEqual(
                self._eval_fragment(resolution.expression, row, contexts[context_id], context_id),
                target,
                places=9,
            )

    def test_stat_multiplier_is_emitted(self):
        calls = [
            ("combatTalentLimit", 1, ("T_X", 10, 2, 5), (1.0, 2.0, 3.0, 4.0, 5.0, 1.5, 3.5, 4.5), 10),
        ]
        cun = (20.0, 35.0, 50.0, 65.0, 80.0, 28.0, 58.0, 95.0)
        values = (1.0, 2.0, 3.0, 4.0, 5.0, 1.5, 3.5, 4.5)
        targets = tuple(cun[index] * value for index, value in enumerate(values))
        resolution = self._resolve(calls, targets)
        self.assertTrue(resolution.verified, resolution)
        self.assertIn("Cun", resolution.expression)
        self.assertIn("{{ctl|10|2|5}}", resolution.expression)
        slot, row = self._row(calls, targets)
        contexts = self._contexts()
        for context_id, target in zip(self.CONTEXTS, targets):
            self.assertAlmostEqual(
                self._eval_fragment(resolution.expression, row, contexts[context_id], context_id),
                target,
                places=9,
            )

    def test_stat_atoms_use_the_engine_clamp(self):
        # ActorStats:getStat clamps a stat to stats_def.max (100 for every ToME
        # stat) before the talent reads it.  A stress context that records raw
        # cun=200 must verify with the clamped atom.
        cun = (20.0, 35.0, 50.0, 65.0, 80.0, 28.0, 58.0, 200.0)
        values = (1.0, 2.0, 3.0, 4.0, 5.0, 1.5, 3.5, 4.5)
        contexts = self._contexts()
        for context_id, value in zip(self.CONTEXTS, cun):
            contexts[context_id]["player"]["stats"]["cun"] = value
        targets = tuple(min(value, expr.STAT_MAX) * call for value, call in zip(cun, values))
        calls = [
            ("combatTalentLimit", 1, ("T_X", 10, 2, 5), values, 2),
        ]
        resolution = self._resolve(calls, targets, contexts=contexts)
        self.assertTrue(resolution.verified, resolution)
        self.assertIn("Cun", resolution.expression)
        self.assertEqual(
            expr._context_atoms(contexts[self.CONTEXTS[-1]])["cun"][1], expr.STAT_MAX
        )

    def test_unclamped_stat_value_does_not_verify(self):
        # If the value really tracked the raw stress stat, the clamped atom
        # would not reproduce it; the slot must stay unverified rather than be
        # emitted with a constant that bakes the stress value.
        cun = (20.0, 35.0, 50.0, 65.0, 80.0, 28.0, 58.0, 200.0)
        values = (1.0, 2.0, 3.0, 4.0, 5.0, 1.5, 3.5, 4.5)
        contexts = self._contexts()
        for context_id, value in zip(self.CONTEXTS, cun):
            contexts[context_id]["player"]["stats"]["cun"] = value
        targets = tuple(value * call for value, call in zip(cun, values))
        calls = [
            ("combatTalentLimit", 1, ("T_X", 10, 2, 5), values, 2),
        ]
        resolution = self._resolve(calls, targets, contexts=contexts)
        self.assertFalse(resolution.verified, resolution)
        slot, row = self._row(calls, targets)
        rendered = wiki.render_slot("T_X", slot)
        result = wiki.verify_expression(
            "T_X", rendered, slot, row, contexts, source_root=self.source_root
        )
        self.assertEqual(result["status"], "no_annotation")
        self.assertIsNone(result["fragment"])

    def test_verified_expression_emits_for_a_non_no_transform_fit_reason(self):
        # The export gate still attempts transform_unsupported and context_variant
        # slots; a call-backed verified expression becomes ok.
        calls = [
            ("combatTalentScale", 1, ("T_X", 1, 2.5), (0.5, 1.0, 1.5, 2.0, 2.5, 0.75, 1.75, 2.25), 2),
        ]
        targets = tuple(100.0 + 70.0 * value for value in (0.5, 1.0, 1.5, 2.0, 2.5, 0.75, 1.75, 2.25))
        slot, row = self._row(calls, targets)
        for reason in ("transform_unsupported", "context_variant"):
            slot["reason_code"] = reason
            rendered = wiki.render_slot("T_X", slot)
            result = wiki.verify_expression(
                "T_X", rendered, slot, row, self._contexts(), source_root=self.source_root
            )
            self.assertEqual(result["status"], "ok", reason)
            self.assertNotIn("reason", result)
            self.assertEqual(result["fragment"], "70 * {{cts|1|2.5}} + 100")

    def test_failed_gate_preserves_the_precise_prior_reason(self):
        calls = [
            ("combatTalentScale", 1, ("T_X", 1, 2.5),
             (0.5, 1.0, 1.5, 2.0, 2.5, 0.75, 1.75, 2.25), 202),
        ]
        targets = [100.0 + 70.0 * value for value in (0.5, 1.0, 1.5, 2.0, 2.5, 0.75, 1.75, 2.25)]
        targets[3] += 3.0
        slot, row = self._row(calls, targets)
        slot["reason_code"] = "transform_unsupported"
        rendered = wiki.render_slot("T_X", slot)
        result = wiki.verify_expression(
            "T_X", rendered, slot, row, self._contexts(), source_root=self.source_root
        )
        self.assertEqual(result["status"], "no_annotation")
        self.assertEqual(result["reason"], "transform_unsupported")
        self.assertIn("expression_reason", result["evidence"])

    def test_gate_expands_a_named_helper_endpoint(self):
        calls = [
            ("combatTalentIntervalDamage", 1, ("T_X", "str", 0.3, 1.5, 0.4),
             (0.5, 1.0, 1.5, 2.0, 2.5, 0.75, 1.75, 2.25), 4),
        ]
        values = (0.5, 1.0, 1.5, 2.0, 2.5, 0.75, 1.75, 2.25)
        targets = tuple(100.0 + 30.0 * value for value in values)
        slot, row = self._row(calls, targets)
        slot["reason_code"] = "transform_unsupported"
        for context_calls in row["calls"].values():
            for call in context_calls:
                call["caller"] = {"source": self.SOURCE, "line": 6}
        rendered = wiki.render_slot("T_X", slot)
        result = wiki.verify_expression(
            "T_X", rendered, slot, row, self._contexts(), source_root=self.source_root
        )
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["fragment"], "100 + 30 * {{ctid|Str|0.3|1.5|0.4}}")
        self.assertNotIn("reason", result)

    def test_three_recorded_calls_are_out_of_budget(self):
        calls = [
            ("combatTalentStatDamage", 1, ("T_X", "str", 6, 30), (1.0, 2.0, 3.0, 4.0, 5.0, 1.5, 3.5, 4.5), 2),
            ("combatTalentStatDamage", 2, ("T_X", "dex", 6, 30), (10.0, 25.0, 40.0, 70.0, 85.0, 15.0, 55.0, 90.0), 10),
            ("combatTalentStatDamage", 3, ("T_X", "cun", 6, 30), (100.0, 150.0, 260.0, 410.0, 500.0, 120.0, 330.0, 470.0), 14),
        ]
        targets = (111.0, 177.0, 303.0, 484.0, 590.0, 136.5, 388.5, 564.5)
        resolution = self._resolve(calls, targets)
        self.assertFalse(resolution.verified)
        self.assertEqual(resolution.reason, expr.REASON_OUT_OF_BUDGET, resolution.detail)
        slot, row = self._row(calls, targets)
        rendered = wiki.render_slot("T_X", slot)
        result = wiki.verify_expression(
            "T_X", rendered, slot, row, self._contexts(), source_root=self.source_root
        )
        self.assertEqual(result["status"], "no_annotation")
        self.assertIsNone(result["fragment"])
        self.assertEqual(result["reason"], expr.REASON_OUT_OF_BUDGET)

    def test_rounding_after_scale_is_emitted(self):
        nested = (
            "floor",
            ("mul", [("num", expr.Fraction(2)), ("add", [("call", ("f", None, 1, 0), "f", ()), ("call", ("g", None, 2, 0), "g", ())])]),
        )
        self.assertEqual(expr._node_depth(nested), 3)
        calls = [
            ("combatTalentScale", 1, ("T_X", 1, 2.5), (0.5, 1.0, 1.5, 2.0, 2.5, 0.75, 1.75, 2.25), 2),
        ]
        # floor(2.5 * c) needs a floor over a product (depth 3).  The extended
        # search covers that shape and re-verifies it on the whole grid.
        values = (0.5, 1.0, 1.5, 2.0, 2.5, 0.75, 1.75, 2.25)
        targets = tuple(float(math.floor(2.5 * value)) for value in values)
        resolution = self._resolve(calls, targets)
        self.assertTrue(resolution.verified, resolution.detail)
        self.assertEqual(resolution.depth, 3)
        self.assertTrue(resolution.expression.startswith("floor("))
        self.assertIn("{{cts|1|2.5}}", resolution.expression)
        self.assertEqual(resolution.calls_used, 1)

    def test_crossed_conditional_clamp_is_emitted(self):
        calls = [
            ("combatTalentScale", 1, ("T_X", 2, 10), (0.5, 1.5, 3.0, 6.0, 8.0, 0.25, 4.0, 2.0), 2),
        ]
        values = (0.5, 1.5, 3.0, 6.0, 8.0, 0.25, 4.0, 2.0)
        targets = tuple(min(10.0, 5.0 + 2.0 * value) for value in values)
        resolution = self._resolve(calls, targets)
        self.assertTrue(resolution.verified, resolution.detail)
        self.assertEqual(resolution.expression, "min(10, 2 * {{cts|2|10}} + 5)")
        # The cap is evidence: at least one recorded context sits above it.
        self.assertEqual(max(targets), 10.0)

    def test_missing_call_is_reported(self):
        slot = {
            "slot_id": "T_X:0",
            "kind": "numeric",
            "status": "sampled",
            "reason_code": "no_transform_fit",
            "arg_values": {context_id: 3.0 for context_id in self.CONTEXTS},
        }
        row = {
            "talent_id": "T_X",
            "calls": {context_id: [] for context_id in self.CONTEXTS},
            "slots": [slot],
        }
        resolution = expr.resolve(slot, row, self._contexts(), render_call=self._render_call)
        self.assertFalse(resolution.verified)
        self.assertEqual(resolution.reason, expr.REASON_NO_CALL)

    def test_no_call_slot_emits_despite_unrelated_recorded_calls(self):
        calls = [
            ("combatTalentScale", 1, ("T_X", 1, 2.5), (0.5, 1.0, 1.5, 2.0, 2.5, 0.75, 1.75, 2.25), 2),
        ]
        # The talent records a call in every context, but it belongs to another
        # format slot.  This slot has no attributed call, so the verified
        # context-only formula still emits and never credits the unrelated one.
        targets = (20.0, 40.0, 60.0, 90.0, 110.0, 30.0, 76.0, 120.0)
        slot, row = self._row(calls, targets)
        slot["reason_code"] = "no_recorded_call"
        resolution = expr.resolve(
            slot,
            row,
            self._contexts(),
            render_call=self._render_call,
            allow_no_call=True,
        )
        self.assertTrue(resolution.verified, resolution)
        self.assertEqual(resolution.expression, "2 * Str")
        self.assertFalse(resolution.calls)
        rendered = wiki.render_slot("T_X", slot)
        result = wiki.verify_expression(
            "T_X", rendered, slot, row, self._contexts(), source_root=self.source_root
        )
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["fragment"], "2 * Str")
        self.assertIsNone(result["call"])
        self.assertEqual(result["evidence"]["expression_atoms"], ["str"])

    def test_transform_unsupported_slot_never_gets_a_context_only_expression(self):
        calls = [
            ("combatTalentScale", 1, ("T_X", 1, 2.5),
             (0.5, 1.0, 1.5, 2.0, 2.5, 0.75, 1.75, 2.25), 2),
        ]
        # The recorded call belongs to another slot; this slot has no attributed
        # call and ``2 * Str`` reproduces its atoms.  The transform_unsupported
        # reason is outside the card's context-only scope, so the slot stays
        # sampled with its original reason even though the atoms line up.
        targets = (20.0, 40.0, 60.0, 90.0, 110.0, 30.0, 76.0, 120.0)
        slot, row = self._row(calls, targets)
        slot["reason_code"] = "transform_unsupported"
        self.assertTrue(
            expr.resolve(
                slot,
                row,
                self._contexts(),
                render_call=self._render_call,
                allow_no_call=True,
            ).verified
        )
        rendered = wiki.render_slot("T_X", slot)
        result = wiki.verify_expression(
            "T_X", rendered, slot, row, self._contexts(), source_root=self.source_root
        )
        self.assertEqual(result["status"], "no_annotation")
        self.assertIsNone(result["fragment"])
        self.assertEqual(result["reason"], "transform_unsupported")

    def test_no_transform_fit_that_probes_call_free_still_emits(self):
        # A slot recorded without a usable call keeps the pre-resolution
        # no_transform_fit reason; the conservative probe reports
        # no_recorded_call, so the card's context-only scope still applies.
        targets = (20.0, 40.0, 60.0, 90.0, 110.0, 30.0, 76.0, 120.0)
        slot, row = self._row([], targets)
        slot["reason_code"] = "no_transform_fit"
        rendered = wiki.render_slot("T_X", slot)
        result = wiki.verify_expression(
            "T_X", rendered, slot, row, self._contexts(), source_root=self.source_root
        )
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["fragment"], "2 * Str")
        self.assertNotIn("reason", result)

    def test_unaligned_context_calls_do_not_block_a_context_only_fit(self):
        calls = [
            ("rescaleCombatStats", 1, ("T_X", 40, 45, 0.33),
             (40.0,) * 8, 2),
        ]
        # The talent records calls, but none can be aligned into an expression
        # series and the slot itself has no attributed call.  Slot-level absence
        # is the criterion the context-only card uses, so the unrelated call
        # does not block the verified arithmetic (this is the T_GESTURE_OF_POWER
        # shape: unrelated rescaleDamage calls, talent-level-only display).
        targets = tuple(2.0 * design["tl"] for design in self.DESIGN)
        slot, row = self._row(calls, targets)
        slot["reason_code"] = "no_transform_fit"
        rendered = wiki.render_slot("T_X", slot)
        result = wiki.verify_expression(
            "T_X", rendered, slot, row, self._contexts(), source_root=self.source_root
        )
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["fragment"], "2 * Talent Level")
        self.assertNotIn("reason", result)

    def test_call_backed_slot_with_grid_mimicking_atoms_stays_sampled(self):
        calls = [
            ("combatTalentScale", 1, ("T_X", 1, 2.5),
             (0.5, 1.0, 1.5, 2.0, 2.5, 0.75, 1.75, 2.25), 2),
        ]
        # The slot's own argument is attributed to a call (or a call candidate),
        # but ``2 * Str`` also reproduces the values.  A context-only formula
        # must never replace the call-backed slot, even when the caller asks for
        # no-call emission.
        targets = (20.0, 40.0, 60.0, 90.0, 110.0, 30.0, 76.0, 120.0)
        for attribution in ("call", "candidate"):
            slot, row = self._row(calls, targets)
            slot["reason_code"] = "no_transform_fit"
            if attribution == "call":
                slot["call"] = {
                    "fn": "combatTalentScale",
                    "ordinal": 1,
                    "kind": "primitive",
                }
            else:
                slot["transform_candidates"] = [
                    {"fn": "combatTalentScale", "ordinal": 1, "transform": "identity"}
                ]
            direct = expr.resolve(slot, row, self._contexts(), allow_no_call=True)
            self.assertFalse(direct.verified, attribution)
            self.assertIsNone(direct.expression)
            self.assertIn("records engine calls", direct.detail)
            rendered = wiki.render_slot("T_X", slot)
            result = wiki.verify_expression(
                "T_X", rendered, slot, row, self._contexts(), source_root=self.source_root
            )
            self.assertEqual(result["status"], "no_annotation", attribution)
            self.assertIsNone(result["fragment"])

    def test_verified_context_only_expression_emits_without_a_call(self):
        # T_DETONATE:11: ``15 + 7.7 * Talent Level`` uses no engine call.
        targets = tuple(15.0 + 7.7 * design["tl"] for design in self.DESIGN)
        slot, row = self._row([], targets)
        slot["reason_code"] = "no_recorded_call"
        rendered = wiki.render_slot("T_X", slot)
        self.assertEqual(rendered["reason"], "no_recorded_call")
        # The resolver keeps its older call-only default unless asked.
        default = expr.resolve(slot, row, self._contexts())
        self.assertFalse(default.verified)
        self.assertEqual(default.reason, expr.REASON_NO_CALL)
        result = wiki.verify_expression(
            "T_X", rendered, slot, row, self._contexts(), source_root=self.source_root
        )
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["fragment"], "7.7 * Talent Level + 15")
        self.assertIsNone(result["template"])
        self.assertIsNone(result["args"])
        self.assertIsNone(result["call"])
        self.assertNotIn("reason", result)
        self.assertEqual(result["evidence"]["expression_checked"], len(self.CONTEXTS))

    def test_conditional_value_slot_emits_a_ceiled_level(self):
        # T_BLENDED_THREADS:0 / T_DIMENSIONAL_SHIFT:0: math.ceil(getTalentLevel).
        import math

        targets = tuple(float(math.ceil(design["tl"])) for design in self.DESIGN)
        slot, row = self._row([], targets)
        slot["reason_code"] = "conditional_value"
        rendered = wiki.render_slot("T_X", slot)
        result = wiki.verify_expression(
            "T_X", rendered, slot, row, self._contexts(), source_root=self.source_root
        )
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["fragment"], "ceil(Talent Level)")
        self.assertEqual(result["evidence"]["expression_atoms"], ["talent_level"])
        self.assertNotIn("reason", result)

    def test_ceiling_is_rejected_outside_the_talent_level(self):
        # The verified grammar only approves ceil(effective Talent Level).
        # ceil(Talent Mastery) happens to be expressible, but the engine has no
        # such formula; the slot must stay sampled.
        mastery = (1.2, 2.4, 3.6, 4.8, 5.9, 2.1, 4.4, 3.2)
        import math

        contexts = self._contexts()
        for context_id, value in zip(self.CONTEXTS, mastery):
            contexts[context_id]["mastery"] = value
        targets = tuple(float(math.ceil(value)) for value in mastery)
        slot, row = self._row([], targets)
        slot["reason_code"] = "conditional_value"
        terms = expr._base_terms(
            [],
            ["mastery"],
            {"mastery": dict(zip(self.CONTEXTS, mastery))},
            expr.Budget(include_atoms=True, atom_ceiling=True),
        )
        self.assertFalse(any(name[0] == "atom_round" for name, _values in terms))
        resolution = expr.resolve(slot, row, contexts, allow_no_call=True)
        self.assertFalse(resolution.verified)
        self.assertNotIn("ceil(Talent Mastery)", resolution.expression or "")
        rendered = wiki.render_slot("T_X", slot)
        result = wiki.verify_expression(
            "T_X", rendered, slot, row, contexts, source_root=self.source_root
        )
        self.assertEqual(result["status"], "no_annotation")
        self.assertIsNone(result["fragment"])

    def test_raw_level_atom_is_chosen_over_effective_level(self):
        # Golem Armour reads getTalentLevelRaw; both levels move here, so the
        # fit must pick the raw atom (and not the effective one).
        contexts = self._contexts()
        effective = (1.0, 2.0, 3.0, 4.0, 5.0, 1.5, 2.5, 4.5)
        raw = (5.0, 4.0, 3.0, 2.0, 1.0, 5.0, 5.0, 2.0)
        for context_id, effective_level, raw_level in zip(
            self.CONTEXTS, effective, raw
        ):
            contexts[context_id]["effective_level"] = effective_level
            contexts[context_id]["raw_level"] = raw_level
        slot, row = self._row([], raw)
        resolution = expr.resolve(slot, row, contexts, allow_no_call=True)
        self.assertTrue(resolution.verified, resolution)
        self.assertEqual(resolution.expression, "Raw Talent Level")
        self.assertEqual(resolution.atoms, ["raw_talent_level"])

    def test_failed_context_only_fit_keeps_the_original_reason(self):
        import math

        targets = [float(math.ceil(design["tl"])) for design in self.DESIGN]
        targets[3] += 2.0  # one context breaks every exact fit
        slot, row = self._row([], targets)
        slot["reason_code"] = "conditional_value"
        rendered = wiki.render_slot("T_X", slot)
        result = wiki.verify_expression(
            "T_X", rendered, slot, row, self._contexts(), source_root=self.source_root
        )
        self.assertEqual(result["status"], "no_annotation")
        self.assertIsNone(result["fragment"])
        self.assertEqual(result["reason"], "conditional_value")
        self.assertIn("expression_reason", result["evidence"])

    def test_no_call_emission_requires_the_full_recorded_grid(self):
        targets = tuple(15.0 + 7.7 * design["tl"] for design in self.DESIGN)
        slot, row = self._row([], targets)
        # One more context saw the slot but has no argument value; the subset
        # fit must not be emitted as if it covered the whole recorded grid.
        contexts = self._contexts()
        contexts["c9"] = self._context("c9", self.DESIGN[0])
        row["contexts"] = list(self.CONTEXTS) + ["c9"]
        slot["reason_code"] = "no_recorded_call"
        resolution = expr.resolve(slot, row, contexts, allow_no_call=True)
        self.assertFalse(resolution.verified)
        self.assertEqual(resolution.reason, expr.REASON_UNVERIFIED)
        self.assertIn("no argument value for c9", resolution.detail)

    def test_missing_call_entry_fails_closed(self):
        targets = tuple(15.0 + 7.7 * design["tl"] for design in self.DESIGN)
        slot, row = self._row([], targets)
        # The slot has every argument value, but one context has no call record
        # at all: absence of calls cannot be proven, so nothing may be emitted.
        contexts = self._contexts()
        contexts["c9"] = self._context("c9", self.DESIGN[0])
        row["contexts"] = list(self.CONTEXTS) + ["c9"]
        slot["arg_values"]["c9"] = 15.0 + 7.7 * self.DESIGN[0]["tl"]
        slot["reason_code"] = "no_recorded_call"
        resolution = expr.resolve(slot, row, contexts, allow_no_call=True)
        self.assertFalse(resolution.verified)
        self.assertEqual(resolution.reason, expr.REASON_UNVERIFIED)
        self.assertIn("no call entry for c9", resolution.detail)

    def test_failed_no_call_fit_keeps_the_no_recorded_call_reason(self):
        targets = tuple(15.0 + 7.7 * design["tl"] for design in self.DESIGN)
        targets = (targets[0], targets[1], targets[2] + 2.0) + targets[3:]
        slot, row = self._row([], targets)
        slot["reason_code"] = "no_recorded_call"
        rendered = wiki.render_slot("T_X", slot)
        result = wiki.verify_expression(
            "T_X", rendered, slot, row, self._contexts(), source_root=self.source_root
        )
        self.assertEqual(result["status"], "no_annotation")
        self.assertIsNone(result["fragment"])
        self.assertEqual(result["reason"], "no_recorded_call")
        self.assertIn("expression_reason", result["evidence"])

    def test_external_helper_endpoint_is_emitted(self):
        # Mirrors cursed/slaughter.lua:36: the recorded interval-damage call is
        # multiplied by getHateMultiplier(..., hate).  The format shows the
        # hate-0 endpoint, so the formula keeps the endpoint coefficient the
        # helper produces instead of baking an unlabelled constant.
        calls = [
            ("combatTalentIntervalDamage", 1, ("T_X", "str", 0.3, 1.5, 0.4),
             (0.5, 1.0, 1.5, 2.0, 2.5, 0.75, 1.75, 2.25), 4),
        ]
        values = (0.5, 1.0, 1.5, 2.0, 2.5, 0.75, 1.75, 2.25)
        targets = tuple(100.0 + 30.0 * value for value in values)
        slot, row = self._row(calls, targets)
        for context_calls in row["calls"].values():
            for call in context_calls:
                call["caller"] = {
                    "source": "@1.7.6/data/talents/sample.lua",
                    "line": 3,
                }
        rendered = wiki.render_slot("T_X", slot)
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "game/modules/tome/data/talents/sample.lua"
            source.parent.mkdir(parents=True)
            source.write_text(
                "newTalent{\n"
                "  getDamage = function(self, t)\n"
                "    return 1 + self:combatTalentIntervalDamage(t, \"str\", 0.3, 1.5, 0.4) * getHateMultiplier(self, 0.3, 1, false, hate)\n"
                "  end,\n"
                "}\n",
                encoding="utf-8",
            )
            result = wiki.verify_expression(
                "T_X", rendered, slot, row, self._contexts(), source_root=Path(tmp)
            )
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["fragment"], "100 + 30 * {{ctid|Str|0.3|1.5|0.4}}")
        self.assertNotIn("reason", result)

    def test_verification_failure_keeps_the_slot_sampled(self):
        calls = [
            ("combatTalentScale", 1, ("T_X", 1, 2.5),
             (0.5, 1.0, 1.5, 2.0, 2.5, 0.75, 1.75, 2.25), 202),
        ]
        targets = [100.0 + 70.0 * value for value in (0.5, 1.0, 1.5, 2.0, 2.5, 0.75, 1.75, 2.25)]
        targets[3] += 3.0  # one context breaks every exact fit
        slot, row = self._row(calls, targets)
        resolution = self._resolve(calls, targets)
        self.assertFalse(resolution.verified)
        self.assertEqual(resolution.reason, expr.REASON_UNVERIFIED)
        rendered = wiki.render_slot("T_X", slot)
        result = wiki.verify_expression(
            "T_X", rendered, slot, row, self._contexts(), source_root=self.source_root
        )
        self.assertEqual(result["status"], "no_annotation")
        self.assertIsNone(result["fragment"])

    def _verify_with_source(self, form, caller):
        values = (0.5, 1.0, 1.5, 2.0, 2.5, 0.75, 1.75, 2.25)
        calls = [
            ("combatTalentIntervalDamage", 1, ("T_X", "str", 0.3, 1.5, 0.4), values, 2),
        ]
        targets = tuple(100.0 + 30.0 * value for value in values)
        slot, row = self._row(calls, targets)
        for context_calls in row["calls"].values():
            for call in context_calls:
                call["caller"] = dict(caller)
        rendered = wiki.render_slot("T_X", slot)
        with tempfile.TemporaryDirectory() as tmp:
            if form is not None:
                source = Path(tmp) / "game/modules/tome/data/talents/sample.lua"
                source.parent.mkdir(parents=True)
                source.write_text(form, encoding="utf-8")
            return wiki.verify_expression(
                "T_X", rendered, slot, row, self._contexts(), source_root=Path(tmp)
            )

    def _assert_helper_rejected(self, form):
        result = self._verify_with_source(
            form, {"source": self.SOURCE, "line": 2}
        )
        self.assertEqual(result["status"], "no_annotation")
        self.assertIsNone(result["fragment"])
        self.assertEqual(result["reason"], expr.REASON_EXTERNAL_HELPER)

    def test_global_function_form_rejects_helper(self):
        self._assert_helper_rejected(
            "function basic(self, t)\n"
            "  return getHateMultiplier(self, 0.2, 1)\n"
            "end\n"
        )

    def test_method_function_form_rejects_helper(self):
        self._assert_helper_rejected(
            "function Class:method(self, t)\n"
            "  return getHateMultiplier(self, 0.2, 1)\n"
            "end\n"
        )

    def test_local_function_form_rejects_helper(self):
        self._assert_helper_rejected(
            "local function localname(self, t)\n"
            "  return getHateMultiplier(self, 0.2, 1)\n"
            "end\n"
        )

    def test_assignment_function_form_rejects_helper(self):
        self._assert_helper_rejected(
            "getDamage = function(self, t)\n"
            "  return getHateMultiplier(self, 0.2, 1)\n"
            "end\n"
        )

    def _assert_source_unavailable(self, result):
        self.assertEqual(result["status"], "no_annotation")
        self.assertIsNone(result["fragment"])
        self.assertEqual(result["reason"], expr.REASON_SOURCE_UNAVAILABLE)

    def test_missing_source_location_fails_closed(self):
        result = self._verify_with_source(None, {"source": self.SOURCE})
        self._assert_source_unavailable(result)

    def test_unreadable_source_fails_closed(self):
        result = self._verify_with_source(
            None, {"source": "@1.7.6/data/talents/missing.lua", "line": 2}
        )
        self._assert_source_unavailable(result)

    def test_unknown_enclosing_function_fails_closed(self):
        result = self._verify_with_source(
            "return getHateMultiplier(self, 0.3, 1)\nreturn 2\n",
            {"source": self.SOURCE, "line": 2},
        )
        self._assert_source_unavailable(result)

    def test_emitted_fragment_round_trips_through_wiki(self):
        calls = [
            ("combatTalentStatDamage", 1, ("T_X", "str", 6, 30), (3.0, 4.0, 6.0, 9.0, 11.0, 3.5, 7.5, 10.5), 2),
            ("combatTalentStatDamage", 2, ("T_X", "dex", 6, 30), (1.0, 2.0, 3.0, 5.0, 6.0, 1.5, 4.0, 5.5), 10),
        ]
        targets = (4.0, 6.0, 9.0, 14.0, 17.0, 5.0, 11.5, 16.0)
        slot, row = self._row(calls, targets)
        rendered = wiki.render_slot("T_X", slot)
        self.assertEqual(rendered["status"], "no_annotation")
        result = wiki.verify_expression(
            "T_X", rendered, slot, row, self._contexts(), source_root=self.source_root
        )
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["evidence"]["expression_checked"], len(self.CONTEXTS))
        self.assertEqual(result["evidence"]["expression_depth"], 1)
        self.assertNotIn("reason", result)
        for context_id, target in zip(self.CONTEXTS, targets):
            self.assertAlmostEqual(
                self._eval_fragment(result["fragment"], row, self._contexts()[context_id], context_id),
                target,
                places=9,
            )

    # ------------------------------------------------------------------
    # Bounded math shapes (context-only formulas)

    MATH_TL = (1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5, 5.0)

    def _math_grid(self):
        contexts = {}
        for index, talent_level in enumerate(self.MATH_TL):
            context_id = f"m{index + 1}"
            design = {
                "tl": talent_level,
                "str": 10.0 + 4 * index,
                "dex": 15.0 + 4 * index,
                "mag": 12.0 + 4 * index,
                "wil": 18.0 + 4 * index,
                "cun": 20.0 + 4 * index,
                "con": 22.0 + 4 * index,
            }
            contexts[context_id] = self._context(context_id, design)
        return contexts

    def _math_fit(self, formula, max_depth=expr.MATH_MAX_DEPTH):
        contexts = self._math_grid()
        targets = {
            context_id: float(formula(context["effective_level"]))
            for context_id, context in contexts.items()
        }
        values = {
            context_id: float(context["effective_level"])
            for context_id, context in contexts.items()
        }
        candidates = expr._math_candidates(
            ["talent_level"],
            {"talent_level": "Talent Level"},
            {"talent_level": values},
            list(contexts),
            targets,
            max_depth=max_depth,
        )
        return contexts, targets, candidates

    def _math_emit(self, formula):
        contexts, targets, _candidates = self._math_fit(formula)
        return self._math_emit_targets(contexts, targets)

    def _math_emit_targets(self, contexts, targets):
        slot = {
            "slot_id": "T_MATH:0",
            "kind": "numeric",
            "status": "sampled",
            "reason_code": "no_transform_fit",
            "arg_values": dict(targets),
        }
        row = {
            "talent_id": "T_MATH",
            "contexts": list(contexts),
            "calls": {context_id: [] for context_id in contexts},
            "slots": [slot],
        }
        rendered = wiki.render_slot("T_MATH", slot)
        result = wiki.verify_expression(
            "T_MATH", rendered, slot, row, contexts, source_root=self.source_root
        )
        return contexts, targets, row, slot, result

    @staticmethod
    def _eval_math_fragment(fragment, context):
        text = fragment.replace("√", "sqrt")
        atoms = expr._context_atoms(context)
        for atom_id in sorted(atoms, key=lambda item: len(atoms[item][0]), reverse=True):
            label, value = atoms[atom_id]
            text = re.sub(
                r"(?<![A-Za-z])" + re.escape(label) + r"(?![A-Za-z])",
                repr(value),
                text,
            )
        namespace = {
            "floor": math.floor,
            "ceil": math.ceil,
            "min": min,
            "max": max,
            "sqrt": math.sqrt,
        }
        return eval(text, {"__builtins__": {}}, namespace)

    def _assert_math_fragment_covers_grid(self, contexts, targets, fragment):
        for context_id, target in targets.items():
            self.assertEqual(
                self._eval_math_fragment(fragment, contexts[context_id]),
                target,
                context_id,
            )

    def test_math_min_shape_emits_and_reverifies(self):
        contexts, targets, _row, _slot, result = self._math_emit(
            lambda talent_level: min(10, math.floor(2 * talent_level + 5))
        )
        self.assertEqual(result["status"], "ok", result)
        self.assertEqual(result["fragment"], "min(10, floor(2 * Talent Level + 5))")
        self.assertEqual(result["evidence"]["expression_checked"], len(contexts))
        self.assertIsNone(result["template"])
        self.assertIsNone(result["call"])
        self._assert_math_fragment_covers_grid(contexts, targets, result["fragment"])

    def test_math_max_shape_emits_and_reverifies(self):
        contexts, targets, _row, _slot, result = self._math_emit(
            lambda talent_level: max(3, math.floor(2 * talent_level - 4))
        )
        self.assertEqual(result["status"], "ok", result)
        self.assertEqual(result["fragment"], "max(3, floor(2 * Talent Level - 4))")
        self._assert_math_fragment_covers_grid(contexts, targets, result["fragment"])

    def test_math_nested_clamp_shape_emits_and_reverifies(self):
        contexts, targets, _row, _slot, result = self._math_emit(
            lambda talent_level: min(3, max(1, math.floor(0.8 * talent_level)))
        )
        self.assertEqual(result["status"], "ok", result)
        self.assertEqual(
            result["fragment"], "min(3, max(1, floor(0.8 * Talent Level)))"
        )
        self._assert_math_fragment_covers_grid(contexts, targets, result["fragment"])

    def test_math_floor_shape_emits_and_reverifies(self):
        contexts, targets, _row, _slot, result = self._math_emit(
            lambda talent_level: math.floor(1.5 * talent_level)
        )
        self.assertEqual(result["status"], "ok", result)
        self.assertEqual(result["fragment"], "floor(1.5 * Talent Level)")
        self._assert_math_fragment_covers_grid(contexts, targets, result["fragment"])

    def test_math_ceil_shape_emits_and_reverifies(self):
        contexts, targets, _row, _slot, result = self._math_emit(
            lambda talent_level: math.ceil(talent_level / 3 + 1)
        )
        self.assertEqual(result["status"], "ok", result)
        self.assertEqual(result["fragment"], "ceil(Talent Level / 3 + 1)")
        self._assert_math_fragment_covers_grid(contexts, targets, result["fragment"])

    def test_math_division_shape_emits_and_reverifies(self):
        contexts, targets, _row, _slot, result = self._math_emit(
            lambda talent_level: math.floor(talent_level / 2 + 1)
        )
        self.assertEqual(result["status"], "ok", result)
        self.assertEqual(result["fragment"], "floor(Talent Level / 2 + 1)")
        self._assert_math_fragment_covers_grid(contexts, targets, result["fragment"])

    def test_math_sqrt_shape_emits_and_reverifies(self):
        contexts, targets, _row, _slot, result = self._math_emit(
            lambda talent_level: min(
                55, math.floor(25 + 20 * (math.sqrt(talent_level) - 1))
            )
        )
        self.assertEqual(result["status"], "ok", result)
        self.assertIn("√(", result["fragment"])
        self._assert_math_fragment_covers_grid(contexts, targets, result["fragment"])

    def test_math_shapes_reverify_on_the_full_grid(self):
        formulas = (
            lambda talent_level: min(10, math.floor(2 * talent_level + 5)),
            lambda talent_level: max(3, math.floor(2 * talent_level - 4)),
            lambda talent_level: min(3, max(1, math.floor(0.8 * talent_level))),
            lambda talent_level: math.floor(1.5 * talent_level),
            lambda talent_level: math.ceil(talent_level / 3 + 1),
            lambda talent_level: math.floor(talent_level / 2 + 1),
            lambda talent_level: math.floor(1.2 * talent_level),
            lambda talent_level: 3 + math.floor(2.2 * math.sqrt(talent_level)),
            lambda talent_level: max(0, 7 - math.floor(talent_level)),
        )
        for formula in formulas:
            contexts, targets, _row, _slot, result = self._math_emit(formula)
            self.assertEqual(result["status"], "ok", result)
            self.assertEqual(
                result["evidence"]["expression_checked"], len(contexts)
            )
            self._assert_math_fragment_covers_grid(
                contexts, targets, result["fragment"]
            )

    def test_math_inexact_fit_is_not_emitted(self):
        contexts, targets, _candidates = self._math_fit(
            lambda talent_level: min(10, math.floor(2 * talent_level + 5))
        )
        broken = dict(targets)
        # A dip in the middle of an otherwise monotone staircase cannot be an
        # affine, rounded, clamped or square-rooted function of the level.
        broken["m4"] = 1.0
        _contexts, _targets, _row, _slot, result = self._math_emit_targets(
            contexts, broken
        )
        self.assertEqual(result["status"], "no_annotation")
        self.assertIsNone(result["fragment"])
        # The no-fit probe reclassifies a call-free slot to its precise
        # ``no_recorded_call`` spelling; what matters is that no expression is
        # emitted for a grid that does not fit exactly.
        self.assertEqual(result["reason"], "no_recorded_call")

    def test_math_sqrt_of_a_negative_input_is_rejected(self):
        contexts = self._math_grid()
        contexts[next(iter(contexts))]["effective_level"] = -1.0
        values = {
            context_id: float(context["effective_level"])
            for context_id, context in contexts.items()
        }
        targets = {context_id: 1.0 for context_id in contexts}
        candidates = expr._math_candidates(
            ["talent_level"],
            {"talent_level": "Talent Level"},
            {"talent_level": values},
            list(contexts),
            targets,
        )
        self.assertFalse(any("√" in candidate.text for candidate in candidates))
        with self.assertRaises(expr.Unrepresentable):
            expr._math_value(("sqrt", ("num", expr.Fraction(-1))), {})

    def test_math_missing_context_fails_closed(self):
        contexts, targets, _candidates = self._math_fit(
            lambda talent_level: min(10, math.floor(2 * talent_level + 5))
        )
        slot = {
            "slot_id": "T_MATH:0",
            "kind": "numeric",
            "status": "sampled",
            "reason_code": "no_transform_fit",
            "arg_values": dict(targets),
        }
        missing = next(iter(slot["arg_values"]))
        del slot["arg_values"][missing]
        row = {
            "talent_id": "T_MATH",
            "contexts": list(contexts),
            "calls": {context_id: [] for context_id in contexts},
            "slots": [slot],
        }
        resolution = expr.resolve(slot, row, contexts, allow_no_call=True)
        self.assertFalse(resolution.verified)
        self.assertEqual(resolution.reason, expr.REASON_UNVERIFIED)
        self.assertIn(f"no argument value for {missing}", resolution.detail)

    def test_math_over_depth_shape_is_rejected(self):
        _contexts, _targets, candidates = self._math_fit(
            lambda talent_level: min(10, math.floor(2 * talent_level + 5)),
            max_depth=expr.MATH_MAX_DEPTH - 2,
        )
        self.assertFalse(any("min(" in candidate.text for candidate in candidates))
        nested = (
            "min",
            [
                ("num", expr.Fraction(1)),
                (
                    "max",
                    [
                        ("num", expr.Fraction(0)),
                        (
                            "floor",
                            (
                                "add",
                                [
                                    (
                                        "mul",
                                        [
                                            ("num", expr.Fraction(2)),
                                            (
                                                "sqrt",
                                                ("atom", "talent_level", "Talent Level"),
                                            ),
                                        ],
                                    ),
                                    ("num", expr.Fraction(1)),
                                ],
                            ),
                        ),
                    ],
                ),
            ],
        )
        self.assertGreater(expr._node_depth(nested), expr.MATH_MAX_DEPTH)

    def test_math_attributed_call_slot_stays_sampled(self):
        contexts, targets, _candidates = self._math_fit(
            lambda talent_level: min(10, math.floor(2 * talent_level + 5))
        )
        slot = {
            "slot_id": "T_MATH:0",
            "kind": "numeric",
            "status": "sampled",
            "reason_code": "no_transform_fit",
            "arg_values": dict(targets),
            "call": {"fn": "combatTalentScale", "ordinal": 1, "kind": "primitive"},
        }
        row = {
            "talent_id": "T_MATH",
            "contexts": list(contexts),
            "calls": {context_id: [] for context_id in contexts},
            "slots": [slot],
        }
        self.assertFalse(
            expr.resolve(slot, row, contexts, allow_no_call=True).verified
        )
        rendered = wiki.render_slot("T_MATH", slot)
        result = wiki.verify_expression(
            "T_MATH", rendered, slot, row, contexts, source_root=self.source_root
        )
        self.assertEqual(result["status"], "no_annotation")
        self.assertIsNone(result["fragment"])

    def test_math_call_explained_value_is_vetoed(self):
        contexts = self._math_grid()
        context_ids = list(contexts)
        values = {
            context_id: 0.4 + 0.6 * index
            for index, context_id in enumerate(context_ids)
        }
        targets = {
            context_id: float(max(1, math.floor(value)))
            for context_id, value in values.items()
        }
        series = [
            expr.CallSeries(
                fn="combatTalentLimit",
                source=None,
                line=1,
                position=0,
                args=(),
                values=values,
                stable_args=True,
            )
        ]
        self.assertTrue(expr._call_explains(series, context_ids, targets))
        not_matching = {
            context_id: float(value + 0.5) for context_id, value in values.items()
        }
        self.assertFalse(expr._call_explains(series, context_ids, not_matching))


class SourceFaithfulFormulaTests(unittest.TestCase):
    """Known getter source wins over a fit that only matches the grid.

    Expected fragments and values are transcribed from the engine source and
    hardcoded here; they are not derived from the implementation under test.
    """

    GRID = (1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5, 5.0)
    FORMS = {
        "T_BECKON:1": {
            "fragment": "min(55, floor(20 * √(Talent Level) + 5))",
            "source": "cursed/endless-hunt.lua:184",
            # 20 * √(TL) + 5 stays below the 55 cap on this grid.
            "grid": (25, 29, 33, 36, 39, 42, 45, 47, 49),
            "beyond": {7.0: 55.0, 20.0: 55.0},
        },
        "T_DOOMED_FOR_ETERNITY:0": {
            "fragment": "min(4, max(1, floor(0.55 * Talent Level)))",
            "source": "undeads/lich.lua:324",
            # floor(TL / 2) fits this grid; 0.55 * TL is the source.
            "grid": (1, 1, 1, 1, 1, 1, 2, 2, 2),
            "beyond": {8.0: 4.0, 10.0: 4.0, 20.0: 4.0},
        },
        "T_DREAMFORGE:0": {
            "fragment": "min(5, 1 + ceil(Talent Level / 3))",
            "source": "psionic/dream-forge.lua:226",
            "grid": (2, 2, 2, 2, 2, 3, 3, 3, 3),
            "beyond": {13.0: 5.0, 15.0: 5.0},
        },
        "T_GESTURE_OF_POWER:0": {
            "fragment": "floor(min(20, 2 * Talent Level))",
            "source": "cursed/gestures.lua:240",
            "grid": (2, 3, 4, 5, 6, 7, 8, 9, 10),
            "beyond": {11.0: 20.0, 12.0: 20.0},
        },
        "T_GESTURE_OF_POWER:1": {
            "fragment": "floor(min(14, 1.2 * Talent Level))",
            "source": "cursed/gestures.lua:245",
            "grid": (1, 1, 2, 3, 3, 4, 4, 5, 6),
            "beyond": {11.0: 13.0, 12.0: 14.0},
        },
        "T_PANIC:1": {
            "fragment": "3 + floor(2.2 * √(Talent Level))",
            "source": "cursed/fears.lua:269",
            "grid": (5, 5, 6, 6, 6, 7, 7, 7, 7),
            "beyond": {6.0: 8.0, 7.0: 8.0, 20.0: 12.0},
        },
        "T_WORM_WALK:0": {
            "fragment": "max(0, 7 - floor(Talent Level))",
            "source": "corruptions/rot.lua:236",
            # ceil(7 - TL) fits this grid; the source floors TL instead.
            "grid": (6, 6, 5, 5, 4, 4, 3, 3, 2),
            "beyond": {8.0: 0.0, 10.0: 0.0},
        },
    }

    def _fixture(
        self,
        slot_id,
        values,
        *,
        slot_extra=None,
        reason_code="no_transform_fit",
    ):
        contexts = {
            f"c{index}": {
                "context_id": f"c{index}",
                "effective_level": level,
                "raw_level": 1.0,
                "mastery": 1.0,
                "player": {},
            }
            for index, level in enumerate(self.GRID)
        }
        slot = {
            "slot_id": slot_id,
            "kind": "numeric",
            "status": "sampled",
            "reason_code": reason_code,
            "arg_values": {
                context_id: float(value)
                for context_id, value in zip(contexts, values)
            },
        }
        if slot_extra:
            slot.update(slot_extra)
        row = {
            "talent_id": slot_id.split(":", 1)[0],
            "contexts": list(contexts),
            "calls": {context_id: [] for context_id in contexts},
            "slots": [slot],
        }
        return slot, row, contexts

    def _resolve(self, slot_id, values, allow_no_call=True, **kwargs):
        slot, row, contexts = self._fixture(slot_id, values, **kwargs)
        return expr.resolve(
            slot,
            row,
            contexts,
            allow_no_call=allow_no_call,
            source_root=Path("/nonexistent"),
        )

    @staticmethod
    def _eval_fragment(fragment, level):
        text = fragment.replace("√", "sqrt")
        text = re.sub(
            r"(?<![A-Za-z])Talent Level(?![A-Za-z])", repr(float(level)), text
        )
        return eval(
            text,
            {"__builtins__": {}},
            {"floor": math.floor, "ceil": math.ceil, "min": min, "max": max, "sqrt": math.sqrt},
        )

    def test_source_fragments_are_emitted_verbatim(self):
        for slot_id, form in self.FORMS.items():
            with self.subTest(slot_id=slot_id):
                resolution = self._resolve(slot_id, form["grid"])
                self.assertTrue(resolution.verified, resolution.detail)
                self.assertEqual(resolution.expression, form["fragment"])
                self.assertEqual(resolution.checked, len(self.GRID))
                self.assertEqual(resolution.atoms, ["talent_level"])

    def test_source_fragments_keep_the_cap_beyond_the_grid(self):
        for slot_id, form in self.FORMS.items():
            with self.subTest(slot_id=slot_id):
                resolution = self._resolve(slot_id, form["grid"])
                self.assertTrue(resolution.verified, resolution.detail)
                for level, expected in form["beyond"].items():
                    self.assertEqual(
                        self._eval_fragment(resolution.expression, level),
                        expected,
                        f"{slot_id} at talent level {level}",
                    )

    def test_known_source_mismatch_stays_sampled(self):
        form = self.FORMS["T_DOOMED_FOR_ETERNITY:0"]
        resolution = self._resolve(
            "T_DOOMED_FOR_ETERNITY:0", (2, 2, 2, 2, 2, 2, 2, 2, 2)
        )
        self.assertFalse(resolution.verified)
        self.assertIsNone(resolution.expression)
        self.assertEqual(resolution.reason, expr.REASON_UNVERIFIED)
        self.assertIn(form["source"], resolution.detail)
        self.assertEqual(resolution.candidate, form["fragment"])

    def test_source_form_respects_the_context_only_gate(self):
        form = self.FORMS["T_BECKON:1"]
        resolution = self._resolve("T_BECKON:1", form["grid"], allow_no_call=False)
        self.assertFalse(resolution.verified)
        self.assertIsNone(resolution.expression)
        self.assertEqual(resolution.reason, expr.REASON_NO_CALL)

    def test_registry_forms_stay_within_the_source_depth_limit(self):
        self.assertEqual(expr.SOURCE_MAX_DEPTH, 6)
        self.assertGreater(expr.SOURCE_MAX_DEPTH, expr.MATH_MAX_DEPTH)
        for slot_id, (_source, node) in expr.SOURCE_FAITHFUL_FORMS.items():
            self.assertLessEqual(
                expr._node_depth(node),
                expr.SOURCE_MAX_DEPTH,
                f"{slot_id} is deeper than the registry limit",
            )

    def test_source_form_deeper_than_the_registry_limit_fails_closed(self):
        # A future entry must not become an unbounded expression tree just
        # because it is called "source".  The nested zero terms keep the value
        # identical to Dreamforge's grid while pushing the node to depth 7.
        body = ("div", ("atom", "talent_level", "Talent Level"), ("num", 3))
        for _ in range(3):
            body = ("add", [("num", 0), body])
        deep = ("min", [("num", 5), ("add", [("num", 1), ("ceil", body)])])
        self.assertGreater(expr._node_depth(deep), expr.SOURCE_MAX_DEPTH)
        original = expr.SOURCE_FAITHFUL_FORMS["T_DREAMFORGE:0"]
        expr.SOURCE_FAITHFUL_FORMS["T_DREAMFORGE:0"] = (original[0], deep)
        try:
            resolution = self._resolve(
                "T_DREAMFORGE:0", self.FORMS["T_DREAMFORGE:0"]["grid"]
            )
        finally:
            expr.SOURCE_FAITHFUL_FORMS["T_DREAMFORGE:0"] = original
        self.assertFalse(resolution.verified)
        self.assertIsNone(resolution.expression)
        self.assertEqual(resolution.reason, expr.REASON_UNVERIFIED)
        self.assertIn("depth 7", resolution.detail)
        self.assertIn(f"limit {expr.SOURCE_MAX_DEPTH}", resolution.detail)
        self.assertIn(original[0], resolution.detail)

    def test_source_form_with_an_attributed_call_stays_sampled(self):
        # The source registry only applies to slots with no call of their own.
        # Both attribution spellings must keep the slot sampled with its
        # original reason, even under the context-only gate and a grid the
        # Dreamforge source reproduces exactly.
        grid = self.FORMS["T_DREAMFORGE:0"]["grid"]
        attributions = {
            "call": {
                "call": {
                    "fn": "combatTalentScale",
                    "ordinal": 1,
                    "kind": "primitive",
                }
            },
            "transform_candidates": {
                "transform_candidates": [
                    {
                        "fn": "combatTalentScale",
                        "ordinal": 1,
                        "transform": "identity",
                    }
                ]
            },
        }
        for name, extra in attributions.items():
            with self.subTest(attribution=name):
                slot, row, contexts = self._fixture(
                    "T_DREAMFORGE:0",
                    grid,
                    slot_extra=extra,
                    reason_code="no_recorded_call",
                )
                resolution = expr.resolve(
                    slot,
                    row,
                    contexts,
                    allow_no_call=True,
                    source_root=Path("/nonexistent"),
                )
                self.assertFalse(resolution.verified)
                self.assertIsNone(resolution.expression)
                self.assertEqual(resolution.reason, expr.REASON_UNVERIFIED)
                result = wiki.verify_expression(
                    "T_DREAMFORGE",
                    wiki.render_slot("T_DREAMFORGE", slot),
                    slot,
                    row,
                    contexts,
                    source_root=Path("/nonexistent"),
                )
                self.assertEqual(result["status"], "no_annotation")
                self.assertIsNone(result["fragment"])
                self.assertEqual(result["reason"], "no_recorded_call")


class HelperExpansionTests(unittest.TestCase):
    """Generic hate/paradox helper inputs for display-only endpoints."""

    SOURCE = "@1.7.6/data/talents/sample.lua"
    CONTEXTS = ("c1", "c2", "c3", "c4")

    def _contexts(self, paradox=(0.0, 100.0, 300.0, 100.0)):
        contexts = {}
        for context_id, value in zip(self.CONTEXTS, paradox):
            contexts[context_id] = {
                "context_id": context_id,
                "effective_level": 2.0,
                "raw_level": 2.0,
                "mastery": 1.0,
                "player": {
                    "level": 25,
                    "max_life": 400,
                    "life": 400,
                    "stats": {
                        "str": 40,
                        "dex": 40,
                        "mag": 40,
                        "wil": 40,
                        "cun": 40,
                        "con": 40,
                    },
                },
                "derived": {
                    "mindpower": 50.0,
                    "spellpower": 50.0,
                    "physicalpower": 50.0,
                    "steampower": 50.0,
                    "paradox": value,
                    "max_paradox": 300.0,
                },
            }
        return contexts

    def _source_root(self, text, line):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        source = Path(directory.name) / "game/modules/tome/data/talents/sample.lua"
        source.parent.mkdir(parents=True)
        source.write_text(text, encoding="utf-8")
        return Path(directory.name), line

    def _call(self, fn, args, values, line):
        return {
            "fn": fn,
            "ordinal": 1,
            "result": 1.0,
            "args": list(args),
            "argc": len(args),
            "caller": {"source": self.SOURCE, "line": line},
        }

    def _extension_fixture(self, paradox=(0.0, 100.0, 300.0, 100.0)):
        # getDuration = getExtensionModifier(self, t, math.floor(cts(t, 6, 10)))
        call_values = (7.4, 9.2, 7.4, 10.0)
        targets = (3.0, 4.0, 7.0, 5.0)
        contexts = self._contexts(paradox)
        calls = {
            context_id: [self._call("combatTalentScale", ("T_X", 6, 10), call_values, 2)]
            for context_id in self.CONTEXTS
        }
        for index, context_id in enumerate(self.CONTEXTS):
            calls[context_id][0]["result"] = call_values[index]
        slot = {
            "slot_id": "T_X:0",
            "kind": "numeric",
            "status": "sampled",
            "reason_code": "no_transform_fit",
            "depends_on": ["paradox"],
            "arg_values": dict(zip(self.CONTEXTS, targets)),
        }
        row = {
            "talent_id": "T_X",
            "contexts": list(self.CONTEXTS),
            "calls": calls,
            "slots": [slot],
        }
        return slot, row, contexts

    def _verify(self, slot, row, contexts, source_text, line=2):
        root, _line = self._source_root(source_text, line)
        rendered = wiki.render_slot(str(row["talent_id"]), slot)
        return wiki.verify_expression(
            str(row["talent_id"]), rendered, slot, row, contexts, source_root=root
        )

    def test_paradox_modifier_formula(self):
        for paradox, expected in (
            (0.0, 0.5),
            (100.0, 0.5),  # 100/300 is below the 0.5 floor
            (300.0, 1.0),
            (600.0, math.sqrt(2.0)),
            (900.0, 1.5),  # sqrt(3) is above the 1.5 cap
        ):
            with self.subTest(paradox=paradox):
                value = expr.paradox_modifier(
                    {"derived": {"paradox": paradox, "max_paradox": 300.0}}
                )
                self.assertAlmostEqual(value, expected, places=12)
        self.assertIsNone(expr.paradox_modifier({"derived": {"paradox": 100.0}}))
        self.assertIsNone(
            expr.paradox_modifier({"derived": {"max_paradox": 300.0}})
        )

    def test_extension_symbol_is_kept_and_verified_at_one(self):
        slot, row, contexts = self._extension_fixture()
        result = self._verify(
            slot,
            row,
            contexts,
            "getDuration = function(self, t)\n"
            "  return getExtensionModifier(self, t, math.floor(self:combatTalentScale(t, 6, 10)))\n"
            "end\n",
        )
        self.assertEqual(result["status"], "ok")
        self.assertEqual(
            result["fragment"],
            "ceil(floor(floor({{cts|6|10}}) * PM) * Extension)",
        )
        self.assertEqual(
            result["evidence"]["expression_atoms"],
            ["paradox_modifier", "extension_modifier"],
        )

    def test_extension_literal_argument_is_emitted(self):
        contexts = self._contexts((100.0, 100.0, 300.0, 0.0))
        targets = (1.0, 1.0, 3.0, 1.0)
        slot = {
            "slot_id": "T_Y:0",
            "kind": "numeric",
            "status": "sampled",
            "reason_code": "no_transform_fit",
            "depends_on": ["paradox"],
            "arg_values": dict(zip(self.CONTEXTS, targets)),
        }
        row = {
            "talent_id": "T_Y",
            "contexts": list(self.CONTEXTS),
            "calls": {
                context_id: [
                    self._call(
                        "combatTalentScale",
                        ("T_Y", 1, 2),
                        (1.0, 2.0, 3.0, 4.0),
                        1,
                    )
                ]
                for context_id in self.CONTEXTS
            },
            "slots": [slot],
        }
        for index, context_id in enumerate(self.CONTEXTS):
            row["calls"][context_id][0]["result"] = (1.0, 2.0, 3.0, 4.0)[index]
        result = self._verify(
            slot,
            row,
            contexts,
            "getDuration = function(self, t)\n"
            "  return getExtensionModifier(self, t, 3)\n"
            "end\n",
        )
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["fragment"], "ceil(floor(3 * PM) * Extension)")

    def test_missing_paradox_modifier_fails_closed(self):
        slot, row, contexts = self._extension_fixture()
        del contexts["c2"]["derived"]["paradox"]
        result = self._verify(
            slot,
            row,
            contexts,
            "getDuration = function(self, t)\n"
            "  return getExtensionModifier(self, t, math.floor(self:combatTalentScale(t, 6, 10)))\n"
            "end\n",
        )
        self.assertEqual(result["status"], "no_annotation")
        self.assertIsNone(result["fragment"])
        self.assertEqual(result["reason"], expr.REASON_EXTERNAL_HELPER)
        self.assertIn("paradox modifier unavailable", result["evidence"]["expression_detail"])

    def test_active_extension_mismatch_fails_closed(self):
        slot, row, contexts = self._extension_fixture()
        contexts["c2"]["derived"]["extension_modifier"] = 2.0
        result = self._verify(
            slot,
            row,
            contexts,
            "getDuration = function(self, t)\n"
            "  return getExtensionModifier(self, t, math.floor(self:combatTalentScale(t, 6, 10)))\n"
            "end\n",
        )
        self.assertEqual(result["status"], "no_annotation")
        self.assertIsNone(result["fragment"])
        self.assertEqual(result["reason"], expr.REASON_EXTERNAL_HELPER)
        self.assertIn("Extension is active", result["evidence"]["expression_detail"])

    def test_extension_full_grid_rejection(self):
        slot, row, contexts = self._extension_fixture()
        targets = dict(slot["arg_values"])
        series = expr.call_series(
            row,
            list(self.CONTEXTS),
            accept=lambda fn, _args: fn in wiki.EXPRESSION_CALL_FNS,
        )
        root, _line = self._source_root(
            "getDuration = function(self, t)\n"
            "  return getExtensionModifier(self, t, math.floor(self:combatTalentScale(t, 6, 10)))\n"
            "end\n",
            2,
        )
        candidates, detail = expr._extension_candidates(
            row,
            contexts,
            list(self.CONTEXTS),
            targets,
            series,
            lambda fn, args: wiki._call_fragment(fn, args)[0],
            root,
        )
        self.assertEqual(len(candidates), 1)
        self.assertIsNone(detail)
        targets["c2"] += 1.0
        candidates, detail = expr._extension_candidates(
            row,
            contexts,
            list(self.CONTEXTS),
            targets,
            series,
            lambda fn, args: wiki._call_fragment(fn, args)[0],
            root,
        )
        self.assertEqual(candidates, [])
        self.assertIsNone(detail)

    def _slash_fixture(self, coefficient, fragment):
        values = (0.5, 1.0, 1.5, 2.0)
        targets = tuple(100.0 + coefficient * value for value in values)
        calls = {
            context_id: [
                self._call(
                    "combatTalentIntervalDamage",
                    ("T_X", "str", 0.3, 1.5, 0.4),
                    values,
                    3,
                )
            ]
            for context_id in self.CONTEXTS
        }
        for index, context_id in enumerate(self.CONTEXTS):
            calls[context_id][0]["result"] = values[index]
        slot = {
            "slot_id": "T_SLASH:0",
            "kind": "numeric",
            "status": "sampled",
            "reason_code": "no_transform_fit",
            "arg_values": dict(zip(self.CONTEXTS, targets)),
        }
        row = {
            "talent_id": "T_SLASH",
            "contexts": list(self.CONTEXTS),
            "calls": calls,
            "slots": [slot],
        }
        result = self._verify(
            slot,
            row,
            self._contexts(),
            "getDamageMultiplier = function(self, t, hate)\n"
            "  return 1 + self:combatTalentIntervalDamage(t, \"str\", 0.3, 1.5, 0.4) * getHateMultiplier(self, 0.3, 1, false, hate)\n"
            "end\n",
            3,
        )
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["fragment"], fragment)
        self.assertNotIn("reason", result)

    def test_slash_hate_zero_endpoint(self):
        self._slash_fixture(30.0, "100 + 30 * {{ctid|Str|0.3|1.5|0.4}}")

    def test_slash_hate_full_endpoint(self):
        self._slash_fixture(100.0, "100 + 100 * {{ctid|Str|0.3|1.5|0.4}}")


class CallScalingShapeTests(unittest.TestCase):
    """Extended call shapes: Max Life, three terms, division, rounding, clamps."""

    CONTEXTS = ("c1", "c2", "c3", "c4", "c5", "c6", "c7", "c8")
    DESIGN = (
        {"tl": 1.0, "dex": 10.0},
        {"tl": 2.0, "dex": 20.0},
        {"tl": 3.0, "dex": 30.0},
        {"tl": 4.0, "dex": 40.0},
        {"tl": 5.0, "dex": 50.0},
        {"tl": 2.5, "dex": 25.0},
        {"tl": 1.5, "dex": 15.0},
        {"tl": 4.5, "dex": 45.0},
    )

    def _contexts(self, max_life=400):
        contexts = {}
        for context_id, design in zip(self.CONTEXTS, self.DESIGN):
            contexts[context_id] = {
                "context_id": context_id,
                "effective_level": design["tl"],
                "raw_level": design["tl"],
                "mastery": 1.0,
                "player": {
                    "level": 25,
                    "max_life": max_life,
                    "life": max_life,
                    "stats": {
                        "str": 20.0,
                        "dex": design["dex"],
                        "mag": 20.0,
                        "wil": 20.0,
                        "cun": 20.0,
                        "con": 20.0,
                    },
                },
                "derived": {
                    "mindpower": 50.0,
                    "spellpower": 50.0,
                    "physicalpower": 50.0,
                    "steampower": 50.0,
                },
            }
        return contexts

    def _atom_maps(self, contexts):
        by_context = {
            context_id: expr._context_atoms(contexts[context_id])
            for context_id in self.CONTEXTS
        }
        atom_ids = sorted(
            set.intersection(*[set(item) for item in by_context.values()])
        )
        atom_ids = [
            atom_id for atom_id in atom_ids if atom_id not in expr.HELPER_ATOM_IDS
        ]
        labels = {
            atom_id: by_context[self.CONTEXTS[0]][atom_id][0] for atom_id in atom_ids
        }
        values = {
            atom_id: {
                context_id: by_context[context_id][atom_id][1]
                for context_id in self.CONTEXTS
            }
            for atom_id in atom_ids
        }
        return atom_ids, labels, values

    @staticmethod
    def _render(fn, args):
        return "{{" + fn + "|" + "|".join(str(item) for item in args) + "}}"

    def _series(self, specs):
        series = []
        for position, (fn, line, args, values) in enumerate(specs):
            series.append(
                expr.CallSeries(
                    fn=fn,
                    source="@1.7.6/data/talents/sample.lua",
                    line=line,
                    position=position,
                    args=tuple(args),
                    values={
                        context_id: float(value)
                        for context_id, value in zip(self.CONTEXTS, values)
                    },
                    stable_args=True,
                )
            )
        return series

    def _extended(self, specs, targets, contexts=None, include_divisors=False):
        contexts = contexts or self._contexts()
        atom_ids, labels, atom_values = self._atom_maps(contexts)
        values = {
            context_id: float(value)
            for context_id, value in zip(self.CONTEXTS, targets)
        }
        candidates = expr._extended_candidates(
            self._series(specs),
            atom_ids,
            labels,
            atom_values,
            self.CONTEXTS,
            values,
            self._render,
            include_divisors,
            True,
        )
        chosen, ambiguous = expr._unique(candidates)
        return candidates, chosen, ambiguous, atom_values

    def test_three_term_max_life_expression_is_emitted(self):
        self.assertIn("max_life", expr.MULTIPLIER_ATOMS)
        cts = (120.0, 150.0, 190.0, 240.0, 300.0, 170.0, 135.0, 265.0)
        ctl = (0.004, 0.009, 0.014, 0.020, 0.026, 0.012, 0.007, 0.023)
        targets = tuple(
            3.5 * design["dex"] + scale + 400.0 * limit
            for design, scale, limit in zip(self.DESIGN, cts, ctl)
        )
        specs = [
            ("combatTalentScale", 2, ("T_X", 120, 400), cts),
            ("combatTalentLimit", 10, ("T_X", 0.1, 0.01, 0.05), ctl),
        ]
        _candidates, chosen, _ambiguous, atoms = self._extended(specs, targets)
        self.assertIsNotNone(chosen)
        self.assertIn("{{combatTalentScale|T_X|120|400}}", chosen.text)
        self.assertIn("{{combatTalentLimit|T_X|0.1|0.01|0.05}}", chosen.text)
        self.assertIn("3.5 * Dex", chosen.text)
        self.assertIn("Max Life *", chosen.text)
        self.assertNotIn("400 *", chosen.text)
        for index, context_id in enumerate(self.CONTEXTS):
            call_values = {
                item.key: item.values[context_id] for item in chosen.calls
            }
            values = {atom_id: atoms[atom_id][context_id] for atom_id in atoms}
            self.assertAlmostEqual(
                expr._helper_eval(chosen.node, values, call_values),
                targets[index],
                places=9,
            )

    def test_missing_max_life_does_not_bake_a_constant(self):
        cts = (120.0, 150.0, 190.0, 240.0, 300.0, 170.0, 135.0, 265.0)
        ctl = (0.004, 0.009, 0.014, 0.020, 0.026, 0.012, 0.007, 0.023)
        targets = tuple(
            3.5 * design["dex"] + scale + 400.0 * limit
            for design, scale, limit in zip(self.DESIGN, cts, ctl)
        )
        contexts = self._contexts()
        for context in contexts.values():
            context["player"].pop("max_life")
        specs = [
            ("combatTalentScale", 2, ("T_X", 120, 400), cts),
            ("combatTalentLimit", 10, ("T_X", 0.1, 0.01, 0.05), ctl),
        ]
        _candidates, chosen, _ambiguous, _atoms = self._extended(
            specs, targets, contexts=contexts
        )
        self.assertIsNone(chosen)

    def test_division_inside_rounding_is_emitted(self):
        values = (15.0, 16.0, 30.0, 31.0, 45.0, 46.0, 60.0, 61.0)
        targets = tuple(2 + math.ceil(value / 15) for value in values)
        specs = [("combatTalentSpellDamage", 2, ("T_X", 20, 200), values)]
        _candidates, chosen, _ambiguous, _atoms = self._extended(
            specs, targets, include_divisors=True
        )
        self.assertIsNotNone(chosen)
        self.assertEqual(chosen.text, "ceil({{combatTalentSpellDamage|T_X|20|200}} / 15) + 2")

    def test_nested_floor_after_rounded_scale_is_emitted(self):
        values = (1.2, 2.7, 3.1, 4.9, 5.5, 7.2, 9.8, 11.4)
        targets = tuple(math.floor(1.5 * math.floor(value)) for value in values)
        specs = [("combatTalentScale", 2, ("T_X", 1, 4), values)]
        _candidates, chosen, _ambiguous, _atoms = self._extended(specs, targets)
        self.assertIsNotNone(chosen)
        self.assertEqual(chosen.text, "floor(1.5 * floor({{combatTalentScale|T_X|1|4}}))")

    def test_two_sided_clamp_is_emitted_at_exact_boundaries(self):
        values = (0.5, 1.0, 2.0, 5.0, 9.0, 10.0, 12.0, 3.0)
        targets = tuple(min(10.0, max(2.0, value)) for value in values)
        specs = [("combatTalentScale", 2, ("T_X", 1, 4), values)]
        _candidates, chosen, _ambiguous, _atoms = self._extended(specs, targets)
        self.assertIsNotNone(chosen)
        self.assertEqual(chosen.text, "min(10, max(2, {{combatTalentScale|T_X|1|4}}))")
        self.assertEqual(targets[2], 2.0)
        self.assertEqual(targets[5], 10.0)

    def test_non_crossed_clamp_is_not_emitted(self):
        values = (3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0)
        targets = values
        specs = [("combatTalentScale", 2, ("T_X", 1, 4), values)]
        candidates, chosen, _ambiguous, atoms = self._extended(specs, targets)
        self.assertIsNone(chosen)
        self.assertFalse(any(candidate.node[0] in ("min", "max") for candidate in candidates))
        series = self._series(specs)
        call_values = {
            context_id: {series[0].key: series[0].values[context_id]}
            for context_id in self.CONTEXTS
        }
        self.assertFalse(
            expr._extended_clamp_crosses(
                expr._call_node(series[0], None),
                self.CONTEXTS,
                atoms,
                call_values,
                3.0,
                None,
            )
        )

    def test_wrong_grid_rejects_the_max_life_shape(self):
        cts = (120.0, 150.0, 190.0, 240.0, 300.0, 170.0, 135.0, 265.0)
        ctl = (0.004, 0.009, 0.014, 0.020, 0.026, 0.012, 0.007, 0.023)
        targets = [
            3.5 * design["dex"] + scale + 400.0 * limit
            for design, scale, limit in zip(self.DESIGN, cts, ctl)
        ]
        targets[3] += 1.0
        specs = [
            ("combatTalentScale", 2, ("T_X", 120, 400), cts),
            ("combatTalentLimit", 10, ("T_X", 0.1, 0.01, 0.05), ctl),
        ]
        _candidates, chosen, _ambiguous, _atoms = self._extended(specs, tuple(targets))
        self.assertIsNone(chosen)


class CallSourceFormTests(unittest.TestCase):
    """Cited call-backed source forms are exact and fail closed."""

    CONTEXTS = ("c1", "c2", "c3", "c4", "c5", "c6", "c7", "c8")

    @staticmethod
    def _render_call(fn, args):
        fragment = wiki._call_fragment(fn, args)
        return None if fragment is None else fragment[0]

    def _fixture(self, slot_id, fn, line, args, values, targets):
        contexts = {
            context_id: {
                "context_id": context_id,
                "effective_level": 2.0,
                "raw_level": 2.0,
                "mastery": 1.0,
                "player": {},
                "derived": {},
            }
            for context_id in self.CONTEXTS
        }
        calls = {
            context_id: [
                {
                    "fn": fn,
                    "ordinal": 1,
                    "result": value,
                    "args": list(args),
                    "argc": len(args),
                    "caller": {"source": "@1.7.6/data/talents/x.lua", "line": line},
                }
            ]
            for context_id, value in zip(self.CONTEXTS, values)
        }
        slot = {
            "slot_id": slot_id,
            "kind": "numeric",
            "status": "sampled",
            "reason_code": "no_transform_fit",
            "arg_values": {
                context_id: float(target)
                for context_id, target in zip(self.CONTEXTS, targets)
            },
        }
        row = {
            "talent_id": slot_id.split(":", 1)[0],
            "contexts": list(self.CONTEXTS),
            "calls": calls,
            "slots": [slot],
        }
        return slot, row, contexts

    def _resolve(self, slot_id, fn, line, args, values, targets):
        slot, row, contexts = self._fixture(slot_id, fn, line, args, values, targets)
        return expr.resolve(
            slot,
            row,
            contexts,
            render_call=self._render_call,
            source_root=Path("/nonexistent"),
            allow_no_call=False,
        )

    def test_registered_call_forms_are_emitted_verbatim(self):
        lightning = (215.5723, 160.0745, 258.5443, 327.2421, 190.1083, 238.1035, 277.3968, 311.5483)
        mucus = (0.5, 2.5811, 5.0, 1.0392, 3.2996, 2.5811, 0.75, 4.2)
        mitosis = (0.6158, 1.9244, 2.7084, 3.6544, 1.3708, 2.3570, 3.0016, 3.4663)
        command = (43.6030, 58.7202, 70.4254, 89.1382, 51.7840, 64.8575, 75.5607, 84.8633)
        venom = (1.0, 2.2920, 3.0478, 4.0, 1.7558, 2.7080, 3.3352, 3.8036)
        cases = (
            (
                "T_LIVING_LIGHTNING:4",
                "combatTalentSpellDamage",
                151,
                ("T_LIVING_LIGHTNING", 5, 500),
                lightning,
                lambda value: min(160.0, max(50.0, 50.0 + value / 10.0)),
                "min(160, max(50, 50 + {{ctspd|5|500}} / 10))",
            ),
            (
                "T_LIVING_MUCUS:2",
                "combatStatScale",
                185,
                ("cun", 0.5, 5),
                mucus,
                lambda value: math.floor(max(1.0, value)),
                "floor(max(1, {{css|Cun|0.5|5}}))",
            ),
            (
                "T_MITOSIS:2",
                "combatTalentLimit",
                36,
                ("T_MITOSIS", 6, 1.1, 4.1),
                mitosis,
                lambda value: max(1.0, math.floor(value)),
                "max(1, floor({{ctl|6|1.1|4.1}}))",
            ),
            (
                "T_COMMAND_BREATHE:2",
                "combatTalentSpellDamage",
                401,
                ("T_COMMAND_BREATHE", 20, 200, 25),
                command,
                lambda value: 2 + math.ceil(value / 15.0),
                "2 + ceil({{ctspd|20|200|PM}} / 15)",
            ),
            (
                "T_VENOMOUS_STRIKE:3",
                "combatTalentScale",
                302,
                ("T_VENOMOUS_STRIKE", 1, 4, "log"),
                venom,
                lambda value: math.floor(1.5 * math.floor(value)),
                "floor(1.5 * floor({{cts|1|4|log}}))",
            ),
        )
        for slot_id, fn, line, args, values, formula, fragment in cases:
            with self.subTest(slot_id=slot_id):
                targets = [formula(value) for value in values]
                resolution = self._resolve(slot_id, fn, line, args, values, targets)
                self.assertTrue(resolution.verified, resolution.detail)
                self.assertEqual(resolution.expression, fragment)
                self.assertEqual(resolution.checked, len(self.CONTEXTS))

    def test_wrong_grid_fails_closed_with_the_source_citation(self):
        values = (1.0, 2.2920, 3.0478, 4.0, 1.7558, 2.7080, 3.3352, 3.8036)
        targets = [math.floor(1.5 * math.floor(value)) for value in values]
        targets[2] += 1
        resolution = self._resolve(
            "T_VENOMOUS_STRIKE:3",
            "combatTalentScale",
            302,
            ("T_VENOMOUS_STRIKE", 1, 4, "log"),
            values,
            targets,
        )
        self.assertFalse(resolution.verified)
        self.assertIsNone(resolution.expression)
        self.assertEqual(resolution.reason, expr.REASON_UNVERIFIED)
        self.assertIn("cunning/poisons.lua:302", resolution.detail)

    def test_missing_call_fails_closed(self):
        slot, row, contexts = self._fixture(
            "T_LIVING_MUCUS:2",
            "combatStatScale",
            185,
            ("cun", 0.5, 5),
            (2.5,) * len(self.CONTEXTS),
            (2,) * len(self.CONTEXTS),
        )
        row["calls"] = {context_id: [] for context_id in self.CONTEXTS}
        resolution = expr.resolve(
            slot,
            row,
            contexts,
            render_call=self._render_call,
            source_root=Path("/nonexistent"),
            allow_no_call=False,
        )
        self.assertFalse(resolution.verified)
        self.assertIsNone(resolution.expression)
        self.assertIn("gifts/mucus.lua:185", resolution.detail)

    def test_pm_label_reaches_the_export_args(self):
        values = (43.6030, 58.7202, 70.4254, 89.1382, 51.7840, 64.8575, 75.5607, 84.8633)
        targets = [2 + math.ceil(value / 15.0) for value in values]
        slot, row, contexts = self._fixture(
            "T_COMMAND_BREATHE:2",
            "combatTalentSpellDamage",
            401,
            ("T_COMMAND_BREATHE", 20, 200, 25),
            values,
            targets,
        )
        rendered = wiki.render_slot("T_COMMAND_BREATHE", slot)
        result = wiki.verify_expression(
            "T_COMMAND_BREATHE",
            rendered,
            slot,
            row,
            contexts,
            source_root=Path("/nonexistent"),
        )
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["fragment"], "2 + ceil({{ctspd|20|200|PM}} / 15)")
        self.assertEqual(result["args"], ["20", "200", "PM"])


class G2CallShapeTests(unittest.TestCase):
    """Call products, x expressions, stat arguments and named inputs (G2)."""

    CONTEXTS = ("c1", "c2", "c3", "c4")
    LEVELS = (1.0, 2.0, 3.0, 4.0)
    DEX = (15.0, 40.0, 70.0, 100.0)
    SOURCE = "@1.7.6/data/talents/sample.lua"

    @classmethod
    def setUpClass(cls):
        cls._source_dir = tempfile.TemporaryDirectory()
        source = Path(cls._source_dir.name) / "game/modules/tome/data/talents/sample.lua"
        source.parent.mkdir(parents=True)
        source.write_text(
            "function getter(self, t)\n"
            + "  local value = 1\n" * 30
            + "end\n",
            encoding="utf-8",
        )
        cls.source_root = Path(cls._source_dir.name)

    @classmethod
    def tearDownClass(cls):
        cls._source_dir.cleanup()

    def _context(self, context_id: str, level: float, dex: float) -> dict:
        return {
            "context_id": context_id,
            "effective_level": level,
            "raw_level": 2.0,
            "mastery": 1.0,
            "player": {
                "level": 20,
                "max_life": 300,
                "life": 300,
                "stats": {
                    "str": 40.0,
                    "dex": dex,
                    "mag": 40.0,
                    "wil": 40.0,
                    "cun": 40.0,
                    "con": 40.0,
                },
            },
            "derived": {},
        }

    def _contexts(self):
        return {
            context_id: self._context(context_id, level, dex)
            for context_id, level, dex in zip(
                self.CONTEXTS, self.LEVELS, self.DEX
            )
        }

    def _calls(self, spec, results):
        calls: dict[str, list[dict]] = {}
        for index, context_id in enumerate(self.CONTEXTS):
            calls[context_id] = [
                {
                    "fn": fn,
                    "ordinal": ordinal,
                    "result": results[index][position],
                    "args": list(args),
                    "argc": len(args),
                    "caller": {"source": self.SOURCE, "line": line},
                }
                for position, (fn, ordinal, args, line) in enumerate(spec)
            ]
        return calls

    def _slot(self, slot_id: str, targets) -> dict:
        return {
            "slot_id": slot_id,
            "kind": "numeric",
            "status": "sampled",
            "reason_code": "no_transform_fit",
            "arg_values": dict(zip(self.CONTEXTS, targets)),
        }

    def _row(self, calls, slots) -> dict:
        return {
            "talent_id": "T_X",
            "contexts": list(self.CONTEXTS),
            "calls": calls,
            "slots": slots,
        }

    def _resolve(self, slot, row, **kwargs):
        return expr.resolve(
            slot,
            row,
            self._contexts(),
            render_call=lambda fn, args: (
                None
                if wiki._call_fragment(fn, args) is None
                else wiki._call_fragment(fn, args)[0]
            ),
            render_x_call=wiki._render_x_call,
            render_template_call=wiki._render_template_call,
            render_folded_call=wiki._render_folded_call,
            source_root=self.source_root,
            **kwargs,
        )

    # -- two-call product -------------------------------------------------

    def test_call_product_folds_the_unit_factor_into_weapon_damage(self):
        weapon = (1.0, 1.5, 2.0, 2.5)
        limit = (0.4, 0.5, 0.6, 0.65)
        spec = (
            ("combatTalentWeaponDamage", 1, ("T_X", 0.9, 2), 10),
            ("combatTalentLimit", 2, ("T_X", 1, 0.4, 0.65), 10),
        )
        results = [(weapon[i], limit[i]) for i in range(4)]
        targets = tuple(100.0 * weapon[i] * limit[i] for i in range(4))
        slot = self._slot("T_X:0", targets)
        resolution = self._resolve(slot, self._row(self._calls(spec, results), [slot]))
        self.assertTrue(resolution.verified, resolution)
        self.assertEqual(resolution.calls_used, 2)
        self.assertEqual(
            resolution.expression, "{{ctwd|90|200}} * {{ctl|1|0.4|0.65}}"
        )

    def test_call_product_from_different_sites_is_not_credited(self):
        weapon = (1.0, 1.5, 2.0, 2.5)
        limit = (0.4, 0.5, 0.6, 0.65)
        spec = (
            ("combatTalentWeaponDamage", 1, ("T_X", 0.9, 2), 10),
            ("combatTalentLimit", 2, ("T_X", 1, 0.4, 0.65), 11),
        )
        results = [(weapon[i], limit[i]) for i in range(4)]
        targets = tuple(100.0 * weapon[i] * limit[i] for i in range(4))
        slot = self._slot("T_X:0", targets)
        resolution = self._resolve(slot, self._row(self._calls(spec, results), [slot]))
        self.assertFalse(resolution.verified)
        self.assertIsNone(resolution.expression)

    # -- free-text x ------------------------------------------------------

    def test_x_is_an_atom_times_a_literal(self):
        # Rebuild the calls with the x argument moving with Talent Level.
        calls: dict[str, list[dict]] = {}
        for index, context_id in enumerate(self.CONTEXTS):
            x = 2.0 * self.LEVELS[index]
            calls[context_id] = [
                {
                    "fn": "combatLimit",
                    "ordinal": 1,
                    "result": 10.0 + index,
                    "args": [x, 100, 15, 4, 70, 50],
                    "argc": 6,
                    "caller": {"source": self.SOURCE, "line": 20},
                }
            ]
        targets = tuple(10.0 + index for index in range(4))
        slot = self._slot("T_X:0", targets)
        resolution = self._resolve(slot, self._row(calls, [slot]))
        self.assertTrue(resolution.verified, resolution)
        self.assertEqual(
            resolution.expression, "{{cl|Talent Level * 2|100|15|4|70|50}}"
        )

    def test_x_may_reference_one_registered_displayed_slot(self):
        ranges = (2.0, 3.0, 4.0, 5.0)
        calls: dict[str, list[dict]] = {}
        for index, context_id in enumerate(self.CONTEXTS):
            x = self.LEVELS[index] * ranges[index]
            calls[context_id] = [
                {
                    "fn": "combatLimit",
                    "ordinal": 1,
                    "result": 10.0 + index,
                    "args": [x, 100, 15, 4, 70, 50],
                    "argc": 6,
                    "caller": {"source": self.SOURCE, "line": 20},
                }
            ]
        targets = tuple(10.0 + index for index in range(4))
        slot = self._slot("T_X:0", targets)
        display = {
            "slot_id": "T_WAVE_OF_POWER:4",
            "kind": "numeric",
            "status": "correlated",
            "arg_values": dict(zip(self.CONTEXTS, ranges)),
        }
        resolution = self._resolve(slot, self._row(calls, [slot, display]))
        self.assertTrue(resolution.verified, resolution)
        self.assertEqual(
            resolution.expression, "{{cl|Talent Level * Range|100|15|4|70|50}}"
        )

    def test_missing_range_slot_fails_closed(self):
        calls: dict[str, list[dict]] = {}
        for index, context_id in enumerate(self.CONTEXTS):
            x = self.LEVELS[index] * (2.0 + index)
            calls[context_id] = [
                {
                    "fn": "combatLimit",
                    "ordinal": 1,
                    "result": 10.0 + index,
                    "args": [x, 100, 15, 4, 70, 50],
                    "argc": 6,
                    "caller": {"source": self.SOURCE, "line": 20},
                }
            ]
        targets = tuple(10.0 + index for index in range(4))
        slot = self._slot("T_X:0", targets)
        resolution = self._resolve(slot, self._row(calls, [slot]))
        self.assertFalse(resolution.verified)
        self.assertIsNone(resolution.expression)
        self.assertIn("no faithful x expression", resolution.detail)

    def test_wrong_grid_x_is_rejected(self):
        calls: dict[str, list[dict]] = {}
        for index, context_id in enumerate(self.CONTEXTS):
            x = 2.0 * self.LEVELS[index] + (1.0 if index == 3 else 0.0)
            calls[context_id] = [
                {
                    "fn": "combatLimit",
                    "ordinal": 1,
                    "result": 10.0 + index,
                    "args": [x, 100, 15, 4, 70, 50],
                    "argc": 6,
                    "caller": {"source": self.SOURCE, "line": 20},
                }
            ]
        targets = tuple(10.0 + index for index in range(4))
        slot = self._slot("T_X:0", targets)
        resolution = self._resolve(slot, self._row(calls, [slot]))
        self.assertFalse(resolution.verified)
        self.assertIsNone(resolution.expression)

    # -- stat-derived arguments ------------------------------------------

    def test_stat_derived_low_and_high_keep_nested_markup(self):
        lows = [
            expr._combat_stat_scale(dex, 0.4, 4.0, 0.75) for dex in self.DEX
        ]
        calls: dict[str, list[dict]] = {}
        for index, context_id in enumerate(self.CONTEXTS):
            low = lows[index]
            calls[context_id] = [
                {
                    "fn": "combatTalentScale",
                    "ordinal": 1,
                    "result": 5.0 + index,
                    "args": ["T_X", low, low * 5.0, 0.5, 4],
                    "argc": 5,
                    "caller": {"source": self.SOURCE, "line": 107},
                }
            ]
        targets = tuple(5.0 + index for index in range(4))
        slot = self._slot("T_PRECISE_STRIKES:2", targets)
        resolution = self._resolve(slot, self._row(calls, [slot]))
        self.assertTrue(resolution.verified, resolution)
        self.assertEqual(
            resolution.expression,
            "{{cts|{{css|Dex|0.4|4|0.75}}|{{css|Dex|2|20|0.75}}||4A}}",
        )

    def test_wrong_stat_argument_is_rejected(self):
        calls: dict[str, list[dict]] = {}
        for index, context_id in enumerate(self.CONTEXTS):
            low = expr._combat_stat_scale(self.DEX[index], 0.4, 4.0, 0.75)
            if index == 2:
                low += 0.01
            calls[context_id] = [
                {
                    "fn": "combatTalentScale",
                    "ordinal": 1,
                    "result": 5.0 + index,
                    "args": ["T_X", low, low * 5.0, 0.5, 4],
                    "argc": 5,
                    "caller": {"source": self.SOURCE, "line": 107},
                }
            ]
        targets = tuple(5.0 + index for index in range(4))
        slot = self._slot("T_PRECISE_STRIKES:2", targets)
        resolution = self._resolve(slot, self._row(calls, [slot]))
        self.assertFalse(resolution.verified)
        self.assertIsNone(resolution.expression)

    # -- named cross-talent input ----------------------------------------

    def _summon_calls(self, resilience_results):
        calls: dict[str, list[dict]] = {}
        for index, context_id in enumerate(self.CONTEXTS):
            calls[context_id] = [
                {
                    "fn": "combatScale",
                    "ordinal": 1,
                    "result": (7.236, 8.162, 8.873, 10.0)[index],
                    "args": [self.LEVELS[index], 5, 0, 10, 5],
                    "argc": 5,
                    "caller": {"source": self.SOURCE, "line": 458},
                },
                {
                    "fn": "combatTalentLimit",
                    "ordinal": 2,
                    "result": resilience_results[index],
                    "args": ["T_RESILIENCE", 6, 2, 5],
                    "argc": 4,
                    "caller": {"source": self.SOURCE, "line": 135},
                },
            ]
        return calls

    def test_resilience_term_is_a_named_input_not_a_baked_minus_one(self):
        resilience = (-0.12441441229956, -0.12441441229956, -0.12441441229956, 4.6388667911041)
        calls = self._summon_calls(resilience)
        targets = (
            math.floor(7.236) - 1,
            math.floor(8.162) - 1,
            math.floor(8.873) - 1,
            math.floor(10.0) + 4,
        )
        slot = self._slot("T_STONE_GOLEM:0", targets)
        resolution = self._resolve(slot, self._row(calls, [slot]))
        self.assertTrue(resolution.verified, resolution)
        self.assertEqual(
            resolution.expression,
            "floor({{cs|Talent Level|5|0|10|5}}) + Resilience",
        )

    def test_missing_resilience_call_fails_closed(self):
        calls = self._summon_calls((-0.12, -0.12, -0.12, -0.12))
        for context_id in calls:
            calls[context_id] = [calls[context_id][0]]
        targets = (6.0, 7.0, 7.0, 9.0)
        slot = self._slot("T_STONE_GOLEM:0", targets)
        resolution = self._resolve(slot, self._row(calls, [slot]))
        self.assertFalse(resolution.verified)
        self.assertIsNone(resolution.expression)

    def test_baked_minus_one_fails_on_the_resilience_grid(self):
        resilience = (-0.12441441229956, -0.12441441229956, -0.12441441229956, 4.6388667911041)
        calls = self._summon_calls(resilience)
        targets = (
            math.floor(7.236) - 1,
            math.floor(8.162) - 1,
            math.floor(8.873) - 1,
            math.floor(10.0) - 1,
        )
        slot = self._slot("T_STONE_GOLEM:0", targets)
        resolution = self._resolve(slot, self._row(calls, [slot]))
        self.assertFalse(resolution.verified)
        self.assertIsNone(resolution.expression)

    def test_add_only_scale_has_no_trailing_empty_parameter(self):
        rendered = wiki.render_slot(
            "T_X",
            {
                "slot_id": "T_X:0",
                "kind": "numeric",
                "status": "correlated",
                "call": {"fn": "combatTalentScale", "kind": "primitive"},
                "call_args": ["T_X", 1, 4, 0.5, 4],
                "call_args_stable": True,
                "transform": ["identity"],
            },
        )
        self.assertEqual(rendered["fragment"], "{{cts|1|4||4A}}")

    def test_add_and_raw_keep_the_blank_shift_parameter(self):
        rendered = wiki.render_slot(
            "T_X",
            {
                "slot_id": "T_X:0",
                "kind": "numeric",
                "status": "correlated",
                "call": {"fn": "combatTalentScale", "kind": "primitive"},
                "call_args": ["T_X", 1, 4, 0.5, 4, 0, True],
                "call_args_stable": True,
                "transform": ["identity"],
            },
        )
        self.assertEqual(rendered["fragment"], "{{cts|1|4||4A||raw}}")

    def test_shift_and_raw_keep_the_blank_add_parameter(self):
        rendered = wiki.render_slot(
            "T_X",
            {
                "slot_id": "T_X:0",
                "kind": "numeric",
                "status": "correlated",
                "call": {"fn": "combatTalentScale", "kind": "primitive"},
                "call_args": ["T_X", 1, 4, 0.5, 0, 2, True],
                "call_args_stable": True,
                "transform": ["identity"],
            },
        )
        self.assertEqual(rendered["fragment"], "{{cts|1|4|||2S|raw}}")

    def test_power_and_raw_keep_both_blank_optionals(self):
        rendered = wiki.render_slot(
            "T_X",
            {
                "slot_id": "T_X:0",
                "kind": "numeric",
                "status": "correlated",
                "call": {"fn": "combatTalentScale", "kind": "primitive"},
                "call_args": ["T_X", 1, 4, 0.75, 0, 0, True],
                "call_args_stable": True,
                "transform": ["identity"],
            },
        )
        self.assertEqual(rendered["fragment"], "{{cts|1|4|0.75|||raw}}")


class PageAssemblyTests(unittest.TestCase):
    """A5a: deterministic desc assembly and the literal channel."""

    TALENT = {
        "talent_id": "T_X",
        "name": "Example",
        "description": (
            "First #slot{T_X:0}, second #slot{T_X:1}, then #slot{T_X:2}."
        ),
    }

    @staticmethod
    def _slots():
        return {
            "T_X:0": {
                "slot_id": "T_X:0",
                "status": "ok",
                "fragment": "{{cts|1|4}}",
            },
            "T_X:1": {
                "slot_id": "T_X:1",
                "status": "needs_manual",
                "fragment": "10 + {{cts|2|6}}",
            },
            "T_X:2": {
                "slot_id": "T_X:2",
                "status": "literal",
                "literal": {
                    "text": "100 * sqrt(Talent Level / 5) / 1.5",
                    "source": "data/talents/techniques/combat-training.lua:184",
                },
            },
        }

    def test_repeated_generation_is_byte_identical(self):
        first = pagegen.page_json(self.TALENT, self._slots())
        second = pagegen.page_json(self.TALENT, self._slots())
        self.assertEqual(first.encode("utf-8"), second.encode("utf-8"))
        page = json.loads(first)
        self.assertEqual(
            page["desc"],
            "First {{cts|1|4}}, second 10 + {{cts|2|6}}, then "
            "100 * sqrt(Talent Level / 5) / 1.5.",
        )

    def test_missing_slot_fails_closed(self):
        talent = {"talent_id": "T_X", "description": "Value #slot{T_X:9}."}
        with self.assertRaises(pagegen.PageAssemblyError) as caught:
            pagegen.render_description(talent, {})
        self.assertEqual(caught.exception.slot_id, "T_X:9")
        self.assertIn("missing slot", caught.exception.reason)

    def test_sampled_slot_is_rejected(self):
        talent = {"talent_id": "T_X", "description": "Value #slot{T_X:0}."}
        slots = {
            "T_X:0": {
                "slot_id": "T_X:0",
                "status": "no_annotation",
                "reason": "conditional_value",
            }
        }
        with self.assertRaises(pagegen.PageAssemblyError) as caught:
            pagegen.render_description(talent, slots)
        self.assertIn("no_annotation", caught.exception.reason)
        self.assertIn("conditional_value", caught.exception.reason)

    def test_unresolved_placeholder_fails_closed(self):
        talent = {"talent_id": "T_X", "description": "Value #slot{T_X:0}."}
        slots = {
            "T_X:0": {
                "slot_id": "T_X:0",
                "status": "needs_manual",
                "fragment": "{{cl|<x>|6|2|20|4|100}}",
            }
        }
        with self.assertRaises(pagegen.PageAssemblyError) as caught:
            pagegen.render_description(talent, slots)
        self.assertIn("unresolved placeholder <x>", caught.exception.reason)

    def test_literal_renders_as_plain_text_with_its_source(self):
        page = pagegen.assemble_page(self.TALENT, self._slots())
        self.assertIn("100 * sqrt(Talent Level / 5) / 1.5", page["desc"])
        self.assertNotIn("#slot{", page["desc"])
        literal = page["slots"][2]
        self.assertEqual(literal["kind"], "literal")
        self.assertEqual(
            literal["source"],
            "data/talents/techniques/combat-training.lua:184",
        )

    def test_template_fragment_is_unchanged(self):
        talent = {"talent_id": "T_X", "description": "Value #slot{T_X:0}."}
        slots = {
            "T_X:0": {
                "slot_id": "T_X:0",
                "status": "ok",
                "fragment": "{{cts|1|4||4A}}",
            }
        }
        self.assertEqual(
            pagegen.render_description(talent, slots), "Value {{cts|1|4||4A}}."
        )

    def test_literal_cannot_be_confused_with_a_template(self):
        talent = {"talent_id": "T_X", "description": "Value #slot{T_X:0}."}
        slots = {
            "T_X:0": {
                "slot_id": "T_X:0",
                "status": "literal",
                "literal": {
                    "text": "{{cts|1|4}}",
                    "source": "data/talents/sample.lua:1",
                },
            }
        }
        with self.assertRaises(pagegen.PageAssemblyError) as caught:
            pagegen.render_description(talent, slots)
        self.assertIn("template markup", caught.exception.reason)

    def test_literal_without_source_fails_closed(self):
        talent = {"talent_id": "T_X", "description": "Value #slot{T_X:0}."}
        slots = {
            "T_X:0": {
                "slot_id": "T_X:0",
                "status": "literal",
                "literal": {"text": "Talent Level * 2"},
            }
        }
        with self.assertRaises(pagegen.PageAssemblyError) as caught:
            pagegen.render_description(talent, slots)
        self.assertIn("no source citation", caught.exception.reason)

    def test_slot_without_placeholder_fails_closed(self):
        # Target pages with no correlated slot keep the sampled number in the
        # description; pagegen must not silently pass that text through.
        talent = {
            "talent_id": "T_X",
            "description": "Increases weapon damage by 42%.",
            "slots": ["T_X:0"],
        }
        slots = {
            "T_X:0": {
                "slot_id": "T_X:0",
                "status": "literal",
                "literal": {
                    "text": "100 * sqrt(Talent Level / 5) / 1.5",
                    "source": "data/talents/sample.lua:1",
                },
            }
        }
        with self.assertRaises(pagegen.PageAssemblyError) as caught:
            pagegen.render_description(talent, slots)
        self.assertEqual(caught.exception.slot_id, "T_X:0")
        self.assertIn("no placeholder", caught.exception.reason)

    @staticmethod
    def _reviewed_balance_slot():
        reviewed = wiki.SOURCE_REVIEWED_VARIABLE["T_BALANCE:2"]
        return {
            "slot_id": "T_BALANCE:2",
            "status": "variable",
            "variable": reviewed["variable"],
            "notes": list(reviewed["notes"]),
        }

    def test_reviewed_slot_notes_stay_out_of_desc(self):
        talent = {
            "talent_id": "T_BALANCE",
            "name": "Balance",
            "description": "Threshold #slot{T_BALANCE:2}.",
        }
        slots = {"T_BALANCE:2": self._reviewed_balance_slot()}
        page = pagegen.assemble_page(talent, slots)
        expected = wiki.SOURCE_REVIEWED_VARIABLE["T_BALANCE:2"]["notes"][0]
        self.assertEqual(page["notes"], [expected])
        self.assertEqual(page["notes"][0]["source_ref"], expected["source_ref"])
        self.assertEqual(
            page["desc"], "Threshold the accumulated solipsism threshold."
        )
        self.assertNotIn(expected["text"], page["desc"])
        self.assertIsNone(page["existing_notes"])

    def test_duplicate_notes_are_deduplicated_and_distinct_notes_kept(self):
        duplicate = {
            "text": "Reviewed condition.",
            "kind": "state_dependent",
            "source": "source_reviewed",
            "source_ref": "game/modules/tome/data/talents/x.lua:1",
        }
        distinct = {
            "text": "A second reviewed condition.",
            "kind": "equipment_state",
            "source": "source_reviewed",
            "source_ref": "game/modules/tome/data/talents/x.lua:2",
        }
        talent = {
            "talent_id": "T_X",
            "description": "First #slot{T_X:0}, second #slot{T_X:1}.",
        }
        slots = {
            "T_X:0": {
                "slot_id": "T_X:0",
                "status": "ok",
                "fragment": "{{cts|1|4}}",
                "notes": [duplicate],
            },
            "T_X:1": {
                "slot_id": "T_X:1",
                "status": "ok",
                "fragment": "{{cts|2|6}}",
                "notes": [dict(duplicate), distinct],
            },
        }
        page = pagegen.assemble_page(talent, slots)
        self.assertEqual(page["notes"], [duplicate, distinct])

    def test_notes_section_is_verbatim_and_stops_at_the_next_heading(self):
        page_text = (
            "{{Ability box}}\n"
            "===Notes===\n"
            "* Keep [[Coral Spray]]'s note.\n"
            "** Nested detail.\n"
            "==See also==\n"
            "* Unrelated.\n"
        )
        self.assertEqual(
            pagegen.notes_section(page_text),
            "===Notes===\n* Keep [[Coral Spray]]'s note.\n** Nested detail.\n",
        )
        self.assertEqual(
            pagegen.notes_section("===Notes===\n* Ending note"),
            "===Notes===\n* Ending note",
        )
        self.assertEqual(
            pagegen.notes_section("===Notes===\na\n===Sub===\nb\n"),
            "===Notes===\na\n",
        )
        self.assertIsNone(pagegen.notes_section("{{Ability box}}\nNo notes.\n"))

    def test_textless_notes_are_skipped(self):
        talent = {
            "talent_id": "T_X",
            "description": "Value #slot{T_X:0}.",
        }
        slots = {
            "T_X:0": {
                "slot_id": "T_X:0",
                "status": "ok",
                "fragment": "{{cts|1|4}}",
                "notes": [
                    {"source_ref": "game/modules/tome/data/talents/x.lua:1"},
                    {"text": "   ", "source_ref": "x.lua:2"},
                    {
                        "text": "Kept note.",
                        "source_ref": "game/modules/tome/data/talents/x.lua:3",
                    },
                ],
            }
        }
        page = pagegen.assemble_page(talent, slots)
        self.assertEqual(
            page["notes"],
            [
                {
                    "text": "Kept note.",
                    "source_ref": "game/modules/tome/data/talents/x.lua:3",
                }
            ],
        )

    def test_notes_section_accepts_heading_variants(self):
        for heading in ("==Notes==", "===Notes===", "== Notes ==", "=== Notes ==="):
            with self.subTest(heading=heading):
                page_text = f"{heading}\n* Note body.\n==Next==\n* Other.\n"
                self.assertEqual(
                    pagegen.notes_section(page_text), f"{heading}\n* Note body.\n"
                )

    def test_notes_section_stops_before_noinclude_footer(self):
        page_text = (
            "{{Ability box}}\n"
            "===Notes===\n"
            "* Block note about resistances.\n"
            "<noinclude>[[Category: Embers of Rage]]</noinclude>\n"
        )
        self.assertEqual(
            pagegen.notes_section(page_text),
            "===Notes===\n* Block note about resistances.\n",
        )

    def test_notes_section_stops_before_category_footer(self):
        page_text = (
            "== Notes ==\n"
            "* Kept note.\n"
            "[[Category: Embers of Rage]]\n"
        )
        self.assertEqual(
            pagegen.notes_section(page_text), "== Notes ==\n* Kept note.\n"
        )

    def test_existing_notes_are_carried_verbatim_and_not_duplicated(self):
        existing = "===Notes===\n* Keep [[Coral Spray]]'s note.\n** Nested detail.\n"
        talent = {
            "talent_id": "T_BALANCE",
            "description": "Threshold #slot{T_BALANCE:2}.",
        }
        slots = {"T_BALANCE:2": self._reviewed_balance_slot()}
        page = pagegen.assemble_page(talent, slots, existing_notes=existing)
        self.assertEqual(page["existing_notes"], existing)
        self.assertNotIn("Coral Spray", page["desc"])
        self.assertNotIn("Coral Spray", json.dumps(page["notes"]))

    def test_page_json_carries_existing_notes_verbatim(self):
        existing = "===Notes===\n* Keep [[Coral Spray]]'s note.\n** Nested detail.\n"
        talent = {
            "talent_id": "T_BALANCE",
            "description": "Threshold #slot{T_BALANCE:2}.",
        }
        slots = {"T_BALANCE:2": self._reviewed_balance_slot()}
        first = pagegen.page_json(talent, slots, existing_notes=existing)
        second = pagegen.page_json(talent, slots, existing_notes=existing)
        self.assertEqual(first.encode("utf-8"), second.encode("utf-8"))
        parsed = json.loads(first)
        self.assertEqual(parsed["existing_notes"], existing)
        self.assertNotIn("Coral Spray", parsed["desc"])

    def test_page_json_with_notes_is_byte_identical_and_missing_slot_closes(self):
        talent = {
            "talent_id": "T_BALANCE",
            "description": "Threshold #slot{T_BALANCE:2}.",
        }
        slots = {"T_BALANCE:2": self._reviewed_balance_slot()}
        first = pagegen.page_json(talent, slots)
        second = pagegen.page_json(talent, slots)
        self.assertEqual(first.encode("utf-8"), second.encode("utf-8"))
        parsed = json.loads(first)
        self.assertEqual(
            parsed["notes"],
            wiki.SOURCE_REVIEWED_VARIABLE["T_BALANCE:2"]["notes"],
        )
        self.assertNotIn(parsed["notes"][0]["text"], parsed["desc"])
        with self.assertRaises(pagegen.PageAssemblyError) as caught:
            pagegen.page_json(
                {"talent_id": "T_X", "description": "Value #slot{T_X:9}."}, {}
            )
        self.assertEqual(caught.exception.slot_id, "T_X:9")


class SourceProvenStaticTests(unittest.TestCase):
    """A2: source-proven static literals and precise dynamic reasons."""

    LITERALS = {
        "T_EMERGENCY_STEAM_PURGE:0": (
            "3",
            "game/addons/tome-orcs/tome-orcs/data/talents/steam/engineering.lua:29",
        ),
        "T_GESTURE_OF_MALICE:1": (
            "5",
            "game/modules/tome/data/talents/cursed/gestures.lua:217",
        ),
        "T_GOLEM_DESTRUCT:0": (
            "4",
            "game/modules/tome/data/talents/spells/golem.lua:437",
        ),
        "T_PSYCHOMETRY:1": (
            "200",
            "game/modules/tome/data/talents/psionic/mentalism.lua:29",
        ),
        "T_RESOLVE:1": (
            "1.00",
            "game/modules/tome/data/talents/gifts/antimagic.lua:30",
        ),
        "T_SELF_SACRIFICE:0": (
            "2",
            "game/modules/tome/data/talents/cursed/self-hatred.lua:31",
        ),
        "T_TIME_STOP:1": (
            "100",
            "game/modules/tome/data/talents/chronomancy/speed-control.lua:101",
        ),
        "T_DEFILING_TOUCH:1": (
            "(1 - combatTalentLimit(max(1, Talent Level - 4), 0, 0.95, "
            "0.55)) * 100",
            "game/modules/tome/data/talents/cursed/cursed-aura.lua:42-43; "
            "game/modules/tome/data/talents/cursed/cursed-aura.lua:274",
        ),
    }

    REASONS = {
        "T_BALANCE:2": "state_dependent",
        "T_BLOCK:0": "equipment_state",
        "T_DIG_OBJECT:0": "equipment_state",
        "T_PUSH_KICK:0": "state_dependent",
        "T_PSYCHOMETRY:2": "equipment_state",
        "T_LIFE_SUPPORT:0": "equipment_state",
        "T_LIFE_SUPPORT:1": "equipment_state",
        "T_SHOCKWAVE_BOMB:0": "equipment_state",
        "T_THROW_BOMB:0": "equipment_state",
        "T_BARRIER:0": "state_dependent",
        "T_BONE_ARMOUR:1": "state_dependent",
        "T_FORCEFIELD:1": "state_dependent",
        "T_FURNACE_VENT:1": "state_dependent",
        "T_SHED_SKIN:0": "state_dependent",
        "T_AGILE_GUNNER:2": "state_dependent",
        "T_BREATH_CONTROL:2": "state_dependent",
        "T_CAUSTIC_GOLEM:2": "state_dependent",
        "T_GESTURE_OF_POWER:2": "state_dependent",
        "T_HASTE_OF_THE_DOOMED:0": "state_dependent",
        "T_ICE_ARMOUR:2": "state_dependent",
        "T_LEAVES_TIDE:2": "equipment_state",
        "T_NATURE_S_EQUILIBRIUM:2": "equipment_state",
        "T_NULLMAIL:2": "state_dependent",
        "T_OSMOSIS_SHIELD:1": "equipment_state",
        "T_POWER_IS_MONEY:2": "state_dependent",
        "T_DEFLECTION:3": "state_dependent",
        "T_DRAKE-INFUSED_BLOOD:5": "state_dependent",
        "T_DUAL_WEAPON_DEFENSE:3": "equipment_state",
        "T_ELDRITCH_INFUSION:3": "equipment_state",
        "T_ELDRITCH_STONE:0": "state_dependent",
        "T_BLACK_HOLE:5": "state_dependent",
        "T_QUANTUM_TUNNELLING:1": "state_dependent",
        "T_STRAFE:1": "equipment_state",
        "T_STRAFE:2": "equipment_state",
        "T_WILLFUL_STRIKE:3": "state_dependent",
        "T_BLAST:4": "state_dependent",
        "T_GESTURE_OF_PAIN:3": "equipment_state",
        "T_GESTURE_OF_PAIN:4": "equipment_state",
        "T_INCINERATING_BLOWS:1": "state_dependent",
        "T_SKIRMISHER_THROAT_SMASHER:2": "equipment_state",
        "T_PLASMA_BOLT:1": "state_dependent",
        "T_PLASMA_BOLT:3": "state_dependent",
        "T_DISRUPTION_SHIELD:2": "state_dependent",
        "T_DISRUPTION_SHIELD:3": "state_dependent",
        "T_DISRUPTION_SHIELD:5": "state_dependent",
        "T_DISRUPTION_SHIELD:6": "state_dependent",
        "T_UNSEEN_FORCE:8": "state_dependent",
    }

    # Phase 6 cohort v2 static literals (P6-1, 2026-12-15).
    COHORT_V2_LITERALS = {
        "T_ANARCHIC_WALK:0": (
            "8",
            "game/addons/tome-cults/tome-cults/data/talents/demented/beyond-sanity.lua:66,93-95",
        ),
        "T_ARROW_STITCHING:1": (
            "50",
            "game/modules/tome/data/talents/chronomancy/bow-threading.lua:34,117-124",
        ),
        "T_BACKLASH:0": (
            "10",
            "game/modules/tome/data/talents/psionic/discharge.lua:148,176-181",
        ),
        "T_BLADE_FLURRY:1": (
            "100",
            "game/modules/tome/data/talents/cunning/lethality.lua:101,137-139",
        ),
        "T_CONTINGENCY:1": (
            "50",
            "game/modules/tome/data/talents/chronomancy/chronomancy.lua:88,151-160",
        ),
        "T_CONTROLLED_CHAOS:1": (
            "10",
            "game/addons/tome-cults/tome-cults/data/talents/demented/beyond-sanity.lua:148,157-161",
        ),
        "T_DARK_REIGN:0": (
            "20",
            "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/talents/corruptions/doom-covenant.lua:29,47-53",
        ),
        "T_DAUNTING_PRESENCE:0": (
            "6",
            "game/modules/tome/data/talents/techniques/conditioning.lua:109,133-139",
        ),
        "T_DEFILED_BLOOD:0": (
            "10",
            "game/addons/tome-cults/tome-cults/data/talents/demented/horrific-body.lua:138,154-159",
        ),
        "T_DESTROY_MAGIC:0": (
            "8",
            "game/modules/tome/data/talents/misc/objects.lua:385,429-432",
        ),
        "T_DIRGE_OF_PESTILENCE:1": (
            "5",
            "game/modules/tome/data/talents/celestial/dirge.lua:163,205-208",
        ),
        "T_GHOUL:1": (
            "50",
            "game/modules/tome/data/talents/undeads/ghoul.lua:27,35-36",
        ),
        "T_GLACIAL_VAPOUR:1": (
            "8",
            "game/modules/tome/data/talents/spells/water.lua:87,108-112",
        ),
        "T_HEALING_INVERSION:0": (
            "4",
            "game/modules/tome/data/talents/corruptions/vile-life.lua:136,155-157",
        ),
        "T_HOPE_WANES:0": (
            "8",
            "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/talents/corruptions/oppression.lua:226-228,247-248",
        ),
        "T_HURRICANE_THROW:1": (
            "1",
            "game/modules/tome/data/talents/techniques/grappling.lua:263-265,337-339",
        ),
        "T_ICE_CLAW:1": (
            "3",
            "game/modules/tome/data/talents/gifts/cold-drake.lua:31,71-75",
        ),
        "T_MIND_LINK:1": (
            "14",
            "game/modules/tome/data/talents/psionic/mentalism.lua:241,290-295",
        ),
        "T_MIRROR_WALL:0": (
            "3",
            "game/addons/tome-orcs/tome-orcs/data/talents/celestial/reflection.lua:148-149,246-250",
        ),
        "T_RECKLESS_STRIKE:1": (
            "25",
            "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/talents/corruptions/brutality.lua:140,188",
        ),
        "T_RETHREAD:1": (
            "3",
            "game/modules/tome/data/talents/chronomancy/timeline-threading.lua:38,113-116",
        ),
        "T_ROCKET_POD:0": (
            "2",
            "game/addons/tome-orcs/tome-orcs/data/talents/steam/artillery.lua:35,81-82",
        ),
        "T_ROCKSWALLOW:0": (
            "20",
            "game/modules/tome/data/talents/gifts/earthen-vines.lua:149,174-177",
        ),
        "T_ROCKWALK:0": (
            "20",
            "game/modules/tome/data/talents/gifts/earthen-vines.lua:103,134-137",
        ),
        "T_STARSCAPE:0": (
            "8",
            "game/addons/tome-orcs/tome-orcs/data/talents/celestial/void.lua:166,180-185",
        ),
        "T_TEMPEST_OF_METAL:0": (
            "30",
            "game/addons/tome-orcs/tome-orcs/data/talents/steam/butchery.lua:84,101-106",
        ),
        "T_VILE_TRANSPLANT:1": (
            "18",
            "game/modules/tome/data/talents/corruptions/vile-life.lua:175,211-215",
        ),
        "T_WING_BUFFET:0": (
            "3",
            "game/modules/tome/data/talents/gifts/fire-drake.lua:41,76-82",
        ),
        "T_ATROPHY:1": (
            "10",
            "game/addons/tome-cults/tome-cults/data/talents/demented/chronophage.lua:37,129-132",
        ),
    }

    # Phase 7 cohort v3 static literals (P7-1, 2026-12-16).
    COHORT_V3_LITERALS = {
        "T_BLOOD_PACT:0": (
            "10",
            "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/talents/corruptions/doom-covenant.lua:126,146,148",
        ),
        "T_CACOPHONY:0": (
            "10",
            "game/addons/tome-cults/tome-cults/data/talents/demented/madness.lua:192,220-226",
        ),
        "T_CORPSELIGHT:0": (
            "3",
            "game/modules/tome/data/talents/spells/grave.lua:116,128-137",
        ),
        "T_DIGEST:1": (
            "20",
            "game/addons/tome-cults/tome-cults/data/talents/demented/slow-death.lua:32,73-78",
        ),
        "T_DIRTY_FIGHTING:2": (
            "4",
            "game/modules/tome/data/talents/cunning/dirty.lua:37,51-58",
        ),
        "T_EVASION:2": (
            "4",
            "game/modules/tome/data/talents/techniques/mobility.lua:217,231-236",
        ),
        "T_FAN_OF_KNIVES:1": (
            "5",
            "game/modules/tome/data/talents/techniques/throwing-knives.lua:229,273",
        ),
        "T_FINAL_SUNBEAM:2": (
            "15",
            "game/modules/tome/data/talents/celestial/darkside.lua:142,179",
        ),
        "T_GELID_HOST:1": (
            "4",
            "game/modules/tome/data/talents/spells/rime-wraith.lua:87,110",
        ),
        "T_GORESPLOSION:0": (
            "5",
            "game/addons/tome-orcs/tome-orcs/data/talents/steam/sawmaiming.lua:186,221",
        ),
        "T_HOLD_THE_GROUND:1": (
            "12",
            "game/modules/tome/data/talents/misc/races.lua:747,768; game/modules/tome/class/Actor.lua:6865-6894",
        ),
        "T_HYMN_NOCTURNALIST:2": (
            "5.0",
            "game/modules/tome/data/talents/celestial/hymns.lua:468,527",
        ),
        "T_INFERNO:1": (
            "5",
            "game/modules/tome/data/talents/spells/fire.lua:195,225-228",
        ),
        "T_INNER_POWER:2": (
            "10",
            "game/modules/tome/data/talents/spells/enhancement.lua:161,192-195; game/modules/tome/class/Actor.lua:6865-6915",
        ),
        "T_LUCENT_WRATH:1": (
            "2",
            "game/addons/tome-orcs/tome-orcs/data/talents/celestial/sol.lua:153,192-197",
        ),
        "T_MINDWAVE:0": (
            "5",
            "game/addons/tome-orcs/tome-orcs/data/talents/misc/races.lua:99,116-121",
        ),
        "T_MIRROR_SELF:2": (
            "50",
            "game/addons/tome-orcs/tome-orcs/data/talents/celestial/reflection.lua:362,423-428",
        ),
        "T_OBLITERATING_SMASH:0": (
            "3",
            "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/talents/corruptions/wrath.lua:32,56-60",
        ),
        "T_PANIC:0": (
            "4",
            "game/modules/tome/data/talents/cursed/fears.lua:266,295-299",
        ),
        "T_PRECISE_STRIKES:0": (
            "10",
            "game/modules/tome/data/talents/techniques/combat-techniques.lua:111,123-125",
        ),
        "T_RECLAIM:2": (
            "25",
            "game/modules/tome/data/talents/gifts/eyals-fury.lua:33,46-50",
        ),
        "T_REPROACH:1": (
            "3",
            "game/modules/tome/data/talents/cursed/punishments.lua:28,35,61-66; game/engines/default/engine/interface/ActorTalents.lua:1049-1052",
        ),
        "T_ROSEBLOOM:0": (
            "20",
            "game/modules/tome/data/talents/cursed/crimson-templar.lua:192,262-270",
        ),
        "T_SAND_BREATH:2": (
            "3",
            "game/modules/tome/data/talents/gifts/sand-drake.lua:193,218-223",
        ),
        "T_SCOUNDREL:2": (
            "4",
            "game/modules/tome/data/talents/cunning/scoundrel.lua:62,103-109",
        ),
        "T_SELF_JUDGEMENT:2": (
            "40",
            "game/modules/tome/data/talents/cursed/self-hatred.lua:163,197-203",
        ),
        "T_SEVERED_THREADS:0": (
            "15",
            "game/addons/tome-cults/tome-cults/data/talents/demented/chronophage.lua:142,145-150",
        ),
        "T_SMOKESCREEN:0": (
            "2",
            "game/modules/tome/data/talents/cunning/artifice.lua:510,584-585",
        ),
        "T_SOLAR_ORB:2": (
            "28",
            "game/addons/tome-orcs/tome-orcs/data/talents/celestial/sol.lua:33,52,102-103; game/engines/default/engine/interface/ActorTalents.lua:1049-1052",
        ),
        "T_STATIC_SHOT:0": (
            "2",
            "game/addons/tome-orcs/tome-orcs/data/talents/steam/gunner-training.lua:123,177-182",
        ),
        "T_TELEPORT:2": (
            "15",
            "game/modules/tome/data/talents/spells/conveyance.lua:182,281-282",
        ),
        "T_THOUGHT_FORMS:2": (
            "10",
            "game/modules/tome/data/talents/psionic/thought-forms.lua:479,504-510",
        ),
        "T_TRANSCENDENT_TELEKINESIS:0": (
            "5",
            "game/modules/tome/data/talents/psionic/kinetic-mastery.lua:30,52",
        ),
        "T_TWILIGHT_SURGE:2": (
            "5",
            "game/modules/tome/data/talents/celestial/star-fury.lua:115,133,136; game/engines/default/engine/interface/ActorTalents.lua:1056-1059",
        ),
        "T_WORMHOLE:0": (
            "10",
            "game/modules/tome/data/talents/chronomancy/spacetime-weaving.lua:137,236,240; game/engines/default/engine/interface/ActorTalents.lua:1049-1052",
        ),
        "T_WORM_THAT_STABS:0": (
            "10",
            "game/addons/tome-cults/tome-cults/data/talents/demented/friend-of-the-worm.lua:451,515",
        ),
        "T_ACCELERATE:0": (
            "4",
            "game/addons/tome-cults/tome-cults/data/talents/demented/timethief.lua:32,62,68; game/engines/default/engine/interface/ActorTalents.lua:1056-1059",
        ),
        "T_AGONY:0": (
            "5",
            "game/modules/tome/data/talents/cursed/punishments.lua:276,301,306",
        ),
        "T_BLACK_MONOLITH:1": (
            "1",
            "game/addons/tome-cults/tome-cults/data/talents/demented/void.lua:207,281; game/engines/default/engine/interface/ActorTalents.lua:1056-1059",
        ),
        "T_BLINDSIDE:0": (
            "6",
            "game/modules/tome/data/talents/cursed/strife.lua:244,277; game/engines/default/engine/interface/ActorTalents.lua:1049-1052",
        ),
    }

    # Phase 8 cohort v4 static literals (P8-1, 2026-12-17).
    COHORT_V4_LITERALS = {
        "T_BLOOD_BOIL:0": (
            "10",
            "game/modules/tome/data/talents/corruptions/blood.lua:128,159-161",
        ),
        "T_CAUSTIC_MIRE:0": (
            "3",
            "game/modules/tome/data/talents/spells/acid-alchemy.lua:85,116-120",
        ),
        "T_CHARGED_SHIELD:0": (
            "40",
            "game/modules/tome/data/talents/psionic/absorption.lua:26-28,319-320,325",
        ),
        "T_CORONA:1": (
            "6",
            "game/modules/tome/data/talents/celestial/eclipse.lua:76,129,133",
        ),
        "T_CRUSADE:3": (
            "1",
            "game/modules/tome/data/talents/celestial/guardian.lua:198,223-227",
        ),
        "T_DARK_WHISPERS:0": (
            "3",
            "game/addons/tome-cults/tome-cults/data/talents/demented/madness.lua:31,61-65",
        ),
        "T_DIG:1": (
            "10",
            "game/modules/tome/data/talents/spells/earth.lua:31,71-75",
        ),
        "T_DUCK_AND_DODGE:1": (
            "50",
            "game/modules/tome/data/talents/misc/races.lua:605,614,617-618",
        ),
        "T_FLARE:1": (
            "2",
            "game/modules/tome/data/talents/techniques/marksmanship.lua:82,112-118",
        ),
        "T_GRAVITY_WELL:0": (
            "4",
            "game/modules/tome/data/talents/chronomancy/gravity.lua:233,264,267",
        ),
        "T_KINETIC_SHIELD:0": (
            "40",
            "game/modules/tome/data/talents/psionic/absorption.lua:26-28,187-195",
        ),
        "T_LIGHTNING_WEB:0": (
            "4",
            "game/addons/tome-orcs/tome-orcs/data/talents/steam/magnetism.lua:272,298-307",
        ),
        "T_MATERIALIZE_BARRIER:0": (
            "3",
            "game/modules/tome/data/talents/chronomancy/matter.lua:171,251-258",
        ),
        "T_MIND_BLAST:0": (
            "10",
            "game/modules/tome/data/talents/celestial/twilight.lua:164,183-187",
        ),
        "T_NEBULA_SPEAR:1": (
            "4",
            "game/addons/tome-orcs/tome-orcs/data/talents/celestial/void.lua:28,100-104",
        ),
        "T_PSIONIC_DISRUPTION:1": (
            "5",
            "game/addons/tome-possessors/data/talents/psionic/battle-psionics.lua:78,140",
        ),
        "T_REABSORB:2": (
            "3",
            "game/modules/tome/data/talents/gifts/ooze.lua:158,169",
        ),
        "T_REACTIVE_ARMOR:2": (
            "25",
            "game/addons/tome-orcs/tome-orcs/data/talents/steam/demolition.lua:116,144,146,150",
        ),
        "T_REALITY_FRACTURE:3": (
            "3",
            "game/addons/tome-cults/tome-cults/data/talents/demented/rift.lua:35,184,188-189",
        ),
        "T_RETCH:0": (
            "10",
            "game/modules/tome/data/talents/undeads/ghoul.lua:108,132,136",
        ),
        "T_SAVAGE_HUNTER:1": (
            "4",
            "game/modules/tome/data/talents/cursed/predator.lua:70,242; game/engines/default/engine/interface/ActorTalents.lua:1056-1060",
        ),
        "T_SLAM:1": (
            "2",
            "game/modules/tome/data/talents/cursed/rampage.lua:159-160,217,219-220",
        ),
        "T_SLASH:3": (
            "15",
            "game/modules/tome/data/talents/cursed/slaughter.lua:42-44,74-81",
        ),
        "T_TERMINUS:1": (
            "10",
            "game/addons/tome-cults/tome-cults/data/talents/demented/chronophage.lua:180,222,225",
        ),
        "T_THERMAL_SHIELD:0": (
            "40",
            "game/modules/tome/data/talents/psionic/absorption.lua:26-28,254,260",
        ),
        "T_TRANSCENDENT_ELECTROKINESIS:0": (
            "5",
            "game/modules/tome/data/talents/psionic/charged-mastery.lua:31,44,53",
        ),
        "T_TRANSCENDENT_PYROKINESIS:0": (
            "5",
            "game/modules/tome/data/talents/psionic/thermal-mastery.lua:31,44,53",
        ),
        "T_TYRANT:2": (
            "2",
            "game/modules/tome/data/talents/cursed/fears.lua:247,254",
        ),
        "T_WARDEN_S_FOCUS:0": (
            "120",
            "game/modules/tome/data/talents/chronomancy/guardian.lua:179,204,207-209",
        ),
        "T_WAR_HOUND:3": (
            "15",
            "game/modules/tome/data/talents/gifts/summon-melee.lua:111-118,176,181",
        ),
        "T_BONEYARD:0": (
            "5",
            "game/modules/tome/data/talents/spells/eradication.lua:28,32,54,64,68",
        ),
        "T_CELESTIAL_SURGE:0": (
            "50",
            "game/modules/tome/data/talents/celestial/circles.lua:183,211,215",
        ),
        "T_CORPSE_EXPLOSION:2": (
            "2",
            "game/modules/tome/data/talents/spells/master-of-flesh.lua:255,267,272",
        ),
        "T_FIERY_TORMENT:1": (
            "5",
            "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/talents/corruptions/torture.lua:164,181-190",
        ),
        "T_SPATIAL_TETHER:1": (
            "15",
            "game/modules/tome/data/talents/chronomancy/spacetime-folding.lua:259,384-392",
        ),
        "T_TENDRILS_ERUPTION:3": (
            "20",
            "game/addons/tome-cults/tome-cults/data/talents/demented/tentacles.lua:186,227-235",
        ),
        "T_HALO_OF_RUIN:0": (
            "2",
            "game/addons/tome-cults/tome-cults/data/talents/demented/nether.lua:302,317-323",
        ),
        "T_HEAVY_WEAPONS:0": (
            "5",
            "game/addons/tome-orcs/tome-orcs/data/talents/steam/heavy-weapons.lua:34,64-81",
        ),
        "T_DARK_VISION:0": (
            "10",
            "game/modules/tome/data/talents/cursed/darkness.lua:364,372,375-376",
        ),
        "T_DECAYING_GROUNDS:0": (
            "5",
            "game/addons/tome-cults/tome-cults/data/talents/demented/scourge-drake.lua:80,101-103",
        ),
        "T_EXPLOSION_EXPERT:1": (
            "0",
            "game/modules/tome/data/talents/spells/explosives.lua:186-187,197",
        ),
        "T_GLOOM:1": (
            "3",
            "game/modules/tome/data/talents/cursed/gloom.lua:45-47,122,127",
        ),
        "T_HIDEOUS_VISIONS:0": (
            "10",
            "game/addons/tome-cults/tome-cults/data/talents/demented/madness.lua:75,154,157-159",
        ),
        "T_HIDEOUS_VISIONS:1": (
            "3",
            "game/addons/tome-cults/tome-cults/data/talents/demented/madness.lua:76,155,157-159",
        ),
        "T_MASS_HYSTERIA:0": (
            "1",
            "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/talents/corruptions/oppression.lua:117-119,130,146",
        ),
        "T_MASS_HYSTERIA:1": (
            "10",
            "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/talents/corruptions/oppression.lua:114-116,129,146",
        ),
        "T_MASTER_MARKSMAN:2": (
            "15",
            "game/modules/tome/data/talents/techniques/marksmanship.lua:40-43,48,50-52",
        ),
        "T_POLARIZATION:0": (
            "0",
            "game/addons/tome-orcs/tome-orcs/data/talents/celestial/energies.lua:122-125; game/modules/tome/class/Actor.lua:577-586",
        ),
        "T_POLARIZATION:1": (
            "0",
            "game/addons/tome-orcs/tome-orcs/data/talents/celestial/energies.lua:122-125; game/modules/tome/class/Actor.lua:577-586",
        ),
        "T_QUANTUM_TUNNELLING:0": (
            "10",
            "game/addons/tome-cults/tome-cults/data/talents/demented/rift.lua:201,252,255-257",
        ),
    }

    # Phase 9 cohort v5 static literals I (P9-1, 2026-12-18).
    COHORT_V5_LITERALS = {
        "T_RECKLESS_CHARGE:0": (
            "35",
            "game/modules/tome/data/talents/cursed/"
            "slaughter.lua:173-174,268",
        ),
        "T_RECKLESS_CHARGE:1": (
            "70",
            "game/modules/tome/data/talents/cursed/"
            "slaughter.lua:173-174,268",
        ),
        "T_SKIRMISHER_BOMBARDMENT:0": (
            "20",
            "game/modules/tome/data/talents/techniques/"
            "skirmisher-slings.lua:190-191,199-200",
        ),
        "T_SKIRMISHER_BOMBARDMENT:1": (
            "3",
            "game/modules/tome/data/talents/techniques/"
            "skirmisher-slings.lua:187-188,199-200",
        ),
        "T_SUPERCHARGE_GOLEM:1": (
            "7",
            "game/modules/tome/data/talents/spells/"
            "advanced-golemancy.lua:86,122-126",
        ),
        "T_ACIDFIRE:0": (
            "4",
            "game/modules/tome/data/talents/gifts/eyals-fury.lua:92,159-162",
        ),
        "T_ACIDFIRE:1": (
            "5",
            "game/modules/tome/data/talents/gifts/eyals-fury.lua:99,159-162",
        ),
        "T_BATHE_IN_LIGHT:0": (
            "2",
            "game/modules/tome/data/talents/celestial/"
            "light.lua:60,82-86,91",
        ),
        "T_BONE_SPEAR:1": (
            "20",
            "game/modules/tome/data/talents/corruptions/bone.lua:32,57-58",
        ),
        "T_BONE_SPEAR:2": (
            "100",
            "game/modules/tome/data/talents/corruptions/bone.lua:32,57-58",
        ),
        "T_CREEPING_DARKNESS:1": (
            "3",
            "game/modules/tome/data/talents/cursed/"
            "darkness.lua:164,348,352-353",
        ),
        "T_DREAD_END:0": (
            "10",
            "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/"
            "talents/corruptions/doom-covenant.lua:65,104,110",
        ),
        "T_DREAD_END:1": (
            "8",
            "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/"
            "talents/corruptions/doom-covenant.lua:68,105,110",
        ),
        "T_DREAM_CRUSHER:2": (
            "30",
            "game/modules/tome/data/talents/psionic/"
            "dream-smith.lua:196,225-231",
        ),
        "T_FEARFEAST:0": (
            "10",
            "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/"
            "talents/corruptions/oppression.lua:157-159,207-208",
        ),
        "T_FEARFEAST:3": (
            "4.0",
            "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/"
            "talents/corruptions/oppression.lua:168-170,207-208",
        ),
        "T_LASH_OUT:2": (
            "15",
            "game/addons/tome-cults/tome-cults/data/talents/demented/"
            "tentacles.lua:96,162,166",
        ),
        "T_LASH_OUT:3": (
            "5",
            "game/addons/tome-cults/tome-cults/data/talents/demented/"
            "tentacles.lua:97,163,166",
        ),
        "T_OVERRUN:3": (
            "30",
            "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
            "mecharachnid.lua:713,776-777",
        ),
        "T_RIMEBARK:3": (
            "10",
            "game/modules/tome/data/talents/gifts/"
            "summon-distance.lua:666,734,739",
        ),
        "T_RITCH_FLAMESPITTER:3": (
            "10",
            "game/modules/tome/data/talents/gifts/"
            "summon-distance.lua:423,490,495",
        ),
        "T_SHADOW_VEIL:0": (
            "3",
            "game/modules/tome/data/talents/cunning/"
            "ambush.lua:162,188-192,198",
        ),
        "T_SHADOW_VEIL:1": (
            "7",
            "game/modules/tome/data/talents/cunning/"
            "ambush.lua:164,188-192,198",
        ),
        "T_SPIDER:3": (
            "10",
            "game/modules/tome/data/talents/gifts/"
            "summon-utility.lua:251-257,322,327",
        ),
        "T_SUPERNOVA:1": (
            "6",
            "game/addons/tome-orcs/tome-orcs/data/talents/celestial/"
            "cosmic.lua:169,193,195,198",
        ),
        "T_WILLFUL_STRIKE:1": (
            "2",
            "game/modules/tome/data/talents/cursed/"
            "force-of-will.lua:35-37,138-143",
        ),
        "T_BLAST:2": (
            "2",
            "game/modules/tome/data/talents/cursed/"
            "force-of-will.lua:253-255,307-314",
        ),
        "T_DARKEST_LIGHT:0": (
            "10",
            "game/modules/tome/data/talents/celestial/eclipse.lua:148",
        ),
        "T_DARKEST_LIGHT:4": (
            "5",
            "game/modules/tome/data/talents/celestial/eclipse.lua:155",
        ),
        "T_DESOLATE_WASTE:0": (
            "25",
            "game/modules/tome/data/talents/spells/"
            "glacial-waste.lua:183,203-208",
        ),
        "T_ERUPTING_DARKNESS:1": (
            "7",
            "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/"
            "talents/corruptions/doom-covenant.lua:159,256-262",
        ),
        "T_ERUPTING_DARKNESS:2": (
            "5",
            "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/"
            "talents/corruptions/doom-covenant.lua:164,256-262",
        ),
        "T_HORRIFYING_BLOWS:1": (
            "8",
            "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/"
            "talents/corruptions/oppression.lua:69-71,90,95-96",
        ),
        "T_NIGHTMARE:0": (
            "7",
            "game/modules/tome/data/talents/psionic/"
            "nightmare.lua:30,77-78,83,86",
        ),
        "T_RAMPAGE:0": (
            "5",
            "game/modules/tome/data/talents/cursed/"
            "rampage.lua:29-31,85-86,91,95",
        ),
        "T_RAMPAGE:1": (
            "8",
            "game/modules/tome/data/talents/cursed/"
            "rampage.lua:32-34,85-87,91,95",
        ),
        "T_SPLATTER_SIGILS:2": (
            "2",
            "game/modules/tome/data/talents/cursed/"
            "crimson-templar.lua:126-131,136",
        ),
        "T_SPLATTER_SIGILS:4": (
            "5",
            "game/modules/tome/data/talents/cursed/"
            "crimson-templar.lua:95,126-136",
        ),
        "T_SUNBURST:1": (
            "10",
            "game/modules/tome/data/talents/celestial/"
            "sunlight.lua:198,237-238",
        ),
        "T_SUNBURST:4": (
            "4",
            "game/modules/tome/data/talents/celestial/"
            "sunlight.lua:204,237-238",
        ),
        "T_SUN_FLARE:1": (
            "4",
            "game/modules/tome/data/talents/celestial/"
            "sunlight.lua:88,107-117",
        ),
        "T_SUN_FLARE:4": (
            "4",
            "game/modules/tome/data/talents/celestial/"
            "sunlight.lua:90,107-117",
        ),
        "T_VITALITY:2": (
            "8",
            "game/modules/tome/data/talents/techniques/"
            "conditioning.lua:31,38-46",
        ),
        "T_VITALITY:4": (
            "15",
            "game/modules/tome/data/talents/techniques/"
            "conditioning.lua:26,38-46",
        ),
        "T_EXPOSE_WEAKNESS:1": (
            "3",
            "game/modules/tome/data/talents/cunning/"
            "lethality.lua:59,75-82",
        ),
        "T_EXPOSE_WEAKNESS:4": (
            "30",
            "game/modules/tome/data/talents/cunning/"
            "lethality.lua:57,75-82",
        ),
        "T_STONESHIELD:4": (
            "30",
            "game/modules/tome/data/talents/gifts/"
            "earthen-power.lua:40,42-48",
        ),
        "T_ELEMENTAL_HARMONY:0": (
            "5",
            "game/modules/tome/data/talents/gifts/"
            "harmony.lua:72,87-101",
        ),
        "T_ELEMENTAL_HARMONY:1": (
            "5",
            "game/modules/tome/data/talents/gifts/"
            "harmony.lua:72,87-101",
        ),
        "T_INCINERATING_BLOWS:4": (
            "3",
            "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/"
            "talents/corruptions/torture.lua:56-58,89-103",
        ),
        "T_INSTILL_FEAR:0": (
            "2",
            "game/modules/tome/data/talents/cursed/"
            "fears.lua:29,184-197",
        ),
        "T_INSTILL_FEAR:3": (
            "8",
            "game/modules/tome/data/talents/cursed/"
            "fears.lua:31-33,184-197",
        ),
        "T_CLINCH:0": (
            "100",
            "game/modules/tome/data/talents/techniques/"
            "grappling.lua:71,98-107",
        ),
        "T_CLINCH:1": (
            "5",
            "game/modules/tome/data/talents/techniques/"
            "grappling.lua:67,98-107",
        ),
    }
    COHORT_V5_UNSUPPORTED = {
        "T_RIMEBARK:3",
        "T_RITCH_FLAMESPITTER:3",
        "T_SPIDER:3",
    }

    # Phase 9 cohort v5 static literals II (P9-2, 2026-12-18).
    COHORT_V5_II_LITERALS = {
        "T_SCATTER_SHOT:3": (
            "20",
            "game/modules/tome/data/talents/techniques/"
            "archery.lua:348-355,409-412; "
            "game/modules/tome/data/talents/techniques/"
            "marksmanship.lua:134; "
            "game/modules/tome/data/talents/techniques/sniper.lua:166",
        ),
        "T_DESOLATE_WASTE:4": (
            "4.0",
            "game/modules/tome/data/talents/spells/"
            "glacial-waste.lua:183,208",
        ),
        "T_NIGHTMARE:4": (
            "20",
            "game/modules/tome/data/talents/psionic/"
            "nightmare.lua:33-38,82,86; "
            "game/modules/tome/data/talents/psionic/slumber.lua:108",
        ),
        "T_SHIVGOROTH_FORM:3": (
            "100",
            "game/modules/tome/data/talents/spells/water.lua:"
            "198,206,211-225; game/modules/tome/class/Actor.lua:6809",
        ),
        "T_VOLCANIC_ROCK:0": (
            "200",
            "game/modules/tome/data/talents/spells/deeprock.lua:73,76; "
            "game/modules/tome/data/talents/misc/npcs.lua:1546; "
            "game/modules/tome/class/Actor.lua:6790",
        ),
        "T_VOLCANIC_ROCK:4": (
            "100",
            "game/modules/tome/data/talents/spells/deeprock.lua:73,76; "
            "game/modules/tome/data/talents/misc/npcs.lua:1539; "
            "game/modules/tome/class/Actor.lua:6809",
        ),
        "T_SKIRMISHER_THROAT_SMASHER:1": (
            "-49",
            "game/modules/tome/data/talents/cunning/"
            "called-shots.lua:138-140,178-183",
        ),
        "T_CLINCH:4": (
            "6",
            "game/modules/tome/data/talents/techniques/"
            "grappling.lua:69,98-107",
        ),
        "T_DISEASED_TONGUE:0": (
            "100",
            "game/addons/tome-cults/tome-cults/data/talents/demented/"
            "disfigured-face.lua:34,78-89",
        ),
        "T_DISEASED_TONGUE:1": (
            "6",
            "game/addons/tome-cults/tome-cults/data/talents/demented/"
            "disfigured-face.lua:35,78-89",
        ),
        "T_DISEASED_TONGUE:4": (
            "10",
            "game/addons/tome-cults/tome-cults/data/talents/demented/"
            "disfigured-face.lua:36,78-89",
        ),
        "T_HARASS_PREY:0": (
            "35",
            "game/modules/tome/data/talents/cursed/"
            "endless-hunt.lua:105-107,159-167",
        ),
        "T_HARASS_PREY:1": (
            "67",
            "game/modules/tome/data/talents/cursed/"
            "endless-hunt.lua:105-107,159-167",
        ),
        "T_HARASS_PREY:4": (
            "2",
            "game/modules/tome/data/talents/cursed/"
            "endless-hunt.lua:111-113,159-167",
        ),
        "T_HEIGHTEN_FEAR:0": (
            "8",
            "game/modules/tome/data/talents/cursed/"
            "fears.lua:212-214,225-234",
        ),
        "T_HEIGHTEN_FEAR:1": (
            "4",
            "game/modules/tome/data/talents/cursed/"
            "fears.lua:215-217,225-234",
        ),
        "T_HEIGHTEN_FEAR:4": (
            "8",
            "game/modules/tome/data/talents/cursed/"
            "fears.lua:31-33,226-233",
        ),
        "T_PLASMA_BOLT:2": (
            "1",
            "game/addons/tome-orcs/tome-orcs/data/talents/celestial/"
            "energies.lua:162,211-217",
        ),
        "T_SKIRMISHER_THE_ETERNAL_WARRIOR:2": (
            "3",
            "game/modules/tome/data/talents/techniques/"
            "tireless-combatant.lua:204-206,232-239",
        ),
        "T_SKIRMISHER_THE_ETERNAL_WARRIOR:3": (
            "5",
            "game/modules/tome/data/talents/techniques/"
            "tireless-combatant.lua:207-209,232-239",
        ),
        "T_SKIRMISHER_THE_ETERNAL_WARRIOR:4": (
            "19",
            "game/modules/tome/data/talents/techniques/"
            "tireless-combatant.lua:210-216,236-239",
        ),
        "T_WEAKNESS:1": (
            "3",
            "game/modules/tome/data/talents/cursed/"
            "gloom.lua:138-140,145-153",
        ),
        "T_WEAKNESS:3": (
            "2",
            "game/modules/tome/data/talents/cursed/"
            "gloom.lua:142-143,145-153",
        ),
        "T_BOULDER_ROCK:3": (
            "100",
            "game/modules/tome/data/talents/spells/deeprock.lua:89,92; "
            "game/modules/tome/data/talents/misc/npcs.lua:1154,1181; "
            "game/modules/tome/class/Actor.lua:6809",
        ),
        "T_BOULDER_ROCK:7": (
            "1",
            "game/modules/tome/data/talents/spells/deeprock.lua:89,92; "
            "game/modules/tome/data/talents/misc/npcs.lua:1160,1181",
        ),
        "T_CHARGED_AURA:1": (
            "0.5",
            "game/modules/tome/data/talents/psionic/"
            "projection.lua:27-29,536,542",
        ),
        "T_CHARGED_AURA:3": (
            "0.5",
            "game/modules/tome/data/talents/psionic/"
            "projection.lua:27-29,537,542",
        ),
        "T_CHARGED_AURA:4": (
            "6",
            "game/modules/tome/data/talents/psionic/"
            "projection.lua:389,424-426,538,542",
        ),
        "T_POISON_STORM:0": (
            "4",
            "game/modules/tome/data/talents/corruptions/"
            "blight.lua:160,207-217",
        ),
        "T_TWILIT_ECHOES:1": (
            "0.10",
            "game/addons/tome-orcs/tome-orcs/data/talents/celestial/"
            "void.lua:133,150-154",
        ),
        "T_TWILIT_ECHOES:2": (
            "3",
            "game/addons/tome-orcs/tome-orcs/data/talents/celestial/"
            "void.lua:131,146,154",
        ),
        "T_TWILIT_ECHOES:5": (
            "3",
            "game/addons/tome-orcs/tome-orcs/data/talents/celestial/"
            "void.lua:131,146,154",
        ),
        "T_STALK:0": (
            "40",
            "game/modules/tome/data/talents/cursed/"
            "endless-hunt.lua:42-44,84-91",
        ),
        "T_STALK:3": (
            "0.50",
            "game/modules/tome/data/talents/cursed/"
            "endless-hunt.lua:45-48,82-91",
        ),
        "T_STALK:9": (
            "1.50",
            "game/modules/tome/data/talents/cursed/"
            "endless-hunt.lua:45-48,82-91",
        ),
        "T_AURA_OF_SILENCE:0": (
            "3",
            "game/modules/tome/data/talents/gifts/"
            "antimagic.lua:75,111,117",
        ),
        "T_AURA_OF_SILENCE:1": (
            "3",
            "game/modules/tome/data/talents/gifts/"
            "antimagic.lua:74,110-111,117",
        ),
        "T_AURA_OF_SILENCE:2": (
            "6",
            "game/modules/tome/data/talents/gifts/"
            "antimagic.lua:76,112,117",
        ),
        "T_MUTATED_HAND:6": (
            "30",
            "game/addons/tome-cults/tome-cults/data/talents/demented/"
            "tentacles.lua:36,67,80",
        ),
        "T_MUTATED_HAND:8": (
            "10",
            "game/addons/tome-cults/tome-cults/data/talents/demented/"
            "tentacles.lua:38,80",
        ),
        "T_HEAVY_WEAPON_EXPERTISE:5": (
            "4",
            "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
            "heavy-weapons.lua:621,781,788",
        ),
        "T_KINETIC_AURA:1": (
            "0.5",
            "game/modules/tome/data/talents/psionic/"
            "projection.lua:27-29,249,258",
        ),
        "T_KINETIC_AURA:3": (
            "0.5",
            "game/modules/tome/data/talents/psionic/"
            "projection.lua:27-29,249,258",
        ),
        "T_KINETIC_AURA:4": (
            "6",
            "game/modules/tome/data/talents/psionic/"
            "projection.lua:145,181-183,250,258",
        ),
        "T_KINETIC_AURA:5": (
            "6",
            "game/modules/tome/data/talents/psionic/"
            "projection.lua:164,254,258",
        ),
        "T_THERMAL_AURA:1": (
            "0.5",
            "game/modules/tome/data/talents/psionic/"
            "projection.lua:27-29,369,378",
        ),
        "T_THERMAL_AURA:3": (
            "0.5",
            "game/modules/tome/data/talents/psionic/"
            "projection.lua:27-29,369,378",
        ),
        "T_THERMAL_AURA:4": (
            "6",
            "game/modules/tome/data/talents/psionic/"
            "projection.lua:269,310-311,370,378",
        ),
        "T_THERMAL_AURA:5": (
            "6",
            "game/modules/tome/data/talents/psionic/"
            "projection.lua:293,367,378",
        ),
        "T_UNSEEN_FORCE:4": (
            "5",
            "game/modules/tome/data/talents/cursed/"
            "force-of-will.lua:326,367",
        ),
        "T_UNSEEN_FORCE:6": (
            "2",
            "game/modules/tome/data/talents/cursed/"
            "force-of-will.lua:331-333,367",
        ),
        "T_WEAPON_MANIFOLD:3": (
            "30",
            "game/modules/tome/data/talents/chronomancy/"
            "temporal-combat.lua:276,286,291",
        ),
        "T_WEAPON_MANIFOLD:11": (
            "30",
            "game/modules/tome/data/talents/chronomancy/"
            "temporal-combat.lua:275,288,291",
        ),
    }
    COHORT_V5_II_NOTES = {
        "T_SCATTER_SHOT:3": (
            "getMarkChance(T_AIM)",
            "chance * getMarkChance(T_TRUESHOT) / 100",
            "archery.lua:348-355,409-412",
            "marksmanship.lua:134",
            "sniper.lua:166",
        ),
        "T_NIGHTMARE:4": (
            "T_SANDMAN",
            "20 - combatTalentLimit(T_SANDMAN, 12, 4, 10)",
            "nightmare.lua:33-38,82,86",
            "slumber.lua:108",
        ),
    }
    COHORT_V5_II_UNSUPPORTED = {"T_SHIVGOROTH_FORM:3"}
    COHORT_V5_II_UNVERIFIED = {"T_SKIRMISHER_THROAT_SMASHER:1"}

    # Phase 10 cohort v6 static literals (P10-1, 2026-12-18).
    COHORT_V6_LITERALS = {
        "T_GLYPHS:0": (
            "10",
            "game/modules/tome/data/talents/celestial/glyphs.lua:32",
        ),
        "T_GLYPHS:2": (
            "4",
            "game/modules/tome/data/talents/celestial/glyphs.lua:42",
        ),
        "T_GLYPHS:7": (
            "2",
            "game/modules/tome/data/talents/celestial/glyphs.lua:61",
        ),
        "T_THROWING_KNIVES:0": (
            "70",
            "game/modules/tome/data/talents/techniques/"
            "throwing-knives.lua:35,61-62,183-188,210-212",
        ),
        "T_THROWING_KNIVES:2": (
            "50",
            "game/modules/tome/data/talents/techniques/"
            "throwing-knives.lua:35,61-63,183-188,210-212",
        ),
        "T_THROWING_KNIVES:5": (
            "2",
            "game/modules/tome/data/talents/techniques/"
            "throwing-knives.lua:138,199-212",
        ),
    }
    COHORT_V6_LETHALITY_NOTES = {
        "T_THROWING_KNIVES:0",
        "T_THROWING_KNIVES:2",
    }

    COHORT_V4_REASONS = {"T_CRUSADE:3": "ambiguous_call"}

    SPECIAL_LITERALS = {
        "T_SLUMBER:2": (
            "20",
            "game/modules/tome/data/talents/psionic/slumber.lua:33-38,72-78,108",
        ),
        "T_SLEEP:3": (
            "20",
            "game/modules/tome/data/talents/psionic/dreaming.lua:34-39,93,97; "
            "game/modules/tome/data/talents/psionic/slumber.lua:108",
        ),
        "T_FRAGMENTATION_SHOT:4": (
            "20",
            "game/modules/tome/data/talents/techniques/archery.lua:"
            "294-301,315-324; game/modules/tome/data/talents/techniques/"
            "marksmanship.lua:134; game/modules/tome/data/talents/techniques/"
            "sniper.lua:166",
        ),
    }

    @staticmethod
    def _slot(slot_id, reason_code="assumed_static"):
        return {
            "slot_id": slot_id,
            "kind": "numeric",
            "status": "sampled",
            "reason_code": reason_code,
            "transform": [],
            "call": None,
            "arg_values": {},
        }

    @classmethod
    def _v4_reason(cls, slot_id):
        return cls.COHORT_V4_REASONS.get(slot_id, "assumed_static")

    def test_all_source_reviewed_targets_are_accounted_for(self):
        self.assertEqual(
            set(wiki.SOURCE_PROVEN_STATIC),
            set(self.LITERALS)
            | set(self.REASONS)
            | set(self.COHORT_V2_LITERALS)
            | set(self.COHORT_V3_LITERALS)
            | set(self.COHORT_V4_LITERALS)
            | set(self.COHORT_V5_LITERALS)
            | set(self.COHORT_V5_II_LITERALS)
            | set(self.COHORT_V6_LITERALS)
            | set(self.SPECIAL_LITERALS),
        )
        self.assertEqual(len(self.LITERALS), 8)
        self.assertEqual(len(self.COHORT_V2_LITERALS), 29)
        self.assertEqual(len(self.COHORT_V3_LITERALS), 40)
        self.assertEqual(len(self.COHORT_V4_LITERALS), 50)
        self.assertEqual(len(self.COHORT_V5_LITERALS), 54)
        self.assertEqual(len(self.COHORT_V5_II_LITERALS), 53)
        self.assertEqual(len(self.COHORT_V6_LITERALS), 6)
        self.assertEqual(len(self.SPECIAL_LITERALS), 3)
        self.assertEqual(len(self.REASONS), 47)
        self.assertFalse(
            set(self.COHORT_V5_II_LITERALS)
            & (
                set(self.LITERALS)
                | set(self.COHORT_V2_LITERALS)
                | set(self.COHORT_V3_LITERALS)
                | set(self.COHORT_V4_LITERALS)
                | set(self.COHORT_V5_LITERALS)
                | set(self.SPECIAL_LITERALS)
            )
        )

    def test_source_proven_constant_emits_literal(self):
        for slot_id, (text, source) in self.LITERALS.items():
            talent_id = slot_id.split(":", 1)[0]
            rendered = wiki.render_slot(talent_id, self._slot(slot_id))
            self.assertEqual(rendered["status"], "literal", slot_id)
            self.assertEqual(
                rendered["literal"],
                {"text": text, "source": source},
                slot_id,
            )

    def test_cohort_v2_static_literal_emits_exact_text_and_source(self):
        for slot_id, (text, source) in self.COHORT_V2_LITERALS.items():
            talent_id = slot_id.split(":", 1)[0]
            rendered = wiki.render_slot(talent_id, self._slot(slot_id))
            self.assertEqual(rendered["status"], "literal", slot_id)
            self.assertEqual(
                rendered["literal"],
                {"text": text, "source": source},
                slot_id,
            )

    def test_cohort_v2_static_literal_foreign_reason_fails_closed(self):
        for slot_id in self.COHORT_V2_LITERALS:
            talent_id = slot_id.split(":", 1)[0]
            rendered = wiki.render_slot(
                talent_id,
                self._slot(slot_id, reason_code="conditional_value"),
            )
            self.assertEqual(rendered["status"], "no_annotation", slot_id)
            self.assertEqual(rendered["reason"], "conditional_value", slot_id)
            self.assertIsNone(rendered.get("literal"), slot_id)

    def test_cohort_v2_static_literal_requires_exact_slot_id(self):
        rendered = wiki.render_slot(
            "T_ANARCHIC_WALK",
            self._slot("T_ANARCHIC_WALK:1"),
        )
        self.assertEqual(rendered["status"], "no_annotation")
        self.assertEqual(rendered["reason"], "assumed_static")
        self.assertIsNone(rendered.get("literal"))

    def test_cohort_v3_static_literal_emits_exact_text_and_source(self):
        for slot_id, (text, source) in self.COHORT_V3_LITERALS.items():
            talent_id = slot_id.split(":", 1)[0]
            rendered = wiki.render_slot(talent_id, self._slot(slot_id))
            self.assertEqual(rendered["status"], "literal", slot_id)
            self.assertEqual(
                rendered["literal"],
                {"text": text, "source": source},
                slot_id,
            )

    def test_cohort_v3_static_literal_foreign_reason_fails_closed(self):
        for slot_id in self.COHORT_V3_LITERALS:
            talent_id = slot_id.split(":", 1)[0]
            rendered = wiki.render_slot(
                talent_id,
                self._slot(slot_id, reason_code="conditional_value"),
            )
            self.assertEqual(rendered["status"], "no_annotation", slot_id)
            self.assertEqual(rendered["reason"], "conditional_value", slot_id)
            self.assertIsNone(rendered.get("literal"), slot_id)

    def test_cohort_v3_static_literal_does_not_override_existing_ok(self):
        for slot_id in self.COHORT_V3_LITERALS:
            talent_id = slot_id.split(":", 1)[0]
            rendered = wiki.render_slot(
                talent_id, self._slot(slot_id, reason_code="ok")
            )
            self.assertEqual(rendered["status"], "no_annotation", slot_id)
            self.assertEqual(rendered["reason"], "ok", slot_id)
            self.assertIsNone(rendered.get("literal"), slot_id)

    def test_cohort_v3_static_literal_requires_exact_slot_id(self):
        for slot_id in self.COHORT_V3_LITERALS:
            talent_id = slot_id.split(":", 1)[0]
            altered = slot_id.rsplit(":", 1)[0] + ":99"
            rendered = wiki.render_slot(talent_id, self._slot(altered))
            self.assertEqual(rendered["status"], "no_annotation", slot_id)
            self.assertEqual(rendered["reason"], "assumed_static", slot_id)
            self.assertIsNone(rendered.get("literal"), slot_id)

    def test_cohort_v4_static_literal_emits_exact_text_and_source(self):
        for slot_id, (text, source) in self.COHORT_V4_LITERALS.items():
            talent_id = slot_id.split(":", 1)[0]
            rendered = wiki.render_slot(
                talent_id,
                self._slot(slot_id, reason_code=self._v4_reason(slot_id)),
            )
            self.assertEqual(rendered["status"], "literal", slot_id)
            self.assertEqual(
                rendered["literal"],
                {"text": text, "source": source},
                slot_id,
            )

    def test_cohort_v4_static_literal_foreign_reason_fails_closed(self):
        for slot_id in self.COHORT_V4_LITERALS:
            talent_id = slot_id.split(":", 1)[0]
            foreign = (
                "assumed_static"
                if slot_id in self.COHORT_V4_REASONS
                else "conditional_value"
            )
            rendered = wiki.render_slot(
                talent_id,
                self._slot(slot_id, reason_code=foreign),
            )
            self.assertEqual(rendered["status"], "no_annotation", slot_id)
            self.assertEqual(rendered["reason"], foreign, slot_id)
            self.assertIsNone(rendered.get("literal"), slot_id)

    def test_cohort_v4_static_literal_does_not_override_existing_ok(self):
        for slot_id in self.COHORT_V4_LITERALS:
            talent_id = slot_id.split(":", 1)[0]
            rendered = wiki.render_slot(
                talent_id, self._slot(slot_id, reason_code="ok")
            )
            self.assertEqual(rendered["status"], "no_annotation", slot_id)
            self.assertEqual(rendered["reason"], "ok", slot_id)
            self.assertIsNone(rendered.get("literal"), slot_id)

    def test_cohort_v4_static_literal_requires_exact_slot_id(self):
        for slot_id in self.COHORT_V4_LITERALS:
            talent_id = slot_id.split(":", 1)[0]
            reason = self._v4_reason(slot_id)
            altered = slot_id.rsplit(":", 1)[0] + ":99"
            rendered = wiki.render_slot(
                talent_id, self._slot(altered, reason_code=reason)
            )
            self.assertEqual(rendered["status"], "no_annotation", slot_id)
            self.assertEqual(rendered["reason"], reason, slot_id)
            self.assertIsNone(rendered.get("literal"), slot_id)

    @classmethod
    def _v5_slot(cls, slot_id, reason_code=None):
        if slot_id in cls.COHORT_V5_UNSUPPORTED and reason_code is None:
            return {
                "slot_id": slot_id,
                "kind": "numeric",
                "status": "correlated",
                "call": {
                    "fn": "getTalentMastery",
                    "kind": "observation",
                    "ordinal": 6,
                },
                "transform": ["identity"],
                "arg_values": {},
            }
        return cls._slot(
            slot_id,
            reason_code="assumed_static" if reason_code is None else reason_code,
        )

    def test_cohort_v5_static_literal_emits_exact_text_and_source(self):
        for slot_id, (text, source) in self.COHORT_V5_LITERALS.items():
            talent_id = slot_id.split(":", 1)[0]
            rendered = wiki.render_slot(talent_id, self._v5_slot(slot_id))
            self.assertEqual(rendered["status"], "literal", slot_id)
            self.assertEqual(
                rendered["literal"],
                {"text": text, "source": source},
                slot_id,
            )

    def test_cohort_v5_static_literal_foreign_reason_fails_closed(self):
        for slot_id in self.COHORT_V5_LITERALS:
            talent_id = slot_id.split(":", 1)[0]
            foreign = (
                "assumed_static"
                if slot_id in self.COHORT_V5_UNSUPPORTED
                else "conditional_value"
            )
            rendered = wiki.render_slot(
                talent_id,
                self._slot(slot_id, reason_code=foreign),
            )
            self.assertEqual(rendered["status"], "no_annotation", slot_id)
            self.assertEqual(rendered["reason"], foreign, slot_id)
            self.assertIsNone(rendered.get("literal"), slot_id)

    def test_cohort_v5_static_literal_does_not_override_existing_ok(self):
        for slot_id in self.COHORT_V5_LITERALS:
            talent_id = slot_id.split(":", 1)[0]
            rendered = wiki.render_slot(
                talent_id, self._slot(slot_id, reason_code="ok")
            )
            self.assertEqual(rendered["status"], "no_annotation", slot_id)
            self.assertEqual(rendered["reason"], "ok", slot_id)
            self.assertIsNone(rendered.get("literal"), slot_id)

    def test_cohort_v5_static_literal_requires_exact_slot_id(self):
        for slot_id in self.COHORT_V5_LITERALS:
            talent_id = slot_id.split(":", 1)[0]
            altered = slot_id.rsplit(":", 1)[0] + ":99"
            reason = (
                "unsupported"
                if slot_id in self.COHORT_V5_UNSUPPORTED
                else "assumed_static"
            )
            rendered = wiki.render_slot(
                talent_id, self._slot(altered, reason_code=reason)
            )
            self.assertEqual(rendered["status"], "no_annotation", slot_id)
            self.assertEqual(rendered["reason"], reason, slot_id)
            self.assertIsNone(rendered.get("literal"), slot_id)

    def test_cohort_v5_unsupported_correlated_rows_require_exact_call(self):
        for slot_id in self.COHORT_V5_UNSUPPORTED:
            talent_id = slot_id.split(":", 1)[0]
            rendered = wiki.render_slot(
                talent_id, self._v5_slot(slot_id)
            )
            text, source = self.COHORT_V5_LITERALS[slot_id]
            self.assertEqual(rendered["status"], "literal", slot_id)
            self.assertEqual(
                rendered["literal"], {"text": text, "source": source}, slot_id
            )
            for call in (
                {"fn": "getTalentMastery", "kind": "primitive", "ordinal": 6},
                {"fn": "getTalentRadius", "kind": "observation", "ordinal": 6},
            ):
                with self.subTest(slot=slot_id, call=call):
                    slot = {
                        "slot_id": slot_id,
                        "kind": "numeric",
                        "status": "correlated",
                        "call": call,
                        "transform": ["identity"],
                        "arg_values": {},
                    }
                    foreign = wiki.render_slot(talent_id, slot)
                    self.assertNotEqual(foreign["status"], "literal", slot_id)
                    self.assertIsNone(foreign.get("literal"), slot_id)

    @classmethod
    def _v5_ii_slot(cls, slot_id):
        if slot_id in cls.COHORT_V5_II_UNSUPPORTED:
            return {
                "slot_id": slot_id,
                "kind": "numeric",
                "status": "correlated",
                "call": {
                    "fn": "getTalentMastery",
                    "kind": "observation",
                    "ordinal": 6,
                },
                "transform": ["identity"],
                "arg_values": {},
            }
        if slot_id in cls.COHORT_V5_II_UNVERIFIED:
            return {
                "slot_id": slot_id,
                "kind": "numeric",
                "status": "correlated",
                "call": {
                    "fn": "combatScale",
                    "kind": "primitive",
                    "ordinal": 2,
                },
                "call_args": [1, -0.5, 1, 2.5, 10, 0.25],
                "call_args_stable": True,
                "transform": ["mul100"],
                "arg_values": {},
            }
        return cls._slot(slot_id, reason_code="assumed_static")

    def test_cohort_v5_ii_static_literal_emits_exact_text_source_and_notes(self):
        for slot_id, (text, source) in self.COHORT_V5_II_LITERALS.items():
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(talent_id, self._v5_ii_slot(slot_id))
                self.assertEqual(rendered["status"], "literal", slot_id)
                self.assertEqual(
                    rendered["literal"],
                    {"text": text, "source": source},
                    slot_id,
                )
                self.assertIsNone(rendered.get("fragment"), slot_id)
                self.assertIsNone(rendered.get("template"), slot_id)
                self.assertIsNone(rendered.get("args"), slot_id)
                self.assertIsNone(rendered.get("reason"), slot_id)
                if slot_id in self.COHORT_V5_II_NOTES:
                    notes = rendered["notes"]
                    self.assertEqual(len(notes), 1, slot_id)
                    note = notes[0]
                    self.assertEqual(note["kind"], "state_dependent", slot_id)
                    self.assertEqual(note["source"], "source_reviewed", slot_id)
                    self.assertEqual(note["source_ref"], source, slot_id)
                    for fragment in self.COHORT_V5_II_NOTES[slot_id]:
                        self.assertIn(fragment, note["text"], slot_id)
                    self.assertNotIn(
                        note["text"], rendered["literal"]["text"], slot_id
                    )
                    self.assertNotIn("{{", rendered["literal"]["text"], slot_id)
                else:
                    self.assertEqual(rendered["notes"], [], slot_id)

    def test_cohort_v5_ii_foreign_reason_and_ok_fail_closed(self):
        for slot_id in self.COHORT_V5_II_LITERALS:
            talent_id = slot_id.split(":", 1)[0]
            foreign = (
                "assumed_static"
                if slot_id
                in (self.COHORT_V5_II_UNSUPPORTED | self.COHORT_V5_II_UNVERIFIED)
                else "conditional_value"
            )
            for reason in (foreign, "ok"):
                with self.subTest(slot=slot_id, reason=reason):
                    rendered = wiki.render_slot(
                        talent_id, self._slot(slot_id, reason)
                    )
                    self.assertEqual(rendered["status"], "no_annotation", slot_id)
                    self.assertEqual(rendered["reason"], reason, slot_id)
                    self.assertIsNone(rendered.get("literal"), slot_id)
                    self.assertIsNone(rendered.get("source"), slot_id)
                    self.assertEqual(rendered["notes"], [], slot_id)

    def test_cohort_v5_ii_requires_exact_slot_id(self):
        for slot_id in self.COHORT_V5_II_LITERALS:
            talent_id = slot_id.split(":", 1)[0]
            altered = slot_id.rsplit(":", 1)[0] + ":99"
            slot = dict(self._v5_ii_slot(slot_id))
            slot["slot_id"] = altered
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(talent_id, slot)
                self.assertNotEqual(rendered["status"], "literal", slot_id)
                self.assertIsNone(rendered.get("literal"), slot_id)
                self.assertIsNone(rendered.get("source"), slot_id)

    def test_cohort_v5_ii_unsupported_correlated_requires_exact_call(self):
        slot_id = "T_SHIVGOROTH_FORM:3"
        text, source = self.COHORT_V5_II_LITERALS[slot_id]
        rendered = wiki.render_slot(
            "T_SHIVGOROTH_FORM", self._v5_ii_slot(slot_id)
        )
        self.assertEqual(rendered["status"], "literal")
        self.assertEqual(
            rendered["literal"], {"text": text, "source": source}
        )
        for call in (
            {"fn": "getTalentMastery", "kind": "primitive", "ordinal": 6},
            {"fn": "getTalentRadius", "kind": "observation", "ordinal": 6},
            {"fn": "combatScale", "kind": "primitive", "ordinal": 6},
        ):
            with self.subTest(call=call):
                slot = {
                    "slot_id": slot_id,
                    "kind": "numeric",
                    "status": "correlated",
                    "call": call,
                    "transform": ["identity"],
                    "arg_values": {},
                }
                foreign = wiki.render_slot("T_SHIVGOROTH_FORM", slot)
                self.assertNotEqual(foreign["status"], "literal", slot_id)
                self.assertIsNone(foreign.get("literal"), slot_id)

    def test_cohort_v5_ii_unverified_x_requires_exact_combat_scale_shape(self):
        slot_id = "T_SKIRMISHER_THROAT_SMASHER:1"
        text, source = self.COHORT_V5_II_LITERALS[slot_id]
        for stable in (True, False):
            with self.subTest(stable=stable):
                slot = {
                    "slot_id": slot_id,
                    "kind": "numeric",
                    "status": "correlated",
                    "call": {
                        "fn": "combatScale",
                        "kind": "primitive",
                        "ordinal": 2,
                    },
                    "call_args": [1, -0.5, 1, 2.5, 10, 0.25],
                    "call_args_stable": stable,
                    "transform": ["mul100"],
                    "arg_values": {},
                }
                rendered = wiki.render_slot(
                    "T_SKIRMISHER_THROAT_SMASHER", slot
                )
                self.assertEqual(rendered["status"], "literal", slot_id)
                self.assertEqual(
                    rendered["literal"], {"text": text, "source": source}
                )
        sampled = wiki.render_slot(
            "T_SKIRMISHER_THROAT_SMASHER",
            self._slot(slot_id, "unverified_x"),
        )
        self.assertEqual(sampled["status"], "literal")
        self.assertEqual(
            sampled["literal"], {"text": text, "source": source}
        )
        for call in (
            {"fn": "combatLimit", "kind": "primitive", "ordinal": 2},
            {"fn": "combatScale", "kind": "observation", "ordinal": 2},
        ):
            with self.subTest(call=call):
                slot = {
                    "slot_id": slot_id,
                    "kind": "numeric",
                    "status": "correlated",
                    "call": call,
                    "call_args": [1, -0.5, 1, 2.5, 10, 0.25],
                    "call_args_stable": True,
                    "transform": ["mul100"],
                    "arg_values": {},
                }
                foreign = wiki.render_slot(
                    "T_SKIRMISHER_THROAT_SMASHER", slot
                )
                self.assertNotEqual(foreign["status"], "literal", slot_id)
                self.assertIsNone(foreign.get("literal"), slot_id)

    def test_cohort_v5_ii_verified_truncation_tokens(self):
        throat = wiki.render_slot(
            "T_SKIRMISHER_THROAT_SMASHER",
            self._v5_ii_slot("T_SKIRMISHER_THROAT_SMASHER:1"),
        )
        self.assertEqual(throat["literal"]["text"], "-49")
        self.assertNotEqual(throat["literal"]["text"], "-50")
        self.assertNotIn("<x>", throat["literal"]["text"])
        eternal = wiki.render_slot(
            "T_SKIRMISHER_THE_ETERNAL_WARRIOR",
            self._v5_ii_slot("T_SKIRMISHER_THE_ETERNAL_WARRIOR:4"),
        )
        self.assertEqual(eternal["literal"]["text"], "19")
        self.assertNotEqual(eternal["literal"]["text"], "20")
        self.assertNotIn("<x>", eternal["literal"]["text"])

    def test_cohort_v5_ii_base_notes_stay_out_of_desc_through_export_and_pagegen(
        self,
    ):
        for slot_id in self.COHORT_V5_II_NOTES:
            talent_id = slot_id.split(":", 1)[0]
            text, source = self.COHORT_V5_II_LITERALS[slot_id]
            with self.subTest(slot=slot_id):
                row = {
                    "talent_id": talent_id,
                    "name": talent_id,
                    "formats": {
                        "baseline": [
                            {
                                "ordinal": 1,
                                "format": "Value is %d%%.",
                                "args": [20.0],
                                "spans": [{"token": "20"}],
                            }
                        ]
                    },
                    "texts": {"baseline": {"record": "Value is 20%."}},
                    "slots": [
                        {
                            "slot_id": slot_id,
                            "kind": "numeric",
                            "status": "sampled",
                            "reason_code": "assumed_static",
                            "format_ordinal": 1,
                            "arg_index": 1,
                            "arg_values": {"baseline": 20.0},
                            "call": None,
                            "transform": [],
                        }
                    ],
                }
                payload = export.build_export([row], [talent_id])
                talent = payload["talents"][talent_id]
                self.assertEqual(
                    talent["description"], f"Value is #slot{{{slot_id}}}%."
                )
                rendered_slot = payload["slots"][slot_id]
                self.assertEqual(rendered_slot["status"], "literal")
                self.assertEqual(
                    rendered_slot["literal"], {"text": text, "source": source}
                )
                self.assertEqual(len(rendered_slot["notes"]), 1)
                page = pagegen.assemble_page(talent, payload["slots"])
                self.assertEqual(page["desc"], "Value is 20%.")
                self.assertEqual(page["notes"], rendered_slot["notes"])
                note = rendered_slot["notes"][0]
                self.assertNotIn(note["text"], page["desc"])
                self.assertNotIn(note["source_ref"], page["desc"])
                for fragment in self.COHORT_V5_II_NOTES[slot_id]:
                    self.assertIn(fragment, note["text"])

    def test_cohort_v6_static_literal_emits_text_source_and_notes(self):
        for slot_id, (text, source) in self.COHORT_V6_LITERALS.items():
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id,
                    self._slot(slot_id, reason_code="assumed_static"),
                )
                self.assertEqual(rendered["status"], "literal", slot_id)
                self.assertEqual(
                    rendered["literal"],
                    {"text": text, "source": source},
                    slot_id,
                )
                self.assertIsNone(rendered["fragment"], slot_id)
                self.assertIsNone(rendered["template"], slot_id)
                self.assertIsNone(rendered["args"], slot_id)
                self.assertIsNone(rendered["reason"], slot_id)
                self.assertNotIn("{{", text, slot_id)
                self.assertNotIn("}}", text, slot_id)
                self.assertNotIn("<x>", text, slot_id)
                self.assertNotIn("#slot{", text, slot_id)
                if slot_id in self.COHORT_V6_LETHALITY_NOTES:
                    notes = rendered["notes"]
                    self.assertEqual(len(notes), 1, slot_id)
                    note = notes[0]
                    self.assertEqual(note["kind"], "state_dependent", slot_id)
                    self.assertEqual(note["source"], "source_reviewed", slot_id)
                    self.assertEqual(note["source_ref"], source, slot_id)
                    self.assertIn("T_LETHALITY", note["text"], slot_id)
                    self.assertIn("Str", note["text"], slot_id)
                    self.assertIn("Cun", note["text"], slot_id)
                    self.assertIn(
                        "without changing the numeric weights",
                        note["text"],
                        slot_id,
                    )
                    self.assertNotIn(
                        note["text"], rendered["literal"]["text"], slot_id
                    )
                else:
                    self.assertEqual(rendered["notes"], [], slot_id)

    def test_cohort_v6_static_literal_foreign_reason_and_ok_fail_closed(self):
        for slot_id in self.COHORT_V6_LITERALS:
            talent_id = slot_id.split(":", 1)[0]
            for reason in ("conditional_value", "expression_unverified", "ok"):
                with self.subTest(slot=slot_id, reason=reason):
                    rendered = wiki.render_slot(
                        talent_id, self._slot(slot_id, reason_code=reason)
                    )
                    self.assertEqual(rendered["status"], "no_annotation", slot_id)
                    self.assertEqual(rendered["reason"], reason, slot_id)
                    self.assertIsNone(rendered.get("literal"), slot_id)
                    self.assertIsNone(rendered.get("source"), slot_id)
                    self.assertEqual(rendered["notes"], [], slot_id)

    def test_cohort_v6_static_literal_requires_exact_slot_id(self):
        for slot_id in self.COHORT_V6_LITERALS:
            talent_id = slot_id.split(":", 1)[0]
            altered = slot_id.rsplit(":", 1)[0] + ":99"
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id,
                    self._slot(altered, reason_code="assumed_static"),
                )
                self.assertEqual(rendered["status"], "no_annotation", slot_id)
                self.assertEqual(rendered["reason"], "assumed_static", slot_id)
                self.assertIsNone(rendered.get("literal"), slot_id)
                self.assertIsNone(rendered.get("source"), slot_id)
                self.assertEqual(rendered["notes"], [], slot_id)

    def test_cohort_v6_throwing_knives_nested_stat_placeholders_round_trip(
        self,
    ):
        nested = "70% Dex, 50% Str"
        row = {
            "talent_id": "T_THROWING_KNIVES",
            "name": "Throwing Knives",
            "formats": {
                "baseline": [
                    {
                        "ordinal": 1,
                        "format": "%d%% %s",
                        "args": ["70", False],
                        "spans": [
                            {"arg_index": 1, "token": "70"},
                            {"arg_index": 2, "token": "Dex"},
                        ],
                    },
                    {
                        "ordinal": 2,
                        "format": "%d%% %s",
                        "args": ["50", False],
                        "spans": [
                            {"arg_index": 1, "token": "50"},
                            {"arg_index": 2, "token": "Str"},
                        ],
                    },
                    {
                        "ordinal": 4,
                        "format": "Uses Stats: %s",
                        "args": [nested],
                        "spans": [{"arg_index": 1, "token": nested}],
                    },
                ]
            },
            "texts": {
                "baseline": {"record": "Uses Stats: 70% Dex, 50% Str"}
            },
            "slots": [
                {
                    "slot_id": "T_THROWING_KNIVES:0",
                    "kind": "numeric",
                    "status": "sampled",
                    "reason_code": "assumed_static",
                    "format_ordinal": 1,
                    "arg_index": 1,
                    "arg_values": {"baseline": 70},
                    "call": None,
                    "transform": [],
                },
                {
                    "slot_id": "T_THROWING_KNIVES:2",
                    "kind": "numeric",
                    "status": "sampled",
                    "reason_code": "assumed_static",
                    "format_ordinal": 2,
                    "arg_index": 1,
                    "arg_values": {"baseline": 50},
                    "call": None,
                    "transform": [],
                },
            ],
        }
        payload = export.build_export([row], ["T_THROWING_KNIVES"])
        talent = payload["talents"]["T_THROWING_KNIVES"]
        self.assertEqual(talent["layout"], "token_order")
        self.assertEqual(talent["placeholders"], 2)
        self.assertEqual(
            talent["description"],
            "Uses Stats: #slot{T_THROWING_KNIVES:0}% Dex, "
            "#slot{T_THROWING_KNIVES:2}% Str",
        )
        for slot_id in ("T_THROWING_KNIVES:0", "T_THROWING_KNIVES:2"):
            text, source = self.COHORT_V6_LITERALS[slot_id]
            rendered_slot = payload["slots"][slot_id]
            self.assertEqual(rendered_slot["status"], "literal", slot_id)
            self.assertEqual(
                rendered_slot["literal"], {"text": text, "source": source}
            )
            self.assertEqual(len(rendered_slot["notes"]), 1, slot_id)
            self.assertNotIn(
                rendered_slot["notes"][0]["text"],
                talent["description"],
                slot_id,
            )
        page = pagegen.assemble_page(talent, payload["slots"])
        self.assertEqual(page["desc"], "Uses Stats: 70% Dex, 50% Str")
        self.assertEqual(len(page["notes"]), 2)
        for note in page["notes"]:
            self.assertIn("T_LETHALITY", note["text"])
            self.assertNotIn(note["text"], page["desc"])
            self.assertNotIn(note["source_ref"], page["desc"])

    def test_prior_rows_are_unchanged_by_cohort_v6(self):
        scatter = wiki.render_slot(
            "T_SCATTER_SHOT",
            self._slot("T_SCATTER_SHOT:3", reason_code="assumed_static"),
        )
        self.assertEqual(scatter["status"], "literal")
        self.assertEqual(scatter["literal"]["text"], "20")
        self.assertEqual(scatter["notes"][0]["kind"], "state_dependent")
        self.assertIn("T_AIM", scatter["notes"][0]["text"])
        nightmare = wiki.render_slot(
            "T_NIGHTMARE",
            self._slot("T_NIGHTMARE:4", reason_code="assumed_static"),
        )
        self.assertEqual(nightmare["status"], "literal")
        self.assertEqual(nightmare["literal"]["text"], "20")
        self.assertEqual(nightmare["notes"][0]["kind"], "state_dependent")
        self.assertIn("T_SANDMAN", nightmare["notes"][0]["text"])
        for slot_id in (
            "T_GLYPHS:3",
            "T_GLYPHS:5",
            "T_GLYPHS:8",
            "T_GLYPHS:9",
        ):
            sibling = wiki.render_slot(
                "T_GLYPHS",
                self._slot(slot_id, reason_code="assumed_static"),
            )
            self.assertEqual(sibling["status"], "variable", slot_id)
            self.assertIsNone(sibling.get("literal"), slot_id)
            self.assertIsNone(sibling["reason"], slot_id)
            self.assertEqual(len(sibling["notes"]), 1, slot_id)
        self.assertNotIn("T_GLYPHS:10", wiki.SOURCE_PROVEN_STATIC)

    def test_prior_static_literals_are_unchanged_by_cohort_v5_ii(self):
        for slot_id, (text, source) in {
            **self.LITERALS,
            **self.COHORT_V2_LITERALS,
            **self.COHORT_V3_LITERALS,
            **self.COHORT_V4_LITERALS,
            **self.COHORT_V5_LITERALS,
            **self.SPECIAL_LITERALS,
        }.items():
            talent_id = slot_id.split(":", 1)[0]
            if slot_id in self.COHORT_V5_LITERALS:
                slot = self._v5_slot(slot_id)
            else:
                reason = self.COHORT_V4_REASONS.get(
                    slot_id, "assumed_static"
                )
                slot = self._slot(slot_id, reason_code=reason)
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(talent_id, slot)
                self.assertEqual(rendered["status"], "literal", slot_id)
                self.assertEqual(
                    rendered["literal"],
                    {"text": text, "source": source},
                    slot_id,
                )

    def test_prior_static_literals_are_unchanged_by_cohort_v5(self):
        for slot_id, (text, source) in {
            **self.LITERALS,
            **self.COHORT_V2_LITERALS,
            **self.COHORT_V3_LITERALS,
            **self.COHORT_V4_LITERALS,
            **self.SPECIAL_LITERALS,
        }.items():
            talent_id = slot_id.split(":", 1)[0]
            reason = (
                self.COHORT_V4_REASONS[slot_id]
                if slot_id in self.COHORT_V4_REASONS
                else "assumed_static"
            )
            rendered = wiki.render_slot(
                talent_id, self._slot(slot_id, reason_code=reason)
            )
            self.assertEqual(rendered["status"], "literal", slot_id)
            self.assertEqual(
                rendered["literal"],
                {"text": text, "source": source},
                slot_id,
            )

    def test_cohort_v4_crusade_accepts_stale_ambiguous_call_reason(self):
        rendered = wiki.render_slot(
            "T_CRUSADE", self._slot("T_CRUSADE:3", "ambiguous_call")
        )
        self.assertEqual(rendered["status"], "literal")
        self.assertEqual(
            rendered["literal"],
            {
                "text": "1",
                "source": (
                    "game/modules/tome/data/talents/celestial/"
                    "guardian.lua:198,223-227"
                ),
            },
        )

    def test_polarization_latent_attrs_emit_static_zero(self):
        for slot_id in ("T_POLARIZATION:0", "T_POLARIZATION:1"):
            rendered = wiki.render_slot(
                "T_POLARIZATION", self._slot(slot_id, "assumed_static")
            )
            self.assertEqual(rendered["status"], "literal", slot_id)
            self.assertEqual(rendered["literal"]["text"], "0", slot_id)
            source = rendered["literal"]["source"]
            self.assertIn("energies.lua:122-125", source, slot_id)
            self.assertIn("Actor.lua:577-586", source, slot_id)
            self.assertEqual(
                wiki.SOURCE_PROVEN_STATIC[slot_id].get(
                    "from_reason", "assumed_static"
                ),
                "assumed_static",
                slot_id,
            )

    def test_prior_static_literals_are_unchanged_by_cohort_v4(self):
        for slot_id, (text, source) in {
            **self.LITERALS,
            **self.COHORT_V2_LITERALS,
            **self.COHORT_V3_LITERALS,
            **self.SPECIAL_LITERALS,
        }.items():
            talent_id = slot_id.split(":", 1)[0]
            rendered = wiki.render_slot(talent_id, self._slot(slot_id))
            self.assertEqual(rendered["status"], "literal", slot_id)
            self.assertEqual(
                rendered["literal"],
                {"text": text, "source": source},
                slot_id,
            )

    def test_prior_static_literals_are_unchanged_by_cohort_v3(self):
        for slot_id, (text, source) in {
            **self.LITERALS,
            **self.COHORT_V2_LITERALS,
        }.items():
            talent_id = slot_id.split(":", 1)[0]
            rendered = wiki.render_slot(talent_id, self._slot(slot_id))
            self.assertEqual(rendered["status"], "literal", slot_id)
            self.assertEqual(
                rendered["literal"],
                {"text": text, "source": source},
                slot_id,
            )

    def test_dynamic_slot_keeps_precise_reason(self):
        for slot_id, reason in self.REASONS.items():
            talent_id = slot_id.split(":", 1)[0]
            rendered = wiki.render_slot(talent_id, self._slot(slot_id))
            if slot_id in wiki.SOURCE_REVIEWED_VARIABLE:
                # F2d emits the reviewed equipment/state rows as variable text;
                # their precise reason and citation move to the slot note.
                self.assertEqual(rendered["status"], "variable", slot_id)
                self.assertIsNone(rendered["reason"], slot_id)
                self.assertEqual(rendered["notes"][0]["kind"], reason, slot_id)
                self.assertTrue(rendered["notes"][0]["source_ref"], slot_id)
                continue
            self.assertEqual(rendered["status"], "no_annotation", slot_id)
            self.assertEqual(rendered["reason"], reason, slot_id)
            self.assertTrue(rendered["reason_detail"], slot_id)

    def test_literal_text_has_no_template_markup(self):
        for slot_id, review in wiki.SOURCE_PROVEN_STATIC.items():
            literal = review.get("literal")
            if literal is None:
                continue
            text = literal["text"]
            self.assertNotIn("{{", text, slot_id)
            self.assertNotIn("}}", text, slot_id)
            self.assertNotIn("<x>", text, slot_id)
            self.assertNotIn("#slot{", text, slot_id)

    def test_literal_renders_through_pagegen_with_display_text(self):
        slot_id = "T_RESOLVE:1"
        rendered = wiki.render_slot(
            "T_RESOLVE",
            self._slot(slot_id, reason_code="assumed_static"),
        )
        talent = {
            "talent_id": "T_RESOLVE",
            "description": "Your stamina increases by #slot{T_RESOLVE:1}.",
        }
        self.assertEqual(
            pagegen.render_description(talent, {slot_id: rendered}),
            "Your stamina increases by 1.00.",
        )

    def test_export_emits_the_literal_record(self):
        slot = {
            "slot_id": "T_RESOLVE:1",
            "kind": "numeric",
            "status": "sampled",
            "reason_code": "assumed_static",
            "format_ordinal": 1,
            "arg_index": 1,
            "arg_values": {"baseline": 1.0},
            "call": None,
            "transform": [],
        }
        row = {
            "talent_id": "T_RESOLVE",
            "name": "Resolve",
            "formats": {
                "baseline": [
                    {
                        "ordinal": 1,
                        "format": "Regen %0.2f.",
                        "args": [1.0],
                        "spans": [{"token": "1.00"}],
                    }
                ]
            },
            "texts": {"baseline": {"record": "Regen 1.00."}},
            "slots": [slot],
        }
        payload = export.build_export([row], ["T_RESOLVE"])
        rendered = payload["slots"]["T_RESOLVE:1"]
        self.assertEqual(rendered["status"], "literal")
        self.assertEqual(
            rendered["literal"],
            {
                "text": "1.00",
                "source": "game/modules/tome/data/talents/gifts/antimagic.lua:30",
            },
        )

    def test_export_emits_the_reviewed_variable_target(self):
        slot = {
            "slot_id": "T_BALANCE:2",
            "kind": "numeric",
            "status": "sampled",
            "reason_code": "assumed_static",
            "format_ordinal": 1,
            "arg_index": 1,
            "arg_values": {"baseline": 0.0},
            "call": None,
            "transform": [],
        }
        row = {
            "talent_id": "T_BALANCE",
            "name": "Balance",
            "formats": {
                "baseline": [
                    {
                        "ordinal": 1,
                        "format": "Threshold %d.",
                        "args": [0],
                        "spans": [{"token": "0"}],
                    }
                ]
            },
            "texts": {"baseline": {"record": "Threshold 0."}},
            "slots": [slot],
        }
        payload = export.build_export([row], ["T_BALANCE"])
        rendered = payload["slots"]["T_BALANCE:2"]
        self.assertEqual(rendered["status"], "variable")
        self.assertEqual(
            rendered["variable"]["text"], "the accumulated solipsism threshold"
        )
        self.assertIsNone(rendered["reason"])

    def test_unreviewed_assumed_static_is_unchanged(self):
        rendered = wiki.render_slot("T_X", self._slot("T_X:0"))
        self.assertEqual(rendered["status"], "no_annotation")
        self.assertEqual(rendered["reason"], "assumed_static")

    def test_review_does_not_override_a_different_sampled_reason(self):
        rendered = wiki.render_slot(
            "T_BALANCE",
            self._slot("T_BALANCE:2", reason_code="conditional_value"),
        )
        self.assertEqual(rendered["status"], "no_annotation")
        self.assertEqual(rendered["reason"], "conditional_value")

    def test_existing_static_text_slot_is_unchanged(self):
        contexts = [
            _context("a", [], ["fire"], ["fire"]),
            _context("b", [], ["fire"], ["fire"]),
        ]
        slots = record.classify_slots("T_X", contexts)
        self.assertEqual(slots[0]["kind"], "text")
        self.assertEqual(slots[0]["status"], "static")
        self.assertIsNone(wiki.render_slot("T_X", slots[0]))


class LiteralPlaceholderExportTests(unittest.TestCase):
    """A5c: a literal slot marks its format span in the rebuilt description."""

    @staticmethod
    def _literal_row(record="Regen 1.00.", spans=("1.00",)):
        slot = {
            "slot_id": "T_RESOLVE:1",
            "kind": "numeric",
            "status": "sampled",
            "reason_code": "assumed_static",
            "format_ordinal": 1,
            "arg_index": 1,
            "arg_values": {"baseline": 1.0},
            "call": None,
            "transform": [],
        }
        event = {
            "ordinal": 1,
            "format": "Regen %0.2f.",
            "args": [1.0],
            "spans": [{"token": token} for token in spans],
        }
        return {
            "talent_id": "T_RESOLVE",
            "name": "Resolve",
            "formats": {"baseline": [event]},
            "texts": {"baseline": {"record": record}},
            "slots": [slot],
        }

    def test_literal_gets_placeholder_and_flows_through_pagegen(self):
        payload = export.build_export([self._literal_row()], ["T_RESOLVE"])
        talent = payload["talents"]["T_RESOLVE"]
        self.assertEqual(talent["description"], "Regen #slot{T_RESOLVE:1}.")
        self.assertEqual(talent["placeholders"], 1)
        self.assertEqual(talent["layout"], "verified")
        self.assertEqual(
            pagegen.render_description(talent, payload["slots"]),
            "Regen 1.00.",
        )

    def test_correlated_placeholder_is_unchanged(self):
        row = {
            "talent_id": "T_X",
            "formats": {
                "baseline": [
                    {
                        "ordinal": 1,
                        "format": "Deals %d damage and %d more.",
                        "args": [12, 3],
                    }
                ]
            },
            "slots": [
                {
                    "kind": "numeric",
                    "status": "correlated",
                    "slot_id": "T_X:0",
                    "format_ordinal": 1,
                    "arg_index": 1,
                }
            ],
            "texts": {"baseline": {"record": "Deals 12 damage and 3 more."}},
        }
        without = export.build_description(row, "baseline")
        with_empty_map = export.build_description(row, "baseline", {})
        literal_map = {9: {1: "#slot{T_X:1}"}}
        with_unrelated_map = export.build_description(row, "baseline", literal_map)
        expected = "Deals #slot{T_X:0} damage and 3 more."
        self.assertEqual(without["text"], expected)
        self.assertEqual(with_empty_map["text"], expected)
        self.assertEqual(with_unrelated_map["text"], expected)
        self.assertEqual(without["placeholders"], 1)

    def test_sampled_variable_gets_a_placeholder(self):
        slot = {
            "slot_id": "T_BALANCE:2",
            "kind": "numeric",
            "status": "sampled",
            "reason_code": "assumed_static",
            "format_ordinal": 1,
            "arg_index": 1,
            "arg_values": {"baseline": 0.0},
            "call": None,
            "transform": [],
        }
        row = {
            "talent_id": "T_BALANCE",
            "name": "Balance",
            "formats": {
                "baseline": [
                    {
                        "ordinal": 1,
                        "format": "Threshold %d.",
                        "args": [0],
                        "spans": [{"token": "0"}],
                    }
                ]
            },
            "texts": {"baseline": {"record": "Threshold 0."}},
            "slots": [slot],
        }
        payload = export.build_export([row], ["T_BALANCE"])
        talent = payload["talents"]["T_BALANCE"]
        self.assertEqual(payload["slots"]["T_BALANCE:2"]["status"], "variable")
        self.assertEqual(
            talent["description"], "Threshold #slot{T_BALANCE:2}."
        )
        self.assertEqual(talent["placeholders"], 1)

    def test_literal_with_missing_span_fails_closed(self):
        payload = export.build_export(
            [self._literal_row(record="Regen 1.00 extra.", spans=())],
            ["T_RESOLVE"],
        )
        talent = payload["talents"]["T_RESOLVE"]
        self.assertEqual(talent["layout"], "approx")
        self.assertEqual(talent["placeholders"], 0)
        self.assertNotIn("#slot{", talent["description"])
        with self.assertRaises(pagegen.PageAssemblyError) as caught:
            pagegen.render_description(talent, payload["slots"])
        self.assertEqual(caught.exception.slot_id, "T_RESOLVE:1")
        self.assertIn("no placeholder", caught.exception.reason)

    def test_repeated_literal_export_is_identical(self):
        first = export.build_export([self._literal_row()], ["T_RESOLVE"])
        second = export.build_export([self._literal_row()], ["T_RESOLVE"])
        self.assertEqual(
            json.dumps(first, sort_keys=True),
            json.dumps(second, sort_keys=True),
        )
        self.assertEqual(
            pagegen.page_json(first["talents"]["T_RESOLVE"], first["slots"]),
            pagegen.page_json(second["talents"]["T_RESOLVE"], second["slots"]),
        )


class ResolvedPlaceholderExportTests(unittest.TestCase):
    """A5d: every pagegen-resolved slot marks its format span."""

    TRAP_FORMAT = "Dealt %0.2f damage and %0.2f bleeding.%s"
    TRAP_RECORD = "Dealt 62.79 damage and 62.79 bleeding."

    @classmethod
    def _trap_row(cls):
        event = {
            "ordinal": 1,
            "format": cls.TRAP_FORMAT,
            "args": [62.79, 62.79, ""],
            "spans": [
                {"arg_index": 1, "token": "62.79"},
                {"arg_index": 2, "token": "62.79"},
                {"arg_index": 3, "token": ""},
            ],
        }
        slots = [
            {
                "slot_id": "T_BEAR_TRAP:0",
                "kind": "numeric",
                "status": "sampled",
                "reason_code": "no_transform_fit",
                "format_ordinal": 1,
                "arg_index": 1,
                "call": None,
                "transform": None,
            },
            {
                "slot_id": "T_BEAR_TRAP:1",
                "kind": "numeric",
                "status": "sampled",
                "reason_code": "no_transform_fit",
                "format_ordinal": 1,
                "arg_index": 2,
                "call": None,
                "transform": None,
            },
            {
                "slot_id": "T_BEAR_TRAP:2",
                "kind": "text",
                "status": "static",
                "format_ordinal": 1,
                "arg_index": 3,
            },
        ]
        return {
            "talent_id": "T_BEAR_TRAP",
            "name": "Bear Trap",
            "formats": {"baseline": [event]},
            "texts": {"baseline": {"record": f"<p>{cls.TRAP_RECORD}</p>"}},
            "slots": slots,
        }

    def test_trap_ok_slots_get_placeholders(self):
        payload = export.build_export([self._trap_row()], ["T_BEAR_TRAP"])
        talent = payload["talents"]["T_BEAR_TRAP"]
        self.assertEqual(payload["slots"]["T_BEAR_TRAP:0"]["status"], "ok")
        self.assertEqual(payload["slots"]["T_BEAR_TRAP:1"]["status"], "ok")
        self.assertIn("#slot{T_BEAR_TRAP:0} damage", talent["description"])
        self.assertIn("and #slot{T_BEAR_TRAP:1} bleeding", talent["description"])
        self.assertNotIn("T_BEAR_TRAP:2", talent["description"])
        self.assertEqual(talent["placeholders"], 2)
        self.assertEqual(talent["layout"], "verified")

    def test_bear_trap_assembles_with_trap_fragments(self):
        payload = export.build_export([self._trap_row()], ["T_BEAR_TRAP"])
        talent = payload["talents"]["T_BEAR_TRAP"]
        fragment = payload["slots"]["T_BEAR_TRAP:0"]["fragment"]
        self.assertEqual(fragment, "(20 + {{trap|25|100|Cun}} * 10)")
        assembled = pagegen.render_description(talent, payload["slots"])
        self.assertEqual(
            assembled,
            f"Dealt {fragment} damage and {fragment} bleeding.",
        )
        self.assertNotIn("#slot{", assembled)
        self.assertEqual(assembled.count("{{trap|25|100|Cun}}"), 2)

    @staticmethod
    def _expression_row():
        contexts = {
            context_id: {
                "context_id": context_id,
                "effective_level": (
                    2.0 if context_id == "baseline" else float(context_id.split("-")[1])
                ),
                "raw_level": (
                    2.0 if context_id == "baseline" else float(context_id.split("-")[1])
                ),
                "mastery": 1.0,
                "player": {"stats": {"str": 40}},
                "derived": {},
            }
            for context_id in ("baseline", "effective-1", "effective-3", "effective-5")
        }
        call = {
            "fn": "combatTalentScale",
            "ordinal": 9,
            "args": ["T_X", 1, 1],
            "argc": 3,
            "result": 1.0,
            "caller": {"source": "@1.7.6/data/talents/test.lua", "line": 4},
        }
        values = {
            "baseline": "2",
            "effective-1": "2",
            "effective-3": "2",
            "effective-5": "3",
        }
        slot = {
            "kind": "numeric",
            "status": "sampled",
            "slot_id": "T_X:0",
            "reason_code": "no_transform_fit",
            "arg_index": 1,
            "format_ordinal": 1,
            "format": "%d",
            "values": values,
            "arg_values": {key: int(value) for key, value in values.items()},
            "display": {
                "format_rounding": {key: "none" for key in values},
                "format_rounding_summary": "none",
                "specs": {key: "%d" for key in values},
                "tokens": dict(values),
                "mismatches": {},
            },
            "transform": None,
            "call": None,
        }
        event = {
            "ordinal": 1,
            "format": "Value %d.",
            "args": [2],
            "spans": [{"token": "2"}],
        }
        row = {
            "talent_id": "T_X",
            "name": "X",
            "formats": {"baseline": [event]},
            "texts": {"baseline": {"record": "Value 2."}},
            "calls": {context_id: [call] for context_id in contexts},
            "slots": [slot],
        }
        return contexts, row

    def test_expression_recovery_is_marked_after_verify(self):
        contexts, row = self._expression_row()
        payload = export.build_export([row], ["T_X"], contexts=contexts)
        talent = payload["talents"]["T_X"]
        self.assertEqual(payload["slots"]["T_X:0"]["status"], "ok")
        self.assertEqual(talent["description"], "Value #slot{T_X:0}.")
        self.assertEqual(talent["placeholders"], 1)
        fragment = payload["slots"]["T_X:0"]["fragment"]
        self.assertEqual(
            pagegen.render_description(talent, payload["slots"]),
            f"Value {fragment}.",
        )

    def test_sampled_and_unsupported_statuses_get_no_placeholder(self):
        slot = {"format_ordinal": 1, "arg_index": 1}
        placeholders = export._resolved_placeholders(
            [
                (slot, {"status": "no_annotation", "slot_id": "T_X:0"}),
                (slot, {"status": "unsupported", "slot_id": "T_X:1"}),
            ]
        )
        self.assertEqual(placeholders, {})

        row = {
            "talent_id": "T_BALANCE",
            "name": "Balance",
            "formats": {
                "baseline": [
                    {
                        "ordinal": 1,
                        "format": "Threshold %d.",
                        "args": [0],
                        "spans": [{"token": "0"}],
                    }
                ]
            },
            "texts": {"baseline": {"record": "Threshold 0."}},
            "slots": [
                {
                    "slot_id": "T_BALANCE:2",
                    "kind": "numeric",
                    "status": "sampled",
                    "reason_code": "conditional_value",
                    "format_ordinal": 1,
                    "arg_index": 1,
                    "arg_values": {"baseline": 0.0},
                    "call": None,
                    "transform": [],
                }
            ],
        }
        payload = export.build_export([row], ["T_BALANCE"])
        talent = payload["talents"]["T_BALANCE"]
        self.assertEqual(payload["slots"]["T_BALANCE:2"]["status"], "no_annotation")
        self.assertEqual(talent["description"], "Threshold 0.")
        self.assertEqual(talent["placeholders"], 0)

    def test_literal_and_correlated_spans_are_unchanged(self):
        literal_row = {
            "talent_id": "T_RESOLVE",
            "name": "Resolve",
            "formats": {
                "baseline": [
                    {
                        "ordinal": 1,
                        "format": "Regen %0.2f.",
                        "args": [1.0],
                        "spans": [{"token": "1.00"}],
                    }
                ]
            },
            "texts": {"baseline": {"record": "Regen 1.00."}},
            "slots": [
                {
                    "slot_id": "T_RESOLVE:1",
                    "kind": "numeric",
                    "status": "sampled",
                    "reason_code": "assumed_static",
                    "format_ordinal": 1,
                    "arg_index": 1,
                    "arg_values": {"baseline": 1.0},
                    "call": None,
                    "transform": [],
                }
            ],
        }
        literal = export.build_export([literal_row], ["T_RESOLVE"])["talents"][
            "T_RESOLVE"
        ]
        self.assertEqual(literal["description"], "Regen #slot{T_RESOLVE:1}.")
        self.assertEqual(literal["placeholders"], 1)

        correlated_row = {
            "talent_id": "T_X",
            "name": "X",
            "formats": {
                "baseline": [
                    {
                        "ordinal": 1,
                        "format": "Deals %d damage and %d more.",
                        "args": [12, 3],
                        "spans": [{"token": "12"}, {"token": "3"}],
                    }
                ]
            },
            "texts": {"baseline": {"record": "Deals 12 damage and 3 more."}},
            "slots": [
                {
                    "kind": "numeric",
                    "status": "correlated",
                    "slot_id": "T_X:0",
                    "format_ordinal": 1,
                    "arg_index": 1,
                    "call": {
                        "fn": "combatTalentScale",
                        "ordinal": 1,
                        "kind": "primitive",
                    },
                    "transform": ["identity"],
                    "call_args": ["T_X", 4, 15],
                    "call_args_stable": True,
                }
            ],
        }
        correlated_only = export.build_description(correlated_row, "baseline")
        correlated = export.build_export([correlated_row], ["T_X"])["talents"]["T_X"]
        self.assertEqual(correlated["description"], correlated_only["text"])
        self.assertEqual(correlated["placeholders"], correlated_only["placeholders"])
        self.assertEqual(correlated["description"], "Deals #slot{T_X:0} damage and 3 more.")

    def test_needs_manual_with_x_still_fails_closed(self):
        row = {
            "talent_id": "T_MANUAL",
            "name": "Manual",
            "formats": {
                "baseline": [
                    {
                        "ordinal": 1,
                        "format": "Value %0.2f.",
                        "args": [12.5],
                        "spans": [{"token": "12.50"}],
                    }
                ]
            },
            "texts": {"baseline": {"record": "Value 12.50."}},
            "slots": [
                {
                    "slot_id": "T_MANUAL:0",
                    "kind": "numeric",
                    "status": "correlated",
                    "format_ordinal": 1,
                    "arg_index": 1,
                    "call": {
                        "fn": "combatScale",
                        "ordinal": 1,
                        "kind": "primitive",
                    },
                    "transform": ["identity"],
                    "call_args": [12.5, 5, 0, 40, 35],
                    "call_args_stable": True,
                    "arg_values": {"baseline": 12.5},
                }
            ],
        }
        payload = export.build_export([row], ["T_MANUAL"])
        talent = payload["talents"]["T_MANUAL"]
        self.assertEqual(payload["slots"]["T_MANUAL:0"]["status"], "needs_manual")
        self.assertIn("#slot{T_MANUAL:0}", talent["description"])
        with self.assertRaises(pagegen.PageAssemblyError) as caught:
            pagegen.render_description(talent, payload["slots"])
        self.assertEqual(caught.exception.slot_id, "T_MANUAL:0")
        self.assertIn("<x>", caught.exception.reason)

    def test_repeated_resolved_export_is_identical(self):
        first = export.build_export([self._trap_row()], ["T_BEAR_TRAP"])
        second = export.build_export([self._trap_row()], ["T_BEAR_TRAP"])
        self.assertEqual(
            json.dumps(first, sort_keys=True),
            json.dumps(second, sort_keys=True),
        )
        self.assertEqual(
            pagegen.page_json(first["talents"]["T_BEAR_TRAP"], first["slots"]),
            pagegen.page_json(second["talents"]["T_BEAR_TRAP"], second["slots"]),
        )


class SqrtSourceReviewTests(unittest.TestCase):
    """A4-SQRT: source-read weapon-mastery and Psiblades literals."""

    LITERALS = {
        "T_WEAPONS_MASTERY:0": (
            "100 * sqrt(Talent Level / 5) / 1.5",
            "game/modules/tome/data/talents/techniques/combat-training.lua:184",
        ),
        "T_KNIFE_MASTERY:0": (
            "100 * sqrt(Talent Level / 5) / 1.5",
            "game/modules/tome/data/talents/techniques/combat-training.lua:202",
        ),
        "T_SLING_MASTERY:0": (
            "100 * sqrt(Talent Level / 5) / 1.5",
            "game/modules/tome/data/talents/techniques/sling.lua:27",
        ),
        "T_STAFF_MASTERY:0": (
            "100 * sqrt(Talent Level / 5) / 1.5",
            "game/modules/tome/data/talents/spells/staff-combat.lua:100",
        ),
        "T_UNARMED_MASTERY:0": (
            "100 * sqrt(Talent Level / 5) / 1.5",
            "game/modules/tome/data/talents/techniques/unarmed-training.lua:67",
        ),
        "T_STRENGTH_OF_PURPOSE:0": (
            "100 * sqrt(Talent Level / 5) / 1.5",
            "game/modules/tome/data/talents/chronomancy/guardian.lua:29",
        ),
        "T_STEAMSAW_MASTERY:0": (
            "100 * sqrt(Talent Level / 5) / 1.5",
            "game/addons/tome-orcs/tome-orcs/data/talents/steam/butchery.lua:27",
        ),
        "T_PSIBLADES:0": (
            "1.076 + 0.324 * sqrt(Talent Level)",
            "game/modules/tome/data/talents/gifts/mindstar-mastery.lua:38",
        ),
        "T_PSIBLADES:1": (
            "0.65 + 0.51 * sqrt(Talent Level)",
            "game/modules/tome/data/talents/gifts/mindstar-mastery.lua:39",
        ),
        "T_PSIBLADES:2": (
            "1.076 + 0.324 * sqrt(Talent Level)",
            "game/modules/tome/data/talents/gifts/mindstar-mastery.lua:37",
        ),
        "T_PSIBLADES:3": (
            "100 * sqrt(Talent Level / 5) / 1.5",
            "game/modules/tome/data/talents/gifts/mindstar-mastery.lua:41",
        ),
    }

    @staticmethod
    def _slot(slot_id, reason_code="conditional_value"):
        return {
            "slot_id": slot_id,
            "kind": "numeric",
            "status": "sampled",
            "reason_code": reason_code,
            "transform": [],
            "call": None,
            "arg_values": {},
        }

    @staticmethod
    def _row(talent_id, slot_id, fmt, token, record_text, value=0.0):
        slot = {
            "slot_id": slot_id,
            "kind": "numeric",
            "status": "sampled",
            "reason_code": "conditional_value",
            "format_ordinal": 1,
            "arg_index": 1,
            "arg_values": {"baseline": 0.0},
            "call": None,
            "transform": [],
        }
        return {
            "talent_id": talent_id,
            "name": talent_id,
            "formats": {
                "baseline": [
                    {
                        "ordinal": 1,
                        "format": fmt,
                        "args": [value],
                        "spans": [{"token": token}],
                    }
                ]
            },
            "texts": {"baseline": {"record": record_text}},
            "slots": [slot],
        }

    def test_all_eleven_targets_are_accounted_for(self):
        self.assertEqual(set(wiki.SOURCE_REVIEWED_SQRT), set(self.LITERALS))
        self.assertEqual(len(self.LITERALS), 11)
        self.assertEqual(len(wiki.SOURCE_REVIEWED_SQRT), 11)

    def test_each_target_emits_its_source_formula(self):
        for slot_id, (text, source) in self.LITERALS.items():
            talent_id = slot_id.split(":", 1)[0]
            rendered = wiki.render_slot(talent_id, self._slot(slot_id))
            self.assertEqual(rendered["status"], "literal", slot_id)
            self.assertEqual(
                rendered["literal"], {"text": text, "source": source}, slot_id
            )

    def test_psiblades_has_four_source_forms_not_one(self):
        forms = [self.LITERALS[f"T_PSIBLADES:{index}"][0] for index in range(4)]
        self.assertEqual(len(set(forms)), 3, forms)
        self.assertEqual(forms[0], forms[2])
        self.assertNotEqual(forms[0], forms[1])
        self.assertNotEqual(forms[0], forms[3])
        rendered = [
            wiki.render_slot("T_PSIBLADES", self._slot(f"T_PSIBLADES:{index}"))
            for index in range(4)
        ]
        self.assertEqual([item["literal"]["text"] for item in rendered], forms)

    def test_literal_text_is_plain(self):
        for slot_id, review in wiki.SOURCE_REVIEWED_SQRT.items():
            literal = review.get("literal")
            if literal is None:
                continue
            text = literal["text"]
            self.assertNotIn("{{", text, slot_id)
            self.assertNotIn("}}", text, slot_id)
            self.assertNotIn("<x>", text, slot_id)
            self.assertNotIn("#slot{", text, slot_id)

    def test_unreviewed_conditional_slot_is_unchanged(self):
        # T_SLING_MASTERY:1 was the companion checked here; A4-COND-b reviewed
        # it.  A conditional_value slot with no review route still stays put.
        rendered = wiki.render_slot(
            "T_DAGGER_BLOCK", self._slot("T_DAGGER_BLOCK:0")
        )
        self.assertEqual(rendered["status"], "no_annotation")
        self.assertEqual(rendered["reason"], "conditional_value")

    def test_export_marks_literal_and_pagegen_substitutes_it(self):
        row = self._row(
            "T_WEAPONS_MASTERY",
            "T_WEAPONS_MASTERY:0",
            "Increases weapon damage by %d%%.",
            "42",
            "Increases weapon damage by 42%.",
            value=42.0,
        )
        payload = export.build_export([row], ["T_WEAPONS_MASTERY"])
        talent = payload["talents"]["T_WEAPONS_MASTERY"]
        self.assertEqual(
            talent["description"],
            "Increases weapon damage by #slot{T_WEAPONS_MASTERY:0}%.",
        )
        self.assertEqual(talent["placeholders"], 1)
        self.assertEqual(talent["layout"], "verified")
        self.assertEqual(
            pagegen.render_description(talent, payload["slots"]),
            "Increases weapon damage by 100 * sqrt(Talent Level / 5) / 1.5%.",
        )

    def test_repeated_sqrt_export_is_identical(self):
        row = self._row(
            "T_PSIBLADES",
            "T_PSIBLADES:3",
            "Increases weapon damage by %d%%.",
            "42",
            "Increases weapon damage by 42%.",
            value=42.0,
        )
        first = export.build_export([row], ["T_PSIBLADES"])
        second = export.build_export([row], ["T_PSIBLADES"])
        self.assertEqual(
            json.dumps(first, sort_keys=True),
            json.dumps(second, sort_keys=True),
        )


class ConditionalSourceReviewTests(unittest.TestCase):
    """A4-COND-a: source-read talent-local conditional literals."""

    LITERALS = {
        "T_BALANCE:0": (
            "min(10 + 10 * Talent Level, 100)",
            "game/modules/tome/data/talents/psionic/solipsism.lua:73",
        ),
        "T_BALANCE:1": (
            "min(10 + 10 * Talent Level, 100)",
            "game/modules/tome/data/talents/psionic/solipsism.lua:73",
        ),
        "T_BLENDED_THREADS:0": (
            "ceil(Talent Level)",
            "game/modules/tome/data/talents/chronomancy/threaded-combat.lua:156",
        ),
        "T_BLOOM_HEAL:0": (
            "7 + Willpower * 0.5",
            "game/modules/tome/data/talents/misc/objects.lua:359",
        ),
        "T_BODIES_RESERVE:0": (
            "min(15, ceil(2 * Talent Level) + 1)",
            "game/addons/tome-possessors/data/talents/psionic/body-snatcher.lua:28",
        ),
        "T_COMPACT_STEAM_TANK:0": (
            "floor(5 * Talent Level)",
            "game/addons/tome-orcs/tome-orcs/data/talents/steam/physics.lua:87",
        ),
        "T_DIMENSIONAL_SHIFT:0": (
            "ceil(Talent Level)",
            "game/modules/tome/data/talents/chronomancy/spacetime-weaving.lua:99",
        ),
        "T_DREAM_WALK:0": (
            "max(0, 7 - floor(Talent Level))",
            "game/modules/tome/data/talents/psionic/dreaming.lua:152",
        ),
        "T_GOLEM_PORTAL:0": (
            "min(100, 15 * Raw Talent Level + 25)",
            "game/modules/tome/data/talents/spells/golemancy.lua:485",
        ),
        "T_JINXED_TOUCH:0": (
            "1 (Raw Talent Level 0-1), 2 (Raw Talent Level 2-3), "
            "3 (Raw Talent Level 4+)",
            "game/addons/tome-cults/tome-cults/data/talents/demented/calamity.lua:37-46",
        ),
        "T_JINXED_TOUCH:1": (
            "1 (Raw Talent Level 0-2), 1.5 (Raw Talent Level 3-4), "
            "2 (Raw Talent Level 5+)",
            "game/addons/tome-cults/tome-cults/data/talents/demented/calamity.lua:28-36",
        ),
        "T_MASTER_SUMMONER:0": (
            "min(30, max(5, Raw Talent Level / 15 * 100))",
            "game/modules/tome/data/talents/gifts/summon-advanced.lua:30",
        ),
        "T_MECHARACHNID_CHASSIS:0": (
            "Raw Talent Level * 3",
            "game/addons/tome-orcs/tome-orcs/data/talents/steam/mecharachnid.lua:658",
        ),
        "T_PREORDAIN:0": (
            "min(7, 1 + Talent Level)",
            "game/addons/tome-cults/tome-cults/data/talents/demented/calamity.lua:83",
        ),
        "T_PSIONIC_DUPLICATION:0": (
            "ceil(Talent Level) + 1",
            "game/addons/tome-possessors/data/talents/psionic/body-snatcher.lua:218-222",
        ),
        "T_PSYCHOMETRY:0": (
            "1.1539 * Talent Level",
            "game/modules/tome/data/talents/psionic/mentalism.lua:28",
        ),
        "T_STEP_UP:0": (
            "min(100, 20 * Raw Talent Level)",
            "game/modules/tome/data/talents/techniques/battle-tactics.lua:52",
        ),
        "T_VILE_POISONS:0": (
            "20 * Talent Level",
            "game/modules/tome/data/talents/cunning/poisons.lua:285",
        ),
    }

    SAMPLED = {
        "T_BALANCE:2": "state_dependent",
    }

    PM_RESOLVED = {"T_TIME_STOP:0"}

    @staticmethod
    def _slot(slot_id, reason_code="conditional_value"):
        return {
            "slot_id": slot_id,
            "kind": "numeric",
            "status": "sampled",
            "reason_code": reason_code,
            "transform": [],
            "call": None,
            "arg_values": {},
        }

    @staticmethod
    def _row(talent_id, slot_id, fmt, token, record_text, value=0.0):
        return {
            "talent_id": talent_id,
            "name": talent_id,
            "formats": {
                "baseline": [
                    {
                        "ordinal": 1,
                        "format": fmt,
                        "args": [value],
                        "spans": [{"token": token}],
                    }
                ]
            },
            "texts": {"baseline": {"record": record_text}},
            "slots": [
                {
                    "slot_id": slot_id,
                    "kind": "numeric",
                    "status": "sampled",
                    "reason_code": "conditional_value",
                    "format_ordinal": 1,
                    "arg_index": 1,
                    "arg_values": {"baseline": 0.0},
                    "call": None,
                    "transform": [],
                }
            ],
        }

    def test_all_twenty_targets_are_accounted_for(self):
        mapped = wiki.SOURCE_REVIEWED_CONDITIONAL
        literal_ids = {
            slot_id
            for slot_id, review in mapped.items()
            if "literal" in review
        }
        # A4-COND-b appends four literals and one sampled reason; F2c-2 adds
        # T_FEED:0 and the reason-guarded T_UNARMED_MASTERY:1.
        self.assertEqual(len(mapped), 24)
        self.assertTrue(set(self.LITERALS) <= literal_ids)
        self.assertEqual(
            len(self.LITERALS) + len(self.SAMPLED) + len(self.PM_RESOLVED), 20
        )
        for slot_id, reason in self.SAMPLED.items():
            self.assertEqual(
                wiki.SOURCE_PROVEN_STATIC[slot_id]["reason"], reason
            )
        for slot_id in self.PM_RESOLVED:
            self.assertIn(slot_id, wiki.SOURCE_REVIEWED_PM_EXTENSION_CARRIERS)

    def test_each_literal_emits_its_source_formula(self):
        for slot_id, (text, source) in self.LITERALS.items():
            talent_id = slot_id.split(":", 1)[0]
            rendered = wiki.render_slot(talent_id, self._slot(slot_id))
            self.assertEqual(rendered["status"], "literal", slot_id)
            self.assertEqual(
                rendered["literal"], {"text": text, "source": source}, slot_id
            )
            self.assertNotIn("{{", text, slot_id)
            self.assertNotIn("}}", text, slot_id)
            self.assertNotIn("<x>", text, slot_id)
            self.assertNotIn("#slot{", text, slot_id)

    def test_jinxed_touch_is_piecewise_by_raw_talent_level(self):
        saves = wiki.render_slot(
            "T_JINXED_TOUCH", self._slot("T_JINXED_TOUCH:0")
        )
        crit = wiki.render_slot(
            "T_JINXED_TOUCH", self._slot("T_JINXED_TOUCH:1")
        )
        self.assertEqual(saves["literal"]["text"], self.LITERALS["T_JINXED_TOUCH:0"][0])
        self.assertEqual(crit["literal"]["text"], self.LITERALS["T_JINXED_TOUCH:1"][0])
        self.assertIn("0-1", saves["literal"]["text"])
        self.assertIn("2-3", saves["literal"]["text"])
        self.assertIn("4+", saves["literal"]["text"])
        self.assertIn("0-2", crit["literal"]["text"])
        self.assertIn("3-4", crit["literal"]["text"])
        self.assertIn("5+", crit["literal"]["text"])

    def test_bloom_heal_uses_the_willpower_atom(self):
        rendered = wiki.render_slot(
            "T_BLOOM_HEAL", self._slot("T_BLOOM_HEAL:0")
        )
        self.assertEqual(rendered["status"], "literal")
        self.assertIn("Willpower", rendered["literal"]["text"])
        self.assertEqual(
            rendered["literal"]["text"], self.LITERALS["T_BLOOM_HEAL:0"][0]
        )

    def test_sampled_conditional_slot_uses_the_reviewed_variable_text(self):
        balance = wiki.render_slot(
            "T_BALANCE", self._slot("T_BALANCE:2", "assumed_static")
        )
        self.assertEqual(balance["status"], "variable")
        self.assertEqual(
            balance["variable"]["text"], "the accumulated solipsism threshold"
        )
        self.assertIn("solipsism.lua:44,78", balance["notes"][0]["source_ref"])
        self.assertIsNone(balance["reason"])

    def test_non_target_conditional_slot_is_unchanged(self):
        # A sibling of an A4-COND-b target with no source review route.
        rendered = wiki.render_slot(
            "T_DAGGER_BLOCK", self._slot("T_DAGGER_BLOCK:0")
        )
        self.assertEqual(rendered["status"], "no_annotation")
        self.assertEqual(rendered["reason"], "conditional_value")
        self.assertIsNone(rendered.get("literal"))

    def test_export_marks_literal_and_pagegen_substitutes_it(self):
        row = self._row(
            "T_BLOOM_HEAL",
            "T_BLOOM_HEAL:0",
            "Heals for %d life.",
            "7",
            "Heals for 7 life.",
            value=7.0,
        )
        payload = export.build_export([row], ["T_BLOOM_HEAL"])
        talent = payload["talents"]["T_BLOOM_HEAL"]
        self.assertEqual(
            talent["description"],
            "Heals for #slot{T_BLOOM_HEAL:0} life.",
        )
        self.assertEqual(talent["placeholders"], 1)
        self.assertEqual(talent["layout"], "verified")
        self.assertEqual(
            pagegen.render_description(talent, payload["slots"]),
            "Heals for 7 + Willpower * 0.5 life.",
        )

    def test_repeated_conditional_export_is_identical(self):
        row = self._row(
            "T_BLOOM_HEAL",
            "T_BLOOM_HEAL:0",
            "Heals for %d life.",
            "7",
            "Heals for 7 life.",
            value=7.0,
        )
        first = export.build_export([row], ["T_BLOOM_HEAL"])
        second = export.build_export([row], ["T_BLOOM_HEAL"])
        self.assertEqual(
            json.dumps(first, sort_keys=True),
            json.dumps(second, sort_keys=True),
        )

class RemainingConditionalSourceReviewTests(unittest.TestCase):
    """A4-COND-b: the five CONDITIONAL slots left by A4-COND-a."""

    LITERALS = {
        "T_MILITANT_MIND:0": (
            "2 * Talent Level",
            "game/modules/tome/data/talents/misc/races.lua:631",
        ),
        "T_SHADOW_WARRIORS:2": (
            "Raw Talent Level",
            "game/modules/tome/data/talents/cursed/shadows.lua:486",
        ),
        "T_SHADOW_WARRIORS:4": (
            "max(3, 8 - Raw Talent Level)",
            "game/modules/tome/data/talents/cursed/shadows.lua:525",
        ),
        "T_SLING_MASTERY:1": (
            "floor(Talent Level / 2)",
            "game/modules/tome/data/talents/techniques/sling.lua:29",
        ),
    }

    ENTROPY = {
        "fragment": "max(1, ceil(floor(floor({{cts|1|7}}) * PM) * Extension))",
        "template": "cts",
        "args": ["1", "7"],
        "from_reason": "no_transform_fit",
    }

    @staticmethod
    def _slot(slot_id, reason_code="conditional_value"):
        return {
            "slot_id": slot_id,
            "kind": "numeric",
            "status": "sampled",
            "reason_code": reason_code,
            "transform": [],
            "call": None,
            "arg_values": {},
        }

    @staticmethod
    def _row(
        talent_id,
        slot_id,
        fmt,
        token,
        record_text,
        value=0.0,
        reason_code="conditional_value",
    ):
        return {
            "talent_id": talent_id,
            "name": talent_id,
            "formats": {
                "baseline": [
                    {
                        "ordinal": 1,
                        "format": fmt,
                        "args": [value],
                        "spans": [{"token": token}],
                    }
                ]
            },
            "texts": {"baseline": {"record": record_text}},
            "slots": [
                {
                    "slot_id": slot_id,
                    "kind": "numeric",
                    "status": "sampled",
                    "reason_code": reason_code,
                    "format_ordinal": 1,
                    "arg_index": 1,
                    "arg_values": {"baseline": 0.0},
                    "call": None,
                    "transform": [],
                }
            ],
        }

    def test_all_five_targets_are_accounted_for(self):
        mapped = wiki.SOURCE_REVIEWED_CONDITIONAL
        self.assertEqual(len(self.LITERALS) + 1, 5)
        # F2c-2 adds T_FEED:0 and the guarded T_UNARMED_MASTERY:1; F4 moves
        # T_ENTROPY:0 out of the conditional map and into the PM/Extension map.
        self.assertEqual(len(mapped), 24)
        for slot_id, (text, source) in self.LITERALS.items():
            self.assertEqual(
                mapped[slot_id]["literal"],
                {"text": text, "source": source},
                slot_id,
            )
        self.assertNotIn("T_ENTROPY:0", mapped)
        entropy = wiki.SOURCE_REVIEWED_PM_EXTENSION_CARRIERS["T_ENTROPY:0"]
        self.assertEqual(entropy["fragment"], self.ENTROPY["fragment"])
        self.assertEqual(entropy["template"], self.ENTROPY["template"])
        self.assertEqual(entropy["args"], self.ENTROPY["args"])
        self.assertEqual(entropy["from_reason"], self.ENTROPY["from_reason"])

    def test_each_literal_emits_its_source_formula(self):
        for slot_id, (text, source) in self.LITERALS.items():
            talent_id = slot_id.split(":", 1)[0]
            rendered = wiki.render_slot(talent_id, self._slot(slot_id))
            self.assertEqual(rendered["status"], "literal", slot_id)
            self.assertEqual(
                rendered["literal"], {"text": text, "source": source}, slot_id
            )
            self.assertNotIn("{{", text, slot_id)
            self.assertNotIn("}}", text, slot_id)
            self.assertNotIn("<x>", text, slot_id)
            self.assertNotIn("#slot{", text, slot_id)

    def test_militant_mind_is_twice_talent_level(self):
        rendered = wiki.render_slot(
            "T_MILITANT_MIND", self._slot("T_MILITANT_MIND:0")
        )
        self.assertEqual(rendered["status"], "literal")
        self.assertEqual(rendered["literal"]["text"], "2 * Talent Level")
        self.assertNotIn("Raw", rendered["literal"]["text"])

    def test_shadow_warriors_rows_are_exact_raw_level_forms(self):
        dominate = wiki.render_slot(
            "T_SHADOW_WARRIORS", self._slot("T_SHADOW_WARRIORS:2")
        )
        fade = wiki.render_slot(
            "T_SHADOW_WARRIORS", self._slot("T_SHADOW_WARRIORS:4")
        )
        self.assertEqual(dominate["status"], "literal")
        self.assertEqual(dominate["literal"]["text"], "Raw Talent Level")
        self.assertEqual(fade["status"], "literal")
        self.assertEqual(
            fade["literal"]["text"], "max(3, 8 - Raw Talent Level)"
        )

    def test_sling_mastery_reload_is_half_level_floor(self):
        rendered = wiki.render_slot(
            "T_SLING_MASTERY", self._slot("T_SLING_MASTERY:1")
        )
        self.assertEqual(rendered["status"], "literal")
        self.assertEqual(
            rendered["literal"]["text"], "floor(Talent Level / 2)"
        )
        self.assertNotIn("sqrt", rendered["literal"]["text"])

    def test_entropy_duration_uses_the_pm_extension_carrier(self):
        rendered = wiki.render_slot(
            "T_ENTROPY", self._slot("T_ENTROPY:0", "no_transform_fit")
        )
        self.assertEqual(rendered["status"], "ok")
        self.assertIsNone(rendered.get("literal"))
        self.assertEqual(rendered["fragment"], self.ENTROPY["fragment"])
        self.assertEqual(rendered["template"], self.ENTROPY["template"])
        self.assertEqual(rendered["args"], self.ENTROPY["args"])
        self.assertIsNone(rendered["reason"])
        self.assertIn("energy.lua:176", rendered["source"])
        self.assertIn("chronomancer.lua:188-202", rendered["source"])

    def test_reason_gate_fails_closed_for_unexpected_reason(self):
        militant = wiki.render_slot(
            "T_MILITANT_MIND",
            self._slot("T_MILITANT_MIND:0", "assumed_static"),
        )
        self.assertEqual(militant["status"], "no_annotation")
        self.assertEqual(militant["reason"], "assumed_static")
        self.assertIsNone(militant.get("literal"))
        # The post-export spelling of the same unfitted argument is not the
        # reason the review was written against, so the review does not fire.
        entropy = wiki.render_slot(
            "T_ENTROPY", self._slot("T_ENTROPY:0", "expression_unverified")
        )
        self.assertEqual(entropy["status"], "no_annotation")
        self.assertEqual(entropy["reason"], "expression_unverified")
        self.assertIsNone(entropy.get("literal"))

    def test_export_marks_sling_literal_and_pagegen_substitutes_it(self):
        row = self._row(
            "T_SLING_MASTERY",
            "T_SLING_MASTERY:1",
            "Increases your reload rate by %d.",
            "2",
            "Increases your reload rate by 2.",
            value=2.0,
        )
        payload = export.build_export([row], ["T_SLING_MASTERY"])
        talent = payload["talents"]["T_SLING_MASTERY"]
        self.assertEqual(
            talent["description"],
            "Increases your reload rate by #slot{T_SLING_MASTERY:1}.",
        )
        self.assertEqual(talent["placeholders"], 1)
        self.assertEqual(talent["layout"], "verified")
        self.assertEqual(
            pagegen.render_description(talent, payload["slots"]),
            "Increases your reload rate by floor(Talent Level / 2).",
        )

    def test_non_target_conditional_slot_is_unchanged(self):
        rendered = wiki.render_slot(
            "T_DAGGER_BLOCK", self._slot("T_DAGGER_BLOCK:0")
        )
        self.assertEqual(rendered["status"], "no_annotation")
        self.assertEqual(rendered["reason"], "conditional_value")
        self.assertIsNone(rendered.get("literal"))


    def test_entropy_duration_gets_a_pm_extension_placeholder(self):
        row = self._row(
            "T_ENTROPY",
            "T_ENTROPY:0",
            "Each turn, for the next %d turns.",
            "3",
            "Each turn, for the next 3 turns.",
            value=3.0,
            reason_code="no_transform_fit",
        )
        payload = export.build_export([row], ["T_ENTROPY"])
        talent = payload["talents"]["T_ENTROPY"]
        slot = payload["slots"]["T_ENTROPY:0"]
        self.assertEqual(slot["status"], "ok")
        self.assertIsNone(slot["reason"])
        self.assertEqual(
            talent["description"],
            "Each turn, for the next #slot{T_ENTROPY:0} turns.",
        )
        self.assertEqual(talent["placeholders"], 1)
        self.assertEqual(
            pagegen.render_description(talent, payload["slots"]),
            "Each turn, for the next " + self.ENTROPY["fragment"] + " turns.",
        )


class ExactLiteralSourceReviewTests(unittest.TestCase):
    """F2a: the seven exact F1/A4-SR-COMP source-reviewed literals."""

    LITERALS = {
        "T_GESTURE_OF_MALICE:0": (
            "min(30, (sqrt(Talent Level) - 0.5) * 12)",
            "game/modules/tome/data/talents/cursed/gestures.lua:220",
        ),
        "T_GOLEM_ARMOUR:1": (
            "Combat Training Mastery * (Raw Talent Level * 1.4 - 4.2)",
            "game/modules/tome/data/talents/spells/golem.lua:470",
        ),
        "T_GOLEM_ARMOUR:2": (
            "Combat Training Mastery * (Raw Talent Level * 5 - 15)",
            "game/modules/tome/data/talents/spells/golem.lua:469",
        ),
        "T_GOLEM_ARMOUR:3": (
            "Combat Training Mastery * (Raw Talent Level * 1.9 - 5.7)",
            "game/modules/tome/data/talents/spells/golem.lua:471",
        ),
        "T_GOLEM_DESTRUCT:1": (
            "50 + 10 * Golem Level",
            "game/modules/tome/data/talents/spells/golem.lua:449",
        ),
        "T_MOLTEN_METAL:0": (
            "10 + 7 * Talent Level",
            "game/addons/tome-orcs/tome-orcs/data/talents/steam/furnace.lua:62",
        ),
        "T_SLOW_MOTION:0": (
            "min(90, 15 + (Dexterity / 10) * Talent Level)",
            "game/modules/tome/data/talents/techniques/field-control.lua:130",
        ),
    }

    # Phase 6 cohort v2 exact plain literals (P6-2, 2026-12-15).
    COHORT_V2_LITERALS = {
        "T_BOW_MASTERY:0": (
            "100 * sqrt(Talent Level / 5) / 1.5",
            "game/modules/tome/data/talents/techniques/bow.lua:27,34-39",
        ),
        "T_SKIRMISHER_SLING_SUPREMACY:0": (
            "100 * sqrt(Talent Level / 5) / 1.5",
            "game/modules/tome/data/talents/techniques/"
            "skirmisher-slings.lua:26,33-38",
        ),
        "T_STEAMGUN_MASTERY:0": (
            "100 * sqrt(Talent Level / 5) / 1.5",
            "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
            "gunner-training.lua:28,35-40",
        ),
        "T_AUTOLOADER:2": (
            "100 * sqrt(Talent Level / 5) / 1.5",
            "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
            "gadgets.lua:32,54-65",
        ),
        "T_CLOAK_GESTURE:0": (
            "floor(Talent Level / 2) * 2 + 3",
            "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
            "avoidance.lua:59,113-117",
        ),
        "T_DYNAMIC_RECHARGE:1": (
            "Talent Level <= 6 ? 1 : 2",
            "game/modules/tome/data/talents/spells/"
            "energy-alchemy.lua:57,73-76",
        ),
        "T_ELDRITCH_BLOW:0": (
            "floor(100 * combatTalentWeaponDamage(t, 0.6, "
            "(100 + combatTalentSpellDamage(t, 50, 300)) / 100))",
            "game/modules/tome/data/talents/spells/"
            "eldritch-shield.lua:43,62",
        ),
        "T_PULSE_DETONATOR:1": (
            "floor(Talent Level / 2) * 2 + 1",
            "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
            "automation.lua:29,48-50",
        ),
        "T_SHARED_INSANITY:1": (
            "floor(Raw Talent Level / 2)",
            "game/addons/tome-cults/tome-cults/data/talents/demented/"
            "friend-of-the-worm.lua:528,544-548",
        ),
        "T_THALOREN_WRATH:0": (
            "6 + 0.6 * max(Willpower, Constitution)",
            "game/modules/tome/data/talents/misc/races.lua:321,327-329",
        ),
        "T_SPINNING_BACKHAND:1": (
            "100 * combatScale(ceil(2 + combatTalentScale(t, 2.2, 4.3))"
            " - 1, 0.15, 1, 0.50, 5)",
            "game/modules/tome/data/talents/techniques/"
            "pugilism.lua:167-168,257-262",
        ),
    }
    COHORT_V2_REASONS = {
        "T_DYNAMIC_RECHARGE:1": "assumed_static",
        "T_ELDRITCH_BLOW:0": (
            "call arguments differ between discovery contexts"
        ),
        "T_SPINNING_BACKHAND:1": "unverified_x",
    }

    # Phase 7 cohort v3 exact plain literals (P7-2, 2026-12-16).
    COHORT_V3_LITERALS = {
        "T_FIERY_HANDS:2": (
            "Talent Level / 3",
            "game/modules/tome/data/talents/spells/enhancement.lua:85,102-108",
        ),
        "T_SHOCK_HANDS:2": (
            "Talent Level / 3",
            "game/modules/tome/data/talents/spells/enhancement.lua:128,145-151",
        ),
        "T_PSYSHOT:0": (
            "100 * sqrt(Talent Level / 5) / 1.5",
            "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
            "psytech-gunnery.lua:32,57-62",
        ),
        "T_SLIME_ROOTS:1": (
            "min(4, max(1, 4 - Talent Level / 2))",
            "game/modules/tome/data/talents/gifts/slime.lua:138-140,176-181; "
            "game/engines/default/engine/utils.lua:2418-2422",
        ),
        "T_SPELLCRAFT:0": (
            "100 * min(0.3, max(0.05, Raw Talent Level / 15))",
            "game/modules/tome/data/talents/spells/meta.lua:129,145-149; "
            "game/engines/default/engine/utils.lua:2418-2422",
        ),
    }
    COHORT_V3_REASONS = {
        "T_SLIME_ROOTS:1": "unsupported",
    }

    # Phase 8 cohort v4 exact plain literals (P8-2, 2026-12-17).
    COHORT_V4_LITERALS = {
        "T_FEARSCAPE_SHIFT:3": (
            "min(10, floor(7.5 + Raw Talent Level / 2))",
            "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/talents/"
            "corruptions/fearfire.lua:38,84-87",
        ),
        "T_ICE_WALL:0": (
            "3 + floor(Talent Level / 2) * 2",
            "game/modules/tome/data/talents/gifts/cold-drake.lua:137,200-205",
        ),
        "T_HATEFUL_WHISPER:4": (
            "min(40, 15 * sqrt(Talent Level))",
            "game/modules/tome/data/talents/cursed/punishments.lua:94-96,132-142",
        ),
        "T_LIVING_LIGHTNING:3": (
            "Max Life * 0.2",
            "game/modules/tome/data/talents/spells/energy-alchemy.lua:203-213",
        ),
        "T_METATEMPORAL_SPINNER:4": (
            "100 * sqrt(Talent Level / 5) / 1.5",
            "game/addons/tome-orcs/tome-orcs/data/talents/spells/"
            "occult-technomancy.lua:37,105-114",
        ),
        "T_MASTER_MARKSMAN:0": (
            "100 * sqrt(Talent Level / 5) / 1.5",
            "game/modules/tome/data/talents/techniques/marksmanship.lua:33,46,49-52",
        ),
    }
    COHORT_V4_REASONS = {"T_LIVING_LIGHTNING:3": "assumed_static"}
    COHORT_V4_EVIDENCE = {
        "T_LIVING_LIGHTNING:3": {
            "values": {"baseline": "80", "effective-1": "80", "effective-5": "80"},
            "arg_values": {"baseline": 80.0, "effective-1": 80.0, "effective-5": 80.0},
        },
    }

    # Phase 9 cohort v5 exact plain literals (P9-3, 2026-12-18).
    COHORT_V5_EXACT_LITERALS = {
        "T_DREAM_CRUSHER:3": (
            "100 * sqrt(Talent Level / 5) / 1.5",
            "game/modules/tome/data/talents/psionic/"
            "dream-smith.lua:197,229-231",
        ),
        "T_LUCKDRINKER:1": (
            "1 (Raw Talent Level 1), 2 (Raw Talent Levels 2-3), "
            "3 (Raw Talent Levels 4-5)",
            "game/addons/tome-cults/tome-cults/data/talents/demented/"
            "calamity.lua:107-115,119,122",
        ),
        "T_LUCKDRINKER:2": (
            "1 (Raw Talent Levels 1-2), 1.5 (Raw Talent Levels 3-4), "
            "2 (Raw Talent Level 5)",
            "game/addons/tome-cults/tome-cults/data/talents/demented/"
            "calamity.lua:98-106,120,122",
        ),
        "T_OVERRUN:2": (
            "100 * sqrt(Talent Level / 5) / 1.5",
            "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
            "mecharachnid.lua:714,777",
        ),
        "T_HORRIFYING_BLOWS:3": (
            "1.25 if effective Talent Level >= 3 else 0",
            "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/"
            "talents/corruptions/oppression.lua:53-59,91,98",
        ),
        "T_STONESHIELD:5": (
            "100 * sqrt(Talent Level / 5) / 1.5",
            "game/modules/tome/data/talents/gifts/earthen-power.lua:41,48",
        ),
        "T_SHIVGOROTH_FORM:6": (
            "5 + combatSpellpower(0.05) + getTalentLevel(t)",
            "game/modules/tome/data/talents/spells/water.lua:198,206,225; "
            "game/modules/tome/class/Actor.lua:6717-6726",
        ),
        "T_SOLIPSISM:3": (
            "100 * (1 - 1 / (1 + (1 + Character Level) / 80))",
            "game/modules/tome/data/talents/psionic/"
            "solipsism.lua:32,35,61,63",
        ),
        "T_CHARGE_LEECH:4": (
            "combatTalentLimit(1.5 * Talent Level, 100, 25, 50)",
            "game/modules/tome/data/talents/psionic/"
            "voracity.lua:172-175,209,212",
        ),
        "T_THERMAL_LEECH:2": (
            "ceil(combatTalentScale(1.5 * Talent Level, 1.3, 3.2))",
            "game/modules/tome/data/talents/psionic/"
            "voracity.lua:112-115,139-143",
        ),
        "T_DEEPROCK_FORM:1": (
            "floor(combatLimit(combatTalentSpellDamage(t, 10, 150), "
            "30, 5, 0, 15.3, 103))",
            "game/modules/tome/data/talents/spells/deeprock.lua:32,57,60",
        ),
        "T_MUTATED_HAND:7": (
            "100 * sqrt(Talent Level / 5) / 1.5",
            "game/addons/tome-cults/tome-cults/data/talents/demented/"
            "tentacles.lua:37,68,80",
        ),
        "T_TRAP_MASTERY:0": (
            "min(3, max(1, Raw Talent Level))",
            "game/modules/tome/data/talents/cunning/traps.lua:566,657,665; "
            "game/engines/default/engine/utils.lua:2418-2422",
        ),
        "T_UNSEEN_FORCE:2": (
            "combatTalentScale(Talent Level, 25, 150) % 100",
            "game/modules/tome/data/talents/cursed/"
            "force-of-will.lua:343-344,362-364,367",
        ),
    }
    # Phase 10 cohort v6 exact plain literal (P10-1, 2026-12-18).
    COHORT_V6_EXACT_LITERALS = {
        "T_GLYPHS:10": (
            "1",
            "game/modules/tome/data/talents/celestial/"
            "glyphs.lua:32,62,343,353,357",
        ),
    }
    COHORT_V5_EXACT_DISPLAY = {
        "T_DREAM_CRUSHER:3": ("%d%%", "29"),
        "T_LUCKDRINKER:1": ("%0.2f", "1.00"),
        "T_LUCKDRINKER:2": ("%0.2f%%", "1.00"),
        "T_OVERRUN:2": ("%d%%", "29"),
        "T_HORRIFYING_BLOWS:3": ("%0.2f%%", "0.00"),
        "T_STONESHIELD:5": ("%d%%", "29"),
        "T_SHIVGOROTH_FORM:6": ("%d", "8"),
        "T_SOLIPSISM:3": ("%0.1f%%", "12.1"),
        "T_CHARGE_LEECH:4": ("%d%%", "25"),
        "T_THERMAL_LEECH:2": ("%d", "2"),
        "T_DEEPROCK_FORM:1": ("%d", "5"),
        "T_MUTATED_HAND:7": ("%d%%", "29"),
        "T_TRAP_MASTERY:0": ("%d", "1"),
        "T_UNSEEN_FORCE:2": ("%d%%", "25"),
    }

    @staticmethod
    def _slot(slot_id, reason_code="conditional_value", evidence=None):
        slot = {
            "slot_id": slot_id,
            "kind": "numeric",
            "status": "sampled",
            "reason_code": reason_code,
            "transform": [],
            "call": None,
            "arg_values": {},
        }
        if evidence:
            slot.update(evidence)
        return slot

    @classmethod
    def _v4_slot(cls, slot_id, reason_code=None):
        reason = (
            reason_code
            if reason_code is not None
            else cls.COHORT_V4_REASONS.get(slot_id, "expression_unverified")
        )
        return cls._slot(
            slot_id,
            reason,
            evidence=cls.COHORT_V4_EVIDENCE.get(slot_id),
        )

    @staticmethod
    def _row(
        talent_id,
        slot_id,
        fmt,
        token,
        record_text,
        value=0.0,
        reason_code="conditional_value",
        evidence=None,
    ):
        slot = {
            "slot_id": slot_id,
            "kind": "numeric",
            "status": "sampled",
            "reason_code": reason_code,
            "format_ordinal": 1,
            "arg_index": 1,
            "arg_values": {"baseline": 0.0},
            "call": None,
            "transform": [],
        }
        if evidence:
            slot.update(evidence)
        return {
            "talent_id": talent_id,
            "name": talent_id,
            "formats": {
                "baseline": [
                    {
                        "ordinal": 1,
                        "format": fmt,
                        "args": [value],
                        "spans": [{"token": token}],
                    }
                ]
            },
            "texts": {"baseline": {"record": record_text}},
            "slots": [slot],
        }

    def test_map_accounts_for_exactly_the_reviewed_targets(self):
        self.assertEqual(
            set(wiki.SOURCE_REVIEWED_EXACT_LITERALS),
            set(self.LITERALS)
            | {"T_SHALOREN_SPEED:0", "T_PSYCHIC_LOBOTOMY:2"}
            | set(self.COHORT_V2_LITERALS)
            | set(self.COHORT_V3_LITERALS)
            | set(self.COHORT_V4_LITERALS)
            | set(self.COHORT_V5_EXACT_LITERALS)
            | set(self.COHORT_V6_EXACT_LITERALS),
        )
        self.assertEqual(len(wiki.SOURCE_REVIEWED_EXACT_LITERALS), 46)

    def test_each_literal_emits_its_text_and_source(self):
        for slot_id, (text, source) in self.LITERALS.items():
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(talent_id, self._slot(slot_id))
                self.assertEqual(rendered["status"], "literal")
                self.assertIsNone(rendered["template"])
                self.assertIsNone(rendered["fragment"])
                self.assertEqual(
                    rendered["literal"], {"text": text, "source": source}
                )
                self.assertNotIn("{{", text)
                self.assertNotIn("}}", text)
                self.assertNotIn("<x>", text)
                self.assertNotIn("#slot{", text)

    def test_reason_gate_fails_closed_for_unexpected_reason(self):
        rendered = wiki.render_slot(
            "T_SLOW_MOTION", self._slot("T_SLOW_MOTION:0", "assumed_static")
        )
        self.assertEqual(rendered["status"], "no_annotation")
        self.assertEqual(rendered["reason"], "assumed_static")
        self.assertIsNone(rendered.get("literal"))

    def test_cohort_v2_exact_literal_emits_text_and_source(self):
        for slot_id, (text, source) in self.COHORT_V2_LITERALS.items():
            talent_id = slot_id.split(":", 1)[0]
            reason = self.COHORT_V2_REASONS.get(
                slot_id, "expression_unverified"
            )
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, reason)
                )
                self.assertEqual(rendered["status"], "literal")
                self.assertIsNone(rendered["template"])
                self.assertIsNone(rendered["fragment"])
                self.assertEqual(
                    rendered["literal"], {"text": text, "source": source}
                )
                self.assertNotIn("{{", text)
                self.assertNotIn("}}", text)
                self.assertNotIn("<x>", text)
                self.assertNotIn("#slot{", text)

    def test_cohort_v2_exact_literal_pre_verify_reason_resolves(self):
        for slot_id in (
            "T_BOW_MASTERY:0",
            "T_SKIRMISHER_SLING_SUPREMACY:0",
            "T_STEAMGUN_MASTERY:0",
            "T_AUTOLOADER:2",
            "T_CLOAK_GESTURE:0",
            "T_PULSE_DETONATOR:1",
            "T_SHARED_INSANITY:1",
            "T_THALOREN_WRATH:0",
        ):
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, "no_transform_fit")
                )
                self.assertEqual(rendered["status"], "literal")
                self.assertEqual(
                    rendered["literal"]["text"],
                    self.COHORT_V2_LITERALS[slot_id][0],
                )

    def test_cohort_v2_exact_literal_foreign_reason_fails_closed(self):
        for slot_id in self.COHORT_V2_LITERALS:
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, "conditional_value")
                )
                self.assertEqual(rendered["status"], "no_annotation")
                self.assertEqual(rendered["reason"], "conditional_value")
                self.assertIsNone(rendered.get("literal"))

    def test_cohort_v2_exact_literal_requires_exact_slot_id(self):
        rendered = wiki.render_slot(
            "T_BOW_MASTERY",
            self._slot("T_BOW_MASTERY:1", "expression_unverified"),
        )
        self.assertEqual(rendered["status"], "no_annotation")
        self.assertEqual(rendered["reason"], "expression_unverified")
        self.assertIsNone(rendered.get("literal"))

    def test_cohort_v2_eldritch_blow_correlated_unstable_call_emits(self):
        slot = {
            "slot_id": "T_ELDRITCH_BLOW:0",
            "kind": "numeric",
            "status": "correlated",
            "call": {
                "fn": "combatTalentWeaponDamage",
                "kind": "primitive",
            },
            "call_args": ["T_ELDRITCH_BLOW", 0.6, 2.6285],
            "call_args_stable": False,
            "call_args_unstable": [2],
            "transform": ["mul100"],
            "arg_values": {},
        }
        rendered = wiki.render_slot("T_ELDRITCH_BLOW", slot)
        self.assertEqual(rendered["status"], "literal")
        self.assertEqual(
            rendered["literal"],
            {
                "text": self.COHORT_V2_LITERALS["T_ELDRITCH_BLOW:0"][0],
                "source": self.COHORT_V2_LITERALS["T_ELDRITCH_BLOW:0"][1],
            },
        )

    def test_cohort_v2_eldritch_blow_stable_call_fails_closed(self):
        slot = {
            "slot_id": "T_ELDRITCH_BLOW:0",
            "kind": "numeric",
            "status": "correlated",
            "call": {
                "fn": "combatTalentWeaponDamage",
                "kind": "primitive",
            },
            "call_args": ["T_ELDRITCH_BLOW", 0.6, 2.6285],
            "call_args_stable": True,
            "transform": ["mul100"],
            "arg_values": {},
        }
        rendered = wiki.render_slot("T_ELDRITCH_BLOW", slot)
        self.assertNotEqual(rendered["status"], "literal")
        self.assertIsNone(rendered.get("literal"))

    def test_cohort_v3_exact_literal_emits_text_and_source(self):
        for slot_id, (text, source) in self.COHORT_V3_LITERALS.items():
            talent_id = slot_id.split(":", 1)[0]
            reason = self.COHORT_V3_REASONS.get(
                slot_id, "expression_unverified"
            )
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, reason)
                )
                self.assertEqual(rendered["status"], "literal")
                self.assertIsNone(rendered["template"])
                self.assertIsNone(rendered["fragment"])
                self.assertEqual(
                    rendered["literal"], {"text": text, "source": source}
                )
                self.assertNotIn("{{", text)
                self.assertNotIn("}}", text)
                self.assertNotIn("<x>", text)
                self.assertNotIn("#slot{", text)

    def test_cohort_v3_slime_roots_correlated_observation_emits(self):
        slot = {
            "slot_id": "T_SLIME_ROOTS:1",
            "kind": "numeric",
            "status": "correlated",
            "call": {
                "fn": "getTalentRadius",
                "kind": "observation",
                "ordinal": 4,
            },
            "transform": ["identity"],
            "arg_values": {},
        }
        rendered = wiki.render_slot("T_SLIME_ROOTS", slot)
        self.assertEqual(rendered["status"], "literal")
        self.assertEqual(
            rendered["literal"],
            {
                "text": self.COHORT_V3_LITERALS["T_SLIME_ROOTS:1"][0],
                "source": self.COHORT_V3_LITERALS["T_SLIME_ROOTS:1"][1],
            },
        )

    def test_cohort_v3_exact_literal_pre_verify_reason_resolves(self):
        for slot_id in (
            "T_FIERY_HANDS:2",
            "T_SHOCK_HANDS:2",
            "T_PSYSHOT:0",
            "T_SPELLCRAFT:0",
        ):
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, "no_transform_fit")
                )
                self.assertEqual(rendered["status"], "literal")
                self.assertEqual(
                    rendered["literal"]["text"],
                    self.COHORT_V3_LITERALS[slot_id][0],
                )

    def test_cohort_v3_exact_literal_foreign_reason_fails_closed(self):
        for slot_id in self.COHORT_V3_LITERALS:
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, "conditional_value")
                )
                self.assertEqual(rendered["status"], "no_annotation")
                self.assertEqual(rendered["reason"], "conditional_value")
                self.assertIsNone(rendered.get("literal"))

    def test_cohort_v3_exact_literal_requires_exact_slot_id(self):
        for slot_id in self.COHORT_V3_LITERALS:
            talent_id = slot_id.split(":", 1)[0]
            altered = slot_id.rsplit(":", 1)[0] + ":99"
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(altered, "expression_unverified")
                )
                self.assertEqual(rendered["status"], "no_annotation")
                self.assertEqual(rendered["reason"], "expression_unverified")
                self.assertIsNone(rendered.get("literal"))

    def test_cohort_v3_exact_literal_does_not_override_existing_ok(self):
        for slot_id in self.COHORT_V3_LITERALS:
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, "ok")
                )
                self.assertEqual(rendered["status"], "no_annotation")
                self.assertEqual(rendered["reason"], "ok")
                self.assertIsNone(rendered.get("literal"))

    def test_cohort_v4_exact_literal_emits_text_and_source(self):
        for slot_id, (text, source) in self.COHORT_V4_LITERALS.items():
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(talent_id, self._v4_slot(slot_id))
                self.assertEqual(rendered["status"], "literal")
                self.assertIsNone(rendered["template"])
                self.assertIsNone(rendered["fragment"])
                self.assertEqual(
                    rendered["literal"], {"text": text, "source": source}
                )
                self.assertNotIn("{{", text)
                self.assertNotIn("}}", text)
                self.assertNotIn("<x>", text)
                self.assertNotIn("#slot{", text)

    def test_cohort_v4_exact_literal_pre_verify_reason_resolves(self):
        for slot_id in (
            "T_FEARSCAPE_SHIFT:3",
            "T_ICE_WALL:0",
            "T_HATEFUL_WHISPER:4",
            "T_METATEMPORAL_SPINNER:4",
            "T_MASTER_MARKSMAN:0",
        ):
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._v4_slot(slot_id, "no_transform_fit")
                )
                self.assertEqual(rendered["status"], "literal")
                self.assertEqual(
                    rendered["literal"]["text"],
                    self.COHORT_V4_LITERALS[slot_id][0],
                )

    def test_cohort_v4_exact_literal_foreign_reason_fails_closed(self):
        for slot_id in self.COHORT_V4_LITERALS:
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._v4_slot(slot_id, "conditional_value")
                )
                self.assertEqual(rendered["status"], "no_annotation")
                self.assertEqual(rendered["reason"], "conditional_value")
                self.assertIsNone(rendered.get("literal"))

    def test_cohort_v4_exact_literal_requires_exact_slot_id(self):
        for slot_id in self.COHORT_V4_LITERALS:
            talent_id = slot_id.split(":", 1)[0]
            altered = slot_id.rsplit(":", 1)[0] + ":99"
            reason = self.COHORT_V4_REASONS.get(slot_id, "expression_unverified")
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(altered, reason)
                )
                self.assertEqual(rendered["status"], "no_annotation")
                self.assertEqual(rendered["reason"], reason)
                self.assertIsNone(rendered.get("literal"))

    def test_cohort_v4_exact_literal_does_not_override_existing_ok(self):
        for slot_id in self.COHORT_V4_LITERALS:
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._v4_slot(slot_id, "ok")
                )
                self.assertEqual(rendered["status"], "no_annotation")
                self.assertEqual(rendered["reason"], "ok")
                self.assertIsNone(rendered.get("literal"))

    def test_cohort_v4_living_lightning_fails_closed_without_max_life(self):
        cases = [
            None,
            {
                "values": {"baseline": "0"},
                "arg_values": {"baseline": 0.0},
            },
            {
                "values": {"baseline": "80"},
                "arg_values": {"baseline": 0.0},
            },
            {
                "values": {"effective-1": "80"},
                "arg_values": {"baseline": 80.0},
            },
        ]
        for evidence in cases:
            with self.subTest(evidence=evidence):
                slot = self._slot(
                    "T_LIVING_LIGHTNING:3", "assumed_static", evidence=evidence
                )
                rendered = wiki.render_slot("T_LIVING_LIGHTNING", slot)
                self.assertEqual(rendered["status"], "no_annotation")
                self.assertEqual(rendered["reason"], "assumed_static")
                self.assertIsNone(rendered.get("literal"))

    def test_cohort_v4_formulas_match_display_truncation(self):
        cases = {
            "T_FEARSCAPE_SHIFT:3": (
                "%d",
                {"raw-0": (0.0, "7"), "raw-1": (1.0, "8"), "raw-5": (5.0, "10")},
                lambda raw: min(10, math.floor(7.5 + raw / 2)),
            ),
            "T_ICE_WALL:0": (
                "%d",
                {
                    "effective-1": (1.0, "3"),
                    "effective-2": (2.0, "5"),
                    "effective-5": (5.0, "7"),
                },
                lambda level: 3 + math.floor(level / 2) * 2,
            ),
            "T_HATEFUL_WHISPER:4": (
                "%d%%",
                {
                    "effective-1": (1.0, "15"),
                    "effective-2": (2.0, "21"),
                    "effective-5": (5.0, "33"),
                },
                lambda level: min(40, 15 * math.sqrt(level)),
            ),
            "T_LIVING_LIGHTNING:3": (
                "%d",
                {"baseline": (400.0, "80")},
                lambda life: life * 0.2,
            ),
            "T_METATEMPORAL_SPINNER:4": (
                "%d%%",
                {
                    "effective-1": (1.0, "29"),
                    "effective-2": (2.0, "42"),
                    "effective-5": (5.0, "66"),
                },
                lambda level: 100 * math.sqrt(level / 5) / 1.5,
            ),
            "T_MASTER_MARKSMAN:0": (
                "%d%%",
                {
                    "effective-1": (1.0, "29"),
                    "effective-2": (2.0, "42"),
                    "effective-5": (5.0, "66"),
                },
                lambda level: 100 * math.sqrt(level / 5) / 1.5,
            ),
        }
        self.assertEqual(set(cases), set(self.COHORT_V4_LITERALS))
        for slot_id, (spec, values, formula) in cases.items():
            with self.subTest(slot=slot_id):
                self.assertIn(spec, ("%d", "%d%%"))
                for context_id, (value, token) in values.items():
                    with self.subTest(slot=slot_id, context=context_id):
                        self.assertEqual(str(int(formula(value))), token)

    def test_cohort_v4_export_and_pagegen_substitute_exact_literals(self):
        for slot_id, (text, _source) in self.COHORT_V4_LITERALS.items():
            talent_id = slot_id.split(":", 1)[0]
            reason = self.COHORT_V4_REASONS.get(slot_id, "expression_unverified")
            spec = (
                "%d%%"
                if slot_id
                in (
                    "T_HATEFUL_WHISPER:4",
                    "T_METATEMPORAL_SPINNER:4",
                    "T_MASTER_MARKSMAN:0",
                )
                else "%d"
            )
            token = {
                "T_FEARSCAPE_SHIFT:3": "8",
                "T_ICE_WALL:0": "5",
                "T_HATEFUL_WHISPER:4": "21",
                "T_LIVING_LIGHTNING:3": "80",
                "T_METATEMPORAL_SPINNER:4": "42",
                "T_MASTER_MARKSMAN:0": "42",
            }[slot_id]
            if spec == "%d":
                fmt = "Value is %d."
                record_text = f"Value is {token}."
                description = f"Value is #slot{{{slot_id}}}."
                rendered_text = f"Value is {text}."
            else:
                fmt = "Value is %d%%."
                record_text = f"Value is {token}%."
                description = f"Value is #slot{{{slot_id}}}%."
                rendered_text = f"Value is {text}%."
            row = self._row(
                talent_id,
                slot_id,
                fmt,
                token,
                record_text,
                value=float(token),
                reason_code=reason,
                evidence=self.COHORT_V4_EVIDENCE.get(slot_id),
            )
            payload = export.build_export([row], [talent_id])
            talent = payload["talents"][talent_id]
            self.assertEqual(payload["slots"][slot_id]["status"], "literal", slot_id)
            self.assertEqual(talent["description"], description, slot_id)
            self.assertEqual(talent["placeholders"], 1, slot_id)
            self.assertEqual(
                pagegen.render_description(talent, payload["slots"]),
                rendered_text,
                slot_id,
            )

    def test_cohort_v5_exact_literal_emits_text_and_source(self):
        for slot_id, (text, source) in self.COHORT_V5_EXACT_LITERALS.items():
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, "expression_unverified")
                )
                self.assertEqual(rendered["status"], "literal")
                self.assertIsNone(rendered["template"])
                self.assertIsNone(rendered["fragment"])
                self.assertIsNone(rendered["args"])
                self.assertIsNone(rendered["reason"])
                self.assertEqual(
                    rendered["literal"], {"text": text, "source": source}
                )
                self.assertEqual(rendered["notes"], [])
                self.assertNotIn("{{", text)
                self.assertNotIn("}}", text)
                self.assertNotIn("<x>", text)
                self.assertNotIn("#slot{", text)

    def test_cohort_v5_exact_literal_pre_verify_reason_resolves(self):
        for slot_id, (text, source) in self.COHORT_V5_EXACT_LITERALS.items():
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, "no_transform_fit")
                )
                self.assertEqual(rendered["status"], "literal")
                self.assertEqual(
                    rendered["literal"], {"text": text, "source": source}
                )

    def test_cohort_v5_exact_literal_foreign_reason_fails_closed(self):
        for slot_id in self.COHORT_V5_EXACT_LITERALS:
            talent_id = slot_id.split(":", 1)[0]
            for reason in (
                "conditional_value",
                "assumed_static",
                "ambiguous_call",
                "ok",
            ):
                with self.subTest(slot=slot_id, reason=reason):
                    rendered = wiki.render_slot(
                        talent_id, self._slot(slot_id, reason)
                    )
                    self.assertEqual(rendered["status"], "no_annotation")
                    self.assertEqual(rendered["reason"], reason)
                    self.assertIsNone(rendered.get("literal"))
                    self.assertIsNone(rendered.get("source"))
                    self.assertEqual(rendered["notes"], [])

    def test_cohort_v5_exact_literal_requires_exact_slot_id(self):
        for slot_id in self.COHORT_V5_EXACT_LITERALS:
            talent_id = slot_id.split(":", 1)[0]
            altered = slot_id.rsplit(":", 1)[0] + ":99"
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id,
                    self._slot(altered, "expression_unverified"),
                )
                self.assertEqual(rendered["status"], "no_annotation")
                self.assertEqual(rendered["reason"], "expression_unverified")
                self.assertIsNone(rendered.get("literal"))
                self.assertIsNone(rendered.get("source"))

    def test_cohort_v5_piecewise_and_conditional_formulas_are_exact(self):
        self.assertEqual(
            wiki.SOURCE_REVIEWED_EXACT_LITERALS[
                "T_LUCKDRINKER:1"
            ]["literal"]["text"],
            "1 (Raw Talent Level 1), 2 (Raw Talent Levels 2-3), "
            "3 (Raw Talent Levels 4-5)",
        )
        self.assertEqual(
            wiki.SOURCE_REVIEWED_EXACT_LITERALS[
                "T_LUCKDRINKER:2"
            ]["literal"]["text"],
            "1 (Raw Talent Levels 1-2), 1.5 (Raw Talent Levels 3-4), "
            "2 (Raw Talent Level 5)",
        )
        self.assertEqual(
            wiki.SOURCE_REVIEWED_EXACT_LITERALS[
                "T_HORRIFYING_BLOWS:3"
            ]["literal"]["text"],
            "1.25 if effective Talent Level >= 3 else 0",
        )

        def saves(raw):
            return 3 if raw >= 4 else 2 if raw >= 2 else 1

        def crit(raw):
            return 2 if raw >= 5 else 1.5 if raw >= 3 else 1

        def slow_power(level):
            return 0.0125 if level >= 3 else 0

        self.assertEqual(
            [f"{saves(raw):0.2f}" for raw in range(1, 6)],
            ["1.00", "2.00", "2.00", "3.00", "3.00"],
        )
        self.assertEqual(
            [f"{crit(raw):0.2f}" for raw in range(1, 6)],
            ["1.00", "1.00", "1.50", "1.50", "2.00"],
        )
        self.assertEqual(
            [f"{slow_power(level) * 100:0.2f}" for level in (1, 2, 3, 5)],
            ["0.00", "0.00", "1.25", "1.25"],
        )

    def test_cohort_v5_formulas_match_display_truncation(self):
        for slot_id in (
            "T_DREAM_CRUSHER:3",
            "T_OVERRUN:2",
            "T_STONESHIELD:5",
            "T_MUTATED_HAND:7",
        ):
            with self.subTest(slot=slot_id):
                self.assertIn("%d%%", self.COHORT_V5_EXACT_DISPLAY[slot_id][0])
                for level, token in ((1, "29"), (2, "42"), (5, "66")):
                    self.assertEqual(
                        str(int(100 * math.sqrt(level / 5) / 1.5)), token
                    )
        self.assertIn(
            "%0.1f%%", self.COHORT_V5_EXACT_DISPLAY["T_SOLIPSISM:3"][0]
        )
        for level, token in ((1, "2.4"), (10, "12.1"), (50, "38.9")):
            value = 100 * (1 - 1 / (1 + (1 + level) / 80))
            self.assertEqual(f"{value:0.1f}", token)
        self.assertIn(
            "%d", self.COHORT_V5_EXACT_DISPLAY["T_TRAP_MASTERY:0"][0]
        )
        self.assertEqual(
            [min(3, max(1, raw)) for raw in (0, 1, 2, 3, 5)],
            [1, 1, 2, 3, 3],
        )

    def test_cohort_v5_helper_literals_stay_plain(self):
        texts = {
            slot_id: text
            for slot_id, (text, _source) in (
                self.COHORT_V5_EXACT_LITERALS.items()
            )
        }
        self.assertEqual(
            texts["T_SHIVGOROTH_FORM:6"],
            "5 + combatSpellpower(0.05) + getTalentLevel(t)",
        )
        self.assertIn(
            "Actor.lua:6717-6726",
            self.COHORT_V5_EXACT_LITERALS["T_SHIVGOROTH_FORM:6"][1],
        )
        self.assertEqual(
            texts["T_CHARGE_LEECH:4"],
            "combatTalentLimit(1.5 * Talent Level, 100, 25, 50)",
        )
        self.assertEqual(
            texts["T_THERMAL_LEECH:2"],
            "ceil(combatTalentScale(1.5 * Talent Level, 1.3, 3.2))",
        )
        self.assertEqual(
            texts["T_DEEPROCK_FORM:1"],
            "floor(combatLimit(combatTalentSpellDamage(t, 10, 150), "
            "30, 5, 0, 15.3, 103))",
        )
        self.assertEqual(
            texts["T_TRAP_MASTERY:0"], "min(3, max(1, Raw Talent Level))"
        )
        self.assertEqual(
            texts["T_UNSEEN_FORCE:2"],
            "combatTalentScale(Talent Level, 25, 150) % 100",
        )
        for slot_id, text in texts.items():
            self.assertNotIn("{{", text, slot_id)
            self.assertNotIn("}}", text, slot_id)

    def test_cohort_v5_export_and_pagegen_substitute_exact_literals(self):
        for slot_id, (text, _source) in self.COHORT_V5_EXACT_LITERALS.items():
            talent_id = slot_id.split(":", 1)[0]
            spec, token = self.COHORT_V5_EXACT_DISPLAY[slot_id]
            suffix = "%" if spec.endswith("%%") else ""
            fmt = f"Value is {spec}."
            record_text = f"Value is {token}{suffix}."
            description = f"Value is #slot{{{slot_id}}}{suffix}."
            rendered_text = f"Value is {text}{suffix}."
            with self.subTest(slot=slot_id):
                row = self._row(
                    talent_id,
                    slot_id,
                    fmt,
                    token,
                    record_text,
                    value=float(token),
                    reason_code="expression_unverified",
                )
                payload = export.build_export([row], [talent_id])
                talent = payload["talents"][talent_id]
                rendered_slot = payload["slots"][slot_id]
                self.assertEqual(rendered_slot["status"], "literal")
                self.assertEqual(
                    rendered_slot["literal"], {"text": text, "source": _source}
                )
                self.assertEqual(rendered_slot["notes"], [])
                self.assertEqual(talent["description"], description)
                self.assertEqual(talent["placeholders"], 1)
                self.assertEqual(
                    pagegen.render_description(talent, payload["slots"]),
                    rendered_text,
                )

    def test_cohort_v6_glyphs_10_correlated_observation_emits_literal(self):
        slot_id = "T_GLYPHS:10"
        text, source = self.COHORT_V6_EXACT_LITERALS[slot_id]
        slot = {
            "slot_id": slot_id,
            "kind": "numeric",
            "status": "correlated",
            "call": {
                "fn": "getTalentRange",
                "kind": "observation",
                "ordinal": 6,
            },
            "transform": ["div10"],
            "arg_values": {},
        }
        rendered = wiki.render_slot("T_GLYPHS", slot)
        self.assertEqual(rendered["status"], "literal")
        self.assertEqual(
            rendered["literal"], {"text": text, "source": source}
        )
        self.assertIsNone(rendered["template"])
        self.assertIsNone(rendered["fragment"])
        self.assertIsNone(rendered["args"])
        self.assertIsNone(rendered["reason"])
        self.assertEqual(rendered["notes"], [])
        self.assertEqual(rendered["transform"], ["div10"])
        self.assertNotEqual(rendered["literal"]["text"], "10")
        self.assertIn("glyphs.lua:32,62,343,353,357", source)
        row = {
            "talent_id": "T_GLYPHS",
            "name": "Glyphs",
            "formats": {
                "baseline": [
                    {
                        "ordinal": 1,
                        "format": "knocking the foe back %d tiles.",
                        "args": [1],
                        "spans": [{"arg_index": 1, "token": "1"}],
                    }
                ]
            },
            "texts": {
                "baseline": {"record": "knocking the foe back 1 tiles."}
            },
            "slots": [
                {
                    **slot,
                    "format_ordinal": 1,
                    "arg_index": 1,
                }
            ],
        }
        payload = export.build_export([row], ["T_GLYPHS"])
        talent = payload["talents"]["T_GLYPHS"]
        self.assertEqual(
            talent["description"], "knocking the foe back #slot{T_GLYPHS:10} tiles."
        )
        self.assertEqual(payload["slots"][slot_id]["status"], "literal")
        self.assertEqual(
            pagegen.render_description(talent, payload["slots"]),
            "knocking the foe back 1 tiles.",
        )

    def test_cohort_v6_glyphs_10_foreign_correlated_call_fails_closed(self):
        slot_id = "T_GLYPHS:10"
        for call in (
            {"fn": "getTalentRange", "kind": "primitive", "ordinal": 6},
            {"fn": "getTalentRadius", "kind": "observation", "ordinal": 6},
            {"fn": "getTalentMastery", "kind": "observation", "ordinal": 6},
            {"fn": "combatScale", "kind": "observation", "ordinal": 6},
        ):
            with self.subTest(call=call):
                slot = {
                    "slot_id": slot_id,
                    "kind": "numeric",
                    "status": "correlated",
                    "call": call,
                    "transform": ["div10"],
                    "arg_values": {},
                }
                foreign = wiki.render_slot("T_GLYPHS", slot)
                self.assertNotEqual(foreign["status"], "literal")
                self.assertIsNone(foreign.get("literal"))
        altered = {
            "slot_id": "T_GLYPHS:99",
            "kind": "numeric",
            "status": "correlated",
            "call": {
                "fn": "getTalentRange",
                "kind": "observation",
                "ordinal": 6,
            },
            "transform": ["div10"],
            "arg_values": {},
        }
        rendered = wiki.render_slot("T_GLYPHS", altered)
        self.assertNotEqual(rendered["status"], "literal")
        self.assertIsNone(rendered.get("literal"))

    def test_cohort_v6_glyphs_10_foreign_reason_and_ok_fail_closed(self):
        for reason in (
            "assumed_static",
            "conditional_value",
            "expression_unverified",
            "ok",
        ):
            with self.subTest(reason=reason):
                rendered = wiki.render_slot(
                    "T_GLYPHS", self._slot("T_GLYPHS:10", reason)
                )
                self.assertEqual(rendered["status"], "no_annotation")
                self.assertEqual(rendered["reason"], reason)
                self.assertIsNone(rendered.get("literal"))
                self.assertIsNone(rendered.get("source"))
                self.assertEqual(rendered["notes"], [])

    def test_exact_ids_reject_foreign_observation_call_shapes(self):
        self.assertEqual(
            wiki.SOURCE_REVIEWED_EXACT_LITERALS["T_SLIME_ROOTS:1"].get("call_fn"),
            "getTalentRadius",
        )
        self.assertEqual(
            wiki.SOURCE_REVIEWED_EXACT_LITERALS["T_GLYPHS:10"].get("call_fn"),
            "getTalentRange",
        )
        cases = {
            "T_SHALOREN_SPEED:0": (
                "T_SHALOREN_SPEED",
                ("getTalentRadius", "getTalentRange", "getTalentMastery"),
            ),
            "T_ELDRITCH_BLOW:0": (
                "T_ELDRITCH_BLOW",
                ("getTalentRadius", "getTalentRange", "getTalentMastery"),
            ),
            "T_SLIME_ROOTS:1": (
                "T_SLIME_ROOTS",
                ("getTalentRange", "getTalentMastery"),
            ),
            "T_GLYPHS:10": (
                "T_GLYPHS",
                ("getTalentRadius", "getTalentMastery"),
            ),
        }
        for slot_id, (talent_id, foreign_fns) in cases.items():
            for fn in foreign_fns:
                with self.subTest(slot=slot_id, fn=fn):
                    slot = {
                        "slot_id": slot_id,
                        "kind": "numeric",
                        "status": "correlated",
                        "call": {
                            "fn": fn,
                            "kind": "observation",
                            "ordinal": 6,
                        },
                        "transform": ["identity"],
                        "arg_values": {},
                    }
                    rendered = wiki.render_slot(talent_id, slot)
                    self.assertNotEqual(rendered["status"], "literal")
                    self.assertIsNone(rendered.get("literal"))
                    self.assertIsNone(rendered.get("source"))

    def test_cohort_v6_prior_exact_rows_are_unchanged(self):
        dream = wiki.render_slot(
            "T_DREAM_CRUSHER",
            self._slot("T_DREAM_CRUSHER:3", "expression_unverified"),
        )
        self.assertEqual(dream["status"], "literal")
        self.assertEqual(
            dream["literal"],
            {
                "text": self.COHORT_V5_EXACT_LITERALS["T_DREAM_CRUSHER:3"][0],
                "source": self.COHORT_V5_EXACT_LITERALS["T_DREAM_CRUSHER:3"][1],
            },
        )
        slime = wiki.render_slot(
            "T_SLIME_ROOTS",
            {
                "slot_id": "T_SLIME_ROOTS:1",
                "kind": "numeric",
                "status": "correlated",
                "call": {
                    "fn": "getTalentRadius",
                    "kind": "observation",
                    "ordinal": 4,
                },
                "transform": ["identity"],
                "arg_values": {},
            },
        )
        self.assertEqual(slime["status"], "literal")
        self.assertEqual(
            slime["literal"],
            {
                "text": self.COHORT_V3_LITERALS["T_SLIME_ROOTS:1"][0],
                "source": self.COHORT_V3_LITERALS["T_SLIME_ROOTS:1"][1],
            },
        )
        self.assertNotIn("T_GLYPHS:10", wiki.SOURCE_PROVEN_STATIC)

    def test_prior_exact_literals_are_unchanged_by_cohort_v5(self):
        for slot_id, (text, source) in self.LITERALS.items():
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, "conditional_value")
                )
                self.assertEqual(rendered["status"], "literal")
                self.assertEqual(
                    rendered["literal"], {"text": text, "source": source}
                )
        for slot_id, (text, source) in self.COHORT_V2_LITERALS.items():
            talent_id = slot_id.split(":", 1)[0]
            reason = self.COHORT_V2_REASONS.get(
                slot_id, "expression_unverified"
            )
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, reason)
                )
                self.assertEqual(rendered["status"], "literal")
                self.assertEqual(
                    rendered["literal"], {"text": text, "source": source}
                )
        for slot_id, (text, source) in self.COHORT_V3_LITERALS.items():
            talent_id = slot_id.split(":", 1)[0]
            reason = self.COHORT_V3_REASONS.get(
                slot_id, "expression_unverified"
            )
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, reason)
                )
                self.assertEqual(rendered["status"], "literal")
                self.assertEqual(
                    rendered["literal"], {"text": text, "source": source}
                )
        for slot_id, (text, source) in self.COHORT_V4_LITERALS.items():
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._v4_slot(slot_id)
                )
                self.assertEqual(rendered["status"], "literal")
                self.assertEqual(
                    rendered["literal"], {"text": text, "source": source}
                )
        shaloren = wiki.render_slot(
            "T_SHALOREN_SPEED",
            self._slot("T_SHALOREN_SPEED:0", "unsupported"),
        )
        self.assertEqual(
            shaloren["literal"],
            {
                "text": "100 * combatStatScale(max(Dexterity, Magic), 0.1, 0.476)",
                "source": (
                    "game/modules/tome/data/talents/misc/races.lua:173; "
                    "game/modules/tome/class/interface/Combat.lua:1574-1589"
                ),
            },
        )

    def test_cohort_v3_slime_roots_foreign_correlated_call_fails_closed(self):
        for call in (
            {"fn": "getTalentRadius", "kind": "primitive", "ordinal": 4},
            {"fn": "combatScale", "kind": "observation", "ordinal": 4},
        ):
            with self.subTest(call=call):
                slot = {
                    "slot_id": "T_SLIME_ROOTS:1",
                    "kind": "numeric",
                    "status": "correlated",
                    "call": call,
                    "transform": ["identity"],
                    "arg_values": {},
                }
                rendered = wiki.render_slot("T_SLIME_ROOTS", slot)
                self.assertNotEqual(rendered["status"], "literal")
                self.assertIsNone(rendered.get("literal"))

    def test_cohort_v3_does_not_change_prior_exact_literals(self):
        rendered = wiki.render_slot(
            "T_BOW_MASTERY",
            self._slot("T_BOW_MASTERY:0", "expression_unverified"),
        )
        self.assertEqual(rendered["status"], "literal")
        self.assertEqual(
            rendered["literal"],
            {
                "text": self.COHORT_V2_LITERALS["T_BOW_MASTERY:0"][0],
                "source": self.COHORT_V2_LITERALS["T_BOW_MASTERY:0"][1],
            },
        )

    def test_existing_exact_literal_rows_are_unchanged(self):
        gesture = wiki.render_slot(
            "T_GESTURE_OF_MALICE",
            self._slot("T_GESTURE_OF_MALICE:0", "conditional_value"),
        )
        self.assertEqual(
            gesture["literal"],
            {
                "text": self.LITERALS["T_GESTURE_OF_MALICE:0"][0],
                "source": self.LITERALS["T_GESTURE_OF_MALICE:0"][1],
            },
        )
        shaloren = wiki.render_slot(
            "T_SHALOREN_SPEED",
            self._slot("T_SHALOREN_SPEED:0", "unsupported"),
        )
        self.assertEqual(
            shaloren["literal"]["text"],
            "100 * combatStatScale(max(Dexterity, Magic), 0.1, 0.476)",
        )

    def test_export_marks_molten_metal_literal_and_pagegen_substitutes_it(self):
        row = self._row(
            "T_MOLTEN_METAL",
            "T_MOLTEN_METAL:0",
            "Fire resistance is %d.",
            "10",
            "Fire resistance is 10.",
            value=10.0,
        )
        payload = export.build_export([row], ["T_MOLTEN_METAL"])
        talent = payload["talents"]["T_MOLTEN_METAL"]
        self.assertEqual(
            talent["description"],
            "Fire resistance is #slot{T_MOLTEN_METAL:0}.",
        )
        self.assertEqual(talent["placeholders"], 1)
        self.assertEqual(talent["layout"], "verified")
        self.assertEqual(
            pagegen.render_description(talent, payload["slots"]),
            "Fire resistance is 10 + 7 * Talent Level.",
        )


class CompositeLiteralSourceReviewTests(unittest.TestCase):
    """F2b-1: the six plain composite literals from the F2b review."""

    LITERALS = {
        "T_RUINED_EARTH:0": (
            "min(8, 2 + floor(Talent Level))",
            "game/modules/tome/data/talents/cursed/cursed-aura.lua:312",
        ),
        "T_RUINED_EARTH:1": (
            "min(8, 3 + floor(Talent Level))",
            "game/modules/tome/data/talents/cursed/cursed-aura.lua:317",
        ),
        "T_RUINED_EARTH:2": (
            "floor(min(60, 22 + (sqrt(Talent Level) - 1) * 23))",
            "game/modules/tome/data/talents/cursed/cursed-aura.lua:320",
        ),
        "T_SANCTUARY:0": (
            "floor(min(35, sqrt(Talent Level) * 11))",
            "game/modules/tome/data/talents/cursed/gloom.lua:199",
        ),
        "T_SHADOW_WARRIORS:0": (
            "floor((sqrt(Talent Level) - 0.5) * 23)",
            "game/modules/tome/data/talents/cursed/shadows.lua:482",
        ),
        "T_SHADOW_WARRIORS:1": (
            "floor((sqrt(Talent Level) - 0.5) * 35)",
            "game/modules/tome/data/talents/cursed/shadows.lua:479",
        ),
    }
    REASONS = {
        "T_SANCTUARY:0": "expression_unverified",
    }

    @staticmethod
    def _slot(slot_id, reason_code="conditional_value"):
        return {
            "slot_id": slot_id,
            "kind": "numeric",
            "status": "sampled",
            "reason_code": reason_code,
            "transform": [],
            "call": None,
            "arg_values": {},
        }

    @staticmethod
    def _row(talent_id, slot_id, fmt, token, record_text, value=0.0):
        return {
            "talent_id": talent_id,
            "name": talent_id,
            "formats": {
                "baseline": [
                    {
                        "ordinal": 1,
                        "format": fmt,
                        "args": [value],
                        "spans": [{"token": token}],
                    }
                ]
            },
            "texts": {"baseline": {"record": record_text}},
            "slots": [
                {
                    "slot_id": slot_id,
                    "kind": "numeric",
                    "status": "sampled",
                    "reason_code": "conditional_value",
                    "format_ordinal": 1,
                    "arg_index": 1,
                    "arg_values": {"baseline": value},
                    "call": None,
                    "transform": [],
                }
            ],
        }

    def _payload(self):
        row = self._row(
            "T_RUINED_EARTH",
            "T_RUINED_EARTH:2",
            "Radius of %d.",
            "31",
            "Radius of 31.",
            value=31.0,
        )
        return export.build_export([row], ["T_RUINED_EARTH"])

    def test_map_accounts_for_exactly_the_six_targets(self):
        self.assertEqual(
            set(wiki.SOURCE_REVIEWED_COMPOSITE_LITERALS), set(self.LITERALS)
        )
        self.assertEqual(len(wiki.SOURCE_REVIEWED_COMPOSITE_LITERALS), 6)

    def test_each_literal_emits_its_text_and_source(self):
        for slot_id, (text, source) in self.LITERALS.items():
            talent_id = slot_id.split(":", 1)[0]
            reason = self.REASONS.get(slot_id, "conditional_value")
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, reason)
                )
                self.assertEqual(rendered["status"], "literal")
                self.assertIsNone(rendered["template"])
                self.assertIsNone(rendered["fragment"])
                self.assertEqual(
                    rendered["literal"], {"text": text, "source": source}
                )
                self.assertNotIn("{{", text)
                self.assertNotIn("}}", text)
                self.assertNotIn("<x>", text)
                self.assertNotIn("#slot{", text)

    def test_pre_verify_reason_also_resolves_sanctuary(self):
        rendered = wiki.render_slot(
            "T_SANCTUARY", self._slot("T_SANCTUARY:0", "no_transform_fit")
        )
        self.assertEqual(rendered["status"], "literal")
        self.assertEqual(
            rendered["literal"],
            {
                "text": self.LITERALS["T_SANCTUARY:0"][0],
                "source": self.LITERALS["T_SANCTUARY:0"][1],
            },
        )

    def test_reason_gate_fails_closed_for_unexpected_reason(self):
        rendered = wiki.render_slot(
            "T_SHADOW_WARRIORS",
            self._slot("T_SHADOW_WARRIORS:0", "expression_unverified"),
        )
        self.assertEqual(rendered["status"], "no_annotation")
        self.assertEqual(rendered["reason"], "expression_unverified")
        self.assertIsNone(rendered.get("literal"))

    def test_export_marks_literal_as_placeholder(self):
        payload = self._payload()
        talent = payload["talents"]["T_RUINED_EARTH"]
        self.assertEqual(
            talent["description"],
            "Radius of #slot{T_RUINED_EARTH:2}.",
        )
        self.assertEqual(talent["placeholders"], 1)
        self.assertEqual(talent["layout"], "verified")

    def test_pagegen_substitutes_literal(self):
        payload = self._payload()
        talent = payload["talents"]["T_RUINED_EARTH"]
        self.assertEqual(
            pagegen.render_description(talent, payload["slots"]),
            "Radius of floor(min(60, 22 + (sqrt(Talent Level) - 1) * 23)).",
        )


class Phase6RoutineCarrierSourceReviewTests(unittest.TestCase):
    """P6-3: the 15 routine existing-template carriers from cohort v2."""

    CARRIERS = {
        "T_ARCANE_CUNNING:1": {
            "fragment": "trunc(Cunning * {{cts|20|40|0.75}} / 100)",
            "template": "cts",
            "args": ["20", "40", "0.75"],
            "rounding": "floor",
            "source": (
                "game/modules/tome/data/talents/techniques/"
                "magical-combat.lua:190,191-195"
            ),
        },
        "T_ARCANE_POWER:1": {
            "fragment": "trunc(5 + {{ctspd|10|500}} / 18)",
            "template": "ctspd",
            "args": ["10", "500"],
            "rounding": "floor",
            "source": (
                "game/modules/tome/data/talents/spells/arcane.lua:83,99-102"
            ),
        },
        "T_AUGMENT_DESPAIR:1": {
            "fragment": "max({{ctspd|15|120}}, {{ctmd|15|120}})",
            "template": ["ctspd", "ctmd"],
            "args": [["15", "120"], ["15", "120"]],
            "rounding": None,
            "source": (
                "game/addons/tome-cults/tome-cults/data/talents/demented/"
                "scourge-drake.lua:120,146-149"
            ),
        },
        "T_DARK_TORRENT:1": {
            "fragment": (
                "floor({{cs|Raw Talent Level of Creeping Darkness"
                " + Raw Talent Level of Dark Vision"
                " + Raw Talent Level of Dark Torrent"
                " + Raw Talent Level of Dark Tendrils|5|1|40|20}})"
            ),
            "template": "cs",
            "args": [
                (
                    "Raw Talent Level of Creeping Darkness"
                    " + Raw Talent Level of Dark Vision"
                    " + Raw Talent Level of Dark Torrent"
                    " + Raw Talent Level of Dark Tendrils"
                ),
                "5",
                "1",
                "40",
                "20",
            ],
            "rounding": "floor",
            "source": (
                "game/modules/tome/data/talents/cursed/"
                "darkness.lua:140-153,430-435"
            ),
        },
        "T_FATEBREAKER:1": {
            "fragment": "floor({{cts|5|20}} + {{ctspd|20|350}} / 100)",
            "template": ["cts", "ctspd"],
            "args": [["5", "20"], ["20", "350"]],
            "rounding": "floor",
            "source": (
                "game/addons/tome-cults/tome-cults/data/talents/demented/"
                "calamity.lua:140,155-156"
            ),
        },
        "T_FROM_BELOW_IT_DEVOURS:0": {
            "fragment": "floor({{css|Con|70|800}} * (1 + Talent Level / 5))",
            "template": "css",
            "args": ["Con", "70", "800"],
            "rounding": "floor",
            "source": (
                "game/addons/tome-cults/tome-cults/data/talents/misc/"
                "races.lua:109,173-176"
            ),
        },
        "T_INFECTIOUS_MIASMA:0": {
            "fragment": "max({{ctspd|15|40}}, {{ctmd|15|40}})",
            "template": ["ctspd", "ctmd"],
            "args": [["15", "40"], ["15", "40"]],
            "rounding": None,
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/spells/"
                "undead-drake.lua:78,100-102"
            ),
        },
        "T_MECHARACHNID:0": {
            "fragment": "floor((60 + {{ctstmd|15|450}}) / 7)",
            "template": "ctstmd",
            "args": ["15", "450"],
            "rounding": "floor",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                "mecharachnid.lua:417,485-488; "
                "game/addons/tome-orcs/tome-orcs/superload/mod/class/interface/"
                "Combat.lua:100-105"
            ),
        },
        "T_RAZE:0": {
            "fragment": "max({{ctspd|10|20}}, {{ctmd|10|20}})",
            "template": ["ctspd", "ctmd"],
            "args": [["10", "20"], ["10", "20"]],
            "rounding": None,
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/spells/"
                "undead-drake.lua:29,55-58"
            ),
        },
        "T_SHADOW_CUNNING:1": {
            "fragment": "trunc(Cunning * {{cts|20|40|0.75}} / 100)",
            "template": "cts",
            "args": ["20", "40", "0.75"],
            "rounding": "floor",
            "source": (
                "game/modules/tome/data/talents/cunning/shadow-magic.lua:65-70"
            ),
        },
        "T_SHADOW_FEED:0": {
            "fragment": "{{ctl|1|0.45|0.8}} * (1 + {{cts|2.2|15}} / 100)",
            "template": ["ctl", "cts"],
            "args": [["1", "0.45", "0.8"], ["2.2", "15"]],
            "rounding": None,
            "source": (
                "game/modules/tome/data/talents/cunning/"
                "shadow-magic.lua:84-85,101-105"
            ),
        },
        "T_SMOKE_BOMB:1": {
            "fragment": (
                "ceil(floor({{cs|0.03 * Spellpower * Talent Level|2|0|10|8}}) / 3)"
            ),
            "template": "cs",
            "args": ["0.03 * Spellpower * Talent Level", "2", "0", "10", "8"],
            "rounding": "ceil",
            "source": (
                "game/modules/tome/data/talents/spells/fire-alchemy.lua:61,107-112"
            ),
        },
        "T_SOLAR_WIND:1": {
            "fragment": (
                "floor(100 - 100 / (2 - 1 / (1 + {{ctspd|20|120}} / 100)))"
            ),
            "template": "ctspd",
            "args": ["20", "120"],
            "rounding": "floor",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/celestial/"
                "sol.lua:119-121,135-139"
            ),
        },
        "T_AMPLIFICATION:2": {
            "fragment": (
                "100 * {{cl|Character Level|0|0.5|1|0.2|50}}"
                " * (1 + {{cts|0.15|0.5|0.75}})"
            ),
            "template": ["cl", "cts"],
            "args": [
                ["Character Level", "0", "0.5", "1", "0.2", "50"],
                ["0.15", "0.5", "0.75"],
            ],
            "rounding": None,
            "source": (
                "game/modules/tome/data/talents/psionic/feedback.lua:70-73,87-92; "
                "game/modules/tome/data/talents/misc/misc.lua:112-116"
            ),
        },
        "T_AEGIS:2": {
            "fragment": "100 / (20 + {{ctspd|1|40}})",
            "template": "ctspd",
            "args": ["1", "40"],
            "rounding": None,
            "source": (
                "game/modules/tome/data/talents/spells/aegis.lua:134,171-178"
            ),
        },
    }

    @staticmethod
    def _slot(slot_id, reason_code):
        return {
            "slot_id": slot_id,
            "kind": "numeric",
            "status": "sampled",
            "reason_code": reason_code,
            "transform": [],
            "call": None,
            "arg_values": {},
        }

    @staticmethod
    def _row(talent_id, slot_id):
        return {
            "talent_id": talent_id,
            "name": talent_id,
            "formats": {
                "baseline": [
                    {
                        "ordinal": 1,
                        "format": "Value is %d.",
                        "args": [1.0],
                        "spans": [{"token": "1"}],
                    }
                ]
            },
            "texts": {
                "baseline": {"record": "Value is 1."}
            },
            "slots": [
                {
                    "slot_id": slot_id,
                    "kind": "numeric",
                    "status": "sampled",
                    "reason_code": "no_transform_fit",
                    "format_ordinal": 1,
                    "arg_index": 1,
                    "arg_values": {"baseline": 1.0},
                    "call": None,
                    "transform": [],
                }
            ],
        }

    def test_map_accounts_for_exactly_the_fifteen_targets(self):
        p64 = {
            "T_BERSERKER:1",
            "T_BERSERKER_RAGE:1",
            "T_CRUSHING_HOLD:1",
            "T_DEVICE_MASTERY:1",
            "T_MIND_INJECTION:1",
            "T_TAKE_DOWN:1",
        }
        self.assertEqual(
            set(wiki.SOURCE_REVIEWED_COHORT_V2_CARRIERS),
            set(self.CARRIERS) | p64,
        )
        self.assertEqual(len(wiki.SOURCE_REVIEWED_COHORT_V2_CARRIERS), 21)
        existing = (
            set(wiki.SOURCE_REVIEWED_CARRIERS)
            | set(wiki.SOURCE_REVIEWED_COMPOSITE_CARRIERS)
            | set(wiki.SOURCE_REVIEWED_CTS_CARRIERS)
            | set(wiki.SOURCE_REVIEWED_NESTED_CARRIERS)
            | set(wiki.SOURCE_REVIEWED_F2C_CARRIERS)
        )
        self.assertFalse(set(self.CARRIERS) & existing)

    def test_each_carrier_emits_its_fragment_template_args_rounding_source(self):
        for slot_id, expected in self.CARRIERS.items():
            talent_id = slot_id.split(":", 1)[0]
            reason = (
                "no_source_candidate"
                if slot_id == "T_DARK_TORRENT:1"
                else "expression_unverified"
            )
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, reason)
                )
                self.assertEqual(rendered["status"], "ok")
                self.assertEqual(rendered["fragment"], expected["fragment"])
                self.assertEqual(rendered["template"], expected["template"])
                self.assertEqual(rendered["args"], expected["args"])
                self.assertEqual(rendered["rounding"], expected["rounding"])
                self.assertEqual(rendered["source"], expected["source"])
                self.assertIsNone(rendered.get("literal"))
                self.assertNotIn("<x>", rendered["fragment"])

    def test_pre_verify_reason_also_resolves_every_carrier(self):
        for slot_id in self.CARRIERS:
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id,
                    self._slot(slot_id, "no_transform_fit"),
                )
                self.assertEqual(rendered["status"], "ok")
                self.assertEqual(
                    rendered["fragment"], self.CARRIERS[slot_id]["fragment"]
                )

    def test_foreign_reason_fails_closed_for_every_carrier(self):
        for slot_id in self.CARRIERS:
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id,
                    self._slot(slot_id, "conditional_value"),
                )
                self.assertEqual(rendered["status"], "no_annotation")
                self.assertEqual(rendered["reason"], "conditional_value")
                self.assertIsNone(rendered.get("fragment"))
                self.assertIsNone(rendered.get("source"))

    def test_exact_slot_id_is_required_for_every_carrier(self):
        for slot_id in self.CARRIERS:
            talent_id = slot_id.split(":", 1)[0]
            reason = (
                "no_source_candidate"
                if slot_id == "T_DARK_TORRENT:1"
                else "expression_unverified"
            )
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id,
                    self._slot(talent_id + ":9", reason),
                )
                self.assertEqual(rendered["status"], "no_annotation")
                self.assertIsNone(rendered.get("fragment"))
                self.assertIsNone(rendered.get("source"))

    def test_dark_torrent_correlated_unstable_call_emits_carrier(self):
        slot = {
            "slot_id": "T_DARK_TORRENT:1",
            "kind": "numeric",
            "status": "correlated",
            "call": {"fn": "combatScale", "kind": "primitive", "ordinal": 2},
            "call_args": [2, 5, 1, 40, 20],
            "call_args_stable": False,
            "call_args_unstable": [0],
            "transform": ["identity"],
            "arg_values": {},
        }
        rendered = wiki.render_slot("T_DARK_TORRENT", slot)
        self.assertEqual(rendered["status"], "ok")
        self.assertEqual(
            rendered["fragment"], self.CARRIERS["T_DARK_TORRENT:1"]["fragment"]
        )

    def test_dark_torrent_stable_call_does_not_use_reviewed_carrier(self):
        slot = {
            "slot_id": "T_DARK_TORRENT:1",
            "kind": "numeric",
            "status": "correlated",
            "call": {"fn": "combatScale", "kind": "primitive", "ordinal": 2},
            "call_args": [2, 5, 1, 40, 20],
            "call_args_stable": True,
            "transform": ["identity"],
            "arg_values": {},
        }
        rendered = wiki.render_slot("T_DARK_TORRENT", slot)
        self.assertNotEqual(rendered["status"], "ok")
        self.assertIn("<x>", rendered.get("fragment") or "")

    def test_arcane_power_sustained_snapshot_note_stays_out_of_fragment(self):
        rendered = wiki.render_slot(
            "T_ARCANE_POWER",
            self._slot("T_ARCANE_POWER:1", "expression_unverified"),
        )
        self.assertEqual(rendered["status"], "ok")
        self.assertNotIn("display_resist", rendered["fragment"])
        notes = rendered["notes"]
        self.assertEqual(len(notes), 1)
        note = notes[0]
        self.assertEqual(note["kind"], "state_dependent")
        self.assertEqual(note["source"], "source_reviewed")
        self.assertIn("display_resist", note["text"])
        self.assertIn("arcane.lua:87-88", note["source_ref"])

    def test_existing_ok_siblings_and_prior_carriers_are_unchanged(self):
        arcane = wiki.render_slot(
            "T_ARCANE_CUNNING",
            {
                "slot_id": "T_ARCANE_CUNNING:0",
                "kind": "numeric",
                "status": "correlated",
                "call": {
                    "fn": "combatTalentScale",
                    "kind": "primitive",
                    "ordinal": 1,
                },
                "call_args": ["T_ARCANE_CUNNING", 20, 40, 0.75],
                "call_args_stable": True,
                "transform": ["identity"],
                "arg_values": {},
            },
        )
        self.assertEqual(arcane["status"], "ok")
        self.assertEqual(arcane["fragment"], "{{cts|20|40|0.75}}")
        torrent = wiki.render_slot(
            "T_DARK_TORRENT",
            {
                "slot_id": "T_DARK_TORRENT:0",
                "kind": "numeric",
                "status": "correlated",
                "call": {
                    "fn": "combatTalentMindDamage",
                    "kind": "primitive",
                    "ordinal": 1,
                },
                "call_args": ["T_DARK_TORRENT", 0, 280],
                "call_args_stable": True,
                "transform": ["identity"],
                "arg_values": {},
            },
        )
        self.assertEqual(torrent["status"], "ok")
        self.assertEqual(torrent["fragment"], "{{ctmd|0|280}}")
        self.assertEqual(len(wiki.SOURCE_REVIEWED_CARRIERS), 3)
        self.assertEqual(len(wiki.SOURCE_REVIEWED_COMPOSITE_CARRIERS), 4)
        self.assertEqual(len(wiki.SOURCE_REVIEWED_CTS_CARRIERS), 5)
        self.assertEqual(len(wiki.SOURCE_REVIEWED_NESTED_CARRIERS), 2)
        self.assertEqual(len(wiki.SOURCE_REVIEWED_F2C_CARRIERS), 5)

    def test_export_marks_carrier_and_pagegen_substitutes_each_page(self):
        for slot_id, expected in self.CARRIERS.items():
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                row = self._row(talent_id, slot_id)
                payload = export.build_export([row], [talent_id])
                talent = payload["talents"][talent_id]
                self.assertEqual(talent["layout"], "verified")
                self.assertEqual(talent["placeholders"], 1)
                self.assertEqual(
                    talent["description"], f"Value is #slot{{{slot_id}}}."
                )
                self.assertEqual(
                    pagegen.render_description(talent, payload["slots"]),
                    f"Value is {expected['fragment']}.",
                )


class Phase7RoutineCarrierSourceReviewTests(unittest.TestCase):
    """P7-3: the 12 routine existing-template carriers from cohort v3."""

    CARRIERS = {
        "T_BIOFEEDBACK:3": {
            "reason": "expression_unverified",
            "fragment": (
                "10 * min(1, {{ctl|0.1|0.85|0.5}})"
                " * {{cs|Willpower * Talent Level|0|0|2.5|500|0.75}}"
            ),
            "template": ["ctl", "cs"],
            "args": [
                ["0.1", "0.85", "0.5"],
                ["Willpower * Talent Level", "0", "0", "2.5", "500", "0.75"],
            ],
            "rounding": None,
            "source": (
                "game/modules/tome/data/talents/psionic/feedback.lua:27-36; "
                "game/modules/tome/class/interface/Combat.lua:1505-1511,1606-1621"
            ),
        },
        "T_BULLSEYE:2": {
            "reason": "ambiguous_call",
            "fragment": "floor({{ctl|5|2|4.5}})",
            "template": "ctl",
            "args": ["5", "2", "4.5"],
            "rounding": "floor",
            "source": (
                "game/modules/tome/data/talents/techniques/archery.lua:672,701-706"
            ),
        },
        "T_CALL_OF_THE_CRYPT:1": {
            "reason": "expression_unverified",
            "fragment": "max(1, Character Level + {{cs|Talent Level|-6|0.9|2|5}})",
            "template": "cs",
            "args": ["Talent Level", "-6", "0.9", "2", "5"],
            "rounding": "floor",
            "source": (
                "game/modules/tome/data/talents/spells/master-of-bones.lua:"
                "180-212,278-285"
            ),
        },
        "T_DARK_TENDRILS:2": {
            "reason": "no_source_candidate",
            "fragment": (
                "floor({{cs|Raw Talent Level of Creeping Darkness"
                " + Raw Talent Level of Dark Vision"
                " + Raw Talent Level of Dark Torrent"
                " + Raw Talent Level of Dark Tendrils|5|1|40|20}})"
            ),
            "template": "cs",
            "args": [
                (
                    "Raw Talent Level of Creeping Darkness"
                    " + Raw Talent Level of Dark Vision"
                    " + Raw Talent Level of Dark Torrent"
                    " + Raw Talent Level of Dark Tendrils"
                ),
                "5",
                "1",
                "40",
                "20",
            ],
            "rounding": "floor",
            "source": (
                "game/modules/tome/data/talents/cursed/darkness.lua:140-153,473-478"
            ),
        },
        "T_DIRGE_ACOLYTE:0": {
            "reason": "expression_unverified",
            "fragment": "floor({{cts|2|6|0.75}} * sqrt(Character Level))",
            "template": "cts",
            "args": ["2", "6", "0.75"],
            "rounding": "floor",
            "source": (
                "game/modules/tome/data/talents/celestial/dirge.lua:63,248-260"
            ),
        },
        "T_FIRE_DRAKE:0": {
            "reason": "expression_unverified",
            "fragment": "floor({{cs|Talent Level|2|0|7|5}}) + Resilience",
            "template": "cs",
            "args": ["Talent Level", "2", "0", "7", "5"],
            "rounding": "floor",
            "source": (
                "game/modules/tome/data/talents/gifts/summon-distance.lua:822,896-902; "
                "game/modules/tome/data/talents/gifts/summon-augmentation.lua:135"
            ),
        },
        "T_HYDRA:0": {
            "reason": "expression_unverified",
            "fragment": "floor({{cs|Talent Level|5|0|10|5}}) + Resilience",
            "template": "cs",
            "args": ["Talent Level", "5", "0", "10", "5"],
            "rounding": "floor",
            "source": (
                "game/modules/tome/data/talents/gifts/summon-distance.lua:543,617-623; "
                "game/modules/tome/data/talents/gifts/summon-augmentation.lua:135"
            ),
        },
        "T_JELLY:0": {
            "reason": "expression_unverified",
            "fragment": "floor({{cs|Talent Level|5|0|10|5}}) + Resilience",
            "template": "cs",
            "args": ["Talent Level", "5", "0", "10", "5"],
            "rounding": "floor",
            "source": (
                "game/modules/tome/data/talents/gifts/summon-melee.lua:219,296-302; "
                "game/modules/tome/data/talents/gifts/summon-augmentation.lua:135"
            ),
        },
        "T_STOP:2": {
            "reason": "expression_unverified",
            "fragment": "max(1, ceil(floor(ceil({{cts|2.3|4.3}}) * PM) * Extension))",
            "template": "cts",
            "args": ["2.3", "4.3"],
            "rounding": None,
            "source": (
                "game/modules/tome/data/talents/chronomancy/stasis.lua:87,112-118; "
                "game/modules/tome/data/talents/chronomancy/chronomancer.lua:188-202"
            ),
        },
        "T_TAKE_A_BITE:0": {
            "reason": "expression_unverified",
            "fragment": (
                "max({{css|Str|50|150}}, {{css|Dex|50|150}},"
                " {{css|Mag|50|150}})"
            ),
            "template": ["css", "css", "css"],
            "args": [
                ["Str", "50", "150"],
                ["Dex", "50", "150"],
                ["Mag", "50", "150"],
            ],
            "rounding": None,
            "source": (
                "game/addons/tome-cults/tome-cults/data/talents/misc/"
                "races.lua:381,407-412; "
                "game/modules/tome/class/interface/Combat.lua:1574-1594"
            ),
        },
        "T_TRAP_LAUNCHER:1": {
            "reason": "expression_unverified",
            "fragment": "(1 - {{cl|Talent Level|0.5|1|0|0.8|5}}) * 100",
            "template": "cl",
            "args": ["Talent Level", "0.5", "1", "0", "0.8", "5"],
            "rounding": None,
            "source": (
                "game/modules/tome/data/talents/cunning/traps.lua:762-766; "
                "game/modules/tome/class/interface/Combat.lua:1521-1534"
            ),
        },
        "T_TURTLE:0": {
            "reason": "expression_unverified",
            "fragment": "floor({{cs|Talent Level|5|0|10|5}}) + Resilience",
            "template": "cs",
            "args": ["Talent Level", "5", "0", "10", "5"],
            "rounding": "floor",
            "source": (
                "game/modules/tome/data/talents/gifts/summon-utility.lua:119,207-213; "
                "game/modules/tome/data/talents/gifts/summon-augmentation.lua:135"
            ),
        },
    }

    FORMAT_CASES = {
        "T_BIOFEEDBACK:3": ("%0.2f%%", "1.00", "Value is 1.00%.", "%"),
        "T_BULLSEYE:2": ("%d", "1", "Value is 1.", ""),
        "T_CALL_OF_THE_CRYPT:1": ("%d", "1", "Value is 1.", ""),
        "T_DARK_TENDRILS:2": ("%d%%", "1", "Value is 1%.", "%"),
        "T_DIRGE_ACOLYTE:0": ("%d", "1", "Value is 1.", ""),
        "T_FIRE_DRAKE:0": ("%d", "1", "Value is 1.", ""),
        "T_HYDRA:0": ("%d", "1", "Value is 1.", ""),
        "T_JELLY:0": ("%d", "1", "Value is 1.", ""),
        "T_STOP:2": ("%d", "1", "Value is 1.", ""),
        "T_TAKE_A_BITE:0": ("%d%%", "1", "Value is 1%.", "%"),
        "T_TRAP_LAUNCHER:1": ("%d%%", "1", "Value is 1%.", "%"),
        "T_TURTLE:0": ("%d", "1", "Value is 1.", ""),
    }

    @staticmethod
    def _slot(slot_id, reason_code):
        return {
            "slot_id": slot_id,
            "kind": "numeric",
            "status": "sampled",
            "reason_code": reason_code,
            "transform": [],
            "call": None,
            "arg_values": {},
        }

    @staticmethod
    def _row(
        talent_id, slot_id, directive, token, record_text, reason, value=0.0
    ):
        return {
            "talent_id": talent_id,
            "name": talent_id,
            "formats": {
                "baseline": [
                    {
                        "ordinal": 1,
                        "format": "Value is " + directive + ".",
                        "args": [value],
                        "spans": [{"token": token}],
                    }
                ]
            },
            "texts": {"baseline": {"record": record_text}},
            "slots": [
                {
                    "slot_id": slot_id,
                    "kind": "numeric",
                    "status": "sampled",
                    "reason_code": reason,
                    "format_ordinal": 1,
                    "arg_index": 1,
                    "arg_values": {"baseline": value},
                    "call": None,
                    "transform": [],
                }
            ],
        }

    def test_map_accounts_for_exactly_the_twelve_targets(self):
        p74 = {
            "T_BLOODSTAR:2",
            "T_SKIRMISHER_PACE_YOURSELF:1",
            "T_TRAINED_REACTIONS:2",
            "T_TRAP_PRIMING:3",
        }
        self.assertEqual(
            set(wiki.SOURCE_REVIEWED_COHORT_V3_CARRIERS),
            set(self.CARRIERS) | p74,
        )
        self.assertEqual(len(wiki.SOURCE_REVIEWED_COHORT_V3_CARRIERS), 16)
        self.assertFalse(
            set(self.CARRIERS)
            & (
                set(wiki.SOURCE_REVIEWED_COHORT_V2_CARRIERS)
                | set(wiki.SOURCE_REVIEWED_CARRIERS)
                | set(wiki.SOURCE_REVIEWED_COMPOSITE_CARRIERS)
                | set(wiki.SOURCE_REVIEWED_CTS_CARRIERS)
                | set(wiki.SOURCE_REVIEWED_PM_EXTENSION_CARRIERS)
            )
        )

    def test_each_carrier_emits_fragment_template_args_rounding_source(self):
        for slot_id, expected in self.CARRIERS.items():
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, expected["reason"])
                )
                self.assertEqual(rendered["status"], "ok")
                self.assertEqual(rendered["fragment"], expected["fragment"])
                self.assertEqual(rendered["template"], expected["template"])
                self.assertEqual(rendered["args"], expected["args"])
                self.assertEqual(rendered["rounding"], expected["rounding"])
                self.assertEqual(rendered["source"], expected["source"])
                self.assertIsNone(rendered.get("literal"))
                self.assertIsNone(rendered.get("reason"))
                self.assertNotIn("<x>", rendered["fragment"])

    def test_parameter_order_and_symbols_match_templates(self):
        for slot_id, expected in self.CARRIERS.items():
            fragment = expected["fragment"]
            with self.subTest(slot=slot_id):
                if slot_id == "T_BIOFEEDBACK:3":
                    # ctl positional order: limit, low, high.
                    self.assertIn("{{ctl|0.1|0.85|0.5}}", fragment)
                if slot_id in {
                    "T_FIRE_DRAKE:0",
                    "T_HYDRA:0",
                    "T_JELLY:0",
                    "T_TURTLE:0",
                }:
                    self.assertTrue(fragment.endswith(" + Resilience"))
                    self.assertFalse(fragment.endswith("- 1"))
                if slot_id == "T_STOP:2":
                    self.assertEqual(
                        fragment,
                        "max(1, ceil(floor(ceil({{cts|2.3|4.3}}) * PM) * Extension))",
                    )
                if slot_id == "T_DARK_TENDRILS:2":
                    torrent = wiki.SOURCE_REVIEWED_COHORT_V2_CARRIERS[
                        "T_DARK_TORRENT:1"
                    ]
                    self.assertEqual(fragment, torrent["fragment"])
                    self.assertEqual(expected["args"], torrent["args"])
                if slot_id == "T_CALL_OF_THE_CRYPT:1":
                    assemble = wiki.SOURCE_REVIEWED_CARRIERS["T_ASSEMBLE:0"]
                    self.assertEqual(fragment, assemble["fragment"])
                    self.assertEqual(expected["args"], assemble["args"])
                if slot_id == "T_DIRGE_ACOLYTE:0":
                    famine = wiki.SOURCE_REVIEWED_CTS_CARRIERS[
                        "T_DIRGE_OF_FAMINE:0"
                    ]
                    self.assertEqual(fragment, famine["fragment"])
                    self.assertEqual(expected["args"], famine["args"])

    def test_pre_verify_reason_also_resolves_every_expression_carrier(self):
        for slot_id in self.CARRIERS:
            if slot_id == "T_BULLSEYE:2":
                continue
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, "no_transform_fit")
                )
                self.assertEqual(rendered["status"], "ok")
                self.assertEqual(
                    rendered["fragment"], self.CARRIERS[slot_id]["fragment"]
                )

    def test_foreign_reason_fails_closed_for_every_carrier(self):
        for slot_id in self.CARRIERS:
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, "conditional_value")
                )
                self.assertEqual(rendered["status"], "no_annotation")
                self.assertEqual(rendered["reason"], "conditional_value")
                self.assertIsNone(rendered.get("fragment"))
                self.assertIsNone(rendered.get("source"))

    def test_exact_slot_id_is_required_for_every_carrier(self):
        for slot_id, expected in self.CARRIERS.items():
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id,
                    self._slot(talent_id + ":9", expected["reason"]),
                )
                self.assertNotEqual(rendered["status"], "ok")
                self.assertNotEqual(
                    rendered.get("fragment"), expected["fragment"]
                )
                if rendered.get("reason") is not None:
                    self.assertEqual(rendered["reason"], expected["reason"])

    def test_existing_ok_slots_are_not_overridden(self):
        for slot_id in self.CARRIERS:
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, "ok")
                )
                self.assertEqual(rendered["status"], "no_annotation")
                self.assertEqual(rendered["reason"], "ok")
                self.assertIsNone(rendered.get("fragment"))
                self.assertIsNone(rendered.get("source"))

    def test_dark_tendrils_correlated_unstable_call_emits(self):
        slot = {
            "slot_id": "T_DARK_TENDRILS:2",
            "kind": "numeric",
            "status": "correlated",
            "call": {"fn": "combatScale", "kind": "primitive", "ordinal": 3},
            "call_args": [2, 5, 1, 40, 20],
            "call_args_stable": False,
            "call_args_unstable": [0],
            "transform": ["identity"],
            "arg_values": {},
        }
        rendered = wiki.render_slot("T_DARK_TENDRILS", slot)
        self.assertEqual(rendered["status"], "ok")
        self.assertEqual(
            rendered["fragment"], self.CARRIERS["T_DARK_TENDRILS:2"]["fragment"]
        )

    def test_dark_tendrils_stable_call_does_not_use_reviewed_carrier(self):
        slot = {
            "slot_id": "T_DARK_TENDRILS:2",
            "kind": "numeric",
            "status": "correlated",
            "call": {"fn": "combatScale", "kind": "primitive", "ordinal": 3},
            "call_args": [2, 5, 1, 40, 20],
            "call_args_stable": True,
            "transform": ["identity"],
            "arg_values": {},
        }
        rendered = wiki.render_slot("T_DARK_TENDRILS", slot)
        self.assertNotEqual(rendered["status"], "ok")
        self.assertNotEqual(
            rendered.get("fragment"),
            self.CARRIERS["T_DARK_TENDRILS:2"]["fragment"],
        )
        self.assertIn("<x>", rendered.get("fragment") or "")

    def test_other_correlated_slots_are_not_overridden(self):
        for slot_id, expected in self.CARRIERS.items():
            if slot_id == "T_DARK_TENDRILS:2":
                continue
            talent_id = slot_id.split(":", 1)[0]
            slot = {
                "slot_id": slot_id,
                "kind": "numeric",
                "status": "correlated",
                "call": {"fn": "getTalentLevel", "kind": "observation"},
                "arg_values": {"effective-1": 1.0, "effective-5": 5.0},
                "transform": [],
            }
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(talent_id, slot)
                self.assertNotEqual(
                    rendered.get("fragment"), expected["fragment"]
                )
                self.assertNotEqual(rendered.get("source"), expected["source"])

    def test_export_pages_substitute_each_fragment_with_display_format(self):
        for slot_id, expected in self.CARRIERS.items():
            talent_id = slot_id.split(":", 1)[0]
            directive, token, record_text, suffix = self.FORMAT_CASES[slot_id]
            with self.subTest(slot=slot_id):
                row = self._row(
                    talent_id,
                    slot_id,
                    directive,
                    token,
                    record_text,
                    expected["reason"],
                    value=1.0,
                )
                payload = export.build_export([row], [talent_id])
                talent = payload["talents"][talent_id]
                self.assertEqual(talent["layout"], "verified")
                self.assertEqual(talent["placeholders"], 1)
                self.assertEqual(
                    talent["description"], f"Value is #slot{{{slot_id}}}{suffix}."
                )
                self.assertEqual(
                    pagegen.render_description(talent, payload["slots"]),
                    f"Value is {expected['fragment']}{suffix}.",
                )

    def test_prior_carrier_maps_are_unchanged(self):
        self.assertEqual(len(wiki.SOURCE_REVIEWED_CARRIERS), 3)
        self.assertEqual(len(wiki.SOURCE_REVIEWED_COMPOSITE_CARRIERS), 4)
        self.assertEqual(len(wiki.SOURCE_REVIEWED_CTS_CARRIERS), 5)
        self.assertEqual(len(wiki.SOURCE_REVIEWED_PM_EXTENSION_CARRIERS), 10)
        self.assertEqual(len(wiki.SOURCE_REVIEWED_COHORT_V2_CARRIERS), 21)


class Phase8RoutineCarrierSourceReviewTests(unittest.TestCase):
    """P8-3: the 12 routine existing-template carriers from cohort v4."""

    CARRIERS = {
        "T_AUGMENTATION:1": {
            "reason": "expression_unverified",
            "fragment": "ceil({{cts|0.1|0.3}} * Willpower)",
            "template": "cts",
            "args": ["0.1", "0.3"],
            "rounding": "ceil",
            "source": (
                "game/modules/tome/data/talents/psionic/psi-fighting.lua:"
                "78,81-82,104-110"
            ),
        },
        "T_AUGMENTATION:2": {
            "reason": "expression_unverified",
            "fragment": "ceil({{cts|0.1|0.3}} * Cunning)",
            "template": "cts",
            "args": ["0.1", "0.3"],
            "rounding": "ceil",
            "source": (
                "game/modules/tome/data/talents/psionic/psi-fighting.lua:"
                "78,81-82,104-110"
            ),
        },
        "T_CALL_OF_THE_MAUSOLEUM:1": {
            "reason": "expression_unverified",
            "fragment": "max(1, Character Level + {{cs|Talent Level|-6|0.9|2|5}})",
            "template": "cs",
            "args": ["Talent Level", "-6", "0.9", "2", "5"],
            "rounding": "floor",
            "source": (
                "game/modules/tome/data/talents/spells/master-of-flesh.lua:134,242"
            ),
        },
        "T_DARK_VISION:2": {
            "reason": "no_source_candidate",
            "fragment": (
                "floor({{cs|Raw Talent Level of Creeping Darkness"
                " + Raw Talent Level of Dark Vision"
                " + Raw Talent Level of Dark Torrent"
                " + Raw Talent Level of Dark Tendrils|5|1|40|20}})"
            ),
            "template": "cs",
            "args": [
                (
                    "Raw Talent Level of Creeping Darkness"
                    " + Raw Talent Level of Dark Vision"
                    " + Raw Talent Level of Dark Torrent"
                    " + Raw Talent Level of Dark Tendrils"
                ),
                "5",
                "1",
                "40",
                "20",
            ],
            "rounding": "floor",
            "source": (
                "game/modules/tome/data/talents/cursed/darkness.lua:140-153,374-376"
            ),
        },
        "T_DECAYING_GROUNDS:1": {
            "reason": "expression_unverified",
            "fragment": "max({{ctspd|15|40}}, {{ctmd|15|40}})",
            "template": ["ctspd", "ctmd"],
            "args": [["15", "40"], ["15", "40"]],
            "rounding": None,
            "source": (
                "game/addons/tome-cults/tome-cults/data/talents/demented/"
                "scourge-drake.lua:79,100-103; "
                "game/modules/tome/data/talents.lua:100-142"
            ),
        },
        "T_DREAD:0": {
            "reason": "expression_unverified",
            "fragment": "max(1, Character Level + {{cs|Talent Level|-6|0.9|2|5}})",
            "template": "cs",
            "args": ["Talent Level", "-6", "0.9", "2", "5"],
            "rounding": "floor",
            "source": (
                "game/modules/tome/data/talents/spells/dreadmaster.lua:"
                "122,156-165; game/modules/tome/data/talents.lua:92-94"
            ),
        },
        "T_EXPLOSIVE_SHOT:12": {
            "reason": "ambiguous_call",
            "fragment": "{{ctl|4|1|2.5}}",
            "template": "ctl",
            "args": ["4", "1", "2.5"],
            "rounding": None,
            "source": (
                "game/modules/tome/data/talents/techniques/munitions.lua:302,379-393"
            ),
        },
        "T_ILLUMINATION:0": {
            "reason": "ambiguous_composition",
            "fragment": "ceil(15 + {{ctspd|1|100}})",
            "template": "ctspd",
            "args": ["1", "100"],
            "rounding": "ceil",
            "source": (
                "game/modules/tome/data/talents/celestial/radiance.lua:171,179-184"
            ),
        },
        "T_MINOTAUR:0": {
            "reason": "expression_unverified",
            "fragment": "floor({{cs|Talent Level|2|0|7|5}}) + Resilience",
            "template": "cs",
            "args": ["Talent Level", "2", "0", "7", "5"],
            "rounding": "floor",
            "source": (
                "game/modules/tome/data/talents/gifts/summon-melee.lua:339,411-417; "
                "game/modules/tome/data/talents/gifts/summon-augmentation.lua:135"
            ),
        },
        "T_PREDATOR:3": {
            "reason": "transform_unsupported",
            "fragment": "{{cts|0.09|0.6}} * 50",
            "template": "cts",
            "args": ["0.09", "0.6"],
            "rounding": None,
            "source": (
                "game/modules/tome/data/talents/cursed/predator.lua:33,35,57"
            ),
        },
        "T_STONE_VINES:4": {
            "reason": "ambiguous_composition",
            "fragment": "floor({{cts|4.5|6.5}}) + 4",
            "template": "cts",
            "args": ["4.5", "6.5"],
            "rounding": "floor",
            "source": (
                "game/modules/tome/data/talents/gifts/earthen-vines.lua:"
                "30,31,52,66-74"
            ),
        },
        "T_UPGRADE:2": {
            "reason": "expression_unverified",
            "fragment": "100 + 3 * floor({{cts|20|100}})",
            "template": "cts",
            "args": ["20", "100"],
            "rounding": "floor",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                "turrets.lua:717,727-734"
            ),
        },
    }

    FORMAT_CASES = {
        "T_AUGMENTATION:1": ("%d", "1", "Value is 1.", ""),
        "T_AUGMENTATION:2": ("%d", "1", "Value is 1.", ""),
        "T_CALL_OF_THE_MAUSOLEUM:1": ("%d", "1", "Value is 1.", ""),
        "T_DARK_VISION:2": ("%d%%", "1", "Value is 1%.", "%"),
        "T_DECAYING_GROUNDS:1": ("%0.2f", "1.00", "Value is 1.00.", ""),
        "T_DREAD:0": ("%d", "1", "Value is 1.", ""),
        "T_EXPLOSIVE_SHOT:12": ("%d", "1", "Value is 1.", ""),
        "T_ILLUMINATION:0": ("%d", "1", "Value is 1.", ""),
        "T_MINOTAUR:0": ("%d", "1", "Value is 1.", ""),
        "T_PREDATOR:3": ("%d", "1", "Value is 1.", ""),
        "T_STONE_VINES:4": ("%d", "1", "Value is 1.", ""),
        "T_UPGRADE:2": ("%d%%", "1", "Value is 1%.", "%"),
    }

    @staticmethod
    def _slot(slot_id, reason_code):
        return {
            "slot_id": slot_id,
            "kind": "numeric",
            "status": "sampled",
            "reason_code": reason_code,
            "transform": [],
            "call": None,
            "arg_values": {},
        }

    @staticmethod
    def _row(
        talent_id, slot_id, directive, token, record_text, reason, value=0.0
    ):
        return {
            "talent_id": talent_id,
            "name": talent_id,
            "formats": {
                "baseline": [
                    {
                        "ordinal": 1,
                        "format": "Value is " + directive + ".",
                        "args": [value],
                        "spans": [{"token": token}],
                    }
                ]
            },
            "texts": {"baseline": {"record": record_text}},
            "slots": [
                {
                    "slot_id": slot_id,
                    "kind": "numeric",
                    "status": "sampled",
                    "reason_code": reason,
                    "format_ordinal": 1,
                    "arg_index": 1,
                    "arg_values": {"baseline": value},
                    "call": None,
                    "transform": [],
                }
            ],
        }

    def test_map_accounts_for_exactly_the_twelve_targets(self):
        self.assertEqual(
            set(wiki.SOURCE_REVIEWED_COHORT_V4_CARRIERS),
            set(self.CARRIERS),
        )
        self.assertEqual(len(wiki.SOURCE_REVIEWED_COHORT_V4_CARRIERS), 12)
        self.assertFalse(
            set(self.CARRIERS)
            & (
                set(wiki.SOURCE_REVIEWED_COHORT_V2_CARRIERS)
                | set(wiki.SOURCE_REVIEWED_COHORT_V3_CARRIERS)
                | set(wiki.SOURCE_REVIEWED_CARRIERS)
                | set(wiki.SOURCE_REVIEWED_COMPOSITE_CARRIERS)
                | set(wiki.SOURCE_REVIEWED_CTS_CARRIERS)
                | set(wiki.SOURCE_REVIEWED_PM_EXTENSION_CARRIERS)
            )
        )

    def test_each_carrier_emits_fragment_template_args_rounding_source(self):
        for slot_id, expected in self.CARRIERS.items():
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, expected["reason"])
                )
                self.assertEqual(rendered["status"], "ok")
                self.assertEqual(rendered["fragment"], expected["fragment"])
                self.assertEqual(rendered["template"], expected["template"])
                self.assertEqual(rendered["args"], expected["args"])
                self.assertEqual(rendered["rounding"], expected["rounding"])
                self.assertEqual(rendered["source"], expected["source"])
                self.assertIsNone(rendered.get("literal"))
                self.assertIsNone(rendered.get("reason"))
                self.assertNotIn("<x>", rendered["fragment"])

    def test_parameter_order_and_symbols_match_templates(self):
        for slot_id, expected in self.CARRIERS.items():
            fragment = expected["fragment"]
            with self.subTest(slot=slot_id):
                if slot_id in ("T_CALL_OF_THE_MAUSOLEUM:1", "T_DREAD:0"):
                    crypt = wiki.SOURCE_REVIEWED_COHORT_V3_CARRIERS[
                        "T_CALL_OF_THE_CRYPT:1"
                    ]
                    self.assertEqual(fragment, crypt["fragment"])
                    self.assertEqual(expected["args"], crypt["args"])
                if slot_id == "T_DARK_VISION:2":
                    torrent = wiki.SOURCE_REVIEWED_COHORT_V2_CARRIERS[
                        "T_DARK_TORRENT:1"
                    ]
                    self.assertEqual(fragment, torrent["fragment"])
                    self.assertEqual(expected["args"], torrent["args"])
                if slot_id == "T_DECAYING_GROUNDS:1":
                    miasma = wiki.SOURCE_REVIEWED_COHORT_V2_CARRIERS[
                        "T_INFECTIOUS_MIASMA:0"
                    ]
                    self.assertEqual(fragment, miasma["fragment"])
                    self.assertEqual(expected["template"], miasma["template"])
                    self.assertEqual(expected["args"], miasma["args"])
                if slot_id.startswith("T_AUGMENTATION:"):
                    self.assertIn("{{cts|0.1|0.3}}", fragment)
                    stat = "Willpower" if slot_id.endswith(":1") else "Cunning"
                    self.assertTrue(fragment.endswith(f"* {stat})"))
                if slot_id == "T_MINOTAUR:0":
                    self.assertTrue(fragment.endswith("+ Resilience"))
                    self.assertNotIn("- 1", fragment)
                if slot_id == "T_PREDATOR:3":
                    self.assertEqual(fragment, "{{cts|0.09|0.6}} * 50")
                    self.assertNotIn(",", fragment)
                if slot_id == "T_STONE_VINES:4":
                    self.assertEqual(fragment, "floor({{cts|4.5|6.5}}) + 4")
                    self.assertNotIn("{{cts|5|9}}", fragment)
                if slot_id == "T_UPGRADE:2":
                    self.assertIn("floor({{cts|20|100}})", fragment)
                if slot_id == "T_ILLUMINATION:0":
                    self.assertTrue(fragment.startswith("ceil(15 + "))
                if slot_id == "T_EXPLOSIVE_SHOT:12":
                    self.assertEqual(fragment, "{{ctl|4|1|2.5}}")

    def test_pre_verify_reason_also_resolves_expression_carriers(self):
        for slot_id, expected in self.CARRIERS.items():
            if expected["reason"] not in (
                "expression_unverified",
                "no_source_candidate",
            ):
                continue
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, "no_transform_fit")
                )
                self.assertEqual(rendered["status"], "ok")
                self.assertEqual(rendered["fragment"], expected["fragment"])

    def test_foreign_reason_fails_closed_for_every_carrier(self):
        for slot_id in self.CARRIERS:
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, "conditional_value")
                )
                self.assertEqual(rendered["status"], "no_annotation")
                self.assertEqual(rendered["reason"], "conditional_value")
                self.assertIsNone(rendered.get("fragment"))
                self.assertIsNone(rendered.get("source"))

    def test_exact_slot_id_is_required_for_every_carrier(self):
        for slot_id, expected in self.CARRIERS.items():
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id,
                    self._slot(talent_id + ":9", expected["reason"]),
                )
                self.assertNotEqual(rendered["status"], "ok")
                self.assertNotEqual(
                    rendered.get("fragment"), expected["fragment"]
                )
                if rendered.get("reason") is not None:
                    self.assertEqual(rendered["reason"], expected["reason"])

    def test_existing_ok_slots_are_not_overridden(self):
        for slot_id in self.CARRIERS:
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, "ok")
                )
                self.assertEqual(rendered["status"], "no_annotation")
                self.assertEqual(rendered["reason"], "ok")
                self.assertIsNone(rendered.get("fragment"))
                self.assertIsNone(rendered.get("source"))

    def test_dark_vision_correlated_unstable_call_emits(self):
        slot = {
            "slot_id": "T_DARK_VISION:2",
            "kind": "numeric",
            "status": "correlated",
            "call": {"fn": "combatScale", "kind": "primitive", "ordinal": 2},
            "call_args": [2, 5, 1, 40, 20],
            "call_args_stable": False,
            "call_args_unstable": [0],
            "transform": ["identity"],
            "arg_values": {},
        }
        rendered = wiki.render_slot("T_DARK_VISION", slot)
        self.assertEqual(rendered["status"], "ok")
        self.assertEqual(
            rendered["fragment"], self.CARRIERS["T_DARK_VISION:2"]["fragment"]
        )

    def test_dark_vision_stable_call_does_not_use_reviewed_carrier(self):
        slot = {
            "slot_id": "T_DARK_VISION:2",
            "kind": "numeric",
            "status": "correlated",
            "call": {"fn": "combatScale", "kind": "primitive", "ordinal": 2},
            "call_args": [2, 5, 1, 40, 20],
            "call_args_stable": True,
            "transform": ["identity"],
            "arg_values": {},
        }
        rendered = wiki.render_slot("T_DARK_VISION", slot)
        self.assertNotEqual(rendered["status"], "ok")
        self.assertNotEqual(
            rendered.get("fragment"),
            self.CARRIERS["T_DARK_VISION:2"]["fragment"],
        )
        self.assertIn("<x>", rendered.get("fragment") or "")

    def test_other_correlated_slots_are_not_overridden(self):
        for slot_id, expected in self.CARRIERS.items():
            if slot_id == "T_DARK_VISION:2":
                continue
            talent_id = slot_id.split(":", 1)[0]
            slot = {
                "slot_id": slot_id,
                "kind": "numeric",
                "status": "correlated",
                "call": {"fn": "getTalentLevel", "kind": "observation"},
                "arg_values": {"effective-1": 1.0, "effective-5": 5.0},
                "transform": [],
            }
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(talent_id, slot)
                self.assertNotEqual(
                    rendered.get("fragment"), expected["fragment"]
                )
                self.assertNotEqual(rendered.get("source"), expected["source"])

    def test_export_pages_substitute_each_fragment_with_display_format(self):
        for slot_id, expected in self.CARRIERS.items():
            talent_id = slot_id.split(":", 1)[0]
            directive, token, record_text, suffix = self.FORMAT_CASES[slot_id]
            with self.subTest(slot=slot_id):
                row = self._row(
                    talent_id,
                    slot_id,
                    directive,
                    token,
                    record_text,
                    expected["reason"],
                    value=1.0,
                )
                payload = export.build_export([row], [talent_id])
                talent = payload["talents"][talent_id]
                self.assertEqual(talent["layout"], "verified")
                self.assertEqual(talent["placeholders"], 1)
                self.assertEqual(
                    talent["description"], f"Value is #slot{{{slot_id}}}{suffix}."
                )
                self.assertEqual(
                    pagegen.render_description(talent, payload["slots"]),
                    f"Value is {expected['fragment']}{suffix}.",
                )

    def test_prior_carrier_maps_are_unchanged(self):
        self.assertEqual(len(wiki.SOURCE_REVIEWED_CARRIERS), 3)
        self.assertEqual(len(wiki.SOURCE_REVIEWED_COMPOSITE_CARRIERS), 4)
        self.assertEqual(len(wiki.SOURCE_REVIEWED_CTS_CARRIERS), 5)
        self.assertEqual(len(wiki.SOURCE_REVIEWED_PM_EXTENSION_CARRIERS), 10)
        self.assertEqual(len(wiki.SOURCE_REVIEWED_COHORT_V2_CARRIERS), 21)
        self.assertEqual(len(wiki.SOURCE_REVIEWED_COHORT_V3_CARRIERS), 16)


class Phase8SpecialSourceReviewTests(unittest.TestCase):
    """P8-4: special carriers, base+note literals, and decision rows."""

    CARRIERS = {
        "T_DEPLOY_TURRET:1": {
            "reason": "ambiguous_composition",
            "fragment": "5 + floor({{ctstmd|5|50}})",
            "template": "ctstmd",
            "args": ["5", "50"],
            "rounding": "floor",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                "turrets.lua:40,42,76,82; "
                "game/addons/tome-orcs/tome-orcs/superload/mod/class/interface/"
                "Combat.lua:100-105"
            ),
        },
        "T_EXPLOSION_EXPERT:2": {
            "reason": "expression_unverified",
            "fragment": (
                "100 * log10((2 * max(1, floor({{cts|2|6|raw}})) + 1)^1.94) "
                "/ (6 - min(Raw Talent Level, 5))"
            ),
            "template": "cts",
            "args": ["2", "6", "raw"],
            "rounding": "floor",
            "source": (
                "game/modules/tome/data/talents/spells/explosives.lua:"
                "177,179,186-191,193-198"
            ),
        },
        "T_TIDAL_WAVE:0": {
            "reason": "unsupported",
            "fragment": "1 + 0.5 * (3 + {{ctspd|5|5}})",
            "template": "ctspd",
            "args": ["5", "5"],
            "rounding": None,
            "source": (
                "game/modules/tome/data/talents/spells/water.lua:127-129,134,"
                "155-163; game/engines/default/engine/interface/"
                "ActorTalents.lua:1056-1059"
            ),
        },
    }

    LITERALS = {
        "T_SLEEP:3": {
            "literal": {
                "text": "20",
                "source": (
                    "game/modules/tome/data/talents/psionic/dreaming.lua:"
                    "34-39,93,97; game/modules/tome/data/talents/psionic/"
                    "slumber.lua:108"
                ),
            },
            "note_contains": (
                "T_SANDMAN",
                "20 - combatTalentLimit(T_SANDMAN, 12, 4, 10)",
                "dreaming.lua:34-39,93,97",
                "slumber.lua:108",
            ),
        },
        "T_FRAGMENTATION_SHOT:4": {
            "literal": {
                "text": "20",
                "source": (
                    "game/modules/tome/data/talents/techniques/"
                    "archery.lua:294-301,315-324; "
                    "game/modules/tome/data/talents/techniques/"
                    "marksmanship.lua:134; "
                    "game/modules/tome/data/talents/techniques/sniper.lua:166"
                ),
            },
            "note_contains": (
                "getMarkChance(T_AIM)",
                "chance * getMarkChance(T_TRUESHOT) / 100",
                "archery.lua:294-301,315-324",
                "marksmanship.lua:134",
                "sniper.lua:166",
            ),
        },
    }

    PSYCHIC_LITERAL = {
        "text": (
            "combatLimit(combatTalentMindDamage(t, 10, 50), 50, 0, 0, "
            "34.7, 34.7)"
        ),
        "source": (
            "game/modules/tome/data/talents/psionic/"
            "psychic-assault.lua:75,77,104,108"
        ),
    }

    FORMAT_CASES = {
        "T_DEPLOY_TURRET:1": ("%d", "1", "Value is 1.", ""),
        "T_EXPLOSION_EXPERT:2": ("%d%%", "1", "Value is 1%.", "%"),
        "T_TIDAL_WAVE:0": ("%d", "1", "Value is 1.", ""),
    }

    @staticmethod
    def _slot(slot_id, reason_code=None, status="sampled", call=None, **extra):
        slot = {
            "slot_id": slot_id,
            "kind": "numeric",
            "status": status,
            "reason_code": reason_code,
            "transform": [],
            "call": call,
            "arg_values": {},
        }
        slot.update(extra)
        return slot

    @classmethod
    def _carrier_slot(cls, slot_id):
        expected = cls.CARRIERS[slot_id]
        if slot_id == "T_TIDAL_WAVE:0":
            return cls._slot(
                slot_id,
                None,
                status="correlated",
                call={
                    "fn": "getTalentRadius",
                    "kind": "observation",
                    "ordinal": 7,
                },
                transform=["identity"],
            )
        return cls._slot(slot_id, expected["reason"])

    @staticmethod
    def _row(
        talent_id,
        slot_id,
        directive,
        token,
        record_text,
        reason,
        value=0.0,
        slot_extra=None,
    ):
        slot = {
            "slot_id": slot_id,
            "kind": "numeric",
            "status": "sampled",
            "reason_code": reason,
            "format_ordinal": 1,
            "arg_index": 1,
            "arg_values": {"baseline": value},
            "call": None,
            "transform": [],
        }
        if slot_extra:
            slot.update(slot_extra)
        return {
            "talent_id": talent_id,
            "name": talent_id,
            "formats": {
                "baseline": [
                    {
                        "ordinal": 1,
                        "format": "Value is " + directive + ".",
                        "args": [value],
                        "spans": [{"token": token}],
                    }
                ]
            },
            "texts": {"baseline": {"record": record_text}},
            "slots": [slot],
        }

    def test_special_map_accounts_for_exactly_the_three_carriers(self):
        self.assertEqual(
            set(wiki.SOURCE_REVIEWED_COHORT_V4_SPECIAL_CARRIERS),
            set(self.CARRIERS),
        )
        self.assertEqual(
            len(wiki.SOURCE_REVIEWED_COHORT_V4_SPECIAL_CARRIERS), 3
        )
        self.assertFalse(
            set(self.CARRIERS)
            & (
                set(wiki.SOURCE_REVIEWED_COHORT_V2_CARRIERS)
                | set(wiki.SOURCE_REVIEWED_COHORT_V3_CARRIERS)
                | set(wiki.SOURCE_REVIEWED_COHORT_V4_CARRIERS)
                | set(wiki.SOURCE_REVIEWED_CARRIERS)
                | set(wiki.SOURCE_REVIEWED_COMPOSITE_CARRIERS)
                | set(wiki.SOURCE_REVIEWED_CTS_CARRIERS)
                | set(wiki.SOURCE_REVIEWED_PM_EXTENSION_CARRIERS)
            )
        )

    def test_each_carrier_emits_fragment_template_args_rounding_source(self):
        for slot_id, expected in self.CARRIERS.items():
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._carrier_slot(slot_id)
                )
                self.assertEqual(rendered["status"], "ok")
                self.assertEqual(rendered["fragment"], expected["fragment"])
                self.assertEqual(rendered["template"], expected["template"])
                self.assertEqual(rendered["args"], expected["args"])
                self.assertEqual(rendered["rounding"], expected["rounding"])
                self.assertEqual(rendered["source"], expected["source"])
                self.assertEqual(rendered["notes"], [])
                self.assertIsNone(rendered.get("literal"))
                self.assertIsNone(rendered.get("reason"))
                self.assertNotIn("<x>", rendered["fragment"])

    def test_base_literal_rows_emit_text_source_and_note(self):
        for slot_id, expected in self.LITERALS.items():
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, "assumed_static")
                )
                self.assertEqual(rendered["status"], "literal")
                self.assertEqual(rendered["literal"], expected["literal"])
                self.assertIsNone(rendered.get("fragment"))
                self.assertIsNone(rendered.get("reason"))
                notes = rendered["notes"]
                self.assertEqual(len(notes), 1)
                note = notes[0]
                self.assertEqual(note["kind"], "state_dependent")
                self.assertEqual(note["source"], "source_reviewed")
                self.assertEqual(
                    note["source_ref"], expected["literal"]["source"]
                )
                for fragment in expected["note_contains"]:
                    self.assertIn(fragment, note["text"])
                self.assertNotIn(note["text"], rendered["literal"]["text"])
                self.assertNotIn("{{", rendered["literal"]["text"])

    def test_base_literal_rows_fail_closed_for_foreign_reason_ok_and_id(self):
        for slot_id in self.LITERALS:
            talent_id = slot_id.split(":", 1)[0]
            altered = slot_id.rsplit(":", 1)[0] + ":99"
            with self.subTest(slot=slot_id):
                for reason in ("conditional_value", "ok"):
                    rendered = wiki.render_slot(
                        talent_id, self._slot(slot_id, reason)
                    )
                    self.assertEqual(rendered["status"], "no_annotation")
                    self.assertEqual(rendered["reason"], reason)
                    self.assertIsNone(rendered.get("literal"))
                    self.assertIsNone(rendered.get("source"))
                rendered = wiki.render_slot(
                    talent_id, self._slot(altered, "assumed_static")
                )
                self.assertEqual(rendered["status"], "no_annotation")
                self.assertEqual(rendered["reason"], "assumed_static")
                self.assertIsNone(rendered.get("literal"))

    def test_psychic_lobotomy_plain_literal_and_guards(self):
        expected = self.PSYCHIC_LITERAL
        rendered = wiki.render_slot(
            "T_PSYCHIC_LOBOTOMY",
            self._slot("T_PSYCHIC_LOBOTOMY:2", "unverified_x"),
        )
        self.assertEqual(rendered["status"], "literal")
        self.assertEqual(rendered["literal"], expected)
        self.assertIsNone(rendered.get("fragment"))
        self.assertIsNone(rendered.get("reason"))
        self.assertNotIn("{{", rendered["literal"]["text"])
        self.assertNotIn("}}", rendered["literal"]["text"])

        unstable_call = {
            "fn": "combatLimit",
            "kind": "primitive",
            "ordinal": 4,
        }
        correlated = wiki.render_slot(
            "T_PSYCHIC_LOBOTOMY",
            self._slot(
                "T_PSYCHIC_LOBOTOMY:2",
                None,
                status="correlated",
                call=unstable_call,
                call_args=[20.5, 50, 0, 0, 34.7, 34.7],
                call_args_stable=False,
                call_args_unstable=[0],
                transform=["identity"],
            ),
        )
        self.assertEqual(correlated["status"], "literal")
        self.assertEqual(correlated["literal"], expected)
        self.assertIsNone(correlated.get("fragment"))

        stable = wiki.render_slot(
            "T_PSYCHIC_LOBOTOMY",
            self._slot(
                "T_PSYCHIC_LOBOTOMY:2",
                None,
                status="correlated",
                call=unstable_call,
                call_args=[20.5, 50, 0, 0, 34.7, 34.7],
                call_args_stable=True,
                transform=["identity"],
            ),
        )
        self.assertNotEqual(stable["status"], "literal")
        self.assertIsNone(stable.get("literal"))

        wrong_call = wiki.render_slot(
            "T_PSYCHIC_LOBOTOMY",
            self._slot(
                "T_PSYCHIC_LOBOTOMY:2",
                None,
                status="correlated",
                call={"fn": "combatScale", "kind": "primitive", "ordinal": 3},
                call_args=[20.5, 50, 0, 0, 34.7, 34.7],
                call_args_stable=False,
                call_args_unstable=[0],
                transform=["identity"],
            ),
        )
        self.assertNotEqual(wrong_call["status"], "literal")
        self.assertIsNone(wrong_call.get("literal"))

        wrong_id = wiki.render_slot(
            "T_PSYCHIC_LOBOTOMY",
            self._slot(
                "T_PSYCHIC_LOBOTOMY:99",
                None,
                status="correlated",
                call=unstable_call,
                call_args=[20.5, 50, 0, 0, 34.7, 34.7],
                call_args_stable=False,
                call_args_unstable=[0],
                transform=["identity"],
            ),
        )
        self.assertNotEqual(wrong_id["status"], "literal")
        self.assertIsNone(wrong_id.get("literal"))

        for reason in ("conditional_value", "ok"):
            rendered = wiki.render_slot(
                "T_PSYCHIC_LOBOTOMY",
                self._slot("T_PSYCHIC_LOBOTOMY:2", reason),
            )
            self.assertNotEqual(rendered["status"], "literal")
            self.assertIsNone(rendered.get("literal"))

    def test_deploy_turret_keeps_exact_source_floor(self):
        rendered = wiki.render_slot(
            "T_DEPLOY_TURRET", self._carrier_slot("T_DEPLOY_TURRET:1")
        )
        self.assertEqual(rendered["status"], "ok")
        self.assertEqual(rendered["fragment"], "5 + floor({{ctstmd|5|50}})")
        self.assertEqual(rendered["template"], "ctstmd")
        self.assertEqual(rendered["args"], ["5", "50"])
        self.assertEqual(rendered["rounding"], "floor")
        self.assertIn("turrets.lua:40,42,76,82", rendered["source"])
        self.assertIn("Combat.lua:100-105", rendered["source"])
        self.assertNotEqual(rendered["fragment"], "5 + {{ctstmd|5|50}}")

    def test_explosion_expert_uses_documented_raw_form(self):
        expected = self.CARRIERS["T_EXPLOSION_EXPERT:2"]
        for reason in ("expression_unverified", "no_transform_fit"):
            with self.subTest(reason=reason):
                rendered = wiki.render_slot(
                    "T_EXPLOSION_EXPERT",
                    self._slot("T_EXPLOSION_EXPERT:2", reason),
                )
                self.assertEqual(rendered["status"], "ok")
                self.assertEqual(rendered["fragment"], expected["fragment"])
                self.assertEqual(rendered["template"], "cts")
                self.assertEqual(rendered["args"], ["2", "6", "raw"])
                self.assertEqual(rendered["rounding"], "floor")
                self.assertIn("{{cts|2|6|raw}}", rendered["fragment"])
                self.assertIn("max(1, floor(", rendered["fragment"])
                self.assertIn(
                    "(6 - min(Raw Talent Level, 5))", rendered["fragment"]
                )
        self.assertIn("explosives.lua:177,179,186-191,193-198", expected["source"])

    def test_tidal_wave_observation_carrier_guard_and_unlisted_fail_closed(self):
        expected = self.CARRIERS["T_TIDAL_WAVE:0"]
        rendered = wiki.render_slot(
            "T_TIDAL_WAVE", self._carrier_slot("T_TIDAL_WAVE:0")
        )
        self.assertEqual(rendered["status"], "ok")
        self.assertEqual(rendered["fragment"], expected["fragment"])
        self.assertEqual(rendered["template"], "ctspd")
        self.assertEqual(rendered["args"], ["5", "5"])
        self.assertEqual(rendered["rounding"], None)
        self.assertIn("water.lua:127-129,134,155-163", rendered["source"])
        self.assertIn("ActorTalents.lua:1056-1059", rendered["source"])

        for call in (
            {"fn": "rescaleDamage", "kind": "observation", "ordinal": 7},
            {"fn": "getTalentRadius", "kind": "primitive", "ordinal": 7},
        ):
            with self.subTest(call=call):
                wrong = wiki.render_slot(
                    "T_TIDAL_WAVE",
                    self._slot(
                        "T_TIDAL_WAVE:0",
                        None,
                        status="correlated",
                        call=call,
                        transform=["identity"],
                    ),
                )
                self.assertNotEqual(wrong.get("fragment"), expected["fragment"])
                self.assertNotEqual(wrong.get("source"), expected["source"])

        unlisted = wiki.render_slot(
            "T_OTHER",
            self._slot(
                "T_OTHER:0",
                None,
                status="correlated",
                call={
                    "fn": "getTalentRadius",
                    "kind": "observation",
                    "ordinal": 7,
                },
                transform=["identity"],
            ),
        )
        self.assertEqual(unlisted["status"], "unsupported")
        self.assertEqual(
            unlisted["reason"],
            "no wiki template for observation getTalentRadius",
        )
        self.assertIsNone(unlisted.get("fragment"))

    def test_foreign_reason_ok_and_exact_id_fail_closed_for_every_carrier(self):
        for slot_id, expected in self.CARRIERS.items():
            talent_id = slot_id.split(":", 1)[0]
            altered = slot_id.rsplit(":", 1)[0] + ":99"
            with self.subTest(slot=slot_id):
                foreign = wiki.render_slot(
                    talent_id, self._slot(slot_id, "conditional_value")
                )
                self.assertEqual(foreign["status"], "no_annotation")
                self.assertEqual(foreign["reason"], "conditional_value")
                self.assertIsNone(foreign.get("fragment"))
                self.assertIsNone(foreign.get("source"))
                self.assertIsNone(foreign.get("literal"))

                existing_ok = wiki.render_slot(
                    talent_id, self._slot(slot_id, "ok")
                )
                self.assertEqual(existing_ok["status"], "no_annotation")
                self.assertEqual(existing_ok["reason"], "ok")
                self.assertIsNone(existing_ok.get("fragment"))
                self.assertIsNone(existing_ok.get("source"))

                if slot_id == "T_TIDAL_WAVE:0":
                    altered_rendered = wiki.render_slot(
                        talent_id,
                        self._slot(
                            altered,
                            None,
                            status="correlated",
                            call={
                                "fn": "getTalentRadius",
                                "kind": "observation",
                                "ordinal": 7,
                            },
                            transform=["identity"],
                        ),
                    )
                    self.assertEqual(altered_rendered["status"], "unsupported")
                else:
                    altered_rendered = wiki.render_slot(
                        talent_id,
                        self._slot(altered, expected["reason"]),
                    )
                    self.assertEqual(altered_rendered["status"], "no_annotation")
                self.assertNotEqual(
                    altered_rendered.get("fragment"), expected["fragment"]
                )
                self.assertNotEqual(altered_rendered.get("source"), expected["source"])

    def test_export_pages_substitute_carriers_with_display_format(self):
        for slot_id, expected in self.CARRIERS.items():
            talent_id = slot_id.split(":", 1)[0]
            directive, token, record_text, suffix = self.FORMAT_CASES[slot_id]
            slot_extra = None
            reason = expected["reason"]
            if slot_id == "T_TIDAL_WAVE:0":
                reason = None
                slot_extra = {
                    "status": "correlated",
                    "reason_code": None,
                    "call": {
                        "fn": "getTalentRadius",
                        "kind": "observation",
                        "ordinal": 7,
                    },
                    "transform": ["identity"],
                }
            with self.subTest(slot=slot_id):
                row = self._row(
                    talent_id,
                    slot_id,
                    directive,
                    token,
                    record_text,
                    reason,
                    value=1.0,
                    slot_extra=slot_extra,
                )
                payload = export.build_export([row], [talent_id])
                talent = payload["talents"][talent_id]
                self.assertEqual(talent["layout"], "verified")
                self.assertEqual(talent["placeholders"], 1)
                self.assertEqual(
                    talent["description"], f"Value is #slot{{{slot_id}}}{suffix}."
                )
                self.assertEqual(
                    pagegen.render_description(talent, payload["slots"]),
                    f"Value is {expected['fragment']}{suffix}.",
                )

    def test_base_notes_stay_out_of_desc_through_export_and_pagegen(self):
        for slot_id, expected in self.LITERALS.items():
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                row = self._row(
                    talent_id,
                    slot_id,
                    "%d%%",
                    "20",
                    "Value is 20%.",
                    "assumed_static",
                    value=20.0,
                )
                payload = export.build_export([row], [talent_id])
                talent = payload["talents"][talent_id]
                self.assertEqual(
                    talent["description"], f"Value is #slot{{{slot_id}}}%."
                )
                rendered_slot = payload["slots"][slot_id]
                self.assertEqual(rendered_slot["status"], "literal")
                self.assertEqual(rendered_slot["literal"], expected["literal"])
                self.assertEqual(len(rendered_slot["notes"]), 1)
                page = pagegen.assemble_page(talent, payload["slots"])
                self.assertEqual(page["desc"], "Value is 20%.")
                self.assertEqual(page["notes"], rendered_slot["notes"])
                note = rendered_slot["notes"][0]
                self.assertNotIn(note["text"], page["desc"])
                self.assertNotIn(note["source_ref"], page["desc"])
                for fragment in expected["note_contains"]:
                    self.assertIn(fragment, note["text"])

    def test_psychic_lobotomy_literal_flows_through_export_and_pagegen(self):
        row = self._row(
            "T_PSYCHIC_LOBOTOMY",
            "T_PSYCHIC_LOBOTOMY:2",
            "%d%%",
            "27",
            "Value is 27%.",
            None,
            value=27.0,
            slot_extra={
                "status": "correlated",
                "reason_code": None,
                "call": {
                    "fn": "combatLimit",
                    "kind": "primitive",
                    "ordinal": 4,
                },
                "call_args": [20.5, 50, 0, 0, 34.7, 34.7],
                "call_args_stable": False,
                "call_args_unstable": [0],
                "transform": ["identity"],
            },
        )
        payload = export.build_export([row], ["T_PSYCHIC_LOBOTOMY"])
        talent = payload["talents"]["T_PSYCHIC_LOBOTOMY"]
        self.assertEqual(
            talent["description"], "Value is #slot{T_PSYCHIC_LOBOTOMY:2}%."
        )
        rendered_slot = payload["slots"]["T_PSYCHIC_LOBOTOMY:2"]
        self.assertEqual(rendered_slot["status"], "literal")
        self.assertEqual(rendered_slot["literal"], self.PSYCHIC_LITERAL)
        page = pagegen.assemble_page(talent, payload["slots"])
        self.assertEqual(
            page["desc"], f"Value is {self.PSYCHIC_LITERAL['text']}%."
        )
        self.assertEqual(page["notes"], [])


class Phase6SpecialSourceReviewTests(unittest.TestCase):
    """P6-4: the 14 special, PM, trap, and decision carriers from cohort v2."""

    CARRIERS = {
        "T_BERSERKER:1": {
            "reason": "expression_unverified",
            "fragment": "{{cs|0.07 * Str * Talent Level|5|0|40|35}}",
            "template": "cs",
            "args": ["0.07 * Str * Talent Level", "5", "0", "40", "35"],
            "rounding": "floor",
            "source": (
                "game/modules/tome/data/talents/techniques/2hweapon.lua:72,101-105"
            ),
        },
        "T_BERSERKER_RAGE:1": {
            "reason": "expression_unverified",
            "fragment": "{{cs|0.07 * Str * Talent Level|5|0|40|35}}",
            "template": "cs",
            "args": ["0.07 * Str * Talent Level", "5", "0", "40", "35"],
            "rounding": "floor",
            "source": (
                "game/modules/tome/data/talents/techniques/"
                "strength-of-the-berserker.lua:71,137-142"
            ),
        },
        "T_CELERITY:1": {
            "reason": "assumed_static",
            "fragment": (
                "max(1, ceil(floor(floor({{cts|1|2}}) * PM) * Extension))"
            ),
            "template": "cts",
            "args": ["1", "2"],
            "rounding": None,
            "source": (
                "game/modules/tome/data/talents/chronomancy/"
                "speed-control.lua:27,36-39; "
                "game/modules/tome/data/talents/chronomancy/"
                "chronomancer.lua:188-202"
            ),
        },
        "T_CRUSHING_HOLD:1": {
            "reason": "expression_unverified",
            "fragment": "Talent Level >= 5 ? trunc({{ctpd|0.05|0.45}} * 100) : 0",
            "template": "ctpd",
            "args": ["0.05", "0.45"],
            "rounding": "floor",
            "source": (
                "game/modules/tome/data/talents/techniques/"
                "grappling.lua:120-126,140-148"
            ),
        },
        "T_DEVICE_MASTERY:1": {
            "reason": "unverified_x",
            "fragment": (
                "floor(max(0, {{cs|0.25 * Cunning * Talent Level"
                "|10|3.75|90|125|0.25}}))"
            ),
            "template": "cs",
            "args": [
                "0.25 * Cunning * Talent Level",
                "10",
                "3.75",
                "90",
                "125",
                "0.25",
            ],
            "rounding": "floor",
            "source": (
                "game/modules/tome/data/talents/cunning/survival.lua:63-69,70-73"
            ),
        },
        "T_MIND_INJECTION:1": {
            "reason": "expression_unverified",
            "fragment": "floor(140 - {{ctl|60|5|45}})",
            "template": "ctl",
            "args": ["60", "5", "45"],
            "rounding": "floor",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                "thoughts-of-iron.lua:175,203-204"
            ),
        },
        "T_TAKE_DOWN:1": {
            "reason": "expression_unverified",
            "fragment": (
                "floor({{ctpd|10|400}} * "
                "(1 + sqrt(Talent Level of Unarmed Mastery / 5) / 1.5))"
            ),
            "template": "ctpd",
            "args": ["10", "400"],
            "rounding": "floor",
            "source": (
                "game/modules/tome/data/talents/techniques/"
                "grappling.lua:166,239-244; "
                "game/modules/tome/data/talents/techniques/"
                "techniques.lua:282-286"
            ),
        },
        "T_TIME_DILATION:1": {
            "reason": "assumed_static",
            "fragment": (
                "max(1, ceil(floor(floor({{cts|1|2}}) * PM) * Extension))"
            ),
            "template": "cts",
            "args": ["1", "2"],
            "rounding": None,
            "source": (
                "game/modules/tome/data/talents/chronomancy/"
                "speed-control.lua:50,59-63; "
                "game/modules/tome/data/talents/chronomancy/"
                "chronomancer.lua:188-203"
            ),
        },
        "T_TIME_SKIP:1": {
            "reason": "expression_unverified",
            "fragment": (
                "max(1, ceil(floor((2 + ceil({{cts|0.3|2.3}})) * PM) * Extension))"
            ),
            "template": "cts",
            "args": ["0.3", "2.3"],
            "rounding": None,
            "source": (
                "game/modules/tome/data/talents/chronomancy/"
                "timetravel.lua:134,215-219; "
                "game/modules/tome/data/talents/chronomancy/"
                "chronomancer.lua:188-203"
            ),
        },
        "T_TURN_BACK_THE_CLOCK:1": {
            "reason": "expression_unverified",
            "fragment": "2 + ceil({{ctspd|15|150|PM}} / 15)",
            "template": "ctspd",
            "args": ["15", "150", "PM"],
            "rounding": "ceil",
            "source": (
                "game/modules/tome/data/talents/chronomancy/"
                "age-manipulation.lua:32-33,44-48"
            ),
        },
        "T_WEAPON_FOLDING:0": {
            "reason": "expression_unverified",
            "fragment": "7 + Spellpower * PM * 0.092 * {{cts|1|7}}",
            "template": "cts",
            "args": ["1", "7"],
            "rounding": None,
            "source": (
                "game/modules/tome/data/talents/chronomancy/"
                "temporal-combat.lua:200,214-219; "
                "game/modules/tome/data/talents/chronomancy/"
                "chronomancer.lua:173-185"
            ),
        },
    }

    TRAPS = {
        "T_DISARMING_TRAP:0": ("(10 + {{trap|25|100|Cun}} * 30)", "Cun"),
        "T_GRAVITIC_TRAP:0": ("(10 + {{trap|25|100|Mag}} * 10)", "Mag"),
    }

    LITERAL_TEXT = (
        "100 * combatScale(ceil(2 + combatTalentScale(t, 2.2, 4.3))"
        " - 1, 0.15, 1, 0.50, 5)"
    )
    LITERAL_SOURCE = (
        "game/modules/tome/data/talents/techniques/pugilism.lua:167-168,257-262"
    )

    @staticmethod
    def _slot(slot_id, reason_code, status="sampled"):
        return {
            "slot_id": slot_id,
            "kind": "numeric",
            "status": status,
            "reason_code": reason_code,
            "transform": [],
            "call": None,
            "arg_values": {},
        }

    @staticmethod
    def _row(talent_id, slot_id, reason):
        return {
            "talent_id": talent_id,
            "name": talent_id,
            "formats": {
                "baseline": [
                    {
                        "ordinal": 1,
                        "format": "Value is %d.",
                        "args": [1.0],
                        "spans": [{"token": "1"}],
                    }
                ]
            },
            "texts": {"baseline": {"record": "Value is 1."}},
            "slots": [
                {
                    "slot_id": slot_id,
                    "kind": "numeric",
                    "status": "sampled",
                    "reason_code": reason,
                    "format_ordinal": 1,
                    "arg_index": 1,
                    "arg_values": {"baseline": 1.0},
                    "call": None,
                    "transform": [],
                }
            ],
        }

    def test_each_carrier_emits_fragment_template_args_rounding_source(self):
        for slot_id, expected in self.CARRIERS.items():
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, expected["reason"])
                )
                self.assertEqual(rendered["status"], "ok")
                self.assertEqual(rendered["fragment"], expected["fragment"])
                self.assertEqual(rendered["template"], expected["template"])
                self.assertEqual(rendered["args"], expected["args"])
                self.assertEqual(rendered["rounding"], expected["rounding"])
                self.assertEqual(rendered["source"], expected["source"])
                self.assertIsNone(rendered.get("literal"))
                self.assertNotIn("<x>", rendered["fragment"])

    def test_pre_verify_reason_resolves_expression_carriers(self):
        for slot_id, expected in self.CARRIERS.items():
            if expected["reason"] != "expression_unverified":
                continue
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, "no_transform_fit")
                )
                self.assertEqual(rendered["status"], "ok")
                self.assertEqual(rendered["fragment"], expected["fragment"])

    def test_spinning_backhand_plain_literal_emits_text_and_source(self):
        rendered = wiki.render_slot(
            "T_SPINNING_BACKHAND",
            self._slot("T_SPINNING_BACKHAND:1", "unverified_x"),
        )
        self.assertEqual(rendered["status"], "literal")
        self.assertIsNone(rendered.get("fragment"))
        self.assertEqual(
            rendered["literal"],
            {"text": self.LITERAL_TEXT, "source": self.LITERAL_SOURCE},
        )
        self.assertNotIn("{{", rendered["literal"]["text"])
        self.assertNotIn("}}", rendered["literal"]["text"])

    def test_spinning_backhand_correlated_unstable_call_emits_literal(self):
        slot = {
            "slot_id": "T_SPINNING_BACKHAND:1",
            "kind": "numeric",
            "status": "correlated",
            "call": {"fn": "combatScale", "kind": "primitive", "ordinal": 3},
            "call_args": [4, 0.15, 1, 0.5, 5],
            "call_args_stable": False,
            "call_args_unstable": [0],
            "transform": ["mul100"],
            "arg_values": {},
        }
        rendered = wiki.render_slot("T_SPINNING_BACKHAND", slot)
        self.assertEqual(rendered["status"], "literal")
        self.assertEqual(
            rendered["literal"],
            {"text": self.LITERAL_TEXT, "source": self.LITERAL_SOURCE},
        )

    def test_spinning_backhand_stable_call_fails_closed(self):
        slot = {
            "slot_id": "T_SPINNING_BACKHAND:1",
            "kind": "numeric",
            "status": "correlated",
            "call": {"fn": "combatScale", "kind": "primitive", "ordinal": 3},
            "call_args": [4, 0.15, 1, 0.5, 5],
            "call_args_stable": True,
            "transform": ["mul100"],
            "arg_values": {},
        }
        rendered = wiki.render_slot("T_SPINNING_BACKHAND", slot)
        self.assertNotEqual(rendered["status"], "literal")
        self.assertIsNone(rendered.get("literal"))

    def test_device_mastery_correlated_unstable_call_emits_carrier(self):
        slot = {
            "slot_id": "T_DEVICE_MASTERY:1",
            "kind": "numeric",
            "status": "correlated",
            "call": {"fn": "combatScale", "kind": "primitive", "ordinal": 2},
            "call_args": [20, 10, 3.75, 90, 125, 0.25],
            "call_args_stable": False,
            "call_args_unstable": [0],
            "transform": ["identity"],
            "arg_values": {},
        }
        rendered = wiki.render_slot("T_DEVICE_MASTERY", slot)
        self.assertEqual(rendered["status"], "ok")
        self.assertEqual(
            rendered["fragment"], self.CARRIERS["T_DEVICE_MASTERY:1"]["fragment"]
        )

    def test_device_mastery_stable_call_does_not_use_reviewed_carrier(self):
        slot = {
            "slot_id": "T_DEVICE_MASTERY:1",
            "kind": "numeric",
            "status": "correlated",
            "call": {"fn": "combatScale", "kind": "primitive", "ordinal": 2},
            "call_args": [20, 10, 3.75, 90, 125, 0.25],
            "call_args_stable": True,
            "transform": ["identity"],
            "arg_values": {},
        }
        rendered = wiki.render_slot("T_DEVICE_MASTERY", slot)
        self.assertNotEqual(rendered["status"], "ok")

    def test_trap_rows_reuse_trap_contract_and_carry_mastery_note(self):
        for slot_id, (fragment, stat) in self.TRAPS.items():
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id,
                    self._slot(slot_id, "expression_unverified"),
                )
                self.assertEqual(rendered["status"], "ok")
                self.assertEqual(rendered["template"], "trap")
                self.assertEqual(rendered["fragment"], fragment)
                self.assertEqual(rendered["args"], ["25", "100", stat])
                self.assertEqual(
                    rendered["source"], wiki.TRAP_EFFECTIVENESS_SOURCE
                )
                self.assertEqual(
                    rendered["local_source"], wiki.TRAP_SLOTS[slot_id]["source"]
                )
                notes = rendered["notes"]
                self.assertEqual(len(notes), 1)
                self.assertIn("Trap Priming", notes[0]["text"])
                self.assertIn("12/60", notes[0]["text"])
                self.assertEqual(notes[0]["kind"], "state_dependent")

    def test_notes_stay_out_of_fragments(self):
        expected = {
            "T_CRUSHING_HOLD:1": ("Talent Level 5", "expression_unverified"),
            "T_DEVICE_MASTERY:1": ("disarm_bonus", "unverified_x"),
            "T_WEAPON_FOLDING:0": ("T_EMPOWER", "expression_unverified"),
        }
        for slot_id, (needle, reason) in expected.items():
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, reason)
                )
                self.assertEqual(len(rendered["notes"]), 1)
                note = rendered["notes"][0]
                self.assertIn(needle, note["text"])
                self.assertNotIn(needle, rendered["fragment"])
                self.assertEqual(note["source"], "source_reviewed")
                self.assertEqual(note["kind"], "state_dependent")

    def test_foreign_reason_fails_closed_for_every_new_row(self):
        all_rows = list(self.CARRIERS) + list(self.TRAPS) + [
            "T_SPINNING_BACKHAND:1"
        ]
        for slot_id in all_rows:
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, "conditional_value")
                )
                self.assertEqual(rendered["status"], "no_annotation")
                self.assertEqual(rendered["reason"], "conditional_value")
                self.assertIsNone(rendered.get("fragment"))
                self.assertIsNone(rendered.get("source"))
                self.assertIsNone(rendered.get("literal"))

    def test_exact_slot_id_is_required_for_every_new_row(self):
        all_rows = (
            list(self.CARRIERS)
            + list(self.TRAPS)
            + ["T_SPINNING_BACKHAND:1"]
        )
        for slot_id in all_rows:
            talent_id = slot_id.split(":", 1)[0]
            reason = self.CARRIERS.get(
                slot_id, {"reason": "expression_unverified"}
            )["reason"]
            if slot_id == "T_SPINNING_BACKHAND:1":
                reason = "unverified_x"
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(talent_id + ":9", reason)
                )
                self.assertEqual(rendered["status"], "no_annotation")
                self.assertIsNone(rendered.get("fragment"))
                self.assertIsNone(rendered.get("source"))
                self.assertIsNone(rendered.get("literal"))

    def test_export_and_pagegen_substitute_all_fourteen_rows(self):
        cases = {}
        for slot_id, expected in self.CARRIERS.items():
            cases[slot_id] = (expected["reason"], expected["fragment"])
        for slot_id, (fragment, _stat) in self.TRAPS.items():
            cases[slot_id] = ("expression_unverified", fragment)
        cases["T_SPINNING_BACKHAND:1"] = ("unverified_x", self.LITERAL_TEXT)
        for slot_id, (reason, expected_text) in cases.items():
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                row = self._row(talent_id, slot_id, reason)
                payload = export.build_export([row], [talent_id])
                talent = payload["talents"][talent_id]
                self.assertEqual(
                    talent["description"], f"Value is #slot{{{slot_id}}}."
                )
                self.assertEqual(
                    pagegen.render_description(talent, payload["slots"]),
                    f"Value is {expected_text}.",
                )


class CarrierSourceReviewTests(unittest.TestCase):
    """F2a-carriers: the three F1 slots that keep an existing wiki template."""

    CARRIERS = {
        "T_ASSEMBLE:0": {
            "fragment": "max(1, Character Level + {{cs|Talent Level|-6|0.9|2|5}})",
            "template": "cs",
            "args": ["Talent Level", "-6", "0.9", "2", "5"],
            "rounding": "floor",
            "source": (
                "game/modules/tome/data/talents/spells/master-of-bones.lua:445; "
                "game/modules/tome/data/talents/spells/master-of-bones.lua:498"
            ),
        },
        "T_OGRE_WRATH:0": {
            "fragment": "{{css|Str|5|12}}",
            "template": "css",
            "args": ["Str", "5", "12"],
            "rounding": "floor",
            "source": (
                "game/modules/tome/data/talents/misc/races.lua:1081; "
                "game/modules/tome/data/talents/misc/races.lua:1096"
            ),
        },
        "T_WORM_THAT_WALKS:0": {
            "fragment": "(60 + {{ctspd|15|450}}) / 7",
            "template": "ctspd",
            "args": ["15", "450"],
            "rounding": None,
            "source": (
                "game/addons/tome-cults/tome-cults/data/talents/demented/"
                "friend-of-the-worm.lua:348; "
                "game/addons/tome-cults/tome-cults/data/talents/demented/"
                "friend-of-the-worm.lua:425-438"
            ),
        },
    }

    @staticmethod
    def _slot(slot_id, reason_code):
        return {
            "slot_id": slot_id,
            "kind": "numeric",
            "status": "sampled",
            "reason_code": reason_code,
            "transform": [],
            "call": None,
            "arg_values": {},
        }

    @staticmethod
    def _row(talent_id, slot_id, fmt, token, record_text, value=0.0):
        return {
            "talent_id": talent_id,
            "name": talent_id,
            "formats": {
                "baseline": [
                    {
                        "ordinal": 1,
                        "format": fmt,
                        "args": [value],
                        "spans": [{"token": token}],
                    }
                ]
            },
            "texts": {"baseline": {"record": record_text}},
            "slots": [
                {
                    "slot_id": slot_id,
                    "kind": "numeric",
                    "status": "sampled",
                    "reason_code": "ambiguous_transform",
                    "format_ordinal": 1,
                    "arg_index": 1,
                    "arg_values": {"baseline": value},
                    "call": None,
                    "transform": [],
                }
            ],
        }

    def test_map_accounts_for_exactly_the_three_targets(self):
        self.assertEqual(set(wiki.SOURCE_REVIEWED_CARRIERS), set(self.CARRIERS))
        self.assertEqual(len(wiki.SOURCE_REVIEWED_CARRIERS), 3)

    def test_each_carrier_emits_its_fragment_template_args_rounding_source(self):
        reasons = {
            "T_ASSEMBLE:0": "expression_unverified",
            "T_OGRE_WRATH:0": "ambiguous_transform",
            "T_WORM_THAT_WALKS:0": "expression_unverified",
        }
        for slot_id, expected in self.CARRIERS.items():
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, reasons[slot_id])
                )
                self.assertEqual(rendered["status"], "ok")
                self.assertEqual(rendered["fragment"], expected["fragment"])
                self.assertEqual(rendered["template"], expected["template"])
                self.assertEqual(rendered["args"], expected["args"])
                self.assertEqual(rendered["rounding"], expected["rounding"])
                self.assertEqual(rendered["source"], expected["source"])
                self.assertIsNone(rendered.get("literal"))
                self.assertNotIn("<x>", rendered["fragment"])

    def test_expression_carrier_also_resolves_the_pre_verify_reason(self):
        for slot_id in ("T_ASSEMBLE:0", "T_WORM_THAT_WALKS:0"):
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, "no_transform_fit")
                )
                self.assertEqual(rendered["status"], "ok")
                self.assertEqual(
                    rendered["fragment"], self.CARRIERS[slot_id]["fragment"]
                )

    def test_reason_gate_fails_closed_for_unexpected_reason(self):
        rendered = wiki.render_slot(
            "T_OGRE_WRATH",
            self._slot("T_OGRE_WRATH:0", "expression_unverified"),
        )
        self.assertEqual(rendered["status"], "no_annotation")
        self.assertEqual(rendered["reason"], "expression_unverified")
        self.assertIsNone(rendered.get("fragment"))
        self.assertIsNone(rendered.get("source"))

    def test_export_marks_carrier_and_pagegen_substitutes_it(self):
        row = self._row(
            "T_OGRE_WRATH",
            "T_OGRE_WRATH:0",
            "You enter an ogric wrath for %d turns.",
            "8",
            "You enter an ogric wrath for 8 turns.",
            value=8.0,
        )
        payload = export.build_export([row], ["T_OGRE_WRATH"])
        talent = payload["talents"]["T_OGRE_WRATH"]
        self.assertEqual(
            talent["description"],
            "You enter an ogric wrath for #slot{T_OGRE_WRATH:0} turns.",
        )
        self.assertEqual(talent["placeholders"], 1)
        self.assertEqual(talent["layout"], "verified")
        self.assertEqual(
            pagegen.render_description(talent, payload["slots"]),
            "You enter an ogric wrath for {{css|Str|5|12}} turns.",
        )


class CompositeCarrierSourceReviewTests(unittest.TestCase):
    """F2b-2: the four cl/ctl composite carriers from the F2b review."""

    CARRIERS = {
        "T_FEED_STRENGTHS:0": {
            "fragment": (
                "1 - {{cl|sqrt(Talent Level) * 14 + Mindpower * 0.15"
                "|100|0|0|40|40}} / 100"
            ),
            "template": "cl",
            "args": [
                "sqrt(Talent Level) * 14 + Mindpower * 0.15",
                "100",
                "0",
                "0",
                "40",
                "40",
            ],
            "rounding": None,
            "source": (
                "game/modules/tome/data/talents/cursed/dark-sustenance.lua:188-189; "
                "game/modules/tome/data/talents/cursed/dark-sustenance.lua:191-195"
            ),
        },
        "T_REALITY_SMEARING:0": {
            "fragment": "(100 - {{ctl|80|15|65}}) / 100",
            "template": "ctl",
            "args": ["80", "15", "65"],
            "rounding": None,
            "source": (
                "game/modules/tome/data/talents/chronomancy/flux.lua:55; "
                "game/modules/tome/data/talents/chronomancy/flux.lua:91-96"
            ),
        },
        "T_SELF_SACRIFICE:1": {
            "fragment": "Max Life / ceil({{ctl|50|10|20}})",
            "template": "ctl",
            "args": ["50", "10", "20"],
            "rounding": None,
            "source": (
                "game/modules/tome/data/talents/cursed/self-hatred.lua:28-30; "
                "game/modules/tome/data/talents/cursed/self-hatred.lua:56-61"
            ),
        },
        "T_SHADOW_WARRIORS:3": {
            "fragment": "floor({{cl|sqrt(Talent Level)|100|7|1|15.65|2.23}})",
            "template": "cl",
            "args": ["sqrt(Talent Level)", "100", "7", "1", "15.65", "2.23"],
            "rounding": "floor",
            "source": (
                "game/modules/tome/data/talents/cursed/shadows.lua:491-497; "
                "game/modules/tome/data/talents/cursed/shadows.lua:520-526"
            ),
        },
    }
    REASONS = {
        "T_FEED_STRENGTHS:0": "expression_unverified",
        "T_REALITY_SMEARING:0": "expression_unverified",
        "T_SELF_SACRIFICE:1": "expression_unverified",
        "T_SHADOW_WARRIORS:3": "conditional_value",
    }

    @staticmethod
    def _slot(slot_id, reason_code):
        return {
            "slot_id": slot_id,
            "kind": "numeric",
            "status": "sampled",
            "reason_code": reason_code,
            "transform": [],
            "call": None,
            "arg_values": {},
        }

    @staticmethod
    def _row(talent_id, slot_id, fmt, token, record_text, reason, value=0.0):
        return {
            "talent_id": talent_id,
            "name": talent_id,
            "formats": {
                "baseline": [
                    {
                        "ordinal": 1,
                        "format": fmt,
                        "args": [value],
                        "spans": [{"token": token}],
                    }
                ]
            },
            "texts": {"baseline": {"record": record_text}},
            "slots": [
                {
                    "slot_id": slot_id,
                    "kind": "numeric",
                    "status": "sampled",
                    "reason_code": reason,
                    "format_ordinal": 1,
                    "arg_index": 1,
                    "arg_values": {"baseline": value},
                    "call": None,
                    "transform": [],
                }
            ],
        }

    def test_map_accounts_for_exactly_the_four_targets(self):
        self.assertEqual(
            set(wiki.SOURCE_REVIEWED_COMPOSITE_CARRIERS), set(self.CARRIERS)
        )
        self.assertEqual(len(wiki.SOURCE_REVIEWED_COMPOSITE_CARRIERS), 4)

    def test_each_carrier_emits_its_fragment_template_args_rounding_source(self):
        for slot_id, expected in self.CARRIERS.items():
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, self.REASONS[slot_id])
                )
                self.assertEqual(rendered["status"], "ok")
                self.assertEqual(rendered["fragment"], expected["fragment"])
                self.assertEqual(rendered["template"], expected["template"])
                self.assertEqual(rendered["args"], expected["args"])
                self.assertEqual(rendered["rounding"], expected["rounding"])
                self.assertEqual(rendered["source"], expected["source"])
                self.assertIsNone(rendered.get("literal"))
                self.assertNotIn("<x>", rendered["fragment"])

    def test_expression_carrier_also_resolves_the_pre_verify_reason(self):
        for slot_id in (
            "T_FEED_STRENGTHS:0",
            "T_REALITY_SMEARING:0",
            "T_SELF_SACRIFICE:1",
        ):
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, "no_transform_fit")
                )
                self.assertEqual(rendered["status"], "ok")
                self.assertEqual(
                    rendered["fragment"], self.CARRIERS[slot_id]["fragment"]
                )

    def test_reason_gate_fails_closed_for_unexpected_reason(self):
        rendered = wiki.render_slot(
            "T_FEED_STRENGTHS",
            self._slot("T_FEED_STRENGTHS:0", "conditional_value"),
        )
        self.assertEqual(rendered["status"], "no_annotation")
        self.assertEqual(rendered["reason"], "conditional_value")
        self.assertIsNone(rendered.get("fragment"))
        self.assertIsNone(rendered.get("source"))

    def test_export_marks_carrier_and_pagegen_substitutes_it(self):
        row = self._row(
            "T_SHADOW_WARRIORS",
            "T_SHADOW_WARRIORS:3",
            "They have a %d%% chance to dominate.",
            "20",
            "They have a 20% chance to dominate.",
            reason="conditional_value",
            value=20.0,
        )
        payload = export.build_export([row], ["T_SHADOW_WARRIORS"])
        talent = payload["talents"]["T_SHADOW_WARRIORS"]
        self.assertEqual(
            talent["description"],
            "They have a #slot{T_SHADOW_WARRIORS:3}% chance to dominate.",
        )
        self.assertEqual(talent["placeholders"], 1)
        self.assertEqual(talent["layout"], "verified")
        self.assertEqual(
            pagegen.render_description(talent, payload["slots"]),
            "They have a floor({{cl|sqrt(Talent Level)|100|7|1|15.65|2.23}})% "
            "chance to dominate.",
        )


class CtsCarrierSourceReviewTests(unittest.TestCase):
    """F2b-3: the five cts/ctstmd composite carriers from the F2b review."""

    CARRIERS = {
        "T_DIRGE_OF_FAMINE:0": {
            "fragment": "floor({{cts|2|6|0.75}} * sqrt(Character Level))",
            "template": "cts",
            "args": ["2", "6", "0.75"],
            "rounding": "floor",
            "source": (
                "game/modules/tome/data/talents/celestial/dirge.lua:63; "
                "game/modules/tome/data/talents/celestial/dirge.lua:87-90"
            ),
        },
        "T_EMERGENCY_STEAM_PURGE:1": {
            "fragment": (
                "{{ctstmd|20|330}} * "
                "({{cs|min(Steam, 50)|15|0|50|50|1}} / 50)"
            ),
            "template": ["ctstmd", "cs"],
            "args": [
                ["20", "330"],
                ["min(Steam, 50)", "15", "0", "50", "50", "1"],
            ],
            "rounding": None,
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                "engineering.lua:30-31; "
                "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                "engineering.lua:50-54"
            ),
        },
        "T_EMERGENCY_STEAM_PURGE:2": {
            "fragment": (
                "floor({{cts|2|4.5}} * "
                "{{cs|min(Steam, 50)|15|0|50|50|1}} / 50)"
            ),
            "template": ["cts", "cs"],
            "args": [
                ["2", "4.5"],
                ["min(Steam, 50)", "15", "0", "50", "50", "1"],
            ],
            "rounding": "floor",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                "engineering.lua:30; "
                "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                "engineering.lua:32; "
                "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                "engineering.lua:54"
            ),
        },
        "T_WEAPON_OF_LIGHT:0": {
            "fragment": "7 + Spellpower * 0.092 * {{cts|1|7}}",
            "template": "cts",
            "args": ["1", "7"],
            "rounding": None,
            "source": (
                "game/modules/tome/data/talents/celestial/combat.lua:72; "
                "game/modules/tome/data/talents/celestial/combat.lua:108-115"
            ),
        },
        "T_WEAPON_OF_LIGHT:1": {
            "fragment": "floor(7 + Spellpower * 0.092 * {{cts|1|7}})",
            "template": "cts",
            "args": ["1", "7"],
            "rounding": "floor",
            "source": (
                "game/modules/tome/data/talents/celestial/combat.lua:72-74; "
                "game/modules/tome/data/talents/celestial/combat.lua:108-115"
            ),
        },
    }

    @staticmethod
    def _slot(slot_id, reason_code):
        return {
            "slot_id": slot_id,
            "kind": "numeric",
            "status": "sampled",
            "reason_code": reason_code,
            "transform": [],
            "call": None,
            "arg_values": {},
        }

    @staticmethod
    def _row(talent_id, slot_id, fmt, token, record_text, reason, value=0.0):
        return {
            "talent_id": talent_id,
            "name": talent_id,
            "formats": {
                "baseline": [
                    {
                        "ordinal": 1,
                        "format": fmt,
                        "args": [value],
                        "spans": [{"token": token}],
                    }
                ]
            },
            "texts": {"baseline": {"record": record_text}},
            "slots": [
                {
                    "slot_id": slot_id,
                    "kind": "numeric",
                    "status": "sampled",
                    "reason_code": reason,
                    "format_ordinal": 1,
                    "arg_index": 1,
                    "arg_values": {"baseline": value},
                    "call": None,
                    "transform": [],
                }
            ],
        }

    def test_map_accounts_for_exactly_the_five_targets(self):
        self.assertEqual(
            set(wiki.SOURCE_REVIEWED_CTS_CARRIERS), set(self.CARRIERS)
        )
        self.assertEqual(len(wiki.SOURCE_REVIEWED_CTS_CARRIERS), 5)

    def test_each_carrier_emits_its_fragment_template_args_rounding_source(self):
        for slot_id, expected in self.CARRIERS.items():
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, "expression_unverified")
                )
                self.assertEqual(rendered["status"], "ok")
                self.assertEqual(rendered["fragment"], expected["fragment"])
                self.assertEqual(rendered["template"], expected["template"])
                self.assertEqual(rendered["args"], expected["args"])
                self.assertEqual(rendered["rounding"], expected["rounding"])
                self.assertEqual(rendered["source"], expected["source"])
                self.assertIsNone(rendered.get("literal"))
                self.assertNotIn("<x>", rendered["fragment"])

    def test_expression_carrier_also_resolves_the_pre_verify_reason(self):
        for slot_id in self.CARRIERS:
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, "no_transform_fit")
                )
                self.assertEqual(rendered["status"], "ok")
                self.assertEqual(
                    rendered["fragment"], self.CARRIERS[slot_id]["fragment"]
                )

    def test_reason_gate_fails_closed_for_unexpected_reason(self):
        rendered = wiki.render_slot(
            "T_WEAPON_OF_LIGHT",
            self._slot("T_WEAPON_OF_LIGHT:0", "conditional_value"),
        )
        self.assertEqual(rendered["status"], "no_annotation")
        self.assertEqual(rendered["reason"], "conditional_value")
        self.assertIsNone(rendered.get("fragment"))
        self.assertIsNone(rendered.get("source"))

    def test_export_marks_carrier_and_pagegen_substitutes_it(self):
        row = self._row(
            "T_WEAPON_OF_LIGHT",
            "T_WEAPON_OF_LIGHT:1",
            "It will do %d light damage.",
            "20",
            "It will do 20 light damage.",
            reason="expression_unverified",
            value=20.0,
        )
        payload = export.build_export([row], ["T_WEAPON_OF_LIGHT"])
        talent = payload["talents"]["T_WEAPON_OF_LIGHT"]
        self.assertEqual(
            talent["description"],
            "It will do #slot{T_WEAPON_OF_LIGHT:1} light damage.",
        )
        self.assertEqual(talent["placeholders"], 1)
        self.assertEqual(talent["layout"], "verified")
        self.assertEqual(
            pagegen.render_description(talent, payload["slots"]),
            "It will do floor(7 + Spellpower * 0.092 * {{cts|1|7}}) light damage.",
        )


class NestedCarrierSourceReviewTests(unittest.TestCase):
    """F2b-4: the two nested cts + ctstd carriers from the F2b review."""

    CARRIERS = {
        "T_UNIFIED_BODY:0": {
            "fragment": "ceil({{cts|1.5|7.5|0.75}} + {{ctstd|Cun|2|10}})",
            "template": ["cts", "ctstd"],
            "args": [
                ["1.5", "7.5", "0.75"],
                ["Cun", "2", "10"],
            ],
            "rounding": "ceil",
            "source": (
                "game/modules/tome/data/talents/techniques/"
                "unarmed-training.lua:83; "
                "game/modules/tome/data/talents/techniques/"
                "unarmed-training.lua:94-97"
            ),
        },
        "T_UNIFIED_BODY:1": {
            "fragment": "ceil({{cts|1.5|7.5|0.75}} + {{ctstd|Dex|5|25}})",
            "template": ["cts", "ctstd"],
            "args": [
                ["1.5", "7.5", "0.75"],
                ["Dex", "5", "25"],
            ],
            "rounding": "ceil",
            "source": (
                "game/modules/tome/data/talents/techniques/"
                "unarmed-training.lua:84; "
                "game/modules/tome/data/talents/techniques/"
                "unarmed-training.lua:94-97"
            ),
        },
    }

    @staticmethod
    def _slot(slot_id, reason_code):
        return {
            "slot_id": slot_id,
            "kind": "numeric",
            "status": "sampled",
            "reason_code": reason_code,
            "transform": [],
            "call": None,
            "arg_values": {},
        }

    @staticmethod
    def _row(talent_id, slot_id, fmt, token, record_text, reason, value=0.0):
        return {
            "talent_id": talent_id,
            "name": talent_id,
            "formats": {
                "baseline": [
                    {
                        "ordinal": 1,
                        "format": fmt,
                        "args": [value],
                        "spans": [{"token": token}],
                    }
                ]
            },
            "texts": {"baseline": {"record": record_text}},
            "slots": [
                {
                    "slot_id": slot_id,
                    "kind": "numeric",
                    "status": "sampled",
                    "reason_code": reason,
                    "format_ordinal": 1,
                    "arg_index": 1,
                    "arg_values": {"baseline": value},
                    "call": None,
                    "transform": [],
                }
            ],
        }

    def test_map_accounts_for_exactly_the_two_targets(self):
        self.assertEqual(
            set(wiki.SOURCE_REVIEWED_NESTED_CARRIERS), set(self.CARRIERS)
        )
        self.assertEqual(len(wiki.SOURCE_REVIEWED_NESTED_CARRIERS), 2)

    def test_each_carrier_emits_its_fragment_template_args_rounding_source(self):
        for slot_id, expected in self.CARRIERS.items():
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, "expression_unverified")
                )
                self.assertEqual(rendered["status"], "ok")
                self.assertEqual(rendered["fragment"], expected["fragment"])
                self.assertEqual(rendered["template"], expected["template"])
                self.assertEqual(rendered["args"], expected["args"])
                self.assertEqual(rendered["rounding"], expected["rounding"])
                self.assertEqual(rendered["source"], expected["source"])
                self.assertIsNone(rendered.get("literal"))
                self.assertNotIn("<x>", rendered["fragment"])

    def test_expression_carrier_also_resolves_the_pre_verify_reason(self):
        for slot_id in self.CARRIERS:
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, "no_transform_fit")
                )
                self.assertEqual(rendered["status"], "ok")
                self.assertEqual(
                    rendered["fragment"], self.CARRIERS[slot_id]["fragment"]
                )

    def test_reason_gate_fails_closed_for_unexpected_reason(self):
        rendered = wiki.render_slot(
            "T_UNIFIED_BODY",
            self._slot("T_UNIFIED_BODY:0", "conditional_value"),
        )
        self.assertEqual(rendered["status"], "no_annotation")
        self.assertEqual(rendered["reason"], "conditional_value")
        self.assertIsNone(rendered.get("fragment"))
        self.assertIsNone(rendered.get("source"))

    def test_export_marks_carrier_and_pagegen_substitutes_it(self):
        row = self._row(
            "T_UNIFIED_BODY",
            "T_UNIFIED_BODY:0",
            "Increases your Strength by %d based on Cunning.",
            "6",
            "Increases your Strength by 6 based on Cunning.",
            reason="expression_unverified",
            value=6.0,
        )
        payload = export.build_export([row], ["T_UNIFIED_BODY"])
        talent = payload["talents"]["T_UNIFIED_BODY"]
        self.assertEqual(
            talent["description"],
            "Increases your Strength by #slot{T_UNIFIED_BODY:0} based on Cunning.",
        )
        self.assertEqual(talent["placeholders"], 1)
        self.assertEqual(talent["layout"], "verified")
        self.assertEqual(
            pagegen.render_description(talent, payload["slots"]),
            "Increases your Strength by "
            "ceil({{cts|1.5|7.5|0.75}} + {{ctstd|Cun|2|10}}) based on Cunning.",
        )


class PmExtensionCarrierSourceReviewTests(unittest.TestCase):
    """F2b-5: the three symbolic PM/Extension carriers from the F2b review."""

    CARRIERS = {
        "T_SEE_THE_THREADS:0": {
            "fragment": (
                "max(1, ceil(floor(floor({{cts|4|16}}) * PM) * Extension))"
            ),
            "template": "cts",
            "args": ["4", "16"],
            "rounding": None,
            "source": (
                "game/modules/tome/data/talents/chronomancy/chronomancy.lua:172; "
                "game/modules/tome/data/talents/chronomancy/"
                "chronomancy.lua:204-212; "
                "game/modules/tome/data/talents/chronomancy/"
                "chronomancer.lua:188-202"
            ),
        },
        "T_STATIC_HISTORY:0": {
            "fragment": (
                "max(1, ceil(floor(floor(1 + {{cts|1|7}}) * PM) * Extension))"
            ),
            "template": "cts",
            "args": ["1", "7"],
            "rounding": None,
            "source": (
                "game/modules/tome/data/talents/chronomancy/stasis.lua:129; "
                "game/modules/tome/data/talents/chronomancy/stasis.lua:137-142; "
                "game/modules/tome/data/talents/chronomancy/"
                "chronomancer.lua:188-202"
            ),
        },
        "T_TWIST_FATE:0": {
            "fragment": (
                "max(1, ceil(floor(floor({{cts|1|6}}) * PM) * Extension))"
            ),
            "template": "cts",
            "args": ["1", "6"],
            "rounding": None,
            "source": (
                "game/modules/tome/data/talents/chronomancy/flux.lua:157; "
                "game/modules/tome/data/talents/chronomancy/flux.lua:190-215; "
                "game/modules/tome/data/talents/chronomancy/"
                "chronomancer.lua:188-202"
            ),
        },
    }

    @staticmethod
    def _slot(slot_id, reason_code):
        return {
            "slot_id": slot_id,
            "kind": "numeric",
            "status": "sampled",
            "reason_code": reason_code,
            "transform": [],
            "call": None,
            "arg_values": {},
        }

    @staticmethod
    def _row(talent_id, slot_id, fmt, token, record_text, reason, value=0.0):
        return {
            "talent_id": talent_id,
            "name": talent_id,
            "formats": {
                "baseline": [
                    {
                        "ordinal": 1,
                        "format": fmt,
                        "args": [value],
                        "spans": [{"token": token}],
                    }
                ]
            },
            "texts": {"baseline": {"record": record_text}},
            "slots": [
                {
                    "slot_id": slot_id,
                    "kind": "numeric",
                    "status": "sampled",
                    "reason_code": reason,
                    "format_ordinal": 1,
                    "arg_index": 1,
                    "arg_values": {"baseline": value},
                    "call": None,
                    "transform": [],
                }
            ],
        }

    def test_map_accounts_for_the_three_f2b5_targets_and_f4_additions(self):
        self.assertTrue(
            set(self.CARRIERS)
            <= set(wiki.SOURCE_REVIEWED_PM_EXTENSION_CARRIERS)
        )
        self.assertEqual(len(wiki.SOURCE_REVIEWED_PM_EXTENSION_CARRIERS), 10)
        self.assertIn("T_TIME_STOP:0", wiki.SOURCE_REVIEWED_PM_EXTENSION_CARRIERS)
        self.assertIn("T_ENTROPY:0", wiki.SOURCE_REVIEWED_PM_EXTENSION_CARRIERS)

    def test_each_carrier_emits_its_fragment_template_args_rounding_source(self):
        for slot_id, expected in self.CARRIERS.items():
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, "expression_unverified")
                )
                self.assertEqual(rendered["status"], "ok")
                self.assertEqual(rendered["fragment"], expected["fragment"])
                self.assertEqual(rendered["template"], expected["template"])
                self.assertEqual(rendered["args"], expected["args"])
                self.assertEqual(rendered["rounding"], expected["rounding"])
                self.assertEqual(rendered["source"], expected["source"])
                self.assertIsNone(rendered.get("literal"))
                self.assertNotIn("<x>", rendered["fragment"])
                self.assertIn("PM", rendered["fragment"])
                self.assertIn("Extension", rendered["fragment"])

    def test_expression_carrier_also_resolves_the_pre_verify_reason(self):
        for slot_id in self.CARRIERS:
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, "no_transform_fit")
                )
                self.assertEqual(rendered["status"], "ok")
                self.assertEqual(
                    rendered["fragment"], self.CARRIERS[slot_id]["fragment"]
                )

    def test_reason_gate_fails_closed_for_unexpected_reason(self):
        rendered = wiki.render_slot(
            "T_TWIST_FATE",
            self._slot("T_TWIST_FATE:0", "conditional_value"),
        )
        self.assertEqual(rendered["status"], "no_annotation")
        self.assertEqual(rendered["reason"], "conditional_value")
        self.assertIsNone(rendered.get("fragment"))
        self.assertIsNone(rendered.get("source"))

    def test_export_marks_carrier_and_pagegen_substitutes_it(self):
        row = self._row(
            "T_SEE_THE_THREADS",
            "T_SEE_THE_THREADS:0",
            "You may explore each for %d turns.",
            "4",
            "You may explore each for 4 turns.",
            reason="expression_unverified",
            value=4.0,
        )
        payload = export.build_export([row], ["T_SEE_THE_THREADS"])
        talent = payload["talents"]["T_SEE_THE_THREADS"]
        self.assertEqual(
            talent["description"],
            "You may explore each for #slot{T_SEE_THE_THREADS:0} turns.",
        )
        self.assertEqual(talent["placeholders"], 1)
        self.assertEqual(talent["layout"], "verified")
        self.assertEqual(
            pagegen.render_description(talent, payload["slots"]),
            "You may explore each for "
            "max(1, ceil(floor(floor({{cts|4|16}}) * PM) * Extension)) turns.",
        )


class F2cCarrierSourceReviewTests(unittest.TestCase):
    """F2c-1: the five ``max(ctmd, ctpd)`` carriers from the F2c review."""

    CARRIERS = {
        "T_ANTIMAGIC_SHIELD:0": {
            "fragment": "floor(max({{ctmd|20|85}}, {{ctpd|20|85}}))",
            "template": ["ctmd", "ctpd"],
            "args": [["20", "85"], ["20", "85"]],
            "rounding": "floor",
            "source": (
                "game/modules/tome/data/talents/gifts/antimagic.lua:20-21; "
                "game/modules/tome/data/talents/gifts/antimagic.lua:133-138; "
                "game/modules/tome/data/talents/uber/cun.lua:77"
            ),
        },
        "T_MANA_CLASH:0": {
            "fragment": "floor(max({{ctmd|10|460}}, {{ctpd|10|460}}))",
            "template": ["ctmd", "ctpd"],
            "args": [["10", "460"], ["10", "460"]],
            "rounding": "floor",
            "source": (
                "game/modules/tome/data/talents/gifts/antimagic.lua:20-21; "
                "game/modules/tome/data/talents/gifts/antimagic.lua:194; "
                "game/modules/tome/data/talents/gifts/antimagic.lua:219-230"
            ),
        },
        "T_MANA_CLASH:1": {
            "fragment": "floor(max({{ctmd|10|460}}, {{ctpd|10|460}}) / 2)",
            "template": ["ctmd", "ctpd"],
            "args": [["10", "460"], ["10", "460"]],
            "rounding": "floor",
            "source": (
                "game/modules/tome/data/talents/gifts/antimagic.lua:20-21; "
                "game/modules/tome/data/talents/gifts/antimagic.lua:194; "
                "game/modules/tome/data/talents/gifts/antimagic.lua:222; "
                "game/modules/tome/data/talents/gifts/antimagic.lua:226-230"
            ),
        },
        "T_MANA_CLASH:2": {
            "fragment": "floor(max({{ctmd|10|460}}, {{ctpd|10|460}}) / 4)",
            "template": ["ctmd", "ctpd"],
            "args": [["10", "460"], ["10", "460"]],
            "rounding": "floor",
            "source": (
                "game/modules/tome/data/talents/gifts/antimagic.lua:20-21; "
                "game/modules/tome/data/talents/gifts/antimagic.lua:194; "
                "game/modules/tome/data/talents/gifts/antimagic.lua:223-224; "
                "game/modules/tome/data/talents/gifts/antimagic.lua:226-230"
            ),
        },
        "T_RESOLVE:0": {
            "fragment": "floor(5 + max({{ctmd|15|30}}, {{ctpd|15|30}}))",
            "template": ["ctmd", "ctpd"],
            "args": [["15", "30"], ["15", "30"]],
            "rounding": "floor",
            "source": (
                "game/modules/tome/data/talents/gifts/antimagic.lua:31; "
                "game/modules/tome/data/talents/gifts/antimagic.lua:49-57"
            ),
        },
    }

    PAGE_CASES = {
        "T_ANTIMAGIC_SHIELD:0": {
            "fmt": "Your shield absorbs up to %d damage.",
            "text": "Your shield absorbs up to 38 damage.",
            "value": 38.0,
            "token": "38",
        },
        "T_MANA_CLASH:0": {
            "fmt": "You drain %d mana.",
            "text": "You drain 206 mana.",
            "value": 206.0,
            "token": "206",
        },
        "T_MANA_CLASH:1": {
            "fmt": "You drain %d vim.",
            "text": "You drain 103 vim.",
            "value": 103.0,
            "token": "103",
        },
        "T_MANA_CLASH:2": {
            "fmt": "You drain %d positive energy.",
            "text": "You drain 51 positive energy.",
            "value": 51.0,
            "token": "51",
        },
        "T_RESOLVE:0": {
            "fmt": "You gain %d resistance.",
            "text": "You gain 42 resistance.",
            "value": 42.0,
            "token": "42",
        },
    }

    @staticmethod
    def _slot(slot_id, reason_code):
        return {
            "slot_id": slot_id,
            "kind": "numeric",
            "status": "sampled",
            "reason_code": reason_code,
            "transform": [],
            "call": None,
            "arg_values": {},
        }

    @staticmethod
    def _row(talent_id, slot_id, fmt, token, record_text, value, reason):
        return {
            "talent_id": talent_id,
            "name": talent_id,
            "formats": {
                "baseline": [
                    {
                        "ordinal": 1,
                        "format": fmt,
                        "args": [value],
                        "spans": [{"token": token}],
                    }
                ]
            },
            "texts": {"baseline": {"record": record_text}},
            "slots": [
                {
                    "slot_id": slot_id,
                    "kind": "numeric",
                    "status": "sampled",
                    "reason_code": reason,
                    "format_ordinal": 1,
                    "arg_index": 1,
                    "arg_values": {"baseline": value},
                    "call": None,
                    "transform": [],
                }
            ],
        }

    def test_map_accounts_for_exactly_the_five_targets(self):
        self.assertEqual(
            set(wiki.SOURCE_REVIEWED_F2C_CARRIERS), set(self.CARRIERS)
        )
        self.assertEqual(len(wiki.SOURCE_REVIEWED_F2C_CARRIERS), 5)

    def test_each_carrier_emits_its_fragment_template_args_rounding_source(self):
        for slot_id, expected in self.CARRIERS.items():
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, "expression_unverified")
                )
                self.assertEqual(rendered["status"], "ok")
                self.assertEqual(rendered["fragment"], expected["fragment"])
                self.assertEqual(rendered["template"], expected["template"])
                self.assertEqual(rendered["args"], expected["args"])
                self.assertEqual(rendered["rounding"], expected["rounding"])
                self.assertEqual(rendered["source"], expected["source"])
                self.assertIsNone(rendered.get("literal"))
                self.assertNotIn("<x>", rendered["fragment"])

    def test_raw_discovery_reason_also_resolves(self):
        for slot_id in self.CARRIERS:
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, "no_transform_fit")
                )
                self.assertEqual(rendered["status"], "ok")
                self.assertEqual(
                    rendered["fragment"], self.CARRIERS[slot_id]["fragment"]
                )

    def test_antimagic_prodigy_multiplier_stays_in_notes_not_fragment(self):
        rendered = wiki.render_slot(
            "T_ANTIMAGIC_SHIELD",
            self._slot("T_ANTIMAGIC_SHIELD:0", "expression_unverified"),
        )
        self.assertEqual(rendered["status"], "ok")
        self.assertNotIn("T_TRICKY_DEFENSES", rendered["fragment"])
        self.assertNotIn("combatStatScale", rendered["fragment"])
        notes = rendered["notes"]
        self.assertEqual(len(notes), 1)
        note = notes[0]
        self.assertEqual(note["kind"], "state_dependent")
        self.assertEqual(note["source"], "source_reviewed")
        self.assertIn("T_TRICKY_DEFENSES", note["text"])
        self.assertIn("1 + combatStatScale(Cun, 0.1, 0.5)", note["text"])
        self.assertIn("uber/cun.lua:77", note["source_ref"])
        self.assertIn("antimagic.lua:133-138", note["source_ref"])

    def test_reason_gate_fails_closed_for_unexpected_reason(self):
        for slot_id in self.CARRIERS:
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, "conditional_value")
                )
                self.assertEqual(rendered["status"], "no_annotation")
                self.assertEqual(rendered["reason"], "conditional_value")
                self.assertIsNone(rendered.get("fragment"))
                self.assertIsNone(rendered.get("source"))

    def test_export_marks_carrier_and_pagegen_substitutes_each_page(self):
        for slot_id, expected in self.CARRIERS.items():
            case = self.PAGE_CASES[slot_id]
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                row = self._row(
                    talent_id,
                    slot_id,
                    case["fmt"],
                    case["token"],
                    case["text"],
                    case["value"],
                    "expression_unverified",
                )
                payload = export.build_export([row], [talent_id])
                talent = payload["talents"][talent_id]
                self.assertEqual(talent["layout"], "verified")
                self.assertEqual(talent["placeholders"], 1)
                self.assertEqual(
                    talent["description"],
                    case["fmt"].replace(
                        "%d", "#slot{" + slot_id + "}"
                    ),
                )
                self.assertEqual(
                    pagegen.render_description(talent, payload["slots"]),
                    case["fmt"].replace("%d", expected["fragment"]),
                )


class F2cLiteralSourceReviewTests(unittest.TestCase):
    """F2c-2: Feed and Unarmed Mastery accessor literals."""

    LITERALS = {
        "T_FEED:0": (
            "sqrt(Talent Level) * 2 + Mindpower * 0.02",
            "game/modules/tome/data/talents/cursed/dark-sustenance.lua:32-33",
            "conditional_value",
        ),
        "T_UNARMED_MASTERY:1": (
            "0.5 * Character Level",
            "game/modules/tome/data/talents/techniques/unarmed-training.lua:73",
            "character_level_atom_unavailable",
        ),
    }

    PAGE_CASES = {
        "T_FEED:0": {
            "fmt": "Draws %0.1f hate per turn.",
            "text": "Draws 3.6 hate per turn.",
            "value": 3.6,
            "token": "3.6",
        },
        "T_UNARMED_MASTERY:1": {
            "fmt": "Physical power bonus: %0.1f.",
            "text": "Physical power bonus: 12.5.",
            "value": 12.5,
            "token": "12.5",
        },
    }

    @staticmethod
    def _slot(slot_id, reason_code):
        return {
            "slot_id": slot_id,
            "kind": "numeric",
            "status": "sampled",
            "reason_code": reason_code,
            "transform": [],
            "call": None,
            "arg_values": {},
        }

    @staticmethod
    def _row(talent_id, slot_id, fmt, token, record_text, value, reason):
        return {
            "talent_id": talent_id,
            "name": talent_id,
            "formats": {
                "baseline": [
                    {
                        "ordinal": 1,
                        "format": fmt,
                        "args": [value],
                        "spans": [{"token": token}],
                    }
                ]
            },
            "texts": {"baseline": {"record": record_text}},
            "slots": [
                {
                    "slot_id": slot_id,
                    "kind": "numeric",
                    "status": "sampled",
                    "reason_code": reason,
                    "format_ordinal": 1,
                    "arg_index": 1,
                    "arg_values": {"baseline": value},
                    "call": None,
                    "transform": [],
                }
            ],
        }

    def test_both_slots_emit_their_exact_literal(self):
        for slot_id, (text, source, reason) in self.LITERALS.items():
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, reason)
                )
                self.assertEqual(rendered["status"], "literal")
                self.assertEqual(
                    rendered["literal"], {"text": text, "source": source}
                )
                self.assertIsNone(rendered["fragment"])
                self.assertIsNone(rendered["template"])
                self.assertIsNone(rendered["reason"])
                self.assertNotIn("{{", text)
                self.assertNotIn("}}", text)

    def test_unarmed_slot_no_longer_hits_the_sqrt_blocker(self):
        self.assertNotIn("T_UNARMED_MASTERY:1", wiki.SOURCE_REVIEWED_SQRT)
        for reason in (
            "character_level_atom_unavailable",
            "conditional_value",
        ):
            with self.subTest(reason=reason):
                rendered = wiki.render_slot(
                    "T_UNARMED_MASTERY",
                    self._slot("T_UNARMED_MASTERY:1", reason),
                )
                self.assertEqual(rendered["status"], "literal")
                self.assertIsNone(rendered.get("reason_detail"))
                self.assertNotEqual(rendered.get("reason"), reason)

    def test_each_entry_fails_closed_for_a_different_reason(self):
        wrong = {
            "T_FEED:0": "assumed_static",
            "T_UNARMED_MASTERY:1": "assumed_static",
        }
        for slot_id, reason in wrong.items():
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, reason)
                )
                self.assertEqual(rendered["status"], "no_annotation")
                self.assertEqual(rendered["reason"], reason)
                self.assertIsNone(rendered.get("literal"))

    def test_feed_conditional_entry_and_unarmed_guard_are_present(self):
        feed = wiki.SOURCE_REVIEWED_CONDITIONAL["T_FEED:0"]
        self.assertEqual(
            feed["literal"],
            {
                "text": "sqrt(Talent Level) * 2 + Mindpower * 0.02",
                "source": (
                    "game/modules/tome/data/talents/cursed/"
                    "dark-sustenance.lua:32-33"
                ),
            },
        )
        unarmed = wiki.SOURCE_REVIEWED_CONDITIONAL["T_UNARMED_MASTERY:1"]
        self.assertEqual(
            set(unarmed["from_reason"]),
            {"character_level_atom_unavailable", "conditional_value"},
        )
        self.assertEqual(unarmed["literal"]["text"], "0.5 * Character Level")

    def test_existing_sqrt_literals_and_reasons_are_unchanged(self):
        expected = {
            "T_WEAPONS_MASTERY:0": "100 * sqrt(Talent Level / 5) / 1.5",
            "T_KNIFE_MASTERY:0": "100 * sqrt(Talent Level / 5) / 1.5",
            "T_SLING_MASTERY:0": "100 * sqrt(Talent Level / 5) / 1.5",
            "T_STAFF_MASTERY:0": "100 * sqrt(Talent Level / 5) / 1.5",
            "T_UNARMED_MASTERY:0": "100 * sqrt(Talent Level / 5) / 1.5",
            "T_STRENGTH_OF_PURPOSE:0": "100 * sqrt(Talent Level / 5) / 1.5",
            "T_STEAMSAW_MASTERY:0": "100 * sqrt(Talent Level / 5) / 1.5",
            "T_PSIBLADES:0": "1.076 + 0.324 * sqrt(Talent Level)",
            "T_PSIBLADES:1": "0.65 + 0.51 * sqrt(Talent Level)",
            "T_PSIBLADES:2": "1.076 + 0.324 * sqrt(Talent Level)",
            "T_PSIBLADES:3": "100 * sqrt(Talent Level / 5) / 1.5",
        }
        self.assertEqual(set(wiki.SOURCE_REVIEWED_SQRT), set(expected))
        for slot_id, text in expected.items():
            self.assertEqual(
                wiki.SOURCE_REVIEWED_SQRT[slot_id]["literal"]["text"], text
            )
            self.assertNotIn("reason", wiki.SOURCE_REVIEWED_SQRT[slot_id])

    def test_export_marks_literal_and_pagegen_assembles_each_page(self):
        for slot_id, (text, _source, reason) in self.LITERALS.items():
            case = self.PAGE_CASES[slot_id]
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                row = self._row(
                    talent_id,
                    slot_id,
                    case["fmt"],
                    case["token"],
                    case["text"],
                    case["value"],
                    reason,
                )
                payload = export.build_export([row], [talent_id])
                talent = payload["talents"][talent_id]
                self.assertEqual(talent["layout"], "verified")
                self.assertEqual(talent["placeholders"], 1)
                self.assertEqual(
                    talent["description"],
                    case["fmt"].replace(
                        "%0.1f", "#slot{" + slot_id + "}"
                    ),
                )
                self.assertEqual(
                    pagegen.render_description(talent, payload["slots"]),
                    case["fmt"].replace("%0.1f", text),
                )


class F2dVariableTextTests(unittest.TestCase):
    """F2d: descriptive plain text for the seven equipment/state slots."""

    SLOTS = {
        "T_LIFE_SUPPORT:0": {
            "reasons": ("equipment_state",),
            "text": "inscription-dependent",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                "other.lua:115-117"
            ),
            "kind": "equipment_state",
            "note": (
                "Efficiency comes from the equipped inscription's power plus "
                "inc_stat "
                "(game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                "other.lua:115-117)."
            ),
        },
        "T_LIFE_SUPPORT:1": {
            "reasons": ("equipment_state",),
            "text": "inscription-dependent",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                "other.lua:115-117"
            ),
            "kind": "equipment_state",
            "note": (
                "Cooldown modifier comes from the equipped inscription "
                "(game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                "other.lua:115-117)."
            ),
        },
        "T_MOLTEN_METAL:1": {
            "reasons": ("conditional_value", "state_dependent"),
            "text": "stack-dependent",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                "furnace.lua:62,69-72,97"
            ),
            "kind": "state_dependent",
            "note": (
                "The current reduction efficiency depends on active Molten "
                "Points (up to 10), which are removed on rest or run; the "
                "displayed value is state-dependent, not a fixed formula "
                "(game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                "furnace.lua:62,69-72,97)."
            ),
        },
        "T_PSYCHOMETRY:2": {
            "reasons": ("equipment_state",),
            "text": "the total material level of worn objects",
            "source": (
                "game/modules/tome/data/talents/psionic/mentalism.lua:30-41"
            ),
            "kind": "equipment_state",
            "note": (
                "The current bonus sums the material level of qualifying worn "
                "objects "
                "(game/modules/tome/data/talents/psionic/mentalism.lua:30-41)."
            ),
        },
        "T_PUSH_KICK:0": {
            "reasons": ("state_dependent",),
            "text": "stance-dependent",
            "source": (
                "game/modules/tome/data/talents/techniques/"
                "unarmed-discipline.lua:39; "
                "game/modules/tome/data/talents/techniques/"
                "techniques.lua:272-279"
            ),
            "kind": "state_dependent",
            "note": (
                "Damage adds getStrikingStyle(), which changes while Striking "
                "Stance is active "
                "(game/modules/tome/data/talents/techniques/"
                "unarmed-discipline.lua:39; "
                "game/modules/tome/data/talents/techniques/"
                "techniques.lua:272-279)."
            ),
        },
        "T_SHOCKWAVE_BOMB:0": {
            "reasons": ("equipment_state",),
            "text": "gem-dependent",
            "source": (
                "game/modules/tome/data/talents/spells/explosives.lua:291-293"
            ),
            "kind": "equipment_state",
            "note": (
                "Damage is 1 only without an alchemist gem; with ammo it uses "
                "the gem power and Spellpower "
                "(game/modules/tome/data/talents/spells/"
                "explosives.lua:291-293)."
            ),
        },
        "T_THROW_BOMB:0": {
            "reasons": ("equipment_state",),
            "text": "gem-dependent",
            "source": (
                "game/modules/tome/data/talents/spells/explosives.lua:140-143"
            ),
            "kind": "equipment_state",
            "note": (
                "Damage is 1 only without an alchemist gem; with ammo it uses "
                "the gem power and Spellpower "
                "(game/modules/tome/data/talents/spells/"
                "explosives.lua:140-143)."
            ),
        },
        "T_BALANCE:2": {
            "reasons": ("state_dependent",),
            "text": "the accumulated solipsism threshold",
            "source": (
                "game/modules/tome/data/talents/psionic/solipsism.lua:44,78,101"
            ),
            "kind": "state_dependent",
            "note": (
                "The threshold accumulates from learning Solipsism/Balance and "
                "is not a fixed talent-local constant "
                "(game/modules/tome/data/talents/psionic/"
                "solipsism.lua:44,78,101)."
            ),
        },
        "T_BLOCK:0": {
            "reasons": ("equipment_state",),
            "text": "a shield-dependent amount",
            "source": "game/modules/tome/data/talents/misc/objects.lua:276",
            "kind": "equipment_state",
            "note": (
                "The block value is combatShieldBlock() from the equipped "
                "shield (game/modules/tome/data/talents/misc/objects.lua:276)."
            ),
        },
        "T_DIG_OBJECT:0": {
            "reasons": ("equipment_state",),
            "text": "a number of turns set by the best available digger",
            "source": (
                "game/modules/tome/data/talents/misc/objects.lua:496-500,539"
            ),
            "kind": "equipment_state",
            "note": (
                "The duration comes from the best digger in your inventory, "
                "with a fallback of 100 "
                "(game/modules/tome/data/talents/misc/objects.lua:496-500,539)."
            ),
        },
    }

    WRONG_REASON = {
        "T_LIFE_SUPPORT:0": "conditional_value",
        "T_LIFE_SUPPORT:1": "conditional_value",
        "T_MOLTEN_METAL:1": "assumed_static",
        "T_PSYCHOMETRY:2": "conditional_value",
        "T_PUSH_KICK:0": "conditional_value",
        "T_SHOCKWAVE_BOMB:0": "conditional_value",
        "T_THROW_BOMB:0": "conditional_value",
        "T_BALANCE:2": "conditional_value",
        "T_BLOCK:0": "conditional_value",
        "T_DIG_OBJECT:0": "conditional_value",
    }

    @staticmethod
    def _slot(slot_id, reason, status="sampled"):
        return {
            "slot_id": slot_id,
            "kind": "numeric",
            "status": status,
            "reason_code": reason,
            "transform": [],
            "call": None,
            "arg_values": {},
        }

    @staticmethod
    def _correlated(slot_id):
        return {
            "slot_id": slot_id,
            "kind": "numeric",
            "status": "correlated",
            "call": {"fn": "getTalentLevel", "kind": "observation"},
            "arg_values": {"effective-1": 1.0, "effective-5": 5.0},
            "transform": [],
        }

    def test_reviewed_map_has_the_reviewed_rows(self):
        self.assertEqual(
            set(wiki.SOURCE_REVIEWED_VARIABLE),
            set(self.SLOTS)
            | {
                "T_ANOMALY_DISPLACEMENT_SHIELD:0",
                "T_ANOMALY_FLAWED_DESIGN:1",
                "T_BARRIER:0",
                "T_BONE_ARMOUR:1",
                "T_FORCEFIELD:1",
                "T_FURNACE_VENT:1",
                "T_SHED_SKIN:0",
                "T_AGILE_GUNNER:2",
                "T_BREATH_CONTROL:2",
                "T_CAUSTIC_GOLEM:2",
                "T_GESTURE_OF_POWER:2",
                "T_HASTE_OF_THE_DOOMED:0",
                "T_ICE_ARMOUR:2",
                "T_LEAVES_TIDE:2",
                "T_NATURE_S_EQUILIBRIUM:2",
                "T_NULLMAIL:2",
                "T_OSMOSIS_SHIELD:1",
                "T_POSSESS:1",
                "T_POWER_IS_MONEY:2",
                "T_SKULLCRACKER:0",
                "T_DEFLECTION:3",
                "T_DRAKE-INFUSED_BLOOD:5",
                "T_DUAL_WEAPON_DEFENSE:3",
                "T_GESTURE_OF_GUARDING:0",
                "T_ELDRITCH_INFUSION:3",
                "T_ELDRITCH_STONE:0",
                "T_BLACK_HOLE:5",
                "T_QUANTUM_TUNNELLING:1",
                "T_STRAFE:1",
                "T_STRAFE:2",
                "T_THERMAL_BALANCE:0",
                "T_THERMAL_BALANCE:1",
                "T_CALL_OF_THE_OOZE:0",
                "T_CALL_OF_THE_OOZE:1",
                "T_SUPERNOVA:3",
                "T_WILLFUL_STRIKE:3",
                "T_BLAST:4",
                "T_GESTURE_OF_PAIN:3",
                "T_GESTURE_OF_PAIN:4",
                "T_TRICK_SHOT:3",
                "T_INCINERATING_BLOWS:1",
                "T_KINETIC_LEECH:3",
                "T_KINETIC_LEECH:5",
                "T_SKIRMISHER_THROAT_SMASHER:2",
                "T_SKIRMISHER_THROAT_SMASHER:3",
                "T_PLASMA_BOLT:1",
                "T_PLASMA_BOLT:3",
                "T_SOLIPSISM:5",
                "T_CHARGE_LEECH:0",
                "T_CHARGE_LEECH:5",
                "T_THERMAL_LEECH:3",
                "T_THERMAL_LEECH:5",
                "T_DISRUPTION_SHIELD:2",
                "T_DISRUPTION_SHIELD:3",
                "T_DISRUPTION_SHIELD:5",
                "T_DISRUPTION_SHIELD:6",
                "T_HEAVY_WEAPON_EXPERTISE:0",
                "T_HEAVY_WEAPON_EXPERTISE:3",
                "T_HEAVY_WEAPON_EXPERTISE:6",
                "T_UNSEEN_FORCE:8",
                "T_WEAPON_MANIFOLD:1",
                "T_WEAPON_MANIFOLD:5",
                "T_WEAPON_MANIFOLD:6",
                "T_WEAPON_MANIFOLD:9",
                "T_GLYPHS:3",
                "T_GLYPHS:5",
                "T_GLYPHS:8",
                "T_GLYPHS:9",
                "T_THROWING_KNIVES:8",
                "T_THROWING_KNIVES:9",
                "T_THROWING_KNIVES:10",
                "T_THROWING_KNIVES:13",
            },
        )
        self.assertEqual(len(wiki.SOURCE_REVIEWED_VARIABLE), 82)

    def test_each_slot_emits_its_reviewed_variable_text_and_note(self):
        for slot_id, case in self.SLOTS.items():
            talent_id = slot_id.split(":", 1)[0]
            for reason in case["reasons"]:
                with self.subTest(slot=slot_id, reason=reason):
                    rendered = wiki.render_slot(
                        talent_id, self._slot(slot_id, reason)
                    )
                    self.assertEqual(rendered["status"], "variable")
                    self.assertEqual(
                        rendered["variable"],
                        {"text": case["text"], "source": case["source"]},
                    )
                    self.assertEqual(rendered["source"], case["source"])
                    self.assertIsNone(rendered["fragment"])
                    self.assertIsNone(rendered["literal"])
                    self.assertIsNone(rendered["template"])
                    self.assertIsNone(rendered["reason"])
                    self.assertEqual(len(rendered["notes"]), 1)
                    note = rendered["notes"][0]
                    self.assertEqual(note["text"], case["note"])
                    self.assertEqual(note["kind"], case["kind"])
                    self.assertEqual(note["source"], "source_reviewed")
                    self.assertEqual(note["source_ref"], case["source"])
                    self.assertNotIn("{{", case["text"])
                    self.assertNotIn("}}", case["text"])

    def test_each_row_fails_closed_for_a_foreign_reason(self):
        for slot_id, reason in self.WRONG_REASON.items():
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, reason)
                )
                self.assertEqual(rendered["status"], "no_annotation")
                self.assertEqual(rendered["reason"], reason)
                self.assertNotIn("variable", rendered)

    def test_static_review_reason_is_the_variable_guard(self):
        for slot_id, case in self.SLOTS.items():
            if case["reasons"] == ("conditional_value", "state_dependent"):
                continue
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, "assumed_static")
                )
                self.assertEqual(rendered["status"], "variable")
                self.assertEqual(rendered["variable"]["text"], case["text"])

    def test_review_never_overrides_a_correlated_slot(self):
        for slot_id in self.SLOTS:
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._correlated(slot_id)
                )
                self.assertEqual(rendered["status"], "ok")
                self.assertIsNotNone(rendered["fragment"])
                self.assertNotEqual(rendered["status"], "variable")
                self.assertNotIn("variable", rendered)

    def test_pagegen_substitutes_the_plain_text_for_each_slot(self):
        for slot_id, case in self.SLOTS.items():
            with self.subTest(slot=slot_id):
                talent = {
                    "talent_id": slot_id.split(":", 1)[0],
                    "description": f"Value #slot{{{slot_id}}}.",
                }
                slots = {
                    slot_id: {
                        "slot_id": slot_id,
                        "status": "variable",
                        "variable": {
                            "text": case["text"],
                            "source": case["source"],
                        },
                    }
                }
                self.assertEqual(
                    pagegen.render_description(talent, slots),
                    f"Value {case['text']}.",
                )
                page = pagegen.assemble_page(talent, slots)
                self.assertEqual(page["slots"][0]["kind"], "variable")
                self.assertEqual(page["slots"][0]["text"], case["text"])

    def test_variable_text_rejects_template_markup_x_and_placeholders(self):
        for bad in ("{{cts|1|4}}", "<x>", "#slot{T_X:0}"):
            with self.subTest(text=bad):
                talent = {
                    "talent_id": "T_X",
                    "description": "Value #slot{T_X:0}.",
                }
                slots = {
                    "T_X:0": {
                        "slot_id": "T_X:0",
                        "status": "variable",
                        "variable": {
                            "text": bad,
                            "source": "data/talents/sample.lua:1",
                        },
                    }
                }
                with self.assertRaises(pagegen.PageAssemblyError) as caught:
                    pagegen.render_description(talent, slots)
                self.assertEqual(caught.exception.slot_id, "T_X:0")

    def test_export_marks_the_variable_span_and_pagegen_assembles(self):
        row = {
            "talent_id": "T_LIFE_SUPPORT",
            "name": "Life Support",
            "formats": {
                "baseline": [
                    {
                        "ordinal": 1,
                        "format": "Efficiency %d%%.",
                        "args": [0],
                        "spans": [{"token": "0"}],
                    }
                ]
            },
            "texts": {"baseline": {"record": "Efficiency 0%."}},
            "slots": [
                {
                    "slot_id": "T_LIFE_SUPPORT:0",
                    "kind": "numeric",
                    "status": "sampled",
                    "reason_code": "equipment_state",
                    "format_ordinal": 1,
                    "arg_index": 1,
                    "arg_values": {"baseline": 0},
                    "call": None,
                    "transform": [],
                }
            ],
        }
        payload = export.build_export([row], ["T_LIFE_SUPPORT"])
        talent = payload["talents"]["T_LIFE_SUPPORT"]
        self.assertEqual(talent["layout"], "verified")
        self.assertEqual(talent["placeholders"], 1)
        self.assertEqual(
            talent["description"],
            "Efficiency #slot{T_LIFE_SUPPORT:0}%.",
        )
        self.assertEqual(
            payload["slots"]["T_LIFE_SUPPORT:0"]["status"], "variable"
        )
        self.assertEqual(
            pagegen.render_description(talent, payload["slots"]),
            "Efficiency inscription-dependent%.",
        )

    def test_existing_status_buckets_are_unchanged(self):
        self.assertNotIn(pagegen.VARIABLE_STATUS, pagegen.SAMPLED_STATUSES)
        self.assertNotIn("variable", pagegen.FRAGMENT_STATUSES)
        self.assertEqual(
            pagegen.SAMPLED_STATUSES,
            frozenset({"no_annotation", "unsupported"}),
        )
        literal = pagegen._resolve_slot(
            "T_X",
            "T_X:0",
            {
                "T_X:0": {
                    "slot_id": "T_X:0",
                    "status": "literal",
                    "literal": {
                        "text": "2",
                        "source": "data/talents/sample.lua:1",
                    },
                }
            },
        )
        self.assertEqual(literal["kind"], "literal")
        ok = pagegen._resolve_slot(
            "T_X",
            "T_X:0",
            {"T_X:0": {"slot_id": "T_X:0", "status": "ok", "fragment": "{{cts|1|4}}"}},
        )
        self.assertEqual(ok["kind"], "fragment")
        sampled = {
            "T_X:0": {
                "slot_id": "T_X:0",
                "status": "no_annotation",
                "reason": "equipment_state",
            }
        }
        with self.assertRaises(pagegen.PageAssemblyError):
            pagegen._resolve_slot("T_X", "T_X:0", sampled)

class F3HardTailTests(unittest.TestCase):
    """F3: the two stubbed-randomness anomalies and Shaloren Speed."""

    ANOMALIES = {
        "T_ANOMALY_DISPLACEMENT_SHIELD:0": {
            "source": (
                "game/modules/tome/data/talents/chronomancy/"
                "anomalies.lua:28-31,272"
            ),
            "note": (
                "The value is drawn from stubbed randomness; "
                "getAnomalyDamage wraps the deterministic combatScale result in "
                "rng.avg(dam / 3, dam, 3), so it is not a fixed formula "
                "(game/modules/tome/data/talents/chronomancy/"
                "anomalies.lua:28-31,272)."
            ),
        },
        "T_ANOMALY_FLAWED_DESIGN:1": {
            "source": (
                "game/modules/tome/data/talents/chronomancy/"
                "anomalies.lua:39-42,1356"
            ),
            "note": (
                "The value is drawn from stubbed randomness; "
                "getAnomalyEffectPower wraps the deterministic combatScale "
                "result in ceil(rng.avg(dam / 2, dam, 3)), so it is not a fixed "
                "formula (game/modules/tome/data/talents/chronomancy/"
                "anomalies.lua:39-42,1356)."
            ),
        },
    }

    SHALOREN_SLOT = "T_SHALOREN_SPEED:0"
    SHALOREN_TEXT = (
        "100 * combatStatScale(max(Dexterity, Magic), 0.1, 0.476)"
    )
    SHALOREN_SOURCE = (
        "game/modules/tome/data/talents/misc/races.lua:173; "
        "game/modules/tome/class/interface/Combat.lua:1574-1589"
    )

    @staticmethod
    def _slot(slot_id, reason=None, status="sampled", call_fn="combatScale"):
        slot = {
            "slot_id": slot_id,
            "kind": "numeric",
            "status": status,
            "reason_code": reason,
            "transform": [],
            "call": {"fn": call_fn, "kind": "primitive"},
            "arg_values": {},
        }
        if status == "correlated":
            slot.update(
                {
                    "call_args": [40, 0.1, 0.476],
                    "call_args_stable": False,
                    "call_args_unstable": [0],
                }
            )
        return slot

    def test_anomalies_emit_variable_text_and_the_verbatim_note(self):
        for slot_id, case in self.ANOMALIES.items():
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, "stubbed_randomness")
                )
                self.assertEqual(rendered["status"], "variable")
                self.assertEqual(
                    rendered["variable"],
                    {"text": "a randomized value", "source": case["source"]},
                )
                self.assertEqual(rendered["source"], case["source"])
                self.assertIsNone(rendered["fragment"])
                self.assertIsNone(rendered["literal"])
                self.assertIsNone(rendered["template"])
                self.assertIsNone(rendered["reason"])
                self.assertEqual(len(rendered["notes"]), 1)
                note = rendered["notes"][0]
                self.assertEqual(note["text"], case["note"])
                self.assertEqual(note["kind"], "stubbed_randomness")
                self.assertIsNone(note["evidence"])
                self.assertEqual(note["source"], "source_reviewed")
                self.assertEqual(note["source_ref"], case["source"])
                self.assertNotIn("{{", rendered["variable"]["text"])
                self.assertNotIn("<x>", rendered["variable"]["text"])

    def test_correlated_anomaly_slots_reach_the_variable_review(self):
        for slot_id in self.ANOMALIES:
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id,
                    self._slot(slot_id, status="correlated"),
                )
                self.assertEqual(rendered["status"], "variable")
                self.assertEqual(
                    rendered["variable"]["text"], "a randomized value"
                )

    def test_shaloren_speed_emits_the_exact_literal(self):
        rendered = wiki.render_slot(
            "T_SHALOREN_SPEED",
            self._slot(
                self.SHALOREN_SLOT,
                "unsupported",
                call_fn="combatStatScale",
            ),
        )
        self.assertEqual(rendered["status"], "literal")
        self.assertIsNone(rendered["fragment"])
        self.assertIsNone(rendered["template"])
        self.assertIsNone(rendered["reason"])
        self.assertEqual(
            rendered["literal"],
            {"text": self.SHALOREN_TEXT, "source": self.SHALOREN_SOURCE},
        )
        self.assertNotIn("{{", self.SHALOREN_TEXT)
        self.assertNotIn("<x>", self.SHALOREN_TEXT)

    def test_correlated_shaloren_slot_reaches_the_literal_review(self):
        rendered = wiki.render_slot(
            "T_SHALOREN_SPEED",
            self._slot(
                self.SHALOREN_SLOT,
                status="correlated",
                call_fn="combatStatScale",
            ),
        )
        self.assertEqual(rendered["status"], "literal")
        self.assertEqual(
            rendered["literal"],
            {"text": self.SHALOREN_TEXT, "source": self.SHALOREN_SOURCE},
        )

    def test_each_new_row_fails_closed_for_a_foreign_reason(self):
        for slot_id in self.ANOMALIES:
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, "equipment_state")
                )
                self.assertNotEqual(rendered["status"], "variable")
                self.assertNotIn("variable", rendered)
        rendered = wiki.render_slot(
            "T_SHALOREN_SPEED",
            self._slot(
                self.SHALOREN_SLOT,
                "conditional_value",
                call_fn="combatStatScale",
            ),
        )
        self.assertNotEqual(rendered["status"], "literal")
        self.assertIsNone(rendered.get("literal"))

    def test_review_rows_do_not_override_correlated_slots(self):
        for slot_id in list(self.ANOMALIES) + [self.SHALOREN_SLOT]:
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                observed = {
                    "slot_id": slot_id,
                    "kind": "numeric",
                    "status": "correlated",
                    "call": {"fn": "getTalentLevel", "kind": "observation"},
                    "arg_values": {"effective-1": 1.0, "effective-5": 5.0},
                    "transform": [],
                }
                rendered = wiki.render_slot(talent_id, observed)
                self.assertEqual(rendered["status"], "ok")
                self.assertIsNotNone(rendered["fragment"])
                self.assertNotIn("variable", rendered)
                self.assertIsNone(rendered.get("literal"))

    def test_export_pages_assemble_the_three_hard_tail_slots(self):
        displacement = {
            "talent_id": "T_ANOMALY_DISPLACEMENT_SHIELD",
            "name": "Displacement Shield",
            "formats": {
                "baseline": [
                    {
                        "ordinal": 1,
                        "format": "Once the maximum damage (%d) is absorbed.",
                        "args": [83],
                        "spans": [{"token": "83"}],
                    }
                ]
            },
            "texts": {
                "baseline": {
                    "record": "Once the maximum damage (83) is absorbed."
                }
            },
            "slots": [
                {
                    "slot_id": "T_ANOMALY_DISPLACEMENT_SHIELD:0",
                    "kind": "numeric",
                    "status": "correlated",
                    "format_ordinal": 1,
                    "arg_index": 1,
                    "arg_values": {"baseline": 83.0},
                    "call": {"fn": "combatScale", "kind": "primitive", "ordinal": 1},
                    "transform": ["scale:4/3"],
                }
            ],
        }
        flawed = {
            "talent_id": "T_ANOMALY_FLAWED_DESIGN",
            "name": "Flawed Design",
            "formats": {
                "baseline": [
                    {
                        "ordinal": 1,
                        "format": (
                            "Reduces the resistances of up to five targets in "
                            "a ball of radius %d by %d%%."
                        ),
                        "args": [14, 14],
                        "spans": [{"token": "14"}, {"token": "14"}],
                    }
                ]
            },
            "texts": {
                "baseline": {
                    "record": (
                        "Reduces the resistances of up to five targets in "
                        "a ball of radius 14 by 14%."
                    )
                }
            },
            "slots": [
                {
                    "slot_id": "T_ANOMALY_FLAWED_DESIGN:0",
                    "kind": "numeric",
                    "status": "correlated",
                    "format_ordinal": 1,
                    "arg_index": 1,
                    "arg_values": {"effective-1": 1.0, "effective-5": 5.0},
                    "call": {"fn": "getTalentLevel", "kind": "observation"},
                    "transform": [],
                },
                {
                    "slot_id": "T_ANOMALY_FLAWED_DESIGN:1",
                    "kind": "numeric",
                    "status": "correlated",
                    "format_ordinal": 1,
                    "arg_index": 2,
                    "arg_values": {"baseline": 14.0},
                    "call": {"fn": "combatScale", "kind": "primitive", "ordinal": 2},
                    "transform": ["scale:3/4", "ceil"],
                },
            ],
        }
        shaloren = {
            "talent_id": "T_SHALOREN_SPEED",
            "name": "Shaloren Speed",
            "formats": {
                "baseline": [
                    {
                        "ordinal": 1,
                        "format": (
                            "Call upon the grace of the Eternals to increase "
                            "your global speed by %d%% for 5 turns."
                        ),
                        "args": [27],
                        "spans": [{"token": "27"}],
                    }
                ]
            },
            "texts": {
                "baseline": {
                    "record": (
                        "Call upon the grace of the Eternals to increase "
                        "your global speed by 27% for 5 turns."
                    )
                }
            },
            "slots": [
                {
                    "slot_id": "T_SHALOREN_SPEED:0",
                    "kind": "numeric",
                    "status": "correlated",
                    "format_ordinal": 1,
                    "arg_index": 1,
                    "arg_values": {"baseline": 27.389071113592344},
                    "call": {
                        "fn": "combatStatScale",
                        "kind": "primitive",
                        "ordinal": 1,
                    },
                    "transform": ["mul100"],
                    "call_args": [40, 0.1, 0.476],
                    "call_args_stable": False,
                    "call_args_unstable": [0],
                }
            ],
        }
        payload = export.build_export(
            [displacement, flawed, shaloren],
            [
                "T_ANOMALY_DISPLACEMENT_SHIELD",
                "T_ANOMALY_FLAWED_DESIGN",
                "T_SHALOREN_SPEED",
            ],
        )
        self.assertEqual(
            payload["slots"]["T_ANOMALY_DISPLACEMENT_SHIELD:0"]["status"],
            "variable",
        )
        self.assertEqual(
            payload["slots"]["T_ANOMALY_FLAWED_DESIGN:1"]["status"],
            "variable",
        )
        self.assertEqual(
            payload["slots"]["T_SHALOREN_SPEED:0"]["status"], "literal"
        )
        displacement_desc = pagegen.render_description(
            payload["talents"]["T_ANOMALY_DISPLACEMENT_SHIELD"],
            payload["slots"],
        )
        self.assertEqual(
            displacement_desc,
            "Once the maximum damage (a randomized value) is absorbed.",
        )
        flawed_desc = pagegen.render_description(
            payload["talents"]["T_ANOMALY_FLAWED_DESIGN"],
            payload["slots"],
        )
        self.assertIn("by a randomized value%", flawed_desc)
        self.assertNotIn("#slot{", flawed_desc)
        shaloren_desc = pagegen.render_description(
            payload["talents"]["T_SHALOREN_SPEED"],
            payload["slots"],
        )
        self.assertIn(
            "by " + self.SHALOREN_TEXT + "% for 5 turns",
            shaloren_desc,
        )

    def test_existing_f2d_variable_rows_and_literals_are_unchanged(self):
        life = wiki.render_slot(
            "T_LIFE_SUPPORT",
            self._slot("T_LIFE_SUPPORT:0", "equipment_state"),
        )
        self.assertEqual(life["status"], "variable")
        self.assertEqual(
            life["variable"]["text"], "inscription-dependent"
        )
        gesture = wiki.render_slot(
            "T_GESTURE_OF_MALICE",
            self._slot("T_GESTURE_OF_MALICE:0", "conditional_value"),
        )
        self.assertEqual(gesture["status"], "literal")
        self.assertEqual(
            gesture["literal"]["text"],
            "min(30, (sqrt(Talent Level) - 0.5) * 12)",
        )


class F4LastSixPagesTests(unittest.TestCase):
    """F4: close the six remaining sampled target pages."""

    PM = {
        "T_TIME_STOP:0": {
            "reason": "assumed_static",
            "fragment": (
                "max(1, ceil(floor(floor({{ctl|4|1|3}}) * PM) * Extension))"
            ),
            "template": "ctl",
            "args": ["4", "1", "3"],
            "rounding": None,
            "source": (
                "game/modules/tome/data/talents/chronomancy/"
                "speed-control.lua:102; "
                "game/modules/tome/data/talents/chronomancy/"
                "chronomancer.lua:188-202"
            ),
        },
        "T_ENTROPY:0": {
            "reason": "no_transform_fit",
            "fragment": (
                "max(1, ceil(floor(floor({{cts|1|7}}) * PM) * Extension))"
            ),
            "template": "cts",
            "args": ["1", "7"],
            "rounding": None,
            "source": (
                "game/modules/tome/data/talents/chronomancy/energy.lua:176; "
                "game/modules/tome/data/talents/chronomancy/"
                "chronomancer.lua:188-202"
            ),
        },
    }

    DEFILING_TEXT = (
        "(1 - combatTalentLimit(max(1, Talent Level - 4), 0, 0.95, 0.55)) * 100"
    )
    DEFILING_SOURCE = (
        "game/modules/tome/data/talents/cursed/cursed-aura.lua:42-43; "
        "game/modules/tome/data/talents/cursed/cursed-aura.lua:274"
    )

    VARIABLES = {
        "T_BALANCE:2": {
            "reason": "state_dependent",
            "text": "the accumulated solipsism threshold",
            "source": (
                "game/modules/tome/data/talents/psionic/solipsism.lua:44,78,101"
            ),
            "kind": "state_dependent",
            "note": (
                "The threshold accumulates from learning Solipsism/Balance and "
                "is not a fixed talent-local constant "
                "(game/modules/tome/data/talents/psionic/"
                "solipsism.lua:44,78,101)."
            ),
        },
        "T_BLOCK:0": {
            "reason": "equipment_state",
            "text": "a shield-dependent amount",
            "source": "game/modules/tome/data/talents/misc/objects.lua:276",
            "kind": "equipment_state",
            "note": (
                "The block value is combatShieldBlock() from the equipped "
                "shield (game/modules/tome/data/talents/misc/objects.lua:276)."
            ),
        },
        "T_DIG_OBJECT:0": {
            "reason": "equipment_state",
            "text": "a number of turns set by the best available digger",
            "source": (
                "game/modules/tome/data/talents/misc/objects.lua:496-500,539"
            ),
            "kind": "equipment_state",
            "note": (
                "The duration comes from the best digger in your inventory, "
                "with a fallback of 100 "
                "(game/modules/tome/data/talents/misc/objects.lua:496-500,539)."
            ),
        },
    }

    @staticmethod
    def _slot(slot_id, reason, status="sampled", call_fn=None):
        slot = {
            "slot_id": slot_id,
            "kind": "numeric",
            "status": status,
            "reason_code": reason,
            "transform": [],
            "call": None,
            "arg_values": {},
        }
        if call_fn is not None:
            slot["call"] = {"fn": call_fn, "kind": "observation"}
            slot["arg_values"] = {"effective-1": 1.0, "effective-5": 5.0}
        return slot

    def test_pm_extension_rows_emit_exact_fragments(self):
        for slot_id, expected in self.PM.items():
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, expected["reason"])
                )
                self.assertEqual(rendered["status"], "ok")
                self.assertEqual(rendered["fragment"], expected["fragment"])
                self.assertEqual(rendered["template"], expected["template"])
                self.assertEqual(rendered["args"], expected["args"])
                self.assertEqual(rendered["rounding"], expected["rounding"])
                self.assertEqual(rendered["source"], expected["source"])
                self.assertIsNone(rendered.get("literal"))
                self.assertIsNone(rendered.get("reason"))

    def test_defiling_touch_emits_the_exact_literal(self):
        rendered = wiki.render_slot(
            "T_DEFILING_TOUCH",
            self._slot("T_DEFILING_TOUCH:1", "assumed_static"),
        )
        self.assertEqual(rendered["status"], "literal")
        self.assertEqual(
            rendered["literal"],
            {"text": self.DEFILING_TEXT, "source": self.DEFILING_SOURCE},
        )
        self.assertIsNone(rendered.get("fragment"))
        self.assertIsNone(rendered.get("reason"))

    def test_variable_rows_emit_text_note_and_source(self):
        for slot_id, expected in self.VARIABLES.items():
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, expected["reason"])
                )
                self.assertEqual(rendered["status"], "variable")
                self.assertEqual(
                    rendered["variable"],
                    {"text": expected["text"], "source": expected["source"]},
                )
                self.assertEqual(rendered["source"], expected["source"])
                self.assertIsNone(rendered["fragment"])
                self.assertIsNone(rendered["literal"])
                self.assertIsNone(rendered["reason"])
                self.assertEqual(len(rendered["notes"]), 1)
                note = rendered["notes"][0]
                self.assertEqual(note["text"], expected["note"])
                self.assertEqual(note["kind"], expected["kind"])
                self.assertEqual(note["source"], "source_reviewed")
                self.assertEqual(note["source_ref"], expected["source"])

    def test_each_new_row_fails_closed_for_a_foreign_reason(self):
        foreign_pm = {
            "T_TIME_STOP:0": "conditional_value",
            "T_ENTROPY:0": "expression_unverified",
        }
        for slot_id, reason in foreign_pm.items():
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, reason)
                )
                self.assertEqual(rendered["status"], "no_annotation")
                self.assertEqual(rendered["reason"], reason)
                self.assertIsNone(rendered.get("fragment"))
        rendered = wiki.render_slot(
            "T_DEFILING_TOUCH",
            self._slot("T_DEFILING_TOUCH:1", "conditional_value"),
        )
        self.assertEqual(rendered["status"], "no_annotation")
        self.assertIsNone(rendered.get("literal"))
        foreign_variable = {
            "T_BALANCE:2": "conditional_value",
            "T_BLOCK:0": "state_dependent",
            "T_DIG_OBJECT:0": "state_dependent",
        }
        for slot_id, reason in foreign_variable.items():
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, reason)
                )
                self.assertNotEqual(rendered["status"], "variable")
                self.assertNotIn("variable", rendered)

    def test_review_rows_do_not_override_correlated_slots(self):
        for slot_id in list(self.PM) + ["T_DEFILING_TOUCH:1"] + list(
            self.VARIABLES
        ):
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id,
                    self._slot(
                        slot_id,
                        None,
                        status="correlated",
                        call_fn="getTalentLevel",
                    ),
                )
                self.assertEqual(rendered["status"], "ok")
                self.assertIsNotNone(rendered["fragment"])
                self.assertNotIn("variable", rendered)
                self.assertIsNone(rendered.get("literal"))

    def test_pagegen_assembles_all_six_affected_pages(self):
        pages = {
            "T_BALANCE": (
                "Learning this talent also increases your solipsism threshold "
                "by 10% (currently #slot{T_BALANCE:2}%).",
                "T_BALANCE:2",
                "currently the accumulated solipsism threshold%",
            ),
            "T_BLOCK": (
                "Reducing all non-Mind damage by #slot{T_BLOCK:0}.",
                "T_BLOCK:0",
                "damage by a shield-dependent amount.",
            ),
            "T_DEFILING_TOUCH": (
                "Curses have #slot{T_DEFILING_TOUCH:1}% reduction.",
                "T_DEFILING_TOUCH:1",
                self.DEFILING_TEXT + "% reduction",
            ),
            "T_DIG_OBJECT": (
                "Digging takes #slot{T_DIG_OBJECT:0} turns.",
                "T_DIG_OBJECT:0",
                "takes a number of turns set by the best available digger "
                "turns",
            ),
            "T_ENTROPY": (
                "Each turn, for the next #slot{T_ENTROPY:0} turns.",
                "T_ENTROPY:0",
                self.PM["T_ENTROPY:0"]["fragment"] + " turns",
            ),
            "T_TIME_STOP": (
                "Gain #slot{T_TIME_STOP:0} turns.  During this time your "
                "damage will be reduced by #slot{T_TIME_STOP:1}%.",
                "T_TIME_STOP:0",
                self.PM["T_TIME_STOP:0"]["fragment"] + " turns",
            ),
        }
        reasons = {
            slot_id: case["reason"] for slot_id, case in self.PM.items()
        }
        reasons.update(
            {slot_id: case["reason"] for slot_id, case in self.VARIABLES.items()}
        )
        reasons["T_DEFILING_TOUCH:1"] = "assumed_static"
        reasons["T_TIME_STOP:1"] = "assumed_static"
        for talent_id, (description, slot_id, expected) in pages.items():
            with self.subTest(talent=talent_id):
                slots = {
                    slot_id: wiki.render_slot(
                        talent_id, self._slot(slot_id, reasons[slot_id])
                    )
                }
                if talent_id == "T_TIME_STOP":
                    slots["T_TIME_STOP:1"] = wiki.render_slot(
                        talent_id,
                        self._slot("T_TIME_STOP:1", "assumed_static"),
                    )
                text = pagegen.render_description(
                    {"talent_id": talent_id, "description": description},
                    slots,
                )
                self.assertIn(expected, text)
                self.assertNotIn("#slot{", text)

    def test_existing_f2d_f3_and_prior_pm_rows_are_unchanged(self):
        life = wiki.render_slot(
            "T_LIFE_SUPPORT",
            self._slot("T_LIFE_SUPPORT:0", "equipment_state"),
        )
        self.assertEqual(life["status"], "variable")
        self.assertEqual(life["variable"]["text"], "inscription-dependent")
        anomaly = wiki.render_slot(
            "T_ANOMALY_DISPLACEMENT_SHIELD",
            self._slot(
                "T_ANOMALY_DISPLACEMENT_SHIELD:0", "stubbed_randomness"
            ),
        )
        self.assertEqual(anomaly["status"], "variable")
        self.assertEqual(anomaly["variable"]["text"], "a randomized value")
        self.assertEqual(
            wiki.SOURCE_REVIEWED_PM_EXTENSION_CARRIERS["T_TWIST_FATE:0"][
                "fragment"
            ],
            "max(1, ceil(floor(floor({{cts|1|6}}) * PM) * Extension))",
        )
        self.assertEqual(
            wiki.SOURCE_REVIEWED_PM_EXTENSION_CARRIERS["T_SEE_THE_THREADS:0"][
                "fragment"
            ],
            "max(1, ceil(floor(floor({{cts|4|16}}) * PM) * Extension))",
        )
        self.assertEqual(
            wiki.SOURCE_REVIEWED_PM_EXTENSION_CARRIERS["T_STATIC_HISTORY:0"][
                "fragment"
            ],
            "max(1, ceil(floor(floor(1 + {{cts|1|7}}) * PM) * Extension))",
        )


class Phase6VariableTextTests(unittest.TestCase):
    """P6-5: the six cohort v2 variable-text rows."""

    VARIABLES = {
        "T_BARRIER:0": {
            "reason": "state_dependent",
            "text": "a shield-duration-dependent number of",
            "source": (
                "game/modules/tome/data/talents/celestial/light.lua:105,111-116; "
                "game/modules/tome/class/Actor.lua:8423-8425"
            ),
            "note": (
                "The displayed duration is getShieldDuration(getDuration()), "
                "i.e. 10 plus the actor's shield_dur attribute "
                "(game/modules/tome/data/talents/celestial/"
                "light.lua:105,111-116; "
                "game/modules/tome/class/Actor.lua:8423-8425)."
            ),
            "description": (
                "lasts for up to #slot{T_BARRIER:0} turns."
            ),
        },
        "T_BONE_ARMOUR:1": {
            "reason": "state_dependent",
            "text": "a shield-duration-dependent number of",
            "source": (
                "game/modules/tome/data/talents/undeads/"
                "skeleton.lua:47-49,54-57; "
                "game/modules/tome/class/Actor.lua:8423-8425"
            ),
            "note": (
                "The displayed duration is getShieldDuration(getDuration()), "
                "i.e. 10 plus the actor's shield_dur attribute "
                "(game/modules/tome/data/talents/undeads/"
                "skeleton.lua:47-49,54-57; "
                "game/modules/tome/class/Actor.lua:8423-8425)."
            ),
            "description": "Lasts for #slot{T_BONE_ARMOUR:1} turns.",
        },
        "T_FORCEFIELD:1": {
            "reason": "state_dependent",
            "text": "active-state-dependent",
            "source": (
                "game/modules/tome/data/talents/psionic/"
                "absorption.lua:352-354,387-391"
            ),
            "note": (
                "The drain is max_psi * forcefield_timer / 20 while the "
                "sustain is active and 0.0 when inactive "
                "(game/modules/tome/data/talents/psionic/"
                "absorption.lua:352-354,387-391)."
            ),
            "description": "Current drain rate: #slot{T_FORCEFIELD:1} psi/turn.",
        },
        "T_FURNACE_VENT:1": {
            "reason": "state_dependent",
            "text": "stack-dependent",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                "furnace.lua:120,137-145"
            ),
            "note": (
                "The displayed damage is the 10-Molten-Point damage times "
                "active Molten Point stacks / 10, or 0 without the effect "
                "(game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                "furnace.lua:120,137-145)."
            ),
            "description": "Blast (currently #slot{T_FURNACE_VENT:1}).",
        },
        "T_SHED_SKIN:0": {
            "reason": "state_dependent",
            "text": "a shield-duration-dependent number of",
            "source": (
                "game/addons/tome-cults/tome-cults/data/talents/demented/"
                "horrific-body.lua:32,50-53; "
                "game/modules/tome/class/Actor.lua:8423-8425"
            ),
            "note": (
                "The displayed duration is getShieldDuration(getDuration()), "
                "i.e. 7 plus the actor's shield_dur attribute "
                "(game/addons/tome-cults/tome-cults/data/talents/demented/"
                "horrific-body.lua:32,50-53; "
                "game/modules/tome/class/Actor.lua:8423-8425)."
            ),
            "description": (
                "act as a damage shield for #slot{T_SHED_SKIN:0} turns."
            ),
        },
        "T_AGILE_GUNNER:2": {
            "reason": "state_dependent",
            "text": "sustain-and-foe-dependent",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                "elusiveness.lua:65-83,93-99"
            ),
            "note": (
                "The current bonus is min(visible foes in radius, getMax) "
                "* 20 while the sustain is active and 0 when inactive; "
                "getMax is floor(combatTalentScale(t, 3, 8)) "
                "(game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                "elusiveness.lua:65-83,93-99)."
            ),
            "description": "Current bonus: #slot{T_AGILE_GUNNER:2}%.",
        },
    }

    @staticmethod
    def _slot(slot_id, reason, status="sampled"):
        return {
            "slot_id": slot_id,
            "kind": "numeric",
            "status": status,
            "reason_code": reason,
            "transform": [],
            "call": None,
            "arg_values": {},
        }

    def test_each_row_emits_text_note_and_source(self):
        for slot_id, expected in self.VARIABLES.items():
            talent_id = slot_id.split(":", 1)[0]
            for reason in ("assumed_static", expected["reason"]):
                with self.subTest(slot=slot_id, reason=reason):
                    rendered = wiki.render_slot(
                        talent_id, self._slot(slot_id, reason)
                    )
                    self.assertEqual(rendered["status"], "variable")
                    self.assertEqual(
                        rendered["variable"],
                        {"text": expected["text"], "source": expected["source"]},
                    )
                    self.assertEqual(rendered["source"], expected["source"])
                    self.assertIsNone(rendered["fragment"])
                    self.assertIsNone(rendered["literal"])
                    self.assertIsNone(rendered["template"])
                    self.assertIsNone(rendered["reason"])
                    self.assertEqual(len(rendered["notes"]), 1)
                    note = rendered["notes"][0]
                    self.assertEqual(note["text"], expected["note"])
                    self.assertEqual(note["kind"], "state_dependent")
                    self.assertEqual(note["source"], "source_reviewed")
                    self.assertEqual(note["source_ref"], expected["source"])
                    self.assertIn(expected["source"], note["text"])

    def test_plain_text_constraints_and_note_separation(self):
        for slot_id, expected in self.VARIABLES.items():
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                text = expected["text"]
                for bad in ("{{", "}}", "<x>", "#slot"):
                    self.assertNotIn(bad, text)
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, "assumed_static")
                )
                page_text = pagegen.render_description(
                    {
                        "talent_id": talent_id,
                        "description": expected["description"],
                    },
                    {slot_id: rendered},
                )
                self.assertEqual(
                    page_text,
                    expected["description"].replace(
                        f"#slot{{{slot_id}}}", text
                    ),
                )
                self.assertNotIn(expected["note"], page_text)
                self.assertNotIn(expected["source"], page_text)
                self.assertNotIn("#slot", page_text)

    def test_each_row_fails_closed_for_foreign_reasons(self):
        for slot_id in self.VARIABLES:
            talent_id = slot_id.split(":", 1)[0]
            for reason in ("conditional_value", "equipment_state",
                           "expression_unverified"):
                with self.subTest(slot=slot_id, reason=reason):
                    rendered = wiki.render_slot(
                        talent_id, self._slot(slot_id, reason)
                    )
                    self.assertEqual(rendered["status"], "no_annotation")
                    self.assertEqual(rendered["reason"], reason)
                    self.assertNotIn("variable", rendered)
                    self.assertIsNone(rendered.get("fragment"))
                    self.assertIsNone(rendered.get("literal"))
        unknown = wiki.render_slot(
            "T_BARRIER", self._slot("T_BARRIER:9", "state_dependent")
        )
        self.assertNotIn("variable", unknown)

    def test_existing_variable_rows_are_unchanged(self):
        for slot_id, reason, text in (
            (
                "T_LIFE_SUPPORT:0",
                "equipment_state",
                "inscription-dependent",
            ),
            ("T_MOLTEN_METAL:1", "conditional_value", "stack-dependent"),
            (
                "T_BALANCE:2",
                "state_dependent",
                "the accumulated solipsism threshold",
            ),
            (
                "T_ANOMALY_DISPLACEMENT_SHIELD:0",
                "stubbed_randomness",
                "a randomized value",
            ),
        ):
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    slot_id.split(":", 1)[0], self._slot(slot_id, reason)
                )
                self.assertEqual(rendered["status"], "variable")
                self.assertEqual(rendered["variable"]["text"], text)



class Phase6NestedFormatArtifactTests(unittest.TestCase):
    """P6-6: D4 excludes the nested getSpellsList tformat artifact slot."""

    RECORD = (
        "<p>Infuse your body with untethered aether forces for 6 turns.</p>"
        "<ul><li>At level 1: Aether Avatar</li></ul>"
    )

    def _nested_row(self, talent_id="T_AETHER_AVATAR"):
        nested = "At level 1: #AQUAMARINE#Aether Avatar#LAST#"
        return {
            "talent_id": talent_id,
            "name": "Aether Avatar" if talent_id == "T_AETHER_AVATAR" else "Other",
            "formats": {
                "baseline": [
                    {
                        "ordinal": 1,
                        "format": "At level %d: #AQUAMARINE#%s#LAST#",
                        "args": [1, "Aether Avatar"],
                        "args_exact": ["1", False],
                        "spans": [
                            {"arg_index": 1, "token": "1", "unique": True},
                            {
                                "arg_index": 2,
                                "token": "Aether Avatar",
                                "unique": False,
                            },
                        ],
                    },
                    {
                        "ordinal": 2,
                        "format": (
                            "Infuse your body with untethered aether forces for "
                            "%d turns.\n<ul><li>%s</li></ul>"
                        ),
                        "args": [6, nested],
                        "args_exact": ["6", False],
                        "spans": [
                            {"arg_index": 1, "token": "6", "unique": True},
                            {"arg_index": 2, "token": nested, "unique": False},
                        ],
                    },
                ]
            },
            "texts": {"baseline": {"record": self.RECORD}},
            "slots": [
                {
                    "slot_id": f"{talent_id}:0",
                    "kind": "numeric",
                    "status": "sampled",
                    "reason_code": "assumed_static",
                    "format_ordinal": 1,
                    "arg_index": 1,
                    "arg_values": {"baseline": 1},
                    "call": None,
                    "transform": None,
                }
            ],
        }

    def test_nested_format_artifact_is_excluded_with_recorded_reason(self):
        row = self._nested_row()
        payload = export.build_export([row], ["T_AETHER_AVATAR"])
        talent = payload["talents"]["T_AETHER_AVATAR"]
        self.assertNotIn("T_AETHER_AVATAR:0", payload["slots"])
        self.assertEqual(talent["slots"], [])
        self.assertEqual(talent["description"], self.RECORD)
        self.assertNotIn("#slot{", talent["description"])
        self.assertEqual(
            talent["excluded_slots"],
            [
                {
                    "slot_id": "T_AETHER_AVATAR:0",
                    "reason": "nested_format_artifact",
                    "detail": (
                        "nested getSpellsList tformat level number "
                        "('At level %d: %s') inside the outer %s; no top-level "
                        "description span"
                    ),
                    "source": (
                        "game/modules/tome/data/talents/spells/aether.lua:"
                        "222-245,256-264"
                    ),
                }
            ],
        )
        self.assertEqual(
            pagegen.render_description(talent, payload["slots"]),
            self.RECORD,
        )
        # The raw extractor row stays private and unmodified.
        self.assertEqual(row["slots"][0]["slot_id"], "T_AETHER_AVATAR:0")

    def test_other_nested_format_slot_still_fails_closed(self):
        row = self._nested_row("T_OTHER")
        payload = export.build_export([row], ["T_OTHER"])
        talent = payload["talents"]["T_OTHER"]
        self.assertEqual(payload["slots"]["T_OTHER:0"]["status"], "no_annotation")
        self.assertEqual(talent["slots"], ["T_OTHER:0"])
        self.assertNotIn("excluded_slots", talent)
        with self.assertRaises(pagegen.PageAssemblyError) as caught:
            pagegen.render_description(talent, payload["slots"])
        self.assertEqual(caught.exception.slot_id, "T_OTHER:0")
        self.assertIn("no placeholder", caught.exception.reason)

    def test_missing_slot_reference_still_fails_closed(self):
        talent = {
            "talent_id": "T_AETHER_AVATAR",
            "description": "At level #slot{T_AETHER_AVATAR:0}.",
        }
        with self.assertRaises(pagegen.PageAssemblyError) as caught:
            pagegen.render_description(talent, {})
        self.assertEqual(caught.exception.slot_id, "T_AETHER_AVATAR:0")
        self.assertIn("missing slot", caught.exception.reason)


class Phase7ConditionalFragmentArtifactTests(unittest.TestCase):
    """P7-6: D4 excludes Stealth's baseline-absent conditional fragment."""

    RECORD = (
        "Enters stealth mode (power 36, based on Cunning), making you "
        "harder to detect.\nYou cannot enter stealth if there are foes in "
        "sight within range 8."
    )
    TEXT_RECORD = (
        "<p>Enters stealth mode (power 36, based on Cunning), making you "
        "harder to detect.</p><p>You cannot enter stealth if there are foes "
        "in sight within range 8.</p>"
    )

    def _stealth_row(self, talent_id="T_STEALTH"):
        return {
            "talent_id": talent_id,
            "name": "Stealth" if talent_id == "T_STEALTH" else "Other",
            "formats": {
                "baseline": [
                    {
                        "ordinal": 1,
                        "format": (
                            "Enters stealth mode (power %d, based on Cunning), "
                            "making you harder to detect.\nYou cannot enter "
                            "stealth if there are foes in sight within range "
                            "%d%s."
                        ),
                        "args": [36, 8, ""],
                        "args_exact": ["36", "8", False],
                        "spans": [
                            {"arg_index": 1, "token": "36", "unique": True},
                            {"arg_index": 2, "token": "8", "unique": True},
                            {
                                "arg_index": 3,
                                "token": "",
                                "unique": False,
                            },
                        ],
                    }
                ]
            },
            "texts": {"baseline": {"record": self.TEXT_RECORD}},
            "slots": [
                {
                    "slot_id": f"{talent_id}:0",
                    "kind": "numeric",
                    "status": "sampled",
                    "reason_code": "conditional_fragment",
                    "reason_detail": (
                        "numeric span only appears outside the baseline "
                        "description"
                    ),
                    "format": " (range %d in an unlit grid)",
                    "format_ordinal": 0,
                    "arg_index": 1,
                    "arg_values": {
                        f"{talent_id}:ref-T_SOOTHING_DARKNESS-5": 4
                    },
                    "call": None,
                    "transform": None,
                }
            ],
        }

    def test_conditional_fragment_artifact_is_excluded_with_recorded_reason(self):
        row = self._stealth_row()
        payload = export.build_export([row], ["T_STEALTH"])
        talent = payload["talents"]["T_STEALTH"]
        self.assertNotIn("T_STEALTH:0", payload["slots"])
        self.assertEqual(talent["slots"], [])
        self.assertEqual(talent["description"], self.RECORD)
        self.assertNotIn("#slot{", talent["description"])
        self.assertEqual(
            talent["excluded_slots"],
            [
                {
                    "slot_id": "T_STEALTH:0",
                    "reason": "conditional_fragment_artifact",
                    "detail": (
                        "baseline-absent nested optional range clause "
                        "(' (range %d in an unlit grid)') inside the outer %s; "
                        "only appears when Soothing Darkness reduces the "
                        "detection radius"
                    ),
                    "source": (
                        "game/modules/tome/data/talents/cunning/stealth.lua:"
                        "41-47,141-153,187-190; "
                        "game/engines/default/engine/interface/"
                        "ActorTalents.lua:85"
                    ),
                }
            ],
        )
        self.assertEqual(
            pagegen.render_description(talent, payload["slots"]),
            self.RECORD,
        )
        # The raw extractor row stays private and unmodified.
        self.assertEqual(row["slots"][0]["slot_id"], "T_STEALTH:0")
        self.assertEqual(
            row["slots"][0]["reason_code"], "conditional_fragment"
        )

    def test_other_conditional_fragment_slot_still_fails_closed(self):
        row = self._stealth_row("T_OTHER")
        payload = export.build_export([row], ["T_OTHER"])
        talent = payload["talents"]["T_OTHER"]
        self.assertEqual(payload["slots"]["T_OTHER:0"]["status"], "no_annotation")
        self.assertEqual(talent["slots"], ["T_OTHER:0"])
        self.assertNotIn("excluded_slots", talent)
        with self.assertRaises(pagegen.PageAssemblyError) as caught:
            pagegen.render_description(talent, payload["slots"])
        self.assertEqual(caught.exception.slot_id, "T_OTHER:0")
        self.assertIn("no placeholder", caught.exception.reason)

    def test_excluded_artifact_placeholder_still_fails_closed(self):
        talent = {
            "talent_id": "T_STEALTH",
            "description": (
                "You cannot enter stealth within range "
                "#slot{T_STEALTH:0}."
            ),
        }
        with self.assertRaises(pagegen.PageAssemblyError) as caught:
            pagegen.render_description(talent, {})
        self.assertEqual(caught.exception.slot_id, "T_STEALTH:0")
        self.assertIn("missing slot", caught.exception.reason)


class Phase7SpecialSourceReviewTests(unittest.TestCase):
    """P7-4: the four special/decision carriers and Slumber base+note rows."""

    CARRIERS = {
        "T_BLOODSTAR:2": {
            "reason": "ambiguous_composition",
            "fragment": "2 * ceil({{cs|max(Talent Level of Metalstar, 0.1)|3|1|7|5}})",
            "template": "cs",
            "args": ["max(Talent Level of Metalstar, 0.1)", "3", "1", "7", "5"],
            "rounding": "ceil",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                "mechstar.lua:31,67,76-81; "
                "game/modules/tome/class/interface/Combat.lua:1544-1547"
            ),
        },
        "T_SKIRMISHER_PACE_YOURSELF:1": {
            "reason": "unverified_x",
            "fragment": "{{cs|Defense * Talent Level|5|10|30|550}}",
            "template": "cs",
            "args": ["Defense * Talent Level", "5", "10", "30", "550"],
            "rounding": None,
            "source": (
                "game/modules/tome/data/talents/techniques/"
                "tireless-combatant.lua:101-103,121-129; "
                "game/modules/tome/class/interface/Combat.lua:1277-1284,1505-1510"
            ),
        },
        "T_TRAINED_REACTIONS:2": {
            "reason": "expression_unverified",
            "fragment": (
                "100 * max(0.1, {{ctl|0.8|0.25|0.6}})"
                " * {{cl|Defense|1|0.25|0|0.55|50}}"
            ),
            "template": ["ctl", "cl"],
            "args": [
                ["0.8", "0.25", "0.6"],
                ["Defense", "1", "0.25", "0", "0.55", "50"],
            ],
            "rounding": None,
            "source": (
                "game/modules/tome/data/talents/techniques/"
                "mobility.lua:303-305,354-364; "
                "game/modules/tome/class/interface/Combat.lua:"
                "1277-1284,1521-1534,1606-1621"
            ),
        },
        "T_TRAP_PRIMING:3": {
            "reason": "expression_unverified",
            "fragment": (
                "min(100, {{trap|12|60|Cun}} * 10"
                " + min(25, Talent Level of Trap Launcher))"
            ),
            "template": "trap",
            "args": ["12", "60", "Cun"],
            "rounding": None,
            "source": (
                "game/modules/tome/data/talents/cunning/"
                "traps.lua:82-85,102-106,763,777,817-850"
            ),
        },
    }

    FORMAT_CASES = {
        "T_BLOODSTAR:2": ("%d", "1", "Value is 1.", ""),
        "T_SKIRMISHER_PACE_YOURSELF:1": ("%0.1f", "1.0", "Value is 1.0.", ""),
        "T_TRAINED_REACTIONS:2": ("%d%%", "1", "Value is 1%.", "%"),
        "T_TRAP_PRIMING:3": ("%d%%", "1", "Value is 1%.", "%"),
    }

    SLUMBER_LITERAL = {
        "text": "20",
        "source": "game/modules/tome/data/talents/psionic/slumber.lua:33-38,72-78,108",
    }
    SLUMBER_SOURCE_REF = (
        "game/modules/tome/data/talents/psionic/slumber.lua:33-38,72-78,108"
    )

    @staticmethod
    def _slot(slot_id, reason_code, status="sampled"):
        return {
            "slot_id": slot_id,
            "kind": "numeric",
            "status": status,
            "reason_code": reason_code,
            "transform": [],
            "call": None,
            "arg_values": {},
        }

    @staticmethod
    def _row(talent_id, slot_id, directive, token, record_text, reason, value=0.0):
        return {
            "talent_id": talent_id,
            "name": talent_id,
            "formats": {
                "baseline": [
                    {
                        "ordinal": 1,
                        "format": "Value is " + directive + ".",
                        "args": [value],
                        "spans": [{"token": token}],
                    }
                ]
            },
            "texts": {"baseline": {"record": record_text}},
            "slots": [
                {
                    "slot_id": slot_id,
                    "kind": "numeric",
                    "status": "sampled",
                    "reason_code": reason,
                    "format_ordinal": 1,
                    "arg_index": 1,
                    "arg_values": {"baseline": value},
                    "call": None,
                    "transform": [],
                }
            ],
        }

    def test_map_accounts_for_the_four_special_carriers(self):
        self.assertEqual(len(wiki.SOURCE_REVIEWED_COHORT_V3_CARRIERS), 16)
        for slot_id in self.CARRIERS:
            self.assertIn(slot_id, wiki.SOURCE_REVIEWED_COHORT_V3_CARRIERS)

    def test_each_carrier_emits_fragment_template_args_rounding_source(self):
        for slot_id, expected in self.CARRIERS.items():
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, expected["reason"])
                )
                self.assertEqual(rendered["status"], "ok")
                self.assertEqual(rendered["fragment"], expected["fragment"])
                self.assertEqual(rendered["template"], expected["template"])
                self.assertEqual(rendered["args"], expected["args"])
                self.assertEqual(rendered["rounding"], expected["rounding"])
                self.assertEqual(rendered["source"], expected["source"])
                self.assertIsNone(rendered.get("literal"))
                self.assertIsNone(rendered.get("reason"))
                self.assertNotIn("<x>", rendered["fragment"])

    def test_parameter_order_labels_and_symbols_match_source(self):
        for slot_id, expected in self.CARRIERS.items():
            fragment = expected["fragment"]
            with self.subTest(slot=slot_id):
                if slot_id == "T_BLOODSTAR:2":
                    # D1: Metalstar sibling label plus the combatTalentScale
                    # 0.1 clamp; cs positional order x, y_low, x_low, y_high.
                    self.assertIn(
                        "{{cs|max(Talent Level of Metalstar, 0.1)|3|1|7|5}}",
                        fragment,
                    )
                    self.assertTrue(fragment.startswith("2 * ceil("))
                if slot_id == "T_SKIRMISHER_PACE_YOURSELF:1":
                    # D2: plain Defense label for combatDefense(); exact cs
                    # parameters 5, 10, 30, 550.
                    self.assertEqual(
                        fragment,
                        "{{cs|Defense * Talent Level|5|10|30|550}}",
                    )
                if slot_id == "T_TRAINED_REACTIONS:2":
                    # D2: plain Defense; ctl order limit, low, high; cl order
                    # x, limit, y_low, x_low, y_high, x_high.
                    self.assertIn("{{ctl|0.8|0.25|0.6}}", fragment)
                    self.assertIn("{{cl|Defense|1|0.25|0|0.55|50}}", fragment)
                    self.assertIn("100 * max(0.1, ", fragment)
                if slot_id == "T_TRAP_PRIMING:3":
                    # D1: Trap Launcher sibling label; reuse the existing
                    # trap contract with Trap Priming's 12/60 mastery endpoints.
                    self.assertIn("{{trap|12|60|Cun}}", fragment)
                    self.assertIn(
                        "min(25, Talent Level of Trap Launcher)", fragment
                    )
                    self.assertTrue(fragment.startswith("min(100, "))

    def test_pre_verify_reason_resolves_every_expression_carrier(self):
        for slot_id in ("T_TRAINED_REACTIONS:2", "T_TRAP_PRIMING:3"):
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, "no_transform_fit")
                )
                self.assertEqual(rendered["status"], "ok")
                self.assertEqual(
                    rendered["fragment"], self.CARRIERS[slot_id]["fragment"]
                )

    def test_foreign_reason_fails_closed_for_every_new_row(self):
        slot_ids = list(self.CARRIERS) + ["T_SLUMBER:2"]
        for slot_id in slot_ids:
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, "conditional_value")
                )
                self.assertEqual(rendered["status"], "no_annotation")
                self.assertEqual(rendered["reason"], "conditional_value")
                self.assertIsNone(rendered.get("fragment"))
                self.assertIsNone(rendered.get("source"))
                self.assertIsNone(rendered.get("literal"))

    def test_exact_slot_id_is_required_for_every_new_row(self):
        for slot_id in list(self.CARRIERS) + ["T_SLUMBER:2"]:
            talent_id = slot_id.split(":", 1)[0]
            reason = "assumed_static" if slot_id == "T_SLUMBER:2" else (
                self.CARRIERS[slot_id]["reason"]
            )
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(talent_id + ":9", reason)
                )
                self.assertEqual(rendered["status"], "no_annotation")
                self.assertIsNone(rendered.get("fragment"))
                self.assertIsNone(rendered.get("source"))
                self.assertIsNone(rendered.get("literal"))

    def test_existing_ok_slots_are_not_overridden(self):
        for slot_id in list(self.CARRIERS) + ["T_SLUMBER:2"]:
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(talent_id, self._slot(slot_id, "ok"))
                self.assertEqual(rendered["status"], "no_annotation")
                self.assertEqual(rendered["reason"], "ok")
                self.assertIsNone(rendered.get("fragment"))
                self.assertIsNone(rendered.get("source"))
                self.assertIsNone(rendered.get("literal"))

    def test_pace_yourself_correlated_unstable_call_emits(self):
        slot = {
            "slot_id": "T_SKIRMISHER_PACE_YOURSELF:1",
            "kind": "numeric",
            "status": "correlated",
            "call": {"fn": "combatScale", "kind": "primitive", "ordinal": 3},
            "call_args": [40, 5, 10, 30, 550],
            "call_args_stable": False,
            "call_args_unstable": [0],
            "transform": ["identity"],
            "arg_values": {},
        }
        rendered = wiki.render_slot("T_SKIRMISHER_PACE_YOURSELF", slot)
        self.assertEqual(rendered["status"], "ok")
        self.assertEqual(
            rendered["fragment"],
            self.CARRIERS["T_SKIRMISHER_PACE_YOURSELF:1"]["fragment"],
        )

    def test_pace_yourself_stable_call_does_not_use_reviewed_carrier(self):
        slot = {
            "slot_id": "T_SKIRMISHER_PACE_YOURSELF:1",
            "kind": "numeric",
            "status": "correlated",
            "call": {"fn": "combatScale", "kind": "primitive", "ordinal": 3},
            "call_args": [40, 5, 10, 30, 550],
            "call_args_stable": True,
            "transform": ["identity"],
            "arg_values": {},
        }
        rendered = wiki.render_slot("T_SKIRMISHER_PACE_YOURSELF", slot)
        self.assertNotEqual(rendered["status"], "ok")
        self.assertNotEqual(
            rendered.get("fragment"),
            self.CARRIERS["T_SKIRMISHER_PACE_YOURSELF:1"]["fragment"],
        )

    def test_slumber_emits_base_literal_and_note(self):
        rendered = wiki.render_slot(
            "T_SLUMBER", self._slot("T_SLUMBER:2", "assumed_static")
        )
        self.assertEqual(rendered["status"], "literal")
        self.assertEqual(rendered["literal"], self.SLUMBER_LITERAL)
        self.assertIsNone(rendered.get("fragment"))
        self.assertIsNone(rendered.get("reason"))
        notes = rendered["notes"]
        self.assertEqual(len(notes), 1)
        note = notes[0]
        self.assertIn("T_SANDMAN", note["text"])
        self.assertIn("20 - combatTalentLimit(T_SANDMAN, 12, 4, 10)", note["text"])
        self.assertEqual(note["kind"], "state_dependent")
        self.assertEqual(note["source"], "source_reviewed")
        self.assertEqual(note["source_ref"], self.SLUMBER_SOURCE_REF)
        self.assertNotIn("T_SANDMAN", rendered["literal"]["text"])
        self.assertNotIn("combatTalentLimit", rendered["literal"]["text"])

    def test_slumber_note_stays_out_of_desc_through_export_and_pagegen(self):
        row = self._row(
            "T_SLUMBER",
            "T_SLUMBER:2",
            "%d%%",
            "20",
            "Value is 20%.",
            "assumed_static",
            value=20.0,
        )
        payload = export.build_export([row], ["T_SLUMBER"])
        talent = payload["talents"]["T_SLUMBER"]
        self.assertEqual(talent["description"], "Value is #slot{T_SLUMBER:2}%.")
        rendered_slot = payload["slots"]["T_SLUMBER:2"]
        self.assertEqual(rendered_slot["status"], "literal")
        self.assertEqual(rendered_slot["literal"], self.SLUMBER_LITERAL)
        self.assertEqual(len(rendered_slot["notes"]), 1)
        page = pagegen.assemble_page(talent, payload["slots"])
        self.assertEqual(page["desc"], "Value is 20%.")
        self.assertEqual(page["notes"], rendered_slot["notes"])
        self.assertNotIn(
            "T_SANDMAN", page["desc"]
        )
        self.assertNotIn(
            rendered_slot["notes"][0]["text"], page["desc"]
        )

    def test_export_pages_substitute_each_carrier_with_display_format(self):
        for slot_id, expected in self.CARRIERS.items():
            talent_id = slot_id.split(":", 1)[0]
            directive, token, record_text, suffix = self.FORMAT_CASES[slot_id]
            with self.subTest(slot=slot_id):
                row = self._row(
                    talent_id,
                    slot_id,
                    directive,
                    token,
                    record_text,
                    expected["reason"],
                    value=1.0,
                )
                payload = export.build_export([row], [talent_id])
                talent = payload["talents"][talent_id]
                self.assertEqual(talent["layout"], "verified")
                self.assertEqual(talent["placeholders"], 1)
                self.assertEqual(
                    talent["description"], f"Value is #slot{{{slot_id}}}{suffix}."
                )
                self.assertEqual(
                    pagegen.render_description(talent, payload["slots"]),
                    f"Value is {expected['fragment']}{suffix}.",
                )


class Phase7CohortV3VariableTextTests(unittest.TestCase):
    """P7-5: the 12 cohort v3 state/equipment variable-text rows."""

    VARIABLES = {
        "T_BREATH_CONTROL:2": {
            "reasons": ("state_dependent", "assumed_static"),
            "raw_reason": "assumed_static",
            "text": "combo-point-dependent",
            "source": (
                "game/modules/tome/data/talents/techniques/"
                "unarmed-discipline.lua:138,140,150-154"
            ),
            "kind": "state_dependent",
            "dependency": "getBlock(t) * getCombo()",
            "note": (
                "The current block value is getBlock(t) * getCombo(), where "
                "getBlock uses combatTalentPhysicalDamage(t, 30, 200) and "
                "getCombo reads active combo points; the baseline 0 has no "
                "combo "
                "(game/modules/tome/data/talents/techniques/"
                "unarmed-discipline.lua:138,140,150-154)."
            ),
            "description": "Current block value: #slot{T_BREATH_CONTROL:2}.",
        },
        "T_CAUSTIC_GOLEM:2": {
            "reasons": ("state_dependent", "assumed_static"),
            "raw_reason": "assumed_static",
            "text": "a golem-dependent amount of",
            "source": (
                "game/modules/tome/data/talents/spells/"
                "acid-alchemy.lua:58,65-72"
            ),
            "kind": "state_dependent",
            "dependency": "self.alchemy_golem:damDesc",
            "note": (
                "The displayed damage is self.alchemy_golem and "
                "self.alchemy_golem:damDesc(engine.DamageType.ACID, "
                "t.getDamage(self, t)) or 0, with getDamage = "
                "combatTalentSpellDamage(t, 5, 120); it requires an "
                "existing alchemy golem, and baseline 0 has no golem "
                "(game/modules/tome/data/talents/spells/"
                "acid-alchemy.lua:58,65-72)."
            ),
            "description": (
                "It does #slot{T_CAUSTIC_GOLEM:2} Acid damage."
            ),
        },
        "T_GESTURE_OF_POWER:2": {
            "reasons": ("state_dependent", "assumed_static"),
            "raw_reason": "assumed_static",
            "text": "character-dependent",
            "source": (
                "game/modules/tome/data/talents/cursed/"
                "gestures.lua:248-252; "
                "game/modules/tome/class/interface/Combat.lua:1894-1903"
            ),
            "kind": "state_dependent",
            "dependency": "self:combatMindCrit()",
            "note": (
                "The current chance is self:combatMindCrit(), bounded to "
                "0-100 from combat_mindcrit, combat_generic_crit, Cunning, "
                "Luck, and Gesture of Power's getMindCritChange when "
                "known; baseline 10 is one discovery character, not a "
                "constant "
                "(game/modules/tome/data/talents/cursed/"
                "gestures.lua:248-252; "
                "game/modules/tome/class/interface/Combat.lua:1894-1903)."
            ),
            "description": (
                "Current chance is #slot{T_GESTURE_OF_POWER:2}%."
            ),
        },
        "T_HASTE_OF_THE_DOOMED:0": {
            "reasons": ("state_dependent", "assumed_static"),
            "raw_reason": "assumed_static",
            "text": "a fixedart-dependent number of",
            "source": (
                "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/"
                "talents/misc/races.lua:40,89-95"
            ),
            "kind": "state_dependent",
            "dependency": 'self:attr("control_haste_doom")',
            "note": (
                "The range is self:attr(\"control_haste_doom\") and 5 or "
                "4; the source comment says a fixedart sets "
                "control_haste_doom, but the attr-setting fixedart was not "
                "located in shipped source, so baseline 4 is not a "
                "constant "
                "(game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/"
                "talents/misc/races.lua:40,89-95)."
            ),
            "description": (
                "Up to #slot{T_HASTE_OF_THE_DOOMED:0} spaces away."
            ),
        },
        "T_ICE_ARMOUR:2": {
            "reasons": ("state_dependent", "assumed_static"),
            "raw_reason": "assumed_static",
            "text": "a golem-dependent amount of",
            "source": (
                "game/modules/tome/data/talents/spells/"
                "frost-alchemy.lua:58,65-72"
            ),
            "kind": "state_dependent",
            "dependency": "self.alchemy_golem:damDesc",
            "note": (
                "The displayed damage is self.alchemy_golem and "
                "self.alchemy_golem:damDesc(engine.DamageType.COLD, "
                "t.getDamage(self, t)) or 0, with getDamage = "
                "combatTalentSpellDamage(t, 5, 70); it requires an "
                "existing alchemy golem, and baseline 0 has no golem "
                "(game/modules/tome/data/talents/spells/"
                "frost-alchemy.lua:58,65-72)."
            ),
            "description": "It deals #slot{T_ICE_ARMOUR:2} Cold damage.",
        },
        "T_LEAVES_TIDE:2": {
            "reasons": ("equipment_state", "assumed_static"),
            "raw_reason": "assumed_static",
            "text": "depends on your psiblades",
            "source": (
                "game/modules/tome/data/talents/gifts/"
                "mindstar-mastery.lua:20-26,142-149"
            ),
            "kind": "equipment_state",
            "dependency": "get_mindstar_power_mult(self, 40)",
            "note": (
                "The multiplier is get_mindstar_power_mult(self, 40): 1 "
                "without two active psiblades, otherwise 1 + "
                "(main.combat.dam + off.combat.dam) * 0.8 / 40; baseline "
                "1.00 has no active psiblades "
                "(game/modules/tome/data/talents/gifts/"
                "mindstar-mastery.lua:20-26,142-149)."
            ),
            "description": "Multiplier #slot{T_LEAVES_TIDE:2}.",
        },
        "T_NATURE_S_EQUILIBRIUM:2": {
            "reasons": ("equipment_state", "assumed_static"),
            "raw_reason": "assumed_static",
            "text": "depends on your psiblades",
            "source": (
                "game/modules/tome/data/talents/gifts/"
                "mindstar-mastery.lua:20-26,199-203"
            ),
            "kind": "equipment_state",
            "dependency": "get_mindstar_power_mult(self, 40)",
            "note": (
                "The multiplier is get_mindstar_power_mult(self, 40): 1 "
                "without two active psiblades, otherwise 1 + "
                "(main.combat.dam + off.combat.dam) * 0.8 / 40; the %2.f "
                "format suppresses the fraction and pads width, and "
                "baseline 1 has no active psiblades "
                "(game/modules/tome/data/talents/gifts/"
                "mindstar-mastery.lua:20-26,199-203)."
            ),
            "description": "Multiplier #slot{T_NATURE_S_EQUILIBRIUM:2}.",
        },
        "T_NULLMAIL:2": {
            "reasons": ("state_dependent", "assumed_static"),
            "raw_reason": "assumed_static",
            "text": "a shield-duration-dependent number of",
            "source": (
                "game/addons/tome-cults/tome-cults/data/talents/demented/"
                "void.lua:153,172-178; "
                "game/modules/tome/class/Actor.lua:8423-8425"
            ),
            "kind": "state_dependent",
            "dependency": "getShieldDuration(4)",
            "note": (
                "The displayed duration is getShieldDuration(4), i.e. 4 "
                "plus the actor's shield_dur attribute via "
                "Actor:getShieldDuration "
                "(game/addons/tome-cults/tome-cults/data/talents/demented/"
                "void.lua:153,172-178; "
                "game/modules/tome/class/Actor.lua:8423-8425)."
            ),
            "description": "Within #slot{T_NULLMAIL:2} turns.",
        },
        "T_OSMOSIS_SHIELD:1": {
            "reasons": ("equipment_state", "assumed_static"),
            "raw_reason": "assumed_static",
            "text": "a shield-block-dependent value",
            "source": (
                "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/talents/"
                "corruptions/doom-shield.lua:36-40,78-85; "
                "game/modules/tome/class/interface/Combat.lua:2575-2600"
            ),
            "kind": "equipment_state",
            "dependency": "combatShieldBlock()",
            "note": (
                "The displayed absorb is getAbsorb = 5 + "
                "combatShieldBlock() * combatTalentLimit(t, 50, 15, 40) / "
                "100; it returns 0 only when combatShieldBlock() is nil "
                "(no equipped shield/combat block), while a numeric block "
                "value of 0 is truthy in Lua and gives 5 + 0 = 5, so "
                "baseline 5 has block 0 with an equipped shield/combat "
                "block; there is no explicit floor "
                "(game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/"
                "talents/corruptions/doom-shield.lua:36-40,78-85; "
                "game/modules/tome/class/interface/Combat.lua:2575-2600)."
            ),
            "description": "Currently #slot{T_OSMOSIS_SHIELD:1}.",
        },
        "T_POSSESS:1": {
            "reasons": ("expression_unverified", "no_transform_fit"),
            "raw_reason": "no_transform_fit",
            "text": "spellpower-dependent",
            "source": (
                "game/addons/tome-possessors/data/talents/psionic/"
                "possession.lua:167-168,217-233; "
                "game/modules/tome/class/interface/Combat.lua:"
                "1467-1471,1544-1565,1822-1827"
            ),
            "kind": "state_dependent",
            "dependency": "combatTalentSpellDamage(t, 25, 400)",
            "note": (
                "The per-turn damage is damDesc(MIND, "
                "combatTalentSpellDamage(t, 25, 400) / "
                "ceil(combatTalentScale(t, 5, 10))); combatTalentSpellDamage "
                "uses Spellpower, talent level, and rescaleDamage(dam) = "
                "dam ^ 1.04, so baseline 28.12 is one character "
                "(game/addons/tome-possessors/data/talents/psionic/"
                "possession.lua:167-168,217-233; "
                "game/modules/tome/class/interface/Combat.lua:"
                "1467-1471,1544-1565,1822-1827)."
            ),
            "description": "It deals #slot{T_POSSESS:1} mind damage.",
        },
        "T_POWER_IS_MONEY:2": {
            "reasons": ("state_dependent", "assumed_static"),
            "raw_reason": "assumed_static",
            "text": "a gold-dependent amount",
            "source": (
                "game/modules/tome/data/talents/misc/races.lua:515-525"
            ),
            "kind": "state_dependent",
            "dependency": "self.money / t.getGold(self, t)",
            "note": (
                "The displayed current saves are util.bound(self.money / "
                "t.getGold(self, t), 0, t.getMaxSaves(self, t)), with "
                "getGold = combatTalentLimit(t, 40, 85, 60, false, 1.0); "
                "it depends on carried gold, baseline 0 has zero gold, and "
                "there is no explicit floor before %d "
                "(game/modules/tome/data/talents/misc/races.lua:515-525)."
            ),
            "description": "Currently + #slot{T_POWER_IS_MONEY:2}.",
        },
        "T_SKULLCRACKER:0": {
            "reasons": ("unsupported", "no wiki template for rescaleDamage"),
            "raw_reason": "unsupported",
            "text": "a headgear-dependent amount of",
            "source": (
                "game/modules/tome/data/talents/techniques/"
                "thuggery.lua:35-48,71-78; "
                "game/modules/tome/class/interface/Combat.lua:1467-1471"
            ),
            "kind": "equipment_state",
            "dependency": "rescaleDamage(dam) = dam ^ 1.04",
            "note": (
                "The displayed damage is damDesc(PHYSICAL, "
                "rescaleDamage(str / 1.5 * power * talented_mod)): "
                "headgear adds 15 + getPriceFlags() * 0.3 * "
                "sqrt(getPowerRank() + 1) * (metallic and 1 or 0.5) * "
                "(skullcracker_mult or 1), power = "
                "(sqrt(max(combat_dam + add, 1) / 10) - 1) * 0.8 + 1, "
                "talented_mod = sqrt((talent_level + (head material_level "
                "or 1)) / 10) + 1, and rescaleDamage(dam) = dam ^ 1.04; it "
                "depends on headgear quality, Strength, and physical "
                "damage bonuses "
                "(game/modules/tome/data/talents/techniques/"
                "thuggery.lua:35-48,71-78; "
                "game/modules/tome/class/interface/Combat.lua:1467-1471)."
            ),
            "description": "Causing #slot{T_SKULLCRACKER:0} Physical damage.",
        },
    }

    @staticmethod
    def _slot(slot_id, reason, status="sampled"):
        return {
            "slot_id": slot_id,
            "kind": "numeric",
            "status": status,
            "reason_code": reason,
            "transform": [],
            "call": None,
            "arg_values": {},
        }

    @staticmethod
    def _joiner_extra(slot_id, slot):
        if slot_id == "T_SKULLCRACKER:0":
            slot.update(
                {
                    "status": "correlated",
                    "reason_code": None,
                    "reason_detail": None,
                    "call": {
                        "fn": "rescaleDamage",
                        "kind": "primitive",
                        "ordinal": 1,
                    },
                    "call_args": [18.6957543712],
                    "call_args_stable": False,
                    "call_args_unstable": [0],
                    "transform": ["identity"],
                }
            )

    @staticmethod
    def _row(talent_id, slot_id, reason, value=0.0):
        return {
            "talent_id": talent_id,
            "name": talent_id,
            "formats": {
                "baseline": [
                    {
                        "ordinal": 1,
                        "format": "Value is %d.",
                        "args": [value],
                        "spans": [{"token": "0"}],
                    }
                ]
            },
            "texts": {"baseline": {"record": "Value is 0."}},
            "slots": [
                {
                    "slot_id": slot_id,
                    "kind": "numeric",
                    "status": "sampled",
                    "reason_code": reason,
                    "format_ordinal": 1,
                    "arg_index": 1,
                    "arg_values": {"baseline": value},
                    "call": None,
                    "transform": [],
                }
            ],
        }

    def test_map_accounts_for_the_twelve_variable_rows(self):
        self.assertEqual(len(wiki.SOURCE_REVIEWED_VARIABLE), 82)
        for slot_id in self.VARIABLES:
            self.assertIn(slot_id, wiki.SOURCE_REVIEWED_VARIABLE)

    def test_each_row_emits_text_note_and_source(self):
        for slot_id, expected in self.VARIABLES.items():
            talent_id = slot_id.split(":", 1)[0]
            for reason in expected["reasons"]:
                with self.subTest(slot=slot_id, reason=reason):
                    rendered = wiki.render_slot(
                        talent_id, self._slot(slot_id, reason)
                    )
                    self.assertEqual(rendered["status"], "variable")
                    self.assertEqual(
                        rendered["variable"],
                        {"text": expected["text"], "source": expected["source"]},
                    )
                    self.assertEqual(rendered["source"], expected["source"])
                    self.assertIsNone(rendered["fragment"])
                    self.assertIsNone(rendered["literal"])
                    self.assertIsNone(rendered["template"])
                    self.assertIsNone(rendered["reason"])
                    self.assertEqual(len(rendered["notes"]), 1)
                    note = rendered["notes"][0]
                    self.assertEqual(note["text"], expected["note"])
                    self.assertEqual(note["kind"], expected["kind"])
                    self.assertEqual(note["source"], "source_reviewed")
                    self.assertEqual(note["source_ref"], expected["source"])
                    self.assertIn(expected["source"], note["text"])
                    self.assertIn(expected["dependency"], note["text"])

    def test_plain_text_constraints_and_note_separation(self):
        for slot_id, expected in self.VARIABLES.items():
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                text = expected["text"]
                for bad in ("{{", "}}", "<x>", "#slot"):
                    self.assertNotIn(bad, text)
                    self.assertNotIn(bad, expected["source"])
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, expected["raw_reason"])
                )
                page_text = pagegen.render_description(
                    {
                        "talent_id": talent_id,
                        "description": expected["description"],
                    },
                    {slot_id: rendered},
                )
                self.assertEqual(
                    page_text,
                    expected["description"].replace(
                        f"#slot{{{slot_id}}}", text
                    ),
                )
                self.assertNotIn(expected["note"], page_text)
                self.assertNotIn(expected["source"], page_text)
                self.assertNotIn("#slot", page_text)

    def test_each_row_fails_closed_for_foreign_reasons(self):
        for slot_id in self.VARIABLES:
            talent_id = slot_id.split(":", 1)[0]
            for reason in ("conditional_value", "ok", "unrelated_reason"):
                with self.subTest(slot=slot_id, reason=reason):
                    rendered = wiki.render_slot(
                        talent_id, self._slot(slot_id, reason)
                    )
                    self.assertEqual(rendered["status"], "no_annotation")
                    self.assertEqual(rendered["reason"], reason)
                    self.assertNotIn("variable", rendered)
                    self.assertIsNone(rendered.get("fragment"))
                    self.assertIsNone(rendered.get("literal"))
        for slot_id, expected in self.VARIABLES.items():
            talent_id = slot_id.split(":", 1)[0]
            altered = slot_id.rsplit(":", 1)[0] + ":99"
            with self.subTest(slot=slot_id, altered=altered):
                rendered = wiki.render_slot(
                    talent_id, self._slot(altered, expected["reasons"][0])
                )
                self.assertEqual(rendered["status"], "no_annotation")
                self.assertNotIn("variable", rendered)

    def test_existing_ok_slots_are_not_overridden(self):
        for slot_id in self.VARIABLES:
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, "ok")
                )
                self.assertEqual(rendered["status"], "no_annotation")
                self.assertEqual(rendered["reason"], "ok")
                self.assertNotIn("variable", rendered)

    def test_skullcracker_correlated_rescale_damage_emits_variable(self):
        slot = {
            "slot_id": "T_SKULLCRACKER:0",
            "kind": "numeric",
            "status": "correlated",
            "reason_code": None,
            "transform": ["identity"],
            "call": {"fn": "rescaleDamage", "kind": "primitive", "ordinal": 1},
            "call_args": [18.6957543712],
            "call_args_stable": False,
            "call_args_unstable": [0],
            "arg_values": {},
        }
        rendered = wiki.render_slot("T_SKULLCRACKER", slot)
        expected = self.VARIABLES["T_SKULLCRACKER:0"]
        self.assertEqual(rendered["status"], "variable")
        self.assertEqual(
            rendered["variable"],
            {"text": expected["text"], "source": expected["source"]},
        )
        self.assertEqual(rendered["notes"][0]["text"], expected["note"])

    def test_skullcracker_foreign_correlated_call_fails_closed(self):
        for call in (
            {"fn": "combatScale", "kind": "primitive", "ordinal": 1},
            {"fn": "rescaleDamage", "kind": "observation", "ordinal": 1},
        ):
            with self.subTest(call=call):
                slot = {
                    "slot_id": "T_SKULLCRACKER:0",
                    "kind": "numeric",
                    "status": "correlated",
                    "call": call,
                    "transform": ["identity"],
                    "arg_values": {},
                }
                rendered = wiki.render_slot("T_SKULLCRACKER", slot)
                self.assertNotEqual(rendered["status"], "variable")
                self.assertNotIn("variable", rendered)
                self.assertIsNone(rendered.get("literal"))

    def test_notes_stay_out_of_desc_through_export_and_pagegen(self):
        for slot_id, expected in self.VARIABLES.items():
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                row = self._row(talent_id, slot_id, expected["raw_reason"])
                if slot_id == "T_SKULLCRACKER:0":
                    self._joiner_extra(slot_id, row["slots"][0])
                payload = export.build_export([row], [talent_id])
                talent = payload["talents"][talent_id]
                self.assertEqual(
                    talent["description"], f"Value is #slot{{{slot_id}}}."
                )
                rendered_slot = payload["slots"][slot_id]
                self.assertEqual(rendered_slot["status"], "variable")
                self.assertEqual(len(rendered_slot["notes"]), 1)
                page = pagegen.assemble_page(talent, payload["slots"])
                self.assertEqual(page["desc"], f"Value is {expected['text']}.")
                self.assertEqual(page["notes"], rendered_slot["notes"])
                self.assertNotIn(expected["note"], page["desc"])
                self.assertNotIn(expected["source"], page["desc"])

    def test_existing_variable_rows_are_unchanged(self):
        for slot_id, reason, text in (
            (
                "T_LIFE_SUPPORT:0",
                "equipment_state",
                "inscription-dependent",
            ),
            ("T_MOLTEN_METAL:1", "conditional_value", "stack-dependent"),
            (
                "T_BALANCE:2",
                "state_dependent",
                "the accumulated solipsism threshold",
            ),
            (
                "T_BARRIER:0",
                "state_dependent",
                "a shield-duration-dependent number of",
            ),
        ):
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    slot_id.split(":", 1)[0], self._slot(slot_id, reason)
                )
                self.assertEqual(rendered["status"], "variable")
                self.assertEqual(rendered["variable"]["text"], text)


class Phase8CohortV4VariableTextTests(unittest.TestCase):
    """P8-5: the 8 cohort v4 state/equipment variable-text rows."""

    VARIABLES = {
        "T_DEFLECTION:3": {
            "reasons": ("state_dependent", "assumed_static"),
            "raw_reason": "assumed_static",
            "text": "character-dependent",
            "source": (
                "game/modules/tome/data/talents/cursed/"
                "force-of-will.lua:226-234"
            ),
            "kind": "state_dependent",
            "dependency": "self.combat_critical_power or 0",
            "note": (
                "The displayed current critical damage is "
                "self.combat_critical_power or 0, which includes this "
                "talent's passive combat_critical_power bonus from "
                "t.critpower(self, t) and depends on character stats and "
                "gear; baseline 0 is one discovery character, not a constant "
                "(game/modules/tome/data/talents/cursed/"
                "force-of-will.lua:226-234)."
            ),
            "description": "Critical damage bonus: #slot{T_DEFLECTION:3}%.",
        },
        "T_DRAKE-INFUSED_BLOOD:5": {
            "reasons": ("state_dependent", "assumed_static"),
            "raw_reason": "assumed_static",
            "text": "kill-count-dependent",
            "source": (
                "game/addons/tome-cults/tome-cults/data/talents/misc/"
                "races.lua:238-245,273-275,296"
            ),
            "kind": "state_dependent",
            "dependency": "self.krog_kills or 0",
            "note": (
                "The displayed count is self.krog_kills or 0, incremented on "
                "qualifying kills in callbackOnKill and reset to 0 when "
                "changing drake aspect; baseline 0 has no kills "
                "(game/addons/tome-cults/tome-cults/data/talents/misc/"
                "races.lua:238-245,273-275,296)."
            ),
            "description": (
                "Change aspect after slaying 100 enemies "
                "(current #slot{T_DRAKE-INFUSED_BLOOD:5})."
            ),
        },
        "T_DUAL_WEAPON_DEFENSE:3": {
            "reasons": ("equipment_state", "assumed_static"),
            "raw_reason": "assumed_static",
            "text": "equipment-dependent",
            "source": (
                "game/modules/tome/data/talents/techniques/"
                "dualweapon.lua:59-66,88; "
                "game/modules/tome/class/interface/Combat.lua:1844-1868,"
                "2626-2641"
            ),
            "kind": "equipment_state",
            "dependency": "getDamageChange(self, t)",
            "note": (
                "The displayed parry damage is getDamageChange(self, t) = "
                "combatScale(dam, 5, 10, 50, 250), where dam = "
                "combatDamage(weapon.combat) * getOffHandMult(weapon.combat) "
                "for the equipped offhand weapon and returns 0 without a "
                "suitable dual-wield weapon; it depends on equipped offhand "
                "weapon damage and offhand multipliers, and baseline 0 has no "
                "suitable offhand "
                "(game/modules/tome/data/talents/techniques/"
                "dualweapon.lua:59-66,88; "
                "game/modules/tome/class/interface/Combat.lua:1844-1868,"
                "2626-2641)."
            ),
            "description": (
                "You can parry up to #slot{T_DUAL_WEAPON_DEFENSE:3} damage."
            ),
        },
        "T_GESTURE_OF_GUARDING:0": {
            "reasons": (
                "no_transform_fit",
                "expression_unverified",
            ),
            "raw_reason": "no_transform_fit",
            "text": "hand-damage-dependent",
            "source": (
                "game/modules/tome/data/talents/cursed/"
                "gestures.lua:20-40,262-267,301-306; "
                "game/modules/tome/class/interface/Combat.lua:1687"
            ),
            "kind": "state_dependent",
            "dependency": (
                "trunc(getGuardPercent(t) * best free-hand combatDamage / "
                "100)"
            ),
            "note": (
                "The displayed deflect amount is "
                "trunc(getGuardPercent(t) * best free-hand combatDamage / "
                "100), where getGuardPercent = combatTalentLimit(t,80,25,45) "
                "and the best free-hand combatDamage is the maximum "
                "combatDamage of the free or mindstar main/offhand hands "
                "(game/modules/tome/class/interface/Combat.lua:1687); it "
                "depends on the character's free-hand melee damage, and "
                "baseline 5 is one discovery character "
                "(game/modules/tome/data/talents/cursed/"
                "gestures.lua:20-40,262-267,301-306; "
                "game/modules/tome/class/interface/Combat.lua:1687)."
            ),
            "description": (
                "You deflect up to #slot{T_GESTURE_OF_GUARDING:0} damage."
            ),
        },
        "T_ELDRITCH_INFUSION:3": {
            "reasons": ("equipment_state", "assumed_static"),
            "raw_reason": "assumed_static",
            "text": "shield-tier-dependent",
            "source": (
                "game/modules/tome/data/talents/spells/"
                "eldritch-shield.lua:77-85,110-111,121,124"
            ),
            "kind": "equipment_state",
            "dependency": "getPowerBonus(self, t)",
            "note": (
                "The displayed current bonus is getPowerBonus(self, t) = "
                "combatTalentScale(t, 5, 10) * (main shield material_level + "
                "0.5 * offhand material_level), 0 with no equipped shields; "
                "it depends on the equipped shield material levels and "
                "baseline 0 has no shields "
                "(game/modules/tome/data/talents/spells/"
                "eldritch-shield.lua:77-85,110-111,121,124)."
            ),
            "description": (
                "Current bonus is #slot{T_ELDRITCH_INFUSION:3}."
            ),
        },
        "T_ELDRITCH_STONE:0": {
            "reasons": ("state_dependent", "assumed_static"),
            "raw_reason": "assumed_static",
            "text": "a shield-duration-dependent number of",
            "source": (
                "game/modules/tome/data/talents/gifts/"
                "earthen-power.lua:107,119,122,127; "
                "game/modules/tome/class/Actor.lua:8423-8425"
            ),
            "kind": "state_dependent",
            "dependency": "getShieldDuration(7) = 7 + shield_dur",
            "note": (
                "The displayed duration is getShieldDuration(7) = 7 + "
                "shield_dur, i.e. 7 plus the actor's shield_dur attribute "
                "via Actor:getShieldDuration "
                "(game/modules/tome/data/talents/gifts/"
                "earthen-power.lua:107,119,122,127; "
                "game/modules/tome/class/Actor.lua:8423-8425)."
            ),
            "description": (
                "Creates a shield around you for "
                "#slot{T_ELDRITCH_STONE:0} turns."
            ),
        },
        "T_BLACK_HOLE:5": {
            "reasons": ("state_dependent", "assumed_static"),
            "raw_reason": "assumed_static",
            "text": "entropy-dependent",
            "source": (
                "game/addons/tome-cults/tome-cults/data/talents/demented/"
                "entropy.lua:217,219-233"
            ),
            "kind": "state_dependent",
            "dependency": "EFF_ENTROPIC_WASTING",
            "note": (
                "The displayed current entropy is 0 unless Entropic Wasting "
                "(EFF_ENTROPIC_WASTING) is active, in which case it is "
                "(eff.power * eff.dur) * combatTalentScale(t, 5, 15) / 100; "
                "it depends on the active effect's power and duration and "
                "baseline 0 has no active Entropic Wasting "
                "(game/addons/tome-cults/tome-cults/data/talents/demented/"
                "entropy.lua:217,219-233)."
            ),
            "description": (
                "Each turn (currently #slot{T_BLACK_HOLE:5})."
            ),
        },
        "T_QUANTUM_TUNNELLING:1": {
            "reasons": ("state_dependent", "assumed_static"),
            "raw_reason": "assumed_static",
            "text": "a shield-duration-dependent number of",
            "source": (
                "game/addons/tome-cults/tome-cults/data/talents/demented/"
                "rift.lua:203,253,255-257; "
                "game/modules/tome/class/Actor.lua:8423-8425"
            ),
            "kind": "state_dependent",
            "dependency": "getShieldDuration(4) = 4 + shield_dur",
            "note": (
                "The displayed duration is getShieldDuration(4) = 4 + "
                "shield_dur, i.e. 4 plus the actor's shield_dur attribute "
                "via Actor:getShieldDuration "
                "(game/addons/tome-cults/tome-cults/data/talents/demented/"
                "rift.lua:203,253,255-257; "
                "game/modules/tome/class/Actor.lua:8423-8425)."
            ),
            "description": (
                "Granting you a shield for "
                "#slot{T_QUANTUM_TUNNELLING:1} turns."
            ),
        },
    }

    @staticmethod
    def _slot(slot_id, reason, status="sampled"):
        return {
            "slot_id": slot_id,
            "kind": "numeric",
            "status": status,
            "reason_code": reason,
            "transform": [],
            "call": None,
            "arg_values": {},
        }

    @staticmethod
    def _row(talent_id, slot_id, reason, value=0.0):
        return {
            "talent_id": talent_id,
            "name": talent_id,
            "formats": {
                "baseline": [
                    {
                        "ordinal": 1,
                        "format": "Value is %d.",
                        "args": [value],
                        "spans": [{"token": "0"}],
                    }
                ]
            },
            "texts": {"baseline": {"record": "Value is 0."}},
            "slots": [
                {
                    "slot_id": slot_id,
                    "kind": "numeric",
                    "status": "sampled",
                    "reason_code": reason,
                    "format_ordinal": 1,
                    "arg_index": 1,
                    "arg_values": {"baseline": value},
                    "call": None,
                    "transform": [],
                }
            ],
        }

    def test_map_accounts_for_the_eight_variable_rows(self):
        self.assertEqual(len(wiki.SOURCE_REVIEWED_VARIABLE), 82)
        for slot_id in self.VARIABLES:
            self.assertIn(slot_id, wiki.SOURCE_REVIEWED_VARIABLE)

    def test_each_row_emits_text_note_and_source(self):
        for slot_id, expected in self.VARIABLES.items():
            talent_id = slot_id.split(":", 1)[0]
            for reason in expected["reasons"]:
                with self.subTest(slot=slot_id, reason=reason):
                    rendered = wiki.render_slot(
                        talent_id, self._slot(slot_id, reason)
                    )
                    self.assertEqual(rendered["status"], "variable")
                    self.assertEqual(
                        rendered["variable"],
                        {"text": expected["text"], "source": expected["source"]},
                    )
                    self.assertEqual(rendered["source"], expected["source"])
                    self.assertIsNone(rendered["fragment"])
                    self.assertIsNone(rendered["literal"])
                    self.assertIsNone(rendered["template"])
                    self.assertIsNone(rendered["reason"])
                    self.assertEqual(len(rendered["notes"]), 1)
                    note = rendered["notes"][0]
                    self.assertEqual(note["text"], expected["note"])
                    self.assertEqual(note["kind"], expected["kind"])
                    self.assertEqual(note["source"], "source_reviewed")
                    self.assertEqual(note["source_ref"], expected["source"])
                    self.assertIn(expected["source"], note["text"])
                    self.assertIn(expected["dependency"], note["text"])
                    self.assertIn(":", note["text"])

    def test_plain_text_constraints_and_note_separation(self):
        for slot_id, expected in self.VARIABLES.items():
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                text = expected["text"]
                for bad in ("{{", "}}", "<x>", "#slot"):
                    self.assertNotIn(bad, text)
                    self.assertNotIn(bad, expected["source"])
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, expected["raw_reason"])
                )
                page_text = pagegen.render_description(
                    {
                        "talent_id": talent_id,
                        "description": expected["description"],
                    },
                    {slot_id: rendered},
                )
                self.assertEqual(
                    page_text,
                    expected["description"].replace(
                        f"#slot{{{slot_id}}}", text
                    ),
                )
                self.assertNotIn(expected["note"], page_text)
                self.assertNotIn(expected["source"], page_text)
                self.assertNotIn("#slot", page_text)

    def test_gesture_uses_variable_text_and_note_not_new_atom(self):
        expected = self.VARIABLES["T_GESTURE_OF_GUARDING:0"]
        rendered = wiki.render_slot(
            "T_GESTURE_OF_GUARDING",
            self._slot("T_GESTURE_OF_GUARDING:0", "no_transform_fit"),
        )
        self.assertEqual(rendered["status"], "variable")
        self.assertEqual(rendered["variable"]["text"], "hand-damage-dependent")
        note = rendered["notes"][0]["text"]
        self.assertIn(
            "trunc(getGuardPercent(t) * best free-hand combatDamage / 100)",
            note,
        )
        self.assertIn("combatTalentLimit(t,80,25,45)", note)
        self.assertNotIn("Best Free Hand Melee Damage", note)
        self.assertEqual(rendered["source"], expected["source"])

    def test_shield_duration_rows_use_exact_get_shield_duration(self):
        stone = wiki.render_slot(
            "T_ELDRITCH_STONE", self._slot("T_ELDRITCH_STONE:0", "assumed_static")
        )
        quantum = wiki.render_slot(
            "T_QUANTUM_TUNNELLING",
            self._slot("T_QUANTUM_TUNNELLING:1", "assumed_static"),
        )
        self.assertIn("getShieldDuration(7) = 7 + shield_dur", stone["notes"][0]["text"])
        self.assertIn(
            "getShieldDuration(4) = 4 + shield_dur", quantum["notes"][0]["text"]
        )

    def test_each_row_fails_closed_for_foreign_reasons(self):
        for slot_id in self.VARIABLES:
            talent_id = slot_id.split(":", 1)[0]
            for reason in ("conditional_value", "ok", "unrelated_reason"):
                with self.subTest(slot=slot_id, reason=reason):
                    rendered = wiki.render_slot(
                        talent_id, self._slot(slot_id, reason)
                    )
                    self.assertEqual(rendered["status"], "no_annotation")
                    self.assertEqual(rendered["reason"], reason)
                    self.assertNotIn("variable", rendered)
                    self.assertIsNone(rendered.get("fragment"))
                    self.assertIsNone(rendered.get("literal"))
        for slot_id, expected in self.VARIABLES.items():
            talent_id = slot_id.split(":", 1)[0]
            altered = slot_id.rsplit(":", 1)[0] + ":99"
            with self.subTest(slot=slot_id, altered=altered):
                rendered = wiki.render_slot(
                    talent_id, self._slot(altered, expected["reasons"][0])
                )
                self.assertEqual(rendered["status"], "no_annotation")
                self.assertNotIn("variable", rendered)

    def test_existing_ok_slots_are_not_overridden(self):
        for slot_id in self.VARIABLES:
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, "ok")
                )
                self.assertEqual(rendered["status"], "no_annotation")
                self.assertEqual(rendered["reason"], "ok")
                self.assertNotIn("variable", rendered)

    def test_notes_stay_out_of_desc_through_export_and_pagegen(self):
        for slot_id, expected in self.VARIABLES.items():
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                row = self._row(talent_id, slot_id, expected["raw_reason"])
                payload = export.build_export([row], [talent_id])
                talent = payload["talents"][talent_id]
                self.assertEqual(
                    talent["description"], f"Value is #slot{{{slot_id}}}."
                )
                rendered_slot = payload["slots"][slot_id]
                self.assertEqual(rendered_slot["status"], "variable")
                self.assertEqual(len(rendered_slot["notes"]), 1)
                page = pagegen.assemble_page(talent, payload["slots"])
                self.assertEqual(page["desc"], f"Value is {expected['text']}.")
                self.assertEqual(page["notes"], rendered_slot["notes"])
                self.assertNotIn(expected["note"], page["desc"])
                self.assertNotIn(expected["source"], page["desc"])

    def test_existing_variable_rows_are_unchanged(self):
        for slot_id, reason, text in (
            (
                "T_LIFE_SUPPORT:0",
                "equipment_state",
                "inscription-dependent",
            ),
            (
                "T_BALANCE:2",
                "state_dependent",
                "the accumulated solipsism threshold",
            ),
            (
                "T_BARRIER:0",
                "state_dependent",
                "a shield-duration-dependent number of",
            ),
            (
                "T_NULLMAIL:2",
                "state_dependent",
                "a shield-duration-dependent number of",
            ),
        ):
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    slot_id.split(":", 1)[0], self._slot(slot_id, reason)
                )
                self.assertEqual(rendered["status"], "variable")
                self.assertEqual(rendered["variable"]["text"], text)


class Phase8ArtifactExclusionTests(unittest.TestCase):
    """P8-7: exclude the two cohort v4 artifact slots without guessing."""

    DREAM_RECORD = (
        "<p>Craft a hammer for 184% weapon damage.</p>"
        "<p>Uses stat: 120% Wil</p>"
    )
    EXO_RECORD = (
        "Current exoskeleton life: 0/203\n"
        "You craft armor with 203 life."
    )

    def _dream_row(self, talent_id="T_DREAM_HAMMER"):
        inner = "120% Wil"
        return {
            "talent_id": talent_id,
            "name": "Dream Smith's Hammer" if talent_id == "T_DREAM_HAMMER" else "Other",
            "formats": {
                "baseline": [
                    {
                        "ordinal": 1,
                        "format": "%d%% %s",
                        "args": [120, "Wil"],
                        "args_exact": ["120", False],
                        "spans": [
                            {"arg_index": 1, "token": "120", "unique": True},
                            {"arg_index": 2, "token": "Wil", "unique": False},
                        ],
                    },
                    {
                        "ordinal": 4,
                        "format": (
                            "Craft a hammer for %d%% weapon damage.\n"
                            "Current Dream Hammer Stats:\n%s"
                        ),
                        "args": [184, inner],
                        "args_exact": ["184", False],
                        "spans": [
                            {"arg_index": 1, "token": "184", "unique": True},
                            {"arg_index": 2, "token": inner, "unique": False},
                        ],
                    },
                ]
            },
            "texts": {"baseline": {"record": self.DREAM_RECORD}},
            "slots": [
                {
                    "slot_id": f"{talent_id}:0",
                    "kind": "numeric",
                    "status": "sampled",
                    "reason_code": "assumed_static",
                    "format_ordinal": 1,
                    "arg_index": 1,
                    "arg_values": {"baseline": 120},
                    "call": None,
                    "transform": None,
                }
            ],
        }

    def _exo_row(self, talent_id="T_EXOSKELETON"):
        return {
            "talent_id": talent_id,
            "name": "Exoskeleton" if talent_id == "T_EXOSKELETON" else "Other",
            "formats": {
                "baseline": [
                    {
                        "ordinal": 1,
                        "format": (
                            "Current exoskeleton life: %d/%d\n"
                            "You craft armor with %d life."
                        ),
                        "args": [0, 203, 203],
                        "args_exact": ["0", "203", "203"],
                        "spans": [
                            {"arg_index": 1, "token": "0", "unique": True},
                            {"arg_index": 2, "token": "203", "unique": False},
                            {"arg_index": 3, "token": "203", "unique": False},
                        ],
                    }
                ]
            },
            "texts": {"baseline": {"record": self.EXO_RECORD}},
            "slots": [
                {
                    "slot_id": f"{talent_id}:0",
                    "kind": "numeric",
                    "status": "sampled",
                    "reason_code": "assumed_static",
                    "format_ordinal": 1,
                    "arg_index": 1,
                    "arg_values": {"baseline": 0},
                    "call": None,
                    "transform": None,
                }
            ],
        }

    def test_dream_hammer_nested_format_artifact_is_excluded(self):
        row = self._dream_row()
        payload = export.build_export([row], ["T_DREAM_HAMMER"])
        talent = payload["talents"]["T_DREAM_HAMMER"]
        self.assertNotIn("T_DREAM_HAMMER:0", payload["slots"])
        self.assertEqual(talent["slots"], [])
        self.assertEqual(talent["description"], self.DREAM_RECORD)
        self.assertNotIn("#slot{", talent["description"])
        self.assertEqual(
            talent["excluded_slots"],
            [
                {
                    "slot_id": "T_DREAM_HAMMER:0",
                    "reason": "nested_format_artifact",
                    "detail": (
                        "inner descCombat '%d%% %s' stat line ('120% Wil') "
                        "inside the outer %s; no top-level description span"
                    ),
                    "source": (
                        "game/modules/tome/data/talents/psionic/"
                        "dream-smith.lua:109-116; "
                        "game/modules/tome/class/Object.lua:832,854"
                    ),
                }
            ],
        )
        self.assertEqual(
            pagegen.render_description(talent, payload["slots"]),
            self.DREAM_RECORD,
        )
        # The raw extractor row stays private and unmodified.
        self.assertEqual(row["slots"][0]["slot_id"], "T_DREAM_HAMMER:0")
        self.assertEqual(row["slots"][0]["status"], "sampled")
        self.assertEqual(row["slots"][0]["reason_code"], "assumed_static")

    def test_exoskeleton_runtime_state_artifact_is_excluded(self):
        row = self._exo_row()
        payload = export.build_export([row], ["T_EXOSKELETON"])
        talent = payload["talents"]["T_EXOSKELETON"]
        self.assertNotIn("T_EXOSKELETON:0", payload["slots"])
        self.assertEqual(talent["slots"], [])
        self.assertEqual(talent["description"], self.EXO_RECORD)
        self.assertNotIn("#slot{", talent["description"])
        self.assertEqual(
            talent["excluded_slots"],
            [
                {
                    "slot_id": "T_EXOSKELETON:0",
                    "reason": "runtime_state_artifact",
                    "detail": (
                        "first %d in 'Current exoskeleton life: %d/%d' is the "
                        "live self.exoskeleton_absorb or 0 (spent shield "
                        "life), not a scaling formula; baseline 0 is not a "
                        "constant"
                    ),
                    "source": (
                        "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                        "gadgets.lua:130-146"
                    ),
                }
            ],
        )
        self.assertEqual(
            pagegen.render_description(talent, payload["slots"]),
            self.EXO_RECORD,
        )
        # The raw extractor row stays private and unmodified.
        self.assertEqual(row["slots"][0]["slot_id"], "T_EXOSKELETON:0")
        self.assertEqual(row["slots"][0]["status"], "sampled")
        self.assertEqual(row["slots"][0]["reason_code"], "assumed_static")

    def test_other_slot_on_same_talent_remains_declared_and_fails_closed(self):
        row = self._exo_row()
        row["slots"].append(
            {
                "slot_id": "T_EXOSKELETON:1",
                "kind": "numeric",
                "status": "sampled",
                "reason_code": "assumed_static",
                "format_ordinal": 1,
                "arg_index": 2,
                "arg_values": {"baseline": 203},
                "call": None,
                "transform": None,
            }
        )
        payload = export.build_export([row], ["T_EXOSKELETON"])
        talent = payload["talents"]["T_EXOSKELETON"]
        self.assertNotIn("T_EXOSKELETON:0", payload["slots"])
        self.assertEqual(
            payload["slots"]["T_EXOSKELETON:1"]["status"], "no_annotation"
        )
        self.assertEqual(talent["slots"], ["T_EXOSKELETON:1"])
        self.assertEqual(
            [item["slot_id"] for item in talent["excluded_slots"]],
            ["T_EXOSKELETON:0"],
        )
        with self.assertRaises(pagegen.PageAssemblyError) as caught:
            pagegen.render_description(talent, payload["slots"])
        self.assertEqual(caught.exception.slot_id, "T_EXOSKELETON:1")
        self.assertIn("no placeholder", caught.exception.reason)

    def test_same_shape_on_other_talent_is_not_excluded(self):
        row = self._dream_row("T_OTHER")
        payload = export.build_export([row], ["T_OTHER"])
        talent = payload["talents"]["T_OTHER"]
        self.assertEqual(
            payload["slots"]["T_OTHER:0"]["status"], "no_annotation"
        )
        self.assertEqual(talent["slots"], ["T_OTHER:0"])
        self.assertNotIn("excluded_slots", talent)
        with self.assertRaises(pagegen.PageAssemblyError) as caught:
            pagegen.render_description(talent, payload["slots"])
        self.assertEqual(caught.exception.slot_id, "T_OTHER:0")
        self.assertIn("no placeholder", caught.exception.reason)

    def test_excluded_artifact_placeholder_still_fails_closed(self):
        for talent_id in ("T_DREAM_HAMMER", "T_EXOSKELETON"):
            with self.subTest(talent=talent_id):
                talent = {
                    "talent_id": talent_id,
                    "description": f"Value is #slot{{{talent_id}:0}}.",
                }
                with self.assertRaises(pagegen.PageAssemblyError) as caught:
                    pagegen.render_description(talent, {})
                self.assertEqual(caught.exception.slot_id, f"{talent_id}:0")
                self.assertIn("missing slot", caught.exception.reason)

    def test_general_missing_placeholder_failure_is_not_weakened(self):
        talent = {
            "talent_id": "T_DREAM_HAMMER",
            "description": "No placeholder.",
            "slots": ["T_DREAM_HAMMER:4"],
        }
        with self.assertRaises(pagegen.PageAssemblyError) as caught:
            pagegen.render_description(talent, {})
        self.assertEqual(caught.exception.slot_id, "T_DREAM_HAMMER:4")
        self.assertIn("no placeholder", caught.exception.reason)


class Phase9RoutineCarrierSourceReviewTests(unittest.TestCase):
    """P9-4: the 21 routine existing-template carriers from cohort v5."""

    CARRIERS = {
        "T_SUPERCHARGE_GOLEM:0": {
            "reason": "expression_unverified",
            "fragment": "(60 + {{ctspd|15|450}}) / 7",
            "template": "ctspd",
            "args": ["15", "450"],
            "rounding": None,
            "source": (
                "game/modules/tome/data/talents/spells/"
                "advanced-golemancy.lua:86,121-126"
            ),
        },
        "T_BATHE_IN_LIGHT:2": {
            "reason": "expression_unverified",
            "fragment": (
                "100 * (0.75 * {{ctspd|4|80}})"
                " / (0.75 * {{ctspd|4|80}} + 50)"
            ),
            "template": ["ctspd", "ctspd"],
            "args": [["4", "80"], ["4", "80"]],
            "rounding": None,
            "source": (
                "game/modules/tome/data/talents/celestial/light.lua:64,83-91"
            ),
        },
        "T_HAYMAKER:2": {
            "reason": "unverified_x",
            "fragment": "{{cl|Talent Level|0.5|0|0|0.2|10}} * 100",
            "template": "cl",
            "args": ["Talent Level", "0.5", "0", "0", "0.2", "10"],
            "rounding": None,
            "source": (
                "game/modules/tome/data/talents/techniques/"
                "finishing-moves.lua:216-218,260,265; "
                "game/modules/tome/class/interface/Combat.lua:1521-1534"
            ),
        },
        "T_HAYMAKER:3": {
            "reason": "unverified_x",
            "fragment": "{{cl|Talent Level + 5|0.5|0|0|0.2|10}} * 100",
            "template": "cl",
            "args": ["Talent Level + 5", "0.5", "0", "0", "0.2", "10"],
            "rounding": None,
            "source": (
                "game/modules/tome/data/talents/techniques/"
                "finishing-moves.lua:215-218,261,265; "
                "game/modules/tome/class/interface/Combat.lua:1521-1534"
            ),
        },
        "T_RIMEBARK:0": {
            "reason": "expression_unverified",
            "fragment": "floor({{cs|Talent Level|5|0|10|5}}) + Resilience",
            "template": "cs",
            "args": ["Talent Level", "5", "0", "10", "5"],
            "rounding": "floor",
            "source": (
                "game/modules/tome/data/talents/gifts/summon-distance.lua:"
                "660,739-740; game/modules/tome/data/talents/gifts/"
                "summon-augmentation.lua:135"
            ),
        },
        "T_RITCH_FLAMESPITTER:0": {
            "reason": "expression_unverified",
            "fragment": "floor({{cs|Talent Level|5|0|10|5}}) + Resilience",
            "template": "cs",
            "args": ["Talent Level", "5", "0", "10", "5"],
            "rounding": "floor",
            "source": (
                "game/modules/tome/data/talents/gifts/summon-distance.lua:"
                "426,495-496; game/modules/tome/data/talents/gifts/"
                "summon-augmentation.lua:135"
            ),
        },
        "T_SCATTER_SHOT:0": {
            "reason": "ambiguous_composition",
            "fragment": "2 + floor({{ctl|8|3.5|5.5}})",
            "template": "ctl",
            "args": ["8", "3.5", "5.5"],
            "rounding": "floor",
            "source": (
                "game/modules/tome/data/talents/techniques/"
                "archery.lua:338,405-412"
            ),
        },
        "T_SPIDER:0": {
            "reason": "expression_unverified",
            "fragment": "floor({{cs|Talent Level|5|0|10|5}}) + Resilience",
            "template": "cs",
            "args": ["Talent Level", "5", "0", "10", "5"],
            "rounding": "floor",
            "source": (
                "game/modules/tome/data/talents/gifts/summon-utility.lua:"
                "249,327-328; game/modules/tome/data/talents/gifts/"
                "summon-augmentation.lua:135"
            ),
        },
        "T_TRICK_SHOT:0": {
            "reason": "expression_unverified",
            "fragment": "max(1, floor({{cts|0.8|4.5|log}}))",
            "template": "cts",
            "args": ["0.8", "4.5", "log"],
            "rounding": "floor",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                "gunslinging.lua:185,253-254"
            ),
        },
        "T_GRAND_ARRIVAL:3": {
            "reason": "ambiguous_composition",
            "fragment": "max(1, floor({{cts|0.3|2.7|log}}))",
            "template": "cts",
            "args": ["0.3", "2.7", "log"],
            "rounding": "floor",
            "source": (
                "game/modules/tome/data/talents/gifts/"
                "summon-advanced.lua:68,86"
            ),
        },
        "T_GRAND_ARRIVAL:8": {
            "reason": "ambiguous_call",
            "fragment": "floor({{cts|1.3|3.7|log}})",
            "template": "cts",
            "args": ["1.3", "3.7", "log"],
            "rounding": "floor",
            "source": (
                "game/modules/tome/data/talents/gifts/"
                "summon-advanced.lua:65,73,86"
            ),
        },
        "T_SOLIPSISM:2": {
            "reason": "expression_unverified",
            "fragment": (
                "100 - (100 - {{ctl|50|3|11}})"
                " / (1 + (1 + Character Level) / 80)"
            ),
            "template": "ctl",
            "args": ["50", "3", "11"],
            "rounding": None,
            "source": (
                "game/modules/tome/data/talents/psionic/"
                "solipsism.lua:31-36,57,61,63"
            ),
        },
        "T_POISON_STORM:4": {
            "reason": "expression_unverified",
            "fragment": "150 * {{cts|15|40}} / ({{cts|15|40}} + 50)",
            "template": ["cts", "cts"],
            "args": [["15", "40"], ["15", "40"]],
            "rounding": None,
            "source": (
                "game/modules/tome/data/talents/corruptions/"
                "blight.lua:168-173,209-217"
            ),
        },
        "T_POISON_STORM:6": {
            "reason": "expression_unverified",
            "fragment": "50 * {{cts|15|40}} / ({{cts|15|40}} + 26)",
            "template": ["cts", "cts"],
            "args": [["15", "40"], ["15", "40"]],
            "rounding": None,
            "source": (
                "game/modules/tome/data/talents/corruptions/"
                "blight.lua:168-173,209-217"
            ),
        },
        "T_AURA_OF_SILENCE:3": {
            "reason": "expression_unverified",
            "fragment": "max({{ctmd|1|110}}, {{ctpd|1|110}})",
            "template": ["ctmd", "ctpd"],
            "args": [["1", "110"], ["1", "110"]],
            "rounding": None,
            "source": (
                "game/modules/tome/data/talents/gifts/antimagic.lua:"
                "19-21,77,111-117; game/modules/tome/class/interface/"
                "Combat.lua:2152-2158,1771-1777"
            ),
        },
        "T_DEEPROCK_FORM:4": {
            "reason": "expression_source_unavailable",
            "fragment": "{{ctl|100|6.6|13}}",
            "template": "ctl",
            "args": ["100", "6.6", "13"],
            "rounding": None,
            "source": (
                "game/modules/tome/data/talents/spells/deeprock.lua:34,58,60"
            ),
        },
        "T_DEEPROCK_FORM:6": {
            "reason": "expression_source_unavailable",
            "fragment": "{{cts|7.3|11.5|0.75}}",
            "template": "cts",
            "args": ["7.3", "11.5", "0.75"],
            "rounding": None,
            "source": (
                "game/modules/tome/data/talents/spells/deeprock.lua:35,58,60"
            ),
        },
        "T_SPLIT:1": {
            "reason": "expression_unverified",
            "fragment": "80 - floor({{ctl|40|5|20}})",
            "template": "ctl",
            "args": ["40", "5", "20"],
            "rounding": "floor",
            "source": (
                "game/addons/tome-cults/tome-cults/data/talents/demented/"
                "timethief.lua:187-188,307-314"
            ),
        },
        "T_SPLIT:2": {
            "reason": "ambiguous_composition",
            "fragment": "40 + floor({{ctl|40|5|20}})",
            "template": "ctl",
            "args": ["40", "5", "20"],
            "rounding": "floor",
            "source": (
                "game/addons/tome-cults/tome-cults/data/talents/demented/"
                "timethief.lua:188,301,307-314"
            ),
        },
        "T_SPLIT:3": {
            "reason": "ambiguous_composition",
            "fragment": "20 + floor({{ctl|40|5|20}})",
            "template": "ctl",
            "args": ["40", "5", "20"],
            "rounding": "floor",
            "source": (
                "game/addons/tome-cults/tome-cults/data/talents/demented/"
                "timethief.lua:188,239,307-314"
            ),
        },
        "T_SPLIT:4": {
            "reason": "ambiguous_composition",
            "fragment": "40 + floor({{ctl|40|5|20}})",
            "template": "ctl",
            "args": ["40", "5", "20"],
            "rounding": "floor",
            "source": (
                "game/addons/tome-cults/tome-cults/data/talents/demented/"
                "timethief.lua:188,301,307-314"
            ),
        },
    }

    FORMAT_CASES = {
        "T_SUPERCHARGE_GOLEM:0": ("%0.2f", "1.00", "Value is 1.00.", ""),
        "T_BATHE_IN_LIGHT:2": ("%d%%", "1", "Value is 1%.", "%"),
        "T_HAYMAKER:2": ("%d%%", "1", "Value is 1%.", "%"),
        "T_HAYMAKER:3": ("%d%%", "1", "Value is 1%.", "%"),
        "T_RIMEBARK:0": ("%d", "1", "Value is 1.", ""),
        "T_RITCH_FLAMESPITTER:0": ("%d", "1", "Value is 1.", ""),
        "T_SCATTER_SHOT:0": ("%d", "1", "Value is 1.", ""),
        "T_SPIDER:0": ("%d", "1", "Value is 1.", ""),
        "T_TRICK_SHOT:0": ("%d", "1", "Value is 1.", ""),
        "T_GRAND_ARRIVAL:3": ("%d", "1", "Value is 1.", ""),
        "T_GRAND_ARRIVAL:8": ("%d", "1", "Value is 1.", ""),
        "T_SOLIPSISM:2": ("%0.1f%%", "1.0", "Value is 1.0%.", "%"),
        "T_POISON_STORM:4": ("%d%%", "1", "Value is 1%.", "%"),
        "T_POISON_STORM:6": ("%d%%", "1", "Value is 1%.", "%"),
        "T_AURA_OF_SILENCE:3": ("%0.2f", "1.00", "Value is 1.00.", ""),
        "T_DEEPROCK_FORM:4": ("%0.1f%%", "1.0", "Value is 1.0%.", "%"),
        "T_DEEPROCK_FORM:6": ("%d", "1", "Value is 1.", ""),
        "T_SPLIT:1": ("%d%%", "1", "Value is 1%.", "%"),
        "T_SPLIT:2": ("%d%%", "1", "Value is 1%.", "%"),
        "T_SPLIT:3": ("%d%%", "1", "Value is 1%.", "%"),
        "T_SPLIT:4": ("%d%%", "1", "Value is 1%.", "%"),
    }

    @staticmethod
    def _slot(slot_id, reason_code=None, status="sampled", **extra):
        slot = {
            "slot_id": slot_id,
            "kind": "numeric",
            "status": status,
            "reason_code": reason_code,
            "transform": [],
            "call": None,
            "arg_values": {},
        }
        slot.update(extra)
        return slot

    @staticmethod
    def _row(
        talent_id, slot_id, directive, token, record_text, reason, value=0.0
    ):
        return {
            "talent_id": talent_id,
            "name": talent_id,
            "formats": {
                "baseline": [
                    {
                        "ordinal": 1,
                        "format": "Value is " + directive + ".",
                        "args": [value],
                        "spans": [{"token": token}],
                    }
                ]
            },
            "texts": {"baseline": {"record": record_text}},
            "slots": [
                {
                    "slot_id": slot_id,
                    "kind": "numeric",
                    "status": "sampled",
                    "reason_code": reason,
                    "format_ordinal": 1,
                    "arg_index": 1,
                    "arg_values": {"baseline": value},
                    "call": None,
                    "transform": [],
                }
            ],
        }

    def test_map_accounts_for_exactly_the_twenty_one_targets(self):
        self.assertEqual(
            set(wiki.SOURCE_REVIEWED_COHORT_V5_CARRIERS),
            set(self.CARRIERS),
        )
        self.assertEqual(len(wiki.SOURCE_REVIEWED_COHORT_V5_CARRIERS), 21)
        existing = (
            set(wiki.SOURCE_REVIEWED_CARRIERS)
            | set(wiki.SOURCE_REVIEWED_COMPOSITE_CARRIERS)
            | set(wiki.SOURCE_REVIEWED_CTS_CARRIERS)
            | set(wiki.SOURCE_REVIEWED_COHORT_V2_CARRIERS)
            | set(wiki.SOURCE_REVIEWED_COHORT_V3_CARRIERS)
            | set(wiki.SOURCE_REVIEWED_COHORT_V4_CARRIERS)
            | set(wiki.SOURCE_REVIEWED_COHORT_V4_SPECIAL_CARRIERS)
        )
        self.assertFalse(set(self.CARRIERS) & existing)

    def test_each_carrier_emits_fragment_template_args_rounding_source(self):
        for slot_id, expected in self.CARRIERS.items():
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, expected["reason"])
                )
                self.assertEqual(rendered["status"], "ok")
                self.assertEqual(rendered["fragment"], expected["fragment"])
                self.assertEqual(rendered["template"], expected["template"])
                self.assertEqual(rendered["args"], expected["args"])
                self.assertEqual(rendered["rounding"], expected["rounding"])
                self.assertEqual(rendered["source"], expected["source"])
                self.assertIsNone(rendered.get("literal"))
                self.assertIsNone(rendered.get("reason"))
                self.assertEqual(rendered["notes"], [])
                self.assertNotIn("<x>", rendered["fragment"])

    def test_parameter_order_and_symbols_match_templates(self):
        for slot_id, expected in self.CARRIERS.items():
            fragment = expected["fragment"]
            with self.subTest(slot=slot_id):
                if slot_id == "T_SUPERCHARGE_GOLEM:0":
                    worm = wiki.SOURCE_REVIEWED_CARRIERS[
                        "T_WORM_THAT_WALKS:0"
                    ]
                    self.assertEqual(fragment, worm["fragment"])
                    self.assertEqual(expected["args"], worm["args"])
                    self.assertNotIn("|PM", fragment)
                if slot_id == "T_BATHE_IN_LIGHT:2":
                    self.assertEqual(fragment.count("{{ctspd|4|80}}"), 2)
                    self.assertEqual(expected["template"], ["ctspd", "ctspd"])
                    self.assertIn("0.75 * {{ctspd|4|80}}", fragment)
                    self.assertTrue(fragment.endswith(" + 50)"))
                if slot_id.startswith("T_HAYMAKER:"):
                    self.assertTrue(fragment.endswith("}} * 100"))
                    if slot_id.endswith(":3"):
                        self.assertIn("{{cl|Talent Level + 5|", fragment)
                    else:
                        self.assertIn("{{cl|Talent Level|", fragment)
                    self.assertEqual(expected["rounding"], None)
                if slot_id in {
                    "T_RIMEBARK:0",
                    "T_RITCH_FLAMESPITTER:0",
                    "T_SPIDER:0",
                }:
                    self.assertEqual(
                        fragment,
                        "floor({{cs|Talent Level|5|0|10|5}}) + Resilience",
                    )
                    self.assertNotIn("- 1", fragment)
                    self.assertIn("summon-augmentation.lua:135", expected["source"])
                if slot_id == "T_SCATTER_SHOT:0":
                    self.assertEqual(fragment, "2 + floor({{ctl|8|3.5|5.5}})")
                if slot_id in {"T_TRICK_SHOT:0", "T_GRAND_ARRIVAL:3"}:
                    self.assertIn("|log}}", fragment)
                    self.assertEqual(expected["args"][-1], "log")
                    self.assertNotIn("0.75P", fragment)
                if slot_id == "T_GRAND_ARRIVAL:8":
                    self.assertEqual(fragment, "floor({{cts|1.3|3.7|log}})")
                if slot_id == "T_SOLIPSISM:2":
                    self.assertIn("{{ctl|50|3|11}}", fragment)
                    self.assertIn("(1 + Character Level) / 80", fragment)
                    self.assertFalse(fragment.startswith("floor("))
                if slot_id in {"T_POISON_STORM:4", "T_POISON_STORM:6"}:
                    self.assertEqual(fragment.count("{{cts|15|40}}"), 2)
                    self.assertEqual(expected["template"], ["cts", "cts"])
                    self.assertTrue(
                        fragment.endswith(" + 50)")
                        if slot_id.endswith(":4")
                        else fragment.endswith(" + 26)")
                    )
                if slot_id == "T_AURA_OF_SILENCE:3":
                    self.assertEqual(
                        fragment, "max({{ctmd|1|110}}, {{ctpd|1|110}})"
                    )
                    self.assertFalse(fragment.startswith("floor("))
                if slot_id == "T_DEEPROCK_FORM:4":
                    self.assertEqual(fragment, "{{ctl|100|6.6|13}}")
                    self.assertNotIn("floor", fragment)
                if slot_id == "T_DEEPROCK_FORM:6":
                    self.assertEqual(fragment, "{{cts|7.3|11.5|0.75}}")
                    self.assertNotIn("floor", fragment)
                if slot_id.startswith("T_SPLIT:"):
                    self.assertIn("floor({{ctl|40|5|20}})", fragment)
                    if slot_id.endswith(":1"):
                        self.assertTrue(fragment.startswith("80 - "))
                    elif slot_id.endswith(":3"):
                        self.assertTrue(fragment.startswith("20 + "))
                    else:
                        self.assertTrue(fragment.startswith("40 + "))
        self.assertEqual(
            self.CARRIERS["T_SPLIT:2"]["fragment"],
            self.CARRIERS["T_SPLIT:4"]["fragment"],
        )
        self.assertEqual(
            self.CARRIERS["T_SPLIT:2"]["args"],
            self.CARRIERS["T_SPLIT:4"]["args"],
        )

    def test_pre_verify_reason_also_resolves_expression_carriers(self):
        for slot_id, expected in self.CARRIERS.items():
            if expected["reason"] not in (
                "expression_unverified",
                "expression_source_unavailable",
            ):
                continue
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, "no_transform_fit")
                )
                self.assertEqual(rendered["status"], "ok")
                self.assertEqual(rendered["fragment"], expected["fragment"])
                self.assertEqual(rendered["source"], expected["source"])

    def test_foreign_reason_fails_closed_for_every_carrier(self):
        for slot_id in self.CARRIERS:
            talent_id = slot_id.split(":", 1)[0]
            for reason in (
                "conditional_value",
                "assumed_static",
                "unsupported",
                "ok",
            ):
                with self.subTest(slot=slot_id, reason=reason):
                    rendered = wiki.render_slot(
                        talent_id, self._slot(slot_id, reason)
                    )
                    self.assertEqual(rendered["status"], "no_annotation")
                    self.assertEqual(rendered["reason"], reason)
                    self.assertIsNone(rendered.get("fragment"))
                    self.assertIsNone(rendered.get("source"))

    def test_exact_slot_id_is_required_for_every_carrier(self):
        for slot_id, expected in self.CARRIERS.items():
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id,
                    self._slot(talent_id + ":99", expected["reason"]),
                )
                self.assertNotEqual(rendered["status"], "ok")
                self.assertNotEqual(
                    rendered.get("fragment"), expected["fragment"]
                )
                self.assertIsNone(rendered.get("source"))

    def test_existing_ok_slots_are_not_overridden(self):
        for slot_id in self.CARRIERS:
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, "ok")
                )
                self.assertEqual(rendered["status"], "no_annotation")
                self.assertEqual(rendered["reason"], "ok")
                self.assertIsNone(rendered.get("fragment"))
                self.assertIsNone(rendered.get("source"))

    def test_correlated_slots_are_not_overridden(self):
        for slot_id, expected in self.CARRIERS.items():
            talent_id = slot_id.split(":", 1)[0]
            slot = {
                "slot_id": slot_id,
                "kind": "numeric",
                "status": "correlated",
                "call": {"fn": "getTalentLevel", "kind": "observation"},
                "arg_values": {"effective-1": 1.0, "effective-5": 5.0},
                "transform": [],
            }
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(talent_id, slot)
                self.assertNotEqual(
                    rendered.get("fragment"), expected["fragment"]
                )
                self.assertNotEqual(rendered.get("source"), expected["source"])

    def test_haymaker_correlated_unstable_call_limit_emits(self):
        for ordinal in (2, 3):
            slot_id = f"T_HAYMAKER:{ordinal}"
            slot = {
                "slot_id": slot_id,
                "kind": "numeric",
                "status": "correlated",
                "call": {
                    "fn": "combatLimit",
                    "kind": "primitive",
                    "ordinal": ordinal,
                },
                "call_args": [1, 0.5, 0, 0, 0.2, 10],
                "call_args_stable": False,
                "call_args_unstable": [0],
                "transform": ["mul100"],
                "arg_values": {},
            }
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot("T_HAYMAKER", slot)
                self.assertEqual(rendered["status"], "ok")
                self.assertEqual(
                    rendered["fragment"],
                    self.CARRIERS[slot_id]["fragment"],
                )
                self.assertEqual(
                    rendered["source"], self.CARRIERS[slot_id]["source"]
                )

    def test_haymaker_stable_call_limit_does_not_use_reviewed_carrier(self):
        slot = {
            "slot_id": "T_HAYMAKER:2",
            "kind": "numeric",
            "status": "correlated",
            "call": {"fn": "combatLimit", "kind": "primitive", "ordinal": 2},
            "call_args": [1, 0.5, 0, 0, 0.2, 10],
            "call_args_stable": True,
            "transform": ["mul100"],
            "arg_values": {},
        }
        rendered = wiki.render_slot("T_HAYMAKER", slot)
        self.assertNotEqual(rendered["status"], "ok")
        self.assertNotEqual(
            rendered.get("fragment"),
            self.CARRIERS["T_HAYMAKER:2"]["fragment"],
        )

    def test_export_pages_substitute_each_fragment_with_display_format(self):
        for slot_id, expected in self.CARRIERS.items():
            talent_id = slot_id.split(":", 1)[0]
            directive, token, record_text, suffix = self.FORMAT_CASES[slot_id]
            with self.subTest(slot=slot_id):
                row = self._row(
                    talent_id,
                    slot_id,
                    directive,
                    token,
                    record_text,
                    expected["reason"],
                    value=1.0,
                )
                payload = export.build_export([row], [talent_id])
                talent = payload["talents"][talent_id]
                self.assertEqual(talent["layout"], "verified")
                self.assertEqual(talent["placeholders"], 1)
                self.assertEqual(
                    talent["description"],
                    f"Value is #slot{{{slot_id}}}{suffix}.",
                )
                self.assertEqual(
                    pagegen.render_description(talent, payload["slots"]),
                    f"Value is {expected['fragment']}{suffix}.",
                )

    def test_prior_carriers_and_adjacent_rows_are_unchanged(self):
        self.assertEqual(len(wiki.SOURCE_REVIEWED_CARRIERS), 3)
        self.assertEqual(len(wiki.SOURCE_REVIEWED_COMPOSITE_CARRIERS), 4)
        self.assertEqual(len(wiki.SOURCE_REVIEWED_CTS_CARRIERS), 5)
        self.assertEqual(len(wiki.SOURCE_REVIEWED_PM_EXTENSION_CARRIERS), 10)
        self.assertEqual(len(wiki.SOURCE_REVIEWED_COHORT_V2_CARRIERS), 21)
        self.assertEqual(len(wiki.SOURCE_REVIEWED_COHORT_V3_CARRIERS), 16)
        self.assertEqual(len(wiki.SOURCE_REVIEWED_COHORT_V4_CARRIERS), 12)
        self.assertEqual(
            len(wiki.SOURCE_REVIEWED_COHORT_V4_SPECIAL_CARRIERS), 3
        )
        worm = wiki.render_slot(
            "T_WORM_THAT_WALKS",
            self._slot("T_WORM_THAT_WALKS:0", "expression_unverified"),
        )
        self.assertEqual(worm["status"], "ok")
        self.assertEqual(worm["fragment"], "(60 + {{ctspd|15|450}}) / 7")
        deeprock_literal = wiki.render_slot(
            "T_DEEPROCK_FORM",
            self._slot("T_DEEPROCK_FORM:1", "expression_unverified"),
        )
        self.assertEqual(deeprock_literal["status"], "literal")
        self.assertEqual(
            deeprock_literal["literal"]["text"],
            "floor(combatLimit(combatTalentSpellDamage(t, 10, 150), "
            "30, 5, 0, 15.3, 103))",
        )
        solipsism_literal = wiki.render_slot(
            "T_SOLIPSISM",
            self._slot("T_SOLIPSISM:3", "expression_unverified"),
        )
        self.assertEqual(solipsism_literal["status"], "literal")
        self.assertEqual(
            solipsism_literal["literal"]["text"],
            "100 * (1 - 1 / (1 + (1 + Character Level) / 80))",
        )


class Phase9SpecialCarrierSourceReviewTests(unittest.TestCase):
    """P9-5: the 13 special existing-template carriers from cohort v5."""

    CARRIERS = {
        "T_CREEPING_DARKNESS:3": {
            "reason": "no_source_candidate",
            "fragment": (
                "floor({{cs|Raw Talent Level of Creeping Darkness"
                " + Raw Talent Level of Dark Vision"
                " + Raw Talent Level of Dark Torrent"
                " + Raw Talent Level of Dark Tendrils|5|1|40|20}})"
            ),
            "template": "cs",
            "args": [
                (
                    "Raw Talent Level of Creeping Darkness"
                    " + Raw Talent Level of Dark Vision"
                    " + Raw Talent Level of Dark Torrent"
                    " + Raw Talent Level of Dark Tendrils"
                ),
                "5",
                "1",
                "40",
                "20",
            ],
            "rounding": "floor",
            "source": (
                "game/modules/tome/data/talents/cursed/"
                "darkness.lua:140-153,348-353"
            ),
        },
        "T_SHADOW_MAGES:3": {
            "reason": "expression_unverified",
            "fragment": "Talent Level >= 3 ? {{gtl|1|5|raw}} : 0",
            "template": "gtl",
            "args": ["1", "5", "raw"],
            "rounding": None,
            "source": (
                "game/modules/tome/data/talents/cursed/"
                "shadows.lua:553-559,598-602"
            ),
        },
        "T_SHADOW_MAGES:4": {
            "reason": "expression_unverified",
            "fragment": (
                "floor(Talent Level) >= 3 ? "
                "{{cl|sqrt(Talent Level)|100|7|1|15.65|2.23}} : 0"
            ),
            "template": "cl",
            "args": ["sqrt(Talent Level)", "100", "7", "1", "15.65", "2.23"],
            "rounding": None,
            "source": (
                "game/modules/tome/data/talents/cursed/"
                "shadows.lua:543-549,598-602; "
                "game/modules/tome/class/interface/Combat.lua:1521"
            ),
        },
        "T_WEAKNESS:4": {
            "reason": "no_source_candidate",
            "fragment": (
                "{{cs|Talent Level of Gloom + Talent Level of Weakness"
                " + Talent Level of Mindrot + Talent Level of Sanctuary"
                "|1|1|40|20|0.7}}"
            ),
            "template": "cs",
            "args": [
                (
                    "Talent Level of Gloom + Talent Level of Weakness"
                    " + Talent Level of Mindrot + Talent Level of Sanctuary"
                ),
                "1",
                "1",
                "40",
                "20",
                "0.7",
            ],
            "rounding": None,
            "source": (
                "game/modules/tome/data/talents/cursed/gloom.lua:29-32,150,153"
            ),
        },
        "T_BOULDER_ROCK:5": {
            "reason": "unverified_x",
            "fragment": "{{cs|Strength * (2 * Raw Talent Level)|12|0|262|500}}",
            "template": "cs",
            "args": [
                "Strength * (2 * Raw Talent Level)",
                "12",
                "0",
                "262",
                "500",
            ],
            "rounding": None,
            "source": (
                "game/modules/tome/data/talents/spells/deeprock.lua:89,92; "
                "game/modules/tome/data/talents/misc/npcs.lua:1167,1181"
            ),
        },
        "T_TRAP_MASTERY:3": {
            "reason": "no_source_candidate",
            "fragment": (
                "max(1, {{cs|Talent Level * Cunning|10|3.75|75|125|0.25}})"
            ),
            "template": "cs",
            "args": [
                "Talent Level * Cunning",
                "10",
                "3.75",
                "75",
                "125",
                "0.25",
            ],
            "rounding": None,
            "source": (
                "game/modules/tome/data/talents/cunning/"
                "traps.lua:73,102-106,565,665"
            ),
        },
        "T_TRAP_MASTERY:4": {
            "reason": "no_source_candidate",
            "fragment": (
                "1.25 * max(1, {{cs|Talent Level * Cunning"
                "|10|3.75|75|125|0.25}})"
            ),
            "template": "cs",
            "args": [
                "Talent Level * Cunning",
                "10",
                "3.75",
                "75",
                "125",
                "0.25",
            ],
            "rounding": None,
            "source": (
                "game/modules/tome/data/talents/cunning/"
                "traps.lua:73,565,636,665"
            ),
        },
        "T_TRAP_MASTERY:6": {
            "reason": "expression_unverified",
            "fragment": (
                "min(100, 10 * {{trap|25|100|Cun}}"
                " + min(25, Talent Level of Trap Launcher))"
            ),
            "template": "trap",
            "args": ["25", "100", "Cun"],
            "rounding": None,
            "source": (
                "game/modules/tome/data/talents/cunning/"
                "traps.lua:84,102-106,564,665,763,777"
            ),
            "notes": True,
        },
        "T_PURGING_TRAP:0": {
            "reason": "expression_unverified",
            "fragment": "(25 + {{trap|25|100|Wil}} * 25)",
            "template": "trap",
            "args": ["25", "100", "Wil"],
            "rounding": None,
            "source": (
                "game/modules/tome/data/talents/cunning/"
                "traps.lua:102-106,1860,1948-1960"
            ),
            "notes": True,
        },
        "T_PURGING_TRAP:1": {
            "reason": "expression_unverified",
            "fragment": "((25 + {{trap|25|100|Wil}} * 25) / 2)",
            "template": "trap",
            "args": ["25", "100", "Wil"],
            "rounding": None,
            "source": (
                "game/modules/tome/data/talents/cunning/"
                "traps.lua:102-106,1860,1948-1960"
            ),
            "notes": True,
        },
        "T_PURGING_TRAP:2": {
            "reason": "expression_unverified",
            "fragment": "((25 + {{trap|25|100|Wil}} * 25) / 4)",
            "template": "trap",
            "args": ["25", "100", "Wil"],
            "rounding": None,
            "source": (
                "game/modules/tome/data/talents/cunning/"
                "traps.lua:102-106,1860,1948-1960"
            ),
            "notes": True,
        },
        "T_PURGING_TRAP:3": {
            "reason": "expression_unverified",
            "fragment": "((25 + {{trap|25|100|Wil}} * 25) / 4)",
            "template": "trap",
            "args": ["25", "100", "Wil"],
            "rounding": None,
            "source": (
                "game/modules/tome/data/talents/cunning/"
                "traps.lua:102-106,1860,1948-1960"
            ),
            "notes": True,
        },
        "T_PURGING_TRAP:4": {
            "reason": "expression_unverified",
            "fragment": "(25 + {{trap|25|100|Wil}} * 25)",
            "template": "trap",
            "args": ["25", "100", "Wil"],
            "rounding": None,
            "source": (
                "game/modules/tome/data/talents/cunning/"
                "traps.lua:102-106,1860,1948-1960"
            ),
            "notes": True,
        },
    }

    FORMAT_CASES = {
        "T_CREEPING_DARKNESS:3": ("%d%%", "1", "Value is 1%.", "%"),
        "T_SHADOW_MAGES:3": ("%d", "1", "Value is 1.", ""),
        "T_SHADOW_MAGES:4": ("%d%%", "1", "Value is 1%.", "%"),
        "T_WEAKNESS:4": ("%d", "1", "Value is 1.", ""),
        "T_BOULDER_ROCK:5": ("%0.2f", "1.00", "Value is 1.00.", ""),
        "T_TRAP_MASTERY:3": ("%d", "1", "Value is 1.", ""),
        "T_TRAP_MASTERY:4": ("%d", "1", "Value is 1.", ""),
        "T_TRAP_MASTERY:6": ("%d%%", "1", "Value is 1%.", "%"),
        "T_PURGING_TRAP:0": ("%d", "1", "Value is 1.", ""),
        "T_PURGING_TRAP:1": ("%d", "1", "Value is 1.", ""),
        "T_PURGING_TRAP:2": ("%d", "1", "Value is 1.", ""),
        "T_PURGING_TRAP:3": ("%d", "1", "Value is 1.", ""),
        "T_PURGING_TRAP:4": ("%0.2f", "1.00", "Value is 1.00.", ""),
    }

    @staticmethod
    def _slot(slot_id, reason_code=None, status="sampled", **extra):
        slot = {
            "slot_id": slot_id,
            "kind": "numeric",
            "status": status,
            "reason_code": reason_code,
            "transform": [],
            "call": None,
            "arg_values": {},
        }
        slot.update(extra)
        return slot

    @staticmethod
    def _row(
        talent_id, slot_id, directive, token, record_text, reason, value=0.0
    ):
        return {
            "talent_id": talent_id,
            "name": talent_id,
            "formats": {
                "baseline": [
                    {
                        "ordinal": 1,
                        "format": "Value is " + directive + ".",
                        "args": [value],
                        "spans": [{"token": token}],
                    }
                ]
            },
            "texts": {"baseline": {"record": record_text}},
            "slots": [
                {
                    "slot_id": slot_id,
                    "kind": "numeric",
                    "status": "sampled",
                    "reason_code": reason,
                    "format_ordinal": 1,
                    "arg_index": 1,
                    "arg_values": {"baseline": value},
                    "call": None,
                    "transform": [],
                }
            ],
        }

    def test_map_accounts_for_exactly_the_thirteen_targets(self):
        self.assertEqual(
            set(wiki.SOURCE_REVIEWED_COHORT_V5_SPECIAL_CARRIERS),
            set(self.CARRIERS),
        )
        self.assertEqual(
            len(wiki.SOURCE_REVIEWED_COHORT_V5_SPECIAL_CARRIERS), 13
        )
        existing = (
            set(wiki.SOURCE_REVIEWED_CARRIERS)
            | set(wiki.SOURCE_REVIEWED_COMPOSITE_CARRIERS)
            | set(wiki.SOURCE_REVIEWED_CTS_CARRIERS)
            | set(wiki.SOURCE_REVIEWED_COHORT_V2_CARRIERS)
            | set(wiki.SOURCE_REVIEWED_COHORT_V3_CARRIERS)
            | set(wiki.SOURCE_REVIEWED_COHORT_V4_CARRIERS)
            | set(wiki.SOURCE_REVIEWED_COHORT_V4_SPECIAL_CARRIERS)
            | set(wiki.SOURCE_REVIEWED_COHORT_V5_CARRIERS)
            | set(wiki.SOURCE_REVIEWED_PM_EXTENSION_CARRIERS)
        )
        self.assertFalse(set(self.CARRIERS) & existing)

    def test_each_carrier_emits_fragment_template_args_rounding_source(self):
        for slot_id, expected in self.CARRIERS.items():
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, expected["reason"])
                )
                self.assertEqual(rendered["status"], "ok")
                self.assertEqual(rendered["fragment"], expected["fragment"])
                self.assertEqual(rendered["template"], expected["template"])
                self.assertEqual(rendered["args"], expected["args"])
                self.assertEqual(rendered["rounding"], expected["rounding"])
                self.assertEqual(rendered["source"], expected["source"])
                self.assertIsNone(rendered.get("literal"))
                self.assertIsNone(rendered.get("reason"))
                self.assertNotIn("<x>", rendered["fragment"])
                if expected.get("notes"):
                    self.assertEqual(len(rendered["notes"]), 1)
                    note = rendered["notes"][0]
                    self.assertIn("Trap Priming", note["text"])
                    self.assertIn("12/60", note["text"])
                    self.assertIn("25/100", note["text"])
                    self.assertEqual(note["kind"], "state_dependent")
                    self.assertEqual(note["source"], "source_reviewed")
                    self.assertNotIn(note["text"], rendered["fragment"])
                else:
                    self.assertEqual(rendered["notes"], [])

    def test_parameter_order_and_symbols_match_templates(self):
        dark = wiki.SOURCE_REVIEWED_COHORT_V4_CARRIERS["T_DARK_VISION:2"]
        creeping = self.CARRIERS["T_CREEPING_DARKNESS:3"]
        self.assertEqual(creeping["fragment"], dark["fragment"])
        self.assertEqual(creeping["args"], dark["args"])
        self.assertEqual(creeping["template"], "cs")
        self.assertIn("Raw Talent Level of Creeping Darkness", creeping["fragment"])
        self.assertIn("Raw Talent Level of Dark Tendrils", creeping["fragment"])
        self.assertIn("darkness.lua:140-153,348-353", creeping["source"])

        close = self.CARRIERS["T_SHADOW_MAGES:3"]
        far = self.CARRIERS["T_SHADOW_MAGES:4"]
        self.assertEqual(close["fragment"], "Talent Level >= 3 ? {{gtl|1|5|raw}} : 0")
        self.assertNotIn("floor(Talent Level) >= 3", close["fragment"])
        self.assertEqual(
            far["fragment"],
            "floor(Talent Level) >= 3 ? "
            "{{cl|sqrt(Talent Level)|100|7|1|15.65|2.23}} : 0",
        )
        self.assertEqual(far["template"], "cl")
        self.assertEqual(far["args"][0], "sqrt(Talent Level)")
        self.assertEqual(close["fragment"].count("{{"), 1)
        self.assertEqual(far["fragment"].count("{{"), 1)
        self.assertNotIn("{{gtl", far["fragment"])
        self.assertNotIn("{{cl", close["fragment"])
        self.assertIn("shadows.lua:553-559,598-602", close["source"])
        self.assertIn("shadows.lua:543-549,598-602", far["source"])
        self.assertIn("Combat.lua:1521", far["source"])

        weak = self.CARRIERS["T_WEAKNESS:4"]
        for label in (
            "Talent Level of Gloom",
            "Talent Level of Weakness",
            "Talent Level of Mindrot",
            "Talent Level of Sanctuary",
        ):
            self.assertIn(label, weak["fragment"])
        self.assertNotIn("Raw Talent Level", weak["fragment"])
        self.assertEqual(weak["args"][-1], "0.7")
        self.assertEqual(len(weak["args"]), 6)
        self.assertEqual(weak["template"], "cs")

        boulder = self.CARRIERS["T_BOULDER_ROCK:5"]
        self.assertEqual(
            boulder["fragment"],
            "{{cs|Strength * (2 * Raw Talent Level)|12|0|262|500}}",
        )
        self.assertEqual(boulder["args"][0], "Strength * (2 * Raw Talent Level)")
        self.assertNotIn("Str *", boulder["fragment"])
        self.assertIn("deeprock.lua:89,92", boulder["source"])
        self.assertIn("npcs.lua:1167,1181", boulder["source"])

        detect = self.CARRIERS["T_TRAP_MASTERY:3"]
        disarm = self.CARRIERS["T_TRAP_MASTERY:4"]
        stealth = self.CARRIERS["T_TRAP_MASTERY:6"]
        self.assertEqual(detect["args"][0], "Talent Level * Cunning")
        self.assertEqual(disarm["args"], detect["args"])
        self.assertTrue(disarm["fragment"].startswith("1.25 * max(1, "))
        self.assertEqual(stealth["template"], "trap")
        self.assertEqual(stealth["args"], ["25", "100", "Cun"])
        self.assertEqual(
            stealth["fragment"],
            "min(100, 10 * {{trap|25|100|Cun}}"
            " + min(25, Talent Level of Trap Launcher))",
        )
        self.assertEqual(stealth["fragment"].count("{{"), 1)
        self.assertIn("Talent Level of Trap Launcher", stealth["fragment"])
        self.assertNotIn("{{trap", detect["fragment"])

        for ordinal in range(5):
            slot_id = f"T_PURGING_TRAP:{ordinal}"
            spec = self.CARRIERS[slot_id]
            self.assertEqual(spec["template"], "trap")
            self.assertEqual(spec["args"], ["25", "100", "Wil"])
            self.assertIn("{{trap|25|100|Wil}}", spec["fragment"])
            self.assertIn("traps.lua:102-106,1860,1948-1960", spec["source"])
        self.assertEqual(
            self.CARRIERS["T_PURGING_TRAP:2"]["fragment"],
            self.CARRIERS["T_PURGING_TRAP:3"]["fragment"],
        )
        self.assertEqual(
            self.CARRIERS["T_PURGING_TRAP:0"]["fragment"],
            self.CARRIERS["T_PURGING_TRAP:4"]["fragment"],
        )
        self.assertEqual(
            self.CARRIERS["T_PURGING_TRAP:0"]["fragment"],
            "(25 + {{trap|25|100|Wil}} * 25)",
        )
        self.assertEqual(
            self.CARRIERS["T_PURGING_TRAP:1"]["fragment"],
            "((25 + {{trap|25|100|Wil}} * 25) / 2)",
        )
        self.assertTrue(
            self.CARRIERS["T_PURGING_TRAP:2"]["fragment"].endswith(" / 4)")
        )
        self.assertEqual(
            {spec["template"] for spec in self.CARRIERS.values()},
            {"cs", "gtl", "cl", "trap"},
        )
        self.assertEqual(wiki.TRAP_TEMPLATE, "trap")

    def test_pre_verify_reason_also_resolves_guarded_carriers(self):
        for slot_id, expected in self.CARRIERS.items():
            if expected["reason"] == "unverified_x":
                continue
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, "no_transform_fit")
                )
                self.assertEqual(rendered["status"], "ok")
                self.assertEqual(rendered["fragment"], expected["fragment"])
                self.assertEqual(rendered["source"], expected["source"])

    def test_foreign_reason_fails_closed_for_every_carrier(self):
        for slot_id in self.CARRIERS:
            talent_id = slot_id.split(":", 1)[0]
            for reason in (
                "conditional_value",
                "assumed_static",
                "unsupported",
                "ok",
            ):
                with self.subTest(slot=slot_id, reason=reason):
                    rendered = wiki.render_slot(
                        talent_id, self._slot(slot_id, reason)
                    )
                    self.assertEqual(rendered["status"], "no_annotation")
                    self.assertEqual(rendered["reason"], reason)
                    self.assertIsNone(rendered.get("fragment"))
                    self.assertIsNone(rendered.get("source"))

    def test_exact_slot_id_is_required_for_every_carrier(self):
        for slot_id, expected in self.CARRIERS.items():
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id,
                    self._slot(talent_id + ":99", expected["reason"]),
                )
                self.assertNotEqual(rendered["status"], "ok")
                self.assertNotEqual(
                    rendered.get("fragment"), expected["fragment"]
                )
                self.assertIsNone(rendered.get("source"))

    def test_existing_ok_slots_are_not_overridden(self):
        for slot_id in self.CARRIERS:
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, "ok")
                )
                self.assertEqual(rendered["status"], "no_annotation")
                self.assertEqual(rendered["reason"], "ok")
                self.assertIsNone(rendered.get("fragment"))
                self.assertIsNone(rendered.get("source"))

    def test_correlated_slots_are_not_overridden(self):
        for slot_id, expected in self.CARRIERS.items():
            talent_id = slot_id.split(":", 1)[0]
            slot = {
                "slot_id": slot_id,
                "kind": "numeric",
                "status": "correlated",
                "call": {"fn": "getTalentLevel", "kind": "observation"},
                "arg_values": {"effective-1": 1.0, "effective-5": 5.0},
                "transform": [],
            }
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(talent_id, slot)
                self.assertNotEqual(
                    rendered.get("fragment"), expected["fragment"]
                )
                self.assertNotEqual(
                    rendered.get("source"), expected["source"]
                )

    def test_export_pages_substitute_fragment_and_keep_notes_out_of_desc(self):
        for slot_id, expected in self.CARRIERS.items():
            talent_id = slot_id.split(":", 1)[0]
            directive, token, record_text, suffix = self.FORMAT_CASES[slot_id]
            with self.subTest(slot=slot_id):
                row = self._row(
                    talent_id,
                    slot_id,
                    directive,
                    token,
                    record_text,
                    expected["reason"],
                    value=1.0,
                )
                payload = export.build_export([row], [talent_id])
                talent = payload["talents"][talent_id]
                self.assertEqual(talent["layout"], "verified")
                self.assertEqual(talent["placeholders"], 1)
                self.assertEqual(
                    talent["description"],
                    f"Value is #slot{{{slot_id}}}{suffix}.",
                )
                self.assertEqual(
                    pagegen.render_description(talent, payload["slots"]),
                    f"Value is {expected['fragment']}{suffix}.",
                )
                page = pagegen.assemble_page(talent, payload["slots"])
                self.assertEqual(
                    page["desc"],
                    f"Value is {expected['fragment']}{suffix}.",
                )
                if expected.get("notes"):
                    self.assertEqual(len(page["notes"]), 1)
                    self.assertIn("12/60", page["notes"][0]["text"])
                    self.assertNotIn(
                        page["notes"][0]["text"], page["desc"]
                    )
                else:
                    self.assertEqual(page["notes"], [])

    def test_prior_trap_and_dark_carriers_are_unchanged(self):
        self.assertEqual(
            len(wiki.SOURCE_REVIEWED_COHORT_V5_CARRIERS), 21
        )
        self.assertEqual(
            len(wiki.SOURCE_REVIEWED_COHORT_V5_SPECIAL_CARRIERS), 13
        )
        trap = wiki.render_slot(
            "T_DISARMING_TRAP",
            self._slot("T_DISARMING_TRAP:0", "expression_unverified"),
        )
        self.assertEqual(trap["status"], "ok")
        self.assertEqual(trap["fragment"], "(10 + {{trap|25|100|Cun}} * 30)")
        dark = wiki.render_slot(
            "T_DARK_VISION",
            self._slot("T_DARK_VISION:2", "no_source_candidate"),
        )
        self.assertEqual(dark["status"], "ok")
        self.assertEqual(
            dark["fragment"],
            self.CARRIERS["T_CREEPING_DARKNESS:3"]["fragment"],
        )
        priming = wiki.render_slot(
            "T_TRAP_PRIMING",
            self._slot("T_TRAP_PRIMING:3", "expression_unverified"),
        )
        self.assertEqual(priming["status"], "ok")
        self.assertEqual(
            priming["fragment"],
            "min(100, {{trap|12|60|Cun}} * 10"
            " + min(25, Talent Level of Trap Launcher))",
        )


class Phase9CohortV5VariableTextTests(unittest.TestCase):
    """P9-6: the 18 cohort v5 state/equipment variable-text rows."""

    VARIABLES = {
        "T_STRAFE:1": {
            "reasons": ("equipment_state", "assumed_static"),
            "raw_reason": "assumed_static",
            "text": "a lower reload count set by your steamguns and ammo capacity",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                "gunslinging.lua:28-35,83-89"
            ),
            "kind": "equipment_state",
            "dependencies": (
                "getReload(self, t, turns)",
                "combatTalentLimit(t, 8, 1.5, 5)",
                "cap = ammo.combat.capacity or 20",
                "turns = 1",
            ),
            "description": (
                "When Strafe ends you may instantly reload between "
                "#slot{T_STRAFE:1} and 2 ammo."
            ),
        },
        "T_STRAFE:2": {
            "reasons": ("equipment_state", "assumed_static"),
            "raw_reason": "assumed_static",
            "text": "an upper reload count set by your steamguns and the capacity of your",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                "gunslinging.lua:28-35,83-89"
            ),
            "kind": "equipment_state",
            "dependencies": (
                "getReload(self, t, turns)",
                "turns = getNb(t) + 1",
                "combatTalentLimit(t, 8, 1.5, 3.6)",
            ),
            "description": (
                "When Strafe ends you may instantly reload between 0 and "
                "#slot{T_STRAFE:2} ammo."
            ),
        },
        "T_THERMAL_BALANCE:0": {
            "reasons": ("expression_unverified", "no_transform_fit"),
            "raw_reason": "no_transform_fit",
            "text": "current-Psi-dependent",
            "source": (
                "game/modules/tome/data/talents/psionic/"
                "thermal-mastery.lua:163,169-171,184-192"
            ),
            "kind": "state_dependent",
            "dependencies": (
                "damDesc(FIRE, dam * getPsi() / getMaxPsi() * 2)",
                "combatTalentMindDamage(t, 50, 150)",
            ),
            "description": (
                "You blast your foes with #slot{T_THERMAL_BALANCE:0} Fire "
                "damage based on your current Psi."
            ),
        },
        "T_THERMAL_BALANCE:1": {
            "reasons": ("expression_unverified", "no_transform_fit"),
            "raw_reason": "no_transform_fit",
            "text": "current-Psi-dependent",
            "source": (
                "game/modules/tome/data/talents/psionic/"
                "thermal-mastery.lua:163,169-171,184-192"
            ),
            "kind": "state_dependent",
            "dependencies": (
                "damDesc(COLD, dam * (getMaxPsi() - getPsi()) / getMaxPsi())",
                "combatTalentMindDamage(t, 50, 150)",
            ),
            "description": (
                "You blast your foes with #slot{T_THERMAL_BALANCE:1} Cold "
                "damage based on your max Psi minus your current Psi."
            ),
        },
        "T_CALL_OF_THE_OOZE:0": {
            "reasons": ("ambiguous_call",),
            "raw_reason": "ambiguous_call",
            "text": "a number of oozes set by Mitosis and the summon cap",
            "source": (
                "game/modules/tome/data/talents/gifts/ooze.lua:36,181,187,245"
            ),
            "kind": "state_dependent",
            "dependencies": (
                'callTalent(T_MITOSIS, "getMax")',
                "combatTalentScale(t, 0.5, 2.5)",
                "checkMaxSummon(self, true)",
            ),
            "description": (
                "If you have less than the maximum number of oozes allowed by "
                "the Mitosis talent, up to #slot{T_CALL_OF_THE_OOZE:0} will "
                "be created."
            ),
        },
        "T_CALL_OF_THE_OOZE:1": {
            "reasons": ("expression_unverified", "no_transform_fit"),
            "raw_reason": "no_transform_fit",
            "text": "an amount set by your Mitosis level and maximum",
            "source": (
                "game/modules/tome/data/talents/gifts/ooze.lua:"
                "33-35,182-183,245"
            ),
            "kind": "state_dependent",
            "dependencies": (
                'callTalent(T_MITOSIS, "getMaxHP")',
                "combatTalentLimit(t, 1, 0.46, 0.7)",
                "combatTalentMindDamage(t, 30, 250)",
            ),
            "description": (
                "up to 1 will be created with #slot{T_CALL_OF_THE_OOZE:1} "
                "life (50% of the maximum life allowed by Mitosis)."
            ),
        },
        "T_SUPERNOVA:3": {
            "reasons": ("unverified_x",),
            "raw_reason": None,
            "text": "a negative-energy-dependent number of",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/celestial/"
                "cosmic.lua:175,194-198"
            ),
            "kind": "state_dependent",
            "dependencies": (
                "floor(combatScale(getTalentLevel(t) * getNegative(), "
                "2, 0, 8, 1000))",
            ),
            "description": (
                "This deals 0.00 darkness damage and pins targets hit for "
                "#slot{T_SUPERNOVA:3} turns."
            ),
        },
        "T_WILLFUL_STRIKE:3": {
            "reasons": ("state_dependent", "assumed_static"),
            "raw_reason": "assumed_static",
            "text": "your live critical damage bonus ",
            "source": (
                "game/modules/tome/data/talents/cursed/force-of-will.lua:143"
            ),
            "kind": "state_dependent",
            "dependencies": ("self.combat_critical_power or 0",),
            "description": (
                "increases all critical damage by 7% (currently: "
                "#slot{T_WILLFUL_STRIKE:3}%)."
            ),
        },
        "T_BLAST:4": {
            "reasons": ("state_dependent", "assumed_static"),
            "raw_reason": "assumed_static",
            "text": "your live critical damage bonus ",
            "source": (
                "game/modules/tome/data/talents/cursed/force-of-will.lua:314"
            ),
            "kind": "state_dependent",
            "dependencies": ("self.combat_critical_power or 0",),
            "description": (
                "increases all critical damage by 7% (currently: "
                "#slot{T_BLAST:4}%)."
            ),
        },
        "T_GESTURE_OF_PAIN:3": {
            "reasons": ("equipment_state", "assumed_static"),
            "raw_reason": "assumed_static",
            "text": "a mindstar-dependent amount of",
            "source": (
                "game/modules/tome/data/talents/cursed/"
                "gestures.lua:78-89,199,206"
            ),
            "kind": "equipment_state",
            "dependencies": (
                "getBonusDamage",
                "(weapon.combat.dam or 1) * 2",
                "MAINHAND/OFFHAND",
            ),
            "description": (
                "Mindstars bonuses from damage and physical criticals: "
                "(+#slot{T_GESTURE_OF_PAIN:3} damage, +0 critical chance)"
            ),
        },
        "T_GESTURE_OF_PAIN:4": {
            "reasons": ("equipment_state", "assumed_static"),
            "raw_reason": "assumed_static",
            "text": "a mindstar-dependent amount of",
            "source": (
                "game/modules/tome/data/talents/cursed/"
                "gestures.lua:90-102,200,206"
            ),
            "kind": "equipment_state",
            "dependencies": (
                "getBonusCritical",
                "(weapon.combat.physcrit or 1)",
                "without the * 2 factor",
            ),
            "description": (
                "Mindstars bonuses from damage and physical criticals: "
                "(+0 damage, +#slot{T_GESTURE_OF_PAIN:4} critical chance)"
            ),
        },
        "T_TRICK_SHOT:3": {
            "reasons": ("ambiguous_call",),
            "raw_reason": "ambiguous_call",
            "text": "a value set by your equipped steamguns ",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                "gunslinging.lua:187,247-249,254; "
                "game/modules/tome/class/interface/Combat.lua:1391"
            ),
            "kind": "equipment_state",
            "dependencies": (
                "accy * (1 - combatTalentLimit(t, 1, 0.56, 0.85))",
                "combatAttackRanged(main, ammo)",
            ),
            "description": (
                "Your shot deals 110% weapon damage on its first strike, but "
                "loses 28% damage and #slot{T_TRICK_SHOT:3}(35%) accuracy "
                "with each bounce."
            ),
        },
        "T_INCINERATING_BLOWS:1": {
            "reasons": ("state_dependent", "assumed_static"),
            "raw_reason": "assumed_static",
            "text": "form-dependent ",
            "source": (
                "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/"
                "talents/corruptions/torture.lua:44-52,70,91,97; "
                "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/"
                "talents/corruptions/wrath.lua:180,204; "
                "game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/"
                "talents/corruptions/heart-of-fire.lua:41,57"
            ),
            "kind": "state_dependent",
            "dependencies": (
                "25 + 10 * is_destroyer",
                "raging_flame_mult",
                "25 otherwise",
            ),
            "description": (
                "every time you attack, there is a "
                "#slot{T_INCINERATING_BLOWS:1}% chance of releasing a burst "
                "of powerful fire."
            ),
        },
        "T_KINETIC_LEECH:3": {
            "reasons": ("expression_unverified", "no_transform_fit"),
            "raw_reason": "no_transform_fit",
            "text": "current-Psi-dependent",
            "source": (
                "game/modules/tome/data/talents/psionic/"
                "voracity.lua:42-45,77-83"
            ),
            "kind": "state_dependent",
            "dependencies": (
                "combatTalentMindDamage(t, 5, 45) * max(0.5, 1.5 - "
                "currentPsi/maxPsi)",
            ),
            "description": (
                "draining #slot{T_KINETIC_LEECH:3} (max 26.4) stamina from "
                "each."
            ),
        },
        "T_KINETIC_LEECH:5": {
            "reasons": ("expression_unverified", "no_transform_fit"),
            "raw_reason": "no_transform_fit",
            "text": "current-Psi-dependent",
            "source": (
                "game/modules/tome/data/talents/psionic/"
                "voracity.lua:38-41,79-83"
            ),
            "kind": "state_dependent",
            "dependencies": (
                "combatTalentScale(t, 10, 20) * max(0.5, 1.5 - "
                "currentPsi/maxPsi)",
            ),
            "description": (
                "You replenish #slot{T_KINETIC_LEECH:5} (max 20) Psi from "
                "the first target."
            ),
        },
        "T_SKIRMISHER_THROAT_SMASHER:2": {
            "reasons": ("equipment_state", "assumed_static"),
            "raw_reason": "assumed_static",
            "text": "your equipped launcher's reach",
            "source": (
                "game/modules/tome/data/talents/cunning/called-shots.lua:"
                "136,178-183; game/modules/tome/class/interface/"
                "Archery.lua:42-52"
            ),
            "kind": "equipment_state",
            "dependencies": (
                "getTalentRange(t) = archery_range(self)",
                "baseline 10",
            ),
            "description": (
                "while at your maximum range of "
                "#slot{T_SKIRMISHER_THROAT_SMASHER:2} it is 250%."
            ),
        },
        "T_SKIRMISHER_THROAT_SMASHER:3": {
            "reasons": ("unverified_x",),
            "raw_reason": None,
            "text": "a bonus based on your equipped launcher's range ",
            "source": (
                "game/modules/tome/data/talents/cunning/"
                "called-shots.lua:136-140,178-183"
            ),
            "kind": "equipment_state",
            "dependencies": (
                "100 * combatScale(archery_range(self), -0.5, 1, 2.5, 10, "
                "0.25)",
                "baseline 250",
            ),
            "description": (
                "while at your maximum range of 10 it is "
                "#slot{T_SKIRMISHER_THROAT_SMASHER:3}%."
            ),
        },
        "T_PLASMA_BOLT:1": {
            "reasons": ("state_dependent", "assumed_static"),
            "raw_reason": "assumed_static",
            "text": "current-energy-dependent",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/celestial/"
                "energies.lua:170,172-192,217"
            ),
            "kind": "state_dependent",
            "dependencies": (
                "damDesc(DARKNESS, combatTalentSpellDamage(t, 50, 270) "
                "* negpart)",
                "negpart = getNegPart(self, t)",
                "base_cost = raw_cost * (100 + combatFatigue()) / 100",
                "blend * blend",
                "tmp2 = 1 / (1 + pos * getMaxNegative() / neg / "
                "getMaxPositive())",
            ),
            "description": (
                "dealing 145.95 light and #slot{T_PLASMA_BOLT:1} darkness "
                "damage in a radius of 1."
            ),
        },
    }

    @staticmethod
    def _slot(slot_id, reason, status="sampled", correlated=False):
        if correlated:
            return {
                "slot_id": slot_id,
                "kind": "numeric",
                "status": "correlated",
                "reason_code": None,
                "reason_detail": None,
                "call": {
                    "fn": "combatScale",
                    "kind": "primitive",
                    "ordinal": 3,
                },
                "call_args_stable": True,
                "transform": ["identity"],
                "arg_values": {},
            }
        return {
            "slot_id": slot_id,
            "kind": "numeric",
            "status": status,
            "reason_code": reason,
            "transform": [],
            "call": None,
            "arg_values": {},
        }

    @staticmethod
    def _row(talent_id, slot_id, reason, value=0.0):
        slot = {
            "slot_id": slot_id,
            "kind": "numeric",
            "status": "sampled",
            "reason_code": reason,
            "format_ordinal": 1,
            "arg_index": 1,
            "arg_values": {"baseline": value},
            "call": None,
            "transform": [],
        }
        return {
            "talent_id": talent_id,
            "name": talent_id,
            "formats": {
                "baseline": [
                    {
                        "ordinal": 1,
                        "format": "Value is %d.",
                        "args": [value],
                        "spans": [{"token": "0"}],
                    }
                ]
            },
            "texts": {"baseline": {"record": "Value is 0."}},
            "slots": [slot],
        }

    @staticmethod
    def _is_correlated(slot_id):
        return slot_id in (
            "T_SUPERNOVA:3",
            "T_SKIRMISHER_THROAT_SMASHER:3",
        )

    def test_map_accounts_for_the_18_variable_rows(self):
        self.assertEqual(len(wiki.SOURCE_REVIEWED_VARIABLE), 82)
        for slot_id in self.VARIABLES:
            self.assertIn(slot_id, wiki.SOURCE_REVIEWED_VARIABLE)
        for slot_id in (
            "T_STRAFE:1",
            "T_STRAFE:2",
            "T_WILLFUL_STRIKE:3",
            "T_BLAST:4",
            "T_GESTURE_OF_PAIN:3",
            "T_GESTURE_OF_PAIN:4",
            "T_INCINERATING_BLOWS:1",
            "T_SKIRMISHER_THROAT_SMASHER:2",
            "T_PLASMA_BOLT:1",
        ):
            self.assertEqual(
                wiki.SOURCE_PROVEN_STATIC[slot_id]["reason"],
                self.VARIABLES[slot_id]["reasons"][0],
            )

    def test_each_row_emits_text_note_and_source(self):
        for slot_id, expected in self.VARIABLES.items():
            talent_id = slot_id.split(":", 1)[0]
            for reason in expected["reasons"]:
                with self.subTest(slot=slot_id, reason=reason):
                    if expected["raw_reason"] is None:
                        slot = self._slot(
                            slot_id, None, correlated=True
                        )
                    else:
                        slot = self._slot(slot_id, reason)
                    rendered = wiki.render_slot(talent_id, slot)
                    self.assertEqual(rendered["status"], "variable")
                    self.assertEqual(
                        rendered["variable"],
                        {"text": expected["text"], "source": expected["source"]},
                    )
                    self.assertEqual(rendered["source"], expected["source"])
                    self.assertIsNone(rendered["fragment"])
                    self.assertIsNone(rendered["literal"])
                    self.assertIsNone(rendered["template"])
                    self.assertIsNone(rendered["reason"])
                    self.assertEqual(len(rendered["notes"]), 1)
                    note = rendered["notes"][0]
                    self.assertEqual(note["kind"], expected["kind"])
                    self.assertEqual(note["source"], "source_reviewed")
                    self.assertEqual(note["source_ref"], expected["source"])
                    self.assertIn(expected["source"], note["text"])
                    for dependency in expected["dependencies"]:
                        self.assertIn(dependency, note["text"])

    def test_plain_text_constraints_and_note_separation(self):
        for slot_id, expected in self.VARIABLES.items():
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                text = expected["text"]
                for bad in ("{{", "}}", "<x>", "#slot"):
                    self.assertNotIn(bad, text)
                    self.assertNotIn(bad, expected["source"])
                if self._is_correlated(slot_id):
                    rendered = wiki.render_slot(
                        talent_id, self._slot(slot_id, None, correlated=True)
                    )
                else:
                    rendered = wiki.render_slot(
                        talent_id, self._slot(slot_id, expected["raw_reason"])
                    )
                page_text = pagegen.render_description(
                    {
                        "talent_id": talent_id,
                        "description": expected["description"],
                    },
                    {slot_id: rendered},
                )
                self.assertEqual(
                    page_text,
                    expected["description"].replace(
                        f"#slot{{{slot_id}}}", text
                    ),
                )
                note = rendered["notes"][0]["text"]
                self.assertNotIn(note, page_text)
                self.assertNotIn(expected["source"], page_text)
                self.assertNotIn("#slot", page_text)

    def test_variable_wording_reads_cleanly_in_sentence(self):
        for slot_id, expected in self.VARIABLES.items():
            with self.subTest(slot=slot_id):
                text = expected["text"]
                for awkward in (
                    "steamgun- and ammo-capacity-dependent",
                    "max-Psi-minus-current-Psi-dependent",
                    "Mitosis- and summon-cap-dependent",
                    "Mitosis-level- and max-life-dependent",
                    "character-dependent",
                    "weapon-accuracy-dependent",
                    "state-dependent",
                    "launcher-range-dependent",
                    "maximum range of your equipped launcher's range",
                ):
                    self.assertNotIn(awkward, text)
                if self._is_correlated(slot_id):
                    rendered = wiki.render_slot(
                        slot_id.split(":", 1)[0],
                        self._slot(slot_id, None, correlated=True),
                    )
                else:
                    rendered = wiki.render_slot(
                        slot_id.split(":", 1)[0],
                        self._slot(slot_id, expected["raw_reason"]),
                    )
                page_text = pagegen.render_description(
                    {
                        "talent_id": slot_id.split(":", 1)[0],
                        "description": expected["description"],
                    },
                    {slot_id: rendered},
                )
                self.assertNotIn("dependent%", page_text)
                self.assertNotIn("dependent(", page_text)
                self.assertNotIn("range of your equipped launcher's range", page_text)
                self.assertNotIn("range range", page_text)
                if slot_id in (
                    "T_WILLFUL_STRIKE:3",
                    "T_BLAST:4",
                    "T_TRICK_SHOT:3",
                    "T_INCINERATING_BLOWS:1",
                    "T_SKIRMISHER_THROAT_SMASHER:3",
                ):
                    self.assertTrue(text.endswith(" "))

    def test_correlated_rows_require_combat_scale_primitive(self):
        for slot_id in (
            "T_SUPERNOVA:3",
            "T_SKIRMISHER_THROAT_SMASHER:3",
        ):
            talent_id = slot_id.split(":", 1)[0]
            slot = self._slot(slot_id, None, correlated=True)
            rendered = wiki.render_slot(talent_id, slot)
            self.assertEqual(rendered["status"], "variable")
            self.assertEqual(
                rendered["variable"]["text"],
                self.VARIABLES[slot_id]["text"],
            )
            for call in (
                {"fn": "combatLimit", "kind": "primitive", "ordinal": 3},
                {"fn": "combatScale", "kind": "observation", "ordinal": 3},
            ):
                with self.subTest(slot=slot_id, call=call):
                    bad = self._slot(slot_id, None, correlated=True)
                    bad["call"] = call
                    rendered = wiki.render_slot(talent_id, bad)
                    self.assertNotEqual(rendered["status"], "variable")
                    self.assertNotIn("variable", rendered)
            altered = self._slot(
                slot_id.rsplit(":", 1)[0] + ":99", None, correlated=True
            )
            rendered = wiki.render_slot(talent_id, altered)
            self.assertNotEqual(rendered["status"], "variable")
            self.assertNotIn("variable", rendered)

    def test_each_row_fails_closed_for_foreign_reasons(self):
        for slot_id, expected in self.VARIABLES.items():
            talent_id = slot_id.split(":", 1)[0]
            if expected["raw_reason"] is None:
                continue
            for reason in ("conditional_value", "ok", "unrelated_reason"):
                with self.subTest(slot=slot_id, reason=reason):
                    rendered = wiki.render_slot(
                        talent_id, self._slot(slot_id, reason)
                    )
                    self.assertEqual(rendered["status"], "no_annotation")
                    self.assertEqual(rendered["reason"], reason)
                    self.assertNotIn("variable", rendered)
                    self.assertIsNone(rendered.get("fragment"))
                    self.assertIsNone(rendered.get("literal"))
            altered = slot_id.rsplit(":", 1)[0] + ":99"
            with self.subTest(slot=slot_id, altered=altered):
                rendered = wiki.render_slot(
                    talent_id, self._slot(altered, expected["reasons"][0])
                )
                self.assertEqual(rendered["status"], "no_annotation")
                self.assertNotIn("variable", rendered)

    def test_existing_ok_slots_are_not_overridden(self):
        for slot_id in self.VARIABLES:
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, "ok")
                )
                self.assertEqual(rendered["status"], "no_annotation")
                self.assertEqual(rendered["reason"], "ok")
                self.assertNotIn("variable", rendered)

    def test_notes_stay_out_of_desc_through_export_and_pagegen(self):
        for slot_id, expected in self.VARIABLES.items():
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                if expected["raw_reason"] is None:
                    row = self._row(talent_id, slot_id, None)
                    row["slots"][0].update(
                        {
                            "status": "correlated",
                            "reason_code": None,
                            "reason_detail": None,
                            "call": {
                                "fn": "combatScale",
                                "kind": "primitive",
                                "ordinal": 3,
                            },
                            "call_args_stable": True,
                            "transform": ["identity"],
                        }
                    )
                else:
                    row = self._row(
                        talent_id, slot_id, expected["raw_reason"]
                    )
                payload = export.build_export([row], [talent_id])
                talent = payload["talents"][talent_id]
                self.assertEqual(
                    talent["description"], f"Value is #slot{{{slot_id}}}."
                )
                rendered_slot = payload["slots"][slot_id]
                self.assertEqual(rendered_slot["status"], "variable")
                self.assertEqual(len(rendered_slot["notes"]), 1)
                page = pagegen.assemble_page(talent, payload["slots"])
                self.assertEqual(
                    page["desc"], f"Value is {expected['text']}."
                )
                self.assertEqual(page["notes"], rendered_slot["notes"])
                note = rendered_slot["notes"][0]["text"]
                self.assertNotIn(note, page["desc"])
                self.assertNotIn(expected["source"], page["desc"])

    def test_existing_variable_rows_are_unchanged(self):
        for slot_id, reason, text in (
            (
                "T_LIFE_SUPPORT:0",
                "equipment_state",
                "inscription-dependent",
            ),
            (
                "T_DEFLECTION:3",
                "state_dependent",
                "character-dependent",
            ),
            (
                "T_SKULLCRACKER:0",
                "unsupported",
                "a headgear-dependent amount of",
            ),
            (
                "T_BLACK_HOLE:5",
                "state_dependent",
                "entropy-dependent",
            ),
        ):
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    slot_id.split(":", 1)[0], self._slot(slot_id, reason)
                )
                self.assertEqual(rendered["status"], "variable")
                self.assertEqual(rendered["variable"]["text"], text)


class Phase9CohortV5VariableTextIITests(unittest.TestCase):
    """P9-7: the 18 cohort v5 state/equipment variable-text rows II."""

    VARIABLES = {
        "T_PLASMA_BOLT:3": {
            "reasons": ("state_dependent", "assumed_static"),
            "raw_reason": "assumed_static",
            "text": "a current-energy-dependent value",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/celestial/"
                "energies.lua:171-192,215,217"
            ),
            "kind": "state_dependent",
            "dependencies": (
                "100 * min(combatTalentSpellDamage(t, 0.15, 0.95), 0.5) * negpart",
                "getNegPart(self, t)",
            ),
            "description": (
                "Their movement is reduced by #slot{T_PLASMA_BOLT:3}% and "
                "attacking, casting and mind attacks by 24%."
            ),
        },
        "T_SOLIPSISM:5": {
            "reasons": ("ambiguous_call",),
            "raw_reason": "ambiguous_call",
            "text": "a learned-talent-based value",
            "source": "game/modules/tome/data/talents/psionic/solipsism.lua:44,58,63",
            "kind": "state_dependent",
            "dependencies": (
                "(self.solipsism_threshold or 0) * 100",
                "accumulates from learning Solipsism, Balance, and other talents",
            ),
            "description": (
                "The first talent point also increases your solipsism "
                "threshold by 20% (currently #slot{T_SOLIPSISM:5}%), reducing "
                "your global speed by 1% for each percentage your current "
                "Psi falls below this threshold."
            ),
        },
        "T_CHARGE_LEECH:0": {
            "reasons": ("expression_unverified", "no_transform_fit"),
            "raw_reason": "no_transform_fit",
            "text": "current-Psi-dependent",
            "source": (
                "game/modules/tome/data/talents/psionic/"
                "voracity.lua:168-171,209,212"
            ),
            "kind": "state_dependent",
            "dependencies": (
                "damDesc(LIGHTNING, combatTalentMindDamage(t, 20, 130) * "
                "max(0.5, 1.5 - currentPsi/maxPsi))",
                "current Psi, max Psi, Mindpower",
            ),
            "description": (
                "This deals #slot{T_CHARGE_LEECH:0} (max 121.9) Lightning "
                "damage to all targets around you within radius 3, and has a "
                "48% (max 55%) chance to daze them for 3 turns."
            ),
        },
        "T_CHARGE_LEECH:5": {
            "reasons": ("expression_unverified", "no_transform_fit"),
            "raw_reason": "no_transform_fit",
            "text": "current-Psi-dependent",
            "source": (
                "game/modules/tome/data/talents/psionic/"
                "voracity.lua:164-167,210,212"
            ),
            "kind": "state_dependent",
            "dependencies": (
                "combatTalentScale(t, 10, 20) * max(0.5, 1.5 - "
                "currentPsi/maxPsi)",
                "current Psi and max Psi",
            ),
            "description": (
                "You replenish #slot{T_CHARGE_LEECH:5} (max 27) Psi from the "
                "first target, with each additional target restoring 20% "
                "less than the one before it."
            ),
        },
        "T_THERMAL_LEECH:3": {
            "reasons": ("expression_unverified", "no_transform_fit"),
            "raw_reason": "no_transform_fit",
            "text": "current-Psi-dependent",
            "source": (
                "game/modules/tome/data/talents/psionic/"
                "voracity.lua:108-111,139-143"
            ),
            "kind": "state_dependent",
            "dependencies": (
                "damDesc(COLD, combatTalentMindDamage(t, 20, 130) * "
                "max(0.5, 1.5 - currentPsi/maxPsi))",
                "current Psi, max Psi, Mindpower",
            ),
            "description": (
                "This will freeze all targets within radius 3 for 3 (max 4) "
                "turns, and deal #slot{T_THERMAL_LEECH:3} (max 121.9) Cold "
                "damage."
            ),
        },
        "T_THERMAL_LEECH:5": {
            "reasons": ("expression_unverified", "no_transform_fit"),
            "raw_reason": "no_transform_fit",
            "text": "current-Psi-dependent",
            "source": (
                "game/modules/tome/data/talents/psionic/"
                "voracity.lua:104-107,141-143"
            ),
            "kind": "state_dependent",
            "dependencies": (
                "combatTalentScale(t, 10, 20) * max(0.5, 1.5 - "
                "currentPsi/maxPsi)",
                "current Psi and max Psi",
            ),
            "description": (
                "You replenish #slot{T_THERMAL_LEECH:5} (max 27) Psi from "
                "the first target, with each additional target restoring 20% "
                "less than the one before it."
            ),
        },
        "T_DISRUPTION_SHIELD:2": {
            "reasons": ("state_dependent", "assumed_static"),
            "raw_reason": "assumed_static",
            "text": "a mana- and sustain-dependent value, capped at the",
            "source": (
                "game/modules/tome/data/talents/spells/"
                "arcane.lua:159-167,337-347"
            ),
            "kind": "state_dependent",
            "dependencies": (
                "getMaxDamage = min(max_mana + sum(sustain_mana), "
                "combatTalentLimit(t,1200,400,1000)) * 2",
                "total mana pool and active sustained mana costs",
            ),
            "description": (
                "Whenever mana is used by the shield it stores a remnant of "
                "this energy (up to #slot{T_DISRUPTION_SHIELD:2} max)."
            ),
        },
        "T_DISRUPTION_SHIELD:3": {
            "reasons": ("state_dependent", "assumed_static"),
            "raw_reason": "assumed_static",
            "text": "5 (10 while Aether Avatar is active)",
            "source": (
                "game/modules/tome/data/talents/spells/"
                "arcane.lua:155,337-347"
            ),
            "kind": "state_dependent",
            "dependencies": ("hasEffect(EFF_AETHER_AVATAR) and 10 or 5",),
            "description": (
                "When the shield is deactivated any stored energy is "
                "released in a radius #slot{T_DISRUPTION_SHIELD:3} arcane "
                "storm that lasts 5 turns, dealing 20% of the total stored "
                "damage each turn."
            ),
        },
        "T_DISRUPTION_SHIELD:5": {
            "reasons": ("state_dependent", "assumed_static"),
            "raw_reason": "assumed_static",
            "text": "a live value that decreases as the shield absorbs hits",
            "source": "game/modules/tome/data/talents/spells/arcane.lua:345-347",
            "kind": "state_dependent",
            "dependencies": ("self.disruption_shield_power or 0",),
            "description": (
                "Current shield power: #slot{T_DISRUPTION_SHIELD:5}"
            ),
        },
        "T_DISRUPTION_SHIELD:6": {
            "reasons": ("state_dependent", "assumed_static"),
            "raw_reason": "assumed_static",
            "text": "a live value that dissipates outside of combat",
            "source": "game/modules/tome/data/talents/spells/arcane.lua:346-347",
            "kind": "state_dependent",
            "dependencies": ("self.disruption_shield_storage or 0",),
            "description": (
                "Current stored energy: #slot{T_DISRUPTION_SHIELD:6}"
            ),
        },
        "T_HEAVY_WEAPON_EXPERTISE:0": {
            "reasons": ("expression_unverified", "no_transform_fit"),
            "raw_reason": "no_transform_fit",
            "text": "a Flame Jet-dependent value",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                "heavy-weapons.lua:604,606-611,776,784"
            ),
            "kind": "state_dependent",
            "dependencies": (
                "ftdam = (T_FLAME_JET.getDamage(self, flamethrower) * "
                "(1 + combatTalentLimit(t,100,20,50)/100)) * 100",
                "T_FLAME_JET level and mastery",
            ),
            "description": (
                "Sweep your flamethrower across the ground, dealing "
                "#slot{T_HEAVY_WEAPON_EXPERTISE:0}% steamgun damage as fire "
                "and raising a length 7 wall of fire for 5 turns."
            ),
        },
        "T_HEAVY_WEAPON_EXPERTISE:3": {
            "reasons": ("expression_unverified", "no_transform_fit"),
            "raw_reason": "no_transform_fit",
            "text": "a Stormstrike-dependent value",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                "heavy-weapons.lua:604,614-619,779,785"
            ),
            "kind": "state_dependent",
            "dependencies": (
                "sdam = (T_STORMSTRIKE.getDamage(self, shockstaff) * "
                "(1 + combatTalentLimit(t,100,20,50)/100)) * 100",
                "T_STORMSTRIKE level and mastery",
            ),
            "description": (
                "Slam your staff into the target, creating a radius 3 "
                "shockwave that deals "
                "#slot{T_HEAVY_WEAPON_EXPERTISE:3}% shockstaff damage as "
                "lightning and stuns those within for 4 turns."
            ),
        },
        "T_HEAVY_WEAPON_EXPERTISE:6": {
            "reasons": ("expression_unverified", "no_transform_fit"),
            "raw_reason": "no_transform_fit",
            "text": "a Flechette Burst-dependent value",
            "source": (
                "game/addons/tome-orcs/tome-orcs/data/talents/steam/"
                "heavy-weapons.lua:604,622-627,780,786"
            ),
            "kind": "state_dependent",
            "dependencies": (
                "bdam = (T_FLECHETTE_BURST.getDamage(self, boltgun) * "
                "(1 + combatTalentLimit(t,100,20,50)/100) / 2.5) * 100",
                "T_FLECHETTE_BURST level and mastery",
            ),
            "description": (
                "Fire 4 boltgun shots dealing "
                "#slot{T_HEAVY_WEAPON_EXPERTISE:6}% steamgun damage as acid "
                "and disarming the target for 5 turns."
            ),
        },
        "T_UNSEEN_FORCE:8": {
            "reasons": ("state_dependent", "assumed_static"),
            "raw_reason": "assumed_static",
            "text": "a live critical damage bonus",
            "source": (
                "game/modules/tome/data/talents/cursed/"
                "force-of-will.lua:367"
            ),
            "kind": "state_dependent",
            "dependencies": ("self.combat_critical_power or 0",),
            "description": (
                "In addition, your ability to channel force with this talent "
                "increases all critical damage by 7% (currently: "
                "#slot{T_UNSEEN_FORCE:8}%)."
            ),
        },
        "T_WEAPON_MANIFOLD:1": {
            "reasons": ("expression_unverified", "no_transform_fit"),
            "raw_reason": "no_transform_fit",
            "text": "a Paradox Spellpower-dependent amount of",
            "source": (
                "game/modules/tome/data/talents/chronomancy/"
                "temporal-combat.lua:273,291-292; "
                "game/modules/tome/data/talents/chronomancy/"
                "chronomancer.lua:154-185"
            ),
            "kind": "state_dependent",
            "dependencies": (
                "damDesc(TEMPORAL, 7 + getParadoxSpellpower(self, t, 0.092) "
                "* combatTalentScale(t, 1, 7))",
                "getParadoxSpellpower(self, t, mod, add)",
            ),
            "description": (
                "Fold Fate: Deals #slot{T_WEAPON_MANIFOLD:1} temporal damage "
                "to enemies in a radius of 2."
            ),
        },
        "T_WEAPON_MANIFOLD:5": {
            "reasons": ("expression_unverified", "no_transform_fit"),
            "raw_reason": "no_transform_fit",
            "text": "half of a Paradox Spellpower-dependent amount of",
            "source": (
                "game/modules/tome/data/talents/chronomancy/"
                "temporal-combat.lua:273,291-292; "
                "game/modules/tome/data/talents/chronomancy/"
                "chronomancer.lua:154-185"
            ),
            "kind": "state_dependent",
            "dependencies": (
                "damDesc(PHYSICAL, (7 + getParadoxSpellpower(self, t, 0.092) "
                "* combatTalentScale(t, 1, 7)) / 2)",
                "getParadoxSpellpower(self, t, mod, add)",
            ),
            "description": (
                "Fold Warp: Deals #slot{T_WEAPON_MANIFOLD:5} physical and "
                "#slot{T_WEAPON_MANIFOLD:6} temporal damage to enemies in a "
                "radius of 2."
            ),
        },
        "T_WEAPON_MANIFOLD:6": {
            "reasons": ("expression_unverified", "no_transform_fit"),
            "raw_reason": "no_transform_fit",
            "text": "half of a Paradox Spellpower-dependent amount of",
            "source": (
                "game/modules/tome/data/talents/chronomancy/"
                "temporal-combat.lua:273,291-292; "
                "game/modules/tome/data/talents/chronomancy/"
                "chronomancer.lua:154-185"
            ),
            "kind": "state_dependent",
            "dependencies": (
                "damDesc(TEMPORAL, (7 + getParadoxSpellpower(self, t, 0.092) "
                "* combatTalentScale(t, 1, 7)) / 2)",
                "getParadoxSpellpower(self, t, mod, add)",
            ),
            "description": (
                "Fold Warp: Deals #slot{T_WEAPON_MANIFOLD:5} physical and "
                "#slot{T_WEAPON_MANIFOLD:6} temporal damage to enemies in a "
                "radius of 2."
            ),
        },
        "T_WEAPON_MANIFOLD:9": {
            "reasons": ("expression_unverified", "no_transform_fit"),
            "raw_reason": "no_transform_fit",
            "text": "a Paradox Spellpower-dependent amount of",
            "source": (
                "game/modules/tome/data/talents/chronomancy/"
                "temporal-combat.lua:273,291-292; "
                "game/modules/tome/data/talents/chronomancy/"
                "chronomancer.lua:154-185"
            ),
            "kind": "state_dependent",
            "dependencies": (
                "damDesc(PHYSICAL, 7 + getParadoxSpellpower(self, t, 0.092) "
                "* combatTalentScale(t, 1, 7))",
                "getParadoxSpellpower(self, t, mod, add)",
            ),
            "description": (
                "Fold Gravity: Deals #slot{T_WEAPON_MANIFOLD:9} physical "
                "damage to enemies in a radius of 2."
            ),
        },
    }

    @staticmethod
    def _slot(slot_id, reason):
        return {
            "slot_id": slot_id,
            "kind": "numeric",
            "status": "sampled",
            "reason_code": reason,
            "transform": [],
            "call": None,
            "arg_values": {},
        }

    @staticmethod
    def _row(talent_id, slot_id, reason, value=0.0):
        slot = {
            "slot_id": slot_id,
            "kind": "numeric",
            "status": "sampled",
            "reason_code": reason,
            "format_ordinal": 1,
            "arg_index": 1,
            "arg_values": {"baseline": value},
            "call": None,
            "transform": [],
        }
        return {
            "talent_id": talent_id,
            "name": talent_id,
            "formats": {
                "baseline": [
                    {
                        "ordinal": 1,
                        "format": "Value is %d.",
                        "args": [value],
                        "spans": [{"token": "0"}],
                    }
                ]
            },
            "texts": {"baseline": {"record": "Value is 0."}},
            "slots": [slot],
        }

    def _render_slot_for(self, slot_id, reason=None):
        expected = self.VARIABLES[slot_id]
        if reason is None:
            reason = expected["raw_reason"]
        return wiki.render_slot(slot_id.split(":", 1)[0], self._slot(slot_id, reason))

    def _render_sentence(self, slot_id, expected):
        description = expected["description"]
        slots = {}
        for other_id in self.VARIABLES:
            if f"#slot{{{other_id}}}" in description:
                slots[other_id] = self._render_slot_for(other_id)
        rendered = pagegen.render_description(
            {
                "talent_id": slot_id.split(":", 1)[0],
                "description": description,
            },
            slots,
        )
        return rendered, slots

    def test_map_accounts_for_the_18_variable_rows(self):
        self.assertEqual(len(wiki.SOURCE_REVIEWED_VARIABLE), 82)
        for slot_id in self.VARIABLES:
            self.assertIn(slot_id, wiki.SOURCE_REVIEWED_VARIABLE)
        for slot_id in (
            "T_PLASMA_BOLT:3",
            "T_DISRUPTION_SHIELD:2",
            "T_DISRUPTION_SHIELD:3",
            "T_DISRUPTION_SHIELD:5",
            "T_DISRUPTION_SHIELD:6",
            "T_UNSEEN_FORCE:8",
        ):
            self.assertEqual(
                wiki.SOURCE_PROVEN_STATIC[slot_id]["reason"],
                self.VARIABLES[slot_id]["reasons"][0],
            )

    def test_each_row_emits_text_note_and_source(self):
        for slot_id, expected in self.VARIABLES.items():
            talent_id = slot_id.split(":", 1)[0]
            for reason in expected["reasons"]:
                with self.subTest(slot=slot_id, reason=reason):
                    rendered = wiki.render_slot(
                        talent_id, self._slot(slot_id, reason)
                    )
                    self.assertEqual(rendered["status"], "variable")
                    self.assertEqual(
                        rendered["variable"],
                        {"text": expected["text"], "source": expected["source"]},
                    )
                    self.assertEqual(rendered["source"], expected["source"])
                    self.assertIsNone(rendered["fragment"])
                    self.assertIsNone(rendered["literal"])
                    self.assertIsNone(rendered["template"])
                    self.assertIsNone(rendered["reason"])
                    self.assertEqual(len(rendered["notes"]), 1)
                    note = rendered["notes"][0]
                    self.assertEqual(note["kind"], expected["kind"])
                    self.assertEqual(note["source"], "source_reviewed")
                    self.assertEqual(note["source_ref"], expected["source"])
                    self.assertIn(expected["source"], note["text"])
                    for dependency in expected["dependencies"]:
                        self.assertIn(dependency, note["text"])

    def test_plain_text_constraints_and_note_separation(self):
        for slot_id, expected in self.VARIABLES.items():
            with self.subTest(slot=slot_id):
                text = expected["text"]
                for bad in ("{{", "}}", "<x>", "#slot"):
                    self.assertNotIn(bad, text)
                    self.assertNotIn(bad, expected["source"])
                page_text, _ = self._render_sentence(slot_id, expected)
                self.assertNotIn("#slot", page_text)
                note = wiki.render_slot(
                    slot_id.split(":", 1)[0],
                    self._slot(slot_id, expected["raw_reason"]),
                )["notes"][0]["text"]
                self.assertNotIn(note, page_text)
                self.assertNotIn(expected["source"], page_text)

    def test_variable_wording_reads_cleanly_in_sentence(self):
        expected_phrases = {
            "T_CHARGE_LEECH:0": (
                "deals current-Psi-dependent (max 121.9) Lightning damage"
            ),
            "T_CHARGE_LEECH:5": "replenish current-Psi-dependent (max 27) Psi",
            "T_THERMAL_LEECH:3": (
                "deal current-Psi-dependent (max 121.9) Cold damage"
            ),
            "T_THERMAL_LEECH:5": "replenish current-Psi-dependent (max 27) Psi",
            "T_DISRUPTION_SHIELD:2": (
                "(up to a mana- and sustain-dependent value, capped at the max)."
            ),
            "T_PLASMA_BOLT:3": (
                "reduced by a current-energy-dependent value% and"
            ),
            "T_SOLIPSISM:5": (
                "(currently a learned-talent-based value%), reducing"
            ),
            "T_UNSEEN_FORCE:8": (
                "(currently: a live critical damage bonus%)"
            ),
            "T_HEAVY_WEAPON_EXPERTISE:0": (
                "dealing a Flame Jet-dependent value% steamgun damage"
            ),
            "T_HEAVY_WEAPON_EXPERTISE:3": (
                "deals a Stormstrike-dependent value% shockstaff damage"
            ),
            "T_HEAVY_WEAPON_EXPERTISE:6": (
                "dealing a Flechette Burst-dependent value% steamgun damage"
            ),
        }
        for slot_id, expected in self.VARIABLES.items():
            with self.subTest(slot=slot_id):
                page_text, _ = self._render_sentence(slot_id, expected)
                for awkward in (
                    " %",
                    "  ",
                    "costs max",
                    "amount set by",
                    "state-dependent%",
                    "energy-dependent%",
                    "Psi-dependent%",
                    "Spellpower-dependent%",
                    "talent-dependent%",
                    "level-dependent%",
                    "dependent%",
                    "talent %",
                    "level %",
                    "energy %",
                    "bonus %",
                    "threshold %",
                    "(currently )",
                    " N%",
                    " N",
                    "total N",
                    "of (max",
                    "share N%",
                    "amount of (max",
                    "up to up to",
                    "damage share",
                ):
                    self.assertNotIn(awkward, page_text)
                if slot_id in expected_phrases:
                    self.assertIn(expected_phrases[slot_id], page_text)
                description = expected["description"]
                rendered = description
                for other_id, other in self.VARIABLES.items():
                    rendered = rendered.replace(
                        f"#slot{{{other_id}}}", other["text"]
                    )
                self.assertEqual(page_text, rendered)

    def test_variable_text_rejects_template_markup_x_and_placeholders(self):
        slot_id = "T_PLASMA_BOLT:3"
        base = wiki.render_slot(
            slot_id.split(":", 1)[0],
            self._slot(slot_id, self.VARIABLES[slot_id]["raw_reason"]),
        )
        talent = {
            "talent_id": "T_PLASMA_BOLT",
            "description": "Slow is #slot{T_PLASMA_BOLT:3}%.",
        }
        for bad in ("{{trap|1}}", "}}", "<x>", "#slot{T_OTHER:0}"):
            with self.subTest(bad=bad):
                tampered = dict(base)
                tampered["variable"] = {
                    "text": bad,
                    "source": self.VARIABLES[slot_id]["source"],
                }
                with self.assertRaises(pagegen.PageAssemblyError):
                    pagegen.render_description(talent, {slot_id: tampered})

    def test_each_row_fails_closed_for_foreign_reasons(self):
        for slot_id, expected in self.VARIABLES.items():
            talent_id = slot_id.split(":", 1)[0]
            for reason in ("conditional_value", "ok", "unrelated_reason"):
                with self.subTest(slot=slot_id, reason=reason):
                    rendered = wiki.render_slot(
                        talent_id, self._slot(slot_id, reason)
                    )
                    self.assertEqual(rendered["status"], "no_annotation")
                    self.assertEqual(rendered["reason"], reason)
                    self.assertNotIn("variable", rendered)
                    self.assertIsNone(rendered.get("fragment"))
                    self.assertIsNone(rendered.get("literal"))
            altered = slot_id.rsplit(":", 1)[0] + ":99"
            with self.subTest(slot=slot_id, altered=altered):
                rendered = wiki.render_slot(
                    talent_id, self._slot(altered, expected["reasons"][0])
                )
                self.assertEqual(rendered["status"], "no_annotation")
                self.assertNotIn("variable", rendered)

    def test_existing_ok_slots_are_not_overridden(self):
        for slot_id in self.VARIABLES:
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    talent_id, self._slot(slot_id, "ok")
                )
                self.assertEqual(rendered["status"], "no_annotation")
                self.assertEqual(rendered["reason"], "ok")
                self.assertNotIn("variable", rendered)

    def test_notes_stay_out_of_desc_through_export_and_pagegen(self):
        for slot_id, expected in self.VARIABLES.items():
            talent_id = slot_id.split(":", 1)[0]
            with self.subTest(slot=slot_id):
                row = self._row(talent_id, slot_id, expected["raw_reason"])
                payload = export.build_export([row], [talent_id])
                talent = payload["talents"][talent_id]
                self.assertEqual(
                    talent["description"], f"Value is #slot{{{slot_id}}}."
                )
                rendered_slot = payload["slots"][slot_id]
                self.assertEqual(rendered_slot["status"], "variable")
                self.assertEqual(len(rendered_slot["notes"]), 1)
                page = pagegen.assemble_page(talent, payload["slots"])
                self.assertEqual(
                    page["desc"], f"Value is {expected['text']}."
                )
                self.assertEqual(page["notes"], rendered_slot["notes"])
                note = rendered_slot["notes"][0]["text"]
                self.assertNotIn(note, page["desc"])
                self.assertNotIn(expected["source"], page["desc"])

    def test_existing_variable_rows_are_unchanged(self):
        for slot_id, reason, text in (
            (
                "T_PLASMA_BOLT:1",
                "assumed_static",
                "current-energy-dependent",
            ),
            (
                "T_STRAFE:1",
                "assumed_static",
                "a lower reload count set by your steamguns and ammo capacity",
            ),
            (
                "T_KINETIC_LEECH:5",
                "no_transform_fit",
                "current-Psi-dependent",
            ),
            (
                "T_BLACK_HOLE:5",
                "state_dependent",
                "entropy-dependent",
            ),
        ):
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    slot_id.split(":", 1)[0], self._slot(slot_id, reason)
                )
                self.assertEqual(rendered["status"], "variable")
                self.assertEqual(rendered["variable"]["text"], text)


class Phase9ArtifactExclusionTests(unittest.TestCase):
    """P9-8: exclude cohort v5 artifact slots without guessing values."""

    MUTATED_RECORD = (
        "<p>Reach out with your mutated hand for 100% weapon damage.</p>"
        "<p>100% Mag</p>"
    )
    DEEPROCK_RECORD = "You take on the form of Deeprock."

    def _mutated_row(self, talent_id="T_MUTATED_HAND"):
        inner = "100% Mag"
        return {
            "talent_id": talent_id,
            "name": "Mutated Hand" if talent_id == "T_MUTATED_HAND" else "Other",
            "formats": {
                "baseline": [
                    {
                        "ordinal": 1,
                        "format": "%d%% %s",
                        "args": [100, "Mag"],
                        "args_exact": ["100", False],
                        "spans": [
                            {"arg_index": 1, "token": "100", "unique": True},
                            {"arg_index": 2, "token": "Mag", "unique": False},
                        ],
                    },
                    {
                        "ordinal": 4,
                        "format": (
                            "Reach out with your mutated hand for %d%% "
                            "weapon damage.\n%s"
                        ),
                        "args": [100, inner],
                        "args_exact": ["100", False],
                        "spans": [
                            {"arg_index": 1, "token": "100", "unique": True},
                            {"arg_index": 2, "token": inner, "unique": False},
                        ],
                    },
                ]
            },
            "texts": {"baseline": {"record": self.MUTATED_RECORD}},
            "slots": [
                {
                    "slot_id": f"{talent_id}:0",
                    "kind": "numeric",
                    "status": "sampled",
                    "reason_code": "assumed_static",
                    "format_ordinal": 1,
                    "arg_index": 1,
                    "arg_values": {"baseline": 100},
                    "call": None,
                    "transform": None,
                }
            ],
        }

    def _deeprock_row(self, talent_id="T_DEEPROCK_FORM"):
        return {
            "talent_id": talent_id,
            "name": "Deeprock Form" if talent_id == "T_DEEPROCK_FORM" else "Other",
            "formats": {
                "baseline": [
                    {
                        "ordinal": 1,
                        "format": "You take on the form of Deeprock%s.",
                        "args": [""],
                        "args_exact": [False],
                        "spans": [
                            {
                                "arg_index": 1,
                                "token": "",
                                "unique": False,
                            }
                        ],
                    }
                ]
            },
            "texts": {"baseline": {"record": self.DEEPROCK_RECORD}},
            "slots": [
                {
                    "slot_id": f"{talent_id}:0",
                    "kind": "numeric",
                    "status": "sampled",
                    "reason_code": "conditional_fragment",
                    "format": " (Mountainhewn immunity clause)",
                    "format_ordinal": 0,
                    "arg_index": 1,
                    "arg_values": {"baseline": 0},
                    "call": None,
                    "transform": None,
                }
            ],
        }

    def test_mutated_hand_nested_format_artifact_is_excluded(self):
        row = self._mutated_row()
        payload = export.build_export([row], ["T_MUTATED_HAND"])
        talent = payload["talents"]["T_MUTATED_HAND"]
        self.assertNotIn("T_MUTATED_HAND:0", payload["slots"])
        self.assertEqual(talent["slots"], [])
        self.assertEqual(talent["description"], self.MUTATED_RECORD)
        self.assertNotIn("#slot{", talent["description"])
        self.assertEqual(
            talent["excluded_slots"],
            [
                {
                    "slot_id": "T_MUTATED_HAND:0",
                    "reason": "nested_format_artifact",
                    "detail": (
                        "inner descCombat '%d%% %s' stat line ('100% Mag') "
                        "inside the outer %s; no top-level description span"
                    ),
                    "source": (
                        "game/addons/tome-cults/tome-cults/data/talents/"
                        "demented/tentacles.lua:55-64,70-80; "
                        "game/modules/tome/class/Object.lua:832,854"
                    ),
                }
            ],
        )
        self.assertEqual(
            pagegen.render_description(talent, payload["slots"]),
            self.MUTATED_RECORD,
        )
        # The raw extractor row stays private and unmodified.
        self.assertEqual(row["slots"][0]["slot_id"], "T_MUTATED_HAND:0")
        self.assertEqual(row["slots"][0]["status"], "sampled")
        self.assertEqual(row["slots"][0]["reason_code"], "assumed_static")

    def test_deeprock_form_conditional_fragment_artifact_is_excluded(self):
        row = self._deeprock_row()
        payload = export.build_export([row], ["T_DEEPROCK_FORM"])
        talent = payload["talents"]["T_DEEPROCK_FORM"]
        self.assertNotIn("T_DEEPROCK_FORM:0", payload["slots"])
        self.assertEqual(talent["slots"], [])
        self.assertEqual(talent["description"], self.DEEPROCK_RECORD)
        self.assertNotIn("#slot{", talent["description"])
        self.assertEqual(
            talent["excluded_slots"],
            [
                {
                    "slot_id": "T_DEEPROCK_FORM:0",
                    "reason": "conditional_fragment_artifact",
                    "detail": (
                        "baseline-absent conditional Mountainhewn immunity "
                        "clause inside the outer %s; no top-level description "
                        "span"
                    ),
                    "source": (
                        "game/modules/tome/data/talents/spells/"
                        "deeprock.lua:52-54,60"
                    ),
                }
            ],
        )
        self.assertEqual(
            pagegen.render_description(talent, payload["slots"]),
            self.DEEPROCK_RECORD,
        )
        # The raw extractor row stays private and unmodified.
        self.assertEqual(row["slots"][0]["slot_id"], "T_DEEPROCK_FORM:0")
        self.assertEqual(row["slots"][0]["status"], "sampled")
        self.assertEqual(row["slots"][0]["reason_code"], "conditional_fragment")

    def test_other_slot_on_same_talent_remains_declared_and_fails_closed(self):
        cases = (
            ("T_MUTATED_HAND", self._mutated_row()),
            ("T_DEEPROCK_FORM", self._deeprock_row()),
        )
        for talent_id, row in cases:
            with self.subTest(talent=talent_id):
                row["slots"].append(
                    {
                        "slot_id": f"{talent_id}:1",
                        "kind": "numeric",
                        "status": "sampled",
                        "reason_code": "assumed_static",
                        "format_ordinal": 1,
                        "arg_index": 1,
                        "arg_values": {"baseline": 1},
                        "call": None,
                        "transform": None,
                    }
                )
                payload = export.build_export([row], [talent_id])
                talent = payload["talents"][talent_id]
                self.assertNotIn(f"{talent_id}:0", payload["slots"])
                self.assertEqual(
                    payload["slots"][f"{talent_id}:1"]["status"],
                    "no_annotation",
                )
                self.assertEqual(talent["slots"], [f"{talent_id}:1"])
                self.assertEqual(
                    [item["slot_id"] for item in talent["excluded_slots"]],
                    [f"{talent_id}:0"],
                )
                with self.assertRaises(pagegen.PageAssemblyError) as caught:
                    pagegen.render_description(talent, payload["slots"])
                self.assertEqual(caught.exception.slot_id, f"{talent_id}:1")
                self.assertIn("no placeholder", caught.exception.reason)

    def test_same_shape_on_other_talent_is_not_excluded(self):
        cases = (
            ("mutated", self._mutated_row("T_OTHER")),
            ("deeprock", self._deeprock_row("T_OTHER")),
        )
        for shape, row in cases:
            with self.subTest(shape=shape):
                payload = export.build_export([row], ["T_OTHER"])
                talent = payload["talents"]["T_OTHER"]
                self.assertEqual(
                    payload["slots"]["T_OTHER:0"]["status"], "no_annotation"
                )
                self.assertEqual(talent["slots"], ["T_OTHER:0"])
                self.assertNotIn("excluded_slots", talent)
                with self.assertRaises(pagegen.PageAssemblyError) as caught:
                    pagegen.render_description(talent, payload["slots"])
                self.assertEqual(caught.exception.slot_id, "T_OTHER:0")
                self.assertIn("no placeholder", caught.exception.reason)

    def test_excluded_artifact_placeholder_still_fails_closed(self):
        for talent_id in ("T_MUTATED_HAND", "T_DEEPROCK_FORM"):
            with self.subTest(talent=talent_id):
                talent = {
                    "talent_id": talent_id,
                    "description": f"Value is #slot{{{talent_id}:0}}.",
                }
                with self.assertRaises(pagegen.PageAssemblyError) as caught:
                    pagegen.render_description(talent, {})
                self.assertEqual(caught.exception.slot_id, f"{talent_id}:0")
                self.assertIn("missing slot", caught.exception.reason)

    def test_general_missing_placeholder_failure_is_not_weakened(self):
        for talent_id in ("T_MUTATED_HAND", "T_DEEPROCK_FORM"):
            with self.subTest(talent=talent_id):
                talent = {
                    "talent_id": talent_id,
                    "description": "No placeholder.",
                    "slots": [f"{talent_id}:4"],
                }
                with self.assertRaises(pagegen.PageAssemblyError) as caught:
                    pagegen.render_description(talent, {})
                self.assertEqual(caught.exception.slot_id, f"{talent_id}:4")
                self.assertIn("no placeholder", caught.exception.reason)


class Phase10CohortV6GlyphVariablesTests(unittest.TestCase):
    """P10-2: the four Glyphs conditional damage variable rows."""

    VARIABLES = {
        "T_GLYPHS:3": {
            "text": "a Glyphs of Fury-dependent amount of",
            "source": (
                "game/modules/tome/data/talents/celestial/"
                "glyphs.lua:51-58,339,351,369"
            ),
            "dependencies": (
                "T_GLYPHS_OF_FURY",
                "getGlyphDam",
                "getTriggerDam",
                "combatTalentSpellDamage(t_fury,1,100)",
                "damDesc(self, DamageType.LIGHT, dam)",
                "0",
            ),
            "description": (
                "When triggered it will release a brilliant light, dealing "
                "#slot{T_GLYPHS:3} light damage and healing you for 1."
            ),
            "phrase": (
                "dealing a Glyphs of Fury-dependent amount of light damage"
            ),
        },
        "T_GLYPHS:5": {
            "text": "a Glyphs of Fury-dependent amount of",
            "source": (
                "game/modules/tome/data/talents/celestial/"
                "glyphs.lua:51-58,339,352,369"
            ),
            "dependencies": (
                "T_GLYPHS_OF_FURY",
                "getGlyphDam",
                "getTriggerDam",
                "combatTalentSpellDamage(t_fury,1,100)",
                "damDesc(self, DamageType.DARKNESS, dam)",
                "0",
            ),
            "description": (
                "When triggered it will release a fatiguing darkness, "
                "dealing #slot{T_GLYPHS:5} darkness damage and reducing the "
                "foes damage dealt by 1% for 2 turns."
            ),
            "phrase": (
                "dealing a Glyphs of Fury-dependent amount of darkness damage"
            ),
        },
        "T_GLYPHS:8": {
            "text": "half of a Glyphs of Fury-dependent amount of",
            "source": (
                "game/modules/tome/data/talents/celestial/"
                "glyphs.lua:51-58,339,353,369"
            ),
            "dependencies": (
                "T_GLYPHS_OF_FURY",
                "getGlyphDam",
                "getTriggerDam",
                "combatTalentSpellDamage(t_fury,1,100)",
                "dam/2",
                "damDesc(self, DamageType.LIGHT, dam/2)",
                "0",
            ),
            "description": (
                "When triggered it will release a burst of twilight, dealing "
                "#slot{T_GLYPHS:8} light and #slot{T_GLYPHS:9} darkness "
                "damage and knocking the foe back 1 tiles."
            ),
            "phrase": (
                "dealing half of a Glyphs of Fury-dependent amount of light "
                "and half of a Glyphs of Fury-dependent amount of darkness "
                "damage"
            ),
        },
        "T_GLYPHS:9": {
            "text": "half of a Glyphs of Fury-dependent amount of",
            "source": (
                "game/modules/tome/data/talents/celestial/"
                "glyphs.lua:51-58,339,353,369"
            ),
            "dependencies": (
                "T_GLYPHS_OF_FURY",
                "getGlyphDam",
                "getTriggerDam",
                "combatTalentSpellDamage(t_fury,1,100)",
                "dam/2",
                "damDesc(self, DamageType.DARKNESS, dam/2)",
                "0",
            ),
            "description": (
                "When triggered it will release a burst of twilight, dealing "
                "#slot{T_GLYPHS:8} light and #slot{T_GLYPHS:9} darkness "
                "damage and knocking the foe back 1 tiles."
            ),
            "phrase": (
                "dealing half of a Glyphs of Fury-dependent amount of light "
                "and half of a Glyphs of Fury-dependent amount of darkness "
                "damage"
            ),
        },
    }

    @staticmethod
    def _slot(slot_id, reason_code="assumed_static"):
        return {
            "slot_id": slot_id,
            "kind": "numeric",
            "status": "sampled",
            "reason_code": reason_code,
            "transform": [],
            "call": None,
            "arg_values": {},
        }

    def _render_sentence(self, slot_id):
        expected = self.VARIABLES[slot_id]
        description = expected["description"]
        slots = {}
        for other_id in self.VARIABLES:
            if f"#slot{{{other_id}}}" in description:
                rendered = wiki.render_slot(
                    "T_GLYPHS",
                    self._slot(other_id),
                )
                slots[other_id] = rendered
        talent = {"talent_id": "T_GLYPHS", "description": description}
        page = pagegen.assemble_page(talent, slots)
        return page, slots

    def test_map_accounts_for_the_four_glyph_variable_rows(self):
        for slot_id, expected in self.VARIABLES.items():
            self.assertIn(slot_id, wiki.SOURCE_REVIEWED_VARIABLE)
            self.assertNotIn(slot_id, wiki.SOURCE_PROVEN_STATIC)
            self.assertNotIn(slot_id, wiki.SOURCE_REVIEWED_EXACT_LITERALS)
            self.assertEqual(
                wiki.SOURCE_REVIEWED_VARIABLE[slot_id]["from_reason"],
                "assumed_static",
            )
            self.assertEqual(
                wiki.SOURCE_REVIEWED_VARIABLE[slot_id]["variable"]["text"],
                expected["text"],
            )
            self.assertEqual(
                wiki.SOURCE_REVIEWED_VARIABLE[slot_id]["variable"]["source"],
                expected["source"],
            )

    def test_each_row_emits_variable_text_and_preserved_note(self):
        for slot_id, expected in self.VARIABLES.items():
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    "T_GLYPHS", self._slot(slot_id)
                )
                self.assertEqual(rendered["status"], "variable")
                self.assertEqual(
                    rendered["variable"],
                    {"text": expected["text"], "source": expected["source"]},
                )
                self.assertEqual(rendered["source"], expected["source"])
                self.assertIsNone(rendered["fragment"])
                self.assertIsNone(rendered["literal"])
                self.assertIsNone(rendered["template"])
                self.assertIsNone(rendered["args"])
                self.assertIsNone(rendered["reason"])
                self.assertEqual(len(rendered["notes"]), 1)
                note = rendered["notes"][0]
                self.assertEqual(note["kind"], "state_dependent")
                self.assertEqual(note["source"], "source_reviewed")
                self.assertEqual(note["source_ref"], expected["source"])
                self.assertIn(expected["source"], note["text"])
                for dependency in expected["dependencies"]:
                    self.assertIn(dependency, note["text"])

    def test_each_sentence_reads_cleanly_and_notes_stay_outside_desc(self):
        awkward = (
            "dependent light",
            "dependent darkness",
            "damage damage",
            "light and light",
            "  ",
            "amount of light and damage",
            "N light",
        )
        for slot_id, expected in self.VARIABLES.items():
            with self.subTest(slot=slot_id):
                page, slots = self._render_sentence(slot_id)
                self.assertEqual(
                    [entry["slot_id"] for entry in page["slots"]],
                    list(slots),
                )
                self.assertIn(expected["phrase"], page["desc"])
                self.assertNotIn("#slot", page["desc"])
                self.assertNotIn("{{", page["desc"])
                self.assertNotIn("}}", page["desc"])
                self.assertNotIn("<x>", page["desc"])
                self.assertNotIn("0", page["desc"])
                for fragment in awkward:
                    self.assertNotIn(fragment, page["desc"])
                notes = page["notes"]
                self.assertEqual(len(notes), len(slots))
                for note in notes:
                    self.assertIn("T_GLYPHS_OF_FURY", note["text"])
                    self.assertIn("getTriggerDam", note["text"])
                    self.assertNotIn(note["text"], page["desc"])
                    self.assertNotIn(note["source_ref"], page["desc"])

    def test_each_row_fails_closed_for_foreign_reason(self):
        for slot_id in self.VARIABLES:
            for reason in (
                "conditional_value",
                "expression_unverified",
                "state_dependent",
                "equipment_state",
                "ok",
            ):
                with self.subTest(slot=slot_id, reason=reason):
                    rendered = wiki.render_slot(
                        "T_GLYPHS", self._slot(slot_id, reason)
                    )
                    self.assertEqual(rendered["status"], "no_annotation")
                    self.assertEqual(rendered["reason"], reason)
                    self.assertNotIn("variable", rendered)
                    self.assertIsNone(rendered.get("literal"))
                    self.assertIsNone(rendered.get("source"))
                    self.assertEqual(rendered["notes"], [])

    def test_rows_require_exact_slot_ids(self):
        for slot_id in self.VARIABLES:
            altered = slot_id.rsplit(":", 1)[0] + ":99"
            with self.subTest(slot=slot_id):
                rendered = wiki.render_slot(
                    "T_GLYPHS", self._slot(altered)
                )
                self.assertEqual(rendered["status"], "no_annotation")
                self.assertEqual(rendered["reason"], "assumed_static")
                self.assertNotIn("variable", rendered)
                self.assertIsNone(rendered.get("source"))
                self.assertEqual(rendered["notes"], [])

    def test_template_markup_and_placeholder_tokens_fail_closed(self):
        for slot_id in self.VARIABLES:
            for bad in ("{{cts|1|4}}", "<x>", f"#slot{{{slot_id}}}"):
                with self.subTest(slot=slot_id, text=bad):
                    slot = {
                        "slot_id": slot_id,
                        "status": "variable",
                        "variable": {"text": bad, "source": "x:1"},
                    }
                    talent = {
                        "talent_id": "T_GLYPHS",
                        "description": f"dealing #slot{{{slot_id}}} damage.",
                    }
                    with self.assertRaises(pagegen.PageAssemblyError) as caught:
                        pagegen.render_description(talent, {slot_id: slot})
                    self.assertEqual(caught.exception.slot_id, slot_id)

    def test_prior_rows_and_siblings_are_unchanged(self):
        for slot_id, text in (
            ("T_GLYPHS:0", "10"),
            ("T_GLYPHS:2", "4"),
            ("T_GLYPHS:7", "2"),
        ):
            rendered = wiki.render_slot("T_GLYPHS", self._slot(slot_id))
            self.assertEqual(rendered["status"], "literal", slot_id)
            self.assertEqual(rendered["literal"]["text"], text, slot_id)
            self.assertEqual(rendered["notes"], [], slot_id)
        exact = wiki.render_slot(
            "T_GLYPHS",
            {
                "slot_id": "T_GLYPHS:10",
                "kind": "numeric",
                "status": "correlated",
                "call": {
                    "fn": "getTalentRange",
                    "kind": "observation",
                    "ordinal": 6,
                },
                "transform": ["div10"],
                "arg_values": {},
            },
        )
        self.assertEqual(exact["status"], "literal")
        self.assertEqual(exact["literal"]["text"], "1")
        other = wiki.render_slot(
            "T_STRAFE",
            self._slot("T_STRAFE:1", "assumed_static"),
        )
        self.assertEqual(other["status"], "variable")
        self.assertEqual(
            other["variable"]["text"],
            "a lower reload count set by your steamguns and ammo capacity",
        )


class Phase10CohortV6KnifeVariablesTests(unittest.TestCase):
    """P10-3: the four Throwing Knives runtime variable rows."""

    DESCRIPTION = (
        "Net Damage: #slot{T_THROWING_KNIVES:8} - "
        "#slot{T_THROWING_KNIVES:9}\n"
        "Accuracy: #slot{T_THROWING_KNIVES:10} (knife)\n"
        "Crit Chance: #slot{T_THROWING_KNIVES:13}%"
    )
    RENDERED = (
        "Net Damage: a live character-dependent minimum - "
        "a live character-dependent maximum\n"
        "Accuracy: a live character-dependent accuracy (knife)\n"
        "Crit Chance: a live character-dependent crit chance%"
    )

    VARIABLES = {
        "T_THROWING_KNIVES:8": {
            "text": "a live character-dependent minimum",
            "source": (
                "game/modules/tome/data/talents/techniques/"
                "throwing-knives.lua:24-63,136,170-176; "
                "game/modules/tome/class/interface/Combat.lua:"
                "1467-1471,1648-1704"
            ),
            "reasons": ("unsupported", "no wiki template for rescaleDamage"),
            "call": {"fn": "rescaleDamage", "kind": "primitive", "ordinal": 19},
            "dependencies": (
                "combatDamage(knives)",
                "combatTalentLimit(t, 72, 10, 42)",
                "dammod = {dex=0.7, str=0.5}",
                "T_LETHALITY",
                "combatTrainingPercentInc",
                "Dagger Mastery",
                "rescaleCombatStats(totstat, 45, 1/3)",
                "rescaleDamage(0.3 * (phys + statmod) * power * "
                "talented_mod)",
                "rescaleDamage(dam) = dam ^ 1.04",
                "throwing-knives.lua:24-63,136,170-176",
                "Combat.lua:1467-1471,1648-1704",
            ),
            "phrase": (
                "Net Damage: a live character-dependent minimum - "
                "a live character-dependent maximum"
            ),
        },
        "T_THROWING_KNIVES:9": {
            "text": "a live character-dependent maximum",
            "source": (
                "game/modules/tome/data/talents/techniques/"
                "throwing-knives.lua:29,136,170-176; "
                "game/modules/tome/class/interface/Combat.lua:"
                "1467-1471,1648-1704"
            ),
            "reasons": ("unsupported", "no wiki template for rescaleDamage"),
            "call": {"fn": "rescaleDamage", "kind": "primitive", "ordinal": 19},
            "dependencies": (
                "combatDamage(knives) * 1.4",
                "damrange = 1.4",
                "damrange = combat.damrange or 1.1",
                "rescaleDamage(dam) = dam ^ 1.04",
                "Dagger Mastery",
                "T_LETHALITY",
                "throwing-knives.lua:29,136,170-176",
                "Combat.lua:1467-1471,1648-1704",
            ),
            "phrase": (
                "Net Damage: a live character-dependent minimum - "
                "a live character-dependent maximum"
            ),
        },
        "T_THROWING_KNIVES:10": {
            "text": "a live character-dependent accuracy",
            "source": (
                "game/modules/tome/data/talents/techniques/"
                "throwing-knives.lua:54-59,170-172; "
                "game/modules/tome/class/interface/Combat.lua:"
                "1362-1370,1374-1388,1477-1500"
            ),
            "reasons": (
                "unsupported",
                "no wiki template for rescaleCombatStats",
            ),
            "call": {
                "fn": "rescaleCombatStats",
                "kind": "primitive",
                "ordinal": 17,
            },
            "dependencies": (
                "combatAttack(knives)",
                "atk = 0 + self:combatAttack()",
                "self:combatAttack(combat)",
                "combatAttackBase(weapon) = 4 + self.combat_atk + "
                "T_WEAPON_COMBAT.getAttack",
                "(self:getLck() - 50) * 0.4",
                "self:getDex(100, true) - 10",
                "callbackOnCombatAttack",
                "dazed",
                "scoured",
                "rescaleCombatStats(d)",
                "interval = 20, step = 1",
                "throwing-knives.lua:54-59,170-172",
                "Combat.lua:1362-1370,1374-1388,1477-1500",
            ),
            "phrase": "Accuracy: a live character-dependent accuracy (knife)",
        },
        "T_THROWING_KNIVES:13": {
            "text": "a live character-dependent crit chance",
            "source": (
                "game/modules/tome/data/talents/techniques/"
                "throwing-knives.lua:57,140,177,285-289; "
                "game/modules/tome/class/interface/Combat.lua:1445-1459"
            ),
            "reasons": (
                "unsupported",
                "no wiki template for observation getTalentMastery",
            ),
            "call": {
                "fn": "getTalentMastery",
                "kind": "observation",
                "ordinal": 16,
            },
            "dependencies": (
                "combatCrit(knives)",
                "getBaseCrit = combatTalentScale(t, 2, 5)",
                "T_PRECISE_AIM.getCrit(self, t2)",
                "combatTalentScale(t, 3, 15)",
                "self.combat_physcrit",
                "self.combat_generic_crit",
                "(self:getCun() - 10) * 0.3",
                "(self:getLck() - 50) * 0.30",
                "(weapon.physcrit or 1)",
                "Lethality",
                "Arcane Might",
                "math.max(crit, 0)",
                "artifact getTalentMastery/mul10 observation is not the "
                "formula",
                "throwing-knives.lua:57,140,177,285-289",
                "Combat.lua:1445-1459",
            ),
            "phrase": (
                "Crit Chance: a live character-dependent crit chance%"
            ),
        },
    }

    FOREIGN_CALLS = {
        "T_THROWING_KNIVES:8": (
            {"fn": "combatScale", "kind": "primitive", "ordinal": 19},
            {"fn": "rescaleDamage", "kind": "observation", "ordinal": 19},
            {"fn": "rescaleCombatStats", "kind": "primitive", "ordinal": 17},
            {"fn": "getTalentMastery", "kind": "observation", "ordinal": 16},
        ),
        "T_THROWING_KNIVES:9": (
            {"fn": "combatScale", "kind": "primitive", "ordinal": 19},
            {"fn": "rescaleDamage", "kind": "observation", "ordinal": 19},
            {"fn": "rescaleCombatStats", "kind": "primitive", "ordinal": 17},
            {"fn": "getTalentMastery", "kind": "observation", "ordinal": 16},
        ),
        "T_THROWING_KNIVES:10": (
            {"fn": "rescaleDamage", "kind": "primitive", "ordinal": 19},
            {"fn": "rescaleCombatStats", "kind": "observation", "ordinal": 17},
            {"fn": "combatScale", "kind": "primitive", "ordinal": 17},
            {"fn": "getTalentMastery", "kind": "observation", "ordinal": 16},
        ),
        "T_THROWING_KNIVES:13": (
            {"fn": "getTalentMastery", "kind": "primitive", "ordinal": 16},
            {"fn": "getTalentRange", "kind": "observation", "ordinal": 16},
            {"fn": "rescaleDamage", "kind": "primitive", "ordinal": 19},
            {"fn": "rescaleCombatStats", "kind": "primitive", "ordinal": 17},
        ),
    }

    @staticmethod
    def _slot(slot_id, reason_code=None, call=None, status="sampled"):
        return {
            "slot_id": slot_id,
            "kind": "numeric",
            "status": status,
            "reason_code": reason_code,
            "transform": [],
            "call": call,
            "arg_values": {},
        }

    @classmethod
    def _correlated(cls, slot_id, call=None):
        return cls._slot(
            slot_id,
            reason_code=None,
            call=call or cls.VARIABLES[slot_id]["call"],
            status="correlated",
        )

    def _render_sentence(self):
        slots = {}
        for slot_id in self.VARIABLES:
            slots[slot_id] = wiki.render_slot(
                "T_THROWING_KNIVES", self._correlated(slot_id)
            )
        page = pagegen.assemble_page(
            {"talent_id": "T_THROWING_KNIVES", "description": self.DESCRIPTION},
            slots,
        )
        return page, slots

    def test_map_accounts_for_the_four_knife_variable_rows(self):
        for slot_id, expected in self.VARIABLES.items():
            self.assertIn(slot_id, wiki.SOURCE_REVIEWED_VARIABLE)
            self.assertNotIn(slot_id, wiki.SOURCE_PROVEN_STATIC)
            self.assertNotIn(slot_id, wiki.SOURCE_REVIEWED_EXACT_LITERALS)
            review = wiki.SOURCE_REVIEWED_VARIABLE[slot_id]
            self.assertEqual(review["from_reason"], expected["reasons"])
            self.assertEqual(review["variable"]["text"], expected["text"])
            self.assertEqual(review["variable"]["source"], expected["source"])

    def test_each_row_emits_variable_text_and_dependency_notes(self):
        for slot_id, expected in self.VARIABLES.items():
            for slot in (
                self._slot(slot_id, reason_code=expected["reasons"][0]),
                self._slot(slot_id, reason_code=expected["reasons"][1]),
                self._correlated(slot_id),
            ):
                with self.subTest(
                    slot=slot_id,
                    status=slot["status"],
                    reason=slot["reason_code"],
                ):
                    rendered = wiki.render_slot("T_THROWING_KNIVES", slot)
                    self.assertEqual(rendered["status"], "variable")
                    self.assertEqual(
                        rendered["variable"],
                        {"text": expected["text"], "source": expected["source"]},
                    )
                    self.assertEqual(rendered["source"], expected["source"])
                    self.assertIsNone(rendered["fragment"])
                    self.assertIsNone(rendered["literal"])
                    self.assertIsNone(rendered["template"])
                    self.assertIsNone(rendered["args"])
                    self.assertIsNone(rendered["reason"])
                    self.assertEqual(len(rendered["notes"]), 1)
                    note = rendered["notes"][0]
                    self.assertEqual(note["kind"], "state_dependent")
                    self.assertEqual(note["source"], "source_reviewed")
                    self.assertEqual(note["source_ref"], expected["source"])
                    self.assertIn(expected["source"], note["text"])
                    for dependency in expected["dependencies"]:
                        self.assertIn(dependency, note["text"], slot_id)

    def test_each_sentence_reads_cleanly_and_notes_stay_outside_desc(self):
        page, slots = self._render_sentence()
        self.assertEqual(page["desc"], self.RENDERED)
        self.assertEqual(
            [entry["slot_id"] for entry in page["slots"]],
            list(self.VARIABLES),
        )
        for slot_id, expected in self.VARIABLES.items():
            self.assertIn(expected["phrase"], page["desc"], slot_id)
        for awkward in (
            "dependent%",
            "damage damage",
            "crit chance chance",
            "accuracy accuracy",
            "minimum - -",
            "  ",
            "#slot",
            "{{",
            "}}",
            "<x>",
        ):
            self.assertNotIn(awkward, page["desc"])
        self.assertEqual(len(page["notes"]), len(self.VARIABLES))
        for note in page["notes"]:
            self.assertNotIn(note["text"], page["desc"])
            self.assertNotIn(note["source_ref"], page["desc"])
        self.assertEqual(
            [page["slots"][index]["kind"] for index in range(4)],
            ["variable"] * 4,
        )

    def test_rows_require_exact_correlated_call_shapes(self):
        for slot_id in self.VARIABLES:
            rendered = wiki.render_slot(
                "T_THROWING_KNIVES", self._correlated(slot_id)
            )
            self.assertEqual(rendered["status"], "variable", slot_id)
            for call in self.FOREIGN_CALLS[slot_id]:
                with self.subTest(slot=slot_id, call=call):
                    foreign = wiki.render_slot(
                        "T_THROWING_KNIVES",
                        self._correlated(slot_id, call=call),
                    )
                    self.assertNotEqual(foreign["status"], "variable", slot_id)
                    self.assertNotEqual(foreign["status"], "literal", slot_id)
                    self.assertNotIn("variable", foreign, slot_id)
                    self.assertIsNone(foreign.get("literal"), slot_id)
                    self.assertEqual(foreign["notes"], [], slot_id)

    def test_rows_require_exact_slot_ids(self):
        for slot_id, expected in self.VARIABLES.items():
            altered = slot_id.rsplit(":", 1)[0] + ":99"
            for slot in (
                self._correlated(altered, call=expected["call"]),
                self._slot(altered, reason_code="unsupported"),
            ):
                with self.subTest(slot=slot_id, status=slot["status"]):
                    rendered = wiki.render_slot("T_THROWING_KNIVES", slot)
                    self.assertNotEqual(rendered["status"], "variable")
                    self.assertNotIn("variable", rendered)
                    self.assertIsNone(rendered.get("source"))
                    self.assertEqual(rendered["notes"], [])

    def test_each_row_fails_closed_for_foreign_reasons(self):
        for slot_id, expected in self.VARIABLES.items():
            for reason in (
                "conditional_value",
                "expression_unverified",
                "assumed_static",
                "state_dependent",
                "ok",
            ):
                with self.subTest(slot=slot_id, reason=reason):
                    rendered = wiki.render_slot(
                        "T_THROWING_KNIVES",
                        self._slot(slot_id, reason_code=reason),
                    )
                    self.assertEqual(rendered["status"], "no_annotation")
                    self.assertEqual(rendered["reason"], reason)
                    self.assertNotIn("variable", rendered)
                    self.assertIsNone(rendered.get("source"))
                    self.assertIsNone(rendered.get("literal"))
                    self.assertEqual(rendered["notes"], [])
            with self.subTest(slot=slot_id, correlated_reason=True):
                slot = self._correlated(slot_id)
                slot["reason_code"] = "assumed_static"
                rendered = wiki.render_slot("T_THROWING_KNIVES", slot)
                self.assertNotEqual(rendered["status"], "variable")
                self.assertNotIn("variable", rendered)
                self.assertEqual(rendered["notes"], [])
            self.assertNotIn(slot_id, wiki.SOURCE_PROVEN_STATIC)

    def test_prior_glyph_and_knife_rows_are_unchanged(self):
        for slot_id, text in (
            ("T_THROWING_KNIVES:0", "70"),
            ("T_THROWING_KNIVES:2", "50"),
            ("T_THROWING_KNIVES:5", "2"),
        ):
            rendered = wiki.render_slot(
                "T_THROWING_KNIVES",
                self._slot(slot_id, reason_code="assumed_static"),
            )
            self.assertEqual(rendered["status"], "literal", slot_id)
            self.assertEqual(rendered["literal"]["text"], text, slot_id)
            if slot_id in ("T_THROWING_KNIVES:0", "T_THROWING_KNIVES:2"):
                self.assertEqual(len(rendered["notes"]), 1, slot_id)
                self.assertIn("T_LETHALITY", rendered["notes"][0]["text"])
                self.assertIn("Str", rendered["notes"][0]["text"])
                self.assertIn("Cun", rendered["notes"][0]["text"])
            else:
                self.assertEqual(rendered["notes"], [], slot_id)
        for slot_id in (
            "T_GLYPHS:3",
            "T_GLYPHS:5",
            "T_GLYPHS:8",
            "T_GLYPHS:9",
        ):
            rendered = wiki.render_slot(
                "T_GLYPHS",
                self._slot(slot_id, reason_code="assumed_static"),
            )
            self.assertEqual(rendered["status"], "variable", slot_id)
            self.assertEqual(len(rendered["notes"]), 1, slot_id)
        glyph = wiki.render_slot(
            "T_GLYPHS",
            self._correlated(
                "T_GLYPHS:10",
                call={
                    "fn": "getTalentRange",
                    "kind": "observation",
                    "ordinal": 6,
                },
            ),
        )
        self.assertEqual(glyph["status"], "literal")
        self.assertEqual(glyph["literal"]["text"], "1")

    def test_prior_correlated_variable_rows_are_unchanged(self):
        skull = wiki.render_slot(
            "T_SKULLCRACKER",
            self._correlated(
                "T_SKULLCRACKER:0",
                call={"fn": "rescaleDamage", "kind": "primitive", "ordinal": 1},
            ),
        )
        self.assertEqual(skull["status"], "variable")
        self.assertEqual(
            skull["variable"]["text"], "a headgear-dependent amount of"
        )
        foreign_skull = wiki.render_slot(
            "T_SKULLCRACKER",
            self._correlated(
                "T_SKULLCRACKER:0",
                call={
                    "fn": "rescaleCombatStats",
                    "kind": "primitive",
                    "ordinal": 1,
                },
            ),
        )
        self.assertNotEqual(foreign_skull["status"], "variable")
        self.assertNotIn("variable", foreign_skull)
        for slot_id in (
            "T_SUPERNOVA:3",
            "T_SKIRMISHER_THROAT_SMASHER:3",
        ):
            slot = self._correlated(
                slot_id,
                call={"fn": "combatScale", "kind": "primitive", "ordinal": 3},
            )
            slot["call_args_stable"] = True
            rendered = wiki.render_slot(
                slot_id.split(":", 1)[0], slot
            )
            self.assertEqual(rendered["status"], "variable", slot_id)
            self.assertIsNone(rendered["reason"], slot_id)


if __name__ == "__main__":
    unittest.main()
