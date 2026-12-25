#!/usr/bin/env python3
"""VJ toolbox for Magic Music Visuals: one project with an output/safety scene, a two-deck router with walls, a post
FX bus and one scene per look, driven by the Music X-Ray Globals (music_xray_example.py next to this script).

    python3 vj_toolbox_example.py OUT.magic [--size 1920x1080] [--fps 60] [--syphon VJ] [--audio-device NAME]
        [--audio-file WAV] [--probe PORT] [--with liquid,xray] [--media-video DIR] [--media-image DIR]
        [--midimix NAME] [--launchpad NAME] [--osc-in 8000] [--stage N]

Scenes (tab order; Magic outputs scene 0): Master (output, blackout, flash, dimmer), Router (deck A/B, crossfade,
walls), Post (SceneInput effect bus), Safe (cheap native look), content scenes (deck slots 1..8, 9.. with --with),
Probe (OSCSender per probed Global, --probe only). Playlist = Master only.

--stage N builds the plan's steps 1..N (1 Globals + placeholders, 2 Master, 3 Router, 4 native content, 5 native
post, 6 native walls, 7 SubHaze/StrobeBands/DrosteZoom, 8 TimeWall, 9 FFTCanyon, 10 Kleinian, 11 MIDI/OSC,
12 optional Liquid/X-Ray slots with --with). Shader sources: ../assets/isf/vj-toolbox-src/*.fs, copied to
../assets/isf/*.fs. Design, Globals and mapping: ../references/vj-toolbox.md.

Flash safety: every full-frame flash is drawn from FlashEnv, which restarts only when LastFlashT advances, and
LastFlashT advances at most once per 0.34 s. vj_toolbox_sim.py checks it.
"""
import argparse
import math
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILLS = os.path.abspath(os.path.join(HERE, "..", ".."))
SRC = os.path.join(HERE, "..", "assets", "isf", "vj-toolbox-src")
OUT_ISF = os.path.join(HERE, "..", "assets", "isf")
ASSETS = os.path.join(HERE, "..", "assets", "vj-toolbox")
LAST_STAGE = 12

OWN_SHADERS = ("SubHaze", "StrobeBands", "DrosteZoom", "TimeWall", "LedWall")
EXTERNAL_SHADERS = {"FFTCanyon": 9, "Kleinian": 10}
SLOTS = ["Safe", "Ring Tunnel", "Laser Fan", "Cube Field", "Kleinian", "FFT Canyon", "Type Slab", "Media Video",
         "Media Image"]
OPTIONAL = {"liquid": [("Liquid A", "A"), ("Liquid E", "E"), ("Liquid C", "C")],
            "xray": [("X-Ray Pulse", "XRayPulse"), ("X-Ray Terrain", "XRayTerrain")]}
DROP_LIST = (3, 2, 1, 5)          # AutoLook: slot per drop (and lift), in turn
PROBE = ["Fps", "Volume", "Bpm", "Phase", "Lock", "State", "FlashReq", "LastFlashT", "FlashLevel", "RollOn",
         "BandLevel", "BlackFade", "DeckA", "DeckB", "XfadeEff", "WallQ", "BarPulseT", "Safe"]

# ---- Globals (section 2 of the plan) -------------------------------------------------------------------------

BPM = "max(Bpm, 60)"
ST = lambda n: "abs(State - %d) < 0.5" % n


def follow(target, tau):
    """First-order follower towards `target` with time constant `tau` seconds (frame-rate independent)."""
    return "y + ((%s) - y)*(1 - exp(-Dt/(%s)))" % (target, tau)


def wrap(v, n):
    return "(%s) - %g*floor((%s)/%g)" % (v, n, v, n)


def clamp(v, lo=0, hi=1):
    """ExprTk's clamp takes (lo, x, hi); min/max says what it means."""
    return "min(max(%s, %g), %g)" % (v, lo, hi)


def hue_rgb(h, k):
    return clamp("abs(frac(%s + %s)*6 - 3) - 1" % (h, k))


# Manual controls (section 2.2). Stage 11 links them to MIDI/OSC; a few become combinations of raw per-pad Globals.
CONTROLS = [
    ("Master", 1), ("FlashCap", 0.8), ("StrobeRate", 1), ("StrobeKill", 0), ("StrobeWhite", 0), ("StrobePair", 0),
    ("StrobeRoll", 0), ("StrobeSlice", 0), ("FlashHit", 0), ("BlackT", 0), ("PreDropArm", 0), ("Safe", 0),
    ("AutoLook", 0), ("DeckAReq", 1), ("DeckBReq", 2), ("Xfade", 0), ("XfadeBeats", 4), ("XfadeGo", 0),
    ("QuantBar", 0), ("BarOffset", 0), ("WallReq", 0),
    ("FxDroste", 0), ("FxShock", 0), ("FxEdge", 0), ("FxTone", 0), ("FxBloom", 0), ("FxLed", 0),
    ("FxAutoDroste", 0), ("FxAutoShock", 0), ("FxAutoEdge", 0), ("FxAutoTone", 0), ("FxAutoBloom", 0), ("FxAutoLed", 0),
    ("FxAutoFlash", 0), ("FxMute1", 0), ("FxMute2", 0), ("FxMute3", 0), ("FxMute4", 0), ("FxMute5", 0), ("FxMute6", 0),
    ("KaleidoHit", 0), ("InvertHit", 0), ("FreezeHold", 0), ("StutterRate", 0), ("Density", 0.5), ("FlySpeed", 0.5),
    ("HueA", 0.0), ("HueB", 0.55), ("Genre", 0), ("WallParam", 0.5), ("VideoSpeed", 0.5), ("TextSize", 0.5),
    ("DrosteArms", 0), ("EdgeThresh", 0.1), ("ToneBias", 0.5), ("BloomBlur", 0.5), ("LedPitch", 0.5),
    ("ShockHaze", 0.5),
]

FX = ["Droste", "Shock", "Edge", "Tone", "Bloom", "Led"]          # fader / mute / rec arm order 1..6
# auto table per effect (section 3): value the drive is raised to when FxAuto<X> is on
FX_TABLE = {
    "Droste": "if (%s, Tension*0.8, if (%s, 0.4, 0))" % (ST(2), ST(4)),
    "Shock": "if (%s, 0.8, if (%s, 0.5, if (%s, 0.3, 0)))" % (ST(3), ST(2), ST(0)),
    "Edge": "if (%s, if (BarsSinceDrop < 4, 0, 0.6), 0.6)" % ST(3),
    "Tone": "if (%s, 1, if (%s, 0.3 + 0.7*Tension, if (%s, 0, 0.3)))" % (ST(3), ST(2), ST(4)),
    "Bloom": "if (%s, 0.5 + 0.5*max(DropFlash, Energy), if (%s, max(0.2, Tension), if (%s, 0.5, 0.2)))" % (ST(3), ST(2), ST(4)),
    "Led": "if (Genre < 0.5 and %s, 1, if (Genre < 0.5 and %s, 0.5, 0))" % (ST(3), ST(2)),
}


def flash_req():
    return ("if (StrobeKill < 0.5 and Safe < 0.5 and ("
            "(FlashWant > 0.5 and Lock >= 0.5 and BeatEdge > 0.5) or "
            "(FlashWant > 0.5 and Lock < 0.5 and KickPulse > 0.5) or "
            "(FxAutoFlash > 0.5 and DropPulse > 0.5) or "
            "FlashHitEdge > 0.5), 1, 0)")


