# Goldfish review — M5-003 (scoring page) / critic + readiness / R48 / round 1

## Provenance and scope

- **Fresh context:** yes. I am a subagent started without the development conversation. I read `reviewers/GOLDFISH.md`, `AGENTS.md`, the packet, `goal.md` §8–§10, `ui/ux.md` §5, then the code. I did not read any other reviewer's report.
- **Snapshot:** packet M5-003. I checked all six SHA-256 digests at the start and again at the end. All match the packet (`score_api.py` 53c817d5…, `experiment/score.html` 2181c6ac…, `experiment/score.js` 75501d0e…, `tools/experiment_server.py` 58d01ddb…, `tests/test_score_api.py` 96ee82c7…, `SETUP.md` 9d53ac02…). Status: **unchanged**. The files are untracked or modified in Git, so no commit hash covers them.
- **Stage and lenses:** security (routes, paths, capability, Host/Origin, body size, logs), correctness (`attempt_view`, `audio_pcm16`, `save_sheet`, `score.js`), blinding, tests and `SETUP.md` §5b.
- **Files inspected:** `score_api.py`, `experiment/score.html`, `experiment/score.js`, `tools/experiment_server.py` (Handler, `_body`/`_json_body`, GET/POST routes, `Relay.finalize`), `session_store.py` (`safe_id`, `attempt_dir`, `finalize_attempt`, `float_wav`), `scoring.py` (all), `experiment/ipad.js` (finalize calls), `tests/test_score_api.py`, `tests/test_experiment_server.py` (ServerTest helper), `SETUP.md` §4–§6, and the scratch harness `scratchpad\scoreui\`.
- **What I ran** (scratch: `C:\Users\suraj\AppData\Local\Temp\claude\d1191bff7cba20a3\141fdcbc-cb95-4015-9edb-c7737d17e303\scratchpad\r48`):
  - `python -m unittest tests.test_score_api -v`: 6/6 OK. Disclosure: `ScoreRoutesTest` reuses `test_experiment_server.ServerTest`, which binds an ephemeral port (`port=0`) on 127.0.0.1, outside the 8850–8854 range. The test stopped it in `tearDown`.
  - `r48\probe.py`: `make_server` on 127.0.0.1:8850 with a temporary data root under `r48\`. It covered the iPad capability, Origin, Host, size, bad ids, case collisions, rapid saves, rounding and malformed records. Results are quoted in the findings below.
  - `r48\srv.py` (127.0.0.1:8851, temporary data root `r48\run1`) and `r48\drive.mjs`: headless Edge with `--headless=new --mute-audio`, CDP 9349. It used one continuous attempt and one with a gap (two segment files). No audio was played and no microphone was opened.
  - Every server and browser I started has stopped. I checked that no process remains with `r48` or 9349 on its command line and that nothing listens on 8850–8854 or 9349. `C:\Users\suraj\tanuki-data` was never touched.
  - **NOT_RUN:** the full Python suite (376) and JS suite (168). Several of their servers bind ephemeral ports. I did not try an iPad or Safari.

## My understanding

The scoring page is an operator-only workspace on the experiment server. It lists every finalized attempt without showing the pause condition. It plays each recording file as 16-bit PCM converted from the stored float WAV, one player per continuous segment, and the stored file is never changed. Each player's position is converted to the session audio clock as file start (start_frame / sample rate) plus `currentTime`, and only clock times are stored. A scorer saves one independent sheet under their own ID. An adjudicator saves `adjudicated.json` with the outcome and deviations, and only that sheet feeds `scoring.score_attempt`. Every save is checked by `scoring.check_sheet` and matched against the attempt's story. The save is atomic, and any earlier version moves to `scores/history/`.

## Findings

### M5-003-R48-F01 — Major — Changing the scorer ID resets the grid, and Save then stores an empty sheet without warning

- **Location:** `experiment/score.js` line 37 (`$('scorer')` `change` → `fillForm()`), lines 123–137 (`fillForm` rebuilds `form` from the saved sheet or from nothing), lines 172–175 (Save reads `$('scorer')`). The same reset happens on the `adjudicate` toggle (line 38).
- **Requirement:** goal §8 "separate scorer entries … evidence timestamps". A sheet the scorer did not intend must not be stored as their decision.
- **Evidence (reproduced headless, `drive.mjs` scenario A):**
  1. Open attempt d1 with the Scorer ID empty (allowed).
  2. Mark unit 1 at 90.700 and unit 2 at 90.800. Two boxes show as credited.
  3. Press Save. It answers "Enter your scorer ID first." (as designed).
  4. Click into Scorer ID, type `S1` (real CDP input events) and click Save. The input blurs, `change` fires before `click`, and `fillForm()` replaces the form with an empty one. The click handler then saves that empty form.
  - Result: `Saved S1.json.`, 0 credited on screen, and the sheet on the server is `[[1,false,[]],[2,false,[]],…,[7,false,[]]]`.
- **Failure scenario:** a scorer on a fresh tab scores first and fills in the ID when the page asks for it. That is exactly the order the page's own message suggests. Their marks are lost, and a valid all-uncredited sheet is stored as theirs. `scorer_agreement` uses the first two independent sheets, so this silently lowers agreement and kappa. The same reset hits anyone who corrects a typo in their ID after marking. Ticking Adjudicate after marking also clears the grid (seen in scenario B). There the outcome reset makes the server refuse the save, so it fails loudly rather than silently.
- **Proposed fix:** do not reload the form on a scorer-ID change while the form has unsaved edits. Either ask before replacing, or read the ID only at Save and load an existing sheet only when the attempt is opened or on an explicit "Load" action. Alternatively, disable the marking controls until an ID is entered.
- **Verification:** a headless test that types the ID after marking and clicks Save, then checks that the stored sheet keeps the marks. The same test for toggling Adjudicate.

### M5-003-R48-F02 — Major — Sheet names that differ only in letter case collide on Windows; a scorer called "Adjudicated" moves the adjudication aside

- **Location:** `score_api.py` lines 130–158 (`name == "adjudicated"` is case-sensitive; `safe_id` accepts any case; `target.exists()` and `os.replace` act on a case-insensitive NTFS name). `attempt_view` and `list_attempts`/`load_attempts` key sheets by `f.stem` and treat only the exact stem `adjudicated` as the adjudicator.
- **Requirement:** packet §1 "overwrite a sheet without keeping the earlier one" and the scorer/adjudication separation (goal §8). The deployment PC runs Windows (`SETUP.md`).
- **Evidence (`probe.py`, port 8850):**
  1. Save `S1`, then save `adjudicated` (COMPLETE, scored 2).
  2. POST name `Adjudicated` with a scorer sheet whose `scorer_id` is `Adjudicated`. The server answers 200 `saved Adjudicated.json`.
  3. The scores directory now holds `Adjudicated.json, S1.json`, and history holds `Adjudicated-20261205T…json`, which is the former `adjudicated.json`.
  4. `list_attempts` → `outcome None, scored False, scorers ['Adjudicated', 'S1']`.
  5. Next, POST name `s1` with `scorer_id` `s1`. `S1.json` moves to history and `s1.json` replaces it.
- **Failure scenario:** a scorer types "Adjudicated" or "ADJUDICATED" in the free-text Scorer ID box. Or a second scorer is "s1" next to "S1". The adjudicated decision, or another scorer's sheet, leaves the current set without warning: the attempt becomes unadjudicated, a bogus independent scorer appears, and agreement pairs change. The earlier file survives only in history, and the response never says it displaced another person's sheet. The page also cannot load `S1.json` when the user types `s1`, because `view.sheets` is keyed case-sensitively. So the scorer starts from an empty form and overwrites it.
- **Proposed fix:** normalise scorer IDs, for example uppercase, or restrict them to `[A-Z0-9_-]`. Reject any scorer name that case-folds to `adjudicated`. Refuse a save when an existing file's exact stem differs from `name` (compare `casefold()` against the directory listing).
- **Verification:** tests on a case-insensitive filesystem: save `adjudicated` then `Adjudicated` → refused, adjudication intact. Save `S1` then `s1` → refused, or treated as the same normalised scorer.

### M5-003-R48-F03 — Minor — "Mark now" rounding can put a mark just outside its own file, which sends the attempt to NEEDS_REVIEW

- **Location:** `experiment/score.js` line 155 (`+t.toFixed(3)`) and line 168 (onset); `scoring.py` lines 305–311 (spans, tolerance 1e-6).
- **Evidence:** a segment file with `start_frame = 90 s·48000 + 123457` starts at 92.5720208 s. A mark at player position 0 is stored as 92.572, which `probe.py` reports as outside every span (`inside? False`). At a file's last sample, rounding up can do the same.
- **Failure scenario:** after a gap, the participant speaks a unit right at the start of part 2. The scorer seeks part 2 to 0 and presses Mark now. The adjudicated attempt becomes NEEDS_REVIEW with "time(s) outside the recording … file positions need file_to_clock", which wrongly suggests a conversion error. (In the driven gap attempt the start was a whole number of milliseconds, so it did not trigger there.)
- **Proposed fix:** clamp the rounded time to `[f.start, f.start + f.duration]`, or keep more precision (for example 6 decimals).
- **Verification:** a unit test of the conversion at position 0 and at `duration` for a start that is not a whole millisecond.

### M5-003-R48-F04 — Minor — The history move happens before the new file is written, so a failed write leaves no current sheet

- **Location:** `score_api.py` lines 148–158. Order: `os.replace(target → history)`, write and fsync `.partial`, `os.replace(tmp → target)`.
- **Evidence:** found by inspection; I did not inject a fault.
- **Failure scenario:** any error between the two replaces drops the request (only `StoreError` is caught in `do_POST`) and leaves no `<name>.json` in place. Possible errors: disk full, AV or indexer holding the file, `PermissionError`. If the sheet was `adjudicated`, the attempt silently becomes unadjudicated. The data still exists in history, so nothing is lost, but the current state regresses.
- **Proposed fix:** write and fsync the temporary file first. Then copy (or hard-link) the current file into history. Then `os.replace(tmp, target)`.
- **Verification:** a test that makes the temporary write fail (monkeypatch `open`) and asserts the earlier `<name>.json` is still current.

### M5-003-R48-F05 — Minor — One malformed `trial.json` breaks the whole attempt list; unexpected errors drop the connection instead of returning an error

- **Location:** `tools/experiment_server.py` GET score routes (lines 488–500; only `StoreError` and `ValueError` are caught) and `do_POST` (only `StoreError`). The input is `Relay.finalize` (lines 361–367), which stores the iPad's `record` unvalidated. `score_api.attempt_view` and `save_sheet` call `rec.get("trial", rec).get(...)`.
- **Evidence (`probe.py`):** an attempt whose `trial.json` is `{"trial": null, …}` makes `GET /api/op/score/attempts` and `/attempt` drop the connection (`RemoteDisconnected`). The server prints `TypeError: 'NoneType' object is not iterable` and `AttributeError`. The list works again once that attempt is removed. A `trial.json` that cannot be parsed makes `save_sheet` raise `JSONDecodeError`, which `do_POST` does not catch.
- **Failure scenario:** the participant-capability client finalizes with `record: null` (a client bug or a forged request). From then on the scoring page shows "Cannot list attempts: Failed to fetch" for every attempt in the data root. This is contrary to the "a file that cannot be read is reported and skipped; it never stops the rest" principle (R45-F05).
- **Proposed fix:** in `list_attempts`, `attempt_view` and `save_sheet`, treat a non-dict `trial` as an unreadable record: list it with a problem, or return 422/500 JSON. Have `Relay.finalize` require `record` to be an object. Return JSON 500 for unexpected exceptions on `/api/op/score/*`.
- **Verification:** a test with `trial: null` and with an invalid JSON `trial.json` next to a good attempt. The list returns 200 with the good attempt and one problem.

### M5-003-R48-F06 — Minor — The list and view do not show terminal and integrity status separately; the adjudicator's job is under-specified

- **Location:** `score.js` `badge()` (lines 40–46) shows a single state. `list_attempts` returns `terminal` but no integrity fields. `attempt_view` returns `recording_continuous` but not `upload_complete`, `gaps` or upload problems. `SETUP.md` §5b paragraph 3.
- **Requirement:** `ui/ux.md` §5 "Trial list shows completion candidate/aborted/fault/timeout and integrity status independently", and "separate independent scorer entries … final score and adjudication".
- **Evidence:**
  - The driven list shows only "not scored", "1 sheet(s)" or "scored 2". An incomplete upload appears only in the problems line after an adjudicated save.
  - The adjudicated sheet starts empty, and `score_attempt` uses only `adjudicated.units` and its onset. `SETUP.md` says the adjudicator "sets the outcome and saves the final decisions". It does not say that the adjudicator must re-mark every credited unit with evidence and the onset, or that the scorers' sheets do not feed the score.
- **Failure scenario:** an adjudicator follows §5b literally: tick Adjudicate, choose TIMEOUT, save. The attempt is then scored as 0 units without warning. With COMPLETE, the missing onset makes it NEEDS_REVIEW. To compare scorers, the adjudicator must switch IDs, which hits F01 and F02.
- **Proposed fix:**
  - Show the terminal reason and upload/continuity state as separate columns or badges.
  - Have `SETUP.md` §5b and the page state that the adjudicated sheet is the scored record and needs every unit decision, evidence and onset.
  - Optionally offer "start from scorer X's sheet" and a read-only comparison of the independent sheets.
- **Verification:** a headless check that the list shows ABORTED/FAULT and "upload incomplete" for such fixtures; a review of the revised §5b wording.

### M5-003-R48-F07 — Minor — Tests do not cover the participant-capability rejection, the gap case or the page logic

- **Location:** `tests/test_score_api.py`.
- **Requirement:** goal §9 "the server rejects any … scoring … request made with the participant capability … Include rejection tests".
- **Evidence:**
  - `test_every_scoring_route_needs_the_operator` covers only an absent credential. My probe confirms the routes are safe today: iPad capability → 403 on all three GETs and on the POST; foreign Origin → 403; no Origin → 403; bad Host → 421; sheet over 64 KB → 413. No regression test protects those results.
  - No test uses a multi-segment attempt (`files[1]`, `start` of part 2, `audio_pcm16` index 1).
  - No JS test covers `score.js`: clock conversion, form reload (F01), rounding (F03).
- **Proposed fix:** add a `cap=` rejection subtest per score route, a foreign-Origin POST subtest, a two-segment fixture for `attempt_view` and `audio_pcm16`, and a small headless or JSDOM test of `now()`/Mark now and of the ID-change behaviour.
- **Verification:** the new tests fail on a deliberately broken route or check.

### Checked with no finding

- **Operator-only routes.** Every `/api/op/score/*` route goes through `_operator()` (bearer header, `hmac.compare_digest`). The iPad capability header is never consulted for them (403 confirmed).
- **Paths.** Session, trial and attempt ids go through `safe_id` in `attempt_dir` (`..`, `a/b`, `a\b` → 400). The file comes from the server-written `upload.files[index]` with a bounds check and `Path(name).name == name`. The sheet name goes through `safe_id` or is exactly `adjudicated`. I found no read or write outside the attempt folder. Apart from F02, history is kept: six rapid saves produced five distinct history files on Python 3.13.9.
- **Body size.** `MAX_JSON` is 4 MB for the request; each sheet is limited to 64 KB.
- **Logs.** Request lines carry ids only, the token travels in a header, and the `#op` fragment is dropped from the URL. Responses carry no speech or threshold.
- **`audio_pcm16`.** It requires format 3 at 32-bit, walks the chunks, keeps the channel count and rate, and leaves the source byte-identical (test).
- **Several segment files.** The gap attempt showed two players labelled "session clock 90.000 to 92.000" and "93.000 to 95.000". Marks at part 1 position 0.9 → 90.900 and part 2 position 0.5 → 93.500. The Completion marker seeked part 2 to 1.799999 → 94.800. The adjudicated save gave "COMPLETE: 2 units (initial 1, after the encouragement 1)", consistent with `score_attempt`, plus the non-continuous problem.
- **Loading an existing sheet.** Reopening as S1 shows "Loaded the saved sheet "S1"".
- **`save_sheet` result.** It is the same `score_attempt` call that `load_attempts` makes, with the same sheet checks.
- **XSS.** All dynamic text goes through `textContent` or element properties. The only interpolated selector is the numeric `f.index`.
- **Blinding.** `threshold_s` appears in no score response or page text. The type is not shown. The encouragement marker is inherent, and `ui/ux.md` accepts it.
- **No scoring during recall.** Only attempts with a finalized `trial.json` are listed.

## Open research decisions / evidence gaps

- **Independence between scorers is procedural only.** `attempt_view` returns every saved sheet to any operator, and typing another scorer's ID shows their sheet. If the protocol requires scorers not to see each other's sheets before adjudication, that is a research or process decision that affects the scoring workflow gate. It is not a code defect against the current goal text.
- **Not covered on a device.** Real recordings of several minutes (memory and latency of the PCM conversion) and Safari or iPad use of the scoring page. The page is intended for the researcher's device.

## Verdict

**NOT_READY.** This covers the M5-003 snapshot listed above.

Two Major findings affect stored scoring data:
- **F01:** a scorer-ID change silently replaces the marks with an empty sheet that is then saved.
- **F02:** case-insensitive sheet-name collisions on the Windows deployment can move the adjudicated decision or another scorer's sheet out of the current set.

Security posture is sound in what I exercised: operator-only routes, capability refusal, Host/Origin checks, path confinement and size limits. Clock conversion across several segment files works, and so do blinding and XSS hygiene. F03–F07 are Minor.

This verdict does not cover the full test suites (NOT_RUN), iPad/Safari behaviour, long real recordings, `scoring.py` and `export_results.py` beyond their use here, or participant use.
