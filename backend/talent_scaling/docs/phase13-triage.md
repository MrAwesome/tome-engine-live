# Phase 13 triage: resolved-slot talent symbol links

Status: complete, closed 2026-12-20. Read-only triage from the frozen
`ts5-f6` phase-12 final renderer/projection, private snapshot
`/tmp/opencode/phase12-current-export`, and pinned wiki cache snapshot
`/tmp/opencode/phase12-wiki-cache-8a2b5aa4/talents` (commit `8a2b5aa4`). No
wiki page, engine run, tracked artifact, or source tree was changed.

Plan: [`phase13-plan.md`](phase13-plan.md). Board:
[`phase13-tasks.md`](phase13-tasks.md). Unmapped backlog:
[`unmapped-backlog.md`](unmapped-backlog.md).

## Baseline

| Measure | Phase-12 final / phase-13 start |
| --- | ---: |
| Mapped pages assembling | 1,303 / 1,303 |
| All-talent pagegen | 1,437 / 1,488 |
| Combined slots | 3,763 = 3263 ok / 53 no_annotation / 19 needs_manual / 0 unsupported / 342 literal / 86 variable |
| Base slots | 2,675 = 2332 / 21 / 19 / 0 / 243 / 60 |
| Base pagegen | 1,011 / 1,040 |
| Mapped generated descriptions with wiki links | 0 / 1,303 |
| Unmapped failing backlog | 51 talents / 72 blockers |

## Wiki titles (pinned cache metadata)

- `Extension`: `metadata.json` `wiki_title` =
  `Extension (talent)`; `talent_id` = `T_EXTENSION`; file
  `Extension_(talent)/metadata.json`.
- `Resilience`: `wiki_title` = `Resilience (talent)`; `talent_id` =
  `T_RESILIENCE`; file `Resilience_(talent)/metadata.json`.

Approved display links:

```text
[[Extension (talent)|Extension]]
[[Resilience (talent)|Resilience]]
```

Both pages currently exist in the pinned cache, so these are blue links. If a
future mapped symbol names an existing talent without a page, the same
`[[Name (talent)|Name]]` form can be a red link; do not add unverified mappings
in this card.

## Measured resolved-slot symbols

`Extension` — `37` slots / `37` occurrences / `34` mapped pages:

`T_ARROW_ECHOES:0`, `T_ARROW_ECHOES:1`, `T_ATTENUATE:1`, `T_BANISH:2`,
`T_BRAID_LIFELINES:0`, `T_BREACH:1`, `T_CELERITY:1`,
`T_COMMAND_BREATHE:3`, `T_DIMENSIONAL_ANCHOR:0`, `T_ENTROPY:0`,
`T_GRAVITY_WELL:1`, `T_GUARDIAN_UNITY:3`, `T_HASTE:1`, `T_INVIGORATE:0`,
`T_MATERIALIZE_BARRIER:1`, `T_PHASE_PULSE:2`, `T_PRECOGNITION:1`,
`T_REDUX:1`, `T_SEAL_FATE:0`, `T_SEE_THE_THREADS:0`, `T_SPATIAL_TETHER:0`,
`T_STATIC_HISTORY:0`, `T_STOP:2`, `T_TEMPORAL_FUGUE:0`,
`T_TEMPORAL_REPRIEVE:0`, `T_TIME_DILATION:1`, `T_TIME_SKIP:1`,
`T_TIME_STOP:0`, `T_TWIST_FATE:0`, `T_WARDEN_S_FOCUS:1`, `T_WARP_BLADE:1`,
`T_WARP_MINES:4`, `T_WEAPON_MANIFOLD:12`, `T_WEAPON_MANIFOLD:4`,
`T_WEAPON_MANIFOLD:8`, `T_WEBS_OF_FATE:0`, `T_WORMHOLE:2`.

`Resilience` — `10` slots / `10` occurrences / `10` mapped pages:

`T_FIRE_DRAKE:0`, `T_HYDRA:0`, `T_JELLY:0`, `T_MINOTAUR:0`,
`T_RIMEBARK:0`, `T_RITCH_FLAMESPITTER:0`, `T_SPIDER:0`, `T_STONE_GOLEM:0`,
`T_TURTLE:0`, `T_WAR_HOUND:0`.

Total: **47 slots / 44 mapped pages**.

## False-positive exclusion

`T_STONE_FORTRESS` has the raw description sentence:

```text
When you use your Resilience of the Dwarves racial power your skin becomes
```

Here `Resilience` is part of the racial power name, not the summon-talent
symbol and there is no slot for it. Because linking is applied only to resolved
slot text, this occurrence stays bare. Never run a global description/prose
replace for these words.

## Implementation route

- Add an explicit map (`Extension` → `Extension (talent)`, `Resilience` →
  `Resilience (talent)`) and a boundary helper, e.g.
  `wikitext.link_talent_symbols(text)`, that masks protected templates,
  existing links, placeholders, and `<noinclude>` blocks, replaces whole-word
  mapped symbols with `[[Title|Symbol]]`, and restores the protected text.
- Call the helper on resolved slot text in `pagegen._render` before inserting
  it into the rendered description and before `normalize_description`; do not
  call it on raw description templates/prose, notes, or records.
- Expected witness forms:

```text
T_STOP:2      max(1, ceil(floor(ceil({{cts|2.3|4.3}}) * PM) * [[Extension (talent)|Extension]]))
T_WAR_HOUND:0 floor({{cs|Talent Level|5|0|10|5}}) + [[Resilience (talent)|Resilience]] turns ...
T_STONE_FORTRESS ... use your Resilience of the Dwarves racial power ...  (bare, unlinked)
```

