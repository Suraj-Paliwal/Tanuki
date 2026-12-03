# Goldfish review R32 — M3-001 round 1

## Identity

- **Reviewer:** R32 (fresh context, Goldfish). Inspection only; no project file edited except this report.
- **Checkpoint:** M3-001 round 1, packet `reviews/M3-001/packet.md`. Base commit `bd350d1` with uncommitted working tree.
- **Date:** 2026-12-02.
- **Snapshot check:** `src/experiment/{capture,pause,runner,trial,upload}.js`, `session_store.py` and `tools/make_dev_stimuli.py` match the packet digests. **`experiment/ipad.js`, `ipad.html`, `researcher.js` and `researcher.html` do not match the packet digests and changed while this review ran** (mtimes 20:38–20:39 JST; for example `researcher.js` no longer disables Start for a finished trial). I reviewed the files as they were at about 20:40. None of the findings below depend on the edits I could see; the line numbers are from that state.
- **Tests run:** `python -m unittest discover -s tests -p "test_*.py"`: 286 OK. `node --test tests/*.mjs`: 141 pass. `python tools/make_pause_parity.py --check`: matches.
- **Scratch:** `C:\Users\suraj\AppData\Local\Temp\claude\d1191bff7cba20a3\141fdcbc-cb95-4015-9edb-c7737d17e303\scratchpad\r32\` (`demo.mjs` runs on a copy of `src/`; `demo_server.py` imports the project's `Relay`/`SessionStore` read-only and uses a scratch data root). No microphone or browser was opened.

## Verdict

**NOT_READY.** The decision core (`pause.js`, `trial.js`) is sound. The wiring around it has several fault paths that fail silently or leave the session stuck: the server can wedge on a refused start, playback and storage failures are not faults, a stalled capture is never detected, and detector lag is not covered by the lateness budget. Each one is demonstrated below.

## Findings

### R32-F01 — Major — a start the iPad refuses leaves the server's attempt active forever

`tools/experiment_server.py:169-171` sets `rt["active"]` as soon as the researcher sends `start_trial`. The iPad can refuse that start (`experiment/ipad.js:214-215`: "audio not enabled", "attempt in progress"), and `Relay.report` (`:241-268`) does nothing with `start_refused`. A Stop for the phantom attempt is ignored by the iPad, because no attempt matches, and `stop_ignored` does not clear the server's attempt either. The only exits are `trial_terminal` or `finalize` for that attempt, and the iPad never sends either. So the session can never start another trial until the server restarts, and a restart loses every session's relay state and iPad capability (a known open item).

Both triggers are ordinary operation. The researcher page enables Start as soon as the iPad has claimed the session, which happens before the Enable tap. Start is also enabled as soon as `trial_terminal` arrives, while the iPad is still in `finalize()` (0.5 s tail plus the upload loop, with `a.done` still false).

Shown (`demo_server.py`):
```
C active after start_refused: {'trial_id': 't1', 'attempt_id': 'a001', 'started': False}
C start_trial t1: 409 a trial is already active
C start_trial t2: 409 a trial is already active
C active after Stop + stop_ignored: {'trial_id': 't1', 'attempt_id': 'a001', 'started': False}
```
Fix: treat `start_refused` for the active attempt's action as closing it (`done` is not set, so the trial can be started again, and a note is recorded). The researcher page should also enable Start only when the iPad reports itself ready: audio enabled and no attempt finalising.

### R32-F02 — Major — playback failure is not a fault; the trial hangs, or the prompt is lost silently

`src/experiment/runner.js:95-115` runs `ctl.handle()`, which changes state, and then calls `audio.play()`. If `play` throws, the exception escapes `start()`/`tick()`, and nothing turns it into a fault. In `ipad.js:178`, `play` throws "no clip for …" when a buffer is missing. That is reachable. `loadClips` failing (for example a hash mismatch at `ipad.js:406`) leaves `ctx` and `detector` set, so `startAttempt`'s `!ctx || !detector` check passes. A `story_id` that is not in the manifest, with no `'*'` entry, also reaches it.
- On a story: the controller stays in `STORY` forever. No clip end is scheduled, the cap is never set (it starts at instruction end), there is no fault, the microphone keeps recording and the heartbeat keeps the server satisfied.
- On the prompt: the allowance is used and `prompt` is recorded as committed, but nothing plays and there is no fault. goal.md section 6 says "a post-commit output failure becomes a fault".

Shown (`demo.mjs`):
```
E start threw: no clip for story
E after 200 s of ticks: state STORY terminal null faults 0
E2 ticks that threw 1 state RECALL prompt {"committed_at":5.5013...,"ended_at":null,"index":0} faults 0 terminal null
```
Fix: in `execute`, catch a failure of `play`/`stopAll` and apply `fault('playback_failed')` through the queue. Do not start an attempt unless every clip it needs is decoded: replace the `detector` check with an explicit "ready" flag that is set only after `loadClips` succeeds.

### R32-F03 — Major — a stalled capture or audio clock is never detected

Ticks come only from capture quanta (`ipad.js:239-256`). If quanta stop arriving without an `AudioContext` state change (the worklet is no longer pulled, or the clock freezes), nothing produces a fault. The recall cap never fires because it is checked only on ticks. The heartbeat runs on `setInterval`, so the server and the researcher see a healthy running trial. `runner.js:13-14` acknowledges that "a dead capture produces no ticks", but no watchdog exists. goal.md section 6 lists clock failure, and section 7 asks for "a check that the audio clock is still advancing".

Shown (`demo.mjs`, runner with no ticks):
```
H 400 s later with no quanta: state AWAITING_SPEECH terminal null
```
Whether Safari actually stalls without `statechange` is **unverified**. The missing detection is demonstrated.

Fix: a page-side watchdog (for example in the heartbeat interval). If no quantum has arrived for more than about 250 ms, or `ctx.currentTime` has not advanced across two intervals, raise `fault('capture_stalled'` or `'audio_clock_stalled')`.

### R32-F04 — Major — detector decision lag is outside the lateness budget, so a stale deadline still fires the prompt

`trial.js:219` gives the timer `ev.confirmed_time` (the end of the confirming frame). The time the page actually learned of the offset, `decided_at`, is used only to date the event. In the Python reference the callback that confirmed the offset was the one that decided, so the two times were the same. In the JavaScript port inference is asynchronous, so `decided_at` can be much later. `PauseTimer.tooLate()` (`pause.js:249-265`) therefore never sees that delay. A backlog in ONNX inference, or a slow frame, produces a prompt late by any amount, with no `deadline_already_past` refusal or flag. This contradicts D4's budget rule and the claim in `capture.js:87-90` that decision lag is "what the lateness budget has to absorb". The delay appears only as `commit_delay_s` in `plays`.

Shown (`demo.mjs`: threshold 0.5 s, offset at 5.0 s confirmed at 5.16 s, decided at 5.90 s):
```
A ... cands [{"d":5.5,"lat":0,"c":5.9013,"why":null}] flags []
A commit_delay_s 0.401
```
Fix: pass `decided_at` to the timer as the discovery time, i.e. `knownAt = max(deadline, confirmed_time, decided_at)`, so a late discovery is refused and flagged. Also make an inference backlog (for example lag above some bound, or a growing `chain`) a detector fault.

### R32-F05 — Major — any page holding the iPad capability can finalise the active attempt, which removes the researcher's Stop and completion controls

`experiment_server.py:280-298` (`/api/ipad/finalize`, `:484-485`) checks only the capability, not the claim. It is deliberately unbound so that replaced pages can upload, but it also closes `rt["active"]`. A page that does not control the session, such as a duplicated tab or a stale page, can therefore finalise the running attempt mid-trial. After that, the server refuses the researcher's Stop and completion mark ("no active trial") while the real iPad keeps running the trial unsupervised. The real iPad's next chunk is then refused permanently (`attempt already finalised`), which also wedges its upload queue (R32-F08). goal.md section 9 says other pages "cannot advance the session" and every action is authorised "against current session ownership".

Shown (`demo_server.py`; page `pA` holds the claim, `finalize` is called without any instance):
```
D after finalise by non-claimant: active None done {'t1': {..., 'reason': 'COMPLETION_CANDIDATE', 'by': 'ipad_finalize'}}
D researcher stop: 409 no active trial
D researcher completion_mark: 409 no active trial
D real iPad's next chunk: 409 attempt already finalised
```
Fix: let a page without the claim finalise only an attempt that is no longer active (one already closed by `trial_terminal`, `controller_replaced` or a takeover). A finalise of the active attempt should require the current claim. Ideally a finalise should also be refused until the iPad has reported a terminal state for that attempt.

### R32-F06 — Major — a page-storage write failure is not a fault; the chunk is lost and the trial continues

`ipad.js:259-265` calls `queue.add(...)` without awaiting it or handling its rejection. If the IndexedDB `put` fails (quota, eviction, a private-mode limit), `add` rejects (`upload.js:48-51`). The result is an unhandled promise rejection: the chunk is in neither page storage nor the upload, no fault is raised, and the trial continues while its recording is broken. goal.md section 6 covers disk and storage failure ("do not continue a trial while recording is broken").

Shown (`demo.mjs`, a store whose `put` rejects):
```
F1 add rejects: QuotaExceededError (ipad.js storeChunk does not await/catch it)
```
The browser-level behaviour on Safari is **unverified**. The missing handler is visible in the code.

Fix: `queue.add(...).catch((e) => pageFault('storage_write_failed', …))`. A failure after the attempt has ended should also be surfaced to the researcher.

### R32-F07 — Minor (Major in combination with F01) — finalising an attempt with no chunks crashes the request

`session_store.py:259-279`: if no chunk has arrived, the attempt directory was never created, and `_write_atomic(d / "trial.json")` raises `FileNotFoundError`. That is not a `StoreError`, so `do_POST` does not catch it and the connection drops with no response. On the iPad, `finalize()` (`ipad.js:293`) then rejects unhandled and `a.done` is never set, so every later start is refused as "attempt in progress". Through F01 that wedges the server too. A plausible trigger is a muted or empty input: the first quantum has `samples: null`, which gives a `capture_no_input` fault and zero chunks.

Shown (`demo_server.py`):
```
D0 finalise with zero chunks raised FileNotFoundError (not a StoreError: the handler does not catch it)
```
Fix: `d.mkdir(parents=True, exist_ok=True)` before writing `trial.json`, and record the zero-chunk attempt as a problem. In `ipad.js`, wrap the finalise call in a retry and mark the attempt done-with-error, so one failed finalise cannot block the iPad.

### R32-F08 — Minor — one permanently refused chunk blocks every later chunk, and unverified attempts block new sessions with no way out

`upload.js:68-96` always retries the oldest unacknowledged chunk. A chunk the server will never accept (a 409 after finalise, via F05; or a 4xx from a bad id) is retried forever, and every later chunk of every attempt queues behind it. The `finalize()` loop in `ipad.js` then waits forever. Separately, chunks that are acknowledged but whose attempt came back `upload_complete: false` (for example a sequence number lost to eviction) are never released. `boot()` then refuses every later session, and `recoverHeld` re-finalises, gets the cached result and still cannot release. Shown (`demo.mjs`):
```
F2 sends attempted ["a1/5","a1/5",...x8] pending a1/5,a2/0,a2/1
```
Fix: treat a 4xx answer (other than 408/429) as a permanent refusal. Record the chunk as refused, move on to the next one, and surface the refusal. Give the researcher a recorded, explicit way to clear an attempt the server has checked and judged incomplete.

### R32-F09 — Minor — a speech onset the page already knows can lose to a commit dated earlier

`runner.js:65-76` holds a speech event until a tick at or after `decided_at`. But ticks are dated by capture time (`q.end`), which lags `ctx.currentTime` on the main thread. An onset can be known and queued while the next ticks still carry earlier times. If one of those ticks reaches the deadline, it commits, and the prompt is scheduled about 10 ms after the onset was known. goal.md section 6 asks to cancel the prompt when resumed speech is detected before the commit boundary. The window is about one decision lag (the headless run measured median 3.3 ms and max 30 ms on a PC), so this is narrow. It is recorded as `speech_overlaps_prompt`.

Shown (`demo.mjs`: onset with `event_time` 5.40 queued during the tick loop with `decided_at` 5.502, deadline 5.5):
```
B prompt {"committed_at":5.5013...} flags ["speech_overlaps_prompt"]
B prompt scheduled_start 5.5143
```
Fix: before running a commit, also apply any queued onset whose `decided_at` is at or before `audio.now()`. Alternatively, have the guard read a "speech onset pending in queue" flag, dated at the actual execution time.

### R32-F10 — Minor — a stale long-poll keeps a dead page's claim fresh, delaying a reload's takeover

`Relay.poll` (`experiment_server.py:227-233`) refreshes `last_seen` when a long-poll returns, even if the page that sent it has gone, because the server does not notice the closed socket. After a reload during a trial, the old page's pending poll keeps the claim "fresh" for up to `POLL_S` (15 s) plus `CLAIM_STALE_S`. The reloaded page gets "another page controls this session", gives up at `boot()` without retrying, and the researcher sees "iPad connected, running". Shown with a fake clock (`demo_server.py`):
```
G reloaded page, 11 s after the old page died: 409 another page controls this session
```
Fix: refresh `last_seen` only when a request arrives, not when a long-poll wakes, and have `boot()` retry the claim for a bounded time.

### R32-F11 — Minor — retrying a failed Enable leaves the first microphone stream and worklet running

`ipad.js:380-418`: after a failure past `getUserMedia` (worklet load, detector, or clips), the catch block re-enables the button but does not stop `stream`, close `ctx` or disconnect the worklet. A second tap opens a second context and microphone stream. The first worklet's port still posts to `onQuantum`, so two frame bases feed one timeline (rewind and gap faults). The indicator stays on, which is truthful, but the microphone has been opened twice. This was found by **reading the code; I did not run it in a browser**. Fix: in the catch block, stop the tracks, close the context, and clear `#mic.on`.

