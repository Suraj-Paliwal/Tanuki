# Goldfish review — M0-platform-004 / focused (A: documentation, B: fix-verification) / R11 / round 1

## Provenance and scope

- **Fresh context:** yes. A subagent with no development-chat history. It read `AGENTS.md`, `reviewers/GOLDFISH.md`, `EGM_WORKFLOW.md` and the packet, in that order.
- **Snapshot:** packet `M0-platform-004`, base commit `dfd4b5c`, dirty tree. I checked all eight packet digests with `sha256sum -c` at the start and at the end. **All OK both times: unchanged.** `git status` showed the same 17 entries before and after the test runs, and no `__pycache__` was written. I ran with `PYTHONDONTWRITEBYTECODE=1`.
- **Stage and lenses:**
  - A: comprehension and consistency of a specification change. Lenses: M1 audio feasibility, M3 controller precedence, M4 access control, M3/M6 recording.
  - B: fix-verification of R10-F01 and R10-F02.
- **Files inspected:**
  - `goal.md`, read in full, and `git diff dfd4b5c -- goal.md`, which is the 0.3 → 0.4 comparison;
  - `decisions.md`, in full;
  - `DEVELOPMENT_STATUS.md` lines 1–80;
  - the README test-count lines;
  - `tools/check_audio.py`: `acoustic_onset_check` and its helpers, and the diff against `dfd4b5c`;
  - `tests/test_check_audio.py`, the `AcousticOnsetTest` class;
  - `validation/avatar_clock.md`: diff and gaps table;
  - `validation/hardware_2026-11-22.md` §§2–4;
  - all four `validation/hardware_2026-11-22/acoustic_*.json`;
  - `reviews/M1-fixes-003/goldfish-fix-verification-R10-round-3.md` (R10-F01/F02);
  - `reviews/M1-fixes-003/resolution.md` ("Open Minors carried forward").
- **Unavailable:**
  - A pre-fix copy of `check_audio.py`. Round 3 is uncommitted, so I could not diff the R10-F01 refactor line by line. I verified it by behaviour and reverts instead.
  - The developer's actual words beyond the packet's summary.
- **Executed. Python 3.13.9 and Node v24.14.0. No audio device was opened.**
  - `python -m unittest discover -s tests -p "test_*.py"` from `09_nemotron`: **PASS, 231 OK**.
  - `node --test tests/test_clock_adapter.mjs`: **PASS, 34 pass**.
  - Revert experiments on a copy at `C:\Users\suraj\AppData\Local\Temp\claude\d1191bff7cba20a3\141fdcbc-cb95-4015-9edb-c7737d17e303\scratchpad\r11\09_nemotron`, running `tests.test_check_audio`. The copy was restored afterwards, and its hash matches the packet.
  - A recomputation of early commits, onset minima, the `before_clip_body` margin and the capture basis from the four acoustic JSON files. This was read-only (`python -I`).
- **NOT_RUN:**
  - The 29 reverts carried over from M1-fixes-003. R10 ran them, and only `acoustic_onset_check` changed since.
  - Anything on an iPad. None exists in this scope.

## My understanding

Version 0.4 moves the experiment off the Windows-native controller.

- **Participant iPad (Safari).** The page plays the frozen stimuli through a loudspeaker, records continuously and runs VAD, the pause timer and the one-prompt decision. All of it runs on a single `AudioContext` clock, and no timing decision waits for the network.
- **Local room server, over HTTPS.** It serves the site, holds the session authority record, receives chunked uploads and relays researcher actions. The researcher works from a second device.
- **The 0.3 PC work** is kept as tested rules (D1, D3, D4 and D7) and methods. No timing figures transfer.
- **Research gates.** The new data flow becomes a §14 research gate.

Scope B: `acoustic_onset_check` must count early commits over all committed trials and FAIL the target on every path. This includes the no-detection and no-kept-detection paths, which previously returned without judging. Each new guard must be test-protected. Two validation records must stop contradicting the hardware evidence.

## Scope A verification summary (readiness questions)

1. **Faithful to the choice.**
   - Timing stays on the iPad: §5 line 86, §7 line 172, §9 line 216 and D11 lines 459–464. The server "does not decide when a prompt plays" (line 87). The second device is honoured (lines 88 and 214), and so is the loudspeaker (line 86).
   - Small additions beyond the packet are F04 and F06.
