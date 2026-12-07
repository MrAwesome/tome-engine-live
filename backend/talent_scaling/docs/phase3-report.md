# Phase 3 report: DLC support, gap triage, publication readiness

Status: complete. C2 (`Template:Ctl` mastery parameter) is assumed working as
of 2026-12-07; the wiki edit is deferred.
Date: 2026-12-07
Engine: `tome-1.7.6` (`624a67329fe2ad440c5b344785a9c73fcf22ae63`), clean before
and after every engine run.
Source root: `/home/glenn/code/t-engine4-worktrees/tome-1.7.6`
DLC sources: `/home/glenn/code/t-engine4/game/addons` via a generated overlay
root under `/tmp/opencode/`.

## 1. Merged cards

| Card | Merge | What landed |
| --- | --- | --- |
| A1 | `fe2c952` | Addon discovery, four-DLC allowlist, module version gate, deterministic content hashes, sorted load order, manifest `engine.addons`, per-talent `source_kind` / `addon_id`, overlay builder, unit tests |
| A2 | `e502f0d` | Frozen base-only and base+DLC baselines, docs with overlay layout, version gate, hashes, counts, commands |
| B1 | `752616e` | Gap report: every sampled slot classified, base/DLC and per-family splits, three cited recommendations |
| B1 refresh | `e3add91` | Gap report re-run on the frozen baseline; provisional wording removed; no numeric movement |
| B2 | `ad0aa2a` | `getTalentLevel` / `getTalentLevelRaw` observations render as `{{gtl}}`; 5 slots recovered; 3 defective OK fragments corrected |
| C1 | `73083f6` | Page parity audit against the local wiki cache; mismatch classes and Ctl-blocked pages |

## 2. Measured baseline (frozen)

Base game only:

| Measure | Value |
| --- | ---: |
| Candidates / visible | 1,041 / 1,040 |
| Export slots | 2,679 |
| OK | 1,871 (76.1% of 2,458 scaling slots) |
| Static | 219 |
| Sampled | 415 |
| Needs manual | 158 |
| Conditional | 2 |
| Unsupported | 14 |

Base + official DLC:

| Measure | Base subset | DLC-only | Combined |
| --- | ---: | ---: | ---: |
| Engine talents | 1,582 | — | 2,094 |
| Candidates / visible | 1,041 / 1,040 | 448 / 448 | 1,489 / 1,488 |
| Talents with slots | 1,010 | 432 | 1,442 |
| Export slots | 2,679 | 1,090 | 3,769 |
| OK | 1,871 | 864 | 2,735 (79.5% of 3,440) |
| Static | 219 | 108 | 327 |
| Sampled | 415 | 110 | 525 |
| Needs manual | 158 | 8 | 166 |
| Conditional | 2 | 0 | 2 |
| Unsupported | 14 | 0 | 14 |
| Clean talents | 619 | 345 | 964 |

Bucket identity holds in every scope: `ok + static + sampled + needs_manual +
conditional + unsupported` equals the export slot total, and the base subset of
the DLC run is identical to the base-only run in coverage rows and per-slot
status/fragment.

Change from the pre-phase baseline: base OK 1,867 -> 1,871 (+4) and combined
2,730 -> 2,735 (+5), all from B2's gtl capture, with 3 pre-existing OK fragments
corrected and no other bucket moved. The DLC bring-up itself changed no base
result.

## 3. DLC support

Allowlist: `ashes-urhrok`, `cults`, `orcs`, `possessors`. `possessors` records
`addon_version: null`.

| Addon key | Module version | Content hash | Load index |
| --- | --- | --- | ---: |
| `ashes-urhrok-1.1.4` | `1.7.4` | `sha256:9715eaee…2083e9` | 0 |
| `cults-1.0.12` | `1.7.4` | `sha256:9dc23ac2…a703b` | 1 |
| `orcs-1.1.10` | `1.7.4` | `sha256:18c291a9…fa2a4` | 2 |
| `possessors-1.7.4` | `1.7.4` | `sha256:c04158cb…6be212` | 3 |

Origin metadata comes from the engine category source tag
(`game/modules/tome/data/talents.lua:43-53`), not from talent ids. `tip.dlc` /
`t._dlc` are unusable here: `tip.util.getDlc` matches `source[2] == 'dlc'` while
addon data mounts at `/data-<short>/`. Addon-patched vanilla talents such as
`T_STONE_FORTRESS` remain `source_kind: base`.

