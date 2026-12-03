/**
 * trial - the iPad trial controller (goal.md section 6).
 *
 * One controller per trial attempt. It is a serialized state machine: every
 * input is an event carrying its controller time `t` (seconds on the page's
 * AudioContext clock), and `handle(batch)` applies a batch in time order, with
 * goal.md section 6's precedence for events at the same time:
 *
 *   1 stop  2 fault  3 completion mark  4 recall cap  5 speech resumes
 *   6 prompt commitment  (then everything else)
 *
 * The controller decides; it does not touch audio. `handle` returns actions
 * for the page to carry out (`play`, `stop_output`, `commit_prompt`), and
 * appends every observed event and every decision to an in-memory ledger, so
 * events that lose precedence are kept, not dropped.
 *
 * The rules carried from the reviewed Python reference (decisions.md):
 * - D1: the prompt is committed on a tick at or after the deadline, never
 *   before it. The tick is the audio-callback quantum the page reports.
 * - D4: the deadline is speech offset + threshold, once (src/experiment/pause.js).
 * - D7: immediately before commitment the guard re-checks Stop, fault,
 *   completion, the cap, resumed speech, and the one-prompt allowance.
 * - Rearming: a cancellation before commitment does not use the allowance; a
 *   fresh deadline comes from the next speech offset. Commitment uses it.
 *
 * Proposed operational policies here are the ones goal.md lists as needing
 * research confirmation (rearming, overlap, the scored interval); they are
 * engineering defaults, recorded with each trial, not research decisions.
 */

import { PauseTimer, SPEECH_ONSET, SPEECH_OFFSET, DEFAULT_LATENESS_BUDGET_S, ORIGIN_RUN_END } from './pause.js';

export const READY = 'READY';
export const STORY = 'STORY';
export const INSTRUCTION = 'INSTRUCTION';
export const AWAITING_SPEECH = 'AWAITING_SPEECH';
export const RECALL = 'RECALL';
export const FINALIZING = 'FINALIZING';
export const REVIEW = 'REVIEW';

export const COMPLETION_CANDIDATE = 'COMPLETION_CANDIDATE';
export const ABORTED = 'ABORTED';
export const FAULT = 'FAULT';
export const TIMEOUT = 'TIMEOUT';

export const DIALOGUE = 'dialogue';
export const REFERENCE = 'reference';

/** Lower runs first among events at the same time (goal.md section 6). */
const PRIORITY = { stop: 1, fault: 2, completion_mark: 3 };
const priorityOf = (e) => {
  if (e.type === 'speech') return e.event.kind === SPEECH_ONSET ? 5 : 7;
  return PRIORITY[e.type] ?? 7;
};
// A tick carries both the cap (4) and commitment (6). Speech resuming at the
// same time must be applied between them, so a tick is split in two.

export class TrialController {
  /**
   * @param {object} cfg
   *   trial_id, story_id, type ('dialogue' | 'reference'),
   *   threshold_s (dialogue only), cap_s (default 180),
   *   profile (detector profile, recorded), origin, lateness_budget_s
   */
  constructor(cfg) {
    if (!cfg || !cfg.trial_id) throw new TypeError('trial_id is required');
    if (cfg.type !== DIALOGUE && cfg.type !== REFERENCE) throw new RangeError('type must be dialogue or reference');
    if (cfg.type === DIALOGUE && !(cfg.threshold_s > 0)) throw new RangeError('a dialogue trial needs threshold_s');
    this.cfg = Object.freeze({ cap_s: 180, origin: ORIGIN_RUN_END,
      lateness_budget_s: DEFAULT_LATENESS_BUDGET_S, profile: null, ...cfg });
    this.state = READY;
    this.terminal = null;            // { reason, t, detail }
    this.adjudicated = null;         // set only in REVIEW, by a person
    this.faults = [];                // every fault, even after another terminal reason
    this.flags = [];                 // deviations and notes for analysis
    this.ledger = [];
    this.seq = 0;
    this.recallZero = null;          // instruction audible end
    this.capAt = null;
    this.speaking = false;           // per the detector events
    this.onsetPending = false;       // set by the runner: an onset decided, not yet applied
    this.everSpoke = false;
    this.completionAt = null;
    // Reference trials run the same timer so their records match, but never
    // commit; the offline analysis applies thresholds to the recording.
    this.timer = new PauseTimer(this.cfg.type === DIALOGUE ? this.cfg.threshold_s : 1, {
      profile: this.cfg.profile, latenessBudgetS: this.cfg.lateness_budget_s, origin: this.cfg.origin });
    this.candidates = [];
    this.candidate = null;           // the live, uncommitted candidate
    this.allowanceUsed = false;
    this.prompt = null;              // { committed_at, ended_at }
    this.actions = [];
  }

