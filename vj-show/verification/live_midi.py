#!/usr/bin/env python3
"""End to end: MIDI Mix messages -> Magic -> picture and state. No companion needed.

    .venv/bin/python vj-show/verification/live_midi.py

Builds the live show for the IAC Driver (so that messages can be sent as the MIDI Mix sends them), opens it in the
running Magic, operates every control and checks the state that Magic reports and the picture it shows. Play music into
BlackHole 2ch during the run. Frames and report: vj-show/out/live-check/.
"""
import signal
import socket
import struct
import subprocess
import sys
import time
from pathlib import Path

import mido
import numpy as np
import sounddevice
from PIL import Image

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
import companion  # noqa: E402
import live_show as live  # noqa: E402
from live_show import m  # noqa: E402

OUT = HERE / "out" / "live-check"
BUS = "IAC Driver MagicBus"


class Magic:
    """The controller and the ears: MIDI out, OSC state in, Syphon frames."""

    def __init__(self):
        self.port = mido.open_output(BUS)
        self.state, self.fps = {}, []
        self.listen()

    def listen(self):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("127.0.0.1", live.OSC_OUT))
        self.sock.settimeout(0.05)

    def read(self, seconds=0.4):
        # what waits in the socket is old: take it first, so that .fps and .state are of this wait
        end = time.time() + seconds
        while time.time() < end:
            try:
                data = self.sock.recv(1024)
            except socket.timeout:
                continue
            for address, _, args, _ in m.parse_packet(data):
                name = address.rsplit("/", 1)[1]
                self.state[name] = args[0]
                if name == "fps":
                    self.fps.append(args[0])
        return self.state

    def cc(self, number, value, wait=0.0):
        self.port.send(mido.Message("control_change", control=number, value=value))
        time.sleep(wait)

    def down(self, note):
        self.port.send(mido.Message("note_on", note=note, velocity=127))

    def up(self, note):
        self.port.send(mido.Message("note_off", note=note, velocity=127))

    def tap(self, note):
        self.down(note)
        self.read(0.25)
        self.up(note)
        return self.read(0.35)

    def frame(self, name):
        path = OUT / (name + ".png")
        subprocess.run([sys.executable, str(HERE.parent / "mmv-core" / "scripts" / "magicproj.py"), "grab",
                        "--server", "VJ", "--out", str(path), "--wait", "0"], check=True, capture_output=True)
        return np.asarray(Image.open(path).convert("RGB"), np.float32) / 255

    def osc(self, address, value):
        pad = lambda b: b + b"\0" * (4 - len(b) % 4)
        self.sock.sendto(pad(address.encode()) + pad(b",f") + struct.pack(">f", value), ("127.0.0.1", live.OSC_IN))


results = []


def check(name, ok, detail=""):
    results.append(ok)
    print("%s  %-52s %s" % ("PASS" if ok else "FAIL", name, detail), flush=True)


def difference(a, b):
    return float(np.abs(a - b).mean())


def side(frame):
    """The light left of the centre look: the letters of a text reach there, the look tunnel_throat does not."""
    height, width, _ = frame.shape
    return float(frame[int(height * 0.35):int(height * 0.65), :int(width * 0.22)].mean())


