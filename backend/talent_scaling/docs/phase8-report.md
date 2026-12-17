# Phase 8 closeout report

Status: complete, closed 2026-12-17. The 75-page cohort v4 (easiest-first
mapped pages with one or two blocking slots) assembles 75/75 pages. All-talent
pagegen is 1359/1488. No engine extraction was rerun; no wiki page was edited
and nothing was pushed.

Board: [`phase8-tasks.md`](phase8-tasks.md). Plan:
[`phase8-plan.md`](phase8-plan.md). Triage:
[`phase8-triage.md`](phase8-triage.md). Cohort manifest:
[`../fixtures/cohort-v4.json`](../fixtures/cohort-v4.json).

## Measured baseline and final state

Combined projection over the frozen `ts5-f6` `combined-full` rows with the
`ts5-f6` overlay source root; no engine run. Base projection uses the same
renderer with the pinned `tome-1.7.6` source root.

| Measure | Phase-7 end | Phase-8 end |
| --- | ---: | ---: |
| Combined slots | 3,767 | **3,765** |
| Combined buckets | 3,222 ok / 330 no_annotation / 32 needs_manual / 10 unsupported / 143 literal / 30 variable | **3,238 ok / 249 no_annotation / 29 needs_manual / 9 unsupported / 202 literal / 38 variable** |
| Cohort v4 pagegen | 0/75 (85 blocking slots) | **75/75** |
| All-talent pagegen | 1,284/1,488 | **1,359/1,488** |
| Base slots | 2,677 | **2,676** |
| Base buckets | 2,293 ok / 221 no_annotation / 31 needs_manual / 10 unsupported / 102 literal / 20 variable | **2,306 ok / 168 no_annotation / 28 needs_manual / 9 unsupported / 140 literal / 25 variable** |
| Base pagegen | 899/1,040 | **951/1,040** |

Combined bucket deltas: `ok +16`, `no_annotation -81`, `needs_manual -3`,
`unsupported -1`, `literal +59`, `variable +8`, total `-2` (the two excluded
artifacts `T_DREAM_HAMMER:0` and `T_EXOSKELETON:0`). Base deltas: `ok +13`,
`no_annotation -53`, `needs_manual -3`, `unsupported -1`, `literal +38`,
`variable +5`, total `-1` (the excluded base artifact `T_DREAM_HAMMER:0`). Base
is a strict subset of combined except for the known `T_STONE_FORTRESS` DLC text
effect recorded in phase 5.

Cohort v4 baseline was 324 slots (239 resolved + 85 blocking), 0/75 pagegen.
All 85 blocking slots are resolved or excluded; the cohort now assembles 75/75.

## Merged cards and fixes

All phase-8 cards merged on `talent-scaling-extraction`; commits visible in the
branch history:

| Card / fix | Commit | Result |
| --- | --- | --- |
| P8-1 static-proven literals (50) | `2a2ef06` feat(talent-scaling): emit cohort v4 static literals | literal 143→193; no_annotation 330→280; cohort 41/75; all pagegen 1325/1488 |
| P8-2 exact plain literals (6) | `1c47c48` feat(talent-scaling): emit cohort v4 exact literals | literal 193→199; no_annotation 280→274; cohort 47/75; all pagegen 1331/1488 |
| P8-3 routine existing-template carriers (12) | `3b0e479` feat(talent-scaling): emit cohort v4 routine carriers | ok 3222→3234; no_annotation 274→263; needs_manual 32→31; cohort 58/75; all pagegen 1342/1488 |
| P8-4 special/decision/base-plus-note rows (6) | `53495cc` feat(talent-scaling): emit cohort v4 special carriers | ok 3234→3237; literal 199→202; no_annotation 263→259; needs_manual 31→30; unsupported 10→9; cohort 64/75; all pagegen 1348/1488 |
| P8-5 variable-text state rows (8) | `08fc8e7` feat(talent-scaling): emit cohort v4 variable rows | variable 30→38; no_annotation 259→251; cohort 72/75; all pagegen 1356/1488 |
| P8-6 Gloom xexpr carrier (1) | `3b38b54` feat(talent-scaling): extend Gloom xexpr carrier | ok 3237→3238; needs_manual 30→29; cohort 73/75; all pagegen 1357/1488 |
| P8-7 artifact exclusions (2) | `0ed085a` fix(talent-scaling): exclude cohort v4 artifact slots | total slots 3767→3765; no_annotation 251→249; cohort 75/75; all pagegen 1359/1488 |
| P8-8 QA and closeout | this docs commit | final reconciliation, report, assumptions/README/orchestrator updates |

No separate fix commits were needed beyond the card commits (P8-7 is the
exclusion fix card). The phase-8 board, plan, and triage were introduced before
the cards in the branch history (`eed8180` docs for phase 8).

