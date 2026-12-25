# VJ show: design

## Zero config, stateless (user decision, the default way to run)
- One command from a fresh clone starts the show, `vj-show/show`: it installs what is missing, checks (`setup.sh ensure`), builds, opens Magic, restarts its audio and runs the director. Nothing to edit, nothing to prepare. One thing stays by hand: the Multi-Output Device that sends the sound of the Mac to BlackHole.
- The only input is the audio stream. Loopback input and MIDI Mix are found automatically. Without a MIDI Mix the show runs by itself.
- Stateless: a default run depends on nothing that an earlier run wrote (installed packages and models aside). No library, no learned state, no resume.
- No network by default (assumed: privacy and no hidden dependency). The first install needs it.
- Alternatives are explicit options of the command:

| Option | Effect |
|---|---|
| `--library` | keeps the songs it hears and knows the indexed ones (`data/`) |
| `--online` | song names and lyrics from the network |
| `--small-models` | words from the CPU models |
| `--language CODE` | fixed language; default: detected |
| `--midi-map FILE` | the map that `director.py learn` made |
| `--size WxH` | render size |
| `--dry-run` | install, check, build; say what was found; Magic is not opened |

A second machine is not built yet.

## Priority (user decision)
1. **The audio stream alone.** Any song, any source, never heard before, empty library. Beat, song parts, changes, colours, emotion and words work from this. This is the normal case and it gets the quality work first.
2. **A match in the library (about 1000 songs).** A bonus on top: exact position, known drops, stored words. If the match is lost or unsure, the show goes on as in case 1, with no cut.

## Parts
- **Magic** draws the picture and reacts to sound. It reads kick, snare, hat, bass and level from BlackHole itself, so light follows sound with no detour. A hit rises over 30 ms, so that one frame cannot make a jump.
- **director.py** (the one helper script) listens to the loopback input (BlackHole 2ch first, the device that Magic hears), follows beats and song parts, reads the MIDI Mix, and sends decisions to Magic as OSC. With a library it also recognizes songs.
- **vocals.py** (module of the director) transcribes the voice and decides which words can show. **words.py** (module) draws them into the Syphon stream `VJ Words`. See `docs/words.md`.
- If the director stops, Magic holds the current look, keeps reacting to sound and never cuts.
- A director that starts again picks new looks: nothing is resumed.
- The director shows only the looks whose shaders are on the machine. SAFE is one of our own shaders, the same look on every machine.
- If BlackHole gives no audio, the director continues with silence and opens the input again. It also connects the MIDI Mix again after a new plug-in.
- No part depends on a music player or a screen. Audio comes from BlackHole only. Render size is a build option.

## One or two machines (user decision)
For now everything runs on one Mac. Do not build the two-machine case yet.
Normally one Mac runs everything. Magic may run on a dedicated machine. Then:
- Director and models stay on the listening Mac. Magic is reached by a host setting (default: this machine). No other code differs between one and two machines.
- Syphon works only inside one machine. So the word drawing (`words.py`) runs next to Magic and gets the text items from the director over the network.
- Magic needs its own audio input with the same music.
- Build, open and audio restart run on the Magic machine.

## Folder
| Path | Content |
|---|---|
| `shaders/` | own ISF shaders: `G_*.fs` generator, `M_*.fs` mask, `F_*.fs` modifier, `S_*.fs` show chain (transition, grade, safety) |
| `looks.json` | the looks: family, generator, mask, modifier, chapters, cost, author, licence |
| `build.py` | builds `out/Show.magic` from `looks.json` |
| `VJ_SHADER_ROOT` | environment variable: the folder of the borrowed shaders, which are not in this repository. Default: `synesthesia-visuals/magic` next to the repository. A look without its file is skipped, and its number shows another look |
| `director.py` | runtime helper |
| `palettes.json` | two colour pairs for each chapter. The director reads it again when you save it |
| `words.json` | rules and typography of the words |
| `emotion.py` | says which emotion the show has, from the lyrics or from the operator |
| `emotions.json` | for each emotion: colours, change style, word modes. The key `show` sets how the director uses them |
| `tools/` | development tools (headless renderer, measurements) |
| `docs/` | visual language, storyboard, cue card, checklist |
| `out/`, `data/` | generated files, song memory. Not in git |

