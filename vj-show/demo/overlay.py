"""A small MIDI Mix that shows what the director does: every message passes through it on the way to Magic."""
import math
import time

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from demo_director import FONT, live

W, H = 344, 214
AMBER, CYAN, RED, LIT, IDLE = (255, 176, 0), (0, 214, 255), (255, 40, 70), (190, 255, 60), (78, 78, 84)


class Mix:
    def __init__(self, real):
        self.real = real
        self.clear()
        self.values = {}
        self.font = ImageFont.truetype(FONT, 10)
        self.big = ImageFont.truetype(FONT, 14, index=1)

    def clear(self):
        self.down, self.touched, self.look, self.colour = set(), {}, None, None

    def send(self, message):
        self.real.send(message)
        now = time.monotonic()
        if message.type == "control_change":
            if self.values.get(message.control) != message.value:
                self.values[message.control] = message.value
                self.touched["cc", message.control] = now
        elif message.type == "note_on" and message.velocity:
            self.down.add(message.note)
            self.touched["note", message.note] = now
            if message.note in live.MUTE:
                self.look = message.note
            if message.note in live.SOLO:
                self.colour = message.note
        else:
            self.down.discard(message.note)

    def recent(self, kind, number, seconds=0.7):
        return time.monotonic() - self.touched.get((kind, number), -9) < seconds

    def names(self):
        """The controls of the last moment, newest first."""
        rows = (("TOP KNOB", live.TOP), ("MIDDLE KNOB", live.MIDDLE), ("BOTTOM KNOB", live.BOTTOM),
                ("FADER", live.FADERS))
        label = {("cc", n): "%s %d" % (row, i + 1) for row, numbers in rows for i, n in enumerate(numbers)}
        label[("cc", live.MASTER)] = "MASTER FADER"
        for row, numbers in (("MUTE", live.MUTE), ("SOLO", live.SOLO), ("REC ARM", live.REC)):
            label.update({("note", n): "%s %d" % (row, i + 1) for i, n in enumerate(numbers)})
        label[("note", live.BANK_LEFT)], label[("note", live.BANK_RIGHT)] = "BANK LEFT", "BANK RIGHT"
        now = time.monotonic()
        new = sorted((k for k, t in self.touched.items() if now - t < 0.9 and k in label),
                     key=lambda k: -self.touched[k])
        return [label[k] for k in new[:2]]

    def draw(self, note):
        """(image, alpha, position) for demo_director.paste, bottom right."""
        image = Image.new("RGBA", (W, H), (0, 0, 0, 180))
        d = ImageDraw.Draw(image)
        for y, text in ((54, "MUTE"), (68, "+SOLO"), (82, "REC")):
            d.text((8, y), text, font=self.font, fill=(150, 150, 150, 255))
        for i in range(8):
            x = 48 + i * 32
            for row, numbers in enumerate((live.TOP, live.MIDDLE, live.BOTTOM)):
                n = numbers[i]
                y = 10 + row * 14
                hot = self.recent("cc", n)
                angle = math.radians(-135 + 270 * self.values.get(n, 0) / 127)
                d.ellipse((x - 6, y - 6, x + 6, y + 6), outline=LIT if hot else IDLE, width=2 if hot else 1)
                d.line((x, y, x + 6 * math.sin(angle), y - 6 * math.cos(angle)), fill=LIT if hot else (200, 200, 200), width=2)
            for row, (numbers, colour, held) in enumerate(((live.MUTE, AMBER, self.look), (live.SOLO, CYAN, self.colour),
                                                          (live.REC, RED, None))):
                n = numbers[i]
                on = n in self.down or self.recent("note", n, 0.35) or n == held
                d.rounded_rectangle((x - 11, 55 + row * 14, x + 11, 64 + row * 14), 2, fill=colour if on else IDLE)
            self.fader(d, x, live.FADERS[i])
        self.fader(d, 318, live.MASTER)
        for x, n, text in ((302, live.BANK_LEFT, "<"), (322, live.BANK_RIGHT, ">")):
            on = n in self.down or self.recent("note", n, 0.35)
            d.rounded_rectangle((x, 55, x + 16, 70), 2, fill=AMBER if on else IDLE)
            d.text((x + 5, 57), text, font=self.font, fill=(0, 0, 0, 255))
        line = "   ".join(filter(None, [" + ".join(self.names()), note]))
        d.text((10, 190), line, font=self.big, fill=(255, 255, 255, 255))
        data = np.asarray(image, np.float32)
        return data[..., :3], data[..., 3:] / 255, (1280 - W - 20, 720 - H - 20)

    def fader(self, d, x, n):
        hot = self.recent("cc", n)
        d.line((x, 100, x, 178), fill=IDLE, width=3)
        y = 174 - 70 * self.values.get(n, 0) / 127
        d.rounded_rectangle((x - 9, y - 4, x + 9, y + 4), 2, fill=LIT if hot else (215, 215, 215))
