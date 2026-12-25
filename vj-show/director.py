#!/usr/bin/env python3
"""Director of the VJ show: listens to the loopback input, follows beats and song parts, reads the MIDI Mix and
sends the show decisions to Magic as OSC (see DESIGN.md). emotion.py says which emotion the show has. By default it
needs no setting, reads nothing that an earlier run wrote and sends nothing over the network. `vj-show/show` installs,
builds and starts all of it.

    director.py run [--size WxH] [--seconds N] [--dry-run]                  live
        --library        remember songs, and know the indexed ones: position, drops, stored words, emotion
        --online         song names (Shazam) and lyrics from the network
        --small-models   words with the small models on the CPU
        --language CODE  the language of the singing; default: detected
        --midi-map FILE  the MIDI map that `learn` made, instead of the factory map
    director.py index DIR [--online] [--jobs N]     add a music folder to the library, with its words (resumable)
    director.py learn                               teach the MIDI Mix map
    director.py analyze FILE                        make the cue file of a song from an audio file
    director.py replay FILE                         print the decisions for an audio file
    director.py score [--songs 40] [--seconds 120]  beat accuracy against the VirtualDJ beatgrids
    director.py score --stems DIR [--songs 40]      live and mix-only drops and beats against the stems of DIR
"""
import argparse
import asyncio
import colorsys
import hashlib
import io
import json
import logging
import math
import os
import queue
import random
import re
import socket
import struct
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter, deque
from concurrent.futures import ProcessPoolExecutor, as_completed
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view
from scipy.io import wavfile
from scipy.ndimage import maximum_filter, median_filter
from scipy.signal import firwin, lfilter, resample_poly

import build
import emotion
import vocals

HERE = Path(__file__).resolve().parent
DATA, LOOKS = HERE / "data", HERE / "looks.json"
PALETTE_FILE, EMOTIONS_FILE = HERE / "palettes.json", HERE / "emotions.json"
DEVICE, CONTROLLER = "BlackHole 2ch", "MIDI Mix"
LOOPBACKS = (DEVICE, "BlackHole", "Loopback", "Soundflower", "VB-Cable")     # DEVICE first: Magic hears it
REOPEN_S = 3                # s without audio before the input is opened again
AUDIO = (".mp3", ".m4a", ".aac", ".aif", ".aiff", ".wav", ".flac", ".ogg", ".opus")
STEMS = ("kick", "hihat", "bass", "vocal")
LYRICS_SUNG = 0.8           # share of lyric lines that must start where the vocal stem has a voice
SAME_LINE = 2.0             # s between the starts of a prepared line and of the lyric line that it replaces
OSC_OUT, OSC_IN = ("127.0.0.1", 8000), ("127.0.0.1", 8001)

# ---- storyboard ------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Chapter:
    name: str
    families: tuple
    energy: float           # brightness budget outside drops
    minutes: tuple          # (min, max)
    hold: int               # beats that one look family stays


CHAPTERS = (          # hold: docs/references.md
    Chapter("Arrival", ("void", "optic", "particle"), 0.60, (5, 10), 128),
    Chapter("Blueprint", ("grid", "signal", "void"), 0.70, (6, 12), 64),
    Chapter("Descent", ("tunnel", "grid", "optic"), 0.80, (8, 15), 64),
    Chapter("Organism", ("fluid", "particle", "ribbon"), 0.65, (6, 12), 96),
    Chapter("Horizon", ("terrain", "ribbon", "particle"), 0.75, (6, 12), 64),
    Chapter("Overload", ("fractal", "tunnel", "signal", "grid"), 1.0, (10, 20), 32),
    Chapter("Afterglow", ("void", "ribbon", "fluid"), 0.50, (5, 15), 128),
)


def load_palettes(path=PALETTE_FILE):
    """{chapter name: [(main, accent) as hex RGB, ...]}."""
    data = json.loads(path.read_text())
    pairs = {c.name: [(main, accent) for main, accent in data[c.name]] for c in CHAPTERS}
    for name, found in pairs.items():
        if not found or not all(re.fullmatch("[0-9a-fA-F]{6}", code) for pair in found for code in pair):
            raise ValueError(f"{name}: each colour needs six hex digits")
    return pairs


PALETTES = load_palettes()
CALM = ("void", "particle", "fluid", "ribbon", "optic", "terrain")

# ---- change grammar --------------------------------------------------------------------------------------------

MODE = {"dissolve": 0, "wipe": 1, "cut": 2}
CHANGES = {             # event: (beats, mode)
    "cut": (0, "cut"), "drop": (2, "dissolve"), "build": (8, "wipe"), "breakdown": (16, "dissolve"),
    "song": (8, "dissolve"), "groove": (4, "dissolve"), "next": (4, "dissolve"), "safe": (4, "dissolve"),
    "chapter": (8, "dissolve"), "feel": (8, "dissolve"),
}
GROOVE_BEATS = 32
KEEPS_FAMILY = ("groove", "build", "breakdown", "drop", "cut")    # changes that stay in the look family for its hold
DARK_BEATS, DARK_DIM = 4, 0.06          # beats before a known drop that go near black, and the light that stays
SAFE_FADE = 16                          # beats per second by which SAFE ages a drop, so its light leaves softly

# ---- MIDI Mix (factory map) ------------------------------------------------------------------------------------

MUTE, SOLO, REC = ([first + 3 * k for k in range(8)] for first in (1, 2, 3))
FADERS = {"paramA": 19, "paramB": 23, "words": 27, "build": 31, "dim": 62}
KNOBS = {"pair": 16, "hue": 20}              # the top knobs of the first two strips
BUTTONS = {"next": MUTE[0], "hold": MUTE[1], "black": MUTE[2], "safe": MUTE[3], "manual": MUTE[4],
           "beat_one": MUTE[5], "half": MUTE[6], "double": MUTE[7], "arm": REC[0], "mark": REC[1],
           "hide": REC[2], "more": REC[3], "fewer": REC[4], "back": 25, "forward": 26, "feel": REC[5],
           "auto": REC[6], "neutral": REC[7], **{f"solo{i + 1}": note for i, note in enumerate(SOLO)}}
# On the emotion page these buttons are the emotions, in the order of emotions.json.
PADS = tuple(f"solo{i + 1}" for i in range(len(SOLO))) + ("auto", "neutral")
# The S_Grade inputs that the director sends: two colours of the palette, then the rest.
GRADE_COLOURS = ("main", "accent", "main2", "accent2", "bg")
GRADE = tuple(k + c for k in GRADE_COLOURS for c in "RGB") + ("spread", "shade", "pastel")
DEFAULTS = {"paramA": 0.5, "paramB": 0.5, "words": 1.0, "build": 0.0, "dim": 1.0, "pair": 0.0, "hue": 0.0}

# ---- audio features --------------------------------------------------------------------------------------------

SR, HOP, WIN = 22050, 441, 1024
FPS = SR / HOP                          # feature rows per second
LAG = 0.04                              # s from a beat to the end of the frame that shows it (fitted on VirtualDJ grids)
FLUX, LOW, HIGH, LEVEL, ON, OFF, BANDS = 0, 1, 2, 3, 4, 5, slice(6, 30)
# Which band rises and falls mark a beat (ON) and the point between two beats (OFF). Logistic regression on the
# VirtualDJ grids of 200 local songs that `score` does not use: bands pooled in 5 groups, rises then falls.
GROUPS = (0, 4, 7, 13, 18, 24)
ON_WEIGHTS = (4.8, 4.0, 2.3, 6.4, 1.8, 4.8, 2.5, 2.6, 6.0, 8.6)
OFF_WEIGHTS = (1.2, 1.3, 2.4, -5.9, 3.0, 1.2, -0.3, -1.4, -8.9, 2.1)
SILENCE = 10 ** (-55 / 20)


def _band_matrix(n=24):
    freq = np.fft.rfftfreq(WIN, 1 / SR)
    edges = np.searchsorted(freq, np.geomspace(30, 10000, n + 1))
    edges = np.maximum(edges, edges[0] + np.arange(n + 1))
    m = np.zeros((n, len(freq)))
    for i in range(n):
        m[i, edges[i]:edges[i + 1]] = 1 / (edges[i + 1] - edges[i])
    return m


MATRIX, FREQ = _band_matrix(), np.fft.rfftfreq(WIN, 1 / SR)


class Resampler:
    """Any device rate to SR, block by block; the device rate is never changed."""

    def __init__(self, rate):
        self.step, self.pos, self.tail = rate / SR, 0.0, np.zeros(1)
        self.taps = firwin(63, 0.45 * SR, fs=rate) if rate != SR else np.ones(1)
        self.zi = np.zeros(len(self.taps) - 1)

    def feed(self, x):
        if self.step == 1:
            return x
        y, self.zi = lfilter(self.taps, 1, x, zi=self.zi)
        y = np.concatenate([self.tail, y])
        at = np.arange(self.pos, len(y) - 1, self.step)
        self.pos = (at[-1] + self.step if len(at) else self.pos) - (len(y) - 1)
        self.tail = y[-1:]
        return np.interp(at, np.arange(len(y)), y)


