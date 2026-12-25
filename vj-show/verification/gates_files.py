"""The gates that need no Magic: song memory (9), manual (10), words (14)."""
import json
import re
import sqlite3
from dataclasses import replace
from pathlib import Path

import numpy as np
from scipy.io import wavfile
from scipy.signal import resample_poly

import build
import director
import magicproj as m
import vocals

from . import HERE
from .devices import Playback
from .magic import SHOW, looks
from .measures import MIN_WORDS, locate_waveform, retime, verdict, word_score
from .songs import duration, excerpt, probe, samples, songs, stem, whole_stem


def hear(library, x, rate):
    """Feed recorded device audio to a fresh Listener -> (listener, seconds until a song was known)."""
    listener, down, known = director.Listener(dict(library)), director.Resampler(rate), None
    step = rate // 50
    for i in range(0, len(x), step):
        listener.feed(down.feed(x[i:i + step].astype(float)))
        if listener.song and known is None:
            known = (i + step) / rate
    return listener, known


def gate9(folder, audio):
    """A song heard once is recognised on replay, within 0.5 s."""
    if not audio.music:
        return "NOT PROVEN", {"reason": "needs --music FOLDER"}
    fit = (f for f in songs(audio.music) if 150 <= duration(f) <= 330)
    song, other = next(fit), next(fit)
    parts = [song, excerpt(folder, song, 60, 30), excerpt(folder, other, 60, 30)]
    with Playback() as playback:                            # one whole song, a part again, a part of another
        heard_once, again, stranger = (playback.play(audio, part) for part in parts)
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
               "kept_s": round(len(learned) / director.SR, 1), "file": song.name}

    def check(label, x, rate):
        """Error of the director's position at the end of x, against the waveform."""
        wavfile.write(folder / f"gate09_{label}.wav", rate, x.astype(np.float32))
        heard, known = hear(library, x, rate)
        part = resample_poly(x, director.SR, rate)
        at, match = locate_waveform(learned, part, director.SR)
        error = None if not heard.song else round(heard.length / director.SR + heard.offset - at - len(part) / director.SR, 3)
        numbers[label] = {"recognised": heard.song, "position_error_s": error, "known_after_s": known,
                          "true_position_s": round(at + len(part) / director.SR, 3), "waveform_match": round(match, 3)}
        return heard.song == key and match > 0.5 and abs(error) < 0.5

    start = int(20.013 * audio.rate)            # replayed from a file, as verification.md asks
    y = resample_poly(heard_once[start:start + 40 * audio.rate] * 0.5, 147, 160)
    y = y + rng.normal(0, 0.003, len(y))                 # another gain, noise, a 44.1 kHz device
    results = [check("replay_from_file", y, 44100), check("second_playback", again, audio.rate)]
    numbers["truth"] = "waveform position in the learned recording"
    t = np.arange(40 * audio.rate) / audio.rate              # an unknown song: new drums and notes
    notes = rng.choice(220 * 2 ** (np.arange(24) / 12), 160)[(t * 4).astype(int)]
    synthetic = 0.2 * np.sin(2 * np.pi * np.cumsum(notes) / audio.rate) + rng.normal(0, 0.2, len(t)) * np.exp(-(t % 0.47) * 25)
    strangers = {"another_song": stranger, "synthetic": synthetic,
                 "reversed": heard_once[20 * audio.rate:60 * audio.rate][::-1]}
    unknown = {name: hear(library, x, audio.rate)[0].song for name, x in strangers.items()}
    return verdict(all(results), not any(unknown.values()), unknown_recognised=unknown, **numbers)


