# Phase 12 triage: generated-output follow-up polish

Status: complete, closed 2026-12-20. Source triage for phase-12 cards;
computed read-only from the frozen phase-11 `ts5-f6` artifacts, the private
`/tmp/opencode/phase11-current-export` snapshot, and the pinned read-only wiki
cache commit `8a2b5aa4` extracted to
`/tmp/opencode/phase12-wiki-cache-8a2b5aa4/talents` (the working cache
`/home/glenn/code/tome-wiki-updates` was dirty and later advanced externally
to `80b40850`; it was never modified, reset, or cleaned). No wiki page, engine
run, tracked artifact, or source tree was changed.

Plan: [`phase12-plan.md`](phase12-plan.md). Board:
[`phase12-tasks.md`](phase12-tasks.md). Report:
[`phase12-report.md`](phase12-report.md). Unmapped backlog:
[`unmapped-backlog.md`](unmapped-backlog.md).

## Baseline

| Measure | Phase-11 final / phase-12 start |
| --- | ---: |
| Mapped pages assembling | 1,303 / 1,303 |
| All-talent pagegen | 1,437 / 1,488 |
| Combined slots | 3,763 = 3263 ok / 53 no_annotation / 19 needs_manual / 0 unsupported / 342 literal / 86 variable |
| Base slots | 2,675 = 2332 ok / 21 no_annotation / 19 needs_manual / 0 unsupported / 243 literal / 60 variable |
| Base pagegen | 1,011 / 1,040 |
| Quick diff sample (`seed=20261218`, 10 each 1.7.6/no-version/outdated) | 30 pages: 28 changed, 2 unchanged |
| Unmapped failing backlog | 51 talents / 72 blockers |

## Defect classes and routes

| Class | Measured scope | Route | Card |
| --- | ---: | --- | ---: |
| Single-newline collapse | `984/1,303` generated mapped pages have adjacent nonblank lines; `768` cached pages have paragraph/`<br />` separation where generated has no blank line | Convert nonblank line boundaries to visible wiki separation at the pagegen/wiki boundary; preserve templates/placeholders/notes/paragraphs | P12-1 |
| Loose template-bearing arithmetic before `%`/`points` | `40` mapped slots / `34` pages (`32` `%` + `8` `points`), plus reviewed `T_MEDITATION:0/1` | Parenthesize exact existing arithmetic with exact-id/shape/reason guards; preserve math/status/provenance | P12-2 |
| Phase-11 residual unparenthesized arithmetic | `T_DUCK_AND_DODGE:0` `15 - Raw Talent Level%` | Include in the same exact reviewed notation repair | P12-2 |
| Italic pseudo-lists | `104` `''* item''` occurrences / `6` mapped pages | Convert paragraphs to contiguous wiki bullet list lines `* ''item''`; preserve item content/templates/notes | P12-3 |

Counts overlap (one page can contain several classes).

## P12-1: single-newline paragraph/line-break collapse

Engine source description templates commonly use newline + indentation
(`\n\t\t`) between sentences/paragraphs; P11-4 replaced tab runs with a space
and stripped indentation, leaving `\n`. P11-5 converted explicit `<p>` blocks
to blank lines, but did not normalize plain `\n` boundaries. In MediaWiki a
single newline inside `desc=` is whitespace, not a paragraph or line break;
cached wiki pages use blank lines or explicit `<br />` where visible
separation is required.

Observed quick-diff witness rows:

| Page | Generated now | Cached/expected visible behavior |
| --- | --- | --- |
| `T_BLOCK` | first four sentences separated by single `\n`; only `Current Bonuses` has a blank line | cached page uses `<br />` between sentence lines and blank line before later content |
| `T_GOLEM_MOLTEN_SKIN` | five paragraphs separated by single `\n` | cached page uses blank lines between paragraphs |
| `T_KINETIC_SHIELD` | four paragraphs separated by single `\n` | cached page uses blank lines |
| `T_MEDITATION` | five paragraphs separated by single `\n` | cached page uses blank lines |
| `T_FACELESS` | two paragraphs separated by single `\n` | cached page uses blank line |
| `T_WAR_HOUND` | description/stat lines separated by single `\n` | cached page uses blank lines between paragraphs |

