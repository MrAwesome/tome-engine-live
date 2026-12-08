# Phase 4 page parity audit

Status: read-only audit for card C3, computed from the B4 combined export and
the local wiki cache. No wiki page was edited, no live wiki fetch was made, and
no code or fixture changed.

This audit re-runs the C1 method from
[`phase3-page-parity.md`](phase3-page-parity.md) against the post-B4 export. The
comparison rules, page selection, and mismatch classes are unchanged so the two
audits are comparable. The only methodology additions are:

- fragments that are not a single top-level scaling template are excluded from
  the direct comparison and counted as shapes (C1 had no such fragments);
- the 5-argument `ctl` mastery is treated as supported per the 2026-12-07
  decision: such pages are "updatable, pending template edit", not formula
  mismatches;
- every mismatch is attributed to the export that produced the slot (frozen
  baseline, B3, B4, or the pre-B3 closeout), so a recovery is not mislabelled as
  page staleness.

## Provenance and scope

- Wiki cache (read-only): `/home/glenn/code/tome-wiki-updates/talents` at
  `8a2b5aa4`, clean before and after. 1,602 page directories; 1,516 carry
  `metadata.json:talent_id`; no duplicate ids; 86 carry no talent id. No live
  fetch.
- Page selection: one page per talent id, ranked by `source_release` (1.7.6
  first, then 1.7.4, then other), then newest `revision_timestamp`.
- B4 export baseline:
  `/tmp/opencode/ts4-b4/combined-full-after4/{slots,talents}.json` -- 3,769
  slots, 1,442 talents with slots, 3,127 `ok`.
- Base reconciliation export:
  `/tmp/opencode/ts4-b4/base-full-after4/{slots,talents}.json` -- 2,679 slots,
  1,010 talents with slots, 2,212 `ok`. All 2,679 base slots are present in the
  combined export with identical status and fragment (0 diffs).
- Recovery attribution only (not separate page scopes):
  `/tmp/opencode/ts4-b4/combined-full-before4` (B3 merged, 2,752 `ok`) and the
  frozen C1 export `/tmp/opencode/next-phase-2/final-dlc-combined` (2,730 `ok`).
- Sample: `backend/talent_scaling/fixtures/sample-v1.json` (92 ids), reported
  separately.
- Audit scratch: `/tmp/opencode/ts4-c3/audit.py`, `audit.json`, `run.log`.
  Scratch output is not committed. `audit.json` is deterministic
  (`sha256 63e50c5905cfc4f40620a702439b8f3978edd4645e1ffb9552fb97390eacea93`
  on rerun).

Only `ok` slots whose fragment contains exactly one top-level scaling template
were compared. A comparison passes only on exact argument equality or numeric
equality within a 0.5% page-rounding tolerance. A page is never called correct
on a fitted, folded, or approximate match; affine folds are classified as
template-choice differences, not matches.

The refreshed C1 baseline was reproduced before comparing: the frozen export
gives 1,153 comparable pages, 699 zero-mismatch, 454 mismatch pages, and 728
instances. Classes are 328 stale / 353 template-choice / 47 formula in this
re-run; C1 reported 352 / 48 because `T_RESILIENT_BONES` is deliberately
reclassified below.

## Coverage denominators

| Scope | Requested | Mapped | Unmapped / absent | Pages with comparable fragments | Excluded-shape-only pages | Pages with no `ok` slots | Zero-mismatch pages | Mismatch pages | Mismatch instances | Page calls not compared |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| sample-v1 | 92 | 90 | 2 | 84 | 2 | 4 | 40 | 44 | 99 | 38 |
| full combined | 1,442 | 1,286 | 156 | 1,201 | 10 | 75 | 675 | 526 | 876 | 175 |

