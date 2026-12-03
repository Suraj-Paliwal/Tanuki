/**
 * pause - speech boundaries and the silence deadline, for the iPad controller.
 *
 * A port of the reviewed Python reference in timing.py (DetectorProfile,
 * validate_detector_profile, SpeechSegmenter, PauseTimer). The rules are the
 * ones decisions.md records, and they carry over unchanged:
 *
 * - D4: the threshold is added to the speech offset once, never to the
 *   detector's confirmation time. A frame in the hysteresis band moves the
 *   offset, since the detector is treating it as speech.
 * - A deadline that was already past by more than the lateness budget when it
 *   became knowable is not eligible. The controller records that as a
 *   `deadline_already_past` deviation and rearms rather than speaking.
 * - The timer arms only on participant speech, so silence before speech never
 *   qualifies.
 *
 * Times are seconds on the controller's clock (the page's AudioContext
 * clock, goal.md section 7). `frameTime(i)` maps a detector frame index to
 * the controller time of that frame's start; it comes from the capture
 * timeline, so a boundary survives dropped input frames. Nothing here reads a
 * clock: every input carries its time, so tests are deterministic.
 */

export const SPEECH_ONSET = 'speech_onset';
export const SPEECH_OFFSET = 'speech_offset';
export const ORIGIN_RUN_END = 'run_end';
export const ORIGIN_LAST_STRONG = 'last_strong';
export const DEFAULT_LATENESS_BUDGET_S = 0.050;

/**
 * Detector settings that move protocol boundaries. Part of the frozen
 * configuration and recorded with every trial (D4, goal.md section 14).
 * The defaults are the engineering starting point from timing.py's
 * DEFAULT_PROFILE, not a research decision.
 */
export function detectorProfile(overrides = {}) {
  const p = {
    frame_ms: 32.0,
    speech_threshold: 0.5,
    exit_threshold: 0.35,
    min_speech_ms: 96.0,
    hangover_ms: 150.0,
    detector: 'unset',
    sample_rate: 16000,
    ...overrides,
  };
  if (!(p.frame_ms > 0)) throw new RangeError('frame_ms must be positive');
  if (!(p.exit_threshold > 0 && p.exit_threshold <= p.speech_threshold && p.speech_threshold <= 1)) {
    throw new RangeError('need 0 < exit_threshold <= speech_threshold <= 1');
  }
  if (p.min_speech_ms < 0 || p.hangover_ms < 0) throw new RangeError('durations must be >= 0');
  return Object.freeze({
    ...p,
    frame_s: p.frame_ms / 1000,
    hangover_s: p.hangover_ms / 1000,
    hangover_frames: Math.ceil(p.hangover_ms / p.frame_ms),
    min_speech_frames: Math.max(1, Math.ceil(p.min_speech_ms / p.frame_ms)),
  });
}

export const DEFAULT_PROFILE = detectorProfile();

/**
 * Refuse a profile that cannot serve the shortest threshold: if the
 * hangover plus the decision budget reaches it, every deadline would already
 * be past when the offset is confirmed. This bounds only the fixed part of
 * the reporting delay; the band dwell is data-dependent, which is what the
 * lateness budget in PauseTimer is for.
 */
export function validateDetectorProfile(profile, thresholds, { decisionBudgetS = 0 } = {}) {
  const values = [...thresholds].map(Number);
  if (!values.length) throw new RangeError('no thresholds given');
  const shortest = Math.min(...values);
  if (!(shortest > 0)) throw new RangeError('thresholds must be positive');
  const need = profile.hangover_s + decisionBudgetS;
  if (need >= shortest) {
    throw new RangeError(`detector hangover ${profile.hangover_s.toFixed(3)}s + decision budget `
      + `${decisionBudgetS.toFixed(3)}s >= shortest threshold ${shortest.toFixed(3)}s: the deadline `
      + 'would pass before the offset is confirmed');
  }
}

/**
 * Per-frame speech probabilities in, onset/offset events out.
 *
 * - An onset is the start of the first frame of a run that reached
 *   `min_speech_ms`; a frame below the exit threshold breaks a candidate run,
 *   so a short cough never opens speech.
 * - An offset is the end of the last frame the detector kept as speech
 *   (at or above the exit threshold once in speech), confirmed after
 *   `hangover_ms` of quiet. The last strong frame is reported alongside.
 *
 * `sourceSample(frameIndex)` maps a detector frame start to an index in the
 * preserved recording (goal.md section 6: log the mapping back to original
 * audio); it defaults to identity on detector samples.
 */
export class SpeechSegmenter {
  constructor(profile, frameTime, sourceSample = null) {
    this.profile = profile;
    this.frameTime = frameTime;
    const spf = profile.frame_s * profile.sample_rate;
    this.sourceSample = sourceSample || ((i) => Math.round(i * spf));
    this.nextFrame = 0;
    this.inSpeech = false;
    this.runStart = null;
    this.runFrames = 0;
    this.lastSpeechFrame = null;
    this.lastStrongFrame = null;
    this.bandFrames = 0;
    this.quietFrames = 0;
    this.events = [];
  }

  frameEnd(i) { return this.frameTime(i) + this.profile.frame_s; }

