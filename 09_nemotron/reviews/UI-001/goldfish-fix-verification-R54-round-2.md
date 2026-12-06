# Goldfish review — UI-001 / fix-verification / R54 / round 2

## Provenance and scope
- Fresh context: yes. I am a fresh subagent with no development-chat history. I read `reviewers/GOLDFISH.md`, `AGENTS.md`, `reviews/UI-001/packet-round-2.md`, the round-1 review (R53) and `resolution.md`, then the code.
- Snapshot: all seven SHA-256 digests in `resolution.md` matched at the start and again at the end, so the snapshot is **unchanged**. The files are `experiment/ipad.js 07027324…`, `experiment/researcher.js 430cbb8e…`, `tools/experiment_server.py a94bdbc4…`, `ratings.py 043c455b…`, `scoring.py 7332a35c…`, `tools/export_results.py 19588e02…` and `tests/test_ratings.py 8a6b148e…`. Files outside the list were also unchanged: `SETUP.md 547dfafb…` and `experiment/researcher.html 83fefede…` are the same as in round 1, and `experiment/ipad.html` is `0e27ac52…`. The tree is uncommitted on `main` (base `46b8553`).
- Stage/lens: fix-verification of R53-F01 and F02 (Major), with a brief check of F03–F07. The question: are the ratings refresh and the break's microphone closure correct and honest, and did a fix add a defect?
- Files inspected:
  - the seven snapshot files;
  - `experiment/ipad.html` (the `#mic`, `#enable` and `data-stage` CSS);
  - `src/experiment/runner.js` (`apply`, `finalized`, `onAction`) and `src/experiment/trial.js` (`onFinalized`, the terminal record shape);
  - `SETUP.md` L85 and `experiment/researcher.html` L129–139.
