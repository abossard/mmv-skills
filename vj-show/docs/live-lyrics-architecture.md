# Live sung words: architecture

The task: get words from a voice in a live stream of any song, with no setup. A wrong word is the worst failure. No word is better.

**State: in the show.** `vocals.py` and `engines.py` run these pipelines. `--words` chooses one, see `words.md`.

**M** = measured here. **S** = from the linked source.

## Result

- Engines of different families, which must agree, give many more right words at 98 % than one engine alone.
- Do not show a word on the confidence of one Whisper model.
- A vocal separator did not make the recognisers better on this set. The pipelines use the mix.
- The next step is not a larger model. It is the test by ear of the wrong words, and the delay under load.

Three pipelines. The rows are from the end-to-end run: audio plays into the module at real speed (M). "Proven" = words that the module gives out. "Shown" = after the show rules (`Curator`).

| Pipeline | Engines and rule | Proven: precision, right words/min | Shown: precision, right words/min | Delay, median / 90 % | Words on instrumentals | Downloads |
|---|---|---|---|---|---|---|
| **default** | 3 of 4: Apple, Parakeet v2, Whisper turbo, lyrics CTC | 98.7 %, 37.1 | 99.4 %, 19.6 | 5.2 / 8.8 s | 0 | 6.1 GB |
| fast | 3 of 3: Apple, Parakeet v2, lyrics CTC, every 1 s | 97.9 %, 17.7 | 97.0 %, 8.6 | 1.8 / 2.8 s | 0 | 4.5 GB |
| light | Apple, confidence 0.9 or more (4 songs only) | 98.2 %, 20.0 | 100 %, 8.2 | 2.8 / 6.0 s | 0 | none |
| the show before, offline | phrases, Whisper turbo and small must agree | 99.1 %, 9.3 | 100 %, 1.0 | not measured | 0 | in the show |

- default and fast: the 12 counted held-back songs and 4 instrumentals. The show before: the same songs. light: 4 songs and 2 instrumentals.
- These rows are from the research code. The show gets the same words from its engines and its gate: 40 windows and 9000 gate steps gave identical output.
- The machine also did other work (load average 20 to 55). The delay is larger than on a free machine. A free machine was not measured.
- "fast" shown words are below 98 % against the lyric sheet. 99.6 % of them are in the sheet or are heard on the clean vocal stem.
- Without the Apple engine (macOS before 26), each pipeline changes to the three other engines of default: 2 of 3 agree, in 2 windows, 3 words in a row. Offline: 99.0 %, 43.7 right words/min held-back, delay 3.6 s plus compute. It was not run end to end.

## In the show: replay through the director
The real `director.run` with the library off. Audio plays at real speed into a fake input, the director sends to a test port, Magic is not open. 23 English songs that no rule was chosen on (120 s from each), 6 instrumentals made from them, 5 excerpts with a non-English tag. The reference is the lyric sheet and three transcriptions of the voice that HTDemucs separates. `fast` and `light`: the first 12 songs and 3 instrumentals.

| `--words` | Proven: precision (5 % to 95 %), words/min | On screen: precision (5 % to 95 %), words/min | Delay proven / on screen, median | Instrumentals |
|---|---|---|---|---|
| `default` | 99.1 % (98.4 to 99.6), 27.7 | 99.5 % (99.0 to 99.9), 13.5 | 4.6 / 5.8 s | 0 words |
| `default`, the first 12 songs | 98.6 % (97.5 to 99.6), 26.4 | 99.7 % (99.2 to 100), 13.0 | 4.0 / 5.3 s | 0 words |
| `fast` | 99.0 % (98.0 to 99.7), 12.8 | 99.2 % (97.5 to 100), 4.9 | 1.7 / 2.0 s | 0 words |
| `light` | 97.8 % (96.7 to 99.4), 13.5 | 97.6 % (95.1 to 100), 5.1 | 2.4 / 3.2 s | 0 words |

- The machine also did other work: the load average was 14 to 90. No free machine was measured.
- `light` is below 98 % against the sheet. 99.2 % of its words on screen are in the sheet or are heard on the separated voice.
- Non-English: the German and the French excerpt gave no word. The words on the three other excerpts came from songs that are sung in English: their tag was wrong.

## How this was measured