## Colour contract
Looks do not choose colours. A generator writes three light amounts, not a colour:
- red channel = **main** light
- green channel = **accent** light
- blue channel = **white** spark
- black = no light

`S_Grade.fs` turns the three amounts into the palette of the current chapter. The pairs are in `palettes.json`. A new pair fades in. It changes at once only on a hard cut. Knobs: NEXT PAIR goes to another pair, TURN HUE turns both colours. Masks and modifiers move or cut pixels and keep the channels apart. A borrowed full-colour shader goes through `F_Ink.fs`, which turns brightness into main and accent light.

With an emotion, `S_Grade.fs` uses the palette of the emotion in `emotions.json`: two main colours, two accent colours and a ground. See `docs/emotion-language.md`. Without an emotion, the director sends the chapter colours, a black ground and `spread`, `shade`, `pastel` = 0, which gives the two colour picture.

## Shader inputs
All own shaders declare exactly these float inputs, in this order, plus `inputImage` (image) for masks and modifiers:

| Name | Range | Meaning |
|---|---|---|
| `Beat` | 0 and up | musical position in beats. All motion comes from this, not from `TIME` |
| `Kick`, `Snare`, `Hat` | 0..1 | hit envelopes |
| `Bass`, `Energy` | 0..1 | bass level, overall level |
| `Tension` | 0..1 | rises during a build |
| `Drop` | 0..1 | 1 at a drop, then falls |
| `ParamA`, `ParamB` | 0..1, default 0.5 | operator knobs. Each shader states what they do in `DESCRIPTION` |
| `Variant` | 0..3 | four clearly different settings of the same idea |

## Shader rules
- ISF for Magic: GLSL 1.20 style (`gl_FragColor`, `IMG_NORM_PIXEL`, `isf_FragNormCoord`, `RENDERSIZE`). Constant loop bounds. A `PASSES` list ends with a non-persistent output pass.
- Any screen: correct aspect from `RENDERSIZE`; no pixel constants that change the look between 1280x720 and 3840x2160.
- Cost at 1920x1080 on an M1 Max: a whole look (generator, modifier, mask) under 5 ms, the show chain under 4 ms. A crossfade draws two looks.
- The `field` looks fill the screen. The limits of lit area and dark space do not apply to them.
- Quality: anti-aliased edges (`fwidth`), eased motion, depth or layering, a clear composition with dark space. Lit area under 40% except at a drop. No rainbow, no plain centered primitive, no uniform noise wallpaper, no default "spectrum bars".
- Each sound element moves one property. Write the mapping in `DESCRIPTION`.
- Safety: no own strobe. No high-contrast stripes that flicker or reverse.

## Families (13)
| Family | Role | Intent |
|---|---|---|
| void | generator | minimal: few lines or one shape in much black |
| grid | generator | architecture: planes, scan light, structure |
| tunnel | generator | travel into depth |
| fractal | generator | self-similar space |
| fluid | generator | slow organic matter |
| particle | generator | swarms, dust, stars |
| terrain | generator | landscape and horizon |
| optic | generator | interference, moiré, light physics |
| ribbon | generator | flowing lines and fields |
| signal | generator | the sound itself as data |
| field | generator | full screen colour of one or more emotions, with the grounds that it allows |
| mask | mask | aperture, slats, iris, portal, matte |
| modify | modifier | mirror, fold, echo, slice, warp |

## A look
One generator, an optional modifier, an optional mask, a palette from the chapter. The show plays only looks that are in `looks.json`. Chain in Magic: generator → modifier → mask.

