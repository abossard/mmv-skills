# VJ show: design

## Parts
- **Magic** draws the picture and reacts to sound. It reads kick, snare, hat, bass and level from BlackHole itself, so light follows sound with no detour.
- **director.py** (the one helper script) listens to BlackHole, recognizes songs, follows beats and song parts, reads the MIDI Mix, and sends decisions to Magic as OSC.
- **vocals.py** (module of the director) transcribes the voice and decides which words can show. **words.py** (module) draws them into the Syphon stream `VJ Words`. See `docs/words.md`.
- If the director stops, Magic holds the current look, keeps reacting to sound and never cuts.
- A director that starts again within 10 minutes starts from `out/show.json`: the same looks and colours.
- If BlackHole gives no audio, the director continues with silence and opens the input again. It also connects the MIDI Mix again after a new plug-in.
- No part depends on a music player or a screen. Audio comes from BlackHole only. Render size is a build option.

## Folder
| Path | Content |
|---|---|
| `shaders/` | own ISF shaders: `G_*.fs` generator, `M_*.fs` mask, `F_*.fs` modifier, `S_*.fs` show chain (transition, grade, safety) |
| `looks.json` | the looks: family, generator, mask, modifier, chapters, cost, author, licence |
| `build.py` | builds `out/Show.magic` from `looks.json` |
| `director.py` | runtime helper |
| `palettes.json` | two colour pairs for each chapter. The director reads it again when you save it |
| `words.json` | rules and typography of the words |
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
- Quality: anti-aliased edges (`fwidth`), eased motion, depth or layering, a clear composition with dark space. Lit area under 40% except at a drop. No rainbow, no plain centered primitive, no uniform noise wallpaper, no default "spectrum bars".
- Each sound element moves one property. Write the mapping in `DESCRIPTION`.
- Safety: no own strobe. No high-contrast stripes that flicker or reverse.

## Families (12)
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
| mask | mask | aperture, slats, iris, portal, matte |
| modify | modifier | mirror, fold, echo, slice, warp |

## A look
One generator, an optional modifier, an optional mask, a palette from the chapter. The show plays only looks that are in `looks.json`. Chain in Magic: generator → modifier → mask.

## Show chain
deck A, deck B → `S_Transition` (progress, mode) → `W_words` (words) → `S_Grade` (palette) → `S_Safety` (flash limit on the final picture) → master dim and blackout.

## OSC: director → Magic (port 8000)
`/vj/alive` counter · `/vj/beat` · `/vj/bpm` · `/vj/deckA` `/vj/deckB` look number · `/vj/xfade` 0 = A, 1 = B · `/vj/mode` transition style · `/vj/tension` · `/vj/drop` · `/vj/paramA` `/vj/paramB` · `/vj/variantA` `/vj/variantB` · `/vj/mainR|G|B` `/vj/accentR|G|B` · `/vj/dim` · `/vj/black` · `/vj/words` fader × level of the text · `/vj/wordMode` picture of the text

Magic → director (port 8001): `/vj/fps` · `/vj/level`.

## Music
1. Unknown song: live beat and song-part detection. Only soft changes.
2. The director records features and a fingerprint of what it hears. After the song ends it makes a cue file.
3. Next time the fingerprint gives song and position. The cue file drives the show.
4. The operator marks a drop by ear with one button. Marks are saved in the cue file.
5. `index` uses the beat grid of the whole mix. It uses the grid of the kick and hihat stems only when that grid fits the kick stem clearly better (105 VirtualDJ grids: mean F 0.968, stems only 0.951, mix only 0.966).

## Words
- A wrong word is the worst failure. No word is better.
- A word shows only if the director heard it, and lyrics or a second transcriber agree.
- A song position alone never shows a word. In a known song, the words of the stored line (prepared words, else lyric lines) show only as far as they were heard at that position, three or more in a row. If a stored line is at that position and does not confirm the heard words, no word shows.
- Words come some seconds after the voice. A quiet voice gives dimmer words.
- MIDI Mix: HIDE WORD, MORE WORDS, FEWER WORDS.
- Online lookup of the song name and lyrics is optional. `--no-network` stops it. Words then operate offline.

## Change grammar
| Event | Change |
|---|---|
| drop from a cue file, or armed by the operator | cut on the downbeat. A cue drop counts only when the music runs into it, not when a song is recognised inside it |
| drop found live, not armed | 2 beats dissolve |
| build starts | 8 beats wipe |
| breakdown starts | 16 beats slow dissolve |
| new song or silence | 8 beats dissolve |
| 32 beats in the same groove | 4 beats dissolve |
| 4 beats before a known drop | near black (6 % light). The drop brings the light back at once. Not in HOLD, SAFE or MANUAL |

One look family stays for 64 to 128 beats (32 in Overload). Inside that time, groove, build and drop select another look of the family, with another mask, modifier or variant. A breakdown can leave the family for a calm look. A new song, a chapter and NEXT are free.

A change never starts while one runs. Only a drop can be a cut. Both decks never hold the same look: a look has one set of parameters.
