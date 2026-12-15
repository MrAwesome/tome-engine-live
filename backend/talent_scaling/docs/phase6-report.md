# Phase 6 closeout report

Status: complete, closed 2026-12-15. The 75-page cohort v2 (easiest-first
mapped pages with one blocking slot) assembles 75/75 pages. All-talent pagegen
is 1209/1488. No engine extraction was rerun; no wiki page was edited and
nothing was pushed.

Board: [`phase6-tasks.md`](phase6-tasks.md). Plan:
[`phase6-plan.md`](phase6-plan.md). Triage:
[`phase6-triage.md`](phase6-triage.md). Cohort manifest:
[`../fixtures/cohort-v2.json`](../fixtures/cohort-v2.json).

## Measured baseline and final state

Combined projection over the frozen `ts5-f6` `combined-full` rows with the
`ts5-f6` overlay source root; no engine run.

| Measure | Phase-5 end | Phase-6 end |
| --- | ---: | ---: |
| Combined slots | 3,769 | **3,768** |
| Combined buckets | 3,178 ok / 472 no_annotation / 37 needs_manual / 13 unsupported / 57 literal / 12 variable | **3,206 ok / 401 no_annotation / 34 needs_manual / 12 unsupported / 97 literal / 18 variable** |
| Cohort v2 pagegen | 0/75 (75 blocking slots) | **75/75** |
| All-talent pagegen | 1,134/1,488 | **1,209/1,488** |
| Base slots | 2,679 | 2,678 |
| Base buckets | 2,259 ok / 315 no_annotation / 36 needs_manual / 13 unsupported / 47 literal / 9 variable | 2,279 ok / 271 no_annotation / 33 needs_manual / 12 unsupported / 71 literal / 12 variable |
| Base pagegen | — | 845/1,040 |

Combined bucket deltas: `ok +28`, `no_annotation -71`, `needs_manual -3`,
`unsupported -1`, `literal +40`, `variable +6`, total `-1` (the excluded
`T_AETHER_AVATAR:0` nested-format artifact). Base deltas: `ok +20`,
`no_annotation -44`, `needs_manual -3`, `unsupported -1`, `literal +24`,
`variable +3`, total `-1`. The excluded slot is in both scopes.

Base projection used the same current renderer with the pinned
`tome-1.7.6` source root. Base is a strict subset of combined except for the
known `T_STONE_FORTRESS` DLC text effect recorded in phase 5.

## Merged cards and fixes

All phase-6 cards merged on `talent-scaling-extraction`; commits visible in the
branch history:

| Card / fix | Commit | Result |
| --- | --- | --- |
| P6-1 static-proven literals (29) | `4c74ff3` feat(talent-scaling): emit cohort v2 static literals | literal 57→86; cohort 29/75 |
| P6-2 exact plain literals (10) | `84de50b` feat(talent-scaling): emit cohort v2 exact literals | unsupported 13→12; literal 86→96; cohort 39/75 |
| P6-3 routine existing-template carriers (15) | `6c81669` feat(talent-scaling): emit cohort v2 routine carriers | ok +15; needs_manual 37→36; cohort 54/75 |
| P6-3 fix | `3edc0a8` fix(talent-scaling): floor Dark Torrent display | Dark Torrent `{{cs}}` display flooring |
| P6-4 special/PM/trap/decision carriers (14) | `08bd3c8` feat(talent-scaling): emit cohort v2 special carriers | ok 3193→3206; literal 96→97; no_annotation 420→408; needs_manual 36→34; cohort 68/75 |
| P6-4 fix | `16e32d4` fix(talent-scaling): gate Crushing Hold slowdown at level 5 | Crushing Hold Talent Level >= 5 condition |
| P6-5 variable-text state rows (6) | `0cee9ce` feat(talent-scaling): emit cohort v2 variable rows | no_annotation 408→402; variable 12→18; cohort 74/75 |
| P6-6 nested-format artifact exclusion (1) | `fdc5c07` fix(talent-scaling): exclude nested format artifact slot | total 3769→3768; no_annotation 402→401; cohort 75/75 |
| P6-7 QA and closeout | this docs commit | final reconciliation and report |

The phase-6 board and plan were introduced in `3df0235`; D1 approval was
recorded in `e36c9cc`.

## Decisions actually taken

- **D1 — approved 2026-12-15.** `T_TAKE_DOWN:1` uses the exact carrier
  `floor({{ctpd|10|400}} * (1 + sqrt(Talent Level of Unarmed Mastery / 5) / 1.5))`
  with the approved `Unarmed Mastery` talent-level label.
