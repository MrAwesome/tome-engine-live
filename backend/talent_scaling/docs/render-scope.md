# Render scope and coverage

Status: first-pass policy; DLC baseline frozen 2026-12-07; 2.0 migration in progress
Last updated: 2026-12-22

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

The first pass targets the base game from the selected `TOME_ROOT` (the
frozen 2026-12-07 baseline used the `tome-1.7.6` worktree; the 2.0 migration
target is `~/code/te4-sdlgpu`).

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

Official DLCs are first-class. Phase 3 loads the four official addons through
an explicit opt-in, a generated overlay, a version gate, and a hash-recorded
manifest. User addons remain out of scope unless explicitly allowlisted for a
one-off investigation.

### Allowlist

`backend/talent_scaling/probe.py` accepts the legacy short-name allowlist
below plus native official DLCs whose declared module major matches a 2.x
engine and that carry `id_dlc` metadata. Unknown names and `for_module !=
"tome"` addons are skipped and recorded under `engine.addons_skipped`; the run
never silently loads `game/addons`.

The hashes below are the frozen 1.7.6 baseline. 2.0 runs record their own
addon versions/hashes in the manifest; the target tree's three retained DLCs
keep module version `1.7.4` while its new 2.0 official DLC declares `2.0.0`.

| `addon_id` | `addon_version` | `module_version` | `content_hash` |
| --- | --- | --- | --- |
| `ashes-urhrok` | `1.1.4` | `1.7.4` | `sha256:9715eaeea73c8aff30e210ae8d22b0b1da606635e2aafc73fede15cf852083e9` |
| `cults` | `1.0.12` | `1.7.4` | `sha256:9dc23ac2235c717a755a1b07ed131f590222f9b7aabf9ddc8d634f4e472e703b` |
| `orcs` | `1.1.10` | `1.7.4` | `sha256:18c291a98ae2f5d65b2440dbf73fbfcfc36af6ad0cf84ccfbe2fdc7cd1bfa2a4` |
| `possessors` | `null` | `1.7.4` | `sha256:c04158cbdef1a76ff8762ac128645e3bdc5ca0665c083ad0cae303e2176be212` |

`possessors` has no `addon_version`; record `null` rather than invent one. The
content hash walks the addon source directory, sorts relative paths, and hashes
each path plus file bytes (`backend/talent_scaling/probe.py:addon_content_hash`).
The manifest key is `addon_key = <addon_id>-<addon_version or module_version>`,
for example `possessors-1.7.4`.

### Overlay expectation and exact layout

The pinned source stays read-only. A DLC run passes `--addons` plus
`--overlay-root`; `build_addon_overlay` writes a generated root under `/tmp/`
and never copies or edits the pinned worktree. `--addons-source` defaults to
`<tome-root>/game/addons`; pass it explicitly for reproducibility across trees.
The target tree uses the flat `game/addons/tome-*/init.lua` layout, while the
legacy tree nests an extra module directory; discovery accepts both.

```text
/tmp/opencode/ts3-a2/overlay/
  engine      -> <pinned>/game/engines/default/engine
  mod         -> <pinned>/game/modules/tome
  data        -> <pinned>/game/modules/tome/data
  thirdparty  -> <pinned>/game/thirdparty
  game/engines     -> <pinned>/game/engines
  game/modules     -> <pinned>/game/modules
  game/thirdparty  -> <pinned>/game/thirdparty
  game/addons/tome-ashes-urhrok -> ~/code/t-engine4/game/addons/tome-ashes-urhrok
  game/addons/tome-cults        -> ~/code/t-engine4/game/addons/tome-cults
  game/addons/tome-orcs         -> ~/code/t-engine4/game/addons/tome-orcs
  game/addons/tome-possessors   -> ~/code/t-engine4/game/addons/tome-possessors
```

The overlay symlinks whole top-level addon directories; discovery accepts both
`addons/<dir>/init.lua` and `addons/<dir>/<dir>/init.lua`. The pinned
`tome-1.7.6` worktree remains clean (`git status --porcelain` empty) after the
run.

### Version gate

`probe.versions_compatible` mirrors the engine's `version_nearly_same`
(`game/engines/default/engine/version.lua:90`): same major version, and either
the same minor with the engine patch at least the addon patch, or a greater
engine minor. All four legacy loaded addons declare module version `1.7.4`
against the engine's `1.7.6`, so all pass. ToME `2.0.0` retains those official
DLCs even though they still declare `1.7.4`; compatibility accepts that exact
module version on the `2.x` engine as an explicit carry-over. Incompatible or
malformed addons are skipped and listed in `engine.addons_skipped` with a
reason.

### Load order

`prepare_runtime` sorts accepted addons by `addon_key` and writes the matching
`runtime/versions.lua`; runtime symlinks are
`runtime/dlc/tome-<addon_key>` and `runtime/<version>/data-<short>`. The measured
order is:

```text
[0] ashes-urhrok-1.1.4
[1] cults-1.0.12
[2] orcs-1.1.10
[3] possessors-1.7.4
```

This is the actual engine load order; it is not guaranteed to match historical
`tometips` order.

### Frozen baseline (2026-12-07)

Full-index runs, `--detail summary`, `--all`, default baseline context grid.
Counts are export slots after `extract_talent_scaling.py export`; a
"clean" talent has at least one scaling slot and all its scaling slots `ok`.