## Show chain
deck A, deck B → `S_Transition` (progress, mode) → `W_words` (words) → `S_Grade` (palette) → `S_Safety` (flash limit on the final picture) → master dim and blackout.

## Flash limit
A flash (ITU-R BT.1702-3, SDR, peak white 200 cd/m²) is a rise and a fall of relative luminance of 0.1 or more, with the darker level below 0.8. For any input, the picture that `S_Safety` gives out has:
- in each block of 2x2 tiles of a 16x9 grid (at each tile position), and in the whole frame: not more than 3 flashes of the mean luminance in any 1.05 s;
- in cells of 1/96 of the width: not more than 20 % of the frame that flashes more than 3 times in 1.05 s. BT.1702 permits 25 %.

Not in the guarantee: a pattern finer than a cell that keeps the mean light of each cell; a change to or from saturated red that keeps the luminance; the risk of a sequence longer than 5 s; the gamma and the white level of the projector.

Tests: `test_build.py` (strobes) and `test_safety.py` (the emotion looks with all hits on and off).

## OSC: director → Magic (port 8000)
`/vj/alive` counter · `/vj/beat` · `/vj/bpm` · `/vj/deckA` `/vj/deckB` look number · `/vj/xfade` 0 = A, 1 = B · `/vj/mode` transition style · `/vj/tension` · `/vj/drop` · `/vj/paramA` `/vj/paramB` · `/vj/variantA` `/vj/variantB` · `/vj/mainR|G|B` `/vj/accentR|G|B` · `/vj/main2R|G|B` `/vj/accent2R|G|B` `/vj/bgR|G|B` `/vj/spread` `/vj/shade` `/vj/pastel` second colours, background and their share, see `S_Grade.fs` · `/vj/dim` · `/vj/black` · `/vj/words` fader × level of the text · `/vj/wordMode` picture of the text

Magic → director (port 8001): `/vj/fps` · `/vj/level`.

## Music
1. Unknown song: live beat and song-part detection. Only soft changes. This is every song without `--library`.
2. With `--library`, the director records features and a fingerprint of what it hears. After the song ends it makes a cue file.
3. Next time the fingerprint gives song and position. The cue file drives the show.
4. The operator marks a drop by ear with one button. Marks are saved in the cue file.
5. A position in a known song counts only when it is sure. Repeated parts put the same sound at several places. The director keeps the places of the last 30 pieces of 4 s. The position is sure when one place is in at least 3 more pieces than each other place. Until then, the song is as an unknown song: no cue cut, no dark before a drop, no stored words. A jump that 3 new pieces confirm replaces the old position. After 3 failed lookups in a row, or 3 pieces that fit nowhere, the position is not sure.
7. A DJ speed change up to 4 %: while the position is not sure, the director also looks up the sound at other speeds (pitch fader). The successive positions give the tempo (also with key lock).
8. Two files of one recording become one entry. Two edits stay two entries and do not count against each other. Tags and lyrics are merged field by field.
6. `index` uses the beat grid of the whole mix. It uses the grid of the kick and hihat stems only when that grid fits the kick stem clearly better (105 VirtualDJ grids: mean F 0.968, stems only 0.951, mix only 0.966).

## Emotions
A wrong emotion is worse than none.

- The emotion comes from the lyrics of a known song (`--library`). Without it, only the operator chooses an emotion. `emotion.py --prepare` makes the scores before the show. Weak or divided evidence, no lyrics or no scores give no emotion. Joy at a drop is euphoria.
- The director decides again at each section of the song. In HOLD, SAFE and MANUAL, the emotion does not change by itself.
- The operator can choose an emotion, choose no emotion, or go back to automatic.
- With an emotion, the show plays only the `field` looks of that emotion, on a ground that the look allows.
- A new emotion gets a new look in a soft change. The colours fade.

Settings: key `show` in `emotions.json`. The director reads the file again when you save it. A wrong file keeps the old values.

