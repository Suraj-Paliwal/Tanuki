# Goldfish review — IPAD-001 / focused + critic / R39 / round 1

## Provenance and scope
- Fresh context: yes. A new subagent with no development-chat history. It read `reviewers/GOLDFISH.md`, `AGENTS.md`, the packet, the validation record and the code named in the packet.
- Snapshot: all 9 SHA-256 values in the packet matched at the start and again at the end. Base commit `c6cb294`, plus the uncommitted working-tree changes reviewed through `git diff`. Status: **unchanged**.
- Stage/lenses: the six scope items in the packet. Questions: correctness, regressions, and whether the evidence supports the claims.
- Files inspected:
  - `experiment/ipad.js`: openDb, boot and the Enable handler.
  - `experiment/researcher.js` and `experiment/researcher.html`.
  - `tools/experiment_server.py`: create route, `ipad_qr`, `_send`/`_json`, `log_message`.
  - `src/experiment/avatar.js` and `experiment/avatar_view.js`.
  - Both test files, `requirements.txt` and `validation/experiment_ipad.md`.
  - `model/boy/tanuki_boy.gltf` and its `.bin`, read only. Vendored three.js, `REVISION = '169'`.
- External source: WebKit `main` `MediaSessionManagerCocoa.mm` (`updateSessionState`) and `DOMAudioSession.cpp` (`setType`), read with a web fetch.
- Executed (scratch: `C:\Users\suraj\AppData\Local\Temp\claude\d1191bff7cba20a3\141fdcbc-cb95-4015-9edb-c7737d17e303\scratchpad\r39\`):
  - `node --test tests/test_avatar.mjs`: 13 of 13 pass.
  - `python -X utf8 -m unittest tests.test_experiment_server`: 32 tests OK. Port note: this test binds its own ephemeral port (`port=0`), not 8820–8824.
  - `r39/faces.mjs` (Node) runs `uncoveredFaces` against Boy's real geometry for all 10 shape keys and records timings and overlaps.
  - `r39/serve.py` is a static server on 127.0.0.1:8820. `r39/r39.html` and `r39/drive.mjs` drive it from headless Edge 157 (`--headless=new --mute-audio`, CDP 9343). They load Boy's model with the real `GLTFLoader`, `MappedLipSync` and `markMouthInterior`, and render fixed poses: closed, A, A=0.5, A=0.15, E, I, O, U. PNGs are in `r39/`.
  - All the Edge, python and bash processes I started were stopped. Nothing is still listening on 8820 or 9343.
  - No microphone was opened. The voice engines and `tanuki-data` were not touched.
- NOT_RUN:
  - Full Python and JS suites; I ran only the two files above.
  - Decoding the QR image back to the URL.
  - Anything on a real iPad or in Safari.
  - The existing model's render path (inspected only).

## My understanding
After the first iPad sessions, five fixes were made:
1. The iPad page declares a `play-and-record` audio session before creating its AudioContext, so stimuli play in Silent mode, and records the session type.
2. Startup now shows each step. Opening IndexedDB fails visibly (blocked, or after 10 s) instead of hanging, and any uncaught boot error appears on the page.
3. The researcher page can reopen a session from `#op=…&sid=…` and removes the hash.
4. The create response carries a locally drawn SVG QR code of the capability link, shown as an `<img>`.
5. Boy's model has no mouth interior. At load the viewer marks the faces the `A,E,I` shape uncovers, then darkens them each frame in proportion to how open the mouth channels are. The display stays a deterministic function of the mouth state, the same in every condition, and the existing model is untouched.

## Findings

### IPAD-001-R39-F01 — Major — the い (I) vowel still shows the grey, hollow mouth
- **Location:** `src/experiment/avatar.js`, `AVATARS.boy.mouthInterior.targets = { 'A,E,I': ['A','E','O','U'] }`. Also `tests/test_avatar.mjs`, test "opened by every vowel channel", and `validation/experiment_ipad.md`, problem 5 ("Every vowel channel opens it").
- **Requirement:** the claim made for fix 5, that Boy's open mouth no longer looks hollow.
- **Evidence:**
  - `BOY_MAP.I = { CDGKNSTXYZ: 1 }`, and channel `I` is not in the trigger list. With the I channel open, `open = 0`, so nothing is darkened.
  - Headless render `r39/boy-I.png` (I=1) shows a clearly open gap with grey, stretched, streaked texture. This is the defect fix 5 was meant to remove.
  - Renders A, E, O, U and A=0.5 all show the dark interior.
  - Geometry check: 108 of the 113 faces that `CDGKNSTXYZ` uncovers are already in the `A,E,I` mask, and 190 masked faces face the viewer under that shape. Adding `'I'` to the channel list would therefore probably darken the right region.
  - The test name says "every vowel channel" while the asserted list has four of five, so the test confirms the misstatement instead of catching it.
- **Failure scenario:** any clip in which い dominates (common in Japanese) shows the hollow grey mouth on Boy's model during a trial.
- **Fix:** add `'I'` to the trigger list. A safer alternative, if `CDGKNSTXYZ` should stay lighter, is to give `I` its own weight. Then re-render I=1 and I=0.5, and check the cheeks are not affected. Make the test assert that every vowel channel in `BOY_MAP` that drives an opening shape is in the list, rather than echoing the literal array.
- **Scope blocked:** fix 5's "fixed" claim. It does not block items 1–4.

### IPAD-001-R39-F02 — Minor — the face count in the validation record does not match the code
- **Location:** `validation/experiment_ipad.md` line 56: "For Boy's model, 434 visible faces and 14 hidden ones."
- **Evidence:** the snapshot code picks **244** faces for `A,E,I`. Node on the raw glTF gave 244 in 19 ms. `GLTFLoader` plus `markMouthInterior` in Edge gave `faces: 244`, `mark_ms` 22–27. The iPad's `audio_enabled` event will report `mouth_interior_faces: 244`. The 448 total probably comes from an earlier parameter or mask set.
- **Fix:** correct the number, or say how it was counted. The verification is that the record's number matches `mouth_interior_faces` from a run.

### IPAD-001-R39-F03 — Minor — `onblocked` cannot fire, and a late open after the timeout is never closed
- **Location:** `experiment/ipad.js` `openDb`, lines 69–78.
- **Evidence and failure cases:**
  - (a) `indexedDB.open('tanuki-chunks', 1)` asks for a fixed version. `blocked` fires only for a version-change request while other connections stay open. Once version 1 exists, other tabs holding the database never block this open. The record's statement that it "also fails when another tab blocks it", and the error text "another tab … is holding the iPad storage", describe a path that does not exist. The 10 s timeout is the guard that actually works.
  - (b) After the timeout rejects, a late `onsuccess` calls `resolve` on a promise that is already settled, which does nothing. The `IDBDatabase` stays open and unreferenced until GC. `boot` has already returned with "Cannot start", so the page does **not** report ready wrongly, and with a fixed version the stray connection blocks nothing. The harm is small: a confusing state in a tab the researcher is told to reload.
  - (c) The timer is not cleared on success, which is harmless.
  - (d) After `/api/ipad/session` succeeds, the status stays "Connecting to the server…" through `queue.held()` (an IndexedDB transaction with no timeout) and the claim loop. A hang at that point would look exactly like the original symptom, even though the server was reached.
- **Fix:**
  - Use a `settled` flag. On a late success, call `r.result.close()`, and `clearTimeout` on settle.
  - Remove `onblocked`, or keep it only as a version-change guard and reword its message.
  - Set a distinct status such as "Checking stored audio…" before `queue.held()`, and consider a timeout there.
  - Verification: a unit test with a stub `indexedDB` whose open succeeds after 11 s checks that `close()` is called and the status reads "Cannot start".

### IPAD-001-R39-F04 — Minor — the Silent-mode root cause is stated as fact but is not established, and is partly contradicted by WebKit source
- **Location:** `validation/experiment_ipad.md` problem 1, and the comment in `experiment/ipad.js` at lines 466–467.
- **Confirmed** from WebKit `main` source (the iPad's Safari build may differ):
  - In `updateSessionState()`, a page-set category override wins first. `DOMAudioSession::setType('play-and-record')` maps to `PlayAndRecord`.
  - In `auto`, an active capture (`captureCount`) already selects `PlayAndRecord`. Web Audio alone selects `AmbientSound`, which the Silent switch mutes.
  - `PlayAndRecord` is always paired with mode `VideoChat`, whether it comes from capture or from the override. No `DefaultToSpeaker`-style option is set in either case.
- **Inferred:**
  - The override changes the category only between `ctx.resume()` and the start of `getUserMedia`, plus any period with no capture. During trials, when the mic is live, the category and mode equal what `auto` already produced. So it should **not** change capture processing (`echoCancellation:false` is a separate gUM constraint), the output route, or the measured latency compared with before. The record's unchanged 8.0–8.6 ms output latency fits this.
  - It also means the P01-T01 silence, where stimuli played while capture was active, is not well explained by Silent mode alone on current WebKit.
  - The record admits Silent mode was not checked. P01-T01 also differs from DEV-01 and DEV-02 in volume, tabs and order. The fix is harmless and reasonable defence, but the evidence does not show it was the cause.
- **Placement and try/catch:** correct. The type is set inside the user gesture and before the AudioContext. Assigning to a WebIDL enum does not throw for valid values. The recorded `audio_session_type` is read back, so the evidence reflects the actual value.
- **Fix:** reword it as "suspected; mitigated". Add a planned iPad check: Silent on, then Silent off, each with and without the override, recording the mic level during the story.

## Items reviewed with no actionable finding
- **Reopen link (3):**
  - `sid` goes only into a JSON body or an `encodeURIComponent` query, and the op token is still required server-side. `replaceState` removes `op` and `sid` from the history entry.
  - `sessionStorage` is scoped to the tab, so another tab's session is never mixed in. A `#sid=` link without `op` uses the token this tab already holds, which is intended.
  - Small UX gap, not a defect: a reopened session does not show the iPad link or QR again, because `#link` stays hidden.
- **QR (4):**
  - The capability was already in the same create response (`ipad_capability`, `ipad_url`), so the QR exposes nothing new.
  - `log_message` logs only the request line, never the body, and responses are `no-store` with `no-referrer`.
  - The create dict is new per request (`relay.create` returns a fresh dict), so `ipad_qr` is never persisted.
  - An SVG in `<img>` runs no script and loads no external resources. The client also checks the `data:image/svg+xml` prefix, and there is no CSP that would block `data:`.
  - Without segno the server returns `None` and the page falls back to the link only.
- **Mouth shader (5):**
  - In r169, `MeshStandardMaterial` uses the physical shader, which contains every anchor used (`<common>`, `<begin_vertex>`, `<map_fragment>`, `<roughnessmap_fragment>`). The program compiled with no `onShaderError`, and its cache key ends in `tanuki-mouth-mask`.
  - `onBeforeCompile` runs per material before the program is acquired, so sharing a constant key is safe.
  - `String.replace` would silently do nothing on a future three.js with renamed anchors. This is pinned at 169 today. A cheap assertion would be to check that `mouth_interior_faces > 0` and the shader contains `vMouthMask`.
  - The existing model is skipped (`mouthInterior` undefined). The only change there is a new `mouth_interior_faces: 0` field in the event.
  - The face test is sound: unmoved faces keep their area, faces that turn away are never picked, and the floor stops near-zero faces from triggering.
  - Load cost: about 20–27 ms on this PC, plus about 3.9 MB of extra vertex attribute. Not measured on the iPad.
  - Darkening is a pure function of `lips.current`, with the same model per session, so it is identical across conditions. A closed mouth (`r39/boy-closed.png`) is unchanged.
- **Tests (6):**
  - The `uncoveredFaces` test checks real behaviour on synthetic triangles.
  - The profile test only echoes the config (see F01).
  - The `ipad_qr` assertion checks only the prefix, not that the QR encodes `ipad_url`.

## Open research decisions / evidence gaps
- None of this has been seen on the iPad: Boy's darkened mouth, the shader's cost there, or the QR scan. This gates the next iPad run (Part 2).
- The Silent-mode cause is unconfirmed (F04). This gates the stimulus-audibility claim for participant sessions.

## Verdict
**NOT_READY** (NEEDS_FIXES) for IPAD-001 scope item 5, because of F01. Items 1–4 and 6 have only Minor findings (F02–F04), which the Elephant may fix without re-review. After F01 is fixed, a focused re-render of the I pose is enough. This verdict covers the snapshot listed above only. It is not iPad evidence, participant approval, or a performance guarantee.