  /** Feed the next frame's probability; returns the events it produced. */
  push(probability) {
    const idx = this.nextFrame++;
    const p = Number(probability);
    const prof = this.profile;
    const out = [];

    if (!this.inSpeech) {
      if (p >= prof.speech_threshold) {
        if (this.runStart === null) { this.runStart = idx; this.runFrames = 0; }
        this.runFrames++;
        if (this.runFrames >= prof.min_speech_frames) {
          const ev = Object.freeze({
            kind: SPEECH_ONSET,
            frame_index: this.runStart,
            event_time: this.frameTime(this.runStart),
            confirmed_time: this.frameEnd(idx),
            source_sample: this.sourceSample(this.runStart),
            frames_considered: this.runFrames,
            band_frames: 0,
            last_strong_frame: null,
            strong_event_time: null,
          });
          this.inSpeech = true;
          this.lastSpeechFrame = idx;
          this.lastStrongFrame = idx;
          this.bandFrames = 0;
          this.quietFrames = 0;
          this.runStart = null;
          this.runFrames = 0;
          this.events.push(ev);
          out.push(ev);
        }
      } else if (p < prof.exit_threshold) {
        this.runStart = null;
        this.runFrames = 0;
      }
      return out;
    }

    // In speech: a band frame keeps the run open and moves the offset origin.
    if (p >= prof.exit_threshold) {
      this.lastSpeechFrame = idx;
      if (p >= prof.speech_threshold) this.lastStrongFrame = idx;
      else this.bandFrames++;
      this.quietFrames = 0;
      return out;
    }

    this.quietFrames++;
    if (this.quietFrames >= prof.hangover_frames) {
      const last = this.lastSpeechFrame ?? idx;
      const strong = this.lastStrongFrame;
      const ev = Object.freeze({
        kind: SPEECH_OFFSET,
        frame_index: last,
        event_time: this.frameEnd(last),
        confirmed_time: this.frameEnd(idx),
        source_sample: this.sourceSample(last + 1),
        frames_considered: this.quietFrames,
        band_frames: this.bandFrames,
        last_strong_frame: strong,
        strong_event_time: strong === null ? null : this.frameEnd(strong),
      });
      this.inSpeech = false;
      this.quietFrames = 0;
      this.bandFrames = 0;
      this.lastSpeechFrame = null;
      this.lastStrongFrame = null;
      this.events.push(ev);
      out.push(ev);
    }
    return out;
  }

  pushAll(probabilities) {
    const out = [];
    for (const p of probabilities) out.push(...this.push(p));
    return out;
  }
}

/**
 * The one place a silence deadline is computed: offset + threshold, with the
 * offset read according to the configured origin. Arms only on speech.
 */
export class PauseTimer {
  constructor(thresholdS, { profile = null, latenessBudgetS = DEFAULT_LATENESS_BUDGET_S,
    origin = ORIGIN_RUN_END } = {}) {
    if (!(thresholdS > 0)) throw new RangeError('thresholdS must be positive');
    if (!(latenessBudgetS >= 0)) throw new RangeError('latenessBudgetS must be >= 0');
    if (origin !== ORIGIN_RUN_END && origin !== ORIGIN_LAST_STRONG) {
      throw new RangeError(`origin must be ${ORIGIN_RUN_END} or ${ORIGIN_LAST_STRONG}`);
    }
    this.thresholdS = thresholdS;
    this.profile = profile;
    this.latenessBudgetS = latenessBudgetS;
    this.origin = origin;
    this.armed = false;
    this.silenceSince = null;
    this.silenceConfirmedAt = null;
    this.speechRuns = 0;
  }

  originTime(ev) {
    if (this.origin === ORIGIN_LAST_STRONG && ev.strong_event_time != null) return ev.strong_event_time;
    return ev.event_time;
  }

  noteEvent(ev) {
    if (ev.kind === SPEECH_ONSET) this.noteOnset();
    else if (ev.kind === SPEECH_OFFSET) this.noteOffset(this.originTime(ev), ev.confirmed_time);
    else throw new RangeError(`unexpected event kind ${ev.kind}`);
  }

  noteOnset() {
    this.armed = true;
    this.speechRuns++;
    this.silenceSince = null;
    this.silenceConfirmedAt = null;
  }

  noteOffset(eventTime, confirmedTime = null) {
    if (!this.armed) return; // participant speech must come first
    this.silenceSince = eventTime;
    this.silenceConfirmedAt = confirmedTime;
  }

  get deadline() {
    return this.armed && this.silenceSince !== null ? this.silenceSince + this.thresholdS : null;
  }

  /** When the controller could first act on the current deadline. */
  knownAt() {
    const d = this.deadline;
    if (d === null) return null;
    return this.silenceConfirmedAt === null ? d : Math.max(d, this.silenceConfirmedAt);
  }

  /** How far past the deadline already was when it became knowable. */
  get discoveryLateness() {
    const d = this.deadline;
    const k = this.knownAt();
    return d === null || k === null ? null : Math.max(0, k - d);
  }

  tooLate() {
    const l = this.discoveryLateness;
    return l !== null && l > this.latenessBudgetS;
  }

  /** Deadline reached and not stale. */
  eligible(now) {
    const d = this.deadline;
    if (d === null || now < d) return false;
    return !this.tooLate();
  }

  /** Back to listening after a cancellation; the next offset sets a fresh deadline. */
  resetForRearm() {
    this.silenceSince = null;
    this.silenceConfirmedAt = null;
  }

  asRecord() {
    return { threshold_s: this.thresholdS, origin: this.origin,
      lateness_budget_s: this.latenessBudgetS, profile: this.profile };
  }
}