- Sample: 92 = 90 mapped + 2 absent (`T_AMBUSCADE`, `T_CRIPPLE`).
  90 = 84 comparable + 2 excluded-shape-only + 4 with no `ok` slots.
  84 = 40 zero-mismatch + 44 mismatch. The 4 no-`ok` pages are
  `T_BLENDED_THREADS`, `T_DIMENSIONAL_SHIFT`, `T_GOLEM_ARMOUR` (reason-preserved
  sampled slots) and `T_RUSH` (no export slots). The 2 excluded-only pages are
  `T_BONE_ARMOUR` and `T_GESTURE_OF_POWER`.
- Full: 1,442 = 1,286 mapped + 156 with no cache page carrying a matching
  `metadata.json:talent_id`. They are not inferred or mapped by title.
  1,286 = 1,201 comparable + 10 excluded-shape-only + 75 with no `ok` slots.
  1,201 = 675 zero-mismatch + 526 mismatch.
- Of the 3,127 combined `ok` slots, 2,869 are on mapped pages: 2,723 comparable
  and 146 excluded shapes. The other 258 `ok` slots are on unmapped pages.
- Of the 2,723 comparable slots on compared pages, 1,896 matched exactly or
  within page rounding and 827 had a slot-level mismatch. The remaining 49
  mismatch instances are page-only calls: a page emits a scaling template with
  no exported fragment. 827 + 49 = 876.
- Sample: 286 comparable slots; 198 matched, 88 slot-level mismatches, 11
  page-only calls. 88 + 11 = 99.
- Excluded-shape-only pages (full, 10): `T_BONE_ARMOUR`,
  `T_EXPLOSION_EXPERT`, `T_FROM_BELOW_IT_DEVOURS`, `T_GESTURE_OF_POWER`,
  `T_HORROR_SHELL`, `T_MECHARACHNID`, `T_NATURE_S_PRIDE`, `T_SECOND_WIND`,
  `T_SKELETON_REASSEMBLE`, `T_UNFLINCHING_RESOLVE`. They have `ok` slots, but
  every one is a multi-template or no-template fragment, so they are outside the
  direct comparison rather than called mismatches.

## Mismatch classes

| Class | Sample instances | Full instances | Full pages (primary class) |
| --- | ---: | ---: | ---: |
| stale page | 49 | 386 | 272 |
| template-choice difference | 42 | 428 | 207 |
| formula/engine difference (our-side review needed) | 8 | 62 | 47 |
| parser limitation | 0 | 0 | 0 |
| **Total** | **99** | **876** | **526** |

`formula/engine difference` is an unresolved disagreement, not a verdict that
the page or the export is right. It remains "our-side review needed".

`parser limitation` is zero: no instance came from failing to parse a page.
Missing pages are not parser limitations; they are the 156 unmapped talents.

### Per template family (full, instances)

| Family | Instances |
| --- | ---: |
| `cts` | 252 |
| `ctl` | 238 |
| `ctspd` | 123 |
| `ctwd` | 51 |
| `cs` | 49 |
| `ctmd` | 49 |
| `cl` | 38 |
| `ctstd` | 29 |
| `gtl` | 19 |
| `ctid` | 9 |
| `ctpd` | 8 |
| `css` | 6 |
| `ctstmd` | 5 |
| **Total** | **876** |

Sample family counts (99 instances): `ctl` 28, `cts` 19, `cs` 12, `ctmd` 9,
`ctspd` 7, `cl` 6, `ctwd` 6, `ctid` 5, `css` 4, `ctpd` 2, `ctstd` 1.

### Per page game version (full, compared pages only)

| Version bucket | Pages | Zero-mismatch pages | Stale inst. | Template-choice inst. | Formula/engine inst. | Mismatch instances |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1.7.6 | 238 | 173 | 0 | 45 | 43 | 88 |
| 1.7.4 | 242 | 161 | 41 | 75 | 0 | 116 |
| older (< 1.7.4) | 302 | 178 | 119 | 74 | 0 | 193 |
| unknown (no `game_version`) | 419 | 163 | 226 | 234 | 19 | 479 |
| **Total** | **1,201** | **675** | **386** | **428** | **62** | **876** |

