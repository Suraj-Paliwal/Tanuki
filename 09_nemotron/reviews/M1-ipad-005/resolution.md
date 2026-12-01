# M1-ipad-005 — resolution

# Round 1 — R14: NEEDS_FIXES (1 Major, 6 Minors)

[R14](goldfish-review-R14-round-1.md) verified all 11 packet digests before
and after its review. It reproduced:

- 239 Python and 51 JS tests;
- 26 of 26 reverts;
- the loopback TLS behaviour, including the name constraint.

It found the port faithful except for the target figure (F03). It found the
round-trip argument sound under its stated assumptions, and confirmed:

- the microphone opens only on a tap;
- no path posts audio;
- the microphone is not routed to the speaker.

All seven findings are fixed.

| ID | Sev. | Disposition | Mechanism | Guard |
|---|---|---|---|---|
| R14-F01 | Major | **Fixed** | Continuity now also needs coverage and pace. The capture must start and end where the run did (within 0.1 s), and the audio clock must keep pace with the wall clock (within 0.25 s), which catches a suspended context. A capture with no input at all is not continuous. A quantum the worklet received with no input is recorded as a hole (`markMissing`), not dropped. Without coverage information, `integrity()` never says continuous. The capture verdict also fails on a closed context, an ended track or an untrusted frame basis. `ipad_bench.md` no longer states Safari's dropout behaviour as fact | 6 tests: stops early, starts late, no input, clock lag, no-input quanta, no coverage information |
| R14-F02 | Minor | **Fixed** | The capture records its frame basis. A distribution on anything but `currentFrame` is INCONCLUSIVE, so a counted-frame run cannot PASS | `counted frame numbers do not support a PASS` |
| R14-F03 | Minor | **Fixed, stated** | The iPad judges the p95 net of the click's lead on purpose: the lead belongs to the test clip, and the study prompt brings its own. The difference from `check_audio.py` (gross) is stated in `onset.js` and `ipad_bench.md`. The target result carries `p95_net_ms`, `p95_gross_ms` and `judged_on` | `the target is judged net of the click lead…` (gross 105, net 95 → PASS, both reported) |
| R14-F04 | Minor | **Fixed** | Each run keeps its own references to the context and the capture buffer, and `busy` is cleared in `finally`. Stop never touches the run's buffer. A run interrupted by Stop ends as a fault and saves what it has | Not reachable from Node, which has no DOM or AudioContext. Checked by reading; to re-check on the iPad |
| R14-F05 | Minor | **Fixed** | A negative `Content-Length` is refused (400). Connections have a read timeout (10 s; tests use 1 s), giving 408. A body shorter than declared is refused (400) | `a negative length…`, `a body shorter than declared times out`, `a body cut short by the client is refused` |
| R14-F06 | Minor | **Fixed** | The plain-HTTP CA download runs only with `--serve-ca`. The server prints the CA's SHA-256 fingerprint, and the procedure makes checking it on the iPad (profile > More Details) a step before trusting the profile | `the CA download is off unless asked for` (runs `main()` with the servers stubbed); `the fingerprint matches the certificate` |
| R14-F07 | Minor | **Fixed** | The page records the argument actually passed to `start()` (`start_arg`) and derives `startAt` from it: `when` in scheduled mode, the call time for `start(0)`. The early-trigger rule judges what was asked of the audio engine, not a copy of the deadline | Page logic, read only. The analysis rule itself is covered by `a start scheduled before the deadline fails the target` |

## Revert checks after round 1

**38 of 38 fail**: the 26 from round 1 and 12 new.

| Fix | New reverts |
|---|---|
| R14-F01 | 6: tail, head, no input, clock lag, coverage not required, no-input quanta not listed |
| R14-F02 | 1: basis not gated |
| R14-F03 | 1: target judged on gross |
| R14-F05 | 3: negative length, no read timeout, short body accepted |
| R14-F06 | 1: CA always served |

Two round-1 reverts were updated because their source text changed. The
"gaps not listed" revert now targets the gap check in `push`, since the same
text also appears in `markMissing`. "Distribution ignores capture integrity"
now matches the new gate.

There are 244 Python tests and 59 JS tests.

Not reachable from Node: the page's own logic (F04, F07, and the use of
`markMissing` in the page). It is checked by reading. A sound Stop and
correct `start_arg` values are part of the first iPad run.

---

