#!/usr/bin/env python3
"""Build vj-show/out/Live.magic: the show that the MIDI Mix controls inside Magic. See LIVE.md.

    python3 vj-show/live_show.py [--open] [--midi "MIDI Mix"] [--midi-channel 1] [--size 1920x1080] [--out FILE]

Picture: look (deck A to deck B) -> words -> palette -> hue turn -> 8 effect strips -> flash limit and brightness.
The words are a line of text.txt that the MIDI Mix shows, else the text of the companion. Nothing changes by itself. A companion program can override controls with OSC on port 8000 (see companion.py):
/live/alive counts once a second, and without it every override ends.
"""
import argparse
import ctypes
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "mmv-core", "scripts"))
import magicproj as m  # noqa: E402

m.MAGIC_PREFS = ""                  # Magic's preferences file holds a secret: the library must not read it

SHADERS = os.path.join(HERE, "shaders")
# Borrowed shaders are not in this repository. looks.json and pool.json name them from this folder.
ROOT_KEY = "$VJ_SHADER_ROOT/"
SHADER_ROOT = os.path.abspath(os.environ.get("VJ_SHADER_ROOT")
                              or os.path.join(HERE, "..", "..", "synesthesia-visuals", "magic"))
WORDS_STREAM = "VJ Words"           # the Syphon server of words.py
AUDIO_DEVICE = "BlackHole 2ch"
MIDI_DEVICE = "MIDI Mix"
OSC_IN, OSC_OUT = 8000, 8001
HIT_RISE = 0.03                     # seconds in which a hit rises: a rise in one frame is a jump in the picture
MIN_LEVEL = 0.001                   # under this /vj/level means Magic hears nothing
# Keys in the drop-down menu of the Input Sources window: down, down (Audio Output Device), right (into it),
# up (its last item, Restart Output Device), return.
RESTART_KEYS = (125, 125, 124, 126, 36)
# The sound inputs of a shader read the live source that also drives the Globals. Overwrite 0: the newest samples
# stay at one end of the waveform, so it has no seam that moves.
SOUND_LINKS = {"InputWave": "layer:Source 0", "InputFFT": "layer:Source 0"}


# --- The MIDI Mix, factory map ------------------------------------------------

TOP = (16, 20, 24, 28, 46, 50, 54, 58)      # knob rows, strip 1 to 8
MIDDLE = tuple(cc + 1 for cc in TOP)
BOTTOM = tuple(cc + 2 for cc in TOP)
FADERS = (19, 23, 27, 31, 49, 53, 57, 61)
MASTER = 62
MUTE, SOLO, REC = (tuple(first + 3 * k for k in range(8)) for first in (1, 2, 3))     # notes
BANK_LEFT, BANK_RIGHT = 25, 26
# Top knobs: name, value until the knob first moves.
KNOBS = (("LookA", 0.5), ("LookB", 0.5), ("Speed", 0.5), ("Hue", 0), ("TwoTone", 0), ("Chaos", 0),
         ("Drive", 0.5), ("Fade", 0))

# --- What plays ---------------------------------------------------------------

PALETTES = (("acid", "b6ff00", "ff00c8"), ("blood", "ff0a0a", "ffb000"), ("ice", "00e5ff", "2b4bff"),
            ("uv", "8a00ff", "00ff85"), ("fire", "ff5a00", "ffe600"), ("toxic", "ff1f6b", "00ffd5"),
            ("white", "ffffff", "8a8a8a"), ("dusk", "ff3d81", "3d5bff"))


def p(source, expr, value=0):
    """A parameter that follows the Global `source` through `expr` (x is the Global)."""
    return ("global:" + source, [("Expression", expr)], value)


SOUND = "layer:Source 0"
# Looks that are not in looks.json: generators of Magic.
BUILT_IN = {
    "magic_fft_lines": {"module": "FFT Color Lines", "params": {"FFT": SOUND, "Wave": SOUND, "Overwrite": 0,
                                                                "GainFFT": p("LookA", "1 + x*4")}},
    "magic_spectrogram": {"module": "FFT Spectrogram", "params": {"Source": SOUND, "Gain": p("LookA", "0.5 + x")}},
    "magic_stars": {"module": "Starfield", "params": {"Speed": p("Kick", "1 + x*12"), "Size": p("LookA", "2 + x*14"),
                                                      "Stars/sec": p("LookB", "40 + x*600")}},
    "magic_lines": {"module": "Random Lines", "params": {
        "Line Count": p("LookA", "8 + x*52"), "Max Line Width": p("Kick", "0.004 + x*0.05"),
        "Random Seed": p("BeatStep", "x", 0.25), "Wobble Amount": p("LookB", "x*0.1")}},
    "magic_noise": {"module": "Noise", "params": {"Cell Size": p("LookA", "0.01 + x*0.2"),
                                                  "Threshold": p("Snare", "0.7 - x*0.5"),
                                                  "Random Seed": p("BeatStep", "x", 0.5), "Color Mode": 0}},
    "magic_julia": {"module": "Fractal", "params": {
        "Real": p("LookBeat", "-0.75 + 0.12*sin(x/5)"), "Imaginary": p("LookBeat", "0.15*sin(x/7)"),
        "Zoom": p("Kick", "0.8 + x*0.3"), "Iterations": p("LookB", "20 + x*120")}},
    "magic_wave": {"module": "Waveform", "params": {"Source": SOUND, "Circle": 1, "Overwrite": 0,
                                                    "Line Width": p("LookA", "2 + x*20")}},
    "magic_shape": {"module": "Random Shape", "params": {
        "Point Count": p("LookA", "3 + x*87"), "Random Seed": p("BeatStep", "x", 0.125), "Saturation": 1}},
}

