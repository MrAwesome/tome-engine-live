# Phase 11 triage: generated wiki output repair

Status: complete, closed 2026-12-19 in
[`phase11-report.md`](phase11-report.md); source triage for the phase-11 cards.
Computed read-only from the frozen phase-10 `ts5-f6` artifacts and the local
read-only wiki cache at `/home/glenn/code/tome-wiki-updates/talents` (commit
`8a2b5aa4`). No wiki page, engine run, tracked artifact, or source tree was
changed.

Plan: [`phase11-plan.md`](phase11-plan.md). Board:
[`phase11-tasks.md`](phase11-tasks.md). Closeout:
[`phase11-report.md`](phase11-report.md). Unmapped backlog:
[`unmapped-backlog.md`](unmapped-backlog.md).

## Baseline

| Measure | Phase-10 end / phase-11 start |
| --- | ---: |
| Mapped pages assembling | 1,303 / 1,303 |
| All-talent pagegen | 1,437 / 1,488 |
| Combined slots | 3,763 = 3274 ok / 53 no_annotation / 19 needs_manual / 0 unsupported / 335 literal / 82 variable |
| Base slots | 2,675 = 2335 ok / 21 no_annotation / 19 needs_manual / 0 unsupported / 241 literal / 59 variable |
| Base pagegen | 1,011 / 1,040 |
| Quick diff sample (`seed=20261218`, 10 each 1.7.6/no-version/outdated) | 30 pages: 28 changed, 2 unchanged |
| Unmapped failing backlog | 51 talents / 72 blockers |

This phase is a renderer/output repair pass, not another annotation cohort. The
unmapped backlog is tracked in [`unmapped-backlog.md`](unmapped-backlog.md) and
is out of scope.

## Defect classes and routes

| Class | Scan/count | Route | Card |
| --- | --- | --- | ---: |
| Baseline `error!` text | 1 page (`T_BLOCK`) | Replace baseline no-shield sentinel with reviewed variable text/note; forbid `error!` in generated desc | P11-1 |
| Baseline `None` current-state text | 11 pages / 11 static text slots | Review each row; convert live current-state text to reviewed variable text/note when required, otherwise record why baseline `None` is intentional | P11-1 |
| Expression-synthesized slots | 274 slots / 201 talents; 6 confirmed bad slots | Replace confirmed bad slots with source-faithful/variable mapping; add false-fit guard | P11-2 |
| Non-canonical `ctwd` fragments | 22 / 257 `ctwd` slots | Review 22 rows; percentage-style parameters and explicit source-guarded rewrites; `T_STEAMGUN_TURRET:2` belongs to P11-2 | P11-3 |
| Unparenthesized arithmetic before `%` / units | 14 occurrences / 13 pages (+ `T_GOLEM_MOLTEN_SKIN` unit case) | Parenthesize visible multi-token arithmetic; preserve exact math | P11-3 |
| Whitespace noise | 928 pages tabs; 54 blank-line runs; trailing/leading engine indentation | Normalize line endings/tabs/trailing spaces/blank-line runs at pagegen boundary; preserve paragraph separation | P11-4 |
| Raw engine markup | 130 pages `<p>`; 86 spans; 17 list pages; 21 entity pages | Convert engine paragraphs/lists/entities/inline styles to existing wiki markup; preserve templates/placeholders/notes | P11-5 |

Counts overlap (one page can be affected by several classes). The `274`
expression count is every exported slot with `evidence.expression`; most are
valid source-compatible formulas, not all are broken.

## P11-1: baseline sentinel/state text

Static text slots with baseline `error!` or `None` (text slots are outside the
numeric slot buckets, so these are description-only defects):

| Slot | Page | Baseline value | Route |
| --- | --- | --- | --- |
| `T_BLOCK:1` | Block | `error!` | **Bug**: `getBlockedTypes` returns `bt, "error!"` when baseline has no shield (`game/modules/tome/data/talents/misc/objects.lua:277-294`, formatted `:344`). Never emit `error!`; emit reviewed variable text + note for equipped-shield-dependent bonuses. |
| `T_CONTINGENCY:2` | Contingency | `None` | Review current-spell state; likely variable text/note. |
| `T_DEFILING_TOUCH:0` | Defiling Touch | `None` | Review curse-choice state (`(None chosen)`); variable text/note if live state. |
| `T_EMPOWER:1` | Empower | `None` | Review `Current Empowered Spell: None`; variable text/note. |
| `T_EXTENSION:1` | Extension | `None` | Review `Current Extended Spell: None`; variable text/note. |
| `T_GRAND_ORATION:1` | Grand Oration | `None` | Review `Current prophecy: None`; variable text/note. |
| `T_MATRIX:1` | Matrix | `None` | Review `Current Matrix Spell: None`; variable text/note. |
| `T_QUICKEN:1` | Quicken | `None` | Review `Current Quickened Spell: None`; variable text/note. |
| `T_REVELATION:3` | Revelation | `None` | Review `Current prophecy: None`; variable text/note. |
| `T_TWIST_FATE:1` | Twist Fate | `None` | Review `Current Anomaly: None`; variable text/note. |
| `T_TWOFOLD_CURSE:1` | Twofold Curse | `None` | Review `Current prophecy: None`; variable text/note. |
| `T_WARD:0` | Ward | `None` | Review `following wards: None`; baseline no active wards is legitimate, document/keep if reviewed. |

