#!/usr/bin/env python3
"""Frame-by-frame model of the VJ toolbox Globals (previous-frame semantics), with assertions. No Magic.

    python3 vj_toolbox_sim.py [--seconds 40] [--seeds 4]

Runs the derived Globals of vj_toolbox_example.derived() at 60 and 120 fps against a random X-Ray model (Bpm 60-200
with tempo jumps and phase glitches, Lock flips, random sections and drops) while the controls are mashed, and checks:
  flash   flash starts (LastFlashT steps) >= 0.34 s apart, never more than 3 in any 1 s window; every rise of the white
          plate or the pair plates belongs to a gated start; band area <= 0.2 whenever the band rate is above 3 Hz
  quant   deck and wall slots change only one frame after a beat (or bar) pulse
  xfade   an auto crossfade ends at exactly 0 or 1 and XfadeEff stays in 0..1; with AutoLook the two decks never
          show the same slot while both are drawn
  safe    Safe zeroes every Fx*Drive and blocks flash requests, roll and bands
  atlas   TimeWall tile index and uv mapping (Python mirror of the shader math)
Exit code 1 on any failed assertion.
"""
import argparse
import math
import os
import random
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import vj_toolbox_example as vj  # noqa: E402

# ---- ExprTk -> Python ------------------------------------------------------------------------------------------


def _split(s):
    out, depth, cur = [], 0, ""
    for ch in s:
        if ch == "," and depth == 0:
            out.append(cur)
            cur = ""
            continue
        depth += (ch == "(") - (ch == ")")
        cur += ch
    return out + [cur]


def lazy_if(e):
    """ExprTk if (c, a, b) -> Python (a) if (c) else (b), innermost first, lazily evaluated like ExprTk."""
    mt = re.search(r"\bif\s*\(", e)
    if not mt:
        return e
    i, depth, k = mt.start(), 0, mt.end() - 1
    while True:
        depth += (e[k] == "(") - (e[k] == ")")
        if depth == 0:
            break
        k += 1
    c, a, b = (lazy_if(x) for x in _split(e[mt.end():k]))
    return e[:i] + "((%s) if (%s) else (%s))" % (a, c, b) + lazy_if(e[k + 1:])


def _round(x):
    return math.floor(x + 0.5) if x >= 0 else -math.floor(-x + 0.5)


FUN = dict(exp=math.exp, log=lambda x: math.log(x) if x > 0 else -1e300, pow=math.pow, floor=math.floor,
           ceil=math.ceil, frac=lambda x: x - math.floor(x) if x >= 0 else x - math.ceil(x), min=min, max=max,
           abs=abs, round=_round, sqrt=math.sqrt, sin=math.sin, cos=math.cos, pi=math.pi)
WORDS = set(FUN) | {"x", "y", "if", "else", "and", "or", "not"}


def compile_expr(expr):
    py = re.sub(r"[A-Za-z_]\w*", lambda t: t.group(0) if t.group(0) in WORDS else "V[%r]" % t.group(0), lazy_if(expr))
    return compile(py, expr, "eval")


# ---- model ---------------------------------------------------------------------------------------------------

XRAY = ["Kick", "Snare", "Hat", "KickPulse", "HatPulse", "Bpm", "Phase", "Lock", "BeatInBar", "BeatPulse", "BarPulse",
        "State", "StateLag", "StateBars", "BarsSinceDrop", "Tension", "DropPulse", "DropFlash", "LiftPulse", "LiftFlash",
        "SubFast", "Energy", "Dt", "Time", "TimeLag", "VisualLead", "Gain"]


