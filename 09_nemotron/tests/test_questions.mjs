/**
 * Tests for src/experiment/questions.js (question-based study, DEVELOPMENT_PLAN.md 2026-12-09).
 *
 *     node --test tests/test_questions.mjs
 *
 * Explicit times only: no clock, audio or browser. They follow the plan's required checks
 * that belong to the controller: three questions without repeating the story; completion
 * before speech; prompt deadline versus a tap; a tap during the encouragement; double tap;
 * a stale Q1 action during Q2; a researcher mark then a late tap (spoken completion itself is
 * a scoring annotation, not a controller input: checkpoint D); the researcher fallback;
 * the 90 s limit and the 180 s story budget; Stop at every phase; no prompt in references;
 * at most one prompt per question. Not covered here: the page, real audio, the iPad.
 */
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { SPEECH_ONSET, SPEECH_OFFSET } from '../src/experiment/pause.js';
import {
  QuestionTrialController, PROTOCOL, READY, STORY, INSTRUCTION, QUESTION, AWAITING_SPEECH, ANSWERING, BETWEEN,
  FINALIZING, REVIEW, COMPLETE, ABORTED, FAULT, DIALOGUE, REFERENCE, PARTICIPANT_BUTTON, RESEARCHER_MARK, ANSWER_CAP,
} from '../src/experiment/questions.js';

const QS = ['S01_Q1', 'S01_Q2', 'S01_Q3'];
const make = (over = {}) => new QuestionTrialController({ trial_id: 'p1', story_id: 'S01', type: DIALOGUE, threshold_s: 1.0, questions: QS, ...over });
const on = (t) => ({ type: 'speech', t, event: { kind: SPEECH_ONSET, event_time: t, confirmed_time: t } });
const off = (t) => ({ type: 'speech', t, event: { kind: SPEECH_OFFSET, event_time: t, confirmed_time: t } });
const tick = (t) => ({ type: 'tick', t });
const kinds = (acts) => acts.map((a) => (a.action === 'play' ? `play:${a.clip}${a.question ? a.question : ''}` : a.action));

/** Start, story, and (practice) instruction; returns the controller at QUESTION 1. */
function toQuestion1(ctl, t0 = 0) {
  ctl.handle([{ type: 'start', t: t0 }]);
  ctl.handle([{ type: 'story_ended', t: t0 + 10 }]);
  if (ctl.cfg.practice) ctl.handle([{ type: 'instruction_ended', t: t0 + 15 }]);
  return ctl;
}
/** Open the current question's answer at time t. */
const openAt = (ctl, t) => ctl.handle([{ type: 'question_ended', question: ctl.k + 1, t, audible_end: t }]);
const named = (ctl, extra = {}) => ({ question_id: ctl.openAnswer.question_id, version: ctl.openAnswer.version, ...extra });
const endAnswer = (ctl, t) => ctl.handle([{ type: 'end_answer', t, ...named(ctl) }]);
/** Close the between pause and play the next question. */
const nextQuestion = (ctl) => ctl.handle([tick(ctl.betweenUntil)]);

test('a main story: story once, then three questions in order, no instruction; COMPLETE after Q3', () => {
  const ctl = make();
  assert.deepEqual(kinds(ctl.handle([{ type: 'start', t: 0 }])), ['play:story']);
  assert.deepEqual(kinds(ctl.handle([{ type: 'story_ended', t: 10 }])), ['play:question1']);
  assert.equal(ctl.state, QUESTION);
  for (let q = 1; q <= 3; q++) {
    const zero = ctl.k === 0 ? 12 : ctl.betweenUntil + 3;
    openAt(ctl, zero);
    assert.equal(ctl.state, AWAITING_SPEECH);
    ctl.handle([on(zero + 1), off(zero + 4)]);
    const acts = endAnswer(ctl, zero + 4.5);           // before the 1.0 s deadline
    if (q < 3) {
      assert.deepEqual(kinds(acts), ['show_between']);
      assert.equal(ctl.state, BETWEEN);
      assert.deepEqual(kinds(nextQuestion(ctl)), [`play:question${q + 1}`]);
    } else {
      assert.deepEqual(kinds(acts), ['stop_output']);
    }
  }
  const r = ctl.record();
  assert.equal(r.protocol, PROTOCOL);
  assert.equal(r.terminal.reason, COMPLETE);
  assert.deepEqual(r.questions.map((a) => [a.question_id, a.status, a.end_route]),
    QS.map((id) => [id, 'answered', PARTICIPANT_BUTTON]));
  assert.equal(ctl.ledger.filter((x) => x.kind === 'action' && x.action.clip === 'story').length, 1, 'the story plays once');
  assert.equal(ctl.ledger.filter((x) => x.kind === 'action' && x.action.clip === 'instruction').length, 0);
});

