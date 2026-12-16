# Phase 7 plan: easiest-first cohort v3

Status: complete, closed 2026-12-16 (`phase7-report.md`). Created 2026-12-15.
Follows phase 6 closed at `564c909` in [`phase6-report.md`](phase6-report.md).
Base for all phase-7 cards is the `talent-scaling-extraction` branch tip
containing this plan and board (on top of `564c909`).

Board: [`phase7-tasks.md`](phase7-tasks.md). Triage:
[`phase7-triage.md`](phase7-triage.md). Cohort manifest:
[`../fixtures/cohort-v3.json`](../fixtures/cohort-v3.json).

## Purpose

Close the next 75 mapped pages — the next easiest-first cohort: mapped pages
failing the current phase-6 `ts5-f6` projection with exactly one blocking slot,
sorted by total slots then `talent_id`. The goal is a third complete,
deterministic, notes-separated cohort (75/75 pages assemble) without reopening
the broader 153-page mapped gap.

No engine rerun is needed: the phase-5 `ts5-f6` extraction artifacts remain the
frozen input; phase 7 changes only rendering maps, literal/variable tables,
notes support for one literal, and the conditional-fragment export rule.

## Starting point

Private artifacts (gitignored):
`backend/talent_scaling/.artifacts/ts5-f6/{base-full,combined-full,overlay,base-export,combined-export}`.
Combined `phase1.jsonl` hash `79a92e66…b11e`, base hash `9209a05f…385c`.

| Measure | Phase-6 end | Cohort v3 |
| --- | ---: | ---: |
| Combined talents | 1,488 | 75 in cohort (0/75 assemble) |
| Combined slots | 3,768 | 230 (155 resolved + 75 blocking) |
| Pagegen all talents | 1,209 / 1,488 | — |
| Combined buckets | 3206 ok / 401 no_annotation / 34 needs_manual / 12 unsupported / 97 literal / 18 variable | 75 blockers |

Cohort-v3 blockers: 51 `assumed_static`, 17 `expression_unverified`, 1
`ambiguous_composition`, 1 `ambiguous_call`, 1 `no_source_candidate`, 1
`unverified_x`, 1 unsupported `rescaleDamage`, 1 unsupported observation
`getTalentRadius`, and 1 `conditional_fragment`. Work classes: 41 static
literals, 5 exact plain literals, 16 existing-template carriers, 12
variable-text rows, and 1 conditional-fragment artifact.

## Scope

In scope:

- the 75 cohort-v3 pages and their 75 blocking slots;
- exact formulas through existing channels only: plain literal, existing
  template carrier, reviewed variable text + note;
- exact-base-plus-note for `T_SLUMBER:2`;
- one technical exclusion for `T_STEALTH:0` (baseline-absent conditional
  fragment);
- tests for every new map row and a pagegen/reconciliation pass;
- `phase7-report.md` closeout.

Out of scope:

- the remaining 153 mapped failing pages / 300 blocking slots (next cohort);
- the 51 failing talents without a mapped wiki page;
- wiki edits, publication, `Template:Trap` landing, new wiki templates;
- engine extraction reruns;
- changing phase-5/6 pages, existing `ok`/literal/variable rows, or unrelated
  buckets.

## Decisions and rules

- **D1 — sibling talent-level labels.** `Talent Level of Metalstar` (Bloodstar)
  and `Talent Level of Trap Launcher` (Trap Priming) are plain-text x labels in
  source-reviewed carriers, analogous to approved `Unarmed Mastery` and
  `Raw Talent Level of ...`. No new template. Bloodstar keeps the `0.1` clamp
  from `combatTalentScale` inside the `{{cs}}` x expression.
- **D2 — `Defense` derived-stat label.** Use plain `Defense` for
  `combatDefense()` in Pace Yourself's `{{cs}}` x and Trained Reactions'
  `{{cl}}` x; the source-read cards verify the free-text x against source and
  recorded contexts.
- **D3 — base literal + note for Slumber.** `T_SLUMBER:2` emits exact base
  literal `20` with a note outside `desc=`: when `T_SANDMAN` is known, the value
  is `20 - combatTalentLimit(T_SANDMAN, 12, 4, 10)`
  (`data/talents/psionic/slumber.lua:33-38,72-78,108`). Extend the literal
  review path to carry notes without moving the bucket, following the phase-6
  Antimagic/Device Mastery exact-base-plus-note precedent.
- **D4 — conditional-fragment artifact.** `T_STEALTH:0` is the baseline-absent
  nested optional `range %d in an unlit grid` clause
  (`cunning/stealth.lua:41-47,141-153,187-190`), already recorded as
  `conditional_fragment`, not a top-level scaling slot. Exclude it from
  exported/declared slots with reason `conditional_fragment_artifact` and a
  precise recorded detail/source. The raw extractor record stays private; its
  description text is unchanged except no placeholder; pagegen's general
  missing-placeholder failure is not weakened.
- **Cooldown-base precedent.** `T_HOLD_THE_GROUND:1` = `12` and
  `T_INNER_POWER:2` = `10` follow the phase-6 `T_CONTINGENCY:1` base-literal
  precedent for `getTalentCooldown(t)`; runtime cooldown modifiers are not
  folded into the literal.
- **Existing symbols/contracts.** Reuse `Resilience`, `PM`, `Extension`, the
  `{{trap}}` contract, and existing template parameter order. Summon durations
  use the documented `floor({{cs|...}}) + Resilience` form; no baked `-1`.
