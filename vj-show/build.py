#!/usr/bin/env python3
"""Build vj-show/out/Show.magic from looks.json: the chain of DESIGN.md.

    python3 vj-show/build.py [--open] [--size 1920x1080] [--out FILE] [--looks FILE] [--probe]

--open also opens the project in the running Magic, restarts Magic's audio output device and checks that Magic
hears BlackHole. Use it for every open: after each open Magic has no audio values until that restart.

Scenes: Show (flash limit and master level, fps and level out) <- Stage (grade over words over the transition of deck A and B)
<- one scene per look (generator -> ink -> modifier -> mask). The look number on OSC is its position in looks.json.
--probe also sends key Globals as /vj/probe/<Name> to port 8001, for checks.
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
MASTER_CC = 62                      # MIDI Mix master fader
BLACK_NOTE = 7                      # MIDI Mix third MUTE button, the director's black: black while held
OSC_IN, OSC_OUT = 8000, 8001
HIT_RISE = 0.03                     # seconds in which a hit rises: a rise in one frame is a jump in the picture
MIN_LEVEL = 0.001                   # under this /vj/level means Magic hears nothing
# Keys in the drop-down menu of the Input Sources window: down, down (Audio Output Device), right (into it),
# up (its last item, Restart Output Device), return.
RESTART_KEYS = (125, 125, 124, 126, 36)
PALETTE = {"Main": (1.0, 0.42, 0.16), "Accent": (0.08, 0.5, 1.0)}
# The further colours of S_Grade and how much of them it uses. These start values give the two colour picture.
GRADE_COLOURS = dict(PALETTE, Main2=PALETTE["Main"], Accent2=PALETTE["Accent"], Bg=(0.0, 0.0, 0.0))
GRADE_MIX = ("Spread", "Shade", "Pastel")
PROBE = ["Alive", "Beat", "Bpm", "Kick", "Snare", "Hat", "Bass", "Energy", "DeckA", "DeckB", "XfadeLate", "Level",
         "PowerA", "PowerB", "Dim", "Black"]

# Shader input (lower case, no spaces) -> Global. A look gets all of them; the grade keeps its own knobs.
AUDIO_LINKS = {n.lower(): n for n in ["Beat", "Kick", "Snare", "Hat", "Bass", "Energy", "Tension", "Drop"]}
LOOK_LINKS = dict(AUDIO_LINKS, parama="ParamA", paramb="ParamB")
GRADE_LINKS = dict(AUDIO_LINKS, **{(n + c).lower(): n + c for n in GRADE_COLOURS for c in "RGB"},
                   **{n.lower(): n for n in GRADE_MIX})


# The sound inputs of a shader read the live source that also drives the Globals. Overwrite 0: the newest samples
# stay at one end of the waveform, so it has no seam that moves.
SOUND_LINKS = {"InputWave": "layer:Source 0", "InputFFT": "layer:Source 0"}


# --- Globals (data) ----------------------------------------------------------

def calc(name, expr, value=0):
    return (name, value, "calc", [("Expression", expr)])


def osc(name, address):
    return (name, 0, "osc:/vj/" + address, [])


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
    # OSCSender sends a value only when it changes. A blip once a second sends the 0 of silence again: the director
    # reads exactly 0 as "Magic is deaf"
    out += [calc("Heard", "if (EnergyRaw > 0.001, EnergyRaw, if (floor(Time) != floor(TimeLag), 0.00001, 0))")]
    return out


def director_globals(looks):
    """What the director sends, and what holds when it stops: the look stays, nothing cuts, black and dim ease out."""
    out = [osc("AliveIn", "alive"), calc("AliveLag", "AliveIn"),
           calc("Ever", "max(y, if (AliveIn != AliveLag, 1, 0))"),
           calc("Stale", "if (AliveIn != AliveLag, 0, min(y + Dt, 9))"),
           calc("Alive", "if (Ever > 0.5 and Stale < 3, 1, 0)"),      # the director counts once a second
           osc("BeatIn", "beat"), calc("BeatLag", "BeatIn"), osc("BpmIn", "bpm"),
           calc("Bpm", "if (BpmIn > 20, BpmIn, 120)", 120),
           # free running at the last tempo; a new director value pulls the clock, a jump moves it
           calc("Beat", "if (Alive > 0.5 and BeatIn != BeatLag and abs(BeatIn - y - Dt*Bpm/60) > 0.5, BeatIn, "
                        "y + Dt*Bpm/60 + if (Alive > 0.5 and BeatIn != BeatLag, (BeatIn - y - Dt*Bpm/60)*0.2, 0))")]
    for name, address, expr in (
            ("Tension", "tension", "if (Alive > 0.5, {0}, y*exp(-Dt/2))"),
            ("Drop", "drop", "if (Alive > 0.5, {0}, y*exp(-Dt/0.5))"),
            ("ParamA", "paramA", "if (Ever > 0.5, {0}, 0.5)"),
            ("ParamB", "paramB", "if (Ever > 0.5, {0}, 0.5)"),
            ("Dim", "dim", "if (Alive > 0.5, {0}, if (Ever > 0.5, min(1, y + Dt/4), 1))"),
            ("Black", "black", "if (Alive > 0.5, {0}, max(0, y - Dt/4))"),
            ("Words", "words", "if (Alive > 0.5, {0}, max(0, y - Dt))"),
            ("Xfade", "xfade", "if (Alive > 0.5, {0}, if (y < 0.5, max(0, y - Dt/4), min(1, y + Dt/4)))")):
        out += [osc(name + "In", address), calc(name, expr.format(name + "In"))]
    for name, address, v in ([(n + c, n.lower() + c, v) for n, rgb in GRADE_COLOURS.items() for c, v in zip("RGB", rgb)]
                             + [(n, n.lower(), 0) for n in GRADE_MIX]):
        out += [osc(name + "In", address), calc(name, "if (Ever > 0.5, %sIn, %g)" % (name, v), v)]
    # XfadeLate is one frame behind Power, so a deck is running before it shows
    out += [calc("XfadeLate", "Xfade"), osc("Mode", "mode"), osc("WordMode", "wordMode"),
            osc("VariantA", "variantA"), osc("VariantB", "variantB")]
    for deck, shown in (("A", "Xfade < 0.999"), ("B", "Xfade > 0.001")):
        out += [osc("Deck%sIn" % deck, "deck" + deck),
                calc("Deck" + deck, "min(max(floor(Deck%sIn + 0.5), 0), %d)" % (deck, looks - 1)),
                calc("Deck%sLag" % deck, "Deck" + deck),
                calc("Warm" + deck, "if (Deck{0} != Deck{0}Lag, 0.5, max(0, y - Dt))".format(deck)),
                calc("Power" + deck, "if (%s or Warm%s > 0, 1, 0)" % (shown, deck), int(deck == "A"))]
    return out


def master_globals():
    """MIDI Mix failsafe. A fader reads 0 until it first moves, so it counts only from then on."""
    return [("MidiMaster", 0, None, []), ("MidiBlack", 0, None, []),
            calc("MasterMoved", "if (MidiMaster > 0, 1, y)"),
            # min, not product: the director also puts the master fader into /vj/dim
            calc("Level", "min(if (MasterMoved > 0.5, MidiMaster, 1), min(max(Dim, 0), 1)) * (1 - min(max(Black, 0), 1))"
                          " * if (MidiBlack > 0, 0, 1)", 1)]


def variant_global(n):
    return calc("Variant%d" % n, "if (DeckB == {0} and (Xfade > 0.5 or DeckA != {0}), VariantB, VariantA)".format(n))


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
    """A look whose file is not here is skipped, but keeps its number: the director counts the looks of looks.json.
    -> ({number: the look that shows instead}, the one message or [])."""
    here = [look for look in looks if not absent(look)]
    gone = {n: look for n, look in enumerate(looks) if absent(look)}
    if not gone:
        return {}, []
    if not here:
        raise ValueError("no look has its shader files: set VJ_SHADER_ROOT")
    shown = {n: next((x for x in here if x["family"] == look["family"]), here[0]) for n, look in gone.items()}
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


# --- Project -----------------------------------------------------------------

def build(looks, size=(1920, 1080), probe=False):
    """-> (project root, notes)."""
    b = m.Builder(syphon="VJ", size=size, fps=60, audio_device=AUDIO_DEVICE, osc_in=OSC_IN)
    show, mix = b.scene("Show"), b.scene("Stage")
    scenes, variants = [], []
    shown, notes = stand_ins(looks)
    for n, look in enumerate(looks):
        if look["id"] in m.modules_v3():          # Magic would draw that module instead of the scene
            raise ValueError("look id %r is a module name" % look["id"])
        s = b.scene(look["id"])
        chain, missing = look_steps(shown.get(n, look), n)
        notes += missing
        prev = None
        for name, isf, values in chain:
            links = dict(LOOK_LINKS, variant="Variant%d" % n)
            vals = dict(linked(isf, links) if isf else {}, **values)
            if n not in variants and any(isinstance(v, tuple) and v[0] == "global:Variant%d" % n for v in vals.values()):
                variants.append(n)
            prev = s.node(name, vals, inputs=[prev] if prev else [], isf=isf)
        s.output(prev)
        scenes.append(s)
    for spec in (audio_globals() + director_globals(len(looks)) + master_globals()
                 + [variant_global(n) for n in variants]):
        b.glob(*spec)

    decks = [mix.node("InputSelector", {"Input #": ("global:Deck" + d,)},
                      inputs=[mix.scene_module(s) for s in scenes], power=("global:Power" + d,)) for d in "AB"]
    transition = os.path.join(SHADERS, "S_Transition.fs")
    picture = mix.node("S_Transition", {"Progress": ("global:XfadeLate",), "Mode": ("global:Mode",)},
                       inputs=decks, isf=transition)
    # Words go in before the grade, so they are light of the same palette. W_words reads textImage: the stream of
    # words.py.
    stream = mix.node("SyphonClient", {"Server": WORDS_STREAM})
    shader = os.path.join(SHADERS, "W_words.fs")
    links = dict(LOOK_LINKS, wordlevel="Words", wordmode="WordMode")
    picture = mix.node("W_words", dict(linked(shader, links), **word_style()), inputs=[picture, stream], isf=shader)
    grade = os.path.join(SHADERS, "S_Grade.fs")
    if os.path.isfile(grade):
        picture = mix.node("S_Grade", linked(grade, GRADE_LINKS), inputs=[picture], isf=grade)
    else:
        notes.append("show chain: S_Grade.fs is missing")
    mix.output(picture)

    shader = os.path.join(SHADERS, "S_Safety.fs")
    safety = show.node("S_Safety", dict(linked(shader, {}), Level=("global:Level", [], 1)),
                       inputs=[show.scene_module(mix)], isf=shader)
    # /vj/level is what Magic hears on Source 0, so the director can warn when Magic is deaf
    sends = [("/vj/fps", "internal:Graphics FPS"), ("/vj/level", "global:Heard")] + [("/vj/probe/" + n, "global:" + n) for n in PROBE if probe]
    show.output(safety, *[show.node("OSCSender", {"IP Addr.": "127.0.0.1", "Port": str(OSC_OUT), "Message": address,
                                                  "Value": (source,)}) for address, source in sends])

    root = m.add_midi_in(b.build(), MIDI_DEVICE, channel=1, name="MIDI")
    root = m.edit_global(root, "MidiMaster", source="midi:MIDI:Control Change:%d" % MASTER_CC)
    root = m.edit_global(root, "MidiBlack", source="midi:MIDI:Note Velocity:%d" % BLACK_NOTE)
    return m.set_playlist(root, names=["Show"], seconds=36000, style=0), notes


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


def heard_level(address="/vj/level", seconds=8):
    """The first level above silence, else 0 after `seconds` (a gap between two songs passes), or None when
    another program (the director) has the port."""
    end, level = time.time() + seconds, 0.0
    while level <= MIN_LEVEL and time.time() < end:
        try:
            level = max(m.listen(OSC_OUT, 1).get(address, []), default=0.0)
        except OSError:
            return None
    return level


def open_show(path, level_address="/vj/level"):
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
        level = heard_level(level_address)
        if level is None or level > MIN_LEVEL:
            break
    return level


def update_manual():
    """MANUAL.md follows each build of the show. manual.py needs the packages of .venv."""
    venv = os.path.join(HERE, "..", ".venv", "bin", "python")
    python = venv if os.path.exists(venv) else sys.executable
    done = subprocess.run([python, os.path.join(HERE, "manual.py")], stderr=subprocess.PIPE, text=True)
    if done.returncode:             # before setup.sh, the packages are not there yet
        print("note: MANUAL.md is not up to date: %s" % (done.stderr.strip().splitlines() or ["manual.py failed"])[-1])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--size", default="1920x1080", type=m.parse_size)
    ap.add_argument("--out", default=os.path.join(HERE, "out", "Show.magic"))
    ap.add_argument("--looks", default=os.path.join(HERE, "looks.json"))
    ap.add_argument("--probe", action="store_true")
    ap.add_argument("--open", action="store_true", help="open in Magic and restart its audio output")
    a = ap.parse_args(argv)
    with open(a.looks, encoding="utf-8") as f:
        looks = json.load(f)["looks"]
    out = os.path.abspath(a.out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    root, notes = build(looks, a.size, a.probe)
    for note in notes:
        print("note:", note)
    problems = m.check(root, os.path.dirname(out))
    for level, message in problems:
        print("%s: %s" % (level, message))
    m.write(out, root)
    print("wrote %s: %d looks, %dx%d" % (out, len(looks), *a.size))
    if any(level == "error" for level, _ in problems):
        return 1
    if os.path.abspath(a.looks) == os.path.join(HERE, "looks.json"):     # a test build is not the show
        update_manual()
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
