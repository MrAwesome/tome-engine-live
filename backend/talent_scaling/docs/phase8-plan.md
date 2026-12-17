# Phase 8 plan: easiest-first cohort v4

Status: complete, closed 2026-12-17; see [`phase8-report.md`](phase8-report.md).
Created 2026-12-16. Follows phase 7 closed at `4eddebc` in
[`phase7-report.md`](phase7-report.md). Base for all phase-8 cards is the
`talent-scaling-extraction` branch tip containing this plan and board (on top
of `4eddebc`).

Board: [`phase8-tasks.md`](phase8-tasks.md). Triage:
[`phase8-triage.md`](phase8-triage.md). Cohort manifest:
[`../fixtures/cohort-v4.json`](../fixtures/cohort-v4.json).

## Purpose

Close the next 75 mapped pages — the next easiest-first cohort: all 65
remaining mapped pages with one blocking slot plus the first 10 two-blocker
pages sorted by total slots then `talent_id`. The goal is a fourth complete,
deterministic, notes-separated cohort (75/75 pages assemble) without reopening
the broader 78-page mapped gap.

No engine rerun is needed: the phase-5 `ts5-f6` extraction artifacts remain the
frozen input; phase 8 changes rendering maps, literal/variable tables, one
xexpr guard, two artifact exclusions, and notes support for two base+note
literals.

## Starting point

Private artifacts (gitignored):
`backend/talent_scaling/.artifacts/ts5-f6/{base-full,combined-full,overlay,base-export,combined-export}`.
Combined `phase1.jsonl` hash `79a92e66…b11e`, base hash `9209a05f…385c`.

| Measure | Phase-7 end | Cohort v4 |
| --- | ---: | ---: |
| Combined talents | 1,488 | 75 in cohort (0/75 assemble) |
| Combined slots | 3,767 | 324 (239 resolved + 85 blocking) |
| Pagegen all talents | 1,284 / 1,488 | — |
| Combined buckets | 3222 ok / 330 no_annotation / 32 needs_manual / 10 unsupported / 143 literal / 30 variable | 85 blockers |
| Base slots | 2,677 = 2293 ok / 221 no_annotation / 31 needs_manual / 10 unsupported / 102 literal / 20 variable | measured at closeout |
| Base pagegen | 899 / 1,040 | — |

Cohort-v4 blockers: 61 `assumed_static`, 14 `expression_unverified`, 3
`ambiguous_composition`, 2 `ambiguous_call`, 1 `transform_unsupported`, 2
`needs_manual/no_source_candidate`, 1 `needs_manual/unverified_x`, and 1
unsupported observation `getTalentRadius`. Work classes: 52 static literals
(including two base+note rows), 7 exact plain literals, 16 existing-template
carriers (15 direct + 1 xexpr), 8 variable-text rows, and 2 artifact
exclusions.

Selection details: 65 one-blocker pages plus 10 two-blocker pages
(`T_AUGMENTATION`, `T_DARK_VISION`, `T_DECAYING_GROUNDS`,
`T_EXPLOSION_EXPERT`, `T_GLOOM`, `T_HIDEOUS_VISIONS`, `T_MASS_HYSTERIA`,
`T_MASTER_MARKSMAN`, `T_POLARIZATION`, `T_QUANTUM_TUNNELLING`). All 85
blocking slots are triaged in [`phase8-triage.md`](phase8-triage.md).

## Scope

In scope:

- the 75 cohort-v4 pages and their 85 blocking slots;
- exact formulas through existing channels only: plain literal, existing
  template carrier, reviewed variable text + note, exact `xexpr` atom;
- exact-base-plus-note for `T_SLEEP:3` and `T_FRAGMENTATION_SHOT:4`;
- two technical artifact exclusions for `T_DREAM_HAMMER:0` and
  `T_EXOSKELETON:0`;
- extending `GLOOM_X_SLOTS` for `T_GLOOM:2` without a new template;
- tests for every new map row and a pagegen/reconciliation pass;
- `phase8-report.md` closeout.

Out of scope:

