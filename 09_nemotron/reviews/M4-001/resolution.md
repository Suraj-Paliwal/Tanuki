# M4-001 resolution

## Round 1 — R34 review: NOT_READY (1 Major, 3 Minor)

Report: [goldfish-review-R34-round-1.md](goldfish-review-R34-round-1.md). All four findings are accepted and fixed. A Major was found, so a fix-verification round follows (lighter cadence).

| Finding | Severity | Fix | Evidence |
|---|---|---|---|
| F01 WebGL context loss unnoticed: a trial ran with an empty Tanuki box | Major | `avatar_view.js` listens for `webglcontextlost`/`webglcontextrestored` (prevents default, so the context can come back) and exposes `view.lost`. `ipad.js`: a loss during an attempt is `fault('avatar_context_lost')`; outside one it is reported; Start is refused while the Tanuki is not displayed (`start_refused`, "the Tanuki is not being displayed"). `renderInfo().context_lost` is recorded. | Headless (scratchpad `m4/drive_lost.mjs`, Boy's model): context lost after Ready → Start refused, server note "the iPad refused the start (the Tanuki is not being displayed); not run", no active trial; restored → `data-avatar=loaded`; lost 3 s into `t1` → `terminal FAULT`, `fault avatar_context_lost`, upload complete and continuous. Page wiring only; no unit test. |
| F02 `draw_*` excludes GPU time; the 50 ms cut sits on a 60 Hz step | Minor | Renamed `submit_p95_ms`/`submit_max_ms` with `submit_note` saying GPU time is excluded; a slow GPU shows in the intervals. Long interval = over 2 × the frame target (66.7 ms at 30 fps), recorded as `long_interval_ms` and `long_intervals`. | `frame statistics` test: a 50 ms interval is not long, 100 ms is. |
| F03 extra rAF loop after hide/show | Minor | One loop: hiding cancels the pending frame (`cancelAnimationFrame`), showing starts one only if none is pending. | Code reading; headless cannot hide a tab. |
| F04 model load unbounded; failed load not retryable | Minor | 30 s timeout on the model load. `loadAvatar()` loads on a fresh canvas; Enable retries once if the first load failed, then says "tap again to retry, or reload this page"; the status reads "Loading the Tanuki…" while waiting. | Code reading. |

Evidence gaps R34 listed (iPad frame rate and alignment; `/stimuli/*` served without the iPad capability; Boy's export not re-run by the reviewer) are carried: the `/stimuli/` capability check is to be decided before real M2 stories are served.

Suites after the fixes: 295 Python, 158 JavaScript.

## Round 2 — R35 fix verification: NOT_READY (1 new Major, 2 Minor)

Report: [goldfish-fix-verification-R35-round-2.md](goldfish-fix-verification-R35-round-2.md). R34-F01 confirmed closed (executed); F02–F04 as described. New findings, all accepted and fixed:

| Finding | Severity | Fix | Evidence |
|---|---|---|---|
| R35-F01 after a context restore the Tanuki draws ~28% darker and trials could start with that look | Major | A loss is counted and never cleared: `displayRefusal(view)` (`src/experiment/avatar.js`) refuses a start while lost *or* after any loss ("the Tanuki display was reset; reload this page"); the page tells the researcher to reload; `renderInfo().context_losses` is recorded. A reload loads a fresh display. | Headless (`m4/drive_lost.mjs`, Boy's model): lost → refused; restored → refused with the reload reason, status "Reload this page before the next trial."; after reload → Ready, Start runs; lost during the trial → `FAULT avatar_context_lost`, upload complete. |
| R35-F02 no regression test for the display gate | Minor | `displayRefusal` is a pure function with a unit test covering not loaded, lost, and restored-after-loss. | `a trial needs the Tanuki loaded, drawn, and never lost since load` |
| R35-F03 a failed load leaves a renderer whose loss events still act | Minor | A failed or timed-out load disposes its renderer and ignores its events; the page ignores events from a canvas that is no longer current. | Code reading. |
| nit: `frames_note` said "draw time" | — | Now "CPU submit time". | — |

Round 3: fix verification of R35-F01, [packet-round-3.md](packet-round-3.md).

## Round 3 — R37 fix verification: PASS_FOR_SCOPE (2 new Minor)

Report: [goldfish-fix-verification-R37-round-3.md](goldfish-fix-verification-R37-round-3.md). R35-F01 closed (executed: no trial before a reload; a reload restores normal operation, one microphone stream, one canvas; a loss during a trial ends it as FAULT with `context_losses` recorded — in R37's run the watchdog's `detector_backlog` fired first, so the fault kind is not always `avatar_context_lost`). R35-F02 fixed; R35-F03 partly, completed by R37-F01 below.

| Finding | Severity | Fix |
|---|---|---|
| R37-F01 a failed load kept a restorable GL context that could still stall a trial | Minor | The `disposed` check comes before `preventDefault()`, and a failed load calls `renderer.forceContextLoss()` after disposing. |
| R37-F02 after a lasting loss neither the iPad nor the researcher note said to reload; Enable could say "Ready" while every start would be refused | Minor | The lost reason ends "reload this page"; `onContextLost` sets the reload status; `readyStatus()` replaces "Ready"/"Recording saved" with the refusal when the display cannot run a trial. |

Fixed without re-review (lighter cadence). Headless normal trial afterwards: Boy's model, mouth moving, upload complete and continuous. Suites: 309 Python, 159 JavaScript. **`M4-001` is complete.**
