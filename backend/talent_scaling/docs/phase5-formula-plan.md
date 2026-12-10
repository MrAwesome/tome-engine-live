# Phase 5 formula work plan

Status: active, started 2026-12-10 after A5d (`3577dd8`) and the full base + DLC
rerun. This is the execution plan for the remaining formula/content work inside
phase 5, not a new phase and not a publication plan.

Board: [`phase5-tasks.md`](phase5-tasks.md). Slot inventory and source routes:
[`phase5-triage.md`](phase5-triage.md).

## Purpose

Close the remaining 40 target pages so every one of the 75 mapped pages has a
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
- Artifacts: `/tmp/opencode/ts5-a7-rerun/{base-full,combined-full,overlay}/`
  and the current projected export `/tmp/opencode/ts5-a5d/combined-export/`.

The remaining `50` sampled target slots break down as
`expression_unverified 21`, `conditional_value 15`, `equipment_state 7`,
`state_dependent 4`, `level_scaling 1`, `ambiguous_transform 1`, and
`character_level_atom_unavailable 1`.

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

Apply the reviewed routes to the 29-slot composite/accessor cluster and write
the fragments/literals/reasons. Split into smaller cards if the write set would
span more than one shared file.

Order inside F2:

1. existing-template carriers and static literals;
2. composite literals with source-read arithmetic;
3. accessor literals that need a named atom;
4. equipment/state rows that stay sampled with a precise reason;
5. regression check that non-target slots do not move.

Every card reports the affected pages and whether pagegen now assembles them.

### F3 - Hard tail

Three target pages cannot be closed by ordinary formula recovery:

- `T_ANOMALY_DISPLACEMENT_SHIELD:0` and `T_ANOMALY_FLAWED_DESIGN:1` use stubbed
  randomness and still contain `<x>`.
- `T_SHALOREN_SPEED:0` is `unsupported` because call arguments differ between
  discovery contexts.

This workstream must produce either an exact representation or a signed
presentation decision. It must not invent a formula.

### F4 - Unarmed literal decision

`T_UNARMED_MASTERY:1` is `0.5 * Character Level`, currently blocked on how to
present a character-level atom. Decide whether to:

- emit `0.5 * Character Level` as a plain literal;
- wait for a reusable atom representation;
- leave it sampled with a precise reason and a page-level exception.

### F5 - Notes migration (A5b)

Move behaviour notes out of wiki `desc=` into a separate preserved field or
section. Generated `desc=` must contain scaling text only. No note may be lost
or duplicated. This is required before final human review.

### F6 - QA, parity, and closeout (A7)

- Full base + DLC export on the final code.
- Pagegen over all 75 pages; report every remaining failure.
- Page-parity re-audit with `trap` added to the family set.
- Refresh `/tmp/wikidiff.diff`.
- Tests and deterministic byte checks.
- Closeout report and review packet.

## Order and dependencies

| Step | Card | Depends | Write set | Exit |
| --- | --- | --- | --- | --- |
| 1 | F1 A4-SR-COMP | A5d | triage doc only | 20 rows reviewed |
| 2 | F2a A4-COMP carriers | F1 | `wiki.py`, `expr.py`/`xexpr.py` as needed, tests | first pagegen gains |
| 3 | F2b A4-COMP literals | F1 | `wiki.py`, tests | remaining composite/accessor routes |
| 4 | F3 hard tail | F1/F2 | `wiki.py`, `pagegen.py` if needed, tests | 3 pages decided |
| 5 | F4 Unarmed | F2 | `wiki.py`, tests | one literal or exception |
| 6 | F5 notes | A5a/A5d | `pagegen.py`, tests | notes separated |
| 7 | F6 A7 closeout | F2-F5 | docs, scratch | 75/75 or signed exceptions |

F1 is read-only and can run before F2. F5 can run in parallel with F2/F3 after
F1 has fixed the remaining slot identities. F6 starts only after the target
pages stop changing.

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

## Open decisions

1. **State/equipment-dependent slots.** Some values cannot be exact without a
   character inventory or runtime state. Choose one policy before F2c:
   - exact formula only; leave those pages blocked;
   - represent the value as variable text with a note, no numeric formula;
   - exclude the page from the deterministic cohort with a signed reason.
   Recommendation: variable text plus a note, reviewed per page.
2. **Unarmed character-level atom.** Plain literal versus waiting for a reusable
   atom. Recommendation: plain literal if the display text reads naturally.
3. **Trap template timing.** The generated text is ready, but publication is
   blocked until `Template:Trap` exists.
4. **Cohort boundary.** This plan closes the 75 mapped pages only. The broader
   `343`-page gap is a separate decision.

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

export_dir = Path("/tmp/opencode/ts5-a5d/combined-export")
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
