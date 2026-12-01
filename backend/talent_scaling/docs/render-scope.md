# Render scope and coverage

Status: first-pass policy
Last updated: 2026-12-01

This document defines what the scaling extractor renders, what it excludes, and
how the output proves that nothing was silently dropped. The first pass is
allowed to be incomplete. It is not allowed to be ambiguous about coverage.

## Candidate set

The candidate set comes from `ActorTalents.talents_def` after the engine and the
selected official DLCs have loaded. Do not use the `/talents` HTTP index as the
availability source; it lacks `hide`, addon origin, and builder filtering
metadata.

For each candidate, record:

- talent id
- source kind: `base`, `dlc`, or `addon`
- DLC id when applicable
- visibility predicate result
- render status
- reason code
- whether a description was produced
- whether scaling slots were extracted

## First-pass inclusion

The first pass targets the base game from the pinned `tome-1.7.6` worktree.

Default include predicate:

```text
visible =
  t.hide ~= true
  and t.hide ~= 'always'
  and not (talents_types_def[t.type[1]] and talents_types_def[t.type[1]].hide == true)
  and not blacklist_talent[t.id]
  and not (t.is_inscription and t.id:match('.+_[2-9]'))
  and not (t.hide == true and t.type[1]:starts('psionic/') and t.autolearn_mindslayer)
```

The first pass does **not** apply the `T_ATTACK` carve-out. `T_ATTACK` is
excluded with reason `hidden_always` and can be added later with an explicit
override once the pipeline is stable.

The first pass does not require class/race reachability filtering. It may use
the visible predicate above and record availability metadata for later
filtering.

## DLC inclusion

Official DLCs are first-class but are added incrementally.

A DLC can be included when:

- its source is present under the selected source root or a documented overlay
- its addon version is compatible with the pinned ToME version
- its scaling primitives and wiki templates have been checked
- its content hash is recorded in the manifest

If a DLC is not available or not verified, its absence must be visible in the
run report. Do not treat "not loaded" as "no talents".

The 1.7.6 worktree starts with `game/addons/.keep` only. Adding DLC requires an
explicit, documented overlay or symlink step; do not silently copy unverified
addon directories into the worktree.

User addons are out of scope unless explicitly allowlisted for a one-off
investigation.

## Status values

Every candidate gets exactly one coverage row with one of these statuses:

- `rendered` — description rendered and extraction attempted
- `rendered_partial` — description rendered but some slots are unresolved
- `excluded` — intentionally not rendered, with a reason
- `failed` — render or extraction failed, with an error
- `unsupported` — source or templates are unavailable
- `unstable` — known nondeterministic output, kept out of the deterministic
  artifact

`rendered_partial` is still a rendered row; it must not be counted as fully
resolved.

## Reason codes

Use stable reason codes so counts and diffs are reviewable:

- `hidden`
- `hidden_always`
- `category_hidden`
- `blacklist`
- `inscription_variant`
- `mindslayer_variant`
- `manual_skip`
- `dlc_unavailable`
- `dlc_unsupported`
- `templates_unverified`
- `no_source`
- `render_error`
- `timeout`
- `proxy_leak`
- `nondeterministic`
- `unsupported_context`
- `unsupported_addon`
- `unknown`

A reason code is required for every `excluded`, `failed`, `unsupported`, and
`unstable` row. `rendered` and `rendered_partial` rows may have `reason_code:
null`; `rendered_partial` should also list unresolved slot reasons.

## Coverage file

`coverage.jsonl` is the audit trail. One canonical JSON object per candidate,
sorted by talent id.

```json
{
  "talent_id": "T_ATTACK",
  "name": "Attack",
  "source": "base",
  "dlc_id": null,
  "addon_id": null,
  "status": "excluded",
  "reason_code": "hidden_always",
  "reason_detail": "first pass does not apply the T_ATTACK carve-out",
  "description_rendered": false,
  "slot_count": 0,
  "resolved_slots": 0,
  "unresolved_slots": 0,
  "warnings": []
}
```

Rendered example:

```json
{
  "talent_id": "T_STUN",
  "name": "Stun",
  "source": "base",
  "dlc_id": null,
  "addon_id": null,
  "status": "rendered",
  "reason_code": null,
  "reason_detail": null,
  "description_rendered": true,
  "slot_count": 2,
  "resolved_slots": 2,
  "unresolved_slots": 0,
  "warnings": []
}
```

## Reconciliation invariant

For every run:

```text
candidate_count =
  rendered + rendered_partial + excluded + failed + unsupported + unstable
```

The manifest must publish these counts and the coverage file hash. A mismatch
fails the run. This is the main guard against silent scope creep or silent
omission.

## Adding T_ATTACK later

When ready, add an explicit include list or a `--include-id` flag. The coverage
row then changes to `rendered` or `rendered_partial`; it must not disappear from
the report. Keep the historical reason in the diff so reviewers can see that
the scope changed deliberately.

## First-pass non-goals

- rendering every hidden or tutorial talent
- rendering every user addon
- rendering equipment-dependent variants
- proving that a value is static in all possible contexts
- producing an evaluable AST with a reference evaluator
- publishing a public dataset
