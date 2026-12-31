# Assumptions, caveats, and open questions

Status: living document
Last updated: 2026-12-26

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
- The original supported source is the `tome-1.7.6` worktree at
  `/home/glenn/code/t-engine4-worktrees/tome-1.7.6` (tag `tome-1.7.6`, commit
  `624a67329f`); the 2.0 migration target is `~/code/te4-sdlgpu`. `TOME_ROOT`
  selects the source (fallback `~/t-engine4`); no version-pinned default is
  embedded in the extractor.
- The first pass may be incomplete. Coverage must still be explicit.
- Official DLCs are first-class and are added incrementally when their source
  and wiki templates are verified.
- The runtime service and builder are out of scope except shared Lua harness
  compatibility changes needed to make the extractor work against ToME 2.0.
- Extraction uses real engine output as the source of truth. Static Lua
  analysis and LLM output are supporting evidence only.
- A formula that cannot be validated is emitted as sampled/unresolved with a
  reason, not as a plausible guess.
- The first export unit is a talent description with scaling spans replaced by
  `#slot{TALENT:ordinal}` placeholders, plus a per-slot formula record. The
  article wrapper, infobox fields, and notes inherited from old pages are out
  of scope.
- Wiki text for comparison comes from the local cache at
  `~/code/tome-wiki-updates/talents/*/page`, one `metadata.json` per page (see
  `docs/wiki-templates.md` for the template reference). That tree's own
  `AGENTS.md` and `docs/` describe an abandoned approach and must not be read
  or followed.
- Interacting with the live wiki is out of scope: no edits, API writes, or
  uploads. Read-only fetches of `Scaling` and `Template:` pages are allowed.
- The wiki phrasebook is the fourteen templates on `Scaling`; see
  `docs/wiki-templates.md` for parameter order, house style, and the
  call-plus-transform mapping.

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

- 2026-12-07: origin authority is the engine category source tag, not the
  talent id. `Talents.newTalentType` stamps the module path's
  `/data-([^/]+)/` segment onto the talent type
  (`game/modules/tome/data/talents.lua:43-53`); the probe forwards it as
  `addon_id`, and an allowlisted short name means `source_kind: dlc`, while
  `@vanilla@` or absence means `base`. `tip.util.getDlc`
  (`backend/lua/tip/utils.lua:159-169`) is not usable here: it matches
  `source[2] == 'dlc'`, but addon data mounts at `/data-<short>/`, so it returns
  nil. Do not infer origin from talent ids. Addon-patched vanilla talents such
  as `T_STONE_FORTRESS` stay `source_kind: base` (confirmed in the frozen
  combined run).
- 2026-12-07: DLC load order is sorted by `addon_key` and written to
  `runtime/versions.lua`: `ashes-urhrok-1.1.4`, `cults-1.0.12`,
  `orcs-1.1.10`, `possessors-1.7.4`. It is not guaranteed to match historical
  `tometips` order; record the actual order in each manifest.
- 2026-12-07: the provisional DLC wrapper
  `/tmp/opencode/next-phase-2/run_dlc_extract.py` and its numbers are
  **superseded** by the committed `--addons` interface. The wrapper
  monkeypatched `prepare_runtime`; it had no addon allowlist or version gate,
  no content hashes, no `engine.addons` manifest block, and no per-talent
  `source_kind`/`addon_id`. The frozen run uses only committed code.
- 2026-12-07: measured full-index baseline after the committed change:
  base 1,041 candidates / 1,040 visible / 2,679 slots / 1,867 ok / 419 sampled
  / 158 needs_manual / 219 static / 2 conditional / 14 unsupported (76.0% of
  2,458 scaling slots; 615 clean talents); DLC-only 448 candidates / 448
  visible / 1,090 slots / 863 ok / 111 sampled / 8 needs_manual / 108 static
  (87.9% of 982; 344 clean); combined 1,489 / 1,488 / 3,769 slots / 2,730 ok
  / 530 sampled / 166 needs_manual / 327 static / 2 conditional / 14
  unsupported (79.4% of 3,440; 959 clean). Both runs had 0 failures and full
  record-only parity (36,287/36,287 base; 51,684/51,684 combined). The base
  subset inside the combined run matches the base-only run exactly: 0
  differing coverage rows, slot keys, or slot values across 2,679 slots.
- 2026-12-07: movement from the provisional run is provenance-only, not
  numeric. The provisional 1,489 candidates / 1,488 visible / 3,769 slots /
  2,730 ok / 530 sampled / 166 needs_manual and the 2,679-slot base subset are
  reproduced exactly; the committed interface adds the allowlist, version
  gate, content hashes, load order, and per-talent origin metadata. Treat the
  provisional wrapper as superseded, not as a separate baseline.
- 2026-12-07: frozen artifacts live outside git at
  `/tmp/opencode/next-phase-2/final-dlc-base/` and
  `/tmp/opencode/next-phase-2/final-dlc-combined/` (`manifest.json`,
  `coverage.jsonl`, `phase1.jsonl`, `contexts.jsonl`, `slots.json`,
  `talents.json`, `summary.json`). Full sha256 list:
  `/tmp/opencode/next-phase-2/final-dlc-sha256.json`. Key hashes:
  base coverage `7f28632022f5c59a13dd01a071fa5c665f4c8ff077fbe6c93ecbad06e70e619c`,
  base manifest `32d44c2976a32373bf2efe102a6a8e4ef897464aa5baffe7c8ee9c7bb9030311`;
  combined coverage `54ad841316b8420e6eb7a47dc44be7606d878a47d4471da6766c8113a34f35cc`,
  combined manifest `43250a64d915bfb319b3feb4eca712d895e38834cd4967a3b0fea5e148588a57`.
  Reproducible commands and the exact overlay layout are in
  `docs/render-scope.md#dlc-inclusion`.

### Nondeterminism

Some descriptions iterate hash tables and can change line order between
processes; `docs/character-model.md` records this for `T_EYE_OF_THE_TIGER`.
Normalize known cases or move them to `unstable.jsonl`. Do not claim
byte-identical output for descriptions that are not deterministic.

### Inert harness behavior

`getStrikingStyle` is inert in this harness because `isTalentActive` is
hardcoded false. Do not use it as the composite Phase 0 example.

### Slot identity and verification

- 2026-12-02: slot identity is ordinal and rotates between runs when format
  ordering / format-selection changes (and targeted ref contexts) move the
  ordinals; call ordering alone does not move it. Compare runs and taxonomy
  rows by fingerprint `(talent_id, call.fn, call.source, call.line,
  arg_values)`, never by `slot_id` alone
  (`backend/talent_scaling/record.py:1600-1612` builds `slot_id` from the
  sorted `(format_ordinal, arg_index)` entries; `backend/talent_scaling/export.py`
  keys fragments by that ordinal).
- 2026-12-02: verify the emitted fragment text, not just the source call,
  against the slot's full recorded context grid; a candidate that does not
  re-verify is rejected rather than emitted
  (`backend/talent_scaling/expr.py:resolve`,
  `backend/talent_scaling/xexpr.py:resolve` and `verify_slot`).
- 2026-12-02: helper and source scanning fails closed: an unknown source or
  line, or an external helper such as `getHateMultiplier`, yields no annotation,
  never a baked constant (`backend/talent_scaling/expr.py:_external_helper`
  and `_helper_guard`, `backend/talent_scaling/xexpr.py:resolve`).