def derived():
    """[(name, ExprTk expression)]: the toolbox's own Globals (calc + one Expression each, initial 0)."""
    sel = lambda req: "if ((QuantBar > 0.5 and BarPulseT > 0.5) or (QuantBar < 0.5 and BeatPulse > 0.5), %s, y)" % req
    drop_slot = "if (DropIdx < 0.5, %d, if (DropIdx < 1.5, %d, if (DropIdx < 2.5, %d, %d)))" % DROP_LIST
    hidden = lambda live: "if (abs(AutoSlot - %s) < 0.5, if (abs(%s - 1) < 0.5, 2, 1), AutoSlot)" % (live, live)
    to = lambda n: "(%s and abs(StateLag - %d) > 0.5)" % (ST(n), n)
    step = "Dt*%s/60/max(XfadeLen, 0.25)" % BPM
    d = [
        # clocks and pulses
        ("PhaseLag", "Phase"),
        ("BeatInBarT", wrap("BeatInBar - BarOffset", 4)),
        ("BeatInBarTLag", "BeatInBarT"),
        ("BarPulseT", "if (BeatInBarT < 0.5 and BeatInBarTLag > 2.5, 1, 0)"),
        ("BarEnv", "if (BarPulseT > 0.5, 1, y*exp(-Dt*%s/30))" % BPM),
        # invert pad: a held step whose starts are at least 0.34 s apart, so mashing it cannot flicker the frame
        ("InvOn", "if (InvertHit > 0.5, if (y > 0.5 or Time - InvT >= 0.34, 1, 0), 0)"),
        ("InvOnLag", "InvOn"),
        ("InvT", "if (InvOn > 0.5 and InvOnLag < 0.5, Time, y)"),
        ("BeatCount", "y + BeatPulse"),
        # slit-scan history: 15 steps per beat (2 beats in a breakdown), so 15 tiles span the wall's delay
        ("HistRate", "%s/4/if (%s, 2, 1)" % (BPM, ST(4))),
        ("HistHead", "if (floor(Time*HistRate) > floor(TimeLag*HistRate), %s, y)" % wrap("y + 1", 16)),
        ("WallFade", "if (BeatPulse > 0.5, 1, y*exp(-Dt/0.06))"),
        # flash gate (section 4)
        ("StrobeLead", "VisualLead + 3*Dt"),
        ("FlashDiv", "max(StrobeRate, 0.25) / pow(2, max(0, ceil(log(%s*max(StrobeRate, 0.25)/180)/log(2))))" % BPM),
        ("FlashPh", "frac((Phase + StrobeLead*%s/60) * FlashDiv)" % BPM),
        ("FlashPhLag", "FlashPh"),
        ("BeatEdge", "if (FlashPhLag - FlashPh > 0.5, 1, 0)"),
        ("FlashWant", "max(StrobeWhite, StrobePair)"),
        ("FlashHitLag", "FlashHit"),
        ("FlashHitEdge", "if (FlashHit > 0.5 and FlashHitLag < 0.5, 1, 0)"),
        ("FlashReq", flash_req()),
        ("LastFlashT", "if (FlashReq > 0.5 and Time - y >= 0.34, Time, y)"),
        ("LastFlashTLag", "LastFlashT"),
        ("FlashStart", "if (abs(LastFlashT - LastFlashTLag) > 0.001, 1, 0)"),
        # length latched at the start of each flash: a later DropFlash cannot re-brighten a decaying flash
        ("FlashLen", "if (FlashStart > 0.5, if (DropFlash > 0.5, 60/%s, %s), y)"
                     % (BPM, clamp("21/(%s*FlashDiv)" % BPM, 0.08, 0.25))),
        ("FlashEnv", "if (LastFlashT > 0, pow(%s, 2), 0)" % clamp("1 - (Time - LastFlashT)/max(FlashLen, 0.08)")),
        # a kill or Safe ends the running flash for good: releasing them cannot re-light it, only the next gated start
        ("FlashKill", "if (StrobeKill > 0.5 or Safe > 0.5, 1, if (FlashStart > 0.5, 0, y))"),
        ("FlashLevel", "FlashEnv * FlashCap * Master * (1 - StrobeKill) * (1 - FlashKill)"),
        ("FlashSide", "if (FlashStart > 0.5, 1 - y, y)"),
        ("SideMix", follow("FlashSide", 0.08)),
        # pair plates light up only on a gated flash start, so mashing the pad cannot flicker them
        ("PairTgt", "if (StrobePair < 0.5, 0, if (FlashStart > 0.5, 1, y))"),
        ("PairOn", follow("PairTgt", 0.05)),
        ("PairLevel", "PairOn * FlashCap * Master * (1 - StrobeKill) * (1 - FlashKill) * (1 - Safe)"),
        ("RollOn", "if (StrobeKill < 0.5 and Safe < 0.5 and (StrobeRoll > 0.5 or "
                   "(FxAutoFlash > 0.5 and %s and Tension > 0.3)), 1, 0)" % ST(2)),
        ("RollRate", "if (BeatPulse > 0.5, if (Tension > 0.8, 4, if (Tension > 0.55, 2, 1)), max(y, 1))"),
        ("RollArea", "if (%s/60*RollRate > 3, min(0.2, 0.6/(%s/60*RollRate)), 0.5)" % (BPM, BPM)),
        ("SliceIdx", "if (HatPulse > 0.5, %s, y)" % wrap("y + 1", 16)),
        ("BandsOn", "if (StrobeKill < 0.5 and Safe < 0.5 and (RollOn > 0.5 or StrobeSlice > 0.5), 1, 0)"),
        ("BandLevel", "FlashCap * Master * (1 - StrobeKill) * if (RollOn > 0.5, 1, Hat)"),
        # blackout (U1, T7)
        ("BlackGo", "if (BlackT > 0.5, 1, if (BeatPulse > 0.5, 0, y))"),
        ("BlackFade", clamp("y + if (BlackGo > 0.5, 1, -1)*Dt*%s/60" % BPM)),
        ("PreDropBlack", follow("if (PreDropArm > 0.5 and %s and BeatInBar > 2.5, 1, 0)" % ST(2), 0.03)),
        # decks, crossfade, walls (T1, T2)
        ("DeckAQ", sel("DeckAReq")),
        ("DeckBQ", sel("DeckBReq")),
        ("WallQ", sel("WallReq")),
        ("WallQLag", "WallQ"),
        ("WallAge", "if (abs(WallQ - WallQLag) > 0.5, 0, y + Dt)"),
        ("DropIdx", "if (DropPulse > 0.5 or LiftPulse > 0.5, %s, y)" % wrap("y + 1", 4)),
        ("AutoSlot", "if (DropPulse > 0.5 or LiftPulse > 0.5 or %s, %s, if (%s, 4, if (%s, 1, if (y < 0.5, 1, y))))"
                     % (to(2), drop_slot, to(4), to(0))),
        ("AutoCut", "if (AutoLook > 0.5 and DropPulse > 0.5, 1, if (XfadeStart > 0.5, 0, y))"),
        ("AutoGo", "if (AutoLook > 0.5 and (LiftPulse > 0.5 or %s or %s), 1, 0)" % (to(4), to(0))),
        ("LiveDeck", "if (XfadeEff > 0.999, 1, if (XfadeEff < 0.001, 0, y))"),
        # AutoLook: only the hidden deck takes AutoSlot, only while it is fully hidden, never the live deck's slot.
        # Without it a deck takes its request only when the quantised request changes, so switching AutoLook off
        # does not cut the visible deck off the beat grid
        ("DeckAQLag", "DeckAQ"),
        ("DeckBQLag", "DeckBQ"),
        ("DeckA", "if (AutoLook > 0.5, if (LiveDeck > 0.5 and XfadeRun < 0.5 and XfadeEff > 0.99, %s, y), "
                  "if (Time < 1 or abs(DeckAQ - DeckAQLag) > 0.5, DeckAQ, y))" % hidden("DeckB")),
        ("DeckB", "if (AutoLook > 0.5, if (LiveDeck < 0.5 and XfadeRun < 0.5 and XfadeEff < 0.01, %s, y), "
                  "if (Time < 1 or abs(DeckBQ - DeckBQLag) > 0.5, DeckBQ, y))" % hidden("DeckA")),
        ("XfadeArm", "if (XfadeGo > 0.5 or AutoGo > 0.5, 1, if (XfadeStart > 0.5, 0, y))"),
        ("XfadeStart", "if (XfadeRun < 0.5 and XfadeStart < 0.5 and Safe < 0.5 and "
                       "((XfadeArm > 0.5 and BarPulseT > 0.5) or AutoCut > 0.5), 1, 0)"),
        ("XfadeLen", "if (XfadeStart > 0.5, if (AutoCut > 0.5, 0, XfadeBeats), y)"),
        ("XfadeTgt", "if (XfadeStart > 0.5, if (XfadeEff < 0.5, 1, 0), y)"),
        ("XfadeRun", "if (XfadeStart > 0.5, 1, if (XfadeRun > 0.5 and abs(XfadeAuto - XfadeTgt) < 0.0001, 0, y))"),
        ("XfadeAuto", "if (XfadeRun > 0.5, if (XfadeLen < 0.5, XfadeTgt, if (XfadeTgt > 0.5, min(1, y + %s), max(0, y - %s))), "
                      "XfadeEff)" % (step, step)),
        ("XfadeLag", "Xfade"),
        # after an auto fade the fader takes over again only when it moves (no jump back)
        ("XfadeHold", "if (XfadeRun > 0.5, 1, if (abs(Xfade - XfadeLag) > 0.01, 0, y))"),
        ("XfadeEff", "if (Safe > 0.5, y, %s)" % clamp("if (XfadeRun > 0.5 or XfadeHold > 0.5, XfadeAuto, Xfade)")),
        # Globals read the previous frame: XfadeShow holds XfadeEff of 2 frames ago, the power reads 1 to 3 frames
        # ago, so a deck powers on one frame before the Mix shows it (live: the first frame after power-on is black)
        # and stays on while the Mix still shows it after a cut away
        ("XfadeShow1", "XfadeEff"),
        ("XfadeShow", "XfadeShow1"),
        ("DeckAPower", "if (min(XfadeEff, XfadeShow1, XfadeShow) < 0.99 or (AutoLook > 0.5 and %s and LiveDeck > 0.5), 1, 0)" % ST(2)),
        ("DeckBPower", "if (max(XfadeEff, XfadeShow1, XfadeShow) > 0.01 or (AutoLook > 0.5 and %s and LiveDeck < 0.5), 1, 0)" % ST(2)),
        ("DeckALag", "DeckA"),
        ("DeckBLag", "DeckB"),
        # restarts only when a deck switches to the canyon, not on the other deck's changes
        ("CanyonAge", "if ((abs(DeckA - {c}) < 0.5 and abs(DeckALag - {c}) > 0.5) or "
                      "(abs(DeckB - {c}) < 0.5 and abs(DeckBLag - {c}) > 0.5), 0, y + Dt)".format(c=SLOTS.index("FFT Canyon"))),
        # effect drives (section 3)
    ]
    for k, fx in enumerate(FX):
        auto = "max(Fx%s, %s)" % (fx, FX_TABLE[fx])
        if fx == "Droste":                      # drop: 0 for the first bar, then manual
            auto = "if (%s and BarsSinceDrop < 1, 0, %s)" % (ST(3), auto)
        d.append(("Fx%sDrive" % fx, "if (Safe > 0.5, 0, if (FxAuto%s > 0.5, %s, Fx%s))" % (fx, auto, fx)))
    d += [
        ("ToneMode", "if (BarPulseT > 0.5, if (%s and StateBars >= 4, 2, 3), if (y < 0.5, 3, y))" % ST(2)),
        ("PalHA", follow("if (Genre > 0.5, HueA, 0)", 0.6)),
        ("PalHB", follow("if (Genre > 0.5, HueB, 0)", 0.6)),
        ("PalSB", follow("if (Genre > 0.5, 1, 0)", 0.6)),
    ]
    for c, k in zip("RGB", ("0", "2/3", "1/3")):
        d.append(("PalA" + c, hue_rgb("PalHA", k)))
    for c, k in zip("RGB", ("0", "2/3", "1/3")):
        d.append(("PalB" + c, "1 - PalSB*(1 - %s)" % hue_rgb("PalHB", k)))
    d += [
        ("FlyPos", wrap("y + Dt*%s/60*(0.5 + FlySpeed)*if (%s, 0.5, if (%s, 0.25, 1))" % (BPM, ST(0), ST(4)), 2500)),
        ("ConveyorPos", wrap("y + Dt*%s/60*(1 - 0.8*Snare)*(0.25 + WallParam)*if (Genre < 0.5, 0.5, 1)"
                             "*if (%s, 1 + Tension, if (%s, 0.25, 1))" % (BPM, ST(2), ST(4)), 2)),
        ("FanPos", wrap("y + Dt*%s/60/if (Genre < 0.5, 8, 4)" % BPM, 1)),
        ("FanBeams", "if (%s, 2, if (%s, 4, if (%s, round(8 + Tension*16), 24)))" % (ST(4), ST(0), ST(2))),
        ("FanSpread", "if (%s, 0.08, if (%s, 0.1, if (%s, 0.1 + 0.25*Tension, 0.35 + 0.1*Burst)))" % (ST(4), ST(0), ST(2))),
        ("Burst", follow("DropFlash + 0.5*LiftFlash", 0.25)),
        ("Drain", "y + (if (%s, 1, 0) - y)*(1 - exp(-Dt*%s/60/if (%s, 8, 4)))" % (ST(4), BPM, ST(4))),
        ("DrostePos", wrap("y + Dt*%s/240*if (%s, 2, if (%s, 0.5, 1))" % (BPM, ST(2), ST(4)), 1)),
        ("StutterStep", "if (abs(floor(Phase*StutterRate) - floor(PhaseLag*StutterRate)) > 0.5, 1, 0)"),
        ("FreezeGate", "if (DropPulse > 0.5, 0, if (FreezeHold > 0.5 or StutterRate > 0.5, 1, if (BeatPulse > 0.5, 0, y)))"),
        ("FreezeVal", "if (FreezeGate > 0.5, if (StutterRate > 0.5 and StutterStep > 0.5, 0, 1), 0)"),
        ("TypeInv", follow("if (DropFlash > 0.5, 1, 0)", 0.08)),
        ("WordIdx", "if (BarPulseT > 0.5, %s, y)" % wrap("y + 1", 16)),
        ("CanyonLift", follow("DropFlash", 0.5)),
        # shock ring radius: back to 0 on each kick, crosses the frame in half a beat (Shockwave Pulse ignores a linked Pulse)
        ("ShockPos", "if (KickPulse > 0.5, 0, min(1, y + Dt*2*%s/60))" % BPM),
    ]
    return d


