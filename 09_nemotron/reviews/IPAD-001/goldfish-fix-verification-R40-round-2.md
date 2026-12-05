# Goldfish review — IPAD-001 / fix-verification / R40 / round 2

## Provenance and scope
- Fresh context: yes. A new subagent with no development-chat history. It read `reviewers/GOLDFISH.md`, `AGENTS.md`, `packet-round-2.md`, `goldfish-review-R39-round-1.md` and `resolution.md`.
- Snapshot: all 5 SHA-256 values in the resolution matched at the start and again at the end (`src/experiment/avatar.js` 5788e73c…, `experiment/avatar_view.js` ec9d7fae…, `experiment/ipad.js` 362eda5b…, `tests/test_avatar.mjs` e267e8a5…, `validation/experiment_ipad.md` 0647701f…). Base commit `c6cb294` plus uncommitted working-tree changes. Status: **unchanged**.
- Stage: fix-verification of R39-F01 (Major), plus a brief check of the Minors F02–F04, as the round-2 packet asks. No other round-1 items were reopened.
- Files inspected:
  - `src/experiment/avatar.js` (`BOY_MAP`, `AVATARS.boy.mouthInterior`).
  - `experiment/avatar_view.js` (`markMouthInterior`, the render loop).
  - `tests/test_avatar.mjs` (diff).
  - `experiment/ipad.js` (`openDb`, `boot`).
  - `validation/experiment_ipad.md` (problems 1, 2 and 5).
