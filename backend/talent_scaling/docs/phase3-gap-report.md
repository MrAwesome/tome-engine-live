# Phase 3 gap report

Status: frozen baseline for card B1, computed from the frozen A2 full-DLC
artifacts. These artifacts are the supported phase-3 baseline. Shapes below
were measured from engine source (`newTalent` blocks) using the frozen phase-1
slot ids, not guessed from values.

Baseline artifacts:

- Combined export: `/tmp/opencode/next-phase-2/final-dlc-combined`
- Base-only export: `/tmp/opencode/next-phase-2/final-dlc-base`
- Checksums: `/tmp/opencode/next-phase-2/final-dlc-sha256.json` (14 of 14
  entries verified with `sha256sum -c`)

Artifact inputs:

- Export slots: `/tmp/opencode/next-phase-2/final-dlc-combined/slots.json`
- Phase-1 records: `/tmp/opencode/next-phase-2/final-dlc-combined/phase1.jsonl`
- Base-only talent id set:
  `/tmp/opencode/next-phase-2/final-dlc-base/talents.json`
- Source scanner: `/tmp/opencode/ts3-b1-frozen/scan.py` (read-only source scan)
- Classification output: `/tmp/opencode/ts3-b1-frozen/classification.json`,
  `/tmp/opencode/ts3-b1-frozen/sampled-classified.json` (scratch, not git)

Source root: `/home/glenn/code/t-engine4-worktrees/tome-1.7.6` at tag
`tome-1.7.6`, `git status --porcelain` empty before and after the analysis.

All reconciliation, reason, shape, family, manual, and talent counts below are
unchanged from the earlier draft pass: the frozen combined `slots.json` and
base `talents.json` are byte-identical to the earlier artifacts, and the frozen
combined phase-1 records classify to the same rows. The only label refinement
is the single literal slot `T_EARTHEN_MISSILES:0`, now explicitly
`constant_literal`; its bucket count is unchanged. Arithmetic-tag detail below
is re-derived from the same 141 composite rows using explicit overlapping
predicates, so those tags are descriptive rather than a partition of the total.

## Reconciliation

Frozen export scope: combined 1,489 candidates (1,488 visible), base 1,041
(1,040 visible), DLC-only 448 (448 visible).

Combined identity:

```text
ok 2730 + sampled 530 + manual 166 + unsupported 14 + static 327 + conditional 2
= 3769 export slots
```

| Bucket | Base | DLC | Combined |
| --- | ---: | ---: | ---: |
| `ok` | 1,867 | 863 | 2,730 |
| `sampled` (`no_annotation`, non-static/conditional) | 419 | 111 | 530 |
| `needs_manual` | 158 | 8 | 166 |
| `unsupported` | 14 | 0 | 14 |
| `static` (`assumed_static`) | 219 | 108 | 327 |
| `conditional` (`conditional_fragment`) | 2 | 0 | 2 |
| **Total** | **2,679** | **1,090** | **3,769** |

Each candidate talent with slots is represented in these slot buckets:
1,442 talents with slots (1,010 base + 432 DLC), and every slot has exactly one
status. The base subset is the frozen combined run filtered by the frozen
base-only talent id set; it accounts for all 2,679 base slots. DLC-only
`unsupported` is zero.

Sampled reasons by side:

| Reason | Base | DLC | Combined |
| --- | ---: | ---: | ---: |
| `no_transform_fit` | 360 | 87 | 447 |
| `conditional_value` | 46 | 14 | 60 |
| `ambiguous_composition` | 4 | 6 | 10 |
| `ambiguous_call` | 6 | 1 | 7 |
| `transform_unsupported` | 1 | 3 | 4 |
| `ambiguous_transform` | 1 | 0 | 1 |
| `stat_derived_arguments` | 1 | 0 | 1 |
| **Total** | **419** | **111** | **530** |

## Sampled slot shapes

Every sampled slot is assigned exactly one shape from the source expression at
the frozen `tformat` argument. The scanner mapped 341 of 364 sampled talents to
`newTalent` blocks and extracted their `info`/`tformat` expressions. Slots whose
talent could not be mapped are classified as `other` with reason
`source_unmapped`; they are not dropped.

| Shape | Base | DLC | Total | Driving recorded reasons |
| --- | ---: | ---: | ---: | --- |
| `accessor_return_unrecorded` | 254 | 48 | 302 | `no_transform_fit` 260, `conditional_value` 30, ambiguous variants 11, `stat_derived_arguments` 1 |
| `composite_arithmetic` | 103 | 38 | 141 | `no_transform_fit` 112, `conditional_value` 21, ambiguous variants 7, `transform_unsupported` 1 |
| `string_composition` | 40 | 9 | 49 | `no_transform_fit` 49 (`damDesc` 48, `tostring` 1) |
| `other` | 22 | 16 | 38 | `source_unmapped` 35, `source_expr_unresolved` 2, constant literal 1 |
| **Total** | **419** | **111** | **530** | |

