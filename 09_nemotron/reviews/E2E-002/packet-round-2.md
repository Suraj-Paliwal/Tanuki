# Fix verification packet — E2E-002 round 2 (R58)

- **Reviewer:** `R58`. Report: `reviews/E2E-002/goldfish-fix-verification-R58-round-2.md`.
- **What to read:** `goldfish-review-R57-round-1.md` and `resolution.md`.

## Scope

Verify the two Majors, and anything the fixes broke nearby:
- **F01:** after a Stop, the iPad closes capture once the attempt is in page storage, without waiting for the network:
  - `experiment/ipad.js` `finalize`, `closeAfterStop`, `startBreak`, `finishSession`.
- **F02:** a Start sent right after a Stop never starts a trial before the labelled re-enable:
  - the iPad's `ready`;
  - the server's `ipad_ready`.

Also check:
- `reportReliably`: can it loop forever, or block anything?
- the held video fault (F04);
- whether a Stop and the deferred start (`afterTail`) can still race.

## Rules

As in round 1. Scratch goes in `...\scratchpad\r58`. Ports 8890–8894 and CDP 9358. Synthetic fake devices only, with `--mute-audio`; stop everything you start.

## Snapshot

| Path | SHA-256 |
|---|---|
| `experiment/ipad.js` | `c59d5a545a5ca653fc6645fdcf44eead9138e506f8b96c1a39eb3d6fd6b904fc` |
| `tools/experiment_server.py` | `252e082de400b9febc243f665a54c87f31b74609c0cdae04b26cc1fb468a6bfa` |
| `experiment/researcher.js` | `a548a305b4af76ed018299c7c86ec25e6df163353a680ac867e91e7a71c56972` |
| `tests/test_experiment_server.py` | `1bdeb82710a92c86b2df5c1a7bd208c5c6e0228d933a318cc8d4740c07a9cb29` |
| `validation/e2e_synthetic_session.md` | `0bfd58501db26b76840859cda8f01581a6943ead26faeda51c4f3bd23bfab64b` |
| `validation/e2e_synthetic_session_raw.txt` | `93e65a9619dc8ab20c48946f5a5405fe5f76821dd306e4400e954d0b9b1a5bb6` |
