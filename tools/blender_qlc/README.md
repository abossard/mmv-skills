# Generate a QLC+ fixture from a Blender scene

This prototype exports the scene's public `vj_*` control interface into a QLC+ `.qxf`, a versioned JSON contract and a channel table. It can also create a separate `.blend` with the contract and an OSC receiver embedded. The source `.blend` is never saved.

The first generated example is [Blender Planet](/Users/abossard/Desktop/projects/mmv-skills/examples/blender-qlc/Blender-Planet.qxf): 32 controls plus a QLC ownership channel, with cameras 0–10. It was exported from the saved planet scene on 6 November 2026. This is a fixture definition, not a generated QLC+ Virtual Console page or a configured workspace.

**What defines the interface**

The exporter reads numeric `vj_*` scene properties and their UI min/max/default metadata. For these scenes, it also reads literal `DEFAULTS`, `RANGES` and `TRIGGERS` declarations in the saved, registered Python text blocks using `ast.literal_eval`. It does not execute those scripts. External Python source changes do not silently become exported capabilities.

`vj_cam` is special: numbered camera objects in the actual scene supply its capabilities. This corrects the saved camera metadata that stops at 6. Helper/proof/system cameras without a numeric `CAM_N` name are excluded. Triggers require explicit `description="trigger"` metadata or a literal `TRIGGERS` declaration. Arbitrary mesh geometry cannot tell an exporter which values should be exposed or what a trigger means.

All controls are currently 8-bit. A continuous value maps linearly from DMX 0–255 into its scene range. Camera IDs are exact DMX bytes: value 10 selects `CAM_10`; unused values do nothing. Brightness uses QLC's Intensity channel group; other controls use Effect, and ownership uses Maintenance. This lets QLC treat ordinary scene controls as LTP rather than dimmers. See [QLC channel semantics](https://docs.qlcplus.org/v4/fixture-definition-editor/channels).

**Export**

```sh
/Applications/Blender.app/Contents/MacOS/Blender \
  --background --factory-startup --disable-autoexec --python-exit-code 1 \
  --python /Users/abossard/Desktop/projects/mmv-skills/tools/blender_qlc/export_blend.py -- \
  /Users/abossard/Desktop/projects/swift-vj/Tools/magic-blender-lab/scenes/synthwave_planet.blend \
  --output /Users/abossard/Desktop/projects/mmv-skills/examples/blender-qlc \
  --scene-copy /Users/abossard/Desktop/projects/mmv-skills/examples/blender-qlc/Synthwave-Planet-QLC.blend
```

Outputs are `Blender-Planet.qxf`, `fixture.json`, `channels.md`, and the optional scene copy. Keep the existing `fixture.json` when re-exporting: its channel slots remain fixed, new controls append, and removed controls retain inactive slots. Range/type changes and camera remapping require a new output directory/profile. A changed contract increments the fixture model revision, so an existing QLC+ show must deliberately adopt the new model. This does not hot-update a fixture already patched in QLC+.

The copy embeds `qlc_fixture_core.py`, `qlc_receiver.py`, `qlc_fixture.json` and a small registered `qlc_bootstrap.py`. These are generated snapshots; edit source files here and re-export. The bootstrap starts the receiver after the scene runtime, initially with QLC control **off**. Its generated receiver reads its embedded contract. The contract hash is published as `scene["qlc_fixture_hash"]`.

The visual runtime's sibling-file imports are made absolute in the generated copy so it can run from this directory. Existing textures and visual scripts remain external dependencies. This is a local demo copy, **not a portable asset bundle**; moving it to another computer requires packaging those assets. The exporter does not modify the original runtime or silently upgrade its stored scripts from external files.

**Use the generated pair**