| Setting | Effect |
|---|---|
| `massive` | without an emotion, in the song parts of `parts`, show the `field` looks of the emotions in `looks_of`. `allowed: false` stops this |
| `grounds` | for each song part, the grounds in order of preference |
| `own_transition` | the changes that use the change style of the emotion. An emotion with the style `cut` uses the normal style: only a drop cuts |
| `transition_beats` | shortest and longest change of an emotion. Not less than 2 beats |
| `apart` | pairs of looks that do not follow each other |

MIDI Mix (factory map):

| Button | Function | Light is on when |
|---|---|---|
| Rec arm 6 (EMOTION PAGE) | open or close the emotion page | the page is open |
| Rec arm 7 (AUTO) | back to automatic | automatic |
| Rec arm 8 (NO EMOTION) | no emotion, by hand | no emotion by hand |
| On the page: Solo 1 to 8, Rec arm 7, Rec arm 8 | the ten emotions in the order of `emotions.json`. Push the chosen one again: automatic | the emotion now |

When the page is closed, the Solo lights show the chapter.

## Words
**User decision: a long delay of the words is heavy.** Do not wait for the end of a long phrase. Measured: the model needs 1.2 to 2.6 s after a phrase ends, so long phrases made the first word about 10 s late. Show words as soon as they are safe.

**User decision: word quality comes before performance.** Large models are allowed and run on the machine of the director. First find the best word quality. Cut for performance only after that. Report the cost of each model.

Where words come from:
1. **Song not recognized:** live transcription (Whisper). A word shows only with proof: lyrics or a second transcriber agree.
2. **Song recognized by fingerprint, position sure:** the stored words of that song, at their stored times, while a voice is heard. No live confirmation.
3. `index` makes the stored words ahead of time, for every song with a voice: transcription of the voice, checked by a second model, and timed lyrics when found. Only proven words are stored.
4. Stored words are found only through the fingerprint identity of the song. Never by file name.

Models: on Apple Silicon `gpu-turbo` (whisper large-v3-turbo) checked by `cpu-small`; elsewhere and with `--small-models`, `cpu-small` checked by `cpu-base`. The language is detected: a fixed language translates other songs, and two models can agree on words that nobody sang.

Measured (9 excerpts of 90 s of songs with timed lyrics, mix only, M1 Max with other load):

| | small | large |
|---|---|---|
| heard words that are in the lyrics | 50 % | 71 % |
| words shown | 1 | 29 |
| shown words that are right | 1 of 1 | 27 of 29 (93 %) |

93 % is under the 98 % of verification gate 14.

Rules:
- With an emotion, hero and line texts use the word modes of the emotion.
- A wrong word is the worst failure. No word is better.
- A quiet voice gives dimmer words.
- MIDI Mix: HIDE WORD, MORE WORDS, FEWER WORDS.
- Online lookup of the song name and lyrics only with `--online`.

## Change grammar
| Event | Change |
|---|---|
| drop from a cue file, or armed by the operator | cut on the downbeat. A cue drop counts only when the music runs into it, not when a song is recognised inside it |
| drop found live, not armed | 2 beats dissolve |
| build starts | 8 beats wipe |
| breakdown starts | 16 beats slow dissolve |
| new song or silence | 8 beats dissolve |
| 32 beats in the same groove | 4 beats dissolve |
| new emotion | 8 beats dissolve, or the change style of the emotion |
| 4 beats before a known drop | near black (6 % light). The drop brings the light back at once. Not in HOLD, SAFE or MANUAL |

One look family stays for 64 to 128 beats (32 in Overload). Inside that time, groove, build and drop select another look of the family, with another mask, modifier or variant. A breakdown can leave the family for a calm look. A new song, a new emotion, a chapter and NEXT are free.

A change never starts while one runs. Only a drop can be a cut. Both decks never hold the same look: a look has one set of parameters.
