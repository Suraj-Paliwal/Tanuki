# Goldfish review — LIPSYNC-002 / focused (critic + readiness) / R43 / round 1

## Provenance and scope

- **Fresh context:** yes. I am a newly spawned subagent with no development-chat history. I read `reviewers/GOLDFISH.md`, `AGENTS.md`, the packet, the record, the code and the cited evidence. I saw no other reviewer's verdict for this checkpoint.
- **Snapshot:** packet `reviews/LIPSYNC-002/packet.md`. I checked all six SHA-256 digests at the start and again at the end, and every one **matched** (`e275d84d…`, `15df16ed…`, `be948016…`, `27175c5f…`, `6b6eb2ed…`, `797ac77d…`). `experiment/avatar_view.js` is identical to HEAD `5123f7f`. The other five files are uncommitted or untracked working-tree files. `git status` was the same at the start and the end.
- **Stage and lenses:** focused review of the four packet items: the stencil-masked 3D mouth inside; mouth movement (`events`, `BOY_MAP`); tests; and the accuracy of the record.
- **Files inspected:** `experiment/avatar_view.js`; `src/experiment/avatar.js`; `src/tanuki-lipsync.js` (update, normalisation, sampling); `src/body.js` (rotation ranges); `lipsync_timing.py`; `voices.py` (`make_track`, `verify_track`); `lib/jp_lipsync.py` (`tracks`); `tools/check_lipsync_timing.py`; both changed tests; `validation/mouth_live.md`; plus `goal.md` §5, `validation/experiment_ipad.md` and `validation/ipad_bench.md` for the cited facts; and the glTF structure of `model/boy/tanuki_boy.gltf`.
- **Executed.** All scratch work is in `C:\Users\suraj\AppData\Local\Temp\claude\d1191bff7cba20a3\141fdcbc-cb95-4015-9edb-c7737d17e303\scratchpad\r43`:
  - `node --test tests/*.mjs`: 162/162 pass. `pytest tests/test_lipsync_timing.py tests/test_voices.py`: 22 pass. The full 324-test Python suite was **NOT_RUN**.
  - **Headless render probe** (`probe.html`, `exist.html`, `shot2.mjs`). The HTTP server ran on 8840 and Edge headless on CDP 9347, using `--mute-audio` and SwiftShader. The probe calls the real `markMouthInterior`/`addMouthInside`, uses `MorphBinding(BOY_MAP)` and the same lights and camera position as `createAvatarView`. For each pose it renders:
    - (a) the production picture;
    - (b) the same picture with the inside hidden;
    - (c) a **leak map**: inside pixels (drawn magenta) that lie more than 2 px from any pixel where the gap faces are front-most under normal depth testing.
  - **Existing model:** rendered with `stencil: false` and with `stencil: true`, and the pixels compared. Both models were also run through `createAvatarView`.
  - **Python, against the running engines** (Nemo 50121, AivisSpeech 10101; used, not stopped):
    - `decomp.py`: an ablation of the shape-agreement drop on 8 Nemo clips;
    - `partial.py`: the share of partially open frames in real tracks;
    - `vt.py`: `verify_track` on fumifumi and morioki with three references.
  - Every process I started (the HTTP server, Edge, node, python) has been stopped. I confirmed that nothing listens on 8840 or 9347 and that both engines still answer. No microphone was used, and `tanuki-data` was not touched.
- **NOT_RUN:** anything on the iPad (GPU cost, real look); the full Python suite; `tools/check_lipsync_timing.py` in full (50 clips); the recogniser prototype (it is not in the repository).

## My understanding

Boy's head-shell model has no mouth interior. LIPSYNC-002 copies the "gap" faces into a small mesh that shares the head's shape-key weights and draws it into the stencil buffer, colour off and depth test off, together with a wireframe copy that closes hairline cracks. It then draws a cavity wall, a tongue, gums and teeth with `EqualStencilFunc` and depth test off, in render orders 2–7. The intent is that they appear only inside the open gap, framed by the lips, and only when the mouth is more than 8% of `fullAt` open. Upper teeth follow the middle of the upper lip and the lower jaw follows the lower lip. Separately, the viseme events now:
- narrow the mouth at most consonants (to 0.4 of the coming vowel);
- undershoot short vowels;
- halve devoiced vowels.

