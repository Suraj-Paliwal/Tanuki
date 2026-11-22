# Goldfish review — M1-avatar-002 / fix-verification / R07 / round 3

This is the final iteration for this scope under `EGM_WORKFLOW.md` §8. It also includes a narrow regression check for `M1-audio-001` (scope A).

## Provenance and scope

- **Fresh context: yes.** This is a fresh agent session with no development-chat history. As a fix-verification reviewer I read R06's report, both `resolution.md` files and `git diff 2b1a6a2 -- 09_nemotron`. I checked every claim against the code and against my own runs. The only file I wrote inside `09_nemotron` is this report.
- **Snapshot: unchanged.**
  - I recomputed all 21 SHA-256 digests in the packet manifest before my checks and again after them, just before writing this report. **All 21 matched the packet both times.**
  - The four other renderer sources (`src/body.js`, `bands.js`, `formants.js`, `quality.js`) and the six `validation/*.json` files match the digests in `packet-round-2.md`, as the packet says.
  - HEAD is `2b1a6a2`. `git status --porcelain` was identical at start and end: the 16 lines the packet lists plus the untracked `packet-round-3.md`.
  - `git diff 2b1a6a2 --stat` shows 15 files changed, matching the packet's change column.
  - Pre-existing `__pycache__` directories under the root, `tests/` and `tools/` all have mtimes of 00:20:50 JST or earlier. They are not mine: every Python run I made used `PYTHONPYCACHEPREFIX=C:\Users\suraj\AppData\Local\Temp\goldfish-R07\pyc...`.