Sample version buckets: 1.7.6 = 11 instances, 1.7.4 = 14, older = 32,
unknown = 42; total 99. The unknown bucket is a page-metadata gap, not evidence
that those pages are current.

## What changed vs C1

| Measure | C1 (frozen) | B3, pre-B4 | B4 (this audit) |
| --- | ---: | ---: | ---: |
| Comparable pages | 1,153 | 1,159 | 1,201 |
| Zero-mismatch pages | 699 | 696 | 675 |
| Mismatch pages | 454 | 463 | 526 |
| Mismatch instances | 728 | 742 | 876 |
| Mapped pages | 1,286 | 1,286 | 1,286 |
| Pages with no `ok` slots | 133 | 127 | 75 |
| Excluded-shape-only pages | 0 | 0 | 10 |
| Updatable without template change | 412 | 420 | 475 |
| Formula/engine pages | 40 | 40 | 48 |
| Ctl-pending pages | 5 | 5 | 5 |

Sample, same order: comparable 77 / 77 / 84; zero 46 / 44 / 40; mismatch
31 / 33 / 44; instances 67 / 69 / 99.

The full change from C1 to B4 is +48 comparable pages, -24 zero-mismatch pages,
+72 mismatch pages, and +148 mismatch instances (stale +58, template-choice
+76, formula +14). It is explained by four effects:

1. B4 moved 375 slots to `ok`. Of these, 212 are directly comparable (104 exact
   fragments, 108 single-template arithmetic wrappers) and 163 are shapes
   outside the direct comparison (33 multi-template, 130 no-template).
2. B3 moved 17 slots to `ok`, all single-template arithmetic wrappers.
3. 61 stale-class instances are on B3/B4-recovered slots (B4 57, B3 4), so they
   are recovery-caused, not evidence of page staleness.
4. 39 previously clean pages became mismatch pages in B4 (`clean -> mismatch`),
   plus 24 pages moved from no-`ok` to comparable-and-mismatched. In the same
   direction, 18 no-`ok` pages became clean comparable pages.

B3 alone added 6 comparable pages, 9 mismatch pages, and 14 instances; B4 added
42 comparable pages, 63 mismatch pages, and 134 instances.

## Publishable now vs blocked

| Split | Full pages | Sample pages |
| --- | ---: | ---: |
| Confirmed matching (zero mismatch, exact or rounding-equal) | 674 | 40 |
| Confirmed matching, but pending `Template:Ctl` edit (`T_RETCH`) | 1 | 0 |
| Updatable now without a template change | 475 | 39 |
| Updatable, pending `Template:Ctl` edit (mismatch only the mastery parameter) | 3 | 0 |
| Our-side formula/engine review | 48 | 5 |
| **Distinct compared pages** | **1,201** | **84** |

Publishable now = 674 + 475 = **1,149 pages**. After the `Template:Ctl` edit =
1,149 + 4 = **1,153 pages**. The remaining 48 pages need formula/engine review.
The five formerly Ctl-blocked pages are mutually exclusive here, so no overlap
subtraction is needed and `T_RETCH` is counted once:

| Talent | Ctl status | Other status |
| --- | --- | --- |
| `T_ENDLESS_ENDURANCE` | pending edit | also formula/engine review (`cts`) |
| `T_GHOULISH_LEAP` | pending edit | up to date otherwise |
| `T_GNAW` | pending edit (2 slots) | up to date otherwise |
| `T_RESILIENT_BONES` | pending edit | up to date otherwise |
| `T_RETCH` | zero mismatch, pending edit | up to date otherwise |

The 2026-12-07 decision treats the fifth `ctl` mastery parameter as working.
The wiki edit is deferred and only gates publishing the mastery fragments; it
does not change any formula or mismatch class in this audit.