test('practice plays the instruction between the story and Q1', () => {
  const ctl = make({ practice: true, type: REFERENCE, threshold_s: undefined });
  ctl.handle([{ type: 'start', t: 0 }]);
  assert.deepEqual(kinds(ctl.handle([{ type: 'story_ended', t: 10 }])), ['play:instruction']);
  assert.equal(ctl.state, INSTRUCTION);
  assert.deepEqual(kinds(ctl.handle([{ type: 'instruction_ended', t: 15, audible_end: 15.01 }])), ['play:question1']);
  assert.equal(ctl.record().instruction.ended_at, 15.01);
});

test('End answer before any speech is accepted and recorded as no speech, with no detector event invented', () => {
  const ctl = toQuestion1(make());
  openAt(ctl, 12);
  endAnswer(ctl, 15);
  const a = ctl.record().questions[0];
  assert.deepEqual([a.status, a.no_speech, a.first_speech, a.end_route], ['answered', true, null, PARTICIPANT_BUTTON]);
  assert.equal(ctl.ledger.filter((x) => x.kind === 'observed' && x.event.type === 'speech').length, 0);
});

test('completion is refused during the story, the question and the between pause (P01-S01 p4 finding)', () => {
  const ctl = make();
  ctl.handle([{ type: 'start', t: 0 }]);
  ctl.handle([{ type: 'completion_mark', t: 5, question_id: 'S01_Q1', version: 1 }]);
  ctl.handle([{ type: 'story_ended', t: 10 }]);
  ctl.handle([{ type: 'end_answer', t: 11, question_id: 'S01_Q1', version: 1 }]);
  assert.equal(ctl.state, QUESTION);
  assert.equal(ctl.terminal, null);
  openAt(ctl, 12);
  endAnswer(ctl, 13);
  assert.equal(ctl.state, BETWEEN);
  ctl.handle([{ type: 'end_answer', t: 13.5, question_id: 'S01_Q1', version: 1 }]);
  assert.equal(ctl.state, BETWEEN);
  const ignored = ctl.ledger.filter((x) => x.kind === 'ignored').map((x) => x.reason);
  assert.equal(ignored.length, 3);
  assert.ok(ignored.every((r) => /no answer is open/.test(r)));
});

test('a tap at the same time as the prompt deadline wins: no encouragement, candidate cancelled', () => {
  const ctl = toQuestion1(make());
  openAt(ctl, 12);
  ctl.handle([on(13), off(15)]);                         // deadline 16.0
  const acts = ctl.handle([tick(16), { type: 'end_answer', t: 16, ...named(ctl) }]);
  assert.ok(!kinds(acts).includes('commit_prompt'));
  const a = ctl.record().questions[0];
  assert.equal(a.prompt, null);
  assert.equal(a.candidates[0].cancel_reason, 'answer_closed_participant_button');
});

test('a tap during the encouragement stops the encouragement only; capture is not stopped', () => {
  const ctl = toQuestion1(make());
  openAt(ctl, 12);
  ctl.handle([on(13), off(15)]);
  assert.deepEqual(kinds(ctl.handle([tick(16.003)])), ['commit_prompt']);
  const acts = endAnswer(ctl, 17);
  assert.deepEqual(kinds(acts), ['stop_prompt', 'show_between']);
  assert.ok(!kinds(acts).includes('stop_output'));
  const p = ctl.record().questions[0].prompt;
  assert.deepEqual([p.stopped_at, p.ended_at], [17, 17]);
  assert.equal(ctl.terminal, null);
});

test('a double tap is accepted once; the second is logged and ignored', () => {
  const ctl = toQuestion1(make());
  openAt(ctl, 12);
  const n = named(ctl);
  ctl.handle([{ type: 'end_answer', t: 14, ...n }, { type: 'end_answer', t: 14.05, ...n }]);
  assert.equal(ctl.state, BETWEEN);
  assert.equal(ctl.record().questions[0].ended_at, 14);
  assert.equal(ctl.ledger.filter((x) => x.kind === 'answer_closed').length, 1);
  assert.equal(ctl.ledger.filter((x) => x.kind === 'ignored').length, 1);
});

test('a stale Q1 action arriving in Q2 never completes Q2', () => {
  const ctl = toQuestion1(make());
  openAt(ctl, 12);
  const q1 = named(ctl);
  endAnswer(ctl, 14);
  nextQuestion(ctl);
  openAt(ctl, 20);
  ctl.handle([{ type: 'completion_mark', t: 21, ...q1 }, { type: 'end_answer', t: 21.1, ...q1 }]);
  assert.equal(ctl.state, AWAITING_SPEECH);
  assert.equal(ctl.record().questions[1].ended_at, null);
  // The right name and version, but an old version, is stale too.
  ctl.handle([{ type: 'end_answer', t: 21.2, question_id: 'S01_Q2', version: q1.version }]);
  assert.equal(ctl.state, AWAITING_SPEECH);
  endAnswer(ctl, 22);
  assert.equal(ctl.record().questions[1].ended_at, 22);
});

