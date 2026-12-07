# Phase 3 page parity audit

Status: read-only audit for card C1, computed from the frozen A2 combined
export and the local wiki cache. No wiki page was edited and no live wiki fetch
was made.

## Provenance and scope

- Wiki cache (read-only):
  `/home/glenn/code/tome-wiki-updates/talents/<Page_name>_(talent)/`
  with `page` (current wikitext) and `metadata.json` per directory. The cache
  has 1,602 page directories; 1,516 carry `metadata.json:talent_id`, with no
  duplicate ids; 86 directories carry no talent id.
- Page selection: one page per talent id, ranked by `source_release`
  (1.7.6 first, then 1.7.4, then other), then newest
  `revision_timestamp`.
- Frozen export baseline:
  `/tmp/opencode/next-phase-2/final-dlc-combined/{slots,talents,manifest}.json`.
  It has 3,769 slots across 1,442 talents with slots; the base-only export has
  1,040 talents.
- Sample: `backend/talent_scaling/fixtures/sample-v1.json` (92 ids). It is a
  compatibility sample and is reported separately from the full combined index.
- Audit scratch: `/tmp/opencode/ts3-c1/audit.py`, `audit.json`, `run.log`.
  Scratch output is not committed.

Only `ok` slots whose fragment is exactly one of the fourteen wiki scaling
templates were compared. A comparison passes only on exact argument equality or
numeric equality within 0.5% page-rounding tolerance. Everything else is
reported as a mismatch class; this report never calls a page correct on a
fitted or approximate match.

## Coverage denominators

| Scope | Requested | Mapped | Unmapped / absent | Pages with publishable fragments | Pages without publishable fragments | Zero-mismatch pages | Mismatch pages | Mismatch instances | Page calls not compared |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| sample-v1 | 92 | 90 | 2 | 77 | 13 | 46 | 31 | 67 | 96 |
| full combined | 1,442 | 1,286 | 156 | 1,153 | 133 | 699 | 454 | 728 | 450 |

- Sample: 2 of the 92 sample ids are absent from the export entirely
  (`T_AMBUSCADE`, `T_CRIPPLE`). `T_RUSH` is present in the sample but has zero
  export slots, so it lands among the 13 no-fragment pages. The interim count
  "59 zero-mismatch pages" included those 13 no-fragment pages; the
  publishable denominator is 46 zero-mismatch + 13 no-fragment = 59.
- Full combined: 156 of the 1,442 talents with slots have no cache page with a
  matching `metadata.json:talent_id`; they are not inferred or mapped by title.
  1,286 mapped talents split into 1,153 pages with and 133 pages without
  publishable fragments.
- The interim full count treated no-fragment pages as compared: 128 of the 133
  were zero-mismatch and 5 carried page-only template mismatches. Excluding the
  no-fragment denominator gives 699 zero (`827 - 128`) and 454 mismatch
  (`459 - 5`). The same 5-instance drop appears in template-choice 357 -> 352
  and updatable pages 417 -> 412.
- Of the 2,503 exported `ok` fragments on the 1,153 compared pages, 1,802
  matched exactly or within page rounding and 701 had slot-level mismatches.
  The remaining 27 mismatch instances are page-only calls: a page emits a
  scaling template with no exported fragment. 450 page calls were not compared
  because the same page also contains non-publishable slots.

Every candidate is accounted for: 1,286 mapped + 156 unmapped = 1,442;
1,153 with fragments + 133 without = 1,286; 699 zero-mismatch + 454 mismatch =
1,153; 328 stale + 352 template-choice + 48 formula/engine = 728.

## Mismatch classes

| Class | Sample instances | Full instances | Full pages (primary class) |
| --- | ---: | ---: | ---: |
| stale page | 39 | 328 | 236 |
| template-choice difference | 26 | 352 | 179 |
| formula/engine difference (our-side review needed) | 2 | 48 | 39 |
| parser limitation | 0 | 0 | 0 |
| **Total** | **67** | **728** | **454** |

`formula/engine difference` is an unresolved numeric disagreement, not a
verdict that the page or the export is right. It remains "our-side review
needed" until the source formula and the page are reconciled.

`parser limitation` is zero: no instance was caused by the scanner failing to
parse a page. Missing pages are not a parser limitation either; they are covered
by the 156 unmapped talents counted under "Unmapped ids".

