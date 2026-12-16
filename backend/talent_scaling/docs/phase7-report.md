# Phase 7 closeout report

Status: complete, closed 2026-12-16. The 75-page cohort v3 (easiest-first
mapped pages with one blocking slot) assembles 75/75 pages. All-talent pagegen
is 1284/1488. No engine extraction was rerun; no wiki page was edited and
nothing was pushed.

Board: [`phase7-tasks.md`](phase7-tasks.md). Plan:
[`phase7-plan.md`](phase7-plan.md). Triage:
[`phase7-triage.md`](phase7-triage.md). Cohort manifest:
[`../fixtures/cohort-v3.json`](../fixtures/cohort-v3.json).

## Measured baseline and final state

Combined projection over the frozen `ts5-f6` `combined-full` rows with the
`ts5-f6` overlay source root; no engine run. Base projection uses the same
renderer with the pinned `tome-1.7.6` source root.

| Measure | Phase-6 end | Phase-7 end |
| --- | ---: | ---: |
| Combined slots | 3,768 | **3,767** |
| Combined buckets | 3,206 ok / 401 no_annotation / 34 needs_manual / 12 unsupported / 97 literal / 18 variable | **3,222 ok / 330 no_annotation / 32 needs_manual / 10 unsupported / 143 literal / 30 variable** |
| Cohort v3 pagegen | 0/75 (75 blocking slots) | **75/75** |
| All-talent pagegen | 1,209/1,488 | **1,284/1,488** |
| Base slots | 2,678 | **2,677** |
| Base buckets | 2,279 ok / 271 no_annotation / 33 needs_manual / 12 unsupported / 71 literal / 12 variable | **2,293 ok / 221 no_annotation / 31 needs_manual / 10 unsupported / 102 literal / 20 variable** |
| Base pagegen | 845/1,040 | **899/1,040** |

Combined bucket deltas: `ok +16`, `no_annotation -71`, `needs_manual -2`,
`unsupported -2`, `literal +46`, `variable +12`, total `-1` (the excluded
`T_STEALTH:0` conditional-fragment artifact). Base deltas: `ok +14`,
`no_annotation -50`, `needs_manual -2`, `unsupported -2`, `literal +31`,
`variable +8`, total `-1`. The excluded slot is in both scopes.

Base is a strict subset of combined except for the known `T_STONE_FORTRESS`
DLC text effect recorded in phase 5.

## Merged cards and fixes

All phase-7 cards merged on `talent-scaling-extraction`; commits visible in the
branch history:

| Card / fix | Commit | Result |
| --- | --- | --- |
| P7-1 static-proven literals (40) | `f546d38` feat(talent-scaling): emit cohort v3 static literals | literal 97→137; no_annotation 401→361; cohort 40/75 |
| P7-2 exact plain literals (5) | `8e266cd` feat(talent-scaling): emit cohort v3 exact literals | unsupported 12→11; no_annotation 361→357; literal 137→142; cohort 45/75 |
| P7-3 routine existing-template carriers (12) | `0678502` feat(talent-scaling): emit cohort v3 routine carriers | ok 3206→3218; no_annotation 357→346; needs_manual 34→33; cohort 57/75 |
| P7-4 special/decision/base-plus-note rows (5) | `8b9fc9a` feat(talent-scaling): emit cohort v3 special carriers | ok 3218→3222; literal 142→143; no_annotation 346→342; needs_manual 33→32; cohort 62/75 |
| P7-5 variable-text state rows (12) | `b4a9f8a` feat(talent-scaling): emit cohort v3 variable rows | variable 18→30; no_annotation 342→331; unsupported 11→10; cohort 74/75 |
| P7-6 conditional-fragment artifact exclusion (1) | `0037a72` fix(talent-scaling): exclude conditional fragment artifact slot | total slots 3768→3767; no_annotation 331→330; cohort 75/75 |
| P7-7 QA and closeout | this docs commit | final reconciliation and report |

The phase-7 board and plan were introduced in `199117f`
(docs(talent-scaling): open phase 7 cohort v3). No separate fix commits were
needed during phase 7.

## Decisions actually taken

- **D1 — sibling talent-level labels.** `Talent Level of Metalstar` (Bloodstar)
  and `Talent Level of Trap Launcher` (Trap Priming) are plain-text x labels in
  source-reviewed carriers; no new template. Bloodstar keeps the `max(..., 0.1)`
  clamp from `combatTalentScale` inside the `{{cs}}` x expression
  (`game/addons/tome-orcs/tome-orcs/data/talents/steam/mechstar.lua:31,67,76-81`;
  `game/modules/tome/class/interface/Combat.lua:1544-1547`). Trap Priming
  reuses the existing `{{trap}}` contract and Trap Launcher mastery endpoints
  (`game/modules/tome/data/talents/cunning/traps.lua:82-85,102-106,763,777,817-850`).
