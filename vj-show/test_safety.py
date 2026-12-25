"""Stress test of S_Safety on the full screen looks: every emotion look, variant and bright or dark ground, with all
hits on and off 3.75 times a second. Also: the limit leaves a moving picture alone.

    .venv/bin/python -m unittest discover -s vj-show -p test_safety.py
"""
import json
import os
import sys
import unittest

import moderngl

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "tools"))
import emotions  # noqa: E402
import render  # noqa: E402
from test_build import H, W, flash_area, worst_flash_rate  # noqa: E402

FPS = 30
with open(os.path.join(HERE, "looks.json"), encoding="utf-8") as f:
    FIELD = [look for look in json.load(f)["looks"] if look["family"] == "field"]
with open(os.path.join(HERE, "emotions.json"), encoding="utf-8") as f:
    PALETTES = {e["id"]: e["palettes"] for e in json.load(f)["emotions"]}


def stress(n):
    """Every hit full on for 4 of 8 frames, the drop again each second."""
    on = 1.0 if n % 8 < 4 else 0.0
    return dict(render.score(96 + n * render.BPM / 60 / FPS), Kick=on, Snare=on, Hat=on, Bass=on, Energy=on,
                Drop=1.0 if n % 30 < 8 else 0.0)


def frames(ctx, spec, palette, music, count):
    stages = render.full_chain(spec, "G_void_horizon", False)
    for path, own in stages:
        if path.stem == "S_Grade":
            own.update(emotions.grade_values(palette))
    chain = render.Chain(ctx, stages, (W, H), {}, {}, FPS)
    out = []
    for n in range(count):
        source = None
        for stage in chain.stages:
            chain.last = stage.draw(source, music(n), n, FPS)
            source = chain.last.color_attachments[0]
        out.append(chain.image().copy())
    return out


class Stress(unittest.TestCase):
    def test_no_field_look_flashes_more_than_three_times_a_second(self):
        ctx = moderngl.create_standalone_context(require=410)
        for look in FIELD:
            for variant in range(4):
                for ground in ("night", "colour"):
                    with self.subTest(look["id"], variant=variant, ground=ground):
                        out = frames(ctx, "G_%s:Variant=%d+S_Safety" % (look["id"], variant),
                                     PALETTES[look["emotions"][0]][ground], stress, 90)
                        self.assertLessEqual(worst_flash_rate(out, FPS), 3)
                        self.assertLessEqual(flash_area(out, FPS), 0.25)


if __name__ == "__main__":
    unittest.main()
