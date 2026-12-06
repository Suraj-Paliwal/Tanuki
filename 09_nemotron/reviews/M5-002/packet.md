# Review packet — M5-002 (offline reference cuts)

- **Reviewer:** `R47`. Report: `reviews/M5-002/goldfish-review-R47-round-1.md`.
- **Context:** `goal.md` §3 ("Reference analysis: apply each threshold offline to the same uninterrupted recording; this does not simulate behavioral effects of an actual prompt") and §8 ("Offline reference processing uses the same versioned VAD/endpoint rules and reports all three cut positions without altering original audio. For files with no qualifying pause, mark no-cut explicitly. Keep initial-cutoff and actual-audible-response boundaries separate"). `M5-001` (scoring, export) is complete; its review is in `reviews/M5-001/`.

## Scope

1. **`analyse_reference.py` `cut`/`cuts`.**
   - Does it reproduce the live controller's rules (`src/experiment/trial.js` `onInstructionEnded`/`onSpeech`/`onCommitCheck`; `src/experiment/pause.js` `PauseTimer`)? Check:
     - arming, including speech in progress at recall zero and early speech;
     - the offset origin, including `last_strong`;
     - the lateness budget (`confirmed_time` against the controller's receive time);
     - cancellation by resumed speech;
     - the end of recall;
     - ordering by receive time.
   - Is anything assumed that the recorded `trial.json` does not support?
   - The "no-cut" reasons.
   - Ties at the deadline: the fixture avoids them. Is that acceptable, and is it documented?
2. **`units_before_cuts`** and its use in `scoring.load_attempts` (the end used when not scored). The `reference_cuts.csv` columns.
3. **Evidence.**
   - `tools/make_reference_parity.mjs` drives the real `TrialController`. Is the stream generator realistic? Are there controller paths it never reaches?
   - Is the two-sided freshness check sound (`tests/test_reference_parity.mjs`, `tests/test_analyse_reference.py`)?
   - `tools/check_reference_cuts.py` on the real data root: read only. Its claims.
4. **Tests:** would a revert be caught?

Out of scope: `M5-001` items already reviewed, except where `scoring.py` or `export_results.py` changed for this checkpoint (the reference block in `load_attempts`, the reference table and digests in the export).

## Rules

- Inspect and report only.
- Scratch goes in a new `r47/` folder of the session scratchpad: `C:\Users\suraj\AppData\Local\Temp\claude\d1191bff7cba20a3\141fdcbc-cb95-4015-9edb-c7737d17e303\scratchpad\r47`.
- `C:\Users\suraj\tanuki-data` is read only. Use `--out` into scratch for any export.
- No microphone, no browser.

## Snapshot

| Path | SHA-256 |
|---|---|
| `analyse_reference.py` | `cbe9a61260a1de0d50e524639baaf47c47f09c4c3f2035a53044c63234459288` |
| `scoring.py` | `c7d158500117f47ff923534cf7348110cf66f59d7c6b85eaed5c980da78daa56` |
| `tools/export_results.py` | `daa44fe52c4c5d351e069a3fe5a2c83ff98b61b597f4448f91d25dd4d5059425` |
| `tools/check_reference_cuts.py` | `31693b5fc72ea7b9fe99135e9f17568c781b23fd98c7dfac7aff0d890802dd15` |
| `tools/make_reference_parity.mjs` | `4a2674f56074a84e77e2a60d436527f842b429ff5b20d6663a870ca7ad23386f` |
| `tests/test_analyse_reference.py` | `62f0763660859c10533f33cc4058155819d0f08c209f724b96f45bdcd804c164` |
| `tests/test_reference_parity.mjs` | `72dfa351928fc86c636eca9d50bad05035e2deaba2b6d3f835fa199150c7bbfd` |
| `tests/fixtures/reference_parity.json` | `35fd90f348f168adca65f19c6b4dac8223f21ed1f4d58b516b8708e49da8100f` |
| `tests/test_scoring.py` | `704f73a814e5979e12aeefae4e23571b8857781262ef5cbf95c49426806ba8bf` |

These files will not change while you review. Tests: 367 Python and 168 JavaScript pass.

## Report

Write the report to `reviews/M5-002/goldfish-review-R47-round-1.md` in the usual Goldfish format:
- a verdict;
- findings `R47-F01…`, each with a severity, evidence and a concrete failure scenario.
