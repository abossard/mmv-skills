#!/usr/bin/env python3
"""Write vj-show/MANUAL.md and the page docs/vj-show/index.html from the data the show is built from. build.py
runs it on each build.

    .venv/bin/python vj-show/manual.py

The pictures of the page are cut from the frames that were grabbed from Magic (out/evidence/final_*.png). Without
those frames, the pictures in docs/vj-show/img stay. A look without a real frame gets its thumbnail.

It also draws the thumbnails that are missing in docs/thumbs (one at a time). The name of a thumbnail holds a
hash of its shaders, so a changed look gets a new one.
"""
import hashlib
import html
import io
import json
import math
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / "tools")]
import build  # noqa: E402
import director as d  # noqa: E402

MANUAL, THUMBS = HERE / "MANUAL.md", HERE / "docs" / "thumbs"
THUMB_SIZE, THUMB_BEAT, THUMB_FPS = (192, 108), 97.1, 30     # a beat in the drop of the test song of render.py
PAGE, CSS = HERE.parent / "docs" / "vj-show" / "index.html", HERE / "manual.css"
IMG, EVIDENCE = PAGE.parent / "img", HERE / "out" / "evidence"
TILE, GAP, COLUMNS, ROWS, LABEL = (480, 270), 4, 3, 6, 18      # the sheets of grabbed frames; LABEL: rows to cut
PY, DIRECTOR = ".venv/bin/python", "vj-show/director.py"
SHOW, AGAIN = "vj-show/show", "%s %s run" % (PY, DIRECTOR)          # the whole show; the director alone
OPEN = "%s vj-show/build.py --open" % PY
RESTART = (             # (verb, what): the four clicks in Magic
    ("Open the menu", "Window > Input Sources Window..."),
    ("Click", "the drop-down button (top right)"),
    ("Click", "Audio Output Device"),
    ("Click", "Restart Output Device"),
)
DEAF_FIX = "In Magic: " + " ".join("%s **%s**." % click for click in RESTART)
NO_MOVEMENT = (         # (the step for no sound, the step for else)
    "Read the director status line. `silence` or a level below %d dB: select the Multi-Output Device as the sound "
    "output of the Mac." % round(20 * math.log10(d.SILENCE)),
    "Else restart the audio output of Magic.",
)
NO_MOVEMENT_TEXT = "1. %s 2. %s %s" % (*NO_MOVEMENT, DEAF_FIX)
SAFE_GOES = "Goes to the calm look %%s in %d beats. If a change runs, it starts after that change." % d.CHANGES["safe"][0]
EMERGENCY = (           # (key word, when, what to do). %s: the safe look
    ("BLACK", "The picture must go away now", "Push **BLACK**. Or pull the **master fader** down."),
    ("SAFE", "The picture is too wild", "Push **SAFE**. " + SAFE_GOES),
    ("HOLD", "This look must stay", "Push **HOLD**."),
    ("Director stuck", "The director stopped or does strange things",
     "Push **Control+C** in its terminal. Pull the **master fader** down first if the picture must stay dark: BLACK "
     "ends and the brightness goes to 100 %%. The look stays until you run `%s`, which picks a new look." % AGAIN),
)
WITHOUT = "No director: only the master fader and BLACK operate. BLACK is black only while you hold it."
SLOW_OPEN = "If this does not help, run `%s`. The picture stops while the show loads." % OPEN
TROUBLE = (             # (you see, do this). None: the steps of NO_MOVEMENT
    ("The picture does not move with the music, or `MAGIC HEARS NOTHING`", None),
    ("`no audio from %s`" % d.DEVICE, "Send the sound of the computer to a device that contains %s." % d.DEVICE),
    ("`MIDI Mix not found`, or the buttons do nothing",
     "Connect the %s. The director finds it by itself. Without it, the show runs by itself." % d.CONTROLLER),
    ("The screen is black", "BLACK light on: push **BLACK**. Else move the master fader up."),
    ("The look never changes", "Look at the HOLD, SAFE, MANUAL and ARM CUT lights. Push each button that has its "
     "light on. Make sure that the director runs."),
    ("Changes start on the wrong beat", "Push **BEAT ONE** on the first beat of a bar."),
    ("The motion is two times too fast or too slow", "Too fast: push **HALF**. Too slow: push **DOUBLE**."),
    ("`no words:` when the director starts", "Run `vj-show/setup.sh install`."),
    ("Magic crashed", "Run `%s` again." % OPEN),
    ("The picture is slow", "Stop builds and other heavy programs on the computer."),
)
NOW = (                 # (what, how you know it, an example line of the director)
    ("Chapter", "The SOLO light that is on.", ""),
    ("Look", "The last change line, `decks (12, 3) A dissolve`: the letter is the old side, so 3 is the new look. "
     "With no `dissolve` or `wipe` at the end (hard cut), the number at the letter is the look.",
     "  42.1s  124.0 BPM  drop      drop      chapter Blueprint  decks (12, 3) A dissolve"),
    ("Song", "The status line, each 5 seconds: `song <code>` for a known song (only with `--library`), else `song -`.",
     "  45.0s  124.0 BPM beat    93.0 groove    level -18.2 dB  song -  cpu  9.1%  Magic fps 60.0"),
    ("Song name", "Only with `--online`: `name: artist - title`, after a search.", "name: artist - title"),
)
NEED = ("You need: an Apple Silicon Mac, Magic and Homebrew. One command starts the show: `%s`. It installs the rest. "
        "It needs no option and nothing from an earlier run." % SHOW)