test('the researcher mark is a fallback; a late participant tap after it is ignored', () => {
  const ctl = toQuestion1(make());
  openAt(ctl, 12);
  ctl.handle([on(13), off(16)]);
  const n = named(ctl);
  ctl.handle([{ type: 'completion_mark', t: 16.5, ...n, source: RESEARCHER_MARK }]);
  ctl.handle([{ type: 'end_answer', t: 17.5, ...n }]);
  const a = ctl.record().questions[0];
  assert.deepEqual([a.end_route, a.ended_at], [RESEARCHER_MARK, 16.5]);
});

test('Stop beats a completion at the same time; the open answer is interrupted, later questions not reached', () => {
  const ctl = toQuestion1(make());
  openAt(ctl, 12);
  ctl.handle([on(13)]);
  ctl.handle([{ type: 'end_answer', t: 14, ...named(ctl) }, { type: 'stop', t: 14, reason: 'participant_ipad' }]);
  const r = ctl.record();
  assert.equal(r.terminal.reason, ABORTED);
  assert.deepEqual(r.questions.map((a) => a.status), ['interrupted', 'not_reached', 'not_reached']);
  assert.equal(r.questions[0].end_route, 'stopped');
  assert.equal(r.questions[1].not_reached_reason, 'stopped');
});

test('Stop works in every phase and never marks an unasked question as answered', () => {
  const phases = {
    [STORY]: (c) => c.handle([{ type: 'start', t: 0 }]),
    [INSTRUCTION]: (c) => { c.handle([{ type: 'start', t: 0 }]); c.handle([{ type: 'story_ended', t: 10 }]); },
    [QUESTION]: (c) => toQuestion1(c),
    [AWAITING_SPEECH]: (c) => { toQuestion1(c); openAt(c, 20); },
    [ANSWERING]: (c) => { toQuestion1(c); openAt(c, 20); c.handle([on(21)]); },
    [BETWEEN]: (c) => { toQuestion1(c); openAt(c, 20); endAnswer(c, 22); },
  };
  for (const [phase, go] of Object.entries(phases)) {
    const ctl = make({ practice: phase === INSTRUCTION });
    go(ctl);
    assert.equal(ctl.state, phase, phase);
    const acts = ctl.handle([{ type: 'stop', t: 23, reason: 'researcher' }]);
    assert.deepEqual(kinds(acts), ['stop_output'], phase);
    const st = ctl.record().questions.map((a) => a.status);
    assert.equal(ctl.terminal.reason, ABORTED, phase);
    assert.ok(!st.includes('pending') && !st.includes('asking') && !st.includes('answering'), `${phase}: ${st}`);
    if (phase === QUESTION) assert.equal(ctl.record().questions[0].not_reached_reason, 'stopped while the question played');
    if (phase === BETWEEN) assert.deepEqual(st, ['answered', 'not_reached', 'not_reached']);
  }
  const idle = make();
  idle.handle([{ type: 'stop', t: 1 }]);
  assert.equal(idle.state, READY);
});

test('a fault ends the story; questions not reached are recorded, never scored', () => {
  const ctl = toQuestion1(make());
  openAt(ctl, 12);
  ctl.handle([{ type: 'fault', t: 13, kind: 'microphone_ended' }]);
  const r = ctl.record();
  assert.equal(r.terminal.reason, FAULT);
  assert.deepEqual(r.questions.map((a) => a.status), ['interrupted', 'not_reached', 'not_reached']);
});

test('references never get an encouragement', () => {
  const ctl = toQuestion1(make({ type: REFERENCE, threshold_s: undefined }));
  openAt(ctl, 12);
  ctl.handle([on(13), off(14)]);
  const acts = ctl.handle([tick(16), tick(30)]);
  assert.ok(!kinds(acts).includes('commit_prompt'));
  assert.equal(ctl.record().questions[0].candidates.length, 0);
});

