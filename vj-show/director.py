#!/usr/bin/env python3
"""Director of the VJ show: listens to BlackHole, follows beats, song parts and known songs, reads the
MIDI Mix and sends the show decisions to Magic as OSC (see DESIGN.md).

    director.py run [--seconds N] [--no-network]    live
    director.py index DIR [--no-network] [--jobs N] prepare a music folder before the show (resumable)
    director.py learn                               teach the MIDI Mix map
    director.py analyze FILE                        make the cue file of a song from an audio file
    director.py replay FILE                         print the decisions for an audio file
    director.py score [--songs 40] [--seconds 120]  beat accuracy against the VirtualDJ beatgrids
    director.py score --stems DIR [--songs 40]      live and mix-only drops and beats against the stems of DIR
"""
import argparse
import asyncio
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
from collections import deque
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view
from scipy.io import wavfile
from scipy.ndimage import maximum_filter, median_filter
from scipy.signal import firwin, lfilter

HERE = Path(__file__).resolve().parent
DATA, OUT, LOOKS = HERE / "data", HERE / "out", HERE / "looks.json"
DEVICE, CONTROLLER = "BlackHole 2ch", "MIDI Mix"
AUDIO = (".mp3", ".m4a", ".aac", ".aif", ".aiff", ".wav", ".flac", ".ogg", ".opus")
STEMS = ("kick", "hihat", "bass", "vocal")
LYRICS_SUNG = 0.8           # share of lyric lines that must start where the vocal stem has a voice
OSC_OUT, OSC_IN = ("127.0.0.1", 8000), ("127.0.0.1", 8001)

# ---- storyboard ------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Chapter:
    name: str
    families: tuple
    palettes: tuple         # (main, accent) as hex RGB
    energy: float           # brightness budget outside drops
    minutes: tuple          # (min, max)


CHAPTERS = (          # palettes: measured in docs/references.md
    Chapter("Arrival", ("void", "optic", "particle"), (("92c0ff", "ffffff"), ("51daff", "abe1ff")), 0.60, (5, 10)),
    Chapter("Blueprint", ("grid", "signal", "void"), (("35b6ff", "ffc64b"), ("abe1ff", "ff6340")), 0.70, (6, 12)),
    Chapter("Descent", ("tunnel", "grid", "optic"), (("5c63ff", "51daff"), ("4789ff", "ff5725")), 0.80, (8, 15)),
    Chapter("Organism", ("fluid", "particle", "ribbon"), (("51daff", "ffc64b"), ("ffe053", "51daff")), 0.65, (6, 12)),
    Chapter("Horizon", ("terrain", "ribbon", "particle"), (("ff2d14", "ffe053"), ("ffc48d", "ff6340")), 0.75, (6, 12)),
    Chapter("Overload", ("fractal", "tunnel", "signal", "grid"), (("ff1125", "ffffff"), ("35b6ff", "ff1125")), 1.0, (10, 20)),
    Chapter("Afterglow", ("void", "ribbon", "fluid"), (("ffc48d", "5c63ff"), ("8ba1ff", "ffc48d")), 0.50, (5, 15)),
)
CALM = ("void", "particle", "fluid", "ribbon", "optic", "terrain")

# ---- change grammar --------------------------------------------------------------------------------------------

MODE = {"dissolve": 0, "wipe": 1, "cut": 2}
CHANGES = {             # event: (beats, mode)
    "cut": (0, "cut"), "drop": (2, "dissolve"), "build": (8, "wipe"), "breakdown": (16, "dissolve"),
    "song": (8, "dissolve"), "groove": (4, "dissolve"), "next": (4, "dissolve"), "safe": (4, "dissolve"),
    "chapter": (8, "dissolve"),
}
GROOVE_BEATS = 32

# ---- MIDI Mix (factory map) ------------------------------------------------------------------------------------