OPTIONS = (             # (option of the show command, what it adds). Without options nothing is kept and nothing is sent
    ("--words fast", "Words come sooner, about 2 s after the voice and not 5 s. Fewer words show."),
    ("--words light", "Words from one speech engine: little load for the Mac. Fewer words show."),
    ("--library", "Keeps the songs that it hears, and knows the songs of `%s %s index <music folder>`: position, drops, "
     "stored words, emotion." % (PY, DIRECTOR)),
    ("--online", "Song names (Shazam) and lyrics from the network. It sends sound and heard lines."),
    ("--midi-map vj-show/data/midimix.json", "The MIDI map that `%s %s learn` made." % (PY, DIRECTOR)),
    ("--size 1280x720", "Render size. Default: 1920x1080."),
    ("--dry-run", "Installs, checks and builds, then says what it found. Magic is not opened."),
)
END = "To end: pull the master fader down. Push Control+C. Stop Magic."
LAMPS = ("Chapter lights (SOLO 1 to %d)" % len(d.CHAPTERS),
         "The light that is on shows the chapter. A push does nothing while the emotion page is closed.")
EMOTIONS = json.loads(d.EMOTIONS_FILE.read_text())["emotions"]

# Names on the controller and what a control does. A new control in director.py without a text here stops the build.
BUTTONS = {             # key: (name, what it does, the light is on when)
    "next": ("NEXT", "Blends to a new look. The blend takes %d beats. It operates in HOLD, not in SAFE."
             % d.CHANGES["next"][0], "a change runs"),
    "hold": ("HOLD", "Keeps the look. No automatic changes. Push again to stop HOLD.", "HOLD is on"),
    "black": ("BLACK", "Black picture. Push again to get the picture back.", "BLACK is on"),
    "safe": ("SAFE", SAFE_GOES + " Push again to stop SAFE.", "SAFE is on"),
    "manual": ("MANUAL", "No automatic changes. NEXT, BACK, FORWARD and ARM CUT still operate.", "MANUAL is on"),
    "beat_one": ("BEAT ONE", "Push on the first beat of a bar. A known song keeps this correction.",
                 "flashes on beat one"),
    "half": ("HALF", "Halves the tempo. It stays until you push DOUBLE.", ""),
    "double": ("DOUBLE", "Doubles the tempo. It stays until you push HALF.", ""),
    "arm": ("ARM CUT", "The next drop is a hard cut. No other automatic change starts before it. Push again to "
            "cancel. It waits while HOLD or SAFE is on.", "a cut is armed"),
    "hide": ("HIDE WORD", "For a wrong word. Removes the words and does not show them again.", ""),
    "more": ("MORE WORDS", "Shorter pauses between the words. The proof of a word does not change.", ""),
    "fewer": ("FEWER WORDS", "Longer pauses between the words.", ""),
    "mark": ("MARK DROP", "Push on a drop. The picture changes now (a hard cut after ARM CUT or in a known song). The "
             "show keeps the mark for the song. No change while a change runs, in HOLD or SAFE, or in MANUAL without "
             "ARM CUT.", ""),
    "back": ("BACK", "Goes to the chapter before. In HOLD or SAFE, only the colours and the brightness change.",
             "this is not the first chapter"),
    "forward": ("FORWARD", "Goes to the next chapter. In HOLD or SAFE, only the colours and the brightness change.",
                "this is not the last chapter"),
    "feel": ("EMOTION PAGE", "Opens or closes the emotion page. On the page, SOLO 1 to 8, AUTO and NO EMOTION are the "
             "ten emotions.", "the page is open"),
    "auto": ("AUTO", "The emotion comes from the lyrics again.", "automatic"),
    "neutral": ("NO EMOTION", "No emotion: the colours of the chapter.", "no emotion by hand"),
}
FADERS = {              # key: (name, what it does)
    "paramA": ("SETTING A", "Changes one thing in the look, for example size or speed. Move it and watch."),
    "paramB": ("SETTING B", "Changes a second thing. Some looks do not use it."),
    "words": ("WORDS", "Brightness of the words."),
    "build": ("BUILD", "Raises the picture as before a drop. Put it back to zero after."),
    "dim": ("BRIGHTNESS", "Brightness of the whole picture."),
}
KNOBS = {               # key: (name, what it does)
    "pair": ("NEXT PAIR", "Turn right to go to the next colour pair of the chapter. Full left: no change. No "
             "effect while an emotion is on."),
    "hue": ("TURN HUE", "Turns the hue of all colours. Full left: the colours of the file."),
}
KNOB_CC = (16, 20, 24, 28, 46, 50, 54, 58)      # the top knob of each strip in the factory map
PUSHED = ("next", "safe")       # events of d.CHANGES that a button starts: the button cards say them
EVENTS = {              # key of d.CHANGES: when it happens
    "cut": "A drop in a known song, or a drop after ARM CUT",
    "drop": "A drop that the director hears live",
    "build": "A build starts (the sound rises before a drop)",
    "breakdown": "A breakdown starts (the kick drum goes away)",
    "song": "A new song starts, or the music stops",
    "groove": "No change for %d beats, in a normal part of the music" % d.GROOVE_BEATS,
    "chapter": "A new chapter starts",
    "feel": "The emotion changes. Some emotions have their own length and style",
}
MODES = {"dissolve": "soft blend", "wipe": "wipe", "cut": "hard cut"}


