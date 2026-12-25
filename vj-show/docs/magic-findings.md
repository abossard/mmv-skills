# Magic 3.0: what we found

All items were measured in Magic on the show machine (MacBook Pro M1 Max) on 2026-12-25, unless a different source is given.

## Audio: restart the output device after each open
- After Magic opens a project, the audio inputs give **no values**. This is also true when Magic opens the same file again.
- The fix: **Input Sources window > drop-down button (top right) > Audio Output Device > Restart Output Device**.
- "Restart Input Device(s)" (in Audio Input Devices) does **not** fix it.
- Magic has this command only in that menu. It is not in the menu bar, and OSC, MIDI or a project setting cannot start it.
- `python3 vj-show/build.py --open` does it for you. Use it for each open. It needs the Accessibility permission for the terminal.
- If you open a file by hand, do the menu steps by hand.

Proof (`out/evidence/audio-restart.txt`, menu picture `out/evidence/restart-output-device-menu.png`), 20 s for each reading:

| Step | `/vj/level` from Magic | Level on BlackHole (RMS) | Correlation |
|---|---|---|---|
| Open, no restart | 0.0000, all messages | 0.23 | 0.15 |
| `build.py --open` | mean 0.57, max 0.91 | 0.20 | 0.78 |

## `/vj/level`
- It is the volume that Magic hears on Source 0.
- In silence, Magic sends a short 0.00001 and then 0 once a second. Read a value below 0.001 as silence.
- Silence and a deaf Magic look the same. Compare with the level on BlackHole.

## Magic crashed one time
- Magic stopped with a segmentation fault in its audio thread during an open, on a day with many opens and output restarts.
- Report: `~/Library/Logs/DiagnosticReports/Magic-2026-12-25-114533.ips`.
- `build.py --open` started Magic again with no other step.

## Project facts
- A scene module draws one look. InputSelector draws only its selected input: with a very heavy look loaded but not selected, the frame rate stayed at 115 fps; selected, it fell to 8 fps.
- A deck with power off draws nothing: a heavy look on the idle deck did not change the frame rate.
- A new deck look gets power 0.5 s before it can show, and the transition value is one frame late. We found no black frame at a deck change.
- An ISF module with two image inputs gets two input pins, in the order of the inputs in the file.
- A bundled module with two connections draws them over each other. The first connection is on top.
- `SyphonClient` with `Server` = `VJ Words` connects to the stream of `words.py`.
- `TextFile` misses a reload that comes while its power is off. So it always has power.
- `ColorRGB` with only `Alpha` at 0 does not hide text. Link red, green, blue and alpha.
- `OSCSender` sends a value only when the value changes.
- Magic saves an ISF input under its `LABEL`, when it has one.
- The frame rate follows the display (up to 120 fps), not the 60 fps in the project.
- Masks of Magic (Shape Mask, Crop and Feather) change only alpha. `S_Transition` multiplies colour by alpha, so they work.

## Flash limit in Magic
Full frame strobe at 10 Hz, 5 s recording over Syphon:

| | Large flashes in the worst second |
|---|---|
| Without `S_Safety` | 11 |
| With `S_Safety` | 3 |

The steady picture was the same before and 3 s after the strobe.

## Frame rate
`/vj/fps` at 1920x1080, with 52 looks loaded, while builds and model jobs ran on the same Mac (load 70 or more):

| Case | Lowest value |
|---|---|
| Each of the 52 looks | 105 |
| Each transition style between the two most costly pairs of looks, words off and on | 82 |

- At load 128, two looks that were each more than 5 ms fell to 25 to 50 fps in a transition. They are not in `looks.json` now.
- A look must stay under 5 ms of GPU time. `looks.json` holds the estimate in `cost`.
- Quit builds and model jobs before a show.

## Frame-to-frame steps
Mean difference between two Syphon frames. The limit of gate 5 is 0.04 to 0.05.

| Case | Largest step |
|---|---|
| Two looks that do not move: dissolve, wipe | 0.011 |
| The same, the director stops in the middle of a transition | 0.004 |
| The same, forced cut | 0.395 |
| `fluid_liquid_c` held, a hit rises in one frame | 0.051 |
| `fluid_liquid_c` held, a hit rises over 30 ms | 0.018 |

The transition and the director stop add almost no step. The steps come from the hits in the looks.