- 2026-12-06: baseline-absent numeric spans from nested `tformat` calls are
  `conditional_fragment`, not sampled scaling gaps. Stealth's optional
  `" (range %d in an unlit grid)"` (`data/talents/cunning/stealth.lua:144`,
  nested caller `engine/interface/ActorTalents.lua:85`) only renders when
  Soothing Darkness reduces the radius (`cunning/stealth.lua:41-47,187-190`):
  `rad_dark = max(0, ceil(combatTalentLimit(T_STEALTH, 0, 8.5, 4)) -
  floor(combatTalentLimit(T_SOOTHING_DARKNESS, 10, 2, 5)))`, value 4 at the
  ref context. Deliberately not emitted: the baseline wiki page has no such
  clause. The discriminator is `format_ordinal == 0` in
  `record.py:classify_slots`; baseline-present slots missing from a targeted
  context stay `context_variant` and sampled. Scorecard bucket `conditional`
  is excluded from the scaling denominator.

### Probe coverage

- 2026-12-02: the probe can miss a call entirely for some slots when the branch,
  template, or format path is not exercised, so the extractor must report "no
  recorded call" instead of inferring one, and unresolved slots stay sampled
  (`backend/talent_scaling/probe.py:LuaProbe.extract`,
  `backend/talent_scaling/lua/probe.lua:handle_extract`,
  `backend/talent_scaling/record.py:classify_slots`). Unresolved `slots.json`
  slots usually have `call == null`, since `call` stores only the chosen call
  for an emitted fragment; phase-0 recordings show only 5 final unresolved
  slots with no call at all, while the handover's `17` counts phase-1 taxonomy
  survivors with no call (`/tmp/opencode/next-phase-2/sampled.md`,
  `/tmp/opencode/next-phase-2/ledger.md`, read-only artifacts).

## Compatibility phase results

- 2026-12-02: phase 1 finished at 284/334 complete fragments across 61/92
  talents, 0 unsupported, 1 `needs_manual`, 49 sampled, and 197/284
  page-exact (`/tmp/opencode/sample-v1/scorecard.md`); the benchmark input is
  the 92-talent `backend/talent_scaling/fixtures/sample-v1.json`; the phase-1
  cards are done, so do not redo them
  (`/tmp/opencode/next-phase-handover.md`, `/tmp/opencode/next-phase-2/ledger.md`).
- 2026-12-03: phase 2 closed at 305/333 complete (91.6%) across 70/92 talents,
  27 sampled, 1 manual, 0 unsupported, 202/305 page-exact. The P bundle added
  10 slots and the C context-only gate added 11; 21 of 50 phase-1 unresolved
  slots were recovered. Remaining work, phase-3 sequencing, and decisions live
  in `docs/phase2-report.md`; frozen artifacts are under
  `/tmp/opencode/next-phase-2/`.
- 2026-12-02: unresolved reason codes are not a fixed list; `wiki.py` hardcodes
  the old unsupported message, so a new precise reason surfaces as
  `sampled`/`no_annotation` rather than its own bucket
  (`backend/talent_scaling/wiki.py:575`,
  `backend/talent_scaling/scorecard.py:_slot_bucket`).

## Open questions

Open as of 2026-12-02. The 2026-12-02 review answered the previous list; those
answers are recorded in the decision log. What remains:

1. Should the export keep a renderable expression node so a future frontend can
   show the same slot as a wiki template, a tometips-style value list, or
   LaTeX? A dual view is under consideration. Recommendation: the recorded
   `call` + `transform` already is that node; emit wikitext now and add
   serialisers later. Do not build a general evaluator: the measured
   `arg_values` are the numbers, and recomputing them from the template would
   be circular.
2. How long are private artifacts retained, and what is the reproducibility
   policy across engine versions? Deferred until the first reviewed batch; the
   byte-identical repeat check is the current evidence.
3. Which equipment-dependent and temporary-effect slots belong in the first
   pass? The instruction is to check how existing pages handle them; no
   page-level decision has been made. The three known conditional slots
   (`T_ARMOUR_TRAINING` twice, `T_TRAINED_REACTIONS`) already carry structured
   conditions and are emitted with notes rather than in the sentence.

### Phase 2 open questions (2026-12-02)

- Grammar widening: B2 is approved as the next coverage step after B1, but the
  specific shape must come from B1 and every new transform still cites source.
  Do not assume the target is grammar widening.
- Page parity, specifically the `|PM` label and `--fold-scale`, remains deferred:
  C1 starts only after B2 and a wiki-batch go-ahead.

## Decision log

### 2026-12-26

- ToME 2.0 `Desc.vs` arguments add separate format events before the main
  description (for example `techniques/finishing-moves.lua:65-70`,
  `techniques/archery.lua:650-660`), which shifts numeric slot ordinals after
  1.7.6. `wiki._find_reviewed_notation` keeps exact reviewed slot ids
  authoritative (shape mismatch still fails closed) and allows a fallback only
  for the same exact talent id whose raw status and correlated call
  function/kind, `call_args`, and transform match exactly one reviewed row;
  sampled reason-only rows stay exact-id only. Foreign talent ids, altered
  args/transforms, and ambiguous shapes fail closed.
- `export._token_occurrence_before_span` counts repeated literal tokens only
  after the previous directive span boundary, matching `_splice_recorded`'s
  recorded-text cursor; a literal token before an earlier span (for example
  `range 3` before the first `%d` in `T_TERRIBLE_SIGHT`) must not shift a
  later placeholder onto a later repeated token.
- Quick50 wiki-output fixes: `expr.resolve` now fails closed on a constant-grid
  `Max Life` product unless the exact slot is source-audited
  (`CONSTANT_GRID_MAX_LIFE_SLOTS`); `T_SUNCLOAK:0` is an exact reviewed
  expression `min(50, {{ctspd|10|40}})` (`celestial/sun.lua:193,204`).
  The 2026-12-26 audit also found three pre-existing coincidental constant-grid
  fits (`T_KINETIC_LEECH:2`, `T_OOZEWALK:1`, `T_PLASMA_BOLT:4`) kept in the
  legacy allowlist so unrelated 1.7.6 outputs stay unchanged; they remain
  candidates for a separate source review.
- `export._find_visible_token` and `_token_occurrence_before_span` mask HTML
  tags/entities and engine `#... #` color markers, so recorded-text splices
  ignore numeric tokens inside color HEX markup (`#6FFF83`, `#7fffd4`) while
  preserving repeated visible-token order (`T_VOLCANIC_ROCK:6`,
  `T_HEAVY_WEAPON_EXPERTISE:5`, `T_SUDDEN_GROWTH:1`); nested format events
  still emit one Volcano block.
- `pagegen` consumes a literal `%` immediately after a `variable` status
  substitution (trimming trailing prose whitespace), while `ok`/numeric
  fragments keep the suffix; this removes dangling prose forms such as
  `threshold%)` / `form-dependent %` across all reviewed variable rows.
- `T_THROW_BOMB` keeps `T_THROW_BOMB:0` variable (`a gem-dependent amount of`)
  and adds reviewed text slot `T_THROW_BOMB:1` = `infusion-dependent`, since
  `computeDamage` chooses damage type from active infusions
  (`spells/explosives.lua:44-56,140-147`); baseline `fire` is only the no-ammo
  info default.
- Exact reviewed arithmetic follow-ups: `T_OVERRUN:2` and
  `T_UNARMED_MASTERY:0` literals are parenthesized before `%`;
  `T_VOLCANIC_ROCK:10` is in `SOURCE_REVIEWED_LOOSE_PARENTHESES`
  (`spells/deeprock.lua:70`); `T_POISON_GAS_TRAP:0` opts out of the trap
  template's outer wrapper because source prose already supplies parentheses
  (`cunning/traps.lua:1407`); and `T_WARP_MINES:2` has an exact reviewed
  notation carrier `max(1, {{cs|Talent Level * 0.15 * Mag|0|0|75|75}}) * 0.8`
  restoring the `math.max(1, ...)` clamp
  (`chronomancy/spacetime-folding.lua:217,235`).

### 2026-12-22

- ToME 2.0 loads UI modules that read `core.renderer.*` before the standalone
  description harness loads `engine/renderer.lua` (`game/engines/default/engine/ui/Base.lua:309`
  via `engine/init.lua:23`), so `backend/lua/tip/engine.lua` installs inert
  renderer and headless `core.game` stubs before requiring engine UI modules.
