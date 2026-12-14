# Phase 5 formula work plan

Status: content work complete 2026-12-14. F1/A4-SR-COMP is merged at
`0fa9927`, F2a at `2b47295`, F2a-carriers at `2a5c6ef`, F2b-review at
`7ef95a0`, F2b-1 at `bb735df`, F2b-2 at `6377364`, F2b-3 at `ef76851`, F2b-4
at `72b7425`, F2b-5 at `26172aa`, F2c-review at `79d3eaa`, F2c-1 at `f817ddd`,
F2c-2 at `9450a23`, F2d at `92337cf`, F3 at `fa4cc8a`, F4 at `9af0e1b`
plus the citation fix `6a4a50a`, F5 at `dddcc47`, and F6 closeout (report
`phase5-report.md`). All 75 cohort pages assemble with notes separated from
`desc=`; the final extraction has 0 failures and parity is re-audited with
`trap`. Publication is blocked on `Template:Trap` and a publication decision.
This is the execution plan for the remaining formula/content work inside phase
5, not a new phase and not a publication plan.

Board: [`phase5-tasks.md`](phase5-tasks.md). Slot inventory and source routes:
[`phase5-triage.md`](phase5-triage.md).

## Purpose

Close the remaining target pages so every one of the 75 mapped pages has a
deterministic, engine-grounded `desc=` ready for human review.

The engine and export pipeline are in place. The remaining work is content:
prove exact formulas, emit them through the existing literal/template channels,
resolve or explicitly classify the hard tail, move behaviour notes out of
`desc=`, then run the final QA and page-parity pass.

## Starting point

- Full base + DLC engine run at `656b633`: `1489` candidates, `0` failed,
  reconciled, `213.1 s`; `phase1.jsonl` hash matches P0.
- Current combined projection: `3769` slots = `3154 ok / 522 no_annotation /
  39 needs_manual / 14 unsupported / 40 literal`.
- Target cohort: `35/75` pages assemble; `40` blocked.
- Blockers: `37` pages with at least one sampled slot, `2` pages with `<x>` in
  a manual fragment, `1` unsupported slot.
- A5d closed the placeholder gap: every `ok`, `needs_manual`, or `literal` slot
  with a recorded span now marks its span. The eight trap pages assemble.
- F1 reviewed all 20 non-CONDITIONAL source-review rows: 13 exact/literal
  (3 carriers, 7 new literals, 3 already literal) and 7 sampled (5 equipment,
  2 state).
- F2a emitted the 7 literals; F2a-carriers emitted the 3 carriers. Combined
  projection is `3157 ok / 512 no_annotation / 39 needs_manual / 14
  unsupported / 47 literal`; 75-page pagegen is `42/75`.
- F2b-review resolved all 20 remaining composite slots as exact: 6 literals,
  11 template carriers, and 3 symbolic PM/Extension fragments.
- F2b-1 emitted the 6 plain literals; F2b-2 emitted 4 `cl`/`ctl` carriers;
  F2b-3 emitted 5 `cts`/`ctstmd` carriers; F2b-4 emitted 2 nested carriers;
  F2b-5 emitted 3 PM/Extension fragments. F2c-review resolved the 7 accessor
  slots; F2c-1 emitted 5 `max(ctmd, ctpd)` carriers and F2c-2 emitted 2
  literals. Combined projection is `3176 ok / 485 no_annotation / 39
  needs_manual / 14 unsupported / 55 literal`; 75-page pagegen is `60/75`.
- F2d added the variable-text channel and resolved the 7 equipment/state slots;
  F3 resolved the two anomalies as variable text and Shaloren Speed as its
  exact literal; F4 closed the last six pages (Time Stop/Entropy
  PM/Extension, Defiling Touch literal, Balance/Block/Dig variable). Combined
  projection is `3178 ok / 472 no_annotation / 37 needs_manual / 13
  unsupported / 57 literal / 12 variable`; 75-page pagegen is `75/75`, and the
  120-slot cohort has no unresolved slot.
- Next: F5 notes migration, then F6 final base + DLC QA, pagegen, `trap`
  parity, and closeout. Publication remains blocked on `Template:Trap`.
- Artifacts: the 2026-12-12 host restart wiped `/tmp/opencode`. The current
  durable corpus is `backend/talent_scaling/.artifacts/ts5-post-f2b2/`
  (`base-full`, `combined-full`, `overlay`, `base-export`, `combined-export`).
  Both full runs had 0 failures; combined `phase1.jsonl` hash
  `79a92e66e60c819a3ecc8ef0a47ad55b5fa8ea9f0acbe268cd8bd3266da2b11e`.

