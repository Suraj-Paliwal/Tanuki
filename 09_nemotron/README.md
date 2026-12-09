# Tanuki experiment and local conversation

Status (2026-12-04): the participant iPad page runs trials end to end with the
Tanuki on screen (M3 and the M4 Tanuki complete), and the Voice Preview and
study-clip rendering exist (M2 tooling complete). Nothing has been run with a
participant; the iPad run of the experiment pages, the M2 story texts P00 and
S07–S09, and the frozen allocation are still to come. See
[DEVELOPMENT_STATUS.md](DEVELOPMENT_STATUS.md) for the exact state.

**First time on a machine: follow [SETUP.md](SETUP.md)** (Python packages,
detector files, iPad certificate, voice engines and models).

### Everyday use

```text
python tools/voice_lab.py                               # researcher setup: audition voices on the iPad, render the 42 study clips
python tools/experiment_server.py --data-root <dir>     # run sessions from the rendered clips (no voice engine needed)
```

Start with [goal.md](goal.md), the current development specification. It prioritizes the prerecorded story-recall experiment, followed by a separate local conversation mode.

## Running the current checks

Python 3.13 with `pip install -r requirements.txt` (numpy, sounddevice, scipy, segno),
Node 24. From this folder:

```text
python -m unittest discover -s tests -p "test_*.py"   # 451 tests, no devices
node --test tests/*.mjs                               # 183 tests: avatar clock, iPad bench, speech detector, trial controller, runner, Tanuki
python tools/make_dev_stimuli.py                      # synthetic tones for development (never for participants)
python tools/experiment_server.py --data-root <dir outside the repo> --dev-stimuli   # experiment pages (M3, M4)
blender -b ../Boy/Suraj_Tanuki.blend --python tools/export_boy_model.py  # Boy's Tanuki -> model/boy/ (not in Git)
python tools/voice_lab.py                             # Voice Preview: audition voices on the iPad, render the 42 study clips (M2)
python tools/check_lipsync_timing.py                  # how well the mouth finds the vowels, on Nemo clips with known timing (Nemo running)
node tools/check_mouth_inside.mjs                     # Boy's mouth inside (tongue) stays within his lips: 54 poses, headless and muted
python tools/match_speaking_rate.py --write           # default speeds matching every voice's speaking rate to morioki at 0.9x (engines running)
python tools/check_materials.py                       # screen the rendered story clips (duration ±15%, silences, peaks)
python tools/allocation_report.py                     # check config/allocation.json against goal.md 8 (the repo copy is a development candidate)
python tools/select_double_scoring.py --data-root <dir>   # choose the double-scored subset before scoring
python tools/approve_stimuli.py --by <role>          # mark rendered clips as approved study materials (refuses drafts)
python tools/render_voice_sets.py --skip-existing     # the 42 clips for every voice at its matched speed (engines running)
python tools/retention_report.py --data-root <dir>    # saved videos and their 5-year keep-until dates (deletes nothing)
# scoring page: .../experiment/score.html#op=... (printed by experiment_server.py); sheets checked by scoring.py
# replay page:  .../experiment/replay.html#op=... rebuilds one attempt (Tanuki + clips + camera video + microphone); a reconstruction
python tools/install_whisper.py                      # whisper.cpp b5454 + large-v3-turbo q8_0 into runtime/whisper/ (SHA-256 checked)
python transcribe.py --data-root <dir>               # draft transcripts on the audio clock, for the scoring page (never a score)
python tools/export_results.py --data-root <dir>      # scores -> attempts, planned trials, participant means, paired differences (M5)
python tools/check_reference_cuts.py --data-root <dir> # offline reference cuts agree with the iPad controller (commitments and a ledger replay)
node tools/make_reference_parity.mjs                  # regenerate the reference-cut parity fixture from trial.js
python tools/install_voices.py --nemo                 # install the audition voices and VOICEVOX Nemo (SETUP.md)
python tools/experiment_server.py --data-root <dir>   # plays stimuli/study/ (the rendered set); no voice engine needed
python tools/fetch_vad_assets.py                      # pinned speech-detector files into vendor/ (needs internet once)
node tools/vad_reference.mjs                          # speech detectors under Node: PC timings, reference outputs
python tools/check_audio.py                           # device inventory + synthetic
python tools/verify_snapshot.py --baseline            # renderer snapshot provenance
python preflight.py --config config/experiment.json   # session preflight
```