- ToME 2.0 `class/Actor.lua` calls `self:getLife()` (for example
  `data/talents/techniques/battle-tactics.lua:122`, `class/interface/ActorLife.lua:46`)
  but defines only `getMaxLife`/`getMinLife`; the harness supplies the trivial
  `Actor:getLife() return self.life` accessor.
- DLC info helpers can query `game.level.map:hasEffectType` during tooltip
  rendering (`game/addons/tome-ashes-urhrok/data/talents/corruptions/corruptions.lua:276`,
  `T_CORRUPT_REACH`); the headless harness provides an inert callable map stub
  whose query methods return false/nil.
- ToME 2.0's new official addon uses the flat `game/addons/tome-<short>/init.lua`
  layout, declares module version `2.0.0`, and carries `id_dlc`; the three
  retained DLCs stay nested-compatible but still declare module version
  `1.7.4` (`game/addons/tome-*/init.lua`). Addon discovery accepts the explicit
  legacy allowlist with a 2.0.0/1.7.4 compatibility carry-over and native
  2.0 official DLCs identified by `id_dlc` at the engine's major version.
- Talent-scaling defaults no longer pin a `tome-1.7.6` worktree or fixed
  addon directory: `TOME_ROOT` (fallback `~/t-engine4`) selects the source and
  `--addons-source` defaults to `<tome-root>/game/addons`.

### 2026-12-20

- Phase 13 closed: resolved-slot talent symbol links are complete and closed
  2026-12-20 (report: `docs/phase13-report.md`). P13-1 `5728a01` linked
  `Extension`/`Resilience` only in resolved slot text; P13-2 QA (this docs
  commit) re-measured `951` tests OK (`6` skipped), frozen combined/base
  projections unchanged (`3,763 = 3,263 ok / 53 no_annotation / 19
  needs_manual / 0 unsupported / 342 literal / 86 variable`; base `2,675 =
  2,332 / 21 / 19 / 0 / 243 / 60`; mapped pagegen `1,303/1,303`; all pagegen
  `1,437/1,488`; base `1,011/1,040`), and mapped generated-desc links exactly
  `47` on `44` pages (`Extension` `37`/`34`, `Resilience` `10`/`10`) with
  exact aliases, `0` malformed/other links, `0` bare mapped symbols in
  resolved-slot text, `0` raw-prose links, and `T_STONE_FORTRESS` prose
  `"Resilience of the Dwarves"` bare. Raw tags/entities/tabs/CR/blank-runs/
  non-idempotence/placeholders/`<x>`/edge whitespace/`error!` all `0`;
  templates/notes/`existing_notes` preserved; raw records/slot fragments
  unchanged; pinned `tome-1.7.6` clean at `624a6732`; frozen phase-1 hashes
  unchanged; no tracked artifacts, engine run, wiki edit, publication, or
  push. Remaining: `51` unmapped talents / `72` blockers in
  `docs/unmapped-backlog.md`, `Template:Trap` publication gate, and the broad
  parity/formula-review backlog; no next phase board is active.
- P13-1 resolved-slot talent symbol links: `wikitext.TALENT_SYMBOL_TITLES`
  maps `Extension` -> `Extension (talent)` and `Resilience` ->
  `Resilience (talent)` (pinned cache metadata `wiki_title`s).
  `wikitext.link_talent_symbols` masks templates/links/placeholders/
  `<noinclude>`, replaces whole-word symbols with `[[Title|Symbol]]`, restores
  protected text, and runs only on resolved slot text in `pagegen._render`.
  Raw description prose (`T_STONE_FORTRESS` `"Resilience of the Dwarves"`),
  raw records, and notes stay untouched; mapped generated desc has `47` links
  on `44` pages; buckets/pagegen unchanged.
- Phase 12 closed: generated-output follow-up polish is complete and closed
  2026-12-20 (report: `docs/phase12-report.md`). Final combined projection
  over frozen `ts5-f6` is `3,763` slots = `3,263 ok / 53 no_annotation / 19
  needs_manual / 0 unsupported / 342 literal / 86 variable`; base is `2,675`
  slots = `2,332 ok / 21 no_annotation / 19 needs_manual / 0 unsupported / 243
  literal / 60 variable`; mapped pagegen `1,303/1,303`; all-talent pagegen
  `1,437/1,488`; base pagegen `1,011/1,040`; zero bucket deltas. P12-1
  `6c4d756` normalized adjacent generated lines (`984 -> 0` defect pages),
  P12-2 `15bcd4f` parenthesized the `42` reviewed loose-arithmetic rows
  (`40 -> 0` simple/unreviewed; `35` pre-existing complex rows unchanged/out
  of scope), and P12-3 `6ec4ee4` converted `104` italic pseudo-list items on
  six pages to contiguous wiki bullet lists (`104/6 pages -> 0` pseudo-list
  hits; counts preserved). P12-4 QA: `943` tests OK (`6` skipped), fresh
  quick diff `/tmp/opencode/phase12-quick-talents-wiki.diff` changed/unchanged
  `27/3` on `30` pages, generalized scans clean except `35` out-of-scope
  complex arithmetic rows and `22/165` allowed contiguous-list/`<br>`
  exception pairs; `22/22` `ctwd` dispositions with only approved fractional
  `T_FIERY_GRASP:1`. Evidence used pinned wiki-cache commit `8a2b5aa4`
  extracted read-only to `/tmp/opencode/phase12-wiki-cache-8a2b5aa4`; the
  working cache was dirty/advanced externally to `80b40850` and left
  untouched. Pinned `tome-1.7.6` clean at `624a6732`; frozen phase-1 hashes
  unchanged; no tracked artifacts, engine run, wiki edit, publication, or
  push. Remaining: `51` unmapped talents / `72` blockers in
  `docs/unmapped-backlog.md`, `Template:Trap` publication gate, and the broad
  parity/formula-review backlog; no next phase board is active.
- P12-3 italic pseudo-lists: engine `<p><span style="font-style: italic"><span
  class="tstr-font-italic">* item</span></span></p>` paragraphs are list entries,
  not prose; `wikitext._italic_pseudo_list_item` converts only exact italic
  wrappers whose content starts with `* ` and has non-empty item text to
  contiguous wiki bullet lines `* ''item''`, preserving item order/text,
  protected templates/links/placeholders, entities, paragraph separation, and
  notes. Non-exact/empty/bold/color shapes fail closed unchanged; mapped
  `''* ` hits drop `104 -> 0` on six pages; buckets/pagegen unchanged.

### 2026-12-19

- Phase 11 closed: mapped-page output repair is complete; final combined
  projection over frozen `ts5-f6` is `3,763` slots = `3,263 ok / 53
  no_annotation / 19 needs_manual / 0 unsupported / 342 literal / 86 variable`;
  base is `2,675` slots = `2,332 ok / 21 no_annotation / 19 needs_manual / 0
  unsupported / 243 literal / 60 variable`; mapped pagegen `1,303/1,303`;
  all-talent pagegen `1,437/1,488`; base pagegen `1,011/1,040`. No engine run,
  wiki edit, push, or tracked artifact; report in
  `docs/phase11-report.md`. Remaining: 51 unmapped failing talents deferred in
  `docs/unmapped-backlog.md`, broad parity/formula-review backlog, and
  `Template:Trap` publication gate.
- D1 baseline sentinel/state text: `getBlockedTypes` returns the literal
  `"error!"` sentinel when the actor has no shield
  (`game/modules/tome/data/talents/misc/objects.lua:277-294`, formatted `:344`);
  the with-shield list follows at `:296-345`. `12` static text rows were
  reviewed: `11` were converted to reviewed variable/source-note text
  (`T_BLOCK:1` `error!` plus ten live-state `None` rows), while `T_WARD:0`
  baseline `None` was intentionally kept because the ward list legitimately
  reports no active wards at baseline (`objects.lua:225-233`). Text rows stay
  outside numeric slot buckets.