- the remaining 78 mapped failing pages / 215 blocking slots (next cohort);
- the 51 failing talents without a mapped wiki page;
- wiki edits, publication, `Template:Trap` landing, new wiki templates;
- engine extraction reruns;
- changing phase-5/6/7 pages, existing `ok`/literal/variable rows, or unrelated
  buckets.

## Decisions and rules

- **D1 — nested-format artifact.** `T_DREAM_HAMMER:0` is the inner
  `descCombat` `%d%% %s` stat line (`120% Wil`) inside the outer `%s`, with no
  top-level placeholder
  (`game/modules/tome/data/talents/psionic/dream-smith.lua:109-116`;
  `game/modules/tome/class/Object.lua:832,854`). Exclude it via
  `ARTIFACT_SLOT_EXCLUSIONS` with reason `nested_format_artifact`. The main
  damage slot `T_DREAM_HAMMER:4` is already `ok` `{{ctwd|140|210}}`. Raw record
  stays private; description is unchanged except no placeholder.
- **D2 — runtime-state artifact.** `T_EXOSKELETON:0` is the live
  `self.exoskeleton_absorb or 0` first `%d` in `Current exoskeleton life:
  %d/%d` (`game/addons/tome-orcs/tome-orcs/data/talents/steam/gadgets.lua:130-146`),
  spent shield life rather than a scaling formula. Exclude it via
  `ARTIFACT_SLOT_EXCLUSIONS` with reason `runtime_state_artifact`; baseline 0 is
  not a constant to emit; description is unchanged except no placeholder;
  pagegen strictness is not weakened.
- **D3 — Gesture of Guarding variable text.** `T_GESTURE_OF_GUARDING:0` uses
  descriptive variable text (e.g. `hand-damage-dependent`) plus a preserved
  note `trunc(getGuardPercent(t) * best free-hand combatDamage / 100)` with
  `getGuardPercent = combatTalentLimit(t,80,25,45)`. Do not add a new `Best
  Free Hand Melee Damage` atom. Source:
  `game/modules/tome/data/talents/cursed/gestures.lua:20-40,262-267,301-306`;
  `game/modules/tome/class/interface/Combat.lua:1687`.
- **D4 — no nested template for Psychic Lobotomy.** `T_PSYCHIC_LOBOTOMY:2`
  emits exact plain literal `combatLimit(combatTalentMindDamage(t, 10, 50), 50,
  0, 0, 34.7, 34.7)` using engine helper notation with `%d` display truncation,
  following the phase-6 D3 no-nested-template rule; do not nest `{{ctmd}}`
  inside `{{cl}}`'s x parameter.
  Source `game/modules/tome/data/talents/psionic/psychic-assault.lua:75,77,104,108`.
- **D5 — base literal + note extension.** `T_SLEEP:3` emits exact base literal
  `20` plus a note for the `T_SANDMAN`-known reduction
  `20 - combatTalentLimit(T_SANDMAN, 12, 4, 10)`. `T_FRAGMENTATION_SHOT:4`
  emits exact base literal `20` plus a note for active Aim/Trueshot mark-chance
  modifiers. Notes stay outside `desc=`, following the phase-7 `T_SLUMBER:2`
  precedent.
- **D6 — exact floor spelling for Deploy Turret.** `T_DEPLOY_TURRET:1` emits
  `5 + floor({{ctstmd|5|50}})` from `getFlameArmor`
  (`game/addons/tome-orcs/tome-orcs/data/talents/steam/turrets.lua:40,42,76,82`);
  the cached page's omission of `floor` is not followed.
- **D7 — Polarization latent attrs are static zero.** No shipped setter for
  `positive_at_rest`/`negative_at_rest` exists in base plus the four DLC trees;
  `energies.lua:122-125` reads `(attr or 0)`, so `T_POLARIZATION:0/1` emit
  static literal `0` (same latent-default precedent as phase-7
  `T_OBLITERATING_SMASH:0`).
