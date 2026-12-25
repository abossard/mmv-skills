# Show manual

<!-- vj-show/manual.py writes this file. Change manual.py, not this file. -->

**Magic** draws the picture. The **director** listens to the music and decides what Magic shows. The **MIDI Mix** is your controller.

## Start the show in 5 steps

Type each command in a terminal, in the folder of the project.

1. **Install and check.** Run `vj-show/setup.sh install` one time. Then run `vj-show/setup.sh doctor`. Each `FAIL` line tells you the fix.
2. **Connect.** Connect the MIDI Mix with its cable. Play music. The sound of the computer must go to a Multi-Output Device that contains BlackHole 2ch.
3. **Open the show.** Run `.venv/bin/python vj-show/build.py --open`. This builds the show, opens it in Magic and restarts the audio output of Magic. The terminal needs the macOS Accessibility permission.
4. **Read the last line.** `Magic hears level ...` is good. `Magic hears nothing` is bad: see the fix below.
5. **Start the director.** Run `.venv/bin/python vj-show/director.py run`. Stop it with Control+C.

**Magic hears nothing (the picture does not move with the music):**
In Magic, open the menu **Window > Input Sources Window...**. Click the **drop-down button** (top right). Click **Audio Output Device**. Click **Restart Output Device**.

Do this after each time that you open the show by hand.

## The controls (MIDI Mix)

|  | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | Right side |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| MUTE button | **NEXT** | **HOLD** | **BLACK** | **SAFE** | **MANUAL** | **BEAT ONE** | **HALF** | **DOUBLE** | BANK left: **BACK** |
| SOLO button | light: Arrival | light: Blueprint | light: Descent | light: Organism | light: Horizon | light: Overload | light: Afterglow |  | BANK right: **FORWARD** |
| REC ARM button | **ARM CUT** | **MARK DROP** |  |  |  |  |  |  |  |
| Fader | **SETTING A** | **SETTING B** | **WORDS** | **BUILD** |  |  |  |  | Master fader: **BRIGHTNESS** |

### Buttons

| Button | What it does | The light is on when |
| --- | --- | --- |
| NEXT | Changes the look in 4 beats. It also operates in HOLD, not in SAFE. | a change runs |
| HOLD | Keeps the look. No automatic changes. Push again to stop HOLD. | HOLD is on |
| BLACK | Black picture. Push again to get the picture back. | BLACK is on |
| SAFE | Goes to the calm look void_horizon and stays there. Push again to stop SAFE. | SAFE is on |
| MANUAL | No automatic changes. NEXT, BACK, FORWARD and ARM CUT still operate. | MANUAL is on |
| BEAT ONE | Push on the first beat of a bar. A known song keeps this correction. | each first beat |
| HALF | Halves the tempo. |  |
| DOUBLE | Doubles the tempo. |  |
| ARM CUT | The next drop is a hard cut. No other automatic change starts before it. | a cut is armed |
| MARK DROP | Push on a drop. The show keeps this mark for the song. |  |
| BACK | Goes to the chapter before. | this is not the first chapter |
| FORWARD | Goes to the next chapter. | this is not the last chapter |

- The SOLO lights show the chapter.
- You hear a drop before the director does? Push ARM CUT. Then push MARK DROP on the drop.

### Faders

| Fader | What it does | Value before you move it |
| --- | --- | --- |
| SETTING A | Changes one property of the look. Each look uses it differently. | 50 % |
| SETTING B | Changes a second property of the look. | 50 % |
| WORDS | Brightness of the words. | 100 % |
| BUILD | Makes tension by hand, as before a drop. | 0 % |
| BRIGHTNESS | Brightness of the whole picture. | 100 % |

### Wrong button numbers

Run `.venv/bin/python vj-show/director.py learn` and follow the text. To go back to the factory map, delete `vj-show/data/midimix.json`.

## Emergency

| Problem | Do this |
| --- | --- |
| The picture must go away now | Push **BLACK**. Or pull the **master fader** down. |
| The picture is too wild | Push **SAFE**. The show goes to the look void_horizon. |
| This look must stay | Push **HOLD**. |
| The director stopped or does strange things | Stop it (Control+C). The picture holds its look, still moves with the music and never cuts. Then start it again. |

Without the director, the master fader still operates, and BLACK is black only while you hold the button.

## What the show does by itself

### Chapters

The show has 7 chapters in a fixed order. Each chapter has its own colours and looks.