test('one encouragement per question at most, and the allowance resets at the next question', () => {
  const ctl = toQuestion1(make({ threshold_s: 1.5 }));
  openAt(ctl, 12);
  ctl.handle([on(13), off(14)]);
  assert.deepEqual(kinds(ctl.handle([tick(15.5)])), ['commit_prompt']);
  ctl.handle([{ type: 'prompt_ended', t: 19, audible_end: 19 }, on(20), off(21)]);
  assert.ok(!kinds(ctl.handle([tick(23), tick(40)])).includes('commit_prompt'), 'a second one in Q1');
  endAnswer(ctl, 41);
  nextQuestion(ctl);
  openAt(ctl, 46);
  ctl.handle([on(47), off(48)]);
  assert.deepEqual(kinds(ctl.handle([tick(49.5)])), ['commit_prompt'], 'Q2 has its own');
  const r = ctl.record();
  assert.equal(r.questions[0].prompt.ended_at, 19);
  assert.ok(r.questions[1].prompt);
});

test('speech while the encouragement plays is flagged as overlap and keeps the answer open', () => {
  const ctl = toQuestion1(make());
  openAt(ctl, 12);
  ctl.handle([on(13), off(14)]);
  ctl.handle([tick(15)]);
  ctl.handle([on(15.5)]);
  assert.equal(ctl.state, ANSWERING);
  assert.ok(ctl.flags.some((f) => f.name === 'speech_overlaps_prompt' && f.question === 1));
});

test('the 90 s limit closes the answer and moves on by itself, through the same between pause', () => {
  const ctl = toQuestion1(make());
  openAt(ctl, 12);
  ctl.handle([on(13)]);
  assert.deepEqual(kinds(ctl.handle([tick(101.9)])), []);
  assert.deepEqual(kinds(ctl.handle([tick(102)])), ['show_between']);
  const a = ctl.record().questions[0];
  assert.deepEqual([a.end_route, a.cap_s, a.cap_reason], [ANSWER_CAP, 90, 'answer_cap']);
  assert.equal(ctl.betweenUntil, 104);
  assert.deepEqual(kinds(nextQuestion(ctl)), ['play:question2']);
});

test('the story budget: every question is asked with at least 30 s, and answers never exceed 180 s', () => {
  // Q1 uses its full 90 s: Q2 gets 60 s, Q3 gets 30 s.
  let ctl = toQuestion1(make());
  openAt(ctl, 12);
  ctl.handle([tick(102)]);
  nextQuestion(ctl); openAt(ctl, 110);
  assert.deepEqual([ctl.current.cap_s, ctl.current.cap_reason], [60, 'story_budget']);
  ctl.handle([tick(170)]);
  nextQuestion(ctl); openAt(ctl, 180);
  assert.equal(ctl.current.cap_s, 30);
  ctl.handle([tick(210)]);
  assert.equal(ctl.terminal.reason, COMPLETE);
  assert.equal(ctl.record().budget_used_s, 180);
  // Q1 uses 20 s: Q2 gets 90 s; Q2 uses 90 s: Q3 gets 70 s.
  ctl = toQuestion1(make());
  openAt(ctl, 12);
  endAnswer(ctl, 32);
  nextQuestion(ctl); openAt(ctl, 40);
  assert.equal(ctl.current.cap_s, 90);
  ctl.handle([tick(130)]);
  nextQuestion(ctl); openAt(ctl, 140);
  assert.equal(ctl.current.cap_s, 70);
  // A late tick never charges more than the cap allowed.
  ctl = toQuestion1(make());
  openAt(ctl, 12);
  ctl.handle([tick(102.4)]);
  assert.equal(ctl.budgetUsed, 90);
});

test('speech over the question that goes on past the guard is the participant answering (D16)', () => {
  const ctl = toQuestion1(make());
  ctl.handle([on(11)]);
  assert.ok(ctl.flags.some((f) => f.name === 'early_speech' && f.phase === QUESTION));
  openAt(ctl, 12);
  assert.ok(ctl.flags.some((f) => f.name === 'speech_in_progress_at_answer_zero'));
  assert.equal(ctl.state, AWAITING_SPEECH, 'not yet known to be the participant');
  ctl.handle([tick(12.5)]);
  assert.equal(ctl.state, AWAITING_SPEECH);
  ctl.handle([tick(12.61)]);                             // guard 0.35 + hangover 0.15 + 0.1
  assert.equal(ctl.state, ANSWERING);
  assert.equal(ctl.current.first_speech, 12);
  ctl.handle([off(14)]);
  assert.ok(kinds(ctl.handle([tick(15)])).includes('commit_prompt'), 'its pause counts, from 14');
  assert.equal(ctl.record().questions[0].boundary_speech[0].outcome, 'participant');
});

