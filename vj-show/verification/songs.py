"""Local songs (--music), read only. The stems next to a song, where there are some, are ground truth that the show
never gets."""
import json
import os
import random
import subprocess
from pathlib import Path

import numpy as np
from scipy.io import wavfile

import director

from .measures import drop_in


def songs(folder, stems=False, seed=1):
    """The songs that are on the disk, in a fixed random order; `stems`: only those with a VirtualDJ stems file."""
    on_disk = lambda f: f is not None and os.stat(f).st_blocks * 512 >= os.stat(f).st_size > 0
    found = [f for f in director.audio_files(folder) if on_disk(f) and (not stems or on_disk(director.find_stems(f)))]
    random.Random(seed).shuffle(found)
    return found


def probe(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:format_tags=artist,title:"
                          "stream_tags=title", "-of", "json", str(path)], capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def duration(path):
    return float(probe(path)["format"]["duration"])


def samples(path, rate, start=0.0, seconds=None, stream=0):
    cut = ["-ss", str(start), *(["-t", str(seconds)] if seconds else [])]
    command = ["ffmpeg", "-v", "error", "-nostdin", *cut, "-i", str(path), "-map", f"0:a:{stream}", "-ac", "1",
               "-ar", str(rate), "-f", "f32le", "-"]
    return np.frombuffer(subprocess.run(command, capture_output=True, check=True).stdout, np.float32)


def stem(song, name, rate, start=0.0, seconds=None):
    """One of vocal, hihat, bass, instruments, kick."""
    path = director.find_stems(song)
    names = [x.get("tags", {}).get("title") for x in probe(path)["streams"]]
    return samples(path, rate, start, seconds, names.index(name))


def whole_stem(song, name, rate, start=0, seconds=None):
    """The stem, or None when it ends early (some .vdjstems files are cut off)."""
    x = stem(song, name, rate, start, seconds)
    return x if len(x) >= 0.95 * len(samples(song, rate, start, seconds)) else None


def excerpt(folder, song, start, seconds):
    path = folder / f"excerpt_{song.stem[:40]}_{start}_{seconds}.wav"
    wavfile.write(path, 44100, samples(song, 44100, start, seconds))
    return path


def kick_drop(song):
    x = whole_stem(song, "kick", 8000)
    return None if x is None else drop_in(x, 8000)
