# Live show: the MIDI Mix controls Magic

## Start

1. Send the sound of the Mac to BlackHole 2ch (Multi-Output Device).
2. Connect the MIDI Mix. It must send on MIDI channel 1 (factory setting).
3. Run `vj-show/show`.
4. Push **SEND ALL** on the MIDI Mix. The show then knows where each knob and fader is.

To stop, quit Magic. Nothing else runs.

## Controls

Nothing changes by itself.

| Control | Function |
| --- | --- |
| **MUTE** 1 to 8 | Look 1 to 8 of the bank. Push the same button again for its next variant |
| **BANK** left, right | Other bank of 8 looks |
| **SOLO** 1 to 8 | Colour: acid, blood, ice, violet and green, fire, toxic, white, dusk |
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

## Companion (optional)

It needs the Python packages (`vj-show/setup.sh install`). Stop it with Control+C.

| Command | Effect |
| --- | --- |
| `.venv/bin/python vj-show/companion.py` | Lamps of the MIDI Mix show the look, the colour and the effects that are on |
| `... companion.py say "TEXT"` | Shows the text in the picture |
| `... companion.py say` | Shows each line that you type or pipe in |
| `... companion.py auto --every 16` | Another look and colour each 16 seconds. It overrides MUTE and SOLO |

## Limits

- The lamps need the companion. Magic cannot send MIDI.
- A knob or fader that is fully left or down when you push SEND ALL keeps its start value until you move it.
- A flash limit stays on the final picture, also for RGB Strobe and Colour Invert.
- The kick, snare and hi-hat need the audio input of Magic. `vj-show/show` restarts it. After you open the file by hand, restart it yourself (MANUAL.md, "No movement").

## Check

`.venv/bin/python vj-show/verification/live_midi.py` operates each control in Magic over the IAC Driver and checks the state and the picture. Frames: `vj-show/out/live-check/`.