2. **Leftover 0.3 statements.**
   - Removed: loopback binding (line 218 now says local network over HTTPS), native PC audio, the PC monotonic clock (§7) and network snapshots to the renderer (§7 line 188).
   - The WASAPI path appears only as reference in §4.
   - Two contradictions remain: F01 (precedence) and F02 (capabilities).
3. **Overstatement.**
   - Safari behaviours in §5 sit under "constraints … M1 must test on the actual iPad" (line 110). The §7 output latency is explicitly "an estimate until measured" (line 182). §4 says plainly that "none of the PC timing figures transfer" (line 80).
   - One unqualified factual claim is in F03.
4. **Research gates.**
   - The new §14 row (line 329) adds the data flow as an open decision. The hardware row is broadened (line 328). No existing §13 criterion was removed or weakened (diff checked).
   - The new §13 criterion is weaker than its own §10 promise (F03).
5. **D11 carry-over.** Mostly fair, with an omission (F05) and a provenance issue (F04).

## Scope B verification summary

**R10-F01: fixed.**
- `early_commits` is computed at `tools/check_audio.py:842` over `committed`, before both early returns:
  - the no-detection return (lines 871–877) emits a target FAIL only when early commits exist;
  - the no-kept return (lines 898–910) gives `FAIL if early_commits else INCONCLUSIVE`;
  - the distribution path (lines 951–959) is unchanged in logic.

Revert results:

| Revert (in the scratch copy) | Result |
|---|---|
| Packet revert 1: no-detection `if early_commits:` → `if False:` | **1 failure**: `test_an_early_commit_fails_the_target_when_nothing_is_heard` |
| Packet revert 2: `FAIL if early_commits else INCONCLUSIVE` → `INCONCLUSIVE` | **1 failure**: `test_an_early_commit_fails_the_target_when_no_detection_is_kept` |
| Extra: no-kept → always `FAIL` | **1 failure**: `test_no_kept_detection_without_early_commits_is_inconclusive` |
| Extra: count over `found` instead of `committed` (the R10-F01 coverage gap) | **1 failure**: `…when_nothing_is_heard` |
| Extra: distribution-path early FAIL removed | **2 failures**: the two R09-F02 tests |
| Extra: no-detection `if early_commits:` → `if True:` (a spurious target) | **0 failures: unguarded.** See F08 |

**No regression of earlier behaviour.**
- The target text is unchanged.
- The early-commit FAIL and the distribution path still pass their earlier tests.
- The whole suite passes: 231 Python and 34 JS.
- The `check_audio` test count (34) matches `DEVELOPMENT_STATUS.md`. The README totals (231/34) match.

**R10-F02: accurate.**
- `avatar_clock.md:242` now reads "Measured on one output, without an electrical reference" and points at the hardware record. "This PC has no input device" no longer appears anywhere in the file.
- `hardware_2026-11-22.md:172–180` checks out against the JSON. Run 13 is `acoustic_wasapi_run2` and run 14 is `acoustic_mme_run2`; I identified them by the stated earliest onsets, 104.4 and 246.7 ms.
  - Early commits are 0 on both runs. The minimum commit minus deadline is +0.762 ms and +1.497 ms.
  - The smallest margin over commit plus the 10 ms lead is 92.9 ms and 234.9 ms, so there is no `before_clip_body` suspect.
  - Run 14 (MME) has `gap_basis: callback_time` and `continuity_supported_by_basis: false`, so it has **no device timestamps (confirmed)**. Run 13 (WASAPI) is device-clock based but `continuous: false`, with 39 gaps.
  - Under the current code, both distributions are therefore INCONCLUSIVE and the target is INCONCLUSIVE, as the record says.
  - The JSON files store target FAIL, which was the older tool's verdict, and the record says so.

## Findings

### M0-platform-004-R11-F01 — Major — Losing the server connection has two incompatible dispositions

- **Location:**
  - `goal.md` §6 precedence table, line 160 (Priority 2: "Audio/storage/clock/**control-connection fault** → Stop output; **finalize** recoverable recording; `FAULT`");
  - §9 line 216 ("Losing the server connection during a trial stops prompt output, **keeps recording and buffering** on the iPad, and flags the attempt");
  - §10 line 243;
  - §13 line 304.
