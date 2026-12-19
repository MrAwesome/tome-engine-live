# Phase 11 plan: generated wiki output repair

Status: complete, closed 2026-12-19 in
[`phase11-report.md`](phase11-report.md). Created 2026-12-19. Follows phase 10
closed at `9566a3c` in [`phase10-report.md`](phase10-report.md). Base for all
phase-11 cards is the `talent-scaling-extraction` branch tip containing this
plan and board (on top of `9566a3c`).

Board: [`phase11-tasks.md`](phase11-tasks.md). Triage:
[`phase11-triage.md`](phase11-triage.md). Closeout:
[`phase11-report.md`](phase11-report.md). Unmapped backlog:
[`unmapped-backlog.md`](unmapped-backlog.md).

## Purpose

Phase 10 closed every mapped-page annotation: `1,303` mapped pages assemble,
all-talent pagegen is `1,437/1,488`, and the only remaining unresolved slots
are the `72` blockers on the `51` unmapped talents. A 30-page quick diff then
exposed output defects on mapped pages that pagegen cannot see: baseline
sentinel/state text leaks, incorrect expression-synthesis formulas, raw
fractional `ctwd` parameters, and engine HTML/whitespace leaking into
`desc=`.

Phase 11 repairs those mapped-page output defects before broad page-parity and
publication evaluation. It does not resume annotation for the unmapped
backlog, edit wiki pages, publish, add engines/templates, or rerun extraction.
The frozen `ts5-f6` rows remain the input; all checks are renderer/projection
tests over the pinned artifacts and local read-only wiki cache.

## Starting point

Private artifacts (gitignored):
`backend/talent_scaling/.artifacts/ts5-f6/{base-full,combined-full,overlay,base-export,combined-export}`.
Combined `phase1.jsonl` hash `79a92e66…b11e`, base hash `9209a05f…385c`.
Phase 11 adds a private current-renderer snapshot under
`/tmp/opencode/phase11-current-export` (not committed) and the quick diff
`/tmp/opencode/quick-talents-wiki.diff`.

| Measure | Phase-10 end |
| --- | ---: |
| Mapped pages assembling | 1,303 / 1,303 |
| All-talent pagegen | 1,437 / 1,488 |
| Combined slots | 3,763 = 3274 ok / 53 no_annotation / 19 needs_manual / 0 unsupported / 335 literal / 82 variable |
| Base slots | 2,675 = 2335 ok / 21 no_annotation / 19 needs_manual / 0 unsupported / 241 literal / 59 variable |
| Base pagegen | 1,011 / 1,040 |
| Unmapped failing backlog | 51 talents / 72 blockers ([`unmapped-backlog.md`](unmapped-backlog.md)) |

Quick-diff diagnostics over the `1,303` mapped pages (current renderer, not
committed scanner output):

| Defect class | Measured scope | Observed examples |
| --- | ---: | --- |
| Baseline `error!` text leak | 1 page | `T_BLOCK` `Current Bonuses:  error!` (`misc/objects.lua:294,344`) |
| Baseline `None` current-state text | 11 pages / 11 static text slots | `T_CONTINGENCY`, `T_EMPOWER`, `T_EXTENSION`, `T_GRAND_ORATION`, `T_MATRIX`, `T_QUICKEN`, `T_REVELATION`, `T_TWIST_FATE`, `T_TWOFOLD_CURSE`, `T_WARD`, `T_DEFILING_TOUCH` |
| Expression-synthesized slots | 274 slots / 201 talents (all `evidence.expression` rows) | confirmed bad: `T_STEAMGUN_TURRET:2`, `T_WAR_HOUND:1/2`, `T_MINOTAUR:1/3`, `T_SPIDER:1` |
| Non-canonical `ctwd` fragments | 22 of 257 `ctwd` slots | `T_HAYMAKER:1`, `T_STEAMGUN_TURRET:2`, fractional/unfolded rows |
| Unparenthesized arithmetic before `%` | 14 occurrences / 13 pages | `T_TEMPEST:2/3`, `T_BELLOWING_ROAR:1`, `T_FORCE_SHIELD:0` |
| Whitespace noise | 928 pages with tabs; 54 pages with blank-line runs | engine continuation tabs and blank indentation |
| Raw engine HTML | 130 pages `<p>`; 86 pages `<span>`; 17 pages `<ul>/<li>`; 21 pages entities | `T_SAVAGE_HUNTER`, `T_MECHANICAL`, `T_ELEMENTAL_DISCORD`, `T_DEFILING_TOUCH` |

