"""The models of the words: four speech engines of different families, and a voice level meter.

load(name) gives a function: 16 kHz mono float32 -> [(start s, end s, word, confidence 0..1)].
download() fetches the models once. Nothing else here uses the network.
"""
from __future__ import annotations

import json
import os
import subprocess
from math import gcd
from pathlib import Path

import numpy as np
from scipy.signal import resample_poly, stft

HERE = Path(__file__).resolve().parent
MODELS = HERE / "data" / "models"
APPLE = HERE / "data" / "apple_asr"               # compiled from apple_asr.swift
RATE = 16000
REPOS = {                                   # name: (Hugging Face repository, the files that it needs)
    "turbo": ("mlx-community/whisper-large-v3-turbo", ("config.json", "weights.safetensors")),
    "parakeet": ("mlx-community/parakeet-tdt-0.6b-v2", ("config.json", "model.safetensors")),
    "ctc": ("mrfakename/w2v-bert-2.0-music-lyrics-ctc",
            ("config.json", "model.safetensors", "preprocessor_config.json", "special_tokens_map.json",
             "tokenizer_config.json", "vocab.json")),
    "meter": ("csukuangfj/sherpa-onnx-spleeter-2stems-int8", ("vocals.int8.onnx", "accompaniment.int8.onnx")),
}


def to_rate(samples: np.ndarray, rate: int, target: int = RATE) -> np.ndarray:
    common = gcd(target, rate)
    return resample_poly(samples, target // common, rate // common).astype(np.float32)


def folder(name: str) -> Path:
    return MODELS / REPOS[name][0].split("/")[1]


def model(name: str) -> str:
    absent = [f for f in REPOS[name][1] if not (folder(name) / f).exists()]
    if absent:
        raise FileNotFoundError(f"model missing: {folder(name) / absent[0]} (run vj-show/setup.sh install)")
    return str(folder(name))


def download() -> None:
    from huggingface_hub import snapshot_download
    for name, (repo, files) in REPOS.items():
        print(snapshot_download(repo, allow_patterns=list(files), local_dir=folder(name)), flush=True)
    try:
        apple()                             # compiles the helper; macOS fetches its speech model once
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(f"no Apple speech engine ({type(error).__name__}): the words use the other engines", flush=True)


def turbo():
    import mlx_whisper
    path = model("turbo")

    def run(audio):
        result = mlx_whisper.transcribe(audio, path_or_hf_repo=path, language="en", word_timestamps=True,
                                        condition_on_previous_text=False, temperature=0.0)
        return [(float(w["start"]), float(w["end"]), w["word"].strip(), float(w["probability"]))
                for s in result["segments"] for w in s["words"]]
    return run


def parakeet():
    import mlx.core as mx
    from parakeet_mlx import from_pretrained
    from parakeet_mlx.audio import get_logmel
    net = from_pretrained(model("parakeet"))

    def run(audio):
        result = net.generate(get_logmel(mx.array(audio), net.preprocessor_config))[0]
        words = []                          # [start, end, text, confidences] from the word pieces
        for t in result.tokens:
            if t.text.startswith(" ") or not words:
                words.append([t.start, t.end, t.text.strip(), [t.confidence]])
            else:
                words[-1][1], words[-1][2] = t.end, words[-1][2] + t.text
                words[-1][3].append(t.confidence)
        return [(float(a), float(b), w, float(np.exp(np.mean(np.log(np.maximum(c, 1e-6))))))
                for a, b, w, c in words if w]
    return run


def ctc():
    import torch
    from transformers import AutoModelForCTC, AutoProcessor
    path = model("ctc")
    processor = AutoProcessor.from_pretrained(path)
    net = AutoModelForCTC.from_pretrained(path, dtype=torch.float32).to("mps").eval()
    vocabulary = {i: t for t, i in processor.tokenizer.get_vocab().items()}
    blank, space = net.config.pad_token_id, processor.tokenizer.word_delimiter_token

    def run(audio):
        inputs = processor(audio, sampling_rate=RATE, return_tensors="pt")
        with torch.no_grad():
            logits = net(**{k: v.to("mps") for k, v in inputs.items()}).logits[0]
        surest, best = logits.softmax(-1).cpu().max(-1)
        step = len(audio) / RATE / len(best)
        words, letters, confidences, start, last, previous = [], "", [], 0.0, 0.0, None
        for n, (i, p) in enumerate(zip([*best.tolist(), None], [*surest.tolist(), 0.0])):
            token = space if i is None else vocabulary.get(i, "")
            new, previous = i != previous and i != blank, i
            if not new:
                continue
            if token in (space, " "):
                if letters:
                    words.append((start, last, letters, float(np.mean(confidences))))
                letters, confidences = "", []
            elif not token.startswith(("<", "[")):
                start = start if letters else n * step
                last = (n + 1) * step
                letters += token
                confidences.append(p)
        return words
    return run


def apple():
    """Apple SpeechTranscriber (macOS 26 or newer) through a helper process. Fails here when it cannot run."""
    source = HERE / "apple_asr.swift"
    if not APPLE.exists() or APPLE.stat().st_mtime < source.stat().st_mtime:
        APPLE.parent.mkdir(exist_ok=True)
        subprocess.run(["swiftc", "-O", "-parse-as-library", str(source), "-o", str(APPLE)], check=True)
    helper = subprocess.Popen([str(APPLE)], stdin=subprocess.PIPE, stdout=subprocess.PIPE)

    def run(audio):
        helper.stdin.write(np.int32(len(audio)).tobytes() + np.ascontiguousarray(audio, np.float32).tobytes())
        helper.stdin.flush()
        return [tuple(word) for word in json.loads(helper.stdout.readline())]
    run(np.zeros(2 * RATE, np.float32))
    return run


ENGINES = {"apple": apple, "parakeet": parakeet, "turbo": turbo, "ctc": ctc}


def load(name: str):
    return ENGINES[name]()


class Meter:
    """Level of the voice relative to the mix, in dB, from a light stem model on the CPU."""

    def __init__(self):
        os.environ["ORT_DISABLE_TELEMETRY"] = "1"      # it sends usage data to Microsoft without it
        import onnxruntime as ort
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        path = Path(model("meter"))
        self.nets = [ort.InferenceSession(str(path / f), options, providers=["CPUExecutionProvider"])
                     for f in REPOS["meter"][1]]

    def __call__(self, audio: np.ndarray, rate: int) -> float:
        audio = to_rate(audio, rate, 44100)
        audio = np.pad(audio, (0, max(0, 4096 - len(audio))))
        spectrum = stft(audio, nperseg=4096, noverlap=3072)[2][:1024]
        frames = spectrum.shape[1]
        magnitude = np.pad(np.abs(spectrum).T * 2048.0, ((0, -frames % 512), (0, 0))).astype(np.float32)
        magnitude = np.stack([magnitude, magnitude]).reshape(2, -1, 512, 1024)
        voice, rest = (net.run(None, {net.get_inputs()[0].name: magnitude})[0][0].reshape(-1, 1024)[:frames] ** 2
                       for net in self.nets)
        power = np.abs(spectrum).T ** 2 * ((voice + 5e-11) / (voice + rest + 1e-10)) ** 2
        return float(10 * np.log10((power.sum() + 1e-10) / (np.sum(np.abs(spectrum) ** 2) + 1e-10)))