Measured over generated mapped descriptions: `984/1303` contain at least one
adjacent nonblank line (`lines[i]` and `lines[i+1]` both nonempty);
`768/1303` have cached paragraph (`\n\n`) or `<br>` separation while the
generated description has no `\n\n`. This is a rendering defect, not a prose
error; no prose edits.

Target invariant for P12-1: generated mapped `desc=` has `0` adjacent nonblank
lines (or explicit reviewed exceptions), remains deterministic/idempotent,
preserves intentional blank-line paragraphs, existing raw `<p>/<span>/<ul>/
<li>` and entity scan results remain `0`, and templates/placeholders/links/
notes remain untouched. Update P11-4/P11-5 fixtures/tests where the old
single-newline expectation was the defect.

## P12-2: loose template-bearing arithmetic before `%`/`points`

All `40` measured rows currently have status `ok`. Parenthesize the existing
arithmetic expression without changing operands or template calls, for
example `(30 + {{ctspd|12|60}})%` and `(100 - {{ctmd|40|50}}) points`.
`T_HAYMAKER:2/3` use `{{cl|...}} * 100` before `%`, so the reviewed fix is
`({{cl|...}} * 100)%` unless source verification finds an equivalent exact
form; do not change the `cl` arguments. `T_DUCK_AND_DODGE:0` is pure arithmetic
and becomes `(15 - Raw Talent Level)%`.

`%` rows (`32` slots; includes `T_DUCK` and `T_HAYMAKER:2/3`):

`T_ALLOYED_MUNITIONS:6`, `T_BURNING_SACRIFICE:1`, `T_CATALEPSY:2`,
`T_CLARITY:1`, `T_DUAL_WEAPON_MASTERY:0`, `T_DUCK_AND_DODGE:0`,
`T_ENTROPIC_GIFT:0`, `T_EXOTIC_MUNITIONS:4`, `T_FRANTIC_SUMMONING:0`,
`T_GOLEM_MOLTEN_SKIN:2`, `T_HAYMAKER:2`, `T_HAYMAKER:3`, `T_LOCK_ON:0`,
`T_MEDITATION:2`, `T_MIND_INJECTION:0`, `T_PHANTASMAL_SHIELD:0`,
`T_PHASE_PULSE:1`, `T_PREMONITION:0`, `T_REPROACH:2`,
`T_RESONANT_FOCUS:0`, `T_SAWWHEELS:0`, `T_SET_UP:2`, `T_SKATE:1`,
`T_SKIRMISHER:0`, `T_SLIME_SPIT:2`, `T_STEADY_SHOT:1`, `T_THICK_FUR:0`,
`T_THICK_FUR:1`, `T_THROWING_KNIVES:14`, `T_TRICK_SHOT:2`,
`T_TRICK_SHOT:4`, `T_WARDEN_S_CALL:1`.

`points` rows (`8` slots):

`T_ARROW_THREADING:0`, `T_CHARGED_SHIELD:2`, `T_CHARGED_SHIELD:3`,
`T_DART_LAUNCHER:1`, `T_KINETIC_SHIELD:2`, `T_KINETIC_SHIELD:3`,
`T_THERMAL_SHIELD:2`, `T_THERMAL_SHIELD:3`.

Additional reviewed siblings on the already-included `T_MEDITATION` page:
`T_MEDITATION:0` (`0.1 * {{ctmd|20|120}} + 2` before `per turn`) and
`T_MEDITATION:1` (`5 + {{ctmd|10|40}}` before comma) get visible parentheses
under the same exact guards. No other loose-arithmetic rows are in P12-2 scope
unless the generalized scan shows an unreviewed hit on one of these two pages;
record any extra reviewed row in this triage.

## P12-3: italic pseudo-list normalization

The six affected mapped pages contain repeated paragraphs:

```text
''* Air Recycler''

''* Back Support''
```

Engine source shape is `<p><span style="font-style: italic"><span
class="tstr-font-italic">* Air Recycler</span></span></p>` (not `<ul>/<li>`),
so P11-5 converted paragraphs/spans but left literal `*` inside italic.
These are list entries: emit contiguous wiki list lines with italic item text:

```text
* ''Air Recycler''
* ''Back Support''
```

