#!/usr/bin/env python3
"""Headless ISF renderer for the show shaders: see them, measure them, lint them. No Magic, no audio.

    .venv/bin/python vj-show/tools/render.py sheet CHAIN... [-o sheet.png] [--size 480x270] [--variants 0,1,2,3]
    .venv/bin/python vj-show/tools/render.py time  CHAIN... [--size 1920x1080] [--variants 0,1,2,3]
    .venv/bin/python vj-show/tools/render.py video CHAIN    -o clip.mp4 [--size 960x540] [--variants 0]
    .venv/bin/python vj-show/tools/render.py lint  FILE.fs...

CHAIN is one argument: stages joined by '+', in show order (generator+modifier+mask). A stage is a path or a name
in vj-show/shaders, with optional values: 'G_void_horizon:ParamA=0.8,ParamB=0.3+F_Ink'.
A shader with an audio or audioFFT input hears a synthetic signal that follows score(), or the file of --audio
(read at the time of the beat, in a loop). --audio none gives black, as an input without a source.
S_Grade is added at the end (before S_Safety) unless --raw. A chain that starts with a modifier or mask gets --source in front.
--set NAME=VALUE (repeatable; color as r,g,b,a) sets an input on every stage, e.g. --set mainG=0.8.
--variants sweeps Variant on every stage but the S_ ones; 'S_Grade:Variant=2' in the chain sets the grade's.
--beats picks the sheet and time frames, --from/--to the video range.

The shader inputs of LIVE.md come from score(): a fixed fake song at 124 BPM, intro 0-32 beats, build 32-64,
drop 64-128, breakdown 128-160. Chains with persistent buffers are stepped frame by frame from beat 0.

sheet  one row per chain and variant, one column per beat. Prints lit share (brightest channel > 0.1) and black
       share (< 0.03) of every frame.
time   GPU time per frame of the whole chain (GL timer query, median), with lit and black share.
lint   mmv-shaders-isf-glsl/scripts/isf_lint.py, plus: files in vj-show/shaders are linted --strict, and G_, M_,
       F_ there declare exactly the LIVE.md float inputs in order (M_, F_ also inputImage).

Renderer: GL 4.1 core with GLSL 1.20 names mapped on top, so it accepts more than Magic does; lint narrows that.
A .vs file next to the .fs is used. --image NAME=FILE.png feeds a further image input.
Times come from this GPU context, not from Magic; other GPU load (Magic running) raises them.
"""
import argparse
import math
import re
import statistics
import struct
import subprocess
import sys
from pathlib import Path

import moderngl
import numpy as np
from PIL import Image, ImageDraw

SHOW = Path(__file__).resolve().parent.parent
SHADERS = SHOW / "shaders"
sys.path.insert(0, str(SHOW.parent / "mmv-shaders-isf-glsl" / "scripts"))
sys.path.insert(0, str(SHOW.parent / "mmv-core" / "scripts"))
import isf_lint  # noqa: E402
import magicproj  # noqa: E402

CONTRACT = ["Beat", "Kick", "Snare", "Hat", "Bass", "Energy", "Tension", "Drop", "ParamA", "ParamB", "Variant"]
BPM = 124.0
SOUND = {"audio": "inputWave", "audioFFT": "inputFFT"}    # the names that live_show.py links to the live source
RATE, WAVE, SPECTRUM = 44100, 1024, 2048                    # sample rate, samples of the waveform, of the spectrum
SHEET_BEATS = (8.1, 28.5, 48.05, 62.6, 64.05, 97.1, 144.5)
GLSL_TYPE = {"float": "float", "bool": "bool", "event": "bool", "long": "int", "color": "vec4", "point2D": "vec2",
             "image": "sampler2D", "audio": "sampler2D", "audioFFT": "sampler2D"}
