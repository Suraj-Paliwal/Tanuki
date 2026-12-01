# Goldfish review — M1-fixes-003 / fix-verification / R10 / round 3

## Provenance and scope

- **Fresh context: yes.** This was a fresh subagent session with no development-chat history. I read, in order:
  - `reviewers/GOLDFISH.md`;
  - `EGM_WORKFLOW.md`;
  - `AGENTS.md`;
  - `packet-round-3.md`, then `packet-round-1.md` and `packet-round-2.md` for the allowed commands and the other digests;
  - R09's report;
  - `resolution.md`, all of it, including "Round 2 — R09";
  - `goal.md` §§6–7.

  As a fix-verification reviewer I was allowed the earlier findings and dispositions. The only file I wrote inside `09_nemotron` is this report.
- **Snapshot: unchanged.**
  - I checked **33** SHA-256 digests before any other work and again after all experiments. **33/33 matched both times.** They are:
    - the 11 round-3 targets;
    - 8 more, from the round-1 and round-2 packets: `test_preflight.py`, `test_clock_adapter.mjs`, `timing.py`, `test_timing.py`, `position_trace.json`, `make_position_trace.py`, `verify_snapshot.py` and `tanuki-lipsync.js`;
    - the 14 evidence JSON files.
  - HEAD is `dfd4b5c`. `git status --porcelain` gave the packet's 15 lines at start and at end.
  - I also hashed these non-target files at start and end, and they did not change:
    - the six files in `reviews/M1-fixes-003/`;
    - `reviews/INDEX.md`.
  - No `.pyc` file in the project is newer than the packet.
  - **One packet wording slip, not a finding.** The packet says the digests are of CRLF files. `tests/test_check_audio.py` is LF in the working tree; it was CRLF in round 2. Its digest `abd1adbc…` matches the packet, so the digest authority holds.
- **Round-2 baseline used for diffs.** R09's scratch copy `…\scratchpad\r09\tree` holds `tools/check_audio.py` and `tests/test_check_audio.py` with exactly the round-2 digests (`1a761b37…` and `6af6df2e…`). I trusted those files only because the digests match.
  - **`tools/check_audio.py`:** the only change is in `acoustic_onset_check`. It is three things:
    - the `before_clip_body` comparison and its comment;
    - the `early_commits` and `early_onsets` counts, and the added min, early-count and field text;
    - the target branch with `early_text`.
  - **`tests/test_check_audio.py`:** 7 new tests, and one assertion renamed from `before_commit` to `before_clip_body`.
  - **Byte-identical to round 2:** `audio_io.py`, `preflight.py`, `timing.py`, `src/clock-adapter.js`, `tests/test_clock_adapter.mjs`, `tests/test_preflight.py` and `tests/test_audio_io.py`.
  - **Docs:** `decisions.md` differs only in the dated D5 sentence. `README.md` and `avatar_clock.md` differ only in counts. `DEVELOPMENT_STATUS.md` differs in counts, the round header, Next action 1, the M1 ledger row and the two open-gate bullets.
- **Stage and lenses.** Fix verification of R09-F01…F04, plus the packet's Q2–Q4. The lenses were:
  - acoustic onset evidence (`goal.md` §7: never mislabel a measurement; "no unintended early trigger");
  - fault honesty (§6);
  - "missing evidence is not PASS" (`EGM_WORKFLOW.md` §6);
  - whether each guarding test fails on revert.
- **Executed in place, from `09_nemotron`,** with `PYTHONPYCACHEPREFIX` in my scratch directory, using only the permitted commands:

  | Command | Result |
  |---|---|
  | `python -m unittest discover -s tests -p "test_*.py"` | **228 OK**, which is 77 + 75 + 40 + 31 + 5 |
  | `node --test tests/test_clock_adapter.mjs` | **34 pass, 0 fail** |
  | `python tools/check_audio.py` | **8 PASS, 3 NOT_RUN, `INCOMPLETE`, exit 0** |
  | `python tools/verify_snapshot.py --baseline` | **23/23, PASS, exit 0** |
  | `git status --porcelain` | as above |