def add_toolbox_globals(b):
    """Controls (manual) and derived Globals. Needs the X-Ray bank first (music_xray_example.add_globals)."""
    for name, v in CONTROLS:
        b.glob(name, v)
    for name, expr in derived():
        b.glob(name, 0, "calc", [("Expression", expr)])
    b.glob("Fps", 0, "internal:Graphics FPS")
    return b


# ---- assets ----------------------------------------------------------------------------------------------------

def ring_obj(segments=96, r_in=0.92, r_out=1.0):
    """Thin flat annulus in the XY plane, both faces (no culling surprises)."""
    v, f = [], []
    for i in range(segments):
        a = 2 * math.pi * i / segments
        v += [(r_in * math.cos(a), r_in * math.sin(a)), (r_out * math.cos(a), r_out * math.sin(a))]
    for i in range(segments):
        a, b_, c, d = 2 * i + 1, 2 * i + 2, (2 * i + 2) % (2 * segments) + 1, (2 * i + 3) % (2 * segments) + 1
        f += [(a, b_, d, c, 1), (a, c, d, b_, 2)]
    lines = ["# ring.obj: flat annulus, inner radius %g, outer %g (generated by vj_toolbox_example.py)" % (r_in, r_out)]
    lines += ["v %.6f %.6f 0" % p for p in v] + ["vn 0 0 1", "vn 0 0 -1"]
    lines += ["f %d//%d %d//%d %d//%d %d//%d" % (q[0], q[4], q[1], q[4], q[2], q[4], q[3], q[4]) for q in f]
    return "\n".join(lines) + "\n"