- D2 source-faithful formulas outrank coincidental fits: `T_STEAMGUN_TURRET:2`
  is `self:getTalentLevel(self.T_DEPLOY_TURRET)` printed `%0.2f`
  (`game/addons/tome-orcs/tome-orcs/data/talents/steam/turrets.lua:240-242`) and
  only coincided with the Deploy Turret 0/5 reference grid; it is reviewed
  variable text + note. Summon rows keep source `combatTalentScale`
  arguments/coefficients (`game/modules/tome/data/talents/gifts/summon-melee.lua:114-115,343-344`;
  `gifts/summon-utility.lua:253-255`) even though reassigning arguments is
  numerically equal because the helper is linear in its endpoints. `expr.py`'s
  false-fit guard rejects reference-only and proportional-reassignment fits
  (including context-only and division paths) unless an exact reviewed row
  applies.
- D3 percentage notation and false `ctwd` correlations: `combatTalentWeaponDamage(t, 0.65, 1.395)`
  is printed as `%d%%` (`game/modules/tome/data/talents/corruptions/brutality.lua:79,118-123`),
  so `{{ctwd|65|139.5}}` is exact and remains the only approved fractional
  `ctwd`; genuine percentage rows fold the `100` unit factor into integer
  parameters with structural factors visible. Recorded `combatTalentWeaponDamage`
  calls can coincide with non-weapon displayed values (constants such as
  `radius = 2` in `techniques/2h-assault.lua:122,158-160` or `getPsi` returning
  `1` in `steam/dread.lua:138,148-153`); source review reclassified 11 such rows
  to exact literal/variable/`cts` outputs rather than wrong `ctwd` folds. Visible
  multi-token arithmetic before `%`/units gets parentheses; no new template.
- P12-2 loose-arithmetic parenthesization: `SOURCE_REVIEWED_LOOSE_PARENTHESES`
  (`backend/talent_scaling/wiki.py`) wraps exactly the `42` reviewed rows
  (40 measured simple loose-arithmetic slots plus `T_MEDITATION:0/1`) with
  exact-id/status/call/args/transform/fragment/template/rounding guards; only
  the rendered fragment gains parentheses and math/status/provenance stay
  unchanged. Mapped simple/unreviewed loose-arithmetic hits drop `40 -> 0`;
  `35` pre-existing complex multi-op/function/template-product expressions are
  unchanged and reviewed as out-of-scope for this phase.
- P12-1 newline separation: MediaWiki collapses a single `\n` inside a
  wiki `desc=` value to whitespace, while engine description templates use
  `\n\t\t` between sentences/paragraphs. `wikitext.normalize_whitespace`
  (`backend/talent_scaling/wikitext.py:69`) therefore turns adjacent nonblank
  line boundaries into blank-line paragraphs after masking protected
  templates/links/placeholders/`<noinclude>`; contiguous wiki list lines
  (`*`/`#`/`:`/`;`) and an explicit trailing `<br>` keep single newlines.
  Raw records/notes are untouched; mapped adjacent-nonblank-line pages dropped
  from `984` to `0` (16 contiguous-list/`<br>` exception pages, 67 pairs).
- D4 boundary-only normalization: engine descriptions carry XML-ish `<p>`,
  `<ul>/<li>`, paired `<span style=...>`/`<span class="tstr-...">` wrappers and
  observed entities `&hellip;`, `&mdash;`, `&lt;`, `&gt;`; raw engine style spans
  can be malformed/unbalanced. `pagegen._render` applies
  `wikitext.normalize_description` only at the generated wiki-description
  boundary (`backend/talent_scaling/pagegen.py:281`;
  `backend/talent_scaling/wikitext.py:403`), converting to existing wiki syntax,
  preserving templates/placeholders/links/notes/`<noinclude>`/paragraph breaks,
  and stripping malformed spans fail-closed. Raw slot/record descriptions stay
  untouched; notes stay in `notes`/`existing_notes`, never `desc=`. Residual
  pre-existing `T_DUCK_AND_DODGE:0` (`15 - Raw Talent Level` before `%`;
  source `math.max(10, (15 - getTalentLevelRaw) / 100)` at
  `game/modules/tome/data/talents/misc/races.lua:604,616-618`) remains unfixed
  and is recorded as a follow-up outside the reviewed 14-case notation set.

### 2026-12-18

- Phase 10 closed: cohort v6 pagegen `3/3`; final combined projection over
  frozen `ts5-f6` is `3,763` slots = `3,274 ok / 53 no_annotation / 19
  needs_manual / 0 unsupported / 335 literal / 82 variable`; all-talent
  pagegen `1,437/1,488`; base projection `2,675` slots = `2,335 ok / 21
  no_annotation / 19 needs_manual / 0 unsupported / 241 literal / 59
  variable`, pagegen `1,011/1,040`. No engine run; report in
  `docs/phase10-report.md`. Remaining: 51 unmapped failing talents only.
- D1 Glyphs conditional damage variable route: `T_GLYPHS:3/:5/:8/:9` render
  `getGlyphDam`, which is `0` unless `T_GLYPHS_OF_FURY` is known; with Fury it
  delegates to `T_GLYPHS_OF_FURY.getTriggerDam =
  combatTalentSpellDamage(t_fury,1,100)`, with `damDesc` LIGHT/DARKNESS and
  `/2` for Twilight (`game/modules/tome/data/talents/celestial/glyphs.lua:51-58,339,351-357,369`).
  They emit descriptive variable text plus exact branch notes outside `desc=`;
  full Sunlight/Moonlight rows say `a Glyphs of Fury-dependent amount of` and
  Twilight rows say `half of a Glyphs of Fury-dependent amount of`.
- D2 Glyphs knockback mis-correlation: `T_GLYPHS:10` is exact literal `1` from
  `getTwilightKnockback` (`glyphs.lua:62,343,353,357`), not the frozen artifact
  observation `getTalentRange` (which returns `10` at `glyphs.lua:32`) or its
  `div10` transform. The exact-id correlated observation guard requires an
  explicit `call_fn` (no default) for `T_GLYPHS:10` (`getTalentRange`) and
  `T_SLIME_ROOTS:1` (`getTalentRadius`); foreign observation calls fail closed.
- D3 Throwing Knives runtime stats: `T_THROWING_KNIVES:8/:9/:10/:13` use
  descriptive variable text plus notes for `combatDamage(knives)`,
  `combatDamage(knives) * 1.4`, `combatAttack(knives)`, and
  `combatCrit(knives)` with exact dependency formulas
  (`throwing-knives.lua:29,54-59,57,140,170-177,285-289`;
  `Combat.lua:1362-1370,1374-1388,1445-1459,1467-1471,1477-1500,1648-1704`).
  Narrow exact-id/correlated-call guards extend the `rescaleCombatStats`
  primitive and `getTalentMastery` observation branches; foreign calls fail
  closed. `:0/:2` are constants `70`/`50` with a note that `T_LETHALITY` swaps
  the second stat label from `Str` to `Cun` without changing the numeric
  weight (`throwing-knives.lua:35,61-63,183-188,210-212`); `:5` is constant
  `2` (`getReload`, `throwing-knives.lua:138`).
- D4 Destroyer carriers and raw-level literals: `T_DESTROYER:1` emits
  `5 + ceil({{ctspd|6|30}})` and `:2` emits
  `min(100, ceil((5 + ceil({{ctspd|6|30}})) / 40 * 100))` through the existing
  `ctspd` carrier with args `6,30`
  (`game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/talents/corruptions/wrath.lua:178,185-202`).
  `:3/:5/:6/:7/:9` emit exact plain literals `ceil(dest / 3)`,
  `3 + ceil(dest / 2)`, `ceil(dest / 4)`, `ceil(dest / 2)`, and
  `dest * 0.4` with `dest = min(5, max(1, Raw Talent Level))` =
  `util.bound(raw,1,5)` and exact ceiling/float spelling
  (`wrath.lua:177,185,200-205`;
  `game/engines/default/engine/utils.lua:2418-2422`). No new wiki template.