# --- Calculations -------------------------------------------------------------

def bullets(*items):
    return "\n".join("- " + item for item in items)


def table(head, rows):
    return "\n".join("| %s |" % " | ".join(str(c) for c in row) for row in [head, ["---"] * len(head), *rows])


def thumb(look, n):
    """Path of the thumbnail of a look."""
    if build.absent(look):          # this machine cannot draw it: the committed picture stays
        return next(iter(sorted(THUMBS.glob(look["id"] + "-*.jpg"))), THUMBS / (look["id"] + ".jpg"))
    digest = hashlib.sha1()
    for name, isf, values in build.look_steps(look, n)[0] + build.steps("shaders/S_Grade.fs"):
        digest.update((build.read_isf(isf) if isf else name).encode())
        digest.update(repr(values).encode())
    return THUMBS / ("%s-%s.jpg" % (look["id"], digest.hexdigest()[:8]))


def sentence(isf):
    """The first sentence of the description of a shader."""
    found = build.m.isf_header(build.read_isf(isf))
    return re.split(r"(?<=\.)\s", found[0].get("DESCRIPTION", ""))[0] if found else ""


def plain_line(look, n):
    """One line about the picture: our own generator says it; for a borrowed one, what the show does with it."""
    (name, isf, _), *rest = build.look_steps(look, n)[0]
    if name.startswith("G_"):
        text = re.sub(r"^\w+: ", "", sentence(isf))
        return text[:1].upper() + text[1:]
    extra = [sentence(path) for step, path, _ in rest if path and step != "F_Ink"]
    return " ".join(["A borrowed picture."] + extra)


def start_steps():
    """[(title, text)] of the start."""
    connect = ("Connect and play music", "In Audio MIDI Setup, make a Multi-Output Device with your speakers and %s. "
               "Select it as the sound output. Play music. If you have a %s, connect it with its cable."
               % (d.DEVICE, d.CONTROLLER))
    return [connect,
            ("Start the show", "Run `%s`. It installs what is missing, checks the Mac, builds the show, opens it in "
             "Magic, restarts the audio output of Magic and starts the director. The first run needs the network and "
             "takes some minutes. A `FAIL` line tells you the fix. The terminal needs the macOS Accessibility "
             "permission. `Magic hears level ...`: good. `Magic hears nothing`: restart the audio output. Stop the "
             "director with Control+C." % SHOW),
            ("Put the picture on the projector", "Use an extended desktop, not mirror. In Magic, push **Command+F** "
             "until the picture is on the projector. Do not close the Editor window: that stops Magic.")]


def open_step():
    """The number of the start step that opens the show."""
    return 1 + [title for title, _ in start_steps()].index("Start the show")


def card_keys():
    """The buttons that get their own text: all but the SOLO buttons, which LAMPS and the emotion table describe."""
    return [k for k, note in d.BUTTONS.items() if note not in d.SOLO]


def pad_name(key):
    note = d.BUTTONS[key]
    return "SOLO %d" % (d.SOLO.index(note) + 1) if note in d.SOLO else BUTTONS[key][0]


def emotion_rows():
    """(button on the emotion page, emotion) in the order of the buttons."""
    return [(pad_name(key), emotion) for key, emotion in zip(d.PADS, EMOTIONS)]


def chapter_faders():
    """(the faders of the strips from left to right, the master faders)."""
    strips = sorted((k for k, cc in d.FADERS.items() if cc != build.MASTER_CC), key=d.FADERS.get)
    return strips, [k for k, cc in d.FADERS.items() if cc == build.MASTER_CC]


def knob_strips():
    """{strip: knob key}."""
    return {KNOB_CC.index(cc): key for key, cc in d.KNOBS.items()}


def button_text(key, safe):
    return BUTTONS[key][1] % safe if key == "safe" else BUTTONS[key][1]


def safe_name(looks):
    n = d.safe_look(looks)
    return "%d (%s)" % (n, looks[n]["id"])


def emergency_rows(safe):
    return [(key, when, do % safe if key == "SAFE" else do) for key, when, do in EMERGENCY]


