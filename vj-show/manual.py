#!/usr/bin/env python3
"""Write vj-show/MANUAL.md from the data the show is built from. build.py runs it on each build.

    .venv/bin/python vj-show/manual.py

It also draws the thumbnails that are missing in docs/thumbs (one at a time). The name of a thumbnail holds a
hash of its shaders, so a changed look gets a new one.
"""
import hashlib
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
PY, DIRECTOR = ".venv/bin/python", "vj-show/director.py"
OPEN = "%s vj-show/build.py --open" % PY
DEAF_FIX = ("In Magic, open the menu **Window > Input Sources Window...**. Click the **drop-down button** (top "
            "right). Click **Audio Output Device**. Click **Restart Output Device**.")

# Names on the controller and what a control does. A new control in director.py without a text here stops the build.
BUTTONS = {             # key: (name, what it does, the light is on when)
    "next": ("NEXT", "Changes the look in %d beats. It also operates in HOLD, not in SAFE." % d.CHANGES["next"][0],
             "a change runs"),
    "hold": ("HOLD", "Keeps the look. No automatic changes. Push again to stop HOLD.", "HOLD is on"),
    "black": ("BLACK", "Black picture. Push again to get the picture back.", "BLACK is on"),
    "safe": ("SAFE", "Goes to the calm look %s and stays there. Push again to stop SAFE.", "SAFE is on"),
    "manual": ("MANUAL", "No automatic changes. NEXT, BACK, FORWARD and ARM CUT still operate.", "MANUAL is on"),
    "beat_one": ("BEAT ONE", "Push on the first beat of a bar. A known song keeps this correction.",
                 "each first beat"),
    "half": ("HALF", "Halves the tempo.", ""),
    "double": ("DOUBLE", "Doubles the tempo.", ""),
    "arm": ("ARM CUT", "The next drop is a hard cut. No other automatic change starts before it.",
            "a cut is armed"),
    "mark": ("MARK DROP", "Push on a drop. The show keeps this mark for the song.", ""),
    "back": ("BACK", "Goes to the chapter before.", "this is not the first chapter"),
    "forward": ("FORWARD", "Goes to the next chapter.", "this is not the last chapter"),
}
FADERS = {              # key: (name, what it does)
    "paramA": ("SETTING A", "Changes one property of the look. Each look uses it differently."),
    "paramB": ("SETTING B", "Changes a second property of the look."),
    "words": ("WORDS", "Brightness of the words."),
    "build": ("BUILD", "Makes tension by hand, as before a drop."),
    "dim": ("BRIGHTNESS", "Brightness of the whole picture."),
}
EVENTS = {              # key of d.CHANGES: when it happens
    "cut": "A drop in a known song, or a drop after ARM CUT",
    "drop": "A drop that the director hears live",
    "build": "A build starts (the sound rises before a drop)",
    "breakdown": "A breakdown starts (the kick drum goes away)",
    "song": "A new song starts, or the music stops",
    "groove": "The music stays the same for %d beats" % d.GROOVE_BEATS,
    "next": "You push NEXT",
    "safe": "You push SAFE",
    "chapter": "A new chapter starts",
}
MODES = {"dissolve": "soft blend", "wipe": "wipe", "cut": "hard cut"}


# --- Calculations -------------------------------------------------------------

def bullets(*items):
    return "\n".join("- " + item for item in items)


def table(head, rows):
    return "\n".join("| %s |" % " | ".join(str(c) for c in row) for row in [head, ["---"] * len(head), *rows])


def thumb(look, n):
    """Path of the thumbnail of a look."""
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


def start():
    install = ["**Install and check.** Run `vj-show/setup.sh install` one time. Then run `vj-show/setup.sh doctor`. "
               "Each `FAIL` line tells you the fix."] if (HERE / "setup.sh").exists() else []
    steps = install + [
        "**Connect.** Connect the %s with its cable. Play music. The sound of the computer must go to a Multi-Output "
        "Device that contains %s." % (d.CONTROLLER, d.DEVICE),
        "**Open the show.** Run `%s`. This builds the show, opens it in Magic and restarts the audio output of Magic. "
        "The terminal needs the macOS Accessibility permission." % OPEN,
        "**Read the last line.** `Magic hears level ...` is good. `Magic hears nothing` is bad: see the fix below.",
        "**Start the director.** Run `%s %s run`. Stop it with Control+C." % (PY, DIRECTOR),
    ]
    return ["## Start the show in %d steps" % len(steps),
            "Type each command in a terminal, in the folder of the project.",
            "\n".join("%d. %s" % (i + 1, s) for i, s in enumerate(steps)),
            "**Magic hears nothing (the picture does not move with the music):**\n" + DEAF_FIX,
            "Do this after each time that you open the show by hand."]


