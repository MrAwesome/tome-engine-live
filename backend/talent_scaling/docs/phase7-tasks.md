# Phase 7 task board: easiest-first cohort v3

Status: complete, closed 2026-12-16 (`phase7-report.md`). Created
2026-12-15. Phase 6 is closed (`phase6-report.md`) at `564c909`.
Base: `talent-scaling-extraction` branch tip containing this board (on top of
`564c909`). Use the current branch tip for worktrees.

Playbook: [`orchestrator.md`](orchestrator.md). Plan:
[`phase7-plan.md`](phase7-plan.md). Triage:
[`phase7-triage.md`](phase7-triage.md). Cohort manifest:
[`../fixtures/cohort-v3.json`](../fixtures/cohort-v3.json).

This board is the talent-scaling subproject. Do not use the builder board or
dispatch `builder-*` children. Do not edit wiki pages, do not push, do not
commit generated artifacts, do not run the engine.

## Baseline and artifacts

Combined frozen extraction:
`backend/talent_scaling/.artifacts/ts5-f6/combined-full` (1,488 talents /
3,768 slots); overlay `.artifacts/ts5-f6/overlay`; exports in
`.artifacts/ts5-f6/combined-export`; base artifacts beside them.

Baseline buckets:

```text
ok 3206 | no_annotation 401 | needs_manual 34 | unsupported 12 | literal 97 | variable 18 = 3768
pagegen all talents: 1209/1488
cohort v3: 0/75 (75 blocking slots; 41 static / 5 exact literal / 16 carriers / 12 variable / 1 artifact)
```

No engine rerun is needed. Every projection below is:
`export.build_export(rows_from_combined_full, ids, source_root=ts5-f6/overlay)`
followed by pagegen over `fixtures/cohort-v3.json` and over all 1,488 talents.
The exact snippet is in `phase7-plan.md` under "Measurement path" (full
`build_export` takes roughly 6 minutes on this host).

## Decisions and rules

- **D1 — sibling talent-level labels.** `Talent Level of Metalstar` (Bloodstar)
  and `Talent Level of Trap Launcher` (Trap Priming) are plain-text x labels in
  source-reviewed carriers; Bloodstar keeps `max(..., 0.1)` for the
  `combatTalentScale` clamp.
- **D2 — `Defense` derived-stat label.** Use plain `Defense` for
  `combatDefense()` in Pace Yourself's `{{cs}}` and Trained Reactions' `{{cl}}`.
- **D3 — Slumber base literal + note.** `T_SLUMBER:2` emits base literal `20`
  plus a note for the `T_SANDMAN`-known reduction; extend literal review notes
  support; note stays outside `desc=`.
- **D4 — conditional-fragment artifact.** Exclude `T_STEALTH:0` from
  exported/declared slots with reason `conditional_fragment_artifact`; do not
  invent a value; preserve pagegen's general missing-placeholder failure.
- **Cooldown-base precedent.** `T_HOLD_THE_GROUND:1` = `12` and
  `T_INNER_POWER:2` = `10` follow phase-6 `T_CONTINGENCY:1`.
- **Exact-only.** Every new entry is exact-id and reason-guarded; foreign
  reasons and existing `ok` slots fail closed. No new wiki template. Reuse
  `Resilience`, `PM`, `Extension`, and `{{trap}}` contracts.
- **No prose diffing.** Notes stay in `notes`/`existing_notes`, never in
  `desc=`; variable rows use descriptive plain text per slot.

## Card P7-1 — static-proven literals (40 slots) — **done**

Depends: phase-7 docs committed.

Target: add the 40 source-proven constants to the literal/static review map.
Read: triage rows with class `STATIC_LITERAL` excluding `T_SLUMBER:2`;
`wiki.py` `SOURCE_PROVEN_STATIC`; phase-6 P6-1 precedent;
`test_talent_scaling.py` static tests.