test('D16: the question heard in the microphone never invites, at any wait', () => {
  for (const threshold_s of [1.0, 1.5, 2.0]) {
    // Straddling the end (review.md: 11.9-12.1 around 12.0), and starting just after it.
    for (const [s0, s1] of [[11.9, 12.1], [11.0, 12.34], [12.05, 12.3]]) {
      const ctl = toQuestion1(make({ threshold_s }));
      const early = s0 < 12;
      if (early) ctl.handle([on(s0)]);
      openAt(ctl, 12);
      if (!early) ctl.handle([on(s0)]);
      ctl.handle([off(s1)]);
      const acts = [];
      for (let t = s1; t < 40; t += 0.01) acts.push(...ctl.handle([tick(t)]));
      assert.ok(!kinds(acts).includes('commit_prompt'), `${threshold_s} s, ${s0}-${s1}`);
      const q = ctl.record().questions[0];
      assert.deepEqual([q.first_speech, q.candidates.length, q.boundary_speech[0].outcome], [null, 0, 'not_armed']);
      assert.ok(ctl.flags.some((f) => f.name === 'boundary_speech_not_armed'));
      // The participant's own answer afterwards arms as always.
      ctl.handle([on(41), off(43)]);
      assert.ok(kinds(ctl.handle([tick(43 + threshold_s)])).includes('commit_prompt'));
    }
  }
});

test('D16: an answer starting at once is kept, and its pause origin is never before the guard', () => {
  const ctl = toQuestion1(make());
  openAt(ctl, 12);
  ctl.handle([on(12.1), off(12.36)]);
  assert.equal(ctl.current.first_speech, 12.1);
  assert.equal(ctl.current.candidates[0].origin_time, 12.36);
  // Closed while still undecided: no participant speech is claimed.
  const c2 = toQuestion1(make());
  c2.handle([on(11.9)]);
  openAt(c2, 12);
  endAnswer(c2, 12.2);
  const q = c2.record().questions[0];
  assert.deepEqual([q.no_speech, q.boundary_speech[0].outcome], [true, 'undecided']);
  assert.throws(() => make({ boundary_guard_s: -1 }));
});

test('D16: boundary speech accepted before a late offset inside the guard is withdrawn (R70-F09)', () => {
  const ctl = toQuestion1(make());
  ctl.handle([on(11)]);
  openAt(ctl, 12);
  ctl.handle([tick(12.61)]);
  assert.equal(ctl.state, ANSWERING);
  ctl.handle([{ ...off(12.3), t: 12.62 }]);
  assert.deepEqual([ctl.state, ctl.current.first_speech, ctl.current.boundary_speech[0].outcome], [AWAITING_SPEECH, null, 'not_armed']);
  ctl.handle([on(14), off(16)]);
  assert.ok(kinds(ctl.handle([tick(17)])).includes('commit_prompt'), 'the real answer still counts');
});

test('D16: the runner opens the answer when the words end, and keeps the raw file times', () => {
  const audio = fakeAudio();
  const info = audio.clipInfo;
  audio.clipInfo = (clip, opts) => ({ ...info(clip, opts), speech_span_s: clip === 'question' ? [0.1, 1.7] : clip === 'encouragement' ? [0.27, 0.7] : null });
  const r = new TrialRunner({ trial: { trial_id: 'd1', story_id: 'S01', type: DIALOGUE, threshold_s: 1, questions: QS },
    audio, Controller: QuestionTrialController });
  r.start(0);
  runTo(r, audio, 8);
  const p = r.record().plays.find((x) => x.clip === 'question');
  assert.ok(Math.abs(p.speech_end_estimate - (p.audible_start_estimate + 1.7)) < 1e-9);
  assert.ok(Math.abs(p.audible_end_estimate - (p.audible_start_estimate + 2)) < 1e-9, 'raw file end kept');
  assert.equal(r.ctl.current.answer_zero, p.speech_end_estimate);
  assert.equal(r.record().plays[0].speech_end_estimate, undefined, 'no span: nothing invented');
});

test('finalized moves to REVIEW only from FINALIZING; the record lists every question', () => {
  const ctl = toQuestion1(make());
  ctl.handle([{ type: 'stop', t: 11 }]);
  assert.equal(ctl.state, FINALIZING);
  ctl.handle([{ type: 'finalized', t: 12, integrity: { ok: true } }]);
  assert.equal(ctl.state, REVIEW);
  const r = ctl.record();
  assert.equal(r.questions.length, 3);
  assert.ok(r.limits.rule.includes('engineering default'));
  assert.ok(!('timer' in r.questions[0]));
});

test('the constructor refuses bad configurations', () => {
  assert.throws(() => make({ questions: [] }));
  assert.throws(() => make({ questions: ['A', 'A', 'B'] }));
  assert.throws(() => make({ type: DIALOGUE, threshold_s: 0 }));
  assert.throws(() => make({ reserve_s: 70 }));                 // 3 x 70 > 180
  assert.throws(() => make({ between_s: 0 }));
});

// --- through the runner (runner.js with the question controller) --------------------------

import { TrialRunner } from '../src/experiment/runner.js';
import { QUANTUM } from '../src/experiment/capture.js';

