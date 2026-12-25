# Look review

50 files: 41 keep, 9 dropped. 21 of the kept files had a defect and are now changed.
Contact sheet of all kept looks: `.work/shaders/all.png` (each file, Variants 0 to 3, beat 97.1).

## Open points
- [seen] `looks.json` still uses the 9 dropped files. `test_build.py` reports 3 failures until these entries go: `grid_blocks`, `fractal_gasket`, `optic_flare`, `optic_moire`, `ribbon_snake`, `signal_ridges`, `tunnel_arcs`, `void_fold_wheel` (uses `F_fold`), `fluid_liquid_c` (uses `F_warp`).
- Not tested in Magic.
- [seen] `F_echo` on a dense field of dots (`G_terrain_scan`) makes a solid sheet: up to 99 % lit at a drop. `terrain` is no longer in its `good_with_families`.
- [seen] `F_mirror` Variant 3 on `G_terrain_strata` Variant 3 (two very large discs): 70 % lit at beat 97, 90 % at a drop.

## Method
- [seen] `render.py` with `S_Grade`: 4 variants, beats in intro, build, drop and breakdown. Masks and modifiers on `G_terrain_strata` and `G_ribbon_loom`.
- [seen] `render.py lint`: 41 files, 0 errors, 0 warnings.
- [seen] All 41 files compile and link as GLSL 1.20 in a macOS 2.1 context.
- [seen] Times at 1920x1080 while other programs used the computer. They are upper limits.
- [seen] Each changed generator takes 4.0 ms or less. Each changed mask and modifier on `G_ribbon_loom` takes 4.0 ms or less without `S_Grade`.
- [seen] `G_terrain_scan+F_echo+M_shard` takes 4.7 ms without `S_Grade`.
- "Lit" is the lit share of the picture. The rule is below 40 %, except at a drop.
- [seen] Each kept generator is at 38 % lit or less at beat 97.
- Verdicts are a judgement of the pictures.

## Generators

| File | Verdict | State |
|---|---|---|
| `G_void_horizon` | keep | Reference quality. CREDIT and family added to the header. Hat glints and Bass ripple are almost invisible. |
| `G_void_orrery` | keep | Clear object, real depth, much black. |
| `G_void_beacons` | keep | Sparse rows of light with one walking beam. Good for Arrival. |
| `G_void_pendulum` | keep | Physical and calm. Hat is almost invisible in Variant 1. |
| `G_grid_colonnade` | keep | Strong perspective with a still anchor. |
| `G_grid_cube` | keep, changed | The point grid stays visible at a drop. |
| `G_grid_lattice` | keep, changed | Thin beams and little haze after the first 8 beats of a drop. Lit 40 % or less at beat 97. |
| `G_tunnel_portals` | keep | Clean travel into depth. |
| `G_tunnel_towers` | keep | Deep and architectural. Check the fine window dots of Variant 1 for shimmer on the screen. |
| `G_tunnel_cells` | keep | Real tube depth. |
| `G_fluid_corona` | keep | Large scale plus fine detail. |
| `G_fluid_ink` | keep | Organic form with a clear launch rhythm. |
| `G_fluid_iris` | keep | Rich texture and a still anchor. |
| `G_fractal_blocks` | keep, changed | Blocks have depth and side faces, and fewer faces are filled. |
| `G_fractal_veins` | keep, changed | Each branch has its own angle and length. Variant 1 stays a six-arm crystal. |
| `G_particle_accretion` | keep | Depth, motion and a strong drop. |
| `G_particle_embers` | keep | Fine detail holds at large size. |
| `G_particle_dust` | keep, changed | At a drop only the grains scatter. The haze goes and the thread stays. |
| `G_terrain_ridges` | keep | Fine ridge lines with depth. |
| `G_terrain_scan` | keep | Point land with good depth. |
| `G_terrain_contour` | keep | Readable object with a beat-stepped light. |
| `G_terrain_strata` | keep, changed | Four pictures: central disc, small disc left, forest with no disc, giant disc right. |
| `G_optic_caustic` | keep, changed | Variants 2 and 3 show only bent rays: a leaning comet and a sideways cusp. |
| `G_ribbon_loom` | keep | Best ribbon: a string sculpture in depth. |
| `G_ribbon_silk` | keep | Soft ribbons with depth. |
| `G_ribbon_hose` | keep | Own shape, front loops hide back loops. |
| `G_signal_data` | keep, changed | Fewer rows, whole-row steps, new Variant 2 (a page of code). Flicker at 30 fps: 0.1 % of pixels. |
| `G_signal_dial` | keep, changed | Variants 0 and 1 are tilted in depth. |
| `G_signal_matrix` | keep, changed | Variants 1 and 2 are very large arcs that the screen cuts. Outline only at a drop. |

## Masks

| File | Verdict | State |
|---|---|---|
| `M_iris` | keep | Four clear openings that add a frame and keep the subject. |
| `M_aperture` | keep, changed | At a drop, Variant 1 shows the one whole picture. |
| `M_matte` | keep, changed | A crowd of unlike figures that jumps on Kick. Large soft smoke. |
| `M_portal` | keep, changed | Solid dim door frames (Variant 1). A tapered cleft replaces the keyhole. |
| `M_shard` | keep, changed | Variants 1 and 2 have few large pieces in true black. |
| `M_slats` | keep, changed | No bar crosses the middle in Variant 0. |

## Modifiers

| File | Verdict | State |
|---|---|---|
| `F_Ink` | keep, changed | Bright shapes keep their tones at a drop. CREDIT added. |
| `F_echo` | keep, changed | The wake is visible. Variant 1 throws shells on hits only. |
| `F_mirror` | keep, changed | No Kick seam, narrow gap, at a drop the figure jumps and the axis lights. |
| `F_slice` | keep, changed | Streaks fade. Kick acts in each variant; it is weak in Variant 2. |
| `F_tile` | keep, changed | Cell edges fade to black. Variant 3 is a pyramid of six copies. |
| `F_zoom` | keep, changed | Dim copies, no frames. Kick acts in each variant; it is weak in Variant 3. |

## Dropped

| File | Reason |
|---|---|
| `G_grid_blocks` | Isometric cube clip art. |
| `G_tunnel_arcs` | Flat rings that read as a loading spinner. |
| `G_fractal_gasket` | Textbook Sierpinski triangle. |
| `G_optic_flare` | Stock lens flare. |
| `G_optic_moire` | Flat overlapping discs and tapes. |
| `G_ribbon_snake` | DNA helix cliche. |
| `G_signal_ridges` | Copy of a well-known album cover. |
| `F_fold` | Stock kaleidoscope. |
| `F_warp` | Cheap wobble and a picture that looks like a decode error. |
