# References

Ten videos of respected live shows: measured, then viewed as contact sheets. The rules and ideas below come from them.

## Method and limits

- Each video: one section of up to 5 minutes, 480 pixels high or lower, in `.work/refs/` (not in git).
- Command: `.venv/bin/python -I vj-show/tools/measure_video.py --sheet <dir> <video>...`
- Sheets: one tile for each 5 s. Some moments also at 0.5 to 24 frames for each second.
- A number describes the **video**, not the screen. A camera adds exposure, the room, the crowd and camera cuts.
- Use the "screen" videos for targets. Their camera shows mostly the picture itself.
- A hard change is a large step between two frames: a camera cut, a flash, or a part of the picture that goes on or off.
- "Black": the brightest channel of the pixel is below 8 %. "Lit": it is above 20 %.
- Tempo was not measured.

## Videos

| Short name | Show (section) | View | URL |
|---|---|---|---|
| Ikeda | Ryoji Ikeda, supercodex live set, Tokyo 2013 (0:00 to 3:20) | screen, fixed camera | https://www.youtube.com/watch?v=QZMdymqChj4 |
| Nonotak | Nonotak, Parallels, STRP (0:00 to 5:00) | screen, edited | https://www.youtube.com/watch?v=HXZiTC3JrEk |
| Cooper | Max Cooper, live at the Barbican (20:00 to 25:00) | screen and room | https://www.youtube.com/watch?v=owdva7V2M0o |
| Tobin | Amon Tobin, ISAM live, official (15:00 to 20:00) | screen, frontal | https://www.youtube.com/watch?v=XqyEZ0GwS3E |
| Noto | Alva Noto, Copenhagen 2016 (10:00 to 15:00) | room, hand camera | https://www.youtube.com/watch?v=Y_-hKHbO-GE |
| Sphere | Anyma at the Sphere (15:00 to 20:00) | room, audience camera | https://www.youtube.com/watch?v=JkKOsHX5_mQ |
| Prydz | Eric Prydz HOLO, Creamfields 2022 (30:00 to 35:00) | room, audience camera | https://www.youtube.com/watch?v=-eRZRFX7Cqs |
| Noisia | Noisia, Outer Edges, Rampage 2017 (10:00 to 15:00) | multi camera | https://www.youtube.com/watch?v=vyNHTL5jbJQ |
| Bicep | Bicep, Glastonbury 2022, BBC (1:00 to 6:00) | multi camera | https://www.youtube.com/watch?v=w2oGFEsaG5c |
| Aphex | Aphex Twin, Warehouse Project 2019, official (30:00 to 35:00) | screen feed mix | https://www.youtube.com/watch?v=961uG4Ixg_Y |

## Numbers

### Light and change

| Video | Cuts /min | Hard changes /min | Black share | Mean brightness | Lit area median / 90 % / 99 % | Peak gap s | Peaks /min |
|---|---|---|---|---|---|---|---|
| Tobin | 1.0 | 0.4 | 0.80 | 0.05 | 0.03 / 0.29 / 0.39 | 6.8 | 4 |
| Cooper | 6.4 | 5.2 | 0.83 | 0.04 | 0.03 / 0.24 / 0.77 | 1.8 | 10 |
| Nonotak | 39 | 38 | 0.47 | 0.16 | 0.25 / 0.81 / 1.00 | 1.0 | 48 |
| Ikeda | 50 | 167 | 0.71 | 0.19 | 0.23 / 0.51 / 0.52 | 0.33 | 144 |
| Sphere | 0 | 0 | 0.56 | 0.18 | 0.09 / 0.74 / 0.75 | 1.5 | 1 |
| Noto | 50 | 182 | 0.58 | 0.16 | 0.24 / 0.72 / 0.85 | 0.32 | 166 |
| Prydz | 40 | 47 | 0.75 | 0.04 | 0.03 / 0.56 / 1.00 | 0.43 | 62 |
| Bicep | 19 | 18 | 0.40 | 0.15 | 0.27 / 1.00 / 1.00 | 0.82 | 30 |
| Aphex | 13 | 119 | 0.43 | 0.15 | 0.31 / 0.72 / 0.90 | 0.44 | 95 |
| Noisia | 35 | 85 | 0.33 | 0.20 | 0.46 / 1.00 / 1.00 | 0.40 | 83 |

