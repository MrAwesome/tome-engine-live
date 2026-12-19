# Phase 11 triage: generated wiki output repair

Status: active; source triage for the phase-11 cards. Computed read-only from
the frozen phase-10 `ts5-f6` artifacts and the local read-only wiki cache at
`/home/glenn/code/tome-wiki-updates/talents` (commit `8a2b5aa4`). No wiki page,
engine run, tracked artifact, or source tree was changed.

Plan: [`phase11-plan.md`](phase11-plan.md). Board:
[`phase11-tasks.md`](phase11-tasks.md). Unmapped backlog:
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

## P11-6: verification targets

- `1,303/1,303` mapped pages assemble; all-talent pagegen `1,437/1,488`.
- Combined slots `3,763` = `3,273 ok / 53 no_annotation / 19 needs_manual / 0
  unsupported / 335 literal / 83 variable` (P11-2 moves
  `T_STEAMGUN_TURRET:2` `ok→variable`; no other bucket movement).
- Base slots `2,675` = `2,335 ok / 21 no_annotation / 19 needs_manual / 0
  unsupported / 241 literal / 59 variable`; base pagegen `1,011/1,040`.
- No `error!` in mapped descriptions; raw engine tags/entities and whitespace
  scans meet targets; reviewed `ctwd` rows empty or explicitly approved;
  expression/source regression tests pass.
- Private before/after diff at `/tmp/opencode/phase11-quick-talents-wiki.diff`
  for the same 30-page sample; no tracked artifacts, no wiki edits, no push,
  pinned `tome-1.7.6` clean at `624a67329f`.

## P11-1 outcome (2026-12-19)

P11-1 reviewed all `12` static text rows from the table above. `11` live-state
rows now use exact-id/baseline-guarded reviewed text in
`wiki.SOURCE_REVIEWED_TEXT`; the reviewed text replaces the format argument and
the source note stays in slot `notes` (outside `desc=`) through `export.py`
(`text_slots` on the talent record) and `pagegen.py`. Reviewed text records are
not added to the numeric `slots` buckets, so combined/base bucket counts are
unchanged. `pagegen.py` now fails closed if any generated description still
contains the `error!` sentinel. `T_WARD:0` keeps its baseline `None` because no
active wards is the legitimate default (`game/modules/tome/data/talents/misc/objects.lua:225-233`).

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