- Executed. Scratch folder: `C:\Users\suraj\AppData\Local\Temp\claude\d1191bff7cba20a3\141fdcbc-cb95-4015-9edb-c7737d17e303\scratchpad\r40\`.
  - `node --test tests/test_avatar.mjs`: 13 of 13 pass. `node --test tests/*.mjs`: 161 of 161 pass.
  - The render harness was copied from R39 into `r40/` (`serve.py` on 127.0.0.1:8825, `r40.html`, `drive.mjs`/`drive2.mjs`). It ran in headless Edge 157 (`--headless=new --mute-audio`, CDP 9344, SwiftShader). It loads Boy's model from the repo with the real `GLTFLoader`, `MappedLipSync`, `avatarProfile('boy')` and `markMouthInterior`.
  - Poses rendered in two framings (close-up `close-*.png` and wider `face-*.png`): closed, A, E, I, O, U, I=0.5 and I=0.2.
  - Diagnostic variants made by overriding the `mouthOpen` uniform, so no repo file was changed:
    - I with only the `CDGKNSTXYZ` mask (`I_cdgOnly`);
    - I with only the `A,E,I` mask (`I_aeiOnly`);
    - I with no mask (`I_none`);
    - E with only the `A,E,I` mask;
    - closed with both masks forced on.
  - Pixel diffs between the poses: `diff.py` writes `close-diff-*.png` and `zoom-*.png`.
  - `r40/faces40.mjs` (Node) runs `uncoveredFaces` on the raw glTF for both mask shapes and lists the faces marked only by `CDGKNSTXYZ`.
  - Revert checks were run on scratch copies (`r40/rev-*`) of `src/*.js`, `src/experiment/avatar.js` and `tests/test_avatar.mjs`, with only the `targets` literal changed.
  - Every Edge and python process I started was stopped. Nothing is listening on 8825–8829 or 9344. No microphone was opened. The voice engines and `tanuki-data` were not touched.
- NOT_RUN:
  - The Python suite.
  - Anything on the iPad or in Safari.
  - A stub-IndexedDB test of `openDb`. It was inspected only.
  - The real `createAvatarView` page. The harness uses its own lighting and no tone mapping.

## My understanding
Boy's model has no mouth interior, so an open mouth shows grey, stretched lip skin. At load, the viewer marks, for each listed shape key, the faces that the shape turns towards the viewer. The marks are stored in a per-vertex `vec3` mask with one component per shape. Each frame, it darkens each mask by how far that shape's listed lip-sync channels are open, and reaches full darkness at 40%. R39-F01 found that い drives only `CDGKNSTXYZ`, which had no darkening. The fix adds a `CDGKNSTXYZ` mask driven by I and E, and lets I (and U) also drive the `A,E,I` mask. A closed mouth must stay unchanged, and no skin outside the gap should darken.

## F01 verification
- **Fixed for the mouth gap.** `close-I.png` (I=1) shows the same dark maroon interior as A and E. O and U are also dark. `I_none` reproduces R39's grey mouth.
- **Closed is unchanged.** With every channel at 0, `mouthOpen` = (0,0,0) and `mix(x, tint, 0) = x`. `closed` vs `closed_forced` shows the mask is the only path that changes those pixels.
- **Per-frame update:** it is cheap and correct. There are two shapes, and each takes the max over at most five channels, clamped. It is called after `lips.update` and before render, so the display is still a pure function of `lips.current`.
- Most of the I fix comes from the `A,E,I` mask:
  - `I_aeiOnly` is almost identical to the shipped I render. Only 208 mouth-corner pixels differ, and grey corner slivers remain in both.
  - `I_cdgOnly` leaves large grey vertical bands, which are the "two grey patches" the resolution mentions.
- **Revert checks** (scratch copies):

  | `targets` | Test result |
  |---|---|
  | original `{ 'A,E,I': [A,E,O,U] }` | **fails** ("I darkens some mask") |
  | `CDGKNSTXYZ: ['I']` (E removed) | **fails** ("E opens CDGKNSTXYZ") |
  | `{ 'A,E,I': [A,I,U,E,O] }`, no `CDGKNSTXYZ` mask | passes. Visually acceptable (`I_aeiOnly`). |
  | `{ 'A,E,I': [A,U,E,O], CDGKNSTXYZ: [I,E] }` (I removed from `A,E,I`) | **passes**, yet renders the grey bands (`I_cdgOnly`) |

  A full revert is caught. A partial revert of the part that actually fixes the defect is not (F02 below).

## Findings

### IPAD-001-R40-F01 — Minor — the new `CDGKNSTXYZ` mask darkens a thin streak on one cheek at E and I
- **Location:** `src/experiment/avatar.js` `AVATARS.boy.mouthInterior.targets` (`CDGKNSTXYZ: ['I', 'E']`). The mask is built by `markMouthInterior` in `experiment/avatar_view.js`.
- **Requirement:** packet item 1 asks whether cheek or lip skin darkens at E or I. Fix 5 should darken only the mouth gap.
- **Evidence:**
  - The code marks 113 faces for `CDGKNSTXYZ`. 5 of them are not in the `A,E,I` mask: faces 518145, 519307, 524925, 534423 and 548172 (`faces40.mjs`).
  - Two of these, 518145 and 519307, have centroids at model y ≈ 0.42–0.43. That is well above the mouth (y ≈ 0.30–0.36), on the viewer's left between the nose and the eye patch. They have no mirror-image counterparts.
  - Pixel diffs:
    - `close-E` vs `close-E_aeiOnly`: 103 changed pixels above the mouth. Mean colour goes from (249,232,208) to (152,133,123), with a maximum delta of 182.
    - `close-I` vs `close-I_none`: 133 such pixels.
    - `close-I` vs `close-I_cdgOnly`: 0 above the mouth, so the streak comes from the `CDGKNSTXYZ` mask.
  - `zoom-cheek.png` and `zoom-face-I.png` show a dark, one-sided, scratch-like line about 1–2 px wide. It is visible in the wider framing as well as in the close-up. It appears whenever E or I is open, including in E-heavy speech.
  - It is the same in every condition, so research symmetry is not affected. It is a visible display artefact on a Japanese vowel that occurs often.
- **Proposed fix:** either
  - drop the `CDGKNSTXYZ` mask. `I_aeiOnly` shows the `A,E,I` mask with I already darkens the gap, apart from the same corner slivers that A has. Or:
  - keep it, but only for faces near the `A,E,I` mask, for example within its bounding box or adjacent to it.
- **Verification:** re-render E and I and diff against the `A,E,I`-only variant above y = 330 in the close framing. Expect 0 changed pixels outside the mouth. Update the face counts in the record.
- **Scope blocked:** none. This is Minor.

### IPAD-001-R40-F02 — Minor — the test does not catch removing I from the `A,E,I` list, the part of the fix that actually darkens い
- **Location:** `tests/test_avatar.mjs`, test "only Boy's model asks for a mouth interior, and every vowel that opens a mask shape darkens it".
- **Evidence:**
  - With `{ 'A,E,I': ['A','U','E','O'], CDGKNSTXYZ: ['I','E'] }` the test passes. In the render (`close-I_cdgOnly.png`) I then shows large grey bands.
  - The invariant "every channel routed into a masked shape darkens it, and every vowel darkens some mask" is satisfied by a mask that does not cover the visible gap.
- **Proposed fix:** if the `CDGKNSTXYZ` mask is kept, also assert that I is in the `A,E,I` list, and state the reason (the `CDGKNSTXYZ` mask alone leaves grey patches; headless check). If the mask is dropped (F01), the existing invariant plus "I darkens some mask" is enough.
- **Verification:** the scratch revert above fails.

### IPAD-001-R40-F03 — Minor — the face counts in the record are still off by one
- **Location:** `validation/experiment_ipad.md` lines 59–61: "`CDGKNSTXYZ`: 114 faces; 250 in total".
- **Evidence:** the snapshot code gives 113 and a union of 249:
  - Node `faces40.mjs`: `{ a: 244, c: 113, union: 249 }`;
  - Edge `markMouthInterior`: `faces: 249`, which `audio_enabled.mouth_interior_faces` will report.
- **Fix:** write 113 and 249, or whatever the counts are after F01.

## Minors F02–F04 from round 1 (brief check)
- **R39-F03, `openDb`: correct.**
  - `onblocked` is gone. The timer is cleared on success and on error. A late success after the timeout calls `r.result.close()` and does not resolve.
  - `boot` shows "Checking for recordings kept on this iPad…" before `queue.held()`.
  - Nit, not a finding: the timeout message still suggests closing other Tanuki tabs. That is plausible advice, but it is not a known cause.
- **R39-F04: accurate.** The record says "The cause is not established". It states the WebKit reasoning as inferred and not measured, and says the Silent-mode behaviour of the change alone is untested.
- **R39-F02: partly accurate.** The 434 + 14 history is explained, but the new numbers are off by one (R40-F03).
- **Record claim "A, E, I, O and U show a dark mouth": confirmed.** Separately, O and U keep a thin grey strip along the upper lip edge, as A and I do at the corners. This configuration has not changed since round 1, so it is not raised as a finding.

## Open research decisions / evidence gaps
- None of this has been seen on the iPad: the darkened mouth, the cheek streak at iPad scale and tone mapping, or the shader cost. This gates the next iPad run (Part 2).

## Verdict
**PASS_FOR_SCOPE** for R39-F01:
- い now shows a dark mouth, closed is unchanged, and a full revert is caught by the test.
- The fix adds one small visible artefact (R40-F01) and leaves a test gap (R40-F02).
- The record's counts are off by one (R40-F03).

All three are Minor. They can be fixed without re-review, ideally by dropping the `CDGKNSTXYZ` mask, which resolves F01 and F02 together. The round-1 Minors F02–F04 are resolved apart from the count.

This verdict covers only the snapshot above. It is not iPad evidence, participant approval, or a performance guarantee.
