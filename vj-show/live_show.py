#!/usr/bin/env python3
"""Build vj-show/out/Live.magic: the show that the MIDI Mix controls inside Magic. See LIVE.md.

    python3 vj-show/live_show.py [--open] [--midi "MIDI Mix"] [--midi-channel 1] [--size 1920x1080] [--out FILE]

Picture: look (deck A to deck B) -> words -> palette -> hue turn -> 8 effect strips -> flash limit and brightness.
Nothing changes by itself. A companion program can override controls with OSC on port 8000 (see companion.py):
/live/alive counts once a second, and without it every override ends.
"""
import argparse
import json
import os
import sys

import build
from build import calc, m

HERE = os.path.dirname(os.path.abspath(__file__))
OSC_IN, OSC_OUT = build.OSC_IN, build.OSC_OUT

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


# The controls that a companion can override: /live/<name, first letter small>. 0 gives the control back.
OVERRIDES = ("Look", "Palette", "Words", "WordMode", "Black", "Bpm") + tuple("Fx%d" % n for n in range(1, 9))


def address_of(name):
    return "/live/" + name[0].lower() + name[1:]


# --- Globals (data) -----------------------------------------------------------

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
    out += [calc("Slot", first_held("Look", 8, lambda i: i)),
            calc("Bank", "(if (%s, y + 1, if (%s, y + %d, y))) %% %d"
                 % (rising("BankUp"), rising("BankDown"), len(BANKS) - 1, len(BANKS))),
            calc("BankUpLag", "BankUp"), calc("BankDownLag", "BankDown"),
            calc("Press", "max(%s)" % ", ".join("Look%d" % n for n in range(1, 9))),
            # the button of the look that plays, pushed again: the next variant
            calc("Variant", "if (Slot != SlotLag, 0, if (%s, (y + 1) %% 4, y))" % rising("Press")),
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
                calc("Amount%d" % n, "max(Punch{0}, {1}, min(1, Fader{0} + Sound{0}*{2}D), min(1, Fx{0}Over))"
                     .format(n, hit, sound)),
                calc("Effect%d" % n, "if (Amount%d > 0.02, 1 + floor(if (%s > 0.5, %s, Pick%d)*2.999), 0)"
                     % (n, hit, noise("Step", 11 * n), n))]

    # once a second they change a little, so that a companion that starts later gets them too
    out += [calc("Lamp" + name, "%s + if (floor(Time) != floor(TimeLag), 0.001, 0)" % name) for name in ("Slot", "Palette")]

    out += [calc("Level", "Master * (1 - min(max(BlackOver, 0), 1))", 1),
            calc("TextMode", "floor(WordModeOver + 0.5)")]
    return out


# State for the companion (lamps) and for checks, sent to port 8001.
STATE = (["Look", "Bank", "Slot", "Palette", "LampSlot", "LampPalette", "Variant", "Xfade", "Level", "Beat", "Speed", "Alive"]
         + ["Amount%d" % n for n in range(1, 9)] + ["Effect%d" % n for n in range(1, 9)])

LOOK_LINKS = {"beat": "LookBeat", "kick": "KickD", "snare": "SnareD", "hat": "HatD", "bass": "BassD",
              "energy": "EnergyD", "drop": "Drop",
              "tension": "Tension", "parama": "LookA", "paramb": "LookB"}
GRADE_LINKS = dict(LOOK_LINKS, **{(n + c).lower(): n + c for n in ("Main", "Accent", "Main2", "Accent2") for c in "RGB"},
                   spread="TwoTone", shade="Shade")


# --- Project ------------------------------------------------------------------

def shader(name):
    return os.path.join(build.SHADERS, name + ".fs")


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


def project(size=(1920, 1080), midi=build.MIDI_DEVICE, channel=1):
    """-> (project root, notes)."""
    b = m.Builder(syphon="VJ", size=size, fps=60, audio_device=build.AUDIO_DEVICE, osc_in=OSC_IN)
    show, mix = b.scene("Live"), b.scene("Stage")
    scenes, variants = [], []
    shown, notes = build.stand_ins(all_looks())
    for n, look in enumerate(all_looks()):
        s = b.scene(look["id"])
        chain, missing = build.look_steps(shown.get(n, look), n)
        notes += missing
        prev = None
        for name, isf, values in chain:
            values = dict(build.linked(isf, dict(LOOK_LINKS, variant="Variant%d" % n)) if isf else {}, **values)
            if any(isinstance(v, tuple) and v[0] == "global:Variant%d" % n for v in values.values()):
                variants.append(n)
            prev = s.node(name, values, inputs=[prev] if prev else [], isf=isf)
        s.output(prev)
        scenes.append(s)

    controls = midi_globals()
    for name, _source in controls:
        b.glob(name)
    globals_ = build.audio_globals() + control_globals() + [calc("Variant%d" % n, "Variant") for n in set(variants)]
    for spec in globals_:
        b.glob(*spec)

    decks = [mix.node("InputSelector", {"Input #": ("global:Deck" + d,)},
                      inputs=[mix.scene_module(s) for s in scenes], power=("global:Power" + d,)) for d in "AB"]
    picture = mix.node("S_Transition", {"Progress": ("global:Xfade",), "Mode": 0}, inputs=decks,
                       isf=shader("S_Transition"))
    stream = mix.node("SyphonClient", {"Server": build.WORDS_STREAM})
    links = dict(LOOK_LINKS, wordlevel="WordsOver", wordmode="TextMode")
    picture = mix.node("W_words", dict(build.linked(shader("W_words"), links), **build.word_style()),
                       inputs=[picture, stream], isf=shader("W_words"))
    picture = mix.node("S_Grade", build.linked(shader("S_Grade"), GRADE_LINKS), inputs=[picture], isf=shader("S_Grade"))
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


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--size", default="1920x1080", type=m.parse_size)
    ap.add_argument("--out", default=os.path.join(HERE, "out", "Live.magic"))
    ap.add_argument("--midi", default=build.MIDI_DEVICE, help="MIDI input device")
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
    level = build.open_show(out, "/live/state/heard")
    if level is None:
        print("opened; audio output restarted; port %d is in use, so the level is not checked here" % OSC_OUT)
    elif level > build.MIN_LEVEL:
        print("opened; audio output restarted; Magic hears level %.2f" % level)
    else:
        print("error: Magic hears nothing. Play sound to %s, or restart the output device by hand" % build.AUDIO_DEVICE)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
