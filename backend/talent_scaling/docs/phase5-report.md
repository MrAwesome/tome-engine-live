# Phase 5 closeout report

Status: formula/content work complete; publication not started. All 75 mapped
pages have a generated `desc=` and no unresolved cohort slot. The remaining
gaps are parity review, the `Template:Trap` dependency, and the out-of-scope
343-page cohort.

Board: [`phase5-tasks.md`](phase5-tasks.md). Plan:
[`phase5-formula-plan.md`](phase5-formula-plan.md). Slot routes:
[`phase5-triage.md`](phase5-triage.md).

## Final measured state

| Measure | Value |
| --- | ---: |
| Combined slots | 3,769 |
| Combined status | 3,178 ok / 472 no_annotation / 37 needs_manual / 13 unsupported / 57 literal / 12 variable |
| Base slots | 2,679 |
| Base status | 2,259 ok / 315 no_annotation / 36 needs_manual / 13 unsupported / 47 literal / 9 variable |
| 75-page cohort slots | 120 = 51 ok / 57 literal / 12 variable |
| 75-page pagegen | **75/75** |
| Cohort unresolved slots | 0 |

The base export is a strict subset of the combined export: 2,679/2,679 slots,
0 status or fragment differences, and 0 `ok` fragments containing `<x>`.

## Extraction runs

Both runs used `--detail full` on the final code and reported 0 failures.

| Scope | Command | Duration | Candidates | Rendered | Excluded | `phase1.jsonl` sha256 |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| Base | `extract_talent_scaling.py extract --all --detail full --tome-root /home/glenn/code/t-engine4-worktrees/tome-1.7.6 --out .artifacts/ts5-f6/base-full` | 151.6 s | 1,041 | 1,040 | 1 | `9209a05f1a20f84f856d9d89bb82715edcaf8673e66eb6cffd189c164e8f385c` |
| Combined | same plus `--addons --addons-source /home/glenn/code/t-engine4/game/addons --overlay-root .artifacts/ts5-f6/overlay` | 232.7 s | 1,489 | 1,488 | 1 | `79a92e66e60c819a3ecc8ef0a47ad55b5fa8ea9f0acbe268cd8bd3266da2b11e` |

Both hashes match the durable `ts5-post-f2b2` corpus exactly, so the extractor
output did not drift. The only base-subset text difference is
`T_STONE_FORTRESS` (the cults DLC adds a Drems sentence), the same known
DLC-text effect as the prior corpus. The pinned tree stayed clean at
`624a67329f` (`tome-1.7.6`).

Exports were built with the correct source roots: pinned tree for base,
`.artifacts/ts5-f6/overlay` for combined.

## Page generation

- `pagegen` assembles all 75 cohort pages, with deterministic note separation
  (F5). Generated `desc=` is byte-identical to the pre-F5 parent.
- Cohort split: 51 `ok`, 57 `literal`, 12 `variable`; no `no_annotation`,
  `needs_manual`, or `unsupported` slot remains on a cohort page.
- `/tmp/wikidiff.diff` refreshed: 75 page sections, 74 changed desc blocks, 1
  unchanged.

## Page-parity re-audit

Method: C3 comparison rules from
[`phase4-page-parity.md`](phase4-page-parity.md), with `trap` added to the
scaling family set. One cache page per talent id, ranked by `source_release`
then revision time. `<x>` is a wildcard; numeric equality tolerance 0.5%;
multi-template and no-template fragments are excluded shapes; page-only calls
are counted separately. No fitted or affine match is called correct.

| Measure | B4 audit | F6 audit |
| --- | ---: | ---: |
| Requested (talents with slots) | 1,442 | 1,442 |
| Mapped to a cache page | 1,286 | 1,286 |
| Unmapped / absent | 156 | 156 |
| Comparable pages | 1,201 | 1,231 |
| Excluded-shape-only pages | 10 | 14 |
| Pages with no `ok` slots | 75 | 41 |
| Zero-mismatch pages | 675 | 656 |
| Mismatch pages | 526 | 575 |
| Mismatch instances | 876 | 1,098 |
| Page-only calls | 49 | 317 |