def cube_obj():
    """Unit cube centred at the origin, one normal per face."""
    v = [(x, y, z) for x in (-0.5, 0.5) for y in (-0.5, 0.5) for z in (-0.5, 0.5)]
    idx = {p: i + 1 for i, p in enumerate(v)}
    faces = []
    for axis in range(3):
        for s in (-0.5, 0.5):
            quad = [p for p in v if p[axis] == s]
            o = [a for a in range(3) if a != axis]
            quad.sort(key=lambda p: math.atan2(p[o[1]], p[o[0]]))
            n = [0, 0, 0]
            n[axis] = 1 if s > 0 else -1
            e1 = [quad[1][i] - quad[0][i] for i in range(3)]
            e2 = [quad[2][i] - quad[0][i] for i in range(3)]
            cross = [e1[1] * e2[2] - e1[2] * e2[1], e1[2] * e2[0] - e1[0] * e2[2], e1[0] * e2[1] - e1[1] * e2[0]]
            if sum(c * k for c, k in zip(cross, n)) < 0:      # counter-clockwise seen from outside
                quad.reverse()
            faces.append((quad, n))
    lines = ["# cube.obj: unit cube (generated by vj_toolbox_example.py)"]
    lines += ["v %g %g %g" % p for p in v] + ["vn %d %d %d" % tuple(n) for _, n in faces]
    lines += ["f " + " ".join("%d//%d" % (idx[p], k + 1) for p in q) for k, (q, _) in enumerate(faces)]
    return "\n".join(lines) + "\n"


WORDS = ["BASS", "DROP", "PULSE", "LOUD", "NOISE", "LIGHT", "SOUND", "BREAK", "SIGNAL", "WAVE", "FLOOR", "NIGHT",
         "MOVE", "HEAT", "ECHO", "RAVE"]


def write_assets():
    """ring.obj, cube.obj, words.txt in assets/vj-toolbox (deterministic; rewritten only when they differ)."""
    os.makedirs(ASSETS, exist_ok=True)
    out = {}
    for name, text in (("ring.obj", ring_obj()), ("cube.obj", cube_obj()), ("words.txt", "\n".join(WORDS) + "\n")):
        path = os.path.join(ASSETS, name)
        old = open(path).read() if os.path.exists(path) else None
        if old != text:
            with open(path, "w") as fh:
                fh.write(text)
        out[name] = os.path.abspath(path)
    return out


def assemble_shaders(names=OWN_SHADERS):
    """vj-toolbox-src/<name>.fs -> assets/isf/<name>.fs (plain copy: these shaders need no generated code)."""
    out = {}
    for name in names:
        src = os.path.join(SRC, name + ".fs")
        dst = os.path.join(OUT_ISF, name + ".fs")
        if not os.path.exists(src):
            raise FileNotFoundError("missing shader source %s" % src)
        if not os.path.exists(dst) or open(src).read() != open(dst).read():
            shutil.copyfile(src, dst)
        out[name] = os.path.abspath(dst)
    return out


# ---- param helpers ---------------------------------------------------------------------------------------------

def G(name, expr=None, mods=()):
    """Param linked to a Global, optionally through an Expression (x = the Global)."""
    ms = list(mods) + ([("Expression", expr)] if expr else [])
    return ("global:" + name, ms, 0)


def IT(expr):
    """Param linked to the Iterator's iteration number (x), through an Expression."""
    return ("internal:Iteration #", [("Expression", expr)], 0)


def bypass_below(drive, mute=None):
    """Bypass at drive < 0.01, or when the mute Global is on."""
    cond = "x < 0.01" + (" or %s > 0.5" % mute if mute else "")
    return ("global:" + drive, [("Expression", "if (%s, 1, 0)" % cond)])


def pal(prefix, which, expr=None):
    """{'<prefix> R': PalXR, ...} colour params from a palette Global set (A or B)."""
    return {"%s %s" % (prefix, c): G("Pal%s%s" % (which, c), expr) for c in "RGB"}


def placeholder(s, r, g, b_):
    s.output(s.node("Solid Color", {"Color R": r, "Color G": g, "Color B": b_}))


# ---- scenes ----------------------------------------------------------------------------------------------------

def ring_chain(s, ring, count, color, msaa, scale_expr):
    """Model ring -> colour -> radius -> spin -> depth position -> Iterator -> DepthTest (-> Antialias)."""
    model = s.node("Model", {"File": ring, "Colorize": 1, "3-Light": 0})
    col = s.node("ColorRGB", dict(color, Additive=0), inputs=[model])
    sc = s.node("Scale", {"X": scale_expr, "X For All": 1}, inputs=[col])
    rot = s.node("RotateAxis", {"Axis": "Z-Axis", "Angle": IT("x*0.02 + Time*0.01")}, inputs=[sc])
    tr = s.node("Translate", {"Z": IT("-x*0.6 + frac(FlyPos)*0.6")}, inputs=[rot])
    it = s.node("Iterator", {"Iterations": count}, inputs=[tr])
    out = s.node("DepthTest", {}, inputs=[it])
    if msaa:
        out = s.node("Antialias", {"Quality": 2}, inputs=[out])      # 2 = MSAA 4x (option index, see reference)
    return out


def fill_safe(s, stage, assets):
    if stage < 4:
        return placeholder(s, 0.1, 0.1, 0.3)
    n = 12
    gray = {c: IT("1 - x/%d" % n) for c in ("Red", "Green", "Blue")}
    out = ring_chain(s, assets["ring.obj"], n, gray, False, 1)
    duo = s.node("Duotone", dict({"Threshold": 0.3, "Softness": 0.3, "DarkColor R": 0, "DarkColor G": 0,
                                  "DarkColor B": 0}, **pal("BrightColor", "A")), inputs=[out])
    s.output(duo)


def fill_ring_tunnel(s, stage, assets):
    if stage < 4:
        return placeholder(s, 0.3, 0.0, 0.0)
    count = "16 + Density*24"
    bright = "(1 - x/(%s))*(0.55 + 0.45*Kick)*if (%s, 0.6, 1)" % (count, ST(0))
    color = {"Red": IT("PalAR*" + bright), "Green": IT("PalAG*" + bright), "Blue": IT("PalAB*" + bright)}
    radius = G("Tension", "(1 - 0.4*x)*(1 + 0.2*Burst)")
    out = ring_chain(s, assets["ring.obj"], G("Density", "round(16 + x*24)"), color, True, radius)
    dot = s.node("Polygon", {"Sides": 12})
    dsc = s.node("Scale", {"X": 0.01, "X For All": 1}, inputs=[dot])
    dust = s.node("Starfield", {"Speed": G("Energy", "(0.3 + x*2)*if (%s, 0.25, 1)" % ST(4)), "Stars/sec": 40,
                                "Size": 1}, inputs=[dsc])
    s.output(out, dust)


def fill_laser_fan(s, stage, assets):
    if stage < 4:
        return placeholder(s, 0.0, 0.3, 0.0)
    poly = s.node("Polygon", {"Sides": 4})
    sc = s.node("Scale", {"X": 0.006, "Y": 3}, inputs=[poly])
    col = s.node("ColorHSB", {"Hue": IT("frac(PalHA + x*0.01)"), "Saturation": G("Genre", "0.3 + 0.7*x"),
                              "Brightness": G("Kick", "(0.4 + x*0.6)*if (%s, 0.5, 1)" % ST(4)), "Additive": 1},
                 inputs=[sc])
    ang = IT("(x/max(FanBeams - 1, 1) - 0.5)*FanSpread + 0.06*sin(2*pi*FanPos) + 0.003*Hat*sin(x*7)")
    rot = s.node("RotateAxis", {"Axis": "Z-Axis", "Angle": ang}, inputs=[col])
    it = s.node("Iterator", {"Iterations": G("FanBeams")}, inputs=[rot])
    tr = s.node("Translate", {"Y": -1}, inputs=[it])
    s.output(s.node("Glow-Fast", {"Intensity": G("Energy", "0.6 + 0.6*x"), "BlurAmount": 8}, inputs=[tr]))


