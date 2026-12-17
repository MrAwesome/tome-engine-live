# Phase 8 task board: easiest-first cohort v4

Status: complete, closed 2026-12-17. Phase 7 is closed at `4eddebc`
([`phase7-report.md`](phase7-report.md)). Base: `talent-scaling-extraction`
branch tip containing this board (on top of `4eddebc`). Commit these phase-8
docs on the branch tip before creating card worktrees; use the current branch
tip for every worktree.

Playbook: [`orchestrator.md`](orchestrator.md). Plan:
[`phase8-plan.md`](phase8-plan.md). Triage:
[`phase8-triage.md`](phase8-triage.md). Cohort manifest:
[`../fixtures/cohort-v4.json`](../fixtures/cohort-v4.json).

This board is the talent-scaling subproject. Do not use the builder board or
dispatch `builder-*` children. Do not edit wiki pages, do not push, do not
commit generated artifacts, do not run the engine. Every card edits
`backend/test_talent_scaling.py`, so all cards are serial in the order below.

## Baseline and artifacts

Combined frozen extraction:
`backend/talent_scaling/.artifacts/ts5-f6/combined-full` (1,488 talents /
3,767 slots); overlay `.artifacts/ts5-f6/overlay`; exports in
`.artifacts/ts5-f6/combined-export`; base artifacts beside them.

Baseline buckets:

```text
ok 3222 | no_annotation 330 | needs_manual 32 | unsupported 10 | literal 143 | variable 30 = 3767
base: 2677 slots = 2293 ok / 221 no_annotation / 31 needs_manual / 10 unsupported / 102 literal / 20 variable; pagegen 899/1040
pagegen all talents: 1284/1488
cohort v4: 0/75 (324 slots: 239 resolved + 85 blocking; 65 one-blocker + 10 two-blocker pages)
```

Cohort-v4 blockers: 61 `assumed_static`, 14 `expression_unverified`, 3
`ambiguous_composition`, 2 `ambiguous_call`, 1 `transform_unsupported`, 2
`needs_manual/no_source_candidate`, 1 `needs_manual/unverified_x`, 1
unsupported observation `getTalentRadius` (85 total).

No engine rerun is needed. Every projection below is
`export.build_export(rows_from_combined_full, ids, source_root=ts5-f6/overlay)`
followed by pagegen over `fixtures/cohort-v4.json` and over all 1,488 talents.
The exact snippet is in `phase8-plan.md` under "Measurement path" (full
`build_export` takes roughly 5–6 minutes on this host).

## Decisions and rules

- **D1 — nested-format artifact.** Exclude `T_DREAM_HAMMER:0` from
  exported/declared slots with reason `nested_format_artifact`; it is the inner
  `descCombat` stat line, not a top-level span.
- **D2 — runtime-state artifact.** Exclude `T_EXOSKELETON:0` with reason
  `runtime_state_artifact`; it is live `exoskeleton_absorb`, not a scaling
  formula.
- **D3 — Gesture of Guarding variable text.** Use descriptive variable text +
  note; do not add `Best Free Hand Melee Damage` atom.
- **D4 — Psychic Lobotomy plain literal.** Emit exact helper notation; do not
  nest `{{ctmd}}` inside `{{cl}}` x.
- **D5 — base literal + note extension.** Sleep and Fragmentation Shot emit
  base literal `20` plus notes outside `desc=`, following `T_SLUMBER:2`.
- **D6 — Deploy Turret exact floor.** Emit `5 + floor({{ctstmd|5|50}})` from
  source; cached page omission is not followed.
- **D7 — Polarization latent attrs static zero.** No shipped setter exists;
  `T_POLARIZATION:0/1` emit static `0` from `(attr or 0)`.
- **Existing symbols/contracts.** Reuse `Character Level`, `Raw Talent Level`,
  `Max Life`, `Willpower`, `Cunning`, `Resilience`, the existing `Gloom` xexpr
  atom, and existing template parameter order; no new wiki template.
  `T_TIDAL_WAVE:0` needs an exact-id reviewed-correlated observation carrier
  guard; `T_GLOOM:2` extends only `GLOOM_X_SLOTS`; `T_EXPLOSION_EXPERT:2` uses
  documented `{{cts|2|6|raw}}`; `T_DARK_VISION:2` reuses the exact
  `T_DARK_TORRENT:1` / `T_DARK_TENDRILS:2` fragment.