1. Open the generated `Synthwave-Planet-QLC.blend` in Blender with its trusted Python scripts allowed. Use one active copy of this scene runtime: its existing web server and Magic bridge use fixed ports 9210 and 9201. The added QLC receiver uses **127.0.0.1:9212**.
2. Open/import `Blender-Planet.qxf` with QLC+'s Fixture Definition Editor and save it to the user fixture library. Add manufacturer **Blender**, model **Synthwave Planet r1**, mode **Full 33ch**, universe **1**, start address **1**. If re-exported, use the revision/mode in the generated file.
3. Patch that QLC+ universe to **OSC output**, destination **127.0.0.1**, port **9212**. This is ordinary QLC+ DMX-over-OSC; the receiver maps `/0/dmx/0` onward. An input profile alone does not configure fixture output.
4. Set channel **1 (QLC Control)** to **255** to take control. Channel 2 is brightness (128 is about normal brightness), channel 3 selects camera by exact byte 0–10, channel 5 is time of day, and channel 6 is fog. The complete mapping is in [channels.md](/Users/abossard/Desktop/projects/mmv-skills/examples/blender-qlc/channels.md).
5. Trigger channels use 0–127 for idle/rearm and 128–255 to fire. After connecting, explicitly send an idle value such as **1**, then **255**, then **1**. QLC suppresses unchanged initial zeros, so a nonzero idle value ensures a baseline reaches the receiver. A trigger received high before rearming is ignored. Pulses release automatically after at least 150 ms and a frame change, or after 500 ms if playback is stopped.
6. Set channel 1 to **0** to release control. The browser's automatically exposed `qlc_control` property can also be set to 0. After browser release, QLC must transition its gate low then high to reclaim control; repeating high packets cannot steal it back.

Ownership in this first version covers **all exported controls**. While QLC owns them, the receiver gates the existing bridge's Magic, browser and simulator writes, and marks those controls held against OSC. The browser remains an actual-value monitor and retains the explicit release control. On release, continuous controls restore the latest recorded Magic values where available, otherwise their previous scene values. Trigger history is never replayed. Per-group mixed ownership is still a design follow-up.

The same `Receiver` can be started with other 1-based patch settings:

```python
bpy.data.texts["qlc_receiver.py"].as_module().start(universe=4, start_address=12, port=9212)
```

For a persistent patch change, edit the generated bootstrap's `start(...)` arguments and save that demo copy, or add the desired arguments to the exporter template before rebuilding. The fixture must fit inside one 512-channel universe.

The receiver accepts normalized OSC floats and bounded OSC bundles. It has no network discovery or remote QLC+ widget feedback. It binds to loopback by default. A quiet stream is not treated as a disconnect because QLC+ sends only changed values. If a source goes away, continuous values hold and triggers still release; use the browser release control to hand control back. Restarting the underlying Magic bridge stops the receiver so it cannot continue with a stale ownership hook; restart the QLC receiver afterward.

**Verification**

```sh
python3 -B -m unittest discover -s /Users/abossard/Desktop/projects/mmv-skills/tools/blender_qlc -p 'test_*.py' -v
xmllint --noout --schema /Users/abossard/Desktop/projects/qlcplus/resources/schemas/fixture.xsd /Users/abossard/Desktop/projects/mmv-skills/examples/blender-qlc/Blender-Planet.qxf
/Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup --disable-autoexec --python-exit-code 1 --python /Users/abossard/Desktop/projects/mmv-skills/tools/blender_qlc/smoke_blender.py -- /Users/abossard/Desktop/projects/mmv-skills/examples/blender-qlc/Synthwave-Planet-QLC.blend
```

Eight unit tests cover channel stability, removed slots, range compatibility, camera inventory, XML/defaults and malformed OSC. The Blender smoke check loads the generated copy with scene scripts disabled, starts the actual embedded OSC bridge and receiver on ephemeral ports, then sends real UDP packets. It checks gate ownership, competing writes, camera 10, reserved values, trigger lifecycle and release/resync. No scene is saved by the test, and QLC+ itself is not launched or configured. Shader appearance, graphical startup and QLC+ UI import still need a live check.

The latest external synthwave source now declares flight, boost, blend, energy and hit. The saved `.blend` used for this export still carries an older runtime. This export intentionally contains 32 supported declarations from that saved scene rather than advertising newer external-only controls.
