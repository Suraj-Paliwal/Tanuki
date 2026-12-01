# Development review index

The earlier design review is recorded in
[ELEPHANT_GOLDFISH_REVIEW.md](../ELEPHANT_GOLDFISH_REVIEW.md); it reviewed the
specification, not code or runtime behaviour. Workflow-document validation is
recorded separately in [WORKFLOW_VALIDATION.md](WORKFLOW_VALIDATION.md).

Create new checkpoint directories from
[CHECKPOINT_TEMPLATE.md](CHECKPOINT_TEMPLATE.md). Add rows only when work and
evidence exist. Preserve historical results; link superseding snapshots rather
than overwriting history.

| Checkpoint | Round | Goal version / snapshot | Packet and reports | Scope verdict | Unresolved IDs / gates |
|---|---|---|---|---|---|
| `M1-audio-001` — timing core, native capture/playback, device spike | 1 | goal v0.3 §4-7, §10, §12-13; base commit `eeb0f0e`, all reviewed files untracked, digests in the packet | [packet](M1-audio-001/packet.md); [R01 focused](M1-audio-001/goldfish-focused-R01-round-1.md); [R02 critic](M1-audio-001/goldfish-critic-R02-round-1.md) | **NEEDS_FIXES** (both reviewers) | 8 consolidated Majors + 9 Minors; see [resolution](M1-audio-001/resolution.md) |
| `M1-audio-001` — same scope after fixes | 2 | goal v0.3, same sections; base commit `eeb0f0e`, nothing committed at packet time, digests in the round-2 packet | [fix-verification packet](M1-audio-001/packet-round-2.md); [R03 fix-verification](M1-audio-001/goldfish-fix-verification-R03-round-2.md) | **NEEDS_FIXES** — 7/8 round-1 Majors verified fixed; C7 partially; 4 new Majors on the device-clock mechanism and snapshot drift | see [resolution](M1-audio-001/resolution.md) round 2 |
| `M1-audio-001` — complete tree incl. session preflight | 3 | goal v0.3; base commit `0198546`, dirty files and digests in the round-3 packet | [round-3 packet](M1-audio-001/packet-round-3.md); [R04 fix-verification](M1-audio-001/goldfish-fix-verification-R04-round-3.md) | **NEEDS_FIXES** — all 10 round-2 findings verified fixed (F02 partially: no test isolated the clamp); 2 new Majors (probe-timeout crash, clamp coverage) + 3 Minors | all 5 fixed; see [resolution](M1-audio-001/resolution.md) round 3. Final verification of the post-round-3 snapshot is outstanding; bounded loop at its 3-iteration cap |