const QT = QUANTUM / 48000;
function fakeAudio(durations = { story: 5, instruction: 2, question: 2, encouragement: 0.8 }, delay = 0.02) {
  const a = {
    t: 0, played: [], stopped: [], stoppedClips: [],
    now: () => a.t,
    outputDelay: () => delay,
    play: (clip, when, opts) => { a.played.push({ clip, when, question: opts?.question ?? null }); return { start: when, end: when + durations[clip] }; },
    stopAll: (t) => a.stopped.push(t),
    stopClip: (clip, t) => a.stoppedClips.push({ clip, t }),
    clipInfo: (clip, opts) => ({ key: opts?.question ? `S01_Q${opts.question}` : clip, duration_s: durations[clip] }),
  };
  return a;
}
const runTo = (r, audio, until) => { while (audio.t + QT <= until + 1e-12) { audio.t += QT; r.tick(audio.t); } };

test('runner: question clips play in turn, each answer opens at its estimated audible end', () => {
  const audio = fakeAudio();
  const r = new TrialRunner({ trial: { trial_id: 'p1', story_id: 'S01', type: DIALOGUE, threshold_s: 1.0, questions: QS },
    audio, Controller: QuestionTrialController });
  r.start(0);
  runTo(r, audio, 8);                                    // story 0.05-5.05 (+0.02), question 1 follows
  assert.deepEqual(audio.played.map((p) => [p.clip, p.question]), [['story', null], ['question', 1]]);
  assert.equal(r.state, AWAITING_SPEECH);
  const a1 = r.ctl.current;
  const q1 = r.plays[1];
  assert.equal(a1.answer_zero, q1.audible_end_estimate);
  assert.equal(q1.question_id, 'S01_Q1');
  assert.equal(q1.info.key, 'S01_Q1');
  r.endAnswer(audio.t, { question_id: 'S01_Q1', version: a1.version });
  assert.equal(r.state, BETWEEN);
  runTo(r, audio, audio.t + 2.1);
  assert.deepEqual(audio.played.map((p) => p.question).slice(-1), [2]);
  assert.deepEqual(audio.stopped, [], 'capture and output were never stopped between questions');
});

test('runner: End answer during the encouragement stops that clip only and drops its pending end', () => {
  const audio = fakeAudio({ story: 5, instruction: 2, question: 2, encouragement: 5 });
  const r = new TrialRunner({ trial: { trial_id: 'p1', story_id: 'S01', type: DIALOGUE, threshold_s: 1.0, questions: QS },
    audio, Controller: QuestionTrialController });
  r.start(0);
  runTo(r, audio, 8);
  r.speech({ kind: SPEECH_ONSET, event_time: 8.1, confirmed_time: 8.2 }, 8.2);
  runTo(r, audio, 9);
  r.speech({ kind: SPEECH_OFFSET, event_time: 9.0, confirmed_time: 9.16 }, 9.16);
  runTo(r, audio, 10.5);
  assert.equal(audio.played.at(-1).clip, 'encouragement');
  const a = r.ctl.current;
  r.endAnswer(10.6, { question_id: a.question_id, version: a.version });
  assert.deepEqual(audio.stoppedClips, [{ clip: 'encouragement', t: 10.6 }]);
  assert.equal(r.plays.at(-1).stopped_at, 10.6);
  assert.ok(!r.timed.some((x) => x.event.type === 'prompt_ended'));
  assert.deepEqual(audio.stopped, []);
  assert.equal(r.record().questions[0].prompt.stopped_at, 10.6);
});


// --- R60 fixes and coverage (QCTL-001) -------------------------------------------------------

test('R60-F01: a tap after the cap but before the tick that applies it closes as the cap', () => {
  const ctl = toQuestion1(make());
  openAt(ctl, 12);
  ctl.handle([tick(101.99)]);
  ctl.handle([{ type: 'end_answer', t: 102.5, ...named(ctl) }]);
  const a = ctl.record().questions[0];
  assert.deepEqual([a.end_route, a.ended_at], [ANSWER_CAP, 102]);
  assert.equal(ctl.budgetUsed, 90);
});

test('R60-F01: a completion dated before applied events is applied at the latest applied time', () => {
  const ctl = toQuestion1(make());
  openAt(ctl, 12);
  ctl.handle([on(13), off(14)]);
  ctl.handle([tick(15.001)]);                            // commits the encouragement
  ctl.handle([{ type: 'completion_mark', t: 14.5, ...named(ctl) }]);
  const a = ctl.record().questions[0];
  assert.equal(a.ended_at, 15.001);
  assert.ok(a.prompt.stopped_at >= a.prompt.committed_at);
  assert.ok(ctl.ledger.some((x) => x.kind === 'note' && /encouragement was committed/.test(x.note)));
});

