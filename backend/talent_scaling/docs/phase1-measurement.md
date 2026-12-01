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
artifact slot N, and a missing artifact slot is a recall miss, never a fuzzy
match to a later slot. Tokens are compared after whitespace and numeric format
normalization.

## Headline metrics

| metric | value |
| --- | ---: |
| `attribution_precision`, attribution matches / actual correlated | 1.0000 (15 / 15) |
| `status_precision`, expected-correlated actual slots / actual correlated | 0.8667 (13 / 15) |
| `recall`, expected-correlated attribution matches / expected correlated | 0.4643 (13 / 28) |
| matched attribution (all actual correlated) | 15 |
| matched expected-correlated (recall numerator) | 13 |
| expected correlated | 28 |
| actual correlated | 15 |
| unexpected correlated slots for unresolved expectations | 0 |
| expected slots | 35 |
| actual slots | 35 |
| missed expected-correlated slots | 15 |
| unresolved expectations (excluded from denominators) | 2 |
| status agreement | 16 / 33 |
| token agreement | 33 / 33 |
| warnings | 0 |
| record-only parity | 309 / 309 |

Attribution precision is 15 / 15 because every actual correlated slot matches
its expected call and transform. The denominator fix that counts an actual
correlated slot for an unresolved expectation leaves this value unchanged here:
neither unresolved expectation was correlated, so `unexpected_correlated` is 0.
That numerator includes the two expected
`sampled` slots the extractor correlated, so it is larger than the recall
numerator (13). Status precision counts only actual correlated slots whose
expected status is also `correlated` (13 / 15). Recall is materially lower than
precision: 13 of the 28 adjudicated correlated slots were matched, while the
remaining expected-correlated slots stayed `sampled`. Token shape agrees on all
33 scored slots, so token agreement alone does not establish call attribution.

## Policy disagreements

The report records 2 policy disagreements and 0 wrong attributions.

| talent | ordinal | expected status | expected token | expected expression | actual status | actual call | actual transform | `depends_on` (evidence) |
| --- | ---: | --- | --- | --- | --- | --- | --- | --- |
| `T_BLADE_SHEAR` | 2 | `sampled` | `%0.2f` | `self:combatTalentSpellDamage(t, 20, 200, getParadoxSpellpower(self, t))` | `correlated` | `combatTalentSpellDamage` ordinal 2 | `identity` | `paradox` (`observed_read`) |
| `T_CHARGE_LEECH` | 4 | `sampled` | `%d%%` | `self:combatTalentLimit(self:getTalentLevel(t) * max(0.5, 1.5 - self:getPsi()/self:getMaxPsi()), 100, 25, 50)` | `correlated` | `combatTalentLimit` ordinal 4 | `identity` | `psi` (`observed_read`) |

Both slots depend on a mutable resource axis that the extractor varied, so the
extractor's `correlated` status is retained and the stricter adjudication
status is reported as `policy_disagreement` rather than as a wrong attribution.
Warnings: 0.

## Unresolved expectations

The 2 expectations marked `unresolved` are reported separately and excluded
from status/token scoring; an actual correlated slot for one would still count
in the attribution denominator (`unexpected_correlated` here is 0):

- `T_THROW_BOMB` ordinal 2: `%s`, `DamageType:get(damtype).name`; actual
  `static`, token `%s`.
- `T_CONTINGENCY` ordinal 3: `%s`, selected-spell name expression; actual
  `static`, token `%s`.

## T_DISENGAGE

The report records 2 expected slots and 2 actual slots for `T_DISENGAGE`. Both
actual slots are `sampled` and are recall misses for the 2 expected-correlated
slots.

## Parity

Parity is 309 / 309 contexts with 0 mismatches and `equal: true`. This is the
record-only wrapper full-text parity from the report manifest; it is separate
from adjudication precision/recall above.
