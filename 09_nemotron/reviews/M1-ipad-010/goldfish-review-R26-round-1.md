# Goldfish review — M1-ipad-010 / review / R26 / round 1

## Provenance and scope

- **Fresh context:** yes. I am a subagent started without the development conversation. I read `EGM_WORKFLOW.md`, `reviewers/GOLDFISH.md` and `reviews/M1-ipad-010/packet.md`, and used `reviews/M1-ipad-008/goldfish-review-R21-round-1.md` only as a format model. I did not read any other M1-ipad-010 report (none exists) or the M1-ipad-009 reports.
- **Snapshot:** `reviews/M1-ipad-010/packet.md`, base `bd350d1` plus an uncommitted working tree.
  - All 13 packet digests matched with `sha256sum` at the start and again at the end: **unchanged**.
  - `git status --short` and `git diff bd350d1 --stat` were the same at the end as at the start.
  - `python tools/fetch_vad_assets.py --check` in my copy: 16 of 16 `ok`.
- **Stage and lenses:** focused review, round 1. Lenses: M1 audio feasibility (what the probe measures), supply chain and server access (vendor routes), research-decision recording (D12 / `goal.md` 0.5), and test strength.
- **Files inspected (all of each unless noted):** `goal.md` (change note, sections 3, 5, 6, 8, 11–14 and the diff against `bd350d1`), `decisions.md` (D12, the dependency table, the diff), `validation/vad_probe.md`, `tools/vad_assets.json`, `tools/fetch_vad_assets.py`, `tools/bench_server.py` (diff, `routes`, `vendor_routes`, `bench_digests`, `BenchHandler`, `make_server`, `main`), `tools/ipad_bench/vad.html`, `tools/ipad_bench/vad.js`, `src/bench/vad_core.js`, `tests/test_vad_core.mjs`, `tests/test_vad_assets.py`, the `DEVELOPMENT_STATUS.md`, `README.md` and `reviews/INDEX.md` diffs; in `vendor/` (my copy): TEN VAD `LICENSE`, `NOTICES`, `ten_vad.d.ts`, the heap-view code in `ten_vad.js`, both ORT `package.json` licence/version fields, Silero `LICENSE`.
- **Not available / not checked:** every web source cited in `vad_probe.md` (no web access, by instruction). Release dates, tag-to-commit mappings and the jsdelivr hash listing could not be checked either.
- **Executed.** Everything ran in a copy of the project (including `vendor/`) at `C:\Users\suraj\AppData\Local\Temp\claude\d1191bff7cba20a3\141fdcbc-cb95-4015-9edb-c7737d17e303\scratchpad\r26\proj`, with `PYTHONDONTWRITEBYTECODE=1`. Loopback only; no audio device; no web. Node v24.14.0, Python 3.13.9 (onnxruntime 1.24.4 was already installed and used for one reference check), Edge headless with scratch profile/output dirs.
  - `python -m unittest discover -s tests -p "test_*.py"`: **261 OK** in 12 of 13 runs. The first run ended `FAILED (errors=1)`; I did not capture which test, and 12 repeats were clean. The stderr showed loopback TLS/CA timeout noise that the suite always prints. I record it as an unidentified intermittent error, not a finding.
  - `node --test tests/test_clock_adapter.mjs tests/test_bench_onset.mjs tests/test_vad_core.mjs`: **98 pass, 0 fail**.
  - Headless Edge against my own loopback server (`r26\hl\hl_server.py`, port 8126, root = my copy), `?auto=1`, both ORT versions: 4 results saved, all `PASS`; Silero sanity 0.0075 quiet / 0.0884 active; TEN 0.130 / 0.451, version string `2.1.2`; timings 0.00 (virtual time), as the packet says.
  - Headless Edge with `silero_vad.onnx` and `ten_vad.wasm` removed (`r26\tamper\root2`, port 8128): both failures saved (F05).
  - Tamper-after-start test on a loopback server (`r26\tamper\t.py`, port 8127) plus path-variant GETs (F04).
  - `r26\exp\sens.mjs`: Silero sanity numbers under broken wiring (F07). `r26\exp\pyref.py`: Silero's wrapper logic in Python ORT on the same probe signal. `r26\exp\quant.mjs`: what the summary looks like under a coarsened clock (F06). `r26\exp\dec.mjs`: decimate-mode chunking and FIR band edge.
  - My own reverts, `r26\myrev.py`: 35 reverts (23 in `vad_core.js` against `test_vad_core.mjs`; 12 in `bench_server.py` / `fetch_vad_assets.py` against `test_vad_assets` + `test_bench_server`), baselines pass, **26 caught, 9 missed**.
  - Regression: `reverts_bench.py` (path in `M1-ipad-005/packet.md`) and `m008\reverts_008.py`, copied to `r26\rev\` with `SRC` = my copy; `reverts_008.py` also copies `tools\` (as R22 noted it must). Results: `reverts_008.py` **21 of 21** fail ("missed 0 of 21"); `reverts_bench.py` **75 of 75** fail, JS and Python; both baselines pass.
- **NOT_RUN:** anything on the iPad or in Safari; any check of the web sources; a soak run longer than 30 s.

## My understanding

The developer chose to make the whole experiment bilingual (Japanese or English). That is recorded as an engineering decision (D12) and a goal change note (0.5), while the English protocol, materials, voice and per-language detector profile are left to the research team in `goal.md` section 14. This checkpoint does not yet use a microphone: it pins ONNX Runtime Web (1.31.1, fallback 1.22.0), Silero VAD v6.2.3 and a TEN VAD web build by URL and SHA-256 into gitignored `vendor/`, and the bench server serves only the runtime files whose hash matched when it started. A probe page feeds a deterministic 30 s, 16 kHz synthetic signal through each detector in Safari on the iPad and saves load times, per-call timing against the audio budget, a quiet/active mean output as a sanity value, and any failure with its stage. `vad_core.js` adds the 48 → 16 kHz converter (FIR or plain decimation, with an index map back to capture samples), framing with Silero's 64-sample context, int16 conversion and a timing summary, for later live use.

## Answers to the readiness questions

### Q1. Decision record

- **Accurate and properly owned.** D12 (`decisions.md:519-543`) and the 0.5 note (`goal.md:8-29`) both record the developer's choice of "whole experiment" over the two narrower options, say the English arm needs research approval, keep English material a development fixture until then, and name what would overturn D12. The three new §14 rows (`goal.md:356-358`) are research-owned, with owner and "before stimulus freeze/rendering". The Silero clipping claim is labelled "a vendor report" in D12. Nothing claims English work has been done. "Decided by the developer" is accurate for the engineering scope and is not presented as research approval.
- **Gaps (F01, F02):** the list of affected sections is incomplete; the §14 row misses the instruction script, the completion phrase and the allocation; D12 is missing from the dependency table; and whether conversation mode is bilingual is open.

### Q2. Prior work (internal consistency and labelling only)

- Vendor or self-interested sources are labelled: the Agora/TEN case study ("vendor case study (Agora, which develops TEN VAD)", `vad_probe.md:33`), the silvero-vad-js README ("unverified vendor claim", `:23-26`). The WebKit report is attributed to "the reporter" (`:17`). Gaps are stated as gaps ("I found no independent benchmark", `:39`; "no study that checks VAD speech-end boundaries … older adults", `:54-55`).
- One internal tension is left unremarked but is harmless: the silvero README says ORT WebAssembly is broken on iOS since 16.4, while #22086 says 1.18.0 worked on iPadOS 17.6.1. The README claim is already marked unverified.
- **Could not check:** every URL, the WebKit/ORT issue contents, the Agora quote, the DISPLACE/IJCoL/ICAIIT/AgeVoice summaries, the Micdrop claim, and all dates (ORT 1.31.1 = 2026-10-26, Silero v6.2.3 = 2026-09-23, v6.3 = 2026-11-23, TEN commit = 2025-12-02).
- What I could check locally: the TEN licence quotes at `vad_probe.md:71-73` match `vendor/vad/ten-vad-877d9cf/LICENSE` verbatim; both ORT `package.json` files declare `"license": "MIT"` and the matching version; Silero's `LICENSE` is MIT; the version string `1.31.1`/`1.22.0` appears in each `ort.wasm.min.mjs`; the Silero model's I/O is `input [?, ?]`, `state [2, ?, 128]`, `sr int64 scalar` → `output`, `stateN` (Python ORT), consistent with v5/v6. The claim that TEN's build "exports only raw heap views, not getValue or UTF8ToString" is true of the pinned `ten_vad.js` (no `getValue`/`UTF8ToString`; function `J` reassigns `a.HEAP8/16/32/U8/F32` on memory growth).
- The Node evidence (`vad_probe.md:79-80`, `:157`) has no command or script in the repository (F09).

### Q3. Assets and supply chain

- **Pins are sound.** Every URL names a version (`onnxruntime-web@1.31.1`, `@1.22.0`) or a full 40-hex commit (`5cd79456…`, `877d9cfa…`); no branch names. Paths are all under `vendor/vad/…`; `load_manifest` rejects absolute paths, `..` and non-`vendor` roots (tested). `fetch` writes `.part` then renames only after the hash matches.
- **Trust basis is honestly labelled.** ORT hashes come from jsdelivr's listing; Silero and TEN are trust-on-first-use ("pinned at first download"). The pin protects against later change, not a bad first download. That is stated.
- **Missing or tampered at start: cannot reach the iPad.** `vendor_routes` refuses missing, mismatched and outside-`vendor/` entries, and `main` prints them (`bench_server.py:91-113`, `:501-503`). Demonstrated on loopback: 404 for licences, directory paths, `..`, case variants and `.d.ts`.
- **Changed after start: can reach the iPad (F04).** I appended a line to `ten_vad.js` after the server started; the next GET returned 200 with the changed body. The only trace is the served-digest record.
- **Two-week rule.** By the stated dates every pin is older than two weeks on 2026-12-02 (ORT 1.31.1 37 days; Silero v6.2.3 70 days; TEN commit a year). Choosing v6.2.3 over v6.3 (9 days) follows the rule. I could not check the dates. The rule itself is not written anywhere in the project except as applied at `vad_probe.md:101` (F03).
- **TEN licence reading.** Reasonable. Conditions 1 and 2 are quoted correctly. A university study app used by its own participants plausibly fits "your Application(s) … for … your direct End Users", and comparing in development is within it. It is flagged for the university, but only inside `vad_probe.md`; it is not a §14 gate or a status item, and the BSD notice obligations in `NOTICES` are not mentioned (F03).

### Q4. Server

- **Scope not widened.** Routes are an exact-path dictionary; vendor routes are added only for manifest entries with an allowed suffix that hash-matched at start. Nothing else under `vendor/` (licences, README, `.d.ts`, `package.json`, any extra file) is served. Confirmed by GETs (above).
- **Content types.** `.mjs`/`.js` → `text/javascript; charset=utf-8` (valid for module scripts under `nosniff`); `.wasm` → `application/wasm` (needed for streaming compile); `.onnx` → `application/octet-stream` (read with `fetch().arrayBuffer()`, so any type works). Correct for Safari by specification. I did not run Safari.
- **Start-up hashing.** The served set is 9 files, **28.8 MB** (not about 60 MB; the packet's figure is roughly the whole project). `vendor_routes()` took 22 ms here, warm cache. Acceptable.
- **Per-GET hash.** Reading and hashing the 14.8 MB wasm took 9.8 ms. That is negligible against a one-time page load, and it runs outside the lock. Since the digest is computed anyway, comparing it costs nothing (F04).

### Q5. Probe page

- **Per-call time around `await session.run`.** In the WebAssembly EP without proxy, `run` does its work synchronously inside an async function. The awaited time therefore adds only promise/microtask hops, and no other task can run in between. It is a slight overestimate of compute and is what a live caller will pay. Acceptable as stated.
- **Yields every 50/100 calls** are outside the timed region, so they don't distort per-call times. They also mean the calls run back to back, not paced at one per 32/16 ms as live (F06).
- **`numThreads = 1`** with `crossOriginIsolated false` worked in headless Edge for both ORT versions. Safari unverified.
- **Silero tensors and state.** `input [1, 576]` = 64 context + 512 new, `state [2, 1, 128]` zero-initialised and replaced by `stateN` each call, `sr` int64 scalar 16000. That is Silero's wrapper logic (context = last 64 samples of the previous combined input, which equals the last 64 new samples). Python ORT with that logic on the same signal gives the page's numbers exactly (quiet 0.0075, active 0.0884).
- **TEN heap reads.** `m.HEAP16`/`HEAP32`/`HEAPF32` are read through the module object each time, and the glue reassigns them on growth, so growth cannot leave a stale view. `create(handlePtr, 256, 0.5)`, `process(handle, …)`, `destroy(handlePtr)` match `ten_vad.d.ts`. Version `2.1.2` was read correctly.
- **Failure saved at each stage?** For a thrown error, yes, with the stage. Demonstrated with missing files. But a missing model is mis-staged as `session create`, and a page crash or reload (the failure mode the prior work cites) saves nothing (F05).
- **Sanity described honestly?** Yes, "not accuracy" (`vad.js:49-50`, `vad_probe.md:129-130`). But it has no criterion and cannot tell correct wiring from broken wiring (F07).
- **Timing fields:** clock granularity, warm-up and pacing are not recorded; `wasm_simd` does not test SIMD (F06).

### Q6. `vad_core.js`

- **Filter.** Windowed-sinc, Blackman, 63 taps, cutoff 7.2 kHz, normalised to unity DC gain, symmetric. Measured gain: 0.61 at 7 kHz, 0.16 at 8 kHz, 0.003 at 9 kHz, ≤0.0001 from 10 kHz (`exp\dec.mjs`). Aliasing into the 16 kHz band is limited to the 8–9 kHz edge.
- **Index map.** Output k is `Σ h[j]·x[3k−j]`; with a symmetric 63-tap filter the centre is `3k − 31`, so `inputIndexOf = 3k − 31` is right, and `3k` for decimation is right. The class comment at `vad_core.js:44-45` says "input sample 3k (+ the filter's group delay)"; the sign there is backwards, but the code is right.
- **Streaming and framing.** The history carry is correct for any chunk length (tested 1–3000). Decimation uses the global sample count, so 128-sample AudioWorklet blocks give exactly 16 000 outputs/s (`exp\dec.mjs`: 960 000 in 60 s, both modes). `Framer` context and start indices are right; int16 conversion is symmetric ±32767.
- **Test strength.** Of my 23 `vad_core.js` reverts, 17 fail the suite: the group delay ±1, the index map without or with the wrong sign of the delay, the FIR history reset, cutoff 3.5 kHz, a rectangular window, all four framing/context breaks, pending samples dropped, both int16 breaks, two timing-summary breaks and the probe-signal break. 6 pass: decimate mode ignoring the global count, a one-sample phase shift (FIR or decimation), cutoff raised to 10 kHz, Hann for Blackman, and `>=` for `>` in over-budget. The first three are real gaps. Details in F08.

### Q7. Regression

- The existing routes and handler are unchanged except for the merged vendor routes and the manifest digest in `bench_digests`. Every bench result now also records `tools/vad_assets.json` and the three probe files. All 261 Python and 98 JS tests pass (see the intermittent error note above).
- R14–R25's revert suites: `reverts_008.py` **21 of 21** fail ("missed 0 of 21"); `reverts_bench.py` **75 of 75** fail, JS and Python; both baselines pass.

## Findings

### M1-ipad-010-R26-F01 — Minor — the 0.5 change note and D12 miss affected sections, scripts and allocation

- **Where.** `goal.md:28-29`, `goal.md:356`, `decisions.md:551-559`.
- **Requirement.** Packet Q1: "Is anything in the goal now contradicted and not flagged?"; EGM §6 (open research gates listed separately).
- **Evidence.**
  - Line 28 says sections 1, 3, 6, 7 and 14 are affected. These also say "Japanese" about things D12 changes:
    - §5 `goal.md:131` ("whisper.cpp … post-session Japanese transcription");
    - §8 `:215` (manifest with "Japanese text") and `:217` ("natural Japanese");
    - §11–13 `:36`, `:285`, `:306`, `:336`, if conversation mode is in scope (F02).
  - The §14 row at `:356` lists "stories, rubrics, question wording and encouragement". It omits:
    - the recall instruction script (`:89`);
    - the completion phrase 「以上です」 (`:76`, `:89`, `:91`), which the controller and any completion detector key on;
    - allocation. §3 `:83` fixes "two participants to each of six orders"; a second language either splits 12 participants or adds a factor.
  - The `decisions.md` table "Open research decisions these choices depend on" (`:551-559`) has no D12 row, though D12 depends on research approving an English arm.
  - Row `:358` says the per-language profile is "informed by M1-ipad-010". M1-ipad-010 measures load and cost only; `vad_probe.md:78` puts accuracy in a later checkpoint.
- **Failure scenario.** An implementer of M2/M3 reads §8 or §6 and builds a Japanese-only manifest field or a 「以上です」-only completion path, believing the note's list is complete. Or the research team approves English stories without an English completion phrase or an allocation scheme, because §14 did not ask for them.
- **Proposed fix.**
  - Extend line 28's list to 5 and 8 (and 11–13 per F02).
  - Add "recall instruction, completion phrase, and allocation/sample size per language" to row 356.
  - Add a D12 row to the `decisions.md` table.
  - Change "informed by M1-ipad-010" to "informed by the offline accuracy checkpoint".
- **Verification.** `grep -n -i japanese goal.md`: every hit is in a listed section or explicitly exempt.

### M1-ipad-010-R26-F02 — Minor — whether conversation mode (M7/M8) is bilingual is ambiguous

- **Where.** `decisions.md:521-524`, `goal.md:8-12`, `:24`, `goal.md:36`, `:285-287`, `:306`.
- **Requirement.** Comprehension: two implementers must read the decision the same way.
- **Evidence.**
  - D12 says the developer chose "Whole experiment" over "speech detection only" and "conversation mode only". The offering of "conversation mode only" as an alternative suggests "whole experiment" includes it.
  - But D12's own statement is "a participant can do the experiment in English or in Japanese". `goal.md` §1 defines the experiment and conversation mode as separate modes, with conversation mode "outside the current experimental protocol" (`:36`).
  - The 0.5 rewrite rule covers "participants, stimuli, scripts, voice or speech detection", not replies or prompts. Yet "the later transcription must handle both" (`:24`).
  - §11–12 still specify "short Japanese responses", `prompts/conversation_ja.txt` and "text-only Japanese replies first".
- **Failure scenario.** At M7 one implementer builds Japanese-only conversation (reading D12 as experiment-only); another adds English prompts and an English model check (reading "whole"). Neither is wrong on the record.
- **Proposed fix.** Ask the developer, and record in D12 and the 0.5 note whether conversation mode is bilingual. Then list or exempt §11–13 accordingly. Do not decide it in review.
- **Verification.** D12 states the conversation-mode scope in one sentence, and §11–13 either carry the rewrite rule or are listed as exempt.

### M1-ipad-010-R26-F03 — Minor — the TEN VAD licence gate and the two-week rule live only in `vad_probe.md`

- **Where.** `validation/vad_probe.md:74-77`, `:101`; `goal.md` §14; `DEVELOPMENT_STATUS.md` "next" list.
- **Requirement.** Packet Q3: "Is the TEN VAD licence reading … flagged for the university?" Also packet Q3, "Is the 'at least two weeks old' rule respected?"; EGM §6 (research-owned gates listed separately).
- **Evidence.**
  - "The university should confirm it before TEN VAD is chosen for deployment" appears only at `vad_probe.md:74-77`. `grep -n -i "ten vad\|licen" goal.md DEVELOPMENT_STATUS.md decisions.md` finds no gate, only a passing mention at `DEVELOPMENT_STATUS.md:177`.
  - `NOTICES` says the build contains BSD-2/BSD-3 derived code (LPCNet …). Redistribution in binary form must reproduce those notices. `vad_probe.md` does not mention it.
  - The two-week rule appears only as applied (`vad_probe.md:101`). No project file states it, so a later update cannot be checked against it.
- **Failure scenario.** TEN VAD wins the later accuracy comparison and is pinned for deployment from the engineering record. The university's licence check, which only exists in a validation note, is skipped.
- **Proposed fix.**
  - Add a §14 row: "TEN VAD licence (Apache 2.0 + Agora conditions; BSD notices) — university, before TEN VAD is chosen for deployment".
  - State the dependency-age rule, with its rationale, in the asset manifest note or `AGENTS.md`.
- **Verification.** Grep finds the gate in `goal.md` §14 and the rule in a project instruction file.

### M1-ipad-010-R26-F04 — Minor — a vendor file changed after the server starts is served

- **Where.** `tools/bench_server.py:91-113` (hash only at start), `:168-187` (`do_GET` re-reads from disk each time); `validation/vad_probe.md:103-106`.
- **Requirement.** Packet Q3: "Can a tampered or missing file reach the iPad?"; `vad_probe.md:104-105` "serves each only if its SHA-256 matched the manifest".
- **Evidence.** `r26\tamper\t.py`, loopback port 8127, root = a scratch copy:
  - before: `GET …/ten_vad.js` → 200, digest `6ad8404430c1` (the pin);
  - after appending `;globalThis.TAMPERED=1;` → 200, digest `269084f0989c`, body contains `TAMPERED`;
  - `served` records the new digest, but nothing compares it with the manifest.
  - Also, the served-digest map is per server process, not per result. In my headless run the ORT-1.22.0 Silero result lists the 1.31.1 runtime files too (`r26\hl\out\20261201T182926Z-ipad_vad_probe.json`). So "the digest of every file as it was served" (`vad_probe.md:106`) cannot say which files a given result used.
- **Failure scenario.** During a session, someone re-copies or edits a file under `vendor/` (or a sync tool rewrites it). The iPad loads the changed runtime, and the saved result says "PASS" with a manifest digest that implies pinned assets. Only a manual comparison of served digests against the manifest would reveal it.
- **Proposed fix.** For vendor routes, either:
  - keep the verified bytes in memory at start (28.8 MB) and serve those; or
  - compare the per-GET digest that is already computed against the pin, and return 500 plus a console line on mismatch.

  Optionally, also record per result only the paths served since the page load.
- **Verification.** A test that changes a vendor file after `make_server` and asserts the GET is not 200 with the changed body (or is the original bytes).

### M1-ipad-010-R26-F05 — Minor — a missing model is mis-staged, and a crash saves nothing

- **Where.** `tools/ipad_bench/vad.js:72` (no `r.ok` check), `:173-182` (result posted only after the probe returns); `validation/vad_probe.md:131-133`.
- **Requirement.** Packet Q5: "Does a failure at each stage get saved?"; `vad_probe.md:133` "A failure is saved too, because it is the key result."
- **Evidence.**
  - Headless Edge with `silero_vad.onnx` and `ten_vad.wasm` absent (`r26\tamper\root2`, port 8128). The server printed both as missing, and both results were saved. But Silero's is `stage = "session create"` with "protobuf parsing failed": the 404 body `not found` was handed to ORT as a model, and `model_fetch_ms` was recorded as if the fetch succeeded. TEN's is correctly `module create`.
  - The failure the prior work cites is a WebAssembly memory leak ending in an out-of-memory crash (`vad_probe.md:16-21`). On iOS that kills or reloads the tab. `run()` posts only after `fn()` returns, so a crash leaves no record at all. The 30 s probe is also too short to show a leak that grows over a session.
- **Failure scenario.**
  - The developer runs the probe on the iPad with a refused model and sees "FAIL at session create: protobuf parsing failed". They chase an ORT/Safari incompatibility that is really a missing file.
  - Or Safari reloads mid-probe, and the server has nothing for that run, so "no result" looks like "not run".
- **Proposed fix.**
  - Check `r.ok` and throw `model fetch: HTTP <status>` at that stage.
  - Post a small `started` record (detector, ORT version, stage list) before each probe, so a crash shows up as started-without-finished.
  - State in `vad_probe.md` that a 30 s pass does not rule out the cited leak, and add an optional long run (for example `?seconds=1800`) that records `WebAssembly.Memory` size for TEN and the call count reached.
- **Verification.** The headless run with the model removed reports `stage = "model fetch"` and the 404. A forced `location.reload()` mid-probe leaves a `started` record.

### M1-ipad-010-R26-F06 — Minor — per-call timing caveats are not recorded or stated

- **Where.** `tools/ipad_bench/vad.js:26-34` (`environment`), `:86-96`, `src/bench/vad_core.js:143-154`; `validation/vad_probe.md:123-131`.
- **Requirement.** Packet Q5: "Will it measure what it claims?"
- **Evidence.**
  - **Clock granularity.** The page is not cross-origin isolated (`crossOriginIsolated false` in every saved result), so `performance.now()` is coarsened. WebKit has used about 1 ms; I could not confirm iPadOS 27's value offline.
    - TEN's true per-call time on this PC is 0.088 ms median. Silero's is 0.27 ms.
    - `r26\exp\quant.mjs` floors the PC's real per-call times to 1 ms. Medians become 0.000 for both and p95 1.000. Even at 5× slower (TEN 0.44 ms) the median is 0.000.
    - The real-time factor, the maximum and the over-budget count survive.
    - Nothing in the result records the clock's granularity, so a reader cannot tell a 0.00 median from a quantised one.
  - **Warm-up.** On the PC the first Silero call took 32.9 ms against a 32 ms budget. `max_ms` and `over_budget` include warm-up calls, though `first_calls_ms` is saved separately.
  - **Pacing.** Calls run back to back. Live calls arrive once per 32/16 ms, when the CPU may be in a lower-performance state. The record does not say that per-call cost under real-time pacing is not measured here.
  - **`wasm_simd`.** The field is `typeof WebAssembly === 'object'` (`vad.js:30`). That reports WebAssembly, not SIMD.
- **Failure scenario.** The iPad result reads "median 0.00 ms, p95 1.00 ms". It is reported as "TEN VAD costs nothing / Silero p95 1 ms", and the later live budget is planned on those numbers.
- **Proposed fix.**
  - Record timer granularity (the smallest nonzero difference of consecutive `performance.now()` reads) in `environment`.
  - Add block timing: wall time per 50 calls ÷ 50.
  - Report median and p95 excluding the first 5 calls.
  - Rename `wasm_simd` to `wasm_present`, or test SIMD with `WebAssembly.validate` on a tiny SIMD module.
  - Add one sentence to `vad_probe.md` that pacing is back to back.
- **Verification.** The saved JSON has `timer_granularity_ms` and block-timed figures. With a 1 ms clock simulated (as in `quant.mjs`), the block mean is within 10% of the true mean.

### M1-ipad-010-R26-F07 — Minor — the sanity values cannot reveal wrong Silero wiring

- **Where.** `tools/ipad_bench/vad.js:49-59`, `:98`; `validation/vad_probe.md:129-130`.
- **Requirement.** Packet Q5: "Is the sanity check honestly described as not accuracy?" Also "The Silero tensor shapes and the state carried between calls."
- **Evidence.** The labelling is honest. But there is no criterion, and `r26\exp\sens.mjs` (same model and runtime, Node) shows the numbers cannot catch the wiring errors that matter:

  | Wiring | Mean quiet | Mean active |
  |---|---|---|
  | as in `vad.js` | 0.0075 | 0.0884 |
  | state reset every call | 0.1377 | 0.3512 |
  | context zeroed | 0.0098 | 0.1373 |

  A broken state carry looks *more* responsive. Python ORT with Silero's wrapper logic gives exactly 0.0075 / 0.0884 (`r26\exp\pyref.py`). So a reference value exists, and would also check that ORT computes the same numbers under iPadOS 27's WebAssembly, the concern the prior work raises.
- **Failure scenario.** A later edit breaks the state carry. The probe still says PASS with a "healthy-looking" active mean, and the live stage inherits the bug.
- **Proposed fix.**
  - Store reference outputs for the probe signal (for example the first 20 Silero outputs and both means, from Python ORT; the same for TEN from Node).
  - Have the page record `max_abs_diff` against them.
  - Call it a numerics/wiring check: still not accuracy.
- **Verification.** Revert the `state = out.stateN` line in a scratch copy; the page's saved result shows a large `max_abs_diff`.

### M1-ipad-010-R26-F08 — Minor — test gaps in `vad_core` and the vendor-route tests

- **Where.** `tests/test_vad_core.mjs:21-59`, `tests/test_vad_assets.py:1-6`, `:44-48`; `tools/bench_server.py:288` (`{**routes(root), **vendor}`), `:501-503`; `tools/fetch_vad_assets.py:66`.
- **Requirement.** Packet Q6: "are the tests strong enough? Revert a few key lines and check that the tests fail."
- **Evidence.** `r26\myrev.py`, 35 reverts (23 in `vad_core.js` against `test_vad_core.mjs`; 12 in `bench_server.py` / `fetch_vad_assets.py` against `test_vad_assets` + `test_bench_server`), baselines pass, **26 caught, 9 missed**. The misses:
  - **Decimate mode ignoring the global count** (`i % 3` instead of `(inCount + i) % 3`) passes. The chunk-invariance test covers only FIR mode. With 128-sample AudioWorklet blocks, that bug gives 43 outputs per 128 inputs: 16 125/s instead of 16 000, an index map drifting about 7.8 ms per second.
  - **FIR or decimation phase shifted by one input sample** (`n % 3 === 1`) passes. The impulse test puts the impulse at 1500 = 3·500, but the group delay 31 is not a multiple of 3, so the best output is already 1 sample off and the ±1 tolerance absorbs a further shift.
  - **Cutoff raised to 10 kHz** passes. Only 12 kHz is tested for aliasing.
  - Harmless misses: Hann vs Blackman, `>` vs `>=` for over-budget.
  - **Server and fetch-tool reverts that pass:**
    - `"routes": routes(root)`, which drops every vendor route from the running server, so the probe could not load any detector;
    - removing the `not served:` print in `main`;
    - making `--check` download (`if state != "ok":`), which breaks the documented "download nothing" promise and would touch the network.
  - `test_vad_assets.py:4-5` says "the server is checked on loopback with temporary files", but no test starts a server or GETs a vendor route.
  - `test_the_real_manifest_is_pinned…` rejects only `/main/` and `@latest`. `/master/`, `refs/heads/` or an unversioned `onnxruntime-web/dist/` URL would pass.
- **Failure scenario.** The decimate comparison mode, which the plan uses to compare against Silero's own resampling, silently drifts in the live stage. Its "where speech ended" indices are then wrong by hundreds of milliseconds after a minute, with all tests green.
- **Proposed fix.**
  - Run the chunk-invariance test for both modes, including 128-sample chunks, with an exact count of 16 000 per 48 000.
  - Put the impulse at an input index ≡ 31 (mod 3), such as 1531, and require `inputIndexOf(best) === 1531` exactly.
  - Add an alias check at 9–10 kHz (gain < 0.01).
  - Add one `make_server` GET test for a vendor route (200, right type) and a refused one (404).
  - Require a version or a 40-hex commit in every URL by regex.
  - Add a test that `main(["--check"])` never calls the opener.
  - Add a test that `main` prints each `vendor_problems` entry.
- **Verification.** Rerun `r26\myrev.py`. The decimate, phase, cutoff, merge, print and `--check` reverts fail.

### M1-ipad-010-R26-F09 — Minor — the Node evidence has no command or script

- **Where.** `validation/vad_probe.md:78-82`, `:157`.
- **Requirement.** EGM §6: evidence with "command, working directory, tool/dependency versions, exit result".
- **Evidence.** "Silero loaded in about 270 ms, and TEN VAD ran at 0.094 ms per 16 ms hop" and the `PASS` row have no command and no script in the repository. I found matching scripts only in the coordinator's scratch area (`scratchpad\m008\ortnode.mjs`, `tennode.mjs`), which the record does not cite. They hard-code the production path. My Node runs gave 0.27 ms/call (Silero) and 0.088 ms/hop (TEN), consistent with the claim.
- **Failure scenario.** The later accuracy checkpoint relies on "exactly the runtime the iPad uses" under Node. Without the script, nobody can rerun or extend the claim.
- **Proposed fix.** Commit a small `tools/vad_node_check.mjs`, or cite the scratch path with Node version and exit result in the evidence row.
- **Verification.** The row names a runnable command, and running it reproduces "both load and run".

## Open research decisions / evidence gaps

- **Research-owned (correctly recorded as gates, not defects):** the English protocol, population, materials and allocation; the English voice; the per-language detector profile (`goal.md:356-358`). They block stimulus freeze and deployment, not this probe.
- **Licence:** TEN VAD's additional conditions need the university's confirmation before deployment (F03 asks that this become a §14 gate).
- **Evidence gaps for this checkpoint:**
  - the probe on the iPad itself (NOT_RUN);
  - any Safari run;
  - per-call cost under real-time pacing;
  - a session-length run for the cited WebKit memory leak;
  - accuracy and end-of-speech placement in either language (a later checkpoint, as planned).
- **Not checkable here:** every web source and date in `vad_probe.md`.

## Verdict

**PASS_FOR_SCOPE**, for M1-ipad-010 round 1: the decision record (D12 / `goal.md` 0.5), the pinned assets and fetch tool, the server's vendor routes, the no-microphone probe page and `vad_core.js`, as ready for the developer to run `/bench/vad.html` on the iPad.

- There is no Blocker or Major.
  - The probe loads and runs both detectors on both ORT versions (headless; reproduced).
  - Silero is wired as in Silero's wrapper, matching a Python reference exactly.
  - Files missing or mismatched at start cannot be served, and nothing outside the manifest's runtime files is reachable.
  - The regression suites still fail as before (Q7).
- All nine findings are Minor. F05 and F06 are cheap and would make the single iPad run much more informative (a correctly staged failure, a record of a crash, honest timing figures), so I recommend fixing them before that run rather than after. F01–F03 are record fixes; F02 needs the developer's answer.
- **This verdict does not cover:**
  - any measurement on the iPad or in Safari;
  - the correctness of the cited web sources and dates;
  - detector accuracy in either language;
  - the live microphone path;
  - the research approval of the bilingual protocol.