Affected pages and measured occurrences: `T_SMITH` (25), `T_EXPLOSIVES`
(19), `T_THERAPEUTICS` (17), `T_ELECTRICITY` (16), `T_MECHANICAL` (14),
`T_CHEMISTRY` (13); total `104`. Preserve item order/text, templates
(`{{t}}`, links, entities), paragraph separation before/after the list, and
notes. Target scan: `0` `''* ` pseudo-list hits; lists are contiguous wiki
bullet lines and idempotent.

## Phase-11 scan gap

Phase-11 QA scanned only raw engine tags/entities/whitespace and
`PERCENT_ARITH_RES` for literal `Talent Level` arithmetic. It did not test:

- adjacent nonblank lines in generated descriptions against MediaWiki
  semantics;
- template-bearing or pure arithmetic before `%`/`points` after a slot
  placeholder;
- italic `* ` pseudo-list paragraphs.

Phase-12 QA must add generalized checks over all mapped generated descriptions
and report exact counts; use the fresh quick diff
`/tmp/opencode/phase12-quick-talents-wiki.diff` (same 30-page sample) as
supplementary evidence. No engine rerun, wiki edit, publication, push, new
template, or tracked artifact.

## P12-1 outcome (2026-12-19)

P12-1 extended the boundary-only `wikitext.normalize_whitespace` stage (called
by `normalize_description` from `pagegen._render`; no `pagegen.py` edit was
needed): adjacent nonblank lines separated by a single newline now become
blank-line paragraphs, while contiguous wiki list lines (`*`/`#`/`:`/`;`) and
an explicit trailing `<br>` keep their single newline.  Templates, links,
placeholders, and `<noinclude>` blocks are masked while splitting lines so
multiline constructs are restored verbatim; existing blank-line paragraphs,
whitespace/entity/markup normalization, idempotence, and deterministic output
are preserved.  Raw recorded descriptions, slot records, notes,
`existing_notes`, and frozen artifacts remain untouched.

Tests: `Phase12P1LineBreakNormalizationTests` covers `T_BLOCK`,
`T_GOLEM_MOLTEN_SKIN`, `T_KINETIC_SHIELD`, `T_MEDITATION`, `T_FACELESS`,
`T_WAR_HOUND`, list/`<br>` preservation, multiline protected constructs,
notes/existing-notes/record immutability, and P11-5 pinned outputs; old P11-4
single-newline expectations (plus three earlier pagegen expectations) were
updated.  Full suite: `934` tests OK, `6` skipped.  Read-only frozen `ts5-f6`
projection/pagegen check confirms D6: combined `3,763 = 3263 ok / 53
no_annotation / 19 needs_manual / 0 unsupported / 342 literal / 86 variable`,
all pagegen `1,437/1,488`; base `2,675 = 2332 ok / 21 no_annotation / 19
needs_manual / 0 unsupported / 243 literal / 60 variable`, base pagegen
`1,011/1,040`; mapped pagegen `1,303/1,303`.  Mapped generated-desc scan:
`0` adjacent-nonblank defect pages (`16` pages have only contiguous list lines;
`0` nonlist adjacent pages), `0` tabs/CR/blank-line runs/raw tags/known
entities/placeholders/unresolved `<x>`/non-idempotent/outer/trailing/leading
whitespace; `1244` template pages, `88` note pages / `115` notes, `11`
`existing_notes` pages preserved.  No tracked artifacts, engine run, wiki/page
edit, or push.

## P12-2 outcome (2026-12-19)

P12-2 added exact-id/shape/reason-guarded parenthesization in `wiki.py` for all
`42` reviewed rows: the `40` measured loose-arithmetic slots (`32` `%`, `8`
`points`, including `T_DUCK_AND_DODGE:0` and `T_HAYMAKER:2/3`) plus reviewed
siblings `T_MEDITATION:0/1`.  `SOURCE_REVIEWED_LOOSE_PARENTHESES` checks raw
slot status, call function/arguments (including unstable-argument shape for
`T_HAYMAKER`), transform chain, and the rendered fragment/template/args/
rounding; foreign ids, shapes, and sampled reasons fail closed unchanged.
Only the rendered fragment gains outer parentheses; arithmetic, template
arguments, rounding, source/evidence/notes, and `ok` status are preserved.
The wrapper runs on `render_slot` results and after `verify_expression`/
`verify_x_expression`, covering the sampled expression rows.

