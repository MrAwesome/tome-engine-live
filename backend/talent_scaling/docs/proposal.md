# Proposal: Talent Scaling Extraction

Status: accepted project direction
Owner: repository maintainer; the individual owner and integration-owner delegate must be
recorded in the task board before Phase 1
Target repo: `tome-engine-live`
Primary output: wiki-ready scaling annotations for the official ToME wiki
Artifacts: private; not published as a public dataset

## 1. Summary

Build an offline extraction tool that renders selected ToME talent descriptions through
the live engine, identifies dynamic/scaling slots in the text, and produces private,
versioned artifacts plus wiki-ready scaling annotations containing:

- talent metadata and availability
- template text with stable placeholders
- the full context grid used for discovery and validation
- sampled raw, transformed, and rendered values
- a versioned structured expression when one can be recovered
- evidence, assumptions, validation, warnings, and reasons for unresolved slots
- a wiki projection only where verified against actual templates

The primary consumer is the official ToME wiki maintenance effort. Generated data stays
private; only curated formula/template updates are applied to the wiki. Existing HTTP,
worker, and frontend contracts do not change.

First-pass scope and current assumptions are tracked in
[`render-scope.md`](render-scope.md) and
[`assumptions-and-open-questions.md`](assumptions-and-open-questions.md).

The implementation is two-track:

1. **Safe baseline:** record calls to known outer scaling primitives and correlate their
   results with formatted text. No proxy values enter engine code.
2. **Shadow tracing:** optionally return one `Scalar` proxy from selected outer primitives
   to recover composite expressions. This is gated behind a Phase 0 feasibility test and
   must fall back to the safe baseline when it fails.

Static Lua analysis and LLM analysis are supporting tools only. They are never the source
of truth.

## 2. Review-driven constraints

The first draft assumed Lua table proxies could propagate through arbitrary talent code.
They cannot:

- mixed table/number comparisons raise errors in LuaJIT
- `__eq` is not called for table-vs-number equality
- tables are always truthy, so `if scalar then` takes the wrong branch silently
- `math.*` C functions reject table arguments
- `tonumber`, `#`, and some coercions are not number-compatible

Real code includes `if dam <= 0`, `if tl <= 0`, `math.max(0, ...)`, and
`math.sqrt(self:getTalentLevel(t) / 5)`.

Therefore:

- do **not** return a proxy from `getTalentLevel`, `getTalentLevelRaw`, or
  `player:combat*` accessors
- observation-only wrappers are allowed when they return the exact original plain value
- do **not** let a proxy enter nested engine arithmetic
- prefer call recording and differential discovery as the baseline
- treat proxy tracing as an experiment that must prove full-text equivalence
- mark formulas that hold inputs constant as `validated_under_assumptions`

## 3. Goals

1. Produce deterministic, versioned private artifacts for selected talents.
2. Generate wiki-ready scaling annotations and update suggestions for the official wiki.
3. Cover the base game and official DLCs whenever the source and templates are available.
4. Identify every slot detected under the published context grid.
5. Recover expressions only where execution evidence supports them.
6. Validate text, values, formatting, and wiki projection against real engine output.
7. Provide sampled fallbacks for unresolved, conditional, or unsupported slots.
8. Keep extraction outside the runtime request path and outside shared renderer files.
9. Make the output consumable without requiring the wiki maintainer to run ToME.
10. Be explicit about unmodeled inputs, conditional text, and version-scoped identity.

## 4. Non-goals

- No changes to `/talents`, `/builder/*`, the worker protocol, or frontend types.
- No public artifact release; artifacts are private working data for wiki updates.
- No closed-form formula guarantee for every slot.
- No complete model of equipment, temporary effects, or arbitrary addons.
- No LLM-generated formula in the published artifact without execution validation.
- No claim that a finite grid proves a value is static in all possible contexts.
- No replacement for manual wiki review of complex or custom formulas.

## 5. Terminology

- **Dynamic slot**: a description location whose text/value can vary with context.
- **Scaling slot**: an ordered/numeric dynamic slot.
- **Scaling value**: the rendered value for one context.
- **Scaling expression**: the structured computation for a slot.
- **Scaling family**: a wiki function family (`cS`, `cTS`, `cTL`, `cTWD`, etc.).
- **Context**: all semantic inputs used to render a description.
- **Render state**: the subset the probe applies directly to `game.player` and related
  engine state.
- **Request projection**: the subset that can pass through the runtime request normalizer.
- **Trace key**: a callsite/occurrence fallback key used across contexts.
- **Slot key**: the consumer-facing stable key, version-scoped.
- **Placeholder id**: the literal token embedded in `description`.
- **Content fingerprint**: hash of static structure and neighboring text, not values.
- **Value fingerprint**: hash of sampled values, for change detection only.
- **Evidence**: `traced`, `fitted`, `sampled`, or `none`.
- **Validation**: whether text, expression, and formatting reproduce engine output.
- **Stability**: `stable`, `conditional`, `nondeterministic`, or `version_specific`.

## 6. Deliverables

### 6.1 Code layout

Use an importable backend package plus a thin CLI. Do not scaffold empty modules before
their phase.

```text
backend/talent_scaling/
  __init__.py
  cli.py
  probe.py                  # JSON-lines client, chunking, timeouts, retries
  contexts.py               # context definitions, render-state projection
  schema.py                 # versioned dataclasses / JSON schema
  record.py                 # call and formatting records
  correlate.py              # slot <-> call correlation
  validate.py               # text/formatting validation
  report.py                 # wiki-ready annotations + update suggestions
  lua/
    probe.lua               # long-lived engine process
    trace.lua               # safe call recorder
    format_record.lua       # tformat argument recorder + format probing
    tests/trace_spec.lua    # Lua stub tests
backend/tools/
  extract_talent_scaling.py # CLI shim
```

Phase 2 additions:

```text
backend/talent_scaling/shadow.py
backend/talent_scaling/lua/shadow_trace.lua
```

Phase 3 additions:

```text
backend/talent_scaling/fit.py
backend/talent_scaling/diff.py
```

### 6.2 Tests and fixtures

```text
backend/test_talent_scaling.py          # Python + fake-probe tests
backend/fixtures/scaling/               # small reviewed .json goldens
backend/fixtures/scaling/fake-probe.json
backend/fixtures/scaling/contexts.json
backend/talent_scaling/docs/            # project docs, not generated output
```

Full generated artifacts remain private working data outside git. The wiki-facing output
is generated from them but reviewed before publication.

### 6.3 Artifact layout

Phase 1:

```text
manifest.json
schema.json
contexts.json
talents.jsonl
samples.jsonl
coverage.jsonl           # one row per candidate: rendered/excluded/failed/...
excluded.jsonl           # filtered convenience view of coverage exclusions
unstable.jsonl          # if any known-nondeterministic talents are excluded
wiki_updates.jsonl      # per-talent/slot wiki annotation suggestions
wiki_report.md          # human review summary, changed/unchanged/unresolved
LICENSE
checksums.txt
```

Phase 3 additions:

```text
slot_map.json
```

## 7. Location and runtime

The extractor depends on engine internals, `tome_descriptions.lua`, `Combat.lua`, and the
generated runtime tree. It belongs next to the backend, not in the request path.

It must not modify:

- `backend/server.py`
- `backend/lua/worker.lua`
- `backend/lua/tome_descriptions.lua`
- shared frontend state or types

Runtime policy:

- Use `backend/.runtime-scaling` by default; add it to `.gitignore`.
- Rebuild it for each run or validate it against source hashes. Version strings alone do
  not detect source changes.
- Never mutate a runtime owned by a running server.
- Phase 0 may duplicate runtime setup locally.
- **Phase 1 prerequisite:** a separate integration-owner commit extracts shared runtime
  preparation from `backend/server.py` into `backend/runtime.py` with an optional
  `runtime_dir` argument. The extractor itself must not modify service behavior or shared
  renderer files. If the helper commit is not landed, Phase 1 uses a local implementation
  plus a parity test against `prepare_runtime()`.
- `detect_version()` must fail closed if module source is missing; do not silently fall
  back to a default for published artifacts.
- Add `--luajit`.
- Engine tests use `TOME_ENGINE_TESTS=1`, matching existing practice.

### 7.1 T-Engine source dependency and fork policy

No fork of `t-engine4` is required.

- The extractor reads the T-Engine/ToME/DLC source tree through `TOME_ROOT`.
- Default source for this project is the read-only worktree at
  `/home/glenn/code/t-engine4-worktrees/tome-1.7.6`, detached at tag `tome-1.7.6`
  (commit `624a67329f`).
- The generated `backend/.runtime-scaling` tree contains symlinks, not copies.
- All instrumentation, correlation, fitting, schema, and wiki-report code lives in
  `tome-engine-live`.
- Engine-dependent code is loaded by the probe and observed at runtime; it is not edited.
- DLCs are included by pointing at the same source tree containing `game/addons`. The
  1.7.6 worktree starts with `game/addons/.keep` only; add official DLC content through a
  documented overlay and record its hashes.
- The artifact manifest records the ToME version, T-Engine version, source revision, and
  per-DLC content hashes.

Rules for avoiding a fork:

- If engine behavior needs to be observed, add observation-only wrappers in the tool.
- If an upstream change breaks an assumption, add a compatibility layer in the tool first.
- If an upstream hook is genuinely necessary, propose it upstream or carry a minimal
  patch series in a separate, clearly versioned integration branch. Do not make the wiki
  maintenance workflow depend on a long-lived fork.
- Pin the source revision per release so results are reproducible without vendoring the
  engine.

This keeps the wiki project's code here and treats the engine as a read-only dependency.

## 8. Phase 0 feasibility gate

Do not start Phase 1 until this gate passes.

### 8.1 Prototype

Build a small probe that:

1. loads the engine once
2. records calls to selected outer primitives
3. records `tformat`/`string.format` arguments and final text
4. probes each format argument with a sentinel to identify its exact text span
5. infers simple transforms
6. renders 10 representative talents
7. optionally runs the Scalar proxy experiment

Representative set:

- direct `combatTalentScale`
- helper-chain scaling
- executable composite (`cursed/slaughter.lua` hate multiplier or equivalent)
- `combatTalentWeaponDamage` with `t2`
- damage family (`cTMD`/`cTPD`)
- paradox/resource-dependent
- word slot (`Small`/`Big`)
- conditional/level-gated text
- `math.max`/`math.ceil` around scaling
- multiple scaling calls in one sentence

Do not use `getStrikingStyle` as the composite example; it is inert in this harness because
`isTalentActive` is hardcoded false.

### 8.2 Hand-adjudicated expectations

Before running, write expected results for the 10 talents:

- expected dynamic slots
- expected call/expression
- expected transform chain
- expected display tokens

Measure **attribution precision**, not just slot recall.

### 8.3 Measurements

- slots found by safe call recording
- slots found by differential discovery
- slots where shadow tracing yields a candidate
- wrong attributions in the adjudicated set
- proxy leakage by failure type
- marker/sentinel collisions
- record-only wrapper full-text parity over the whole index
- instrumented-vs-uninstrumented full-text equality for shadow tracing
- two-run determinism
- runtime and memory per talent/context

### 8.4 Go/no-go thresholds

Provisional, confirmed at the gate:

- record-only wrapper full-text parity: 100% of 1,845 indexed descriptions
- adjudicated attribution precision: 100% on the 10-talent set
- slot detection: at least 90% on the adjudicated set
- shadow-trace full-text equality: 100% for any talent where shadow tracing is accepted
- proxy leak rate: below 5% to keep shadow tracing in Phase 2
- deterministic output: identical across two runs

The whole-index parity check must be non-vacuous: run the recorded pass with a distinct
cache namespace/context key from the plain pass, and assert that every included talent
produced a `t.info` render event. A cached plain render returning before the recorders run
does not count as parity. Static/string-only descriptions legitimately produce no call or
format records; assert a nonzero record count for the run, not for every talent.

If shadow tracing fails, drop it from v1 and ship safe baseline + sampled data.

## 9. Engine harness

### 9.1 Probe protocol

`probe.lua` loads the engine once and speaks JSON lines over stdin/stdout.

Protocol contract:

- `protocol_version`
- ops: `hello`, `extract`, `canary`, `shutdown`
- bounded chunk: talents × contexts per request, capped response bytes
- `chunk_id` for idempotent retries
- startup timeout, per-request timeout, kill/cleanup behavior
- stdout protocol-only; stderr logs
- restart probe and retry a chunk on a canary failure
- stream per-chunk results; do not retain the full artifact in Lua
- cache namespace format: `<instrumented|plain>:<run_id>:<context_id>`

### 9.2 Rendering path

Use `tome_descriptions.describe()` in character mode with explicit render states.

- override `tip.util.multiDiff` only if needed for differential discovery
- wrap selected player methods after engine load
- patch formatting only inside the `t.info(player, t)` call
- restore all patches and wrapper state on every path
- instrument only the description call, not `range`, `cooldown`, `cost`, or `use_speed`

