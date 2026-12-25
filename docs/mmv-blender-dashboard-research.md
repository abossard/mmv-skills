# MMV / Blender demo dashboard research

Inspected 6 November 2026. This is a research and implementation plan; no running Magic project or saved Blender scene was changed.

Follow-up: a [working fixture exporter and Blender receiver prototype](/Users/abossard/Desktop/projects/mmv-skills/tools/blender_qlc/README.md) now generates the QLC+ definition and a separate compatible scene copy. The original scene and live applications remain unchanged. It provides whole-fixture QLC ownership; the per-group mixed-source dashboard below remains proposed work. Source and scene files continued evolving during the research, so the dated inventory below describes the initial inspection. The generated fixture manifest identifies the exact later source-file hash it used.

**Recommendation:** extend the existing **Synthwave Control** browser page, use `synthwave_planet.blend` as the demo scene, and support Magic, QLC+ and the browser through one shared control bridge. Magic supplies audio analysis, musical direction and optional final video effects. QLC+ can supply cues and faders independently. The browser should expose a small, understandable set of controls and presets, with visible ownership of each control group.

The existing browser page currently controls Blender directly. It does not send its controls through Magic. Add browser-to-Magic macro controls, a QLC+ input adapter and one place that selects which source may drive each Blender control. Magic need not be running for QLC+ to control the same scene.

**Which version is newer?**

| Item | Evidence | Meaning |
|---|---|---|
| Standalone lab: `lab.py` + `index.html`, HTTP 8765 | Last commit changing `index.html`: `2ace868`, 3 Nov 2026, 22:42 CET | Older, general OSC diagnostic dashboard. Still useful for relay, packet types, rates, generators and round-trip timing. |
| Scene controller: `scenes/synthwave_web.py` + `scenes/synthwave_control.html`, HTTP 9210 | Both last changed in `3e0453a`, 5 Nov 2026, 16:41 CET | Newer, scene-aware controller. Best starting point for this demo. |
| `synthwave_pyramids.blend` | Embedded runtime is 14,037 characters and differs from the current source; cameras 0–6 | Earlier island scene. |
| `synthwave_planet.blend` | Embedded synthwave runtime is 15,127 characters and exactly matches current source; embedded planet runtime also matches its source; cameras 0–10 plus five system views | More developed scene and recommended demo basis. |
| `planet_proto/planet_proto.blend` | Only an older planet runtime is embedded; no synthwave runtime or OSC bridge text block | Standalone prototype, not the complete demo setup. |
| `scenes/synthwave_pyramids.magic` | Regenerating from the present generator into a temporary file produces **0 semantic differences** | Its name is old, but it matches the current Magic generator. It receives whichever Blender scene publishes `CAM_OUT - Blender`. |
| Visual requirements | `docs/research/synthwave-visual-check.md` was updated 6 Nov, latest commit `65b764e` at 13:35 CET | Some requirements are newer than the implemented control interface. They are not proof those features are available. |

Both main `.blend` files have the same filesystem modification time, 5 Nov at 16:41:22. That timestamp alone does not identify the newer runtime. The comparison above uses actual stored text blocks and cameras.

**What “inside the blend file” means**

Both main scenes contain a registered `synthwave_runtime.py` text block and a `blender_osc_bridge.py` text block. With trusted script execution enabled, the runtime starts the bridge, playback, Syphon and the web server. The server loads the external HTML file next to the scene. There is no embedded HTML dashboard in either file.

The planet file contains its additional `planet_runtime.py` internally. The island's stored runtime is older than the external file despite recording that file's path; editing an external source file alone should not be treated as proof the saved text block was updated.

The saved scenes each contain 30 `vj_*` properties. The planet's current runtime adds `vj_eclipse` and `vj_star_speed` on startup, giving 32. Its planet runtime also raises camera metadata from the saved maximum of 6 to 10 after startup. These startup actions were inspected in code, not executed during this audit.

**Existing connections**