def controls(safe):
    strips = range(len(d.MUTE))
    side = {"back": "BANK left", "forward": "BANK right"}
    fader_keys = sorted((k for k, cc in d.FADERS.items() if cc != build.MASTER_CC), key=d.FADERS.get)
    master = [k for k, cc in d.FADERS.items() if cc == build.MASTER_CC]
    button = {note: "**%s**" % BUTTONS[k][0] for k, note in d.BUTTONS.items()}
    solo = ["light: " + d.CHAPTERS[i].name if i < len(d.CHAPTERS) else "" for i in strips]
    fader = ["**%s**" % FADERS[fader_keys[i]][0] if i < len(fader_keys) else "" for i in strips]
    sides = ["%s: **%s**" % (side[k], BUTTONS[k][0]) for k in side]
    picture = table(
        ["", *(str(i + 1) for i in strips), "Right side"],
        [["MUTE button", *(button.get(n, "") for n in d.MUTE), sides[0]],
         ["SOLO button", *solo, sides[1]],
         ["REC ARM button", *(button.get(n, "") for n in d.REC), ""],
         ["Fader", *fader, "Master fader: " + ", ".join("**%s**" % FADERS[k][0] for k in master)]])
    buttons = [[BUTTONS[k][0], BUTTONS[k][1] % safe if k == "safe" else BUTTONS[k][1], BUTTONS[k][2]]
               for k in d.BUTTONS]
    start_value = lambda k: "%d %%" % round(100 * d.DEFAULTS[k])
    faders = [[FADERS[k][0], FADERS[k][1], start_value(k)] for k in d.FADERS]
    return ["## The controls (%s)" % d.CONTROLLER, picture,
            "### Buttons", table(["Button", "What it does", "The light is on when"], buttons),
            bullets("The SOLO lights show the chapter.",
                    "You hear a drop before the director does? Push ARM CUT. Then push MARK DROP on the drop."),
            "### Faders", table(["Fader", "What it does", "Value before you move it"], faders),
            "### Wrong button numbers",
            "Run `%s %s learn` and follow the text. To go back to the factory map, delete "
            "`vj-show/data/midimix.json`." % (PY, DIRECTOR)]


def emergency(safe):
    return ["## Emergency", table(["Problem", "Do this"], [
        ["The picture must go away now", "Push **BLACK**. Or pull the **master fader** down."],
        ["The picture is too wild", "Push **SAFE**. The show goes to the look %s." % safe],
        ["This look must stay", "Push **HOLD**."],
        ["The director stopped or does strange things",
         "Stop it (Control+C). The picture holds its look, still moves with the music and never cuts. "
         "Then start it again."],
    ]), "Without the director, the master fader still operates, and BLACK is black only while you hold the button."]


def by_itself(looks):
    chapters = [[i + 1, c.name, "%d to %d" % c.minutes, "%d %%" % round(100 * c.energy), ", ".join(c.families),
                 ", ".join(str(n) for n in d.candidates(looks, c, "groove"))]
                for i, c in enumerate(d.CHAPTERS)]
    changes = [[EVENTS[event], MODES[mode], "%d beats" % beats if beats else "on the first beat of a bar"]
               for event, (beats, mode) in d.CHANGES.items()]
    return ["## What the show does by itself",
            "### Chapters",
            "The show has %d chapters in a fixed order. Each chapter has its own colours and looks." % len(d.CHAPTERS),
            table(["No.", "Chapter", "Minutes", "Brightness outside drops", "Families", "Look numbers"], chapters),
            bullets("A chapter ends after its longest time.",
                    "It can end after its shortest time, when a new song or a breakdown starts.",
                    "Silence does not count. The last chapter stays.",
                    "In a breakdown, the show uses calm looks (%s), if the chapter has them." % ", ".join(d.CALM)),
            "### Changes and cuts",
            table(["When", "How", "Length"], changes),
            bullets("Only a drop can be a hard cut.",
                    "A change never starts while a change runs.",
                    "HOLD, SAFE and MANUAL stop the automatic changes.")]


