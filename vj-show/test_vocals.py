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

    def test_a_wrong_position_adds_no_word(self):
        lines = [(50.0, "you want me to stay here".split()), (66.0, "you want me to go now".split())]
        sung = list(heard("you want me to stay here", at=10))
        cases = {"right position": (40.0, "you want me to stay here"), "16 s off": (56.0, "you want me to"),
                 "no such line": (200.0, "")}
        for name, (offset, expected) in cases.items():
            with self.subTest(name):
                words = v.confirmed(sung, lines, offset, 3)
                self.assertEqual(" ".join(w.text for w in words), expected)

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

    def test_a_bad_rules_file_keeps_the_last_rules(self):
        for name, spoil in {"broken": lambda p: p.write_text("{"), "gone": Path.unlink}.items():
            with self.subTest(name), tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "words.json"
                path.write_text(json.dumps(RULES))
                curator = v.Curator(rules=path, log_file=None)
                spoil(path)
                self.assertEqual(curator.consider(SURE).text, "fall in your arms")


class Library(unittest.TestCase):
    def test_stored_words_belong_to_the_song_not_to_the_file_name(self):
        def words_of(path, stem, lyrics):
            word = {"proof": "lyrics", "level_db": 0, "words": [[1.0, 2.0, path.parent.name]]}
            return {"lines": [word]}

        with tempfile.TemporaryDirectory() as folder, mock.patch.object(v, "Preparer", lambda: words_of):
            songs = [(key, Path(folder) / key / "01 Intro.mp3", None, []) for key in ("aa", "bb")]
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

    def test_a_failure_is_said_and_ends_no_more_than_it_must(self):
        class Pipeline:
            others, song = [], None

            def __init__(self, names, *args):
                if names == ["missing"]:
                    raise FileNotFoundError("model missing")

            def __call__(self, start, *args):
                if start == 0:
                    raise RuntimeError("the reply broke off")
                return SURE

        for name, said, events_left in ((v.ACTIVE, "a phrase was lost", [("phrase", SURE)]),
                                        ("missing", "a model cannot load", [])):
            phrases, events = queue.Queue(), queue.Queue()
            for start in (0, 5):
                phrases.put((start, None, 1.0, v.RATE))
            with self.subTest(name), mock.patch.object(v, "Pipeline", Pipeline), \
                    mock.patch.object(v, "Finder", mock.MagicMock()), mock.patch("builtins.print") as printed:
                args = (phrases, queue.Queue(), events, [name], v.VERIFY, "en", False, None)
                thread = threading.Thread(target=v._transcribe, args=args, daemon=True)
                thread.start()
                self.assertEqual([events.get(timeout=5) for _ in events_left], events_left)
                thread.join(0.5)
                self.assertIn(said, printed.call_args[0][0])
                self.assertEqual(thread.is_alive(), bool(events_left))

    def test_a_dead_transcriber_is_reported_once_and_does_not_block_the_exit(self):
        script = (
            "import numpy as np, vocals as v\n"
            "live = v.Vocals(online=False)\n"
            "live.process.kill(); live.process.join()\n"
            "for _ in range(200):\n"
            "    live.feed(np.zeros(960, np.float32), 48000); live.poll()\n"
            "live.close()\n")
        done = subprocess.run([sys.executable, "-c", script], cwd=HERE, capture_output=True, text=True, timeout=30)
        self.assertEqual((done.returncode, done.stdout.count("the transcriber stopped")), (0, 1))


if __name__ == "__main__":
    unittest.main()