### Colour and sound

| Video | Saturation | Hue families (median) | Frames with 2 hue families or less | Loudness link, slow / beat | Main, accent (measured RGB) |
|---|---|---|---|---|---|
| Tobin | 0.31 | 1 | 100 % | 0.12 / 0.06 | (255,196,141) |
| Cooper | 0.42 | 0 | 100 % | 0.16 / 0.02 | (81,218,255) (255,198,75) |
| Nonotak | 0.43 | 1 | 100 % | 0.13 / 0.07 | (146,192,255) |
| Ikeda | 0.22 | 1 | 100 % | -0.02 / 0.27 | (171,225,255) |
| Sphere | 0.58 | 1 | 100 % | -0.19 / 0.02 | (255,224,83) |
| Noto | 0.41 | 1 | 98 % | 0.63 / 0.12 | (139,161,255) |
| Prydz | 0.82 | 1 | 100 % | -0.23 / 0.03 | (255,45,20) |
| Bicep | 0.60 | 1 | 95 % | -0.01 / 0.15 | (53,182,255) (255,17,37) |
| Aphex | 0.52 | 1 | 95 % | 0.27 / 0.03 | (255,99,64) (92,99,255) |
| Noisia | 0.71 | 1 | 100 % | -0.02 / 0.05 | (71,137,255) (255,87,37) |

- A hue family is a group of adjacent hues that covers 8 % or more of the coloured pixels. "0" means that most frames have almost no colour.
- Loudness link is a correlation from -1 to 1. "Slow" compares 4 s means. "Beat" compares fast changes.

## What we saw

| Video | Composition | Palette | Motion | Changes |
|---|---|---|---|---|
| Ikeda | two equal vertical columns or two halves, much black | white, ice blue, black | data rows scroll fast, thin lines bend | instant flips on events: full white field, then one hairline |
| Nonotak | one row of point sources, mirror symmetry, beams in haze | one cold white | beam fans open and close along the row | activation runs along the row, collapses to the points, then grows from one side |
| Cooper | one object in the centre, or a full field of fine lines | teal, blue, amber, white | slow camera flight, growth, mirrored branches | fade through black, the new idea starts sparse |
| Tobin | one sculpture, the picture follows its blocks | warm white, amber, one red part | mesh breathes, stars drift, smoke rolls, lines rise | layers leave one at a time, black, new idea grows. Mesh dissolves into stars |
| Noto | full-width thin scan lines with one large wave on colour bands | 2 to 3 flat bands, or pure white | slow wave, band positions step | white and black states swap on hits |
| Sphere | one small tree in huge black, then a full forest | yellow green, gold | almost still, then particles | 90 s of one object, then one large reveal |
| Prydz | one bright object in a dark hall, one sun on a flat field | one red, orange core | slow sunset, slow bar rotation | full blackouts between phrases |
| Bicep | two fans of light from two points, silhouettes in front | cyan, or red, or a spectrum in haze | fans turn slowly | one colour for a whole phrase |
| Aphex | collage of rectangular blocks, smear stripes, split screen | dirty green, violet, coral on black | blocks jump, pixels stretch | grid splits, tiles drop to black |
| Noisia | two lit masks on stage as fixed icons, beam lines, dot matrix | one colour per section: blue, red, amber | beams sweep | the whole room changes colour at a section |

## Why it does not look cheap

