# Magic 3.0 live show: best practices

Source keys:
- **[Guide]** `/Applications/Magic.app/Contents/MacOS/UsersGuide/Magic_UsersGuide.html`, section after the `>`. Read directly.
- **[History]** `/Applications/Magic.app/Contents/MacOS/VersionHistory.txt`. Read directly.
- **[Forum, summary]** A forum statement that was seen only in a web search summary. magicmusicvisuals.com refused page fetches (403). Treat as **unconfirmed**.
- **[Repo note]** A file in this repository. Not tested again here.

"Unconfirmed" means: test it in Magic before you rely on it.

## Performance and graphics memory

- [ ] **Plan the frame for two decks.** One frame at 60 fps is 16.6 ms, and throttling takes 1 ms. A crossfade draws both decks. Source: [Guide > Throttling], [Guide > Transitions].
  Builder: keep one full look (generator, modifier, mask) under 5 ms, and the show chain under 4 ms. Measure in Magic during a crossfade.
- [ ] **Check the display refresh rate.** Vertical sync follows the display. A 120 Hz display ran at about 115 to 120 fps. Source: [Guide > Vertical Synchronization], [Repo note] `mmv-vj-performance/SKILL.md`.
  Operator: if fps is not stable, set the output display to 60 Hz. Keep vertical sync on.
- [ ] **All scenes load into graphics memory by default.** This gives fast switches. Source: [Guide > Graphics Memory Management].
  Builder: keep only the scenes that the show uses. Operator: keep "Load All Scenes Into Graphics Memory" on. Turn it off only if the machine runs short of memory.
- [ ] **A project that is too large can crash on load.** Source: [Forum, summary] https://magicmusicvisuals.com/forums/viewtopic.php?t=3032
  Operator: if this occurs, lower the resolution, enable "Lock Graphics Resolution", then open the file.
- [ ] **Stop editor work from costing frames.** Parameter text updates use CPU, most on macOS. The Preview Window can cut the frame rate by up to 50%. Source: [Guide > Disable module parameter display], [Guide > Preview Window].
  Operator: set Module Text Update Speed to Off. Close the Preview Window.
- [ ] **Remove unused sources.** Each source uses CPU. Source: [Guide > Editing/Adding/Removing Input Sources].
  Builder: add no spare audio, MIDI or OSC sources.

## Scene modules, power and bypass

- [ ] **InputSelector draws only the selected input.** All inputs still use memory. Source: [Forum, summary] https://magicmusicvisuals.com/forums/viewtopic.php?t=1967 (exact thread unconfirmed).
  Builder: check this first. Compare fps with 1 look and with all looks connected.
- [ ] **Power off stops the module and all its inputs. Bypass stops only the module.** Both keep graphics memory. Source: [Guide > Disabling Modules], [Guide > Graphics Memory Cleanup].
  Builder: use power for an idle deck.
- [ ] **A power or bypass button wins over a linked parameter.** Source: [Guide > Bypass/Power Parameters].
  Operator: do not click these buttons in the show file.
- [ ] **A scene module has one set of parameters.** Two uses of one look show the same settings. Source: [Guide > Scene Modules].
  Builder: decide what Variant does when both decks show one look. Or make one scene for each deck.
- [ ] **A look can restart when it comes back.** Modules restart on scene changes. Some InputSelector inputs reset (unconfirmed). Source: [Guide > Restarting Modules], [Forum, summary] https://magicmusicvisuals.com/forums/viewtopic.php?t=2240
  Builder: no look can depend on old time or buffer content.

## Resolution and supersampling

- [ ] **Use a fixed graphics resolution.** It does not change with the window or with fullscreen. Syphon sends this size. Source: [Guide > Graphics Resolution], [Guide > Spout/Syphon Output].
  Builder: set the size in the build. Operator: do not select "Use size of Magic Window". Check that "Lock Graphics Resolution" is off, or Magic ignores the built size.
- [ ] **Do not change the resolution during the show.** Magic updates each scene and shows a notice. Source: [Guide > Updating Scenes]. Persistent buffers also resize. Source: https://docs.isf.video/ref_json
  Operator: build for the venue screen before doors open.
