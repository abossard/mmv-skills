# Verification harness

`vj-show/verify.py` is the acceptance test of the show. `verification.md` is its specification.

## Run

| Task | Command |
|---|---|
| Run every gate in Magic | `python3 vj-show/verify.py --music "<folder of songs>"` |
| Run only some gates | `python3 vj-show/verify.py --gates 2,5` (gate 1 always runs) |
| Do not touch Magic | `python3 vj-show/verify.py --offline` |
| Test the measures | `.venv/bin/python -m unittest discover -s vj-show -p test_verify.py` |
| Build the flash analyzer (one time) | `python3 vj-show/verify.py --build-iris` |

Before you start:
- Music plays, and `BlackHole 2ch` receives it. With `--music`, gates 6 and 9 need silence instead: they play their own songs.
- Magic can be open. The harness replaces its project.
- The terminal has permission for Accessibility, Automation and Microphone.
- The build of the flash analyzer needs `cmake`, `ninja` and the Homebrew `ffmpeg`.

Gates 9 and 14 need `--music`. Gate 9 takes any audio file. The real song of gate 6 and the reference words of gate 14 need a `.vdjstems` file next to the song. The harness only reads them. It plays songs for gates 6 and 9. During that time it holds `.work/playback.lock`. It does not control a music player: if `BlackHole 2ch` has sound at that moment, the gate is NOT PROVEN.

A run in Magic with approximately 50 looks takes approximately one hour.

## Frozen copy

A run first copies the show to `out/verify/<date-time>/frozen/`, then runs from that copy. Edits of the show during the run do not change the result.

- The copy has the source files, the harness, `out/Show.magic` and each shader that `Show.magic` or `looks.json` names.
- Shaders from other folders go to `frozen/external/`.
- The speech models and the lyric database are links to `vj-show/data/`.
- The song memory is not copied. The director in the test starts with no known songs.
- `report.md` lists the referenced files that do not exist.

## Results

- `report.md` starts with the number of Magic crashes.
- "Instruments" shows that each measure works and can fail, on this computer, in this run.
- "Gates" shows one result for each gate. The numbers are below the table.

| Result | Meaning |
|---|---|
| PASS | The measure passed, and the negative control failed as it must. |
| FAIL | The measure did not pass. |
| NOT PROVEN | The run cannot tell. The `reason` or `error` entry says why. |

- If gate 1 does not pass, no other gate counts.
- `load_average_1min` is the computer load. It does not change a result: a gate compares the measure with its target.
- `missed` lists each missed target of gates 4, 6 and 12.
- `negative_control_caught: false` means that the gate could not fail.
- Gate 5 `pairs_that_cannot_detect_a_cut` lists pairs of looks that move so much that a cut does not show. The gate uses more pairs until three pairs show a cut.

## Gates

| # | What a PASS proves | What it does not prove |
|---|---|---|
| 1 | Magic receives the BlackHole audio after the audio restart | that the gain is correct for a venue |
| 2 | each look shows a picture, and the look number changes it | that a look is beautiful |
| 3 | each picture changes with the sound, more than without audio | which sound moves which property. A steady beat can look like a reaction |
| 4 | the frame rate at 1920x1080 on this computer and load | the frame rate on a different display or computer |
| 5 | no large step at dissolve and wipe for the pairs of looks that the gate used | each pair of looks |
| 6 | with `--music`: the real director cuts on the drop of a real song. The kick stem gives the true time | drops that the director does not know yet |
| 6 | without `--music`: the director logic cuts on an injected drop | live drop detection |
| 7 | EA IRIS finds no flash failure on the Syphon recording | medical safety. The projector and the room are not measured |
| 8 | the look holds after the director stops, and there is no cut | a director that hangs but does not stop |
| 9 | a song that was heard one time is recognized, with its position | songs in a long DJ mix without pauses |
| 10 | `Show.magic` agrees with `looks.json`, and `MANUAL.md` or the manual page names each look | that the manual is easy to read |
| 11 | injected MIDI messages operate each control of the director. A scripted phrase takes the place of the transcriber | the knob numbers of the real MIDI Mix. The text in the picture. The master fader and BLACK in Magic, if Magic does not take the virtual device |
| 12 | the light in the show chain follows a hit in the sound within 45 ms. The harness plays the hits into BlackHole only, so you do not hear them. Music can play | the delay that the display and the loudspeaker add |
| 13 | nothing: a person must do this | |
| 14 | the words that the word policy of `vocals.py` shows agree with reference lyrics | the picture of the words in Magic |

## Code

| File in `verification/` | Content |
|---|---|
| `run.py` | one run and `report.md` |
| `snapshot.py` | the frozen copy |
| `measures.py` | calculations, limits |
| `devices.py` | BlackHole, OSC, Syphon, song player |
| `magic.py` | Magic as the object under test, broken projects for negative controls |
| `proofs.py` | instrument proofs |
| `gates_show.py` | gates 1 to 8 |
| `controls.py` | gate 11 |
| `gates_files.py` | gates 9, 10, 14 |
| `songs.py`, `iris.py` | local songs and stems, flash analyzer |

## Glossary

| Term | Meaning |
|---|---|
| gate | one acceptance check with a pass rule |
| negative control | the same check on a broken case. It must fail |
| look | one scene of the show |
| stem | one instrument of a song as a separate sound track |
| frozen copy | the files of the show as they were when the run started |