BANKS = (
    ("tunnel_portals", "tunnel_cells", "tunnel_throat", "grid_lattice", "grid_cube", "grid_colonnade",
     "terrain_ridges", "terrain_scan"),
    ("fluid_ink", "fluid_corona", "fluid_iris", "particle_accretion", "particle_embers", "ribbon_silk",
     "ribbon_aurora", "optic_caustic"),
    ("fractal_veins", "fractal_blocks", "fractal_voronoi", "fractal_lopy", "fluid_liquid_a", "fluid_liquid_burst",
     "tunnel_raylab", "particle_noise_cluster"),
    tuple(BUILT_IN),
    ("void_horizon", "void_pendulum", "void_orrery", "void_beacons", "void_fold_wheel", "void_solids",
     "grid_fold_blocks", "fluid_liquid_c"),
    ("signal_data", "signal_dial", "signal_matrix", "signal_inner_matrix", "optic_metaballs", "optic_hypnoworm",
     "optic_pool", "particle_dust"),
    ("terrain_strata", "terrain_contour", "terrain_echo", "ribbon_loom", "ribbon_hose", "tunnel_towers",
     "tunnel_xor_rings", "particle_interstellar"),
    ("field_love_tenderness", "field_love_warmth", "field_love_closeness", "field_love_joy", "field_longing_far",
     "field_longing_still", "field_longing_sink", "field_longing_gone"),
    ("field_betrayal_cleave", "field_betrayal_press", "field_betrayal_rupture", "field_betrayal_coil",
     "field_euphoria_bloom", "field_euphoria_dawn", "field_euphoria_tide", "particle_atera"),
)
LOOKS = sum(map(len, BANKS))

# Strip n: fader n = amount (an effect without one is on as soon as the fader moves), REC ARM n = full while held, middle knob n picks one of three effects of Magic, bottom
# knob n adds the sound. A = the amount of the strip, 0..1. A string value is an expression of the amount; a tuple
# links a parameter to another Global.
STRIPS = (
    ("Tape", "Kick", (
        ("VHS Glitch", {"AnalogDistort": "x*8", "GrainLevel": "x*1.5", "BleedAmount": "x*3"}),
        ("Bad TV", {"NoiseLevel": "x*0.6", "Distortion1": "x*5", "Distortion2": "x*5", "Scroll": "x*0.2"}),
        ("HorizVertHold", {"Horiz. Hold": p("Wobble", "x*0.3"), "Vert. Hold": p("Wobble", "x*0.2")}))),
    ("Tear", "Snare", (
        ("Glitch Shifter", {"Size": "0.04 + x*0.25", "Horizontal Amount": "x", "Vertical Amount": "x*0.3"}),
        ("Pixel Shifter", {"Horizontal Random": "x", "Horizontal Frequency": "x*12",
                           "Horizontal Phase": p("Phase", "x")}),
        ("Slit Scan", {"Shift": p("Phase", "x")}))),
    ("Smear", "Bass", (
        ("Zooming Feedback", {"FeedbackLevel": "0.6 + x*0.37", "ZoomLevel": "1 + x*0.08", "RotateAngle": 0.51}),
        ("Time Glitch RGB", {"Horizontal Amount": "x", "Buffer Lag": "1 + x*19", "Size": 0.2}),
        ("Micro Buffer RGB", {"Buffer R": 2, "Buffer G": 6, "Buffer B": 9, "Buffer Lag": "x*12"}))),
    ("Warp", "Kick", (
        ("Ripples", {"Level": "2 + x*14", "X_smear": "x*0.5", "Offset": p("Phase", "x")}),
        ("Twirl", {"Radius": 0.8, "Amount": "x*7"}),
        ("Cubic Warp", {"Level": "1 + x*40"}))),
    ("Mirror", "Snare", (
        ("Mirror", {"Horizontal": 1, "Vertical": 1}),
        ("Kaleidoscope", {"Iterations": 6, "Zoom": "1 + x*0.5", "Rotation": p("Phase", "x")}),
        ("Quad Tile", {"Size": "1 - x*0.6", "Rotation": p("Phase", "x")}))),
    ("Crush", "Hat", (
        ("Pixellate", {"Cell_size": "0.002 + x*0.08"}),
        ("Edges", {"Intensity": "5 + x*40"}),
        ("RGB Halftone", {"GridSize": "90 - x*65"}))),
    ("Burn", "Hat", (
        ("Color Invert", {}),
        ("Solarize", {"Colorize": "x"}),
        ("Thermal Camera", {}))),
    ("Hit", "Kick", (
        ("Shake", {"Magnitude": "x*0.9", "Intensity": 6}),
        ("Chroma Zoom", {"Master_zoom": "1 + x*0.3", "Red_zoom": "1 + x*0.3", "Green_zoom": "1 + x*0.12"}),
        ("RGB Strobe", {"Strobe Rates R": 2, "Strobe Rates G": 3, "Strobe Rates B": 4}))),
)