class World:
    """Random stand-in for the X-Ray Globals (they are inputs here) and a pad-mashing operator."""

    def __init__(self, rng, fps):
        self.r, self.dt = rng, 1.0 / fps
        self.v = {n: 0.0 for n in XRAY}
        self.v.update(Bpm=128.0, Lock=0.9, VisualLead=0.06, Dt=self.dt, Gain=0.5)
        self.next_tempo = 3.0
        self.next_lock = 2.0
        self.ctl = dict(vj.CONTROLS)

    def step(self, t):
        r, v, dt = self.r, self.v, self.dt
        prev_bib, prev_state = v["BeatInBar"], v["State"]
        v["TimeLag"], v["Time"] = v["Time"], t
        if t > self.next_tempo:                   # tempo jump, sometimes an octave
            v["Bpm"] = r.choice([r.uniform(60, 200), min(200, v["Bpm"] * 2), max(60, v["Bpm"] / 2)])
            self.next_tempo = t + r.uniform(1, 8)
        if t > self.next_lock:
            v["Lock"] = r.choice([0.2, 0.9])
            self.next_lock = t + r.uniform(0.5, 5)
        ph = v["Phase"] + dt * v["Bpm"] / 60
        if r.random() < 0.002:
            ph = r.uniform(0, 4)                  # phase glitch
        v["Phase"] = ph - 4 * math.floor(ph / 4)
        v["BeatInBar"] = math.floor(v["Phase"])
        v["BeatPulse"] = 1.0 if abs(v["BeatInBar"] - prev_bib) > 0.5 else 0.0
        v["BarPulse"] = 1.0 if v["BeatInBar"] < 0.5 and prev_bib > 2.5 else 0.0
        v["KickPulse"] = 1.0 if (v["BeatPulse"] and r.random() < 0.9) or r.random() < 0.02 else 0.0
        v["HatPulse"] = 1.0 if r.random() < 0.12 else 0.0
        v["Kick"] = 1.0 if v["KickPulse"] else v["Kick"] * math.exp(-dt / 0.12)
        v["Hat"] = 1.0 if v["HatPulse"] else v["Hat"] * math.exp(-dt / 0.05)
        v["Snare"] = 1.0 if r.random() < 0.02 else v["Snare"] * math.exp(-dt / 0.1)
        v["StateLag"] = prev_state
        v["DropPulse"] = v["LiftPulse"] = 0.0
        if (v["BarPulse"] and r.random() < 0.3) or (v["BeatPulse"] and r.random() < 0.08):
            new = r.choice([0, 2, 3, 4])
            if new == 3 and prev_state != 3:
                v["DropPulse"] = 1.0
            v["State"] = float(new)
        if v["State"] == 3 and v["BeatPulse"] and r.random() < 0.05:
            v["LiftPulse"] = 1.0
        v["StateBars"] = 0.0 if v["State"] != prev_state else v["StateBars"] + v["BarPulse"]
        v["BarsSinceDrop"] = 0.0 if v["DropPulse"] else v["BarsSinceDrop"] + v["BarPulse"]
        v["DropFlash"] = 1.0 if v["DropPulse"] else v["DropFlash"] * math.exp(-dt / 0.6)
        v["LiftFlash"] = 1.0 if v["LiftPulse"] else v["LiftFlash"] * math.exp(-dt / 0.6)
        v["Tension"] = min(1, max(0, v["Tension"] + r.gauss(0, 0.02)))
        v["SubFast"] = min(1, max(0, v["SubFast"] + r.gauss(0, 0.02)))
        v["Energy"] = min(1, max(0, v["Energy"] + r.gauss(0, 0.02)))
        self.mash(t)

    def mash(self, t):
        r, c = self.r, self.ctl
        for k in ("StrobeWhite", "StrobePair", "StrobeRoll", "StrobeSlice", "FlashHit"):
            if r.random() < 0.15:                 # pad mashing, ~9 Hz at 60 fps
                c[k] = 1 - c[k]
        for k, p in (("StrobeKill", 0.02), ("Safe", 0.004), ("FxAutoFlash", 0.01), ("QuantBar", 0.005),
                     ("AutoLook", 0.003), ("BlackT", 0.01), ("PreDropArm", 0.01)):
            if r.random() < p:
                c[k] = 1 - c[k]
        if r.random() < 0.01:
            c["StrobeRate"] = r.choice([0.5, 1, 2])
        if r.random() < 0.02:
            a, b = r.sample(range(9), 2)              # operator rule: never the same slot on both decks
            c["DeckAReq"], c["DeckBReq"], c["WallReq"] = a, b, r.randrange(5)
        c["XfadeGo"] = 1.0 if r.random() < 0.01 else 0.0
        if r.random() < 0.01:
            c["XfadeBeats"] = r.choice([0, 1, 2, 4, 16])
        if r.random() < 0.02:
            c["Xfade"] = min(1, max(0, c["Xfade"] + r.uniform(-0.3, 0.3)))
        if r.random() < 0.005:
            c["BarOffset"] = (c["BarOffset"] + 1) % 4
        for fx in vj.FX:
            if r.random() < 0.005:
                c["Fx" + fx] = r.random()
            if r.random() < 0.003:
                c["FxAuto" + fx] = 1 - c["FxAuto" + fx]