- **Scratch.** Everything is under `C:\Users\suraj\AppData\Local\Temp\claude\d1191bff7cba20a3\141fdcbc-cb95-4015-9edb-c7737d17e303\scratchpad\r10\`.
  - `tree\` is a copy of the project without `model/`, `vendor/`, `.preparation/` or `__pycache__`. The target digests match there.
  - `reverts.py` puts each revert in its own fresh copy under `exp\<name>`, then runs the whole Python suite and the JS suite. Each copy has its own pycache prefix. Output is in `reverts_out.txt`.
  - `probes.py` uses the test file's simulated room on the scratch copy: `FakeBackend`, `ManualClock`, and loopback with a travel time and an input-timestamp skew. Output is in `probes_out.txt`.
  - `replay.py` reads the JSON files with `python -I` and replays the round-3 rules on the recorded per-trial rows.
- **NOT_RUN by me, deliberately:**
  - `preflight.py`;
  - `make_position_trace.py`;
  - `check_audio.py` with any device flag.

  I opened no audio device or microphone, and installed and downloaded nothing.

## My understanding

`check_audio.py --acoustic-onset N` plays N deadline-gated clicks through the real probe path while the continuous recorder captures the microphone. For each committed trial it:

1. finds the click's body on the recorder's timeline;
2. maps that sample to controller time.

A detection is set aside as a suspect, and makes the distribution INCONCLUSIVE, when it is:

- on the search window's first sample;
- earlier than its commit plus the click's 10 ms leading silence (`before_clip_body`), because the body cannot sound before then;
- more than 15 ms earlier than the run's median residual.

The 100 ms candidate target is judged only on a PASS distribution, with one exception. A commit before its own deadline is a controller fact that needs no microphone, so it makes the target FAIL as an "early trigger", because `goal.md` §7's target includes "no unintended early trigger".

A kept sound before the deadline is counted and printed. It needs no target branch of its own, because it can only arise from an early commit.

## Per-finding verification

| R09 ID | Mechanism present and correct? | Guarding test(s) fail on revert? (my scratch runs) | Status |
|---|---|---|---|
| **F01**: impossible onsets within the click's lead PASS | **Yes.** `elif row["measured_onset"] < row["committed_at"] + lead_ms / 1000:` gives a `before_clip_body` suspect. My probe `skew_band` on the fake's 34 ms commit-to-sound path gave:<br>• skew 25, 26 and 30 ms → every detection `before_clip_body`; distribution and target INCONCLUSIVE ("no plausible detection");<br>• skew 20 and 23 ms → body 14 and 11 ms after commit; kept; PASS. This is the inherent residue (see the evidence gaps). | Comparison reverted to `committed_at` only: **1 failure** (`test_onsets_inside_the_click_lead_are_not_a_pass`). The whole rule removed: **2 failures**. | **VERIFIED FIXED** |
| **F02**: an early trigger can reach target PASS | **Yes, on every path that reaches the distribution.**<br>• `early_commits` is counted over all committed rows, and `early_onsets` over the kept ones. The detail prints the min and both counts.<br>• Any early commit makes the target FAIL, "early trigger", even when the distribution is INCONCLUSIVE. This matters because both real runs are INCONCLUSIVE on capture.<br>• My probe `real_early_gate` patches the **player's own commit gate**, which is more realistic than the tests' shifted deadline. Gate 5, 20, 60, 90, 110 and 200 ms early → target **FAIL** every time, including the 5 and 20 ms cases, where the sound is heard after the deadline.<br>• **Two paths are not covered:** the "whatever the distribution status" claim fails when no detection is kept or none is found (R10-F01). Neither path is a PASS. | Early commits not judged: **2 failures**. Min not printed: **1 failure**. Counts taken over kept rows only: **228 OK** (part of R10-F01). | **VERIFIED FIXED for the reported case.** R10-F01 is a residual Minor. |
| **F03**: three mechanisms unguarded | **Yes.** Each now has a dedicated test, named in `resolution.md`. | `stuck` removed: **1 failure** (`…stuck_on_the_last_trial_fails`). Early-outlier rule removed: **1 failure** (`…early_transient_on_a_long_path…`). Lead text dropped: **1 failure**. Components text dropped, my extra revert: **1 failure**. Mixed-basis wording reverted: **1 failure**. | **VERIFIED FIXED** |
| **F04**: stale status and D5 lines | **Yes, for every named line.**<br>• Ledger row M1: now "capture FAIL on WASAPI (HW-1); acoustic onset measured on one output through the microphone path … (HW-2)".<br>• Both open-gate bullets are rewritten.<br>• Next action 1 lists the Major and the five Minors.<br>• D5's "no microphone" sentence is dated.<br>• A grep finds none of R09's quoted phrases left in the `.md` files. | Re-read against `hardware_2026-11-22.md`. | **VERIFIED FIXED.** One stale line of the same kind that R09 did not list: R10-F02. |

**All 29 reverts in `resolution.md` fail in my runs.**

- **The 6 new ones:** see the table above.
- **The 8 from round 2:**

  | Revert | Result |
  |---|---|
  | Shortfall ignored | 3 failures |
  | Target not gated | 4 failures |
  | Symmetric rule | 1 failure |
  | `before_clip_body` removed | 2 failures |
  | Search opens at the deadline | 3 failures |
  | Distribution ignores capture | 1 failure |
  | Drift basis removed | 1 failure |
  | Noise window after the deadline | 8 failures, 1 error |

  My extra revert, the old noise window (−70…−5 ms), gives 2 failures. R08-F05 (a plain `stop()` in the test's handler) gives 1 failure.
- **The 15 from round 1:**

  | Revert | Result |
  |---|---|
  | R07-F03 | JS: 1 fail |
  | R07-F01(1) | Python: 1 failure. JS: 1 fail. |
  | R07-F01(2) | 4 failures |
  | R07-F01(3) | 1 failure |
  | R07-F02 | 1 failure |
  | R07-F04 | 1 failure |
  | CAP-1 | 3 failures |
  | CAP-2 length | 2 failures |
  | CAP-2 CLI | 1 error |
  | CAP-3 | 1 failure |
  | verdict | 1 failure |
  | ACO: measured := estimate | 8 failures |
  | ACO: fade-in click | 2 failures |
  | ACO: no sustain test | 1 failure |
  | ACO: suspects kept | 1 failure |

## Answers to the packet's questions

**Q1. Are R09-F01…F04 fixed, and do the tests fail on revert?** Yes, by the stated mechanisms; see the table. Every claimed revert fails.

**Q2. Is the reasoning sound that removed the `early_onsets` target branch?** Yes.

- A kept row passed both of these checks:
  - `idx <= search[0]` (otherwise `at_window_start`);
  - `measured_onset < committed_at + lead` (otherwise `before_clip_body`).
- So `measured ≥ committed_at + lead`, and the early-outlier rule only removes rows from the kept set.
- Therefore `measured < deadline` implies `committed_at < deadline − lead < deadline`, so `early_commits ≥ 1`, and the early-commit branch already gives FAIL.
- This holds with `lead = 0` too (strict inequality), and floating-point rounding cannot reverse it, since the lead is 10 ms.
- In all my probes, `early_onsets > 0` occurred only with `early_commits > 0`.
- A separate `early_onsets` branch would therefore have been dead code. Removing it, rather than leaving it unguarded, is right.
- The reasoning covers only the paths that reach the target computation. The `not found` and `not kept` returns skip both counts (R10-F01).

**Q3. Do the new rules create a new false FAIL, or a new path to a false PASS?**

- **No new false FAIL from the early-commit rule.**
  - `OutputPlayer._maybe_commit` returns when `now < cand.deadline` and then records `committed_at = now`. `run_commit_probe` reports that same `deadline` float.
  - So the rule `committed_at < deadline` is the exact negation of the gate's admission, and a correct player cannot trip it.
  - Recorded rows: commit minus deadline was at least **+0.762 ms** (WASAPI run 13) and **+1.497 ms** (MME run 14). Runs 10 and 11 give +0.005 and +8.954 ms. There were no early commits in any of the four.
  - A reported `committed_late` outcome is not counted as early (probe `late_commit_not_flagged`).
- **No new false FAIL from `before_clip_body`.**
  - With accurate timestamps, I tried output latency 0, 0.5, 1 and 3 ms with travel 0 or 0.5 ms. No detection became a suspect, even at zero latency and zero travel, where the body lands exactly at commit + lead.
  - On the recorded rows, the smallest margin over commit + lead is **92.9 ms** (run 13) and **234.9 ms** (run 14).
- **Runs 13–14 under the round-3 rules:**

  | Check | WASAPI run 13 | MME run 14 |
  |---|---|---|
  | Detection | PASS | PASS |
  | Suspects | none | none |
  | Early commits / onsets | 0 / 0 | 0 / 0 |
  | Distribution | INCONCLUSIVE (capture not continuous) | INCONCLUSIVE (no device timestamps) |
  | Target | **INCONCLUSIVE** | **INCONCLUSIVE** |
  | Kept-row figures | median 111.6, p95 114.9, min 104.4, max 115.3 ms | 273.7 / 274.6 / 246.7 / 274.7 ms |

  - The kept-row figures match the record.
  - The JSON's recorded target status is FAIL, from the pre-gate tool. The current tool would say INCONCLUSIVE.
  - The record's prose says the measured WASAPI p95 is "above" the target by about 5 ms and carries the HW-2 caveat, so it is conservative, not a false PASS.
  - Runs 10–11, for context: the outlier rule catches the round-2-reported suspects, WASAPI trial 2 and MME trials 1 and 16. MME trial 16 sits only **0.4 ms** past commit + lead, so the one-sided outlier rule, not `before_clip_body`, is what catches it on real data.
- **No new false-PASS path.** The rules only add suspects and a FAIL branch; neither can turn a non-PASS into PASS. The residual false-PASS band is pre-existing and inherent: input timestamps early by less than (true output delay + travel − 0) still give a kept, understated onset. In my probe, skew 23 ms reports 21 ms against a true 44 ms. See the evidence gaps.
- **Non-PASS paths that lose the early-commit evidence:** R10-F01.

**Q4. Regression of everything R08 and R09 passed?** None.

- Only `acoustic_onset_check` changed in code.
- `audio_io.py`, `preflight.py`, `timing.py`, the JS adapter and their tests are byte-identical to round 2.
- All 29 reverts fail.
- The no-flag tool run is unchanged: 8 PASS, 3 NOT_RUN, `INCOMPLETE`.

## Findings

### M1-fixes-003-R10-F01 — Minor — an early commit is not reported or judged when no detection is kept or none is found

- **Location:** `tools/check_audio.py`, `acoustic_onset_check`. It returns early at `if not found: return out` and in the `if not kept:` block. In both cases this happens before `early_commits` is computed. The related claim is in `resolution.md`, Round 2, R09-F02: "Any early commit makes the target **FAIL** ('early trigger'), whatever the distribution status, because it needs no microphone". The code comment says the same ("fails it regardless").
- **Requirement:**
  - `goal.md` §7: the target includes "no unintended early trigger"; "Report all observations and maxima";
  - the stated R09-F02 mechanism.
- **Evidence:** from probe `early_commit_hidden_paths`, with the player's commit gate opened 60 ms early:
  - **Deaf microphone (gain 0):** detection FAIL, and **no distribution or target check is emitted**. The three −50 ms commits appear only in the per-trial rows of the JSON.
  - **Input timestamps 40 ms early:** every detection is `at_window_start`, so the distribution is INCONCLUSIVE and the target is **INCONCLUSIVE, "no measured onset to compare with the target"**. The early commits are not mentioned.
  - The same happens with the tests' style of early commit (trial 1 deadline +60 ms) combined with a 40 ms skew.
  - **Coverage gap:** counting `early_commits` over kept rows instead of all committed rows leaves the suite at **228 OK**. No test puts an early commit on a non-kept row.
  - **Not a false PASS:** the report verdict is FAIL or INCOMPLETE on both paths. **Not reachable with the current player**, whose gate makes `committed_at ≥ deadline` by construction (Q3). It matters only as the regression net the fix was meant to be. It is also exactly the situation where the microphone side is broken, which is when the tool's own "needs no microphone" argument applies most.
- **Proposed fix:** compute the early-commit count from `committed` before the first early return, and emit the target FAIL ("early trigger") on the `not found` and `not kept` paths too. Alternatively, emit a separate, always-present check, for example `acoustic_no_early_commit`, so that no distribution path can drop it.
- **Verification:**
  - a test with the commit gate or deadline shifted on a deaf-microphone run (gain 0), expecting the target, or the separate check, to be FAIL with "early trigger";
  - a second test with every detection suspect;
  - both must fail when the count is moved back below the early returns, or computed over kept rows.
- **Scope blocked:** none for this checkpoint. Carry it with an owner (developer, before ACO-1 evidence is cited for HW-3 or M6), as the packet anticipates for the last iteration.

### M1-fixes-003-R10-F02 — Minor — `avatar_clock.md` still says acoustic onset was not run anywhere and that the PC has no input device

- **Location:** `validation/avatar_clock.md`, line 242, the NOT_RUN table: "Acoustic onset, anywhere | **NOT_RUN** | No acoustic reference channel exists; this PC has no input device". This file was edited this round, for counts.
- **Requirement:**
  - `AGENTS.md`: keep evidence and status consistent; do not overstate or understate;
  - `EGM_WORKFLOW.md` §10;
  - the intent of R09-F04.
- **Evidence:**
  - `hardware_2026-11-22.md` records a wired USB microphone and a measured microphone-loopback acoustic onset (runs 10, 11, 13 and 14).
  - The same file's own "Limitations" section (lines 276–279) already cites that record, so the file contradicts itself.
  - The "Acoustic onset" half of the row is defensible for an *electrical* reference only. "anywhere" and "this PC has no input device" are false.
  - R09-F04 listed specific lines in `DEVELOPMENT_STATUS.md` and D5. This one was not listed and is not fixed.
  - Smaller, in `hardware_2026-11-22.md`, unchanged since round 2:
    - lines 166–169 describe the round-2 rules ("before its own commit"; "judges the target only when the distribution is PASS");
    - round 3 changed both: `before_clip_body`, and an early commit now FAILs the target regardless;
    - it is dated and still true for runs 13–14, but it no longer describes the current tool.
  - `DEVELOPMENT_STATUS.md` line 216 ("no code path can label a value `measured`") sits in the preflight section and is true of `preflight.py`. A one-word scope ("no preflight code path") would remove the ambiguity, now that `check_audio.py` emits `measured_microphone_loopback`.
- **Proposed fix:**
  - reword the row: "Acoustic onset against an electrical reference | NOT_RUN | microphone-loopback measurement only; see `hardware_2026-11-22.md` (HW-2)";
  - add a sentence to the hardware record noting the round-3 rules and that runs 13–14 remain unaffected (no suspects, no early commits, target INCONCLUSIVE under the current gate).
- **Verification:** re-read against `hardware_2026-11-22.md`, and grep the `.md` files for "no input device".
- **Scope blocked:** none.

## Open research decisions / evidence gaps

- **Residual false-PASS band, inherent to microphone-only timing.**
  - `before_clip_body` uses the only hard physical bound available, commit + lead.
  - An input timestamp that is early by less than (true output delay + acoustic travel) still yields a kept, understated onset. In my probe, skew 23 ms on a 34 ms path reports a commit-to-sound of 11 ms and target PASS.
  - The tool's detail says the figure includes the microphone path's own timestamp error, which is honest. Only an electrical reference (HW-2) closes the band.
  - This matters most for the low-latency output HW-3 is looking for: an ACO-1 PASS there should not be cited as a §7 PASS until HW-2 is closed.
- **ACO-1 has not been re-run on hardware with the round-2 or round-3 rules.** The packet marks this NOT_RUN, which is accurate. My replay of the round-3 rules on runs 13–14 shows no suspect and no early commit. Their figures stand, and their target is INCONCLUSIVE under the current gate.
- **Unchanged from R09:**
  - the target can PASS from n = 1 (confirmed: probe `single_trial`);
  - with `gap_s = 0.4`, outputs whose onset is more than about 0.36 s after the deadline are not measurable;
  - HW-1…HW-5;
  - C12, C16 and C18 (M3);
  - the 100 ms target remains a proposal (`goal.md` §14).

## Verdict

**PASS_FOR_SCOPE** for `M1-fixes-003` round 3. R09-F01…F04 are fixed by the stated mechanisms, and every claimed guarding test fails on revert. That is all 29 listed reverts, plus 3 extra ones of mine, two of which fail. The `early_onsets` removal is logically sound. The new rules add no false FAIL on the recorded runs or on accurate-timestamp probes, and no path to a false PASS. No regression was found in anything R08 or R09 passed. There are two new Minors:

- **R10-F01:** an early commit goes unreported on the no-detection paths. It is not a PASS path, and the current player cannot reach it.
- **R10-F02:** a stale NOT_RUN row in `avatar_clock.md`, plus small record drift.

This is the last iteration under §8, so the packet's own plan applies: carry both forward with an owner.

| Scope | Verdict |
|---|---|
| R09-F01…F04 | **Verified fixed.** R10-F01 is a residual of F02's "regardless" claim. |
| ACO-1 measurement rules, on synthetic and `FakeBackend` behaviour | **PASS_FOR_SCOPE**, with R10-F01 (Minor) |
| Round-3 rules applied to recorded runs 13–14 | No suspects, no early commits; target INCONCLUSIVE under the current gate |
| Status, D5, README and `avatar_clock.md` counts | **PASS_FOR_SCOPE**, with R10-F02 (Minor) |
| R07-F01..F04, CAP-1..3, R08-F01..F06 regression | **No regression.** All 29 reverts fail. |

**Coverage:** synthetic, `FakeBackend` and Node behaviour, the recorded JSON rows, and the documents, on the hashed snapshot (33/33 digests unchanged before and after).

**Limits.** This verdict does **not** cover:

- any real-device behaviour, including a hardware re-run of ACO-1 under the current rules;
- the accuracy of real input timestamps (HW-2);
- WASAPI capture continuity (HW-1);
- the stall bound under real load (HW-4);
- visual or acoustic synchronisation of the avatar;
- the M3 controller;
- M1 milestone acceptance;
- any research-owned decision.

The replay of the rules on the JSON reimplements the post-detection logic. It approximates `at_window_start` from the time offset, and it cannot recheck detection itself, because no audio was kept.

No participant-use approval and no universal safety guarantee follows from this review.