def manual():
    """The text of MANUAL.md: the short form. The page has the rest."""
    safe = safe_name(d.load_looks())
    strips = range(len(d.MUTE))
    side = {"back": "BANK left", "forward": "BANK right"}
    fader_keys, master = chapter_faders()
    button = {d.BUTTONS[k]: "**%s**" % BUTTONS[k][0] for k in card_keys()}
    solo = ["light: " + d.CHAPTERS[i].name if i < len(d.CHAPTERS) else "" for i in strips]
    fader = ["**%s**" % FADERS[fader_keys[i]][0] if i < len(fader_keys) else "" for i in strips]
    sides = ["%s: **%s**" % (side[k], BUTTONS[k][0]) for k in side]
    knob = ["**%s**" % KNOBS[knob_strips()[i]][0] if i in knob_strips() else "" for i in strips]
    parts = [
        "# Show manual",
        "<!-- vj-show/manual.py writes this file. Change manual.py, not this file. -->",
        "## Start",
        "```sh\n%s\n```" % SHOW,
        "%s Type each command in a terminal, in the mmv-skills folder." % NEED,
        "\n".join("%d. **%s.** %s" % (i + 1, *step) for i, step in enumerate(start_steps())),
        END,
        "## Alternatives",
        "Use an option only if you want the other behaviour.",
        table(["`%s` and" % SHOW, "Adds"], [["`%s`" % name, what] for name, what in OPTIONS]),
        "**Magic** draws the picture. The **director** listens to the music and decides what Magic shows. "
        "The **%s** is your controller, if you have one." % d.CONTROLLER,
        "All of it in pictures, with a cue card to print: [docs/vj-show/index.html](../docs/vj-show/index.html).",
        "## What plays now",
        bullets(*("**%s:** %s" % (what, how) for what, how, _ in NOW)),
        "```\n%s\n```" % "\n".join(line for _, _, line in NOW if line),
        "## No movement",
        "The picture does not move with the music:",
        "1. %s\n2. %s %s" % (*NO_MOVEMENT, DEAF_FIX),
        SLOW_OPEN,
        "Restart the audio output after each time that you open the show by hand.",
        "## Controls (%s)" % d.CONTROLLER,
        table(["", *(str(i + 1) for i in strips), "Right side"],
              [["Top knob", *knob, ""],
               ["MUTE button", *(button.get(n, "") for n in d.MUTE), sides[0]],
               ["SOLO button", *solo, sides[1]],
               ["REC ARM button", *(button.get(n, "") for n in d.REC), ""],
               ["Fader", *fader, "Master fader: " + ", ".join("**%s**" % FADERS[k][0] for k in master)]]),
        "%s: %s" % LAMPS,
        "## Emotions",
        "With `--library`, the show takes the emotion from the lyrics of a known song. To choose one: push **%s**, then "
        "push a button of this table. Push it again to go back to automatic." % BUTTONS["feel"][0],
        table(["Button", *(button for button, _ in emotion_rows())],
              [["Emotion", *(e["id"] for _, e in emotion_rows())]]),
        "## Emergency",
        table(["Problem", "Do this"], [row[1:] for row in emergency_rows(safe)]),
        WITHOUT,
    ]
    return "\n\n".join(parts) + "\n"


# --- Calculations: the page ----------------------------------------------------

def rich(text):
    """The **bold** and `code` of the texts above, as HTML."""
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", html.escape(text, quote=False))
    return re.sub(r"`(.+?)`", r"<code>\1</code>", text)


def picture(look, n):
    """The picture of a look in the page folder: the real frame, or else its thumbnail."""
    real = IMG / (look["id"] + ".jpg")
    return real if real.exists() else IMG / thumb(look, n).name


def image(look, n):
    return '<img src="img/%s" width="480" height="252" alt="%s">' % (
        picture(look, n).name, html.escape(plain_line(look, n) or look["id"]))


def section(anchor, title, *body):
    return '<section id="%s"><h2>%s</h2>\n%s\n</section>' % (anchor, title, "\n".join(body))


def div(cls, *body):
    return '<div class="%s">%s</div>' % (cls, "".join(body))


def flow(*boxes):
    return div("flow", '<span class="arrow">&#8594;</span>'.join(
        div("node", "<b>%s</b><span>%s</span>" % box) for box in boxes))


def svg_text(x, y, text, cls):
    return '<text x="%g" y="%g" class="%s">%s</text>' % (x, y, cls, html.escape(text))


def svg_key(x, y, cls):
    return '<rect x="%g" y="%g" width="96" height="66" rx="9" class="key %s"/>' % (x, y, cls)


def svg_button(x, y, caption, label, cls):
    words = label.split()
    lines = [svg_text(x + 48, y + 42 - 7 * (len(words) - 1) + 18 * i, w, "name") for i, w in enumerate(words)]
    return svg_key(x, y, cls) + svg_text(x + 48, y + 17, caption, "cap") + "".join(lines)


def svg_fader(x, top, key, height):
    bottom = height - 42
    y = bottom - 11 - d.DEFAULTS[key] * (bottom - top - 22)
    return ('<path d="M%g %gV%g" class="track"/>' % (x + 50, top, bottom)
            + '<rect x="%g" y="%g" width="50" height="22" rx="4" class="handle"/>' % (x + 25, y - 11)
            + svg_text(x + 50, height - 16, FADERS[key][0], "name"))


def controller_panel(strips, side, height):
    """One part of the MIDI Mix as SVG: the strips, and with `side` the BANK buttons and the master fader. It shows
    only what the show uses; an unused button is an empty outline."""
    by_note = {note: key for key, note in d.BUTTONS.items()}
    fader_keys, master = chapter_faders()
    width = 16 + 100 * len(strips) + (112 if side else 0)
    out = ['<svg viewBox="0 0 %d %d" role="img" aria-label="%s, strips %d to %d" style="flex-grow:%d">'
           % (width, height, d.CONTROLLER, strips[0] + 1, strips[-1] + 1, width),
           '<rect x="1" y="1" width="%d" height="%d" rx="16" class="body"/>' % (width - 2, height - 2)]
    for column, i in enumerate(strips):
        x = 8 + 100 * column
        knob = knob_strips().get(i)                 # the head of a strip: its top knob, if the show uses it
        head = (KNOBS[knob][0], "name") if knob else (str(i + 1), "number")
        out.append(svg_text(x + 50, 28, *head))
        for y, caption, notes in ((40, "MUTE", d.MUTE), (188, "REC ARM", d.REC)):
            key = by_note.get(notes[i])
            out.append(svg_button(x + 2, y, caption, BUTTONS[key][0], "k-" + key) if key
                       else svg_key(x + 2, y, "off"))
        if i < len(d.CHAPTERS):
            chapter = d.CHAPTERS[i]
            out += [svg_button(x + 2, 114, "SOLO light", chapter.name, "lamp"),
                    '<rect x="%g" y="170" width="70" height="6" rx="3" fill="#%s"/>'
                    % (x + 15, d.PALETTES[chapter.name][0][0])]
        else:
            out.append(svg_key(x + 2, 114, "off"))
        if i < len(fader_keys):
            out.append(svg_fader(x, 270, fader_keys[i], height))
    if side:
        x = 8 + 100 * len(strips) + 6
        out += [svg_button(x + 2, 40, "BANK left", BUTTONS["back"][0], "k-back"),
                svg_button(x + 2, 114, "BANK right", BUTTONS["forward"][0], "k-forward"),
                svg_text(x + 50, 228, "MASTER", "cap")]
        out += [svg_fader(x, 242, key, height) for key in master]
    return "".join(out) + "</svg>"