Empty static text (`""`) slots exist on 31 slots; they are unused conditional
format arguments and do not leak into descriptions. Do not add a blanket rule
that turns every `None` into an error; review exact rows.

## P11-2: expression-synthesis defects

Confirmed defect rows (`268` of the `274` expression slots are not implicated;
leave them unchanged unless the same source/guard proof applies):

| Slot | Generated now | Source / required correction |
| --- | --- | --- |
| `T_STEAMGUN_TURRET:2` | `10 * {{ctwd|1|1.5}} - 10` | Source `self:getTalentLevel(self.T_DEPLOY_TURRET)` printed `%0.2f` (`game/addons/tome-orcs/tome-orcs/data/talents/steam/turrets.lua:240-242`). Baseline `0.00`, reference `5.00`; output depends on Deploy Turret level, not a `ctwd` formula. Use reviewed variable text `a Deploy Turret-level-dependent amount of` + note; expected `ok → variable`. |
| `T_WAR_HOUND:1` | `{{cts|2|10|0.75}} + 0.2 * Mindpower * {{cts|2|10|0.75}} + 15` | Source `15 + 2 * Mindpower * {{cts|0.2|1|0.75}} + {{cts|2|10|0.75}}` (`gifts/summon-melee.lua:114`). Keep source arguments/coefficients. |
| `T_WAR_HOUND:2` | `{{cts|2|10|0.75}} + 0.1 * Mindpower * {{cts|2|10|0.75}} + 15` | Source `15 + Mindpower * {{cts|0.2|1|0.75}} + {{cts|2|10|0.75}}` (`gifts/summon-melee.lua:115`). |
| `T_MINOTAUR:1` | `10 * {{cts|0.2|1|0.75}} + 2.1 * Mindpower * {{cts|0.2|1|0.75}} + 25` | Source `25 + 2.1 * Mindpower * {{cts|0.2|1|0.75}} + {{cts|2|10|0.75}}` (`gifts/summon-melee.lua:343`). |
| `T_MINOTAUR:3` | `{{cts|2|10|0.75}} + 0.18 * Mindpower * {{cts|2|10|0.75}} + 10` | Source `10 + 1.8 * Mindpower * {{cts|0.2|1|0.75}} + {{cts|2|10|0.75}}` (`gifts/summon-melee.lua:344`). |
| `T_SPIDER:1` | `0.2 * Mindpower * {{cts|2|10|0.75}} + 15` | Source `15 + 2 * Mindpower * {{cts|0.2|1|0.75}}` (`gifts/summon-utility.lua:255`). |

The five summon rewrites are numerically equal because `combatTalentScale` is
linear in its low/high endpoints, but they change source call arguments and
coefficients and violate the exact-source/display contract. `T_STEAMGUN_TURRET:2`
is a real false fit: the recorded call series only matches the two reference
contexts (`T_DEPLOY_TURRET` 0/5), not intermediate Deploy Turret levels.

P11-2 also adds a regression guard so a future fit using a call not supported
by the source expression/grid cannot silently emit `ok`; test the exact
`T_STEAMGUN_TURRET:2` shape and fail-closed behavior. The two other expression
rows with templates (`T_WAVE_OF_POWER:1`) stay as documented carriers.

## P11-3: `ctwd` and arithmetic notation

`ctwd` is a percentage-style wiki template (`docs/wiki-templates.md:88-92,
326-328`). `257` exported slots contain `ctwd`; `235` are canonical integer
pairs such as `{{ctwd|100|150}}`. The remaining `22`:

| Slot | Fragment now | Route |
| --- | --- | --- |
| `T_BLINDSIDE:1` | `({{ctwd|0.7|1.9}} * 30)` | Review/fold exact percent form |
| `T_CALLED_SHOTS:2` | `({{ctwd|0.4|1}} * 25)` | Review/fold exact percent form |
| `T_CONCUSSIVE_PUNCH:1` | `{{ctwd|0.6|1.5}}` | Review/fold exact percent form |
| `T_DEATH_DANCE_ASSAULT:0` | `{{ctwd|1.4|2.1}}` | Review/fold exact percent form |
| `T_DEMON_SEED_METEOR_SLAM:0` | `{{ctwd|1.5|2.2}}` | Review/fold exact percent form |
| `T_FIERY_GRASP:1` | `{{ctwd|65|139.5}}` | Verify fractional percentage is exact; keep if approved |
| `T_FUMIGATE:1` | `{{ctwd|1|1.8}}` | Review/fold exact percent form |
| `T_HAYMAKER:1` | `({{ctwd|1.2|3}} * 200)%` | Known defect: use percentage-form call, e.g. `({{ctwd|120|300}} * 2)%` / `{{ctwd|240|600}}%` with source-verified exactness |
| `T_LIGHTNING_WEB:3` | `{{ctwd|0.2|0.6}}` | Review/fold exact percent form |
| `T_OFFHAND_JAB:1` | `({{ctwd|1|1.5}} * 125)` | Review/fold exact percent form |
| `T_PIERCING_TENTACLE:0` | `{{ctwd|1.1|1.7}}` | Review/fold exact percent form |
| `T_PINCER_STRIKE:0` | `({{ctwd|0.4|1}} * 200)` | Review/fold exact percent form |
| `T_PSY_WORM:2` | `{{ctwd|0.5|1.1}}` | Review/fold exact percent form |
| `T_SKIRMISHER_BASH_AND_SMASH:1` | `({{ctwd|1|2}} * 1.75)` | Review/fold exact percent form |
| `T_STEAMGUN_TURRET:2` | `10 * {{ctwd|1|1.5}} - 10` | P11-2 replaces with reviewed variable text; do not fix in P11-3 |
| `T_TENDRILS_ERUPTION:0` | `{{ctwd|1.8|3}}` | Review/fold exact percent form |
| `T_TENDRILS_ERUPTION:4` | `({{ctwd|1.8|3}} * 150)` | Review/fold exact percent form |
| `T_TINKER_SAW_SHELL:1` | `({{ctwd|0.5|3}} * 50)` | Review/fold exact percent form |
| `T_UPPERCUT:1` | `({{ctwd|1.1|1.8}} * 2.3333)` | Review/fold exact percent form |
| `T_VOLLEY:2` | `({{ctwd|0.6|1.4}} * 75)` | Review/fold exact percent form |
| `T_WARBORN:2` | `{{ctwd|1.5|3}}` | Review/fold exact percent form |
| `T_WAVE_OF_POWER:1` | `{{ctwd|90|200}} * {{ctl|1|0.4|0.65}}` | Approved documented carrier (`wiki-templates.md:322-331`); keep |

