/**
 * questions - the iPad story controller for the question-based study (DEVELOPMENT_PLAN.md,
 * 2026-12-09; protocol "question-v1").
 *
 * One controller per story attempt: the story plays once, then (practice only) the fixed
 * instruction, then three fixed questions one at a time. After each question the
 * participant answers; an answer ends with the participant's End answer button
 * (source participant_button), the researcher's completion mark (researcher_mark), or its
 * time limit. The study moves on by itself through a fixed between-question pause.
 *
 * Like trial.js it is a serialized state machine on the page's AudioContext clock:
 * `handle(batch)` applies events in time order with this precedence at equal times
 *
 *   1 stop  2 fault  3 completion (End answer or mark)  4 answer cap  5 speech resumes
 *   6 prompt commitment  (then everything else, then the end of a between-question pause)
 *
 * and returns actions for the page (`play`, `commit_prompt`, `stop_prompt`, `show_between`,
 * `stop_output`). Every observed event and decision goes into the ledger.
 *
 * Carried unchanged from trial.js (decisions.md D1, D4, D7): the prompt is committed on a
 * tick at or after speech offset + threshold, never before; the guard re-checks everything
 * at commitment; a cancellation before commitment does not use the allowance.
 *
 * New here:
 * - The allowance is one encouragement per QUESTION, reset at the next one; references
 *   get none (each answer runs its own PauseTimer so records match, as before).
 * - Completion is bound to the open answer: it must name that answer's question_id and
 *   lifecycle version, and, when the controller was given them, its trial_id and attempt_id
 *   (a mark from an earlier attempt of the same story never closes this one; R60-F04).
 *   Before the answer opens, after it closes, duplicated or stale (a Q1 mark arriving in Q2),
 *   it is ignored and logged. It may come before any speech. Its source is the route
 *   (End answer = participant_button, mark = researcher_mark), never a caller's field.
 * - A completion after the answer's cap closes it as the cap (the cap is checked on
 *   ticks, so a tap can arrive before the tick that would have closed it); a completion
 *   dated before events already applied is applied at the latest applied time (R60-F01).
 * - A completion or time limit during the encouragement stops the encouragement only;
 *   capture continues.
 * - Time limits (engineering default, recorded; to be confirmed by the researcher): the
 *   answer period runs from the question's audible end and counts thinking pauses and the
 *   encouragement, not story/question playback or the between pause. Each answer's cap is
 *   min(answer_cap_s, story time left - reserve_s x questions still to ask), so every
 *   question is asked, gets at least reserve_s, and the answers never exceed story_budget_s.
 * - Stop or fault ends the story; questions not reached are recorded as such, never as 0.
 * - Speech at the question's end (decisions.md D16): the microphone hears the Tanuki, so a
 *   detected run that began before answer zero + boundary_guard_s is not yet the participant's.
 *   It counts, and can arm the timer, only once it has gone on past that guard; a run that
 *   ends inside it is recorded (boundary_speech, flag boundary_speech_not_armed) and arms
 *   nothing. So no pause is ever counted from before the answer began, and a genuine answer
 *   that starts over the question still counts. The raw audio and events are unchanged.
 */

import { PauseTimer, SPEECH_ONSET, SPEECH_OFFSET, DEFAULT_LATENESS_BUDGET_S, ORIGIN_RUN_END } from './pause.js';

export const PROTOCOL = 'question-v1';

export const READY = 'READY';
export const STORY = 'STORY';
export const INSTRUCTION = 'INSTRUCTION';
export const QUESTION = 'QUESTION';
export const AWAITING_SPEECH = 'AWAITING_SPEECH';
export const ANSWERING = 'ANSWERING';
export const BETWEEN = 'BETWEEN';
export const FINALIZING = 'FINALIZING';
export const REVIEW = 'REVIEW';

export const COMPLETE = 'COMPLETE';
export const ABORTED = 'ABORTED';
export const FAULT = 'FAULT';

export const DIALOGUE = 'dialogue';
export const REFERENCE = 'reference';

export const PARTICIPANT_BUTTON = 'participant_button';
export const RESEARCHER_MARK = 'researcher_mark';
export const ANSWER_CAP = 'answer_cap';

