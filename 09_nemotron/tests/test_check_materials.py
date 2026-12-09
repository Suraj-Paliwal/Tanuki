"""Materials screen (tools/check_materials.py) and the loaded draft stories."""
import json
import shutil
import sys
import tempfile
import unittest
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import check_materials  # noqa: E402


def write_wav(path: Path, x: np.ndarray) -> None:
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(48000)
        w.writeframes(x.astype("<i2").tobytes())


class DraftStoriesTest(unittest.TestCase):
    def test_all_ten_stories_have_text_and_main_stories_seven_units(self):
        t = json.loads((ROOT / "stimuli" / "source" / "texts.json").read_text(encoding="utf-8"))
        for sid, st in t["stories"].items():
            self.assertTrue(st["text"], sid)
            if st["role"] == "main":
                self.assertEqual(len(st["units"]), 7, sid)
        for sid in ("P00", "S07", "S08", "S09"):
            self.assertIn("no native-speaker review", t["stories"][sid]["review"], "marked as a draft")
        for sid in ("S07", "S08", "S09"):
            self.assertEqual([e["unit"] for e in t["stories"][sid]["examples"]], list(range(1, 8)))
            self.assertEqual(check_materials.sentences(t["stories"][sid]["text"]), 4, "the four-sentence structure")

    def test_three_draft_questions_per_story_that_never_name_a_unit(self):
        """question-v1 (DEVELOPMENT_PLAN.md 2026-12-09): three questions, marked draft, the protocol
        instruction; no question contains the answer word of any of its story's units."""
        t = json.loads((ROOT / "stimuli" / "source" / "texts.json").read_text(encoding="utf-8"))
        self.assertEqual(t["protocol"], "question-v1")
        self.assertIn("draft", t["questions_design"]["status"])
        self.assertEqual(t["scripts"]["instruction"],
                         "お話の中で覚えていることを、できるだけご自分の言葉で教えてください。終わったら「以上です」とおっしゃってください。")
        answers = {"火曜日", "水曜日", "木曜日", "金曜日", "月曜日", "土曜日", "日曜日", "午前", "午後", "バス", "電車", "徒歩",
                   "歩いて", "友人", "姉", "弟", "妹", "兄", "近所", "本", "池", "絵", "野菜", "竹", "写真", "魚", "猿", "梅",
                   "しおり", "お茶", "はがき", "封筒", "タオル", "麦茶", "ハンカチ", "帽子", "甘酒", "図書館", "公園", "美術館",
                   "商店街", "植物園", "交流会館", "水族館", "動物園", "神社"}
        for sid, st in t["stories"].items():
            self.assertEqual(len(st["questions"]), 3, sid)
            for q in st["questions"]:
                if st["role"] == "main":
                    self.assertFalse([w for w in answers if w in q], f"{sid}: {q}")
        main = [st["questions"] for st in t["stories"].values() if st["role"] == "main"]
        strip = lambda q: q.split("さん", 1)[-1]  # noqa: E731
        self.assertEqual(len({tuple(map(strip, qs)) for qs in main}), 1, "the same wording in every main story")
        res = check_materials.screen(t, None, None)
        self.assertEqual(sum(r["role"] == "question" for r in res["rows"]), 30)
        self.assertEqual(res["problems"], [])

class ScreenTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_counts_and_the_fifteen_percent_flag(self):
        texts = {"stories": {
            "P00": {"text": "練習です。", "role": "practice (unscored)"},
            "S01": {"text": "あ い。う。", "role": "main"},
            "S02": {"text": "えお。", "role": "main"},
            "S03": {"text": "かき。", "role": "main"},
        }}
        # As voices.synthesize records it: speech_span_s is [start, end] in the clip (R55-F01).
        clip = lambda sid, dur: {"file": f"{sid}.wav", "text": texts["stories"][sid]["text"],   # noqa: E731
                                 "duration_s": dur, "speech_span_s": [0.4, dur - 0.6], "leading_silence_s": 0.4}
        manifest = {"clips": {"S01": clip("S01", 20.0), "S02": clip("S02", 20.5), "S03": clip("S03", 24.0)}}
        manifest["clips"]["S02"]["text"] = "old"
        x = np.zeros(4800, dtype=np.int32)
        x[10:13] = 32767
        write_wav(self.tmp / "S01.wav", x)
        res = check_materials.screen(texts, manifest, self.tmp)
        rows = {r["story_id"]: r for r in res["rows"]}
        self.assertEqual((rows["S01"]["characters"], rows["S01"]["sentences"]), (5, 2), "whitespace not counted")
        self.assertEqual(res["median_duration_s"], 20.5)
        self.assertIn("+17%", rows["S03"]["flag"])
        self.assertIn("3 clipped samples", rows["S01"]["flag"])
        self.assertIn("render again", rows["S02"]["flag"])
        self.assertAlmostEqual(rows["S03"]["trailing_silence_s"], 0.6)
        self.assertAlmostEqual(rows["S03"]["speech_s"], 23.0)
        self.assertEqual(rows["P00"]["flag"], "no rendered clip")
        self.assertNotIn("duration_vs_median", rows["P00"], "practice is not in the comparison")

    def test_review_sheet_is_never_overwritten(self):
        out = self.tmp / "review.csv"
        self.assertEqual(check_materials.main(["--review-sheet", str(out)]), 0)
        lines = out.read_text(encoding="utf-8-sig").splitlines()
        self.assertEqual(len(lines), 11, "header and ten stories")
        with self.assertRaises(SystemExit):
            check_materials.main(["--review-sheet", str(out)])


if __name__ == "__main__":
    unittest.main()