| No. | Chapter | Minutes | Brightness outside drops | Families | Look numbers |
| --- | --- | --- | --- | --- | --- |
| 1 | Arrival | 5 to 10 | 60 % | void, optic, particle | 0, 5, 6, 30, 31, 32, 33, 35, 36, 37, 46, 47, 48, 49, 50 |
| 2 | Blueprint | 6 to 12 | 70 % | grid, signal, void | 0, 7, 9, 10, 19, 20, 21, 22, 30, 31, 32, 36, 37, 38, 51 |
| 3 | Descent | 8 to 15 | 80 % | tunnel, grid, optic | 7, 8, 9, 23, 24, 25, 26, 33, 34, 35, 38, 39, 40, 49, 50 |
| 4 | Organism | 6 to 12 | 65 % | fluid, particle, ribbon | 1, 2, 3, 4, 5, 15, 16, 17, 18, 43, 44, 45, 46, 47, 48 |
| 5 | Horizon | 6 to 12 | 75 % | terrain, ribbon, particle | 4, 6, 11, 12, 13, 14, 15, 16, 17, 46, 47, 48 |
| 6 | Overload | 10 to 20 | 100 % | fractal, tunnel, signal, grid | 7, 8, 19, 20, 22, 23, 24, 25, 27, 28, 29, 39, 40, 41, 42, 51 |
| 7 | Afterglow | 5 to 15 | 50 % | void, ribbon, fluid | 0, 1, 2, 16, 17, 18, 30, 31, 32, 36, 37, 43, 44, 45 |

- A chapter ends after its longest time.
- It can end after its shortest time, when a new song or a breakdown starts.
- Silence does not count. The last chapter stays.
- In a breakdown, the show uses calm looks (void, particle, fluid, ribbon, optic, terrain), if the chapter has them.

### Changes and cuts

| When | How | Length |
| --- | --- | --- |
| A drop in a known song, or a drop after ARM CUT | hard cut | on the first beat of a bar |
| A drop that the director hears live | soft blend | 2 beats |
| A build starts (the sound rises before a drop) | wipe | 8 beats |
| A breakdown starts (the kick drum goes away) | soft blend | 16 beats |
| A new song starts, or the music stops | soft blend | 8 beats |
| The music stays the same for 32 beats | soft blend | 4 beats |
| You push NEXT | soft blend | 4 beats |
| You push SAFE | soft blend | 4 beats |
| A new chapter starts | soft blend | 8 beats |

- Only a drop can be a hard cut.
- A change never starts while a change runs.
- HOLD, SAFE and MANUAL stop the automatic changes.

## Words and song memory

The director knows a song in two ways:

- **You prepare your music folder before the show:** `.venv/bin/python vj-show/director.py index <music folder>`. You can stop it. Run it again to continue. It reads these files: .mp3, .m4a, .aac, .aif, .aiff, .wav, .flac, .ogg, .opus.
- **It remembers what it hears.** After an unknown song ends, the director saves it.

For a known song, the director knows each drop before it comes, and cuts on it.

Words on the screen:

- A prepared song keeps its lyrics, if an online search found them.
- For other songs, the director finds the song name online. Then it gets the lyrics.
- Add `--no-network` to stop all online search.
- No lyrics, no words.

## Before the show

- [ ] `vj-show/setup.sh doctor` shows no `FAIL`.
- [ ] The music folder is prepared (see Words and song memory).
- [ ] No builds and no model jobs run on the computer.
- [ ] The MIDI Mix is connected. The director says `MIDI Mix connected`.
- [ ] The show is open with `build.py --open`. The picture moves with the music.
- [ ] The director runs. Its status line shows no `MAGIC HEARS NOTHING`.
- [ ] The master fader is up. BLACK, HOLD, SAFE and MANUAL are off.
- [ ] For a paid show: you checked the looks with a non-commercial licence in the list below.

## Troubleshooting

