# Fix-verification packet — M1-ipad-011 round 3 (R30 findings)

## Identity

- **Checkpoint:** `M1-ipad-011`, round 3, fix verification. This is the
  last round under §8.
- **Created:** 2026-12-02, Asia/Tokyo.
- **Reviewer:** `R31`. Write the report to
  `reviews/M1-ipad-011/goldfish-fix-verification-R31-round-3.md`.
- **Under recheck:** [R30](goldfish-fix-verification-R30-round-2.md)
  findings `M1-ipad-011-R30-F01` … `F03`.
- **Dispositions:** [resolution.md](resolution.md), round 2.
- **Base commit:** `bd350d1`.
- **Earlier packets:** [packet.md](packet.md) and
  [packet-round-2.md](packet-round-2.md). Their scope and permissions
  still apply.

## Readiness questions

1. **R30-F01.** Is every paced-cost bound in `validation/vad_probe.md`
   now right against the four result files? That covers the bound on the
   mean, the bound on the slowest call, the range for each run, and "at
   least half". Is anything now understated? Is the `summarise` comment
   accurate? Is the live-stage requirement in `DEVELOPMENT_STATUS.md`
   clear?
2. **R30-F02.** Does `setCrumb` carry the hidden and unloaded marks over
   correctly? Can it leak marks from one run into the next? Note that
   `clearCrumb` and `takeCrumb` remove the breadcrumb. Can it throw?
3. **R30-F03.** Are the records consistent:
   - the status files table;
   - the INDEX rows;
   - the breadcrumb and no-lock evidence rows?
4. **Regression only.** Do R14–R30's guarantees still hold?

## Snapshot

| Path | SHA-256 |
|---|---|
| `tools/ipad_bench/vad.js` | `835f598967970fcb7e3c7ffc0ae98833c5c80c01dd98b371b45c5555a422a05c` |
| `validation/vad_probe.md` | `0028017ff46aedf33efca8a5fa56c7ddb4868f25a365a897dd63d07eddf7a5bd` |
| `DEVELOPMENT_STATUS.md` | `029a9d05fdbc55c5bff62fd3c50b3fa2fe473d643a3abb89ebf6ab8b717369da` |
| `reviews/INDEX.md` | `b61416f00c4d94e23a3eeafb2301745da73f8ffb5872743527fdba5f1911e0fa` |
| `README.md` (unchanged since round 2) | `af542a7356906fb8b17a76de93ea2c38d81f3b8873ca0d11f8b8b4323a2b5b1f` |

The other files in the round-1 and round-2 snapshots are unchanged.

## Evidence

The evidence is in [resolution.md](resolution.md), round 2. The headless
output for the hide-and-reload check is in the scratch folder `m008\hl_out9`,
under
`C:\Users\suraj\AppData\Local\Temp\claude\d1191bff7cba20a3\141fdcbc-cb95-4015-9edb-c7737d17e303\scratchpad\`.
The fix script is `m011\p_r30.py`. It already ran, so do not run it again.
