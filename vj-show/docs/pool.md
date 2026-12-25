# Material pool

Borrowed material that passed a look test through the show chain. Data for tools: `vj-show/pool.json`.

- Generators: 25 (18 keep, 7 reserve). Modifiers: 23. Masks and matte sources: 8.
- Path prefixes: `magic:` = `/Applications/Magic.app/Contents/MacOS/`, `lib:` = `/Library/Graphics/ISF/`, `syn:` = the borrowed shader folder: `VJ_SHADER_ROOT`, or else `synesthesia-visuals/magic` next to the repository. Other paths start at the repo root.
- Keep: fits a normal look. Reserve: heavy or with a visible weakness.
- GPU ms: that shader alone at 1920x1080, M1 Max, headless, while Magic ran. A generator also needs `F_Ink` (0.34 ms) and `S_Grade`.
- Looks were judged from stills on a fixed fake song, not in Magic and not on live sound.
- Each mapped input was rendered at a low and a high value and changes the picture. The ranges are a start point, not tuned by eye.

## Licence
- **CC BY-NC-SA items are for non-commercial shows only**, with credit, and changes keep the same licence.
- Commercial-safe generators (keep): IM-Fold-V3-Final, IM-LOPYFrac3D-Ortho, LiquidE, LiquidC, LiquidA, Interstellar, IM-AteraField-Candid1, IM-3MetaBallProblem.
- "ships with Magic": the file has a credit and no licence text. It comes with the Magic app.

## Integrator rules
1. Generator: `shader > F_Ink > S_Grade`. `F_Ink` gives every borrowed look Kick, Hat, Energy, Tension and Drop.
2. Modifiers and masks go after `F_Ink`.
3. Sound inputs of a borrowed shader are listed below. Drive them from Magic.
4. `IM-` and Liquid shaders integrate time in a buffer, so their speed input is safe to move. `BetterBitWheel`, `SimplyNebulous`, `HypnoWorm`, `PolarGradient` and `MetaSevenVortex` use `TIME x rate`: a change of rate jumps.
5. Shape Mask and Crop and Feather change alpha only. `S_Grade` reads only red, green and blue, so the mask has no effect until something multiplies colour by alpha.
6. Point inputs (`center`) are pixels in the shader code. The default `0.5,0.5` is the bottom-left corner in the headless render. Check in Magic what value it sends.

## Gaps
- Terrain: no borrowed shader under 10 ms.
- Grid and architecture: one generator only.
- Signal: one data-style generator. Magic's native Waveform and Lissajous modules are not tested (no headless render).

