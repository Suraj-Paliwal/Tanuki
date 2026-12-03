# Goldfish fix verification R33 — M3-001 round 2

## Identity

- **Reviewer:** R33 (fresh context, Goldfish). Inspection only. The only project file I wrote is this report.
- **Checkpoint:** M3-001 round 2, packet `reviews/M3-001/packet-round-2.md`. Base commit `bd350d1` plus the uncommitted working tree.
- **Date:** 2026-12-02.
- **Snapshot:** all 13 packet digests match (`sha256sum`, checked at the start). They still matched in the scratch copy after the revert runs.
- **Scope:** fix verification of R32-F01..F12 only (lighter cadence), plus the packet's check that the restyle did not change behaviour.
- **Scratch:** `C:\Users\suraj\AppData\Local\Temp\claude\d1191bff7cba20a3\141fdcbc-cb95-4015-9edb-c7737d17e303\scratchpad\r33\`. Everything ran in a full copy at `r33\proj`. `reverts.py` is the revert harness, `r33demo_server.py` is R32's server demo adapted to the round-2 API, and `hl\` holds the headless Edge run (fake audio from the file `m013\fake_mic.wav`). No real microphone was opened. `../08_avisspeech` was not touched.

## Suites (on the copy)

```
python -m unittest discover -s tests -p "test_*.py"   -> Ran 290 tests ... OK
node --test tests/*.mjs                               -> tests 148, pass 148, fail 0
python tools/make_pause_parity.py --check             -> pause_parity.json matches timing.py
```

## Verdict

**PASS_FOR_SCOPE.** All six Majors are closed. Each new test fails when its fix is reverted (12 reverts, 12 failures; the unmutated baselines pass). The restyle did not change participant-visible behaviour. One new Minor, R33-F01: a start the iPad now accepts during the previous attempt's 0.5 s tail cuts that tail short, while the record still says 0.5 s. I demonstrated it headless.

## Revert checks (`reverts.py`; each mutation is applied to the copy, the named test runs, then the file is restored)

```
F01 start_refused handling removed   -> FAILED (failures=1)   baseline OK
F01 ipad_ready gate removed          -> FAILED (failures=1)   baseline OK
F02 apply try/catch removed          -> fail 2                baseline fail 0
F03 watchdog check returns null      -> fail 1                baseline fail 0
F04 timer given confirmed_time only  -> fail 1                baseline fail 0
F04 backlog fault removed            -> fail 1                baseline fail 0
F05 finalize claim check removed     -> FAILED (failures=1)   baseline OK
F07 mkdir removed                    -> FAILED (errors=1)     baseline OK
F08 permanent branch removed         -> fail 1                baseline fail 0
F09 onsetPending guard removed       -> fail 1                baseline fail 0
F10 poll wake refreshes last_seen    -> FAILED (failures=1)   baseline OK
F10 poll-in-progress clause removed  -> FAILED (failures=1)   baseline OK
```

## R32 demonstrations rerun

`r32/demo.mjs` was rerun unchanged on the copy:
```
A state RECALL prompt null cands [{"d":5.5,"lat":0.400...,"c":null,"why":"deadline_already_past"}] flags ["deadline_already_past"]
B prompt null flags []
E after 200 s of ticks: state FINALIZING terminal {"reason":"FAULT","t":0,"kind":"playback_failed"} faults 1
E2 ticks that threw 0 state FINALIZING prompt {"committed_at":5.5013...} faults 1 terminal { reason: 'FAULT', kind: 'playback_failed' }
H 400 s later with no quanta: state AWAITING_SPEECH terminal null     (runner-level; the fix is the page watchdog, see F03)
F1 add rejects: QuotaExceededError                                    (queue-level; the fix is the page handler, see F06)
F2 ... pending a1/5,a2/0,a2/1                                         (demo send returns no `permanent`; the new contract is covered by the F08 test)
```
`r33demo_server.py` is R32's `demo_server.py` with `audio_enabled` reported before a start and `finalize(…, instance, …)`:
```
C0 start before audio_enabled -> 409 the iPad has not enabled audio yet
C active after start_refused: None done {}
C start_trial t1 again -> a002
C2 active after stale start_refused: {'trial_id': 't1', 'attempt_id': 'a002', ...}     (a stale refusal does not close the new attempt)
D finalise by non-claimant pB -> 409 this page does not control the session
D active after: {... 'attempt_id': 'a001', 'started': True ...}; D researcher stop -> stop
G during the dead page's poll (10 s silent) -> 409 another page controls this session
G reloaded page, 11 s after the old page died -> {'claimed': True, 'after': 0}
D0 finalise zero chunks: {'upload_complete': True, 'problems': ['no chunks received'], 'chunks': 0}
```

## Per-finding table

| Finding | Status | Evidence |
|---|---|---|
| F01 refused start sticks (Major) | **closed** | Demos C0/C/C2. `experiment_server.py` `action` needs `ipad_ready`; `report` closes the active attempt only on a `start_refused` whose `action_id` matches. `researcher.js:104` enables Start only when the iPad is claimed and ready. Both reverts are caught. New behaviour: see R33-F01. |
| F02 playback failure not a fault (Major) | **closed** | Demos E and E2. `runner.apply` catches the failure and raises `fault('playback_failed')` urgently. A prompt that fails is still marked committed (allowance used) and is not retried. `ipad.js:222` refuses a start unless `ready`, which is set only after `loadClips`. The revert is caught (2 tests). |
| F03 stalled capture or clock (Major) | **closed (logic); wiring code-read** | `CaptureWatchdog` is unit-tested and its revert is caught. Wiring at `ipad.js:241-246, 256`: checked every 250 ms, fed every quantum, stops at terminal. The page wiring is not exercised by any test, and I did not induce a real stall. Whether Safari stalls is still unverified, as the resolution says. |
| F04 decision lag outside budget (Major) | **closed** | Demo A: lateness 0.40, refused as `deadline_already_past`. `trial.js` passes `max(confirmed_time, e.t)`, and `noteOffset(originTime(ev), …)` otherwise matches the old `noteEvent`. Parity check OK. The 0.25 s backlog fault is tested. Both reverts are caught. Headless decision lag was median 3–6 ms, max 27 ms, far inside the budget. |
| F05 any page can finalise (Major) | **closed** | Demo D. `Relay.finalize` calls `_check_claim`. `recoverHeld` runs after a successful claim and sends `instance`. The revert is caught. |
| F06 storage write failure silent (Major) | **closed by code; not run** | `ipad.js:278-285`: a rejected `queue.add` gives `fault('storage_write_failed')` during a trial and a `storage_write_failed` report after it. `add` also rejects when the pump's own storage access fails, which reports the same fault; that is acceptable. No test covers it, and I did not induce an IndexedDB failure. |
| F07 zero-chunk finalise (Minor) | closed | Demo D0. The revert gives a test error. `ipad.js:316-330`: 10 retries, then `done` and `finalize_failed`. |
| F08 refused chunk blocks queue (Minor) | closed as described | The test and its revert check pass. `sendChunk` treats any 4xx except 408/429 and a lost claim as permanent. Refused chunks are kept by `release`. The resolution already lists the open item (a refused chunk still blocks a new session). |
| F09 onset loses to earlier commit (Minor) | closed | Demo B (`prompt null`). The guard refuses without cancelling the candidate; the onset then cancels it with `speech_resumed` (tested). The revert is caught. |
| F10 dead page's poll keeps claim (Minor) | closed | Demo G. The test and both revert checks pass. `boot()` retries 15 times at 2 s intervals, which covers the at most 16 s poll window. |
| F11 failed Enable leaks mic (Minor) | closed by code; not run | `ipad.js:450-462` closes the port, stops the tracks, closes the context and clears `#mic.on`. |
| F12 time basis unlabelled (Minor) | closed | The headless `r1/a002/trial.json` contains `time_basis` with `recall_zero` and `prompt_ended_at` labelled as estimates and `input_latency_reported_s: 0.01`. Nit: `cap_at`, which derives from `recall_zero`, has no label of its own. |

**Restyle check** (headless Edge on the copy, fake file input): before Enable, `#mic` display was `none`; after Enable it was `flex` ("マイク オン · Microphone on"). During STORY the participant-visible text was only the brand, the dev banner, the phase text "お話を聞いてください", the collapsed "Technical log" and Stop. There was no timer, transcript or condition label, and the status text is hidden during trial phases by CSS. Two trials (t1 dialogue, r1 reference) were both uploaded complete and continuous.

## New findings

### R33-F01 — Minor — a start accepted during the previous attempt's tail cuts that tail short, and the record still says 0.5 s; the detector reset is shared with the still-running feed

The round-2 change lets `startAttempt` (`experiment/ipad.js:223`) accept a start as soon as the previous attempt is terminal. The server clears `active` on `trial_terminal`, and the researcher's Start is enabled at once (`researcher.js:104`). The previous attempt keeps capturing for `TAIL_S` = 0.5 s (`ipad.js:296`), but `onQuantum` feeds only the global `attempt` (`:254-255`). When `attempt = a` is reassigned (`:238`), the old attempt's tail ends immediately. `finalize` still records `tail_s: TAIL_S` (`:304`).

Demonstrated (headless run, `r33\hl\`): Stop t1, then Start r1 44 ms later.
```
t1/a001 terminal t=11.0507  capture next_frame 532352 (=11.0907 s)  -> tail 0.040 s, record says tail_s 0.5
r1/a002 start_frame 532352;  r1 terminal t=19.112, next_frame 941312 (=19.6107 s) -> tail 0.499 s
```
Both uploads were complete and continuous. The tail is only shorter, and mislabelled.

Code-read, not demonstrated: `detector.reset()` (`:225`) resets the one shared Silero state (`:138-145`) while the old feed's chain can still have an inference in flight. That inference then writes its `stateN` over the reset, so the new attempt's first frame can start from the old attempt's state. Its practical effect is likely small, because the story plays first.

Suggested fix: in `startAttempt`, when the previous attempt is terminal but its tail has not ended (`!a.closing`), either refuse the start with `start_refused` 'previous attempt closing' (the server now closes the attempt on that report, so it is not sticky), or finish the tail first: set `closing` and record the actual tail as `nextFrame/rate − terminal t` instead of the constant. Give each attempt a detector state, or wait for the old feed's chain before `reset()`.

## Not verified

- Watchdog and storage-failure behaviour on real iPad Safari. The page wiring for F03, F06 and F11 was checked by reading the code only.
- Whether ORT-web tolerates overlapping `run` calls on one session (relevant only to R33-F01's in-flight case).
