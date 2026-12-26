#!/usr/bin/env python3
"""Records the demo videos of the live show: it plays an excerpt of a song into BlackHole, operates the MIDI Mix over
the IAC Driver on the beats, and records Magic's picture with that excerpt as the sound track.

It needs ffmpeg, the packages of requirements.txt, and vj-show/data: the tempo and song parts that the removed
automatic show kept for the songs of this Mac. Videos: vj-show/out/demo/ (not in git).

    .venv/bin/python vj-show/demo/demo_director.py [VIDEO ...] [--beats N]      (default: every video, whole)
"""
import argparse
import glob
import json
import os
import queue
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

import mido
import numpy as np
import sounddevice
import syphon
from Foundation import NSDate, NSRunLoop
from PIL import Image, ImageDraw, ImageFont
from syphon.utils.raw import copy_mtl_texture_to_bytes

DEMO = Path(__file__).resolve().parent
ROOT = DEMO.parent.parent
OUT = ROOT / "vj-show" / "out" / "demo"
sys.path.insert(0, str(ROOT / "vj-show"))
import live_show as live  # noqa: E402

W, H, FPS, RATE = 1280, 720, 30, 48000
BUS = "IAC Driver MagicBus"
FONT = "/System/Library/Fonts/Helvetica.ttc"
TOP = dict(zip([name for name, _ in live.KNOBS], live.TOP))
BANK_NAMES = ("tunnels and terrain", "fluids and particles", "fractals and liquids", "Magic generators", "void",
              "signal and light", "terrain and ribbons", "full screen: love, longing", "full screen: betrayal, euphoria")


# --- songs ------------------------------------------------------------------------------------------------------

def song(title, before):
    """(path, bpm, start second, name) of the excerpt that starts `before` beats ahead of the first built drop."""
    for f in glob.glob(str(ROOT / "vj-show" / "data" / "*.json")):
        d = json.load(open(f))
        if not isinstance(d, dict) or not d.get("files"):
            continue
        path = next((p for p in d["files"] if title in os.path.basename(p) and os.path.isfile(p)), None)
        if not path:
            continue
        parts = d["sections"]
        drop = next(beat for (beat, part), (_, last) in zip(parts[1:], parts) if part == "drop" and beat >= 64)
        name = os.path.basename(path).rsplit(".", 1)[0].split(" (")[0]
        return path, d["bpm"], d["first"] + (drop - before) * 60 / d["bpm"], name
    raise LookupError(title)


def sound(path, start, seconds):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", "%.3f" % start, "-t", "%.3f" % seconds, "-i", path,
                          "-ar", str(RATE), "-ac", "2", "-f", "f32le", "-"], check=True, capture_output=True).stdout
    x = np.frombuffer(raw, np.float32).reshape(-1, 2).copy()
    x *= 0.89 / max(float(np.abs(x).max()), 1e-6)
    fade = np.linspace(1, 0, RATE)[:, None]
    x[-RATE:] *= fade
    return x


# --- the controller ---------------------------------------------------------------------------------------------

port = None


def cc(number, value):
    port.send(mido.Message("control_change", control=number, value=int(max(0, min(127, value)))))


def note(number, on):
    port.send(mido.Message("note_on" if on else "note_off", note=number, velocity=127))


def knob(name, value):
    cc(TOP[name], value)


def reset():
    """Every control where a show starts."""
    for number in (live.BANK_LEFT, live.BANK_RIGHT) + live.MUTE + live.SOLO + live.REC:
        note(number, False)
    for name, value in (("LookA", 64), ("LookB", 64), ("Speed", 64), ("Hue", 1), ("TwoTone", 1), ("Chaos", 1),
                        ("Drive", 64), ("Fade", 1)):
        knob(name, value)
    for n in range(8):
        cc(live.FADERS[n], 1)
        cc(live.MIDDLE[n], 1)
        cc(live.BOTTOM[n], 1)
    cc(live.MASTER, 127)
    time.sleep(0.2)
    for number in [TOP[k] for k in ("Hue", "TwoTone", "Chaos", "Fade")] + list(live.FADERS + live.MIDDLE + live.BOTTOM):
        cc(number, 0)


