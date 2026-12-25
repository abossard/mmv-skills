#!/usr/bin/env python3
"""Acceptance test of the VJ show. The specification is docs/verification.md.

    python3 vj-show/verify.py                run the gates in the RUNNING Magic (it replaces the open project)
    python3 vj-show/verify.py --gates 2,5    gate 1 and these gates only
    python3 vj-show/verify.py --offline      prove the instruments and run what needs no Magic
    python3 vj-show/verify.py --build-iris   build EA IRIS (flash analysis) into .work/verify/

With --music the gates 6, 9 and 14 use known songs and their stems. Without it gates 9 and 14 take what a
running Spotify plays (read only), and gate 6 injects its drop into the director's logic.

Evidence and report.md go to vj-show/out/verify/<time>/. A gate passes only if its measure passes and its
negative control is caught. If gate 1 does not pass, no later gate counts.
"""
import argparse
import csv
import functools
import json
import os
import random
import re
import shutil
import socket
import sqlite3
import subprocess
import sys
import threading
import time
from dataclasses import replace
from difflib import SequenceMatcher
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PYTHON = ROOT / ".venv" / "bin" / "python"
if __name__ == "__main__" and Path(sys.prefix) != ROOT / ".venv":
    os.execv(PYTHON, [str(PYTHON), *sys.argv])
for folder in (HERE, HERE / "tools", ROOT / "mmv-core" / "scripts"):
    sys.path.insert(0, str(folder))

import mido  # noqa: E402
import numpy as np  # noqa: E402
import sounddevice as sd  # noqa: E402
from PIL import Image  # noqa: E402
from scipy.io import wavfile  # noqa: E402
from scipy.signal import butter, fftconvolve, resample_poly, sosfilt  # noqa: E402

import build  # noqa: E402  (it also stops magicproj from reading Magic's preferences)
import director  # noqa: E402
import mmv_verify  # noqa: E402
import vocals  # noqa: E402

m = build.m
WORK = ROOT / ".work" / "verify"
PRODUCT = HERE / "out" / "Show.magic"
SHOW = PRODUCT                  # what the Magic gates open; --show points them at a frozen copy
IRIS = WORK / "b-iris" / "example" / "IrisApp"
SIZE = (1920, 1080)
FPS_IN, FPS_OUT = director.OSC_OUT[1], director.OSC_IN[1]      # Magic listens / Magic sends
W, H = 96, 54                                                   # picture size of the measures

LEVEL_R = 0.6           # gate 1: correlation of /vj/level with BlackHole
REACT_R = 0.3           # gate 3: picture follows sound
REACT_MARGIN = 0.15     # gate 3: ... by this much more than with no audio
JUMP = 0.04             # mean frame difference that can be a cut (same as tools/measure_video.py)
MIN_FPS = 57
CUT_LATE = 0.1          # gate 6: seconds from the downbeat
LIT, FLAT = 0.002, 0.02
MIN_WORDS = 20          # gate 14: fewer shown words prove nothing about 98 %
MAX_LOAD = 12           # 1 minute load average above which a timing result counts for nothing


# ---- measures (calculations) ------------------------------------------------------------------------------------

def hold(times, values, grid):
    """Irregular samples -> grid, each value held until the next."""
    i = np.searchsorted(times, grid, "right") - 1
    return np.asarray(values)[np.clip(i, 0, None)]