| Connection | Address / identifier | Current behavior |
|---|---|---|
| Browser → Blender | HTTP `127.0.0.1:9210` | `/api/set`, `/api/defaults`, `/api/hold`, `/api/sim` |
| Blender → browser | `/api/state`, `/api/frame.bmp` | Scene values, control ranges, writer identity, OSC diagnostics, playback and Syphon status, optional preview |
| Magic → Blender | UDP `127.0.0.1:9201` | 32 `/vj/*` OSC outputs; default direct route |
| Optional OSC lab | UDP 9200 → 9201; HTTP 8765 | Relay and diagnostics; not required by the direct route |
| External controls → Magic | UDP 11111 | An OSC input is configured, but operator Globals are not yet bound to browser addresses |
| Blender video → Magic | Syphon `CAM_OUT - Blender` | Magic's Program scene receives the camera view |
| Magic video → another receiver | Currently disabled in the saved project | Must enable a named Magic Syphon output to preview final Magic effects in the browser |

The optional lab also relays to Godot on UDP 9202 by default. Use its `--godot-port 0` option when only Magic and Blender are intended.

**What already works in the newer page**

- Controls generated from Blender property metadata, including ranges, defaults and trigger flags; new properties appear automatically.
- Camera buttons, slider reset by clicking its label, shockwave and meteor triggers.
- Per-property OSC hold, hold all, release all, and last-writer indicators (`osc`, `web`, `sim`).
- Beat simulator with BPM and shock interval; it currently writes directly to Blender.
- Browser-local presets; triggers are omitted when saving a preset.
- Optional 640×360 preview at approximately 10 fps, sourced from Blender's Syphon sender.
- OSC values, counts, rates, age, source and packet log; drawn frame rate and Syphon counters.

HTTP writes are queued and scene writes are applied by a Blender timer. Retain that boundary. The browser cannot send UDP OSC itself; its local Python backend must forward browser controls to Magic.

**What already exists in Magic**

The generated project has 140 Globals, including 46 manual operator controls, and five scenes:

| Scene | Role |
|---|---|
| Master | Combines program, optional analysis/readout overlays, blackout and OSC output |
| Program | Blender Syphon input → Bloom → Chroma Zoom → RadialBlur → Kaleidoscope → Shake; optional custom Trails |
| OSC Out | 32 senders for the scene's `/vj/*` addresses |
| Monitor | Audio-analysis meters |
| Readout | Values sent to Blender and differences from scene defaults |

The manual controls are:

| Group | Globals |
|---|---|
| Main / music | `Gain`, `Master`, `React`, `Auto`, `Blackout`, `Strobe`, `Buildup`, `Drop`, `Shock`, `ShockKick`, `Meteor` |
| Colour | `HueBase`, `HueDrift` |
| Camera | `CamAuto`, `CamSel`, `CamSpeed` |
| World / sky | `GridSpeed`, `Sun`, `Moon`, `Pyramids`, `Grid`, `Stars`, `Water`, `MoonPhase`, `Eclipse`, `StarSpeed`, `Night`, `Nebula`, `Flamingos`, `Haze` |
| Fog | `Fog`, `FogHeight`, `FogGlow`, `FogHue`, `FogNoise`, `FogScale`, `FogSpeed`, `FogBeat` |
| Magic effects | `FxGlow`, `FxTrails`, `FxBlur`, `FxChroma`, `FxShake`, `FxKaleido` |
| Diagnostics | `Monitor`, `Readout` |

The only currently OSC-linked Global in the generator is `ExtBeat`, receiving `/audio/beat/onbeat`. Having UDP 11111 configured does not make the 46 manual controls remotely addressable automatically. Each needs an explicit OSC binding.

Audio defaults to BlackHole 2ch. The generator also supports a looping audio file and a `--synthetic` build. The synthetic build scripts both audio inputs and operator controls, so it is useful as an automated demonstration but is not yet an interactive “demo music on/off” mode.

**Proposed route and ownership**

```mermaid
flowchart LR
    UI[Browser dashboard] -->|HTTP controls| API[Existing Python web backend]
    API -->|OSC 11111: /demo/*| MMV[Magic Globals and audio analysis]
    MMV -->|Calculated /vj/* values| API
    QLC[QLC+ cues and faders] -->|OSC channel adapter| API
    API -->|Resolve owner, validate and apply| B[Blender scene]
    B -->|Syphon: CAM_OUT - Blender| FX[Magic Program effects]
    FX --> OUT[Final output]
    B -->|Observed values and status| API
    API -->|State and previews| UI
```

