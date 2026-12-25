"""Run with: .venv/bin/python -m pytest vj-show/test_director.py -s"""
import io
import json
import os
import random
import socket
import subprocess
import sys
import threading
import time
import types
from pathlib import Path

import numpy as np
import pytest
from scipy.io import wavfile

import director as d
import vocals as v
from words import Screen

LOOKS = {i: {"family": f} for i, f in enumerate(["void", "void", "grid", "tunnel", "fractal", "fluid", "particle",
                                                  "terrain", "optic", "ribbon", "signal"])}
DT = 1 / d.FPS
SHOW_LOOKS = d.load_looks()                 # the real list: it has the field looks of the emotions


def play(show, beats, part="groove", presses=(), song={}, looks=LOOKS, feelings=d.FEELINGS, **first):
    """Step the show over `beats` beats at 120 BPM; `first` describes the event of the first tick, `song` what
    every tick knows of the song."""
    start = show.since if not show.started else play.beat
    for i in range(int(beats * d.FPS / 2)):
        play.beat = start + i * 2 * DT
        heard = d.Heard(0, play.beat, 120, part, **song, **(first if i == 0 else {}))
        show = d.step(show, heard, presses if i == 0 else (), looks, feelings=feelings)
    return show


def started():
    play.beat = 0.0
    return play(d.Show(), 8)


@pytest.mark.parametrize("presses, event, extra, expected", [
    ((), "drop", {"cued": True}, "cut"),
    (("arm",), "drop", {}, "cut"),
    ((), "drop", {}, (2, "dissolve")),
    ((), "build", {}, (8, "wipe")),
    ((), "breakdown", {}, (16, "dissolve")),
    ((), "song", {}, (8, "dissolve")),
    ((), "silence", {}, (8, "dissolve")),
    (("next",), None, {}, (4, "dissolve")),
    (("manual",), "drop", {"cued": True}, None),
    (("hold",), "breakdown", {}, None),
    (("hold",), "drop", {"cued": True}, None),
    (("manual",), "song", {}, None),
    (("feel", "solo1"), None, {}, (16, "dissolve")),            # love
    (("feel", "solo2"), None, {}, (2, "wipe")),                 # betrayal
    (("feel", "solo5"), None, {}, (8, "dissolve")),             # euphoria: its cut is for drops only
    (("feel", "solo7"), None, {}, (2, "wipe")),                 # anger: 1 beat would be a hard change
    (("feel", "auto"), None, {}, (16, "dissolve")),             # calm: 32 beats is over the limit
    (("feel", "solo1"), "song", {}, (16, "dissolve")),
    (("feel", "solo1"), "drop", {"cued": True}, "cut"),
    (("manual", "feel", "solo1"), None, {}, (16, "dissolve")),  # by hand
    (("hold", "feel", "solo1"), None, {}, None),
    (("arm", "feel", "solo1"), None, {}, None),
    (("neutral",), None, {}, None),
    ((), None, {"song": {"section": ("x", 1), "scores": {"love": 0.5}}}, (16, "dissolve")),      # from the lyrics
    ((), None, {"song": {"section": ("x", 1), "scores": {"love": 0.1}}}, None),                  # weak: neutral
    (("manual",), None, {"song": {"section": ("x", 1), "scores": {"love": 0.5}}}, None),
    (("hold",), None, {"song": {"section": ("x", 1), "scores": {"love": 0.5}}}, None),
])
def test_change_grammar(presses, event, extra, expected):
    before = started()
    after = play(before, 0.1, presses=presses, event=event, **extra)
    if expected == "cut":
        after = play(after, 4)
        assert after.on_b != before.on_b and after.change is None
    elif expected is None:
        assert after.change is None and after.decks == before.decks
    else:
        assert after.change[1:] == expected


def test_groove_changes_after_32_beats():
    show = play(started(), 20)
    assert show.change is None
    assert play(show, 5).change[1] == 4


@pytest.mark.parametrize("seed", range(8))
def test_no_hard_cut_under_random_events(seed):
    rng, looks = random.Random(seed), SHOW_LOOKS if seed % 2 else LOOKS
    show, beat, bpm, part = d.Show(), 0.0, 126, "groove"
    section, scores, grade = None, None, None
    last_x, last_decks, drop_at, cuts = None, None, -1e9, 0
    for tick in range(60000):
        bpm = rng.choice([bpm] * 500 + [90, 126, 174])
        step = rng.uniform(0, 2) * bpm / 60 * DT
        beat += step
        event, presses, cued, next_drop = None, (), False, None
        if rng.random() < 0.01:
            part = rng.choice(["groove", "breakdown", "build", "drop", "silence"])
            event = rng.choice(["drop", "build", "breakdown", "silence", "song", None])
            cued = rng.random() < 0.5
            next_drop = rng.choice([None, 3.0, 40.0])
        if rng.random() < 0.003:
            section = rng.choice([None, ("a", 1), ("a", 2), ("b", 1)])
            scores = rng.choice([None, {}, {"love": 0.9}, {"joy": 0.9}, {"anger": 0.9}, {"betrayal": 0.9}])
        if rng.random() < 0.004:
            presses = (rng.choice(list(d.BUTTONS)),)
        if event == "drop" or "mark" in presses:
            drop_at = beat
        heard = d.Heard(0, beat, bpm, part, event, cued, next_drop, section, scores)
        show = d.step(show, heard, presses, looks)
        x = d.xfade(show, beat)
        assert 0 <= x <= 1 and show.decks[0] != show.decks[1]
        if show.change:                                     # the colours of the newest look are allowed ones
            assert show.ground in looks[show.decks[not show.on_b]].get("grounds", ("night",))
        values = d.outputs(show, heard, d.DEFAULTS)
        colours = np.array([values[name] for name in d.GRADE])
        if last_x is not None:
            if abs(x - last_x) != 1:                        # colours fade, only a cut jumps
                assert np.abs(colours - grade).max() <= DT / 2 + 1e-9, (tick, show.feeling)
            if abs(x - last_x) > step / 2 + 1e-9:          # the shortest dissolve is 2 beats
                assert abs(x - last_x) == 1 and beat - drop_at <= 8, (tick, last_x, x)
                cuts += 1
            for deck, weight in ((0, 1 - last_x), (1, last_x)):
                if show.decks[deck] != last_decks[deck]:
                    assert weight == 0, (tick, deck, last_x, x)
        last_x, last_decks, grade = x, show.decks, colours
    assert cuts > 0