class Features:
    """Stream of samples at SR -> one row per HOP: flux, low, high, level, on-beat and off-beat evidence,
    24 log bands."""

    def __init__(self):
        self.buf, self.prev = np.zeros(WIN - HOP), np.zeros(24)

    def feed(self, x):
        data = np.concatenate([self.buf, x])
        n = max(0, (len(data) - WIN) // HOP + 1)
        self.buf = data[n * HOP:]
        if not n:
            return np.zeros((0, 30))
        frames = sliding_window_view(data, WIN)[::HOP][:n]
        mag = np.abs(np.fft.rfft(frames * np.hanning(WIN), axis=1)) / WIN * 4
        bands = np.log1p(100 * mag @ MATRIX.T)
        change = np.diff(np.vstack([self.prev, bands]), axis=0)
        rise = np.maximum(0, change)
        self.prev = bands[-1]
        pooled = np.column_stack([np.maximum(0, sign * change)[:, a:b].mean(1)
                                  for sign in (1, -1) for a, b in zip(GROUPS, GROUPS[1:])])
        power = lambda lo, hi: np.sqrt((mag[:, (FREQ >= lo) & (FREQ < hi)] ** 2).sum(1))
        return np.column_stack([rise.mean(1), power(30, 150), power(2000, 10000),
                                np.sqrt((frames[:, -HOP:] ** 2).mean(1)), pooled @ ON_WEIGHTS, pooled @ OFF_WEIGHTS,
                                bands])


# ---- tempo and beat phase --------------------------------------------------------------------------------------

BPMS = np.arange(70, 180.25, 0.25)
TEMPO_PRIOR = np.exp(-0.5 * (np.log2(BPMS / 115) / 0.6) ** 2)


def onset_envelope(rows):
    """What tempo tracking listens to: beat evidence above its local mean."""
    e = rows[:, ON]
    return np.maximum(0, e - np.convolve(e, np.ones(25) / 25, "same"))


def tempo_scores(env):
    n = len(env)
    x = env - env.mean()
    ac = np.fft.irfft(np.abs(np.fft.rfft(x, 2 * n)) ** 2)[:n] / np.arange(n, 0, -1)
    lags = np.outer(np.arange(1, 9), 60 * FPS / BPMS)
    score = np.maximum(0, np.interp(lags, np.arange(n), ac, right=0)).mean(0)
    return score * TEMPO_PRIOR


def peak_bpm(score):
    i = int(np.argmax(score))
    if 0 < i < len(score) - 1:
        a, b, c = score[i - 1:i + 2]
        return BPMS[i] + 0.25 * 0.5 * (a - c) / (a - 2 * b + c - 1e-12)
    return BPMS[i]


def comb_phase(rows, period):
    """Score of 'the last beat was `ago` frames before the last row' for every ago in one period."""
    ago = np.arange(0, period, 0.5)
    at = len(rows) - 1 - ago[:, None] - np.arange(max(1, int(len(rows) / period) - 1)) * period
    frames = np.arange(len(rows))
    on = np.interp(at, frames, rows[:, ON], left=0).mean(1)
    off = np.interp(at - period / 2, frames, rows[:, OFF], left=0).mean(1)
    return ago, on + off


def wrap(x, n=1.0):
    return (x + n / 2) % n - n / 2


class Clock:
    """Continuous musical position in beats. It never runs backwards or jumps: corrections are slewed."""

    def __init__(self):
        self.beat, self.bpm, self.error = 0.0, 120.0, 0.0

    def aim(self, frac):
        """The position now should end in `frac`; a pending whole-beat shift is kept."""
        self.error = round(self.error) + wrap(frac - (self.beat + round(self.error)))

    def aim_bar(self, beat):
        self.error = wrap(beat - self.beat, 4)

    def tick(self, dt=1 / FPS):
        step = self.bpm / 60 * dt
        pull = max(-0.9 * step, min(step, self.error * 0.08))
        self.beat += step + pull
        self.error -= pull


class Tracker:
    """Live tempo and phase from the last seconds of audio."""

    def __init__(self, clock):
        self.clock, self.rows, self.n = clock, deque(maxlen=int(12 * FPS)), 0
        self.tempo, self.phase, self.ref, self.octave = np.zeros(len(BPMS)), np.zeros(32), 0.0, 1.0

    def push(self, row, hold=False):
        """Every half second: tempo from the onsets, phase from a slowly updated belief over 32 positions
        of the beat, counted from a free-running reference so clock corrections do not disturb it."""
        self.ref = (self.ref + self.clock.bpm / 60 / FPS) % 1
        self.rows.append(row)
        self.n += 1
        if hold or self.n % 25 or len(self.rows) < 4 * FPS:
            return
        rows = np.array(self.rows)
        env = onset_envelope(rows)
        if env[-int(2 * FPS):].max() < 0.02:
            return
        score = tempo_scores(env)
        self.tempo = 0.85 * self.tempo + score / (score.max() + 1e-12)
        self.clock.bpm = bpm = peak_bpm(self.tempo) * self.octave
        period = 60 * FPS / bpm
        ago, s = comb_phase(rows[-int(8 * FPS):], period)
        bins = np.arange(32) / 32
        v = np.interp(self.ref + bins, ago / period + LAG * bpm / 60, s, period=1)
        self.phase = 0.85 * self.phase + (v - v.mean()) / (v.std() + 1e-9)
        best = int(np.argmax(self.phase))
        a, b, c = self.phase[[best - 1, best, (best + 1) % 32]]
        self.clock.aim(self.ref + (best + 0.5 * (a - c) / (a - 2 * b + c - 1e-12)) / 32)


# ---- song parts ------------------------------------------------------------------------------------------------


class Parts:
    """Live song-part detector: groove, breakdown, build, drop, silence."""

    def __init__(self):
        self.part, self.beats, self.quiet, self.silent, self.run = "silence", deque(maxlen=240), 0, 0.0, 0
        self.lows, self.acc, self.ref = deque(maxlen=12), [], 0.0

    def push(self, row, new_beat):
        """Returns the new part when it changes, else None."""
        self.silent = self.silent + 1 / FPS if row[LEVEL] < SILENCE else 0.0
        self.lows.append(row[LOW])
        self.acc.append(row[[LOW, HIGH, FLUX]])
        part = self.part
        if self.silent > 1.5:
            part, self.acc, self.quiet = "silence", [], 0
        elif part == "silence" and not self.silent:
            part = "groove"
        elif part in ("breakdown", "build") and self.quiet >= 4 and np.mean(self.lows) > 0.7 * self.ref:
            part = "drop"
        if new_beat and self.acc:
            self.beats.append(np.mean(self.acc, axis=0))
            self.acc, self.run = [], self.run + 1
            if part != "silence" and len(self.beats) >= 8:
                part = self._on_beat(part, np.array(self.beats))
        if part == self.part:
            return None
        self.part, self.run = part, 0
        if part == "drop":
            self.quiet = 0
        return part

    def _on_beat(self, part, b):
        low, high, flux = b.T
        self.ref = np.percentile(low, 90)
        self.quiet = self.quiet + 1 if low[-1] < 0.4 * self.ref else 0
        rising = (len(b) >= 16 and high[-4:].mean() > 1.25 * high[-12:-8].mean()
                  and flux[-4:].mean() > 1.15 * flux[-12:-8].mean() and low[-4:].mean() < 0.8 * self.ref)
        if part == "drop":
            return "groove" if self.run >= 32 else part
        if part == "breakdown" and (low[-4:] >= 0.4 * self.ref).all():
            return "groove"
        if part in ("breakdown", "groove") and rising:
            return "build"
        if part == "groove" and self.quiet >= 4:
            return "breakdown"
        if part == "build" and self.run >= 32:
            return "breakdown" if self.quiet >= 4 else "groove"
        return part


def sections(low, high, flux, downbeat):
    """Song parts of a whole song from per-beat arrays: [[beat, part], ...]. Looks ahead, so it is exact."""
    n = len(low)
    on = median_filter((low > 0.4 * np.percentile(low, 90)).astype(int), 5)
    part = ["groove"] * n
    edges = [0] + [i for i in range(1, n) if on[i] != on[i - 1]] + [n]
    for a, b in zip(edges, edges[1:]):
        if on[a]:
            continue
        if b - a >= 8:
            part[a:b] = ["breakdown"] * (b - a)
        if b - a < 4 or b >= n or on[b:b + 8].sum() < 6:
            continue
        drop = min(n - 1, downbeat + 4 * round((b - downbeat) / 4))
        start = max(a, drop - 16)
        if drop - start >= 8 and any(x[drop - 8:drop].mean() > 1.15 * x[a:drop - 8].mean()
                                     for x in (high, flux) if drop - 8 > a):
            part[start:drop] = ["build"] * (drop - start)
        part[drop:drop + 32] = ["drop"] * len(part[drop:drop + 32])
    return [[i, p] for i, p in enumerate(part) if i == 0 or p != part[i - 1]]


# ---- cue files -------------------------------------------------------------------------------------------------

HAT_OFF = 0.5               # weight of a hihat between two beats, from the hihat stem
STEM_GRID = 0.2             # lead in kick score that the stem grid needs over the mix grid (105 VirtualDJ grids)


def fit_grid(rows, bpm):
    """Constant beat grid (bpm, time of the first beat in frames) with the most beat evidence."""
    t = np.arange(len(rows))
    best = (-1.0, bpm, 0.0)
    for b in np.arange(bpm * 0.985, bpm * 1.015, max(0.01, 60 * FPS / len(rows) / 8)):
        period = 60 * FPS / b
        phase = np.arange(0, period, 0.5)
        at = phase[:, None] + np.arange(int((len(rows) - period) / period)) * period
        score = np.interp(at, t, rows[:, ON]).mean(1) + np.interp(at + period / 2, t, rows[:, OFF]).mean(1)
        i = int(np.argmax(score))
        if score[i] > best[0]:
            best = (float(score[i]), float(b), float(phase[i]))
    return best[1], best[2]


def tempo_grid(rows):
    """(bpm, time of the first beat in frames) of a whole song."""
    env = onset_envelope(rows)
    size = int(12 * FPS)
    score = sum(tempo_scores(env[i:i + size]) for i in range(0, max(1, len(env) - size), size // 2))
    return fit_grid(rows, peak_bpm(score))


def kick_score(kick, bpm, first):
    """How much more the kick stem rises on the beats of a grid than between them."""
    period = 60 * FPS / bpm
    start = first % period
    at = start + np.arange(int((len(kick) - start) / period)) * period
    t = np.arange(len(kick))
    return np.interp(at, t, kick).mean() - np.interp(at + period / 2, t, kick).mean()


def per_beat(rows, edges):
    edges = np.clip(edges.astype(int), 0, len(rows))
    return np.array([rows[a:max(b, a + 1)].mean(0) for a, b in zip(edges, edges[1:])])


def feature_rows(audio):
    features = Features()                       # in blocks, to keep memory small for long recordings
    return np.vstack([features.feed(audio[i:i + 30 * SR]) for i in range(0, len(audio), 30 * SR)])


def level(x, edges):
    """RMS of x between each pair of sample positions."""
    edges = np.clip(np.asarray(edges, int), 0, len(x))
    total = np.r_[0, np.cumsum(np.square(x, dtype=float))][edges]
    return np.sqrt(np.maximum(0, np.diff(total)) / np.maximum(1, np.diff(edges)))


def vocal_times(vocal, mix):
    """[[start, end], ...] in seconds where somebody sings."""
    step = SR // 10
    loud = level(vocal, np.arange(len(vocal) // step + 1) * step) > max(0.01, 0.2 * np.sqrt(np.mean(np.square(mix))))
    edges = np.flatnonzero(np.diff(np.r_[0, loud.astype(int), 0])).reshape(-1, 2).tolist()
    joined = []
    for a, b in edges:
        if joined and a - joined[-1][1] < 10:           # a breath, not a pause
            joined[-1][1] = b
        else:
            joined.append([a, b])
    return [[a / 10, b / 10] for a, b in joined if b - a >= 5]


def make_cue(audio, stems=None):
    """Cue of a whole song. stems = {kick, hihat, bass, vocal} audio, aligned with `audio`."""
    rows = feature_rows(audio)
    if stems:                                   # a stems file is a few samples shorter than its song
        stems = {k: np.pad(v[:len(audio)], (0, max(0, len(audio) - len(v)))) for k, v in stems.items()}
    drums = bool(stems) and np.percentile(level(stems["kick"], np.arange(0, len(audio), SR // 2)), 90) > 0.01
    bpm, first, source = *tempo_grid(rows), "mix"
    if drums:                                   # a grid from kick and hihat alone, if it fits the kick better
        kick, hat = feature_rows(stems["kick"])[:, FLUX], feature_rows(stems["hihat"])[:, FLUX]
        alone = rows.copy()
        alone[:, ON], alone[:, OFF] = kick, HAT_OFF * hat
        other = tempo_grid(alone)
        ours, theirs = kick_score(kick, *other), kick_score(kick, bpm, first)
        if ours - theirs >= STEM_GRID * (abs(ours) + abs(theirs)):
            bpm, first, source = *other, "stems"
    period = 60 * FPS / bpm
    beats = per_beat(rows, first - 1 + np.arange(int((len(rows) - first) / period)) * period)
    novelty = np.r_[0, np.abs(np.diff(beats[:, BANDS], axis=0)).sum(1)]
    bass = np.r_[0, np.maximum(0, np.diff(beats[:, LOW]))]
    weight = novelty / (novelty.mean() + 1e-9) + bass / (bass.mean() + 1e-9)
    down = int(np.argmax([np.sort(weight[k::4])[-12:].sum() for k in range(4)]))
    first_s = (first + 1) / FPS - LAG + down * 60 / bpm
    low, high, flux = beats[down:, [LOW, HIGH, FLUX]].T
    if drums:                                   # kick and bass presence; bass alone is not enough
        edges = (first_s + np.arange(len(low) + 1) * 60 / bpm) * SR
        low = sum(w * x / (np.percentile(x, 90) + 1e-9)
                  for w, x in ((2, level(stems["kick"], edges)), (1, level(stems["bass"], edges))))
    return {"bpm": round(bpm, 3), "first": round(first_s, 3), "seconds": round(len(rows) / FPS, 1),
            "sections": sections(low, high, flux, 0), "marks": [], "name": None,
            "grid": source, "vocals": vocal_times(stems["vocal"], audio) if stems else None}


def cue_beat(cue, pos):
    return (pos - cue["first"]) * cue["bpm"] / 60


def cue_part(cue, beat):
    return next((p for b, p in reversed(cue["sections"]) if b <= beat + 0.05), "groove")


def cue_drops(cue):
    return sorted({b for b, p in cue["sections"] if p == "drop"} | set(cue["marks"]))


# ---- fingerprint -----------------------------------------------------------------------------------------------

FP_WIN, FP_HOP = 2048, 512
FP_PEAKS, FP_FAN = 12, 4    # peaks kept per second, later peaks each one is paired with
T_BITS = 17                 # a posting is song number << T_BITS | frame: 32768 songs of 50 minutes
MATCH_SHARE = 0.08          # of the query's hashes; measured: the song 0.2 to 0.9, a reversed copy of it up to 0.05
NEAR = 4                    # frames by which two matches of one place may differ
PIECE_S = 4                 # s of audio in one piece of position evidence; a new piece every 2 s
PIECES, GONE, LEAD = 30, 3, 3       # pieces kept; misses that end a position; lead that makes a position sure
PLACE_SHARE, PLACE_VOTES = 0.55, 8  # a piece fits every place with this share of its best votes, and this many
UNSURE = 3                  # failed lookups in a row after which the position in the locked song is not sure
# Speeds of a DJ pitch fader, the likely ones first. A match needs the speed within about 0.5 %.
SPEEDS = tuple(1 + sign * d for d in (.01, .02, .015, .005, .03, .025, .04, .035) for sign in (1, -1))


def fingerprint(x):
    """Spectral-peak pair hashes of audio at SR: (hash, frame of the first peak)."""
    if len(x) < FP_WIN * 4:
        return np.zeros(0, np.uint32), np.zeros(0, np.uint32)
    frames = sliding_window_view(x, FP_WIN)[::FP_HOP]
    window = np.hanning(FP_WIN)
    s = np.vstack([np.log(np.abs(np.fft.rfft(frames[i:i + 2000] * window, axis=1))[:, :512] + 1e-6).astype(np.float32)
                   for i in range(0, len(frames), 2000)])
    t, f = np.nonzero((s == maximum_filter(s, size=(11, 21))) & (s > -3))
    second = t // (SR // FP_HOP)            # the strongest of each second, so quiet parts keep their peaks
    order = np.lexsort((-s[t, f], second))
    keep = np.sort(order[np.arange(len(order)) - np.searchsorted(second[order], second[order]) < FP_PEAKS])
    t, f = t[keep], f[keep]
    hashes, times = [], []
    for k in range(1, FP_FAN + 1):
        dt, ok = t[k:] - t[:-k], np.abs(f[k:] - f[:-k]) <= 64
        ok &= (dt > 0) & (dt < 64)
        hashes.append((f[:-k][ok] << 15) | (f[k:][ok] << 6) | dt[ok])
        times.append(t[:-k][ok])
    return np.concatenate(hashes).astype(np.uint32), np.concatenate(times).astype(np.uint32)


@dataclass(frozen=True)
class Segment:
    songs: list                 # song id by number; None = not in the library any more
    hashes: np.ndarray          # sorted
    posts: np.ndarray           # song number and frame of each hash


def segment(prints):
    """{song: (hashes, times)} -> Segment."""
    key = np.empty(sum(len(h) for h, _ in prints.values()), np.uint64)
    at = 0
    for number, (h, t) in enumerate(prints.values()):
        key[at:at + len(h)] = (h.astype(np.uint64) << np.uint64(32)) | np.uint64(number << T_BITS) | t.astype(np.uint64)
        at += len(h)
    key.sort()
    return Segment(list(prints), (key >> np.uint64(32)).astype(np.uint32), key.astype(np.uint32))


def build_index(prints):
    """An index is a list of segments."""
    return [segment(prints)] if prints else []


def index_of(library):
    """The stored segment of the library, without songs that left it, plus the songs learned since."""
    stored = {id(e["store"]): e["store"] for e in library.values() if "store" in e}
    index = [replace(g, songs=[k if "store" in library.get(k, ()) else None for k in g.songs]) for g in stored.values()]
    return index + build_index({k: v["print"] for k, v in library.items() if "print" in v})


def matches(index, hashes, times):
    """Votes of a query: (song ids, song number, frame of the query start, votes), one row per (song, frame)."""
    songs, found = [], []
    for g in index:
        lo, hi = np.searchsorted(g.hashes, hashes), np.searchsorted(g.hashes, hashes, "right")
        n = hi - lo
        at = np.repeat(lo, n) + np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n)
        post = np.asarray(g.posts[at]).astype(np.int64)
        number, frame = post >> T_BITS, post & ((1 << T_BITS) - 1)
        live = np.array([k is not None for k in g.songs])[number]
        found.append((((number + len(songs)) << 32) + frame - np.repeat(times.astype(np.int64), n) + (1 << 30))[live])
        songs += g.songs
    keys, votes = np.unique(np.concatenate(found or [np.zeros(0, np.int64)]), return_counts=True)
    near = np.diff(keys) == 1
    if len(keys):
        votes = votes + np.r_[0, votes[:-1] * near] + np.r_[votes[1:] * near, 0]
    return songs, keys >> 32, (keys & 0xffffffff) - (1 << 30), votes


def at_speed(x, speed):
    """Audio that was played at `speed`, as it sounds at speed 1."""
    return x if speed == 1 else resample_poly(x, round(speed * 1000), 1000)


def same_audio(library, song):
    """The entries that do not count against `song`: itself, other edits of its audio and, when it is indexed,
    what was learned live."""
    cue = library.get(song, {}).get("cue", {})
    learned = [k for k, e in library.items() if not e["cue"].get("files")] if cue.get("files") else []
    return {song, *cue.get("twins", ()), *learned}


def locate(index, hashes, times, library=None):
    """(song, seconds into the song where the query starts, votes) or None. In a song with repeated parts the
    seconds are one of several places; `agreed` tells which."""
    songs, number, frame, votes = matches(index, hashes, times)
    if not len(votes):
        return None
    best = int(np.argmax(votes))
    ours = same_audio(library or {}, songs[number[best]])
    rival = votes[np.array([k not in ours for k in songs], bool)[number]].max(initial=0)
    if votes[best] < max(15, MATCH_SHARE * len(hashes)) or votes[best] < 2 * rival:
        return None
    return songs[number[best]], int(frame[best]) * FP_HOP / SR, int(votes[best])


def places(index, song, piece):
    """{frame of the song at which the piece may start: votes}. The piece is tried at several shifts inside one
    hop, so that no repetition wins only because it lies better on the frames."""
    found = {}
    for shift in range(0, FP_HOP, FP_HOP // 4):
        songs, number, frame, votes = matches(index, *fingerprint(piece[shift:]))
        mine = np.array([k == song for k in songs], bool)[number]
        for f, v in zip(frame[mine].tolist(), votes[mine].tolist()):
            found[f] = max(v, found.get(f, 0))
    least = max(PLACE_VOTES, PLACE_SHARE * max(found.values(), default=0))
    return {f: v for f, v in found.items() if v >= least}


def agreed(pieces):
    """(position, sure) from the places of successive pieces, or None. A place is a frame of the song minus the
    time of the piece in the recording. A repeated part puts a piece at several places; the true one stays."""
    held, votes = Counter(), Counter()
    for piece in pieces:
        held.update({f + d for f in piece for d in range(-NEAR, NEAR + 1)})
        votes.update(piece)
    if not held:
        return None
    best = max(held, key=lambda f: (held[f], votes[f]))
    rival = max((n for f, n in held.items() if abs(f - best) > 2 * NEAR), default=0)
    return best, held[best] - rival >= LEAD


def add_piece(pieces, piece):
    """The last PIECES pieces. A position that the GONE newest all miss is over (a jump): the older ones go."""
    old, pieces = agreed(pieces), (*pieces, piece)[-PIECES:]
    if old and all(abs(f - old[0]) > NEAR for p in pieces[-GONE:] for f in p):
        return pieces[-GONE:]
    return pieces


def richness(cue):
    """Sorts the entry to keep of two first: indexed, with lyrics, with tags, with stems, the longer one."""
    return (not cue.get("files"), not cue.get("lyrics"), not (cue.get("artist") and cue.get("title")),
            cue.get("vocals") is None, -cue["seconds"])


def duplicates(library, prints):
    """({song to drop: (song it repeats, seconds to add to get from the dropped to the kept position)},
    {indexed song: indexed songs that share its audio}).
    Two entries of one recording (another encoding, a longer end, a song learned live before it was indexed) become
    one: three 20 s windows of a song are found in the other one at one position. Two edits of a song stay two
    entries, but do not count against each other in locate."""
    index, drop, twins = build_index(prints), {}, {}
    for me in sorted(library, key=lambda k: (richness(library[k]["cue"]), k)):
        mine = library[me]["cue"]
        if me in drop or not mine.get("files"):
            continue
        h, t = prints[me]
        others, length = {}, 20 * SR // FP_HOP              # {song: [shift in each window that has it]}
        for part in (0.2, 0.5, 0.75):
            start = int(part * max(0, int(t.max(initial=0)) - length))
            window = (t >= start) & (t < start + length)
            songs, number, frame, votes = matches(index, h[window], t[window] - start)
            own = votes[(number == songs.index(me)) & (np.abs(frame - start) <= 4)].max(initial=0)
            strong, seen = np.flatnonzero(votes >= max(15, 0.4 * own)), {}
            for i in strong[np.argsort(-votes[strong])]:
                other, shift = songs[number[i]], (int(frame[i]) - start) * FP_HOP / SR
                if other != me:
                    seen.setdefault(other, shift)
            for other, shift in seen.items():
                others.setdefault(other, []).append(shift)
        for other, shifts in others.items():
            cue, shift = library[other]["cue"], float(np.median(shifts))
            if len(shifts) >= 2 and cue.get("files"):
                twins.setdefault(me, set()).add(other)
                twins.setdefault(other, set()).add(me)
            one = len(shifts) == 3 and np.ptp(shifts) < 0.2 and (not cue.get("files") or abs(shift) < 0.2)
            if not one or other in drop or me in drop:
                continue
            longer = cue.get("files") and cue["seconds"] > mine["seconds"]
            keep, gone, add = (other, me, shift) if longer else (me, other, -shift)
            if gone not in {k for k, _ in drop.values()}:
                drop[gone] = (keep, add)
    return drop, twins


# ---- listener: audio -> observations ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Heard:
    t: float                    # seconds of audio heard
    beat: float
    bpm: float
    part: str
    event: str = None           # "drop", "build", "breakdown", "silence", "song"
    cued: bool = False          # the event comes from a cue file
    next_drop: float = None     # beats to the next drop of the cue
    section: tuple = None       # changes with the section of a known song
    scores: dict = None         # emotion scores of the lyrics of the known song


class Listener:
    """Audio at SR in, one Heard per feature row out. Records the song that plays; a finished, unknown
    recording lands in `finished` as (audio, mark times, partial) for the caller to save."""

    def __init__(self, library):
        self.library = library                  # {id: {"cue":, "print": or "store":}}
        self.index = index_of(library)
        self.features, self.clock, self.parts = Features(), Clock(), Parts()
        self.tracker, self.rows = Tracker(self.clock), 0
        self.votes, self.bar, self.finished = np.zeros(4), [], []
        self.song, self.offset, self.seen, self.fails, self.part = None, 0.0, None, 0, "silence"
        self.pieces, self.sure = (), False      # position evidence in the locked song
        self.speed, self.pitch, self.tried = 1.0, 1.0, 0    # playback speed; the resampling that matches
        self.fixes = deque(maxlen=15)           # (stream second, song second) of the last matches of the song
        self.last_bar, self.followed = None, None       # followed = (song, cue beat) of the row before
        self.scored = (None, None)              # (song, its emotion scores)
        self._reset(np.zeros(0))

    def _reset(self, audio):
        self.audio, self.length, self.marks = [audio], len(audio), []

    @property
    def position(self):
        """Seconds into the locked song now."""
        return self.length / SR * self.speed + self.offset

    @property
    def placed(self):
        """The known song if its position is sure, else None: only then do its cue and stored words count."""
        return self.song if self.sure else None

    def tail(self, seconds):
        """The last seconds of the recording."""
        chunks, have = [], 0
        for chunk in reversed(self.audio):
            if have >= seconds * SR:
                break
            chunks.append(chunk)
            have += len(chunk)
        return np.concatenate(chunks[::-1])[-int(seconds * SR):] if chunks else np.zeros(0)

    def end_song(self, keep=None, partial=False):
        """Close the recording; keep = samples of it that belong to the finished song. partial = the song
        was still playing."""
        audio = np.concatenate(self.audio)
        keep = len(audio) if keep is None else max(0, min(keep, len(audio)))
        if not self.song and keep >= 45 * SR:
            self.finished.append((audio[:keep], [m for m in self.marks if m * SR < keep], partial))
        self._reset(audio[keep:])
        self.song, self.seen, self.fails = None, None, 0
        self.pieces, self.sure = (), False
        self.speed, self.pitch = 1.0, 1.0
        self.fixes.clear()

    def adopt(self, key, entry, replaced=None):
        """A learned song joins the library, also while the entry that it replaces plays."""
        self.library.pop(replaced, None)
        self.library[key] = entry
        self.index = index_of(self.library)
        if self.song and self.song not in self.library:
            self.song, self.seen, self.sure = None, None, False

    def _cue_now(self):
        cue = self.library[self.placed]["cue"]
        return cue, cue_beat(cue, self.position)

    def mark(self):
        """A drop by ear, at the current beat. Returns the song id whose cue changed."""
        if self.placed:
            cue, beat = self._cue_now()
            cue["marks"] = sorted(set(cue["marks"]) | {round(beat / 4) * 4})
        else:
            self.marks.append(self.length / SR)
        return self.placed

    def beat_one(self):
        """The nearest beat is beat one. Returns the song id whose cue changed."""
        if self.placed:
            cue, beat = self._cue_now()
            cue["first"] += wrap(round(beat), 4) * 60 / cue["bpm"]
        else:
            self.clock.error += wrap(-round(self.clock.beat + self.clock.error), 4)
            self.votes = np.array([10.0, 0, 0, 0])
        return self.placed

    def octave(self, factor):
        self.tracker.octave *= factor
        self.clock.bpm *= factor

    def _lookup(self, window):
        """(match or None, the window at the speed that matched). The speed of the last match is tried first;
        while the position is not sure, also speed 1 and two other speeds, others each time. One lookup costs about
        20 ms in a library of 750 songs."""
        speeds = [self.pitch]
        if not self.sure:
            more = (1.0, *(SPEEDS[(self.tried + i) % len(SPEEDS)] for i in range(2)))
            speeds += [s for s in more if s != self.pitch]
            self.tried += 2
        for speed in speeds:
            heard = at_speed(window, speed)
            if found := locate(self.index, *fingerprint(heard), self.library):
                self.pitch = speed
                return found, heard
        return None, window

    def _recognise(self):
        if not self.index:
            return None
        window = self.tail(15)
        if len(window) < 8 * SR or np.sqrt((window[-2 * SR:] ** 2).mean()) < SILENCE:
            return None
        found, heard = self._lookup(window)
        if not found:
            if self.song:
                cue = self.library[self.song]["cue"]
                over = self.position - cue["seconds"]           # seconds past the recorded song
                if over > 0 and cue.get("partial"):
                    self.song, self.seen, self.sure = None, None, False    # keep recording: save the longer one
                    return None
                if over > 0 and self.fails >= 3:        # the song is over: the next one starts here
                    self.end_song(self.length - int(over / self.speed * SR))
                    return "song"
            self.fails += 1
            if self.fails >= UNSURE:                    # its cue and words must not run over another song
                self.sure = False
            if self.song and self.fails >= 10:          # 20 s without the known song: something else plays
                self.end_song(self.length - 20 * SR)
                return "song"
            return None
        song, at, _ = found
        new = song != self.song
        speed = self.pitch if new else self.speed
        middle = (self.length - len(window) / 2) / SR           # of the window, in the stream and in the song
        there = at + len(heard) / 2 / SR
        offset = there - middle * speed
        # a new song needs the same place twice; the position in the locked one comes from its pieces
        confirmed = self.seen and self.seen[0] == song and (not new or abs(self.seen[1] - offset) < 0.2)
        self.seen, self.fails = (song, offset), 0
        if not confirmed:
            return None
        drifted = None if new else self._drifted(middle, there)
        if drifted:
            speed, offset = drifted, there - middle * drifted
        first = round(middle * speed * SR - len(heard) / 2)
        pieces = self._pieces(song, heard, first, new or drifted)
        if not (position := agreed(pieces)):
            self.pieces, self.sure = pieces, False
            return None
        offset, sure = position[0] * FP_HOP / SR, position[1]
        if new:
            started = int(-offset / speed * SR) if offset < 0 else 0      # where this song began in the recording
            cut = started if started > 10 * SR else 0
            pitch = self.pitch
            self.end_song(cut)
            offset += cut / SR * speed
            pieces = tuple({f + round(cut * speed / FP_HOP): v for f, v in p.items()} for p in pieces)
            self.song, self.seen, self.pitch = song, (song, offset), pitch
        if new or speed != self.speed or abs(offset - self.offset) >= 0.2:
            self.offset = offset
        self.speed, self.pieces, self.sure = speed, pieces, sure
        return "song" if new else None

    def _drifted(self, middle, there):
        """The playback speed, when the successive matches move on at another one (a tempo change that keeps the
        pitch, or the rest of the pitch search step)."""
        self.fixes.append((middle, there))
        slopes = [(y - x) / (b - a) for i, (a, x) in enumerate(self.fixes) for b, y in list(self.fixes)[i + 1:]
                  if b - a >= 10]
        if len(slopes) < 5:
            return None
        speed = float(np.median(slopes))
        return speed if 0.95 <= speed <= 1.05 and abs(speed - self.speed) > 0.005 else None

    def _pieces(self, song, heard, first, afresh):
        """The position evidence with what the heard window adds: its newest piece, or `afresh` (another song or
        speed) all its pieces. A newest piece that fits nowhere counts against the position.
        first = the sample at which the window starts, counted at the speed of the song."""
        size = PIECE_S * SR
        pieces, backs = ((), range(0, len(heard) - size + 1, 2 * SR)) if afresh else (self.pieces, (0,))
        for back in reversed(backs):
            end = len(heard) - back
            found = places(self.index, song, heard[end - size:end])
            if found or not afresh:
                start = round((first + end - size) / FP_HOP)
                pieces = add_piece(pieces, {f - start: v for f, v in found.items()})
        return pieces

    def feed(self, x):
        out = []
        for row, chunk in self._rows(x):
            self.rows += 1
            t = self.rows / FPS
            event = self._recognise() if self.rows % int(2 * FPS) == 0 else None
            before = math.floor(self.clock.beat)
            self.clock.tick()
            new_beat = math.floor(self.clock.beat) > before
            live = self.parts.push(row, new_beat)
            if self.parts.part != "silence":            # silence is not part of a song
                self.audio.append(chunk.astype(np.float32))
                self.length += len(chunk)
            cue = self.library[self.placed]["cue"] if self.placed else None     # not sure: as an unknown song
            cued, next_drop, followed = False, None, None
            if live == "silence":
                self.end_song(self.length - int(1.5 * SR))
                event, cue = "silence", None
            if cue:
                beat = cue_beat(cue, self.position)
                self.clock.bpm = cue["bpm"] * self.speed * self.tracker.octave
                self.clock.aim_bar(beat * self.tracker.octave)
                self.tracker.push(row, hold=True)
                part = "silence" if self.parts.part == "silence" else cue_part(cue, beat)
                if any(0 <= beat + 0.05 - d < 0.5 for d in cue["marks"]):
                    part = "drop"
                at, followed = beat + 0.05, (self.song, beat + 0.05)
                # the music ran into the section or mark: a lock or a jump into it is not a drop
                crossed = (self.followed is not None and self.followed[0] == self.song
                           and 0 <= at - self.followed[1] < 1
                           and any(self.followed[1] < d <= at for d in [b for b, _ in cue["sections"]] + cue["marks"]))
                if part != self.part and part in ("drop", "build", "breakdown") and (crossed or part != "drop"):
                    event, cued = part, crossed
                ahead = [d - beat for d in cue_drops(cue) if d > beat + 0.05]
                next_drop = ahead[0] * self.tracker.octave if ahead else None
            else:
                part = self.parts.part
                self.tracker.push(row, hold=part == "breakdown")
                if live in ("drop", "build", "breakdown"):
                    event = live
                if new_beat:
                    self._downbeat(row)
                self.bar.append(row[BANDS])
            if self.length > 12 * 60 * SR:
                self.end_song()
            self.part, self.followed = part, followed
            section, scores = None, None
            if self.song:
                if self.scored[0] != self.song:
                    self.scored = (self.song, lyric_scores(self.library[self.song]["cue"]))
                section = emotion.section_of(self.song, cue, at)[0] if cue else (self.song, 0)
                scores = self.scored[1]
            out.append(Heard(t, self.clock.beat, self.clock.bpm, part, event, cued, next_drop, section, scores))
        return out

    def _rows(self, x):
        """Feature rows with the samples each one covers."""
        data = np.concatenate([self.features.buf[WIN - HOP:], x])
        rows = self.features.feed(x)
        for i, row in enumerate(rows):
            yield row, data[i * HOP:(i + 1) * HOP]

    def _downbeat(self, row):
        """The beat of the bar on which the sound changes most becomes beat one."""
        if len(self.bar) < 3:
            return
        mean = np.mean(self.bar, axis=0)
        if self.last_bar is not None:
            k = (math.floor(self.clock.beat) - 1) % 4
            self.votes[k] = 0.97 * self.votes[k] + np.abs(mean - self.last_bar).sum()
            best = int(np.argmax(self.votes))
            if best and self.votes[best] > 1.3 * self.votes[0] and self.votes.sum() > 8:
                shift = wrap(-best, 4)
                self.clock.error += shift
                self.votes = np.roll(self.votes, -best)
        self.last_bar, self.bar = mean, []


def lyric_scores(cue):
    """Emotion scores of the proven lyrics, {} without them, None if not prepared. Never stops the director."""
    try:
        scores = emotion.read(cue)
    except Exception as e:
        print("no emotion:", type(e).__name__, e, flush=True)
        return None
    if scores is None:
        print("no emotion scores for this song: run emotion.py --prepare before the show", flush=True)
    return scores


# ---- show: observations -> decisions ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Show:
    chapter: int = 0
    chapter_s: float = 0.0
    on_b: bool = False
    decks: tuple = (0, 0)
    variants: tuple = (0, 0)
    change: tuple = None            # (start beat, beats, mode)
    since: float = 0.0              # beat of the last change
    pending: tuple = None           # (event, valid until beat) waiting for a downbeat
    recent: tuple = ()
    hold: bool = False
    black: bool = False
    safe: bool = False
    manual: bool = False
    armed: bool = False
    palette: tuple = (0.0,) * 6
    palette_i: int = 0
    drop_beat: float = -1e9
    build_beat: float = 0.0
    tension: float = 0.0
    black_level: float = 0.0
    started: bool = False
    family_since: float = 0.0       # beat from which the look family of the show runs
    dark: float = 0.0               # 0..1, how far the picture is down before a known drop
    energy: float = None            # brightness budget of the chapter, eased; None: not yet set
    second: tuple = None            # main2, accent2, bg, Spread, Shade, Pastel; None: the two colour picture
    feeling: emotion.State = emotion.State()
    choice: str = None              # emotion by hand, "none" by hand; None: automatic
    page: bool = False              # the emotion page of the buttons is open
    ground: str = "night"           # of the emotion palette, one that the newest look allows


def rgb(code):
    return tuple(int(code[i:i + 2], 16) / 255 for i in (0, 2, 4))


def turned(colour, hue):
    h, s, v = colorsys.rgb_to_hsv(*colour)
    return colorsys.hsv_to_rgb((h + hue) % 1, s, v)


def palette_of(chapter, i, palettes=None, pair=0.0, hue=0.0):
    """Main and accent RGB of the i-th pair of a chapter. The knobs, 0..1: `pair` goes pairs further, `hue` turns."""
    pairs = (palettes or PALETTES)[chapter.name]
    main, accent = pairs[(i + min(len(pairs) - 1, int(pair * len(pairs)))) % len(pairs)]
    return turned(rgb(main), hue) + turned(rgb(accent), hue)


def load_feelings(path=EMOTIONS_FILE):
    """The settings of the key "show" of emotions.json and, for each emotion, its soft change, its word modes and
    per ground the colours and amounts of S_Grade."""
    data = json.loads(path.read_text())
    settings, found = data["show"], {}
    for e in data["emotions"]:
        beats, mode = e["transition"]["beats"], e["transition"]["mode"]
        if mode not in MODE:
            raise ValueError(f"{e['id']}: no transition {mode}")
        grounds = {name: (tuple(v for key in GRADE_COLOURS for v in rgb(e["palettes"][name][key].lstrip("#"))),
                          tuple(float(e["palettes"][name]["grade"][key]) for key in ("Spread", "Shade", "Pastel")))
                   for name in ("night", "colour", "paper")}
        found[e["id"]] = {"grounds": grounds, "transition": (beats, mode), "words": e["words"]["modes"]}
    if set(found) != set(emotion.EMOTIONS):
        raise ValueError("the emotions changed: start the director again")
    massive, (low, high) = settings["massive"], settings["transition_beats"]
    return {"emotions": found, "massive": (massive["parts"] if massive["allowed"] else (), set(massive["looks_of"])),
            "grounds": settings["grounds"], "own_transition": settings["own_transition"],
            "beats": (max(2, low), high), "apart": [set(pair) for pair in settings["apart"]]}


FEELINGS = load_feelings()


def wanted_colours(show, palettes, knobs, feelings):
    """(main and accent, the rest of the grade) that the chapter, or else the emotion on its ground, asks for."""
    if show.feeling.emotion == "none":
        first = palette_of(CHAPTERS[show.chapter], show.palette_i, palettes, knobs["pair"], knobs["hue"])
        return first, first + (0.0,) * 6
    colours, amounts = feelings["emotions"][show.feeling.emotion]["grounds"][show.ground]
    colours = tuple(v for i in range(0, len(colours), 3) for v in turned(colours[i:i + 3], knobs["hue"]))
    return colours[:6], colours[6:] + amounts


def field_looks(show, looks, part, feelings):
    """The full screen looks of the emotion. Without one: those of a massive moment, if the operator allows it."""
    parts, massive = feelings["massive"]
    name = show.feeling.emotion
    wanted = {name} if name != "none" else massive if part in parts else set()
    return [n for n, l in looks.items() if l["family"] == "field" and wanted & set(l.get("emotions", ()))]


def candidates(looks, chapter, part):
    """Look numbers that fit the chapter and the song part."""
    fit = [n for n, l in looks.items() if l["family"] in chapter.families]
    named = [n for n in fit if chapter.name in looks[n].get("chapters", ())]
    fit = named or fit or list(looks)
    calm = [n for n in fit if looks[n]["family"] in CALM]
    return calm if part in ("breakdown", "silence") and calm else fit


def safe_look(looks):
    """A calm, cheap look; one of our own shaders, so that it is the same on every machine."""
    borrowed = lambda n: str(looks[n].get("generator", "")).startswith(build.ROOT_KEY)
    return min(looks, key=lambda n: (looks[n]["family"] != "void", borrowed(n), looks[n].get("cost", 0), n))


def pick(show, looks, part, seed, event=None, beat=0.0, feelings=FEELINGS):
    visible = show.decks[show.on_b]
    chapter = CHAPTERS[show.chapter]
    fields = field_looks(show, looks, part, feelings)
    never = set().union(*(pair for pair in feelings["apart"] if looks[visible].get("id") in pair))
    pool = [n for n in fields or candidates(looks, chapter, part) if n != visible and looks[n].get("id") not in never]
    pool = pool or ([visible] if fields else [n for n in looks if n != visible] or [visible])
    if event in KEEPS_FAMILY:                   # mask, modifier and variant change inside the family, then it leaves
        stays = beat - show.family_since < chapter.hold
        pool = [n for n in pool if (looks[n]["family"] == looks[visible]["family"]) == stays] or pool
    rng = random.Random(repr(seed))
    return rng.choice([n for n in pool if n not in show.recent] or pool), rng.randrange(4)


def change_of(event, show, feelings):
    """(beats, mode) of a change. An emotion has its own soft change for the events that the settings name."""
    own = feelings["emotions"].get(show.feeling.emotion)
    if own and event in feelings["own_transition"] and own["transition"][1] != "cut":      # only a drop cuts
        beats, mode = own["transition"]
        low, high = feelings["beats"]
        return max(low, min(high, beats)), mode
    return CHANGES[event]


def start_change(show, event, looks, heard, beat, colour, feelings):
    """Load the hidden deck and start the transition that this event calls for."""
    beats, mode = change_of(event, show, feelings)
    if event == "build" and heard.next_drop is not None:
        beats = max(2, min(beats, math.floor(heard.next_drop)))
    look, variant = ((safe_look(looks), 0) if event == "safe"
                     else pick(show, looks, heard.part, (show.chapter, int(beat * 16), event), event, beat, feelings))
    visible = show.decks[show.on_b]
    if look == visible:
        return replace(show, pending=None)
    hidden = not show.on_b
    allowed = looks[look].get("grounds", ("night",))
    ground = next((g for g in feelings["grounds"].get(heard.part, ()) if g in allowed), allowed[0])
    put = lambda pair, v: tuple(v if i == hidden else old for i, old in enumerate(pair))
    show = replace(show, decks=put(show.decks, look), variants=put(show.variants, variant), since=beat,
                   recent=(show.recent + (look,))[-8:], change=(beat, beats, mode), pending=None,
                   palette_i=show.palette_i + (event in ("cut", "drop", "song")), ground=ground,
                   family_since=beat if looks[look]["family"] != looks[visible]["family"] else show.family_since)
    if beats:
        return show
    first, rest = colour(show)
    return replace(show, change=None, on_b=not show.on_b, palette=first, second=rest)


def press(show, name, beat):
    """One button. Returns (show, event it asks for)."""
    if show.page and name in PADS:                  # the chosen one again: back to automatic
        chosen = emotion.EMOTIONS[PADS.index(name)]
        return replace(show, choice=None if chosen == show.choice else chosen), None
    if name == "feel":
        return replace(show, page=not show.page), None
    if name in ("auto", "neutral"):
        return replace(show, choice=None if name == "auto" else "none"), None
    if name in ("hold", "black", "manual", "arm"):
        key = {"arm": "armed"}.get(name, name)
        return replace(show, **{key: not getattr(show, key)}), None
    if name == "safe":
        return replace(show, safe=not show.safe), None if show.safe else "safe"
    if name in ("back", "forward"):
        chapter = max(0, min(len(CHAPTERS) - 1, show.chapter + (1 if name == "forward" else -1)))
        return replace(show, chapter=chapter, chapter_s=0.0), "chapter" if chapter != show.chapter else None
    return show, "next" if name == "next" else None


def step(show, heard, presses, looks, dt=1 / FPS, palettes=None, knobs=DEFAULTS, feelings=FEELINGS):
    """The whole change grammar. Pure: the same inputs give the same show."""
    beat, event, asked = heard.beat, heard.event, None
    colour = lambda s: wanted_colours(s, palettes, knobs, feelings)
    if not show.started:
        show = replace(show, decks=(min(looks),) * 2)
        first, variant = pick(show, looks, heard.part, 0, feelings=feelings)
        other = pick(replace(show, decks=(first, first)), looks, heard.part, 1, feelings=feelings)[0]
        show = replace(show, started=True, decks=(first, other), variants=(variant, variant), since=beat,
                       family_since=beat)
        show = replace(show, palette=colour(show)[0])
    choice, felt = show.choice, show.feeling.emotion
    for name in presses:
        show, want = press(show, name, beat)
        asked = want or asked
        if name == "mark":
            event = "drop"
    by_hand = show.choice != choice
    if by_hand or show.choice is not None or not (show.hold or show.safe or show.manual):
        show = replace(show, feeling=emotion.decide(show.feeling, heard.section, heard.part, heard.scores,
                                                    show.choice))
    if heard.part != "silence":
        show = replace(show, chapter_s=show.chapter_s + dt)
    low, high = (m * 60 for m in CHAPTERS[show.chapter].minutes)
    if (show.chapter < len(CHAPTERS) - 1 and not (show.hold or show.safe or show.manual or show.armed)
            and (show.chapter_s > high or (show.chapter_s > low and event in ("song", "breakdown")))):
        show, asked = replace(show, chapter=show.chapter + 1, chapter_s=0.0), asked or "chapter"

    if event == "drop" and not show.safe:
        show = replace(show, drop_beat=beat)
    elif show.safe:
        show = replace(show, drop_beat=show.drop_beat - dt * SAFE_FADE)
    if event == "build":
        show = replace(show, build_beat=beat)
    # a deck is loaded only once it has been off screen for a whole step
    busy = show.change is not None
    if busy and beat >= show.change[0] + show.change[1]:
        show = replace(show, change=None, on_b=not show.on_b, since=beat)

    # what wants to start now
    frozen = show.hold or show.safe
    if event == "drop" and not frozen:
        if show.armed or (heard.cued and not show.manual):
            show = replace(show, pending=("cut", beat + 4))
        elif not show.manual:
            asked = asked or "drop"
    elif event and not asked and not (show.manual or frozen or show.armed):
        asked = {"silence": "song"}.get(event, event)
    # another emotion asks for another look; a change that runs must not lose it, a drop goes first
    if (show.feeling.emotion != felt and event != "drop" and not (frozen or show.armed)
            and (by_hand or not show.manual) and not (show.pending and show.pending[0] == "cut")
            and (not asked or (busy and asked not in ("safe", "next", "chapter")))):
        asked = "feel"
    if (not asked and not (frozen or show.manual or show.armed) and heard.part == "groove"
            and beat - show.since >= GROOVE_BEATS and beat % 4 < 0.5):
        asked = "groove"

    # operator requests and cuts wait for the running change; the rest is dropped
    if asked in ("safe", "next", "chapter", "feel") and busy:
        show = replace(show, pending=(asked, beat + 32))
    if show.pending and (beat > show.pending[1] or (show.pending[0] == "safe" and not show.safe)):
        show = replace(show, pending=None)
    if not busy:
        waiting = show.pending[0] if show.pending else None
        if waiting == "cut":
            if beat % 4 < 1 and not frozen:
                show = replace(start_change(show, "cut", looks, heard, beat, colour, feelings), armed=False)
        elif kind := waiting or asked:
            fits = (kind in ("build", "drop", "safe", "next") or heard.next_drop is None
                    or heard.next_drop >= change_of(kind, show, feelings)[0])
            allowed = kind == "safe" or not frozen or (kind == "next" and not show.safe)
            if fits and allowed:
                show = start_change(show, kind, looks, heard, beat, colour, feelings)

    target = min(1.0, 0.2 + (beat - show.build_beat) / 16) if heard.part == "build" else 0.0
    speed = 8.0 if heard.part == "drop" else 1.0
    goal, rest = colour(show)
    fade = lambda old, new: tuple(a + (b - a) * min(1, dt / 2) for a, b in zip(old, new))
    near = heard.next_drop is not None and not (show.hold or show.safe or show.manual)
    down = max(0.0, min(1.0, DARK_BEATS + 1 - heard.next_drop)) if near else 0.0     # one beat to go down
    dark = 0.0 if event == "drop" else max(down, show.dark - dt * 2)                 # only a drop brings light at once
    energy = CHAPTERS[show.chapter].energy
    return replace(show, dark=dark,
                   energy=energy if show.energy is None else show.energy + (energy - show.energy) * min(1, dt / 2),
                   tension=show.tension + (target - show.tension) * min(1, dt * speed),
                   palette=fade(show.palette, goal),
                   second=fade(show.second or show.palette + (0.0,) * 6, rest),
                   black_level=show.black_level + max(-dt * 3, min(dt * 3, show.black - show.black_level)))


def xfade(show, beat):
    """Linear progress: S_Transition does the easing."""
    start = 1.0 if show.on_b else 0.0
    if not show.change:
        return start
    p = max(0.0, min(1.0, (beat - show.change[0]) / show.change[1]))
    return start + (1 - 2 * start) * p


def outputs(show, heard, faders):
    """OSC values for Magic."""
    drop = math.exp(-max(0, heard.beat - show.drop_beat) / 4)
    energy = show.energy
    colours = dict(zip(GRADE, show.palette + (show.second or show.palette + (0.0,) * 6)))
    return {"beat": heard.beat, "bpm": heard.bpm, "deckA": show.decks[0], "deckB": show.decks[1],
            "xfade": xfade(show, heard.beat), "mode": MODE[show.change[2]] if show.change else 0,
            "tension": max(show.tension, faders["build"]), "drop": drop,
            "paramA": faders["paramA"], "paramB": faders["paramB"],
            "variantA": show.variants[0], "variantB": show.variants[1], **colours,
            "dim": faders["dim"] * (energy + (1 - energy) * drop) * (1 - show.dark * (1 - DARK_DIM)),
            "black": show.black_level, "words": faders["words"]}


def leds(show, beat):
    """{note: on}."""
    on = {"hold": show.hold, "black": show.black, "safe": show.safe, "manual": show.manual, "arm": show.armed,
          "next": show.change is not None, "beat_one": beat % 4 < 0.5, "back": show.chapter > 0,
          "forward": show.chapter < len(CHAPTERS) - 1, "feel": show.page, "auto": show.choice is None,
          "neutral": show.choice == "none"}
    solo = ([name == show.feeling.emotion for name in emotion.EMOTIONS] if show.page
            else [i == show.chapter for i in range(len(SOLO))])
    return {**{k: on.get(k, False) for k in BUTTONS}, **dict(zip(PADS, solo))}


def osc(address, value):
    pad = lambda b: b + b"\0" * (4 - len(b) % 4)
    return pad(address.encode()) + pad(b",f") + struct.pack(">f", value)


# ---- actions: files --------------------------------------------------------------------------------------------


def load_looks(path=LOOKS):
    """{look number: entry}. The number is the position in looks.json, as in build.py."""
    if path.exists():
        data = json.loads(path.read_text())
        entries = data["looks"] if isinstance(data, dict) else data
        if entries:
            return dict(enumerate(entries))
    families = sorted({f for c in CHAPTERS for f in c.families})
    return {i: {"family": f} for i, f in enumerate(families)}


def here(looks):
    """Without the looks that the build replaces on this machine: their shader is not on it."""
    return {n: look for n, look in looks.items() if "generator" not in look or not build.absent(look)}


def load_store(folder):
    """The stored index of `index`, memory mapped, or None."""
    try:
        songs = json.loads((folder / "songs.json").read_text())
        return Segment(songs, *(np.load(folder / f"{n}.npy", mmap_mode="r") for n in ("hashes", "posts")))
    except FileNotFoundError:
        return None


def load_print(path):
    with np.load(path) as z:
        return z["h"], z["t"]


def load_library(folder=DATA):
    store, library = load_store(folder / "index"), {}
    stored = set(store.songs) if store else ()
    for f in folder.glob("*.npz"):
        cue = f.with_suffix(".json")
        if cue.exists():
            entry = {"cue": json.loads(cue.read_text())}
            entry.update({"store": store} if f.stem in stored else {"print": load_print(f)})
            library[f.stem] = entry
    return library


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.with_suffix(".tmp").write_text(json.dumps(data))
    path.with_suffix(".tmp").replace(path)


def save_song(folder, key, cue, h, t):
    folder.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(folder / f"{key}.npz", h=h, t=t)
    write_json(folder / f"{key}.json", cue)


def forget_song(folder, key):
    for path in (folder / f"{key}.npz", folder / f"{key}.json", vocals.song_file(folder, key)):
        path.unlink(missing_ok=True)


def song_id(hashes):
    return hashlib.sha1(hashes.tobytes()).hexdigest()[:12]


def learn_song(audio, marks=(), name=None, folder=DATA, partial=False):
    """Cue file and fingerprint of a recording. Returns (id, entry)."""
    cue = make_cue(audio)
    cue["marks"] = sorted({round(cue_beat(cue, m) / 4) * 4 for m in marks})
    cue["name"], cue["partial"] = name, partial
    h, t = fingerprint(audio)
    key = song_id(h)
    save_song(folder, key, cue, h, t)
    return key, {"cue": cue, "print": (h, t)}


def remember(library, audio, marks=(), partial=False, name=None, folder=DATA):
    """Learn a recording unless the library already has at least as much of the song. A shorter entry is
    replaced and its marks move over; an indexed song stays. Returns (id, entry, replaced id) or None."""
    start = max(0.0, len(audio) / SR - 30)
    index, tail = index_of(library), audio[int(start * SR):]
    found = locate(index, *fingerprint(tail), library)
    if not found and any(locate(index, *fingerprint(at_speed(tail, s)), library) for s in SPEEDS):
        return None                                             # a known song at another speed
    old = library[found[0]]["cue"] if found else None
    if old:
        if old.get("files") or old["seconds"] >= 0.9 * len(audio) / SR:
            return None
        marks = [*marks, *(old["first"] + b * 60 / old["bpm"] - found[1] + start for b in old["marks"])]
        name = name or old["name"]
    key, entry = learn_song(audio, marks, name, folder, partial)
    if found and found[0] != key:
        forget_song(folder, found[0])
    return key, entry, found[0] if found else None


def decode(path, seconds=None):
    cmd = ["ffmpeg", "-v", "error", "-nostdin", "-i", str(path), "-map", "0:a:0", "-ac", "1", "-ar", str(SR)]
    cmd += ["-t", str(seconds)] if seconds else []
    raw = subprocess.run(cmd + ["-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).astype(float)


def probe(path, entries):
    cmd = ["ffprobe", "-v", "error", "-show_entries", entries, "-of", "json", str(path)]
    return json.loads(subprocess.run(cmd, capture_output=True, check=True).stdout)


def decode_stems(path):
    """{title: audio} of the VirtualDJ stems file, aligned with the song; streams are found by their title."""
    titles = [s.get("tags", {}).get("title") for s in probe(path, "stream_tags=title")["streams"]]
    mono = f"aformat=channel_layouts=mono:sample_rates={SR}"
    graph = "".join(f"[0:a:{titles.index(n)}]{mono}[{n}];" for n in STEMS) + "".join(f"[{n}]" for n in STEMS)
    cmd = ["ffmpeg", "-v", "error", "-nostdin", "-i", str(path), "-filter_complex",
           f"{graph}amerge=inputs={len(STEMS)}[out]", "-map", "[out]", "-f", "f32le", "-"]
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    return dict(zip(STEMS, np.frombuffer(raw, np.float32).reshape(-1, len(STEMS)).T))


# ---- actions: index a music folder -----------------------------------------------------------------------------


def audio_files(folder):
    return sorted(p for p in Path(folder).resolve().rglob("*")
                  if p.suffix.lower() in AUDIO and not p.name.startswith(".") and p.is_file())


def find_stems(path):
    """The stems file of a song, also when a sync tool gave the stems a conflict copy name."""
    exact = path.with_name(path.name + ".vdjstems")
    if exact.is_file():
        return exact
    same = (p for p in path.parent.iterdir() if p.name.startswith(path.name) and ".vdjstems" in p.name
            and not p.name.endswith(".tmp"))
    return next(iter(sorted(same)), None)


def stamp(path, stems):
    """Changes when the song or its stems change."""
    return [v for p in (path, stems) for v in ((p.stat().st_size, p.stat().st_mtime_ns) if p else (0, 0))]


def analyze_file(path):
    """Worker: (path, cue, fingerprint), or (path, None, reason)."""
    try:
        stems = find_stems(path)
        before = stamp(path, stems)
        audio = decode(path)
        if len(audio) < 30 * SR:
            return path, None, "shorter than 30 s"
        try:
            parts = decode_stems(stems) if stems else None
        except (ValueError, subprocess.CalledProcessError) as e:     # a broken stems file must not lose the song
            print(f"stems ignored for {path.name}: {type(e).__name__}", flush=True)
            parts = None
        if parts and abs(len(parts["kick"]) - len(audio)) > SR:      # stems of another edit
            parts = None
        info = probe(path, "format=duration:format_tags")["format"]
        tags = {k.lower(): v.replace("\ufeff", "").strip() for k, v in info.get("tags", {}).items()}
        cue = {**make_cue(audio, parts), "name": path.stem, "partial": False, "files": {str(path): before},
               "artist": tags.get("artist"), "title": tags.get("title")}
        return path, cue, fingerprint(audio)
    except (OSError, ValueError, subprocess.CalledProcessError) as e:
        return path, None, f"{type(e).__name__}: {getattr(e, 'stderr', None) or e}"


def add_lyrics(folder, key, cue, network):
    """Synced lyrics into the cue, once per song. False if the lookup failed."""
    if "lyrics" in cue or not (cue.get("artist") and cue.get("title")):
        return True
    try:
        lines = fetch_lyrics(cue["artist"], cue["title"], folder / "lyrics", cue["seconds"], network)
    except (OSError, ValueError) as e:
        print("lyrics lookup failed:", type(e).__name__, e, flush=True)
        return False
    if lines is not None:
        cue["lyrics"] = lines if lyrics_fit(lines, cue.get("vocals")) else []
        write_json(folder / f"{key}.json", cue)
    return True


def merge(folder, key, keeper, old, cue, shift):
    """What the entry to drop knows and the kept one does not: field by field, so that a copy without tags
    removes nothing. shift = seconds from a position in the old song to one in the kept song."""
    marks = {round(cue_beat(cue, old["first"] + b * 60 / old["bpm"] + shift) / 4) * 4 for b in old["marks"]}
    cue["marks"] = sorted(marks | set(cue["marks"]))
    cue.setdefault("files", {}).update(old.get("files", {}))
    if old.get("lyrics") and not cue.get("lyrics"):
        cue["lyrics"] = [(at + shift, text) for at, text in old["lyrics"]]
    for field in ("artist", "title"):
        cue[field] = cue.get(field) or old.get(field)
    stored, kept = vocals.song_file(folder, key), vocals.song_file(folder, keeper)
    if stored.exists() and not kept.exists():
        words = json.loads(stored.read_text())
        for line in words["lines"]:
            line["words"] = [[a + shift, b + shift, text] for a, b, text in line["words"]]
        write_json(kept, words)


def compact(folder):
    """Drop double entries and write the memory mapped index of all songs. Returns (songs, dropped)."""
    library = load_library(folder)
    prints = {k: v["print"] if "print" in v else load_print(folder / f"{k}.npz") for k, v in library.items()}
    drop, twins = duplicates(library, prints)
    for key, (keeper, shift) in drop.items():
        merge(folder, key, keeper, library[key]["cue"], library[keeper]["cue"], shift)
        write_json(folder / f"{keeper}.json", library[keeper]["cue"])
        forget_song(folder, key)
        del prints[key]
    for key in prints:
        cue = library[key]["cue"]
        found = sorted({drop.get(t, (t,))[0] for t in twins.get(key, ())} - {key})
        if found != cue.get("twins", []):
            cue["twins"] = found
            write_json(folder / f"{key}.json", cue)
    new = segment(prints)
    (folder / "index").mkdir(parents=True, exist_ok=True)
    (folder / "index" / "songs.json").unlink(missing_ok=True)      # no index while its files are replaced
    for name in ("hashes", "posts"):
        np.save(folder / "index" / f"{name}.tmp.npy", getattr(new, name))
        (folder / "index" / f"{name}.tmp.npy").replace(folder / "index" / f"{name}.npy")
    write_json(folder / "index" / "songs.json", new.songs)
    return len(new.songs), len(drop)


def words_to_prepare(library):
    """[(id, file, stems file, lyric lines)] of the indexed songs that may have a voice."""
    out = []
    for key, entry in library.items():
        cue = entry["cue"]
        path = next((Path(p) for p in cue.get("files", ()) if Path(p).is_file()), None)
        if path and cue.get("vocals") != []:                    # [] = the vocal stem is silent
            lines = [(at, vocals.written(text)) for at, text in cue.get("lyrics") or () if text]
            out.append((key, path, find_stems(path), lines))
    return out


def index_folder(root, folder=DATA, online=False, jobs=None):
    """Fingerprint, cue and words of every song under root. A song is skipped while its files do not change, so an
    interrupted run goes on where it stopped."""
    library = load_library(folder)
    known = {path: (key, seen) for key, e in library.items() for path, seen in e["cue"].get("files", {}).items()}
    files = audio_files(root)
    todo = [p for p in files if str(p) not in known or known[str(p)][1] != stamp(p, find_stems(p))]
    print(f"{len(files)} audio files, {len(todo)} to analyse", flush=True)
    cues = {k: e["cue"] for k, e in library.items()}
    started, failed, errors = time.time(), [], 0

    def lyrics_for(key, cue):
        nonlocal errors
        now = online and errors < 5                             # the service is down after 5 errors in a row
        ok = add_lyrics(folder, key, cue, now)
        errors = (0 if ok else errors + 1) if now else errors

    pool = ProcessPoolExecutor(jobs, initializer=os.nice, initargs=(5,))
    try:
        for n, done in enumerate(as_completed([pool.submit(analyze_file, p) for p in todo]), 1):
            path, cue, result = done.result()
            if cue is None:
                failed.append(path)
                print(f"skipped {path.name}: {result}", flush=True)
                continue
            key, old = song_id(result[0]), known.get(str(path), (None,))[0]
            if old in cues and old != key:                  # the file changed
                cues[old]["files"].pop(str(path), None)
                if cues[old]["files"]:
                    write_json(folder / f"{old}.json", cues[old])
                else:
                    cue["marks"] = cues.pop(old)["marks"]
                    forget_song(folder, old)
            if key in cues:                                 # the same audio: another file, or new stems
                before = cues[key]
                files = {**before.get("files", {}), **cue["files"]}
                if before.get("vocals") is not None and cue["vocals"] is None:
                    cue = before                            # a copy without stems must not replace a stem cue
                kept = {f: before[f] for f in ("artist", "title", "lyrics") if before.get(f) and not cue.get(f)}
                cue = {**cue, **kept, "files": files, "marks": before["marks"]}
                if cue.get("lyrics") and not lyrics_fit(cue["lyrics"], cue.get("vocals")):
                    cue["lyrics"] = []
            cue.setdefault("marks", [])
            cues[key] = cue
            save_song(folder, key, cue, *result)
            lyrics_for(key, cue)
            if n % 25 == 0 or n == len(todo):
                each = (time.time() - started) / n
                print(f"{n}/{len(todo)}  {each:.1f} s per song  {each * (len(todo) - n) / 60:.0f} min left", flush=True)
    finally:
        pool.shutdown(cancel_futures=True)
    for key, cue in cues.items():                           # songs of an earlier run without lyrics
        lyrics_for(key, cue)
    if todo or any("print" in e for e in library.values()):
        songs, dropped = compact(folder)
        print(f"index: {songs} songs, {dropped} double entries merged, {len(failed)} files skipped, "
              f"{time.time() - started:.0f} s", flush=True)
    if untagged := sum(not (c.get("artist") and c.get("title")) for c in cues.values()):
        print(f"{untagged} songs have no artist and title tags: no lyrics for them", flush=True)
    vocals.prepare(folder, words_to_prepare(load_library(folder)))


# ---- actions: lyrics (optional, network) -----------------------------------------------------------------------


def parse_lrc(text):
    out = []
    for line in text.splitlines():
        m = re.match(r"\[(\d+):(\d+(?:\.\d+)?)\](.*)", line)
        if m:
            out.append((int(m[1]) * 60 + float(m[2]), m[3].strip()))
    return out


def plain_title(title):
    """Without labels that do not change the words; the duration still has to agree."""
    label = r"\s*[\(\[](original mix|extended mix|extended|clean|dirty|clean extended|dirty extended|explicit)[\)\]]"
    return re.sub(label, "", title, flags=re.I)


def fetch_lyrics(artist, title, folder=DATA / "lyrics", seconds=None, network=True):
    """Synced lyrics from LRCLIB, cached; [] unless artist and title match exactly and, when the length of
    the song is given, the record is within 2 s of it. None: not cached and no network."""
    title = plain_title(title) if seconds else title
    name = f"{artist}\n{title}" + (f"\n{seconds:.0f}" if seconds else "")
    cache = folder / (hashlib.sha1(name.encode()).hexdigest()[:12] + ".json")
    if not cache.exists():
        if not network:
            return None
        query = urllib.parse.urlencode({"artist_name": artist, "track_name": title})
        request = urllib.request.Request("https://lrclib.net/api/search?" + query,
                                         headers={"User-Agent": "vj-director"})
        with urllib.request.urlopen(request, timeout=10) as reply:
            found = json.load(reply)
        same = lambda a, b: re.sub(r"\W", "", a.lower()) == re.sub(r"\W", "", b.lower())
        off = lambda e: abs((e.get("duration") or 0) - seconds) if seconds else 0
        fit = [e for e in found if e.get("syncedLyrics") and same(e["artistName"], artist)
               and same(plain_title(e["trackName"]) if seconds else e["trackName"], title) and off(e) <= 2]
        write_json(cache, min(fit, key=off)["syncedLyrics"] if fit else "")
    return parse_lrc(json.loads(cache.read_text()))


def sung(vocals, pos, before=0.0, after=0.0):
    return any(a - before <= pos <= b + after for a, b in vocals)


def lyrics_fit(lines, vocals):
    """Lyrics of another edit start lines where nobody sings. Without a vocal stem there is nothing to check."""
    starts = [at for at, text in lines if text]
    return vocals is None or not starts or np.mean([sung(vocals, at, 1.0, 1.0) for at in starts]) >= LYRICS_SUNG


def stored_lines(cue, prepared=()):
    """The known words of a song, [(second in the song, words)]: all lyric lines, and the prepared lines, which
    have better times and replace the lyric line at the same time."""
    ready = [(p.words[0].start, [w.text for w in p.words]) for p in prepared]
    lyrics = [(at, vocals.written(text)) for at, text in cue.get("lyrics") or () if text]
    return sorted(ready + [(at, line) for at, line in lyrics if all(abs(at - t) > SAME_LINE for t, _ in ready)])


def heard_in(phrase, lines, offset, least):
    """A phrase heard in a known song: of its stored lines, only words that were heard at this position count.
    Where a stored line is and does not confirm them, no other proof counts."""
    if not lines:
        return phrase
    lyric = vocals.confirmed(phrase.words, lines, offset, least)
    if not lyric and vocals.near(phrase.words, lines, offset):
        return replace(phrase, words=(), lyric=())
    return replace(phrase, lyric=lyric)


# ---- actions: words --------------------------------------------------------------------------------------------


class Words:
    """What is sung -> what the picture shows: transcriber, word policy and text stream. A song position alone
    never shows a word: the word must be heard."""

    def __init__(self, live, curator, screen):
        self.vocals, self.curator, self.screen = live, curator, screen
        self.lines, self.muted, self.gain = [], None, 1.0
        self.visible, self.failed = "", None            # the last text on screen; the last error
        self.plain = None                               # the style of words.json

    @contextmanager
    def guard(self):
        """Words can never stop the director."""
        try:
            yield
        except Exception as e:
            if repr(e) != self.failed:
                self.failed = repr(e)
                print("words failed:", type(e).__name__, e, flush=True)

    def new_song(self, cue=None, prepared=()):
        """cue and stored phrases of a known song."""
        self.curator.new_song()
        cue = cue or {}
        self.lines = stored_lines(cue, prepared)
        if cue.get("artist") and cue.get("title"):
            self.vocals.hint(cue["artist"], cue["title"])

    def feel(self, modes):
        """The word modes of the emotion for hero and line; None: those of words.json."""
        self.plain = self.plain or self.screen.style
        own = dict.fromkeys(("hero", "line"), {"loud": modes, "quiet": modes}) if modes else {}
        self.screen.style = {**self.plain, "modes": {**self.plain["modes"], **own}}

    def press(self, name):
        if name == "hide":
            self.muted = self.screen.cue and self.screen.cue.start
            self.curator.hide_that(self.visible)
            if self.screen.waiting and self.curator.banned(self.screen.waiting[3]):
                self.screen.waiting = None
        elif name == "more":
            self.curator.more_words()
        elif name == "fewer":
            self.curator.fewer_words()

    def tick(self, state, beat, bpm, offset, dt):
        """(level, mode) of the text now. offset = position in the song - stream time, None while the position in a
        known song is not sure: then no database word counts."""
        heard = self.vocals.poll()
        for phrase in heard.phrases:
            with self.guard():                  # one phrase fails alone: the text on screen stays
                if phrase.words and heard.now - phrase.words[-1].end > self.curator.rules["proof"]["max_age_seconds"]:
                    continue                    # late words belong to another moment
                phrase = (replace(phrase, lyric=()) if offset is None else
                          heard_in(phrase, self.lines, offset, self.curator.rules["proof"]["lyrics_min_run"]))
                if item := self.curator.consider(phrase, state):
                    self.screen.say(item.text, item.role, item.hold, loud=item.brightness, bpm=bpm)
                    print(f"words: {item.role}, {len(item.text)} characters, proof {item.proof}", flush=True)
        level, mode = self.screen.tick(beat)
        self.visible = self.screen.cue.text if self.screen.cue else self.visible
        hidden = self.screen.cue is not None and self.screen.cue.start == self.muted
        self.gain = max(0.0, self.gain - 4 * dt) if hidden else 1.0
        return level * self.gain, mode

    def close(self):
        self.vocals.close()
        self.screen.close()


class Names:
    """The name of what plays, from Shazam, in a background thread. Two lookups that agree on song and position
    are needed. The name only tells the word finder which lyrics to load."""

    def __init__(self):
        from shazamio import Shazam
        self.shazam, self.jobs = Shazam, queue.Queue(maxsize=1)
        self.clear()
        threading.Thread(target=self._work, daemon=True).start()

    def clear(self):
        self.seen, self.name = None, None

    def ask(self, audio, start):
        """audio starts `start` seconds into what was heard."""
        if not self.jobs.full():
            self.jobs.put((audio, start))

    def _work(self):
        for name in ("asyncio", "aiohttp_retry", "aiohttp_retry.client"):      # shazamio leaves its sessions open
            logging.getLogger(name).setLevel(logging.CRITICAL)
        loop, shazam = asyncio.new_event_loop(), self.shazam()
        while True:
            audio, start = self.jobs.get()
            try:
                wav = io.BytesIO()
                wavfile.write(wav, SR, (np.clip(audio, -1, 1) * 32767).astype(np.int16))
                found = loop.run_until_complete(asyncio.wait_for(shazam.recognize(wav.getvalue()), 20))
                if not found.get("matches"):
                    continue
                name = (found["track"]["subtitle"], found["track"]["title"])
                sync = found["matches"][0]["offset"] - start
                agreed = self.seen and self.seen[0] == name and abs(self.seen[1] - sync) < 2
                self.seen = (name, sync)
                if agreed and name != self.name:
                    self.name = name
                    print(f"name: {name[0]} - {name[1]}", flush=True)
            except Exception as e:          # optional service: the show goes on without a name
                print("lookup failed:", type(e).__name__, e, flush=True)


# ---- actions: controller and OSC -------------------------------------------------------------------------------


def midi_map(path=None):
    """({CC: fader or knob}, {key: button}) of the factory map, changed by the file that `learn` made."""
    learned = json.loads(path.read_text()) if path else {}
    cc = {learned.get(k, ["control_change", v])[1]: k for k, v in {**FADERS, **KNOBS}.items()}
    keys = {tuple(learned.get(k, ["note_on", v])): k for k, v in BUTTONS.items()}
    return cc, keys


class Controller:
    def __init__(self, learned=None):
        import mido
        self.mido, self.faders, self.lit = mido, dict(DEFAULTS), {}
        self.cc, self.keys = midi_map(learned)
        self.note = {name: key[1] for key, name in self.keys.items() if key[0] == "note_on"}
        self.inp = self.out = None
        self.connect()

    def connect(self):
        """Open the ports while the MIDI Mix is there, also after it was plugged in again."""
        self.checked = time.monotonic()
        try:
            find = lambda names: next((n for n in names() if CONTROLLER in n), None)
            name = find(self.mido.get_input_names)
            if bool(name) == (self.inp is not None):
                return
            if name:
                self.inp = self.mido.open_input(name)
                self.out = self.mido.open_output(find(self.mido.get_output_names))
                self.lit = {}                       # the lamps of a replugged controller are off
            else:
                self.inp.close()
                self.out.close()
                self.inp = self.out = None
        except Exception as e:                      # the next look tries again
            print("MIDI Mix:", type(e).__name__, e, flush=True)
            self.inp = self.out = None

    def read(self):
        if time.monotonic() - self.checked > 1:
            self.connect()
        presses = []
        for m in self.inp.iter_pending() if self.inp else ():
            if m.type == "control_change" and m.control in self.cc:
                self.faders[self.cc[m.control]] = m.value / 127
            name = (self.keys.get(("note_on", m.note)) if m.type == "note_on" and m.velocity
                    else self.keys.get(("control_change", m.control))
                    if m.type == "control_change" and m.value == 127 else None)
            if name:
                presses.append(name)
        return presses

    def light(self, state):
        for key, on in state.items():
            if self.out and key in self.note and self.lit.get(key) != on:
                self.lit[key] = on
                self.out.send(self.mido.Message("note_on", note=self.note[key], velocity=127 if on else 0))


def learn():
    import mido
    found = {}
    with mido.open_input(CONTROLLER) as port:
        for name, kind in ([(n, "move fader") for n in FADERS] + [(n, "turn knob") for n in KNOBS]
                           + [(n, "press button") for n in BUTTONS]):
            list(port.iter_pending())
            print(f"{kind} for '{name}' ...", flush=True)
            for m in port:
                control = m.type == "control_change" and (kind != "press button" or m.value == 127)
                key = (["control_change", m.control] if control else
                       ["note_on", m.note] if m.type == "note_on" and m.velocity and kind == "press button" else None)
                if key and key not in found.values():
                    found[name] = key
                    break
    write_json(DATA / "midimix.json", found)
    print("saved", DATA / "midimix.json")


# ---- commands --------------------------------------------------------------------------------------------------


def reloaded(value, seen, path=PALETTE_FILE, load=load_palettes):
    """(value, modification time): that of the file when it changed and is right, else the value given."""
    try:
        changed = path.stat().st_mtime_ns
        if changed == seen:
            return value, seen
        return load(path), changed
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        print(f"{path.name} not loaded, the old values stay:", type(e).__name__, e, flush=True)
        return value, path.stat().st_mtime_ns if path.exists() else None


def loopback(devices):
    """The name of the loopback input among the audio devices, or None."""
    inputs = [d["name"] for d in devices if d["max_input_channels"] > 0]
    return next((name for wanted in LOOPBACKS for name in inputs if name.startswith(wanted)), None)


def open_words(online, size, library, models, language):
    """The words of the show, or None where this computer cannot draw them."""
    try:
        from words import Screen
        screen = Screen(size)
    except Exception as e:          # optional: the show goes on without words
        print("no words:", type(e).__name__, e, flush=True)
        return None
    curator = vocals.Curator(log_file=DATA / "words-decisions.jsonl")
    return Words(vocals.Vocals(*models, language=language, online=online, library=library), curator, screen)


def run(seconds=None, online=False, size=(1920, 1080), library=None, small_models=False, language=vocals.LANGUAGE,
        midimap=None, dry_run=False):
    """library = the folder of the song library; None: the run reads and keeps no song."""
    import sounddevice as sd
    blocks = queue.Queue()
    models = vocals.SMALL if small_models else (vocals.ACTIVE, vocals.VERIFY)
    looks = here(load_looks())

    def find_input():
        return loopback(sd.query_devices()) or DEVICE

    def device_rate():
        return int(sd.query_devices(device, "input")["default_samplerate"])

    def listen(rate):
        stream = sd.InputStream(device=device, channels=2, samplerate=rate, blocksize=rate // 50, dtype="float32",
                                callback=lambda data, *_: blocks.put(data.mean(1).copy()))
        stream.start()
        return stream

    device = find_input()
    if dry_run:
        import mido
        midi = next((n for n in mido.get_input_names() if CONTROLLER in n), "none, the show runs by itself")
        print(f"audio input: {loopback(sd.query_devices()) or 'none found, install ' + DEVICE}\n"
              f"MIDI Mix: {midi}\nlibrary: {library or 'off'}\nnetwork: {'on' if online else 'off'}\n"
              f"words: {models[0]} checked by {models[1]}, language {language}\nlooks: {len(looks)}")
        return
    listener = Listener(load_library(library) if library else {})
    try:
        rate, stream = device_rate(), None
        stream = listen(rate)
    except Exception as e:          # no loopback device yet: silence, and the loop below opens it
        print("audio:", type(e).__name__, e, flush=True)
        rate, stream = 48000, None
    resample = Resampler(rate)
    print(f"{device} at {rate} Hz, {len(listener.library)} known songs, {len(looks)} looks", flush=True)
    words, names = open_words(online, size, library, models, language), None
    if words and online:
        try:
            names = Names()
        except ImportError:
            print("shazamio is not installed: no song names", flush=True)
    controller, show = Controller(midimap), Show()
    print("MIDI Mix", "connected" if controller.inp else "not found", flush=True)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    back = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        back.bind(OSC_IN)
    except OSError as e:
        print("no fps from Magic:", e, flush=True)
    back.setblocking(False)

    lock = threading.Lock()

    def known(audio, marks, partial):
        learned = remember(dict(listener.library), audio, marks, partial, folder=library)
        if not learned:
            return
        key, entry, replaced = learned
        with lock:
            listener.adopt(key, entry, replaced)
        print(f"saved cue {key}: {entry['cue']['bpm']} BPM, {entry['cue']['seconds']} s", flush=True)

    sent, savers, alive, back_values = {}, [], 0, {}
    started, cpu, report, ask_at, refresh = time.time(), time.process_time(), 0.0, 10.0, 0.0
    palettes, palettes_seen, song, hinted, before_t = PALETTES, None, None, None, 0.0
    feelings, feelings_seen = FEELINGS, None
    heard_at = tried = time.time()
    try:
        while not seconds or time.time() - started < seconds:
            try:
                block = blocks.get(timeout=0.1)
                heard_at = tried = time.time()
            except queue.Empty:
                if time.time() - heard_at < 1:
                    continue
                if time.time() - tried >= REOPEN_S:
                    tried = time.time()
                    print("no audio from", device, "- opening it again", flush=True)
                    try:
                        if stream:
                            stream.close()
                            stream = None
                        sd._terminate()             # PortAudio lists the devices only when it starts
                        sd._initialize()
                        device = find_input()
                        if (new := device_rate()) != rate:
                            rate, resample = new, Resampler(new)
                        stream = listen(rate)
                    except Exception as e:          # the device is not back yet
                        print("audio:", type(e).__name__, e, flush=True)
                block = np.zeros(rate // 10, np.float32)     # silence keeps the controls and Magic going
            presses = controller.read()
            if words:
                with words.guard():
                    words.vocals.feed(block, rate)
                    for name in presses:
                        words.press(name)
            with lock:
                for name in presses:
                    if name in ("half", "double"):
                        listener.octave(0.5 if name == "half" else 2.0)
                    edit = {"beat_one": listener.beat_one, "mark": listener.mark}.get(name)
                    if edit and (key := edit()):        # a known song: only with a library
                        write_json(library / f"{key}.json", listener.library[key]["cue"])
                heard = listener.feed(resample.feed(block.astype(float)))
            if not heard:
                continue
            for h in heard:
                before = show
                show = step(show, h, presses, looks, palettes=palettes, knobs=controller.faders, feelings=feelings)
                presses = []
                felt = show.feeling.emotion
                if (h.event or show.decks != before.decks or show.chapter != before.chapter
                        or felt != before.feeling.emotion):
                    print(f"{h.t:7.1f}s {h.bpm:6.1f} BPM  {h.part:9s} {h.event or '':9s} chapter "
                          f"{CHAPTERS[show.chapter].name}  decks {show.decks} {'B' if show.on_b else 'A'}"
                          f"{' ' + show.change[2] if show.change else ''}"
                          f"{f'  emotion {felt} on {show.ground}' if felt != 'none' else ''}", flush=True)
                if h.event in ("song", "silence"):
                    song = False                    # also an unknown song is a new one
                    if names:
                        names.clear()
                        hinted, ask_at = None, h.t + 10
            now = heard[-1]
            while listener.finished:
                recording = listener.finished.pop(0)
                if library:
                    savers.append(threading.Thread(target=known, args=recording))
                    savers[-1].start()
            cue = listener.library[listener.song]["cue"] if listener.song else None
            tagged = bool(cue and cue.get("artist") and cue.get("title"))
            ahead = replace(now, beat=now.beat + 0.03 * now.bpm / 60)
            values = outputs(show, ahead, controller.faders)
            if words:
                fader, values["words"] = values["words"], 0.0       # nothing shows unless all of this works
                with words.guard():
                    if listener.song != song:
                        song = listener.song
                        words.new_song(cue, vocals.prepared(library, song) if library and song else ())
                    if names and not tagged and now.t >= ask_at and listener.length >= 10 * SR and now.part != "silence":
                        names.ask(listener.tail(10), now.t - 10)
                        ask_at = now.t + (10 if not names.name else 30)
                    if names and names.name != hinted:
                        hinted = names.name
                        if hinted:
                            words.vocals.hint(*hinted)
                    if names and names.name and listener.placed and not tagged:     # the library learns the name
                        cue["artist"], cue["title"] = names.name
                        write_json(library / f"{listener.song}.json", cue)
                    state = vocals.ShowState(CHAPTERS[show.chapter].name, values["tension"], values["drop"])
                    words.feel(feelings["emotions"].get(show.feeling.emotion, {}).get("words"))
                    unsure = listener.song and not listener.placed
                    offset = None if unsure else listener.position - now.t
                    level, mode = words.tick(state, ahead.beat, now.bpm, offset, now.t - before_t)
                    values.update(words=fader * level, wordMode=mode)
            before_t = now.t
            if now.t >= refresh:                    # everything once a second, so a restarted Magic catches up
                sent, refresh, alive = {}, now.t + 1, alive + 1
                palettes, palettes_seen = reloaded(palettes, palettes_seen)
                feelings, feelings_seen = reloaded(feelings, feelings_seen, EMOTIONS_FILE, load_feelings)
            for key, value in {**values, "alive": alive}.items():
                if sent.get(key) != value:
                    sent[key] = value
                    sock.sendto(osc("/vj/" + key, value), OSC_OUT)
            controller.light(leds(show, now.beat))
            try:
                while True:
                    packet = back.recv(256)                 # /vj/fps and /vj/level from Magic
                    back_values[packet.split(b"\0")[0].decode()] = struct.unpack(">f", packet[-4:])[0]
            except BlockingIOError:
                pass
            if now.t >= report:
                report = now.t + 5
                wall = time.time() - started
                level = 20 * math.log10(np.sqrt(np.mean(listener.tail(1) ** 2)) + 1e-9) if listener.length else -180.0
                deaf = "  MAGIC HEARS NOTHING" if back_values.get("/vj/level") == 0 and now.part != "silence" else ""
                print(f"{now.t:7.1f}s {now.bpm:6.1f} BPM beat {now.beat:7.1f} {now.part:9s} level {level:5.1f} dB  "
                      f"song {listener.song or '-'}  cpu {100 * (time.process_time() - cpu) / max(wall, 1e-3):4.1f}%  "
                      f"Magic fps {back_values.get('/vj/fps', '-')}{deaf}", flush=True)
    except KeyboardInterrupt:
        pass
    finally:
        if stream:
            stream.stop()
            stream.close()
        if words:
            words.close()
        if library:
            listener.end_song(partial=True)
            for recording in listener.finished:
                known(*recording)
        for t in savers:
            t.join()
        wall = time.time() - started
        print(f"ran {wall:.0f} s, cpu {100 * (time.process_time() - cpu) / wall:.1f}% of one core")


def timeline(audio, library, looks, block=SR // 50):
    """The whole decision pipeline on recorded audio: yields (heard, show) per feature row."""
    listener, show = Listener(library), Show()
    for i in range(0, len(audio), block):
        for h in listener.feed(audio[i:i + block]):
            show = step(show, h, (), looks)
            yield h, show


def replay(path):
    looks = load_looks()
    last = None
    for h, show in timeline(decode(path), load_library(), looks):
        state = (h.part, show.decks[not show.on_b] if show.change else None, show.on_b, show.chapter)
        if state != last or h.event:
            what = ""
            if show.change or h.event:
                look = looks[show.decks[not show.on_b if show.change else show.on_b]]
                what = f"-> {look.get('name', look['family'])}" + (f" ({show.change[2]} {show.change[1]:g} beats)" if show.change else "")
            print(f"{h.t:7.1f}s {h.bpm:6.1f} BPM beat {h.beat:7.1f} {h.part:9s} {h.event or '':9s}{' cue' if h.cued else ''} "
                  f"{CHAPTERS[show.chapter].name} {what}")
            last = state


def virtualdj_grids(database):
    """(path, seconds per beat, time of one beat) of the local full-length songs with a beatgrid."""
    for song in ET.parse(database).getroot().findall("Song"):
        path, scan, info = song.get("FilePath", ""), song.find("Scan"), song.find("Infos")
        grid = next((p for p in song.findall("Poi") if p.get("Type") == "beatgrid"), None)
        if (grid is None or scan is None or info is None or float(info.get("SongLength", 0)) < 120
                or Path(path).suffix.lower() not in (".mp3", ".m4a", ".aif", ".aiff", ".wav", ".flac")):
            continue
        if os.path.exists(path) and os.stat(path).st_blocks:      # skips cloud placeholders
            yield path, float(grid.get("Bpm") or scan.get("Bpm")), float(grid.get("Pos") or scan.get("Phase") or 0)


def score_songs(n, database=Path.home() / "Library/Application Support/VirtualDJ/database.xml"):
    if not database.exists():
        raise SystemExit("score compares with the beatgrids of a VirtualDJ library: none here")
    songs = sorted(virtualdj_grids(database))
    return random.Random(1).sample(songs, min(n, len(songs)))


def score(n, seconds):
    import mir_eval
    results = []
    for number, (path, period, anchor) in enumerate(score_songs(n)):
        audio = decode(path, seconds)
        duration = len(audio) / SR
        truth = anchor % period + np.arange(int(duration / period)) * period
        live, bpms, last = [], [], 0
        for h, _ in timeline(audio, {}, load_looks()):
            if math.floor(h.beat) > last:
                last = math.floor(h.beat)
                live.append(h.t)
            bpms.append(h.bpm)
        cue = make_cue(audio)
        grid = cue["first"] % (60 / cue["bpm"]) + np.arange(int(duration * cue["bpm"] / 60)) * 60 / cue["bpm"]
        f = [mir_eval.beat.f_measure(mir_eval.beat.trim_beats(truth), mir_eval.beat.trim_beats(np.asarray(e)))
             for e in (live, grid)]
        ratio = lambda bpm: bpm * period / 60
        tempo = [abs(ratio(b) - 1) < 0.04 for b in (np.median(bpms[len(bpms) // 4:]), cue["bpm"])]
        octave = any(abs(ratio(cue["bpm"]) / k - 1) < 0.04 for k in (0.5, 1, 2))
        offsets = [wrap(t - anchor, period) for t in grid if t > 5]
        results.append((*f, *tempo, octave, np.median(offsets) * 1000))
        print(f"{number:2d}  {60 / period:6.1f} BPM  live F {f[0]:.2f}  cue F {f[1]:.2f}  "
              f"cue tempo {cue['bpm']:6.1f}  cue offset {np.median(offsets) * 1000:+4.0f} ms", flush=True)
    r = np.array(results, float)
    print(f"\n{len(r)} songs, first {seconds} s each, mir_eval F-measure (70 ms, first 5 s trimmed)")
    print(f"live (causal) beats : mean F {r[:, 0].mean():.3f}  median {np.median(r[:, 0]):.3f}  F>0.8 {np.mean(r[:, 0] > 0.8):.0%}")
    print(f"cue (offline) grid  : mean F {r[:, 1].mean():.3f}  median {np.median(r[:, 1]):.3f}  F>0.8 {np.mean(r[:, 1] > 0.8):.0%}")
    print(f"tempo within 4%     : live {r[:, 2].mean():.0%}  cue {r[:, 3].mean():.0%}  cue allowing octave {r[:, 4].mean():.0%}")
    print(f"median cue offset   : {np.median(r[:, 5]):+.0f} ms")


def score_stems(folder, n):
    """Stems of `folder` as reference: live drop detector and mix-only cue; beats against VirtualDJ grids."""
    import mir_eval
    songs = [p for p in audio_files(folder) if find_stems(p)]
    songs = random.Random(1).sample(songs, min(n, len(songs)))
    database = Path.home() / "Library/Application Support/VirtualDJ/database.xml"
    grids = {path: (period, anchor) for path, period, anchor in virtualdj_grids(database)} if database.exists() else {}
    total = {name: [0, 0, 0, []] for name in ("live", "mix cue")}       # found, missed, false, delays
    agree, beats = [], []
    for number, path in enumerate(songs):
        audio = decode(path)
        cues = {"mix cue": make_cue(audio), "stems": make_cue(audio, decode_stems(find_stems(path)))}
        drops = {k: [c["first"] + b * 60 / c["bpm"] for b in cue_drops(c)] for k, c in cues.items()}
        drops["live"] = [h.t for h, _ in timeline(audio, {}, load_looks()) if h.event == "drop"]
        bar = 240 / cues["stems"]["bpm"]
        for name, (early, late) in (("live", (bar / 2, 4 * bar)), ("mix cue", (bar, bar))):
            free, delays = list(drops[name]), []
            for ref in drops["stems"]:
                near = [d for d in free if -early <= d - ref <= late]
                if near:
                    best = min(near, key=lambda d: abs(d - ref))
                    free.remove(best)
                    delays.append(best - ref)
            row = total[name]
            row[0] += len(delays)
            row[1] += len(drops["stems"]) - len(delays)
            row[2] += len(free)
            row[3] += delays
        at = np.arange(0, len(audio) / SR, 0.5)
        parts = [[cue_part(c, cue_beat(c, x)) for x in at] for c in cues.values()]
        agree.append(np.mean([a == b for a, b in zip(*parts)]))
        line = f"{number:2d}  drops stems {len(drops['stems'])} mix {len(drops['mix cue'])} live {len(drops['live'])}"
        if str(path) in grids:
            period, anchor = grids[str(path)]
            truth = anchor % period + np.arange(int(len(audio) / SR / period)) * period
            row = []
            for c in cues.values():
                grid = c["first"] % (60 / c["bpm"]) + np.arange(int(len(audio) / SR * c["bpm"] / 60)) * 60 / c["bpm"]
                row += [mir_eval.beat.f_measure(mir_eval.beat.trim_beats(truth), mir_eval.beat.trim_beats(grid)),
                        np.median([wrap(t - anchor, period) for t in grid]) * 1000]
            beats.append(row)
            line += f"  beat F mix {row[0]:.2f} stems {row[2]:.2f}"
        print(line, flush=True)
    for name, (found, missed, false, delays) in total.items():
        middle, worst = (np.median(delays), np.percentile(np.abs(delays), 90)) if delays else (math.nan, math.nan)
        print(f"{name:8s} drops against stems: {found} found, {missed} missed, {false} false; "
              f"delay median {middle:+.2f} s, 90% within {worst:.2f} s")
    print(f"song part agreement mix cue / stem cue: {np.mean(agree):.0%} of the time")
    if beats:
        r = np.array(beats)
        for name, i in (("mix", 0), ("stems", 2)):
            print(f"beat grid from {name:5s}, {len(r)} VirtualDJ grids: mean F {r[:, i].mean():.3f}  F>0.8 "
                  f"{np.mean(r[:, i] > 0.8):.0%}  median offset {np.median(r[:, i + 1]):+.0f} ms")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    p = sub.add_parser("run")
    p.add_argument("--seconds", type=float)
    p.add_argument("--size", default="1920x1080", type=lambda s: tuple(map(int, s.split("x"))),
                   help="render size of the text, as given to build.py")
    p.add_argument("--library", action="store_const", const=DATA, help="remember songs and know the indexed ones")
    p.add_argument("--online", action="store_true", help="song names and lyrics from the network")
    p.add_argument("--small-models", action="store_true", help="words with the small models on the CPU")
    p.add_argument("--language", default=vocals.LANGUAGE, help="language of the singing, for example en")
    p.add_argument("--midi-map", type=Path, metavar="FILE", help="the map that `learn` made")
    p.add_argument("--dry-run", action="store_true", help="say what was found and stop")
    p = sub.add_parser("index")
    p.add_argument("dir")
    p.add_argument("--online", action="store_true", help="fetch lyrics")
    p.add_argument("--jobs", type=int, default=max(1, os.cpu_count() - 2))
    sub.add_parser("learn")
    sub.add_parser("analyze").add_argument("file")
    sub.add_parser("replay").add_argument("file")
    p = sub.add_parser("score")
    p.add_argument("--songs", type=int, default=40)
    p.add_argument("--seconds", type=int, default=120)
    p.add_argument("--stems", metavar="DIR")
    a = ap.parse_args()
    if a.command == "run":
        run(a.seconds, a.online, a.size, a.library, a.small_models, a.language, a.midi_map, a.dry_run)
    elif a.command == "index":
        index_folder(a.dir, online=a.online, jobs=a.jobs)
    elif a.command == "learn":
        learn()
    elif a.command == "analyze":
        learned = remember(load_library(), decode(a.file), name=Path(a.file).stem)
        print(learned[0], json.dumps(learned[1]["cue"])) if learned else print("already known")
    elif a.command == "replay":
        replay(a.file)
    elif a.stems:
        score_stems(a.stems, a.songs)
    else:
        score(a.songs, a.seconds)


if __name__ == "__main__":
    main()
