"""The measures of verify.py and their negative controls, on made-up signals. No Magic, no audio device.

    .venv/bin/python -m unittest discover -s vj-show -p test_verify.py
"""
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import verify as v  # noqa: E402

RNG = np.random.default_rng(1)
T = np.arange(600) / 30                                                  # 20 s
HITS = np.repeat(RNG.random(80) ** 3, 8)[:600]                            # irregular, so it has one right place


def picture(drive):
    """A square whose size follows `drive`."""
    out = np.zeros((len(drive), v.H, v.W, 3), np.float32)
    for frame, d in zip(out, drive):
        frame[:10 + int(30 * d), :20 + int(60 * d)] = 1
    return out


class Measures(unittest.TestCase):
    def test_level_follows_sound(self):
        cases = {"late copy": (np.roll(HITS, 3), True), "flat": (np.zeros(600), False),
                 "dither only": (1e-5 * (np.arange(600) % 2), False), "other signal": (RNG.random(600), False)}
        for name, (level, passes) in cases.items():
            with self.subTest(name):
                self.assertEqual(v.follow_score(HITS, level, 30) >= v.LEVEL_R, passes)

    def test_picture_reacts_to_sound(self):
        sound = {"level": HITS}
        cases = {"driven": (HITS, True), "still": (np.zeros(600), False), "unrelated": (RNG.random(600), False)}
        for name, (drive, passes) in cases.items():
            with self.subTest(name):
                score, _ = v.reaction(v.picture_features(picture(drive)), sound, 30)
                self.assertEqual(score >= v.REACT_R, passes)

    def test_jumps(self):
        a, b = picture([0, 1])
        cases = {"dissolve": (np.array([a + (b - a) * min(1, i / 120) for i in range(180)]), False),
                 "cut": (np.array([a] * 90 + [b] * 90), True)}
        for name, (frames, jumps) in cases.items():
            with self.subTest(name):
                self.assertEqual(bool(v.jumps(frames).max() > v.JUMP), jumps)

    def test_picture_ok(self):
        black, flat = np.zeros((270, 480, 3), np.uint8), np.full((270, 480, 3), 128, np.uint8)
        line = black.copy()
        line[100:104] = 255                                               # thin, but a picture
        for name, frame, passes in (("black", black, False), ("one colour", flat, False), ("a line", line, True)):
            with self.subTest(name):
                self.assertEqual(v.picture_ok([frame] * 3)[0], passes)

    def test_drop_in_a_kick_stem(self):
        rate = 8000

        def stem(first_kick):
            x = np.zeros(40 * rate)
            for k in np.arange(first_kick, 39.5, 0.5):                     # 120 BPM, each hit 0.1 s
                x[int(k * rate):int((k + 0.1) * rate)] = 1
            return x

        for first in (20.0, 20.49, 21.46):                                # also late in a half second window
            with self.subTest(first=first):
                self.assertAlmostEqual(v.drop_in(stem(first), rate), first, delta=0.02)
        self.assertIsNone(v.drop_in(stem(0.0), rate))                     # no break, no drop

    def test_word_score(self):
        lyrics = [(10.0, "hold me in your arms".split()), (14.0, "until the morning light".split())]
        for name, shown, share in (("sung", [(12, "In your arms")], 1.0), ("misheard", [(12, "One ALARAM")], 0.0),
                                   ("wrong time", [(60, "in your arms")], 0.0)):
            with self.subTest(name):
                self.assertEqual(v.word_score(shown, lyrics, 0)[1], share)

    def test_retime_follows_another_edit(self):
        lyrics = [(10.0, "hold me in your arms".split()), (14.0, "until the morning light".split())]
        intro = [[(31 + i, w) for i, w in enumerate(lyrics[0][1])]]       # 21 s added in front
        other = [[(31 + i, w) for i, w in enumerate("seven tables wait beside the harbour".split())]]
        lines, share = v.retime(lyrics, intro)
        self.assertEqual((lines[0][0], share), (31.0, 1.0))
        self.assertEqual(v.retime(lyrics, other), ([], 0.0))


class Verdicts(unittest.TestCase):
    def test_a_gate_that_cannot_fail_proves_nothing(self):
        for ok, caught, status in ((True, True, "PASS"), (True, False, "NOT PROVEN"), (False, True, "FAIL")):
            with self.subTest(ok=ok, caught=caught):
                self.assertEqual(v.verdict(ok, caught)[0], status)

    def test_timing_on_a_busy_machine_proves_nothing(self):
        saved, real = v.MAX_LOAD, v.os.getloadavg
        try:
            for load, status in ((2.0, "FAIL"), (40.0, "NOT PROVEN")):
                with self.subTest(load=load):
                    v.os.getloadavg = lambda: (load, load, load)
                    self.assertEqual(v.under_load(lambda: ("FAIL", {}))()[0], status)
        finally:
            v.MAX_LOAD, v.os.getloadavg = saved, real


if __name__ == "__main__":
    unittest.main()
