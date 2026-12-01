# Goldfish review — M0-platform-004 / fix-verification / R13 / round 3

## Provenance and scope

- **Fresh context:** yes. This was a subagent with no development-chat history. It read `AGENTS.md`, `reviewers/GOLDFISH.md`, `EGM_WORKFLOW.md`, `packet-round-3.md`, `packet.md`, the R12 report and `resolution.md`, in that order. It did not open R11's report in full. R12's verification table was the regression baseline.
- **Snapshot:** packet `M0-platform-004` round 3, base commit `dfd4b5c`, dirty tree.
  - All five round-3 digests were checked with `sha256sum` at the start and again at the end, after this report was written. **All matched both times, so the snapshot is unchanged.** The five files are `goal.md`, `decisions.md`, `DEVELOPMENT_STATUS.md`, `tests/test_check_audio.py` and `tools/check_audio.py`.
  - `git status --porcelain .` was identical before and after the test runs.
  - Tests ran with `PYTHONDONTWRITEBYTECODE=1`.
- **Stage:** fix-verification of R12-F01 … F04 and R12's two acted-on notes, plus the packet's interaction questions:
  - the §10 end-of-session upload rule and its "refuse a new session" rule;
  - the §9 events-versus-actions rule;
  - research-director ownership;
  - regression of everything R11 and R12 passed.
- **Files inspected:**
  - `goal.md`: read in full, lines 1–339. The `git diff -U0 dfd4b5c` hunk list was checked against the header's list of amended sections.
  - `decisions.md:440–533`: D11 and the dependency table.
  - `DEVELOPMENT_STATUS.md`: grep for the checkpoint, the test counts and line 70.
  - `reviews/INDEX.md:25–27`.
- **Unavailable:**
  - The round-2 text of `goal.md`. I had no copy of it, so I identified the round-3 changes from the resolution and R12's quoted lines rather than from a round-2-to-round-3 diff.
  - The coordinator's actual option A/B message. For it I used the packet's quotation.
- **Executed.** Python 3.13.9 and Node v24.14.0. No audio device was opened and the web was not used.
  - `python -m unittest discover -s tests -p "test_*.py"`, run from `09_nemotron`: **PASS, 231 tests, OK.**
  - `node --test tests/test_clock_adapter.mjs`: **PASS, 34 pass, 0 fail.**
- **NOT_RUN:**
  - Revert experiments. No code or test changed this round, and both code digests match the packet.
  - Anything on an iPad. None exists in scope.

## My understanding

Under `goal.md` 0.4, the participant's iPad in Safari is the only trial controller. It plays the stimuli, records continuously, detects speech and decides prompt timing on one `AudioContext` clock that never waits for the network. A local room server serves the site, stores chunked uploads and relays researcher actions from a second device.

Round 3 should make four changes:

- add a §14 row that leaves open, unset, how quickly a lost connection becomes a fault;
- add a §9 rejection test for a start or completion mark sent with the participant capability, plus a rule separating the iPad's state reports (events) from researcher actions;
- in D11, cite and quote where "keep 0.3" was offered and rejected;
- in §10, give an end-of-session rule for chunks the server has not yet acknowledged, so that no participant audio stays on the iPad into another session.

## Verification of R12 findings

| R12 ID | Verdict | Evidence |
|---|---|---|
| F01 | **Fixed** | `goal.md:329` adds a §14 row for the connection-loss detection timeout. It states the trade-off in both directions: a short timeout voids trials that cannot be replayed, and a long one lets a completion mark miss the prompt. The owner is "Developer + research director, informed by M1/M6 network measurements, before collection". No value is set. Readiness Q3 is satisfied. One residue is noted below |
| F02 | **Fixed in the test list.** A new ambiguity was introduced (R13-F01) | `goal.md:218` now lists "a trial start or completion mark sent with the participant capability" among the rejection tests, and adds the events-versus-actions sentence. "Denies trial advancement" is still not defined, which was half of R12's proposed fix. R13-F01 covers the consequence |
| F03 | **Fixed** | `decisions.md:470–477` cites "the coordinator's reply on 2026-11-22, option A (keep 0.3) or option B". It quotes the answer exactly as the packet gives it: "option b as i needed it all to be runned in an ipad or on a website". It then lists the two later questions separately. The line 476 description ("native audio on a Windows PC, the iPad only as a display") matches the packet's "the PC runs the audio and the iPad shows Tanuki" |
| F04 | **Partly fixed.** The cross-session conflict is gone, but the rule has no exit path (R13-F02) | `goal.md:241`: after the session, the researcher uploads the remaining chunks once the server is reachable. The iPad refuses a new session while unacknowledged audio remains, the delay is logged, and "no participant audio stays on the iPad into another session". This removes R12's "keep indefinitely versus delete without a gap record" split for the case where the server *comes back* |
| Note: line 3 | **Fixed** | `goal.md:3`: "review record `reviews/M0-platform-004/`" |
| Note: D4 row | **Fixed** | `decisions.md:529` has one D4 row. D11 still sits before D7 (line 531), which is cosmetic and was not part of the fix |