- **Stage:** fix-verification of R06-F02..F05 (`M1-avatar-002`), plus the scope-A regression check (is `run_commit_probe` unchanged).
- **Lenses:**
  - timing and clock correctness and liveness;
  - terminal reasons and fault honesty (`goal.md` §6);
  - the avatar clock adapter (§7);
  - evidence honesty (`EGM_WORKFLOW.md` §6/§8);
  - test adequacy (does each fix's test fail on revert).
- **Readiness question (packet):** are R06-F02..F05 fixed by the mechanisms described, would the named tests fail on revert, and did the fixes introduce anything new, especially false stall faults or a new parked-mouth path?
- **Files inspected:**
  - Process and records: `reviewers/GOLDFISH.md`, `EGM_WORKFLOW.md`, `AGENTS.md`, `packet-round-3.md`, R06's report, `reviews/M1-avatar-002/resolution.md` (round-2 section), `reviews/M1-audio-001/resolution.md` (diff).
  - Code: `audio_io.py` (`BlockTiming`, `SoundDeviceBackend._timing`, `FakeStream.pump`, the whole of `OutputPlayer`, `run_commit_probe`), `timing.py` (`MonotonicClock`, `TimingLedger`), `preflight.py` `measure_output`, the full `src/clock-adapter.js`, and `tools/verify_snapshot.py`.
  - Tests: `tests/test_audio_io.py` (`AvatarClockTest`), `tests/test_snapshot.py` (`ExitCodeTest`), and the relevant tests in `tests/test_clock_adapter.mjs`.
  - Evidence: the `validation/avatar_clock.md` and `decisions.md` diffs, `validation/audio_spike.md` Finding 2 and the `max_interval_ms` values in `validation/*.json`, and the output device key in `config/experiment.json`.
  - No referenced source was unavailable.
- **Executed in place, from `09_nemotron`, permitted commands only:**

  | Command | Result |
  |---|---|
  | `python -m unittest discover -s tests -p "test_*.py"` | **190 OK** (per file: 77 / 71 / 37 / 5) |
  | `node --test tests/test_clock_adapter.mjs` | **32 pass, 0 fail** |
  | `python tools/check_audio.py` | **8 PASS, 2 NOT_RUN, `INCOMPLETE`, exit 0** |
  | `python tools/verify_snapshot.py --baseline` | **23/23, PASS, exit 0** |
  | `git status --porcelain`, `git diff 2b1a6a2 -- 09_nemotron` | as above |

  The packet's results are reproduced exactly. I also ran read-only `git show 2b1a6a2:09_nemotron/audio_io.py` (redirected to scratch), `git diff --stat` and `git log -1`.
- **Scratch experiments.** I copied the tree, excluding `model/`, `vendor/` and `__pycache__`, to `C:\Users\suraj\AppData\Local\Temp\goldfish-R07\tree`. All 21 manifest digests matched in the copy.
  - Each revert ran in its own copy under `...\goldfish-R07\exp\<name>`, using `...\goldfish-R07\scripts\revert.py`.
  - The probes are `scripts\probe.py` (Python, `FakeBackend` only, run with `-I`) and `exp\jsprobe\probe.mjs` (the real adapter imported from the scratch tree).
- **NOT_RUN by me, deliberately:** `preflight.py`, `make_position_trace.py`, `check_audio.py` with any device flag, and `tools/avatar_clock_check.html`. I opened no audio device or microphone, and installed and downloaded nothing.

## My understanding

The Python controller owns audio output through a session-long stream that emits silence when idle. It publishes `PlaybackPosition` snapshots, and the browser adapter turns them into `playTrack`'s `getTime`.

This round adds three things:

- **A callback-liveness bound (R06-F02).** Fresh snapshots of a stopped audio clock must not read as "playing" forever. Once a loaded clip (pending, playing or in its tail) has had no output callback for longer than `stall_bound_s`, `position()` publishes not-playing with `ended_reason: "output_stall_fault"`, which the adapter maps to `STOP_FAULT`. It also records one fatal `output_stalled` fault per generation.
- **Honouring an unseen end (R06-F03).** An adapter armed with an explicit generation honours a not-playing snapshot that states an end before it has seen the clip play. It still ignores reasonless idle snapshots and anything older than the armed generation.
- **Keeping the audible end (R06-F04).** `stop()` keeps the instruction's audible end (recall time zero) unless it actually cuts a clip or its tail. The end is also written to the ledger as `output_clip_finished`.

For scope A, none of this may change what the shared `run_commit_probe` loop does.

## Per-finding verification (R06-F02..F05)

| R06 ID | Mechanism present and correct? | Fails on revert? (my scratch runs) | Status |
|---|---|---|---|
| **F02** (Major) | **Yes.** `position()` calls `_output_stall(now)` before any other branch (`audio_io.py:1571-1576`). The reference is `max(last_block.entry_time, _loaded_at)`, where `_loaded_at` is set in `play()` (`:1294`) and in `_maybe_commit` (`:1544`), so a clip loaded after a quiet period is timed from its load. Both times are `perf_counter` in the same process, so they share a clock domain. Idle with no clip is never a stall (`:1654`). | **Yes.** No stall check: **2 failures**. `_loaded_at` not used: 1. Fault recorded on every poll: 1. `fatal=False`: 1. No fault record: 1. Bound of 21 ms or 11 ms: 1 each (the "jitter inside the bound" assertion). | **VERIFIED FIXED.** It has test gaps (R07-F01) and a resume gap (R07-F02). |
| **F03** (Minor) | **Yes.** `armedGeneration` is set only by `arm({generation})` and cleared by `arm()` (`clock-adapter.js:146-153`). The unseen-end rule needs a named generation, `g >= armedGeneration`, and a non-null `ended_reason` (`:218-228`). Reasonless idle snapshots are still ignored (R05-F05), and a late stop from a previous clip is still refused by `minGeneration` (`:199-203`). | **Yes.** `statedEnd` forced false: **1 JS failure**. Reason check removed: **1 JS failure**, so the R05-F05 guard is protected. Removing `g >= armedGeneration` passes, but it is redundant with `minGeneration`, which already rejects `g < armedGeneration`. Not clearing `armedGeneration` on a plain `arm()` passes all tests, but probe J5 shows today's code handles that mixed case correctly. | **VERIFIED FIXED** |
| **F04** (Minor) | **Yes.** `cutting = clip loaded or now < audible_end` (`:1390-1391`), and the end is cleared only when cutting (`:1406-1407`). `output_clip_finished` is logged with `audible_end`, `written_at`, `method=ESTIMATED` and `timing_method` (`:1464-1469`). The `method` value is honest: it is a per-block DAC estimate, not a measurement. | **Yes.** Always clear (pre-fix): **1 failure** (idle-stop test). Never clear (R06's B16): **1 failure** (tail-stop test). No ledger event: 1. `method` set to `"measured"`: 1. | **VERIFIED FIXED** (but see the "durable" wording in R07-F04) |
| **F05** (Minor) | **Yes, all four.** (a) The F06 row re-cites the Python test and the trace, and says why the JS tail test is not evidence. (b) "holds file time 0 - the track's first pose, which is not necessarily a closed mouth". (c) `main(argv, root=)` is injectable, and `ExitCodeTest` asserts exit 0 and exit 1. (d) The docstring names `test_audio_io.py`, and line 58 is rewritten. | **Yes.** The verifier's exit path ignoring `unexpected` (B17): **1 failure**. | **VERIFIED FIXED** |
| R06-F01 (scope A, Minor; closed with tests) | `ProbeCallerTest` exists. | A5: **1 error**. A6: **1 failure**. | Confirmed |

Every revert listed in `resolution.md`'s round-2 table reproduces as a failure in my runs, with the same counts.

### Answers to the packet's questions

**Q1, R06-F02.**

- *Any remaining path where a loaded clip is published as playing while its clock has stopped?* Only within the bound, plus one case after resumption (next bullet but one). Both R06 probe variants, the pending and the mid-clip stall, now publish `output_stall_fault`. In the tail, the check exists but cannot fire in practice. R07-F01 explains why.
- *Is the bound sound?*
  - With `FakeBackend` at 20 ms latency, the bound is 50 ms. My probe P2 put a first callback 40 ms or 50 ms after the previous entry: no fault. At 60 ms: fault.
  - For the configured device (`config/experiment.json`, WASAPI VZ239, reported 22 ms), the bound is 50 ms. The recorded worst callback intervals on WASAPI are 14.1 ms, 14.5 ms and 11.9 ms (`audio_check_survey.json`, `audio_check_wasapi.json`, `preflight_wasapi.json`), so the margin is about 3.5×.
  - A slow first callback after `play()` is covered by `_loaded_at`: in P2b, a `play()` 5 s after the last callback is not a stall at once.
  - The bound is **not** under 250 ms for high-latency host APIs: it is 360 ms for MME at 180 ms latency and 480 ms for DirectSound. See R07-F04 and the gaps section.
  - False positives under real jitter and load over a long session remain **NOT_RUN**, as the packet states.
- *Recorded once, fatal, honest?* Yes. There is one fault per generation, test-asserted and revert-checked. The detail states the silent duration and the bound. Its `at` is the poll instant, not the onset of the stall, and the detail makes that recoverable. The fault is recorded only when `position()` is polled, which is acceptable while the avatar always polls.
- *Callbacks resume after a stall?* My probe P1 gave this sequence:
  - the published state flips back to `playing: true, ended_reason: None` at the **same** generation;
  - no second fault is recorded, the player stays in `playing`, and audio continues;
  - the adapter stays latched, so the mouth stays stopped.

  See R07-F02.

**Q2, R06-F03.** Fixed without reopening R05-F05. J4: a late gen-6 stop after `arm({generation:7})` is rejected. Test c: a reasonless idle snapshot at the armed generation is ignored. J3: a stall snapshot never seen while the clip was playing is honoured as `fault` when the generation is armed. Without a generation (J2), it becomes a `stale_clock` fault after 250 ms, so it is still a fault.

**Q3, R06-F04.**

- The audible end survives a stop that cuts nothing: P5 ran two idle stops and the end was kept.
- It is cleared by a stop that cuts a clip, a pending clip, or its tail.
- It is ledgered with `method: estimated`.
- The next `play()` clears it, as documented, so M3 must read it before the next play.

**Q4, R06-F05.** All four corrections are accurate. Remaining wording issues are in R07-F04.

**Q5, scope A.** Unchanged; see the next section.

## Scope A regression check (`M1-audio-001`)

- `run_commit_probe` (`audio_io.py:1728-1778`) does not appear in the diff. It never calls `position()` or `stop()`, so neither the stall bound nor the `stop()` change can run inside the probe loop. `preflight.measure_output` neither polls `position()` nor reads `player.faults`.
- The diff touches the probe path in only two ways:
  - `_maybe_commit` now also sets `_loaded_at`, which only `_output_stall` reads;
  - the callback appends one `output_clip_finished` record to the **in-memory** ledger when a clip finishes. Neither `preflight.py` nor `check_audio.py` reads or serialises the ledger.
- **Differential probe.** I ran the same `FakeBackend` schedules through `run_commit_probe` with the base (`2b1a6a2`) `audio_io.py` and with the current one: normal, stuck, timed-out, slow commit, and a race variant. For every case, the following were **identical**: outcomes, details, `committed_at`, `device_offset_s`, `onset_delay_s`, player state, fault list, and the ledger kind sequence once `output_clip_finished` is excluded. The only difference is one `output_clip_finished` per finished clip.
- **Base-module suite run.** In a scratch copy with the base `audio_io.py`, every `CommitProbeTest`, `ProbeLoopTest` and `ProbeCallerTest` test passes. The only failures are the 5 new avatar tests that need this round's code.
- `preflight.py` and `tools/check_audio.py` match their manifest digests, which the packet marks unchanged.
- **Result: no regression.** `run_commit_probe`'s behaviour is unchanged.

## Findings

### M1-avatar-002-R07-F01 — Minor — the stall contract's cross-language half and its bound's upper limit are unguarded: three reverts pass all 222 tests

- **Location:**
  - `audio_io.py:1065` (`OUTPUT_STALL_FAULT`);
  - `:1629-1641` (`stall_bound_s`);
  - `:1652-1654` (the tail branch of `_output_stall`);
  - `tests/test_clock_adapter.mjs:427-439`.
- **Requirement:**
  - `goal.md` §6: terminal reasons stay distinct, and a fault must not be recorded as something else;
  - `EGM_WORKFLOW.md` §8: a fix needs change and verification;
  - the packet's "does each fix's test fail on revert" lens.
- **Evidence (scratch reverts, each with 190 Python OK and 32 JS pass):**
  1. **Changing `OUTPUT_STALL_FAULT` to `"output_stalled"`.** The Python tests compare against the constant, and the JS test hard-codes `'output_stall_fault'`. Yet `endedReasonToStop` maps a reason to `STOP_FAULT` only when it matches `/fault/i`. After that rename, a real stall would reach the renderer as `STOP_REQUESTED`, the same as an operator Stop, and no test would notice. The contract between the two languages ("the reason must contain `fault`") is stated in a comment (`:1062-1064`) but not checked. The committed cross-language fixture has no stall frame (`expect_stops: ['clip_end']`).
  2. **Making `stall_bound_s` return 1.0 s.** The stall tests size their drop as `stall_bound_s / BLOCK_S + 2`, so they scale with any bound. Nothing pins the bound's formula, or the documented "well under 250 ms" for the configured device.
  3. **Removing the tail branch (`in_tail = False`).** This passes, and the branch is effectively unreachable. In the tail, the time since the last callback is at most `audible_end − last_entry ≈ per-block offset + one block`. The bound is at least `max(4 blocks, 2 × reported latency)`. So the tail branch can fire only if the per-block offset far exceeds the reported latency. My probe P3 found no stall fault through the whole tail with zero callbacks at 20, 45 and 200 ms latency. `resolution.md` and `avatar_clock.md:136-137` still describe the tail as covered ("starting, playing or in its tail").
- **Proposed fix:**
  - (1) Add a stall segment to `make_position_trace.build_trace()`, so the fixture's `expect_stops` includes `fault` and both languages check the real string. Failing that, add a Python test asserting `re.search("fault", OUTPUT_STALL_FAULT, re.I)`.
  - (2) Add a test pinning `stall_bound_s == 0.050` for a 480/48 kHz stream at 22 ms reported latency, and asserting it is `< 0.25` there.
  - (3) Either test the tail branch with a `FakeBackend` whose per-block offset exceeds its reported latency, or drop "or in its tail" from the docs and say the branch is defensive.
- **Verification:** each new check must fail under the corresponding revert above.
- **Scope blocked:** none. The behaviour is correct today; this is regression protection.

### M1-avatar-002-R07-F02 — Minor — after callbacks resume, the published position un-faults a clip the player has recorded as fatally stalled, and nothing says who stops output

- **Location:** `audio_io.py:1643-1673`. The stall is recomputed on every poll and not latched for the generation. `OutputPlayer` stays `_PLAYING` after its own fatal `output_stalled` fault. Neither D10 nor `avatar_clock.md` mentions resumption.
- **Requirement:** `goal.md` §6: an unexpected playback or clock failure "stops prompt output … and flags the attempt". The packet's Q1 asks what happens on resume.
- **Evidence (probe P1):**
  - a 1 s clip runs 30 blocks, then 7 blocks are dropped: `playing: false, output_stall_fault`, generation 1, one fatal fault;
  - 3 blocks are delivered: `playing: true, ended_reason: None`, generation 1, `file_time 0.33`, state `playing`, and still one fault;
  - a second stall in the same generation records no second fault.

  The adapter is latched, so the mouth stays stopped while the clip remains audible. Tanuki keeps speaking with a frozen first-pose or last-pose mouth until something calls `stop()`. The adapter's documented recovery is "pass the current generation to resume the same clip after a stale stop". A UI that uses that recovery would re-arm with generation 1 and animate a clip whose attempt is already fatally faulted, because the controller now publishes it as healthy.
- **Proposed fix (either):**
  - **(a)** Latch the stall per generation in `position()`: keep publishing `output_stall_fault` for `_stall_reported == generation` until `stop()` or `play()`/commit bumps it. Then state in D10 that M3 must `stop()` on `output_stalled`.
  - **(b)** Keep the behaviour, but document in D10 and `avatar_clock.md` that a stall is terminal for the attempt, that M3's `on_fault` handler must `stop()`, and that the UI must not re-arm a fault-stopped clip.
- **Verification:**
  - For (a), a test: stall, resume with 3 blocks, then assert `position().ended_reason == OUTPUT_STALL_FAULT` and a single fault. It fails against the current file.
  - For (b), a re-read of the documents.
- **Scope blocked:** none for M1. It is a requirement for the M3 controller and M4 UI. Also note that `_fault` now runs `on_fault` from a controller thread **while the player lock is held**. A handler that calls `close()` would call `stream.stop()` under that lock while a resumed callback waits on it. M3's handler should not do that.

### M1-avatar-002-R07-F03 — Minor (pre-existing, not introduced this round) — with a named generation, a newer clip's *playing* snapshot is accepted as the armed clip when no snapshot of the armed clip was delivered

- **Location:** `src/clock-adapter.js:237-250`. The supersede check needs `this.generation !== null`, which is false until a playing snapshot has been accepted.
- **Requirement:** the adapter's own invariant (header, and `decisions.md` D10): a different clip's position must never drive the current track (R05-F09, §7).
- **Evidence (probe J1):** after `arm({generation: 5})`, a first snapshot `{playing: true, generation: 6, file_time: 0.2}` is **accepted**. After 100 ms, `getTime()` = 0.300 on clip 5's track, with no stop. This needs clip 5 to finish with none of its snapshots delivered, and clip 6 to start before the UI re-arms. That is rare, but it is the very-short-clip case R06-F03 addressed for the *end* signal. This round's `armedGeneration` makes it cheap to close.
- **Proposed fix:** in the playing branch, when `armedGeneration !== null && !seenPlaying && g > armedGeneration`, call `_stop(STOP_SUPERSEDED)`.
- **Verification:** a JS test of J1 that expects `[STOP_SUPERSEDED]`. It fails against the current file. The existing `arm()`-without-generation behaviour is unchanged.
- **Scope blocked:** none.

### M1-avatar-002-R07-F04 — Minor — three wording overstatements in this round's records and comments

- **Location and evidence:**
  - **(a) `audio_io.py:1462`.** The comment says "Durable, not only in memory" for the `output_clip_finished` record. `TimingLedger` is documented as "Ordered in-memory timing events. Durable append-only storage is M3's job" (`timing.py:1385-1388`), and C18 (durability) is deferred. The ledger event closes R06-F04's "not ledgered" point. It does not make the end durable.
  - **(b) `validation/avatar_clock.md:138-139`.** It says the bound is "the larger of four blocks, twice the reported latency and 50 ms, well under the adapter's 250 ms". That holds only for reported latency of 125 ms or less. On this PC's MME (180 ms) and DirectSound (240 ms) endpoints (`audio_spike.md` Finding 2), the bound is 360 ms and 480 ms. The limitations paragraph (`:257-259`) correctly says nothing enforces this, so the sentence should be conditional ("50 ms on the configured WASAPI device").
  - **(c) The `stall_bound_s` docstring (`audio_io.py:1637-1638`).** It justifies the 250 ms relationship with "or a stall would read as a stale transport instead of a fault". During an output stall the snapshots stay fresh, so a larger bound does not cause a stale-transport stop. It only parks the mouth for longer before the fault stop. The real reason to keep the bound small is how long the mouth is parked.
- **Requirement:** `EGM_WORKFLOW.md` §6/§8 and `AGENTS.md`: do not overstate evidence.
- **Proposed fix:** reword the three passages as described. Optionally, have preflight warn when `stall_bound_s ≥ staleAfterMs`.
- **Verification:** re-read.
- **Scope blocked:** none.

## Revert and probe experiment log (scratch copies only)

| # | Change | Python | JS |
|---|---|---|---|
| F02a | no stall check in `position()` | **2 failures** | 32 pass |
| F02b | `_loaded_at` not used | **1 failure** | — |
| F02c | fault recorded on every poll | **1 failure** | — |
| F02d | `fatal=False` | **1 failure** | — |
| F02e | no fault record | **1 failure** | — |
| F02f / F02g | bound 21 ms / 11 ms | **1 / 1 failure** | — |
| F02h | bound 1.0 s | 190 OK → R07-F01 | — |
| F02i | tail branch removed | 190 OK → R07-F01 | — |
| F02j | reason renamed `output_stalled` | 190 OK | 32 pass → R07-F01 |
| F03a | `statedEnd` always false | 190 OK | **1 fail** |
| F03b | `ended_reason` check removed | 190 OK | **1 fail** |
| F03c | `g >= armedGeneration` removed | 190 OK | 32 pass (redundant with `minGeneration`) |
| F03d | plain `arm()` keeps `armedGeneration` | 190 OK | 32 pass (untested mixed mode; J5 shows correct behaviour today) |
| F04a | `stop()` always clears the end | **1 failure** | — |
| F04b | `stop()` never clears it (B16) | **1 failure** | — |
| F04c | no `output_clip_finished` | **1 failure** | — |
| F04d | ledger `method` set to `"measured"` | **1 failure** | — |
| B17 | verifier exit ignores `unexpected` | **1 failure** | — |
| A5 / A6 | preflight `except AudioFault` disabled / `late += 0` | **1 error / 1 failure** | — |
| Base | `audio_io.py` from `2b1a6a2` | 5 failures, all new avatar tests; all probe-loop tests pass | — |

| Probe | Result |
|---|---|
| P1 | Stall, then resume: playing again at the same generation, 1 fault, state `playing` (R07-F02) |
| P2 | First callback 40 / 50 / 60 ms after the last entry (bound 50 ms): no fault / no fault / fault |
| P2b | `play()` 5 s after the last callback, polled at once: playing, no fault |
| P3 | No stall fault reachable in the tail at 20, 45 or 200 ms latency |
| P4 | Bound at reported latency 0 / 22 / 40.7 / 180 / 240 ms: 50 / 50 / 81.4 / 360 / 480 ms |
| P5 | Two idle stops keep the audible end; the next `play()` clears it |
| J1 | Newer playing generation accepted for an armed, unseen clip (R07-F03) |
| J2 | `arm()`, unseen stall: `stale_clock` fault at about 250 ms |
| J3 | `arm({generation})`, unseen stall: `fault` stop |
| J4 | Late previous-generation stop after `arm({generation})`: rejected |
| J5 | Plain `arm()` after `arm({5})`: the unseen gen-6 stop is ignored, which is correct |
| Scope-A differential | Base and current `run_commit_probe` identical on 5 schedules |

## Open research decisions / evidence gaps

These are separate from the code defects above.

- **Stall bound on real hardware: NOT_RUN** (packet-acknowledged). The ~3.5× margin over recorded WASAPI worst-case intervals comes from 1-second runs taken over TeamViewer. It does not cover a long session under controller load (GIL contention, VAD, disk). A false positive here is a **fatal** attempt fault, so M3/M6's dry session should record the maximum gap between `last_block.entry_time` values on output over a full session. Gate: the M6 release timing bounds.
- **High-latency host APIs.** On MME or DirectSound the bound exceeds 250 ms, which parks the mouth for up to 360-480 ms before the fault. The configured device is WASAPI, so this only matters if the device pin falls back. This relates to R07-F04b and the "not enforced" relationship the packet records for M3/M4.
- **Fault timing.** Faults are detected by polling, and their `at` is the poll time. M3 should not use `output_stalled.at` as the onset of the stall.
- **Unchanged and still deferred:**
  - C12, C16 and C18 (M3, developer-owned);
  - the snapshot-cadence and stall-bound relationships to `staleAfterMs`;
  - all research-owned `goal.md` §14 decisions, including `recall_cap_origin`.

  No approval exists, and none is created here.
- **NOT_RUN or BLOCKED, confirmed accurate:**
  - real-device `preflight.py` and `check_audio.py --commit-trials`;
  - the bench page;
  - visual and acoustic synchronisation;
  - the real transport and a real frame loop;
  - microphone capture (BLOCKED).

## Verdict

### `M1-avatar-002` (R06-F02..F05): **PASS_FOR_SCOPE**

R06-F02 (Major), F03, F04 and F05 are fixed by the mechanisms described. Every revert listed in `resolution.md` fails in my scratch runs with matching counts, and the extra reverts I added for each mechanism (fatal flag, once-per-generation, load-time reference, ledger `method`) also fail.

The fixes introduced no false stall in normal operation:

- an idle stream is never a stall;
- a late first callback within the bound is not a stall;
- the configured device's bound has about 3.5× margin over recorded jitter.

I also found no new parked-mouth path. Pending and mid-clip stalls now stop the mouth with a fault. An unseen stated end stops it with the correct reason. Without a named generation, the worst case is a `stale_clock` fault, as before.

The four new findings are all Minor:

- R07-F01: test gaps in the stall contract;
- R07-F02: a stall is not latched after resumption, and nobody is named to stop output;
- R07-F03: a pre-existing adapter supersede gap;
- R07-F04: wording.

None blocks this scope. They should be recorded with dispositions; F02's documentation step and F01's string-contract check are cheap.

This verdict covers synthetic, fake-backend and Node behaviour on this snapshot. It does **not** cover:

- the stall bound under real jitter and load;
- any acoustic or visual synchronisation;
- the bench page, the real transport or a real frame loop;
- microphone capture;
- the M3 controller's response to `output_stalled`;
- C12/C16/C18;
- any research-owned decision.

### Scope A regression (`M1-audio-001`): **no regression**

`run_commit_probe` and the probe loop behave identically to `2b1a6a2`. This is shown by inspection, by a differential run on five schedules, and by the full probe-loop test set passing against the base module. R06's PASS_FOR_SCOPE stands, and its stated NOT_RUN limits are unchanged.

No participant-use approval and no universal safety guarantee follows from this review.