### R32-F12 — Minor — time-basis labelling: input latency and estimate-derived fields

Capture times are the worklet's `currentFrame`. They lag the acoustic event by the input latency, which is not recorded. `plays[].deadline_to_audible_estimate_s` therefore subtracts a capture-basis deadline from an output-basis estimate, which understates the true speech-offset-to-audible time by the input latency. `recall_zero`, `cap_at` and `prompt.ended_at` come from `audible_end_estimate` but carry no estimate label. This was found by **reading the code; I did not measure the latency size**. Fix: record the track's reported `latency`, if any, together with this basis caveat, and label `recall_zero`/`prompt.ended_at` as estimates with their method (goal.md section 7).

## Checked and found sound

- `trial.js`: same-time precedence (stop, fault, completion, cap, onset, commit), with the tick split around the onset. The guard re-checks terminal, state, reference trial, completion, allowance and speaking at commitment. Commit happens only when `t >= deadline` (D1). There is one allowance, and cancellation before commit rearms without using it. A terminal event cancels a live candidate. The fault list survives a later Stop. Adjudication is allowed only in REVIEW. No speech before the cap gives TIMEOUT with `no_speech`.
- `runner.js`: Stop, fault and completion flush the queue and apply at once. `stop_output` clears pending clip ends and stops every source (`stopAll`). A prompt is scheduled at `max(decision, now) + lead`, never before the deadline.
- `pause.js`: matches the `timing.py` fixture (`make_pause_parity.py --check`). The band frame moves the origin. The threshold is added once (D4).
- The FIR mapping is right: output k is computed from x[3k-62..3k] and is centred on 3k−31. `frameTime(i) = (startFrame + 1536 i − 31)/48000`, with the frame-start index aligned by the `Framer`.
- `Chunker` and `check_continuity`: a capture gap, a rewind or a no-input quantum closes the current chunk. Gaps and overlaps are kept as separate segments and files, never merged or filled. A duplicate sequence number is accepted only with identical bytes. Files are finalised atomically. Chunks are released on the iPad only after `upload_complete`, and the server keeps its chunk files.
- Access: start, completion and the operator state are available only with the operator bearer token. The capability is bound to one session, and capability digests are compared in constant time. Host is checked on every method and Origin on POST/PUT. Chunk, event, poll and heartbeat require the current claim. A second tab cannot claim a fresh session, and `recoverHeld` runs only after a successful claim. The exception is finalise (R32-F05).
- Leftover audio from another session blocks `boot()`. Capture outside an attempt is discarded.
- Microphone rule: `getUserMedia` runs only in the `#enable` click handler, whose button and note say that it turns on the microphone. `#mic` ("マイク オン · Microphone on") is shown right after the stream opens.
- `validation/experiment_headless.md` stays within its evidence: it is labelled a PC simulation, audible times are labelled estimates, and its limits are listed. The `DEVELOPMENT_STATUS.md` M3 row is consistent with it.