| `M1-avatar-002` — renderer snapshot + browser clock adapter, **plus** the `M1-audio-001` round-3 fixes | 1 (combined) | goal v0.3 §4-7, §9, §10, §12-13; base commit `ae435bf`, digests in the packet | [combined packet](M1-avatar-002/packet.md); [R05 combined](M1-avatar-002/goldfish-combined-R05-round-1.md) | **Scope A NEEDS_FIXES** (1 Major: probe loops still crash via `arm()`, untested; 2 Minors). **Scope B NEEDS_FIXES** (4 Majors: no stale fault before first snapshot, starting clip read as stop, clip end one output latency early, `pre_roll_s` unguarded; 6 Minors) | all 13 fixed, see [resolution](M1-avatar-002/resolution.md); user chose one more fix cycle for scope A; C12, C16, C18 deferred to M3 |
| `M1-avatar-002` + `M1-audio-001` — fix verification of all R05 findings | 2 | goal v0.3, same sections; base commit `ae435bf`, full porcelain and digests in the packet | [round-2 packet](M1-avatar-002/packet-round-2.md); [R06 fix-verification](M1-avatar-002/goldfish-fix-verification-R06-round-2.md) | **Scope A (`M1-audio-001`): PASS_FOR_SCOPE**, so `M1-audio-001` is **complete** for this snapshot. **Scope B: NEEDS_FIXES** (1 Major: a stalled output stream published as playing indefinitely; 3 Minors) | R06-F01..F05 fixed (F01 tests only), see [resolution](M1-avatar-002/resolution.md) round 2; real-device runs after the probe refactor NOT_RUN; C12, C16, C18 deferred to M3 |
| `M1-avatar-002` — fix verification of R06-F02..F05 | 3 (final under §8) | goal v0.3, same sections; base commit `2b1a6a2`, full porcelain and digests in the packet | [round-3 packet](M1-avatar-002/packet-round-3.md); [R07 fix-verification](M1-avatar-002/goldfish-fix-verification-R07-round-3.md) | **PASS_FOR_SCOPE**, so `M1-avatar-002` is **complete** for this snapshot; no `M1-audio-001` regression | 4 Minors (R07-F01..F04) open and carried forward, see [resolution](M1-avatar-002/resolution.md) round 3; C12, C16, C18 deferred to M3; visual synchronisation, real transport and the bench page NOT_RUN; microphone capture BLOCKED |
| `M1-fixes-003` — R07-F01..F04, microphone-check defects CAP-1..3, acoustic onset measurement ACO-1, hardware evidence | 1 | goal v0.3 §5-7, §9, §12; base commit `dfd4b5c` (holds the R07-F03 edit too, see packet), full porcelain and digests in the packet | [round-1 packet](M1-fixes-003/packet-round-1.md); [R08 review](M1-fixes-003/goldfish-review-R08-round-1.md) | R07 and CAP scopes PASS_FOR_SCOPE; **ACO-1 NEEDS_FIXES** (1 Major: a truncated run reported PASS; 5 Minors) | all six fixed, see [resolution](M1-fixes-003/resolution.md) round 1 |
| `M1-fixes-003` — fix verification of R08-F01..F06 | 2 | same; base `dfd4b5c`, digests in the packet | [round-2 packet](M1-fixes-003/packet-round-2.md); [R09 fix-verification](M1-fixes-003/goldfish-fix-verification-R09-round-2.md) | **PASS_FOR_SCOPE**; 4 new Minors, all fixed (resolution round 2) | HW-1..HW-5 open; acoustic onset on the HDMI speaker 101.6 ms median net of the click lead, over the candidate target; C12, C16, C18 deferred to M3 |
| `M1-fixes-003` — fix verification of R09-F01..F04 | 3 (final under §8) | same; base `dfd4b5c`, digests in the packet | [round-3 packet](M1-fixes-003/packet-round-3.md); [R10 fix-verification](M1-fixes-003/goldfish-fix-verification-R10-round-3.md) | **PASS_FOR_SCOPE**, so `M1-fixes-003` is **complete** for this snapshot | 2 Minors (R10-F01, F02) carried forward, see [resolution](M1-fixes-003/resolution.md) round 3; HW-1..HW-5 open; an ACO-1 PASS on a low-latency output is a lower bound until HW-2; C12, C16, C18 deferred to M3 |
| `M0-platform-004` — A: platform change to Safari on the iPad (`goal.md` 0.4, D11); B: R10-F01/F02 fixes | 1 | goal v0.4; base `dfd4b5c`, digests in the packet | [packet](M0-platform-004/packet.md); [R11 review](M0-platform-004/goldfish-review-R11-round-1.md) | **A: NEEDS_FIXES** (2 Majors, 5 Minors); **B: PASS_FOR_SCOPE** (1 Minor) | all 8 fixed, see [resolution](M0-platform-004/resolution.md) |
| `M0-platform-004` — fix verification of R11-F01..F08 | 2 | goal v0.4; base `dfd4b5c`, digests in the round-2 packet | [round-2 packet](M0-platform-004/packet-round-2.md); [R12 fix-verification](M0-platform-004/goldfish-fix-verification-R12-round-2.md) | **PASS_FOR_SCOPE** on both scopes; 4 new Minors, all fixed (resolution round 2) | the research-owned §14 decisions, including the new data-flow row |
| `M0-platform-004` — fix verification of R12-F01..F04 | 3 (final under §8) | goal v0.4; base `dfd4b5c`, digests in the round-3 packet | [round-3 packet](M0-platform-004/packet-round-3.md); [R13 fix-verification](M0-platform-004/goldfish-fix-verification-R13-round-3.md) | **PASS_FOR_SCOPE** on both scopes, so `M0-platform-004` is **complete** for this snapshot | 2 Minors (R13-F01, F02) carried forward to M3, see [resolution](M0-platform-004/resolution.md) round 3; the research-owned §14 decisions, including the data-flow and connection-timeout rows |
| `M1-ipad-005` — iPad audio bench: analysis module, Safari page and worklet, local HTTPS server | 1 | goal v0.4; base `dfd4b5c`, digests in the packet | [packet](M1-ipad-005/packet.md); [R14 review](M1-ipad-005/goldfish-review-R14-round-1.md) | **NEEDS_FIXES** (1 Major: a stopped or suspended capture passed; 6 Minors) | all 7 fixed, see [resolution](M1-ipad-005/resolution.md) |
| `M1-ipad-005` — fix verification of R14-F01..F07 | 2 | goal v0.4; base `dfd4b5c`, digests in the round-2 packet | [round-2 packet](M1-ipad-005/packet-round-2.md); [R15 fix-verification](M1-ipad-005/goldfish-fix-verification-R15-round-2.md) | **NEEDS_FIXES** (1 Major: a sleeping iPad could pass the capture check; 2 Minors) | all 3 fixed, see resolution round 2 |
| `M1-ipad-005` — fix verification of R15-F01..F03 | 3 (final under §8) | goal v0.4; base `dfd4b5c`, digests in the round-3 packet | [round-3 packet](M1-ipad-005/packet-round-3.md); [R16 fix-verification](M1-ipad-005/goldfish-fix-verification-R16-round-3.md) | **PASS_FOR_SCOPE**, so `M1-ipad-005` is **complete** for this snapshot | 4 Minors (R16-F01..F04) carried forward; F01 and F04 before the screen-lock result is interpreted; not yet run on the iPad | not yet run on the iPad; R13-F01/F02 carried to M3 |

The two scopes were batched into one packet at the user's direction, to spend
one reviewer dispatch rather than two after the bounded loop reached its cap.

Both round-1 reviewers independently confirmed all 14 packet digests and
reproduced the claimed test results. Their headline finding was that the
reported audible-onset figures were inflated by a 50 ms probe-clip artifact;
the corrected measurements, the superseded figures and every disposition are in
[resolution.md](M1-audio-001/resolution.md).

**M1 completion.** The avatar clock-adapter demonstration that R01, R02 and
R03 all noted as missing now exists and is under review as `M1-avatar-002`.
Even if both scopes pass, M1 as a milestone still has no measured acoustic
onset, no verified visual synchronisation and no microphone on this PC.

Executed engineering evidence for this checkpoint lives in
[validation/audio_spike.md](../validation/audio_spike.md); the engineering
decisions it rests on are in [decisions.md](../decisions.md).