# The lines that the MIDI Mix can show: BANK left + REC ARM 1 to 8, BANK right + REC ARM for lines 9 to 16.
TEXT_FILE = os.path.join(HERE, "text.txt")
TEXT_LINES = 16

# The controls that a companion can override: /live/<name, first letter small>. 0 gives the control back.
OVERRIDES = ("Look", "Palette", "Words", "WordMode", "Black", "Bpm") + tuple("Fx%d" % n for n in range(1, 9))


def address_of(name):
    return "/live/" + name[0].lower() + name[1:]


# --- Globals (data) -----------------------------------------------------------

def calc(name, expr, value=0):
    return (name, value, "calc", [("Expression", expr)])


def follow(name, seconds):
    return "y + (%s - y)*(1 - exp(-Dt/%g))" % (name, seconds)


def audio_globals():
    """Envelopes 0..1 from BlackHole, each against its own recent peak, so the player's volume does not matter."""
    band = "audio:Source 0:Freq. Range:"
    out = [("Time", 0, "calc", [("Increase", 1)]), calc("TimeLag", "Time"),
           calc("Dt", "max(0.001, min(0.05, Time - TimeLag))", 0.016)]
    for name, rng, decay in (("Kick", "80-320 Hz", 0.12), ("Snare", "1.2k-5k Hz", 0.1), ("Hat", "5k-20k Hz", 0.05)):
        out += [(name + "Raw", 0, band + rng, []),
                calc(name + "Peak", "max(%sRaw, y*exp(-Dt/8), 0.05)" % name),
                calc(name + "Avg", follow(name + "Raw", 0.15)),
                calc(name + "Hit", "max(min(max((%sRaw - %sAvg*1.1)/max(%sPeak, 0.05)*3, 0), 1), y*exp(-Dt/%g))"
                     % (name, name, name, decay)),
                calc(name, "min(%sHit, y + Dt/%g)" % (name, HIT_RISE))]
    for name, source, level, seconds in (("Bass", band + "20-80 Hz", 0.05, 0.08),
                                         ("Energy", "audio:Source 0:Volume", 0.1, 0.5)):
        out += [(name + "Raw", 0, source, []),
                calc(name + "Peak", "max(%sRaw, y*exp(-Dt/30), %g)" % (name, level)),
                calc(name, follow("min(1, %sRaw/max(%sPeak, %g))" % (name, name, level), seconds))]
    # OSCSender sends a value only when it changes. A blip once a second sends the 0 of silence again, so that
    # a check can tell silence from a Magic that hears nothing
    out += [calc("Heard", "if (EnergyRaw > 0.001, EnergyRaw, if (floor(Time) != floor(TimeLag), 0.00001, 0))")]
    return out



def midi_globals():
    """(Global, value, source) of each control that the show reads."""
    cc = [("In" + name, n) for (name, _), n in zip(KNOBS, TOP)] + [("InMaster", MASTER)]
    for i in range(8):
        cc += [("Pick%d" % (i + 1), MIDDLE[i]), ("Sound%d" % (i + 1), BOTTOM[i]), ("Fader%d" % (i + 1), FADERS[i])]
    notes = [("BankDown", BANK_LEFT), ("BankUp", BANK_RIGHT)]
    for i in range(8):
        notes += [("Look%d" % (i + 1), MUTE[i]), ("Colour%d" % (i + 1), SOLO[i]), ("Punch%d" % (i + 1), REC[i])]
    return ([(name, "Control Change:%d" % n) for name, n in cc]
            + [(name, "Note Velocity:%d" % n) for name, n in notes])


def moved(name, raw, default):
    """A knob or fader reads 0 until it first moves: before that, `default` holds."""
    return [calc(name + "Moved", "if (%s > 0, 1, y)" % raw),
            calc(name, "if (%sMoved > 0.5, %s, %g)" % (name, raw, default), default)]


def first_held(prefix, count, values):
    """An expression: the value of the first button of `prefix` that is down, else the old value."""
    expr = "y"
    for i in reversed(range(count)):
        expr = "if (%s%d > 0.5, %s, %s)" % (prefix, i + 1, values(i), expr)
    return expr


