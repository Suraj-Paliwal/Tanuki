# M1-avatar-002 — R05 findings, dispositions and fixes

Review [R05](goldfish-combined-R05-round-1.md) covered two scopes under one
[packet](packet.md) and returned two verdicts, both **NEEDS_FIXES**:

- **Scope A** — fix verification of `M1-audio-001` round 3. Four of five
  round-3 findings verified fixed; one new Major (F01) and two Minors (F02,
  F03).
- **Scope B** — first review of the avatar clock adapter and renderer
  snapshot. Four Majors (F04-F07) and six Minors (F08-F13).

R05 confirmed all 32 packet digests before and after its checks and reproduced
every executed result in the packet. Its report is preserved unedited; this
file records only what was done about it.

**Scope A and the bounded loop.** `M1-audio-001` had used its three
fix/review iterations. R05 judged F01 neither a reversal of an accepted
decision nor non-convergence (8 → 4 → 2 → 1 Major) and left the choice to the
user. On 2026-11-20 the user chose **one more fix cycle**, verified in the same
next review as the scope-B fixes, over carrying F01 into M3.

No severity was downgraded and nothing was closed by moving it to a backlog.

## Findings and dispositions

| ID | Scope | Severity | Summary | Disposition |
|---|---|---|---|---|
| F01 | A | Major | Probe loops: the finish wait shared the commit wait's bound, so a commit in the last clip-length before the limit left a clip playing and the next `arm()` raised; a commit in the timeout-cancel race was counted as a timeout; no test drove either loop | FIX |
| F02 | A | Minor | `preflight.py`'s empty-onset path raised `StatisticsError` one check before its guard; the branch is unreachable with the `tone_clip` probe | FIX |
| F03 | A | Minor | D8's test count stale again (153 vs 161) | FIX |
| F04 | B | Major | Staleness clock did not start until the first snapshot; a transport that died before it left the mouth parked on a speaking pose, no fault | FIX |
| F05 | B | Major | Between `play()` and the first callback `position()` published "not playing", which the adapter read as a stop for the whole clip | FIX (both sides) |
| F06 | B | Major | Clip-end flip came one output latency before the audible end; nothing published the audible end, so M3's "instruction audible end" would be early on every trial | FIX |
| F07 | B | Major | `pre_roll_s` had no test that would fail on revert; the JS cross-check read a committed generated fixture nothing kept in sync | FIX |
| F08 | B | Minor | Stops not latched: a same-generation `playing` snapshot un-stopped the adapter; `onStop` could fire twice | FIX |
| F09 | B | Minor | No arm/reset, so clip A's position leaked into clip B; a snapshot without `generation` passed the supersede check | FIX |
| F10 | B | Minor | Cross-language test passed silently when the fixture was missing; `?? stops` made the stop assertion vacuous | FIX |
| F11 | B | Minor | Provenance was a list, not a closure: an extra file under untracked `model/`/`vendor/` was invisible to Git and the verifier; `app.js` unnamed | FIX |
| F12 | B | Minor | (a) clip-start transport bias is ≈2L, not L; (b) `pre_roll_s` attributed to the wrong estimator; (c) `interpolate` called a mirror but lacked the monotonic guard | FIX |
| F13 | — | Minor | Packet's "verbatim" `git status --porcelain` omitted the untracked review directory | FIX in the next packet |

## What was changed

### Scope A

- **F01.** The probe loop now exists once, as `audio_io.run_commit_probe`,
  shared by `preflight.SessionPreflight.measure_output` and
  `tools/check_audio.py`, so the two copies cannot drift apart again. It
  (a) gives the finish wait its own bound, `clip.duration + slack` from the
  moment the commit is seen; (b) inspects the timeout cancellation and, on
  `too_late_committed`, reports `PROBE_COMMITTED_LATE`, waits the clip out and
  counts the trial as committed (shown as `committed_late` in the
  `commit_delay` result) rather than as a timeout; (c) returns `PROBE_STUCK`
  when a committed clip does not finish within its bound. Both callers turn
  `PROBE_STUCK`, and any `AudioFault` from a probe, into a blocking FAIL naming
  the trial index, so neither can end in a traceback.
- **F02.** The reporting half of `measure_output` is now
  `SessionPreflight._report_probes`, and every statistic in it is guarded by
  the emptiness of the list it reads. With no onset estimate it reports both
  `device_offset` and `onset_delay_target` as `NOT_RUN` with the skipped count.
  The skip branch in the loop stays, commented as defence in depth for a
  future non-`tone_clip` probe and as unreachable today.