Do not use marker-based instrumentation in legacy range mode or `show_points`; those paths
need concrete values for `multiDiff` and point formatting. Render discrete contexts.

### 9.3 Cache isolation

`tome_descriptions` cache keys do not include instrumentation mode. The extractor must:

- use a distinct process per run
- use unique context keys with instrumented/plain prefixes
- or disable/replace the cache for extraction
- never share cache entries with the server process

## 10. Contexts

Contexts are first-class and have three representations.

### 10.1 Semantic context

`contexts.json` contains the full semantic context:

- `context_id`
- target talent raw/effective levels
- referenced talent levels
- category masteries
- raw `player` fields
- derived powers/saves/crit/resists/damage increases
- resource accessor values
- character level, campaign, difficulty, size, rank
- known talents/categories
- equipment/effect/global flags, including unmodeled ones
- full context hash

### 10.2 Render state

The probe applies the semantic context directly to `game.player` and related engine
state, saving and restoring:

- `player.talents`
- `player.talents_types`
- `player.talents_types_mastery`
- `player` stat/derived fields
- resource fields used by the accessor wrappers
- known-category sets
- any test-only predicate overrides

Target raw/effective level and target category mastery are request options, not render
state. `describe_internal` overwrites and restores the target talent's level and the target
category's mastery. Pass those as `raw_level`/`effective_level`/`mastery`; use render state
only for non-target entries.

This is necessary because the runtime request API only applies target talent levels,
target mastery, `player`, and `derived`; it does not apply referenced talents, known
categories, or non-target masteries.

### 10.3 Request projection

A subset of contexts also round-trips through the runtime request normalizer. Add a test
for that subset only. Do not claim the full semantic context round-trips.

### 10.4 Axes

Use one-factor-at-a-time around a baseline, not a full cross product. Phase 1 fixes the
baseline at 24 contexts:

- 1 baseline context
- effective talent level 1, 3, 5 (3)
- raw talent level 0, 1, 5 (3)
- target mastery 1.0, 1.3 (2)
- each of `str`, `dex`, `mag`, `wil`, `cun`, `con` at 10 and 100, one stat at a time,
  with derived powers pinned (12)
- physical, spell, and mind power at 100 (3)

Phase 1 then adds up to 20 targeted contexts per talent for dependencies discovered in
pass one:

- resource pairs up to 8 (`paradox`/`max_paradox`, `psi`/`max_psi`, `steam`,
  `shield_block`, etc.)
- referenced talents 0 and 5 for up to 4 discovered referenced talents
- damage increase, crit, or resist axes when discovered (up to 3)
- character level when discovered (1)

Validation uses up to 12 contexts drawn from the defining points:

- effective level 1 and 5
- stat 10 and 100
- mastery 1.0 and 1.3 where mastery affects the result
- power 100 for damage families
- one interior point for each variable
- one resource change for each resource used

Use a two-pass model:

1. baseline grid
2. targeted contexts for dependencies discovered in pass one

Both passes are included in `contexts.json` and the context hash.

Observation-only wrappers may record reads of `getTalentLevel`, `getTalentLevelRaw`,
`getStat`, `player:combat*`, and similar accessors. They must return the exact original
plain value and must not change types or behavior. This is how pass one discovers
referenced talents, powers, resources, and damage-increase dependencies without proxies.

Do not use `tip.raw_resources` as the player resource list; it contains talent cost-field
names. Use accessor-backed resource values.

Legacy 9-context spoiler mode is not the extraction context model; it cannot distinguish
stats because legacy `getStat` returns `stat_power` for every stat.

## 11. Safe baseline: call recording + correlation

### 11.1 Call recorder

Wrap selected outer primitives only. Wrappers:

- unwrap scalar-like values to plain numbers
- call the original function
- record function name, concrete arguments, defaults, result, caller location, ordinal
- serialize only JSON-safe arguments (`t` becomes talent id)
- return a plain number

Do not return proxies from `getTalentLevel`, `getTalentLevelRaw`, or `player:combat*`
accessors. Observation-only wrappers are allowed and required for dependency discovery:
they record the read but return the exact original plain value, preserving type and
behavior.

Initial hook set:

- `combatScale`, `combatStatScale`, `combatTalentScale`
- `combatLimit`, `combatStatLimit`, `combatTalentLimit`
- `combatTalentPhysicalDamage`, `combatTalentSpellDamage`,
  `combatTalentMindDamage`, `combatTalentSteamDamage`, `combatTalentStatDamage`
- `combatTalentWeaponDamage`
- `combatTalentIntervalDamage`
- `rescaleDamage`, `rescaleCombatStats` as wrappers
- `damDesc` as a numeric observer for damage-increase behavior

`combatStatTalentIntervalDamage` calls `self[stat](self)` and is explicitly unsupported in
Phase 1 unless those accessors are modeled.

Discover hooks dynamically after all DLC superloads. `combatMLSteamDamage` is object-only,
not a talent primitive; do not use it as an example.

### 11.2 Formatting recorder and probing

Patch `string.tformat` (not all of `string.format`) where possible. Record:

- format string after `_t`
- argument values
- final formatted text
- caller location

For each numeric argument, re-format once with a unique sentinel to identify its exact
text span. This is the primary directive-to-argument mapping. It handles `%d`, `%0.2f`,
`%+d`, `%02d`, `%s`, `%%`, and padding without proxies.

English-only extraction is an explicit assumption. Locale argument reordering is not
claimed beyond English.

### 11.3 Transform inference

Formatting arguments are often transformed (`floor`, `ceil`, `×100`, `damDesc`). Infer a
small exact transform set across contexts:

- identity
- multiply/divide by 10, 100, 1000
- `floor`, `ceil`, `round`
- negation
- `damDesc` only when damage increase is held at 0 and the damage type is carried in the
  transform node

Accept only a unique exact transform. If multiple candidates fit, emit `ambiguous_fit` or
`no_trace`, not `traced`.

### 11.4 Correlation rules

A primitive call may be attributed to a slot only if:

- the formatted argument's text span is uniquely identified
- the call result plus transform reproduces the argument across all discovery contexts
- no other call matches the same value/transform
- the call's source/occurence is consistent across contexts

If the first argument is the rendered talent table, emit `var effective_talent_level`
with the rendered talent id. If it is numeric, record it as `unresolved_input` unless it
uniquely matches a context axis by differential analysis. Never emit a frozen constant for
a numeric first argument.

Record `rendered_talent_id`/`alt_talent_id`; `render_talent` may render a different id for
poisons, traps, manifold, jumpgate, and alt talent types.

