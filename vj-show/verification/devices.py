"""The instruments: BlackHole, OSC, Syphon, and a player of local songs."""
import os
import socket
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import numpy as np
import sounddevice as sd

import build
import director
import magicproj as m

from . import PYTHON, REPO
from .measures import locate_waveform, shrink, test_hits


# Another process: a second stream to the same device in this one ends the capture.
PLAYER = """import sys, numpy, sounddevice
sounddevice.play(numpy.load(sys.argv[1]), int(sys.argv[2]), device=sys.argv[3])
sounddevice.wait()"""


class Audio:
    """Listens to BlackHole the whole run. Changes no audio setting."""

    def __init__(self, music=None):
        self.rate = int(sd.query_devices(director.DEVICE, "input")["default_samplerate"])
        self.blocks, self.times, self.music = [], [], music
        self.stream = sd.InputStream(device=director.DEVICE, channels=2, samplerate=self.rate,
                                     blocksize=self.rate // 100, dtype="float32", callback=self._block)
        self.stream.start()

    def _block(self, data, _frames, clock, _status):
        """Blocks arrive late and in bursts: take the time at which the device got the first sample."""
        self.blocks.append(data.mean(1))
        self.times.append(time.monotonic() - (clock.currentTime - clock.inputBufferAdcTime))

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


    def hits(self, watching, count):
        """Plays `count` test hits into BlackHole only, not to the speakers, during `watching(seconds)` -> (what it returned,
        the time of each hit). Both halves of the test sound must be found at the same place."""
        sound, starts = test_hits(self.rate, count)
        since = time.monotonic()
        with tempfile.TemporaryDirectory() as folder:
            np.save(Path(folder) / "hits.npy", sound)
            player = subprocess.Popen([PYTHON, "-c", PLAYER, Path(folder) / "hits.npy", str(self.rate), director.DEVICE])
            seen = watching(len(sound) / self.rate + 2)     # 2 s: the start of the player
            player.wait(30)
        heard, first = self.between(since, time.monotonic())
        half = len(sound) // 2
        a, b = locate_waveform(heard, sound[:half], self.rate)[0], locate_waveform(heard, sound[half:], self.rate)[0]
        if abs(b - a - half / self.rate) > 0.001:
            raise RuntimeError("the test hits were not found in the sound of BlackHole")
        return seen, first + a + starts


class Receiver:
    """OSC on a port -> [(time, address, value)]. With `forward` every packet goes on to that port."""

    def __init__(self, port, forward=None):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("127.0.0.1", port))
        self.sock.settimeout(0.1)
        self.port, self.forward, self.messages, self.running = port, forward, [], True
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _run(self):
        while self.running:
            try:
                data = self.sock.recv(65535)
            except socket.timeout:
                continue
            if self.forward:
                self.sock.sendto(data, ("127.0.0.1", self.forward))
            for address, _, args, _ in m.parse_packet(data):
                self.messages.append((time.monotonic(), address, args[0] if args else None))

    def series(self, address, since=0.0):
        found = [(t, v) for t, a, v in list(self.messages) if a == address and t >= since]
        return np.array([t for t, _ in found]), np.array([v for _, v in found], float)

    def cuts(self):
        """Times at which /vj/xfade jumped from one deck to the other."""
        t, x = self.series("/vj/xfade")
        return [float(at) for at, step in zip(t[1:], np.abs(np.diff(x))) if step > 0.9]

    def close(self):
        self.running = False
        self.thread.join()
        self.sock.close()


class Driver:
    """Stands in for the director: sends its OSC values the way director.run does. The beat is held still by
    default, so that a picture that moves with the sound does so because of the sound."""

    def __init__(self, port=director.OSC_OUT[1]):
        self.sock, self.port = socket.socket(socket.AF_INET, socket.SOCK_DGRAM), port
        self.on, self.freeze, self.sent, self.alive, self.refresh, self.n = True, True, {}, 0, 0.0, 0
        self.reset()

    def reset(self):
        rgb = {n.lower() + c: v for n, p in build.PALETTE.items() for c, v in zip("RGB", p)}
        self.values = dict(rgb, bpm=21, beat=64, deckA=0, deckB=0, xfade=0, mode=0, tension=0, drop=0,
                           paramA=0.5, paramB=0.5, variantA=0, variantB=0, dim=1, black=0, words=0, wordMode=0)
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
    """What was seen: start of the watch, frame times, small frames, and (keep) the frames themselves."""

    def __init__(self, start, seen, keep):
        self.start = start
        self.t = np.array([t for t, _, _ in seen])
        self.small = np.array([s for _, s, _ in seen])
        self.big = [b for _, _, b in seen] if keep else None
        self.t0, self.t1 = self.t[0], self.t[-1]
        self.fps = (len(self.t) - 1) / max(self.t1 - self.t0, 1e-9)

    def after(self, a, b=1e18):
        return self.small[(self.t >= a) & (self.t < b)]


def watch(syphon, seconds, each=None, keep=False):
    """`each(t)` runs about every frame with t = seconds since the start."""
    seen, t0 = [], time.monotonic()
    while (t := time.monotonic() - t0) < seconds:
        if each:
            each(t)
        big = syphon.frame()
        if big is not None:
            seen.append((time.monotonic(), shrink(big), big if keep else None))
    if len(seen) < 2:
        raise RuntimeError("no frames from Syphon")
    return Take(t0, seen, keep)


class Playback:
    """Plays files with afplay on the default output, which feeds BlackHole. Holds .work/playback.lock so that no
    other worker plays meanwhile. It controls no music player: with sound on BlackHole it does not start."""

    LOCK = REPO / ".work" / "playback.lock"

    def __init__(self, audio):
        self.audio = audio

    def __enter__(self):
        if np.sqrt(np.mean(self.audio.last(2) ** 2)) >= 0.001:
            raise RuntimeError("sound plays on BlackHole: stop the music, then run again")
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
        self.LOCK.unlink(missing_ok=True)
