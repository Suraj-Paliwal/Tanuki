# Goldfish review — M1-avatar-002 (+ M1-audio-001 round 4) / fix-verification / R06 / round 2

**There are two verdicts, one for each scope, at the bottom. A defect in one scope does not reopen the other.**

## Provenance and scope

- **Fresh context: yes.** I have no development-chat history. Isolation: a fresh agent session with no inherited conversation. This review is a fix-verification review, so under `EGM_WORKFLOW.md` §6 I read R05's report and both `resolution.md` files. I did not take their claims on trust. I checked each claim against the code and against my own runs. The only file I wrote inside `09_nemotron` is this report.
- **Snapshot: content unchanged, with one Git event to record.**
  - I independently recomputed **all 34 SHA-256 digests** in the packet manifest (29 implementation, evidence and record files plus the 5 baseline renderer sources):
    - before my checks, at 00:09 JST;
    - again after them, at 00:15 JST.
    **All 34 matched both times.** No reviewed coverage is stale.
  - **A commit landed during my review window.** At dispatch the packet said HEAD was `ae435bf` and "the coordinator has made no commits". At 00:10:41 JST, after my first digest pass, someone else created commit `2b1a6a24c1e5dba4a5c7b60da1b6d9e09d4057a3` ("changes"). My reflog shows `commit: changes` at that instant, and `.git/refs/heads/main` has that mtime. I ran no write-capable Git command.
  - The commit holds exactly the 25-file working-tree change against `ae435bf`. The diffstat is identical to `git diff ae435bf --stat` before the commit, and `git status --porcelain` is now empty. File contents did not change: the digests are the authority, and they match.
  - So the packet's base-commit statement is now historical. It is not a content change, and the packet's own rule (digests govern) means nothing is stale.