- Executed:
  - `python -m pytest -q -p no:cacheprovider tests/test_ratings.py`: **11 passed**. The fixture binds an ephemeral port on 127.0.0.1, as in round 1. The run refreshed the git-ignored `tests/__pycache__/test_ratings.cpython-313-pytest-8.4.2.pyc`. I did not run the full 407/175 suites (NOT_RUN).
  - Headless researcher page with a simulated iPad. Scratch folder: `C:\Users\suraj\AppData\Local\Temp\claude\d1191bff7cba20a3\141fdcbc-cb95-4015-9edb-c7737d17e303\scratchpad\r54`, containing `srv.py` (R53's harness with ports changed and control steps added), `drive.mjs` and `claimrace.py`. The setup:
    - experiment server on 127.0.0.1:8875 with dev stimuli and the temporary data root `r54\run1`;
    - control port 8876;
    - Edge `--headless=new --mute-audio` on CDP 9354, with no media flags and no microphone.

    I stopped every process I started: the server (PID 56756) and its shell. Edge was killed by the driver. Nothing was listening on 8875, 8876 or 9354 afterwards. `C:\Users\suraj\tanuki-data` was not touched.
  - NOT_RUN: the iPad page itself, which needs AudioContext and a microphone, and fake media is not allowed. Everything about `startBreak`, `closeAudio`, `endBreak`, the reload boot path and the enable handler below comes from reading the code.

## My understanding
A break may start only between trials. On the iPad it must first let the last attempt finish: the tail is recorded, the chunks are acknowledged and the record is finalised. Then it closes the microphone track, the capture worklet and the AudioContext without raising a fault. Only after that does it show the rest screen and report `break_shown` with `capture_closed: true`. The researcher page says "microphone is off" only after that confirmation. The server marks the iPad not ready at `break_start` and ignores `audio_enabled` during a break, so no trial can start until someone taps the labelled "Turn on microphone and sound" button again after `break_end`. A page reloaded during a break learns about the break from the server and shows the rest screen. Separately, the researcher's rating form must appear as soon as the attempt's `trial.json` exists, with no reload.

## Verification of the round-1 findings

**R53-F01 (Major): fixed.** `researcher.js` L125 now builds `doneKey` from both `state.done` attempt IDs and `Object.keys(state.uploads)`. The server sets `uploads[...]` in `Relay.finalize` (`experiment_server.py` L413) only after `finalize_attempt` has written `trial.json` (L401), and it bumps the version at the same time. So the first state update after finalize triggers a fetch, and the record already exists when it does. I reran R53's scenario in the realistic order: Start d1, Stop with reason `rest`, `trial_terminal`, then finalize 0.8 s later.
- After terminal, before finalize: `[card hidden]`.
- After finalize: `d1 (a001) radios=12`, appearing **68 ms** after the finalize request, with no reload.

Drafts are kept in `ratingDrafts` across re-renders. A revert of L125 would not be caught by the automated suite, only by a headless check like this one (see the evidence gaps).

**R53-F02 (Major): fixed in the main path, with two Minor races left (see R54-F01 and R54-F02).** I checked against the packet's list:
- *Microphone left open during a break.* `startBreak` (L412–424) waits for `attempt.done`, then `closeAudio` stops every track, disconnects and closes the worklet port, closes the AudioContext and clears `#mic.on` (L400–410). If `break_start` arrives while the enable handler is still opening the microphone, `closeAudio` sets `ctx` to null. The handler then throws at its next use of `ctx` (L531 `ctx.onstatechange`, L533, or `loadClips`), and its `catch` stops the stream. The microphone is open for at most a few milliseconds in that case. One exception is covered in F01: if the handler is waiting at `await avatarLoading` (L549), it sets `ready = true` with no context. The microphone is still off there. The real remaining path to an open microphone during a server-side break is the reload race in R54-F02. While the last attempt is still uploading, the microphone stays open for as long as the upload takes (the `finalize` pump loop has no limit). During that time the iPad shows "Starting the break…", the researcher page shows "waiting for the iPad to close its microphone…" and the microphone indicator stays on. That is honest.
- *Break shown before capture closed.* `onBreak = true` is set before the wait, but the rest text is drawn only through `showPhase()`. During the wait its only callers are runner `onAction` and the enable handler. `runner.finalized` → `onFinalized` emits no action (`trial.js` L322–325), and the enable handler returns at once when `onBreak` is set (L516). So the rest text first appears at L421, after `closeAudio`. On the researcher page, "microphone is off" depends on `break_confirmed`. The server sets that only for a matching `break_shown` that carries `capture_closed: true` (L370–372). Headless: before confirmation the page says "Starting the break: waiting for the iPad to close its microphone…"; after it, "On a break: the iPad shows the rest screen and its microphone is off."
- *Deliberate close taken for a fault.* `closeAudio` clears `track.onended`, `track.onmute` and `ctx.onstatechange` before stopping anything (L403–404). `pageFault` and `connectionFault` act only on a non-terminal attempt, and a break can begin only after the attempt is terminal. No path found.
- *Trial startable before the labelled re-enable.* On the server, `break_start` sets `ipad_ready = False` (L265), and `audio_enabled` counts only when `on_break is None` (L373). On the iPad, `closeAudio` sets `ready = false`, and `startAttempt` refuses both "audio not enabled" and "on a break". Headless: after `break_end` the Start buttons stay disabled and the page says "On the iPad, tap 'Turn on microphone and sound'…". They are enabled only after `audio_enabled`. Two exceptions come from stale continuations; both are in F01.
- *Finalize broken by closing the context.* `finalize` uses `ctx.sampleRate` at L318 and L362, and `ctx.currentTime` at L322 (non-terminal only). All of these come before `a.done = true` (L368), and `startBreak` waits for `done`. Not broken.
- *Would a revert be caught?* On the server, yes: `test_the_break_is_confirmed_only_when_the_ipad_closed_capture` and the updated `test_a_break_is_between_trials_and_blocks_a_start` cover readiness at the break, the ignored late enable, the `capture_closed` requirement, the reset of confirmation on a new claim, and `on_break` and `break_action` in `/api/ipad/session`. On the iPad, no: no test under `tests/` or `src/` mentions `startBreak`, `closeAudio` or `onBreak`. Reverting `await closeAudio()`, the wait loop, the handler detachment or the `if (onBreak) return` guard would leave every suite green. The resolution says so; it is listed under the evidence gaps.

**F03–F07 (Minor), brief check**
- **F03: fixed, with one race left (R54-F02).** `break_confirmed` exists, and a new claim resets it. The researcher wording depends on it (seen headless). The reload boot path (L673–679) shows the rest screen and confirms the break, which is true for a new page because it has no capture open.
- **F04: fixed.** Headless: after a Stop with `rest`, the action sent carried `"reason":"rest"` and the select read `researcher` afterwards. The default reason is tested.
- **F05: fixed.** `encouragement_played` returns `None` when `plays` is not a list, and treats a prompt whose audible start comes after `terminal.t` as not played (the same audio clock). The form offers 1–5, skipped and n/a for the unknown case. Tested.
- **F06: fixed.** `terminal_detail` takes `stop_reason` or the fault `kind`, which matches `trial.js` L299/L306. An unreadable `rating.json` adds a problem (`scoring.py` L523–525).
- **F07: partly fixed.** The server tests were added. The researcher-page fixes and the whole iPad break flow have no automated test (see the gaps).

## Findings

### UI-001-R54-F01 — Minor — a break that ends before the iPad has closed capture leaves the iPad unable to re-enable (introduced by the F02 fix)
- Location: `experiment/ipad.js` L412–431 (`startBreak` continues after `await` without checking that its break is still current) and `tools/experiment_server.py` L229–237 (`break_end` accepted before `break_shown` confirms).
- Requirement: `ui/ux.md` §7 says resuming needs a labelled action, and that action must be possible. The resolution says "End break shows the labelled 'Turn on microphone and sound' button again". The researcher page must not instruct an action the iPad cannot perform.
- Evidence:
  - Headless (`r54\drive.mjs`, "race" section): after `break_start`, the researcher page shows "Starting the break: waiting…" with **"End break" enabled**. The server accepted `break_end` before any confirmation (200). The iPad's late `break_shown` for the earlier action was then accepted with `unmatched: false`. Final server state: `on_break false`, `ipad_ready false`, notes empty. Researcher page: "On the iPad, tap 'Turn on microphone and sound' before the next trial", with every Start disabled.
  - Code trace on the iPad: `startBreak` is waiting at L417 for `attempt.done`. `endBreak` runs: `onBreak = false`, `#enable` enabled, `break_ended`. When the wait ends, the stale `startBreak` runs `closeAudio`, then **`$('enable').disabled = true`** (L420), sets the status to "Break. The microphone is off." and reports `break_shown`. Now `onBreak` is false and the button is disabled. Nothing on the page enables it again, so it stays stuck until a reload. A reload takes up to about 16 s to claim and loses nothing, but the researcher page gives no hint that a reload is needed.
- Failure scenario: after trial d1 the researcher presses Start break. The upload takes a few seconds (or longer on a slow network), and the page shows "waiting for the iPad to close its microphone…" next to an active **End break** button. The participant says they are fine to go on, so the researcher presses End break. The page tells them to tap "Turn on microphone and sound" on the iPad, but the button there is greyed out and the iPad says "Break. The microphone is off." The session stalls until someone thinks of reloading the iPad.
- Variant (same cause): someone taps the re-enabled button before the stale wait ends, the server marks the iPad ready, and the next trial starts. The stale loop checks the global `attempt` (L417), so it now waits for the **new** attempt. When that attempt finalises, the loop closes the microphone and disables the button. The server still says `ipad_ready: true` and the researcher page says "iPad ready", so the next Start is refused with "audio not enabled". This fails safe (the microphone is off, not on), but again needs a reload.
- Related, unlikely: if the enable handler is waiting at `await avatarLoading` (L549, the Tanuki still loading) when `closeAudio` runs, it then sets `ready = true` with `ctx` null, `data-stage="ready"` (which hides the setup card and its button) and "Ready…". If its `audio_enabled` reaches the server after `break_end`, the server marks the iPad ready. The next Start throws at `detector.reset()` (null) inside `applyAction`, with no `start_refused`, so the server's `active` stays set until a reload. The reload's claim then records that trial as a `controller_replaced` FAULT.
- Fix: give each capture open/close an epoch (a counter that `closeAudio` and `startBreak` increase). In `startBreak`, after the wait, return without closing or reporting unless `onBreak` is still set and `act.id` is still the newest break action. If the break ended, leave the enable button as `endBreak` left it. In the enable handler, abort after each `await` if the epoch changed. In the stale-loop variant, wait on the attempt that existed when the break started, not on the global. On the server, confirm only when `event.action_id == on_break["since_action"]` (today any `break_start` id matches; `claimrace.py` confirmed break #2 with a `break_shown` for action 1). Optionally disable End break until the break is confirmed, or label it "Cancel break".
- Verification: a stubbed-capture page test, or the iPad run. `break_start` during an upload delay, then `break_end` before `done`: `#enable` must be enabled and no `break_shown` sent. Also a server test that a `break_shown` for an older `break_start` does not confirm the current break.
- Scope blocked: none. The microphone ends up closed in every variant; the cost is a stalled session.

### UI-001-R54-F02 — Minor — a page reloaded near the start or end of a break can miss it (the F03 fix reads `on_break` outside the claim)
- Location: `experiment/ipad.js` L646 (`GET /api/ipad/session` reads `on_break`), L661–671 (the claim retries for up to about 30 s), L664 (`lastAction = c.after`); `tools/experiment_server.py` L318 (the claim returns only `after`).
- Requirement: R53-F03 asked that a page reloaded during a break show it and that `on_break` come back in the claim response. `ui/ux.md` §2/§7 says capture is off during a break.
- Evidence: `r54\claimrace.py`:
  - the new page runs `GET /api/ipad/session`, which returns `on_break False`;
  - the researcher sends `break_start` (id 1);
  - the claim returns `after: 1`, so action 1 is never delivered;
  - the server shows `on_break True, confirmed False`.

  The window is real: after a reload, the old page's poll holds the claim for up to about 16 s (`claim`, L301–304; the iPad retries every 2 s). During that time `rt["claim"]` is still set, so the researcher's Start break is accepted.
- Failure scenario: the iPad is reloaded after a WebGL loss (the R53-F03 case). While it is still showing "Another page still holds this session…", the participant asks for a rest and the researcher presses Start break. The new page never learns about the break. It shows the setup button, and the button works because `onBreak` is false. Tapping it opens the microphone ("Microphone on", "Ready") during what the server and the protocol treat as a break. The server ignores that `audio_enabled`, and the researcher page waits for confirmation forever. After End break, the setup card is hidden (`data-stage=ready`) and the server is not ready, so the session needs another reload. The reverse also happens: `on_break` is true at the GET, and End break is pressed before the claim. The page then shows the rest screen with the button disabled while the server is not on a break.
- Fix: return `on_break` and `break_action` from `claim` under the same lock that computes `after`, and use those values on the iPad instead of the earlier GET. Alternatively, have the claim return `after = since_action - 1` while a break is pending, so the poll replays the break action.
- Verification: a server test that sends a claim after a `break_start` and checks that the response carries `on_break: true` and `break_action`. On the iPad or with a stubbed page: Start break during the claim retry still shows the rest screen.

### UI-001-R54-F03 — Minor — the operator guide does not describe the new break procedure
- Location: `SETUP.md` L85 (unchanged since round 1); `experiment/researcher.html` L139.
- Requirement: `AGENTS.md` says to update the relevant records when behaviour changes. A researcher who follows SETUP must know the steps.
- Evidence: SETUP says only "During a break the iPad shows a rest screen, nothing records, and no trial can start." It does not say three things:
  - the rest screen appears only after the last recording is uploaded;
  - after **End break**, someone must tap "Turn on microphone and sound" on the iPad again (it reloads the detector and clips);
  - Start stays disabled until then.

  The live page text does say this after the fact.
- Fix: add one sentence to SETUP.md L85, and optionally to the researcher.html note.
- Verification: read through.

## Open research decisions / evidence gaps
- **iPad run still required (not done by me; no headless path without a microphone).** It should check:
  1. after Start break, the orange iOS microphone indicator and the "Microphone on" pill go off **before** 休憩中です appears, including with `navigator.audioSession.type = 'play-and-record'` still set;
  2. no `microphone_ended` or `audio_context_closed` fault or log entry comes from the deliberate close;
  3. End break, then the labelled tap, reopens capture at 48 kHz, reloads the detector and clips, and the next trial records and finalises normally;
  4. a reload during a break shows the rest screen and confirms it;
  5. the R54-F01 sequence (End break while waiting) and the R54-F02 sequence (Start break during a reload's claim wait);
  6. several breaks in one session. Each re-enable creates a new ONNX Runtime session without calling `release()` on the old one. The WASM memory growth is probably small, but it is unmeasured on an iPad.
- **Test coverage:** the iPad break logic and the researcher-page refresh and select reset have no automated test. Reverting them would pass every suite. A stubbed-audio page test or an extracted, testable break module would catch R54-F01 and F02.
- Rating wording is still a research-owned placeholder (gates participant use, goal.md §14). Whether a long upload may keep the microphone open while the page says "Starting the break…" is honest as implemented; whether that is acceptable is a procedure question.

## Verdict
**PASS_FOR_SCOPE**

R53-F01 is fixed and confirmed headless in the realistic terminal-then-finalize order. R53-F02 is fixed in its main path, by code reading:
- capture is closed after the attempt is finalised and before the rest screen and the confirmation;
- a deliberate close is not a fault;
- the server requires the labelled re-enable;
- `ctx` is not used after the close.

F03–F07 are addressed. The three new findings are Minor. Two are races (End break before confirmation; a reload near a break transition) that end in a stalled session needing a reload. R54-F02 also allows an open microphone during a server-side break, but the researcher page never claims the microphone is off in that case. These should be fixed under the lighter cadence without another full review.

This verdict covers only the snapshot above. It does not cover the iPad page on a device, which must still be run as listed. It is not participant-use approval.
