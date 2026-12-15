# Phase 6 plan: easiest-first cohort v2

Status: complete, closed 2026-12-15 in [`phase6-report.md`](phase6-report.md).
Created after phase 5 closed at `0eb6adc` and was pushed. Base for all phase-6
cards was the `talent-scaling-extraction` branch tip containing this plan and
board (on top of `0eb6adc`).

Board: [`phase6-tasks.md`](phase6-tasks.md). Triage:
[`phase6-triage.md`](phase6-triage.md). Cohort manifest:
[`../fixtures/cohort-v2.json`](../fixtures/cohort-v2.json).

## Purpose

Close the next 75 mapped pages — the easiest-first cohort: every page has
exactly one blocking slot, and all other slots on the page are already
resolved or the page has only two or three slots total. The goal is a second
complete, deterministic, notes-separated cohort (75/75 pages assemble) without
reopening the broader 228-page mapped gap.

No engine rerun is needed: the phase-5 `ts5-f6` extraction artifacts are the
frozen input; phase 6 changes only rendering maps, variable/literal tables, and
the nested-format export rule.

## Starting point

Private artifacts (gitignored):
`backend/talent_scaling/.artifacts/ts5-f6/{base-full,combined-full,overlay,base-export,combined-export}`.
Combined `phase1.jsonl` hash `79a92e66…b11e`, base hash `9209a05f…385c`.

| Measure | Phase-5 end | Cohort v2 |
| --- | ---: | ---: |
| Combined talents | 1,488 | 75 in cohort (0/75 assemble) |
| Combined slots | 3,769 | 157 (82 resolved + 75 blocking) |
| Pagegen all talents | 1,134 / 1,488 | — |
| Combined buckets | 3178 ok / 472 no_annotation / 37 needs_manual / 13 unsupported / 57 literal / 12 variable | 75 blockers |

Cohort-v2 blockers: 39 `assumed_static`, 32 `expression_unverified`, 2
`unverified_x`, 1 `no_source_candidate`, 1 unsupported argument instability.
Work classes: 29 static literals, 10 exact plain literals, 29 existing-template
carriers, 6 variable-text rows, 1 nested-format artifact.

## Scope

In scope:

- the 75 cohort-v2 pages and their 75 blocking slots;
- exact formulas through existing channels only: plain literal, existing
  template carrier, reviewed variable text + note;
- one technical exclusion for `T_AETHER_AVATAR:0` (nested `%s` list format);
- tests for every new map row and a pagegen/reconciliation pass;
- `phase6-report.md` closeout.

Out of scope:

- the remaining 228 mapped failing pages / 375 blocking slots (next cohort);
- the 51 failing talents without a mapped wiki page;
- wiki edits, publication, `Template:Trap` landing, new wiki templates;
- engine extraction reruns;
- changing phase-5 pages, existing `ok`/literal/variable rows, or unrelated
  buckets.

## Decisions and rules

- **D1 — approved 2026-12-15.** `T_TAKE_DOWN:1` uses the exact carrier
  `floor({{ctpd|10|400}} * (1 + sqrt(Talent Level of Unarmed Mastery / 5) / 1.5))`
  with the approved `Unarmed Mastery` talent-level label (analogous to
  approved `Character Level`).
- **D2 — Antimagic precedent.** `T_DEVICE_MASTERY:1` emits the exact base
  formula with a note for the additive `disarm_bonus` state modifier, rather
  than replacing the base formula with variable text.
- **D3 — no nested template parameters.** `T_SPINNING_BACKHAND:1` emits its
  exact formula as a plain literal using engine helper notation; do not put
  `{{cts|...}}` inside the `{{cs|...}}` x parameter. If the source-read card
  cannot spell the helpers unambiguously, stop and escalate; do not guess.
- **D4 — nested-format artifact.** `T_AETHER_AVATAR:0` is the `%d` level in
  `getSpellsList`'s nested `tformat`, not a top-level description span. Exclude
  it from exported/declared slots with a precise recorded reason. Do not emit a
  guessed `1` literal or `varies` text.
- **Exact-only remains.** A row that does not verify against its source and
  discovery evidence stays unresolved with a precise reason; never invent a
  transform. New wiki templates are not part of this phase.
- **Trap extension is existing contract.** Disarming Trap and Gravitic Trap
  reuse `{{trap|25|100|Cun}}` / `{{trap|25|100|Mag}}`; no template change.
- **Variable text pattern is approved.** Six state/equipment rows use
  descriptive plain text per slot and a preserved note outside `desc=`.