- **D2 — `Defense` derived-stat label.** Plain `Defense` is used for
  `combatDefense()` in Pace Yourself's `{{cs}}` and Trained Reactions' `{{cl}}`
  (`game/modules/tome/data/talents/techniques/tireless-combatant.lua:101-103,121-129`;
  `game/modules/tome/class/interface/Combat.lua:1277-1284,1505-1510`;
  `game/modules/tome/data/talents/techniques/mobility.lua:303-305,354-364`;
  `game/modules/tome/class/interface/Combat.lua:1277-1284,1521-1534,1606-1621`).
- **D3 — Slumber base literal plus note.** `T_SLUMBER:2` emits exact base
  literal `20` with a note outside `desc=`: when `T_SANDMAN` is known, the value
  is `20 - combatTalentLimit(T_SANDMAN, 12, 4, 10)`
  (`game/modules/tome/data/talents/psionic/slumber.lua:33-38,72-78,108`). The
  literal review path carries notes without moving the slot out of the
  `literal` bucket.
- **D4 — conditional-fragment artifact.** `T_STEALTH:0` is excluded from
  exported/declared slots with reason `conditional_fragment_artifact` and source
  `game/modules/tome/data/talents/cunning/stealth.lua:41-47,141-153,187-190` +
  `game/engines/default/engine/interface/ActorTalents.lua:85`. The raw extractor
  record stays private; the description text is unchanged except no placeholder;
  pagegen's general missing-placeholder failure is not weakened.
- Exact-only guards, reason separation, and notes-outside-`desc=` were
  preserved throughout. The cooldown-base precedent was extended to
  `T_HOLD_THE_GROUND:1` = `12` and `T_INNER_POWER:2` = `10`;
  `T_SKULLCRACKER:0` uses variable text plus a preserved note for its
  headgear/Strength/`rescaleDamage` dependency rather than a guessed literal.

## Remaining gaps

- **Mapped failing pages:** 153 remaining mapped pages with 300 blocking slots
  (next cohort; out of phase-7 scope).
- **Unmapped failing talents:** 51 failing talents without a mapped wiki page.
- Together these are the 204 failing talents in all-talent pagegen
  (`1488 - 1284 = 204`).
- **Template:Trap** remains a publication dependency; no wiki page edits,
  publication, or push occurred in phase 7.
- The broader page-parity / formula-review backlog from phase 5 remains open and
  separate from this cohort closeout.

## Tests and clean checks

```sh
python3 -m unittest discover -s backend -p 'test_talent_scaling.py'
# Ran 555 tests in 6.311s; 552 pass, 3 skip; OK
```

Final projection/pagegen measurement command (frozen artifacts, current
renderer, no engine; run from the phase-7 worktree):

```sh
python3 -u - <<'PY'
import collections, json, sys, time
from pathlib import Path
sys.path.insert(0, "backend")
from talent_scaling import pagegen
from talent_scaling.export import build_export, load_rows

art = Path("/home/glenn/code/tome-engine-live-talent-scaling/backend/talent_scaling/.artifacts/ts5-f6")
rows = load_rows(art / "combined-full")
ids = [r["talent_id"] for r in rows
       if r.get("status") in ("rendered", "rendered_partial")]
start = time.time()
payload = build_export(rows, ids, source_root=art / "overlay")
slots = payload["slots"]
print("elapsed", round(time.time() - start, 1))
print(dict(collections.Counter(s["status"] for s in slots.values())), len(slots))

cohort = json.load(open("backend/talent_scaling/fixtures/cohort-v3.json"))["talents"]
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
# elapsed 307.4
# {'ok': 3222, 'literal': 143, 'no_annotation': 330, 'variable': 30,
#  'needs_manual': 32, 'unsupported': 10} 3767
# cohort 75 / 75 all 1284 / 1488
```

Base projection used the same script with `art / "base-full"` and
`source_root=Path("/home/glenn/code/t-engine4-worktrees/tome-1.7.6")`, pagegen
over all payload talents:

```sh
# elapsed 237.5
# {'ok': 2293, 'no_annotation': 221, 'literal': 102, 'needs_manual': 31,
#  'variable': 20, 'unsupported': 10} 2677
# all 899 / 1040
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
# clean after the phase-7 closeout commit; only the allowed docs changed
```

No tracked generated artifacts are present; `.artifacts/` stays gitignored.

## Artifacts and hashes (unchanged, no extraction rerun)

Private, gitignored, under
`backend/talent_scaling/.artifacts/ts5-f6/`. The phase-5 frozen inputs were
read only; their hashes still match phase 5 and `run-summary.json` when verified
on 2026-12-16, and the extractor was not run in phase 7.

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

Start the next cohort from the remaining 153 mapped failing pages / 300
blocking slots, triaging by work class as in
[`phase7-triage.md`](phase7-triage.md); keep the 51 unmapped failing talents
separate until page mapping is decided. No next-phase board is active yet.
Publication of completed cohorts remains blocked on the `Template:Trap` landing
and a separate wiki-edit decision.