export const DEFAULTS = Object.freeze({ answer_cap_s: 90, story_budget_s: 180, reserve_s: 30, between_s: 2.0,
  // D16: the detector ran on at most 0.156 s after the last word over the 540 draft question
  // clips (tools/check_playback_trigger.mjs), plus at most about 0.083 s output + capture delay on
  // the iPad (validation/ipad_bench.md), plus a margin for the room. To be confirmed in the room.
  boundary_guard_s: 0.35 });

/** The version of the answer-boundary rule; records without it ran without the guard. */
export const BOUNDARY_RULE = 'boundary-guard-1';
const CONFIRM_MARGIN_S = 0.1;           // allowance for the detector's decision lag

const PRIORITY = { stop: 1, fault: 2, end_answer: 3, completion_mark: 3 };
const priorityOf = (e) => {
  if (e.type === 'speech') return e.event.kind === SPEECH_ONSET ? 5 : 7;
  return PRIORITY[e.type] ?? 7;
};
const OPEN = new Set([AWAITING_SPEECH, ANSWERING]);

export class QuestionTrialController {
  /**
   * @param {object} cfg
   *   trial_id, story_id, type ('dialogue' | 'reference'), threshold_s (dialogue only),
   *   questions: three question ids (e.g. ['S01_Q1', 'S01_Q2', 'S01_Q3']),
   *   practice (plays the instruction after the story), answer_cap_s, story_budget_s,
   *   reserve_s, between_s, profile, origin, lateness_budget_s,
   *   attempt_id (optional: completions must then name it)
   */
  constructor(cfg) {
    if (!cfg || !cfg.trial_id) throw new TypeError('trial_id is required');
    if (cfg.type !== DIALOGUE && cfg.type !== REFERENCE) throw new RangeError('type must be dialogue or reference');
    if (cfg.type === DIALOGUE && !(cfg.threshold_s > 0)) throw new RangeError('a dialogue trial needs threshold_s');
    if (!Array.isArray(cfg.questions) || cfg.questions.length < 1 || new Set(cfg.questions).size !== cfg.questions.length
        || !cfg.questions.every((q) => typeof q === 'string' && q)) {
      throw new TypeError('questions must be distinct question ids');
    }
    const c = { ...DEFAULTS, origin: ORIGIN_RUN_END, lateness_budget_s: DEFAULT_LATENESS_BUDGET_S, profile: null,
      practice: false, ...cfg };
    for (const k of ['answer_cap_s', 'story_budget_s', 'between_s']) if (!(c[k] > 0)) throw new RangeError(`${k} must be positive`);
    if (!(c.boundary_guard_s >= 0)) throw new RangeError('boundary_guard_s must be >= 0');
    if (!(c.reserve_s >= 0) || c.reserve_s * c.questions.length > c.story_budget_s) {
      throw new RangeError('reserve_s x questions must fit in story_budget_s');
    }
    this.cfg = Object.freeze({ ...c, questions: Object.freeze([...c.questions]) });
    this.state = READY;
    this.terminal = null;
    this.adjudicated = null;
    this.faults = [];
    this.flags = [];
    this.ledger = [];
    this.seq = 0;
    this.speaking = false;
    this.onsetPending = false;          // set by the runner, as in trial.js (R32-F09)
    this.version = 0;                   // bumped each time an answer opens
    this.k = -1;                        // index of the current question
    this.budgetUsed = 0;
    this.betweenUntil = null;
    this.instruction = null;            // practice: { ended_at }
    this.answers = this.cfg.questions.map((id, i) => ({
      index: i + 1, question_id: id, status: 'pending', version: null,
      question_play_at: null, answer_zero: null, cap_s: null, cap_at: null, cap_reason: null,
      ended_at: null, end_route: null, no_speech: null, first_speech: null,
      timer: null, candidates: [], prompt: null, not_reached_reason: null,
      boundary_speech: [],
    }));
    this.candidate = null;
    this.boundaryRun = null;            // a detected run not yet known to be the participant's (D16)
    this.actions = [];
    this.lastT = -Infinity;             // the latest time applied (R60-F01)
  }

  // --- ledger ----------------------------------------------------------------------