The 120-slot, 75-page cohort is fully resolved: no `no_annotation`,
`needs_manual`, or `unsupported` slot remains on a cohort page. The broader
`343`-page gap outside the cohort is a separate decision and still contains
sampled slots.

## Scope

In scope:

- the 75 mapped pages and all their slots;
- exact formula recovery, literal emission, existing-template carriers, and
  precise sampled reasons;
- hard-tail decisions for stubbed randomness and argument-aggregation cases;
- notes migration and final QA/page parity.

Out of scope:

- the `343` mapped pages outside the 75-page cohort that still fail pagegen;
- new engine extraction unless a specific card proves it is required;
- new wiki templates beyond the already approved `Template:Trap`;
- publication, live wiki edits, and pushing generated artifacts.

## Non-negotiables

- Engine output is the source of truth. Static analysis and LLM output are
  supporting evidence only.
- Exact formulas only. Do not fit, round, or infer a formula from sampled
  values. A precise sampled reason is better than a guessed formula.
- A page assembly must fail closed; a slot may not silently disappear.
- Every target slot ends with a final route: `ok`, `literal`, precise sampled
  reason, or a signed presentation exception.
- Behaviour notes are preserved outside generated `desc=`, never deleted.
- No wiki edits, no publication, no push, and no generated artifacts in git.

## Workstreams

### F1 - A4-SR-COMP source review

Read-only source review of the 20 non-CONDITIONAL `†` rows in
[`phase5-triage.md`](phase5-triage.md). Replace each provisional route with an
exact formula, `path:line`, carrier, and confidence note.

Expected split:

| Group | Slots | Targets | Expected route |
| --- | ---: | --- | --- |
| Composite | 7 | `T_ASSEMBLE:0`, `T_GESTURE_OF_MALICE:0`, `T_GOLEM_DESTRUCT:1`, `T_MOLTEN_METAL:0/1`, `T_SLOW_MOTION:0`, `T_WORM_THAT_WALKS:0` | literal or existing template |
| Accessor | 3 | `T_GOLEM_ARMOUR:1/2/3` | literal with mastery atom |
| Static proof | 4 | `T_GOLEM_DESTRUCT:0`, `T_PSYCHOMETRY:1`, `T_PUSH_KICK:0`, `T_TIME_STOP:1` | literal |
| Dynamic/equipment | 5 | `T_LIFE_SUPPORT:0/1`, `T_PSYCHOMETRY:2`, `T_SHOCKWAVE_BOMB:0`, `T_THROW_BOMB:0` | precise sampled reason, policy pending |
| Instability | 1 | `T_OGRE_WRATH:0` | existing `css` carrier |

Deliverable: one reviewed row per slot, no remaining `†` in this subset, and a
concrete split for A4-COMP. No code.

### F2 - A4-COMP emission

At the F1 baseline the export has `27` composite `no_annotation` slots and `10`
accessor `no_annotation` slots. F1 directly covers `10` of them (`7` composite,
`3` accessor); the other `17` keep their existing source-read routes. Emit in
disjoint sub-batches:

1. **F2a - F1 literals and carriers.** The `7` new plain literals
   (`T_GESTURE_OF_MALICE:0`, `T_GOLEM_ARMOUR:1/2/3`, `T_GOLEM_DESTRUCT:1`,
   `T_MOLTEN_METAL:0`, `T_SLOW_MOTION:0`) and the `3` existing-carrier slots
   (`T_ASSEMBLE:0`, `T_OGRE_WRATH:0`, `T_WORM_THAT_WALKS:0`). Split the carrier
   card if `xexpr`/manual-fragment verification needs a second shared file.
   `T_GOLEM_DESTRUCT:0`, `T_PSYCHOMETRY:1`, and `T_TIME_STOP:1` are already
   literal and need no code.
2. **F2b - remaining composite source-read.** The `20` composite slots outside
   F1 that still have a source-read route: Dirge of Famine, Emergency Steam
   Purge `1/2`, Feed Strengths, Reality Smearing, Ruined Earth `0/1/2`,
   Sanctuary, See the Threads, Self Sacrifice `1`, Shadow Warriors `0/1/3`,
   Static History, Twist Fate, Unified Body `0/1`, Weapon of Light `0/1`.
   F2b-review resolved all `20` as exact: `17` source-read routes plus `3`
   symbolic PM/Extension fragments. Emission split: `6` plain literals, `4`
   `cl`/`ctl` carriers, `5` `cts`/`ctstmd` carriers, `2` nested `ctstd`, and
   `3` PM/Extension fragments. Do not treat the A1 route text as a verified
   formula.
