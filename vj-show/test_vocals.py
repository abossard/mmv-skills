"""The show policy: what may appear on screen.

    .venv/bin/python -m unittest discover -s vj-show -p test_vocals.py
"""
import json
import os
import queue
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import vocals as v  # noqa: E402

with open(os.path.join(HERE, "words.json"), encoding="utf-8") as f:
    RULES = json.load(f)


def heard(text, at=100.0):
    return tuple(v.Word(at + 0.5 * i, at + 0.5 * i + 0.4, w) for i, w in enumerate(text.split()))


SURE = v.Phrase(heard("fall in your arms"), level_db=-6)


class Policy(unittest.TestCase):
    def test_never_shown(self):
        just_shown = v.Memory(shown_at=SURE.words[-1].end - 2)
        cases = {
            "no words": (v.Memory(), replace(SURE, words=())),
            "only filler words": (v.Memory(shown_at=90), replace(SURE, words=heard("oh yeah"))),
            "too soon after the last words": (just_shown, SURE),
            "the operator wants fewer words": (v.Memory(shown_at=95, pace=4.0), SURE),
        }
        for name, (memory, phrase) in cases.items():
            with self.subTest(name):
                self.assertIsNone(v.decide(memory, phrase, v.ShowState(), RULES)[1])

    def test_shown(self):
        cases = {
            "hero first": (SURE, v.ShowState(), v.Memory(), ("hero", "fall", "full", "agreement")),
            "a line soon after": (SURE, v.ShowState(), v.Memory(shown_at=96), ("line", "fall in your arms", "full",
                                                                              "agreement")),
            "quiet is dim, not hidden": (replace(SURE, level_db=-18), v.ShowState(), v.Memory(),
                                         ("hero", "fall", "whisper", "agreement")),
            "database text wins": (replace(SURE, lyric=heard("in your arms")), v.ShowState(), v.Memory(),
                                   ("hero", "arms", "full", "lyrics")),
            "drop takes one word": (SURE, v.ShowState(drop=1.0), v.Memory(shown_at=99),
                                    ("hero", "fall", "full", "agreement")),
        }
        for name, (phrase, state, memory, expected) in cases.items():
            with self.subTest(name):
                item = v.decide(memory, phrase, state, RULES)[1]
                self.assertEqual((item.role, item.text, item.style, item.proof), expected)

    def test_a_wrong_position_adds_no_word(self):
        lines = [(50.0, "you want me to stay here".split()), (66.0, "you want me to go now".split())]
        sung = list(heard("you want me to stay here", at=10))
        cases = {"right position": (40.0, "you want me to stay here"), "16 s off": (56.0, "you want me to"),
                 "no such line": (200.0, "")}
        for name, (offset, expected) in cases.items():
            with self.subTest(name):
                words = v.confirmed(sung, lines, offset, 3)
                self.assertEqual(" ".join(w.text for w in words), expected)

    def test_the_operator_changes_the_pauses_and_bans_words(self):
        curator = v.Curator(log_file=None)
        for press, faster in ((curator.more_words, True), (curator.fewer_words, False)):
            before = curator.memory.pace
            press()
            self.assertEqual(curator.memory.pace < before, faster)
        curator.consider(SURE)
        curator.hide_that()
        self.assertIsNone(curator.consider(replace(SURE, words=heard("fall in your arms", at=300))))

    def test_a_bad_rules_file_keeps_the_last_rules(self):
        for name, spoil in {"broken": lambda p: p.write_text("{"), "gone": Path.unlink}.items():
            with self.subTest(name), tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "words.json"
                path.write_text(json.dumps(RULES))
                curator = v.Curator(rules=path, log_file=None)
                spoil(path)
                self.assertEqual(curator.consider(SURE).text, "fall")


def said(engine_words, window_end=8.0):
    """{engine: [one window]} from {engine: [(time, word, confidence)]}."""
    return {e: [(window_end, [(t - 0.1, t + 0.1, w, c) for t, w, c in words])] for e, words in engine_words.items()}


class Gate(unittest.TestCase):
    def test_a_word_needs_enough_engines_at_the_same_place(self):
        sure = [(5.0, "Fire,", 0.99)]
        three = {"apple": sure, "parakeet": sure, "ctc": sure, "turbo": []}
        two_words = [(5.0, "fire", 0.99), (5.6, "burn", 0.99)]
        cases = {
            "three of four": ("default", said(three), ["fire"]),
            "two are not enough": ("default", said({**three, "ctc": []}), []),
            "one engine is unsure": ("default", said({**three, "parakeet": [(5.0, "fire", 0.5)]}), []),
            "another place": ("default", said({**three, "ctc": [(7.0, "fire", 0.99)]}), []),
            "one engine twice": ("default", said({**three, "ctc": [], "turbo": [], "apple": sure * 2}), []),
            "proven too late": ("default", said(three, window_end=14.0), []),
            "fast wants two words in a row": ("fast", said({**three, "turbo": []}, window_end=6.0), []),
            "two words in a row": ("fast", said(dict.fromkeys(("apple", "parakeet", "ctc"), two_words), 6.0),
                                   ["fire", "burn"]),
            "light trusts a sure Apple engine": ("light", said({"apple": sure}), ["fire"]),
            "light and an unsure one": ("light", said({"apple": [(5.0, "fire", 0.8)]}), []),
        }
        for name, (variant, windows, expected) in cases.items():
            with self.subTest(name):
                chosen = v.VARIANTS[variant]
                windows = {e: windows.get(e, []) for e in chosen.bars}
                self.assertEqual([w for _, w, _ in v.proven(windows, chosen)], expected)

    def test_a_word_is_given_once_and_without_apple_the_other_engines_prove_it(self):
        def engine(audio):                  # the audio holds its own stream seconds / 1000
            start = float(audio[0]) * 1000
            return [(5.0 - start, 5.4 - start, "Fire", 0.99)] if start <= 5.0 and len(audio) > 0 else []

        def load(name, apple=True):
            if name == "apple" and not apple:
                raise OSError("no Swift compiler")
            return engine

        stream = v.np.arange(16 * v.engines.RATE, dtype=v.np.float32) / v.engines.RATE / 1000
        for apple, chosen in ((True, v.VARIANTS["default"]), (False, v.OPEN)):
            with self.subTest(apple=apple), mock.patch("builtins.print"):
                recognizer = v.Recognizer(load=lambda name: load(name, apple), meter=lambda audio, rate: -6.0)
                texts = [w.text for end, window in v.cuts(stream, v.engines.RATE, recognizer.variant.hop)
                         for phrase in recognizer(end, window, v.engines.RATE) for w in phrase.words]
                self.assertEqual((recognizer.variant, texts), (chosen, ["Fire"] if apple else []))