UNIFORMS = ("uniform float TIME;\nuniform float TIMEDELTA;\nuniform vec2 RENDERSIZE;\nuniform int PASSINDEX;\n"
            "uniform int FRAMEINDEX;\nuniform vec4 DATE;\n#define sample isf_sample\n#define patch isf_patch\n")
FRAGMENT = """in vec2 isf_FragNormCoord;
out vec4 isf_out;
#define gl_FragColor isf_out
#define vv_FragNormCoord isf_FragNormCoord
#define isf_FragCoord gl_FragCoord.xy
#define varying in
#define texture2D texture
#define IMG_NORM_PIXEL(i, c) texture(i, c)
#define IMG_PIXEL(i, c) texture(i, (c) / vec2(textureSize(i, 0)))
#define IMG_THIS_PIXEL(i) texture(i, isf_FragNormCoord)
#define IMG_THIS_NORM_PIXEL(i) texture(i, isf_FragNormCoord)
#define IMG_SIZE(i) vec2(textureSize(i, 0))
"""
VERTEX = """in vec2 isf_position;
out vec2 isf_FragNormCoord;
#define vv_FragNormCoord isf_FragNormCoord
#define vv_vertShaderInit isf_vertShaderInit
#define varying out
#define attribute in
#define texture2D texture
void isf_vertShaderInit() {
    gl_Position = vec4(isf_position, 0.0, 1.0);
    isf_FragNormCoord = isf_position * 0.5 + 0.5;
}
"""


# ---- calculations -----------------------------------------------------------------------------------------------

def part(beat):
    return "intro" if beat < 32 else "build" if beat < 64 else "drop" if beat < 128 else "breakdown"


def score(beat):
    """The contract inputs at a musical position. Same beat, same values."""
    def hit(period, offset=0.0, decay=5.0):
        return math.exp(-((beat - offset) % period) * decay)

    out = dict(Beat=beat, Kick=0.0, Snare=0.0, Hat=0.0, Bass=0.0, Energy=0.0, Tension=0.0, Drop=0.0)
    name = part(beat)
    if name == "intro":
        out.update(Hat=0.4 * hit(1, 0.5, 8), Bass=0.15 + 0.05 * math.sin(beat * math.pi / 8), Energy=0.2)
    elif name == "build":
        u = (beat - 32) / 32
        roll = 2.0 if u < 0.5 else 1.0 if u < 0.75 else 0.5 if u < 0.875 else 0.25
        out.update(Kick=0.8 * hit(1) if beat < 60 else 0.0, Snare=(0.4 + 0.6 * u) * hit(roll, 0, 8),
                   Hat=0.5 * hit(0.5, 0.25, 8), Bass=0.3 * (1 - u), Energy=0.35 + 0.4 * u, Tension=u)
    elif name == "drop":
        out.update(Kick=hit(1), Snare=hit(2, 1), Hat=0.8 * hit(1, 0.5, 8), Bass=0.9 - 0.65 * hit(1),
                   Energy=0.95, Drop=math.exp(-(beat - 64) / 4))
    else:
        out.update(Hat=0.25 * hit(2, 1.5, 8), Bass=0.35 + 0.1 * math.sin(beat * math.pi / 4), Energy=0.3)
    return out


def noise(n):
    """White noise -1..1 as a function of the sample number."""
    return 2.0 * np.modf(np.abs(np.sin(n * 12.9898) * 43758.5453))[0] - 1.0