- Phase 9 closed: cohort v5 pagegen `75/75`; final combined projection over
  frozen `ts5-f6` is `3,763` slots = `3,272 ok / 70 no_annotation / 19
  needs_manual / 5 unsupported / 323 literal / 74 variable`; all-talent
  pagegen `1,434/1,488`; base projection `2,675` slots = `2,335 ok / 31
  no_annotation / 19 needs_manual / 5 unsupported / 234 literal / 51
  variable`, pagegen `1,009/1,040`. No engine run; report in
  `docs/phase9-report.md`. Remaining: 3 mapped failing pages / 22 blocking
  slots (`T_DESTROYER`, `T_THROWING_KNIVES`, `T_GLYPHS`) and 51 unmapped
  failing talents.
- D1 nested-format artifact: `T_MUTATED_HAND:0` is excluded from
  exported/declared slots with reason `nested_format_artifact`; it is the
  inner `descCombat` `%d%% %s` stat line (`100% Mag`) inside the outer `%s`
  with no top-level placeholder
  (`game/addons/tome-cults/tome-cults/data/talents/demented/tentacles.lua:55-64,70-80`;
  `game/modules/tome/class/Object.lua:832,854`). D2 conditional-fragment
  artifact: `T_DEEPROCK_FORM:0` is excluded with reason
  `conditional_fragment_artifact`; it is the baseline-absent conditional
  Mountainhewn immunity clause
  (`game/modules/tome/data/talents/spells/deeprock.lua:52-54,60`). Both remove
  only the placeholder requirement; raw records stay private, descriptions are
  unchanged except no placeholder, and pagegen missing-placeholder strictness
  is preserved.
- D3 base literal + note extension: `T_NIGHTMARE:4` emits literal `20` plus a
  note for the Sandman reduction
  `20 - combatTalentLimit(T_SANDMAN, 12, 4, 10)`
  (`game/modules/tome/data/talents/psionic/nightmare.lua:33-38,82,86;
  game/modules/tome/data/talents/psionic/slumber.lua:108`), and
  `T_SCATTER_SHOT:3` emits literal `20` plus a note for active Aim/Trueshot
  mark-chance modifiers
  (`game/modules/tome/data/talents/techniques/archery.lua:348-355,409-412;
  game/modules/tome/data/talents/techniques/marksmanship.lua:134;
  game/modules/tome/data/talents/techniques/sniper.lua:166`). Notes stay
  outside `desc=`, following phase-8 D5.
- Frozen display tokens emitted verbatim: `T_SKIRMISHER_THROAT_SMASHER:1`
  `-49` (`game/modules/tome/data/talents/cunning/called-shots.lua:138-140,178-183`)
  and `T_SKIRMISHER_THE_ETERNAL_WARRIOR:4` `19`
  (`game/modules/tome/data/talents/techniques/tireless-combatant.lua:210-216,236-239`).
  Four raw `unsupported` `getTalentMastery` observation rows emit the constant
  `10` (Constitution) through `from_reason: unsupported`; the recorded
  observation was a mis-correlation
  (`game/modules/tome/data/talents/gifts/summon-distance.lua:423,490,495,666,734,739`;
  `game/modules/tome/data/talents/gifts/summon-utility.lua:251-257,322,327`;
  `game/modules/tome/data/talents/spells/water.lua:198,206,211-225;
  game/modules/tome/class/Actor.lua:6809`).
- D4 trap template reuse: Trap Mastery detection/disarm use free-text
  `Talent Level * Cunning` with the existing `cs` template; Trap Mastery
  stealth (`{{trap|25|100|Cun}}`) and Purging Trap
  (`25 + {{trap|25|100|Wil}} * 25` with `/2` and `/4` transforms) reuse the
  existing `{{trap|...}}` contract with no new template. Trap Mastery:6 and
  Purging Trap `:0`-`:4` preserve the note that Trap Priming controlling
  mastery uses `12/60` endpoints instead of `25/100`
  (`game/modules/tome/data/talents/cunning/traps.lua:73,84,97-106,565,636,665,777,1860,1948-1960`).
- D5 max helper carrier: `T_AURA_OF_SILENCE:3` reuses F2c-1's
  `max({{ctmd|1|110}}, {{ctpd|1|110}})` helper shape without an outer `floor`
  because this slot displays `%0.2f` unlike F2c-1
  (`game/modules/tome/data/talents/gifts/antimagic.lua:19-21,77,111-117`;
  `game/modules/tome/class/interface/Combat.lua:2152-2158,1771-1777`).
- D6 variable state route wording: the 36 state/equipment rows use short
  descriptive plain text that reads inside the fixed sentence, with no trailing
  spaces and no template markup/`<x>`/`#slot`; exact formulas and dependency
  notes stay outside `desc=`. `SOURCE_PROVEN_STATIC` reason-only entries
  reclassify `assumed_static` rows to `equipment_state`/`state_dependent`
  before `SOURCE_REVIEWED_VARIABLE` matches; the correlated `combatScale`
  slots (`T_SUPERNOVA:3`, `T_SKIRMISHER_THROAT_SMASHER:3`) route through the
  exact-id `unverified_x` guard. Weapon Manifold rows keep `Paradox
  Spellpower` out of a new atom and preserve the exact
  `getParadoxSpellpower` dependency note
  (`game/modules/tome/data/talents/chronomancy/temporal-combat.lua:273,291-292;
  game/modules/tome/data/talents/chronomancy/chronomancer.lua:154-185`).
- D7 nested full-description handling: `T_BOULDER_ROCK:3` `100` and `:7` `1`
  (`deeprock.lua:89,92; npcs.lua:1154,1160,1181; Actor.lua:6809`),
  `T_VOLCANIC_ROCK:0` `200` and `:4` `100`
  (`deeprock.lua:73,76; npcs.lua:1539,1546; Actor.lua:6790,6809`),
  `T_SHIVGOROTH_FORM:3` `100` (`water.lua:198,206,211-225; Actor.lua:6809`),
  `T_BOULDER_ROCK:5` reviewed-correlated
  `{{cs|Strength * (2 * Raw Talent Level)|12|0|262|500}}`
  (`deeprock.lua:89,92; npcs.lua:1167,1181`), and
  `T_SHIVGOROTH_FORM:6` plain literal
  `5 + combatSpellpower(0.05) + getTalentLevel(t)` after nested Ice Storm
  effective-level verification (`water.lua:198,206,225; Actor.lua:6717-6726`).
- D8 sibling-label carriers: `T_WEAKNESS:4` uses plain-text Gloom-family
  sibling talent-level labels
  (`game/modules/tome/data/talents/cursed/gloom.lua:29-32,150,153`);
  `T_TRAP_MASTERY:6` uses `Talent Level of Trap Launcher`
  (`game/modules/tome/data/talents/cunning/traps.lua:84,102-106,564,665,763,777`).
  No new wiki template.

### 2026-12-17

- Phase 8 closed: cohort v4 pagegen `75/75`; final combined projection over
  frozen `ts5-f6` is `3,765` slots = `3,238 ok / 249 no_annotation / 29
  needs_manual / 9 unsupported / 202 literal / 38 variable`; all-talent
  pagegen `1,359/1,488`; base projection `2,676` slots = `2,306 ok / 168
  no_annotation / 28 needs_manual / 9 unsupported / 140 literal / 25
  variable`, pagegen `951/1,040`. No engine run; report in
  `docs/phase8-report.md`. Remaining: 78 mapped failing pages / 215 blocking
  slots and 51 unmapped failing talents.