class Library(unittest.TestCase):
    def test_stored_words_belong_to_the_song_not_to_the_file_name(self):
        def words_of(path, lyrics):
            word = {"proof": "lyrics", "level_db": 0, "words": [[1.0, 2.0, path.parent.name]]}
            return {"lines": [word]}

        with tempfile.TemporaryDirectory() as folder, mock.patch.object(v, "Preparer", lambda: words_of):
            songs = [(key, Path(folder) / key / "01 Intro.mp3", []) for key in ("aa", "bb")]
            v.prepare(Path(folder), songs)
            self.assertEqual([v.prepared(Path(folder), key)[0].words[0].text for key in ("aa", "bb")],
                             ["aa", "bb"])
            self.assertEqual(v.prepared(Path(folder), "cc"), [])

    def test_without_a_library_and_online_nothing_is_read_or_sent(self):
        with mock.patch.object(v, "_get_json", side_effect=AssertionError("sent")):
            finder = v.Finder()
            finder.hint("Artist", "Title")
            finder.add(list(heard("fall in your arms tonight")))
        self.assertEqual((finder.known, finder.index, finder.online), ({}, None, False))


class Live(unittest.TestCase):
    """The threads and the child process, without models and network."""

    def test_the_network_does_not_hold_up_the_words(self):
        release = threading.Event()
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(v, "_get_json", lambda *a: release.wait(5) and {}):
            finder = v.Finder(Path(folder), online=True, index=Path(folder) / "none")
            finder.background()
            began = time.monotonic()
            finder.hint("Artist", "Title")
            finder.add(list(heard("fall in your arms tonight")))
            self.assertLess(time.monotonic() - began, 1)
            release.set()

    def test_a_lost_block_keeps_the_clock_and_only_the_newest_window_waits(self):
        chunks, jobs, hints = queue.Queue(), queue.Queue(maxsize=1), queue.Queue()
        second = v.np.ones(1000, v.np.float32)
        chunks.put(("hint", "Artist", "Title"))
        for position in (0, 1000, 5000):            # three seconds were lost
            chunks.put(("audio", position, second, 1000))
        waited = []
        with mock.patch.object(v, "_newest", lambda _, job: waited.append(job)):
            chunks.put(None)
            v._windows(chunks, jobs, hints, 2.0)
        ends = [(job[0], float(job[1].sum())) for job in waited[:-1]]
        self.assertEqual((ends, waited[-1], hints.get_nowait()), ([(2.0, 2000), (6.0, 3000)], None, ("Artist", "Title")))
        for job in (1, 2):
            v._newest(jobs, job)
        self.assertEqual(jobs.get_nowait(), 2)

    def test_a_failure_is_said_and_ends_no_more_than_it_must(self):
        class Recognizer:
            song, finder = None, mock.MagicMock()

            def __init__(self, variant="default", finder=None):
                if variant == "missing":
                    raise FileNotFoundError("model missing")

            def __call__(self, end, window, rate):
                if end == 0:
                    raise RuntimeError("an engine broke off")
                return [SURE]

        jobs, events = queue.Queue(), queue.Queue()
        for job in ((0, None, 1), (2, None, 1), None):
            jobs.put(job)
        with mock.patch("builtins.print") as printed:
            v._listen(Recognizer(), jobs, queue.Queue(), events)
        self.assertEqual((events.get_nowait(), events.empty()), (("phrase", SURE), True))
        self.assertIn("a window was lost", printed.call_args[0][0])
        with mock.patch.object(v, "Recognizer", Recognizer), mock.patch.object(v.os, "nice"), \
                mock.patch("builtins.print") as printed:
            v._child(None, events, "missing", False, None)
        self.assertIn("an engine cannot load", printed.call_args[0][0])

    def test_a_dead_transcriber_is_reported_once_and_does_not_block_the_exit(self):
        script = (
            "import numpy as np, vocals as v\n"
            "live = v.Vocals(online=False)\n"
            "live.process.kill(); live.process.join()\n"
            "for _ in range(200):\n"
            "    live.feed(np.zeros(960, np.float32), 48000); live.poll()\n"
            "live.feed(np.zeros((44100, 2), np.float32), 44100)\n"      # another device, stereo
            "assert abs(live.poll().now - 5) < 0.01, 'the stream clock jumped'\n"
            "live.close()\n")
        done = subprocess.run([sys.executable, "-c", script], cwd=HERE, capture_output=True, text=True, timeout=30)
        self.assertEqual((done.returncode, done.stdout.count("the transcriber stopped")), (0, 1))


if __name__ == "__main__":
    unittest.main()
