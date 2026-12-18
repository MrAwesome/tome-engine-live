# Phase 9 closeout report

Status: complete, closed 2026-12-18. The 75-page cohort v5 (next
easiest-first mapped pages, with two to six blocking slots) assembles 75/75
pages. All-talent pagegen is 1434/1488. No engine extraction was rerun; no wiki
page was edited and nothing was pushed.

Board: [`phase9-tasks.md`](phase9-tasks.md). Plan:
[`phase9-plan.md`](phase9-plan.md). Triage:
[`phase9-triage.md`](phase9-triage.md). Cohort manifest:
[`../fixtures/cohort-v5.json`](../fixtures/cohort-v5.json).

## Measured baseline and final state

Combined projection over the frozen `ts5-f6` `combined-full` rows with the
`ts5-f6` overlay source root; no engine run. Base projection uses the same
renderer with the pinned `tome-1.7.6` source root.

| Measure | Phase-8 end | Phase-9 end |
| --- | ---: | ---: |
| Combined slots | 3,765 | **3,763** |
| Combined buckets | 3,238 ok / 249 no_annotation / 29 needs_manual / 9 unsupported / 202 literal / 38 variable | **3,272 ok / 70 no_annotation / 19 needs_manual / 5 unsupported / 323 literal / 74 variable** |
| Cohort v5 pagegen | 0/75 (193 blocking slots) | **75/75** |
| All-talent pagegen | 1,359/1,488 | **1,434/1,488** |
| Base slots | 2,676 | **2,675** |
| Base buckets | 2,306 ok / 168 no_annotation / 28 needs_manual / 9 unsupported / 140 literal / 25 variable | **2,335 ok / 31 no_annotation / 19 needs_manual / 5 unsupported / 234 literal / 51 variable** |
| Base pagegen | 951/1,040 | **1,009/1,040** |

Combined bucket deltas: `ok +34`, `no_annotation -179`, `needs_manual -10`,
`unsupported -4`, `literal +121`, `variable +36`, total `-2` (the two excluded
artifacts `T_MUTATED_HAND:0` and `T_DEEPROCK_FORM:0`). Base deltas: `ok +29`,
`no_annotation -137`, `needs_manual -9`, `unsupported -4`, `literal +94`,
`variable +26`, total `-1` (the excluded base artifact `T_DEEPROCK_FORM:0`).
Base is a strict subset of combined except for the known `T_STONE_FORTRESS`
DLC text effect recorded in phase 5.

Cohort v5 baseline was 412 slots (219 resolved + 193 blocking), 0/75 pagegen.
All 193 blocking slots are resolved or excluded; the cohort now assembles
75/75.

## Merged cards and fixes

All phase-9 cards merged on `talent-scaling-extraction`; commits visible in the
branch history:

| Card / fix | Commit | Result |
| --- | --- | --- |
| P9-1 static literals I (54) | `5c47b10` feat(talent-scaling): emit cohort v5 static literals | literal 202→256; no_annotation 249→198; unsupported 9→6; cohort 18/75; all pagegen 1377/1488 |
| P9-2 static literals II/base+note (53) | `a51541d` feat(talent-scaling): emit cohort v5 static literals ii | literal 256→309; no_annotation 198→147; needs_manual 29→28; unsupported 6→5; cohort 31/75; all pagegen 1390/1488 |
| P9-3 exact plain literals (14) | `c9faf38` feat(talent-scaling): emit cohort v5 exact literals | literal 309→323; no_annotation 147→133; cohort 37/75; all pagegen 1396/1488 |
| P9-4 routine existing-template carriers (21) | `ebb5895` feat(talent-scaling): emit cohort v5 routine carriers | ok 3238→3259; no_annotation 133→114; needs_manual 28→26; cohort 48/75; all pagegen 1407/1488 |
| P9-5 special carriers/decisions (13) | `4048bb2` feat(talent-scaling): emit cohort v5 special carriers | ok 3259→3272; no_annotation 114→106; needs_manual 26→21; cohort 54/75; all pagegen 1413/1488 |
| P9-6 variable-text rows I (18) | `1ebf3a1` feat(talent-scaling): emit cohort v5 variable rows | variable 38→56; no_annotation 106→90; needs_manual 21→19; cohort 65/75; all pagegen 1424/1488 |
| P9-6 wording polish | `2e24dba` fix(talent-scaling): polish cohort v5 variable text | text/tests only; buckets unchanged |
| P9-7 variable-text rows II (18) | `262352b` feat(talent-scaling): emit cohort v5 variable rows ii | variable 56→74; no_annotation 90→72; cohort 73/75; all pagegen 1432/1488 |
| P9-7 wording polish | `7b6e86c` fix(talent-scaling): polish cohort v5 variable rows ii | text/tests only; buckets unchanged |
| P9-7 wording polish | `d4fad9f` fix(talent-scaling): reword cohort v5 variable rows ii | text/tests only; buckets unchanged |
| P9-7 wording polish | `474a1b6` fix(talent-scaling): finalize cohort v5 variable wording | text/tests only; buckets unchanged |
| P9-8 artifact exclusions (2) | `a29f599` fix(talent-scaling): exclude cohort v5 artifact slots | total slots 3765→3763; no_annotation 72→70; cohort 75/75; all pagegen 1434/1488 |
| P9-8 comment fix | `188a385` fix(talent-scaling): correct cohort v5 artifact comment | comment only |
| P9-9 QA and closeout | this docs commit | final reconciliation, report, assumptions/README/orchestrator updates |

The wording polish commits were text/test-only refinements of the variable
rows; bucket counts stayed on the card targets. The phase-9 board, plan, and
triage were introduced before the cards in the branch history (`fcffd19` docs
for phase 9, with `cohort-v5.json`).

## Decisions actually taken

- **D1 — nested-format artifact.** `T_MUTATED_HAND:0` is excluded from
  exported/declared slots with reason `nested_format_artifact`; it is the inner
  `descCombat` `%d%% %s` stat line (`100% Mag`) inside the outer `%s`, with no
  top-level placeholder
  (`game/addons/tome-cults/tome-cults/data/talents/demented/tentacles.lua:55-64,70-80`;
  `game/modules/tome/class/Object.lua:832,854`). Raw record stays private; the
  description is unchanged except no placeholder. Follow phase-8 D1.
- **D2 — conditional-fragment artifact.** `T_DEEPROCK_FORM:0` is excluded from
  exported/declared slots with reason `conditional_fragment_artifact`; it is
  the baseline-absent conditional Mountainhewn immunity clause
  (`game/modules/tome/data/talents/spells/deeprock.lua:52-54,60`). Description
  is unchanged except no placeholder; pagegen missing-placeholder strictness is
  preserved. Follow phase-7 D4.
- **D3 — base literal plus note extension.** `T_NIGHTMARE:4` emits literal
  `20` plus a note for the Sandman reduction
  `20 - combatTalentLimit(T_SANDMAN, 12, 4, 10)` when `T_SANDMAN` is known
  (`game/modules/tome/data/talents/psionic/nightmare.lua:33-38,82,86`;
  `game/modules/tome/data/talents/psionic/slumber.lua:108`).
  `T_SCATTER_SHOT:3` emits literal `20` plus notes for active Aim/Trueshot
  mark-chance modifiers
  (`game/modules/tome/data/talents/techniques/archery.lua:348-355,409-412`;
  `game/modules/tome/data/talents/techniques/marksmanship.lua:134`;
  `game/modules/tome/data/talents/techniques/sniper.lua:166`). Notes stay in
  `notes`/`existing_notes`, never `desc=`, following phase-8 D5.
