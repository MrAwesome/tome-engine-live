# Phase 10 plan: remaining mapped cohort v6

Status: complete and closed 2026-12-18. Created 2026-12-18. Follows phase 9
closed at `9e79705` in [`phase9-report.md`](phase9-report.md). Final report:
[`phase10-report.md`](phase10-report.md). Base for all phase-10 cards is the
`talent-scaling-extraction` branch tip containing this plan and board (on top
of `9e79705`).

Board: [`phase10-tasks.md`](phase10-tasks.md). Triage:
[`phase10-triage.md`](phase10-triage.md). Report:
[`phase10-report.md`](phase10-report.md). Cohort manifest:
[`../fixtures/cohort-v6.json`](../fixtures/cohort-v6.json).

## Purpose

Close the remaining three mapped failing pages — `T_GLYPHS`,
`T_THROWING_KNIVES`, and `T_DESTROYER` — all `22` blocking slots, so cohort-v6
assembles `3/3` and all-talent pagegen rises from `1434/1488` to `1437/1488`.
The 51 unmapped failing talents remain out of scope until page mapping is
decided.

No engine rerun is needed: the phase-5 `ts5-f6` extraction artifacts remain the
frozen input. This phase changes rendering maps, literal/variable/carrier
rows, and tests only.

## Starting point

Private artifacts (gitignored):
`backend/talent_scaling/.artifacts/ts5-f6/{base-full,combined-full,overlay,base-export,combined-export}`.
Combined `phase1.jsonl` hash `79a92e66…b11e`, base hash `9209a05f…385c`.

| Measure | Phase-9 end | Cohort v6 |
| --- | ---: | ---: |
| Combined talents | 1,488 | 3 in cohort (0/3 assemble) |
| Combined slots | 3,763 | 33 (11 resolved `ok` + 22 blocking) |
| Pagegen all talents | 1,434 / 1,488 | — |
| Combined buckets | 3272 ok / 70 no_annotation / 19 needs_manual / 5 unsupported / 323 literal / 74 variable | 22 blockers |
| Base slots | 2,675 = 2335 ok / 31 no_annotation / 19 needs_manual / 5 unsupported / 234 literal / 51 variable | measured at closeout |
| Base pagegen | 1,009 / 1,040 | — |

Cohort-v6 blockers: `10` `assumed_static`, `6` `expression_unverified`, `1`
`ambiguous_composition`, and `5` unsupported template/observation reason rows
(`getTalentRange` 1, `getTalentMastery` 1, `rescaleDamage` 2,
`rescaleCombatStats` 1). Work classes: 6 static literals, 6 exact plain
literals, 2 existing-template carriers, and 8 variable-text rows.

## Scope

In scope:

- `T_GLYPHS` (8 blockers), `T_THROWING_KNIVES` (7), and `T_DESTROYER` (7);
- exact formulas through existing channels only: plain literal, existing
  `ctspd` template carrier, and reviewed variable text + preserved note;
- exact-id/reason/call-shape guards, including narrow correlated-observation
  and primitive guard branches needed to reach reviewed literal/variable rows;
- tests for every new map row, note, guard, fail-closed shape, and
  pagegen/reconciliation pass;
- `phase10-report.md` closeout and combined/base measurements.

Out of scope:

- the 51 failing talents without a mapped wiki page;
- wiki edits, publication, `Template:Trap` landing, new wiki templates;
- engine extraction reruns;
- changing existing `ok`/literal/variable rows, `export.py`, `pagegen.py`,
  fixtures other than the phase-10 manifest, or unrelated buckets.

## Decisions and rules

- **D1 — Glyphs conditional damage uses variable text + note.** `T_GLYPHS:3`,
  `:5`, `:8`, and `:9` all render `dam` from `getGlyphDam`, which is `0`
  unless `T_GLYPHS_OF_FURY` is known; with Fury it delegates to
  `T_GLYPHS_OF_FURY.getTriggerDam = combatTalentSpellDamage(t_fury,1,100)`
  (`game/modules/tome/data/talents/celestial/glyphs.lua:51-58,339,351-357,369`).
  Emit descriptive variable text (`a Glyphs of Fury-dependent amount of` for
  full Sunlight/Moonlight, `half of a Glyphs of Fury-dependent amount of` for
  Twilight) plus a note carrying the exact zero/Fury branch and `damDesc`
  damage-type formula. No new template, no numeric tooltip guess.
- **D2 — Glyphs knockback exact literal.** `T_GLYPHS:10` is
  `getTwilightKnockback` returning `1`
  (`glyphs.lua:62,343,353,357`), not the artifact observation
  `getTalentRange` (which returns `10`, `glyphs.lua:32`) or its `div10`
  transform. Emit exact literal `1` with an exact-id correlated-observation
  guard for the `getTalentRange` call shape; foreign ids/calls fail closed.
  The frozen description value (`1` tile) remains unchanged.
- **D3 — Throwing Knives runtime stats use variable text + note.**
  `T_THROWING_KNIVES:8/:9` are `combatDamage(knives)` and
  `combatDamage(knives) * 1.4` (`throwing-knives.lua:29,170-176`;
  `Combat.lua:1467-1471,1648-1704`), `:10` is `combatAttack(knives)`
  (`throwing-knives.lua:54-59,170-172`; `Combat.lua:1362-1370,1374-1388,1477-1500`),
  and `:13` is `combatCrit(knives)` (`throwing-knives.lua:57,140,177,285-289`;
  `Combat.lua:1445-1459`). Emit descriptive text plus exact dependency notes;
  extend only exact-id/correlated-call guards for `rescaleCombatStats`
  primitive and `getTalentMastery` observation to reach the reviewed variable
  rows; foreign calls fail closed. `:0`/`:2` are constant `70`/`50` stat
  weights (`throwing-knives.lua:35,61-63,183-188,210-212`), with a note that
  `T_LETHALITY` swaps the second stat label from `Str` to `Cun` without
  changing the numeric weight; `:5` is constant `2` (`getReload`,
  `throwing-knives.lua:138`).