The [session preflight](preflight.py) is the start-of-session step `goal.md` §6
requires: it pins audio devices by identity, measures this configuration's
timing, checks disk space and verifies stimulus hashes, and writes the
measurements into the session record. Timing worse than the configured target
is recorded as a warning rather than refusing the session, so measurements
accumulate from real runs instead of a tolerance being guessed up front. **The
microphone is only opened when `preflight.check_capture` is enabled**, which it
is not by default.

The test suite and `tools/check_audio.py` with no flags open no audio device
beyond querying it, and neither records. The preflight does open the configured
output stream and plays a faint probe tone. The remaining modes of
`tools/check_audio.py` touch hardware too: `--survey` and `--commit-trials N`
open an output stream and emit silence, `--playback` plays an audible test
tone, `--duplex --allow-microphone` records the microphone (temporary
file, deleted), and `--acoustic-onset N --allow-microphone` plays N audible
clicks while recording, to time when each is actually heard.

Measured facts about this PC, recorded in
[validation/audio_spike.md](validation/audio_spike.md) and
[validation/hardware_2026-11-22.md](validation/hardware_2026-11-22.md):

- **A wired USB microphone is attached since 2026-11-22.** On WASAPI its
  capture is not yet continuous by the recorder's own test (open item HW-1).
- **On the monitor's HDMI speaker over WASAPI, a click is measured about
  102 ms after the deadline** (p95 105 ms, net of the click's own 10 ms
  lead), 83–88 ms later than the device-latency estimate. The estimate alone
  is not trustworthy on that output (HW-2, HW-3).
- **The Windows default output device is too slow** for the candidate timing
  target: estimated onset delay p95 ≈ 191 ms on MME against ≈ 30 ms on WASAPI,
  where 100 ms is the proposal in `goal.md` §7. Device choice is recorded as
  [decision D5](decisions.md). (An earlier version of this file quoted 233 and
  70 ms; those figures were inflated by a probe-clip artifact that independent
  review caught, and are corrected here.)

- [Elephant–Goldfish review](ELEPHANT_GOLDFISH_REVIEW.md): fresh-context findings, dispositions and remaining readiness gates.
- [Six candidate dialogue stories](EXPERIMENT_STORIES_DRAFT.md): draft materials requiring review; three reference stories and one practice story remain to be prepared.

## Develop with ongoing review

- [Development prompt](DEVELOPMENT_PROMPT.md): give this to a coding chatbot to start or resume implementation.
- [Elephant–Goldfish workflow](EGM_WORKFLOW.md): checkpoint reviews, fresh-context isolation, testing, findings and release gates.
- [Elephant role](reviewers/ELEPHANT.md) and [Goldfish reviewer prompt](reviewers/GOLDFISH.md): reusable instructions for the implementer and independent reviewer.
- [Development status](DEVELOPMENT_STATUS.md): current milestone and next step.
- [Review index](reviews/INDEX.md) and [packet template](reviews/CHECKPOINT_TEMPLATE.md): evidence and review records.
- [Engineering decisions](decisions.md): implementation choices D1-D10, their alternatives, and which research decisions they depend on.
- [Avatar clock evidence](validation/avatar_clock.md): the renderer snapshot, the browser clock adapter, and what remains unverified (visual synchronisation is NOT_RUN).
- [AGENTS.md](AGENTS.md): folder-level instructions for coding agents that support automatic discovery.
- [Workflow validation](reviews/WORKFLOW_VALIDATION.md): review outcome and checks for these reusable instructions.

