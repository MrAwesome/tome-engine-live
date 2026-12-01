# Phase 1 full-index extraction

Status: implemented; smoke-measured
Last updated: 2026-12-01

## Candidate enumeration

`extract --all` asks the Lua probe for an `enumerate` response. The probe walks
every `Actor.talents_def` key once, in sorted order, and returns `id`, `name`,
`hide`, `type`, `source`, `visible`, and `reason` for each entry. The Python
side refuses the response if the probe's count disagrees with
`engine.talent_count`, so a subset can never pass silently.

Visibility follows `render-scope.md`: `hide == "always"`, hidden categories,
`blacklist_talent`, inscription `_2.._9` variants, the psionic/mindslayer
clause, and generic `hide == true`. Reason attribution prefers the specific
mindslayer clause over generic `hidden`. `T_ATTACK` remains an explicit
`excluded`/`hidden_always` row.

Measured against the pinned 1.7.6 worktree (base game only): 1,582
`talents_def` entries, 1,040 visible, 542 not visible (`category_hidden` 454,
`hidden_always` 64, `hidden` 23, `blacklist` 1). A `--limit N` run renders the
first N visible ids after sorting and still adds the `T_ATTACK` excluded row.

## Streaming artifacts

`--all` never holds the full record list. It writes:

- `phase1.jsonl` — one talent record per rendered candidate (or a `failed`
  record for a caught per-talent failure)
- `coverage.jsonl` — one coverage row per candidate, sorted by talent id
- `contexts.jsonl` — one line per candidate with its pass-one and targeted
  context definitions (excluded candidates get a JSON row with `contexts: []`)
- `manifest.json` — written with `complete: false` before rendering and
  rewritten with `complete: true` at the end

The final manifest carries status counts, slot counts by status and reason,
parity totals, enumerate totals and not-visible reasons, candidate/rendered/
excluded reconciliation, runtime, and byte sizes plus hashes for the three
JSONL files. A process that dies before finalization leaves `complete: false`
and no resumable state.

`--detail summary` (the default) drops the per-context `calls`, `formats`,
`texts`, and `observations` evidence but keeps `contexts`, `context_hashes`,
`slots`, `parity`, `status`, `warnings`, and `errors`. `--detail full` keeps the
existing record shape. Explicit `--talent` runs are unchanged: they keep
`phase0.jsonl`, `contexts.json`, and the existing manifest schema so
`adjudicate` still works.

## Acceptance notes

The 40-talent baseline smoke run wrote 41 coverage rows (40 rendered plus the
`T_ATTACK` exclusion), 1,039/1,039 record/plain parity, in 3.396 s. Two runs
had identical coverage after sorting by talent id. The 10-talent `phase0`
regression stayed at 12 correlated, 19 sampled, 2 static text, 90/90 parity.
