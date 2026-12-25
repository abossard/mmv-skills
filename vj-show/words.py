#!/usr/bin/env python3
"""Sung words as light: (text, role, size) -> text image, and the Syphon stream 'VJ Words' that carries it.

    screen = Screen()                                   # opens the Syphon server 'VJ Words'
    screen.say(text, role, hold_seconds, loud, bpm)     # role: hero, line or texture; loud 0..1
    level, mode = screen.tick(beat)                     # call often; send /vj/words = fader * level, /vj/wordMode = mode

The image is not a picture of the words. W_words reads it as data:
    red    the letters (coverage x opacity)
    green  a soft field around the letters, for glow and for dimming the look near them
    blue   when each letter, word or row appears, 0 first .. 1 last; the bottom left corner holds the strength
All layout and style numbers are in words.json, key "typography". See docs/words.md.

CLI: words.py TEXT [--role R] [--loud X] [--mode M] [--size WxH] -o FILE.png     render one image
     words.py --play [--bpm N] [--seconds N] PHRASE...                          loop phrases into Syphon
"""
import argparse
import itertools
import json
import math
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from pathlib import Path

import AppKit
import numpy as np
import objc
from PIL import Image
from scipy.ndimage import gaussian_filter

STYLE_FILE = Path(__file__).resolve().parent / "words.json"
MODES = ("fill", "eclipse", "horizon", "slices", "print")          # the values of the W_words input WordMode
SERVER = "VJ Words"
MEASURE = 200.0                                                    # point size at which lines are measured


def load_style(path: Path = STYLE_FILE) -> dict:
    return json.loads(Path(path).read_text())["typography"]


# ---- calculations: choice and timing ----------------------------------------

def treatment(loud: float, style: dict) -> dict:
    """The numbers of a word at this loudness: between style.loudness.quiet and style.loudness.loud."""
    quiet, full = style["loudness"]["quiet"], style["loudness"]["loud"]
    t = min(max(loud, 0.0), 1.0)
    return {name: quiet[name] + (full[name] - quiet[name]) * t for name in full}


def mode_for(role: str, loud: float, turn: int, style: dict) -> int:
    """The WordMode of the turn-th text: the allowed modes of the role take turns."""
    allowed = style["modes"][role]["loud" if loud >= style["loudness"]["threshold"] else "quiet"]
    return MODES.index(allowed[turn % len(allowed)])


def presence(beat: float, start: float, end: float, style: dict) -> float:
    """0..1: eased in from `start`, eased out until `end`, all in beats."""
    def ease(x):
        x = min(max(x, 0.0), 1.0)
        return x * x * (3 - 2 * x)

    timing = style["timing"]
    return ease((beat - start) / timing["attack_beats"]) * ease((end - beat) / timing["release_beats"])


def shader_values(style: dict) -> dict:
    """The W_words inputs that come from the style, not from the music."""
    return dict(style["shader"], WordHorizon=style["horizon"], WordRows=style["roles"]["texture"]["rows"])


# ---- calculations: typography ------------------------------------------------

def tidy(text: str, upper: bool) -> str:
    text = "".join(c for c in text if c.isprintable() or c.isspace())          # no zero width characters
    text = " ".join(text.split()).replace("'", "\u2019").strip(" .,;:-\"")
    return text.upper() if upper else text


def _attributes(family: dict, look: dict, px: float) -> dict:
    if family["font"] == "system":
        font = AppKit.NSFont.systemFontOfSize_weight_width_(px, look["weight"], family["width"])
    else:
        font = AppKit.NSFont.fontWithName_size_(family["font"], px)
        if font is None:
            raise ValueError("unknown font %s" % family["font"])
    return {AppKit.NSFontAttributeName: font, AppKit.NSForegroundColorAttributeName: AppKit.NSColor.whiteColor(),
            AppKit.NSTrackingAttributeName: look["tracking"] * px}           # tracking keeps the pair kerning


def _string(text: str, attributes: dict):
    return AppKit.NSAttributedString.alloc().initWithString_attributes_(text, attributes)


def _width(text: str, attributes: dict) -> float:
    tracking = attributes[AppKit.NSTrackingAttributeName] if text else 0.0      # none after the last letter
    return _string(text, attributes).size().width - tracking