def rising(name):
    return "(%s > 0.5 and %sLag < 0.5)" % (name, name)


def falling(name):
    return "(%s < 0.5 and %sLag > 0.5)" % (name, name)


def noise(step, salt):
    """0..1, a new value for each step: chaos that needs no random source."""
    return "abs(frac(sin(%s*12.9898 + %g)*43758.5453))" % (step, salt)


def control_globals():
    """Everything between the controls and the picture. The order matters: a Global that reads a later one reads the
    value of the last frame."""
    out = []
    for name, default in KNOBS:
        out += moved(name, "In" + name, default)
    out += moved("Master", "InMaster", 1)
    # the companion: its overrides count only while /live/alive moves
    out += [("AliveIn", 0, "osc:/live/alive", []), calc("AliveLag", "AliveIn"),
            calc("Ever", "max(y, if (AliveIn != AliveLag, 1, 0))"),
            calc("Stale", "if (AliveIn != AliveLag, 0, min(y + Dt, 9))"),
            calc("Alive", "if (Ever > 0.5 and Stale < 3, 1, 0)")]
    for name in OVERRIDES:
        out += [(name + "Osc", 0, "osc:" + address_of(name), []),
                calc(name + "Over", "if (Alive > 0.5, %sOsc, 0)" % name)]

    # clocks and sound
    out += [calc("Bpm", "if (BpmOver > 20, BpmOver, 120)", 120),
            calc("Beat", "y + Dt*Bpm/60*4*Speed*Speed"),
            calc("Step", "floor(Time*8)"),
            calc("LookBeat", "max(0, Beat - if (%s < Chaos*0.25, 2*%s, 0))" % (noise("Step", 1), noise("Step", 2))),
            calc("BeatStep", "0.01 + 0.99*" + noise("floor(LookBeat*2)", 3), 0.5),
            calc("Phase", "frac(LookBeat/8)"), calc("Wobble", "sin(Time*7) * sin(Time*2.3)")]
    out += [calc(name + "D", "min(1, %s*2*Drive)" % name) for name in ("Kick", "Snare", "Hat", "Bass", "Energy")]
    # the "map" of a look in looks.json names these
    out += [calc("ParamA", "LookA", 0.5), calc("ParamB", "LookB", 0.5)]
    # for the looks, a punch of the Hit strip is a drop, and chaos is tension
    out += [calc("Drop", "Amount8"), calc("Tension", "Chaos")]

    # looks
    # text: a REC ARM button pushed while a BANK button is held shows a line while it is held
    pressed = "max(%s)" % ", ".join("Punch%d" % n for n in range(1, 9))
    out += [calc("Shift", "if (max(BankDown, BankUp) > 0.5, 1, 0)"),
            calc("TextHeld", "if (%s > 0.5 and (Shift > 0.5 or y > 0.5), 1, 0)" % pressed),
            calc("TextLine", "if (Shift > 0.5 and %s > 0.5, %s + if (BankUp > 0.5, 8, 0), y)"
                 % (pressed, first_held("Punch", 8, lambda i: i))),
            calc("TextTap", "TextHeld * (TextLine + 1)"),
            # the line that was shown last, pushed again: the next style
            calc("TextStyle", "if (TextTap > 0.5 and TextTapLag < 0.5 and TextLine == TextLineLag, (y + 1) % 5, y)", 4),
            calc("TextTapLag", "TextTap"), calc("TextLineLag", "if (TextHeld > 0.5, TextLine, y)"),
            calc("TextLevel", "y + max(0 - Dt/0.4, min(Dt/0.12, TextHeld - y))"),
            calc("TextOn", "if (TextLevel > 0.001, 1, 0)"),
            calc("TextRows", "if (TextStyle == 4, 7, 1)", 1)]

    # a BANK button changes the bank when it is let go, unless it showed a text meanwhile
    out += [calc("Slot", first_held("Look", 8, lambda i: i)),
            calc("BankUsed", "if (%s or %s, 0, if (TextHeld > 0.5, 1, y))" % (rising("BankUp"), rising("BankDown"))),
            calc("Bank", "(if (%s and BankUsed < 0.5, y + 1, if (%s and BankUsed < 0.5, y + %d, y))) %% %d"
                 % (falling("BankUp"), falling("BankDown"), len(BANKS) - 1, len(BANKS))),
            calc("BankUpLag", "BankUp"), calc("BankDownLag", "BankDown"),
            calc("Press", "max(%s)" % ", ".join("Look%d" % n for n in range(1, 9))),
            # the button of the look that plays, pushed again: the next variant of that look
            calc("NextVariant", "if (%s and Slot == SlotLag, 1, 0)" % rising("Press")),
            calc("SlotLag", "Slot"), calc("PressLag", "Press"),
            calc("Look", "if (LookOver > 0.5, min(%d, floor(LookOver - 0.5)), Bank*8 + Slot)" % (LOOKS - 1)),
            # deck change: a new look goes to the hidden deck
            calc("Side", "if (Look != LookLag, 1 - y, y)"),
            calc("LookLag", "Look"),
            calc("DeckA", "if (Side < 0.5, Look, y)"), calc("DeckB", "if (Side > 0.5, Look, y)"),
            calc("Xfade", "y + max(0 - Dt/max(4*Fade*Fade, 0.001), min(Dt/max(4*Fade*Fade, 0.001), Side - y))"),
            calc("PowerA", "if (Xfade < 0.999 or Side < 0.5, 1, 0)", 1),
            calc("PowerB", "if (Xfade > 0.001 or Side > 0.5, 1, 0)")]

    # colours: main and accent of the palette, and the next palette as the second tone
    out += [calc("Colour", first_held("Colour", 8, lambda i: i)),
            calc("Palette", "if (PaletteOver > 0.5, min(7, floor(PaletteOver - 0.5)), Colour)")]
    for prefix, shift, column in (("Main", 0, 1), ("Accent", 0, 2), ("Main2", 1, 1), ("Accent2", 1, 2)):
        for i, channel in enumerate("RGB"):
            values = [int(palette[column][2 * i:2 * i + 2], 16) / 255 for palette in PALETTES]
            expr = "%.3f" % values[(7 + shift) % 8]
            for n in reversed(range(7)):
                expr = "if (Palette < %g, %.3f, %s)" % (n + 0.5, values[(n + shift) % 8], expr)
            name = prefix + channel
            out.append(calc(name, "y + (%s - y)*min(1, Dt*15)" % expr, values[shift]))
    out += [calc("Shade", "TwoTone*0.6")]

    # effect strips
    for n, (_, sound, _effects) in enumerate(STRIPS, 1):
        hit = "Chaos%d" % n
        out += [calc(hit, "if (%s < Chaos*0.3, 1, 0)" % noise("Step", 7 * n)),
                calc("Amount%d" % n, "max(Punch{0}*(1 - TextHeld), {1}, min(1, Fader{0} + Sound{0}*{2}D), "
                     "min(1, Fx{0}Over))"
                     .format(n, hit, sound)),
                calc("Effect%d" % n, "if (Amount%d > 0.02, 1 + floor(if (%s > 0.5, %s, Pick%d)*2.999), 0)"
                     % (n, hit, noise("Step", 11 * n), n))]

    # once a second they change a little, so that a companion that starts later gets them too
    out += [calc("Lamp" + name, "%s + if (floor(Time) != floor(TimeLag), 0.001, 0)" % name) for name in ("Slot", "Palette")]

    out += [calc("Level", "Master * (1 - min(max(BlackOver, 0), 1))", 1),
            calc("TextAmount", "max(WordsOver, TextLevel)"),
            calc("TextMode", "if (TextOn > 0.5, TextStyle, floor(WordModeOver + 0.5))")]
    return out


