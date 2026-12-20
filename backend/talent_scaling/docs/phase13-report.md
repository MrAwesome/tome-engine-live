# Phase 13 closeout report

Status: complete, closed 2026-12-20. Phase 13 added explicit wiki links for the
two resolved-slot talent symbols `Extension` and `Resilience` at the pagegen
boundary. No engine extraction was rerun; no wiki page was edited, no artifact
was tracked, and nothing was published or pushed.

Board: [`phase13-tasks.md`](phase13-tasks.md). Plan:
[`phase13-plan.md`](phase13-plan.md). Triage:
[`phase13-triage.md`](phase13-triage.md). Unmapped backlog:
[`unmapped-backlog.md`](unmapped-backlog.md).

Phase-13 QA/evidence used the private frozen artifacts at
`backend/talent_scaling/.artifacts/ts5-f6` (`combined-full`, `base-full`,
`overlay`), the phase-12 raw-record snapshot
`/tmp/opencode/phase12-current-export`, and the pinned read-only wiki-cache
commit `8a2b5aa4` extracted to `/tmp/opencode/phase12-wiki-cache-8a2b5aa4/talents`.
The live cache at `/home/glenn/code/tome-wiki-updates` was externally
dirty/advanced to `ecbc41bf-dirty` and was not modified, reset, or cleaned.
Private P13-2 evidence is under `/tmp/opencode/phase13-p2-*`.

## Measured baseline and final state

Combined projection over the frozen `ts5-f6` `combined-full` rows with the
`ts5-f6` `overlay` source root; base projection uses the same renderer with the
pinned `tome-1.7.6` source root. No engine run.

| Measure | Phase-12 final / phase-13 start | Phase-13 final |
| --- | ---: | ---: |
| Combined slots | 3,763 | **3,763** |
| Combined buckets | 3263 ok / 53 no_annotation / 19 needs_manual / 0 unsupported / 342 literal / 86 variable | **3263 ok / 53 no_annotation / 19 needs_manual / 0 unsupported / 342 literal / 86 variable** |
| Base slots | 2,675 | **2,675** |
| Base buckets | 2332 ok / 21 no_annotation / 19 needs_manual / 0 unsupported / 243 literal / 60 variable | **2332 ok / 21 no_annotation / 19 needs_manual / 0 unsupported / 243 literal / 60 variable** |
| Mapped pages assembling | 1,303/1,303 | **1,303/1,303** |
| All-talent pagegen | 1,437/1,488 | **1,437/1,488** |
| Base pagegen | 1,011/1,040 | **1,011/1,040** |
| Mapped generated descriptions with wiki links | 0/1,303 | **44/1,303 pages; 47 links** |
| Unmapped failing backlog | 51 talents / 72 blockers | **51 talents / 72 blockers** (deferred, tracked) |

Bucket deltas are zero and totals reconcile:

- **Combined vs phase 12:** `ok 3263→3263 (0)`, `literal 342→342 (0)`,
  `variable 86→86 (0)`, `no_annotation 53→53 (0)`, `needs_manual 19→19 (0)`,
  `unsupported 0→0 (0)`; total delta `0`.
- **Base vs phase 12:** `ok 2332→2332 (0)`, `literal 243→243 (0)`,
  `variable 60→60 (0)`, `no_annotation 21→21 (0)`, `needs_manual 19→19 (0)`,
  `unsupported 0→0 (0)`; total delta `0`.

All phase-13 changes are boundary-only generated-description link replacements
over the frozen rows; no slot status or bucket moved. The final measured counts
match decision D4 exactly.

## Merged cards and fixes

Phase-13 progress docs are commits `b5ad514` (board/plan/triage start) and
`d9edcbc` (P13-1 merge record). P13-2 is this docs closeout commit.

| Card | Commit(s) | Result |
| --- | --- | --- |
| P13-1 resolved-slot talent symbol links | `5728a01` | Added explicit `wikitext.TALENT_SYMBOL_TITLES` map and masked/idempotent `wikitext.link_talent_symbols`; `pagegen._render` applies it only to resolved slot text before `normalize_description`, leaving raw description prose/templates/links/placeholders/`<noinclude>`, records, notes, and `existing_notes` untouched; mapped generated descriptions have exactly `47` aliases on `44` pages (`Extension` `37`/`34`, `Resilience` `10`/`10`), `T_STONE_FORTRESS` raw prose stays bare, scans clean, buckets/pagegen unchanged; `951` tests OK (`6` skipped). |
| P13-2 QA, evidence, and closeout | docs closeout (this docs commit) | Independently re-measured full suite, frozen projections/pagegen, mapped link/defect scans, and clean checks; docs closeout only; no code, test, fixture, artifact, or wiki change. |

## Decisions actually taken

- **D1 — Explicit map only.** `Extension` maps to
  `[[Extension (talent)|Extension]]` and `Resilience` maps to
  `[[Resilience (talent)|Resilience]]`, using pinned cache metadata
  `wiki_title`s. No arbitrary talent-name/prose auto-linking; unmapped tokens
  and substrings inside longer words stay unchanged.
