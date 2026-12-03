/**
 * Tests for src/experiment/pause.js and src/experiment/trial.js.
 *
 *     node --test tests/test_trial.mjs
 *
 * Everything runs on explicit times: no clock, no audio, no browser. These
 * cover the protocol rules goal.md section 6 makes critical: no prompt
 * before the deadline, one prompt at most, the precedence order at equal
 * times, rearming, timeouts and the separation of terminal reason from the
 * adjudicated outcome. Not covered: real audio, the page, the iPad.
 */
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import {
  detectorProfile, validateDetectorProfile, SpeechSegmenter, PauseTimer,
  SPEECH_ONSET, SPEECH_OFFSET, ORIGIN_LAST_STRONG,
} from '../src/experiment/pause.js';
import {
  TrialController, DIALOGUE, REFERENCE, READY, STORY, INSTRUCTION, AWAITING_SPEECH,
  RECALL, FINALIZING, REVIEW, COMPLETION_CANDIDATE, ABORTED, FAULT, TIMEOUT,
} from '../src/experiment/trial.js';

const PROFILE = detectorProfile(); // 32 ms frames, min speech 3 frames, hangover 5 frames
const frameTime = (i) => i * PROFILE.frame_s;

// --- pause.js ------------------------------------------------------------------

test('a run shorter than min_speech never opens speech; a long enough one does, dated at its start', () => {
  const seg = new SpeechSegmenter(PROFILE, frameTime);
  assert.deepEqual(seg.pushAll([0.9, 0.9, 0.1, 0.1]), []); // 2 frames: a cough
  const ev = seg.pushAll([0.9, 0.9, 0.9]);
  assert.equal(ev.length, 1);
  assert.equal(ev[0].kind, SPEECH_ONSET);
  assert.equal(ev[0].frame_index, 4);
  assert.ok(Math.abs(ev[0].event_time - 4 * 0.032) < 1e-12);
  assert.ok(Math.abs(ev[0].confirmed_time - 7 * 0.032) < 1e-12);
});

test('the offset is the end of the last speech frame, confirmed after the hangover; band frames move it', () => {
  const seg = new SpeechSegmenter(PROFILE, frameTime);
  seg.pushAll([0.9, 0.9, 0.9]);          // onset, frames 0-2
  seg.pushAll([0.4, 0.4]);               // band frames 3-4: still speech
  const quiet = seg.pushAll([0.1, 0.1, 0.1, 0.1, 0.1]); // hangover 5 frames
  assert.equal(quiet.length, 1);
  const off = quiet[0];
  assert.equal(off.kind, SPEECH_OFFSET);
  assert.equal(off.frame_index, 4);
  assert.ok(Math.abs(off.event_time - 5 * 0.032) < 1e-12);       // end of frame 4
  assert.ok(Math.abs(off.strong_event_time - 3 * 0.032) < 1e-12); // end of frame 2
  assert.ok(Math.abs(off.confirmed_time - 10 * 0.032) < 1e-12);
  assert.equal(off.band_frames, 2);
});

test('the deadline is offset + threshold, never confirmation + threshold (D4); origin is configurable', () => {
  const ev = { kind: SPEECH_OFFSET, event_time: 10.0, confirmed_time: 10.16, strong_event_time: 9.9 };
  const t = new PauseTimer(0.5);
  t.noteEvent(ev);
  assert.equal(t.deadline, null, 'not armed before an onset');
  t.noteOnset();
  t.noteEvent(ev);
  assert.equal(t.deadline, 10.5);
  assert.equal(t.eligible(10.499), false);
  assert.equal(t.eligible(10.5), true);
  const s = new PauseTimer(0.5, { origin: ORIGIN_LAST_STRONG });
  s.noteOnset(); s.noteEvent(ev);
  assert.equal(s.deadline, 10.4);
});

test('a deadline already past by more than the budget when learned is not eligible', () => {
  const t = new PauseTimer(0.5, { latenessBudgetS: 0.05 });
  t.noteOnset();
  t.noteOffset(10.0, 10.56); // confirmed 60 ms after the deadline (a capture gap)
  assert.ok(Math.abs(t.discoveryLateness - 0.06) < 1e-9);
  assert.equal(t.tooLate(), true);
  assert.equal(t.eligible(11), false);
  t.noteOffset(12.0, 12.2);
  assert.equal(t.tooLate(), false);
  assert.equal(t.eligible(12.5), true);
});