class Desk:
    """The show as the director knows it: which bank is on, so that any look can be chosen."""
    bank = 0
    lock = threading.Lock()

    def look(self, number):
        threading.Thread(target=self.press_look, args=(number,)).start()

    def press_look(self, number):
        with self.lock:
            self.bank_and_mute(number)

    def bank_and_mute(self, number):
        bank, slot = divmod(number, 8)
        while self.bank != bank:
            note(live.BANK_RIGHT, True)
            time.sleep(0.04)
            note(live.BANK_RIGHT, False)
            time.sleep(0.04)
            self.bank = (self.bank + 1) % len(live.BANKS)
        note(live.MUTE[slot], True)
        time.sleep(0.05)
        note(live.MUTE[slot], False)

    def colour(self, i):
        note(live.SOLO[i], True)
        threading.Timer(0.05, note, (live.SOLO[i], False)).start()


def look_number(name):
    return [x for bank in live.BANKS for x in bank].index(name)


# --- the videos: (beat, action) lists ---------------------------------------------------------------------------
# An event is (beat, function of no argument). A ramp is many events.

def ramp(start, beats, number, first, last, steps=None):
    steps = steps or max(2, int(beats * 8))
    return [(start + beats * i / (steps - 1), lambda v=first + (last - first) * i / (steps - 1): cc(number, v))
            for i in range(steps)]


def say(beat, top, bottom=""):
    return (beat, ("caption", top, bottom))


def video_looks(desk):
    events = []
    for n, name in enumerate(x for bank in live.BANKS for x in bank):
        bank, slot = divmod(n, 8)
        beat = n * 4
        events.append(say(beat, "BANK %d  %s" % (bank + 1, BANK_NAMES[bank]),
                          "MUTE %d   %s" % (slot + 1, name.replace("_", " "))))
        events.append((beat, lambda n=n: desk.look(n)))
    return "1_looks", "%d LOOKS" % live.LOOKS, "BANK left and right, then MUTE 1 to 8", "Focus", 16, 4 * live.LOOKS, events


def video_colours(desk):
    events = [(0, lambda: desk.look(look_number("fractal_voronoi")))]
    for i, (name, _, _) in enumerate(live.PALETTES):
        events += [say(i * 4, "SOLO + MUTE %d" % (i + 1), "colour: %s" % name), (i * 4, lambda i=i: desk.colour(i))]
    events += [say(32, "TOP KNOB 4", "turns all colours"), (32, lambda: desk.colour(0))]
    events += ramp(32, 12, TOP["Hue"], 0, 127) + [(44.5, lambda: knob("Hue", 0))]
    events += [say(46, "TOP KNOB 5", "adds the next colour pair"), (46, lambda: desk.look(look_number("ribbon_aurora")))]
    events += ramp(46, 6, TOP["TwoTone"], 0, 127) + [(52, lambda: desk.colour(2)), (56, lambda: desk.colour(4))]
    events += [say(60, "SAME MUTE BUTTON AGAIN", "next variant of the look"), (60, lambda: knob("TwoTone", 0))]
    events += [(60 + 2 * k, lambda: desk.look(look_number("ribbon_aurora"))) for k in range(1, 4)]
    return "2_colours", "8 COLOURS", "SOLO + MUTE and two knobs", "Stay High", 16, 68, events


def video_strips(desk):
    bases = ("grid_colonnade", "fractal_veins", "tunnel_cells", "grid_lattice",
             "particle_accretion", "fractal_lopy", "fluid_iris", "fractal_blocks")
    events, beat = [], 0
    for n, (strip, _, effects) in enumerate(live.STRIPS):
        events.append((beat, lambda b=bases[n]: desk.look(look_number(b))))
        events.append((beat, lambda i=n % 8: desk.colour(i)))
        for choice, (plugin, _) in enumerate(effects):
            events += [say(beat, "STRIP %d  %s" % (n + 1, strip.upper()),
                           "middle knob: %s    fader: amount" % plugin),
                       (beat, lambda n=n, c=choice: cc(live.MIDDLE[n], (0, 64, 127)[c]))]
            events += ramp(beat + 0.25, 3, live.FADERS[n], 8, 127) + [(beat + 3.9, lambda n=n: cc(live.FADERS[n], 0))]
            beat += 4
    return "3_effect_strips", "8 EFFECT STRIPS", "24 effects of Magic", "Showtek ft Vassy - Bad", 8, beat, events