Tests must cover the affected witnesses, multiple slots on one page
(`T_WEAPON_MANIFOLD`, `T_ARROW_ECHOES`), protected templates/links/placeholders/
`<noinclude>`, longer-word/unmapped tokens, false-positive prose, raw
slot/record/note immutability, and idempotence. Old pagegen expectations with
bare symbols are updated to the linked forms.

## QA targets

- Full unit suite: `>=943` OK, `6` skipped, zero failures.
- Frozen D6 counts/pagegen unchanged from the baseline table above.
- Mapped generated desc: exactly `47` expected links on `44` pages
  (`37` `Extension` / `34` pages; `10` `Resilience` / `10` pages), all
  well-formed with exact alias text; no other/malformed links; no raw prose
  link.
- Existing raw tags/known entities/tabs/CR/blank runs/non-idempotence/
  placeholders/unresolved `<x>`/edge whitespace/`error!` scans remain `0`;
  templates/notes/existing notes preserved.
- Pinned `tome-1.7.6` clean; no tracked artifacts; cache repo untouched.

## P13-1 outcome (2026-12-20)

P13-1 added the explicit `TALENT_SYMBOL_TITLES` map and
`wikitext.link_talent_symbols` boundary helper (`Extension` ->
`[[Extension (talent)|Extension]]`, `Resilience` ->
`[[Resilience (talent)|Resilience]]`).  The helper masks templates, links,
placeholders, and `<noinclude>` blocks, replaces whole-word mapped symbols,
and restores protected text verbatim; `pagegen._render` calls it only on
resolved slot text before `normalize_description`, leaving raw descriptions,
prose, slot records, notes, and `existing_notes` untouched.  Tests:
`Phase13P1TalentSymbolLinkTests` covers the explicit map, 37/34 and 10/10
scope, `T_STOP`/`T_WEAPON_MANIFOLD`/`T_ARROW_ECHOES` Extension witnesses,
`T_WAR_HOUND` Resilience witness, protected constructs, longer-word/unmapped
tokens, `T_STONE_FORTRESS` raw prose exclusion, raw immutability, notes, and
idempotence; old pagegen expectations for affected witness rows were updated.
Full suite: `951` tests OK, `6` skipped.  Read-only frozen `ts5-f6` projection
(combined `source_root=overlay`, base pinned `tome-1.7.6`) confirms D4
unchanged: combined `3,763 = 3263 ok / 53 no_annotation / 19 needs_manual /
0 unsupported / 342 literal / 86 variable`, base `2,675 = 2332 / 21 / 19 /
0 / 243 / 60`, all pagegen combined `1,437/1,488`, base `1,011/1,040`,
mapped pagegen `1,303/1,303`.  Mapped generated-desc link scan: exactly `47`
well-formed links on `44` pages (`37` Extension / `34` pages, `10` Resilience
/ `10` pages), exact aliases and expected per-page scope; `0` other or
malformed links; `1` bare mapped symbol outside links (`T_STONE_FORTRESS` raw
prose `Resilience of the Dwarves`), `0` raw-prose links; raw tags, known
entities, tabs, CR, blank runs, placeholders, unresolved `<x>`, edge
whitespace, non-idempotence, pseudo-lists, and `error!` all `0`; templates
(`1,244` pages), notes (`88` pages / `115` notes), and `existing_notes` (`11`
pages) preserved with no mismatches.  No tracked artifacts, engine run, wiki
edit, or push.

## P13-2 outcome (2026-12-20)

P13-2 independently re-measured the phase-13 evidence with no code, test,
fixture, artifact, or wiki-cache edits.  Full suite: `951` tests OK, `6`
skipped; `test_talent_scaling.py` `776` tests OK, `3` skipped.  Frozen
`ts5-f6` projections (combined `source_root=overlay`, base pinned
`tome-1.7.6`) match D4 with zero deltas: combined `3,763 = 3263 ok / 53
no_annotation / 19 needs_manual / 0 unsupported / 342 literal / 86 variable`,
base `2,675 = 2332 / 21 / 19 / 0 / 243 / 60`, mapped pagegen `1,303/1,303`,
all pagegen combined `1,437/1,488`, base `1,011/1,040`.  Mapped
generated-desc scans over the `1,303` mapped pages using the pinned `8a2b5aa4`
cache snapshot: exactly `47` well-formed links on `44` pages (`Extension`
`37`/`34`, `Resilience` `10`/`10`), exact aliases and expected per-slot/page
scope, `0` malformed/other links, `0` bare mapped symbols in resolved-slot
text, `0` raw-prose links; `T_STONE_FORTRESS` prose `"Resilience of the
Dwarves"` remains bare.  Raw tags, known/any entities, tabs, CR, blank runs,
non-idempotence, placeholders, unresolved `<x>`, edge whitespace, pseudo-lists,
and `error!` all `0`; templates (`1,244` pages), notes (`88` pages / `115`
notes), and `existing_notes` (`11` pages) preserved with no mismatches; raw
records and slot fragments unchanged versus the frozen phase-12 snapshot and
P13-1 projection.  Clean checks: commit `5728a01` changed only `pagegen.py`,
`wikitext.py`, `test_talent_scaling.py`, and this triage; pinned `tome-1.7.6`
clean at `624a67329fe2ad440c5b344785a9c73fcf22ae63`; frozen phase-1 hashes
unchanged (combined `79a92e66…b11e`, base `9209a05f…385c`); no tracked
artifacts; live wiki cache repo untouched.  Private evidence under
`/tmp/opencode/phase13-p2-*`.  Report:
[`phase13-report.md`](phase13-report.md).