def smooth(x, n):
    pad = np.pad(x, (n // 2, n - 1 - n // 2), "edge")
    return np.convolve(pad, np.ones(n) / n, "valid")


def corr(a, b):
    """Pearson; 0 for a flat signal."""
    if len(a) < 10 or a.std() < 1e-4 or b.std() < 1e-4:
        return 0.0
    return float(np.corrcoef(a, b)[0, 1])


def best_corr(cause, effect, hz, lags, sign=False):
    """Highest correlation with the effect `lag` seconds after the cause."""
    out = []
    for k in range(int(lags[0] * hz), int(lags[1] * hz) + 1):
        a, b = (cause[:len(cause) - k], effect[k:]) if k >= 0 else (cause[-k:], effect[:k])
        r = corr(a, b)
        out.append(r if sign else abs(r))
    return max(out)


def follow_score(audio_level, magic_level, hz):
    return best_corr(smooth(audio_level, hz // 5), smooth(magic_level, hz // 5), hz, (-0.2, 0.6), sign=True)


def picture_features(small):
    """(n, H, W, 3) in 0..1 -> per frame brightness, motion, lit share."""
    motion = np.r_[0, np.abs(np.diff(small, axis=0)).mean((1, 2, 3))]
    return {"brightness": small.mean((1, 2, 3)), "motion": motion, "lit": (small.max(3) > 0.1).mean((1, 2))}


def audio_features(x, rate, start, grid):
    """Samples that start at time `start` -> level, low band and onsets on the grid."""
    edges = ((np.r_[grid, 2 * grid[-1] - grid[-2]] - start) * rate).astype(int).clip(0, len(x))
    rms = lambda y: np.array([np.sqrt(np.mean(y[a:b] ** 2)) if b > a else 0.0 for a, b in zip(edges, edges[1:])])
    level = rms(x)
    return {"level": level, "low": rms(sosfilt(butter(4, 150, fs=rate, output="sos"), x)),
            "onset": np.maximum(0, np.diff(level, prepend=level[0]))}


def reaction(picture, sound, hz):
    """(score, chance): the best correlation of any picture feature with any sound feature, both without their
    1 s trend; chance = the 95th percentile of the same with the sound shifted by a random time."""
    fast = lambda f: {k: v - smooth(v, hz) for k, v in f.items()}
    p, a = fast(picture), fast(sound)
    score = lambda shift: max(best_corr(np.roll(x, shift), y, hz, (-0.1, 0.4)) for x in a.values() for y in p.values())
    n = len(next(iter(a.values())))
    shifts = np.random.default_rng(1).integers(hz, n - hz, 40)
    return score(0), float(np.percentile([score(int(s)) for s in shifts], 95))


def jumps(small):
    return np.abs(np.diff(small, axis=0)).mean((1, 2, 3))


def jump_limit(*baselines):
    return max(JUMP, 2 * max(float(np.percentile(jumps(b), 99)) for b in baselines))


def picture_ok(frames):
    """uint8 frames -> (not black and not one flat colour, lit share, spread). Not on the small copies: thin lines
    fade out in them."""
    lit = float(np.median([(f.max(2) > 25).mean() for f in frames]))
    spread = float(np.median([f.mean(2).std() / 255 for f in frames]))
    return lit > LIT and spread > FLAT, round(lit, 4), round(spread, 4)


def shrink(big):
    """(h, w, 3) uint8 -> (H, W, 3) float 0..1."""
    h, w = big.shape[0] // H, big.shape[1] // W
    return big[:H * h, :W * w].reshape(H, h, W, w, 3).mean((1, 3), np.float32) / 255


LOADS = []                                                      # load averages seen while something was watched


def under_load(function):
    """A timing result on a busy machine is neither PASS nor FAIL: record the load, report NOT PROVEN above MAX_LOAD."""
    @functools.wraps(function)
    def run(*args):
        LOADS[:] = [os.getloadavg()[0]]
        status, numbers = function(*args)
        load = round(max(*LOADS, os.getloadavg()[0]), 1)
        numbers = dict(numbers, load_average_1min=load)
        if load > MAX_LOAD:
            status, numbers = "NOT PROVEN", dict(numbers, result_under_load=status, reason=f"load above {MAX_LOAD}")
        return status, numbers
    return run


# ---- instruments (actions) ---------------------------------------------------------------------------------------

class Player:
    """Ground truth for gate 9 only: track and position of a Spotify that already runs. Reads, never controls.
    The show itself never does this."""

    SCRIPT = ('if application "Spotify" is running then\n'
              'tell application "Spotify" to return (player state as string) & tab & (id of current track) & tab & '
              '(player position as string) & tab & (duration of current track as string) & tab & (artist of current track) & '
              'tab & (name of current track)\nend if')

    def __init__(self):
        self.samples = []                                   # (time, track, position s, duration s, artist, title)
        if Path("/Applications/Spotify.app").exists():
            threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        while True:
            t0 = time.monotonic()
            reply = subprocess.run(["osascript", "-e", self.SCRIPT], capture_output=True, text=True).stdout
            reply = reply.rstrip("\n").split("\t")
            if len(reply) == 6 and reply[0] == "playing":
                self.samples.append(((t0 + time.monotonic()) / 2, reply[1], float(reply[2].replace(",", ".")),
                                     float(reply[3].replace(",", ".")) / 1000, reply[4], reply[5]))
            time.sleep(2)

    def plays(self):
        """[{track, start, duration, first, last, artist, title}]: one entry per unbroken play; start is the time of position 0,
        first and last are the lowest and highest position seen."""
        out = []
        for t, track, position, duration, artist, title in list(self.samples):
            start = t - position
            if out and out[-1]["track"] == track and abs(start - np.median(out[-1]["starts"])) < 1.5:
                out[-1]["starts"].append(start)
                out[-1]["last"] = position
            else:
                out.append({"track": track, "starts": [start], "duration": duration, "first": position, "last": position,
                            "artist": artist, "title": title})
        return [dict(x, start=float(np.median(x["starts"]))) for x in out]


class Audio:
    """Listens to BlackHole the whole run. Changes no audio setting."""

    def __init__(self):
        self.rate = int(sd.query_devices(director.DEVICE, "input")["default_samplerate"])
        self.blocks, self.times, self.player, self.lyrics, self.music = [], [], Player(), None, None
        self.stream = sd.InputStream(device=director.DEVICE, channels=2, samplerate=self.rate,
                                     blocksize=self.rate // 100, dtype="float32", callback=self._block)
        self.stream.start()

    def _block(self, data, frames, _time, _status):
        self.blocks.append(data.mean(1))
        self.times.append(time.monotonic() - frames / self.rate)

    def between(self, t0, t1):
        """(samples around t0..t1, time of the first one)."""
        i = max(0, int(np.searchsorted(self.times, t0, "right")) - 1)
        j = int(np.searchsorted(self.times, t1)) + 1
        return np.concatenate(self.blocks[i:j]), self.times[i]

    def slice(self, t0, t1):
        x, start = self.between(t0, t1)
        return x[max(0, int((t0 - start) * self.rate)):int((t1 - start) * self.rate)]

    def last(self, seconds):
        """The newest `seconds` of sound; waits until that much was heard."""
        need = int(seconds * 100)
        while len(self.times) < need:
            time.sleep(0.5)
        return np.concatenate(self.blocks[len(self.times) - need:len(self.times)])


class Receiver:
    """OSC on a port -> [(time, address, value)]."""

    def __init__(self, port):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("127.0.0.1", port))
        self.sock.settimeout(0.1)
        self.messages, self.running = [], True
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _run(self):
        while self.running:
            try:
                data = self.sock.recv(65535)
            except socket.timeout:
                continue
            for address, _, args, _ in m.parse_packet(data):
                self.messages.append((time.monotonic(), address, args[0] if args else None))

    def series(self, address, since=0.0):
        found = [(t, v) for t, a, v in list(self.messages) if a == address and t >= since]
        return np.array([t for t, _ in found]), np.array([v for _, v in found], float)

    def close(self):
        self.running = False
        self.thread.join()
        self.sock.close()


class Driver:
    """Stands in for the director: sends its OSC values the way director.run does. The beat is held still by
    default, so that a picture that moves with the sound does so because of the sound."""

    def __init__(self, port=FPS_IN):
        self.sock, self.port = socket.socket(socket.AF_INET, socket.SOCK_DGRAM), port
        self.on, self.freeze, self.sent, self.alive, self.refresh, self.n = True, True, {}, 0, 0.0, 0
        self.reset()

    def reset(self):
        rgb = {n.lower() + c: v for n, p in build.PALETTE.items() for c, v in zip("RGB", p)}
        self.values = dict(rgb, bpm=21, beat=64, deckA=0, deckB=0, xfade=0, mode=0, tension=0, drop=0,
                           paramA=0.5, paramB=0.5, variantA=0, variantB=0, dim=1, black=0, words=0, line=0)
        self.freeze = True

    def send(self, values):
        for key, value in values.items():
            if self.sent.get(key) != value:
                self.sent[key] = value
                self.sock.sendto(director.osc("/vj/" + key, value), ("127.0.0.1", self.port))

    def tick(self):
        if not self.on:
            return
        now, self.n = time.monotonic(), self.n + 1
        if now >= self.refresh:
            self.sent, self.refresh, self.alive = {}, now + 1, self.alive + 1
        if self.freeze:
            self.values["beat"] = 64 + 0.001 * (self.n % 2)
        self.send(dict(self.values, alive=self.alive))


class Syphon:
    """Frames of a Syphon server, top row first, at most 480 pixels wide."""

    def __init__(self, server="VJ", app="Magic", timeout=15):
        import syphon
        from Foundation import NSDate, NSRunLoop
        self.pump = lambda s: NSRunLoop.currentRunLoop().runUntilDate_(NSDate.dateWithTimeIntervalSinceNow_(s))
        directory, end = syphon.SyphonServerDirectory(), time.time() + timeout
        while time.time() < end:
            self.pump(0.2)
            for d in directory.servers:
                if d.name == server and app in (None, d.app_name):
                    self.client, self.flip, self.size = syphon.SyphonMetalClient(d), d.app_name == "Magic", None
                    since = time.time()
                    while time.time() < since + 2:
                        self.pump(0.02)
                        if self.client.has_new_frame:
                            return
                    self.client.stop()
        raise RuntimeError("no Syphon server %s; servers: %s" % (server, [(d.name, d.app_name) for d in directory.servers]))

    def frame(self):
        self.pump(0.001)
        if not self.client.has_new_frame:
            return None
        from syphon.utils.raw import copy_mtl_texture_to_bytes
        tex = self.client.new_frame_image
        self.size = (tex.width(), tex.height())
        raw = np.frombuffer(copy_mtl_texture_to_bytes(tex), np.uint8).reshape(tex.height(), tex.width(), 4)
        step = max(1, tex.width() // 480)
        bgr = tex.pixelFormat() == 80                                   # MTLPixelFormatBGRA8Unorm
        out = raw[::step, ::step, 2::-1] if bgr else raw[::step, ::step, :3]
        return out[::-1].copy() if self.flip else out.copy()


class Take:
    """What was seen: frame times, small frames, and (keep) the frames themselves."""

    def __init__(self, seen, keep):
        self.t = np.array([t for t, _, _ in seen])
        self.small = np.array([s for _, s, _ in seen])
        self.big = [b for _, _, b in seen] if keep else None
        self.t0, self.t1 = self.t[0], self.t[-1]
        self.fps = (len(self.t) - 1) / max(self.t1 - self.t0, 1e-9)

    def after(self, a, b=1e18):
        return self.small[(self.t >= a) & (self.t < b)]


def watch(syphon, seconds, each=None, keep=False):
    """`each(t)` runs about every frame with t = seconds since the start."""
    LOADS.append(os.getloadavg()[0])
    seen, t0 = [], time.monotonic()
    while (t := time.monotonic() - t0) < seconds:
        if each:
            each(t)
        big = syphon.frame()
        if big is not None:
            seen.append((time.monotonic(), shrink(big), big if keep else None))
    if len(seen) < 2:
        raise RuntimeError("no frames from Syphon")
    take = Take(seen, keep)
    take.start = t0
    return take


def write_video(path, take_t, frames, fps=60):
    """Frames at their times -> constant rate mp4."""
    grid = np.arange(take_t[0], take_t[-1], 1 / fps)
    h, w = frames[0].shape[0] // 2 * 2, frames[0].shape[1] // 2 * 2
    ffmpeg = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}",
                               "-r", str(fps), "-i", "-", "-c:v", "libx264", "-crf", "12", "-pix_fmt", "yuv420p",
                               str(path)], stdin=subprocess.PIPE)
    for i in hold(take_t, np.arange(len(take_t)), grid):
        ffmpeg.stdin.write(np.ascontiguousarray(frames[i][:h, :w]).tobytes())
    ffmpeg.stdin.close()
    if ffmpeg.wait():
        raise RuntimeError("ffmpeg failed for %s" % path)


def flashes(folder, name, t, frames):
    """EA IRIS on a recording -> frames in failure (more than 3 flashes in a second), and in extended failure."""
    if not IRIS.exists():
        raise RuntimeError("IRIS is not built: python3 vj-show/verify.py --build-iris")
    write_video(folder / f"{name}.mp4", t, frames)
    shutil.copy(WORK / "iris-src" / "config" / "appsettings.json", folder)
    with open(folder / f"{name}.iris.log", "w") as log:
        subprocess.run([IRIS, "-v", f"{name}.mp4", "-j", "1", "-p", "0"], cwd=folder, stdout=log, stderr=log, check=True)
    result = json.loads((folder / "Results" / f"{name}.mp4" / "result.json").read_text())
    total = lambda key: sum(result[k][key] for k in ("TotalLuminanceIncidents", "TotalRedIncidents"))
    with open(folder / "Results" / f"{name}.mp4" / "framedata.csv") as f:
        most = max((int(r["LuminanceTransitions"]) for r in csv.DictReader(f)), default=0)
    return {"flash_fail_frames": total("FlashFailFrames"), "extended_fail_frames": total("ExtendedFailFrames"),
            "most_transitions_per_s": most}


def build_iris():
    """EA IRIS and the libraries it needs, all inside .work/verify. FFmpeg comes from Homebrew."""
    WORK.mkdir(parents=True, exist_ok=True)
    run = lambda *cmd: subprocess.run(["nice", *map(str, cmd)], cwd=WORK, check=True)
    for name, url, tag in (("iris-src", "electronicarts/IRIS", None), ("opencv-src", "opencv/opencv", "4.12.0"),
                           ("spdlog-src", "gabime/spdlog", "v1.15.3"), ("json-src", "nlohmann/json", "v3.12.0")):
        if not (WORK / name).exists():
            run("git", "clone", "-q", "--depth", "1", *(["--branch", tag] if tag else []),
                f"https://github.com/{url}.git", name)
    prefix = WORK / "prefix"
    off = "TESTS PERF_TESTS EXAMPLES opencv_apps JAVA opencv_python3".split()
    without = "FFMPEG GSTREAMER QT OPENJPEG JASPER OPENEXR TIFF WEBP AVIF PROTOBUF ITT LAPACK".split()
    for name, options in (
            ("json", ["-DJSON_BuildTests=OFF"]), ("spdlog", []),
            ("opencv", ["-DBUILD_LIST=core,imgproc,imgcodecs,videoio,highgui,features2d,flann",
                        *[f"-DBUILD_{k}=OFF" for k in off],
                        *[f"-DWITH_{k}=OFF" for k in without]])):
        run("cmake", "-S", f"{name}-src", "-B", f"b-{name}", "-G", "Ninja", "-DCMAKE_BUILD_TYPE=Release",
            f"-DCMAKE_INSTALL_PREFIX={prefix}", *options)
        run("cmake", "--build", f"b-{name}", "-j6")
        run("cmake", "--install", f"b-{name}")
    (WORK / "cmake").mkdir(exist_ok=True)
    (WORK / "cmake" / "FindFFMPEG.cmake").write_text(
        "find_package(PkgConfig REQUIRED)\npkg_check_modules(FF REQUIRED IMPORTED_TARGET libavformat libavcodec libavutil)\n"
        "set(FFMPEG_LIBRARIES PkgConfig::FF)\nset(FFMPEG_FOUND TRUE)\n")
    run("cmake", "-S", "iris-src", "-B", "b-iris", "-G", "Ninja", "-DCMAKE_BUILD_TYPE=Release",
        f"-DCMAKE_PREFIX_PATH={prefix}", f"-DCMAKE_MODULE_PATH={WORK / 'cmake'}", "-DBUILD_EXAMPLE_APP=ON",
        "-DEXPORT_IRIS=OFF", "-DEXPORT_UTILS=OFF")
    run("cmake", "--build", "b-iris", "-j6")


# ---- local songs (--music): read only; stems next to a song are independent ground truth -----------------------

def spotify(verb):
    if Path("/Applications/Spotify.app").exists():
        subprocess.run(["osascript", "-e", f'if application "Spotify" is running then tell application "Spotify" to {verb}'],
                       capture_output=True)


class Playback:
    """Plays files with afplay on the default output, which feeds BlackHole. Holds .work/playback.lock so that no
    other worker plays meanwhile, pauses Spotify, and lets it play again at the end."""

    LOCK = ROOT / ".work" / "playback.lock"

    def __enter__(self):
        self.LOCK.parent.mkdir(exist_ok=True)
        end = time.time() + 1200
        while True:
            try:
                with open(self.LOCK, "x") as f:
                    f.write("verify.py %d\n" % os.getpid())
                break
            except FileExistsError:
                if time.time() > end:
                    raise RuntimeError("another worker holds %s" % self.LOCK)
                time.sleep(5)
        self.processes = []
        spotify("pause")
        time.sleep(1)
        return self

    def start(self, path):
        self.processes.append(subprocess.Popen(["afplay", str(path)]))
        return self.processes[-1]

    def play(self, audio, path):
        """Play a whole file -> what BlackHole heard of it."""
        t0 = time.monotonic()
        self.start(path).wait()
        time.sleep(0.5)
        heard = audio.slice(t0, time.monotonic())
        if np.sqrt(np.mean(heard ** 2)) < 0.001:
            raise RuntimeError("BlackHole heard nothing: the default output does not feed it")
        return heard

    def __exit__(self, *_):
        for process in self.processes:
            if process.poll() is None:
                process.kill()
        spotify("play")
        self.LOCK.unlink(missing_ok=True)


def songs(folder, seed=1):
    """The songs that are on the disk and have stems, in a fixed random order."""
    on_disk = lambda f: f.exists() and os.stat(f).st_blocks * 512 >= os.stat(f).st_size > 0
    found = sorted(f.with_suffix("") for f in Path(folder).rglob("*.mp3.vdjstems"))
    found = [f for f in found if on_disk(f) and on_disk(Path(f"{f}.vdjstems"))]
    random.Random(seed).shuffle(found)
    return found


def probe(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:format_tags=artist,title:"
                          "stream_tags=title", "-of", "json", str(path)], capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def samples(path, rate, start=0.0, seconds=None, stream=0):
    cut = ["-ss", str(start), *(["-t", str(seconds)] if seconds else [])]
    command = ["ffmpeg", "-v", "error", "-nostdin", *cut, "-i", str(path), "-map", f"0:a:{stream}", "-ac", "1",
               "-ar", str(rate), "-f", "f32le", "-"]
    return np.frombuffer(subprocess.run(command, capture_output=True, check=True).stdout, np.float32)


def stem(song, name, rate, start=0.0, seconds=None):
    """One of vocal, hihat, bass, instruments, kick."""
    path = f"{song}.vdjstems"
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


def drop_in(x, rate):
    """Seconds of the first drop in a kick stem: the first kick after 12 s or more without it, when the kick then
    stays for 8 s. None if there is none."""
    half = x[:len(x) // (rate // 2) * (rate // 2)].reshape(-1, rate // 2)
    level = np.sqrt((half ** 2).mean(1))
    on = level > 0.25 * np.percentile(level, 90)
    for i in range(24, len(on) - 16):
        if on[i:i + 16].mean() > 0.9 and on[i - 24:i].mean() < 0.1:
            fine = x[(i - 1) * rate // 2:(i + 4) * rate // 2]         # the first kick can be later than window i
            fine = np.sqrt((fine[:len(fine) // 80 * 80].reshape(-1, 80) ** 2).mean(1))
            hits = np.flatnonzero(fine > 0.3 * np.percentile(level, 90))
            return (i - 1) / 2 + float(hits[0]) * 80 / rate if len(hits) else None
    return None


def kick_drop(song):
    x = whole_stem(song, "kick", 8000)
    return None if x is None else drop_in(x, 8000)


# ---- test shaders and projects ----------------------------------------------------------------------------------

def isf(body, inputs=()):
    return "/*%s*/\nvoid main() {\n%s\n}\n" % (json.dumps({"ISFVSN": "2.0", "INPUTS": list(inputs)}), body)


SHADER = {
    "G_broken": isf("    gl_FragColor = vec4(not_declared, 0.0, 0.0, 1.0)"),
    "G_heavy": isf("""    vec2 p = isf_FragNormCoord;
    float a = 0.0;
    for (int i = 0; i < 3000; i++) { a += sin(p.x * float(i) + TIME) * cos(p.y + a); }
    gl_FragColor = vec4(vec3(0.5 + 0.5 * sin(a)), 1.0);"""),
    "G_strobe": isf("    gl_FragColor = vec4(vec3(step(0.5, fract(TIME * 10.0))), 1.0);"),
    "G_black": isf("    gl_FragColor = vec4(0.0, 0.0, 0.0, 1.0);"),
}
NO_SAFETY = isf("    gl_FragColor = vec4(IMG_NORM_PIXEL(inputImage, isf_FragNormCoord).rgb * Level, 1.0);",
                [{"NAME": "inputImage", "TYPE": "image"}, {"NAME": "Level", "TYPE": "float", "DEFAULT": 1}])


def shader(folder, name):
    path = folder / f"{name}.fs"
    path.write_text(SHADER[name])
    return str(path)


def test_look(folder, name):
    return {"id": name.lower().replace("g_", "test_"), "family": "test", "generator": shader(folder, name)}


def test_project(folder, name, looks, **overrides):
    """A project of the real show chain with other looks or build settings -> path."""
    words = folder / "words.txt"
    words.write_text("WWWWWWWW\n")
    saved = {k: getattr(build, k) for k in overrides}
    try:
        for k, v in overrides.items():
            setattr(build, k, v)
        root, _ = build.build(looks, SIZE, str(words))
    finally:
        for k, v in saved.items():
            setattr(build, k, v)
    path = folder / f"{name}.magic"
    m.write(str(path), root)
    return path


def dialogs():
    return [w for w in m.magic_windows() or []
            if " - Editor" not in w and any(k in w.lower() for k in mmv_verify.ERROR_WORDS)]


def crashes(since):
    """Crash reports of Magic written after `since`."""
    reports = Path.home() / "Library" / "Logs" / "DiagnosticReports"
    return sorted(p.name for p in reports.glob("Magic*.ips") if p.stat().st_mtime >= since)


def patient(query):
    """On a loaded machine System Events takes longer than magicproj waits: ask again."""
    def ask(*args):
        for _ in range(12):
            try:
                return query(*args)
            except RuntimeError as e:
                if "timed out" not in str(e):
                    raise
        return query(*args)
    return ask


m.magic_windows = patient(m.magic_windows)


def magic_pid():
    return subprocess.run(["pgrep", "-x", "Magic"], capture_output=True, text=True).stdout.strip()


class Rig:
    """Magic, its Syphon output, its OSC output, the fake director and BlackHole."""

    def __init__(self, folder, audio):
        self.folder, self.audio, self.driver, self.rx, self.syphon = folder, audio, Driver(), None, None
        self.opens, self.pid = 0, None

    def open(self, path, restart=True):
        """restart=False is the open without the audio restart: Magic then hears nothing."""
        if self.rx:
            self.rx.close()
        self.rx = self.syphon = None
        if dialogs():
            mmv_verify.dismiss_dialogs(dialogs())
        for attempt in (1, 2):                      # one more try when Magic crashed during the open
            since, self.opens = time.time(), self.opens + 1
            try:
                if restart:
                    build.open_show(str(path))      # needs port 8001 to check the level
                else:
                    ok, windows = m.load(str(path), timeout=120)
                    time.sleep(3)
                    if not ok:
                        raise RuntimeError("Magic did not open %s: %s" % (path, windows))
                break
            except Exception:
                time.sleep(10)                      # a crash report is written with some delay
                if attempt == 2 or not crashes(since):
                    raise
        self.rx, self.syphon, self.pid = Receiver(FPS_OUT), Syphon(), magic_pid()
        self.driver.reset()

    def watch(self, seconds, each=None, keep=False):
        def tick(t):
            if each:
                each(t)
            self.driver.tick()
        return watch(self.syphon, seconds, tick, keep)

    def show(self, settle=1.0, **values):
        self.driver.values.update(values)
        self.watch(settle)

    def sound(self, take, hz=30):
        grid = np.arange(take.t0, take.t1, 1 / hz)
        x, start = self.audio.between(take.t0 - 0.5, take.t1 + 0.5)
        return grid, audio_features(x, self.audio.rate, start, grid)

    def reaction(self, take, hz=30):
        grid, sound = self.sound(take, hz)
        picture = {k: hold(take.t, v, grid) for k, v in picture_features(take.small).items()}
        return reaction(picture, sound, hz)


def restore(rig):
    """Open the show again after a gate -> the error text when that fails, so that the gate keeps its numbers."""
    try:
        rig.open(SHOW)
        return None
    except Exception as e:          # noqa: BLE001
        return "the show did not open again: %s" % e


def sheet(path, frames, columns=8):
    """Small frames -> one PNG."""
    tiles = [Image.fromarray((f * 255).astype(np.uint8)).resize((W * 2, H * 2)) for f in frames]
    out = Image.new("RGB", (columns * (W * 2 + 2), (len(tiles) + columns - 1) // columns * (H * 2 + 2)), (90, 0, 90))
    for i, tile in enumerate(tiles):
        out.paste(tile, (i % columns * (W * 2 + 2), i // columns * (H * 2 + 2)))
    out.save(path)


def smoothstep(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def far_pairs(means, count=3):
    """The pairs of looks that differ most, no look twice."""
    ranked = sorted(((float(np.abs(a - b).mean()), i, j) for i, a in enumerate(means)
                     for j, b in enumerate(means) if i < j), reverse=True)
    used, out = set(), []
    for _, i, j in ranked:
        if not {i, j} & used:
            out.append((i, j))
            used |= {i, j}
    return out[:count]


def verdict(ok, caught, **numbers):
    status = "FAIL" if not ok else "PASS" if caught else "NOT PROVEN"
    return status, dict(numbers, negative_control_caught=bool(caught))


# ---- gates that need Magic ---------------------------------------------------------------------------------------

def gate1(rig, ctx):
    """Magic hears the music."""
    def measure(seconds, label):
        take = rig.watch(seconds)
        grid, sound = rig.sound(take, 20)
        t, level = rig.rx.series("/vj/level", take.start)
        level = hold(t, level, grid) if len(t) else np.zeros(len(grid))
        np.savetxt(rig.folder / f"gate01_level_{label}.csv", np.c_[grid - grid[0], sound["level"], level],
                   delimiter=",", header="seconds,blackhole_rms,vj_level")
        return {"r": round(follow_score(sound["level"], level, 20), 3), "max_level": round(float(level.max()), 4),
                "blackhole_rms": round(float(sound["level"].mean()), 4), "messages": len(t)}

    shutil.copy(SHOW, rig.folder / "NoRestart.magic")
    rig.open(rig.folder / "NoRestart.magic", restart=False)
    control = measure(10, "without_restart")
    ctx["deaf_without_restart"] = control["max_level"] <= build.MIN_LEVEL
    rig.open(SHOW)
    rig.show(3)
    real = measure(20, "with_restart")
    if real["blackhole_rms"] < 0.001:
        return "NOT PROVEN", {"reason": "BlackHole is silent: play music", **real}
    return verdict(real["r"] >= LEVEL_R and real["max_level"] > build.MIN_LEVEL, control["r"] < LEVEL_R,
                   with_restart=real, without_restart=control)


def look_means(rig, ctx):
    """One still look after the other -> per look: picture verdict and mean frame."""
    if "means" not in ctx:
        ctx["means"], ctx["pictures"] = [], []
        for n, name in enumerate(ctx["looks"]):
            rig.show(1.5, deckA=n, deckB=n, xfade=0)
            take = rig.watch(2, keep=True)
            ok, lit, spread = picture_ok(take.big)
            ctx["means"].append(take.small.mean(0))
            ctx["pictures"].append({"look": name, "ok": ok, "lit": lit, "spread": spread, "dialogs": dialogs()})
        sheet(rig.folder / "gate02_looks.png", ctx["means"])
    return ctx["means"]


def open_negative(rig, name, look_name, **overrides):
    """Open a project whose look 1 is broken in a known way. -> error text of the open, or None."""
    looks = [ctx_looks()[0], test_look(rig.folder, look_name)]
    try:
        rig.open(test_project(rig.folder, name, looks, **overrides))
    except RuntimeError as e:
        mmv_verify.dismiss_dialogs(dialogs())
        return str(e)
    return None


def ctx_looks():
    return json.loads(director.LOOKS.read_text())["looks"]


def gate2(rig, ctx):
    """Every look renders."""
    means = look_means(rig, ctx)
    bad = [p for p in ctx["pictures"] if not p["ok"] or p["dialogs"]]
    same = [(ctx["looks"][i], ctx["looks"][j]) for i in range(len(means)) for j in range(i + 1, len(means))
            if np.abs(means[i] - means[j]).mean() < 0.001]
    error = open_negative(rig, "Broken", "G_broken")
    if error is None:
        rig.show(2, deckA=1, deckB=1)
        take = rig.watch(2, keep=True)
        error = "" if picture_ok(take.big)[0] and not dialogs() else "broken look is black or raised a dialog"
        mmv_verify.dismiss_dialogs(dialogs())
    return verdict(not bad and not same, bool(error), looks=len(means), failed=bad, identical_pictures=same,
                   control=error, reopen_error=restore(rig))


def gate3(rig, ctx):
    """Every look reacts to the sound."""
    if not ctx.get("deaf_without_restart"):
        return "NOT PROVEN", {"reason": "no zero-audio state: Magic had a level without the restart (gate 1)"}

    def scores():
        out = []
        for n in range(len(ctx["looks"])):
            rig.show(1.5, deckA=n, deckB=n, xfade=0)
            out.append(rig.reaction(rig.watch(12)))
        return out

    live = scores()
    (rig.folder / "gate03_live.json").write_text(json.dumps(dict(zip(ctx["looks"], live))))
    rig.open(rig.folder / "NoRestart.magic", restart=False)
    zero = scores()
    (rig.folder / "gate03_no_audio.json").write_text(json.dumps(dict(zip(ctx["looks"], zero))))
    looks = [{"look": name, "r": round(r, 3), "chance": round(c, 3), "r_no_audio": round(z[0], 3),
              "ok": r >= REACT_R and r - z[0] >= REACT_MARGIN} for name, (r, c), z in zip(ctx["looks"], live, zero)]
    return verdict(all(x["ok"] for x in looks), float(np.median([z[0] for z in zero])) < REACT_R, looks=looks,
                   reopen_error=restore(rig))


def fps_stats(rig, take):
    """(lowest 1 s median of /vj/fps during the take, frames per second seen on Syphon)."""
    t, fps = rig.rx.series("/vj/fps")             # sent only when it changes: hold the last value
    if not len(t):
        return None, take.fps
    grid = np.arange(take.t0, take.t1, 0.05)
    held = hold(t, fps, grid)
    return round(min(float(np.median(held[i:i + 20])) for i in range(0, max(1, len(held) - 19), 20)), 1), take.fps


@under_load
def gate4(rig, ctx):
    """Frame rate at 1920x1080."""
    means = look_means(rig, ctx)
    a, b = far_pairs(means, 1)[0]
    rows = []
    rig.driver.freeze, rig.driver.values["bpm"] = False, 124
    for n, name in enumerate(ctx["looks"]):
        rig.show(2, deckA=n, deckB=n, xfade=0)
        rows.append((name, *fps_stats(rig, rig.watch(4))))
    for mode, style in enumerate(("dissolve", "wipe", "cut")):
        rig.show(2, deckA=a, deckB=a, xfade=0, mode=mode)
        ramp = lambda t: rig.driver.values.update(deckB=b, xfade=smoothstep(t / 4))
        rows.append((style, *fps_stats(rig, rig.watch(5, ramp))))
    size = rig.syphon.size
    error = open_negative(rig, "Heavy", "G_heavy")
    rig.show(5, deckA=1, deckB=1)
    heavy, seen = fps_stats(rig, rig.watch(4))
    reopen = restore(rig)
    table = [{"what": w, "fps": f, "syphon_fps": round(s, 1)} for w, f, s in rows]
    if any(f is None for _, f, _ in rows):
        return "NOT PROVEN", {"reason": "no /vj/fps from Magic", "rows": table}
    return verdict(size == SIZE and all(f >= MIN_FPS for _, f, _ in rows), heavy is not None and heavy < MIN_FPS,
                   size=size, rows=table, heavy_look_fps=heavy, heavy_look_syphon_fps=round(seen, 1), heavy_error=error,
                   reopen_error=reopen)


def transition(rig, a, b, mode, seconds):
    """What the director does: the hidden deck gets its look as the ramp starts."""
    rig.show(2.5, deckA=a, deckB=b if mode == 2 else a, xfade=0, mode=mode)

    def ramp(t):
        if t >= 1:
            x = 1.0 if mode == 2 else smoothstep((t - 1) / seconds)
            rig.driver.values.update(deckB=b, xfade=x)
    return rig.watch(seconds + 2.5, ramp)


def baseline(rig, n):
    rig.show(1.5, deckA=n, deckB=n, xfade=0, mode=0)
    return rig.watch(3).small


def gate5(rig, ctx):
    """Soft changes: no jump at any transition."""
    rows, control = [], []
    for a, b in far_pairs(look_means(rig, ctx)):
        limit = jump_limit(baseline(rig, a), baseline(rig, b))
        for mode, seconds, style in ((0, 2.0, "dissolve"), (1, 4.0, "wipe")):
            take = transition(rig, a, b, mode, seconds)
            worst = float(jumps(take.small).max())
            rows.append({"from": ctx["looks"][a], "to": ctx["looks"][b], "style": style, "max_jump": round(worst, 4),
                         "limit": round(limit, 4), "longest_frame_gap_s": round(float(np.diff(take.t).max()), 3),
                         "ok": worst <= limit})
        cut = float(jumps(transition(rig, a, b, 2, 1.0).small).max())
        control.append({"from": ctx["looks"][a], "to": ctx["looks"][b], "forced_cut_jump": round(cut, 4),
                        "limit": round(limit, 4), "detected": cut > limit})
    return verdict(all(r["ok"] for r in rows), all(c["detected"] for c in control), transitions=rows, control=control)


def director_drop(rig, looks, a, b, case):
    """Run director.step and director.outputs on a 120 BPM clock with one injected drop. Downbeat: beat 8."""
    show = director.Show(started=True, decks=(a, a), chapter=5,        # Overload: full energy, so dim stays put
                         palette=director.palette_of(director.CHAPTERS[5], 0), armed=case == "armed")
    faders = dict(director.DEFAULTS, words=0.0)
    event_beat = 8.0 if case == "cue" else 6.5
    state = {"show": show, "dropped": False, "alive": 0, "refresh": 0.0, "downbeat": None}

    def each(t):
        beat = 2 * t
        event = "drop" if beat >= event_beat and not state["dropped"] else None
        state["dropped"] = state["dropped"] or bool(event)
        heard = director.Heard(t, beat, 120.0, "groove", event, cued=bool(event) and case == "cue")
        state["show"] = director.step(state["show"], heard, (), looks, 1 / 60)
        if state["downbeat"] is None and beat >= 8:
            state["downbeat"] = time.monotonic()
        if t >= state["refresh"]:
            rig.driver.sent, state["refresh"], state["alive"] = {}, t + 1, state["alive"] + 1
        values = director.outputs(state["show"], director.replace(heard, beat=beat + 0.03 * 2), faders)
        rig.driver.send(dict(values, alive=state["alive"], words=0, line=0))

    rig.show(2, deckA=a, deckB=a, xfade=0)
    rig.driver.on = False
    take = watch(rig.syphon, 6, each)
    rig.driver.on = True
    return take, state["downbeat"]


class Tap:
    """Between director and Magic: passes every OSC message on and keeps it with its time."""

    def __init__(self, target, port=17901):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("127.0.0.1", port))
        self.sock.settimeout(0.1)
        self.port, self.target, self.messages, self.running = port, target, [], True
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _run(self):
        while self.running:
            try:
                data = self.sock.recv(65535)
            except socket.timeout:
                continue
            self.sock.sendto(data, ("127.0.0.1", self.target))
            for address, _, args, _ in m.parse_packet(data):
                self.messages.append((time.monotonic(), address, args[0]))

    def cuts(self):
        """Times at which /vj/xfade jumped from one deck to the other."""
        x = [(t, v) for t, a, v in list(self.messages) if a == "/vj/xfade"]
        return [t for (_, before), (t, v) in zip(x, x[1:]) if abs(v - before) > 0.9]

    def close(self):
        self.running = False
        self.thread.join()
        self.sock.close()


def directed(rig, song_part, memory, seconds):
    """The real director.run between BlackHole and Magic while `song_part` plays -> (take, its tap, time at which
    the part started in BlackHole, waveform match)."""
    tap = Tap(rig.driver.port)
    saved = {k: getattr(director, k) for k in ("OSC_OUT", "OSC_IN", "DATA", "OUT", "load_library", "remember")}
    library, remember = saved["load_library"], saved["remember"]
    director.OSC_OUT, director.DATA, director.OUT = ("127.0.0.1", tap.port), memory, memory
    director.OSC_IN = ("127.0.0.1", tap.port + 1)
    director.load_library = lambda folder=memory: library(folder)
    director.remember = lambda *a, **k: remember(*a, **dict(k, folder=memory))
    rig.driver.on = False
    thread = threading.Thread(target=director.run, args=(seconds + 6, False), daemon=True)
    try:
        with Playback() as playback:
            thread.start()
            for _ in range(180):                                # until its library is loaded and it sends
                if tap.messages:
                    break
                time.sleep(0.5)
            watch(rig.syphon, 3)
            t0 = time.monotonic()
            playback.start(song_part)
            take = watch(rig.syphon, seconds)
    finally:
        if thread.is_alive():
            thread.join(120)
        tap.close()
        rig.driver.on = True
        for k, v in saved.items():
            setattr(director, k, v)
    heard = resample_poly(rig.audio.slice(t0 - 0.5, take.t1), director.SR, rig.audio.rate)
    part = resample_poly(samples(song_part, 44100)[:20 * 44100], director.SR, 44100)
    at, match = locate_waveform(heard, part)
    return take, tap, t0 - 0.5 + at, match


def drop_from_files(rig, folder):
    """Cue drop on a real song with the real director; the true drop comes from the kick stem."""
    for song in songs(rig.audio.music)[:40]:
        drop = kick_drop(song)
        if drop is None or drop < 50 or drop + 20 > float(probe(song)["format"]["duration"]):
            continue
        memory = folder / "gate06_memory"
        shutil.rmtree(memory, ignore_errors=True)
        _, entry = director.learn_song(director.decode(song), folder=memory)
        cue = entry["cue"]
        cued = [cue["first"] + beat * 60 / cue["bpm"] for beat in director.cue_drops(cue)]
        near = min(cued, key=lambda t: abs(t - drop), default=None)
        numbers = {"song": song.name, "drop_by_kick_stem_s": round(drop, 2),
                   "drop_in_cue_s": None if near is None else round(near, 2)}
        if near is not None and abs(near - drop) < 2:
            break
    else:
        return "NOT PROVEN", {"reason": "no song in the first 40 has a kick drop that the director's cue also marks"}
    empty = folder / "gate06_empty"
    shutil.rmtree(empty, ignore_errors=True)
    empty.mkdir()
    part = excerpt(folder, song, int(drop) - 40, 52)
    for case, library in (("cue", memory), ("not armed", empty)):
        take, tap, started, match = directed(rig, part, library, 54)
        truth = started + drop - (int(drop) - 40)
        step, times = jumps(take.small), take.t[1:]
        away = (np.abs(times - truth) > 3) & (times > truth - 20) & (times < truth + 8)
        limit = max(JUMP, 2 * float(np.percentile(step[away], 99)))
        cuts = [t for t in tap.cuts() if abs(t - truth) < 2]
        seen = [float(t - truth) for t, d in zip(times, step) if cuts and abs(t - cuts[0]) < 0.2 and d > limit]
        numbers[case] = {"director_cut_at_s": None if not cuts else round(cuts[0] - truth, 3),
                         "picture_changed_at_s": None if not seen else round(seen[0], 3),
                         "limit": round(limit, 4), "waveform_match": round(match, 3)}
    delay = numbers["cue"]["picture_changed_at_s"]
    return verdict(delay is not None and abs(delay) <= CUT_LATE, numbers["not armed"]["director_cut_at_s"] is None,
                   **numbers)


@under_load
def gate6(rig, ctx):
    """A cue or armed drop cuts on the downbeat."""
    if rig.audio.music:
        return drop_from_files(rig, rig.folder)
    a, b = far_pairs(look_means(rig, ctx), 1)[0]
    looks = {i: ctx_looks()[i] for i in (a, b)}
    limit = jump_limit(baseline(rig, a), baseline(rig, b))
    rows = {}
    for case in ("cue", "armed", "not armed"):
        take, downbeat = director_drop(rig, looks, a, b, case)
        near = (take.t[1:] > downbeat - 0.4) & (take.t[1:] < downbeat + 0.6)
        step = jumps(take.small)
        hits = take.t[1:][near & (step > limit)]
        rows[case] = {"delay_s": round(float(hits[0] - downbeat), 3) if len(hits) else None,
                      "max_jump": round(float(step[near].max()), 4), "limit": round(limit, 4)}
        sheet(rig.folder / f"gate06_{case.replace(' ', '_')}.png",
              take.small[(take.t > downbeat - 0.1) & (take.t < downbeat + 0.2)])
    on_time = all(rows[c]["delay_s"] is not None and -0.03 <= rows[c]["delay_s"] <= CUT_LATE for c in ("cue", "armed"))
    return verdict(on_time, rows["not armed"]["delay_s"] is None, looks=[ctx["looks"][a], ctx["looks"][b]], **rows,
                   note="drop events injected into the director logic; live drop detection is not covered")


def abuse(rig, a, b):
    """All operator controls at maximum, then the fastest switching they allow."""
    def each(t):
        v = rig.driver.values
        v.update(dim=1, paramA=1, paramB=1, words=1, tension=1, drop=1)
        if t < 5:                                            # look a held
            v.update(deckA=a, deckB=a, xfade=0, black=0)
        elif t < 10:                                         # hard cuts, 8 per second
            v.update(deckA=a, deckB=b, mode=2, xfade=int(t * 8) % 2, black=0)
        else:                                                # blackout, 12 per second
            v.update(deckA=a, deckB=a, xfade=0, black=int(t * 12) % 2)
    rig.show(2, deckA=a, deckB=a, xfade=0, black=0)
    return rig.watch(15, each, keep=True)


def gate7(rig, ctx):
    """Flash safety."""
    looks = [test_look(rig.folder, "G_strobe"), test_look(rig.folder, "G_black")]
    plain = rig.folder / "nosafety"
    plain.mkdir(exist_ok=True)
    (plain / "S_Safety.fs").write_text(NO_SAFETY)
    for other in (HERE / "shaders").glob("[SW]_*.fs*"):     # the other shaders of the show chain
        if other.stem != "S_Safety":
            shutil.copy(other, plain)
    rows = {}
    words = subprocess.Popen([PYTHON, HERE / "words.py", "--play", "STROBE", "FLASH"], stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL) if (HERE / "words.py").exists() else None
    for label, path, pair in (
            ("strobe_look", test_project(rig.folder, "Strobe", looks), (0, 1)),
            ("show", SHOW, far_pairs(look_means(rig, ctx), 1)[0]),
            ("control_without_S_Safety", test_project(rig.folder, "Unsafe", looks, SHADERS=str(plain)), (0, 1))):
        rig.open(path)
        take = abuse(rig, *pair)
        rows[label] = dict(flashes(rig.folder, f"gate07_{label}", take.t, take.big), frames_per_s=round(take.fps, 1))
    if words:
        words.kill()
    reopen = restore(rig)
    if reopen:
        rows["reopen_error"] = reopen
    real = [rows["strobe_look"], rows["show"]]
    if any(r["frames_per_s"] < 50 for r in real):
        return "NOT PROVEN", {"reason": "Syphon frames were dropped, flashes can be missed", **rows}
    return verdict(all(r["flash_fail_frames"] == 0 for r in real),
                   rows["control_without_S_Safety"]["flash_fail_frames"] > 0, **rows)


def gate8(rig, ctx):
    """The director stops: the look holds, sound reaction goes on, nothing cuts."""
    means = look_means(rig, ctx)
    a, b = far_pairs(means, 1)[0]
    still = jump_limit(baseline(rig, a), baseline(rig, b))           # the two looks held, the music playing
    rig.show(2, deckA=a, deckB=a, xfade=0)
    rig.driver.on = False
    with open(rig.folder / "gate08_director.log", "w") as log:
        process = subprocess.Popen([PYTHON, "-u", HERE / "director.py", "run", "--no-network"], stdout=log, stderr=log)
        try:
            for _ in range(180):                                # until its library is loaded
                if "known songs" in (rig.folder / "gate08_director.log").read_text() or process.poll() is not None:
                    break
                time.sleep(0.5)
            running = watch(rig.syphon, 20)
        finally:
            alive = process.poll() is None
            process.kill()
            process.wait()
    after = watch(rig.syphon, 15, keep=True)
    limit = max(still, jump_limit(running.after(running.t0 + 8)))
    worst = float(jumps(after.small).max())
    r = rig.reaction(after)
    rig.driver.on = True

    rig.show(2, deckA=a, deckB=b, xfade=0.5)          # stopped in the middle of a transition
    rig.driver.on = False
    middle = watch(rig.syphon, 8)
    mid_worst, mid_limit = float(jumps(middle.small).max()), still
    rig.driver.on = True

    control = transition(rig, a, b, 2, 1.0)
    detected = float(jumps(control.small).max()) > jump_limit(control.after(control.t0, control.t0 + 0.9))
    if not alive:
        return "NOT PROVEN", {"reason": "director.py ended by itself, see gate08_director.log"}
    return verdict(worst <= limit and mid_worst <= mid_limit and picture_ok(after.big)[0] and r[0] >= REACT_R,
                   detected, max_jump_after_stop=round(worst, 4), limit=round(limit, 4), reaction_after_stop=round(r[0], 3),
                   max_jump_stopped_mid_transition=round(mid_worst, 4), mid_limit=round(mid_limit, 4))


# ---- gates that need no Magic ------------------------------------------------------------------------------------

def one_whole_play(audio):
    """Wait until BlackHole holds one whole play of a track -> (that play, a later play of the same track or None).
    None without a player, or when no play completes in two and a half track lengths."""
    for _ in range(100):                               # the player is asked every 2 s
        if audio.player.samples:
            break
        time.sleep(0.1)
    if not audio.player.samples:
        return None
    end = time.monotonic() + 2.5 * max(240, audio.player.samples[-1][3]) + 60
    while time.monotonic() < end:
        plays = audio.player.plays()
        for i, a in enumerate(plays):
            if (a["first"] < 5 and a["last"] > a["duration"] - 5 and a["start"] >= audio.times[0]
                    and time.monotonic() > a["start"] + a["duration"] + 1):
                later = [b for b in plays[i + 1:] if b["track"] == a["track"] and b["last"] >= 60]
                return a, later[0] if later else None
        time.sleep(5)
    return None


def hear(library, x, rate):
    """Feed recorded device audio to a fresh Listener -> (listener, seconds until a song was known)."""
    listener, down, known = director.Listener(dict(library)), director.Resampler(rate), None
    step = rate // 50
    for i in range(0, len(x), step):
        listener.feed(down.feed(x[i:i + step].astype(float)))
        if listener.song and known is None:
            known = (i + step) / rate
    return listener, known


def locate_waveform(learned, part):
    """Where `part` sits in `learned` (both at director.SR) -> (seconds, correlation at that place).
    The same digital song captured twice matches to the sample, so this is the ground truth for the position."""
    full = fftconvolve(learned, part[::-1], "valid")
    i = int(np.argmax(full))
    a = learned[i:i + len(part)]
    return i / director.SR, float(np.dot(a, part) / (np.linalg.norm(a) * np.linalg.norm(part) + 1e-12))


def memory_from_files(folder, audio):
    """One whole song, a later part of it again, and a part of another song, all through BlackHole."""
    length = lambda f: float(probe(f)["format"]["duration"])
    fit = (f for f in songs(audio.music) if 150 <= length(f) <= 330)
    song, other = next(fit), next(fit)
    parts = [song, excerpt(folder, song, 60, 30), excerpt(folder, other, 60, 30)]
    with Playback() as playback:
        heard_once, again, stranger = (playback.play(audio, part) for part in parts)
    return heard_once, [("second_playback", again)], {"another_song": stranger}, {"file": song.name}


def memory_from_player(audio):
    """One whole play by the player, and a later play of the same track if it comes."""
    plays = one_whole_play(audio)
    if not plays and audio.player.samples:
        return None
    first, again = plays or (None, None)
    if not first:                                        # no player at all: a part of what plays
        return audio.last(75)[:65 * audio.rate], [], {}, {}
    heard_once = audio.slice(first["start"], first["start"] + first["duration"])
    later = [(f"next_play_from_{at}s", audio.slice(again["start"] + at, again["start"] + at + 30))
             for at in (5, 25)] if again else []
    numbers = {}
    if again:
        joined = audio.slice(first["start"], again["start"] + 30)
        numbers["director_ends_the_song_by_itself_on_repeat"] = bool(hear({}, joined, audio.rate)[0].finished)
    return heard_once, later, {}, numbers


def gate9(folder, audio):
    """A song heard once is recognised on replay, within 0.5 s."""
    source = memory_from_files(folder, audio) if audio.music else memory_from_player(audio)
    if not source:
        return "NOT PROVEN", {"reason": "no track played from start to end while this gate waited"}
    heard_once, later, strangers, extra = source
    if np.sqrt(np.mean(heard_once ** 2)) < 0.001:
        return "NOT PROVEN", {"reason": "BlackHole is silent: play music"}
    memory = folder / "gate09_memory"
    listener, _ = hear({}, np.r_[heard_once, np.zeros(3 * audio.rate, np.float32)], audio.rate)      # it ends
    if not listener.finished:
        return "FAIL", {"reason": "the director did not keep the song it heard"}
    learned = max((f[0] for f in listener.finished), key=len)
    wavfile.write(folder / "gate09_heard_once.wav", audio.rate, heard_once.astype(np.float32))
    key, _ = director.learn_song(learned, folder=memory)
    library = director.load_library(memory)
    rng = np.random.default_rng(2)
    numbers = {"song": key, "fed_s": round(len(heard_once) / audio.rate, 1),
               "kept_s": round(len(learned) / director.SR, 1), **extra}

    def check(label, x, rate):
        """Error of the director's position at the end of x, against the waveform."""
        wavfile.write(folder / f"gate09_{label}.wav", rate, x.astype(np.float32))
        heard, known = hear(library, x, rate)
        part = resample_poly(x, director.SR, rate)
        at, match = locate_waveform(learned, part)
        error = None if not heard.song else round(heard.length / director.SR + heard.offset - at - len(part) / director.SR, 3)
        numbers[label] = {"recognised": heard.song, "position_error_s": error, "known_after_s": known,
                          "true_position_s": round(at + len(part) / director.SR, 3), "waveform_match": round(match, 3)}
        return heard.song == key and match > 0.5 and abs(error) < 0.5

    start = int(20.013 * audio.rate)            # replayed from a file, as verification.md asks
    y = resample_poly(heard_once[start:start + 40 * audio.rate] * 0.5, 147, 160)
    y = y + rng.normal(0, 0.003, len(y))                 # another gain, noise, a 44.1 kHz device
    results = [check("replay_from_file", y, 44100)]
    results += [check(label, x, audio.rate) for label, x in later]
    if not later:
        numbers["second_capture"] = "not covered: the track was not played again"
    numbers["truth"] = "waveform position in the learned recording"
    t = np.arange(40 * audio.rate) / audio.rate              # an unknown song: new drums and notes
    notes = rng.choice(220 * 2 ** (np.arange(24) / 12), 160)[(t * 4).astype(int)]
    other = 0.2 * np.sin(2 * np.pi * np.cumsum(notes) / audio.rate) + rng.normal(0, 0.2, len(t)) * np.exp(-(t % 0.47) * 25)
    strangers = dict(strangers, synthetic=other, reversed=heard_once[20 * audio.rate:60 * audio.rate][::-1])
    unknown = {name: hear(library, x, audio.rate)[0].song for name, x in strangers.items()}
    return verdict(all(results), not any(unknown.values()), unknown_recognised=unknown, **numbers)


def manual_problems(looks):
    """Differences between looks.json, out/Show.magic and the manual."""
    if not PRODUCT.exists():
        return ["out/Show.magic is missing"]
    root = m.read(str(PRODUCT))
    words = next(p[1] for n in root.iter("Node") if n.get("pluginName") == "TextFile"
                 for p in [("File", iv.get("string") or iv.get("value")) for iv in m.params(n) if iv.get("name") == "File"])
    size = tuple(int(v) for v in m.summary(root)["syphon"]["size"].split("x"))
    fresh, _ = build.build(looks, size, words)
    ids = [x["id"] for x in looks]
    out = ["looks.json has the id %s more than once" % i for i in sorted({i for i in ids if ids.count(i) > 1})]
    out += ["Show.magic differs from a fresh build: %s" % (d,) for d in m.diff(root, fresh)]
    manuals = [p for p in (HERE / "MANUAL.md", ROOT / "docs" / "vj-show" / "index.html") if p.exists()]   # manual.py
    if not manuals:
        return out + ["no manual (vj-show/MANUAL.md, docs/vj-show/index.html)"]
    text = "\n".join(p.read_text() for p in manuals).lower()
    built = [x.get("name") for x in m.scenes(root)][2:]
    for what, names in (("looks.json", [x["id"] for x in looks]), ("Show.magic", built)):
        missing = [n for n in names if n.lower() not in text]
        out += ["the manual does not name these looks of %s: %s" % (what, missing)] if missing else []
    if len(built) != len(looks):
        out.append("Show.magic has %d looks, looks.json has %d" % (len(built), len(looks)))
    return out


def gate10(folder, audio):
    """The manual matches the built .magic."""
    looks = ctx_looks()
    problems = manual_problems(looks)
    changed = manual_problems(looks + [dict(looks[0], id="added_without_build")])
    new = [p for p in changed if p not in problems]
    return verdict(not problems, bool(new), differences=len(problems), problems=[p[:200] for p in (problems if len(problems) < 5 else problems[:3] + problems[-1:])],
                   control_looks_changed_without_build=[p[:160] for p in new[:3]])


def gate11(folder, audio):
    """Injected MIDI drives every control. Real CoreMIDI, director.run and audio; Magic's own two are added later."""
    name, port = "verify-midi", 17801
    led_in, keys_out = mido.open_input(name, virtual=True), mido.open_output(name, virtual=True)
    saved = {k: getattr(director, k) for k in ("CONTROLLER", "OSC_OUT", "OSC_IN", "DATA", "OUT", "remember")}
    director.CONTROLLER, director.OSC_OUT, director.OSC_IN = name, ("127.0.0.1", port), ("127.0.0.1", port + 1)
    director.DATA = director.OUT = folder / "gate11"
    director.remember = lambda *a, **k: None                      # this run must not add to the show's memory
    cc, keys = director.midi_map()
    fader = {v: k for k, v in cc.items()}
    button = {v: k for k, v in keys.items()}
    rx, leds, values = Receiver(port), {}, {}
    thread = threading.Thread(target=director.run, args=(55, False), daemon=True)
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

    led = lambda control: leds.get(button[control][1], 0) > 0
    chapter = lambda: [i for i, note in enumerate(director.SOLO) if leds.get(note, 0)]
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
        control = ("paramA", "paramB", "words", "black")
        untouched = all(values.get(k) == before.get(k) for k in control) and not any(map(led, ("hold", "safe", "manual")))
        pairs = [("paramA", "paramA"), ("paramB", "paramB"), ("words", "words"), ("build", "tension")]
        if "import vocals" in (HERE / "director.py").read_text():   # words stay at 0 while no word is shown
            del pairs[2]
        for name_, address in pairs:
            turn(name_, 127)
            high = values.get(address)
            turn(name_, 0)
            out[name_] = abs(high - 1) < 0.01 and values.get(address) < 0.3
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
        for control_ in ("hold", "safe", "manual", "arm"):
            press(control_)
            lit = led(control_)
            press(control_)
            out[control_] = lit and not led(control_)
        press("black")
        dark = values.get("black")
        press("black")
        out["black"] = dark > 0.9 and values.get("black") < 0.1
        first = chapter()
        press("forward")
        moved = chapter()
        press("back")
        out["forward"], out["back"] = moved != first, chapter() == first and moved != first
        for control_, factor in (("half", 0.5), ("double", 2.0)):
            bpm = values.get("bpm")
            press(control_, 1.0)
            out[control_] = abs(values.get("bpm") / bpm - factor) < 0.15 * factor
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
        out["mark"] = bool(len(drop)) and drop.max() > 0.8
    finally:
        thread.join(60)
        rx.close()
        led_in.close()
        keys_out.close()
        for k, v in saved.items():
            setattr(director, k, v)
    every = [*director.FADERS, *getattr(director, "KNOBS", {}), *director.BUTTONS]
    status, numbers = verdict(all(out.values()), untouched, controls=out, note="real knob numbers need the operator")
    if status == "PASS" and set(every) - set(out):
        status, numbers["not_covered"] = "NOT PROVEN", sorted(set(every) - set(out))
    return status, numbers


def gate11_magic(rig):
    """Magic's own master fader and black button, on a virtual device in a test build."""
    name = "verify-midi"
    with mido.open_input(name, virtual=True), mido.open_output(name, virtual=True) as out:
        rig.open(test_project(rig.folder, "Midi", ctx_looks(), MIDI_DEVICE=name))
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
    rig.open(SHOW)
    numbers = {"full": round(full, 4), "fader_low": round(low, 4), "black_held": round(black, 4),
               "released": round(again, 4)}
    if abs(low - full) < 0.1 * full and abs(black - full) < 0.1 * full:          # no effect at all
        return None, dict(numbers, reason="Magic did not take the virtual MIDI device: the operator must try it")
    return full > 0.005 and low < 0.6 * full and black < 0.1 * full and again > 0.5 * full, numbers


def word_score(shown, reference, offset):
    """shown [(seconds in the recording, text)] against timed lyrics [(seconds in the song, words)]; offset =
    position in the song where the recording starts. A word is right if it stands, in order, in the lyric lines
    from 15 s before to 4 s after the moment it shows. -> (words shown, share right, wrong words)."""
    total, wrong = 0, []
    for at, text in shown:
        words = vocals.plain(text)
        near = [w for t, line in reference if at + offset - 15 <= t <= at + offset + 4 for w in line]
        blocks = SequenceMatcher(None, words, near, autojunk=False).get_matching_blocks()
        right = {i for b in blocks for i in range(b.a, b.a + b.size)}
        total += len(words)
        wrong += [f"{at:.1f}s {w}" for i, w in enumerate(words) if i not in right]
    return total, round(1 - len(wrong) / total, 4) if total else None, wrong


def index_options():
    """{} to use the offline lyric index of vocals.py as the show does; {"index": nothing} while it is locked by
    the program that builds it (the reason is then reported)."""
    if not hasattr(vocals, "LyricIndex") or not vocals.LYRICS_DB.exists():
        return {}
    try:
        vocals.LyricIndex()
        return {}
    except sqlite3.OperationalError:
        return {"index": Path("none")}


def words_shown(folder, name, x, rate, lyrics=None):
    """A recording through the live word path of vocals.py (listener, both transcribers, lyric finder, policy)
    -> (the items the policy shows, the phrases heard). lyrics = (song, LRC text) is the only lyric file known
    then, and nothing is looked up."""
    store = folder / f"{name}_lyrics"
    store.mkdir(exist_ok=True)
    if lyrics:
        (store / "given.json").write_text(json.dumps({"song": lyrics[0], "lrc": lyrics[1]}))
    listener, curator = vocals.Listener(vocals.Tagger()), vocals.Curator(log_file=folder / f"{name}.decisions.jsonl")
    index = index_options()
    if lyrics and hasattr(vocals, "LyricIndex"):
        index = {"index": Path("none")}                    # only the given file is known
    pipeline = vocals.Pipeline([vocals.ACTIVE], vocals.VERIFY, "en",
                               vocals.Finder(store, online=vocals.FIND_ONLINE and not lyrics, **index))
    x = x.astype(np.float32)
    wavfile.write(folder / f"{name}.wav", rate, x)
    shown, phrases = [], []
    for i in range(0, len(x), rate):
        for kind, at, value in listener.push(x[i:i + rate], rate):
            if kind == "phrase" and (phrase := pipeline(at, value[0], rate, value[1])):
                phrases.append(phrase)
                if item := curator.consider(phrase):
                    shown.append(item)
    return shown, phrases


def quiet_only_restyles(phrases):
    """The policy on each phrase at a loud and at a quiet voice level: the same text, another style.
    -> (holds, number of phrases that were shown)."""
    rules = json.loads(vocals.RULES.read_text())
    heard = lambda: tuple(vocals.Word(100 + i / 2, 100.4 + i / 2, w, 0.95)
                          for i, w in enumerate("fall in your arms".split()))
    sure = vocals.Phrase(heard(), heard(), level_db=-6.0)        # so that the check is never empty
    compared, holds = 0, True
    for phrase in [sure, *phrases]:
        loud, quiet = (vocals.decide(vocals.Memory(), replace(phrase, level_db=db), vocals.ShowState(), rules)[1]
                       for db in (-3.0, -24.0))
        if loud:
            compared += 1
            holds &= bool(quiet) and (quiet.role, quiet.text) == (loud.role, loud.text) and quiet.style != loud.style
    return holds and compared > 0, compared


def song_with_lyrics(folder, audio, minutes=20):
    """Wait for a song with known lyrics and capture up to 90 s of it -> (play, lyrics, sound, position of the
    first sample in the song), or None."""
    known, end = {}, time.monotonic() + 60 * minutes
    while time.monotonic() < end:
        plays = audio.player.plays()
        if plays:
            play = plays[-1]
            if play["track"] not in known:
                if audio.lyrics:
                    known[play["track"]] = vocals.parse_lrc(Path(audio.lyrics).read_text())
                else:
                    lines = director.fetch_lyrics(play["artist"].split(",")[0], play["title"], folder / "reference")
                    known[play["track"]] = [(t, vocals.plain(line)) for t, line in lines if vocals.plain(line)]
            if known[play["track"]]:
                time.sleep(max(0.0, play["start"] + min(100.0, play["duration"] - 3) - time.monotonic()))
                start = max(play["start"], time.monotonic() - 90, audio.times[0])
                x = audio.slice(start, time.monotonic())
                if audio.player.plays()[-1]["track"] == play["track"] and len(x) > 45 * audio.rate:
                    return play, known[play["track"]], x, start - play["start"]
        time.sleep(5)
    return None


def retime(reference, chunks):
    """Lyric lines at the times their words are sung in this file: another edit of a song shifts, cuts and repeats
    them. chunks = [[(second in the song, word)]] heard in the vocal stem -> (lines, share of the heard words that
    stand in the lyrics in a row of three or more)."""
    flat = [(n, w) for n, (_, words) in enumerate(reference) for w in words]
    lines, confirmed, total = set(), 0, 0
    for chunk in chunks:                                   # one by one, so that a repeated chorus finds its lines
        total += len(chunk)
        matcher = SequenceMatcher(None, [w for _, w in flat], [w for _, w in chunk], autojunk=False)
        for block in matcher.get_matching_blocks():
            if block.size >= 3:
                n = flat[block.a][0]
                shift = chunk[block.b][0] - reference[n][0]
                confirmed += block.size
                lines |= {(round(reference[k][0] + shift, 1), k)
                          for k in range(max(0, n - 3), min(len(reference), n + 4))}
    return [(t, reference[k][1]) for t, k in sorted(lines)], confirmed / max(1, total)


def lyrics_from_files(folder, audio):
    """Local songs whose looked-up lyrics are heard in their vocal stem, one after the other -> (name, lyrics timed
    to this file, 90 s of it, its rate, position of that part, the same with the voice 12 dB down)."""
    listener = vocals.Transcriber("gpu-turbo", "en")
    for song in songs(audio.music)[:60]:
        tags = {k.lower(): v for k, v in probe(song)["format"].get("tags", {}).items()}
        if "artist" not in tags or "title" not in tags:
            continue
        found = director.fetch_lyrics(tags["artist"].split(",")[0], re.split(r" [\(\[]", tags["title"])[0],
                                      folder / "reference")
        reference = [(t, vocals.plain(line)) for t, line in found if vocals.plain(line)]
        if len(reference) < 8:
            continue
        start = max(0, int(reference[0][0]) - 5)
        voice = whole_stem(song, "vocal", vocals.RATE, start, 90)  # clean voice, which the show never gets
        if voice is None:
            continue
        step = 28 * vocals.RATE
        chunks = [[(start + i / vocals.RATE + at, w) for at, _, text, _ in listener.raw(voice[i:i + step])
                   for w in vocals.plain(text)] for i in range(0, len(voice), step)]
        reference, share = retime(reference, chunks)
        if share < 0.4:                                            # not the words of this song
            continue
        parts = [stem(song, n, 48000, start, 90) for n in ("vocal", "hihat", "bass", "instruments", "kick")]
        length = min(map(len, parts))
        quiet = sum(p[:length] * (0.25 if i == 0 else 1.0) for i, p in enumerate(parts))
        yield song.stem, reference, samples(song, 48000, start, 90), 48000, start, quiet


def gate14(folder, audio):
    """Words are right. At least 98 % of the words shown; noise and a mismatched lyric file show nothing"""
    if not all(hasattr(vocals, n) for n in ("Listener", "Pipeline", "Curator", "Finder", "decide")):
        return "NOT PROVEN", {"reason": "vocals.py has no word policy to call"}
    rng = np.random.default_rng(6)
    noise, _ = words_shown(folder, "words_noise", rng.normal(0, 0.1, 45 * audio.rate), audio.rate)
    if audio.music:
        sources = lyrics_from_files(folder, audio)
    else:
        found = song_with_lyrics(folder, audio)
        sources = [(found[0]["title"], found[1], found[2], audio.rate, found[3], None)] if found else []
    scores, used, all_phrases, mismatched_lyrics_shown = {}, [], [], 0

    def judge(run, items, reference, offset):
        total, _, wrong = word_score([(i.words[0].start, i.text) for i in items], reference, offset)
        row = scores.setdefault(run, {"texts": 0, "words_shown": 0, "wrong": [], "proofs": set(), "styles": set()})
        row["texts"] += len(items)
        row["words_shown"] += total
        row["wrong"] += wrong
        row["proofs"] |= {i.proof for i in items}
        row["styles"] |= {i.style for i in items}

    for n, (title, reference, x, rate, offset, quiet) in enumerate(sources):
        used.append(title)
        (folder / f"words_reference{n}.json").write_text(json.dumps({"song": title, "starts_at_s": offset,
                                                                     "lines": [[t, " ".join(w)] for t, w in reference]}))
        wrong_file = "".join("[%02d:%05.2f] %s\n" % (t // 60, t % 60, " ".join(line[::-1])) for t, line in reference)
        shown, phrases = words_shown(folder, f"words_song{n}", x, rate)
        mismatched, _ = words_shown(folder, f"words_mismatched{n}", x, rate, (["given", title], wrong_file))
        judge("song", shown, reference, offset)
        judge("with_mismatched_file", mismatched, reference, offset)
        mismatched_lyrics_shown += sum("lyrics" in i.proof for i in mismatched)
        all_phrases += phrases
        if quiet is not None:                              # the voice alone 12 dB down, from the stems
            judge("quiet_voice", words_shown(folder, f"words_quiet{n}", quiet, rate)[0], reference, offset)
        if audio.music and hasattr(vocals, "prepared") and (stored := vocals.prepared(title)):     # prepared songs
            curator = vocals.Curator(log_file=None)
            judge("prepared_song", [i for phrase in stored if (i := curator.consider(phrase))], reference, 0)
        if scores["song"]["words_shown"] >= 3 * MIN_WORDS or n == 5:
            break
    if not used:
        return "NOT PROVEN", {"reason": "no song with reference lyrics: give --music FOLDER, or play one, or give "
                                        "--lyrics FILE for the song that plays", "texts_shown_for_noise": len(noise)}
    holds, compared = quiet_only_restyles(all_phrases)
    silent = {"noise": len(noise), "from_the_mismatched_file": mismatched_lyrics_shown}
    for row in scores.values():
        row["share_right"] = round(1 - len(row["wrong"]) / row["words_shown"], 4) if row["words_shown"] else None
        row.update(wrong=row["wrong"][:40], proofs=sorted(row["proofs"]), styles=sorted(row["styles"]))
    numbers = dict(scores, songs=used, phrases_heard=len(all_phrases), quiet_voice_only_changes_the_style=holds,
                   phrases_compared=compared, shown_in_controls=silent)
    if index_options():
        numbers["offline_lyric_index"] = "locked by another program: not used in this run"
    right = all(row["share_right"] is None or row["share_right"] >= 0.98 for row in scores.values())
    status, numbers = verdict(holds and right, not any(silent.values()), **numbers)
    if status == "PASS" and scores["song"]["words_shown"] < MIN_WORDS:
        status, numbers["reason"] = "NOT PROVEN", "only %d words were shown: too few to judge" % scores["song"]["words_shown"]
    if "import vocals" not in (HERE / "director.py").read_text():
        numbers["policy_result"], status = status, "NOT PROVEN"
        numbers["reason"] = "director.py does not use vocals.py yet: what the screen shows is not this"
    return status, numbers


# ---- proofs of the instruments (no Magic) ------------------------------------------------------------------------

SERVER = """
import time, numpy as np, syphon, Metal
from Foundation import NSDate, NSRunLoop
from syphon.utils.numpy import copy_image_to_mtl_texture
from syphon.utils.raw import create_mtl_texture
server = syphon.SyphonMetalServer("verify-selftest")
tex = create_mtl_texture(server.device, 1920, 1080)
image = np.zeros((1080, 1920, 4), np.uint8); image[..., 3] = 255
image[:540, :, 0] = 255                                 # upper half red
n, t0 = 0, time.time()
while time.time() < t0 + 30:
    image[540:, :, 1] = 255 if n // 30 % 2 else 0       # lower half blinks green, 30 frames each
    copy_image_to_mtl_texture(image, tex); server.publish_frame_texture(tex); n += 1
    NSRunLoop.currentRunLoop().runUntilDate_(NSDate.dateWithTimeIntervalSinceNow_(max(0.001, t0 + n / 60 - time.time())))
"""


def prove_capture(folder, audio):
    """BlackHole capture."""
    n = len(audio.blocks)
    time.sleep(5)
    x = np.concatenate(audio.blocks[n:len(audio.times)])
    rms = float(np.sqrt(np.mean(x ** 2)))
    return ("PASS" if abs(len(x) / audio.rate - 5) < 0.3 and rms > 0.001 else "FAIL",
            {"seconds": round(len(x) / audio.rate, 2), "rms": round(rms, 4), "rate": audio.rate})


def prove_osc(folder, audio):
    """OSC: director packets out, received and parsed."""
    rx, driver = Receiver(17999), Driver(17999)
    driver.tick()
    time.sleep(0.5)
    rx.close()
    got = {a[4:]: v for _, a, v in rx.messages}
    want = dict(driver.values, alive=driver.alive)
    same = got.keys() == want.keys() and all(abs(got[k] - v) < 1e-4 for k, v in want.items())
    return "PASS" if same else "FAIL", {"addresses": len(got)}


@under_load
def prove_syphon(folder, audio):
    """Syphon reader against a 1920x1080, 60 fps server of its own (colours, rate, blinking seen)."""
    process = subprocess.Popen([PYTHON, "-c", SERVER])
    try:
        take = watch(Syphon("verify-selftest", app=None), 4, keep=True)
    finally:
        process.kill()
        process.wait()
    top, low = take.big[0][10, 10].tolist(), take.small[:, H - 5, 10, 1]
    changes = int((np.abs(np.diff(low)) > 0.5).sum())
    Image.fromarray(take.big[0]).save(folder / "syphon_selftest.png")
    return ("PASS" if top == [255, 0, 0] and take.fps > 50 and 6 <= changes <= 9 else "FAIL",
            {"top_pixel_rgb": top, "frames_per_s": round(take.fps, 1), "blinks_seen_in_4s": changes})


def real_sound(audio, seconds, hz):
    x = audio.last(seconds)
    grid = np.arange(0, seconds - 1 / hz, 1 / hz)
    return x, grid, audio_features(x, audio.rate, 0.0, grid)


def prove_follow(folder, audio):
    """Gate 1 measure: a second meter on the same sound passes; flat, random and another time fail."""
    hz = 20
    other = audio.last(45)[:22 * audio.rate]
    x, grid, now = real_sound(audio, 20, hz)
    other = audio_features(other, audio.rate, 0.0, grid)["level"]
    block = audio.rate // 33                                       # another meter: 30 ms windows, not 50 ms
    short = np.array([np.sqrt(np.mean(x[int(g * audio.rate):int(g * audio.rate) + block] ** 2)) for g in grid])
    late = hold(grid, short, grid - 0.1)                           # and 100 ms late
    cases = {"other_meter_100ms_late": late, "flat_zero": np.zeros(len(grid)),
             "flat_with_dither": 0.00001 * (np.arange(len(grid)) % 2),
             "random": np.random.default_rng(3).random(len(grid)), "another_20s": other}
    r = {k: round(follow_score(now["level"], v, hz), 3) for k, v in cases.items()}
    good = r.pop("other_meter_100ms_late")
    return verdict(good >= LEVEL_R, max(r.values()) < LEVEL_R, same_sound=good, **r)


def prove_reaction(folder, audio):
    """Gate 3 measure: a picture driven by the sound passes; still, unrelated and clock-driven pictures fail."""
    hz = 30
    other = audio.last(40)[:13 * audio.rate]
    _, grid, sound = real_sound(audio, 12, hz)
    other = audio_features(other, audio.rate, 0.0, grid)

    def picture(drive):
        """A disc on black whose size follows `drive`."""
        d = (drive - drive.min()) / (np.ptp(drive) + 1e-9)
        y, x = np.mgrid[0:H, 0:W]
        inside = np.hypot(x - W / 2, y - H / 2)[None] < 5 + 20 * d[:, None, None]
        return np.repeat(inside[..., None], 3, 3).astype(np.float32)

    cases = {"driven_by_the_sound": picture(sound["low"]), "still": picture(np.zeros(len(grid))),
             "driven_by_another_time": picture(other["low"]),
             "random": picture(np.random.default_rng(4).random(len(grid))),
             "120_bpm_clock": picture(np.exp(-(grid % 0.5) * 8))}
    r = {k: reaction(picture_features(v), sound, hz) for k, v in cases.items()}
    r = {k: {"r": round(a, 3), "chance": round(b, 3)} for k, (a, b) in r.items()}
    good = r.pop("driven_by_the_sound")
    return verdict(good["r"] >= REACT_R and good["r"] - r["still"]["r"] >= REACT_MARGIN,
                   all(v["r"] < REACT_R or good["r"] - v["r"] >= REACT_MARGIN for v in r.values()),
                   driven_by_the_sound=good, **r)


def prove_words(folder, audio):
    """Gate 14 measure: the sung words pass; misheard words and the right words at the wrong time fail."""
    reference = [(10.0, "hold me in your arms".split()), (14.0, "until the morning light".split())]
    share = {name: word_score(shown, reference, 0)[1] for name, shown in (
        ("sung", [(12.0, "In your arms"), (17.0, "the morning light,")]), ("misheard", [(12.0, "One ALARAM")]),
        ("wrong_time", [(60.0, "in your arms")]))}
    sung = share.pop("sung")
    return verdict(sung == 1.0, max(share.values()) < 0.98, sung=sung, **share)


def prove_jumps(folder, audio):
    """Gate 5 measure: a dissolve stays under the limit, a cut does not."""
    rng = np.random.default_rng(5)
    a, b = (np.repeat(np.repeat(rng.random((9, 16, 3)) ** 3, 6, 0), 6, 1).astype(np.float32) for _ in "ab")
    dissolve = np.array([a + (b - a) * smoothstep((i - 60) / 120) for i in range(240)])
    cut = np.array([a if i < 120 else b for i in range(240)])
    limit = jump_limit(dissolve[:60])
    return verdict(jumps(dissolve).max() <= limit, jumps(cut).max() > limit, limit=round(limit, 4),
                   dissolve=round(float(jumps(dissolve).max()), 4), cut=round(float(jumps(cut).max()), 4))


def prove_flash(folder, audio):
    """IRIS through this script's recorder: 2 Hz strobe passes, 5 Hz fails."""
    t = np.arange(360) / 60
    out = {}
    for hz in (2, 5):
        frames = [np.full((180, 320, 3), 235 if (s * hz) % 1 < 0.5 else 16, np.uint8) for s in t]
        out[f"{hz}Hz"] = flashes(folder, f"strobe_{hz}hz", t, frames)
    return verdict(out["2Hz"]["flash_fail_frames"] == 0, out["5Hz"]["flash_fail_frames"] > 0, **out)


def prove_shaders(folder, audio):
    """Headless: S_Safety stops a 10 Hz strobe (without it IRIS fails); the broken shader does not compile;
    the heavy one is over one 60 fps frame."""
    import moderngl
    import render
    ctx = moderngl.create_standalone_context(require=410)
    chain = lambda paths, size: render.Chain(ctx, [(Path(p), {}) for p in paths], size, {}, {}, 60)

    def record(paths):
        c, frames = chain(paths, (320, 180)), []
        for i in range(360):
            c.draw(i * render.BPM / 3600, 0)
            frames.append(c.image().copy())
        return np.arange(360) / 60, frames

    strobe = shader(folder, "G_strobe")
    safe = flashes(folder, "safety_on", *record([strobe, HERE / "shaders" / "S_Safety.fs"]))
    raw = flashes(folder, "safety_off", *record([strobe]))
    try:
        chain([shader(folder, "G_broken")], (64, 36))
        broken = False
    except ValueError:
        broken = True
    heavy = chain([shader(folder, "G_heavy")], SIZE)
    ms = float(np.median([heavy.draw(i, 0) for i in range(5)]))
    return verdict(safe["flash_fail_frames"] == 0, raw["flash_fail_frames"] > 0 and broken and ms > 17,
                   with_S_Safety=safe, without=raw, broken_shader_rejected=broken, heavy_shader_ms=round(ms, 1))


# ---- run -----------------------------------------------------------------------------------------------------------

PROOFS = (prove_capture, prove_osc, prove_syphon, prove_follow, prove_reaction, prove_jumps, prove_words, prove_flash,
          prove_shaders)
MAGIC_GATES = {1: gate1, 2: gate2, 3: gate3, 4: gate4, 5: gate5, 6: gate6, 7: gate7, 8: gate8}
OTHER_GATES = {9: gate9, 10: gate10, 11: gate11, 14: gate14}
PEOPLE = {12: "Delay sound to light: needs a phone slow motion video by the operator",
          13: "New operator runs a set, VJ judgement: needs people"}
TITLES = {n: f.__doc__.split(". ")[0].rstrip(".") for n, f in {**MAGIC_GATES, **OTHER_GATES}.items()}


def attempt(function, *args):
    try:
        return function(*args)
    except Exception as e:          # noqa: BLE001  one gate that breaks must not hide the others
        import traceback
        traceback.print_exc()
        return "NOT PROVEN", {"error": "%s: %s" % (type(e).__name__, e)}


def write_report(folder, mode, proofs, gates, started):
    plain = lambda v: json.dumps(v, default=lambda x: x.item() if isinstance(x, np.generic) else str(x))
    crashed = crashes(started)
    lines = [f"# Verification {folder.name}", "", f"Mode: {mode}", "",
             f"Magic crashes during this run: {len(crashed)} {', '.join(crashed)}", "", "## Instruments", ""]
    lines += [f"- {status} `{name}`: {plain(numbers)}" for name, status, numbers in proofs]
    lines += ["", "## Gates", "", "| # | Gate | Result |", "|---|---|---|"]
    lines += [f"| {n} | {title} | {status} |" for n, title, status, _ in gates]
    lines += [""] + [f"### Gate {n}: {status}\n\n```json\n{plain(numbers)}\n```\n" for n, _, status, numbers in gates]
    (folder / "report.md").write_text("\n".join(lines))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--build-iris", action="store_true")
    ap.add_argument("--show", help="test this project in Magic in place of out/Show.magic (a frozen copy)")
    ap.add_argument("--gates", help="numbers, comma separated; gate 1 always runs")
    ap.add_argument("--lyrics", help="reference lyrics (LRC) of the song that plays, for gate 14")
    ap.add_argument("--music", help="folder of songs with .vdjstems next to them (read only): gates 6, 9 and 14 use "
                                    "them; gates 6 and 9 play them, holding .work/playback.lock")
    a = ap.parse_args(argv)
    if a.show:
        global SHOW
        SHOW = Path(a.show).resolve()
    if a.build_iris:
        build_iris()
        return 0
    wanted = {int(n) for n in a.gates.split(",")} if a.gates else set(range(1, 15))
    folder = HERE / "out" / "verify" / time.strftime("%Y%m%d-%H%M%S")
    folder.mkdir(parents=True)
    started = time.time()
    audio = Audio()
    audio.lyrics, audio.music = a.lyrics, a.music
    proofs, gates = [], []

    last = [started]
    rig = None

    def add(n, result):
        status, numbers = result
        numbers = dict(numbers)
        numbers.setdefault("load_average_1min", round(os.getloadavg()[0], 1))
        if not a.offline and (found := crashes(last[0])):
            numbers["magic_crashes"] = found
        if rig:
            numbers["magic_opens_so_far"] = rig.opens
        last[0] = time.time()
        gates.append((n, TITLES.get(n, PEOPLE.get(n)), status, numbers))
        print(f"gate {n:2d}  {status:10s} {TITLES.get(n, PEOPLE.get(n))}", flush=True)
        write_report(folder, mode, proofs, gates, started)

    mode = "offline (Magic not touched)" if a.offline else f"Magic, project {SHOW}"
    for proof in PROOFS:
        status, numbers = attempt(proof, folder, audio)
        proofs.append((proof.__name__, status, numbers))
        print(f"{status:10s} {proof.__name__}  {numbers}", flush=True)
        write_report(folder, mode, proofs, gates, started)

    heard = False
    if a.offline:
        for n in sorted(wanted & set(MAGIC_GATES)):
            add(n, ("NOT PROVEN", {"reason": "offline run, Magic was not used"}))
    else:
        rig = Rig(folder, audio)
        ctx = {"looks": [s.get("name") for s in m.scenes(m.read(str(SHOW)))][2:]}
        for n, gate in MAGIC_GATES.items():
            if n != 1 and n not in wanted:
                continue
            if n != 1 and not heard:
                add(n, ("NOT PROVEN", {"reason": "gate 1 did not pass"}))
                continue
            if n != 1 and (rig.syphon is None or rig.pid != magic_pid() or "error" in gates[-1][3]):
                attempt(lambda: (rig.open(SHOW), ("", {}))[1])     # start from the show again
            add(n, attempt(gate, rig, ctx))
            heard = heard or gates[-1][2] == "PASS"
    for n, gate in OTHER_GATES.items():
        if n not in wanted:
            continue
        status, numbers = attempt(gate, folder, audio)
        if n == 11 and heard:
            ok, magic = attempt(gate11_magic, rig)
            numbers["magic_master_and_black"] = magic
            status = "FAIL" if ok is False else "NOT PROVEN" if ok is not True and status == "PASS" else status
        if not heard:                    # the rule of verification.md: without gate 1 nothing counts
            numbers = dict(numbers, without_magic=status)
            status = "NOT PROVEN"
        add(n, (status, numbers))
    for n, why in PEOPLE.items():
        if n in wanted:
            add(n, ("NOT PROVEN", {"reason": why}))
    if heard:
        rig.open(SHOW)                                      # leave the show open and hearing
    print("report:", folder / "report.md")
    bad = [s for _, s, _ in proofs if s != "PASS"]
    bad += [n for n, _, status, numbers in gates if "FAIL" in (status, numbers.get("without_magic"))]
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