- [ ] **Do not use the Antialias module.** It draws at 2 times the size, which is 4 times the pixels. Source: [Guide > Antialias], [Forum, summary] https://magicmusicvisuals.com/forums/viewtopic.php?t=375
  Builder: anti-alias in the shader with `fwidth`.

## ISF pitfalls

- [ ] **Magic clamps a parameter to its MIN and MAX.** Source: [Guide > Module Parameter Ranges]. What Magic does without MIN or MAX is unconfirmed.
  Builder: declare MIN and MAX on each float input. `Beat` needs a large MAX.
- [ ] **A failed shader draws nothing and opens an error window.** Source: [Repo note] `mmv-shaders-isf-glsl/SKILL.md`. This Mac has an error log: `/Users/Shared/Magic_GLSL_compile_errors.txt`.
  Builder: load each shader in Magic. A headless render is not enough. Then check the log.
- [ ] **Old entries in that log show `precision`, `uint` and `round` errors.** The repo note says Magic 3.0 beta accepts them. Source: the log, [Repo note] `mmv-shaders-isf-glsl/references/glsl-compat.md`.
  Builder: keep the GLSL 1.20 rules.
- [ ] **One name for an input and a buffer target breaks the shader without an error.** Source: [Forum, summary] https://magicmusicvisuals.com/forums/viewtopic.php?p=14051
  Builder: use different names.
- [ ] **Persistent buffers stay between frames. FLOAT buffers are slower.** Source: https://docs.isf.video/ref_json
  Builder: clear at `FRAMEINDEX == 0`. Use FLOAT only when needed. Scale decay by `TIMEDELTA`.
- [ ] **`TIME` or `TIMEDELTA` adds a `Speed` parameter.** Source: [Guide > Interactive Shader Format], [Repo note] `mmv-core/references/format.md`.
  Builder: set `Speed` to 1.

## Globals and modifiers

- [ ] **One Global can drive many modules.** Magic 2.32 made large numbers of Globals faster. Source: [Guide > Global Parameters], [History 2.32]. The cost of each Expression is unconfirmed.
  Builder: compute each value one time in a Global. Link modules to it.
- [ ] **Some modifiers depend on the frame rate.** A per-frame decay changes with fps. The Trails module also does. Source: [Guide > Throttling], [Repo note] `mmv-audio-reactivity/SKILL.md`.
  Builder: use delta time in Expressions.

## Audio input and gain

- [ ] **Set up the Multi-Output Device correctly.** Built-in Output is at the top. Drift correction is on for each device except the clock source. The Multi-Output Device has no volume control. Source: https://github.com/ExistentialAudio/BlackHole
  Operator: set the volume on each device. Do not use AirPods as the clock source.
- [ ] **Give microphone permission.** BlackHole is silent for an app without it. Source: https://github.com/ExistentialAudio/BlackHole
  Operator: allow Magic and the terminal that runs the director.
- [ ] **Source gain is -24 to +24 dB and is saved in the project.** Source: [Guide > Audio Gain].
  Builder: a rebuild replaces a gain that you set by hand, so set it in the build. Operator: at soundcheck, check that kick, snare and hat move.
- [ ] **Magic detects audio device changes.** Source: [Guide > Selecting Audio Input Devices]. Recovery of the director stream is unconfirmed.
  Builder: reopen the director stream when no audio arrives. Operator: pull and reconnect each device in rehearsal.

## Smooth audio reactivity

- [ ] **Peak passes attacks and smooths the fall. Smooth slows both and adds delay.** Source: [Guide > Modifier Table], [Forum, summary] https://magicmusicvisuals.com/forums/viewtopic.php?t=3262
  Builder: use fast attack and slow release for hits. Use more smoothing only for level.
- [ ] **Frequency ranges can be custom.** The presets are 20-80, 80-320, 320-1200, 1200-5000 and 5000-20000 Hz. Source: [Guide > Audio Features].
  Builder: tune the kick range with real tracks.

## MIDI and OSC

- [ ] **OSC values arrive as sent.** Source: [Repo note] `mmv-midi-osc-control/SKILL.md`.
  Builder: send values in the range that the parameter needs.
- [ ] **A fast 1 then 0 can be lost.** Source: [Forum, summary] https://magicmusicvisuals.com/forums/viewtopic.php?t=1495
  Builder: hold each trigger for 40 ms or more.
