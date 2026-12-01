# Recovery plan: raising correlated-slot coverage

Status: increments 1, 2a and 2b are implemented and measured (see
[Implementation status](#implementation-status)); 3–6 are design only. Every
count below was produced from the artifact described in [Sample](#sample);
projections are labelled as such.

## Sample

```sh
TOME_ROOT=/home/glenn/code/t-engine4-worktrees/tome-1.7.6 \
  python3 backend/tools/extract_talent_scaling.py extract \
  --all --limit 300 --detail full \
  --out backend/talent_scaling/.artifacts/recovery-sample
```

(Artifacts are gitignored and were not committed.)

| | value |
|---|---:|
| candidates | 301 |
| rendered / rendered_partial / excluded / failed | 132 / 168 / 1 / 0 |
| slots | 747 |
| correlated / sampled / static | 422 / 307 / 18 |
| correlated fraction | 56.49% (full index: 52.2%) |
| parity | 7,795 / 7,795 |
| contexts per talent | 24–28 (median 26) |

Sampled slots by reason code:

| reason | slots |
|---|---:|
| `no_transform_fit` | 107 |
| `assumed_static` | 59 |
| `transform_unsupported` | 50 |
| `ambiguous_call` | 34 |
| `ambiguous_transform` | 28 |
| `context_variant` | 13 |
| `conditional_value` | 8 |
| `ambiguous_span` | 6 |
| `text_variant` | 2 |

`no_transform_fit` and `conditional_value` are the same detection failure: no
recorded call plus an allowed transform reproduces the value. The two codes
differ only in whether *every* context recorded at least one call
(`backend/talent_scaling/record.py:717-720`); `conditional_value` means some
context recorded no call at all, so there is nothing to match against.

## What the `no_transform_fit` slots actually are

The extractor records `tformat` arguments exactly (`formats[ctx].args` and
`args_exact`), so the missing piece is never the displayed number — it is the
provenance of that number. Inspecting the `info` function of a stratified
sample (every 7th of the 107 slots, 16 slots) gives four shapes:

| shape | sample | example |
|---|---:|---|
| display argument comes from an accessor/helper whose return value is not recorded | 10 | `T_ACID_SPLASH` uses `self:getTalentRadius(t)` (`game/modules/tome/data/talents/gifts/mucus.lua:149`) while the only recorded call is `combatTalentMindDamage` from `getDamage`; `T_DISPLACEMENT_SHIELD` uses `self:getShieldAmount(...)` (`.../spells/conveyance.lua:314`) |
| composite arithmetic over a recorded primitive | 3 | `10 + self:combatTalentMindDamage(t, 5, 200) / 10` (`.../gifts/malleable-body.lua:21`); `math.ceil(bonus * factor)` (`.../spells/necrosis.lua:21`); `120+self:getCun()+self:getDex()` (`.../misc/objects.lua:662`) |
| string composition (`%s`, concatenation) | 1 | `tformat(self:getTalentLevelRaw(t), descs)` (`.../cunning/artifice.lua:151`) |
| no `info` function found at the definition site | 2 | `T_CALL_SHADOWS` (`.../cursed/shadows.lua:339`) |

Two further measured sub-facts matter:

- **Stubbed randomness.** The description bootstrap replaces `rng.avg` with
  `(min + max) / 2` and logs an error (`backend/lua/tip/engine.lua:56-60`);
  real `rng.avg` is a C function. `T_ANOMALY_*` durations come from
  `math.ceil(rng.avg(dam / 2, dam, 3))`
  (`.../chronomancy/anomalies.lua:44-47`), so the sampled value is a bootstrap
  approximation, not the in-game number. 13 sampled slots belong to
  `T_ANOMALY_*` talents; 9 of them are `no_transform_fit` (the stubbed-rng
  path) and 4 are deterministic scales such as `duration/2`.
- **`damDesc` is not a transform.** `damDesc` only scales when the actor is
  dazed/stunned/invisible-penalised (`game/modules/tome/data/talents.lua:100`),
  so on the probe's dummy actor it is identity. It must not be modelled as a
  factor.

`assumed_static` (59) is a different problem: the value is constant on every
discovery axis but staticness is not proven. It is not a provenance failure and
is not addressed below.

## Ranked increments

Ordered by measured gain per unit of risk. Gains are slot counts in this
sample; a percentage-point change assumes the sample's 747-slot denominator.

### 1. Collapse duplicate observations before candidate intersection (+30, zero semantic risk)

Measured: 30 of the 34 `ambiguous_call` slots have candidate calls that are
**the same call** — identical `fn`, identical `args`, identical `result_exact`,
different `ordinal`. Only 4 slots have two genuinely different call signatures
(`T_BULLSEYE:2`, `T_CALL_OF_THE_OOZE:0`, `T_CORROSIVE_MIST:1`, `T_CRUSADE:3`).

Cause: each context is rendered twice — once instrumented, once plain
(`backend/talent_scaling/lua/probe.lua:173-208`, invoked together at
`:259-262`) — so every call is recorded twice with different ordinals.
Example: `T_AMPLIFICATION:1` cites `combatTalentScale` ordinals 1 and 3 with the
same `["T_AMPLIFICATION", 0.15, 0.5, 0.75]` and the same result.

Implementation: in `record.py`, canonicalise observations per context by
`(fn, args, result_exact)` before the candidate intersection, keeping the lowest
ordinal. The losing candidates are not alternative explanations, so nothing is
discarded. No engine behaviour is involved.

Test: unit test that a slot with two identical observations resolves to one
candidate; regression check that the 4 distinct-signature slots stay sampled.

Projected: 422 → 452 of 747 (56.49% → 60.5%).

### 2. Constant outer scales and fractional-level disambiguation (+78, low risk with two guards)

#### 2a. Constant outer scale (+50 measured, one factor level-dependent)

All 50 `transform_unsupported` slots report a ratio to a recorded call that is
identical in every context (`reason_detail: "constant 0.5x transform is outside
the supported set"`); where exactly one call carries that ratio the slot names
it, otherwise the call is left unnamed (`record.py:692-706`). Factors observed:
0.5 (7), 1.5 (7), 5 (6), 0.2, 3, 0.25 (3 each), 0.333333 and 0.166667 (2), then
single cases including 30, 25, 0.44843 and 1.00272.

These are real source arithmetic:

- `T_AGONY` displays `maxDamage/duration` (`.../cursed/punishments.lua:303`) and
  `maxDamage * (duration + 1) / 2` (`:306`) — 0.2x and 3x for the fixed
  duration 5.
- `T_ANOMALY_TEMPORAL_STORM` displays `duration/2` where
  `duration = combatScale(...)/2` (`.../chronomancy/anomalies.lua:1020-1026`) —
  0.25x.
- `T_CORROSIVE_NATURE` scales by `math.min(5, level)^0.5/2.23`
  (`.../gifts/corrosive-blades.lua:67`), which is exactly the observed 0.44843x
  for level 1 and 1.00272x for level 5 — ugly constants are still exact
  constants, so a "nice rational" filter would be wrong.

Proposal: extend `TRANSFORMS` in `backend/talent_scaling/record.py:38-52` with a
computed `scale:<factor>` transform, accepted only when the factor is identical
in *every* context (relative tolerance `EPSILON`) and the call is the unique fit.
Record the factor and its evidence in the annotation; do not round it.

Two guards are required before this is safe:

1. **Player-level axis.** `T_DIRGE_INTONER` is 1.65x because the talent
   multiplies by `(1 + (1 + self.level)/40)`
   (`.../celestial/dirge.lua:275`). 1.65 is constant on the current grid only
   because `player.level` never varies; in game it changes with level. Add a
   discovery axis that varies `player.level` (e.g. 1/10/25/50). A factor that
   moves along that axis is marked `depends_on: ["player_level"]` and stays
   `sampled`. This alone protects 1.65x and any other level-scaled offset.
2. **Stress contexts.** A constant ratio cannot distinguish `value * k` from
   `min(call, cap)` when the cap never binds. Add one or two extreme contexts
   (spellpower/mindpower/physical power 1000) and reject any factor that breaks
   there, marking it `clamped` rather than emitting a scale.

#### 2b. Fractional talent levels (+28 projected)

All 28 `ambiguous_transform` slots are a single `combatTalentScale` call where
`floor` and `round` both fit; 27 have exactly that pair, one (`T_DIRGE_ACOLYTE:2`)
has four candidates. The measured maximum fractional part over all contexts is
0.369, so no existing context straddles 0.5.

The fix is a context, not a heuristic: `combatTalentScale` interpolates with
`power = 0.5` by default (`game/modules/tome/class/interface/Combat.lua:1544-1560`),
so half-levels land between the integer-level values. Evaluating that formula
with the recorded call arguments predicts that levels 1.5/2.5/3.5/4.5 separate
floor from round for **28 of 28** slots (e.g. `T_ARCANE_EYE`, args
`["T_ARCANE_EYE", 5, 9]`, evaluates to 6.881 at level 2.5: floor 6, round 7).
This is a prediction from the engine formula, not a measurement; it must be
confirmed by rerunning the sample with the new contexts.

Implementation: add `effective_level` 1.5/2.5/3.5/4.5 to
`build_targeted_contexts` in `backend/talent_scaling/cli.py:247` (or to the
discovery grid). The 20-context cap (`cli.py:247`) must be raised or the new
contexts must displace lower-value axes; check the runtime delta.

Projected: 2a +50 and 2b +28; with increment 1, 422 → 530 of 747
(56.49% → 70.9%). Without increment 1, 500/747 (66.9%). 2a's 50 assumes the
level axis only destabilises 1.65x; if more factors move, the gain drops
accordingly.

### 3. Observe the display path: accessors and helpers (+~9 pp projected)

This is the "helper chain" item. Measured shape (see the table above): in the
16-slot sample, 10 slots display a value returned by a method that the probe
does not observe at all — `getTalentRadius`, `getShieldAmount`,
`getShieldStrength`, `getEfficiency`, `t:_getDur`, `t.getHeal`, `t.getMana`,
`getAnomalyDuration`. The recorded primitives are siblings of the displayed
value, not its source.

The exact, non-fitted way to close this is observation, not inference:

1. Define a whitelist of display-path accessors/helpers
   (`getTalentLevel`, `getTalentLevelRaw`, `getTalentRadius`, `getTalentRange`,
   `getShieldAmount`, `getShieldStrength`, `getEfficiency`, `getCun`,
   `getDex`, `getStr`, `getWil`, `getCon`, `getMag`, `combatSpellpower`,
   `combatMindpower`, `combatPhysicalpower`, …).
2. Wrap each on the probe actor with a transparent recorder: record
   `(fn, args, result)` on a call stack, then `return result` unchanged. This
   satisfies the existing rule that observation wrappers must never proxy the
   value; the previous entries already record `getTalentLevel` reads this way.
3. Attribute a slot to the innermost recorded frame that equals the exact
   `tformat` argument under an allowed transform, and keep the enclosing stack
   as `chain`/`evidence` — so the annotation can say "displayed = the return of
   `getShieldAmount`, which itself consumed `combatTalentSpellDamage`".
4. Composite arithmetic is **not** recovered: `10 + primitive/10`
   (`malleable-body.lua:21`) or `120 + cun + dex` (`objects.lua:662`) have no
   single observed frame. They stay `sampled` with a precise reason
   (`composite_arithmetic`).

Expected gain is a projection, not a measurement: ~10/16 of `no_transform_fit`
≈ 66 slots ≈ 9 pp of this sample. It cannot be measured until the wrappers
exist, because the sample only tells us what is displayed, not which wrapper
returned it.

Risk: engine semantics live in the wrappers we observe (e.g. shield mastery
multipliers). Recording the return value is exact; re-deriving it would not be.
The wrapper must be inert — same return value, same type, no extra arguments.

Test: for every observed wrapper, a Lua spec that the recorded result is
identical (`==` and type) to the unwrapped call; a fixture talent whose display
argument is a raw accessor (e.g. `T_ACID_SPLASH`) must become `correlated` with
the accessor named; composite fixtures must remain `sampled`.

### 4. Differential text diff (verification tool, indirect gain)

Differential rendering is not a source of new attributions; it is the cheapest
way to *prove* one. Render two contexts that differ in a single input and diff
the rendered text. If exactly one span changes, that span's slot is confirmed
for that axis, and the axis is confirmed to feed it. If a span that "should"
change does not, the candidate attribution is wrong.

Use it for three specific gaps measured here:

- `ambiguous_span` (6) and `text_variant` (2): spans located by sentinel are not
  unique or move between contexts; a diff confirms which occurrence belongs to
  which argument.
- `context_variant` (13): 7 slots vanish in at least one context and 6 text
  slots are missing in one; diffing the contexts shows whether the value is
  gated by a talent-level threshold rather than by a transform.
- `conditional_value` (8): e.g. `T_BALANCE` is `math.min`/scale over level
  (`.../psionic/solipsism.lua:68`), `T_DAGGER_BLOCK` is `120+cun+dex`. A diff
  per-axis confirms which inputs actually move the slot before any annotation is
  attempted.

Implementation surface: a small comparison utility over
`texts.record` in the existing `--detail full` artifact; no probe changes. Test
strategy: a fixture where the same text appears twice must not be resolved by
occurrence order, only by a confirmed single-span diff.

### 5. Referenced-talent render state (+ up to 35, gated by engine work)

Measured: 35 sampled slots see a `ref-*` context, 32 carry non-empty
`depends_on`; 22 of those are `no_transform_fit`, 7 `transform_unsupported`.
`T_CALL_OF_THE_OOZE:0` is the clearest case: it calls
`self:callTalent(self.T_MITOSIS, "getMax")` inside a `math.min(...)`
(`.../gifts/ooze.lua:181`), and `T_BOULDER_ROCK` /
`T_MOUNTAINHEWN` are built entirely from `callTalent` returns
(`.../spells/deeprock.lua:46-54`).

Three current limits were confirmed in `cli.py`:

- at most 4 referenced talents are varied (`cli.py:297`);
- each reference is set alone (`context["talents"] = {ref: level}`,
  `cli.py:302`) so two references can never vary together;
- the targeted pass is capped at 20 contexts (`cli.py:247`), so reference
  contexts displace other axes.

Proposal: allow references to be combined (pairs for the 2–3 most-used
references), and let a reference's level axis join the discovery grid instead
of the capped targeted pass. Expected gain cannot be projected honestly until
the reference call graph is measured; treat it as the follow-up to increment 3,
because a referenced helper also needs the same observation wrappers.

### 6. Composite/computed display: keep `sampled` (no gain, honest bound)

From the sample shapes, the following are **out of scope for `correlated`** and
should keep a specific reason code rather than being forced:

- string composition (`%s` with `descs`, name substitution): 1/16 of the
  `no_transform_fit` sample, plus the tinker tool lists.
- multi-source arithmetic without a single observed frame
  (`10 + primitive/10`, `120 + cun + dex`): 3/16.
- values whose source is a bootstrap stub rather than engine state:
  `T_ANOMALY_*` durations via `rng.avg` (`backend/lua/tip/engine.lua:56-60`,
  `.../chronomancy/anomalies.lua:44-47`), 9 slots in this sample.

Recommended reason codes: `composite_arithmetic`, `string_composition`,
`stubbed_rng`. The point is that these are *documented* limits of the render
harness, not extractor failures; a wiki annotation would be wrong for the rng
ones because the displayed value is not what the game shows.

## Recommended first increment

Implement increments 1 and 2b, then 2a.

1. **Duplicate-call collapse** — 30 slots, no engine semantics touched, no new
   contexts, and it removes noise from every later measurement.
2. **Fractional effective levels** — 28 slots, one context-axis change,
   predicted to resolve all 28 from the engine formula; measure after the fact.
3. **Constant outer scale** — 50 slots, gated on the player-level axis and the
   stress context; without both guards it would annotate 1.65x as a constant.

Together they move the sample from 56.5% to ~70.9% correlated, and they are the
three changes with no dependence on new observation wrappers. Increment 3
(display-path observation) is next but needs its own design pass because it
changes what the probe records.

## Open measurements

- Exact yield of the fractional-level contexts (predicted 28/28, not measured).
- Number of constant factors that break under the player-level axis or the
  stress context (1.65x expected; the rest unknown).
- Yield of display-path observation; ~10/16 of `no_transform_fit` is an
  estimate from source inspection.
- Whether reference-pair contexts are worth their context budget.
- Whether `assumed_static` (59) can be proven static with a stress context
  rather than a wider grid; not addressed here.

## Implementation status

Increments 1, 2a and 2b are implemented and measured. Increments 3–6 remain
design only.

| measurement | plan sample (747 slots) | after 1 + 2a + 2b |
| --- | ---: | ---: |
| correlated | 422 (56.5%) | 523 (70.0%) |
| sampled | 307 | 206 |
| `ambiguous_call` | 34 | 3 |
| `ambiguous_transform` | 28 | 1 |
| `transform_unsupported` | 50 | 0 on this sample |
| `no_transform_fit` | 107 | 115 |

The projected 70.9% is close to the measured 70.0%; the difference is the 1.65x
factor that the player-level axis correctly rejects (and the handful of slots
that moved from `ambiguous_*` into `no_transform_fit`).

Full index (`--all`, 2,800 slots): correlated 1,462 (52.2%) -> 1,852 (66.1%);
parity 26,927 -> 36,287; runtime 86 s -> 158 s; a repeated `--limit 300` run is
byte-identical. Details in `docs/full-index-report.md` section 9 and
`docs/phase1-measurement.md`.

Adjudicated 12-talent set: attribution precision stays 1.0000 (20/20), recall
0.4643 -> 0.6429 (18/28); the five new matches and the ten remaining misses are
listed in `docs/phase1-measurement.md`.

Implementation notes that future increments must preserve:

- `_dedupe_calls` collapses by `(fn, args, result)` per context and keeps the
  lowest ordinal; the surviving ordinal is what the annotation reports.
- A constant ratio is only promoted when exactly one call carries it; if two
  distinct calls share the ratio the slot stays `transform_unsupported`.
- `scale:` names use a small rational when the measured factor is one
  (`scale:1/12`, `scale:3/2`), otherwise 12 significant digits. The factor is
  always the measured value, never a rounded guess.
- The player-level and stress contexts are load-bearing: removing them would
  re-promote level-scaled factors (1.65x) and would let clamps look like scales.

### Constant additive offsets (measured)

`record.py` now accepts a second measured outer arithmetic: `offset:<n>`,
applied as `value + n` and spelled with the same rational form as `scale:`
(`offset:8`, `offset:-2`, `offset:1/2`). It is promoted only when exactly one
recorded call has the same `arg_value - result` in every context (within
`EPSILON`); scale is attempted first, so a call with a constant ratio keeps
`scale:`. Two calls sharing one offset stay `transform_unsupported` with the
call unnamed. `validate.py` maps fixture chains such as `+8`, `- 2`, and
`+ 0.5` onto these names.

Diagnosis of the 38 sampled slots whose displayed value already equals a
recorded call/observation result in every context: offsets promoted none of
them. The dominant cause (22) is an integer-valued observation result where
`identity`, `floor`, `ceil`, and `round` all fit, so the candidate set is not
unique; the rest are six slots with no single call surviving per-context
dedupe/intersection, four `ambiguous_span`, four `context_variant`, one
`ambiguous_call`, and one `ambiguous_transform`. None is an additive-offset
gap, so their behaviour is unchanged.

Measured results for this increment: on the limit-300 sample the correlated
count rises to 541 / 747 (72.4%, up from 528); the full index reaches
1,953 / 2,800 (69.8%, up from 1,877), with 751 sampled, 96 static, and parity
36,287. The offsets cover 73 slots over 20 distinct names, most commonly
`offset:10` (16), `offset:5` (12), and `offset:30` (8). Full-index runtime is
146.8 s (151.9 s wall). The adjudicated 12-talent set is unchanged: attribution
precision 1.0000 (20/20), status precision 0.9000 (18/20), recall 0.6429
(18/28). `T_APPLY_POISON`:2/:4 remain `no_transform_fit`: they need scale plus
offset composition (affine), which stays out of scope by the no-fitting rule. A
repeat run was byte-identical.

### Increment 3 delivered: observation frames (measured)

Increment 3 was implemented as a two-part change: the trace harness now records
`depth`/`parent` on every observation and also observes `getTalentRadius` /
`getTalentRange`; the recorder may attribute a slot to an observation frame when
no primitive call yields a unique candidate (`call.kind` is `observation`).

Measured on the same sample and full index:

| measurement | after increment 1 | after increment 3 |
| --- | ---: | ---: |
| sample correlated | 523 / 747 (70.0%) | 528 / 747 (70.7%) |
| full index correlated | 1,852 / 2,800 (66.1%) | 1,877 / 2,800 (67.0%) |
| adjudicated recall | 18 / 28 | 18 / 28 |
| attribution precision | 20 / 20 | 20 / 20 |

Gain is +25 slots at index scale, not the projected ~9 pp. The projection was
wrong about the class: the sampled helper slots are mostly arithmetic *around* an
accessor (`10 + primitive/10`, `math.ceil(bonus * factor)`, `120 + cun + dex`) or
call file-local helpers that cannot be wrapped (`getShieldStrength`,
`getEfficiency` are file-locals in
`game/modules/tome/data/talents/psionic/absorption.lua:21,26`). Only 25 slots
display an accessor return directly; the top observed functions are
`getTalentLevel` (14), `getTalentMastery` (5), `getTalentLevelRaw` (3),
`getTalentRadius` (2), `getTalentRange` (1).

Consequence: recovering the rest of `no_transform_fit` needs expression
composition, which is fitting unless the composition is itself observed. That
stays out of scope, so the next lever is not more observation.

Known limitation: a fixture expression that names an accessor only as an
argument to another call (for example,
`combatTalentWeaponDamage(..., self:getTalentLevel(...))`) can now accept an
observation attribution for that inner accessor; this loosens attribution
precision checks but cannot flip a measured result.

### Conditional scale annotations (structured only)

Two measured scales depend on runtime state the tooltip baseline does not
carry: `T_ARMOUR_TRAINING`'s `scale:3/2` needs a heavy body armour (massive
doubles the factor; light or none give zero), and `T_TRAINED_REACTIONS`'
`scale:12` assumes 0% fatigue. `backend/talent_scaling/conditions.py` attaches a
hand-reviewed `conditions` list (`kind`, `detail`, `evidence`) to matching
slots. The marker is structured data; the rendered `texts` are unchanged.