def fill_cube_field(s, stage, assets):
    if stage < 4:
        return placeholder(s, 0.0, 0.0, 0.3)
    model = s.node("Model", {"File": assets["cube.obj"], "Colorize": 1, "3-Light": 1,
                             "L. Intensity": G("Energy", "0.4 + x"), "Wireframe": G("State", "if (abs(x - 4) < 0.5, 1, 0)")})
    col = s.node("ColorHSB", {"Hue": G("PalHA"), "Saturation": G("Genre", "0.2 + 0.8*x"),
                              "Brightness": G("State", "if (abs(x) < 0.5, 0.5, 1)"), "Additive": 0}, inputs=[model])
    sc = s.node("Scale", {"X": G("Kick", "0.12 + x*0.05"), "X For All": 1}, inputs=[col])
    rot = s.node("RotateAxis", {"Axis": "Y-Axis", "Angle": IT("x*0.1 + Time*0.05")}, inputs=[sc])
    spread = [("RandomTrigger", 0.5), ("Scale", 2), ("Offset", -1)]
    pos = lambda k: ("internal:Iteration #", spread + [("Expression", "x*%g*(1 + 2*Burst)*(1 - 0.3*Tension)" % k)], 0)
    tr = s.node("Translate", {"X": pos(2.2), "Y": pos(1.3), "Z": pos(1.5)}, inputs=[rot])
    it = s.node("Iterator", {"Iterations": G("Density", "if (%s, 12, round(32 + x*32))" % ST(0))}, inputs=[tr])
    tilt = s.node("RotateAxis", {"Axis": "X-Axis", "Angle": 0.05}, inputs=[it])
    orbit = s.node("RotateAxis", {"Axis": "Y-Axis", "Angle": G("FlyPos", "x*0.02")}, inputs=[tilt])
    dt = s.node("DepthTest", {}, inputs=[orbit])
    s.output(s.node("Antialias", {"Quality": 2}, inputs=[dt]))


def fill_type_slab(s, stage, assets):
    if stage < 4:
        return placeholder(s, 0.3, 0.3, 0.0)
    n = len(WORDS)
    rows = "if (%s or %s, 1, if (%s, 3 + round(2*Tension), 5))" % (ST(0), ST(4), ST(2))
    # TextFile's default Size 2.5 draws letters about 2 % of the frame high (live: the slab looked black); 16 fills a row
    txt = s.node("TextFile", {"File": assets["words.txt"], "Font": "Impact", "Size": 16,
                              "Line #": IT(wrap("WordIdx + x*3", n))})
    sc = s.node("Scale", {"X": G("TextSize", "(0.3 + x)*(1 + Kick*0.04)"), "X For All": 1}, inputs=[txt])
    tr = s.node("Translate", {"Y": IT("x*0.4 - 0.4*(%s - 1)/2" % rows)}, inputs=[sc])
    it = s.node("Iterator", {"Iterations": G("State", rows.replace("State", "x"))}, inputs=[tr])
    dss = s.node("Dual Side Scroller And Flip", {"Slidetop": G("ConveyorPos"), "Slidebot": G("ConveyorPos", "2 - x"),
                                                 "MirrorHorizontaltop": 0, "MirrorVerticaltop": 0,
                                                 "MirrorHorizontalbot": 0, "MirrorVerticalbot": 0}, inputs=[it])
    vals = {"Threshold": 0.4, "Softness": 0.1}
    for c in "RGB":
        vals["BrightColor " + c] = G("TypeInv", "Pal%s%s*(1 - x)" % ("A", c))
        vals["DarkColor " + c] = G("TypeInv", "Pal%s%s*x" % ("A", c))
    s.output(s.node("Duotone", vals, inputs=[dss]))


def fill_media(s, stage, kind, folder):
    if stage < 4:
        return placeholder(s, 0.2, 0.2, 0.2)
    black = s.node("Solid Color", {"Color R": 0, "Color G": 0, "Color B": 0})
    f = os.path.abspath(folder) if folder else ""
    if kind == "video":
        goto = G("BarPulseT", "if (x > 0.5 and StateBars - 8*floor(StateBars/8) < 0.5, 1, 0)")
        media = s.node("VideoFolder", {"Folder": f, "Cache": 1, "Goto Next": goto, "Speed": G("VideoSpeed", "x*2")})
    else:
        media = s.node("JpegFolder", {"Folder": f, "Cache": 1, "Index": ("global:BarPulseT", [("Trigger", 0.5)], 0)})
    s.output(media, black)


def isf_inputs(path, m):
    with open(path, encoding="utf-8") as fh:
        return m.isf_params(fh.read())


# Plan section 6 input names -> links. Colour inputs (any 'X R/G/B' group) take palette A, then B.
EXTERNAL_LINKS = {
    "FFTCanyon": {"FFT": "layer:Source 0", "Tick": G("TerrainTick"), "Fly": G("FlyPos"),
                  "Cam Height": G("Tension", "0.5 - 0.2*x"), "Lift": G("CanyonLift"), "Gain": G("Gain"),
                  "Sub": G("SubFast"), "Kick": G("Kick"), "State": G("State"),
                  "Fog": G("State", "if (abs(x - 4) < 0.5, 0.8, 0.3)"), "Age": G("CanyonAge")},
    "Kleinian": {"Fly": G("FlyPos"), "Fold": G("Tension", "x"), "Glow": G("Energy"), "Sparkle": G("Hat"),
                 "Fog": G("SubFast"), "Exposure": G("State", "if (abs(x) < 0.5, 0.7, 1)")},
}


def fill_external(s, stage, name, m, log):
    need = EXTERNAL_SHADERS[name]
    path = os.path.join(OUT_ISF, name + ".fs")
    if os.path.exists(os.path.join(SRC, name + ".fs")):
        path = assemble_shaders((name,))[name]
    if stage < need:
        return placeholder(s, 0.15, 0.0, 0.15)
    if not os.path.exists(path):
        log.append("stage %d: %s not found at assets/isf/%s.fs, slot keeps a placeholder" % (need, name, name))
        return placeholder(s, 0.15, 0.0, 0.15)
    declared = isf_inputs(path, m)
    links = {k: v for k, v in EXTERNAL_LINKS[name].items() if k in declared}
    missing = sorted(set(EXTERNAL_LINKS[name]) - set(declared))
    if missing:
        log.append("stage %d: %s has no input %s (left at its default)" % (need, name, ", ".join(missing)))
    colors = [c for c in dict.fromkeys(p[:-2] for p in declared if p.endswith(" R") and p[:-2] + " B" in declared)]
    for c, which in zip(colors, "AB"):
        links.update(pal(c, which))
    s.output(s.node(name, links, isf=path))


def fill_optional(s, key, look):
    import music_xray_example as xray
    if key == "liquid":
        import liquid_example as liquid
        live = lambda band, expr: ("audio:Source 0:Freq. Range:" + band, [("Expression", expr), ("Clamp", 1)], 0)
        vals = {"Kick": live("80-320 Hz", "max(x*Gain*4, y*exp(-Dt/0.12))"),
                "Snare": live("1.2k-5k Hz", "max(clamp((x*Gain*4 - SnareAvg*1.1)*8, 0, 1), y*exp(-Dt/0.1))"),
                "Hat": live("5k-20k Hz", "max(clamp((x*Gain*4 - HatAvg*1.1)*8, 0, 1), y*exp(-Dt/0.05))"),
                "Bass": live("20-80 Hz", "y + (min(1, x*Gain*4) - y)*(1 - exp(-Dt/0.06))"),
                "Energy": G("Energy"), "Drop": G("DropFlash"), "Tension": G("Tension"), "Phase": G("Phase")}
        s.output(s.node("Liquid" + look, vals, isf=liquid.assemble(look)))
    else:
        paths = xray.assemble_shaders()
        vals = xray.link(xray.PULSE if look == "XRayPulse" else xray.TERRAIN)
        if look == "XRayTerrain":
            vals.update({"Source": "layer:Source 0", "Gain": 0.5})
        else:                       # the recipe's live audio links, kept on Globals here (one hop is fine for a deck slot)
            vals.update({"KickLive": G("Kick"), "SnareLive": G("Snare"), "HatLive": G("Hat")})
        s.output(s.node(look, vals, isf=paths[look]))


