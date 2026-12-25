# VJ toolbox: a live set in one Magic project

One project for playing a whole set: two decks of looks with beat-quantised cuts and crossfades, video and image
walls, a post FX bus, beat-locked strobes with a hard flash-safety gate, blackout, a safe look and a MIDImix +
Launchpad mapping. Built by `scripts/vj_toolbox_example.py`; the audio analysis is the Music X-Ray Globals bank
([music-xray.md](music-xray.md)). Shader sources in `assets/isf/vj-toolbox-src/` (the script copies each one it uses to
`assets/isf/`), meshes and the word list in `assets/vj-toolbox/`.

```bash
python3 scripts/vj_toolbox_example.py out.magic                                   # full toolbox, live input
python3 scripts/vj_toolbox_example.py out.magic --media-video ~/clips --media-image ~/stills --with liquid,xray
python3 scripts/vj_toolbox_example.py out.magic --stage 6                         # all-native toolbox (no custom ISF)
python3 scripts/vj_toolbox_harness.py static [--stage N] [--out PATH]             # static gate
python3 scripts/vj_toolbox_sim.py                                                 # Globals model + assertions
```

Options: `--size 1920x1080` `--fps 60` `--syphon VJ` `--audio-device NAME` `--audio-file WAV` `--probe PORT`
(Probe scene: key Globals as OSC `/vj/<Name>`) `--midimix NAME` `--launchpad NAME` `--osc-in 8000`.

## Scenes

Tab order (Magic outputs scene 0): `Master`, `Router`, `Post`, `Safe`, content scenes, `Probe` last. Playlist =
`Master` only.

| Scene | Role | Built from |
|---|---|---|
| Master | output; root pins front to back: 0 instant black (MIDI pad, direct link), 1 instant black (OSC `/vj/blackout`, direct link), 2 fade-to-black plate, 3 white flash plate, 4 pair plates (left/right halves), 5 `StrobeBands.fs`, 6 `InputSelector` (0 Post, 1 Safe) -> `ColorHSB` dimmer | `Polygon` + `ColorRGB Alpha` plates, `Solid Color` |
| Router | deck A and deck B (`InputSelector` per deck over one scene module per slot), `Mix` crossfade, wall selector | walls below |
| Post | `SceneInput` -> DrosteZoom -> Kaleidoscope -> Shockwave -> SubHaze -> Edges + bar invert -> Color Controls -> Trio Tone -> Duotone -> Bloom -> LedWall (Pixelate -> Dot Screen below stage 7) -> Glow-Fast -> Freeze Frame | every effect bypassed at drive 0 |
| Safe | ring tunnel, 12 rings, no MSAA, Duotone; no custom ISF, no flash, only `FlyPos` | native |
| content | one look per scene, never flash, blackout or post | below |
| Probe | `OSCSender` per probed Global (`--probe PORT` only), drawn from Master | |

Deck slots: 0 Safe, 1 Ring Tunnel, 2 Laser Fan, 3 Cube Field, 4 Kleinian, 5 FFT Canyon, 6 Type Slab, 7 Media Video,
8 Media Image, 9.. Liquid A/E/C, X-Ray Pulse/Terrain (`--with liquid,xray`). Operator rule: never the same slot on
both decks (two scene modules of one scene may share persistent buffers).

| Look | Chain |
|---|---|
| Ring Tunnel | `Model` ring.obj -> ColorRGB (palette A, nearer and kick brighter) -> Scale (narrows with `Tension`, opens with `Burst`) -> RotateAxis Z -> Translate Z (one ring spacing per beat via `FlyPos`) -> Iterator 16-40 -> DepthTest -> Antialias; Starfield dust behind |
| Laser Fan | thin `Polygon` beams -> ColorHSB (palette hue, kick brightness, additive) -> RotateAxis Z (spread + one sweep per bar, half time for techno, hat jitter) -> Iterator (`FanBeams`: 2 breakdown, 4 intro, 8-24 buildup, 24 drop) -> Translate to the bottom edge -> Glow-Fast |
| Cube Field | `Model` cube.obj (lit, wireframe in breakdown) -> ColorHSB -> Scale (kick) -> RotateAxis Y -> Translate (random scatter, `Burst` outward, `Tension` inward) -> Iterator 12 / 32-64 -> world tilt and orbit -> DepthTest -> Antialias |
| Kleinian, FFT Canyon | `Kleinian.fs`, `FFTCanyon.fs` (stages 10, 9); a placeholder while the shader file is missing |
| Type Slab | `TextFile` words.txt (word steps on bar lines) -> Scale -> Translate rows -> Iterator 1-5 rows -> Dual Side Scroller And Flip (`ConveyorPos`) -> Duotone (palette A on black, swaps over 80 ms on a drop) |
| Media Video / Image | `VideoFolder` (next clip every 8 bars) / `JpegFolder` (next still every bar) over black |