  log(kind, t, payload = {}) {
    const rec = { seq: ++this.seq, kind, t, state: this.state, ...payload };
    if (this.k >= 0 && rec.question === undefined) rec.question = this.k + 1;
    this.ledger.push(rec);
    return rec;
  }

  act(action) {
    this.actions.push(action);
    this.log('action', action.t, { action });
  }

  flag(name, t, detail = {}) {
    const f = { name, t, ...detail };
    if (this.k >= 0 && f.question === undefined) f.question = this.k + 1;
    this.flags.push(f);
    this.log('flag', t, { name, ...detail });
  }

  get active() { return this.state !== READY && this.state !== FINALIZING && this.state !== REVIEW; }

  /** The open answer, or null: what a completion must name. */
  get openAnswer() {
    if (!OPEN.has(this.state)) return null;
    const a = this.answers[this.k];
    return { question_id: a.question_id, version: a.version, index: a.index };
  }

  get current() { return this.k >= 0 ? this.answers[this.k] : null; }

  // --- input ------------------------------------------------------------------------

  handle(batch) {
    this.actions = [];
    const expanded = [];
    batch.forEach((e, i) => {
      if (typeof e.t !== 'number' || !Number.isFinite(e.t)) throw new TypeError(`event ${e.type} has no time`);
      if (e.type === 'tick') {
        expanded.push({ ...e, part: 'cap', prio: 4, i });
        expanded.push({ ...e, part: 'commit', prio: 6, i });
        expanded.push({ ...e, part: 'between', prio: 8, i });
      } else {
        expanded.push({ ...e, prio: priorityOf(e), i });
      }
    });
    expanded.sort((a, b) => a.t - b.t || a.prio - b.prio || a.i - b.i);
    for (const e of expanded) this.apply(e);
    return this.actions;
  }

  apply(e) {
    if (e.t > this.lastT) this.lastT = e.t;
    if (e.part === undefined || e.part === 'cap') {
      const { prio, i, part, ...observed } = e;
      this.log('observed', e.t, { event: e.type === 'speech' ? { type: 'speech', ...e.event } : observed });
    }
    switch (e.type) {
      case 'start': return this.onStart(e);
      case 'story_ended': return this.onStoryEnded(e);
      case 'instruction_ended': return this.onInstructionEnded(e);
      case 'question_ended': return this.onQuestionEnded(e);
      case 'speech': return this.onSpeech(e);
      case 'tick': return e.part === 'cap' ? this.onCapCheck(e) : e.part === 'commit' ? this.onCommitCheck(e) : this.onBetweenCheck(e);
      case 'end_answer': return this.onCompletion(e, PARTICIPANT_BUTTON);
      case 'completion_mark': return this.onCompletion(e, RESEARCHER_MARK);
      case 'stop': return this.onStop(e);
      case 'fault': return this.onFault(e);
      case 'prompt_ended': return this.onPromptEnded(e);
      case 'finalized': return this.onFinalized(e);
      default: this.log('ignored', e.t, { reason: `unknown event ${e.type}` });
    }
  }

  // --- story, instruction, questions ---------------------------------------------------

  onStart(e) {
    if (this.state !== READY) return this.log('ignored', e.t, { reason: 'start when not READY' });
    this.state = STORY;
    this.act({ action: 'play', clip: 'story', story_id: this.cfg.story_id, t: e.t });
  }

  onStoryEnded(e) {
    if (this.state !== STORY) return this.log('ignored', e.t, { reason: 'story_ended outside STORY' });
    if (this.cfg.practice) {
      this.state = INSTRUCTION;
      this.instruction = { ended_at: null };
      this.act({ action: 'play', clip: 'instruction', t: e.t });
    } else {
      this.askNext(e.t);
    }
  }

  onInstructionEnded(e) {
    if (this.state !== INSTRUCTION) return this.log('ignored', e.t, { reason: 'instruction_ended outside INSTRUCTION' });
    this.instruction.ended_at = e.audible_end ?? e.t;
    this.askNext(e.t);
  }

  askNext(t) {
    this.k += 1;
    const a = this.answers[this.k];
    a.status = 'asking';
    a.question_play_at = t;
    this.state = QUESTION;
    this.act({ action: 'play', clip: 'question', question: a.index, question_id: a.question_id, t });
  }