# Round 2 — R15: NEEDS_FIXES (1 Major, 2 Minors)

[R15](goldfish-fix-verification-R15-round-2.md) verified all 11 digests
before and after its review. It found every R14 finding fixed by its stated
mechanism and the F03 decision soundly stated. It reproduced 244 Python
tests, 59 JS tests and the 38 reverts. In its simulation a healthy run did
not trip the coverage checks.

| ID | Sev. | Disposition | Mechanism | Guard |
|---|---|---|---|---|
| R15-F01 | Major | **Fixed** | The clock-lag check takes the larger of the `performance.now()` and `Date.now()` elapsed times, because `performance.now()` can stop while an Apple device sleeps. Both run verdicts now also fail on any event during the run that says the audio or the microphone stopped: context suspended, interrupted or closed, track muted or ended, `pagehide`, Stop, or a run fault (`eventProblems`). Whether the iPad sleeps within a 5 s lock is still unverified, but now either outcome is caught | `a sleep that stops performance.now() is caught by Date.now()`, `events that say audio or the microphone stopped are problems` |
| R15-F02 | Minor | **Fixed** | The TLS handshake runs in each request's own thread, under the read timeout (`TLSThreadingHTTPServer.finish_request`), not on the accept thread. One idle connection no longer stalls other clients | `an idle connection does not stall other clients` (TLS, loopback) |
| R15-F03 | Minor | **Fixed** | Tests now pin the 0.1 s edge tolerance (0.09 passes, 0.11 fails) and the 0.25 s lag tolerance (0.2 passes, 0.3 fails), and cover the mixed frame-basis branch | 3 tests |
| R15 note | — | **Recorded** | In `validation/ipad_bench.md`: M3 must compute the pause deadline from the capture-frame label of the speech end, or the round-trip figure does not apply. M2 must add the study prompt's own leading silence before comparing with the target | — |

## Revert checks after round 2

**45 of 45 fail**: the 38 from round 1 plus 7 new.

- F01: 3 reverts. `Date.now()` ignored; stopping events ignored; track mute
  not a stopping event.
- F03: 3 reverts. Edge tolerance at 0.2 s; lag tolerance at 2.5 s, which is
  R15's own example; mixed basis not recorded.
- F02: 1 revert. Handshake back on the accept thread.

There are 245 Python tests and 64 JS tests.

---

# Round 3 — R16: PASS_FOR_SCOPE. `M1-ipad-005` is complete

[R16](goldfish-fix-verification-R16-round-3.md) verified all 10 digests
before and after its review, and the coordinator re-verified them on return:
0 mismatches. R16 reproduced 245 Python tests, 64 JS tests and the 45
reverts. It found R15-F01..F03 fixed, no new path to a false PASS, and no
regression. The only false FAIL in a healthy run is a forward system-clock
step of more than 0.25 s during a run; it is rare, and it shows in the
result.

**`M1-ipad-005` is complete** for its scope and this snapshot: the iPad
bench tooling. The pass is not evidence about Safari or the iPad. Nothing
has run on the iPad.

## Open Minors carried forward (owner: developer)

This was the last iteration under §8. They belong to the next checkpoint,
which records the first iPad results and touches `bench.js` and
`ipad_bench.md` anyway. **F01 and F04 must be fixed before the iPad
screen-lock result is interpreted.**

| ID | Summary | Intended fix |
|---|---|---|
| R16-F01 | `onstatechange` names the event from the global context's state when the handler runs. A state change Safari delivers late, for example after a lock, can be logged as `context_running`, so the event check misses it. After Stop, `context_closed` is never logged, although `audio_stopped` is. The other checks still apply | Count any context state change during a run as a problem, and log the run's own context, not the global one |
| R16-F02 | No test pins the TLS handshake timeout (`bench_server.py:193`). Without it, 20 idle sockets held 20 threads | A loopback test: an idle connection is dropped within the timeout |
| R16-F03 | After a good handshake, the server never closes the TLS socket itself; garbage collection does, with "unclosed socket" warnings. File handles and threads do not build up today | Close the wrapped socket in `finish_request`'s `finally` |
| R16-F04 | `ipad_bench.md` lists the event check under "continuous", but the saved `capture_integrity.continuous` ignores events: a lock run can be saved as FAIL with `continuous: true`. It also still calls the clock-lag check "informational" | Move the event condition to the run verdict in the record, and correct the wording |