| Measure | Base | DLC-only | Combined |
| --- | ---: | ---: | ---: |
| Candidates | 1,041 | 448 | 1,489 |
| Visible | 1,040 | 448 | 1,488 |
| Export talents | 1,040 | 448 | 1,488 |
| Talents with slots | 1,010 | 432 | 1,442 |
| Export slots | 2,679 | 1,090 | 3,769 |
| `ok` | 1,867 | 863 | 2,730 |
| `static` | 219 | 108 | 327 |
| `sampled` | 419 | 111 | 530 |
| `needs_manual` | 158 | 8 | 166 |
| `conditional` | 2 | 0 | 2 |
| `unsupported` | 14 | 0 | 14 |
| Scaling denominator | 2,458 | 982 | 3,440 |
| `ok` / scaling | 76.0% | 87.9% | 79.4% |
| Clean talents | 615 | 344 | 959 |

Both runs have 0 failures and full record-only parity: base `36,287/36,287`,
combined `51,684/51,684`. The base subset inside the combined run is identical
to the base-only run: 0 differing coverage rows, 0 differing slot keys, and 0
differing slot values across all 2,679 base export slots. Buckets reconcile:
`ok + static + sampled + needs_manual + conditional + unsupported = slots` for
each column.

DLC-only is defined by `source_kind == "dlc"`; all base-tagged talents match the
base-only talent set exactly. Addon-patched vanilla talents keep the base tag
(for example `T_STONE_FORTRESS` is `source_kind: base`), because per-talent
origin comes from the engine category source tag
(`game/modules/tome/data/talents.lua:43-53`), not from the talent id. The older
`tip.util.getDlc` probe (`backend/lua/tip/utils.lua:159-169`) returns nil here:
it matches `source[2] == 'dlc'`, while addon data mounts at `/data-<short>/`.

### Reproducible commands

```sh
cd <repo>
export TOME_ROOT=/home/glenn/code/t-engine4-worktrees/tome-1.7.6

# Base-only extraction.
python3 backend/tools/extract_talent_scaling.py extract --all \
  --tome-root "$TOME_ROOT" \
  --out /tmp/opencode/ts3-a2/freeze-base

# Base + DLC extraction through the generated overlay.
python3 backend/tools/extract_talent_scaling.py extract --all \
  --tome-root "$TOME_ROOT" \
  --addons \
  --addons-source /home/glenn/code/t-engine4/game/addons \
  --overlay-root /tmp/opencode/ts3-a2/overlay \
  --out /tmp/opencode/ts3-a2/freeze-dlc

# Export visible (rendered) talents for each run. Repeat per run directory.
python3 -c 'import json,sys; print(",".join(r["talent_id"] for r in map(json.loads, open(sys.argv[1])) if r["status"] in ("rendered", "rendered_partial")))' \
  /tmp/opencode/ts3-a2/freeze-base/coverage.jsonl \
  > /tmp/opencode/ts3-a2/freeze-base-ids.txt
python3 backend/tools/extract_talent_scaling.py export \
  --artifacts /tmp/opencode/ts3-a2/freeze-base \
  --out /tmp/opencode/ts3-a2/export-base \
  --talents "$(cat /tmp/opencode/ts3-a2/freeze-base-ids.txt)"
```

For the DLC export, use `freeze-dlc`, `export-dlc`, and
`freeze-dlc-ids.txt` in the same three commands. Freeze the run and export
files outside git under `/tmp/opencode/next-phase-2/final-dlc-base` and
`/tmp/opencode/next-phase-2/final-dlc-combined`; the summary JSON and
`final-dlc-sha256.json` hash list are produced by
`/tmp/opencode/ts3-a2/summarize.py`.

### Frozen artifact paths and hashes

```text
/tmp/opencode/next-phase-2/final-dlc-base/
  manifest.json  32d44c2976a32373bf2efe102a6a8e4ef897464aa5baffe7c8ee9c7bb9030311
  coverage.jsonl 7f28632022f5c59a13dd01a071fa5c665f4c8ff077fbe6c93ecbad06e70e619c
  phase1.jsonl   c89dd65ba5b63c2363423125dcda572519931f61aedea58ec1333c37f64edd06
  contexts.jsonl 2d7c72bd143286c3f55e24a11c6f5551bb0ade5f8f51cec349ed6c6890b01165
  slots.json     9623fe0764b5d12c4f6f364b3dc9db013d4cb75f5138046a364a5eee8fc44cc9
  talents.json   ae9ba414cb50fbf7304eaaabb6e48a62e68f47f2333503dc497e8c74a254d3a7
  summary.json   fdfc4d7558671afb77b5e8c664818323a611f3ef89787acf680f4c006e0a2d50

/tmp/opencode/next-phase-2/final-dlc-combined/
  manifest.json  43250a64d915bfb319b3feb4eca712d895e38834cd4967a3b0fea5e148588a57
  coverage.jsonl 54ad841316b8420e6eb7a47dc44be7606d878a47d4471da6766c8113a34f35cc
  phase1.jsonl   a86981eaaa4ea3fa5be662abd117f28b7a98b6bd9b09b04d85725b393f445e7d
  contexts.jsonl a885ba191e0b1c6414b80e1ba29f8069ef5e6af886c0be39f4afd6d4957ca178
  slots.json     7635ff1e86956d7b56ed220fd9add01b2789b506c8659aa3e8d7fa88fe339ce4
  talents.json   2c0be80d83873eaee9ede7aebdf834c17798e5253fa7b62bf614f7c9497e4059
  summary.json   51edbe4fc79066908b69c115749c003b96cd19fca4674160fea2fc68fa024f61
```

`/tmp/opencode/next-phase-2/final-dlc-sha256.json` records the same hashes plus
the full absolute paths. The previous provisional wrapper
(`/tmp/opencode/next-phase-2/run_dlc_extract.py`) is superseded; it monkeypatched
`prepare_runtime` and recorded no addon hashes, version gate, or per-talent
`source_kind`/`addon_id`. Its counted values happened to match this frozen run,
but only this committed-interface run is the supported baseline.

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
