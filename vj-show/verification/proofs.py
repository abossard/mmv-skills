"""Proofs of the instruments, without Magic: each measure works and can fail, on this computer, in this run."""
import subprocess
import time
from pathlib import Path

import numpy as np
from PIL import Image

from . import HERE, PYTHON
from .devices import Driver, Receiver, Syphon, watch
from .iris import flashes
from .magic import SIZE, shader
from .measures import (H, LEVEL_R, REACT_MARGIN, REACT_R, W, audio_features, follow_score, hold, jump_limit, jumps,
                       picture_features, reaction, smoothstep, under_load, verdict, word_score)

SERVER = """
import time, numpy as np, syphon, Metal
from Foundation import NSDate, NSRunLoop
from syphon.utils.numpy import copy_image_to_mtl_texture
from syphon.utils.raw import create_mtl_texture
server = syphon.SyphonMetalServer("verify-selftest")
tex = create_mtl_texture(server.device, 1920, 1080)
image = np.zeros((1080, 1920, 4), np.uint8); image[..., 3] = 255
image[:540, :, 0] = 255                                 # upper half red
n, t0 = 0, time.time()
while time.time() < t0 + 30:
    image[540:, :, 1] = 255 if n // 30 % 2 else 0       # lower half blinks green, 30 frames each
    copy_image_to_mtl_texture(image, tex); server.publish_frame_texture(tex); n += 1
    NSRunLoop.currentRunLoop().runUntilDate_(NSDate.dateWithTimeIntervalSinceNow_(max(0.001, t0 + n / 60 - time.time())))
"""


def prove_capture(folder, audio):
    """BlackHole capture."""
    n = len(audio.blocks)
    time.sleep(5)
    x = np.concatenate(audio.blocks[n:len(audio.times)])
    rms = float(np.sqrt(np.mean(x ** 2)))
    return ("PASS" if abs(len(x) / audio.rate - 5) < 0.3 and rms > 0.001 else "FAIL",
            {"seconds": round(len(x) / audio.rate, 2), "rms": round(rms, 4), "rate": audio.rate})


def prove_osc(folder, audio):
    """OSC: director packets out, received and parsed."""
    rx, driver = Receiver(17999), Driver(17999)
    driver.tick()
    time.sleep(0.5)
    rx.close()
    got = {a[4:]: v for _, a, v in rx.messages}
    want = dict(driver.values, alive=driver.alive)
    same = got.keys() == want.keys() and all(abs(got[k] - v) < 1e-4 for k, v in want.items())
    return "PASS" if same else "FAIL", {"addresses": len(got)}


@under_load
def prove_syphon(folder, audio):
    """Syphon reader against a 1920x1080, 60 fps server of its own (colours, rate, blinking seen)."""
    process = subprocess.Popen([PYTHON, "-c", SERVER])
    try:
        take = watch(Syphon("verify-selftest", app=None), 4, keep=True)
    finally:
        process.kill()
        process.wait()
    top, low = take.big[0][10, 10].tolist(), take.small[:, H - 5, 10, 1]
    changes = int((np.abs(np.diff(low)) > 0.5).sum())
    Image.fromarray(take.big[0]).save(folder / "syphon_selftest.png")
    return ("PASS" if top == [255, 0, 0] and take.fps > 50 and 6 <= changes <= 9 else "FAIL",
            {"top_pixel_rgb": top, "frames_per_s": round(take.fps, 1), "blinks_seen_in_4s": changes})


def real_sound(audio, seconds, hz):
    x = audio.last(seconds)
    grid = np.arange(0, seconds - 1 / hz, 1 / hz)
    return x, grid, audio_features(x, audio.rate, 0.0, grid)


def prove_follow(folder, audio):
    """Gate 1 measure: a second meter on the same sound passes; flat, random and another time fail."""
    hz = 20
    other = audio.last(45)[:22 * audio.rate]
    x, grid, now = real_sound(audio, 20, hz)
    other = audio_features(other, audio.rate, 0.0, grid)["level"]
    block = audio.rate // 33                                       # another meter: 30 ms windows, not 50 ms
    short = np.array([np.sqrt(np.mean(x[int(g * audio.rate):int(g * audio.rate) + block] ** 2)) for g in grid])
    late = hold(grid, short, grid - 0.1)                           # and 100 ms late
    cases = {"other_meter_100ms_late": late, "flat_zero": np.zeros(len(grid)),
             "flat_with_dither": 0.00001 * (np.arange(len(grid)) % 2),
             "random": np.random.default_rng(3).random(len(grid)), "another_20s": other}
    r = {k: round(follow_score(now["level"], v, hz), 3) for k, v in cases.items()}
    good = r.pop("other_meter_100ms_late")
    return verdict(good >= LEVEL_R, max(r.values()) < LEVEL_R, same_sound=good, **r)


