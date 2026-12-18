# Phase 9 plan: easiest-first cohort v5

Status: complete, closed 2026-12-18; see [`phase9-report.md`](phase9-report.md).
Created 2026-12-17. Follows phase 8 closed at `ec926eb` in
[`phase8-report.md`](phase8-report.md). Base for all phase-9 cards is the
`talent-scaling-extraction` branch tip containing this plan and board (on top
of `ec926eb`).

Board: [`phase9-tasks.md`](phase9-tasks.md). Triage:
[`phase9-triage.md`](phase9-triage.md). Cohort manifest:
[`../fixtures/cohort-v5.json`](../fixtures/cohort-v5.json).

## Purpose

Close the next 75 mapped pages — the next easiest-first cohort: the first 75
of the remaining 78 mapped pages sorted by unresolved blocking slot count,
total slots, then `talent_id` (47 two-blocker, 16 three-blocker, 10
four-blocker, 1 five-blocker `T_PURGING_TRAP`, and 1 six-blocker
`T_WEAPON_MANIFOLD` pages). The goal is a fifth complete, deterministic,
notes-separated cohort (75/75 pages assemble) without reopening the broader
mapped gap.

No engine rerun is needed: the phase-5 `ts5-f6` extraction artifacts remain the
frozen input; phase 9 changes rendering maps, literal/variable/trap tables,
two artifact exclusions, and the tests for all 193 blocking slots.

## Starting point

Private artifacts (gitignored):
`backend/talent_scaling/.artifacts/ts5-f6/{base-full,combined-full,overlay,base-export,combined-export}`.
Combined `phase1.jsonl` hash `79a92e66…b11e`, base hash `9209a05f…385c`.

| Measure | Phase-8 end | Cohort v5 |
| --- | ---: | ---: |
| Combined talents | 1,488 | 75 in cohort (0/75 assemble) |
| Combined slots | 3,765 | 412 (219 resolved `ok` + 193 blocking) |
| Pagegen all talents | 1,359 / 1,488 | — |
| Combined buckets | 3238 ok / 249 no_annotation / 29 needs_manual / 9 unsupported / 202 literal / 38 variable | 193 blockers |
| Base slots | 2,676 = 2306 ok / 168 no_annotation / 28 needs_manual / 9 unsupported / 140 literal / 25 variable | measured at closeout |
| Base pagegen | 951 / 1,040 | — |

Cohort-v5 blockers: 118 `assumed_static`, 49 `expression_unverified`, 4
`ambiguous_call`, 4 `needs_manual/no_source_candidate`, 6
`needs_manual/unverified_x`, 4 unsupported `getTalentMastery`, 5
`ambiguous_composition`, 1 `conditional_fragment`, and 2
`expression_source_unavailable`. Work classes: 107 static literals (including
two base+note rows and nested static rows), 14 exact plain literals, 34
existing-template carriers (21 routine + 13 special), 36 variable-text rows,
and 2 artifact exclusions.

Selection details: the next 75 of 78 remaining mapped failing pages sorted by
`(blocking slots, total slots, talent_id)`. The three pages left out are
`T_DESTROYER` (7 blockers), `T_THROWING_KNIVES` (7), and `T_GLYPHS` (8); 22
blocking slots remain outside this phase. All 193 in-scope blocking slots are
triaged in [`phase9-triage.md`](phase9-triage.md).

## Scope

In scope:

- the 75 cohort-v5 pages and all 193 blocking slots;
- exact formulas through existing channels only: plain literal, existing
  template carrier, reviewed variable text + note, and exact `xexpr`/atom
  guards where needed;
- exact base-plus-note for `T_NIGHTMARE:4` and `T_SCATTER_SHOT:3`;
- trap-template extensions for Trap Mastery and Purging Trap using the
  existing `{{trap}}` contract;
- two technical artifact exclusions for `T_MUTATED_HAND:0` and
  `T_DEEPROCK_FORM:0`;
- tests for every new map row, notes, guards, and a pagegen/reconciliation
  pass;
- `phase9-report.md` closeout.

Out of scope:

- the three remaining mapped failing pages / 22 blocking slots
  (`T_DESTROYER`, `T_THROWING_KNIVES`, `T_GLYPHS`);
- the 51 failing talents without a mapped wiki page;
- wiki edits, publication, `Template:Trap` landing, new wiki templates;
- engine extraction reruns;
- changing phase-5/6/7/8 pages, existing `ok`/literal/variable rows, or
  unrelated buckets.

## Decisions and rules

