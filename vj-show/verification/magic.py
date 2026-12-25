"""Magic as the object under test: open a project, watch it, and broken projects for the negative controls."""
import json
import subprocess
import time
from pathlib import Path

import numpy as np
from PIL import Image

import build
import director
import magicproj as m
import mmv_verify

from . import HERE
from .devices import Driver, Receiver, Syphon, watch
from .measures import H, W, audio_features, hold, picture_features, reaction

SHOW = HERE / "out" / "Show.magic"
SIZE = (1920, 1080)


def isf(body, inputs=()):
    return "/*%s*/\nvoid main() {\n%s\n}\n" % (json.dumps({"ISFVSN": "2.0", "INPUTS": list(inputs)}), body)


SHADER = {
    "G_broken": isf("    gl_FragColor = vec4(not_declared, 0.0, 0.0, 1.0)"),
    "G_heavy": isf("""    vec2 p = isf_FragNormCoord;
    float a = 0.0;
    for (int i = 0; i < 3000; i++) { a += sin(p.x * float(i) + TIME) * cos(p.y + a); }
    gl_FragColor = vec4(vec3(0.5 + 0.5 * sin(a)), 1.0);"""),
    "G_strobe": isf("    gl_FragColor = vec4(vec3(step(0.5, fract(TIME * 10.0))), 1.0);"),
    "G_hit": isf("    gl_FragColor = vec4(vec3(Kick), 1.0);", [{"NAME": "Kick", "TYPE": "float"}]),
    "G_black": isf("    gl_FragColor = vec4(0.0, 0.0, 0.0, 1.0);"),
}
NO_SAFETY = isf("    gl_FragColor = vec4(IMG_NORM_PIXEL(inputImage, isf_FragNormCoord).rgb * Level, 1.0);",
                [{"NAME": "inputImage", "TYPE": "image"}, {"NAME": "Level", "TYPE": "float", "DEFAULT": 1}])


def shader(folder, name):
    path = folder / f"{name}.fs"
    path.write_text(SHADER[name])
    return str(path)


def test_look(folder, name):
    return {"id": name.lower().replace("g_", "test_"), "family": "test", "generator": shader(folder, name)}


def looks():
    return json.loads(director.LOOKS.read_text())["looks"]


def test_project(folder, name, looks, **overrides):
    """A project of the real show chain with other looks or build settings -> path."""
    saved = {k: getattr(build, k) for k in overrides}
    try:
        for k, v in overrides.items():
            setattr(build, k, v)
        root, _ = build.build(looks, SIZE)
    finally:
        for k, v in saved.items():
            setattr(build, k, v)
    path = folder / f"{name}.magic"
    m.write(str(path), root)
    return path


def dialogs():
    return [w for w in m.magic_windows() or []
            if " - Editor" not in w and any(k in w.lower() for k in mmv_verify.ERROR_WORDS)]


def dismiss():
    mmv_verify.dismiss_dialogs(dialogs())


def crashes(since):
    """Crash reports of Magic written after `since`."""
    reports = Path.home() / "Library" / "Logs" / "DiagnosticReports"
    return sorted(p.name for p in reports.glob("Magic*.ips") if p.stat().st_mtime >= since)


def patient(query):
    """On a loaded machine System Events takes longer than magicproj waits: ask again."""
    def ask(*args):
        for _ in range(12):
            try:
                return query(*args)
            except RuntimeError as e:
                if "timed out" not in str(e):
                    raise
        return query(*args)
    return ask


m.magic_windows = patient(m.magic_windows)


def magic_pid():
    return subprocess.run(["pgrep", "-x", "Magic"], capture_output=True, text=True).stdout.strip()


class Rig:
    """Magic, its Syphon output, its OSC output, the fake director and BlackHole."""

    def __init__(self, folder, audio):
        self.folder, self.audio, self.driver, self.rx, self.syphon = folder, audio, Driver(), None, None
        self.opens, self.pid = 0, None

    def open(self, path=SHOW, restart=True):
        """restart=False is the open without the audio restart: Magic then hears nothing."""
        if self.rx:
            self.rx.close()
        self.rx = self.syphon = None
        if dialogs():
            dismiss()
        for attempt in (1, 2):                      # one more try when Magic crashed during the open
            since, self.opens = time.time(), self.opens + 1
            try:
                if restart:
                    build.open_show(str(path))      # needs port 8001 to check the level
                else:
                    ok, windows = m.load(str(path), timeout=120)
                    time.sleep(3)
                    if not ok:
                        raise RuntimeError("Magic did not open %s: %s" % (path, windows))
                break
            except Exception:
                time.sleep(10)                      # a crash report is written with some delay
                if attempt == 2 or not crashes(since):
                    raise
        self.rx, self.syphon, self.pid = Receiver(director.OSC_IN[1]), Syphon(), magic_pid()
        self.driver.reset()

    def restore(self):
        """Open the show again after a gate -> the error text when that fails, so that the gate keeps its numbers."""
        try:
            self.open()
            return None
        except Exception as e:          # noqa: BLE001
            return "the show did not open again: %s" % e

    def watch(self, seconds, each=None, keep=False):
        def tick(t):
            if each:
                each(t)
            self.driver.tick()
        return watch(self.syphon, seconds, tick, keep)

    def show(self, settle=1.0, **values):
        self.driver.values.update(values)
        self.watch(settle)

    def sound(self, take, hz=30):
        grid = np.arange(take.t0, take.t1, 1 / hz)
        x, start = self.audio.between(take.t0 - 0.5, take.t1 + 0.5)
        return grid, audio_features(x, self.audio.rate, start, grid)

    def reaction(self, take, hz=30):
        grid, sound = self.sound(take, hz)
        picture = {k: hold(take.t, v, grid) for k, v in picture_features(take.small).items()}
        return reaction(picture, sound, hz)


def sheet(path, frames, columns=8):
    """Small frames -> one PNG."""
    tiles = [Image.fromarray((f * 255).astype(np.uint8)).resize((W * 2, H * 2)) for f in frames]
    out = Image.new("RGB", (columns * (W * 2 + 2), (len(tiles) + columns - 1) // columns * (H * 2 + 2)), (90, 0, 90))
    for i, tile in enumerate(tiles):
        out.paste(tile, (i % columns * (W * 2 + 2), i // columns * (H * 2 + 2)))
    out.save(path)
