# Assumptions, caveats, and open questions

Status: living document
Last updated: 2026-12-01

This is the working memory for the talent scaling extraction subproject. Update
it when a scope decision, engine fact, or unresolved question would otherwise
live only in chat or a commit message.

## Project assumptions

- The project serves the official ToME wiki. The main deliverable is wiki-ready
  scaling annotations, not a public dataset.
- Generated artifacts remain private. Only reviewed wiki edits are published.
- Licensing is not a distribution blocker for the wiki project, but upstream
  notices and attribution are preserved.
- The extractor lives in `tome-engine-live`; the engine is a read-only
  dependency, not a fork.
- The first supported source is the `tome-1.7.6` worktree at
  `/home/glenn/code/t-engine4-worktrees/tome-1.7.6` (tag `tome-1.7.6`, commit
  `624a67329f`).
- The first pass may be incomplete. Coverage must still be explicit.
- Official DLCs are first-class and are added incrementally when their source
  and wiki templates are verified.
- The runtime service and builder are out of scope. No shared renderer or API
  changes are part of the extraction work.
- Extraction uses real engine output as the source of truth. Static Lua
  analysis and LLM output are supporting evidence only.
- A formula that cannot be validated is emitted as sampled/unresolved with a
  reason, not as a plausible guess.

## Engine and renderer caveats

### Proxies

LuaJIT table proxies do not preserve number semantics:

- mixed table/number comparisons raise errors
- `__eq` is not called for table-vs-number equality
- tables are always truthy, so `if scalar then` takes the wrong branch
- `math.*` C functions reject table arguments
- `tonumber`, `#`, and some coercions do not behave like numbers

Relevant engine code includes `if dam <= 0` in
`game/modules/tome/class/interface/Combat.lua` (`rescaleDamage`), `if tl <= 0`
in `combatTalentScale`, and `math.max(0, ...)` in several scaling paths.

Consequence: the safe baseline is call recording plus differential discovery.
Shadow tracing is optional and gated by full-text equivalence. Do not return
proxies from `getTalentLevel`, `getTalentLevelRaw`, or `player:combat*`.
Observation-only wrappers that return the original plain value are allowed.

### Legacy range mode and markers

`backend/lua/tip/utils.lua` (`multiDiff`) and the legacy `show_points` path need
concrete values to decide which numbers differ. Do not use marker-based
instrumentation in those paths. Render discrete contexts instead.

### Formatting

`string.tformat` is implemented around `game/engines/default/engine/I18N.lua`
and ultimately `string.format`. Numeric format directives affect the displayed
value:

- `%d` truncates fractional values
- `%0.2f` rounds
- flags, width, and precision change padding/sign
- `%s` uses the engine's string conversion
- `%%` consumes no argument

Record transforms and formatter rounding separately. Do not claim that `%d`
rounded a value upward.

- 2026-12-01: display truncation is separate from transform inference —
  `_call_candidates` matches call results against the raw `entry["arg_value"]`
  (`backend/talent_scaling/record.py:194`), while the rendered token is only
  stored as `values` (`record.py:229`); a truncated token cannot distinguish
  `identity` from `floor`, so record both.

English-only extraction is an explicit assumption. Locale argument reordering
is not modeled in the first pass.

### Number serialization

- 2026-12-01: `combatTalentScale(t, 1, 4)` at talent level 5 evaluates to
  `3.9999999999999996`; default JSON number formatting rounds that to `4`, so
  the recorder keeps a `%.17g` exact spelling for call results
  (`game/modules/tome/class/interface/Combat.lua:combatTalentScale`,
  `game/modules/tome/data/talents/psionic/voracity.lua:radius`).

### Target talent levels and mastery

The runtime request API applies target talent levels, target mastery, `player`,
and `derived`. It does not apply referenced talent levels, known categories, or
non-target masteries.

The probe must distinguish:

- semantic context
- render state applied directly to the engine
- request projection that can round-trip through the runtime normalizer

Target raw/effective level and target category mastery are request options, not
render state. Referenced talents and non-target masteries need save/restore
render-state handling.

### Cache and state isolation

The `tome_descriptions` cache key does not include instrumentation mode. The
extractor must use a separate process, unique context keys with an
instrumented/plain prefix, or a disabled/replaced cache. Never share cache
entries with the server process.

### Alt talents

`render_talent` may render a different talent id for poisons, traps, manifold,
jumpgate, and alt talent types. Record both `rendered_talent_id` and
`alt_talent_id`; do not assume the target id is the formula's `t`.

### Resources

`tip.raw_resources` contains talent cost-field names, not the player resource
list. Use the accessor-backed resource values in `tome_descriptions.lua`, and
keep valid pairs such as `psi`/`max_psi` and `paradox`/`max_paradox` together.
- 2026-12-01: resource axes need the paired maximum explicitly pinned; `getLeech` divides psi by `self:getMaxPsi()` inside `math.max(0.5, 1.5-psi/self:getMaxPsi())`, so varying psi without freezing the maximum changes two factors at once (`game/modules/tome/data/talents/psionic/voracity.lua:40`).

### Damage helpers