Walls (Router, `WallQ`): 0 pass, 1 conveyor rows (Dual Side Scroller And Flip), 2 beat-echo grid (`TimeWall.fs`
mode 1; native `MultiFrame 3x3` before stage 8), 3 slit-scan (`TimeWall.fs` mode 0), 4 mirror (`Mirror` ->
`Kaleidoscope Tile`).

## Shaders

| Shader | Kind | Inputs (as Magic names them) |
|---|---|---|
| SubHaze | effect, 1 sampler | `Amount` (0 = input unchanged), `Scale` (noise cells per frame height), `Rise`, `Speed` |
| StrobeBands | generator with alpha | `Mode` (0 roll, 1 slice), `Phase`, `Lead`, `Rate`, `Bands`, `Area`, `Slice`, `Level`, `Vertical`, `Color`, `Bpm`. Caps `Area` at 0.2 itself when `Rate*Bpm/60 > 3` |
| DrosteZoom | effect, 1 sampler | `Amount`, `Pos` (one ring, wraps), `Ratio`, `Arms` (0 or 1), `Square` (round to nested frames), `Rotate`, `Center X/Y` |
| TimeWall | effect, 2 passes, 2 samplers | `Mode`, `Head` (ring index 0..15), `Depth`, `Ripple`, `Ripple Amt`, `Fade`, `Age` (steps since the history restarted) |
| LedWall | effect, 1 sampler | `Amount` (0 = input unchanged), `Pitch` (cells per frame height), `Dot` (radius, grows with cell brightness), `Gap`, `Glow` (halo from the cell and 4 neighbours), `Batten` (0 round dots, 1 tall pills) |

TimeWall pass 0 keeps a PERSISTENT 4x4 atlas (`hist`) of 16 frames at 1/4 resolution; only tile `Head` is
rewritten. Slit-scan: `Head` steps 15 times per beat (`HistHead`, 2 beats in a breakdown), so the full width spans
one beat. Beat grid: `Head` = `BeatCount` mod 16, cell c shows the frame c beats back.

## Globals

Read-only from X-Ray: `Kick Snare Hat`, `*Pulse`, `Bpm Phase Lock`, `BeatInBar BeatPulse BarPulse DownSlot`,
`State StateBars BarsSinceDrop Tension`, `DropPulse DropFlash LiftPulse LiftFlash`, `SubFast SubBar Bass Energy
EnergySlow Volume`, `Dt Time VisualLead Latency Gain`. State codes: 0 intro, 2 buildup, 3 drop, 4 breakdown.

Controls (0..1 unless noted): `Master`, `FlashCap`, `StrobeRate` (0.5/1/2 per beat), `StrobeKill`, `StrobeWhite`,
`StrobePair`, `StrobeRoll`, `StrobeSlice`, `FlashHit`, `BlackT`, `PreDropArm`, `Safe`, `AutoLook`, `DeckAReq`
`DeckBReq` (slot), `Xfade`, `XfadeBeats` (0 cut, 1, 2, 4, 16), `XfadeGo`, `QuantBar`, `BarOffset` (0..3),
`WallReq` (0..4), `Fx<X>` / `FxAuto<X>` / `FxMute1..6` for X = Droste Shock Edge Tone Bloom Led, `FxAutoFlash`,
`KaleidoHit`, `InvertHit`, `FreezeHold`, `StutterRate` (0, 2, 4 per beat), `Density`, `FlySpeed`, `HueA`, `HueB`,
`Genre` (0 techno, 1 EDM), `WallParam`, `VideoSpeed`, `TextSize`, `DrosteArms`, `EdgeThresh`, `ToneBias`,
`BloomBlur`, `LedPitch`, `ShockHaze` (shock vs haze balance).

Derived (calc + one Expression each; full definitions in `derived()` of the builder):

