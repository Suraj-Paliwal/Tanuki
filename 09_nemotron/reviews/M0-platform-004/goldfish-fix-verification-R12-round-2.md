# Goldfish review — M0-platform-004 / fix-verification / R12 / round 2

## Provenance and scope

- **Fresh context:** yes. This was a subagent with no development-chat history. It read `AGENTS.md`, `reviewers/GOLDFISH.md`, `EGM_WORKFLOW.md`, `packet-round-2.md`, `packet.md`, R11's report and `resolution.md`, in that order.
- **Snapshot:** packet `M0-platform-004` round 2, base commit `dfd4b5c`, dirty tree.
  - All five round-2 digests were checked with `sha256sum` at the start and with `sha256sum -c` at the end. **All OK both times, so the snapshot is unchanged.**
  - `git status --porcelain .` was identical before and after the test runs.
  - Tests ran with `PYTHONDONTWRITEBYTECODE=1`.
  - The other round-1 files ("as in `packet.md`") were not re-hashed. Only `tools/check_audio.py` is shared with this round, and it matches.
- **Stage:** fix-verification of R11-F01 … F08. I re-read `goal.md` 0.4 in full for new contradictions. Lenses: M3 controller precedence, M4 access control, M3/M6 recording.
- **Files inspected:**
  - `goal.md`: read in full. Compared with `git show dfd4b5c:09_nemotron/goal.md`, and the `git diff dfd4b5c` hunk list checked against the header's list of amended sections.
  - `decisions.md`: D11 (lines 449–513) and the dependency table.
  - `DEVELOPMENT_STATUS.md`: lines 1–25, 98–135 and 210–225, plus grep for D1–D11 and the test counts.
  - `tools/check_audio.py:835–880`.
  - `tests/test_check_audio.py:279–288`.
- **Unavailable:** the developer's actual words when offered the options. I used only the packet's summary.
- **Executed. Python 3.13.9 and Node v24.14.0. No audio device was opened and the web was not used.**
  - `python -m unittest discover -s tests -p "test_*.py"`, run from `09_nemotron`: **PASS, 231 tests, OK.**
  - `node --test tests/test_clock_adapter.mjs`: **PASS, 34 pass, 0 fail.**
  - Reverts on a copy at `C:\Users\suraj\AppData\Local\Temp\claude\d1191bff7cba20a3\141fdcbc-cb95-4015-9edb-c7737d17e303\scratchpad\r12\09_nemotron`, each run against the whole Python suite:

    | Revert | Result |
    |---|---|
    | R11-F08: no-detection `if early_commits:` → `if True:` | **1 failure**: `test_a_microphone_that_hears_nothing_fails_detection` |
    | Control: the same revert with the new R11-F08 `assertNotIn` deleted | **0 failures**. It is the new assertion that catches it |
    | R10-F01 revert 1: `if early_commits:` → `if False:` | **1 failure**: `test_an_early_commit_fails_the_target_when_nothing_is_heard` |
    | R10-F01 revert 2: `FAIL if early_commits else INCONCLUSIVE` → `INCONCLUSIVE` | **1 failure**: `test_an_early_commit_fails_the_target_when_no_detection_is_kept` |
    | Copy restored | Hashes match the packet; 231 OK |

- **NOT_RUN:**
  - The other 29 carried-over reverts. `tools/check_audio.py` is unchanged since round 1 (the digest matches), and only one assertion was added to the tests.
  - Anything on an iPad. None exists in scope.

## My understanding

Under 0.4 the participant iPad's Safari page is the sole trial controller. It plays the stimuli, records continuously, detects speech and decides prompt timing on one `AudioContext` clock that never waits for the network. A local room server serves the site over HTTPS, stores chunked uploads and relays researcher actions from a second device.

Round 2 should leave one rule for losing the server connection mid-trial: a priority-2 `FAULT` that finalizes the recording and uploads buffered chunks later. It should also leave one participant-iPad capability, under which starts and completion marks come only from relayed operator actions. Five Minor wording fixes and one test assertion complete it.

