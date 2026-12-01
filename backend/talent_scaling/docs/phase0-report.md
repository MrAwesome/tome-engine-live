# Phase 0 report: safe call recording on ten talents

Status: measured, prototype run complete
Last updated: 2026-12-01

This report records the Phase 0 run. The pre-run expectations remain in
`phase0-adjudication.md` and `backend/fixtures/scaling/phase0/adjudication.json`;
they were not rewritten after measuring. Deviations are listed below.

## Run metadata

- Engine: tag `tome-1.7.6`, commit
  `624a67329fe2ad440c5b344785a9c73fcf22ae63`, base game only.
- Source root: `/home/glenn/code/t-engine4-worktrees/tome-1.7.6`.
- Coverage set: 10 selected talents plus `T_ATTACK`.
- Contexts: 9 one-factor-at-a-time contexts around effective/raw level 3,
  mastery 1.3, stats 40, powers 100, psi 40.
- Runtime: 5.412 s inside the extractor, LuaJIT 2.1.1792527110, Python 3.14.8.
- Exact command:

```sh
TOME_ROOT=/home/glenn/code/t-engine4-worktrees/tome-1.7.6 \
  python3 backend/tools/extract_talent_scaling.py extract \
  --talent T_THICK_SKIN --talent T_ARMOUR_TRAINING \
  --talent T_THUNDERCLAP --talent T_DUAL_STRIKE \
  --talent T_FLURRY --talent T_FLAME \
  --talent T_KINETIC_LEECH --talent T_THERMAL_LEECH \
  --talent T_THROW_BOMB --talent T_EARTHEN_MISSILES \
  --tome-root /home/glenn/code/t-engine4-worktrees/tome-1.7.6 \
  --out backend/talent_scaling/.artifacts/phase0
```

## Coverage

All 10 selected talents rendered, so 10/10 rendered. Seven are
`rendered_partial` because at least one slot is sampled; three have every
resolved slot correlated or static.

| status | count |
| --- | ---: |
| rendered | 3 |
| rendered_partial | 7 |
| excluded | 1 |
| failed | 0 |
| unsupported | 0 |
| unstable | 0 |
| candidates | 11 |

`coverage.jsonl` has 11 canonical rows sorted by talent id. The `T_ATTACK` row
is `excluded` with `reason_code = hidden_always`, and the manifest repeats the
excluded row and the reconciliation counts. The reconciliation invariant holds:
11 = 3 + 7 + 1 + 0 + 0 + 0.

## Record-only parity

Record-only wrappers produced no visible change: 90/90 context renders matched
the plain render byte-for-byte after marker replacement (10 talents x 9
contexts), with zero mismatched contexts. This is the Phase 0 set, not the
whole 1,845-talent index.

## Slot summary

| talent | found | correlated | sampled | static text | sampled reasons |
| --- | ---: | ---: | ---: | ---: | --- |
| `T_THICK_SKIN` | 1 | 1 | 0 | 0 | - |
| `T_ARMOUR_TRAINING` | 4 | 1 | 2 | 1 | `transform_unsupported` |
| `T_THUNDERCLAP` | 4 | 2 | 2 | 0 | `transform_unsupported` |
| `T_DUAL_STRIKE` | 3 | 0 | 3 | 0 | `ambiguous_call`, `ambiguous_transform` |
| `T_FLURRY` | 1 | 1 | 0 | 0 | - |
| `T_FLAME` | 1 | 1 | 0 | 0 | - |
| `T_KINETIC_LEECH` | 7 | 3 | 4 | 0 | `no_transform_fit`, `transform_unsupported` |
| `T_THERMAL_LEECH` | 7 | 3 | 4 | 0 | `no_transform_fit`, `transform_unsupported` |
| `T_THROW_BOMB` | 2 | 0 | 1 | 1 | `assumed_static` |
| `T_EARTHEN_MISSILES` | 3 | 0 | 3 | 0 | `no_transform_fit`, `transform_unsupported` |
| **total** | **33** | **12** | **19** | **2** | |

Every numeric formatted argument received a sentinel-based span probe. No
format event was left without a span record. Duplicate original segments are
allowed; the sentinel re-format disambiguates them. Each probe also rebuilds
the original text from the all-sentinel render, and any mismatch is reported as
`span_layout_mismatch` instead of silently using a common span.

## Reason-code semantics

The prototype uses these meanings consistently:

- `no_transform_fit`: no recorded call plus an allowed transform reproduces the
  formatted argument, and no constant ratio is available.
- `transform_unsupported`: a recorded call matches under a constant ratio
  outside the supported transform set. Duplicate identical calls do not become
  `ambiguous_call`; the transform, not the call, is the blocker.
- `ambiguous_span`: the sentinel token was not found exactly once in the
  probed text, or the argument's own segment was empty.
- `span_layout_mismatch`: rebuilding the original text by replacing every
  sentinel segment with its real argument segment did not reproduce the
  original formatted text, so no span is trusted.
- `ambiguous_call`: more than one supported call/transform candidate matches.
- `ambiguous_transform`: one call occurrence has more than one supported
  transform that fits every sampled context.

## Adjudication comparison