| Group | Globals |
|---|---|
| clocks | `PhaseLag`, `BeatInBarT`/`BarPulseT` (bar pulse shifted by `BarOffset`), `BarEnv`, `BeatCount`, `HistRate`/`HistHead`, `WallFade` |
| flash gate | `StrobeLead`, `FlashDiv`, `FlashPh`, `BeatEdge`, `FlashWant`, `FlashHitEdge`, `FlashReq`, `LastFlashT`, `FlashStart`, `FlashLen`, `FlashEnv`, `FlashKill`, `FlashLevel`, `FlashSide`/`SideMix`, `PairTgt`/`PairOn`/`PairLevel` |
| bands | `RollOn`, `RollRate`, `RollArea`, `SliceIdx`, `BandsOn`, `BandLevel` |
| blackout | `BlackGo`, `BlackFade` (one beat ramp, release on the next beat), `PreDropBlack` |
| decks | `DeckAQ` `DeckBQ` `WallQ` (quantised to beat or bar), `WallAge`, `DropIdx`, `AutoSlot`, `AutoCut`, `AutoGo`, `LiveDeck`, `DeckA` `DeckB`, `XfadeArm` `XfadeStart` `XfadeLen` `XfadeTgt` `XfadeRun` `XfadeAuto` `XfadeHold` `XfadeEff` `XfadeShow1` `XfadeShow`, `DeckAPower` `DeckBPower`, `CanyonAge` |
| effects | `Fx<X>Drive` (0 in Safe; with `FxAuto<X>` the larger of the fader and a per-section table), `ToneMode` (3 trio, 2 duo after 4 buildup bars, on bar lines), `Drain`, `DrostePos`, `StutterStep`, `FreezeGate`, `FreezeVal` |
| look motion | `PalHA` `PalHB` `PalSB`, `PalAR/G/B`, `PalBR/G/B` (techno: red and white; EDM: `HueA`, `HueB`), `FlyPos`, `ConveyorPos`, `FanPos`, `FanBeams`, `FanSpread`, `Burst`, `TypeInv`, `WordIdx`, `CanyonLift`, `ShockPos` (shock ring radius, 0 on each kick) |

Rules: every division guarded with `max(Bpm, 60)` (calc Globals load as 0); state tests use `abs(State - n) < 0.5`;
clamps are written `min(max(v, lo), hi)` because ExprTk's `clamp` takes `(lo, x, hi)`.

## Flash safety

- Every full-frame flash (white plate, drop hold, manual hit) is drawn from `FlashEnv`, which restarts only when
  `LastFlashT` advances, and `LastFlashT` advances only when 0.34 s passed since the last one: at most 2.94 flashes
  per second, whatever `Bpm`, pads or automation do. The pair plates (`PairLevel`) light only on a gated start and
  drop on release. The invert pad (`InvOn`) starts at most once per 0.34 s; the bar invert runs once per bar.
- Musical layer: `FlashDiv` halves `StrobeRate` until `Bpm/60*FlashDiv <= 3`. Locked clock: flashes land on the
  predicted beat, led by `StrobeLead = VisualLead + 3*Dt`; unlocked: on detected kicks.
- `FlashLen` is latched at each start, so a drop arriving during a flash cannot re-light it. `StrobeKill` or `Safe`
  ends the running flash for good (`FlashKill`); releasing them shows nothing until the next gated start.
- The pair plates light up only on a gated start (`PairTgt`), so mashing the pad cannot flicker them; their side
  swap crossfades over 80 ms.
- Bands (`StrobeBands.fs`) are the only layer allowed above 3 Hz: lit share <= 20 % then (the shader enforces it
  too), colours at most half saturated.
- `FlashCap` (fader 8) and `Master` scale every flash; the bar invert in Post is scaled by `FlashCap` and blocked by
  `StrobeKill`.
- `vj_toolbox_sim.py` checks this at 60 and 120 fps against random tempo jumps, phase glitches, lock flips, drops and
  pad mashing, plus two directed tests (kill released mid-flash, drop during a flash).

## Controller mapping (stage 11)

Sources: `MIX` = MIDImix channel 1; `LP2`..`LP5` = Launchpad channels 2-5; OSC In port 8000. MIDImix numbers are the
factory map; confirm each with Learn. A Global has one source, so a control reached from two places is a
combination of raw Globals (`StrobeKill = max(KillSolo, PanicPad)`, `Safe = max(PanicPad, PanicOsc)`,
`StrobeWhite = max(StrobeWhitePad, StrobeOsc)`, `AutoLook` latched by `BankL`/`BankR`, `XfadeBeats` and `XfadeGo`
from the row 6 pads or the knob).