## Generators
| Name | Family | Tier | GPU ms | Licence | Author | Path | Sound and knob mapping | Note |
|---|---|---|---|---|---|---|---|---|
| BetterBitWheel | void | keep | 0.24 | CC BY-NC-SA (non-commercial) | by mojovideotech | `syn:Layers/BetterBitWheel.fs` | density: Energy: 0.3 to 0.7; thickness: Bass: 0.5 to 0.8; scale: ParamA: 1.0 to 2.5; fade: ParamB | Thin dim arcs. Do not move rate (phase jumps). |
| IM-PlatonicSolidsFinal | void | keep | 3.05 | CC BY-NC-SA (non-commercial) | Converted to ISF 2.0 by dot2dot, adapted for persistent buffer usage by dot2dot, original code by @mrange | `syn:ISF-bareimage/Release.1/IM-PlatonicSolidsFinal.fs` | rotationY: Energy: 0 to 0.4; innerSphere: Bass: 0.8 to 1.3; polyZoom: ParamA: 1.5 to 3 |  |
| IM-Fold-V3-Final | grid | keep | 4.23 | MIT | ShaderToy Version by @dot2dot(bareimage). ISF 2.0 conversion with parameter smoothing by @dot2dot. | `syn:ISF-bareimage/Release.5/IM-Fold-V3-Final.fs` | speed: Energy: 0.4 to 2; fractalScale: ParamA: 2.2 to 2.8; fractalOffset: Tension: 1.0 to 1.2; rotSpeedY: Energy: 0.2 to 1 | Block architecture in black. |
| IM-XOR-Circle-Advance | tunnel | keep | 1.52 | CC BY-NC-SA (non-commercial) | Original by @XorDev, converted to ISF 2.0 with enhancements by dot2dot | `syn:ISF-bareimage/Release.1/IM-XOR-Circle-Advance.fs` | speed: Energy: 0.5 to 2; intensity: Bass: 0.15 to 0.35; discSize: ParamA: 1 to 4; rotationX: ParamB: -0.6 to 0.6 |  |
| IM-RayLab | tunnel | keep | 4.49 | CC BY-NC-SA (non-commercial) | ISF 2.0 version by @dot2dot (bareimage), Original code by @zguerrero | `syn:ISF-bareimage/Release.2/IM-RayLab.fs` | speed: Energy: 1 to 6; pistonSpeed: Bass: 0 to 3; radialBlurIntensity: Drop: 0.01 to 0.05; lightIntensity: Kick: 1 to 1.8 |  |
| IM-RayTunnel-Metal | tunnel | keep | 5.3 | CC BY-NC-SA (non-commercial) | Original by @zguerrero, ISF 2.0 adaptation, Metal Conversion, Buffer Implementation by @dot2dot (@bareimage) | `syn:ISF-bareimage/Release.2/IM-RayTunnel-Metal.fs` | speed: Energy: 1 to 6; pistonSpeed: Bass: 2 to 15; curvAmount: ParamA: 0.03 to 0.15; lightIntensity: Kick: 1 to 1.8 | Same scene as IM-RayLab with more detail. Do not put both in one set. |
| IM-TRUNCHAN-tran-Voroni-FINAL-RELEASE | fractal | keep | 1.97 | CC BY-NC-SA (non-commercial) | Original by Concept by @Mrange, Patern Generation Modifications and ISF 2.0 conversion by @dot2dot, Materials are based on @mAlk | `syn:ISF-bareimage/Release.2/IM-TRUNCHAN-tran-Voroni-FINAL-RELEASE.fs` | speed: Energy: 0.5 to 2; kaleidoscopeAmount: Variant: 6, 8, 10, 12; patternDelta: ParamA: 0.2 to 0.6; rotationSpeed: ParamB: 0 to 1 | Fills the frame (lit up to 90%). Use at peak and drop only. |
| IM-LOPYFrac3D-Ortho | fractal | keep | 3.14 | MIT | @YoheiNishitsuji from twigl.app shader, ISF 2.0 by dot2dot | `syn:ISF-bareimage/Release.4/IM-LOPYFrac3D-Ortho.fs` | speed: Energy: 0.2 to 1; scale: ParamA: 3 to 7; rotationSpeedY: Energy: 0 to 0.4. Fixed: raymarchSteps=18, fractalIterations=15 | Lit up to 70% at the drop. |
| IM-FractalDemon2 | fractal | reserve | 5.11 | MIT | Original by @YoheiNishitsuji twigl.app s. ISF 2.0 with parameter smoothing by dot2dot. | `syn:ISF-bareimage/Release.4/IM-FractalDemon2.fs` | speed: Energy: 0.2 to 1; zoom: ParamA: 3 to 7; intensity: Kick: 1 to 1.6 | Edges are ragged at 1920x1080. |
| LiquidE | fluid | keep | 2.27 | MIT (mmv-skills) | music-xray liquid | `mmv-scene-recipes/assets/isf/LiquidE.fs` | kick: Kick; snare: Snare; bass: Bass; energy: Energy x 0.6; drop: Drop x 0.4; tension: Tension; curlAmt: ParamA: 0 to 12; viscosity: ParamB | With all sound inputs at full it fills 90% of the frame. Keep energy and drop low. Fine hatching in thin parts. |
| LiquidC | fluid | keep | 2.94 | MIT (mmv-skills) | music-xray liquid | `mmv-scene-recipes/assets/isf/LiquidC.fs` | kick: Kick; snare: Snare; bass: Bass; energy: Energy; drop: Drop x 0.6; tension: Tension; curlAmt: ParamA: 8 to 30 |  |
| LiquidA | fluid | keep | 2.72 | MIT (mmv-skills) | music-xray liquid | `mmv-scene-recipes/assets/isf/LiquidA.fs` | kick: Kick; bass: Bass; energy: Energy; drop: Drop; tension: Tension; curlAmt: ParamA: 8 to 30 | Sparse. Good for cooldown. |
| SimplyNebulous | fluid | reserve | 0.69 | CC BY-NC-SA (non-commercial) | by mojovideotech | `syn:IDFGEN/SimplyNebulous.fs` | zoom: ParamA: 3 to 8; rot: ParamB: 0 to 6.28; morph: Tension: 0.6 to 2 | Grainy edges. Do not move rate (phase jumps). |
| Interstellar | particle | keep | 1.22 | CC0 | Hazel Quantock | `syn:Layers/Interstellar.fs` | amount: Energy: 0.2 to 0.8; stellar: ParamA; timePosition: ParamB |  |
| IM-AteraField-Candid1 | particle | keep | 1.81 | MIT | Original by @dot2dot (bareimage). ISF 2.0 Conversion by @dot2dot (bareimage) | `syn:ISF-bareimage/Release.5/IM-AteraField-Candid1.fs` | movementSpeed: Energy: 0.2 to 1; objectDensity: ParamA: 2 to 7; waveIntensity: Bass: 0 to 0.08; brightness: Kick: 0.1 to 0.25 | Header has MIN greater than MAX on rotationSpeed (lint error). Leave that input at its default. |
| Noise Cluster | particle | keep | 0.46 | CC BY-NC-SA (non-commercial) | by mojovideotech | `syn:Layers/Noise Cluster.fs` | gravity: Energy: 0.05 to 0.3; jitter: Snare: 0.9 to 0.99; scale: ParamA: 25 to 60 | One centred cloud. Use with a symmetry modifier. |
| IM-SpikedBall | particle | reserve | 6.54 | CC BY-NC-SA (non-commercial) | @nimitz (Shadertoy), @ISF 2.0 version by @dot2dot | `syn:ISF-bareimage/Release.4/IM-SpikedBall.fs` | speed: Energy: 0.5 to 3; amplitude: Bass: 6 to 14; patternScale: ParamA: 30 to 60. Fixed: raymarchSteps=35 | Heavy. |
| IM-FractalMountain-optimized | terrain | reserve | 10.16 | MIT | Original GLSL by @YoheiNishitsuji. ISF 2.0 Version by @dot2dot. | `syn:ISF-bareimage/Release.4/IM-FractalMountain-optimized.fs` | speed: Energy: 0.3 to 1.5; rotationSpeed: ParamA: 0 to 0.6 | Heavy. Do not crossfade with a second heavy look. |
| IM-FractalTorbulanceDOUBLE-FINAL | terrain | reserve | 10.52 | CC BY-NC-SA (non-commercial) | Original ShaderToy by @diatribes, ISF Version by @dot2dot | `syn:ISF-bareimage/Release.3/IM-FractalTorbulanceDOUBLE-FINAL.fs` | speed: Energy: 0.5 to 8; groundHeight: Bass: 2 to 3; noiseScale: ParamA: 3 to 6 | Heavy. Horizon with a sun. |
| IM-3MetaBallProblem | optic | keep | 2.83 | MIT | Original by @dot2dot (bareimage), ISF 2.0 Conversion by @dot2dot (bareimage) | `syn:ISF-bareimage/Release.5/IM-3MetaBallProblem.fs` | speed: Energy: 0.3 to 1.5; LineDensity: ParamA: 12 to 35; LineWidth: Bass: 6 to 14; cameraDistance: Tension: 4 to 2 |  |
| HypnoWorm | optic | keep | 1.54 | CC BY-NC-SA (non-commercial) | by mojovideotech | `syn:IDFGEN/HypnoWorm.fs` | amp1: Bass: 0.05 to 0.15; size: ParamA: 6 to 9.5 | Concentric high-contrast rings. Keep rate low and never reverse it. |
| PolarGradient | optic | reserve | 0.21 | CC BY-NC-SA (non-commercial) | by mojovideotech | `syn:Layers/PolarGradient.fs` | scale: ParamA: 0.7 to 1.6; brightness: Kick: 0.4 to 0.7 | Plain rings. Better as a matte for Mask than as a look. |
| MetaSevenVortex | ribbon | keep | 4.91 | CC BY-NC-SA (non-commercial) | by mojovideotech | `syn:Layers/MetaSevenVortex.fs` | mod1: Bass: 0.7 to 1.4; light: Kick: 0.4 to 0.9; scale: ParamA: 6 to 14; fov: ParamB: 0.7 to 1.4 | Do not move rate (phase jumps). |
| IM-CosmicRayMarcher | ribbon | reserve | 9.51 | CC BY-NC-SA (non-commercial) | Code by @XorDev's, ISF 2.0 Version by @dot2dot (bareimage) | `syn:ISF-bareimage/Release.2/IM-CosmicRayMarcher.fs` | none | Heavy. Fine lines, busy at the drop. |
| InnerDimensionalMatrix | signal | keep | 4.56 | CC BY-NC-SA (non-commercial) | by mojovideotech | `syn:Layers/InnerDimensionalMatrix.fs` | zoom: Bass: 0.1 to 0.25; line: Kick: 0.3 to 0.45; scale: ParamA: 0.7 to 1.4 | Node network, a data picture. It does not read the audio itself. |