  // --- ledger --------------------------------------------------------------

  log(kind, t, payload = {}) {
    const rec = { seq: ++this.seq, kind, t, state: this.state, ...payload };
    this.ledger.push(rec);
    return rec;
  }

  act(action) {
    this.actions.push(action);
    this.log('action', action.t, { action });
  }

  flag(name, t, detail = {}) {
    this.flags.push({ name, t, ...detail });
    this.log('flag', t, { name, ...detail });
  }

  get active() {
    return this.state !== READY && this.state !== FINALIZING && this.state !== REVIEW;
  }

  // --- input -----------------------------------------------------------------

  /** Apply a batch of events; returns the actions it produced. */
  handle(batch) {
    this.actions = [];
    const expanded = [];
    batch.forEach((e, i) => {
      if (typeof e.t !== 'number' || !Number.isFinite(e.t)) throw new TypeError(`event ${e.type} has no time`);
      if (e.type === 'tick') {
        expanded.push({ ...e, part: 'cap', prio: 4, i });
        expanded.push({ ...e, part: 'commit', prio: 6, i });
      } else {
        expanded.push({ ...e, prio: priorityOf(e), i });
      }
    });
    expanded.sort((a, b) => a.t - b.t || a.prio - b.prio || a.i - b.i);
    for (const e of expanded) this.apply(e);
    return this.actions;
  }

  apply(e) {
    if (e.part !== 'commit') {
      const { prio, i, part, ...observed } = e;
      this.log('observed', e.t, { event: e.type === 'speech' ? { type: 'speech', ...e.event } : observed });
    }
    switch (e.type) {
      case 'start': return this.onStart(e);
      case 'story_ended': return this.onStoryEnded(e);
      case 'instruction_ended': return this.onInstructionEnded(e);
      case 'speech': return this.onSpeech(e);
      case 'tick': return e.part === 'cap' ? this.onCapCheck(e) : this.onCommitCheck(e);
      case 'completion_mark': return this.onCompletion(e);
      case 'stop': return this.onStop(e);
      case 'fault': return this.onFault(e);
      case 'prompt_ended': return this.onPromptEnded(e);
      case 'finalized': return this.onFinalized(e);
      default: this.log('ignored', e.t, { reason: `unknown event ${e.type}` });
    }
  }

  // --- phases ------------------------------------------------------------------

  onStart(e) {
    if (this.state !== READY) return this.log('ignored', e.t, { reason: 'start when not READY' });
    this.state = STORY;
    this.act({ action: 'play', clip: 'story', story_id: this.cfg.story_id, t: e.t });
  }

  onStoryEnded(e) {
    if (this.state !== STORY) return this.log('ignored', e.t, { reason: 'story_ended outside STORY' });
    this.state = INSTRUCTION;
    this.act({ action: 'play', clip: 'instruction', t: e.t });
  }