3. **F2c - remaining accessors.** The `7` accessor slots outside F1:
   Antimagic Shield, Feed, Mana Clash `0/1/2`, Resolve, and Unarmed Mastery
   `1`. Unarmed Mastery `1` is approved as `0.5 * Character Level`; Feed is a
   square-root literal. Antimagic Shield is the exact base formula
   `floor(max(ctmd(20,85), ctpd(20,85)))` plus a preserved note for the
   `T_TRICKY_DEFENSES` multiplier (user decision 2026-12-13). Mana Clash
   `0/1/2` and Resolve are template carriers. Emission split: `5` template
   carriers plus `2` literals.
4. **F2d - variable text.** The `7` F1 sampled slots
   (`T_LIFE_SUPPORT:0/1`, `T_MOLTEN_METAL:1`, `T_PSYCHOMETRY:2`,
   `T_PUSH_KICK:0`, `T_SHOCKWAVE_BOMB:0`, `T_THROW_BOMB:0`) use the approved
   variable-text-plus-note representation, not a numeric formula. Merged at
   `92337cf`: the channel adds `status: "variable"`, descriptive plain text,
   and a preserved note; pagegen accepts it and export marks its placeholder.

Every card reports the affected pages and whether pagegen now assembles them.
Regression check: non-target slots and the existing `ok`/literal buckets do not
move.

### F3 - Hard tail

Three target pages cannot be closed by ordinary formula recovery:

- `T_ANOMALY_DISPLACEMENT_SHIELD:0` and `T_ANOMALY_FLAWED_DESIGN:1` use stubbed
  randomness and still contain `<x>`. User decision 2026-12-10: use the
  variable-text-plus-note representation (the inner `combatScale` x is
  deterministic; the displayed `rng.avg` value is not). No numeric formula.
- `T_SHALOREN_SPEED:0` is `unsupported` because call arguments differ between
  discovery contexts. User decision 2026-12-10: it is not genuinely random;
  emit the exact literal
  `100 * combatStatScale(max(Dexterity, Magic), 0.1, 0.476)` (source
  `misc/races.lua:173`, `Combat.lua:1574-1589`).

F3 must not invent a distribution or bake a discovery-context value. Merged at
`fa4cc8a`.

### F4 - Last six pages

The 75-page cohort still had six pages after F3, one slot each. Merged at
`9af0e1b` (citation fix `6a4a50a`):

- `T_TIME_STOP:0` and `T_ENTROPY:0` use the approved PM/Extension fragments
  `max(1, ceil(floor(floor(inner) * PM) * Extension))` with `ctl|4|1|3` and
  `cts|1|7`.
- `T_DEFILING_TOUCH:1` uses the exact literal
  `(1 - combatTalentLimit(max(1, Talent Level - 4), 0, 0.95, 0.55)) * 100`
  (`cursed-aura.lua:42-43,274`).
- `T_BALANCE:2`, `T_BLOCK:0`, and `T_DIG_OBJECT:0` use the variable channel.

The earlier F4 label for Unarmed Mastery is obsolete: that literal was folded
into F2c-2 (`9450a23`).

### F5 - Notes migration (A5b)

Move behaviour notes out of wiki `desc=` into a separate preserved field or
section. Generated `desc=` must contain scaling text only. No note may be lost
or duplicated. This is required before final human review.

Merged at `dddcc47` (base `2f0a58f`, passthrough `337b130`, parser fix
`dddcc47`): `assemble_page`/`page_json` return a deduplicated `notes` list from
the used slots and an `existing_notes` string preserved verbatim; `desc` is
byte-identical to the parent. No prose diffing.

### F6 - QA, parity, and closeout (A7)

- Full base + DLC export on the final code.
- Pagegen over all 75 pages; report every remaining failure.
- Page-parity re-audit with `trap` added to the family set.
- Refresh `/tmp/wikidiff.diff`.
- Tests and deterministic byte checks.
- Closeout report and review packet.

Complete 2026-12-14; report [`phase5-report.md`](phase5-report.md). Base and
combined extractions both had 0 failures and their `phase1.jsonl` hashes match
the prior corpus. Pagegen is `75/75`. The parity re-audit (with `trap`) gives
1,231 comparable pages, 656 zero-mismatch, 575 mismatch, 1,098 instances;
`trap` contributes 14, all template-choice. Publication remains blocked on
`Template:Trap`.

## Order and dependencies