- **No publication.** No wiki page edit, no push, no committed generated
  artifact from the cards.

## Repeated formula families

- Weapon-mastery sqrt (4): `100 * sqrt(Talent Level / 5) / 1.5` for Bow
  Mastery, Skirmisher Sling Supremacy, Steamgun Mastery, Autoloader.
- Cunning-to-Spellpower (2): Arcane Cunning and Shadow Cunning.
- `max` damage helpers (3): Augment Despair, Infectious Miasma, Raze.
- Shield duration state (3): Barrier, Bone Armour, Shed Skin (`10/10/7 +
  shield_dur`).
- PM/Extension and PM carriers (5): Celerity, Time Dilation, Time Skip, Turn
  Back the Clock, Weapon Folding.
- Trap template extension (2): Disarming Trap, Gravitic Trap.
- Berserker pair (2): identical `cs` formula with `Str`.
- Static getters/fields (29): direct constants, no formula recovery needed.

## Cards and target deltas

Recommended decisions assumed (D1 exact carrier, D3 plain literal):

| Card | Work | Write set | Buckets after card | Cohort pagegen |
| --- | --- | --- | --- | ---: |
| P6-1 | 29 static-proven literals | `wiki.py`, tests | literal 57→86; no_annotation 472→443 | 29/75 |
| P6-2 | 10 exact plain literals | `wiki.py`, tests | literal 86→96; no_annotation→434; unsupported→12 | 39/75 |
| P6-3 | 15 routine template carriers | `wiki.py`, tests | ok 3178→3193; no_annotation→420; needs_manual→36 | 54/75 |
| P6-4 | 14 special/PM/trap carriers (D1–D3) | `wiki.py`, tests | ok→3206; literal→97; no_annotation→408; needs_manual→34 | 68/75 |
| P6-5 | 6 variable-text rows | `wiki.py`, tests | variable 12→18; no_annotation→402 | 74/75 |
| P6-6 | nested-format artifact exclusion (D4) | `export.py`, `pagegen.py`, tests | total slots 3769→3768; no_annotation→401 | 75/75 |
| P6-7 | QA, projection, report, closeout | `phase6-report.md`, docs pointers | final: 3206 ok / 401 no_annotation / 34 needs_manual / 12 unsupported / 97 literal / 18 variable over 3768 | 75/75 |

All-talent pagegen target: `1134/1488 → 1209/1488`. Remaining mapped failing
pages stay 228; total failing talents stay 279 (228 mapped + 51 unmapped).
If D2 chooses variable text, or D3 keeps a compliant carrier, the board records
the measured bucket delta instead of forcing the recommended table.

## Measurement path

No engine run. Project the frozen rows through the current renderer and run
pagegen over the fixture:

```sh
python3 - <<'PY'
import collections, json, sys
from pathlib import Path
sys.path.insert(0, "backend")
from talent_scaling import pagegen
from talent_scaling.export import build_export, load_rows

art = Path("backend/talent_scaling/.artifacts/ts5-f6")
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
for t in payload["talents"].values():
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
| 1 | P6-1 static literals | phase-6 docs | none; 29 direct literals |
| 2 | P6-2 exact plain literals | P6-1 | Eldritch helper spelling |
| 3 | P6-3 routine carriers | P6-2 | Mecharachnid `ctstmd`, Mind Injection `ctl` source check |
| 4 | P6-4 special carriers | P6-3, D1 confirmed | D1–D3, PM/nested helper spelling |
| 5 | P6-5 variable rows | P6-4 | wording stays plain and note cites source |
| 6 | P6-6 nested-format artifact | P6-5 | export/pagegen rule must not hide other missing placeholders |
| 7 | P6-7 QA and closeout | all | bucket and pagegen reconciliation |

All emission cards edit `wiki.py` and the same test file, so they are serial.
No parallel writing of `wiki.py`.

## Closeout

All cards P6-1 through P6-6 merged and P6-7 closed on 2026-12-15. Final
combined projection: `3,768` slots = `3,206 ok / 401 no_annotation / 34
needs_manual / 12 unsupported / 97 literal / 18 variable`; cohort v2 pagegen
`75/75`; all-talent pagegen `1,209/1,488`. Base projection: `2,678` slots and
pagegen `845/1,040`. Remaining: 228 mapped failing pages / 375 blocking slots
and 51 unmapped failing talents. Commits, decisions, hashes, and commands are
in [`phase6-report.md`](phase6-report.md).