| metric | expected | actual |
| --- | ---: | ---: |
| slots found | 33 | 33 |
| correlated | 13 | 12 |
| sampled numeric | 18 | 19 |
| static text | 2 | 2 |
| attribution precision | 100% | 12/12 = 1.000 |
| recall | - | 12/13 = 0.923 |
| resolution accuracy | - | 28/33 = 0.848 |

Attribution precision is 100%: every correlated slot names the expected call
and transform. Recall is 12/13 because the `T_DUAL_STRIKE` stun slot remains
deliberately sampled. There are no wrong attributions.

### `T_DUAL_STRIKE` stun slot: genuinely ambiguous

The expected correlation was `floor(combatTalentScale(t, 3, 7))`. On the nine
sampled contexts the call returns 5.368966 at baseline, 3 at level 1, and 7 at
level 5. Both `floor` and `round` reproduce every displayed token (5, 3, 7).
No sampled context produces a fractional part at or above 0.5 that would
separate the two transforms. The slot is therefore `sampled` with
`ambiguous_transform`; no transform was forced. This is a measured deviation
from the pre-run expectation.

### Leech radius: exact number serialization

The expected radius correlation initially failed because the recorded
`combatTalentScale(t, 1, 4)` result was serialized as `4` while
`math.floor(...)` displayed `3`. At talent level 5 the engine value is
`3.9999999999999996`; default JSON number formatting rounds it to `4`. The Lua
recorder now keeps a `%.17g` spelling (`result_exact`) beside the numeric field,
so both `T_KINETIC_LEECH` and `T_THERMAL_LEECH` radius slots correlate as
`floor` / `combatTalentScale` #1. This resolves the two known radius mismatches.

### Leech zero-psi variants: pre-run expectation was wrong

The pre-run fixture called the `getDam(t, 0)` and `getLeech(t, 0)` slots
context-dependent (`no_transform_fit`). The measured source is
`voracity.lua:getDam` / `getLeech`: passing `psi = 0` makes
`math.max(0.5, 1.5 - psi/max_psi)` exactly `1.5` in every context. These are
constant 1.5x transforms outside the supported set, so the accurate reason is
`transform_unsupported`. This accounts for the four extra resolution
mismatches in the table below; it is a correction to the expectation, not a
correlation regression.

### `T_THUNDERCLAP` damage: unsupported, not missing

Both damage slots read `combatTalentSpellDamage(t, 10, 250) / 2`. The two
identical damage calls make the call occurrence ambiguous, but each call has the
same constant 0.5x ratio. The accurate reason is `transform_unsupported`; the
earlier `no_transform_fit` label was inconsistent with the constant-ratio rule.
No call is named because both duplicate calls fit.

### Resolution deviations

The run checked 33 expected slot resolutions and matched 28. The five
mismatches are:

1. `T_DUAL_STRIKE:1:2` expected correlated `floor`; actual
   `ambiguous_transform` (genuine floor/round ambiguity).
2. `T_KINETIC_LEECH:1:5` expected `no_transform_fit`; actual
   `transform_unsupported` (constant 1.5x zero-psi factor).
3. `T_KINETIC_LEECH:1:7` expected `no_transform_fit`; actual
   `transform_unsupported` (same constant factor).
4. `T_THERMAL_LEECH:1:5` expected `no_transform_fit`; actual
   `transform_unsupported` (same constant factor).
5. `T_THERMAL_LEECH:1:7` expected `no_transform_fit`; actual
   `transform_unsupported` (same constant factor).

Items 2-5 are the measured correction described above. Item 1 is the
conservative ambiguous case.

## Runtime, failures, and open issues

- No render, probe, correlation, or serialization failures.
- No warnings were emitted by the renderer.
- All artifacts are canonical JSONL/JSON; no `Scalar`, Lua table, NaN, or
  infinity values are present.
- `%d`/`%i` slots whose recorded engine argument is fractional are correlated
  against the raw argument, not the rendered token (the `record.py`
  `_call_candidates` compare path): `T_ARMOUR_TRAINING:1` raw 35.897 -> token 35
  with transform `identity`, `T_FLURRY:0` raw 86.476 -> token 86 with `mul100`,
  `T_KINETIC_LEECH:1` raw 17.982 -> 17, and `T_KINETIC_LEECH:2` raw 18.837 ->
  18. Display truncation is therefore an implicit presentation step, not an
  inferred transform. Risk: a display-truncated slot cannot distinguish
  `identity` from `floor` at the token level, so report tokens, not just raw
  values, whenever the wiki projection needs the displayed number.
- Two-run determinism: `coverage.jsonl` and `phase0.jsonl` are byte-identical
  across runs (sha256 `d7feaa81…` / `4e9d7d66…`); `manifest.json` differs only
  in runtime duration and the `--out` path.
- Whole-index parity (the 1,845-talent gate in the proposal) was not attempted
  in Phase 0 and remains a Phase 1 gate.
- Supporting arbitrary constant transforms such as 1.5x or 0.5x is future work;
  the current reason code correctly marks them unsupported rather than guessing.
- DLCs remain out of scope for this run; the manifest records base-game only.