Use explicit ownership profiles, with direct browser overrides for testing:

- **Magic:** browser edits operator settings in Magic; Magic computes the scene outputs. Stop the direct simulator and release direct holds when entering this mode. Add a heartbeat and feedback so “Magic connected” means a response was received, not just that a UDP send succeeded.
- **QLC+:** QLC+ owns the selected scene controls; Magic is optional. Retain video processing through Magic if desired, independently of scene-control ownership.
- **Mixed:** assign ownership by group, such as camera and sky to QLC+, and beat/bass to Magic. Never resolve ownership by whichever app happens to send packets most often.
- **Browser override:** retain today's controls for isolated scene testing. Temporarily take ownership of the affected controls against other sources, and label the preview as Blender output. Release restores the configured source.

Keep the audio source selection separate: **Live audio**, **Demo beat**, and **Manual/static** should describe what drives Magic. A direct Blender beat simulator does not test Magic's analysis or output path.

Use separate namespaces, for example `/demo/master` for operator input, `/vj/intensity` for Magic's calculated scene output, and `/demo/status/*` for telemetry. Extend the bridge to recognize telemetry without creating unintended Blender scene properties. Show requested operator values separately from observed scene values where Auto or audio changes the result.

Mode changes need explicit resynchronization. Magic's OSCSender sends on change only, so releasing a hold may leave a manually changed value in place indefinitely if Magic's output has not changed. Reapply the last observed Magic value on release and provide an initialization/resync path. Do not depend solely on the existing first-two-seconds startup jitter. Trigger controls must return to zero through the backend even if a browser disconnects.

**A simple first screen**

Keep the current controller's detailed tools in an Advanced / Diagnostics area. Make the first screen contain:

| Area | Proposed content |
|---|---|
| Status | Blender, Magic, OSC, video, current camera, current control mode |
| Preview | Clearly labeled Blender or final Magic output |
| Looks | Day, Sunset, Night, Eclipse, Clean; presets should include camera, sky, fog and Magic effects |
| Main controls | Brightness, audio reaction, camera speed, fog, time of day |
| Camera strip | Named shots for cameras 0–10; manual selection disables automatic cuts |
| Actions | Shockwave, Meteor, Drop, Reset, Blackout |
| Audio | Live / Demo / Manual, BPM for demo, gain and a few readable meters |

Persist versioned presets to JSON with import/export so the demo is reproducible across browsers. Include the scene/profile identity and mode; omit transient trigger values. Keep all other available controls discoverable in Advanced.

**Gaps to fix before calling it a complete demo**

| Finding | Consequence / proposed action |
|---|---|
| Magic camera logic uses `% 7`, `CamSel * 6.999`, and an outgoing clamp of 6 | Expand all three together to cover 0–10. Also update synthetic camera selection and readout. Prefer explicit camera IDs over a normalized slider. |
| `CAM_SYS`, `CAM_SYS_ABOVE`, `CAM_SYS_BACK`, `CAM_SYS_FRONT`, `CAM_SYS_MOON` exist | Current bridge resolves only `CAM_<number>`; these five views require an explicit camera mapping before exposing buttons. `CAM_OUT` is the video-output helper. |
| Camera and other ranges differ across code | Example: web grid-speed metadata tops out at 4 while Magic's outgoing clamp is 8; fog height is 1–200 in metadata versus 0–60 in Magic. Define a versioned control contract with units and conversion rules, distinguishing operator ranges from scene ranges. |
| Source deliberately removes hue rotation in the planet's `VJ_Color` shader | Confirm the saved graph/live behavior before exposing a colour macro. Magic currently sends hue but its Program chain has no dedicated hue-rotation stage. Add an effective Magic colour stage or hide unsupported controls. |
| Trails is optional and absent from the default saved Program scene | Hide/disable `FxTrails` unless the custom module is installed and the project is generated with it. |
| Existing preview is upstream of Magic | It cannot demonstrate Magic's glow, blur, kaleidoscope or final blackout. Add a persistent reader for a named Magic Syphon output; keep raw Blender preview for diagnosis. |
| Blender-side holds and simulator are independent | A simulator can still compete with direct writes. Mode transitions should atomically stop incompatible sources and assign ownership. |
| Presets live only in browser localStorage | Add portable, versioned presets and distinguish scene settings from Magic operator settings. |
| Latest requirements mention `/vj/flight`, `/vj/boost`, energy and hit-driven motion | These are not present in the inspected scene's public properties, synthwave runtime defaults or Magic output list. Treat them as a later scene feature phase, not working dashboard controls. |
| Star texture uses another worktree's absolute path | It exists now, but package or relocate assets before relying on this demo elsewhere. |
| The `.blend` contains stored Python plus sibling-file dependencies | Check runtime versions and required files at startup; saving/copying just the `.blend` is insufficient. |

