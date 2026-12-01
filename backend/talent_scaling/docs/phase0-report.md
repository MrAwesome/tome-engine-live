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
- Runtime: 5.415 s inside the extractor, LuaJIT 2.1.1792527110, Python 3.14.8.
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
| `T_ARMOUR_TRAINING` | 4 | 1 | 2 | 1 | `ambiguous_span` |
| `T_THUNDERCLAP` | 4 | 0 | 4 | 0 | `ambiguous_span` |
| `T_DUAL_STRIKE` | 3 | 0 | 3 | 0 | `ambiguous_span`, `ambiguous_transform` |
| `T_FLURRY` | 1 | 1 | 0 | 0 | - |
| `T_FLAME` | 1 | 1 | 0 | 0 | - |
| `T_KINETIC_LEECH` | 7 | 0 | 7 | 0 | `ambiguous_span`, `no_transform_fit`, `transform_unsupported` |
| `T_THERMAL_LEECH` | 7 | 0 | 7 | 0 | `ambiguous_span`, `no_transform_fit`, `transform_unsupported` |
| `T_THROW_BOMB` | 2 | 0 | 1 | 1 | `assumed_static` |
| `T_EARTHEN_MISSILES` | 3 | 0 | 3 | 0 | `ambiguous_span`, `transform_unsupported` |
| **total** | **33** | **4** | **27** | **2** | |

Every numeric formatted argument received a sentinel-based span probe. No
format event was left without a span record.

## Reason-code semantics

The prototype uses these meanings consistently:

- `no_transform_fit`: no recorded call plus an allowed transform reproduces the
  formatted argument, and no constant ratio is available.
- `transform_unsupported`: a recorded call matches under a constant ratio
  outside the supported transform set. Duplicate identical calls do not become
  `ambiguous_call`; the transform, not the call, is the blocker.
- `ambiguous_span`: the original display token or the sentinel token was not
  found exactly once in its respective text.
- `ambiguous_call`: more than one supported call/transform candidate matches.
- `ambiguous_transform`: one call occurrence has more than one supported
  transform that fits every sampled context.

## Adjudication comparison

| metric | expected | actual |
| --- | ---: | ---: |
| slots found | 33 | 33 |
| correlated | 13 | 4 |
| sampled numeric | 18 | 27 |
| static text | 2 | 2 |
| attribution precision | 100% | 4/4 = 1.000 |
| recall | - | 4/13 = 0.308 |
| resolution accuracy | - | 11/33 = 0.333 |

Attribution precision is 100%: every correlated slot names the expected call
and transform. Recall is 4/13 because the stricter span rule refuses any
formatted token that occurs more than once in the original text: eight expected
correlations are masked as `ambiguous_span`, one remains `ambiguous_transform`,
eleven expected sampled resolutions change reason to `ambiguous_span`, and two
zero-psi slots remain `transform_unsupported`. There are no wrong attributions.

### `T_DUAL_STRIKE` stun slot: genuinely ambiguous

The expected correlation was `floor(combatTalentScale(t, 3, 7))`. On the nine
sampled contexts the call returns 5.368966 at baseline, 3 at level 1, and 7 at
level 5. Both `floor` and `round` reproduce every displayed token (5, 3, 7).
No sampled context produces a fractional part at or above 0.5 that would
separate the two transforms. The slot is therefore `sampled` with
`ambiguous_transform`; no transform was forced. This is a measured deviation
from the pre-run expectation. The two 131% damage slots are separately masked
as `ambiguous_span` because that token repeats twice in the same sentence.

### Exact number serialization and repeated spans

The expected radius correlation initially failed because the recorded
`combatTalentScale(t, 1, 4)` result was serialized as `4` while
`math.floor(...)` displayed `3`. At talent level 5 the engine value is
`3.9999999999999996`; default JSON number formatting rounds it to `4`. The Lua
recorder now keeps a `%.17g` spelling (`result_exact`) beside the numeric
result and records `args_exact` for every format argument, so boundary values
reach correlation without JSON rounding. The exact-value path is covered by the
unit tests.

The stricter span rule then requires both the original display token and the
sentinel-derived token to occur exactly once. In the leech descriptions the
radius, percentage, and psi tokens repeat in surrounding prose, so those spans
are `ambiguous_span` even though the underlying `floor` /
`combatTalentScale` calls are still recoverable in isolation. This is a
deliberate safety trade: no attribution is emitted from a token that cannot be
located uniquely in the original text.

### Leech zero-psi variants: pre-run expectation was wrong

The pre-run fixture called the `getDam(t, 0)` and `getLeech(t, 0)` slots
context-dependent (`no_transform_fit`). The measured source is
`voracity.lua:getDam` / `getLeech`: passing `psi = 0` makes
`math.max(0.5, 1.5 - psi/max_psi)` exactly `1.5` in every context. These are
constant 1.5x transforms outside the supported set. The two max-damage slots
(`T_KINETIC_LEECH:1:5`, `T_THERMAL_LEECH:1:5`) now report
`transform_unsupported`; the matching replenish-max slots are
`ambiguous_span` because their display tokens repeat. This accounts for two of
the remaining resolution mismatches; it is a correction to the expectation, not
a correlation regression.

### `T_THUNDERCLAP`: repeated displayed values

Both damage slots read `combatTalentSpellDamage(t, 10, 250) / 2`. The two
identical damage arguments produce the same displayed token twice in one
sentence, and the radius and turn tokens also repeat in some discovery
contexts. Under the stricter original-segment rule all four spans are
`ambiguous_span`, so no attribution is attempted. The underlying 0.5x ratio is
still outside the supported transform set, but span ambiguity is now the
primary blocker.

### Resolution deviations

The run checked 33 expected slot resolutions and matched 11. The 22
mismatches fall into three measured classes:

1. 19 expected resolutions (eight correlated, eleven sampled) are now
   `ambiguous_span` because the original display token occurs more than once in
   at least one discovery context.
2. `T_DUAL_STRIKE:1:2` is `ambiguous_transform` (genuine floor/round
   ambiguity).
3. `T_KINETIC_LEECH:1:5` and `T_THERMAL_LEECH:1:5` are
   `transform_unsupported` (constant 1.5x zero-psi factor).

The manifest's `adjudication.resolution_mismatches` array enumerates every row.
Items 2-3 are measured corrections and conservative cases; item 1 is the new
span safety rule.

## Runtime, failures, and open issues

- No render, probe, correlation, or serialization failures.
- No warnings were emitted by the renderer.
- All artifacts are canonical JSONL/JSON; no `Scalar`, Lua table, NaN, or
  infinity values are present.
- Whole-index parity (the 1,845-talent gate in the proposal) was not attempted
  in Phase 0 and remains a Phase 1 gate.
- Supporting arbitrary constant transforms such as 1.5x or 0.5x is future work;
  the current reason code correctly marks them unsupported rather than guessing.
- DLCs remain out of scope for this run; the manifest records base-game only.
