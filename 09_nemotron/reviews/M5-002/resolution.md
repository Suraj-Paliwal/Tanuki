# Resolution — M5-002

## Round 1 (R47: PASS_FOR_SCOPE, 5 Minor)

Under the lighter cadence, Minors are fixed without re-review.

| Finding | Severity | Resolution |
|---|---|---|
| R47-F01: an unscored reference attempt could be cut after the researcher's completion mark | Minor | Fixed. `scoring.recall_end` takes the earliest of cap, stop/fault and, for a `COMPLETION_CANDIDATE`, its mark. It is used by the export and by both checks. Test: `test_an_unscored_reference_trial_is_cut_no_later_than_its_completion_mark`. |
| R47-F02: "received" was the detector's confirmation, not the controller's receive time; the tie window was not documented | Minor | Fixed. An event now counts from the later of its confirmation and its ledger `observed` receive time, as `trial.js` does; without a ledger it falls back to the confirmation. The residual tie window (one audio quantum, from the tick timing and the pending-onset guard) is stated in the docstring and in `RULES_VERSION` (now `reference-cuts-2`). Tests: an onset confirmed 1 ms before the deadline but received after it does not cancel; a `last_strong` deadline made late by receive lag is not eligible. |
| R47-F03: the parity fixture never covered the usual arming path, `last_strong`, or an end that binds | Minor | Fixed. The generator spreads its seeds and starts speech mostly after recall zero. 30% of streams carry `last_strong` origins, and 40% end early by a completion mark or a stop. Result: 180 cases, 137 commit and 43 do not; every case matches. The Node test asserts this coverage. R47's "always arm at recall zero" mutant cannot be told apart from the real rule on a well-formed (alternating) stream: an offset after recall zero always follows an onset that arms. Only a malformed stream separates them, and the unit test `test_speech_before_recall_zero_does_not_arm…` covers that. |
| R47-F04: the real-data check was one-sided | Minor | Fixed. `tools/replay_reference.mjs` (R47's method) replays each attempt's ledger through `TrialController` at all three thresholds, and `check_reference_cuts.py` compares both directions. On the real data root: 3 of 3 committed reproduced, and 30 of 30 replayed attempt-thresholds agree (23 with a commitment, 7 without). PASS. |
| R47-F05: `units_before` is not the draft's gain/loss accounting | Minor | Renamed `credited_units_first_said_before_cut` and documented as such. The draft's prefix-set accounting is recorded as an open research decision (docstring; export documentation). |

**M5-002 is complete.** Tests: 370 Python and 168 JavaScript pass.

| Path | SHA-256 |
|---|---|
| `analyse_reference.py` | `e85df306bec8396a276e547b34242a5405068ef37f02c2bdb393069337646cd9` |
| `scoring.py` | `7401c9c5cfc99f297031102be7d2ae100ae14e18fe01063135d1ab9d39e8a765` |
| `tools/export_results.py` | `35824437c1dbcc77e907136aab00b7df9a88ba52e1526e9b1b9ef01a171074e2` |
| `tools/check_reference_cuts.py` | `df7da845a9b638ab8b4eb835320b0dc5861189630dd5cffa7b66b45d16e9910a` |
| `tools/replay_reference.mjs` | `e2dcb4bc5a26e592a254fe19120c3524e7348f4f29f69af418fe81682064af07` |
| `tools/make_reference_parity.mjs` | `9205ddd958da881acc80029a498c9a2cf806ad9c49276e1ab4e16509a003b976` |
| `tests/test_analyse_reference.py` | `14bd67da06c4de3a4c90f9d1c50b36832ffb4359c4b4961e67c72ced552ca78e` |
| `tests/test_reference_parity.mjs` | `c69d208a8927361e55c9bd8f8a6c872013112fed37fc303793138ebfa91a9a23` |
| `tests/fixtures/reference_parity.json` | `57c46fa7e22c41a95318e73ef442c9d73032413ea601a0ab76201ec2b509e21c` |
| `tests/test_scoring.py` | `8849c34cdb538ecf6c41860e755ecc788dd82ea7be7e185487a61a94e5ee1232` |