def controller(height=470):
    """The MIDI Mix. A lower height gives shorter faders."""
    strips = range(len(d.MUTE))
    half = len(strips) // 2
    return div("mix", controller_panel(strips[:half], False, height), controller_panel(strips[half:], True, height))


def swatches(palettes):
    """The colour sets of a chapter with their labels."""
    rows = [div("pair", "<span></span><span>main</span><span>accent</span>")]
    rows += [div("pair", "<span>set %d</span>" % (i + 1),
                 *('<i style="background:#%s" title="#%s"></i>' % (c, c) for c in pair))
             for i, pair in enumerate(palettes)]
    return div("colours", *rows)


def timeline():
    segments = []
    for i, c in enumerate(d.CHAPTERS):
        bars = "".join('<i style="background:linear-gradient(90deg,#%s,#%s)"></i>' % p for p in d.PALETTES[c.name])
        segments.append('<a href="#chapter-%d" style="flex-grow:%d">%s<b>%d</b><span>%s</span></a>'
                        % (i + 1, sum(c.minutes), bars, i + 1, c.name))
    return div("timeline", *segments)


def click_list():
    return "<ol>%s</ol>" % "".join("<li>%s <b>%s</b></li>" % (verb, html.escape(what)) for verb, what in RESTART)


def movement_steps():
    return "<ol><li>%s</li><li>%s%s</li></ol>" % (rich(NO_MOVEMENT[0]), rich(NO_MOVEMENT[1]), click_list())


def emergency_html(looks):
    safe = d.safe_look(looks)
    cards = []
    for key, when, do in emergency_rows(safe_name(looks)):
        shot = image(looks[safe], safe) if key == "SAFE" else ""
        cards.append(div("alarm a-" + key.split()[-1].lower(), "<strong>%s</strong><em>%s</em><p>%s</p>"
                         % (key, when, rich(do)), shot))
    cards.append(div("alarm a-deaf", "<strong>No movement</strong>", movement_steps()))
    return section("emergency", "Emergency", div("alarms", *cards), "<p>%s</p>" % WITHOUT)


def clicks():
    return '<ol class="clicks">%s</ol>' % "".join(
        "<li><span>%s</span><b>%s</b></li>" % (verb, html.escape(what)) for verb, what in RESTART)


def start_html():
    cards = ['<li class="card"><b class="big">%d</b><h3>%s</h3><p>%s</p></li>' % (i + 1, title, rich(text))
             for i, (title, text) in enumerate(start_steps())]
    return section(
        "start", "Start", "<pre>%s</pre>" % SHOW, "<p><b>%s</b></p>" % rich(NEED),
        "<p>Type each command in a terminal, in the mmv-skills folder.</p>",
        '<ol class="steps">%s</ol>' % "".join(cards), "<p><b>%s</b></p>" % END,
        "<h3>Alternatives</h3>", "<p>Use an option only if you want the other behaviour.</p>",
        "<ul><li>%s</li></ul>" % "</li><li>".join(rich("`%s %s`: %s" % (SHOW, name, what)) for name, what in OPTIONS),
        div("restart", "<h3>Restart the audio output</h3>", clicks(),
            "<p>The open command of step %d does this. Do it after each time that you open the show by hand.</p>"
            % open_step()))


def now_html():
    cards = [div("card", "<h3>%s</h3><p>%s</p>" % (what, rich(how)),
                 "<pre>%s</pre>" % html.escape(line.strip()) if line else "") for what, how, line in NOW]
    return section("now", "What plays now", div("now", *cards))


def controller_html(looks):
    safe = safe_name(looks)
    buttons = [div("card k-%s" % key, "<h3>%s</h3><p>%s</p>" % (name, button_text(key, safe)),
                   "<small>Light: %s</small>" % light if light else "")
               for key, (name, _, light) in ((k, BUTTONS[k]) for k in card_keys())]
    buttons.append(div("card", "<h3>%s</h3><p>%s</p>" % LAMPS))
    faders, knobs = ([div("card", "<h3>%s</h3><p>%s</p><small>Before you move it: %d %%</small>"
                          % (*texts[key], round(100 * d.DEFAULTS[key]))) for key in keys]
                     for texts, keys in ((FADERS, d.FADERS), (KNOBS, d.KNOBS)))
    return section(
        "controls", d.CONTROLLER, controller(), "<h3>Buttons</h3>", div("cards", *buttons),
        "<p>You hear a drop before the director does? Push <b>ARM CUT</b>. Then push <b>MARK DROP</b> on the drop.</p>",
        "<h3>Faders</h3>", div("cards", *faders), "<h3>Knobs</h3>", div("cards", *knobs),
        "<p>%s</p>" % rich("A button does the wrong thing: run `%s %s learn`, move each control when asked, then run "
                           "`%s --midi-map vj-show/data/midimix.json`. Magic still uses the factory numbers for BLACK "
                           "and the master fader." % (PY, DIRECTOR, SHOW)))