def build_router(r, stage, decks, isf):
    if stage < 3:
        return placeholder(r, 0.0, 0.2, 0.2)
    n = len(decks)
    pick = "min(max(round(x), 0), %d)" % (n - 1)
    # the Lag Globals switch one frame late, on the same frame CanyonAge restarts (else one unfaded frame)
    deck_a = r.node("InputSelector", {"Input #": G("DeckALag", pick)}, inputs=[r.scene_module(s) for s in decks],
                    power=("global:DeckAPower", [("Threshold", 0.5)]))
    deck_b = r.node("InputSelector", {"Input #": G("DeckBLag", pick)}, inputs=[r.scene_module(s) for s in decks],
                    power=("global:DeckBPower", [("Threshold", 0.5)]))
    mix = r.node("Mix", {"Amount": G("XfadeShow")}, inputs=[deck_b, deck_a])    # Amount 0 shows the second input
    walls = [mix]
    if stage >= 6:
        conveyor = r.node("Dual Side Scroller And Flip", {"Slidetop": G("ConveyorPos"), "Slidebot": G("ConveyorPos", "2 - x"),
                                                          "MirrorHorizontaltop": 1, "MirrorHorizontalbot": 1,
                                                          "MirrorVerticaltop": 0, "MirrorVerticalbot": 0}, inputs=[mix])
        if stage >= 8:
            echo = r.node("TimeWall", timewall_vals(1), inputs=[mix], isf=isf["TimeWall"])
            slit = r.node("TimeWall", timewall_vals(0), inputs=[mix], isf=isf["TimeWall"])
        else:
            echo = r.node("MultiFrame 3x3", {"Lag": 1}, inputs=[mix])
            slit = r.node("Mirror", {}, inputs=[mix], bypass=1)       # pass-through until TimeWall (stage 8)
        mirror = r.node("Mirror", {"Horizontal": 1, "Vertical": 0}, inputs=[mix])
        kt = r.node("Kaleidoscope Tile", {"Sides": G("Genre", "if (x > 0.5, 4, 2)"), "Rotation": G("FanPos", "x*0.25")},
                    inputs=[mirror])
        walls += [conveyor, echo, slit, kt]
    ws = r.node("InputSelector", {"Input #": G("WallQ", "min(max(round(x), 0), %d)" % (len(walls) - 1))}, inputs=walls)
    r.output(ws)


def timewall_vals(mode):
    v = {"Mode": mode, "Ripple": G("Kick", "1 - x"), "Ripple Amt": G("Kick", "2*x"), "Fade": G("WallFade")}
    if mode == 0:
        depth = "if (%s, 1, if (%s, 0.25 + 0.75*x, if (%s, 0.25 + 0.75*WallParam, 0.25)))" % (ST(3), ST(2), ST(4))
        v.update({"Depth": G("Tension", depth), "Head": G("HistHead"), "Age": G("WallAge", "x*HistRate")})
    else:
        v.update({"Head": G("BeatCount", wrap("x", 16)), "Age": G("WallAge", "x*%s/60" % BPM)})
    return v


def build_post(p, stage, isf):
    si = p.scene_input()
    if stage < 5:
        return p.output(si)
    cur = si
    chain = lambda plugin, vals, bypass, **kw: p.node(plugin, vals, inputs=[cur], bypass=bypass, **kw)
    # geometry: F7 Droste (W4), P5 kaleido pad
    if stage >= 7:
        cur = chain("DrosteZoom", {"Amount": G("FxDrosteDrive"), "Pos": G("DrostePos"), "Square": G("DrosteArms"),
                                   "Arms": 0, "Ratio": 2}, bypass_below("FxDrosteDrive", "FxMute1"), isf=isf["DrosteZoom"])
    cur = chain("Kaleidoscope", {"Iterations": G("Genre", "if (x > 0.5, 8, 6)"), "Rotation": G("Phase", "x/16")},
                ("global:KaleidoHit", [("Expression", "if (x < 0.5, 1, 0)")]))
    # distort: P4 shock ring + sub-bass haze
    cur = chain("Shockwave", {"Position": G("ShockPos"), "Magnitude": G("FxShockDrive", "x*0.08*min(1, 2*(1 - ShockHaze))")},
                bypass_below("FxShockDrive", "FxMute2"))
    if stage >= 7:
        cur = chain("SubHaze", {"Amount": G("FxShockDrive", "x*SubFast*min(1, 2*ShockHaze)"), "Scale": 9, "Rise": 0.3},
                    bypass_below("FxShockDrive", "FxMute2"), isf=isf["SubHaze"])
    # line: P10 edges, bar invert (a full-frame luminance step: scaled by FlashCap, blocked by StrobeKill)
    edges = chain("Edges", {"Intensity": G("FxEdgeDrive", "x*50*(1 + 0.2*Snare)"), "Threshold": G("EdgeThresh"),
                            "Sobel": 1, "Opaque": 1}, bypass_below("FxEdgeDrive", "FxMute3"))
    amount = "max(x, InvOn)*FxEdgeDrive*FlashCap*(1 - StrobeKill)"
    inv = p.node("Color Invert", {}, inputs=[edges],
                 bypass=("global:BarEnv", [("Expression", "if (%s < 0.01 or FxMute3 > 0.5, 1, 0)" % amount)]))
    # Mix shows its first input at Amount 1 and its second at Amount 0
    cur = p.node("Mix", {"Amount": G("BarEnv", amount)}, inputs=[inv, edges], bypass=bypass_below("FxEdgeDrive", "FxMute3"))
    # tone: T6 drain, P7 trio / duo
    cur = chain("Color Controls", {"Saturation": G("Drain", "1 - x")}, bypass_below("Drain"))
    trio = {"DarkColor R": 0, "DarkColor G": 0, "DarkColor B": 0}
    trio.update(pal("MidColor", "A"))
    trio.update(pal("BrightColor", "B"))
    cur = chain("Trio Tone", trio, ("global:FxToneDrive", [("Expression", "if (x < 0.01 or FxMute4 > 0.5 or abs(ToneMode - 3) > 0.5, 1, 0)")]))
    duo = {"Threshold": G("ToneBias", "0.5 + (x - 0.5)*0.5 - 0.15*Kick"), "Softness": G("FxToneDrive", "1 - x"),
           "DarkColor R": 0, "DarkColor G": 0, "DarkColor B": 0}
    for c in "RGB":
        duo["BrightColor " + c] = G("Genre", "if (x > 0.5, PalB%s, PalA%s)" % (c, c))
    cur = chain("Duotone", duo, ("global:FxToneDrive", [("Expression", "if (x < 0.01 or FxMute4 > 0.5 or abs(ToneMode - 2) > 0.5, 1, 0)")]))
    # light: P6 bloom (cap 0.8)
    cur = chain("Bloom", {"BlurAmount": G("BloomBlur", "6 + x*6"),
                          "Intensity": G("FxBloomDrive", "min(0.8, x*(0.3 + 0.5*Energy + 0.2*Kick) + 0.3*DropFlash)")},
                bypass_below("FxBloomDrive", "FxMute5"))
    # texture: W9 LED batten (Dot Screen's grid does not follow the Pixelate cells, so stage 7+ uses LedWall)
    if stage >= 7:
        cur = chain("LedWall", {"Amount": G("FxLedDrive"), "Pitch": G("LedPitch", "(20 + 60*x)*(1 + Tension)"),
                                "Dot": 0.8, "Gap": 0.15, "Glow": 0.3, "Batten": 0},
                    bypass_below("FxLedDrive", "FxMute6"), isf=isf["LedWall"])
    else:
        cur = chain("Pixelate", {"Amount": G("LedPitch", "(0.01 + 0.04*x)*(1 - 0.5*Tension)")}, bypass_below("FxLedDrive", "FxMute6"))
        cur = chain("Dot Screen", {"Scale": 1, "Sharpness": 1, "Colorize": 1}, bypass_below("FxLedDrive", "FxMute6"))
    cur = chain("Glow-Fast", {"Intensity": G("FxLedDrive", "x*(0.4 + Kick*0.4)"), "BlurAmount": 6}, bypass_below("FxLedDrive", "FxMute6"))
    # hold: U6 freeze / stutter (strobe and blackout sit above it in Master)
    cur = chain("Freeze Frame", {"Freeze": G("FreezeVal")}, ("global:FreezeGate", [("Expression", "if (x < 0.5, 1, 0)")]))
    p.output(cur)


def plate(s, rgb, alpha, power, sx=1.78):
    """Full-frame geometry plate: Polygon -> Scale -> ColorRGB (Additive 0, so alpha blends over lower pins)."""
    poly = s.node("Polygon", {"Sides": 4})
    sc = s.node("Scale", {"X": sx, "Y": 1}, inputs=[poly])
    vals = {"Red": rgb[0], "Green": rgb[1], "Blue": rgb[2], "Alpha": alpha, "Additive": 0}
    return s.node("ColorRGB", vals, inputs=[sc], power=power)