test('a profile whose hangover reaches the shortest threshold is refused', () => {
  assert.doesNotThrow(() => validateDetectorProfile(PROFILE, [0.5, 1, 2]));
  assert.throws(() => validateDetectorProfile(detectorProfile({ hangover_ms: 500 }), [0.5, 1, 2]), /hangover/);
  assert.throws(() => validateDetectorProfile(PROFILE, [0.5], { decisionBudgetS: 0.4 }), /decision budget/);
  assert.throws(() => detectorProfile({ exit_threshold: 0.6 }), /exit_threshold/);
});

test('the JS segmenter and timer match the Python reference on the shared fixture', () => {
  const fx = JSON.parse(readFileSync(new URL('./fixtures/pause_parity.json', import.meta.url), 'utf8'));
  for (const c of fx.cases) {
    const prof = detectorProfile(c.profile);
    const seg = new SpeechSegmenter(prof, (i) => i * prof.frame_s);
    const got = seg.pushAll(c.probabilities);
    assert.equal(got.length, c.events.length, c.name);
    got.forEach((ev, k) => {
      const want = c.events[k];
      for (const key of ['kind', 'frame_index', 'source_sample', 'band_frames', 'last_strong_frame']) {
        if (key in want) assert.equal(ev[key] ?? null, want[key], `${c.name} event ${k} ${key}`);
      }
      for (const key of ['event_time', 'confirmed_time', 'strong_event_time']) {
        if (want[key] === null || want[key] === undefined) continue;
        assert.ok(Math.abs(ev[key] - want[key]) < 1e-9, `${c.name} event ${k} ${key}`);
      }
    });
    const timer = new PauseTimer(c.threshold_s, { latenessBudgetS: c.lateness_budget_s });
    for (const ev of got) timer.noteEvent(ev);
    assert.equal(timer.deadline === null ? null : Number(timer.deadline.toFixed(9)), c.deadline, `${c.name} deadline`);
    assert.equal(timer.tooLate(), c.too_late, `${c.name} too_late`);
  }
});

// --- trial.js ------------------------------------------------------------------

const onset = (eventTime, confirmed = eventTime + 0.096) => ({ type: 'speech', t: confirmed,
  event: { kind: SPEECH_ONSET, event_time: eventTime, confirmed_time: confirmed } });
const offset = (eventTime, confirmed = eventTime + 0.16, strong = eventTime) => ({ type: 'speech', t: confirmed,
  event: { kind: SPEECH_OFFSET, event_time: eventTime, confirmed_time: confirmed, strong_event_time: strong } });
const tick = (t) => ({ type: 'tick', t });

/** A trial taken through story and instruction; recall time zero at 5.0 s. */
function inRecallZero(cfg = {}) {
  const tc = new TrialController({ trial_id: 'p01-t3', story_id: 's04', type: DIALOGUE, threshold_s: 0.5, ...cfg });
  assert.deepEqual(tc.handle([{ type: 'start', t: 0 }]).map((a) => a.clip), ['story']);
  assert.equal(tc.state, STORY);
  assert.deepEqual(tc.handle([{ type: 'story_ended', t: 3 }]).map((a) => a.clip), ['instruction']);
  assert.equal(tc.state, INSTRUCTION);
  tc.handle([{ type: 'instruction_ended', t: 5.02, audible_end: 5.0 }]);
  return tc;
}
const commits = (actions) => actions.filter((a) => a.action === 'commit_prompt');

test('happy path: the prompt is committed at the first tick at or after the deadline, once', () => {
  const tc = inRecallZero();
  assert.equal(tc.state, AWAITING_SPEECH);
  assert.equal(tc.recallZero, 5.0);
  assert.equal(tc.capAt, 185.0);
  tc.handle([onset(6.0)]);
  assert.equal(tc.state, RECALL);
  tc.handle([offset(10.0)]);
  assert.equal(commits(tc.handle([tick(10.4), tick(10.49)])).length, 0, 'never before the deadline (D1)');
  const a = commits(tc.handle([tick(10.51)]));
  assert.equal(a.length, 1);
  assert.ok(Math.abs(a[0].commit_delay_s - 0.01) < 1e-9);
  // Later pauses never produce a second prompt.
  tc.handle([onset(12), offset(13)]);
  assert.equal(commits(tc.handle([tick(14), tick(20)])).length, 0);
  assert.equal(tc.candidates.length, 1);
});