`game/modules/tome/data/talents.lua` (`damDesc`) applies
`combatGetDamageIncrease` and can split damage types. Do not treat it as a plain
unary wrapper. Either model it as a typed transform or hold damage increase at
0 and record the assumption.

`rescaleDamage` matters for `combatTalentPhysicalDamage` and
`combatTalentMindDamage`. `combatTalentStatDamage` and
`combatTalentIntervalDamage` apply `dam^(1/1.04)` and then `rescaleDamage`
(`^1.04`); record the net transform, not both naively.

`combatTalentSteamDamage` lives in the Orcs addon superload, not base
`Combat.lua`. `combatMLSteamDamage` is object-only, not a talent primitive.

`combatStatTalentIntervalDamage` calls `self[stat](self)` and is unsupported in
the first pass unless those accessors are modeled.

### Formula parameters

- `combatTalentSpellDamage`'s Lua third argument is `spellpower_override`, not
  the wiki `PM`/`CF` display parameter.
- `combatTalentLimit`'s Lua `mastery` controls curve points, not display
  mastery.
- `combatScale` and `combatLimit` take an initial `x` argument that is not the
  wiki display parameter.
- `combatTalentScale` `power` may be `"log"`; `raw` matters.

### Visibility and `T_ATTACK`

`T_ATTACK` has `hide = 'always'`. The normal visible predicate excludes it. The
first pass deliberately excludes it and records `hidden_always` in
`coverage.jsonl`. A later pass can add it with an explicit override.

The full builder-compatible predicate also excludes blacklist entries,
inscription variants, and psionic mindslayer variants. See
`docs/render-scope.md`.

### DLCs

`game/addons/` is gitignored in `t-engine4`. The 1.7.6 worktree starts with
`game/addons/.keep` only. DLCs require an explicit overlay or symlink step, a
version check, and manifest hashes. Use `rg --no-ignore` or addon matches are
silently missed.

DLC load order is not guaranteed to match historical `tometips` order. Record
the actual load order.

### Nondeterminism

Some descriptions iterate hash tables and can change line order between
processes; `docs/character-model.md` records this for `T_EYE_OF_THE_TIGER`.
Normalize known cases or move them to `unstable.jsonl`. Do not claim
byte-identical output for descriptions that are not deterministic.

### Inert harness behavior

`getStrikingStyle` is inert in this harness because `isTalentActive` is
hardcoded false. Do not use it as the composite Phase 0 example.

## Open questions

1. Who is the named Phase 1 owner, and who is the integration-owner delegate
   for the shared `backend/runtime.py` change?
2. Should the shared runtime helper land before Phase 1, or should Phase 1 use
   a parity-tested local runtime implementation?
3. Which official DLC is first after the base game, and what is the source
   overlay strategy? The 1.7.6 worktree has no DLC content by default.
4. Which wiki templates are verified in Phase 1, and who signs off on template
   parameter semantics?
5. How do we retrieve the current wiki formula text for diffing? Wiki API,
   checked-in snapshots, or manual export?
6. How are talent ids mapped to wiki page titles, including disambiguation and
   pages that cover multiple talents?
7. Are prodigies, inscriptions, and `T_ATTACK` in scope for a later pass, or
   only on explicit request?
8. Does the wiki workflow need an evaluable AST, or are verified wikitext
   snippets enough for the first release?
9. How long are private artifacts retained, and what is the reproducibility
   policy across engine versions?
10. Are equipment-dependent and temporary-effect slots explicitly deferred, or
    do any wiki pages require them in the first pass?

## Decision log

### 2026-12-01

- 2026-12-01: a resource-dependent display slot may be `correlated` when the extractor varied the resource axis (`backend/talent_scaling/record.py:_resource_dependencies`), and it must carry `depends_on`; if a stricter adjudication marks that slot `sampled`, record a `policy_disagreement` rather than a wrong attribution (`backend/talent_scaling/validate.py:build_report`); the pre-run adjudication fixture and its document are not edited after measurement (`backend/fixtures/scaling/phase1/adjudication.json`, `docs/phase1-adjudication.md`).
- Treat `backend/talent_scaling/` as a separate project with its own
  `AGENTS.md` and `docs/`.
- Use the `tome-1.7.6` worktree as the default read-only source.
- Allow the first pass to be incomplete, but require `coverage.jsonl` and
  explicit reasons for every candidate that is not rendered.
- Exclude `T_ATTACK` in the first pass; add it later only with an explicit
  override.
- Keep generated artifacts private and prioritize wiki-ready annotations.
- Include official DLCs incrementally when source and templates are verified.

### Earlier decisions

- No fork of `t-engine4`; engine is a read-only dependency.
- Safe call-recording baseline; shadow tracing optional and gated.
- No marker instrumentation in legacy range mode or `show_points`.
- AST source of truth, with `evaluable: false` until a primitive library and
  reference evaluator exist.
- Wiki projection marked verified only after template checks.

## How to update this document

- Add dated decisions under `Decision log`.
- Add engine facts with a file and symbol citation.
- Add new open questions with enough context to act on them.
- When an open question is resolved, move the answer to assumptions or the
  decision log and remove it from the open list.
