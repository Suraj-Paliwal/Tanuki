# Fix-verification packet — M1-ipad-007 round 3 (R19 findings)

## Identity

- **Checkpoint:** `M1-ipad-007`, round 3, fix verification. This is **the
  last** iteration that `EGM_WORKFLOW.md` §8 allows. Anything found now is
  carried forward with an owner, not fixed in another round.
- **Created:** 2026-12-01, Asia/Tokyo.
- **Reviewer:** `R20`. Write the report to
  `reviews/M1-ipad-007/goldfish-fix-verification-R20-round-3.md`.
- **Under recheck:** [R19](goldfish-fix-verification-R19-round-2.md)
  findings `M1-ipad-007-R19-F01` … `F05`.
- **Dispositions:** [resolution.md](resolution.md), section "Round 2".
- **Base commit:** `e446b0c`.
- **Earlier packets:** [packet.md](packet.md),
  [packet-round-2.md](packet-round-2.md).

## Readiness questions

1. Are R19-F01 … F05 fixed by the stated mechanisms, and does each guard fail
   on revert?
2. **New detector rules.** Do they add a false FAIL in a healthy run, or a
   path to a false PASS? The rules:
   - a shape test against the window's in-band energy (band-pass at 2 kHz,
     Q 2);
   - `MIN_COHERENCE` raised from 0.3 to 0.7;
   - the leading edge accepted only if it is no more than 0.5 ms late.

   Check in particular:
   - Could 0.7 reject real iPad clicks, given speaker resonance, a room or
     near-clipping?
   - Does the 0.5 ms rule misbehave when the threshold crossing is
     legitimately within the first cycle (0.25 ms at 2 kHz)?
   - Is the coherence capped at 1 hiding anything?
3. **Simulation.** Does `node tools/bench_sim.mjs` reproduce the record's
   tables, including the new hum and slow-rise rows? Is the record's reading
   of them honest? That includes the partial detection at −60 dBFS in
   −50.5 dBFS noise, the 1.2–1.5 ms late placement of a ramped click, and
   the 5 of 100 opposite-phase reflections kept about 14 ms late.
4. **Regression only.** Does everything R14 … R19 passed still hold?

## Snapshot

The SHA-256 digests below are of the working-tree files.

| Path | SHA-256 |
|---|---|
| `src/bench/onset.js` | `60fdf7a844de53a49acb2b47684197fa848c31ddc0a6c6e45366035e92d45657` |
| `tools/ipad_bench/bench.js` | `ed21e96e28ed03c559b69e71cf98970c8c597fcc0c79b2e83c88fc2f3a18d55f` |
| `tools/ipad_bench/index.html` | `428359e87f9ee1f5127b50cff65b02fbe4c659400a514e64ddb2d2a6e69cee93` |
| `tools/bench_server.py` | `936747905b1fce92a67203f05ee6df905dd33bbcf5dc4d61181fa980ef9031c1` |
| `tools/bench_sim.mjs` | `1926fa9b07787ca6cd78a8f19dea31e870606ae57faa0f6a782700693c81c9d2` |
| `tests/test_bench_onset.mjs` | `84da3bafeee41d98cd89f42e05bac7231c8c4199bce0f272b6fb6fe2bcdc6fb0` |
| `tests/test_bench_server.py` | `ea412a1126f96a082b3b20f3a821df52ebb26e6a7eb1a9029b1c3d894024cb02` |
| `validation/ipad_bench.md` | `0b825abea15503b898ee9d36dc676cdb536f29bba9d3c96e3fd3afeefc92b7d5` |
| `DEVELOPMENT_STATUS.md` | `a314eafc02d4603e7da45c919d52bf004951a16a9298b5dd478c45bf63542ea1` |
| `README.md` | `996c35b9ff6d110f0d54caec908747b1518308ed6e1ca88dcf0befe6cb1c1f57` |

`capture-processor.js` and the 15 run files are unchanged.

## Evidence

All checks were run from `09_nemotron` on 2026-12-01. No device was opened.

| Check | Status | Result |
|---|---|---|
| Python unittest discover | PASS | 255 OK |
| `node --test tests/test_clock_adapter.mjs tests/test_bench_onset.mjs` | PASS | 83 pass |
| `node tools/bench_sim.mjs` | PASS | output is in the record |
| Revert script (path in `reviews/M1-ipad-005/packet.md`) | PASS | 75 of 75 fail |
| On the iPad | **NOT_RUN** | — |

The revert script takes over 10 minutes. Run it in the background, or run
only the reverts you need.

## Reviewer permissions

These are unchanged from `packet.md`.
