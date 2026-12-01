# M1-ipad-006 — resolution

# Round 1 — R17: PASS_FOR_SCOPE (8 Minors)

[R17](goldfish-review-R17-round-1.md) verified all 14 packet digests
against the packet at its start, and their 16-hex prefixes again at its end.
The coordinator re-verified the code digests on return: they match. R17
reproduced:

- 249 Python and 65 JS tests;
- all 53 reverts;
- **every figure in the results record, recomputed exactly from the four
  JSON files.**

It confirmed:

- the page-file digests in all four JSON files match the `M1-ipad-005`
  round-3 snapshot;
- R16-F01..F04 are fixed;
- the new F01 rule leaves the recorded healthy runs passing and the
  interrupted capture failing.

**`M1-ipad-006` is complete** for its scope and this snapshot.

### Corrections to the packet

- **The base was wrong.** The developer committed `e446b0c` ("ipad
  functionality test") at 2026-12-01 15:19:43 +09:00, before the first saved
  run. The packet said `dfd4b5c` with everything uncommitted. The working
  tree on top of `e446b0c` holds the M1-ipad-006 changes; the packet's
  digests, which are the authority, are unaffected.
- **The clean capture's `events` array is empty,** not `wake_lock_held`:
  capture runs take no wake lock.

## Minors carried forward (owner: developer)

They go to the next checkpoint, `M1-ipad-007`, which records the step-2
iPad runs that were in progress when this review returned. Code is left
untouched until those runs end. The bench server serving them was started
from this reviewed snapshot (`tools/bench_server.py` `04d81f9e…`), so the
step-2 runs have an identified server (cf. F06).

| ID | Summary | Intended fix |
|---|---|---|
| R17-F01 | The headline "extra silence beyond the threshold measures 77.3 ms" overstates. It rests on the two unconfirmed assumptions; it leaves out the speech detector's delay (`goal.md` §7, measured separately); and the 100 ms target is playback-onset delay, not this round trip. The PASS still holds, because playback delay is at most the round trip | Restate it as output plus capture delay. Mark it an upper bound on playback-onset delay, which is what the target is about, and name the participant-silence interpretation as conditional and excluding VAD delay |
| R17-F02 | The +5.3 ms is exactly 256 frames in 19 of 20 trials, and the scheduled run shows the same offset. It is more likely `currentTime` granularity than main-thread timer lateness | Reword it as the observed quantum of `currentTime` updates, with the cause open |
| R17-F03 | The interruption write-up offers auto-lock as a possible cause, which the events rule out: the screen went off about 7 s after the tap and came back by itself about 5 s later, twice. It also generalises one run to all of iPadOS. The 10.657 s lag is fully accounted for (10.645 s) | Remove the ruled-out cause, state the observed pattern, and limit the claim to this run |
| R17-F04 | `DEVELOPMENT_STATUS.md` says "identical to within 0.2 ms" without the timer-offset qualifier; the raw at-deadline values spread 5.46 ms | Qualify it |
| R17-F05 | The record says only the avatar (M4) needs output delay alone. Recall time zero (`goal.md` §6, D11) needs it too, and it is unmeasured on the iPad | Add it as an open measurement |
| R17-F06 | The server version behind the four saved runs is not identifiable: neither the `e446b0c` version nor the current one, and the run-time version was not kept. No JSON records the server's own digest | Record the server's digest in each result. State the gap for the four runs |
| R17-F07 | In `--serve-ca` mode the page handler has no timeout; 10 idle sockets held 10 threads | Give the CA handler the same read timeout, with a test |
| R17-F08 | No guard for: `main()` using `make_token()`; the certificate page serving only its two paths; closing the TLS socket when a request fails | Tests for each |

Note: the tests need `discover -s tests`; plain `discover` from the root
finds none. README already gives the full command.

**Carried to `M1-ipad-007`:** R17-F01..F08 are addressed there; see `reviews/M1-ipad-007/packet.md`.