Unparenthesized arithmetic before `%` (14 occurrences / 13 pages), reviewed by
P11-3 for visible parentheses:

`T_ALCHEMIST_PROTECTION` `20 * Raw Talent Level%`,
`T_BELLOWING_ROAR` `Talent Level + 20%`,
`T_CONGEAL_TIME` `8 * Talent Level%`,
`T_DETONATE` `Talent Level + 15%`,
`T_DISPLACEMENT_SHIELD` `Talent Level + 40%`,
`T_FORCE_SHIELD` `6 * Raw Talent Level%`,
`T_HURRICANE` `Talent Level + 30%`,
`T_PROBABILITY_TRAVEL` `50 * Raw Talent Level%`,
`T_SPELLCRAFT` `20 * Raw Talent Level%`,
`T_TEMPEST` `9 * Talent Level%` and `4.5 * Talent Level%`,
`T_UTTERCOLD` `20 * Raw Talent Level%`,
`T_VILE_POISONS` `20 * Talent Level%`,
`T_WILDFIRE` `14 * Talent Level%`.
Also review `T_GOLEM_MOLTEN_SKIN` `Talent Level + 5 turns` for the same
unit-adjacent arithmetic rule.

## P11-4/P11-5: formatting and markup normalization

Measured over the 1,303 mapped rendered descriptions:

| Pattern | Pages |
| --- | ---: |
| literal tabs (`\t`) | 928 |
| `<p>` / `</p>` | 130 |
| `<span>` | 86 |
| `<ul>` / `<li>` | 17 |
| known HTML entities (`&hellip;`, `&mdash;`, `&gt;`, `&lt;`) | 21 |
| blank-line runs | 54 |

Observed engine markup shapes:

- Paragraphs: `<p>...</p>` blocks, e.g. `T_SAVAGE_HUNTER`, `T_TAKE_A_BITE`,
  `T_HAYMAKER`, `T_MECHANICAL`.
- Lists: `<ul><li>...</li></ul>` e.g. `T_ELEMENTAL_DISCORD`,
  `T_DEFILING_TOUCH`, `T_MECHANICAL` italic list entries.
- Inline style spans: doubled engine wrappers such as
  `<span style="color: #FFA0FF"><span class="tstr-color-FFA0FF">8 Hate</span></span>`
  (`T_SAVAGE_HUNTER`) and
  `<span style="font-style: italic"><span class="tstr-font-italic">head</span></span>`
  (`T_TAKE_A_BITE`), plus bold spans.
- Existing wiki cache uses `{{color|...}}` in 111 pages, `''italic''` in 178,
  `<br />` in 62, and has no raw `<p>` in the sampled description markup.

P11-4 owns whitespace/paragraph/list/entity normalization; P11-5 owns inline
style span/color conversion and the shared pure fixture examples. Normalize
only output text, never template calls, slot records, notes, or `existing_notes`.
Keep intentional paragraph blank lines; target zero tabs, zero trailing spaces,
zero raw `<p>/<span>/<ul>/<li>`, and zero known entities in generated `desc=`.

## Not defects (do not “fix” by rewriting prose)

These quick-diff changes are expected stale-cache/source-version differences or
approved source formula differences, not repair targets:

- `T_CHROMATIC_FURY`: 1.7.6 source changed to 8 elements, `cts|0.6|2.5`,
  `ctl|50|8|20`, `ctl|50|12|30`; cached page is old.
- `T_DESTROY_MAGIC`: 1.7.6 source text/formula differs from old cached page;
  formula `ctl|100|45|70` is source-correct. `a 8%` is engine prose, leave
  unless a prose review explicitly changes it.
- `T_MATTER_IS_ENERGY`, `T_ICE_CLAW`, `T_STOP`, `T_LIFE_TAP`,
  `T_SEARING_LIGHT`, `T_NATURE_S_DEFIANCE`: cached pages are older versions;
  source-backed formulas remain exact.
- `T_ANOMALY_WORMHOLE` and `T_DECAYING_GUTS` were unchanged in the sample.
- `T_LUCENT_WRATH` missing trailing period comes from engine source text; no
  prose edit in this phase.