Slots: `T_BLOOD_PACT:0`, `T_CACOPHONY:0`, `T_CORPSELIGHT:0`, `T_DIGEST:1`,
`T_DIRTY_FIGHTING:2`, `T_EVASION:2`, `T_FAN_OF_KNIVES:1`,
`T_FINAL_SUNBEAM:2`, `T_GELID_HOST:1`, `T_GORESPLOSION:0`,
`T_HOLD_THE_GROUND:1`, `T_HYMN_NOCTURNALIST:2`, `T_INFERNO:1`,
`T_INNER_POWER:2`, `T_LUCENT_WRATH:1`, `T_MINDWAVE:0`, `T_MIRROR_SELF:2`,
`T_OBLITERATING_SMASH:0`, `T_PANIC:0`, `T_PRECISE_STRIKES:0`, `T_RECLAIM:2`,
`T_REPROACH:1`, `T_ROSEBLOOM:0`, `T_SAND_BREATH:2`, `T_SCOUNDREL:2`,
`T_SELF_JUDGEMENT:2`, `T_SEVERED_THREADS:0`, `T_SMOKESCREEN:0`,
`T_SOLAR_ORB:2`, `T_STATIC_SHOT:0`, `T_TELEPORT:2`, `T_THOUGHT_FORMS:2`,
`T_TRANSCENDENT_TELEKINESIS:0`, `T_TWILIGHT_SURGE:2`, `T_WORMHOLE:0`,
`T_WORM_THAT_STABS:0`, `T_ACCELERATE:0`, `T_AGONY:0`, `T_BLACK_MONOLITH:1`,
`T_BLINDSIDE:0`.

Do: emit each exact literal text and source citation; keep guards exact-id and
`assumed_static`; preserve `5.0` display text for `T_HYMN_NOCTURNALIST:2`;
cooldown-base rows follow the documented precedent; no fragment or template
markup. Tests cover each row, fail-closed foreign reason, and existing rows
unchanged.

Write only: `backend/talent_scaling/wiki.py`,
`backend/test_talent_scaling.py`, and append the outcome to
`backend/talent_scaling/docs/phase7-triage.md` (optional).

Acceptance: tests pass; buckets `literal 97→137`, `no_annotation 401→361`
(other buckets unchanged); cohort pagegen `0/75→40/75`; all-talent pagegen
`1209→1249`; no tracked artifacts. Commit once:
`feat(talent-scaling): emit cohort v3 static literals`.

## Card P7-2 — exact plain literals (5 slots) — **done**

Depends: P7-1.

Target: emit the 5 exact closed formulas that do not need a template carrier.
Read: triage rows class `LITERAL`; `wiki.py` literal/conditional maps; tests.

Slots and required content:

- `T_FIERY_HANDS:2`, `T_SHOCK_HANDS:2` — `Talent Level / 3`; `%0.2f` display.
- `T_PSYSHOT:0` — `100 * sqrt(Talent Level / 5) / 1.5`; `%d` truncates.
- `T_SLIME_ROOTS:1` — `min(4, max(1, 4 - Talent Level / 2))`; `%d` truncates.
- `T_SPELLCRAFT:0` — `100 * min(0.3, max(0.05, Raw Talent Level / 15))`;
  `%d%%` truncates.

Write only: `wiki.py`, `test_talent_scaling.py` (+ optional triage outcome).

Acceptance: tests pass; `unsupported 12→11`, `no_annotation 361→357`,
`literal 137→142`; cohort `40→45`; all pagegen `1249→1254`. Commit:
`feat(talent-scaling): emit cohort v3 exact literals`.

## Card P7-3 — routine existing-template carriers (12 slots) — **done**

Depends: P7-2.

Target: add exact composite fragments around existing templates for the routine
carriers. Read: triage rows class `CARRIER` in this list; existing carrier maps
in `wiki.py` (`SOURCE_REVIEWED_CARRIERS`,
`SOURCE_REVIEWED_COMPOSITE_CARRIERS`, `SOURCE_REVIEWED_CTS_CARRIERS`,
`SOURCE_REVIEWED_PM_EXTENSION_CARRIERS`, `SOURCE_REVIEWED_COHORT_V2_CARRIERS`);
verify helper bodies named in triage. `wiki-templates.md` documents `Resilience`
and PM/Extension.

Slots: `T_BULLSEYE:2`, `T_CALL_OF_THE_CRYPT:1`, `T_DARK_TENDRILS:2`,
`T_DIRGE_ACOLYTE:0`, `T_FIRE_DRAKE:0`, `T_HYDRA:0`, `T_JELLY:0`, `T_STOP:2`,
`T_TAKE_A_BITE:0`, `T_TRAP_LAUNCHER:1`, `T_TURTLE:0`, `T_BIOFEEDBACK:3`.