## Masks and matte sources
| Name | Family | Tier | GPU ms | Licence | Author | Path | Sound and knob mapping | Note |
|---|---|---|---|---|---|---|---|---|
| Shape Mask | mask | keep | 0.52 | ships with Magic | by VIDVOX | `magic:Modules2/Masking/Shape Mask.fs` | shapeWidth: Drop: 0.5 to 1.6 (opens); shapeHeight: same as shapeWidth; maskShapeMode: Variant: 2 iris, 3 diamond, 1 triangle, 0 window; invertMask: ParamB above 0.5: hole; horizontalRepeat: ParamA: comb of 1 to 6 | Alpha only. See integrator rules. Centre is in pixels. |
| Crop and Feather | mask | keep | not measured | MIT (Vidvox/ISF-Files) | ProjectileObjects modifed, based on VIDVOX crop | `lib:Crop and Feather.fs` | Top: Tension: 1.0 to 0.65 (shutter closes); Bottom: Tension: 0.0 to 0.35; TopFeather: ParamB; BottomFeather: ParamB | Alpha only. |
| Slit Scan Mask | mask | keep | 0.36 | MIT (Vidvox/ISF-Files) | by VIDVOX | `lib:Slit Scan Mask.fs` | line_width: Energy: 0.25 to 0.9; angle: ParamA; shift: Beat: slow ramp |  |
| v002 Vignette | mask | keep | 0.25 | ships with Magic | by v002 | `magic:Modules2/v002/v002 Vignette.fs` | vignette: Tension: 0.4 to 1; vignetteMix: Bass: 0 to 0.3; vignetteEdge: ParamA. Fixed: vignette=1.0, vignetteMix=0.1 | Soft spot light. |
| Mask | mask | keep | 0.27 | ships with Magic | not stated (Magic) | `magic:Modules/Layers/Mask.fs` | none | Native two-input matte. Input 2 takes a matte source: Stripes (slats), Spiral (spiral aperture), Sine Warp Gradient (soft spot). Set Use Alpha to 1 and give the matte an opaque black. |
| Stripes | mask | keep | 0.19 | ships with Magic | by Carter Rosenberg | `magic:Modules2/Generator/Stripes.fs` | offset: Beat: 0 to 1 each 8 beats; width: ParamA: 0.1 to 0.35; vertical: Variant | Matte source for Mask. |
| Spiral | mask | keep | 0.3 | ships with Magic | by VIDVOX | `magic:Modules2/Generator/Spiral.fs` | rotation: Beat: 1 turn each 16 beats; count: ParamA: 1 to 5; width: Bass: 0.08 to 0.2 | Matte source for Mask. Set color1 to opaque black. |
| Sine Warp Gradient | mask | keep | 0.33 | ships with Magic | by VIDVOX | `magic:Modules2/Generator/Sine Warp Gradient.fs` | size: Bass: 0.3 to 0.8; rotation: Beat: 1 turn each 32 beats | Matte source for Mask. Set the colours to white and opaque black. |