| Item | Value |
|---|---|
| Songs | 30 English songs with timed lyrics and a vocal stem, 120 s from each |
| Not counted | 9 songs: less than half of the words that Whisper large-v3 hears on the clean stem are in the lyric sheet |
| Halves | by a hash of the song identity: 9 songs to choose a rule, 12 songs to report |
| Instrumentals | 15 excerpts of 60 s: 12 sums of the stems without the vocal stem, 3 songs where two separators find no voice |
| Audio that the pipelines hear | the mix. The clean vocal stem is only for the reference |
| Stream | causal windows of 10 s. A decision uses only windows that ended before it |
| Right word | it is in a line of the lyric sheet, and that line is sung at that time (±2 s). Three engines on the clean stem find the time |
| Machine | MacBook Pro M1 Max, 64 GB, with Magic and other work in operation |

The rules were chosen on the tuning half, with a reference of two engines (11 and 13 songs). The reference then got Whisper large-v3 as third engine. The rules did not change. Two choices of the default were made after held-back numbers were seen: the target on the tuning half (99 %, because rules chosen at 98 % gave 96.5 % on the held-back half), and Whisper every 4 s in place of 2 s (for less load).

Offline, all 21 counted songs:

| Pipeline | Precision | 5 % to 95 % over draws of whole songs | Right words/min |
|---|---|---|---|
| default | 99.1 % | 98.4 to 99.7 | 33.3 |
| fast | 98.9 % | 98.0 to 99.5 | 16.4 |
| light | 98.5 % | 97.6 to 99.5 | 14.0 |

## Comparison matrix

Licence: code / weights.

### 1. Vocal separation

