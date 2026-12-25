import json
import math
import os
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import render  # noqa: E402


def shader(folder, name, body, inputs=(), passes=None):
    header = dict(ISFVSN="2.0", INPUTS=list(inputs), **({"PASSES": passes} if passes else {}))
    path = Path(folder) / name
    path.write_text("/*%s*/\n%s\n" % (json.dumps(header), body))
    return path


def floats(names):
    return [{"NAME": n, "TYPE": "float"} for n in names]


IMAGE = {"NAME": "inputImage", "TYPE": "image"}


class Pure(unittest.TestCase):
    def test_score(self):
        cases = [(8.0, "intro", {"Kick": 0.0, "Tension": 0.0, "Drop": 0.0}),
                 (48.0, "build", {"Tension": 0.5, "Kick": 0.8}),
                 (62.0, "build", {"Kick": 0.0}),
                 (64.0, "drop", {"Kick": 1.0, "Drop": 1.0, "Tension": 0.0}),
                 (144.0, "breakdown", {"Kick": 0.0, "Snare": 0.0, "Drop": 0.0})]
        for beat, part, expected in cases:
            with self.subTest(beat=beat):
                got = render.score(beat)
                self.assertEqual(got, render.score(beat))
                self.assertEqual(render.part(beat), part)
                for name, value in expected.items():
                    self.assertAlmostEqual(got[name], value, msg=name)
                self.assertEqual(set(got) | {"ParamA", "ParamB", "Variant"}, set(render.CONTRACT))
                self.assertTrue(all(0 <= v <= 1 for n, v in got.items() if n != "Beat"), got)

    def test_heard(self):
        ramp = np.linspace(-1, 1, 1000, dtype=np.float32)
        for beat, clip in ((64.0, None), (8.1, None), (64.0, ramp), (0.0, ramp)):
            with self.subTest(beat=beat, clip=clip is not None):
                got = render.heard(beat, clip)
                self.assertEqual(got.shape, (render.SPECTRUM,))
                np.testing.assert_array_equal(got, render.heard(beat, clip))
                self.assertTrue(np.abs(got).max() <= 1 and got.std() > 0.01)
        tone = np.sin(np.arange(render.SPECTRUM) * math.tau * 64 / render.SPECTRUM)
        images = render.sound_images(tone.astype(np.float32))
        self.assertEqual(images["audio"].shape, (1, render.WAVE, 4))
        self.assertEqual(images["audioFFT"].shape, (1, render.SPECTRUM // 2, 4))
        self.assertEqual((images["audio"][0, :, 0].min(), images["audio"][0, :, 0].max()), (0, 255))
        self.assertEqual(int(images["audioFFT"][0, :, 0].argmax()), 64)
        self.assertGreater(int(images["audioFFT"][0, 64, 0]), 250)

    def test_frame_beats(self):
        step = render.BPM / 60 / 30
        stateless = render.frame_beats([8.0, 4.0], 30, 2, False)
        self.assertEqual([w for _, w in stateless], [None, None, 0, None, None, 1])
        self.assertAlmostEqual(stateless[0][0], 8.0 - 2 * step)
        stateful = render.frame_beats([8.0, 4.0], 30, 2, True)
        self.assertEqual([b for b, w in stateful if w is not None], [4.0, 8.0])
        self.assertEqual(len(stateful), round(8.0 / step) + 1)

    def test_values_and_sizes(self):
        self.assertEqual(render.parse_values("ParamA=0.8,Energy=1,tint=1,0,0,1"),
                         {"ParamA": 0.8, "Energy": 1.0, "tint": (1.0, 0.0, 0.0, 1.0)})
        for expr, expected in (("$WIDTH/4", 320), ("max($HEIGHT*$scale, 1.0)", 360), ("64", 64)):
            with self.subTest(expr):
                self.assertEqual(render.buffer_size(expr, (1280, 720), {"scale": 0.5}), expected)
        with self.assertRaises(ValueError):
            render.buffer_size("().__class__", (8, 8), {})

    def test_lint(self):
        body = "void main(){ gl_FragColor = vec4(1.0); }"
        swapped = [render.CONTRACT[1], render.CONTRACT[0]] + render.CONTRACT[2:]
        cases = [("G_ok.fs", body, floats(render.CONTRACT), None),
                 ("G_missing.fs", body, floats(render.CONTRACT[:-1]), "contract"),
                 ("G_order.fs", body, floats(swapped), "contract"),
                 ("M_noimage.fs", body, floats(render.CONTRACT), "inputImage"),
                 ("F_ok.fs", body, [IMAGE] + floats(render.CONTRACT), None),
                 ("G_new.fs", "void main(){ gl_FragColor = vec4(round(1.4)); }", floats(render.CONTRACT), "round"),
                 ("S_show.fs", body, floats(["progress"]), None),
                 ("G_sound.fs", body, floats(render.CONTRACT) + [{"NAME": "inputWave", "TYPE": "audio"},
                                                                 {"NAME": "inputFFT", "TYPE": "audioFFT"}], None),
                 ("G_named.fs", body, floats(render.CONTRACT) + [{"NAME": "wave", "TYPE": "audio"}], "sound input")]
        with tempfile.TemporaryDirectory() as folder:
            for name, code, inputs, error in cases:
                with self.subTest(name):
                    errors, _ = render.lint(shader(folder, name, code, inputs), own=True)
                    if error:
                        self.assertIn(error, " ".join(m for _, m in errors))
                    else:
                        self.assertEqual(errors, [])


class Gpu(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ctx = render.moderngl.create_standalone_context(require=410)

    def run_chain(self, stages, beats, size=(64, 36), variant=0):
        return render.measure(self.ctx, stages, size, {}, {}, 30, beats, variant, 0, 1)

    def test_isf_features(self):
        source = """void main(){ gl_FragColor = vec4(0.2, 0.4, 0.6, 1.0); }"""
        probe = """void main(){
            if (PASSINDEX == 0) {
                gl_FragColor = IMG_NORM_PIXEL(count, isf_FragNormCoord) + vec4(1.0, 0.0, 0.0, 0.0);
            } else {
                float same = IMG_THIS_PIXEL(inputImage).r + IMG_PIXEL(inputImage, gl_FragCoord.xy).g
                    + IMG_THIS_NORM_PIXEL(inputImage).b;
                float typed = (mode == 3 && on) ? tint.g + at.x : 0.0;
                float frames = IMG_NORM_PIXEL(count, isf_FragNormCoord).r;
                gl_FragColor = vec4(same / 2.0, typed, frames / 100.0, RENDERSIZE.x / 128.0);
            } }"""
        inputs = [IMAGE, {"NAME": "mode", "TYPE": "long", "VALUES": [1, 3], "DEFAULT": 3},
                  {"NAME": "on", "TYPE": "bool", "DEFAULT": True},
                  {"NAME": "tint", "TYPE": "color", "DEFAULT": [0, 0.5, 0, 1]},
                  {"NAME": "at", "TYPE": "point2D", "DEFAULT": [0.25, 0]}]
        passes = [{"TARGET": "count", "PERSISTENT": True, "FLOAT": True, "WIDTH": "$WIDTH/2"}, {}]
        with tempfile.TemporaryDirectory() as folder:
            stages = [(shader(folder, "a.fs", source), {}), (shader(folder, "b.fs", probe, inputs, passes), {})]
            image, ms, _, _ = self.run_chain(stages, [1.0])[0]
        steps = len(render.frame_beats([1.0], 30, 0, True))
        for channel, expected in enumerate((0.6, 0.75, steps / 100)):
            self.assertAlmostEqual(image[10, 10, channel] / 255, expected, delta=0.006)
        self.assertGreaterEqual(ms, 0)

    def test_sound_inputs(self):
        probe = """void main(){
            vec2 at = vec2(isf_FragNormCoord.x, 0.5);
            gl_FragColor = vec4(IMG_NORM_PIXEL(inputWave, at).r, IMG_NORM_PIXEL(inputFFT, at).r, 0.0, 1.0); }"""
        inputs = [{"NAME": "inputWave", "TYPE": "audio"}, {"NAME": "inputFFT", "TYPE": "audioFFT"}]
        steady = np.full(64, 0.5, dtype=np.float32)
        # clip -> the red channel (waveform) across the picture
        cases = [("synthetic", None, lambda red: red.std() > 5), ("black", False, lambda red: red.max() == 0),
                 ("a clip", steady, lambda red: red.min() == red.max() == 191)]
        with tempfile.TemporaryDirectory() as folder:
            stages = [(shader(folder, "a.fs", probe, inputs), {})]
            for name, clip, expected in cases:
                with self.subTest(name):
                    image = render.measure(self.ctx, stages, (64, 36), {}, {}, 30, [64.0], 0, 0, 1, clip)[0][0]
                    self.assertTrue(expected(image[18, :, 0].astype(int)), image[18, :, 0])

    def test_show_shaders(self):
        stages = render.full_chain("F_Ink", "G_void_horizon", False)
        self.assertEqual([p.stem for p, _ in stages], ["G_void_horizon", "F_Ink", "S_Grade"])
        for path, _ in stages:
            with self.subTest(path.name):
                self.assertEqual(render.lint(path), ([], []))
        with tempfile.TemporaryDirectory() as folder:
            black = shader(folder, "black.fs", "void main(){ gl_FragColor = vec4(0.0, 0.0, 0.0, 1.0); }")
            for variant in range(4):
                with self.subTest(variant=variant):
                    image = self.run_chain([(black, {})] + stages[1:], [64.0], variant=variant)[0][0]
                    self.assertEqual(int(image.max()), 0)
                    lit = self.run_chain(render.full_chain("G_void_horizon", "", False), [8.0, 64.0],
                                         (320, 180), variant)
                    self.assertTrue(all(0 < f[2] < 0.4 for f in lit), [f[2] for f in lit])


if __name__ == "__main__":
    unittest.main()
