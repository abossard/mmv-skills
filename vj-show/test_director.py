"""Run with: .venv/bin/python -m pytest vj-show/test_director.py -s"""
import io
import json
import random
import subprocess
from pathlib import Path

import numpy as np
import pytest
from scipy.io import wavfile

import director as d

LOOKS = {i: {"family": f} for i, f in enumerate(["void", "void", "grid", "tunnel", "fractal", "fluid", "particle",
                                                  "terrain", "optic", "ribbon", "signal"])}
DT = 1 / d.FPS


def play(show, beats, part="groove", presses=(), **first):
    """Step the show over `beats` beats at 120 BPM; `first` describes the event of the first tick."""
    start = show.since if not show.started else play.beat
    for i in range(int(beats * d.FPS / 2)):
        play.beat = start + i * 2 * DT
        heard = d.Heard(0, play.beat, 120, part, **(first if i == 0 else {}))
        show = d.step(show, heard, presses if i == 0 else (), LOOKS)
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
    rng = random.Random(seed)
    show, beat, bpm, part = d.Show(), 0.0, 126, "groove"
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
        if rng.random() < 0.004:
            presses = (rng.choice(list(d.BUTTONS)),)
        if event == "drop" or "mark" in presses:
            drop_at = beat
        show = d.step(show, d.Heard(0, beat, bpm, part, event, cued, next_drop), presses, LOOKS)
        x = d.xfade(show, beat)
        assert 0 <= x <= 1 and show.decks[0] != show.decks[1]
        if last_x is not None:
            if abs(x - last_x) > step / 2 + 1e-9:          # the shortest dissolve is 2 beats
                assert abs(x - last_x) == 1 and beat - drop_at <= 8, (tick, last_x, x)
                cuts += 1
            for deck, weight in ((0, 1 - last_x), (1, last_x)):
                if show.decks[deck] != last_decks[deck]:
                    assert weight == 0, (tick, deck, last_x, x)
        last_x, last_decks = x, show.decks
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


def test_learns_a_song_and_cuts_on_its_drop(tmp_path):
    audio, drop_s = synthetic_song()
    library = {}
    key, entry, _ = d.remember(library, audio, folder=tmp_path)
    assert abs(entry["cue"]["bpm"] - 128) < 0.1
    assert "drop" in [p for _, p in entry["cue"]["sections"]]
    library[key] = entry
    assert d.remember(library, audio, folder=tmp_path) is None
    assert d.load_library(tmp_path)[key]["cue"] == entry["cue"]
    previous, cuts = None, []
    for h, show in d.timeline(audio, library, LOOKS):
        if previous is not None and show.on_b != previous and show.change is None and abs(h.t - drop_s) < 4:
            cuts.append(h.t - drop_s)
        previous = show.on_b
    assert cuts and min(map(abs, cuts)) < 0.25, cuts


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
def test_index_prepares_a_folder(tmp_path, capsys, stems):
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

    d.index_folder(music.parent, data, network=False, jobs=2)
    library = d.load_library(data)
    cues = [e["cue"] for e in library.values()]
    assert len(library) == 3 and heard_live not in library and sum(len(c["files"]) for c in cues) == 4
    second = next(k for k, e in library.items() if any("song2" in f for f in e["cue"]["files"]))
    cue = library[second]["cue"]
    assert len(cue["marks"]) == 1 and abs(cue["first"] + cue["marks"][0] * 60 / cue["bpm"] - 35) < 1.5
    assert abs(cue["bpm"] - 128) < 0.1 and "drop" in [p for _, p in cue["sections"]]
    assert cue["grid"] == ("stems" if stems else "mix")
    assert cue["vocals"] == ([[pytest.approx(10, abs=0.3), pytest.approx(20, abs=0.3)]] if stems else None)
    hit = d.locate(d.index_of(library), *d.fingerprint(songs[1][10 * d.SR:18 * d.SR]))      # not in the edit
    assert hit[0] == second and abs(hit[1] - 10) < 0.05

    capsys.readouterr()
    d.index_folder(music.parent, data, network=False, jobs=2)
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


@pytest.mark.parametrize("vocals, fits, at_5, at_30", [
    (None, True, "la", "lo"),
    ([[0.5, 8]], False, "la", ""),
    ([[0.5, 8], [29, 40]], True, "la", "lo"),
])
def test_vocals_gate_lyrics(vocals, fits, at_5, at_30):
    cue = {"vocals": vocals, "lyrics": [(1.0, "la"), (30.0, "lo")]}
    assert d.lyrics_fit(cue["lyrics"], vocals) == fits
    assert (d.lyric_at(cue, 5), d.lyric_at(cue, 31)) == (at_5, at_30)


@pytest.fixture(scope="module")
def local_songs():
    try:
        songs = d.score_songs(12)
    except OSError:
        songs = []
    if len(songs) < 12:
        pytest.skip("needs a local VirtualDJ library")
    return [d.decode(path, 120) for path, _, _ in songs]


def test_fingerprint_finds_song_and_position(local_songs):
    known, unknown = local_songs[:8], local_songs[8:]
    periods = [period for _, period, _ in d.score_songs(12)]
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
