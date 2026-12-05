# Lip-sync experiment: a trained vowel recogniser with forced alignment (2026-12-05)

This is an experiment, not part of the study pipeline. Its results are in
[validation/mouth_live.md](../../validation/mouth_live.md) §3. It is kept so they can be reproduced.

- `gen.py` synthesises 198 Nemo clips with known timing: 9 voices × 11 texts × 2 speeds.
  - It writes `nemo_data.pkl` (about 370 MB) to the current directory.
  - Run it from a scratch directory, not inside the repository.
  - It needs VOICEVOX Nemo running.
- `fa.py` holds the features (MFCCs, energy and ±3 frames of context), the frame labels and a linear recogniser. Its Viterbi forced alignment fits the clip's known mora sequence to the recogniser's output.
- `mlp.py` is the small neural recogniser: one hidden layer of 128.
- The evaluation scripts are leave-one-voice-out on 女声2, 女声6 and 男声1, against the three-reference alignment:
  - `eval.py`: the linear recogniser;
  - `eval_mlp.py`: the neural one;
  - `ens.py`: the median of the references and the recogniser. It needs the models that `eval_mlp.py` saves.

Run from the directory that holds `nemo_data.pkl`, for example:
`python -X utf8 <repo>/experiments/lipsync_recogniser/eval_mlp.py`.
The scripts find the repository and their own modules themselves.

The figures were measured with LIPSYNC-001's mouth movement, before consonant narrowing and undershoot were added.