- D1 nested-format artifact: `T_DREAM_HAMMER:0` is excluded from
  exported/declared slots with reason `nested_format_artifact`; it is the inner
  `descCombat` `%d%% %s` stat line (`120% Wil`) inside the outer `%s` with no
  top-level placeholder (`game/modules/tome/data/talents/psionic/dream-smith.lua:109-116`;
  `game/modules/tome/class/Object.lua:832,854`). Raw record stays private and
  description is unchanged except no placeholder.
- D2 runtime-state artifact: `T_EXOSKELETON:0` is excluded with reason
  `runtime_state_artifact`; its first `%d` in `Current exoskeleton life: %d/%d`
  is live `self.exoskeleton_absorb or 0` (spent shield life), not a scaling
  formula (`game/addons/tome-orcs/tome-orcs/data/talents/steam/gadgets.lua:130-146`).
  Baseline `0` is not emitted as a constant; pagegen missing-placeholder
  strictness is unchanged.
- D3 Gesture of Guarding variable route: `T_GESTURE_OF_GUARDING:0` uses
  variable text `hand-damage-dependent` plus note
  `trunc(getGuardPercent(t) * best free-hand combatDamage / 100)` with
  `getGuardPercent = combatTalentLimit(t,80,25,45)`; no new
  `Best Free Hand Melee Damage` atom
  (`game/modules/tome/data/talents/cursed/gestures.lua:20-40,262-267,301-306`;
  `game/modules/tome/class/interface/Combat.lua:1687`).
- D4 Psychic Lobotomy literal: `T_PSYCHIC_LOBOTOMY:2` emits exact plain
  literal `combatLimit(combatTalentMindDamage(t, 10, 50), 50, 0, 0, 34.7,
  34.7)` with `%d` display through an exact-id reviewed-correlated guard for
  the unstable-`x` `combatLimit` call; `{{ctmd}}` is not nested inside `{{cl}}`
  (`game/modules/tome/data/talents/psionic/psychic-assault.lua:75,77,104,108`).
- D5 base literal + note extension: `T_SLEEP:3` emits base literal `20` plus a
  note for `20 - combatTalentLimit(T_SANDMAN, 12, 4, 10)` when `T_SANDMAN` is
  known; `T_FRAGMENTATION_SHOT:4` emits base literal `20` plus a note for
  active Aim/Trueshot mark-chance modifiers. Notes stay outside `desc=`,
  following the phase-7 `T_SLUMBER:2` precedent
  (`game/modules/tome/data/talents/psionic/dreaming.lua:34-39,93,97`;
  `game/modules/tome/data/talents/psionic/slumber.lua:108`;
  `game/modules/tome/data/talents/techniques/archery.lua:294-301,315-324`;
  `game/modules/tome/data/talents/techniques/marksmanship.lua:134`;
  `game/modules/tome/data/talents/techniques/sniper.lua:166`).
- D6 Deploy Turret floor: `T_DEPLOY_TURRET:1` emits
  `5 + floor({{ctstmd|5|50}})` from `getFlameArmor`; the cached page's omitted
  `floor` is not followed
  (`game/addons/tome-orcs/tome-orcs/data/talents/steam/turrets.lua:40,42,76,82`;
  `game/addons/tome-orcs/tome-orcs/superload/mod/class/interface/Combat.lua:100-105`).
- D7 Polarization latent zero: no shipped setter for
  `positive_at_rest`/`negative_at_rest` exists in base plus the four DLC trees,
  and source reads `(attr or 0)`, so `T_POLARIZATION:0/1` emit static literal
  `0` (`game/addons/tome-orcs/tome-orcs/data/talents/celestial/energies.lua:122-125`;
  `game/modules/tome/class/Actor.lua:577-586`), following the phase-7
  `T_OBLITERATING_SMASH:0` latent-default precedent.
- Gloom xexpr extension: `GLOOM_X_SLOTS` includes only `T_GLOOM:2` in addition
  to `T_SANCTUARY:1`, resolving the existing
  `{{cs|(Total Talent Levels in {{c|Gloom}} category)|1|1|40|20|0.7}}` atom
  with no new template; unknown/missing contexts stay fail-closed
  (`game/modules/tome/data/talents/cursed/gloom.lua:29-31,44,123,127`).
  `T_TIDAL_WAVE:0` uses an exact-id reviewed-correlated carrier guard for the
  `getTalentRadius` observation
  (`game/modules/tome/data/talents/spells/water.lua:127-129,134,155-163`;
  `game/engines/default/engine/interface/ActorTalents.lua:1056-1059`).

### 2026-12-16

- Phase 7 closed: cohort v3 pagegen `75/75`; final combined projection over
  frozen `ts5-f6` is `3,767` slots = `3,222 ok / 330 no_annotation / 32
  needs_manual / 10 unsupported / 143 literal / 30 variable`; all-talent
  pagegen `1,284/1,488`; base projection `2,677` slots, pagegen `899/1,040`.
  No engine run; report in `docs/phase7-report.md`.
- D1 sibling labels: `Talent Level of Metalstar` (Bloodstar) and `Talent Level
  of Trap Launcher` (Trap Priming) are plain-text x labels in source-reviewed
  carriers. Bloodstar keeps the `max(..., 0.1)` clamp from `combatTalentScale`
  inside the `{{cs}}` x expression
  (`game/addons/tome-orcs/tome-orcs/data/talents/steam/mechstar.lua:31,67,76-81`;
  `game/modules/tome/class/interface/Combat.lua:1544-1547`); Trap Priming reuses
  the existing `{{trap}}` contract and Trap Launcher mastery endpoints
  (`game/modules/tome/data/talents/cunning/traps.lua:82-85,102-106,763,777,817-850`).
- D2 `Defense` label: plain `Defense` is the derived-stat label for
  `combatDefense()` in Pace Yourself's `{{cs}}` and Trained Reactions' `{{cl}}`
  (`game/modules/tome/data/talents/techniques/tireless-combatant.lua:101-103,121-129`;
  `game/modules/tome/class/interface/Combat.lua:1277-1284,1505-1510`;
  `game/modules/tome/data/talents/techniques/mobility.lua:303-305,354-364`;
  `game/modules/tome/class/interface/Combat.lua:1277-1284,1521-1534,1606-1621`).
- D3 Slumber base literal plus note: `T_SLUMBER:2` emits exact base literal
  `20` and keeps the `T_SANDMAN`-known reduction
  `20 - combatTalentLimit(T_SANDMAN, 12, 4, 10)` as a note outside `desc=`.
  The literal review path carries notes without moving the slot out of the
  `literal` bucket (`game/modules/tome/data/talents/psionic/slumber.lua:33-38,72-78,108`).
- D4 conditional-fragment artifact: `T_STEALTH:0` is excluded from
  exported/declared slots with reason `conditional_fragment_artifact` and source
  `game/modules/tome/data/talents/cunning/stealth.lua:41-47,141-153,187-190` +
  `game/engines/default/engine/interface/ActorTalents.lua:85`. The raw extractor
  record stays private, the description is unchanged except no placeholder, and
  pagegen's general missing-placeholder failure is not weakened.
- Cooldown-base precedent extended: `T_HOLD_THE_GROUND:1` = `12` and
  `T_INNER_POWER:2` = `10` follow the phase-6 `T_CONTINGENCY:1` base-literal
  precedent for `getTalentCooldown(t)`; runtime cooldown modifiers are not
  folded into the literal
  (`game/modules/tome/data/talents/misc/races.lua:747,768` and
  `game/modules/tome/class/Actor.lua:6865-6894`;
  `game/modules/tome/data/talents/spells/enhancement.lua:161,192-195` and
  `game/modules/tome/class/Actor.lua:6865-6915`).
