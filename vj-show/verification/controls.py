"""Gate 11: injected MIDI drives every control of the director. Real CoreMIDI, director.run, word policy and audio.
Only the transcriber is replaced, so that the test decides when a word is heard."""
import json
import threading
import time

import mido
import numpy as np

import build
import director
import vocals
import words

from .devices import Receiver
from .magic import looks, test_project
from .measures import verdict

COLOURS = ("mainR", "mainG", "mainB", "accentR", "accentG", "accentB")
PHRASE = "hold the morning light".split()


class Singer:
    """In place of vocals.Vocals: no word until `sings`, then the same proven phrase every 5 s."""

    def __init__(self):
        self.sings, self.t, self.next = False, 0.0, 0.0

    def feed(self, chunk, rate):
        self.t += len(chunk) / rate

    def hint(self, artist, title):
        pass

    def poll(self):
        phrases = []
        if self.sings and self.t >= self.next:
            self.next = self.t + 5
            said = tuple(vocals.Word(self.t - 1 + i / 4, self.t - 0.8 + i / 4, w, 0.99) for i, w in enumerate(PHRASE))
            phrases.append(vocals.Phrase(said, said))
        return vocals.Heard(1.0, phrases, None, self.t)

    def close(self):
        pass


class Unseen:
    """In place of words.Sender: the test words go to no screen."""

    def __init__(self, *_):
        pass

    def show(self, image):
        pass

    def keep(self):
        pass

    def close(self):
        pass


