# Resolution — M5-003

## Round 1 (R48: NOT_READY, 2 Major, 5 Minor)

| Finding | Severity | Resolution |
|---|---|---|
| R48-F01: typing the scorer ID (or ticking Adjudicate) after marking wiped the marks; Save then stored an empty sheet and reported success | Major | Fixed in `score.js`. The form is reloaded from a saved sheet only when it holds no unsaved entries, i.e. nothing that differs from what was last loaded or saved. Otherwise the entries are kept, with the message "will be saved as …". An adjudicator with no adjudicated sheet yet starts from their own scorer sheet, and is told the adjudicated sheet must hold every final decision. Leaving an attempt with unsaved entries asks first. Headless rerun of R48's sequence: two marks, then typing "S1", then Save stores both marks (units 1 and 4 at 90.6 and 91.0). The form logic is in `experiment/score_core.js` with Node tests (`tests/test_score_core.mjs`). |
| R48-F02: sheet names differing only in case overwrote each other on Windows | Major | Fixed in `score_api.save_sheet`. Any scorer name equal to "adjudicated" in any case is refused ("tick Adjudicate instead"), and so is a name that matches an existing sheet only in case (409, "use exactly that name"). Test: `test_f02_…`. "Adjudicated", "ADJUDICATED" and "s1" are refused; `adjudicated.json` and `S1.json` remain, and the outcome stays COMPLETE. |
| R48-F03: rounding a mark could place it just outside the recording | Minor | `clockAt` rounds to the millisecond inside the file's span: the start rounds up and the end rounds down. Test in `test_score_core.mjs`. |
| R48-F04: the current sheet was moved to history before the new one was written | Minor | The new sheet is written and synced first. Then the old one is copied to history, and the new one atomically replaces it. Test: a failing sync leaves the current sheet intact. |
| R48-F05: one malformed `trial.json` dropped the connection for the list and the view | Minor | `scoring.load_attempts` reports a record with no trial as a problem and goes on. `score_api` refuses an unreadable or incomplete record for the view and for saving with 409 and a message. The list returns its problems. Test: `test_f05_…`. |
| R48-F06: the list did not separate how an attempt ended, its recording state and its scoring; SETUP did not say only the adjudicated sheet is scored | Minor | The list now shows three badges: how it ended, "recording ok" or "recording incomplete", and the scoring state. The view warns when the upload is incomplete. SETUP §5b says the adjudicated sheet is the one scored and must hold every final decision, and why case-only differences are refused. Test: `test_f06_…`. |
| R48-F07: no tests for the iPad capability or a foreign Origin on the score routes, segment files, or the page logic | Minor | Added to `ScoreRoutesTest`: the iPad capability gets 403 on every score route, and a foreign or missing Origin on save gets 403. `test_f07_…` covers two segment files on the clock and served. `tests/test_score_core.mjs` covers the page logic. |

Open (research): whether scorers may see each other's sheets before adjudication (R48 note). The page currently shows any saved sheet to any operator.

Snapshot after the fixes, for the round-2 check of F01 and F02:

| Path | SHA-256 |
|---|---|
| `score_api.py` | `183742d91bfac318d9119e20a38dda52dc6a739cae50f4768cb20e40eb8ddb44` |
| `scoring.py` | `2eb6ecdf176ee31cda20ffe78929eca23f0c8ce0595ba71ec99c680610cb8973` |
| `experiment/score.html` | `2181c6ac0a7aa7474aba09ed06a80e1e93dc542e344ad6fc16abdde64acd9385` |
| `experiment/score.js` | `14e3811ec3d5a02b3a92b55c5d81fa93b8b77428da4fd02bc1ffeddcda08abb6` |
| `experiment/score_core.js` | `426692a42a425ea7894a6d9f22cac4ebd8a600961403c1ac37d49d0738cc1d3b` |
| `tools/experiment_server.py` | `507ad462355acf0427bad5eb3a0b08eaed9ea6990ce1c30a4d41785a592938a2` |
| `tests/test_score_api.py` | `f6303338e2364c936feee1a03d3448dfbdb38a7e8297ba675e9bd9e729b0b5db` |
| `tests/test_score_core.mjs` | `91222aca13a162aae18700cb63101efcd314716d47e9c98775e1effa4989ff07` |
| `SETUP.md` | `70eaf9e4eefe7a14a17445d289a1cbc4e950f4f198a929f25a19d86dce52cac7` |

Tests: 381 Python and 171 JavaScript pass.

## Round 2 (R49: NOT_READY, 1 new Major, 1 Minor; R48-F01 and F02 confirmed closed)