def chapters_html():
    rows = []
    for i, c in enumerate(d.CHAPTERS):
        rows.append(
            '<li id="chapter-%d" class="chapter" style="--main:#%s;--accent:#%s">' % (i + 1, *d.PALETTES[c.name][0])
            + '<b class="big">%d</b>' % (i + 1)
            + div("who", "<h3>%s</h3><p>%d to %d min</p><p>%s</p>" % (c.name, *c.minutes, ", ".join(c.families)))
            + swatches(d.PALETTES[c.name])
            + div("meter", '<i style="width:%d%%"></i><span>Brightness %d %%</span>' % ((round(100 * c.energy),) * 2))
            + "</li>")
    low, high = (sum(c.minutes[k] for c in d.CHAPTERS) for k in (0, 1))
    return section(
        "chapters", "%d chapters" % len(d.CHAPTERS),
        "<p>Fixed order. %d to %d minutes. The last chapter stays.</p>" % (low, high), timeline(),
        "<ul>%s</ul>" % "".join("<li>%s</li>" % t for t in (
            "A chapter ends after its longest time.",
            "It can end after its shortest time, when a new song or a breakdown starts.",
            "Silence does not count.",
            "Each chapter has colour sets: one main colour and one accent colour. A drop or a new song selects the "
            "next set.",
            "To change the colours, edit <code>vj-show/%s</code> and save it. The director reads it while it runs."
            % d.PALETTE_FILE.name,
            "One look family stays for %d to %d beats. Inside that time, the changes of the music select another "
            "look of the family." % (min(c.hold for c in d.CHAPTERS), max(c.hold for c in d.CHAPTERS)))),
        '<ol class="chapters">%s</ol>' % "".join(rows))


def auto_html():
    rows = []
    for event, (beats, mode) in ((e, v) for e, v in d.CHANGES.items() if e not in PUSHED):
        ticks = "".join('<i class="on"></i>' if k < beats else "<i></i>" for k in range(16))
        rows.append(
            '<li class="change">'
            + div("when", EVENTS[event]) + '<span class="arrow">&#8594;</span>'
            + div("how", '<span class="glyph %s"></span><b>%s</b>' % (mode, MODES[mode]))
            + div("length", div("ticks", ticks) if beats else "",
                  "<span>%s</span>" % ("%d beats" % beats if beats else "on the first beat of a bar"))
            + "</li>")
    return section(
        "auto", "What the show does by itself", '<ol class="changes">%s</ol>' % "".join(rows),
        "<ul><li>Only a drop can be a hard cut.</li><li>A change never starts while a change runs.</li>"
        "<li>HOLD, SAFE and MANUAL stop the automatic changes.</li>"
        "<li>The last %d beats before a drop in a known song are near black.</li>"
        "<li>In a breakdown, the show uses calm looks (%s), if the chapter has them.</li></ul>"
        % (d.DARK_BEATS, ", ".join(d.CALM)))


def emotions_html():
    cards = []
    for button, e in emotion_rows():
        chips = "".join('<i style="flex:1;height:56px;border-radius:6px;background:%s;box-shadow:inset 0 -12px 0 %s,'
                        'inset 0 -24px 0 %s" title="%s"></i>'
                        % (p["bg"], p["accent"], p["main"], ground) for ground, p in e["palettes"].items())
        cards.append(div("card", "<h3>%s</h3><p>Button: <b>%s</b></p>" % (e["id"], button),
                         '<div style="display:flex;gap:4px">%s</div>' % chips,
                         "<small>Grounds: %s</small>" % ", ".join(e["palettes"])))
    return section(
        "emotions", "Emotions",
        "<p>%s</p>" % rich("With `--library`, the show takes the emotion from the lyrics of a known song. Weak proof "
                           "gives no emotion. To choose one: push **%s**, then push the button of the emotion. Push it again to go back "
                           "to automatic." % BUTTONS["feel"][0]),
        "<p>%s</p>" % rich("For the automatic emotion, run `%s vj-show/emotion.py --prepare` after the index." % PY),
        div("cards", *cards))


def memory_html():
    return section(
        "words", "Words and song memory",
        "<p>%s</p>" % rich("Without an option, the show knows only the sound that plays. It needs no preparation, keeps "
                           "no song and sends nothing."),
        "<ul><li>%s</li></ul>" % "</li><li>".join(map(rich, (
            "A word shows only with proof: speech engines of different families heard the same word at the same "
            "place (with `--words light`, one engine that is very sure), or lyrics confirm it. No proof, no words.",
            "Words come some seconds after you hear them. Only English words show.",
            "A quiet voice gives dimmer words."))),
        "<h3>The library</h3>",
        flow(("Music folder", "before the show"), ("Index", "beats, drops, words"), ("Known song", "cuts on each drop")),
        "<p>%s</p>" % rich("`%s %s index <music folder>`, then `%s --library`." % (PY, DIRECTOR, SHOW)),
        "<ul><li>%s</li></ul>" % "</li><li>".join(map(rich, (
            "You can stop the index. Run it again to continue. It makes the words of each song with the speech "
            "engines: this takes longest. Add `--online` to fetch lyrics.",
            "It reads mp3, m4a, wav, flac and other audio files.",
            "A song position alone never shows a live word. Stored words show while a voice is heard."))))


