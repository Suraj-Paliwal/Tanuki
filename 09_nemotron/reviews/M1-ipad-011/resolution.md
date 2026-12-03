# Resolution — M1-ipad-011

## Round 1 — R29: PASS_FOR_SCOPE, 4 Minors

[R29](goldfish-review-R29-round-1.md) matched all 16 digests at the start
and at the end. It reproduced:

- 265 Python and 101 JS tests;
- 9 of 9 reverts of the R28-F02 fixes;
- 75 of 75 and 21 of 21 earlier reverts;
- headless runs of five page variants: an early release fails, and a
  hidden page fails and marks the breadcrumb.

It checked every iPad figure against the four result files. It found
R28-F01..F03 fixed, and the bilingual-conversation decision recorded
consistently. All four Minors are addressed.

| Finding | Disposition | What changed |
|---|---|---|
| F01: the paced means are not exact on a 1 ms clock, so "about 10 times slower" and "about 6%" are overstated | Fixed in the record; the measurement is carried | `vad_probe.md` now says the burst means are exact and the paced cost is only bounded (the bounds were corrected again under R30-F01). The 5-minute run rules out only a slowdown of 1 ms or more. "About 10 times slower" is withdrawn. Before the live stage plans with a paced figure, it must be measured in a way the clock cannot bias. `DEVELOPMENT_STATUS.md` is reworded to match |
| F02: no wake lock still passes, and nothing shows it | Fixed (warning, not failure) | A `wake_lock_unavailable` run records `warnings` and shows "warning: no screen wake lock…" on screen. It is not a failure: a screen lock hides the page, which fails the run anyway. Headless with the lock request removed: both PASS with the warning, shown and saved |
| F03: `hidden_during_run` is also set by a reload, and `visibility` goes stale | Fixed | Hiding now writes `visibility: 'hidden'` and `hidden_at_iso`. `pagehide` writes `unloaded: true` and `unloaded_at_iso`. Hidden without `unloaded` means hidden and then killed; with it, left or reloaded. Not exercised: a headless page cannot be hidden or unloaded mid-run without a patch |
| F04: stale counts, the uncommitted list, and the R26-F02 row | Fixed | Status: 366 = 265 + 101, 10 asset tests. README: 265. M1-ipad-010 and -011 are added to the uncommitted list. The R26-F02 row in M1-ipad-010's resolution now says it was decided "Yes" on 2026-12-02 |

### Evidence after the fixes

- Python: 265 OK. JS: 101 pass. `node --check` on `vad.js`: OK.
- Headless Edge `?auto=1` (port 8099): both PASS, `warnings` empty, and
  the release is marked `end_of_run: true`.
- With the wake-lock request patched out (port 8096; `vad.js` restored, and
  its digest re-verified `a540d4b3…`): both PASS, and the warning is saved
  and shown on screen.

Next: a round-2 fix verification.

## Round 2 — R30: PASS_FOR_SCOPE, 3 Minors

[R30](goldfish-fix-verification-R30-round-2.md) matched all digests at the
start and the end. It reproduced:

- 265 Python and 101 JS tests;
- 9 of 9, 75 of 75 and 21 of 21 reverts;
- seven headless variants. The early-release and hidden-page failures
  still work, the no-lock warning is shown and saved, and a reload reports
  `unloaded: true`.

It found R29-F02 to F04 fixed and F01 largely fixed. All three Minors are
addressed.

| Finding | Disposition | What changed |
|---|---|---|
| F01: three paced-cost statements still beyond the files: the per-call bound, Silero's range on ORT 1.22.0, and "all 937 calls". The `vad.js` mean comment is unchanged, the live-stage requirement is missing from the status, and the audio-thread clock is not shown to be fine enough | Fixed | Bounds now separate the mean from the slowest call. Means: Silero at most 3.02 ms of 32 (9.4%) and TEN VAD 1.98 of 16 (12.4%). Slowest call: under 4 ms (12.5%) and under 2 ms (12.5%). Ranges are given per run, including 0.73–2.73 ms on 1.22.0. "All 937" becomes "at least half", since the files keep only median, p95 and maximum. The `summarise` comment limits exactness to the burst part. The live-stage requirement is in `DEVELOPMENT_STATUS.md`'s Next action. The audio-thread clock is marked as unverified |
| F02: `hidden_at_iso` is erased at the next stage write | Fixed | `setCrumb` carries `hidden_during_run`, `hidden_at_iso`, `unloaded` and `unloaded_at_iso` over from the earlier breadcrumb. Headless, with a hide patched in at 2 s and a reload at 25 s (then restored, digest re-verified `835f5989…`): the next load reported `INTERRUPTED` at stage "paced 16 s", written 14 s after the hide, with `hidden_at_iso` and `unloaded: true` kept |
| F03: the status files table, the INDEX rows, "not exercised", the no-lock evidence row | Fixed | The table reads 366 = 265 + 101. Rows for M1-ipad-011 rounds 1–2 are added. The record says the marks were exercised headless with patched pages, and that whether Safari fires `pagehide` on a screen lock is not known. Added an Evidence row for the no-wake-lock check, noting no automated test covers it |

R30's evidence gaps stay open. They are not fixable on this PC:

- Safari's event order on a screen lock;
- whether Safari fires `pagehide` on an app switch;
- no automated test for the warning or the breadcrumb fields;
- the current page has not run on the iPad.

### Evidence after the fixes

- Python: 265 OK. JS: 101 pass. `node --check` on `vad.js`: OK.
- Headless with the hide and reload patched in, as above. The same load's
  normal runs also passed.

Next: round 3, the last under §8.

# Round 3 — R31: PASS_FOR_SCOPE. `M1-ipad-011` is complete

[R31](goldfish-fix-verification-R31-round-3.md) matched all 5 digests at
the start and the end. It found:

- every paced bound in `vad_probe.md` right against the four result files;
- the breadcrumb carry-over working, with no leak into the next run, and
  unable to throw;
- the records consistent.

It reproduced 265 Python and 101 JS tests and 9 of 9, 21 of 21 and 75 of 75
reverts. It flagged a stray result that its own first headless launch
wrote into R30's scratch folder. It moved the file and used none of its
results.

It found two wording Minors, and said neither needs another round. Both are
fixed after the round:

| Finding | What changed |
|---|---|
| F01: the status paired Silero's mean bound with TEN VAD's per-call bound, and "these means are exact" for burst overstates slightly | The status gives the mean bounds (9.4%, 12.4%) and the slowest-call bound (under 12.5%) separately. The record says the burst means are unbiased, with a sampling error of about ±0.02 ms |
| F02: the R28 INDEX row said "not yet run on the iPad"; the uncommitted list was incomplete | The INDEX row points to the iPad run. The list names the R29–R31 reports, the packets and the resolution |

## Still open (owner: developer, on the iPad)

- The updated probe page has not run on the iPad.
- What Safari does on a screen lock or an app switch: whether it fires
  `visibilitychange` before suspending the page, and whether it fires
  `pagehide`.
- The live-stage detector cost must be measured in a way the 1 ms clock
  cannot bias.