- **D4 — trap template reuse.** Trap Mastery detection/disarm use free-text
  `Talent Level * Cunning` with the existing `cs` template. Trap Mastery
  stealth reuses `{{trap|25|100|Cun}}` and Purging Trap
  `:0`-`:4` reuse `25 + {{trap|25|100|Wil}} * 25` with `/2` and `/4`
  transforms; no new wiki template. Trap Mastery:6 and Purging Trap `:0`-`:4`
  preserve the note that Trap Priming controlling mastery uses `12/60`
  endpoints instead of `25/100`
  (`game/modules/tome/data/talents/cunning/traps.lua:73,84,97-106,565,636,665,777,1860,1948-1960`).
  Trap Mastery stealth also uses the approved sibling label `Talent Level of
  Trap Launcher`.
- **D5 — `max(ctmd, ctpd)` accessor carrier.** `T_AURA_OF_SILENCE:3` reuses the
  F2c-1 helper shape `max({{ctmd|1|110}}, {{ctpd|1|110}})` without an outer
  floor because this slot displays `%0.2f` unlike F2c-1
  (`game/modules/tome/data/talents/gifts/antimagic.lua:19-21,77,111-117`;
  `game/modules/tome/class/interface/Combat.lua:2152-2158,1771-1777`).
- **D6 — variable-text state channel.** The 36 equipment/state rows use short
  descriptive plain text that reads inside the fixed sentence, with no trailing
  spaces and no template markup, `<x>`, or `#slot`; exact formulas and
  dependency notes stay outside `desc=`. `SOURCE_PROVEN_STATIC` reason-only
  entries reclassify `assumed_static` rows to `equipment_state`/
  `state_dependent` before `SOURCE_REVIEWED_VARIABLE` matches; the correlated
  `combatScale` slots (`T_SUPERNOVA:3`, `T_SKIRMISHER_THROAT_SMASHER:3`) route
  through the exact-id `unverified_x` guard. Weapon Manifold rows stay on the
  variable channel; do not extend the `Paradox Spellpower` atom outside its
  existing `cs`/`cl` x contract, and preserve the exact
  `getParadoxSpellpower` note
  (`game/modules/tome/data/talents/chronomancy/temporal-combat.lua:273,291-292`;
  `game/modules/tome/data/talents/chronomancy/chronomancer.lua:154-185`).
- **D7 — nested full-description handling.** Nested constants
  `T_BOULDER_ROCK:3` `100` and `:7` `1`
  (`deeprock.lua:89,92; npcs.lua:1154,1160,1181; Actor.lua:6809`),
  `T_VOLCANIC_ROCK:0` `200` and `:4` `100`
  (`deeprock.lua:73,76; npcs.lua:1539,1546; Actor.lua:6790,6809`), and
  `T_SHIVGOROTH_FORM:3` `100`
  (`water.lua:198,206,211-225; Actor.lua:6809`) emit as plain literals.
  `T_BOULDER_ROCK:5` uses reviewed-correlated
  `{{cs|Strength * (2 * Raw Talent Level)|12|0|262|500}}`
  (`deeprock.lua:89,92; npcs.lua:1167,1181`).
  `T_SHIVGOROTH_FORM:6` emits plain literal
  `5 + combatSpellpower(0.05) + getTalentLevel(t)` after nested Ice Storm
  effective-level verification
  (`water.lua:198,206,225; Actor.lua:6717-6726`).
- **D8 — sibling talent-level labels.** `T_WEAKNESS:4` uses plain-text Gloom
  sibling labels `Talent Level of Gloom + Talent Level of Weakness + Talent
  Level of Mindrot + Talent Level of Sanctuary` in `cs`; `T_TRAP_MASTERY:6`
  uses `Talent Level of Trap Launcher`. No new wiki template
  (`gloom.lua:29-32,150,153`; `traps.lua:84,102-106,564,665,763,777`).