Class totals for F6: `stale page` 137, `template-choice` 706,
`formula/engine` 40, `unknown-version numeric` 215. Of the 575 mismatch pages,
383 pages / 843 instances are updatable without further formula review; 192
pages / 255 instances need review (formula 40 + unknown-version 215). `trap`
contributes 14 instances, all `template-choice`; `trap` was previously outside
the family set.

The fall in zero-mismatch pages is expected: 75 formerly unannotated pages now
have comparable generated slots, and their cached pages are stale inputs that
this phase is going to replace. The number should not be read as a regression;
the parity audit compares the export against the *old* page text.

Sample scope (`sample-v1`, 92 ids): 89 mapped, 84 comparable, 2
excluded-shape-only, 3 with no `ok` slots, 27 zero-mismatch, 57 mismatch, 152
instances; classes 17 stale / 107 template-choice / 6 formula / 22
unknown-version.

## Notes migration

Generated `desc=` carries engine text only. `assemble_page`/`page_json` return a
deduplicated `notes` list from the slots actually used (first-appearance order,
key `(text, source_ref)`) and preserve an existing wiki `===Notes===` section
verbatim in `existing_notes`. The parser stops at the next heading, `<noinclude`,
or `[[Category:` footer. No prose diffing was performed. 12 pages gain notes
(13 records); no note text appears in `desc=`.

## Artifacts and hashes

Private, gitignored, under `backend/talent_scaling/.artifacts/ts5-f6/`:

| Artifact | sha256 |
| --- | --- |
| `base-full/phase1.jsonl` | `9209a05f1a20f84f856d9d89bb82715edcaf8673e66eb6cffd189c164e8f385c` |
| `combined-full/phase1.jsonl` | `79a92e66e60c819a3ecc8ef0a47ad55b5fa8ea9f0acbe268cd8bd3266da2b11e` |
| `base-export/slots.json` | `76204e44f7189175ea1f23819451d6bfc428013123bd67ccbf1116698d1a1da9` |
| `base-export/talents.json` | `52e0bbe8fab6baefca11218ad6bc93d2176743171062a5e590b853d7e5f3d83e` |
| `combined-export/slots.json` | `89701f53764a59808fb01b6d4ef9e6f103e8be608c42d6805df56d0659ceb309` |
| `combined-export/talents.json` | `08251ac92783c7d5137700cc8de478aca8f47a0cd64de5c0b869854338303e8e` |
| `run-summary.json` | `95eeb14254515fc7bec84d2a66fdb3e66815b1bec7450ecface261c175c03e98` |
| Audit `/tmp/opencode/ts5-f6/audit.json` | `38e73408e94d0cf8e7af3b07f33a405eba3f0d605ceffbd6b5134ffa69587f7e` |

The audit JSON is deterministic; a rerun is byte-identical. Scratch is under
`/tmp/opencode/ts5-f6/` and is not committed.

## Remaining gaps

1. **Parity review.** 192 pages / 255 instances need a formula/engine or
   unknown-version review before their pages are considered confirmed. The 215
   `unknown-version numeric` instances are a page-metadata gap, not evidence the
   export is wrong.
2. **`Template:Trap`.** The 14 trap instances are ready as `trap` fragments, but
   publication is blocked until the wiki template exists.
3. **Publication decision.** No wiki page was edited, no edit was published, and
   no generated page was committed.
4. **343-page cohort.** This phase closes only the 75 mapped pages; the broader
   gap remains a separate decision.

## Commands

```sh
python3 -m unittest discover -s backend -p 'test_talent_scaling.py'
# 467 tests, 3 skipped, OK

git -C /home/glenn/code/t-engine4-worktrees/tome-1.7.6 status --short
# empty
```

No engine run was repeated for the export projections; the fresh extraction is
the only engine work in F6. The repository is clean, no generated artifact is
tracked, and `/tmp/wikidiff.diff` is the current page-diff evidence.
