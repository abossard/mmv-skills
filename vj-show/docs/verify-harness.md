# Verification harness

`vj-show/verify.py` is the acceptance test of the show. `verification.md` is its specification.

## Run

| Task | Command |
|---|---|
| Run every gate in Magic | `python3 vj-show/verify.py --music "<folder of songs>"` |
| Run only some gates | `python3 vj-show/verify.py --gates 2,5` (gate 1 always runs) |
| Do not touch Magic | `python3 vj-show/verify.py --offline` |
| Test a frozen copy of the show while others change files | `.venv/bin/python .work/verify/freeze.py`, then add `--show .work/verify/frozen/Show.magic` |
| Test the measures | `.venv/bin/python -m unittest discover -s vj-show -p test_verify.py` |
| Build the flash analyzer (one time) | `python3 vj-show/verify.py --build-iris` |

Before you start:
- Music plays, and `BlackHole 2ch` receives it.
- Magic can be open. The harness replaces its project and opens `out/Show.magic` again at the end.
- The terminal has permission for Accessibility, Automation and Microphone.
- The build of the flash analyzer needs `cmake`, `ninja` and the Homebrew `ffmpeg`.

The songs in `--music` must have a `.vdjstems` file next to them. The harness only reads them. It plays songs for gates 6 and 9. During that time it holds `.work/playback.lock` and pauses Spotify.

A full run with 52 looks takes approximately one hour.

## Results

- The harness writes to `vj-show/out/verify/<date-time>/`.
- `report.md` starts with the number of Magic crashes.
- "Instruments" shows that each measure works and can fail, on this computer, in this run.
- "Gates" shows one result for each gate. The numbers are below the table.

| Result | Meaning |
|---|---|
| PASS | The measure passed, and the negative control failed as it must. |
| FAIL | The measure did not pass. |
| NOT PROVEN | The run cannot tell. The `reason` or `error` entry says why. |

- If gate 1 does not pass, no other gate counts.
- `load_average_1min` is the computer load. Above 12, gates 4 and 6 are NOT PROVEN. `result_under_load` shows the result that the harness saw.
- `negative_control_caught: false` means that the gate could not fail.

## Gates

| # | What a PASS proves | What it does not prove |
|---|---|---|
| 1 | Magic receives the BlackHole audio after the audio restart | that the gain is correct for a venue |
| 2 | each look shows a picture, and the look number changes it | that a look is beautiful |
| 3 | each picture changes with the sound, more than without audio | which sound moves which property. A steady beat can look like a reaction |
| 4 | the frame rate at 1920x1080 on this computer and load | the frame rate on a different display or computer |
| 5 | no large step at dissolve and wipe for the three most different pairs of looks | each pair of looks |
| 6 | with `--music`: the real director cuts on the drop of a real song. The kick stem gives the true time | drops that the director does not know yet |
| 6 | without `--music`: the director logic cuts on an injected drop | live drop detection |
| 7 | EA IRIS finds no flash failure on the Syphon recording | medical safety. The projector and the room are not measured |
| 8 | the look holds after the director stops, and there is no cut | a director that hangs but does not stop |
| 9 | a song that was heard one time is recognized, with its position | songs in a long DJ mix without pauses |
| 10 | `Show.magic` agrees with `looks.json`, and `MANUAL.md` or the manual page names each look | that the manual is easy to read |
| 11 | injected MIDI messages operate each control of the director | the knob numbers of the real MIDI Mix. The master fader and BLACK in Magic, if Magic does not take the virtual device |
| 12, 13 | nothing: a person must do these | |
| 14 | the words that the word policy of `vocals.py` shows agree with reference lyrics | the picture of the words in Magic |

## Glossary

| Term | Meaning |
|---|---|
| gate | one acceptance check with a pass rule |
| negative control | the same check on a broken case. It must fail |
| look | one scene of the show |
| stem | one instrument of a song as a separate sound track |