- `T_SKULLCRACKER:0` is equipment/state-dependent (headgear, Strength,
  `combat_dam`, `rescaleDamage = dam^1.04`), so it uses variable text plus a
  preserved note instead of a guessed numeric literal
  (`game/modules/tome/data/talents/techniques/thuggery.lua:35-48,71-78`;
  `game/modules/tome/class/interface/Combat.lua:1467-1471`).

### 2026-12-15

- Started phase 6 easiest-first cohort v2: 75 mapped failing pages with one
  blocking slot each (157 slots, 75 blockers), selected deterministically by
  total slots then talent id. Manifest: `fixtures/cohort-v2.json`; triage:
  `docs/phase6-triage.md`; plan/board: `docs/phase6-plan.md`,
  `docs/phase6-tasks.md`. Work classes: 29 static literals, 10 exact plain
  literals, 29 existing-template carriers, 6 variable rows, 1 nested-format
  artifact (`T_AETHER_AVATAR:0` excluded from declared slots, not annotated).
- D1 approved: `T_TAKE_DOWN:1` uses the exact formula with the `Unarmed
  Mastery` talent-level label. D2: Device Mastery exact base formula + note
  for `disarm_bonus`. D3: Spinning Backhand exact plain literal, no nested
  template in `{{cs}}` x. D4: exclude Aether Avatar nested-format slot.
- `T_AETHER_AVATAR:0` is a nested `getSpellsList` tformat `%d` inside the outer
  `%s`; it has no top-level span and is not a wiki scaling slot.

### 2026-12-14

- F6 closeout: fresh base + DLC extraction both had 0 failures, and their
  `phase1.jsonl` hashes match `ts5-post-f2b2` exactly, so the extractor did not
  drift. Combined projection is `3178 ok / 472 no_annotation / 37 needs_manual
  / 13 unsupported / 57 literal / 12 variable`; pagegen is `75/75`; base is a
  clean subset. The parity re-audit with `trap` covers 1,231 comparable pages:
  656 zero-mismatch, 575 mismatch (137 stale / 706 template-choice / 40
  formula / 215 unknown-version); `trap` is 14, all template-choice. The
  zero-mismatch drop versus B4 reflects newly comparable generated slots on
  stale cached pages, not extractor regression. Report:
  `docs/phase5-report.md`.
- F5 notes rule: generated `desc=` is engine text only. `assemble_page` emits a
  separate `notes` list from the reviewed notes on the slots actually used,
  first-appearance order, deduplicated by `(text, source_ref)`. An existing wiki
  `===Notes===` section is preserved verbatim in `existing_notes`, stopping at
  the next heading, `<noinclude`, or `[[Category:` footer. No prose diffing of
  the current `desc=`.
- F2d variable text channel: equipment/state slots emit descriptive plain text
  per slot (`status: "variable"`), never a new wiki template and never a guessed
  number. The exact dependency and `path:line` stay in the slot `notes`, outside
  `desc=`. Pagegen rejects template markup, `<x>`, and `#slot` in the text.
- F3 anomalies: `T_ANOMALY_DISPLACEMENT_SHIELD:0` and
  `T_ANOMALY_FLAWED_DESIGN:1` use that variable channel with text
  `a randomized value`; the note records the stubbed `rng.avg` dependency.
  `T_SHALOREN_SPEED:0` emits the approved exact literal
  `100 * combatStatScale(max(Dexterity, Magic), 0.1, 0.476)`.
- F4 last six pages: `T_TIME_STOP:0` and `T_ENTROPY:0` use the approved
  PM/Extension fragments `max(1, ceil(floor(floor(inner) * PM) * Extension))`
  with `ctl|4|1|3` and `cts|1|7`; `T_DEFILING_TOUCH:1` is the exact literal
  `(1 - combatTalentLimit(max(1, Talent Level - 4), 0, 0.95, 0.55)) * 100`
  (`cursed-aura.lua:42-43,274`); `T_BALANCE:2`, `T_BLOCK:0`, and
  `T_DIG_OBJECT:0` use the variable channel.
- The 75-page cohort now assembles `75/75` with no unresolved cohort slots;
  combined projection is `ok 3178 / no_annotation 472 / literal 57 /
  needs_manual 37 / unsupported 13 / variable 12` over 3769.

### 2026-12-13

- Antimagic Shield is emitted as its exact base formula
  `floor(max(combatTalentMindDamage, combatTalentPhysicalDamage))` plus a
  preserved note. The note records that the base is exact without the
  `T_TRICKY_DEFENSES` prodigy and that the prodigy multiplies it by
  `1 + combatStatScale(Cun, 0.1, 0.5)` (`antimagic.lua:133-138`;
  `uber/cun.lua:77`). The note stays outside `desc=`; the slot is not sampled
  and not variable text.

### 2026-12-10

- F1 source review (`docs/phase5-triage.md`, `## Card F1 outcome`) resolved 13
  exact/literal and 7 sampled slots. User-confirmed display labels:
  `Golem Level` for `T_GOLEM_DESTRUCT:1` and `Combat Training Mastery` for
  `T_GOLEM_ARMOUR:1/2/3`. Formulas are unchanged by the labels.
- Equipment/state-dependent slots use variable text plus a preserved note, not
  a guessed numeric formula. Pagegen must accept only an explicit variable
  record; an unrecorded sampled slot still fails closed. This policy covers the
  five equipment and two state slots in the F1 review and is the intended shape
  for the remaining state-dependent rows.
- `Character Level` is an approved plain literal label. It is used for
  `T_DIRGE_OF_FAMINE:0` and `T_UNARMED_MASTERY:1` without a new wiki template.
- Extension-state composite rows use the exact expanded symbolic formula
  `ceil(floor(floor(value) * PM) * Extension)` (the `getExtensionModifier`
  helper at `chronomancy/chronomancer.lua:188-201`) rather than staying sampled.
  This applies to `T_SEE_THE_THREADS:0`, `T_STATIC_HISTORY:0`, `T_TWIST_FATE:0`,
  and the existing `T_TIME_STOP:0`/`T_ENTROPY:0` rows.
- `T_UNARMED_MASTERY:1` is approved as the plain literal
  `0.5 * Character Level` (`techniques/unarmed-training.lua:73`).
- The two stubbed-randomness anomaly slots
  (`T_ANOMALY_DISPLACEMENT_SHIELD:0`, `T_ANOMALY_FLAWED_DESIGN:1`) use the
  variable-text-plus-note representation. The inner `combatScale` x is
  deterministic, but the displayed `rng.avg` value is not; no numeric formula
  or distribution claim is emitted (`anomalies.lua:28-31,39-42`).
- `T_SHALOREN_SPEED:0` is an exact literal, not a sampled row:
  `100 * combatStatScale(max(Dexterity, Magic), 0.1, 0.476)` (`races.lua:173`;
  `Combat.lua:1574-1589`). The unsupported verdict came from differing discovery
  arguments, not randomness.

### 2026-12-08

Arithmetic post-transforms (B3): the extractor accepts a small allowlist of
arithmetic wrappers around a recorded primitive, each verified to reproduce the
formatted value in every recorded context: multiply/divide by a numeric constant
(`Combat.lua:1505` `combatScale`, `:1544` `combatTalentScale`), limit
(`Combat.lua:1521` `combatLimit`, `:1606` `combatTalentLimit`), `100 - x`
(`subfrom:100`), and one-sided `math.min`/`math.max` clamps. Selected 17 slots
(net +17 `ok`). Plain multiply/divide recovered nothing because the remaining
composite rows wrap unrecorded helpers or accessors.

