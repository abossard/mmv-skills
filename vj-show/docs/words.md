# Words in the picture

## Chain
`look → W_words (inputImage, textImage, WordLevel, WordMode) → S_Grade`

`words.py` draws the text image and publishes it as the Syphon server `VJ Words`. `W_words.fs` makes the words part of the look. All words are light in the three DESIGN channels, so `S_Grade` gives them the chapter colours.

## Director calls
```python
screen = words.Screen(size)                      # one time; size = the render size
# when the word policy gives an item:
screen.say(item.text, item.role, item.hold, loud=item.brightness, bpm=bpm)
# each tick:
level, mode = screen.tick(beat)
# send: /vj/words = words fader * level, /vj/wordMode = mode
screen.close()
```
- `say` draws in a background thread. The text starts on the next beat.
- A new text never replaces a visible one. The old text leaves first.
- Without a text the look passes through unchanged, at each level.

## How a word is proven
`vocals.py` runs speech engines of different families on the last 10 s of the sound, every few seconds. The same word at the same place is one event. A word shows only when enough engines heard it. The code is `VARIANTS` in `vocals.py`, the models are in `engines.py`.

| `--words` | Engines | A word needs | Use it when |
|---|---|---|---|
| `default` | Apple SpeechTranscriber, Parakeet v2, Whisper large-v3-turbo, lyrics CTC | 3 of the 4 | always, if nothing else is wanted |
| `fast` | Apple, Parakeet, lyrics CTC, every 1 s | all 3, two words in a row, within 1 s | the words must stay with the voice |
| `light` | Apple | confidence 0.9 | the Mac has too much load |
| (by itself, without the Apple engine) | Parakeet, Whisper, lyrics CTC | 2 of the 3, in 2 windows, three words in a row | before macOS 26, or no Swift compiler |

- A word of one model alone, also with a high confidence, is no proof. Whisper writes text on instrumental music.
- The pipelines hear the mix. A vocal separator did not make the recognisers better (`live-lyrics-architecture.md`).
- All engines are English. They need an Apple Silicon Mac. `setup.sh install` fetches the models (6 GB). The default needs about 10 GB of memory.
- `index` uses the same engines on the whole song. With timed lyrics of the song, two engines are enough to hear a lyric line.

## Failures and late words
- Only English words show: each engine is made or set for English.
- An error in the words never stops the director. The director prints it, and the words that failed do not show.
- A broken or missing `words.json` keeps the last good rules.
- The online lookup runs beside the transcription. A phrase does not wait for it.
- A phrase older than `proof.max_age_seconds` of `words.json` does not show.
- HIDE WORD bans the words that are on the screen. MORE WORDS and FEWER WORDS change the pauses between words, not the proof (`pace_step`).

## Modes
| WordMode | Name | Picture |
|---|---|---|
| 0 | fill | letters cut out of the light; the look, magnified, burns inside |
| 1 | eclipse | black letters, a light behind them, shafts and one bright edge |
| 2 | horizon | letters rise from a horizon and reflect in water |
| 3 | slices | slats slide together and lock; a light climbs them |
| 4 | print | rows of the word; the look's light prints them |

## Text image
| Channel | Content |
|---|---|
| red | letters (coverage × opacity) |
| green | soft field around the letters |
| blue | order of appearance of letters, words or rows. The bottom left corner holds the text strength |

The stream has the bottom row first.

## Style: `words.json`, key `typography`
The key `style` belongs to the word policy. It sets `brightness` from the voice level. Give that value to `say` as `loud`.

