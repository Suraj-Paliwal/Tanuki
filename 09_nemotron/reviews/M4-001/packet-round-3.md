# Review packet — M4-001 round 3 (fix verification of R35-F01)

- **Reviewer:** `R37`. Write the report to `reviews/M4-001/goldfish-fix-verification-R37-round-3.md`.
- **Round 2:** [R35](goldfish-fix-verification-R35-round-2.md); fixes in [resolution](resolution.md) round 2.

## Scope

Only R35-F01 (Major) and whether its fix adds a defect: after any WebGL context loss, can a trial start before a page reload? Does the reload restore normal operation (one claim, one microphone stream, no stuck refusal)? Can a loss on a stale canvas (failed earlier load) fault a trial or hide the working Tanuki (R35-F03)? Brief check of R35-F02/F03. Do not reopen earlier rounds. No real microphone; headless Edge with a fake mic file is allowed (scratchpad `m4/drive_lost.mjs`, `r35/`); scratch in a new `r37/` folder, ports 8805-8809, a CDP port not 9333-9336. Other new files (`voices.py`, `tools/voice_lab.py`, `experiment/voice_lab.*`, `stimuli/`, `lib/`) are another review, out of scope.

## Snapshot

| Path | SHA-256 |
|---|---|
| `experiment/avatar_view.js` | `661830d12d948c59d301c051eca4c903ad439ddda89ab0e5a31e4eaf60a48c49` |
| `experiment/ipad.js` | `46446c8ac499a31685a5338a519c15fa2c8d5ddce571d0ebcbc01769acf13a85` |
| `src/experiment/avatar.js` | `deaee96626d53bfddb00463b0f7dafe875e6209c0341ddbdac7b753ac9b49abf` |
| `tests/test_avatar.mjs` | `33e1d3d68eda41492c71b44c4116573ca9aefa74baaaf6f7a7976699db827fd1` |

These files will not change while you review.
