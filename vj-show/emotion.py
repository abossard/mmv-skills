#!/usr/bin/env python3
"""The current emotion of the show: from the operator, else from the proven lyrics of the song, else "none".

    .venv/bin/python vj-show/emotion.py --download | --prepare     # the model (once) | scores of all indexed songs

Audio gives no emotion of its own (no mood measure was reliable on this library). The song part only turns
joy into euphoria at a drop."""
import argparse
import functools
import hashlib
import json
import os
import re
from pathlib import Path
from typing import NamedTuple

import numpy as np

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
CACHE = DATA / "emotion"
REPO = "SamLowe/roberta-base-go_emotions-onnx"
FILES = ("config.json", "tokenizer.json", "onnx/model_quantized.onnx")
MODEL = DATA / "models" / REPO.split("/")[1]
EMOTIONS = tuple(e["id"] for e in json.loads((HERE / "emotions.json").read_text())["emotions"])

LABELS = {                  # emotion: labels of the text model. The other emotions have no honest label.
    "love": ("love",), "joy": ("joy", "amusement", "excitement"), "anger": ("anger",),
    "melancholy": ("sadness", "grief", "disappointment"), "hope": ("optimism",),
}
PHRASES = {                 # the model has no label for these
    "betrayal": r"betray|you lied|lie[ds]? to me|your lies|cheat(ed|ing)\b|behind my back|screwed me|used me|"
                r"broke (my|your) (heart|trust|promise)|(her|his) bed\b|somebody else|someone else",
    "longing": r"miss(ing)? (you|your)|come back|without you|waiting (for|on) you|wish you were|"
               r"(think|dream)(ing)? (of|about) you|be there for me|need somebody",
}
PHRASE_GAIN = 2.0           # score of a phrase emotion = gain * share of the lines that say it
LEAST_LINES = 5             # different lines; a hook alone proves nothing
LEAST_SCORE = 0.15
LEAD = 1.5                  # the winner has to be this much stronger than the second
ENGLISH = set("the and you i me my to a it of in is that we your don't i'm on be for so all can know".split())
LEAST_ENGLISH = 0.15        # share of the words; the model and the phrases read English only
LOOKALIKE = str.maketrans("\u0430\u0435\u0456\u043e\u0440\u0441\u0443\u0445\u0455\u2019", "aeiopcyxs'")    # some lyric sites mix these in


class State(NamedTuple):
    emotion: str = "none"
    confidence: float = 0.0
    section: tuple = None       # the section that is decided; None: decide at the next call


# ---- calculations ----

def lyric_lines(cue):
    """Different lines of the proven lyrics of a cue."""
    return list(dict.fromkeys(text.translate(LOOKALIKE) for _, text in cue.get("lyrics") or () if text))


def readable(lines):
    words = " ".join(lines).lower().split()
    return len(lines) >= LEAST_LINES and sum(w in ENGLISH for w in words) >= LEAST_ENGLISH * len(words)


def scores_of(lines, probabilities):
    """{emotion: 0..1} from the lines and the model's {label: probability}."""
    scores = {e: min(1.0, sum(probabilities[n] for n in names)) for e, names in LABELS.items()}
    for emotion, pattern in PHRASES.items():
        said = sum(bool(re.search(pattern, line, re.I)) for line in lines)
        scores[emotion] = min(1.0, PHRASE_GAIN * said / len(lines)) if said > 1 else 0.0
    return scores


def estimate(scores, part):
    """(emotion, confidence) of the evidence; weak or divided evidence is ("none", 0)."""
    (second, _), (top, name) = sorted([(0.0, ""), (0.0, ""), *((v, e) for e, v in scores.items())])[-2:]
    if top < LEAST_SCORE or top < LEAD * second:
        return "none", 0.0
    return ("euphoria" if name == "joy" and part == "drop" else name), round(top, 2)


def decide(state, section, part, scores, choice=None):
    """The next State. Pure. section: any value that changes with the song section; part: its song part;
    scores: None while they are not ready; choice: the operator's emotion or "none", None for automatic."""
    if choice is not None:
        return State(choice, 1.0)
    if scores is None:
        return State()
    if section is not None and section == state.section:
        return state
    return State(*estimate(scores, part), section)


def section_of(song, cue, beat):
    """(section, part) of a known song for decide()."""
    begun = [part for at, part in cue["sections"] if at <= beat]
    return (song, len(begun)), begun[-1] if begun else "groove"


# ---- actions ----

def cache_file(lines, folder=CACHE):
    return folder / (hashlib.sha1("\n".join(lines).encode()).hexdigest()[:12] + ".json")


def read(cue, folder=CACHE):
    """Scores of a song without running a model: {} without usable lyrics, None if not prepared."""
    lines = lyric_lines(cue)
    if not readable(lines):
        return {}
    try:
        return json.loads(cache_file(lines, folder).read_text())
    except FileNotFoundError:
        return None


@functools.cache
def text_model():
    """lines -> {label: probability}, the mean over groups of four lines. CPU only."""
    os.environ["ORT_DISABLE_TELEMETRY"] = "1"          # it sends usage data to Microsoft without it
    import onnxruntime as ort
    from tokenizers import Tokenizer
    names = json.loads((MODEL / "config.json").read_text())["id2label"]
    tokenizer = Tokenizer.from_file(str(MODEL / "tokenizer.json"))
    tokenizer.enable_truncation(128)
    tokenizer.enable_padding(pad_id=1, pad_token="<pad>")
    options = ort.SessionOptions()
    options.intra_op_num_threads = 1
    session = ort.InferenceSession(str(MODEL / "onnx" / "model_quantized.onnx"), options,
                                   providers=["CPUExecutionProvider"])

    def run(lines):
        batch = tokenizer.encode_batch([". ".join(lines[i:i + 4]) for i in range(0, len(lines), 4)])
        logits = session.run(None, {"input_ids": np.array([b.ids for b in batch]),
                                    "attention_mask": np.array([b.attention_mask for b in batch])})[0]
        mean = (1 / (1 + np.exp(-logits))).mean(0)
        return {names[str(i)]: float(v) for i, v in enumerate(mean)}

    return run


def prepare(cue, folder=CACHE, model=None):
    """read(cue), after running the model if this song has no scores yet."""
    scores = read(cue, folder)
    if scores is None:
        lines = lyric_lines(cue)
        scores = scores_of(lines, (model or text_model())(lines))
        path = cache_file(lines, folder)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.with_suffix(".tmp").write_text(json.dumps(scores))
        path.with_suffix(".tmp").replace(path)
    return scores


def download():
    from huggingface_hub import snapshot_download
    print(snapshot_download(REPO, allow_patterns=list(FILES), local_dir=MODEL))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--download", action="store_true", help="fetch the text model")
    mode.add_argument("--prepare", action="store_true", help="scores of all indexed songs")
    if parser.parse_args().download:
        return download()
    found = {}
    for path in DATA.glob("*.json"):
        cue = json.loads(path.read_text())
        name = estimate(prepare(cue), "groove")[0]
        found[name] = found.get(name, 0) + 1
    print(found)


if __name__ == "__main__":
    main()