- **Exact-only / no prose diffing.** Every new entry is exact-id and
  reason-guarded; foreign reasons and existing `ok`/reviewed slots fail closed.
  Notes stay in `notes`/`existing_notes`, never in `desc=`. No new wiki
  template, no publication, no engine run.

## Card P8-1 — static-proven literals (50 slots) — **done**

Depends: phase-8 docs committed.

Target: add the 50 source-proven constants to the static review map. Read:
triage rows for `P8-1`; `wiki.py` `SOURCE_PROVEN_STATIC`; phase-6/7 static
precedent; tests. Include D7 proof for `T_POLARIZATION:0/1`.

Slots: `T_BLOOD_BOIL:0`, `T_CAUSTIC_MIRE:0`, `T_CHARGED_SHIELD:0`, `T_CORONA:1`,
`T_CRUSADE:3`, `T_DARK_WHISPERS:0`, `T_DIG:1`, `T_DUCK_AND_DODGE:1`, `T_FLARE:1`,
`T_GRAVITY_WELL:0`, `T_KINETIC_SHIELD:0`, `T_LIGHTNING_WEB:0`,
`T_MATERIALIZE_BARRIER:0`, `T_MIND_BLAST:0`, `T_NEBULA_SPEAR:1`,
`T_PSIONIC_DISRUPTION:1`, `T_REABSORB:2`, `T_REACTIVE_ARMOR:2`,
`T_REALITY_FRACTURE:3`, `T_RETCH:0`, `T_SAVAGE_HUNTER:1`, `T_SLAM:1`,
`T_SLASH:3`, `T_TERMINUS:1`, `T_THERMAL_SHIELD:0`,
`T_TRANSCENDENT_ELECTROKINESIS:0`, `T_TRANSCENDENT_PYROKINESIS:0`, `T_TYRANT:2`,
`T_WARDEN_S_FOCUS:0`, `T_WAR_HOUND:3`, `T_BONEYARD:0`, `T_CELESTIAL_SURGE:0`,
`T_CORPSE_EXPLOSION:2`, `T_FIERY_TORMENT:1`, `T_SPATIAL_TETHER:1`,
`T_TENDRILS_ERUPTION:3`, `T_HALO_OF_RUIN:0`, `T_HEAVY_WEAPONS:0`,
`T_DARK_VISION:0`, `T_DECAYING_GROUNDS:0`, `T_EXPLOSION_EXPERT:1`, `T_GLOOM:1`,
`T_HIDEOUS_VISIONS:0`, `T_HIDEOUS_VISIONS:1`, `T_MASS_HYSTERIA:0`,
`T_MASS_HYSTERIA:1`, `T_MASTER_MARKSMAN:2`, `T_POLARIZATION:0`,
`T_POLARIZATION:1`, `T_QUANTUM_TUNNELLING:0`.

Do: emit each exact literal text and source citation; keep guards exact-id and
`assumed_static`; preserve existing rows; no base+note rows in this card. Tests
cover each row, fail-closed foreign reason/existing `ok`, and unchanged rows.

Write only: `backend/talent_scaling/wiki.py`,
`backend/test_talent_scaling.py`, and optionally append the outcome to
`backend/talent_scaling/docs/phase8-triage.md`.

Acceptance: tests pass; buckets `literal 143→193`, `no_annotation 330→280`,
others unchanged; cohort pagegen `0/75→41/75`; all-talent pagegen
`1284→1325/1488`; no tracked artifacts. Commit once:
`feat(talent-scaling): emit cohort v4 static literals`.

## Card P8-2 — exact plain literals (6 slots) — **done**

Depends: P8-1.

Target: emit the 6 exact closed formulas that need no template carrier. Read:
triage rows for `P8-2`; `wiki.py` literal maps and review guards; tests.

Slots and required content:

- `T_FEARSCAPE_SHIFT:3` — `min(10, floor(7.5 + Raw Talent Level / 2))`; `%d`.
- `T_ICE_WALL:0` — `3 + floor(Talent Level / 2) * 2`; `%d`.
- `T_HATEFUL_WHISPER:4` — `min(40, 15 * sqrt(Talent Level))`; `%d%%`.
- `T_LIVING_LIGHTNING:3` — `Max Life * 0.2`; `%d`; fail closed if `max_life`
  missing from discovery contexts.
- `T_METATEMPORAL_SPINNER:4` — `100 * sqrt(Talent Level / 5) / 1.5`; `%d%%`.
- `T_MASTER_MARKSMAN:0` — `100 * sqrt(Talent Level / 5) / 1.5`; `%d%%`.

