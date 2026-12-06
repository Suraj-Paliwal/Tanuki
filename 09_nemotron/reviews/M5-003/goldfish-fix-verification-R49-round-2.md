# Goldfish review — M5-003 (scoring page) / fix-verification / R49 / round 2

## Provenance and scope

- **Fresh context:** yes. I am a subagent started without the development conversation. I read `reviewers/GOLDFISH.md`, `AGENTS.md`, `reviews/M5-003/packet-round-2.md`, the R48 round-1 review and `resolution.md`, then the code. I did not read any other round-2 report.
- **Snapshot:** the nine SHA-256 digests in `resolution.md` match, both at the start and at the end of my review (`score_api.py` 183742d9…, `scoring.py` 2eb6ecdf…, `experiment/score.html` 2181c6ac…, `experiment/score.js` 14e3811e…, `experiment/score_core.js` 426692a4…, `tools/experiment_server.py` 507ad462…, `tests/test_score_api.py` f6303338…, `tests/test_score_core.mjs` 91222aca…, `SETUP.md` 70eaf9e4…). Status: **unchanged**. The files are untracked or modified in Git, so no commit hash covers them.
- **Stage and scope:** fix verification of R48-F01 and R48-F02 (Major), with a brief check of F03–F07. Following the packet, I asked of each fix: does it close the finding, would a revert be caught, and did it add a defect? I looked at entries kept or loaded wrongly, the adjudicator's "start from your own sheet" path, the leave-attempt confirmation, and legitimate names being refused.
- **Files inspected:** `experiment/score.js`, `experiment/score_core.js`, `experiment/score.html`, `score_api.py`, `session_store.py` (`SAFE_ID`, `safe_id`, `StoreError`), the score routes in `tools/experiment_server.py`, `tests/test_score_api.py`, `tests/test_score_core.mjs`, `SETUP.md` §5b, and R48's scratch harness (`scratchpad\r48\`).
- **What I ran** (scratch: `C:\Users\suraj\AppData\Local\Temp\claude\d1191bff7cba20a3\141fdcbc-cb95-4015-9edb-c7737d17e303\scratchpad\r49`):
  - `r49\probe.py`: `make_server` on 127.0.0.1:8855 with a temporary data root under `r49\` (deleted afterwards). It covers the F02 rerun, legitimate names, a scorer called "Adjudicated" before any adjudication, a stray legacy `Adjudicated.json`, and Windows device names.
  - `r49\srv.py` (R48's harness on 127.0.0.1:8856, data root `r49\run1`) with `r49\drive.mjs` and `r49\drive_h.mjs`. These drive headless Edge with `--headless=new --mute-audio` on CDP 9350, using real CDP mouse and `insertText` input and handling confirm dialogs over CDP. No audio was audible and no microphone was opened.
  - `r49\mutate.py`: runs `ScoreApiTest` and `ReviewFindingsTest` from `tests/test_score_api.py` against in-memory copies of `score_api.py` with each F02 guard removed. The repository file was not changed. These classes start no server.
  - `node --test tests/test_score_core.mjs`: 3/3 pass.
  - Every process I started has stopped. Nothing listens on 8855–8859 or 9350, and no process has `r49` or CDP 9350 on its command line. `C:\Users\suraj\tanuki-data` was never touched.
  - **NOT_RUN:** the full Python suite (381) and JS suite (171). I also did not run `ScoreRoutesTest`, because it binds an ephemeral port outside the permitted range. No iPad or Safari run.

## My understanding

The scoring page holds one form per open attempt. After R48-F01, changing the scorer ID or the Adjudicate box must never throw away entries the scorer has not saved. An empty or unchanged form loads the saved sheet for the new name. An adjudicator with no adjudicated sheet yet starts from their own scorer sheet. Leaving an attempt with unsaved entries asks first. After R48-F02, the server refuses any scorer name that case-folds to "adjudicated", and any name that matches an existing sheet only in letter case, so no sheet is replaced through Windows' case-insensitive file names. Only the adjudicated sheet is scored.

## Fix verification

### R48-F01: closed for the reported sequence

- **R48's sequence (headless, attempt d1):** I opened the attempt with no ID and marked unit 1 at 90.600 and unit 4 at 91.000. Save answered "Enter your scorer ID first." I clicked into Scorer ID, typed `S1` and clicked Save. The page said "Saved S1.json.", the screen still showed units 1 and 4, and the server held `S1 = [[1,[90.6]],[4,[91]]]`. This matches the resolution.
- **Adjudicate ticked after marking (d2):** the entries were kept, with the message "Your unsaved entries are kept and will be saved as "adjudicated"."
- **Leave-attempt confirmation:** with unsaved entries, clicking another attempt asks "Leave this attempt? Unsaved entries will be lost." Cancel stays on d2 and keeps the mark. OK opens d1 with an empty form. After a successful save, leaving asks nothing.
- **Adjudicator starts from their own sheet (scenario F):** with ID S1 and S1 saved, ticking Adjudicate shows "Started from your sheet "S1": the adjudicated sheet must hold every final decision." with S1's units. Saving with COMPLETE and an onset stored `adjudicated` with S1's units and gave "Outcome COMPLETE: 1 units". Leaving this untouched started-from form asks first, which is correct because nothing is saved as adjudicated yet.
- **Loading when the form is unchanged (scenario H):** I loaded S1's sheet, edited the note and changed the ID to S2: the entries were kept. I then reverted the note and changed the ID to S3: the empty S3 form loaded. Changing back to S1 showed "Loaded the saved sheet "S1"."
- **New defect:** the kept entries can silently replace an existing saved sheet. See F01 below.
- **Would a revert be caught?** No. See F02 below.

### R48-F02: closed

- **Probe on 8855, with S1 and adjudicated saved:**
  - `Adjudicated`, `ADJUDICATED` and `aDjUdIcAtEd` are refused with 400 "tick Adjudicate instead". `s1` is refused with 409 "a sheet named "S1" exists: use exactly that name".
  - Afterwards the files are exactly `S1.json` and `adjudicated.json`, history is empty, and the list shows `outcome COMPLETE, scored True, scorers ['S1']`.
- **Legitimate names are accepted:** `S2`, `A1`, `adj`, `adjudicated2`, `Adjudicator`, `scorer-1`, a re-save of `S1`, and a re-save of `adjudicated`.
- **Before any adjudication (d2):** a scorer called "Adjudicated" is refused, and the adjudicator's save then succeeds.
- **Windows device names:** `CON`, `nul`, `AUX`, `COM1`, `PRN` and `LPT1` saved as ordinary files on this Windows 11 machine and were listed back, and the server stayed up.
- **Page side:** typing `s1` while `S1.json` exists shows an empty form (S1's sheet does not load), and Save is refused with the 409. That advice leads into F01 below.
- **Would a revert be caught?** Removing the case-clash guard makes `test_f02_…` fail. Removing the casefold-"adjudicated" guard does not. See F02 below.

### F03–F07 (Minor): brief check, no new finding

- **F03:** `clockAt` clamps to `[ceil_ms(start), floor_ms(end)]`. For R48's start of 92.5720208, position 0 gives 92.573, which is inside the file. The test covers the start, the end, beyond the end and a negative position.
- **F04:** the new sheet is written to `.<name>.json.partial` and fsynced first. The old sheet is then copied to history and replaced with `os.replace`. The `fsync` failure test keeps the old sheet current. The left-over `.partial` does not match `*.json`.
- **F05:** `_record` returns 409 for unreadable or trial-less records. `test_f05` covers the list, the view and the save.
- **F06:**
  - The driven list shows three separate badges: how the attempt ended, "recording ok" or "recording incomplete", and the scoring state. The gap attempt shows "recording incomplete".
  - The view warns when the upload is incomplete.
  - `SETUP.md` §5b says only the adjudicated sheet is scored, and says why case-only differences are refused.
- **F07:** the tests are present for capability, Origin, the two-segment attempt and the core helpers.

## Findings

### M5-003-R49-F01 — Major — Entries kept across a name change silently replace that name's saved sheet; the F02 refusal message steers the scorer into it

- **Location:** `experiment/score.js` `nameChanged()` lines 135–141, which returns early whenever `unsaved()` is true, and the Save handler lines 194–206, which has no check that the form came from the sheet it replaces. Also `score_api.py` line 164, the message "…exists: use exactly that name".
- **Requirement:** R48-F01's requirement, "a sheet the scorer did not intend must not be stored as their decision". This is also the packet's question "entries kept when they should load".
- **Evidence (headless, CDP real input):**
  - **Scenario D (fresh tab, so no ID):** `S1.json` already held units 1 and 4. I opened d1 (empty form, S1 not loaded) and marked unit 6. Save answered "Enter your scorer ID first." I typed `S1` and clicked Save. On blur the page briefly showed "…kept and will be saved as "S1"", which the Save click immediately overwrote with "Saved S1.json.". The server then held `S1 = [[6,[91.5]]]`: the earlier units 1 and 4 had left the current sheet with no warning that a saved sheet was being replaced.
  - **Scenario E:** with ID `s1` while `S1.json` existed, the form opened empty. I marked unit 2 and saved: "Not saved: a sheet named "S1" exists: use exactly that name". I followed that advice, retyped `S1` and saved: "Saved S1.json.", and the server now held `S1 = [[2,[90.8]]]`, again replacing the saved sheet.
  - **Scenario H:** S1's loaded sheet with one edit, followed by typing `S2`, keeps S1's marks and would save them as S2's independent sheet.
- **Failure scenario:**
  - A scorer goes back to an attempt they already scored. A new tab has no scorer ID (it lives in `sessionStorage`), or they type their ID in a different case. They see an empty grid, add the unit they missed, and supply or correct the ID when the page or server asks. Their stored sheet is replaced by a one-unit sheet.
  - `scorer_agreement` and kappa then use the truncated sheet. The adjudicator's "start from your own sheet" starts from it too.
  - The earlier version exists only in `scores/history/`, which no part of the page shows.
  - In round 1 this sequence lost the new marks. Now it loses the saved ones. Both are silent.
  - The same path, with Adjudicate ticked, replaces an existing `adjudicated.json` once an outcome is chosen.
- **Proposed fix:**
  - At Save, if `view.sheets[name]` exists and the form was not loaded from it (`loadedFrom !== name`), ask before replacing. For example: "A saved sheet "S1" exists and is not what you are editing. Replace it?" with Cancel keeping the entries unsaved.
  - Optionally, in `nameChanged`, offer to load the saved sheet when one exists for the new name.
  - On the page, match `view.sheets` case-insensitively so that `s1` warns before marking.
  - Reword the 409: "a sheet named "S1" exists; if it is yours, enter S1 to load it".
- **Verification:** a headless or DOM-level test of scenario D: with S1 saved, mark with no ID, type S1 and Save. The page must ask, Cancel must leave `S1.json` unchanged, and OK must replace it. Add the same test for the case-only path (E).
- **Scope blocked:** the integrity of stored scorer and adjudicated sheets.

### M5-003-R49-F02 — Minor — The F01 decision logic and one of the two F02 guards are not protected by any test

- **Location:** `tests/test_score_core.mjs` and `tests/test_score_api.py` `test_f02_…`.
- **Requirement:** packet question "would a revert be caught?", and R48-F01's proposed verification ("a headless test that types the ID after marking and clicks Save").
- **Evidence:**
  - **The F01 logic is in `score.js`.** That covers `unsaved()`, `nameChanged()`, the confirm in `open()` and `savedState`. No test imports or loads `score.js`: a grep of `tests/` for `score.js`, `nameChanged` and `unsaved` finds nothing. `test_score_core.mjs` tests only `clockAt`, `formFrom`, `hasEntries` and `buildSheet`. Restoring round 1's unconditional reload in `nameChanged()` would pass every test. The resolution says "The form logic is in experiment/score_core.js with Node tests", but only the helpers are there.
  - **`r49\mutate.py` results** for `ScoreApiTest` + `ReviewFindingsTest` (10 tests):
    - original: 0 failures;
    - casefold-"adjudicated" guard (`score_api.py` lines 145–146) removed: **0 failures**;
    - case-clash guard removed: `test_f02` fails.

    The test saves `adjudicated.json` first, so the clash guard alone refuses "Adjudicated". The casefold guard's own case goes untested: a scorer "Adjudicated" saving before any adjudication. Without that guard, the scorer's `Adjudicated.json` would make the adjudicator's later save fail with a 409, and the suggested name would itself be refused.
- **Proposed fix:**
  - Move the keep-or-load decision into `score_core.js` as a pure function of (form, savedState, name, sheets), and test it there. Alternatively, add the headless sequence to the JS suite.
  - Add a `test_f02` subtest on a fresh attempt: save "Adjudicated" before any adjudication and expect a refusal, then save "adjudicated" and expect success.
- **Verification:** each guard and the keep-or-load rule, when reverted, makes a named test fail.

## Observations (not rated)

- **No prompt on closing or reloading the tab.** There is no `beforeunload` guard, so reloading or closing the tab discards unsaved entries without asking. Only leaving the attempt within the page asks.
- **Comparing scorer sheets while adjudicating.** Once Adjudicate is ticked and the form "started from" a scorer sheet, typing another scorer's ID keeps the current form. The adjudicator cannot view S2's sheet without saving or leaving the attempt (scenario F). This is a usability limit, not a defect against the current text. It relates to the open research question about whether scorers may see each other's sheets.
- **A stray pre-fix `Adjudicated.json` blocks adjudication.** If such a file exists, the adjudicator's save is refused with "use exactly that name", and that name is itself refused. This can only arise from data saved before the fix. Development data only.
- **Speculative `safe_id` issue (not reproduced).** `SAFE_ID` uses `$`, which in Python also matches before a trailing newline. A forged operator request with the name `"S1\n"` may therefore pass `safe_id`. The page trims the ID, so it cannot send this. This is outside the round-1 items and I did not reproduce it.

## Open research decisions / evidence gaps

- Whether scorers may see each other's sheets before adjudication is unchanged from round 1. It gates the scoring-workflow protocol.
- iPad or Safari use of the scoring page, long real recordings, and the full test suites were not covered (NOT_RUN).

## Verdict

**NOT_READY** (for the M5-003 round-2 scope). In the GOLDFISH.md vocabulary this is NEEDS_FIXES.

R48-F02 is closed, and the reported F01 sequence is closed: marks survive typing the ID or ticking Adjudicate, and the leave-attempt confirmation works. However, the F01 fix opened the mirror-image path, R49-F01 (Major). Kept entries silently replace an existing saved sheet under the newly typed name, and the F02 refusal message leads the scorer straight into it. Stored scorer and adjudicated sheets can therefore still change without the scorer's intent. R49-F02 (Minor) is a test gap: neither the F01 rule nor the casefold-"adjudicated" guard would catch a revert. F03–F07 look resolved.

This verdict does not cover the full test suites, iPad or Safari, real recordings, or participant use.