test('R60-F02: End answer just after the encouragement ended is not recorded as stopping it', () => {
  const audio = fakeAudio();
  const r = new TrialRunner({ trial: { trial_id: 'p1', story_id: 'S01', type: DIALOGUE, threshold_s: 1.0, questions: QS },
    audio, Controller: QuestionTrialController });
  r.start(0);
  runTo(r, audio, 8);
  r.speech({ kind: SPEECH_ONSET, event_time: 8.1, confirmed_time: 8.2 }, 8.2);
  runTo(r, audio, 9);
  r.speech({ kind: SPEECH_OFFSET, event_time: 9.0, confirmed_time: 9.16 }, 9.16);
  runTo(r, audio, 10.2);
  const enc = r.plays.at(-1);
  assert.equal(enc.clip, 'encouragement');
  const a = r.ctl.current;
  r.endAnswer(enc.audible_end_estimate + 0.0005, { question_id: a.question_id, version: a.version });
  assert.deepEqual(audio.stoppedClips, []);
  assert.equal(enc.stopped_at, null);
  const p = r.record().questions[0].prompt;
  assert.deepEqual([p.stopped_at, p.ended_at], [null, enc.audible_end_estimate]);
});

test('R60-F03: a caller cannot change the event type or the recorded source', () => {
  const audio = fakeAudio();
  const r = new TrialRunner({ trial: { trial_id: 'p1', story_id: 'S01', type: DIALOGUE, threshold_s: 1.0, questions: QS },
    audio, Controller: QuestionTrialController });
  r.start(0);
  runTo(r, audio, 8);
  const a = r.ctl.current;
  r.completion(audio.t, { type: 'stop', question_id: 'nope', version: 99 });
  assert.equal(r.ctl.terminal, null, 'not a stop');
  r.endAnswer(audio.t, { type: 'completion_mark', source: RESEARCHER_MARK, question_id: a.question_id, version: a.version });
  assert.equal(r.record().questions[0].end_route, PARTICIPANT_BUTTON);
  const closed = r.ctl.ledger.find((x) => x.kind === 'answer_closed');
  assert.equal(closed.source, PARTICIPANT_BUTTON);
});

test('R60-F04: a mark naming another trial or attempt is ignored', () => {
  const ctl = toQuestion1(make({ attempt_id: 'a002' }));
  openAt(ctl, 12);
  ctl.handle([{ type: 'completion_mark', t: 13, ...named(ctl), attempt_id: 'a001' }]);
  ctl.handle([{ type: 'completion_mark', t: 13.1, ...named(ctl), attempt_id: 'a002', trial_id: 'p9' }]);
  assert.equal(ctl.state, AWAITING_SPEECH);
  ctl.handle([{ type: 'completion_mark', t: 13.2, ...named(ctl), attempt_id: 'a002', trial_id: 'p1' }]);
  assert.equal(ctl.state, BETWEEN);
});

test('R60-F06: the time basis is the question study\'s; the encouragement play names its question', () => {
  const audio = fakeAudio();
  const r = new TrialRunner({ trial: { trial_id: 'p1', story_id: 'S01', type: DIALOGUE, threshold_s: 1.0, questions: QS },
    audio, Controller: QuestionTrialController });
  r.start(0);
  runTo(r, audio, 8);
  r.speech({ kind: SPEECH_ONSET, event_time: 8.1, confirmed_time: 8.2 }, 8.2);
  runTo(r, audio, 9);
  r.speech({ kind: SPEECH_OFFSET, event_time: 9.0, confirmed_time: 9.16 }, 9.16);
  runTo(r, audio, 10.2);
  const rec = r.record();
  assert.ok(rec.time_basis.answer_zero && !('recall_zero' in rec.time_basis));
  assert.equal(rec.plays.at(-1).question_id, 'S01_Q1');
});

test('the cap during the encouragement stops the encouragement only and moves on', () => {
  const ctl = toQuestion1(make());
  openAt(ctl, 12);
  ctl.handle([on(13), off(101)]);
  assert.deepEqual(kinds(ctl.handle([tick(102)])), ['show_between']);   // cap first; deadline 102 never committed
  const ctl2 = toQuestion1(make());
  openAt(ctl2, 12);
  ctl2.handle([on(13), off(100)]);
  assert.deepEqual(kinds(ctl2.handle([tick(101)])), ['commit_prompt']);
  assert.deepEqual(kinds(ctl2.handle([tick(102)])), ['stop_prompt', 'show_between']);
  const a = ctl2.record().questions[0];
  assert.deepEqual([a.end_route, a.prompt.stopped_at], [ANSWER_CAP, 102]);
});

