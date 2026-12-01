# Deterministic `pairs()` iteration

## Change

`lua/probe.lua` now has a `sorted_pairs` iterator modelled on the tometips
fork's `tip.util.sortedPairs`: keys are ranked by type (number < string <
boolean < other) and then compared natively (numbers/strings) or by `tostring`
for the rest. The original global `pairs` is saved in a local.

`extract` accepts the request field `deterministic_pairs` (boolean). When true,
the global `pairs` is swapped for `sorted_pairs` around both the instrumented
and plain renders of each context, then restored in the same `pcall` path, so a
failing render cannot leak the patch into a later request. The CLI exposes this
as `extract --deterministic-pairs` (default off); the flag is recorded in the
manifest as `determinism.sorted_pairs` for both selected-talent and `--all`
runs.

## Measurements

Engine: `tome-1.7.6` (`624a67329f`), base game only (1041 candidates, no DLC
overlay). Full `--detail full` artifacts were used for text comparison because
summary records intentionally omit `texts`.

- Two flagged full runs (`det-a-full`, `det-b-full`) produced byte-identical
  `phase1.jsonl`: sha256 `919a29027c34bec5b2fa0d596b15a6ea3d44bbe81ba05bbaa99bf4a61b214cab`.
- Two unflagged full runs differed in 165 rendered records across 6 talents:
  `T_ARCANE_COMBAT`, `T_CUNNING_TOOLS`, `T_INTRICATE_TOOLS`,
  `T_MASTER_ARTIFICER`, `T_ROGUE_S_TOOLS`, `T_THROWING_KNIVES`.
  `T_MULTICASTER` did not vary in these two samples (its description has no
  iterated list here).
- Unflagged vs flagged differed in 133 records across 5 of those talents.
- Text audit split every record into alphanumeric word segments and compared
  multisets. Every observed difference was a pure reordering: 0 cases with a
  changed number, dropped/added word, or different static text. The only
  strict punctuation-split mismatches were comma/tag attachment on the
  reordered `Allowed spells:` list, not a semantic change.
- Coverage, slot statuses/reason counts, and record-only parity were identical:
  420 rendered + 620 rendered_partial + 1 excluded, 2800 slots
  (1462 correlated / 1242 sampled / 96 static text), parity 26927/26927.
- Runtime (summary manifests): unflagged 86.012 s; flagged 91.981 s and
  88.013 s. Full-detail manifests: unflagged 85.555 s; flagged 87.952 s and
  86.886 s. The flagged mean is within normal run-to-run noise (roughly +2% to
  +5%, under 4 ms per candidate); no systematic cost was isolated.
- Phase 0 regression is unchanged: 12 correlated / 19 sampled / 2 static text,
  90/90 parity.

## Decision

The flag fixes full-run reproducibility: two flagged runs are byte-identical,
and no non-reordering text change was found, so it does not alter description
semantics in this corpus.

Deterministic iteration is therefore **on by default for `--all`**; selected
talent runs keep the engine's native order unless `--deterministic-pairs` is
passed. `--no-deterministic-pairs` restores native iteration for debugging or
for measuring the old behaviour. The manifest always records the effective
value in `determinism.sorted_pairs`.

It is cheap, removes the 6–7 tinker list diffs without special-casing output,
and matches the tometips fork's approach. Output-time list normalization
remains a fallback only if a future engine fact shows global `pairs`
substitution changes non-list semantics.