### Per template family (full, instances)

| Family | Instances |
| --- | ---: |
| `cts` | 236 |
| `ctl` | 214 |
| `ctspd` | 117 |
| `ctwd` | 49 |
| `ctmd` | 45 |
| `ctstd` | 29 |
| `gtl` | 15 |
| `ctid` | 7 |
| `ctpd` | 7 |
| `css` | 4 |
| `ctstmd` | 4 |
| `cl` | 1 |
| **Total** | **728** |

Sample family counts (67 instances): `ctl` 25, `cts` 14, `ctmd` 8, `ctspd` 6,
`ctwd` 6, `ctid` 3, `css` 2, `ctpd` 2, `ctstd` 1.

### Per page game version (full, compared pages only)

| Version bucket | Pages | Zero-mismatch pages | Stale inst. | Template-choice inst. | Formula/engine inst. | Mismatch instances |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1.7.6 | 235 | 181 | 0 | 35 | 32 | 67 |
| 1.7.4 | 233 | 159 | 36 | 67 | 0 | 103 |
| older (< 1.7.4) | 293 | 181 | 104 | 60 | 0 | 164 |
| unknown (no `game_version`) | 392 | 178 | 188 | 190 | 16 | 394 |
| **Total** | **1,153** | **699** | **328** | **352** | **48** | **728** |

Page counts are `Pages` and `Zero-mismatch pages`; the `Stale`,
`Template-choice`, `Formula/engine`, and `Mismatch instances` columns are
instance counts, not page counts.

Sample buckets (instances): 1.7.6 = 3; 1.7.4 = 10; older = 23; unknown = 31;
total 67. The larger unknown bucket is a page-metadata gap, not evidence that
those pages are current.

## Publishable now vs blocked

| Split | Full pages | Sample pages |
| --- | ---: | ---: |
| Confirmed matching (zero mismatch, exact or rounding-equal) | 699 | 46 |
| Updatable now without a template change | 412 | 29 |
| Formerly blocked on `Template:Ctl` (5-arg `ctl` mastery) | 5 | 0 |
| Our-side formula/engine review | 40 | 2 |
| Overlap: both `Template:Ctl` and formula/engine review | 2 | 0 |

The 454 full mismatch pages reconcile as 412 updatable + 4 Ctl-blocked with
mismatches + 40 formula-review - 2 overlap = 454. `T_RETCH` is the fifth
Ctl-blocked page: it already uses five-argument `ctl` markup that matches the
export, but the fifth parameter is inert until `Template:Ctl` supports mastery;
it is therefore not counted in the 454 mismatches yet remains blocked for
publication of the mastery fragment.

Planning note (2026-12-07): the user directed us to proceed as if the
`Template:Ctl` fifth mastery parameter works and to treat the wiki edit as a
deferred trivial change. The measured split above is unchanged. For batch
planning only, the 412 updatable pages plus the 4 Ctl-only mismatch pages may
be treated as 416 updatable pages; the mastery fragments wait for the wiki edit
and a C1 re-run.

Overlap footnote: `T_RETCH` appears in both the 699 confirmed row and the 5
Ctl-blocked row, so the split rows sum to 1,154 = 699 + 412 + 5 + 40 - 2
(and 46 + 29 + 0 + 2 = 77 sample) while the distinct compared-page total is
1,153 (77 sample). It is not an orphan page; it is one page counted twice by
design; the separate 2-page Ctl/formula overlap is the one subtracted in the
454 reconciliation above.

Ctl-blocked talents: `T_ENDLESS_ENDURANCE`, `T_GHOULISH_LEAP`, `T_GNAW`
(2 slots), `T_RESILIENT_BONES`, `T_RETCH`. Formula-review pages include
`T_ADRENALINE_SURGE`, `T_AUTOMATED_DEFENSES`, `T_BIOFEEDBACK`,
`T_CORRUPTION_OF_THE_DOOMED`, `T_ENDLESS_ENDURANCE`,
`T_RESILIENCE_OF_THE_DOOMED`, `T_RESILIENT_BONES`, `T_VITALITY` (full list in
`audit.json`).

## Explicitly not compared

- Templates whose name is not one of the fourteen scaling templates, including
  `range=`, `cooldown=`, and `travel_speed=`. These are ignored by the scanner,
  not silently treated as matches.