## P11-6: verification targets and measured actuals

- `1,303/1,303` mapped pages assemble; all-talent pagegen `1,437/1,488`.
- Combined slots `3,763` = **measured final `3,263 ok / 53 no_annotation / 19
  needs_manual / 0 unsupported / 342 literal / 86 variable`**. The earlier
  provisional target (`3,273 ok / ... / 335 literal / 83 variable` after P11-2)
  changed by the reviewed P11-3 delta (`ok -10`, `literal +7`, `variable +3`);
  combined vs phase 10 is `ok -11`, `literal +7`, `variable +4`.
- Base slots `2,675` = **measured final `2,332 ok / 21 no_annotation / 19
  needs_manual / 0 unsupported / 243 literal / 60 variable`** (vs phase 10:
  `ok -3`, `literal +2`, `variable +1` from P11-3); base pagegen
  `1,011/1,040`.
- No `error!` in mapped descriptions; raw engine tags/entities and whitespace
  scans meet targets; reviewed `ctwd` rows empty or explicitly approved;
  expression/source regression tests pass.
- Private before/after diff at `/tmp/opencode/phase11-quick-talents-wiki.diff`
  for the same 30-page sample; no tracked artifacts, no wiki edits, no push,
  pinned `tome-1.7.6` clean at `624a67329f`.

Measured final state over the `1,303` mapped generated descriptions: `0`
`error!`; `0` raw `<p>/<span>/<ul>/<li>` tags; `0` known entities; `0` tabs,
CRs, trailing/leading whitespace, blank-line runs, or non-idempotent
descriptions; `0` leftover `#slot`/`<x>`; `22/22` `ctwd` rows dispositioned
and the only fractional `ctwd` is approved `T_FIERY_GRASP:1`
(`{{ctwd|65|139.5}}`); the `14` percent cases and `T_GOLEM_MOLTEN_SKIN:1` are
parenthesized. Templates, notes, existing notes, and paragraph separation
remain intact (`175` pages with paragraph breaks, `1,244` with templates, `88`
with notes / `115` notes, `11` with verbatim existing notes). Full unit suite:
`929` tests OK (`6` skipped); `test_talent_scaling.py`: `754` tests OK (`3`
skipped). No engine run, wiki edit, push, or tracked artifacts.

Residual scan note: `T_DUCK_AND_DODGE:0` is a pre-existing `ok` expression
fragment `15 - Raw Talent Level` rendered before `%`
(`game/modules/tome/data/talents/misc/races.lua:604,616-618`, source
`math.max(10, (15 - getTalentLevelRaw) / 100)`). It was outside the reviewed
14-occurrence list and remains unfixed/unchanged in docs-only P11-6; track as
a follow-up source review/parenthesization item.

## P11-6 outcome (2026-12-19)

Closed phase 11. Combined `3,763` slots = `3,263 ok / 53 no_annotation / 19
needs_manual / 0 unsupported / 342 literal / 86 variable`; base `2,675` =
`2,332 ok / 21 no_annotation / 19 needs_manual / 0 unsupported / 243 literal /
60 variable`; mapped pagegen `1,303/1,303`; all-talent pagegen `1,437/1,488`;
base pagegen `1,011/1,040`. Fresh quick diff
`/tmp/opencode/phase11-quick-talents-wiki.diff` (seed `20261218`, same 30 IDs
as the old sample) has `28` changed / `2` unchanged, with generated-side raw
tags/entities/tabs/`error!`/fractional `ctwd`/bad summon formulas all reduced
to `0`; `T_MAGNETIC_INVERSION` moved `changed→unchanged` (raw `<p>` removed)
and `T_DECAYING_GUTS` moved `unchanged→changed` (tabs normalized). Pinned
`tome-1.7.6` clean at `624a67329fe2ad440c5b344785a9c73fcf22ae63`; frozen
`ts5-f6` hashes unchanged; no tracked artifacts, no wiki page edits, no engine
run, no push. See [`phase11-report.md`](phase11-report.md).

## P11-1 outcome (2026-12-19)

P11-1 reviewed all `12` static text rows from the table above. `11` were
converted to exact-id/baseline-guarded reviewed variable/source-note text in
`wiki.SOURCE_REVIEWED_TEXT` (`T_BLOCK:1` `error!` plus ten live-state `None`
rows); the reviewed text replaces the format argument and the source note stays
in slot `notes` (outside `desc=`) through `export.py` (`text_slots` on the
talent record) and `pagegen.py`. `T_WARD:0` baseline `None` was intentionally
kept because no active wards is the legitimate default
(`game/modules/tome/data/talents/misc/objects.lua:225-233`). Reviewed text
records are not added to the numeric `slots` buckets, so combined/base bucket
counts are unchanged. `pagegen.py` now fails closed if any generated
description still contains the `error!` sentinel.