The provisional wrapper `/tmp/opencode/next-phase-2/run_dlc_extract.py` and its
numbers are superseded by the committed extractor.

## 4. Reproducible commands

```sh
export TOME_ROOT=/home/glenn/code/t-engine4-worktrees/tome-1.7.6

# base only
python3 backend/tools/extract_talent_scaling.py extract --all --detail summary \
  --tome-root "$TOME_ROOT" --out /tmp/opencode/next-phase-2/final-dlc-base

# base + DLC (overlay: symlink engine/mod/data/thirdparty, addons under game/addons)
python3 backend/tools/extract_talent_scaling.py extract --all --detail summary \
  --addons --addons-source /home/glenn/code/t-engine4/game/addons \
  --overlay-root /tmp/opencode/overlay \
  --tome-root /tmp/opencode/overlay --out /tmp/opencode/next-phase-2/final-dlc-combined
```

## 5. Frozen artifacts

| Path | Contents |
| --- | --- |
| `/tmp/opencode/next-phase-2/final-dlc-base` | manifest, coverage, phase1, contexts, slots, talents, summary |
| `/tmp/opencode/next-phase-2/final-dlc-combined` | same set for base + DLC |
| `/tmp/opencode/next-phase-2/final-dlc-sha256.json` | sha256 for every frozen file (14/14 verified) |

Manifest hashes: base `32d44c29…30311`, combined `43250a64…88a57`.

## 6. Remaining gaps

Sampled 525 (combined):

| Shape | Slots |
| --- | ---: |
| Accessor/helper return not recorded | 297 |
| Composite arithmetic around a recorded primitive | 141 |
| String composition (`damDesc`, `tostring`) | 49 |
| Other (35 source unmapped, 2 unresolved, 1 literal) | 38 |

Needs manual 166: all missing only `x`; `cl` 86, `cs` 80 (`cl` 82/`cs` 76 base,
4 + 4 DLC).

Only `getTalentLevel` / `getTalentLevelRaw` map to a wiki template (`{{gtl}}`).
Radius, duration, power, summon time, chance, damage, `incStats.*` and
`getShieldAmount` returns have no template among the fourteen; they stay sampled
or unsupported and must not be moved into the static bucket.

## 7. Publication readiness (C1)

Audit source: local cache `/home/glenn/code/tome-wiki-updates/talents`, 1,602
page directories, 1,516 with a `talent_id`; no live fetches, no wiki edits.

| Measure | Count |
| --- | ---: |
| Combined talents with slots | 1,442 |
| Mapped and compared | 1,286 |
| Unmapped (absent from cache ids) | 156 |
| Pages with publishable fragments | 1,153 |
| Zero-mismatch pages | 699 |
| Pages with mismatches | 454 |
| Mismatch instances | 728 |

Mismatch classes: stale page 328, template-choice difference 352,
formula/engine difference 48, parser limitation 0.

Formerly blocked on `Template:Ctl`: 5 pages (`T_ENDLESS_ENDURANCE`,
`T_GHOULISH_LEAP`, `T_GNAW`, `T_RESILIENT_BONES`, `T_RETCH`). Under the
2026-12-07 decision these are planned as updatable; mastery fragments still
wait for the wiki edit and a re-audit.
Our-side formula review: 40 pages overlapping the mismatch set.

No page is declared correct without an exact or rounding-equal match, and no
batch was published.

## 8. Next phase starting point

1. B3: allowlisted arithmetic post-transforms around recorded primitives
   (141 slots; high-yield subset multiply/divide by 100).
2. Manual `x` recovery for `cl` / `cs` (up to 166 slots), source-derived and
   context-verified or left manual.
3. C2 `Template:Ctl` fifth positional mastery parameter: assumed working as of
   2026-12-07; the wiki edit is deferred. Re-run the C1 audit after it lands,
   before publishing mastery fragments.
4. Review the 156 unmapped pages when the cache is refreshed; do not guess a
   talent-to-page mapping.

Known open review items: `T_ARCANE_DESTRUCTION` duplicate-call reuse, and the
40 page-parity formula/engine differences.
