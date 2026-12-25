"""The measures of verification/ and their negative controls, on made-up signals, and the frozen copy. No Magic,
no audio device.

    .venv/bin/python -m unittest discover -s vj-show -p test_verify.py
"""
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from verification import HERE, REPO, gates_show, snapshot  # noqa: E402
from verification import measures as v  # noqa: E402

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

    def test_light_delay_with_music_that_also_makes_light(self):
        sound, hits = v.test_hits(8000, 60)
        times = np.arange(0, len(sound) / 8000, 1 / 60)
        flash = lambda starts, late: np.max([np.where(times >= s + late, np.exp(-(times - s - late).clip(0) / 0.12), 0)
                                             for s in starts], axis=0)
        music = 0.6 * flash(np.arange(0.2, times[-1], 60 / 124), 0)
        for late in (0.0, 0.03, 0.1, 0.3):
            with self.subTest(late=late):
                lowest, delay, highest = v.light_delay(times, np.maximum(flash(hits, late), music), hits)
                self.assertAlmostEqual(delay, late + 1 / 120, delta=0.012)                 # half a frame is the mean wait
                self.assertTrue(lowest <= delay <= highest)
        self.assertIsNone(v.light_delay(times, np.zeros(len(times)), hits))

    def test_soft_pairs_add_pairs_whose_cut_stands_out(self):
        means = [np.full((v.H, v.W, 3), x) for x in (0.0, 1.0, 0.1, 0.9, 0.2, 0.8, 0.45, 0.55)]
        pairs = v.soft_pairs(means, [0.5] * 6 + [0.0] * 2)
        self.assertEqual({frozenset(p) for p in pairs[:3]}, {frozenset(p) for p in v.far_pairs(means)})
        self.assertEqual(set(pairs[3]), {6, 7})                          # calm looks: a small step shows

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


class Stage:
    """Gate 5's view of Magic: looks are flat pictures; `busy` ones jump by themselves, `jumping` wipes step."""

    def __init__(self, busy=(), jumping=False):
        self.driver, self.busy, self.jumping = SimpleNamespace(values={}), busy, jumping

    def show(self, settle=1.0, **values):
        self.driver.values.update(values)

    def watch(self, seconds, each=None):
        small = []
        for i, t in enumerate(np.arange(0, seconds, 1 / 30)):
            if each:
                each(t)
            a, b, x = (self.driver.values[k] for k in ("deckA", "deckB", "xfade"))
            if self.jumping and self.driver.values["mode"] == 1:
                x = float(x > 0.5)
            mix = a / 20 * (1 - x) + b / 20 * x
            small.append(np.full((v.H, v.W, 3), mix + (0.5 if a in self.busy and i % 2 else 0)))
        return SimpleNamespace(small=np.array(small), t=np.arange(len(small)) / 30)


class SoftChanges(unittest.TestCase):
    def test_gate5_proves_only_on_pairs_that_show_a_cut(self):
        names = [str(n) for n in range(10)]
        cases = {"calm looks": (Stage(), "PASS", 0), "one busy look": (Stage(busy=[9]), "PASS", 1),
                 "all busy": (Stage(busy=range(10)), "NOT PROVEN", 5), "a wipe steps": (Stage(jumping=True), "FAIL", 0)}
        for name, (stage, status, blind) in cases.items():
            ctx = {"looks": names, "means": [np.full((v.H, v.W, 3), n / 20) for n in range(10)],
                   "motion": [0.5 if n in stage.busy else 0.0 for n in range(10)]}
            with self.subTest(name):
                got, numbers = gates_show.gate5(stage, ctx)
                self.assertEqual((got, len(numbers["pairs_that_cannot_detect_a_cut"])), (status, blind))


class FrozenCopy(unittest.TestCase):
    def test_every_referenced_file_is_in_the_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            borrowed, dest = Path(tmp).resolve() / "borrowed", Path(tmp).resolve() / "copy"
            slots = re.findall(r'"\$VJ_SHADER_ROOT/([^"]+\.fs)"', (HERE / "looks.json").read_text())
            for slot in slots:
                (borrowed / slot).parent.mkdir(parents=True, exist_ok=True)
                (borrowed / slot).touch()
            with mock.patch.object(snapshot.build, "SHADER_ROOT", str(borrowed)):
                copy = snapshot.freeze(REPO, dest)
            for slot in slots:
                with self.subTest(borrowed=slot):
                    self.assertTrue((dest / "external" / (borrowed / slot).relative_to("/")).exists())
            refs = re.findall(r'"([^"]+\.fs)"', (copy / "looks.json").read_text())
            if (copy / "out" / "Show.magic").exists():
                refs += [n.get("isfFilename") for n in snapshot.m.read(str(copy / "out" / "Show.magic")).iter("Node")
                         if n.get("isfFilename")]
            missing = set(json.loads((dest / "missing.json").read_text()))
            for ref in refs:
                path = Path(os.path.normpath(copy / ref))
                with self.subTest(ref=ref):
                    self.assertTrue(path.is_relative_to(dest))
                    self.assertTrue(path.exists() or str(REPO / path.relative_to(dest)) in missing)
            self.assertEqual((copy / "build.py").read_bytes(), (HERE / "build.py").read_bytes())


class Verdicts(unittest.TestCase):
    def test_a_gate_that_cannot_fail_proves_nothing(self):
        for ok, caught, status in ((True, True, "PASS"), (True, False, "NOT PROVEN"), (False, True, "FAIL")):
            with self.subTest(ok=ok, caught=caught):
                self.assertEqual(v.verdict(ok, caught)[0], status)

    def test_gate4_compares_the_frame_rate_with_its_target_only(self):
        rig = SimpleNamespace(driver=SimpleNamespace(values={}), syphon=SimpleNamespace(size=gates_show.SIZE),
                              show=lambda *a, **k: None, watch=lambda *a: None, restore=lambda: None)
        for fps, status, missed in ((60.0, "PASS", 0), (40.0, "FAIL", 5)):              # 2 looks and 3 transitions
            ctx = {"looks": ["a", "b"], "means": [np.full((v.H, v.W, 3), x) for x in (0.0, 1.0)], "motion": [0, 0]}
            rates = iter([(fps, fps)] * 5 + [(9.0, 9.0)])                               # the heavy shader is last
            with self.subTest(fps=fps), mock.patch.object(gates_show, "fps_stats", lambda *a: next(rates)), \
                    mock.patch.object(gates_show, "open_negative", lambda *a: None), \
                    mock.patch.object(gates_show.build.os, "getloadavg", lambda: (60.0, 60.0, 60.0)):
                got, numbers = gates_show.gate4(rig, ctx)
                self.assertEqual((got, len(numbers["missed"])), (status, missed))

    def test_light_target_inside_the_error_is_no_result(self):
        for delay, status in (((0.02, 0.03, 0.04), "PASS"), ((0.03, 0.04, 0.05), "NOT PROVEN"),
                              ((0.05, 0.06, 0.07), "FAIL"), (None, "FAIL")):
            with self.subTest(delay=delay):
                self.assertEqual(gates_show.light_verdict(delay, True)[0], status)

    def test_a_late_cut_names_its_target(self):
        for delay, missed in ((0.05, 0), (0.2, 1), (-0.1, 1), (None, 1)):
            with self.subTest(delay=delay):
                self.assertEqual(len(gates_show.late("cue", delay, -0.03)), missed)


if __name__ == "__main__":
    unittest.main()