These Markdown files are invoked by the coding assistant; they are not an installed plugin or background watcher. Tools supporting `AGENTS.md` can discover the folder instructions. Other chatbots must be given the development prompt and referenced files explicitly.

The earlier feasibility notes below are retained as background for the later conversation mode. Where they differ from `goal.md`, the current goal takes precedence. In particular, Nemotron installation is not a prerequisite for the experimental release.

## Earlier conversation feasibility assessment

Browser text input -> local Python chat endpoint -> Nemotron inference server -> Japanese reply -> sentence queue -> AivisSpeech -> Tanuki audio playback and lip sync.

Use the working components in ../08_avisspeech as the starting point. That version currently speaks supplied text; it does not generate replies or transcribe microphone audio.

## Earlier proposed conversation version

- Separate web interface with chat history, Send, Stop, voice selection, and the Tanuki avatar.
- Local backend calling an OpenAI-compatible inference endpoint. Keep the inference endpoint on localhost.
- Q4_K_M GGUF model, no optional DFlash drafter initially.
- Start with a 4K-8K context, one active conversation, conversational mode enabled and thinking disabled, subject to runtime support.
- Generate short Japanese replies, split them into speech chunks, and enforce the existing speech limits per chunk: 160 characters and 45 seconds of audio.
- Speak only the final reply; exclude reasoning and tool data from speech.
- Stop should cancel generation, pending synthesis and playback.
- Keep bounded conversation history. Persistent memory and microphone transcription are later features.

## Hardware observed

On assessment, nvidia-smi reported an NVIDIA GeForce RTX 2080 Ti with 11264 MiB total video memory and 8753 MiB free. Free memory changes with running applications. System RAM could not be read using the available system query.

The memory capacity looks promising, but this is not a compatibility or speed test. The model card's software integration section lists Linux and newer GPU architectures, not Windows/Turing. A compatible Windows CUDA build of llama.cpp and a real model load/generation test are required. Do not assume NVIDIA's supplied CUDA 13 container runs on this GPU. A CPU or remote server fallback may be necessary.

## Constraints and useful applications

- The model accepts and emits text. AivisSpeech supplies speech, and Tanuki supplies animation. Microphone input requires a separate speech recognition component.
- The 4GB branding is a target workload footprint, not a fixed total memory requirement. Context, concurrency, runtime buffers, speech synthesis and rendering consume additional memory.
- Japanese dialogue is supported by the model; the current mouth shapes and voice pipeline target Japanese. Other languages need suitable voices and lip-sync work.
- Lip timing in the current AivisSpeech integration is estimated and aligned to audio, not exact phoneme timing.
- Response speed must be measured on this PC; published newer-GPU results do not predict RTX 2080 Ti performance.
- Useful for conversational companions, reminiscence prompts, museum/exhibition guides, Japanese practice and interactive characters. Document-grounded FAQ requires retrieval; app actions require implemented and validated tools.
- Answers and tool calls can be incorrect. For reminiscence use, avoid inventing a person's past and retain user control over stored conversation data.
- Local use can operate without cloud inference after downloads, provided every chosen component is local. Public hosting requires authentication, HTTPS, rate limits, and capacity planning; visitors cannot use this PC's localhost.
- The model card describes commercial and noncommercial availability under OpenMDW-1.1. Distribution must follow applicable model, engine, voice and asset terms.

## Sources

- NVIDIA release: https://research.nvidia.com/labs/nemotron/NVIDIA-Nemotron-3.5-Bolt-E4B-4GB/
- Official model card and serving examples: https://huggingface.co/nvidia/NVIDIA-Nemotron-3.5-Bolt-E4B-4GB
- Existing project: ../08_avisspeech/README.md and ../08_avisspeech/ARCHITECTURE.md

Current next milestone: finish M1. The timing core and device layer are built
and under review; the avatar clock adapter against the real renderer, and any
measurement needing a microphone, are still outstanding. Nemotron compatibility
testing belongs to the later conversation milestone.
