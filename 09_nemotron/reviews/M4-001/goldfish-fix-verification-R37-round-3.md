# Goldfish review — M4-001 / fix-verification / R37 / round 3

## Provenance and scope
- Fresh context: yes. I am a subagent with no development-chat history. I read `reviewers/GOLDFISH.md`, `AGENTS.md`, `packet-round-3.md`, R35's round-2 report and `resolution.md` (round 2).
- Snapshot: all four packet SHA-256s matched at the start and at the end: `avatar_view.js` 661830d1…, `ipad.js` 46446c8a…, `avatar.js` deaee966…, `test_avatar.mjs` 33e1d3d6…. Unchanged.
- Scope: R35-F01 (Major) and whether its fix adds a defect. Brief check of R35-F02/F03. Earlier rounds are not reopened. `voices.py`, `voice_lab.*`, `stimuli/` and `lib/` are out of scope.
- Files inspected: `experiment/avatar_view.js` (all), `experiment/ipad.js` (startAttempt, Enable, loadAvatar, pageFault, boot), `experiment/ipad.html:54-55`, `src/experiment/avatar.js` (`displayRefusal`), `tests/test_avatar.mjs:119-124`, `tools/experiment_server.py:339-340`.
- Executed (repo untouched; scratch `scratchpad/r37/`, data roots `r37/data*`, ports 8805-8809, CDP 9340, headless Edge with swiftshader, fake mic `m013/fake_mic.wav`, Boy's model). The driver is `r37/drive_r37.mjs`, derived from `m4/drive_lost.mjs` and `r35/drive_r35.mjs`:
  - `node --test tests/*.mjs`: 159 pass, 0 fail.
  - Run R (`reload`, session r37a): loss → restore → reload → mid-trial loss → restore → reload → trial.
  - Run D (`stale`, r37e): first `.gltf` request failed through CDP `Fetch.failRequest`, then the retry in Enable; loss, restore and loss on the old canvas, before and during a trial.
  - Run N (`stalenorestore`, r37n): like D, with a single loss on the stale canvas during the trial.
  - Controls: C (`control`, r37c), no failure and no loss; S (`stalectl`, r37s), failed load and retry, no loss.
  - Stopped every Edge, node and server process I launched (the first D attempt was discarded because of a bug in my driver).
- NOT_RUN: iPad/Safari; a real GPU reset; a revert on a copy (the unit test covers the gate directly); a reference trial to its 180 s cap (the driver gave up after 150 s; only the start matters here).

## My understanding
The Tanuki must look the same in every trial. Once the WebGL context of the live canvas has been lost, it must not draw any later trial, because a restored context draws it differently (about 28 % darker, per R35). So a loss refuses every start until the page is reloaded, even after a restore. A loss during an attempt ends that attempt as a FAULT. A reload loads a fresh view with no losses, reclaims the session and requires Enable again. A canvas left behind by a failed load must not affect the page.

## Verification of R35 findings

**R35-F01 — closed (executed, run R).**
- Lost after Ready: `data-avatar=failed`. The start of t1 is refused ("the Tanuki is not being displayed").
- Restored: `data-avatar=loaded`. The status reads "The Tanuki display was reset. Reload this page before the next trial." t1 is refused again ("…display was reset; reload this page"), so a restore alone does not re-enable trials.
- `Page.reload`: the server logs `controller_replaced` (one claim, held by the new page; the claim hand-over takes about 16 s, as designed in R32-F10). There is one `enable_tapped`/`audio_enabled` per page and a single canvas. t1 then starts (a003).
- Lost 4 s into t1: the attempt ends `FAULT`. Its record has `render {context_lost: true, context_losses: 1, gl: null}`. The upload is complete and continuous.
- Then: t2 is refused while lost, and refused again after the restore with the reload reason. After a second reload, t2 starts (a006). The refusal is not stuck after a reload.
- No other path starts a trial: `startAttempt` is the only entry (`ipad.js:382`). The deferred `afterTail` path re-enters it and re-checks `displayRefusal` (`ipad.js:244,250`).
- Note (executed): in this run the terminal kind of the mid-trial loss was `detector_backlog`, not `avatar_context_lost`. The forced loss stalled the page for about 0.5 s, so the watchdog fired before the loss event. The trial is still a FAULT and its record shows the loss, so the invariant holds. Anyone reading terminal kinds should not expect `avatar_context_lost` every time.

**R35-F02 — fixed.** `displayRefusal` is pure and tested (`test_avatar.mjs:119-124`): not loaded, lost, and restored-after-loss. Deleting the `losses > 0` branch would fail the test (reasoning). The page wiring (`ipad.js:244`) is still not covered by any test, but the headless run covers it.

**R35-F03 — the page ignores the stale canvas, but a trial can still fault (executed, runs D/N/S/C).**
- After a failed first load and the retry, the old canvas is detached and is no longer `#tanuki`.
- Losing (D, N) or restoring (D) its context leaves `data-avatar=loaded` and status Ready, and reports no `avatar_context_lost`. A trial started after a stale loss runs: the R35 failure "hides the working Tanuki / Start with an empty box" is gone.
- However, in both D and N the running dialogue trial ended `FAULT detector_backlog` (lag 0.32 s and 0.61 s) right after the stale loss. Its record shows `context_losses: 0`, so nothing ties the fault to the avatar. Controls C and S ran 150 s with no fault. See R37-F01.

## New findings

### M4-001-R37-F01 — Minor — a failed load keeps a live, restorable GL context that can still disturb a later trial
- Location: `experiment/avatar_view.js:67` (`e.preventDefault()` runs before the `disposed` check) and `:76-80` (the failed load calls `renderer.dispose()` but does not release the context).
- Requirement: R35-F03. A failed load should leave nothing behind that can act on the page.
- Evidence:
  - Executed: runs D and N; controls S and C.
  - Reasoning: `dispose()` frees three.js resources, but the canvas's WebGL context stays alive. Because the handler still calls `preventDefault()` for a disposed view, the browser may restore that context (my forced `restoreContext()` on the stale canvas succeeded). The headless stall may be a swiftshader artefact. The cause, though, is a context that should not exist.
- Scenario: the first load fails or times out on the iPad, the retry succeeds, and later the old context is lost or evicted while a trial runs. The trial ends as an unexplained `detector_backlog` FAULT. This is safe, because the trial fails rather than being kept, but it wastes a trial and is misattributed.
- Fix:
  - In the catch, after `disposed = true`, call `renderer.forceContextLoss()`. The guard already ignores the resulting event, and the loss happens at load time, not during a trial.
  - Move `if (disposed) return;` before `e.preventDefault()`, so that a disposed view never asks for a restore.
- Verification: rerun `r37/drive_r37.mjs … stalenorestore`. `getContext()` on the stale canvas should report `isContextLost() === true` right after the retry, and t1 should run without a fault, as in control S.

### M4-001-R37-F02 — Minor — when the context stays lost, the status and the refusal never say "reload"
- Location: `ipad.js:546-552` (`onContextLost` sets no status), `src/experiment/avatar.js:127` (the "not being displayed" reason), `ipad.js:485-490` (Enable sets "Ready" without checking `displayRefusal(view)`).
- Scenario:
  - Executed, run R: after the mid-trial loss, the iPad shows "Recording saved on the server. Waiting for the researcher." The researcher's note says only "the Tanuki is not being displayed". If the browser never restores the context (Safari's behaviour is unmeasured), neither the iPad nor the researcher is ever told that a reload is the remedy.
  - Reasoning: if the loss happens before or during Enable, Enable still ends with "Ready. Waiting for the researcher…" while every start is refused.
- Fix:
  - In `onContextLost`, set the same "Reload this page before the next trial" status.
  - Extend the lost reason to "…; reload this page".
  - At the end of Enable, show `displayRefusal(view)` instead of "Ready" when it is non-null.
- Verification: rerun the run-R steps and check the status and note text after the loss and before any restore.

## Open evidence gaps
- iPad/Safari: is the context ever restored, and does a real loss stall the page as swiftshader does? Unmeasured. This affects M4 readiness on the device, not this synthetic scope.

## Verdict
**PASS_FOR_SCOPE** for the R35-F01 fix.
- No trial can start after any loss of the live canvas's context until the page is reloaded, and a restore does not lift this.
- A reload restores normal operation: one claim, one Enable/microphone stream per page, and no stuck refusal.
- A loss on the live canvas during a trial is a recorded FAULT.
- The page ignores a stale canvas's events.

R37-F01 and R37-F02 are Minor and can be fixed without re-review. This verdict does not cover iPad behaviour, performance or participant use.
