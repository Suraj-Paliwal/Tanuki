# Goldfish review — M4-001 / fix-verification / R35 / round 2

## Provenance and scope
- Fresh context: yes. I am a subagent with no development-chat history. I read `reviewers/GOLDFISH.md`, `AGENTS.md`, `packet-round-2.md`, R34's round-1 report and `resolution.md`.
- Snapshot: all four packet SHA-256s matched at the start and again at the end (`sha256sum`): `avatar_view.js` 1278cb9a…, `ipad.js` f50d457b…, `avatar.js` 076a6860…, `test_avatar.mjs` 78daedac…. Unchanged.
- Scope: verify the fixes for F01 (Major) and briefly check F02–F04. Round 1 is not reopened.
- Files inspected: `experiment/avatar_view.js` (all), `experiment/ipad.js` (startAttempt, avatarRecord, pageFault, Enable, loadAvatar, boot), `experiment/ipad.html` (`#tanuki` opacity rule), `src/experiment/avatar.js` (FrameStats), `tests/test_avatar.mjs`, scratch `m4/drive_lost.mjs`.
- Executed (repo unchanged; scratch in `scratchpad/r35/`, data roots `r35/data`, `r35/data2`, ports 8795/8796, CDP 9351):
  - `node --test tests/*.mjs`: 158 pass, 0 fail.
  - Headless Edge (swiftshader, fake mic `m013/fake_mic.wav`), Boy's model. The driver `r35/drive_r35.mjs` is `m4/drive_lost.mjs` extended with screenshots, a second loss/restore cycle and trial t2. It ran twice: run S1 stopped on a bug in my driver after the t1 fault; run S2 completed.
  - `grep` over `tests/` and `tools/` for the F01 identifiers.
  - All processes I launched are stopped: Edge, plus the two scratch servers, which I stopped explicitly.
- NOT_RUN: iPad/Safari; a revert on a copy of the repo (the grep below already shows no test touches the code); a real hide/show (F03); a stalled `.bin` (F04); the existing model.

## My understanding
The iPad must show the same Tanuki in every trial. If the WebGL context is lost during an attempt, the attempt must end as a recorded FAULT (`avatar_context_lost`). If it is lost between trials, Start must be refused until the Tanuki is displayed again. Render statistics should no longer count frames drawn into a lost context. F02 renames the CPU draw time to `submit_*` and moves the long-frame cut to 2 × the frame target. F03 keeps a single rAF loop across hide/show. F04 bounds the model load to 30 s, retries it once on a fresh canvas and shows an honest status.

## Verification of round-1 findings

**F01 — the failure R34 demonstrated is closed. The restore path brings a new defect (R35-F01).** Executed, run S2:
- Context lost after Ready: `data-avatar=failed`. `start_trial t1` → server note "the iPad refused the start (the Tanuki is not being displayed); not run". `active: null`.
- Restored → `loaded`; t1 starts. Lost 3 s in → `done t1 FAULT by ipad`. `trial.json` `terminal {kind: avatar_context_lost, reason: FAULT}`. Upload complete and continuous. `render.context_lost: true, gl: null`. Frames stop while lost: 10 frames, against R34's 453.
- Still lost: `start t2` is refused. Restore 2 → `loaded`, a single `<canvas>`, and t2 starts (`active a004 started`). After a restore the refusal is not stuck, and the restore creates no second context or canvas.
- Events: one `avatar_context_lost` (between trials), one `avatar_context_restored` and one `start_refused`. A loss during a trial is recorded as a trial fault, not as an event. That is consistent.
- No spurious fault: outside an attempt a loss is only reported (`ipad.js:548-549`), and a terminal attempt is not faulted again.
- Revert detection: **no**. `grep` for `contextlost|context_lost|avatar_context|Tanuki is not being displayed|view.lost` in `tests/` and `tools/` finds nothing. Reverting either part (the fault during an attempt, or the refusal while lost) would leave 158/158 JS and the Python suite green. Only the scratch driver would show it, and it prints values without asserting. See R35-F02.

**F02 — as described.** `FrameStats` (`avatar.js:125-141`) now reports `submit_p95_ms`, `submit_max_ms`, `submit_note`, `long_interval_ms` and `long_intervals`, with `longMs = 2·minGap` = 66.7 ms (`avatar_view.js:93`). The test checks that 50 ms is not long and 100 ms is. The stored record shows these fields (executed). Nit: `frames_note` (`ipad.js:370`) still says "…and draw time…"; it should say "submit time".

**F03 — as described (code reading).** `avatar_view.js:96-111`: hiding cancels the pending handle and sets it to null; showing starts a loop only when the handle is null; `loop` always replaces `raf`. One chain survives any number of hide/show cycles.

