# Review packet — UI-001 (break and rating controls)

- **Reviewer:** `R53`. Report: `reviews/UI-001/goldfish-review-R53-round-1.md`.
- **Context:**
  - `goal.md` §3: secondary outcomes include "two five-point burden/interruption ratings"; question wording and anchors are to be finalised.
  - §6: event precedence; a rest request during recall stops the attempt and is never paused or resumed.
  - §9: researcher view: "break controls, two rating questions"; protect controls from double clicks and stale connections; the iPad capability cannot advance the session.
  - §14: rating wording is research-owned.
  - `ui/ux.md` §2 (stop/break transitions), §5 (Session: "Start trial, mark spoken completion, immediate Stop, schedule break, and ratings"; no-prompt interruption is N/A; skipped is distinct) and §7 (break: no recording during it; resume needs a labelled action).

## Scope

1. **Server** (`tools/experiment_server.py` `Relay.action`, `state` and `report`; the `/api/op/rating(s)` routes; `ratings.py`).
   - Break rules: between trials only; start refused while on a break; double start or end.
   - Stop reasons: validated; recorded in the action and, through the iPad, in the trial record.
   - Rating rules: 1–5, skipped, n/a; n/a only when no encouragement played. Version-checked saves with history. The event log.
   - Operator-only, Origin and Host checks. Can the iPad capability reach these?
2. **iPad** (`experiment/ipad.js`).
   - The break screen.
   - A start refused on a break.
   - A break action during an attempt ignored.
   - The stop reason passed to the runner.
   - Anything that could make a break look like recording, or the reverse?
3. **Researcher page** (`researcher.html`/`.js`).
   - Break button state.
   - Start disabled on a break.
   - The stop-reason select.
   - The rating forms: choices per attempt, the placeholder warning, drafts kept across re-renders, version on save.
   - XSS: unit text and config labels set with `textContent`.
4. **Export** (`scoring.py` `rating`; `export_results.py` columns): skipped and n/a kept as words, blank when not recorded.
5. **Tests** (`tests/test_ratings.py`): would a revert be caught?
   - You may drive the researcher page headless with a simulated iPad. Harness: `scratchpad\scoreui\srv2.py` and `drive5.mjs`; copy them and change the ports.
   - The iPad page itself was not run (it needs the AudioContext and the microphone); say what that leaves unverified.

## Rules

- Inspect and report only.
- Scratch goes in a new `r53/` folder of the session scratchpad: `C:\Users\suraj\AppData\Local\Temp\claude\d1191bff7cba20a3\141fdcbc-cb95-4015-9edb-c7737d17e303\scratchpad\r53`.
- Use ports 8870–8874 and CDP 9353. Any headless browser must run with `--mute-audio` and no microphone, fake or real. Stop everything you start.
- `C:\Users\suraj\tanuki-data` is read only.

## Snapshot

| Path | SHA-256 |
|---|---|
| `ratings.py` | `1712f023c2cada02e5c12203d2b064adae7db2e0c9a287f89ce58032f2502dba` |
| `config/ratings.json` | `f99fcdb5835421b39ce1b040c1fa07c719c08c5fa8840feba464f620f7ca9f3f` |
| `tools/experiment_server.py` | `32542a1cc2eaa3b957700688f616fda9bfd023f70baf35adefa3c858514f2bf7` |
| `experiment/ipad.js` | `7df102bdd40f197658c8eff3ae88d5c4c89d1692e9e7f4cbbabc932e59498225` |
| `experiment/researcher.html` | `83fefede511e6482ab5b824ed81f5f931f3383c5b9324f146b636d3c6cc5ebb7` |
| `experiment/researcher.js` | `bf4afd56b87babcefcf1431404ce3702f696d34b88900818183e17e71947b2dc` |
| `scoring.py` | `0fea340a2bc78e268863cc7d5f6c08311a7b199571048df75f9368aa7aa86931` |
| `tools/export_results.py` | `2c8cbccecf4b49e78534067afe0ab39dab097f438d7ae051d3e6f786e0a502bb` |
| `tests/test_ratings.py` | `2088ebe6785ef4728bc61ad54f11a3ae9b5d963ebdf3707261a64d9357dfab03` |
| `SETUP.md` | `547dfafba5b441415792d149ac7ce609a6f5158d4347fe570ed9db3731b546d6` |

These files will not change while you review. Tests: 404 Python and 175 JavaScript pass.

## Report

Write the report to `reviews/UI-001/goldfish-review-R53-round-1.md` in the usual Goldfish format:
- a verdict;
- findings `R53-F01…`, each with a severity, evidence and a concrete failure scenario.