Boy's お and う shapes are scaled to 0.7 and 0.8. Timing is unchanged. The record attributes the drop in shape agreement to more frames near the metric's 0.3 threshold.

## Findings

### LIPSYNC-002-R43-F01 — Major — the teeth and gums are drawn over the upper lip whenever the mouth is partly open

- **Location and requirement.** `experiment/avatar_view.js` 212–222: the stencil gap mesh has `depthTest: false`. The comment justifies this with "the gap is the uncovered part of the mouth, so in the front view nothing else lies over it". Also 308–312: show when `open > 0.08`. The requirement is packet item 1 ("Can the inside ever show outside the open mouth?"). The docstring (179–186) and the record (§1: "the inside is drawn only there, so the lips always frame it") both claim it cannot.
- **Evidence.** The gap faces were chosen as those uncovered at **full** "A,E,I". At partial weights, many of them are still tucked behind the upper-lip skin. With the depth test off, their projection still marks the stencil, so the teeth and gums are painted over visible lip skin. My leak-map numbers are inside pixels that are not near any visible gap pixel, in a full-frame render at 1600 px, cropped:

  | Pose | Inside pixels | Visible gap pixels | Inside drawn over skin |
  |---|---|---|---|
  | A 0.04 | 7424 | 1734 | **4830** |
  | A 0.1 | 8289 | 2979 | 4470 |
  | A 0.2 | 9754 | 5035 | 3907 |
  | A 0.3 | 11223 | 7108 | 3332 |
  | I 0.3 / U 0.3 / O 0.3 | 9774 / 7552 / 8379 | 4903 / 3678 / 5190 | 4050 / 3122 / 2501 |
  | A 1 (full) | 21967 | 21295 | 161 |

  The images confirm it (`scratchpad\r43\probe3.png`, with three panels per pose: production, inside hidden, leak in cyan):
  - At A 0.04 the head alone shows a hairline dark mouth line.
  - With the inside on, a full row of upper teeth and pink gums appears, under a hard, straight, horizontal top edge cutting across the upper lip, with black wedges towards the corners.
  - At channel 0.03 nothing is drawn. At 0.04 the full band appears, so the band pops on at the 8% threshold.
  - A forward nod makes it worse (rx +0.06: A 1 leak 161 → 2650 px). That angle is somewhat beyond BodyMotion's normal forward range of about +0.04, so the nod is secondary.
- **Why it matters now.** The new movement in this same checkpoint (consonant narrowing to 0.4·w, undershoot, the loudness gate) makes partial openings the common state. In engine-timed tracks of 8 real Nemo clips (`partial.py`), among frames where the inside is shown:
  - frames with the strongest channel below 0.4 rose from **8% to 25%** (old events → new);
  - frames below 0.7 rose from **29% to 60%**.

  So on most speaking frames the participant sees teeth and gums overlapping the upper lip, flashing on at every syllable onset. This is the "natural mouth" the researcher asked for (record §1), and the displayed Tanuki is part of every condition. The record's headless check looked only at full poses (closed, A, E, I, O, U), so it could not catch this.
- **Proposed fix.** Make the stencil respect what is actually visible at the current weights. Options:
  - depth-test the gap mesh against the head (`depthTest: true`, `depthFunc: LessEqualDepth`, with a polygon offset towards the camera) and handle the edge-on fold lines separately, for example with the existing wireframe pass or a slightly larger offset;
  - or clip the inside to the current lip line: clipping planes that move with the `hi`/`lo` vertices, or a band per vertical slice;
  - or scale the visible teeth height with the opening.

  Also reconsider the abrupt 0.032 switch, for example by fading in.
- **Verification.** Commit a repeatable headless leak check (like `probe.html`). Require near-zero "inside over skin" pixels for A, E, I, O and U at 0.04, 0.1, 0.2, 0.3 and 0.4, with mixes and BodyMotion's extreme rotations. Then do an iPad look at partial openings, not only full poses.
- **Scope blocked.** The claim that the 3D mouth inside is ready for the iPad look as a "natural mouth". The movement and timing changes are not blocked.

### LIPSYNC-002-R43-F02 — Minor — the stencil meshes look like morph meshes, so a later `MorphBinding` triples every mouth weight

