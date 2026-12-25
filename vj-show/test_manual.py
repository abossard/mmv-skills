"""MANUAL.md matches the data of the show.

    .venv/bin/python -m unittest discover -s vj-show -p test_manual.py
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import manual  # noqa: E402


class Manual(unittest.TestCase):
    def test_manual_is_up_to_date(self):
        self.assertTrue(manual.MANUAL.read_text(encoding="utf-8") == manual.manual(),
                        "MANUAL.md is old: run .venv/bin/python vj-show/manual.py")


if __name__ == "__main__":
    unittest.main()