## Decisions actually taken

- **D1 — nested-format artifact.** `T_DREAM_HAMMER:0` is excluded from
  exported/declared slots with reason `nested_format_artifact`; it is the inner
  `descCombat` `%d%% %s` stat line (`120% Wil`) inside the outer `%s`, with no
  top-level placeholder
  (`game/modules/tome/data/talents/psionic/dream-smith.lua:109-116`;
  `game/modules/tome/class/Object.lua:832,854`). Raw record stays private; the
  description is unchanged except no placeholder. The main damage slot
  `T_DREAM_HAMMER:4` remains `ok` `{{ctwd|140|210}}`.
- **D2 — runtime-state artifact.** `T_EXOSKELETON:0` is excluded with reason
  `runtime_state_artifact`; its first `%d` in `Current exoskeleton life: %d/%d`
  is live `self.exoskeleton_absorb or 0` (spent shield life), not a scaling
  formula
  (`game/addons/tome-orcs/tome-orcs/data/talents/steam/gadgets.lua:130-146`).
  Baseline `0` is not emitted as a constant; description is unchanged except no
  placeholder and pagegen missing-placeholder strictness is preserved.
- **D3 — Gesture of Guarding variable text.** `T_GESTURE_OF_GUARDING:0` emits
  variable text `hand-damage-dependent` plus note
  `trunc(getGuardPercent(t) * best free-hand combatDamage / 100)` with
  `getGuardPercent = combatTalentLimit(t,80,25,45)`; no new
  `Best Free Hand Melee Damage` atom
  (`game/modules/tome/data/talents/cursed/gestures.lua:20-40,262-267,301-306`;
  `game/modules/tome/class/interface/Combat.lua:1687`). Guard accepts the frozen
  row's actual `no_transform_fit` reason (plus triage's `expression_unverified`).
  The other seven variable rows emit their own short descriptive plain text and
  preserve exact dependency notes outside `desc=`.
- **D4 — Psychic Lobotomy plain literal.** `T_PSYCHIC_LOBOTOMY:2` emits exact
  plain literal `combatLimit(combatTalentMindDamage(t, 10, 50), 50, 0, 0, 34.7,
  34.7)` with `%d` display truncation through an exact-id
  reviewed-correlated guard for the unstable-`x` `combatLimit` call;
  `{{ctmd}}` is not nested inside `{{cl}}`'s x
  (`game/modules/tome/data/talents/psionic/psychic-assault.lua:75,77,104,108`).
- **D5 — base literal plus note extension.** `T_SLEEP:3` emits base literal
  `20` plus a note for `20 - combatTalentLimit(T_SANDMAN, 12, 4, 10)` when
  `T_SANDMAN` is known; `T_FRAGMENTATION_SHOT:4` emits base literal `20` plus a
  note for active Aim/Trueshot mark-chance modifiers. Notes stay outside
  `desc=`, following the phase-7 `T_SLUMBER:2` precedent
  (`game/modules/tome/data/talents/psionic/dreaming.lua:34-39,93,97`;
  `game/modules/tome/data/talents/psionic/slumber.lua:108`;
  `game/modules/tome/data/talents/techniques/archery.lua:294-301,315-324`;
  `game/modules/tome/data/talents/techniques/marksmanship.lua:134`;
  `game/modules/tome/data/talents/techniques/sniper.lua:166`).
- **D6 — Deploy Turret exact floor.** `T_DEPLOY_TURRET:1` emits
  `5 + floor({{ctstmd|5|50}})` from `getFlameArmor`; the cached page's omitted
  `floor` is not followed
  (`game/addons/tome-orcs/tome-orcs/data/talents/steam/turrets.lua:40,42,76,82`;
  `game/addons/tome-orcs/tome-orcs/superload/mod/class/interface/Combat.lua:100-105`).
- **D7 — Polarization latent attrs static zero.** No shipped setter for
  `positive_at_rest`/`negative_at_rest` exists in base plus the four DLC trees;
  `energies.lua:122-125` reads `(attr or 0)`, so `T_POLARIZATION:0/1` emit
  static literal `0`
  (`game/addons/tome-orcs/tome-orcs/data/talents/celestial/energies.lua:122-125`;
  `game/modules/tome/class/Actor.lua:577-586`), following the phase-7
  `T_OBLITERATING_SMASH:0` latent-default precedent.
- **Gloom xexpr extension.** `GLOOM_X_SLOTS` includes only `T_GLOOM:2` in
  addition to `T_SANCTUARY:1`, resolving the existing
  `{{cs|(Total Talent Levels in {{c|Gloom}} category)|1|1|40|20|0.7}}` atom
  with no new template; `T_SANCTUARY:1` is preserved and unknown/missing
  contexts fail closed
  (`game/modules/tome/data/talents/cursed/gloom.lua:29-31,44,123,127`).
