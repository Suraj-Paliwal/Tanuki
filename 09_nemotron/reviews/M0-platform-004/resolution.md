# M0-platform-004 — resolution

# Round 1 — R11: scope A NEEDS_FIXES, scope B PASS_FOR_SCOPE

[R11](goldfish-review-R11-round-1.md) verified all 8 packet digests before
and after its review.

- **Scope A, the platform specification:** NEEDS_FIXES, with 2 Majors and 5
  Minors.
- **Scope B, the R10-F01/F02 fixes:** PASS_FOR_SCOPE, with 1 Minor.

R11 found the developer's choice recorded faithfully, the timing kept on the
iPad, and no acceptance criterion weakened. All eight findings were fixed.

| ID | Sev. | Disposition | Mechanism |
|---|---|---|---|
| R11-F01 | Major | **Fixed** | Losing the server connection mid-trial now has one outcome. It is a control-connection fault under §6 priority 2: the iPad stops prompt output, finalizes the recording, ends the attempt as `FAULT`, and uploads its buffered chunks when the connection returns. Reason: the researcher can no longer stop the trial or mark completion, so the trial must not continue unsupervised. §9 is rewritten to match §6 |
| R11-F02 | Major | **Fixed** | §9 now defines a single participant-iPad capability. The iPad runs the trial clock and decides prompt timing, but it starts a trial or registers a completion mark only on a researcher action that the server relays under the operator credential. The server rejects start, completion, scoring and export requests made with the participant capability. The contradictory "controller capability" sentence is removed |
| R11-F03 | Minor | **Fixed** | §10 no longer claims that no audio is lost. Unacknowledged chunks can be lost on a reload, a crash or eviction; the server then records the missing range as a gap, never as silence. The §13 check now covers this |
| R11-F04 | Minor | **Fixed** | D11: the shared `AudioContext` clock is stated as an M1 hypothesis. The alternatives list now gives the options actually offered, and says a server-timed design was not offered. Two conditions are added to "what would overturn it": no usable shared clock, and loudspeaker leakage that cannot be separated from the participant's speech |
| R11-F05 | Minor | **Fixed** | D11 now carries D10's lesson: recall time zero is the audible end, one measured output delay after the scheduled end. It also says D3's device-clock gap test has no direct Safari equivalent; finding one is an M1 question |
| R11-F06 | Minor | **Fixed** | The goal.md header now lists §11 among the amended sections. §11 no longer assumes the experiment server has a GPU. `DEVELOPMENT_STATUS.md` now says D1–D11 |
| R11-F07 | Minor | **Fixed** | §5: the audio-unlocking tap happens on the iPad during setup, before the first trial, and is logged. A Start sent from the researcher's device is not a gesture. After an audio interruption (a fault), resuming needs the researcher at the iPad |
| R11-F08 | Minor | **Fixed** | `test_a_microphone_that_hears_nothing_fails_detection` now asserts that there is no target result when no commit was early. The new revert (`if True:`) makes the suite fail |

R11's Safari note was also acted on. §5 now says that microphone capture and
`AudioWorklet` need a secure context, instead of "the network APIs". The
second note, on whether Safari reports an output latency, is already covered:
§7 treats any reported latency as an estimate until it is measured.

## Revert checks after round 1

**32 of 32 fail**: the 29 from `M1-fixes-003`, the 2 for R10-F01, and 1 new
for R11-F08. Each ran in a fresh scratch copy against the whole suite. There
are 231 Python tests and 34 JS tests; F08 added an assertion, not a test.

---

# Round 2 — R12 fix verification: PASS_FOR_SCOPE on both scopes

[R12](goldfish-fix-verification-R12-round-2.md) verified all 5 round-2
digests before and after its review, and the coordinator re-verified them on
return, with 0 mismatches. R12 reproduced 231 Python and 34 JS tests and the
R11-F08 revert. It found R11-F01..F08 fixed, and the `FAULT` on connection
loss to follow from the existing §6 row and §9 rule rather than being a new
policy.

R12 found four new Minors. One iteration remains under §8, so they were fixed.

| ID | Disposition | Mechanism |
|---|---|---|
| R12-F01 | **Fixed** | §14 gains a row: how quickly a lost connection becomes a fault. It names the trade-off and the owners. It is a protocol-affecting threshold, so it is not set by the developer alone |
| R12-F02 | **Fixed** | §9 adds a rejection test for a start or completion sent with the participant capability. It distinguishes the iPad's state reports (events) from actions: each report is recorded against the researcher action that caused it, and one with no matching action is flagged |
| R12-F03 | **Fixed** | D11 cites where "keep 0.3" was offered (the coordinator's option A/B reply) and quotes the developer's answer verbatim |
| R12-F04 | **Fixed** | §10: if the connection has not returned by the end of the session, the researcher uploads the remaining chunks from the iPad once the server is reachable. The iPad refuses a new session while earlier unacknowledged audio remains, so no audio stays into another session |
| Note | **Fixed** | `goal.md` line 3 no longer says "not yet independently reviewed"; it points to the review record. The duplicate D4 row in the dependency table is merged |

These are documentation-only changes; no code or test changed in round 2's
fixes.

---

# Round 3 — R13 fix verification: PASS_FOR_SCOPE on both scopes. `M0-platform-004` is complete

[R13](goldfish-fix-verification-R13-round-3.md) verified all 5 round-3
digests before and after its review. The coordinator re-verified them on
return, with 0 mismatches. R13 reproduced the tests: 231 Python, 34 JS.

- R12-F01, F03 and both notes: fixed.
- R12-F02: fixed in the test list.
- R12-F04: partly fixed. The case where the server never returns is open
  (R13-F02).
- No regression, and no research-owned decision was made by the developer
  alone.

**`M0-platform-004` is complete** for its scope and this snapshot:

- the platform change in `goal.md` 0.4 and `decisions.md` D11;
- the R10-F01/F02 code and record fixes.

The pass is not research approval of the platform or its data flow, and it is
no evidence about Safari or the iPad. Nothing has run on an iPad.

## Open Minors carried forward (owner: developer)

Round 3 was the last iteration under §8. These are recorded, not fixed, to
keep the tree at the reviewed snapshot. Both belong to M3, when the server
protocol and storage are specified, and must be settled before M3's review.

| ID | Summary | Intended fix |
|---|---|---|
| R13-F01 | §9's "flags any report with no matching action" also catches events that no researcher action causes: `TIMEOUT`, `FAULT`, a participant Stop, and prompt events. Read literally, it flags nearly every trial and buries the flag that matters. "Trial advancement" is undefined | Narrow the rule to reports that claim a researcher-owned action: a trial start or a completion mark. List the iPad-originated events explicitly. Define trial advancement as the researcher-owned transitions |
| R13-F02 | §10's end-of-session rule has no logged way to discard audio if the server never returns. The audio would stay on the iPad indefinitely, blocking later sessions, or be wiped with no record. The rule does not say who ends a session while the server is unreachable, and "it" is ambiguous. Neither §14 nor M6 names the case | Add an operator-confirmed, logged discard path, reconciled with withdrawal and retention, plus the M6 test. Name the case in the §14 data-flow row. Fix the pronoun |

R13's leftover note, also carried forward: §9's connection-loss sentence
should point to the §14 timeout row.
