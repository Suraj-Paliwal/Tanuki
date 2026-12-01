// AudioWorklet capture for the iPad bench. Runs on the audio thread.
//
// Posts each render quantum of the first input channel with the context frame
// of its first sample (`currentFrame`), so the page can place samples on the
// shared AudioContext clock and list frame gaps (src/bench/onset.js). It
// outputs silence: the microphone is never routed to the speaker.
//
// If `currentFrame` is not provided, it counts quanta itself and says so; the
// page records that the frame basis was counted, not reported.

class CaptureProcessor extends AudioWorkletProcessor {
  constructor() {
    super();
    this.counted = 0;
    this.running = true;
    this.port.onmessage = (e) => { if (e.data === 'stop') this.running = false; };
  }

  process(inputs) {
    if (!this.running) return false;
    const ch = inputs[0] && inputs[0][0];
    const reported = typeof currentFrame === 'number';
    const frame = reported ? currentFrame : this.counted;
    if (ch && ch.length) {
      const copy = new Float32Array(ch);
      this.port.postMessage({ frame, basis: reported ? 'currentFrame' : 'counted', samples: copy },
        [copy.buffer]);
      this.counted += ch.length;
    } else {
      // No input data this quantum: report it, so it is not mistaken for audio.
      this.port.postMessage({ frame, basis: reported ? 'currentFrame' : 'counted', samples: null });
      this.counted += 128;
    }
    return true;
  }
}

registerProcessor('capture-processor', CaptureProcessor);