| Finding | Severity | Resolution |
|---|---|---|
| M5-003-R49-F01: entries kept across a scorer-ID change silently replaced that name's saved sheet, and the 409 message led the scorer into it | Major | Fixed on the server and the page. Each saved sheet has a version (its SHA-256, in `attempt_view` `sheet_versions`). `save_sheet` takes `replaces`: the version being replaced, or none for a new sheet. A save replacing a sheet the page did not open, or one that changed since (e.g. in another tab), is refused with 409. The page sends the version it loaded. Saving over a sheet it did not load asks first ("…N unit(s) credited… Replace it? The old one is kept in the history"), and the message on typing an existing name says so. The case-clash message now says to type exactly the existing name with an empty form, so it loads. Headless rerun of R49's scenario: S1 saved with units 1 and 4, then a fresh form marking unit 6 under S1. Saving asks; declining gives "Not saved.", and S1 still holds units 1 and 4. Tests: `test_r49_f01_…` (no version, a stale version, a version for a missing sheet, deliberate replacement). |
| M5-003-R49-F02: no test would catch a revert of the keep-or-load rule or of the "adjudicated in any case" guard | Minor | The keep-or-load rule (`onNameChange`) and the replace decision (`replacing`) are now in `score_core.js`, with Node tests. `test_r49_f02_…` refuses "Adjudicated" etc. when no adjudication exists yet. Removing the version check, the guard, or the `fullmatch` below each fails the tests (checked on temporary edits; files restored and compared). |
| R49 note: `safe_id` accepted a trailing newline | — | Fixed: `SAFE_ID.fullmatch` (`session_store.py`); `match` with `$` accepted "S1\n". Test: `test_an_id_with_a_trailing_newline_is_refused`. |
| R49 note: reloading or closing the tab discarded unsaved entries | — | The page asks before unloading while there are unsaved entries. |

Not changed:
- An adjudicator who started from a scorer's sheet cannot view another scorer's sheet in the same form. They can open it under that scorer's ID first. Whether scorers see each other's sheets at all is open (research).
- A stray `Adjudicated.json` from before the fix: none exist; one would have to be renamed by hand.

Snapshot after round 2, for the round-3 check of R49-F01:

| Path | SHA-256 |
|---|---|
| `score_api.py` | `3eaa53d62bccc9d8ca53eb18852dff81b370f798878f4cc03fadce5f3c882a1d` |
| `session_store.py` | `7834e6e803ae5a56644c0092013035332c7a6b9cadc13324262ba80ab2619ead` |
| `experiment/score.js` | `f01fda5052f6289da743e9d0eb392f59b14c1f0e02bb6f280784afab81be053d` |
| `experiment/score_core.js` | `2b1004cf5c30ef64d86aa7e9aa1f55b65f6b1af4d7f4ba9e16119b15c5c04b87` |
| `tools/experiment_server.py` | `89aef66d9a2010976c6a66a6e031bb4362120705563b36ff7f92f1af451b7ef8` |
| `tests/test_score_api.py` | `e120b7011a7e6bdc604d57ab67a06adc530d62279acc08699f6845afff57e175` |
| `tests/test_score_core.mjs` | `24e0c813dd7510f66a3c88e1aa50ece82ef077687fa9af1eed79409ebaf185e9` |

Tests: 384 Python and 173 JavaScript pass.

## Round 3 (R50: PASS_FOR_SCOPE for R49-F01, 2 Minor)

| Finding | Severity | Resolution |
|---|---|---|
| M5-003-R50-F01: an adjudicator who started from their own scorer sheet, then unticked Adjudicate and saved, replaced that sheet without being asked, despite the message | Minor | Fixed. Only a sheet loaded under its own name counts as opened (`loadedFrom`), so a start from a scorer sheet does not. The "you will be asked" message now comes from `replacing().ask`, i.e. from what Save will do. Headless rerun of R50's path: S1 saved, Adjudicate (starts from S1), mark unit 3, untick, Save: asked; declined ("Not saved."); S1 still holds unit 1 only. |
| M5-003-R50-F02: removing the case-clash guard no longer failed a test (the version check refused "s1" first) | Minor | `test_f02_…` now asserts the 409 and the guard's own "type exactly "S1"" message; removing the guard fails it (checked, restored and compared). |
| R50 notes | — | The "did not open" 409 now gives the next step: reopen the attempt with an empty form, or choose another ID. Inherited object names such as "constructor" are not mistaken for saved sheets (`Object.hasOwn`), with a Node test. Not changed: a stale-version 409 still needs the attempt reopened (it warns before discarding), and the page's confirm call itself is untested (its decision, `replacing`, is tested). |

**M5-003 is complete.** Tests: 384 Python and 175 JavaScript pass.

| Path (after round 3) | SHA-256 |
|---|---|
| `score_api.py` | `60674e3696465d7876726b253ba0238555d92c1389826011752f99405d0a052b` |
| `experiment/score.js` | `9422d4d1b6ba401bfa4018c62b691206fc7129aff54330d046ba8b669ed588ab` |
| `experiment/score_core.js` | `ab5b02cd2ae68316b94b588af9f8111cfccc56328ae1de658f9f09db97ce4138` |
| `tests/test_score_api.py` | `d48a46acd7ba8870a71843cc21a0f6357e926680c3e09104cb6823df9ee242b9` |
| `tests/test_score_core.mjs` | `39177fb653449bc7b47b605f2f94726c5050e3ae575ea6e21b900084b882df95` |
