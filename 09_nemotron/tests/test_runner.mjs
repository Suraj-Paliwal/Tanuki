/**
 * Tests for src/experiment/capture.js, runner.js and upload.js.
 *
 *     node --test tests/test_runner.mjs
 *
 * A fake audio port and a fake detector on explicit times: no browser, no
 * microphone. Covers the capture timeline and its faults, the detector's
 * time mapping, the runner's event ordering and audio actions, and the
 * upload queue's keep-until-acknowledged rule. Not covered: Safari's real
 * AudioContext, ONNX Runtime, IndexedDB, the network.
 */
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { CaptureTimeline, DetectorFeed, Chunker, CaptureWatchdog, QUANTUM } from '../src/experiment/capture.js';
import { TrialRunner } from '../src/experiment/runner.js';
import { UploadQueue, MemoryStore, chunkKey, float32Bytes } from '../src/experiment/upload.js';
import { detectorProfile, SPEECH_ONSET, SPEECH_OFFSET } from '../src/experiment/pause.js';
import { DIALOGUE, REFERENCE, RECALL, AWAITING_SPEECH, FINALIZING, REVIEW, ABORTED, TIMEOUT, FAULT } from '../src/experiment/trial.js';

const RATE = 48000;
const Q = QUANTUM / RATE;
const PROFILE = detectorProfile({ detector: 'test' });
const close = (a, b, eps = 1e-9) => assert.ok(Math.abs(a - b) < eps, `${a} != ${b}`);

// --- capture timeline ------------------------------------------------------------

test('contiguous quanta have no fault; a gap, a rewind and a missing input each do', () => {
  const tl = new CaptureTimeline(RATE);
  const q = (frame, s = new Float32Array(QUANTUM)) => tl.ingest({ frame, samples: s, basis: 'currentFrame' });
  assert.equal(q(1000).fault, null);
  assert.equal(q(1128).fault, null);
  const gap = q(1384);
  assert.equal(gap.fault.kind, 'capture_gap');
  assert.equal(gap.fault.missing_samples, 128);
  assert.equal(q(1000).fault.kind, 'capture_rewind');
  const none = tl.ingest({ frame: 1128, samples: null, basis: 'currentFrame' });
  assert.equal(none.fault.kind, 'capture_no_input');
  assert.equal(tl.record().gaps.length, 3);
  assert.equal(tl.record().start_frame, 1000);
  close(q(1256).time, 1256 / RATE);
});

test('the chunker keeps context frames, closes a chunk at a gap and flushes the rest', () => {
  const ch = new Chunker({ chunkSamples: 300 });
  const s = (v) => new Float32Array(QUANTUM).fill(v);
  let out = [...ch.push(0, s(1)), ...ch.push(128, s(2)), ...ch.push(256, s(3))];
  assert.equal(out.length, 1);
  assert.equal(out[0].start_frame, 0);
  assert.equal(out[0].samples.length, 300);
  assert.equal(out[0].samples[299], 3);
  // A gap: the pending 84 samples close as their own chunk, then a fresh start.
  out = ch.push(1000, s(4));
  assert.deepEqual(out.map((c) => [c.seq, c.start_frame, c.samples.length]), [[1, 300, 84]]);
  out = ch.flush();
  assert.deepEqual(out.map((c) => [c.seq, c.start_frame, c.samples.length]), [[2, 1000, 128]]);
  assert.deepEqual(ch.flush(), []);
});

// --- detector feed ----------------------------------------------------------------

/** A fake detector: probability by frame index from `script`. */
function scripted(script) {
  let i = 0;
  return async () => script(i++);
}

test('detector frames map to capture indices and context times through the FIR delay', () => {
  let now = 0;
  const feed = new DetectorFeed({ profile: PROFILE, startFrame: 4800, sampleRate: RATE, infer: scripted(() => 0), now: () => now });
  assert.equal(feed.captureIndex(0), -31);
  assert.equal(feed.captureIndex(2), 3 * 1024 - 31);
  close(feed.frameTime(2), (4800 + 3 * 1024 - 31) / RATE);
  close(feed.frameTime(3) - feed.frameTime(2), PROFILE.frame_s);
});