  /** The answer period opens at the question's audible end. */
  onQuestionEnded(e) {
    if (this.state !== QUESTION || (e.question !== undefined && e.question !== this.k + 1)) {
      return this.log('ignored', e.t, { reason: 'question_ended outside its QUESTION' });
    }
    const a = this.answers[this.k];
    const zero = e.audible_end ?? e.t;
    const left = this.cfg.story_budget_s - this.budgetUsed;
    const still = this.answers.length - (this.k + 1);
    const byBudget = left - this.cfg.reserve_s * still;
    a.cap_s = Math.max(0, Math.min(this.cfg.answer_cap_s, byBudget));
    a.cap_reason = byBudget < this.cfg.answer_cap_s ? 'story_budget' : 'answer_cap';
    a.answer_zero = zero;
    a.cap_at = zero + a.cap_s;
    a.status = 'answering';
    a.version = ++this.version;
    a.timer = new PauseTimer(this.cfg.type === DIALOGUE ? this.cfg.threshold_s : 1, {
      profile: this.cfg.profile, latenessBudgetS: this.cfg.lateness_budget_s, origin: this.cfg.origin });
    this.log('answer_open', e.t, { question_id: a.question_id, version: a.version, answer_zero: zero,
      cap_s: a.cap_s, cap_at: a.cap_at, cap_reason: a.cap_reason, budget_used_s: this.budgetUsed });
    this.act({ action: 'answer_open', question: a.index, question_id: a.question_id, version: a.version, t: e.t });
    if (this.speaking) {
      // Speech that began during the question and is still going: the participant answering
      // over it, or the question itself in the microphone. Decided by the guard (D16).
      this.flag('speech_in_progress_at_answer_zero', e.t);
      this.openBoundaryRun(this.lastOnset);
    }
    this.state = AWAITING_SPEECH;
  }

  // --- speech at the question's end (D16) ----------------------------------------------------

  get guardEnd() { return this.current.answer_zero + this.cfg.boundary_guard_s; }

  openBoundaryRun(onset) {
    this.boundaryRun = { onset, offset: null, outcome: 'undecided' };
    this.current.boundary_speech.push(this.boundaryRun);
  }

  /** The run went on past the guard: the participant is answering. */
  confirmBoundaryRun(t) {
    const a = this.current;
    this.boundaryRun.outcome = 'participant';
    this.state = ANSWERING;
    a.first_speech = Math.max(a.answer_zero, this.boundaryRun.onset ?? a.answer_zero);
    a.timer.noteOnset();
    this.log('answer_speech_onset', t, { event_time: a.first_speech, from_boundary: true });
  }

  /** Still speaking well after the guard: counts without waiting for the offset. */
  onBoundaryCheck(t) {
    if (this.state !== AWAITING_SPEECH || !this.boundaryRun || !this.speaking) return;
    const hangover = this.cfg.profile?.hangover_s ?? 0.15;
    if (t >= this.guardEnd + hangover + CONFIRM_MARGIN_S) this.confirmBoundaryRun(t);
  }

  /** The run's offset: true if it may set a pause, false if it ended inside the guard. */
  closeBoundaryRun(e, origin) {
    const run = this.boundaryRun;
    run.offset = origin;
    if (origin < this.guardEnd) {
      if (run.outcome === 'participant') {
        // Accepted by the check before this late offset arrived: the offset decides, as offline.
        this.current.first_speech = null;
        this.state = AWAITING_SPEECH;
        this.log('note', e.t, { note: 'boundary speech accepted, then its offset fell inside the guard: withdrawn' });
      }
      run.outcome = 'not_armed';
      this.boundaryRun = null;
      this.flag('boundary_speech_not_armed', e.t, { onset: run.onset, offset: origin, guard_end: this.guardEnd });
      return false;
    }
    if (this.state === AWAITING_SPEECH) this.confirmBoundaryRun(e.t);
    this.boundaryRun = null;
    return true;
  }

  // --- speech and the encouragement ---------------------------------------------------------