- **D4 — Destroyer exact carrier/literals.** `T_DESTROYER:1` uses the existing
  `ctspd` carrier `5 + ceil({{ctspd|6|30}})` and `:2` uses
  `min(100, ceil((5 + ceil({{ctspd|6|30}})) / 40 * 100))`
  (`game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/talents/corruptions/wrath.lua:178,199`).
  The raw-level rows use exact plain literals with `dest = util.bound(raw,1,5)`:
  `:3 = ceil(dest / 3)`, `:5 = 3 + ceil(dest / 2)`, `:6 = ceil(dest / 4)`,
  `:7 = ceil(dest / 2)`, `:9 = dest * 0.4`
  (`wrath.lua:177,185,200-205`; `game/engines/default/engine/utils.lua:2418-2422`).
  Preserve exact ceiling/bound/float spelling and do not add a new template.
- **D5 — Exact-only and fail-closed rules.** Every new entry is exact-id and
  reason-guarded; foreign reasons, existing `ok`/reviewed rows, and foreign
  correlated call shapes fail closed. Notes stay in `notes`/`existing_notes`,
  never `desc=`. No prose diffing, no guessed transforms, no new wiki template,
  no artifact exclusions, no publication, no engine run.

## Cards and target deltas

| Card | Work | Write set | Buckets after card | Cohort pagegen | All pagegen |
| --- | --- | --- | --- | ---: | ---: |
| P10-1 | 7 static/exact literals: Glyphs `:0,:2,:7,:10`, Throwing Knives `:0,:2,:5` | `wiki.py`, tests | `literal 323→330`, `no_annotation 70→64`, `unsupported 5→4`; others unchanged (3763) | 0/3 | 1434/1488 |
| P10-2 | 4 Glyphs conditional variable rows: `:3,:5,:8,:9` | `wiki.py`, tests | `variable 74→78`, `no_annotation 64→60`; `literal 330`, `unsupported 4`, others unchanged (3763) | 1/3 | 1435/1488 |
| P10-3 | 4 Throwing Knives variable rows: `:8,:9,:10,:13` | `wiki.py`, tests | `variable 78→82`, `unsupported 4→0`; `literal 330`, `no_annotation 60`, others unchanged (3763) | 2/3 | 1436/1488 |
| P10-4 | 7 Destroyer rows: `:1,:2` `ctspd` carriers; `:3,:5,:6,:7,:9` exact literals | `wiki.py`, tests | `ok 3272→3274`, `literal 330→335`, `no_annotation 60→53`; `variable 82`, `unsupported 0`, `needs_manual 19` unchanged (3763) | 3/3 | 1437/1488 |
| P10-5 | QA, combined/base projection, report, closeout | phase-10 docs + assumptions/README/orchestrator | final combined `3274 ok / 53 no_annotation / 19 needs_manual / 0 unsupported / 335 literal / 82 variable` over 3763 | 3/3 | 1437/1488 |

All cards touch `backend/test_talent_scaling.py`, so they are serial in this
order. Remaining after phase 10: 51 unmapped failing talents only
(`1488 - 1437 = 51`). If a review changes a route or a row fails its source
check, record the measured delta instead of forcing this table.

## Measurement path

No engine run. Project the frozen rows through the current renderer and run
pagegen over cohort-v6 and all talents. The full `build_export` pass takes
roughly 5–6 minutes on this host.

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
cohort = json.load(open("backend/talent_scaling/fixtures/cohort-v6.json"))["talents"]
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
Base projection at closeout uses `base-full` and the pinned tome-1.7.6
`source_root`; expected final base state is `2,675` slots = `2,335 ok / 21
no_annotation / 19 needs_manual / 0 unsupported / 241 literal / 59 variable`
with pagegen `1,011/1,040`. No card runs the engine; the pinned tree stays
clean and untouched.

## Order and dependencies

| Step | Card | Depends | Main risk |
| ---: | --- | --- | --- |
| 1 | P10-1 static/exact literals | phase-10 docs committed | nested Throwing Knives stat spans and guarded correlated Glyphs observation |
| 2 | P10-2 Glyphs variables | P10-1 | descriptive text reads in sentence; conditional Fury formula stays in note |
| 3 | P10-3 Throwing Knives variables | P10-2 | exact correlated guard extensions for `rescaleCombatStats`/`getTalentMastery`; notes carry live-stat formulas |
| 4 | P10-4 Destroyer rows | P10-3 | nested `ceil` in `ctspd` carrier and `Raw Talent Level` bound |
| 5 | P10-5 QA and closeout | all cards | combined/base buckets, pagegen, tests, docs, and clean checks reconcile |

## Closeout

P10-5 writes `phase10-report.md` with the measured baseline, merged cards and
any fixes, bucket deltas, decisions actually taken, remaining unmapped gaps,
artifact paths and hashes, exact commands, and next starting point. It updates
`docs/README.md`, the orchestrator current-board pointer, and the assumptions
doc for non-obvious facts established by the cards. Expected final combined
state: `3,763` slots = `3,274 ok / 53 no_annotation / 19 needs_manual / 0
unsupported / 335 literal / 82 variable`; cohort-v6 pagegen `3/3`; all-talent
pagegen `1,437/1,488`; remaining 51 unmapped failing talents. Base projection
is re-measured and reported at closeout. No engine run, no wiki page edit, no
push, and no tracked artifacts.