| You see | Do this |
| --- | --- |
| The picture does not move with the music, or `MAGIC HEARS NOTHING` | Run `.venv/bin/python vj-show/build.py --open`, or: In Magic, open the menu **Window > Input Sources Window...**. Click the **drop-down button** (top right). Click **Audio Output Device**. Click **Restart Output Device**. |
| `no audio from BlackHole 2ch` | Send the sound of the computer to a device that contains BlackHole 2ch. |
| `MIDI Mix not found` | Connect the MIDI Mix. Start the director again. |
| The screen is black | Look at the BLACK light. Move the master fader up. |
| The look never changes | Look at the HOLD, SAFE and MANUAL lights. Make sure that the director runs. |
| Changes start on the wrong beat | Push **BEAT ONE** on the first beat of a bar. |
| The motion is two times too fast or too slow | Push **HALF** or **DOUBLE**. |
| `no words` when the director starts | Run `vj-show/setup.sh install`. |
| Magic crashed | Run `.venv/bin/python vj-show/build.py --open` again. |
| The picture is slow | Stop builds and model jobs on the computer. |

## The looks

A look is one picture. The number is the number that the director prints.

### Void

| No. | Picture | Name | What you see | Chapters |
| --- | --- | --- | --- | --- |
| 0 | ![void_horizon](docs/thumbs/void_horizon-7b38c569.jpg) | void_horizon | One backlit body on a black horizon over dark water. | Arrival, Blueprint, Afterglow |
| 30 | ![void_pendulum](docs/thumbs/void_pendulum-7959f9e2.jpg) | void_pendulum | Hanging points of light on hairline strings. | Arrival, Blueprint, Afterglow |
| 31 | ![void_orrery](docs/thumbs/void_orrery-090eb66c.jpg) | void_orrery | Thin rings in precession around a small dark body, each with one travelling light. | Arrival, Blueprint, Afterglow |
| 32 | ![void_beacons](docs/thumbs/void_beacons-f3dc6746.jpg) | void_beacons | A few lamps on a dark floor that throw thin shafts into haze; the light walks from lamp to lamp. | Arrival, Blueprint, Afterglow |
| 36 | ![void_fold_wheel](docs/thumbs/void_fold_wheel-16247184.jpg) | void_fold_wheel | A borrowed picture. Radial fold: turns the picture into a ring figure. Non-commercial licence. | Arrival, Blueprint, Afterglow |
| 37 | ![void_solids](docs/thumbs/void_solids-24db0c67.jpg) | void_solids | A borrowed picture. Aperture: the picture lives in screen windows. Non-commercial licence. | Arrival, Blueprint, Afterglow |

### Fluid

| No. | Picture | Name | What you see | Chapters |
| --- | --- | --- | --- | --- |
| 1 | ![fluid_ink](docs/thumbs/fluid_ink-f7bb3293.jpg) | fluid_ink | Ink plumes in dark water, one launch every 8 beats, the one before ages behind it in the accent light. | Organism, Afterglow |
| 2 | ![fluid_corona](docs/thumbs/fluid_corona-d66741cd.jpg) | fluid_corona | The boiling edge of a star in black space. | Organism, Afterglow |
| 3 | ![fluid_iris](docs/thumbs/fluid_iris-36d62398.jpg) | fluid_iris | A living iris, a ring of slow organic matter around a black pupil. | Organism |
| 43 | ![fluid_liquid_burst](docs/thumbs/fluid_liquid_burst-d1ab0f8e.jpg) | fluid_liquid_burst | A borrowed picture. Iris: one opening onto the picture. | Organism, Afterglow |
| 44 | ![fluid_liquid_c](docs/thumbs/fluid_liquid_c-24c80b15.jpg) | fluid_liquid_c | A borrowed picture. Displacement warp: bends the picture without new light. | Organism, Afterglow |
| 45 | ![fluid_liquid_a](docs/thumbs/fluid_liquid_a-a79d61f3.jpg) | fluid_liquid_a | A borrowed picture. Slice: cuts the picture into strips and moves them in time or space. | Organism, Afterglow |

### Particle

| No. | Picture | Name | What you see | Chapters |
| --- | --- | --- | --- | --- |
| 4 | ![particle_accretion](docs/thumbs/particle_accretion-02860fe9.jpg) | particle_accretion | Orbiting dust in perspective around a dark body; inner grains move faster and leave tails. | Organism, Horizon |
| 5 | ![particle_dust](docs/thumbs/particle_dust-e5604205.jpg) | particle_dust | Dust in four depths of field around one hairline thread. | Arrival, Organism |
| 6 | ![particle_embers](docs/thumbs/particle_embers-1068b254.jpg) | particle_embers | Columns of embers in three depths over a dark floor that mirrors them. | Arrival, Horizon |
| 46 | ![particle_interstellar](docs/thumbs/particle_interstellar-6503053e.jpg) | particle_interstellar | A borrowed picture. Portal: the picture is behind a doorway. | Arrival, Organism, Horizon |
| 47 | ![particle_atera](docs/thumbs/particle_atera-7d74df9c.jpg) | particle_atera | A borrowed picture. Soft matte: depth in front of the picture. | Arrival, Organism, Horizon |
| 48 | ![particle_noise_cluster](docs/thumbs/particle_noise_cluster-bcc1aab1.jpg) | particle_noise_cluster | A borrowed picture. Echo: hits leave a wake that fades in about one beat. Non-commercial licence. | Arrival, Organism, Horizon |