## Modifiers
| Name | Family | Tier | GPU ms | Licence | Author | Path | Sound and knob mapping | Note |
|---|---|---|---|---|---|---|---|---|
| Mirror | modify | keep | 0.34 | ships with Magic | by VIDVOX | `magic:Modules2/Geometry Adjustment/Mirror.fs` | horizontal: on; vertical: Variant 1 and 3: on |  |
| Kaleidoscope | modify | keep | 0.36 | ships with Magic | not stated (Magic) | `magic:Modules/Effects2D/Kaleidoscope.fs` | iterations: Variant: 4, 6, 8, 12; rotation: Beat: 1 turn each 64 beats; zoom: Bass: 0.9 to 1.2 | A dark centre source gives a dim result. |
| Kaleidoscope Tile | modify | keep | 0.32 | ships with Magic | by VIDVOX | `magic:Modules2/Tile Effect/Kaleidoscope Tile.fs` | sides: Variant: 3, 4, 6, 8; size: ParamA: 0.6 to 1.4; rotation: Beat: slow |  |
| Radial Replicate | modify | keep | 0.5 | ships with Magic | VIDVOX | `magic:Modules2/Geometry Adjustment/Radial Replicate.fs` | numberOfDivisions: Variant: 6, 8, 12, 24; preRotateAngle: Beat: slow |  |
| Quad Tile | modify | keep | 0.44 | ships with Magic | by VIDVOX | `magic:Modules2/Tile Effect/Quad Tile.fs` | size: ParamA: 0.6 to 1.2; angle: ParamB; rotation: Beat: slow |  |
| Mirror Edge | modify | keep | 0.25 | ships with Magic | by VIDVOX | `magic:Modules2/Tile Effect/Mirror Edge.fs` | angle: Beat: slow. Fixed: angle=0.25 |  |
| Sine Warp Tile | modify | keep | 0.37 | ships with Magic | by VIDVOX | `magic:Modules2/Tile Effect/Sine Warp Tile.fs` | size: Bass: 0.35 to 0.5; angle: Beat: slow |  |
| Twirl | modify | keep | 0.4 | ships with Magic | by VIDVOX | `magic:Modules2/Distortion Effect/Twirl.fs` | amount: Tension: 0 to 3; radius: ParamA: 0.4 to 0.9 | Set the centre to the middle (pixels). |
| Bump Distortion | modify | keep | 0.38 | ships with Magic | by carter rosenberg | `magic:Modules2/Distortion Effect/Bump Distortion.fs` | level: Kick: 0 to 0.4; radius: ParamA: 0.3 to 0.7 | Set the centre to the middle. |
| Cubic Warp | modify | keep | 0.34 | ships with Magic | by carter rosenberg | `magic:Modules2/Distortion Effect/Cubic Warp.fs` | level: Kick: 1 to 2 | Set the centre to the middle. |
| Shockwave | modify | keep | 0.31 | ships with Magic | by VIDVOX | `magic:Modules2/Distortion Effect/Shockwave.fs` | position: 1 - Drop; magnitude: Drop: 0.05 to 0.18 | Set the centre to the middle. No ring when position is above about 0.4. |
| Circle Wrap Distortion | modify | keep | 0.34 | ships with Magic | VIDVOX | `magic:Modules2/Distortion Effect/Circle Wrap Distortion.fs` | inputAngle: Beat: slow; inputRadius: ParamA: 0.8 to 1.4 | Wraps the picture into a globe. Set the centre to the middle. |
| SubHaze | modify | keep | 0.79 | MIT (mmv-skills) | mmv-skills VJ toolbox | `mmv-scene-recipes/assets/isf/SubHaze.fs` | amount: Bass; cells: ParamA: 5 to 20 | Heat haze. |
| Long Exposure | modify | keep | 0.84 | MIT (Vidvox/ISF-Files) | VIDVOX | `lib:Long Exposure.fs` | absorptionRate: Energy: 0.3 to 0.7; dischargeRate: Kick: 0.15 to 0.5 | Light trails. |
| RGB Trails 3.0 | modify | keep | 0.64 | ships with Magic | by zoidberg | `magic:Modules2/Color Effect/RGB Trails 3.0.fs` | rWeight: Tension: 0 to 0.9; gWeight: Tension: 0 to 0.9; bWeight: Tension: 0 to 0.9 | Trails for a build. Default 0 does nothing. |
| Freeze Frame | modify | keep | 0.25 | ships with Magic | by VIDVOX | `magic:Modules2/Glitch/Freeze Frame.fs` | freeze: operator button (break, pre-drop stop) |  |
| Micro Buffer | modify | keep | 1.4 | ships with Magic | by VIDVOX | `magic:Modules2/Glitch/Micro Buffer.fs` | inputDelay: ParamA: 1 to 5; inputDelay2: ParamB: 2 to 8. Fixed: mode=1 | Beat stutter. |
| RadialBlur | modify | keep | 1.92 | ships with Magic | not stated (Magic) | `magic:Modules/Effects2D/RadialBlur.fs` | distance: Drop: 0 to 0.5; density: Energy: 0.3 to 0.9 | Zoom punch. |
| DrosteZoom | modify | keep | 0.22 | MIT (mmv-skills) | mmv-skills VJ toolbox | `mmv-scene-recipes/assets/isf/DrosteZoom.fs` | amount: Tension; pos: Beat: fraction of 8 beats; spin: ParamB; arms: Variant | Recursive zoom. |
| Chroma Zoom | modify | keep | 0.22 | ships with Magic | by toneburst | `magic:Modules2/Stylize/Chroma Zoom.fs` | red_zoom: Kick: 1.0 to 1.06; green_zoom: Snare: 1.0 to 1.04; master_zoom: Bass: 1.0 to 1.08 | Splits main and accent light. |
| LedWall | modify | keep | 0.36 | MIT (mmv-skills) | mmv-skills VJ toolbox | `mmv-scene-recipes/assets/isf/LedWall.fs` | amount: ParamA; pitch: Variant: 40, 60, 90, 120; dotSize: Bass: 0.6 to 0.9 | LED wall texture. |
| Time Glitch RGB | modify | keep | 1.31 | ships with Magic | by VIDVOX | `magic:Modules2/Glitch/Time Glitch RGB.fs` | glitch_size: Snare: 0 to 0.2; glitch_horizontal: ParamA: 0 to 0.4 | Drop and fill accent. |
| Collage | modify | keep | 0.49 | ships with Magic | by VIDVOX | `magic:Modules2/Geometry Adjustment/Collage.fs` | cell_size: Variant: 0.5, 0.33, 0.25, 0.125; seed: Beat: new value on each bar | Cut-up picture. A new seed is a hard change: drop only. |