def play_beat(rate=48000):
    """Kick, snare and hi-hat at 120 BPM into BlackHole, so that each drum is there, whatever music plays."""
    t = np.arange(rate // 2) / rate
    noise = np.random.default_rng(1).uniform(-1, 1, len(t))
    fizz = np.diff(noise, prepend=0.0)                                        # high pass: the hi-hat
    kick = np.sin(2 * np.pi * np.cumsum(50 + 110 * np.exp(-t / 0.03)) / rate) * np.exp(-t / 0.1)
    snare = np.convolve(noise, np.ones(8) / 8, "same") * np.exp(-t / 0.06)
    hat = fizz * (np.exp(-t / 0.02) + np.exp(-((t - 0.25) % 0.5) / 0.02))
    beat = 0.5 * kick + 0.4 * np.roll(snare, rate // 4) + 0.2 * hat
    sounddevice.play(np.column_stack([beat, beat]).astype(np.float32), rate, device=live.AUDIO_DEVICE, loop=True)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    project = OUT / "Live.magic"
    root, notes = live.project(midi=BUS)
    m.write(str(project), root)
    print("\n".join(notes))
    play_beat()
    heard = live.open_show(str(project))
    mg = Magic()
    s = mg.read(3)
    check("Magic hears BlackHole", s.get("heard", 0) > live.MIN_LEVEL, "level %.3f" % s.get("heard", 0))
    first = mg.frame("00_start")
    check("start: a picture without any control", first.mean() > 0.01, "mean %.3f" % first.mean())

    frames = []
    for bank in range(len(live.BANKS)):
        for slot in range(8):
            s = mg.tap(live.MUTE[slot])
            mg.read(0.6)
            number = bank * 8 + slot
            f = mg.frame("look_%02d_%s" % (number, live.BANKS[bank][slot]))
            frames.append(f)
            check("bank %d button %d: %s" % (bank + 1, slot + 1, live.BANKS[bank][slot]),
                  s.get("Look", 0) == number and f.mean() > 0.003, "Look %d mean %.3f" % (s.get("Look", 0), f.mean()))
        s = mg.tap(live.BANK_RIGHT)
        check("BANK right from bank %d" % (bank + 1), s.get("Bank", 0) == (bank + 1) % len(live.BANKS),
              "Bank %d" % s.get("Bank", 0))
    s = mg.tap(live.BANK_LEFT)
    check("BANK left from the first bank", s.get("Bank", 0) == len(live.BANKS) - 1, "Bank %d" % s.get("Bank", 0))
    mg.tap(live.BANK_RIGHT)
    mg.tap(live.MUTE[2])                                    # tunnel_throat: nothing left of the centre
    before_bank = mg.state.get("Bank", 0)
    for held, line in ((live.BANK_LEFT, 0), (live.BANK_RIGHT, 9)):
        styles = []
        for push in range(2):
            mg.down(held)
            mg.read(0.1)
            mg.down(live.REC[line % 8])
            s = mg.read(0.8)
            f = mg.frame("text_%d_%d" % (line + 1, push))
            styles.append(s.get("TextStyle", 0))
            amount, shown = s.get("Amount%d" % (line % 8 + 1), 0), s.get("TextLine", 0)
            mg.up(live.REC[line % 8])
            mg.up(held)
            s = mg.read(1.0)
            check("BANK + REC ARM: line %d, no punch" % (line + 1),
                  shown == line and amount == 0 and side(f) > 0.02 and side(mg.frame("text_gone")) < 0.01,
                  "line %d amount %.0f left side %.3f" % (shown + 1, amount, side(f)))
            check("BANK + REC ARM keeps the bank", s.get("Bank", 0) == before_bank, "Bank %d" % s.get("Bank", 0))
        check("the same line again: the next style", styles[1] == (styles[0] + 1) % 5, "%d -> %d" % tuple(styles))

    mg.tap(live.MUTE[4])
    before = mg.state.get("Variant", 0)
    s = mg.tap(live.MUTE[4])
    check("the same button again: next variant", s.get("Variant", 0) == (before + 1) % 4,
          "%d -> %d" % (before, s.get("Variant", 0)))
    kept = mg.tap(live.MUTE[4]).get("Variant", 0)
    other = mg.tap(live.MUTE[1]).get("Variant", 0)
    s = mg.tap(live.MUTE[4])
    check("each look keeps its variant", kept != other and s.get("Variant", 0) == kept,
          "look 5: %d, look 2: %d, look 5 again: %d" % (kept, other, s.get("Variant", 0)))

    colours = []
    for i, (name, _, _) in enumerate(live.PALETTES):
        s = mg.tap(live.SOLO[i])
        mg.read(0.4)
        f = mg.frame("colour_%d_%s" % (i + 1, name))
        lit = f[f.max(axis=2) > 0.2]
        colours.append(lit.mean(axis=0) if len(lit) else np.zeros(3))
        check("colour button %d: %s" % (i + 1, name), s.get("Palette", 0) == i,
              "Palette %d rgb %s" % (s.get("Palette", 0), np.round(colours[-1], 2)))
    spread = max(float(np.abs(a - b).max()) for a in colours for b in colours)
    check("colour buttons change the colours on screen", spread > 0.3, "largest difference %.2f" % spread)
    mg.tap(live.SOLO[0])
    a = mg.frame("hue_0")
    mg.cc(live.TOP[3], 64, 0.5)
    b = mg.frame("hue_half")
    mg.cc(live.TOP[3], 0, 0.3)
    check("hue knob turns the colours", difference(a, b) > 0.03, "difference %.3f" % difference(a, b))

    mg.tap(live.BANK_RIGHT)
    mg.tap(live.MUTE[6])                                    # ribbon_aurora: wide, bright, not symmetric
    for n, (strip, _, effects) in enumerate(live.STRIPS):
        for choice, (plugin, _) in enumerate(effects):
            mg.cc(live.MIDDLE[n], (0, 64, 127)[choice])
            dry = mg.frame("dry")
            mg.fps.clear()
            mg.cc(live.FADERS[n], 127)
            s = mg.read(1.2)
            wet = mg.frame("fx_%d%d_%s" % (n + 1, choice + 1, plugin.replace(" ", "_")))
            fps = min(mg.fps[len(mg.fps) // 2:], default=0)
            change = difference(dry, wet) / max(float(dry.mean()), 0.01)
            check("strip %d %s: %s" % (n + 1, strip, plugin),
                  s.get("Effect%d" % (n + 1), 0) == choice + 1 and change > 0.2 and fps > 45,
                  "effect %d change %.2f fps %.0f" % (s.get("Effect%d" % (n + 1), 0), change, fps))
            mg.cc(live.FADERS[n], 0)
            s = mg.read(0.4)
            check("strip %d fader down: off" % (n + 1), s.get("Effect%d" % (n + 1), 0) == 0,
                  "effect %d" % s.get("Effect%d" % (n + 1), 0))
        mg.down(live.REC[n])
        held = mg.read(0.4).get("Amount%d" % (n + 1), 0)
        mg.up(live.REC[n])
        free = mg.read(0.4).get("Amount%d" % (n + 1), 0)
        check("strip %d REC ARM: full while held" % (n + 1), held == 1 and free == 0, "%.2f then %.2f" % (held, free))
        mg.cc(live.BOTTOM[n], 127)
        seen = []
        for _ in range(30):
            seen.append(mg.read(0.1).get("Amount%d" % (n + 1), 0))
        mg.cc(live.BOTTOM[n], 0)
        mg.read(0.3)
        check("strip %d sound knob: the music drives it" % (n + 1), max(seen) > 0.05 and max(seen) - min(seen) > 0.02,
              "amount %.2f to %.2f" % (min(seen), max(seen)))

    mg.tap(live.BANK_LEFT)
    for n in range(8):
        mg.cc(live.FADERS[n], 127)
    mg.fps.clear()
    mg.read(2)
    mg.frame("all_eight_effects")
    fps = min(mg.fps[len(mg.fps) // 2:], default=0)
    check("all 8 strips at full: frame rate", fps > 30, "fps %.0f" % fps)
    for n in range(8):
        mg.cc(live.FADERS[n], 0)

    mg.cc(live.TOP[5], 127)
    seen = set()
    for i in range(30):
        s = mg.read(0.15)
        seen.add(tuple(s.get("Effect%d" % n, 0) for n in range(1, 9)))
    mg.frame("chaos")
    mg.cc(live.TOP[5], 0)
    s = mg.read(0.5)
    check("chaos knob: effects fire by themselves", len(seen) > 10, "%d different states" % len(seen))
    check("chaos knob at 0: all effects off", not any(s.get("Effect%d" % n, 0) for n in range(1, 9)))

    mg.cc(live.TOP[2], 1, 0.2)          # a knob passes through values: in one frame Magic sees only the last
    mg.cc(live.TOP[2], 0, 0.3)
    a = mg.read(0.5).get("Beat", 0)
    b = mg.read(1.0).get("Beat", 0)
    mg.cc(live.TOP[2], 127, 0.3)
    c = mg.read(1.0).get("Beat", 0)
    mg.cc(live.TOP[2], 64)
    check("speed knob: stop, then fast", abs(b - a) < 0.05 and c - b > 4, "beats %.2f, %.2f, %.2f" % (a, b, c))

    mg.cc(live.MASTER, 127, 0.2)
    mg.cc(live.MASTER, 0, 0.5)
    dark = mg.frame("master_0")
    mg.cc(live.MASTER, 127, 0.5)
    bright = mg.frame("master_127")
    check("master fader: black and back", dark.mean() < 0.005 and bright.mean() > 0.01,
          "%.4f and %.3f" % (dark.mean(), bright.mean()))

    mg.cc(live.TOP[7], 127)
    mg.tap(live.MUTE[0])
    mg.tap(live.MUTE[5])
    s = mg.state
    check("fade knob up: a slow change", 0.01 < s.get("Xfade", 0) < 0.99 or 0 < s.get("Xfade", 0) % 1,
          "Xfade %.2f" % s.get("Xfade", 0))
    s = mg.read(4.5)
    check("fade knob up: the change ends", s.get("Xfade", 0) in (0, 1), "Xfade %.2f" % s.get("Xfade", 0))
    mg.cc(live.TOP[7], 0)

    mg.tap(live.MUTE[1])
    for i in range(1, 9):
        mg.osc("/live/alive", i)
        mg.osc("/live/look", 20)
        mg.osc("/live/palette", 4)
        mg.osc("/live/fx5", 1)
        s = mg.read(0.4)
    check("companion override wins over the MIDI Mix",
          (s.get("Look"), s.get("Palette"), s.get("Amount5")) == (19, 3, 1),
          "Look %s Palette %s Amount5 %s" % (s.get("Look"), s.get("Palette"), s.get("Amount5")))
    s = mg.read(5)
    check("companion gone: the MIDI Mix rules again", (s.get("Look"), s.get("Amount5", 0)) == (1, 0),
          "Look %s Amount5 %s" % (s.get("Look"), s.get("Amount5")))

    mg.tap(live.MUTE[2])
    mg.tap(live.SOLO[5])
    on = {note for note, lit in companion.lamps(mg.read(1.5)).items() if lit}
    check("companion lamps: the look and the colour", on == {live.MUTE[2], live.SOLO[5]}, "notes %s" % sorted(on))
    mg.tap(live.MUTE[2])
    mg.tap(live.SOLO[6])
    mg.cc(live.TOP[2], 1, 0.2)
    mg.cc(live.TOP[2], 0, 0.5)                              # speed 0: only the text and the sound move
    before = mg.frame("words_before")
    mg.sock.close()                                         # the companion listens on the same port
    helper = subprocess.Popen([sys.executable, str(HERE / "companion.py"), "say", "GO WILD"])
    seen, end = [], time.time() + 12
    while time.time() < end and (not seen or side(seen[-1]) < 0.03):
        seen.append(mg.frame("words_%d" % len(seen)))
        time.sleep(0.3)
    helper.send_signal(signal.SIGINT)
    check("companion say: the text is in the picture",
          helper.wait(10) == 0 and side(before) < 0.01 and side(seen[-1]) > 0.03,
          "left side %.3f without, %.3f with, %s.png" % (side(before), side(seen[-1]), "words_%d" % (len(seen) - 1)))
    mg.listen()
    for i in range(100, 108):
        mg.osc("/live/alive", i)
        s = mg.read(0.4)
    check("companion start clears old overrides", (s.get("Look"), s.get("Amount5", 0)) == (2, 0),
          "Look %s Amount5 %s" % (s.get("Look"), s.get("Amount5", 0)))
    sounddevice.stop()

    print("%d of %d passed, heard %.3f" % (sum(results), len(results), heard or 0))
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
