#!/usr/bin/env python3
"""Sung words from a live audio stream, and which of them may be shown.

    vocals = Vocals(online=True)           # returns at once, a child process loads the models
    vocals.feed(chunk, sample_rate)        # never blocks; chunk is (frames,) or (frames, channels)
    heard = vocals.poll()                  # never blocks; heard.presence .phrases .song
    vocals.hint("Artist", "Title")         # optional: a fingerprint named the song
    vocals.close()

    curator = Curator()                    # decides what to show (rules: words.json), learns in the show
    for phrase in heard.phrases:
        item = curator.consider(phrase, ShowState(chapter, tension, drop))     # Item or None
    curator.hide_that(); curator.more_words(); curator.fewer_words(); curator.new_song()

    words = confirmed(heard_words, lines, offset, least)    # database words of a known song that were heard

A phrase is shown only with proof that does not come from the model's own confidence: timed lyrics of the
song (then the database text is shown), a second transcriber that heard the same words, or a repeat.
Times are seconds from the first sample fed. Phrases arrive some seconds after they end.
The caller's script needs an `if __name__ == "__main__":` guard (the child is spawned).

CLI: vocals.py [FILE] [--variant NAME] [--compete NAME ...] [--lrc FILE] [--seconds N]
     vocals.py --download | --check | --build-lyrics-db | --prepare FOLDER [--limit N]
"""
from __future__ import annotations

import json
import multiprocessing as mp
import os
import queue
import re
import sqlite3
import threading
import time
import zlib
from collections import deque
from dataclasses import asdict, dataclass, field, replace
from difflib import SequenceMatcher
from itertools import groupby
from math import exp, gcd, log
from pathlib import Path

import numpy as np
from scipy.signal import resample_poly, stft

RULES = Path(__file__).resolve().parent / "words.json"
DATA = Path(__file__).resolve().parent / "data"
MODELS = DATA / "models"
PREPARED = DATA / "song-words"              # words of your own songs, made offline: vocals.py --prepare
PREPARE, PREPARE_CHECK = "gpu-turbo", "cpu-small"     # offline there is time for the best model
MIN_SONG_WORDS = 10                         # different words, from two phrases, before a song counts as found
SEARCH_SECONDS = 0.5                        # one offline query is stopped after this
LINE_MATCH = 0.6                            # share of a lyric line that must be heard before it is shown
LYRICS_DB = DATA / "lyrics.db"              # optional offline lyric search: setup.sh lyrics-db
LYRICS_DUMP = ("ernestchu/lrclib-20250319", 75)       # LRCLIB of March 2025 as parquet files


# ---- configuration: the one place to change the pipeline ----

@dataclass(frozen=True)
class Variant:
    engine: str                  # "cpp" (whisper.cpp, runs on CPU) or "mlx" (Metal GPU)
    repo: str
    file: str = ""               # cpp: the model file; mlx: empty, the whole repo
    audio_ctx: int = 0           # cpp: encoder frames, 50 per second; 512 is 4x faster and fits a phrase

    @property
    def gpu(self) -> bool:
        return self.engine == "mlx"


VARIANTS = {
    "cpu-small": Variant("cpp", "ggerganov/whisper.cpp", "ggml-small-q5_1.bin", audio_ctx=512),
    "cpu-base": Variant("cpp", "ggerganov/whisper.cpp", "ggml-base.bin"),
    "gpu-turbo": Variant("mlx", "mlx-community/whisper-large-v3-turbo"),
}
ACTIVE = "cpu-small"                        # its words are shown
VERIFY = "cpu-base"                         # second opinion for the agreement proof

TAGGER = ("mispeech/ced-mini", "model.onnx")
METER_REPO = "csukuangfj/sherpa-onnx-spleeter-2stems-int8"      # light stem model, measures the vocal level
METER_FILES = ("vocals.int8.onnx", "accompaniment.int8.onnx")
VOICE_CLASSES = [27, 28, 30, 32, 33, 34, 35, 36]     # AudioSet singing, choir, chant, rap
CALIBRATION = (0.743, 7.782)                  # slope and offset from tagger log-odds to probability
RATE = 16000
HOP = 0.5                                   # seconds between presence updates
WINDOW = 1.0                                # seconds the tagger hears
PHRASE_ON, PHRASE_OFF = 0.6, 0.4
PHRASE_MIN, PHRASE_MAX = 1.0, 8.0
PRE_ROLL = 0.75

MIN_PHRASE_CONFIDENCE = 0.4                 # below this a phrase is noise, not even logged
MAX_WORDS_PER_SECOND = 5.0
MAX_REPEATS = 6
NOT_LYRICS = re.compile(r"thank(s| you) for watching|subscribe|subtitles? by|amara\.org|see you (next|in the next)", re.I)
MIN_KEYWORD_CONFIDENCE = 0.6
MAX_KEYWORDS = 3
FILLER = set("""a an and are as at be been but by can cause could did do does don dont for from get gonna got had has have
he her here hey him his how i if im in into is it its ive just know la let like me my na no not now of oh ohh on one or
our out ooh put say see she so some than that thats the their them then there these they this those till to too uh
up us very wanna want was we were what when where which who why will with would yeah yes you your youre""".split())

FIND_ONLINE = True                          # sends heard lyric lines to api.audd.io and song names to lrclib.net
AUDD_TOKEN = os.environ.get("AUDD_TOKEN", "test")
AGENT = {"User-Agent": "vj-show-vocals/0.1"}


@dataclass(frozen=True)
class Word:
    start: float
    end: float
    text: str
    confidence: float


@dataclass(frozen=True)
class Song:
    artist: str
    title: str
    offset: float                # position in the song = stream time + offset
    matched: int                 # different heard words found in these lyrics


@dataclass(frozen=True)
class Phrase:
    words: tuple[Word, ...]                  # as the active transcriber heard them
    second: tuple[Word, ...] = ()            # as the verifying transcriber heard them
    lyric: tuple[Word, ...] = ()             # database words of the found song, at the heard times
    level_db: float = 0.0                    # vocal level relative to the mix
    presence: float = 1.0                    # mean tagger probability
    clarity: float = 1.0                     # 0 noise .. 1 tonal voice


@dataclass
class Heard:
    presence: float = 0.0
    phrases: list[Phrase] = field(default_factory=list)
    song: Song | None = None
    now: float = 0.0                        # stream seconds fed so far


@dataclass(frozen=True)
class ShowState:
    chapter: str = ""
    tension: float = 0.0
    drop: float = 0.0


@dataclass(frozen=True)
class Item:
    """One thing to show."""
    role: str                    # "hero" one word, "line" the phrase, "texture" keywords in the background
    text: str
    words: tuple[Word, ...]      # times are stream seconds
    at: float                    # stream second the phrase ended
    hold: float                  # seconds on screen
    style: str                   # from the vocal level: words.json "style"
    brightness: float            # 0..1, from the vocal level
    trust: float                 # 0..1
    proof: str                   # "lyrics", "agreement", "repeat" or a "+" combination


