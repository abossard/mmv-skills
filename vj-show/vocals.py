#!/usr/bin/env python3
"""Sung words from a live audio stream, proven by speech engines of different families.

    vocals = Vocals("default")             # returns at once, a child process loads the engines
    vocals.feed(chunk, sample_rate)        # never blocks; chunk is (frames,) or (frames, channels)
    heard = vocals.poll()                  # never blocks; heard.phrases .song .now
    vocals.hint("Artist", "Title")         # optional: a fingerprint named the song
    vocals.close()

    curator = Curator()                    # decides what to show (rules: words.json)
    for phrase in heard.phrases:
        item = curator.consider(phrase, ShowState(chapter, tension, drop))     # Item or None
    curator.hide_that(); curator.more_words(); curator.fewer_words(); curator.new_song()

    words = confirmed(heard_words, lines, offset, least)    # database words of a known song that were heard

A word is in a phrase only when enough engines heard it at the same place (VARIANTS): the confidence of one model
is no proof. Lyrics of a found song give the database text. English only: each engine is made or set for English.
Needs an Apple Silicon Mac; elsewhere there are no words. Times are seconds from the first sample fed.
The caller's script needs an `if __name__ == "__main__":` guard (the child is spawned).

Without a library folder and without `online`, nothing that an earlier run wrote is read and nothing is sent.

CLI: vocals.py FILE [--words NAME]     the words of a file, offline
     vocals.py --download | --check | --build-lyrics-db
"""
from __future__ import annotations

import json
import multiprocessing as mp
import os
import platform
import queue
import re
import signal
import sqlite3
import subprocess
import threading
import time
import zlib
from collections import deque
from dataclasses import asdict, dataclass, field, replace
from difflib import SequenceMatcher
from itertools import groupby
from pathlib import Path

import numpy as np

import engines

RULES = Path(__file__).resolve().parent / "words.json"
DATA = Path(__file__).resolve().parent / "data"
MIN_SONG_WORDS = 10                         # different words, from two phrases, before a song counts as found
SEARCH_SECONDS = 0.5                        # one offline query is stopped after this
LINE_MATCH = 0.6                            # share of a lyric line that must be heard before it is shown
LYRICS_DB = DATA / "lyrics.db"              # offline lyric search of the library: setup.sh lyrics-db
LYRICS_DUMP = ("ernestchu/lrclib-20250319", 75)       # LRCLIB of March 2025 as parquet files


# ---- configuration: the one place to change the pipeline ----

@dataclass(frozen=True)
class Variant:
    bars: dict                              # engine -> the least confidence with which it supports a word
    need: int                               # engines that must support a word
    hop: float = 2.0                        # seconds between two windows
    every: dict = field(default_factory=dict)     # engines that hear less often: seconds between their windows
    stable: int = 1                         # windows in which an engine must hear the word
    run: int = 1                            # proven words in a row, fewer are dropped
    age: float = 8.0                        # a word that is proven later than this after it was sung does not show


VARIANTS = {
    "default": Variant({"apple": 0.8, "parakeet": 0.97, "turbo": 0.97, "ctc": 0.0}, need=3, every={"turbo": 4.0}),
    "fast": Variant({"apple": 0.0, "parakeet": 0.97, "ctc": 0.0}, need=3, hop=1.0, run=2, age=1.0),
    "light": Variant({"apple": 0.9}, need=1),
}
# every variant on a Mac without the Apple engine (before macOS 26, or no Swift compiler)
OPEN = Variant({"parakeet": 0.97, "turbo": 0.0, "ctc": 0.9}, need=2, stable=2, run=3)

WINDOW = 10.0                               # seconds that each engine hears
HISTORY = 24.0                              # seconds of windows that are kept
TAIL = 30.0                                 # seconds of audio that are kept
SAME_PLACE = 0.9                            # seconds between two hits of one word
RUN_GAP = 1.5                               # seconds between two words of one run
SOURCE_RATE = 44100                         # of decoded files

MAX_KEYWORDS = 3
FILLER = set("""a an and are as at be been but by can cause could did do does don dont for from get gonna got had has have
he her here hey him his how i if im in into is it its ive just know la let like me my na no not now of oh ohh on one or
our out ooh put say see she so some than that thats the their them then there these they this those till to too uh
up us very wanna want was we were what when where which who why will with would yeah yes you your youre""".split())

