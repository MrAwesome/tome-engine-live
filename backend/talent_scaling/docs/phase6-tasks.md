# Phase 6 task board: easiest-first cohort v2

Status: complete, closed 2026-12-15 (`phase6-report.md`). Created 2026-12-15.
Phase 5 is closed (`phase5-report.md`).
Base: `talent-scaling-extraction` branch tip containing this board (on top of
`0eb6adc`). Use the current branch tip for worktrees.

Playbook: [`orchestrator.md`](orchestrator.md). Plan:
[`phase6-plan.md`](phase6-plan.md). Triage:
[`phase6-triage.md`](phase6-triage.md). Cohort manifest:
[`../fixtures/cohort-v2.json`](../fixtures/cohort-v2.json).

This board is the talent-scaling subproject. Do not use the builder board or
dispatch `builder-*` children. Do not edit wiki pages, do not push, do not
commit generated artifacts, do not run the engine.

## Baseline and artifacts

Combined frozen extraction:
`backend/talent_scaling/.artifacts/ts5-f6/combined-full` (1,488 talents /
3,769 slots); overlay `.artifacts/ts5-f6/overlay`; exports in
`.artifacts/ts5-f6/combined-export`; base artifacts beside them.

Baseline buckets:

```text
ok 3178 | no_annotation 472 | needs_manual 37 | unsupported 13 | literal 57 | variable 12 = 3769
pagegen all talents: 1134/1488
cohort v2: 0/75 (75 blocking slots; 29 static / 10 exact literal / 29 carriers / 6 variable / 1 artifact)
```

No engine rerun is needed. Every projection below is:
`export.build_export(rows_from_combined_full, ids, source_root=ts5-f6/overlay)`
followed by pagegen over `fixtures/cohort-v2.json` and over all 1,488 talents.
The exact snippet is in `phase6-plan.md` under "Measurement path".

## Decisions and gates

- **D1 — approved 2026-12-15.** `T_TAKE_DOWN:1` uses the `Unarmed Mastery`
  talent-level label with the exact formula in the triage row; P6-4 no longer
  waits on a decision gate.
- **D2 rule** — `T_DEVICE_MASTERY:1`: exact base formula + note for additive
  `disarm_bonus` (Antimagic Shield precedent).
- **D3 rule** — `T_SPINNING_BACKHAND:1`: exact plain literal (no nested
  template inside the `{{cs}}` x parameter); if ambiguous, escalate.
- **D4 rule** — `T_AETHER_AVATAR:0`: exclude the nested-format artifact from
  exported/declared slots; do not invent a literal or variable value.
- **Exact-only.** Every new entry is exact-id and reason-guarded; foreign
  reasons and existing `ok` slots fail closed. No new wiki template.
- **No prose diffing.** Notes stay in `notes`/`existing_notes`, never in
  `desc=`; variable rows use descriptive plain text per slot.

## Card P6-1 — static-proven literals (29 slots) — **done**

Depends: phase-6 docs committed.

Target: add the 29 source-proven constants to the literal/static review map.
Read: triage rows with class `STATIC_LITERAL`; `wiki.py`
`SOURCE_PROVEN_STATIC`; phase-5 A2 precedent; `test_talent_scaling.py` static
tests.

Slots: `T_ANARCHIC_WALK:0`, `T_ARROW_STITCHING:1`, `T_BACKLASH:0`,
`T_BLADE_FLURRY:1`, `T_CONTINGENCY:1`, `T_CONTROLLED_CHAOS:1`,
`T_DARK_REIGN:0`, `T_DAUNTING_PRESENCE:0`, `T_DEFILED_BLOOD:0`,
`T_DESTROY_MAGIC:0`, `T_DIRGE_OF_PESTILENCE:1`, `T_GHOUL:1`,
`T_GLACIAL_VAPOUR:1`, `T_HEALING_INVERSION:0`, `T_HOPE_WANES:0`,
`T_HURRICANE_THROW:1`, `T_ICE_CLAW:1`, `T_MIND_LINK:1`, `T_MIRROR_WALL:0`,
`T_RECKLESS_STRIKE:1`, `T_RETHREAD:1`, `T_ROCKET_POD:0`, `T_ROCKSWALLOW:0`,
`T_ROCKWALK:0`, `T_STARSCAPE:0`, `T_TEMPEST_OF_METAL:0`,
`T_VILE_TRANSPLANT:1`, `T_WING_BUFFET:0`, `T_ATROPHY:1`.