- **D1 — nested-format artifact.** Exclude `T_MUTATED_HAND:0` via
  `ARTIFACT_SLOT_EXCLUSIONS` with reason `nested_format_artifact`; it is the
  inner `descCombat` `%d%% %s` stat line (`100% Mag`) inside the outer `%s`,
  with no top-level placeholder
  (`game/addons/tome-cults/tome-cults/data/talents/demented/tentacles.lua:55-64,70-80`;
  `game/modules/tome/class/Object.lua:832,854`). Raw record stays private;
  description unchanged except no placeholder; follow phase-8 D1.
- **D2 — conditional-fragment artifact.** Exclude `T_DEEPROCK_FORM:0` via
  `ARTIFACT_SLOT_EXCLUSIONS` with reason `conditional_fragment_artifact`; it
  is the baseline-absent conditional Mountainhewn immunity clause
  (`game/modules/tome/data/talents/spells/deeprock.lua:52-54,60`), following
  phase-7 D4 (`T_STEALTH:0`). Do not emit a formula or alter description text.
- **D3 — base literal plus note.** `T_NIGHTMARE:4` emits base literal `20` plus
  a note for the `T_SANDMAN`-known reduction
  `20 - combatTalentLimit(T_SANDMAN, 12, 4, 10)` (same reduction as phase-8
  `T_SLEEP:3`; `nightmare.lua:33-38,86`). `T_SCATTER_SHOT:3` emits base literal
  `20` plus notes for active Aim/Trueshot mark-chance modifiers
  (`archery.lua:348-355,409-412`), following phase-8
  `T_FRAGMENTATION_SHOT:4`. Notes stay in `notes`, never `desc=`.
- **D4 — trap template reuse.** Trap Mastery and Purging Trap reuse the
  existing `{{trap|...}}` template and trap carrier contracts; no new template.
  Trap Mastery detection/disarm use free-text `Talent Level * Cunning` with the
  existing `cs` template; Purging Trap uses `25 + 25 * {{trap|25|100|Wil}}` with
  `/2` and `/4` transforms. Preserve the phase-6 note that Trap Priming
  controlling mastery uses endpoints `12/60` instead of `25/100`; Trap Mastery
  stealth uses the approved sibling label `Talent Level of Trap Launcher`
  (phase-7 D1).
- **D5 — `max(ctmd, ctpd)` accessor carrier.** `T_AURA_OF_SILENCE:3` reuses
  `max({{ctmd|1|110}}, {{ctpd|1|110}})` from the F2c-1 helper
  (`gifts/antimagic.lua:19-21,77,111-117`); unlike F2c-1 it displays `%0.2f`,
  so no outer `floor` is added.
- **D6 — variable-text state channel.** Psi/negative-energy, equipment/ammo,
  critical-power state, runtime shield power/storage, Heavy Weapon sub-talent
  damage, and Paradox Spellpower-dependent rows use descriptive plain text plus
  a preserved note carrying the exact dependency/formula. Weapon Manifold
  damage rows stay on this channel; do not extend the `Paradox Spellpower` atom
  outside its existing `cs`/`cl` free-text x contract.
- **D7 — nested full-description rows.** Resolve nested
  `getTalentFullDescription` rows from `T_BOULDER_ROCK`, `T_VOLCANIC_ROCK`,
  and `T_SHIVGOROTH_FORM` against nested sources:
  `T_BOULDER_ROCK:3` = `100`,
  `T_BOULDER_ROCK:7` = `1`,
  `T_BOULDER_ROCK:5` uses reviewed-correlated `cs` carrier
  `{{cs|Strength * (2 * Raw Talent Level)|12|0|262|500}}` (verify nested
  addlevel and Strength context tokens; do not guess),
  `T_VOLCANIC_ROCK:0` = `200`, `T_VOLCANIC_ROCK:4` = `100`,
  `T_SHIVGOROTH_FORM:3` = `100`, and `T_SHIVGOROTH_FORM:6` = literal
  `5 + combatSpellpower(0.05) + getTalentLevel(t)` (verify nested effective
  level). If a nested context fails source review, record measured delta
  rather than forcing the route.
- **D8 — sibling talent-level labels.** Use approved plain-text talent-level
  labels in free-text `cs` x expressions: `T_WEAKNESS:4` uses
  `Talent Level of Gloom + Talent Level of Weakness + Talent Level of Mindrot
  + Talent Level of Sanctuary`; `T_TRAP_MASTERY:6` uses
  `Talent Level of Trap Launcher`. No new wiki template.
- **Existing symbols/contracts.** Reuse `Character Level`, `Raw Talent Level`,
  `Talent Level`, `Strength`, `Willpower`, `Cunning`, `Resilience`, existing
  `{{trap}}`, `ctmd/ctpd`, `ctspd`, `cl/cs/cts/ctl/gtl` templates, and existing
  parameter order; no new wiki template.
- **Exact-only remains.** Every new entry is exact-id and reason-guarded;
  foreign reasons and existing `ok`/reviewed slots fail closed. A row that does
  not verify against source and discovery evidence stays unresolved with a
  precise reason; never invent a transform. New wiki templates are not part of
  this phase.