def break_lines(words: list, widths, max_lines: int, box_w: float, box_h: float, pitch: float, cap: float):
    """-> (lines, scale): the line breaks that allow the largest letters. widths(line) is measured at MEASURE."""
    best = None
    for count in range(1, min(max_lines, len(words)) + 1):
        for cuts in itertools.combinations(range(1, len(words)), count - 1):
            lines = [" ".join(words[a:b]) for a, b in zip((0, *cuts), (*cuts, len(words)))]
            scale = min(box_w / max(widths(line) for line in lines), box_h / (cap + (count - 1) * pitch))
            score = scale * 0.9 ** (count - 1)                                 # fewer lines if nearly as large
            if best is None or score > best[0]:
                best = (score, lines, scale)
    return best[1], best[2]


def _block(text, role, mode, size, look, style):
    """Draw calls [(string, x, baseline from the bottom)] and reveal boxes [(x0, y0, x1, y1, order)] of a text."""
    width, height = size
    family = style["roles"][role]
    words = tidy(text, family["upper"]).split()[:family["max_words"]]
    probe = _attributes(family, look, MEASURE)
    cap = probe[AppKit.NSFontAttributeName].capHeight()
    margin = style["margin"] * min(size)
    standing = MODES[mode] == "horizon"
    bottom = style["horizon"] * height + 0.012 * height                        # just above the horizon line
    box_w = (width - 2 * margin) * family["width_share"] * look["scale"]
    room = height - margin - bottom if standing else height - 2 * margin
    box_h = min(room, family["height_share"] * height) * look["scale"]
    lengths = {word: _width(word, probe) for word in words}                    # the search adds up word widths
    space = _width("x x", probe) - 2 * _width("x", probe)
    tall = max(1.0, height / width)                                            # a portrait frame takes more lines
    lines, scale = break_lines(words, lambda line: sum(lengths[w] for w in line.split(" ")) + space * line.count(" "),
                               round(family["max_lines"] * tall), box_w, box_h, family["leading"] * MEASURE, cap)
    attributes = _attributes(family, look, MEASURE * scale)
    widest = max(_width(line, attributes) for line in lines)
    fit = min(1.0, box_w / widest)                       # the system font is not exactly linear in size
    if fit < 1.0:
        scale *= fit
        attributes = _attributes(family, look, MEASURE * scale)
    cap, pitch = attributes[AppKit.NSFontAttributeName].capHeight(), family["leading"] * MEASURE * scale
    block = cap + (len(lines) - 1) * pitch
    baseline = (bottom if standing else (height - block) / 2) + (len(lines) - 1) * pitch

    letters = role == "hero"
    total = max(1, sum(len(line.replace(" ", "")) if letters else len(line.split()) for line in lines) - 1)
    draws, boxes, seen = [], [], 0
    for line in lines:
        x = (width - _width(line, attributes)) / 2
        draws.append((_string(line, attributes), x, baseline))
        start = 0
        for part in (line if letters else line.split(" ")):
            at = line.index(part, start)
            start = at + len(part)
            if part == " ":
                continue
            boxes.append((x + _width(line[:at], attributes), baseline - 0.05 * cap,
                          x + _width(line[:start], attributes), baseline + 1.1 * cap, seen / total))
            seen += 1
        baseline -= pitch
    return draws, boxes