def words_and_memory():
    return ["## Words and song memory",
            "The director knows a song in two ways:",
            bullets("**You prepare your music folder before the show:** `%s %s index <music folder>`. You can stop "
                    "it. Run it again to continue. It reads these files: %s." % (PY, DIRECTOR, ", ".join(d.AUDIO)),
                    "**It remembers what it hears.** After an unknown song ends, the director saves it."),
            "For a known song, the director knows each drop before it comes, and cuts on it.",
            "Words on the screen:",
            bullets("A prepared song keeps its lyrics, if an online search found them.",
                    "For other songs, the director finds the song name online. Then it gets the lyrics.",
                    "Add `--no-network` to stop all online search.",
                    "No lyrics, no words.")]


def checklist():
    doctor = ["- [ ] `vj-show/setup.sh doctor` shows no `FAIL`."] if (HERE / "setup.sh").exists() else []
    return ["## Before the show", "\n".join(doctor + [
        "- [ ] The music folder is prepared (see Words and song memory).",
        "- [ ] No builds and no model jobs run on the computer.",
        "- [ ] The %s is connected. The director says `MIDI Mix connected`." % d.CONTROLLER,
        "- [ ] The show is open with `build.py --open`. The picture moves with the music.",
        "- [ ] The director runs. Its status line shows no `MAGIC HEARS NOTHING`.",
        "- [ ] The master fader is up. BLACK, HOLD, SAFE and MANUAL are off.",
        "- [ ] For a paid show: you checked the looks with a non-commercial licence in the list below.",
    ])]


def troubleshooting():
    return ["## Troubleshooting", table(["You see", "Do this"], [
        ["The picture does not move with the music, or `MAGIC HEARS NOTHING`", "Run `%s`, or: %s" % (OPEN, DEAF_FIX)],
        ["`no audio from %s`" % d.DEVICE, "Send the sound of the computer to a device that contains %s." % d.DEVICE],
        ["`MIDI Mix not found`", "Connect the %s. Start the director again." % d.CONTROLLER],
        ["The screen is black", "Look at the BLACK light. Move the master fader up."],
        ["The look never changes", "Look at the HOLD, SAFE and MANUAL lights. Make sure that the director runs."],
        ["Changes start on the wrong beat", "Push **BEAT ONE** on the first beat of a bar."],
        ["The motion is two times too fast or too slow", "Push **HALF** or **DOUBLE**."],
        ["`no words` when the director starts", "Run `vj-show/setup.sh install`."],
        ["Magic crashed", "Run `%s` again." % OPEN],
        ["The picture is slow", "Stop builds and model jobs on the computer."],
    ])]


def look_list(looks):
    out = ["## The looks",
           "A look is one picture. The number is the number that the director prints."]
    for family in dict.fromkeys(look["family"] for look in looks.values()):
        rows = []
        for n, look in looks.items():
            if look["family"] != family:
                continue
            picture = thumb(look, n)
            image = "![%s](%s)" % (look["id"], picture.relative_to(HERE)) if picture.exists() else ""
            note = " Non-commercial licence." if look.get("commercial") is False else ""
            rows.append([n, image, look["id"], plain_line(look, n) + note, ", ".join(look.get("chapters", []))])
        out += ["### %s" % family.capitalize(), table(["No.", "Picture", "Name", "What you see", "Chapters"], rows)]
    return out


def manual():
    """The text of MANUAL.md."""
    looks = d.load_looks()
    safe = looks[d.safe_look(looks)]["id"]
    parts = (["# Show manual",
              "<!-- vj-show/manual.py writes this file. Change manual.py, not this file. -->",
              "**Magic** draws the picture. The **director** listens to the music and decides what Magic shows. "
              "The **%s** is your controller." % d.CONTROLLER]
             + start() + controls(safe) + emergency(safe) + by_itself(looks) + words_and_memory() + checklist()
             + troubleshooting() + look_list(looks))
    return "\n\n".join(parts) + "\n"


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


def main():
    draw_thumbs(d.load_looks())
    MANUAL.write_text(manual(), encoding="utf-8")
    print("wrote %s" % os.path.relpath(MANUAL))


if __name__ == "__main__":
    main()