  onSpeech(e) {
    const ev = e.event;
    if (ev.kind === SPEECH_ONSET) { this.speaking = true; this.lastOnset = ev.event_time; }
    else if (ev.kind === SPEECH_OFFSET) this.speaking = false;

    if (this.state === STORY || this.state === INSTRUCTION || this.state === QUESTION || this.state === BETWEEN) {
      // Retained and flagged; never treated as an answer.
      if (ev.kind === SPEECH_ONSET) this.flag('early_speech', e.t, { phase: this.state, event_time: ev.event_time });
      return;
    }
    const a = this.current;
    if (this.state === AWAITING_SPEECH) {
      if (ev.kind === SPEECH_OFFSET) {
        if (!this.boundaryRun || !this.closeBoundaryRun(e, a.timer.originTime(ev))) return;
        this.noteAnswerOffset(e, ev);
        return;
      }
      if (ev.event_time < a.answer_zero) this.flag('early_speech', e.t, { phase: 'straddles_answer_zero', event_time: ev.event_time });
      if (ev.event_time < this.guardEnd) { this.openBoundaryRun(ev.event_time); return; }
      this.state = ANSWERING;
      a.first_speech = ev.event_time;
      a.timer.noteOnset();
      this.log('answer_speech_onset', e.t, { event_time: ev.event_time });
      return;
    }
    if (this.state !== ANSWERING) return;

    if (ev.kind === SPEECH_ONSET) {
      a.timer.noteOnset();
      if (this.candidate) this.cancelCandidate(e.t, 'speech_resumed');
      if (a.prompt && a.prompt.ended_at === null) {
        this.flag('speech_overlaps_prompt', e.t, { event_time: ev.event_time, committed_at: a.prompt.committed_at });
      }
      return;
    }
    if (this.boundaryRun && !this.closeBoundaryRun(e, a.timer.originTime(ev))) return;
    this.noteAnswerOffset(e, ev);
  }

  /** A participant offset in the open answer: the pause runs from it. */
  noteAnswerOffset(e, ev) {
    const a = this.current;
    a.timer.noteOffset(a.timer.originTime(ev), Math.max(ev.confirmed_time ?? e.t, e.t));
    if (this.cfg.type !== DIALOGUE || a.prompt) return;
    const deadline = a.timer.deadline;
    const cand = { index: a.candidates.length, threshold_s: this.cfg.threshold_s, deadline,
      origin_time: a.timer.silenceSince, scheduled_at: e.t, discovery_lateness_s: a.timer.discoveryLateness,
      committed_at: null, cancelled_at: null, cancel_reason: null };
    a.candidates.push(cand);
    this.candidate = cand;
    this.log('candidate', e.t, { candidate: { ...cand } });
    if (a.timer.tooLate()) {
      this.flag('deadline_already_past', e.t, { deadline, discovery_lateness_s: a.timer.discoveryLateness });
      this.cancelCandidate(e.t, 'deadline_already_past');
    }
  }

  cancelCandidate(t, reason) {
    const c = this.candidate;
    if (!c) return;
    c.cancelled_at = t;
    c.cancel_reason = reason;
    this.candidate = null;
    this.current?.timer?.resetForRearm();
    this.log('candidate_cancelled', t, { index: c.index, reason });
  }

  guard() {
    if (this.terminal) return 'terminal';
    if (this.state !== ANSWERING) return 'not_answering';
    if (this.cfg.type !== DIALOGUE) return 'reference_trial';
    const a = this.current;
    if (a.ended_at !== null) return 'answer_closed';
    if (a.prompt) return 'allowance_used';
    if (this.speaking) return 'speaking';
    if (this.onsetPending) return 'speech_onset_pending';
    return null;
  }

  onCommitCheck(e) {
    const c = this.candidate;
    const a = this.current;
    if (!c || !a?.timer?.eligible(e.t)) return;
    const refusal = this.guard();
    if (refusal) {
      this.log('commit_refused', e.t, { index: c.index, reason: refusal });
      return;
    }
    c.committed_at = e.t;
    this.candidate = null;
    a.prompt = { committed_at: e.t, ended_at: null, stopped_at: null, index: c.index };
    this.act({ action: 'commit_prompt', clip: 'encouragement', question: a.index, question_id: a.question_id, candidate: c.index,
      deadline: c.deadline, commit_delay_s: e.t - c.deadline, t: e.t });
  }

