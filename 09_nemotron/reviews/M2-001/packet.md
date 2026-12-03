# Review packet — M2-001 round 1

## Identity

- **Checkpoint:** `M2-001`, the Voice Preview and the study-clip render (first M2 chunk; lighter cadence).
- **Reviewer:** `R36`. Write the report to `reviews/M2-001/goldfish-review-R36-round-1.md`.
- **Base commit:** the current `HEAD`; the files below are uncommitted.

## The request (from the researcher, 2026-12-03)

A Voice Preview in researcher setup to audition voices on the study device and select one:
- Voices: AivisSpeech morioki·ノーマル, fumifumi·ノーマル (first), みちのくあいり·標準, 阿井田 茂·ノーマル/Calm, まお·all styles (おちつき, ノーマル first; おちつき at 0.90× as the existing comparison), コハク·all (ノーマル first), らせつん·標準/標準２; VOICEVOX Nemo 女声3·ノーマル, 男声2·ノーマル.
- Per voice: Practice story (P00), Recall instruction, Encouragement buttons; exact script wording; same playback volume; show engine, voice, style, speed, duration; adjustable speed.
- IDs read from each installed engine; missing model → "Model not installed", preview disabled; AivisSpeech works without Nemo.
- After confirmation: 12 WAV (10 stories, instruction, encouragement), each with a generated and verified Tanuki lip-sync track (Nemo too); manifest with engine/model versions, voice/style IDs, speed, filenames, durations, hashes; voice selection only in researcher setup.
- Sessions play the saved files; one identical encouragement WAV for all thresholds; a missing or hash-failing file is shown to the researcher before the session starts.
- Acceptance (on the study device): play P00 and encouragement in morioki and fumifumi, switch back to Mao, mouth synchronised; after selection a test session plays all 12 saved clips with both engines shut down.

## Scope and questions

1. Does the implementation meet each point above? Which cannot be met yet and is that stated honestly (P00/S07–S09 texts not received; five AivisSpeech models and Nemo not installed on this PC)?
2. Loudness: is "the same playback volume" achieved (normalisation in `voices.py`, gain 1 in the page)? Any clip that could clip or differ?
3. Lip-sync track: is it built from the final waveform, and does `verify_track` catch a wrong or mismatched track without failing good ones?
4. Render: can a failed or partial render leave a mixed set in `stimuli/study/`? Is the manifest complete and does `check_stimuli` catch every missing/changed file before a session?
5. Security: `tools/voice_lab.py` (operator credential, Host/Origin, path handling of `/lab/`), and the `/stimuli/` capability change in `tools/experiment_server.py`.
6. Does anything here reach a participant (voice choice must stay in researcher setup)?

The AivisSpeech engine may be running on 127.0.0.1:10101 (started by the developer); you may use it for synthesis. Do not install voice models or engines. Do not open a microphone. Write scratch under the session scratchpad in a new folder `r36/`; never write into `stimuli/study/` of the repo (use `Lab(study=...)` with a temp dir). `../08_avisspeech` is read-only.

## Evidence

- `python -m unittest discover -s tests -p "test_*.py"` (302, incl. `tests/test_voices.py`), `node --test tests/*.mjs` (158).
- Headless: the page listed 19 rows (9 not installed), played Mao·おちつき encouragement (8.22 s) and Kohaku instruction (11.44 s) with the mouth moving (peak 0.99), track check r ≈ 0.68; P00 buttons disabled (no text).

## Snapshot

| Path | SHA-256 |
|---|---|
| `voices.py` | `6d8560f8910c14a67328763b96b75801e0c022bce7f7e4ac3c252839c9114e2e` |
| `tools/voice_lab.py` | `bd6aa8177cbd8ab63cdadc7028bc5c8ebefa762542f5075be160972dc2cc5718` |
| `experiment/voice_lab.html` | `22ef3408d9b0c75cd718fef15c2309608c90837aae39608480f7104ea3b93811` |
| `experiment/voice_lab.js` | `2c2813f448c441f75569271f453777d7eb00e3fb1b090a890c7be446ba1036c9` |
| `tools/experiment_server.py` | `003c338a76a741f5afbe31b88997947c58bc12214d6165993d7d0b1312795494` |
| `experiment/researcher.js` | `d9be0925066ab4df721221479aa67282ab5ca05c6d88f6ba0207e9fdfcdf08ea` |
| `tests/test_voices.py` | `810a8c603aeab5fd70663950268b5fa3d08d75f7c9ec4548b5c5c869d9f38d53` |
| `tests/test_experiment_server.py` | `677fb1057c39495ad5e3fd851721a067f86fc17c6d8d6bf0378b552f885f5027` |
| `stimuli/source/texts.json` | `a2174b73f16e55a34fc1b974f58746b3cb38fbe8e15ca783e99812b1131ad828` |
| `lib/jp_kana.py` | `45ee3f454ffe661e2e9c2ee860be26c6c0cd9360507be34b24c292c58f67ffdb` |
| `lib/jp_lipsync.py` | `bdcd08514ecca933d3a8795a34be2bb8739c479e49e5e86ff4d3737b61de1581` |
| `lib/align.py` | `d55753cdbd0cb0871c87d16d34377b987f21b3c59e7b5a4ad084c724c6a37238` |

These files will not change while you review.