- **F03.** D8 no longer carries a number: "Every Python test that touches an
  audio stream uses it", with a note on why.

### Scope B

- **F04, F08, F09 — the adapter's lifecycle.** `PlaybackClockAdapter.arm()` is
  required immediately before every `playTrack`, and construction counts as
  an arm. It clears the previous clip's snapshot and position, starts the
  staleness clock, and sets the oldest generation it will accept (the
  `generation` passed in, or one past the last clip it drove). With no
  snapshot, `fileTime()` faults `stale_clock` and stops once `staleAfterMs`
  has passed since `arm()`; `age()` and `isStale()` measure from `arm()` in
  that state. Every stop is latched until the next `arm()`: while stopped,
  snapshots are counted as `ignored` and change nothing. A snapshot without a
  finite numeric `generation` is malformed. A newer generation that is
  *playing* while an older clip is driven stops with `superseded`, since the
  renderer still holds the old track. Previously that case silently restarted
  the position at zero under the old track.
- **F05.** Controller side: `OutputPlayer.position()` publishes the window
  between `play()` and the first callback as playing, `file_time` 0,
  `duration` of the clip, `pre_roll_s` = the stream's reported latency (the
  only estimate available before a callback), and no `ended_reason`. Adapter
  side, as defence in depth: a not-playing snapshot that arrives before the
  armed clip has been seen playing is ignored rather than read as a stop. The
  staleness clock still runs from `arm()`, so a controller that never starts
  the clip is still a fault.
- **F06.** `OutputPlayer` records the audible end of the last block when the
  clip is fully written. `position()` keeps reporting `playing` through that
  tail, with `file_time = duration − remaining`, and publishes a new
  `PlaybackPosition.audible_end_s` (seconds from `controller_time` until the
  clip is fully audible) on every playing snapshot. `OutputPlayer.audible_end`
  gives the controller-time instant M3 needs for `recall_cap_origin:
  instruction_audible_end`. It equals `finished[-1]["end_block_time"]`, which
  a test asserts. An explicit `stop()` still reports stopped at once and
  clears the audible end. R05's alternative, a post-roll field plus a deferred
  stop in the adapter, was not taken: it would leave every other consumer of
  the playing flag with the early end. Recorded in D10.