Tests: 5 focused `Phase12P2LooseArithmeticParenthesesTests` cover all `42`
rows, source citations/provenance, parenthesized rendered descriptions,
fail-closed id/shape/reason mutations, and sampled verification integration;
the existing Haymaker carrier test expectation was updated for P12-2.  Full
suite: `939` tests OK, `6` skipped.  Read-only frozen `ts5-f6` projection
using `overlay` as `source_root` confirms D6 unchanged: combined
`3,763 = 3263 ok / 53 no_annotation / 19 needs_manual / 0 unsupported /
342 literal / 86 variable`; base `2,675 = 2332 ok / 21 no_annotation / 19
needs_manual / 0 unsupported / 243 literal / 60 variable`; mapped pagegen
`1,303/1,303`; all pagegen `1,437/1,488`; base pagegen `1,011/1,040`.
Combined vs phase-11 snapshot changes exactly the `42` reviewed fragments
(`(fragment)` wrapping only) with `0` non-fragment field/talent-record
changes; base wraps all `33` map rows present.  Mapped generated-desc
loose-arithmetic scan before `%`/`points` drops from `40` simple
number/template, template/number, and pure-arithmetic hits to `0`; the `35`
pre-existing complex multi-op/function/template-product expression rows are
unchanged and out of scope.  `T_MEDITATION:0/1` and `T_DUCK` render
parenthesized.  No tracked artifacts, engine run, wiki/page edit, or push.

## P12-3 outcome (2026-12-19)

P12-3 converts the six mapped pages' `104` italic `''* item''` pseudo-list
paragraphs into contiguous wiki bullet lines `* ''item''` at the pagegen/wiki
boundary only (`wikitext.py`): `normalize_markup` classifies an exact italic
wrapper whose content starts with `* ` (non-empty item, no newline) and merges
consecutive pseudo-list paragraph blocks with single newlines, while
`normalize_whitespace` applies the same conservative conversion to already
normalized legacy lines and coalesces blank-line-separated consecutive entries.
Item order/text, protected templates/placeholders/links/`<noinclude>` blocks,
known entity decoding, nested item styling, paragraph separation before/after
lists, notes, `existing_notes`, raw recorded descriptions, and slot records are
preserved; non-`* `, empty, bold-italic, and colored pseudo-list shapes fail
closed unchanged.  Output remains deterministic and idempotent.

Tests: `Phase12P3ItalicPseudoListNormalizationTests` pins all six pages' item
lists/counts (`T_MECHANICAL` 14, `T_CHEMISTRY` 13, `T_ELECTRICITY` 16,
`T_EXPLOSIVES` 19, `T_SMITH` 25, `T_THERAPEUTICS` 17; total `104`) through
`normalize_description` and `pagegen`, plus generic paragraph-separation/
template/entity/nested-markup/notes/existing-notes preservation, legacy-line
coalescing, idempotence, and fail-closed shapes; P11-5's pinned
`T_MECHANICAL` expected output was updated to the bullet list.  Full suite:
`943` tests OK, `6` skipped.  Read-only frozen `ts5-f6` projection using
`overlay` as `source_root` confirms D6 unchanged: combined
`3,763 = 3263 ok / 53 no_annotation / 19 needs_manual / 0 unsupported /
342 literal / 86 variable`; base `2,675 = 2332 ok / 21 no_annotation / 19
needs_manual / 0 unsupported / 243 literal / 60 variable`; mapped pagegen
`1,303/1,303`; all pagegen `1,437/1,488`; base pagegen `1,011/1,040`.
Mapped generated-desc scan: `0` `''* ` pseudo-list hits, `0` pages with
raw tags/known entities/tabs/CR/blank-runs/non-idempotence/placeholders/
unresolved `<x>`/edge whitespace; all six affected pages render contiguous
`* ''item''` blocks with paragraph separation before the list and preserved
templates/links; `1,244` mapped template/link pages unchanged in kind.  No
tracked artifacts, engine run, wiki/page edit, or push.