### Grid

| No. | Picture | Name | What you see | Chapters |
| --- | --- | --- | --- | --- |
| 7 | ![grid_lattice](docs/thumbs/grid_lattice-aebea62d.jpg) | grid_lattice | Rows of point sources fire thin beams through haze and cross into a lattice, mirror symmetric. | Blueprint, Descent, Overload |
| 8 | ![grid_colonnade](docs/thumbs/grid_colonnade-a78d1089.jpg) | grid_colonnade | A dark hall in one-point perspective, built from light strips over a black mirror floor, with one bright door at the far end. | Descent, Overload |
| 9 | ![grid_cube](docs/thumbs/grid_cube-92b047e4.jpg) | grid_cube | A volume of light points in a thin frame, turning slowly, with a scan plane that runs through it. | Blueprint, Descent |
| 10 | ![grid_blocks](docs/thumbs/grid_blocks-c97a38bd.jpg) | grid_blocks | A sculpture of isometric blocks in black; light maps its faces and edges. | Blueprint |
| 38 | ![grid_fold_blocks](docs/thumbs/grid_fold_blocks-4af48618.jpg) | grid_fold_blocks | A borrowed picture. | Blueprint, Descent |

### Terrain

| No. | Picture | Name | What you see | Chapters |
| --- | --- | --- | --- | --- |
| 11 | ![terrain_ridges](docs/thumbs/terrain_ridges-76a0c554.jpg) | terrain_ridges | A mountain made only of bright ridge lines on black, each ridge hiding the ones behind it, travelling slowly toward the viewer. | Horizon |
| 12 | ![terrain_strata](docs/thumbs/terrain_strata-3ded6154.jpg) | terrain_strata | Layers of black land with a thin backlit crest each, deep into haze, under one low disc. | Horizon |
| 13 | ![terrain_contour](docs/thumbs/terrain_contour-bcd89aa0.jpg) | terrain_contour | A mountain cut into stacked contour layers, seen from above at a slant, turning very slowly. | Horizon |
| 14 | ![terrain_scan](docs/thumbs/terrain_scan-859465af.jpg) | terrain_scan | A land of survey points flying slowly toward the viewer, read by a scan front. | Horizon |

### Ribbon

| No. | Picture | Name | What you see | Chapters |
| --- | --- | --- | --- | --- |
| 15 | ![ribbon_silk](docs/thumbs/ribbon_silk-a80e94f5.jpg) | ribbon_silk | Silk of fine threads that twists in depth; front face main light, back face accent. | Organism, Horizon |
| 16 | ![ribbon_loom](docs/thumbs/ribbon_loom-24456e2b.jpg) | ribbon_loom | A sculpture of taut strings between two frames, turning in depth. | Organism, Horizon, Afterglow |
| 17 | ![ribbon_snake](docs/thumbs/ribbon_snake-74203fbb.jpg) | ribbon_snake | Twisting ribbons made of fine horizontal dashes that snake upward. | Organism, Horizon, Afterglow |
| 18 | ![ribbon_hose](docs/thumbs/ribbon_hose-eea628e5.jpg) | ribbon_hose | One endless hose drawn only by its contour lines, knotted and turning in depth, front loops hide back loops. | Organism, Afterglow |

### Signal