- `static` (327 slots) and `conditional` (2 slots): outside the comparison
  beyond their export status as fixed/conditional fragments; their rendered
  numbers were not checked.
- `needs_manual` (166 slots), `sampled`/`no_annotation` (530), and
  `unsupported` (14): no publishable fragment was compared. When such a page
  also carries a scaling template, that page call is counted as not compared
  (450 full, 96 sample) rather than as a mismatch.
- Pages with no publishable fragments (133 full, 13 sample) are excluded from
  the mismatch denominator.
- Composite fragments containing more than one template, or fragments that are
  not a single template, were not compared.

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

## Spot checks

### `T_ARCANE_DESTRUCTION` (duplicate-call reuse)

Page `Arcane_destruction_(talent)` carries one `{{cts|0.143|0.714}}`. The
export has `T_ARCANE_DESTRUCTION:0` `{{cts|14.29|71.43}}` (`mul100`) and
`T_ARCANE_DESTRUCTION:2` `({{cts|0.1429|0.7143}} * 1.5)`, whose evidence is
the radius values 1/1/1/2. Source `techniques/magical-combat.lua:239-248`:
`getSPMult = combatTalentScale(t, 1/7, 5/7)`, and `tformat` uses
`getSPMult*100`, `getMag()*getSPMult`, `getTalentRadius`, and
`getDamage`. Verdict: duplicate-call reuse is confirmed. `:2` is the radius
slot fitted from the same `combatTalentScale` call as `:0`; the page's single
`cts` call belongs to the physical-power span. This is an our-side export
artifact, not a page defect; do not publish `:2`, and re-check `:0` modulo the
x100 display factor before treating the page as stale.

### `T_ADRENALINE_SURGE` (single-pair fold)

Page `Adrenaline_surge_(talent)` has `{{ctstd|Con|5|25}}` and
`{{ctl|24|3|7}}`; the export has `{{ctstd|Con|5|45}}` and
`{{ctl|10|4|7}}`. Source `techniques/conditioning.lua:154-155` records
`combatTalentStatDamage(t, "con", 5, 45)` and
`math.floor(combatTalentLimit(t, 10, 4, 7))`; the talent's `cooldown = 24`
is the page's first `ctl` argument. Verdict: neither difference is a fold.
`ctstd` changes one numeric pair only, so no affine fold can be fitted; `ctl`
changes two pairs that do not satisfy one affine transform, and 24 is the
cooldown, not a transformed limit. Keep this page in formula/engine review
(our-side review needed). The source supports the export's parameters, but the
page was revised after the engine release, so it is not labelled stale and no
page edit is claimed.

## Unmapped ids

156 talent ids in the combined export have no cache page whose
`metadata.json:talent_id` matches. A re-scan of every `metadata.json` found
zero occurrences of any of these ids, so none is a title/spelling variant known
to the cache. `talents.json` in the frozen export does not carry `category`,
`type`, `source_kind`, or `addon_id` fields, so no category breakdown can be
stated without guessing; the ids are listed in
`audit.json:full.unmapped_talent_ids`. The first entries include
`T_ANOMALY_BLINK`, `T_ANOMALY_CALCIFY`, `T_ANOMALY_DEUS_EX`, and the list
extends through `T_ZECZCZECZEC`. This is a coverage gap, not an inferred
mapping.

## Representative pages

- `stale page`: `Abyssal_shield_(talent)`, `Acid_blood_(talent)`,
  `Aim_(talent)`.
- `template-choice difference`: `Abduction_(talent)`, `Accelerate_(talent)`,
  `Across_the_veil_(talent)`.
- `formula/engine difference`: `Adrenaline_surge_(talent)`,
  `Automated_defenses_(talent)`, `Biofeedback_(talent)`.
- `Template:Ctl`-blocked: `Endless_endurance_(talent)`,
  `Ghoulish_leap_(talent)`, `Gnaw_(talent)`, `Resilient_bones_(talent)`,
  `Retch_(talent)`.

## Reproduce

```sh
python3 /tmp/opencode/ts3-c1/audit.py
```

This reads only the frozen export and the wiki cache, writes scratch JSON under
`/tmp/opencode/ts3-c1/`, and exits 0. The pinned source worktree
`/home/glenn/code/t-engine4-worktrees/tome-1.7.6` was clean before and after;
the wiki cache is a separate git repository and was clean and read-only.