def shader_area(area, rate, bpm):
    """StrobeBands.fs: the shader's own clamp of the lit share (mirror of the GLSL)."""
    a = min(max(area, 0.0), 0.5)
    return min(a, 0.2) if rate * bpm / 60 > 3 else a


def run(seed, fps, seconds, fails, script=None):
    """script(t, controls, xray): a directed test sets the controls itself (no mashing)."""
    rng = random.Random(seed)
    world = World(rng, fps)
    if script:
        world.mash = lambda t: script(t, world.ctl, world.v)
    code = [(n, compile_expr(e)) for n, e in vj.derived()]
    V = {n: 0.0 for n, _ in code}
    V.update(world.v)
    V.update(world.ctl)
    hist = []
    for f in range(int(seconds * fps)):
        t = f / fps
        old = dict(V)
        new = {}
        for name, c in code:
            new[name] = eval(c, {"V": old, **FUN, "y": old[name]})
        world.step(t)
        V = dict(new)
        V.update(world.v)
        V.update(world.ctl)
        hist.append((t, old, V))
    check(seed, fps, hist, fails)


def fail(fails, seed, fps, msg):
    fails.append("seed %d @%d fps: %s" % (seed, fps, msg))


def check(seed, fps, hist, fails):
    n0 = len(fails)
    starts, start_frames = [], []
    for i, (t, old, v) in enumerate(hist):
        if v["FlashStart"] > 0.5:
            start_frames.append(i)
        if abs(v["LastFlashT"] - old["LastFlashT"]) > 1e-9:
            starts.append(v["LastFlashT"])
    for a, b in zip(starts, starts[1:]):
        if b - a < 0.34 - 1e-9:
            fail(fails, seed, fps, "flash starts %.3f s apart at t=%.2f" % (b - a, b))
    for i, s in enumerate(starts):
        k = sum(1 for x in starts[i:] if x < s + 1.0)
        if k > 3:
            fail(fails, seed, fps, "%d flash starts in 1 s from t=%.2f" % (k, s))
    auto_fade = False
    near = set()
    for i in start_frames:
        near.update(range(i, i + 4))
    for i, (t, old, v) in enumerate(hist):
        if v["FlashLevel"] > old["FlashLevel"] + 0.02 and i not in near:
            fail(fails, seed, fps, "FlashLevel rose without a gated start at t=%.3f" % t)
        if old["PairLevel"] < 0.1 <= v["PairLevel"] and i not in near:
            fail(fails, seed, fps, "PairLevel rose without a gated start at t=%.3f" % t)
        if v["BandsOn"] > 0.5 and v["RollOn"] > 0.5:
            rate_hz = max(v["Bpm"], 60) / 60 * v["RollRate"]
            if rate_hz > 3 and shader_area(v["RollArea"], v["RollRate"], v["Bpm"]) > 0.2 + 1e-9:
                fail(fails, seed, fps, "band area %.2f at %.1f Hz, t=%.2f" % (v["RollArea"], rate_hz, t))
            if rate_hz > 3 and v["RollArea"] > 0.2 + 1e-9 and abs(v["Bpm"] - old["Bpm"]) < 1e-9 \
                    and abs(v["RollRate"] - old["RollRate"]) < 1e-9:
                fail(fails, seed, fps, "RollArea %.2f at %.1f Hz (Global, steady tempo), t=%.2f" % (v["RollArea"], rate_hz, t))
        # quantise: a slot changes only right after a beat or bar pulse (previous frame)
        for q, req in (("DeckAQ", "DeckAReq"), ("DeckBQ", "DeckBReq"), ("WallQ", "WallReq")):
            if v[q] != old[q]:
                ok = (old["QuantBar"] > 0.5 and old["BarPulseT"] > 0.5) or (old["QuantBar"] < 0.5 and old["BeatPulse"] > 0.5)
                if not ok:
                    fail(fails, seed, fps, "%s changed off the grid at t=%.3f" % (q, t))
        if v["BarPulseT"] > 0.5 and abs(old["BeatInBarT"]) > 0.5 and old["BeatInBarT"] < 2.5:
            fail(fails, seed, fps, "bar pulse not on a bar line at t=%.3f" % t)
        # crossfade
        if not -1e-12 <= v["XfadeEff"] <= 1 + 1e-12:
            fail(fails, seed, fps, "XfadeEff %.4f out of range at t=%.3f" % (v["XfadeEff"], t))
        if old["XfadeRun"] > 0.5 and v["XfadeRun"] < 0.5 and v["XfadeAuto"] not in (0.0, 1.0):
            fail(fails, seed, fps, "auto crossfade ended at %.6f, t=%.3f" % (v["XfadeAuto"], t))
        if v["XfadeStart"] > 0.5:
            auto_fade = old["AutoLook"] > 0.5
        both = 0.01 < v["XfadeEff"] < 0.99 and v["DeckAPower"] > 0.5 and v["DeckBPower"] > 0.5
        if both and auto_fade and v["XfadeRun"] > 0.5 and round(v["DeckA"]) == round(v["DeckB"]):
            fail(fails, seed, fps, "AutoLook fades slot %d into itself at t=%.3f" % (v["DeckA"], t))
        # safe
        if old["Safe"] > 0.5:
            drives = [fx for fx in vj.FX if v["Fx%sDrive" % fx] != 0]
            if drives or v["FlashReq"] or v["RollOn"] or v["BandsOn"]:
                fail(fails, seed, fps, "Safe on but drives %s, req %d, roll %d, bands %d at t=%.3f"
                     % (drives, v["FlashReq"], v["RollOn"], v["BandsOn"], t))
        if max(old["Bpm"], 60) / 60 * v["FlashDiv"] > 3 + 1e-9:
            fail(fails, seed, fps, "musical flash rate %.2f Hz at t=%.3f" % (max(old["Bpm"], 60) / 60 * v["FlashDiv"], t))
        if old["StrobeKill"] > 0.5 and v["FlashLevel"] > 0:
            fail(fails, seed, fps, "StrobeKill on but FlashLevel %.2f at t=%.3f" % (v["FlashLevel"], t))
    ends = sum(1 for (_, o, v) in hist if o["XfadeRun"] > 0.5 and v["XfadeRun"] < 0.5)
    print("seed %d @%3d fps: %3d flash starts (min gap %s s, %s/s max), %3d auto fades, %s" % (
        seed, fps, len(starts), "%.3f" % min([b - a for a, b in zip(starts, starts[1:])] or [0]),
        max([sum(1 for x in starts[i:] if x < s + 1) for i, s in enumerate(starts)] or [0]), ends,
        "ok" if len(fails) == n0 else "%d FAILED" % (len(fails) - n0)))