Write only: `backend/talent_scaling/wiki.py`,
`backend/test_talent_scaling.py`, and append the outcome to
`backend/talent_scaling/docs/phase6-triage.md` (optional).

Do: emit each exact literal text and source citation; keep guards exact-id and
`assumed_static`; no fragment or template markup. Tests cover each row,
fail-closed foreign reason, and existing rows unchanged.

Acceptance: tests pass; buckets `no_annotation 472→443`, `literal 57→86`
(other buckets unchanged); cohort pagegen `0/75→29/75`; all-talent pagegen
`1134→1163`; no tracked artifacts. Commit once:
`feat(talent-scaling): emit cohort v2 static literals`.

## Card P6-2 — exact plain literals (10 slots) — **done**

Depends: P6-1.

Target: emit the 10 exact closed formulas that do not need a template carrier.
Read: triage rows class `LITERAL`; `wiki.py` literal/conditional maps; tests.

Slots and required content:

- `T_BOW_MASTERY:0`, `T_SKIRMISHER_SLING_SUPREMACY:0`,
  `T_STEAMGUN_MASTERY:0`, `T_AUTOLOADER:2` —
  `100 * sqrt(Talent Level / 5) / 1.5`.
- `T_CLOAK_GESTURE:0` — `floor(Talent Level / 2) * 2 + 3`.
- `T_DYNAMIC_RECHARGE:1` — piecewise `Talent Level <= 6 ? 1 : 2`.
- `T_ELDRITCH_BLOW:0` — exact helper formula from triage; source-read and
  verify the `combatTalentWeaponDamage`/`combatTalentSpellDamage` spelling
  before emitting; fail closed if unresolved.
- `T_PULSE_DETONATOR:1` — `floor(Talent Level / 2) * 2 + 1`.
- `T_SHARED_INSANITY:1` — `floor(Raw Talent Level / 2)`.
- `T_THALOREN_WRATH:0` — `6 + 0.6 * max(Willpower, Constitution)`.

Write only: `wiki.py`, `test_talent_scaling.py` (+ optional triage outcome).

Acceptance: tests pass; `unsupported 13→12`, `no_annotation 443→434`,
`literal 86→96`; cohort `29→39`; all pagegen `1163→1173`. Commit:
`feat(talent-scaling): emit cohort v2 exact literals`.

## Card P6-3 — routine existing-template carriers (15 slots) — **done**

Depends: P6-2.

Target: add exact composite fragments around existing templates for the
routine rows. Read: triage rows class `CARRIER` in this list; existing carrier
maps in `wiki.py` (`SOURCE_REVIEWED_COMPOSITE_CARRIERS`,
`SOURCE_REVIEWED_CTS_CARRIERS`, `SOURCE_REVIEWED_NESTED_CARRIERS`,
`SOURCE_REVIEWED_F2C_CARRIERS`); verify helper bodies named in triage.

Slots: `T_ARCANE_CUNNING:1`, `T_ARCANE_POWER:1`, `T_AUGMENT_DESPAIR:1`,
`T_DARK_TORRENT:1`, `T_FATEBREAKER:1`, `T_FROM_BELOW_IT_DEVOURS:0`,
`T_INFECTIOUS_MIASMA:0`, `T_MECHARACHNID:0`, `T_RAZE:0`,
`T_SHADOW_CUNNING:1`, `T_SHADOW_FEED:0`, `T_SMOKE_BOMB:1`,
`T_SOLAR_WIND:1`, `T_AMPLIFICATION:2`, `T_AEGIS:2`.

