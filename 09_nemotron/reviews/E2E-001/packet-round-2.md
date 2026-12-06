# Fix verification packet — E2E-001 round 2 (R56)

- **Reviewer:** `R56`. Report: `reviews/E2E-001/goldfish-fix-verification-R56-round-2.md`.
- **What to read:** the original report `goldfish-review-R55-round-1.md` and the resolution `resolution.md`.

## Scope

Verify only the three Majors, and that their fixes broke nothing nearby:
- **F01:** `tools/check_materials.py` on a manifest shaped as `voices.synthesize` writes it.
- **F02:** the `unresolved` flag:
  - `scoring.check_sheet`;
  - `prefix_credited`;
  - `set_accounting`;
  - the reference-cut set columns.
- **F03:** rule 4 consistency:
  - in `scoring.score_attempt`;
  - on the scoring page (`score_core.js` `ruleFourProblems` and `buildSheet`; `score.js` Mark wrong and the unresolved box).

Glance at the Minor fixes only where they touch these.

## Rules

As in round 1:
- Inspect and report only.
- Scratch goes in `...\scratchpad\r56`.
- Ports 8880–8884 and CDP 9356. Any browser runs with `--mute-audio` and no microphone.
- `C:\Users\suraj\tanuki-data` is read only. Do not start voice engines.

## Snapshot

| Path | SHA-256 |
|---|---|
| `tools/check_materials.py` | `0e8ccc3be3daf6ed5323a98ab5b2c76688196a51c8a17f8c8044ccef8349d2a5` |
| `scoring.py` | `3a0b6cb4a0c5275a4f20f405c2cf2d047497bfc975e69e8f01c130f4e4020c0b` |
| `tools/export_results.py` | `b565556942ad96b9100a577fbedaed5dae2680d4b35c89a4cafe1cc0f1c22dc5` |
| `experiment/score_core.js` | `1303e3c1660b9d704ab35f05bacec0feb0e6aa45a73ea511a2b24e4e2450ce2c` |
| `experiment/score.js` | `ad9d7e874c4439739fec66b321d9cf5e513b614063aa1bce672fef01bc504967` |
| `experiment/score.html` | `61b97e169ecbcdc329352068ed1c6506d2a92a52d9b51241b9fc4a87135d065d` |
| `score_api.py` | `4be377cf3b117ce9c7cffd783b405fedc3f4dacdad8d1866dcc84f2bba07fe81` |
| `tests/test_scoring.py` | `062a1449b19cc803873c0630b6d3ce30bd1be7f57ec03f8ce96f7162105e73f8` |
| `tests/test_check_materials.py` | `e6b8e376eed1dbafe3e65413c5a985bb53f0fec93cd6ddd61e7d7e3f48bc097e` |
| `tests/test_score_core.mjs` | `1c7f6331c5cf6ec816a281e898a77bde7f391d022c08902f229a1b9494a84b7a` |
