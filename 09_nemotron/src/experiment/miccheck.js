/**
 * miccheck - the microphone check of the session setup (2026-12-09).
 *
 * The iPad records with no automatic gain (goal.md section 5), so a participant who sits far
 * from it, or speaks softly, is recorded barely above the room noise. In the first iPad runs
 * the answers were 50-60 dB below full scale, about 10 dB under the Tanuki's own voice coming
 * back from the loudspeaker; on replay little could be heard, and the speech detector missed an
 * answer. This check measures, before the first story:
 *
 *   1. the room for NOISE_S seconds of quiet (20th percentile of 50 ms frames: the steady room
 *      level, so a cough or a word in that time does not count as room noise);
 *   2. the participant saying a sentence for SPEECH_S seconds (90th percentile of the frames:
 *      the voiced part, not the gaps between words);
 *
 * and says whether the voice is loud enough. Only these levels leave the page: no audio is kept
 * or sent. The thresholds are engineering defaults, recorded with every result, to be confirmed
 * on the iPad in the study room.
 */

export const FRAME_S = 0.05;
export const NOISE_S = 2.0;
export const SPEECH_S = 5.0;
export const LIMITS = Object.freeze({
  // Speech level of the voiced frames, dBFS. The Tanuki's clips came back from the loudspeaker at
  // about -47 dBFS RMS in the first runs; a voice that reaches -40 dBFS stands above them.
  good_speech_dbfs: -40,
  // Below the loudspeaker echo of the Tanuki (about -47 dBFS) a voice is never usable, whatever
  // the room noise (R66-F04): 'quiet' needs at least this level, otherwise 'too_quiet'.
  quiet_speech_dbfs: -50,
  // Speech above the room noise, dB: 15 dB is clearly audible and detectable; under 8 dB the
  // detector misses words.
  good_snr_db: 15,
  min_snr_db: 8,
});

/** Frame levels (dBFS) of a mono float signal, one per FRAME_S. */
export function frameLevels(samples, sampleRate) {
  const n = Math.max(1, Math.round(FRAME_S * sampleRate));
  const out = [];
  for (let i = 0; i + n <= samples.length; i += n) {
    let s = 0;
    for (let j = i; j < i + n; j++) s += samples[j] * samples[j];
    out.push(10 * Math.log10(s / n + 1e-12));
  }
  return out;
}

function percentile(values, p) {
  if (!values.length) return null;
  const v = [...values].sort((a, b) => a - b);
  return v[Math.min(v.length - 1, Math.max(0, Math.round((p / 100) * (v.length - 1))))];
}

/**
 * The result of a check from the frame levels of the quiet part and of the speaking part.
 * verdict: 'good' | 'quiet' (usable, but move closer) | 'too_quiet' | 'no_input'.
 */
export function assessMicCheck(noiseLevels, speechLevels, limits = LIMITS) {
  const noise = percentile(noiseLevels, 20);
  const speech = percentile(speechLevels, 90);
  if (noise === null || speech === null || speech < -100) {
    return { verdict: 'no_input', noise_dbfs: null, speech_dbfs: null, snr_db: null, limits };
  }
  const snr = speech - noise;
  let verdict = 'too_quiet';
  if (speech >= limits.good_speech_dbfs && snr >= limits.good_snr_db) verdict = 'good';
  else if (snr >= limits.min_snr_db && speech >= limits.quiet_speech_dbfs) verdict = 'quiet';
  const r = (x) => Math.round(x * 10) / 10;
  return { verdict, noise_dbfs: r(noise), speech_dbfs: r(speech), snr_db: r(snr), limits };
}

/** What the participant and the researcher read (Japanese for the participant). */
export const MESSAGES = Object.freeze({
  good: { ja: 'よく聞こえています。', en: 'Good: the voice is clearly above the room noise.' },
  quiet: { ja: '少し小さいです。もう少しタブレットに近づいて、お話しください。',
    en: 'Quiet: move the iPad closer (about 40-50 cm) or speak a little louder, and check again.' },
  too_quiet: { ja: '声が小さすぎます。タブレットに近づいて、もう一度お願いします。',
    en: 'Too quiet: the voice is barely above the room noise. Move the iPad closer or use a close microphone, and check again.' },
  no_input: { ja: 'マイクの音が届いていません。', en: 'No sound from the microphone: check it, then try again.' },
});

/**
 * Collects capture quanta for one check: first NOISE_S of quiet, then SPEECH_S of speech.
 * push(samples) returns the phase ('noise', 'speech', 'done'); result() the assessment.
 */
export class MicCheck {
  constructor(sampleRate, { noiseS = NOISE_S, speechS = SPEECH_S } = {}) {
    this.rate = sampleRate;
    this.need = { noise: Math.round(noiseS * sampleRate), speech: Math.round(speechS * sampleRate) };
    this.buf = { noise: [], speech: [] };
    this.got = { noise: 0, speech: 0 };
    this.phase = 'noise';
  }

  push(samples) {
    if (this.phase === 'done' || !samples) return this.phase;
    let i = 0;
    while (i < samples.length && this.phase !== 'done') {
      const ph = this.phase;
      const take = Math.min(samples.length - i, this.need[ph] - this.got[ph]);
      this.buf[ph].push(samples.slice(i, i + take));
      this.got[ph] += take;
      i += take;
      if (this.got[ph] >= this.need[ph]) this.phase = ph === 'noise' ? 'speech' : 'done';
    }
    return this.phase;
  }

  result() {
    const join = (parts) => { const n = parts.reduce((a, p) => a + p.length, 0); const o = new Float32Array(n); let k = 0; for (const p of parts) { o.set(p, k); k += p.length; } return o; };
    return assessMicCheck(frameLevels(join(this.buf.noise), this.rate), frameLevels(join(this.buf.speech), this.rate));
  }
}
