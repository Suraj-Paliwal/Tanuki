# Draft transcription (M5), 2026-12-05

The researcher approved installing a local transcription engine. Transcripts are a listening aid on the scoring page, never a score (goal.md §8).

## Installed (`python tools/install_whisper.py`)

| Item | Version | SHA-256 (published, checked on download) |
|---|---|---|
| whisper.cpp Windows x64 CPU + OpenBLAS (`whisper-blas-bin-x64.zip`) | release b5454 (v1.9.5), 2026-10-06 | `b1158bd10edf92c9799149a6fc5d3e58da3f495241d6fb3423088130e88ffbf3` |
| Model `ggml-large-v3-turbo-q8_0.bin` (Whisper large-v3-turbo, 8-bit) | huggingface.co/ggerganov/whisper.cpp | `317eb69c11673c9de1e1f0d459b253999804ec71ac4c23c17ecf5fbe24e259a1` |

- Both are in `runtime/whisper/`, which is not in Git, and run only on this PC.
- The CUDA build (685 MB) was not installed: the CPU build is fast enough for offline drafts.

## Check

Eleven synthesized clips of the two fixed scripts, cached by the Voice Preview:
- the recall instruction, 9.7–11.4 s, and the encouragement, 7.4–8.2 s;
- AivisSpeech morioki, コハク (ノーマル, ねむたい) and まお · おちつき 0.9×, and VOICEVOX Nemo 女声3 at 1.0 and 1.15×.

Each clip (16-bit in the cache) was written as the iPad's 32-bit float WAV, laid out as an attempt, and run through `transcribe.py` in Japanese. So the check took the float32 path that real recordings take; `tests/test_transcribe.py` now repeats it on one instruction clip (R51-F08).

| Clip | Character similarity to the script, ignoring punctuation | Time on this PC (32 threads), model loading included |
|---|---|---|
| Instruction (7 clips) | 1.000 each | 4.9–5.1 s |
| Encouragement (4 clips) | 0.967 each: the only difference is ほか written as the kanji 他; nothing dropped | 4.8 s |

- Segment times are placed on the attempt's audio clock: the file's start plus the reported position.
- `tests/test_transcribe.py` covers several segment files, the original being unchanged, and corrected transcripts never being overwritten. Its last test runs the installed engine and checks the model's digest.

## How it runs (after R51)

- **Work files.** The 16 kHz copies and whisper's own output are written to a work folder inside the attempt folder (`.transcribe-work-*`), not the system temp folder. They are deleted after each attempt, and any left by a killed run are swept at the next run. Participant audio therefore stays in the research-data root (R51-F04).
- **Engine identity.** The model is checked against its pinned SHA-256 once per run. Each transcript records that digest and the executable's digest (R51-F06).
- **Language.** `--language ja` (default) or `en` (goal.md 0.5, D12). English accuracy is **not measured**. That is a gate for the English arm, not for Japanese use (R51-F07).

## What this does not show

These are clean synthesized voices, read from a script. Nothing here measures accuracy on:
- older adults' spontaneous recall: hesitations, dialect, self-corrections;
- speech recorded through the iPad's microphone in a room, with the Tanuki's own voice leaking in;
- overlap with the encouragement.

No real participant audio has been transcribed. Spelling can differ from the script (kana against kanji), so text must be read for meaning. The completion onset is always marked by listening, never from the transcript.
