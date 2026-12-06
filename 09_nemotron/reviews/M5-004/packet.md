# Review packet — M5-004 (draft transcription)

- **Reviewer:** `R51`. Report: `reviews/M5-004/goldfish-review-R51-round-1.md`.
- **Context:**
  - `goal.md` §8 (no generated grades), §10 (local processing; no speech or transcripts in logs; `transcript.json`: "generated then human-corrected; versioned"), §13 ("source audio remains immutable through transcription").
  - The researcher approved installing whisper.cpp on 2026-12-05.
  - `validation/transcription.md`.

## Scope

1. **`tools/install_whisper.py`.**
   - Pinned URLs and digests: are they the official sources?
   - Is the check done before use?
   - Partial files; zip extraction safety.
   - Does it write nothing into Git-tracked paths?
2. **`transcribe.py`.**
   - Is the WAV reading right (float32 and 16-bit)? Resampling to 16 kHz.
   - The `whisper-cli` invocation; JSON parsing; clock placement per segment file.
   - Overwrite rules: corrected transcripts never overwritten, drafts only with the flag, history kept, atomic write.
   - The temporary folder removed.
   - Is anything printed or logged that contains speech?
   - Is the source audio unchanged?
   - Error handling across a data root.
3. **The scoring page integration** (`score_api._transcript`, `score.html`/`score.js`).
   - Is it labelled as a draft?
   - XSS: text set with `textContent`.
   - Does an unreadable transcript break the view?
4. **Evidence.**
   - Are the record's claims supported? You may rerun the cached-clip check; the clips are in `.preparation/voice_lab/`.
   - Are the tests meaningful? The engine test is skipped if the engine is not installed.

Out of scope: earlier checkpoints.

## Rules

- Inspect and report only.
- Scratch goes in a new `r51/` folder of the session scratchpad: `C:\Users\suraj\AppData\Local\Temp\claude\d1191bff7cba20a3\141fdcbc-cb95-4015-9edb-c7737d17e303\scratchpad\r51`.
- Do not re-download the model (it is installed). Do not run `transcribe.py` on `C:\Users\suraj\tanuki-data`: it would write transcripts there. Use temporary copies.
- No microphone. Any headless browser must run with `--mute-audio`, on ports 8865–8869 and CDP 9352. Stop everything you start.

## Snapshot

| Path | SHA-256 |
|---|---|
| `tools/install_whisper.py` | `66cb23ad86b269610a1f346b81f302ecbdf74d5f5f3ee93b320bfbea371eb5d8` |
| `transcribe.py` | `a4fb9b7f73b20b14220c717139862af3d2b37256ff0e740988d867b24beebb4b` |
| `score_api.py` | `53990fd8731cdebd533505fb9366b06f6509af8e2242168b043681969d86d95f` |
| `experiment/score.html` | `31bff39f6226e71c6cb51237245256e7dc7b249ec2fcfee0a3a2f54f9aa83280` |
| `experiment/score.js` | `c9b51560ff9b22260f220f913e598eff748f8eab3417e33b40fd569d76966574` |
| `tests/test_transcribe.py` | `24e9c2e1219cf546ea8db12d23ae26795afe06e7e125a37e0e5bfb8cd296deb7` |
| `tests/test_score_api.py` | `07cc6ed6a30c3754f9c2a74ab3e7bf76a9fb02d71de9942bacd37dfaf8331a2a` |
| `validation/transcription.md` | `7735d9a3f229ff6eeaea4de9bd49887c32428900d8476a7825a34aeeef179e67` |
| `SETUP.md` | `e1ba5eefafa273c4b1945113c693b940ed37f2c6206e99857d7d4797b4055b90` |
| `requirements.txt` | `c62ab5cbed2e37cae23a4ae37275bc61c2aa3decc0140e5ca02baffa78044868` |

These files will not change while you review. Tests: 389 Python and 175 JavaScript pass.

## Report

Write the report to `reviews/M5-004/goldfish-review-R51-round-1.md` in the usual Goldfish format:
- a verdict;
- findings `R51-F01…`, each with a severity, evidence and a concrete failure scenario.
