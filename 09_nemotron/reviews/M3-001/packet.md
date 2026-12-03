# Review packet — M3-001 round 1

## Identity

- **Checkpoint:** `M3-001`, round 1: the whole first M3 chunk, reviewed once (lighter cadence, 2026-12-02: one review per substantive chunk; Minors fixed without re-review; a fix-verification round only for a Blocker or Major).
- **Created:** 2026-12-02, Asia/Tokyo.
- **Reviewer:** `R32`. Write the report to `reviews/M3-001/goldfish-review-R32-round-1.md`.
- **Base commit:** `bd350d1`. Nothing since it is committed.
- **Specification:** `goal.md` 0.5, sections 5–7, 9 and 10. `decisions.md` D1, D4, D7.

## Scope

The iPad trial controller and everything that connects it to audio, the pages and the server:

1. **Decisions:** `src/experiment/pause.js` (port of `timing.py`'s SpeechSegmenter and PauseTimer; parity fixture from `tools/make_pause_parity.py`) and `src/experiment/trial.js` (the section 6 state machine, precedence, one-prompt allowance, rearming, cap, flags, review/adjudication).
2. **Wiring:** `src/experiment/capture.js` (capture timeline and its faults, the 48→16 kHz detector feed and its time mapping, chunking), `src/experiment/runner.js` (ticks from capture quanta, clip ends from the schedule, Stop/fault/completion applied at once), `src/experiment/upload.js` (chunks kept on the iPad until the server verifies the attempt).
3. **Pages:** `experiment/ipad.html` + `ipad.js` (participant iPad), `experiment/researcher.html` + `researcher.js`.
4. **Server:** `tools/experiment_server.py` (operator credential, per-session iPad capability, Host/Origin checks, one controlling page, relay, heartbeat) and `session_store.py` (storage, continuity, float32 WAV, atomic finalisation).
5. **Evidence:** `validation/experiment_headless.md` (headless Edge with a file as fake microphone input; three runs) and the tests below.

## Readiness questions

1. **Protocol rules.** Can the prompt ever play before its deadline, twice, on a reference trial, after Stop/fault/completion/cap, or while speech is in progress at commitment? Look especially at the runner's ordering: ticks vs speech events dated by `decided_at`, the urgent path that flushes the queue, and clip-end events delivered on ticks.
2. **Time basis.** Is every protocol time on the AudioContext clock? Is the detector frame → capture sample → context time mapping right, including the FIR group delay (−31 samples)? Are audible times always labelled estimates?
3. **Faults.** Does every failure goal.md section 6 lists (recording, playback, clock, device, storage, control connection) reach the runner as a fault during an active trial, and is none silently ignored? Missing: anything?
4. **Recording integrity.** Can audio be lost, reordered, filled or merged anywhere between the worklet and the WAV file? Can the iPad delete a chunk before the server has verified the attempt? Can leftover audio from one session leak into another?
5. **Access (section 9).** Can the iPad capability start a trial, mark completion, read another session, or act for a page that does not hold the claim? Can a second tab take control? Anything reachable without a credential that should not be?
6. **Claims.** Does `validation/experiment_headless.md` or `DEVELOPMENT_STATUS.md` claim more than the evidence shows?
7. **The microphone rule.** The microphone must open only on a clearly labelled tap, with a visible indicator. Is that so in `ipad.html`/`ipad.js`?

Do not run anything that opens a real microphone. Headless Edge with `--use-fake-device-for-media-stream` and a file is allowed; the harness is in the scratchpad `m013/` (`hl_exp.py`, `drive.mjs`, `fake_mic.wav`).

## Tests

```text
python -m unittest discover -s tests -p "test_*.py"   # 286
node --test tests/*.mjs                               # 141
python tools/make_pause_parity.py --check
```

New in this chunk: `tests/test_trial.mjs` (21), `tests/test_runner.mjs` (19), `tests/test_pause_parity.py` (2), `tests/test_experiment_server.py` (19). Mutation check on `trial.js` and `pause.js`: 14 of 15 rule reverts caught (the guard's reference-trial line is a second line behind "no candidates on reference trials", which is tested).

## Snapshot

| Path | SHA-256 |
|---|---|
| `src/experiment/capture.js` | `af459bb8536870f2a42e508b3c9779b4d453ad91ed3547c0e5d7648a4fefbbbc` |
| `src/experiment/pause.js` | `e36f1f6d6a94128e59cb5dd7f641cad45ce6b7003813efd8371616e82c777fcf` |
| `src/experiment/runner.js` | `b8ac4d373ceaffe024b18f2cbe3ab542f54c1ba29f3229e59c93e8598e804541` |
| `src/experiment/trial.js` | `3e508614fc02670f66773b00d7b3803568c84708a72adb69152800c97abd6835` |
| `src/experiment/upload.js` | `d9981d44ba2dace9f421e62d596ee2e662297d2e67151594b7ca0a1feeab99e3` |
| `experiment/ipad.js` | `c7679b407e180b5712661fe839428393ad27487fed48229bad4f3c21a9ab326e` |
| `experiment/ipad.html` | `45df8e4028b3f04c8a99b07717a8ac0909161bf9c06de2e3bb163d7bceb60b79` |
| `experiment/researcher.js` | `242a812590b7388b407daf315671ced405725ce408ef431eb8a13353e729e503` |
| `experiment/researcher.html` | `bf60495ca4b33c7a29d3485757658c07a4e07d578b87de004e5483be5687ecd4` |
| `session_store.py` | `c433118775e8f6183f18c91b0005c02f8eef3627e94326b0a4b423762078b4e4` |
| `tools/make_dev_stimuli.py` | `6a57c06444ce2f8d07610f0197e31ff4de452afee85d63eff110335f5e43e37d` |

`tools/experiment_server.py` changed after the digests were taken (finalise closes the attempt); review the file as it is.

## Known open items (not findings unless the packet misstates them)

- Not run on the iPad. Speaker-to-microphone leakage into the detector is untested. The Tanuki animation is M4.
- Relay state is in memory: a server restart loses sessions' live state and iPad capabilities.
- Stimuli are synthetic tones; the frozen manifest and allocation are M2.
- A silent network drop is bounded by the 4 s heartbeat timeout, untested against a real drop.