def manual_problems(chosen):
    """Differences between looks.json, out/Show.magic and the manual."""
    if not SHOW.exists():
        return ["out/Show.magic is missing"]
    root = m.read(str(SHOW))
    size = tuple(int(v) for v in m.summary(root)["syphon"]["size"].split("x"))
    fresh, _ = build.build(chosen, size)
    ids = [x["id"] for x in chosen]
    out = ["looks.json has the id %s more than once" % i for i in sorted({i for i in ids if ids.count(i) > 1})]
    out += ["Show.magic differs from a fresh build: %s" % (d,) for d in m.diff(root, fresh)]
    manuals = [p for p in (HERE / "MANUAL.md", HERE.parent / "docs" / "vj-show" / "index.html") if p.exists()]
    if not manuals:
        return out + ["no manual (vj-show/MANUAL.md, docs/vj-show/index.html)"]
    text = "\n".join(p.read_text() for p in manuals).lower()
    built = [x.get("name") for x in m.scenes(root)][2:]
    for what, names in (("looks.json", ids), ("Show.magic", built)):
        missing = [n for n in names if n.lower() not in text]
        out += ["the manual does not name these looks of %s: %s" % (what, missing)] if missing else []
    if len(built) != len(chosen):
        out.append("Show.magic has %d looks, looks.json has %d" % (len(built), len(chosen)))
    return out


def gate10(folder, audio):
    """The manual matches the built .magic."""
    chosen = looks()
    problems = manual_problems(chosen)
    new = [p for p in manual_problems(chosen + [dict(chosen[0], id="added_without_build")]) if p not in problems]
    shown = problems if len(problems) < 5 else problems[:3] + problems[-1:]
    return verdict(not problems, bool(new), differences=len(problems), problems=[p[:200] for p in shown],
                   control_looks_changed_without_build=[p[:160] for p in new[:3]])


def index_options():
    """{} to use the offline lyric index of vocals.py as the show does; {"index": nothing} while it is locked by
    the program that builds it (the reason is then reported)."""
    if not vocals.LYRICS_DB.exists():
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
    index = {"index": Path("none")} if lyrics else index_options()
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
    heard = tuple(vocals.Word(100 + i / 2, 100.4 + i / 2, w, 0.95) for i, w in enumerate("fall in your arms".split()))
    sure = vocals.Phrase(heard, heard, level_db=-6.0)        # so that the check is never empty
    compared, holds = 0, True
    for phrase in [sure, *phrases]:
        loud, quiet = (vocals.decide(vocals.Memory(), replace(phrase, level_db=db), vocals.ShowState(), rules)[1]
                       for db in (-3.0, -24.0))
        if loud:
            compared += 1
            holds &= bool(quiet) and (quiet.role, quiet.text) == (loud.role, loud.text) and quiet.style != loud.style
    return holds and compared > 0, compared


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
    rng = np.random.default_rng(6)
    noise, _ = words_shown(folder, "words_noise", rng.normal(0, 0.1, 45 * audio.rate), audio.rate)
    scores, used, all_phrases, mismatched_lyrics_shown = {}, [], [], 0

    def judge(run, items, reference, offset):
        total, _, wrong = word_score([(i.words[0].start, i.text) for i in items], reference, offset)
        row = scores.setdefault(run, {"texts": 0, "words_shown": 0, "wrong": [], "proofs": set(), "styles": set()})
        row["texts"] += len(items)
        row["words_shown"] += total
        row["wrong"] += wrong
        row["proofs"] |= {i.proof for i in items}
        row["styles"] |= {i.style for i in items}

    sources = lyrics_from_files(folder, audio) if audio.music else ()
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
        judge("quiet_voice", words_shown(folder, f"words_quiet{n}", quiet, rate)[0], reference, offset)
        if stored := vocals.prepared(title):                # prepared songs
            curator = vocals.Curator(log_file=None)
            judge("prepared_song", [i for phrase in stored if (i := curator.consider(phrase))], reference, 0)
        if scores["song"]["words_shown"] >= 3 * MIN_WORDS or n == 5:
            break
    if not used:
        return "NOT PROVEN", {"reason": "no song with reference lyrics: give --music FOLDER",
                              "texts_shown_for_noise": len(noise)}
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
        numbers["reason"] = "director.py does not use vocals.py: what the screen shows is not this"
    return status, numbers


GATES = {9: gate9, 10: gate10, 14: gate14}