AUDD_TOKEN = os.environ.get("AUDD_TOKEN", "test")
AGENT = {"User-Agent": "vj-show-vocals/0.1"}


@dataclass(frozen=True)
class Word:
    start: float
    end: float
    text: str


@dataclass(frozen=True)
class Song:
    artist: str
    title: str
    offset: float                # position in the song = stream time + offset
    matched: int                 # different heard words found in these lyrics


@dataclass(frozen=True)
class Phrase:
    words: tuple[Word, ...]                  # proven by the engines
    lyric: tuple[Word, ...] = ()             # database words of the found song, at the heard times
    level_db: float = 0.0                    # vocal level relative to the mix


@dataclass
class Heard:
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
    proof: str                   # "lyrics" or "agreement" of the engines


@dataclass(frozen=True)
class Memory:
    """What the policy keeps. A value: decide() returns a new one."""
    banned: frozenset[str] = frozenset()
    shown: tuple[str, ...] = ()
    shown_at: float = -1e9
    pace: float = 1.0            # factor on the pauses between words, set by the operator


# ---- calculations ----

def plain(text: str) -> list[str]:
    return re.sub(r"[^\w\s]", "", re.sub(r"\[.*?\]", " ", text.lower().replace("-", " "))).split()


def key(word: Word | str) -> str:
    return "".join(plain(word if isinstance(word, str) else word.text))


def keywords(words: tuple[Word, ...]) -> list[Word]:
    """The few words of a phrase that carry meaning, in time order."""
    first: dict[str, Word] = {}
    for w in words:
        k = key(w)
        if len(k) > 2 and k not in FILLER:
            first.setdefault(k, w)
    return list(first.values())[:MAX_KEYWORDS]


# ---- the word gate (pure) ----

def places(hits: list[tuple]) -> list[list[tuple]]:
    """Sorted hits of one word, grouped by the place where it was sung. A hit starts with its time."""
    groups = [[hits[0]]]
    for hit in hits[1:]:
        if hit[0] - np.median([h[0] for h in groups[-1]]) <= SAME_PLACE:
            groups[-1].append(hit)
        else:
            groups.append([hit])
    return groups


def proven(windows: dict, variant: Variant) -> list[tuple[float, str, str]]:
    """windows: engine -> [(window end, [(start, end, word, confidence)])], in stream seconds.
    The words that the variant accepts: [(time, word, the word as an engine wrote it)] in time order."""
    hits: dict[str, list] = {}
    for engine, rows in windows.items():
        for end, words in rows:
            for a, b, written_as, confidence in words:
                for token in plain(written_as):
                    hits.setdefault(token, []).append(((a + b) / 2, end, engine, confidence, written_as))
    found = []
    for token, same in hits.items():
        for group in places(sorted(same)):
            ends: dict[str, set] = {}
            for _, end, engine, confidence, _ in group:
                if confidence >= variant.bars[engine]:
                    ends.setdefault(engine, set()).add(end)
            since = sorted(sorted(e)[variant.stable - 1] for e in ends.values() if len(e) >= variant.stable)
            at = float(np.median([h[0] for h in group]))
            if len(since) >= variant.need and since[variant.need - 1] - at <= variant.age:
                found.append((at, token, max(group, key=lambda h: h[3])[4].strip(" .,;:!?\"")))
    found.sort(key=lambda f: f[0])
    if variant.run == 1:
        return found
    chains = [[f] for f in found[:1]]
    for before, word in zip(found, found[1:]):
        if 0.02 < word[0] - before[0] <= RUN_GAP:
            chains[-1].append(word)
        else:
            chains.append([word])
    return [word for chain in chains if len(chain) >= variant.run for word in chain]


def runs(found: list[tuple[float, str, str]]) -> list[list[tuple[float, str, str]]]:
    """Words that are sung one after the other."""
    out: list[list] = []
    for word in found:
        if not out or word[0] - out[-1][-1][0] > RUN_GAP:
            out.append([])
        out[-1].append(word)
    return out


def timed_words(run: list[tuple[float, str, str]]) -> list[Word]:
    """A word lasts until the next one starts."""
    after = [t - 0.2 for t, _, _ in run[1:]] + [run[-1][0] + 0.3]
    return [Word(round(t - 0.15, 2), round(max(end, t), 2), text) for (t, _, text), end in zip(run, after)]