| Slot | Page | Baseline | Final disposition |
| --- | --- | --- | --- |
| `T_BLOCK:1` | Block | `error!` | Converted to reviewed variable text `equipped shield-dependent bonuses` plus source note citing `game/modules/tome/data/talents/misc/objects.lua:277-345` (no-shield sentinel at `:294`, formatted at `:344`; with-shield list at `:296-345`). |
| `T_CONTINGENCY:2` | Contingency | `None` | Converted to reviewed variable text `the selected spell` plus source note citing `game/modules/tome/data/talents/chronomancy/chronomancy.lua:151-160`. |
| `T_DEFILING_TOUCH:0` | Defiling Touch | `None` | Converted to reviewed variable text `the active cursed aura` plus source note citing `game/modules/tome/data/talents/cursed/cursed-aura.lua:121-128,259-275`. |
| `T_EMPOWER:1` | Empower | `None` | Converted to reviewed variable text `the selected spell` plus source note citing `game/modules/tome/data/talents/chronomancy/spellbinding.lua:48-56`. |
| `T_EXTENSION:1` | Extension | `None` | Converted to reviewed variable text `the selected spell` plus source note citing `game/modules/tome/data/talents/chronomancy/spellbinding.lua:85-93`. |
| `T_GRAND_ORATION:1` | Grand Oration | `None` | Converted to reviewed variable text `the selected prophecy` plus source note citing `game/addons/tome-cults/tome-cults/data/talents/demented/doom.lua:324-332`. |
| `T_MATRIX:1` | Matrix | `None` | Converted to reviewed variable text `the selected spell` plus source note citing `game/modules/tome/data/talents/chronomancy/spellbinding.lua:122-130`. |
| `T_QUICKEN:1` | Quicken | `None` | Converted to reviewed variable text `the selected spell` plus source note citing `game/modules/tome/data/talents/chronomancy/spellbinding.lua:159-167`. |
| `T_REVELATION:3` | Revelation | `None` | Converted to reviewed variable text `the selected prophecy` plus source note citing `game/addons/tome-cults/tome-cults/data/talents/demented/doom.lua:410-423`. |
| `T_TWIST_FATE:1` | Twist Fate | `None` | Converted to reviewed variable text `the held anomaly` plus source note citing `game/modules/tome/data/talents/chronomancy/flux.lua:190-209`. |
| `T_TWOFOLD_CURSE:1` | Twofold Curse | `None` | Converted to reviewed variable text `the selected prophecy` plus source note citing `game/addons/tome-cults/tome-cults/data/talents/demented/doom.lua:370-377`. |
| `T_WARD:0` | Ward | `None` | Baseline `None` intentionally kept: `info` lists only active wards with charges and substitutes `None` when none are active, which is the legitimate default (`game/modules/tome/data/talents/misc/objects.lua:225-233`); no reviewed text override. |

## P11-2 outcome (2026-12-19)

P11-2 added the fail-closed false-fit guard in `expr.py` and the exact
source-reviewed rows in `wiki.py`. The guard rejects an expression fit whose
target only moves in reference/endpoint contexts (`:ref-...`), and an expression
fit that scales a `combatTalentScale` term whose recorded call has a
proportional sibling call. The generic grid fit fails closed; only an exact
id/reason-gated reviewed row may emit `ok`. Foreign ids, reasons, correlated
slots, and existing `ok` rows keep their prior fail-closed behavior.

| Slot | Final status | Disposition |
| --- | --- | --- |
| `T_STEAMGUN_TURRET:2` | `variable` (`ok→variable`) | `SOURCE_REVIEWED_VARIABLE` text `a Deploy Turret-level-dependent amount of`; note cites `game/addons/tome-orcs/tome-orcs/data/talents/steam/turrets.lua:240-242`, baseline `0.00`, reference Deploy Turret level 5 `5.00`. |
| `T_WAR_HOUND:1` | `ok` | `15 + 2 * Mindpower * {{cts|0.2|1|0.75}} + {{cts|2|10|0.75}}` (`gifts/summon-melee.lua:114-115`). |
| `T_WAR_HOUND:2` | `ok` | `15 + Mindpower * {{cts|0.2|1|0.75}} + {{cts|2|10|0.75}}` (`gifts/summon-melee.lua:114-115`). |
| `T_MINOTAUR:1` | `ok` | `25 + 2.1 * Mindpower * {{cts|0.2|1|0.75}} + {{cts|2|10|0.75}}` (`gifts/summon-melee.lua:343-344`). |
| `T_MINOTAUR:3` | `ok` | `10 + 1.8 * Mindpower * {{cts|0.2|1|0.75}} + {{cts|2|10|0.75}}` (`gifts/summon-melee.lua:343-344`). |
| `T_SPIDER:1` | `ok` | `15 + 2 * Mindpower * {{cts|0.2|1|0.75}}` (`gifts/summon-utility.lua:253-255`). |
| `T_STONE_GOLEM:1`, `T_STONE_GOLEM:3`, `T_HYDRA:1`, `T_JELLY:1`, `T_TURTLE:1` | `ok` | Same proportional `combatTalentScale` reassignment proof as the five summon rows; exact source-faithful rows added (`summon-melee.lua:223-224,462-463`, `summon-distance.lua:547`, `summon-utility.lua:121-125`). |
| `T_SKIRMISHER_TRAINED_REACTIONS:2` | `ok` | Exact reviewed row preserves `30 - {{ctl|18|3|10}}` (`techniques/acrobatics.lua:22-24,35,191-197,262`) while the generic reference-only fit fails closed. |