  /** Recall time zero is the instruction's audible end (goal.md section 6). */
  onInstructionEnded(e) {
    if (this.state !== INSTRUCTION) return this.log('ignored', e.t, { reason: 'instruction_ended outside INSTRUCTION' });
    const zero = e.audible_end ?? e.t;
    this.recallZero = zero;
    this.capAt = zero + this.cfg.cap_s;
    this.log('recall_zero', e.t, { recall_zero: zero, cap_at: this.capAt });
    if (this.speaking) {
      // Speech that began during the instruction and is still going: kept and
      // flagged as early speech, and it arms the timer, since the participant
      // is now recalling.
      this.flag('speech_in_progress_at_recall_zero', e.t);
      this.state = RECALL;
      this.timer.noteOnset();
    } else {
      this.state = AWAITING_SPEECH;
    }
  }

  onSpeech(e) {
    const ev = e.event;
    if (ev.kind === SPEECH_ONSET) { this.speaking = true; this.everSpoke = true; }
    else if (ev.kind === SPEECH_OFFSET) this.speaking = false;

    if (this.state === STORY || this.state === INSTRUCTION) {
      // Retained and flagged; never treated as recall (goal.md section 6).
      if (ev.kind === SPEECH_ONSET) this.flag('early_speech', e.t, { phase: this.state, event_time: ev.event_time });
      return;
    }
    if (this.state === AWAITING_SPEECH) {
      if (ev.kind !== SPEECH_ONSET) return;
      if (ev.event_time < this.recallZero) this.flag('early_speech', e.t, { phase: 'straddles_recall_zero', event_time: ev.event_time });
      this.state = RECALL;
      this.timer.noteOnset();
      this.log('recall_speech_onset', e.t, { event_time: ev.event_time });
      return;
    }
    if (this.state !== RECALL) return;

    if (ev.kind === SPEECH_ONSET) {
      this.timer.noteOnset();
      if (this.candidate) this.cancelCandidate(e.t, 'speech_resumed');
      if (this.prompt && this.prompt.ended_at === null) {
        this.flag('speech_overlaps_prompt', e.t, { event_time: ev.event_time, committed_at: this.prompt.committed_at });
      }
      return;
    }

    // Offset: a fresh deadline (D4). The deadline became knowable when the
    // controller received the offset (e.t), not only when the detector
    // confirmed it: inference lag counts toward the lateness budget (R32-F04).
    this.timer.noteOffset(this.timer.originTime(ev), Math.max(ev.confirmed_time ?? e.t, e.t));
    if (this.cfg.type !== DIALOGUE || this.allowanceUsed) return;
    const deadline = this.timer.deadline;
    const cand = { index: this.candidates.length, threshold_s: this.cfg.threshold_s, deadline,
      origin_time: this.timer.silenceSince, scheduled_at: e.t,
      discovery_lateness_s: this.timer.discoveryLateness,
      committed_at: null, cancelled_at: null, cancel_reason: null };
    this.candidates.push(cand);
    this.candidate = cand;
    this.log('candidate', e.t, { candidate: { ...cand } });
    if (this.timer.tooLate()) {
      this.flag('deadline_already_past', e.t, { deadline, discovery_lateness_s: this.timer.discoveryLateness });
      this.cancelCandidate(e.t, 'deadline_already_past');
    }
  }

  cancelCandidate(t, reason) {
    const c = this.candidate;
    if (!c) return;
    c.cancelled_at = t;
    c.cancel_reason = reason;
    this.candidate = null;
    this.timer.resetForRearm();
    this.log('candidate_cancelled', t, { index: c.index, reason });
  }

  onCapCheck(e) {
    if ((this.state === AWAITING_SPEECH || this.state === RECALL) && e.t >= this.capAt) {
      this.finish(TIMEOUT, e.t, { no_speech: !this.everSpoke, cap_at: this.capAt });
    }
  }