def prove_reaction(folder, audio):
    """Gate 3 measure: a picture driven by the sound passes; still, unrelated and clock-driven pictures fail."""
    hz = 30
    other = audio.last(40)[:13 * audio.rate]
    _, grid, sound = real_sound(audio, 12, hz)
    other = audio_features(other, audio.rate, 0.0, grid)

    def picture(drive):
        """A disc on black whose size follows `drive`."""
        d = (drive - drive.min()) / (np.ptp(drive) + 1e-9)
        y, x = np.mgrid[0:H, 0:W]
        inside = np.hypot(x - W / 2, y - H / 2)[None] < 5 + 20 * d[:, None, None]
        return np.repeat(inside[..., None], 3, 3).astype(np.float32)

    cases = {"driven_by_the_sound": picture(sound["low"]), "still": picture(np.zeros(len(grid))),
             "driven_by_another_time": picture(other["low"]),
             "random": picture(np.random.default_rng(4).random(len(grid))),
             "120_bpm_clock": picture(np.exp(-(grid % 0.5) * 8))}
    r = {k: reaction(picture_features(v), sound, hz) for k, v in cases.items()}
    r = {k: {"r": round(a, 3), "chance": round(b, 3)} for k, (a, b) in r.items()}
    good = r.pop("driven_by_the_sound")
    return verdict(good["r"] >= REACT_R and good["r"] - r["still"]["r"] >= REACT_MARGIN,
                   all(v["r"] < REACT_R or good["r"] - v["r"] >= REACT_MARGIN for v in r.values()),
                   driven_by_the_sound=good, **r)


def prove_words(folder, audio):
    """Gate 14 measure: the sung words pass; misheard words and the right words at the wrong time fail."""
    reference = [(10.0, "hold me in your arms".split()), (14.0, "until the morning light".split())]
    share = {name: word_score(shown, reference, 0)[1] for name, shown in (
        ("sung", [(12.0, "In your arms"), (17.0, "the morning light,")]), ("misheard", [(12.0, "One ALARAM")]),
        ("wrong_time", [(60.0, "in your arms")]))}
    sung = share.pop("sung")
    return verdict(sung == 1.0, max(share.values()) < 0.98, sung=sung, **share)


def prove_jumps(folder, audio):
    """Gate 5 measure: a dissolve stays under the limit, a cut does not."""
    rng = np.random.default_rng(5)
    a, b = (np.repeat(np.repeat(rng.random((9, 16, 3)) ** 3, 6, 0), 6, 1).astype(np.float32) for _ in "ab")
    dissolve = np.array([a + (b - a) * smoothstep((i - 60) / 120) for i in range(240)])
    cut = np.array([a if i < 120 else b for i in range(240)])
    limit = jump_limit(dissolve[:60])
    return verdict(jumps(dissolve).max() <= limit, jumps(cut).max() > limit, limit=round(limit, 4),
                   dissolve=round(float(jumps(dissolve).max()), 4), cut=round(float(jumps(cut).max()), 4))


def prove_flash(folder, audio):
    """IRIS through the recorder of this harness: 2 Hz strobe passes, 5 Hz fails."""
    t = np.arange(360) / 60
    out = {}
    for hz in (2, 5):
        frames = [np.full((180, 320, 3), 235 if (s * hz) % 1 < 0.5 else 16, np.uint8) for s in t]
        out[f"{hz}Hz"] = flashes(folder, f"strobe_{hz}hz", t, frames)
    return verdict(out["2Hz"]["flash_fail_frames"] == 0, out["5Hz"]["flash_fail_frames"] > 0, **out)


def prove_shaders(folder, audio):
    """Headless: S_Safety stops a 10 Hz strobe (without it IRIS fails); the broken shader does not compile;
    the heavy one is over one 60 fps frame."""
    import moderngl
    import render
    ctx = moderngl.create_standalone_context(require=410)
    chain = lambda paths, size: render.Chain(ctx, [(p, {}) for p in paths], size, {}, {}, 60)

    def record(paths):
        c, frames = chain(paths, (320, 180)), []
        for i in range(360):
            c.draw(i * render.BPM / 3600, 0)
            frames.append(c.image().copy())
        return np.arange(360) / 60, frames

    strobe = Path(shader(folder, "G_strobe"))
    safe = flashes(folder, "safety_on", *record([strobe, HERE / "shaders" / "S_Safety.fs"]))
    raw = flashes(folder, "safety_off", *record([strobe]))
    try:
        chain([Path(shader(folder, "G_broken"))], (64, 36))
        broken = False
    except ValueError:
        broken = True
    heavy = chain([Path(shader(folder, "G_heavy"))], SIZE)
    ms = float(np.median([heavy.draw(i, 0) for i in range(5)]))
    return verdict(safe["flash_fail_frames"] == 0, raw["flash_fail_frames"] > 0 and broken and ms > 17,
                   with_S_Safety=safe, without=raw, broken_shader_rejected=broken, heavy_shader_ms=round(ms, 1))


PROOFS = (prove_capture, prove_osc, prove_syphon, prove_follow, prove_reaction, prove_jumps, prove_words, prove_flash,
          prove_shaders)