1. One hue family at a time. All ten videos hold 2 families or less in 95 % of frames or more. The second colour is small. (The laser spectrum in Bicep is the one exception. It comes from real light in haze. Do not copy it.)
2. Black is a material. The black share of the videos is 33 % to 83 %.
3. One thing stays still: the row of dots (Nonotak), the sculpture (Tobin), the tree (Sphere), the masks (Noisia).
4. One composition has a clear order: centre, mirror, row or two halves. A viewer can draw it from memory.
5. There are two scales: a large slow form and fine sharp detail.
6. There is depth: haze, soft glow around hard lines, parallax, silhouettes.
7. Continuous motion is slow. The hits change a state: on, off, flip, open. They do not shake the whole picture.
8. A change removes or adds one layer at a time. It does not mix two busy pictures.
9. Silence is allowed: a dot field, one hairline, or nothing.
10. Brightness does not follow the sound level. The median slow link is near 0.05. Cameras that correct exposure can hide part of a real link.

## Design rules for the show

### Rules

- Grade each frame to one main colour and one accent. Accent area: less than a third of the lit area.
- Never map `Energy` or the level to total brightness. Map `Kick`, `Snare` and `Hat` to one property each.
- Keep one motif family for 64 to 128 beats. Inside that time, change `Variant`, a knob, the mask or the modifier. Tobin and Cooper hold an idea for about 30 to 90 s (seen on sheets, not measured).
- A new look starts with few elements and fills in over 8 to 16 beats.
- Cut only at a drop. Our cut rate is near the Tobin and Sphere rate, not the camera-video rate.
- Before a drop: take light away. The last 4 beats before a drop go near black (black share above 0.90).
- At a drop: the lit area can reach 0.80 for 8 beats at most. Then go back to the chapter value.
- Keep one still anchor in each look: horizon, frame, dot row or centre.
- The busy references have 0.32 to 0.44 s between brightness peaks. At 125 BPM one beat is 0.48 s.

### Energy budget per chapter

The 32 beat dissolve in `DESIGN.md` stays: use it for a change inside one motif family.

Targets for the finished render (after `S_Grade`), measured with the same tool. These are design decisions, set from the screen videos. Chapter names follow `director.py`.

| Chapter | Black share, at least | Lit area, median | Lit area, 90 % | Mean brightness | Brightness peaks /min | Beats per motif family |
|---|---|---|---|---|---|---|
| Arrival | 0.80 | 0.05 | 0.20 | 0.05 | 30 or less (one per bar) | 128 |
| Blueprint | 0.70 | 0.10 | 0.30 | 0.09 | about 60 | 64 |
| Descent | 0.65 | 0.12 | 0.35 | 0.10 | 60 to 125 | 64 |
| Organism | 0.70 | 0.12 | 0.30 | 0.08 | 30 to 60 | 64 to 128 |
| Horizon | 0.60 | 0.18 | 0.40 | 0.12 | about 60 | 64 |
| Overload | 0.45 | 0.28 | 0.40 (0.80 just after a drop) | 0.18 | about 125 (one per beat) | 32 |
| Afterglow | 0.80 | 0.05 | 0.20 | 0.05 | 30 or less | 128 |

### Palettes (main + accent, RGB)

Each pair uses colours measured above, plus white. The pairing for a chapter is our choice.

| Chapter | Pair 1 | Pair 2 |
|---|---|---|
| Arrival | (146,192,255) + (255,255,255) | (81,218,255) + (171,225,255) |
| Blueprint | (53,182,255) + (255,198,75) | (171,225,255) + (255,99,64) |
| Descent | (92,99,255) + (81,218,255) | (71,137,255) + (255,87,37) |
| Organism | (81,218,255) + (255,198,75) | (255,224,83) + (81,218,255) |
| Horizon | (255,45,20) + (255,224,83) | (255,196,141) + (255,99,64) |
| Overload | (255,17,37) + (255,255,255) | (53,182,255) + (255,17,37) |
| Afterglow | (255,196,141) + (92,99,255) | (139,161,255) + (255,196,141) |

### Change rate

| Event | What the references do | Our rule |
|---|---|---|
| Hit | one part goes on, off or flips | inside the look, no look change |
| 16 beats | a layer joins or leaves | move one knob or `Variant` |
| Phrase | fade one layer, keep the anchor | dissolve 4 to 8 beats |
| Breakdown | remove layers, one object remains | 16 beat dissolve to a sparse look |
| Drop | blackout, then everything | cut on the downbeat |

