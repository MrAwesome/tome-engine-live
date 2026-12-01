# Phase 1a notes: transform/display split, context grid, and second pass

Status: implementation measured, review fixes applied
Last updated: 2026-12-01

This note covers the Phase 1a extractor changes: per-slot display metadata, the
baseline context grid, and the observation-driven second pass. It records the
acceptance results that were measured before this note was written; it does not
re-run them.

## Context grids

Two grids are available through `--contexts`:

- `phase0` (9 contexts) preserves the Phase 0 grid so old results stay
  reproducible.
- `baseline` (24 contexts) is the default and is the Phase 1a one-factor-at-a-time
  grid.

### `phase0` grid (9 contexts)

Baseline: effective level 3.0, raw level 3.0, mastery 1.3, all stats 40, psi 40,
powers 100. Axes: `level1`/`level5` (raw and effective level move together, as
in Phase 0), `mastery10` (1.0), `stats-low`/`stats-high` (10/100), `powers-high`
(150), and `psi-low`/`psi-high` (10/90).

The `phase0` derived payload deliberately omits `steam`, `max_steam`, and
`shield_block`; Phase 0 never sent those fields. Only the Phase 1a `baseline`
grid adds them.

### `baseline` grid (24 contexts)

Baseline: effective level 2.0, raw level 2.0, mastery 1.15, all stats 40, psi 40,
derived powers 50, `max_psi` 100, paradox 100, `max_paradox` 300, steam 0,
`max_steam` 100, `shield_block` 0. Axes, one factor at a time:

| axis | contexts | values |
| --- | --- | --- |
| effective level | 3 | 1.0, 3.0, 5.0 |
| raw level | 3 | 0.0, 1.0, 5.0 |
| mastery | 2 | 1.0, 1.3 |
| each stat (`str`, `dex`, `mag`, `wil`, `cun`, `con`) | 12 | 10, 100 |
| each power (`physicalpower`, `spellpower`, `mindpower`) | 3 | 100 |
| baseline | 1 | - |

Total: 1 + 3 + 3 + 2 + 12 + 3 = 24. Context ids, semantic context hashes, and
record/plain cache keys are derived from the grid and run id, so a `phase0` run
and a `baseline` run never share cache entries.

## Display and `format_rounding`

`arg_transform` is the transform from a recorded call result to the raw
`tformat` argument. `display` is a separate record of the presentation step
from that raw argument to the visible token:

- `tokens` stores the token each context rendered.
- `spec`/`specs` store the printf directive captured by the Lua span probe.
- `format_rounding` classifies each token as `none`, `truncate`,
  `round_half_even`, `round_half_up`, `pad_only`, or `unknown`.
- `verified`/`mismatches` replay `string.format(spec, arg_value)` against the
  token; any mismatch marks the slot `sampled` with `reason_code =
  token_mismatch`. The Python replay follows LuaJIT `tostring` for `%s`
  (including integral floats such as `3.0` -> `3`), and float tokens that
  neither half-up nor half-even reproduces classify as `unknown`, not a guessed
  rounding mode.

The split is required because `%d` truncates and `%0.2f` rounds; a visible token
alone cannot distinguish `identity` from `floor` (or `floor` from `round` in a
tie). `transform_candidates` records every call/transform pair that reproduces
the raw arguments, with a `chain` cost (transform plus display). Correlation
accepts only a unique exact transform (proposal §11.3). A unique lowest-cost
candidate is not enough: integral values can fit `identity`, `floor`, `ceil`,
and `round` at the same cost, so that slot remains `sampled` with
`reason_code = ambiguous_transform` and all candidates are retained.

## Second pass

The second pass is disabled when `--contexts phase0` is used. For `baseline` it
runs per talent after pass one and is capped at 20 targeted contexts:

- Resource axes (`psi`, `paradox`, `steam`, `shield_block`) at low/high values,
  only when pass one observed the corresponding accessor.
- Referenced talents seen via `getTalentLevel`/`getTalentLevelRaw` at levels 0
  and 5, up to four distinct referenced ids.
- Interior points for pass-one axes whose slot values varied: effective level
  4.0, raw level 3.0, mastery 1.2, stats 55, powers 75.

Semantic duplicates of pass-one contexts are skipped. Dedupe hashes cover the
semantic context only: `context_id`, `pass`, record/plain keys, and probe output
are excluded. Targeted contexts carry the talent id in their context id and are
written to `contexts.json` and the manifest alongside pass one. `grid_hash`
covers both passes (`{"pass_one": ..., "targeted": ...}`), and
`manifest.contexts.passes` records each pass's count and context hashes.

## Acceptance results

Both grids render the same 10-talent Phase 0 set plus `T_ATTACK` exclusion:
11 candidates, 10 rendered (3 `rendered`, 7 `rendered_partial`), 1 excluded,
33 slots (12 correlated, 19 sampled, 2 static text).

| grid | contexts | parity | token_mismatch |
| --- | --- | --- | ---: |
| `baseline` | 24 baseline + 18 targeted | 258/258 | 0 |
| `phase0` | 9 | 90/90 | 0 |

The `phase0` grid reproduces the Phase 0 12/19/2 slot split at 90/90 parity.
An engine-gated regression test pins those counts and parity
(`EngineSmokeTests.test_phase0_grid_regression_counts_and_parity`). The baseline
grid also stays at 12 correlated; `T_DUAL_STRIKE` remains the expected
floor/round ambiguity, so the extra contexts did not resolve it. The only
`ambiguous_transform` slot is `T_DUAL_STRIKE:1`.

No slot in the Phase 0 talent set has both `identity` and `floor` in
`transform_candidates` (0 slots), because the `%d`-truncated numeric slots did
not also fit `identity`. Unique-transform and multi-candidate behavior is
covered by unit tests
(`DisplayFormattingTests.test_multiple_transforms_fit_is_sampled_with_candidates_recorded`
and `test_floor_round_tie_stays_sampled_with_candidates`).

Runtime: 6.133 s for the baseline run and 5.475 s for the `phase0` run
(in-extractor, Python 3.14.8, LuaJIT from the extractor manifest).

## Open issues

- The baseline grid does not improve slot resolution: correlated remains 12,
  with `T_DUAL_STRIKE`'s stun slot still `ambiguous_transform`.
- Resource maxima need explicit pinning. The current targeted resource axis sets
  the value and its paired maximum together, which fixes the ratio only
  accidentally; a value axis must keep `max_psi`/`max_paradox`/`max_steam` fixed
  so the resource ratio is varied one factor at a time.
- `getSoul`/`getMaxSoul` are traced but have no targeted resource axis yet.