- **Stage and lenses.**
  - Stage: fix-verification of R05-F01..F03 (scope A, `M1-audio-001`) and R05-F04..F13 (scope B, `M1-avatar-002`).
  - Lenses: timing and clock correctness; protocol event precedence and terminal reasons (`goal.md` §6); the avatar clock adapter (§7); evidence honesty (`EGM_WORKFLOW.md` §6/§8); and test adequacy (does each fix's test fail when the fix is reverted).
  - Readiness question, from the packet: are the R05 findings fixed by the mechanisms described, would the named tests fail on revert, and did the fixes introduce anything new?
- **Files inspected:**
  - Records: `packet-round-2.md`, `reviewers/GOLDFISH.md`, `EGM_WORKFLOW.md`, `AGENTS.md`, `goal.md` §6-7, R05's report, `reviews/M1-avatar-002/resolution.md`, and `reviews/M1-audio-001/resolution.md` (round 4).
  - Implementation and tools: `audio_io.py` (the whole `OutputPlayer`, `CancelOutcome`, `run_commit_probe`, `ProbeResult`), `timing.py` (`PlaybackPosition`, `interpolate`, and the `PauseTimer` deadline lines), `preflight.py` (`_report_probes`, `measure_output`), `tools/check_audio.py` (the commit-trials loop), `tools/make_position_trace.py`, `tools/verify_snapshot.py`, and `src/clock-adapter.js` (whole file).
  - Tests and fixture: `tests/test_clock_adapter.mjs` (whole file); in `tests/test_audio_io.py`, `CommitProbeTest` and `AvatarClockTest`; in `tests/test_preflight.py`, the harness, `ProbeLoopTest` and `ProbeReportingTest`; `tests/test_snapshot.py`; `tests/fixtures/position_trace.json` (parsed).
  - Records and provenance: `validation/avatar_clock.md`, `decisions.md` D8-D10, and the `asset-provenance.json` diff.
  - Diffs: `git diff ae435bf` of `audio_io.py`, `timing.py`, `asset-provenance.json` and `tools/avatar_clock_check.html`.
  - No referenced source was unavailable.
- **Executed checks, in place, from `09_nemotron`** (with `PYTHONPYCACHEPREFIX=C:\Users\suraj\AppData\Local\Temp\goldfish-R06\pyc`; no bytecode landed in the tree):

  | Command | Result |
  |---|---|
  | `python -m unittest discover -s tests -p "test_*.py"` | **180 OK** |
  | per-file `test_timing` / `test_audio_io` / `test_preflight` / `test_snapshot` | **77 / 65 / 35 / 3 OK** |
  | `node --test tests/test_clock_adapter.mjs` | **30 pass, 0 fail** |
  | `python tools/check_audio.py` | **8 PASS, 2 NOT_RUN, `INCOMPLETE`, exit 0** |
  | `python tools/verify_snapshot.py --baseline` | **23/23 (21.0 MB), 5 tracked / 18 hash-only, PASS, exit 0** |
  | `git status --porcelain`, `git diff ae435bf -- 09_nemotron` (plus read-only `git log`/`git show`/`git reflog` to establish the commit above) | see Provenance |

  The packet's executed results are **reproduced exactly**.
- **Revert experiments, scratch only.** I copied the tree to `C:\Users\suraj\AppData\Local\Temp\goldfish-R06\tree`, excluding `model/` and `vendor/`, and confirmed that the copy matches all 34 digests that apply to it. Each experiment ran in its own copy under `...\goldfish-R06\exp\<name>`, using a harness at `...\goldfish-R06\scripts\revert.py`. Results are in the per-finding tables below.
- **Probe experiments, scratch only.** In `...\goldfish-R06\exp\probe` I added a temporary `tests/test_r06probe.py`. It drives `OutputPlayer` on `FakeBackend` and opens no device. I also added `tests/r06probe.test.mjs`, which feeds the resulting snapshots to the real adapter. I ran them with the permitted `unittest discover -p test_<name>.py` and `node --test` forms. These experiments are the evidence for R06-F02 and R06-F03.
- **NOT_RUN by me, deliberately:**
  - `preflight.py`;
  - `make_position_trace.py`, because it writes a manifest fixture (the fixture-guard test regenerates the trace in memory, and it passes);
  - `check_audio.py` with `--playback`, `--survey`, `--commit-trials` or `--duplex`;
  - `tools/avatar_clock_check.html`.

  I opened no audio device and no microphone, and installed and downloaded nothing.

## My understanding

The Python controller owns audio output through a session-long PortAudio stream. The browser plays nothing. It drives `TanukiLipSync.playTrack(track, getTime)` from `PlaybackPosition` snapshots the controller publishes. Each snapshot must state, without the browser guessing, the audible file-time position, whether audio is still audible (including the pre-roll before the first frame is heard and the tail after the last frame is written), and why playback ended.

The browser adapter extrapolates from each snapshot's arrival, with these rules:

- it holds through the pre-roll and never runs backwards;
- it faults and stops when updates go stale, measuring from `arm()` when no snapshot has come yet;
- it latches every stop until the next `arm()`;
- it never lets a different clip's position drive the current track.

`OutputPlayer.audible_end` must give M3 the instruction's audible end, which is recall time zero under `goal.md` §6. Scope A is narrower. The single shared probe loop (`run_commit_probe`) must never leave the player unable to start the next probe without saying so, and both callers must turn every failure into a reported blocking FAIL instead of a traceback. All of this must preserve the established invariants: no output before the deadline, the interval added once, atomic publication, and no `measured` estimate.

---

# Scope A — `M1-audio-001` via R05-F01..F03

## Per-finding status

| R05 ID | Fix present and correct? | Fails on revert? (my scratch runs) | Status |
|---|---|---|---|
| **F01** (Major) | **Yes.** `audio_io.run_commit_probe` (`audio_io.py:1649-1699`) is the only probe loop. `preflight.py:783-822` and `tools/check_audio.py:422-458` both call it. (a) The finish wait has its own bound, `idle_limit = clock.now() + clip.duration + slack_s`, taken after the commit is seen (`:1691`). (b) A timeout cancel that returns `too_late_committed` becomes `PROBE_COMMITTED_LATE`, which is waited out and counted as committed (`:1682-1688`). (c) A clip that does not finish is reported as `PROBE_STUCK` (`:1694-1697`), and both callers turn `PROBE_STUCK` and `AudioFault` into a blocking FAIL that names the trial. I traced every exit path. `PROBE_TIMED_OUT` returns only after a `CANCEL_REMOVED` (or `already_cancelled`/`nothing_armed`, neither reachable without a guard), so the slot is empty and nothing is playing. Every other non-STUCK exit happens only after `state == "idle"`. `begin_attempt` raises only on an armed, uncancelled, uncommitted candidate, and `arm` only on `_PLAYING`, so **neither can be reached from a non-STUCK outcome.** | **Yes.** Each revert below made the suite fail: (1) shared idle limit; (2) no cancellation on timeout; (3) a too-late cancel counted as a timeout; (4) reviewed-HEAD `preflight.py`, where the loop tests raise `AudioFault: cannot arm a prompt while output is playing`. Counts are in the revert table. | **VERIFIED FIXED** (one Minor test gap at the call sites: R06-F01) |
| **F02** (Minor) | **Yes.** `_report_probes` (`preflight.py:637-722`) checks `if not onset or not offset` before any `median`/`max` over those lists, and reports `device_offset` and `onset_delay_target` as `NOT_RUN` with the skipped count. `commit` is guarded by the `len(commit) < trials` early return. The dead skip branch is now commented as defence in depth. | **Yes.** Disabling the guard gives 1 error (`StatisticsError`) in `test_no_onset_estimate_is_not_run_and_does_not_raise`. | **VERIFIED FIXED** |
| **F03** (Minor) | **Yes.** `decisions.md:263-266` no longer carries a number ("Every Python test that touches an audio stream uses it"). | n/a | **VERIFIED FIXED** |

**`PROBE_COMMITTED_LATE` is reported honestly.**

- A late commit enters `commit` with its real delay, which is at least 0.63 s for the preflight probe. So it inflates median, p95 and max rather than hiding.
- It also enters `onset`, so `onset_delay_target` can move to WARN or FAIL.
- The `commit_delay` result names the count: "N committed only in the timeout race" and `data.committed_late`. `check_audio.py` does the same.
- Nothing is relabelled.

**The invariants still hold on this snapshot:**

| Invariant | Evidence |
|---|---|
| No output before the deadline | `_maybe_commit`: `if now < cand.deadline: return` (`audio_io.py:1462-1464`), inside the callback under the lock. This span is unchanged from `ae435bf` (the `audio_io.py` diff touches only position/end bookkeeping and adds the probe helper). `check_audio.py`'s `no_prompt_before_deadline` reproduced PASS. |
| Interval added exactly once | `timing.py:1123-1125` `return self.silence_since + self.threshold_s`; `note_offset` returns early when not armed (`:1113`). The `timing.py` diff touches only `PlaybackPosition`/`interpolate`. `pause_deadline_*` reproduced PASS. |
| Atomic publication | `os.replace(self.partial_path, self.path)` (`audio_io.py:1026`) is still the sole publication step. `recording_finalized_atomically` PASS. Durability is still the deferred C18. |
| No `measured` estimate | The only production `Estimate(` is at `audio_io.py:1501`, with `method=ESTIMATED`. |

## Scope A findings

### M1-avatar-002-R06-F01 — Minor — the caller-side halves of the F01 fix are untested: the `except AudioFault` wrappers and the `committed_late` counting can be deleted with 180/180 still passing

- **Location:**
  - `preflight.py:788-798` (`except AudioFault` → `commit_timing` FAIL);
  - `preflight.py:810-811` (`late += 1`);
  - the same two blocks in `tools/check_audio.py:430-434` and `:444-445`.
- **Requirement:** `EGM_WORKFLOW.md` §8 (a fix needs change *and* verification). The claim in `reviews/M1-audio-001/resolution.md` round 4 is that "Both callers turn any probe failure into a blocking FAIL, and new loop-level tests fail on each revert". `M1-avatar-002/resolution.md` F01(c) makes the same claim.
- **Evidence (scratch reverts):**
  - **A5:** replace `except AudioFault` with `except ZeroDivisionError` in `preflight.py`. Result: **180 OK**.
  - **A6:** make `late += 1` a no-op. Result: **180 OK**.

  No preflight-level test injects an `AudioFault` or reaches `PROBE_COMMITTED_LATE`. `CommitProbeTest.test_a_commit_in_the_timeout_race_is_late_not_a_timeout` covers the helper's outcome, not the caller's accounting. `check_audio.py`'s wrapper has no test at all, because it hard-codes `SoundDeviceBackend`. The packet records that wrapper's device run as NOT_RUN, which is honest. The code itself is correct by inspection: both wrappers do what is claimed.
- **Proposed fix:**
  1. Add a `ProbeLoopTest` case that patches `preflight.run_commit_probe` to raise `AudioFault` on trial 1, and assert a blocking `commit_timing` FAIL with `data.failed_trial == 1`.
  2. Add one that reuses the racing-cancel trick at preflight level (or patches the helper to return `PROBE_COMMITTED_LATE`), and assert `commit_delay.data.committed_late == 1` and the "timeout race" text.
  3. Optionally, give `commit_distribution` an injectable backend so the `check_audio.py` wrapper can share the same tests.
  4. Trim "new loop-level tests fail on each revert" to the reverts actually listed.
- **Verification:** each new test must fail under A5/A6 respectively.
- **Scope blocked:** none. The behaviour is correct today; this is regression protection.

---

# Scope B — `M1-avatar-002` via R05-F04..F13

## Per-finding status

| R05 ID | Fix present and correct? | Fails on revert? (my scratch runs) | Status |
|---|---|---|---|
| **F04** (Major) | **Yes.** `arm()` and the constructor set `armedAt`. With no snapshot, `fileTime()` faults `stale_clock` and stops once `staleAfterMs` has passed since arm (`clock-adapter.js:240-251`). `age()`/`isStale()` measure from arm. | **Yes:** removing the arm-staleness branch fails 1 JS test (`no first snapshot after arm…`). | **VERIFIED FIXED** |
| **F05** (Major) | **Yes, both sides.** The controller publishes the pre-callback window as playing, file time 0, `duration` of the clip, `pre_roll_s = latency_s`, and no `ended_reason` (`audio_io.py:1563-1575`). The adapter ignores a not-playing snapshot before it has seen its clip playing. | **Yes:** pending published as idle gives 2 Python failures (the direct test and the fixture guard); a zero pending pre-roll gives 2; dropping the adapter-side ignore gives 2 JS failures. | **VERIFIED FIXED**. It opens a new path; see **R06-F02**, whose stalled-before-first-callback case is new in this round. |
| **F06** (Major) | **Yes.** `_audible_end` is recorded when the last block is written (`audio_io.py:1442-1444`). `position()` reports `playing` through the tail with `file_time = duration − remaining` and `audible_end_s` (`:1550-1557`). `audible_end` equals `finished[-1]["end_block_time"]` (test-asserted). An explicit stop clears it (`:1390`). Fixture frames 45-46 are tail frames, asserted at 0.43/0.44; frame 47 (0.47 s = 0.02 + 0.45) is the first not-playing frame. | **Yes:** removing the tail branch gives 2 Python failures. | **VERIFIED FIXED** for the mouth. `audible_end` has the sharp edges in **R06-F04**. |
| **F07** (Major) | **Yes.** There are direct tests of `pre_roll_s` (Python), of `interpolate`'s pre-roll handling, and a fixture guard that compares `render(build_trace())` with the committed bytes. | **Yes:** `pre_roll_s` dropped gives 2 failures; `interpolate` ignoring pre-roll gives 1; reverting F05 or F06 (above) or deleting the fixture fails the guard. | **VERIFIED FIXED** |
| **F08** (Minor) | **Yes.** `if (this.stopped) { ignored++; return false; }` comes before any state change (`:177-180`). | **Yes:** 2 JS failures. | **VERIFIED FIXED** |
| **F09** (Minor) | **Yes.** `arm()` clears `snapshot`/`lastFileTime` and sets `minGeneration`. A non-finite or missing `generation` is malformed. | **Yes:** keeping `lastFileTime` gives 1 failure; no `minGeneration` gives 1; optional generation gives 1. | **VERIFIED FIXED** |
| **F10** (Minor) | **Yes.** The fixture read throws when the file is missing; `expect_stops` must be a non-empty array; `checked === asserted_frames`. | **Yes:** fixture deleted gives 1 JS failure plus 1 Python error. | **VERIFIED FIXED** |
| **F11** (Minor) | **Yes.** `unexpected_files()` walks `model/` and `vendor/`, and `main()` exits 1 on any `UNEXPECTED` path. `asset-provenance.json` names `../08_avisspeech/src/app.js` as the closure root, with the reason. | **Partly:** `test_snapshot.py` covers the helper, but removing `or unexpected` from the exit condition leaves **180 OK** (R06-F05c). | **FIXED**; exit path untested |
| **F12** (Minor) | **Yes.** (a) The ≈2L statement appears in D9, the adapter header, `transportBiasNote` and `avatar_clock.md`. (b) The attribution is corrected (`avatar_clock.md:227-232`). (c) `interpolate(floor=)` is added. | **Yes:** removing the floor fails 1 test. | **VERIFIED FIXED** |
| **F13** (Minor) | **Yes.** The round-2 packet pastes the full porcelain output and names the files that may change. Its "no commits" statement was overtaken during my window (see Provenance), but the digests governed as the packet said they would. | n/a | **FIXED** |

Restoring the whole reviewed-HEAD `clock-adapter.js` gives **12 JS failures**, matching `resolution.md`.

**Answers to the packet's scope-B questions, briefly.**

- **Q5 (audible-end design).** It is sound for the mouth and for M3: keep `playing` through the tail, publish `audible_end_s`, and stop immediately on an explicit stop. I checked `OutputPlayer.audible_end` in every state:

  | State | `audible_end` |
  |---|---|
  | pending | `None` |
  | playing | `started_at + duration` (a projection) |
  | tail | the recorded end of the last block |
  | idle after a natural end | that same value, still held |
  | after `stop()` | `None` |

  The edges are in R06-F04.
- **Q6 (lifecycle).**
  - `arm()` with and without a generation is coherent.
  - A controller stop that bumps the generation is honoured once the clip has been seen playing, because the not-playing branch runs before the supersede branch.
  - Supersession stops correctly.
  - Ignored versus rejected is used consistently.
  - **But** ignoring not-playing snapshots before `seenPlaying` does hide genuine ends. A short clip, or a stop issued before the first playing snapshot, becomes a `stale_clock` **fault** after 250 ms. That is acceptable for the mouth and wrong for the terminal-reason record (R06-F03).
- **Q7 (fixture guard).** Yes, it is now a standing check. Reverting F05 or F06, or deleting the fixture, fails the guard. Both ends are covered: frame 0 is the pending snapshot (`pre_roll_s 0.02`); frames 1-4 are asserted 0, 0, 0.01, 0.02; frame 45 is a delivered tail snapshot; frames 45-46 are asserted tail positions. Two limits remain:
  - with `pre_roll_s` dropped from the *playing* branch the fixture does not change, because no delivered snapshot falls between the first callback and `_started_at`; the direct Python test covers this instead;
  - the fixture inherits R05's construction limits, which `avatar_clock.md` restates.
- **Q8 (overstatement).** Mostly honest. The exceptions are in R06-F05.

## Scope B findings

### M1-avatar-002-R06-F02 — Major — a stalled output stream is published as `playing` at rate 1.0 indefinitely, so the mouth stays parked with no fault; the F05 fix extended this to a clip that never reaches its first callback

- **Location:** `audio_io.py:1563-1575` (the new pending branch: `playing=True, rate=1.0` whenever `_started_at is None`, with no time bound) and `:1577-1594` (the playing branch: `file_time = min(audible, written, …)` freezes at `written` when callbacks stop, but `playing=True, rate=1.0` continue). `OutputPlayer` has no liveness check, although `ContinuousRecorder.check_liveness` exists for capture.
- **Requirement:**
  - `goal.md` §7: an "explicit stale-update fault", and the adapter's own rationale that a silent Tanuki must not keep a speaking pose (`clock-adapter.js:46-52`).
  - `goal.md` §6: "Any unexpected recording, playback, clock, device … failure stops prompt output … and flags the attempt"; and "audio-clock health" at trial start.
  - The packet's question 4: "is there still any path where the mouth is left open or moving while the controller is silent".
- **Evidence (scratch probe, fake backend, no device):**
  - *Stalled before the first callback* (`play()` of a 1 s clip, then every block dropped):
    - for 1.95 s every snapshot reads `playing: true, rate: 1.0, file_time: 0.0, pre_roll_s: 0.02, audible_end_s: 1.02`;
    - `controller_time` keeps advancing;
    - `audible_end` stays `None`.

    I fed these 40 snapshots, one every 50 ms, to the real adapter. The result was **0 stops and 0 faults**, with `getTime()` pinned at 0.02 for the full 2 s. The renderer therefore samples `track(0.02 + 0.030)` indefinitely. On R05-F04's own bench track that is a near-open mouth.
  - *Stalled mid-clip* (30 blocks played, then every block dropped): `file_time` freezes at 0.30 while `playing: true, rate: 1.0` continue, and `audible_end_s` decays to **0.0 while still "playing"**. Through the adapter: 0 stops, 0 faults, `getTime()` pinned at 0.34 for 2 s.

  The staleness fault cannot fire, because the *snapshots* are fresh. It is the audio clock behind them that has stopped.
  - The pending variant is **new in this round**. Before F05, the same stall published "not playing", which by accident closed the mouth.
  - The mid-clip variant pre-existed; R05 did not raise it.
  - A stall is not hypothetical on this machine. R04-F01 and R05-F01 were both about callbacks that stop arriving (TeamViewer-redirected and Bluetooth endpoints).
- **Proposed fix.** Make the published position honest about callback liveness:
  1. Record the controller-time arrival of the last callback. `_last_block.entry_time` already exists, and the stream emits silence continuously, so callbacks arrive whether or not a clip is loaded.
  2. In `position()`, when a clip is loaded (pending or playing) and `now − last_entry` exceeds a bound (for example the greater of 4 blocks, twice the reported latency, or 50 ms), publish `playing=False, rate=0.0` with an `ended_reason` the adapter maps to `STOP_FAULT` (for example `"output_stall_fault"`), and log or record an `output_stalled` fault.
  3. Cap the pending branch the same way.
  4. Name the bound next to the `staleAfterMs` cadence note.

  An alternative is an explicit `DEFER` to an M3 output watchdog, with an owner. Under §8 that leaves this scope unpassed, and `avatar_clock.md` would have to say so.
- **Verification:** a Python test, essentially my probe: `play()`, drop blocks past the bound, and assert `position().playing is False` with a fault reason. Do the same mid-clip. Add a trace-style JS check that the adapter stops with `STOP_FAULT`. All must fail against the current file.
- **Scope blocked:** the §7 claim that a silent controller cannot leave the mouth parked. Nothing in scope A is affected.

### M1-avatar-002-R06-F03 — Minor — an end the adapter never saw start is recorded as a `stale_clock` fault: a clip that ends, or is stopped, before its first playing snapshot is delivered

- **Location:** `src/clock-adapter.js:199-206`. Every not-playing snapshot before `seenPlaying` is ignored, whatever its `ended_reason` and generation.
- **Requirement:** `goal.md` §6 says terminal reasons stay distinct, and "If Stop and a fault coexist, preserve the fault flag". The converse matters too: no fault flag should be invented. Packet Q6 asks exactly this.
- **Evidence (scratch probe through the real adapter):**
  - (a) A 30 ms clip with 50 ms snapshot cadence. The first snapshot is already `clip_end`, and all 6 are ignored. Result: `stops [[260, 'stale_clock']]`, `faults [[260, 'stale_clock']]`.
  - (b) An operator `stop()` issued before the first callback. The snapshots are `playing:false, ended_reason:'operator', generation 2` (play gave 1), all 7 are ignored, and the outcome is the same `stale_clock` fault at 260 ms.

  In both cases the renderer holds `track(0 + lead)` for about 250 ms first. The mouth outcome is acceptable. The record is not: a normal completion or an operator Stop becomes a renderer fault, which M4 could easily log as a control-connection fault (priority 2). It is rare at realistic clip lengths. Case (b) is an ordinary operator race.
- **Proposed fix:** the UI knows the generation (`play()` returns it). When `arm({generation})` was given one, honour a not-playing snapshot that has a **non-null** `ended_reason`, as follows:
  - when `g === generation`, report `clip_end` or the stated reason;
  - when `g > generation`, it is the controller's own stop.

  Keep ignoring `ended_reason == null` idle snapshots (R05-F05's case). Without an explicit generation, keep today's behaviour and document that `arm()` should be given one.
- **Verification:** Node tests:
  - `arm({generation:1})`, then `{playing:false, ended_reason:'clip_end', generation:1}` gives one `STOP_CLIP_END` and no fault;
  - `{…'operator', generation:2}` gives `STOP_REQUESTED`;
  - the existing test `after arm, a late snapshot or stop from the previous clip is refused` must still pass.
- **Scope blocked:** none for M1. It is an M4 logging contract.

### M1-avatar-002-R06-F04 — Minor — `OutputPlayer.audible_end` is lost on any later `stop()` or `play()`, is not written to the ledger, and the stop-during-tail case is untested

- **Location:** `audio_io.py:1390` (`stop()` clears `_audible_end` unconditionally, even on an idle player); `:1283` (`play()` clears it); `:1429-1450` (the clip-end path logs nothing); `:1600-1618` (the property).
- **Requirement:** `goal.md` §6 item 4 (recall time zero = the instruction's audible end) and §7 ("Record at least: … Instruction/story start/end"). `resolution.md` F06 presents this property as "the controller-time instant M3 needs".
- **Evidence:**
  - Scratch probe: a 0.1 s clip ends naturally, and `audible_end` = 0.12. After that, a defensive `stop("session_moving_on")` on the now-idle player sets `audible_end` to `None`. A controller that silences output before reading the instruction's end loses it.
  - The value survives only in the in-memory `finished[-1]["end_block_time"]`.
  - There is no ledger record of clip completion or of its audible end, so the durable timing log cannot reconstruct recall time zero.
  - Separately, the revert "`stop()` keeps `_audible_end`" leaves **180 OK** (B16). `test_an_explicit_stop_reports_stopped_at_once` stops mid-clip, where `_audible_end` is already `None`, so the claim "an explicit stop reports stopped at once" is untested for the tail. My probe confirms that the current code is correct there: `playing:false, ended_reason:'operator_in_tail'`.
- **Proposed fix:**
  1. Clear `_audible_end` in `stop()` only when a clip or tail is actually being cut (`self._clip is not None or now < self._audible_end`).
  2. Log an `output_clip_audible_end` (or `output_clip_finished`) ledger event with `end_block_time` when the last block is written.
  3. Add a test that stops during the tail and asserts `playing is False` and `audible_end is None`.
  4. Add a test that a stop on an idle player after a natural end keeps `audible_end`.
- **Verification:** the new tail-stop test fails under B16, and the idle-stop test fails against the current file.
- **Scope blocked:** none for M1. It becomes an M3 controller requirement.

### M1-avatar-002-R06-F05 — Minor — four small evidence and test-adequacy inaccuracies in the scope-B record

- **Location and evidence:**
  - (a) `validation/avatar_clock.md:149` cites the JS test `the mouth keeps moving through the audible tail of a clip` as evidence for R05-F06. The adapter ignores `audible_end_s`, so that test passes against the **pre-fix** adapter: it was not among the 12 failures when I restored HEAD `clock-adapter.js`. The real cross-language evidence for F06 is the regenerated trace (frames 45-46) plus the Python test. The citation should say so.
  - (b) `avatar_clock.md:118-119` says the clip-starting snapshot means "the adapter holds the mouth closed instead". It holds **file time 0**. The renderer samples `track(0 + 30 ms lead)`, which is the track's first pose, not necessarily closed. R05-F04 showed that on the bench track this is nearly fully open. Combined with R06-F02, that pose is held indefinitely on a stalled stream.
  - (c) The F11 fix's exit path is untested. `test_snapshot.py` tests `unexpected_files()`, but deleting `or unexpected` from `verify_snapshot.py`'s exit condition leaves **180 OK** (B17). The "exit 1" claim rests on a one-off manual run.
  - (d) Two wording errors:
    - the `make_position_trace.render` docstring says the guard lives in `tests/test_timing.py`; it is in `tests/test_audio_io.py`;
    - `avatar_clock.md:58` is garbled ("Following the six addons' following their relative imports…").
- **Requirement:** `EGM_WORKFLOW.md` §6/§8 and `AGENTS.md` (do not overstate evidence; a fix needs verification).
- **Proposed fix:**
  1. Re-cite F06 against the trace and Python test.
  2. Reword (b) to "holds file time 0 (the track's first pose)".
  3. Add a `main([...])` test on a temporary root that asserts exit code 1 for a stray `vendor/` file (`ROOT` would need to be injectable).
  4. Fix the two wording errors.
- **Verification:** re-read, and the new exit-code test fails under B17.
- **Scope blocked:** none.

## Revert and probe experiment log (scratch copies only)

| # | Change in scratch copy | Python | JS |
|---|---|---|---|
| A1 | `idle_limit = limit` | **3 failures** (2 CommitProbe, 1 ProbeLoop) | — |
| A2 | no cancel on timeout | **3 failures** | — |
| A3 | too-late cancel counted as a timeout | **1 failure** | — |
| A4 | `preflight.py` from `ae435bf` | **4 errors**; ProbeLoop raises `AudioFault: cannot arm a prompt while output is playing` | — |
| A5 | `except AudioFault` disabled (preflight) | **180 OK** → R06-F01 | — |
| A6 | `late += 1` removed (preflight) | **180 OK** → R06-F01 | — |
| A7 | `_report_probes` empty guard removed | **1 error** | — |
| A8 | `PROBE_STUCK` not reported (preflight) | **1 failure** | — |
| B1 | `clock-adapter.js` from `ae435bf` | — | **12 fail** |
| B2-B8 | latch / arm-staleness / generation required / seenPlaying ignore / supersede / arm clears position / arm sets minGeneration | — | **2/1/1/2/1/1/1 fail** |
| B9 | F05 pending published as idle | **2 errors** (incl. fixture guard) | 30 pass |
| B10 | F06 tail removed | **2 failures** (incl. fixture guard) | 30 pass |
| B11 | `pre_roll_s` dropped (playing branch) | **2 failures** (fixture guard *not* among them) | 30 pass |
| B12 / B13 | `interpolate` ignores pre-roll / no floor | **1 / 1 failure** | — |
| B14 | fixture deleted | **1 error** | **1 fail** |
| B15 | `audible_end` returns `None` when idle | **1 error** | — |
| B16 | `stop()` keeps `_audible_end` | **180 OK** → R06-F04 | — |
| B17 | verifier exit ignores `UNEXPECTED` | **180 OK** → R06-F05c | — |
| B18 | pending `pre_roll_s` = 0 | **2 failures** | 30 pass |

Every revert `resolution.md` lists reproduces as a failure in my runs, with matching counts where it gives them. The cases that pass (A5, A6, B16, B17) are reverts `resolution.md` does not list. They are reported above as test gaps, not as claims that were false.

## Open research decisions / evidence gaps

These are separate from the code defects above.

- **Research-owned and unchanged:**
  - the `goal.md` §14 decisions;
  - the prompt-after-threshold interpretation, the overlap policy and the scored-interval boundary;
  - `recall_cap_origin: instruction_audible_end`.

  No approval exists, and none is created here.
- **Deferred engineering gates:** C12, C16 and C18, deferred to M3 with the developer as owner. The M3/M6 crash-recovery gate is still not passed. I found no evidence that any of them has worsened.
- **The `staleAfterMs` and cadence binding** is recorded for M3/M4. R06-F02's stall bound belongs beside it, since both are "two settings that must agree".
- **The pending pre-roll is an underestimate by up to one block.** `pre_roll_s = latency_s` ignores the wait until the next callback, up to one 10 ms block. On real hardware the mouth can therefore lead at clip start by up to one block. The monotonic guard then holds it there rather than correcting it. This sits inside D5's stated ~12 ms estimator disagreement and the frozen 30 ms lead, so it is a gap, not a defect. It should be stated in `avatar_clock.md`'s limitations.
- **NOT_RUN, confirmed accurate and material:**
  - `check_audio.py --commit-trials` and `preflight.py` on real hardware after the refactor;
  - `tools/avatar_clock_check.html` (not opened by me either);
  - visual and acoustic synchronisation;
  - the real transport;
  - `playTrack` under a real frame loop;
  - microphone capture (BLOCKED).

  Device figures were taken over TeamViewer and must be repeated at the physical machine.
- **No participant-use approval and no universal safety guarantee** follows from this review.

## Verdict

### Scope A — `M1-audio-001` (R05-F01..F03): **PASS_FOR_SCOPE**

R05-F01 (Major), F02 and F03 are fixed by the mechanisms described. My own traces found no non-STUCK probe outcome that leaves the player able to make the next `begin_attempt()` or `arm()` raise. `PROBE_STUCK` and `AudioFault` become blocking FAILs that name the trial. `PROBE_COMMITTED_LATE` is counted with its real delay and disclosed. Every revert in `resolution.md` fails in my scratch runs, including the reviewed-HEAD `preflight.py` raising R05-F01's exact `AudioFault`. The four invariants (no output before the deadline, the interval added once, atomic publication, no `measured` estimate) still hold.

The one remaining finding is Minor (R06-F01: the caller-side wrappers have no test), so no Blocker or Major remains in this scope. This verdict covers the synthetic, fake-backend behaviour of the shared probe loop and its two callers on this snapshot. It does **not** cover a real-device run of `preflight.py` or `check_audio.py --commit-trials` after the refactor (NOT_RUN), any acoustic figure, or the deferred C12/C16/C18 gates.

### Scope B — `M1-avatar-002` (R05-F04..F13): **NEEDS_FIXES**

All ten R05 findings are fixed, and nine are protected by tests that fail on revert. F11's exit path is the exception (R06-F05c). The adapter lifecycle is coherent, the audible-end design is sound, and the fixture is now a standing cross-language guard that covers both ends of the clip.

One new Major blocks a pass: **R06-F02**. When the output stream stalls, `position()` keeps publishing `playing` at rate 1.0 with fresh timestamps, so the adapter's staleness fault never fires and the mouth stays parked on a silent Tanuki indefinitely. The F05 fix extended this to a clip that never reaches its first callback, and I reproduced both the pending and the mid-clip variants through the real adapter. The fix is narrow: a callback-liveness bound in `position()`. Three Minors accompany it:

- R06-F03: a short or early-stopped clip is recorded as a `stale_clock` fault;
- R06-F04: `audible_end` is fragile and not ledgered;
- R06-F05: four evidence and test-adequacy inaccuracies.

**What neither verdict covers:**

- any acoustic or visual claim;
- the adapter against the real renderer (the bench page is unopened);
- the real transport and its latency and jitter;
- `playTrack` under a real frame loop;
- microphone capture;
- the M3 controller, server, UI and stimulus manifest;
- every research-owned decision in `goal.md` §14.

No participant-use approval follows from this review.
