# Phase 10 closeout report

Status: complete, closed 2026-12-18. The three-page cohort v6 (the last mapped
pages failing pagegen) assembles 3/3 pages. All-talent pagegen is 1437/1488.
Only the 51 unmapped failing talents remain. No engine extraction was rerun; no
wiki page was edited and nothing was pushed.

Board: [`phase10-tasks.md`](phase10-tasks.md). Plan:
[`phase10-plan.md`](phase10-plan.md). Triage:
[`phase10-triage.md`](phase10-triage.md). Cohort manifest:
[`../fixtures/cohort-v6.json`](../fixtures/cohort-v6.json).

## Measured baseline and final state

Combined projection over the frozen `ts5-f6` `combined-full` rows with the
`ts5-f6` overlay source root; no engine run. Base projection uses the same
renderer with the pinned `tome-1.7.6` source root.

| Measure | Phase-9 end | Phase-10 end |
| --- | ---: | ---: |
| Combined slots | 3,763 | **3,763** |
| Combined buckets | 3272 ok / 70 no_annotation / 19 needs_manual / 5 unsupported / 323 literal / 74 variable | **3274 ok / 53 no_annotation / 19 needs_manual / 0 unsupported / 335 literal / 82 variable** |
| Cohort v6 pagegen | 0/3 (22 blocking slots) | **3/3** |
| All-talent pagegen | 1,434/1,488 | **1,437/1,488** |
| Base slots | 2,675 | **2,675** |
| Base buckets | 2335 ok / 31 no_annotation / 19 needs_manual / 5 unsupported / 234 literal / 51 variable | **2335 ok / 21 no_annotation / 19 needs_manual / 0 unsupported / 241 literal / 59 variable** |
| Base pagegen | 1,009/1,040 | **1,011/1,040** |

Combined bucket deltas: `ok +2`, `no_annotation -17`, `needs_manual 0`,
`unsupported -5`, `literal +12`, `variable +8`, total `0`. Base deltas with
the same renderer and pinned base source: `ok 0`, `no_annotation -10`,
`needs_manual 0`, `unsupported -5`, `literal +7`, `variable +8`, total `0`.
Base is a strict subset of combined except for the known `T_STONE_FORTRESS`
DLC text effect recorded in phase 5.

Cohort v6 baseline was 33 declared slots (11 already-resolved `ok` + 22
blocking slots across `T_GLYPHS` 8, `T_THROWING_KNIVES` 7, `T_DESTROYER` 7),
0/3 pagegen. All 22 blocking slots are resolved; the cohort now assembles 3/3.

## Merged cards and fixes

All phase-10 cards merged on `talent-scaling-extraction`; commits visible in the
branch history:

| Card / fix | Commit | Result |
| --- | --- | --- |
| P10-1 static and exact literals (7) | `46b5940` feat(talent-scaling): emit cohort v6 static literals | literal 323→330; no_annotation 70→64; unsupported 5→4; cohort 0/3; all pagegen 1434/1488 |
| P10-1 guard fix | `dac7432` fix(talent-scaling): tighten cohort v6 observation guards | explicit observation `call_fn` guards for `T_GLYPHS:10`/`T_SLIME_ROOTS:1`; foreign calls fail closed; buckets unchanged |
| P10-1 triage doc fix | `f5fba98` docs(talent-scaling): fix cohort v6 triage test count | docs-only test-count correction |
| P10-2 Glyphs conditional variables (4) | `bb972fe` feat(talent-scaling): emit cohort v6 glyph variables | variable 74→78; no_annotation 64→60; cohort 1/3; all pagegen 1435/1488 |
| P10-3 Throwing Knives variables (4) | `b01ec1a` feat(talent-scaling): emit cohort v6 knife variables | variable 78→82; unsupported 4→0; cohort 2/3; all pagegen 1436/1488 |
| P10-4 Destroyer carriers/literals (7) | `3b4f2ec` feat(talent-scaling): emit cohort v6 destroyer rows | ok 3272→3274; literal 330→335; no_annotation 60→53; cohort 3/3; all pagegen 1437/1488 |
| P10-5 QA and closeout | this docs commit | final reconciliation, report, assumptions/README/orchestrator updates |

The phase-10 board, plan, and triage were introduced before the cards in the
branch history (`f80cd2b` docs for phase 10, with `cohort-v6.json`). The unit
suite grew from 680 tests at phase-9 closeout to 714 tests at card closeout
(3 skipped engine-gated tests).

## Decisions actually taken