Regression tests in `Phase11P2ExpressionRepairTests` cover exact fragments,
status, sources/notes, export/pagegen substitution, exact-id/reason guards,
foreign-shape failure, reference-only fail-closed, proportional reassignment
fail-closed, and the non-proportional single-call control. Measured frozen
`ts5-f6` projections: combined `3,763` slots = `3,273 ok / 53 no_annotation /
19 needs_manual / 0 unsupported / 335 literal / 83 variable`; base `2,675` =
`2,335 ok / 21 no_annotation / 19 needs_manual / 0 unsupported / 241 literal /
59 variable`; mapped pagegen `1,303/1,303`; all pagegen `1,437/1,488`; base
pagegen `1,011/1,040`. Unit suite: `731` tests OK, `3` skipped. No tracked
artifacts, no wiki/page edits, and no engine run occurred.

Follow-up hardening (2026-12-19): the false-fit guard also runs on the
context-only `allow_no_call` path, and `_scaled_call_keys` marks calls in a
non-unit or non-numeric division denominator (`num / call`, `call / call`) as
scaled so proportional reassignments fail closed on division paths. Focused
regression tests cover both; projection counts are unchanged.

## P11-3 outcome (2026-12-19)

P11-3 reviewed all `22` non-canonical `ctwd` rows from the P11-3 table.
`T_STEAMGUN_TURRET:2` was left as the P11-2 reviewed variable row.
`T_FIERY_GRASP:1` was verified exact (`combatTalentWeaponDamage(t, 0.65,
1.395)` printed as `%d%%` at `brutality.lua:79,118-123`: `65|139.5` is exact),
and `T_WAVE_OF_POWER:1` keeps its approved documented carrier
(`celestial/combat.lua:128,133,137`, `wiki-templates.md:322-331`).  Genuine
`ctwd` formulas now use percentage-form parameters with the exact structural
factor visible; the `100` unit factor folds into the parameters.  Reviewed
correlated rows are in `wiki.SOURCE_REVIEWED_NOTATION_CARRIERS`, guarded by
exact slot id, raw status, call function, recorded arguments, and transform
chain.  Foreign ids, arguments, transforms, and reasons fall through to the
existing fail-closed paths.  No new template was added.

Review found that `11` of the `22` rows were false `ctwd` correlations: the
displayed slot is not a `combatTalentWeaponDamage` formula, despite the
renderer fitting the recorded call.  Those rows were routed to their exact
source-backed static literal, reviewed variable, or existing `cts` formula
rather than being folded into a different `ctwd` argument pair:

| Slot | Final status (delta) | Disposition and source |
| --- | --- | --- |
| `T_BLINDSIDE:1` | `ok` | `({{ctwd|70|190}} * 0.3)` from `combatTalentWeaponDamage(t, 0.7, 1.9) * 30` (`cursed/strife.lua:274-277`). |
| `T_CALLED_SHOTS:2` | `ok` | `({{ctwd|40|100}} * 0.25)` from `dam * 0.25` where `dam = combatTalentWeaponDamage(t, 0.4, 1) * 100` (`techniques/archery.lua:593-595,654-660`). |
| `T_CONCUSSIVE_PUNCH:1` | `variable` (`ok→variable`) | Radius is `1 + getCombo()`; `getCombo` reads active combo points and baseline has no combo (`techniques/finishing-moves.lua:94,124-128`; `class/interface/Combat.lua:2742-2748`). Text `1 + active combo points`; note outside `desc=`. |
| `T_DEATH_DANCE_ASSAULT:0` | `literal` (`ok→literal`) | Radius is the constant `radius = 2` (`techniques/2h-assault.lua:122,158-160`), not rounded `ctwd`. |
| `T_DEMON_SEED_METEOR_SLAM:0` | `literal` (`ok→literal`) | Radius is the constant `radius = 2` (`corruptions/demon-seeds.lua:1065,1137-1140`), not rounded `ctwd`. |
| `T_FIERY_GRASP:1` | `ok` (unchanged) | Source `100 * combatTalentWeaponDamage(t, 0.65, 1.395)` gives exact `{{ctwd|65|139.5}}` (`corruptions/brutality.lua:79,118-123`). |
| `T_FUMIGATE:1` | `variable` (`ok→variable`) | Radius is `getTalentRadius(t) = steamgun_range = archery_range(self)`, equipment-dependent and `1` with no weapon (`steam/chemical-warfare.lua:139,208-214`; `class/interface/Archery.lua:42-53`). Text `equal to your equipped steamgun's range`; note outside `desc=`. |
| `T_HAYMAKER:1` | `ok` | `({{ctwd|120|300}} * 2)` from `maxDamage = getDamage * 100 * 2` (`techniques/finishing-moves.lua:214,257-265`). |
| `T_LIGHTNING_WEB:3` | `variable` (`ok→variable`) | Second value is `combatShieldBlock() * combatTalentLimit(t, 100, 15, 50) / 100`, shield-block dependent (`steam/magnetism.lua:274,298-307`; `class/interface/Combat.lua:2575-2600`). Text `a shield-block-dependent value`; note outside `desc=`. |
| `T_OFFHAND_JAB:1` | `ok` | `({{ctwd|100|150}} * 1.25)` from `dam * 1.25` where `dam = combatTalentWeaponDamage(t, 1, 1.5) * 100` (`techniques/dualweapon.lua:167,203-208`). |
| `T_PIERCING_TENTACLE:0` | `literal` (`ok→literal`) | Engine info calls `self:getTalentRange(self, t)`, passing the actor as the talent so `getTalentRange` returns its default `1`; the intended `range` getter is `floor(combatTalentLimit(t, 7, 3, 6))` (`demented/writhing-body.lua:130,164-168`; `engine/interface/ActorTalents.lua:1049-1053`). Literal `1` matches recorded engine output. |
| `T_PINCER_STRIKE:0` | `ok` | `({{ctwd|40|100}} * 2)` from `dam * 2` where `dam = combatTalentWeaponDamage(t, 0.4, 1) * 100` (`steam/mecharachnid.lua:832,857-862`). |
| `T_PSY_WORM:2` | `literal` (`ok→literal`) | `getPsi` returns the constant `1` (`steam/dread.lua:138,148-153`), not rounded `ctwd`. |
| `T_SKIRMISHER_BASH_AND_SMASH:1` | `literal` (`ok→literal`) | `getDist` returns `3` at talent level 3+ else `2` (`techniques/buckler-training.lua:89-95,163-168`), not scaled `ctwd`. Literal `Talent Level >= 3 ? 3 : 2`. |
| `T_STEAMGUN_TURRET:2` | `variable` (P11-2) | Kept unchanged as the P11-2 reviewed variable row (`steam/turrets.lua:240-242`). |
| `T_TENDRILS_ERUPTION:0` | `literal` (`ok→literal`) | Radius is the constant `radius = 3` (`demented/tentacles.lua:180,227-235`), not ceiled `ctwd`. |
| `T_TENDRILS_ERUPTION:4` | `ok` | `({{ctwd|180|300}} * 1.5)` from `getDamageTentacle * 1.5 * 100` (`demented/tentacles.lua:185,227-235`). |
| `T_TINKER_SAW_SHELL:1` | `ok` | `({{ctwd|50|300}} * 0.5)` from `50 * getMultiple` where `getMultiple = combatTalentWeaponDamage(t, 0.5, 3)` (`steam/other.lua:1554,1563-1567`). |
| `T_UPPERCUT:1` | `ok` | Stun duration is `2 + ceil(combatTalentScale(t, 1, 5) * 0.25)` at combo 0 (`techniques/finishing-moves.lua:36,64-71`); replaced false `ctwd` fit with `2 + ceil({{cts|1|5}} * 0.25)`. |
| `T_VOLLEY:2` | `ok` | `({{ctwd|60|140}} * 0.75)` from `dam * 0.75` where `dam = combatTalentWeaponDamage(t, 0.6, 1.4) * 100` (`techniques/archery.lua:509-511,572-577`). |
| `T_WARBORN:2` | `literal` (`ok→literal`) | `getDuration` returns constant `3` (`addons/tome-cults/tome-cults/data/talents/misc/races.lua:341,361-364`), not ceiled `ctwd`. |
| `T_WAVE_OF_POWER:1` | `ok` (unchanged) | Approved carrier `{{ctwd|90|200}} * {{ctl|1|0.4|0.65}}` (`celestial/combat.lua:128,133,137`; `wiki-templates.md:322-331`). |

