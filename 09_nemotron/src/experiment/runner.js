/**
 * runner - drives one TrialController from the page's audio clock.
 *
 * The controller decides; the runner carries out its actions on an injected
 * audio port and feeds it events in time order:
 *
 *  - ticks come from the capture worklet's quanta (D1: decisions happen on
 *    the audio callback quantum, on the AudioContext clock);
 *  - speech events come from the DetectorFeed, dated when they were decided;
 *  - clip ends are known in advance from the schedule and delivered on the
 *    first tick at or after their estimated audible end;
 *  - Stop, faults and the completion mark are applied at once, with every
 *    queued event, so they never wait for a tick that may not come (a dead
 *    capture produces no ticks).
 *
 * Audible times are estimates: scheduled time plus the browser's reported
 * output latency. They are labelled so in the record and never called
 * measured onsets (goal.md section 7).
 *
 * The audio port (the page implements it on the AudioContext):
 *   now() -> seconds on the AudioContext clock
 *   outputDelay() -> seconds, the browser's reported output latency (estimate)
 *   play(clip, when, { question }) -> { start, end }  scheduled on the context clock
 *   stopAll(t)
 *   stopClip(clip, t)     question-based study: stop one clip (the encouragement) only
 *   clipInfo(clip, { question }) -> { duration_s, sha256 } (recorded)
 *
 * The controller is TrialController (trial.js, one free-recall period: the legacy study)
 * unless another is passed: QuestionTrialController (questions.js) runs the question-based
 * study (DEVELOPMENT_PLAN.md 2026-12-09), with question clips, End answer and the
 * between-question pause, on the same ticks.
 */

import { TrialController } from './trial.js';

export const DEFAULT_COMMIT_LEAD_S = 0.010;
export const DEFAULT_PLAY_LEAD_S = 0.050;

/** The fields a completion may carry: what it names, never its type or source (R60-F03). */
const naming = (x = {}) => Object.fromEntries(['question_id', 'version', 'trial_id', 'attempt_id', 'event_id', 'action_id']
  .filter((k) => x[k] !== undefined).map((k) => [k, x[k]]));

const CLIP_ENDED = { story: 'story_ended', instruction: 'instruction_ended', encouragement: 'prompt_ended',
  question: 'question_ended' };

export class TrialRunner {
  /**
   * @param {object} o
   *   trial: TrialController config;
   *   audio: the audio port above;
   *   commitLeadS: margin between commitment and the prompt's scheduled start;
   *   playLeadS: margin before a story or instruction starts;
   *   onAction(action), onTerminal(terminal): hooks for the page.
   */
  constructor({ trial, audio, Controller = TrialController, commitLeadS = DEFAULT_COMMIT_LEAD_S,
    playLeadS = DEFAULT_PLAY_LEAD_S, onAction = () => {}, onTerminal = () => {} }) {
    this.ctl = new Controller(trial);
    this.audio = audio;
    this.commitLeadS = commitLeadS;
    this.playLeadS = playLeadS;
    this.onAction = onAction;
    this.onTerminal = onTerminal;
    this.queue = [];          // events waiting for a tick at or after their time
    this.timed = [];          // clip ends: { at, event }
    this.plays = [];          // what was scheduled, for the record
    this.lastTick = null;
    this.terminalSeen = false;
  }

  get state() { return this.ctl.state; }

  /** The researcher's Start, relayed to the iPad; `t` is the page's clock. */
  start(t = this.audio.now()) { this.apply([{ type: 'start', t }]); }

  /** A capture quantum ended at `t`: release due events, then tick. */
  tick(t) {
    this.lastTick = t;
    // An onset already decided by now, though dated after this tick, blocks
    // commitment on this tick (R32-F09).
    const now = this.audio.now();
    this.ctl.onsetPending = this.queue.some((e) => e.type === 'speech' && e.event.kind === 'speech_onset' && e.t <= now);
    const due = [];
    this.timed = this.timed.filter((x) => (x.at <= t ? (due.push(x.event), false) : true));
    this.queue = this.queue.filter((e) => (e.t <= t ? (due.push(e), false) : true));
    this.apply([...due, { type: 'tick', t }]);
  }

  /** A detector event, applied on the next tick at or after it was decided. */
  speech(event, decidedAt) {
    this.queue.push({ type: 'speech', event, t: decidedAt });
  }

  /** Stop, faults and the completion mark: applied immediately, with every queued event and
   *  every clip end already due (a clip that has ended is never treated as playing; R60-F02). */
  urgent(type, fields = {}) {
    const t = fields.t ?? this.audio.now();
    const due = [];
    this.timed = this.timed.filter((x) => (x.at <= t ? (due.push(x.event), false) : true));
    const batch = [...due, ...this.queue, { ...fields, type, t }];       // the type is never a caller's (R60-F03)
    this.queue = [];
    this.apply(batch);
  }

  stop(reason, t) { this.urgent('stop', { reason, t }); }
  fault(kind, detail = null, t) { this.urgent('fault', { kind, detail, t }); }
  completion(t, extra = {}) { this.urgent('completion_mark', { ...naming(extra), t }); }
  /** The participant's End answer button (question-based study); names the open answer. */
  endAnswer(t, extra = {}) { this.urgent('end_answer', { ...naming(extra), t }); }