| Candidate | Type and algorithmic delay | Compute | Separation | WER of Parakeet / turbo / large on its output (M) | Licence (S) |
|---|---|---|---|---|---|
| none (the mix) | none | none | -9.7 dB (M) | 34.3 / 38.3 / 33.0 % | - |
| HTDemucs, MLX | windows of 7.8 s | 0.036 s per s of audio, GPU (M) | 3.7 dB (M); vocals+others 9.2 dB SDR ([paper](https://arxiv.org/abs/2211.08553)) | 39.2 / 43.6 / 47.4 % | MIT / [no clear licence](https://huggingface.co/adefossez/HTDemucs/discussions/1) |
| Spleeter 2 stems int8 (the show has it) | windows of 12 s | 0.023 s per s of audio, CPU (M) | 2.0 dB (M) | 64.9 / 85.5 % / not run | [MIT / not stated](https://github.com/deezer/spleeter) |
| Mel-Band RoFormer (Kim) | windows of 8 s | 0.21 s per s of audio (M, earlier run) | 12 to 13 dB vocal SDR for the architecture ([paper](https://arxiv.org/html/2409.04702v1)) | not run | [MIT on the model card](https://huggingface.co/KimberleyJSN/melbandroformer), other pages disagree |
| HS-TasNet, causal | 23 ms | real time on a GPU | 5.1 to 6.0 dB vocal SDR ([paper](https://arxiv.org/html/2402.17701v1)) | not run | no code or weights in the paper |
| RT-STT, causal | 23 ms | 1 to 6 ms per block, RTX 3080 Ti | 5.6 dB vocal SDR ([paper](https://arxiv.org/html/2511.13146v1)) | not run | no code or weights in the paper |
| StemgenRT, causal | 5.8 ms | CPU, Apple Silicon | not stated | not run | [MIT / CC BY-NC-SA 4.0, not commercial](https://github.com/sweetspotsoundsystem/stemgen-rt) |

- The "Separation" numbers marked M are SI-SDR against the VirtualDJ vocal stem, median of 21 songs. That stem is also a separator output, not the true voice.
- The clean VirtualDJ stem gives 38.3 / 38.2 / 33.0 %. Also a very good separator did not help Whisper and Parakeet here.
- A published study: separation alone changed the Whisper WER on lyrics from 23.0 to 22.9 %. Window borders from the separated vocals changed it to 20.4 % ([Jam-ALT study](https://arxiv.org/html/2506.15514v1)).
- A causal separator saves only the context of the separator. The recogniser needs seconds of context anyway.

### 2. Voice activity on singing (M)

Reference: the activity of the clean stem, 0.5 s steps. Each row shows the threshold with the best F1.

| Gate | Threshold | Recall | Precision | Open in instrumentals |
|---|---|---|---|---|
| level of HTDemucs vocals | -31.7 dBFS | 0.88 | 0.91 | 0.02 |
| level of HTDemucs vocals against the mix | -27.9 dB | 0.90 | 0.87 | 0.05 |
| Silero VAD on HTDemucs vocals | 0.0125 | 0.78 | 0.85 | 0.12 |
| CED sound tagger on the mix (the show before) | 0.24 | 0.87 | 0.77 | 0.26 |
| Silero VAD on the mix | 0.001 | 0.94 | 0.64 | 0.54 |

- Silero is a speech detector. Its values on singing are near 0. Do not use it to gate singing.
- The word pipelines use no voice gate. The agreement of the engines gives no word in instrumentals.
- Licences: Silero [MIT](https://github.com/snakers4/silero-vad/blob/master/LICENSE), CED mini [Apache 2.0](https://huggingface.co/mispeech/ced-mini).

### 3. Recogniser

| Candidate | Runs on | One 10 s window (M) | WER on the mix (M) | WER on Jam-ALT, full mix (S, [thesis](https://www.diva-portal.org/smash/get/diva2:2090114/FULLTEXT01.pdf)) | Licence (S) |
|---|---|---|---|---|---|
| Whisper large-v3-turbo | MLX, CUDA | 1.1 s, GPU | 38.3 % | 27.5 % | [MIT](https://github.com/openai/whisper/blob/main/LICENSE) / [MIT](https://huggingface.co/openai/whisper-large-v3-turbo) |
| Whisper large-v3 | MLX, CUDA | 1.3 s, GPU | 33.0 % | 24.0 % | MIT / [Apache 2.0](https://huggingface.co/openai/whisper-large-v3) |
| Parakeet TDT 0.6b v2 | MLX, CUDA | 0.25 s, GPU | 34.3 % | 26.5 % (v3: 42.4 %) | Apache 2.0 / [CC BY 4.0](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v2) |
| Canary 1b v2 | NeMo, CUDA | not run | not run | 41.6 % | Apache 2.0 / [CC BY 4.0](https://huggingface.co/nvidia/canary-1b-v2) |
| [lyrics CTC](https://huggingface.co/mrfakename/w2v-bert-2.0-music-lyrics-ctc) (w2v-bert) | PyTorch: MPS, CUDA | 0.2 s, GPU | 42.9 % | not published | MIT on the model card |
| Apple SpeechTranscriber | macOS 26 or later | 0.15 s, not on the GPU | 53.6 % | not published | closed |

- WER here: whole excerpts of 120 s against the lyric sheet, 21 songs. The sheet does not have all ad-libs.
- CUDA memory: faster-whisper large-v2 uses 4.5 GB with fp16 on an RTX 3070 Ti ([README](https://github.com/SYSTRAN/faster-whisper)).
- [HeartTranscriptor](https://huggingface.co/HeartMuLa/HeartTranscriptor-oss) (Whisper medium for lyrics, Apache 2.0): 19.7 % with separated vocals, 35.8 % on the mix (S, thesis). It is of the Whisper family. Not run.
- One engine alone at 98 % or more on the tuning half: Apple 16 right words/min, Whisper large-v3 26 with 6 s delay (M). Turbo and Parakeet alone did not get to 98 %.

### 4. Streaming method

| Method | How it commits a word | Latency (S) | Licence (S) |
|---|---|---|---|
| [whisper_streaming](https://github.com/ufal/whisper_streaming) | two passes agree (LocalAgreement). faster-whisper, mlx-whisper | 3.3 s on speech | MIT |
| [SimulStreaming](https://github.com/ufal/SimulStreaming) | attention position (AlignAtt). large-v3: GPU with 10 GB VRAM | about 5 times faster than whisper_streaming | MIT |
| [WhisperLiveKit](https://github.com/QuentinFuxa/WhisperLiveKit) | WebSocket server, AlignAtt or LocalAgreement, MLX and faster-whisper | not stated | Apache 2.0 |
| this prototype | engines of different families agree on one word at one time position | see Result | - |

- These three tools were not run. Their aim is all words of speech. The show needs the opposite: few words, all right.
- Two passes of one model that agree are no proof: the model repeats its error.

## Architecture A: low delay (target under 1.5 s), "fast"

```
48 kHz stereo (BlackHole) -> director callback -> multiprocessing queue -> child process
  -> ring buffer 30 s -> mono -> every 1 s: the last 10 s at 16 kHz (resample_poly)
       Apple helper | Parakeet v2 (MLX) | lyrics CTC (PyTorch MPS)
  -> events: the same word within 0.9 s
  -> gate: 3 of 3; confidence Parakeet 0.97, others any; 2 words in a row; word age 1.0 s or less
  -> Phrase -> Curator -> words.py -> Syphon
```

- Delay on a free machine, estimate: 0.6 s median wait for a window (M, offline) + 0.75 s compute (M) = about 1.35 s.
- Measured end to end under load: 1.8 s median, 2.8 s for 90 %. The target of 1.5 s is **not proven**.
- No separator: a causal separator adds 6 to 23 ms but more bleed, and HTDemucs did not help the recognisers.

## Architecture B: accuracy (target 2.5 to 3.5 s), "default"

```
same input, ring buffer and resampling
  -> every 2 s: Apple helper | Parakeet v2 | lyrics CTC
  -> every 4 s: Whisper turbo (language en, temperature 0, no previous text)
  -> events: the same word within 0.9 s
  -> gate: 3 of 4 engine families; confidence Apple 0.8, Parakeet 0.97, Whisper 0.97, CTC any; age 8 s or less
  -> Phrase -> Curator -> words.py -> Syphon
```

- Delay: 2.0 s median wait for a window (M, offline) + 1.6 s compute (M) = about 3.6 s. Measured end to end under load: 5.2 s. **The target is not met.**
- Compute per 4 s: about 2 s of GPU. Apple runs on other hardware. Peak memory of the process with the engines: 8.5 GB (M).
- A rule without Whisper (2 of 3: Apple 0.8, Parakeet 0.97, CTC 0.9, 2 words in a row) gave offline 98.9 %, 37.7 right words/min held-back, with 0.75 s compute: about 2.4 s delay. It was not run end to end. With the two-engine reference it was less good than the default (worst song 75 %).
- A rule with Whisper large-v3 (2 of Apple, Parakeet, large, CTC, in 2 windows) gave offline 98.9 %, 50.6 right words/min held-back, with 4.2 s wait for a window.

### Buffers and transport

| Item | Value |
|---|---|
| Input | 48 or 44.1 kHz, blocks of 50 ms or less |
| Audio ring buffer | 30 s. A dropped block becomes silence, thus the clock stays right |
| Engine queue | one window. If the engines are late, only the newest window counts |
| Between processes | `multiprocessing` queues; a pipe to the Apple helper |
| Second machine | send 16 kHz audio and get phrases over one WebSocket. PipeWire or JACK only change the input |
| CUDA machine | NeMo or onnx-asr for Parakeet, faster-whisper for turbo, the CTC model in PyTorch, and the rule without Apple. Not run |

## Failure modes

| Case | What happens | Setting |
|---|---|---|
| Reverb and delay tails | a word comes again | one event per word within 0.9 s (`SAME_PLACE`); a shown word does not show again within 1.5 s |
| Harmonies, choir | engines hear different words | keep "3 of 4". Fewer words show. Do not lower the confidence |
| Rap, fast vocals | low confidence | no change. Few words is the safe result |
| Instrumental solo, synth like a voice | Whisper writes text | the agreement rule: 0 words in the instrumentals. Do not use one Whisper model alone |
| Chorus repetition loop | Whisper repeats a phrase with high confidence | `condition_on_previous_text=False`, `temperature=0.0`, the agreement rule |
| Vocal chops, samples | a real word of a sample shows | none: it is in the music |
| Song change | old words are in the window | a word older than 8 s does not show; the director drops a phrase older than `proof.max_age_seconds` = 10 |
| Engines late | a window is skipped | queue of one window; Whisper every 4 s; or the rule without Whisper |
| Not English | not measured | Parakeet v2 is English only, the Apple helper uses `en_US`, Whisper gets `language="en"` |
| macOS before 26, or no Swift compiler | no Apple engine | the pipeline changes by itself to the three other engines |

`no_speech_threshold` of Whisper stays at its default. It was not tuned: the agreement rule already removes text on silence.

## Measure again

The research scripts and test data are not in git. In `.work/words-research/exp`: `build_set.py`, `inst.py`, `inst2.py` (test set), `windows.py` (engine runs), `longform.py` (reference and WER), `score.py` (choice of rules), `evaluate.py`, `e2e.py`, `baseline.py`, `vad.py`, `wer.py`.

## Limits

- Nobody listened to the wrong words. A part of them can be right words that the sheet does not have.
- The reference comes from lyric sheets that LRCLIB users wrote. 9 of 30 sheets did not fit.
- The songs are dance music of one library. 21 songs counted. Other styles can give other numbers.
- Words of one repeated line are not independent. Use the range over songs to judge the precision.
- Only English was measured.
- The effect on the frame rate of Magic was not measured.