## Verification of R11 findings

| R11 ID | Verdict | Evidence |
|---|---|---|
| F01 (Major) | **Fixed** | See below |
| F02 (Major) | **Fixed in the definition.** A test-list residue remains (R12-F02) | See below |
| F03 | **Fixed** | `goal.md:241` now says "need not lose audio already captured". Unacknowledged chunks lost to a reload, crash or eviction are recorded as a gap, "never as silence". `goal.md:302` adds the matching criterion |
| F04 | **Fixed in substance** | `decisions.md:454–455`: the shared clock is "a hypothesis for M1". Lines 461–462: a server-timed design "was not offered". Lines 510–512: both overturn conditions were added. One provenance residue remains (R12-F03) |
| F05 | **Fixed** | `decisions.md:490–493` carries the audible-end lesson. Lines 497–500 state that Safari has no direct equivalent of D3's device timestamps, which makes it an M1 question |
| F06 | **Fixed** | The header (`goal.md:6`) lists §11. The diff hunks touch exactly §§4, 5, 7, 9, 10, 11, 12, 13 and 14, and §6 is untouched. `goal.md:258` says the experiment's server needs no GPU. `DEVELOPMENT_STATUS.md:70` reads "D1-D11" |
| F07 | **Fixed** | `goal.md:113`: the researcher taps on the iPad during setup and the tap is logged. A relayed Start is not a gesture. Resuming after an interruption needs the researcher at the iPad |
| F08 | **Fixed** | `tests/test_check_audio.py:287–288`. The revert is caught, and the control run shows the new assertion is what catches it |
| Safari note | **Acted on** | `goal.md:112` now names `getUserMedia` and `AudioWorklet` |

**F01: §6 and §9 now agree.**
- `goal.md:158` (priority 2, "control-connection fault → Stop output; finalize recoverable recording; `FAULT`") and `goal.md:216` ("ends the attempt as `FAULT`") give one outcome.
- `goal.md:302` says such an attempt is flagged, and `goal.md:241` keeps the chunk rule consistent.
- **Is `FAULT` a new policy?** No. Under 0.3 (`git show dfd4b5c`), priority 2 already listed "control-connection fault → `FAULT`". §9 already required that "losing the controlling UI must produce a defined fault/stop rather than an unsupervised continuing experiment".
- Under 0.4 the server link is the only path for researcher control. Classing its loss as a control-connection fault therefore applies the existing table and the existing no-unsupervised-trial rule. It does not invent a disposition.
- The table remains a "proposed operational policy" for the research freeze (`goal.md:153`), and the §14 "event precedence" row covers it (`goal.md:324`).
- What the fix leaves undefined is *when* a loss is recognised (R12-F01).

**F02: one definition.**
- The 0.3 "participant-display capability" and the 0.4 "controller capability" sentence are gone. `goal.md:218` defines one "participant-iPad capability".
- It permits display updates, recording upload, controller-event reporting and Stop. It denies start and completion, which come only via relayed operator actions, and it denies scoring and exports.
- That settles R11's two-implementer split.

## Findings

### M0-platform-004-R12-F01 — Minor — Nothing defines how quickly a lost server connection must be detected; meanwhile completion marks can be silently lost

- **Location:** `goal.md:216` ("Losing the server connection during a trial is a control-connection fault …"); `goal.md:158`; `goal.md:147` (completion suppression); §14 `goal.md:324`.
- **Requirement:**
  - §6: completion must reliably suppress the prompt, tested "immediately before each threshold".
  - R11-F01's proposed fix asked "whether a brief reconnect within N seconds is tolerated".
  - §6: "Do not continue a trial while … broken".