The 30-page quick diff changed `28/30` pages; many of those changes are stale
cached-page/source-version differences, not defects. Triage separates expected
stale changes from the repair classes above.

## Scope

In scope:

- baseline sentinel/state text handling for exact mapped-text rows exposed by
  the quick diff (`T_BLOCK` `error!`; review the `11` `None` current-state
  rows);
- source-faithful expression handling for the six confirmed formula defects,
  plus a regression guard against fits that only coincide on reference-grid
  endpoints;
- `ctwd` percentage-parameter and arithmetic-notation normalization for the
  reviewed candidates, keeping exact math/source provenance;
- deterministic whitespace and engine-markup normalization at the wiki
  description boundary (`pagegen`/helper), converting only markup/whitespace,
  not rewriting prose;
- unit tests, private before/after diff evidence, full unit suite, and
  combined/base projection checks;
- `phase11-report.md` and documentation closeout.

Out of scope:

- the 51 unmapped failing talents in
  [`unmapped-backlog.md`](unmapped-backlog.md) (no page mapping/creation
  decision; keep tracked, do not annotate);
- wiki edits, publication, pushes, new wiki templates, or template changes
  (`Template:Trap` still blocks publication);
- engine extraction reruns or changes to frozen `ts5-f6` artifacts;
- arbitrary prose rewriting, English copyediting, or changing formulas that
  are not tied to a reviewed defect;
- broad page-parity/formula-review backlog beyond the classes in this plan.

## Decisions and rules

- **D1 — Keep the unmapped backlog out of scope but tracked.**
  [`unmapped-backlog.md`](unmapped-backlog.md) lists every one of the `51`
  talents and `72` blockers, the cluster/reason counts, and the two title
  collisions. No annotations, page inference, or page creation in phase 11.
- **D2 — No baseline sentinel/state text leaks.** `T_BLOCK:1` must not emit
  `Current Bonuses:  error!`; the no-shield baseline from
  `game/modules/tome/data/talents/misc/objects.lua:277-345` is a conditional
  artifact. Replace it with reviewed variable/baseline text plus a preserved
  note (source citation), not an editorially invented formula. Review the `11`
  `None` current-state rows: convert to reviewed variable text/note when the
  value is live state; otherwise record why baseline `None` is intentional.
  Add a generated-desc guard/test forbidding `error!`.
- **D3 — Source-faithful formulas outrank grid-simple fits.**
  - `T_STEAMGUN_TURRET:2` is `self:getTalentLevel(self.T_DEPLOY_TURRET)` printed
    as `%0.2f` (`game/addons/tome-orcs/tome-orcs/data/talents/steam/turrets.lua:240-242`),
    not `10 * {{ctwd|1|1.5}} - 10`. Emit reviewed variable text
    (`a Deploy Turret-level-dependent amount of` before `Steamgun Mastery`) plus
    an exact note citing the source and baseline `0.00`/reference `5.00`
    behavior. Expected status move: `ok → variable` (`ok 3274→3273`,
    `variable 82→83`).
  - Restore source call argument/coefficient forms for
    `T_WAR_HOUND:1/2`, `T_MINOTAUR:1/3`, and `T_SPIDER:1`:
    `{{cts|0.2|1|0.75}}` stays inside the Mindpower term with coefficient
    `2`/`1`/`2.1`/`1.8`/`2`, not rescaled into `{{cts|2|10|0.75}}` with
    `0.2`/`0.1`/`0.18` (source lines
    `gifts/summon-melee.lua:114-115,343-344` and
    `gifts/summon-utility.lua:255`).
  - Add a regression guard for the false-fit shape: an expression fit that
    only matches endpoint/reference contexts or reassigns arguments/coefficients
    into a different `combatTalentScale` call cannot emit `ok`; it must fail
    closed or use an exact reviewed row. Existing expression slots outside
    the reviewed rows remain unchanged unless the same proof applies.