Do: emit exact plain literal text/source citations with exact-id/reason guards;
verify display formats/truncation; no prose in `desc=`. Tests cover each row,
fail-closed guards, and unchanged existing rows.

Write only: `wiki.py`, `test_talent_scaling.py` (+ optional triage outcome).

Acceptance: tests pass; `literal 193→199`, `no_annotation 280→274`; cohort
`41→47/75`; all pagegen `1325→1331/1488`; no tracked artifacts. Commit:
`feat(talent-scaling): emit cohort v4 exact literals`.

## Card P8-3 — routine existing-template carriers (12 slots) — **done**

Depends: P8-2.

Target: add exact composite fragments around existing templates for the
routine carriers. Read: triage rows for `P8-3`; existing carrier maps in
`wiki.py`; helper/source citations in triage. Verify `Resilience`, `Character
Level`, stat labels, template parameter order, `%d`/`%0.2f`/`%d%%` formats.

Slots: `T_CALL_OF_THE_MAUSOLEUM:1`, `T_ILLUMINATION:0`, `T_MINOTAUR:0`,
`T_PREDATOR:3`, `T_STONE_VINES:4`, `T_DREAD:0`, `T_UPGRADE:2`,
`T_EXPLOSIVE_SHOT:12`, `T_AUGMENTATION:1`, `T_AUGMENTATION:2`,
`T_DARK_VISION:2`, `T_DECAYING_GROUNDS:1`.

Do: emit fragments with source citations and exact-id/reason guards; reuse
exact existing shapes (`T_CALL_OF_THE_CRYPT:1` for Mausoleum/Dread,
`T_DARK_TORRENT:1` for Dark Vision, `max(ctspd,ctmd)` for Decaying Grounds,
`ceil(cts*stat)` for Augmentation, etc.); keep `T_PREDATOR:3` `* 50` and
`T_UPGRADE:2` inner floor; do not override existing `ok`/correlated slots. Add
per-row tests, guard tests, fail-closed checks.

Write only: `wiki.py`, `test_talent_scaling.py` (+ optional triage outcome).

Acceptance: tests pass; `ok 3222→3234`, `no_annotation 274→263`,
`needs_manual 32→31`; cohort `47→58/75`; all pagegen `1331→1342/1488`; no
tracked artifacts. Commit:
`feat(talent-scaling): emit cohort v4 routine carriers`.

## Card P8-4 — special carriers, base+note, and decisions (6 slots) — **done**

Depends: P8-3. D4–D6 and the Tidal Wave observation guard are fixed in the plan;
verify exact routes against source before emitting.

Target: emit the 6 special/decision rows. Read: triage rows for `P8-4`;
`wiki.py` carrier/literal/review-correlated paths; `pagegen.py` notes handling;
source citations; existing `T_SLUMBER:2` note precedent.

Slots and required routes:

- `T_PSYCHIC_LOBOTOMY:2` — D4 plain literal
  `combatLimit(combatTalentMindDamage(t, 10, 50), 50, 0, 0, 34.7, 34.7)`;
  `%d` display; exact-id reviewed-correlated guard for `combatLimit` with
  unstable x; do not use nested `{{ctmd}}` inside `{{cl}}`.
- `T_SLEEP:3` — base literal `20` + note for `T_SANDMAN` reduction
  `20 - combatTalentLimit(T_SANDMAN, 12, 4, 10)`; note outside `desc=`.
- `T_TIDAL_WAVE:0` — exact-id reviewed-correlated carrier guard for observation
  `getTalentRadius`, fragment `1 + 0.5 * (3 + {{ctspd|5|5}})`, `%d` display.
- `T_DEPLOY_TURRET:1` — D6 carrier `5 + floor({{ctstmd|5|50}})`, `%d`.
- `T_FRAGMENTATION_SHOT:4` — base literal `20` + note for active Aim/Trueshot
  mark-chance modifiers; note outside `desc=`.
- `T_EXPLOSION_EXPERT:2` — carrier
  `100 * log10((2 * max(1, floor({{cts|2|6|raw}})) + 1)^1.94) / (6 - min(Raw Talent Level, 5))`;
  `%d%%`; verify raw-context tokens.

Do: add exact-id/reason guards; verify notes stay outside `desc=` through
export/pagegen; keep existing `ok`/conditional/static rows unchanged; add
per-row and guard/notes tests. For `T_TIDAL_WAVE:0`, preserve fail-closed
behavior for unlisted observation slots.