- **D2 — Antimagic precedent.** `T_DEVICE_MASTERY:1` emits the exact base
  formula with the additive `disarm_bonus` state note outside `desc=`, rather
  than replacing the base formula with variable text.
- **D3 — no nested template parameters.** `T_SPINNING_BACKHAND:1` emits the
  exact formula as a plain literal using engine helper notation; no nested
  `{{cts}}` inside the `{{cs}}` x parameter.
- **D4 — nested-format artifact.** `T_AETHER_AVATAR:0` is excluded from
  exported/declared slots and recorded in
  `talents["T_AETHER_AVATAR"]["excluded_slots"]` with
  `reason=nested_format_artifact` and source citation
  `game/modules/tome/data/talents/spells/aether.lua:222-245,256-264`. It is the
  inner `%d` level in `getSpellsList`'s nested `At level %d: %s` `tformat`
  inside the outer `%s`, not a top-level description span. No guessed literal
  or variable text was emitted; the raw extractor record stays private and the
  description text is otherwise unchanged. Pagegen's general missing-placeholder
  failure was not weakened.
- Exact-only guards, reason separation, and notes-outside-`desc=` were
  preserved throughout. `Template:Trap` was reused for Disarming Trap and
  Gravitic Trap; no new wiki template.

## Remaining gaps

- **Mapped failing pages:** 228 remaining mapped pages with 375 blocking slots
  (next cohort; out of phase-6 scope).
- **Unmapped failing talents:** 51 failing talents without a mapped wiki page.
- Together these are the 279 failing talents in all-talent pagegen
  (`1488 - 1209 = 279`).
- **Template:Trap** remains a publication dependency; no wiki page edits,
  publication, or push occurred in phase 6.
- The broader page-parity / formula-review gap from phase 5 remains separate
  from this cohort closeout.

## Tests and clean checks

```sh
python3 -m unittest discover -s backend -p 'test_talent_scaling.py'
# Ran 506 tests in 7.154s, 503 pass, 3 skip; OK
```

Final projection/pagegen measurement command (frozen artifacts, current
renderer, no engine):

```sh
python3 -u - <<'PY'
import collections, json, sys
from pathlib import Path
sys.path.insert(0, "backend")
from talent_scaling import pagegen
from talent_scaling.export import build_export, load_rows

art = Path("/home/glenn/code/tome-engine-live-talent-scaling/backend/talent_scaling/.artifacts/ts5-f6")
rows = load_rows(art / "combined-full")
ids = [r["talent_id"] for r in rows
       if r.get("status") in ("rendered", "rendered_partial")]
payload = build_export(rows, ids, source_root=art / "overlay")
slots = payload["slots"]
print(dict(collections.Counter(s["status"] for s in slots.values())), len(slots))

cohort = json.load(open("backend/talent_scaling/fixtures/cohort-v2.json"))["talents"]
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
# buckets {'ok': 3206, 'no_annotation': 401, 'variable': 18, 'literal': 97,
#          'needs_manual': 34, 'unsupported': 12} 3768
# cohort 75 / 75 all 1209 / 1488
```

Base projection used the same snippet with `base-full` and source root
`/home/glenn/code/t-engine4-worktrees/tome-1.7.6`: `2678` slots, buckets
`2279 ok / 271 no_annotation / 33 needs_manual / 12 unsupported / 71 literal /
12 variable`, pagegen `845/1040`.

Clean checks:

```sh
git -C /home/glenn/code/t-engine4-worktrees/tome-1.7.6 status --short
# empty
git -C /home/glenn/code/t-engine4-worktrees/tome-1.7.6 describe --tags --always --dirty
# tome-1.7.6
git -C /home/glenn/code/t-engine4-worktrees/tome-1.7.6 rev-parse HEAD
# 624a67329fe2ad440c5b344785a9c73fcf22ae63
git status --short
# clean after the phase-6 closeout commit; only the six allowed docs changed
```

No tracked generated artifacts are present; `.artifacts/` stays gitignored.

## Artifacts and hashes (unchanged, no extraction rerun)

Private, gitignored, under
`backend/talent_scaling/.artifacts/ts5-f6/`. The phase-5 frozen inputs were
read only; their hashes still match phase 5 and `run-summary.json`, and the
extractor was not run in phase 6.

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

Start the next cohort from the remaining 228 mapped failing pages / 375
blocking slots, triaging by work class as in
[`phase6-triage.md`](phase6-triage.md); keep the 51 unmapped failing talents
separate until page mapping is decided. Publication of completed cohorts
remains blocked on the `Template:Trap` landing and a separate wiki-edit
decision.