MUTE, SOLO, REC = ([first + 3 * k for k in range(8)] for first in (1, 2, 3))
FADERS = {"paramA": 19, "paramB": 23, "words": 27, "build": 31, "dim": 62}
BUTTONS = {"next": MUTE[0], "hold": MUTE[1], "black": MUTE[2], "safe": MUTE[3], "manual": MUTE[4],
           "beat_one": MUTE[5], "half": MUTE[6], "double": MUTE[7], "arm": REC[0], "mark": REC[1],
           "back": 25, "forward": 26}
DEFAULTS = {"paramA": 0.5, "paramB": 0.5, "words": 1.0, "build": 0.0, "dim": 1.0}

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
    rows = grid = feature_rows(audio)
    if stems:                                   # a stems file is a few samples shorter than its song
        stems = {k: np.pad(v[:len(audio)], (0, max(0, len(audio) - len(v)))) for k, v in stems.items()}
    drums = bool(stems) and np.percentile(level(stems["kick"], np.arange(0, len(audio), SR // 2)), 90) > 0.01
    if drums:                                   # the grid comes from kick and hihat alone
        kick, hat = feature_rows(stems["kick"])[:, FLUX], feature_rows(stems["hihat"])[:, FLUX]
        grid = rows.copy()
        grid[:, ON], grid[:, OFF] = kick, HAT_OFF * hat
    env = onset_envelope(grid)
    size = int(12 * FPS)
    score = sum(tempo_scores(env[i:i + size]) for i in range(0, max(1, len(env) - size), size // 2))
    bpm, first = fit_grid(grid, peak_bpm(score))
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
            "grid": "stems" if drums else "mix", "vocals": vocal_times(stems["vocal"], audio) if stems else None}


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


def locate(index, hashes, times, expected=None):
    """(song, seconds into the song where the query starts, votes) or None. `expected` = (song or None,
    seconds) wins against equally good positions: a repeated loop does not make the position jump."""
    songs, number, frame, votes = matches(index, hashes, times)
    if not len(votes):
        return None
    best = int(np.argmax(votes))
    song = songs[number[best]]
    rival = votes[number != number[best]].max(initial=0)
    if votes[best] < max(15, 0.02 * len(hashes)) or votes[best] < 2 * rival:
        return None
    if expected and expected[0] in (None, song):
        close = np.flatnonzero((number == number[best]) & (np.abs(frame - round(expected[1] * SR / FP_HOP)) <= 4))
        if len(close) and votes[close].max() >= 0.6 * votes[best]:
            best = int(close[np.argmax(votes[close])])
    return song, int(frame[best]) * FP_HOP / SR, int(votes[best])


def duplicates(library, prints):
    """{song to drop: (song it repeats, seconds to add to get from the dropped to the kept position)}.
    Two entries of one recording (clean and dirty edit, another encoding, a song learned live before it was
    indexed) would block each other in locate. Three 20 s windows of a song must be found in the other one."""
    index, drop = build_index(prints), {}
    order = sorted(library, key=lambda k: (not library[k]["cue"].get("files"), library[k]["cue"].get("grid") != "stems",
                                           min(map(len, library[k]["cue"].get("files", {})), default=0), k))
    for me in order:
        if me in drop or not library[me]["cue"].get("files"):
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
                if other != me and (abs(shift) < 0.2 or not library[other]["cue"].get("files")):
                    seen.setdefault(other, shift)           # an indexed song only counts at the same position
            for other, shift in seen.items():
                others.setdefault(other, []).append(shift)
        for other, shifts in others.items():
            cue = library[other]["cue"]
            if (other not in drop and len(shifts) == 3 and np.ptp(shifts) < 0.2 and
                    (not cue.get("files") or abs(cue["seconds"] - library[me]["cue"]["seconds"]) < 1)):
                drop[other] = (me, -float(np.median(shifts)))
    return drop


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
        self.last_bar = None
        self._reset(np.zeros(0))

    def _reset(self, audio):
        self.audio, self.length, self.marks = [audio], len(audio), []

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

    def _cue_now(self):
        cue = self.library[self.song]["cue"]
        return cue, cue_beat(cue, self.length / SR + self.offset)

    def mark(self):
        """A drop by ear, at the current beat. Returns the song id whose cue changed."""
        if self.song:
            cue, beat = self._cue_now()
            cue["marks"] = sorted(set(cue["marks"]) | {round(beat / 4) * 4})
        else:
            self.marks.append(self.length / SR)
        return self.song

    def beat_one(self):
        """The nearest beat is beat one. Returns the song id whose cue changed."""
        if self.song:
            cue, beat = self._cue_now()
            cue["first"] += wrap(round(beat), 4) * 60 / cue["bpm"]
        else:
            self.clock.error += wrap(-round(self.clock.beat + self.clock.error), 4)
            self.votes = np.array([10.0, 0, 0, 0])
        return self.song

    def octave(self, factor):
        self.tracker.octave *= factor
        self.clock.bpm *= factor

    def _recognise(self):
        window = self.tail(15)
        if len(window) < 8 * SR or np.sqrt((window[-2 * SR:] ** 2).mean()) < SILENCE:
            return None
        start = (self.length - len(window)) / SR
        # not locked yet: expect a song that began where this recording began
        found = locate(self.index, *fingerprint(window), (self.song, start + (self.offset if self.song else 0)))
        if not found:
            if self.song:
                cue = self.library[self.song]["cue"]
                over = self.length / SR + self.offset - cue["seconds"]     # seconds past the recorded song
                if over > 0 and cue.get("partial"):
                    self.song, self.seen = None, None   # keep recording and save the longer version
                    return None
                if over > 0 and self.fails >= 3:        # the song is over: the next one starts here
                    self.end_song(self.length - int(over * SR))
                    return "song"
            self.fails += 1
            if self.song and self.fails >= 10:          # 20 s without the known song: something else plays
                self.end_song(self.length - 20 * SR)
                return "song"
            return None
        song, at, _ = found
        offset = at - start
        confirmed = self.seen and self.seen[0] == song and abs(self.seen[1] - offset) < 0.2
        self.seen, self.fails = (song, offset), 0
        if not confirmed or (song == self.song and abs(offset - self.offset) < 0.2):
            return None
        new = song != self.song
        if new:
            started = int((-offset) * SR) if offset < 0 else 0      # where this song began in the recording
            self.end_song(started if started > 10 * SR else 0)
            offset += started / SR if started > 10 * SR else 0
            self.song, self.seen = song, (song, offset)
        self.offset = offset
        return "song" if new else None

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
            cue = self.library[self.song]["cue"] if self.song else None
            cued, next_drop = False, None
            if live == "silence":
                self.end_song(self.length - int(1.5 * SR))
                event, cue = "silence", None
            if cue:
                pos = self.length / SR + self.offset
                beat = cue_beat(cue, pos)
                self.clock.bpm = cue["bpm"] * self.tracker.octave
                self.clock.aim_bar(beat * self.tracker.octave)
                self.tracker.push(row, hold=True)
                part = "silence" if self.parts.part == "silence" else cue_part(cue, beat)
                if any(0 <= beat + 0.05 - d < 0.5 for d in cue["marks"]):
                    part = "drop"
                if part != self.part and part in ("drop", "build", "breakdown"):
                    event, cued = part, True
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
            self.part = part
            out.append(Heard(t, self.clock.beat, self.clock.bpm, part, event, cued, next_drop))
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


def rgb(code):
    return tuple(int(code[i:i + 2], 16) / 255 for i in (0, 2, 4))


def palette_of(chapter, i):
    main, accent = chapter.palettes[i % len(chapter.palettes)]
    return rgb(main) + rgb(accent)


def candidates(looks, chapter, part):
    """Look numbers that fit the chapter and the song part."""
    fit = [n for n, l in looks.items() if l["family"] in chapter.families]
    named = [n for n in fit if chapter.name in looks[n].get("chapters", ())]
    fit = named or fit or list(looks)
    calm = [n for n in fit if looks[n]["family"] in CALM]
    return calm if part in ("breakdown", "silence") and calm else fit


def safe_look(looks):
    return min(looks, key=lambda n: (looks[n]["family"] != "void", looks[n].get("cost", 0), n))


def pick(show, looks, part, seed):
    visible = show.decks[show.on_b]
    pool = [n for n in candidates(looks, CHAPTERS[show.chapter], part) if n != visible]
    pool = pool or [n for n in looks if n != visible] or [visible]
    rng = random.Random(repr(seed))
    return rng.choice([n for n in pool if n not in show.recent] or pool), rng.randrange(4)


def start_change(show, event, looks, heard, beat):
    """Load the hidden deck and start the transition that this event calls for."""
    beats, mode = CHANGES[event]
    if event == "build" and heard.next_drop is not None:
        beats = max(2, min(beats, math.floor(heard.next_drop)))
    look, variant = ((safe_look(looks), 0) if event == "safe"
                     else pick(show, looks, heard.part, (show.chapter, int(beat * 16), event)))
    if look == show.decks[show.on_b]:
        return replace(show, pending=None)
    hidden = not show.on_b
    put = lambda pair, v: tuple(v if i == hidden else old for i, old in enumerate(pair))
    show = replace(show, decks=put(show.decks, look), variants=put(show.variants, variant), since=beat,
                   recent=(show.recent + (look,))[-8:], change=(beat, beats, mode), pending=None,
                   palette_i=show.palette_i + (event in ("cut", "drop", "song")))
    if beats:
        return show
    return replace(show, change=None, on_b=not show.on_b,
                   palette=palette_of(CHAPTERS[show.chapter], show.palette_i))


def press(show, name, beat):
    """One button. Returns (show, event it asks for)."""
    if name in ("hold", "black", "manual", "arm"):
        key = {"arm": "armed"}.get(name, name)
        return replace(show, **{key: not getattr(show, key)}), None
    if name == "safe":
        return replace(show, safe=not show.safe), None if show.safe else "safe"
    if name in ("back", "forward"):
        chapter = max(0, min(len(CHAPTERS) - 1, show.chapter + (1 if name == "forward" else -1)))
        return replace(show, chapter=chapter, chapter_s=0.0), "chapter" if chapter != show.chapter else None
    return show, "next" if name == "next" else None


def step(show, heard, presses, looks, dt=1 / FPS):
    """The whole change grammar. Pure: the same inputs give the same show."""
    beat, event, asked = heard.beat, heard.event, None
    if not show.started:
        first, variant = pick(show, looks, heard.part, 0)
        other = pick(replace(show, decks=(first, first)), looks, heard.part, 1)[0]
        show = replace(show, started=True, decks=(first, other), variants=(variant, variant), since=beat,
                       palette=palette_of(CHAPTERS[0], 0))
    for name in presses:
        show, want = press(show, name, beat)
        asked = want or asked
        if name == "mark":
            event = "drop"
    if heard.part != "silence":
        show = replace(show, chapter_s=show.chapter_s + dt)
    low, high = (m * 60 for m in CHAPTERS[show.chapter].minutes)
    if (show.chapter < len(CHAPTERS) - 1 and not (show.hold or show.safe or show.manual or show.armed)
            and (show.chapter_s > high or (show.chapter_s > low and event in ("song", "breakdown")))):
        show, asked = replace(show, chapter=show.chapter + 1, chapter_s=0.0), asked or "chapter"

    if event == "drop":
        show = replace(show, drop_beat=beat)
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
    if (not asked and not (frozen or show.manual or show.armed) and heard.part == "groove"
            and beat - show.since >= GROOVE_BEATS and beat % 4 < 0.5):
        asked = "groove"

    # operator requests and cuts wait for the running change; the rest is dropped
    if asked in ("safe", "next", "chapter") and busy:
        show = replace(show, pending=(asked, beat + 32))
    if show.pending and (beat > show.pending[1] or (show.pending[0] == "safe" and not show.safe)):
        show = replace(show, pending=None)
    if not busy:
        waiting = show.pending[0] if show.pending else None
        if waiting == "cut":
            if beat % 4 < 1 and not frozen:
                show = replace(start_change(show, "cut", looks, heard, beat), armed=False)
        elif kind := waiting or asked:
            fits = (kind in ("build", "drop", "safe", "next") or heard.next_drop is None
                    or heard.next_drop >= CHANGES[kind][0])
            allowed = kind == "safe" or not frozen or (kind == "next" and not show.safe)
            if fits and allowed:
                show = start_change(show, kind, looks, heard, beat)

    target = min(1.0, 0.2 + (beat - show.build_beat) / 16) if heard.part == "build" else 0.0
    speed = 8.0 if heard.part == "drop" else 1.0
    goal = palette_of(CHAPTERS[show.chapter], show.palette_i)
    return replace(show,
                   tension=show.tension + (target - show.tension) * min(1, dt * speed),
                   palette=tuple(a + (b - a) * min(1, dt / 2) for a, b in zip(show.palette, goal)),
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
    drop = math.exp(-max(0, heard.beat - show.drop_beat) / 4) if not show.safe else 0.0
    energy = CHAPTERS[show.chapter].energy
    colours = dict(zip(("mainR", "mainG", "mainB", "accentR", "accentG", "accentB"), show.palette))
    return {"beat": heard.beat, "bpm": heard.bpm, "deckA": show.decks[0], "deckB": show.decks[1],
            "xfade": xfade(show, heard.beat), "mode": MODE[show.change[2]] if show.change else 0,
            "tension": max(show.tension, faders["build"]), "drop": drop,
            "paramA": faders["paramA"], "paramB": faders["paramB"],
            "variantA": show.variants[0], "variantB": show.variants[1], **colours,
            "dim": faders["dim"] * (energy + (1 - energy) * drop), "black": show.black_level,
            "words": faders["words"]}


def leds(show, beat):
    """{note: on}."""
    on = {"hold": show.hold, "black": show.black, "safe": show.safe, "manual": show.manual, "arm": show.armed,
          "next": show.change is not None, "beat_one": beat % 4 < 0.5, "back": show.chapter > 0,
          "forward": show.chapter < len(CHAPTERS) - 1}
    return {**{k: on.get(k, False) for k in BUTTONS}, **{i: i == show.chapter for i in range(8)}}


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
    for suffix in (".npz", ".json"):
        (folder / (key + suffix)).unlink(missing_ok=True)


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
    found = locate(index_of(library), *fingerprint(audio[int(start * SR):]))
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
    """The stems file of a song, also when a sync tool renamed the song or the stems to a conflict copy."""
    for name in (path.name, re.sub(r"-DESKTOP-\w+(?=\.\w+$)", "", path.name)):
        exact = path.with_name(name + ".vdjstems")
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


def compact(folder):
    """Drop double entries and write the memory mapped index of all songs. Returns (songs, dropped)."""
    library = load_library(folder)
    prints = {k: v["print"] if "print" in v else load_print(folder / f"{k}.npz") for k, v in library.items()}
    drop = duplicates(library, prints)
    for key, (keeper, shift) in drop.items():
        old, cue = library[key]["cue"], library[keeper]["cue"]
        marks = {round(cue_beat(cue, old["first"] + b * 60 / old["bpm"] + shift) / 4) * 4 for b in old["marks"]}
        cue["marks"] = sorted(marks | set(cue["marks"]))
        cue.setdefault("files", {}).update(old.get("files", {}))
        write_json(folder / f"{keeper}.json", cue)
        forget_song(folder, key)
        del prints[key]
    new = segment(prints)
    (folder / "index").mkdir(parents=True, exist_ok=True)
    (folder / "index" / "songs.json").unlink(missing_ok=True)      # no index while its files are replaced
    for name in ("hashes", "posts"):
        np.save(folder / "index" / f"{name}.tmp.npy", getattr(new, name))
        (folder / "index" / f"{name}.tmp.npy").replace(folder / "index" / f"{name}.npy")
    write_json(folder / "index" / "songs.json", new.songs)
    return len(new.songs), len(drop)


def index_folder(root, folder=DATA, network=True, jobs=None):
    """Fingerprint and cue of every song under root. A song is skipped while its files do not change, so an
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
        online = network and errors < 5                             # the service is down after 5 errors in a row
        ok = add_lyrics(folder, key, cue, online)
        errors = (0 if ok else errors + 1) if online else errors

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
                cue = {**{k: v for k, v in cue.items() if k != "lyrics"}, "files": files, "marks": before["marks"]}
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


def lyric_at(cue, pos):
    """The lyric line at `pos` seconds of the song, only while somebody sings."""
    if cue.get("vocals") is not None and not sung(cue["vocals"], pos, 0.5, 1.0):
        return ""
    return next((text for at, text in reversed(cue["lyrics"]) if at <= pos), "")


class Lyrics:
    """Name lookup in a background thread. Two lookups that agree on song and position are needed."""

    def __init__(self):
        from shazamio import Shazam
        self.shazam, self.jobs = Shazam, queue.Queue(maxsize=1)
        self.clear()
        threading.Thread(target=self._work, daemon=True).start()

    def clear(self):
        self.seen, self.lines, self.sync, self.name = None, [], 0.0, None

    def ask(self, audio, start):
        """audio starts `start` seconds into what was heard."""
        if not self.jobs.full():
            self.jobs.put((audio, start))

    def line(self, t):
        return next((text for at, text in reversed(self.lines) if at <= t + self.sync), "")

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
                if agreed:
                    if name != self.name:
                        self.lines = fetch_lyrics(*name)
                        print(f"name: {name[0]} - {name[1]}  lyric lines: {len(self.lines)}", flush=True)
                    self.name, self.sync = name, sync
            except Exception as e:          # optional service: the show goes on without words
                print("lookup failed:", type(e).__name__, e, flush=True)


# ---- actions: controller and OSC -------------------------------------------------------------------------------


def midi_map(path=DATA / "midimix.json"):
    learned = json.loads(path.read_text()) if path.exists() else {}
    cc = {learned.get(k, ["control_change", v])[1]: k for k, v in FADERS.items()}
    keys = {tuple(learned.get(k, ["note_on", v])): k for k, v in BUTTONS.items()}
    return cc, keys


class Controller:
    def __init__(self):
        import mido
        self.mido, self.faders, self.lit = mido, dict(DEFAULTS), {}
        self.cc, self.keys = midi_map()
        self.note = {name: key[1] for key, name in self.keys.items() if key[0] == "note_on"}
        self.note.update({i: n for i, n in enumerate(SOLO)})
        has = CONTROLLER in mido.get_input_names()
        self.inp = mido.open_input(CONTROLLER) if has else None
        self.out = mido.open_output(CONTROLLER) if has else None

    def read(self):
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
        for name, kind in [(n, "move fader") for n in FADERS] + [(n, "press button") for n in BUTTONS]:
            list(port.iter_pending())
            print(f"{kind} for '{name}' ...", flush=True)
            for m in port:
                control = m.type == "control_change" and (kind == "move fader" or m.value == 127)
                key = (["control_change", m.control] if control else
                       ["note_on", m.note] if m.type == "note_on" and m.velocity and kind == "press button" else None)
                if key and key not in found.values():
                    found[name] = key
                    break
    write_json(DATA / "midimix.json", found)
    print("saved", DATA / "midimix.json")


# ---- commands --------------------------------------------------------------------------------------------------


def run(seconds=None, network=True):
    import sounddevice as sd
    rate = int(sd.query_devices(DEVICE, "input")["default_samplerate"])
    looks, listener, resample = load_looks(), Listener(load_library()), Resampler(rate)
    print(f"{DEVICE} at {rate} Hz, {len(listener.library)} known songs, {len(looks)} looks", flush=True)
    lyrics = None
    if network:
        try:
            lyrics = Lyrics()
        except ImportError:
            print("shazamio is not installed: no words", flush=True)
    controller, show, blocks = Controller(), Show(), queue.Queue()
    print("MIDI Mix", "connected" if controller.inp else "not found", flush=True)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    back = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        back.bind(OSC_IN)
    except OSError as e:
        print("no fps from Magic:", e, flush=True)
    back.setblocking(False)
    (OUT).mkdir(exist_ok=True)

    lock = threading.Lock()

    def known(audio, marks, partial):
        learned = remember(dict(listener.library), audio, marks, partial)
        if not learned:
            return
        key, entry, replaced = learned
        with lock:
            listener.library.pop(replaced, None)
            listener.library[key] = entry
            listener.index = index_of(listener.library)
        print(f"saved cue {key}: {entry['cue']['bpm']} BPM, {entry['cue']['seconds']} s", flush=True)

    sent, savers, line, lines, alive, back_values = {}, [], "", 0, 0, {}
    started, cpu, report, ask_at, refresh = time.time(), time.process_time(), 0.0, 10.0, 0.0
    stream = sd.InputStream(device=DEVICE, channels=2, samplerate=rate, blocksize=rate // 50, dtype="float32",
                            callback=lambda data, *_: blocks.put(data.mean(1).copy()))
    stream.start()
    try:
        while not seconds or time.time() - started < seconds:
            try:
                block = blocks.get(timeout=1)
            except queue.Empty:
                print("no audio from", DEVICE, flush=True)
                continue
            presses = controller.read()
            with lock:
                for name in presses:
                    if name in ("half", "double"):
                        listener.octave(0.5 if name == "half" else 2.0)
                    edit = {"beat_one": listener.beat_one, "mark": listener.mark}.get(name)
                    if edit and (key := edit()):
                        write_json(DATA / f"{key}.json", listener.library[key]["cue"])
                heard = listener.feed(resample.feed(block.astype(float)))
            if not heard:
                continue
            for h in heard:
                before = show
                show = step(show, h, presses, looks)
                presses = []
                if h.event or show.decks != before.decks or show.chapter != before.chapter:
                    print(f"{h.t:7.1f}s {h.bpm:6.1f} BPM  {h.part:9s} {h.event or '':9s} chapter "
                          f"{CHAPTERS[show.chapter].name}  decks {show.decks} {'B' if show.on_b else 'A'}"
                          f"{' ' + show.change[2] if show.change else ''}", flush=True)
                if h.event in ("song", "silence") and lyrics:
                    lyrics.clear()
                    ask_at = h.t + 10
            now = heard[-1]
            while listener.finished:
                savers.append(threading.Thread(target=known, args=listener.finished.pop(0)))
                savers[-1].start()
            values = outputs(show, replace(now, beat=now.beat + 0.03 * now.bpm / 60), controller.faders)
            cue = listener.library[listener.song]["cue"] if listener.song else {}
            text = None
            if cue.get("lyrics"):                   # indexed: no lookup needed, with or without network
                text = lyric_at(cue, listener.length / SR + listener.offset)
            elif lyrics:
                if now.t >= ask_at and listener.length >= 10 * SR and now.part != "silence":
                    lyrics.ask(listener.tail(10), now.t - 10)
                    ask_at = now.t + (10 if not lyrics.name else 30)
                text = lyrics.line(now.t)
            if (text or "") != line:
                line, lines = text or "", lines + 1
                (OUT / "line.txt").write_text(line)
                print(f"{now.t:7.1f}s lyric line {lines} sent, {len(line)} characters", flush=True)
            if now.t >= refresh:                    # everything once a second, so a restarted Magic catches up
                sent, refresh, alive = {}, now.t + 1, alive + 1
            for key, value in {**values, "line": lines, "alive": alive}.items():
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
        stream.stop()
        stream.close()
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
    p.add_argument("--no-network", action="store_true")
    p = sub.add_parser("index")
    p.add_argument("dir")
    p.add_argument("--no-network", action="store_true")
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
        run(a.seconds, not a.no_network)
    elif a.command == "index":
        index_folder(a.dir, network=not a.no_network, jobs=a.jobs)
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