def _rows(text, role, size, look, style):
    """The wallpaper layout: rows of the text, repeated so that they wrap around the frame. -> (draws, boxes)."""
    width, height = size
    family, rows = style["roles"]["texture"], style["roles"]["texture"]["rows"]
    words = tidy(text, family["upper"])
    pitch = height / rows
    probe = _attributes(family, look, MEASURE)
    scale = pitch * family["cap_share"] * look["scale"] / probe[AppKit.NSFontAttributeName].capHeight()
    scale = min(scale, 0.9 * width / _width(words, probe))
    attributes = _attributes(family, look, MEASURE * scale)
    string, cap = _string(words, attributes), attributes[AppKit.NSFontAttributeName].capHeight()
    length = _width(words, attributes)
    count = max(1, int(width // (length + family["gap"] * MEASURE * scale)))
    period = width / count
    draws, boxes = [], []
    for row in range(rows):
        baseline = row * pitch + (pitch - cap) / 2
        draws += [(string, k * period + (row % 2) * period / 2, baseline) for k in range(-1, count + 1)]
        boxes.append((0, row * pitch, width, (row + 1) * pitch, (rows - 1 - row) / max(1, rows - 1)))
    return draws, boxes


def _draw(draws, size) -> np.ndarray:
    """Coverage 0..1 of the drawn strings, top row first."""
    width, height = size
    bitmap = AppKit.NSBitmapImageRep.alloc().initWithBitmapDataPlanes_pixelsWide_pixelsHigh_bitsPerSample_samplesPerPixel_hasAlpha_isPlanar_colorSpaceName_bytesPerRow_bitsPerPixel_(
        None, width, height, 8, 4, True, False, AppKit.NSDeviceRGBColorSpace, width * 4, 32)
    AppKit.NSGraphicsContext.saveGraphicsState()
    AppKit.NSGraphicsContext.setCurrentContext_(AppKit.NSGraphicsContext.graphicsContextWithBitmapImageRep_(bitmap))
    AppKit.NSColor.blackColor().set()
    AppKit.NSRectFill(AppKit.NSMakeRect(0, 0, width, height))
    for string, x, baseline in draws:
        string.drawWithRect_options_(AppKit.NSMakeRect(x, baseline, 0, 0), 0)      # origin = baseline
    AppKit.NSGraphicsContext.restoreGraphicsState()
    data = bitmap.bitmapData()
    return np.frombuffer(data, np.uint8)[::4].reshape(height, width).astype(np.float32) / 255


def _soft_field(cover, sigmas) -> np.ndarray:
    """A near and a wide blur of the letters, at quarter size for speed."""
    height, width = cover.shape
    small = np.asarray(Image.fromarray(cover, "F").reduce(4))
    near, wide = (gaussian_filter(small, sigma / 4) for sigma in sigmas)
    field = np.clip(1.1 * near + 0.9 * wide, 0, 1).astype(np.float32)
    return np.asarray(Image.fromarray(field, "F").resize((width, height), Image.BILINEAR))


def render(text: str, role: str, size=(1920, 1080), loud: float = 1.0, mode: int = 0, style: dict = None) -> np.ndarray:
    """-> (height, width, 4) uint8, top row first: letters, soft field, order, 255. Black for an empty text."""
    style = style or load_style()
    width, height = size
    out = np.zeros((height, width, 4), np.uint8)
    out[..., 3] = 255
    if not tidy(text, False):
        return out
    look = treatment(loud, style)
    wallpaper = role == "texture" or MODES[mode] == "print"
    with objc.autorelease_pool():                          # the show renders thousands of texts in one thread
        if wallpaper:
            draws, boxes = _rows(text, role, size, look, style)
        else:
            draws, boxes = _block(text, role, mode, size, look, style)
        cover = _draw(draws, size)
    if look["blur"] * height >= 0.5:
        cover = gaussian_filter(cover, look["blur"] * height)
    cover = cover * look["opacity"]
    halo = style["halo"] * height
    order = np.zeros((height, width), np.float32)
    pad = 0 if wallpaper else halo
    for grow in (pad, 0):          # the surroundings for the glow first, then the letters own their pixels
        for x0, y0, x1, y1, value in sorted(boxes, key=lambda b: -b[4]):
            order[max(0, int(height - y1 - grow)):max(0, int(height - y0 + grow)),
                  max(0, int(x0 - grow / 2)):max(0, int(x1 + grow / 2))] = value
    order[-4:, :4] = look["opacity"]                     # the corner W_words reads: how far the look steps back
    out[..., 0] = np.rint(cover * 255)
    out[..., 1] = np.rint(_soft_field(cover, (0.35 * halo, 1.4 * halo)) * 255)
    out[..., 2] = np.rint(order * 255)
    return out


# ---- actions: Syphon and the show ---------------------------------------------

class Sender:
    """The Syphon server 'VJ Words'. The stream is bottom row first, as OpenGL apps like Magic expect."""

    def __init__(self, size=(1920, 1080), name: str = SERVER):
        import syphon
        from Foundation import NSDate, NSRunLoop
        from syphon.utils.numpy import copy_image_to_mtl_texture
        from syphon.utils.raw import create_mtl_texture
        self.server = syphon.SyphonMetalServer(name)
        self.texture = create_mtl_texture(self.server.device, *size)
        self.upload = copy_image_to_mtl_texture
        self.pump = lambda: NSRunLoop.currentRunLoop().runUntilDate_(NSDate.date())
        self.published = 0.0

    def show(self, image: np.ndarray):
        self.upload(np.ascontiguousarray(image[::-1]), self.texture)
        self.publish()

    def publish(self):
        with objc.autorelease_pool():
            self.server.publish_frame_texture(self.texture)
        self.published = time.monotonic()

    def keep(self):
        """Call from the main thread: lets new clients find the server and get the current image."""
        with objc.autorelease_pool():
            self.pump()
        if time.monotonic() - self.published > 0.5:
            self.publish()

    def close(self):
        self.server.stop()


@dataclass(frozen=True)
class Cue:
    start: float            # beats
    end: float
    mode: int
    text: str = ""


class Screen:
    """One text at a time: rendered in the background, shown from the next beat, never swapped while visible."""

    def __init__(self, size=(1920, 1080), style: dict = None, sender=None):
        self.size, self.style = size, style or load_style()
        self.sender = sender or Sender(size)
        self.worker = ThreadPoolExecutor(1)
        self.cue, self.waiting, self.turn, self.beat = None, None, 0, None
        self.sender.show(render("", "hero", size, style=self.style))

    def say(self, text: str, role: str, hold_seconds: float, loud: float = 1.0, bpm: float = 120.0):
        """Show this next. A newer text replaces one that still waits."""
        if not tidy(text, False):
            return
        mode = mode_for(role, loud, self.turn, self.style)
        self.turn += 1
        hold = max(self.style["timing"]["min_hold_beats"], hold_seconds * bpm / 60)
        image = self.worker.submit(render, text, role, self.size, loud, mode, self.style)
        self.waiting = (image, hold, mode, text)

    def tick(self, beat: float):
        """-> (level 0..1, mode) at this beat."""
        timing = self.style["timing"]
        if self.cue and self.beat is not None and abs(beat - self.beat) > 2:        # the beat count jumped
            self.cue = replace(self.cue, start=self.cue.start + beat - self.beat, end=self.cue.end + beat - self.beat)
        self.beat = beat
        if self.cue and beat >= self.cue.end:
            self.cue = None
        if self.waiting and self.waiting[0].done():
            image, hold, mode, text = self.waiting
            if self.cue is None:
                self.waiting = None                             # a text that cannot be drawn is not tried again
                self.sender.show(image.result())
                start = math.ceil(beat)
                end = start + timing["attack_beats"] + hold + timing["release_beats"]
                self.cue = Cue(start, end, mode, text)
            else:                                                                   # let the old one leave first
                self.cue = replace(self.cue, end=min(self.cue.end, math.ceil(beat) + timing["release_beats"]))
        self.sender.keep()
        if self.cue is None:
            return 0.0, 0
        return presence(beat, self.cue.start, self.cue.end, self.style), self.cue.mode

    def close(self):
        self.worker.shutdown(wait=False, cancel_futures=True)
        self.sender.close()


# ---- command line -------------------------------------------------------------

def _play(phrases, role, loud, bpm, seconds, size, port):
    """Loop phrases into Syphon, and send level and mode to Magic when --port is given."""
    screen = Screen(size)
    sock = None
    if port:
        import socket
        import director
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    started, spoken = time.monotonic(), 0
    try:
        while not seconds or time.monotonic() - started < seconds:
            beat = (time.monotonic() - started) * bpm / 60
            if beat >= spoken * 12:
                screen.say(phrases[spoken % len(phrases)], role, 6 * 60 / bpm, loud, bpm)
                spoken += 1
            level, mode = screen.tick(beat)
            if sock:
                alive = int(beat)                  # Magic drops the words when this count stands still
                for address, value in (("/vj/words", level), ("/vj/wordMode", mode), ("/vj/alive", alive)):
                    sock.sendto(director.osc(address, value), ("127.0.0.1", port))
            time.sleep(1 / 60)
    finally:
        screen.close()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("text", nargs="+")
    ap.add_argument("--role", default="hero", choices=("hero", "line", "texture"))
    ap.add_argument("--loud", type=float, default=1.0)
    ap.add_argument("--mode", default="fill", choices=MODES)
    ap.add_argument("--size", default="1920x1080")
    ap.add_argument("-o", "--out")
    ap.add_argument("--play", action="store_true")
    ap.add_argument("--bpm", type=float, default=120.0)
    ap.add_argument("--seconds", type=float, default=0.0)
    ap.add_argument("--port", type=int, default=0, help="with --play and no director: send level and mode by OSC, Magic: 8000")
    a = ap.parse_args(argv)
    size = tuple(int(v) for v in a.size.split("x"))
    if a.play:
        _play(a.text, a.role, a.loud, a.bpm, a.seconds, size, a.port)
    elif a.out:
        Image.fromarray(render(" ".join(a.text), a.role, size, a.loud, MODES.index(a.mode))).save(a.out)
    else:
        ap.error("give -o FILE.png or --play")


if __name__ == "__main__":
    main()