- **D1 — Glyphs conditional damage variable route.** `T_GLYPHS:3`, `:5`, `:8`,
  and `:9` render `getGlyphDam`, which is `0` unless `T_GLYPHS_OF_FURY` is
  known; with Fury it delegates to `T_GLYPHS_OF_FURY.getTriggerDam =
  combatTalentSpellDamage(t_fury,1,100)`, with `damDesc` LIGHT/DARKNESS and
  `/2` for Twilight
  (`game/modules/tome/data/talents/celestial/glyphs.lua:51-58,339,351-357,369`).
  Full Sunlight/Moonlight rows emit descriptive variable text
  `a Glyphs of Fury-dependent amount of`; Twilight rows emit `half of a Glyphs
  of Fury-dependent amount of`. Notes stay outside `desc=` and carry the exact
  zero/Fury branch and damage-type formula. No new template.
- **D2 — Glyphs knockback exact literal and guard tightening.** `T_GLYPHS:10`
  emits exact literal `1` from `getTwilightKnockback`
  (`glyphs.lua:62,343,353,357`), not the frozen artifact observation
  `getTalentRange` (which returns `10` at `glyphs.lua:32`) or its `div10`
  transform. The exact-id correlated observation guard requires an explicit
  `call_fn` (no default) for `T_GLYPHS:10` (`getTalentRange`) and
  `T_SLIME_ROOTS:1` (`getTalentRadius`) after the guard fix `dac7432`; foreign
  observation calls fail closed.
- **D3 — Throwing Knives runtime stats and Lethality note.**
  `T_THROWING_KNIVES:8/:9/:10/:13` use descriptive variable text plus notes for
  `combatDamage(knives)`, `combatDamage(knives) * 1.4`,
  `combatAttack(knives)`, and `combatCrit(knives)` with exact dependency
  formulas
  (`game/modules/tome/data/talents/techniques/throwing-knives.lua:29,54-59,57,140,170-177,285-289`;
  `game/modules/tome/class/interface/Combat.lua:1362-1370,1374-1388,1445-1459,1467-1471,1477-1500,1648-1704`).
  Narrow exact-id/correlated-call guards extend the `rescaleCombatStats`
  primitive and `getTalentMastery` observation branches; foreign calls fail
  closed. `:0/:2` are constants `70`/`50` with a preserved note that
  `T_LETHALITY` swaps the second stat label from `Str` to `Cun` without
  changing the numeric weight
  (`throwing-knives.lua:35,61-63,183-188,210-212`); `:5` is constant `2`
  (`getReload`, `throwing-knives.lua:138`).
- **D4 — Destroyer carriers and raw-level literals.** `T_DESTROYER:1` emits
  `5 + ceil({{ctspd|6|30}})` and `:2` emits
  `min(100, ceil((5 + ceil({{ctspd|6|30}})) / 40 * 100))` through the existing
  `ctspd` carrier with args `6,30`
  (`game/addons/tome-ashes-urhrok/tome-ashes-urhrok/data/talents/corruptions/wrath.lua:178,185-202`).
  `:3/:5/:6/:7/:9` emit exact plain literals `ceil(dest / 3)`,
  `3 + ceil(dest / 2)`, `ceil(dest / 4)`, `ceil(dest / 2)`, and
  `dest * 0.4` with `dest = min(5, max(1, Raw Talent Level))` =
  `util.bound(raw,1,5)` and exact ceiling/float spelling
  (`wrath.lua:177,185,200-205`;
  `game/engines/default/engine/utils.lua:2418-2422`). Existing
  `T_DESTROYER:0/4/8/10` rows are unchanged and no new template was added.
- **D5 — Exact-only and fail-closed preservation.** Every new entry is
  exact-id and reason-guarded; foreign reasons, existing `ok`/reviewed rows, and
  foreign call shapes fail closed. Notes stay in `notes`/`existing_notes`, never
  `desc=`. No prose diffing, guessed transforms, new wiki template, artifact
  exclusions, publication, or engine run occurred.

## Remaining gaps

- **Mapped failing pages:** none. The last three mapped failing pages
  (`T_GLYPHS`, `T_THROWING_KNIVES`, `T_DESTROYER`) now assemble under pagegen
  (`3/3`).
- **Unmapped failing talents:** 51 failing talents without a mapped wiki page
  (`1488 - 1437 = 51`), out of phase-10 scope until page mapping is decided.
- **Template:Trap** remains a publication dependency; no wiki page edits,
  publication, or push occurred in phase 10. Publication of completed cohorts
  waits on the `Template:Trap` landing and a separate wiki-edit decision.
- The broader page-parity / formula-review backlog from phase 5 remains open and
  separate from this cohort closeout.
- No next phase board is active.

## Tests and clean checks

```sh
python3 -m unittest discover -s backend -p 'test_talent_scaling.py'
# Ran 714 tests in 6.882s; OK (skipped=3)
# 711 pass, 3 skip
```

Final projection/pagegen measurement command (frozen artifacts, current
renderer, no engine; run from the phase-10 worktree; combined and base were run
as two parallel processes):