  onPromptEnded(e) {
    const a = this.answers.find((x) => x.prompt && x.prompt.ended_at === null);
    if (a) a.prompt.ended_at = e.audible_end ?? e.t;
  }

  // --- ending an answer --------------------------------------------------------------------

  onCompletion(e, route) {
    const open = this.openAnswer;
    const named = { question_id: e.question_id ?? null, version: e.version ?? null, trial_id: e.trial_id ?? null,
      attempt_id: e.attempt_id ?? null, event_id: e.event_id ?? null, source: route };
    if (!open) {
      return this.log('ignored', e.t, { reason: `${route}: no answer is open`, ...named });
    }
    if (named.question_id !== open.question_id || named.version !== open.version) {
      return this.log('ignored', e.t, { reason: `${route}: names ${named.question_id} v${named.version}, open is ${open.question_id} v${open.version}`, ...named });
    }
    if ((e.trial_id != null && e.trial_id !== this.cfg.trial_id)
        || (this.cfg.attempt_id != null && e.attempt_id !== this.cfg.attempt_id)) {
      return this.log('ignored', e.t, { reason: `${route}: names another trial or attempt`, ...named });
    }
    if (e.source != null && e.source !== route) this.log('note', e.t, { note: `source ${e.source} ignored: the route is ${route}` });
    const a = this.current;
    if (e.t > a.cap_at) {                // at the cap time itself completion wins (precedence 3 over 4)
      // The cap came first; the tick that would have applied it had not arrived yet.
      this.log('note', e.t, { note: `${route} after the cap: the answer closes as the cap`, ...named });
      return this.closeAnswer(a.cap_at, ANSWER_CAP, { cap_reason: a.cap_reason, late_completion: { route, t: e.t } });
    }
    let t = e.t;
    if (t < this.lastT) {
      this.log('note', e.t, { note: `${route} dated before events already applied: applied at ${this.lastT}` });
      t = this.lastT;
    }
    if (a.prompt && a.prompt.committed_at <= t) this.log('note', t, { note: 'completion after the encouragement was committed' });
    this.closeAnswer(t, route, { source: route, event_id: named.event_id });
  }

  onCapCheck(e) {
    if (!OPEN.has(this.state)) return;
    const a = this.current;
    this.onBoundaryCheck(e.t);
    if (e.t >= a.cap_at) this.closeAnswer(e.t, ANSWER_CAP, { cap_reason: a.cap_reason });
  }

  closeAnswer(t, route, detail = {}) {
    const a = this.current;
    if (this.candidate) this.cancelCandidate(t, `answer_closed_${route}`);
    this.boundaryRun = null;
    a.ended_at = t;
    a.end_route = route;
    a.no_speech = a.first_speech === null;
    a.status = 'answered';
    // Time counted against the story budget: never more than the cap allowed.
    this.budgetUsed += Math.max(0, Math.min(t, a.cap_at) - a.answer_zero);
    this.log('answer_closed', t, { question_id: a.question_id, version: a.version, route, no_speech: a.no_speech,
      budget_used_s: this.budgetUsed, ...detail });
    if (a.prompt && a.prompt.ended_at === null) {
      a.prompt.stopped_at = t;
      a.prompt.ended_at = t;
      this.act({ action: 'stop_prompt', question: a.index, t });
    }
    if (this.k === this.answers.length - 1) return this.finish(COMPLETE, t);
    this.state = BETWEEN;
    this.betweenUntil = t + this.cfg.between_s;
    this.act({ action: 'show_between', question: a.index, until: this.betweenUntil, t });
  }

  onBetweenCheck(e) {
    if (this.state === BETWEEN && e.t >= this.betweenUntil) {
      this.betweenUntil = null;
      this.askNext(e.t);
    }
  }

  // --- stop, fault, end ------------------------------------------------------------------------

  onStop(e) {
    if (!this.active) return this.log('ignored', e.t, { reason: 'stop outside an active trial' });
    this.finish(ABORTED, e.t, { stop_reason: e.reason ?? 'stop' });
  }

  onFault(e) {
    const f = { t: e.t, kind: e.kind ?? 'unspecified', detail: e.detail ?? null };
    this.faults.push(f);
    if (!this.active) return;
    this.finish(FAULT, e.t, { kind: f.kind });
  }