Write only: `wiki.py`, `test_talent_scaling.py` (+ optional triage outcome).

Acceptance: tests pass; `ok 3234→3237`, `literal 199→202`,
`no_annotation 263→259`, `needs_manual 31→30`, `unsupported 10→9`; cohort
`58→64/75`; all pagegen `1342→1348/1488`; no tracked artifacts. Commit:
`feat(talent-scaling): emit cohort v4 special carriers`.

## Card P8-5 — variable-text state rows (8 slots) — **done**

Depends: P8-4.

Target: emit the 8 state/equipment-dependent rows through the approved variable
channel. Read: triage rows for `P8-5`; `wiki.py` `SOURCE_REVIEWED_VARIABLE` and
variable/note tests; existing shield-duration/state precedents.

Slots: `T_DEFLECTION:3`, `T_DRAKE-INFUSED_BLOOD:5`,
`T_DUAL_WEAPON_DEFENSE:3`, `T_GESTURE_OF_GUARDING:0`, `T_ELDRITCH_INFUSION:3`,
`T_ELDRITCH_STONE:0`, `T_BLACK_HOLE:5`, `T_QUANTUM_TUNNELLING:1`.

Do: choose short descriptive plain text that reads in the surrounding
sentence; reject `{{`/`}}`, `<x>`, `#slot`; preserve note text and source
citations outside `desc=`; D3 Gesture uses variable text + note (no new atom).
Notes must carry the exact dependency and `path:line` (character crit power,
krog kill count, offhand weapon damage, free-hand combat damage, shield tiers,
shield duration, active Entropic Wasting, shield duration). `T_ELDRITCH_STONE:0`
uses `getShieldDuration(7)=7+shield_dur`; `T_QUANTUM_TUNNELLING:1` uses
`getShieldDuration(4)=4+shield_dur`. Use exact-id/reason guards and fail closed
on foreign reasons/existing rows.

Write only: `wiki.py`, `test_talent_scaling.py` (+ optional triage outcome).

Acceptance: tests pass; `variable 30→38`, `no_annotation 259→251`; cohort
`64→72/75`; all pagegen `1348→1356/1488`; no note text enters `desc=`; no
tracked artifacts. Commit:
`feat(talent-scaling): emit cohort v4 variable rows`.

## Card P8-6 — Gloom xexpr carrier (1 slot) — **done**

Depends: P8-5.

Target: extend `GLOOM_X_SLOTS` in `backend/talent_scaling/xexpr.py` only to
include `T_GLOOM:2`, so the existing exact Gloom atom resolves
`{{cs|(Total Talent Levels in {{c|Gloom}} category)|1|1|40|20|0.7}}` with
display `%d`. Read: triage row for `P8-6`; `xexpr.py` `GLOOM_X_SLOTS`,
`_gloom_talent_levels`, helper scan; `test_talent_scaling.py` `Sanctuary`
Gloom tests.

Do: add exact-id extension with no new template; preserve `T_SANCTUARY:1` and
all other Gloom neighbour fail-closed behavior; verify four Gloom reference
contexts including unknown/missing contexts fail closed; add row/guard tests.
Do not edit wiki.py unless a review proves xexpr cannot resolve it (then
escalate per playbook).

Write only: `backend/talent_scaling/xexpr.py`,
`backend/test_talent_scaling.py` (+ optional triage outcome).

Acceptance: tests pass; `ok 3237→3238`, `needs_manual 30→29`; cohort
`72→73/75`; all pagegen `1356→1357/1488`; no tracked artifacts. Commit:
`feat(talent-scaling): extend Gloom xexpr carrier`.

## Card P8-7 — artifact exclusions (2 slots) — **done**

Depends: P8-6.

Target: exclude `T_DREAM_HAMMER:0` and `T_EXOSKELETON:0` from
exported/declared slots without guessing values. Read: triage rows for `P8-7`;
phase-6/7 artifact precedents; `export.py` `ARTIFACT_SLOT_EXCLUSIONS` /
`build_description` / `build_export`; `pagegen.py` strictness; tests.

Do: add exact entries with reasons `nested_format_artifact` (T_DREAM_HAMMER)
and `runtime_state_artifact` (T_EXOSKELETON), precise detail, and source
citations; exclude each slot from exported/declared slots and
`talents[tid]["slots"]`; do not weaken pagegen's general missing-placeholder
failure; verify each description is unchanged except no placeholder and the raw
record stays private. Add tests for exact exclusion, other slots, and
fail-closed missing-slot behavior.

