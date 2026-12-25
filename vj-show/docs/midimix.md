# MIDI Mix layout

`director.py` reads the Akai MIDI Mix (factory map). Magic also reads the master fader and the BLACK button, so they work when the director is stopped.

## Faders

| Fader | Function | Value before you move it |
|---|---|---|
| 1 | `ParamA` of the look | middle |
| 2 | `ParamB` of the look | middle |
| 3 | level of the words | full |
| 4 | tension (a build by hand) | zero |
| Master | brightness | full |

## Buttons

| Button | Name | Function | Light is on when |
|---|---|---|---|
| Mute 1 | NEXT | change the look in 4 beats | a change runs |
| Mute 2 | HOLD | keep the look. No automatic changes | HOLD is on |
| Mute 3 | BLACK | black. Push again to return | BLACK is on |
| Mute 4 | SAFE | go to the calm look and stay | SAFE is on |
| Mute 5 | MANUAL | no automatic changes. NEXT, chapters and armed cuts operate | MANUAL is on |
| Mute 6 | BEAT ONE | push on the first beat of a bar. For a known song, the cue file keeps the correction | each first beat |
| Mute 7 | HALF | half the tempo | |
| Mute 8 | DOUBLE | double the tempo | |
| Rec arm 1 | ARM CUT | the next drop is a cut. No other change starts before it | a cut is armed |
| Rec arm 2 | MARK DROP | push on a drop. The cue file keeps the mark | |
| Bank left | BACK | previous chapter | the show is not in the first chapter |
| Bank right | FORWARD | next chapter | the show is not in the last chapter |

- Solo lights 1 to 7 show the chapter: Arrival, Blueprint, Descent, Organism, Horizon, Overload, Afterglow.
- To cut on a drop that you hear before the director does: push ARM CUT, then push MARK DROP on the drop.

## A different map

1. Run `.venv/bin/python vj-show/director.py learn`.
2. Move each fader and push each button when the program asks.

The map is saved in `vj-show/data/midimix.json`. Use it with `--midi-map vj-show/data/midimix.json`. Without this option the director uses the factory map. Magic keeps the factory notes for the master fader (CC 62) and BLACK (note 7).
