#!/usr/bin/env python3
"""One long demo: a beat matched mix of five songs, the shaders shown slowly and in a different way for each song,
with the companion for text and for the automatic part. Uses the parts of demo_director.py.

    .venv/bin/python vj-show/demo/demo_long.py [--beats N]
"""
import argparse
import queue
import signal
import socket
import subprocess
import threading
import time

import mido
import numpy as np
import sounddevice
from scipy.signal import butter, sosfilt

import demo_director as d     # first: it puts vj-show on the path
import companion
import overlay
import words
from demo_director import FPS, H, RATE, TOP, W, cc, knob, live, ramp

BPM = 125.0
STEP = 60 / BPM
PART, LEAD = 112, 16                # beats from one song to the next, and beats in which two songs play
LENGTH = 4 * PART + PART + LEAD
SONGS = ("Lost In The Woods", "CamelPhat & Elderbrook - Cola", "I Adore You", "Think About Us",
         "Tim Berg & Avicii - Bromance")
WORDS = ("DEEP", "SHAPE", "WORDS", "LAYERS", "AUTO")


def samples(beats):
    return int(round(beats * STEP * RATE))


def excerpt(title):
    """(audio, name): PART + LEAD beats at BPM, the drop at beat 64."""
    path, bpm, start, name = d.song(title, 64)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", "%.3f" % start, "-t", "%.3f" % ((PART + LEAD + 1) * 60 / bpm),
                          "-i", path, "-af", "atempo=%.6f" % (BPM / bpm), "-ar", str(RATE), "-ac", "2", "-f", "f32le",
                          "-"], check=True, capture_output=True).stdout
    x = np.frombuffer(raw, np.float32).reshape(-1, 2).astype(float)[:samples(PART + LEAD)].copy()
    x *= 0.17 / max(float(np.sqrt((x ** 2).mean())), 1e-6)          # the same loudness for each song
    return np.clip(x, -0.98, 0.98), name


def mix():
    """-> (audio, names). In the LEAD beats of a change the songs cross, and the bass moves to the new one half way."""
    out = np.zeros((samples(LENGTH), 2))
    names = []
    high = butter(4, 220, "highpass", fs=RATE, output="sos")
    half = samples(LEAD / 2)
    for k, title in enumerate(SONGS):
        x, name = excerpt(title)
        names.append(name)
        n = samples(LEAD)
        thin = sosfilt(high, x, axis=0)
        if k:
            x[:half] = thin[:half]
            x[:n] *= np.sin(np.linspace(0, np.pi / 2, n))[:, None]
        if k < len(SONGS) - 1:
            x[-half:] = thin[-half:]
            x[-n:] *= np.cos(np.linspace(0, np.pi / 2, n))[:, None]
        else:
            x[-n:] *= np.linspace(1, 0, n)[:, None]
        at = samples(k * PART)
        out[at:at + len(x)] += x[:len(out) - at]
    return np.clip(out, -0.98, 0.98).astype(np.float32), names


# --- the show: (beat, action) ------------------------------------------------------------------------------------