@dataclass(frozen=True)
class Memory:
    """What the policy learned. A value: decide() returns a new one."""
    session: tuple[float, ...] = ()                   # lowest word confidence of recent phrases
    song: tuple[float, ...] = ()
    pairs: tuple[tuple[str, float], ...] = ()         # word pairs heard, and when
    banned: frozenset[str] = frozenset()
    shown: tuple[str, ...] = ()
    shown_at: float = -1e9
    strictness: float | None = None                   # None: as in words.json


# ---- calculations ----

def probability(score: float) -> float:
    score = min(max(score, 1e-6), 1 - 1e-6)
    slope, offset = CALIBRATION
    return 1 / (1 + exp(-(slope * log(score / (1 - score)) + offset)))


def to_rate(samples: np.ndarray, rate: int, target: int = RATE) -> np.ndarray:
    common = gcd(target, rate)
    return resample_poly(samples, target // common, rate // common).astype(np.float32)


def quietest(samples: np.ndarray, rate: int, tail: float = 2.0) -> int:
    """Index of the quietest 100 ms inside the last `tail` seconds: the place to cut a long phrase."""
    block = rate // 10
    first = max(0, len(samples) - int(tail * rate))
    power = [np.mean(samples[i:i + block] ** 2) for i in range(first, len(samples) - block + 1, block)]
    return first + int(np.argmin(power)) * block + block // 2 if power else len(samples)


def plain(text: str) -> list[str]:
    return re.sub(r"[^\w\s]", "", re.sub(r"\[.*?\]", " ", text.lower().replace("-", " "))).split()


def trusted(words: list[Word]) -> list[Word]:
    """Drop notes and what is clearly invented. What may be shown is decided later by decide()."""
    spoken, note = [], False
    for w in words:                      # "(upbeat music)", "[Music]", "*laughs*" describe, they are not sung
        note = note or w.text[0] in "[(*"
        if not note and plain(w.text):
            spoken.append(w)
        note = note and w.text[-1] not in "])*"
    words = spoken
    if not words or NOT_LYRICS.search(" ".join(w.text for w in words)):
        return []
    seconds = max(words[-1].end - words[0].start, 1.0)
    if np.mean([w.confidence for w in words]) < MIN_PHRASE_CONFIDENCE or len(words) / seconds > MAX_WORDS_PER_SECOND:
        return []
    run = 1
    for previous, w in zip(words, words[1:]):
        run = run + 1 if plain(w.text) == plain(previous.text) else 1
        if run > MAX_REPEATS:            # a decoder loop
            return []
    return words


def key(word: Word | str) -> str:
    return "".join(plain(word if isinstance(word, str) else word.text))


def keywords(words: list[Word]) -> list[Word]:
    """The few words of a phrase that carry meaning, in time order."""
    best: dict[str, Word] = {}
    for w in words:
        k = key(w)
        if len(k) > 2 and k not in FILLER and w.confidence >= MIN_KEYWORD_CONFIDENCE:
            if k not in best or w.confidence > best[k].confidence:
                best[k] = w
    top = sorted(best.values(), key=lambda w: -w.confidence)[:MAX_KEYWORDS]
    return sorted(top, key=lambda w: w.start)


# ---- the show policy (pure) ----

def pairs_of(words) -> list[str]:
    keys = [key(w) for w in words]
    return [f"{a} {b}" for a, b in zip(keys, keys[1:])]


def lines_of(words: tuple[Word, ...], gap: float) -> list[tuple[Word, ...]]:
    """Sung lines: a pause or punctuation ends one."""
    lines: list[list[Word]] = []
    for w in words:
        if not lines or w.start - lines[-1][-1].end > gap or lines[-1][-1].text[-1] in ".,;:!?":
            lines.append([])
        lines[-1].append(w)
    return [tuple(line) for line in lines]


def prove(phrase: Phrase, memory: Memory, rules: dict, bar: float, now: float) -> tuple[str, tuple[Word, ...], str]:
    """(proof, words to show, "") or ("", (), why not). One doubtful word hides its whole line."""
    proof = rules["proof"]
    if "lyrics" in proof["accept"] and phrase.lyric:
        if any(key(w) in memory.banned for w in phrase.lyric):
            return "", (), "banned by the operator"
        return "lyrics", phrase.lyric, ""
    old = {p for p, at in memory.pairs if now - at > proof["repeat_seconds"]}
    found, why = [], []
    for line in lines_of(phrase.words, proof["line_gap_seconds"]):
        said = " ".join(w.text for w in line)
        if len(line) < proof["min_words"]:
            why.append(f"'{said}': too short")
            continue
        # the model is always unsure of the very first word it writes, so that word has its own bar
        doubtful = [f"{w.text} {w.confidence:.2f}" for w in line if key(w) in memory.banned or w.confidence <
                    (min(bar, proof["first_word_confidence"]) if w is phrase.words[0] else bar)]
        if doubtful:
            why.append(f"'{said}': doubtful {', '.join(doubtful)} (bar {bar:.2f})")
            continue
        checks = {
            "agreement": all(any(key(w) == key(v) and abs(w.start - v.start) <= proof["agreement_seconds"]
                                 for v in phrase.second) for w in line),
            "repeat": bool(pairs_of(line)) and all(p in old for p in pairs_of(line)),
        }
        wanted = next((a for a in proof["accept"] if all(checks.get(c) for c in a.split("+"))), None)
        if wanted:
            found.append((wanted, line))
        else:
            why.append(f"'{said}': no independent proof (" + ", ".join(c for c, ok in checks.items() if not ok) + ")")
    if not found:
        return "", (), "; ".join(why)
    wanted, line = max(found, key=lambda f: len(f[1]))
    return wanted, line, ""


def decide(memory: Memory, phrase: Phrase, state: ShowState, rules: dict) -> tuple[Memory, Item | None, str]:
    """The show policy: (new memory, what to show or None, the reason)."""
    if not phrase.words:
        return memory, None, "no words"
    now = phrase.words[-1].end
    learn, roles, noise = rules["learn"], rules["roles"], rules["noise"]
    strictness = learn["strictness"] if memory.strictness is None else memory.strictness
    history = memory.song if len(memory.song) >= 8 else memory.session
    bar = rules["proof"]["min_confidence"]
    if len(history) >= 8:                        # learned: what a sure phrase looks like in this song
        bar = max(bar, float(np.quantile(history, strictness)))
    lowest = min(w.confidence for w in phrase.words[1:] or phrase.words)
    learned = replace(memory, session=(*memory.session, lowest)[-learn["history"]:],
                      song=(*memory.song, lowest)[-learn["history"]:],
                      pairs=(*memory.pairs, *((p, now) for p in pairs_of(phrase.words)))[-10 * learn["history"]:])

    if phrase.presence < noise["min_presence"]:
        return learned, None, f"no clear voice: presence {phrase.presence:.2f}"
    if phrase.clarity < noise["min_clarity"]:
        return learned, None, f"noisy: clarity {phrase.clarity:.2f}"
    proof, words, why = prove(phrase, memory, rules, bar, now)
    if not proof:
        return learned, None, why

    trust = 1.0 if proof == "lyrics" else float(np.mean([w.confidence for w in words]))
    keyed = keywords(list(words))
    hero, line, gap = roles["hero"], roles["line"], now - memory.shown_at
    drop = state.drop > hero["drop"]
    peak = drop or state.tension > hero["tension"]
    if keyed and ((peak and gap >= roles["min_gap"] / 2) or (trust >= hero["min_trust"] and gap >= hero["min_gap"])):
        role, chosen, hold = "hero", (max(keyed, key=lambda w: w.confidence),), hero["hold"]
    elif gap < roles["min_gap"]:
        return learned, None, f"only {gap:.1f} s after the last words"
    elif drop:
        return learned, None, "drop: hero words only"
    elif len(words) >= line["min_words"]:
        role, chosen = "line", words
        hold = min(line["hold_max"], max(line["hold_min"], 1.0 + line["hold_per_word"] * len(words)))
    elif keyed:
        role, chosen, hold = "texture", tuple(keyed), roles["texture"]["hold"]
    else:
        return learned, None, "only filler words"
    style = next(s for s in rules["style"] if phrase.level_db <= s.get("max_level_db", float("inf")))
    item = Item(role, " ".join(w.text for w in chosen), chosen, now, hold, style["name"], style["brightness"],
                round(trust, 2), proof)
    return replace(learned, shown=tuple(key(w) for w in chosen), shown_at=now), item, f"{proof} -> {role}"


def align(reference: list[str], hypothesis: list[str]) -> tuple[int, int]:
    """(word edit errors, correct words)."""
    row = [(j, 0) for j in range(len(hypothesis) + 1)]
    for i, r in enumerate(reference, 1):
        previous, row[0] = row[0], (i, 0)
        for j, h in enumerate(hypothesis, 1):
            same = r == h
            options = [(previous[0] + (not same), previous[1] + same), (row[j][0] + 1, row[j][1]),
                       (row[j - 1][0] + 1, row[j - 1][1])]
            previous, row[j] = row[j], min(options, key=lambda o: (o[0], -o[1]))
    return row[-1]


def written(line: str) -> list[str]:
    """The words of a lyric line as written, without [..] notes, brackets and note signs."""
    return [w for w in re.sub(r"\[.*?\]|[()\u266a]", " ", line).split() if plain(w)]


def parse_lrc(text: str) -> list[tuple[float, list[str]]]:
    """[(line start, words as written)] without [..] notes."""
    lines = re.findall(r"\[(\d+):(\d+(?:\.\d+)?)\]([^\n]*)", text)
    out = []
    for m, s, line in lines:
        words = written(line)
        if words:
            out.append((int(m) * 60 + float(s), words))
    return out


def timed(lyrics: list[tuple[float, list[str]]]) -> list[tuple[str, float]]:
    """[(word, estimated time)]: LRC times lines only, a sung word takes about 0.4 s."""
    out = []
    for i, (at, line) in enumerate(lyrics):
        room = lyrics[i + 1][0] - at if i + 1 < len(lyrics) else 0.4 * len(line)
        step = min(0.4, room / len(line))
        out += [(word, at + step * k) for k, word in enumerate(line)]
    return out


def place(phrase: list[Word], lyrics: list[tuple[float, list[str]]]) -> tuple[list[str], float]:
    """(matched words, offset) of a heard phrase in timed lyrics. Only runs of two or more words count."""
    heard = [(key(w), w.start) for w in phrase]
    flat = [(key(word), at) for word, at in timed(lyrics)]
    blocks = SequenceMatcher(None, [h[0] for h in heard], [f[0] for f in flat], autojunk=False).get_matching_blocks()
    blocks = [b for b in blocks if b.size >= 2]
    if not blocks:
        return [], 0.0
    longest = max(blocks, key=lambda b: b.size)
    return [heard[b.a + i][0] for b in blocks for i in range(b.size)], flat[longest.b][1] - heard[longest.a][1]


# ---- the curator: the policy with its memory, the rules file, operator feedback and a log ----

class Curator:
    def __init__(self, rules: Path = RULES, log_file: Path | None = DATA / "words-decisions.jsonl"):
        self.path, self.log_file = rules, log_file
        self.memory, self.rules, self.read_at = Memory(), None, 0.0
        self._reload()

    def _reload(self):
        """words.json can be edited during the show; a broken or missing file keeps the last good rules."""
        try:
            changed = self.path.stat().st_mtime
            if changed != self.read_at:
                self.rules = json.loads(self.path.read_text())
                self._log({"rules": "loaded"})
            self.read_at = changed
        except (OSError, ValueError) as error:
            if self.rules is None:
                raise
            self._log({"rules": f"not loaded, keeping the old ones: {error}"})

    def consider(self, phrase: Phrase, state: ShowState = ShowState()) -> Item | None:
        self._reload()
        self.memory, item, reason = decide(self.memory, phrase, state, self.rules)
        self._log({"heard": [(w.text, round(w.confidence, 2)) for w in phrase.words],
                   "second": " ".join(w.text for w in phrase.second), "lyric": " ".join(w.text for w in phrase.lyric),
                   "level_db": phrase.level_db, "presence": phrase.presence, "clarity": phrase.clarity,
                   "state": asdict(state), "show": item.text if item else None, "reason": reason})
        return item

    def _tune(self, direction: int, action: str):
        learn = self.rules["learn"]
        now = learn["strictness"] if self.memory.strictness is None else self.memory.strictness
        self.memory = replace(self.memory, strictness=min(0.9, max(0.0, now + direction * learn["step"])))
        self._log({"operator": action, "strictness": self.memory.strictness, "banned": sorted(self.memory.banned)})

    def banned(self, text: str) -> bool:
        return any(key(w) in self.memory.banned for w in text.split())

    def hide_that(self, text: str | None = None):
        """text = what is on screen; None: the last decided words."""
        words = self.memory.shown if text is None else filter(None, map(key, text.split()))
        self.memory = replace(self.memory, banned=self.memory.banned | set(words))
        self._tune(1, "hide_that")

    def more_words(self):
        self._tune(-1, "more_words")

    def fewer_words(self):
        self._tune(1, "fewer_words")

    def new_song(self):
        self.memory = replace(self.memory, song=())

    def _log(self, entry: dict):
        if self.log_file:
            self.log_file.parent.mkdir(parents=True, exist_ok=True)
            with open(self.log_file, "a") as out:
                out.write(json.dumps({"time": round(time.time(), 1), **entry}) + "\n")


def align_lines(heard: list[Word], lines: list[tuple[float, list[str]]], least: int = 2,
                heard_only: bool = False) -> list[list[Word]]:
    """The database's lines that the heard words confirm, with heard word times: whole (other times
    interpolated), or with `heard_only` the longest row of `least` or more words that were all heard."""
    flat = [(n, word) for n, (_, line) in enumerate(lines) for word in line]
    matcher = SequenceMatcher(None, [key(w) for _, w in flat], [key(w) for w in heard], autojunk=False)
    at = {b.a + i: heard[b.b + i] for b in matcher.get_matching_blocks() for i in range(b.size)}
    out, first = [], 0
    for _, line in lines:
        known = {k: at[first + k] for k in range(len(line)) if first + k in at}
        first += len(line)
        if heard_only:
            rows = ([k for _, k in row] for _, row in groupby(enumerate(sorted(known)), lambda p: p[1] - p[0]))
            row = max(rows, key=len, default=[])
            if len(row) >= least:
                out.append([Word(known[k].start, known[k].end, line[k], 1.0) for k in row])
            continue
        if len(known) < max(least, LINE_MATCH * len(line)):
            continue
        starts = np.interp(range(len(line)), list(known), [w.start for w in known.values()])
        starts = [start - 0.3 * max(0, min(known) - k) + 0.3 * max(0, k - max(known)) for k, start in enumerate(starts)]
        out.append([Word(round(float(a), 2), round(float(known[k].end if k in known else a + 0.3), 2), text, 1.0)
                    for k, (a, text) in enumerate(zip(starts, line))])
    return out


def near(heard: list[Word], lines: list[tuple[float, list[str]]], offset: float) -> list[tuple[float, list[str]]]:
    """The lines that `offset` (song position - stream time) puts at these heard words."""
    first, last = heard[0].start + offset, heard[-1].end + offset
    return [(at, line) for at, line in lines if first - 8 <= at <= last + 2]


def confirmed(heard: list[Word], lines: list[tuple[float, list[str]]], offset: float, least: int) -> tuple[Word, ...]:
    """Database words to show for heard words, from one line that `offset` (song position - stream time) puts at
    this moment. Each word shown was heard there: a position alone shows nothing."""
    found = align_lines(heard, near(heard, lines, offset), least, heard_only=True)
    return tuple(max(found, key=len)) if found else ()


# ---- the lyric finder (actions: disk and network) ----

def _get_json(url: str, params: dict):
    from urllib.parse import urlencode
    from urllib.request import Request, urlopen
    with urlopen(Request(f"{url}?{urlencode(params)}", headers=AGENT), timeout=8) as reply:
        return json.load(reply)


class LyricIndex:
    """Offline full-text search over timed lyrics of millions of songs."""

    def __init__(self, path: Path = LYRICS_DB, write: bool = False):
        self.db = sqlite3.connect(path if write else f"file:{path}?mode=ro", uri=not write)
        if write:
            self.db.executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS songs(id INTEGER PRIMARY KEY, artist TEXT, title TEXT, lrc BLOB, k TEXT UNIQUE);
            CREATE VIRTUAL TABLE IF NOT EXISTS words USING fts5(text, content='');
            CREATE TABLE IF NOT EXISTS parts(n INTEGER PRIMARY KEY);""")

    def add(self, rows) -> None:
        """rows of (artist, title, synced lyrics); the first version of a song wins."""
        for artist, title, lrc in rows:
            done = self.db.execute("INSERT OR IGNORE INTO songs(artist, title, lrc, k) VALUES (?,?,?,?)",
                                   (artist, title, zlib.compress(lrc.encode(), 1), f"{key(artist)}|{key(title)}"))
            if done.rowcount:                                # plain() drops the [mm:ss] marks
                self.db.execute("INSERT INTO words(rowid, text) VALUES (?,?)", (done.lastrowid, " ".join(plain(lrc))))

    def find(self, heard: list[str], limit: int = 5) -> list[tuple[str, str, str]]:
        """Songs that contain any four heard words in a row. Runs of small words only are not searched."""
        said = [t for w in heard for t in plain(w)]
        fours = [said[i:i + 4] for i in range(len(said) - 3)]
        runs = " OR ".join(f'"{" ".join(four)}"' for four in fours if len(set(four) - FILLER) >= 2)
        if not runs:
            return []
        deadline = time.monotonic() + SEARCH_SECONDS
        self.db.set_progress_handler(lambda: time.monotonic() > deadline, 10000)
        try:
            rows = self.db.execute("SELECT artist, title, lrc FROM words JOIN songs ON songs.id = words.rowid "
                                   "WHERE words MATCH ? ORDER BY rank LIMIT ?", (runs, limit)).fetchall()
        except sqlite3.OperationalError:            # too slow or the index is being written
            return []
        return [(a, t, zlib.decompress(lrc).decode()) for a, t, lrc in rows]


def build_lyric_index():
    """Download the dump file by file, keep artist, title and timed lyrics, delete the file. Safe to restart."""
    import pyarrow.parquet as pq
    from huggingface_hub.file_download import hf_hub_download
    repo, count = LYRICS_DUMP
    index, temporary = LyricIndex(write=True), DATA / "dump"
    for n in range(count):
        if index.db.execute("SELECT 1 FROM parts WHERE n = ?", (n,)).fetchone():
            continue
        path = hf_hub_download(repo, f"data/train-{n:05d}-of-{count:05d}.parquet", repo_type="dataset",
                               local_dir=temporary)
        for batch in pq.ParquetFile(path).iter_batches(20000, columns=["artist_name", "name", "synced_lyrics"]):
            index.add((a, t, lrc) for a, t, lrc in zip(*(batch.column(i).to_pylist() for i in range(3)))
                      if a and t and lrc)
        index.db.execute("INSERT INTO parts VALUES (?)", (n,))
        index.db.commit()
        os.remove(path)
        print(f"lyric index {n + 1}/{count}: {index.db.execute('SELECT max(id) FROM songs').fetchone()[0]} songs", flush=True)


class Finder:
    """Matches heard phrases to timed lyrics: saved lyrics, then the offline index, then an online search."""

    def __init__(self, folder: Path = DATA / "heard-lyrics", online: bool = FIND_ONLINE, index: Path = LYRICS_DB):
        self.folder, self.online = folder, online
        self.index = LyricIndex(index) if index.exists() else None
        self.known = {tuple(d["song"]): parse_lrc(d["lrc"])
                      for d in (json.loads(p.read_text()) for p in folder.glob("*.json"))}
        self.phrases: deque[list[Word]] = deque(maxlen=6)
        self.jobs: queue.Queue | None = None

    def background(self):
        """From now on online lookups run in their own thread: add() and hint() do not wait for the network."""
        self.jobs = queue.Queue()
        threading.Thread(target=self._work, daemon=True).start()

    def _work(self):
        while True:
            job, args = self.jobs.get()
            try:
                job(*args)
            except Exception as error:
                print(f"vocals: lyric lookup failed: {type(error).__name__}: {error}", flush=True)

    def _online(self, job, *args):
        if self.jobs is None:
            job(*args)
        elif job != self.search or self.jobs.empty():          # a heard line waits only when nothing else does
            self.jobs.put((job, args))

    def hint(self, artist: str, title: str):
        self._online(self.fetch, artist, title)

    def search(self, line: str):
        reply = _get_json("https://api.audd.io/findLyrics/", {"q": line, "api_token": AUDD_TOKEN})
        for hit in (reply.get("result") or [])[:3]:
            self.fetch(hit["artist"], hit["title"])

    def fetch(self, artist: str, title: str):
        if (artist, title) in self.known or not self.online:
            return
        title_only = re.split(r" - | \(", title)[0]
        hits = _get_json("https://lrclib.net/api/search", {"track_name": title_only, "artist_name": artist.split(",")[0]})
        lrc = next((h["syncedLyrics"] for h in hits if h.get("syncedLyrics")), None)
        if lrc:
            self.known[artist, title] = parse_lrc(lrc)
            self.folder.mkdir(parents=True, exist_ok=True)
            name = re.sub(r"\W+", "_", f"{artist} {title}")[:100]
            (self.folder / f"{name}.json").write_text(json.dumps({"song": [artist, title], "lrc": lrc}))

    def best(self) -> Song | None:
        found = None
        for (artist, title), lyrics in list(self.known.items()):       # a lookup may add one meanwhile
            places = [place(p, lyrics) for p in self.phrases]
            strong = [(words, offset) for words, offset in places if len(words) >= 3]
            if not any(len(words) >= 3 for words, _ in places[-3:]):     # not heard lately: another song plays
                continue
            # a repeated line can sit at two offsets: take the one most phrases agree on, newest first.
            # one common line, or the same few words again and again, are no proof of a song
            agreeing = [[words for words, x in strong if abs(x - o) < 4] for _, o in reversed(strong)]
            distinct = [len({w for words in group for w in words}) if len(group) >= 2 else 0 for group in agreeing]
            best = max(range(len(distinct)), key=distinct.__getitem__)
            if distinct[best] >= MIN_SONG_WORDS and (found is None or distinct[best] > found.matched):
                found = Song(artist, title, round(strong[::-1][best][1], 2), distinct[best])
        return found

    def add(self, phrase: list[Word]) -> Song | None:
        self.phrases.append(phrase)
        song = self.best()
        if song is None and self.index:
            for artist, title, lrc in self.index.find([w.text for w in phrase]):
                self.known[artist, title] = parse_lrc(lrc)
            while len(self.known) > 100:                     # candidates, oldest first
                del self.known[next(iter(list(self.known)))]
            song = self.best()
        if song is None and self.online and len(phrase) >= 5:
            self._online(self.search, " ".join(w.text for w in phrase))
            song = self.best()
        return song


# ---- models ----

def model_path(repo: str, file: str) -> Path:
    folder = MODELS / repo.split("/")[1]
    path = folder / (file or "weights.safetensors")
    if not (path.exists() or (not file and (folder / "weights.npz").exists())):
        raise FileNotFoundError(f"model missing: {path} (run vj-show/setup.sh install)")
    return folder / file if file else folder


def download():
    from huggingface_hub import snapshot_download
    wanted = [TAGGER] + [(METER_REPO, f) for f in METER_FILES] + [(v.repo, v.file) for v in VARIANTS.values()]
    for repo, file in wanted:
        print(snapshot_download(repo, allow_patterns=[file] if file else None, local_dir=MODELS / repo.split("/")[1]))


class Tagger:
    def __init__(self):
        import onnxruntime as ort
        options = ort.SessionOptions()
        options.intra_op_num_threads = 1
        self.session = ort.InferenceSession(str(model_path(*TAGGER)), options, providers=["CPUExecutionProvider"])

    def __call__(self, audio: np.ndarray) -> float:
        scores = self.session.run(None, {"waveform": audio.astype(np.float32)[None]})[0][0]
        return probability(float(scores[VOICE_CLASSES].max()))


class Meter:
    """Vocal level relative to the mix and clarity of the voice, from a light stem model on the CPU."""

    def __init__(self):
        import onnxruntime as ort
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        self.nets = [ort.InferenceSession(str(model_path(METER_REPO, f)), options, providers=["CPUExecutionProvider"])
                     for f in METER_FILES]

    def __call__(self, audio: np.ndarray, rate: int) -> tuple[float, float]:
        audio = to_rate(audio, rate, 44100)
        audio = np.pad(audio, (0, max(0, 4096 - len(audio))))
        spectrum = stft(audio, nperseg=4096, noverlap=3072)[2][:1024]
        frames = spectrum.shape[1]
        magnitude = np.pad(np.abs(spectrum).T * 2048.0, ((0, -frames % 512), (0, 0))).astype(np.float32)
        magnitude = np.stack([magnitude, magnitude]).reshape(2, -1, 512, 1024)
        voice, rest = (net.run(None, {net.get_inputs()[0].name: magnitude})[0][0].reshape(-1, 1024)[:frames] ** 2
                       for net in self.nets)
        power = np.abs(spectrum).T ** 2 * ((voice + 5e-11) / (voice + rest + 1e-10)) ** 2
        level = 10 * np.log10((power.sum() + 1e-10) / (np.sum(np.abs(spectrum) ** 2) + 1e-10))
        band = power[:, 19:372] + 1e-12                      # 200 Hz to 4 kHz
        loud = band.sum(1) >= np.median(band.sum(1))
        flatness = np.mean(np.exp(np.log(band[loud]).mean(1)) / band[loud].mean(1))
        return float(level), float(1 - flatness)


class Transcriber:
    def __init__(self, name: str, language: str = "en", threads: int = 4):
        self.variant, self.language = VARIANTS[name], language
        path = str(model_path(self.variant.repo, self.variant.file))
        if self.variant.engine == "cpp":
            from pywhispercpp.model import Model
            self.model = Model(path, context_params={"use_gpu": False}, n_threads=threads,
                               redirect_whispercpp_logs_to=None, print_progress=False, print_realtime=False)
        else:
            self.model = path

    def raw(self, audio: np.ndarray) -> list[tuple[float, float, str, float]]:
        audio = np.pad(audio, (0, max(0, int(1.1 * RATE) - len(audio)))).astype(np.float32)
        if self.variant.engine == "cpp":
            segments = self.model.transcribe(audio, extract_probability=True, language=self.language,
                                             audio_ctx=self.variant.audio_ctx,
                                             token_timestamps=True, max_len=1, split_on_word=True, no_context=True,
                                             suppress_nst=True, temperature_inc=0.0)
            return [(s.t0 / 100, s.t1 / 100, s.text.strip(), float(s.probability)) for s in segments if s.text.strip()]
        import mlx_whisper
        result = mlx_whisper.transcribe(audio, path_or_hf_repo=self.model, language=self.language, word_timestamps=True,
                                        condition_on_previous_text=False, temperature=0.0)
        return [(w["start"], w["end"], w["word"].strip(), float(w["probability"]))
                for s in result["segments"] for w in s["words"]]

    def __call__(self, audio: np.ndarray, start: float) -> list[Word]:
        return trusted([Word(start + a, start + b, text, p) for a, b, text, p in self.raw(audio)])


# ---- stream state ----

class Listener:
    """Turns a stream into presence values and vocal phrases. Synchronous: push audio, get events."""

    def __init__(self, tagger):
        self.tagger = tagger
        self.rate = 0
        self.audio = np.zeros(0, np.float32)
        self.first = 0              # stream index of audio[0]
        self.hops = 0
        self.phrase = None          # stream index where the open phrase starts
        self.quiet = 0
        self.values = deque(maxlen=int(PHRASE_MAX / HOP))

    def push(self, chunk: np.ndarray, rate: int, position: int | None = None):
        """Yield ("presence", time, value) and ("phrase", start_time, (samples at `rate`, mean presence))."""
        chunk = np.asarray(chunk, np.float32)
        chunk = chunk.mean(axis=1) if chunk.ndim == 2 else chunk
        if rate != self.rate:
            self.__init__(self.tagger)
            self.rate = rate
        if position is not None:     # the caller's queue dropped audio: keep the clock right
            gap = min(position - self.first - len(self.audio), int(PHRASE_MAX * rate))
            if gap > 0:
                self.audio = np.concatenate([self.audio, np.zeros(gap, np.float32)])
                self.first = position - len(self.audio)
        self.audio = np.concatenate([self.audio, chunk])
        step = int(HOP * rate)
        while self.first + len(self.audio) >= (self.hops + 1) * step:
            self.hops += 1
            yield from self._hop(self.hops * step)
        keep_from = self.first + len(self.audio) - int((PHRASE_MAX + WINDOW) * rate)
        if keep_from > self.first:
            self.audio = self.audio[keep_from - self.first:]
            self.first = keep_from

    def _slice(self, start: int, end: int) -> np.ndarray:
        return self.audio[max(0, start - self.first):max(0, end - self.first)]

    def _hop(self, end: int):
        window = self._slice(end - int(WINDOW * self.rate), end)
        value = self.tagger(to_rate(window, self.rate)) if np.abs(window).max(initial=0) > 1e-3 else 0.0
        yield ("presence", end / self.rate, value)
        self.values.append(value)
        if self.phrase is None:
            if value >= PHRASE_ON:
                self.phrase = max(self.first, end - int((HOP + PRE_ROLL) * self.rate))
                self.quiet = 0
            return
        self.quiet = self.quiet + 1 if value < PHRASE_OFF else 0
        ended = self.quiet >= 2
        if not ended and end - self.phrase < PHRASE_MAX * self.rate:
            return
        cut = end if ended else self.phrase + quietest(self._slice(self.phrase, end), self.rate)
        if cut - self.phrase >= PHRASE_MIN * self.rate:
            sung = list(self.values)[-max(1, round((cut - self.phrase) / self.rate / HOP)):]
            sung = [v for v in sung if v >= PHRASE_OFF] or sung      # the closing quiet hops do not count
            yield ("phrase", self.phrase / self.rate, (self._slice(self.phrase, cut).copy(), float(np.mean(sung))))
        self.phrase = None if ended else cut


# ---- competing variants ----

class Scoreboard:
    """Runs variants on the same phrases and keeps their words and costs."""

    def __init__(self, names: list[str], language: str = "en"):
        self.runners = {n: Transcriber(n, language) for n in names}
        self.words = {n: [] for n in names}
        self.cost = {n: [] for n in names}      # (audio seconds, wall seconds, cpu seconds)

    def hear(self, name: str, audio: np.ndarray, start: float) -> list[Word]:
        wall, cpu = time.perf_counter(), time.process_time()
        words = self.runners[name](audio, start)
        self.cost[name].append((len(audio) / RATE, time.perf_counter() - wall, time.process_time() - cpu))
        self.words[name] += words
        return words

    def table(self, lyrics: list[str] | None = None) -> list[dict]:
        rows = []
        for name, words in self.words.items():
            if not self.cost[name]:
                continue
            audio, wall, cpu = np.array(self.cost[name]).T
            said = [t for w in words for t in plain(w.text)]
            row = {"variant": name, "phrases": len(audio), "words": len(said),
                   "delay_s": round(float(np.median(audio + wall)), 1),
                   "cpu_cores": round(float(cpu.sum() / audio.sum()), 2),
                   "gpu_busy": round(float(wall.sum() / audio.sum()), 2) if self.runners[name].variant.gpu else 0.0}
            if lyrics is not None:
                errors, hits = align(lyrics, said)
                row |= {"word_error": round(errors / max(len(lyrics), 1), 2),
                        "precision": round(hits / max(len(said), 1), 2), "recall": round(hits / max(len(lyrics), 1), 2)}
            for other, theirs in self.words.items():
                if other != name and self.cost[other]:
                    theirs = [t for w in theirs for t in plain(w.text)]
                    row[f"agrees_{other}"] = round(align(theirs, said)[1] / max(len(said), len(theirs), 1), 2)
            rows.append(row)
        return rows


# ---- the words half of the pipeline ----

class Pipeline:
    """A vocal phrase -> Phrase: two transcribers, the vocal level and the lyric finder."""

    def __init__(self, names: list[str], verify: str, language: str, finder: Finder):
        self.active, self.verify, self.others = names[0], verify, [n for n in names[1:] if n != verify]
        self.board = Scoreboard(list(dict.fromkeys([names[0], verify, *names[1:]])), language)
        self.meter, self.finder, self.song = Meter(), finder, None

    def __call__(self, start: float, samples: np.ndarray, rate: int, presence: float) -> Phrase | None:
        audio = to_rate(samples, rate)
        words = self.board.hear(self.active, audio, start)
        second = self.board.hear(self.verify, audio, start) if self.verify != self.active else []
        for name in self.others:
            self.board.hear(name, audio, start)
        if not words:
            return None
        lyric: tuple[Word, ...] = ()
        try:
            self.song = self.finder.add(words)
            if self.song:
                run = json.loads(RULES.read_text())["proof"]["lyrics_min_run"]
                lyric = confirmed(words, self.finder.known[self.song.artist, self.song.title], self.song.offset, run)
        except (OSError, ValueError, KeyError, sqlite3.Error) as error:      # words still flow
            print(f"vocals: lyric search failed: {error}", flush=True)
        level, clarity = self.meter(samples, rate)
        return Phrase(tuple(words), tuple(second), lyric, round(level, 1), round(presence, 2), round(clarity, 2))


# ---- your own songs, prepared offline ----

def decode(path: Path, stream: int = 0) -> np.ndarray:
    import subprocess
    cmd = ["ffmpeg", "-v", "error", "-nostdin", "-i", str(path), "-map", f"0:a:{stream}", "-ac", "1",
           "-ar", "44100", "-f", "f32le", "-"]
    return np.frombuffer(subprocess.run(cmd, capture_output=True, check=True).stdout, np.float32)


class Preparer:
    """One song file -> the words that may be shown, in song seconds. The VirtualDJ vocal stem is used if
    it is there: `name.mp3.vdjstems`, stream 0."""

    def __init__(self, language: str = "en", rules: Path = RULES):
        self.board = Scoreboard([PREPARE, PREPARE_CHECK], language)
        self.tagger, self.rules, self.finder = Tagger(), json.loads(rules.read_text()), Finder(index=LYRICS_DB)

    def __call__(self, path: Path) -> dict:
        stem = Path(f"{path}.vdjstems")
        mix = decode(path)
        voice = decode(stem) if stem.exists() else mix
        listener, phrases, heard, proven = Listener(self.tagger), [], [], []
        for i in range(0, len(voice), 44100):
            for kind, at, value in listener.push(voice[i:i + 44100], 44100):
                if kind == "phrase":
                    samples, presence = value
                    audio = to_rate(samples, 44100)
                    words = self.board.hear(PREPARE, audio, at)
                    second = self.board.hear(PREPARE_CHECK, audio, at)
                    heard += words
                    phrase = Phrase(tuple(words), tuple(second), presence=presence)
                    if words:
                        proof, sure, _ = prove(phrase, Memory(), self.rules, self.rules["proof"]["min_confidence"], 0)
                        if proof:
                            proven.append((proof, list(sure)))
        artist, _, title = path.stem.partition(" - ")
        title_only = re.sub(r"\s*[\[(].*", "", title)
        try:
            self.finder.fetch(artist.split(" ft ")[0].split(" & ")[0], title_only)
        except (OSError, ValueError) as error:
            print(f"vocals: lyric fetch failed: {error}", flush=True)
        lyrics = next((v for (a, t), v in self.finder.known.items() if key(t) == key(title_only)), None)
        lines = [("lyrics", line) for line in align_lines(heard, lyrics)] if lyrics else []
        lines = lines or proven                 # no lyrics, or another edit: only what two models agree on
        level = lambda words: 10 * np.log10((np.mean(voice[int(words[0].start * 44100):int(words[-1].end * 44100)] ** 2)
                                             + 1e-10) / (np.mean(mix[int(words[0].start * 44100):int(
                                                 words[-1].end * 44100)] ** 2) + 1e-10))
        return {"name": path.stem, "stem": stem.exists(), "lyrics": bool(lyrics),
                "lines": [{"proof": proof, "level_db": round(float(level(words)), 1),
                           "words": [[w.start, w.end, w.text] for w in words]} for proof, words in lines]}


def song_file(name: str) -> Path:
    return PREPARED / (re.sub(r"\W+", "_", name)[:120] + ".json")


def prepared(name: str, song_start: float = 0.0) -> list[Phrase]:
    """The stored phrases of a prepared song (`name` is its file name without ".mp3"), in stream seconds if
    the song started at `song_start`. Give each to Curator.consider when its time comes."""
    path = song_file(name)
    if not path.exists():
        return []
    return [Phrase(words, lyric=words if line["proof"] == "lyrics" else (), second=words, level_db=line["level_db"])
            for line in json.loads(path.read_text())["lines"]
            for words in [tuple(Word(a + song_start, b + song_start, text, 1.0) for a, b, text in line["words"])]]


def prepare(folder: Path, limit: int | None, language: str):
    songs = sorted(p for p in folder.rglob("*") if p.suffix.lower() in (".mp3", ".m4a", ".aif", ".aiff", ".wav", ".flac"))
    todo = [p for p in songs if not song_file(p.stem).exists()][:limit]
    print(f"{len(songs)} songs, {len(todo)} to prepare", flush=True)
    worker = Preparer(language)
    PREPARED.mkdir(parents=True, exist_ok=True)
    for n, path in enumerate(todo, 1):
        began = time.time()
        try:
            result = worker(path)
        except Exception as error:                 # one broken file must not stop the batch
            print(f"{n}/{len(todo)} FAILED {path.name}: {error}", flush=True)
            continue
        song_file(path.stem).write_text(json.dumps(result))
        print(f"{n}/{len(todo)} {time.time() - began:.0f} s  lines {len(result['lines'])}  lyrics {result['lyrics']}  "
              f"stem {result['stem']}  {path.stem}", flush=True)


# ---- the child process ----

def _transcribe(phrases: queue.Queue, hints: queue.Queue, events, names: list[str], language: str, online: bool):
    finder = Finder(online=online)
    finder.background()
    try:
        pipeline, song = Pipeline(names, VERIFY, language, finder), None
    except Exception as error:          # the show goes on without words
        print(f"vocals: no words, a model cannot load: {type(error).__name__}: {error}", flush=True)
        return
    while True:
        start, samples, presence, rate = phrases.get()
        try:
            while not hints.empty():
                finder.hint(*hints.get_nowait())
            phrase = pipeline(start, samples, rate, presence)
            if pipeline.song != song:
                song = pipeline.song
                events.put(("song", song))
            if phrase:
                events.put(("phrase", phrase))
            if pipeline.others:
                DATA.mkdir(exist_ok=True)
                with open(DATA / "vocals-scoreboard.jsonl", "a") as log_file:
                    log_file.write(json.dumps({"time": time.time(), "rows": pipeline.board.table()}) + "\n")
        except Exception as error:          # one bad phrase must not end the words of the night
            print(f"vocals: a phrase was lost: {type(error).__name__}: {error}", flush=True)


def _child(chunks, events, names: list[str], language: str, online: bool):
    os.nice(5)                       # Magic and the director come first
    listener = Listener(Tagger())
    phrases: queue.Queue = queue.Queue(maxsize=2)
    hints: queue.Queue = queue.Queue()
    if names:
        args = (phrases, hints, events, names, language, online)
        threading.Thread(target=_transcribe, args=args, daemon=True).start()
    while mp.parent_process().is_alive():
        try:
            item = chunks.get(timeout=1.0)
        except queue.Empty:
            continue
        if item is None:
            return
        if item[0] == "hint":
            hints.put(item[1:])
            continue
        _, position, chunk, rate = item
        for kind, at, value in listener.push(chunk, rate, position):
            if kind == "presence":
                events.put((kind, value))
            elif names:
                if phrases.full():   # transcription is behind: drop the oldest, stay current
                    try:
                        phrases.get_nowait()
                    except queue.Empty:
                        pass
                phrases.put((at, *value, rate))


class Vocals:
    """The live pipeline. `variant` drives the output, `compete` only logs to data/vocals-scoreboard.jsonl."""

    def __init__(self, variant: str | None = ACTIVE, compete: tuple[str, ...] = (), language: str = "en",
                 online: bool = FIND_ONLINE):
        context = mp.get_context("spawn")
        self._chunks = context.Queue(maxsize=200)
        self._events = context.Queue()
        self._position, self._rate = 0, RATE
        self._heard, self._reported = Heard(), False
        names = [variant, *compete] if variant else []
        args = (self._chunks, self._events, names, language, online)
        self.process = context.Process(target=_child, args=args, daemon=True)
        self.process.start()

    def _send(self, item) -> None:
        try:
            self._chunks.put_nowait(item)
        except queue.Full:
            pass

    def feed(self, chunk: np.ndarray, sample_rate: int) -> None:
        chunk = np.array(chunk, np.float32)      # copy: audio callbacks reuse their buffer
        self._send(("audio", self._position, chunk, int(sample_rate)))
        self._position += len(chunk)
        self._rate = int(sample_rate)

    def hint(self, artist: str, title: str) -> None:
        self._send(("hint", artist, title))

    def poll(self) -> Heard:
        phrases: list[Phrase] = []
        while True:
            try:
                kind, value = self._events.get_nowait()
            except queue.Empty:
                break
            if kind == "presence":
                self._heard.presence = value
            elif kind == "song":
                self._heard.song = value
            else:
                phrases.append(value)
        alive = self.process.is_alive()
        if not alive and not self._reported:
            self._reported = True
            print("vocals: the transcriber stopped: no more words", flush=True)
        return Heard(self._heard.presence if alive else 0.0, phrases, self._heard.song, self._position / self._rate)

    def close(self) -> None:
        self._chunks.cancel_join_thread()       # a dead child reads nothing: the exit must not wait for it
        self._send(None)
        self.process.join(timeout=2)
        if self.process.is_alive():
            self.process.terminate()


# ---- command line ----

def _print_phrase(phrase: Phrase, item: Item | None, now: float | None = None):
    late = f"   (+{now - phrase.words[-1].end:.1f} s)" if now is not None else ""
    print(f"  heard {phrase.words[0].start:7.2f}  {' '.join(w.text for w in phrase.words)}{late}", flush=True)
    print(f"        second: {' '.join(w.text for w in phrase.second)} | level {phrase.level_db} dB  "
          f"presence {phrase.presence}  clarity {phrase.clarity}", flush=True)
    if item:
        print(f"  SHOW  {item.role} {item.style} {item.hold:.1f} s [{item.proof}]  {item.text}", flush=True)


def _run_file(path: str, names: list[str], language: str, lrc: str | None):
    """Offline, as fast as the machine allows. Ends with the scoreboard."""
    import subprocess
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-f", "f32le", "-ac", "1", "-ar", "48000", "-"],
                         check=True, capture_output=True).stdout
    listener, curator = Listener(Tagger()), Curator()
    pipeline = Pipeline(names, VERIFY, language, Finder())
    audio = np.frombuffer(raw, np.float32)
    for i in range(0, len(audio), 48000):
        for kind, at, value in listener.push(audio[i:i + 48000], 48000):
            if kind == "phrase":
                samples, presence = value
                if phrase := pipeline(at, samples, 48000, presence):
                    _print_phrase(phrase, curator.consider(phrase))
    reference = [t for _, line in parse_lrc(Path(lrc).read_text()) for w in line for t in plain(w)] if lrc else None
    for row in pipeline.board.table(reference):
        print(json.dumps(row))


def _run_live(seconds: float, variant: str, compete: list[str], language: str):
    import sounddevice as sd
    vocals, curator = Vocals(variant, tuple(compete), language), Curator()
    fed = [0]

    def take(data, frames, *_):
        vocals.feed(data, 48000)
        fed[0] += frames

    with sd.InputStream(device="BlackHole 2ch", channels=2, samplerate=48000, blocksize=2400, callback=take):
        end, shown, song = time.time() + seconds, 0.0, None
        try:
            while time.time() < end:
                time.sleep(0.1)
                heard = vocals.poll()
                now = fed[0] / 48000
                if now - shown >= 5:
                    print(f"{now:7.1f}  presence {heard.presence:.2f}", flush=True)
                    shown = now
                for phrase in heard.phrases:
                    _print_phrase(phrase, curator.consider(phrase), now)
                if (heard.song and heard.song.title) != (song and song.title):
                    song = heard.song
                    print(f"  song  {asdict(song) if song else None}", flush=True)
        finally:
            vocals.close()


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Vocal presence and words from BlackHole or a file.")
    parser.add_argument("file", nargs="?")
    parser.add_argument("--variant", default=ACTIVE, choices=VARIANTS)
    parser.add_argument("--compete", nargs="+", default=[], choices=VARIANTS, help="also run these and score them")
    parser.add_argument("--lrc", help="reference lyrics of FILE, for word error")
    parser.add_argument("--seconds", type=float, default=1e9)
    parser.add_argument("--language", default="en")
    parser.add_argument("--download", action="store_true", help="fetch the models of every variant")
    parser.add_argument("--check", action="store_true", help="load the models and run them once")
    parser.add_argument("--prepare", metavar="FOLDER", help="store the words of every song in FOLDER")
    parser.add_argument("--limit", type=int, help="prepare at most this many new songs")
    parser.add_argument("--build-lyrics-db", action="store_true", help="build the offline lyric search (large)")
    args = parser.parse_args()
    if args.download:
        download()
    elif args.prepare:
        prepare(Path(args.prepare), args.limit, args.language)
    elif args.build_lyrics_db:
        DATA.mkdir(exist_ok=True)
        build_lyric_index()
    elif args.check:
        Tagger()(np.zeros(RATE, np.float32))
        Meter()(np.zeros(RATE, np.float32), RATE)
        Curator(log_file=None)
        for name in VARIANTS:
            Transcriber(name, args.language)(np.zeros(RATE, np.float32), 0.0)
            print(f"{name} loads and runs")
    elif args.file:
        _run_file(args.file, [args.variant, *args.compete], args.language, args.lrc)
    else:
        _run_live(args.seconds, args.variant, args.compete, args.language)


if __name__ == "__main__":
    main()
