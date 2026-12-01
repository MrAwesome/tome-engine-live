# Phase 1 full-index report

Status: measured
Date: 2026-12-01
Branch: `ts-p1-fullindex` (base `dc70f11`)
Engine: `tome-1.7.6` (`624a67329fe2ad440c5b344785a9c73fcf22ae63`)
Source root: `/home/glenn/code/t-engine4-worktrees/tome-1.7.6`
Scope: base game only; official DLC not loaded.

All counts below come from `manifest.json`, `coverage.jsonl`, and `phase1.jsonl`
under `backend/talent_scaling/.artifacts/`. Byte sizes are filesystem sizes of
those artifacts. No estimate is mixed into a measured row.

## 1. Candidate enumeration and reconciliation

| Measure | Count |
| --- | ---: |
| `ActorTalents.talents_def` entries | 1,582 |
| Visible | 1,040 |
| Not visible | 542 |
| Explicit excluded rows (`T_ATTACK`) | 1 |
| Candidates in the run | 1,041 |

Not-visible reasons:

| Reason | Count |
| --- | ---: |
| `category_hidden` | 454 |
| `hidden_always` | 64 |
| `hidden` | 23 |
| `blacklist` | 1 |
| **Total** | **542** |

Excluded row: `T_ATTACK`, status `excluded`, reason `hidden_always`,
detail `first pass does not apply the T_ATTACK carve-out`.

Reconciliation from the manifest:

```text
candidate_count 1041
  = rendered 420
  + rendered_partial 620
  + excluded 1
  + failed 0
```

`coverage_rows` is 1,041 and `status_total` is 1,041; the manifest reports
`reconciled: true`. Every one of the 1,041 `candidate_ids` is present in
`coverage.jsonl` (no missing id; 1,041 unique coverage rows).

## 2. Coverage status and slots

Coverage status counts:

| Status | Count |
| --- | ---: |
| `rendered` | 420 |
| `rendered_partial` | 620 |
| `excluded` | 1 |
| `failed` | 0 |
| `unsupported` | 0 |
| `unstable` | 0 |

Slot totals (2,800 slots found):

| Slot status | Count |
| --- | ---: |
| `correlated` | 1,462 |
| `sampled` | 1,242 |
| `static` | 96 |

Top sampled reason codes (all 1,242 sampled slots have a reason code; the
listed counts sum to 1,242):

| Reason code | Count |
| --- | ---: |
| `no_transform_fit` | 477 |
| `assumed_static` | 229 |
| `transform_unsupported` | 165 |
| `ambiguous_call` | 144 |
| `ambiguous_transform` | 119 |
| `conditional_value` | 48 |
| `ambiguous_span` | 29 |
| `context_variant` | 18 |
| `text_variant` | 13 |

Top resolved primitives, counted as the `call.fn` of correlated slots (the
listed counts sum to 1,462):

| Primitive | Count |
| --- | ---: |
| `combatTalentScale` | 474 |
| `combatTalentLimit` | 324 |
| `combatTalentSpellDamage` | 206 |
| `combatTalentWeaponDamage` | 144 |
| `combatTalentMindDamage` | 116 |
| `combatLimit` | 79 |
| `combatScale` | 54 |
| `combatTalentStatDamage` | 37 |
| `combatStatScale` | 11 |
| `combatTalentPhysicalDamage` | 10 |

Remaining primitives outside the top ten: `combatStatLimit` 3,
`combatTalentIntervalDamage` 2, `rescaleDamage` 2.

## 3. Parity and failures

Record-only parity: 26,927 attempted contexts, 26,927 matched. Talents with any
parity mismatch: 0 (no mismatched ids). The manifest `parity.mismatched` list is
empty.

Failures: 0. There are no failed coverage rows and no rendered record carries an
error string, so there are no error strings to list.

## 4. Resolution distribution

Per-talent correlated-slot distribution across 1,040 rendered talents:

| Correlated slots in talent | Talents |
| --- | ---: |
| 0 | 228 |
| 1 | 394 |
| 2-3 | 377 |
| 4+ | 41 |

Talents with at least one dynamic (non-`static`) slot: 1,010. Of those, 390
talents have every dynamic slot correlated. The other 30 rendered talents have
no dynamic slots at all.

## 5. Runtime and artifacts

Run 1 (gate run, `--detail summary`):

- Manifest `runtime.duration_seconds`: 86.248 s.
- Wall clock from `/usr/bin/time`: 91.29 s.
- Per rendered talent: 82.9 ms (86.248 s / 1,040); per candidate 82.9 ms
  (86.248 s / 1,041).

| Artifact | Bytes | MiB |
| --- | ---: | ---: |
| `phase1.jsonl` | 14,815,803 | 14.13 |
| `contexts.jsonl` | 23,013,146 | 21.95 |
| `coverage.jsonl` | 272,828 | 0.26 |
| `manifest.json` | 43,680 | 0.04 |
| **Total** | **38,145,457** | **36.38** |

Manifest hashes (SHA-256):