test('a tick exactly at the deadline commits; silence before any speech never qualifies', () => {
  const tc = inRecallZero();
  assert.equal(commits(tc.handle([tick(6), tick(30), tick(60)])).length, 0);
  tc.handle([onset(61), offset(62)]);
  assert.equal(commits(tc.handle([tick(62.5)])).length, 1);
});

test('speech resuming before commitment cancels and rearms without using the allowance', () => {
  const tc = inRecallZero();
  tc.handle([onset(6), offset(8)]);
  tc.handle([onset(8.3, 8.4)]);
  assert.equal(tc.candidates[0].cancel_reason, 'speech_resumed');
  assert.equal(commits(tc.handle([tick(8.6)])).length, 0, 'the old deadline is not reused');
  tc.handle([offset(9)]);
  assert.equal(commits(tc.handle([tick(9.5)])).length, 1);
  assert.equal(tc.candidates.length, 2);
});

test('at the same time, speech resuming outranks commitment', () => {
  const tc = inRecallZero();
  tc.handle([onset(6), offset(8)]);
  const a = tc.handle([tick(8.5), onset(8.4, 8.5)]);
  assert.equal(commits(a).length, 0);
  assert.equal(tc.candidates[0].cancel_reason, 'speech_resumed');
});

test('at the same time, a completion mark outranks commitment and ends the trial', () => {
  const tc = inRecallZero();
  tc.handle([onset(6), offset(8)]);
  const a = tc.handle([tick(8.5), { type: 'completion_mark', t: 8.5 }]);
  assert.equal(commits(a).length, 0);
  assert.equal(tc.state, FINALIZING);
  assert.equal(tc.terminal.reason, COMPLETION_CANDIDATE);
  assert.deepEqual(a.map((x) => x.action), ['stop_output']);
});

test('Stop and a fault together: Stop sets the reason, and the fault is kept', () => {
  const tc = inRecallZero();
  tc.handle([onset(6)]);
  tc.handle([{ type: 'fault', t: 7, kind: 'capture_gap' }, { type: 'stop', t: 7, reason: 'withdrawal' }]);
  assert.equal(tc.terminal.reason, ABORTED);
  assert.equal(tc.terminal.reason !== FAULT, true);
  assert.equal(tc.faults.length, 1);
  assert.equal(tc.faults[0].kind, 'capture_gap');
});

test('a fault ends the trial with FAULT and stops output', () => {
  const tc = inRecallZero();
  const a = tc.handle([{ type: 'fault', t: 6, kind: 'audio_interrupted' }]);
  assert.equal(tc.terminal.reason, FAULT);
  assert.deepEqual(a.map((x) => x.action), ['stop_output']);
});

test('the cap gives TIMEOUT, not a completion, and outranks a prompt due at the same time', () => {
  const quiet = inRecallZero();
  quiet.handle([tick(185)]);
  assert.equal(quiet.terminal.reason, TIMEOUT);
  assert.equal(quiet.terminal.no_speech, true);

  const tc = inRecallZero();
  tc.handle([onset(180), offset(184.5)]);
  const a = tc.handle([tick(185)]);
  assert.equal(commits(a).length, 0);
  assert.equal(tc.terminal.reason, TIMEOUT);
  assert.equal(tc.terminal.no_speech, false);
});

test('a reference trial never plays encouragement', () => {
  const tc = inRecallZero({ type: REFERENCE, threshold_s: undefined });
  tc.handle([onset(6), offset(8)]);
  assert.equal(commits(tc.handle([tick(9), tick(20)])).length, 0);
  assert.equal(tc.candidates.length, 0);
  assert.equal(tc.record().threshold_s, null);
});