test('speech events come out in order, dated by frame, with the decision lag on the audio clock', async () => {
  let now = 0;
  const got = [];
  // Frames 10-29 speech, then quiet.
  const feed = new DetectorFeed({ profile: PROFILE, startFrame: 0, sampleRate: RATE,
    infer: scripted((i) => (i >= 10 && i < 30 ? 0.9 : 0.05)), now: () => now,
    onEvents: (evs, info) => { for (const e of evs) got.push({ e, info }); } });
  // 1.5 s of capture in quanta; the "clock" runs 5 ms behind each quantum.
  // Each quantum is decided before the next arrives, as on the page.
  for (let f = 0; f < 1.5 * RATE; f += QUANTUM) {
    now = (f + QUANTUM) / RATE + 0.005;
    await feed.feed(new Float32Array(QUANTUM));
  }
  assert.deepEqual(got.map((x) => x.e.kind), [SPEECH_ONSET, SPEECH_OFFSET]);
  assert.equal(got[0].e.frame_index, 10);
  close(got[0].e.event_time, feed.frameTime(10));
  assert.equal(got[0].e.source_sample, feed.captureIndex(10));
  assert.equal(got[1].e.frame_index, 29);
  close(got[1].e.event_time, feed.frameTime(29) + PROFILE.frame_s);
  const rec = feed.record();
  assert.ok(rec.decision_lag_s.max < 0.04 && rec.decision_lag_s.median > 0, JSON.stringify(rec.decision_lag_s));
});

test('a detector failure stops the feed and is reported once', async () => {
  const infos = [];
  const feed = new DetectorFeed({ profile: PROFILE, startFrame: 0, sampleRate: RATE,
    infer: scripted((i) => { if (i === 3) throw new Error('wasm trap'); return 0.1; }), now: () => 0,
    onEvents: (_e, info) => { if (info.fault) infos.push(info.fault); } });
  await feed.feed(new Float32Array(RATE)); // ~31 frames
  assert.equal(infos.length, 1);
  assert.equal(infos[0].kind, 'detector_error');
  assert.equal(feed.frames, 3);
  await feed.feed(new Float32Array(RATE));
  assert.equal(infos.length, 1);
});

test('a non-finite probability is a detector fault, not silence', async () => {
  const infos = [];
  const feed = new DetectorFeed({ profile: PROFILE, startFrame: 0, sampleRate: RATE,
    infer: async () => NaN, now: () => 0, onEvents: (_e, info) => { if (info.fault) infos.push(info.fault); } });
  await feed.feed(new Float32Array(4000));
  assert.equal(infos[0].kind, 'detector_error');
});

test('the feed refuses a capture rate or a frame size it cannot map', () => {
  assert.throws(() => new DetectorFeed({ profile: PROFILE, startFrame: 0, sampleRate: 44100, infer: async () => 0, now: () => 0 }), /48 kHz/);
  assert.throws(() => new DetectorFeed({ profile: detectorProfile({ frame_ms: 16 }), startFrame: 0, sampleRate: RATE, infer: async () => 0, now: () => 0 }), /32 ms/);
});

// --- runner ------------------------------------------------------------------------

function fakeAudio({ durations = { story: 5, instruction: 2, encouragement: 0.8 }, delay = 0.02 } = {}) {
  const a = {
    t: 0, played: [], stopped: [],
    now: () => a.t,
    outputDelay: () => delay,
    play: (clip, when) => { a.played.push({ clip, when, at: a.t }); return { start: when, end: when + durations[clip] }; },
    stopAll: (t) => a.stopped.push(t),
    clipInfo: (clip) => ({ duration_s: durations[clip] }),
  };
  return a;
}

/** Tick every quantum from the current time to `until`. */
function runTo(r, audio, until) {
  while (audio.t + Q <= until + 1e-12) { audio.t += Q; r.tick(audio.t); }
}

const onset = (time) => ({ kind: SPEECH_ONSET, event_time: time, confirmed_time: time + 0.096 });
const offset = (time, confirmed = time + 0.16) => ({ kind: SPEECH_OFFSET, event_time: time, confirmed_time: confirmed, strong_event_time: time });