def variant_globals(looks):
    """Each look remembers its own variant. Variant is that of the look that plays."""
    own = [calc("Variant%d" % n, "if (NextVariant > 0.5 and Bank*8 + Slot == %d, (y + 1) %% 4, y)" % n) for n in looks]
    return own + [calc("Variant", " + ".join("Variant%d*(Look == %d)" % (n, n) for n in looks))]


# State for the companion (lamps) and for checks, sent to port 8001.
STATE = (["Look", "Bank", "Slot", "Palette", "LampSlot", "LampPalette", "Variant", "Xfade", "Level", "Beat", "Speed", "Alive"]
         + ["Amount%d" % n for n in range(1, 9)] + ["Effect%d" % n for n in range(1, 9)]
         + ["TextHeld", "TextLine", "TextStyle"])

LOOK_LINKS = {"beat": "LookBeat", "kick": "KickD", "snare": "SnareD", "hat": "HatD", "bass": "BassD",
              "energy": "EnergyD", "drop": "Drop",
              "tension": "Tension", "parama": "LookA", "paramb": "LookB"}
GRADE_LINKS = dict(LOOK_LINKS, **{(n + c).lower(): n + c for n in ("Main", "Accent", "Main2", "Accent2") for c in "RGB"},
                   spread="TwoTone", shade="Shade")


# --- Looks -------------------------------------------------------------------

def steps(slot):
    """A looks.json slot -> [(module name, ISF path or None, params)].
    slot: ISF path (relative to vj-show, or from the borrowed shader folder with ROOT_KEY), bundled module name,
    {"module", "params"}, or a list of these."""
    if not slot:
        return []
    if isinstance(slot, list):
        return [s for item in slot for s in steps(item)]
    if isinstance(slot, dict):
        return [(name, isf, slot.get("params", {})) for name, isf, _ in steps(slot["module"])]
    if slot.endswith(".fs"):
        if slot.startswith(ROOT_KEY):
            slot = os.path.join(SHADER_ROOT, slot[len(ROOT_KEY):])
        path = os.path.normpath(os.path.join(HERE, slot))
        return [(os.path.splitext(os.path.basename(path))[0], path, {})]
    return [(slot, None, {})]