Do: emit fragments with source citations and exact-id/reason guards; reuse the
exact `T_ASSEMBLE:0` shape for Call of the Crypt, `T_DIRGE_OF_FAMINE:0` shape for
Dirge Acolyte, and `T_DARK_TORRENT:1` fragment for Dark Tendrils; use the
documented `Resilience` symbol for Fire Drake/Hydra/Jelly/Turtle; emit Stop's
PM/Extension clamp; verify `ctl`/`cl`/`cs`/`css` parameter order and
`%d`/`%0.1f`/`%0.2f` display formats. Do not override `ok`/correlated slots.

Write only: `wiki.py`, `test_talent_scaling.py` (+ optional triage outcome).

Acceptance: tests pass; `ok 3206→3218`, `no_annotation 357→346`,
`needs_manual 34→33`; cohort `45→57`; all pagegen `1254→1266`. Commit:
`feat(talent-scaling): emit cohort v3 routine carriers`.

## Card P7-4 — special, decision, and base-plus-note rows (5 slots) — **done**

Depends: P7-3. D1–D3 are fixed in the plan; source-read cards verify the exact
routes.

Target: emit the four decision carriers and Slumber's base literal + note.
Read: triage rows for the 5 slots; `wiki.py` carrier/literal maps and notes
rendering; source helper bodies named in triage.

Slots and required routes:

- `T_BLOODSTAR:2` — D1: `2 * ceil({{cs|max(Talent Level of Metalstar, 0.1)|3|1|7|5}})`;
  `%d` display; verify Metalstar radius source and `0.1` clamp.
- `T_SKIRMISHER_PACE_YOURSELF:1` — D2:
  `{{cs|Defense * Talent Level|5|10|30|550}}`; `%0.1f` display; source
  `combatScale(combatDefense() * getTalentLevel(t), 5, 10, 30, 550)`.
- `T_TRAINED_REACTIONS:2` — D2:
  `100 * max(0.1, {{ctl|0.8|0.25|0.6}}) * {{cl|Defense|1|0.25|0|0.55|50}}`;
  `%d%%` truncates; verify `combatDefense(fake)` and `cl` branch.
- `T_TRAP_PRIMING:3` — D1:
  `min(100, {{trap|12|60|Cun}} * 10 + min(25, Talent Level of Trap Launcher))`;
  `%d%%` truncates; verify Trap Priming mastery endpoints and Trap Launcher
  `trapStealth`; reuse existing trap contract.
- `T_SLUMBER:2` — D3: exact base literal `20` + note for the `T_SANDMAN`-known
  reduction `20 - combatTalentLimit(T_SANDMAN, 12, 4, 10)`; keep note outside
  `desc=`; extend the literal review path to carry notes as needed.

Write only: `wiki.py`, `test_talent_scaling.py` (+ optional triage outcome).

Acceptance (recommended decisions): tests pass; `ok 3218→3222`,
`literal 142→143`, `no_annotation 346→342`, `needs_manual 33→32`; cohort
`57→62`; all pagegen `1266→1271`. If a review changes a route, report the
measured bucket delta and do not force these numbers. Commit:
`feat(talent-scaling): emit cohort v3 special carriers`.

## Card P7-5 — variable-text state rows (12 slots) — **done**

Depends: P7-4.

Target: emit the 12 state/equipment-dependent rows through the approved
variable channel. Read: triage rows class `VARIABLE`; phase-5/6
`SOURCE_REVIEWED_VARIABLE` and variable tests.

Slots: `T_BREATH_CONTROL:2`, `T_CAUSTIC_GOLEM:2`, `T_GESTURE_OF_POWER:2`,
`T_HASTE_OF_THE_DOOMED:0`, `T_ICE_ARMOUR:2`, `T_LEAVES_TIDE:2`,
`T_NATURE_S_EQUILIBRIUM:2`, `T_NULLMAIL:2`, `T_OSMOSIS_SHIELD:1`,
`T_POSSESS:1`, `T_POWER_IS_MONEY:2`, `T_SKULLCRACKER:0`.

Do: choose short descriptive plain text that reads in the surrounding sentence;
reject `{{`/`}}`, `<x>`, `#slot`; preserve note text and source refs outside
`desc=`. Suggested wording is in triage, not mandatory; notes must carry the
exact dependency and `path:line` (including golem state, psiblade multiplier,
shield duration/block, combo points, mind crit, fixedart attr, spellpower, gold,
and headgear). `T_SKULLCRACKER:0` is unsupported but state/equipment-dependent,
not a guessed number.

Write only: `wiki.py`, `test_talent_scaling.py` (+ optional triage outcome).