  finish(reason, t, detail = {}) {
    if (this.terminal) return;
    this.boundaryRun = null;
    const { reason: _r, t: _t, ...rest } = detail;
    if (this.candidate) this.cancelCandidate(t, `terminal_${reason.toLowerCase()}`);
    if (reason !== COMPLETE) {
      const why = reason === ABORTED ? 'stopped' : 'fault';
      for (const a of this.answers) {
        if (a.status === 'answering') {
          a.ended_at = t; a.end_route = why; a.no_speech = a.first_speech === null; a.status = 'interrupted';
          this.budgetUsed += Math.max(0, Math.min(t, a.cap_at) - a.answer_zero);
          if (a.prompt && a.prompt.ended_at === null) { a.prompt.stopped_at = t; a.prompt.ended_at = t; }
        } else if (a.status === 'asking') {
          a.status = 'not_reached'; a.not_reached_reason = `${why} while the question played`;
        } else if (a.status === 'pending') {
          a.status = 'not_reached'; a.not_reached_reason = why;
        }
      }
    }
    this.terminal = { reason, t, ...rest };
    this.state = FINALIZING;
    this.betweenUntil = null;
    this.act({ action: 'stop_output', reason, t });
    this.log('terminal', t, { reason, ...rest });
  }

  onFinalized(e) {
    if (this.state !== FINALIZING) return this.log('ignored', e.t, { reason: 'finalized outside FINALIZING' });
    this.integrity = e.integrity ?? null;
    this.state = REVIEW;
  }

  adjudicate(outcome, by) {
    if (this.state !== REVIEW) throw new Error('adjudication is allowed only in REVIEW');
    if (!by) throw new TypeError('adjudication needs the person who made it');
    this.adjudicated = { outcome, by };
  }

  /** How each time in this record was obtained (goal.md section 7; R60-F06). */
  timeBasis() {
    return {
      clock: 'AudioContext.currentTime',
      answer_zero: 'estimate: end of the question\'s speech in its clip (speech_span_s; the clip end if unknown) at its scheduled time + reported output latency',
      cap_at: 'estimate: answer_zero + cap_s (per question)',
      prompt_ended_at: 'estimate: prompt scheduled end + reported output latency; stopped_at is when End answer, the mark or the cap stopped it',
      instruction_ended_at: 'practice only: estimate, instruction scheduled end + reported output latency',
      speech_events: 'capture frame times (worklet currentFrame); they lag the sound by the input latency, not measured',
      ended_at: 'the controller time the completion or cap was applied; a button time is not a speech offset',
    };
  }

  // --- record ------------------------------------------------------------------------------------

  record() {
    const c = this.cfg;
    return {
      protocol: PROTOCOL,
      trial_id: c.trial_id, story_id: c.story_id ?? null, type: c.type, practice: !!c.practice,
      threshold_s: c.type === DIALOGUE ? c.threshold_s : null,
      limits: { answer_cap_s: c.answer_cap_s, story_budget_s: c.story_budget_s, reserve_s: c.reserve_s,
        between_s: c.between_s,
        rule: 'cap = min(answer_cap_s, story_budget_s - used - reserve_s x questions still to ask); '
          + 'the answer period runs from the question audible end and includes pauses and the encouragement '
          + '(engineering default, to be confirmed by the researcher)' },
      timer: { threshold_s: c.type === DIALOGUE ? c.threshold_s : 1, origin: c.origin,
        lateness_budget_s: c.lateness_budget_s, profile: c.profile,
        boundary_guard_s: c.boundary_guard_s, boundary_rule: BOUNDARY_RULE },
      state: this.state, terminal: this.terminal, adjudicated: this.adjudicated, integrity: this.integrity ?? null,
      faults: this.faults, flags: this.flags, instruction: this.instruction, budget_used_s: this.budgetUsed,
      questions: this.answers.map(({ timer, ...a }) => ({ ...a, candidates: a.candidates.map((x) => ({ ...x })),
        boundary_speech: a.boundary_speech.map((x) => ({ ...x })),
        prompt: a.prompt ? { ...a.prompt } : null })),
      ledger: this.ledger,
    };
  }
}