def build_master(ms, stage, post_mod, safe_mod, isf):
    """Root pins front to back: 0 instant black (MIDI), 1 instant black (OSC), 2 fade black, 3 white flash,
    4 pair plates, 5 StrobeBands, 6 selector + dimmer. -> {pin name: node}"""
    if stage < 2:
        ms.output(post_mod)
        return {}
    nodes = {}
    nodes["black_midi"] = ms.node("Solid Color", {"Color R": 0, "Color G": 0, "Color B": 0}, power=0)
    nodes["black_osc"] = ms.node("Solid Color", {"Color R": 0, "Color G": 0, "Color B": 0},
                                 power=("osc:/vj/blackout", [("Threshold", 0.5)]))
    nodes["black_fade"] = plate(ms, (0, 0, 0), G("BlackFade", "max(x, PreDropBlack)"),
                                ("global:BlackFade", [("Expression", "if (max(x, PreDropBlack) > 0.005, 1, 0)")]))
    white = [G("PalB%s" % c, "if (Genre > 0.5, 0.5 + 0.5*x, 1)") for c in "RGB"]
    nodes["white"] = plate(ms, white, G("FlashLevel"), ("global:FlashLevel", [("Threshold", 0.005)]))
    # pair plates: one Iterator draws the left (iteration 0) and right (1) half; colours swap through SideMix
    poly = ms.node("Polygon", {"Sides": 4})
    sc = ms.node("Scale", {"X": 0.89, "Y": 1}, inputs=[poly])
    side = "if (x < 0.5, 1 - SideMix, SideMix)"
    col = ms.node("ColorRGB", {"Red": IT("PalAR*" + side), "Green": IT("PalAG*" + side), "Blue": IT("PalAB*" + side),
                               "Alpha": G("PairLevel"), "Additive": 0}, inputs=[sc])
    tr = ms.node("Translate", {"X": IT("x*1.78 - 0.89")}, inputs=[col])
    nodes["pair"] = ms.node("Iterator", {"Iterations": 2}, inputs=[tr], power=("global:PairLevel", [("Threshold", 0.005)]))
    if stage >= 7:
        bands = {"Mode": G("RollOn", "if (x > 0.5, 0, 1)"), "Phase": G("Phase"), "Lead": G("StrobeLead", "x*%s/60" % BPM),
                 "Rate": G("RollRate"), "Bands": G("RollRate", "2*x"), "Area": G("RollArea"), "Slice": G("SliceIdx"),
                 "Level": G("BandLevel"), "Vertical": G("Genre"), "Bpm": G("Bpm")}
        bands.update({"Color %s" % c: G("PalB%s" % c, "0.5 + 0.5*x") for c in "RGB"})     # never saturated
        nodes["bands"] = ms.node("StrobeBands", bands, isf=isf["StrobeBands"], power=("global:BandsOn", [("Threshold", 0.5)]))
    else:
        nodes["bands"] = ms.node("Solid Color", {"Color R": 0, "Color G": 0, "Color B": 0, "Color A": 0}, power=0)
    sel = ms.node("InputSelector", {"Input #": G("Safe", "if (x > 0.5, 1, 0)")}, inputs=[post_mod, safe_mod])
    nodes["dimmer"] = ms.node("ColorHSB", {"Saturation": 0, "Brightness": G("Master")}, inputs=[sel])
    ms.output(*[nodes[k] for k in ("black_midi", "black_osc", "black_fade", "white", "pair", "bands", "dimmer")])
    return nodes


# ---- controller mapping (section 5, stage 11) -----------------------------------------------------------------

K1 = [16, 20, 24, 28, 46, 50, 54, 58]
K2 = [17, 21, 25, 29, 47, 51, 55, 59]
K3 = [18, 22, 26, 30, 48, 52, 56, 60]
FADER = [19, 23, 27, 31, 49, 53, 57, 61]
MUTE = [1, 4, 7, 10, 13, 16, 19, 22]
REC = [3, 6, 9, 12, 15, 18, 21, 24]
HOLD = [("Threshold", 0.01)]
TOGGLE = [("Trigger", 0.5), ("Wrap", 2)]
# Launchpad custom mode (set in Novation Components): rows 1-2 on ch 2, rows 3-4 on ch 3, row 5 on ch 4, rows 6-8 on
# ch 5; each row's pads send notes 0..7 counted on from the first row of its channel group (row 2 = 8..15).
LP_ROW6, LP_ROW7, LP_ROW8 = 0, 8, 16


def cc(n, mods=()):
    return ("midi:MIX:Control Change:%d" % n, list(mods))


def note(layer, n, mods):
    return ("midi:%s:Note Velocity:%d" % (layer, n), list(mods))


def keep_until_moved(scale, default):
    """X-Ray tuning knobs: a CC reads 0 until it moves, which would switch the analysis off; keep the default until then."""
    return [("Expression", "if (x > 0, %s, %g)" % (scale, default))]


def mapping():
    """[(Global, (source, mods))]. Globals that do not exist yet are raw per-control Globals."""
    out = []
    for k, fx in enumerate(FX):
        out += [("Fx" + fx, cc(FADER[k])), ("FxMute%d" % (k + 1), note("MIX", MUTE[k], TOGGLE)),
                ("FxAuto" + fx, note("MIX", REC[k], TOGGLE))]
    out += [("Xfade", cc(FADER[6])), ("FlashCap", cc(FADER[7])), ("MasterCC", cc(62)),
            ("FxAutoFlash", note("MIX", REC[6], TOGGLE))]
    for name, n in zip(["DrosteArms", "ShockHaze", "EdgeThresh", "ToneBias", "BloomBlur", "LedPitch"], K1):
        out.append((name, cc(n)))
    out += [("XfadeKnob", cc(K1[6], [("Expression", "if (x < 0.33, 1, if (x < 0.66, 4, 16))")])),
            ("StrobeRate", cc(K1[7], [("Expression", "if (x < 0.33, 0.5, if (x < 0.66, 1, 2))")]))]
    for name, n in zip(["Density", "FlySpeed", "HueA", "HueB", "VideoSpeed", "TextSize", "WallParam"], K2):
        out.append((name, cc(n, keep_until_moved("x", 0.5) if name == "TextSize" else ())))
    xray = [("Gain", "x", 0.5), ("VisualLead", "x*0.15", 0.06), ("Latency", "x*0.1", 0.04), ("SubLow", "x", 0.3),
            ("SubHigh", "x", 0.55), ("RiseMin", "x*0.2", 0.06), ("TempoLo", "60 + x*60", 90)]
    for (name, scale, default), n in zip(xray, K3):
        out.append((name, cc(n, keep_until_moved(scale, default))))
    out += [("BankL", note("MIX", 25, HOLD)), ("BankR", note("MIX", 26, HOLD)), ("KillSolo", note("MIX", 27, TOGGLE))]
    radio = lambda layer, hi: ("midi:%s:Note Number" % layer, [("Expression", "min(max(round(x*127), 0), %d)" % hi)])
    out += [("DeckAReq", radio("LP2", 15)), ("DeckBReq", radio("LP3", 15)), ("WallReq", radio("LP4", 7))]
    row6 = ["XfCut", "Xf1", "Xf2", "Xf4", "Xf16", "QuantBar", "Genre", "XfSwap"]
    for k, name in enumerate(row6):
        out.append((name, note("LP5", LP_ROW6 + k, TOGGLE if name in ("QuantBar", "Genre") else HOLD)))
    row7 = [("KaleidoHit", HOLD + [("Smooth", 0.1)]), ("InvertHit", HOLD + [("Smooth", 0.1)]), ("FreezeHold", HOLD),
            ("Stut2", HOLD), ("Stut4", HOLD), ("FlashHit", HOLD), ("PreDropArm", TOGGLE)]
    for k, (name, mods) in enumerate(row7):
        out.append((name, note("LP5", LP_ROW7 + k, mods)))
    row8 = [("StrobeWhitePad", HOLD), ("StrobePair", HOLD), ("StrobeRoll", HOLD), ("StrobeSlice", HOLD),
            ("BlackT", TOGGLE), (None, None), ("PanicPad", TOGGLE), ("BarOffset", [("Trigger", 0.5), ("Wrap", 4)])]
    for k, (name, mods) in enumerate(row8):
        if name:
            out.append((name, note("LP5", LP_ROW8 + k, mods)))
    out += [("PanicOsc", ("osc:/vj/panic", [("Threshold", 0.5)])), ("StrobeOsc", ("osc:/vj/strobe", [("Threshold", 0.5)]))]
    return out