Accessor/helper sub-callees (top): `getDuration` 52, `incStats.*` 16,
`getTalentLevelRaw` 15, `getTalentRadius` 13, `getPower` 10, `summonTime` 10,
`getChance` 7, `getDam` 7. Arithmetic tags (overlapping): multiply by 100
(`x * 100`, `100 * x`) 65, divide by a numeric constant 29, clamps
(`math.min`/`math.max`) 14, `100 - x` 5; 36 composite rows carry none of these
tags. String composition is almost entirely `damDesc(...)` (48); one
`tostring(weapon_stats)`.

## Template families

Family is inferred from the recorded call when present, otherwise from a
formula primitive visible in the source expression. The frozen phase-1 records
have `call: null` for 529 of 530 sampled slots, so most sampled slots cannot be
assigned a wiki template family from recorded data.

| Family | Base | DLC | Total |
| --- | ---: | ---: | ---: |
| `other` (no recorded call and no primitive in expression) | 383 | 106 | 489 |
| `gtl` (`getTalentLevel` / `getTalentLevelRaw`) | 32 | 4 | 36 |
| `ctmd` | 2 | 0 | 2 |
| `cts` | 1 | 1 | 2 |
| `ctstd` | 1 | 0 | 1 |
| **Total** | **419** | **111** | **530** |

The 489 `other` family values are a data limitation, not evidence that no
template applies. They are reported separately from shapes so they are not
double-counted. Capturing the primitive call for sampled slots would tighten
this table.

## `needs_manual` split

All 166 manual slots are missing only the template input `x`; no other manual
field occurs. Every slot has reason `no_contexts`, and every `x_candidate`
expression is `null` in the frozen artifact.

| Template | Field / cause | Base | DLC | Total |
| --- | --- | ---: | ---: | ---: |
| `cl` (`combatLimit`) | `x` / `no_contexts` | 82 | 4 | 86 |
| `cs` (`combatScale`) | `x` / `no_contexts` | 76 | 4 | 80 |
| **Total** | | **158** | **8** | **166** |

Manual slots are kept separate from the sampled shape table above.

## Top 20 talents by remaining gap

Remaining gap = sampled + manual slots. `static`, `conditional`, `ok`, and
`unsupported` slots are not counted here.

| Talent | Side | Sampled | Manual | Gap |
| --- | --- | ---: | ---: | ---: |
| `T_DESTROYER` | DLC | 10 | 0 | 10 |
| `T_WEAPON_MANIFOLD` | base | 10 | 0 | 10 |
| `T_SHIVGOROTH_FORM` | base | 6 | 0 | 6 |
| `T_SWALLOW` | base | 0 | 6 | 6 |
| `T_PURGING_TRAP` | base | 5 | 0 | 5 |
| `T_SHADOW_MAGES` | base | 4 | 1 | 5 |
| `T_SHADOW_WARRIORS` | base | 5 | 0 | 5 |
| `T_SHIV_LORD` | base | 5 | 0 | 5 |
| `T_TRAP_MASTERY` | base | 3 | 2 | 5 |
| `T_ANOMALY_TEMPORAL_STORM` | base | 0 | 4 | 4 |
| `T_CALL_SHADOWS` | base | 4 | 0 | 4 |
| `T_DEEPROCK_FORM` | base | 4 | 0 | 4 |
| `T_DOOMED_FOR_ETERNITY` | base | 4 | 0 | 4 |
| `T_FOLD_WARP` | base | 4 | 0 | 4 |
| `T_PSIBLADES` | base | 4 | 0 | 4 |
| `T_SPLIT` | DLC | 4 | 0 | 4 |
| `T_STATIC_FIELD` | base | 0 | 4 | 4 |
| `T_TRICK_SHOT` | DLC | 4 | 0 | 4 |
| `T_CHARGE_LEECH` | base | 3 | 0 | 3 |
| `T_CUNNING_TOOLS` | base | 3 | 0 | 3 |

## Top 10 repeated shapes

Counts are sampled slots. Family and recorded reason are shown so the repeated
shape is actionable; the `other` rows carry the precise unclassified reason.

| Shape | Family | Reason | Slots |
| --- | --- | --- | ---: |
| `accessor_return_unrecorded` | `other` | `no_transform_fit` and others | 285 |
| `composite_arithmetic` | `other` | `no_transform_fit` and others | 117 |
| `string_composition` | `other` | `no_transform_fit` (`damDesc`) | 49 |
| `other` | `other` | `source_unmapped` | 35 |
| `composite_arithmetic` | `gtl` | `no_transform_fit` / conditional | 20 |
| `accessor_return_unrecorded` | `gtl` | `no_transform_fit` / conditional | 16 |
| `composite_arithmetic` | `ctmd` | `no_transform_fit` | 2 |
| `other` | `other` | `source_expr_unresolved` | 2 |
| `accessor_return_unrecorded` | `cts` | `no_transform_fit` | 1 |
| `composite_arithmetic` | `cts` | `no_transform_fit` | 1 |

