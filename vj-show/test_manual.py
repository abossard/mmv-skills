"""MANUAL.md and the page docs/vj-show/index.html match the data of the show.

    .venv/bin/python -m unittest discover -s vj-show -p test_manual.py
"""
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import manual  # noqa: E402


class Manual(unittest.TestCase):
    def test_manual_is_up_to_date(self):
        for path, build in ((manual.MANUAL, manual.manual), (manual.PAGE, manual.page)):
            with self.subTest(path.name):
                text = build()
                self.assertTrue(path.read_text(encoding="utf-8") == text,
                                "%s is old: run .venv/bin/python vj-show/manual.py" % path.name)
                for link in re.findall(r'(?:src="|\]\()([^"#)]+)', text):
                    self.assertTrue((path.parent / link).exists(), "%s: no file %s" % (path.name, link))


if __name__ == "__main__":
    unittest.main()
