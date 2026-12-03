# M3-001 resolution

## Round 1 — R32 review: NOT_READY (6 Major, 6 Minor)

Report: [goldfish-review-R32-round-1.md](goldfish-review-R32-round-1.md). All twelve findings are accepted and fixed. Because Majors were found, a fix-verification round follows (lighter cadence: fix-verification only for a Blocker or Major).

**Process note (R32):** the page files changed while R32 reviewed, because of the layout redesign the developer asked for during the review. That redesign changed only presentation and display hooks (`data-phase`, `data-stage`, status mirroring, badges); R32's findings did not depend on it. R32 noted that `researcher.js` no longer disabled Start for a finished trial. That is true: the button is no longer drawn for a finished trial, and the server still refuses a rerun (409).

| Finding | Severity | Fix | Test |
|---|---|---|---|
| F01 refused start sticks | Major | The server closes the active attempt on a matching `start_refused` (it is not marked done, so it can be started again). `start_trial` needs the iPad to have reported `audio_enabled`; a new claim resets that. The researcher's Start is enabled only when the iPad is ready. The iPad accepts a start while the previous attempt is still finalising (it refuses only while one is unfinished). | `test_a_start_needs_audio_enabled_and_a_refused_start_does_not_stick` |
| F02 playback failure not a fault | Major | `runner.apply` catches any failure of an action (`play`, `stopAll`) and applies `fault('playback_failed')` through the urgent path. A prompt that fails after commitment is a fault; it is never retried. The iPad starts an attempt only when `ready` (set after every clip is decoded). | `a story that cannot play…`, `a prompt that cannot play…` |
| F03 stalled capture or clock undetected | Major | `CaptureWatchdog` (capture.js), checked every 250 ms during an attempt: no quantum for 500 ms → `capture_stalled`; `currentTime` unchanged for 1000 ms → `audio_clock_stalled`. The limits are wider than R32 suggested (250 ms), to allow for main-thread jank; whether Safari stalls this way is still unverified. | `the watchdog reports…` |
| F04 decision lag outside the lateness budget | Major | `trial.js` passes `max(confirmed_time, e.t)` as the discovery time, so lag counts toward the budget and a late offset is refused with `deadline_already_past`. `DetectorFeed` faults with `detector_backlog` when the lag exceeds 0.25 s. `pause.js` is unchanged (parity holds). | `an offset learned late…`, `a detector that falls behind…` |
| F05 any page can finalise | Major | `/api/ipad/finalize` requires the current claim. A reloaded page claims first, then finalises what it holds. | `test_only_the_controlling_page_can_finalise` |
| F06 storage write failure silent | Major | `storeChunk` catches a failed `queue.add`; during a trial that is `fault('storage_write_failed')`, after it a report to the server. | page only; not unit-tested |
| F07 zero-chunk finalise crashes | Minor | The store creates the attempt directory and records "no chunks received". The iPad retries finalise up to 10 times, then marks the attempt done with an error status and reports `finalize_failed`. | `test_an_attempt_with_no_chunks_finalises_with_a_problem_recorded` |
| F08 refused chunk blocks the queue | Minor | A 4xx other than 408/429 or a lost claim is permanent: the chunk is marked `refused`, kept, and skipped. After any successful finalise, the iPad releases the chunks the server acknowledged; refused chunks stay on the device. Still open: a recorded way for the researcher to clear refused chunks, which keep blocking a new session. | `a chunk the server refuses for good…` |
| F09 onset loses to an earlier-dated commit | Minor | On each tick the runner flags an onset already decided by now (`onsetPending`); the guard refuses commitment with `speech_onset_pending`. | `an onset decided before a tick…` |
| F10 dead page's poll keeps the claim | Minor | Waking from a poll no longer refreshes `last_seen`. A claim is live while a poll is in progress (up to the poll length plus 1 s) or within 5 s of the last request. The page retries the claim every 2 s, up to 15 times. | `test_a_dead_pages_poll_does_not_keep_its_claim_alive` |
| F11 failed enable leaks the microphone | Minor | The catch block closes the worklet port, stops the tracks, closes the context and clears the indicator. | page only; not run |
| F12 time basis unlabelled | Minor | `record().time_basis` labels `recall_zero` and `prompt_ended_at` as estimates with their method, records the track's reported input latency, and says `deadline_to_audible_estimate` understates by the input latency. | — |

Suites after the fixes: 290 Python, 148 JavaScript, parity check OK. Headless end-to-end runs 4 and 5 (`validation/experiment_headless.md`): run 5 clean. In run 4 the headless page reported itself hidden 3 s into `t1`, and the page ended that attempt as `FAULT` (`page_hidden`), as designed.

Round 2: fix verification, [packet-round-2.md](packet-round-2.md).

## Round 2 — R33 fix verification: PASS_FOR_SCOPE (1 new Minor)

Report: [goldfish-fix-verification-R33-round-2.md](goldfish-fix-verification-R33-round-2.md). F01–F06 closed: each of the 12 reverts was caught by its new test, and R32's demonstrations no longer reproduce. F07–F12 are as described. The page wiring for F03, F06 and F11 was checked by reading the code only.

| Finding | Severity | Fix | Evidence |
|---|---|---|---|
| R33-F01: a start inside the previous attempt's 0.5 s tail cut the tail short while the record said 0.5 s; `detector.reset()` could race the old attempt's inference | Minor | The iPad defers a start until the previous attempt's tail is recorded and its detector queue has drained (or the 2 s wait has ended), then resets the detector and starts. | Headless run, Start sent as soon as the server showed `t1` ended: `t1`'s kept tail is 0.499 s (R33 measured 0.040 s before the fix); `r1` 0.501 s; both uploads complete and continuous. Page wiring only; no unit test. |
| nit: `cap_at` unlabelled | — | `time_basis.cap_at`: "estimate: recall_zero + cap_s". | — |

Fixed without re-review, under the lighter cadence. **`M3-001` is complete.**