def gate11(folder, audio):
    """Injected MIDI drives every control."""
    name, port = "verify-midi", 17801
    led_in, keys_out = mido.open_input(name, virtual=True), mido.open_output(name, virtual=True)
    saved = {(director, k): getattr(director, k) for k in ("CONTROLLER", "OSC_OUT", "OSC_IN", "DATA", "OUT", "remember")}
    saved.update({(vocals, "Vocals"): vocals.Vocals, (words, "Sender"): words.Sender})
    director.CONTROLLER, director.OSC_OUT, director.OSC_IN = name, ("127.0.0.1", port), ("127.0.0.1", port + 1)
    director.DATA = director.OUT = folder / "gate11"
    director.remember = lambda *a, **k: None                      # this run must not add to the show's memory
    singer = Singer()
    vocals.Vocals, words.Sender = lambda online: singer, Unseen
    log = director.DATA / "words-decisions.jsonl"
    cc, keys = director.midi_map()
    fader = {v: k for k, v in cc.items()}
    button = {v: k for k, v in keys.items()}
    rx, leds, values = Receiver(port), {}, {}
    thread = threading.Thread(target=director.run, args=(200, False), daemon=True)
    thread.start()

    def wait(seconds):
        time.sleep(seconds)
        for _, address, v in list(rx.messages):
            values[address[4:]] = v
        for msg in led_in.iter_pending():
            leds[msg.note] = msg.velocity

    def turn(control, value, seconds=0.5):
        keys_out.send(mido.Message("control_change", control=fader[control], value=value))
        wait(seconds)

    def press(control, seconds=0.8):
        kind, number = button[control]
        at = time.monotonic()
        keys_out.send(mido.Message("note_on", note=number, velocity=127) if kind == "note_on"
                      else mido.Message("control_change", control=number, value=127))
        wait(seconds)
        return at

    def peak(seconds):
        """The highest level of the words in the next `seconds`."""
        at = time.monotonic()
        wait(seconds)
        _, level = rx.series("/vj/words", at)
        return float(level.max()) if len(level) else None

    def until_text():
        for _ in range(60):
            if values.get("words", 0) > 0:
                return True
            wait(0.25)
        return False

    def operator():
        """The last operator action in the log of the word policy."""
        lines = log.read_text().splitlines() if log.exists() else []
        return next((x for x in map(json.loads, reversed(lines)) if "operator" in x), {})

    led = lambda control: leds.get(button[control][1], 0) > 0
    chapter = lambda: [i for i, note in enumerate(director.SOLO) if leds.get(note, 0)]
    colours = lambda: np.array([values.get(k, -1) for k in COLOURS])
    out = {}
    try:
        for _ in range(180):                                    # until its library is loaded and it sends
            wait(0.5)
            if "alive" in values:
                break
        wait(7)
        before = dict(values)
        keys_out.send(mido.Message("control_change", control=99, value=127))
        keys_out.send(mido.Message("note_on", note=100, velocity=127))
        wait(0.8)
        same = ("paramA", "paramB", "words", "black")
        untouched = (all(values.get(k) == before.get(k) for k in same) and not operator()
                     and not any(map(led, ("hold", "safe", "manual"))))
        for control, address in (("paramA", "paramA"), ("paramB", "paramB"), ("build", "tension")):
            turn(control, 127)
            high = values.get(address)
            turn(control, 0)
            out[control] = abs(high - 1) < 0.01 and values.get(address) < 0.3
        turn("dim", 127)
        high = values.get("dim")
        turn("dim", 0)
        out["dim"] = high > 0.3 and values.get("dim") < 0.01
        turn("dim", 127)
        for _ in range(10):                                # wait until no transition runs
            if values.get("xfade") in (0, 1):
                break
            wait(0.5)
        was = (values.get("deckA"), values.get("deckB"), values.get("xfade"))
        press("next", 1.5)
        out["next"] = was != (values.get("deckA"), values.get("deckB"), values.get("xfade"))
        for control in ("hold", "safe", "manual", "arm"):
            press(control)
            lit = led(control)
            press(control)
            out[control] = lit and not led(control)
        press("black")
        dark = values.get("black")
        press("black")
        out["black"] = dark > 0.9 and values.get("black") < 0.1
        first = chapter()
        press("forward")
        moved = chapter()
        press("back")
        out["forward"], out["back"] = moved != first, chapter() == first and moved != first
        for control, factor in (("half", 0.5), ("double", 2.0)):
            bpm = values.get("bpm")
            press(control, 1.0)
            out[control] = abs(values.get("bpm") / bpm - factor) < 0.15 * factor
        for _ in range(500):                              # push on beat three of a bar, so that a change shows
            _, beat = rx.series("/vj/beat", time.monotonic() - 0.1)
            if len(beat) and 1.9 < beat[-1] % 4 < 2.2:
                break
            time.sleep(0.01)
        at = press("beat_one", 2.0)
        t, beat = rx.series("/vj/beat", at + 1.5)
        rest = director.wrap(beat - (t - at) * values.get("bpm") / 60, 4)          # the bar position of the push
        out["beat_one"] = bool(len(rest)) and abs(float(np.median(rest))) < 0.7    # was 2, is now beat one
        press("mark", 0.3)
        t, drop = rx.series("/vj/drop", time.monotonic() - 0.4)
        out["mark"] = bool(len(drop) and drop.max() > 0.8)

        press("hold", 8)            # no new pair comes from the music; the palette of the start has faded in
        show = director.CHAPTERS[(chapter() or [0])[0]]
        count = len(director.PALETTES[show.name])
        pairs = [np.array(director.palette_of(show, i)) for i in range(count)]
        start = colours()
        i = int(np.argmin([np.abs(start - pair).max() for pair in pairs]))
        near = lambda goal: bool(np.abs(colours() - goal).max() < 0.1)
        for control, value, goal in (("pair", 127, pairs[(i + count - 1) % count]),
                                     ("hue", 64, np.array(director.palette_of(show, i, hue=64 / 127)))):
            turn(control, value, 8)
            there = near(goal)
            turn(control, 0, 8)
            out[control] = there and near(start) and bool(np.abs(goal - start).max() > 0.1)
        press("hold")

        strictness = json.loads(vocals.RULES.read_text())["learn"]["strictness"]
        press("more")
        more = operator()
        out["more"] = more.get("operator") == "more_words" and more["strictness"] < strictness
        press("fewer")
        fewer = operator()
        out["fewer"] = fewer.get("operator") == "fewer_words" and fewer["strictness"] > more.get("strictness", 1)

        turn("words", 127)
        out["words_without_text"] = peak(4) == 0
        singer.sings = True
        until_text()
        loud = peak(8)
        turn("words", 0)
        quiet = peak(8)
        out["words"] = bool(loud and loud > 0.3 and quiet == 0)
        turn("words", 127)
        shown = until_text()
        press("hide", 1.0)
        out["hide"] = shown and peak(10) == 0 and operator().get("operator") == "hide_that"
        out["director_still_runs"] = thread.is_alive()
    finally:
        thread.join(230)
        rx.close()
        led_in.close()
        keys_out.close()
        for (module, key), value in saved.items():
            setattr(module, key, value)
    status, numbers = verdict(all(out.values()), untouched, controls=out, note="real knob numbers need the operator")
    missed = sorted({*director.FADERS, *director.KNOBS, *director.BUTTONS} - set(out))
    if status == "PASS" and missed:
        status, numbers["not_covered"] = "NOT PROVEN", missed
    return status, numbers


def gate11_magic(rig):
    """Magic's own master fader and black button, on a virtual device in a test build."""
    name = "verify-midi"
    with mido.open_input(name, virtual=True), mido.open_output(name, virtual=True) as out:
        rig.open(test_project(rig.folder, "Midi", looks(), MIDI_DEVICE=name))
        brightness = lambda: float(rig.watch(1.5).small.mean())
        rig.show(2)
        full = brightness()
        out.send(mido.Message("control_change", control=build.MASTER_CC, value=20))
        low = brightness()
        out.send(mido.Message("control_change", control=build.MASTER_CC, value=127))
        out.send(mido.Message("note_on", note=build.BLACK_NOTE, velocity=127))
        black = brightness()
        out.send(mido.Message("note_off", note=build.BLACK_NOTE))
        again = brightness()
    rig.open()
    numbers = {"full": round(full, 4), "fader_low": round(low, 4), "black_held": round(black, 4),
               "released": round(again, 4)}
    if abs(low - full) < 0.1 * full and abs(black - full) < 0.1 * full:          # no effect at all
        return None, dict(numbers, reason="Magic did not take the virtual MIDI device: the operator must try it")
    return full > 0.005 and low < 0.6 * full and black < 0.1 * full and again > 0.5 * full, numbers