test('story, instruction and recall zero follow the scheduled audible ends', () => {
  const audio = fakeAudio();
  const r = new TrialRunner({ trial: { trial_id: 't1', story_id: 's1', type: DIALOGUE, threshold_s: 1.0 }, audio });
  r.start(0);
  assert.equal(audio.played[0].clip, 'story');
  close(audio.played[0].when, 0.05);
  runTo(r, audio, 5.06);
  assert.equal(audio.played.length, 1, 'instruction must wait for the story audible end');
  runTo(r, audio, 5.08);
  assert.equal(audio.played[1].clip, 'instruction');
  runTo(r, audio, 7.2);
  assert.equal(r.state, AWAITING_SPEECH);
  const rz = r.ctl.recallZero;
  close(rz, r.plays[1].audible_end_estimate);
  close(r.ctl.capAt, rz + 180);
});

function toRecall(audio, cfg = {}) {
  const r = new TrialRunner({ trial: { trial_id: 't1', story_id: 's1', type: DIALOGUE, threshold_s: 1.0, ...cfg }, audio });
  r.start(0);
  runTo(r, audio, 8);
  assert.equal(r.state, AWAITING_SPEECH);
  return r;
}

test('the prompt is committed on the first tick at or after the deadline, never before', () => {
  const audio = fakeAudio();
  const r = toRecall(audio);
  r.speech(onset(8.5), 8.6);
  runTo(r, audio, 9);
  assert.equal(r.state, RECALL);
  r.speech(offset(10.0), 10.17);
  runTo(r, audio, 10.99);
  assert.equal(audio.played.length, 2, 'no prompt before the deadline 11.0');
  runTo(r, audio, 11.01);
  assert.equal(audio.played.length, 3);
  const p = r.plays[2];
  assert.equal(p.clip, 'encouragement');
  assert.ok(p.decided_at >= 11.0 && p.decided_at - 11.0 <= Q + 1e-9);
  close(p.scheduled_start, p.decided_at + r.commitLeadS);
  close(p.deadline_to_audible_estimate_s, p.audible_start_estimate - 11.0);
  assert.match(p.audible_method, /estimate/);
  // Once only.
  r.speech(onset(12), 12.1); r.speech(offset(12.5), 12.7);
  runTo(r, audio, 15);
  assert.equal(audio.played.length, 3);
});

test('a speech event decided after a tick waits for the next tick, not an earlier one', () => {
  const audio = fakeAudio();
  const r = toRecall(audio);
  r.speech(onset(8.5), audio.t + 0.5 * Q);
  assert.equal(r.state, AWAITING_SPEECH);
  runTo(r, audio, audio.t + Q);
  assert.equal(r.state, RECALL);
});

test('speech resuming before the deadline cancels the candidate; the next offset rearms', () => {
  const audio = fakeAudio();
  const r = toRecall(audio);
  r.speech(onset(8.5), 8.6); r.speech(offset(9.0), 9.17);
  runTo(r, audio, 9.5);
  r.speech(onset(9.6), 9.7);
  runTo(r, audio, 10.5);
  assert.equal(audio.played.length, 2);
  assert.equal(r.ctl.candidates[0].cancel_reason, 'speech_resumed');
  r.speech(offset(11.0), 11.17);
  runTo(r, audio, 12.05);
  assert.equal(audio.played.length, 3);
  assert.equal(r.plays[2].candidate, 1);
});

test('Stop applies at once without a tick: output stops, clip ends are dropped, the page is told once', () => {
  const audio = fakeAudio();
  const terms = [];
  const r = new TrialRunner({ trial: { trial_id: 't', type: DIALOGUE, threshold_s: 0.5 }, audio, onTerminal: (x) => terms.push(x) });
  r.start(0);
  runTo(r, audio, 2);
  r.stop('participant', 2.001);
  assert.equal(r.state, FINALIZING);
  assert.deepEqual(audio.stopped, [2.001]);
  assert.equal(r.plays[0].stopped_at, 2.001);
  runTo(r, audio, 10);
  assert.equal(audio.played.length, 1, 'no instruction after Stop');
  r.fault('capture_gap', { missing_samples: 128 });
  assert.equal(terms.length, 1);
  assert.equal(terms[0].reason, ABORTED);
  assert.equal(r.ctl.faults.length, 1, 'a later fault is still kept');
  r.finalized({ gaps: 0 });
  assert.equal(r.state, REVIEW);
});

