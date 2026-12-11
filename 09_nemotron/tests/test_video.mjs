// The camera recording of one attempt (src/experiment/video.js) with a fake MediaRecorder.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { AttemptVideo, pickType, cameraLabel, PREFERRED_TYPES } from '../src/experiment/video.js';

class FakeTrack {
  constructor() { this.readyState = 'live'; this.l = {}; }
  getSettings() { return { width: 1280, height: 720, frameRate: 30 }; }
  addEventListener(k, f) { this.l[k] = f; }
  removeEventListener(k) { delete this.l[k]; }
  end() { this.readyState = 'ended'; this.l.ended?.(); }
}
class FakeRecorder {
  static last = null;
  constructor(stream, opts) { this.opts = opts; this.state = 'inactive'; this.mimeType = opts.mimeType; FakeRecorder.last = this; }
  start(ms) { this.state = 'recording'; this.ms = ms; }
  piece(n) { this.ondataavailable({ data: { size: n } }); }
  stop() { this.state = 'inactive'; this.piece(5); this.onstop(); }
}
const stream = (track) => ({ getVideoTracks: () => (track ? [track] : []) });

test('pieces are numbered and stamped with the audio clock; stop delivers the last one', async () => {
  let t = 10;
  const pieces = [];
  const v = new AttemptVideo({ stream: stream(new FakeTrack()), Recorder: FakeRecorder, mimeType: 'video/mp4',
    clock: () => t, onPiece: (p) => pieces.push(p), onFault: () => assert.fail('no fault') });
  assert.equal(v.start(), true);
  assert.equal(FakeRecorder.last.ms, 1000);
  t = 11; FakeRecorder.last.piece(100);
  FakeRecorder.last.piece(0);                      // empty pieces are skipped
  t = 12; await v.stop();
  assert.deepEqual(pieces.map((p) => [p.seq, p.t_clock, p.mime]), [[0, 11, 'video/mp4'], [1, 12, 'video/mp4']]);
  assert.deepEqual({ ...v.record(), settings: undefined },
    { chunks: 2, mime: 'video/mp4', clock_start: 10, clock_stop: 12, fault: null, settings: undefined,
      requested_bits_per_second: 1500000, timeslice_ms: 1000 });
});

test('a camera that ends is one fault, and recording stops', async () => {
  const faults = [];
  const track = new FakeTrack();
  const v = new AttemptVideo({ stream: stream(track), Recorder: FakeRecorder, mimeType: 'video/mp4', clock: () => 1,
    onPiece: () => {}, onFault: (k) => faults.push(k) });
  v.start();
  track.end();
  FakeRecorder.last.onerror({ error: { name: 'x' } });
  await v.stop();
  assert.deepEqual(faults, ['camera_ended']);
  assert.equal(FakeRecorder.last.state, 'inactive');
});

test('no camera, or a recorder that refuses, is a fault before anything is recorded', () => {
  const faults = [];
  const off = new AttemptVideo({ stream: stream(null), Recorder: FakeRecorder, mimeType: 'video/mp4', clock: () => 0,
    onPiece: () => {}, onFault: (k) => faults.push(k) });
  assert.equal(off.start(), false);
  class Refuses { constructor() { throw new Error('NotSupportedError'); } }
  const bad = new AttemptVideo({ stream: stream(new FakeTrack()), Recorder: Refuses, mimeType: 'video/x', clock: () => 0,
    onPiece: () => {}, onFault: (k) => faults.push(k) });
  assert.equal(bad.start(), false);
  assert.deepEqual(faults, ['camera_not_on', 'recorder_refused: NotSupportedError']);
});

test('MP4 first, WebM otherwise; the label says what the camera does, in words', () => {
  assert.equal(pickType((t) => t.startsWith('video/webm')), 'video/webm;codecs=vp9');
  assert.equal(pickType(() => true), PREFERRED_TYPES[0]);
  assert.equal(pickType(() => false), null);
  assert.match(cameraLabel('off', {}), /オフ/);
  assert.match(cameraLabel('record', { on: true, recording: false }), /お話の間だけ/);
  assert.match(cameraLabel('record', { on: true, recording: true }), /録画中/);
  assert.match(cameraLabel('record', { on: true, fault: 'x' }), /エラー/);
  assert.match(cameraLabel('record', { on: true, recording: true, fault: 'x' }), /録画中/, 'recording again after a fault (R68-F02)');
});