```sh
cat > /tmp/opencode/ts10-p5-measure.py <<'PY'
import collections, json, sys, time
from pathlib import Path
sys.path.insert(0, "backend")
from talent_scaling import pagegen
from talent_scaling.export import build_export, load_rows

art = Path("/home/glenn/code/tome-engine-live-talent-scaling/backend/talent_scaling/.artifacts/ts5-f6")

def measure(label, rows_dir, source_root, cohort_path=None):
    rows = load_rows(art / rows_dir)
    ids = [r["talent_id"] for r in rows
           if r.get("status") in ("rendered", "rendered_partial")]
    start = time.time()
    payload = build_export(rows, ids, source_root=source_root)
    slots = payload["slots"]
    print(label, "elapsed", round(time.time() - start, 1), flush=True)
    print(label, dict(collections.Counter(s["status"] for s in slots.values())), len(slots), flush=True)
    allok = 0
    for tid, t in payload["talents"].items():
        try:
            pagegen.render_description(t, slots)
            allok += 1
        except pagegen.PageAssemblyError:
            pass
    print(label, "all", allok, "/", len(payload["talents"]), flush=True)
    if cohort_path:
        cohort = json.load(open(cohort_path))["talents"]
        ok = 0
        for tid in cohort:
            try:
                pagegen.render_description(payload["talents"][tid], slots)
                ok += 1
            except pagegen.PageAssemblyError:
                pass
        print(label, "cohort", ok, "/", len(cohort), flush=True)

which = sys.argv[1]
if which == "combined":
    measure("combined", "combined-full", art / "overlay",
            "backend/talent_scaling/fixtures/cohort-v6.json")
else:
    measure("base", "base-full",
            Path("/home/glenn/code/t-engine4-worktrees/tome-1.7.6"))
PY
python3 -u /tmp/opencode/ts10-p5-measure.py combined > /tmp/opencode/ts10-p5-combined.log 2>&1 &
python3 -u /tmp/opencode/ts10-p5-measure.py base > /tmp/opencode/ts10-p5-base.log 2>&1 &
wait
cat /tmp/opencode/ts10-p5-combined.log /tmp/opencode/ts10-p5-base.log
# combined elapsed 205.1
# combined {'ok': 3274, 'literal': 335, 'variable': 82, 'needs_manual': 19,
#           'no_annotation': 53} 3763
# combined all 1437 / 1488
# combined cohort 3 / 3
# base elapsed 168.4
# base {'ok': 2335, 'literal': 241, 'needs_manual': 19, 'variable': 59,
#       'no_annotation': 21} 2675
# base all 1011 / 1040
```

Clean checks:

```sh
git -C /home/glenn/code/t-engine4-worktrees/tome-1.7.6 status --short
# empty
git -C /home/glenn/code/t-engine4-worktrees/tome-1.7.6 describe --tags --always --dirty
# tome-1.7.6
git -C /home/glenn/code/t-engine4-worktrees/tome-1.7.6 rev-parse HEAD
# 624a67329fe2ad440c5b344785a9c73fcf22ae63
git status --short
# clean after the phase-10 closeout commit; only the allowed docs changed
git ls-files backend/talent_scaling/.artifacts
# empty
```

No tracked generated artifacts are present; `.artifacts/` stays gitignored.

## Artifacts and hashes (unchanged, no extraction rerun)

Private, gitignored, under
`/home/glenn/code/tome-engine-live-talent-scaling/backend/talent_scaling/.artifacts/ts5-f6/`
(read-only frozen inputs; the phase-10 projection uses `combined-full`,
`base-full`, and `overlay` with the overlay source root). Hashes were rechecked
on 2026-12-18 and still match phase 5 / phase 7 / phase 8 / phase 9; the
extractor was not run in phase 10.

| Artifact | sha256 |
| --- | --- |
| `base-full/phase1.jsonl` | `9209a05f1a20f84f856d9d89bb82715edcaf8673e66eb6cffd189c164e8f385c` |
| `combined-full/phase1.jsonl` | `79a92e66e60c819a3ecc8ef0a47ad55b5fa8ea9f0acbe268cd8bd3266da2b11e` |
| `base-export/slots.json` | `76204e44f7189175ea1f23819451d6bfc428013123bd67ccbf1116698d1a1da9` |
| `base-export/talents.json` | `52e0bbe8fab6baefca11218ad6bc93d2176743171062a5e590b853d7e5f3d83e` |
| `combined-export/slots.json` | `89701f53764a59808fb01b6d4ef9e6f103e8be608c42d6805df56d0659ceb309` |
| `combined-export/talents.json` | `08251ac92783c7d5137700cc8de478aca8f47a0cd64de5c0b869854338303e8e` |
| `run-summary.json` | `95eeb14254515fc7bec84d2a66fdb3e66815b1bec7450ecface261c175c03e98` |

## Next starting point

Phase 10 closes the mapped-page backlog: no mapped failing pages remain. No
next phase board is active. The remaining 51 unmapped failing talents need a
page-mapping decision before triage; publication of completed cohorts remains
blocked on the `Template:Trap` landing and a separate wiki-edit decision.
