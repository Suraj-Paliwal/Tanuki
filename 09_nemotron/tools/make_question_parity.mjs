// Writes tests/fixtures/question_parity.json: question-based stories run through the live
// controller (src/experiment/questions.js) on explicit times, with the encouragement each answer
// committed. tests/test_question_scoring.py checks that the offline per-answer cut
// (analyse_reference.cut with zero = the answer's start) finds the same deadline (R62-F05).
//
//   node tools/make_question_parity.mjs
//
// Speech events reach the controller at their confirmation time, on ticks of one 128-sample
// audio quantum at 48 kHz, as on the iPad. Answers end by End answer at the given times.
import { writeFileSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { QuestionTrialController } from '../src/experiment/questions.js';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const Q = 128 / 48000;
const on = (t) => ({ kind: 'speech_onset', event_time: t, confirmed_time: +(t + 0.096).toFixed(6), frame_index: Math.round(t / 0.032) });
const off = (t) => ({ kind: 'speech_offset', event_time: t, confirmed_time: +(t + 0.16).toFixed(6), frame_index: Math.round(t / 0.032) });

// answers: [zero, end] per question (the next zero more than 2 s after the previous end).
const SCENARIOS = [
  { name: 'speech running into Q2 from its question playback', th: 1.0,
    answers: [[10, 20], [25, 40], [45, 60]], speech: [on(11), off(13), on(24.0), off(27.0), on(47), off(50)] },
  { name: 'silent Q1, speech in Q2 and Q3', th: 1.5,
    answers: [[10, 20], [25, 40], [45, 60]], speech: [on(26), off(28), on(46), off(49)] },
  { name: 'speech resumes inside the threshold, then a pause qualifies', th: 2.0,
    answers: [[10, 25], [30, 45], [50, 65]], speech: [on(11), off(13), on(14.5), off(16), on(31), off(32), on(33.5), off(35)] },
  { name: 'pause too close to the end of each answer', th: 1.5,
    answers: [[10, 20], [25, 35], [40, 50]], speech: [on(11), off(19.0), on(26), off(34.0), on(41), off(49.0)] },
  { name: 'speech straddling the end of Q1 into the pause before Q2', th: 1.0,
    answers: [[10, 20], [25, 40], [45, 60]], speech: [on(18), off(22.0), on(26), off(29), on(46), off(47)] },
  // D16: the question itself in the microphone, at each answer's end, then the participant.
  { name: 'playback over the end of each question never cuts', th: 1.0,
    answers: [[10, 20], [25, 40], [45, 60]], speech: [on(9.0), off(10.1), on(24.0), off(25.3), on(30), off(32), on(45.05), off(45.3)] },
  { name: 'an answer starting at once, inside the guard', th: 1.5,
    answers: [[10, 20], [25, 40], [45, 60]], speech: [on(10.05), off(10.5), on(25.1), off(28), on(44.9), off(45.34), on(46), off(47)] },
];

function run(sc) {
  const ctl = new QuestionTrialController({ trial_id: 'd1', story_id: 'S01', type: 'dialogue', threshold_s: sc.th,
    questions: ['S01_Q1', 'S01_Q2', 'S01_Q3'], between_s: 2.0 });
  const pending = [...sc.speech.map((ev) => ({ type: 'speech', t: ev.confirmed_time, event: ev }))]
    .sort((a, b) => a.t - b.t);
  ctl.handle([{ type: 'start', t: 0 }]);
  ctl.handle([{ type: 'story_ended', t: 1 }]);
  const last = sc.answers[sc.answers.length - 1][1] + 1;
  for (let t = 1 + Q; t <= last; t += Q) {
    const batch = [];
    while (pending.length && pending[0].t <= t) batch.push(pending.shift());
    const k = ctl.k;
    if (ctl.state === 'QUESTION' && t >= sc.answers[k][0]) batch.push({ type: 'question_ended', question: k + 1, t: sc.answers[k][0], audible_end: sc.answers[k][0] });
    const open = ctl.openAnswer;
    if (open && t >= sc.answers[open.index - 1][1]) batch.push({ type: 'end_answer', t, question_id: open.question_id, version: open.version });
    batch.push({ type: 'tick', t });
    ctl.handle(batch);
    if (ctl.terminal) break;
  }
  const rec = ctl.record();
  return { name: sc.name, threshold_s: sc.th,
    // Only the speech entries of the ledger: the offline cut reads nothing else, and the ticks made the file 24 MB.
    trial: { ...rec, ledger: rec.ledger.filter((x) => x.kind === 'observed' && x.event?.type === 'speech'), detector_events: sc.speech },
    live_commits: rec.questions.map((q) => q.candidates.find((c) => c.committed_at !== null)?.deadline ?? null) };
}

const out = { generated_by: 'tools/make_question_parity.mjs', controller: 'src/experiment/questions.js',
  note: 'live commits per question; the offline cut per answer must find the same deadline', scenarios: SCENARIOS.map(run) };
writeFileSync(join(ROOT, 'tests', 'fixtures', 'question_parity.json'), JSON.stringify(out, null, 1) + '\n');
console.log(out.scenarios.map((s) => `${s.name}: ${JSON.stringify(s.live_commits)}`).join('\n'));