  /** The page finished the recording for this attempt. */
  finalized(integrity, t = this.audio.now()) {
    this.apply([{ type: 'finalized', integrity, t }]);
  }

  apply(batch) {
    const actions = this.ctl.handle(batch);
    const failures = [];
    for (const a of actions) {
      // A clip that cannot be scheduled, or output that cannot be stopped, is
      // a playback fault; after commitment it is never retried (R32-F02).
      try { this.execute(a); } catch (err) {
        failures.push({ action: a.action, clip: a.clip ?? null, message: String(err?.message ?? err) });
      }
    }
    for (const f of failures) this.urgent('fault', { kind: 'playback_failed', detail: f });
    if (this.ctl.terminal && !this.terminalSeen) {
      this.terminalSeen = true;
      this.onTerminal(this.ctl.terminal);
    }
  }

  execute(a) {
    if (a.action === 'play') {
      this.schedule(a.clip, Math.max(a.t, this.audio.now()) + this.playLeadS, a);
    } else if (a.action === 'commit_prompt') {
      this.schedule(a.clip, Math.max(a.t, this.audio.now()) + this.commitLeadS, a);
    } else if (a.action === 'stop_prompt') {
      // The encouragement only: the answer closed while it played; capture goes on.
      this.audio.stopClip('encouragement', a.t);
      this.timed = this.timed.filter((x) => x.event.type !== 'prompt_ended');
      // The same rule as the controller: stopped if it was still audible (estimate).
      for (const p of this.plays) if (p.clip === 'encouragement' && p.stopped_at === null && p.audible_end_estimate > a.t) p.stopped_at = a.t;
    } else if (a.action === 'stop_output') {
      this.audio.stopAll(a.t);
      this.timed = [];
      for (const p of this.plays) if (p.stopped_at === null && p.scheduled_end > a.t) p.stopped_at = a.t;
    }
    this.onAction(a);
  }

  schedule(clip, when, action) {
    const opts = action.question ? { question: action.question } : undefined;
    const { start, end } = this.audio.play(clip, when, opts);
    const delay = this.audio.outputDelay();
    const p = {
      clip, decided_at: action.t, scheduled_start: start, scheduled_end: end,
      output_delay_estimate_s: delay,
      audible_start_estimate: start + delay, audible_end_estimate: end + delay,
      audible_method: 'scheduled time + reported output latency (estimate, not measured)',
      stopped_at: null, info: this.audio.clipInfo?.(clip, opts) ?? null,
    };
    // Where the words are inside the clip (its manifest's speech_span_s): the raw file times
    // above stay as they are (D16).
    const span = p.info?.speech_span_s;
    if (Array.isArray(span) && Number.isFinite(span[0]) && Number.isFinite(span[1]) && span[0] >= 0 && span[1] > span[0]
        && start + span[1] <= end + 0.05) {
      p.speech_start_estimate = p.audible_start_estimate + span[0];
      p.speech_end_estimate = Math.min(p.audible_end_estimate, p.audible_start_estimate + span[1]);
      p.speech_method = 'audible estimate + speech_span_s of the clip (estimate, not measured)';
    }
    if (action.question) { p.question = action.question; p.question_id = action.question_id ?? null; }
    if (action.action === 'commit_prompt') {
      p.candidate = action.candidate;
      p.deadline = action.deadline;
      p.commit_delay_s = action.commit_delay_s;
      p.deadline_to_audible_estimate_s = p.audible_start_estimate - action.deadline;
    }
    this.plays.push(p);
    const ended = CLIP_ENDED[clip];
    if (ended) {
      // The answer opens when the question's words end, not after the silence closing its file (D16).
      const at = clip === 'question' ? (p.speech_end_estimate ?? p.audible_end_estimate) : p.audible_end_estimate;
      const ev = { type: ended, t: at, audible_end: at };
      if (action.question) ev.question = action.question;
      this.timed.push({ at, event: ev });
    }
  }

  record() {
    return { ...this.ctl.record(), commit_lead_s: this.commitLeadS, play_lead_s: this.playLeadS,
      plays: this.plays,
      // goal.md section 7: say how each time was obtained (R32-F12); per controller (R60-F06).
      time_basis: this.ctl.timeBasis ? { ...this.ctl.timeBasis(), input_latency_reported_s: this.audio.inputLatency?.() ?? null } : {
        clock: 'AudioContext.currentTime',
        recall_zero: 'estimate: instruction scheduled end + reported output latency',
        cap_at: 'estimate: recall_zero + cap_s',
        prompt_ended_at: 'estimate: prompt scheduled end + reported output latency',
        speech_events: 'capture frame times (worklet currentFrame); they lag the sound by the input latency, not measured',
        input_latency_reported_s: this.audio.inputLatency?.() ?? null,
        deadline_to_audible_estimate: 'output-side estimate minus capture-side deadline; understates by the input latency',
      } };
  }
}