def absent(look):
    """Whether the generator file of a look is not on this machine."""
    isf = steps(look["generator"])[0][1]
    return bool(isf) and not os.path.isfile(isf)


def stand_ins(looks):
    """A look whose file is not here is skipped, but keeps its number: a bank counts its looks.
    -> ({number: the look that shows instead}, the one message or [])."""
    here = [look for look in looks if not absent(look)]
    gone = {n: look for n, look in enumerate(looks) if absent(look)}
    if not gone:
        return {}, []
    if not here:
        raise ValueError("no look has its shader files: set VJ_SHADER_ROOT")
    shown = {n: next((x for x in here if x.get("family") == look["family"]), here[0]) for n, look in gone.items()}
    return shown, ["%d looks skipped, their shaders are not under %s (set VJ_SHADER_ROOT). Their numbers show another "
                   "look: %s" % (len(gone), SHADER_ROOT, ", ".join(look["id"] for look in gone.values()))]


def look_steps(look, n=0):
    """-> (steps in chain order, notes). A generator that is not our own goes through F_Ink; "settings" and "map"
    of the look belong to the generator."""
    generator = steps(look["generator"])
    name, isf, values = generator[0]
    if isf and os.path.isfile(isf):
        generator[0] = (name, isf, dict(values, **tuned(isf, look.get("settings", {}), look.get("map", {}), n)))
    ink = look.get("ink", not generator[0][0].startswith("G_"))
    chain = generator + (steps("shaders/F_Ink.fs") if ink else []) + steps(look.get("modifier")) + steps(look.get("mask"))
    out, notes = [], []
    for i, (name, isf, values) in enumerate(chain):
        if isf is None or os.path.isfile(isf):
            out.append((name, isf, values))
            continue
        notes.append("%s: %s is missing" % (look["id"], os.path.basename(isf)))
        if i == 0:
            out.append(("Solid Color", None, {"Color R": 0.1, "Color G": 0.05, "Color B": 0}))
    return out, notes


