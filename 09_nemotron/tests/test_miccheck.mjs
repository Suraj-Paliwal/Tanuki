/**
 * Tests for src/experiment/miccheck.js (the microphone check of the session setup).
 *
 *     node --test tests/test_miccheck.mjs
 *
 * Synthetic signals only: noise at a set level, and a "voice" (a tone in bursts) at a set level.
 */
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { MicCheck, assessMicCheck, frameLevels, LIMITS, MESSAGES } from '../src/experiment/miccheck.js';

const RATE = 48000;
const amp = (db) => 10 ** (db / 20);
function noise(seconds, db, seed = 1) {
  let s = seed;
  const x = new Float32Array(Math.round(seconds * RATE));
  // uniform noise with RMS = amp(db): uniform in [-a, a] has RMS a/sqrt(3)
  const a = amp(db) * Math.sqrt(3);
  for (let i = 0; i < x.length; i++) { s = (s * 1103515245 + 12345) % 2147483648; x[i] = (s / 2147483648 * 2 - 1) * a; }
  return x;
}
/** Speech-like: a tone with RMS at `db` in 300 ms bursts with 150 ms gaps, over room noise. */
function voice(seconds, db, floorDb) {
  const x = noise(seconds, floorDb, 7);
  const a = amp(db) * Math.SQRT2;
  for (let i = 0; i < x.length; i++) if ((i / RATE) % 0.45 < 0.3) x[i] += a * Math.sin(2 * Math.PI * 220 * i / RATE);
  return x;
}
function run(noiseDb, speechDb) {
  const c = new MicCheck(RATE);
  const feed = (x) => { for (let i = 0; i < x.length; i += 128) c.push(x.subarray(i, i + 128)); };
  feed(noise(2, noiseDb));
  feed(voice(5, speechDb, noiseDb));
  assert.equal(c.phase, 'done');
  return c.result();
}

test('frame levels read the RMS level of each 50 ms frame', () => {
  const lv = frameLevels(noise(1, -30), RATE);
  assert.equal(lv.length, 20);
  for (const v of lv) assert.ok(Math.abs(v - -30) < 1, v);
});

test('a close, normal voice is good', () => {
  const r = run(-66, -30);
  assert.equal(r.verdict, 'good');
  assert.ok(Math.abs(r.noise_dbfs - -66) < 1.5, r.noise_dbfs);
  assert.ok(Math.abs(r.speech_dbfs - -30) < 1.5, r.speech_dbfs);
  assert.ok(r.snr_db > 30);
  assert.deepEqual(r.limits, LIMITS, 'the thresholds are recorded with the result');
});

test('the first iPad runs (voice about -56 dBFS over -66 dBFS of room noise) are too quiet', () => {
  assert.equal(run(-66, -56).verdict, 'too_quiet', 'under the loudspeaker echo of the Tanuki (R66-F04)');
  assert.equal(run(-66, -62).verdict, 'too_quiet', 'a voice 4 dB over the noise');
  assert.equal(run(-85, -72).verdict, 'too_quiet', 'well above a very quiet room, but far too quiet');
});

test('a voice well above the noise but under -40 dBFS is quiet, not good', () => {
  assert.equal(run(-75, -48).verdict, 'quiet');
});

test('a word spoken during the quiet part does not count as room noise', () => {
  const c = new MicCheck(RATE);
  const feed = (x) => { for (let i = 0; i < x.length; i += 128) c.push(x.subarray(i, i + 128)); };
  const quiet = noise(2, -66);
  const word = voice(0.6, -30, -66);
  quiet.set(word, Math.round(0.7 * RATE));                  // 0.6 s of voice inside the 2 s of quiet
  feed(quiet);
  feed(voice(5, -30, -66));
  const r = c.result();
  assert.ok(Math.abs(r.noise_dbfs - -66) < 2, r.noise_dbfs);
  assert.equal(r.verdict, 'good');
});

test('no input at all is reported as such', () => {
  const c = new MicCheck(RATE);
  for (let i = 0; i < 7 * RATE; i += 128) c.push(new Float32Array(128));
  assert.deepEqual([c.result().verdict, c.result().speech_dbfs, c.result().snr_db], ['no_input', null, null]);
  assert.equal(assessMicCheck([], []).verdict, 'no_input');
});

test('quanta split across the noise and speech parts are counted exactly; extra input is ignored', () => {
  const c = new MicCheck(RATE, { noiseS: 0.01, speechS: 0.01 });     // 480 samples each
  assert.equal(c.push(new Float32Array(400)), 'noise');
  assert.equal(c.push(new Float32Array(400)), 'speech');                // 80 into noise, 320 into speech
  assert.equal(c.push(new Float32Array(400)), 'done');
  assert.equal(c.push(new Float32Array(400)), 'done');
  assert.deepEqual([c.got.noise, c.got.speech], [480, 480]);
});

test('every verdict has a Japanese message for the participant and an English one for the researcher', () => {
  for (const v of ['good', 'quiet', 'too_quiet', 'no_input']) assert.ok(MESSAGES[v].ja && MESSAGES[v].en, v);
});