- **Location.** `avatar_view.js` 218–219 and 227–228: `stencil` and `seams` get the head's `morphTargetInfluences` (the **same array**) and `morphTargetDictionary`. `MorphBinding` (`src/experiment/avatar.js`) binds every descendant that has both. `createAvatarView` happens to build `MappedLipSync` (375) before `markMouthInterior` (376), with no comment or test pinning that order.
- **Evidence and failure case.** In my first probe I built `MorphBinding(model, BOY_MAP)` after `markMouthInterior`. The binding then had three slots per channel writing into one array. A 0.4, A 0.7 and A 1 rendered identically (2446 inside pixels each, versus 1467/1942/2446 with the correct order), because 0.4 × 3 is clamped to 1.

  Any refactor that swaps lines 375–376 is affected. So is any later code that rebinds, re-creates the lip-sync, or traverses for morph meshes after the inside exists: the mouth then opens up to three times too far, with no error.
- **Fix.** Do not set `morphTargetDictionary` on the stencil and seams meshes; three r169 needs only the influences and the geometry's morph attributes to render. Alternatively, tag them (`userData`) and skip them in `MorphBinding`. Add a test that the binding is unchanged after the inside is added, or that applying A 0.4 gives an influence of 0.4.
- **Scope blocked.** None now; the production order is correct.

### LIPSYNC-002-R43-F03 — Minor — inaccurate or unsupported statements in the record and the code comment

1. **お/う rationale contradicts its own numbers.** Record §2 item 4 and the comment at `avatar.js` 35–37 say "Boy's お and う opened wider than his あ … 0.089 and 0.057 against 0.081". う's gap (0.057) is **smaller** than あ's (0.081). I measured the same gaps at the chosen middle vertices: A,E,I 0.0808, O 0.0892, U 0.0572 (closed gap subtracted).

   So the stated reason covers only お. The U scale of 0.8 is an unexplained visual change, and the test (`BOY_MAP.O.O < BOY_MAP.U.U`) only asserts that choice. Fix the wording, or give the real reason for U (or leave U at 1).
2. **Techniques table (§3).**
   - "Combining the two gained at most 0.03" sits next to a table where the combined range (0.76–0.85) is **below** references alone (0.83–0.89).
   - The table's "current" reference figure (0.83–0.89) and §5's 0.76 are not reconciled. The table does not say which event dynamics, texts or metric it used.
   - The prototype is not archived, so none of these numbers can be reproduced.

   State the dynamics version and clip set, explain or correct the "gained" sentence, and mark the figures as unreproducible prototype results, or archive the script outside participant data.
3. **"The undershoot above keeps short vowels small, so they do not flicker" (§4).** This is untested; no frame-level check is cited. Mark it as expected, not shown.
4. **§1 overstates.** "The lips always frame it" and "The closed mouth is unchanged" hold only below 3.2% and at full opening; see F01.

- **Verification.** Re-read the record against the measurements.

### LIPSYNC-002-R43-F04 — Minor — the changed behaviour lacks behavioural tests; the headless check is not repeatable

- **Location.** `tests/test_avatar.mjs` and `tests/test_lipsync_timing.py`; the record's "Checked headless".
- **Evidence.**
  1. No repository test covers `addMouthInside` or the inside parts of `markMouthInterior`: the 8% switch, the `lo`/`hi` choice, the jaw following, the sliver rule, or the binding-order hazard (F02).
  2. The headless harness lives only in the session scratchpad, has no assertions and only looked at full poses, which is why F01 went unnoticed.
  3. "Node cannot import" is only partly true. `node -e "import('./vendor/three/three.module.js')"` works (three r169; I built a `SphereGeometry` in Node). With a resolve hook for the bare `three` specifier, or by moving the geometry-only logic into a pure module, most of this can be tested in Node against a synthetic head mesh.
  4. In Python, the narrowing tests check one consonant (k). They do not cover the exclusions: glides and h (`NO_NARROWING`), the `tv - t0 > 0.02` guard, and bilabials winning over narrowing. The undershoot test recomputes the implementation formula rather than checking a property, for example monotonic in vowel length, 1.0 at ≥ `FULL_S`, and never above 1.
- **Fix.** Add Node tests for the non-GL parts and for the binding order, and a committed headless leak check with a numeric bound (see F01). Add Python cases for y, w, h and short consonants.
- **Scope blocked.** None by itself.