The `14` unparenthesized percent occurrences and `T_GOLEM_MOLTEN_SKIN` unit
case were normalized to visible parentheses before the unit/percent sign while
keeping the existing arithmetic and source provenance.  Existing templates and
carriers were left intact; template-bearing arithmetic such as
`T_SPELLCRAFT:0` (`100 * min(...)%`), `T_GOLEM_MOLTEN_SKIN:2`
(`30 + {{ctspd|12|60}}%`), and `{{cts}}`/`{{ctspd}}` carriers were not among
the `14` pure-arithmetic occurrences and remain unchanged.

| Slot | Final text |
| --- | --- |
| `T_ALCHEMIST_PROTECTION:0` | `(20 * Raw Talent Level)` (`spells/explosives.lua:164-168`) |
| `T_BELLOWING_ROAR:1` | `(6 * Talent Level + 20)` (`gifts/fire-drake.lua:116-122`) |
| `T_CONGEAL_TIME:0` | `(8 * Talent Level)` (`spells/temporal.lua:34-35,47-51`) |
| `T_DETONATE:11` | `(7.7 * Talent Level + 15)` (`gifts/summon-augmentation.lua:79,109-124`) |
| `T_DISPLACEMENT_SHIELD:0` | `(5 * Talent Level + 40)` (`spells/conveyance.lua:296,312-320`) |
| `T_FORCE_SHIELD:0` | `(100 - 6 * Raw Talent Level)` (`tome-possessors/data/talents/psionic/psychic-blows.lua:208,238-242`) |
| `T_HURRICANE:0` | `(5 * Talent Level + 30)` (`spells/storm.lua:115,135-144`) |
| `T_PROBABILITY_TRAVEL:1` | `(450 - 50 * Raw Talent Level)` (`spells/conveyance.lua:347-353`) |
| `T_SPELLCRAFT:1` | `(20 * Raw Talent Level)` (`spells/meta.lua:128,142-148`) |
| `T_TEMPEST:2` | `(9 * Talent Level)` (`spells/storm.lua:159,182-188`) |
| `T_TEMPEST:3` | `(4.5 * Talent Level)` (`spells/storm.lua:159,182-188`) |
| `T_UTTERCOLD:2` | `(20 * Raw Talent Level)` (`spells/ice.lua:172,199-205`) |
| `T_VILE_POISONS:0` | literal `(20 * Talent Level)` (`cunning/poisons.lua:285`) |
| `T_WILDFIRE:2` | `(14 * Talent Level)` (`spells/wildfire.lua:148,173-178`) |
| `T_GOLEM_MOLTEN_SKIN:1` | `(Talent Level + 5)` (`spells/golem.lua:403,423-428`) |