## Shader ideas

The name in brackets is the source of the idea. These are ideas, not copies. Sound names are the shader inputs in `DESIGN.md`.

### void

1. Two hairlines that hang like loose strings. `Bass` bends them. `Kick` moves a bright node down one line. [Ikeda]
2. One row of 7 points. `Beat` moves which point is on. `Snare` opens a short wedge of light at that point. [Nonotak]
3. One small sun low in black. It sinks over 64 beats. `Kick` widens the halo. [Prydz]
4. One square outline, slightly off axis. `Snare` fills it for one hit, then it empties. [Cooper]
5. A dim dot field with one large slow dot that crosses it. `Hat` lights three small dots. [Tobin]
6. One horizontal line with a short gap that travels. `Kick` changes the gap width. [Ikeda]
7. Thin frame corners only, at the screen edges. `Snare` pulls them 2 % inward. [Sphere]
8. One lit disc with a second black disc that eclipses it over 32 beats. `Drop` shows the full ring. [Prydz]
9. Two points that fire one thin beam to each other. `Kick` sends a pulse along it. [Bicep]
10. One vertical column of fine ticks in huge black. `Hat` adds ticks, `Bass` sets the width. [Ikeda]
11. A single glyph of 5 line segments that redraws one segment per bar. [Cooper]

### grid

1. A row of beam pairs that cross into a lattice. `Beat` advances the active beam. `Tension` adds beams. [Nonotak]
2. A wall of unequal blocks in perspective. `Kick` lights one block face, `Snare` lights its edges. [Tobin]
3. A city plan of thin streets, seen from above, slow flight. `Hat` sends dots along streets. [Cooper]
4. Stacked house boxes as outlines that build floor by floor with `Tension`. [Cooper]
5. A dot matrix wall that shows one large soft shape. `Bass` moves the shape, dots stay fixed. [Noisia]
6. Two scan planes, one vertical and one horizontal. Each `Snare` swaps which one runs. [Ikeda]
7. A cross made of small squares that opens into a larger plan on each 8th beat. [Cooper]
8. Slanted rails that hang from the top, a light runs down one rail per `Kick`. [Noisia]
9. A lattice of fine lines that warps like cloth over a still dot column at each side. [Tobin]
10. A frontal truss of thin edges with one lit triangle that walks with `Beat`. [Tobin]
11. Long thin floor bars in one-point perspective. `Drop` lights all, then they drop out one per beat. [Prydz]

### tunnel

1. Door frames in line that pass the camera, one frame each beat. `Kick` lights the nearest frame. [Cooper]
2. Concentric rings of short radial teeth. Teeth length follows `Bass`. [Cooper]
3. Rising thin strips that converge to a point above, like a climb past towers. `Tension` speeds them. [Tobin]
4. A corridor of chevrons that all point to the centre. `Snare` flips their direction once. [Nonotak]
5. A tube drawn with data rows only. Rows scroll toward the viewer on `Beat`. [Ikeda]
6. A tube of hexagonal cells, most cells dark. `Hat` lights single cells. [Cooper]
7. Curved arc fragments around an empty centre. `Kick` rotates one fragment one step. [Prydz]
8. Volumetric cone of haze with a bright mouth far away. `Energy` moves the mouth closer. [Nonotak]
9. A tunnel of thin contour lines from noise, like a cave scan. `Bass` widens it. [Cooper]
10. Square portals that turn by a few degrees each, so a slow twist appears with `Tension`. [Cooper]
11. Star streaks that stretch only during a build, and become dots at the drop. [Tobin]

### fractal