The planet's unembedded star map currently resolves to:

`/Users/abossard/Desktop/projects/swift-vj/.claude/worktrees/nostalgic-mayer-2bcf15/Tools/magic-blender-lab/scenes/planet_proto/starmaps/starmap_2020_8k.exr`

It is about 130.5 MB and exists. Both Moon textures also exist but are not packed. The planet includes the NASA star map already; its presence was verified in the saved file, not inferred solely from the newer build script.

**Keeping definitions, live state and releases synchronized**

These are three different synchronization problems. The proposed implementation should give each kind of state exactly one owner:

| State | Owner | Other components |
|---|---|---|
| Control definitions: stable IDs, labels, units, ranges, defaults, mapping, trigger type | A versioned control schema in the demo project | Browser, Magic generator and Blender adapter consume/generate from it |
| Scene capabilities: implemented controls, actual camera IDs and names | Scene capability export, validated against the schema | Dashboard exposes supported controls; generator rejects missing required capabilities |
| Operator requests: settings, selected preset, mode, audio source | One control store in the existing Python backend | Browsers submit commands and render its published state; Magic receives mapped inputs |
| Audio analysis and calculated visual output | Magic | Backend observes telemetry; Blender applies permitted scene output |
| Effective scene command and source ownership per control/group | Shared Python control bridge | Resolves browser, Magic and QLC+ requests before Blender is written |
| Values actually applied to the scene | Blender | Backend includes observations in its snapshot without turning them into new commands |
| Preset definitions | Versioned JSON files in the demo project | Browser edits through the backend; localStorage is not the shared preset database |

For example, a requested Fog setting of 0.35 may become a Magic output of 0.55 during a breakdown. The UI should retain the requested setting and display the observed output separately. Writing 0.55 back into the operator's setting would create a feedback loop.

The backend's command path should be: validate against schema → update the control store and increment its revision → send the appropriate command → publish state to every connected browser. Browser reconnects fetch a complete snapshot. SSE, WebSocket or the existing polling can transport that state; ownership and ordering matter more than the transport choice. Coalesce slider updates, but preserve trigger events separately.

Each published snapshot should distinguish requested settings, latest observed Magic outputs, Blender-applied values, active owner/mode, connection/session identity, revision and last-observed times. A successful HTTP response means the command was accepted; it must not imply that Magic or Blender has applied it. Observe actual scene state before showing an applied indication. The custom backend/Blender protocol can add command IDs and acknowledgements; the present scalar Magic OSC output does not provide transactional, per-command acknowledgements. Feedback and refresh behavior need a live proof before claiming strict end-to-end acknowledgement.

Direct mode is an explicit transfer of ownership for selected scene controls. Preserve operator settings while testing. On return to Magic, stop direct simulation, clear direct holds, restore current known Magic outputs and synchronize operator inputs. Use the connection/session identity to distinguish a restarted component from delayed messages. Do not replay old triggers after reconnecting. Provide an explicit Sync action and reconnect initialization; a changing heartbeat alone does not refresh unchanged controls, because Magic's existing sender is change-driven.

Browser-driven controls should enter through the backend. If MIDI or manual edits inside another app must also become operator edits, add a deliberate input/adoption path with conflict rules. Never silently turn any observed scene change into a new operator setting. Multiple browser tabs can share the same revisioned store rather than keeping independent writable copies.

**QLC+ and other controllers using the same scene**

QLC+ is an additional control source, not a reason to duplicate the Blender scene. Extend the existing bridge with input adapters and source ownership. It can initially remain inside the Blender runtime; a separate service is an optional later deployment choice, not a requirement for QLC+ support.