**Residue on F01, not a finding.** `goal.md:216` still says "Losing the server connection during a trial is a control-connection fault" and does not say that the detection bound is open in §14. A reader of §9 alone would not know that the trigger is undecided. A cross-reference such as "(detection bound: section 14)" would close this. The §14 row is in the section every implementer must consult before collection, so I do not rate it as a defect.

## Interaction checks (readiness Q2)

- **§10 end-of-session rule against the rest of 0.4:**
  - No contradiction with §9's automatic upload "when the connection returns" (`goal.md:216`). Within a session the upload is automatic; after the session it is researcher-initiated.
  - No contradiction with §12's "changes require ending the session and creating a new configuration version" (`goal.md:290`). The new session simply waits for the upload.
  - No contradiction with the §13 criterion at `goal.md:302`.
  - The gaps are the missing exit paths in R13-F02.
- **§9 events-versus-actions rule:** it conflicts with events that have no researcher cause. See R13-F01.
- **Research ownership (Q3):**
  - The timeout is left open (F01).
  - The F04 rule lets participant audio remain on the iPad after the session for an unbounded time. `goal.md:241` ends with "must be in the data inventory and approved data flow", and the §14 data-flow row (`goal.md:327`) is open. So the developer has not approved it on the director's behalf. The §14 row does not name the case, however (R13-F02).
- **Regression:** I found every location R12 cited for R11-F01 … F08 still in place:
  - `goal.md:112–113`, `158`, `216`, `218`, `241`, `258` and `302`;
  - `decisions.md:454–455`, `460–466`, `494–506` and `511–517`;
  - `DEVELOPMENT_STATUS.md:70` ("D1-D11").

  The `git diff dfd4b5c` hunks touch only line 3, the header and §§4, 5, 7, 9, 10, 11, 12, 13 and 14, which matches the header. The tests reproduce 231 and 34.

## Findings

### M0-platform-004-R13-F01 — Minor — "Flags any report with no matching action" covers events that have no researcher cause

- **Location:** `goal.md:218`. The text reads: "The iPad's own state reports (for example that a trial it was told to start has started, or that a completion mark it received was applied) are events, not actions: the server records each against the researcher action that caused it and flags any report with no matching action." The same paragraph still says "denies trial advancement", which is undefined.
- **Requirement:**
  - §6 (`goal.md:124`, `155–162`): several terminal reasons and controller events arise on the iPad with no researcher action. These are `TIMEOUT` at the cap, `FAULT` from an audio, clock or storage failure, and a participant Stop, which the iPad capability explicitly permits and which ends as `ABORTED`. So do the encouragement candidate, commit and cancellation, speech onset and offset, and the in-trial transitions `STORY → INSTRUCTION → AWAITING_SPEECH → RECALL`.
  - §9 (`goal.md:216`): the connection-loss `FAULT` is decided on the iPad while it is disconnected and reported when the link returns.
  - §13 (`goal.md:304`): exports must distinguish deviation from the other outcomes.
- **Evidence:**
  - The examples in the parenthesis are action-caused reports, but "each" and "any report" have no such limit.
  - Implementer A flags every report without a matching researcher action. Then every trial produces flags: each timeout, fault, participant Stop and prompt commit. If "flags" is read as flagging the attempt, which is how §6, §9 and §13 use "flagged attempt", every timed-out and every prompted trial becomes a flagged attempt. The one flag that matters, an iPad `COMPLETION_CANDIDATE` or trial start with no relayed operator action (the hole R11-F02 described), is buried among them.
  - Implementer B limits the rule to start and completion reports. That is probably the intent, but the text does not say so.
  - The two implementations give different flag and deviation counts for the same session.
- **Consequence:** this is the M4 "Owner enforced?" check. Its detection signal for an unauthorized completion is either drowned in false flags, or depends on an unstated narrowing. Neither is the R12-F02 proposal's testable rule: "accept a `COMPLETION_CANDIDATE` only when it references a relayed operator completion action".
- **Proposed fix:**
  - Limit the sentence to the reports that follow from an action: "Reports that a trial started or that a completion mark was applied are recorded against the researcher action that caused them; such a report with no matching action is flagged."
  - State that the iPad's other controller events (timing, prompt, fault, timeout, participant Stop) are recorded as reported and need no matching action.
  - Optionally define "trial advancement" as starting a trial or moving to the next trial.
- **Verification:** a re-read. An M3/M4 test pair:
  - an unpaired completion report is flagged;
  - a `TIMEOUT` or connection-loss `FAULT` report is not.