def check_html(looks):
    doctor = ["`vj-show/setup.sh doctor` shows no `FAIL`."]
    nc = [str(n) for n, look in looks.items() if look.get("commercial") is False]
    paid = ["For a paid show: looks %s are non-commercial. Get permission, or remove them from `vj-show/looks.json` "
            "and open the show again." % ", ".join(nc)] if nc else []
    items = doctor + [
        "No builds and no other heavy programs run on the computer.",
        "The %s is connected. The director says `MIDI Mix connected`." % d.CONTROLLER,
        "The show is open with the open command of step %d. The picture moves with the music." % open_step(),
        "The picture is on the projector.",
        "The director runs. Its status line shows no `MAGIC HEARS NOTHING`.",
        "The master fader is up. BLACK, HOLD, SAFE and MANUAL are off.",
    ] + paid
    cards = [div("card", "<h3>%s</h3>" % rich(see),
                 "<p>%s</p>" % rich(do) if do else movement_steps() + "<p>%s</p>" % rich(SLOW_OPEN))
             for see, do in TROUBLE]
    return (section("check", "Before the show", '<ul class="check">%s</ul>' % "".join(
                '<li><label><input type="checkbox"><span>%s</span></label></li>' % rich(t) for t in items))
            + section("trouble", "If you see this", div("cards", *cards)))


def cue_html(looks):
    """The one page to print."""
    safe = safe_name(looks)
    commands = ["<li><b>%s</b> <code>%s</code></li>" % (title, command) for title, command in (
        ("Start the show", SHOW), ("Start the director again", AGAIN))]
    alarms = "".join("<tr><th>%s</th><td>%s</td></tr>" % (when, rich(do)) for _, when, do in emergency_rows(safe))
    tabled = ("black", "hold", "safe")          # the table says what these do
    words = ("hide", "more", "fewer")           # one line, so that the card stays on one page
    keys = "".join("<li><b>%s</b> %s</li>" % (BUTTONS[k][0], button_text(k, safe)) for k in card_keys()
                   if k not in tabled + words + ("auto", "neutral"))
    keys += "<li><b>HIDE, MORE, FEWER WORDS</b> Control words.</li>"
    keys += "<li><b>%s</b> Push again to stop.</li>" % ", ".join(BUTTONS[k][0] for k in tabled)
    faders = "".join("<li><b>%s</b> %s</li>" % FADERS[k] for k in d.FADERS)
    faders += "<li><b>%s</b> Change the colours.</li>" % ", ".join(KNOBS[k][0] for k in d.KNOBS)
    now = "".join("<li><b>%s:</b> %s</li>" % (what, rich(how)) for what, how, _ in NOW)
    return section(
        "cue", "Cue card",
        '<button type="button" onclick="window.print()">Print this card</button>',
        div("paper",
            "<h1>VJ show cue card</h1>",
            "<ol>%s</ol>" % "".join(commands),
            controller(390),
            '<ul class="keys">%s%s<li><b>%s</b> %s</li></ul>' % (keys, faders, *LAMPS),
            "<table>%s<tr><th>No movement</th><td>%s</td></tr></table>" % (alarms, rich(NO_MOVEMENT_TEXT)),
            "<h3>What plays now</h3><ul>%s</ul>" % now,
            "<p><b>%s</b></p>" % WITHOUT))


def gallery_html(looks):
    groups = []
    for family in dict.fromkeys(look["family"] for look in looks.values()):
        cards = ['<figure id="look-%d">%s<figcaption><b>%d</b><span>%s</span>%s</figcaption></figure>'
                 % (n, image(look, n), n, look["id"],
                    "<small>non-commercial</small>" if look.get("commercial") is False else "")
                 for n, look in looks.items() if look["family"] == family]
        groups.append('<h3 id="%s">%s</h3>%s' % (family, family.capitalize(), div("gallery", *cards)))
    jump = "".join('<a href="#%s">%s</a>' % (f, f) for f in dict.fromkeys(x["family"] for x in looks.values()))
    start = "".join('<i style="background:rgb(%d,%d,%d)"></i>' % tuple(round(255 * v) for v in rgb)
                    for rgb in build.PALETTE.values())
    return section(
        "looks", "%d looks" % len(looks),
        '<p><a href="#now">Which look plays now?</a></p>',
        '<p class="start-colours">The pictures show the start colours %s. In the show, the chapter sets the colours.</p>'
        % start,
        div("jump", jump), *groups)