test('speech during the story or instruction is flagged; speech still going at recall zero arms the timer', () => {
  const tc = new TrialController({ trial_id: 't', type: DIALOGUE, threshold_s: 1 });
  tc.handle([{ type: 'start', t: 0 }]);
  tc.handle([onset(1), offset(1.5)]);           // during the story
  tc.handle([{ type: 'story_ended', t: 3 }]);
  tc.handle([onset(4.5, 4.6)]);                 // during the instruction, still speaking
  tc.handle([{ type: 'instruction_ended', t: 5.02, audible_end: 5.0 }]);
  assert.equal(tc.state, RECALL);
  assert.deepEqual(tc.flags.map((f) => f.name), ['early_speech', 'early_speech', 'speech_in_progress_at_recall_zero']);
  tc.handle([offset(6)]);
  assert.equal(commits(tc.handle([tick(7)])).length, 1);
});

test('a deadline learned too late is flagged and not acted on; the next offset can still prompt', () => {
  const tc = inRecallZero({ lateness_budget_s: 0.05 });
  tc.handle([onset(6), offset(8, 8.6)]); // confirmed 100 ms after its 8.5 deadline
  assert.equal(commits(tc.handle([tick(8.6), tick(9)])).length, 0);
  assert.deepEqual(tc.flags.map((f) => f.name), ['deadline_already_past']);
  tc.handle([onset(9.2), offset(10)]);
  assert.equal(commits(tc.handle([tick(10.5)])).length, 1);
});

test('speech after commitment while the prompt plays is flagged as overlap; no rearm', () => {
  const tc = inRecallZero();
  tc.handle([onset(6), offset(8)]);
  tc.handle([tick(8.5)]);
  tc.handle([onset(8.55, 8.6)]);
  assert.deepEqual(tc.flags.map((f) => f.name), ['speech_overlaps_prompt']);
  tc.handle([{ type: 'prompt_ended', t: 11, audible_end: 10.9 }, offset(12)]);
  assert.equal(commits(tc.handle([tick(13)])).length, 0);
});

test('terminal reason, review and adjudication stay separate; nothing becomes COMPLETE by itself', () => {
  const tc = inRecallZero();
  tc.handle([onset(6), { type: 'completion_mark', t: 20 }]);
  assert.equal(tc.terminal.reason, COMPLETION_CANDIDATE);
  assert.equal(tc.adjudicated, null);
  assert.throws(() => tc.adjudicate('COMPLETE', 'researcher'), /REVIEW/);
  tc.handle([{ type: 'finalized', t: 21, integrity: { gaps: 0 } }]);
  assert.equal(tc.state, REVIEW);
  assert.throws(() => tc.adjudicate('COMPLETE'), /person/);
  tc.adjudicate('COMPLETE', 'researcher');
  const r = tc.record();
  assert.equal(r.terminal.reason, COMPLETION_CANDIDATE);
  assert.equal(r.adjudicated.outcome, 'COMPLETE');
});

test('events that lose precedence are still in the ledger, in seq order', () => {
  const tc = inRecallZero();
  tc.handle([{ type: 'stop', t: 7 }, { type: 'completion_mark', t: 7.5 }, { type: 'stop', t: 8 }]);
  assert.equal(tc.terminal.reason, ABORTED);
  const observed = tc.ledger.filter((r) => r.kind === 'observed').map((r) => r.event.type);
  assert.deepEqual(observed.slice(-3), ['stop', 'completion_mark', 'stop']);
  const seqs = tc.ledger.map((r) => r.seq);
  assert.deepEqual(seqs, [...seqs].sort((x, y) => x - y));
  assert.equal(tc.completionAt, 7.5, 'a late mark is still recorded');
});

test('bad configuration and timeless events are refused', () => {
  assert.throws(() => new TrialController({ type: DIALOGUE, threshold_s: 1 }), /trial_id/);
  assert.throws(() => new TrialController({ trial_id: 't', type: 'other' }), /type/);
  assert.throws(() => new TrialController({ trial_id: 't', type: DIALOGUE }), /threshold_s/);
  const tc = new TrialController({ trial_id: 't', type: REFERENCE });
  assert.equal(tc.state, READY);
  assert.throws(() => tc.handle([{ type: 'start' }]), /time/);
});