Do: emit fragments with source citations and exact-id/reason guards; verify
`ctstmd` for Mecharachnid and `getSlowFromSpeed` for Solar Wind; preserve
`%d`/`%0.2f` truncation convention; note Arcane Power sustained snapshot.
Do not override `ok`/correlated slots.

Write only: `wiki.py`, `test_talent_scaling.py` (+ optional triage outcome).

Acceptance: tests pass; `ok 3178→3193`, `no_annotation 434→420`,
`needs_manual 37→36`; cohort `39→54`; all pagegen `1173→1188`. Commit:
`feat(talent-scaling): emit cohort v2 routine carriers`.

## Card P6-4 — special, PM, trap, and decision carriers (14 slots) — **done**

Depends: P6-3. D1–D3 decisions are fixed (D1 approved 2026-12-15).

Target: emit the special rows, including the PM/Extension rows, trap-template
extension, and D1–D3 decisions. Read: triage rows for the 14 slots; existing
`SOURCE_REVIEWED_PM_EXTENSION_CARRIERS`, `TRAP_SLOTS`/`TRAP_DURATION_SLOTS`,
and conditional/static maps.

Slots: `T_BERSERKER:1`, `T_BERSERKER_RAGE:1`, `T_CELERITY:1`,
`T_CRUSHING_HOLD:1`, `T_DEVICE_MASTERY:1`, `T_DISARMING_TRAP:0`,
`T_GRAVITIC_TRAP:0`, `T_MIND_INJECTION:1`, `T_SPINNING_BACKHAND:1`,
`T_TAKE_DOWN:1`, `T_TIME_DILATION:1`, `T_TIME_SKIP:1`,
`T_TURN_BACK_THE_CLOCK:1`, `T_WEAPON_FOLDING:0`.

Required routes:

- PM/Extension: Celerity, Time Dilation, Time Skip; PM label: Turn Back the
  Clock; PM + `cts`: Weapon Folding.
- Trap: Disarming Trap `10 + {{trap|25|100|Cun}} * 30`; Gravitic Trap
  `10 + {{trap|25|100|Mag}} * 10`.
- D1 `T_TAKE_DOWN:1`: exact carrier with the approved `Unarmed Mastery` atom.
- D2 `T_DEVICE_MASTERY:1`: exact base formula + `disarm_bonus` note.
- D3 `T_SPINNING_BACKHAND:1`: plain literal exact formula, no nested template.
- `T_CRUSHING_HOLD:1`: piecewise Talent Level >= 5 condition; verify exact
  display formula.
- `T_MIND_INJECTION:1`: verify `ctl` helper formula before emitting.
- Berserker pair: `{{cs|0.07 * Str * Talent Level|5|0|40|35}}`.

Write only: `wiki.py`, `test_talent_scaling.py` (+ optional triage outcome).

Acceptance (recommended decisions): tests pass; `ok 3193→3206`,
`literal 96→97`, `no_annotation 420→408`, `needs_manual 36→34`; cohort
`54→68`; all pagegen `1188→1202`. D1 is approved; if a D2/D3 review changes an
emission route, report the measured bucket delta and do not force these
numbers. Commit:
`feat(talent-scaling): emit cohort v2 special carriers`.

## Card P6-5 — variable-text state rows (6 slots) — **done**

Depends: P6-4.

Target: emit the six state/equipment-dependent rows through the approved
variable channel. Read: triage rows class `VARIABLE`; phase-5
`SOURCE_REVIEWED_VARIABLE` and variable tests.

Slots: `T_BARRIER:0`, `T_BONE_ARMOUR:1` (`getShieldDuration` = base +
`shield_dur`), `T_FORCEFIELD:1` (active `forcefield_timer`/`max_psi` drain),
`T_FURNACE_VENT:1` (active Molten Point stacks), `T_SHED_SKIN:0`
(`getShieldDuration(7)`), `T_AGILE_GUNNER:2` (active sustain + visible foes).