- **Scope blocked:** none for synthetic work. It must be settled before the M3/M4 server event schema is frozen.

### M0-platform-004-R13-F02 — Minor — The end-of-session rule has no path for a server that never returns, and does not say who ends a session the server cannot see

- **Location:** `goal.md:241`. The text reads: "If the connection has not returned when the session ends, the researcher uploads the remaining chunks from the iPad once the server is reachable, before anything else is done on it; the iPad refuses to start a new session while unacknowledged audio from an earlier one remains". Related locations are the §14 data-flow row (`goal.md:327`) and M6 (`goal.md:282`).
- **Requirement:**
  - §10: no participant audio is held outside the approved data flow, and a missing range is recorded as a gap, never as silence.
  - R12-F04's proposed fix offered "restore the server *or explicitly discard them*, and the discard is logged as a gap", and asked to name the case in the §14 row and add an M6 test row.
  - AGENTS.md: test failure modes.
- **Evidence:**
  1. **No terminal path.** Consider a server whose disk or session record is lost, or which is replaced. The rule then keeps participant audio on the iPad indefinitely and blocks every later session on that iPad. The only practical way out is to clear Safari's website data, which is an unlogged discard. The server may never have received a final length for the attempt, so the gap rule cannot record the missing range. The unacknowledged audio then disappears with no record of it, which is the outcome §10 forbids.
  2. **"When the session ends" is undefined while disconnected.** Ending a session is a researcher action relayed through the server (`goal.md:212`, `216`), so it cannot happen while the server is unreachable. One implementer treats the iPad's own "session over" state as the end. Another waits for a server-side close, which in turn waits for reconnection.
  3. **Ambiguous referent.** "Before anything else is done on it" could mean the iPad or the server.
  4. **Not named in the gate or the tests.** The new case, participant audio on the iPad past the end of the session for an unbounded time, is not named in the §14 data-flow row (`goal.md:327`). M6 lists "network loss" (`goal.md:282`), but no case of a server that is unavailable at the end of the session.
- **Consequence:**
  - The F04 fix removes the cross-session conflict R12 found only when the server eventually returns.
  - In the permanent-loss case, two implementers still diverge: one keeps the audio forever, the other deletes it unlogged. That is R12-F04's original failure, moved to a rarer trigger.
  - The research director reviewing the §14 data-flow row is not shown that holding audio on the iPad may now outlast the session.
- **Proposed fix:**
  - Add an explicit, logged researcher discard for unacknowledged chunks that cannot be uploaded. It records the attempt, the known sample range and the reason on the server when the server is next available, or in a local audit entry the iPad uploads later.
  - Define the end of a session while disconnected as the researcher closing it at the iPad.
  - Replace "it" with "the iPad".
  - Extend the §14 data-flow row: "including unacknowledged audio held on the iPad after a session until upload or a logged discard".
  - Add "server unavailable at session end" to the M6 failure tests.
- **Verification:**
  - A re-read finds the discard path and the §14 wording.
  - An M3/M6 test: with the server unavailable at the end of the session, a new session is refused; after a logged discard it is allowed, and a gap or discard record exists.
- **Scope blocked:** none for synthetic work. It belongs to the §14 data-flow gate before collection.

## Open research decisions / evidence gaps

- The §14 rows for the 0.4 data flow (`goal.md:327`), the connection-loss timeout (`goal.md:329`), event precedence (`goal.md:324`) and iPad hardware and tolerance (`goal.md:326`) remain open. They gate collection, not synthetic development.
- No iPad evidence exists. Every Safari behaviour in §5 and the M1 row is NOT_RUN by design.
- Scope B is PC history under 0.4. I did not re-run any revert this round; the code digests are unchanged from R12's verified snapshot.

## Verdict

| Scope | Verdict | Basis |
|---|---|---|
| **A** — `goal.md` 0.4 and D11 after the R12 fixes | **PASS_FOR_SCOPE** | R12-F01 and F03 are fixed, and both notes are fixed. F02's rejection test is added, and F04 resolves the cross-session conflict when the server returns. The connection timeout is left open in §14 with the research director as co-owner, so no research decision was made unilaterally. No R11 or R12 fix regressed, and no acceptance criterion was weakened. Two new Minors remain (R13-F01, R13-F02). Both are wording or edge-case gaps, with gates at M3/M4 and before collection. Neither is a Major under §8 |
| **B** — R10-F01/F02 and R11-F08 (regression only) | **PASS_FOR_SCOPE** | `tools/check_audio.py` and `tests/test_check_audio.py` match the packet digests. 231 Python and 34 JS tests pass |

This is the final iteration under `EGM_WORKFLOW.md` §8. The two Minors can be fixed, or deferred with a named owner and gate, without another review loop. These verdicts cover only the snapshot hashed above. They are not iPad validation, research approval or a timing guarantee.