- **Requirement:** §6 says one serialized, research-frozen precedence policy. The packet asks for internal consistency (Q2).
- **Evidence:**
  - Under 0.3 the "control connection" was the local browser UI. Under 0.4 the only control connection is iPad ↔ server, which is exactly what §9 now governs.
  - §6 ends the trial as `FAULT` with a finalized recording. §9 keeps recording and only "flags".
  - A Wi-Fi drop of a few seconds at minute 1 of recall therefore has two readings:
    - Implementer A finalizes, so the trial is lost and possibly replaced. That needs a protocol decision, because "repeating a story changes exposure" (line 149).
    - Implementer B lets recall continue without a prompt. That changes the manipulation for a dialogue trial, with no researcher able to mark completion or Stop from the second device. It is close to the "unsupervised continuing experiment" that line 216 forbids for a lost controlling page.
  - These give different terminal reasons and different datasets for a likely event on room Wi-Fi.
- **Proposed fix:** State one rule for server-connection loss and use the same wording in §6, §9 and §13:
  - whether the attempt continues or terminates;
  - its terminal reason;
  - whether a brief reconnect within N seconds is tolerated;
  - what the participant-side Stop does meanwhile.

  Then add "network-loss disposition" to the §14 row on event precedence, because it changes the manipulation.
- **Verification:** A re-read shows that §6 Priority 2, §9 and §13 line 304 give the same outcome for a 5 s drop during `RECALL`.

### M0-platform-004-R11-F02 — Major — §9 gives the participant iPad two contradictory capabilities

- **Location:** `goal.md` §9 line 218. The leftover 0.3 sentences "a restricted participant-display capability. The participant capability permits display updates and Stop … but denies trial advancement, completion marking …" sit beside the new "The participant iPad holds a controller capability bound to its session, which permits trial control and recording upload but not scoring or exports".
- **Requirement:**
  - Consistency (Q2).
  - The EGM matrix M4 row: "Participant cannot see condition/rubric? Stop authorized? Owner enforced?"
  - §9's rejection tests.
- **Evidence:**
  - Under 0.3 the participant display and the controller were different processes. Under 0.4 the participant's page *is* the controller (line 216).
  - The spec does not say which capability that page holds, or whether "trial control" includes trial advancement and completion marking. Those are the two powers the display capability explicitly denies the participant.
  - Implementer A gives the page only the display capability, so it cannot upload or control, which is broken.
  - Implementer B gives it the controller capability. The server then no longer enforces "participant cannot advance or mark completion". Only the iPad UI does, so a participant tap, or a reload into a debug view, could advance a trial.
  - The §9 rejection tests cannot be written until this is settled.
- **Proposed fix:**
  - Retire or redefine the participant-display capability, for example for an observer view.
  - Enumerate the iPad controller capability's server-side permissions: upload, event append, receipt of relayed researcher actions, and participant Stop. State explicitly that trial advancement and completion marking are accepted by the server only as relayed operator actions carrying the operator credential, or say why the iPad may originate them.
  - Add a rejection test: an iPad-originated completion mark or advance without an operator action is refused.
- **Verification:** A re-read finds one capability definition per device. The §9 test list includes the iPad-originated-advance rejection.

### M0-platform-004-R11-F03 — Minor — "a dropped connection loses no audio" is asserted, while the new §13 criterion checks only acknowledged chunks

- **Location:** `goal.md` §10 line 243; §13 line 304; §9 line 216 (reload).
- **Requirement:**
  - Q3 (overstatement) and Q4 (acceptance criteria).
  - AGENTS.md: "Do not turn planned tests into completed tests".
- **Evidence:**
  - §10 states as fact that page-storage buffering means "a dropped connection loses no audio". The same paragraph says Safari can evict page storage.
  - The data at risk is the *unacknowledged* chunks, across a reload, a tab kill or eviction. §9 makes a reload end the attempt, but nothing says those chunks must survive the reload and be uploaded, or be counted as lost.
  - §13 line 304 requires only that "no **acknowledged** recording chunk is lost". Those chunks are already on the server.
  - A design that drops every unacknowledged chunk on reload therefore passes the only iPad-specific data criterion.
  - This is not a weakening of an existing criterion. The server continuity check in line 243 partly covers it.
- **Proposed fix:**
  - Reword §10 to a requirement to verify, for example: "designed so that a dropped connection loses no audio; M1/M6 must test this".
  - Extend line 304: unacknowledged chunks survive a page reload and are uploaded afterwards, or the server record shows the exact missing sample range and flags it.