| Step | Card | Depends | Write set | Exit |
| --- | --- | --- | --- | --- |
| 1 | F1 A4-SR-COMP | A5d | triage doc only | 20 rows reviewed |
| 2 | F2a F1 literals | F1 | `wiki.py`, tests | 7 literal moves |
| 3 | F2a-carriers F1 carriers | F2a | `wiki.py`, `xexpr.py` if needed, tests | 3 carrier moves |
| 4 | F2b composite source-read | F2a | `wiki.py`, tests | 20 routes |
| 5 | F2c accessors | F2b | `wiki.py`, tests | 7 routes |
| 6 | F2d variable text | F2a | `pagegen.py`, `export.py`, `wiki.py`, tests | 7 variable slots |
| 7 | F3 hard tail | F2 | `wiki.py`, `pagegen.py` if needed, tests | 3 pages decided |
| 8 | F5 notes | A5a/A5d | `pagegen.py`, tests | notes separated |
| 9 | F6 A7 closeout | F2-F5 | docs, scratch | 75/75 or signed exceptions |

F1 is read-only and can run before F2. F2b/F2c touch the same `wiki.py`, so
serialize them. F2d is the only sub-batch that needs `export.py`/`pagegen.py`.
F5 can run in parallel with F3 after F2d if the write sets stay disjoint. F6
starts only after the target pages stop changing.

## Exit criteria

The formula work is ready for final human review only when:

- all 75 target pages assemble, or every non-assembling slot has an explicit
  signed exception in the review packet;
- no target `desc=` contains `<x>` or a silent sampled placeholder;
- every target slot has a final route and source citation;
- bucket counts reconcile and non-target slots are unchanged in each card;
- notes are separated from `desc=` with no loss or duplication;
- the full base + DLC export has zero failures and deterministic hashes;
- page parity is re-audited with `trap` support;
- `Template:Trap` has landed on the wiki before any trap fragment is published;
- tests pass and no generated artifact is in git.

## Decisions and open questions

1. **State/equipment-dependent slots — resolved 2026-12-10.** Use variable text
   plus a preserved note, with no guessed numeric formula. Pagegen accepts only
   an explicit variable record; an unrecorded sampled slot still fails closed.
2. **Golem labels — resolved 2026-12-10.** `Golem Level` for
   `T_GOLEM_DESTRUCT:1`; `Combat Training Mastery` for `T_GOLEM_ARMOUR:1/2/3`.
3. **Character Level label — resolved 2026-12-10.** Use the plain
   `Character Level` label in literals; no new template or atom contract.
4. **Extension-state rows — resolved 2026-12-10.** Emit the exact expanded
   symbolic formula `ceil(floor(floor(value) * PM) * Extension)` for
   `T_SEE_THE_THREADS:0`, `T_STATIC_HISTORY:0`, `T_TWIST_FATE:0`, and the
   existing `T_TIME_STOP:0`/`T_ENTROPY:0` rows.
5. **Unarmed character-level atom — resolved 2026-12-10.** Emit
   `0.5 * Character Level` through the plain-literal channel.
6. **Antimagic note contract — resolved 2026-12-13.** Emit the exact base
   formula and keep the `T_TRICKY_DEFENSES` multiplier in a note outside
   `desc=`; the slot stays `ok`, not sampled and not variable text.
7. **Trap template timing — open.** The generated text is ready, but publication
   is blocked until `Template:Trap` exists.
8. **Cohort boundary — open.** This plan closes the 75 mapped pages only. The
   broader `343`-page gap is a separate decision.

## Measurement

Run after each merged card:

```sh
python3 -m unittest discover -s backend -p 'test_talent_scaling.py'
```

Project the current engine artifacts with the correct source root, then
measure the cohort:

```sh
python3 - <<'PY'
import json, sys
from pathlib import Path
sys.path.insert(0, "backend")
from talent_scaling import pagegen

export_dir = Path("backend/talent_scaling/.artifacts/ts5-post-f2b2/combined-export")
talents = json.loads((export_dir / "talents.json").read_text())
slots = json.loads((export_dir / "slots.json").read_text())
audit = json.loads(Path("/tmp/opencode/ts5-p0/audit.json").read_text())["full_pages"]
cohort = [
    row for row in audit.values()
    if row.get("page_dir")
    and row.get("comparable_slots") == 0
    and row.get("excluded_shape_slots") == 0
]
ok = 0
for row in cohort:
    try:
        pagegen.render_description(talents[row["talent_id"]], slots)
        ok += 1
    except pagegen.PageAssemblyError:
        pass
print(f"{ok}/{len(cohort)}")
PY
```

## Human review packet

When the exit criteria pass, hand over:

- the 75 generated `desc=` diffs;
- separated notes;
- slot table with formula, source, and final status;
- pagegen coverage and remaining exceptions;
- page-parity result and `/tmp/wikidiff.diff`;
- test result and engine-run summary.
