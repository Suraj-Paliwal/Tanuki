# Review packet — E2E-001 (draft materials, story-draft scoring, mouth and speed follow-ups)

- **Reviewer:** `R55`. Report: `reviews/E2E-001/goldfish-review-R55-round-1.md`.
- **Context:**
  - The researcher asked for a full end-to-end system built from `ui/ux.md` and `STORY_COMPLETION_AND_EVALUATION_DRAFT.md`.
  - Decisions on 2026-12-06:
    - load P00/S07–S09 and the candidate rating wording **as marked drafts**;
    - camera: full (preview + saved video), which comes in a later chunk;
    - recording periods: trials + practice; ratings are typed.
  - Earlier the same day, after the iPad look:
    - Boy's 3D teeth were removed (tongue only);
    - every voice's default speed was matched to morioki at 0.9×.
  - `goal.md` §3, §6, §8 and §14 (research-owned decisions) still apply.

## Scope

0. **Follow-ups.**
   - `experiment/avatar_view.js` `addMouthInside`: are the teeth optional and the renderOrder still right?
   - `src/experiment/avatar.js`: the boy profile has teeth: null.
   - `voices.py`: `default_speeds` and the `catalog` speed precedence.
   - `tools/match_speaking_rate.py`: is the rate method sound (pause removal, refinement, rounding)?
   - `config/voice_speeds.json`.
   - `validation/mouth_live.md`, `validation/ui_break_ipad.md`: do the records overstate the evidence?
1. **Materials.**
   - `stimuli/source/texts.json`: do the stories match the draft document exactly? Are they marked draft? Do the examples align with units?
   - `config/ratings.json`: wording as in the draft; status "draft".
   - The researcher page's draft warning.
   - `tools/check_materials.py`: the 15% flag, trailing silence, clipping, the stale-text check, never overwriting.
2. **Scoring** (`scoring.py`).
   - Per-unit `wrong` / `unscorable` / `boundary_uncertain` validation.
   - The `prefix_credit` rule.
   - `set_accounting` (retained / lost / net).
   - The live cutoff (committed candidate's deadline).
   - between-cutoff-and-sound, repetitions, corrections.
   - Unscorable → not scored, never 0.
   - The min_trials default changed to 2.
   - `double_scoring_subset`; `scorer_agreement` 2×2 and trial differences.
   - Check against the draft's hand-worked examples and rules 1–6. Does anything contradict FIXED_RULES, or the earlier fixes R45–R52?
3. **Export** (`tools/export_results.py`).
   - The new attempts.csv columns, `annotations.csv`, reference_cuts set columns.
   - The sensitivity analysis.
   - Still never overwrites and never writes into the repo?
4. **Scoring page** (`score_core.js`, `score.js`, `score.html`, `score_api.py`).
   - Mark wrong, unscorable, boundary unsure.
   - Examples shown with `textContent` (XSS).
   - The double-score badge.
   - `tools/select_double_scoring.py`: written once, study sessions only.
5. **Tests:**
   - `tests/test_scoring.py` (StoryDraftScoringTest, and the module-level min-1 setup for the old fixtures: is that sound?);
   - `test_check_materials.py`, `test_score_core.mjs`, `test_ratings.py`, `test_voices.py`, `test_mouth_inside.mjs`.
   - Would a revert be caught?

## Rules

- Inspect and report only.
- Scratch goes in a new `r55/` folder of the session scratchpad: `C:\Users\suraj\AppData\Local\Temp\claude\d1191bff7cba20a3\141fdcbc-cb95-4015-9edb-c7737d17e303\scratchpad\r55`.
- Ports 8875–8879 and CDP 9355 if you need a browser. Any headless browser must run with `--mute-audio` and no microphone. Stop everything you start.
- `C:\Users\suraj\tanuki-data` is read only. Do not start voice engines.
- Severity:
  - **Blocker/Major:** wrong results, data loss, overstated evidence, a broken rule.
  - **Minor:** clarity.
- Report each finding with: file:line, a failure scenario and a suggested fix.

## Snapshot

| Path | SHA-256 |
|---|---|
| `stimuli/source/texts.json` | `dc27efa5cc98645d246af34094097a2adbd73ffd47e3613c62516a2795e335a6` |
| `config/ratings.json` | `f835d6b8a554926df9f65eab11f010abda0fb33b9fba6329a2a06e784dd4aa5b` |
| `experiment/researcher.js` | `8aeb8baa62a5ef486eea28e5d095216f8400686830d46e4104de14b6f247d19d` |
| `tools/check_materials.py` | `9b4624ce9476061463cb7cd47e2ddabaebc4bd4e5fcea3f2017941a44a8bacc5` |
| `scoring.py` | `1bc567c5fbe87feec670ab92f87a14f6821b45d74b9c1c89cd1773002b45e86b` |
| `analyse_reference.py` | `a13b591e4ffd819bc25c3de7016025d0e527301683c229a3be7d418a63af4d79` |
| `tools/export_results.py` | `3a0f43376c1055d392db17d30d1706f4b1453a6b507892422bb41b2039ba616f` |
| `score_api.py` | `1dd486b93b97636212534ebbfc4a999c0a4c6b7993513e67851c4722abb131d5` |
| `experiment/score.js` | `713bb586236de4218179fe161c824a8a016f87405bfb11c33c39533d8c7af6f4` |
| `experiment/score_core.js` | `8255c013f577d3bab80ed6245930e1b6698366849ae6d0d3208bff87b6fd2b73` |
| `experiment/score.html` | `c1935ada6bef63c9b358c5f49e225c96c0675b8bba13b3bdd205b9c564a49eb1` |
| `tools/select_double_scoring.py` | `f914fa552d2cccb8a7f0b22dd140ea0fbd4f17a3af51f0bf1195fe0a5b14208e` |
| `experiment/avatar_view.js` | `ec52974c64767d7355908b6ca7ff868bbed20ff39cd726b54fbd5963c8546845` |
| `src/experiment/avatar.js` | `7408a67eeb638e481f5b712d0cfecd2edeab97e4aa9954ab0962213b90cd1a20` |
| `voices.py` | `fe40a1e304f0f797ac78e0bcf415cdc599a3a6bb6321b5f3d45d0225d0fed640` |
| `tools/match_speaking_rate.py` | `6f47de6a0a5d11b05993757317434dcd669f7499d4d70d0138a2f3be0f79fb5d` |
| `config/voice_speeds.json` | `6e9349fe4e060c1239e440c57d15bcfee4df45a34e80e128daed22d14bcef08a` |