- **Verification:** The §13 text names unacknowledged chunks and reload/eviction. M6 has a test row for it.

### M0-platform-004-R11-F04 — Minor — D11 records an alternative that the packet's option list does not contain, and states the shared clock more firmly than `goal.md`

- **Location:** `decisions.md` D11 lines 451–454, 459–464 and 466–474; `goal.md` §5 line 108.
- **Requirement:** Q1 (no added decisions) and Q5.
- **Evidence:**
  - D11 says "The alternative the developer was offered, with the server deciding when the prompt plays". The packet lists the offered hosting options as "all on the iPad", "local server, iPad as screen" (described as "The iPad's browser plays, records and times") and "online website". None of them is a server-timed option.
  - The rejection reason for keeping 0.3 ("the product must run on an iPad or a website") is not in the packet. I cannot verify it; it may be accurate from the developer.
  - D11 lists "all on one `AudioContext` clock" as **decided**. `goal.md` §5 line 108 calls one `AudioContext` for input and output a "recommended initial choice, to be verified on the target iPad before pinned".
  - D11's "What would overturn it" (lines 496–500) omits two things:
    - that capture and playback cannot be placed on one usable clock, for example because the input latency is unknown;
    - that, with voice processing requested off, loudspeaker leakage into the adjacent microphone prevents separating participant speech (`goal.md` §5 line 116, §6 step 3).
- **Proposed fix:**
  - Describe the timing rationale as the coordinator's reasoning, not as an offered option, or cite where it was offered.
  - Mark the single clock as the design target pending M1.
  - Add the two overturn conditions.
- **Verification:** A re-read against the packet's option list.

### M0-platform-004-R11-F05 — Minor — The carry-over list drops D10's audible-end lesson, which still governs recall time zero on the iPad