- **Guard details.** Every new entry is exact-id and reason-guarded; foreign
  reasons and existing `ok`/reviewed slots fail closed. `T_CRUSADE:3` accepts
  its stale raw `ambiguous_call` reason via a per-row `from_reason`
  (`celestial/guardian.lua:198,223-227`). `T_LIVING_LIGHTNING:3` requires the
  discovery `max_life=400` token `80` and fails closed when missing or
  inconsistent (`spells/energy-alchemy.lua:203-213`). `T_DARK_VISION:2` uses
  the reviewed-correlated four-raw-level `cs` guard
  (`cursed/darkness.lua:140-153,374-376`). `T_TIDAL_WAVE:0` uses an exact-id
  reviewed-correlated carrier guard for observation `getTalentRadius`
  (`spells/water.lua:127-129,134,155-163`;
  `game/engines/default/engine/interface/ActorTalents.lua:1056-1059`).
  Existing `ok`/conditional/static buckets were preserved throughout; notes
  stayed in `notes`/`existing_notes`, never `desc=`.

## Remaining gaps

- **Mapped failing pages:** 78 remaining mapped pages with 215 blocking slots
  (next cohort; out of phase-8 scope). This is the phase-7-end 153 pages / 300
  blocking slots minus cohort v4's 75 pages / 85 blocking slots.
- **Unmapped failing talents:** 51 failing talents without a mapped wiki page.
- Together these are the 129 failing talents in all-talent pagegen
  (`1488 - 1359 = 129`).
- **Template:Trap** remains a publication dependency; no wiki page edits,
  publication, or push occurred in phase 8. Publication of completed cohorts
  waits on the `Template:Trap` landing and a separate wiki-edit decision.
- The broader page-parity / formula-review backlog from phase 5 remains open and
  separate from this cohort closeout.

## Tests and clean checks

```sh
python3 -m unittest discover -s backend -p 'test_talent_scaling.py'
# Ran 611 tests in 6.794s; OK
# 608 pass, 3 skip
```

Final projection/pagegen measurement command (frozen artifacts, current
renderer, no engine; run from the phase-8 worktree):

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
    print(label, "elapsed", round(time.time() - start, 1))
    print(label, dict(collections.Counter(s["status"] for s in slots.values())), len(slots))
    allok = 0
    for tid, t in payload["talents"].items():
        try:
            pagegen.render_description(t, slots)
            allok += 1
        except pagegen.PageAssemblyError:
            pass
    print(label, "all", allok, "/", len(payload["talents"]))
    if cohort_path:
        cohort = json.load(open(cohort_path))["talents"]
        ok = 0
        for tid in cohort:
            try:
                pagegen.render_description(payload["talents"][tid], slots)
                ok += 1
            except pagegen.PageAssemblyError:
                pass
        print(label, "cohort", ok, "/", len(cohort))

measure("combined", "combined-full", art / "overlay",
        "backend/talent_scaling/fixtures/cohort-v4.json")
measure("base", "base-full",
        Path("/home/glenn/code/t-engine4-worktrees/tome-1.7.6"))
PY
# combined elapsed 283.5
# combined {'ok': 3238, 'literal': 202, 'no_annotation': 249,
#           'variable': 38, 'needs_manual': 29, 'unsupported': 9} 3765
# combined all 1359 / 1488
# combined cohort 75 / 75
# base elapsed 220.7
# base {'ok': 2306, 'no_annotation': 168, 'literal': 140,
#       'needs_manual': 28, 'variable': 25, 'unsupported': 9} 2676
# base all 951 / 1040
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
# clean after the phase-8 closeout commit; only the allowed docs changed
git ls-files backend/talent_scaling/.artifacts
# empty
```

No tracked generated artifacts are present; `.artifacts/` stays gitignored.

## Artifacts and hashes (unchanged, no extraction rerun)

Private, gitignored, under
`/home/glenn/code/tome-engine-live-talent-scaling/backend/talent_scaling/.artifacts/ts5-f6/`
(read-only frozen inputs; the phase-8 projection uses `combined-full`,
`base-full`, and `overlay` with the overlay source root). Hashes were rechecked
on 2026-12-17 and still match phase 5 / phase 7; the extractor was not run in
phase 8.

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

Start the next cohort from the remaining 78 mapped failing pages / 215 blocking
slots, triaging by work class as in [`phase8-triage.md`](phase8-triage.md);
keep the 51 unmapped failing talents separate until page mapping is decided. No
next-phase board is active yet. Publication of completed cohorts remains blocked
on the `Template:Trap` landing and a separate wiki-edit decision.