- `phase1.jsonl`: `c10183e8b983450ff3f822389ec31625e28a6a6e50b84e92a6ab1a1787684bcc`
- `contexts.jsonl`: `f99d4356bec45430edc0b3578d224ae3cd2c8d9eef653de5acf6d454d9f1eee0`
- `coverage.jsonl`: `9cac1c73012b18ae0cabb0c545bae63680ca996396777b4fd36d486b852a1252`

### Full-detail cost

Run 2 rendered the first 40 visible ids with `--detail full`: 41 candidates,
24 `rendered`, 16 `rendered_partial`, 1 excluded; 51 correlated / 24 sampled /
2 static slots; parity 1,039/1,039. Its artifacts:

| Artifact | Bytes |
| --- | ---: |
| `phase1.jsonl` | 2,885,557 |
| `contexts.jsonl` | 889,157 |
| `coverage.jsonl` | 10,796 |
| `manifest.json` | 8,231 |
| **Total** | **3,793,741** |

The matching 40-talent summary baseline (`fullindex-smoke`) has
`phase1.jsonl` 428,263 bytes and the same 889,157-byte `contexts.jsonl`. The
measured per-talent `phase1.jsonl` factor is therefore
2,885,557 / 428,263 = **6.7378**.

Projection, applying that factor to the full-index summary artifact and leaving
`contexts.jsonl`, `coverage.jsonl`, and the manifest at their measured size:

| Projected full-detail artifact | Bytes | MiB |
| --- | ---: | ---: |
| `phase1.jsonl` | 99,826,144 | 95.20 |
| `contexts.jsonl` (unchanged) | 23,013,146 | 21.95 |
| `coverage.jsonl` (unchanged) | 272,828 | 0.26 |
| `manifest.json` (approx., unchanged) | 43,680 | 0.04 |
| **Total** | **123,155,798** | **117.45** |

This projection assumes the per-talent detail overhead measured on the first 40
talents holds for the whole index. Run 2 itself did not render the full index.

## 6. Determinism

Run 3 (`--limit 25`, summary) produced 26 coverage rows: 16 rendered, 9
rendered_partial, 1 excluded; 43 correlated / 17 sampled / 2 static slots; parity
647/647.

Comparison with run 1, restricted to the run 3 ids:

- Sorted `coverage.jsonl` rows are byte-identical: **yes**, 26/26 rows.
- Per-talent slot status lists (`slot_id`, `status`, `reason_code`) are
  identical for all 25 rendered ids.
- Differing ids: **none**.

The subset check above is separate from the full-run repeat described next.

### Reproducibility

- **Subset (25 talents):** byte-identical across runs.
- **Full-run coverage and slots:** reproducible. A second complete `--all` run
  produced the same coverage rows and slot status as the committed report run.
- **Full-run rendered text:** not byte-identical. The second `--all` run differed
  from the committed run in 7 `phase1.jsonl` records: `T_ARCANE_COMBAT`,
  `T_CUNNING_TOOLS`, `T_INTRICATE_TOOLS`, `T_MASTER_ARTIFICER`, `T_MULTICASTER`,
  `T_ROGUE_S_TOOLS`, and `T_THROWING_KNIVES`. Only rendered list order differs;
  these are tinker talent lists whose ordering is order-nondeterministic (Phase 0
  finding: `docs/assumptions-and-open-questions.md` §Nondeterminism; see also the
  root `AGENTS.md` note on 13 tinker-related lists). A full run is therefore not
  byte-identical.
- **Adjudication:** `--all` artifacts are `phase1.jsonl` plus `contexts.jsonl`;
  `adjudicate` reads `phase0.jsonl`, the explicit-`--talent` artifact layout, so
  an `--all` directory is not directly adjudicable.

## 7. Gate verdict versus proposal §8.4

Only measured values are used. The gate as a whole cannot be declared met.

| Criterion | Measured result | Verdict |
| --- | --- | --- |
| Record-only wrapper full-text parity | 26,927/26,927 contexts matched; 1,040/1,040 rendered candidates | Met on the measured base-game render set. The literal 1,845 indexed descriptions are not this set, because DLC is not loaded. |
| Adjudicated attribution precision at index scale | Not measured | Not measurable at index scale: no independent adjudication exists for 1,845 (or 1,040) talents. |
| Adjudicated attribution recall at index scale | Not measured | Not measurable for the same reason. |
| Slot detection | 1,462/2,800 slots correlated = 52.2% | Reported, but not the §8.4 measurement. §8.4 calls for at least 90% on the adjudicated 10-talent set; this index-scale correlated fraction is not that adjudicated recall. |
| Shadow-trace full-text equality | Not measured | No verdict. |
| Proxy leak rate | Not measured | No verdict. |
| Deterministic output | 25-talent repeat byte-identical; full repeat differed in rendered list order for 7 tinker records only | Met for the 25-talent subset. A full run is not byte-identical; coverage rows and slot status match (§6 Reproducibility). |

Overall: parity and subset determinism are measured and pass. The gate cannot be
closed because attribution precision/recall at index scale are not measurable
without independent adjudication; shadow tracing and proxy leak rate were not
measured, and a full repeat is not byte-identical (§6 Reproducibility).

## 8. Not measured