- **D4 — Template notation is percentage-style and unambiguous.**
  `ctwd` parameters use the wiki percentage convention (`{{ctwd|100|150}}`,
  not raw `1|1.5` where a percentage is displayed); fold exact unit factors
  where documented, keep structural factors visible, and never emit raw
  fractional `ctwd` arguments mixed with `* 200`/`* 100` without review.
  Multi-token arithmetic attached to `%`/units gets parentheses (for example
  `(9 * Talent Level)%`, not `9 * Talent Level%`). Existing approved carrier
  `T_WAVE_OF_POWER:1` stays unchanged. Every reviewed `ctwd` row gets a
  source/formula test; no new template.
- **D5 — Normalize engine markup/whitespace at the wiki boundary only.**
  Normalize generated `desc=` in `pagegen` (or a pure helper called there),
  leaving raw recorded descriptions and slot/notes data untouched. Safe
  transformations:
  - normalize line endings, remove leading/trailing tabs per line, trim
    trailing spaces, collapse indentation-only lines; preserve intentional
    paragraph separation with single blank lines;
  - convert engine `<p>...</p>` blocks to paragraph breaks; convert
    `<ul>/<li>` blocks to wiki `*` lists; decode known HTML entities
    (`&hellip;`, `&mdash;`, `&lt;`, `&gt;`) and keep template text intact;
  - normalize paired engine style spans: italic spans to `''...''`, bold spans
    to `'''...'''`, color spans to existing `{{color|#RRGGBB|...}}` (or
    existing named color syntax where applicable); strip wrapper spans;
  - never touch template calls, placeholders, notes, `<noinclude>`, or wiki
    links; do not add new templates; no prose diffing.
  Formatting helpers must be deterministic and idempotent; tests pin before/
  after examples.
- **D6 — Exact-only fail-closed preservation.** Guards stay exact-id and
  reason-shaped; foreign call shapes and foreign reasons fail closed. Notes stay
  in `notes`/`existing_notes`, never `desc=`. No generated artifacts tracked,
  no wiki page edits, no push, no engine run. Provisional expected buckets were
  combined `3,763` = `3,273 ok / 53 no_annotation / 19 needs_manual / 0
  unsupported / 335 literal / 83 variable` and base `2,675` = `2,335 ok / 21
  no_annotation / 19 needs_manual / 0 unsupported / 241 literal / 59 variable`.
  **Measured final actuals:** combined `3,763` = `3,263 ok / 53 no_annotation /
  19 needs_manual / 0 unsupported / 342 literal / 86 variable`; base `2,675` =
  `2,332 ok / 21 no_annotation / 19 needs_manual / 0 unsupported / 243 literal
  / 60 variable`. Reviewed delta vs phase 10: combined `ok -11`, `literal +7`,
  `variable +4`; base `ok -3`, `literal +2`, `variable +1` (P11-2
  `T_STEAMGUN_TURRET:2` `ok→variable`; P11-3 source-faithful false-correlation
  reclassifications). See [`phase11-report.md`](phase11-report.md).

## Cards and target deltas