def test_clock_never_runs_backwards():
    rng, clock, last = random.Random(3), d.Clock(), 0.0
    for _ in range(5000):
        if rng.random() < 0.05:
            clock.aim(rng.random())
        if rng.random() < 0.01:
            clock.error += rng.choice([-2, -1, 1])
        clock.tick()
        assert 0 < clock.beat - last <= 2.01 * clock.bpm / 60 * DT
        last = clock.beat


def synthetic_song(bpm=128, seed=5, kick_only=False):
    """16 bars groove, 8 bars breakdown with a riser, 16 bars drop. A random note per beat makes it unique."""
    rng = np.random.default_rng(seed)
    beat = int(round(d.SR * 60 / bpm))
    t = np.arange(beat) / d.SR
    kick = 0.8 * np.sin(2 * np.pi * (50 + 60 * np.exp(-t / 0.03)) * t) * np.exp(-t / 0.12)
    hat = 0.15 * rng.standard_normal(beat) * np.exp(-t / 0.03)
    out = []
    for bar in range(40):
        quiet = 16 <= bar < 24
        for k in range(4):
            x = sum(0.08 * np.sin(2 * np.pi * f * t) for f in rng.uniform(200, 3000, 3)) * np.exp(-t / 0.3)
            x[beat // 2:] += hat[:beat - beat // 2]
            if quiet:
                x += 0.02 * ((bar - 16) * 4 + k) / 32 * rng.standard_normal(beat) * 4
            else:
                x = x + kick
            out.append(kick * (not quiet) if kick_only else x)
    return np.concatenate(out), 24 * 4 * beat / d.SR


@pytest.mark.parametrize("late", [None, 0.5])          # s after the drop at which the director starts to hear
def test_learns_a_song_and_cuts_on_its_drop(tmp_path, late):
    audio, drop_s = synthetic_song()
    library = {}
    key, entry, _ = d.remember(library, audio, folder=tmp_path)
    assert abs(entry["cue"]["bpm"] - 128) < 0.1
    assert "drop" in [p for _, p in entry["cue"]["sections"]]
    library[key] = entry
    assert d.remember(library, audio, folder=tmp_path) is None
    assert d.remember(library, d.at_speed(audio, 1.02), folder=tmp_path) is None
    assert d.load_library(tmp_path)[key]["cue"] == entry["cue"]
    before, cuts, parts = d.Show(), [], set()
    for h, show in d.timeline(audio[int((drop_s + late) * d.SR) if late else 0:], library, LOOKS):
        if show.on_b != before.on_b and before.change is None:
            cuts.append(h.t - drop_s)
        before = show
        parts.add(h.part)
    assert "drop" in parts
    if late:
        assert not cuts                                 # recognised inside the drop: no hard change
    else:
        assert cuts and min(map(abs, cuts)) < 0.25, cuts


@pytest.mark.parametrize("replaced, locked", [("short", None), (None, "short")])
def test_the_locked_song_can_be_replaced(replaced, locked):
    cue = {"bpm": 120, "first": 0, "seconds": 60, "marks": [], "sections": [[0, "groove"]], "name": None}
    listener = d.Listener({"short": {"cue": cue}})
    listener.song = "short"
    listener.adopt("long", {"cue": cue}, replaced)
    listener.feed(np.zeros(d.WIN * 2))
    assert listener.song == locked


def repeated_song():
    """The same 30 s at 20 s and again 50 s later, half a hop off the frames: a query that starts half a hop off them
    fits the second place better than the first one, where it comes from."""
    a, b, c, e = (synthetic_song(seed=seed)[0][:s * d.SR] for seed, s in ((1, 20), (2, 30), (3, 20), (4, 20)))
    pad = (d.FP_HOP // 2 - (len(b) + len(c))) % d.FP_HOP
    return np.r_[a, b, c, np.zeros(pad), b, e]


@pytest.fixture(scope="module")
def repeated():
    song = repeated_song()
    h, t = d.fingerprint(song)
    return song, {"x": {"cue": d.make_cue(song), "print": (h, t)}}


@pytest.mark.parametrize("played, sure", [                  # played: (second of the song, seconds) one after another
    ([(8, 36)], True),                  # into the repeated part, from before it
    ([(22, 26)], False),                # only the repeated part: nothing can tell which of the two
    ([(25, 40)], True),                 # out of the repeated part
    ([(92, 30)], True),                 # the same in its second place
    ([(2, 20), (100, 30)], True),       # the DJ jumps
])
def test_a_repeated_part_gives_no_wrong_position(repeated, played, sure):
    song, library = repeated
    starts = [int(at * d.SR) // d.FP_HOP * d.FP_HOP + d.FP_HOP // 2 for at, _ in played]
    audio = np.concatenate([song[i:i + s * d.SR] for i, (_, s) in zip(starts, played)])
    offset = starts[-1] / d.SR - sum(s for _, s in played[:-1])         # position in the song - time heard
    listener, block = d.Listener(library), d.SR // 50
    for i in range(0, len(audio), block):
        for h in listener.feed(audio[i:i + block]):
            if not listener.placed:
                assert not h.cued and h.next_drop is None
        if len(played) == 1 and listener.placed:
            assert abs(listener.offset - offset) < 0.5, i / d.SR
    assert listener.song == "x" and bool(listener.placed) == sure
    if sure:
        assert abs(listener.offset - offset) < 0.5


def change_tempo(audio, speed, tmp_path):
    """Faster or slower at the same pitch, as with key lock."""
    wavfile.write(tmp_path / "in.wav", d.SR, audio.astype(np.float32))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(tmp_path / "in.wav"), "-af", f"atempo={speed}",
                    str(tmp_path / "out.wav")], check=True)
    return d.decode(tmp_path / "out.wav")


def listen(library, audio):
    """(listener, [placed song after each 20 ms])."""
    listener, placed, block = d.Listener(library), [], d.SR // 50
    for i in range(0, len(audio), block):
        listener.feed(audio[i:i + block])
        placed.append(listener.placed)
    return listener, placed


def song_library(*seeds):
    """{"x<seed>": entry} of synthetic songs, and their audio."""
    songs = {f"x{seed}": synthetic_song(seed=seed)[0] for seed in seeds}
    return {k: {"cue": d.make_cue(a), "print": d.fingerprint(a)} for k, a in songs.items()}, songs


@pytest.mark.parametrize("speed, key_lock", [(1.0, False), (1.02, False), (0.98, False), (1.013, False),
                                             (1.02, True)])
def test_a_dj_speed_change_keeps_song_and_position(tmp_path, speed, key_lock):
    library, songs = song_library(1, 2)
    part = songs["x1"][5 * d.SR:]
    audio = change_tempo(part, speed, tmp_path) if key_lock else d.resample_poly(part, 1000, round(1000 * speed))
    listener, _ = listen(library, audio)
    assert listener.placed == "x1"
    assert listener.speed == pytest.approx(speed, abs=0.006)
    assert abs(listener.position - (5 + len(part) / d.SR)) < 0.5


@pytest.mark.parametrize("unknown_s, placed", [(4, "x1"), (14, None), (30, None)])
def test_an_unknown_song_takes_the_known_one_off(unknown_s, placed):
    library, songs = song_library(1)
    audio = np.r_[songs["x1"][:30 * d.SR], synthetic_song(seed=7)[0][:unknown_s * d.SR]]
    assert listen(library, audio)[1][-1] == placed


def stored(folder, key, audio, **cue):
    """One entry of an indexed library with stored words."""
    cue = {**d.make_cue(audio), "files": {f"/music/{key}.mp3": [0]}, "artist": None, "title": None, **cue}
    d.save_song(folder, key, cue, *d.fingerprint(audio))


@pytest.mark.parametrize("edit, entries", [
    (lambda a: 0.6 * a, ["tagged"]),                                            # an untagged copy
    (lambda a: np.r_[a, np.zeros(3 * d.SR)], ["other"]),                        # a longer end
    (lambda a: np.r_[a[:25 * d.SR], a[45 * d.SR:]], ["other", "tagged"]),       # a radio edit
    (lambda a: np.r_[synthetic_song(seed=9)[0][:10 * d.SR], a], ["other", "tagged"]),     # a longer intro
])
def test_two_files_of_one_song(tmp_path, edit, entries):
    audio = synthetic_song()[0]
    stored(tmp_path, "tagged", audio, artist="Band", title="Song", lyrics=[[1.0, "la la"]])
    stored(tmp_path, "other", edit(audio))
    d.write_json(v.song_file(tmp_path, "tagged"), {"lines": []})
    d.compact(tmp_path)
    library = d.load_library(tmp_path)
    assert sorted(library) == entries
    key = next(k for k, e in library.items() if e["cue"]["artist"])
    cue = library[key]["cue"]
    assert (cue["artist"], cue["title"], len(cue["lyrics"])) == ("Band", "Song", 1)
    assert v.song_file(tmp_path, key).exists()                                  # the words move with the entry
    hit = d.locate(d.index_of(library), *d.fingerprint(audio[5 * d.SR:15 * d.SR]), library)
    assert hit and hit[0] in entries


def test_prepared_lines_replace_only_their_lyric_line():
    ready = [v.Phrase((v.Word(10.4, 11, "prepared", 1),))]
    cue = {"lyrics": [(10.0, "same time"), (60.0, "outside of it")]}
    assert d.stored_lines(cue, ready) == [(10.4, ["prepared"]), (60.0, ["outside", "of", "it"])]


@pytest.mark.parametrize("names, found", [
    (["MacBook Microphone", "BlackHole 2ch"], "BlackHole 2ch"),
    (["BlackHole 16ch", "BlackHole 2ch"], "BlackHole 2ch"),
    (["Loopback Audio", "BlackHole 16ch"], "BlackHole 16ch"),
    (["MacBook Microphone", "Loopback Audio"], "Loopback Audio"),
    (["MacBook Microphone"], None),                                 # never a microphone
])
def test_the_loopback_input_is_found(names, found):
    assert d.loopback([{"name": n, "max_input_channels": 2} for n in names]) == found


@pytest.mark.parametrize("borrowed, safe", [(True, 0), (False, 0)])      # the same with and without the shaders
def test_the_show_uses_only_looks_that_are_here(monkeypatch, borrowed, safe):
    monkeypatch.setattr(d.build.os.path, "isfile", lambda path: borrowed or "nowhere" not in path)
    monkeypatch.setattr(d.build, "SHADER_ROOT", "/nowhere")
    looks = d.here({0: {"family": "void", "generator": "shaders/G_a.fs", "cost": 2},
                    1: {"family": "void", "generator": d.build.ROOT_KEY + "b.fs", "cost": 1}})
    assert (sorted(looks), d.safe_look(looks)) == ([0, 1] if borrowed else [0], safe)
    assert d.step(d.Show(), d.Heard(0, 0, 120, "groove"), (), looks).decks[0] in looks


@pytest.mark.parametrize("agreeing, found", [(17, False), (60, True)])      # of 350: a reversed copy had 17
def test_a_weak_match_is_not_the_song(agreeing, found):
    rng = np.random.default_rng(1)
    hashes, times = rng.integers(0, 2 ** 31, 5000, np.uint32), np.sort(rng.integers(0, 9000, 5000)).astype(np.uint32)
    index = d.build_index({"x": (hashes, times)})
    query = np.r_[hashes[1000:1000 + agreeing], rng.integers(2 ** 31, 2 ** 32, 350 - agreeing, np.uint32)]
    at = np.r_[times[1000:1000 + agreeing] - times[1000], np.zeros(350 - agreeing, np.uint32)]
    assert (d.locate(index, query, at) is not None) == found


@pytest.mark.parametrize("chapter, press, drop", [(5, "forward", False), (4, "forward", False), (6, "back", False),
                                                  (0, "safe", True)])
def test_the_light_changes_softly(chapter, press, drop):
    show, dims = d.Show(chapter=chapter), []
    for i in range(int(6 * d.FPS)):
        heard = d.Heard(0, i * 2 * DT, 120, "groove", "drop" if drop and i == 10 else None, True)
        show = d.step(show, heard, (press,) if i == 20 else (), LOOKS)
        dims.append(d.outputs(show, heard, d.DEFAULTS)["dim"])
    steps = np.abs(np.diff(dims[11:]))
    assert steps.max() < 0.05
    assert dims[-1] == pytest.approx(d.CHAPTERS[show.chapter].energy, abs=0.05)


@pytest.mark.parametrize("shift, grid", [(0.0, "mix"), (0.5, "stems")])
def test_stem_grid_needs_a_better_fit_of_the_kick(shift, grid):
    audio = synthetic_song()[0]
    kick = np.roll(synthetic_song(kick_only=True)[0], int(shift * d.SR * 60 / 128))     # the mix misleads by `shift`
    cue = d.make_cue(audio, {"kick": kick, "hihat": 0 * audio, "bass": kick, "vocal": 0 * audio})
    assert cue["grid"] == grid


def write_song(path, audio, vocal=None):
    """A wav file; with `vocal` also its stems file with the streams in the VirtualDJ order."""
    wavfile.write(path, d.SR, audio.astype(np.float32) / 2)
    if vocal is None:
        return
    drums = synthetic_song(seed=int(path.stem[-1]), kick_only=True)[0]       # same kicks for every seed
    cmd = ["ffmpeg", "-v", "error", "-y"]
    titles = ("vocal", "hihat", "bass", "instruments", "kick")
    for name, stem in zip(titles, (vocal, 0 * audio, drums, 0 * audio, drums)):
        wavfile.write(path.parent / f"{name}.stem", d.SR, stem.astype(np.float32) / 2)
        cmd += ["-f", "wav", "-i", str(path.parent / f"{name}.stem")]
    for i, name in enumerate(titles):
        cmd += ["-map", str(i), f"-metadata:s:a:{i}", f"title={name}"]
    subprocess.run(cmd + ["-c:a", "aac", "-f", "matroska", f"{path}.vdjstems"], check=True)


@pytest.mark.parametrize("stems", [False, True])
def test_index_prepares_a_folder(tmp_path, capsys, monkeypatch, stems):
    worded = []
    monkeypatch.setattr(d.vocals, "prepare", lambda folder, songs: worded.append([key for key, *_ in songs]))
    music, data = tmp_path / "music" / "sub", tmp_path / "data"
    music.mkdir(parents=True)
    songs = [synthetic_song(seed=seed)[0] for seed in (1, 2)]
    t = np.arange(len(songs[0])) / d.SR
    vocal = np.where((t > 10) & (t < 20), 0.3 * np.sin(2 * np.pi * 440 * t), 0) if stems else None
    for seed, audio in enumerate(songs, 1):
        write_song(music / f"song{seed}.wav", audio, vocal)
    write_song(music / "copy of song1.wav", 0.6 * songs[0])          # another file of the same recording
    half = len(songs[0]) // 2                                       # another edit: same length, half the same
    write_song(music / "edit3.wav", np.r_[songs[0][:half], songs[1][half:]])
    heard_live = d.learn_song(songs[1][5 * d.SR:], marks=[30.0], folder=data)[0]

    d.index_folder(music.parent, data, jobs=2)
    library = d.load_library(data)
    cues = [e["cue"] for e in library.values()]
    assert len(library) == 3 and heard_live not in library and sum(len(c["files"]) for c in cues) == 4
    second = next(k for k, e in library.items() if any("song2" in f for f in e["cue"]["files"]))
    cue = library[second]["cue"]
    assert len(cue["marks"]) == 1 and abs(cue["first"] + cue["marks"][0] * 60 / cue["bpm"] - 35) < 1.5
    assert abs(cue["bpm"] - 128) < 0.1 and "drop" in [p for _, p in cue["sections"]]
    assert cue["grid"] == "mix"                         # the same kick in stem and mix: no lead for the stem grid
    assert cue["vocals"] == ([[pytest.approx(10, abs=0.3), pytest.approx(20, abs=0.3)]] if stems else None)
    hit = d.locate(d.index_of(library), *d.fingerprint(songs[1][10 * d.SR:18 * d.SR]))      # not in the edit
    assert hit[0] == second and abs(hit[1] - 10) < 0.05

    assert sorted(worded[0]) == sorted(library)         # words for every song that may have a voice, by its id
    capsys.readouterr()
    d.index_folder(music.parent, data, jobs=2)
    assert "4 audio files, 0 to analyse" in capsys.readouterr().out


@pytest.mark.parametrize("record, network, expected", [
    ({}, True, [(1.0, "la")]),
    ({"trackName": "Song (Original Mix)"}, True, [(1.0, "la")]),
    ({"duration": 205}, True, []),
    ({"artistName": "Somebody"}, True, []),
    ({"trackName": "Song (Remix)"}, True, []),
    ({"syncedLyrics": None}, True, []),
    ({}, False, None),
])
def test_lyrics_are_never_doubtful(tmp_path, monkeypatch, record, network, expected):
    found = {"artistName": "Band", "trackName": "Song", "duration": 201, "syncedLyrics": "[00:01.00] la", **record}
    monkeypatch.setattr(d.urllib.request, "urlopen", lambda *a, **k: io.BytesIO(json.dumps([found]).encode()))
    assert d.fetch_lyrics("Band", "Song (Extended Mix)", tmp_path, 200.0, network) == expected


@pytest.mark.parametrize("vocals, fits", [
    (None, True),
    ([[0.5, 8]], False),
    ([[0.5, 8], [29, 40]], True),
])
def test_vocals_gate_lyrics(vocals, fits):
    assert d.lyrics_fit([(1.0, "la"), (30.0, "lo")], vocals) == fits


class Stub:
    """Stands in for the transcriber child and for the text screen."""
    style = {"modes": {}}

    def __init__(self, *phrases, now=0.0):
        self.phrases, self.said, self.cue, self.now = list(phrases), [], None, now

    def feed(self, *args):
        pass

    def close(self):
        pass

    def poll(self):
        phrases, self.phrases = self.phrases, []
        return v.Heard(phrases=phrases, now=self.now)

    def say(self, text, *args, **kwargs):
        self.said.append(text)

    def tick(self, beat):
        return 1.0, 2


def phrase(text, at=10.0, confidence=0.9):
    """Both transcribers heard the same, surely."""
    words = tuple(v.Word(at + 0.3 * i, at + 0.2 + 0.3 * i, w, confidence) for i, w in enumerate(text.split()))
    return v.Phrase(words, second=words, clarity=0.9)


@pytest.mark.parametrize("sung, database, offset, now, shown", [
    ("you want me to stay here", "", 40.0, 14.0, ["stay"]),             # sure words: one of them is the hero
    ("you want me to stay here", "", 56.0, 14.0, ["you want me to"]),   # 16 s off: no word that was not heard
    ("la", "", 40.0, 14.0, []),                                         # the position alone shows nothing
    (None, "", 40.0, 14.0, []),
    ("one alarm tonight", "", 40.0, 14.0, []),          # the stored line here says something else
    ("one alarm tonight", "", 200.0, 14.0, ["alarm"]),  # no stored line here: the two transcribers prove it
    ("you want me to stay here", "", 40.0, 40.0, []),   # too late
    ("one alarm tonight", "two alarms", None, 14.0, ["alarm"]),     # position not sure: only what was heard
])
def test_stored_words_need_to_be_heard(sung, database, offset, now, shown):
    lyric = phrase(database).words
    stub = Stub(*[d.replace(phrase(sung), lyric=lyric)] if sung else [], now=now)
    show = d.Words(stub, v.Curator(log_file=None), stub)
    show.lines = d.stored_lines({"lyrics": [(50.0, "you want me to stay here"), (66.0, "you want me to go now")]})
    assert show.tick(v.ShowState(), 1.0, 120, offset, DT) == (1.0, 2)
    assert stub.said == shown


def test_hide_word_bans_the_word_on_screen():
    nothing = types.SimpleNamespace(show=lambda image: None, keep=lambda: None, close=lambda: None)
    live = Stub(phrase("wrong wrong words"))
    words = d.Words(live, v.Curator(log_file=None), Screen((320, 180), sender=nothing))
    for i in range(100):                                        # until the first text is on screen
        words.tick(v.ShowState(), i / 25, 120, 0.0, DT)
        time.sleep(0.01)
    live.phrases = [phrase("good morning sunshine", at=30.0)]   # decided, it waits behind the first one
    words.tick(v.ShowState(), 4.0, 120, 0.0, DT)
    assert words.screen.cue and words.screen.waiting
    words.press("hide")
    assert "wrong" in words.curator.memory.banned and "sunshine" not in words.curator.memory.banned
    assert words.screen.waiting
    words.close()


def test_a_bad_phrase_does_not_blank_the_text():
    stub = Stub(phrase("good morning sunshine"))
    words = d.Words(stub, v.Curator(log_file=None), stub)
    words.curator.rules["proof"]["min_confidence"] = "0.6"      # a wrong value in words.json
    assert words.tick(v.ShowState(), 1.0, 120, 0.0, DT) == (1.0, 2) and stub.said == []


@pytest.mark.parametrize("broken_words, device_at_start", [(False, True), (True, True), (False, False)])
def test_the_director_runs_on(tmp_path, monkeypatch, broken_words, device_at_start):
    """A default run. The audio input is not there or stops after 1 s, and the words fail: the input is opened
    again, the buttons still work and the director does not stop. No song is read or kept."""
    opened, sent, started = [], [], time.time()

    class Stream:
        def __init__(self, callback, **_):
            if not device_at_start and len(opened) == 1:
                raise OSError("no such device")
            self.callback = callback

        def start(self):
            def feed():
                for _ in range(50):
                    self.callback(np.full((960, 2), 0.1, np.float32))
                    time.sleep(0.02)
            threading.Thread(target=feed, daemon=True).start()

        def stop(self):
            pass

        close = stop

    class Pad:
        inp, faders, pressed = None, dict(d.DEFAULTS), False

        def __init__(self, learned):
            assert learned is None

        def read(self):
            if self.pressed or time.time() - started < 3:
                return []
            self.pressed = True
            return ["black", "hide"]

        def light(self, leds):
            pass

    def broken():
        stub = Stub()
        stub.poll = lambda: {}["a wrong value"]
        return d.Words(stub, v.Curator(log_file=None), stub)

    def never(*args, **kwargs):
        raise AssertionError("a default run touched the library or the network")

    sink = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sink.bind(("127.0.0.1", 0))
    device = {"name": d.DEVICE, "max_input_channels": 2, "default_samplerate": 48000}
    monkeypatch.setitem(sys.modules, "sounddevice", types.SimpleNamespace(
        query_devices=lambda *a: device if a else [device], _terminate=lambda: None, _initialize=lambda: None,
        InputStream=lambda **k: opened.append(1) or Stream(**k)))
    for name, value in {"Controller": Pad, "open_words": lambda *a: broken() if broken_words else None,
                        "load_library": never, "remember": never, "Names": never, "DATA": tmp_path, "REOPEN_S": 1,
                        "OSC_OUT": sink.getsockname(), "OSC_IN": ("127.0.0.1", 0),
                        "osc": lambda address, value: sent.append((address, value)) or b""}.items():
        monkeypatch.setattr(d, name, value)
    d.run(seconds=4.5)
    assert len(opened) > 1 and not list(tmp_path.iterdir())
    assert max(value for address, value in sent if address == "/vj/black") > 0.5
    assert {value for address, value in sent if address == "/vj/words"} == {0.0 if broken_words else 1.0}


@pytest.mark.parametrize("small, models", [(False, (v.ACTIVE, v.VERIFY)), (True, v.SMALL)])
def test_the_words_of_a_default_run_stay_local(monkeypatch, small, models):
    made = []
    monkeypatch.setattr(v, "Vocals", lambda *args, **kwargs: made.append((args, kwargs)) or Stub())
    monkeypatch.setitem(sys.modules, "words", types.SimpleNamespace(Screen=lambda size: Stub()))
    monkeypatch.setitem(sys.modules, "sounddevice", types.SimpleNamespace(query_devices=lambda: []))
    d.run(dry_run=True, small_models=small)
    assert not made                                      # a dry run opens nothing
    d.open_words(False, (320, 180), None, models, v.LANGUAGE)
    assert made == [(models, {"language": "auto", "online": False, "library": None})]


def test_the_midi_mix_can_be_plugged_in_again(monkeypatch):
    there, opened = [], []
    port = lambda name: opened.append(name) or types.SimpleNamespace(iter_pending=lambda: (), close=lambda: None,
                                                                    send=lambda message: None)
    names_of = lambda: [f"{name} 1" for name in there]           # a second unit gets a number
    monkeypatch.setitem(sys.modules, "mido", types.SimpleNamespace(get_input_names=names_of, get_output_names=names_of,
                                                                  open_input=port, open_output=port))
    pad, connected = d.Controller(), []
    for names in ([], [d.CONTROLLER], [d.CONTROLLER], [], [d.CONTROLLER]):
        there[:], pad.checked = names, 0.0
        pad.read()
        connected.append(pad.inp is not None)
    assert connected == [False, True, True, False, True] and len(opened) == 4


@pytest.mark.parametrize("next_drop, presses, dark", [
    (40.0, (), 0), (5.0, (), 0), (4.0, (), 1), (0.5, (), 1), (None, (), 0), (2.0, ("safe",), 0), (2.0, ("hold",), 0),
])
def test_near_black_before_a_known_drop(next_drop, presses, dark):
    show = play(started(), 4, presses=presses)
    heard = d.Heard(0, play.beat + 0.1, 120, "build", next_drop=next_drop)
    show = d.step(show, heard, (), LOOKS)
    faders = dict(d.DEFAULTS)
    light = d.outputs(show, heard, faders)["dim"] / d.outputs(d.replace(show, dark=0.0), heard, faders)["dim"]
    assert light == pytest.approx(d.DARK_DIM if dark else 1.0)
    cut = d.step(show, d.Heard(0, play.beat + 0.2, 120, "drop", "drop", True), (), LOOKS)
    assert cut.dark == 0


@pytest.mark.parametrize("chapter", range(len(d.CHAPTERS)))
def test_one_look_family_for_its_hold(chapter):
    families = [f for f in d.CHAPTERS[chapter].families for _ in range(3)]
    looks = {n: {"family": f} for n, f in enumerate(families)}
    show = d.Show(chapter=chapter)
    beat, held, hold = 0.0, [], d.CHAPTERS[chapter].hold
    for _ in range(int(600 * d.FPS / 2)):
        beat += 2 * DT
        show = d.step(d.replace(show, chapter_s=0.0), d.Heard(0, beat, 120, "groove"), (), looks)
        if show.change and show.change[0] == beat:
            old, new = (looks[show.decks[i]]["family"] for i in (show.on_b, not show.on_b))
            if old != new:
                held.append(show.change[0] - started_at)
                started_at = beat
        elif not held and show.family_since == beat:
            started_at = beat
    assert held and all(hold <= h < hold + d.GROOVE_BEATS + 8 for h in held), held


@pytest.mark.parametrize("text, loads", [
    (None, True), ("{", False), ('{"Arrival": []}', False), ('{"Arrival": [["red", "ffffff"]]}', False),
])
def test_palettes_reload_and_knobs(tmp_path, text, loads):
    path = tmp_path / "palettes.json"
    path.write_text(text or json.dumps({c.name: [["ff0000", "ffffff"], ["00ff00", "ffffff"]] for c in d.CHAPTERS}))
    palettes, seen = d.reloaded(d.PALETTES, None, path)
    assert (palettes is not d.PALETTES) == loads and d.reloaded(palettes, seen, path)[0] is palettes
    if loads:
        colour = lambda **knobs: d.palette_of(d.CHAPTERS[0], 0, palettes, **knobs)[:3]
        assert colour() == (1, 0, 0) and colour(pair=1.0) == (0, 1, 0)
        assert colour(hue=1 / 3) == pytest.approx((0, 1, 0))
        show = play(started(), 4)
        heard = d.Heard(0, play.beat + 0.1, 120, "groove")
        step = d.step(show, heard, (), LOOKS, palettes=palettes)
        assert 0 < max(abs(a - b) for a, b in zip(step.palette, show.palette)) < 0.02          # it fades


def shown(show, looks):
    return looks[show.decks[show.on_b]]


def feelings_file(tmp_path, change):
    data = json.loads(d.EMOTIONS_FILE.read_text())
    change(data)
    path = tmp_path / "emotions.json"
    path.write_text(json.dumps(data))
    return path


@pytest.mark.parametrize("part", ["groove", "drop", "breakdown"])
@pytest.mark.parametrize("name", ("none",) + d.emotion.EMOTIONS)
def test_an_emotion_gives_its_looks_and_colours(name, part):
    show = play(d.Show(choice=name), 24, part=part, looks=SHOW_LOOKS)
    look, values = shown(show, SHOW_LOOKS), d.outputs(show, d.Heard(0, play.beat, 120, part), d.DEFAULTS)
    colour = lambda key: [values[key + c] for c in "RGB"]
    mix = [values[key] for key in ("spread", "shade", "pastel")]
    if name == "none":                                          # the two colour picture of the chapter
        assert (look["family"] == "field") == (part == "drop")             # the massive moment
        chapter = d.palette_of(d.CHAPTERS[0], show.palette_i)
        assert colour("main") + colour("accent") == pytest.approx(chapter, abs=0.01)
        assert colour("main2") + colour("accent2") == pytest.approx(chapter, abs=0.01)
        assert colour("bg") + mix == [0] * 6
        return
    prefs = d.FEELINGS["grounds"][part]
    assert name in look["emotions"] and show.ground == next(g for g in prefs if g in look["grounds"])
    palette = next(e for e in json.loads(d.EMOTIONS_FILE.read_text())["emotions"] if e["id"] == name)
    palette = palette["palettes"][show.ground]
    for key in ("main", "main2", "accent", "accent2", "bg"):
        assert colour(key) == pytest.approx(d.rgb(palette[key][1:]), abs=0.01), key
    assert mix == pytest.approx([palette["grade"][key] for key in ("Spread", "Shade", "Pastel")], abs=0.01)


@pytest.mark.parametrize("allowed, part, massive", [(True, "drop", True), (False, "drop", False),
                                                    (True, "groove", False)])
def test_a_massive_moment_without_an_emotion(tmp_path, allowed, part, massive):
    path = feelings_file(tmp_path, lambda data: data["show"]["massive"].update(allowed=allowed))
    feelings = d.load_feelings(path)
    show = play(d.Show(), 8, looks=SHOW_LOOKS, feelings=feelings)
    show = play(show, 8, part=part, looks=SHOW_LOOKS, feelings=feelings, event="drop")
    look = shown(show, SHOW_LOOKS)
    assert (look["family"] == "field") == massive
    assert not massive or "euphoria" in look["emotions"]


@pytest.mark.parametrize("ids, visible, next_looks", [
    (["love_warmth", "euphoria_tide", "euphoria_bloom"], 0, {2}),
    (["love_warmth", "euphoria_tide", "euphoria_bloom"], 2, {1}),
    (["euphoria_tide", "love_warmth", "euphoria_bloom"], 0, {2}),       # the other way round too
    (["love_warmth", "euphoria_tide"], 0, {0}),                          # nothing else: stay
])
def test_two_looks_that_never_follow_each_other(ids, visible, next_looks):
    looks = {n: SHOW_LOOKS[next(k for k, l in SHOW_LOOKS.items() if l["id"] == "field_" + i)]
             for n, i in enumerate(ids)}
    show = d.Show(decks=(visible, visible), feeling=d.emotion.State("euphoria", 1.0))
    assert {d.pick(show, looks, "groove", seed)[0] for seed in range(30)} == next_looks


@pytest.mark.parametrize("presses, choice, lamps", [
    (("feel", "solo2"), "betrayal", {"feel", "solo2"}),
    (("feel", "auto"), "calm", {"feel", "auto"}),                       # the ninth and tenth emotion
    (("feel", "neutral"), "awe", {"feel", "neutral"}),
    (("feel", "solo2", "solo2"), None, {"feel"}),                       # the chosen one again: automatic
    (("feel", "solo2", "feel"), "betrayal", {"solo1"}),                 # page closed: the chapter lamps
    (("feel", "solo2", "feel", "auto"), None, {"solo1", "auto"}),
    (("neutral",), "none", {"solo1", "neutral"}),
    (("solo2",), None, {"solo1", "auto"}),                              # page closed: no function
])
def test_an_emotion_by_hand(presses, choice, lamps):
    show = started()
    for name in presses:
        show = play(show, 0.1, presses=(name,))
    assert show.choice == choice and show.feeling.emotion == (choice or "none")
    assert {k for k, on in d.leds(show, 1.0).items() if on and k in (*d.PADS, "feel")} == lamps


@pytest.mark.parametrize("read, expected", [
    (lambda cue: {"love": 0.8}, "love"), (lambda cue: {"love": 0.1}, "none"), (lambda cue: {}, "none"),
    (lambda cue: None, "none"), (lambda cue: {}["broken"], "none"),
])
def test_the_lyrics_of_a_known_song_give_the_emotion(repeated, monkeypatch, read, expected):
    song, library = repeated
    monkeypatch.setattr(d.emotion, "read", read)
    for h, show in d.timeline(song[8 * d.SR:30 * d.SR], library, SHOW_LOOKS):
        pass
    assert h.section[0] == "x" and show.feeling.emotion == expected


@pytest.mark.parametrize("modes", [["slices"], None])
def test_the_words_take_the_treatment_of_the_emotion(modes):
    nothing = types.SimpleNamespace(show=lambda image: None, keep=lambda: None, close=lambda: None)
    screen = Screen((320, 180), sender=nothing)
    words = d.Words(Stub(), v.Curator(log_file=None), screen)
    plain = screen.style["modes"]
    words.feel(["slices"])
    words.feel(modes)
    for role in ("hero", "line"):
        assert screen.style["modes"][role] == ({"loud": modes, "quiet": modes} if modes else plain[role])
    assert screen.style["modes"]["texture"] == plain["texture"]
    words.close()


@pytest.mark.parametrize("change, loads", [
    (lambda data: None, True),
    (lambda data: data["emotions"][0]["palettes"]["night"].update(bg="red"), False),
    (lambda data: data["emotions"][0]["transition"].update(mode="spin"), False),
    (lambda data: data["emotions"].pop(), False),
    (lambda data: data.pop("show"), False),
])
def test_wrong_emotion_settings_keep_the_old_ones(tmp_path, change, loads):
    path = feelings_file(tmp_path, change)
    assert (d.reloaded(d.FEELINGS, None, path, d.load_feelings)[0] is not d.FEELINGS) == loads


@pytest.fixture(scope="module")
def local_songs():
    folder = os.environ.get("VJ_TEST_MUSIC")
    songs = d.audio_files(folder) if folder else []
    if len(songs) < 12:
        pytest.skip("set VJ_TEST_MUSIC to a folder with 12 songs or more")
    return [d.decode(path, 120) for path in random.Random(1).sample(songs, 12)]


def test_fingerprint_finds_song_and_position(local_songs):
    known, unknown = local_songs[:8], local_songs[8:]
    periods = [60 / d.make_cue(a)["bpm"] for a in known]
    index = d.build_index({i: d.fingerprint(a) for i, a in enumerate(known)})
    rng = random.Random(2)
    found, errors, wrong = 0, [], 0
    for i, audio in enumerate(known):
        for _ in range(5):
            at = rng.randrange(0, len(audio) - 8 * d.SR)
            gain = rng.uniform(0.3, 1.0)
            hit = d.locate(index, *d.fingerprint(gain * audio[at:at + 8 * d.SR]))
            if hit:
                found += 1
                wrong += hit[0] != i
                if hit[0] == i:
                    errors.append((hit[1] - at / d.SR, periods[i]))
    false = sum(d.locate(index, *d.fingerprint(a[30 * d.SR:40 * d.SR])) is not None for a in unknown)
    exact = sum(abs(e) < 0.05 for e, _ in errors)
    on_beat = sum(abs(d.wrap(e, period)) < 0.05 for e, period in errors)        # an identical repetition
    print(f"\nfingerprint, 8 s excerpts: {found}/40 found, {wrong} wrong song, {exact}/{len(errors)} within 50 ms, "
          f"{on_beat}/{len(errors)} within 50 ms of a whole beat, {false}/{len(unknown)} unknown songs matched")
    assert wrong == 0 and false == 0 and found >= 36 and exact >= 0.8 * len(errors) and on_beat >= 0.95 * len(errors)