- **No prose diffing.** Notes stay in `notes`/`existing_notes`, never in
  `desc=`. No publication, no wiki page edit, no push, no committed generated
  artifact.

## Repeated formula families

- **Static fields/getters (105 direct + 2 base+note):** direct constants for
  radius/range/duration/chance/percentage fields plus nested usage/travel/radius
  constants. The two base+note rows are Nightmare (Sandman reduction) and
  Scatter Shot (active Aim/Trueshot mark chance). Preserve frozen display
  tokens for the `-49` Throat Smasher and `19` Eternal Warrior truncation rows
  after card source verification.
- **Exact plain formulas (14):** four weapon-mastery sqrt shapes, two
  Luckdrinker piecewise tables, Horrifying Blows conditional slow, Charge Leech
  max daze chance, Thermal Leech max duration, Solipsism Character Level
  resistance, Deeprock Form duration, Shivgoroth Form nested Ice Storm
  duration, Trap Mastery prepared trap count, and Unseen Force residual strike
  chance.
- **Existing-template carriers (21 routine + 13 special):** Supercharge Golem,
  Bathe in Light, Haymaker (`cl`), Rimebark/Ritch/Spider summon durations
  (`cs + Resilience`), Scatter Shot (`ctl`), Trick Shot (`cts|log`), Grand
  Arrival pair (`cts|log`), Solipsism (`ctl` + `Character Level`), Poison Storm
  pair (`cts` ratios), Aura of Silence (`max(ctmd,ctpd)`), Deeprock Form
  (`ctl`/`cts`), Split (`ctl` floors), Creeping Darkness four-raw-level `cs`
  reuse, Shadow Mages conditional `gtl`/`cl`, Weakness sibling-label `cs`,
  Boulder Rock nested Throw Boulder `cs`, and the eight Trap Mastery/Purging
  Trap `{{trap}}` rows.
- **Equipment/state variables (36):** Strafe reload, Thermal Balance Psi
  damage, Call of the Ooze Mitosis state, Supernova negative-energy pin,
  critical-power rows (Willful Strike, Blast, Unseen Force), Gesture of Pain
  mindstars, Trick Shot accuracy, Incinerating Blows state chance, Kinetic and
  Charge Leech Psi rows, Skirmisher Throat Smasher range/equipment rows,
  Plasma Bolt energy rows, Solipsism threshold, Thermal Leech Psi rows,
  Disruption Shield mana/shield/storage state, Heavy Weapon Expertise
  sub-talent damage rows, and Weapon Manifold Paradox Spellpower damage.
- **Artifacts (2):** Mutated Hand nested `descCombat` stat line; Deeprock Form
  baseline-absent conditional immunity clause.

## Cards and target deltas

Decisions D1–D8 recommended as written:

| Card | Work | Write set | Buckets after card | Cohort pagegen | All pagegen |
| --- | --- | --- | --- | ---: | ---: |
| P9-1 | 54 static-proven literals (part I) | `wiki.py`, tests | ok 3238 / no_annotation 198 / needs_manual 29 / unsupported 6 / literal 256 / variable 38 (3765) | 18/75 | 1377/1488 |
| P9-2 | 53 static-proven literals (part II, including base+note and nested static rows) | `wiki.py`, tests | ok 3238 / no_annotation 147 / needs_manual 28 / unsupported 5 / literal 309 / variable 38 (3765) | 31/75 | 1390/1488 |
| P9-3 | 14 exact plain literals | `wiki.py`, tests | ok 3238 / no_annotation 133 / needs_manual 28 / unsupported 5 / literal 323 / variable 38 (3765) | 37/75 | 1396/1488 |
| P9-4 | 21 routine existing-template carriers | `wiki.py`, tests | ok 3259 / no_annotation 114 / needs_manual 26 / unsupported 5 / literal 323 / variable 38 (3765) | 48/75 | 1407/1488 |
| P9-5 | 13 special carriers (D4–D5, D7–D8) | `wiki.py`, tests | ok 3272 / no_annotation 106 / needs_manual 21 / unsupported 5 / literal 323 / variable 38 (3765) | 54/75 | 1413/1488 |
| P9-6 | 18 variable-text rows I (including D6 state rows) | `wiki.py`, tests | ok 3272 / no_annotation 90 / needs_manual 19 / unsupported 5 / literal 323 / variable 56 (3765) | 65/75 | 1424/1488 |
| P9-7 | 18 variable-text rows II (including Weapon Manifold D6 rows) | `wiki.py`, tests | ok 3272 / no_annotation 72 / needs_manual 19 / unsupported 5 / literal 323 / variable 74 (3765) | 73/75 | 1432/1488 |
| P9-8 | 2 artifact exclusions (D1–D2) | `export.py`, tests | ok 3272 / no_annotation 70 / needs_manual 19 / unsupported 5 / literal 323 / variable 74 (3763) | 75/75 | 1434/1488 |
| P9-9 | QA, combined/base projection, report, closeout | phase-9 docs + assumptions/README/orchestrator | final: 3272 ok / 70 no_annotation / 19 needs_manual / 5 unsupported / 323 literal / 74 variable over 3763 | 75/75 | 1434/1488 |