- **D2 — Resolved slot text only.** Linking runs in pagegen slot substitution
  before description normalization, never in raw description prose/templates,
  notes, existing notes, or raw records. `T_STONE_FORTRESS` prose
  `"Resilience of the Dwarves"` remains bare.
- **D3 — Protect constructs/idempotence.** The helper masks templates, links,
  placeholders, and `<noinclude>` blocks during whole-word replacement, then
  restores them verbatim; output stays deterministic/idempotent and preserves
  P12-1 newline and P11-5 markup guarantees.
- **D4 — Buckets/pagegen preserved.** Combined/base slot buckets and pagegen
  counts above match the phase-12 baseline with zero deltas. No tracked
  artifacts, engine run, wiki edits, or push.
- **D5 — Triage/closeout evidence.** Triage records per-slot symbol scope and
  the raw-prose exclusion; P13-2 re-measures evidence and closes docs without
  code edits.

## Resolved-slot link scope and raw-prose exclusion

Mapped generated-description scan over all `1,303` mapped pages:

| Symbol | Slots | Occurrences | Mapped pages | Link form |
| --- | ---: | ---: | ---: | --- |
| `Extension` | 37 | 37 | 34 | `[[Extension (talent)|Extension]]` |
| `Resilience` | 10 | 10 | 10 | `[[Resilience (talent)|Resilience]]` |
| **Total** | **47** | **47** | **44** | |

Exact affected slots (also listed in [`phase13-triage.md`](phase13-triage.md)):

- `Extension` (`37`): `T_ARROW_ECHOES:0`, `T_ARROW_ECHOES:1`,
  `T_ATTENUATE:1`, `T_BANISH:2`, `T_BRAID_LIFELINES:0`, `T_BREACH:1`,
  `T_CELERITY:1`, `T_COMMAND_BREATHE:3`, `T_DIMENSIONAL_ANCHOR:0`,
  `T_ENTROPY:0`, `T_GRAVITY_WELL:1`, `T_GUARDIAN_UNITY:3`, `T_HASTE:1`,
  `T_INVIGORATE:0`, `T_MATERIALIZE_BARRIER:1`, `T_PHASE_PULSE:2`,
  `T_PRECOGNITION:1`, `T_REDUX:1`, `T_SEAL_FATE:0`, `T_SEE_THE_THREADS:0`,
  `T_SPATIAL_TETHER:0`, `T_STATIC_HISTORY:0`, `T_STOP:2`,
  `T_TEMPORAL_FUGUE:0`, `T_TEMPORAL_REPRIEVE:0`, `T_TIME_DILATION:1`,
  `T_TIME_SKIP:1`, `T_TIME_STOP:0`, `T_TWIST_FATE:0`,
  `T_WARDEN_S_FOCUS:1`, `T_WARP_BLADE:1`, `T_WARP_MINES:4`,
  `T_WEAPON_MANIFOLD:4`, `T_WEAPON_MANIFOLD:8`, `T_WEAPON_MANIFOLD:12`,
  `T_WEBS_OF_FATE:0`, `T_WORMHOLE:2`.
- `Resilience` (`10`): `T_FIRE_DRAKE:0`, `T_HYDRA:0`, `T_JELLY:0`,
  `T_MINOTAUR:0`, `T_RIMEBARK:0`, `T_RITCH_FLAMESPITTER:0`, `T_SPIDER:0`,
  `T_STONE_GOLEM:0`, `T_TURTLE:0`, `T_WAR_HOUND:0`.

The per-page link distribution matches this expected slot scope exactly:
`37` `Extension` links on `34` pages and `10` `Resilience` links on `10`
pages, `44` distinct link pages, `0` malformed/other/unbalanced links, and
`0` bare mapped symbols in resolved-slot text. Raw description prose contains
`0` generated links; the one remaining bare mapped word outside links is the
intentional false positive `T_STONE_FORTRESS` raw prose
`"Resilience of the Dwarves"`, which must remain unlinked.

## Link and defect scans

After counts are measured by P13-2 over the current renderer and the frozen
`ts5-f6` raw records from `/tmp/opencode/phase12-current-export` against the
pinned `8a2b5aa4` cache snapshot (`/tmp/opencode/phase13-p2-scan.py`,
`/tmp/opencode/phase13-p2-scan.log`). Before counts are phase-12 final /
phase-13 start.