test('Stop or fault during the encouragement: the answer is interrupted, the prompt stopped, output stopped once', () => {
  for (const ev of [{ type: 'stop', t: 16 }, { type: 'fault', t: 16, kind: 'capture_gap' }]) {
    const ctl = toQuestion1(make());
    openAt(ctl, 12);
    ctl.handle([on(13), off(14)]);
    ctl.handle([tick(15)]);
    assert.deepEqual(kinds(ctl.handle([ev])), ['stop_output']);
    const a = ctl.record().questions[0];
    assert.deepEqual([a.status, a.prompt.stopped_at], ['interrupted', 16]);
  }
});

test('at equal times: completion beats the cap; fault beats completion', () => {
  let ctl = toQuestion1(make());
  openAt(ctl, 12);
  ctl.handle([tick(102), { type: 'end_answer', t: 102, ...named(ctl) }]);
  assert.equal(ctl.record().questions[0].end_route, PARTICIPANT_BUTTON, 'at the cap time itself completion wins');
  ctl = toQuestion1(make());
  openAt(ctl, 12);
  ctl.handle([tick(50), { type: 'end_answer', t: 50, ...named(ctl) }]);
  assert.equal(ctl.record().questions[0].end_route, PARTICIPANT_BUTTON);
  ctl = toQuestion1(make());
  openAt(ctl, 12);
  ctl.handle([{ type: 'end_answer', t: 20, ...named(ctl) }, { type: 'fault', t: 20, kind: 'x' }]);
  assert.equal(ctl.terminal.reason, FAULT);
  assert.equal(ctl.record().questions[0].status, 'interrupted');
});

test('three questions, each with exactly one encouragement, in one story', () => {
  const ctl = toQuestion1(make());
  for (let q = 1; q <= 3; q++) {
    const z = 20 * q;
    openAt(ctl, z);
    ctl.handle([on(z + 1), off(z + 2)]);
    assert.deepEqual(kinds(ctl.handle([tick(z + 3)])), ['commit_prompt']);
    ctl.handle([{ type: 'prompt_ended', t: z + 4, audible_end: z + 4 }, on(z + 5), off(z + 6)]);
    assert.ok(!kinds(ctl.handle([tick(z + 8)])).includes('commit_prompt'));
    endAnswer(ctl, z + 9);
    if (q < 3) nextQuestion(ctl);
  }
  assert.equal(ctl.terminal.reason, COMPLETE);
  assert.deepEqual(ctl.record().questions.map((a) => !!a.prompt), [true, true, true]);
});

test('question_ended naming another question is ignored', () => {
  const ctl = toQuestion1(make());
  ctl.handle([{ type: 'question_ended', question: 2, t: 12 }]);
  assert.equal(ctl.state, QUESTION);
  assert.ok(ctl.ledger.some((x) => x.kind === 'ignored'));
});

test('runner: Stop during BETWEEN and during a question stops output; the cap-stopped prompt is in the plays', () => {
  for (const when of ['between', 'question']) {
    const audio = fakeAudio();
    const r = new TrialRunner({ trial: { trial_id: 'p1', story_id: 'S01', type: DIALOGUE, threshold_s: 1.0, questions: QS },
      audio, Controller: QuestionTrialController });
    r.start(0);
    runTo(r, audio, 8);
    const a = r.ctl.current;
    r.endAnswer(audio.t, { question_id: a.question_id, version: a.version });
    if (when === 'question') runTo(r, audio, audio.t + 2.2);
    assert.equal(r.state, when === 'between' ? BETWEEN : QUESTION);
    r.stop('researcher', audio.t);
    assert.equal(audio.stopped.length, 1);
    assert.equal(r.ctl.terminal.reason, ABORTED);
  }
  const audio = fakeAudio({ story: 5, instruction: 2, question: 2, encouragement: 5 });
  const r = new TrialRunner({ trial: { trial_id: 'p1', story_id: 'S01', type: DIALOGUE, threshold_s: 1.0, questions: QS,
    answer_cap_s: 4, reserve_s: 4 }, audio, Controller: QuestionTrialController });
  r.start(0);
  runTo(r, audio, 7.2);
  r.speech({ kind: SPEECH_ONSET, event_time: 7.2, confirmed_time: 7.3 }, 7.3);
  runTo(r, audio, 7.6);
  r.speech({ kind: SPEECH_OFFSET, event_time: 7.6, confirmed_time: 7.7 }, 7.7);
  runTo(r, audio, 12);
  const enc = r.plays.find((p) => p.clip === 'encouragement');
  assert.equal(enc.question_id, 'S01_Q1');
  assert.ok(enc.stopped_at !== null, 'stopped by the cap');
  assert.equal(r.record().questions[0].end_route, ANSWER_CAP);
});