- **Location:** `decisions.md` D11 lines 481–485 ("D9 and D10 … are not needed for the participant display"); `goal.md` §4 line 80; `goal.md` §6 line 131 (recall time zero = the instruction's audible end); D10 lines 389–395 (R05-F06).
- **Requirement:** Q5 (D11 fairly states what carries over).
- **Evidence:**
  - D10 was not only about the transport. Its `audible_end_s` and `pre_roll_s` rules exist because write or schedule completion precedes the sound by the output latency. R05-F06 found that this would have handed M3 an instruction audible end "early by the output latency on every trial".
  - In Web Audio the scheduled end and the `ended` event are on the context timeline, not the audible one, so the same hazard recurs on the iPad.
  - §7 line 188 subtracts the calibrated delay for the mouth only.
  - Neither D11 nor §4 carries the rule to recall time zero, the cap origin or the early-speech boundary.
  - On the input side, Safari exposes no input latency, which D3's device-clock basis relied on. D11 does say "re-tested", but it does not name that the D3 gap test basis has no direct equivalent.
- **Proposed fix:**
  - Add to D11's carry-over: "D10's principle carries over: instruction audible end and prompt audible onset are context time plus the measured output delay; never use the scheduled or `ended` time as audible."
  - Note that D3's device-clock gap basis must be re-established in the AudioWorklet, or the continuity claim downgraded.
- **Verification:** A re-read. A future M1 iPad bench item checks the instruction audible end against the acoustic reference.

### M0-platform-004-R11-F06 — Minor — Change-record accuracy

- **Location:**
  - `goal.md` line 6 says "Sections 4, 5, 7, 9, 10, 12, 13 and 14 are amended". §11 line 260 was also amended (the diff confirms it).
  - §11 line 260 asserts that the local server "has the GPU", whereas §5 line 87 allows "a PC or laptop". §13 line 312 still says "runs on this PC".
  - `DEVELOPMENT_STATUS.md:70` still says "`decisions.md` | Engineering decisions D1-D8".
- **Requirement:** Q1 and Q2; AGENTS.md on keeping status consistent.
- **Evidence:**
  - A reader using the header to find the changes misses §11.
  - §11 silently assumes that the room server is the RTX 2080 Ti development PC. If the room server is a laptop, as the chosen option allows, whisper.cpp and the later conversation runtime have no stated host.
- **Proposed fix:**
  - Add §11 to the header list.
  - Make the server's GPU a stated assumption, or say that the conversation mode needs the GPU machine as the server.
  - Update line 70 to D1–D11.
- **Verification:** A re-read.

### M0-platform-004-R11-F07 — Minor — Who provides the iPad's audio-unlock gesture is unspecified

- **Location:** `goal.md` §5 line 112 ("the session start must provide one"); §5 line 88 and §9 (Start is sent from the researcher device); §5 line 114 (suspension).
- **Requirement:** Q2. Comprehension: two implementers would differ.
- **Evidence:**
  - A Start relayed from the researcher device is not a user gesture on the iPad.
  - The spec does not say who taps the iPad: the researcher before handing it over, or the participant. It also does not say whether a new tap is needed after an audio interruption, which §5 line 114 makes a fault, before the next trial.
  - This affects the M4 participant UI and the session procedure.
  - It is labelled as something M1 must test, so it is not an overstatement. It is an operational gap.
- **Proposed fix:** State that a gesture on the iPad, by a named person, unlocks audio at session start and after any interruption fault, and that the controller refuses a trial start while the `AudioContext` is not running.
- **Verification:** A re-read, and an M1 bench item.

### M0-platform-004-R11-F08 — Minor — Nothing guards against a spurious target verdict on the no-detection path

- **Location:** `tools/check_audio.py:871–877`; `tests/test_check_audio.py:279–284` (`test_a_microphone_that_hears_nothing_fails_detection`).
- **Requirement:**
  - The packet's R10-F01 description: "a target result now appears only when commits were early".
  - AGENTS.md: test observable behaviour.
- **Evidence:** Changing `if early_commits:` to `if True:` in the scratch copy leaves `tests.test_check_audio` at **OK**.
  - A deaf-microphone run with no early commits would then report `meets_candidate_onset_target_acoustic` FAIL, with "early trigger: 0 commit(s) before the deadline".
  - That is a false early-trigger claim in a validation record, exactly the misreading the tool is careful to avoid elsewhere.
  - The overall verdict would still be FAIL, from detection, so no false PASS is possible.
- **Proposed fix:** In `test_a_microphone_that_hears_nothing_fails_detection`, also assert that `meets_candidate_onset_target_acoustic` is absent, or assert that no check mentions "early trigger".
- **Verification:** Repeat the `if True:` revert; the test must fail.

## Notes, not findings (confidence stated)

- **§5 line 111: "the network APIs need a secure context".** I believe this is imprecise (medium confidence). `fetch` and WebSocket do not themselves require a secure context. `getUserMedia` and `AudioWorklet` do, and those are the ones that force HTTPS. It has no consequence, since HTTPS is required anyway, and the line sits under "M1 must test". Consider naming `AudioWorklet`.
- **§7 line 182 and the M1 row's "reported versus measured output delay".** These assume Safari reports an output latency (`AudioContext.outputLatency`). I am not sure every Safari version in scope exposes it (low confidence). If one does not, M1 should record "not reported" rather than compare.
- **The rest of the M1 layer.** `README.md` does not mention 0.4 or the iPad. README was in scope only for the test count, which is correct.

## Open research decisions / evidence gaps

- The 0.4 data flow (§14 line 329), the iPad hardware and timing tolerance (§14 line 328), and the network-loss disposition, if F01 routes it to research. These gate collection, not synthetic development.
- No iPad evidence exists. Every Safari behaviour in §5 is NOT_RUN by design (packet: Scope A against an iPad NOT_RUN).
- HW-1 … HW-5 remain development-PC history. The R10 residual remains: early input timestamps can still understate a kept onset, and only an electrical reference closes it.

## Verdict

| Scope | Verdict | Basis |
|---|---|---|
| **A** — `goal.md` 0.4 and D11 | **NEEDS_FIXES** | Two Majors (F01 precedence vs network loss, F02 capability contradiction) and four Minors (F03–F07). Timing ownership is recorded faithfully and stays on the iPad. No acceptance criterion was weakened, and the data flow is a §14 gate. |
| **B** — R10-F01 and R10-F02 | **PASS_FOR_SCOPE** | R10-F01 is fixed. Both packet reverts and three extra reverts are caught. No earlier behaviour regressed (231 + 34 pass). R10-F02's wording matches the JSON, including run 14's lack of device timestamps. One Minor test gap remains (F08). |

These verdicts cover only the snapshot above. They are not iPad validation, research approval or a timing guarantee.
