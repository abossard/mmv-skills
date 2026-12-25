# Verification

One command runs the show the way the operator does: `python3 vj-show/verify.py`. It opens `out/Show.magic` in Magic, uses the live audio on BlackHole, drives the show and reads the real Syphon output.

## Rules
- The normal case is a song the show has never heard, with an empty library. Gates 3, 5, 6, 8 and 14 are run and reported for this case first, then with a library match.
- A result counts only if Magic receives audio during the test. Gate 1 runs first. If it fails, every later gate is **not proven**.
- The builder does not write its own acceptance test.
- Each gate is shown to fail when the thing is broken (negative control). A gate that cannot fail proves nothing.
- Each gate writes evidence to `out/verify/<time>/`: numbers, frames, logs. `report.md` lists PASS, FAIL or NOT PROVEN.
- PASS or FAIL depends only on the target. The load of the computer is recorded and excuses nothing.
- A gate that needs a person or a camera stays NOT PROVEN. No estimate replaces it.
- The test never pauses the music and never changes system audio settings.

## Gates
| # | Gate | Pass | Negative control |
|---|---|---|---|
| 1 | Magic hears the music | after open and audio restart, `/vj/level` follows the level measured on BlackHole (correlation over 20 s) | open without the restart: level stays 0 |
| 2 | Every look renders | each look in `looks.json`, set by OSC: frame not black, not a single flat colour, no Magic error dialog | a look with a broken shader fails |
| 3 | Every look reacts | picture change follows the audio, and differs from the same look with audio input at zero | zero gain: no reaction |
| 4 | Frame rate | `/vj/fps` at least 57 for each look and during each transition style, at 1920x1080 | a deliberately heavy shader fails |
| 5 | Soft changes | with no drop event, no frame-to-frame jump above the threshold at any transition | a forced cut is detected |
| 6 | Drop cut | an armed or cue drop changes the picture within 100 ms of the downbeat | not armed: no cut |
| 7 | Flash safety | strobe input and all operator controls at maximum: at most 3 large flashes in any second on the recording (IRIS, else own analysis) | the same input without `S_Safety` fails |
| 8 | Director failure | stop the director: the look holds, sound reaction continues, no cut | |
| 9 | Song memory | a song heard once is recognized on replay from a file, position error under 0.5 s | an unknown song is not recognized |
| 10 | Manual | the manual matches the built `.magic` (generated from the same data) | change `looks.json` without build: fails |
| 11 | MIDI Mix | injected MIDI messages drive every control. Real knob numbers: needs the operator | |
| 12 | Light follows the beat | test hits in BlackHole: the light in Magic's Syphon output reaches half of its rise within 45 ms, on the mean of 120 hits. No result while 45 ms is inside the error of the measure | the same show with a light that rises in 300 ms: too late |
| 13 | New operator runs a set, VJ judgement | needs people | |
| 14 | Words are right | on songs with known lyrics, at least 98 % of the words **shown** are correct; wrong words are listed. A quiet voice only changes the style | noise and a mismatched lyric file show nothing |