# ---- TimeWall atlas (mirror of TimeWall.fs) ----------------------------------------------------------------------

def gl_mod(a, b):
    return a - b * math.floor(a / b)


def tile_of(u, v):
    """Atlas uv -> tile index 0..15 (4x4 tiles, row-major from the bottom)."""
    return int(min(math.floor(u * 4), 3) + 4 * min(math.floor(v * 4), 3))


def atlas_uv(tile, lu, lv):
    """Tile index + local uv (0..1) -> atlas uv. Local uv is pulled half a texel in so bilinear taps stay in the tile."""
    return ((gl_mod(tile, 4) + lu) / 4, (math.floor(tile / 4) + lv) / 4)


def ring_tile(head, k):
    """The tile written k steps before the current head."""
    return gl_mod(math.floor(head + 0.5) - k, 16)


def grid_cell(u, v):
    """3x3 beat grid: cell 0 at the top left, row-major; cell c shows the tile c beats back."""
    return int(min(math.floor(u * 3), 2) + 3 * (2 - min(math.floor(v * 3), 2)))


def atlas_tests():
    errs = []
    for t in range(16):
        for lu in (0.01, 0.5, 0.99):
            for lv in (0.01, 0.5, 0.99):
                u, v = atlas_uv(t, lu, lv)
                if tile_of(u, v) != t:
                    errs.append("atlas_uv(%d, %.2f, %.2f) lands in tile %d" % (t, lu, lv, tile_of(u, v)))
    seen = {tile_of((i + 0.5) / 64, (j + 0.5) / 64) for i in range(64) for j in range(64)}
    if seen != set(range(16)):
        errs.append("tiles covering the atlas: %s" % sorted(seen))
    for head in range(16):
        ks = [ring_tile(head, k) for k in range(16)]
        if sorted(ks) != list(range(16)) or ks[0] != head:
            errs.append("ring from head %d: %s" % (head, ks))
    cells = {grid_cell((i + 0.5) / 30, (j + 0.5) / 30) for i in range(30) for j in range(30)}
    if cells != set(range(9)) or grid_cell(0.1, 0.9) != 0 or grid_cell(0.9, 0.1) != 8:
        errs.append("grid cells %s" % sorted(cells))
    return errs


