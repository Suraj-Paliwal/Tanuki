# M2-001 resolution

## Round 1 — R36 review: NOT_READY (3 Major, 2 Minor)

Report: [goldfish-review-R36-round-1.md](goldfish-review-R36-round-1.md). All accepted and fixed; Majors → fix verification (round 2).

| Finding | Severity | Fix | Test |
|---|---|---|---|
| F01 stimuli checked only at server start: a changed/deleted file after start still let a session be created; a missing file dropped the iPad's connection | Major | `check_stimuli` runs again on every session creation and every researcher-page read (`_recheck_stimuli`), so a re-render or a broken file is shown at once and blocks creation. A missing file is a clean 404. An iPad already in a session verifies each file against its session's manifest and refuses a mismatch. | `test_files_changed_after_start_are_caught_when_a_session_is_created` |
| F02 typed plan recorded as `allocation` | Major | Always `development` until the frozen allocation is loaded. | `test_a_typed_plan_is_recorded_as_a_development_plan` |
| F03 `verify_track` passed a mouth that never opens (NaN correlation) | Major | Fails on a non-finite correlation and when the mouth never opens past 0.2. | `test_a_track_is_checked_against_its_own_audio` (closed-mouth case) |
| F04 `/api/select` accepted speed 9 or NaN; a saved NaN broke `/api/state` | Minor | `voices.check_speed` (finite, 0.5–1.5) in preview, select and render. | `test_speed_must_be_finite_and_in_range`, `test_a_bad_speed_is_refused_before_it_is_saved` |
| F05 out-of-range speed silently ignored in the page; preview cache key missed model version and processing | Minor | The box resets to the speed actually used and says why; the cache key includes model and speaker versions and `voices.PROCESSING_VERSION`. | — |

Also since round 1, at the developer's request: the five missing AivisSpeech models and VOICEVOX Nemo 0.26.0 were installed (`tools/install_voices.py`); all 19 rows are installed. A Nemo 女声3 encouragement rendered at 7.64 s with a passing track (r = 0.76).

Suites: 306 Python, 159 JavaScript.

## Round 2 — R38 fix verification: PASS_FOR_SCOPE (4 new Minor)

Report: [goldfish-fix-verification-R38-round-2.md](goldfish-fix-verification-R38-round-2.md). F01–F03 closed (executed, on a fresh 12-clip AivisSpeech render; all 12 real tracks pass, r 0.68–0.75); F04–F05 fixed; `tools/install_voices.py` fetches only from AivisHub and the official Nemo release, digest checked, writes only under `runtime/`.

| Finding | Severity | Fix | Test |
|---|---|---|---|
| R38-F01 a corrupt manifest dropped the create connection | Minor | `check_stimuli` reports an unreadable manifest as a problem. | `test_a_corrupt_manifest_is_reported_not_a_dropped_connection` |
| R38-F02 files checked against the current manifest, not the session's | Minor | A session's iPad is checked against the manifest frozen into its session; a re-render after creation gets 409 "create a new session". | `test_a_session_gets_only_the_files_it_was_created_with` |
| R38-F03 two fixes unguarded by tests | Minor | The plan-kind test now uses a rendered (`study-draft`) manifest; a page-read recheck test added. | `test_a_typed_plan_is_recorded_as_a_development_plan`, `test_the_researcher_page_read_rechecks_the_files` |
| R38-F04 unlocked recheck; researcher page read the status once | Minor | Recheck under a lock; the researcher page re-reads the stimulus status every 10 s while the create form is shown. | — |

Fixed without re-review. Suites: 309 Python, 159 JavaScript. **`M2-001` is complete** (tooling; the study texts P00, S07–S09 and the allocation are still to come).