The standard QLC+ OSC output sends universe/channel paths: universe 1 channel 1 becomes `/0/dmx/0`. The checked local source encodes the DMX byte as a float divided by 255. A QLC+ adapter can therefore map a dedicated virtual fixture's channels into semantic scene controls. This is distinct from claiming QLC+ already sends arbitrary `/vj/*` addresses directly.

For example, generate a **Blender Planet** fixture/profile from the shared schema:

| Illustrative fixture control | Adapter behavior |
|---|---|
| Intensity | Convert to the scene's brightness units |
| Time of day, Fog, Moon phase | Map normalized channel levels to their defined ranges |
| Camera | Decode discrete channel ranges into stable camera IDs |
| Camera speed | Convert into the scene's speed range |
| Shock, Meteor | Generate a trigger on a rising edge, then release through the runtime |

Use a dedicated control universe and identify QLC+ at its configured ingress port/profile. Generate fixture channels, capabilities, conversion rules and documentation together with the browser and Magic bindings. The standard DMX channel route has 8-bit resolution per channel; use a defined multi-channel mapping if a control needs finer precision. Do not assume publishing a float creates extra resolution.

Suggested first ownership preset: QLC+ owns cameras, time of day, fog and cue triggers; Magic owns beat, bass and audio level; the browser monitors all of them and offers a temporary Override/Release action for each group. Magic post effects remain separately controlled. A QLC+ Night cue can therefore change the sky and camera while Magic keeps the scene pulsing to music.

Keep each source's latest input as an observation/proposal and publish exactly one resolved command per control. Background updates from an unselected source must not retake control. Define takeover and release explicitly. When a source disconnects, hold its last continuous value or use a configured fallback; never switch to another source silently. Heartbeats must be explicit: the local QLC+ DMX-over-OSC sender also sends only changed channel values, so a stationary fader is not proof of a failed connection.

Feedback updates the browser's displayed resolved values and owner immediately after publication, and actual Blender state after observation. Reflecting those values back into QLC+ widgets requires a deliberate input/feedback mapping; it is not automatic bidirectional synchronization of a QLC+ output universe. Keep feedback separate from control commands so it cannot retrigger cues or take ownership. Initial support can provide complete observation in the browser before adding QLC+ widget feedback.

Treat ordinary continuous controls, camera selections and one-shot triggers differently. Do not average camera IDs or replay triggers during reconnect. An optional shared blackout should gate visual intensity/output, with explicit release behavior, rather than setting unrelated controls such as camera and time of day to zero.