def cuts(audio: np.ndarray, rate: int, hop: float):
    """(end second, samples) of the windows of a whole recording, as the live stream cuts them."""
    for n in range(1, int(len(audio) / rate / hop) + 1):
        end = int(n * hop * rate)
        yield n * hop, audio[max(0, end - int(WINDOW * rate)):end]


# ---- the show policy (pure) ----

def decide(memory: Memory, phrase: Phrase, state: ShowState, rules: dict) -> tuple[Memory, Item | None, str]:
    """The show policy: (new memory, what to show or None, the reason)."""
    if not phrase.words:
        return memory, None, "no words"
    proof, words = ("lyrics", phrase.lyric) if phrase.lyric else ("agreement", phrase.words)
    if any(key(w) in memory.banned for w in words):
        return memory, None, "banned by the operator"
    roles = rules["roles"]
    hero, line = roles["hero"], roles["line"]
    now = phrase.words[-1].end
    gap = (now - memory.shown_at) / memory.pace
    keyed = keywords(words)
    drop = state.drop > hero["drop"]
    peak = drop or state.tension > hero["tension"]
    if keyed and gap >= (roles["min_gap"] / 2 if peak else hero["min_gap"]):
        role, chosen, hold = "hero", tuple(keyed[:1]), hero["hold"]
    elif gap < roles["min_gap"]:
        return memory, None, f"only {gap:.1f} s after the last words"
    elif drop:
        return memory, None, "drop: hero words only"
    elif len(words) >= line["min_words"]:
        role, chosen = "line", words
        hold = min(line["hold_max"], max(line["hold_min"], 1.0 + line["hold_per_word"] * len(words)))
    elif keyed:
        role, chosen, hold = "texture", tuple(keyed), roles["texture"]["hold"]
    else:
        return memory, None, "only filler words"
    style = next(s for s in rules["style"] if phrase.level_db <= s.get("max_level_db", float("inf")))
    item = Item(role, " ".join(w.text for w in chosen), chosen, now, hold, style["name"], style["brightness"], proof)
    return replace(memory, shown=tuple(key(w) for w in chosen), shown_at=now), item, f"{proof} -> {role}"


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
        self._log({"heard": " ".join(w.text for w in phrase.words), "lyric": " ".join(w.text for w in phrase.lyric),
                   "level_db": phrase.level_db, "state": asdict(state), "show": item.text if item else None,
                   "reason": reason})
        return item

    def _tune(self, direction: int, action: str):
        pace = self.memory.pace * self.rules["pace_step"] ** direction
        self.memory = replace(self.memory, pace=min(4.0, max(0.25, pace)))
        self._log({"operator": action, "pace": self.memory.pace, "banned": sorted(self.memory.banned)})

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
        self.memory = replace(self.memory, shown_at=-1e9)      # the first words of a song do not wait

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
                out.append([Word(known[k].start, known[k].end, line[k]) for k in row])
            continue
        if len(known) < max(least, LINE_MATCH * len(line)):
            continue
        starts = np.interp(range(len(line)), list(known), [w.start for w in known.values()])
        starts = [start - 0.3 * max(0, min(known) - k) + 0.3 * max(0, k - max(known)) for k, start in enumerate(starts)]
        out.append([Word(round(float(a), 2), round(float(known[k].end if k in known else a + 0.3), 2), text)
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
    """Matches heard phrases to timed lyrics: saved lyrics, then the offline index, then an online search.
    folder = saved lyrics of the library; online sends heard lines to api.audd.io and song names to lrclib.net."""

    def __init__(self, folder: Path | None = None, online: bool = False, index: Path | None = None):
        self.folder, self.online = folder, online
        self.index = LyricIndex(index) if index and index.exists() else None
        self.known = {tuple(d["song"]): parse_lrc(d["lrc"])
                      for d in (json.loads(p.read_text()) for p in (folder.glob("*.json") if folder else ()))}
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
            if not self.folder:
                return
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


# ---- the recogniser (actions: the engines) ----

def load_engines(variant: str, load=engines.load) -> tuple[Variant, dict]:
    """The pipeline of a variant and its engines. Without the Apple engine each variant is OPEN."""
    chosen, made = VARIANTS[variant], {}
    if "apple" in chosen.bars:
        try:
            made["apple"] = load("apple")
        except (OSError, ValueError, subprocess.CalledProcessError) as error:
            print(f"vocals: no Apple engine ({type(error).__name__}): using the other engines", flush=True)
            chosen = OPEN
    for name in chosen.bars:
        if name not in made:
            made[name] = load(name)
            made[name](np.zeros(2 * engines.RATE, np.float32))       # the first call compiles
    return chosen, made


class Recognizer:
    """Windows of the stream -> phrases of proven words. Synchronous and causal: rising window ends."""

    def __init__(self, variant: str = "default", finder: Finder | None = None, keep: float = HISTORY,
                 load=engines.load, meter=None):
        self.variant, self.engines = load_engines(variant, load)
        self.meter = meter or engines.Meter()
        self.finder, self.keep = finder or Finder(), keep
        self.least = json.loads(RULES.read_text())["proof"]["lyrics_min_run"]
        self.reset()

    def reset(self):
        self.windows = {name: [] for name in self.variant.bars}
        self.heard_at = dict.fromkeys(self.variant.bars, 0.0)
        self.given: list[tuple[str, float]] = []      # words that a phrase had already
        self.song = None

    def listen(self, end: float, window: np.ndarray, rate: int) -> None:
        """window: the audio that ends at stream second `end`."""
        start = end - len(window) / rate
        audio = engines.to_rate(window, rate)
        loud = len(audio) > engines.RATE and np.abs(audio).max() > 1e-3
        for name, engine in self.engines.items():
            every = self.variant.every.get(name, self.variant.hop)
            if end // every <= self.heard_at[name] // every:
                continue
            self.heard_at[name] = end
            words = engine(audio) if loud else []
            self.windows[name].append((end, [(start + a, start + b, w, c) for a, b, w, c in words]))
        self.windows = {name: [w for w in rows if w[0] > end - self.keep] for name, rows in self.windows.items()}

    def __call__(self, end: float, window: np.ndarray, rate: int) -> list[Phrase]:
        self.listen(end, window, rate)
        self.given = [(w, t) for w, t in self.given if t > end - self.keep]
        recent, phrases = self.variant.age + self.variant.hop, []
        for run in runs(proven(self.windows, self.variant)):
            run = [word for word in run if end - word[0] <= recent]
            new = [(token, t) for t, token, _ in run
                   if not any(token == w and abs(t - at) <= RUN_GAP for w, at in self.given)]
            if not new:
                continue
            self.given += new
            words = timed_words(run)
            part = window[max(0, len(window) + int((words[0].start - end) * rate)):]
            phrases.append(Phrase(tuple(words), self._lyric(words), round(self.meter(part, rate), 1)))
        return phrases

    def _lyric(self, words: list[Word]) -> tuple[Word, ...]:
        try:
            self.song = self.finder.add(words)
            if self.song:
                return confirmed(words, self.finder.known[self.song.artist, self.song.title], self.song.offset,
                                 self.least)
        except (OSError, ValueError, KeyError, sqlite3.Error) as error:      # words still flow
            print(f"vocals: lyric search failed: {error}", flush=True)
        return ()


# ---- your own songs, prepared offline ----

def decode(path: Path, stream: int = 0) -> np.ndarray:
    cmd = ["ffmpeg", "-v", "error", "-nostdin", "-i", str(path), "-map", f"0:a:{stream}", "-ac", "1",
           "-ar", str(SOURCE_RATE), "-f", "f32le", "-"]
    return np.frombuffer(subprocess.run(cmd, capture_output=True, check=True).stdout, np.float32)


class Preparer:
    """One song of the library -> the words that may be shown, in song seconds."""

    def __init__(self):
        self.recognizer = Recognizer(keep=float("inf"))

    def __call__(self, path: Path, lyrics: list[tuple[float, list[str]]]) -> dict:
        """lyrics = the timed lines of the song. With them, two engines are enough to hear a line of them."""
        audio, recognizer = decode(path), self.recognizer
        recognizer.reset()
        variant = recognizer.variant
        for end, window in cuts(audio, SOURCE_RATE, variant.hop):
            recognizer.listen(end, window, SOURCE_RATE)
        lines = []
        if lyrics:
            loose = Variant(dict.fromkeys(variant.bars, 0.0), min(2, variant.need), age=float("inf"))
            heard = [w for run in runs(proven(recognizer.windows, loose)) for w in timed_words(run)]
            lines = [("lyrics", line) for line in align_lines(heard, lyrics)]
        lines = lines or [("agreement", timed_words(run))       # no lyrics, or another edit
                          for run in runs(proven(recognizer.windows, variant))]
        cut = lambda words: audio[int(max(0, words[0].start) * SOURCE_RATE):int(words[-1].end * SOURCE_RATE)]
        return {"lines": [{"proof": proof, "level_db": round(recognizer.meter(cut(words), SOURCE_RATE), 1),
                           "words": [[w.start, w.end, w.text] for w in words]} for proof, words in lines]}


def song_file(folder: Path, song: str) -> Path:
    """The stored words of a song of the library. `song` is its fingerprint id, never a file name."""
    return folder / "song-words" / f"{song}.json"


def prepared(folder: Path, song: str, song_start: float = 0.0) -> list[Phrase]:
    """The stored phrases of a song, in stream seconds if the song started at `song_start`."""
    path = song_file(folder, song)
    if not path.exists():
        return []
    return [Phrase(words, words if line["proof"] == "lyrics" else (), line["level_db"])
            for line in json.loads(path.read_text())["lines"]
            for words in [tuple(Word(a + song_start, b + song_start, text) for a, b, text in line["words"])]]


def prepare(folder: Path, songs: list[tuple[str, Path, list]]) -> None:
    """Store the words of each (id, file, lyric lines) that has none. Can be stopped and run again."""
    todo = [song for song in songs if not song_file(folder, song[0]).exists()]
    if not todo:
        return
    print(f"words: {len(todo)} songs to prepare", flush=True)
    worker = Preparer()
    (folder / "song-words").mkdir(parents=True, exist_ok=True)
    for n, (song, path, lyrics) in enumerate(todo, 1):
        began = time.time()
        try:
            result = worker(path, lyrics)
        except Exception as error:                 # one broken file must not stop the batch
            print(f"words {n}/{len(todo)} FAILED {path.name}: {error}", flush=True)
            continue
        song_file(folder, song).write_text(json.dumps(result))
        print(f"words {n}/{len(todo)} {time.time() - began:.0f} s  lines {len(result['lines'])}", flush=True)


# ---- the child process ----

def _newest(jobs: queue.Queue, job) -> None:
    """Only one window waits: when the engines are late, the newest one counts."""
    try:
        jobs.get_nowait()
    except queue.Empty:
        pass
    jobs.put(job)


def _windows(chunks, jobs: queue.Queue, hints: queue.Queue, hop: float):
    """The chunks of the director -> the windows of the engines: (end second, samples, rate); None at the end."""
    parent = mp.parent_process()
    audio, rate, done = np.zeros(0, np.float32), 0, 0
    while parent is None or parent.is_alive():
        try:
            item = chunks.get(timeout=1.0)
        except queue.Empty:
            continue
        if item is None:
            break
        if item[0] == "hint":
            hints.put(item[1:])
            continue
        _, position, chunk, new_rate = item
        if new_rate != rate:
            audio, rate, done, first = np.zeros(0, np.float32), new_rate, 0, position
        lost = min(max(0, position - first - len(audio)), int(TAIL * rate))     # silence keeps the clock right
        audio = np.concatenate([audio, np.zeros(lost, np.float32), chunk])[-int(TAIL * rate):]
        first = position + len(chunk) - len(audio)
        step = int((first + len(audio)) / rate / hop)
        if step > done:
            done, end = step, int(step * hop * rate) - first
            _newest(jobs, (step * hop, audio[max(0, end - int(WINDOW * rate)):end].copy(), rate))
    _newest(jobs, None)


def _listen(recognizer, jobs: queue.Queue, hints: queue.Queue, events):
    song = None
    while job := jobs.get():
        try:
            while not hints.empty():
                recognizer.finder.hint(*hints.get_nowait())
            phrases = recognizer(*job)
            if recognizer.song != song:
                song = recognizer.song
                events.put(("song", song))
            for phrase in phrases:
                events.put(("phrase", phrase))
        except Exception as error:          # one bad window must not end the words of the night
            print(f"vocals: a window was lost: {type(error).__name__}: {error}", flush=True)


def _child(chunks, events, variant: str, online: bool, library: Path | None):
    signal.signal(signal.SIGINT, signal.SIG_IGN)     # Control+C stops the director, and the director stops this
    os.nice(5)                       # Magic and the director come first
    try:
        finder = (Finder(library / "heard-lyrics", online, library / "lyrics.db") if library
                  else Finder(online=online))
        finder.background()
        recognizer = Recognizer(variant, finder)
    except Exception as error:       # the show goes on without words
        print(f"vocals: no words, an engine cannot load: {type(error).__name__}: {error}", flush=True)
        return
    jobs: queue.Queue = queue.Queue(maxsize=1)
    hints: queue.Queue = queue.Queue()
    threading.Thread(target=_windows, args=(chunks, jobs, hints, recognizer.variant.hop), daemon=True).start()
    _listen(recognizer, jobs, hints, events)


class Vocals:
    """The live pipeline."""

    def __init__(self, variant: str = "default", online: bool = False, library: Path | None = None):
        context = mp.get_context("spawn")
        self._chunks = context.Queue(maxsize=400)
        self._events = context.Queue()
        self._position, self._rate = 0, engines.RATE
        self._heard, self._reported = Heard(), False
        args = (self._chunks, self._events, variant, online, library)
        self.process = context.Process(target=_child, args=args, daemon=True)
        self.process.start()

    def _send(self, item) -> None:
        try:
            self._chunks.put_nowait(item)
        except queue.Full:
            pass

    def feed(self, chunk: np.ndarray, sample_rate: int) -> None:
        chunk = np.array(chunk, np.float32)      # copy: audio callbacks reuse their buffer
        chunk = chunk.mean(axis=1) if chunk.ndim == 2 else chunk
        rate = int(sample_rate)
        self._position = self._position * rate // self._rate      # another device: the stream seconds go on
        self._rate = rate
        self._send(("audio", self._position, chunk, rate))
        self._position += len(chunk)

    def hint(self, artist: str, title: str) -> None:
        self._send(("hint", artist, title))

    def poll(self) -> Heard:
        phrases: list[Phrase] = []
        while True:
            try:
                kind, value = self._events.get_nowait()
            except queue.Empty:
                break
            if kind == "song":
                self._heard.song = value
            else:
                phrases.append(value)
        if not self.process.is_alive() and not self._reported:
            self._reported = True
            print("vocals: the transcriber stopped: no more words", flush=True)
        return Heard(phrases, self._heard.song, self._position / self._rate)

    def close(self) -> None:
        self._chunks.cancel_join_thread()       # a dead child reads nothing: the exit must not wait for it
        self._send(None)
        self.process.join(timeout=2)
        if self.process.is_alive():
            self.process.terminate()


# ---- command line ----

def main():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("file", nargs="?")
    parser.add_argument("--words", default="default", choices=VARIANTS)
    parser.add_argument("--download", action="store_true", help="fetch the models")
    parser.add_argument("--check", action="store_true", help="load the models and run them once")
    parser.add_argument("--build-lyrics-db", action="store_true", help="build the offline lyric search (large)")
    args = parser.parse_args()
    if args.build_lyrics_db:
        DATA.mkdir(exist_ok=True)
        build_lyric_index()
    elif (args.download or args.check) and platform.machine() != "arm64":
        print("no words on this computer: they need an Apple Silicon Mac")
    elif args.download:
        engines.download()
    elif args.check:
        chosen, _ = load_engines(args.words)
        engines.Meter()(np.zeros(engines.RATE, np.float32), engines.RATE)
        Curator(log_file=None)
        print(f"{args.words}: {', '.join(chosen.bars)} load and run")
    elif args.file:
        recognizer, curator = Recognizer(args.words), Curator(log_file=None)
        for end, window in cuts(decode(Path(args.file)), SOURCE_RATE, recognizer.variant.hop):
            for phrase in recognizer(end, window, SOURCE_RATE):
                item = curator.consider(phrase)
                print(f"{end:7.1f}  heard {' '.join(w.text for w in phrase.words)}"
                      + (f"   SHOW {item.role}: {item.text}" if item else ""), flush=True)
    else:
        parser.error("give a FILE, --download, --check or --build-lyrics-db")


if __name__ == "__main__":
    main()