Do: choose short descriptive plain text that reads in the surrounding
sentence; reject `{{`/`}}`, `<x>`, `#slot`; preserve note text and source refs
outside `desc=`. Suggested wording is in triage, not mandatory; notes must
carry the exact dependency and `path:line`.

Write only: `wiki.py`, `test_talent_scaling.py` (+ optional triage outcome).

Acceptance: tests pass; `no_annotation 408→402`, `variable 12→18`; cohort
`68→74`; all pagegen `1202→1208`; no note text enters `desc=`. Commit:
`feat(talent-scaling): emit cohort v2 variable rows`.

## Card P6-6 — nested-format artifact exclusion (1 slot) — **done**

Depends: P6-5.

Target: fix `T_AETHER_AVATAR:0` without guessing a value. Read: triage row
`ARTIFACT`; phase1 raw format events for `T_AETHER_AVATAR` (inner ordinal 1
`At level %d: %s` nested inside outer ordinal 2 `Infuse ... %s`); `export.py`
`build_description`/`_resolved_placeholders`/`build_export`; `pagegen.py`
`_render`.

Do: exclude the nested-format artifact from exported slot records and declared
`talents[tid]["slots"]` (or equivalent non-blocking explicit artifact record
approved in the card prompt); keep a precise recorded reason; do not weaken
pagegen's general missing-placeholder failure; verify `T_AETHER_AVATAR`'s
description text is unchanged except no placeholder. The raw extractor record
stays private; update triage/report.

Write only: `backend/talent_scaling/export.py`,
`backend/talent_scaling/pagegen.py`, `backend/test_talent_scaling.py` (+ optional
triage outcome).

Acceptance: tests pass, including a new nested-format test and a missing-slot
fail-closed test; only `T_AETHER_AVATAR:0` leaves the exported/declared slots
(total `3769→3768`); buckets `no_annotation 402→401`; cohort `74→75`; all
pagegen `1208→1209`; no other slot/status/description drift. Commit:
`fix(talent-scaling): exclude nested format artifact slot`.

## Card P6-7 — cohort-v2 QA and closeout — **done**

Depends: P6-1 through P6-6 merged.

Target: final base/combined projection over the frozen `ts5-f6` rows, pagegen
reconciliation, tests, and closeout docs. Write only:
`backend/talent_scaling/docs/phase6-report.md`,
`backend/talent_scaling/docs/phase6-triage.md`,
`backend/talent_scaling/docs/phase6-plan.md`,
`backend/talent_scaling/docs/phase6-tasks.md`,
`backend/talent_scaling/docs/README.md`,
`backend/talent_scaling/docs/orchestrator.md` (current-board pointer only).

Do: record measured bucket line, cohort pagegen `75/75`, all-talent pagegen
`1209/1488`, decisions actually taken (D1–D4), remaining 228 mapped failing
pages / 375 blocking slots and 51 unmapped failing talents, test counts, clean
checks, and hashes. Do not edit wiki pages or push. Update README links and the
orchestrator current-board pointer to the phase-6 board.

Acceptance: final buckets reconcile over 3,768 slots; cohort `75/75`; all
pagegen `1209/1488`; tests pass; no tracked artifacts; pinned tree clean; report
written. Commit:
`docs(talent-scaling): close phase 6 cohort v2`.

## Card outcomes (2026-12-15)

All cards complete and merged. Final combined projection over `ts5-f6`:
`3,206 ok / 401 no_annotation / 34 needs_manual / 12 unsupported / 97 literal /
18 variable` over `3,768` slots; cohort v2 pagegen `75/75`; all-talent pagegen
`1,209/1,488`; base `2,678` slots and `845/1,040` pagegen. D1–D4 were taken as
recorded above (D4 excludes `T_AETHER_AVATAR:0` with
`nested_format_artifact`). Remaining: 228 mapped failing pages / 375 blocking
slots and 51 unmapped failing talents. Card commits and fixes are listed in
[`phase6-report.md`](phase6-report.md).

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