def synth(beat, count):
    """`count` samples that end at a musical position: kick, snare, hat, bass, pad and riser as loud as score()."""
    s = score(beat)
    n = np.arange(-count, 0) + int(round(beat * 60.0 / BPM * RATE))
    t = n / RATE
    since = np.mod(t, 60.0 / BPM)                           # seconds since the last beat
    kick = np.sin(math.tau * (48.0 * since + 3.0 * (1.0 - np.exp(-since * 30.0))))
    note = (55.0, 55.0, 65.41, 49.0)[int(beat // 4) % 4]
    bass = sum(np.sin(math.tau * note * k * t) / k for k in (1, 2, 3, 4))
    pad = sum(np.sin(math.tau * note * k * t + 0.7 * k) for k in (4.0, 5.0, 6.0)) / 3.0
    snare = 0.7 * noise(n) + 0.5 * np.sin(math.tau * 187.0 * t)
    hat = 0.5 * (noise(n) - noise(n - 1))
    riser = 0.6 * np.sin(math.tau * (300.0 + 500.0 * s["Tension"]) * t) + 0.4 * noise(n + 7)
    out = (0.55 * s["Kick"] * kick + 0.30 * s["Snare"] * snare + 0.16 * s["Hat"] * hat + 0.22 * s["Bass"] * bass
           + 0.22 * s["Energy"] * pad + 0.12 * s["Tension"] * riser)
    return np.clip(out, -1.0, 1.0).astype(np.float32)


def heard(beat, clip=None):
    """The last SPECTRUM samples at a musical position, of a mono clip at RATE or of synth()."""
    if clip is None:
        return synth(beat, SPECTRUM)
    end = int(round(beat * 60.0 / BPM * RATE))
    return clip.take(np.arange(end - SPECTRUM, end), mode="wrap")


def sound_images(samples):
    """-> {input type: HxWx4 uint8}. audio: the last WAVE samples around 0.5. audioFFT: linear magnitudes from 0 to
    half the sample rate, 1 for a full-scale sine."""
    window = np.hanning(len(samples))
    spectrum = np.abs(np.fft.rfft(samples * window))[:-1] * 2.0 / window.sum()

    def image(values):
        rows = np.repeat((np.clip(values, 0, 1) * 255 + 0.5).astype(np.uint8)[None, :, None], 4, axis=2)
        rows[:, :, 3] = 255
        return rows

    return {"audio": image(0.5 + 0.5 * samples[-WAVE:]), "audioFFT": image(spectrum)}


def read_clip(path):
    """A sound file as mono float32 at RATE."""
    cmd = ["ffmpeg", "-loglevel", "error", "-i", str(path), "-ac", "1", "-ar", str(RATE), "-f", "f32le", "-"]
    done = subprocess.run(cmd, stdout=subprocess.PIPE)
    if done.returncode or not done.stdout:
        raise ValueError("no sound in %s" % path)
    return np.frombuffer(done.stdout, np.float32)


def wrap(text, vertex=None):
    """ISF source -> (header, vertex shader, fragment shader) in GLSL 4.10. Error line numbers match the file."""
    found = magicproj.isf_header(text)
    if not found:
        raise ValueError("no /*{ ... }*/ JSON header")
    header, end = found
    targets = dict.fromkeys(p["TARGET"] for p in header.get("PASSES", []) if p.get("TARGET"))
    decl = "".join("uniform %s %s;\n" % (GLSL_TYPE[i["TYPE"]], i["NAME"]) for i in header.get("INPUTS", []))
    decl += "".join("uniform sampler2D %s;\n" % t for t in targets)
    images = [i["NAME"] for i in header.get("INPUTS", []) if i["TYPE"] == "image"] + list(targets)
    decl += "".join("#define _{0}_imgRect vec4(0.0, 0.0, vec2(textureSize({0}, 0)))\n"
                    "#define _{0}_imgSize vec2(textureSize({0}, 0))\n".format(n) for n in images)

    def source(prelude, body, first_line):
        body = re.sub(r"(?m)^[ \t]*#(version|extension)\b.*$", "", body)
        return "#version 410 core\n%s%s%s#line %d\n%s" % (UNIFORMS, prelude, decl, first_line, body)

    return (header, source(VERTEX, vertex or "void main() { isf_vertShaderInit(); }", 1),
            source(FRAGMENT, text[end:], text[:end].count("\n") + 1))


def default_value(spec):
    kind, value = spec["TYPE"], spec.get("DEFAULT")
    if kind == "color":
        return tuple(value or (0, 0, 0, 1))
    if kind == "point2D":
        return tuple(value or (0, 0))
    if kind == "long":
        return int(value if value is not None else (spec.get("VALUES") or [0])[0])
    if kind in ("bool", "event"):
        return bool(value)
    return float(value or 0.0)


def buffer_size(expr, size, values):
    """A PASSES WIDTH/HEIGHT expression such as '$WIDTH/4' -> pixels."""
    names = dict(values, WIDTH=size[0], HEIGHT=size[1])
    plain = re.sub(r"\$(\w+)", lambda m: repr(names[m.group(1)]), str(expr))
    if "__" in plain or not re.fullmatch(r"[\w\s.+\-*/(),]*", plain):
        raise ValueError("unsupported size expression %r" % expr)
    functions = dict(floor=math.floor, ceil=math.ceil, max=max, min=min, abs=abs, pow=pow)
    return max(1, int(eval(plain, {"__builtins__": {}}, functions)))


def parse_values(text):
    """'Amount=0.8,Tint=1,0,0,1' -> {name: float, or a tuple for a comma list}."""
    out = {}
    for name, value in re.findall(r"(\w+)=([-\d.eE]+(?:,[-\d.eE]+)*)(?=,|$)", text):
        numbers = [float(x) for x in value.split(",")]
        out[name] = numbers[0] if len(numbers) == 1 else tuple(numbers)
    return out


def shader_path(name):
    for path in (Path(name), SHADERS / name, SHADERS / (name + ".fs")):
        if path.is_file():
            return path
    raise ValueError("shader not found: %s" % name)


def parse_chain(spec):
    return [(shader_path(name), parse_values(values)) for name, _, values in (s.partition(":") for s in spec.split("+"))]


def has_image_input(path):
    header = magicproj.isf_header(path.read_text())[0]
    return any(i["TYPE"] == "image" for i in header.get("INPUTS", []))


def full_chain(spec, source, raw):
    """The stages that really run: a source in front of a modifier or mask, S_Grade at the end."""
    stages = parse_chain(spec)
    if has_image_input(stages[0][0]):
        stages = parse_chain(source) + stages
    names = [path.stem for path, _ in stages]
    if not raw and "S_Grade" not in names:
        at = names.index("S_Safety") if "S_Safety" in names else len(names)     # safety sees the final picture
        stages[at:at] = parse_chain("S_Grade")
    return stages


def label(stages):
    return " > ".join(path.stem + "".join(":%s=%g" % kv for kv in values.items() if not isinstance(kv[1], tuple))
                      for path, values in stages)


def shares(image):
    """(lit, black) share of the pixels of an HxWx3 uint8 image, by brightest channel."""
    peak = image.max(axis=2)
    return float((peak > 25).mean()), float((peak < 8).mean())


def frame_beats(beats, fps, warm, stateful):
    """Frames to render, in order: (beat, index of the wanted beat or None).
    A stateful chain runs from beat 0; a stateless one only needs `warm` frames before each wanted beat."""
    step = BPM / 60.0 / fps
    if not stateful:
        return [(max(0.0, b - k * step), i if k == 0 else None) for i, b in enumerate(beats) for k in range(warm, -1, -1)]
    wanted = {int(round(b / step)): i for i, b in enumerate(beats)}
    return [(beats[wanted[n]] if n in wanted else n * step, wanted.get(n)) for n in range(max(wanted) + 1)]


def lint(path, own=None):
    """(errors, warnings) as [(line, message)]."""
    path = Path(path)
    own = path.resolve().parent == SHADERS if own is None else own
    errors, warnings, header = isf_lint.lint(str(path), strict=own)
    if own and header:
        wrong = [i["NAME"] for i in header.get("INPUTS", []) if i["NAME"] != SOUND.get(i["TYPE"], i["NAME"])]
        if wrong:
            errors.append((1, "contract: a sound input is inputWave (audio) or inputFFT (audioFFT), not %s" % wrong))
    kind = path.name[:2]
    if own and header and kind in ("G_", "M_", "F_"):
        inputs = header.get("INPUTS", [])
        floats = [i["NAME"] for i in inputs if i["TYPE"] == "float"]
        if floats != CONTRACT:
            missing = [n for n in CONTRACT if n not in floats]
            extra = [n for n in floats if n not in CONTRACT]
            errors.append((1, "contract: float inputs must be %s in this order (missing %s, extra %s)"
                           % (CONTRACT, missing, extra)))
        if kind != "G_" and not any(i["NAME"] == "inputImage" and i["TYPE"] == "image" for i in inputs):
            errors.append((1, "contract: a mask or modifier needs the image input inputImage"))
    return errors, warnings


# ---- actions ----------------------------------------------------------------------------------------------------

def texture(ctx, size, dtype="f1", data=None):
    tex = ctx.texture(size, 4, data, dtype=dtype)
    tex.repeat_x = tex.repeat_y = False
    return tex


def target(ctx, size, dtype="f1"):
    fbo = ctx.framebuffer([texture(ctx, size, dtype)])
    fbo.clear()
    return fbo


class Stage:
    """One compiled shader with its buffers. draw() runs all its passes and returns the output framebuffer."""

    def __init__(self, ctx, quad, path, size, values, images):
        vs = path.with_suffix(".vs")
        header, vertex, fragment = wrap(path.read_text(), vs.read_text() if vs.is_file() else None)
        self.name, self.ctx, self.size, self.values = path.name, ctx, size, values
        try:
            self.program = ctx.program(vertex_shader=vertex, fragment_shader=fragment)
        except moderngl.Error as e:
            raise ValueError("%s does not compile:\n%s" % (path.name, e))
        self.vao = ctx.vertex_array(self.program, [(quad, "2f", "isf_position")], mode=moderngl.TRIANGLES)
        self.inputs = header.get("INPUTS", [])
        self.images = [i["NAME"] for i in self.inputs if i["TYPE"] == "image"]
        self.stills = {n: texture(ctx, im.size, data=im.tobytes()) for n, im in images.items() if n in self.images}
        self.black = texture(ctx, (1, 1), data=bytes(4))
        self.passes = header.get("PASSES") or [{}]
        self.persistent = {p["TARGET"] for p in self.passes if p.get("PERSISTENT") and p.get("TARGET")}
        self.buffers = {}                                     # name -> [front (read), back (written)]
        defaults = {i["NAME"]: default_value(i) for i in self.inputs if GLSL_TYPE[i["TYPE"]] != "sampler2D"}
        for p in self.passes:
            if p.get("TARGET"):
                wh = tuple(buffer_size(p.get(k, "$" + k), size, dict(defaults, **values))
                           for k in ("WIDTH", "HEIGHT"))
                self.buffers[p["TARGET"]] = [target(ctx, wh, "f4" if p.get("FLOAT") else "f1") for _ in "fb"]
        self.out = target(ctx, size)

    def set(self, name, value):
        member = self.program.get(name, None)
        if member is not None:
            member.value = value

    def draw(self, source, music, frame, fps, sound=None):
        for name, pair in self.buffers.items():
            if name not in self.persistent:
                pair[0].clear()
        for spec in self.inputs:
            name = spec["NAME"]
            if GLSL_TYPE[spec["TYPE"]] != "sampler2D":
                value = self.values.get(name, music.get(name, default_value(spec)))
                self.set(name, int(value) if spec["TYPE"] == "long" else value)
        self.set("TIME", music["Beat"] * 60.0 / BPM)
        self.set("TIMEDELTA", 1.0 / fps)
        self.set("FRAMEINDEX", frame)
        self.set("DATE", (2026.0, 1.0, 1.0, music["Beat"] * 60.0 / BPM))
        result = self.out
        for index, p in enumerate(self.passes):
            out = self.buffers[p["TARGET"]][1] if p.get("TARGET") else self.out
            unit = 0
            textures = {n: self.stills.get(n, source if n == self.images[0] and source else self.black)
                        for n in self.images}
            textures.update({i["NAME"]: (sound or {}).get(i["TYPE"], self.black)
                             for i in self.inputs if i["TYPE"] in SOUND})
            textures.update({n: pair[0].color_attachments[0] for n, pair in self.buffers.items()})
            for name, tex in textures.items():
                if name in self.program:
                    tex.use(unit)
                    self.set(name, unit)
                    unit += 1
            self.set("PASSINDEX", index)
            self.set("RENDERSIZE", out.size)
            out.use()
            self.vao.render()
            if p.get("TARGET"):
                self.buffers[p["TARGET"]].reverse()
            result = out
        return result


class Chain:
    """clip: the sound of the audio inputs, as in heard(); False leaves them black."""

    def __init__(self, ctx, stages, size, values, images, fps, clip=None):
        quad = ctx.buffer(struct.pack("6f", -1, -1, 3, -1, -1, 3))
        self.stages = [Stage(ctx, quad, path, size, dict(values, **own), images) for path, own in stages]
        self.stateful = any(s.persistent for s in self.stages)
        self.ctx, self.clip = ctx, clip
        types = {i["TYPE"] for s in self.stages for i in s.inputs if i["TYPE"] in SOUND}
        self.sound = {} if clip is False else {t: None for t in types}
        self.query = ctx.query(time=True)
        self.fps, self.frame, self.last = fps, 0, None

    def draw(self, beat, variant):
        """Render one frame -> GPU milliseconds of all passes of all stages."""
        music = dict(score(beat), Variant=float(variant))
        if self.sound:
            for kind, pixels in sound_images(heard(beat, self.clip)).items():
                if kind in self.sound:
                    if self.sound[kind] is None:
                        self.sound[kind] = texture(self.ctx, (pixels.shape[1], 1))
                    self.sound[kind].write(pixels.tobytes())
        with self.query:
            source = None
            for stage in self.stages:
                inputs = score(beat) if stage.name.startswith("S_") else music     # the sweep is for looks only
                self.last = stage.draw(source, inputs, self.frame, self.fps, self.sound)
                source = self.last.color_attachments[0]
        self.frame += 1
        return self.query.elapsed / 1e6

    def image(self):
        w, h = self.last.size
        data = self.last.read(components=3, alignment=1)
        return np.frombuffer(data, np.uint8).reshape(h, w, 3)[::-1]


def measure(ctx, stages, size, values, images, fps, beats, variant, warm, repeat, clip=None):
    """Per wanted beat: (image, median GPU ms of `repeat` draws, lit share, black share)."""
    chain = Chain(ctx, stages, size, values, images, fps, clip)
    out = [None] * len(beats)
    for beat, wanted in frame_beats(beats, fps, warm, chain.stateful):
        times = [chain.draw(beat, variant)]
        if wanted is not None:
            times += [chain.draw(beat, variant) for _ in range(repeat - 1)]
            image = chain.image().copy()
            out[wanted] = (image, statistics.median(times)) + shares(image)
    return out


def sheet_png(path, rows, beats):
    """rows: (title, [image per beat]) -> one PNG."""
    h, w = rows[0][1][0].shape[:2]
    canvas = Image.new("RGB", (len(beats) * (w + 4), len(rows) * (h + 22) + 18), (40, 40, 44))
    draw = ImageDraw.Draw(canvas)
    for x, beat in enumerate(beats):
        draw.text((x * (w + 4) + 4, 3), "%s  beat %g" % (part(beat), beat), fill=(230, 230, 230))
    for y, (title, images) in enumerate(rows):
        top = y * (h + 22) + 18
        draw.text((4, top + 5), title, fill=(230, 230, 230))
        for x, image in enumerate(images):
            canvas.paste(Image.fromarray(image), (x * (w + 4), top + 20))
    canvas.save(path)


def video_mp4(path, chain, variant, first, last):
    w, h = chain.stages[-1].size
    cmd = ["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (w, h),
           "-r", str(chain.fps), "-i", "-", "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p", str(path)]
    step = BPM / 60.0 / chain.fps
    ffmpeg = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for n in range(0 if chain.stateful else int(first / step), int(last / step)):
        chain.draw(n * step, variant)
        if n * step >= first:
            ffmpeg.stdin.write(chain.image().tobytes())
    ffmpeg.stdin.close()
    if ffmpeg.wait():
        raise ValueError("ffmpeg failed")


def run_lint(files):
    bad = 0
    for f in files:
        errors, warnings = lint(shader_path(f))
        for kind, items in (("error", errors), ("warn", warnings)):
            for line, message in items:
                print("%s:%s: %s: %s" % (Path(f).name, line, kind, message))
        print("%s: %d errors, %d warnings" % (Path(f).name, len(errors), len(warnings)))
        bad += bool(errors)
    return 1 if bad else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=("sheet", "time", "video", "lint"))
    ap.add_argument("chains", nargs="+")
    ap.add_argument("-o", "--out")
    ap.add_argument("--size")
    ap.add_argument("--variants")
    ap.add_argument("--beats")
    ap.add_argument("--from", dest="first", type=float, default=0.0)
    ap.add_argument("--to", dest="last", type=float, default=160.0)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--set", action="append", default=[])
    ap.add_argument("--source", default="G_void_horizon")
    ap.add_argument("--image", action="append", default=[])
    ap.add_argument("--raw", action="store_true")
    ap.add_argument("--audio")
    a = ap.parse_args(argv)
    if a.command == "lint":
        return run_lint(a.chains)
    if a.command == "video" and not (a.out and len(a.chains) == 1):
        ap.error("video needs one CHAIN and -o")
    size = tuple(int(x) for x in (a.size or {"sheet": "480x270", "time": "1920x1080", "video": "960x540"}[a.command])
                 .split("x"))
    variants = [int(x) for x in (a.variants or ("0" if a.command == "video" else "0,1,2,3")).split(",")]
    beats = [float(x) for x in a.beats.split(",")] if a.beats else list(SHEET_BEATS)
    values = {k: v for item in a.set for k, v in parse_values(item).items()}
    images = {n: Image.open(p).convert("RGBA").transpose(Image.Transpose.FLIP_TOP_BOTTOM)
              for n, _, p in (item.partition("=") for item in a.image)}
    clip = None if a.audio is None else False if a.audio == "none" else read_clip(a.audio)
    ctx = moderngl.create_standalone_context(require=410)
    rows, failed = [], False
    for spec in a.chains:
        try:
            stages = full_chain(spec, a.source, a.raw)
            if a.command == "video":
                video_mp4(a.out, Chain(ctx, stages, size, values, images, a.fps, clip), variants[0], a.first, a.last)
                print(a.out)
                continue
            print("%s  %dx%d" % (label(stages), *size))
            for variant in variants:
                warm, repeat = (20, 9) if a.command == "time" else (0, 1)
                frames = measure(ctx, stages, size, values, images, a.fps, beats, variant, warm, repeat, clip)
                for beat, (_, ms, lit, black) in zip(beats, frames):
                    print("  V%d  beat %6.2f %-9s %6.2f ms  lit %5.1f%%  black %5.1f%%"
                          % (variant, beat, part(beat), ms, 100 * lit, 100 * black))
                if a.command == "time":
                    print("  V%d  worst %.2f ms" % (variant, max(f[1] for f in frames)))
                rows.append(("%s   V%d" % (label(stages), variant), [f[0] for f in frames]))
        except ValueError as e:
            print(e, file=sys.stderr)
            failed = True
    if a.command == "sheet" and a.out and rows:
        sheet_png(a.out, rows, beats)
        print(a.out)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