| MIDImix strip | Knob 1 | Knob 2 | Knob 3 | Mute | Rec Arm | Fader |
|---|---|---|---|---|---|---|
| 1 | `DrosteArms` (round to square) | `Density` | `Gain` | `FxMute1` | `FxAutoDroste` | `FxDroste` |
| 2 | `ShockHaze` | `FlySpeed` | `VisualLead` | `FxMute2` | `FxAutoShock` | `FxShock` |
| 3 | `EdgeThresh` | `HueA` | `Latency` | `FxMute3` | `FxAutoEdge` | `FxEdge` |
| 4 | `ToneBias` | `HueB` | `SubLow` | `FxMute4` | `FxAutoTone` | `FxTone` |
| 5 | `BloomBlur` | `VideoSpeed` | `SubHigh` | `FxMute5` | `FxAutoBloom` | `FxBloom` |
| 6 | `LedPitch` | `TextSize` | `RiseMin` | `FxMute6` | `FxAutoLed` | `FxLed` |
| 7 | `XfadeKnob` (1/4/16 beats) | `WallParam` | `TempoLo` | | `FxAutoFlash` | `Xfade` |
| 8 | `StrobeRate` (0.5/1/2) | | | | | `FlashCap` |

Master fader (CC 62) `Master` (stays 1 until the fader is first touched); Bank Left/Right (notes 25/26) `AutoLook` off/on; Solo (note 27) `StrobeKill` toggle.
The knob 3 row tunes X-Ray: until a knob moves its CC reads 0, so those links keep the default until then.

Launchpad Mini in a custom mode (Novation Components): rows 1-2 on channel 2, rows 3-4 on channel 3, row 5 on
channel 4, rows 6-8 on channel 5; the pads of a row send notes 0-7, counted on from the first row of the same channel
(row 2 = 8-15, row 7 = 8-15, row 8 = 16-23). Pad colours are static: Magic has no MIDI out.

| Row | Pads 1-8 |
|---|---|
| 1-2 | deck A slots 0-15 (`DeckAReq` = Note Number) |
| 3-4 | deck B slots 0-15 (`DeckBReq`) |
| 5 | walls 0-4 (`WallReq`), pads 5-7 also select wall 4 |
| 6 | CUT, xfade 1 beat, 2 beats, 4 beats, 16 beats (each sets the length and goes on the next bar), `QuantBar` toggle, `Genre` toggle, go with the knob's length (`XfSwap`) |
| 7 (hold) | `KaleidoHit`, `InvertHit`, `FreezeHold`, stutter 1/2 beat, stutter 1/4 beat, `FlashHit`, `PreDropArm` (toggle), spare |
| 8 | strobe white (hold), pair (hold), roll (hold), slice (hold), `BlackT` fade toggle, instant black (hold, straight to the Power of pin 0), PANIC toggle (`Safe` + `StrobeKill`), `BarOffset` +1 |

OSC (keyboard bridge, port 8000): `/vj/blackout` (straight to pin 1), `/vj/panic` (`Safe`), `/vj/strobe`
(`StrobeWhite`).

## Build stages

`--stage N` builds steps 1..N; `vj_toolbox_harness.py static` runs after each: `magicproj.check` and
`magicproj.py check` with 0 errors, `mmv_verify.py` static, scene 0 = Master and playlist = Master, an expression
lint (balanced parentheses, exact-case names, no Global twice, every Global of the design present), Master pin
order, a linked Bypass on every Post effect, every File path present, per shader `isf_lint.py --params`, declared
param names, sampler count, one TARGET per pass, PERSISTENT flags, `glslangValidator -l` on the wrapped shader, and
the sim.

| Step | Adds |
|---|---|
| 1 | X-Ray, control and derived Globals; Master/Router/Post/Safe placeholders; Probe |
| 2 | Master: blackout layers, flash plates, pair plates, Safe selector, dimmer |
| 3 | Router: decks, `Mix`, quantise, deck power-off, wall selector (pass only) |
| 4 | Safe, Ring Tunnel, Laser Fan, Cube Field, Type Slab, Media scenes |
| 5 | Post, native effects, bypass at 0 |
| 6 | walls: conveyor, `MultiFrame 3x3` echo, mirror |
| 7 | SubHaze, StrobeBands, DrosteZoom, LedWall |
| 8 | TimeWall (echo grid and slit-scan) |
| 9, 10 | FFTCanyon, Kleinian (skipped with a note while the shader file is missing) |
| 11 | MIDI and OSC sources |
| 12 | optional Liquid and X-Ray slots (`--with`) |

## Verified so far

Live in MagicBeta 3.0b6, stage 2 only (Master with placeholder scenes):

- Loads without error dialogs; Syphon frame shows the Router placeholder through Post and the Master dimmer.
- OSC `/vj/blackout` 1 gives a black frame, 0 brings the picture back.
- Found and fixed live: a fixed `Power`/`Bypass` value is ignored unless the node's param is marked used (the
  builder now marks it); `ColorHSB` defaults to Hue 1 Saturation 1 and tints its input red, so the dimmer sets
  Saturation 0.

Live, router (stage 10 with the test track; deck requests and crossfader over OSC, every Syphon frame read at ~100/s):