def page():
    """The text of docs/vj-show/index.html."""
    looks = d.load_looks()
    menu = (("start", "Start"), ("emergency", "Emergency"), ("now", "Now playing"), ("controls", d.CONTROLLER),
            ("chapters", "Chapters"), ("emotions", "Emotions"), ("auto", "Automatic"), ("check", "Checklist"), ("trouble", "Problems"),
            ("cue", "Cue card"), ("looks", "Looks"))
    return "\n".join([
        "<!doctype html>",
        "<!-- vj-show/manual.py writes this file. Change manual.py, not this file. -->",
        '<html lang="en"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        '<title>VJ show manual</title><link rel="icon" href="data:,">',
        "<style>\n%s</style></head><body>" % CSS.read_text(encoding="utf-8"),
        "<nav>%s</nav>" % "".join('<a href="#%s">%s</a>' % item for item in menu),
        "<header><h1>VJ show</h1>",
        "<p>Music &#8594; director &#8594; Magic. You control it with the <b>%s</b>.</p></header><main>"
        % d.CONTROLLER,
        start_html(), emergency_html(looks), now_html(), controller_html(looks), chapters_html(), emotions_html(), auto_html(),
        memory_html(), check_html(looks), cue_html(looks), gallery_html(looks),
        "</main></body></html>",
    ]) + "\n"


# --- Actions ------------------------------------------------------------------

def still(render, ctx, look, n):
    """One frame of a look with the test song of render.py, its links applied."""
    music = dict(render.score(THUMB_BEAT), ParamA=0.5, ParamB=0.5, Variant=0.0)
    stages = []
    for _, isf, values in build.look_steps(look, n)[0]:
        names = {}
        for i in build.m.isf_header(build.read_isf(isf))[0].get("INPUTS", []):
            label = i.get("LABEL") or i["NAME"]
            names[label[:1].upper() + label[1:]] = i["NAME"]        # build.tuned uses the name Magic saves
        fixed = {}
        for key, value in values.items():
            if isinstance(value, tuple):
                x = music.get(value[0].removeprefix("global:").removesuffix(str(n)), 0.0)
                value = eval(value[1][0][1], {"x": x}) if value[1] else x
            fixed[names.get(key, key)] = value
        stages.append((Path(isf), fixed))
    stages += render.parse_chain("S_Grade")
    size = tuple(2 * v for v in THUMB_SIZE)
    return render.measure(ctx, stages, size, {}, {}, THUMB_FPS, [THUMB_BEAT], 0, 0, 1)[0][0]


def draw_thumbs(looks):
    """Draws the missing thumbnails and removes the old ones. A look that render.py cannot draw stays without."""
    wanted = {thumb(look, n): (n, look) for n, look in looks.items()}
    THUMBS.mkdir(parents=True, exist_ok=True)
    for path in THUMBS.glob("*.jpg"):
        if path not in wanted:
            path.unlink()
    missing = [path for path in wanted if not path.exists()]
    if not missing:
        return
    try:
        import moderngl
        import render
        from PIL import Image
        ctx = moderngl.create_standalone_context(require=410)
        ctx.gc_mode = "auto"
    except Exception as e:
        print("manual: no thumbnails drawn:", e)
        return
    for path in missing:
        n, look = wanted[path]
        try:
            image = Image.fromarray(still(render, ctx, look, n))
            image.resize(THUMB_SIZE, Image.Resampling.LANCZOS).save(path, quality=80)
            print("manual: drew %s" % path.name, flush=True)
        except Exception as e:
            print("manual: no thumbnail for %s: %s" % (look["id"], str(e).splitlines()[0]), flush=True)


def grabbed_frames():
    """{look id: picture} cut from the sheets of frames grabbed from Magic. A tile has the label of its look."""
    listing = EVIDENCE / "final_looks.json"
    if not listing.exists():
        return {}
    from PIL import Image
    sheets, frames = {}, {}
    for i, entry in enumerate(json.loads(listing.read_text())):
        number, place = divmod(i, COLUMNS * ROWS)
        path = EVIDENCE / ("final_%d.png" % number)
        if number not in sheets:
            sheets[number] = Image.open(path).convert("RGB") if path.exists() else None
        if sheets[number] is None or sheets[number].width != COLUMNS * TILE[0] + (COLUMNS - 1) * GAP:
            print("manual: no frame for %s: %s does not fit" % (entry["id"], path.name))
            continue
        row, column = divmod(place, COLUMNS)
        x, y = column * (TILE[0] + GAP), row * (TILE[1] + GAP)
        frames[entry["id"]] = sheets[number].crop((x, y + LABEL, x + TILE[0], y + TILE[1]))
    return frames


def save_pictures(looks):
    """docs/vj-show/img gets one picture for each look and nothing else."""
    IMG.mkdir(parents=True, exist_ok=True)
    frames = grabbed_frames()
    for n, look in looks.items():
        if look["id"] in frames:
            data = io.BytesIO()
            frames[look["id"]].save(data, "JPEG", quality=82, optimize=True)
            path = IMG / (look["id"] + ".jpg")
            if not path.exists() or path.read_bytes() != data.getvalue():
                path.write_bytes(data.getvalue())
        elif not picture(look, n).exists() and thumb(look, n).exists():
            picture(look, n).write_bytes(thumb(look, n).read_bytes())
    wanted = {picture(look, n) for n, look in looks.items()}
    for path in IMG.glob("*.jpg"):
        if path not in wanted:
            path.unlink()


def main():
    looks = d.load_looks()
    draw_thumbs(looks)
    save_pictures(looks)
    for path, text in ((MANUAL, manual()), (PAGE, page())):
        path.write_text(text, encoding="utf-8")
        print("wrote %s" % os.path.relpath(path))


if __name__ == "__main__":
    main()