- [ ] **A powered-off module chain does not receive OSC.** Source: [Forum, summary] https://magicmusicvisuals.com/forums/viewtopic.php?t=2588
  Builder: link OSC to Globals, not to modules that can be off.
- [ ] **Magic holds the last OSC value, and has none at start.** This is an inference from how OSC sources work (unconfirmed).
  Builder: give safe values for "never received" and "stopped receiving": visible picture, one deck only, no tension, no drop. Send the full state at least one time each second.
- [ ] **"Disable All MIDI/OSC Input" also stops OSC.** Source: [Guide > MIDI Issues].
  Operator: keep it off.
- [ ] **Only one program can safely own the OSC port.** General UDP behavior (unconfirmed for Magic).
  Operator: run `lsof -nP -iUDP:8000` before the show. Only Magic can be in the list.
- [ ] **The director opens the MIDI Mix one time, at start.** Source: `vj-show/director.py`, class `Controller`.
  Builder: reconnect after a cable pull. Operator: connect the MIDI Mix before start.

## Fullscreen on the second screen

- [ ] **Use an extended desktop. Never mirror. Set the desktop to black.** Source: [Guide > Never clone or mirror your main display].
  Operator: do this before you start Magic.
- [ ] **Select the display by number.** Use "Enter Fullscreen On Display", "Start In Fullscreen" and "Display To Use". Cmd+F steps through all displays. Source: [Guide > Fullscreen Mode].
  Operator: set these on the show machine. Magic does not save the fullscreen position without "Start In Fullscreen".
- [ ] **"Exit Fullscreen For Other Apps" is on by default.** It applies to the primary display. It is on on this Mac now. Source: [Guide > Fullscreen Mode], `~/Library/Application Support/MAGIC/MAGIC_1_0.xml`.
  Operator: turn it off. Turn on "Always Hide Mouse Over Fullscreen".
- [ ] **Turn off projector processing.** It adds delay. Source: [Guide > Use the right display settings].
  Operator: use game mode. No motion smoothing, no keystone, no scaling.
- [ ] **Closing the Editor Window quits Magic.** Source: [Guide > Window Layout].
  Operator: do not close it. Use "Disable All Keyboard Input" after setup. It lasts until restart.

## Startup and crash recovery

- [ ] **Keep the machine awake and quiet.** Magic blocks sleep only in fullscreen. Source: [Guide > Disable everything else on your system], `man caffeinate`.
  Operator: mains power. Run the director as `caffeinate -dis <command>`. Turn on Do Not Disturb. Quit sync, backup and update tools.
- [ ] **Magic can start in fullscreen with the project.** Source: [Guide > Fullscreen Mode].
  Operator: after a crash, open `vj-show/out/Show.magic` again. Rehearse this and time it.
- [ ] **A crash of Magic or the director needs a visible sign.** This is a recommendation, not from a source.
  Builder: the director warns when `/vj/fps` stops. Run the director in a visible terminal tab.
- [ ] **Keep a cheap safe look.** Source: [Repo note] `mmv-vj-performance/SKILL.md`.
  Builder: make one look that always runs. Operator: know which button selects it.

## Backup and Collect Assets

- [ ] **Auto-Backup and Auto-Save write to the temp folder.** The system can clear it. Source: [Guide > Project Commands].
  Operator: keep a dated copy of the show file outside temp.
- [ ] **Do not save from the Magic window over the built file.** A rebuild replaces hand edits. Source: `vj-show/DESIGN.md`, `build.py` makes `out/Show.magic`.
  Operator: use "Save As" for experiments. Builder: move good edits into the build.
- [ ] **Collect Assets copies files and changes the links. It clears undo.** Source: [Guide > Collecting Asset Files]. That it copies external `.fs` shaders is unconfirmed. The build stores absolute shader paths.
  Operator: for another machine, copy the whole `vj-show` folder and run `build.py` there. Or test a Collect Assets copy with the source folder renamed.
- [ ] **Git does not hold `out/` and `data/`.** Source: `vj-show/DESIGN.md`.
  Operator: back up `data/` (song memory) and the last tested `out/Show.magic` to a USB drive.