- **Evidence:**
  - The spec names the event but not how it is detected.
  - Implementer A treats only a WebSocket or TCP close as loss. On Wi-Fi, a silent link drop can take seconds or tens of seconds to surface. During that window the iPad still believes it is supervised. A researcher completion mark sent into the dead link never arrives, and the iPad can commit the encouragement after the participant said 「以上です」. The result is a post-completion prompt that, under §6, is a deviation and not a fault.
  - Implementer B uses an application heartbeat with a short timeout. Every sub-second blip then ends the trial as `FAULT`. Under `goal.md:149` the story cannot be replayed without a recorded protocol decision.
  - The two implementations produce different fault and deviation counts from the same room Wi-Fi.
  - The resolution chose "no reconnect tolerance" only implicitly.
- **Consequence:** the F01 rule is single in outcome but not in trigger. Its trigger decides whether network trouble shows up as lost trials or as unflagged post-completion prompts. That data-quality trade-off is the research director's to see. "Event precedence" in §14 does not make it visible.
- **Proposed fix:**
  - State a detection bound: for example, an application-level heartbeat from server to iPad with a maximum silence of X ms, frozen with the precedence table.
  - Say that a missed heartbeat is the fault.
  - In the §14 precedence row, name "server-connection-loss detection bound (each loss voids the trial)".
- **Verification:**
  - A re-read finds the bound in §9 and §14.
  - The M3 fake-clock test list includes a completion mark sent during an undetected outage just before the 0.5 s threshold.
- **Scope blocked:** none for synthetic work. It must be settled before M3 freezes the controller.

### M0-platform-004-R12-F02 — Minor — The new F02 rule has no rejection test in §9's list, and "trial advancement" is not distinguished from the iPad's own state transitions

- **Location:** `goal.md:218`. The test list reads "rejection tests for untrusted origins, absent credentials and unauthorized event/export subscriptions", unchanged from 0.3. The same paragraph says "denies trial advancement" while also permitting "controller-event reporting".
- **Requirement:** R11-F02's verification criterion: "The §9 test list includes the iPad-originated-advance rejection". AGENTS.md: test observable behaviour and failure modes.
- **Evidence:**
  - The rule "the server rejects any start, completion … request made with the participant capability" exists, but no test is listed for it. This is the one test that shows the server, not only the iPad UI, enforces it.
  - The iPad is the trial controller. It legitimately advances `STORY → … → FINALIZING` and reports terminal reasons, including `COMPLETION_CANDIDATE` and `TIMEOUT`, through "controller-event reporting".
  - The spec does not say whether the server must check that a reported `COMPLETION_CANDIDATE` is paired with a relayed operator completion. It also does not say whether "trial advancement" means starting the next trial or any state transition.
  - An implementer reading "trial advancement" literally could reject the iPad's own event reports.
  - An implementer reading "controller-event reporting" broadly could accept an unpaired iPad completion event. That is exactly the hole R11-F02 described.
- **Consequence:** the access rule is stated but not yet testable without interpretation. The M4 "Owner enforced?" check has no named test.
- **Proposed fix:**
  - Define "trial advancement" as starting a trial or moving to the next trial.
  - State that the server accepts a `COMPLETION_CANDIDATE` event only when it references a relayed operator completion action.
  - Add to the rejection-test list: an iPad-originated start, or a completion without a matching operator action, is refused.
- **Verification:** a re-read; the M3/M4 test list contains the case.
- **Scope blocked:** none for synthetic work.

### M0-platform-004-R12-F03 — Minor — D11 says "Keep 0.3" was one of the options offered, but the packet's option list does not include it

- **Location:** `decisions.md:470–473` ("The developer was offered these, in two questions: Keep 0.3 … Rejected: the product must run on an iPad or a website.").
- **Requirement:** packet Q2, "a decision that the developer did not make"; R11-F04's "cite where it was offered".
- **Evidence:**
  - `packet.md:23–29` lists the two questions: hosting ("all on the iPad", "local server, iPad as screen", "online website") and researcher control ("second device", "hidden mode").
  - "Keep 0.3" is in neither question, and its rejection reason is not in the packet.
  - The round-2 wording asserts *more* firmly than round 1 that it was offered "in the two questions".
  - I cannot see the developer's words, so the rejection may be accurate, but it is attributed to the developer without a source.