Write only: `backend/talent_scaling/export.py`,
`backend/test_talent_scaling.py` (+ optional triage outcome).

Acceptance: tests pass; total slots `3767→3765`; `no_annotation 251→249`;
other buckets unchanged; cohort `73→75/75`; all pagegen `1357→1359/1488`; no
other slot/status/description drift; no tracked artifacts. Commit:
`fix(talent-scaling): exclude cohort v4 artifact slots`.

## Card P8-8 — cohort-v4 QA and closeout — **done**

Depends: P8-1 through P8-7 merged.

Target: final combined/base projection over the frozen `ts5-f6` rows, pagegen
reconciliation, tests, and closeout docs. Write only:
`backend/talent_scaling/docs/phase8-report.md`,
`backend/talent_scaling/docs/phase8-triage.md`,
`backend/talent_scaling/docs/phase8-plan.md`,
`backend/talent_scaling/docs/phase8-tasks.md`,
`backend/talent_scaling/docs/assumptions-and-open-questions.md`,
`backend/talent_scaling/docs/README.md`,
`backend/talent_scaling/docs/orchestrator.md` (current-board pointer/doc links).

Do: record measured bucket line, cohort pagegen `75/75`, all-talent pagegen
`1359/1488`, base projection and pagegen measured per `phase7-report.md`
conventions, decisions actually taken (D1–D7 plus Gloom xexpr extension),
remaining 78 mapped failing pages / 215 blocking slots and 51 unmapped failing
talents, test counts, clean checks, and frozen artifact hashes. Record
non-obvious facts in assumptions doc (artifact exclusions, Gesture variable
route, Psychic Lobotomy literal, base+note precedents, Deploy floor,
Polarization latent defaults, Gloom xexpr extension). Do not edit wiki pages
or push. Update README links and orchestrator current-board pointer to phase 8
closed, with no next active board. Acceptance: final buckets reconcile over
3,765 slots; cohort `75/75`; all pagegen `1359/1488`; base measured and
reported; tests pass; no tracked artifacts; pinned tree clean; report written.
Commit: `docs(talent-scaling): close phase 8 cohort v4`.

## Card outcomes

All cards merged on `talent-scaling-extraction`; full report in
[`phase8-report.md`](phase8-report.md).

| Card | Commit | Measured result |
| --- | --- | --- |
| P8-1 static literals | `2a2ef06` | literal 143→193, no_annotation 330→280; cohort 41/75; all pagegen 1325/1488 |
| P8-2 exact literals | `1c47c48` | literal 193→199, no_annotation 280→274; cohort 47/75; all pagegen 1331/1488 |
| P8-3 routine carriers | `3b0e479` | ok 3222→3234, no_annotation 274→263, needs_manual 32→31; cohort 58/75; all pagegen 1342/1488 |
| P8-4 special carriers/base+note | `53495cc` | ok 3234→3237, literal 199→202, no_annotation 263→259, needs_manual 31→30, unsupported 10→9; cohort 64/75; all pagegen 1348/1488 |
| P8-5 variable rows | `08fc8e7` | variable 30→38, no_annotation 259→251; cohort 72/75; all pagegen 1356/1488 |
| P8-6 Gloom xexpr carrier | `3b38b54` | ok 3237→3238, needs_manual 30→29; cohort 73/75; all pagegen 1357/1488 |
| P8-7 artifact exclusions | `0ed085a` | total 3767→3765, no_annotation 251→249; cohort 75/75; all pagegen 1359/1488 |
| P8-8 QA and closeout | this docs commit | final combined 3238 ok / 249 no_annotation / 29 needs_manual / 9 unsupported / 202 literal / 38 variable over 3765; base 2676 slots, 951/1040 pagegen; tests 611 run, 608 pass, 3 skip |

No separate fix commits were needed beyond the card commits.

## Handoff format (10 lines maximum)

```text
TASK: <card id>
COMMIT: <hash> <subject> (<n> files, worktree clean?)
BUCKETS: before -> after (ok / no_annotation / needs_manual / unsupported / literal / variable; total)
COHORT: <n>/75; all pagegen <n>/1488
TESTS: <run> run, <pass> pass, <skip> skip
SOURCES/DECISIONS: <new citations or D1–D7 outcome>
FOLLOW-UP: <next card or none>
```