def plan(desk):
    events = []

    def at(beat, action, *args):
        events.append((beat, lambda: action(*args)))

    def look(beat, name, colour=None):
        at(beat, desk.look, d.look_number(name))
        if colour is not None:
            at(beat, desk.colour, colour)

    def turn(beat, beats, number, first, last):
        events.extend(ramp(beat, beats, number, first, last, steps=max(2, int(beats * 6))))

    def say(beat, text, role="hero", mode="eclipse", loud=1.0):
        events.append((beat, ("text", text, role, mode, loud)))

    # deep: few looks, long, slow fades, the two knobs of each look
    s = 0
    at(s, knob, "Fade", 100), at(s, knob, "Speed", 48), at(s, knob, "LookA", 30), at(s, knob, "LookB", 30)
    look(s, "fluid_ink", 2)
    turn(s + 4, 26, TOP["LookA"], 30, 115)
    look(s + 32, "ribbon_silk", 3)
    turn(s + 34, 12, TOP["LookB"], 30, 120)
    look(s + 48, "ribbon_silk")
    say(s + 40, "DEEPER", "hero", "horizon", 0.3)
    look(s + 64, "optic_caustic", 7)
    at(s + 64, knob, "Speed", 64)
    turn(s + 66, 26, TOP["Hue"], 1, 40)
    look(s + 80, "optic_caustic")
    look(s + 96, "fluid_corona", 0)
    at(s + 96, knob, "Hue", 0)
    say(s + 72, "BREATHE", "hero", "eclipse", 0.3)

    # shape: one family of looks, its variants and settings
    s = PART
    at(s, knob, "LookA", 20)
    look(s, "tunnel_cells", 5)
    look(s + 8, "tunnel_cells"), look(s + 16, "tunnel_cells")
    turn(s + 4, 18, TOP["LookA"], 20, 120)
    look(s + 24, "tunnel_throat", 6)
    turn(s + 28, 16, TOP["TwoTone"], 1, 127)
    look(s + 48, "terrain_scan", 2)
    turn(s + 48, 15, TOP["LookB"], 20, 115)
    turn(s + 50, 13, TOP["Speed"], 50, 90)
    at(s + 64, knob, "Fade", 0), at(s + 64, knob, "Speed", 64), at(s + 64, knob, "TwoTone", 0)
    look(s + 64, "grid_colonnade", 3)
    at(s + 64, cc, live.MIDDLE[7], 64), at(s + 64, cc, live.BOTTOM[7], 65)
    look(s + 72, "grid_colonnade"), look(s + 80, "grid_colonnade")
    say(s + 68, "DROP", "hero", "fill")
    look(s + 88, "grid_lattice", 4)
    look(s + 96, "grid_cube")
    turn(s + 96, 12, TOP["TwoTone"], 1, 80)
    at(s + 96, cc, live.BOTTOM[7], 0)

    # words: particles and ribbons with text
    s = 2 * PART
    at(s, knob, "Fade", 95), at(s, knob, "TwoTone", 0)
    look(s, "particle_accretion", 4)
    look(s + 32, "ribbon_aurora", 7)
    turn(s + 32, 14, TOP["LookA"], 20, 110)
    look(s + 48, "particle_embers", 4)
    look(s + 56, "particle_embers")
    at(s + 64, knob, "Fade", 0)
    look(s + 64, "fractal_veins", 1)
    look(s + 80, "fluid_liquid_burst", 0)
    look(s + 88, "fluid_liquid_burst")
    look(s + 96, "particle_noise_cluster", 5)
    say(s + 4, "STAY", "hero", "eclipse")
    say(s + 16, "CLOSER", "hero", "fill")
    say(s + 28, "HIGHER", "hero", "horizon")
    say(s + 40, "NOW OR NEVER", "hero", "slices")
    say(s + 52, "made of light", "line", "print", 0.3)
    say(s + 66, "MOVE", "texture", "print")
    say(s + 80, "ALL NIGHT LONG", "line", "slices")
    say(s + 96, "LOSE CONTROL", "line", "eclipse")

    # layers: effects laid over a look, one after the other, and then moved by the drums
    s = 3 * PART
    at(s, knob, "Fade", 90), at(s, knob, "LookA", 64), at(s, knob, "LookB", 64)
    look(s, "fractal_lopy", 3)
    at(s + 8, cc, live.MIDDLE[2], 0)
    turn(s + 8, 24, live.FADERS[2], 1, 70)
    look(s + 32, "fluid_liquid_a", 2)
    at(s + 32, cc, live.MIDDLE[4], 64)
    turn(s + 34, 14, live.FADERS[4], 1, 127)
    look(s + 48, "fractal_blocks", 1)
    turn(s + 56, 7, live.FADERS[4], 127, 0)
    at(s + 64, knob, "Fade", 0), at(s + 64, cc, live.FADERS[2], 0), at(s + 64, cc, live.FADERS[4], 0)
    look(s + 64, "fractal_voronoi", 0)
    at(s + 64, cc, live.MIDDLE[3], 0), at(s + 64, cc, live.BOTTOM[3], 90)
    at(s + 64, cc, live.MIDDLE[1], 0), at(s + 64, cc, live.BOTTOM[1], 70)
    at(s + 80, desk.colour, 5), at(s + 80, cc, live.MIDDLE[3], 64)
    look(s + 96, "tunnel_portals", 7)
    at(s + 96, cc, live.BOTTOM[3], 0), at(s + 96, cc, live.BOTTOM[1], 0), at(s + 96, cc, live.MIDDLE[5], 64)
    turn(s + 96, 8, live.FADERS[5], 1, 60)
    turn(s + 105, 6, live.FADERS[5], 60, 0)

    # auto, then wild: the companion changes the looks by itself, then the hands take over
    s = 4 * PART
    at(s, knob, "Fade", 64)
    events.append((s, ("stop", "")))
    events.append((s + 0.5, ("companion", ["auto", "--every", "%.3f" % (8 * STEP)])))
    events.append((s + 46, ("stop", "")))
    look(s + 48, "magic_julia", 3)
    look(s + 56, "magic_lines")
    at(s + 64, knob, "Fade", 0)
    look(s + 64, "particle_noise_cluster", 1)
    at(s + 64, cc, live.MIDDLE[0], 64), at(s + 64, cc, live.BOTTOM[0], 90)
    say(s + 66, "GO WILD", "texture", "print")
    say(s + 100, "ONE MORE TIME", "line", "horizon")
    look(s + 80, "tunnel_raylab", 5)
    turn(s + 80, 14, TOP["Chaos"], 1, 110)
    look(s + 96, "fractal_lopy", 0)
    at(s + 104, knob, "Chaos", 0), at(s + 104, cc, live.BOTTOM[0], 0)
    at(s + 112, knob, "Fade", 127)
    look(s + 112, "optic_caustic", 2)
    turn(s + 118, 9, live.MASTER, 127, 0)
    return sorted(events, key=lambda e: e[0])


