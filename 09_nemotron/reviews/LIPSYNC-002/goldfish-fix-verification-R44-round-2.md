# Goldfish review — LIPSYNC-002 / fix-verification / R44 / round 2

## Provenance and scope

- **Fresh context:** yes. I am a newly spawned subagent with no development-chat history. I read `reviewers/GOLDFISH.md`, `AGENTS.md`, `reviews/LIPSYNC-002/packet-round-2.md`, the R43 round-1 review and `resolution.md`. Then I read the code and the evidence they cite.
- **Snapshot:** I checked all nine SHA-256 digests in `resolution.md` at the start and again at the end. All **matched** (`c64043c7…`, `5e784376…`, `be948016…`, `7a95030f…`, `3786e409…`, `27175c5f…`, `12f64400…`, `0d7d25ff…`, `ae1f300d…`).
  - At the start the files were committed in `da9771c`.
  - During the review HEAD moved to `46b8553` ("lipsync 2"). That commit changes only `DEVELOPMENT_STATUS.md`, `README.md`, `reviews/INDEX.md`, the round-2 packet and the resolution. No snapshot file changed, so my coverage is not stale.
- **Stage and lens:** fix-verification of R43-F01 (Major) in depth. F02–F04 got a brief check only. No other round-1 items were reopened.
- **Files inspected:**
  - `experiment/avatar_view.js` (`markMouthInterior`, `addMouthInside`, `createAvatarView`), with the diff against `5123f7f`;
  - `src/experiment/avatar.js` (`BOY_MAP`, `MorphBinding`, `uncoveredFaces`, Boy's profile);
  - `src/body.js` (rotation ranges);
  - `tools/check_mouth_inside.mjs` and `.html`;
  - `tests/test_mouth_inside.mjs`, `tests/test_lipsync_timing.py`;
  - `validation/mouth_live.md` §1, §3 and §4;
  - R43's scratch `probe.html`, `shot2.mjs` and `posesrv.py`.
- **Executed.** Scratch is in `C:\Users\suraj\AppData\Local\Temp\claude\d1191bff7cba20a3\141fdcbc-cb95-4015-9edb-c7737d17e303\scratchpad\r44`.
  - `node --test tests/*.mjs`: **167/167 pass**.
  - `pytest tests/test_lipsync_timing.py`: **12 pass**.
  - `node tools/check_mouth_inside.mjs`: **PASS**, 54 poses, 0 px over skin (it picks its own ports). Afterwards no Edge process and no `tanuki-mouth-check-*` profile was left behind.
  - My own probe `p44.html`: a static server on 8845 (`posesrv.py`, copied from R43) and Edge headless on CDP 9348 (`shot.mjs`), with `--mute-audio` and SwiftShader. It uses the real `markMouthInterior`/`addMouthInside`, `MorphBinding(BOY_MAP)` and R43's camera.
    - **Ground truth G0, independent of the helper mesh.** I matched the 251 stencil triangles back to the head by vertex position (251/251 matched) and re-indexed the head's own geometry into two material groups (gap faces green, the rest black). The head then draws itself with its own morphs, with no helper mesh and no polygon offset. G0 is exactly where the gap is front-most in the final picture.
    - **S** is the stencil region, taken from a large magenta plane under `EqualStencilFunc`. **M** is the production inside, drawn magenta.
    - Measures:
      - **leak** = S more than 2 px from G0;
      - **miss** = G0 (eroded 1 px) not in S;
      - **holes** = non-S pixels with S within 3 px both above and below.
    - Stencil variants: production (factor −1, units −4); no offset; (−2, −8); (−3, −12); (−4, −16); a positive offset (+1, +4); `LessDepth`; and the old `depthTest: false`.
    - Runs:
      - `main`: 105 poses at a 300 px close-up, ×3.2 zoom. These were closed; A at 10 openings; I, E, O and U at 6 openings each; 6 mixes; and 8 poses at each of 9 head turns, up to rx ±0.1, ry ±0.15 and rz 0.04.
      - `sweep`: A from 0.020 to 0.200 in 0.003 steps; U from 0.02 to 0.32 in 0.01 steps.
      - `tool`: the tool's own reference measured next to G0.
      - `miss`.
      - `img`: 600 px pictures for viewing.
      - Production framing at 1600 px, zoom 1.
  - **Cleanup.** I stopped my server (PID 44996). Nothing listens on 8845 or 9348. Both engines still listen (10101, 50121); I did not touch them. No microphone was used, and `tanuki-data` was not touched. The only repository file I wrote is this report.
- **NOT_RUN:**
  - anything on the iPad (Apple GPU depth format, the polygon offset's real effect, the look);
  - the full Python suite;
  - a re-render of the existing model. The change is confined to `addMouthInside`, which is built only for profiles with `mouthInterior.inside`, so it does not reach the existing model.

## My understanding

Boy's head-shell model has no mouth interior. A small copy of the "gap" faces, sharing the head's shape-key weights, marks the stencil buffer. Teeth, gums, tongue and a back wall are then drawn only where the stencil is set, ignoring depth.

R43-F01 found that the copy was not depth-tested. At partial openings, gap faces still tucked behind the upper lip therefore marked the stencil, and the teeth were drawn over the lip.

The fix depth-tests the copy (`LessEqual`, with a polygon offset of −1/−4 towards the viewer, so it wins ties with the head's own copy of the same faces). It also removes the wireframe "seams" pass, which had closed a hairline crack in the model, and adds a headless check that fails above 8 px of inside over skin.

## Verification of R43-F01: resolved

- **No inside over the lip (independent ground truth).** At the 300 px close-up, front view, across all 41 openings, vowels and mixes, production leak beyond 2 px of G0 is **0–1 px**. For comparison, the old `depthTest: false` gives 451–1,799 px at partial openings.
  - At head turns within or near BodyMotion's range (rx ±0.06, ry ±0.07, rz 0.04), production leak is **0–11 px**.
  - At turns beyond it (rx −0.1, ry 0.15), it is up to **15 px**.
  - At production framing (1600 px, zoom 1), it is 0–1 px in front and up to 15 px at rx −0.06.
  - This is a band about 1 px wide along the lip edge. In the pictures (`img.png`, `z_a01.png`), the lips frame the teeth at A 0.04–1, I, E, O and U, with no band over the upper lip.
- **The inside is never missing where the opening is in view.** miss = 0 in every pose at both framings. The inside meshes also cover the whole stencil region (0 px of S without inside).
  - With **no** offset, S equals G0 to the pixel in every pose. SwiftShader resolves the ties exactly, and the offset only adds a margin (S − G0 ≈ 100–250 px, the 1 px band).
  - A positive offset or `LessDepth` makes the stencil vanish entirely (S = 0). So the result depends on the two programs producing near-identical depths, and the −1/−4 margin is the right direction. Whether it suffices on the iPad GPU is **NOT_RUN**. I see no specific reason it would not: the slope term is implementation-independent, and Apple's float depth gives a minimum resolvable difference similar to 24-bit depth near z = 1.
- **No flicker as the mouth opens.** Over 61 steps of A and 31 of U, S and M grow monotonically with G0, with no dips or speckle.
  - The inside still switches on at the 8% threshold: A 0.032 → 0.035 goes from 0 to 585 px. It now appears inside the already visible dark gap (about 400–435 px) instead of over the lip, so this is no longer a defect of the fix. A fade-in remains an optional polish.
- **Existing model:** unaffected by construction (see NOT_RUN).
- **The new check catches the reverted defect.** Reverting to `depthTest: false` gives 905–1,462 px over skin by the tool's own measure, which fails the check. See F01 below for what it cannot catch.

## Findings

### LIPSYNC-002-R44-F01 — Minor — the check's reference is the helper mesh itself, so it cannot see leaks caused by the polygon offset

- **Location.** `tools/check_mouth_inside.html` lines 39–40 (the reference `green` is `ins.stencil` with `polygonOffsetFactor: -2, polygonOffsetUnits: -8`) and lines 59–61 (the reference is drawn with that material). The requirement is packet item 1: "Is `tools/check_mouth_inside.mjs` a sound, repeatable check, and would it catch a revert?" The resolution claims it is "R43's leak measure".
- **Evidence.** The "gap faces in view" reference is drawn from the same helper mesh as the production stencil, with **more** offset than production. Any stencil whose offset is up to −2/−8 is therefore a subset of its own reference by construction. The check can only detect a stencil that is not depth-tested.
  - Against the independent G0, at 300 px as the tool renders, at A 0.06–1, I 0.3, U 0.3 and two turns:

    | Stencil offset (factor, units) | Leak against G0 | The tool reports |
    |---|---|---|
    | −3, −12 | 30–86 px | 0–2 px (PASS) |
    | −4, −16 | 128–200 px | 0–5 px (PASS, limit 8) |

  - At 1600 px production framing, −4/−16 leaks 160–342 px against G0.
  - In the other direction, the check bounds a missing inside only through "A1 ≥ 1000 px". That catches total loss (a positive offset or `LessDepth` gives 0 px), but not a partial loss at some poses.
- **Concrete failure.** The offset is the parameter most likely to be tuned next, for example if z-fighting specks appear on the iPad GPU. Raising it to −4/−16 would draw teeth over about 1–2 px of the upper lip all along the mouth, more at turns, and the committed check would still print PASS.
- **Fix.** Draw the reference from the head's own gap faces: re-index the head geometry into two material groups, with no helper mesh and no offset, as in my `scratchpad\r44\p44.html` (`gtGeoFor`, `maskG`). Also add a "miss" bound: visible-gap pixels not covered by the stencil, for example ≤ 1% of G0.
- **Verification.** The check should still PASS on the current code (my measure: 0–1 px in front, at most 11 px at the tool's turns). It should FAIL with an offset of −4/−16 and with +1/+4.
- **Scope blocked.** None. The production stencil is correct today; this is a weakness in the regression guard.

### LIPSYNC-002-R44-F02 — Minor — removing the wireframe pass brings back a 1 px crack line through the teeth, at full あ and お too, not only "at full う"

- **Location.** `experiment/avatar_view.js`: the seams pass was removed (diff against `5123f7f`). The statement at `validation/mouth_live.md` §1 reads "A hairline crack … can still show as a faint line at full う".
- **Evidence.**
  - In 600 px close-ups, which magnify the mouth about as much as a full-height iPad canvas does, a grey 1 px line runs from the upper lip down across a front-left upper tooth and the dark cavity to the tongue:
    - at **A 1** (`scratchpad\r44\z_a1.png`);
    - at **O 1** (`z_o1.png`, crossing the second tooth from the left);
    - faintly as dots at A 0.1 (`z_a01.png`).
  - The holes measure gives 36 px at A 1 and 79 px at A 1 with a 0.07 turn at 1600 px production framing, and 47–65 px at A 1, O 1 and U 1 in the 600 px close-up.
  - The line is the model's crack (it is also visible with the inside hidden). The stencil, now depth-tested, correctly does not mark it, so whatever lies behind the head surface shows through.
  - This is a known trade-off: the wireframe leaked through the lip. But the record limits the line to full う, while it shows at full あ, the most common wide opening, and at お.
- **Fix.** At minimum, correct the record: visible at full あ, お and う, crossing an upper tooth. Preferably, close the crack in the helper copy only, so the depth-tested stencil covers it, since the geometry behind the crack is deeper. For example:
  - merge the copy's vertices by position before building `gap`;
  - or add a thin filler strip along the crack.

  Avoid the old wireframe.
- **Verification.** Holes in S at A 1, O 1 and U 1 drop to about 0. Leak against G0 stays ≤ 2 px. A visual check at 600 px close-up.
- **Scope blocked.** None. It is cosmetic, but it is in the "natural mouth" the researcher will judge on the iPad.

### F02–F04 (brief check)

- **R43-F02:** fixed.
  - `stencil.morphTargetDictionary = undefined`. `MorphBinding` (`avatar.js` 81–82) binds only meshes that have a dictionary.
  - The test `a MorphBinding made after the inside drives each shape once` exists and passes.
  - My probe built the binding before the inside, so it is not affected either way.
- **R43-F03:** fixed in the record and the comment:
  - the U scale is now stated as a visual choice, with the correct numbers;
  - the techniques table compares each run "on the same clips", with "0.00–0.03 above references";
  - the undershoot effect is stated as "meant to … has not been measured";
  - the prototype is archived in `experiments/lipsync_recogniser/`.
- **R43-F04:** addressed.
  - Five Node tests run on a synthetic head, including `depthTest === true`, which fails on the F01 revert.
  - `test_which_consonants_narrow_the_mouth` covers y, w, h, the 0.015 s guard and m.
  - The undershoot assertion is still partly formula-based. That is acceptable for a Minor.

### Observations (no finding)

- The faces that O and U uncover lie partly outside the stencil, which is built from A,E,I (`uncoveredFaces`: O 188 of 323 faces, U 55 of 158). In the お pictures, the dark upper-corner patches R40 noted remain. This predates the fix and was not opened here.

## Open research decisions / evidence gaps

The look of the depth-tested inside, the polygon offset's behaviour and the crack line on the iPad GPU and screen are not yet seen. This gates the researcher's "natural mouth" acceptance, not synthetic development.

## Verdict

**PASS_FOR_SCOPE**

R43-F01 is resolved. Against a ground truth independent of the helper mesh, the inside is drawn over skin by 0–1 px in front views and at most 15 px at turns at or beyond BodyMotion's range. It is never missing where the opening is in view, and it grows smoothly with the opening. Its switch-on at 8% now happens inside the visible gap.

Two Minors remain:
- F01: the committed check is blind to offset-induced leaks;
- F02: the restored crack line, which the record understates.

R43's F02–F04 are fixed.

This verdict covers only the nine files at the resolution's digests. It is not an iPad result, a participant-use approval or a performance guarantee.
