# Review: the field looks

16 files, `shaders/G_field_*.fs`, 4 variants each, as they were at 14:41 on 25 December.

- **[2]** = rendered or measured with `tools/render.py`. **[3]** = read in the code.
- **[D3]** = art director judgement. Examine it again after a show.

## Result

- **[D3]** Keep 3, fix 12, drop 1.
- **[3]** The show cannot play these looks: `build.py` does not read `shaders/looks-field-*.json`, and `looks.json` has no field look.
- **[2]** Lint: 0 errors, 0 warnings in all 16.
- **[2]** Without a remedy, the flash limit dims the picture during a normal song on `love_warmth`, `love_closeness` and `longing_still`.
- **[D3]** An audience cannot read love, betrayal or awe without a title.

## Numbers [2]

- Cost: slowest frame of the look alone, 1920x1080. Magic was open and the load was high, thus these are upper values. The grade adds up to 0.6 ms. All are below 5 ms. 60 fps in Magic is not measured.
- Kick: share of pixels that change by more than 10 of 255 at the hit, against silence (all sound inputs 0), range of the 4 variants.
- Held: frames of 200 that `S_Safety` dims during the test song at 124 BPM, night and colour grounds.

| Look (`G_field_`) | Verdict | Cost ms | Kick | Held |
|---|---|---|---|---|
| love_tenderness | keep | 3.5 | 4 to 28 % | 0 |
| love_warmth | fix | 1.6 | 0 % at the hit, 22 to 33 % after 0.14 beat | up to 41 |
| love_closeness | fix | 1.2 | 12 to 15 % | up to 82 (variant 3) |
| love_joy | fix | 3.6 | 19 to 47 % | 0 |
| betrayal_cleave | fix | 0.8 | 3 to 16 % | 0 |
| betrayal_coil | fix | 1.2 | 0 % | 0 |
| betrayal_press | fix | 1.8 | 35 to 44 % | 0 |
| betrayal_rupture | fix | 2.6 | 9 to 19 % | 3 (not visible) |
| euphoria_bloom | fix | 0.7 | 0 % at the hit, 8 to 17 % after 0.4 beat | 0 |
| euphoria_dawn | fix | 2.9 | 0 % at the hit, 6 to 11 % after 0.4 beat | 0 |
| euphoria_tide | keep | 0.9 | 0 % at the hit, 2 to 8 % after 0.4 beat | 0 |
| euphoria_fete | drop | 1.4 | 12 to 23 %, variant 2: 0 % | 0 |
| longing_far | keep | 2.3 | 10 to 30 %, variant 3: 0 % | 0 |
| longing_still | fix | 2.0 | 2 to 22 % | up to 67 |
| longing_sink | fix | 3.4 | 0 %, variant 3: 7 % | 0 |
| longing_gone | fix | 4.3 | 2 to 7 % | 0 |

## Remedy for each file

"Tested" = applied to a copy, rendered and linted **[2]**. The copies are in `.work/emotion/field/fix/` (compare with `shaders/`). No file in `shaders/` was changed.

### love_tenderness: keep
- **[D3]** Variants 0 to 2 are the best love pictures: large, soft, clear shape. Variant 3 looks like an accidental crop.
- Tested: in variant 3, `heart = vec2(-0.95, -0.62)` to `vec2(-0.45, -0.35)`.
- **[2]** On paper the flower almost disappears.

### love_warmth: fix
- **[D3]** Good satin, but it says "luxury", not "love". Use it as a quiet ground. Remove `love` from its emotions only if the words do not carry it.
- **[2]** The kick, snare, bass and drop together cause the dimming.
- Tested: `0.75 * Kick` to `0.40 * Kick`, and `mix(15.0, 11.0, Snare)` to `mix(15.0, 13.5, Snare)`. Held frames go to 0. The kick becomes weaker (6 to 11 % of pixels).

### love_closeness: fix
- **[D3]** Variants 1 and 2 look like cells that divide. Variant 0 can look like anatomy. Variant 3 is the elegant one.
- **[2]** Variant 3 has 8 brightness rises in 1.05 s. The snare causes them.
- Tested: `0.10 + 0.20 * Snare` to `0.10 + 0.06 * Snare`, and `0.24 * Snare` to `0.08 * Snare`. Held frames go to 0.
- Not tested: play variants 3 and 0 only.

### love_joy: fix
- **[D3]** The most original look. It reads as joy and spring. With the love palette it reads as coral. The back sheets in variant 2 look like a render error.
- Tested: one hue (0.55) and level `0.060 + 0.020 * hash` for the back sheets, no split. The wall becomes quiet.
- Not tested: remove `love` from its emotions. On colour and night grounds the fronds are pale or muddy: make the joy palettes stronger in `emotions.json`.

### betrayal_cleave: fix
- **[D3]** High quality. It reads as "split". The halves differ too little when no hit comes. Variants 0 and 1 are almost equal.
- Tested: `open` base 0.010 to 0.035, `slide` base 0.11 to 0.24, kick slide 0.050 to 0.110. The mismatch is clear and the kick doubles. No held frames.

### betrayal_coil: fix
- **[D3]** A snake reads at once as danger and jealousy. The eye in variant 2 is near a fantasy game: use it rarely. The hard red patches look like paint errors.
- **[3]** The kick is dead: the swelling is off the screen while `Kick` is high.
- Tested: `passing = -0.5 + 2.0 * fract(Beat)`, `swell = sqrt(Kick) * ...`, and `body *= 1.0 + swell`. Kick goes to 10 to 17 %. No held frames.
- Not tested: `saddle * 0.85` to `saddle * 0.4`.