**F04 — as described (code reading).** The load is raced against a 30 s timeout (`avatar_view.js:68-72`). The status reads "Loading the Tanuki…" before the await (`ipad.js:479`). One retry on a fresh canvas (`:482`), then an error that the existing catch handles (microphone closed), with "tap again to retry, or reload this page". See R35-F03 for the canvas a retry leaves behind.

## New findings

### M4-001-R35-F01 — Major — after a restore the Tanuki renders visibly darker, and trials may start with it
- Location: `experiment/avatar_view.js:55-57` (the PMREM environment is built once at creation), `:66` (the restore handler only clears `lost`); `experiment/ipad.js:551` (restore → `data-avatar=loaded`, Start allowed again).
- Requirement: goal.md §9, the display is consistent across conditions. This is the invariant R34-F01 protects.
- Evidence (executed, run S2): screenshots `r35/out/r35-before-loss.png` and `r35-after-restore1.png`, both at Ready, same layout. The mean RGB of the Tanuki box (crop 380,160–780,560) is (124.9, 111.8, 99.4) before the loss and (90.1, 76.7, 65.3) after the restore. That is about 28 % darker. Fur and hat are visibly duller and more contrasty. After a second loss/restore the values are the same (90.2, 76.7, 65.3), so the change is stable, not transient. t2 then started and ran with this look (`r35-t2-running.png`). Its record will show `context_lost: false` and nothing marks it as "after a restore"; only the session's event log has `avatar_context_restored`.
- Cause (reasoning): three.js re-creates GPU resources on restore, but `scene.environment` is a PMREM render-target texture. Its contents were rendered once and are not regenerated, so image-based lighting is missing after the restore.
- Fix, either:
  - (a) Simplest and safest: treat any context loss as needing a page reload. Keep refusing Start after a restore, and have the iPad status and refusal reason say "reload this page".
  - (b) On `webglcontextrestored`, regenerate the environment (`pmrem.fromScene(new RoomEnvironment(), 0.04)`) before clearing `lost`.

  Either way, add a `context_losses` count to `renderInfo()` so any attempt after a restore can be identified.
- Verification: rerun `drive_r35.mjs`. With (b), the luminance before and after the restore should match within noise. With (a), Start should still be refused after the restore.

### M4-001-R35-F02 — Minor — the F01 behaviour has no regression guard
- Location: `tests/` (no reference to the new code); `resolution.md` says "Page wiring only; no unit test".
- Scenario: deleting `view.lost` from `ipad.js:243`, or the `pageFault` at `:548`, passes every suite (executed grep plus reasoning). R34 proposed a stub-canvas test for this.
- Fix: a small unit test that dispatches `webglcontextlost`/`webglcontextrestored` on a stub canvas and checks the hooks, `lost` and frozen stats. Alternatively, commit the headless driver as a check that asserts "refused while lost", "FAULT mid-trial" and (after R35-F01) the post-restore policy.

### M4-001-R35-F03 — Minor — a failed or timed-out load leaves a live renderer whose loss hooks still act on the current page
- Location: `ipad.js:537-557`, `avatar_view.js:48, 64-66, 69-72`.
- Scenario (reasoning, not executed): after a timeout or load error, the first renderer is never disposed. Its context stays alive, and its listeners still call the page's `onContextLost`. If the browser later evicts that older context (too many contexts), or it is otherwise lost, the page:
  - sets `data-avatar=failed`, which hides the working Tanuki (`#tanuki` opacity 0) while `view.lost` stays false, so Start is allowed with an empty box;
  - or faults a running attempt that was fine.
- A related case: if a loss fires during the load itself, the `.then` sets `loaded` while `view.lost` is true. Start is still correctly refused, but the box shows the lost canvas.
- Fix: in `loadAvatar`'s callbacks, ignore events from a canvas that is no longer `$('tanuki')`. On load failure, `renderer.dispose()`. Do the guard first if you add `forceContextLoss()`, since that dispatches the event.
- Verification: a stub test, or headless with a forced timeout, then `loseContext()` on the detached canvas; the live view must stay `loaded`.

## Open evidence gaps
- iPad/Safari context-loss and restore behaviour is unmeasured. It is the platform that matters, and whether Safari restores at all decides between options (a) and (b) above.
- I did not run a real hide/show (F03) or a stalled model download (F04).

## Verdict
**NOT_READY** (NEEDS_FIXES) for M4-001's F01 fix scope. The failure R34 demonstrated is closed:
- Start is refused while lost;
- a loss mid-trial is a recorded FAULT;
- the refusal is not stuck, and the restore adds no second context.

But the restore path the fix added lets trials start with a measurably different-looking Tanuki, and nothing in the trial record marks them (R35-F01, Major). Option (a) is a one-line change in policy. R35-F02 and R35-F03 are Minors and can be fixed without re-review. This review does not cover iPad behaviour, performance or participant use.