- **Exact-only remains.** A row that does not verify against its source and
  discovery evidence stays unresolved with a precise reason; never invent a
  transform. New wiki templates are not part of this phase.
- **No prose diffing.** Notes stay in `notes`/`existing_notes`, never in
  `desc=`; variable rows use descriptive plain text per slot that reads in the
  surrounding sentence.
- **No publication.** No wiki page edit, no push, no committed generated
  artifact from the cards.

## Repeated formula families

- **Static fields/getters (40 direct + 1 base+note):** direct constants; one
  base+note row is Slumber's Sandman-dependent reduction.
- **Exact plain formulas (5):** Fiery Hands/Shock Hands `Talent Level / 3`,
  Psyshot weapon mastery sqrt, Slime Roots clamped radius, Spellcraft raw-level
  cooldown clamp.
- **Reused existing-map carriers (3):** Call of the Crypt (`T_ASSEMBLE:0`
  shape), Dirge Acolyte (`T_DIRGE_OF_FAMINE:0` shape), Dark Tendrils
  (`T_DARK_TORRENT:1` exact fragment).
- **Summon-duration `Resilience` carriers (4):** Fire Drake, Hydra, Jelly,
  Turtle.
- **Other exact carriers (9):** Bullseye, Stop, Biofeedback, Trap Launcher,
  Take a Bite, Bloodstar, Pace Yourself, Trained Reactions, Trap Priming.
- **Equipment/state variables (12):** golem state (2), psiblade multiplier
  (2), shield duration/block (2), and combo/mindcrit/fixedart/spellpower/gold/
  headgear state (6).
- **Conditional-fragment artifact (1):** Stealth.

## Cards and target deltas

Recommended decisions assumed (D1–D4):

| Card | Work | Write set | Buckets after card | Cohort pagegen |
| --- | --- | --- | --- | ---: |
| P7-1 | 40 static-proven literals | `wiki.py`, tests | literal 97→137; no_annotation 401→361 | 40/75 |
| P7-2 | 5 exact plain literals | `wiki.py`, tests | unsupported 12→11; no_annotation→357; literal→142 | 45/75 |
| P7-3 | 12 routine carriers | `wiki.py`, tests | ok 3206→3218; no_annotation→346; needs_manual 34→33 | 57/75 |
| P7-4 | 5 special/decision rows (D1–D3) | `wiki.py`, tests | ok→3222; literal→143; no_annotation→342; needs_manual→32 | 62/75 |
| P7-5 | 12 variable-text rows | `wiki.py`, tests | variable 18→30; no_annotation→331; unsupported→10 | 74/75 |
| P7-6 | conditional-fragment artifact exclusion (D4) | `export.py`, `pagegen.py`, tests | total slots 3768→3767; no_annotation→330 | 75/75 |
| P7-7 | QA, projection, report, closeout | `phase7-report.md`, docs pointers | final: 3222 ok / 330 no_annotation / 32 needs_manual / 10 unsupported / 143 literal / 30 variable over 3767 | 75/75 |

All-talent pagegen target: `1209/1488 → 1284/1488`. Remaining mapped failing
pages drop to 153 pages / 300 blocking slots; total failing talents drop to 204
(153 mapped + 51 unmapped). If a D2/D3 review changes an emission route or a
row fails its source check, the board records the measured bucket delta instead
of forcing the table.

## Measurement path

No engine run. Project the frozen rows through the current renderer and run
pagegen over the fixture. The full `build_export` pass takes roughly 6 minutes
on this host.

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
```

Acceptance commands per card also run
`python3 -m unittest discover -s backend -p 'test_talent_scaling.py'`.
No card runs the engine. The pinned tree stays clean and untouched.

## Order and dependencies

| Step | Card | Depends | Main risk |
| ---: | --- | --- | --- |
| 1 | P7-1 static literals | phase-7 docs | 40 direct literals; preserve `5.0` text and cooldown-base precedent |
| 2 | P7-2 exact plain literals | P7-1 | Rounding/display precision and Raw Talent Level clamp |
| 3 | P7-3 routine carriers | P7-2 | `Resilience`, PM/Extension, `ctl`/`cl`/`cs`/`trap` parameter order |
| 4 | P7-4 special/decision carriers | P7-3, D1–D3 confirmed by source reads | Metalstar/Defense labels, Slumber note path, Trap Priming mastery |
| 5 | P7-5 variable rows | P7-4 | Wording stays plain; notes cite exact source and state dependency |
| 6 | P7-6 conditional-fragment artifact | P7-5 | export exclusion must not hide other missing placeholders |
| 7 | P7-7 QA and closeout | all | bucket and pagegen reconciliation, base/combined projection |

All emission cards edit `wiki.py` and the same test file, so they are serial.
No parallel writing of `wiki.py`.

## Closeout

Complete 2026-12-16: P7-7 wrote `phase7-report.md` with the measured baseline,
merged cards and fixes, bucket deltas, decisions D1–D4, remaining gaps,
artifact paths/hashes, exact commands, and the next starting point. It updated
`docs/README.md`, the orchestrator current-board pointer, and the assumptions
doc for non-obvious facts established by the cards. Measured final: `3,767`
slots = `3,222 ok / 330 no_annotation / 32 needs_manual / 10 unsupported / 143
literal / 30 variable`; cohort-v3 pagegen `75/75`; all-talent pagegen
`1,284/1,488`; remaining 153 mapped failing pages / 300 blocking slots and 51
unmapped failing talents.