1. Mirrored branching veins that grow from the centre. `Kick` sends a glow along them. [Cooper]
2. Recursive cell network (Voronoi in Voronoi) with slow zoom. `Snare` lights one cell wall level. [Cooper]
3. Nested rectangles that split like a city block tree. One split per beat. [Aphex]
4. A fern tube: repeated leaf ribs that curl. `Bass` sets the curl. [Cooper]
5. Lightning tree under mirror symmetry. `Hat` adds fine tips only. [Cooper]
6. A block sculpture that subdivides into smaller blocks during a build. [Tobin]
7. Triangle shards that break from a large triangle and drift. `Drop` breaks all. [Cooper]
8. A radial seed head: rings of small discs, each ring a smaller copy. `Kick` pulses ring by ring. [Cooper]
9. Iterated beam crossings: each crossing creates two smaller ones. [Nonotak]
10. A tree silhouette drawn by recursion, leaves as points of light. `Energy` adds leaf depth. [Sphere]
11. Cross and square plan that repeats at 3 scales in thin outline. [Cooper]

### fluid

1. Amber smoke cloud held inside a block mask, very slow. `Bass` adds swirl at its core. [Tobin]
2. Haze lit from two low points, clouds rise in the fans. `Kick` lifts the light. [Bicep]
3. Flat colour bands that melt into each other at their borders only. [Noto]
4. Ink in dark water: one plume per 8 beats, thin bright front. [Tobin]
5. A sun edge that boils: fine convection cells inside one disc. [Prydz]
6. Fire smear: a bright diagonal bar that sheds soft flow. `Snare` turns the bar 90 degrees. [Prydz]
7. Dark green water seen from above with thin crest highlights. `Bass` makes swell. [Cooper]
8. Reaction pattern inside one ring, like a living iris. `Tension` closes it. [Cooper]
9. Low fog layer on a floor with one row of small warm lamps. [Prydz]
10. Frozen smoke that cracks into lines when the drop comes. [Tobin]

### particle

1. Fireflies on a slow outward drift around one still object. `Hat` makes a few flash. [Sphere]
2. A star field that first is the nodes of a network. The edges fade, the nodes stay. [Tobin]
3. A network of near points with thin links. `Kick` adds links, `Snare` removes them. [Tobin]
4. Embers that rise in columns. `Bass` sets their height. [Tobin]
5. Coloured pearls on a loose ring around one disc of small cells. [Cooper]
6. A flock that crosses a large bright disc as black specks. [Prydz]
7. Two fixed dot columns at the sides, with strings that fan out on `Snare`. [Tobin]
8. A dust band along one horizontal line. `Drop` scatters it in all directions, then it returns. [Cooper]
9. Spark wall: vertical chains of red points that fall like a curtain. [Prydz]
10. A constellation that forms one simple shape over 32 beats, then lets go. [Cooper]
11. Sparse ash at near black for the arrival and the end. [Tobin]

### terrain

1. A mountain made only of bright ridge lines on black. `Bass` raises the ridges. [Cooper]
2. A wire sheet that flows like a flag over a dark ground. `Kick` sends a ripple. [Tobin]
3. A sun that sets into a flat horizon, birds as specks. 64 beats from top to bottom. [Prydz]
4. A night city from far above: street lights along rivers. `Hat` twinkles. [Cooper]
5. A lone tree on a small island in black. The island lights up at the drop. [Sphere]
6. Layered forest silhouettes with soft light shafts. `Snare` moves one shaft. [Sphere]
7. A horizon of 20 small lamps with red glow above. `Beat` runs a wave through them. [Prydz]
8. Stacked skyline blocks as warm windows. `Tension` switches windows on row by row. [Tobin]
9. A contour map that redraws one level per beat. [Cooper]
10. A desert of scan lines where one large wave passes. [Noto]

### optic

1. Two sets of crossed thin beams that make a moving diamond lattice. `Beat` slides the sources. [Nonotak]
2. Beam fans from a row of points, soft in haze. `Kick` opens the angle. [Nonotak]
3. One anamorphic flare line across the screen. `Drop` turns it into a star. [Nonotak]
4. Two diffraction fans with narrow colour edges inside one hue range. [Bicep]
5. A large defocused hexagon (lens ghost) that drifts on black. `Snare` changes its size. [Bicep]
6. Fine parallel lines whose small offset draws a hidden wave. Keep line contrast low. [Noto]
7. Curved contour stripes that flow around two silhouettes. [Bicep]
8. A light knife: a hard edge between lit haze and black that sweeps over 16 beats. [Nonotak]
9. A crossing point that travels along a row and bends the light behind it. [Nonotak]
10. Two thin circles in slow precession with interference only where they overlap. [Cooper]

