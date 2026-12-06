# Goldfish review — M5-003 (scoring page) / fix-verification / R50 / round 3

## Provenance and scope

- **Fresh context:** yes. I am a subagent started without the development conversation. I read `reviewers/GOLDFISH.md`, `AGENTS.md`, `reviews/M5-003/packet-round-3.md`, `resolution.md` and the R49 round-2 report, then the code. I did not read any other round-3 report.
- **Snapshot:** the seven round-2 SHA-256 digests in `resolution.md` match, both at the start and at the end of my review:
  - `score_api.py` 3eaa53d6…
  - `session_store.py` 7834e6e8…
  - `experiment/score.js` f01fda50…
  - `experiment/score_core.js` 2b1004cf…
  - `tools/experiment_server.py` 89aef66d…
  - `tests/test_score_api.py` e120b701…
  - `tests/test_score_core.mjs` 24e0c813…

  The round-1 digests of the files that round 2 did not change also still match: `scoring.py`, `experiment/score.html` and `SETUP.md`. Status: **unchanged**. These files are untracked or modified in Git, so no commit hash covers them.
- **Stage and scope:** fix verification of M5-003-R49-F01 (Major). For each fix I asked whether the server's version check closes R49's scenarios whatever the page does, whether a revert would be caught, and whether the fix added a defect. The defects I looked for were:
  - a legitimate save being refused, after a save, after Adjudicate starts from a scorer sheet, or after a reload;
  - the version being computed on different bytes from those saved;
  - problems with two tabs.

  I also did a brief check of R49-F02 and the two R49 notes. I did not reopen any other item.
- **Files inspected:**
  - `score_api.py`, in full;
  - `experiment/score.js` and `experiment/score_core.js`, in full;
  - the `/api/op/score/sheet` route in `tools/experiment_server.py`;
  - `SAFE_ID` and `safe_id` in `session_store.py`;
  - `tests/test_score_api.py` (`test_f02_…`, `test_r49_f01_…`, `test_r49_f02_…`, the trailing-newline test and `test_f04_…`);
  - `tests/test_score_core.mjs`;
  - R49's harness (`scratchpad\r49\`).