test('queued speech is applied with an urgent event, in time order', () => {
  const audio = fakeAudio();
  const r = toRecall(audio);
  r.speech(onset(8.5), audio.t + 0.001);
  r.completion(audio.t + 0.002);
  const kinds = r.ctl.ledger.filter((x) => x.kind === 'observed').slice(-2).map((x) => x.event.type);
  assert.deepEqual(kinds, ['speech', 'completion_mark']);
});

test('a fault during recall ends the trial as FAULT and stops output', () => {
  const audio = fakeAudio();
  const r = toRecall(audio);
  r.fault('audio_context_interrupted', { state: 'interrupted' });
  assert.equal(r.ctl.terminal.reason, FAULT);
  assert.equal(audio.stopped.length, 1);
});

test('a reference trial never plays encouragement; the cap still ends it', () => {
  const audio = fakeAudio();
  const r = new TrialRunner({ trial: { trial_id: 'r', type: REFERENCE, cap_s: 20 }, audio });
  r.start(0);
  runTo(r, audio, 8);
  r.speech(onset(8.5), 8.6); r.speech(offset(9.0), 9.17);
  runTo(r, audio, 40);
  assert.deepEqual(audio.played.map((p) => p.clip), ['story', 'instruction']);
  assert.equal(r.ctl.terminal.reason, TIMEOUT);
});

// --- review R32 fixes ----------------------------------------------------------------

test('a story that cannot play is a playback fault, not a trial stuck in STORY (R32-F02)', () => {
  const audio = fakeAudio();
  audio.play = () => { throw new Error('no clip'); };
  const r = new TrialRunner({ trial: { trial_id: 't', type: DIALOGUE, threshold_s: 0.5 }, audio });
  r.start(0);
  assert.equal(r.ctl.terminal.reason, FAULT);
  assert.equal(r.ctl.terminal.kind, 'playback_failed');
});

test('a prompt that cannot play is a fault after commitment, never a retry (R32-F02)', () => {
  const audio = fakeAudio();
  const r = toRecall(audio);
  const play = audio.play;
  audio.play = (clip, when) => { if (clip === 'encouragement') throw new Error('decode'); return play(clip, when); };
  r.speech(onset(8.5), 8.6); r.speech(offset(9.0), 9.17);
  runTo(r, audio, 10.5);
  assert.equal(r.ctl.allowanceUsed, true);
  assert.equal(r.ctl.terminal.reason, FAULT);
  assert.equal(r.ctl.faults[0].detail.clip, 'encouragement');
});

test('an offset learned late through inference lag is refused as already past (R32-F04)', () => {
  const audio = fakeAudio();
  const r = toRecall(audio);
  r.speech(onset(8.5), 8.6);
  // Threshold 1.0, deadline 10.0. Detector confirmed at 9.17, but the page
  // decided at 10.30: discovered 0.30 s after the deadline (budget 0.05).
  r.speech(offset(9.0), 10.30);
  runTo(r, audio, 12);
  assert.equal(audio.played.length, 2, 'no prompt');
  assert.ok(r.ctl.flags.some((f) => f.name === 'deadline_already_past'));
});

test('a detector that falls behind its frames is a fault (R32-F04)', async () => {
  let now = 0;
  const infos = [];
  const feed = new DetectorFeed({ profile: PROFILE, startFrame: 0, sampleRate: RATE, infer: async () => 0.1,
    now: () => now, onEvents: (_e, info) => { if (info.fault) infos.push(info.fault); } });
  now = 5;                     // the page decides long after the audio
  await feed.feed(new Float32Array(4000));
  assert.equal(infos[0].kind, 'detector_backlog');
});