- **F07.** (i) `test_pre_roll_is_published_before_audio_and_zero_mid_clip`
  guards the Python half of `pre_roll_s`; (ii)
  `test_position_holds_through_the_pre_roll_then_advances` guards
  `interpolate`; (iii)
  `test_the_committed_position_trace_matches_the_current_controller`
  regenerates the trace through `make_position_trace.build_trace()` and
  `render()` and fails if the committed fixture differs. The trace generator
  now samples frame 0 before any callback (F05's window) and asserts through
  the audible tail (F06's window), so both ends of the clip are inside the
  cross-check. Regenerated: 53 frames, 12 delivered, 47 asserted.
- **F10.** The JS cross-language test lets a missing fixture throw (fail, not
  skip), asserts `expect_stops` is a non-empty array, and asserts the number
  of checked positions equals the fixture's `asserted_frames`.
- **F11.** `tools/verify_snapshot.py` walks `model/` and `vendor/` and reports
  any unlisted file as `UNEXPECTED`, exiting 1. `tests/test_snapshot.py`
  covers it; a scratch file dropped into `vendor/three/addons/` was reported
  and the tool exited 1. `asset-provenance.json` names
  `../08_avisspeech/src/app.js` as the closure root and says why it is not
  copied. `validation/avatar_clock.md` says the same.
- **F12.** (a) The ≈2L pre-roll bias is stated in D9, in the adapter's header
  and `transportBiasNote`, and in `validation/avatar_clock.md`. (b) The
  validation record now attributes mid-clip `pre_roll_s` to the per-block DAC
  time, and the pre-start value to the reported latency. (c) `interpolate`
  takes an optional `floor` (the previous answer) and never returns below it,
  so the monotonic guard is available on the Python side. Its docstring now
  names the two remaining intended differences: the time base, and raising
  where the adapter faults. Test:
  `test_a_late_snapshot_does_not_move_the_position_backwards`.
- **F13.** The next packet pastes `git status --porcelain` from the repository
  root complete and unfiltered, and states that status, index and README
  files may change during the review window, with the digests as the
  authority.

Also changed, to keep the bench page consistent with the new contract:
`tools/avatar_clock_check.html` calls `arm()` before each `playTrack`, and its
stale-clock button now also checks the F04 case (no first snapshot). It
remains **not opened**.

## Revert checks

Each fix was reverted in a scratch copy of the tree, and the suite was run
against the result. Every revert failed:

| Revert | Result |
|---|---|
| F01a: finish wait shares the commit limit (`idle_limit = limit`) | 3 failures |
| F01 / R04-F01: no cancellation on timeout | 3 failures |
| F01b: a `too_late_committed` cancel counted as a timeout | 1 failure |
| `preflight.py` as reviewed (HEAD) | 4 errors; the two loop tests raise exactly R05-F01's `AudioFault: cannot arm a prompt while output is playing` |
| `src/clock-adapter.js` as reviewed (HEAD) | 12 JS failures |
| F05: pending start published as idle | 2 failures (incl. the fixture guard) |
| F06: no audible tail | 2 failures |
| F07a: `pre_roll_s` dropped from `OutputPlayer.position` | 2 failures |
| F07b: `interpolate` ignores `pre_roll_s` | 1 failure |
| F10: fixture deleted | 1 JS failure |

## Checks after the fixes

Environment as in the packet: Windows 11 Education 10.0.26300 x64,
Python 3.13.9, Node v24.14.0, from `09_nemotron`, 2026-11-20.

| Command | Result |
|---|---|
| `python -m unittest discover -s tests -p "test_*.py"` | **180 OK** (77 timing, 65 audio I/O, 35 preflight, 3 snapshot) |
| `node --test tests/test_clock_adapter.mjs` | **30 pass, 0 fail** |
| `python tools/check_audio.py` | 8 PASS, 2 NOT_RUN, verdict `INCOMPLETE`, exit 0 (no device opened) |
| `python tools/verify_snapshot.py --baseline` | 23/23, PASS, exit 0 |
| `python tools/make_position_trace.py` | regenerates the committed fixture byte-for-byte (the fixture-guard test passes) |

**NOT_RUN, and why:**

- `tools/check_audio.py --commit-trials N` on real hardware. It now goes
  through the shared helper, which the tests cover, but the tool's own
  wrapper around it has not been executed on a device after this change.
  That run plays a faint tone through the speakers, and the PC is still
  reached over TeamViewer.
- `tools/avatar_clock_check.html` — still not opened.
- Everything R05 listed as outside both verdicts: acoustic or visual
  synchronisation, the real transport, `playTrack` under a real frame loop,
  microphone capture (BLOCKED).

## Still deferred, unchanged

**C12**, **C16** and **C18** remain deferred to M3 with the developer as owner,
and the M3/M6 crash-recovery gate stays unpassed. New for M3/M4's transport
design, from R05's evidence-gap list: nothing binds `staleAfterMs` (250 ms) to
a required snapshot publication cadence.

## Verdict status (round 1, superseded below)

At this point neither scope had passed; both went to R06.

---

# Round 2 — R06 fix verification

Review [R06](goldfish-fix-verification-R06-round-2.md) rechecked
[packet-round-2](packet-round-2.md). It confirmed all 34 digests before and
after its checks. It also noted that commit `2b1a6a2` ("changes", made by the
user during the review window) records exactly the reviewed tree on top of
`ae435bf`. File contents were unchanged, so no coverage is stale. The
packet's "no commits" sentence was overtaken, not false when written.

- **Scope A — `M1-audio-001`: PASS_FOR_SCOPE.** R05-F01, F02 and F03 were
  verified fixed. R06 reproduced every listed revert, and the four invariants
  hold. One Minor remains: R06-F01, a test gap.
- **Scope B — `M1-avatar-002`: NEEDS_FIXES.** R05-F04 to F13 are all fixed,
  and nine of them have revert-failing tests. There is one new Major (R06-F02)
  and three Minors (F03-F05).

**`M1-audio-001` is complete** for the scope and snapshot R06 reviewed.
R06-F01 was closed afterwards with **tests only**: `preflight.py` and
`tools/check_audio.py` are byte-identical to the reviewed snapshot. The pass
does not cover a real-device run of either after the refactor (NOT_RUN), any
acoustic figure, or C12/C16/C18.

## R06 findings and dispositions

| ID | Scope | Severity | Summary | Disposition |
|---|---|---|---|---|
| R06-F01 | A | Minor | The callers' `except AudioFault` wrappers and late-commit counting had no tests | FIX (tests only) |
| R06-F02 | B | Major | A stalled output stream was published as `playing` at rate 1.0 indefinitely, with fresh timestamps, so the adapter's stale fault could not fire. The R05-F05 fix extended this to a clip that never reaches its first callback | FIX |
| R06-F03 | B | Minor | A clip that ends, or is stopped, before its first playing snapshot was recorded as a `stale_clock` fault | FIX |
| R06-F04 | B | Minor | `audible_end` was erased by any later `stop()`, was not ledgered, and the stop-during-tail case was untested | FIX |
| R06-F05 | B | Minor | Four evidence inaccuracies: a JS test cited for F06 that passes pre-fix; "holds the mouth closed"; the verifier's exit path untested; two wording errors | FIX |

## What was changed

- **R06-F01.** Two new tests in `ProbeCallerTest` (`tests/test_preflight.py`):
  - one patches `preflight.run_commit_probe` to raise `AudioFault` on trial 1
    and asserts a blocking `commit_timing` FAIL with `failed_trial == 1`;
  - one marks trial 0 `PROBE_COMMITTED_LATE` and asserts `committed_late == 1`
    plus the disclosure text.

  `check_audio.py`'s wrapper still hard-codes `SoundDeviceBackend` and has no
  test of its own. Its code is the same shape as `preflight.py`'s, which R06
  confirmed by inspection.
- **R06-F02.** `OutputPlayer` records when each clip was loaded. Whenever a
  clip is starting, playing or in its audible tail, `position()` checks how
  long it has been since the later of the last callback and that load time.
  - Past `stall_bound_s` it publishes not-playing with
    `ended_reason = OUTPUT_STALL_FAULT` (`"output_stall_fault"`). The adapter
    already maps that to `STOP_FAULT`.
  - It also records one fatal `output_stalled` fault per clip generation.
  - `stall_bound_s` is the larger of four blocks, twice the reported latency
    and 50 ms. Its docstring says it must stay well under the adapter's
    250 ms.
  - An idle player with no clip is never a stall.
  - The alternative, deferring to an M3 watchdog, was not taken: the false
    "playing" came from the published position itself. Recorded in D10.
- **R06-F03.** `arm({ generation })` now records the generation it was given.
  A not-playing snapshot that arrives before any playing snapshot is honoured
  when all three hold: the arm named a generation, the snapshot's generation
  is at least that, and its `ended_reason` is non-null.
  - `clip_end` maps to a clip end, and the controller's own stop (generation
    bumped) to a requested stop.
  - Idle snapshots with no reason are still ignored (R05-F05).
  - Without a named generation, behaviour is unchanged and documented.
- **R06-F04.** `stop()` clears the audible end only when it actually cuts a
  clip or its tail, so a defensive stop after the instruction was fully heard
  keeps recall time zero. Clip completion is now ledgered as
  `output_clip_finished`, with `written_at`, `audible_end` and
  `method: estimated`. There are new tests for a stop in the tail, an idle
  stop that keeps the end, and the ledger record.
- **R06-F05.**
  - (a) The F06 row in `validation/avatar_clock.md` now cites the trace and
    the Python test, and says why the JS tail test is not evidence.
  - (b) "Holds the mouth closed" now reads "holds file time 0, the track's
    first pose".
  - (c) `verify_snapshot.main()` takes an injectable `root`, and
    `ExitCodeTest` asserts exit 0 for a complete tree and 1 for a stray
    `vendor/` file.
  - (d) The `render` docstring now names `test_audio_io.py`, and the garbled
    sentence is rewritten.
  - The pending pre-roll underestimate (up to one block) and the
    stall-bound/`staleAfterMs` relationship are now stated as limitations.

## Revert checks (scratch copy)

| Revert | Result |
|---|---|
| A5: `except AudioFault` disabled in `preflight.py` | 1 error |
| A6: `late += 1` removed | 1 failure |
| B16: `stop()` never clears the audible end | 1 failure |
| B16b: `stop()` always clears it (pre-fix behaviour) | 1 failure |
| B17: verifier exit ignores `UNEXPECTED` | 1 failure |
| F02: no liveness bound in `position()` | 2 failures |
| F04: no `output_clip_finished` ledger event | 1 failure |
| F03: adapter ignores an unseen stated end | 1 JS failure |

## Checks after the R06 fixes

All of these ran on 2026-11-20 in the same environment.

| Command | Result |
|---|---|
| `python -m unittest discover -s tests -p "test_*.py"` | **190 OK** |
| `node --test tests/test_clock_adapter.mjs` | **32 pass, 0 fail** |
| `python tools/check_audio.py` | 8 PASS, 2 NOT_RUN, `INCOMPLETE`, exit 0 |
| `python tools/verify_snapshot.py --baseline` | 23/23, PASS, exit 0 |

These remain NOT_RUN, unchanged from round 1:

- the real-device runs of `preflight.py` and `check_audio.py --commit-trials`;
- `tools/avatar_clock_check.html`;
- visual and acoustic synchronisation, the real transport and a real frame
  loop;
- microphone capture, which is BLOCKED.

## Verdict status

`M1-audio-001`: **complete** (R06, PASS_FOR_SCOPE). `M1-avatar-002`: **not
passed**. It needs fresh verification of the R06 fixes, which is its third
and final iteration under `EGM_WORKFLOW.md` §8.

---

# Round 3 — R07 fix verification: PASS_FOR_SCOPE

Review [R07](goldfish-fix-verification-R07-round-3.md) rechecked
[packet-round-3](packet-round-3.md). It found all 21 manifest digests
unchanged before and after its checks, and the coordinator re-verified them
on return. It reproduced 190 Python and 32 JS tests, and confirmed that every
R06 fix fails on revert.

- **`M1-avatar-002`: PASS_FOR_SCOPE.** R06-F02, F03, F04 and F05 are fixed.
  R07 found no false stall fault in normal operation and no new path that
  leaves the mouth parked. **`M1-avatar-002` is complete** for this scope and
  snapshot.
- **`M1-audio-001` regression check: none.** `run_commit_probe` never calls
  `position()` or `stop()`. Identical fake-backend schedules gave identical
  outcomes, timings, faults and ledger order through both the base and the
  current `audio_io.py`.

The pass does not cover:

- false stall faults under real jitter and load, which were not run on
  hardware;
- acoustic or visual synchronisation;
- the real transport or a real frame loop;
- microphone capture (BLOCKED);
- M3's response to a stall;
- C12, C16 and C18;
- the research-owned decisions.

It is not participant approval.

## Open Minors carried forward (owner: developer)

These are deliberately **not** fixed under this checkpoint. Any edit would
move the tree past the reviewed snapshot, and the §8 loop for this scope is
used up. They belong to the next checkpoint that touches these files, which
is at latest the M3/M4 controller and transport work.

| ID | Summary | Intended fix |
|---|---|---|
| R07-F01 | The stall contract's cross-language half is unguarded. Renaming `OUTPUT_STALL_FAULT` so it no longer matches `/fault/i`, setting the bound to 1 s, or deleting the tail branch of the stall check each leaves 222/222 passing | A test that the reason maps to `STOP_FAULT` through `endedReasonToStop`; a test that the bound is under `DEFAULT_STALE_AFTER_MS`; drop or justify the tail branch |
| R07-F02 | After callbacks resume, `position()` publishes `playing` again at the same generation, although a fatal `output_stalled` fault is recorded and output continues. Nothing says who stops | Latch the stall per generation in `position()`, or state that the M3 controller must `stop()` on `output_stalled` |
| R07-F03 | Pre-existing. After `arm({generation: N})` with no snapshot of N delivered, a playing snapshot of N+1 is accepted and drives N's track | One line: when `armedGeneration` is set, a playing snapshot newer than it is `superseded` |
| R07-F04 | Wording: the in-memory ledger record is called "durable"; the bound is "well under 250 ms" only for WASAPI (360 ms on MME, 480 ms on DirectSound); the `stall_bound_s` docstring gives the wrong reason for the 250 ms relationship | Correct the three sentences; record the per-host-API bounds as a D5 consequence |

R07-F04's second point matters for hardware choice. On the MME or
DirectSound paths this PC offers, the stall bound exceeds the adapter's
250 ms staleness limit. A stall there would surface first as a
`stale_clock` fault rather than an `output_stall_fault`. The mouth still
stops; the recorded reason differs. WASAPI, the proposed path in D5, is
unaffected.

**Update 2026-11-22.** R07-F01..F04 were taken up in checkpoint
[`M1-fixes-003`](../M1-fixes-003/resolution.md). Their dispositions and
verification are recorded there. This scope's PASS_FOR_SCOPE is unchanged.