| No. | Picture | Name | What you see | Chapters |
| --- | --- | --- | --- | --- |
| 19 | ![signal_ridges](docs/thumbs/signal_ridges-1168be77.jpg) | signal_ridges | The last ten beats of sound as a stack of hairline ridges that hide each other. | Blueprint, Overload |
| 20 | ![signal_data](docs/thumbs/signal_data-62af3eaf.jpg) | signal_data | Every quarter beat of sound becomes one row of code; rows move away from a still reading line. | Blueprint, Overload |
| 21 | ![signal_dial](docs/thumbs/signal_dial-6f8612e4.jpg) | signal_dial | Sound written around a dial by a turning read head, old samples fade behind it. | Blueprint |
| 22 | ![signal_matrix](docs/thumbs/signal_matrix-2faa527c.jpg) | signal_matrix | The waveform as a huge silhouette of fixed dots that the screen edges cut off; the sound moves through the dots, the dots never move. | Blueprint, Overload |
| 51 | ![signal_inner_matrix](docs/thumbs/signal_inner_matrix-e8a09da3.jpg) | signal_inner_matrix | A borrowed picture. Non-commercial licence. | Blueprint, Overload |

### Tunnel

| No. | Picture | Name | What you see | Chapters |
| --- | --- | --- | --- | --- |
| 23 | ![tunnel_portals](docs/thumbs/tunnel_portals-459f4e9f.jpg) | tunnel_portals | A flight through lit portals, one portal passes each beat, into a small far mouth. | Descent, Overload |
| 24 | ![tunnel_cells](docs/thumbs/tunnel_cells-a1b53728.jpg) | tunnel_cells | The inside of a round tube of dark cells, flying toward a far mouth. | Descent, Overload |
| 25 | ![tunnel_towers](docs/thumbs/tunnel_towers-793848f0.jpg) | tunnel_towers | A climb up a shaft between dark towers toward an opening of sky. | Descent, Overload |
| 26 | ![tunnel_arcs](docs/thumbs/tunnel_arcs-52f8cd0e.jpg) | tunnel_arcs | Broken rings of light fly past around an empty dark eye, one ring every beat. | Descent |
| 39 | ![tunnel_xor_rings](docs/thumbs/tunnel_xor_rings-3234c83d.jpg) | tunnel_xor_rings | A borrowed picture. Depth zoom: copies of the picture at several distances. Non-commercial licence. | Descent, Overload |
| 40 | ![tunnel_raylab](docs/thumbs/tunnel_raylab-cab6c267.jpg) | tunnel_raylab | A borrowed picture. Non-commercial licence. | Descent, Overload |

### Fractal

| No. | Picture | Name | What you see | Chapters |
| --- | --- | --- | --- | --- |
| 27 | ![fractal_veins](docs/thumbs/fractal_veins-4c4be94e.jpg) | fractal_veins | A branching tree of light, each limb splitting in two, that sways and pulses like a living vein system. | Overload |
| 28 | ![fractal_blocks](docs/thumbs/fractal_blocks-fe376f3f.jpg) | fractal_blocks | A standing block sculpture that splits into ever smaller blocks, lit like projection mapping over its own dim reflection. | Overload |
| 29 | ![fractal_gasket](docs/thumbs/fractal_gasket-d7b35284.jpg) | fractal_gasket | An endless dive into a self-similar figure that keeps one still outline. | Overload |
| 41 | ![fractal_voronoi](docs/thumbs/fractal_voronoi-7068ec3d.jpg) | fractal_voronoi | A borrowed picture. Shard: the picture is carried by solid pieces. Non-commercial licence. | Overload |
| 42 | ![fractal_lopy](docs/thumbs/fractal_lopy-832da243.jpg) | fractal_lopy | A borrowed picture. Mirror: makes a figure from a free picture. | Overload |

### Optic

| No. | Picture | Name | What you see | Chapters |
| --- | --- | --- | --- | --- |
| 33 | ![optic_caustic](docs/thumbs/optic_caustic-6885c286.jpg) | optic_caustic | Straight rays whose crossings draw a curve of light. | Arrival, Descent |
| 34 | ![optic_moire](docs/thumbs/optic_moire-12132bdf.jpg) | optic_moire | Two sets of fine lines in slow precession; a third, much larger figure appears only where they overlap. | Descent |
| 35 | ![optic_flare](docs/thumbs/optic_flare-daa1983a.jpg) | optic_flare | One bright source seen through a cinema lens, with its streak, iris ghosts and star. | Arrival, Descent |
| 49 | ![optic_metaballs](docs/thumbs/optic_metaballs-67ac00e4.jpg) | optic_metaballs | A borrowed picture. Tile wall: many copies in one order. | Arrival, Descent |
| 50 | ![optic_hypnoworm](docs/thumbs/optic_hypnoworm-e3fef393.jpg) | optic_hypnoworm | A borrowed picture. Slats: a few wide blinds in front of the picture. Non-commercial licence. | Arrival, Descent |
