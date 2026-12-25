"""The show policy: what may appear on screen.

    .venv/bin/python -m unittest discover -s vj-show -p test_vocals.py
"""
import json
import os
import sys
import unittest
from dataclasses import replace

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import vocals as v  # noqa: E402

with open(os.path.join(HERE, "words.json"), encoding="utf-8") as f:
    RULES = json.load(f)


def heard(text, confidence=0.95, at=100.0):
    return tuple(v.Word(at + 0.5 * i, at + 0.5 * i + 0.4, w, confidence) for i, w in enumerate(text.split()))


SURE = v.Phrase(heard("fall in your arms", 0.8), heard("fall in your arms", 0.7), level_db=-6, presence=0.9, clarity=0.9)
ONE_DOUBT = SURE.words[:3] + (replace(SURE.words[3], confidence=0.3),)


class Policy(unittest.TestCase):
    def test_never_shown(self):
        cases = {
            "noise": replace(SURE, clarity=0.4),
            "no clear voice": replace(SURE, presence=0.2),
            "low confidence": replace(SURE, words=heard("fall in your arms", 0.3)),
            "one doubtful word": replace(SURE, words=ONE_DOUBT),
            "other transcriber disagrees": replace(SURE, second=heard("one alarm")),
            "no second opinion": replace(SURE, second=()),
            "agreement only at another time": replace(SURE, second=heard("fall in your arms", at=130)),
        }
        for name, phrase in cases.items():
            with self.subTest(name):
                self.assertIsNone(v.decide(v.Memory(), phrase, v.ShowState(), RULES)[1])

    def test_shown(self):
        lyric = heard("in your arms", 1.0)
        cases = {
            "agreement": (SURE, v.ShowState(), ("line", "fall in your arms", "full", "agreement")),
            "quiet is dim, not hidden": (replace(SURE, level_db=-18), v.ShowState(),
                                         ("line", "fall in your arms", "whisper", "agreement")),
            "database text wins": (replace(SURE, words=heard("one alarm", 0.3), lyric=lyric), v.ShowState(),
                                   ("hero", "arms", "full", "lyrics")),
            "drop takes one word": (SURE, v.ShowState(drop=1.0), ("hero", "fall", "full", "agreement")),
        }
        for name, (phrase, state, expected) in cases.items():
            with self.subTest(name):
                item = v.decide(v.Memory(), phrase, state, RULES)[1]
                self.assertEqual((item.role, item.text, item.style, item.proof), expected)

    def test_repeat_is_proof_when_accepted(self):
        rules = {**RULES, "proof": {**RULES["proof"], "accept": ["repeat"]}}
        memory, first, _ = v.decide(v.Memory(), SURE, v.ShowState(), rules)
        again = replace(SURE, words=heard("fall in your arms", at=300))
        second = v.decide(memory, again, v.ShowState(), rules)[1]
        self.assertEqual((first, second.proof), (None, "repeat"))

    def test_hide_that_bans_the_shown_words(self):
        curator = v.Curator(log_file=None)
        curator.consider(SURE)
        curator.hide_that()
        later = replace(SURE, words=heard("fall in your arms", at=300), second=heard("fall in your arms", at=300))
        self.assertIsNone(curator.consider(later))


if __name__ == "__main__":
    unittest.main()