- **Guard details.** Every new entry is exact-id and reason-guarded; foreign
  reasons and existing `ok`/reviewed slots fail closed. The three P9-1 and one
  P9-2 raw `unsupported` `getTalentMastery` observation rows accept
  `unsupported` and emit constant `10` (Constitution); the recorded
  observation was a mis-correlation
  (`summon-distance.lua:423,490,495,666,734,739`;
  `summon-utility.lua:251-257,322,327`;
  `water.lua:198,206,211-225; Actor.lua:6809`). Frozen display tokens
  `T_SKIRMISHER_THROAT_SMASHER:1` `-49` and
  `T_SKIRMISHER_THE_ETERNAL_WARRIOR:4` `19` emit verbatim. Deeprock Form
  `:4`/`:6` accept raw `expression_source_unavailable` plus
  `no_transform_fit`. Existing `ok`/literal/variable rows and buckets were
  preserved throughout; notes stayed in `notes`/`existing_notes`, never
  `desc=`.

## Remaining gaps

- **Mapped failing pages:** 3 remaining mapped pages with 22 blocking slots:
  `T_DESTROYER` (7), `T_THROWING_KNIVES` (7), and `T_GLYPHS` (8); out of
  phase-9 scope.
- **Unmapped failing talents:** 51 failing talents without a mapped wiki page.
- Together these are the 54 failing talents in all-talent pagegen
  (`1488 - 1434 = 54`).
- **Template:Trap** remains a publication dependency; no wiki page edits,
  publication, or push occurred in phase 9. Publication of completed cohorts
  waits on the `Template:Trap` landing and a separate wiki-edit decision.
- The broader page-parity / formula-review backlog from phase 5 remains open and
  separate from this cohort closeout.

## Tests and clean checks

```sh
python3 -m unittest discover -s backend -p 'test_talent_scaling.py'
# Ran 680 tests in 6.876s; OK (skipped=3)
# 677 pass, 3 skip
```

Final projection/pagegen measurement command (frozen artifacts, current
renderer, no engine; run from the phase-9 worktree; combined and base were run
as two parallel processes):

```sh
python3 -u - <<'PY'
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

measure("combined", "combined-full", art / "overlay",
        "backend/talent_scaling/fixtures/cohort-v5.json")
measure("base", "base-full",
        Path("/home/glenn/code/t-engine4-worktrees/tome-1.7.6"))
PY
# combined elapsed 213.5
# combined {'ok': 3272, 'literal': 323, 'variable': 74, 'needs_manual': 19,
#           'no_annotation': 70, 'unsupported': 5} 3763
# combined all 1434 / 1488
# combined cohort 75 / 75
# base elapsed 169.1
# base {'ok': 2335, 'literal': 234, 'needs_manual': 19, 'variable': 51,
#       'no_annotation': 31, 'unsupported': 5} 2675
# base all 1009 / 1040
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
# clean after the phase-9 closeout commit; only the allowed docs changed
git ls-files backend/talent_scaling/.artifacts
# empty
```

No tracked generated artifacts are present; `.artifacts/` stays gitignored.

## Artifacts and hashes (unchanged, no extraction rerun)

Private, gitignored, under
`/home/glenn/code/tome-engine-live-talent-scaling/backend/talent_scaling/.artifacts/ts5-f6/`
(read-only frozen inputs; the phase-9 projection uses `combined-full`,
`base-full`, and `overlay` with the overlay source root). Hashes were rechecked
on 2026-12-18 and still match phase 5 / phase 7 / phase 8; the extractor was not
run in phase 9.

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

Start the next cohort from the remaining 3 mapped failing pages / 22 blocking
slots (`T_DESTROYER` 7, `T_THROWING_KNIVES` 7, `T_GLYPHS` 8), triaging by work
class as in [`phase9-triage.md`](phase9-triage.md); keep the 51 unmapped failing
talents separate until page mapping is decided. No next-phase board is active
yet. Publication of completed cohorts remains blocked on the `Template:Trap`
landing and a separate wiki-edit decision.