Remaining tie-count rows (`composite_arithmetic|ctstd` 1,
`other|other|constant_literal` 1) are included in the shape table totals but
fall outside the top-10 cut.

## Recommended next fixes

At most three, ordered by evidence. No guessed formulas and no broad grammar
widening are proposed; each fix must fail closed and preserve every existing
`ok`, `static`, and `conditional` slot.

1. **In progress (card B2): capture `gtl`-family accessor returns.**
   Narrowed scope: 36 slots (base 32, DLC 4), the complete `gtl` template
   family (16 `accessor_return_unrecorded` + 20 `composite_arithmetic` slots
   whose source expression uses `getTalentLevel` or `getTalentLevelRaw`). The
   engine exposes both:
   `game/engines/default/engine/interface/ActorTalents.lua:906`
   (`getTalentLevelRaw`) and
   `game/engines/default/engine/interface/ActorTalents.lua:913`
   (`getTalentLevel`). The other 286 `accessor_return_unrecorded` slots are not
   publishable through this path: 285 have family `other` and 1 (`T_PRECISE_STRIKES:2`)
   has family `cts` only because its recorded call is a primitive, while the
   `tformat` argument is a talent-local `getCrit` return. None exposes a
   mappable template at the argument, so B2 stays on the family that already
   maps.
   Risk: keep a closed allowlist, retain provenance per slot, and fail closed
   when a return is not captured.

2. **Add allowlisted arithmetic post-transforms around recorded primitives.**
   Estimated 141 slots (base 103, DLC 38); the high-yield subset is
   multiply/divide scaling (89 slots: 65 multiply-by-100, 24 division by a
   numeric constant without a multiply-by-100). Primitive definitions are
   `game/modules/tome/class/interface/Combat.lua:1544`
   (`combatTalentScale`), `Combat.lua:1606` (`combatTalentLimit`),
   `Combat.lua:1505` (`combatScale`), and `Combat.lua:1521` (`combatLimit`).
   Risk: operation order and rounding must match the source expression; adding
   a transform can silently change existing `ok` slots. Add transforms one at a
   time, re-verify the full context grid, and keep the sampled reason when no
   recorded primitive exists.

3. **Recover the missing `x` input for manual `cl`/`cs` slots from source.**
   Estimated up to 166 slots (base 158, DLC 8; `cl` 86, `cs` 80). Every one is
   `x` with reason `no_contexts`, so a source-expression candidate can be
   attempted without inventing values. The primitives are
   `Combat.lua:1521` (`combatLimit`) and `Combat.lua:1505` (`combatScale`).
   Risk: `x` can be stat-derived or context-dependent; if the candidate does
   not reproduce every recorded context, leave the slot manual. Do not use this
   to bypass the `stat_derived_arguments` guard.

`string_composition` (`damDesc`, 49 slots) is not recommended next: it produces
engine-formatted display text rather than a numeric scaling input, so recording
it would not directly produce wiki scaling parameters.

## Publishable now vs needs more work

Publishable now (subject to the existing review rules):

- `ok` 2,730 slots with engine-validated template fragments.
- `static` 327 slots that are fixed text under `assumed_static` (publish as
  fixed values, not as scaling templates).
- `conditional` 2 slots under `conditional_fragment` (publish only with the
  condition called out).

Total 3,059 slots.

Needs more work:

- `sampled` 530 slots (shape table above).
- `needs_manual` 166 slots (all missing `x`).
- `unsupported` 14 slots (base only; no DLC unsupported slots).

Total 710 slots.

## Buckets that could not be fully classified

- `other` shape: 38 sampled slots. Of these, 35 slots come from 23 talents whose
  `newTalent` block was not mapped by the scanner (`source_unmapped`); 2 slots
  have an out-of-range `tformat` argument index (`T_AMPLIFICATION:2`,
  `T_VENOMOUS_STRIKE:3`); 1 slot resolves to the constant literal `(2)`
  (`T_EARTHEN_MISSILES:0`). All 38 still have exactly one shape (`other`) and
  one precise reason.
- Template family: 489 sampled slots are `other` because the frozen record has
  no `call` and the source expression contains no recognizable primitive. This
  is reported as a classification limitation, not as a content bucket.
- No sampled slot is missing a shape; the 530 shape rows sum to the sampled
  total.

## Reproduce

```sh
python3 -c 'import json; d=json.load(open("/tmp/opencode/next-phase-2/final-dlc-sha256.json")); [print(v + "  " + k) for k, v in d.items()]' | sha256sum -c -
python3 /tmp/opencode/ts3-b1-frozen/classify_frozen.py
```

`scan.py` reads the pinned source tree and the frozen phase-1 records.
`classify_frozen.py` re-derives every count in this report and writes the
scratch JSON summarized above. Neither writes to git.