- `Mix` shows its first input at Amount 1 and its second at Amount 0. The builder had both Mixes the wrong way round:
  the crossfader showed deck B at 0 (black, since B was powered off), and the bar invert showed the inverted picture
  at low drive. Both fixed.
- A deck that powers on draws one black frame. The Mix reads `XfadeShow` (live: last frame's `XfadeEff`, 4 cuts
  between powered-off decks, 0 black frames). Since Globals read the previous frame, that build powered the deck on
  in the same frame it was shown; `XfadeShow` now lags 2 frames so the power leads by one. Not re-run live.
- Powering a deck off and on does not reset the canyon's persistent buffer (the terrain continues).
- Deck switches through `InputSelector` show no black frame. The canyon's fade-in restarted one frame after the
  switch (one unfaded frame); the deck selectors now read `DeckALag`/`DeckBLag` so both happen on the same frame.
  `CanyonAge` (was `SlotAge`) restarts only when a deck switches to the canyon, not on the other deck's changes.
- Cost of nesting (Master, Post, Router, deck): Kleinian nested and flat both run at ~116 fps, the same as the
  placeholder Safe scene and as both decks drawn at once. The rate is capped at the 120 Hz display here, so headroom
  is not measured.

Live, Post (stage 10, static checker image or Kleinian on deck A, effect controls over OSC):

- `Shockwave Pulse` fires only when it is switched on (one ring), never from a linked `Pulse`: 0 rings for 64 kicks,
  with `Pulse` one frame (`KickPulse`) or held (`Kick > 0.3`) and `Rate` 0.2 or 1. Replaced by `Shockwave` with
  `Position` = `ShockPos`: 34 rings for 34 kicks, each starting 0.02-0.15 s after its kick.
- `Freeze Frame` driven per frame works: a 3 s hold shows 0 changed frames and releases on the next beat; stutter at
  1, 2 and 4 steps per beat measured 1.8, 3.2 and 7.9 new frames/s against 2.1, 4.2 and 8.4 expected (frames where
  Kleinian barely moves count as held).
- `Dot Screen` (`Scale` 1) draws a fixed fine dot grid that does not follow the `Pixelate` cells, and `LedPitch` 0,
  0.5 and 1 change the picture very little: the LED batten look does not read. Stage 7+ now uses `LedWall.fs` (`Pitch`
  20..80 cells from `LedPitch`, doubled by `Tension`): live, the dots sit on the cells and `LedPitch` 0 to 1 goes from
  about 23 to 80+ cells per frame height; mean 110 fps with it on.

Live, Master and content (stage 10, same rig; the display runs at 120 Hz, so FPS reads up to 120):

- Black fade plate (`Polygon` + `ColorRGB Alpha`) blends over the pins below: luma ramps 127 to 0 over 0.45 s
  (one beat at 126 BPM) through 12 steps.
- Instant blackout (`Solid Color` `Power` on `/vj/blackout`) toggled at 4 Hz: every frame is full content or black,
  no stale frame (1 torn capture frame in 140).
- Cube Field at `Density` 0, 0.5 and 1: mean 97-119 fps, never below 67.
- Type Slab looked black: `TextFile` at its default Size 2.5 draws letters about 2 % of the frame high. A bisect
  (TextFile alone, + Iterator rows, + Dual Side Scroller, + Duotone) drew the words at every step, so the chain
  works. Fix: `Size` 16, and the `TextSize` knob keeps 0.5 until moved. The new size is not checked live.
  Mean 62 fps while it is on.
- Echo wall (TimeWall `Mode` 1) draws content at mean 107 fps; whether its cells show beats n..n-8 is not checked.

Static:

- Stages 1-12 (`--with liquid,xray`) pass the static gate: 0 errors and 0 warnings from `magicproj.check`
  and `mmv_verify.py`, all six shaders lint clean and link in `glslangValidator`, TimeWall samples 2 buffers, the
  Liquid shaders keep 15.
- The sim passes (flash gate, quantise, crossfade ends, Safe, TimeWall atlas math); mutation runs confirmed it fails
  when the 0.34 s gate, the `FlashLen` latch, `FlashKill`, the pair gate or the band area cap is removed.

Not verified (live tests, in order): flash lands on the audible beat (needs a camera or speaker capture);
`InputSelector` switching with video files; Launchpad Note Number as a radio value (needs the pads pressed);
Type Slab at `Size` 16; TimeWall echo cell delays; `Antialias` `Quality` 2 = MSAA 4x (option order assumed); the review fixes
(deck power 2-frame lag, `MasterMoved`, `InvOn` gate, deck hold when AutoLook goes off).