`damDesc` applies `combatGetDamageIncrease` and can split damage types. Phase 1 either
models it as a typed transform with the damage type, or holds damage increase at 0 and
records that assumption. It is not treated as a plain unary wrapper.

### 11.5 Differential discovery

Render uninstrumented descriptions across contexts and diff text structure.

- varying tokens become slots
- static text remains static
- text variants are detected as text slots
- clauses that appear/disappear become variants/segments
- audit visible numeric literals as `static_values`

A finite grid cannot prove staticness. Record every unmarked visible numeric literal with
`assumed_static` and the grid hash. Restrict the audit to text nodes, not HTML attributes,
colors, or IDs.

### 11.6 Slot identity

Every dynamic slot has:

- `slot_key`: `talent_id + ":" + first8hex(sha256(canonical_json({
  talent_id, variant_id, trace_key, placeholder_ordinal, kind,
  normalized_static_prefix, normalized_static_suffix })))`
- `display_id`: human-readable `T_STUN:0`
- `placeholder_id`: literal placeholder `@@<slot_key>@@`
- `ordinal`: display order
- `trace_key`: `talent_id + ":" + first8hex(sha256(canonical_json({
  callsite_stack, occurrence, argument_role, fallback_text_span, variant_id })))`;
  tail-call ambiguity uses the text-span/render-order fallback by default
- `content_fingerprint`: `sha256(canonical_json({ talent_id, variant_id, kind,
  normalized_static_neighborhood, trace_key }))`
- `value_fingerprint`: `sha256(canonical_json([{context_id, token}, ...]))`, change
  detection only

`description` uses `placeholder_id`, not the ordinal. `slots[].placeholder_id` maps it
back. `slot_key` is stable within an artifact and intended to be mappable across releases;
it is not a guarantee across arbitrary upstream rewrites. Freeze and test these hash inputs
before implementing `slot_map.json`.

## 12. Shadow tracing: optional composite recovery

This is Phase 2, not a v1 dependency.

Scope:

- wrap only outer primitives
- return one `Scalar` after the real function has returned
- never pass a Scalar into a nested engine primitive
- support limited arithmetic and selected math wrappers
- instrument only `t.info`

Known limitations:

- mixed comparisons raise errors
- equality does not invoke metamethods
- `if scalar then` is always true
- C math functions reject tables
- `tonumber`, `#`, and some coercions are not number-compatible

If a render hits a proxy-related error or differs from the uninstrumented text, discard
the trace for that talent/context and fall back.

Formatting:

- parse final format directives
- use per-argument unique sentinels
- verify each appears exactly once
- handle `%d` truncation, flags, width, `%s`, `%%`, `..`, `tostring`
- restore formatter on all paths
- use inert markers `@@...@@`, not `{{...}}`

Full-text equivalence:

1. replace markers with concrete values
2. render uninstrumented
3. compare full description byte-for-byte
4. compare slot values and formatting

Failure invalidates the trace for that context.

## 13. Expression model

### 13.1 Versioned AST

The AST is the source of truth. It has a fixed vocabulary and explicit variables.

```json
{
  "ast_version": 1,
  "op": "call",
  "name": "combatTalentScale",
  "args": [
    { "op": "var", "name": "effective_talent_level", "talent": "T_STUN" },
    { "op": "const", "value": 75 },
    { "op": "const", "value": 107 },
    { "op": "const", "value": 0.5 },
    { "op": "const", "value": 0 },
    { "op": "const", "value": 0 },
    { "op": "const", "value": false }
  ],
  "arg_names": ["t", "low", "high", "power", "add", "shift", "raw"],
  "rendered_talent_id": "T_STUN"
}
```

Node types:

- `const`
- `var` (`effective_talent_level`, `raw_talent_level`, `stat:dex`, `power:spell`,
  `resource:paradox`, `character_level`, `max_life`, etc.)
- `call` with primitive metadata and ordered args
- `add`, `sub`, `mul`, `div`, `pow`, `neg`
- `floor`, `ceil`, `round`, `min`, `max`, `clamp`
- comparisons: `eq`, `ne`, `lt`, `lte`, `gt`, `gte`
- logical: `and`, `or`, `not`
- `when` for conditional/piecewise formulas
- `seq` only if later necessary

Variant `when` expressions use the same versioned condition nodes, not an ad-hoc DSL.

Rounding that changes the value belongs in the AST. Display formatting is separate.

### 13.2 Evaluability

Phase 1 emits `evaluable: false` unless the artifact also contains:

- JSON schema
- primitive library
- reference evaluator
- test vectors

Phase 2 adds those. Schema validation must reject `evaluable: true` without them.

### 13.3 Primitive library

The primitive library records:

- function name and version
- argument names and defaults
- clamps and `"log"` power behavior
- mastery curve behavior
- wiki projection status
- reference evaluator behavior

### 13.4 Composite and conditional formulas

Composite slots use expression trees. A formula that changes by context uses `when` nodes
or separate variants; differing ASTs are never silently merged.

### 13.5 Description variants

The artifact represents conditional/level-gated descriptions with:

- talent `stability`
- `canonical_context_id`
- `variants[]`: `{variant_id, when, context_ids, description, placeholders, slots,
  static_values, validation, warnings}`

If Phase 1 cannot model variants, conditional talents are marked and not presented as a
single canonical template.

### 13.6 Dual rendering (deferred)

Under consideration; not a Phase 1 commitment.

The same slot should eventually render in more than one format: the wiki
scaling template (`{{cts|1|7|0.75}}`), a tometips-style value list, or a LaTeX
formula. The expression node above is the shared source; each format is a
serialiser.

The formats need different inputs:

| Output | Needs | Source |
| --- | --- | --- |
| wiki template | call name, arguments, transform | this project (static) |
| tometips values | a character context (talent level, powers, stats) | the runtime service's render path |
| LaTeX | the same expression node | this project (static) |

Tometips values are a property of an assumed character, not of the formula, so
they are not produced by evaluating the template here. The `tome-engine-live`
service already renders descriptions for a supplied character; a future
frontend can request numeric output from it and swap the span by placeholder
id. The extractor's measured `arg_values` then serve as a regression check: the
runtime's value for the same slot and context should match.

Prerequisites, when it is taken up:

- one slot identity shared by both renderers (`#slot{TALENT:ordinal}`);
- the template mapping in `docs/wiki-templates.md`;
- a frontend contract for "values for slot X under context Y".

An evaluator is not required. It becomes useful only if numeric output is
needed without a live engine.

## 14. Validation and confidence

### 14.1 Separate evidence, validation, assumptions

Evidence:

- `traced`
- `fitted`
- `sampled`
- `none`

