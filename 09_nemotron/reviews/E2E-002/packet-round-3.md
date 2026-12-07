# Fix verification and review packet — E2E-002 round 3 (R59)

- **Reviewer:** `R59`. Report: `reviews/E2E-002/goldfish-review-R59-round-3.md`.
- **What to read:** `goldfish-fix-verification-R58-round-2.md` and `resolution.md` (round 2).
- **New decisions:** `decisions.md` D13, "Added 2026-12-07":
  - every voice kept as a session option at its rate-matched speed;
  - saved video kept 5 years on the local PC.

## Scope

1. **R58-F01 (Major), verify:** every `stop` is a Stop on the iPad (`experiment/ipad.js` `applyAction`, `stopCapture`, `pendingStart`/`afterTail`).
   - A Start deferred during a tail, then a Stop: probe C.
   - A Stop just after an attempt ended with its report lost: probe D.
   - Any new race?
2. **R58-F02 to F04, glance:**
   - report sequence numbers and the server's `_stale` / `STATE_REPORTS`;
   - `trial_started.video_recording`;
   - status messages.
3. **Voice sets (new):**
   - `tools/render_voice_sets.py`, and its `--speed` fallback note;
   - in `tools/experiment_server.py`:
     - `check_voice_sets`, `voice_set_summary`, `_rescan_sets`;
     - `_chosen_stimuli`: only the chosen set is re-hashed at session creation;
     - `_stimulus`: serves from the session's own set folder;
     - the frozen-allocation `kind` check, using the chosen set;
   - the researcher page Voice list;
   - test `VoiceSetTest`.
   - Can a session be served clips from a set other than its own? Can a changed file slip through?
4. **Retention (new):**
   - `session_store.py` `retain_until` and `video.json` `retention`;
   - `tools/retention_report.py`: never deletes; handles video.json without a date;
   - decisions D13 wording.
5. **Evidence:**
   - `validation/e2e_synthetic_session.md`, including the corrected `capture_rewind` account;
   - `validation/mouth_live.md`, "Voice sets": 18 sets, fumifumi refused.
   - Overstated anywhere?
   - The rendered sets live in `stimuli/voices/` (WAV files are git-ignored). Read only.

## Rules

- Inspect and report only.
- Scratch goes in `...\scratchpad\r59`.
- Ports 8895–8899 and CDP 9359. Synthetic fake devices only, with `--mute-audio`.
- No voice engines.
- `C:\Users\suraj\tanuki-data` is read only.
- Stop everything you start.

## Snapshot

| Path | SHA-256 |
|---|---|
| `experiment/ipad.js` | `821226b7abe05fbb8e6f8513175088df4d8d64909f92974b3c473331c80bd545` |
| `tools/experiment_server.py` | `033295fa9f41c00c548d68ff278fe8d42edfa23d8e30d574692d7a2ff8884b2d` |
| `experiment/researcher.html` | `ae1b5f5c7a66be063e9d9eb35c9348b90939f60b915e74275d8c6b7ac60d41db` |
| `experiment/researcher.js` | `da6b0df1bf1a1c9f73c0540921b0983043ae450286b9d255481f40746ae4fbfc` |
| `session_store.py` | `9f749b739f0f68e8249f9be62a57d3ca198c47a3b61db98eb1b97842c7dc8426` |
| `tools/render_voice_sets.py` | `4319589e55a9e23a6d9e2d93eb358114182578fe75ec8bacb124690390d23d98` |
| `tools/retention_report.py` | `c24e5f97af7b6276462ed793756fb9b1ec6d69275fdc97a17b38e0d47351d490` |
| `tests/test_experiment_server.py` | `fb626bb9725ddcf0f6ebe2aa77da5c33d14a4011b10f8653d4d03d91be12cf16` |
| `decisions.md` | `0c2a7a58b7fd247d2182c438357ef2a7c8f6ceb937809f373edb31479c84add2` |
| `validation/e2e_synthetic_session.md` | `1bc4406a712d84dd09a5ee3643fbf9fd9d1376c94f7b2db13b142960dffcffb3` |
| `validation/mouth_live.md` | `da8b1f6bbb4cf50921e2d72a366016b8e7b821e42be5132af1feda74af930ab4` |
| `reviews/E2E-002/resolution.md` | `9025458b9fc6b6f11f4ce46a9c45092a901254933bef8b2c309500359251c0db` |