Planning sub-split for the 526 mismatch pages: 435 have only baseline-slot
mismatches, 37 mix baseline and recovered slots, and 54 have mismatches only on
recovered slots (48 updatable, 6 formula review). The 54 are the strongest
"hold for export review" set; they are not evidence that the page is stale.

Every candidate is accounted for: 1,286 mapped + 156 unmapped = 1,442;
1,201 comparable + 10 excluded-shape-only + 75 no-`ok` = 1,286;
675 zero + 526 mismatch = 1,201; 272 + 207 + 47 primary-class pages = 526;
674 + 1 + 475 + 3 + 48 = 1,201.

## Requested fragment shapes

Fragments are classified by their top-level scaling-template content. C1
compared any fragment with exactly one top-level scaling template, including
outer arithmetic; this audit keeps that rule. Shapes outside that rule are
counted here and excluded from the direct comparison.

| Scope | `ok` slots | Exact single template | Single template + wrapper | Multi-template | No template |
| --- | ---: | ---: | ---: | ---: | ---: |
| full combined | 3,127 | 2,490 | 474 | 33 | 130 |
| sample-v1 | 319 | 224 | 62 | 16 | 17 |
| base only | 2,212 | 1,705 | 371 | 31 | 105 |

The 163 full excluded shapes (33 multi + 130 no-template) are all B4
recoveries. B4's 375 recovered slots therefore split 212 directly comparable
(104 exact, 108 wrapped) and 163 excluded. B3's 17 recoveries are all wrapped;
the 5 pre-B3 recoveries are exact.

Wrapper patterns (full, 474): 408 ordinary arithmetic (`+`, `*`, `/`, `-`), 14
`100 -` (`subfrom100`), 21 `floor`, 21 `min`, 5 `ceil`, 2 `max`, 3 other.
Sample (62): 50 arithmetic, 2 `100 -`, 4 `floor`, 1 `min`, 1 `ceil`, 2 `max`,
2 other.

Caveat: for wrapped fragments the audit compares only the embedded template's
parameters. B3's `100 - {{...}}` and `min(bound, {{...}})` wrappers are not
validated against the page's surrounding sentence. That is C1's rule, kept for
comparability; wrapper semantics need a separate review before publication.

## Formula/engine review

48 pages carry at least one formula/engine difference (62 instances). Nine pages
are new relative to C1 after one reclassification:
`T_ARMOUR_TRAINING`, `T_DANGER_SENSE`, `T_HEIGHTENED_SENSES`,
`T_LIGHT_ARMOUR_TRAINING`, `T_STONE_WALKING`, `T_TRACK`, `T_WAVE_OF_POWER`,
`T_WAYIST` (all B4), and `T_SKATE` (B3). The other 39 are the C1 formula-review
set minus `T_RESILIENT_BONES`, which is now pending-`ctl`, not formula.

Of the 62 instances:

- 14 instances on 8 pages are `cl`/`cs` free-text-`x` differences. Six of those
  8 pages are notation/shape only: parentheses, operand order, `Wil` vs `Will`,
  a folded divisor, a nested `gtl`, or the multiplication sign vs `*`. They are still not matches
  and are not called correct.
- Two are substantive `x` differences: `T_STONE_WALKING` has
  `0.04 * Con + Talent Level` versus the page's `0.04 * Con * Talent Level`
  (`+` vs `*`), and `T_WAVE_OF_POWER` has the constant `Talent Level * 2`
  versus the page's `Target Range * Talent Level`.
- 48 instances on 40 pages are numeric argument differences, including the
  B3 `T_SKATE` page. No B4 recovery added a numeric formula disagreement.

Full list in `audit.json:full.formula_engine_talents`. Representative numeric
pages remain `T_ADRENALINE_SURGE`, `T_AUTOMATED_DEFENSES`, `T_BIOFEEDBACK`,
`T_ENDLESS_ENDURANCE`, and `T_VITALITY`.