| Key | Meaning |
|---|---|
| `margin` | safe margin, part of the short side |
| `horizon` | height of the horizon line, 0 = bottom |
| `halo` | size of the soft field, part of the height |
| `shader.WordDim` | how far the look steps back |
| `shader.WordGlow` | corona and glow |
| `shader.WordMotion` | drift, orbit and ripple |
| `shader.WordSettle` | level at which the entrance is complete |
| `timing` | entrance, exit and minimum hold, in beats |
| `roles.hero`, `roles.line` | font, width, upper case, word and line limits, box size, leading |
| `roles.texture` | rows, letter height, gap |
| `loudness.quiet`, `loudness.loud` | scale, weight, opacity, blur, tracking. `loud` 0..1 goes between them |
| `modes` | the modes of each role for quiet and loud words. They take turns |

- `font: "system"` is San Francisco. A PostScript name such as `AvenirNext-Heavy` also works.
- `build.py` reads the `shader` values, `horizon` and `rows` when it builds. Build again after a change to them.
- The other values are read when `Screen` starts.

## Why Syphon and not the TextFile module
Decision: Syphon. Decided by information.

| | TextFile | Syphon `VJ Words` |
|---|---|---|
| Settings | File, Reload, Font, Align, Size, Line # (module catalogue) | all of `words.json` |
| Fit to the frame | fixed Size | yes, with safe margins for each aspect ratio |
| Kerning, weight, tracking | no control | yes |
| Glow field and reveal order | no | yes |
| Cost | none | a server in the director process, 2 to 3 ms for each new text |

The show has no TextFile module. When the stream is absent, no word shows.

## Try it
```sh
.venv/bin/python vj-show/words.py "Midnight" --mode eclipse -o words.png
.venv/bin/python vj-show/tools/render.py sheet G_void_horizon+W_words:WordMode=1,WordLevel=1 --image textImage=words.png -o sheet.png
.venv/bin/python vj-show/words.py --play --bpm 124 "Midnight" "Run away"      # Syphon only
```
Add `--port 8000` to `--play` to move the words in Magic. Do this only when the director does not run.

## Measured (M1 Max, 1920x1080, Magic open)
| What | Result |
|---|---|
| `W_words` pass | 0.2 to 1.7 ms |
| Draw one text (background thread) | 20 to 60 ms, first text up to 160 ms |
| Upload and publish | 2 to 3 ms, first one up to 26 ms |
| Largest mean brightness change between frames, on `G_void_horizon` | 2.5 % |
| Safe margins | 224 layouts, 8 frame sizes, none outside |
| Syphon, client started after the server | both texts exact, byte for byte |

## Not verified
- Magic reads the stream. Open items: the `Server` value of `SyphonClient` (a client can need `VJ Words - python3.12`) and the picture orientation (bottom row first is assumed).
- The calls above in `director.py`.

## Idea, not built: words calculated before the show

Goal: calculate the words of a large music collection (for example 100 hours) one time. When any part of it plays, the show finds the place by its sound and shows the exact words on time, with no detection delay.

- **Find the place:** the fingerprint of `director.py --library` does this now. Test with 760 songs (57 hours), 200 random places, song files with a little noise: the exact place after 4 s of sound in 76.5 % of the cases, after 8 s in 84 %. 14 to 17 % gave another place in the same song, most of them with almost the same sound. No wrong song. One search takes 8 ms.
- **Get the best words:** time is not important here, so use every source and let them agree:
  - the full offline lyrics database (the LRCLIB dump, see `setup.sh lyrics-db`), searched with the words that were heard, not with the file name
  - all speech engines of the live words, on the whole song and not on short windows
  - the separated voice, and the vocal stem when there is one
  - the lyric text gives the correct words, the engines give their times. Repeated parts check each other.
- Store only proven words. Goal: 98 % right, the same as gate 14.
- When the place is lost or not sure, the live words continue.

Open:
- The word quality of the calculation is not measured. Start with about 10 songs that have known lyrics.
- Calculation time: earlier index runs took 77 to 102 s for each song, thus 28 to 38 hours for 100 hours of music.
- The director waits about 12 s before it trusts a place. The test shows that it can be sooner.
- One entry can have 50 minutes at most. Cut a longer recording into parts.
- Not tested: two songs mixed together, a changed speed, sound through BlackHole.