# --- recording ---------------------------------------------------------------------------------------------------

class Text:
    """What the companion does for `say`, with the size and the style chosen by the director."""

    def __init__(self):
        self.screen = words.Screen((1920, 1080))
        self.send = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.alive, self.next_alive, self.shown, self.until = 0, 0.0, "", 0.0

    def put(self, address, value):
        self.send.sendto(companion.osc(address, value), ("127.0.0.1", live.OSC_IN))

    def say(self, beat, text, role, mode, loud):
        style = self.screen.style
        self.screen.turn = style["modes"][role]["loud" if loud >= 0.5 else "quiet"].index(mode)
        self.screen.say(text, role, 8 * STEP, loud, BPM)
        self.shown, self.until = "text: %s, %s" % (role, mode), beat + 10

    def tick(self, beat, sending=True):
        level, mode = self.screen.tick(beat)
        if sending:
            if time.monotonic() > self.next_alive:
                self.alive, self.next_alive = self.alive + 1, time.monotonic() + 1
                self.put("/live/alive", self.alive)
            self.put("/live/words", level)
            self.put("/live/wordMode", mode)


def record(screen, out_dir, beats):
    desk = d.Desk()
    desk.bank = d.bank_now[0]
    audio, names = mix()
    audio = audio[:samples(beats)]
    d.reset()
    events = plan(desk)
    helper, text = None, Text()
    for name in live.OVERRIDES:
        text.put(live.address_of(name), 0)
    for beat, action in events:                     # what holds at beat 0 is set before the recording starts
        if beat == 0 and callable(action):
            action()
    events = [(b, a) for b, a in events if b > 0 or not callable(a)]
    end = time.time() + 5                           # Magic needs a moment to connect to the new text stream
    while time.time() < end:
        text.tick(0.0)
        time.sleep(1 / 30)
    d.port.clear()
    d.port.look, d.port.colour = live.MUTE[0], live.SOLO[2]

    silent, raw, final = out_dir / "long.video.mp4", out_dir / "long.f32", out_dir / "companion_long.mp4"
    raw.write_bytes(audio.tobytes())
    video = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s",
                              "%dx%d" % (W, H), "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast",
                              "-crf", "24", "-maxrate", "2300k", "-bufsize", "4600k", "-pix_fmt", "yuv420p",
                              str(silent)], stdin=subprocess.PIPE)
    frames = queue.Queue()
    writer = threading.Thread(target=lambda: [video.stdin.write(f) for f in iter(frames.get, None)])
    writer.start()
    labels = []
    for word, name in zip(WORDS, names):
        image, alpha, (x, y) = d.banner((name, word), (22, 16), "corner")
        labels.append((image, alpha, (x, y)))
    sounddevice.play(audio, RATE, device=live.AUDIO_DEVICE, latency="low")
    t0 = time.monotonic() + sounddevice.get_stream().latency
    late = []
    try:
        for i in range(int(beats * STEP * FPS)):
            now = t0 + i / FPS
            while time.monotonic() < now:
                d.pump(0.002)
            late.append(time.monotonic() - now)
            beat = (i / FPS) / STEP
            while events and events[0][0] <= beat:
                _, action = events.pop(0)
                if callable(action):
                    action()
                elif action[0] == "text":
                    text.say(beat, *action[1:])
                elif action[0] == "companion":
                    helper = d.companion(action[1])
                elif action[0] == "stop" and helper:
                    helper.send_signal(signal.SIGINT)
                    helper = None
            text.tick(beat, sending=helper is None)
            frame = screen.frame().copy()
            part = min(int(beat // PART), len(labels) - 1)
            if beat - part * PART < 8:
                d.paste(frame, labels[part])
            note_line = "companion auto" if helper else text.shown if beat < text.until else ""
            d.paste(frame, d.port.draw(note_line))
            frames.put(frame.tobytes())
    finally:
        sounddevice.stop()
        if helper:
            helper.send_signal(signal.SIGINT)
        frames.put(None)
        writer.join()
        video.stdin.close()
        video.wait()
        d.bank_now[0] = desk.bank
        text.screen.close()
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(silent), "-f", "f32le", "-ar", str(RATE), "-ac", "2",
                    "-i", str(raw), "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest",
                    "-movflags", "+faststart", str(final)], check=True)
    silent.unlink()
    raw.unlink()
    print("%s: %.0f s, %.1f MB, %d of %d frames over 70 ms late, worst %.0f ms\n%s"
          % (final.name, beats * STEP, final.stat().st_size / 1e6, sum(x > 0.07 for x in late), len(late),
             max(late) * 1000, "\n".join(names)), flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--beats", type=int, default=LENGTH, help="record only the first beats: a rehearsal")
    a = ap.parse_args()
    out_dir = d.OUT / ("rehearsal" if a.beats < LENGTH else "videos")
    out_dir.mkdir(parents=True, exist_ok=True)
    d.port = overlay.Mix(mido.open_output(d.BUS))
    spotify = lambda command: subprocess.run(["osascript", "-e", 'if application "Spotify" is running then tell '
                                             'application "Spotify" to ' + command], capture_output=True, text=True)
    playing = spotify("get player state as string").stdout.strip() == "playing"
    if playing:
        spotify("pause")
    try:
        project = out_dir / "Demo.magic"
        root, _ = live.project((W, H), midi=d.BUS)
        live.m.write(str(project), root)
        live.open_show(str(project))
        time.sleep(3)
        screen = d.Screen()
        d.warm_up()
        record(screen, out_dir, a.beats)
        d.reset()
        screen.client.stop()        # left to the exit of Python, its release crashes
    finally:
        if playing:
            spotify("play")


if __name__ == "__main__":
    main()