## Rejected
- **Licence unknown:** 181 files in the synesthesia-visuals folders state no licence. Some look good (for example Volumetric Cloud). They stay out.
- **Too slow at 1920x1080:** IM-EsherPortal 92 ms, IM-ELCOSMO-FINAL 48, IM-RhodiumLquidCarbon 47, CloudEleven 39, IM-EthernalWaves-Star 29, IM-Volt 25, IM-SunsetXorDev 16, Spider Spectrum 12. A lower internal setting did not help the ones that were tried (EthernalWaves, SunsetXorDev).
- **Plain primitive or test pattern:** Magic and ISF library Heart, Star, Triangle, Basic Shape, Poly Star, Lines, Linear and Radial Gradient, Checkerboard, Color Bars, Color Schemes, Test Grid, Graph Paper, Brick Pattern, Random Shape and Lines, VU Meter, Digital Clock, RetroSun, RetroMountains, SunsetSky, SynthGrid.
- **Uniform wallpaper, flicker or moire:** Life, Noise, grid and dot fields (AnotherGridThingy, SumDotz, IQColoredGridThingy, EightBitMatrixRain, Truchet, CandyWarp, DecoWaves, SnowShade1, PixelTunnel, FRACTAL-MAGE, KaleidoKnot, SQR, Circle, FRACTAL1, KailedoFrac, FractalSymetry), Grid Warp.
- **Weak or cheap look:** Alien Face and Invaders, GLowHeart, UltimateFlame, SpaceSpore, blobs (Sphered Harmonics, WEIRD_BLOB1, MrBlob, VohelHead), MagicLougie, EmoCube, rainbow twists, Ascend, TheWeave, OrigamiFinal, noise landscapes, and every other rendered generator that is not in the tables.
- **Picture depends on audio textures, text or data:** FFT lines, spectrogram and waveform generators, Audio Waveform Shape, XRay HUD looks, Random Characters.
- **Black, dim or broken in the headless render:** FFTCanyon and Kleinian (dim, stair-step edges), Zooming Feedback (picture stays in a corner), Meta Image, Fast, Soft and Gaussian Blur, Glow, Sorting Smear, Quad Mask, Night Vision and v002-CRT-Mask (do not compile in the renderer).
- **Changes colour channels:** Invert, Color Invert, Strobe, RGB Strobe, hue, duotone, false colour, sepia, levels, monochrome, thermal, neon, halftone and line-screen modifiers. They break the main/accent/white contract, and S_Grade owns colour.
- **Strobe or flash:** Strobe, RGB Strobe, StrobeBands, Manual Strobe.
- **No visible effect worth a slot:** Sharpen, dilate, erode, median, small blurs, Bloom and Gloom (S_Grade has glow), flips and rotate, Motion and Chroma masks, Echo Trace, Ripples, Pixel Shifter, Poly Glitch, Bad TV, pixellate, ASCII, emboss, edges, toon, sketch.
- **Needs more wiring than it gives:** TimeWall (needs an external frame counter and age ramp).
- **Transitions:** 68 two-image transitions in the ISF library. S_Transition does this job.