## Recovery-caused mismatches

| C1 class | Baseline slots | B3 | B4 | Pre-B3 | Page-only | Total |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| stale page | 325 | 4 | 57 | 0 | 0 | 386 |
| template-choice difference | 335 | 2 | 38 | 4 | 49 | 428 |
| formula/engine difference | 47 | 1 | 14 | 0 | 0 | 62 |
| **Total** | **707** | **7** | **109** | **4** | **49** | **876** |

The 61 recovery-caused stale-class instances are on 56 pages (sample: 10
pages). They are reported under C1's class for comparability but must not be
read as page staleness. The 4 pre-B3 instances are `gtl` slots recovered between
the frozen export and B3; they are not B3 or B4 work.

Representative recovery-caused pages: `T_ARMOUR_TRAINING`,
`T_BLOODY_BUTCHER`, `T_DANGER_SENSE`, `T_HEIGHTENED_SENSES`,
`T_LIGHT_ARMOUR_TRAINING`, `T_PRECISE_STRIKES`, `T_WAVE_OF_POWER`.

## Explicitly not compared

- Templates outside the fourteen scaling templates, including `range=`,
  `cooldown=`, and `travel_speed=`. They are ignored, not treated as matches.
- `static` and `conditional` slots beyond their export status.
- `needs_manual` (52 combined), `sampled`/`no_annotation` (247), and
  `unsupported` (14): no publishable fragment was compared. A page call left
  over on such a page is counted as not compared (175 full, 38 sample), not as
  a mismatch.
- Pages with no directly comparable fragment: 10 excluded-shape-only and 75
  with no `ok` slots.
- Multi-template and no-template fragments. They are shape counts, not
  mismatches.

## Engine citations

Template calls used in the comparison are defined in
`game/modules/tome/class/interface/Combat.lua`:

- `:1505` `combatScale`
- `:1544` `combatTalentScale`
- `:1606` `combatTalentLimit`
- `:1822` `combatTalentSpellDamage`
- `:1835` `combatTalentWeaponDamage`
- `:2152` `combatTalentMindDamage`
- `:2164` `combatTalentStatDamage`
- `:2177` `combatTalentIntervalDamage`

## Caveats

- `T_RESILIENT_BONES` is reclassified from C1's formula/engine class to
  pending-`ctl`: the page's `41.7` and the export's `41.67` are within the 0.5%
  rounding rule, and the only remaining difference is the absent fifth `ctl`
  parameter. C1's class counts were 48 formula / 352 template-choice; the
  frozen re-run therefore reads 47 / 353 with the same 728 instances. This is
  the only deliberate class change.
- No page is called correct on an affine fold. Folds remain
  template-choice differences.
- Shape-excluded B4 recoveries are not judged correct or incorrect by this
  audit. They need the separate context-verified-fragment review.
- Page-version `unknown` is a metadata gap, not a claim that the page is
  current.

## Pre-publication

A final cache refresh is still required before publication. The wiki cache used
here is a snapshot and may have moved. The remaining order is:

1. Refresh `/home/glenn/code/tome-wiki-updates/talents` and re-run this audit.
2. Land the queued `Template:Ctl` fifth-parameter edit (it gates the mastery
   fragments, not the formulas).
3. Re-run C3 and reconcile the counts against the refreshed cache.
4. Publish only the reviewed batch. Publication is separate from this card; no
   page was edited by this audit.

## Reproduce

```sh
python3 /tmp/opencode/ts4-c3/audit.py
```

This reads only the B4 export, the recovery baselines, and the wiki cache, and
writes deterministic scratch JSON under `/tmp/opencode/ts4-c3/`. The pinned
source worktree `/home/glenn/code/t-engine4-worktrees/tome-1.7.6` was clean
before and after; the wiki cache was clean and read-only.
