/**
 * upload - keeps every recording chunk on the iPad until the server has
 * verified the whole attempt (goal.md section 10).
 *
 * A chunk is written to page storage first, then sent. The server's
 * acknowledgement marks it sent; it stays in page storage until the server
 * has checked the attempt's continuity and marked the upload complete, and
 * only then does `release` delete it. A failed send leaves it unsent and is
 * retried, oldest first, so the server receives chunks in order whenever it
 * can. Page storage is a buffer, never the record: Safari can evict it, and
 * the server records any range it never received as a gap.
 *
 * Injected:
 *   store: { put(key, value), delete(key), list() -> [{key, value}] } (async)
 *   send(chunk) -> Promise<{ ok: true } | { ok: false, error, permanent? }>
 *     `permanent`: the server refused this chunk for good (a 4xx other than
 *     408/429). It is marked refused, kept, and skipped, so it cannot block
 *     the chunks behind it (R32-F08).
 *   setTimer(fn, ms) for retries
 */

export const chunkKey = (c) => `${c.session_id}/${c.attempt_id}/${String(c.seq).padStart(6, '0')}`;

export class MemoryStore {
  constructor() { this.map = new Map(); }
  async put(k, v) { this.map.set(k, v); }
  async delete(k) { this.map.delete(k); }
  async list() { return [...this.map.entries()].sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0)).map(([key, value]) => ({ key, value })); }
}

export class UploadQueue {
  constructor({ store, send, setTimer = (fn, ms) => setTimeout(fn, ms), retryMs = [500, 1000, 2000, 5000] }) {
    this.store = store;
    this.send = send;
    this.setTimer = setTimer;
    this.retryMs = retryMs;
    this.failures = 0;
    this.pumping = null;
    this.retryPending = false;
    this.acked = 0;
    this.refused = 0;
    this.lastError = null;
    this.listeners = new Set();
  }

  onChange(fn) { this.listeners.add(fn); return () => this.listeners.delete(fn); }
  emit() { for (const fn of this.listeners) fn(this.status()); }

  status() { return { acked: this.acked, refused: this.refused, failures: this.failures, last_error: this.lastError }; }

  /** Store a chunk, then try to send everything pending. */
  async add(chunk) {
    await this.store.put(chunkKey(chunk), chunk);
    return this.pump();
  }

  /** Chunks not yet acknowledged by the server. */
  async pending() { return (await this.store.list()).filter((x) => !x.value.acked && !x.value.refused).map((x) => x.value); }

  /** Chunks still held on the iPad, acknowledged or not. */
  async held() { return (await this.store.list()).map((x) => x.value); }

  /** Delete an attempt's acknowledged chunks; call only after the server
   * has checked (finalised) the attempt. Refuses while any chunk is still
   * waiting to be sent. Chunks the server refused are kept: they are audio
   * the server does not have. */
  async release(sessionId, attemptId) {
    const mine = (await this.store.list()).filter((x) => x.value.session_id === sessionId && x.value.attempt_id === attemptId);
    if (mine.some((x) => !x.value.acked && !x.value.refused)) throw new Error('release refused: unacknowledged chunks remain');
    let n = 0;
    for (const x of mine) if (x.value.acked) { await this.store.delete(x.key); n++; }
    return n;
  }

  /** Send pending chunks in order until one fails. One pump at a time. */
  pump() {
    if (this.pumping) return this.pumping;
    this.pumping = (async () => {
      try {
        for (;;) {
          const items = (await this.store.list()).filter((x) => !x.value.acked && !x.value.refused);
          if (!items.length) { this.failures = 0; return true; }
          const { key, value } = items[0];
          let res;
          try { res = await this.send(value); } catch (err) { res = { ok: false, error: String(err?.message ?? err) }; }
          if (res && !res.ok && res.permanent) {
            await this.store.put(key, { ...value, refused: res.error ?? 'refused' });
            this.refused++;
            this.lastError = res.error ?? 'refused';
            this.emit();
            continue;
          }
          if (!res || !res.ok) {
            this.failures++;
            this.lastError = res?.error ?? 'send failed';
            this.scheduleRetry();
            this.emit();
            return false;
          }
          await this.store.put(key, { ...value, acked: true });
          this.acked++;
          this.failures = 0;
          this.emit();
        }
      } finally {
        this.pumping = null;
      }
    })();
    return this.pumping;
  }

  scheduleRetry() {
    if (this.retryPending) return;
    this.retryPending = true;
    const ms = this.retryMs[Math.min(this.failures - 1, this.retryMs.length - 1)];
    this.setTimer(() => { this.retryPending = false; this.pump(); }, ms);
  }
}

/** Float32 samples to little-endian bytes, the upload body. */
export function float32Bytes(samples) {
  const out = new Uint8Array(samples.length * 4);
  const dv = new DataView(out.buffer);
  for (let i = 0; i < samples.length; i++) dv.setFloat32(i * 4, samples[i], true);
  return out;
}