def kill_release(t, c, x):
    """Directed: a manual flash, StrobeKill pressed 30 ms in and released 80 ms in; the flash must not come back."""
    x.update(Bpm=128.0, Lock=0.2, State=0.0)
    c["FlashHit"] = 1.0 if 1.0 <= t < 1.2 else 0.0
    c["StrobeKill"] = 1.0 if 1.03 <= t < 1.08 else 0.0


def drop_after_flash(t, c, x):
    """Directed: a manual flash, then a drop 50 ms later (its one-beat hold must not re-light the running flash)."""
    x.update(Bpm=128.0, Lock=0.2)
    c["FlashHit"] = 1.0 if 1.0 <= t < 1.2 else 0.0
    c["FxAutoFlash"] = 1.0
    if abs(t - 1.05) < 1e-6 or (1.05 <= t < 1.05 + 1.5 / 120 and x["State"] != 3):
        x.update(DropPulse=1.0, DropFlash=1.0, State=3.0)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--seconds", type=float, default=40)
    ap.add_argument("--seeds", type=int, default=4)
    a = ap.parse_args()
    fails = atlas_tests()
    print("atlas: %s" % ("ok" if not fails else "; ".join(fails)))
    for fps in (60, 120):
        for seed in range(a.seeds):
            run(seed, fps, a.seconds, fails)
        for script in (kill_release, drop_after_flash):
            n = len(fails)
            run(0, fps, 3, fails, script)
            print("  directed %s @%d fps: %s" % (script.__name__, fps, "ok" if len(fails) == n else "FAILED"))
    for line in fails[:30]:
        print("FAIL", line)
    print("sim: %s" % ("ok" if not fails else "%d failures" % len(fails)))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