Verified for this addition: [official OSC plugin behavior](https://docs.qlcplus.org/v4/plugins/osc), local [OSC packet encoding](/Users/abossard/Desktop/projects/qlcplus/plugins/osc/oscpacketizer.cpp:37), and [change-driven DMX output](/Users/abossard/Desktop/projects/qlcplus/plugins/osc/osccontroller.cpp:241). QLC+ was not launched or reconfigured; no live QLC+ → Blender integration has been tested.

For files, keep demo-specific schema, generators, runtime, HTML and presets together under the Blender lab project. Keep reusable MMV skills/tooling in this repository and pin the tooling version used to build a demo. Replace full duplicated runtime text blocks with a small versioned bootstrap that loads sibling Python files; alternatively, embed a generated, hash-checked runtime snapshot as part of a release build. Do not maintain both embedded and external implementations by hand.

One build/package command should generate the Magic project and any adapters, validate cameras and controls against the actual Blender scene, check stored runtime versions, gather relative/packed assets and write a manifest containing build ID, schema version and component hashes. The `.blend` remains the visual authoring asset; its runtime and asset references are checked during packaging. The `.magic` is generated from maintained source. A release directory should contain everything the demo needs without references to another worktree.

At startup, compare the running scene's capabilities/build identity with the generated Magic project's reported identity and the dashboard manifest. Show a concrete version mismatch instead of pretending an unsupported control is ready. This check requires adding identity telemetry to the generated Magic project; it does not exist today.

Focused regression checks should cover schema/mapping consistency, monotonic backend revisions, final state after rapid slider updates, two browsers observing the same snapshot, reconnect initialization, direct-to-Magic handover with unchanged values, and triggers never replaying. Test representative controls end to end and distinguish local command acceptance from observed application. This provides practical synchronization for the demo; it does not imply sample-accurate audio/video synchronization across the separate apps.

**Implementation sequence**

1. Define the scene and operator control contract, enumerate the actual cameras, and make the assets and saved runtimes reproducible. Keep the existing `.blend` as the baseline.
2. Generate a separate dashboard `.magic` project with `/demo/*` bindings, full camera coverage, initialization, heartbeat and feedback. Keep OSC Out evaluated from every displayed program scene.
3. Extend the existing backend to send OSC to Magic, accept Magic outputs and QLC+ channel input, and resolve per-group ownership. Handle mode changes, trigger release, validation and telemetry through the current main-thread Blender write path. Generate the QLC+ fixture/profile from the shared control schema.
4. Add the simplified front page, named camera buttons, five starter presets and Advanced controls. Use the existing scene-aware UI for direct mode.
5. Add a labeled final-Magic preview and portable presets. Make optional effects reflect the capabilities actually loaded.
6. Verify one representative control in each group end to end; test reconnect, unchanged-value handover, trigger release, camera 10, automatic/manual camera switching, all presets and final-output blackout. Compare preview enabled/disabled frame rates. Use the existing visual review criteria for scene changes rather than assuming a dashboard proves visual correctness.

Use the current MMV skills' `magicproj.py` and `mmv_verify.py` for project inspection and validation. The skill copy has extensions beyond the lab copy; avoid creating a third independent tooling copy. The separate `edm_analysis_magic.py` is an additional source of more developed audio-analysis variants, but importing it is not necessary for the first dashboard milestone.

**Evidence and validation performed**

- Read the lab README, both dashboard implementations, bridge, scene runtimes, Magic generator, MMV core/control skills and relevant planet/visual research notes.
- Checked Git history per dashboard file rather than relying on file modification times.
- Inspected all three `.blend` files with background Blender, factory startup and automatic script execution disabled. Extracted stored text blocks and compared them with their external sources. No scene scripts ran and no `.blend` was saved.
- The first sandboxed Blender invocation failed in Metal initialization. The approved background inspection outside the sandbox succeeded.
- Generated the current Magic project only into a temporary file. `magicproj diff` against the existing project reported **0 differences**.
- Static verification of the existing `.magic` reported **0 errors and 1 warning**: Magic Syphon output is disabled. This does not disable its Blender Syphon input.
- Checked referenced Moon and star-map files exist.
- No live browser → Magic → Blender control test or new performance measurement was run. Published FPS figures in the lab notes are historical measurements, not a guarantee for this dashboard.

**Primary references**

- [Lab overview and current controls](/Users/abossard/Desktop/projects/swift-vj/Tools/magic-blender-lab/README.md)
- [Newer browser UI](/Users/abossard/Desktop/projects/swift-vj/Tools/magic-blender-lab/scenes/synthwave_control.html)
- [Blender web backend](/Users/abossard/Desktop/projects/swift-vj/Tools/magic-blender-lab/scenes/synthwave_web.py)
- [Older lab UI](/Users/abossard/Desktop/projects/swift-vj/Tools/magic-blender-lab/index.html)
- [Magic project generator](/Users/abossard/Desktop/projects/swift-vj/Tools/magic-blender-lab/synthwave_magic.py)
- [OSC bridge](/Users/abossard/Desktop/projects/swift-vj/Tools/magic-blender-lab/blender_osc_bridge.py)
- [Synthwave runtime](/Users/abossard/Desktop/projects/swift-vj/Tools/magic-blender-lab/scenes/synthwave_runtime.py)
- [Planet runtime](/Users/abossard/Desktop/projects/swift-vj/Tools/magic-blender-lab/scenes/planet_proto/planet_runtime.py)
- [Planet research](/Users/abossard/Desktop/projects/swift-vj/docs/research/synthwave-planet.md)
- [Latest visual and motion requirements](/Users/abossard/Desktop/projects/swift-vj/docs/research/synthwave-visual-check.md)
- [MMV control skill](/Users/abossard/Desktop/projects/mmv-skills/mmv-midi-osc-control/SKILL.md)
- [Official Magic guide](https://magicmusicvisuals.com/downloads/Magic_UsersGuide.html): Globals can receive OSC, and the graphics-output window itself does not contain operator controls. The locally installed MagicBeta guide agrees on those points.