Evidence rule for `100 - x`: accept on exact all-context reproduction, an
integer subtrahend, and a reviewer-verified talent-local expression. Clamps
additionally require a recorded context that crosses the bound, because a bound
that is never crossed is unverifiable. The 12 accepted `subfrom` slots and their
citations are tabulated in `record.py` (for example `psionic/absorption.lua:35`,
`psionic/solipsism.lua:144`, `cursed/punishments.lua:66`, `gifts/slime.lua:46`,
`chronomancy/threaded-combat.lua:274`, and the orcs addon
`steam/gunslinging.lua:254`). The numeric guard cannot enforce the citation
table, so future accepted `subfrom` slots need the same citation review;
everything else fails closed with its prior sampled reason. `T_DREAM_CRUSHER:3`
is a known coincidental affine fit and stays sampled.

Context loading (B4): the 92-talent sample pipeline writes `contexts.json` and
was context-aware, while `extract --all` writes `contexts.jsonl` and the
exporter read only `contexts.json`. Every `cl`/`cs` `x` slot therefore carried
`no_contexts`, and context-dependent expressions were never verified in the
full index. `export.load_rows` now reads both layouts, and DLC source strings
(`@1.7.6/data-<addon>/...`) resolve to the addon tree (direct or nested layout)
with the existing path-escape and symlink checks. B4 moved 108 base / 114
combined manual slots to `ok` and 219/261 sampled slots to `ok`; the sampled
moves are limited to prior reasons `no_transform_fit` and
`stat_derived_arguments`. `conditional_value`, `transform_unsupported`, and
`ambiguous_*` evidence is never overridden by a grid fit, so the sample drops
from 332 to 326: six slots that had prior conditional/unsupported reasons
(`T_BLENDED_THREADS:0`, `T_DIMENSIONAL_SHIFT:0`, `T_GOLEM_ARMOUR:1/2/3`,
`T_PREDATOR:3`) now stay sampled. Full-index export of these gains requires
`--detail full`; summary artifacts drop per-context calls. Remaining manual
slots are `no_source_candidate` from `=[C]` callers or `unverified_x`
(`T_EMERGENCY_STEAM_PURGE:3`, `T_SUPERNOVA:3` in the DLC).

### 2026-12-07

`Template:Ctl` mastery parameter: proceed as if the fifth positional mastery
parameter works. The wiki edit is deferred and treated as trivial; do not block
mastery-fragment planning, page updates, or the next phase on it. The exporter
already emits `{{ctl|limit|low|high|raw|mastery}}` and stays unchanged. Re-run
the page-parity audit after the wiki edit actually lands, and publish mastery
fragments only once that re-audit is reviewed.

Phase-3 decisions from the user (plan: `docs/phase3-plan.md`, board:
`docs/phase3-tasks.md`):

- DLC runs use a generated overlay root under `/tmp/opencode/` that symlinks the
  pinned `engine`/`mod`/`data`/`thirdparty` entries and exposes the four DLC
  directories under `game/addons`. Do not copy addons into, or otherwise
  modify, the pinned `tome-1.7.6` worktree. This supersedes the 2026-12-02 copy
  decision below.
- Allowlist all four official DLCs (`ashes-urhrok`, `cults`, `orcs`,
  `possessors`); `possessors` records `addon_version: null`.
- Per-talent origin metadata is `source_kind` plus `addon_id`; do not build a
  per-talent source file/line index in phase 3.
- B2 coverage is the next priority after B1; C1 waits for B2 and a wiki-batch
  go-ahead.
- For raw ``getTalentLevelRaw`` observation slots (``ActorTalents.lua:906``),
  the ``gtl`` template takes talent-level endpoints 1 and 5, not the
  post-transform ``raw-1``/``raw-5`` arg values. ``raw-0`` is excluded because
  0 means untrained and is outside the documented 1-5 range; the slot transform
  must reproduce the recorded raw values from 1 and 5 or the slot fails closed.

### 2026-12-02

Wiki template extension: `{{ctl}}` mastery parameter (code shipped, wiki edit
queued). `combatTalentLimit` takes a sixth argument, the mastery override, and
the original template had nowhere to put it, so Gnaw-style slots stayed
`needs_manual`. The agreed syntax is `{{ctl|limit|low|high|raw|mastery}}`: the
mastery is the fifth parameter and `raw` keeps its position, so a mastery
without `raw` leaves a blank fourth parameter
(`{{ctl|10|3|7||1.1}}`). The exporter emits it now; the `Template:Ctl` change
is queued for the wiki mass edit and specified in `docs/wiki-templates.md`.
Until that edit lands the fifth parameter is inert on the wiki (MediaWiki drops
unknown parameters), so do not publish these fragments before the template
change.

Scope and sources:

- Owner: a single-person project for now. No named delegate is needed for the
  shared `backend/runtime.py`; re-ask before that helper lands.
- DLC: copy the four addon directories from `~/code/t-engine4/game/addons/`
  (`tome-ashes-urhrok`, `tome-cults`, `tome-orcs`, `tome-possessors`) into the
  1.7.6 worktree. Hardcoding that path is acceptable because development
  happens on this machine. Add a sync tool when a run needs one, and confirm
  each addon's version before relying on it. **Superseded 2026-12-07:** use the
  generated overlay root instead; do not modify the pinned worktree.
- Wiki templates: the fourteen templates on
  <https://te4.org/wiki/Scaling> are the phrasebook. Parameter order was
  verified from each `Template:` page's `?action=raw` source on 2026-12-02 and
  is recorded in `docs/wiki-templates.md`.
- Wiki text: `~/code/tome-wiki-updates/talents/*/page`, with a sibling
  `metadata.json` per page. Prefer pages from 1.7.6, then 1.7.4, using
  `revision_timestamp` as the proxy. Build a `talent_id -> page` index from
  `metadata.json:talent_id`; the cache currently maps 1516 ids across 1602
  page directories. The index may be committed as a temporary mapping.
- Scope order: prodigies next, inscriptions when practical, never `T_ATTACK`.
- Interacting with the live wiki is out of scope; only read-only fetches of
  `Scaling` and `Template:` pages are allowed.

First export:

- Start with ten talents that already have 1.7.6-era text, reviewed by hand
  before any wider run. Chosen for coverage rather than at random:
  `T_ARMOUR_TRAINING` (conditional `×1.5`, `cts`), `T_RAMPAGE` (`mul100`),
  `T_DANGER_SENSE` (`neg`, `mul100`, four call families),
  `T_DOOM_SPIRAL` (`ctwd` + `ctspd`), `T_GNAW` (`ctl` + `ctstd` + floor),
  `T_REABSORB` (`offset` + `ctmd`), `T_ANOMALY_TEMPORAL_STORM` (`combatScale`
  with a scale), `T_DIRGE_ADEPT` (`getTalentLevel` observation),
  `T_HEIGHTENED_SENSES` (the `Scaling` page's own `combatScale` example), and
  `T_IMPALE` (mixed `ctwd`/`ctmd`/`ctl`).
- Produce two objects:
  1. `talent_id -> description` with every scaling span replaced by
     `#slot{TALENT:ordinal}`;
  2. `slot_id -> {fragment, notes, call, transform, evidence}`.
- The full-index export waits for that review.
- Notes: none by default. Include only notes that already exist, tagged
  `llm_generated`; the three reviewed condition entries are tagged
  `source_reviewed` instead. Do not synthesise new notes for the first pass.

Transform policy:

- Fold only pure display-unit conversions (`mul100`, `div100`, `mul10`) into
  the template parameters.
- Write every other transform visibly in the sentence: `({{ctspd|20|200}} / 2)`,
  `10 + {{ctmd|15|30}}`, and mark equipment or resource premises in the notes
  section instead of the sentence or the parameters.
- Record `floor`/`ceil`/`round` in the slot data but do not mark it in markup.
  All sixteen pages checked ignore it, and `Scaling` states that no rounding
  convention exists. Evidence table in `docs/wiki-templates.md`.
- Earthen missiles independently confirms the mapping: the page writes
  `([20]200{{ctspd}} / 2)` and `([20]200{{ctspd}} / 12)`, which are exactly the
  extractor's `scale:1/2` and `scale:1/12` on `combatTalentSpellDamage`.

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