Acceptance: tests pass; `no_annotation 342→331`, `unsupported 11→10`,
`variable 18→30`; cohort `62→74`; all pagegen `1271→1283`; no note text enters
`desc=`. Commit: `feat(talent-scaling): emit cohort v3 variable rows`.

## Card P7-6 — conditional-fragment artifact exclusion (1 slot) — **done**

Depends: P7-5.

Target: fix `T_STEALTH:0` without guessing a value. Read: triage row
`ARTIFACT`; assumptions conditional-fragment entry; `export.py`
`ARTIFACT_SLOT_EXCLUSIONS`/`build_description`/`build_export`; `pagegen.py`
`_render`; tests.

Do: add `T_STEALTH:0` to `ARTIFACT_SLOT_EXCLUSIONS` with reason
`conditional_fragment_artifact`, precise detail, and source citation; exclude
the slot from exported/declared slots and `talents[tid]["slots"]`; do not weaken
pagegen's general missing-placeholder failure; verify `T_STEALTH` description
text is unchanged except no placeholder; keep raw extractor record private;
update triage/report as appropriate. Add tests for the exclusion and keep
missing-slot fail-closed coverage.

Write only: `backend/talent_scaling/export.py`,
`backend/talent_scaling/pagegen.py`, `backend/test_talent_scaling.py` (+
optional triage outcome).

Acceptance: tests pass; only `T_STEALTH:0` leaves exported/declared slots
(total `3768→3767`); `no_annotation 331→330`; cohort `74→75`; all pagegen
`1283→1284`; no other slot/status/description drift. Commit:
`fix(talent-scaling): exclude conditional fragment artifact slot`.

## Card P7-7 — cohort-v3 QA and closeout — **done**

Depends: P7-1 through P7-6 merged.

Target: final base/combined projection over the frozen `ts5-f6` rows, pagegen
reconciliation, tests, and closeout docs. Write only:
`backend/talent_scaling/docs/phase7-report.md`,
`backend/talent_scaling/docs/phase7-triage.md`,
`backend/talent_scaling/docs/phase7-plan.md`,
`backend/talent_scaling/docs/phase7-tasks.md`,
`backend/talent_scaling/docs/assumptions-and-open-questions.md`,
`backend/talent_scaling/docs/README.md`,
`backend/talent_scaling/docs/orchestrator.md` (current-board pointer/doc links).

Do: record measured bucket line, cohort pagegen `75/75`, all-talent pagegen
`1284/1488`, decisions actually taken (D1–D4), remaining 153 mapped failing
pages / 300 blocking slots and 51 unmapped failing talents, test counts, clean
checks, and hashes. Record non-obvious facts established by the cards in the
assumptions doc (sibling labels, Defense label, Slumber base+note,
conditional-fragment artifact). Do not edit wiki pages or push. Update README
links and the orchestrator current-board pointer to the phase-7 board.
Acceptance: final buckets reconcile over 3,767 slots; cohort `75/75`; all
pagegen `1284/1488`; tests pass; no tracked artifacts; pinned tree clean;
report written. Commit: `docs(talent-scaling): close phase 7 cohort v3`.

## Card outcomes (2026-12-16)

All cards complete and merged. Final combined projection over `ts5-f6`:
`3,222 ok / 330 no_annotation / 32 needs_manual / 10 unsupported / 143 literal /
30 variable` over `3,767` slots; cohort v3 pagegen `75/75`; all-talent pagegen
`1,284/1,488`; base `2,677` slots, `2,293 ok / 221 no_annotation / 31
needs_manual / 10 unsupported / 102 literal / 20 variable`, pagegen `899/1,040`.
D1–D4 were taken as recorded above (D4 excludes `T_STEALTH:0` with
`conditional_fragment_artifact`). Remaining: 153 mapped failing pages / 300
blocking slots and 51 unmapped failing talents. Card commits and fixes are
listed in [`phase7-report.md`](phase7-report.md).

## Handoff format (10 lines maximum)

```text
TASK: <card id>
COMMIT: <hash> <subject> (<n> files, worktree clean?)
BUCKETS: before -> after (ok / no_annotation / needs_manual / unsupported / literal / variable; total)
COHORT: <n>/75; all pagegen <n>/1488
TESTS: <run> run, <pass> pass, <skip> skip
SOURCES/DECISIONS: <new citations or D1–D4 outcome>
FOLLOW-UP: <next card or none>
```