Validation:

- `text`: pass/fail/not_run
- `execution`: pass/fail/not_run
- `formatting`: pass/fail/not_run
- `status`: `validated`, `text_validated`, `validated_under_assumptions`, `partial`,
  `not_run`, `failed`

Stability:

- `stable`
- `conditional`
- `nondeterministic`
- `version_specific`

Phase 1 has no reference evaluator, so `execution` is `not_run` and the strongest status
is `text_validated` (safe baseline) or `text_validated` for shadow traces with full-text
equality. Do not use `traced_validated` until Phase 2.

### 14.2 Witness rule

A formula is `validated` only if every AST variable was varied independently at least
twice and the formula reproduced engine output.

Otherwise emit `validated_under_assumptions` with:

- held-constant variables
- their values
- tested context IDs
- warning code

Pin derived powers/saves/crit in `derived` when isolating a stat, or the stat change will
also change powers.

### 14.3 Validation layers

1. **Trace:** expression came from a call trace for this slot.
2. **Text:** record-only wrappers leave text byte-identical; shadow traces equal
   uninstrumented text after marker replacement. This is a talent/variant/context
   property, not per-slot.
3. **Execution:** AST evaluation matches raw values; Phase 2.
4. **Formatting:** applying transforms and display format produces the exact token.

Store grid ID, context IDs, tolerance, max error, evaluator version, and bounded failures.

### 14.4 Reasons

- `no_trace`
- `conditional`
- `equipment`
- `engine_global`
- `nondeterministic`
- `render_error`
- `proxy_leak`
- `ambiguous_fit`
- `insufficient_context`
- `addon_unsupported`
- `unresolved_input`
- `unknown`

Every dynamic slot has a status and a reason when not validated.

## 15. Fallback fitting (Phase 3)

- fit against raw values, not formatted text
- use formatted text as interval constraints
- require at least three talent levels and two stat/power levels
- exact match at defining points
- holdout contexts not used for fitting
- reject ambiguous candidates
- report free parameters, candidates, residuals
- `fitted` never overrides `traced`
- restrict v1 fitting to `cTS`, `stat-scale`, `cTL`, `cTWD`
- do not fit damage families until powers are modeled
- do not fit composite sums/products

## 16. Wiki projection (Phase 1 verified subset, Phase 3 expansion)

Wiki text is the primary deliverable, but it is still a projection of the internal model.
Phase 1 emits wiki suggestions only for families whose Lua signatures and wiki templates
have been verified. Phase 3 expands coverage and adds old-vs-new review reports.

Known corrections:

- `cS`/`cL` take an initial `x` argument that is not the wiki display parameter
- `cTSpD` Lua third argument is `spellpower_override`, not `PM`/`CF`
- `cTL` Lua `mastery` controls curve points, not display mastery
- `cTPD`/`cTMD` depend on engine powers
- `combatTalentSteamDamage` lives in the Orcs superload
- `combatTalentScale` `power` may be `"log"`; `raw` matters
- `cTStD`/`cTID` do `dam^(1/1.04)` and then `rescaleDamage` (`^1.04`); the net transform,
  not both naively, is what matters
- `rescaleDamage` is still relevant for `cTPD`/`cTMD`

Until verified: `wiki.status: "none"` or `"unverified"`. Do not publish `"verified"` until
template checks and golden examples pass.

`wiki_updates.jsonl` is the review queue for wiki maintenance:

```json
{
  "talent_id": "T_STUN",
  "slot_key": "T_STUN:7c1e9a2b",
  "page": "Stun (talent)",
  "family": "cTS",
  "status": "verified",
  "old_wikitext": "{{cTS|70|100}}",
  "new_wikitext": "{{cTS|75|107}}",
  "supporting_contexts": ["t1", "t5"],
  "confidence": "validated",
  "notes": []
}
```

`wiki_report.md` summarizes changed, unchanged, unverified, and unresolved pages for
manual review.

Update 2026-12-02: template parameter order and house style are verified in
`docs/wiki-templates.md`. The first release exports a description with
`#slot{TALENT:ordinal}` placeholders plus a per-slot formula record. The
`old_wikitext` / `new_wikitext` pair and `status: "verified"` wait for a later
pass: page text comes from a local cache that is often years old, and the wiki
server is out of scope.

## 17. Artifact schema

### 17.1 Manifest

```json
{
  "schema": "tome.talent-scaling/1",
  "artifact_version": "0.1.0",
  "generator": {
    "name": "talent-scaling-extraction",
    "version": "0.1.0",
    "git_commit": "sha1:...",
    "dirty": false
  },
  "generated_at": "2026-01-01T00:00:00Z",
  "engine": {
    "tome_version": "x.y.z",
    "t_engine_version": "x.y.z",
    "source_revision": "sha256:...",
    "locale": "en",
    "dlcs": [
      {
        "addon_id": "orcs",
        "addon_key": "orcs-1.1.10",
        "short_name": "orcs",
        "dir_name": "tome-orcs",
        "addon_version": "1.1.10",
        "module_version": "1.7.4",
        "content_hash": "sha256:...",
        "load_index": 0
      }
    ],
    "identity": "sha256:..."
  },
  "contexts": {
    "ladder_version": 1,
    "count": 0,
    "hash": "sha256:..."
  },
  "selection": {
    "scope": "visible",
    "include_prodigies": false,
    "include_overrides": [],
    "predicate": "t.hide ~= true and t.hide ~= 'always' and not category.hide and not blacklist(t) and not inscription_variant(t) and not psi_mindslayer(t)",
    "hash": "sha256:...",
    "coverage_file": "coverage.jsonl",
    "excluded_file": "excluded.jsonl"
  },
  "counts": {
    "talents": {
      "candidates": 0,
      "rendered": 0,
      "rendered_partial": 0,
      "excluded": 0,
      "failed": 0,
      "unsupported": 0,
      "unstable": 0
    },
    "slots": { "total": 0, "traced": 0, "fitted": 0, "sampled": 0, "unresolved": 0 }
  },
  "files": [
    { "path": "schema.json", "sha256": "...", "bytes": 0 },
    { "path": "contexts.json", "sha256": "...", "bytes": 0 },
    { "path": "talents.jsonl", "sha256": "...", "bytes": 0 },
    { "path": "samples.jsonl", "sha256": "...", "bytes": 0 },
    { "path": "coverage.jsonl", "sha256": "...", "bytes": 0 },
    { "path": "excluded.jsonl", "sha256": "...", "bytes": 0 },
    { "path": "unstable.jsonl", "sha256": "...", "bytes": 0, "deterministic": false },
    { "path": "LICENSE", "sha256": "...", "bytes": 0 },
    { "path": "checksums.txt", "sha256": "...", "bytes": 0 }
  ],
  "license": "GPL-3.0-or-later"
}
```