### Checked and found sound (no finding)

- **Stencil plumbing.**
  - The renderer clears stencil each frame (`autoClear`).
  - Render order is head (0) → stencil and seams (1) → cavity (2) → tongue, gums, teeth (3–7); all are opaque, all `groupOrder` 0.
  - Boy's glTF has one opaque, double-sided material, no skins and no transparent objects, so nothing is drawn after the inside.
  - The stencil material properties are valid r169 API. There are no shader or compile errors headless. No new GLSL was added in this checkpoint.
- **Existing model is unaffected.** With `stencil: true` against `stencil: false`, the pixels are **identical** (0 differing bytes at 400 px). `createAvatarView('existing')` runs without errors (549,384 triangles, 0 mouth-interior faces).
- **Cost.**
  - Measured 558,027 − 548,608 = **9,419** extra triangles when open (the claim of about 9,400 is correct), 0 when closed.
  - `interior.update` costs about **1 µs** per call.
  - Per-frame garbage is negligible.
  - `Box3.setFromObject` is unchanged by the inside, so framing is not affected.
  - No new disposal path. The view has no `dispose` at all, which predates this checkpoint.
- **Traversal fix.** Meshes are collected before the inside is attached, so only one inside is built. Correct.
- **Sliver rule.**
  - 7 faces are added (251 versus 244).
  - Their projection is at most about 143 px in an 800 px close-up across A, E, I, O and U.
  - They are mostly front-most when drawn.
  - This is harmless in effect, though heuristic (it uses only shape 0 at full weight).
- **Events.** My re-implementation equals `lt.events` on the real timelines. In every track built (8 Nemo clips × engine and reference timing, plus 4 AivisSpeech clips), all keys lie in [0, 1]. The times are sorted. The driver clamps each channel and renormalises when the channel sum exceeds 1, and the linear crossfades keep the sum ≤ max(w).
- **`verify_track` still holds.**
  - fumifumi instruction: ok, r = 0.409 (the record says 0.416; within synthesis variation; threshold 0.35);
  - fumifumi encouragement: 0.501;
  - morioki: 0.677 and 0.726.
  - All have no problems and 0 open frames in silence.
- **Why agreement fell (§5).** The ablation on 8 Nemo clips (女声2, 男声1; 4 texts) supports the record. Median agreement:

  | Variant | Reference vs truth | Engine vs truth | Reference vs gated truth |
  |---|---|---|---|
  | Old events | 0.791 | 0.937 | 0.838 |
  | New events | 0.738 | 0.926 | 0.780 |
  | New, without narrowing | 0.787 | — | — |
  | New, without undershoot | 0.775 | — | — |

  - Removing the narrowing alone restores reference agreement to 0.787.
  - The drop lies in the timing-sensitive comparison (0.838 → 0.780, both sides gated); the loudness gate alone (0.937 → 0.926) accounts for only a small part.
  - One nuance: the engine row's small drop comes from the gate, not from timing error.
- **Cited facts that check out:**
  - BT.1359 thresholds (+45 / −125 ms);
  - `goal.md` §5 requires a loudspeaker, no headphones;
  - tone-only leakage test (`experiment_ipad.md`);
  - 36 ms iPad frame interval (`experiment_ipad.md`: p50 35–36 ms).

## Open research decisions / evidence gaps

- What the 3D mouth looks like at partial openings on the iPad, and its GPU cost there. Both are not yet seen. This gates the researcher's "natural mouth" acceptance, after F01 is fixed.
- The recogniser's accuracy on AivisSpeech voices, and any live-speech pipeline. Both are declared as not shown. This gates the later conversation mode, not the prerecorded experiment.
- The visual choice of the U scale (F03-1) is Boy's or the researcher's call.

## Verdict

**NOT_READY**

The movement and timing changes, `verify_track`, the existing-model renderer, the cost and the stencil plumbing are sound within the reviewed scope. However, the central claim of item 1, that the inside shows only through the open mouth, is false at the partial openings the new movement makes common (F01, Major). Fix F01 and add a repeatable leak check before the iPad look. F02–F04 are Minor. This verdict covers only the six files at the digests above. It is not an iPad result, a participant-use approval or a performance guarantee.