def read_isf(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def linked(isf, links):
    """Param values that tie the inputs of an ISF file to Globals by name, and its clock at normal speed."""
    params = m.isf_params(read_isf(isf))
    out = {name: params[name] for name in ("Speed", "Speed (M)") if name in params}
    out.update({name: source for name, source in SOUND_LINKS.items() if name in params})
    if "InputWave" in out:
        out["Overwrite"] = 0
    for name, default in params.items():
        target = links.get(name.lower().replace(" ", "").replace("_", ""))
        if target:
            out[name] = ("global:" + target, [], default or 0)
    return out


def tuned(isf, settings, mapping, n):
    """A borrowed shader: fixed settings {input: value} and links {input: "Energy: 0.3 to 0.7", "Kick",
    "Energy x 0.6" or "Variant: 6 to 12"} -> param values. Inputs are named by their NAME in the file."""
    saved = {}
    for i in m.isf_header(read_isf(isf))[0]["INPUTS"]:
        label = i.get("LABEL") or i["NAME"]
        saved[i["NAME"]] = label[:1].upper() + label[1:]        # Magic saves an input under its label
    out = {saved[name]: value for name, value in settings.items()}
    for name, text in mapping.items():
        source, factor, low, high = re.fullmatch(r"(\w+)(?: x ([\d.]+)|: (-?[\d.]+) to (-?[\d.]+))?", text).groups()
        mods = []
        if factor:
            mods = [("Expression", "x*" + factor)]
        elif low:
            unit = "x/3" if source == "Variant" else "x"
            mods = [("Expression", "%s + %s*(%s - %s)" % (low, unit, high, low))]
        out[saved[name]] = ("global:" + source + (str(n) if source == "Variant" else ""), mods, 0)
    return out


def word_style():
    """The style inputs of W_words, from words.json."""
    with open(os.path.join(HERE, "words.json"), encoding="utf-8") as f:
        style = json.load(f)["typography"]
    return dict(style["shader"], WordHorizon=style["horizon"], WordRows=style["roles"]["texture"]["rows"])


# --- Project ------------------------------------------------------------------

def shader(name):
    return os.path.join(SHADERS, name + ".fs")


def all_looks():
    """The looks of the banks, in bank order."""
    with open(os.path.join(HERE, "looks.json"), encoding="utf-8") as f:
        known = {look["id"]: look for look in json.load(f)["looks"]}
    known.update({name: {"id": name, "generator": generator} for name, generator in BUILT_IN.items()})
    return [known[name] for bank in BANKS for name in bank]


def strip_stage(mix, picture, n, effects):
    """The three effects of a strip in a row, all but the chosen one bypassed. One line with no branch: Magic follows
    every path of a graph when it loads it, so a picture that splits and joins eight times does not load."""
    for k, (plugin, settings) in enumerate(effects, 1):
        values = {name: p("Amount%d" % n, v) if isinstance(v, str) else v for name, v in settings.items()}
        picture = mix.node(plugin, values, inputs=[picture], bypass=p("Effect%d" % n, "if (x == %d, 0, 1)" % k, 1))
    return picture


def text_lines(path=TEXT_FILE):
    """The TEXT_LINES lines that the MIDI Mix shows; a missing line is empty."""
    with open(path, encoding="utf-8") as f:
        lines = [line.strip().upper() for line in f if line.strip()]
    return (lines + [" "] * TEXT_LINES)[:TEXT_LINES]


def words_image(mix):
    """The text image of W_words: the stream of the companion, or while the MIDI Mix shows a line, that line drawn by
    Magic. A long line is drawn smaller, so that each line fits the frame."""
    texts = [mix.node("Text", {"Text": line, "Font": "Helvetica Neue", "Bold": 1,
                               "Size": round(min(28.0, 190 / len(line)), 1)}) for line in text_lines()]
    chosen = mix.node("InputSelector", {"Input #": ("global:TextLine",)}, inputs=texts)
    own = mix.node("T_Text", {"Rows": ("global:TextRows", [], 1)}, inputs=[chosen], isf=shader("T_Text"))
    stream = mix.node("SyphonClient", {"Server": WORDS_STREAM})
    return mix.node("InputSelector", {"Input #": ("global:TextOn",)}, inputs=[stream, own])


def project(size=(1920, 1080), midi=MIDI_DEVICE, channel=1):
    """-> (project root, notes)."""
    b = m.Builder(syphon="VJ", size=size, fps=60, audio_device=AUDIO_DEVICE, osc_in=OSC_IN)
    show, mix = b.scene("Live"), b.scene("Stage")
    scenes, variants = [], []
    shown, notes = stand_ins(all_looks())
    for n, look in enumerate(all_looks()):
        s = b.scene(look["id"])
        chain, missing = look_steps(shown.get(n, look), n)
        notes += missing
        prev = None
        for name, isf, values in chain:
            values = dict(linked(isf, dict(LOOK_LINKS, variant="Variant%d" % n)) if isf else {}, **values)
            if any(isinstance(v, tuple) and v[0] == "global:Variant%d" % n for v in values.values()):
                variants.append(n)
            prev = s.node(name, values, inputs=[prev] if prev else [], isf=isf)
        s.output(prev)
        scenes.append(s)

    controls = midi_globals()
    for name, _source in controls:
        b.glob(name)
    globals_ = audio_globals() + control_globals() + variant_globals(sorted(set(variants)))
    for spec in globals_:
        b.glob(*spec)

    decks = [mix.node("InputSelector", {"Input #": ("global:Deck" + d,)},
                      inputs=[mix.scene_module(s) for s in scenes], power=("global:Power" + d,)) for d in "AB"]
    picture = mix.node("S_Transition", {"Progress": ("global:Xfade",), "Mode": 0}, inputs=decks,
                       isf=shader("S_Transition"))
    links = dict(LOOK_LINKS, wordlevel="TextAmount", wordmode="TextMode")
    picture = mix.node("W_words", dict(linked(shader("W_words"), links), **word_style()),
                       inputs=[picture, words_image(mix)], isf=shader("W_words"))
    picture = mix.node("S_Grade", linked(shader("S_Grade"), GRADE_LINKS), inputs=[picture], isf=shader("S_Grade"))
    picture = mix.node("HueSaturation", {"Hue": ("global:Hue",)}, inputs=[picture])
    for n, (_, _, effects) in enumerate(STRIPS, 1):
        picture = strip_stage(mix, picture, n, effects)
    mix.output(picture)

    safety = show.node("S_Safety", {"Level": ("global:Level", [], 1)}, inputs=[show.scene_module(mix)],
                       isf=shader("S_Safety"))
    sends = [("/live/state/" + name, "global:" + name) for name in STATE]
    sends += [("/live/state/fps", "internal:Graphics FPS"), ("/live/state/heard", "global:Heard")]
    show.output(safety, *[show.node("OSCSender", {"IP Addr.": "127.0.0.1", "Port": str(OSC_OUT), "Message": address,
                                                  "Value": (source,)}) for address, source in sends])

    root = m.add_midi_in(b.build(), midi, channel=channel, name="MIDI")
    for name, source in controls:
        root = m.edit_global(root, name, source="midi:MIDI:" + source)
    return m.set_playlist(root, names=["Live"], seconds=36000, style=0), notes


# --- Open (actions on the running Magic) -------------------------------------

def click(x, y):
    """A left click at a screen point. System Events cannot click inside Magic's own menus."""
    class Point(ctypes.Structure):
        _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double)]
    cg = ctypes.CDLL("/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")
    cg.CGEventCreateMouseEvent.restype = ctypes.c_void_p
    cg.CGEventCreateMouseEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint32, Point, ctypes.c_uint32]
    cg.CGEventPost.argtypes = [ctypes.c_uint32, ctypes.c_void_p]
    for kind in (5, 1, 2):          # move, down, up
        cg.CGEventPost(0, cg.CGEventCreateMouseEvent(None, kind, Point(x, y), 0))
        time.sleep(0.1)


