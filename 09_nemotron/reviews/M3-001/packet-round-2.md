# Review packet — M3-001 round 2 (fix verification)

## Identity

- **Checkpoint:** `M3-001`, round 2: fix verification of R32-F01..F12.
- **Reviewer:** `R33`. Write the report to `reviews/M3-001/goldfish-fix-verification-R33-round-2.md`.
- **Base commit:** `bd350d1`. Nothing since it is committed.
- **Round 1:** [R32 review](goldfish-review-R32-round-1.md), NOT_READY (6 Major, 6 Minor). Fixes: [resolution.md](resolution.md).

## Scope

Fix verification only (lighter cadence). For each of F01–F06, the Majors:

1. Does the fix close the failure R32 demonstrated? Rerun R32's demonstrations where they apply (scratchpad `r32/demo.mjs`, `r32/demo_server.py`).
2. Does the new test fail when the fix is reverted?
3. Did the fix introduce a new defect, especially in prompt timing (trial.js `noteOffset` with `max(confirmed_time, e.t)`, the `onsetPending` guard), claim handling (the poll and claim liveness rules), or chunk release (refused chunks are kept; release after any finalise)?

For F07–F12, the Minors: a brief check that each fix is as described. Do not reopen the round-1 review.

The page files (`experiment/*`) were also restyled during round 1 at the developer's request. Check only that no presentation change altered behaviour. The participant view must still show no timer, transcript or condition label, and the microphone indicator must still appear when the microphone opens.

Do not open a real microphone. Headless Edge with a file as fake input is allowed (scratchpad `m013/`).

## Tests

```text
python -m unittest discover -s tests -p "test_*.py"   # 290
node --test tests/*.mjs                               # 148
python tools/make_pause_parity.py --check
```

## Snapshot

| Path | SHA-256 |
|---|---|
| `src/experiment/capture.js` | `d6b4f16945a6d13dbd8b8762deeb7c1f988dd8e79d07b4d230b25a63bd70d0a2` |
| `src/experiment/pause.js` | `e36f1f6d6a94128e59cb5dd7f641cad45ce6b7003813efd8371616e82c777fcf` (unchanged) |
| `src/experiment/runner.js` | `65c514b54e1be4fc9f4cbdb42410db242d82598453059e4586fd5d32e09f91d8` |
| `src/experiment/trial.js` | `26eca2a091e140dbb0a1633c12b9b96a5413807f4f9fa390fad6e6fa1f6b1eb6` |
| `src/experiment/upload.js` | `be6eef9db1cae6153abfc734e1cb11189ed3206524efffe4c82899faee907466` |
| `experiment/ipad.js` | `ee502e835a25bb45a2287cebe94fc835d9322d7a80b6a636b73e889eef205f18` |
| `experiment/ipad.html` | `11ae25f535aa74778d8ef7a89893f83e2785ce25079f0bf16122217b24b71447` |
| `experiment/researcher.js` | `e9c92f00314842aac6ae8c1ef07fda92edae5faaee978c7b2854cd7f2c3ba52e` |
| `experiment/researcher.html` | `6f5ea0145d48f5226e5e7e053f74cf49e0f662b4bead791282d1d171dc448eb3` |
| `tools/experiment_server.py` | `0545230c77844b6d49aca49b5664d83ba28fbdc403f99a49e6538d4f0ecec72b` |
| `session_store.py` | `74f562a59e294ffbdf6e6ed37a180373137f686a347047d39ba20b765545890f` |
| `tests/test_runner.mjs` | `7673a1a1d9a41d6e1d0c663ddf6d35798ccbac22a231fa045a75eecdbccdea1d` |
| `tests/test_experiment_server.py` | `8910a9cf457645e09a3188ff0d9c030c51bb339c392a17ef689eb48259d71257` |

These files will not change while you review.
