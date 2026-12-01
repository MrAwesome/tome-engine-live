# Phase 1 measurement: extractor vs independent adjudication

Status: measured against the pinned ToME 1.7.6 worktree on 2026-12-01.

Source fixture: `backend/fixtures/scaling/phase1/adjudication.json`.
Report: `backend/talent_scaling/.artifacts/phase1-adjudicated/adjudication-report.json`.
Command pair:

```sh
TOME_ROOT=/home/glenn/code/t-engine4-worktrees/tome-1.7.6 \
  python3 backend/tools/extract_talent_scaling.py extract \
  --talent T_DUAL_STRIKE --talent T_THROW_BOMB --talent T_HEAVE \
  --talent T_DISENGAGE --talent T_SHIELD_PUMMEL --talent T_BLADE_SHEAR \
  --talent T_CHARGE_LEECH --talent T_SHADOWSTRIKE --talent T_CONTINGENCY \
  --talent T_APPLY_POISON --talent T_RIPOSTE --talent T_EXPLOSION_EXPERT \
  --tome-root /home/glenn/code/t-engine4-worktrees/tome-1.7.6 \
  --out backend/talent_scaling/.artifacts/phase1-adjudicated

TOME_ROOT=/home/glenn/code/t-engine4-worktrees/tome-1.7.6 \
  python3 backend/tools/extract_talent_scaling.py adjudicate \
  --artifacts backend/talent_scaling/.artifacts/phase1-adjudicated \
  --adjudication backend/fixtures/scaling/phase1/adjudication.json \
  --out backend/talent_scaling/.artifacts/phase1-adjudicated
```

The adjudication fixture was written without access to the extractor code or
its output. Matching is per-talent ordinal: expected slot N is compared with
artifact slot N, and a missing artifact slot is a recall miss, never a
fuzzy match to a later slot. Tokens are compared after whitespace and numeric
format normalization.

## Headline metrics

| metric | value |
| --- | ---: |
| precision, matched / actual correlated | 0.8667 (13 / 15) |
| recall, matched / expected correlated | 0.4643 (13 / 28) |
| matched correlated slots | 13 |
| expected correlated slots | 28 |
| actual correlated slots | 15 |
| expected slots | 35 |
| actual slots | 36 |
| missed expected-correlated slots | 15 |
| unresolved expectations (excluded from precision/recall) | 2 |
| status agreement | 16 / 33 |
| token agreement | 33 / 33 |
| record-only parity | 309 / 309 |

The extractor found 15 correlated slots, of which 13 agree with an expected
correlated slot. Recall is materially lower than precision: most of the 28
adjudicated correlated slots remain `sampled`, including every `%d%%` and
`%d` slot on `T_DUAL_STRIKE`, `T_HEAVE`, and `T_EXPLOSION_EXPERT`. Token shape
agrees on all 33 scored slots, so token agreement alone does not establish call
attribution.

## Wrong attributions

There are 2 wrong attributions.

| talent | ordinal | expected status | expected token | actual status | actual call | actual transform | reason |
| --- | ---: | --- | --- | --- | --- | --- | --- |
| `T_BLADE_SHEAR` | 2 | `sampled` | `%0.2f` | `correlated` | `combatTalentSpellDamage` ordinal 2 | `identity` | `expected_sampled` |
| `T_CHARGE_LEECH` | 4 | `sampled` | `%d%%` | `correlated` | `combatTalentLimit` ordinal 4 | `identity` | `expected_sampled` |

Both are cases where the extractor correlated a slot whose adjudicated status
is `sampled`: the displayed value depends on mutable runtime state (current
paradox for `T_BLADE_SHEAR`; current Psi for `T_CHARGE_LEECH`). The status
agreement count includes these two over-correlations and the 15
expected-correlated slots the extractor left `sampled`.

## Unresolved expectations

The 2 expectations marked `unresolved` are reported separately and excluded
from the precision/recall denominators:

- `T_THROW_BOMB` ordinal 2: `%s`, `DamageType:get(damtype).name`; actual
  `static`, token `%s`.
- `T_CONTINGENCY` ordinal 3: `%s`, selected-spell name expression; actual
  `static`, token `%s`.

Neither is treated as a failure.

## Parity

The same run reports record-only wrapper full-text parity of 309 / 309
contexts. This is the parity field in the report manifest; it is separate from
the adjudication precision/recall above.