`identity` is:

```text
sha256(canonical_json({
  tome_version,
  t_engine_version,
  source_revision,
  locale,
  dlcs: [{ addon_id, addon_key, addon_version, module_version, content_hash, load_index }]
}))
```

The exact algorithm and canonical input are frozen before Phase 1; test it against the
existing builder `EngineIdentity` fields (`version`, `dlcs`, `dlcHash`) and document any
compatibility alias.

### 17.2 Talent record

```json
{
  "id": "T_STUN",
  "name": "Stun",
  "category_id": "technique/...",
  "category_name": "...",
  "category_generic": false,
  "tier": 1,
  "points": 5,
  "is_prodigy": false,
  "is_inscription": false,
  "addon_id": null,
  "locale": "en",
  "description_format": "tome-html",
  "stability": "stable",
  "canonical_context_id": "baseline",
  "availability": {
    "hidden": false,
    "hidden_reasons": [],
    "selection_status": "included"
  },
  "description": "<p>Hits ... @@T_STUN:7c1e9a2b@@% ...</p>",
  "placeholders": [
    { "placeholder_id": "@@T_STUN:7c1e9a2b@@", "slot_key": "T_STUN:7c1e9a2b" }
  ],
  "variants": [],
  "slots": [
    {
      "slot_key": "T_STUN:7c1e9a2b",
      "display_id": "T_STUN:0",
      "ordinal": 0,
      "placeholder_id": "@@T_STUN:7c1e9a2b@@",
      "trace_key": "T_STUN:callsite-hash:0:arg2:fallback-hash",
      "content_fingerprint": "sha256:...",
      "value_fingerprint": "sha256:...",
      "kind": "talent",
      "rendered_talent_id": "T_STUN",
      "alt_talent_id": null,
      "value_type": "number",
      "unit": "percent",
      "scale": 1,
      "numeric_transforms": [
        { "mode": "ceil", "stage": "talent" }
      ],
      "format": {
        "directive": "%d",
        "rounding": { "mode": "truncate", "digits": 0, "stage": "formatter" }
      },
      "token_example": "75%",
      "evidence": "traced",
      "assumptions": [],
      "reason_code": null,
      "reason_detail": null,
      "validation": {
        "text": "pass",
        "execution": "not_run",
        "formatting": "pass",
        "status": "text_validated",
        "grid_id": "default-v1",
        "context_ids": ["t1", "t5"]
      },
      "scaling": {
        "ast_version": 1,
        "evaluable": false,
        "ast": { "op": "call", "name": "combatTalentScale", "args": [] },
        "free_vars": ["effective_talent_level"],
        "wiki": { "family": "cTS", "status": "none" }
      },
      "sample_context_ids": ["t1", "t5"],
      "warnings": []
    }
  ],
  "static_values": [
    {
      "text": "25%",
      "template_offset": 123,
      "occurrence": 0,
      "variant_id": "canonical",
      "status": "literal",
      "context_ids": ["t1", "t5"],
      "grid_hash": "sha256:...",
      "reason": "matched numeric literal outside slot"
    }
  ],
  "warnings": []
}
```

Notes:

- `description` is authoritative for rendered text. Affixes live in the template; there is
  no separate prefix/suffix metadata to double-apply.
- `numeric_transforms` and `format.rounding` are ordered and separate. Example: raw
  `74.6` -> `ceil` -> `75` -> `%d` -> `75`; do not claim `%d` produced `75`.
- `token_example` and samples carry the exact rendered token.
- `static_values.status` is `literal` or `assumed_static`; `template_offset` is a UTF-8
  byte offset into `description` after placeholder insertion, with `occurrence` resolving
  duplicates.
- `evaluable` is false in Phase 1; `wiki.status` is `none`/`unverified`.
- `points` is the talent's point cap; `category_generic` comes from the category.
- `availability.hidden_reasons` is required for excluded/visible reporting.
- `reason_code`/`reason_detail` are required when `evidence` is `sampled`/`none` or when
  `validation.status` is `partial`, `not_run`, or `failed`. They are not required for
  `validated`, `validated_under_assumptions`, or Phase 1 `text_validated` slots.

### 17.3 Samples

`samples.jsonl` is canonical. Sort by `(talent_id, variant_id, slot_key, context_id)`.

```json
{
  "talent_id": "T_STUN",
  "variant_id": "canonical",
  "slot_key": "T_STUN:7c1e9a2b",
  "context_id": "t1",
  "raw": 74.6,
  "transformed": 75,
  "rounded": 75,
  "token": "75%"
}
```

Talent records carry only `sample_context_ids`; do not duplicate full samples.

### 17.4 Variants, exclusions, warnings, unstable

```json
{
  "variant_id": "tl5",
  "when": { "op": "gte", "left": { "op": "var", "name": "effective_talent_level" }, "right": 5 },
  "context_ids": ["t5", "t6"],
  "description": "...",
  "placeholders": [],
  "slots": [],
  "static_values": [],
  "validation": {},
  "warnings": []
}
```

`coverage.jsonl` is canonical: one row per candidate, with `rendered`,
`rendered_partial`, `excluded`, `failed`, `unsupported`, or `unstable` status and a
reason code where needed.

```json
{
  "talent_id": "T_ATTACK",
  "name": "Attack",
  "source": "base",
  "dlc_id": null,
  "status": "excluded",
  "reason_code": "hidden_always",
  "reason_detail": "first pass does not apply the T_ATTACK carve-out",
  "description_rendered": false,
  "slot_count": 0,
  "resolved_slots": 0,
  "unresolved_slots": 0,
  "warnings": []
}
```

`excluded.jsonl` is a filtered convenience view of coverage rows with status
`excluded`:

```json
{ "id": "T_X", "reason": "hidden", "hidden_reasons": ["hide_always"], "selection_scope": "visible" }
```

Coverage counts must reconcile: `candidates = rendered + rendered_partial + excluded +
failed + unsupported + unstable`. See `render-scope.md`.

Warnings use `{ code, severity, message, context_id }`.

`unstable.jsonl` contains known nondeterministic talents excluded from the deterministic
release artifact:

```json
{
  "id": "T_EYE_OF_THE_TIGER",
  "reason_code": "nondeterministic",
  "reason_detail": "iteration order",
  "description": "...",
  "warnings": []
}
```

`checksums.txt` covers deterministic files only; the manifest lists `unstable.jsonl` with
`deterministic: false`.