def wait_until(ready, seconds):
    end = time.time() + seconds
    while not ready() and time.time() < end:
        time.sleep(0.3)
    return ready()


def windows():
    try:
        return m.magic_windows() or []  # None while Magic is not running
    except RuntimeError as e:
        if "timed out" not in str(e):   # anything else is a missing permission
            raise
        return []                       # System Events is slow on a loaded machine


def restart_audio_output():
    """Input Sources window > drop-down menu > Audio Output Device > Restart Output Device. Magic has this command
    nowhere else: not in the menu bar, not on OSC, not in a project. See docs/magic-findings.md."""
    window = 'window "Input Sources" of process "Magic"'
    if "Input Sources" not in windows():
        m.press('click menu item "Input Sources Window..." of menu 1 of menu bar item "Window" of menu bar 1 '
                'of process "Magic"')
        time.sleep(1)
    for _ in range(3):              # just after a load Magic can be too busy to take the click
        m.press('perform action "AXRaise" of ' + window)
        out, err = m.press("get {position, size} of " + window)
        if err:
            raise RuntimeError(err)
        x, y, width, _ = (int(v) for v in out.split(","))
        click(x + width - 12, y + 42)               # the drop-down button, top right
        if wait_until(lambda: "menu" in windows(), 5):
            break
    else:
        raise RuntimeError("the menu of the Input Sources window did not open")
    # Not m.press: activating Magic again would close the menu. Each key checks the front app, so none
    # reaches another app that took the front meanwhile.
    out, err = m._osascript(
        'tell application "System Events"\nrepeat with k in {%s}\n'
        'if (name of first process whose frontmost is true) is not "Magic" then error "Magic lost the front"\n'
        'key code (k as integer)\ndelay 0.4\nend repeat\nend tell' % ", ".join(map(str, RESTART_KEYS)))
    if err:
        raise RuntimeError(err)


def heard_level(seconds=8):
    """The first level above silence, else 0 after `seconds` (a gap between two songs passes), or None when
    another program (the companion) has the port."""
    end, level = time.time() + seconds, 0.0
    while level <= MIN_LEVEL and time.time() < end:
        try:
            level = max(m.listen(OSC_OUT, 1).get("/live/state/heard", []), default=0.0)
        except OSError:
            return None
    return level


def open_show(path):
    """Opens the project in Magic and restarts the audio output. -> heard level."""
    subprocess.run(["open", "-a", m.MAGIC_APP, path], check=True)    # starts Magic if it does not run
    title = os.path.basename(path) + " - Editor"
    ok = wait_until(lambda: any(w.startswith(title) for w in windows()), 120)
    time.sleep(2)                   # an already open file keeps its title while it loads again
    wait_until(lambda: not any(w.startswith("Loading") for w in windows()), 60)
    dialogs = [w for w in windows() if "Warning" in w or "Error" in w]
    if not ok or dialogs:
        raise RuntimeError("Magic did not open %s cleanly: %s" % (path, dialogs or windows()))
    time.sleep(1)
    for attempt in range(3):
        try:
            restart_audio_output()
        except RuntimeError:        # another app took the front
            if attempt == 2:
                raise
            time.sleep(3)
            continue
        level = heard_level()
        if level is None or level > MIN_LEVEL:
            break
    return level


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--size", default="1920x1080", type=m.parse_size)
    ap.add_argument("--out", default=os.path.join(HERE, "out", "Live.magic"))
    ap.add_argument("--midi", default=MIDI_DEVICE, help="MIDI input device")
    ap.add_argument("--midi-channel", default=1, type=int)
    ap.add_argument("--open", action="store_true", help="open in Magic and restart its audio output")
    a = ap.parse_args(argv)
    out = os.path.abspath(a.out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    root, notes = project(a.size, a.midi, a.midi_channel)
    for note in notes:
        print("note:", note)
    problems = m.check(root, os.path.dirname(out))
    for level, message in problems:
        print("%s: %s" % (level, message))
    m.write(out, root)
    print("wrote %s: %d looks in %d banks, %dx%d" % (out, LOOKS, len(BANKS), *a.size))
    if any(level == "error" for level, _ in problems):
        return 1
    if not a.open:
        return 0
    level = open_show(out)
    if level is None:
        print("opened; audio output restarted; port %d is in use, so the level is not checked here" % OSC_OUT)
    elif level > MIN_LEVEL:
        print("opened; audio output restarted; Magic hears level %.2f" % level)
    else:
        print("error: Magic hears nothing. Play sound to %s, or restart the output device by hand" % AUDIO_DEVICE)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
