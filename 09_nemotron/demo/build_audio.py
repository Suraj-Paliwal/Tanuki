"""Voices, timeline and subtitles for the participant demo video (DRAFT material).

    python demo/build_audio.py [--voice-set aivisspeech-1310138977] [--avatar boy]

Needs both local voice engines (SETUP.md 3). Everything is synthetic and stays on this PC.
The Tanuki speaks in the chosen voice set; its encouragement is that set's own study clip.
The demo story is NOT one of the study's ten stories, so it teaches none of them.
Then: node demo/render.mjs
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
import voices  # noqa: E402

RATE = 48000
NARRATOR = ("nemo", 10005, 0.95)
PARTICIPANT = ("nemo", 10000, 0.9)

# (speaker, text, English subtitle, view, step, iPad phase, seconds of quiet afterwards)
# speaker N = narrator, T = Tanuki, P = example participant, E = the study's encouragement clip
LISTEN, ASK, ANSWER = "お話を聞いてください", "質問を聞いてください", "覚えていることをお話しください"
SCRIPT = [
    ("N", "これから、たぬきとお話しする実験の、進め方をご説明します。", "This video explains how the session with the Tanuki works.", "title", 0, "", .5),
    ("N", "これは見本です。覚えていただく必要はありません。", "This is only an example. You do not need to remember it.", "title", 0, "", .8),
    ("N", "はじめに、画面のたぬきが、短いお話をします。お話は、一回だけです。", "First, the Tanuki on the screen tells a short story. You hear it once.", "ipad", 1, "", .6),
    ("T", "庭で、猫が昼寝をしていました。雨が降ってきたので、猫は縁側へ走りました。", "Tanuki: A cat was napping in the garden. It started to rain, so the cat ran to the veranda.", "ipad", 1, LISTEN, 1.0),
    ("N", "次に、たぬきが質問をします。質問は、一つのお話に三つです。一つずつ、お尋ねします。", "Next, the Tanuki asks questions: three for each story, one at a time.", "ipad", 2, "", .6),
    ("T", "猫のことを、教えてください。", "Tanuki: Please tell me about the cat.", "ipad", 2, ASK, .3),
    ("P", "猫が、庭で昼寝をしていました。", "Example answer: A cat was napping in the garden.", "ipad", 3, ANSWER, 1.5),
    ("E", "ゆっくりで大丈夫です。ほかに覚えていることはありますか。終わったら「以上です」とおっしゃってください。", "Tanuki: Take your time. Is there anything else you remember? When you have finished, please say \"Ijo desu\" (that is all).", "ipad", 3, ANSWER, .9),
    ("P", "ええと、雨が降って、縁側へ走りました。", "Example answer: Um, it rained, and it ran to the veranda.", "ipad", 3, ANSWER, .7),
    ("P", "以上です。", "Example answer: That is all.", "ipad", 4, ANSWER, .8),
    ("N", "このように、覚えていることを、ご自分の言葉でお話しください。", "Like this, please say what you remember in your own words.", "ipad", 3, "", .5),
    ("N", "お答えの合間に、少し間が空くと、たぬきが一度だけ、声をかけることがあります。", "If there is a short pause while you answer, the Tanuki may speak to you, once.", "ipad", 3, "", .4),
    ("N", "間違いという意味ではありません。そのまま、続けてお話しください。声をかけないお話もあります。", "It does not mean you made a mistake. Please just carry on. In some stories it says nothing.", "ipad", 3, "", .6),
    ("N", "お答えが終わったら、「以上です」とおっしゃってください。画面の「回答を終える」を押しても、終わることができます。", "When you have finished, say \"Ijo desu\". You can also press the \"End answer\" button on the screen.", "ipad", 4, "BUTTON", .7),
    ("N", "思い出せないことは、そのままで構いません。", "If you cannot remember something, that is fine.", "ipad", 4, "", .7),
    ("N", "お話が終わるたびに、係の者が、感想をお聞きします。一から五の、五段階でお答えください。", "After each story, a staff member asks how it felt. You answer on a scale from 1 to 5.", "rating", 5, "", .8),
    ("N", "はじめに練習を一回します。本番は、九つのお話です。途中でお休みもできます。", "We start with one practice story. Then there are nine stories. You can take breaks.", "end", 0, "", .5),
    ("N", "やめたいときは、いつでもおっしゃってください。画面の「実験をやめる」を押すこともできます。", "If you want to stop, tell us at any time. You can also press \"Stop the experiment\" on the screen.", "end", 0, "", .5),
    ("N", "課題中の声を、録音します。これは、認知症の検査や診断ではありません。", "Your voice is recorded during the task. This is not a test or a diagnosis of dementia.", "end", 0, "", .5),
    ("N", "分からないことがあれば、何でもお尋ねください。どうぞ、よろしくお願いいたします。", "Please ask us anything you are unsure about. Thank you.", "end", 0, "", 1.5),
]


def stamp(t: float) -> str:
    ms = round(t * 1000)
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--voice-set", default="aivisspeech-1310138977")
    ap.add_argument("--avatar", default="boy", choices=["boy", "existing"])
    args = ap.parse_args()
    vs = ROOT / "stimuli" / "voices" / args.voice_set
    voice = json.loads((vs / "manifest.json").read_text(encoding="utf-8"))["voice"]
    tanuki = (voice["engine"], int(args.voice_set.rsplit("-", 1)[1]), float(voice["speed"]))
    engines = {k: voices.Engine(k) for k in {NARRATOR[0], PARTICIPANT[0], tanuki[0]}}
    out = HERE / "out"
    out.mkdir(exist_ok=True)
    t, items, parts = 1.0, [], []
    for who, text, en, view, step, phase, gap in SCRIPT:
        if who == "E":
            x = voices.decode_wav((vs / "encouragement.wav").read_bytes())[0]
            track = json.loads((vs / "encouragement.track.json").read_text(encoding="utf-8"))
        else:
            eng, style, speed = {"N": NARRATOR, "P": PARTICIPANT, "T": tanuki}[who]
            c = voices.synthesize(engines[eng], style, text, speed)
            x, track = voices.decode_wav(c["wav"])[0], c["track"] if who == "T" else None
        dur = len(x) / RATE
        items.append({"who": who, "text": text, "en": en, "view": view, "step": step, "phase": phase,
                      "start": round(t, 3), "end": round(t + dur, 3), "track": track})
        parts.append((t, x))
        t += dur + gap
    mix = np.zeros(int((t + .5) * RATE), dtype=np.float32)
    for at, x in parts:
        i = int(at * RATE)
        mix[i:i + len(x)] += x
    (out / "demo.wav").write_bytes(voices.pcm16(np.clip(mix * 1.6, -.98, .98)))
    (out / "timeline.json").write_text(json.dumps({"avatar": args.avatar, "voice_set": args.voice_set,
                                                   "duration": round(len(mix) / RATE, 3), "items": items}, ensure_ascii=False), encoding="utf-8")
    for lang, key in (("ja", "text"), ("en", "en")):
        (out / f"tanuki_demo.{lang}.srt").write_text("\n".join(
            f"{n}\n{stamp(i['start'])} --> {stamp(i['end'])}\n{i[key]}\n" for n, i in enumerate(items, 1)), encoding="utf-8")
    print(f"{len(items)} lines, {len(mix) / RATE:.1f} s; voice {args.voice_set}, Tanuki {args.avatar}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
