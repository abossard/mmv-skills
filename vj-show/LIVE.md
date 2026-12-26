# Live show: the MIDI Mix controls Magic

## Start

1. Once: `brew install blackhole-2ch`, then make a Multi-Output Device in Audio MIDI Setup with your speakers and BlackHole 2ch. Send the sound of the Mac to it.
2. Connect the MIDI Mix. It must send on MIDI channel 1 (factory setting).
3. Run `vj-show/show`.
4. Push **SEND ALL** on the MIDI Mix. The show then knows where each knob and fader is.

To stop, quit Magic. Nothing else runs.

## The MIDI Mix at a glance

```
              1      2      3      4       5       6      7      8
 top knob    look A look B speed  colour  second  CHAOS  sound  fade
                                  turn    tone           follow time
 middle knob which effect the strip uses
 bottom knob how much the sound drives the strip
 MUTE        look 1 to 8 of the bank                                  BANK < >
 REC ARM     effect of the strip at full, while held                  SOLO (hold)
 fader       TAPE   TEAR   SMEAR  WARP    MIRROR  CRUSH  BURN   HIT    master: brightness
```

## Play through once

Start the music, then push **SEND ALL**.

1. **MUTE** 1 to 8: eight looks. Push one again: its variant. Go to another look and back: the variant is still there.
2. **BANK** right: next bank of looks. There are 9. Bank 8 and 9 fill the screen.
3. Hold **SOLO**, push **MUTE**: colour.
4. Move **fader** 1 to 8 one at a time. Turn the **middle knob** of the strip to change the effect.
5. Hold **REC ARM** buttons on the beat.
6. Turn a **bottom knob** up: the drums now drive that strip.
7. **Top knob 3**: stop and run. **Top knob 4**: turn the colours.
8. **Top knob 8** up, then change the look: it fades.
9. Hold **BANK** left, push **REC ARM** 1: text. Push it again: next style.
10. **Top knob 6** up: chaos. Left again: calm.
11. **Master fader** down: black.

## Controls

Nothing changes by itself.

| Control | Function |
| --- | --- |
| **MUTE** 1 to 8 | Look 1 to 8 of the bank. Push the same button again for its next variant. Each look keeps its variant until the show restarts |
| **BANK** left, right | Other bank of 8 looks. It changes when you let the button go |
| Hold **SOLO**, push **MUTE** 1 to 8 | Colour: acid, blood, ice, violet and green, fire, toxic, white, dusk |
| Hold **BANK** left, push **REC ARM** 1 to 8 | Line 1 to 8 of `text.txt` in the picture, while you hold REC ARM |
| Hold **BANK** right, push **REC ARM** 1 to 8 | Line 9 to 16 |
| **Fader** 1 to 8 | Amount of the effect strip. Down is off |
| **REC ARM** 1 to 8 | The effect of the strip at full, while you hold it |
| **Master fader** | Brightness |

Each strip has one effect group:

| Strip | Group | Middle knob picks: left, centre, right | Sound that drives it |
| --- | --- | --- | --- |
| 1 | Tape | VHS Glitch, Bad TV, picture roll | kick |
| 2 | Tear | Glitch Shifter, Pixel Shifter, Slit Scan | snare |
| 3 | Smear | Zooming Feedback, Time Glitch RGB, Micro Buffer RGB | bass |
| 4 | Warp | Ripples, Twirl, Cubic Warp | kick |
| 5 | Mirror | Mirror, Kaleidoscope, Quad Tile | snare |
| 6 | Crush | Pixellate, Edges, RGB Halftone | hi-hat |
| 7 | Burn | Colour Invert, Solarize, Thermal Camera | hi-hat |
| 8 | Hit | Shake, Chroma Zoom, RGB Strobe | kick |

Bottom knob of a strip: how much the sound drives its effect. Left is not at all.
Mirror, Colour Invert, Thermal Camera and RGB Strobe have no amount: they are on as soon as the fader moves.

| Top knob | Function |
| --- | --- |
| 1, 2 | Two settings of the look |
| 3 | Speed of the motion: left stops, centre is normal, right is 4 times |
| 4 | Turns all colours |
| 5 | Adds the next colour pair as a second tone |
| 6 | **Chaos**: effects and time jumps fire by themselves. Left is off |
| 7 | How strongly the picture follows the sound |
| 8 | Time of a look change: left is a cut, right is 4 seconds |

## Banks

| Bank | Looks |
| --- | --- |
| 1 | tunnels, grids, terrain |
| 2 | fluids, particles, ribbons |
| 3 | fractals, liquids and borrowed shaders |
| 4 | generators of Magic: spectrum, stars, lines, noise, fractal, waveform, shapes |
| 5 | void: few shapes in much black |
| 6 | signal and light: data, dials, matrix, metaballs |
| 7 | more terrain, ribbons and tunnels |
| 8 | full screen: love and longing |
| 9 | full screen: betrayal and euphoria |

## Text

`text.txt` holds the 16 lines, one line each. Change it, then run `vj-show/show` again. A long line is drawn smaller.
Push the line that you showed last once more: it takes the next of the five styles. Another line keeps the style.

## Companion (optional)

It needs the Python packages. Install them once, in the mmv-skills folder:

```sh
uv venv -p 3.12 .venv
uv pip install -p .venv/bin/python -r vj-show/requirements.txt
```

`uv` does not read the settings of `pip`: if `pip` uses its own package index, set `UV_INDEX_URL` to it.

Stop the companion with Control+C.

| Command | Effect |
| --- | --- |
| `.venv/bin/python vj-show/companion.py` | Lamps of the MIDI Mix show the look, the colour and the effects that are on |
| `... companion.py say "TEXT"` | Shows the text in the picture |
| `... companion.py say` | Shows each line that you type or pipe in, for lyrics and other text that is not in `text.txt` |
| `... companion.py auto --every 16` | Another look and colour each 16 seconds. It overrides MUTE and SOLO |

## Limits

- The lamps need the companion. Magic cannot send MIDI.
- A knob or fader that is fully left or down when you push SEND ALL keeps its start value until you move it.
- A flash limit stays on the final picture, also for RGB Strobe and Colour Invert.
- The kick, snare and hi-hat need the audio input of Magic. `vj-show/show` restarts it. After you open the file by hand, restart it yourself: **Window > Input Sources Window...**, the drop-down button (top right), **Audio Output Device**, **Restart Output Device**.

## Looks and shaders

`live_show.py` names the looks of each bank. `looks.json` describes the looks that are not generators of Magic. 13 looks use borrowed shaders that are not in this repository: `VJ_SHADER_ROOT` names their folder (default: `synesthesia-visuals/magic` next to the repository). `looks.json` holds the licence of each look.

A shader of `shaders/` writes three light amounts, not a colour: red is the main colour, green the accent colour, blue white. `S_Grade.fs` turns them into the chosen colour. Its float inputs, in this order: `Beat`, `Kick`, `Snare`, `Hat`, `Bass`, `Energy`, `Tension`, `Drop`, `ParamA`, `ParamB`, `Variant`. All motion comes from `Beat`. `tools/render.py` draws and lints a shader without Magic.

## Check

`.venv/bin/python -m pytest vj-show/test_live_show.py vj-show/tools` checks the built project and the flash limit without Magic.

`.venv/bin/python vj-show/verification/live_midi.py` operates each control in Magic over the IAC Driver and checks the state and the picture. Frames: `vj-show/out/live-check/`.