### betrayal_press: fix
- **[D3]** It reads as anger, not betrayal. **Variant 1 reads as a vulva, mostly on paper and colour. Do not show it.** Colour and paper grounds look like flesh.
- Tested: variant 1 becomes the slanted variant 2, mirrored: `if (variant > 0.5 && variant < 1.5) { variant = 2.0; p.x = -p.x; }`.
- Not tested: use the night ground only.

### betrayal_rupture: fix
- **[D3]** Variant 2 (ground that splits to the horizon) is the strongest betrayal picture of all. Variant 1 looks like a nerve cell. Variants 0 and 3 look like a map.
- Not tested: after line 70 add `if (variant > 0.5 && variant < 1.5) variant = 2.0;`.

### euphoria_bloom: fix
- **[D3]** Variant 2 (rose) is rich. Variant 1 (spikes) is a screensaver kaleidoscope. Variant 3 looks like a geometry plot.
- Tested: `sin(TAU * 0.5 * step_)` to `sin(TAU * 0.5 * sqrt(step_))`. The kick comes after 0.14 beat and is stronger.
- Not tested: map variants 1 and 3 to variant 2.

### euphoria_dawn: fix
- **[D3]** It reads as hope, not euphoria. The flat disc with hard rays is a greeting card, mostly in variant 2 and on paper. Variant 1 (towers) has depth.
- Tested: in `lift`, `fract(Beat)` to `sqrt(fract(Beat))`. The kick comes after 0.14 beat.
- Not tested: soften the disc edge from `2.0 * px` to `0.02`, and remove `love` from its emotions.

### euphoria_tide: keep
- **[D3]** The most massive and most expensive-looking euphoria picture, at night. It is near `love_warmth`: do not play one after the other.
- Tested: in `ring`, `fract(Beat)` to `sqrt(fract(Beat))`. The kick comes sooner.

### euphoria_fete: drop
- **[D3]** Fireworks are the usual screensaver. The dots are small, not massive. `love_joy` covers joy better.
- **[2]** Contrast on colour and paper is 2.1 and 1.4.
- Remedy: remove its entry from `shaders/looks-field-euphoria.json`. If it must stay: variant 3 on night only.

### longing_far: keep
- **[D3]** Variants 2 (veils) and 3 (arches) say longing without a title: a warm point, very far. Variant 0 is near the dawn look.
- Tested: add `(shape > 2.5 ? 0.45 * Kick : 0.0)` to the crest strength. Variant 3 then reacts to the kick.

### longing_still: fix
- **[D3]** Variant 1 (silk swells) is very good calm. Variant 3 looks like a loading screen.
- **[2]** Variants 0 and 2 get dimmed on night. The snare causes it.
- Tested: `0.25 * Snare` to `0.04 * Snare`, `0.004 * Snare` to `0.0012 * Snare`, `0.35 * Snare` to `0.12 * Snare`. Held frames: variant 0 goes to 0, variant 2 to 5 (small).
- Not tested: map variant 3 to variant 1.

### longing_sink: fix
- **[D3]** Rain reads as melancholy. The paint drips of variant 3 look like clip art.
- **[2]** Variant 2 shows a regular dot grid on the glass at full size. **[3]** Variants 0 and 1 have no kick, against the description.
- Tested: random bead positions remove the grid. A wide kick line on the water of variant 0 (11 % of pixels, no held frames). Variant 1 is at the flash limit: leave it without a kick.

### longing_gone: fix
- **[D3]** Variants 0 (disc that blows away) and 1 (torn sheet) are strong. Variant 2 is an even petal wallpaper. Variant 3 reads as a planet, not as loss.
- Tested: in variant 2, `0.42 + 0.30 * Energy` to `0.18 + 0.15 * Energy`. The bare centre now reads.
- Not tested: for variant 3, show the empty disc in the ground colour with a thinner rim.

## Would an audience read it without a title? [D3]

| Emotion | Read? | Where not, and remedy |
|---|---|---|
| love | **no** | Only the pink says it. Flower reads as tenderness, satin as luxury, spheres as cells. No look shows two beings who choose each other. |
| betrayal | **no** | It reads as split, danger or broken ground. Betrayal is a change from whole to broken, and each look is broken from the start. Show it as an event: whole during the build, break at the drop. Build both forms and compare. |
| longing | yes | `longing_far` 2 and 3. Variants 0 and 1 read as sunrise. |
| joy | yes | `love_joy` with the joy palette only. |
| euphoria | partly | Only in motion and at a drop. A still picture reads as "colourful". |
| melancholy | yes | Rain. |
| anger | yes | `betrayal_press` on night. |
| hope | yes | `euphoria_dawn`. |
| calm | yes | `longing_still` 0 and 1. |
| awe | **no** | No look has one huge form against tiny detail, which the emotion language asks for. |

## Across the files

- **[2]** Paper ground: 12 of 16 looks have a contrast below 2 to 1 (brightest 5 % against darkest 5 %). The snake, cleave and rupture looks keep 2.5 to 3.1. **[D3]** Use paper with those three only.
- **[3]** The `looks-field-*.json` files name `jealousy`, `tension`, `rupture` and `loss`. `emotions.json` does not have them.
- **[2]** Stress test (all hits on and off 3.75 times a second): the flash limit dims every look, but in 43 of 112 runs 4 rises in 1.05 s stay after it. This is in `S_Safety`, not in these files. Examine it with `verify.py`.

## Limits of this review

- Judged from frames. Not watched in motion, not run in Magic, no music.
- The sound inputs come from the fixed test song of `render.py`.
- Sheets and scripts: `.work/emotion/field/` (`sheet_*.png`, `motion_*.png`, `review.py`), not in git.