All cards touch `backend/test_talent_scaling.py`, so they are serial in this
order even when an implementation file differs (`export.py` in P9-8). No
parallel writing.

Remaining after the planned cards: 3 mapped failing pages / 22 blocking slots
(`T_DESTROYER`, `T_THROWING_KNIVES`, `T_GLYPHS`) and 51 unmapped failing
talents; total failing talents 54 (`1488 - 1434`). If a review changes a route
or a row fails its source check, record the measured bucket delta instead of
forcing this table.

## Measurement path

No engine run. Project the frozen rows through the current renderer and run
pagegen over the fixture. The full `build_export` pass takes roughly 5–6
minutes on this host.

```sh
python3 - <<'PY'
import collections, json, sys, time
from pathlib import Path
sys.path.insert(0, "backend")
from talent_scaling import pagegen
from talent_scaling.export import build_export, load_rows

art = Path("backend/talent_scaling/.artifacts/ts5-f6")
rows = load_rows(art / "combined-full")
ids = [r["talent_id"] for r in rows
       if r.get("status") in ("rendered", "rendered_partial")]
start = time.time()
payload = build_export(rows, ids, source_root=art / "overlay")
slots = payload["slots"]
print("elapsed", round(time.time() - start, 1))
print(dict(collections.Counter(s["status"] for s in slots.values())), len(slots))
cohort = json.load(open("backend/talent_scaling/fixtures/cohort-v5.json"))["talents"]
ok = 0
for tid in cohort:
    try:
        pagegen.render_description(payload["talents"][tid], slots)
        ok += 1
    except pagegen.PageAssemblyError:
        pass
allok = 0
for tid, t in payload["talents"].items():
    try:
        pagegen.render_description(t, slots)
        allok += 1
    except pagegen.PageAssemblyError:
        pass
print("cohort", ok, "/", len(cohort), "all", allok, "/", len(payload["talents"]))
PY
```

Acceptance commands per card also run
`python3 -m unittest discover -s backend -p 'test_talent_scaling.py'`.
No card runs the engine. The pinned tree stays clean and untouched.

## Order and dependencies

| Step | Card | Depends | Main risk |
| ---: | --- | --- | --- |
| 1 | P9-1 static literals I | phase-9 docs committed | exact literal spelling/display tokens; fail-closed guards |
| 2 | P9-2 static literals II | P9-1 | base+note outside `desc=`, nested static rows, `-49`/`19` display verification |
| 3 | P9-3 exact plain literals | P9-2 | sqrt/piecewise/helper notation; no nested template markup in literals |
| 4 | P9-4 routine carriers | P9-3 | new carrier rows use existing template shapes only; notes/guards |
| 5 | P9-5 special carriers | P9-4 | trap template + Trap Priming note, conditional Shadow Mages, sibling labels, nested Boulder context proof |
| 6 | P9-6 variable rows I | P9-5 | descriptive text reads in sentence; exact formulas stay in notes |
| 7 | P9-7 variable rows II | P9-6 | current-Psi/negative-energy/runtime state notes; no invented atoms |
| 8 | P9-8 artifact exclusions | P9-7 | exclude only two exact slots; pagegen strictness preserved |
| 9 | P9-9 QA and closeout | all cards | combined/base buckets, pagegen, tests, docs, and clean checks reconcile |

## Closeout

P9-9 writes `phase9-report.md` with the measured baseline, merged cards and any
fixes, bucket deltas, decisions actually taken, remaining gaps, artifact paths
and hashes, exact commands, and next starting point. It updates
`docs/README.md`, the orchestrator current-board pointer, and the assumptions
doc for non-obvious facts established by the cards (nested/conditional
artifact exclusions, base+note extensions, trap-template reuse, max-damage
carrier reuse, variable state routes, nested full-description handling, and
sibling-label carriers). Expected final combined state: `3,763` slots =
`3,272 ok / 70 no_annotation / 19 needs_manual / 5 unsupported / 323 literal /
74 variable`; cohort-v5 pagegen `75/75`; all-talent pagegen `1,434/1,488`;
remaining 3 mapped failing pages / 22 blocking slots and 51 unmapped failing
talents. Base projection is re-measured and reported at closeout. No engine
run, no wiki page edit, no push, and no tracked artifacts.