### 17.5 Determinism

- sort all collections
- ordinals from final text offsets after placeholders are inserted
- strip timings, `generated_ms`, absolute paths, wall-clock time
- require `--generated-at` or `SOURCE_DATE_EPOCH` for release
- canonical JSON: UTF-8, LF, no BOM, final newline, `allow_nan=False`
- reuse `backend/cache.py` canonical JSON if suitable
- do not claim RNG seeding for engine code that has no seedable RNG; instead normalize or
  exclude known-nondeterministic descriptions
- known hash-order descriptions (`T_EYE_OF_THE_TIGER`, tinker lists) are normalized or
  moved to `unstable.jsonl`
- test two runs with different `PYTHONHASHSEED`; also repeat a Lua render twice
- `checksums.txt` covers deterministic files only; manifest records which files are
  deterministic

## 18. Availability and scope

Build availability from `ActorTalents.talents_def` or a controlled catalog call, not from
the `/talents` index, which lacks `hide`, `sourceKinds`, and addon origin.

Full supported predicate for later passes, matching builder catalog semantics plus the
explicit `T_ATTACK` carve-out:

```text
is_supported(t) =
  t.id == 'T_ATTACK'
  or (
    t.hide ~= true
    and t.hide ~= 'always'
    and not (talents_types_def[t.type[1]] and talents_types_def[t.type[1]].hide == true)
    and not blacklist_talent[t.id]
    and not (t.is_inscription and t.id:match('.+_[2-9]'))
    and not (t.hide == true and t.type[1]:starts('psionic/') and t.autolearn_mindslayer)
  )
```

First-pass predicate: the same expression without `t.id == 'T_ATTACK'`. `T_ATTACK` is
recorded as `excluded` with reason `hidden_always`; it is not a blocker for the first pass.
A later pass can re-add it with an explicit include override.

`hidden_reasons` records which clause excluded a talent. When the `T_ATTACK` override is
enabled later, test that it remains included and that the coverage row changes
deliberately.

Scopes:

- `all`: every `ActorTalents.talents_def` entry, with exclusions reported
- `visible`: first-pass predicate above, with `hidden_reasons`
- `--include-override ID` for explicit first-pass exceptions such as `T_ATTACK`
- `--include-prodigies`

Publish `selection_hash`, `coverage.jsonl`, and the derived `excluded.jsonl`. Defer
class/race reachability to Phase 2. See `render-scope.md` for statuses, reason codes, and
the reconciliation invariant.

Do not require `/builder/catalog`; requiring `builder_catalog.lua` has side effects such as
swapping `game.player` for prodigy rendering. If used, restore state and test.

## 19. CLI

Use subcommands. No production `--llm-triage`.

```sh
python3 backend/tools/extract_talent_scaling.py \
  extract \
  --tome-root /home/glenn/code/t-engine4-worktrees/tome-1.7.6 \
  --out backend/talent_scaling/.artifacts/1.7.6

python3 backend/tools/extract_talent_scaling.py \
  inspect --talent T_STUN --pretty

python3 backend/tools/extract_talent_scaling.py \
  validate --goldens backend/fixtures/scaling

python3 backend/tools/extract_talent_scaling.py \
  diff old/talents.jsonl new/talents.jsonl
```

`extract` flags:

- `--tome-root`
- `--engine-version`
- `--luajit`
- `--runtime-dir`
- `--scope all|visible`
- `--include-override ID` (repeatable; e.g. `T_ATTACK` in a later pass)
- `--include-prodigies`
- `--contexts discovery|validation|full`
- `--generated-at`
- `--out`
- `--report`
- `--fail-on-render-errors`
- `--max-unresolved N|PERCENT`
- `--shadow-trace` (Phase 2 only)

Exit codes:

- `0` success
- `1` validation/render failure
- `2` bad arguments
- `3` unresolved count above threshold
- `4` non-deterministic output detected

`inspect` writes to stdout unless `--out` is supplied. `validate` checks schema and
goldens. `diff` is semantic.

## 20. Testing

### 20.1 Python and fake probe

No engine:

- schema serialization and canonical bytes
- context IDs/hashes
- placeholder parsing
- AST/schema validation
- evidence/validation/assumption downgrade rules
- fitting guards
- diff/report logic
- fake-probe protocol, chunking, retry idempotency
- exit codes
- `T_ATTACK` visibility
- package import under `python3 -m unittest discover -s backend -p 'test_*.py'`

### 20.2 Lua stub harness

Path: `backend/talent_scaling/lua/tests/trace_spec.lua`, run with LuaJIT.

Covers:

- call recording
- format probing
- sentinel replacement/restore
- wrapper restore on error
- no-proxy full-text parity
- fake `tformat`/`string.format`
- marker collision detection

### 20.3 Engine integration

Gated by `TOME_ENGINE_TESTS=1`.

Phase 1 tests:

- direct scaling slot
- helper-chain slot
- `math.floor`/`×100` transform
- damage family with damage-increase held constant
- resource-dependent slot
- conditional/level-gated text
- word slot
- `T_ATTACK` inclusion
- record-only whole-index parity

Phase 2 tests:

- composite slot
- `cTWD` with `t2`
- shadow trace full-text equality
- variants

Phase 3 tests:

- fitting holdout/ambiguity
- wiki projection
- semantic diff

### 20.4 Goldens and fixtures

Use `.json` goldens under `backend/fixtures/scaling/` or extend
`validate_fixtures.py` for `.jsonl`. Current validation scans only `.json`; add a schema
or dedicated checker.

Assertions: stable slot keys, expected AST/family, validation status, token, deterministic
bytes.

### 20.5 CI

No `.github/workflows` exists. Do not claim CI coverage. Recommended:

- normal tests: Python, fake probe, Lua stub
- engine job: pinned source tree, `TOME_ENGINE_TESTS=1`
- release job: full extraction, two-run determinism, checksums

## 21. Performance and size budgets

Set after Phase 0, but Phase 1 acceptance must include them.

Provisional targets:

- discovery baseline: 24 contexts per talent
- targeted discovery: <= 20 additional contexts per talent
- validation: <= 12 contexts per talent
- samples: <= 56 per slot (discovery + validation)
- full run <= 10 minutes on dev hardware
- probe RSS <= 1 GB
- uncompressed artifact <= 100 MB
- no single JSON line over the probe response cap

The 24 baseline and 20 targeted budgets match §10.4. If targets are missed, reduce the
grid before adding parallelism. Published artifacts must have deterministic merge order;
do not add `--jobs` until measured.

## 22. Risks and mitigations

