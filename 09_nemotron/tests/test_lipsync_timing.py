"""lipsync_timing.py: when each mora is heard, from the engine's lengths or by
alignment to a timed reference; and voices.make_track's choice of source."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import lipsync_timing as lt  # noqa: E402
import voices  # noqa: E402

RATE = 48000


def mora(text, consonant, vowel, c, v):
    return {"text": text, "consonant": consonant, "consonant_length": c, "vowel": vowel, "vowel_length": v}


def query(speed=1.0, lengths=True):
    k = 1.0 if lengths else 0.0
    return {"speedScale": speed, "prePhonemeLength": 0.1, "postPhonemeLength": 0.1, "accent_phrases": [
        {"moras": [mora("マ", "m", "a", 0.05 * k, 0.10 * k), mora("ッ", None, "cl", None, 0.06 * k),
                   mora("キ", "k", "I", 0.04 * k, 0.05 * k)],
         "pause_mora": {"text": "、", "vowel": "pau", "vowel_length": 0.3 * k}},
        {"moras": [mora("オ", None, "o", None, 0.12 * k), mora("ン", None, "N", None, 0.08 * k)]}]}


def vowel_tone(segments, rate=RATE):
    """A test signal: each (seconds, formants) segment is a two-formant buzz, () is silence."""
    out = []
    for dur, formants in segments:
        t = np.arange(int(dur * rate)) / rate
        x = np.zeros_like(t)
        for f in formants:
            x += np.sin(2 * np.pi * f * t) * (0.5 + 0.5 * np.sin(2 * np.pi * 120 * t))
        out.append(0.2 * x)
    return np.concatenate(out)


class TimelineTest(unittest.TestCase):
    def test_lengths_and_pauses_are_read_from_the_query_and_divided_by_the_speed(self):
        tl = lt.timeline(query())
        self.assertEqual([m["vowel"] for m in tl], ["a", "cl", "I", "pau", "o", "N"])
        self.assertAlmostEqual(tl[0]["t0"], 0.10)            # after the leading silence
        self.assertAlmostEqual(tl[0]["tv"], 0.15)            # after the consonant
        self.assertAlmostEqual(tl[0]["t1"], 0.25)
        self.assertAlmostEqual(tl[3]["t0"], 0.40)            # the pause
        self.assertAlmostEqual(tl[3]["t1"], 0.70)
        slow = lt.timeline(query(speed=0.5))
        self.assertAlmostEqual(slow[4]["t1"], 2 * tl[4]["t1"])
        self.assertTrue(lt.has_timing(query()))
        self.assertFalse(lt.has_timing(query(lengths=False)), "AivisSpeech gives zeros")

    def test_a_question_gets_the_rising_mora_that_the_engine_adds(self):
        # R41-F01: VOICEVOX adds 0.15 s repeating the last vowel of a voiced question phrase.
        q = query()
        q["accent_phrases"][0]["is_interrogative"] = True
        q["accent_phrases"][0]["moras"][-1]["pitch"] = 5.5           # き made voiced
        tl = lt.timeline(q)
        self.assertEqual([m["vowel"] for m in tl], ["a", "cl", "I", "I", "pau", "o", "N"])
        self.assertAlmostEqual(tl[3]["t1"] - tl[3]["t0"], lt.UPSPEAK_S)
        plain = lt.timeline(query())
        self.assertAlmostEqual(tl[-1]["t1"], plain[-1]["t1"] + lt.UPSPEAK_S, msg="later moras move by 0.15 s")
        self.assertEqual(len(lt.timeline(q, upspeak=False)), len(plain))
        q["accent_phrases"][0]["moras"][-1]["pitch"] = 0.0           # devoiced: no rise
        self.assertEqual(len(lt.timeline(q)), len(plain))

    def test_events_hold_each_vowel_close_for_m_b_p_and_rest_for_pauses(self):
        tl = lt.timeline(query())
        ev = lt.events(tl)
        full = [e for e in ev if e[1]]
        self.assertEqual([e[1] for e in full], ["A", "A", "I", "I", "I", "O", "O"], "devoiced き still shows い")
        # The k of き narrows the mouth: halfway through it, a part of い's (already devoiced) shape.
        k = tl[2]
        self.assertIn(((k["t0"] + k["tv"]) / 2, "I", round(full[3][2] * lt.CONSONANT_OPEN, 3)), ev)
        # Undershoot: the 0.05 s devoiced き reaches less than the 0.10 s ま; お (0.12 s) is full.
        self.assertLess(full[3][2], full[0][2])
        self.assertAlmostEqual(full[3][2], round((lt.SHORT_OPEN + (1 - lt.SHORT_OPEN) * 0.05 / lt.FULL_S) * lt.DEVOICED_OPEN, 3))
        self.assertEqual(full[-1][2], 1.0)
        # Lips together through the m of ま: closed keys at its start and at its vowel onset.
        self.assertIn((tl[0]["t0"], None, 0.0), ev)
        self.assertIn((tl[0]["tv"], None, 0.0), ev)
        # Closed through the pause, っ and ん.
        for k in (1, 3, 5):
            self.assertIn((tl[k]["t0"], None, 0.0), ev)
            self.assertIn((tl[k]["t1"], None, 0.0), ev)
        times = [e[0] for e in ev]
        self.assertEqual(times, sorted(times))

    def test_which_consonants_narrow_the_mouth(self):
        # R43-F04: glides and h do not; a consonant under 0.02 s does not; m, b, p close fully.
        def one(consonant, c_len):
            return [{"text": "x", "consonant": consonant, "vowel": "a", "t0": 0.1, "tv": 0.1 + c_len, "t1": 0.3 + c_len}]
        def narrowed(ev):
            return [e for e in ev if e[1] == "A" and e[2] < 0.5]
        self.assertEqual(len(narrowed(lt.events(one("k", 0.06)))), 1)
        for c in ("y", "w", "h"):
            self.assertEqual(narrowed(lt.events(one(c, 0.06))), [], c)
        self.assertEqual(narrowed(lt.events(one("k", 0.015))), [], "too short to show")
        ev = lt.events(one("m", 0.06))
        self.assertEqual(narrowed(ev), [], "m closes instead")
        self.assertIn((0.1, None, 0.0), ev)
        self.assertIn((0.16, None, 0.0), ev)

    def test_median_of_timelines_outvotes_one_bad_alignment(self):
        tl = lt.timeline(query())
        late = [{**m, "t0": m["t0"] + 0.5, "tv": m["tv"] + 0.5, "t1": m["t1"] + 0.5} for m in tl]
        med = lt.median_timeline([tl, late, tl])
        self.assertEqual([m["tv"] for m in med], [m["tv"] for m in tl])
        with self.assertRaises(ValueError):
            lt.median_timeline([tl, tl[:-1]])


class AlignmentTest(unittest.TestCase):
    def test_dtw_finds_a_known_warp(self):
        a = np.r_[np.zeros(5), np.ones(10), 2 * np.ones(5)][:, None]
        b = np.r_[np.zeros(10), np.ones(5), 2 * np.ones(10)][:, None]
        path = lt.dtw_path(a, b)
        self.assertEqual(tuple(path[0]), (0, 0))
        self.assertEqual(tuple(path[-1]), (len(a) - 1, len(b) - 1))
        self.assertTrue(np.all(np.diff(path, axis=0) >= 0), "monotonic")
        for i, j in path:
            self.assertEqual(a[i, 0], b[j, 0], "each level is matched to the same level")

    def test_a_timeline_is_carried_onto_a_slower_clip_with_a_longer_pause(self):
        A, I, O = (800, 1200), (300, 2300), (500, 900)
        ref = vowel_tone([(0.1, ()), (0.2, A), (0.2, I), (0.15, ()), (0.2, O), (0.1, ())])
        clip = vowel_tone([(0.1, ()), (0.3, A), (0.25, I), (0.5, ()), (0.3, O), (0.1, ())])
        moras = [{"text": "あ", "consonant": None, "vowel": "a", "t0": 0.1, "tv": 0.1, "t1": 0.3},
                 {"text": "い", "consonant": None, "vowel": "i", "t0": 0.3, "tv": 0.3, "t1": 0.5},
                 {"text": "、", "consonant": None, "vowel": "pau", "t0": 0.5, "tv": 0.5, "t1": 0.65},
                 {"text": "お", "consonant": None, "vowel": "o", "t0": 0.65, "tv": 0.65, "t1": 0.85}]
        got = lt.carry(moras, ref, clip)
        truth = [0.1, 0.4, 0.65 + 0.5, 0.65 + 0.5]       # clip onsets of あ, い, (pause end), お
        for m, t in zip([got[0], got[1], got[3]], [truth[0], truth[1], truth[3]]):
            self.assertAlmostEqual(m["tv"], t, delta=0.04, msg=m["text"])

    def test_dtw_frame_distances_are_euclidean(self):
        rng = np.random.default_rng(1)
        a, b = rng.normal(size=(30, 26)), rng.normal(size=(40, 26))
        path = lt.dtw_path(a, b)
        # Brute-force DTW cost for comparison.
        d = np.sqrt(((a[:, None] - b[None]) ** 2).sum(-1))
        c = np.full((31, 41), np.inf); c[0, 0] = 0
        for i in range(1, 31):
            for j in range(1, 41):
                c[i, j] = d[i - 1, j - 1] + min(c[i - 1, j - 1], c[i - 1, j], c[i, j - 1])
        self.assertAlmostEqual(sum(d[i, j] for i, j in path), c[30, 40], places=3)

    def test_overlong_clips_are_refused(self):
        with self.assertRaises(ValueError):
            lt.dtw_path(np.zeros((lt.MAX_FRAMES + 1, 2)), np.zeros((10, 2)))


class TrackSourceTest(unittest.TestCase):
    def tone_for(self, q):
        tl = lt.timeline(q)
        end = tl[-1]["t1"] + 0.1
        segs, t = [], 0.0
        for m in tl:
            if m["t0"] > t:
                segs.append((m["t0"] - t, ()))
            segs.append((m["t1"] - m["t0"], () if m["vowel"] in ("pau", "cl", "N") else (700, 1100)))
            t = m["t1"]
        segs.append((end - t, ()))
        return vowel_tone(segs)

    def test_engine_lengths_are_used_when_the_engine_gives_them(self):
        q = query()
        x = self.tone_for(q)
        track, reading, _ = voices.make_track(x, q)
        self.assertEqual(track["timing"], "engine-phoneme-timing")
        a = dict(map(tuple, track["tracks"]["A"]))
        tl = lt.timeline(q)
        peak = max(a, key=a.get)
        self.assertTrue(tl[0]["tv"] <= peak <= tl[0]["t1"], "あ is open during its own vowel")
        self.assertEqual(track["moras"], [m["text"] for m in tl])

    def test_a_nemo_question_clip_and_its_references_carry_the_rising_mora(self):
        # LIPSYNC-001-R42-F01: the rise must reach the track, not only timeline().
        q = query()
        q["accent_phrases"][0]["is_interrogative"] = True
        q["accent_phrases"][0]["moras"][-1]["pitch"] = 5.5
        track, _, _ = voices.make_track(self.tone_for(q), q)
        self.assertIn("ー", track["moras"])
        sys.path.insert(0, str(ROOT / "tests"))
        from test_voices import FakeNemo  # noqa: E402
        refs = voices.nemo_references(q, FakeNemo())
        self.assertTrue(all("ー" in [m["text"] for m in r["moras"]] for r in refs))

    def test_references_are_used_when_the_engine_gives_no_lengths_and_the_old_estimate_otherwise(self):
        timed, untimed = query(), query(lengths=False)
        x = self.tone_for(timed)
        refs = [{"x48": x, "moras": lt.timeline(timed), "voice": "女声1/ノーマル", "style_id": 1}] * 3
        track, _, _ = voices.make_track(x, untimed, refs)
        self.assertEqual(track["timing"], "reference-aligned")
        self.assertEqual(len(track["references"]), 3)
        old, _, _ = voices.make_track(x, untimed, None)
        self.assertEqual(old["timing"], "audio-aligned-estimate")


if __name__ == "__main__":
    unittest.main()