- **Existing symbols/contracts.** Reuse `Character Level`, `Raw Talent Level`,
  `Max Life`, `Willpower`, `Cunning`, `Resilience`, the existing `Gloom` xexpr
  atom, and existing template parameter order; no new wiki template.
  - `T_TIDAL_WAVE:0` is a correlated `getTalentRadius` observation whose exact
    radius is `1 + 0.5 * getDuration` (`water.lua:127-129,134,155-163`); emit
    `1 + 0.5 * (3 + {{ctspd|5|5}})` through an exact-id reviewed-correlated
    carrier guard (like `T_SLIME_ROOTS:1`, but carrier-shaped).
  - `T_GLOOM:2` extends `GLOOM_X_SLOTS` to accept the existing
    `{{cs|(Total Talent Levels in {{c|Gloom}} category)|1|1|40|20|0.7}}` atom
    (`gloom.lua:29-31,44,123,127`); preserve `T_SANCTUARY:1` and fail closed on
    unknown slots/contexts.
  - `T_LIVING_LIGHTNING:3` reuses the approved `Max Life` atom in
    `Max Life * 0.2`; `T_AUGMENTATION`, `T_DREAD`, `T_CALL_OF_THE_MAUSOLEUM`,
    and `T_MINOTAUR` reuse existing labels/templates.
  - `T_EXPLOSION_EXPERT:2` uses the documented raw parameter form
    `{{cts|2|6|raw}}` inside the exact log formula.
  - `T_DARK_VISION:2` reuses the exact `T_DARK_TORRENT:1` /
    `T_DARK_TENDRILS:2` four-raw-level `cs` fragment.
- **Exact-only remains.** A row that does not verify against its source and
  discovery evidence stays unresolved with a precise reason; never invent a
  transform. New wiki templates are not part of this phase.
- **No prose diffing.** Notes stay in `notes`/`existing_notes`, never in
  `desc=`; variable rows use descriptive plain text per slot that reads in the
  surrounding sentence.
- **No publication.** No wiki page edit, no push, no committed generated
  artifact from the cards.

## Repeated formula families

- **Static fields/getters (50 direct + 2 base+note):** direct constants for
  radius/range/duration/chance/percentage fields. The base+note rows are Sleep
  (Sandman reduction) and Fragmentation Shot (active Aim/Trueshot modifiers).
  Polarization's two latent attr slots are static `0` by no-shipped-setter
  source proof.
- **Exact plain formulas (7):** Fearscape Shift raw-level vision radius, Ice
  Wall length, Hateful Whisper jump chance, Living Lightning `Max Life * 0.2`,
  Metatemporal Spinner and Master Marksman weapon-mastery sqrt shapes, and
  Psychic Lobotomy nested combat-limit mind-damage expression.
- **Existing-template carriers (15 direct + 1 xexpr):** Call of the Mausoleum
  and Dread (`Character Level + cs`), Illumination (`ceil(15 + ctspd)`),
  Minotaur (`Resilience` summon duration), Predator (`cts * 50`), Stone Vines
  (`floor(cts) + 4`), Tidal Wave (`1 + 0.5 * (3 + ctspd)`), Deploy Turret
  (`5 + floor(ctstmd)`), Upgrade (`100 + 3 * floor(cts)`), Explosive Shot
  (`ctl`), Augmentation Strength/Dexterity (`ceil(cts * stat)`), Dark Vision
  (four-raw-level `cs`), Decaying Grounds (`max(ctspd, ctmd)`), Explosion
  Expert (raw `cts` log formula), and Gloom (`GLOOM_X_SLOTS` atom extension).
- **Equipment/state variables (8):** Deflection critical power,
  Drake-Infused Blood kill count, Dual Weapon Defense offhand damage, Gesture
  of Guarding free-hand damage, Eldritch Infusion shield tiers, Eldritch Stone
  shield duration, Black Hole active Entropic Wasting, and Quantum Tunnelling
  shield duration.
- **Artifacts (2):** Dream Smith's Hammer nested `descCombat` stat line;
  Exoskeleton live `exoskeleton_absorb` current-life value.

## Cards and target deltas

Decisions D1–D7 recommended as written:

| Card | Work | Write set | Buckets after card | Cohort pagegen | All pagegen |
| --- | --- | --- | --- | ---: | ---: |
| P8-1 | 50 static-proven literals | `wiki.py`, tests | literal 143→193; no_annotation 330→280 | 41/75 | 1325/1488 |
| P8-2 | 6 exact plain literals | `wiki.py`, tests | literal 193→199; no_annotation 280→274 | 47/75 | 1331/1488 |
| P8-3 | 12 routine carriers | `wiki.py`, tests | ok 3222→3234; no_annotation 274→263; needs_manual 32→31 | 58/75 | 1342/1488 |
| P8-4 | 6 special/base+note/decision rows (D4–D6) | `wiki.py`, tests | ok 3234→3237; literal 199→202; no_annotation 263→259; needs_manual 31→30; unsupported 10→9 | 64/75 | 1348/1488 |
| P8-5 | 8 variable-text rows (D3) | `wiki.py`, tests | variable 30→38; no_annotation 259→251 | 72/75 | 1356/1488 |
| P8-6 | Gloom xexpr carrier | `xexpr.py`, tests | ok 3237→3238; needs_manual 30→29 | 73/75 | 1357/1488 |
| P8-7 | 2 artifact exclusions (D1–D2) | `export.py`, tests | total 3767→3765; no_annotation 251→249 | 75/75 | 1359/1488 |
| P8-8 | QA, combined/base projection, report, closeout | phase-8 docs + assumptions/README/orchestrator | final: 3238 ok / 249 no_annotation / 29 needs_manual / 9 unsupported / 202 literal / 38 variable over 3765 | 75/75 | 1359/1488 |

All cards touch `backend/test_talent_scaling.py`, so they are serial in this
order even when the implementation file differs (`xexpr.py` in P8-6,
`export.py` in P8-7). No parallel writing.

Remaining after the planned cards: 78 mapped failing pages / 215 blocking slots
and 51 unmapped failing talents; total failing talents 129 (`1488 - 1359`).
If a review changes a route or a row fails its source check, record the
measured bucket delta instead of forcing this table.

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
cohort = json.load(open("backend/talent_scaling/fixtures/cohort-v4.json"))["talents"]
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
| 1 | P8-1 static literals | phase-8 docs committed | 50 direct literals; keep exact display text and latent Polarization source proof |
| 2 | P8-2 exact plain literals | P8-1 | Raw-level/Max Life labels and display truncation |
| 3 | P8-3 routine carriers | P8-2 | `Resilience`, stat labels, `cts|raw`, and fail-closed guards |
| 4 | P8-4 special decisions | P8-3 | Base+notes outside `desc=`, Psychic Lobotomy literal guard, Tidal Wave observation carrier, Deploy floor |
| 5 | P8-5 variable rows | P8-4 | Wording reads in sentence; notes cite exact state source |
| 6 | P8-6 Gloom xexpr carrier | P8-5 | Extend only `GLOOM_X_SLOTS`; preserve `T_SANCTUARY:1`; fail closed |
| 7 | P8-7 artifact exclusions | P8-6 | Exclude only two exact slots; preserve pagegen missing-placeholder strictness |
| 8 | P8-8 QA and closeout | all cards | Reconcile combined/base buckets, pagegen, tests, docs, and clean checks |

## Closeout

P8-8 writes `phase8-report.md` with the measured baseline, merged cards and any
fixes, bucket deltas, decisions actually taken, remaining gaps, artifact paths
and hashes, exact commands, and the next starting point. It updates
`docs/README.md`, the orchestrator current-board pointer, and the assumptions
doc for the non-obvious facts established by the cards (artifact exclusions,
Gesture variable route, Psychic Lobotomy literal, base+note precedents,
Deploy floor, Polarization latent defaults, Gloom xexpr extension). Expected
final combined state: `3,765` slots = `3,238 ok / 249 no_annotation / 29
needs_manual / 9 unsupported / 202 literal / 38 variable`; cohort-v4 pagegen
`75/75`; all-talent pagegen `1,359/1,488`; remaining 78 mapped failing pages /
215 blocking slots and 51 unmapped failing talents. Base projection is
re-measured and reported at closeout. No engine run, no wiki page edit, no
push, and no tracked artifacts.