def video_perform(desk):
    events = [(0, lambda: desk.look(look_number("tunnel_portals"))), (0, lambda: desk.colour(2)),
              say(0, "TOP KNOB 3", "speed: stop, then run")]
    events += ramp(0, 2, TOP["Speed"], 40, 0) + ramp(6, 8, TOP["Speed"], 1, 100)
    events += [(16, lambda: desk.look(look_number("fractal_voronoi"))),
               say(16, "REC ARM 1 to 8", "hold a button: the effect at full")]
    for k, n in enumerate((0, 1, 7, 6, 3, 4, 5, 1, 0, 7, 6, 2)):
        beat = 16 + k
        events += [(beat, lambda n=n, c=k % 3: cc(live.MIDDLE[n], (0, 64, 127)[c])),
                   (beat, lambda n=n: note(live.REC[n], True)),
                   (beat + 0.6, lambda n=n: note(live.REC[n], False))]
    for k in range(8):                                                          # a roll into the drop
        beat = 28 + k * 0.5
        events += [(beat, lambda n=k % 2: note(live.REC[n], True)),
                   (beat + 0.25, lambda n=k % 2: note(live.REC[n], False))]
    events += [(32, lambda: desk.look(look_number("fractal_veins"))), (32, lambda: desk.colour(1)),
               (32, lambda: knob("Speed", 90)),
               say(32, "BOTTOM KNOBS", "the drums drive the effects")]
    for n, c, amount in ((7, 1, 110), (0, 1, 70), (1, 0, 100)):
        events += [(32, lambda n=n, c=c: cc(live.MIDDLE[n], (0, 64, 127)[c])),
                   (32, lambda n=n, a=amount: cc(live.BOTTOM[n], a))]
    events += [(40, lambda: desk.look(look_number("particle_noise_cluster"))), (40, lambda: desk.colour(0)),
               (48, lambda: desk.look(look_number("fractal_lopy"))), (48, lambda: desk.colour(5))]
    events += [(48 + 0.01, lambda n=n: cc(live.BOTTOM[n], 0)) for n in (7, 0, 1)]
    events += [say(48, "TOP KNOB 6   CHAOS", "effects and time jumps fire by themselves")]
    events += ramp(48, 12, TOP["Chaos"], 1, 127)
    events += [(56, lambda: desk.look(look_number("magic_lines"))), (60, lambda: desk.colour(3)),
               (64, lambda: desk.look(look_number("tunnel_cells"))), (64, lambda: knob("Chaos", 0))]
    events += [say(64, "TOP KNOB 8", "soft look changes: fade time"), (64, lambda: knob("Fade", 90)),
               (68, lambda: desk.look(look_number("fluid_corona"))), (68, lambda: desk.colour(4)),
               (74, lambda: desk.look(look_number("optic_caustic"))), (74, lambda: desk.colour(7)),
               say(80, "MASTER FADER", "brightness")]
    events += ramp(80, 7, live.MASTER, 127, 0)
    return "4_perform", "PLAY IT LIVE", "punches, speed, drums, chaos, fades", "Turn Off The Lights", 32, 88, events


def video_companion(desk):
    events = [(0, lambda: desk.look(look_number("tunnel_throat"))), (0, lambda: desk.colour(6)),
              say(0, "COMPANION (optional)", "companion.py say: your text in the picture"),
              (0, ("companion", "say")), (4, ("text", "GO WILD")), (12, ("text", "MAKE IT DIRTY")),
              (16, lambda: desk.look(look_number("fractal_voronoi"))), (16, lambda: desk.colour(1)),
              (20, ("text", "LOUDER")), (28, ("text", "NO SLEEP TONIGHT")),
              (36, ("stop", "")),
              say(36, "COMPANION (optional)", "companion.py auto: looks and colours change by themselves"),
              (36, ("companion", "auto")), (64, ("stop", ""))]
    return "5_companion", "THE COMPANION", "text and automatic changes", "Cola", 16, 64, events


