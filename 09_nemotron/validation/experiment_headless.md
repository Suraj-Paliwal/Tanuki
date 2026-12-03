# Experiment pages: headless end-to-end run (M3)

Date: 2026-12-02. Status: **PC simulation only. Not an iPad result, not a timing validation.**

## What was run

The real pages and server, with no iPad and no microphone:

- `tools/experiment_server.py` on loopback HTTP (a secure context for the browser), with a scratch data root outside the repository and the synthetic development clips (`tools/make_dev_stimuli.py`: tones only).
- Headless Microsoft Edge 157 (Windows), driven through the DevTools protocol. Audio input was Edge's **fake capture device fed from a file**, so no real microphone was opened: 11 s of silence, then `08_avisspeech/demo/reminiscence.wav` (synthesized speech, 7.4 s, read only), 3.5 s of silence, the same clip again, then silence; the input loops.
- The iPad page went through its normal path: the enable tap, the AudioContext at 48 kHz, the capture worklet, Silero v6.2.3 on ONNX Runtime Web 1.31.1, the stimulus hash check, the long-poll for researcher actions, the IndexedDB chunk store, chunk uploads and finalisation.
- The researcher's actions were sent over HTTP by the driver: three trials, `t1` (dialogue, 0.5 s) ended by a completion mark, `r1` (reference) ended by a researcher Stop, and `t3` (dialogue, 2.0 s) ended by the Stop button on the page.

The scripts are in the session scratchpad (`m013/`); the run is repeatable with them but they are not part of the repository.

## Results

Run 2 (after the fix below):

| Trial | Ended | Upload | Recording |
|---|---|---|---|
| t1 | COMPLETION_CANDIDATE | complete, 17 chunks | continuous |
| r1 | ABORTED (researcher Stop) | complete, 8 chunks | continuous |
| t3 | ABORTED (Stop on the page) | complete, 16 chunks | continuous |

After the run, the page held 0 chunks in IndexedDB: each attempt was released only after the server confirmed its upload.

Prompt timing in `t1` (run 1; the same logic ran in run 2):

| | Controller time (s) |
|---|---|
| Speech offset (detector) | 12.039 |
| Deadline (offset + 0.5) | 12.539 |
| Committed (first tick at or after the deadline) | 12.541 (+2 ms) |
| Scheduled start (commit + 10 ms lead) | 12.551 |
| Audible start, **estimate** (+ reported output latency 43 ms) | 12.593 (+54 ms after the deadline) |

The speech resumed at 12.58 s, during the prompt; the trial carries the `speech_overlaps_prompt` flag.

In `t3` (2.0 s), three candidates were each cancelled by resumed speech before their deadlines (`speech_resumed`), so no prompt played.

The detector's decision lag on the audio clock (from the end of each 32 ms frame to its decision): median 3.3 ms, p95 8.6 ms, max 30 ms over 1016 frames in `t1`. This is a Windows PC, not the iPad.

## After the review fixes (runs 4 and 5)

The same three-trial run was repeated after the R32 fixes (`reviews/M3-001/resolution.md`). In run 5 all three trials ended as expected (`t1` COMPLETION_CANDIDATE with the prompt committed 2 ms after its deadline and `speech_overlaps_prompt` flagged; `r1` and `t3` ABORTED), every upload was complete and continuous, and the page held 0 chunks afterwards. In run 4 the headless page reported itself hidden 3 s into `t1`; the page ended that attempt as `FAULT` (`page_hidden`), as designed, and the other two trials ran normally. The cause of the hidden event in the headless browser is not known; it did not recur.

## Losing the server during a trial

A third run shut the server down 18 s into a dialogue trial. The page's poll failed at 11:36:02.041 and the next heartbeat failed at 11:36:03.017; at that moment the page stopped output and ended the attempt as `FAULT` (`control_connection_lost`), and kept the recording on the device to upload later. A closed server is refused at once; a silent network drop would instead wait for the heartbeat's 4 s timeout, which this run did not test.

The page's `trial_terminal` report was lost while the server was down, so the server would have shown the trial as still running. Fixed: finalising an attempt now closes it on the server too (tested in `test_chunks_upload_and_finalise_through_the_server`).

## A fault the run found

In run 1, the reference trial `r1` ended as `FAULT`: the capture worklet reported one 128-sample quantum with a repeated frame number (`capture_rewind`, then `capture_gap` for the next one). The page treated that as a broken recording, as goal.md section 6 requires. It did not recur in run 2.

It exposed a server bug: the store counted the overlapping chunk as a failed upload, so the page could never release that attempt's chunks, and, since leftover audio blocks a new session, would have blocked every later session. Fixed: an overlap or gap is now a recording fault (`recording_continuous: false`, segments written as separate files and never merged), while `upload_complete` says only whether everything the iPad sent arrived. Test: `test_an_overlap_is_a_recording_fault_not_a_failed_upload`.

## What this does not show

- Anything about Safari or the iPad: its worklet frame reporting, output latency, detector cost, audio interruptions, screen lock.
- Acoustic onset: every audible time here is scheduled time plus the browser's reported latency, an estimate.
- Speaker-to-microphone leakage: there is no acoustic path in a headless browser. On the iPad, the story and the prompt reach the microphone (goal.md section 5), which this run cannot test.
- Real participant speech, noise, or a 3-minute cap (no run reached it).
- TLS, the room network, or a second device.
