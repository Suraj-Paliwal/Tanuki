# Resolution — UI-001

## Round 1 (R53: NOT_READY, 2 Major, 5 Minor)

| Finding | Severity | Resolution |
|---|---|---|
| R53-F01: the rating form for the trial that just ended never appeared (refreshed before `trial.json` existed) | Major | The researcher page now also refreshes the ratings when an upload is recorded (`state.uploads`), i.e. after finalize writes the record. Headless check with the real order: the trial ends, the record is written 0.8 s later, the upload is recorded. The form appeared without a reload (card hidden before, 1 form after). |
| R53-F02: the microphone stayed open during a break, while the page said nothing was recording | Major | A break now closes capture (`ipad.js` `startBreak` and `closeAudio`). The iPad waits until the previous attempt is done (tail recorded, chunks acknowledged, finalized), then stops the microphone track (its end handlers detached, so it is not a fault), disconnects the capture worklet and closes the audio context. The microphone indicator goes off. Only then does it show the rest screen and report `break_shown` with `capture_closed: true`. The server sets `ipad_ready` false at the break and keeps it false until the iPad enables audio again after `break_end`; an `audio_enabled` during a break is ignored. End break shows the labelled "Turn on microphone and sound" button again, and the iPad says so; no trial can start before it is tapped (ui/ux.md 7: "resume needs a labelled action"). Tests: the server rules (`test_the_break_is_confirmed_only_when_the_ipad_closed_capture`, and the updated break test refusing a start until audio is enabled). The iPad page itself is not run headless (it needs the microphone): **to be checked on the iPad**. |
| R53-F03: the page claimed the rest screen showed without the iPad's acknowledgement; a reload during a break lost it | Minor | The state has `break_confirmed`, set only by a matching `break_shown` with `capture_closed`. The page says "Starting the break: waiting for the iPad to close its microphone…" until then. A new claim resets the confirmation. `/api/ipad/session` gives `on_break` and `break_action`, so a page reloaded during a break shows the rest screen and confirms it. Tested on the server. |
| R53-F04: the stop-reason select kept its last value | Minor | It resets to "Researcher stop" as each Stop is sent. A stop with no reason is recorded as `researcher` (tested). |
| R53-F05: the interruption question was forced to n/a for a recovered attempt, and a prompt cut off before it was audible counted as played | Minor | `encouragement_played` returns `None` when the record cannot tell (no play record, e.g. recovered after a reload). The form then offers 1–5, skipped and n/a, with a note, and the server accepts any of them. A prompt whose audible start is after the trial's end did not play. Tested. |
| R53-F06: the export lost the stop reason; an unreadable `rating.json` looked like "not rated" | Minor | `attempts.csv` has `terminal_detail` (the stop reason or fault kind). An unreadable rating file is reported in the export's problems. |
| R53-F07: tests would not catch reverts of most UI behaviour | Minor | Added: break confirmation and readiness, reload during a break, the default stop reason, a stale rating version, the Origin check on the rating route, and the played or unknown rules. The two page fixes (ratings refresh, select reset) were checked headless. The iPad break flow remains untested until the iPad run. |

Snapshot after the fixes, for the round-2 check of F01 and F02:

| Path | SHA-256 |
|---|---|
| `experiment/ipad.js` | `07027324ec32830b8ce697cc9a8c8d7451a27eadcbe4319757a142bdb2bb3372` |
| `experiment/researcher.js` | `430cbb8e34535a453c8e7c24a749daca2516ebc431eb1451c8a153168dd903bb` |
| `tools/experiment_server.py` | `a94bdbc4924e8666e6aeaf4f50cc05c52feb59d59516e6018f91671dee4a8e1f` |
| `ratings.py` | `043c455bd4e408823ccf0e4de71671c99a0d2e66452d8c78feb3509d35d8cdfa` |
| `scoring.py` | `7332a35c1e30648af0f53824cf703e74c6a71a138109626057a92a44d91c5cbc` |
| `tools/export_results.py` | `19588e02b15e8e37a0f01aa71e36e7980ebb3bd1c5a4809af38daac1cccf1d98` |
| `tests/test_ratings.py` | `8a6b148e953d6b7d050a23784825d365fa3a11e758fbc21db7369de9de2373cf` |

Tests: 407 Python and 175 JavaScript pass.

## Round 2 (R54: PASS_FOR_SCOPE for R53-F01 and F02, 3 Minor)

| Finding | Severity | Resolution |
|---|---|---|
| UI-001-R54-F01: End break accepted while the iPad was still closing capture left the iPad stuck; a confirmation for an earlier break was accepted | Minor | The server refuses `break_end` until the iPad confirms the break ("wait a moment"), and the researcher page keeps End break disabled until then. A confirmation counts only with the current break's action ID. On the iPad, if End break arrives while capture is closing anyway, the labelled re-enable is offered as soon as closing finishes, never left disabled. Tests: the refusal, and a confirmation for another action ignored. |
| UI-001-R54-F02: a page reloaded around a break could miss it (break state read before the claim) | Minor | The claim response carries `on_break` and `break_action`, and the iPad uses them, so the state is as of the moment it takes control. Test: the claim during a break returns them. |
| UI-001-R54-F03: SETUP did not explain the break sequence | Minor | SETUP §5 now describes it: the previous recording finishes saving, the microphone closes and the light goes off, the rest screen appears, End break waits for the confirmation, and the labelled tap is needed to resume. |

**UI-001 is complete** for its scope. **Still to be checked on the iPad:**
- the iOS microphone indicator and the "マイク オン" light go off before the rest screen;
- no fault is logged for the deliberate close;
- the re-enable reopens capture, and the next trial records normally;
- a reload during a break shows the rest screen;
- several breaks in one session (each re-enable loads the speech detector again).

The iPad break code has no automated test. Tests: 407 Python and 175 JavaScript pass.

| Path (after round 2) | SHA-256 |
|---|---|
| `tools/experiment_server.py` | `245735fe62a4121d7e8aa9e4d75bf39afc79b80db622129986476cae308aa217` |
| `experiment/ipad.js` | `5b1d8963d45a965254c8c51a1b4f643e96dd3dd0b082de9948cdefcb547f258e` |
| `experiment/researcher.js` | `e825d719ee24c4f5a3510c9cb62fe794d1ba58c5e49ebbe5a48c21c126c7efc8` |
| `tests/test_ratings.py` | `c9d3cd5c6089d5f3610181c6df28d05d0231fa91f2ca7e61784322d266d7dc59` |
| `SETUP.md` | `2f5325a9ec62d796e60903498367424456ef189173cc28d0a3c87af3cd8efb01` |