| Card | Work | Primary write set | Expected outcome |
| --- | --- | --- | --- |
| P11-1 | Baseline text/state leak repair: `T_BLOCK:1` `error!`; review the 11 `None` state rows; sentinel guard/tests | `export.py`, `wiki.py`, tests | no `error!` in mapped desc; 12 static text rows reviewed, 11 converted (`T_BLOCK:1` `error!` + ten live-state `None`), `T_WARD:0` baseline `None` intentionally kept; buckets unchanged |
| P11-2 | Source-faithful formulas + false-fit guard: `T_STEAMGUN_TURRET:2` variable row; 5 summon formula fixes; regression tests | `expr.py`, `wiki.py`, tests | `ok 3274→3273`, `variable 82→83`; other buckets unchanged; base directories unchanged |
| P11-3 | `ctwd`/formula notation normalization: 22 non-canonical ctwd rows + 14 unparenthesized percent cases; source-guarded explicit fixes/tests | `wiki.py`, `expr.py`, `record.py`, tests | reviewed rows emitted in percentage/clean notation; measured combined `ok -10`, `literal +7`, `variable +3`, base `ok -3`, `literal +2`, `variable +1` |
| P11-4 | Whitespace normalization at pagegen boundary: line endings, tabs, trailing spaces, indentation/blank-line runs, paragraph spacing | `pagegen.py`, new helper if needed, tests | whitespace scan clean; descriptions deterministic/idempotent; buckets unchanged |
| P11-5 | Engine markup normalization: paragraphs, lists, entities, style spans/colors to existing wiki syntax; preserve templates/placeholders/notes | `pagegen.py`, new helper if needed, tests | raw `<p>/<span>/<ul>/<li>` and known entities gone; formatting tests pass; buckets unchanged |
| P11-6 | QA, before/after snapshots, full unit suite, combined/base projections, `phase11-report.md`, docs closeout | phase-11 docs + accepted helper docs | measured combined `3,263 ok / 53 no_annotation / 19 needs_manual / 0 unsupported / 342 literal / 86 variable`; base `2,332 / 21 / 19 / 0 / 243 / 60`; mapped pagegen `1,303/1,303`; all pagegen `1,437/1,488`; base pagegen `1,011/1,040` |

All cards edit `backend/test_talent_scaling.py` or share the rendering pipeline,
so execute serially in the order above. No card edits the frozen artifacts,
wiki cache, frontend/shared runtime files, or the pinned `tome-1.7.6` tree.
P11-4/P11-5 may introduce one pure helper module once its name is fixed by the
first helper card; the later card reuses it rather than adding a second helper.
`export.py`/`pagegen.py` changes must preserve `assemble_page`/`page_json`
contracts and notes separation.

## Measurement path

No engine run. Build the current combined export from frozen rows, render all
mapped pages, run normalization/defect scans, and diff the sample. At card
closeout run the full unit suite and combined/base projections.

```sh
python3 -m unittest discover -s backend -p 'test_talent_scaling.py'
```

Private current snapshot:

```sh
python3 - <<'PY'
import json, sys
from pathlib import Path
sys.path.insert(0, "backend")
from talent_scaling import export
from talent_scaling import pagegen

art = Path("backend/talent_scaling/.artifacts/ts5-f6")
out = Path("/tmp/opencode/phase11-current-export")
rows = export.load_rows(art / "combined-full")
ids = [str(r["talent_id"]) for r in rows if r.get("status") in ("rendered", "rendered_partial")]
payload = export.build_export(rows, ids, source_root=art / "overlay")
export.write_export(payload, out)
# pagegen.render_description(rec, payload["slots"]) for every mapped cache id
PY
```

The QA scan should assert:
- `error!` count in mapped descriptions is `0`;
- raw engine tags (`<p>`, `</p>`, `<span`, `</span>`, `<ul>`, `<li>`) and
  known entities are `0` in generated `desc=`;
- leading tabs / trailing spaces are `0`, and normalization is idempotent;
- combined/base slot buckets and pagegen counts match the expected targets
  above (or a documented reviewed delta);
- sample review produces `/tmp/opencode/phase11-quick-talents-wiki.diff`
  (30 stratified random pages, same seed `20261218` or a documented seed) for
  before/after comparison.

Closeout writes `phase11-report.md` with measured baseline, card outcomes,
actual decisions, defect counts before/after, tests, combined/base projections,
clean checks, and remaining backlog/parity work. Remaining work after phase 11:
`51` unmapped talents tracked in `unmapped-backlog.md`; broad page
parity/formula-review backlog and `Template:Trap` publication gate remain
separate; residual pre-existing `T_DUCK_AND_DODGE:0` percent-adjacent
arithmetic remains unfixed and is recorded as a follow-up. No engine run, no
wiki edit, no push, no tracked artifacts. No next phase board is active.