| Scan | Before (phase-13 start) | After (phase-13 final) |
| --- | ---: | ---: |
| Mapped generated descriptions with wiki links | 0 / 1,303 | **44 / 1,303 pages; 47 links** |
| `Extension` links / pages | 0 / 0 | **37 / 34** |
| `Resilience` links / pages | 0 / 0 | **10 / 10** |
| Malformed / unexpected / unbalanced links | 0 | **0** |
| Bare mapped symbol in resolved-slot text | n/a (unlinked) | **0** |
| Raw description prose links (incl. `T_STONE_FORTRESS`) | 0 | **0** (`T_STONE_FORTRESS` prose stays bare) |
| Raw engine `<p>/<span>/<ul>/<li>` tags | 0 | **0** (0 pages with any raw HTML tag) |
| Known / any engine entities | 0 / 0 | **0 / 0** |
| Tabs / CR / blank-line runs | 0 / 0 / 0 | **0 / 0 / 0** |
| Non-idempotent mapped descriptions | 0 | **0** |
| `#slot{` placeholders / unresolved `<x>` | 0 / 0 | **0 / 0** |
| Trailing / leading / outer whitespace | 0 / 0 / 0 | **0 / 0 / 0** |
| Italic `''* ` pseudo-list hits | 0 | **0** (six bullet pages preserve `104` items) |
| Baseline `error!` text leak | 0 | **0** |
| Raw records / slot fragments | phase-12 snapshot | **unchanged** vs phase-12 snapshot and P13-1 projection |

Preservation over the `1,303` mapped descriptions: `1,244` pages carry
templates (`{{...}}`) preserved; `1,106` have paragraph separation; `88` pages
carry `115` aggregate slot notes matching used slots with zero mismatches; `11`
pages preserve cached `existing_notes` verbatim with zero mismatches. Adjacent
nonblank-line defect pages remain `0` with the `22` exception pages / `165`
pairs from phase 12.

## Tests, measurements, and clean checks

Commands run in the P13-2 worktree (`d9edcbc`, containing P13-1 `5728a01`); no
engine run:

```sh
python3 -m unittest discover -s backend -p 'test_*.py'
# Ran 951 tests in 8.942s; OK (skipped=6)

python3 -m unittest discover -s backend -p 'test_talent_scaling.py'
# Ran 776 tests in 6.923s; OK (skipped=3)
```

Frozen projection evidence (`/tmp/opencode/phase13-p2-projection.py`,
`/tmp/opencode/phase13-p2-projection.log`; fresh snapshot under
`/tmp/opencode/phase13-p2-projection`):

```text
combined talents 1488 slots 3763 buckets {'literal': 342, 'needs_manual': 19, 'no_annotation': 53, 'ok': 3263, 'variable': 86}
combined all_pagegen 1437/1488 fails 51
base talents 1040 slots 2675 buckets {'literal': 243, 'needs_manual': 19, 'no_annotation': 21, 'ok': 2332, 'variable': 60}
base all_pagegen 1011/1040 fails 29
```

Mapped link/record scan evidence (`/tmp/opencode/phase13-p2-scan.py`,
`/tmp/opencode/phase13-p2-scan.log`):

```text
mapped_pagegen 1303/1303 failures 0
raw_records_unchanged {'phase12_slots_unchanged': True, 'phase12_talents_unchanged': True, 'p13p1_slots_unchanged': True, 'p13p1_talents_unchanged': True}
```

Clean checks:

```sh
git -C /home/glenn/code/t-engine4-worktrees/tome-1.7.6 describe --tags --always --dirty
# tome-1.7.6
git -C /home/glenn/code/t-engine4-worktrees/tome-1.7.6 rev-parse HEAD
# 624a67329fe2ad440c5b344785a9c73fcf22ae63
git -C /home/glenn/code/t-engine4-worktrees/tome-1.7.6 status --porcelain
# empty
sha256sum backend/talent_scaling/.artifacts/ts5-f6/{combined-full,base-full}/phase1.jsonl
# combined 79a92e66e60c819a3ecc8ef0a47ad55b5fa8ea9f0acbe268cd8bd3266da2b11e
# base     9209a05f1a20f84f856d9d89bb82715edcaf8673e66eb6cffd189c164e8f385c
git ls-files backend/talent_scaling/.artifacts
# empty
```

Worktree commit `5728a01` (P13-1) changed only
`backend/talent_scaling/pagegen.py`, `backend/talent_scaling/wikitext.py`,
`backend/test_talent_scaling.py`, and `backend/talent_scaling/docs/phase13-triage.md`;
the P13-2 docs commit changes only the allowed phase-13 docs. The pinned
`tome-1.7.6` worktree is clean at `624a67329fe2ad440c5b344785a9c73fcf22ae63`,
the frozen phase-1 hashes are unchanged, no artifacts are tracked, and the live
wiki cache repo was left untouched (externally dirty/advanced at
`ecbc41bf-dirty`). All P13-2 wiki-cache reads used the pinned `8a2b5aa4`
snapshot under `/tmp/opencode/phase12-wiki-cache-8a2b5aa4`.

## Remaining gaps and next starting point

- **Unmapped failing talents:** `51` talents / `72` blockers remain tracked in
  [`unmapped-backlog.md`](unmapped-backlog.md), deferred pending a page-mapping
  or page-creation decision.
- **Publication gate:** `Template:Trap` remains a publication dependency; no
  wiki page edits or publication occurred.
- **Broad page-parity / formula-review backlog** from phase 5 remains open and
  separate from this symbol-link pass.
- **No next phase board is active.** Phase 13 is complete and closed; start any
  next phase only with a new board/decision.
