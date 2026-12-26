# Magic 3.0: what we found

All items were measured in Magic on the show machine (MacBook Pro M1 Max) on 2026-12-25 and 2026-12-26.

## Audio: restart the output device after each open
- After Magic opens a project, the audio inputs give **no values**. This is also true when Magic opens the same file again.
- The fix: **Input Sources window > drop-down button (top right) > Audio Output Device > Restart Output Device**.
- "Restart Input Device(s)" (in Audio Input Devices) does **not** fix it.
- Magic has this command only in that menu. It is not in the menu bar, and OSC, MIDI or a project setting cannot start it.
- `live_show.py --open` does it for you. It needs the Accessibility permission for the terminal.

| Step (20 s each) | Level that Magic reports | Level on BlackHole (RMS) | Correlation |
|---|---|---|---|
| Open, no restart | 0.0000, all messages | 0.23 | 0.15 |
| Open and restart | mean 0.57, max 0.91 | 0.20 | 0.78 |

## A graph that splits and joins does not load
Magic follows every path of a scene graph when it loads a project. A chain of 8 stages, each using the picture before it 7 times, made Magic load without end (one thread, 1744 frames deep, 100 % of a core). The same effects in one line, switched with Bypass, load at once.

## MIDI and OSC
- Magic reads a MIDI controller by itself. A button gives velocity / 127 while held, and 0 on note off or on velocity 0.
- Two messages in one frame: Magic sees only the last.
- Magic holds the last value of an OSC address. A helper program that starts must clear the values that an earlier one sent.
- Magic cannot send MIDI.
- `OSCSender` sends a value only when the value changes.

## Project facts
- A scene module draws one look. InputSelector draws only its selected input.
- A deck with power off draws nothing.
- An ISF module with two image inputs gets two input pins, in the order of the inputs in the file.
- A bundled module with two connections draws them over each other. The first connection is on top.
- `SyphonClient` needs a few seconds to connect to a new Syphon stream.
- Magic saves an ISF input under its `LABEL`, when it has one.
- The frame rate follows the display (up to 120 fps), not the 60 fps in the project.
- Masks of Magic (Shape Mask, Crop and Feather) change only alpha. `S_Transition` multiplies colour by alpha, so they work.

## Flash limit
Full frame strobe at 10 Hz, 5 s recording over Syphon: 11 large flashes in the worst second without `S_Safety`, 3 with it. The steady picture was the same before and 3 s after the strobe.

## Magic crashed one time
Magic stopped with a segmentation fault in its audio thread during an open, on a day with many opens and output restarts.
