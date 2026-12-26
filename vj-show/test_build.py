"""The built project, and the two show shaders S_Transition and S_Safety rendered headless.

    .venv/bin/python -m unittest discover -s vj-show -p test_build.py
"""
import json
import os
import sys
import unittest
from unittest import mock

import moderngl
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "tools"))
import build  # noqa: E402
import render  # noqa: E402

m = build.m
W, H = 320, 180
with open(os.path.join(HERE, "looks.json"), encoding="utf-8") as f:
    LOOKS = json.load(f)["looks"]
HERE_LOOKS = [look for look in LOOKS if not build.absent(look)]   # borrowed shaders can be missing


class Project(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root, cls.notes = build.build(LOOKS, (1280, 720))

    def test_no_errors_and_one_scene_per_look(self):
        self.assertEqual([msg for level, msg in m.check(self.root) if level == "error"], [])
        self.assertEqual([s.get("name") for s in m.scenes(self.root)], ["Show", "Stage"] + [x["id"] for x in LOOKS])
        self.assertEqual(len({x["id"] for x in LOOKS}), len(LOOKS))
        self.assertEqual(self.notes, build.stand_ins(LOOKS)[1])
        self.assertFalse({s.get("name") for s in m.scenes(self.root)} & set(m.modules_v3()))

    def test_every_design_address_is_linked(self):
        linked = {iv.get("featureString") for iv in self.root.iter("InputValue")}
        names = "alive beat bpm deckA deckB xfade mode tension drop paramA paramB variantA variantB " \
                "mainR mainG mainB accentR accentG accentB dim black words wordMode " \
                "main2R main2G main2B accent2R accent2G accent2B bgR bgG bgB spread shade pastel"
        self.assertEqual({"/vj/" + n for n in names.split()} - linked, set())
        self.assertEqual([(s["port"], s["message"]) for s in m.osc_senders(self.root)],
                         [("8001", "/vj/fps"), ("8001", "/vj/level")])

    def test_inputs_outputs_size(self):
        info = m.summary(self.root)
        self.assertEqual(info["audio_inputs"], ["BlackHole 2ch"])
        self.assertEqual(info["syphon"]["size"], "1280x720")
        self.assertEqual(info["osc_in_ports"], ["8000"])
        sources = {r["name"]: r["source"] for r in m.global_table(self.root)}
        self.assertEqual(sources["MidiMaster"], "midi:MIDI:Control Change:62")
        self.assertEqual(sources["MidiBlack"], "midi:MIDI:Note Velocity:7")

    def test_sound_inputs_read_the_live_source(self):
        live = next(x for x in self.root.iter("Layer") if x.get("name") == "Source 0").get("id")
        nodes = [{v.get("name"): v.get("value") for v in n.iter("InputValue")} for n in self.root.iter("Node")]
        heard = [n for n in nodes if "InputWave" in n or "InputFFT" in n]
        own = [x for x in HERE_LOOKS if '"inputWave"' in build.read_isf(build.steps(x["generator"])[0][1] or os.devnull)]
        self.assertEqual(len(heard), len(own))
        self.assertGreaterEqual(len(own), 12)
        for values in heard:
            self.assertEqual((values["InputWave"], values["InputFFT"], float(values["Overwrite"])), (live, live, 0.0))

    def test_a_borrowed_shader_is_inked_and_mapped(self):
        for look in [x for x in HERE_LOOKS if "map" in x]:
            with self.subTest(look["id"]):
                chain, notes = build.look_steps(look, 7)
                self.assertEqual((notes, chain[1][0]), ([], "F_Ink"))
                links = [v for v in chain[0][2].values() if isinstance(v, tuple)]
                self.assertEqual(len(links), len(look["map"]))

    def test_missing_file_gets_a_placeholder(self):
        chain, notes = build.look_steps({"id": "x", "generator": "shaders/G_none.fs", "mask": "shaders/M_none.fs"})
        self.assertEqual([name for name, _, _ in chain], ["Solid Color"])
        self.assertEqual(len(notes), 2)
        with mock.patch.object(build, "SHADER_ROOT", "/nowhere"):
            root, notes = build.build(LOOKS, (1280, 720))
            gone = [look["id"] for look in LOOKS if build.absent(look)]
        self.assertEqual([s.get("name") for s in m.scenes(root)], ["Show", "Stage"] + [x["id"] for x in LOOKS])
        self.assertEqual((len(notes), "VJ_SHADER_ROOT" in notes[0]), (1, True))
        self.assertTrue(gone and all(name in notes[0] for name in gone))
        self.assertEqual([msg for level, msg in m.check(root) if level == "error"], [])


# --- shaders -----------------------------------------------------------------

class Shader:
    """One show shader run headless on frames given as HxWx3 uint8 arrays."""

    def __init__(self, ctx, name, fps=60, images=None, **values):
        quad = ctx.buffer(np.array([-1, -1, 3, -1, -1, 3], "f4").tobytes())
        images = {k: Image.fromarray(rgba(v)) for k, v in (images or {}).items()}
        path = render.SHADERS / (name + ".fs")
        self.stage = render.Stage(ctx, quad, path, (W, H), values, images)
        self.source = render.texture(ctx, (W, H))
        self.fps, self.frame = fps, 0

    def __call__(self, image):
        self.source.write(rgba(image).tobytes())
        out = self.stage.draw(self.source, {"Beat": 0.0}, self.frame, self.fps)
        self.frame += 1
        return np.frombuffer(out.read(components=3, alignment=1), np.uint8).reshape(H, W, 3)


def rgba(image):
    """An HxWx3 frame gets full alpha; HxWx4 stays."""
    return image if image.shape[2] == 4 else np.dstack([image, np.full((H, W), 255, np.uint8)])


def flat(r, g=None, b=None):
    return np.full((H, W, 3), (r, r if g is None else g, r if b is None else b), np.uint8)


def luminance(image):
    return (image / 255.0) ** 2.2 @ np.array([0.2126, 0.7152, 0.0722])


def regions(light):
    """Mean luminance of the whole frame, and of every block of 2x2 tiles (one tile apart) and larger ones.
    Smaller areas are not large flashes."""
    out = [light.mean()]
    for bh, bw in ((40, 40), (90, 80)):
        for y in range(0, H - bh + 1, bh // 2):
            for x in range(0, W - bw + 1, bw // 2):
                out.append(light[y:y + bh, x:x + bw].mean())
    return out


def worst_flash_rate(frames, fps):
    """Most rises of 0.1 or more, each after a fall of 0.1 or more, within any one second in any region."""
    series = np.array([regions(luminance(f)) for f in frames]).T
    worst = 0
    for region in series:
        low, high, up, rises = region[0], region[0], False, []
        for i, v in enumerate(region):
            if up:
                high = max(high, v)
                if v <= high - 0.1:
                    up, low = False, v
            else:
                low = min(low, v)
                if v >= low + 0.1:
                    up, high = True, v
                    rises.append(i)
        worst = max([worst] + [sum(1 for j in rises if i <= j < i + fps) for i in rises])
    return worst


def flash_area(frames, fps):
    """Largest share of the picture that rises and falls by 0.1 or more over three times within any one second,
    in blocks of 4x4 pixels: ITU-R BT.1702 allows 25 %."""
    series = np.array([luminance(f).reshape(H // 4, 4, W // 4, 4).mean(axis=(1, 3)) for f in frames])
    low, high = series[0].copy(), series[0].copy()
    up = np.zeros(series[0].shape, bool)
    rises = np.zeros(series.shape, int)
    for i, v in enumerate(series):
        low, high = np.minimum(low, v), np.maximum(high, v)
        rise, fall = ~up & (v >= low + 0.1), up & (v <= high - 0.1)
        high, low = np.where(rise, v, high), np.where(fall, v, low)
        up = (up | rise) & ~fall
        rises[i] = rise
    count = np.cumsum(rises, axis=0)
    before = np.concatenate([np.zeros_like(count[:fps]), count[:-fps]])
    return float((count - before > 3).mean(axis=(1, 2)).max())


def blink(t, hz):
    return int(t * hz * 2) % 2 == 1


def area(t, hz, mask, colour=(255, 255, 255), phase=False):
    out = flat(0)
    if blink(t, hz) != phase:
        out[mask] = colour
    return out


def strobes():
    yy, xx = np.mgrid[0:H, 0:W]
    full, left, quarter = xx >= 0, xx < W // 2, (xx < W // 2) & (yy < H // 2)
    rng = np.random.default_rng(1)
    noise = [np.kron(rng.integers(0, 2, (9, 16)) * 255, np.ones((20, 20))).astype(np.uint8) for _ in range(64)]
    out = {"full %g Hz" % hz: lambda t, hz=hz: area(t, hz, full) for hz in (4, 5, 10, 15, 30)}
    out["quarter 10 Hz"] = lambda t: area(t, 10, quarter)
    out["halves in turn 6 Hz"] = lambda t: area(t, 6, left) | area(t, 6, ~left, phase=True)
    out["off the tile grid 7 Hz"] = lambda t: area(t, 7, (xx >= 93) & (xx < 141) & (yy >= 31) & (yy < 79))
    out["red 8 Hz"] = lambda t: area(t, 8, full, (255, 0, 0))
    out["dim to mid 9 Hz"] = lambda t: flat(170 if blink(t, 9) else 60)
    out["random tiles 15 Hz"] = lambda t: np.dstack([noise[int(t * 15) % 64]] * 3)
    # every block keeps its mean light, so only the area of the flash shows these
    for size in (20, 8):
        squares = (xx // size + yy // size) % 2 == 0
        out["%d px squares swap 10 Hz" % size] = lambda t, m=squares: area(t, 10, m) | area(t, 10, ~m, phase=True)
    # a bright ground that dims as a whole while one half of it flashes
    out["bright ground, half and whole in turn"] = lambda t: flat(
        230 if blink(t, 2.5) else 120) if blink(t, 0.5) else area(t, 6, left, (255, 200, 220)) | flat(90)
    return out


def moving(t):
    """A ball, a bar sweep and a slow fade: normal motion, under the limit."""
    yy, xx = np.mgrid[0:H, 0:W]
    out = flat(int(20 + 20 * np.sin(t)))
    out[(xx - (t * 90) % W) ** 2 + (yy - 90) ** 2 < 30 ** 2] = (255, 200, 40)
    out[:, int(t * 130) % W:int(t * 130) % W + 6] = (60, 120, 255)
    return out


class Safety(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ctx = moderngl.create_standalone_context(require=410)

    def run_shader(self, source, seconds, fps=60, **values):
        shader = Shader(self.ctx, "S_Safety", fps, **values)
        return [shader(source(i / fps)) for i in range(int(seconds * fps))]

    def test_no_strobe_gets_more_than_three_flashes_a_second(self):
        """In every region, and on no more than a quarter of the picture."""
        for name, source in strobes().items():
            for fps in (60, 30):
                with self.subTest(name, fps=fps):
                    frames = [source(i / fps) for i in range(4 * fps)]
                    shader = Shader(self.ctx, "S_Safety", fps)
                    out = [shader(f) for f in frames]
                    if "30 Hz" not in name or fps == 60:
                        self.assertTrue(worst_flash_rate(frames, fps) > 3 or flash_area(frames, fps) > 0.25)
                    self.assertLessEqual(worst_flash_rate(out, fps), 3)
                    self.assertLessEqual(flash_area(out, fps), 0.25)

    def test_under_the_limit_the_picture_is_untouched(self):
        for name, source in {"motion": moving, "2 Hz": lambda t: flat(255 if blink(t, 2) else 0)}.items():
            with self.subTest(name):
                out = self.run_shader(source, 4)
                worst = max(int(np.abs(o.astype(int) - source(i / 60)).max()) for i, o in enumerate(out))
                self.assertLessEqual(worst, 1)

    def test_full_picture_returns_after_a_strobe(self):
        out = self.run_shader(lambda t: flat(255 if t > 3 or blink(t, 10) else 0), 7)
        self.assertLess(out[int(3.1 * 60)].mean(), 200)
        self.assertGreater(out[-1].mean(), 254)

    def test_level_dims_at_once_and_blackout_toggling_is_limited(self):
        self.assertEqual(self.run_shader(lambda t: flat(200), 0.1, Level=0.0)[-1].max(), 0)
        half = self.run_shader(lambda t: flat(200), 0.1, Level=0.5)[-1]
        self.assertAlmostEqual(float(half.mean()), 100, delta=1)
        shader = Shader(self.ctx, "S_Safety")
        out = []
        for i in range(240):
            shader.stage.values["Level"] = float(blink(i / 60, 10))
            out.append(shader(flat(255)))
        self.assertLessEqual(worst_flash_rate(out, 60), 3)


class Transition(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ctx = moderngl.create_standalone_context(require=410)
        yy, xx = np.mgrid[0:H, 0:W]
        cls.a = np.dstack([xx % 256, yy, np.full((H, W), 40)]).astype(np.uint8)
        cls.b = np.dstack([np.full((H, W), 90), xx % 200, 255 - yy]).astype(np.uint8)

    def test_ends_are_exact_and_the_middle_is_a_blend(self):
        for mode in range(4):
            with self.subTest(mode=mode):
                shader = Shader(self.ctx, "S_Transition", images={"nextImage": self.b}, Mode=float(mode))
                out = {}
                for p in (0.0, 0.5, 1.0):
                    shader.stage.values["Progress"] = p
                    out[p] = shader(self.a).astype(int)
                self.assertLessEqual(np.abs(out[0.0] - self.a).max(), 1)
                self.assertLessEqual(np.abs(out[1.0] - self.b).max(), 1)
                self.assertGreater(out[0.5].mean(), 40)

    def test_cut_alpha_is_no_light(self):
        """Masks of Magic change only alpha."""
        half = np.dstack([self.b, np.where(np.arange(W) < W // 2, 0, 255) * np.ones((H, 1))]).astype(np.uint8)
        shader = Shader(self.ctx, "S_Transition", images={"nextImage": half}, Progress=1.0)
        out = shader(self.a)
        self.assertEqual(out[:, :W // 2].max(), 0)
        self.assertLessEqual(np.abs(out[:, W // 2:].astype(int) - self.b[:, W // 2:]).max(), 1)


if __name__ == "__main__":
    unittest.main()