- **What I ran** (scratch: `C:\Users\suraj\AppData\Local\Temp\claude\d1191bff7cba20a3\141fdcbc-cb95-4015-9edb-c7737d17e303\scratchpad\r50`):
  - `node --test tests/test_score_core.mjs`: 5/5 pass.
  - `r50\mutate.py`. This runs `ScoreApiTest` and `ReviewFindingsTest` (13 tests, no server) against in-memory mutated copies of `score_api.py`. The repository file was not changed. Results are under R49-F02 below.
  - `r50\jsmut\`. This holds scratch copies of `score_core.js` with `replacing().ask` forced false, and with the keep rule in `onNameChange` removed, run against a copy of `test_score_core.mjs`.
  - `r50\srv.py`. This is R49's harness with the port changed to 127.0.0.1:8860. Its temporary data root is `r50\run1\data`, which I kept as evidence.
  - `r50\drive.mjs`. This drives headless Edge with `--headless=new --mute-audio` on CDP 9351. It uses real CDP mouse and `insertText` input, answers confirm and beforeunload dialogs over CDP, and opens a second real tab through `Target.createTarget`. No microphone was opened.
  - Every process I started has stopped: the server task was stopped and Edge was killed by the driver. No process has `r50` or `--remote-debugging-port=9351` on its command line, and nothing listens on 8860–8864 or 9351; only TIME_WAIT entries remain. The browser profile was deleted. `C:\Users\suraj\tanuki-data` was never touched.
  - **NOT_RUN:**
    - The full Python suite (384) and JS suite (173).
    - `ScoreRoutesTest`, which binds an ephemeral port outside the permitted range.
    - Any iPad or Safari run.

## My understanding

An operator scores one attempt per form on the scoring page. A saved sheet (a scorer's independent sheet, or the single scored `adjudicated` sheet) must never be replaced unless the person intends it. The page records which saved sheet the form was loaded from (`loadedFrom`). When a save would replace a different saved sheet, the page asks first. Every save sends the version (SHA-256) of the sheet it replaces, or none for a new sheet. The server refuses with 409 a save whose `replaces` does not match the file's current bytes. That covers a page that never saw the sheet, a sheet changed in another tab, and a sheet that has disappeared. Case-only name clashes, and any spelling of "adjudicated" used as a scorer ID, remain refused.

## Fix verification

### R49-F01: closed for the reported scenarios

Results of the headless run, in the order of `drive.mjs`:

- **Scenario D (fresh form typed under an existing name).** S1 on d1 already credited units 1, 4 and 5. After a reload with no ID, I opened d1 (empty form), marked unit 6 and saved. The page answered "Enter your scorer ID first." I typed `S1`. The message read: "Your unsaved entries are kept and will be saved as "S1". A saved sheet "S1" exists: you will be asked before it is replaced." On Save, the confirm asked "A saved sheet "S1" already exists (3 unit(s) credited) and is not the one shown here. Replace it…?". I answered Cancel: the page said "Not saved." and the server still held `[1,4,5]` with an unchanged version.
- **Server alone.** A direct POST of S1 without `replaces` returns `409 a saved sheet "S1" exists that this page did not open`.
- **Scenario E ("s1", then "S1").**
  - With the ID `s1`, the form opened empty. I marked unit 2. Save gave "Not saved: a sheet named "S1" already exists: to work on it, type exactly "S1" with an empty form so it loads; otherwise choose another ID".
  - I retyped `S1`. The keep message promised a question. Save asked: Cancel kept `[1,4,5]`; OK replaced the sheet with `[2]`. The old sheet is in `scores/history/`.
  - A further save after that confirmed replacement asked nothing and succeeded, which is correct.
- **Does the server close these "whatever the page does"?** Only partly, and by design. `attempt_view` lists every sheet's version, so in D and E the page always holds S1's version. The server accepts whenever the page sends that version. The server check therefore closes the scenarios against:
  - a page that does not send a version (old or cached code, a forged request);
  - a stale view (shown in the two-tab run below).

  The server cannot tell a confirmed replacement from an unconfirmed one. That guard is the page's confirm. Its decision (`replacing`) is tested. Its wiring in `score.js` lines 200–209 is not tested (see Observations).
- **Would a revert be caught?**
  - Removing the server version check fails `test_r49_f01_…`. Weakening it to apply only when `replaces` is given also fails that test.
  - Forcing `replacing().ask` to `false` fails the R49-F01 JS test.
  - Removing the keep rule in `onNameChange` fails the R48-F01 JS test.
- **Legitimate saves are not refused.** Each of these saved with no dialog and no 409:
  - **L1:** re-saving after a save.
  - **L2:** after a reload that keeps the ID. The sheet loaded, I edited it and saved.
  - **L3:** Adjudicate started from scorer sheet S1. I saved the adjudicated sheet, then saved it again after an edit.
  - Saving again after a confirmed replacement.
- **Is the version computed on the same bytes as those saved?** Yes. `save_sheet` returns `sha256(body)`, and `body` is exactly what is written to `.partial` and moved with `os.replace`. `attempt_view` hashes the file's raw bytes. The successive saves above would have been refused if these differed.
- **Two tabs (real second tab B).**
  - A and B both loaded S1. B saved. A then edited and saved, and was refused with 409 "the saved sheet "S1" has changed or no longer exists: reopen the attempt". The server kept B's version.
  - B then created a new sheet S9. A's later save of its own S9 was refused with 409 "a saved sheet "S9" exists that this page did not open".
  - Both are correct refusals; the recovery path is noted under Observations.
- **New defect:** a keep message that promises a question the page then does not ask. In one path this lets an adjudicator's edits replace their own independent sheet. See F01 below.

### R49-F02: closed for what it named, but one coverage has gone

The fix added `onNameChange` and `replacing` to `score_core.js`, both tested. `test_r49_f02_…` now catches removal of the casefold-"adjudicated" guard; my mutation run fails it in both runs. However, removing the case-clash guard is no longer caught (see F02 below).

### R49 notes

- **`safe_id` trailing newline:** `SAFE_ID.fullmatch` is used, and `test_an_id_with_a_trailing_newline_is_refused` covers it.
- **Prompt on reload or close:** reloading with unsaved entries raised a `beforeunload` dialog in the run (logged as `[A] beforeunload`).

## Findings

### M5-003-R50-F01 — Minor — The keep message promises "you will be asked" when the page will not ask; an adjudicator's edits then replace their own scorer sheet without a question

- **Location:**
  - `experiment/score.js`: `nameChanged()` lines 140–141 (keep message) and lines 145–147, where the started-from branch sets `loadedFrom = source`, the scorer's sheet, while `savedState = null`.
  - `experiment/score_core.js`: `replacing()`.
- **Requirement:** R49-F01's resolution: "a saved sheet is never replaced silently… Saving over a sheet it did not load asks first", together with the message's own promise.
- **Evidence (headless, scenario I, attempt d2):**
  1. With ID S1, I saved S1 on d2 with unit 1.
  2. I ticked Adjudicate: "Started from your sheet "S1"…".
  3. As adjudicator, I un-credited unit 1 and credited unit 3.
  4. I unticked Adjudicate. The message read: "Your unsaved entries are kept and will be saved as "S1". A saved sheet "S1" exists: you will be asked before it is replaced."
  5. I clicked Save: "Saved S1.json. [no dialog]".

  The server's S1 on d2 is now `[3]`; the history copy holds `[1]`. The cause: the started-from load sets `loadedFrom = 'S1'`, so `replacing({name:'S1', loadedFrom:'S1'})` returns `ask:false`. The message, meanwhile, is chosen only by `view.sheet_versions[name]` existing, not by whether `replacing` will ask.

  The same false promise appears in an ordinary path: load S1, edit, type S2, then type S1 again. That save is harmless, since it is the scorer's own sheet, but the message is still wrong.
- **Failure scenario:** a scorer who also adjudicates starts the adjudicated sheet from their own sheet. They change decisions after hearing or reading the other scorer, then untick Adjudicate, for example to "go back to my sheet". They click Save, trusting the message's "you will be asked" as a safety net. Their independent sheet now holds adjudication-influenced decisions, and `scorer_agreement` and kappa are computed on it. The original survives only in `scores/history/`, which the page does not show.
- **Why Minor:**
  - It needs an untick after adjudicator edits, then a Save.
  - The message names S1 as the destination.
  - The old sheet is kept in history.
  - The adjudicated sheet, which is the one scored, is not affected.
- **Proposed fix:**
  - In the started-from branch, record the source separately (for example `startedFrom = source`) and keep `loadedFrom = null`. Unticking then makes `replacing` ask before S1 is replaced. Starting from S1 is unaffected, because `adjudicated` is not in the versions yet.
  - Build the keep message from `replacing({name, loadedFrom, versions}).ask`, so it promises a question only when one will be asked.
- **Verification:**
  - A `test_score_core.mjs` case: after the started-from load state, `replacing({name:'S1', …})` returns `ask:true`.
  - A rerun of scenario I: the save asks, Cancel leaves S1 unchanged, OK replaces it.
- **Scope blocked:** none for the adjudicated (scored) sheet. The finding concerns the integrity of independent sheets on a narrow path.

### M5-003-R50-F02 — Minor — A revert of the case-clash guard is no longer caught: on Windows the new version check masks it

- **Location:** `score_api.py` lines 171–174 (the clash guard) and `tests/test_score_api.py` `test_f02_…`.
- **Requirement:** R49-F02, "each guard, when reverted, makes a named test fail". The resolution claims "Removing the version check, the guard, or the `fullmatch` below each fails the tests".
- **Evidence:** in `r50\mutate.py`, with `if clash:` replaced by `if False:`, `ScoreApiTest` and `ReviewFindingsTest` run 13 tests with **0 failures**. In round 2, R49 found that `test_f02` failed under this mutation.

  The new version check is what now refuses `s1`. `test_f02` saves `s1` without `replaces`. On NTFS, `target.exists()` for `s1.json` finds `S1.json`, so `current != None` gives a 409 "did not open" before any write. The test asserts only that a `StoreError` is raised, so it passes without the clash guard.
- **Failure scenario:** a later edit drops the clash guard, and every test stays green.
  - On Windows, a scorer typing `s1` then gets "a saved sheet "s1" exists that this page did not open". That is a misleading name, and the message gives no instruction.
  - On a case-sensitive data root (macOS or Linux), `s1.json` and `S1.json` would coexist, and one person would count as two scorers in the agreement statistics.
- **Proposed fix:** in `test_f02_…`, assert the clash guard's own outcome: status 409 and the message containing `type exactly "S1"`. Optionally also call it with `replaces` set to S1's version, so that only the clash guard can refuse.
- **Verification:** rerun the mutation. The clash-guard removal must fail a named test.
- **Scope blocked:** none (test coverage only).

## Observations (not rated)

- **Recovering from a stale-version 409 costs the tab's entries.** After "has changed or no longer exists: reopen the attempt", reopening asks "Leave this attempt? Unsaved entries will be lost." In the run, OK discarded tab A's edits. Refusing is the right default. A gentler path would be to refetch the versions and offer "replace the newer version?". The "did not open" 409 (scenario S9) gives no next step at all.
- **Server versus page responsibility.** The confirm in `score.js` lines 200–209 is the only guard against an unintended replacement when the page holds the version. Only its decision function is tested. Deleting the `if (rep.ask) {…}` block would pass every test, and the server would accept the save. That matches what R49-F02 asked for (a pure-function test), so I do not rate it.
- **Prototype-key IDs (cosmetic).** `constructor`, `toString`, `valueOf` and `hasOwnProperty` pass `safe_id`. `sheets[name]` and `view.sheet_versions[name]` on the parsed JSON objects are then truthy. The page says "Loaded the saved sheet "constructor"" for a sheet that does not exist, and the keep message mentions a saved sheet that does not exist. By reading the code, the save itself still goes through as a new sheet: the function-valued `replaces` is dropped by `JSON.stringify`. No data is affected. An `Object.hasOwn` check would remove it.

## Open research decisions / evidence gaps

- Whether scorers may see each other's sheets before adjudication is unchanged. It gates the scoring-workflow protocol, and F01's research impact depends on it.
- NOT_RUN: the full test suites, `ScoreRoutesTest`, iPad or Safari use, and real recordings.

## Verdict

**PASS_FOR_SCOPE** (M5-003 round 3: R49-F01, R49-F02 and the R49 notes).

R49-F01 is closed:
- R49's scenarios D and E now ask before replacing, and Cancel leaves the saved sheet untouched.
- The server refuses saves that do not carry the current version: no version, a stale version from another tab, or a sheet that has disappeared.
- Legitimate saves are not refused: after a save, after a reload, and after Adjudicate starts from a scorer sheet.
- Reverting the server check or the page decision fails a named test.

The two new findings are Minor:
- **R50-F01:** a keep message promises a question that the started-from path does not ask, which lets adjudicator edits replace the person's own scorer sheet after an untick.
- **R50-F02:** the case-clash guard's test is now masked by the version check.

This verdict does not cover the full suites, iPad or Safari, real recordings, the open research question on sheet visibility, or participant use.