- DLC talents (source worktree has no official DLC loaded; base game only).
- Full-detail extraction at full-index scale (projected from the 40-talent run).
- Independent adjudication at index scale, and therefore adjudicated precision
  and recall for the 1,040 rendered / 1,845 indexed talents.
- Byte-identical full-index output: a second complete run matched coverage rows
  and slot status but 7 tinker records differed in rendered list order (§6
  Reproducibility).
- Shadow-trace equality and proxy leak rate.
- CPU and memory profiling beyond total runtime.

## 9. Recovery increment 1 (rerun)

Date: 2026-12-01. Measured on branch `ts-recovery-1` (base `6c42ed1`) after
`docs/recovery-plan.md` increments 1, 2a and 2b:

- duplicate observations collapsed by `(fn, args, result)` before the candidate
  intersection;
- four half talent levels (`effective-1.5/2.5/3.5/4.5`) added to the discovery
  grid;
- a single call with a constant argument/result ratio becomes an explicit
  `scale:<factor>` transform instead of `transform_unsupported`;
- player-level and stress axes added so a level-scaled or clamped factor cannot
  masquerade as a constant.

| measure | original run | increment 1 |
| --- | ---: | ---: |
| discovery contexts per talent | 24 | 33 |
| slots | 2,800 | 2,800 |
| correlated | 1,462 (52.2%) | 1,852 (66.1%) |
| sampled | 1,242 | 852 |
| static | 96 | 96 |
| record-only parity | 26,927 / 26,927 | 36,287 / 36,287 |
| runtime (manifest / wall clock) | 86 s | 153.3 s / 158 s |
| `transform_unsupported` | 96 | 10 |
| `ambiguous_call` | 144 | 6 |
| `ambiguous_transform` | 119 | 4 |

Sampled reasons after the increment:

| reason | slots |
|---|---:|
| `no_transform_fit` | 498 |
| `assumed_static` | 224 |
| `conditional_value` | 50 |
| `ambiguous_span` | 29 |
| `context_variant` | 18 |
| `text_variant` | 13 |
| `transform_unsupported` | 10 |
| `ambiguous_call` | 6 |
| `ambiguous_transform` | 4 |

Scale transforms are used by 152 slots with 43 distinct factors. The most common
are `1/2`, `3/2`, `5`, `1/5`, `3`, `1/4`, `1/3` and `1/6`.

Guards behaved as intended on the evidence available:

- `T_DIRGE_INTONER` (factor `(1 + (1 + self.level)/40)`,
  `game/modules/tome/data/talents/celestial/dirge.lua:275`) was
  `transform_unsupported` before and is `no_transform_fit` now: the player-level
  axis shows the factor is not constant, so it is not annotated as one.
- `T_ARMOUR_TRAINING` slots 1/3 become `scale:3/2`, matching
  `combatTalentScale(...) * t.ArmorEffect(self, t)` with heavy armour
  (`.../techniques/combat-training.lua:53,59`).
- `T_AGONY` slots become `scale:1/5` and `scale:3`, matching
  `maxDamage/duration` and `maxDamage * (duration + 1) / 2` with duration 5
  (`.../cursed/punishments.lua:303,306`).
- `T_ANOMALY_TEMPORAL_STORM` becomes `scale:1/4` and `scale:1/2`, matching
  `duration/2` where `duration = combatScale(...)/2`
  (`.../chronomancy/anomalies.lua:1019-1026`).

Determinism: a repeated `--limit 300` run produced a byte-identical
`phase1.jsonl` (sorted `pairs` is now the default for `--all`).

Remaining `transform_unsupported` (10 slots) are cases where two distinct calls
share the same constant ratio, so the scale is exact but the call cannot be
named. Remaining `ambiguous_*` (10 slots) are calls with genuinely different
arguments that coincide on the displayed value.

Cost: about +67 s of measured render time (manifest 153.3 s) for +37% contexts
and +390 correlated slots. Trimming the
stress contexts would recover roughly 10 s but would weaken the clamp guard.

## 10. Observation-frame attribution (rerun)

Date: 2026-12-01. Adds `depth`/`parent` to recorded observations, observes
`getTalentRadius`/`getTalentRange`, and lets a slot be attributed to an
observation frame (`call.kind = "observation"`) when no primitive call is unique.

| measure | increment 1 | increment 3 |
| --- | ---: | ---: |
| correlated | 1,852 (66.1%) | 1,877 (67.0%) |
| sampled | 852 | 827 |
| static | 96 | 96 |
| record-only parity | 36,287 / 36,287 | 36,287 / 36,287 |
| runtime | 153.3 s | 151.2 s |
| observation-attributed slots | 0 | 25 |

All 25 observation attributions are correlated, so no precision cost is paid for
them. Attribution is only used when the primitive source is not unique; the
reachable set is small because most remaining helper slots wrap an accessor in
arithmetic, and `getShieldStrength`/`getEfficiency` are file-locals
(`.../psionic/absorption.lua:21,26`) that cannot be observed from the actor.

Adjudicated 12-talent set is unchanged: precision 1.0000 (20/20), status
precision 0.9000 (18/20), recall 0.6429 (18/28). Repeated `--limit 300` run was
byte-identical.