| Risk | Mitigation |
| --- | --- |
| Lua proxy breaks comparisons/truthiness/C math | safe baseline; shadow tracing gated; full-text equality; fallback |
| Returning a proxy from `getTalentLevel` poisons engine math | observation-only wrappers return the original plain value; model it as a context variable |
| Correlation assigns wrong call | format probing, transform inference, uniqueness rules, adjudicated Phase 0 precision gate |
| Numeric `t` arg is treated as constant | `var` only for talent-table arg; otherwise `unresolved_input`/sampled |
| Alt talent remaps | record rendered/alt talent id in AST and slot |
| Markers corrupt `multiDiff`/point variants | no instrumentation in legacy/show_points; discrete contexts |
| Sentinel/format parsing misses flags | parse directives; unique sentinels; verify counts; fallback |
| Swallowed render errors look valid | check warnings and `"Error while processing."`; restart probe |
| `range`/`cooldown`/`cost` contamination | instrument only `t.info`; convert Scalar before serialization |
| Unmodeled inputs make formulas wrong | witness rule; assumptions; held-constant list; pin derived |
| Contexts cannot distinguish stats | character-mode one-axis contexts, not legacy 9 |
| Referenced talents/masteries not applied | probe render-state save/restore; test |
| Resources mis-modeled | accessor-backed resource axes, valid pairs, not `tip.raw_resources` |
| Conditional descriptions | variants/stability; never flatten silently |
| Nondeterministic descriptions | normalize known cases; move others to `unstable.jsonl` |
| Slot IDs unstable | stable `slot_key` + placeholder id + fingerprints; version-scoped |
| AST not evaluable | `evaluable: false` until primitive library + evaluator + vectors |
| Fitting overfits | raw values, holdout, ambiguity rejection, Phase 3 |
| Wiki mapping wrong | verify templates; stay `none`/`unverified` until checked |
| Availability source incomplete | `ActorTalents.talents_def`; exact hidden predicate; excluded report |
| Determinism false | canonicalization, fixed timestamps, two-run tests, unstable split |
| Runtime conflict/duplication | separate runtime; shared `backend/runtime.py` prerequisite; parity test |
| Cache poisoning | separate process/namespaces; distinct instrumented keys |
| User addons leak | official DLC allowlist and content hashes in Phase 1 |
| Licensing | official wiki project; artifacts private; preserve upstream notices and attribution |
| LLM hallucination/privacy | not in release CLI; separate research branch; execution validation |

## 23. Phases

### Phase 0: Feasibility spike

- safe call recorder + formatting recorder + format probing
- transform inference
- 10 adjudicated talents
- optional Scalar proxy experiment
- measure coverage, attribution precision, leakage, parity, determinism, runtime
- produce go/no-go report

Exit: safe baseline proven; shadow tracing approved or dropped.

### Phase 1: Minimal deterministic artifact

- importable package + CLI
- runtime isolation or shared runtime helper
- contexts/render states/request projection
- safe call recording + correlation + differential discovery
- `traced`/`sampled`/`unresolved` with text validation only
- versioned schema, manifest, contexts, samples, coverage, excluded, checksums
- first-pass scope excludes `T_ATTACK`; `coverage.jsonl` records it as `hidden_always`
- official DLC allowlist + content hashes; include DLCs whose templates are ready
- verified wiki projection for the supported family subset
- `wiki_updates.jsonl` + `wiki_report.md`
- goldens, fake probe, Lua stub, engine parity tests
- no fit, LLM, composite, class/race

Exit: deterministic private artifact; every detected slot has status/reason; budgets met;
wiki suggestions generated for the verified subset.

### Phase 2: Composite and conditional support

- shadow tracing if approved
- AST variables, piecewise, primitive library
- reference evaluator + test vectors
- variants/segments
- expanded contexts
- `slot_map.json`
- class/race scope

Exit: composite formulas validate; conditional descriptions represented.

### Phase 3: Fitting, wiki expansion, diff

- constrained fitting
- expanded verified wiki projection coverage
- semantic diff
- release-to-release slot mapping
- coverage report

Exit: fitted slots auditable; only verified wiki text marked.

### Phase 4: Wiki maintenance release

- pinned engine job and supported ToME/DLC matrix
- private artifact retention and checksums
- repeatable wiki update workflow
- optional LLM research branch

## 24. Acceptance criteria

1. Extract runs offline without a server. The extractor implementation does not change
   service behavior or shared renderer files; any `backend/runtime.py` extraction is a
   separate integration-owner prerequisite commit.
2. Artifact is deterministic for stable descriptions under a fixed engine/DLC/context set;
   unstable descriptions are normalized or moved to `unstable.jsonl`.
3. Every dynamic slot detected under the published grid has a slot key, placeholder,
   evidence, validation, and reason if unresolved.
4. Phase 1 `traced` slots pass record-only text parity and formatting validation; execution
   validation is explicitly `not_run` until Phase 2.
5. Every unmarked visible numeric literal appears in `static_values` with status and
   position, or the talent is marked unstable/unsupported.
6. Conditional/level-gated descriptions are represented as variants or marked
   conditional.
7. Contexts are published with semantic context, render state, and request projection.
8. AST is versioned; `evaluable: true` is rejected unless primitives, evaluator, and test
   vectors are present.
9. Golden tests cover direct, transform, resource, conditional, and non-numeric cases.
10. Existing backend, frontend, and API behavior are unchanged.
11. Documentation explains schema, scope, evidence/validation, and determinism.
12. Official DLCs are included whenever their source and wiki templates are available;
    unsupported DLCs are listed in the manifest.
13. `wiki_updates.jsonl` is generated for the verified family subset and can be reviewed
    page-by-page before editing the official wiki.
14. `coverage.jsonl` has one row per candidate and reconciles exactly:
    `candidates = rendered + rendered_partial + excluded + failed + unsupported +
    unstable`. `T_ATTACK` is present as `excluded` in the first pass.
15. `backend/talent_scaling/docs/` contains the current proposal, render-scope policy, and
    assumptions/open-questions log.

## 25. Open questions

1. Does the Phase 0 shadow trace pass the full-text equivalence and adjudicated precision
   gates? If not, it is out of scope.
2. Which named owner takes Phase 1, and which integration owner lands `backend/runtime.py`?
3. Which official DLC is added first after the base game, and what overlay strategy keeps
   the `tome-1.7.6` worktree read-only while making DLC sources available?
4. Are class/race reachability and prodigy eligibility needed in Phase 1, or is
   all/visible plus availability metadata sufficient?
5. Which wiki templates are verified in Phase 1, and who signs off on template parameter
   changes?