# controls fed by more than one physical control: a Global has one source, so they combine raw Globals
COMBINED = [
    ("StrobeKill", "max(KillSolo, PanicPad)"),
    # a CC reads 0 until it moves: Master stays at 1 until the fader is touched, then follows it down to 0
    ("MasterMoved", "if (MasterCC > 0, 1, y)"),
    ("Master", "if (MasterMoved > 0.5, MasterCC, 1)"),
    ("Safe", "max(PanicPad, PanicOsc)"),
    ("StrobeWhite", "max(StrobeWhitePad, StrobeOsc)"),
    ("AutoLook", "if (BankR > 0.5, 1, if (BankL > 0.5, 0, y))"),
    ("XfPads", "max(XfCut, Xf1, Xf2, Xf4, Xf16, XfSwap)"),
    ("XfPadsLag", "XfPads"),
    ("XfadeKnobLag", "XfadeKnob"),
    ("XfadeBeats", "if (XfCut > 0.5, 0, if (Xf1 > 0.5, 1, if (Xf2 > 0.5, 2, if (Xf4 > 0.5, 4, if (Xf16 > 0.5, 16, "
                   "if (XfSwap > 0.5 or (Time > 1 and abs(XfadeKnob - XfadeKnobLag) > 0.001), XfadeKnob, if (y < 0.5 and Time < 1, 4, y)))))))"),
    ("XfadeGo", "if (XfPads > 0.5 and XfPadsLag < 0.5, 1, 0)"),
    ("StutterRate", "if (Stut4 > 0.5, 4, if (Stut2 > 0.5, 2, 0))"),
]
BLACK_INSTANT_NOTE = LP_ROW8 + 5


def add_controls(m, root, midimix, launchpad, osc_in, master_nodes):
    root = m.add_midi_in(root, midimix, channel=1, name="MIX")
    for ch in (2, 3, 4, 5):
        root = m.add_midi_in(root, launchpad, channel=ch, name="LP%d" % ch)
    root = m.set_osc_in(root, osc_in)
    have = set(m.global_names(root).values())
    for name, (source, mods) in mapping():
        if name in have:
            root = m.edit_global(root, name, source=source, mods=mods)
        else:
            root = m.add_global(root, name, 0, source=source, mods=mods)
            have.add(name)
    for name, expr in COMBINED:
        if name in have:
            root = m.edit_global(root, name, source="calc", mods=[("Expression", expr)])
        else:
            root = m.add_global(root, name, 0, source="calc", mods=[("Expression", expr)])
            have.add(name)
    if master_nodes:                    # U1 instant blackout: pad straight to Power, no Global hop
        root = m.edit_param(root, "Master", master_nodes["black_midi"].id, "Power", value=0,
                            source="midi:LP5:Note Velocity:%d" % BLACK_INSTANT_NOTE, mods=HOLD)
        node = next(n for n in m.scene_nodes(m.find_scene(root, "Master")) if n.get("id") == str(master_nodes["black_midi"].id))
        node.set("powerParamUsed", "1")
    return root


# ---- build -----------------------------------------------------------------------------------------------------

def build(stage=LAST_STAGE, size=(1920, 1080), fps=60, syphon="VJ", audio_device=None, audio_files=(), probe=None,
          with_=(), media_video=None, media_image=None, midimix="MIDI Mix", launchpad="Launchpad Mini", osc_in=8000,
          skills=SKILLS):
    """-> (magicproj module, root, log lines)."""
    for sub in ("mmv-core", "mmv-audio-reactivity", "mmv-scene-recipes"):
        p = os.path.join(skills, sub, "scripts")
        if p not in sys.path:
            sys.path.insert(0, p)
    import audio_bank
    import magicproj as m
    import music_xray_example as xray
    log = []
    assets = write_assets()
    isf = assemble_shaders() if stage >= 7 else {}
    b = m.Builder(syphon=syphon, size=size, fps=fps, audio_device=audio_device, osc_in=osc_in)
    xray.add_globals(b, audio_bank)
    add_toolbox_globals(b)

    master, router, post, safe = b.scene("Master"), b.scene("Router"), b.scene("Post"), b.scene("Safe")
    content = [safe]
    if stage >= 3:
        content += [b.scene(name) for name in SLOTS[1:]]
        if stage >= 12:
            for key in with_:
                content += [b.scene(name) for name, _ in OPTIONAL[key]]
        elif with_:
            log.append("--with %s needs --stage 12" % ",".join(with_))
    probe_scene = b.scene("Probe") if probe else None

    fill_safe(safe, stage, assets)
    if stage >= 3:
        byname = {s.name: s for s in content}
        fill_ring_tunnel(byname["Ring Tunnel"], stage, assets)
        fill_laser_fan(byname["Laser Fan"], stage, assets)
        fill_cube_field(byname["Cube Field"], stage, assets)
        fill_external(byname["Kleinian"], stage, "Kleinian", m, log)
        fill_external(byname["FFT Canyon"], stage, "FFTCanyon", m, log)
        fill_type_slab(byname["Type Slab"], stage, assets)
        fill_media(byname["Media Video"], stage, "video", media_video)
        fill_media(byname["Media Image"], stage, "image", media_image)
        if stage >= 12:
            for key in with_:
                for name, look in OPTIONAL[key]:
                    fill_optional(byname[name], key, look)
    build_router(router, stage, content, isf)
    build_post(post, stage, isf)

    post_mod = master.scene_module(post)
    post_mod.inputs.append(master.scene_module(router))
    master_nodes = build_master(master, stage, post_mod, master.scene_module(safe), isf)
    if probe_scene:
        probe_scene.output(*[probe_scene.node("OSCSender", {"IP Addr.": "127.0.0.1", "Port": str(probe),
                                                            "Message": "/vj/" + n, "Value": G(n)}) for n in PROBE])
        master.output(master.scene_module(probe_scene))
    root = b.build()
    if stage >= 11:
        root = add_controls(m, root, midimix, launchpad, osc_in, master_nodes)
    for path in audio_files or ():
        root = m.add_audio(root, path, source="Source 0", loop=True)
    root = m.set_playlist(root, names=["Master"], seconds=3600, style=0)
    return m, root, log


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("out")
    ap.add_argument("--size", default="1920x1080")
    ap.add_argument("--fps", type=int, default=60)
    ap.add_argument("--syphon", default="VJ")
    ap.add_argument("--audio-device", default=os.environ.get("MMV_AUDIO_DEVICE"))
    ap.add_argument("--audio-file", action="append", help="play this file into Source 0; repeatable")
    ap.add_argument("--probe", type=int, metavar="PORT", help="Probe scene: key Globals as OSC /vj/<Name> to 127.0.0.1:PORT")
    ap.add_argument("--with", dest="with_", default="", help="optional deck slots: liquid,xray (stage 12)")
    ap.add_argument("--media-video", metavar="DIR")
    ap.add_argument("--media-image", metavar="DIR")
    ap.add_argument("--midimix", default="MIDI Mix", help="MIDI device name of the Akai MIDImix")
    ap.add_argument("--launchpad", default="Launchpad Mini", help="MIDI device name of the Launchpad")
    ap.add_argument("--osc-in", type=int, default=8000)
    ap.add_argument("--stage", type=int, default=LAST_STAGE, choices=range(1, LAST_STAGE + 1))
    a = ap.parse_args()
    w, h = (int(v) for v in a.size.lower().split("x"))
    with_ = [k for k in a.with_.split(",") if k]
    bad = [k for k in with_ if k not in OPTIONAL]
    if bad:
        ap.error("--with: unknown %s (have %s)" % (", ".join(bad), ", ".join(OPTIONAL)))
    m, root, log = build(a.stage, (w, h), a.fps, a.syphon, a.audio_device, a.audio_file, a.probe, with_,
                         a.media_video, a.media_image, a.midimix, a.launchpad, a.osc_in)
    for line in log:
        print("note:", line)
    for level, msg in m.check(root, os.path.dirname(os.path.abspath(a.out))):
        print(level, msg)
    m.write(a.out, root)
    print("wrote", a.out)


if __name__ == "__main__":
    main()
