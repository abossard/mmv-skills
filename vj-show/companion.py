#!/usr/bin/env python3
"""Optional helper of the live show. The show and the MIDI Mix work without it. While it runs, the lamps of the
MIDI Mix show the look, the colour and the effects that are on. Control+C gives everything back to the MIDI Mix.

    .venv/bin/python vj-show/companion.py                      lamps only
    .venv/bin/python vj-show/companion.py say "TEXT" ...       show each text
    .venv/bin/python vj-show/companion.py say                  show each line that you type or pipe in (lyrics)
    .venv/bin/python vj-show/companion.py auto [--every 16]    another look and colour every N seconds
"""
import argparse
import queue
import random
import socket
import struct
import sys
import threading
import time

import mido

import live_show as live
from live_show import build, m

LAMP_CHECK = 0.05       # s between two looks at the state
BPM = 120.0             # the clock of the texts


def osc(address, value):
    pad = lambda b: b + b"\0" * (4 - len(b) % 4)
    return pad(address.encode()) + pad(b",f") + struct.pack(">f", value)


def lamps(state):
    """{note: on} from the state that Magic reports."""
    slot, palette = round(state.get("LampSlot", 0)), round(state.get("LampPalette", 0))
    on = {live.MUTE[i]: i == slot for i in range(8)}
    on.update({live.SOLO[i]: i == palette for i in range(8)})
    on.update({live.REC[i]: state.get("Amount%d" % (i + 1), 0) > 0.02 for i in range(8)})
    return on


def overrides(rng):
    """One automatic step: {address: value}. The numbers on OSC start at 1, 0 gives the control back."""
    return {"/live/look": rng.randrange(live.LOOKS) + 1, "/live/palette": rng.randrange(len(live.PALETTES)) + 1}


def hold_of(text):
    """Seconds that a text stays."""
    return max(2.0, min(6.0, 0.35 * len(text.split())))


def run(texts=None, every=None):
    """texts: a queue of texts to show, or None. every: seconds between two automatic steps, or None."""
    send = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    back = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    back.bind(("127.0.0.1", build.OSC_OUT))
    back.setblocking(False)
    name = next((n for n in mido.get_output_names() if build.MIDI_DEVICE in n), None)
    lamp = mido.open_output(name) if name else None
    screen = None
    if texts is not None:
        from words import Screen
        screen = Screen((1920, 1080))
    put = lambda address, value: send.sendto(osc(address, value), ("127.0.0.1", build.OSC_IN))
    state, lit, alive, beat_at, step_at = {}, {}, 0, 0.0, 0.0
    busy_until = 3.0        # Magic needs a moment to connect to the new text stream
    start = time.monotonic()

    def release():          # Magic holds the last value of each override: an old one must not count again
        for name in live.OVERRIDES:
            put(live.address_of(name), 0)

    release()
    try:
        while True:
            now = time.monotonic() - start
            if now >= beat_at:
                alive, beat_at = alive + 1, now + 1
                put("/live/alive", alive)
            if every and now >= step_at:
                step_at = now + every
                for address, value in overrides(random).items():
                    put(address, value)
            if screen:
                beat = now * BPM / 60
                if now >= busy_until and not texts.empty():
                    text = texts.get()
                    screen.say(text, "hero" if len(text.split()) < 3 else "line", hold_of(text), bpm=BPM)
                    busy_until = now + hold_of(text) + 2
                level, mode = screen.tick(beat)
                put("/live/words", level)
                put("/live/wordMode", mode)
            try:
                while True:
                    for address, _, args, _ in m.parse_packet(back.recv(1024)):
                        state[address.rsplit("/", 1)[1]] = args[0]
            except BlockingIOError:
                pass
            for note, on in lamps(state).items():
                if lamp and lit.get(note) != on:
                    lit[note] = on
                    lamp.send(mido.Message("note_on", note=note, velocity=127 if on else 0))
            time.sleep(1 / 60 if screen else LAMP_CHECK)
    except KeyboardInterrupt:
        pass
    finally:
        release()
        for note in lit:
            lamp.send(mido.Message("note_on", note=note, velocity=0))
        if screen:
            screen.close()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    command = ap.add_subparsers(dest="command")
    command.add_parser("say").add_argument("text", nargs="*")
    command.add_parser("auto").add_argument("--every", type=float, default=16)
    a = ap.parse_args(argv)
    texts = None
    if a.command == "say":
        texts = queue.Queue()
        for text in a.text:
            texts.put(text)
        if not a.text:
            read = lambda: [texts.put(line.strip()) for line in sys.stdin if line.strip()]
            threading.Thread(target=read, daemon=True).start()
    run(texts, getattr(a, "every", None))


if __name__ == "__main__":
    main()