Bucket delta from the P11-2 closeout (source-reviewed false correlations moved
the affected slots to their exact literal/variable channels):

- Combined `3,763` = `3,263 ok / 53 no_annotation / 19 needs_manual / 0
  unsupported / 342 literal / 86 variable` (from P11-2: ok `3,273→3,263 (-10)`,
  literal `335→342 (+7)`, variable `83→86 (+3)`).
- Base `2,675` = `2,332 ok / 21 no_annotation / 19 needs_manual / 0
  unsupported / 243 literal / 60 variable` (from P11-2: ok `2,335→2,332 (-3)`,
  literal `241→243 (+2)`, variable `59→60 (+1)`).
- Mapped pagegen `1,303/1,303`; all-talent pagegen `1,437/1,488`; base
  pagegen `1,011/1,040` (all unchanged from P11-2).

Focused tests in `Phase11P3NotationNormalizationTests` verify all 22 `ctwd`
dispositions, all 14 percent cases plus `T_GOLEM_MOLTEN_SKIN`, the
`T_VILE_POISONS:0` literal, keep-row preservation, source citations, and
exact-id/shape/reason fail-closed behavior.  Full unit suite: `740` tests ran,
`3` skipped, OK.  No generated artifacts were tracked, no engine run occurred,
and no wiki page/prose edits or pushes were made.

## P11-4 outcome (2026-12-19)

P11-4 added the pure deterministic `wikitext.normalize_whitespace` helper
(`backend/talent_scaling/wikitext.py`) and calls it at the `pagegen._render`
description boundary, after placeholder substitution and the forbidden-sentinel
guard.  It normalizes CRLF/CR to LF, replaces tab runs with a single space,
strips leading/trailing horizontal whitespace per line, collapses
indentation-only lines to blank lines, collapses blank-line runs to one blank
line, and trims leading/trailing blank lines.  Raw recorded descriptions, slot
records, templates, placeholders, links, `<noinclude>`, `notes`,
`existing_notes`, prose spacing, and intentional paragraph breaks are preserved;
engine tags/entities remain untouched for P11-5.

Focused `Phase11P4WhitespaceNormalizationTests` cover idempotence,
determinism, line endings, tabbed/multi-blank-line examples, template/
placeholder/link/noinclude preservation, notes/existing-notes/record
immutability through `assemble_page`/`page_json`, markup deferral, and a
generated mapped-description whitespace scan.  Measured frozen `ts5-f6`
projections: combined `3,763` slots = `3,263 ok / 53 no_annotation / 19
needs_manual / 0 unsupported / 342 literal / 86 variable`; base `2,675` =
`2,332 ok / 21 no_annotation / 19 needs_manual / 0 unsupported / 243 literal /
60 variable`; mapped pagegen `1,303/1,303`; all pagegen `1,437/1,488`; base
pagegen `1,011/1,040`.  Mapped generated-desc scan: `0` tabs, `0` trailing
whitespace/space lines, `0` CRs, `0` blank-line runs, `0` non-idempotent
descriptions.  Unit suite: `747` tests OK, `3` skipped.  No tracked artifacts,
no engine run, no wiki/page edits, no push.

## P11-5 outcome (2026-12-19)

P11-5 extended `wikitext.py` with deterministic, idempotent
`normalize_markup`/`normalize_description` and switched `pagegen._render` to
it after placeholder substitution and the forbidden-sentinel guard.  Engine
`<p>` blocks become single-blank-line-separated paragraphs; `<ul>/<li>` lists
become `*`/`**` lines; observed entities `&hellip;`, `&mdash;`, `&lt;`,
`&gt;` decode to literal `…`, `—`, `<`, `>` before tag tokenization; paired
style/class spans become `{{color|#RRGGBB|...}}`, `''italic''`, `'''bold'''`
(nested safely); and any block with unbalanced span tags strips every span
wrapper without guessing a color or auto-closing formatting.  Unknown tags
such as decoded `<x>` stay literal text and `pagegen` re-checks the unresolved
`<x>`/placeholder guards after normalization.  Templates, placeholders, links,
`<noinclude>`, notes, `existing_notes`, raw records, and intentional paragraph
breaks are preserved; `normalize_whitespace` remains a pure P11-4 stage.
Tests pin before/after/idempotence for `T_SAVAGE_HUNTER`, `T_TAKE_A_BITE`,
`T_MECHANICAL`, `T_ELEMENTAL_DISCORD`, `T_DEFILING_TOUCH`, plus generic
markup/entity/nested-span/template cases.

Measured frozen `ts5-f6` projections: combined `3,763` slots = `3,263 ok / 53
no_annotation / 19 needs_manual / 0 unsupported / 342 literal / 86 variable`;
base `2,675` = `2,332 ok / 21 no_annotation / 19 needs_manual / 0 unsupported /
243 literal / 60 variable`; mapped pagegen `1,303/1,303`; all pagegen
`1,437/1,488`; base pagegen `1,011/1,040`.  Mapped generated-desc scan:
`0` raw `<p>/<span>/<ul>/<li>`, `0` known entities, `0` tabs/trailing spaces/
blank-line runs, `0` non-idempotent descriptions.  Full unit suite: `753`
tests OK, `3` skipped.  No tracked artifacts, no engine run, no wiki/page edits,
no push.