### ribbon

1. Two vertical ribbons of fine horizontal dashes that snake. `Bass` sets the amplitude. [Ikeda]
2. Pixel-step curves, dark on a lit field, only in the Overload chapter. [Ikeda]
3. A dense scan-line band that carries one slow sine form across the screen. [Noto]
4. Triple outline curls, like a looped hose, that turn slowly. [Bicep]
5. Long thin roots that hang and sway. `Hat` lights one root. [Cooper]
6. A single bright river line across a dark map. `Kick` pushes a pulse along it. [Cooper]
7. A silk sheet of parallel lines that twists and shows its accent colour on the back. [Tobin]
8. Stepped circuit paths that draw themselves one segment per beat. [Cooper]
9. Two strings that meet and tie a knot at each phrase end. [Ikeda]
10. A fan of strings from one pin that opens on `Snare` and folds back. [Tobin]

### signal

1. Two data columns: each row is one moment of the sound. Rows scroll with `Beat`. [Ikeda]
2. A hairline waveform that rests flat and breaks only on `Kick`. [Ikeda]
3. A barcode field that is wide at loud hits and narrow at rest. [Ikeda]
4. A waveform drawn as a dot matrix silhouette, very large, cut by the screen edges. [Noisia]
5. A thin waveform strip at one edge as a frame for another look. [Aphex]
6. Split screen: left half data rows, right half flat white. The halves swap on `Snare`. [Ikeda]
7. A ring of short radial samples, slow rotation, `Bass` sets the radius. [Cooper]
8. Time as depth: old waveforms move away and make a landscape. [Noto]
9. Checker data blocks in a column, one column per sound band. [Ikeda]
10. A cursor line with small numbers-like ticks that jumps once per bar. No real text. [Ikeda]

### mask

1. A block sculpture matte: unequal rectangles with holes. The picture lives only inside. [Tobin]
2. A silhouette figure or desk shape that stays black in front of light. [Ikeda]
3. Two portrait-size round windows, side by side. `Kick` opens them. [Noisia]
4. A centred screen panel that shrinks and grows by 8 beat steps. [Prydz]
5. Two vertical columns with black between and outside. [Ikeda]
6. A horizon strip: the picture shows only below a line that rises with `Tension`. [Ikeda]
7. A diagonal bar aperture that rotates 90 degrees on a `Snare`. [Prydz]
8. A half frame: one side open, one side black, swap on the phrase. [Ikeda]
9. A tree or branch matte that lets light through the leaves only. [Sphere]
10. A cone iris from one point, soft edge like a beam in haze. [Nonotak]
11. A disc with a sinking lower edge, to end a phrase. [Prydz]

### modify

1. Vertical mirror at the centre. It turns a free line into a figure. [Cooper]
2. Row repeat: the same element 7 times along the horizon with a time delay per copy. [Nonotak]
3. Block displace: rectangles of the picture jump on `Snare`, then settle. [Aphex]
4. Smear stretch: one row or column of pixels pulls to the edge during a build. [Aphex]
5. Tile split: 1, 4, 16 tiles over the last 8 beats before a drop. [Aphex]
6. Scan shear: thin rows shift sideways by the sound of `Hat`. [Ikeda]
7. Invert inside one half for one beat only. No repeat at flash rate. [Ikeda]
8. Haze bloom: add long soft glow from bright points only. [Nonotak]
9. Edge extract: keep only the outlines of the picture, as thin light. [Cooper]
10. Dot matrix resample with round dots and black gaps. [Noisia]
11. Echo trail that decays in 1 beat, so hits leave a wake. [Tobin]
12. Layer erase: a soft threshold removes the dim parts first as `Tension` rises. [Tobin]