- **Consequence:** a future reader asking whether returning to the PC design was ever rejected by the developer, for example if D11's overturn conditions trigger, would rely on an unsourced reason.
- **Proposed fix:** Move "Keep 0.3" out of the "offered in two questions" list. Mark it as the coordinator's reasoning, or cite where the developer stated "must run on an iPad or a website".
- **Verification:** a re-read against `packet.md:23–29`.
- **Scope blocked:** none.

### M0-platform-004-R12-F04 — Minor — If the connection never returns, "upload when the connection returns" conflicts with "holds no participant audio between sessions"

- **Location:** `goal.md:216` ("uploads the buffered chunks when the connection returns"); `goal.md:241` ("the iPad deletes its copy only after [server verification], and holds no participant audio between sessions").
- **Requirement:** §10 data handling; the new §14 data-flow row (`goal.md:327`).
- **Evidence:** this interaction is new with the F01 fix. Consider a server crash or a network that does not recover before the session ends. The iPad may not delete unverified chunks, but it must not hold audio between sessions. The spec gives no rule for which wins, and none for who is told.
- **Consequence:**
  - One implementer keeps participant audio on the iPad indefinitely, which is outside the approved data flow.
  - Another deletes it, and the recording is lost without the server-side gap record that §10 requires.
- **Proposed fix:** State the end-of-session rule for unverified chunks. For example: the session cannot be closed on the iPad while unverified chunks exist. The researcher must either restore the server or explicitly discard them, and the discard is logged as a gap. Name the case in the §14 data-flow row.
- **Verification:** a re-read; an M6 failure-test row for "server unavailable at session end".
- **Scope blocked:** none for synthetic work. It belongs to the §14 data-flow gate before collection.

## Notes, not findings

- `goal.md:3` still reads "the change is not yet independently reviewed". R11 has reviewed it, with scope A NEEDS_FIXES, so the line is now stale. It has no requirement consequence. Consider "under review as M0-platform-004".
- `goal.md:310` (conversation release: "runs on this PC") and `goal.md:260` (RTX 2080 Ti) are consistent with the new §11 wording, which says conversation may need a different machine. They read naturally as the development GPU PC, so they need no change.
- `decisions.md:522–530`: the dependency table lists D4 twice and puts D11 before D7. This is cosmetic.

## Open research decisions / evidence gaps

- The §14 rows for the 0.4 data flow (`goal.md:327`), the iPad hardware and tolerance (`goal.md:326`) and event precedence (`goal.md:324`) remain open. R12-F01 and R12-F04 add detail those gates need. They gate collection, not synthetic development.
- No iPad evidence exists. Every Safari behaviour in §5 and the M1 row is NOT_RUN by design.
- Scope B numbers are PC history under 0.4. The R10 residual (no electrical reference) still stands.

## Verdict

| Scope | Verdict | Basis |
|---|---|---|
| **A** — `goal.md` 0.4 and D11 after the R11 fixes | **PASS_FOR_SCOPE** | Both Majors are fixed. §6 and §9 give one `FAULT` disposition, and it follows from the existing priority-2 row and the 0.3 no-unsupervised-trial rule rather than from a new policy. The iPad has one capability definition. F03–F07 are fixed. No acceptance criterion was weakened, and no new overstatement was found. Four new Minors (R12-F01 … F04) remain; none blocks synthetic work. |
| **B** — R10-F01/F02 and R11-F08 | **PASS_FOR_SCOPE** | The F08 revert fails the suite, and a control run confirms the new assertion is what catches it. Both R10-F01 reverts still fail. 231 Python and 34 JS tests pass. `check_audio.py` is unchanged since round 1. |

These verdicts cover only the snapshot hashed above. They are not iPad validation, research approval or a timing guarantee.
