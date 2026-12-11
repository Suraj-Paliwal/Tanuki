/**
 * video - the camera recording of one trial attempt (saved-video mode; ui/ux.md 3,
 * decisions.md D13).
 *
 * The camera stream is opened by its own labelled tap on the iPad, never with the
 * microphone. In saved-video mode each attempt (trials and practice) records the camera
 * only, with MediaRecorder: the microphone recording stays the separate, authoritative
 * audio for timing and scoring. Pieces are delivered every `timesliceMs`, numbered, and
 * stamped with the audio-clock time at delivery; the server joins them and records any
 * missing piece. The first frame's capture time is not exposed by the browser, so the
 * video-to-audio offset is an estimate and is labelled so.
 *
 * Injected so it runs under Node: the MediaRecorder class, the stream, the clock.
 */

// Safari records MP4 (H.264); WebM where MP4 is not offered. The type actually used is
// the recorder's own report, recorded with every piece.
export const PREFERRED_TYPES = ['video/mp4;codecs=avc1', 'video/mp4', 'video/webm;codecs=vp9', 'video/webm'];

export function pickType(isSupported) {
  return PREFERRED_TYPES.find((t) => { try { return isSupported(t); } catch { return false; } }) ?? null;
}

/** The camera state the iPad shows, in words, never as colour alone (ui/ux.md 4). */
/** The camera indicator: plain Japanese, as the microphone's (2026-12-09). Modes: off or record
 *  (saved video, optional by separate consent; decisions.md D15). */
export function cameraLabel(mode, { on, recording, fault }) {
  if (mode === 'off' || !mode) return 'カメラ：オフ';
  if (recording) return '● 録画中';    // what the camera does now comes first (R68-F02)
  if (fault) return 'カメラ：エラー';
  if (!on) return 'カメラ：オフ';
  return 'カメラ オン（お話の間だけ録画）';
}

export class AttemptVideo {
  /**
   * @param {object} o
   * @param {MediaStream} o.stream            the camera stream (video track only)
   * @param {Function} o.Recorder              the MediaRecorder class
   * @param {string} o.mimeType                from pickType
   * @param {() => number} o.clock             audio-clock seconds (AudioContext.currentTime)
   * @param {(piece) => void} o.onPiece        {seq, blob, t_clock, mime}
   * @param {(kind) => void} o.onFault         once, at the first failure
   */
  constructor({ stream, Recorder, mimeType, clock, onPiece, onFault, timesliceMs = 1000, bitsPerSecond = 1500000 }) {
    Object.assign(this, { stream, Recorder, mimeType, clock, onPiece, onFault, timesliceMs, bitsPerSecond });
    this.seq = 0;
    this.fault = null;
    this.clockStart = null;
    this.clockStop = null;
    this.stopped = null;
    this.rec = null;
  }

  start() {
    const track = this.stream.getVideoTracks()[0];
    if (!track || track.readyState === 'ended') { this.fail('camera_not_on'); return false; }
    this.settings = track.getSettings?.() ?? null;
    try {
      this.rec = new this.Recorder(this.stream, { mimeType: this.mimeType, videoBitsPerSecond: this.bitsPerSecond });
    } catch (e) { this.fail(`recorder_refused: ${e?.message ?? e}`); return false; }
    this.stopped = new Promise((resolve) => { this.rec.onstop = () => { this.clockStop = this.clock(); resolve(); }; });
    this.rec.ondataavailable = (e) => {
      if (!e.data || !e.data.size) return;
      this.onPiece({ seq: this.seq++, blob: e.data, t_clock: this.clock(), mime: this.rec.mimeType || this.mimeType });
    };
    this.rec.onerror = (e) => this.fail(`recorder_error: ${e?.error?.name ?? e?.name ?? 'unknown'}`);
    this.onEnded = () => this.fail('camera_ended');
    track.addEventListener?.('ended', this.onEnded);
    this.track = track;
    this.clockStart = this.clock();
    try { this.rec.start(this.timesliceMs); } catch (e) { this.fail(`recorder_start: ${e?.message ?? e}`); return false; }
    return true;
  }

  fail(kind) {
    if (this.fault) return;
    this.fault = kind;
    this.onFault?.(kind);
    this.stop();
  }

  /** Stop recording; resolves once the last piece has been delivered. */
  async stop() {
    this.track?.removeEventListener?.('ended', this.onEnded);
    if (this.rec && this.rec.state !== 'inactive') { try { this.rec.stop(); } catch { /* already stopping */ } }
    if (this.stopped) await this.stopped;
  }

  record() {
    return { chunks: this.seq, mime: this.rec?.mimeType || this.mimeType, clock_start: this.clockStart,
      clock_stop: this.clockStop, fault: this.fault, settings: this.settings,
      requested_bits_per_second: this.bitsPerSecond, timeslice_ms: this.timesliceMs };
  }
}