test('the watchdog reports a stalled capture and a stalled audio clock (R32-F03)', () => {
  const w = new CaptureWatchdog({ maxQuantumGapMs: 500, maxClockStallMs: 1000 });
  assert.equal(w.check(0, 1.0), null);
  w.quantum(100);
  assert.equal(w.check(400, 1.3), null);
  assert.equal(w.check(700, 1.6).kind, 'capture_stalled');
  const c = new CaptureWatchdog({ maxQuantumGapMs: 1e9, maxClockStallMs: 1000 });
  c.quantum(0);
  assert.equal(c.check(0, 2.0), null);
  assert.equal(c.check(900, 2.0), null);
  assert.equal(c.check(1100, 2.0).kind, 'audio_clock_stalled');
});

test('an onset decided before a tick but dated after it blocks that tick\'s commit (R32-F09)', () => {
  const audio = fakeAudio();
  const r = toRecall(audio);
  r.speech(onset(8.5), 8.6); r.speech(offset(9.0), 9.17);
  runTo(r, audio, 9.99);
  // The page decided an onset just now; the next tick is dated earlier than it.
  audio.t = 10.0 + 0.5 * Q;
  r.speech(onset(9.95), audio.t);
  r.tick(10.0 + 0.4 * Q);
  assert.equal(audio.played.length, 2, 'no commit while an onset waits');
  runTo(r, audio, 10.1);
  assert.equal(r.ctl.candidates[0].cancel_reason, 'speech_resumed');
});

test('a chunk the server refuses for good is kept and skipped; the rest go through (R32-F08)', async () => {
  const store = new MemoryStore();
  const q = new UploadQueue({ store, setTimer: () => {},
    send: async (c) => (c.seq === 0 ? { ok: false, error: 'bad', permanent: true } : { ok: true }) });
  await q.add(chunk(0));
  await q.add(chunk(1));
  assert.equal((await q.pending()).length, 0);
  assert.equal(q.status().refused, 1);
  assert.equal(await q.release('s', 'a'), 1);
  const left = await q.held();
  assert.deepEqual(left.map((c) => [c.seq, c.refused]), [[0, 'bad']], 'refused audio stays on the device');
});

// --- upload queue -------------------------------------------------------------------

const chunk = (seq) => ({ session_id: 's', attempt_id: 'a', seq, start_frame: seq * 10, samples: new Float32Array(10) });

test('a chunk stays in page storage until the server acknowledges it', async () => {
  const store = new MemoryStore();
  const sent = [];
  let up = false;
  const timers = [];
  const q = new UploadQueue({ store, send: async (c) => { sent.push(c.seq); return up ? { ok: true } : { ok: false, error: 'offline' }; },
    setTimer: (fn) => timers.push(fn) });
  await q.add(chunk(0));
  await q.add(chunk(1));
  assert.equal((await q.pending()).length, 2);
  assert.equal(q.status().last_error, 'offline');
  assert.equal(timers.length, 1, 'one retry scheduled, not one per failure');
  up = true;
  await timers.shift()();
  await q.pumping;
  assert.equal((await q.pending()).length, 0);
  assert.deepEqual(sent.slice(-2), [0, 1], 'retried oldest first');
  assert.equal(q.status().acked, 2);
  // Acknowledged is not released: the copy stays until the attempt is verified.
  assert.equal((await q.held()).length, 2);
  assert.equal(await q.release('s', 'a'), 2);
  assert.equal((await q.held()).length, 0);
});

test('release is refused while any chunk of the attempt is unacknowledged', async () => {
  const q = new UploadQueue({ store: new MemoryStore(), send: async () => ({ ok: false, error: 'x' }), setTimer: () => {} });
  await q.add(chunk(0));
  await assert.rejects(q.release('s', 'a'), /unacknowledged/);
  assert.equal((await q.held()).length, 1);
});

test('a send that throws counts as a failure and keeps the chunk', async () => {
  const store = new MemoryStore();
  const q = new UploadQueue({ store, send: async () => { throw new Error('network'); }, setTimer: () => {} });
  await q.add(chunk(0));
  assert.equal((await q.pending()).length, 1);
  assert.equal(q.status().last_error, 'network');
});

test('chunk keys sort in sequence order, and samples go out little-endian float32', () => {
  assert.ok(chunkKey(chunk(9)) < chunkKey(chunk(10)));
  const b = float32Bytes(Float32Array.of(1, -0.5));
  assert.deepEqual([...b], [0, 0, 128, 63, 0, 0, 0, 191]);
});