VIDEOS = [video_looks, video_colours, video_strips, video_perform, video_companion]


# --- recording --------------------------------------------------------------------------------------------------

def pump(seconds=0.001):
    NSRunLoop.currentRunLoop().runUntilDate_(NSDate.dateWithTimeIntervalSinceNow_(seconds))


class Screen:
    """The frames that Magic shows."""

    def __init__(self):
        directory, end = syphon.SyphonServerDirectory(), time.time() + 10
        while time.time() < end:
            pump(0.2)
            found = [d for d in directory.servers if d.app_name == "Magic" and d.name == "VJ"]
            if found:
                self.client = syphon.SyphonMetalClient(found[0])
                self.last = None
                while self.last is None and time.time() < end:
                    pump(0.02)
                    self.frame()
                return
        raise RuntimeError("no picture from Magic")

    def frame(self):
        if self.client.has_new_frame:
            tex = self.client.new_frame_image
            w, h = tex.width(), tex.height()
            raw = copy_mtl_texture_to_bytes(tex)
            stride = len(raw) // h
            pixels = np.frombuffer(raw, np.uint8).reshape(h, stride // 4, 4)[::-1, :w, 2::-1]
            assert (w, h) == (W, H), "Magic renders %dx%d" % (w, h)
            self.last = np.ascontiguousarray(pixels)
        return self.last


def banner(lines, size, anchor):
    """(image RGB float, alpha float, x, y) of a text box."""
    fonts = [ImageFont.truetype(FONT, s, index=1 if i == 0 else 0) for i, s in enumerate(size)]
    probe = ImageDraw.Draw(Image.new("L", (1, 1)))
    lines = [(t, f) for t, f in zip(lines, fonts) if t]
    boxes = [probe.textbbox((0, 0), t, font=f) for t, f in lines]
    width = max(b[2] for b in boxes) + 36
    height = sum(int(f.size * 1.35) for _, f in lines) + 20
    image = Image.new("RGBA", (width, height), (0, 0, 0, 165))
    draw, y = ImageDraw.Draw(image), 10
    for (text, font), box in zip(lines, boxes):
        x = (width - box[2]) // 2 if anchor == "centre" else 18
        draw.text((x, y), text, font=font, fill=(255, 255, 255, 255))
        y += int(font.size * 1.35)
    data = np.asarray(image, np.float32)
    at = ((W - width) // 2, (H - height) // 2) if anchor == "centre" else (28, H - height - 28)
    return data[..., :3], data[..., 3:] / 255, at


def paste(frame, box):
    image, alpha, (x, y) = box
    h, w, _ = image.shape
    region = frame[y:y + h, x:x + w]
    region[:] = (region * (1 - alpha) + image * alpha).astype(np.uint8)


def companion(args):
    return subprocess.Popen([sys.executable, str(ROOT / "vj-show" / "companion.py")] + args, stdin=subprocess.PIPE,
                            text=True)


def warm_up():
    """Magic stops for a moment when it first draws a look or an effect: draw each one before the recording."""
    desk = Desk()
    desk.bank = bank_now[0]
    for n in range(live.LOOKS):
        desk.press_look(n)
        time.sleep(0.25)
    for n, (_, _, effects) in enumerate(live.STRIPS):
        for choice in range(len(effects)):
            cc(live.MIDDLE[n], (0, 64, 127)[choice])
            cc(live.FADERS[n], 127)
            time.sleep(0.4)
            cc(live.FADERS[n], 0)
            time.sleep(0.05)
    bank_now[0] = desk.bank


def record(screen, make, out_dir, limit):
    desk = Desk()
    name, title, subtitle, title_song, before, beats, events = make(desk)
    beats = min(beats, limit or beats)
    path, bpm, start, song_name = song(title_song, before)
    step = 60 / bpm
    audio = sound(path, start, beats * step)
    reset()
    desk.bank = bank_now[0]
    events = sorted(events, key=lambda e: e[0])
    for beat, action in events:                     # what holds at beat 0 is set before the recording starts
        if beat == 0 and callable(action):
            action()
    events = [(b, a) for b, a in events if b > 0 or not callable(a)]
    helper = None
    if any(b == 0 and a == ("companion", "say") for b, a in events):
        helper = companion(["say"])             # it needs some seconds before its first text shows
        events.remove((0, ("companion", "say")))
        time.sleep(4.0)
    time.sleep(1.0)

    silent, wav = out_dir / (name + ".video.mp4"), out_dir / (name + ".f32")
    wav.write_bytes(audio.tobytes())
    video = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s",
                              "%dx%d" % (W, H), "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast",
                              "-crf", "23", "-maxrate", "3500k", "-bufsize", "7000k", "-pix_fmt", "yuv420p",
                              str(silent)], stdin=subprocess.PIPE)
    frames = queue.Queue()              # the encoder has its own thread: it must not stop the capture
    writer = threading.Thread(target=lambda: [video.stdin.write(f) for f in iter(frames.get, None)])
    writer.start()
    card = banner((title, subtitle), (76, 30), "centre")
    credit = banner(("%s   %d BPM" % (song_name, round(bpm)),), (18,), "corner")
    credit = (credit[0], credit[1], (W - credit[0].shape[1] - 28, 24))
    caption = None
    sounddevice.play(audio, RATE, device=live.AUDIO_DEVICE, latency="low")
    t0 = time.monotonic() + sounddevice.get_stream().latency
    late = []
    for i in range(int(beats * step * FPS)):
        now = t0 + i / FPS
        while time.monotonic() < now:
            pump(0.002)
        late.append(time.monotonic() - now)
        beat = (i / FPS) / step
        while events and events[0][0] <= beat:
            _, action = events.pop(0)
            if callable(action):
                action()
            elif action[0] == "caption":
                caption = banner(action[1:], (34, 26), "corner")
            elif action[0] == "companion":
                helper = companion(["auto", "--every", "%.3f" % (4 * step)])
            elif action[0] == "text":
                helper.stdin.write(action[1] + "\n")
                helper.stdin.flush()
            elif action[0] == "stop" and helper:
                helper.send_signal(signal.SIGINT)
                helper = None
        frame = screen.frame().copy()
        if caption is not None:
            paste(frame, caption)
        paste(frame, credit)
        if beat < 4:
            paste(frame, card)
        frames.put(frame.tobytes())
    sounddevice.stop()
    bank_now[0] = desk.bank
    if helper:
        helper.send_signal(signal.SIGINT)
    frames.put(None)
    writer.join()
    video.stdin.close()
    video.wait()
    final = out_dir / (name + ".mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(silent), "-f", "f32le", "-ar", str(RATE), "-ac", "2",
                    "-i", str(wav), "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest",
                    "-movflags", "+faststart", str(final)], check=True)
    silent.unlink()
    wav.unlink()
    print("%s: %.0f s, %.1f MB, %s from %.1f s, %d of %d frames over 70 ms late, worst %.0f ms"
          % (final.name, beats * step, final.stat().st_size / 1e6, song_name, start, sum(x > 0.07 for x in late), len(late), max(late) * 1000), flush=True)


bank_now = [0]


def main():
    global port
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("videos", nargs="*", type=int, help="1 to 5")
    ap.add_argument("--beats", type=int, help="record only the first beats of each: a rehearsal")
    a = ap.parse_args()
    out_dir = OUT / ("rehearsal" if a.beats else "videos")
    out_dir.mkdir(parents=True, exist_ok=True)
    port = mido.open_output(BUS)
    spotify = lambda command: subprocess.run(["osascript", "-e", 'if application "Spotify" is running then tell '
                                             'application "Spotify" to ' + command], capture_output=True, text=True)
    playing = spotify("get player state as string").stdout.strip() == "playing"
    if playing:
        spotify("pause")
    try:
        project = out_dir / "Demo.magic"
        root, _ = live.project((W, H), midi=BUS)
        live.m.write(str(project), root)
        live.open_show(str(project))
        time.sleep(3)
        screen = Screen()
        warm_up()
        for n in a.videos or range(1, len(VIDEOS) + 1):
            record(screen, VIDEOS[n - 1], out_dir, a.beats)
        reset()
    finally:
        if playing:
            spotify("play")


if __name__ == "__main__":
    main()
