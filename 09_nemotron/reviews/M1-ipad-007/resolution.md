# M1-ipad-007 — resolution

# Round 1 — R18: NEEDS_FIXES (1 Major, 8 Minors)

[R18](goldfish-review-R18-round-1.md) verified all 10 digests before and
after its review. It reproduced 253 Python tests, 71 JS tests and 62
reverts. It also confirmed:

- every step-2 figure against the 11 JSON files;
- that the safety rules apply to the matched-filter onset unchanged;
- that stride-and-refine is no worse than an exhaustive search;
- the cost: about 311 M multiply-adds for 20 trials, 174 ms in Node on this
  PC. The iPad figure is unmeasured.

All nine findings are fixed.

| ID | Sev. | Disposition | Mechanism | Guard |
|---|---|---|---|---|
| R18-F01 | Major | **Fixed** | The simulation now lives in the project (`tools/bench_sim.mjs`), with Gaussian noise at a true RMS and 100 trials per row (5 seeds × 20). The record prints its tables and gives the command. Pure-noise and adversarial rows are run at the table's noise levels | re-run; the tables in `validation/ipad_bench.md` are its output |
| R18-F02 | Minor | **Fixed, with a stated limit** | A detection must also be click-shaped: correlation coefficient ≥ 0.3 (`MIN_COHERENCE`). The criterion has a floor (`CRITERION_FLOOR`). In simulation: louder noise (1.5×, 2×, 3×) and a knock give 0 of 100. A 2.1 kHz tone is set aside by detector disagreement at −40 dBFS, but at −50.5 dBFS **5 of 100 are kept**; this is recorded as a limit. A late wrong onset is still not flagged by any timing rule (R08-F02's decision); the shape test is what now guards it | tests for louder noise, a knock, the zero floor |
| R18-F03 | Minor | **Fixed** | When both detectors find the click within 3 ms, the threshold detector's leading edge is the onset; reflections cannot make a first arrival early. When they disagree by more, the trial is set aside (`methods_disagree`) and the run cannot PASS. A matched-filter-only onset still carries reflection bias; it is stated and quantified in simulation, and the volume series will measure it on the iPad | leading edge exact under strong reflections; disagreement set aside; method reported |
| R18-F04 | Minor | **Fixed** | `ipad_bench.md` "What the click figure is" now gives the upper-bound reading first, and the extra-silence reading as conditional and excluding VAD delay. `DEVELOPMENT_STATUS.md` no longer generalises the interruption | re-read |
| R18-F05 | Minor | **Fixed** | Conditions are labelled "reported" in the step-2 table and prose. The 30 s and 300 s captures are described separately. The frame counts are corrected to 127–134 | re-read |
| R18-F06 | Minor | **Fixed** | The step-2 start offsets are recorded (0/128/256/384 frames). The fixed-256 reading is withdrawn in favour of whole render quanta, cause open. Scheduled runs were always exact | re-read against the JSON |
| R18-F07 | Minor | **Fixed** | The volume box is cleared after each click run, and the result shows the noted volume | page logic, read only |
| R18-F08 | Minor | **Fixed** | New guards for the noise-maximum term, the cross-check count where the threshold detector does find, and the server digest being taken at start, not at save | 3 tests |
| R18-F09 | Minor | **Fixed** | The 11 step-2 files' digests are in the record. The server now records each page file's digest when it serves it (`bench_files_served_sha256`). The record states that the earlier page digests were taken at save time | test; re-read |

## Revert checks after round 1

**70 of 70 fail**: 61 earlier and 9 new. One earlier revert was updated for
the new onset selection.

There are 255 Python tests and 78 JS tests.

---

# Round 2 — R19: PASS_FOR_SCOPE (5 Minors)

[R19](goldfish-fix-verification-R19-round-2.md) verified all 10 digests
before and after its review, and the 11 step-2 run files against the record.
It found R18-F01..F09 fixed and reproduced every simulation table
byte-for-byte. Of the 70 reverts, 69 failed in its full run; the 70th, the
same-second save, failed 8 of 8 alone and depended on timing (F05).

One iteration remains under §8. R19 recommended fixing F01 and F02 before
the volume series, so all five were fixed.

| ID | Disposition | Mechanism | Guard |
|---|---|---|---|
| R19-F01 | **Fixed** | The shape test now measures coherence against the window's **in-band** energy, after a 2nd-order band-pass at 2 kHz with Q 2 (`bandEnergy`). Hum no longer counts against a real click. Measured over 40 seeds per case, real clicks scored at least 0.93 and noise, knocks and tones at most 0.50, so `MIN_COHERENCE` rose from 0.3 to 0.7. That also closes the 2.1 kHz tone gap: 0/100 at both levels in `bench_sim.mjs`. The simulation now has hum and slow-rise rows | `low-frequency hum does not get a real click rejected`, `a near-pitch tone is not a click` |
| R19-F02 | **Fixed** | The leading edge is the onset only if the threshold crossing is no more than 0.5 ms later than the matched filter's point (`LEADING_EDGE_LATE_MS`). A later crossing is a weak, slowly rising arrival, and the matched filter's point stands, with `threshold_late_ms` recorded | `a late threshold crossing on a slowly rising click is not the onset` |
| R19-F03 | **Fixed** | Tone wording rewritten for the new rule. The 30 s capture's Auto-Lock is marked as reported. The status line no longer says the matched filter is the onset method. The simulation tables now have separator rows and escaped bars | re-read |
| R19-F04 | **Fixed** | A capture run also clears the volume box. The page text matches | page logic, read only |
| R19-F05 | **Fixed** | The floor test now uses a 1e-8 click in silence, which a negligible floor would accept. The save time comes from `_now()`, and the same-second test fixes it, so it no longer depends on timing | the two tests |

The disagreement test was split. With the stricter shape test, the
anti-phase-echo case is rejected outright rather than set aside, which is
still "not used". A new case, a weak click-shaped precursor 10 ms early,
exercises disagreement.

There are 255 Python tests (the same-second test was changed in place) and 49 iPad-bench JS tests. **75 of 75 reverts fail** (70 earlier, 5 new).

---

# Round 3 — R20: PASS_FOR_SCOPE. `M1-ipad-007` is complete

[R20](goldfish-fix-verification-R20-round-3.md) verified all 10 digests
before and after its review, and the coordinator re-verified the code
digests on return; they match. R20 reproduced:

- 255 Python and 83 JS tests;
- the simulation tables exactly;
- 75 of 75 reverts.

It found R19-F01..F05 fixed. One label in `DEVELOPMENT_STATUS.md` was
missed (F03), and is carried in R20-F02. The 0.7 shape threshold accepted
every realistic distortion R20 simulated, each scoring at least 0.92:

- speaker resonance;
- EQ;
- clipping up to 30×;
- a reverberant tail.

It found no regression of R14–R19.

**`M1-ipad-007` is complete** for its scope and this snapshot. Nothing here
has been run on the iPad.

## Minors carried forward to `M1-ipad-008` (owner: developer)

| ID | Summary | Intended fix |
|---|---|---|
| R20-F01 | Introduced by the round-3 fix: the 0.5 ms late rule cannot tell a late threshold crossing from an early matched-filter point. With a strong reflection (gain 0.6–0.85, 1–12 ms), a loud click's exact leading edge is dropped for a matched-filter point 0.6–2.5 ms **early**, and the run still passes. The matched filter alone can also be up to 2.3 ms early. That contradicts the record's "stays exact", "cannot be made early" and "mostly late". It is bounded by the 3 ms agreement window | Apply the late rule only when `peak_margin_db` is small: 1.2–3.0 dB where the rule should fire, 10.6–11.1 dB in the reflection cases. Correct the record. **Every result saves `threshold_onset`, `matched.onset` and `levels.peak_margin_db` per trial, so this rule can be reapplied to saved results** |
| R20-F02 | Record wording and reproducibility. "At the click's level … partial" contradicts the table. A loud click with an equal opposite-phase reflection is never found; the record omits this. At 2 kHz an ordinary reflection whose delay ends in a quarter period acts like an inverted one. The coherence figures came from a script not in the project; R20 measured 0.913 and 0.584 over 800 trials. `DEVELOPMENT_STATUS.md` still gives "Auto-Lock Never" as data | Correct the wording; move the coherence measurement into `tools/bench_sim.mjs`; fix the status label |
| R20-F03 | New parameters are not pinned: `MIN_COHERENCE` 0.5 or 0.95, the band centre, `SHAPE_BAND_Q`, the band-pass lead-in, `LEADING_EDGE_LATE_MS` 0 or 1.5, and setting aside late-crossing trials all pass the suite | Boundary tests for each |