  /** The guard (D7): every higher-priority condition, re-read at commitment. */
  guard() {
    if (this.terminal) return 'terminal';
    if (this.state !== RECALL) return 'not_in_recall';
    if (this.cfg.type !== DIALOGUE) return 'reference_trial';
    if (this.completionAt !== null) return 'completion_received';
    if (this.allowanceUsed) return 'allowance_used';
    if (this.speaking) return 'speaking';
    // An onset the page has already decided but whose tick has not come yet
    // (ticks lag the audio clock by up to a quantum; R32-F09).
    if (this.onsetPending) return 'speech_onset_pending';
    return null;
  }

  onCommitCheck(e) {
    const c = this.candidate;
    if (!c || !this.timer.eligible(e.t)) return;
    const refusal = this.guard();
    if (refusal) {
      this.log('commit_refused', e.t, { index: c.index, reason: refusal });
      return;
    }
    c.committed_at = e.t;
    this.candidate = null;
    this.allowanceUsed = true;
    this.prompt = { committed_at: e.t, ended_at: null, index: c.index };
    this.act({ action: 'commit_prompt', clip: 'encouragement', candidate: c.index,
      deadline: c.deadline, commit_delay_s: e.t - c.deadline, t: e.t });
  }

  onPromptEnded(e) {
    if (this.prompt) this.prompt.ended_at = e.audible_end ?? e.t;
  }

  onCompletion(e) {
    if (this.completionAt === null) this.completionAt = e.t;
    if (!this.active) return this.log('ignored', e.t, { reason: 'completion mark outside an active trial' });
    if (this.prompt && this.prompt.committed_at <= e.t) {
      this.log('note', e.t, { note: 'completion marked after the prompt was committed' });
    }
    this.finish(COMPLETION_CANDIDATE, e.t);
  }

  onStop(e) {
    if (!this.active) return this.log('ignored', e.t, { reason: 'stop outside an active trial' });
    this.finish(ABORTED, e.t, { stop_reason: e.reason ?? 'stop' });
  }

  onFault(e) {
    const f = { t: e.t, kind: e.kind ?? 'unspecified', detail: e.detail ?? null };
    this.faults.push(f);
    if (!this.active) return; // kept with the attempt even after another ending
    this.finish(FAULT, e.t, { kind: f.kind });
  }

  finish(reason, t, detail = {}) {
    if (this.terminal) return;
    // `detail` never carries `reason` or `t`: they are the terminal envelope.
    const { reason: _r, t: _t, ...rest } = detail;
    detail = rest;
    if (this.candidate) this.cancelCandidate(t, `terminal_${reason.toLowerCase()}`);
    this.terminal = { reason, t, ...detail };
    this.state = FINALIZING;
    this.act({ action: 'stop_output', reason, t });
    this.log('terminal', t, { reason, ...detail });
  }

  onFinalized(e) {
    if (this.state !== FINALIZING) return this.log('ignored', e.t, { reason: 'finalized outside FINALIZING' });
    this.integrity = e.integrity ?? null;
    this.state = REVIEW;
  }

  /** A person's adjudication, only after review begins. Never from a browser event. */
  adjudicate(outcome, by) {
    if (this.state !== REVIEW) throw new Error('adjudication is allowed only in REVIEW');
    if (!by) throw new TypeError('adjudication needs the person who made it');
    this.adjudicated = { outcome, by };
  }

  // --- record ------------------------------------------------------------------

  record() {
    return {
      trial_id: this.cfg.trial_id,
      story_id: this.cfg.story_id ?? null,
      type: this.cfg.type,
      threshold_s: this.cfg.type === DIALOGUE ? this.cfg.threshold_s : null,
      cap_s: this.cfg.cap_s,
      timer: this.timer.asRecord(),
      state: this.state,
      terminal: this.terminal,
      adjudicated: this.adjudicated,
      integrity: this.integrity ?? null,
      faults: this.faults,
      flags: this.flags,
      recall_zero: this.recallZero,
      cap_at: this.capAt,
      completion_mark_at: this.completionAt,
      prompt: this.prompt,
      candidates: this.candidates.map((c) => ({ ...c })),
      ledger: this.ledger,
    };
  }
}
